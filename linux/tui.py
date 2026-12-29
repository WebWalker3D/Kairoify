# Copyright (c) 2026 WebWalker3D. All Rights Reserved.
#
# The contents of this file are subject to the Common Public Attribution License
# Version 1.0 (the "License"); you may not use this file except in compliance with
# the License. You may obtain a copy of the License at
# https://github.com/WebWalker3D/Kairoify/blob/main/LICENSE. The License is based on
# the Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to
# cover use of software over a computer network and provide for limited attribution
# for the Original Developer. In addition, Exhibit A has been modified to be
# consistent with Exhibit B.
#
# Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
#
# The Original Code is Kairoify. The Initial Developer of the Original Code is
# WebWalker3D. Attribution information: see NOTICE.md.

"""Keyboard-driven terminal player. Curses and GStreamer share one GLib event loop."""

import curses as c
import math
import random
import visuals as fx
import os
import time
import unicodedata

from gi.repository import GLib
import library as lib
from player import Player, background

GOLD, CYAN, DIM, WHITE, CORAL, PURPLE, SELECT = range(1, 8)
MODES = fx.CLASSIC + tuple(fx.SCENES)
THEMES = (
    ("Amber", (215, 80, 245, 255, 203, 141)),
    ("Neon", (213, 51, 104, 231, 198, 129)),
    ("Lagoon", (121, 45, 67, 195, 87, 69)),
    ("Ember", (220, 209, 137, 230, 196, 167)),
)
SPEEDS = fx.SPEEDS

FILTERS = ("all", "song", "album", "station")
TABS = ("Radio", "Favorites", "Local", "History", "Playlists", "Queue")
LOGO = (
    " _  __    _    ___ ____   ___  ___ _____ __   __",
    "| |/ /   / \\  |_ _|  _ \\ / _ \\|_ _|  ___|\\ \\ / /",
    "| ' /   / _ \\  | || |_) | | | || || |_    \\ V / ",
    "| . \\  / ___ \\ | ||  _ <| |_| || ||  _|    | |  ",
    "|_|\\_\\/_/   \\_\\___|_| \\_\\\\___/|___|_|      |_|  ",
)


def fit(text, width):
    """Clip by terminal columns and keep untrusted metadata on a single line."""
    out = []
    used = 0
    for char in str(text):
        if not char.isprintable():
            char = " "
        size = (
            0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in "FW" else 1
        )
        if used + size > width:
            break
        out.append(char)
        used += size
    return "".join(out), used


def palette(theme=0):
    attrs = {i: 0 for i in range(1, 8)}
    attrs[SELECT] = c.A_REVERSE
    if c.has_colors() and "NO_COLOR" not in os.environ:
        c.start_color()
        bg = c.COLOR_BLACK
        try:
            c.use_default_colors()
            bg = -1
        except c.error:
            pass
        colors = (
            THEMES[theme][1]
            if c.COLORS >= 256
            else ((3, 6, 7, 7, 1, 5), (5, 6, 7, 7, 1, 4), (2, 6, 7, 7, 3, 4), (3, 1, 7, 7, 5, 3))[theme]
        )
        for i, fg in enumerate(colors, 1):
            c.init_pair(i, fg, bg)
            attrs[i] = c.color_pair(i)
        c.init_pair(SELECT, 0, colors[0])
        attrs[SELECT] = c.color_pair(SELECT)
    return attrs


