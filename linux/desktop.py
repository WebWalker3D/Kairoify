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

import math
import subprocess
import sys
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk, Gio, GLib, Pango
import library as lib
from player import Player, background

CSS = b"""
window, .base { background: #0f1014; color: #ecedef; }
.rail, .player { background: #181a20; padding: 16px; }
.player { border-top: 1px solid #30333b; }
.page { padding: 22px 28px 10px; }
label { font-size: 14px; }
.heading { font-size: 30px; font-weight: 800; }
.brand { font-size: 23px; font-weight: 800; }
.strong { font-weight: 700; }
.small { color: #a3a7b0; font-size: 12px; }
.kicker { color: #5ec8d8; font-weight: 800; letter-spacing: 1.5px; font-size: 11px; }
button, entry, dropdown button { background: #23262e; color: #ecedef; border: none;
  box-shadow: none; text-shadow: none; border-radius: 9px; padding: 7px 12px; }
button:hover { background: #343945; }
button.nav { background: transparent; padding: 11px 12px; }
button.filter:checked, button.nav:hover, button.active { background: #3a2e14; color: #ffb547; }
button.primary { background: #ffb547; color: #1a1200; font-weight: 800; }
button.primary:hover { background: #ffca77; }
button.song { background: transparent; padding: 9px 6px; }
button.song:hover { background: #23262e; }
.row { border-bottom: 1px solid #23262e; padding: 4px 0; }
.amber { color: #ffb547; }
scale highlight { background: #ffb547; }
scale trough { background: #343945; }
"""


def box(vertical=False, spacing=8, style=None):
    widget = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing
    )
    if style:
        widget.add_css_class(style)
    return widget


def label(text, style="", expand=False):
    widget = Gtk.Label(label=text, xalign=0, hexpand=expand)
    if expand:
        widget.set_ellipsize(Pango.EllipsizeMode.END)
        widget.set_max_width_chars(45)
    for name in style.split():
        widget.add_css_class(name)
    return widget


def button(text, fn, style="", icon=None):
    b = Gtk.Button(valign=Gtk.Align.CENTER)
    if icon:
        b.set_icon_name(icon)
        b.set_tooltip_text(text)
        b.update_property([Gtk.AccessibleProperty.LABEL], [text])
    else:
        b.set_label(text)
    for name in style.split():
        b.add_css_class(name)
    b.connect("clicked", lambda _: fn())
    return b


def clear(widget):
    while widget.get_first_child():
        widget.remove(widget.get_first_child())


