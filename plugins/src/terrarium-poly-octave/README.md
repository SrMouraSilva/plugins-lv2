# Terrarium Poly Octave: an LV2 port

> **This is only a port.** The effect is [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), a
> polyphonic octave pedal firmware by **Steven Schulteis** (MIT License) for the Daisy Seed on a PedalPCB Terrarium.
> Credit for the sound is theirs. This folder only makes their code run as an LV2 plugin. Report problems of the plugin
> here, not to the author of the project. The author of the project has no part in this port.

## What is theirs and what is the port

| | Where | Changed? |
|---|---|---|
| Signal processing: `util/OctaveGenerator.h`, `util/BandShifter.h`, `util/Multirate.h` | git submodule `plugins/external/terrarium-poly-octave`, pinned to `bc7ddf3` | no |
| Knob curve: `util/EffectState.h`, `util/Mapping.h` (with `gcem` and Q's `fasterexp`) | the same submodule and its own `lib/gcem`, `lib/q` | no |
| `util/FastSqrt.h` | `compat/util/FastSqrt.h` | copies the bits with `memcpy` instead of C++20 `std::bit_cast`; same numbers |
| `std::span`, `std::numbers`, `std::lerp`, `cycfi::q::ring_buffer` | `compat/` | small stand-ins: the MOD compilers have no C++20 |
| `util/BandShifter.h`, `util/OctaveGenerator.h`, `util/Mapping.h`, **on the MOD Duo only** | `compat/old-compiler.sh` | its compiler (GCC 4.9) has no variable templates or relaxed `constexpr`: copies are made at build time with the same arithmetic spelled otherwise; the output was bit for bit the same on a computer |
| What `main.cpp` does (the audio callback and its two shelf filters) | `lv2-terrarium-poly-octave.cpp` | rewritten for LV2; the filters use the formulas of the Q library |

Nothing of the Daisy hardware (`libDaisy`, `util/Terrarium.*`, LEDs) is used.

**Added by the port:** a display widget (`voices`, [`../hmi/terrarium-poly-octave-widgets.c`](../hmi/terrarium-poly-octave-widgets.c))
that shows the four knobs on devices with the aLabs HMI widgets. It reads the knobs and nothing else: the audio output is
the same bit for bit with and without it.

## Differences from the pedal

* The knobs are LV2 ports from 0 to 1 with the pedal's curve (silent, about unity in the middle (−0.3 dB), +26 dB at the top). The
  defaults are Dry and Down 1 in the middle, the others off.
* Any block size: samples are taken six at a time (the pedal requires blocks that are multiples of six). The octaves come
  **5 samples (0.1 ms)** later than on the pedal.
* The pedal requires 48 kHz. Other rates run, with filters and bands scaled by the rate, which was never designed for.
* Gains and the bypass ramp over 5 ms; the pedal's bypass switches at once.
* In digital silence after a sound, a noise at −180 dB keeps the filters away from very small numbers, which are slow on
  some processors. Input that is not a number is replaced by silence.
* Built **without `-ffast-math`**: with it, a build for a computer of the same code blew up.

## Building and testing

```bash
make -C plugins submodules                      # once: the project and the two libraries of it that are used
make -C plugins build-terrarium-poly-octave     # macOS: add MACOS=true CFLAGS="-I/opt/homebrew/include" CXXFLAGS="-I/opt/homebrew/include"
python3 tools/octaver-test/test_terrarium_port.py
```

The test compares the port with the project's own code, built with a C++20 compiler and its own libraries
(`third_party/terrarium.sh`), the port 5 samples later. The voice up, and every voice on a short chord, match sample by
sample. On real recordings the voices down are compared in level and spectrum instead: each band of those voices takes a
sign from the whole history of the signal, so the last bit of a rounding can turn one over. On 12 recordings the project
built twice, with and without fused multiply-add, differs **from itself** in those voices by up to 60 % of the peak sample
by sample, 0.5 dB in level and 4.6 dB in a third octave; the port is asked to stay within 0.6 dB and 5 dB of it.

`tools/octaver-test/test_dwarf_binaries.sh` runs these tests, and Range Octaver's, on the binaries built for the Dwarf.

## Latency

Measured on pure tones (time until the −1 voice reaches half its level): see the test. Tuning the effect for the MOD
units is another plugin, [Mod Terrarium Poly Octave](../mod-terrarium/mt-dsp.md): this one stays the faithful port, and
nothing that changes the processing goes into it.

Where the delay comes from:

* the widths of the 80 bands (`OctaveGenerator::bandwidth`, about the spacing of the centres: roughly 9 Hz at the bottom);
* the FIR decimation and interpolation filters of `Multirate.h`, linear phase, designed for 48 kHz, and the samples back
  in their buffers at which they are read.
