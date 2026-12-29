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

import argparse
import getpass
import json
import os
import sys
import termios
import tty
from gi.repository import GLib
import library as lib
from player import Player


def play(rows, shuffle, repeat):
    loop = GLib.MainLoop()

    def notice(state, title):
        print(f"{state}  {title}", file=sys.stderr, flush=True)

    player = Player(notice, loop.quit)
    player.repeat = repeat

    def key(fd, condition):
        ch = os.read(fd, 1)
        if ch in (b"q", b"\x04", b""):
            loop.quit()
            return False
        if ch == b" ":
            player.toggle()
        elif ch in (b"n", b"p"):
            player.select(player.index + (1 if ch == b"n" else -1))
        elif ch in (b"<", b">"):
            player.seek(player.times()[0] + (10000 if ch == b">" else -10000))
        elif ch == b"f" and player.current:
            lib.favorite(player.current["id"], True)
        return True

    old = None
    try:
        player.start(rows, shuffle)
        if sys.stdin.isatty():
            print("Space pause   n/p next/previous   </> seek   f favorite   q quit", file=sys.stderr)
            old = termios.tcgetattr(0)
            tty.setcbreak(0)
            GLib.io_add_watch(0, GLib.IO_IN, key)
        loop.run()
    finally:
        if old:
            termios.tcsetattr(0, termios.TCSADRAIN, old)
        player.stop()
    return int(player.failed)


def parser():
    p = argparse.ArgumentParser(
        prog="kairoify", description="Kairoify • audio library", epilog=lib.ATTR + "  " + lib.URL
    )
    p.add_argument("--json", action="store_true", help="machine-readable output")
    sub = p.add_subparsers(dest="op", required=True)
    for name in ("sources", "favorites", "history", "local", "playlists", "servers", "links", "globe"):
        sub.add_parser(name)
    for op in ("home", "search"):
        a = sub.add_parser(op)
        if op == "search":
            a.add_argument("query")
            a.add_argument("--page")
            a.add_argument(
                "--type",
                dest="media_type",
                choices=("all", "song", "album", "station"),
                default="all",
                help="Filter by result type",
            )
        a.add_argument("-s", "--source", default="")
    a = sub.add_parser("facets")
    a.add_argument("source")
    a = sub.add_parser("browse")
    a.add_argument("source")
    a.add_argument("kind", choices=["country", "genre", "collection"])
    a.add_argument("query")
    a.add_argument("--page")
    sub.add_parser("scan").add_argument("folder")
    for name in ("open", "radio", "related", "words", "transcribe", "favorite", "unfavorite"):
        sub.add_parser(name).add_argument("item", help="ID, file path or URL")
    for op in ("play", "tui"):
        a = sub.add_parser(
            op, help="Interactive terminal player with animated visuals" if op == "tui" else "Play audio"
        )
        if op == "play":
            a.add_argument("--tui", action="store_true", help="Open Now Playing in the terminal")
        a.add_argument("items", nargs="*", help="IDs, audio files or URLs")
        a.add_argument("--playlist")
        a.add_argument("--favorites", action="store_true")
        a.add_argument("--shuffle", action="store_true")
        a.add_argument("--repeat", action="store_true")
    a = sub.add_parser("playlist")
    a.add_argument("action", choices="show create add remove move rename delete import".split())
    a.add_argument("name")
    a.add_argument("args", nargs="*", help="IDs to add, 1-based positions, new name, or import file/URL")
    a = sub.add_parser("source")
    a.add_argument("source")
    a.add_argument("action", choices=["on", "off", "key"])
    for op in ("link", "unlink", "unserver"):
        sub.add_parser(op).add_argument("url")
    a = sub.add_parser("server")
    a.add_argument("kind", choices=["webdav", "subsonic", "funkwhale"])
    a.add_argument("name")
    a.add_argument("url")
    a.add_argument("--user", default="")
    return p


