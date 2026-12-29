# Kairoify on Linux

Start **Kairoify** in the application menu, run `kairoify-desktop`, or pass audio files to that command. On Home, choose **Add music folder** to index a directory. **Discover all sources** contacts enabled services. Explore offers provider-specific search and browsing. Use the dots menu to queue an item, add it to a playlist, start radio or show captions.

## Build and install

The Linux client uses compiled Cython modules, GTK 4 through PyGObject, GStreamer and SQLite. The separate Gradle build compiles the repository's Kotlin models, source registry, providers, matching, radio and import code without the Android SDK. Java runs as a local subprocess. The first build downloads build dependencies, pinned engine packages and whisper.cpp.

On Fedora install the build and runtime packages as needed.

```sh
sudo dnf install gcc gcc-c++ make cmake java-21-openjdk-devel python3-devel python3-pip Cython python3-gobject python3-cairo gtk4 gstreamer1 gstreamer1-plugins-base gstreamer1-plugins-good gstreamer1-plugins-bad-free ffmpeg-free
make -C linux -j4 install
```

The default prefix is `~/.local`. Add `~/.local/bin` to PATH if needed. For a different location pass an absolute `PREFIX`. A build without installation is available with `make -C linux` in `linux/build/app`. Keep the directory together. The Fedora 44 x86-64 archive requires Python 3.14, the native runtime libraries above and Java 21 or later. Rebuild on systems with a different Python ABI or architecture. Additional GStreamer codecs may be needed for some streams. Install QuickJS as `qjs` for yt-dlp sources that require a JavaScript runtime. The output selector uses `pactl` and the PulseAudio GStreamer plugin, including PipeWire's PulseAudio compatibility service.

## Search filters

Select **All**, **Songs**, **Albums** or **Stations** below the search field before or after searching. The query stays in place and Play all uses the filtered list. Songs includes individual recordings and episodes. Albums includes collections, shows and folders. Select Stations first to search radio sources and saved links directly.

## Terminal

```sh
kairoify --help
kairoify sources
kairoify home -s nightride
kairoify scan "$HOME/Music"
kairoify search "ambient" -s local --type song
kairoify search "90s90s HipHop & Rap" --type station
kairoify search "live" --type album
kairoify --json search "jazz"
kairoify facets radiobrowser
kairoify browse radiobrowser country US
kairoify play "$HOME/Music/recording.wav"
```

The first column of a media result is its persistent library ID. Replace the example numbers with IDs from your library.

```sh
kairoify open 18
kairoify play 19 20
kairoify favorite 19
kairoify playlist add Road 19 20
kairoify playlist move Road 2 1
kairoify play --playlist Road --shuffle
kairoify playlist import Road ./artist-title.txt
kairoify radio 19
kairoify words 19
kairoify transcribe 20
kairoify history
```

Playback runs in the foreground. Space pauses, n and p skip, < and > seek ten seconds, f favorites and q quits. The desktop responds to MPRIS controls. The two processes have separate playback queues. Both use the same on-disk library. Reopen a view to pick up changes from the other process. Resume positions are saved for recordings of ten minutes or longer.

## Sources and privacy

Use `source ID off` or `source ID on`. Jamendo, Europeana and Freesound require a key, entered with `source ID key`. Save HTTP links with `link URL` or add a server with `server webdav NAME URL --user USER` (also subsonic and funkwhale). The CLI prompts for passwords. Server credentials, keys, media references, searches' returned items and listening history are stored locally in **unencrypted** SQLite in `$XDG_DATA_HOME/kairoify` (default `~/.local/share/kairoify`). Protect this directory and its backups. The desktop does not import your Android database.

Search sends queries to enabled providers. The Android provider notes in [AUDIO.md](../AUDIO.md) also apply here, including terms restrictions for extraction services. Lyrics use LRCLIB, published captions use the source archive. Local transcription downloads a hash-checked model of approximately 60 MB on first use, processes the whole local file using ffmpeg and whisper.cpp and removes temporary decoded audio. Live and remote transcription are unavailable. Transcription and other long operations can take time. Android Auto, Android TV and phone-specific integrations are outside the desktop build.

## Verification

`make -C linux test` checks the built CLI using temporary libraries, generated silence, a loopback HTTP playlist and the offline station list. `make -C linux test-desktop` uses Xvfb, dbus-run-session and gdbus to verify desktop playback and MPRIS. Both tests route sound to a null sink. No external catalog needs to be online for these tests.
