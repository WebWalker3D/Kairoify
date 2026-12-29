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

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstPbutils", "1.0")
from gi.repository import Gst, GstPbutils, GLib

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "kairoify"
CACHE = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "kairoify"
FORMATS = set(".mp3 .wav .flac .ogg .oga .opus .m4a .m4b .aac .aiff .wma .webm .mka".split())
ATTR = "Powered by Kairoify  ·  Copyright (c) 2026 WebWalker3D"
URL = "https://github.com/WebWalker3D/Kairoify"


def catalog(op, **kwargs):
    request = dict(op=op, config=config(), cache=str(CACHE), **kwargs)
    p = subprocess.run(
        ["java", "-cp", "lib/*", "CatalogKt"],
        cwd=ROOT,
        input=json.dumps(request),
        text=True,
        capture_output=True,
        timeout=600 if op == "import" else 90,
    )
    if p.returncode:
        raise ValueError(p.stderr.strip().splitlines()[-1] if p.stderr else "Catalog stopped")
    return json.loads(p.stdout)


_local = threading.local()


def db():
    if not hasattr(_local, "conn"):
        DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
        CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)
        conn = sqlite3.connect(DATA / "library.sqlite", timeout=10)
        conn.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS media(
                id INTEGER PRIMARY KEY, source TEXT, key TEXT, item TEXT,
                favorite INTEGER DEFAULT 0, played INTEGER DEFAULT 0,
                plays INTEGER DEFAULT 0, resume INTEGER DEFAULT 0, UNIQUE(source,key));
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS playlists(name TEXT PRIMARY KEY, ids TEXT);
        """)
        _local.conn = conn
    return _local.conn


def config():
    return {k: json.loads(v) for k, v in db().execute("SELECT key,value FROM settings")}


def setting(key, value):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))


def remember(rows):
    with db() as c:
        for row in rows:
            ref = row["ref"]
            row["id"] = c.execute(
                """
                INSERT INTO media(source,key,item) VALUES (?,?,?)
                ON CONFLICT(source,key) DO UPDATE SET item=excluded.item RETURNING id
                """,
                (ref["sourceId"], ref["itemId"], json.dumps(row)),
            ).fetchone()[0]
    return rows


def listing(clause, params=()):
    query = "SELECT id,item,favorite,plays,resume FROM media " + clause
    return [
        dict(json.loads(raw), id=i, favorite=f, plays=n, resume=r)
        for i, raw, f, n, r in db().execute(query, params)
    ]


def lookup(number):
    rows = listing("WHERE id=?", (int(number),))
    if not rows:
        raise ValueError(f"Unknown library ID {number}")
    return rows[0]


def local_item(path, discoverer=None):
    Gst.init(None)
    path = Path(path).expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("Choose an audio file")
    uri = path.as_uri()
    row = dict(type="track", ref=dict(sourceId="local", itemId=uri), title=path.stem)
    try:
        d = discoverer or GstPbutils.Discoverer.new(3 * Gst.SECOND)
        info = d.discover_uri(uri)
        if not info.get_audio_streams():
            raise ValueError("No audio stream")
        if info.get_duration() != Gst.CLOCK_TIME_NONE:
            row["durationMillis"] = info.get_duration() // Gst.MSECOND
        tags = info.get_tags()
        if tags:
            for tag, key in [("title", "title"), ("artist", "subtitle"), ("album", "album")]:
                ok, value = tags.get_string(tag)
                if ok:
                    row[key] = value
            if "subtitle" in row:
                row["artists"] = [row["subtitle"]]
    except GLib.Error as e:
        raise ValueError(f"Cannot read {path.name}: {e.message}") from e
    return row


def scan(folder):
    Gst.init(None)
    root = Path(folder).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Choose a folder")
    d = GstPbutils.Discoverer.new(3 * Gst.SECOND)
    rows = []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() in FORMATS and path.is_file():
            try:
                rows.append(local_item(path, d))
            except (ValueError, OSError):
                continue
    return remember(rows)


def playlists():
    return {k: json.loads(v) for k, v in db().execute("SELECT name,ids FROM playlists ORDER BY name")}


def playlist(name):
    ids = playlists().get(name)
    if ids is None:
        raise ValueError("Unknown playlist")
    return [lookup(i) for i in ids]


def edit(name, action, args=()):
    if not name.strip():
        raise ValueError("Enter a playlist name")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        ids = playlists().get(name)
        if action == "create" and ids is not None:
            raise ValueError("Playlist already exists")
        if ids is None and action not in ("add", "create"):
            raise ValueError("Unknown playlist")
        ids = ids or []
        if action == "add":
            ids.extend(lookup(i)["id"] for i in args)
        elif action in ("remove", "move"):
            indexes = [int(n) - 1 for n in args]
            if any(i < 0 or i >= len(ids) for i in indexes):
                raise ValueError("Position out of range")
            value = ids.pop(indexes[0])
            if action == "move":
                ids.insert(indexes[1], value)
        elif action == "rename":
            if not args[0].strip():
                raise ValueError("Enter a playlist name")
            c.execute("UPDATE playlists SET name=? WHERE name=?", (args[0], name))
            return
        elif action == "delete":
            c.execute("DELETE FROM playlists WHERE name=?", (name,))
            return
        c.execute("INSERT OR REPLACE INTO playlists VALUES (?,?)", (name, json.dumps(ids)))


def favorite(i, state):
    with db() as c:
        c.execute("UPDATE media SET favorite=? WHERE id=?", (int(state), i))


def played(i):
    with db() as c:
        c.execute("UPDATE media SET plays=plays+1,played=? WHERE id=?", (time.time_ns(), i))


def position(i, ms):
    with db() as c:
        c.execute("UPDATE media SET resume=? WHERE id=?", (ms, i))


def filter_search(data, query, media_type):
    # Search providers can return several different kinds, including albums and live links.
    kind = "track" if media_type == "song" else media_type
    rows = [r for r in data["items"] if kind == "all" or r["type"] == kind]

    def normalized(text):
        return "".join(c for c in text.casefold() if c.isalnum())

    key = normalized(query)
    if key:
        rows.sort(key=lambda r: normalized(r["title"]) != key)
    result = dict(data, items=rows)
    station_next = result.pop("stationNext", None)
    if kind == "station" and station_next:
        result["next"] = station_next
    return result


def results(op, **args):
    if op == "search":
        media_type = args.pop("media_type", "all")
        data = collect("search", media_type=media_type, **args)
        return filter_search(data, args["query"], media_type)
    return collect(op, **args)


def collect(op, **args):
    source = args.get("source", "")
    query = args.get("query", "")
    if op == "favorites":
        return dict(items=listing("WHERE favorite=1 ORDER BY json_extract(item,'$.title')"))
    if op == "history":
        return dict(items=listing("WHERE plays>0 ORDER BY played DESC"))
    if op == "playlist":
        return dict(items=playlist(query))
    if (
        op == "local"
        or source == "local"
        or (
            op in ("home", "search")
            and not source
            and args.get("media_type") != "station"
            and not query.startswith(("http://", "https://"))
        )
    ):
        local = listing("WHERE source='local' ORDER BY json_extract(item,'$.title')")
        local = [
            r
            for r in local
            if query.casefold()
            in (r["title"] + " " + r.get("subtitle", "") + " " + r.get("album", "")).casefold()
        ]
        if op == "local" or source == "local":
            return dict(items=local)
    else:
        local = []
    data = catalog(op, **args)
    if isinstance(data, list):
        data = dict(items=data)
    data["items"] = local + remember(data["items"])
    if data.get("errors") and not data["items"]:
        raise ValueError("Unavailable: " + ", ".join(data["errors"]))
    return data


def target(arg):
    if arg.isdecimal():
        return lookup(arg)
    if arg.startswith(("https://", "http://")):
        return results("search", source="links", query=arg)["items"][0]
    return remember([local_item(arg)])[0]


def duration(ms):
    if not ms:
        return "0:00"
    minutes, seconds = divmod(int(ms) // 1000, 60)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}:{minutes:02}" if hours else str(minutes)) + f":{seconds:02}"


def transcribe(row):
    import tempfile
    from urllib.parse import unquote, urlparse

    if row["ref"]["sourceId"] != "local":
        raise ValueError("Transcription requires a local recording")
    path = unquote(urlparse(row["ref"]["itemId"]).path)
    model = catalog("model")
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "speech"
        wav = str(output) + ".wav"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-protocol_whitelist",
                "file",
                "-i",
                path,
                "-vn",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                wav,
            ],
            check=True,
        )
        subprocess.run(
            [
                "whisper-cli" if sys.platform == "darwin" else str(ROOT / "whisper-cli"),
                "-m",
                model,
                "-l",
                "auto",
                "-oj",
                "-of",
                str(output),
                "-f",
                wav,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        segments = json.loads(output.with_suffix(".json").read_text())["transcription"]
        return dict(
            credit="Automatic captions · whisper.cpp",
            plain=None,
            lines=[[s["offsets"]["from"], s["text"].strip()] for s in segments],
        )
