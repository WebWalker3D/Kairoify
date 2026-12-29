# The input is the tested, prebuilt Fedora archive. Keep the exact tested ELF files.
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
Name: kairoify
Version: 0.6.1
Release: 1%{?dist}
Summary: Kairoify desktop and command-line audio player
License: CPAL-1.0
URL: https://github.com/WebWalker3D/Kairoify
Source0: Kairoify-Fedora44-x86_64.tar.gz
ExclusiveArch: x86_64
AutoReqProv: no
Requires: python(abi) = 3.14
Requires: python3-gobject, python3-cairo, gtk4, java-headless >= 1:21
Requires: gstreamer1, gstreamer1-plugins-base, gstreamer1-plugins-good, gstreamer1-plugins-bad-free
Requires: libgomp, libstdc++, glibc
Recommends: ffmpeg-free
Suggests: pulseaudio-utils

%description
GTK 4 desktop player and terminal client sharing a local library, GStreamer
playback, and the Kotlin source catalog.

%install
root=%{buildroot}
app=%{_libdir}/kairoify
mkdir -p "$root$app" "$root%{_bindir}" "$root%{_datadir}/applications" "$root%{_datadir}/icons/hicolor/512x512/apps"
tar -xzf "%{SOURCE0}" --strip-components=1 -C "$root$app"
for name in kairoify kairoify-desktop; do
    ln -s "../%{_lib}/kairoify/$name" "$root%{_bindir}/$name"
done
sed "s|@APP@|$app|g" "$root$app/kairoify.desktop" > "$root%{_datadir}/applications/icu.kairo.Kairoify.desktop"
install -m644 "$root$app/icon.png" "$root%{_datadir}/icons/hicolor/512x512/apps/kairoify.png"

%files
%{_libdir}/kairoify
%{_bindir}/kairoify
%{_bindir}/kairoify-desktop
%{_datadir}/applications/icu.kairo.Kairoify.desktop
%{_datadir}/icons/hicolor/512x512/apps/kairoify.png

%changelog
* Tue Dec 29 2026 WebWalker3D - 0.6.1-1
- Bundle the first-launch startup sound and add a persistent opt-in.
* Tue Dec 29 2026 WebWalker3D - 0.6.0-0.1.desktop4
- Add Duck Rave, 26 terminal scenes, audio analysis, shuffle and visualizer plugins.

* Tue Dec 29 2026 WebWalker3D - 0.6.0-0.1.desktop3
- Add steerable graphics, Warp, color palettes and mouse controls.

* Tue Dec 29 2026 WebWalker3D - 0.6.0-0.1.desktop2
- Add animated terminal interface and search filters.

* Tue Dec 29 2026 WebWalker3D <https://github.com/WebWalker3D> - 0.6.0-0.1.desktop1
- First desktop and CLI preview.
