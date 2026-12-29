#!/usr/bin/env bash
# Copyright (c) 2026 WebWalker3D. Licensed under CPAL-1.0; see LICENSE.
# Runs inside a private display and session bus. No existing player or library is used.
set -eu
export PATH="$PWD/build/app:$PATH" GDK_BACKEND=x11 GTK_A11Y=none GSK_RENDERER=cairo
export XDG_DATA_HOME="$(mktemp -d)" KAIROIFY_NULL_AUDIO=1
trap 'if [ -n "${pid-}" ]; then kill "$pid" 2>/dev/null || true; fi; rm -rf "$XDG_DATA_HOME"' EXIT
python3 - <<'PY'
import wave, os
with wave.open(os.path.join(os.environ["XDG_DATA_HOME"],"silence.wav"),"wb") as f:
    f.setparams((1,2,16000,0,"NONE","NONE"))
    f.writeframes(bytes(32000*30))
PY
kairoify-desktop "$XDG_DATA_HOME/silence.wav" &
pid=$!
call() {
    gdbus call --session --dest org.mpris.MediaPlayer2.Kairoify \
        --object-path /org/mpris/MediaPlayer2 --method "$@"
}
status() {
    call org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player PlaybackStatus
}
gdbus wait --session --timeout 60 org.mpris.MediaPlayer2.Kairoify
for i in {1..100}; do
    if kairoify history 2>/dev/null | grep -q silence; then break; fi
    sleep 0.1
done
kairoify history | grep silence
status | grep Playing
call org.mpris.MediaPlayer2.Player.Pause
status | grep Paused
call org.mpris.MediaPlayer2.Player.Play
status | grep Playing
call org.mpris.MediaPlayer2.Player.Seek 1000000
call org.mpris.MediaPlayer2.Quit
wait "$pid"
pid=
