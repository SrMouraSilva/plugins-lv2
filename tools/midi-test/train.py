#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Trains the note model of Range Octaver MIDI on GuitarSet.

    python3 tools/midi-test/train.py --delay 2 --out tools/midi-test/data/model-d2.pt

Players 00-03 are the training set, also played faster and slower to move their notes (data augmentation); player 04
chooses the best epoch. --delay D asks the model what sounded D frames (of 10 ms) before the end of the frame it is
given: the later it is asked, the surer it can be and the later the MIDI note comes out.
"""
import argparse
import time
from fractions import Fraction

import numpy as np
import torch
from scipy import signal as sp
from torch.nn import functional as F

from data import (BINS, DATA, NOTES, PLANES, TRAIN_PLAYERS, VALIDATION_PLAYER, features, guitarset, labels)
from model import NoteModel

# semitones each training take is also moved by, playing it faster or slower
SHIFTS = (0, -12, -5, 4, 9)
CROP = 300


def shifted(take, semitones):
    audio, notes = take.audio(), take.notes
    if semitones:
        ratio = Fraction(2 ** (-semitones / 12)).limit_denominator(60)
        audio = sp.resample_poly(audio, ratio.numerator, ratio.denominator).astype(np.float32)
        factor = ratio.numerator / ratio.denominator
        pitch = -12 * np.log2(factor)
        notes = [(a * factor, b * factor, p + pitch) for a, b, p in notes]
    return audio, notes


def prepare(name, takes, shifts):
    """The features of the takes in one file of bytes, and the notes of each."""
    cache = DATA / "features" / f"{name}.npz"
    raw = DATA / "features" / f"{name}.bin"
    if cache.exists() and raw.exists():
        index = np.load(cache, allow_pickle=True)["index"]
    else:
        cache.parent.mkdir(parents=True, exist_ok=True)
        index, position = [], 0
        with open(raw, "wb") as out:
            for number, take in enumerate(takes):
                for semitones in shifts:
                    audio, notes = shifted(take, semitones)
                    spectrum, times = features(audio)
                    out.write(np.round(spectrum * 255).astype(np.uint8).tobytes())
                    index.append((position, len(times), times, notes))
                    position += len(times)
                if number % 20 == 0:
                    print(f"  {name}: {number + 1}/{len(takes)} takes", flush=True)
        index = np.array(index, dtype=object)
        np.savez(cache, index=index)
    frames = sum(entry[1] for entry in index)
    return np.memmap(raw, np.uint8, "r", shape=(frames, PLANES, BINS)), index


def targets(index, frames, delay):
    out = np.zeros((frames, 2, NOTES), np.uint8)
    for position, length, times, notes in index:
        active, onsets = labels(notes, np.asarray(times, float), delay)
        out[position:position + length, 0] = active
        out[position:position + length, 1] = onsets
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delay", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=16)
    parser.add_argument("--steps", type=int, default=250, help="batches in an epoch")
    parser.add_argument("--batch", type=int, default=24)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    random = np.random.default_rng(args.seed)
    device = "mps" if torch.backends.mps.is_available() else "cpu"

    spectrum, index = prepare("train", guitarset(TRAIN_PLAYERS), SHIFTS)
    check, check_index = prepare("validation", guitarset((VALIDATION_PLAYER,)), (0,))
    wanted = targets(index, len(spectrum), args.delay)
    check_wanted = targets(check_index, len(check), args.delay)
    print(f"training frames {len(spectrum)}, validation {len(check)}, device {device}", flush=True)

    model = NoteModel().to(device)
    print("weights:", sum(p.numel() for p in model.parameters()), flush=True)
    optimiser = torch.optim.AdamW(model.parameters(), lr=4e-3, weight_decay=1e-4)
    steps = args.steps
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, 6e-3, total_steps=steps * args.epochs, pct_start=0.1)
    # starts are rare and matter most: weighted more
    positive = torch.tensor([2.0, 4.0], device=device).view(1, 2, 1, 1)

    def loss_of(x, y):
        logits = model(x)
        # the first frames have not seen their past
        return F.binary_cross_entropy_with_logits(logits[:, :, 30:], y[:, :, 30:], pos_weight=positive)

    def batch(data, truth, starts, augment):
        x = np.stack([data[s:s + CROP] for s in starts]).astype(np.float32) / 255
        y = np.stack([truth[s:s + CROP] for s in starts]).astype(np.float32)
        x = torch.from_numpy(x).permute(0, 2, 1, 3).to(device)
        y = torch.from_numpy(y).permute(0, 2, 1, 3).to(device)
        if augment:
            # a different tone (a smooth tilt and bumps along the frequency), a quieter or louder take, some noise
            n = x.shape[0]
            bumps = F.interpolate(torch.randn(n, 1, 8, device=device) * 0.06, size=BINS, mode="linear", align_corners=True)
            gain = torch.randn(n, 1, 1, 1, device=device) * 0.05
            x = torch.where(x > 0, x + bumps.unsqueeze(2) + gain, x)
            x = (x + torch.randn_like(x) * 0.015 * (x > 0)).clamp(0, 1)
        return x, y

    check_starts = np.arange(0, len(check) - CROP, CROP)
    best = 1e9
    for epoch in range(args.epochs):
        began = time.time()
        model.train()
        total = 0.0
        for _ in range(steps):
            starts = random.integers(0, len(spectrum) - CROP, args.batch)
            x, y = batch(spectrum, wanted, starts, True)
            optimiser.zero_grad(set_to_none=True)
            loss = loss_of(x, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimiser.step()
            schedule.step()
            total += loss.detach()
        model.eval()
        with torch.no_grad():
            value = np.mean([float(loss_of(*batch(check, check_wanted, check_starts[i:i + args.batch], False)))
                             for i in range(0, len(check_starts), args.batch)])
        mark = ""
        if value < best:
            best, mark = value, "  saved"
            torch.save({"model": model.state_dict(), "delay": args.delay, "validation": float(value)}, args.out)
        print(f"epoch {epoch + 1:2d}  train {float(total) / steps:.4f}  validation {value:.4f}  {time.time() - began:.0f} s{mark}", flush=True)


if __name__ == "__main__":
    main()
