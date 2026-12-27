#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Trains the note model of Range Octaver MIDI on GuitarSet and, with --techs, on the electric guitar of Guitar-TECHS too.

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

from data import (BINS, DATA, LOW_NOTE, NOTES, PLANES, TRAIN_PLAYERS, VALIDATION_PLAYER, features, guitarset, labels, techs)
from model import KINDS, NoteModel, Teacher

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


def hard(notes, times, delay):
    """The frames of the notes that are missed most: those under 150 ms, and the first 60 ms of those struck again while the
    same note sounds (or within 50 ms of its end)."""
    out, last = np.zeros((len(times), NOTES), bool), {}
    when = times - delay / 100
    for start, end, pitch in notes:
        note = int(round(pitch)) - LOW_NOTE
        if 0 <= note < NOTES:
            until = end if end - start < 0.15 else start + 0.06 if start - last.get(note, -1.0) < 0.05 else 0
            if until:
                out[np.searchsorted(when, start): np.searchsorted(when, until + 0.03), note] = True
            last[note] = max(end, last.get(note, -1.0))
    return out


def targets(index, frames, delay):
    """Of each frame and note, as bits: 1 sounds, 2 starts, 4 is one of the hard ones."""
    out = np.zeros((frames, NOTES), np.uint8)
    for position, length, times, notes in index:
        active, onsets = labels(notes, np.asarray(times, float), delay)
        out[position:position + length] = (active.astype(np.uint8) | onsets.astype(np.uint8) << 1
                                           | hard(notes, np.asarray(times, float), delay).astype(np.uint8) << 2)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delay", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=16)
    parser.add_argument("--steps", type=int, default=250, help="batches in an epoch")
    parser.add_argument("--batch", type=int, default=24)
    parser.add_argument("--techs", type=float, default=0.0, metavar="SHARE",
                        help="the share of each batch that comes from Guitar-TECHS (0: GuitarSet alone)")
    parser.add_argument("--hard", type=float, default=1.0, metavar="WEIGHT",
                        help="weight in the loss of the short notes and of those struck again (1: as the rest)")
    parser.add_argument("--beside", type=float, metavar="WEIGHT",
                        help="weight of the silence an octave, a twelfth, two octaves and a semitone from the notes that "
                             "sound (default: the one of --hard)")
    parser.add_argument("--kind", choices=(*KINDS, "teacher"), default="conv")
    parser.add_argument("--rate", type=float, default=6e-3, help="the highest learning rate")
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.beside is None:
        args.beside = args.hard
    torch.manual_seed(args.seed)
    random = np.random.default_rng(args.seed)
    device = "mps" if torch.backends.mps.is_available() else "cpu"

    spectrum, index = prepare("train", guitarset(TRAIN_PLAYERS), SHIFTS)
    # (features, targets, share of the batches); the takes of Guitar-TECHS are in a file of their own
    more = []
    if args.techs:
        electric, electric_index = prepare("techs", techs(), SHIFTS)
        more = [(electric, targets(electric_index, len(electric), args.delay))]
        print(f"Guitar-TECHS frames {len(electric)}, {args.techs:.0%} of each batch", flush=True)
    check, check_index = prepare("validation", guitarset((VALIDATION_PLAYER,)), (0,))
    wanted = targets(index, len(spectrum), args.delay)
    check_wanted = targets(check_index, len(check), args.delay)
    print(f"training frames {len(spectrum)}, validation {len(check)}, device {device}", flush=True)

    model = (Teacher() if args.kind == "teacher" else NoteModel(kind=args.kind)).to(device)
    print("weights:", sum(p.numel() for p in model.parameters()), flush=True)
    optimiser = torch.optim.AdamW(model.parameters(), lr=args.rate / 1.5, weight_decay=1e-4)
    steps = args.steps
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, args.rate, total_steps=steps * args.epochs, pct_start=0.1)
    # starts are rare and matter most: weighted more
    positive = torch.tensor([2.0, 4.0], device=device).view(1, 2, 1, 1)

    def emphasis(y, marked):
        """The weight of each value: more where the mistakes are."""
        sounds = y[:, :1]
        edge = F.pad(sounds, (24, 24))
        beside = torch.zeros_like(sounds)
        for apart in (1, 12, 19, 24):
            for way in (-apart, apart):
                beside = torch.maximum(beside, edge[..., 24 + way: 24 + way + NOTES])
        return torch.maximum(1 + (args.hard - 1) * marked, 1 + (args.beside - 1) * beside * (1 - sounds))

    def loss_of(x, y, marked, plain=True):
        logits = model(x)
        weight = None if plain or args.hard == args.beside == 1 else emphasis(y, marked)[:, :, 30:]
        # the first frames have not seen their past
        return F.binary_cross_entropy_with_logits(logits[:, :, 30:], y[:, :, 30:], weight, pos_weight=positive)

    def batch(data, truth, starts, augment, others=()):
        """`others`: more (data, truth, starts), added to the batch."""
        parts = [(data, truth, starts), *others]
        x = np.stack([d[s:s + CROP] for d, _, at in parts for s in at]).astype(np.float32) / 255
        bits = np.stack([t[s:s + CROP] for _, t, at in parts for s in at])
        x = torch.from_numpy(x).permute(0, 2, 1, 3).to(device)
        bits = torch.from_numpy(bits).to(device)
        y = torch.stack([bits & 1, (bits >> 1) & 1], dim=1).float()
        marked = ((bits >> 2) & 1).float().unsqueeze(1)
        if augment:
            # a different tone (a smooth tilt and bumps along the frequency), a quieter or louder take, some noise
            n = x.shape[0]
            bumps = F.interpolate(torch.randn(n, 1, 8, device=device) * 0.06, size=BINS, mode="linear", align_corners=True)
            gain = torch.randn(n, 1, 1, 1, device=device) * 0.05
            x = torch.where(x > 0, x + bumps.unsqueeze(2) + gain, x)
            x = (x + torch.randn_like(x) * 0.015 * (x > 0)).clamp(0, 1)
        return x, y, marked

    check_starts = np.arange(0, len(check) - CROP, CROP)
    best = 1e9
    for epoch in range(args.epochs):
        began = time.time()
        model.train()
        total = 0.0
        for _ in range(steps):
            count = round(args.batch * args.techs)
            starts = random.integers(0, len(spectrum) - CROP, args.batch - count)
            others = [(d, t, random.integers(0, len(d) - CROP, count)) for d, t in more]
            said = batch(spectrum, wanted, starts, True, others)
            optimiser.zero_grad(set_to_none=True)
            loss = loss_of(*said, plain=False)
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
            torch.save({"model": model.state_dict(), "delay": args.delay, "kind": args.kind, "validation": float(value)}, args.out)
        print(f"epoch {epoch + 1:2d}  train {float(total) / steps:.4f}  validation {value:.4f}  {time.time() - began:.0f} s{mark}", flush=True)


if __name__ == "__main__":
    main()
