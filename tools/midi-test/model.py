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


# where the harmonics 2 to 8 of a note are, in semitones, and the notes it may be a harmonic of
PARTIALS = (0, 12, 19, 24, 28, 31, 34, 36, -12, -19, -24, -28, -31, -34, -36)


class HarmonicMix(nn.Module):
    """The channels of a note mixed with those at its harmonics and at the notes it may be a harmonic of, in the same frame
    (the harmonic convolution of Ou et al., "Harmonica", 2026)."""
    def __init__(self, channels):
        super().__init__()
        self.conv = nn.Conv2d(channels * len(PARTIALS), channels, 1)

    def forward(self, x):
        edge = max(PARTIALS)
        padded = F.pad(x, (edge, edge))
        # one harmonic at a time: all of them side by side do not fit in memory with the channels of the teacher
        weights = self.conv.weight.chunk(len(PARTIALS), dim=1)
        out = self.conv.bias.view(1, -1, 1, 1)
        for p, weight in zip(PARTIALS, weights):
            out = out + F.conv2d(padded[..., edge + p: edge + p + NOTES], weight)
        return out


class NoteMemory(nn.Module):
    """A small recurrent memory for each note, the same weights for all of them."""
    def __init__(self, channels, hidden):
        super().__init__()
        self.gru = nn.GRU(channels, hidden, batch_first=True)
        self.back = nn.Linear(hidden, channels)

    def forward(self, x):
        b, c, t, n = x.shape
        y, _ = self.gru(x.permute(0, 3, 2, 1).reshape(b * n, t, c))
        return self.back(y).reshape(b, n, t, c).permute(0, 3, 2, 1)


KINDS = ("conv", "harmonic", "memory", "harmonic-memory")
HIDDEN = 16


class NoteModel(nn.Module):
    def __init__(self, channels=CHANNELS, context=CONTEXT, kind="conv"):
        super().__init__()
        self.kind = kind
        inputs = PLANES * len(HARMONICS)
        self.near1 = CausalConv(inputs, channels, (3, 5), pad=2)
        if "harmonic" in kind:
            # cheaper, to pay for the harmonic layer: channel by channel, then mixed
            self.near2 = nn.Sequential(CausalConv(channels, channels, (3, 5), pad=2, dilation=2, groups=channels),
                                       nn.Conv2d(channels, channels, 1))
            self.partials = HarmonicMix(context)
        else:
            self.near2 = CausalConv(channels, channels, (3, 5), pad=2, dilation=2)
        self.to_notes = CausalConv(channels, context, (3, 3), stride=PER_SEMITONE)
        # along the pitch, an octave each way, channel by channel; then the channels are mixed
        self.along = CausalConv(context, context, (2, CONTEXT_SPAN), pad=CONTEXT_SPAN // 2, dilation=4, groups=context)
        self.mix = CausalConv(context, context, (1, 1))
        self.later = NoteMemory(context, HIDDEN) if "memory" in kind else CausalConv(context, context, (3, 1), dilation=8)
        self.out = nn.Conv2d(context, 2, 1)
        # the notes are rare: start by saying "no"
        nn.init.constant_(self.out.bias, -4.0)

    def forward(self, spectrum):
        """(batch, PLANES, time, BINS) -> logits (batch, 2, time, NOTES): sounding, starting."""
        x = stack(spectrum)
        x = F.relu(self.near1(x))
        x = F.relu(self.near2(x))
        x = F.relu(self.to_notes(x))
        if "harmonic" in self.kind:
            x = x + F.relu(self.partials(x))
        x = x + F.relu(self.mix(self.along(x)))
        x = x + F.relu(self.later(x))
        return self.out(x)


class Teacher(nn.Module):
    """A larger model that hears what comes after each frame too: not for the plugin, only to see how much better the notes
    could be told from the same spectrum and, if they are, to teach the small one."""
    def __init__(self, front=16, channels=48, blocks=3):
        super().__init__()
        inputs = PLANES * len(HARMONICS)
        norm = lambda c: nn.GroupNorm(4, c)
        self.front = nn.Sequential(nn.Conv2d(inputs, front, 5, padding=2), norm(front), nn.ReLU(),
                                   nn.Conv2d(front, front, 5, padding=2), norm(front), nn.ReLU(),
                                   nn.Conv2d(front, channels, (3, 3), stride=(1, PER_SEMITONE), padding=(1, 0)))
        self.partials = nn.ModuleList(nn.Sequential(HarmonicMix(channels), norm(channels), nn.ReLU()) for _ in range(blocks))
        self.rest = nn.ModuleList(nn.Sequential(
            nn.Conv2d(channels, channels, 3, padding=(2 ** b, 1), dilation=(2 ** b, 1)), norm(channels), nn.ReLU(),
            nn.Conv2d(channels, channels, 3, padding=1), norm(channels)) for b in range(blocks))
        self.memory = nn.GRU(channels, 48, batch_first=True, bidirectional=True)
        self.out = nn.Linear(96, 2)
        nn.init.constant_(self.out.bias, -4.0)

    def forward(self, spectrum):
        x = self.front(stack(spectrum))
        for partials, rest in zip(self.partials, self.rest):
            x = x + partials(x)
            x = F.relu(x + rest(x))
        b, c, t, n = x.shape
        y, _ = self.memory(x.permute(0, 3, 2, 1).reshape(b * n, t, c))
        return self.out(y).reshape(b, n, t, 2).permute(0, 3, 2, 1)


def load_model(path):
    saved = torch.load(path, map_location="cpu", weights_only=True)
    kind = saved.get("kind", "conv")
    model = Teacher() if kind == "teacher" else NoteModel(kind=kind)
    model.load_state_dict(saved["model"])
    return model.eval()
