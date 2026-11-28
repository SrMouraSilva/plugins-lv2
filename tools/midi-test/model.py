# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""The note model of Range Octaver MIDI (PyTorch): a few thousand weights, after the ideas of Spotify's basic-pitch.

From basic-pitch (Bittner et al., "A lightweight instrument-agnostic model for polyphonic note transcription and
multipitch estimation", ICASSP 2022): a spectrum with a third of a semitone per bin; harmonic stacking, which lays the
harmonics of every note on top of its fundamental so that small convolutions can see them together; a small fully
convolutional network; separate outputs for "a note sounds" and "a note starts". Different here: every convolution looks
only at the past (basic-pitch also looks ahead), the context along the pitch is a depthwise convolution, and the front
end is the causal filter bank of plugins/src/midi-octaver/features.c instead of a constant-Q transform. No code and no
weights of basic-pitch are used.
"""
import math

import torch
from torch import nn
from torch.nn import functional as F

from data import BINS, LOW_NOTE, NOTES, PLANES

FIRST_NOTE = 16                       # MO_FIRST_NOTE
PER_SEMITONE = 3
HARMONICS = (0.5, 1, 2, 3, 4, 5)
OFFSETS = tuple(round(PER_SEMITONE * 12 * math.log2(h)) for h in HARMONICS)
# the bins looked at for each note: its own third of a semitone and the two beside it
FIRST_BIN = PER_SEMITONE * (LOW_NOTE - FIRST_NOTE) - 1
WIDTH = NOTES * PER_SEMITONE
CHANNELS, CONTEXT = 12, 20
CONTEXT_SPAN = 25                     # semitones seen at once: an octave each way


def stack(spectrum):
    """(batch, PLANES, time, BINS) -> (batch, PLANES * harmonics, time, WIDTH)"""
    low = max(0, -(FIRST_BIN + min(OFFSETS)))
    high = max(0, FIRST_BIN + WIDTH + max(OFFSETS) - BINS)
    padded = F.pad(spectrum, (low, high))
    return torch.cat([padded[..., low + FIRST_BIN + off: low + FIRST_BIN + off + WIDTH] for off in OFFSETS], dim=1)


class CausalConv(nn.Module):
    def __init__(self, inputs, outputs, kernel, stride=1, pad=0, dilation=1, groups=1):
        super().__init__()
        self.history = (kernel[0] - 1) * dilation
        self.conv = nn.Conv2d(inputs, outputs, kernel, stride=(1, stride), padding=(0, pad), dilation=(dilation, 1),
                              groups=groups)

    def forward(self, x):
        return self.conv(F.pad(x, (0, 0, self.history, 0)))


class NoteModel(nn.Module):
    def __init__(self, channels=CHANNELS, context=CONTEXT):
        super().__init__()
        inputs = PLANES * len(HARMONICS)
        self.near1 = CausalConv(inputs, channels, (3, 5), pad=2)
        self.near2 = CausalConv(channels, channels, (3, 5), pad=2, dilation=2)
        self.to_notes = CausalConv(channels, context, (3, 3), stride=PER_SEMITONE)
        # along the pitch, an octave each way, channel by channel; then the channels are mixed
        self.along = CausalConv(context, context, (2, CONTEXT_SPAN), pad=CONTEXT_SPAN // 2, dilation=4, groups=context)
        self.mix = CausalConv(context, context, (1, 1))
        self.later = CausalConv(context, context, (3, 1), dilation=8)
        self.out = nn.Conv2d(context, 2, 1)
        # the notes are rare: start by saying "no"
        nn.init.constant_(self.out.bias, -4.0)

    def forward(self, spectrum):
        """(batch, PLANES, time, BINS) -> logits (batch, 2, time, NOTES): sounding, starting."""
        x = stack(spectrum)
        x = F.relu(self.near1(x))
        x = F.relu(self.near2(x))
        x = F.relu(self.to_notes(x))
        x = x + F.relu(self.mix(self.along(x)))
        x = x + F.relu(self.later(x))
        return self.out(x)