class Window:
    def __init__(self, app):
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
        self.win = Gtk.ApplicationWindow(
            application=app, title="Kairoify", default_width=1130, default_height=760
        )
        self.win.set_icon_name("kairoify")
        self.player = Player(self.notice, self.finished)
        self.keys = None
        if sys.platform == "linux":
            from media import MediaKeys

            self.keys = MediaKeys(self)
        self.version = 0
        self.rows = []
        self.sources = []
        self.active = None
        self.lyric_rows = []
        shell = box(True, 0)
        self.win.set_child(shell)
        upper = box(False, 0)
        shell.append(upper)
        side = box(True, 6, "rail")
        upper.append(side)
        brand = box()
        brand.append(Gtk.Image.new_from_file(str(lib.ROOT / "icon.png")))
        brand.get_first_child().set_pixel_size(46)
        brand.append(label("Kairoify", "brand"))
        side.append(brand)
        self.nav = {}
        for name, icon, fn in [
            ("Home", "go-home-symbolic", self.home),
            ("Explore", "find-location-symbolic", self.explore),
            ("Radio globe", "network-workgroup-symbolic", self.globe),
            ("Favorites", "starred-symbolic", lambda: self.load("Favorites", "favorites")),
            ("On this PC", "folder-music-symbolic", lambda: self.load("On this PC", "local")),
            ("Playlists", "view-list-symbolic", self.playlists),
            ("History", "document-open-recent-symbolic", lambda: self.load("History", "history")),
            ("Queue", "media-playlist-consecutive-symbolic", self.queue),
            ("Settings", "preferences-system-symbolic", self.settings),
        ]:
            if name in ("Home", "Favorites"):
                title = label("DISCOVER" if name == "Home" else "LIBRARY", "kicker")
                title.set_margin_top(18)
                side.append(title)
            if name == "Settings":
                side.append(Gtk.Box(vexpand=True))
            b = button("", fn, "nav")
            content = box(False, 12)
            content.append(Gtk.Image.new_from_icon_name(icon))
            content.append(label(name))
            b.set_child(content)
            side.append(b)
            self.nav[name] = b
        side.append(Gtk.LinkButton.new_with_label(lib.URL, "Powered by Kairoify"))
        side.append(label("© 2026 WebWalker3D", "small"))
        page = box(True, 13, "page")
        page.set_hexpand(True)
        upper.append(page)
        search = box()
        self.entry = Gtk.Entry(
            placeholder_text="Search music, stations, podcasts or paste a link", hexpand=True
        )
        self.entry.connect("activate", lambda _: self.search())
        search.append(self.entry)
        search.append(button("Search", self.search, "primary"))
        page.append(search)
        self.search_type = "all"
        self.search_context = None
        self.search_cache = {}
        filters = box(False, 6)
        self.filters = {}
        for key, title in (
            ("all", "All"),
            ("song", "Songs"),
            ("album", "Albums"),
            ("station", "Stations"),
        ):
            chip = Gtk.ToggleButton(label=title)
            chip.add_css_class("filter")
            if key == "all":
                chip.set_active(True)
            else:
                chip.set_group(self.filters["all"])
            chip.connect("toggled", self.change_filter, key)
            self.filters[key] = chip
            filters.append(chip)
        page.append(filters)
        self.heading = label("Home", "heading", True)
        page.append(self.heading)
        self.tools = box()
        page.append(self.tools)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.list = box(True, 3)
        self.scroll.set_child(self.list)
        page.append(self.scroll)
        self.status = label("", "small", True)
        page.append(self.status)
        shell.append(self.controls())
        self.win.connect("close-request", self.close)
        GLib.timeout_add(400, self.tick)
        self.home()
        self.win.present()
        self.player.welcome()

    def close(self, *_):
        self.version += 1
        self.player.stop()
        return False

    def screen(self, name, section=None):
        self.version += 1
        self.search_context = None
        self.heading.set_text(name)
        self.status.set_text("")
        self.rows = []
        self.lyric_rows = []
        clear(self.tools)
        clear(self.list)
        self.scroll.get_vadjustment().set_value(0)
        for key, b in self.nav.items():
            b.remove_css_class("active")
            if key == (section or name):
                b.add_css_class("active")

    def task(self, work, done, text="Loading…"):
        self.status.set_text(text)
        version = self.version

        def finish(value):
            if self.version == version:
                self.status.set_text("")
                done(value)

        background(
            work, finish, lambda error: self.status.set_text(error) if version == self.version else None
        )

    def home(self):
        self.screen("Home")
        self.tools.append(
            button("Discover all sources", lambda: self.load("Discover", "home"), "primary")
        )
        self.tools.append(button("Add music folder", self.folder))
        recent = lib.results("history")["items"]
        if recent:
            self.section("RECENTLY PLAYED")
            self.render(recent[:4])
            artist = next((r for r in recent if r.get("artists")), None)
            if artist:
                self.list.append(
                    button(
                        "Because you play " + artist["artists"][0],
                        lambda: self.load("Free radio", "radio", item=artist),
                    )
                )
        if not lib.config().get("enabled", {}).get("nightride", True):
            return
        self.section("LIVE RADIO   /   NIGHTRIDE FM")
        self.task(lambda: lib.results("home", source="nightride"), lambda d: self.render(d["items"]))

    def section(self, name):
        title = label(name, "kicker")
        title.set_margin_top(13)
        title.set_margin_bottom(5)
        self.list.append(title)

    def change_filter(self, chip, key):
        if not chip.get_active():
            return
        self.search_type = key
        query = self.entry.get_text().strip()
        if query and self.search_context and self.search_context[0] == query:
            self.load(query, "search", source=self.search_context[1], query=query)
        elif query:
            self.search()
        else:
            self.entry.grab_focus()

    def search(self, source=""):
        self.search_cache.clear()
        query = self.entry.get_text().strip()
        if query:
            self.load(query, "search", source=source, query=query)
        else:
            self.entry.grab_focus()

    def load(self, name, op, **args):
        self.screen(name, "Playlists" if op == "playlist" else None)

        if op == "search":
            query = args["query"].strip()
            source = args.get("source", "")
            self.entry.set_text(query)
            self.search_context = (query, source)
            kind = self.search_type
            # Keep one query in memory. A station-only request skips unrelated music services.
            scope = "station" if kind == "station" and not source else "all"
            cache_key = (query, source, args.get("page"))
            if cache_key != self.search_cache.get("key"):
                self.search_cache = {"key": cache_key}
            args["media_type"] = scope

        def show(data):
            if op == "search":
                data = lib.filter_search(data, query, kind)
            self.rows = data["items"]
            if op == "local":
                self.tools.append(button("Add folder", self.folder))
            if op == "playlist":
                self.tools.append(button("Edit", lambda: self.edit_list(name)))
            if any(r["type"] != "album" for r in self.rows):
                self.tools.append(button("Play all", lambda: self.play(self.rows), "primary"))
                self.tools.append(button("Shuffle", lambda: self.play(self.rows, True)))
            if data.get("next"):
                self.tools.append(
                    button("Next page", lambda: self.load(name, op, **dict(args, page=data["next"])))
                )
            self.render(self.rows, playlist=name if op == "playlist" else None)
            errors = data.get("errors", [])
            self.status.set_text(
                f"{len(self.rows)} items"
                + ("   •   Unavailable: " + ", ".join(errors) if errors else "")
            )
            if not self.rows:
                message = "Nothing here yet."
                if op == "search":
                    message = (
                        "No matching results."
                        if kind == "all"
                        else f"No matching {self.filters[kind].get_label().lower()}. Try All or a shorter search."
                    )
                self.list.append(label(message, "small"))

        if op != "search":
            self.task(lambda: lib.results(op, **args), show)
            return
        cached = self.search_cache.get("all") or self.search_cache.get(scope)
        if cached is not None:
            show(cached)
            return

        def received(data):
            self.search_cache[scope] = data
            show(data)

        self.task(lambda: lib.collect("search", **args), received, "Searching…")

    def render(self, rows, start=0, playlist=None):
        for idx, r in enumerate(rows[start : start + 50], start):
            line = box(False, 5, "row")
            action = button("", lambda row=r: self.activate(row), "song")
            info = box(False, 14)
            kind = r["type"]
            icon = {
                "station": "network-wireless-symbolic",
                "album": "folder-symbolic",
                "track": "audio-x-generic-symbolic",
            }[kind]
            image = Gtk.Image.new_from_icon_name(icon)
            image.add_css_class("amber")
            info.append(image)
            meta = box(True, 3)
            meta.append(label(r["title"], "strong", True))
            detail = [r.get("subtitle"), r["ref"]["sourceId"], (r.get("license") or {}).get("name")]
            if r.get("plays"):
                detail.append(str(r["plays"]) + (" play" if r["plays"] == 1 else " plays"))
            meta.append(label("  ·  ".join(filter(None, detail)), "small", True))
            info.append(meta)
            if r.get("durationMillis"):
                info.append(label(lib.duration(r["durationMillis"]), "small"))
            elif kind == "station":
                info.append(label("LIVE", "kicker"))
            action.set_child(info)
            line.append(action)
            if playlist:
                if idx:
                    line.append(
                        button(
                            "Move up",
                            lambda i=idx: self.reorder(playlist, "move", [i + 1, i]),
                            icon="go-up-symbolic",
                        )
                    )
                line.append(
                    button(
                        "Remove",
                        lambda i=idx: self.reorder(playlist, "remove", [i + 1]),
                        icon="list-remove-symbolic",
                    )
                )
            fav = Gtk.ToggleButton(active=bool(lib.lookup(r["id"])["favorite"]), valign=Gtk.Align.CENTER)
            fav.set_label("♥" if fav.get_active() else "♡")
            fav.set_tooltip_text("Favorite")
            fav.connect("toggled", self.like, r["id"])
            line.append(fav)
            line.append(button("More", lambda row=r: self.actions(row), icon="view-more-symbolic"))
            self.list.append(line)
        if len(rows) > start + 50:

            def more(b):
                self.list.remove(b)
                self.render(rows, start + 50, playlist)

            b = Gtk.Button(label="Show more")
            b.connect("clicked", more)
            self.list.append(b)

    def reorder(self, name, op, args):
        lib.edit(name, op, args)
        self.load(name, "playlist", query=name)

    def like(self, b, i):
        lib.favorite(i, b.get_active())
        b.set_label("♥" if b.get_active() else "♡")

    def activate(self, r):
        if r["type"] == "album":
            self.load(r["title"], "open", item=r)
        else:
            self.play([r])

    def play(self, rows, shuffle=False, after_intro=False):
        try:
            self.player.start(rows, shuffle, after_intro)
        except ValueError as error:
            self.status.set_text(str(error))

    def queue(self):
        self.screen("Queue")
        self.render(self.player.queue)

    def folder(self):
        chooser = Gtk.FileChooserNative(
            title="Add music folder", transient_for=self.win, action=Gtk.FileChooserAction.SELECT_FOLDER
        )

        def selected(dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                folder = dialog.get_file().get_path()
                self.task(
                    lambda: lib.scan(folder),
                    lambda _: self.load("On this PC", "local"),
                    "Reading audio tags…",
                )
            dialog.destroy()

        chooser.connect("response", selected)
        chooser.show()

    def popup(self, title):
        w = Gtk.Window(title=title, transient_for=self.win, modal=True, default_width=410)
        content = box(True, 10, "page")
        w.set_child(content)
        w.present()
        return w, content

    def form(self, title, fields, callback):
        w, content = self.popup(title)
        entries = []
        for name in fields:
            entry = Gtk.Entry(placeholder_text=name, visibility=name not in ("Password", "API key"))
            content.append(entry)
            entries.append(entry)
        warning = label("", "small", True)
        content.append(warning)

        def submit():
            try:
                callback(*[e.get_text() for e in entries])
                w.close()
            except Exception as error:
                warning.set_text(str(error))

        content.append(button(title, submit, "primary"))
        if entries:
            entries[-1].connect("activate", lambda _: submit())

    def actions(self, row):
        w, content = self.popup(row["title"])

        def option(name, fn):
            def run():
                w.close()
                fn()

            content.append(button(name, run))

        if row["type"] != "album":
            option("Add to queue", lambda: self.player.queue.append(row))
        option("Add to playlist", lambda: self.choose_list(row))
        if row["type"] == "track":
            option("Free radio", lambda: self.load("Free radio", "radio", item=row))
            if row["ref"]["sourceId"] == "youtube":
                option("Related songs", lambda: self.load("Related", "related", item=row))
            option("Lyrics & captions", lambda: self.words(row))
            if row["ref"]["sourceId"] == "local":
                option("Transcribe locally · 60 MB model on first use", lambda: self.words(row, True))
        url = row.get("pageUrl") or row.get("homepage")
        if url and url.startswith(("https://", "http://")):
            content.append(Gtk.LinkButton.new_with_label(url, "Open original"))
        content.append(label("Library ID  " + str(row["id"]), "small"))

    def choose_list(self, row):
        w, content = self.popup("Add to playlist")

        def add(name):
            lib.edit(name, "add", [row["id"]])
            w.close()
            self.status.set_text("Added to " + name)

        for name in lib.playlists():
            content.append(button(name, lambda n=name: add(n)))
        content.append(button("New playlist", lambda: self.form("Create", ["Name"], add), "primary"))

    def playlists(self):
        self.screen("Playlists")

        def create(name):
            lib.edit(name, "create")
            self.playlists()

        self.tools.append(
            button("New playlist", lambda: self.form("Create", ["Name"], create), "primary")
        )
        self.tools.append(button("Import", self.import_list))
        for name, ids in lib.playlists().items():
            self.list.append(
                button(f"{name}   ·   {len(ids)}", lambda n=name: self.load(n, "playlist", query=n))
            )

    def edit_list(self, name):
        w, content = self.popup(name)

        def change(action, args):
            lib.edit(name, action, args)
            w.close()
            self.playlists()

        content.append(
            button("Rename", lambda: self.form("Rename", ["Name"], lambda n: change("rename", [n])))
        )
        content.append(
            button(
                "Delete playlist",
                lambda: self.form("Confirm deletion", [], lambda: change("delete", [])),
            )
        )

    def import_list(self):
        w, content = self.popup("Import playlist")
        name = Gtk.Entry(placeholder_text="Playlist name")
        content.append(name)
        content.append(label("Paste a playlist URL or Artist - Title lines", "small"))
        text = Gtk.TextView(height_request=160, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        content.append(text)

        def submit():
            title = name.get_text().strip()
            query = text.get_buffer().props.text.strip()
            if title and query:
                w.close()

                def done(data):
                    lib.edit(title, "add", [r["id"] for r in data["items"]])
                    self.playlists()
                    self.status.set_text(
                        f"Imported {len(data['items'])} tracks  ·  {data['missed']} unmatched"
                    )

                self.task(lambda: lib.results("import", query=query), done, "Finding recordings…")

        content.append(button("Import", submit, "primary"))

    def explore(self):
        self.screen("Explore")

        def show(sources):
            for s in sources:
                if not s["enabled"]:
                    continue
                line = box(False, 6, "row")
                line.append(label(s["title"], "strong", True))
                line.append(button("Home", lambda v=s: self.load(v["title"], "home", source=v["id"])))
                line.append(
                    button(
                        "Search",
                        lambda v=s: self.form(
                            "Search",
                            ["Search " + v["title"]],
                            lambda q: self.load(q, "search", source=v["id"], query=q),
                        ),
                    )
                )
                if s["browse"]:
                    line.append(button("Browse", lambda v=s: self.facets(v)))
                self.list.append(line)

        self.tools.append(button("Browse all", lambda: self.load("Discover", "home"), "primary"))
        self.task(lambda: lib.catalog("sources"), show)

    def facets(self, s):
        self.screen(s["title"], "Explore")

        def show(rows):
            def batch(start):
                for r in rows[start : start + 60]:
                    self.list.append(
                        button(
                            r["kind"].title() + "    " + r["title"],
                            lambda v=r: self.load(
                                v["title"], "browse", source=s["id"], kind=v["kind"], query=v["value"]
                            ),
                        )
                    )
                if len(rows) > start + 60:
                    more = Gtk.Button(label="More")
                    more.connect("clicked", lambda b: (self.list.remove(b), batch(start + 60)))
                    self.list.append(more)

            batch(0)

        self.task(lambda: lib.catalog("facets", source=s["id"]), show)

    def globe(self):
        self.screen("Radio globe")
        self.tools.append(label("Drag to rotate   ·   Select a station to listen", "small"))

        def show(points):
            area = Gtk.DrawingArea(content_height=420, hexpand=True)
            self.list.append(area)
            view = [0.5, 0]
            dots = []

            def draw(_, cr, width, height):
                dots.clear()
                radius = min(width, height) / 2 - 10
                cr.translate(width / 2, height / 2)
                cr.arc(0, 0, radius, 0, math.tau)
                cr.set_source_rgb(0.09, 0.15, 0.20)
                cr.fill_preserve()
                cr.set_source_rgb(0.37, 0.78, 0.85)
                cr.stroke()
                a, b = view
                for p in points:
                    lat = math.radians(p["lat"])
                    lon = math.radians(p["lon"]) - b
                    z = math.cos(lat) * math.cos(lon)
                    if math.sin(a) * math.sin(lat) + math.cos(a) * z <= 0:
                        continue
                    x = radius * math.cos(lat) * math.sin(lon)
                    y = radius * (math.sin(a) * z - math.cos(a) * math.sin(lat))
                    dots.append((x + width / 2, y + height / 2, p["item"]))
                    cr.arc(x, y, 2, 0, math.tau)
                    cr.set_source_rgba(1, 0.71, 0.28, 0.82)
                    cr.fill()

            area.set_draw_func(draw)
            drag = Gtk.GestureDrag()
            origin = []

            def begin(_, x, y):
                origin[:] = view

            def move(_, dx, dy):
                view[:] = [max(-1.57, min(1.57, origin[0] + dy / 180)), origin[1] - dx / 180]
                area.queue_draw()

            def near(x, y):
                return min(
                    (((x - u) ** 2 + (y - v) ** 2, r) for u, v, r in dots),
                    key=lambda pair: pair[0],
                    default=(999, None),
                )

            def end(g, dx, dy):
                if abs(dx) + abs(dy) < 6:
                    _, x, y = g.get_start_point()
                    distance, row = near(x, y)
                    if distance < 150:
                        self.play(lib.remember([row]))

            def hover(_, x, y):
                distance, row = near(x, y)
                self.status.set_text(row["title"] if distance < 150 else "")

            drag.connect("drag-begin", begin)
            drag.connect("drag-update", move)
            drag.connect("drag-end", end)
            area.add_controller(drag)
            motion = Gtk.EventControllerMotion()
            motion.connect("motion", hover)
            area.add_controller(motion)

        self.task(lambda: lib.catalog("globe"), show)

    def settings(self):
        self.screen("Settings")
        self.tools.append(button("Sound", self.sound))
        self.tools.append(button("Servers & links", self.servers))
        self.section("SOURCES")
        self.list.append(
            label(
                "Extraction sources use yt-dlp. See AUDIO.md for provider restrictions.", "small", True
            )
        )

        def show(sources):
            for s in sources:
                key = s["id"]
                line = box(False, 8, "row")
                line.append(label(s["title"], "", True))
                if key in ("jamendo", "freesound", "europeana"):

                    def save(value, k=key):
                        lib.setting(k, value)
                        self.settings()

                    line.append(button("Key", lambda fn=save: self.form("Save", ["API key"], fn)))
                switch = Gtk.Switch(active=s["enabled"], valign=Gtk.Align.CENTER)
                switch.connect(
                    "notify::active",
                    lambda sw, _, k=key: lib.setting(
                        "enabled", {**lib.config().get("enabled", {}), k: sw.get_active()}
                    ),
                )
                line.append(switch)
                self.list.append(line)

        self.task(lambda: lib.catalog("sources"), show)

    def servers(self):
        self.screen("Servers & links", "Settings")

        def add(kind, name, url, user="", password=""):
            if not url.startswith(("https://", "http://")):
                raise ValueError("Enter an HTTP(S) URL")
            if kind == "links":
                lib.setting(kind, lib.config().get(kind, []) + [url])
            else:
                server = dict(kind=kind, name=name, url=url, user=user, password=password)
                lib.setting("servers", lib.config().get("servers", []) + [server])
            self.servers()

        self.tools.append(
            button("Save link", lambda: self.form("Save", ["URL"], lambda url: add("links", "", url)))
        )
        for kind in ("Subsonic", "WebDAV", "Funkwhale"):
            self.tools.append(
                button(
                    kind,
                    lambda k=kind: self.form(
                        "Add " + k,
                        ["Name", "URL", "User", "Password"],
                        lambda *args: add(k.upper(), *args),
                    ),
                )
            )
        self.section("SAVED LOCALLY")
        self.list.append(label("Passwords are stored in your private library database.", "small"))

        def remove(key, index):
            data = lib.config()[key]
            data.pop(index)
            lib.setting(key, data)
            self.servers()

        for key in ("links", "servers"):
            for index, value in enumerate(lib.config().get(key, [])):
                line = box()
                name = value if key == "links" else value["name"]
                source = "links" if key == "links" else value["kind"].lower()
                line.append(label(name, "", True))
                line.append(button("Browse", lambda s=source: self.load("Saved", "home", source=s)))
                line.append(button("Remove", lambda k=key, i=index: remove(k, i)))
                self.list.append(line)

    def sound(self):
        self.screen("Sound", "Settings")
        values = lib.config().get("eq", [0, 0, 0])

        def change(scale, i):
            values[i] = scale.get_value()
            self.player.equalize(values)
            lib.setting("eq", values)

        self.section("STARTUP")
        startup = Gtk.CheckButton(
            label="Play startup sound on every launch", active=lib.config().get("startupSound", False)
        )
        startup.connect("toggled", lambda b: lib.setting("startupSound", b.get_active()))
        self.list.append(startup)
        self.section("EQUALIZER")
        for i, name in enumerate(["Bass", "Midrange", "Treble"]):
            self.list.append(label(name))
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -12, 12, 1)
            scale.set_value(values[i])
            scale.set_draw_value(True)
            scale.connect("value-changed", change, i)
            self.list.append(scale)
        self.section("FROM THE NEXT TRACK")
        sw = Gtk.CheckButton(label="Compress loud passages", active=lib.config().get("compress", False))
        sw.connect("toggled", lambda b: lib.setting("compress", b.get_active()))
        self.list.append(sw)
        self.list.append(button("System audio output", lambda: lib.setting("device", "")))
        try:
            devices = subprocess.check_output(["pactl", "list", "short", "sinks"], text=True, timeout=2)
            for line in devices.splitlines():
                device = line.split("\t")[1]
                self.list.append(button(device, lambda name=device: lib.setting("device", name)))
        except (OSError, subprocess.SubprocessError):
            pass

    def words(self, row, transcribe=False):
        self.screen("Lyrics & captions")

        def show(data):
            self.status.set_text(data["credit"] or "No lyrics or captions found")
            if data["plain"] and not data["lines"]:
                self.list.append(Gtk.Label(label=data["plain"], wrap=True))
            for ms, text in data["lines"]:
                b = button(text, lambda t=ms: self.player.seek(t), "song")
                self.list.append(b)
                self.lyric_rows.append((ms, b, row["id"]))

        if transcribe:
            self.task(lambda: lib.transcribe(row), show, "Transcribing locally…")
        else:
            self.task(lambda: lib.catalog("words", item=row), show)

    def controls(self):
        p = self.player
        bar = box(False, 12, "player")
        meta = box(True, 4)
        meta.set_size_request(165, -1)
        self.track = label("Kairoify", "strong", True)
        self.detail = label("Ready to play", "small", True)
        meta.append(self.track)
        meta.append(self.detail)
        bar.append(meta)
        bar.append(
            button("Previous", lambda: p.select(p.index - 1), icon="media-skip-backward-symbolic")
        )
        self.pause = button("Play or pause", self.toggle, "primary", "media-playback-start-symbolic")
        bar.append(self.pause)
        bar.append(button("Next", lambda: p.select(p.index + 1), icon="media-skip-forward-symbolic"))
        repeat = Gtk.ToggleButton(icon_name="media-playlist-repeat-symbolic", valign=Gtk.Align.CENTER)
        repeat.set_tooltip_text("Repeat queue")
        repeat.connect("toggled", lambda b: setattr(p, "repeat", b.get_active()))
        bar.append(repeat)
        self.time = label("0:00", "small")
        bar.append(self.time)
        self.progress = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.001)
        self.progress.set_hexpand(True)
        self.progress.set_size_request(110, -1)
        self.progress.connect("change-value", lambda s, scroll, v: p.seek(v * p.times()[1]))
        bar.append(self.progress)
        self.length = label("0:00", "small")
        bar.append(self.length)
        self.word_button = button("Lyrics", self.player_words)
        bar.append(self.word_button)
        volume = Gtk.VolumeButton()
        volume.set_value(p.volume)
        volume.connect("value-changed", self.volume)
        bar.append(volume)
        return bar

    def player_words(self):
        p = self.player
        if p.live and p.tag:

            def save(data):
                if data["items"]:
                    lib.favorite(data["items"][0]["id"], True)
                    self.status.set_text("Song saved to Favorites")
                else:
                    self.status.set_text("No matching recording")

            self.task(lambda: lib.results("import", query=p.tag), save, "Finding song…")
        elif p.current and not p.live:
            self.words(p.current)

    def volume(self, _, value):
        self.player.volume = value
        lib.setting("volume", value)
        if self.player.pipeline:
            self.player.pipeline.props.volume = value

    def toggle(self):
        if self.player.current:
            self.player.toggle()
        elif self.player.queue:
            self.player.select(0)
        elif self.rows:
            self.play(self.rows)

    def notice(self, state, message):
        p = self.player
        if state == "Error":
            self.status.set_text(message)
        if p.current:
            self.track.set_text(p.current["title"])
            self.detail.set_text(p.tag or p.current.get("subtitle") or state)
        self.pause.set_icon_name(
            "media-playback-start-symbolic" if p.paused else "media-playback-pause-symbolic"
        )

    def finished(self):
        self.pause.set_icon_name("media-playback-start-symbolic")
        self.detail.set_text("Playback ended")

    def tick(self):
        if self.keys:
            self.keys.refresh()
        p = self.player
        now, total = p.times()
        self.time.set_text(lib.duration(now))
        self.length.set_text("LIVE" if p.current and p.live else lib.duration(total))
        self.progress.set_sensitive(bool(total and not p.live))
        self.progress.set_value(now / total if total else 0)
        self.word_button.set_label("Save song" if p.current and p.live else "Lyrics")
        self.word_button.set_sensitive(bool(p.current and (not p.live or p.tag)))
        active = None
        for ms, b, i in self.lyric_rows:
            if p.current and p.current["id"] == i and ms <= now:
                active = b
        if active and active != self.active:
            if self.active:
                self.active.remove_css_class("active")
            active.add_css_class("active")
            self.active = active
            self.scroll.get_vadjustment().set_value(max(0, active.get_allocation().y - 120))
        return True


def main():
    app = Gtk.Application(application_id="icu.kairo.Kairoify", flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def activate(app):
        if not app.get_windows():
            app.ui = Window(app)
        app.ui.win.present()

    def opened(app, files, count, hint):
        activate(app)
        app.ui.task(
            lambda: [lib.target(f.get_path()) for f in files],
            lambda rows: app.ui.play(rows, after_intro=True),
        )

    app.connect("activate", activate)
    app.connect("open", opened)
    return app.run([sys.argv[0]] + sys.argv[2:] if sys.argv[1:2] == ["desktop"] else sys.argv)
