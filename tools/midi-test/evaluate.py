#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Compares ways of turning a guitar into MIDI notes, judged by what a musician would get while playing.

    python3 tools/midi-test/evaluate.py activations dsp                 # what a system says of every take (cached)
    python3 tools/midi-test/evaluate.py activations bp                  # basic-pitch, offline and live (slow)
    python3 tools/midi-test/evaluate.py activations net-d2 --model data/model-d2.pt
    python3 tools/midi-test/evaluate.py tune dsp bp-live-93 net-d2      # note thresholds, on the validation takes only
    python3 tools/midi-test/evaluate.py score                           # every tuned system, on the test takes

Every note-on counts at the moment a real-time system would send it. A reference note is found by the first unused
note-on of its pitch from 50 ms before its start to a window after it: 1 s ("found at all"), 100 ms ("in time to play")
or 50 ms ("on time", the usual measure of transcription). basic-pitch offline hears the whole recording before it says
anything: its times are not those of a real-time system and it only shows how good the notes can be.

Splits: the thresholds of every system are chosen on takes of GuitarSet player 04 ("validation"), and a choice is looked at
again on the rest of that player ("check") before it is kept; the measurements are on player 05, on IDMT-SMT-Guitar, on an
electric guitar and on an electric bass. basic-pitch was trained with GuitarSet, so only the others are new to every system.

Beside the scores, the mistakes are counted by kind: notes struck again while they sound (or within 50 ms of their end), and
false notes that repeat a sounding note, are octaves away from one or are the semitone beside one.
"""
import argparse
import ctypes
import itertools
import json
import subprocess
import sys

import numpy as np

import data
import systems
from data import DATA, HERE, LOW_NOTE, NOTES, SOURCES

CACHE = DATA / "activations"
RESULTS = HERE / "results"
EARLY = 0.05
WINDOWS = {"found": 1.0, "in_time": 0.1, "on_time": 0.05}
RANGE = (40, 47)                      # E2 to B2, an example of a range to octave: the bass notes of a guitar


def takes_of(split):
    if split == "validation":
        return data.guitarset((data.VALIDATION_PLAYER,))[::3]
    if split == "check":
        return [t for i, t in enumerate(data.guitarset((data.VALIDATION_PLAYER,))) if i % 3]
    if split == "guitarset":
        return data.guitarset((data.TEST_PLAYER,))
    return {"idmt": data.idmt, "electric": data.electric, "bass": data.bass}[split]()


SPLITS = ("validation", "guitarset", "idmt")
# measured with the systems that are not slow: python3 evaluate.py activations net-d2 --model ... makes them too
MORE_SPLITS = ("check", "electric", "bass")
MEASURED = ("idmt", "guitarset", "electric", "bass")


def cache_path(system, take):
    return CACHE / system / (take.name.replace("/", "__") + ".npz")


def make_activations(system, model, shard=(0, 1)):
    if system == "bp":
        session = systems.bp_session()
        names = [f"bp-live-{l}" for l in systems.BP_LOOKAHEAD]
        for split in SPLITS:
            takes = takes_of(split)[shard[0]::shard[1]]
            for number, take in enumerate(takes):
                if split != "validation":
                    path = cache_path("bp-offline", take)
                    if not path.exists():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        np.savez_compressed(path, notes=np.array(systems.bp_offline(session, take), float).reshape(-1, 3))
                if all(cache_path(n, take).exists() for n in names):
                    continue
                for name, (active, onset, times) in systems.bp_live(session, take).items():
                    save(name, take, active, onset, times)
                print(f"basic-pitch {split} {number + 1}/{len(takes)} {take.name}", flush=True)
        return
    run = systems.dsp if system == "dsp" else systems.net(HERE / model)
    for split in SPLITS + MORE_SPLITS:
        for take in takes_of(split)[shard[0]::shard[1]]:
            save(system, take, *run(take))
        print(system, split, "done", flush=True)


def save(system, take, active, onset, times, rise=None):
    path = cache_path(system, take)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, active=np.round(active * 255).astype(np.uint8),
                        onset=np.round(onset * 255).astype(np.uint8), times=times,
                        **({} if rise is None else {"rise": rise.astype(np.float16)}))


def load(system, take):
    saved = np.load(cache_path(system, take))
    return (np.ascontiguousarray(saved["active"], np.float32) / 255,
            np.ascontiguousarray(saved["onset"], np.float32) / 255, saved["times"],
            np.ascontiguousarray(saved["rise"], np.float32) if "rise" in saved else None)


class Settings(ctypes.Structure):
    _fields_ = [("on", ctypes.c_float), ("off", ctypes.c_float), ("onset", ctypes.c_float),
                ("again", ctypes.c_float), ("rise", ctypes.c_float),
                ("confirm", ctypes.c_int), ("release", ctypes.c_int), ("retrigger", ctypes.c_int)]


_library = None


def decode(settings, active, onset, times, rise=None):
    """The notes the plugin's note states make of activations: (time on, time off, pitch)."""
    global _library
    if _library is None:
        target = DATA / "build" / f"notes-{np.random.randint(1 << 30)}.so"
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cc", "-O3", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", f"-I{SOURCES}",
                        str(SOURCES / "notes.c"), str(HERE / "notes_run.c"), "-o", str(target)], check=True)
        _library = ctypes.CDLL(str(target))
        target.unlink()
    step = float(np.median(np.diff(times)))
    ms = lambda value: max(1, int(round(value / 1000 / step)))
    c = Settings(settings["on"], settings["off"], settings["onset"],
                 settings.get("again", settings["onset"]), settings.get("rise", 0), 1 + int(round(settings["confirm_ms"] / 1000 / step)),
                 ms(settings["release_ms"]), ms(60))
    events = np.zeros((40000, 3), np.int32)
    n = _library.mo_notes_run(ctypes.byref(c), active.ctypes.data_as(ctypes.c_void_p),
                              onset.ctypes.data_as(ctypes.c_void_p),
                              None if rise is None else rise.ctypes.data_as(ctypes.c_void_p), len(times),
                              events.ctypes.data_as(ctypes.c_void_p), len(events))
    started, notes = {}, []
    for t, note, on in events[:n]:
        if on:
            started[note] = times[t]
        else:
            notes.append((started.pop(note), times[t], note + LOW_NOTE))
    notes += [(t, times[-1], note + LOW_NOTE) for note, t in started.items()]
    return sorted(notes)


