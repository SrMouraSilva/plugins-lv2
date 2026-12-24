#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""The listening bench of Range Octaver (tools/octaver-test/listen.py) with Range Octaver MIDI in it: the range it
separates, its octaves, and the MIDI notes of several systems, basic-pitch among them, all played by the same simple
synthesizer at the moment each one would send them.

    python3 tools/midi-test/listen.py [--strings pt.json]      # tools/octaver-test/data/listen/index.html

The excerpts are the same pieces as in that page, played by the player the detector never heard (05 of GuitarSet). The
plugins must be built (cd plugins && make build-range-octaver build-range-octaver-midi), and evaluate.py must have run
(activations of every system, tune, score).
"""
import json
import sys

import numpy as np

import data
import evaluate
from data import HERE, RATE
from host import Plugin

sys.path.insert(0, str(HERE.parent / "octaver-test"))
# (this file is also called listen.py: the other one is loaded by its path)
import importlib.util  # noqa: E402

import measure  # noqa: E402

_spec = importlib.util.spec_from_file_location("octaver_listen", HERE.parent / "octaver-test" / "listen.py")
bench = importlib.util.module_from_spec(_spec)
sys.modules["octaver_listen"] = bench
_spec.loader.exec_module(bench)

RANGE = evaluate.RANGE                # E2 to B2
MODEL = "net-d2"                      # the system of evaluate.py that is in the plugin
# the pieces of the page, by the player the detector never heard: take -> kind (its label in the strings)
TAKES = {"05_BN2-131-B_comp": "bossa-autumn", "05_BN3-154-E_comp": "bossa-canon", "05_SS1-68-E_comp": "finger-blues",
         "05_SS3-98-C_comp": "finger-canon", "05_Rock1-130-A_comp": "blues-rock", "05_Jazz1-130-D_comp": "blues-jazz",
         "05_Rock1-130-A_solo": "blues-solo", "05_Funk2-119-G_comp": "funk"}
# id: group of the page, the range it is about, where its sound belongs as ratios of the notes
VERSIONS = {
    "rom-range": ("midi", RANGE, [1.0]), "rom-deaf": ("midi", RANGE, [1.0]), "rom-oct": ("midi", RANGE, [0.5]),
    "midi-ref": ("notes", (28, 88), [1.0]), "midi-ours": ("notes", (28, 88), [1.0]),
    "midi-dsp": ("notes", (28, 88), [1.0]), "midi-bp46": ("notes", (28, 88), [1.0]),
    "midi-bp372": ("notes", (28, 88), [1.0]), "midi-bpoff": ("notes", (28, 88), [1.0]),
}
SYSTEMS = {"midi-ours": MODEL, "midi-dsp": "dsp", "midi-bp46": "bp-live-46", "midi-bp372": "bp-live-372",
           "midi-bpoff": "bp-offline"}


def synth(notes, length):
    """Plain tones for notes (on, off, pitch): what a synthesizer fed with these notes would roughly play."""
    out = np.zeros(length, np.float32)
    for start, end, pitch in notes:
        a, b = int(start * RATE), min(int(max(end, start + 0.04) * RATE), length)
        if b <= a:
            continue
        t = np.arange(min(b - a + int(0.03 * RATE), length - a)) / RATE
        f = float(measure.hz(round(pitch)))
        tone = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t) + 0.15 * np.sin(6 * np.pi * f * t)
        envelope = np.minimum(1, t / 0.004) * (0.35 + 0.65 * np.exp(-3 * t)) * np.clip((len(t) / RATE - t) / 0.03, 0, 1)
        out[a: a + len(t)] += (0.09 * tone * envelope).astype(np.float32)
    return out


def notes_of_midi(plugin):
    notes, open_notes = [], {}
    for time, status, note, _ in plugin.midi:
        if status & 0xF0 == 0x90:
            open_notes[note] = time / RATE
        else:
            notes.append((open_notes.pop(note), time / RATE, note))
    return sorted(notes)


def main():
    takes = {t.name: t for t in data.guitarset((data.TEST_PLAYER,))}
    settings = json.loads((evaluate.RESULTS / "settings.json").read_text())

    def load(name):
        return measure.Take(name, takes[name].audio(), takes[name].notes)

    def audio(take):
        controls = dict(range_low=RANGE[0], range_high=RANGE[1], direct_level=-60, worker=1)
        heard = Plugin(midi_notes=2, **controls)
        out = {}
        _, out["rom-oct"], out["rom-range"] = heard.run(take.audio)
        out["rom-deaf"] = Plugin(detection=0, midi_notes=0, **controls).run(take.audio)[2]
        length = len(take.audio)
        out["midi-ref"] = synth(take.notes, length)
        # what the plugin sends, from the built plugin itself
        out["midi-ours"] = synth(notes_of_midi(heard), length)
        source = takes[take.name]
        for key in ("midi-dsp", "midi-bp46", "midi-bp372"):
            system = SYSTEMS[key]
            out[key] = synth(evaluate.decode(settings[system], *evaluate.load(system, source)), length)
        offline = np.load(evaluate.cache_path("bp-offline", source))["notes"]
        out["midi-bpoff"] = synth([tuple(n) for n in offline], length)
        return out

    measured = json.loads((evaluate.RESULTS / "scores.json").read_text())["idmt"]
    rows = []
    for key, system in SYSTEMS.items():
        m = measured[system]
        delay = "–" if m["latency_ms"] is None else f"{m['latency_ms']:.0f} ms"
        rows.append([key, f"{100 * m['recall']:.0f} %", f"{100 * (1 - m['precision']):.0f} %", f"{m['found']:.2f}",
                     f"{m['in_time']:.2f}", delay])
    extra = {
        "takes": TAKES, "load": load, "audio": audio,
        "versions": [dict(id=k, group=g, range=r, lowest=False, ratios=ratios) for k, (g, r, ratios) in VERSIONS.items()],
        "strings": json.loads((HERE / "listen_strings.json").read_text()),
        "groups": ["dry", "ours", "midi", "notes", "thread", "plain"],
        "tables": [{"title": "midiTitle", "note": "midiNote",
                    "header": ["scoreVersion", "midiFound", "midiWrong", "midiAny", "midiInTime", "midiDelay"],
                    "rows": rows}],
    }
    bench.main(extra, __doc__)


if __name__ == "__main__":
    main()
