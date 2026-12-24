# Range Octaver: design, tests and comparison

## How the octaves are made

The code is in `plugins/src/octaver/octaver-dsp.c` (no LV2) and `plugins/src/range-octaver.c` (the plugin).

1. The input is brought down to about 9600 Hz (8th order Butterworth).
2. A bank of about 100 narrow **complex band-pass filters** (two complex one-pole filters in series each) from 29 Hz to
   1.4 kHz. A band is complex, so its magnitude and phase are known at every sample.
3. Each band's octave is made by **scaling its phase**: half for −1 octave (and half again for −2), double for +1. This
   is polyphonic because each partial sits in bands of its own. The technique is from E. Thuillier, *Real-time
   polyphonic octave doubling for the guitar* (Aalto University, 2016), also used by
   [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave) (MIT). No code was taken from it.
4. What is specific to this plugin:
   * **The range**: every band measures the frequency of what it is passing (how much its output turns per sample) and is
     heard only if that frequency is a note of the range *and* near the band's own centre. So a loud note outside the
     range that leaks into a band inside it is still muted, which a filter before an octaver cannot do.
   * **Lowest note only**: the first steady spectral peak of the range is followed, with some hysteresis.
   * **Signs**: halving a phase leaves a choice of sign that each band takes on its own. Neighbouring bands are compared and
     the weaker one flips when they would cancel. Without this the level varied by 8.5 dB over the neck and low notes took
     70 ms to appear.
   * For +1 the phase each filter adds is taken out of its output, which keeps that voice level too.
5. **Vintage** mode turns every other cycle of the signal of the range upside down (frequency division, monophonic).

Only the bands around the range are computed, so a narrow range costs less.

### Approaches considered

