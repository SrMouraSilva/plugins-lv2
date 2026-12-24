# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Signals and measurements shared by the tests, the tuning and the comparison with other approaches."""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal as sp
from scipy.io import wavfile

from fetch_audio import TAKES

RATE = 48000
DATA = Path(__file__).resolve().parent / "data"


def hz(note):
    return 440.0 * 2.0 ** ((np.asarray(note, dtype=float) - 69) / 12)


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def tone(frequency, seconds=1.0, amplitude=0.2, onset=0.1, partials=(1.0,), rate=RATE, decay=0.0):
    t = np.arange(int(seconds * rate)) / rate
    out = np.zeros_like(t)
    for i, level in enumerate(partials, 1):
        out += level * np.sin(2 * np.pi * frequency * i * t + 0.7 * i)
    envelope = np.clip((t - onset) / 0.004, 0, 1) * np.exp(-decay * np.maximum(t - onset, 0))
    return (amplitude * out * envelope).astype(np.float32)


def chord(notes, **kwargs):
    return sum(tone(float(hz(n)), **kwargs) for n in notes).astype(np.float32)


def amplitude_at(x, frequency, rate=RATE):
    """The amplitude of the sinusoid of this frequency in x (Hann window)."""
    window = np.hanning(len(x))
    t = np.arange(len(x)) / rate
    return 2 * np.abs(np.sum(x * window * np.exp(-2j * np.pi * frequency * t))) / np.sum(window)


def purity(x, frequencies, rate=RATE, width=4.0):
    """The share of the energy of x that is within `width` Hz of one of the frequencies."""
    size = max(len(x), 1 << 16)
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x)), size)) ** 2
    axis = np.fft.rfftfreq(size, 1 / rate)
    wanted = np.zeros(len(axis), dtype=bool)
    for f in frequencies:
        wanted |= np.abs(axis - f) <= width
    return spectrum[wanted].sum() / max(spectrum.sum(), 1e-20)


def onset_delay(out, onset, rate=RATE, share=0.5):
    """Milliseconds from the onset of the input until the envelope of the output reaches `share` of its final value."""
    envelope = np.abs(sp.hilbert(out))
    envelope = sp.fftconvolve(envelope, np.ones(int(0.004 * rate)) / int(0.004 * rate), mode="same")
    final = np.median(envelope[int(len(out) * 0.7):int(len(out) * 0.95)])
    reached = np.nonzero(envelope[int(onset * rate):] >= share * final)[0]
    return reached[0] / rate * 1000 if len(reached) else float("inf")


@dataclass
class Take:
    name: str
    audio: np.ndarray
    notes: list  # (start, end, midi)


