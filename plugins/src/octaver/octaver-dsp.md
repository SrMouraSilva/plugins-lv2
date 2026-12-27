# `octaver-dsp`: technical documentation

The signal processing of **Range Octaver**: a polyphonic octaver that only octaves the notes of a chosen range.
Files: `octaver-dsp.h` (interface), `octaver-dsp.c` (processing; C99, only libm). The LV2 plugin around it is
[`../range-octaver.c`](../range-octaver.c). Tests, measurements and the comparison with other approaches are in
[`tools/octaver-test`](../../../tools/octaver-test/README.md).

Contents: [Provenance](#provenance) · [Interface](#interface) · [Signal flow](#signal-flow) ·
[The bank](#1-the-filter-bank) · [Octaves](#2-octaves-by-phase-scaling) · [Range](#3-hearing-only-the-notes-of-the-range) ·
[Lowest note](#4-lowest-note-only) · [Signs](#5-keeping-neighbouring-bands-in-step) · [Vintage](#6-vintage-frequency-division) ·
[Tuning](#tuning-and-the-latency-trade-off) · [Real time](#real-time-behaviour) ·
[Pitfalls](#pitfalls-found-while-building-it) · [Limits](#limits-and-ideas)

## Provenance

What is borrowed, from where, and how.

| Source | What was taken | How it is used here |
|---|---|---|
| E. Thuillier, *Real-time polyphonic octave doubling for the guitar*, MSc thesis, Aalto University, 2016 ([record](https://aaltodoc.aalto.fi/items/6fd2cfc9-db61-4b0a-b11f-ea8c2925509f)) | The technique called ERB-PS2: split the signal into narrow bands with an analytic (complex) filter bank and double the instantaneous phase of each | The core of the plugin, extended to octaves down. **The thesis itself was not read** while writing this (the repository refused automated access): the technique is known here from its published abstract and from the project below, which cites it |
| [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), Steven Schulteis, MIT | Its source was **read before this code was written**. Ideas that come from it: a bank of narrow complex filters run at a decimated rate; the scaling `out = y · (y/\|y\|)^(g−1)` for g = 2, ½ and ¼; keeping the half phase continuous by flipping a sign when a band crosses the negative real axis (real part negative and imaginary part changing sign); `(a² − b²)/\|y\|` for the octave above | Reimplemented in C. No source file or block of code was copied. The filters, the band layout, the rate conversion, the half-angle computation and everything about ranges are different (see below). The mode *Original* of *Light Terrarium Poly Octave*, in this repository, is a separate, faithful port of that project |
| R. Bristow-Johnson, [Audio EQ Cookbook](https://webaudio.github.io/Audio-EQ-Cookbook/audio-eq-cookbook.html) | The low-pass biquad formulas | Rate conversion filters (here) and the tone control (plugin) |
| Boss [OC-3 / OC-5](https://www.boss.info/US/products/oc-5) owner's manual | The *behaviour* wanted: in poly mode a RANGE control that limits the effect to the low notes, down to only the lowest note of a chord; the octave leaving by its own output when two cables are used | A design goal. Nothing technical about the pedals is known or copied. Here both ends of the range are set, in notes |
| Classic analog octave pedals | Octave down by turning every other cycle of the signal upside down | *Vintage* mode |
| [The MOD forum thread](https://forum.mod.audio/t/alternative-for-boss-oc5-oc3-select-range-to-octave/6821) | The request, and the suggestions to filter (crossover, impulse response) before an octaver | The suggestions were measured as baselines |

Not used: [GuitarMidi-LV2](https://github.com/geraldmwangi/GuitarMidi-LV2) (its approach was studied; see
[the analysis plan](../../../docs/plans/guitarmidi-analysis.md)). No third-party code is linked into the plugin.

Original to this code, as far as is known here: weighing each band by the **frequency it measures** to select notes;
following the lowest note on those estimates; aligning the signs of neighbouring bands; taking the filters' phase out of
the octave above; the half-angle form that survives rounding near angle zero.

## Interface

```c
Octaver *octaver_new(double sample_rate, const OctaverTuning *tuning);   // NULL tuning: defaults
void octaver_process(Octaver *, const OctaverSettings *, const float *in, float *out, uint32_t samples);
int  octaver_lowest_note(const Octaver *);                                // MIDI note, 0: none
void octaver_reset(Octaver *);
void octaver_free(Octaver *);
```

`out` receives only the octave voices (mixing with the direct sound is the caller's). It may be the same buffer as `in`.
Any block size, including 1; the results do not depend on it, except for the ramp of voice levels along a block.
`OctaverSettings`: `range_low`, `range_high` (MIDI notes, inclusive, in either order), `lowest_only`, `vintage`, and the
linear gains `down2`, `down1`, `up1`.

## Signal flow

```
in ─► clean ─► low-pass 1.9 kHz ─► every Dth sample (≈ 9600 Hz)
                                        │
                                        ▼
                        ┌── bank of complex band-passes (≈ 100 bands) ──┐
                        │        y_k (complex), per sample              │
                        │            │               │                  │
                        │   half / quarter phase   double phase         │
                        │            │               │                  │
                        │      Σ g_k · re(z_k)   Σ g_k · re(z_k)        │      every 16 samples (1.7 ms):
                        │            │               │                  │◄──── frequency and power of each band,
                        │   [vintage: divider on Σ g_k · re(y_k)]       │      lowest note, gains g_k, signs
                        └────────────┬───────────────┬──────────────────┘
                                     ▼               ▼
                              voice gains, sum ─► zero stuffing ×D ─► low-pass 3.2 kHz ─► out
```

`D = round(sample_rate / 9600)` (5 at 48 kHz, giving exactly 9600 Hz; 5 at 44.1 kHz, giving 8820 Hz; 10 at 96 kHz).
Both rate conversion filters are 8th order Butterworth, four biquads, at the full rate. They are IIR on purpose: their
delay is a fraction of a millisecond, and the phase of an octave voice does not matter.

## 1. The filter bank

Band `k` has centre `f_k`, from 29 Hz upwards, with `f_{k+1} = f_k + s_k`:

* spacing `s_k = max(5 Hz, 0.030 · f_k)`, up to 1400 Hz (100 bands);
* −3 dB width `B_k = max(10 Hz, 0.070 · f_k)`.

Each band is `N = 2` identical **complex one-pole** filters in series:

```
s[n] = p · s[n−1] + (1 − r) · x[n]          p = r · e^{jω_k},   ω_k = 2π f_k / fs
r = exp(−π · B_k · w / fs)                  w = 1 / sqrt(2^{1/N} − 1)
```

(`w` widens each stage so that the cascade has the width asked for.) A real sinusoid of amplitude A comes out as a
complex one of amplitude A/2 near its frequency, and strongly attenuated at its negative image, so `y_k` is close to
analytic: magnitude and phase are available at every sample. One pole needs 4 multiplications and behaves well in single
precision even when very narrow, where a biquad would not.

State is stored as one array per quantity (structure of arrays), so the loops vectorise (NEON, SSE) with
`-O3 -ffast-math`.

The sum of the weighted bands does not have unit gain. At start-up `sum_level` computes the response of the weighted sum
for test sinusoids from 70 to 700 Hz, with the phase scaled as each voice scales it, and the average normalises each voice.

## 2. Octaves by phase scaling

With `y = m · e^{jθ}`, the voice is `z = m · e^{jgθ}`, and its real part is the sound: `g = ½` (−1), `¼` (−2), `2` (+1).

**Half angle** without trigonometry. For `a = Re y`, `b = Im y`:

```
large = sqrt(m (m + |a|) / 2)          small = m |b| / (2 · large)
Re = a ≥ 0 ? large : small             Im = sign(b) · (a ≥ 0 ? small : large)
```

The textbook form `Im = sign(b) · sqrt(m (m − a) / 2)` loses all precision near θ = 0 (see
[Pitfalls](#pitfalls-found-while-building-it)).

`θ` jumps from π to −π on the negative real axis, so `θ/2` would jump by π: each band keeps a sign `σ = ±1` that flips
when `a < 0` and `b` changes sign, which keeps `σ · z` continuous. The quarter voice applies the same step to the half
voice, with a sign of its own.

**Double angle:** `m · e^{j2θ} = (a² − b² + j·2ab) / m`; no sign to track. A band adds a phase `φ_k(f)` of its own, and
doubling it makes neighbours drift apart, so it is removed: with `D = 1 − p·e^{−jω}` (ω the measured frequency, taken as
the unit vector of the averaged rotation), the output is multiplied by `(D/|D|)^{2N}`. With this the +1 voice went from
±3.6 dB of ripple over the neck to ±0.7 dB.

## 3. Hearing only the notes of the range

Every band keeps two averages (time constant 12 ms), updated each control block:

* `T_k = ⟨ y[n] · conj(y[n−1]) ⟩`: its angle is the **instantaneous frequency** of what the band is passing,
  `f̂_k = arg(T_k) · fs / 2π`;
* `P_k = ⟨ |y|² ⟩`: its power.

A band's gain target is

```
g_k = own(|f̂_k − f_k| / s_k) · range(note(f̂_k)) · lowest(...)
own(d)   = clamp((3 − d) / 1.5, 0, 1)                     only bands near the partial they carry
range(n) = ramps from 0 at lo − 0.60 to 1 at lo − 0.30 semitones, and the mirror above hi
```

`own` keeps few, well placed bands per partial. `range` works on the **measured** frequency, not on the band's centre:
a loud note outside the range that leaks into a band inside the range is measured as what it is and muted. That is the
difference to a filter in front of an octaver, whose slopes pass it. Gains move to their targets with 2 ms attack and
15 ms release, interpolated per sample.

Only the bands within reach of the range are computed (`choose_bands`); a band that is still audible when the range
jumps stays until it has faded, so a preset change does not click.

## 4. Lowest note only

`follow_lowest` takes the bands that are local maxima of `P_k` (±2 bands), louder than −22 dB relative to the loudest
band and than −62 dBFS, whose measured frequency is close to their centre and inside the range; the first (lowest) one
is the candidate. A **lower** note is adopted after 5 control blocks (about 8 ms); a higher one only after the followed
note has been missing for 18 blocks (30 ms). While present, the followed frequency tracks bends. Bands then pass only
within about a semitone of it. It also drives the `lowest_note` output of the plugin (in both modes).

## 5. Keeping neighbouring bands in step

Each band chooses its sign from its own history, so two bands carrying the same partial may end up with half-phase
outputs in opposition and cancel. `align_signs` compares each pair of neighbours that measure the same frequency and
whose inputs are in phase: if their octaves are persistently opposed, the **weaker** one flips. Without it the level
varied by **8.5 dB** over the neck, low notes took **70 ms** to appear and only 73 % of the notes of a range came out.

## 6. Vintage: frequency division

The real part of the weighted sum of the bands (that is, the signal of the range, already cleaned of the other notes)
goes to a comparator with a hysteresis of 35 % of a decaying peak. It is armed on the way down and flips on the next
upward zero crossing, where turning the signal over makes no step: `x · (±1)`. A second flip-flop divides again for −2.
The result holds 85 % of its level at half the frequency and odd harmonics of it (60 % at 3/2), which is its character.
One note at a time, by nature. The +1 voice stays polyphonic. Switching modes crossfades in 5 ms.

## Tuning and the latency trade-off

All values are in `OctaverTuning` (`octaver_default_tuning`) and were chosen by sweeping them against real recordings and
pure tones. The measurements below were made on an earlier revision, one value at a time, so they show **directions**,
not the final figures ("delay": median time until a pure tone's octave reaches half its level; "leak": notes outside the
range that came out).

| Change from the values of that moment (12 Hz / 0.07, 2 stages) | delay | leak |
|---|---|---|
| none | 14.5 ms | 3.5 % |
| bands narrower (8 Hz / 0.05) | 18.4 ms | 1.9 % |
| bands wider (18 Hz / 0.07) | 12.2 ms | 6.7 % |
| much wider (24 Hz / 0.14) | 10.5 ms | 8.9 % |
| 1 stage per band | 10.5 ms | 9.4 % |
| 3 stages | 20.8 ms | 2.0 % |

Separating close notes needs a long look at them: this is the trade, and the first place to look for a lower latency
mode. Final defaults: leak 2.1 %, hit 99.4 % on 12 recordings; delay about 17 ms at E1, 15 ms at E2, 10 ms at E4.

## Real-time behaviour

* No allocation, locks or system calls after `octaver_new`.
* Cost per bank sample is proportional to the bands in reach of the range; unused voices are not computed. About 1 % of an
  Apple M-series core for the whole neck, 0.44 % for E2–B2; on a MOD Dwarf 1 to 2 points of DSP load (see the tests'
  README).
* A tiny constant is added in the recursive filters against denormals.
* Input that is not a number, infinite or beyond ±65536 is replaced by 0 before it reaches a filter. The test reads the
  bits, because `-ffast-math` lets the compiler assume such values do not exist.

## Pitfalls found while building it

* **A sign lost once a second.** With `Im = sqrt(m(m − a)/2)`, `m − a` rounds to 0 when θ is within about 0.0003 rad of
  zero. The next stage looks at the sign of `Im` to know when to flip, so a flip was missed whenever a sample landed
  there: −2 octaves dropped by up to 13 dB for half a second at some notes. Notes shorter than a second hid it; the test
  with 8 s notes keeps it away.
* **The divider that never flipped.** Testing "above the threshold" before "crossing zero" disarmed it on high notes,
  where one sample jumps from below zero to above the threshold.
* **Not a number on the Dwarf only.** With `-ffast-math`, GCC makes the processor take denormals as zero. A magnitude
  floor of 1e-20 squared to zero in the half angle, and 0/0 followed: the whole output was NaN on the aarch64 build,
  while every test passed on x86 and on a Mac. The floor is now 1e-15, and `tools/octaver-test/test_dwarf_binaries.sh`
  runs the tests on the binaries that are shipped.
* **Clicks on a range jump**, from dropping bands that were still sounding.
* A test of third-party code (terrarium-poly-octave built for a computer) showed its filters blowing up when compiled
  with `-ffast-math` by a host compiler. Do not assume that DSP code tolerates it: measure.

## Limits and ideas

* Two partials closer than a band are measured as their power-weighted mean.
* A narrow range octaves only the harmonics inside it, so the octave tends to a sine. An option could add the harmonics of
  the selected notes (it needs a decision about which note each partial belongs to).
* *Lowest note only* can pass over a very soft bass note in favour of a louder one.
* A mode that removes the selected notes from the direct sound ("drop" instead of "add") would need a reconstruction of
  the range good enough to subtract.
* Low latency mode: wider or fewer-stage bands, perhaps only for the upper bands; measure with `tools/octaver-test`.

## The range at its own pitch

`octaver_process_split` also gives the notes of the range as played (Range Out of *Range Octaver MIDI*; Range Octaver does not
use it). `octaver_with_range` gets it ready. Two ways, chosen by `OctaverSettings.heavy`:

* **normal**: the bands are heard or muted as for the octaves, plus those that carry a harmonic of a note of the range, and are
  added with the phase each one adds at its measured frequency taken out;
* **heavy** ([`note-filter.c`](note-filter.c)): fixed weights fitted at start-up add the bands up to the input 6 ms late, and each
  band goes through a filter over its present and its past (three taps, 5 ms apart), computed from the harmonics of the likely notes.

Design and measurements: [`tools/midi-test`](../../../tools/midi-test/README.md), sections 2.1 and 5.3.