| Approach | Verdict |
|---|---|
| Crossover or impulse response before an octaver (forum suggestions) | Works partly: a filter has slopes, so notes near the limits leak, and the steep ones add delay. Measured below. An impulse response is linear: it can only filter, never create an octave |
| Analog style frequency divider | Monophonic. Kept as the *Vintage* mode |
| STFT / phase vocoder pitch shifter | Resolving low notes needs long windows, and so a long delay |
| Guitar to MIDI and a synthesizer ([GuitarMidi-LV2](https://github.com/geraldmwangi/GuitarMidi-LV2)) | Not used: GPL code, a non-commercial model, and its author asks that it not be ported to multi-effects units without talking to them first. It also changes the timbre into a synthesizer's |
| Complex filter bank with phase scaling | Chosen: polyphonic, short delay, and selection by note comes naturally |

## Running the tests

```bash
cd plugins && make build-range-octaver              # macOS: add MACOS=true CFLAGS="-I/opt/homebrew/include"
cd ..
pip install -r tools/octaver-test/requirements.txt
python3 tools/octaver-test/fetch_audio.py           # once, about 35 MB into tools/octaver-test/data (git-ignored)
python3 tools/octaver-test/test_range_octaver.py
```

The tests load the built binary and drive it as a host does. They check: each voice in tune, clean and level from E1 to
E5, also over long notes; delay; range selection on chords; lowest note following; no clicks when the range moves or jumps;
outputs, split, bypass, in-place processing; any block size; 44.1 to 192 kHz; silence, broken input and random controls.

The recordings are [GuitarSet](https://zenodo.org/records/3371780) (Xi, Bittner, Pauwels, Ye, Bello; ISMIR 2018),
CC BY 4.0: guitar with every note annotated, which gives the ground truth. For each stretch of 256 ms and each note that
sounds all along it, the level at half the note's frequency in the octave output is compared with the level of the note
in the input:

* **hit**: share of the notes of the range that came out above −12 dB;
* **leak** (`false`): share of the other notes that did;
* **clean**: share of the energy of the octave output at frequencies where octaves of the range belong.

A note that is out of the range but whose octave would fall where an octave of an in-range note has energy is not judged.
The annotation misses some strings that ring on, so "clean" cannot reach 100 %.

## Results

On 12 recordings (Apple silicon, 48 kHz). Ranges E2–B2, E2–E3 and C3–G3 together:

| | level of the range | median level of the other notes | hit | leak | clean |
|---|---|---|---|---|---|
| Poly | −0.1 dB | −52 dB | 99.4 % | 2.1 % | 87.9 % |
| Lowest note only | −0.3 dB | −60 dB | 93.9 % | 1.3 % | 84.5 % |

Asked to octave only E2–B2, against other approaches (third party outputs matched in level before being judged):

| | hit | leak | clean | delay on E2 |
|---|---|---|---|---|
| **Range Octaver** | 99.8 % | 0.6 % | 89.9 % | 15 ms |
| Impulse response → terrarium-poly-octave | 99.9 % | 2.4 % | 90.5 % | 46 ms |
| Crossover → terrarium-poly-octave | 100 % | 5.9 % | 89.4 % | 58 ms |
| Impulse response → GxOC-2 | 85.1 % | 3.1 % | 83.2 % | 12 ms |
| Crossover → GxOC-2 | 86.3 % | 5.9 % | 83.1 % | 26 ms |
| Range Octaver, Vintage | 84.9 % | 1.9 % | 83.2 % | 14 ms |
| GxOC-2 alone (no range) | 88.9 % | 87.7 % | 37.2 % | 4 ms |
| terrarium-poly-octave alone (no range) | 100 % | 95.8 % | 70.6 % | 27 ms |
| MDA SubSynth alone (no range) | 69.4 % | 54.0 % | 72.0 % | 6 ms |

The filters in this comparison are fixed choices (4th order band-pass; a 4095 tap minimum phase low-pass): other designs
would trade leak for delay differently. The measurements do not judge tone.

Delay of the −1 voice on pure tones: about 17 ms at E1, 15 ms at E2, 10 ms at E4, 9 ms at E5. The direct signal is not
delayed. CPU on an Apple M-series core: about 1 % with the whole neck, 0.44 % with E2–B2.

### On a MOD Dwarf

Measured on 2026-11-27 (firmware v1.14.0.3370-stls19), as the change in MOD UI's DSP load when each plugin was added,
unconnected (so processing silence), to a pedalboard that already used 36.5 %; 9 readings each, no xruns:

| | points of DSP load |
|---|---|
| Range Octaver, E2–B2 | 1.1 |
| Range Octaver, B0–B2 (default) | 1.0 |
| Range Octaver, B0–E6 with the three voices | 1.8 |
| Range Octaver, B0–E6, Vintage | 1.6 |
| The port of terrarium-poly-octave (now the mode Original of Light Terrarium Poly Octave), as it starts | 1.1 |
| The same, all voices | 1.4 |

(Measured before the display widgets were added.) Both loaded and were removed without trouble. The sound and the delay have **not** been judged on the unit: nobody
played through them there.

### On the binaries of the units

```bash
sh tools/octaver-test/test_dwarf_binaries.sh DIRECTORY   # range-octaver.lv2 and light-terrarium-poly-octave.lv2 from the plugin builder
```

It runs these tests in an arm64 Linux container on the Dwarf builds. Run it before a release: an output of "not a number"
once appeared on those builds only. `test_light_terrarium.py` tests Light Terrarium Poly Octave (see
`plugins/src/light-terrarium/README.md`).

## Listening

```bash
sh tools/octaver-test/third_party/build.sh      # optional: the other octavers (needs git and a C++20 compiler)
# (bossa nova, fingerpicking and blues excerpts: LISTEN in fetch_audio.py)
python3 tools/octaver-test/listen.py            # tools/octaver-test/data/listen/index.html
python3 tools/octaver-test/listen.py my.wav     # your own recordings
```

A page that plays every version of an excerpt in step (switch at any moment), with the notes played and the spectrum of
each octave. It also prints the comparison table above.

## Tuning

The internal values (`OctaverTuning` in `octaver-dsp.h`) were chosen by sweeping them against these measurements. The
main trade is the width of the bands: narrower separates close notes better and answers later. `octaver.py` builds the
processing with any tuning, to repeat the sweep:

```python
from octaver import Dsp, default_tuning
out = Dsp(48000, default_tuning(bandwidth_min_hz=8)).process(signal, low=40, high=47)
```

## Known limits

* A very soft lowest note can be passed over by *Lowest note only*.
* A narrow range gives a round octave, close to the fundamental: harmonics are octaved only when they are in the range.
* Two notes closer than about a band (some 10 Hz at the bottom of the neck) are not told apart.
