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

from gi.repository import Gio, GLib

BASE = "org.mpris.MediaPlayer2"
PLAYER = BASE + ".Player"
PATH = "/org/mpris/MediaPlayer2"
XML = f"""
<node>
  <interface name="{BASE}">
    <method name="Raise"/><method name="Quit"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
  </interface>
  <interface name="{PLAYER}">
    <method name="PlayPause"/><method name="Play"/><method name="Pause"/>
    <method name="Next"/><method name="Previous"/><method name="Stop"/>
    <method name="Seek"><arg name="Offset" type="x" direction="in"/></method>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Metadata" type="a{{sv}}" access="read"/>
    <property name="Position" type="x" access="read"/>
    <property name="CanControl" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
  </interface>
</node>
"""


class MediaKeys:
    def __init__(self, ui):
        self.ui = ui
        self.last = None
        self.bus = None
        self.info = Gio.DBusNodeInfo.new_for_xml(XML)
        self.owner = Gio.bus_own_name(
            Gio.BusType.SESSION,
            BASE + ".Kairoify",
            Gio.BusNameOwnerFlags.NONE,
            self.register,
            None,
            None,
        )

    def register(self, connection, name):
        self.bus = connection
        for interface in self.info.interfaces:
            connection.register_object(PATH, interface, self.method, self.get, None)

    def method(self, bus, sender, path, interface, name, args, invocation):
        p = self.ui.player
        if name == "Quit":
            self.ui.win.close()
        elif name == "Raise":
            self.ui.win.present()
        elif name == "Stop":
            p.stop()
            self.ui.finished()
        elif name in ("Next", "Previous"):
            p.select(p.index + (1 if name == "Next" else -1))
        elif name == "Seek":
            p.seek(p.times()[0] + args.unpack()[0] // 1000)
        elif (
            name == "PlayPause"
            or (name == "Pause" and p.current and not p.paused)
            or (name == "Play" and (p.paused or not p.current))
        ):
            self.ui.toggle()
        invocation.return_value(None)

    def get(self, bus, sender, path, interface, name):
        p = self.ui.player
        row = p.current or {}
        v = GLib.Variant
        if name == "Metadata":
            data = {}
            if row:
                data["mpris:trackid"] = v("o", PATH + "/track/" + str(row["id"]))
                data["xesam:title"] = v("s", p.tag or row["title"])
                data["xesam:artist"] = v("as", row.get("artists", []))
                if row.get("durationMillis"):
                    data["mpris:length"] = v("x", row["durationMillis"] * 1000)
            return v("a{sv}", data)
        if name == "PlaybackStatus":
            return v("s", "Stopped" if not row else "Paused" if p.paused else "Playing")
        if name == "Position":
            return v("x", p.times()[0] * 1000)
        if name in ("Identity", "DesktopEntry"):
            return v("s", "Kairoify" if name == "Identity" else "icu.kairo.Kairoify")
        return v(
            "b",
            {
                "HasTrackList": False,
                "CanSeek": bool(row and not p.live),
                "CanGoNext": p.index + 1 < len(p.queue),
                "CanGoPrevious": p.index > 0,
                "CanPause": bool(row),
                "CanPlay": bool(p.queue),
            }.get(name, True),
        )

    def refresh(self):
        p = self.ui.player
        state = (p.serial, p.paused, p.tag, p.live, len(p.queue), bool(p.current))
        if not self.bus or self.last == state:
            return
        self.last = state
        changed = {
            name: self.get(None, None, PATH, PLAYER, name)
            for name in (
                "Metadata",
                "PlaybackStatus",
                "CanPlay",
                "CanPause",
                "CanSeek",
                "CanGoNext",
                "CanGoPrevious",
            )
        }
        self.bus.emit_signal(
            None,
            PATH,
            "org.freedesktop.DBus.Properties",
            "PropertiesChanged",
            GLib.Variant("(sa{sv}as)", (PLAYER, changed, [])),
        )
