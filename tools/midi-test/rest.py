#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Out without the notes of the range (or without its lowest note), "Direct sound" on "No range": what is left of the guitar.

    python3 tools/midi-test/rest.py                  # the measurements
    python3 tools/midi-test/rest.py --listen FOLDER  # and what to listen to

Range Out in the Heavy mode is made of bands that add up to the input again, a constant time late. So the rest is the input,
that much late, minus Range Out: where nothing is separated, it is the input, untouched. It is the Out of the built plugin,
with its own detector. The result is in RESEARCH.md, 4.10.

chords        A low note (E2 to A2) and 1 to 3 others above C3, each recorded alone, strummed. What is left of the low note
              or missing of the others, against the level of the low note, by the time since it was picked; and how close
              the rest is to the others alone (SI-SDR). "cut": a high-pass filter at the top of the range, for comparison.
real playing  GuitarSet, player 05: the partials of the annotated notes in the rest against the input, as in playing.py.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import signal as sp

import data
import playing
import separation as sep
import study
from data import RATE
from host import Plugin

CASES = {"E2 to A2": (40, 45, 0), "E2 to B2": (40, 47, 0), "E2 to E3, lowest only": (40, 52, 1)}
SINCE = ((0, 50), (50, 150), (150, 800))      # ms after the pick
PICK = 0.3
CHORDS = 90


def separated(audio, low, high, lowest):
    return Plugin(worker=4, range_low=low, range_high=high, take=lowest, harmonics=100, heavy=1).run(audio)


def rest_of(audio, low, high, lowest):
    return Plugin(worker=4, range_low=low, range_high=high, take=lowest, down1_level=-60, direct_sound=1).run(audio)[0]


def delay():
    """Samples from the input to the sum of the bands."""
    audio = np.random.default_rng(1).normal(0, 0.05, RATE).astype(np.float32)
    audio = sp.sosfilt(sp.butter(4, (80, 1000), "band", fs=RATE, output="sos"), audio).astype(np.float32)
    out = Plugin(worker=4, range_low=23, range_high=88, harmonics=100, heavy=1).run(audio)[2]
    return round(sep.aligned(out, audio)[2] * RATE)


def late(audio, samples):
    return np.concatenate([np.zeros(samples, np.float32), audio[: len(audio) - samples]])


def left(audio, out, samples):
    return late(audio, samples) - out


def db(a, b):
    return 10 * np.log10((np.sum(a ** 2) + 1e-12) / (np.sum(b ** 2) + 1e-12))


def chord(number):
    random = np.random.default_rng(number)
    pool = study.state()[0]
    low, others = np.zeros((2, int(1.4 * RATE)), np.float32)
    study.put(low, int(PICK * RATE), study.piece(random, int(random.integers(40, 46))))
    above = [p for p in sorted(pool) if 48 <= p <= 69]
    for i, pitch in enumerate(sorted(random.choice(above, 1 + number % 3, replace=False))):
        study.put(others, int((PICK + 0.008 * (i + 1)) * RATE), study.piece(random, int(pitch)))
    return low, others


def judge_chord(job):
    number, samples = job
    low, others = chord(number)
    found = {}
    for name, (first, last, lowest) in CASES.items():
        rest = rest_of(low + others, first, last, lowest)
        wrong, reference = rest - late(others, samples), late(low, samples)
        cut = sp.sosfilt(sp.butter(4, playing.hz(last + 0.8), "high", fs=RATE, output="sos"), low)
        row = []
        for a, b in SINCE:
            part = slice(int((PICK + a / 1000) * RATE) + samples, int((PICK + b / 1000) * RATE) + samples)
            row += [db(wrong[part], reference[part]), db(cut[part], low[part])]
        alone = rest_of(others, first, last, lowest)
        found[name] = row + [sep.si_sdr(low + others, others), sep.si_sdr(rest, late(others, samples)),
                             sep.si_sdr(alone, late(others, samples))]
    return found


def judge_known(job):
    """The same for E2 to A2 with the notes known, so many ms after the pick: what a perfect detector would give."""
    number, samples, late_by = job
    low, others = chord(number)
    audio = low + others
    pitch = {"low": [], "others": []}
    random = np.random.default_rng(number)
    pitch["low"] = [int(random.integers(40, 46))]
    # (what chord() draws, again: the pitches are not in the sound)
    study.piece(random, pitch["low"][0])
    above = [p for p in sorted(study.state()[0]) if 48 <= p <= 69]
    pitch["others"] = sorted(random.choice(above, 1 + number % 3, replace=False))
    notes = [(PICK + late_by / 1000, 1.4, int(p)) for p in pitch["low"] + pitch["others"]]
    out = sep.process(audio, 40, 45, notes, 1.0, None, True)[1]
    wrong, reference = left(audio, out, samples) - late(others, samples), late(low, samples)
    parts = [slice(int((PICK + a / 1000) * RATE) + samples, int((PICK + b / 1000) * RATE) + samples) for a, b in SINCE]
    return [db(wrong[part], reference[part]) for part in parts] + [sep.si_sdr(left(audio, out, samples), late(others, samples))]


