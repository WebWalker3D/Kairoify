# Copyright (c) 2026 WebWalker3D. Licensed under CPAL-1.0; see LICENSE.
"""Exercise the bundled clip using actual GStreamer decoding and a silent sink."""
import os
import tempfile
import time


def check():
    import library as lib
    from player import Player, GLib

    def new():
        return Player(lambda *_: None, lambda: None)

    def wait_for(condition):
        deadline = time.monotonic() + 9
        while not condition():
            assert time.monotonic() < deadline, "Timed out waiting for startup playback"
            GLib.MainContext.default().iteration(False)
            time.sleep(.005)

    first = new()
    assert "startupSound" not in lib.config()
    first.welcome()
    assert first.intro is not None
    other = new()
    other.welcome()
    assert other.intro is None
    wait_for(lambda: lib.config().get("startupSound") is False)
    wait_for(lambda: first.intro is None)
    assert not first.queue and not lib.db().execute("SELECT 1 FROM media").fetchone()
    other.welcome()
    assert other.intro is None

    lib.setting("startupSound", True)
    for _ in range(2):
        player = new()
        player.welcome()
        assert player.intro is not None
        wait_for(lambda: player.intro.get_state(0)[1] == lib.Gst.State.PLAYING)
        player.stop()
        assert player.intro is None and lib.config()["startupSound"]
    lib.setting("startupSound", False)
    player.welcome()
    assert player.intro is None
    print("Startup sound first play, concurrent launch, history, opt-in and opt-out passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(XDG_DATA_HOME=root, KAIROIFY_NULL_AUDIO="1")
        check()
