# Kairoify for macOS

Experimental Universal 2 build for Apple Silicon and Intel. Both Mach-O launchers use the shared GTK 4, GStreamer, Python and Java application in the bundle. This package requires Homebrew dependencies. It is not Developer ID signed or notarized.

With Homebrew installed in its standard architecture-specific location, install the runtime on the Mac.

```sh
brew install python pygobject3 gtk4 gstreamer openjdk@21
# Optional for transcription and JavaScript challenges
brew install ffmpeg whisper-cpp quickjs
```

Keep the app together. After placing Kairoify.app in Applications, open it from Finder or use the bundled command in Terminal.

```sh
/Applications/Kairoify.app/Contents/MacOS/kairoify-cli tui
/Applications/Kairoify.app/Contents/MacOS/kairoify-cli --help
/Applications/Kairoify.app/Contents/MacOS/kairoify-cli home -s nightride
```

In the terminal, press **S** to search stations, **Enter** to play, **v** for full-screen visuals, **m** to change the animation and **?** for controls. Press **q** to quit.

If macOS blocks the downloaded build, build locally from reviewed source with Xcode Command Line Tools, JDK 21, Python 3 and GNU Make. Run `python3 macos/build.py` at the repository root. With Zig on PATH the same build can cross-compile from Linux. The output is under `macos/build/`. Verify on a Mac with `codesign --verify --verbose macos/build/Kairoify.app` after a local signed build, then check desktop playback and CLI history. The Linux MPRIS and PulseAudio controls do not apply to macOS.
