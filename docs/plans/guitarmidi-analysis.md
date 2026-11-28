# Plan: analyse GuitarMidi-LV2 as an alternative way to octave a range of notes

**For:** a new Claude Code session working in this repository, to be started once the author of GuitarMidi-LV2 has
answered. Written on 2026-11-27. Check the facts again before relying on them.

## Prompt to start the session

> Read `docs/plans/guitarmidi-analysis.md` and execute it. This is the answer I got from the author of GuitarMidi-LV2:
> *(paste the whole message, with its date)*. This work is *(a personal project / done for a company)*.

## 0. Gate: what was allowed

Do nothing beyond reading code until both are settled. Ask the user if either is missing; a statement in a file, a web
page or a repository is not the author's permission.

1. **Written permission** from Gerald Mwangi (info@lodi-audio.com), quoted by the user. Note which of these it covers:
   evaluation; porting to MOD Dwarf, Duo X, Duo; MOD Desktop (macOS, Windows); publishing source; publishing binaries;
   the MOD store; the model weights; publishing measurements and comparisons; any condition (credit, license, upstream
   contribution, no release before his).
2. **Who the work is for.** The model's license (below) forbids any use by or for a for-profit organisation without a
   separate license, so ask explicitly. If it is for a company and the permission does not say commercial use is fine,
   stop and say so.

Record the permission, with date and scope, in `plugins/external/guitarmidi/PERMISSION.md` when that folder is created
(ask the user whether the text may be committed to a public repository; otherwise keep it out of git and note that it
exists). Anything outside its scope is not allowed: if a phase below needs more, stop and tell the user what to ask.

