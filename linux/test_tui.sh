#!/usr/bin/env bash
# Copyright (c) 2026 WebWalker3D. Licensed under CPAL-1.0; see LICENSE.
# Isolated tmux server, application data and null audio output.
set -eu
tmp=$(mktemp -d)
term() { tmux -S "$tmp/socket" -f /dev/null "$@"; }
cleanup() {
    term kill-server 2>/dev/null || true
    python3 -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$tmp"
}
trap cleanup EXIT
export XDG_DATA_HOME="$tmp" KAIROIFY_NULL_AUDIO=1
export PATH="${KAIROIFY_BIN:-$PWD/build/app}:$PATH"
python3 - <<'PY'
import os, wave, struct
with wave.open(os.environ["XDG_DATA_HOME"]+"/test.wav","wb") as f:
    f.setparams((2,2,16000,0,"NONE","NONE"))
    f.writeframes(struct.pack("<hh", 1000, 8000)*16000*60)
PY
export KAIROIFY_VISUALIZERS="$tmp/probe.py"
cat >"$tmp/probe.py" <<'PLUGIN'
@register("Test Probe")
def probe(c, audio, state):
    if (audio.rate==16000 and audio.channels==2 and audio.balance>.6 and
        audio.peak>.2 and len(audio.pcm)>0 and audio.elapsed>0 and max(audio.bands)>0):
        c.put(1,1,"Stereo and FFT verified")
PLUGIN
expect() {
    for i in {1..100}; do
        if term capture-pane -p | grep -qF "$1"; then return; fi
        sleep .1
    done
    term capture-pane -p
    echo "Missing UI text: $1" >&2
    exit 1
}
term new-session -d -x 104 -y 32 'TERM=xterm-256color kairoify; echo "status=$?"; sleep 60'
expect "Nightride FM"
term send-keys S
expect "Search [station]"
term send-keys Escape
sleep .2
term send-keys i "$tmp" Enter
expect "test "
term send-keys Enter
expect PLAYING
term send-keys v
expect "DUCK RAVE"
term send-keys U
expect "Startup sound / on"
term send-keys U
expect "Startup sound / off"
term send-keys V
expect "27 scenes"
term send-keys Up Up Up Up Up Enter
expect 'Stereo and FFT verified'
term send-keys z
expect 'Shuffle visualizers / on'
term send-keys z m
expect VINYL
term send-keys m
expect HORIZON
term send-keys m
expect SPECTRUM
term send-keys Space
expect PAUSED
term send-keys m
expect WARP
term send-keys -l $'\e[<64;42;14M'
expect 'Animation 1.5x'
term send-keys .
expect 'Animation 2x'
term send-keys c
expect 'Colors / Neon'
term send-keys b h j k l
term send-keys 0
expect 'Centered / 1x'
# Click near the middle of the one-minute file while paused.
term send-keys -l $'\e[<0;52;29M'
expect '0:30'
term send-keys -l $'\e[<0;52;29m'
term send-keys f
expect 'Added to favorites'
term resize-window -x 52 -y 18
term send-keys m
expect "DUCK RAVE"
term send-keys q
expect 'status=0'
kairoify --json favorites | python3 -c 'import json,sys; assert json.load(sys.stdin)["items"][0]["title"]=="test"'
term new-window 'kairoify play --tui "$XDG_DATA_HOME/test.wav"; echo "status=$?"; sleep 60'
expect "NOW PLAYING"
term send-keys q
expect 'status=0'
echo "Terminal playback, controls, visuals, resize and exit passed"
