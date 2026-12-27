#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""What an idea could give at best, before it is written in C (RESEARCH.md says which ideas and what came out).

    python3 tools/midi-test/study.py ends         # when notes end: how wrong, what it costs Range Out, and rules that hear the damping
    python3 tools/midi-test/study.py ends-played  # the same on real playing
    python3 tools/midi-test/study.py starts       # what a late start costs Range Out, and ways to guess it sooner
    python3 tools/midi-test/study.py guess        # the best of those ways, with lower notes outside the range and on real playing
    python3 tools/midi-test/study.py ring         # a note struck alone against the same note struck while others ring, and
                                                  # the network asked about what the strike added to the spectrum
    python3 tools/midi-test/study.py lowest       # one note at a time: YIN, the filter bank and the network
    python3 tools/midi-test/study.py hide         # how long the sound of the range covers for the MIDI note

Everything is measured on mixtures of notes recorded alone (IDMT-SMT-Guitar, subset 2), for each number of notes at once,
and what can be is measured on real playing too. Needs what evaluate.py needs.
"""
import argparse
import json
from multiprocessing import Pool

import numpy as np
from scipy import signal as sp

import data
import evaluate
import separation as sep
from data import RATE
from latency import start_in_sound
from separation import octaver

SIZES = (1, 2, 3, 4, 6)
RANGE = (40, 52)
RANGE_DB = 50.0                             # of a frame of the spectrum: features.c
SLOW = 9600                                 # the rate at which pitches and levels are looked at here
median = lambda values: float(np.median(values)) if len(values) else float("nan")
_state = {}


def state():
    """The notes and the detector, once in each process."""
    if "notes" not in _state:
        settings = json.loads((evaluate.RESULTS / "settings.json").read_text())
        notes = {}
        for pitch, sounds in sep.single_notes().items():
            for sound in sounds:
                first = int(max(start_in_sound(sound, 0.005) - 0.004, 0) * RATE)
                notes.setdefault(pitch, []).append(sound[first:] * np.minimum(np.arange(len(sound) - first) / 48, 1))
        _state.update(notes=notes, detector=sep.Detector("net-d2", settings))
    return _state["notes"], _state["detector"]


def heard(audio):
    """(the notes for MIDI, the likely ones) of the detector of the plugin."""
    return state()[1].of_mixture(sep.Mix("x", audio.astype(np.float32), []))


def piece(random, pitch):
    """A note that sounds from its first sample (the annotation is some 40 ms before the sound), at a random level."""
    options = state()[0][pitch]
    return options[random.integers(len(options))] * 10 ** (random.uniform(-4, 4) / 20)


def put(audio, start, sound):
    """Adds the sound to the audio from sample `start`, as far as it fits."""
    size = min(len(sound), len(audio) - start)
    audio[start: start + size] += sound[:size]


def slow(audio):
    return sp.resample_poly(audio, 1, RATE // SLOW)


# ---------------------------------------------------------------------------------------------------------------------
# When notes end

def damped_mixture(random, size):
    """`size` notes, about half of them in RANGE, half of them damped by hand (−40 dB in 60 ms): (audio of the notes of the
    range, audio of the others, [(start, end, pitch, damped)])."""
    all_notes = sorted(state()[0])
    inside = [p for p in all_notes if RANGE[0] <= p <= RANGE[1]]
    outside = [p for p in all_notes if RANGE[1] < p <= RANGE[1] + 24]
    n = (size + 1) // 2
    pitches = [*random.choice(inside, n, replace=False), *random.choice(outside, size - n, replace=False)]
    wanted, others, notes = np.zeros(int(1.6 * RATE)), np.zeros(int(1.6 * RATE)), []
    for pitch in map(int, pitches):
        sound = piece(random, pitch).astype(float)
        start = int(random.uniform(0.1, 0.5) * RATE)
        end, damped = len(sound) / RATE - 0.05, bool(random.integers(2))
        if damped:
            end = random.uniform(0.25, 0.45)
            after = np.maximum(np.arange(len(sound)) / RATE - end, 0)
            sound = sound * 10 ** (-40 / 20 * after / 0.06)
        put(wanted if RANGE[0] <= pitch <= RANGE[1] else others, start, sound)
        notes.append((start / RATE + 0.005, min(start / RATE + end, 1.55), float(pitch), damped))
    return wanted, others, sorted(notes)


def level_of(audio, pitch, beside=()):
    """The level (dB) of the first harmonics of a note every 10 ms, without those that other notes share."""
    total, best = 0, np.inf
    partial = lambda p, h: p + 12 * np.log2(h)
    free = [h for h in range(1, 5) if not any(abs(partial(pitch, h) - partial(q, g)) < 0.7 for q in beside for g in range(1, 9))]
    for h in free or (1, 2, 3, 4):
        hz = 440 * 2 ** ((pitch - 69) / 12) * h
        pole = np.exp(-2 * np.pi * max(11, hz / 18) / 2 / SLOW + 2j * np.pi * hz / SLOW)
        gain = 1 - abs(pole)
        total = total + abs(sp.lfilter([gain], [1, -pole], sp.lfilter([gain], [1, -pole], audio.astype(complex)))) ** 2
    return 10 * np.log10(total[:: SLOW // 100] + 1e-10)


def with_damping(audio, notes, drop, hold):
    """The notes, each ended when its level falls `drop` dB in 40 ms, and not before it is `hold` dB under its peak (None: as the
    detector says)."""
    audio, out = slow(audio), []
    for number, (start, end, pitch) in enumerate(notes):
        beside = {q for a, b, q in notes if q != pitch and a < end and b > start}
        level = level_of(audio, pitch, beside)
        following = min([a for a, _, q in notes[number + 1:] if q == pitch], default=len(level) / 100)
        first = int(start * 100) + 6
        peak, new_end = -np.inf, None
        for t in range(int(start * 100), len(level)):
            peak = max(peak, level[t])
            if t / 100 >= following:
                new_end = following
            elif drop and t >= first and level[t] < level[t - 4] - drop:
                new_end = t / 100 + 0.01
            elif t / 100 >= end and (hold is None or level[t] < peak - hold):
                new_end = max(end, t / 100)
            if new_end is not None:
                break
        out.append((start, max(new_end or len(level) / 100, start + 0.02), pitch))
    return out


def corrected(notes, truth, late=False, early=False, starts=False):
    """The notes with the ends that come late, or early, put where they were (and the starts)."""
    out = []
    for start, end, pitch in notes:
        of = [n for n in truth if round(n[2]) == round(pitch) and start < n[1] + 0.05 and end > n[0] - 0.05]
        if of:
            end = min(end, of[0][1]) if late else end
            end = max(end, of[0][1]) if early else end
            start = of[0][0] if starts else start
        out.append((start, max(end, start + 0.01), pitch))
    return sorted(out)


RULES = [(d, h) for d in (None, 6, 9, 12, 15) for h in (None, 15, 20, 25, 30)]


def separated(both, wanted, midi, likely):
    out = sep.process(both.astype(np.float32), *RANGE, midi, 1.0, likely, True)[1]
    estimate, reference, _ = sep.aligned(out, wanted.astype(np.float32))
    return sep.si_sdr(estimate, reference)


def ends_job(job):
    size, seed, rules = job
    random = np.random.default_rng(1000 * size + seed)
    wanted, others, truth = damped_mixture(random, size)
    both, plain = wanted + others, [n[:3] for n in truth]
    midi, likely = heard(both)
    out = {"size": size, "ends": [], "sdr": {}, "frame": {}}
    for start, end, pitch, damped in truth:
        for name, found in (("midi", midi), ("likely", likely)):
            of = [n for n in found if round(n[2]) == pitch and n[0] < end + 0.05 and n[1] > start]
            if of:
                out["ends"].append((name, damped, max(n[1] for n in of) - end))
    both_lists = lambda change: (change(midi), change(likely))
    cases = {"detector": (midi, likely)}
    if not rules:
        for name, options in (("late ends right", dict(late=True)), ("early ends right", dict(early=True)),
                              ("all ends right", dict(late=True, early=True)),
                              ("ends and starts right", dict(late=True, early=True, starts=True))):
            cases[name] = both_lists(lambda notes: corrected(notes, plain, **options))
        cases["perfect notes"] = (plain, plain)
    for rule in rules:
        cases[rule] = both_lists(lambda notes: with_damping(both, notes, *rule))
    reference = evaluate.raster(plain, 160)
    for name, (a, b) in cases.items():
        out["sdr"][name] = separated(both, wanted, a, b)
        grid = evaluate.raster(a, 160)
        out["frame"][name] = 2 * (grid & reference).sum() / max(1, grid.sum() + reference.sum())
        if name in rules:
            for start, end, pitch, damped in truth:
                of = [n for n in a if round(n[2]) == pitch and n[0] < end + 0.05 and n[1] > start]
                if of:
                    out["ends"].append((name, damped, max(n[1] for n in of) - end))
    return out


def show_ends(results, name):
    for damped in (True, False):
        errors = [1000 * e for r in results for n, d, e in r["ends"] if n == name and d == damped]
        print(f"   {str(name):14s} {'damped' if damped else 'ringing'}: end {median(errors):+5.0f} ms (one in ten before "
              f"{np.percentile(errors, 10):+5.0f}, after {np.percentile(errors, 90):+5.0f}); over 60 ms early "
              f"{100 * np.mean(np.array(errors) < -60):3.0f} %, late {100 * np.mean(np.array(errors) > 60):3.0f} %")


PLAYED = ((None, None), (6, None), (12, None), (6, 20), (None, 20))


def ends_real(split):
    settings = json.loads((evaluate.RESULTS / "settings.json").read_text())["net-d2"]
    errors, frame = [], {}
    for take in evaluate.takes_of(split)[::4 if split in ("idmt", "electric") else 6]:
        audio = take.audio()
        found = evaluate.decode(settings, *evaluate.load("net-d2", take))
        pairs = evaluate.match(take.notes, found, 0.15)
        errors += [1000 * (found[f][1] - take.notes[r][1]) for r, f in pairs]
        for rule in PLAYED:
            notes = with_damping(audio, found, *rule) if rule != (None, None) else found
            frames = int(take.notes[-1][1] * 100) + 50
            a, b = evaluate.raster(take.notes, frames), evaluate.raster(notes, frames)
            count = frame.setdefault(rule, [0, 0, 0])
            for i, v in enumerate(((a & b).sum(), a.sum(), b.sum())):
                count[i] += int(v)
    return split, errors, {k: 2 * v[0] / (v[1] + v[2]) for k, v in frame.items()}


def ends(pool):
    chosen = pool.map(ends_job, [(size, seed, RULES) for size in SIZES for seed in range(16)], 2)
    score = {rule: np.mean([r["sdr"][rule] - r["sdr"]["detector"] for r in chosen]) for rule in RULES}
    frame = {rule: np.mean([r["frame"][rule] for r in chosen]) for rule in RULES}
    print("rules (drop dB in 40 ms, hold until dB under the peak): change of SI-SDR, frame F1 of the MIDI list; 80 mixtures")
    for rule in sorted(RULES, key=score.get, reverse=True)[:8] + [(None, None)]:
        print(f"   {rule}: {score[rule]:+.2f} dB, {frame[rule]:.3f}")
    best = max(RULES, key=score.get)
    damp = max((r for r in RULES if r[0] and r[1] is None), key=score.get)
    print("chosen:", best, "and damping alone:", damp)
    results = pool.map(ends_job, [(size, 500 + seed, ()) for size in SIZES for seed in range(40)], 2)
    ruled = pool.map(ends_job, [(size, 500 + seed, (damp, best)) for size in SIZES for seed in range(40)], 2)
    for name in ("midi", "likely"):
        show_ends(results, name)
    for rule in (damp, best):
        show_ends(ruled, rule)
    names = [n for n in results[0]["sdr"]]
    print("SI-SDR of Range Out, Heavy, median of 40 new mixtures" + "".join(f"{s:>7d}" for s in SIZES) + " notes")
    for source, listed in ((results, names), (ruled, (damp, best))):
        for name in listed:
            print(f"   {str(name):50s}" + "".join(f"{median([r['sdr'][name] for r in source if r['size'] == s]):7.1f}" for s in SIZES))
    for name in (damp, best):
        change = [r["sdr"][name] - r["sdr"]["detector"] for r in ruled]
        print(f"   {name} against the detector: better in {np.mean(np.array(change) > .05):.0%}, worse in {np.mean(np.array(change) < -.05):.0%}")


def ends_played(pool):
    print("real playing: end found − annotated (ms), and frame F1 with each rule")
    for split, errors, frame in pool.imap(ends_real, ("guitarset", "idmt", "electric", "bass")):
        print(f"   {split:10s} median {median(errors):+5.0f}, one in ten before {np.percentile(errors, 10):+5.0f}, after "
              f"{np.percentile(errors, 90):+5.0f} | " + ", ".join(f"{k} {v:.3f}" for k, v in frame.items()))


# ---------------------------------------------------------------------------------------------------------------------
# When notes start

def guessed(audio, rise, level, length=0.08, bounds=RANGE):
    """Notes guessed from the spectrum alone, before the network knows: the fundamental rose `rise` dB within 50 ms, is louder than
    its neighbours and less than `level` dB under the loudest band. Each is believed for `length` seconds."""
    spectrum, times, rises = data.features(audio, with_rise=True)
    first = 3 * (data.LOW_NOTE - 16)
    view = np.pad(spectrum[:, 1], ((0, 0), (1, 1)))
    strength = np.maximum(np.maximum(view[:, first: first + 3 * data.NOTES: 3], view[:, first + 1: first + 1 + 3 * data.NOTES: 3]),
                          view[:, first + 2: first + 2 + 3 * data.NOTES: 3])
    beside = np.pad(strength, ((0, 0), (1, 1)))
    top = (strength >= beside[:, :-2]) & (strength > beside[:, 2:]) & (strength > 1 - level / RANGE_DB) & (rises >= rise)
    out = []
    for note in range(bounds[0] - data.LOW_NOTE, bounds[1] - data.LOW_NOTE + 1):
        out += [(times[t], times[t] + length, float(note + data.LOW_NOTE)) for t in np.nonzero(top[:, note])[0]]
    return out


DELAYS = (0, 10, 20, 30, 40, 50, 70)
GUESSES = ((6, 20), (6, 35), (10, 20), (10, 35), (15, 30))


def starts_job(job):
    size, seed = job
    random = np.random.default_rng(1000 * size + 500 + seed)
    wanted, others, truth = damped_mixture(random, size)
    both, plain = (wanted + others).astype(np.float32), [n[:3] for n in truth]
    midi, likely = heard(both)
    if "soon" not in _state:
        settings = json.loads((evaluate.RESULTS / "settings.json").read_text())
        _state["soon"] = sep.Detector("net-d0", settings)
    soon = _state["soon"].of_mixture(sep.Mix("x", both, []))
    late = [1000 * (min(times) - start) for start, _, pitch in plain
            if (times := [n[0] for n in likely if n[2] == pitch and start - 0.02 < n[0] < start + 0.3])]
    out = {"network": separated(both, wanted, midi, likely)}
    for delay in DELAYS:
        notes = [(start + delay / 1000, max(end, start + delay / 1000 + 0.01), pitch) for start, end, pitch in plain]
        out[f"right notes, {delay} ms late"] = separated(both, wanted, notes, notes)
    out["network asked at once"] = separated(both, wanted, *soon)
    for guess in GUESSES:
        fast = guessed(both, *guess)
        # a guess is taken as sure, or the rule that distrusts a likely note at a harmonic would drop it
        out[f"network + guess {guess}"] = separated(both, wanted, sorted(midi + fast), sorted(likely + fast))
    return size, out, late


def starts(pool):
    results = pool.map(starts_job, [(size, seed) for size in SIZES for seed in range(30)], 2)
    print("a likely note is known", f"{median([l for r in results for l in r[2]]):.0f} ms after it starts (median)")
    print("SI-SDR of Range Out, Heavy, median of 30 mixtures" + " " * 3 + "".join(f"{s:>7d}" for s in SIZES) + " notes | better / worse")
    for name in results[0][1]:
        change = np.array([r[1][name] - r[1]["network"] for r in results])
        print(f"   {name:46s}" + "".join(f"{median([r[1][name] for r in results if r[0] == s]):7.1f}" for s in SIZES)
              + f" | {np.mean(change > .05):4.0%} {np.mean(change < -.05):4.0%}")


GUESS = (6, 20)
WINDOW = np.hanning(int(0.12 * RATE))


def guess_job(job):
    name, number = job
    if "raw" not in _state:
        _state["raw"] = sep.single_notes()
    low, high = sep.RANGES[name]
    wanted, others = list(sep.mixtures(low, high, _state["raw"], number + 1))[number]
    signals = [x.audio() for x in (wanted, others)]
    signals.insert(0, signals[0] + signals[1])
    out = {}
    for case in ("network", "with the guess"):
        parts = []
        for audio in signals:
            midi, likely = heard(audio)
            if case != "network":
                fast = guessed(audio, *GUESS, bounds=(low, high))
                midi, likely = sorted(midi + fast), sorted(likely + fast)
            parts.append(sep.process(audio, low, high, midi, 1.0, likely, True)[1])
        estimate, reference, _ = sep.aligned(parts[0], signals[1])
        out[case] = (sep.si_sdr(estimate, reference), sep.level_db(parts[2], signals[2]), sep.level_db(parts[1], signals[1]))
    return name, out


def partial_power(audio, start, hz):
    piece_of = audio[start: start + len(WINDOW)]
    return abs(np.dot(piece_of * WINDOW, np.exp(-2j * np.pi * hz * np.arange(len(WINDOW)) / RATE))) ** 2


def guess_played(job):
    """The first 120 ms of each note of real playing: its partials in Range Out against the input, those no other note has near."""
    name, number = job
    low, high = sep.RANGES[name]
    take = evaluate.takes_of("guitarset")[number]
    audio = take.audio()[: 20 * RATE]
    midi, likely = heard(audio)
    fast = guessed(audio, *GUESS, bounds=(low, high))
    hz = lambda p: 440 * 2 ** ((p - 69) / 12)
    out = {}
    for case, notes in (("network", (midi, likely)), ("with the guess", (sorted(midi + fast), sorted(likely + fast)))):
        range_out = sep.process(audio, low, high, notes[0], 1.0, notes[1], True)[1]
        for start, end, pitch in take.notes:
            a = int(start * RATE)
            if a + 2 * len(WINDOW) > len(audio) or end - start < 0.1:
                continue
            near = [q for s, e, q in take.notes if abs(q - pitch) > 0.5 and s < start + 0.12 and e > start - 0.05]
            inside = low - 0.3 <= pitch <= high + 0.3
            for h in (1, 2, 3, 4):
                f = h * hz(pitch)
                if any(abs(12 * np.log2(k * hz(q) / f)) < 1.5 for q in near for k in range(1, 9)):
                    continue
                before = partial_power(audio, a, f)
                if 10 * np.log10(before / (WINDOW.sum() ** 2 / 4) + 1e-20) < -60:
                    continue
                kind = "others" if not inside else "fundamental" if h == 1 else "harmonics 2-4"
                level = 10 * np.log10((partial_power(range_out, a + int(0.006 * RATE), f) + 1e-12) / before)
                out.setdefault((case, kind), []).append(level)
    return name, out


def guess(pool):
    results = pool.map(guess_job, [(name, n) for name in sep.RANGES for n in range(40)], 4)
    print("mixtures of separation.py (40 a range): SI-SDR | notes outside the range alone | notes of the range alone (dB, median)")
    for name in sep.RANGES:
        rows = [o for n, o in results if n == name]
        for case in rows[0]:
            print(f"   {name} {case:16s} " + " | ".join(f"{median([r[case][i] for r in rows]):6.1f}" for i in range(3))
                  + f"   worst tenth of the outside {np.percentile([r[case][1] for r in rows], 90):.1f}")
    played = pool.map(guess_played, [(name, n) for name in sep.RANGES for n in range(0, 60, 5)], 1)
    print("real playing (GuitarSet 05), the first 120 ms of each note: median dB against the input | above −12 dB")
    for name in sep.RANGES:
        for case in ("network", "with the guess"):
            line = []
            for kind in ("fundamental", "harmonics 2-4", "others"):
                v = np.array([x for n, o in played if n == name for x in o.get((case, kind), [])])
                line.append(f"{kind} ({len(v)}) {np.median(v):6.1f} {np.mean(v > -12):4.0%}")
            print(f"   {name} {case:16s} " + " | ".join(line))


# ---------------------------------------------------------------------------------------------------------------------
# A note struck while others ring

def added(audio, strike, keep):
    """What the detector would hear if, from the strike on, `keep` times the spectrum of just before it were taken out of the
    spectrum, and nothing had sounded before. The strike is given: a real system would have to find it."""
    lib = data.features_library()
    lib.mo_features_reference.restype, lib.mo_features_reference.argtypes = data.ctypes.c_float, [data.ctypes.c_void_p]
    handle, frames, times, position = lib.mo_features_new(RATE), [], [], 0
    frame, ready = np.zeros(data.PLANES * data.BINS, np.float32), data.ctypes.c_int()
    while position < len(audio):
        position += lib.mo_features_process(handle, audio[position:].ctypes.data, len(audio) - position, frame.ctypes.data,
                                            data.ctypes.byref(ready))
        if ready.value:
            reference = lib.mo_features_reference(handle)
            shown = frame.reshape(data.PLANES, data.BINS)
            frames.append(np.where(shown > 0, 10 ** ((RANGE_DB * (shown - 1) + reference) / 10), 0))
            times.append(position / RATE)
    lib.mo_features_free(handle)
    power, times = np.array(frames), np.array(times)
    last = np.nonzero(times <= strike)[0][-1]
    before = power[max(last - 2, 0): last + 1].max(axis=0)
    power = np.maximum(power - keep * before, 0)
    power[: last + 1] = 0
    loudest = np.maximum.accumulate(power[:, 0].max(axis=1)) + 1e-9
    spectrum = np.clip((10 * np.log10(power + 1e-12) - 10 * np.log10(loudest)[:, None, None]) / RANGE_DB + 1, 0, 1)
    import torch
    if "model" not in _state:
        from model import NoteModel
        saved = torch.load(data.DATA / "model-d2.pt", map_location="cpu", weights_only=True)
        _state["model"] = NoteModel()
        _state["model"].load_state_dict(saved["model"])
        _state["model"].eval()
    with torch.no_grad():
        out = torch.sigmoid(_state["model"](torch.from_numpy(spectrum.astype(np.float32)).permute(1, 0, 2)[None]))[0].numpy()
    return evaluate.decode(state()[1].settings, out[0], out[1], times + sep.systems.NET_PROCESSING)


def ring_job(job):
    size, seed = job
    random = np.random.default_rng(77000 + 1000 * size + seed)
    # those that ring first, then the one that is struck
    pitches = [int(p) for p in random.choice(sorted(state()[0]), size, replace=False)]
    audio, strike = np.zeros(int(1.4 * RATE)), 0.6
    for number, pitch in enumerate(pitches):
        sound = piece(random, pitch)
        start = int((strike if number == size - 1 else strike - random.uniform(0.15, 0.3)) * RATE)
        if number == size - 1:
            alone = np.zeros_like(audio)
            put(alone, start, sound)
        put(audio, start, sound)
    out = []
    first = heard(audio.astype(np.float32))[0]
    for found in (first, heard(alone)[0], added(audio.astype(np.float32), strike, 1.0), added(audio.astype(np.float32), strike, 2.0)):
        times = [n[0] - strike - 0.004 for n in found if n[2] == pitches[-1] and strike - 0.02 < n[0] < strike + 0.3]
        wrong = [n for n in found if n[2] not in pitches and strike < n[0] < strike + 0.3]
        out.append((times[0] * 1000 if times else None, len(wrong)))
    return size, *out


def ring(pool):
    results = pool.map(ring_job, [(size, seed) for size in SIZES[1:] for seed in range(100)], 4)
    print("notes at once | heard in 100 ms: with the others, alone, what was added, twice taken out | median ms | 90 % of the heard within | wrong notes per strike")
    for size in SIZES[1:]:
        rows = [r for r in results if r[0] == size]
        line = [f"{size}"]
        both = [[r[i][0] for r in rows] for i in (1, 2, 3, 4)]
        line.append(", ".join(f"{100 * np.mean([t is not None and t <= 100 for t in ts]):.0f} %" for ts in both))
        line.append(", ".join(f"{median([t for t in ts if t is not None]):.0f}" for ts in both))
        line.append(", ".join(f"{np.percentile([t for t in ts if t is not None], 90):.0f}" for ts in both))
        line.append(", ".join(f"{np.mean([r[i][1] for r in rows]):.2f}" for i in (1, 2, 3, 4)))
        print("   " + " | ".join(line))


# ---------------------------------------------------------------------------------------------------------------------
# One note at a time

def yin(audio, window, threshold, lowest=29.0, highest=700.0, hop=48):
    """The pitch every 5 ms (0: none), from the past only: de Cheveigne and Kawahara, "YIN, a fundamental frequency estimator for
    speech and music", 2002 (steps 1 to 5)."""
    x = slow(audio)
    size, longest = int(window * SLOW), int(SLOW / lowest) + 2
    padded = np.concatenate([np.zeros(size + longest), x])
    ends = np.arange(hop, len(x) + 1, hop) + size + longest
    d = np.zeros((longest, len(ends)))
    for lag in range(1, longest):
        total = np.concatenate([[0], np.cumsum((padded[lag:] - padded[:-lag]) ** 2)])
        d[lag] = total[ends - lag] - total[ends - lag - size]
    normal = np.ones_like(d)
    normal[1:] = d[1:] * np.arange(1, longest)[:, None] / np.maximum(np.cumsum(d[1:], axis=0), 1e-9)
    power = np.concatenate([[0], np.cumsum(padded ** 2)])
    level = (power[ends] - power[ends - size]) / size
    out = np.zeros(len(ends))
    for t in np.nonzero(level > 1e-6)[0]:
        c = normal[:, t]
        lag = int(SLOW / highest)
        while lag < longest - 1 and c[lag] >= threshold:
            lag += 1
        while lag < longest - 1 and c[lag + 1] < c[lag]:
            lag += 1
        if lag >= longest - 1:
            continue
        bend = c[lag - 1] - 2 * c[lag] + c[lag + 1]
        out[t] = SLOW / (lag + (0.5 * (c[lag - 1] - c[lag + 1]) / bend if bend > 0 else 0))
    return np.where(out > 0, np.round(69 + 12 * np.log2(np.maximum(out, 1) / 440)), 0).astype(int)


