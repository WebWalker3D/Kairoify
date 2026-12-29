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

"""Terminal visualizer API. Coordinates are in character cells, x first."""

from math import sin, cos, pi, sqrt, atan2, hypot, exp
import random
import os
import runpy
from types import SimpleNamespace
from collections import Counter

GOLD, CYAN, DIM, WHITE, CORAL, PURPLE = range(1, 7)
INK = (CYAN, PURPLE, CORAL, GOLD, WHITE)
TAU = 2 * pi
SCENES = {}
CLASSIC = ("Vinyl", "Horizon", "Spectrum", "Warp")


def register(name):
    def install(fn):
        if (
            not name
            or len(name) > 21
            or not name.isascii()
            or not name.isprintable()
            or name in SCENES
            or name in CLASSIC
        ):
            raise ValueError("Invalid or duplicate visualizer")
        SCENES[name] = fn
        return fn

    return install


def plugins():
    errors = []
    for path in os.getenv("KAIROIFY_VISUALIZERS", "").split(os.pathsep):
        if not path:
            continue
        before = SCENES.copy()
        try:
            runpy.run_path(os.path.expanduser(path), init_globals={"register": register})
        except (Exception, SystemExit) as exc:
            SCENES.clear()
            SCENES.update(before)
            errors.append(str(exc))
    return errors


class Canvas:
    def __init__(self, w, h):
        self.w, self.h, self.cells = w, h, {}

    def put(self, x, y, text, color=WHITE):
        x, y = round(x), round(y)
        if y < 0 or y >= self.h or x >= self.w:
            return
        if color not in range(1, 7):
            color = WHITE
        for i, ch in enumerate(text[max(0, -x) : self.w - x], max(x, 0)):
            if " " <= ch <= "~":
                self.cells[i, y] = (ch, int(color))

    def line(self, x, y, X, Y, ch=".", color=DIM):
        n = max(1, round(max(abs(X - x), abs(Y - y))))
        for i in range(n + 1):
            self.put(x + (X - x) * i / n, y + (Y - y) * i / n, ch, color)


SPEEDS = (0.25, 0.5, 1, 1.5, 2, 3)


