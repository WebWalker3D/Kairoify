#!/usr/bin/env bash
# Copyright (c) 2026 WebWalker3D. Licensed under CPAL-1.0; see LICENSE.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
out="$root/dist/desktop-0.6.1"
mkdir -p "$out"
if [[ $(uname -m) != x86_64 || $(rpm -E '%{fedora}') != 44 ]]; then
    echo "Build this distribution on Fedora 44 x86_64" >&2
    exit 1
fi
if [[ ${1:-} != --package-only ]]; then
    make -C linux test test-desktop test-tui
    python3 macos/build.py
fi

# Stage only runtime files, never the build tree or developer settings.
stage=$(mktemp -d "$root/linux/build/dist.XXXXXXXX")
trap 'python3 -c "import shutil, sys; shutil.rmtree(sys.argv[1])" "$stage"' EXIT
app="$stage/Kairoify"
mkdir -p "$app" "$stage/repo"
cp -a linux/build/app/{kairoify,kairoify-desktop,library.so,player.so,desktop.so,media.so,cli.so,tui.so,visuals.so,whisper-cli,whisper-LICENSE,lib,engine.py,kairoify_engine.py,icon.png,kairoify.mp3} "$app/"
cp linux/{kairoify.desktop,README.md} LICENSE NOTICE.md AUDIO.md "$app/"
mkdir "$app/python"
tar -C linux/build/app/python --exclude=bin --exclude=share --exclude=.ready --exclude=__pycache__ --exclude='*.pyc' -cf - . | tar -C "$app/python" -xf -
XDG_DATA_HOME="$stage/check" "$app/kairoify" --json sources | python3 -c 'import json,sys; assert len(json.load(sys.stdin)) >= 28'
archive=Kairoify-Fedora44-x86_64.tar.gz
tar --owner=0 --group=0 -C "$stage" -czf "$stage/$archive" Kairoify
rpmbuild -bb --define "_topdir $stage/rpm" --define "_sourcedir $stage" packaging/kairoify.spec
cp "$stage"/rpm/RPMS/x86_64/*.rpm "$stage/repo/"
rpm -K "$stage"/repo/*.rpm
mkdir "$stage/extracted"
(rpm2cpio "$stage"/repo/*.rpm | (cd "$stage/extracted" && cpio -idm))
desktop-file-validate "$stage/extracted/usr/share/applications/icu.kairo.Kairoify.desktop"
KAIROIFY_BIN="$stage/extracted/usr/bin" bash linux/test_tui.sh
XDG_DATA_HOME="$stage/check" "$stage/extracted/usr/bin/kairoify" --json home -s nightride | python3 -c 'import json,sys; assert len(json.load(sys.stdin)["items"]) == 9'
createrepo_c "$stage/repo"
cp macos/build/Kairoify-macOS.zip "$stage/"
unzip -tq "$stage/Kairoify-macOS.zip"
cp packaging/README.md "$stage/README.md"
(
    cd "$stage"
    tar --owner=0 --group=0 -czf Kairoify-Fedora44-repo.tar.gz repo
    cp repo/*.rpm .
    sha256sum *.rpm *.tar.gz *.zip README.md > SHA256SUMS
    sha256sum -c SHA256SUMS
    cp *.rpm *.tar.gz *.zip README.md SHA256SUMS "$out/"
)
echo "Distribution ready in $out"