def run(a):
    op = a.op
    cfg = lib.config()
    if op == "sources":
        return lib.catalog(op)
    if op == "source":
        if a.source not in [s["id"] for s in lib.catalog("sources")]:
            raise ValueError("Unknown source")
        if a.action == "key":
            if a.source not in ("jamendo", "freesound", "europeana"):
                raise ValueError("No key required")
            lib.setting(a.source, getpass.getpass("API key: "))
        else:
            lib.setting("enabled", {**cfg.get("enabled", {}), a.source: a.action == "on"})
        return
    if op == "servers":
        return [{k: v for k, v in s.items() if k != "password"} for s in cfg.get("servers", [])]
    if op == "links":
        return cfg.get("links", [])
    if op in ("link", "unlink", "server", "unserver"):
        if not a.url.startswith(("https://", "http://")):
            raise ValueError("Expected an HTTP(S) address")
        if op.endswith("server"):
            servers = [s for s in cfg.get("servers", []) if s["url"] != a.url]
            if op == "server":
                servers.append(
                    dict(
                        kind=a.kind.upper(),
                        name=a.name,
                        url=a.url,
                        user=a.user,
                        password=getpass.getpass() if a.user else "",
                    )
                )
            lib.setting("servers", servers)
        else:
            links = [url for url in cfg.get("links", []) if url != a.url]
            lib.setting("links", links + ([a.url] if op == "link" else []))
        return
    if op == "scan":
        return lib.scan(a.folder)
    if op == "playlists":
        return {k: len(v) for k, v in lib.playlists().items()}
    if op == "playlist":
        action = a.action
        count = dict(move=2, rename=1, remove=1, **{"import": 1}).get(action, 0)
        if (action == "add" and not a.args) or (action != "add" and len(a.args) != count):
            raise ValueError("Wrong number of arguments. See playlist --help")
        if action == "import":
            path = a.args[0]
            text = path if path.startswith(("http://", "https://")) else lib.Path(path).read_text()
            result = lib.results("import", query=text)
            lib.edit(a.name, "add", [r["id"] for r in result["items"]])
            return result
        if action != "show":
            lib.edit(a.name, action, a.args)
        if action not in ("delete", "rename"):
            return lib.playlist(a.name)
        return
    if op in ("play", "tui"):
        interactive = op == "tui" or a.tui
        if interactive and (a.json or not sys.stdin.isatty() or not sys.stdout.isatty()):
            raise ValueError("The interactive player needs a terminal without --json")
        rows = []
        if a.playlist:
            rows.extend(lib.playlist(a.playlist))
        if a.favorites:
            rows.extend(lib.results("favorites")["items"])
        for arg in a.items:
            row = lib.target(arg)
            rows.extend(lib.results("open", item=row)["items"] if row["type"] == "album" else [row])
        if interactive:
            from tui import launch

            return launch(rows, a.shuffle, a.repeat)
        return play(rows, a.shuffle, a.repeat)
    if op == "facets":
        return lib.catalog(op, source=a.source)
    if op == "globe":
        points = lib.catalog(op)
        lib.remember([p["item"] for p in points])
        return [dict(p["item"], lat=p["lat"], lon=p["lon"]) for p in points]
    if hasattr(a, "item"):
        row = lib.target(a.item)
        if op in ("favorite", "unfavorite"):
            lib.favorite(row["id"], op == "favorite")
            return
        if op == "transcribe":
            return lib.transcribe(row)
        if op == "words":
            return lib.catalog(op, item=row)
        return lib.results(op, item=row)
    return lib.results(
        op, **{k: v for k, v in vars(a).items() if k not in ("op", "json") and v is not None}
    )


def main():
    args = sys.argv[1:]
    if not args and sys.stdin.isatty() and sys.stdout.isatty():
        args = ["tui"]
    a = parser().parse_args(args)
    if not a.json and a.op != "tui" and not getattr(a, "tui", False):
        print(lib.ATTR + "  " + lib.URL, file=sys.stderr)
    if a.op == "browse":
        a.kind = a.kind.upper()
    result = run(a)
    if a.op in ("play", "tui"):
        return result
    if a.json:
        print(json.dumps(result, ensure_ascii=False))
        return 0
    if a.op in ("words", "transcribe"):
        print(result["credit"] or "No words found")
        print(result["plain"] or "")
        for ms, line in result["lines"]:
            print(lib.duration(ms), line)
        return 0
    if isinstance(result, dict) and "items" in result and a.op != "playlists":
        for key in ("errors", "missed", "next"):
            if result.get(key):
                print(key, result[key], file=sys.stderr)
        result = result["items"]
    if isinstance(result, dict):
        for k, v in result.items():
            print(k, v, sep="\t")
    elif result:
        for r in result:
            if isinstance(r, dict) and "ref" in r:
                print(
                    r["id"],
                    r["type"],
                    r["ref"]["sourceId"],
                    r["title"],
                    r.get("subtitle", ""),
                    r.get("license", {}).get("name", ""),
                    r.get("plays", "") if a.op == "history" else "",
                    sep="\t",
                )
            elif isinstance(r, dict):
                print(*r.values(), sep="\t")
            else:
                print(r)
    return 0
