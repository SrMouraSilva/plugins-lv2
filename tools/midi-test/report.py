#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""The tables of README.md, from results/scores.json and results/separation.json.

    python3 tools/midi-test/report.py
"""
import json

from evaluate import RESULTS

NAMES = {
    "net-d0": "our model, asked at once", "net-d2": "our model, 20 ms later", "net-d5": "our model, 50 ms later",
    "dsp": "harmonic sum (no network)", "bp-offline": "basic-pitch offline (not real time)",
    **{f"bp-live-{l}": f"basic-pitch live, {l} ms" for l in (23, 46, 93, 186, 372, 743)},
}
ORDER = list(NAMES)
SPLITS = {"idmt": "IDMT-SMT-Guitar, subsets 2 and 3 (nobody learnt from it)",
          "guitarset": "GuitarSet, player 05 (basic-pitch learnt from GuitarSet)"}


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


def ms(value):
    return "–" if value is None else f"{value:.0f} ms"


def main():
    scores = json.loads((RESULTS / "scores.json").read_text())
    for split, title in SPLITS.items():
        if split not in scores:
            continue
        found = scores[split]
        notes = next(iter(found.values()))["notes"]
        print(f"\n### Notes: {title}, {notes} notes\n")
        rows = []
        for system in [s for s in ORDER if s in found]:
            r = found[system]
            rows.append([NAMES[system], f"{r['found']:.2f}", f"{r['in_time']:.2f}", f"{r['on_time']:.2f}",
                         f"{r['frame']:.2f}", ms(r["latency_ms"]), ms(r["latency_p90_ms"]),
                         f"{100 * r['range_hit']:.0f} %", f"{100 * r['range_false']:.0f} %"])
        print(table(["system", "F1, 1 s", "F1, 100 ms", "F1, ±50 ms", "frame F1", "latency", "90 % within",
                     "range found", "range wrong"], rows))
    separation = RESULTS / "separation.json"
    if not separation.exists():
        return
    separation = json.loads(separation.read_text())
    for part, keys, header in (
            ("mixtures", ("si_sdr", "rest", "kept", "delay_ms"), ["SI-SDR", "rest", "kept", "delay"]),
            ("recordings", ("hit", "false", "clean"), ["hit", "false", "clean"])):
        for range_name, methods in separation.get(part, {}).items():
            print(f"\n### Separation, {part}, range {range_name}\n")
            print(table(["method", *header],
                        [[name, *[f"{values[k]:.1f}" for k in keys]] for name, values in methods.items()]))


if __name__ == "__main__":
    main()
