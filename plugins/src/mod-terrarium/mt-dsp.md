# `mt-dsp`: Mod Terrarium Poly Octave

The processing of **Mod Terrarium Poly Octave**. Files: `mt-dsp.h`, `mt-dsp.c` (C99, only libm), `mt-filters.h` (the rate
conversion filters). The LV2 plugin around it is [`../mod-terrarium-poly-octave.c`](../mod-terrarium-poly-octave.c); the
tests are [`tools/octaver-test/test_mod_terrarium.py`](../../../tools/octaver-test/test_mod_terrarium.py)
(`--table` prints the measurements below).

## Provenance

The algorithm, the layout of the bank, the scaling of the phase, the fast square root and the rate conversion filters are
those of [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave) (MIT, Steven Schulteis), rewritten in C.
The faithful port of the project is [another plugin](../terrarium-poly-octave/README.md) and stays unchanged.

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
| Fewer bands (modes 1 and 2) | see below; saves little (the bank is no longer most of the cost) |

Compared with the faithful port, in the build of the **Dwarf's compiler** (GCC 7.5, its flags) run on an Apple M-series
processor (ARM64 Linux), the best of 25 runs, without the cost of the calls:

| % of one core (times cheaper than the port) | port | Less CPU | Less latency | Less CPU + less latency |
|---|---|---|---|---|
| all four knobs up | 1.85 | 0.25 (7.4×) | 0.25 (7.3×) | 0.22 (8.5×) |
| the defaults (Dry, Down 1) | 1.85 | 0.16 (12×) | 0.19 (10×) | 0.17 (11×) |

* **The modes cost about the same.** The bank has become so cheap that the rate conversion and the shelves are most of
  what is left: on a computer, going from 80 to 40 bands saves under a fifth. Fewer bands buy latency, not processor
  time. The next place to look for processor time is `decimate`, `interpolate` and the per sample loops.
* Part of the difference to the port is the build: the port is compiled without `-ffast-math`.
* **None of this was measured on a MOD unit**, whose processors (in-order Cortex-A35 and A7) weigh instructions
  differently.

## The modes

| Mode | Bands | Rate conversion |
|---|---|---|
| 0 Less CPU | 80 | the project's |
| 1 Less latency | 56 | short |
| 2 Less CPU + less latency | 40 | short |

Measured on notes E2 to E5 with five partials, one voice at a time ("delay": median time until the voice reaches half its
level; "close": share of the energy of seven pairs and chords of close notes that is where their octaves belong).

| | delay −1 / −2 / +1 | close −1 / −2 / +1 | 6 recordings, −1: clean |
|---|---|---|---|
| Less CPU | 22.5 / 19.5 / 45.0 ms | 96 / 99 / 94 % | 93.0 % |
| Less latency | 13.8 / 12.9 / 32.3 ms | 97 / 98 / 94 % | 92.7 % |
| Less CPU + less latency | 10.5 / 11.8 / 23.7 ms | 96 / 97 / 85 % | 92.3 % |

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
  long recordings (see the port's tests). Short clean chords are: "Less CPU" is held to the project within 0.4 % of the peak.
* Built with `-ffast-math` (it is what lets GCC use NEON for float vectors on 32 bit ARM) but **without reassociation**
  (`-fno-associative-math`). With it, GCC 7.5 of the Dwarf rounded the iterations of the single-voice loops in different
  ways, so the sound depended on the host's block size: harmless to the ear (about −70 dB, and the sign changes of the
  octaves down that the project shows between its own builds), but not reproducible. Found by the tests on the Dwarf's
  binaries; neither clang nor GCC 12 showed it. Cost: some 5 to 8 % more processor.
* The tests run on the ARM binaries too: `tools/octaver-test/test_dwarf_binaries.sh`.
* Real time: all three engines are made at `instantiate`; changing mode fades the voices for 30 ms, clears the next
  engine and starts it. No allocation, locks or system calls in `run`.

## Ideas not tried

Hand-written NEON for the square roots; skipping bands that hear nothing; different widths for the voice up and the voices
down (it needs two banks).
