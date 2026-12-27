#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""A quicker octave down for one note at a time: the frequency divider on the input itself, and the detector for one note to
close a gate when the note is not of the range (fast_octave.c, a prototype outside the plugins).

    python3 tools/midi-test/fast_octave.py                  # the measurements
    python3 tools/midi-test/fast_octave.py --tune           # the settings, on lines put together from single notes only
    python3 tools/midi-test/fast_octave.py --tune-combined  # what each setting of the change to the plugin's octave does
    python3 tools/midi-test/fast_octave.py --listen FOLDER  # and what to listen to

lines         Notes recorded one at a time (IDMT-SMT-Guitar, subset 2) one after another, each damped when the next is picked:
              the instant of each pick is known. "bass": the same recordings at half the speed. The delay of a note of the range
              is the time until the octave has half of its level; a note outside is "heard" while the output is
              over -12 dB of that note (the end of the note before, still coming out, counts too).
real playing  The bass lines of IDMT-SMT-Bass and the solos of GuitarSet, player 05; notes that sound alone. "octave": notes of the range with
              half their frequency in the output (over -12 dB); "clean": the energy of the output at multiples of it;
              "wrong turns": of the divider, more than 8 % away from the period of the note; "leak": the level of the output, during
              notes outside the range, against these notes.
