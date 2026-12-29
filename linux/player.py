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

import fcntl
import os
import random
import threading
from gi.repository import GLib
from library import DATA, ROOT, db, Gst, catalog, config, lookup, played, position, remember


def background(work, done, failed):
    def run():
        try:
            result = work()
        except Exception as exc:
            GLib.idle_add(dispatch, failed, str(exc))
        else:
            GLib.idle_add(dispatch, done, result)

    def dispatch(callback, arg):
        callback(arg)
        return False

    threading.Thread(target=run, daemon=True).start()


class Player:
    def __init__(self, notify, finished, spectrum=None, samples=None):
        Gst.init(None)
        self.notify = notify
        self.spectrum = spectrum
        self.samples = samples
        self.finished = finished
        self.queue = []
        self.index = -1
        self.pipeline = None
        self.intro = None
        self.intro_lock = None
        self.intro_timeout = None
        self.pending_start = False
        self.current = None
        self.serial = 0
        self.repeat = False
        self.paused = False
        self.volume = config().get("volume", 0.75)
        self.tag = ""
        self.live = False
        self.started = False
        self.failed = False
        GLib.timeout_add_seconds(10, self.save)

    def output(self, player, settings):
        player.props.volume = self.volume
        if os.getenv("KAIROIFY_NULL_AUDIO") == "1":
            player.props.audio_sink = Gst.ElementFactory.make("fakesink")
            player.props.audio_sink.props.sync = True
        elif settings.get("device"):
            sink = Gst.ElementFactory.make("pulsesink")
            sink.props.device = settings["device"]
            player.props.audio_sink = sink

    def welcome(self):
        # Only interactive launches call this. Keep the clip out of the queue,
        # library, history and MPRIS. Coordinate the first play across processes.
        clip = ROOT / "kairoify.mp3"
        if not clip.is_file() or self.intro is not None or self.current:
            return
        try:
            self.intro_lock = (DATA / "startup.lock").open("a")
            fcntl.flock(self.intro_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            settings = config()
            if not settings.get("startupSound", True):
                self.end_welcome()
                return
            self.intro = Gst.ElementFactory.make("playbin3")
            self.intro.props.flags = int(self.intro.props.flags) & ~5
            self.output(self.intro, settings)
            self.intro.props.uri = clip.as_uri()
            bus = self.intro.get_bus()
            bus.add_signal_watch()
            bus.connect("message", self.welcome_message)
            self.intro_timeout = GLib.timeout_add_seconds(10, self.end_welcome)
            if self.intro.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                self.end_welcome()
        except (OSError, GLib.Error, TypeError, AttributeError):
            self.end_welcome()

    def welcome_message(self, bus, msg):
        if self.intro is None or bus != self.intro.get_bus():
            return
        if msg.type == Gst.MessageType.STATE_CHANGED and msg.src == self.intro:
            if msg.parse_state_changed()[1] == Gst.State.PLAYING:
                # An explicit user choice always wins, including during startup.
                with db() as conn:
                    conn.execute("INSERT OR IGNORE INTO settings VALUES ('startupSound','false')")
        elif msg.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR):
            self.end_welcome()

    def end_welcome(self):
        if self.intro_timeout is not None:
            GLib.source_remove(self.intro_timeout)
            self.intro_timeout = None
        if self.intro is not None:
            self.intro.get_bus().remove_signal_watch()
            self.intro.set_state(Gst.State.NULL)
            self.intro = None
        if self.intro_lock:
            self.intro_lock.close()
            self.intro_lock = None
        if self.pending_start:
            self.pending_start = False
            self.select(0)
        return False

    def start(self, rows, shuffle=False, after_intro=False):
        queue = [r for r in rows if r["type"] != "album"]
        if not queue:
            raise ValueError("Open an album or folder to choose its tracks")
        if shuffle:
            random.shuffle(queue)
        self.queue = queue
        if after_intro and self.intro is not None:
            self.pending_start = True
        else:
            self.select(0)

    def select(self, index):
        self.stop()
        if index >= len(self.queue) and self.repeat and not self.failed:
            index = 0
        if index >= len(self.queue) or not self.queue:
            self.finished()
            return
        self.index = max(index, 0)
        self.failed = False
        self.load(lookup(self.queue[self.index]["id"]), False)

    def load(self, row, fallback):
        self.current = row
        self.fallback = fallback
        self.tag = ""
        self.live = row["type"] == "station"
        self.paused = False
        self.notify("Loading", row["title"])
        serial = self.serial
        if row["ref"]["sourceId"] == "local":
            self.play_stream(dict(url=row["ref"]["itemId"], headers={}, live=False))
        else:
            background(
                lambda: catalog("resolve", item=row),
                lambda stream: self.play_stream(stream) if serial == self.serial else None,
                lambda error: self.error(error) if serial == self.serial else None,
            )

    def play_stream(self, stream):
        self.live = stream["live"]
        player = Gst.ElementFactory.make("playbin3")
        self.pipeline = player
        player.props.flags = int(player.props.flags) & ~5
        self.output(player, config())
        filters = []
        if Gst.ElementFactory.find("equalizer-3bands"):
            filters.append("equalizer-3bands name=eq")
        if config().get("compress") and Gst.ElementFactory.find("audiodynamic"):
            filters.append("audioconvert ! audiodynamic threshold=0.45 ratio=0.4 ! audioconvert")
        if self.samples:
            filters.append(
                "audioconvert ! audio/x-raw,format=F32LE,layout=interleaved ! identity name=pcm ! audioconvert"
            )
        if self.spectrum and Gst.ElementFactory.find("spectrum"):
            filters.append(
                "audioconvert ! spectrum bands=96 threshold=-75 interval=60000000 ! audioconvert"
            )
        if filters:
            player.props.audio_filter = Gst.parse_bin_from_description(" ! ".join(filters), True)
            if self.samples:
                # Copy only a bounded tail on the streaming thread. Analyze it on the UI thread.
                tap = player.props.audio_filter.get_by_name("pcm")
                callback = self.samples

                def handoff(element, buffer):
                    caps = element.get_static_pad("sink").get_current_caps().get_structure(0)
                    channels = caps.get_value("channels")
                    size = buffer.get_size()
                    count = min(size, 1024 * channels * 4)
                    if count:
                        callback(
                            buffer.extract_dup(size - count, count), channels, caps.get_value("rate")
                        )

                tap.connect("handoff", handoff)
            self.equalize(config().get("eq", [0, 0, 0]))

        def setup(_, source):
            headers = Gst.Structure.new_empty("headers")
            for k, value in stream["headers"].items():
                if k.lower() == "user-agent" and source.find_property("user-agent"):
                    source.props.user_agent = value
                else:
                    headers.set_value(k, value)
            if source.find_property("extra-headers"):
                source.props.extra_headers = headers

        player.connect("source-setup", setup)
        bus = player.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.message)
        player.props.uri = stream["url"]
        player.set_state(Gst.State.PLAYING)

    def equalize(self, values):
        if self.pipeline and self.pipeline.props.audio_filter:
            eq = self.pipeline.props.audio_filter.get_by_name("eq")
            if eq:
                for i, value in enumerate(values):
                    eq.set_property(f"band{i}", float(value))

    def message(self, bus, msg):
        if not self.pipeline or bus != self.pipeline.get_bus():
            return
        if msg.type == Gst.MessageType.ELEMENT and self.spectrum:
            structure = msg.get_structure()
            if structure and structure.has_name("spectrum"):
                try:
                    values = list(structure.get_value("magnitude"))
                except TypeError:
                    # PyGObject without gst-python cannot unpack GstValueList.
                    text = structure.to_string().partition("magnitude=")[2]
                    fields = text.partition("{")[2].partition("}")[0].split(",")
                    try:
                        values = [float(field) for field in fields]
                    except ValueError:
                        return
                self.spectrum(values)
        elif msg.type == Gst.MessageType.ERROR:
            self.error(msg.parse_error()[0].message)
        elif msg.type == Gst.MessageType.EOS:
            position(self.current["id"], 0)
            self.started = False
            self.select(self.index + 1)
        elif msg.type == Gst.MessageType.TAG and self.live:
            ok, title = msg.parse_tag().get_string("title")
            if ok and title != self.tag:
                self.tag = title
                self.notify("Live", title)
        elif msg.type == Gst.MessageType.STATE_CHANGED and msg.src == self.pipeline:
            if msg.parse_state_changed()[1] == Gst.State.PLAYING and not self.started:
                self.started = True
                played(self.current["id"])
                if self.current.get("resume") and not self.live:
                    self.seek(self.current["resume"])
                self.notify("Playing", self.current["title"])

    def error(self, message):
        row = self.current
        retry = (
            not self.fallback
            and row["type"] == "track"
            and row["ref"]["sourceId"] not in ("local", "links", "webdav", "subsonic", "upnp")
        )
        self.stop()
        serial = self.serial

        def advance(matches):
            if self.serial != serial:
                return
            if matches:
                self.load(remember(matches)[0], True)
            else:
                self.failed = True
                self.notify("Error", message)
                self.select(self.index + 1)

        if retry:
            self.notify("Matching", row["title"])
            background(lambda: catalog("match", item=row), advance, lambda _: advance([]))
        else:
            advance([])

    def toggle(self):
        if self.pipeline:
            self.paused = not self.paused
            self.pipeline.set_state(Gst.State.PAUSED if self.paused else Gst.State.PLAYING)
            self.notify("Paused" if self.paused else "Playing", self.current["title"])

    def times(self):
        if not self.pipeline:
            return 0, 0

        def ms(query):
            ok, n = query(Gst.Format.TIME)
            return n // Gst.MSECOND if ok and 0 < n < Gst.CLOCK_TIME_NONE else 0

        return ms(self.pipeline.query_position), ms(self.pipeline.query_duration)

    def seek(self, ms):
        if self.pipeline and not self.live:
            self.pipeline.seek_simple(
                Gst.Format.TIME,
                Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
                int(max(ms, 0)) * Gst.MSECOND,
            )

    def save(self):
        if self.started and not self.live:
            now, total = self.times()
            if total >= 600000 and now:
                position(self.current["id"], now if now < total - 10000 else 0)
        return True

    def stop(self):
        self.pending_start = False
        self.end_welcome()
        self.serial += 1
        self.save()
        self.started = False
        if self.pipeline:
            self.pipeline.get_bus().remove_signal_watch()
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
        self.current = None
