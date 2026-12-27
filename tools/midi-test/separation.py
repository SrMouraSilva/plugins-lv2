#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""How well a range of notes is separated from the rest, with and without knowing the notes.

    python3 tools/midi-test/separation.py oracle                         # what knowing the notes could give at best
    python3 tools/midi-test/separation.py oracle net-d2 dsp bp-live-93   # and with detectors tuned by evaluate.py

The sound is always processed as it arrives (plugins/src/octaver); a detector only tells it, when it finds out, which
notes are playing. "frequency" is Range Octaver as released: no notes.

Two measurements:

mixtures    Single notes recorded one at a time (IDMT-SMT-Guitar, subset 2), added into small chords, so that what the
            separated range should sound like is known: the recordings of the notes of the range, added up. SI-SDR of
            the range output against that, its delay taken out (higher is better); `delay_ms` is that delay; `rest` is
            how much of notes that are all outside the range comes out anyway (dB, lower is better); `kept` is the
            level of notes that are all in the range, alone (0 dB is all of it).
recordings  Real playing (GuitarSet, player 05), judged on the octave output by the annotated notes, as for Range
            Octaver (tools/octaver-test/measure.py): the share of the notes of the range that are octaved (`hit`), of
            the others that are too (`false`) and of the energy of the output that belongs to octaves of the range
            (`clean`).