"divider, then the plugin": the divider plays the start of a note, until the octave of the plugin has arrived.
The result is in RESEARCH.md, 4.11.
"""
import argparse
import ctypes
import itertools
import subprocess
import sys
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy import fft as sp_fft
from scipy import signal as sp
from scipy.io import wavfile

import data
import separation as sep
from data import DATA, HERE, RATE, SOURCES
from host import Plugin
from latency import start_in_sound

sys.path.insert(0, str(data.ROOT / "tools" / "octaver-test"))
warnings.filterwarnings("ignore", category=wavfile.WavFileWarning)
hz = lambda note: 440.0 * 2.0 ** ((note - 69) / 12)
NONE, FIRST, LAST, SURE = range(4)


class Fast(ctypes.Structure):
    _fields_ = [("low", ctypes.c_float), ("high", ctypes.c_float), ("order", ctypes.c_int), ("above", ctypes.c_float),
                ("follow", ctypes.c_float), ("hysteresis", ctypes.c_float), ("refractory", ctypes.c_float), ("gate", ctypes.c_int),
                ("open_ms", ctypes.c_float), ("close_ms", ctypes.c_float), ("pick_db", ctypes.c_float), ("band", ctypes.c_int), ("hold_ms", ctypes.c_float), ("late", ctypes.c_int),
                ("arrived", ctypes.c_float), ("level_ms", ctypes.c_float), ("soonest_ms", ctypes.c_float), ("latest_ms", ctypes.c_float),
                ("change_ms", ctypes.c_float)]


# What --tune chose
CHOSEN = dict(order=4, above=-2.0, follow=0.0, hysteresis=0.5, refractory=0.8, gate=FIRST, open_ms=1.0, close_ms=5.0, pick_db=9.0, band=0, hold_ms=15.0, late=128)
# The other way to open the gate: of 6, 9 and 12 dB and 25, 35 and 45 ms, the best on the same lines
RISE = dict(band=1, pick_db=9.0, hold_ms=25.0)
# The divider for the start of a note only, then the octave of the plugin (on the lines of --tune-combined)
COMBINED = dict(arrived=0.5, level_ms=10.0, soonest_ms=10.0, latest_ms=80.0, change_ms=10.0)
_library = None


def library():
    global _library
    if _library is None:
        target = DATA / "build" / f"fast-{np.random.default_rng().integers(1 << 30)}.so"
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cc", "-O3", "-ffast-math", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", f"-I{SOURCES}",
                        str(HERE / "fast_octave.c"), str(SOURCES / "single.c"), "-o", str(target), "-lm"], check=True)
        _library = ctypes.CDLL(str(target))
        target.unlink()
        _library.fast_octave.restype = None
        _library.fast_octave.argtypes = [ctypes.c_double] + [ctypes.c_void_p] * 5 + [ctypes.c_int]
    return _library


def fast(audio, low, high, **changes):
    """(the octave down, the samples at which the divider turned)."""
    audio = np.ascontiguousarray(audio, np.float32)
    out, flips = np.zeros_like(audio), np.zeros_like(audio)
    settings = Fast(low=low, high=high, **{**CHOSEN, **changes})
    library().fast_octave(RATE, ctypes.byref(settings), audio.ctypes.data, None, out.ctypes.data, flips.ctypes.data, len(audio))
    return out, np.nonzero(flips)[0]


def plugin(audio, low, high, mode=1, **more):
    return Plugin(worker=1, range_low=low, range_high=high, mode=mode, split=1, direct_level=-60, **more).run(audio)[1], None


def built(mode):
    return lambda audio, low, high: plugin(audio, low, high, mode)


_heard = {}


def combined(**changes):
    """The run returns the lead of the divider (1: it plays alone, 0: the plugin does) instead of its turns."""
    settings = {**CHOSEN, **RISE, **COMBINED, **changes}

    def run(audio, low, high):
        audio = np.ascontiguousarray(audio, np.float32)
        key = hash((audio.tobytes(), low, high))
        if key not in _heard:
            _heard.clear()
            _heard[key] = np.ascontiguousarray(plugin(audio, low, high)[0], np.float32)
        out, lead = np.zeros_like(audio), np.zeros_like(audio)
        library().fast_octave(RATE, ctypes.byref(Fast(low=low, high=high, **settings)), audio.ctypes.data, _heard[key].ctypes.data,
                              out.ctypes.data, lead.ctypes.data, len(audio))
        return out, lead
    return run


def runner(system):
    """Of a name of SYSTEMS, or of the changes of a setting: (prototype or combined, ((name, value), ...))."""
    return SYSTEMS[system] if isinstance(system, str) else system[0](**dict(system[1]))


def bank(vintage):
    def run(audio, low, high):
        import octaver
        return octaver.octave(audio, low=low, high=high, vintage=vintage), None
    return run


def gxoc2(audio, low, high):
    oc2 = ctypes.CDLL(str(data.ROOT / "tools" / "octaver-test" / "data" / "third" / "oc2.so"))      # third_party/build.sh
    audio = np.ascontiguousarray(audio, np.float32)
    out = np.zeros_like(audio)
    oc2.process(ctypes.c_double(RATE), ctypes.c_void_p(audio.ctypes.data), ctypes.c_void_p(out.ctypes.data), len(audio),
                ctypes.c_float(0), ctypes.c_float(1), ctypes.c_float(0))
    return out, None


def prototype(**changes):
    return lambda audio, low, high: fast(audio, low, high, **changes)


SYSTEMS = {"Range Octaver MIDI, Single": plugin, "Range Octaver MIDI, Quick": built(2), "Range Octaver MIDI, Vintage": built(3),
           "Range Octaver": bank(False), "Range Octaver, Vintage": bank(True),
           "GxOC-2 (no range)": gxoc2, "divider, no gate": prototype(gate=NONE), "divider, open at the pick": prototype(gate=FIRST),
           "divider, open at a rise in the range": prototype(gate=FIRST, **RISE),
          
           "divider, as the note before": prototype(gate=LAST), "divider, when it is sure": prototype(gate=SURE), "divider, then the plugin": combined()}
STARTS = ("Range Octaver MIDI, Single", "Range Octaver MIDI, Quick", "Range Octaver MIDI, Vintage", "divider, open at a rise in the range", "divider, then the plugin")

# ---------------------------------------------------------------------------------------------------------------------
# Lines put together

_notes = {}
LINES = {"guitar, E2 to B2": (1, 40, 47, 40, 59), "guitar, E2 to E3": (1, 40, 52, 40, 64), "guitar, C3 to C4": (1, 48, 60, 40, 72),
         "bass, E1 to B1": (2, 28, 35, 28, 47), "bass, E1 to E2": (2, 28, 40, 28, 52)}


def recorded(slower):
    if slower not in _notes:
        _notes[slower] = {}
        for pitch, sounds in sep.single_notes().items():
            for sound in sounds:
                sound = sound[int(max(start_in_sound(sound, 0.005) - 0.002, 0) * RATE):]
                if slower == 2:
                    sound = sp.resample_poly(sound, 2, 1).astype(np.float32)
                _notes[slower].setdefault(pitch - 12 * (slower - 1), []).append(sound)
    return _notes[slower]


def line(name, number, count=16, rest=0.0):
    """(audio, [(pick, end, note)]), `rest` seconds of silence between the notes."""
    slower, low, high, lowest, highest = LINES[name]
    random = np.random.default_rng([number, slower])
    pool = recorded(slower)
    audio, notes, at = np.zeros(int((10 + rest * count) * RATE), np.float32), [], int(0.2 * RATE)
    for _ in range(count):
        inside = random.integers(2)
        note = int(random.choice([p for p in pool if lowest <= p <= highest and (low <= p <= high) == bool(inside)]))
        sound = pool[note][random.integers(len(pool[note]))] * 10 ** (random.uniform(-4, 4) / 20)
        size = min(int(random.uniform(0.25, 0.5) * RATE), len(sound))
        fade = int(0.008 * RATE)
        sound = sound[:size].copy()
        sound[-fade:] *= np.linspace(1, 0, fade)
        audio[at: at + size] += sound
        notes.append((at, at + size, note))
        at += size - fade // 2 + int(rest * RATE)
    return audio[: at + RATE // 5], notes


def db(x):
    return 20 * np.log10(max(x, 1e-6))


def level(x, ms):
    size = int(ms * RATE / 1000)
    return np.sqrt(np.maximum(sp.fftconvolve(x.astype(float) ** 2, np.ones(size) / size, mode="same"), 0))


def envelope(x):
    whole = sp.hilbert(x, sp_fft.next_fast_len(len(x)))[: len(x)]
    return sp.fftconvolve(np.abs(whole), np.ones(192) / 192, mode="same")


def judge_line(job):
    name, number, systems = job
    _, low, high, *_ = LINES[name]
    rows = {system: dict(alone=[], delay=[], after_in=[], after_out=[], wrong=0, turns=0, early_wrong=0, early_turns=0, dip=[], early_clean=[], led=[]) for system in systems}
    for rest in (0.15, 0.0):
        audio, notes = line(name, number + 1000 * (rest > 0), rest=rest)
        dry, dry_shape = level(audio, 10), envelope(audio)
        for system, row in rows.items():
            run = runner(system)
            out, flips = run(audio, low, high)
            wet, shape = level(out, 10), envelope(out)
            smooth = sp.sosfiltfilt(sp.butter(4, 5000, fs=RATE, output="sos"), out)
            for i, (start, end, note) in enumerate(notes):
                body = slice(start + int(0.1 * RATE), end - int(0.02 * RATE))
                after_out = i and not low <= notes[i - 1][2] <= high
                if low <= note <= high:
                    steady = np.median(shape[body])
                    if flips is not None and flips.dtype == np.float32:       # combined: who plays
                        if rest or after_out:
                            row["led"].append(np.sum(flips[start:end] > 0.5) / RATE * 1000)
                    elif flips is not None:
                        for when, a, b in (("", body.start, body.stop), ("early_", start + int(0.005 * RATE), start + int(0.085 * RATE))):
                            gaps = np.diff(flips[(flips >= a) & (flips < b)]) * hz(note) / RATE
                            row[when + "wrong"] += int(np.sum(np.abs(gaps - 1) > 0.08))
                            row[when + "turns"] += len(gaps)
                    if not rest and not after_out:
                        continue                    # the octave of the note before hides the start
                    # The start: how much of it is the octave, and the lowest the octave falls to once it has come
                    size = int(max(0.1, 5 / hz(note)) * RATE)
                    a = start + int(0.005 * RATE)
                    row["early_clean"].append(max(fitted(smooth[a: a + size: 4], 2 * hz(note), 12)[1], 0))
                    size = int(4 / hz(note) * RATE)
                    t = np.arange(len(out[start:end])) / RATE
                    beat = sp.fftconvolve(out[start:end] * np.exp(-1j * np.pi * hz(note) * t), np.hanning(size) / np.sum(np.hanning(size)), mode="same")
                    first = max(int(0.03 * RATE), size // 2)
                    row["dip"].append(db(np.min(np.abs(beat[first: first + int(0.12 * RATE)])) / max(np.median(np.abs(beat[int(0.15 * RATE): -size // 2])), 1e-9)))
                    delay = np.inf
                    if steady >= 0.25 * np.median(dry_shape[body]):
                        delay = np.argmax(shape[start: end] >= 0.5 * steady) / RATE * 1000
                    row["alone" if rest else "delay"].append(delay)
                elif i and not rest:
                    heard = np.sum(wet[start:end] > 0.25 * np.median(dry[body])) / RATE * 1000
                    row["after_out" if after_out else "after_in"].append(heard)
    return name, rows


# ---------------------------------------------------------------------------------------------------------------------
# Real playing

REAL = {"bass lines, E1 to B1": ("bass", 28, 35), "bass lines, E1 to E2": ("bass", 28, 40),
        "guitar solos, E3 to E4": ("solo", 52, 64), "guitar solos, C3 to B3": ("solo", 48, 59)}
_takes = {}


def takes(kind):
    if kind not in _takes:
        _takes[kind] = data.bass() if kind == "bass" else [t for t in data.guitarset(("05",)) if t.name.endswith("solo")]
    return _takes[kind]


def tuned(x, f):
    """The frequency near f (a semitone and a half around) whose harmonics hold the most of x."""
    t = np.arange(len(x)) / RATE
    x = x * np.hanning(len(x))
    tried = f * 2 ** (np.arange(-60, 61, 6) / 1200)
    score = [sum(abs(np.dot(x, np.exp(-2j * np.pi * k * g * t))) for k in (1, 2, 3)) for g in tried]
    return tried[int(np.argmax(score))]


def fitted(x, f, count):
    """The amplitudes of the first multiples of f in x, and the share of its energy they explain."""
    t = np.arange(len(x)) / RATE
    waves = np.concatenate([[np.cos(2 * np.pi * k * f * t), np.sin(2 * np.pi * k * f * t)] for k in range(1, count + 1)]).T
    window = np.hanning(len(x))[:, None]
    found = np.linalg.lstsq(waves * window, x * window[:, 0], rcond=None)[0]
    left = np.sum((x * window[:, 0] - waves * window @ found) ** 2)
    return np.hypot(found[::2], found[1::2]), 1 - left / max(np.sum((x * window[:, 0]) ** 2), 1e-12)


LATE = {"Range Octaver MIDI, Single": 15, "Range Octaver MIDI, Quick": 15, "Range Octaver MIDI, Vintage": 5, "Range Octaver": 15, "Range Octaver, Vintage": 14, "divider, then the plugin": 15}


def judge_real(job):
    name, number, systems = job
    kind, low, high = REAL[name]
    take = takes(kind)[number]
    audio = take.audio()
    alone = [n for n in take.notes if n[1] - n[0] >= 0.18 and not any(
        m is not n and m[0] < n[1] - 0.02 and m[1] > n[0] + 0.03 for m in take.notes)]
    inside = [n for n in alone if low <= round(n[2]) <= high]
    outside = [n for n in alone if not low - 0.5 <= n[2] <= high + 0.5]
    parts, soft = [], sp.sosfiltfilt(sp.butter(4, 5000, fs=RATE, output="sos"), audio)
    for start, end, pitch in inside:
        a, b = int((start + 0.06) * RATE), int((end - 0.01) * RATE)
        if b - a >= 4 * RATE / hz(pitch) and b + RATE // 50 < len(audio):
            piece = soft[a:b:4]
            f = tuned(piece, hz(pitch) * 4) / 4       # (every 4th sample: a quarter of the rate)
            parts.append((a, b, f, fitted(piece, 4 * f, 4)[0][0]))
    rows = {}
    for system in systems:
        run = runner(system)
        out, flips = run(audio, low, high)
        late = LATE.get(system, 4 if isinstance(system, str) or system[0] is prototype else 15) * RATE // 1000
        smooth = sp.sosfiltfilt(sp.butter(4, 5000, fs=RATE, output="sos"), out)
        row = dict(octave=[], clean=[], wrong=0, turns=0, leak_out=0.0, leak_in=0.0, levels=[])
        for a, b, f, dry in parts:
            amplitudes, clean = fitted(smooth[a + late: b + late: 4], 2 * f, 12)
            row["octave"].append(amplitudes[0] > 0.25 * dry)
            row["clean"].append(max(clean, 0) if np.any(out[a + late: b + late]) else 0.0)
            if flips is not None and flips.dtype != np.float32:
                gaps = np.diff(flips[(flips >= a) & (flips < b)]) * f / RATE
                row["wrong"] += int(np.sum(np.abs(gaps - 1) > 0.08))
                row["turns"] += len(gaps)
        for start, end, _ in outside:
            a, b = int(start * RATE), int(end * RATE)
            row["leak_out"] += float(np.sum(out[a + late: b + late] ** 2))
            row["leak_in"] += float(np.sum(audio[a:b] ** 2))
        rows[system] = row
    return name, rows


# ---------------------------------------------------------------------------------------------------------------------

def joined(results):
    found = {}
    for name, rows in results:
        for system, row in rows.items():
            total = found.setdefault(name, {}).setdefault(system, {})
            for key, value in row.items():
                total[key] = total[key] + value if key in total else value
    return found


def summary(found):
    nine = lambda values: np.percentile(values, 90, method="nearest")
    return {name: {system: dict(alone=np.median(r["alone"]), alone90=nine(r["alone"]), delay=np.median(r["delay"]), delay90=nine(r["delay"]),
                                lost=np.mean(np.isinf(r["alone"] + r["delay"])), wrong=r["wrong"] / r["turns"] if r["turns"] else None,
                                early=r["early_wrong"] / r["early_turns"] if r["early_turns"] else None,
                                clean=np.mean(r["early_clean"]), dip=np.median(r["dip"]), dip10=np.percentile(r["dip"], 10),
                                led=np.median(r["led"]) if r["led"] else None,
                                after_in=np.mean(r["after_in"]), after_out=np.mean(r["after_out"])) for system, r in found[name].items()}
            for name in LINES if name in found}


def measured_lines(pool, systems, count):
    return summary(joined(pool.imap_unordered(judge_line, [(name, n, systems) for name in LINES for n in range(count)], 1)))


def measured_real(pool, systems):
    found = joined(pool.imap_unordered(judge_real, [(name, n, systems) for name in REAL for n in range(len(takes(REAL[name][0])))], 1))
    for rows in found.values():
        for system, r in rows.items():
            rows[system] = dict(notes=len(r["octave"]), octave=np.mean(r["octave"]), clean=np.mean(r["clean"]),
                                wrong=r["wrong"] / r["turns"] if r["turns"] else None,
                                leak=10 * np.log10((r["leak_out"] + 1e-9) / max(r["leak_in"], 1e-9)))
    return found


percent = lambda x: "–" if x is None else f"{100 * x:.1f} %"


def report_lines(lines):
    print("| | delay after silence: median, 9 in 10 | after a note outside | not heard | wrong turns in the first 80 ms, later | outside, heard for: after a note of the range, after another |"
          "\n|---|---|---|---|---|---|")
    for name, rows in lines.items():
        print(f"| **{name}** | | | | | |")
        for system, r in rows.items():
            print(f"| {system} | {r['alone']:.0f}, {r['alone90']:.0f} ms | {r['delay']:.0f}, {r['delay90']:.0f} ms | {percent(r['lost'])} | "
                  f"{percent(r['early'])}, {percent(r['wrong'])} | {r['after_in']:.0f}, {r['after_out']:.0f} ms |")


def report_starts(lines):
    print("\n| | energy of the octave in the first 100 ms | lowest level of the octave in the first 150 ms: median, 1 in 10 | the divider plays |\n|---|---|---|---|")
    for name, rows in lines.items():
        print(f"| **{name}** | | | |")
        for system in STARTS:
            r = rows[system]
            led = "–" if r["led"] is None else f"{r['led']:.0f} ms"
            print(f"| {system} | {percent(r['clean'])} | {r['dip']:.1f}, {r['dip10']:.1f} dB | {led} |")


def report_real(real):
    print("\n| | octave | clean | wrong turns | leak |\n|---|---|---|---|---|")
    for name, rows in real.items():
        print(f"| **{name}** ({next(iter(rows.values()))['notes']} notes) | | | | |")
        for system, r in rows.items():
            print(f"| {system} | {100 * r['octave']:.0f} % | {100 * r['clean']:.0f} % | {percent(r['wrong'])} | {r['leak']:.1f} dB |")


STEPS = dict(order=(2, 4), above=(-5.0, -3.5, -2.0, 0.5), hysteresis=(0.2, 0.35, 0.5, 0.65), follow=(0.0, 2.0, 5.0), refractory=(0.0, 0.6, 0.8),
             pick_db=(0.0, 6.0, 9.0, 12.0), hold_ms=(15.0, 25.0, 35.0))


def cost(lines):
    """Milliseconds of everything that is wrong: the delay, what is heard of other notes and, dearly, wrong turns."""
    return np.mean([0.5 * r["alone"] + 0.5 * r["delay"] + 0.25 * r["alone90"] + 0.25 * r["delay90"] + 0.5 * r["after_out"] + 0.5 * r["after_in"]
                    + 200 * r["wrong"] + 500 * r["lost"] for rows in lines.values() for r in rows.values()]) if lines else np.inf


def tune(pool, count=5):
    """One setting at a time, twice round, on lines that are not those of the measurements."""
    best, least = dict(CHOSEN), None
    for _, name in itertools.product(range(1), STEPS):
        systems = [(prototype, tuple({**best, name: value}.items())) for value in STEPS[name]]
        jobs = [(line_name, 500 + n, systems) for line_name in LINES for n in range(count)]
        found = joined(pool.imap_unordered(judge_line, jobs, 1))
        costs = [cost(summary({name: {system: rows[system]} for name, rows in found.items()})) for system in systems]
        least = min(costs)
        best = dict(systems[int(np.argmin(costs))][1])
        print(name, dict(zip(STEPS[name], np.round(costs, 1).tolist())), flush=True)
    print("chosen", best, round(least, 1))


def write(folder):
    """The input, the octave alone and both together, of the plugin and of the prototype."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, kind, number, low, high in (("bass", "bass", 0, 28, 40), ("bass-2", "bass", 7, 28, 35), ("solo", "solo", 4, 52, 64)):
        audio = takes(kind)[number].audio()[: 15 * RATE]
        sounds = {"1-input": audio}
        for n, (label, run) in enumerate((("plugin", plugin), ("open-at-a-rise", prototype(gate=FIRST, **RISE)), ("when-sure", prototype(gate=SURE)),
                                          ("then-the-plugin", combined()),
                                          ("no-gate", prototype(gate=NONE))), 2):
            octave = run(audio, low, high)[0]
            sounds[f"{n}-{label}-octave"], sounds[f"{n}-{label}-with-input"] = octave, 0.6 * (audio + octave)
        for label, sound in sounds.items():
            wavfile.write(folder / f"{name}-{label}.wav", RATE, np.clip(sound, -1, 1).astype(np.float32))


