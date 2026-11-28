#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Downloads the real recordings the tests of Range Octaver use, into tools/octaver-test/data (git-ignored).

GuitarSet 1.1.0 (Xi, Bittner, Pauwels, Ye, Bello; ISMIR 2018), CC BY 4.0, https://zenodo.org/records/3371780:
guitar through the pickup, with every note annotated (pitch, onset, duration, string). The archives are several
hundred MB, so only the files that are used are read, with HTTP range requests.
"""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
RECORD = "https://zenodo.org/api/records/3371780/files/{}/content"
AGENT = {"User-Agent": "lv2-plugin-tests"}

# Comping (chords) and solo (single notes) takes, from different players, styles and keys
TAKES = [
    "00_BN1-129-Eb_comp", "00_BN1-129-Eb_solo",
    "00_Rock1-90-C#_comp", "00_SS1-68-E_comp",
    "01_Funk1-114-Ab_comp", "01_Jazz1-130-D_comp",
    "02_SS2-88-F_comp", "02_Rock2-85-F_solo",
    "03_Funk2-119-G_comp", "03_Jazz2-110-Bb_solo",
    "04_BN2-131-B_comp", "05_Rock3-117-Bb_comp",
]

# What the listening page plays (listen.py), chosen for the ear. GuitarSet plays three chord progressions in each style:
# 1 is a twelve bar blues, 2 is "Autumn Leaves", 3 is Pachelbel's canon; BN is bossa nova and SS (singer-songwriter)
# has the fingerpicked takes. The tests do not use these, so they can change without moving the measured limits.
LISTEN = {
    "02_BN2-131-B_comp": "bossa-autumn",
    "02_BN3-154-E_comp": "bossa-canon",
    "02_SS1-68-E_comp": "finger-blues",
    "05_SS3-98-C_comp": "finger-canon",
    "02_Rock1-130-A_comp": "blues-rock",
    "04_Jazz1-130-D_comp": "blues-jazz",
    "00_Rock1-130-A_solo": "blues-solo",
    "03_Funk2-119-G_comp": "funk",
}


class HttpFile(io.RawIOBase):
    """A read-only, seekable file over HTTP range requests, enough for zipfile."""

    def __init__(self, url):
        self.url = url
        self.position = 0
        request = urllib.request.Request(url, headers={**AGENT, "Range": "bytes=0-0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            self.size = int(response.headers["Content-Range"].rsplit("/", 1)[1])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        self.position = base + offset
        return self.position

    def readinto(self, buffer):
        if self.position >= self.size or not len(buffer):
            return 0
        end = min(self.size, self.position + len(buffer)) - 1
        request = urllib.request.Request(self.url, headers={**AGENT, "Range": f"bytes={self.position}-{end}"})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        buffer[:len(data)] = data
        self.position += len(data)
        return len(data)


def extract(archive, wanted, directory):
    """Extracts the members of a remote archive whose name (without folders) is in wanted."""
    directory.mkdir(parents=True, exist_ok=True)
    missing = {name for name in wanted if not (directory / name).exists()}
    if not missing:
        return
    with zipfile.ZipFile(io.BufferedReader(HttpFile(RECORD.format(archive)), 1 << 20)) as remote:
        for member in remote.infolist():
            name = Path(member.filename).name
            if name in missing and "__MACOSX" not in member.filename:
                print(f"  {name} ({member.file_size / 1e6:.1f} MB)", flush=True)
                (directory / name).write_bytes(remote.read(member))
                missing.discard(name)
    if missing:
        sys.exit(f"not in {archive}: {sorted(missing)}")


def main():
    every = sorted(set(TAKES) | set(LISTEN))
    extract("annotation.zip", [f"{take}.jams" for take in every], DATA / "annotation")
    extract("audio_mono-pickup_mix.zip", [f"{take}_mix.wav" for take in every], DATA / "audio")
    print("ready:", DATA)


if __name__ == "__main__":
    main()