def load_take(path):
    rate, audio = wavfile.read(path)
    audio = audio.astype(np.float32) / (np.iinfo(audio.dtype).max if audio.dtype.kind == "i" else 1.0)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if rate != RATE:
        g = np.gcd(rate, RATE)
        audio = sp.resample_poly(audio, RATE // g, rate // g).astype(np.float32)
    # Recordings of a pickup are quiet: the same peak for all, like a well set input gain
    audio *= 0.5 / np.max(np.abs(audio))
    name = path.name.replace("_mix.wav", "")
    jams = json.loads((DATA / "annotation" / f"{name}.jams").read_text())
    notes = []
    for annotation in jams["annotations"]:
        if annotation["namespace"] != "note_midi":
            continue
        for item in annotation["data"]:
            notes.append((item["time"], item["time"] + item["duration"], item["value"]))
    return Take(name, audio, sorted(notes))


def takes(names=TAKES):
    """The recordings of these names; by default those the measurements are made on."""
    paths = [DATA / "audio" / f"{name}_mix.wav" for name in sorted(names)]
    if not all(path.exists() for path in paths):
        raise SystemExit("recordings missing: run python3 tools/octaver-test/fetch_audio.py")
    return [load_take(path) for path in paths]


FRAME = 12288      # 256 ms: long enough to tell the low notes apart
HOP = 3072
FFT = 1 << 15


def spectrum_of(x, start):
    frame = x[start:start + FRAME] * np.hanning(FRAME)
    return np.abs(np.fft.rfft(frame, FFT)) * 2 / np.sum(np.hanning(FRAME))


def peak(spectrum, frequency, tolerance=0.022):
    """The largest value of the spectrum around a frequency: the note may be a little out of tune (±38 cents)."""
    bin_hz = RATE / FFT
    low = int(np.floor((frequency * (1 - tolerance) - 1.0) / bin_hz))
    high = int(np.ceil((frequency * (1 + tolerance) + 1.0) / bin_hz))
    return spectrum[max(low, 0):high + 1].max()


def evaluate(take, out, low, high, latency=0.015, lowest_only=False):
    """What the octave output of a take holds, judged by the annotated notes.

    For each frame and each note that sounds along the whole of it, the transfer is the level at half the frequency of
    the note in the output over the level of the note in the input: 0 dB is "this note was octaved at its own level".
    Returns the transfers (dB) of the notes of the range and of the others, and the share of the energy of the output
    that is at a multiple of half the frequency of a note of the range ("clean").
    """
    inside, outside, clean = [], [], []
    shift = int(latency * RATE)
    for start in range(0, len(take.audio) - FRAME - shift, HOP):
        begin, end = start / RATE, (start + FRAME) / RATE
        sounding = [n for n in take.notes if n[0] < end and n[1] > begin]
        stable = [n for n in sounding if n[0] <= begin + 0.02 and n[1] >= end - 0.02]
        if not stable:
            continue
        in_range = [n for n in sounding if low - 0.5 <= n[2] <= high + 0.5]
        if lowest_only and in_range:
            lowest = min(n[2] for n in in_range)
            in_range = [n for n in in_range if n[2] < lowest + 0.7]
        dry = spectrum_of(take.audio, start)
        wet = spectrum_of(out, start + shift)
        loudest = max(peak(dry, hz(n[2])) for n in stable)
        wanted = [hz(n[2]) * k / 2 for n in in_range for k in range(1, 9)]
        for note in stable:
            f = float(hz(note[2]))
            level = peak(dry, f)
            if level < loudest * 10 ** (-20 / 20):
                continue  # a note that barely sounds says nothing
            transfer = db(peak(wet, f / 2) / level)
            if note in in_range:
                inside.append(transfer)
            elif note[2] < low - 0.5 or note[2] > high + 0.5 or lowest_only:
                # not judged when half its frequency is also where the octave of a note of the range has energy
                if any(abs(w - f / 2) < 7.0 for w in wanted):
                    continue
                outside.append(transfer)
        energy = wet ** 2
        total = energy.sum()
        if wanted and total > 1e-8:
            mask = np.zeros(len(energy), dtype=bool)
            axis = np.arange(len(energy)) * RATE / FFT
            for w in wanted:
                mask |= np.abs(axis - w) <= max(0.022 * w, 5.0)
            clean.append(energy[mask].sum() / total)
    return inside, outside, clean


@dataclass
class Score:
    inside_db: float     # median transfer of the notes of the range (0 is ideal)
    outside_db: float    # median transfer of the others (the lower the better)
    hit: float           # share of the notes of the range that came out above -12 dB
    false: float         # share of the others that did
    clean: float         # share of the energy of the output where octaves of the range belong

    def __str__(self):
        return (f"in {self.inside_db:6.1f} dB  out {self.outside_db:6.1f} dB  hit {100 * self.hit:5.1f} %  "
                f"false {100 * self.false:5.1f} %  clean {100 * self.clean:5.1f} %")


# Ranges of a guitar, as MIDI notes: the low strings, the middle, and the bass of an open chord
RANGES = {"E2-B2": (40, 47), "E2-E3": (40, 52), "C3-G3": (48, 55)}


def score(results):
    inside = np.concatenate([r[0] for r in results if r[0]])
    outside = np.concatenate([r[1] for r in results if r[1]])
    clean = np.concatenate([r[2] for r in results if r[2]])
    return Score(float(np.median(inside)), float(np.median(outside)), float(np.mean(inside > -12)),
                 float(np.mean(outside > -12)), float(np.mean(clean)))