def follower(audio):
    """The lowest note as the filter bank of Range Octaver follows it, every 5 ms."""
    said = []
    octaver.Dsp(RATE).process(audio, 23, 88, True, block=240, notes=said)
    return np.array([n for _, n in said])


def lowest_of(notes, count):
    out = np.zeros(count, int)
    for t in range(count):
        now = [p for a, b, p in notes if a <= (t + 1) * 0.005 < b]
        out[t] = min(now, default=0)
    return out


def steady(track, times=3):
    """The track with only what was said `times` times in a row; what comes between keeps the last."""
    out, last = np.zeros_like(track), 0
    for t in range(len(track)):
        if t >= times - 1 and (track[t - times + 1: t + 1] == track[t]).all():
            last = track[t]
        out[t] = last
    return out


YIN = {f"YIN {int(1000 * w)} ms, {c}": (w, c) for w, c in ((0.015, 0.2), (0.025, 0.1), (0.025, 0.2))}
REGISTERS = {"B0-D#1 (guitar, 17 semitones lower)": (40, 44, 17), "E1-B1 (guitar, an octave lower)": (40, 47, 12),
             "E2-B2": (40, 47, 0), "C3-B3": (48, 59, 0)}


def trackers(audio, down):
    audio = audio.astype(np.float32)
    tracks = {name: steady(yin(audio, *options)) for name, options in YIN.items()}
    tracks["filter bank"] = steady(follower(audio))
    count = len(tracks["filter bank"])
    tracks["network"] = lowest_of(heard(audio)[0], count)
    return tracks


