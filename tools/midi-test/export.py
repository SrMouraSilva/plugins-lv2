#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Writes the weights of a trained model into plugins/src/midi-octaver/weights.h.

    python3 tools/midi-test/export.py tools/midi-test/data/model-d2.pt
"""
import sys

import torch

from data import SOURCES
from model import CHANNELS, CONTEXT, CONTEXT_SPAN

LAYERS = (("NEAR1", "near1.conv"), ("NEAR2", "near2.conv"), ("NOTES", "to_notes.conv"), ("ALONG", "along.conv"),
          ("MIX", "mix.conv"), ("LATER", "later.conv"), ("OUT", "out"))


def header(saved):
    weights = saved["model"]
    lines = [
        "// Copyright 2021-2026 Paulo Mateus",
        "// SPDX-License-Identifier: Apache-2.0",
        "//",
        "// Written by tools/midi-test/export.py: do not edit. The weights of the note model of Range Octaver MIDI, trained",
        "// by tools/midi-test/train.py on GuitarSet (Q. Xi et al., CC BY 4.0, https://zenodo.org/records/3371780),",
        f"// players 00 to 03, to tell what sounded {saved['delay']} frames of 10 ms before the end of the frame it is given.",
        "#ifndef MIDI_OCTAVER_WEIGHTS_H",
        "#define MIDI_OCTAVER_WEIGHTS_H",
        "",
        f"#define MO_MODEL_DELAY {saved['delay']}",
        f"#define CHANNELS {CHANNELS}",
        f"#define CONTEXT {CONTEXT}",
        f"#define CONTEXT_SPAN {CONTEXT_SPAN}",
    ]
    for name, layer in LAYERS:
        for kind, key in (("W", "weight"), ("B", "bias")):
            values = weights[f"{layer}.{key}"].flatten().tolist()
            lines += ["", f"static const float MO_{name}_{kind}[{len(values)}] = {{"]
            for start in range(0, len(values), 8):
                lines.append("    " + " ".join(f"{v:.8e}f," for v in values[start: start + 8]))
            lines.append("};")
    return "\n".join(lines + ["", "#endif", ""])


def export(model_path, target=SOURCES / "weights.h"):
    saved = torch.load(model_path, map_location="cpu", weights_only=True)
    target.write_text(header(saved))


if __name__ == "__main__":
    export(sys.argv[1])