class Analysis:
    def __init__(self):
        self.reset()

    def reset(self):
        self.packet = (b"", 1, 0)
        self.clock = 0.0
        self.last = -10.0
        self.beats = []
        self.previous = ()
        self.pulse = self.hit = self.sustain = 0.0
        self.pending = False
        self.zoom = 0.0
        self.travel = 0.0
        self.rotation = 0.0

    def samples(self, raw, channels, rate):
        self.packet = raw, channels, rate

    def update(self, bands):
        if self.previous:
            delta = [max(0, x - y) for x, y in zip(bands, self.previous)]
            if delta:
                attack = min(1, sum(delta) / len(delta) * 6)
                self.hit = max(self.hit, attack)
                if (max(delta[:3]) > 0.16 or attack > 0.55) and self.clock - self.last > 0.26:
                    if self.clock - self.last > 1.5:
                        self.beats.clear()
                    self.beats = (self.beats + [self.clock])[-10:]
                    self.last = self.clock
                    self.pending = True
                    self.pulse = 1.0
        self.previous = tuple(bands)
        self.sustain += 0.08 * (sum(bands) / len(bands) - self.sustain)

    def frame(self, art, dt, elapsed):
        raw, channels, rate = self.packet
        pcm = memoryview(raw).cast("f")
        left = pcm[::channels]
        right = pcm[1::channels] if channels > 1 else left
        L = sqrt(sum(x * x for x in left) / max(1, len(left)))
        R = sqrt(sum(x * x for x in right) / max(1, len(right)))
        bands = tuple(art.levels) or (0.0,) * 96
        step = (rate or 44100) / (2 * len(bands))
        low = max(1, round(300 / step))
        high = max(low + 1, round(3500 / step))
        bass = max(bands[:low])
        mid = max(bands[low:high], default=0.0)
        treble = max(bands[high:], default=0.0)
        bpm = 0
        if len(self.beats) >= 3 and self.clock - self.last < 2:
            intervals = sorted(b - a for a, b in zip(self.beats, self.beats[1:]))
            bpm = round(60 / intervals[len(intervals) // 2])
        self.travel += dt * (1 + (bpm or 90) / 120 + bass)
        self.zoom += dt * (0.22 + bass * 1.4)
        self.rotation += dt * (0.7 + 2 * mid + treble)
        f = SimpleNamespace(
            pcm=pcm,
            channels=channels,
            rate=rate,
            bands=bands,
            bass=bass,
            mid=mid,
            treble=treble,
            beat=self.pending,
            pulse=max(self.pulse, art.kick),
            hit=self.hit,
            sustain=self.sustain,
            bpm=bpm,
            balance=(R - L) / (R + L + 1e-9),
            volume=sqrt((L * L + R * R) / 2),
            peak=max(map(abs, pcm), default=0.0),
            elapsed=elapsed,
            t=art.phase,
            dt=dt,
            travel=self.travel,
            zoom=self.zoom,
            rotation=self.rotation,
            u=art.u,
            v=art.v,
            kick=art.kick,
        )
        self.pending = False
        self.hit *= exp(-10 * dt / SPEEDS[art.speed])
        self.pulse *= exp(-6 * dt / SPEEDS[art.speed])
        return f


@register("Duck Rave")
def ducks(c, f, s):
    w, h = c.w, c.h
    if f.beat:
        s["beats"] = s.get("beats", 0) + 1
    b = s.get("beats", 0)
    n = min(max(1, w // 10), 1 + b % 8 + int(f.bass * 4 + f.kick * 4))
    for i in range(w // 2):
        x = i * 2
        height = round((h - 2) * (0.12 + 0.5 * f.bands[i * 96 // w] + 0.08 * sin(f.t * 3 + i)))
        for y in range(height):
            c.put(x, h - 1 - y, "=", INK[(b + i // 4) % 4] if y == height - 1 else DIM)
    for i in range(7):
        x = (i + 0.5) * w / 7
        c.line(x, 0, x + h * sin(f.t * 2 + i) * 2, h - 1, "." if f.pulse < 0.6 else "+", DIM)
    if h > 7:
        c.put(w / 2 - 4, 0, "\\ | o | /", GOLD)
        c.put(w / 2 - 4, 1, (" <[###]> ", " <[o#o]> ")[int(f.t * 5) % 2], WHITE)
        c.put(w / 2 - 4, 2, "  / | \\  ", CYAN)
    for i in range(n):
        wave = sin(5 * f.t + i * 1.7)
        x = max(0, min(w - 9, (i + f.u) * w / n - 4 + wave))
        y = max(
            0,
            min(
                h - 4,
                (h - 4) * (0.45 + 0.55 * f.v) - abs(wave) * (h - 4) * 0.19 - f.pulse * (h - 4) * 0.26,
            ),
        )
        color = INK[(i + b + int(f.t * 1.5)) % 5]
        for j, line in enumerate(
            (
                "    __",
                "   (" + ("*" if f.pulse > 0.5 else "o") + ")>",
                "\\___)  )" if wave > 0 else "(_/ )  )",
                " \\____/ ",
            )
        ):
            c.put(x, y + j, line, color if j != 1 else GOLD)
        c.put(x + 2, y + 4, "/ /" if wave > 0 else "\\ \\", CORAL)
        c.put(x + 8, y - 1, "*" if f.pulse > 0.3 else "+", CYAN)


@register("Event Horizon")
def blackhole(c, f, s):
    r = c.h * (0.17 + 0.06 * f.pulse)
    for i in range(min(1400, c.w * c.h)):
        z = (i * 0.4142 - f.travel * 0.16) % 1
        a = i * 2.4 + f.t * 2 / (0.3 + z)
        d = r * (1 + z * z * (3 + 3 * f.bass))
        x = d * cos(a)
        y = d * 0.38 * sin(a) + x * 0.18 + sin(d * 2 - f.t * 5) * f.pulse
        if x * x + y * y < r * r and sin(a) < 0:
            continue
        if i % 7 == 0 and f.treble > 0.2:
            y += (-1 if i % 2 else 1) * z * c.h * f.treble
            x *= 0.2
        c.put(f.u * (c.w - 1) + 2 * x, f.v * (c.h - 1) + y, "@*+:."[int(z * 5)], INK[4 - int(z * 5)])
    for i in range(100):
        c.put(f.u * (c.w - 1) + 2 * r * cos(i * 0.063), f.v * (c.h - 1) + r * sin(i * 0.063), "o", GOLD)


@register("Digital Rain")
def rain(c, f, s):
    chars = "01$#&?{}%=/\\+"
    for x in range(0, c.w, 2):
        power = f.bands[int(x / c.w * 95)]
        head = s.get(x, x * 37) + f.dt * (3 + power * 18 + f.hit * 30)
        s[x] = head
        length = round(c.h * (0.2 + power * 0.35 + f.mid * 0.4)) + 2
        for j in range(length):
            y = (int(head) - j) % (c.h + length // 2)
            c.put(
                x,
                y,
                chars[(x * 7 + j * 11 + int(head)) % len(chars)],
                WHITE if j == 0 else CYAN if j < length * (0.2 + 0.6 * f.mid) else DIM,
            )
            if f.hit > 0.5 and j % 3 == 0:
                c.put(x + 1, y, "*", GOLD)


@register("Disco Donut")
def torus(c, f, s):
    depth = {}
    a = f.rotation + f.v * pi
    b = 0.5 * f.rotation + f.u * pi
    ca, sa, cb, sb = cos(a), sin(a), cos(b), sin(b)
    scale = min(c.h * 0.96, c.w * 0.48)
    ramp = ".,-~:;=!*#$@"
    n = min(130, max(48, c.h * 5))
    for i in range(n):
        theta = i * TAU / n
        ct, st = cos(theta), sin(theta)
        major = 1.45 + 0.26 * f.mid * sin(5 * theta + f.t)
        for j in range(n // 2):
            phi = j * TAU * 2 / n
            cp, sp = cos(phi), sin(phi)
            tube = 0.51 + 0.41 * f.bass + 0.14 * f.pulse
            r = major + tube * cp
            x, y, z = r * ct, r * st * ca - tube * sp * sa, r * st * sa + tube * sp * ca
            u = round((c.w - 1) / 2 + 2 * scale * (cb * x - sb * y) / (5 - z))
            v = round((c.h - 1) / 2 + scale * (sb * x + cb * y) / (5 - z))
            if z <= depth.get((u, v), -5):
                continue
            depth[u, v] = z
            nx, ny, nz = cp * ct, cp * st * ca - sp * sa, cp * st * sa + sp * ca
            light = max(
                0, min(1, 0.34 + 0.41 * nz - 0.38 * (sb * nx + cb * ny) - 0.26 * (cb * nx - sb * ny))
            )
            c.put(
                u,
                v,
                ramp[round(light * 11)],
                WHITE if light > 0.89 else INK[(i * 6 // n + int(f.t * 2)) % 4],
            )


@register("Fractal Descent")
def fractal(c, f, s):

    # Zoom into the shared vertex of four mirrored Sierpinski triangles.
    scale = 256 * 2 ** (-(f.zoom % 1)) / c.h
    for y in range(c.h):
        v = int(abs(y - f.v * c.h) * scale)
        for x in range(c.w):
            u = int(abs(x - f.u * c.w) * scale * 0.5)
            mask = u & v
            k = mask.bit_length()
            if k > 2:
                c.put(x, y, ".:-=+*#@"[min(7, k - 3)], INK[(k + int(f.treble * 9)) % 5])


def bolt(c, x, y, end, seed):
    rng = random.Random(seed)
    for j in range(y, end):
        dx = rng.choice([-2, -1, 1, 2])
        c.put(x, j, "\\" if dx > 0 else "/", WHITE)
        if j % 4 == 0:
            c.line(x, j, x - dx * 3, j + 3, ".", PURPLE)
        x += dx


def skyline(c, f, quake):
    ground = c.h - 2
    width = max(4, c.w // 32)
    for i, x in enumerate(range(0, c.w, width)):
        amp = f.bands[int(95 * (x / c.w) ** 1.7)]
        top = ground - round((0.18 + 0.22 * sin(i * 7) ** 2 + 0.54 * amp) * ground)
        if quake:
            x += round(4 * f.pulse * sin(47 * f.t + i))
        c.put(x, top, "_" + ("-" * (width - 2)), CYAN)
        c.put(x + 1, top - 1, "!" if i % 3 == 0 else ".", CORAL)
        for y in range(top + 1, ground):
            c.put(x, y, "|", PURPLE)
            for j in range(1, width - 1, 2):
                lit = (j * 31 + y * 7 + i * 17) % 23 < amp * 23
                c.put(x + j, y, "#" if lit else ".", GOLD if lit else DIM)
    c.put(0, ground, "=" * c.w, DIM)
    if quake:
        for x in range(c.w):
            c.put(x, ground - (1 + f.bass * c.h * 0.38) * sin(x * 0.32 - f.travel * 6), "~", CORAL)
    else:
        for i in range(6):
            c.put((i * 37 + f.travel * 7) % c.w, ground + 1, "o=>", CORAL if i % 2 else GOLD)
        if f.pulse > 0.55 and (f.bass > 0.45 or f.kick):
            bolt(c, int(f.u * c.w), 0, ground, int(f.t * 10))


@register("Frequency City")
def city(c, f, s):
    skyline(c, f, False)


@register("Inferno")
def fire(c, f, s):
    rng = random.Random(int(f.t * 20))
    heat = s.get("heat", {})
    if f.t >= s.get("next", 0):
        wind = round(f.balance * 2 + 2 * f.u - 1)
        fresh = {(x, c.h): rng.random() * 0.5 + 0.45 + f.hit + f.kick for x in range(c.w)}
        for y in range(c.h - 1, -1, -1):
            for x in range(c.w):
                i = (x + wind + rng.randrange(-1, 2)) % c.w
                temp = (heat.get((i, y + 1), 0) + heat.get(((i + 1) % c.w, y + 1), 0)) * 0.5
                if temp > 0:
                    fresh[x, y] = temp - rng.random() * 3 / (c.h * (0.35 + f.bass))
        s["heat"] = heat = fresh
        s["next"] = f.t + 0.035
    for (x, y), v in heat.items():
        if v > 0:
            k = min(7, int(v * 8))
            c.put(x, y, ".:-=+*#@"[k], (DIM, PURPLE, CORAL, CORAL, GOLD, GOLD, WHITE, WHITE)[k])


@register("Audio Genesis")
def life(c, f, s):
    live = s.setdefault("cells", set())
    if f.t >= s.get("next", 0):
        neighbors = Counter(
            ((x + i) % c.w, (y + j) % c.h)
            for x, y in live
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
            if i or j
        )
        live = {p for p, n in neighbors.items() if n == 3 or (n == 2 and p in live)}
        s["cells"] = live
        s["next"] = f.t + 0.14
    if f.beat or f.kick > 0.7 or not live or f.t >= s.get("seed", 0):
        for i in range(1 + int(6 * f.pulse)):
            x = int(c.w * f.u + f.t * 7 + f.bands[i * 7] * 37 + i * 13)
            y = int(c.h * f.v + f.mid * 17 + i * 5)
            live.update(
                ((x + a) % c.w, (y + b) % c.h) for a, b in [(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)]
            )
        s["seed"] = f.t + 1
    for x, y in live:
        c.put(x, y, "o" if (x + y) % 3 else "@", INK[(x // 8 + y // 5) % 5])


@register("Kaleidoscope")
def kaleido(c, f, s):
    for j, energy in enumerate((f.bass, f.mid, f.treble)):
        for i in range(320):
            a = i * TAU / 320
            d = c.h * (0.13 + 0.11 * j + 0.1 * energy + 0.075 * cos(8 * a + f.t * (j + 1)))
            a += f.t * 0.26 * (-1) ** j
            c.put(f.u * c.w + 2 * d * cos(a), f.v * c.h + d * sin(a), "*+o"[j], INK[j])


@register("Sonic Terrain")
def terrain(c, f, s):
    rows = s.setdefault("rows", [])
    if f.travel >= s.get("next", 0):
        rows.insert(0, f.bands)
        del rows[20:]
        s["next"] = f.travel + 0.22
    for j in range(20):
        z = 1 / (1.1 - 0.045 * (j + (f.travel / 0.22) % 1))
        bands = rows[min(j, len(rows) - 1)]
        last = None
        for i in range(49):
            x = c.w * (f.u + (i / 48 - 0.5) * z)
            y = c.h * (
                0.25 + z * (0.22 - 0.12 * bands[i * 95 // 48] - 0.05 * sin(i * 0.5 + j * 0.3 + f.travel))
            )
            if last:
                c.line(*last, x, y, "~" if j < 8 else "-", DIM if j < 8 else CYAN)
            c.put(x, y, "+", GOLD if bands[i * 95 // 48] > 0.6 else PURPLE)
            last = x, y


@register("Cosmogenesis")
def galaxy(c, f, s):
    for i in range(min(1600, c.w * c.h)):
        d = (i * 0.618034 % 1) ** 1.5
        a = TAU * (i % 4) / 4 + d * 5 + f.t / (1 + d) + 0.24 * sin(37 * i)
        r = d * c.h * 0.78
        x = r * cos(a)
        y = r * sin(a) * 0.48 + x * 0.22
        c.put(
            c.w * f.u + x * 2,
            c.h * f.v + y,
            "*" if i % 41 == 0 else "+" if i % 13 == 0 else ".",
            WHITE if i % 17 == 0 else PURPLE if i % 10 < 10 * f.sustain else DIM,
        )
    if f.pulse > 0.05:
        for i in range(40):
            r = c.h * (1 - f.pulse) * 0.6
            c.put(c.w * f.u + 2 * r * cos(i * 0.157), c.h * f.v + r * sin(i * 0.157), "*", GOLD)


@register("Earthquake")
def quake(c, f, s):
    skyline(c, f, True)


@register("Fluid Dynamics")
def smoke(c, f, s):
    cloud = s.setdefault("cloud", [(i * 0.618 % 1, i * 0.387 % 1) for i in range(650)])
    for i, (x, y) in enumerate(cloud):
        dx, dy = x - f.u, y - f.v
        spin = (0.06 + f.bass * 0.13) / (0.03 + dx * dx + dy * dy)
        x = (x + f.dt * (0.09 * sin(13 * y + f.t) - dy * spin)) % 1
        y = (y + f.dt * (dx * spin - 0.12 + 0.1 * cos(x * 12 + f.t))) % 1
        cloud[i] = x, y
        c.put(x * c.w, y * c.h, ".:~"[i % 3], CYAN if i % 5 == 0 else PURPLE if f.treble > 0.4 else DIM)


@register("DNA Helix")
def dna(c, f, s):
    for x in range(c.w):
        a = x * (0.16 + f.balance * 0.09) + f.rotation
        y = sin(a) * c.h * (0.31 + 0.11 * f.bass)
        mid = f.v * c.h
        if x % 4 == 0:
            c.line(x, mid - y, x, mid + y, ":", DIM)
        c.put(x, mid + y, "O" if cos(a) > 0 else "o", CYAN)
        c.put(x, mid - y, "O" if cos(a) < 0 else "o", CORAL)


@register("Pong Orchestra")
def pong(c, f, s):
    t = f.travel * 0.35

    def bounce(n):
        return 1 - abs(n % 2 - 1)

    x = 2 + bounce(t) * (c.w - 5)
    y = bounce(t * 1.47 + 0.25) * (c.h - 1)
    for j in range(0, c.h, 2):
        c.put(c.w // 2, j, ":", DIM)
    for k in range(2):
        target = bounce((round((t - k) / 2) * 2 + k) * 1.47 + 0.25) * (c.h - 1)
        pos = s.get(k, y)
        pos += (target - pos) * min(1, 9 * f.dt)
        s[k] = pos
        for i in range(-1, 2):
            c.put(1 + k * (c.w - 3), pos + i, "#", INK[k])
    c.put(x, y, "@" if f.pulse > 0.3 else "o", GOLD)


@register("Aquarium")
def fish(c, f, s):
    for i in range(max(3, c.h // 2)):
        speed = 2 + 10 * f.bands[i * 7 % 96]
        x = (s.get(i, i * 31) + speed * f.dt) % (c.w + 9)
        s[i] = x
        y = (i * 7 + sin(f.t + i)) % c.h
        c.put(x - 8 if i % 2 else c.w - x, y, "><(((o>" if i % 2 else "<o)))><", INK[i % 5])
    if f.beat or f.hit > 0.45 or f.kick > 0.6:
        s["bubble"] = f.t
    for i in range(14):
        age = f.t - s.get("bubble", -10)
        c.put((i * 43 + sin(age * 3 + i)) % c.w, c.h - age * (5 + i), "o", CYAN)


@register("Nebula Tunnel")
def tunnel(c, f, s):
    for j in range(14):
        z = (j + f.travel * 1.8) % 14
        for i in range(80):
            a = i * TAU / 80 + z * 0.08 + f.t
            wave = f.pcm[int(i * len(f.pcm) / 80)] if f.pcm else 0
            r = c.h * 0.044 * exp(z * 0.21) * (1 + 0.5 * wave + 0.09 * cos(5 * a + f.t))
            c.put(c.w * f.u + 2 * r * cos(a), c.h * f.v + r * sin(a), ".+o#"[int(z / 4)], INK[j % 5])


@register("Rube Goldberg")
def machine(c, f, s):
    r = min(c.w / 17, c.h * 0.28)
    cy = c.h * 0.57
    for i in range(3):
        cx = c.w / 2 + (i - 1) * 4 * r
        t = (-1) ** i * f.rotation + i * 0.26
        for j in range(72):
            a = t + j * TAU / 72
            size = r * (1 if (j // 3) % 2 else 0.84)
            c.put(cx + 2 * size * cos(a), cy + size * sin(a), "#", INK[i])
        for j in range(4):
            a = t + j * pi / 2
            c.line(cx, cy, cx + 1.6 * r * cos(a), cy + 0.8 * r * sin(a), "+", DIM)
        pin = (cx + r * cos(t), cy + 0.5 * r * sin(t))
        if i:
            c.line(*prev, *pin, "=", GOLD)
        prev = pin
        c.put(*pin, "@", WHITE)
    angle = 0.8 * sin(f.rotation)
    end = (c.w / 2 + 2 * r * sin(angle), r * cos(angle))
    c.line(c.w / 2, 0, *end, "|", CYAN)
    c.put(*end, "O", GOLD)


@register("Lightning Storm")
def storm(c, f, s):
    for i in range(c.w * 2):
        c.put((i * 71 + f.t * 6) % c.w, (i * 3.71 + f.t * 12) % c.h, "/", DIM)
    if max(f.pulse, f.hit) > 0.22:
        for i in range(1 + round(f.hit * 4)):
            bolt(c, int((c.w * f.u + i * 29) % c.w), 0, c.h, int(f.t * 12) + i)


@register("ASCII Earth")
def earth(c, f, s):
    # Coarse continent outlines as overlapping longitude/latitude ellipses.
    land = [
        (-105, 48, 44, 26),
        (-90, 22, 15, 12),
        (-61, -13, 20, 28),
        (-70, -39, 9, 16),
        (-40, 72, 14, 14),
        (17, 14, 31, 23),
        (26, -12, 16, 23),
        (67, 52, 85, 24),
        (82, 27, 15, 20),
        (114, 26, 22, 20),
        (135, -25, 21, 14),
    ]
    r = min(c.h * 0.43, c.w * 0.22)
    for y in range(c.h):
        for x in range(c.w):
            a, b = (x - c.w * f.u) / (2 * r), (c.h * f.v - y) / r
            if a * a + b * b > 1:
                continue
            z = sqrt(1 - a * a - b * b)
            lon = (atan2(a, z) * 180 / pi + f.t * 19 + 180) % 360 - 180
            lat = atan2(b, hypot(a, z)) * 180 / pi
            dry = lat < -70 or any(
                ((lon - u) / w) ** 2 + ((lat - v) / h) ** 2 < 1 for u, v, w, h in land
            )
            c.put(x, y, ("#" if dry else "~") if z - a > 0.4 else ".", GOLD if dry else CYAN)
    for x in range(c.w):
        c.put(
            x,
            c.h * f.v - r + r * 0.18 * sin(f.t * 3 + x * 0.22) * (1 + f.treble * 3),
            "*" if f.mid > 0.3 else ".",
            PURPLE,
        )


@register("Flocking")
def flock(c, f, s):
    birds = s.setdefault(
        "birds", [(i * 0.618 % 1, i * 0.419 % 1, cos(i) * 0.12, sin(i) * 0.12) for i in range(220)]
    )
    buckets = {}
    for b in birds:
        buckets.setdefault((int(b[0] * 10), int(b[1] * 10)), []).append(b)
    updated = []
    for x, y, vx, vy in birds:
        ax, ay = (f.u - x) * 0.15, (f.v - y) * 0.15
        for X, Y, V, W in buckets[int(x * 10), int(y * 10)]:
            dx, dy = X - x, Y - y
            k = 0.7 - 0.001 / (dx * dx + dy * dy + 0.00005)
            ax += dx * k + (V - vx) * 0.45
            ay += dy * k + (W - vy) * 0.45
        vx += f.dt * (ax + 0.16 * cos(f.t))
        vy += f.dt * (ay + 0.16 * sin(f.t))
        speed = (0.09 + 0.12 * f.mid + 0.18 * f.pulse) / max(0.001, hypot(vx, vy))
        vx *= speed
        vy *= speed
        updated.append(((x + vx * f.dt) % 1, (y + vy * f.dt) % 1, vx, vy))
        c.put(x * c.w, y * c.h, "v" if vy > 0 else "^", CYAN if vx > 0 else GOLD)
    s["birds"] = updated


@register("The Last 10%")
def progress(c, f, s):
    p = min(99.99, 90 + 9.96 * (1 - exp(-f.travel * 0.06)) + 0.08 * f.pulse)
    w = c.w - 4
    n = min(w - 1, int(w * p / 100))
    label = f"{p:.2f}%"
    c.put((c.w - len(label)) // 2, c.h // 2 - 1, label, GOLD)
    c.put(1, c.h // 2, "[" + "=" * n + ">" + " " * (w - n - 1) + "]", INK[int(f.t * 2 + f.bass * 4) % 5])
    if c.w >= 24:
        c.put(c.w // 2 - 10, c.h // 2 + 1, "Finishing touches...", DIM)