COMBINED_STEPS = dict(arrived=(0.35, 0.5, 0.7, 0.9), level_ms=(5.0, 10.0, 20.0), soonest_ms=(10.0, 25.0, 40.0), change_ms=(5.0, 10.0, 20.0))


def tune_combined(pool, count=5):
    """Each setting around the present one, on the lines of `tune`: to be read, nothing is chosen by itself."""
    systems = [(combined, ())] + [(combined, ((name, value),)) for name, values in COMBINED_STEPS.items() for value in values if value != COMBINED[name]]
    found = joined(pool.imap_unordered(judge_line, [(name, 500 + n, systems) for name in LINES for n in range(count)], 1))
    shown = summary(found)
    print("mean of the lines: delay after silence, after a note outside, 9 in 10 of both, energy of the octave at the start, lowest level, 1 in 10, led")
    for system in systems:
        mean = lambda key: np.mean([rows[system][key] for rows in shown.values()])
        print(f"{str(system[1]):32s} {mean('alone'):5.1f} {mean('delay'):5.1f} {mean('alone90'):5.1f} {mean('delay90'):5.1f}  "
              f"{100 * mean('clean'):5.1f} %  {mean('dip'):5.2f} {mean('dip10'):5.2f} dB  {mean('led'):4.0f} ms", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tune", action="store_true")
    parser.add_argument("--tune-combined", action="store_true")
    parser.add_argument("--part", choices=("lines", "real"))
    parser.add_argument("--lines", type=int, default=24)
    parser.add_argument("--listen", type=Path)
    options = parser.parse_args()
    with Pool() as pool:
        if options.tune:
            return tune(pool)
        if options.tune_combined:
            return tune_combined(pool)
        if options.part != "real":
            lines = measured_lines(pool, list(SYSTEMS), options.lines)
            report_lines(lines)
            report_starts(lines)
        if options.part != "lines":
            report_real(measured_real(pool, list(SYSTEMS)))
    if options.listen:
        write(options.listen)


if __name__ == "__main__":
    main()