def lowest_job(job):
    register, size, seed = job
    low, high, down = REGISTERS[register]
    random = np.random.default_rng(99000 + 1000 * size + seed + 7 * low + down)
    first = int(random.integers(low, high + 1))
    others = [p for p in state()[0] if first + 3 <= p <= first + 28]
    pitches = [first, *sorted(int(p) for p in random.choice(others, size - 1, replace=False))]
    audio, start = np.zeros(int(1.5 * RATE)), 0.2
    for number, pitch in enumerate(pitches):                 # a strum: 8 ms from a string to the next
        sound = piece(random, pitch)
        if down:                                             # slower: as many semitones lower
            sound = np.interp(np.arange(0, len(sound) - 1, 2 ** (-down / 12)), np.arange(len(sound)), sound)
        put(audio, int((start + 0.008 * number) * RATE), sound)
    out = {}
    for name, track in trackers(audio, down).items():
        after = track[int(start * 200) + 1:]
        right = np.nonzero(after[:60] == first - down)[0]
        begun = np.nonzero(after[:60])[0]
        wrong_first = len(begun) > 0 and after[begun[0]] != first - down
        out[name] = (right[0] * 5.0 if len(right) else None, wrong_first, float(np.mean(after[30:90] == first - down)))
    return register, size, out


