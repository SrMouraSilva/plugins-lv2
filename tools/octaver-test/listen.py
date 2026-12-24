#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""A page to compare by ear: real recordings through Range Octaver in several settings and through other approaches.

    python3 tools/octaver-test/listen.py                          # data/listen/index.html
    python3 tools/octaver-test/listen.py my-guitar.wav            # your own recordings (no score, no note chart)
    python3 tools/octaver-test/listen.py --strings pt.json        # the texts of the page in another language

The page plays all versions of an excerpt in step, so switching between them is immediate, and shows the spectrum of
each octave against the notes that should have been octaved. The other approaches (GxOC-2, MDA SubSynth,
terrarium-poly-octave) are used when third_party/build.sh has built them; the filters before an octaver, suggested in
the forum, are made here with scipy.
"""
import argparse
import base64
import ctypes
import io
import json
import shutil
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import signal as sp
from scipy.io import wavfile

from fetch_audio import LISTEN, TAKES
from measure import DATA, RATE, Take, evaluate, hz, onset_delay, score, takes, tone
from octaver import Plugin

HERE = Path(__file__).resolve().parent
THIRD = DATA / "third"
TARGET = (40, 47)  # E2-B2: what the scored versions are asked to octave
SECONDS = 20.0
SPEC_LOW, SPEC_HIGH, SPEC_ROWS = 30.0, 700.0, 220


# ---------------------------------------------------------------------------------------------------------------------
# The implementations: each takes the dry signal and returns the octaves alone

def ours(signal, **controls):
    return Plugin(direct_level=-60, **controls).run(signal, block=128)[1]


def third(name, signal, *parameters):
    library = ctypes.CDLL(str(THIRD / f"{name}.so"))
    library.process.argtypes = [ctypes.c_double, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int] + [
        ctypes.c_float] * len(parameters)
    signal = np.ascontiguousarray(signal, np.float32)
    out = np.zeros_like(signal)
    library.process(RATE, signal.ctypes.data, out.ctypes.data, len(signal), *parameters)
    return out


def gxoc2(signal):
    return third("oc2", signal, 0.0, 1.0, 0.0)  # direct, -1 octave, -2 octaves


def subsynth(signal):
    return third("subsynth", signal, 0.6, 1.0, 0.6, 0.0, 0.6, 0.65)  # Invert, full level, no dry


def terrarium(signal):
    return third("terrarium", signal, 0.0, 1.0, 0.0)


def crossover(signal):
    """A 4th order band-pass around E2-B2, as a crossover plugin before the octaver."""
    band = [float(hz(TARGET[0] - 0.5)), float(hz(TARGET[1] + 0.5))]
    return sp.sosfilt(sp.butter(4, band, "bandpass", fs=RATE, output="sos"), signal).astype(np.float32)


def impulse_response(signal):
    """A steep low-pass impulse response (minimum phase, as in an IR loader) at the top of E2-B2."""
    linear = sp.firwin(4095, float(hz(TARGET[1] + 0.5)), fs=RATE)
    h = sp.minimum_phase(linear, method="homomorphic", half=False)
    return sp.fftconvolve(signal, h)[:len(signal)].astype(np.float32)


# id: group, function, how to judge and draw it. "scored": asked to octave TARGET, so its score can be compared.
# "match": a third party level is brought to that of the input, so that loudness does not decide the comparison.
VERSIONS = {
    "ro": dict(group="ours", run=lambda x: ours(x), range=TARGET, scored=True),
    "ro-low": dict(group="ours", run=lambda x: ours(x, lowest_only=1, range_high=88), range=(23, 88), lowest=True),
    "ro-all": dict(group="ours", run=lambda x: ours(x, range_high=88), range=(23, 88)),
    "ro-mid": dict(group="ours", run=lambda x: ours(x, range_low=48, range_high=55), range=(48, 55)),
    "ro-dark": dict(group="ours", run=lambda x: ours(x, tone=300), range=TARGET),
    "ro-down2": dict(group="ours", run=lambda x: ours(x, down1_level=-60, down2_level=0), range=TARGET, ratios=[0.25]),
    "ro-both": dict(group="ours", run=lambda x: ours(x, down2_level=-4), range=TARGET, ratios=[0.5, 0.25]),
    "ro-up": dict(group="ours", run=lambda x: ours(x, range_low=55, range_high=88, down1_level=-60, up1_level=-3),
                  range=(55, 88), ratios=[2.0]),
    "ro-vintage": dict(group="ours", run=lambda x: ours(x, mode=1), range=TARGET, scored=True),
    "xover-gx": dict(group="thread", run=lambda x: gxoc2(crossover(x)), range=TARGET, scored=True, match=True,
                     needs=["oc2"]),
    "ir-gx": dict(group="thread", run=lambda x: gxoc2(impulse_response(x)), range=TARGET, scored=True, match=True,
                  needs=["oc2"]),
    "xover-poly": dict(group="thread", run=lambda x: terrarium(crossover(x)), range=TARGET, scored=True, match=True,
                       needs=["terrarium"]),
    "ir-poly": dict(group="thread", run=lambda x: terrarium(impulse_response(x)), range=TARGET, scored=True,
                    match=True, needs=["terrarium"]),
    "gx": dict(group="plain", run=gxoc2, range=TARGET, scored=True, match=True, needs=["oc2"]),
    "subsynth": dict(group="plain", run=subsynth, range=TARGET, scored=True, match=True, needs=["subsynth"]),
    "terrarium": dict(group="plain", run=terrarium, range=TARGET, scored=True, match=True, needs=["terrarium"]),
}


def available():
    return {key: v for key, v in VERSIONS.items() if all((THIRD / f"{n}.so").exists() for n in v.get("needs", []))}


def run_version(key, take):
    out = VERSIONS[key]["run"](take.audio)
    result = None
    if VERSIONS[key].get("scored") and take.notes:
        result = evaluate(take, out, *TARGET)
    return key, take.name, out, result


# ---------------------------------------------------------------------------------------------------------------------

def audio_data(signal):
    signal = np.clip(signal, -1, 1)
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "a.wav"
        wavfile.write(wav, RATE, (signal * 32767).astype(np.int16))
        if shutil.which("afconvert"):  # macOS
            m4a = Path(folder) / "a.m4a"
            subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "96000", str(wav), str(m4a)], check=True)
            return base64.b64encode(m4a.read_bytes()).decode()
        if shutil.which("ffmpeg"):
            mp3 = Path(folder) / "a.mp3"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(wav), "-b:a", "96k", str(mp3)], check=True)
            return base64.b64encode(mp3.read_bytes()).decode()
        return base64.b64encode(wav.read_bytes()).decode()


def spectrogram(signal, reference):
    """A picture of the spectrum along time, log frequency, as the alpha of a white image: the page colours it."""
    low = sp.resample_poly(signal, 1, 8)
    rate = RATE / 8
    size, step = 1024, 60  # 170 ms windows every 10 ms
    padded = np.concatenate([np.zeros(size // 2), low, np.zeros(size // 2)])
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[::step] * np.hanning(size)
    spectrum = np.abs(np.fft.rfft(frames, 4096, axis=1)) * 2 / np.sum(np.hanning(size))
    bins = np.fft.rfftfreq(4096, 1 / rate)
    rows = np.geomspace(SPEC_HIGH, SPEC_LOW, SPEC_ROWS)
    picture = np.stack([np.interp(rows, bins, frame) for frame in spectrum], axis=1)
    level = 20 * np.log10(picture / reference + 1e-9)
    alpha = (np.clip((level + 42) / 42, 0, 1) * 255).astype(np.uint8)
    image = Image.merge("LA", [Image.new("L", alpha.shape[::-1], 255), Image.fromarray(alpha)])
    data = io.BytesIO()
    image.save(data, "PNG", optimize=True)
    return base64.b64encode(data.getvalue()).decode()


def excerpt_start(take):
    """The stretch with the most notes both inside and outside the range that is compared."""
    best, where = -1.0, 0.0
    for start in np.arange(0, max(len(take.audio) / RATE - SECONDS, 0) + 0.01, 0.5):
        here = [n for n in take.notes if start <= n[0] < start + SECONDS]
        inside = sum(TARGET[0] - 0.5 <= n[2] <= TARGET[1] + 0.5 for n in here)
        value = min(inside, len(here) - inside) + 0.01 * len(here)
        if value > best:
            best, where = value, float(start)
    return where


def own_take(path):
    rate, audio = wavfile.read(path)
    audio = audio.astype(np.float32) / (np.iinfo(audio.dtype).max if audio.dtype.kind == "i" else 1.0)
    if audio.ndim > 1:
        audio = audio[:, 0]
    if rate != RATE:
        g = np.gcd(rate, RATE)
        audio = sp.resample_poly(audio, RATE // g, rate // g).astype(np.float32)
    audio *= 0.5 / max(np.max(np.abs(audio)), 1e-6)
    return Take(path.stem, audio, [])


def main(extra=None, description=__doc__):
    """`extra`, for another tool that adds versions to the page (tools/midi-test/listen.py): a dict with `takes` (name:
    kind, instead of the excerpts of this tool), `load` (name -> Take), `versions` (their entries for the page), `audio`
    (take -> {id: signal}), `strings` (dict merged into the texts), `groups` (their order) and `tables`."""
    parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recordings", nargs="*", type=Path, help="your own WAV files, instead of GuitarSet")
    parser.add_argument("--strings", type=Path, help="JSON that replaces texts of listen_strings.json")
    parser.add_argument("--out", type=Path, default=DATA / "listen")
    args = parser.parse_args()

    versions = available()
    missing = sorted(set(VERSIONS) - set(versions))
    if missing:
        print("not built (third_party/build.sh), left out:", ", ".join(missing))
    strings = json.loads((HERE / "listen_strings.json").read_text())
    layers = [extra["strings"]] if extra else []
    if args.strings:
        layers.append(json.loads(args.strings.read_text()))
    for layer in layers:
        for key, value in layer.items():
            if isinstance(value, dict):
                strings.setdefault(key, {}).update(value)
            else:
                strings[key] = value

    if args.recordings:
        scored_on = []
        heard = [own_take(p) for p in args.recordings]
    else:
        scored_on = takes()                  # the corpus of the measurements
        # what the page plays
        heard = [extra["load"](name) for name in extra["takes"]] if extra else takes(LISTEN)
    kinds = extra["takes"] if extra else LISTEN
    shown = list(kinds) if not args.recordings else [t.name for t in heard]
    every = {t.name: t for t in scored_on + heard}
    outputs, results = {}, {}
    with ProcessPoolExecutor() as pool:
        jobs = [pool.submit(run_version, key, take) for key in versions for take in every.values()
                if take.name in shown or versions[key].get("scored")]
        for job in jobs:
            key, name, out, result = job.result()
            outputs[key, name] = out
            if result and name in TAKES:
                results.setdefault(key, []).append((every[name], result))

    # the score of each version, and the gain that brings a third party to the level of the input
    scores, gains = {}, {}
    for key, version in versions.items():
        gains[key] = 1.0
        if key not in results:
            continue
        raw = score([result for _, result in results[key]])
        if version.get("match"):
            gains[key] = float(10 ** (np.clip(-raw.inside_db, -18, 24) / 20))
            judged = []
            for _, (inside, outside, clean) in results[key]:
                judged.append((list(np.array(inside) - raw.inside_db), list(np.array(outside) - raw.inside_db), clean))
            raw = score(judged)
        probe = version["run"](tone(float(hz(40)), 1.0))
        scores[key] = dict(hit=raw.hit, false=raw.false, clean=raw.clean,
                           delay=float(onset_delay(probe, 0.1)), gain_db=float(20 * np.log10(gains[key])))
        print(f"{key:11s} hit {raw.hit:6.1%}  leak {raw.false:6.1%}  clean {raw.clean:6.1%}  "
              f"delay {scores[key]['delay']:4.0f} ms  level matched {scores[key]['gain_db']:+5.1f} dB")

    if extra and not args.recordings:
        for name in shown:
            for key, signal in extra["audio"](every[name]).items():
                outputs[key, name], gains[key] = signal, 1.0
    added = [v["id"] for v in extra["versions"]] if extra and not args.recordings else []

    args.out.mkdir(parents=True, exist_ok=True)
    listed = []
    for number, name in enumerate(shown):
        take = every[name]
        start = excerpt_start(take) if take.notes else 0.0
        a = int(start * RATE)
        length = int(SECONDS * RATE) if take.notes else min(len(take.audio), 40 * RATE)
        dry = take.audio[a:a + length]
        reference = 0.25
        data = {
            "seconds": len(dry) / RATE,
            "notes": [[round(n[0] - start, 3), round(n[1] - start, 3), round(n[2], 2)] for n in take.notes
                      if n[1] > start and n[0] < start + SECONDS],
            "audio": {"dry": audio_data(dry)},
            "spectrum": {"dry": spectrogram(dry, reference)},
        }
        for key in [*versions, *added]:
            wet = outputs[key, name][a:a + length] * gains[key]
            data["audio"][key] = audio_data(wet)
            data["spectrum"][key] = spectrogram(wet, reference)
        (args.out / f"take{number}.js").write_text(f"window.TAKES[{number}]={json.dumps(data)};")
        listed.append({"name": name, "start": start, "kind": kinds.get(name, "")})
        print(f"take{number}.js  {name}  from {start:.1f} s")

    index = {
        "strings": strings, "takes": listed, "spectrum": [SPEC_LOW, SPEC_HIGH], "target": TARGET, "scores": scores,
        "versions": [dict(id=k, group=v["group"], range=v.get("range"), lowest=v.get("lowest", False),
                          ratios=v.get("ratios", [0.5])) for k, v in versions.items()],
    }
    if added:
        index["versions"] += extra["versions"]
        index["groups"], index["tables"] = extra["groups"], extra["tables"]
    page = (HERE / "listen_page.html").read_text()
    page = page.replace("__TITLE__", strings["title"]).replace("__LANG__", strings["lang"])
    page = page.replace("/*__INDEX__*/null", json.dumps(index).replace("</", "<\\/"))
    # index.html for a browser; page.html without the skeleton, for hosts that add their own
    (args.out / "index.html").write_text('<!doctype html>\n<meta charset="utf-8">\n'
                                         '<meta name="viewport" content="width=device-width, initial-scale=1">\n' + page)
    (args.out / "page.html").write_text(page)
    print("open", args.out / "index.html")


if __name__ == "__main__":
    main()