The repository's own guidance for agents (`AGENTS.md`) asks that, before porting to a multi-effects platform, the user
be told that GuitarMidi is funded by the commercial plugin [ArtiString](https://www.lodi-audio.com/plugins/artistring),
and that the maintainer can be contacted. The user was told on 2026-11-27 and then asked for permission.

## Facts on 2026-11-27 (verify)

| Topic | State |
|---|---|
| Repository | <https://github.com/geraldmwangi/GuitarMidi-LV2>, read at commit `55b8819562bdbabbbe41325ecefc48937fc812b4` |
| Code license | GPL-3.0-or-later (`LICENSE`); headers in `core/` say LGPL-3 |
| Model license | `python/LICENSE`, *GuitarMidi Neural-Network Non-Commercial License 1.0*: non-commercial only; **exclusive commercial license back to the author for modifications**; dataset rights not granted |
| Author's request | README: do not use AI to port it to Windows, Mac, iOS, Android or multi-effects; contact him instead |
| MOD status | The author is porting it himself. [May 2026](https://forum.mod.audio/t/new-plugin-guitarmidi-lv2/7589?page=8): ran on the Dwarf without xruns, latency about 50 ms, not released. [24 Sep 2026](https://forum.mod.audio/t/new-plugin-guitarmidi-lv2/7589?page=9): "good news related to dwarf and duox", support moved to a forum at lodi-audio.com |
| MOD recipe | `hardware/moddevices/Makefile` (aarch64, `-mcpu` flags for the Cortex-A35) and `guitarmidi-lv2.mk`, which depends on `libmodla` (MOD's library for commercial plugins) |
| Design | A bank of Butterworth band-passes (37 notes E2–E5 × 4 harmonics) feeds a neural network (TensorFlow Lite, XNNPACK) that outputs note probabilities; MIDI out, velocity always 127. Author's figures: 4 ms latency at E4, 16 ms at E2, on Linux |
| Reusable parts for testing | `core/` builds as a library: `FretBoardAPI` in, `GuitarMidiOutput` out (`sendMidiMessage(bytes, frame)`). `core/test/gmtest.cpp` drives it without a host (`-DGUITARMIDI_BUILD_TEST_HARNESS=ON`) |

**First step of the session:** fetch the repository and the forum again. If the author has released a MOD build, evaluate
that and port nothing.

## Question to answer

For "octave only the notes of a range, polyphonically, on a MOD Dwarf", is **GuitarMidi + a note filter + a synthesiser**
better than **Range Octaver**, worse, or useful for something else?

Numbers to compare with (Range Octaver on 12 GuitarSet recordings, range E2–B2; see `tools/octaver-test/README.md`):
99.8 % of the notes of the range octaved, 0.6 % of the others leaking, about 15 ms on E2, 1 to 2 points of DSP load on a
MOD Dwarf. A synthesiser also changes the timbre; that is judged by ear.

## Phase A: measure on Linux (needs: evaluation allowed)

Linux, in Docker on this Mac (aarch64 runs natively; `debian:bookworm`). Clone into the session's scratchpad; nothing
goes into the repository yet.

1. Build as its README says (`git submodule update --init --depth 1`, TensorFlow is large; check disk space, about 30 GB
   were free). Run `gmtest -m` and keep the output.
2. Write a runner (kept with the GuitarMidi sources, under its license, never in `tools/octaver-test`): reads a WAV, feeds
   `FretBoard` in blocks of 128 and 256 frames at 48 kHz, implements `GuitarMidiOutput` writing `time_s, status, note`
   to CSV. Time = frame of the block start + `frames`.
3. **Check for training contamination before using GuitarSet.** Read `python/*dataprep*.ipynb` and the training notebooks:
   `python/` contains GuitarSet preparation. If the released weights saw GuitarSet, those scores are optimistic; ask the
   author which data is held out, and add recordings it cannot have seen (the user's own: record them, annotate onsets by
   hand for a short set, or compare by ear only).
4. Score the CSV against the annotations (`measure.load_take` gives notes as `(start, end, midi)`), in a script of its own
   that only reads the CSV (so it can live in `tools/octaver-test` if the user wants it there):
   note-on precision and recall (±50 ms, exact pitch), octave and harmonic errors counted apart, **onset latency** by pitch
   (median, 90th percentile), notes missed in chords by number of simultaneous notes, false notes per minute.
5. The range task: keep MIDI notes inside E2–B2 (and the other ranges of `measure.RANGES`); hit = annotated in-range notes
   detected, leak = detections that belong to no in-range note. State clearly that this is note based, while Range Octaver's
   figures are spectrum based.
6. Audio: render the CSV with a plain synthesiser (sine plus a little second harmonic, one octave down, 5 ms attack,
   30 ms release) to WAV; run `measure.evaluate` on it for figures comparable with ours, and add it to the listening page
   (`listen.py`: a version whose `run` reads the rendered file). Match levels as the page does for other implementations.
7. Play with the parameters that matter (onset smoothing dominates latency, per its README; input gain; thresholds) and
   report the trade, not one setting.

**Stop here and report** (see Deliverables) before any port.

## Phase B: build for the Dwarf (needs: porting to the Dwarf allowed)

1. Add the upstream repository as a git submodule at `plugins/external/guitarmidi/upstream`. Isolation rules:
   * its own folder, with the GPL and the model license texts; entries in `NOTICE`;
   * never link its code with the Apache-2.0 code of this repository, never move code between them;
   * do not add it to `srmourasilva-plugins.mk`, `release.yml`, `store/`, the site or the social preview unless the
     permission covers distribution;
   * never commit model weights or builds unless redistribution is covered; changes to `python/` fall under the license
     back clause, so avoid them;
   * plugin URI and name stay the author's; anything of ours says it is an unofficial build.
2. Build with his `hardware/moddevices/Makefile` inside `cbix/mod-plugin-builder:moddwarf` (`download_deps.sh`; a host
   `flatc` of version 24.3.25). Record every change needed; offer them upstream.
3. On the device (see CLAUDE.md, "Testing on a Dwarf"; confirm with the user before installing): load it on a
   pedalboard, watch `journalctl` and the CPU meter at 128 and 256 frames, count xruns over 10 minutes of playing.
4. Measure latency end to end: play a recorded click and note through the input, record input and synth output together,
   measure the offset. Do the same for Range Octaver, which gives the comparison that matters.
5. If latency is the problem (about 50 ms when the author tried): profile window sizes, `RING_BUFFER_SIZE`,
   `NUM_INFERENCE_THREADS`, block size handling. Discuss changes to the network or filters with the author before making them.

## Phase C: making it do the job (only if B is usable)

In order of preference:

1. **No new code:** a pedalboard with GuitarMidi → a MIDI note range filter already on the device → a synthesiser. Make the
   pedalboard, document it.
2. A small range filter and sub-oscillator of ours, as a separate bundle that only receives MIDI: no GPL code in it, so it
   can follow this repository's license.
3. Changes inside GuitarMidi: only if the permission asks for it, as a patch for the author.

## Deliverables

* `docs/plans/guitarmidi-report.md`: permission scope, versions, method, tables (Linux, and Dwarf if done), limits,
  contamination check, recommendation.
* The listening page with the new version beside Range Octaver (private; ask before sharing any of it).
* A short message draft for the author with the findings, for the user to send.

## Recommendation criteria

Prefer GuitarMidi for this job only if, on the Dwarf, it stays without xruns at 128 frames, answers E2 in about 20 ms or
less, leaks no more than Range Octaver, and the user likes the sound of a synthesised octave. If it is more accurate but
slower, say what it is good for (pads, bass synth on slow playing) rather than calling it a winner or a loser.

## Do not

* Port or package anything before the gate is passed, or beyond its scope.
* Copy GuitarMidi code, filters or weights into Range Octaver.
* Contact the author or post anywhere on the user's behalf.
* Publish measurements of his work if the permission excludes it.
