#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Downloads the recordings of the tests and of the training into tools/midi-test/data (git-ignored): about 1.2 GB, and basic-pitch,
which the measurements compare with.

    python3 tools/midi-test/fetch_data.py

See data.py for what they are and their licenses.
"""
import io
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "octaver-test"))
from fetch_audio import AGENT, RECORD, HttpFile  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
ELECTRIC = "https://zenodo.org/api/records/14963133/files/P3_music.zip/content"
BASS = "https://zenodo.org/api/records/7544099/files/IDMT-SMT-BASS-SINGLE-TRACKS.zip/content"
IDMT = "https://zenodo.org/api/records/7544110/files/IDMT-SMT-GUITAR_V2.zip/content"
BASIC_PITCH = "https://github.com/spotify/basic-pitch"
BASIC_PITCH_COMMIT = "fa5997af0a8210982619003269994a1be25eddf3"


def download(url, target):
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    print("downloading", target.name, flush=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as response, \
            open(target.with_suffix(".part"), "wb") as out:
        while block := response.read(1 << 20):
            out.write(block)
    target.with_suffix(".part").rename(target)


def main():
    for archive, folder, suffix in (("annotation.zip", "annotation", ".jams"),
                                    ("audio_mono-pickup_mix.zip", "audio", ".wav")):
        zipped = DATA / "download" / archive
        download(RECORD.format(archive), zipped)
        out = DATA / "guitarset" / folder
        out.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zipped) as z:
            for member in z.infolist():
                name = Path(member.filename).name
                if name.endswith(suffix) and "__MACOSX" not in member.filename and not (out / name).exists():
                    (out / name).write_bytes(z.read(member))
    print("GuitarSet ready")

    # only the polyphonic subsets are read from the big archive, with range requests
    with zipfile.ZipFile(io.BufferedReader(HttpFile(IDMT), 1 << 22)) as z:
        for member in z.infolist():
            parts = Path(member.filename).parts
            if len(parts) < 3 or parts[1] not in ("dataset2", "dataset3") or Path(member.filename).suffix not in (".wav", ".xml"):
                continue
            target = DATA / "idmt" / Path(*parts[1:])
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(member))
    print("IDMT-SMT-Guitar subsets ready")

    # the electric guitar and the electric bass, only to measure on: the direct input, not the amplifier, the microphones or
    # the videos
    for url, folder, wanted in ((ELECTRIC, "electric", ("directinput_", "midi_")), (BASS, "bass", ("0", "1"))):
        with zipfile.ZipFile(io.BufferedReader(HttpFile(url), 1 << 22)) as z:
            for member in z.infolist():
                path = Path(member.filename)
                if path.suffix not in (".wav", ".mid", ".xml") or "__MACOSX" in path.parts or not path.name.startswith(wanted):
                    continue
                target = DATA / folder / path.name
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(member))
    print("electric guitar and bass ready")

    # basic-pitch, to compare with: its decoder and its published model
    clone = DATA / "basic-pitch"
    if not clone.exists():
        subprocess.run(["git", "clone", "--quiet", BASIC_PITCH, str(clone)], check=True)
        subprocess.run(["git", "-C", str(clone), "checkout", "--quiet", BASIC_PITCH_COMMIT], check=True)
    print("basic-pitch ready")


if __name__ == "__main__":
    main()
