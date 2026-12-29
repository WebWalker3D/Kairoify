# Kairoify desktop and CLI 0.6.1

Each download includes the desktop player and CLI. Download the artifact for your system and SHA256SUMS. Run `sha256sum --ignore-missing -c SHA256SUMS` on Fedora, or compare `shasum -a 256 Kairoify-macOS.zip` on macOS against the corresponding entry.

## Terminal player

The startup sound plays once on first launch after installation or update to 0.6.1. Choose **Settings → Sound** or press **Shift+U** in the terminal player to turn it on for every launch. The two players share this setting. Scripted commands stay silent.

Run `kairoify` or `kairoify tui` in a terminal. On macOS use `/Applications/Kairoify.app/Contents/MacOS/kairoify-cli tui`. Press **S** for stations, **/** for search, **Tab** to change filters, **Enter** to play, **v** to expand Now Playing and **Shift+V** to choose from 26 visuals. Duck Rave opens by default. Press **m** to cycle, **z** to shuffle scenes on track changes. Drag or use **h/j/k/l** in expanded view to steer, **b** for bursts, **c** for colors and **0** to reset. Press **?** for help and **q** to quit.

## Fedora 44 x86-64

For a system install, download the RPM and run the following from the download folder.

```sh
sudo dnf install ./kairoify-0.6.1-1.fc44.x86_64.rpm
kairoify --help
kairoify-desktop
```

If Fedora Software cannot load the RPM, use the DNF command above. If DNF warns that a pending offline update would be invalidated, cancel and finish that update first.

If you already use a local build in ~/.local/bin, that build may take precedence over /usr/bin. Check with `type -a kairoify`. Both builds use the same personal library.

For a portable installation, extract Kairoify-Fedora44-x86_64.tar.gz and run `./Kairoify/kairoify-desktop` or `./Kairoify/kairoify --help`. The archive needs Python 3.14, PyGObject, Cairo, GTK 4, GStreamer with base, good and bad-free plugins, Java 21 or later, libgomp and libstdc++. Install ffmpeg for transcription.

For a local DNF repository, extract Kairoify-Fedora44-repo.tar.gz and use the included repodata and package together. The following command lists the package without changing system repository settings.

```sh
tar -xzf Kairoify-Fedora44-repo.tar.gz
dnf --repofrompath=kairoify,file://"$PWD/repo" --repo=kairoify list --available kairoify
```

The RPM and repository are unsigned. Verify the download before installing. The repository is a snapshot and does not fetch future updates.

## macOS on Apple Silicon and Intel

Download Kairoify-macOS.zip and follow its README. Both Universal 2 launchers require Homebrew Python, PyGObject, GTK 4, GStreamer and OpenJDK 21. They have been cross-compiled and structurally checked on Linux. Launch and playback are unverified on macOS. The app has no Apple Developer ID signature or notarization.

## Source

[WebWalker3D/Kairoify](https://github.com/WebWalker3D/Kairoify) is licensed under CPAL-1.0. See LICENSE, NOTICE.md and AUDIO.md in the packages for attribution and provider notes.
