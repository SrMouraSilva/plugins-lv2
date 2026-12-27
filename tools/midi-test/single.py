#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""The detector for one note at a time (plugins/src/midi-octaver/single.c) against the network, on real playing.

    python3 tools/midi-test/single.py tune      # the tuning, on the solos of GuitarSet player 04
    python3 tools/midi-test/single.py           # solos of player 05, electric bass, and the chords it is not made for

Needs what evaluate.py needs, with the activations of net-d2.
"""
import ctypes
import itertools
import json
import subprocess
import sys
from multiprocessing import Pool

import numpy as np

import data
import evaluate
from data import DATA, RATE, SOURCES


class Tuning(ctypes.Structure):
    _fields_ = [(n, ctypes.c_float) for n in ("threshold", "gate_db", "damped_db", "rise_db")] + [
        (n, ctypes.c_int) for n in ("steady", "steady_change", "lost")]


class Event(ctypes.Structure):
    _fields_ = [("note", ctypes.c_uint8), ("on", ctypes.c_uint8), ("level_db", ctypes.c_float)]


_library = None


def library():
    global _library
    if _library is None:
        target = DATA / "build" / f"single-{np.random.randint(1 << 30)}.so"
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cc", "-O3", "-ffast-math", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                        str(SOURCES / "single.c"), "-o", str(target), "-lm"], check=True)
        lib = ctypes.CDLL(str(target))
        target.unlink()
        lib.mo_single_default_tuning.restype = Tuning
        lib.mo_single_new.restype, lib.mo_single_new.argtypes = ctypes.c_void_p, [ctypes.c_double, ctypes.c_void_p]
        lib.mo_single_free.argtypes = [ctypes.c_void_p]
        lib.mo_single_process.restype = ctypes.c_uint32
        lib.mo_single_process.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
        _library = lib
    return _library


def notes_of(audio, rate=RATE, **changes):
    """The notes it says: (time on, time off, pitch)."""
    lib = library()
    tuning = lib.mo_single_default_tuning()
    for name, value in changes.items():
        setattr(tuning, name, value)
    audio = np.ascontiguousarray(audio, np.float32)
    handle = lib.mo_single_new(rate, ctypes.byref(tuning))
    events, count, position, since, out = (Event * 2)(), ctypes.c_int(), 0, {}, []
    while position < len(audio):
        position += lib.mo_single_process(handle, audio[position:].ctypes.data, len(audio) - position, events, ctypes.byref(count))
        for event in events[: count.value]:
            if event.on:
                since[event.note] = position / rate
            else:
                out.append((since.pop(event.note), position / rate, event.note))
    lib.mo_single_free(handle)
    return sorted(out + [(t, len(audio) / rate, note) for note, t in since.items()])


SETS = {"solos of player 04": lambda: [t for t in data.guitarset(("04",)) if t.name.endswith("solo")],
        "solos of player 05": lambda: [t for t in data.guitarset(("05",)) if t.name.endswith("solo")],
        "bass": data.bass,
        "chords of player 05": lambda: [t for t in data.guitarset(("05",)) if t.name.endswith("comp")]}


_takes = {}


def found_job(job):
    name, number, changes = job
    if name not in _takes:
        _takes[name] = SETS[name](), {}
    takes, sounds = _takes[name]
    take = takes[number]
    if changes is None:
        settings = json.loads((evaluate.RESULTS / "settings.json").read_text())["net-d2"]
        return take.notes, evaluate.decode(settings, *evaluate.load("net-d2", take))
    if number not in sounds:
        sounds[number] = take.audio()
    return take.notes, notes_of(sounds[number], **changes)


SHOWN = ("found", "in_time", "precision", "recall", "frame", "latency_ms", "latency_p90_ms", "again_hit", "false_again", "false_octave")


def measured(pool, name, changes, every=1):
    tally = evaluate.Tally()
    for reference, found in pool.map(found_job, [(name, n, changes) for n in range(0, len(SETS[name]()), every)], 1):
        tally.add(reference, found)
    return tally.result()


GRID = dict(threshold=(0.1, 0.15, 0.2), gate_db=(-55.0, -50.0, -45.0), damped_db=(9.0, 12.0, 15.0, 99.0), rise_db=(3.0, 4.5, 6.0, 9.0),
            steady=(2, 3, 4), steady_change=(6, 10, 14), lost=(6, 12, 24))


def score(r):
    return r["found"] + 0.5 * r["in_time"] + 0.5 * r["frame"]


def tune(pool):
    """One value at a time, twice round."""
    default = library().mo_single_default_tuning()
    best = {n: getattr(default, n) for n in GRID}
    result = measured(pool, "solos of player 04", best, 2)
    print("start", {k: round(result[k], 3) for k in SHOWN})
    for _, name in itertools.product(range(2), GRID):
        for value in GRID[name]:
            if value == best[name]:
                continue
            tried = measured(pool, "solos of player 04", {**best, name: value}, 2)
            print(f"  {name} {value}: {score(tried):.3f} (now {score(result):.3f})", flush=True)
            if score(tried) > score(result) + 0.002:
                best, result = {**best, name: value}, tried
    print("chosen", best, {k: round(result[k], 3) for k in SHOWN})


def main():
    with Pool(4) as pool:
        if sys.argv[1:] == ["tune"]:
            return tune(pool)
        for name in SETS:
            print(name)
            for system, changes in (("network", None), ("one note", {})):
                r = measured(pool, name, changes)
                print(f"   {system:9s}", "  ".join(f"{k} {r[k]:.3f}" if r[k] < 2 else f"{k} {r[k]:.0f}" for k in SHOWN), flush=True)


if __name__ == "__main__":
    main()