def bass_job(number):
    take = data.bass()[number]
    audio = take.audio()
    tracks, out = trackers(audio, 0), {}
    for name, track in tracks.items():
        right = total = 0
        for start, end, pitch in take.notes:                 # the middle of each note: the annotation is early
            piece_of = track[int((start + 0.15) * 200): int((end - 0.02) * 200)]
            right += int((piece_of == round(pitch)).sum())
            total += len(piece_of)
        out[name] = (right, total)
    return out


def lowest(pool):
    jobs = [(register, 1, seed) for register in REGISTERS for seed in range(40)]
    jobs += [("E2-B2", size, seed) for size in SIZES[1:] for seed in range(40)]
    results = pool.map(lowest_job, jobs, 4)
    print("the lowest note: right within 300 ms | median ms | 90 % within | a wrong one first | right from 150 to 450 ms")
    for register, size in dict.fromkeys((r, s) for r, s, _ in results):
        print(f"  {register}, {size} at once")
        rows = [out for r, s, out in results if (r, s) == (register, size)]
        for name in rows[0]:
            times = [row[name][0] for row in rows if row[name][0] is not None]
            print(f"     {name:20s} {100 * len(times) / len(rows):4.0f} % | {median(times):4.0f} | "
                  f"{np.percentile(times, 90) if times else np.nan:4.0f} | {100 * np.mean([row[name][1] for row in rows]):3.0f} % | "
                  f"{100 * np.mean([row[name][2] for row in rows]):3.0f} %")
    rows = pool.map(bass_job, range(len(data.bass())), 1)
    print("  real bass lines (17), the middle of each note: share of the time on the right note")
    for name in rows[0]:
        print(f"     {name:20s} {100 * sum(r[name][0] for r in rows) / sum(r[name][1] for r in rows):3.0f} %")


