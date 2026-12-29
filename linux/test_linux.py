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

import functools
import http.server
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
import wave


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(
            os.environ,
            XDG_DATA_HOME=tmp.name,
            KAIROIFY_NULL_AUDIO="1",
            PATH=str(Path("build/app").resolve()) + ":" + os.environ["PATH"],
        )
        self.audio = self.root / "Test file.wav"
        with wave.open(str(self.audio), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            f.writeframes(bytes(16000))

    def cli(self, *args, fail=False):
        p = subprocess.run(
            ["kairoify", "--json", *map(str, args)],
            text=True,
            env=self.env,
            capture_output=True,
            cwd=self.root,
            timeout=60,
        )
        if fail:
            self.assertNotEqual(p.returncode, 0)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else None

    def test_library(self):
        row = self.cli("scan", self.root)[0]
        i = row["id"]
        self.assertEqual(row["durationMillis"], 500)
        self.assertEqual(self.cli("search", "TEST", "-s", "local")["items"][0]["id"], i)
        self.cli("favorite", i)
        self.assertEqual(self.cli("favorites")["items"][0]["id"], i)
        self.cli("unfavorite", i)
        self.assertEqual(self.cli("favorites")["items"], [])
        j = self.cli("home", "-s", "nightride")["items"][0]["id"]
        self.cli("playlist", "add", "mix", i, j)
        self.cli("playlist", "move", "mix", 2, 1)
        self.cli("playlist", "rename", "mix", "work")
        self.assertEqual(self.cli("playlist", "show", "work")[0]["id"], j)
        self.cli("playlist", "remove", "work", 1)
        self.cli("play", "--playlist", "work")
        self.cli("play", self.audio)
        self.assertEqual(self.cli("history")["items"][0]["plays"], 2)
        self.cli("playlist", "delete", "work")
        self.assertEqual(self.cli("playlists"), {})
        self.cli("play", "99999", fail=True)

    def test_search_filters(self):
        self.cli("scan", self.root)

        def search(query, source, kind):
            return self.cli("search", query, "-s", source, "--type", kind)["items"]

        self.assertEqual(search("test", "local", "song")[0]["type"], "track")
        self.assertEqual(search("test", "local", "station"), [])
        self.assertEqual(search("test", "local", "album"), [])
        self.assertEqual(search("dark", "nightride", "station"), search("dark", "nightride", "all"))
        self.assertEqual(search("dark", "nightride", "song"), [])

    def test_catalog(self):
        sources = self.cli("sources")
        self.assertGreaterEqual(len(sources), 28)
        self.assertEqual(len(self.cli("home", "-s", "nightride")["items"]), 9)
        self.assertTrue(self.cli("search", "dark", "-s", "nightride")["items"])
        self.cli("source", "nightride", "off")
        self.cli("home", "-s", "nightride", fail=True)
        self.cli("source", "nightride", "on")
        self.assertTrue(self.cli("home", "-s", "nightride")["items"])

    def test_http_playlist(self):
        (self.root / "list.m3u").write_text("#EXTM3U\n#EXTINF:1,Test\nTest%20file.wav\n")
        server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0),
            functools.partial(http.server.SimpleHTTPRequestHandler, directory=self.root),
        )
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/list.m3u"
        self.cli("link", url)
        row = self.cli("home", "-s", "links")["items"][0]
        self.assertEqual(row["type"], "album")
        self.assertEqual(self.cli("search", url, "--type", "album")["items"][0]["id"], row["id"])
        self.assertEqual(self.cli("search", url, "--type", "station")["items"], [])
        track = self.cli("open", row["id"])["items"][0]
        self.cli("play", track["id"])
        self.assertEqual(self.cli("history")["items"][0]["id"], track["id"])
        self.cli("unlink", url)
        self.assertEqual(self.cli("links"), [])


if __name__ == "__main__":
    unittest.main()
