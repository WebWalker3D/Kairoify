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

"""Build one universal macOS bundle from the shared GTK client and JVM catalog."""

from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
CLIENT = HERE.parent / "linux"
APP = OUT / "Kairoify.app"
BIN = APP / "Contents/MacOS"
RES = APP / "Contents/Resources"


def universal():
    # Mach-O fat_arch records, one 16 KiB-aligned slice for each architecture.
    records = []
    data = bytearray(16384)
    for arch in ("arm64", "x86_64"):
        binary = OUT / arch
        if shutil.which("zig"):
            target = "aarch64" if arch == "arm64" else arch
            cc = ["zig", "cc", "-target", target + "-macos.13.0"]
        else:
            cc = ["clang", "-arch", arch, "-mmacosx-version-min=13.0"]
        subprocess.run([*cc, "-Os", str(HERE / "launcher.c"), "-o", str(binary)], check=True)
        blob = binary.read_bytes()
        magic, cpu, subtype, kind = struct.unpack_from("<4I", blob)
        assert magic == 0xFEEDFACF and kind == 2
        assert cpu == {"arm64": 0x100000C, "x86_64": 0x1000007}[arch]
        records.append(struct.pack(">5I", cpu, subtype, len(data), len(blob), 14))
        data.extend(blob)
        data.extend(bytes(-len(data) % 16384))
    header = struct.pack(">2I", 0xCAFEBABE, len(records)) + b"".join(records)
    data[: len(header)] = header
    for name in ("Kairoify", "kairoify-cli"):
        (BIN / name).write_bytes(data)
        (BIN / name).chmod(0o755)


def build():
    subprocess.run(["make", "-C", str(CLIENT), "catalog", "engine"], check=True)
    if APP.exists():
        shutil.rmtree(APP)
    BIN.mkdir(parents=True)
    RES.mkdir()
    universal()
    for module in ("main", "cli", "tui", "visuals", "library", "player", "desktop", "media", "engine"):
        shutil.copy(CLIENT / (module + ".py"), RES)
    built = CLIENT / "build/app"
    for name in ("icon.png", "kairoify.mp3", "LICENSE", "NOTICE.md", "AUDIO.md", "kairoify_engine.py"):
        shutil.copy(built / name, RES)
    shutil.copytree(built / "lib", RES / "lib")
    shutil.copytree(
        built / "python",
        RES / "python",
        ignore=shutil.ignore_patterns("*.so", "*.pyc", "__pycache__", "bin", "share", ".ready"),
    )
    info = dict(
        CFBundleExecutable="Kairoify",
        CFBundleName="Kairoify",
        CFBundleIdentifier="icu.kairo.Kairoify",
        CFBundlePackageType="APPL",
        CFBundleShortVersionString="0.6.1",
        CFBundleVersion="5",
        LSMinimumSystemVersion="13.0",
        NSHighResolutionCapable=True,
        NSLocalNetworkUsageDescription="Discover and play audio from media servers on your network.",
    )
    if shutil.which("magick"):
        png = subprocess.check_output(["magick", str(RES / "icon.png"), "-resize", "1024x1024", "png:-"])
        (RES / "Kairoify.icns").write_bytes(
            struct.pack(">4sI4sI", b"icns", len(png) + 16, b"ic10", len(png) + 8) + png
        )
        info["CFBundleIconFile"] = "Kairoify.icns"
    (APP / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    if shutil.which("codesign"):
        subprocess.run(["codesign", "--force", "--sign", "-", str(APP)], check=True)
    with zipfile.ZipFile(OUT / "Kairoify-macOS.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for f in APP.rglob("*"):
            if f.is_file():
                archive.write(f, f.relative_to(OUT))
        archive.write(HERE / "README.md", "README.md")


if __name__ == "__main__":
    build()
