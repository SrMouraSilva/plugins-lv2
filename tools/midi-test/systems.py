# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""What is compared. Each system turns a recording into activations: for each moment at which it has something new to
say, how much each note from E1 to E6 sounds and starts, and the time at which a real-time system could say it (the last
sample it has heard, plus its own processing where that is spread over audio blocks).

basic-pitch (https://github.com/spotify/basic-pitch, Apache-2.0) is run from its published ONNX model; its code and
weights are downloaded into data/basic-pitch by fetch_data.py and are not part of this repository.
"""
import importlib.util
import sys
import types

import numpy as np
from scipy import signal as sp

from data import DATA, FRAME_RATE, LOW_NOTE, NOTES, features

BP = DATA / "basic-pitch" / "basic_pitch"
BP_RATE, BP_HOP, BP_WINDOW, BP_FRAMES = 22050, 256, 43844, 172
BP_FIRST = LOW_NOTE - 21              # the model's first note is MIDI 21
# the live variants: how much audio after a moment the model has heard when it is asked about that moment (ms)
BP_LOOKAHEAD = (23, 46, 93, 186, 372, 743)
BP_TICK = 512                         # samples between two questions (23 ms)
# the time the plugin spreads its network over, so that no audio block pays for a whole frame
NET_PROCESSING = 0.010


def bp_session():
    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2
    return onnxruntime.InferenceSession(str(BP / "saved_models" / "icassp_2022" / "nmp.onnx"), options,
                                        providers=["CPUExecutionProvider"])


def bp_run(session, windows):
    """(batch, BP_WINDOW) -> note (batch, 172, 88), onset (batch, 172, 88)"""
    return session.run(["StatefulPartitionedCall:1", "StatefulPartitionedCall:2"],
                       {"serving_default_input_2:0": windows[..., None].astype(np.float32)})


def to_bp_rate(take):
    return sp.resample_poly(take.audio(), 147, 320).astype(np.float32)


def bp_live(session, take, batch=8):
    """Activations of every lookahead at once: one window ending at each tick, read at different distances from its end."""
    audio = to_bp_rate(take)
    ends = np.arange(BP_TICK, len(audio) + BP_TICK, BP_TICK)
    padded = np.concatenate([np.zeros(BP_WINDOW, np.float32), audio, np.zeros(BP_TICK, np.float32)])
    out = {l: (np.zeros((len(ends), NOTES), np.float32), np.zeros((len(ends), NOTES), np.float32)) for l in BP_LOOKAHEAD}
    for first in range(0, len(ends), batch):
        windows = np.stack([padded[e: e + BP_WINDOW] for e in ends[first: first + batch]])
        note, onset = bp_run(session, windows)
        for l in BP_LOOKAHEAD:
            frame = int(round((BP_WINDOW - 1 - l / 1000 * BP_RATE) / BP_HOP))
            # the two frames passed since the last question, so that a short peak of an onset is not stepped over
            columns = slice(BP_FIRST, BP_FIRST + NOTES)
            out[l][0][first: first + len(windows)] = note[:, frame - 1: frame + 1, columns].max(axis=1)
            out[l][1][first: first + len(windows)] = onset[:, frame - 1: frame + 1, columns].max(axis=1)
    return {f"bp-live-{l}": (a, o, ends / BP_RATE) for l, (a, o) in out.items()}


_note_creation = None


def bp_note_creation():
    """basic-pitch's own decoder, without installing the libraries only its other parts need."""
    global _note_creation
    if _note_creation is None:
        for name in ("librosa", "pretty_midi", "resampy", "mir_eval"):
            sys.modules.setdefault(name, types.ModuleType(name))
        sys.modules["pretty_midi"].PrettyMIDI = sys.modules["pretty_midi"].Instrument = object
        package = types.ModuleType("basic_pitch")
        package.__path__ = []
        sys.modules["basic_pitch"] = package
        for name in ("constants", "note_creation"):
            spec = importlib.util.spec_from_file_location(f"basic_pitch.{name}", BP / f"{name}.py")
            module = importlib.util.module_from_spec(spec)
            sys.modules[f"basic_pitch.{name}"] = module
            spec.loader.exec_module(module)
        _note_creation = sys.modules["basic_pitch.note_creation"]
    return _note_creation


def bp_offline(session, take):
    """The notes basic-pitch finds with the whole recording, as it is meant to be used: (onset, offset, pitch)."""
    audio = to_bp_rate(take)
    overlap = 30 * BP_HOP
    step = BP_WINDOW - overlap
    padded = np.concatenate([np.zeros(overlap // 2, np.float32), audio, np.zeros(BP_WINDOW, np.float32)])
    starts = range(0, len(audio) + overlap // 2, step)
    note, onset = bp_run(session, np.stack([padded[s: s + BP_WINDOW] for s in starts]))
    frames = int(np.floor(len(audio) * (BP_RATE // BP_HOP) / BP_RATE))
    note = note[:, 15:-15].reshape(-1, 88)[:frames]
    onset = onset[:, 15:-15].reshape(-1, 88)[:frames]
    found = bp_note_creation().output_to_notes_polyphonic(note, onset, onset_thresh=0.5, frame_thresh=0.3,
                                                          min_note_len=11, infer_onsets=True, max_freq=None,
                                                          min_freq=None, melodia_trick=True)
    index = np.arange(frames + 1)
    offset = BP_HOP / BP_RATE * (BP_FRAMES - BP_WINDOW / BP_HOP) + 0.0018
    times = index * BP_HOP / BP_RATE - offset * np.floor(index / BP_FRAMES)
    return [(float(times[a]), float(times[min(b, frames)]), int(p)) for a, b, p, _ in found
            if LOW_NOTE <= p < LOW_NOTE + NOTES]


# The classical way, on the same spectrum the model gets: harmonics are summed for each note, the strongest note is taken,
# its harmonics are removed, and again (after Klapuri, "Multiple fundamental frequency estimation by summing harmonic
# amplitudes", ISMIR 2006)
DSP_WEIGHTS = np.array([1.0, 0.8, 0.6, 0.5, 0.4, 0.3], np.float32)


def dsp(take):
    spectrum, times = features(take.audio())
    energy, moved = spectrum[:, 0], spectrum[:, 1]
    frames = len(times)
    offsets = np.round(36 * np.log2(np.arange(1, 7))).astype(int)
    centres = 3 * (LOW_NOTE - 16) + 3 * np.arange(NOTES)
    where = centres[:, None] + offsets[None, :]                     # (notes, harmonics)
    inside = where < 299
    where = np.minimum(where, 298)
    residual = np.pad(moved, ((0, 0), (1, 1))).copy()
    active = np.zeros((frames, NOTES), np.float32)
    rows = np.arange(frames)
    for _ in range(6):
        near = np.maximum(np.maximum(residual[:, :-2], residual[:, 1:-1]), residual[:, 2:])
        amplitude = near[:, where] * inside                         # (frames, notes, harmonics)
        score = amplitude @ DSP_WEIGHTS
        # a note an octave too low has its even harmonics and lacks its odd ones
        even = amplitude[..., [1, 3]].mean(axis=-1)
        odd = amplitude[..., [0, 2]].mean(axis=-1)
        score -= 1.5 * np.maximum(0, even - odd)
        score *= amplitude[..., 0] > 0.15
        score[active > 0] = 0
        best = score.argmax(axis=1)
        value = score[rows, best] / DSP_WEIGHTS.sum()
        take_it = value > 0.15
        active[rows[take_it], best[take_it]] = value[take_it]
        for h in range(6):
            bins = where[best, h]
            for beside in (-1, 0, 1):
                column = np.clip(bins + beside + 1, 0, 301)
                residual[rows[take_it], column[take_it]] *= 0.3
    rise = np.zeros_like(energy)
    rise[3:] = np.maximum(0, energy[3:] - energy[:-3])
    onset = np.max(np.pad(rise, ((0, 0), (0, 1)))[:, np.where(inside[:, :3], where[:, :3], 300)], axis=-1)
    return active, np.minimum(1, 3 * onset).astype(np.float32), times


def net(model_path):
    """The causal model of model.py, trained by train.py."""
    import torch
    from model import NoteModel
    saved = torch.load(model_path, map_location="cpu", weights_only=True)
    model = NoteModel()
    model.load_state_dict(saved["model"])
    model.eval()

    def run(take):
        spectrum, times, rise = features(take.audio(), with_rise=True)
        with torch.no_grad():
            out = torch.sigmoid(model(torch.from_numpy(spectrum).permute(1, 0, 2)[None]))[0].numpy()
        return out[0], out[1], times + NET_PROCESSING, rise

    return run
