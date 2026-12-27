#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""How far the MIDI of each take of Guitar-TECHS is from its sound: writes techs_sync.json, which data.techs() reads.

    python3 tools/midi-test/techs_sync.py

The MIDI is from 10 to 30 ms late in most takes and some 50 ms early in others. The note model says when it hears each note:
the move of the annotation at which the most is heard in the 80 ms after the starts and the least in the 80 ms before them
is compared with the same measure on GuitarSet, whose annotation is what the training calls on time. Only the time of a
whole take is taken from the model, never which notes there are.
"""
import json

import numpy as np

import data
import systems

MOST = 15        # frames of 10 ms, each way


def lag(net, take):
    active, _, _, _ = net(take)
    active = active > 0.5
    starts = [(int(a * 100), int(round(p)) - data.LOW_NOTE) for a, b, p in take.notes if b - a > 0.1]

    def heard(move):
        total = 0.0
        for start, note in starts:
            i = start + move
            if 8 <= i < len(active) - 8 and 0 <= note < data.NOTES:
                total += active[i: i + 8, note].mean() - active[i - 8: i, note].mean()
        return total

    return max(range(-MOST, MOST + 1), key=heard)


def main():
    net = systems.net(data.DATA / "model-d2.pt")
    usual = float(np.median([lag(net, take) for take in data.guitarset(data.TRAIN_PLAYERS)[::12]]))
    print("GuitarSet:", usual, "frames", flush=True)
    moves = {}
    for take in data.techs(raw=True):
        moves[take.name] = round((lag(net, take) - usual) / 100, 3)
        print(take.name, moves[take.name], flush=True)
    data.TECHS_SYNC.write_text(json.dumps(moves, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
