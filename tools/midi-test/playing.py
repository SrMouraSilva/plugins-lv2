#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""What Range Out keeps and what it lets through on real playing, with the built plugin.

    python3 tools/midi-test/playing.py                            # the plugin built in plugins/resources, in its two modes
    python3 tools/midi-test/playing.py path/to/another.so         # and another build of it, to compare

GuitarSet, player 05 (not in the training), the first 20 s of every third take. There is no recording of the range alone to
compare with, so the partials of the annotated notes are looked at: in each stretch of 256 ms, the level of a partial in
Range Out against its level in the input (dB, 0 is all of it), where no harmonic of another note is within 1.5 semitones.
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import data
from data import RATE
from host import BINARY, Plugin

RANGES = {"E2 to B2": (40, 47), "E2 to E3": (40, 52), "C3 to B3": (48, 59)}
SIZE = int(0.256 * RATE)
WINDOW = np.hanning(SIZE)
DELAY = int(0.008 * RATE)              # about that of Range Out
KINDS = ("fundamental", "harmonics 2-4", "other notes")


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def power(x, frequency):
    return abs(np.dot(x * WINDOW, np.exp(-2j * np.pi * frequency * np.arange(SIZE) / RATE))) ** 2


def judge(job):
    take, binary, low, high, heavy = job
    audio = take.audio()[: 20 * RATE]
    separated = Plugin(binary=binary, worker=4, range_low=low, range_high=high, harmonics=100, heavy=heavy).run(audio)[2]
    found = {kind: [] for kind in KINDS}
    for start in range(0, len(audio) - SIZE - DELAY, SIZE):
        a, b = start / RATE, (start + SIZE) / RATE
        near = [pitch for s, e, pitch in take.notes if s < b and e > a - 0.05]
        for pitch in (p for s, e, p in take.notes if s < a and e > b):
            inside = low - 0.3 <= pitch <= high + 0.3
            for h in (1, 2, 3, 4) if inside else (1,):
                f = h * hz(pitch)
                if any(abs(12 * np.log2(k * hz(q) / f)) < 1.5 for q in near if abs(q - pitch) > 0.5 for k in range(1, 9)):
                    continue
                before = power(audio[start: start + SIZE], f)
                if 10 * np.log10(before / (WINDOW.sum() ** 2 / 4) + 1e-20) < -60:
                    continue
                after = power(separated[start + DELAY: start + DELAY + SIZE], f)
                kind = KINDS[2] if not inside else KINDS[0] if h == 1 else KINDS[1]
                found[kind].append(10 * np.log10((after + 1e-12) / before))
    return found


def main():
    takes = data.guitarset((data.TEST_PLAYER,))[::3]
    with ProcessPoolExecutor(3) as pool:
        for binary, heavy in [(b, h) for b in (str(BINARY), *sys.argv[1:]) for h in (0, 1)]:
            print(f"{binary}, {'heavy' if heavy else 'normal'}\n| Range | partials | median | a tenth below | above -12 dB |\n|---|---|---|---|---|")
            for name, (low, high) in RANGES.items():
                parts = list(pool.map(judge, [(take, binary, low, high, heavy) for take in takes]))
                for kind in KINDS:
                    v = np.concatenate([p[kind] for p in parts])
                    print(f"| {name} | {kind} ({len(v)}) | {np.median(v):.1f} dB | {np.percentile(v, 10):.1f} dB | "
                          f"{100 * np.mean(v > -12):.0f} % |", flush=True)


if __name__ == "__main__":
    main()
