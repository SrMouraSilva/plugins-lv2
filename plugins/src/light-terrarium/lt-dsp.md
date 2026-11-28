# `lt-dsp`: Light Terrarium Poly Octave

The processing of the modes **Optimized**, **Fast** and **Fastest** of **Light Terrarium Poly Octave**
([README](./README.md); the mode **Original** is the project's own code, `lt-original.cpp`). Files: `lt-dsp.h`,
`lt-dsp.c` (C99, only libm), `lt-filters.h` (the rate conversion filters). The LV2 plugin around it is
[`../light-terrarium-poly-octave.c`](../light-terrarium-poly-octave.c); the tests are
[`tools/octaver-test/test_light_terrarium.py`](../../../tools/octaver-test/test_light_terrarium.py) (`--table` prints the
measurements below).

## Provenance

The algorithm, the layout of the bank, the scaling of the phase, the fast square root and the rate conversion filters are
those of [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave) (MIT, Steven Schulteis), rewritten in C.

## Signal flow

```
in ─► FIR, 48 kHz to 8 kHz ─► N complex band-passes ─► phase × ½, ¼, 2 ─► Σ by voice × level ─► FIR, 8 to 48 kHz ─► two shelves
```

## Where the processor time went, and what saves it

| Change | Effect on the sound |
|---|---|
| Four bands at a time with the compiler's vector extensions (NEON, SSE) | none beyond rounding |
| A block of up to 32 bank samples per group of bands, its state in registers | none |
| A voice whose knob is at the minimum is not computed; nothing runs when the plugin is off | a knob at the minimum is silent (in the project it leaks at about −76 dB) |
| Fewer bands (Fast and Fastest) | see below |

### Measured on a MOD Dwarf

Share of one of its four Cortex-A35 cores (1.3 GHz), the time of `run()` alone on 15 s of chords and guitar in blocks of
128, the best of 7 runs; the build of its toolchain (GCC 7.5):

| % of a core (times cheaper than Original) | Original | Optimized | Fast | Fastest |
|---|---|---|---|---|
| all four knobs up | 16.6 | 6.0 (2.8×) | 4.5 (3.7×) | 3.6 (4.7×) |
| the defaults (Dry, Down 1) | 16.6 | 3.8 (4.4×) | 3.0 (5.6×) | 2.4 (6.8×) |
| Dry, Up 1 | 16.6 | 2.8 (5.9×) | 2.3 (7.2×) | 2.0 (8.3×) |
| bypassed | 16.6 | 0.08 | 0.07 | 0.07 |

The worst single block took at most 7.6 % of its time in the rewritten modes (19.5 % in Original). In the host of the
Dwarf, adding the plugin raised the reported DSP load by about 10 points in Original and 1.5 in the others, with no input
connected.

**A computer is not a guide here.** The same binaries on an Apple M-series processor showed the three rewritten modes
costing about the same (the rate conversion and the shelves being most of the cost); on the Dwarf's in-order processor
fewer bands do save time. Part of the difference to Original is the build: it is compiled without `-ffast-math`.

## The modes

| Mode | Bands | Rate conversion |
|---|---|---|
| Optimized | 80 | the project's |
| Fast | 56 | short |
| Fastest | 40 | short |

Measured on notes E2 to E5 with five partials, one voice at a time ("delay": median time until the voice reaches half its
level; "close": share of the energy of seven pairs and chords of close notes that is where their octaves belong).

| | delay −1 / −2 / +1 | close −1 / −2 / +1 | 6 recordings, −1: clean |
|---|---|---|---|
| Optimized | 22.5 / 19.5 / 45.0 ms | 96 / 99 / 94 % | 93.0 % |
| Fast | 13.8 / 12.9 / 32.3 ms | 97 / 98 / 94 % | 92.7 % |
| Fastest | 10.5 / 11.8 / 23.7 ms | 96 / 97 / 85 % | 92.3 % |

The level of every voice is within 0.1 dB across the modes, so no make-up gain is used.

### Where the delay comes from

1. **The width of the bands.** The bands are narrow, about the spacing of their centres, and a narrow filter answers
   slowly. This is most of the delay.
2. **The rate conversion**, about 4 ms in the project: its four FIR filters have linear phase (about 2.5 ms of delay) and
   are read some samples back in their buffers (11, 1, 7 and 5 samples at their rates, about 1.5 ms). Modes 1 and 2 read
   the newest samples and use **minimum phase** filters of the same magnitude response (0.7 ms). Alone, with the 80 bands,
   this saves about 3.5 ms at no cost. A test holds the responses within 0.1 dB of the linear ones in the pass band.

### Fewer bands rather than wider ones

Both make each band wider in hertz, so both answer sooner; only one keeps the sound:

| (short filters) | delay −1 / +1 | level +1 | close +1 | processor |
|---|---|---|---|---|
| 80 bands, 1.5× as wide | 13.7 / 42.5 ms | −5.8 dB | 83 % | as 80 bands |
| 56 bands, as wide as their spacing | 13.8 / 32.3 ms | 0 dB | 94 % | a little less in the bank |

Bands that overlap more than the project's have phases that spread apart once doubled, and cancel in the voice up (the
level also rises in the voices down, by 4 dB). Fewer bands over the same 60 to 1685 Hz, each as wide as they are far
apart, keep the overlap. Fewer still go on shortening the delay but blur close notes: with 32 bands the +1 voice has
76 % on the close notes, with 24, 59 %.

## Notes

* **The voice up has a constant offset** after a note starts (about 16 dB below the voice), in the project too: the pedal's
  output is AC coupled. It is kept in every mode; the measurements filter it out.
* The signs of the octaves down depend on every sample since the start, so two builds are not equal sample by sample on
  long recordings (see the port's tests). Short clean chords are: "Optimized" is held to the project within 0.4 % of the peak.
* Built with `-ffast-math` (it is what lets GCC use NEON for float vectors on 32 bit ARM) but **without reassociation**
  (`-fno-associative-math`). With it, GCC 7.5 of the Dwarf rounded the iterations of the single-voice loops in different
  ways, so the sound depended on the host's block size: harmless to the ear (about −70 dB, and the sign changes of the
  octaves down that the project shows between its own builds), but not reproducible. Found by the tests on the Dwarf's
  binaries; neither clang nor GCC 12 showed it. Cost: some 5 to 8 % more processor.
* The tests run on the ARM binaries too: `tools/octaver-test/test_dwarf_binaries.sh`.
* Real time: the engines of the four modes are made at `instantiate`; changing mode fades the voices for 30 ms, clears
  the next engine and starts it. No allocation, locks or system calls in `run`.

## Ideas not tried

Hand-written NEON for the square roots; less time in the rate conversion, the shelves and the per sample loops; skipping bands that hear nothing; different widths for the voice up and the voices
down (it needs two banks).