class Art:
    def __init__(self):
        self.mode = MODES.index("Duck Rave")
        self.audio = fx.Analysis()
        self.state = {}
        self.last = self.previous = None
        self.fade = self.elapsed = self.dt = 0.0
        self.error = ""
        self.shuffle = False
        self.track = None
        self.live_title = ""
        self.phase = 0.0
        self.reset()
        self.silence()

    def switch(self, mode):
        self.previous = self.last
        self.fade = 0.65
        self.mode = mode
        self.state = {}
        self.error = ""

    def load(self, track):
        if self.shuffle and self.track is not None and self.track != track:
            self.switch((self.mode + random.randrange(1, len(MODES))) % len(MODES))
        self.track = track
        self.live_title = ""
        self.silence()

    def metadata(self, title):
        if self.shuffle and title and self.live_title and self.live_title != title:
            self.switch((self.mode + random.randrange(1, len(MODES))) % len(MODES))
        if title:
            self.live_title = title

    def reset(self):
        self.u, self.v = 0.5, 0.5
        self.speed = 2
        self.bursts = []
        self.kick = 0

    def silence(self):
        self.audio.reset()
        self.levels = []
        self.peaks = []
        self.bass = 0
        self.beat = 0

    def spectrum(self, db):
        if not db:
            return
        levels = [min(1, max(0, (float(v) + 75) / 66)) for v in db]
        self.audio.update(levels)
        bass = max(levels[:5])
        # Detect new attacks against a moving floor rather than a fixed volume.
        self.beat = max(self.beat, min(1, max(0, bass - self.bass) * 3))
        self.bass += (bass - self.bass) * 0.24
        if len(self.levels) != len(levels):
            self.levels = levels
            self.peaks = levels[:]
        else:
            self.levels = [max(new, old * 0.77) for old, new in zip(self.levels, levels)]
            self.peaks = [max(new, old - 0.022) for old, new in zip(self.peaks, levels)]

    def aim(self, u, v):
        self.u = min(1, max(0, u))
        self.v = min(1, max(0, v))

    def burst(self):
        self.kick = 1
        self.bursts = self.bursts[-5:] + [(self.u, self.v, 0.0)]

    def tick(self, dt, paused):
        self.fade = max(0.0, self.fade - dt)
        if not self.fade:
            self.previous = None
        self.dt = 0 if paused else dt * SPEEDS[self.speed]
        if not paused:
            self.audio.clock += dt
            self.phase += dt * SPEEDS[self.speed] * (1 + 0.45 * self.beat)
            self.beat *= math.exp(-6 * dt)
        # Manual effects are independent of playback, even when paused.
        self.kick *= math.exp(-4 * dt)
        self.bursts = [(u, v, age + dt) for u, v, age in self.bursts if age + dt < 1]

    def sparks(self, put, y, x, w, h):
        for u, v, age in self.bursts:
            for i in range(32):
                angle = i * math.tau / 32 + age * 0.4
                r = h * (1 - (1 - age) ** 2) * (0.35 + 0.28 * (i % 3))
                col = round(u * (w - 1) + 2 * r * math.cos(angle))
                row = round(v * (h - 1) + r * math.sin(angle) + age * age * h * 0.25)
                if 0 <= col < w and 0 <= row < h:
                    put(
                        y + row,
                        x + col,
                        "*+:."[int(age * 4)],
                        (WHITE, GOLD, CORAL, PURPLE)[int(age * 4)],
                    )

    def warp(self, put, y, x, w, h):
        # Project repeating lanes of stars toward the viewer. Each star has
        # a stable angle and depth offset so resizing never resets the scene.
        cx, cy = self.u * (w - 1), self.v * (h - 1)
        t = self.phase
        energy = max(self.beat, self.kick)
        for i in range(min(850, w * h // 5)):
            angle = i * 2.39996 + t * 0.15
            z = (i * 0.41421356 + t * 0.35) % 1
            scale = 0.074 / (1.03 - z) ** 1.32
            dx = math.cos(angle) * h * 2 * scale
            dy = math.sin(angle) * h * scale
            color = DIM if z < 0.38 else (CYAN, GOLD, PURPLE, WHITE)[i % 4]
            length = int((1 + energy * 5) * z * z * 2)
            for j in range(length + 1):
                col = round(cx + dx * (1 - 0.06 * j))
                row = round(cy + dy * (1 - 0.06 * j))
                if 0 <= col < w and 0 <= row < h:
                    put(y + row, x + col, "." if j else ".,+*"[int(z * 4)], DIM if j else color)
        put(y + round(cy), x + round(cx), "@", GOLD)

    def draw(self, put, y, x, w, h, idle):
        if h < 3 or w < 10:
            return
        canvas = fx.Canvas(w, h)
        frame = self.audio.frame(self, self.dt, self.elapsed)
        if self.mode < len(fx.CLASSIC):
            self.classic(lambda row, col, ch, color: canvas.put(col, row, ch, color), 0, 0, w, h, idle)
        elif not self.error:
            try:
                fx.SCENES[MODES[self.mode]](canvas, frame, self.state)
            except (Exception, SystemExit) as exc:
                self.error = f"{type(exc).__name__}: {exc}"
        if self.error:
            canvas = fx.Canvas(w, h)
            canvas.put(0, 0, "Visualizer failed / m to skip", CORAL)
            canvas.put(0, 1, self.error)
        if self.previous and (self.previous.w, self.previous.h) == (w, h):
            for pos in self.previous.cells.keys() | canvas.cells.keys():
                if (pos[0] * 0.618034 + pos[1] * 0.414214) % 1 < self.fade / 0.65:
                    if pos in self.previous.cells:
                        canvas.cells[pos] = self.previous.cells[pos]
                    else:
                        canvas.cells.pop(pos, None)
        self.last = canvas
        for (col, row), (ch, color) in canvas.cells.items():
            put(y + row, x + col, ch, color)
        self.sparks(put, y, x, w, h)

    def classic(self, put, y, x, w, h, idle):
        if self.mode == 0:
            if self.levels and not idle and w > 2 * h + 8:
                # Bass-driven reflections at the edges of the turntable.
                bass = max(self.levels[:6])
                n = int(bass * (h - 1) / 2)
                for side in [x + 1, x + w - 3]:
                    for offset in range(-n, n + 1):
                        put(y + h // 2 + offset, side, "==", GOLD if abs(offset) == n else CYAN)
            self.vinyl(put, y, x, w, h)
        elif self.mode == 1:
            self.horizon(put, y, x, w, h)
        elif self.mode == 2:
            self.bars(put, y, x, w, h, idle)
        else:
            self.warp(put, y, x, w, h)

    def vinyl(self, put, y, x, w, h):
        # Terminals have roughly twice as many horizontal cells per inch.
        radius = min(h / 2, w / 4.2) * (0.86 + 0.14 * max(self.beat, self.kick))
        cx = (w - 1) / 2 + (self.u - 0.5) * (w - 4 * radius)
        cy = (h - 1) / 2 + (self.v - 0.5) * (h - 2 * radius)
        t = self.phase * 3.49 + (self.u - 0.5) * math.tau + 2 * self.kick
        for j in range(h):
            dy = (j - cy) / radius
            if abs(dy) > 1:
                continue
            for i in range(max(0, int(cx - radius * 2) - 1), min(w, int(cx + radius * 2) + 1)):
                dx = (i - cx) / (radius * 2)
                r = math.hypot(dx, dy)
                if r > 1:
                    continue
                a = math.atan2(dy, dx) - t
                if r < 0.095:
                    ch, color = "o", WHITE
                elif r < 0.36:
                    ch, color = ("@", GOLD) if math.cos(a) < 0.65 else ("+", CORAL)
                elif r > 0.94:
                    ch, color = "o", CYAN
                else:
                    glint = abs(math.cos(a + 0.13 * math.sin(r * 35)))
                    ch = ".,:;=+#"[int(glint**6 * 5) + int(r * 27) % 2]
                    color = WHITE if glint > 0.98 else CYAN if glint > 0.83 else DIM
                put(y + j, x + i, ch, color)

    def horizon(self, put, y, x, w, h):
        t = self.phase
        pulse = max(self.beat, self.kick)
        sky = min(h - 1, max(2, int(h * (0.46 + 0.38 * self.v))))
        center = int((0.15 + 0.7 * self.u) * (w - 1))
        for i in range(0, w, 5):
            put(y + (i * 13 + 7) % sky, x + i, "+" if math.sin(t * 2 + i) > 0.8 else ".", DIM)
        radius = min(sky / 1.55, w / 6) * (1 + 0.10 * pulse)
        for j in range(sky):
            v = (sky - j - 1) / radius - 0.24
            if abs(v) > 1 or (j > sky * 0.6 and (sky - j) % 3 == 2):
                continue
            span = int(radius * 2 * math.sqrt(1 - v * v))
            left, right = max(0, center - span), min(w, center + span + 1)
            put(y + j, x + left, "=" * (right - left), GOLD if j < sky * 0.55 else CORAL)
        for i in range(w):
            u = (i + t * 2) / w
            z = (1 + math.sin(u * 17) + 0.46 * math.sin(u * 47)) * 0.13 * sky
            peak = min(sky - 1, max(0, int(z + 0.27 * sky * abs(2 * i / w - 1))))
            for j in range(peak + 1):
                put(y + sky - j - 1, x + i, "^" if j == peak else "/", PURPLE if j == peak else DIM)
        for j in range(h - sky):
            depth = (j + 1) / (h - sky)
            if (1 / depth + t * 0.85) % 1 < 0.22:
                put(y + sky + j, x, "-" * w, PURPLE)
            for k in range(-8, 9):
                u = k * (0.035 + 0.16 * depth) + (self.u - 0.5) * 0.7 * (1 - depth)
                if abs(u) < 0.49:
                    put(
                        y + sky + j,
                        x + int((0.5 + u) * w),
                        "\\" if k > 0 else "/" if k < 0 else "|",
                        CYAN,
                    )

    def bars(self, put, y, x, w, h, idle):
        count = min(40, max(1, w // 2))
        for i in range(count):
            if self.levels and not idle:
                n = len(self.levels)
                a, b = int(n * (i / count) ** 1.65), int(n * ((i + 1) / count) ** 1.65)
                amp = max(self.levels[a : max(a + 1, b)], default=0)
            else:
                amp = (
                    0.28
                    + 0.14 * math.sin(i * 0.56 + self.phase * 3)
                    + 0.11 * math.cos(i * 0.25 - self.phase * 2)
                )
            # Point at a frequency to magnify its neighborhood.
            distance = (i / (count - 1) - self.u) if count > 1 else 0
            lens = math.exp(-distance * distance * 60)
            gain = 1 + (1 - 2 * self.v) * 0.85 * lens
            if (self.u, self.v) != (0.5, 0.5) and i == round(self.u * (count - 1)):
                put(y, x + int(i * w / count), "v", GOLD)
            height = min(h, max(1, round((amp * gain + self.kick * lens) * h)))
            if self.peaks and not idle:
                peak = min(h, round(max(self.peaks[a : max(a + 1, b)]) * h * gain))
                if peak > height + 1:
                    put(y + h - peak, x + int(i * w / count), "_", WHITE)
            for j in range(height):
                color = CORAL if j >= 0.78 * h else GOLD if j >= 0.48 * h else CYAN
                put(y + h - 1 - j, x + int(i * w / count), "=" if j == height - 1 else "#", color)


class Terminal:
    def __init__(self, screen):
        self.screen = screen
        self.theme = 0
        self.colors = palette()
        self.art_box = None
        self.dragging = False
        global MODES
        errors = fx.plugins()
        MODES = fx.CLASSIC + tuple(fx.SCENES)
        self.picker = None
        self.art = Art()
        self.player = Player(self.notice, self.finished, self.art.spectrum, self.art.audio.samples)
        self.page = ""
        self.rows = []
        self.favorites = {r["id"] for r in lib.results("favorites")["items"]}
        self.index = self.offset = self.epoch = 0
        self.focus = self.help = self.busy = False
        self.prompt = self.note = self.query = ""
        self.edit = ""
        self.kind = 0
        self.until = 0
        self.next_page = None
        self.height = 1
        self.running = True
        self.state = "Ready"
        self.back = []
        if errors:
            self.tell("Plugin error: " + errors[0], 8)

    def tell(self, text, seconds=3):
        self.note = text
        self.until = time.monotonic() + seconds

    def notice(self, state, text):
        self.state = state
        if state == "Loading":
            self.art.load(self.player.current["id"])
        elif state == "Live":
            self.art.metadata(text)
        elif state == "Error":
            self.tell(text, 7)

    def finished(self):
        self.state = "Stopped"
        self.art.silence()

    def request(self, page, task, child=False):
        self.focus = self.help = False
        if child:
            self.back.append((self.page, self.rows, self.index, self.next_page))
        else:
            self.back.clear()
        self.epoch += 1
        epoch = self.epoch
        self.page = page
        self.index = self.offset = 0
        self.rows = []
        self.busy = True
        self.next_page = None
        self.note = ""

        def loaded(data):
            if epoch != self.epoch:
                return
            self.busy = False
            self.rows = data["items"]
            self.next_page = data.get("next")
            if data.get("errors"):
                self.tell("Unavailable: " + ", ".join(data["errors"]), 6)

        def failed(error):
            if epoch == self.epoch:
                self.busy = False
                self.tell(error, 7)

        background(task, loaded, failed)

    def tab(self, number):
        page = TABS[number - 1]
        if number == 1:

            def radio():
                # Make the user's own stations available immediately on subsequent visits.
                recent = lib.listing(
                    "WHERE json_extract(item, '$.type')='station' AND (favorite=1 OR plays>0) ORDER BY favorite DESC, played DESC LIMIT 50"
                )
                if lib.config().get("enabled", {}).get("nightride", True):
                    seen = {r["id"] for r in recent}
                    recent.extend(
                        r
                        for r in lib.results("home", source="nightride")["items"]
                        if r["id"] not in seen
                    )
                return dict(items=recent)

            self.request(page, radio)
        elif number == 5:
            self.request(
                page,
                lambda: dict(
                    items=[
                        dict(
                            title=name,
                            type="playlist",
                            subtitle=f"{len(ids)} item" + ("s" if len(ids) != 1 else ""),
                        )
                        for name, ids in lib.playlists().items()
                    ]
                ),
            )
        elif number == 6:
            queue = self.player.queue
            self.request(page, lambda: dict(items=queue))
        else:
            self.request(page, lambda: lib.results(page.lower()))

    def search(self, page=None):
        query, kind = self.query, FILTERS[self.kind]
        args = dict(query=query, media_type=kind)
        if page:
            args["page"] = page
        self.request(
            f"{kind.upper()} / {query}", lambda: lib.results("search", **args), child=bool(page)
        )

    def selected(self):
        if self.focus:
            return self.player.current
        return self.rows[self.index] if self.rows else None

    def activate(self, row):
        if self.focus:
            self.player.toggle()
        elif not row:
            return
        elif row["type"] == "playlist":
            self.request(row["title"], lambda: lib.results("playlist", query=row["title"]), True)
        elif row["type"] == "album":
            self.request(row["title"], lambda: lib.results("open", item=row), True)
        elif self.rows is self.player.queue:
            self.player.select(self.index)
        else:
            queue = [r for r in self.rows if r["type"] in ("station", "track")]
            self.player.queue = queue
            self.player.select(sum(r["type"] in ("station", "track") for r in self.rows[: self.index]))

    def input_key(self, key):
        if key == "\x1b":
            self.prompt = ""
        elif key in ("\n", "\r", c.KEY_ENTER):
            text = self.edit.strip()
            prompt, self.prompt = self.prompt, ""
            if not text:
                return
            if prompt == "Search":
                self.query = text
                self.search()
            elif prompt == "Playlist":
                lib.edit(text, "add", [self.playlist_item])
                self.tell("Added to " + text)
            elif prompt == "Scan":
                self.request("Local", lambda: dict(items=lib.scan(text)))
        elif key in (c.KEY_BACKSPACE, "\x7f", "\b"):
            self.edit = self.edit[:-1]
        elif key == "\x15":
            self.edit = ""
        elif key == "\t" and self.prompt == "Search":
            self.kind = (self.kind + 1) % len(FILTERS)
        elif isinstance(key, str) and key.isprintable():
            self.edit += key

    def speed(self, delta):
        self.art.speed = min(len(SPEEDS) - 1, max(0, self.art.speed + delta))
        self.tell(f"Animation {SPEEDS[self.art.speed]:g}x", 1.5)

    def mouse(self):
        try:
            _, mx, my, _, state = c.getmouse()
        except c.error:
            return
        if state & c.BUTTON1_RELEASED:
            self.dragging = False
            return
        if self.help or self.prompt or self.picker is not None:
            return
        if my == self.h - 4 and 10 <= mx < self.w - 12 and state & c.BUTTON1_PRESSED:
            player = self.player
            _, length = player.times()
            if length and not player.live:
                player.seek((mx - 10) * length / max(1, self.w - 23))
            return
        if not self.art_box:
            return
        x, y, w, h = self.art_box
        if not (x <= mx < x + w and y <= my < y + h):
            return
        if state & c.BUTTON4_PRESSED:
            self.speed(1)
        elif state & getattr(c, "BUTTON5_PRESSED", 0):
            self.speed(-1)
        elif state & c.BUTTON3_PRESSED:
            self.handle("m")
        elif state & c.BUTTON1_PRESSED or self.dragging:
            self.art.aim((mx - x) / max(1, w - 1), (my - y) / max(1, h - 1))
            if not self.dragging:
                self.art.burst()
            self.dragging = True

    def handle(self, key):
        p = self.player
        if key == c.KEY_MOUSE:
            self.mouse()
            return
        if key == c.KEY_RESIZE:
            self.dragging = False
            return
        if self.prompt:
            self.input_key(key)
            return
        if key in ("q", "\x04"):
            self.running = False
            return
        if self.picker is not None:
            if key in ("j", c.KEY_DOWN, "k", c.KEY_UP):
                self.picker = (self.picker + (1 if key in ("j", c.KEY_DOWN) else -1)) % len(MODES)
            elif key in ("\n", "\r", c.KEY_ENTER):
                self.art.switch(self.picker)
                self.focus = True
                self.picker = None
            elif key in ("V", "\x1b"):
                self.picker = None
            return
        if self.help or key == "?":
            self.help = not self.help
            return
        row = self.selected()
        if key == "\x1b":
            if self.focus:
                self.focus = False
            elif self.back:
                self.epoch += 1
                self.busy = False
                self.page, self.rows, self.index, self.next_page = self.back.pop()
                self.offset = 0
        elif isinstance(key, str) and key in "123456":
            self.tab(int(key))
        elif key in ("/", "S"):
            self.prompt, self.edit = "Search", ""
            if key == "S":
                self.kind = FILTERS.index("station")
        elif key == "\t" and self.query:
            self.kind = (self.kind + 1) % len(FILTERS)
            self.search()
        elif key == "]" and self.next_page:
            self.search(self.next_page)
        elif key == "i":
            self.prompt, self.edit = "Scan", ""
        elif key == "U":
            enabled = not lib.config().get("startupSound", False)
            lib.setting("startupSound", enabled)
            self.tell("Startup sound / " + ("on" if enabled else "off"))
        elif key == "V":
            self.picker = self.art.mode
        elif key == "z":
            self.art.shuffle = not self.art.shuffle
            self.tell("Shuffle visualizers / " + ("on" if self.art.shuffle else "off"))
        elif key == "v":
            self.focus = not self.focus
        elif key in ("m", "M"):
            if not self.art_box:
                self.focus = True
            self.art.switch((self.art.mode + (1 if key == "m" else -1)) % len(MODES))
            self.art.burst()
        elif key == "b":
            if not self.art_box:
                self.focus = True
            self.art.burst()
        elif key in (",", "."):
            self.speed(1 if key == "." else -1)
        elif key == "c":
            self.theme = (self.theme + 1) % len(THEMES)
            self.colors = palette(self.theme)
            self.screen.clear()
            self.tell("Colors / " + THEMES[self.theme][0], 1.5)
        elif key == "0":
            self.art.reset()
            self.tell("Centered / 1x", 1.5)
        elif self.focus and key in ("h", "j", "k", "l"):
            self.art.aim(
                self.art.u + 0.07 * ((key == "l") - (key == "h")),
                self.art.v + 0.09 * ((key == "j") - (key == "k")),
            )
        elif key in ("\n", "\r", c.KEY_ENTER):
            self.activate(row)
        elif key == " ":
            if p.current:
                p.toggle()
            elif p.queue:
                p.select(0)
            elif row:
                self.activate(row)
        elif key in ("n", "p") and p.queue:
            p.select(p.index + (1 if key == "n" else -1))
        elif key in (c.KEY_LEFT, c.KEY_RIGHT, "<", ">"):
            p.seek(p.times()[0] + (10000 if key in (c.KEY_RIGHT, ">") else -10000))
        elif key in ("+", "-", "="):
            p.volume = min(1, max(0, p.volume + (-0.05 if key == "-" else 0.05)))
            if p.pipeline:
                p.pipeline.props.volume = p.volume
            lib.setting("volume", p.volume)
        elif key == "r":
            p.repeat = not p.repeat
            self.tell("Repeat " + ("on" if p.repeat else "off"))
        elif key == "x":
            p.stop()
            self.finished()
        elif key == "f" and row and "id" in row:
            i = row["id"]
            adding = i not in self.favorites
            lib.favorite(i, adding)
            self.favorites.symmetric_difference_update({i})
            self.tell("Added to favorites" if adding else "Removed from favorites")
        elif key == "a" and row and "id" in row:
            self.playlist_item = row["id"]
            self.prompt, self.edit = "Playlist", ""
        elif key == "e" and row and row["type"] in ("station", "track"):
            p.queue.append(row)
            self.tell("Queued " + row["title"])
        elif key == "s" and self.rows and not self.focus and self.page != "Playlists":
            p.start(self.rows, shuffle=True)
        elif not self.focus and self.rows:
            moves = {
                c.KEY_DOWN: 1,
                c.KEY_UP: -1,
                "j": 1,
                "k": -1,
                c.KEY_NPAGE: self.height,
                c.KEY_PPAGE: -self.height,
                c.KEY_HOME: -len(self.rows),
                c.KEY_END: len(self.rows),
            }
            self.index = min(len(self.rows) - 1, max(0, self.index + moves.get(key, 0)))

    def put(self, y, x, text, color=WHITE, limit=None, bold=False):
        if y < 0 or y >= self.h or x < 0 or x >= self.w:
            return
        width = self.w - x - 1
        if limit is not None:
            width = min(width, limit)
        if width < 1:
            return
        text = str(text)
        if not (text.isascii() and text.isprintable() and len(text) <= width):
            text = fit(text, width)[0]
        try:
            self.screen.addstr(y, x, text, self.colors[color] | (c.A_BOLD if bold else 0))
        except c.error:
            pass  # Terminal resized during the frame.

    def header(self):
        p = self.player
        if self.h >= 28 and self.w >= 72:
            for i, line in enumerate(LOGO):
                self.put(i, 2, line, GOLD if i < 3 else CORAL, bold=True)
            self.put(2, self.w - 22, "TERMINAL  /  AUDIO", CYAN, bold=True)
            self.put(
                3,
                self.w - 22,
                "VOL %3d%%   %s" % (round(p.volume * 100), "LOOP" if p.repeat else "    "),
                DIM,
            )
            return 6
        self.put(0, 1, "K A I R O I F Y", GOLD, bold=True)
        self.put(0, self.w - 12, f"VOL {round(p.volume*100):3}%", CYAN)
        return 2

    def browser(self, top, bottom, width):
        count = len(self.rows)
        counter = f"{self.index+1 if count else 0}/{count}"
        self.put(top, 2, self.page.upper(), CYAN, width - len(counter) - 5, True)
        self.put(top, width - len(counter) - 2, counter, DIM)
        self.height = max(1, bottom - top - 2)
        self.offset = min(self.index, max(self.offset, self.index - self.height + 1))
        if not count:
            text = (
                "Loading..."
                if self.busy
                else {
                    "Local": "Press i to scan a music folder",
                    "Favorites": "Press f on a song or station",
                    "Queue": "Press e on a song to enqueue",
                    "Playlists": "Press a on a track to add it",
                }.get(self.page, "No results. Press / to search.")
            )
            self.put(top + 2, 2, text, DIM, width - 3)
        for i in range(self.offset, min(count, self.offset + self.height)):
            r = self.rows[i]
            y = top + 2 + i - self.offset
            chosen = i == self.index
            playing = self.player.current and r.get("id") == self.player.current["id"]
            if chosen:
                self.put(y, 1, " " * (width - 2), SELECT)
            self.put(
                y,
                2,
                ">" if playing else "*" if r.get("id") in self.favorites else " ",
                SELECT if chosen else GOLD,
            )
            self.put(
                y, 4, r["title"], SELECT if chosen else CYAN if playing else WHITE, width - 14, chosen
            )
            suffix = {"station": "LIVE", "album": "ALBUM", "playlist": "LIST"}.get(r["type"])
            if not suffix:
                suffix = lib.duration(r["durationMillis"]) if r.get("durationMillis") else "SONG"
            self.put(
                y,
                width - 9,
                suffix.rjust(7),
                SELECT if chosen else CORAL if suffix == "LIVE" else DIM,
                7,
            )

    def visual(self, y, x, w, h):
        p = self.player
        self.put(y, x, "NOW PLAYING" if p.current else "STANDBY", CYAN, bold=True)
        mode = MODES[self.art.mode].upper()
        if self.art.mode == 2 and not self.art.levels and p.started:
            mode = "DEMO"
        if self.art.shuffle:
            mode = "~ " + mode
        mode = mode[: max(1, w - 12)]
        self.put(y, x + w - len(mode), mode, GOLD)
        self.art.elapsed = (p.times()[0] / 1000 or self.art.audio.clock) if p.started else 0
        self.art_box = (x, y + 1, w, h - 3)
        self.art.draw(self.put, y + 1, x, w, h - 3, not p.current)
        r = p.current or self.selected()
        if r:
            self.put(y + h - 2, x, r["title"], GOLD, w, True)
            self.put(
                y + h - 1,
                x,
                (
                    p.tag
                    if p.current and p.tag
                    else r.get("subtitle") or r.get("ref", {}).get("sourceId", "")
                ),
                DIM,
                w,
            )
        else:
            self.put(y + h - 2, x, "Press / to find music", GOLD, w)

    def footer(self):
        p = self.player
        now, total = p.times()
        text = p.tag or p.current["title"] if p.current else "Select a track or station"
        status = "LIVE" if p.current and p.live and p.started and not p.paused else self.state.upper()
        self.put(self.h - 5, 1, status, CORAL if status == "LIVE" else CYAN, bold=True)
        self.put(self.h - 5, 11, text, WHITE, self.w - 22, True)
        self.put(
            self.h - 5, self.w - 11, f"{p.index+1 if p.current else 0}/{len(p.queue)}".rjust(9), DIM
        )
        self.put(self.h - 4, 1, lib.duration(now), DIM)
        end = lib.duration(total) if total else "--:--"
        self.put(self.h - 4, self.w - 10, end.rjust(8), DIM)
        size = self.w - 22
        if size > 0:
            self.put(self.h - 4, 10, "-" * size, DIM)
            if total:
                amount = min(size - 1, int(size * now / total))
                self.put(self.h - 4, 10, "=" * amount + "o", GOLD)
            elif p.current:
                self.put(
                    self.h - 4,
                    10 + int((size - 1) * (0.5 + 0.5 * math.sin(self.art.phase * 1.8))),
                    "o",
                    GOLD,
                )
        if self.prompt:
            label = self.prompt
            if label == "Search":
                label += " [" + FILTERS[self.kind] + "]"
            self.put(self.h - 2, 1, label + "> ", GOLD)
            self.put(
                self.h - 2, len(label) + 3, self.edit[-max(1, (self.w - len(label) - 7)) :] + "_", WHITE
            )
            self.put(
                self.h - 1,
                1,
                ("Tab filter   " if self.prompt == "Search" else "")
                + "Enter submit   Esc cancel   Ctrl-U clear",
                DIM,
            )
        else:
            if self.note and time.monotonic() < self.until:
                self.put(self.h - 2, 1, self.note, GOLD)
            elif self.focus:
                self.put(
                    self.h - 2,
                    1,
                    f"{SPEEDS[self.art.speed]:g}x  V scenes  z shuffle  hjkl steer  b burst  c color  , . speed  0 center  click + drag",
                    GOLD,
                )
            elif self.selected():
                r = self.selected()
                self.put(
                    self.h - 2,
                    1,
                    "  /  ".join(
                        filter(
                            None,
                            [
                                r.get("ref", {}).get("sourceId"),
                                r.get("subtitle"),
                                (r.get("license") or {}).get("name"),
                            ],
                        )
                    ),
                    DIM,
                )
            self.put(
                self.h - 1,
                1,
                (
                    "/ Search  S Stations  Space Pause  v Player  m Art  V Scenes  ? Keys  q Quit"
                    if self.w >= 78
                    else (
                        "/ Search  S Stations  Space Pause  v Player  m Art  ? Keys  q Quit"
                        if self.w >= 69
                        else (
                            "/ Find  S FM  v View  m Art  ? Keys  q"
                            if self.w >= 41
                            else "/ Find  S FM  v View  ? Keys  q"
                        )
                    )
                ),
                CYAN,
            )

    def draw(self):
        self.h, self.w = self.screen.getmaxyx()
        self.art_box = None
        self.screen.erase()
        if self.w < 40 or self.h < 16:
            self.put(0, 0, "KAIROIFY  |  q quit", GOLD)
            self.put(2, 0, "Resize to 40 x 16 or larger")
            self.screen.refresh()
            return
        y = self.header()
        if self.picker is not None:
            self.put(y, 2, "VISUALIZERS   /   " + str(len(MODES)) + " scenes", GOLD, bold=True)
            count = self.h - y - 4
            start = max(0, min(self.picker - count // 2, len(MODES) - count))
            for i, name in enumerate(MODES[start : start + count], start):
                selected = i == self.picker
                self.put(
                    y + 2 + i - start,
                    2,
                    ("> " if selected else "  ") + f"{i+1:02}   {name}",
                    CYAN if selected else WHITE,
                    bold=selected,
                )
            self.put(self.h - 1, 1, "Up/down  Enter choose  Esc back", GOLD)
            self.screen.refresh()
            return
        if self.help:
            self.put(y, 1, "KEYS    /    press any key to return", GOLD, bold=True)
            if self.w < 70:
                for j, line in enumerate(
                    [
                        "1 Radio  2 Favs  3 Local  4 History",
                        "5 Playlists   6 Queue    i Scan",
                        "/ Search   S Stations   Tab Filter",
                        "Enter Play/open   ] Page   Esc Back",
                        "Space Pause   n/p Skip   x Stop",
                        "Arrows Move/seek   +/- Volume",
                        "r Repeat   s Shuffle   f Favorite",
                        "a Add to playlist   e Enqueue",
                        "v Full  m Art  V Picker  z Shuffle",
                        "hjkl Steer in full view   b Burst",
                        "c Color   , . Speed   0 Center",
                        "U Startup sound",
                    ]
                ):
                    self.put(y + 2 + j, 1, line)
                self.screen.refresh()
                return
            for j, line in enumerate(
                [
                    "1 Radio   2 Favorites   3 Local   4 History   5 Playlists   6 Queue",
                    "/ Search   S Stations   Tab Filter   ] Next results page",
                    "Up/down or j/k Move   Enter Play/open   Esc Back",
                    "Space Pause   n/p Next/previous   x Stop   +/- Volume",
                    "Left/right Seek 10s   r Repeat   s Shuffle list",
                    "f Favorite   e Enqueue   a Add to playlist   i Scan folder",
                    "v Full   m/M Cycle   V Picker   z Shuffle visualizers   q Quit",
                    "Click + drag or hjkl in full view   b Burst   0 Center",
                    "Click timeline to seek on recordings   U Startup sound",
                    "c Palette   , . or wheel Speed   Right-click Next art",
                    lib.ATTR,
                    lib.URL,
                ]
            ):
                self.put(y + 2 + j, 1, line, DIM if j >= 10 else WHITE)
        else:
            if not self.focus:
                tabs = ["1 Radio", "2 Favs", "3 Local", "4 History", "5 Lists", "6 Queue"]
                if self.w < 60:
                    tabs = ["1 FM", "2 Fav", "3 PC", "4 Log", "5 PL", "6 Q"]
                x = 1
                for i, tab in enumerate(tabs):
                    self.put(y, x, tab, GOLD if self.page == TABS[i] else DIM, bold=self.page == TABS[i])
                    x += len(tab) + (3 if self.w >= 68 else 1)
                y += 2
            bottom = self.h - 6
            if self.focus:
                self.visual(y, 2, self.w - 4, bottom - y)
            elif self.w >= 76 and bottom - y >= 9:
                split = self.w // 2
                self.browser(y, bottom, split)
                for j in range(y, bottom):
                    self.put(j, split, "|", DIM)
                self.visual(y, split + 2, self.w - split - 4, bottom - y)
            else:
                self.browser(y, bottom, self.w)
                if self.h >= 21:
                    self.art.bars(self.put, bottom, 1, self.w - 2, 1, not self.player.current)
            if self.next_page:
                self.put(bottom, 1, "] More results", CYAN)
            self.footer()
        self.screen.refresh()

    def run(self, rows, shuffle, repeat):
        try:
            c.curs_set(0)
        except c.error:
            pass
        if hasattr(c, "set_escdelay"):
            c.set_escdelay(35)
        self.screen.keypad(True)
        try:
            c.mouseinterval(0)
            c.mousemask(
                c.BUTTON1_PRESSED
                | c.BUTTON1_RELEASED
                | c.BUTTON3_PRESSED
                | c.BUTTON4_PRESSED
                | getattr(c, "BUTTON5_PRESSED", 0)
                | c.REPORT_MOUSE_POSITION
            )
        except c.error:
            pass
        self.screen.timeout(50)
        ctx = GLib.MainContext.default()
        p = self.player
        p.repeat = repeat
        previous = time.monotonic()
        try:
            p.welcome()
            if rows:
                p.start(rows, shuffle, after_intro=True)
                self.tab(6)
                self.focus = True
            else:
                self.tab(1)
            while self.running:
                for _ in range(32):
                    if not ctx.iteration(False):
                        break
                now = time.monotonic()
                self.art.tick(min(0.2, now - previous), p.current and p.paused)
                previous = now
                self.draw()
                try:
                    key = self.screen.get_wch()
                except c.error:
                    continue
                try:
                    self.handle(key)
                except (ValueError, OSError) as exc:
                    self.tell(str(exc))
        finally:
            self.epoch += 1
            p.stop()
            try:
                c.mousemask(0)
            except c.error:
                pass


def launch(rows, shuffle, repeat):
    if os.getenv("TERM", "dumb") == "dumb":
        raise ValueError("Use a terminal with cursor support, or run kairoify --help")

    def start(screen):
        Terminal(screen).run(rows, shuffle, repeat)

    c.wrapper(start)
    return 0
