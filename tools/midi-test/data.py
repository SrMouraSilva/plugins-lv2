# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""The recordings, their notes, and the features the plugin computes from them.

GuitarSet (CC BY 4.0, https://zenodo.org/records/3371780): 360 takes by six players. Players 00-03 train the model,
player 04 chooses its settings and thresholds, player 05 is kept for the final measurements.
IDMT-SMT-Guitar (CC BY-NC-ND 4.0, https://zenodo.org/records/7544110), its polyphonic subsets 2 and 3: never used to
train or tune anything, only to measure. Downloaded to be measured on, never redistributed.
Guitar-TECHS (CC BY 4.0, https://zenodo.org/records/14963133), the music of its player 3: electric guitar, direct input. Kept
to measure; the scales, chords, notes alone, palm mutes and vibratos of players 1 and 2 may be trained on (`techs`).
IDMT-SMT-Bass-Single-Track (CC BY-NC-ND 4.0, https://zenodo.org/records/7544099): 17 lines of electric bass. Only to measure.
"""
import ctypes
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal as sp
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SOURCES = ROOT / "plugins" / "src" / "midi-octaver"

RATE = 48000
BINS = 300
PLANES = 2
FRAME_RATE = 100
LOW_NOTE, HIGH_NOTE = 28, 88          # the notes the model tells: E1 to E6
NOTES = HIGH_NOTE - LOW_NOTE + 1
TRAIN_PLAYERS, VALIDATION_PLAYER, TEST_PLAYER = ("00", "01", "02", "03"), "04", "05"


@dataclass
class Take:
    name: str
    path: Path
    notes: list     # (onset s, offset s, MIDI note as a float)

    def audio(self):
        rate, audio = wavfile.read(self.path)
        audio = audio.astype(np.float32) / (np.iinfo(audio.dtype).max if audio.dtype.kind == "i" else 1.0)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if rate != RATE:
            g = np.gcd(rate, RATE)
            audio = sp.resample_poly(audio, RATE // g, rate // g).astype(np.float32)
        return audio * (0.5 / max(float(np.max(np.abs(audio))), 1e-6))


def guitarset(players=None):
    takes = []
    for jams in sorted((DATA / "guitarset" / "annotation").glob("*.jams")):
        player = jams.stem[:2]
        if players and player not in players:
            continue
        audio = DATA / "guitarset" / "audio" / f"{jams.stem}_mix.wav"
        if not audio.exists():
            continue
        notes = []
        for annotation in json.loads(jams.read_text())["annotations"]:
            if annotation["namespace"] == "note_midi":
                notes += [(d["time"], d["time"] + d["duration"], float(d["value"])) for d in annotation["data"]]
        takes.append(Take(jams.stem, audio, sorted(notes)))
    return takes


def idmt():
    takes = []
    base = DATA / "idmt"
    for subset in ("dataset2", "dataset3"):
        for xml in sorted((base / subset / "annotation").glob("*.xml")):
            audio = base / subset / "audio" / f"{xml.stem}.wav"
            if not audio.exists():
                continue
            notes = []
            for event in ET.parse(xml).getroot().iter("event"):
                if event.findtext("excitationStyle", "").strip() == "MU" and event.find("pitch") is None:
                    continue
                onset, offset, pitch = event.findtext("onsetSec"), event.findtext("offsetSec"), event.findtext("pitch")
                if onset and offset and pitch:
                    notes.append((float(onset), float(offset), float(pitch)))
            if notes:
                takes.append(Take(f"{subset}/{xml.stem}", audio, sorted(notes)))
    return takes


def read_midi(path):
    """The notes of a MIDI file with one tempo: (onset s, offset s, MIDI note)."""
    raw = Path(path).read_bytes()
    division, at = int.from_bytes(raw[12:14], "big"), 14
    tempo, notes = 500000, []
    while at < len(raw):
        track = raw[at + 8: at + 8 + int.from_bytes(raw[at + 4: at + 8], "big")]
        at += 8 + len(track)
        i, tick, status, sounding = 0, 0, 0, {}

        def number():
            nonlocal i
            value = 0
            while True:
                byte = track[i]
                i += 1
                value = value << 7 | byte & 127
                if byte < 128:
                    return value

        while i < len(track):
            tick += number()
            if track[i] & 128:
                status = track[i]
                i += 1
            if status >= 0xF0:
                kind = track[i] if status == 0xFF else None
                i += status == 0xFF
                length = number()
                if kind == 0x51:
                    tempo = int.from_bytes(track[i: i + length], "big")
                i += length
                continue
            if status >> 4 in (8, 9):
                key = (status & 15, track[i])
                if key in sounding:
                    notes.append((sounding.pop(key), tick, float(key[1])))
                if status >> 4 == 9 and track[i + 1]:
                    sounding[key] = tick
            i += 1 if status >> 4 in (12, 13) else 2
    second = 1e6 * division / tempo
    return sorted((a / second, b / second, pitch) for a, b, pitch in notes)


def electric():
    base = DATA / "electric"
    return [Take(f"electric/{midi.stem[-2:]}", base / f"directinput_{midi.stem[-2:]}.wav", read_midi(midi))
            for midi in sorted(base.glob("*.mid"))]


# The seconds to add to the MIDI of each take of Guitar-TECHS (techs_sync.py)
TECHS_SYNC = HERE / "techs_sync.json"


def techs(raw=False):
    """What may be trained on of Guitar-TECHS: players 1 and 2, on time (`raw`: as published) and without the pickup's slips."""
    moves = {} if raw else json.loads(TECHS_SYNC.read_text())
    takes = []
    for midi in sorted((DATA / "techs").glob("*.mid")):
        notes = read_midi(midi)
        # a note of under 80 ms a semitone or two beside one that sounds is the pickup hesitating, not a note
        slip = lambda n: n[1] - n[0] < 0.08 and any(
            0 < abs(n[2] - o[2]) <= 2 and o[0] - 0.05 <= n[0] <= o[1] + 0.05 and o[1] - o[0] >= 0.08 for o in notes)
        name = midi.stem.replace("midi_", "")
        move = 0.0 if raw else moves[name]
        notes = [(max(0.0, a + move), max(0.01, b + move), p) for a, b, p in notes if not slip((a, b, p))]
        takes.append(Take(name, midi.with_name(midi.name.replace("midi_", "directinput_")).with_suffix(".wav"), notes))
    return takes


def bass():
    takes = []
    for xml in sorted((DATA / "bass").glob("*.xml")):
        notes = [(float(e.findtext("onsetSec")), float(e.findtext("offsetSec")), float(e.findtext("pitch")))
                 for e in ET.parse(xml).getroot().iter("event")
                 if e.findtext("expressionStyle", "").strip() != "DN"]        # dead notes have no pitch to find
        takes.append(Take(f"bass/{xml.stem}", xml.with_suffix(".wav"), sorted(notes)))
    return takes


_library = None


def features_library():
    global _library
    if _library is None:
        (DATA / "build").mkdir(parents=True, exist_ok=True)
        target = DATA / "build" / f"features-{os.getpid()}.so"
        subprocess.run(["cc", "-O3", "-ffast-math", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                        str(SOURCES / "features.c"), "-o", str(target), "-lm"], check=True)
        lib = ctypes.CDLL(str(target))
        target.unlink()
        lib.mo_features_new.restype = ctypes.c_void_p
        lib.mo_features_new.argtypes = [ctypes.c_double]
        lib.mo_features_free.argtypes = [ctypes.c_void_p]
        lib.mo_features_process.restype = ctypes.c_uint32
        lib.mo_features_process.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_int)]
        lib.mo_features_rise.restype = None
        lib.mo_features_rise.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        _library = lib
    return _library


def features(audio, rate=RATE, with_rise=False):
    """(frames, PLANES, BINS) of the audio, and the time in seconds at which each frame is complete. `with_rise`: also how
    much the fundamental of each note rose (dB), as (frames, NOTES)."""
    lib = features_library()
    audio = np.ascontiguousarray(audio, np.float32)
    handle = lib.mo_features_new(rate)
    frames, times, rises = [], [], []
    rise = np.zeros(NOTES, np.float32)
    frame = np.zeros(PLANES * BINS, np.float32)
    ready = ctypes.c_int()
    position = 0
    while position < len(audio):
        position += lib.mo_features_process(handle, audio[position:].ctypes.data, len(audio) - position,
                                            frame.ctypes.data, ctypes.byref(ready))
        if ready.value:
            frames.append(frame.reshape(PLANES, BINS).copy())
            times.append(position / rate)
            if with_rise:
                lib.mo_features_rise(handle, LOW_NOTE, NOTES, rise.ctypes.data)
                rises.append(rise.copy())
    lib.mo_features_free(handle)
    out = np.stack(frames), np.array(times)
    return (*out, np.stack(rises)) if with_rise else out


def labels(notes, times, delay_frames=0, onset_seconds=0.035):
    """The targets of each frame: which notes sound, and which started, `delay_frames` before the frame was complete."""
    active = np.zeros((len(times), NOTES), np.float32)
    onsets = np.zeros_like(active)
    when = times - delay_frames / FRAME_RATE
    for start, end, pitch in notes:
        note = int(round(pitch)) - LOW_NOTE
        if not 0 <= note < NOTES:
            continue
        a, b = np.searchsorted(when, start + 0.005), np.searchsorted(when, end)
        active[a:b, note] = 1
        onsets[a:max(a + 1, np.searchsorted(when, start + 0.005 + onset_seconds)), note] = 1
    return active, onsets