def match(reference, found, window):
    """Pairs (reference index, found index), one to one, in order of time."""
    by_pitch = {}
    for i, (start, _, pitch) in enumerate(found):
        by_pitch.setdefault(int(pitch), []).append((start, i))
    for options in by_pitch.values():
        options.sort()
    used, pairs = {p: 0 for p in by_pitch}, []
    for r, (start, _, pitch) in enumerate(reference):
        p = int(round(pitch))
        options = by_pitch.get(p, [])
        k = used.get(p, 0)
        while k < len(options) and options[k][0] < start - EARLY:
            k += 1
        if k < len(options) and options[k][0] <= start + window:
            pairs.append((r, options[k][1]))
            k += 1
        used[p] = k
    return pairs


def raster(notes, frames):
    grid = np.zeros((frames, NOTES), bool)
    for start, end, pitch in notes:
        note = int(round(pitch)) - LOW_NOTE
        if 0 <= note < NOTES:
            grid[max(0, int(np.ceil(start * 100))): max(0, int(np.ceil(end * 100))), note] = True
    return grid


class Tally:
    def __init__(self):
        self.count = {}
        self.latency = []

    def add(self, reference, found):
        c = self.count
        reference = [n for n in reference if LOW_NOTE <= round(n[2]) < LOW_NOTE + NOTES]
        c["reference"] = c.get("reference", 0) + len(reference)
        c["detections"] = c.get("detections", 0) + len(found)
        for name, window in WINDOWS.items():
            pairs = match(reference, found, window)
            c[name] = c.get(name, 0) + len(pairs)
            if name == "found":
                self.latency += [found[f][0] - reference[r][0] for r, f in pairs]
                inside = lambda p: RANGE[0] <= round(p) <= RANGE[1]
                c["range_reference"] = c.get("range_reference", 0) + sum(inside(n[2]) for n in reference)
                c["range_found"] = c.get("range_found", 0) + sum(inside(n[2]) for n in found)
                c["range_hit"] = c.get("range_hit", 0) + sum(inside(reference[r][2]) for r, _ in pairs)
                self.kinds(reference, found, pairs)
        frames = int(max([n[1] for n in reference] + [0]) * 100) + 1
        a, b = raster(reference, frames), raster(found, frames)
        for key, value in (("both", (a & b).sum()), ("frames_reference", a.sum()), ("frames_found", b.sum())):
            c[key] = c.get(key, 0) + int(value)

    def kinds(self, reference, found, pairs):
        """Counts the notes struck again, how many were found, and the false notes by what they mistake."""
        c = self.count
        last, hit = {}, {r for r, _ in pairs}
        for r, (start, end, pitch) in enumerate(reference):
            again = start - last.get(round(pitch), -1) < 0.05
            c["again"] = c.get("again", 0) + again
            c["again_hit"] = c.get("again_hit", 0) + (again and r in hit)
            last[round(pitch)] = max(end, last.get(round(pitch), -1))
        right = {f for _, f in pairs}
        for f, (start, _, pitch) in enumerate(found):
            if f in right:
                continue
            apart = {abs(int(pitch) - round(n[2])) for n in reference if n[0] - EARLY <= start <= n[1] + EARLY}
            for kind, distances in (("false_again", {0}), ("false_octave", {12, 24}), ("false_semitone", {1})):
                if apart & distances:
                    c[kind] = c.get(kind, 0) + 1
                    break

    def result(self):
        c = self.count
        f1 = lambda hit, a, b: 2 * hit / max(1, a + b)
        out = {name: f1(c[name], c["reference"], c["detections"]) for name in WINDOWS}
        out["precision"] = len(self.latency) / max(1, c["detections"])
        out["recall"] = len(self.latency) / max(1, c["reference"])
        out["frame"] = f1(c["both"], c["frames_reference"], c["frames_found"])
        out["latency_ms"] = float(np.median(self.latency) * 1000) if self.latency else None
        out["latency_p90_ms"] = float(np.percentile(self.latency, 90) * 1000) if self.latency else None
        out["range_hit"] = c["range_hit"] / max(1, c["range_reference"])
        out["range_false"] = 1 - c["range_hit"] / max(1, c["range_found"])
        out["again_hit"] = c["again_hit"] / max(1, c["again"])
        # for each 100 notes that were played
        for kind in ("false_again", "false_octave", "false_semitone"):
            out[kind] = 100 * c.get(kind, 0) / max(1, c["reference"])
        out["notes"] = c["reference"]
        return out