"""
import argparse
import ctypes
import json
import sys

import numpy as np
from scipy import signal as sp

import data
import evaluate
import systems
from data import DATA, HERE, RATE, Take

sys.path.insert(0, str(HERE.parent / "octaver-test"))
import measure  # noqa: E402
import octaver  # noqa: E402

RANGES = {"E2-B2": (40, 47), "E2-E3": (40, 52), "C3-B3": (48, 59)}
BLOCK = 64
MIXTURES = 120                      # for each range


# The thresholds of the likely notes, which the filter of the range goes by (LIKELY_ON and LIKELY_OFF of engine.c)
LIKELY = {"on": 0.5, "onset": 0.5, "off": 0.3, "again": 2.0}


def process(audio, low, high, notes=None, harmonics=0.0, likely=None, heavy=True):
    """(octave output, range output). `notes`: (known from, known until, pitch) in seconds, or None. `likely`: the same for
    the list the filter of the range goes by (`notes` when it is not given). `heavy`: with those filters, or the normal mode."""
    lib = octaver.library()
    dsp = octaver.Dsp(RATE)
    assert lib.octaver_with_range(dsp.handle)
    audio = np.ascontiguousarray(audio, np.float32)
    octaves, separated = np.zeros_like(audio), np.zeros_like(audio)
    known = octaver.Notes()
    settings = octaver.Settings(low, high, False, False, 0.0, 1.0, 0.0, None, harmonics, heavy)
    changes = []
    if notes is not None:
        settings.notes = ctypes.pointer(known)
        for which, listed in enumerate((notes, notes if likely is None else likely)):
            for start, end, pitch in listed:
                changes.append((int(start * RATE), which, int(round(pitch)), 1))
                changes.append((int(end * RATE), which, int(round(pitch)), -1))
        changes.sort()
    count = np.zeros((2, 128), int)
    lists = (known.sounding, known.likely)
    next_change = 0
    for start in range(0, len(audio), BLOCK):
        while next_change < len(changes) and changes[next_change][0] <= start:
            _, which, pitch, step = changes[next_change]
            count[which, pitch] += step
            lists[which][pitch] = int(count[which, pitch] > 0)
            next_change += 1
        size = min(BLOCK, len(audio) - start)
        lib.octaver_process_split(dsp.handle, ctypes.byref(settings), audio[start:].ctypes.data,
                                  octaves[start:].ctypes.data, separated[start:].ctypes.data, None, size)
    return octaves, separated


def single_notes():
    """Notes recorded one at a time: {MIDI note: [audio, ...]}."""
    found = {}
    for take in data.idmt():
        if not take.name.startswith("dataset2/") or "_fret_" not in take.name:
            continue
        audio = take.audio()
        for index, (start, end, pitch) in enumerate(take.notes):
            following = take.notes[index + 1][0] if index + 1 < len(take.notes) else len(audio) / RATE
            a, b = int((start - 0.005) * RATE), int(min(end + 0.05, following - 0.01) * RATE)
            piece = audio[max(a, 0): b].copy()
            if len(piece) < 0.25 * RATE:
                continue
            fade = int(0.003 * RATE)
            piece[:fade] *= np.linspace(0, 1, fade)
            piece[-10 * fade:] *= np.linspace(1, 0, 10 * fade)
            piece *= 0.08 / max(np.sqrt(np.mean(piece[: RATE // 4] ** 2)), 1e-6)
            found.setdefault(int(round(pitch)), []).append(piece)
    return found


def mixtures(low, high, notes, count=MIXTURES, seed=3):
    """(the notes of the range, the others): two Takes of the same length each."""
    random = np.random.default_rng(seed + low * 100 + high)
    inside = [p for p in notes if low <= p <= high]
    outside = [p for p in notes if (p < low or p > high) and p <= high + 24]
    length = int(1.6 * RATE)
    for number in range(count):
        groups = []
        for options in (inside, outside):
            audio, found = np.zeros(length, np.float32), []
            for pitch in random.choice(options, size=random.integers(1, 3), replace=False):
                piece = notes[int(pitch)][random.integers(len(notes[int(pitch)]))]
                piece = piece * 10 ** (random.uniform(-4, 4) / 20)
                start = int((0.1 + random.uniform(0, 0.4)) * RATE)
                size = min(len(piece), length - start)
                audio[start: start + size] += piece[:size]
                found.append((start / RATE + 0.005, (start + size) / RATE - 0.05, float(pitch)))
            groups.append(Mix(f"mix-{low}-{high}-{number}-{len(groups)}", audio, sorted(found)))
        yield groups


class Mix(Take):
    def __init__(self, name, samples, notes):
        super().__init__(name, None, notes)
        self.samples = samples

    def audio(self):
        return self.samples


def aligned(estimate, reference, longest=int(0.05 * RATE)):
    """(estimate and reference with the delay of the estimate taken out, that delay in seconds)."""
    both = sp.correlate(estimate, reference, mode="full", method="fft")[len(reference) - 1: len(reference) - 1 + longest]
    lag = int(np.argmax(both))
    return estimate[lag:], reference[: len(estimate) - lag], lag / RATE


def si_sdr(estimate, reference):
    scale = np.dot(estimate, reference) / max(np.dot(reference, reference), 1e-12)
    target = scale * reference
    return 10 * np.log10(max(np.sum(target ** 2), 1e-12) / max(np.sum((estimate - target) ** 2), 1e-12))


def level_db(x, reference):
    return 10 * np.log10((np.sum(x ** 2) + 1e-12) / (np.sum(reference ** 2) + 1e-12))


class Detector:
    """Which notes a system knows to be sounding, and since when."""

    def __init__(self, name, settings):
        self.name = name
        self.settings = settings.get(name)
        if name.startswith("net-"):
            self.run = systems.net(DATA / f"model-{name[4:]}.pt")
        elif name.startswith("bp-live-"):
            self.session = systems.bp_session()
            self.run = lambda take: systems.bp_live(self.session, take)[name]
        elif name == "dsp":
            self.run = systems.dsp

    def of_mixture(self, take):
        """(the notes, the likely ones)"""
        if self.name == "oracle":
            return take.notes, None
        said = self.run(take)
        likely = evaluate.decode({**self.settings, **LIKELY}, *said) if self.name.startswith("net-") else None
        return evaluate.decode(self.settings, *said), likely

    def of_recording(self, take):
        if self.name == "oracle":
            return take.notes
        return evaluate.decode(self.settings, *evaluate.load(self.name, take))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("detectors", nargs="*")
    parser.add_argument("--only", choices=("mixtures", "recordings"))
    parser.add_argument("--harmonics", type=float, nargs="+", default=(0.0, 1.0))
    args = parser.parse_args()
    evaluate.RESULTS.mkdir(exist_ok=True)
    settings_file = evaluate.RESULTS / "settings.json"
    settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
    results_file = evaluate.RESULTS / "separation.json"
    results = json.loads(results_file.read_text()) if results_file.exists() else {}

    methods = [("frequency", None, 0.0)]
    for name in args.detectors:
        detector = Detector(name, settings)
        methods += [(f"{name} h{int(100 * h)}{mode}", detector, h) for h in args.harmonics for mode in ("", " heavy")]

    def store(part, range_name, method, values):
        results.setdefault(part, {}).setdefault(range_name, {})[method] = {k: round(float(v), 3) for k, v in values.items()}
        print(part, range_name, f"{method:18s}", "  ".join(f"{k} {v:7.2f}" for k, v in values.items()), flush=True)
        results_file.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")

    if args.only != "recordings":
        notes = single_notes()
        for range_name, (low, high) in RANGES.items():
            cases = []
            for wanted, others in mixtures(low, high, notes):
                both = Mix(wanted.name + "-all", wanted.audio() + others.audio(), sorted(wanted.notes + others.notes))
                cases.append((wanted, others, both))
            known = {}
            for method, detector, harmonics in methods:
                sdr, rest, kept, delay = [], [], [], []
                for wanted, others, both in cases:
                    out = []
                    for take in (both, others, wanted):
                        found = likely = None
                        heavy = method.endswith("heavy")
                        if detector is not None:
                            key = (detector.name, take.name)
                            if key not in known:
                                known[key] = detector.of_mixture(take)
                            found, likely = known[key]
                        out.append(process(take.audio(), low, high, found, harmonics, likely, heavy)[1])
                    estimate, reference, lag = aligned(out[0], wanted.audio())
                    sdr.append(si_sdr(estimate, reference))
                    delay.append(lag * 1000)
                    rest.append(level_db(out[1], others.audio()))
                    kept.append(level_db(out[2], wanted.audio()))
                store("mixtures", range_name, method, {"si_sdr": np.median(sdr), "rest": np.median(rest),
                                                       "kept": np.median(kept), "delay_ms": np.median(delay)})

    if args.only != "mixtures":
        takes = data.guitarset((data.TEST_PLAYER,))[::2]
        loaded = [(take, take.audio()) for take in takes]
        for range_name, (low, high) in RANGES.items():
            for method, detector, harmonics in methods:
                judged = []
                for take, audio in loaded:
                    found = detector.of_recording(take) if detector else None
                    out = process(audio, low, high, found, harmonics)[0]
                    judged.append(measure.evaluate(measure.Take(take.name, audio, take.notes), out, low, high))
                score = measure.score(judged)
                store("recordings", range_name, method,
                      {"hit": 100 * score.hit, "false": 100 * score.false, "clean": 100 * score.clean,
                       "in_db": score.inside_db, "out_db": score.outside_db})


if __name__ == "__main__":
    main()
