#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""How long after the pick the built plugin sends the MIDI note, by the register of the note.

    python3 tools/midi-test/latency.py

Notes recorded one at a time (IDMT-SMT-Guitar, subset 2, the files that go up the frets). The start of each is taken from
the sound itself, not from the annotation: the first 2 ms whose level reaches a tenth of the loudest of the note. The
time is the one of the plugin in a host with blocks of 128 samples at 48 kHz and a worker that answers at the next
block; the processing time of a slower processor comes on top.
"""
import sys

import numpy as np

import data
from data import RATE
from host import Plugin

REGISTERS = (("E2 to B2", 40, 47), ("C3 to B3", 48, 59), ("C4 to B4", 60, 71), ("C5 and up", 72, 88))
STEP = RATE // 500                    # 2 ms


def start_in_sound(audio, annotated):
    a = max(int((annotated - 0.08) * RATE), 0)
    piece = audio[a: int((annotated + 0.15) * RATE)]
    level = np.array([np.sqrt(np.mean(piece[i: i + STEP] ** 2)) for i in range(0, len(piece) - STEP, STEP // 4)])
    first = np.argmax(level >= 0.1 * level.max())
    return (a + first * (STEP // 4) + STEP // 2) / RATE


def main():
    found = {name: [] for name, *_ in REGISTERS}
    missed = {name: 0 for name, *_ in REGISTERS}
    for take in data.idmt():
        if not take.name.startswith("dataset2/") or "_fret_" not in take.name:
            continue
        audio = take.audio()
        plugin = Plugin(worker=0, midi_notes=2, range_low=28, range_high=88, single_note="--single" in sys.argv)
        plugin.run(audio)
        sent = [(time / RATE, note) for time, status, note, _ in plugin.midi if status & 0xF0 == 0x90]
        for start, _, pitch in take.notes:
            note = int(round(pitch))
            begin = start_in_sound(audio, start)
            after = [t - begin for t, n in sent if n == note and -0.02 < t - begin < 0.6]
            for name, low, high in REGISTERS:
                if low <= note <= high:
                    if after:
                        found[name].append(after[0] * 1000)
                    else:
                        missed[name] += 1
    print("| notes | heard | median | 90 % within |\n|---|---|---|---|")
    for name, *_ in REGISTERS:
        values = found[name]
        total = len(values) + missed[name]
        print(f"| {name} | {len(values)} of {total} | {np.median(values):.0f} ms | {np.percentile(values, 90):.0f} ms |")
    every = [v for values in found.values() for v in values]
    total = len(every) + sum(missed.values())
    print(f"| all | {len(every)} of {total} | {np.median(every):.0f} ms | {np.percentile(every, 90):.0f} ms |")


if __name__ == "__main__":
    main()