def measure(settings, loaded):
    tally = Tally()
    for take, said in loaded:
        tally.add(take.notes, decode(settings, *said))
    return tally.result()


def tune(system):
    loaded = [(t, load(system, t)) for t in takes_of("validation")]
    grid = {"on": (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95), "off_ratio": (0.35, 0.6, 0.85),
            "onset": (0.3, 0.5, 0.7, 0.85, 1.01), "release_ms": (20, 50, 100), "confirm_ms": (0, 10, 30, 60)}
    coarse = [(1, 3, 5), (0, 2), (1, 3), (1,), (0, 1)]
    if loaded[0][1][3] is not None:   # the level of the notes is known: it helps to tell the ones struck again
        grid |= {"again": (0.4, 0.5, 0.6, 0.7, 0.85), "rise": (0, 3, 4, 5, 6)}
        coarse += [(1, 3), (1,)]
    score = lambda r: (r["found"] + r["in_time"] + r["frame"]) / 3

    def make(values):
        s = dict(zip(grid, values))
        s["off"] = round(s["on"] * s.pop("off_ratio"), 3)
        return s

    # a coarse look at everything, then every neighbour of the best few
    keys = list(grid)
    seen = {}

    def value(choice):
        if choice not in seen:
            settings = make([grid[k][i] for k, i in zip(keys, choice)])
            result = measure(settings, loaded)
            seen[choice] = (score(result), settings, result["precision"])
        return seen[choice][0]

    for choice in itertools.product(*coarse):
        value(choice)
    while True:
        best = max(seen, key=value)
        before = len(seen)
        for axis in range(len(keys)):
            for step in (-2, -1, 1, 2):
                i = best[axis] + step
                if 0 <= i < len(grid[keys[axis]]):
                    value(best[:axis] + (i,) + best[axis + 1:])
        if max(seen, key=value) == best or len(seen) == before:
            break
    # among the settings that score the same (within a thousandth), the one that sends the fewest wrong notes
    best = max((c for c in seen if value(c) >= value(best) - 0.001), key=lambda c: seen[c][2])
    print(system, len(seen), "settings tried; validation", round(seen[best][0], 4), seen[best][1], flush=True)
    return seen[best][1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("activations", "tune", "score"))
    parser.add_argument("systems", nargs="*")
    parser.add_argument("--model")
    parser.add_argument("--shard", default="0/1", help="i/n: only every n-th take, to run basic-pitch in several processes")
    parser.add_argument("--splits", nargs="*", help="what to score on (default: every test set)")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    settings_file = RESULTS / "settings.json"
    settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}

    if args.step == "activations":
        for system in args.systems:
            make_activations(system, args.model, tuple(int(v) for v in args.shard.split("/")))
    elif args.step == "tune":
        for system in args.systems:
            chosen = tune(system)
            # read again: other systems may have been tuned meanwhile
            settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
            settings[system] = chosen
            settings_file.write_text(json.dumps(settings, indent=2, sort_keys=True) + "\n")
    else:
        scores_file = RESULTS / "scores.json"
        scores = json.loads(scores_file.read_text()) if scores_file.exists() else {}
        names = args.systems or sorted(settings) + ["bp-offline"]
        for split in args.splits or MEASURED:
            takes = takes_of(split)
            for system in names:
                if not all(cache_path(system, take).exists() for take in takes):
                    print(split, system, "has no activations: not measured")
                    continue
                if system == "bp-offline":
                    tally = Tally()
                    for take in takes:
                        tally.add(take.notes, [tuple(n) for n in np.load(cache_path(system, take))["notes"]])
                    result = tally.result()
                    # it speaks only after the recording: no latency to report
                    result["latency_ms"] = result["latency_p90_ms"] = None
                else:
                    result = measure(settings[system], [(t, load(system, t)) for t in takes])
                scores.setdefault(split, {})[system] = result
                print(split, system, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in result.items()}, flush=True)
        scores_file.write_text(json.dumps(scores, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    sys.exit(main())
