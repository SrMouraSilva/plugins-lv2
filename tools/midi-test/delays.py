#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""How late each output of the built plugin is, note by note: the figures of the delays that the interface shows.

    python3 tools/midi-test/delays.py

A pure tone that starts in 10 ms; the time from half of its level at the input to half of the final level at the output.
A pure tone has no harmonics, so this is the fundamental, which Range Out lets through without waiting for the detector.
"""
import numpy as np
from scipy import signal as sp

from data import RATE
from host import Plugin

NOTES = (23, 28, 33, 40, 45, 52, 59, 64, 71, 76, 83, 88)


def half(audio):
    """When the level reaches half of the final one (s)."""
    level = np.abs(sp.hilbert(np.concatenate([audio, np.zeros(RATE // 10)])))[: len(audio)]
    final = np.median(level[int(0.7 * RATE): int(0.9 * RATE)])
    return np.argmax(level > final / 2) / RATE if final > 1e-5 else np.nan


def main():
    time = np.arange(RATE) / RATE
    print("| note | Range Out | Range Out, heavy | -2 oct | -1 oct | +1 oct | -1 oct, Quick | -2 oct, Quick | -1 oct, Vintage |\n|---|---|---|---|---|---|---|---|---|")
    for note in NOTES:
        rise = np.clip((time - 0.1) / 0.01, 0, 1)
        audio = (0.1 * np.sin(2 * np.pi * 440 * 2 ** ((note - 69) / 12) * time) * (0.5 - 0.5 * np.cos(np.pi * rise))).astype(np.float32)
        row = []
        for heavy in (0, 1):
            row.append(Plugin(worker=4, range_low=23, range_high=88, harmonics=100, heavy=heavy).run(audio)[2])
        for voice in ("down2_level", "down1_level", "up1_level"):
            levels = {name: -60 for name in ("down2_level", "down1_level", "up1_level")}
            row.append(Plugin(worker=4, range_low=23, range_high=88, **{**levels, voice: 0}).run(audio)[1])
        for mode, voice in ((2, "down1_level"), (2, "down2_level"), (3, "down1_level")):
            levels = {name: -60 for name in ("down2_level", "down1_level", "up1_level")}
            row.append(Plugin(worker=4, range_low=23, range_high=88, mode=mode, **{**levels, voice: 0}).run(audio)[1])
        print(f"| {note} | " + " | ".join(f"{(half(out) - half(audio)) * 1000:.0f}" for out in row) + " |", flush=True)


if __name__ == "__main__":
    main()