# ---------------------------------------------------------------------------------------------------------------------
# The sound of the range covers for the MIDI note

def hide_job(job):
    register, seed = job
    low, high, _ = REGISTERS[register]
    random = np.random.default_rng(55000 + seed + low)
    pitch = int(random.integers(low, high + 1))
    audio = np.zeros(RATE, np.float32)
    put(audio, int(0.2 * RATE), piece(random, pitch))
    midi, likely = heard(audio)
    level = lambda x: np.sqrt(sp.lfilter(np.ones(240) / 240, [1], x.astype(float) ** 2))[int(0.2 * RATE): int(0.35 * RATE)]
    reach = lambda x, top: [int(np.argmax(level(x) >= share * top)) / RATE * 1000 for share in (0.25, 0.5)]
    top = level(audio)[: int(0.06 * RATE)].max()
    times = [reach(audio, top)]
    for heavy in (False, True):
        times.append(reach(sep.process(audio, low, high, midi, 1.0, likely, heavy)[1], top))
    note = [n[0] - 0.204 for n in midi if n[2] == pitch and 0.19 < n[0] < 0.5]
    return register, times, note[0] * 1000 if note else None


def hide(pool):
    results = pool.map(hide_job, [(r, seed) for r in list(REGISTERS)[2:] for seed in range(60)], 4)
    print("a note alone, ms after it starts: at a quarter and at half of the level of the input: the input | Range Out Normal | Heavy | MIDI (90 % within)")
    for register in list(REGISTERS)[2:]:
        rows = [r for r in results if r[0] == register]
        notes = [r[2] for r in rows if r[2] is not None]
        print(f"   {register}: " + " | ".join(", ".join(f"{median([r[1][i][s] for r in rows]):.0f}" for s in (0, 1)) for i in range(3))
              + f" | {median(notes):.0f} ({np.percentile(notes, 90):.0f})")
    for name, (low, high) in {**sep.RANGES, "every note": (28, 88)}.items():
        while_others = total = 0
        for take in evaluate.takes_of("guitarset"):
            inside = [n for n in take.notes if low <= round(n[2]) <= high]
            total += len(inside)
            while_others += sum(any(a < s - 0.03 and b > s + 0.03 and p != q for a, b, q in inside) for s, _, p in inside)
        print(f"   real playing, {name}: {100 * while_others / total:.0f} % of the notes start while another of the range sounds")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("ends", "ends-played", "starts", "guess", "ring", "lowest", "hide"))
    parser.add_argument("--processes", type=int, default=3)
    args = parser.parse_args()
    with Pool(args.processes) as pool:
        {"ends": ends, "ends-played": ends_played, "starts": starts, "guess": guess, "ring": ring, "lowest": lowest, "hide": hide}[args.what](pool)


if __name__ == "__main__":
    main()
