# Light Terrarium Poly Octave

> The effect is [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), a polyphonic octave pedal
> firmware by **Steven Schulteis** (MIT License) for the Daisy Seed on a PedalPCB Terrarium. Credit for it is theirs; the
> author of the project has no part in this plugin. Report problems of the plugin here, not to the author of the project.

One plugin with the effect in four **modes** (the port `mode`):

| Value | Mode | What runs | Code |
|---|---|---|---|
| 0 | **Original** | the project's own processing, unchanged: an LV2 port of it | [`lt-original.cpp`](./lt-original.cpp), from the submodule |
| 1 | **Optimized** (default) | the same effect rewritten in C: sounds as the original, several times cheaper | [`lt-dsp.c`](./lt-dsp.c), 80 bands |
| 2 | **Fast** | fewer, wider bands and shorter filters: answers sooner | `lt-dsp.c`, 56 bands |
| 3 | **Fastest** | the soonest answer and the cheapest | `lt-dsp.c`, 40 bands |

The plugin around them (ports, the change of mode, bypass) is [`../light-terrarium-poly-octave.c`](../light-terrarium-poly-octave.c).
How the rewritten modes were made and measured: [lt-dsp.md](./lt-dsp.md).

## The Original mode: what is theirs and what is the port

| | Where | Changed? |
|---|---|---|
| Signal processing: `util/OctaveGenerator.h`, `util/BandShifter.h`, `util/Multirate.h` | git submodule `plugins/external/terrarium-poly-octave`, pinned to `bc7ddf3` | no |
| Knob curve: `util/EffectState.h`, `util/Mapping.h` (with `gcem` and Q's `fasterexp`) | the same submodule and its own `lib/gcem`, `lib/q` | no |
| `util/FastSqrt.h` | `compat/util/FastSqrt.h` | copies the bits with `memcpy` instead of C++20 `std::bit_cast`; same numbers |
| `std::span`, `std::numbers`, `std::lerp`, `cycfi::q::ring_buffer` | `compat/` | small stand-ins: the MOD compilers have no C++20 |
| `util/BandShifter.h`, `util/OctaveGenerator.h`, `util/Mapping.h`, **on the MOD Duo only** | `compat/old-compiler.sh` | its compiler (GCC 4.9) has no variable templates or relaxed `constexpr`: copies are made at build time with the same arithmetic spelled otherwise; the output was bit for bit the same on a computer |
| What `main.cpp` does (the audio callback and its two shelf filters) | `lt-original.cpp` | rewritten for a plugin; the filters use the formulas of the Q library |

Nothing of the Daisy hardware (`libDaisy`, `util/Terrarium.*`, LEDs) is used. Nothing that changes the sound of the
project belongs in this mode. It was first a plugin of its own (the port, never released); merged into this one, its
output stayed bit for bit the same, on a computer and on a MOD Dwarf.

### Differences from the pedal

* The knobs are LV2 ports from 0 to 1 with the pedal's curve (silent, about unity in the middle (−0.3 dB), +26 dB at the
  top). At the minimum the curve leaves a trace at about −76 dB.
* Any block size: samples are taken six at a time (the pedal requires blocks that are multiples of six). The octaves come
  **5 samples (0.1 ms)** later than on the pedal.
* The pedal requires 48 kHz. Other rates run, with filters and bands scaled by the rate, which was never designed for.
* Gains and the bypass ramp over 5 ms; the pedal's bypass switches at once. Bypassed, it goes on listening, as the pedal.
* In digital silence after a sound, a noise at −180 dB keeps the filters away from very small numbers, which are slow on
  some processors. Input that is not a number is replaced by silence.
* Built **without `-ffast-math`**: with it, a build for a computer of the same code blew up.

## Added by the plugin

A settings page, and a display widget (`voices`,
[`../hmi/terrarium-poly-octave-widgets.c`](../hmi/terrarium-poly-octave-widgets.c)) that shows the four knobs on devices
with the aLabs HMI widgets. The widget reads the knobs and nothing else.

## Building and testing

```bash
make -C plugins submodules                      # once: the project and the two libraries of it that are used
make -C plugins build-light-terrarium-poly-octave # macOS: add MACOS=true CFLAGS="-I/opt/homebrew/include" CXXFLAGS="-I/opt/homebrew/include"
sh tools/octaver-test/third_party/terrarium.sh  # once: the reference, the project's code with a C++20 compiler
python3 tools/octaver-test/test_light_terrarium.py
```

The test compares **Original** and **Optimized** with the project's own code, the plugin 5 samples later. The voice up, and
every voice on a short chord, match sample by sample. On real recordings the voices down are compared in level and spectrum
instead: each band of those voices takes a sign from the whole history of the signal, so the last bit of a rounding can
turn one over. On 12 recordings the project built twice, with and without fused multiply-add, differs **from itself** in
those voices by up to 60 % of the peak sample by sample, 0.5 dB in level and 4.6 dB in a third octave; the plugin is asked
to stay within 0.6 dB and 5 dB of it.

`tools/octaver-test/test_dwarf_binaries.sh` runs these tests on the binaries built for the Dwarf.