def judge_take(job):
    take, low, high, samples = job
    audio = take.audio()[: 20 * RATE]
    rest = rest_of(audio, low, high, 0)
    found = {kind: [] for kind in playing.KINDS}
    for start in range(0, len(audio) - playing.SIZE - samples, playing.SIZE):
        a, b = start / RATE, (start + playing.SIZE) / RATE
        near = [pitch for s, e, pitch in take.notes if s < b and e > a - 0.05]
        for pitch in (p for s, e, p in take.notes if s < a and e > b):
            inside = low - 0.3 <= pitch <= high + 0.3
            for h in (1, 2, 3, 4) if inside else (1,):
                f = h * playing.hz(pitch)
                if any(abs(12 * np.log2(k * playing.hz(q) / f)) < 1.5 for q in near if abs(q - pitch) > 0.5 for k in range(1, 9)):
                    continue
                before = playing.power(audio[start: start + playing.SIZE], f)
                if 10 * np.log10(before / (playing.WINDOW.sum() ** 2 / 4) + 1e-20) < -60:
                    continue
                after = playing.power(rest[start + samples: start + samples + playing.SIZE], f)
                kind = playing.KINDS[2] if not inside else playing.KINDS[0] if h == 1 else playing.KINDS[1]
                found[kind].append(10 * np.log10((after + 1e-12) / before))
    return found


def listen(folder, samples):
    from scipy.io import wavfile
    folder.mkdir(parents=True, exist_ok=True)

    def write(name, audio, gain):
        wavfile.write(folder / f"{name}.wav", RATE, (np.clip(audio * gain, -1, 1) * 32767).astype(np.int16))

    sounds = [(f"chord-{n}", sum(chord(n)), chord(n)[1]) for n in (1, 2, 5)]
    takes = [t for t in data.guitarset((data.TEST_PLAYER,)) if t.name.endswith("comp")]
    sounds += [(take.name, take.audio()[: 15 * RATE], None) for take in takes[::7][:5]]
    for name, audio, ideal in sounds:
        gain = 0.7 / np.abs(audio).max()
        _, octaves, out = separated(audio, 40, 47, 1)
        rest = rest_of(audio, 40, 47, 1)
        write(f"{name}-1-guitar", audio, gain)
        write(f"{name}-2-rest", rest, gain)
        write(f"{name}-3-low-note", out, gain)
        write(f"{name}-4-rest-and-octave-down", rest + octaves, gain * 0.8)
        if ideal is not None:
            write(f"{name}-5-ideal-rest", ideal, gain)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--listen", type=Path)
    args = parser.parse_args()
    samples = delay()
    print(f"the rest is {samples / RATE * 1000:.1f} ms late")
    if args.listen:
        listen(args.listen, samples)
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(judge_chord, [(n, samples) for n in range(CHORDS)], chunksize=5))
        print("| Chords | " + " | ".join(f"{a}-{b} ms{what}" for a, b in SINCE for what in ("", ", cut"))
              + " | SI-SDR before | after | no low note |\n|" + "---|" * (2 * len(SINCE) + 4))
        for name in CASES:
            print(f"| {name} | " + " | ".join(f"{v:.1f}" for v in np.median([row[name] for row in rows], axis=0)) + " |", flush=True)
        for late_by in (0, 40):
            rows = list(pool.map(judge_known, [(n, samples, late_by) for n in range(CHORDS)], chunksize=5))
            print(f"notes known {late_by} ms after the pick, E2 to A2: " + "  ".join(f"{v:.1f}" for v in np.median(rows, axis=0)), flush=True)
        takes = data.guitarset((data.TEST_PLAYER,))[::3]
        print("| Real playing | partials | median | a tenth below | a tenth above |\n|---|---|---|---|---|")
        for name, (low, high) in playing.RANGES.items():
            parts = list(pool.map(judge_take, [(take, low, high, samples) for take in takes]))
            for kind in playing.KINDS:
                v = np.concatenate([p[kind] for p in parts])
                print(f"| {name} | {kind} ({len(v)}) | {np.median(v):.1f} dB | {np.percentile(v, 10):.1f} dB | "
                      f"{np.percentile(v, 90):.1f} dB |", flush=True)


if __name__ == "__main__":
    main()
