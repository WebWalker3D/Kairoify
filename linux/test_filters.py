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

import os
import sys
import tempfile
from pathlib import Path


def check_filters():
    sys.path.insert(0, str(Path("build/app").resolve()))
    import desktop as d
    import library as lib
    from gi.repository import Gtk, Gio

    app = Gtk.Application(application_id="icu.kairo.KairoifyTest", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.register()
    ui = d.Window(app)
    query = "90s90s HipHop & Rap"
    rows = lib.remember(
        [
            dict(type=t, title=title, ref=dict(sourceId="test", itemId=str(i)))
            for i, (t, title) in enumerate(
                [("track", "Song"), ("album", "Album"), ("station", "Other station"), ("station", query)]
            )
        ]
    )
    ui.entry.set_text(query)
    ui.search_cache = {"key": (query, "", None), "all": {"items": rows, "stationNext": "50"}}
    ui.load(query, "search", query=query)
    assert ui.rows[0]["title"] == query
    for kind, expected in [
        ("station", ["station", "station"]),
        ("song", ["track"]),
        ("album", ["album"]),
        ("all", ["station", "track", "album", "station"]),
    ]:
        ui.filters[kind].set_active(True)
        assert ui.entry.get_text() == query
        assert [r["type"] for r in ui.rows] == expected, (kind, ui.rows)
        if kind == "station":
            assert ui.tools.get_last_child().get_label() == "Next page"
            captured = []
            ui.play = lambda tracks: captured.extend(tracks)
            ui.tools.get_first_child().emit("clicked")
            assert captured == ui.rows
    print("Filters, exact ranking, station pagination and Play all OK")
    ui.win.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        os.environ["XDG_DATA_HOME"] = root
        os.environ["KAIROIFY_NULL_AUDIO"] = "1"
        check_filters()
