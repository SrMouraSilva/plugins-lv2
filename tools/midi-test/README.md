# Range Octaver MIDI: design, measurements and comparison

How the plugin `range-octaver-midi` works, how it was measured and what it was compared with. What was tried on the way, what was
read and what is left to do is in [RESEARCH.md](RESEARCH.md). The sound of the octaves and
the filter bank are those of [Range Octaver](../octaver-test/README.md) and
[octaver-dsp.md](../../plugins/src/octaver/octaver-dsp.md); this file is about what is new: knowing the notes.

## 1. What it is for

1. **Separate a range of notes** from the rest, in real time, with as little delay as possible. This is the main purpose.
2. Octave that range.
3. Send the notes as **MIDI**.

Two rules came from this:

* the sound **never waits** for the detector;
* the detector **never takes time from the audio thread**: a slow or late one costs a refinement, not an audio block.

## 2. Architecture

```
in ─┬─► run() (audio thread): filter bank ──► Range Out, Octave Out, Out
    │                              ▲
    │ ring (a third of a second)   │ sounding notes
    └─► LV2 worker thread: features.c ─► model.c ─► notes.c ──► MIDI Out (written by run())
```

| File (in `plugins/src`) | What it does |
|---|---|
| `range-octaver-midi.c` | Ports, the hand-over to the worker, MIDI |
| `octaver/octaver-dsp.c` | The filter bank of Range Octaver, now with an optional list of sounding notes and a range output |
| `octaver/note-filter.c` | Range Out: the notes of the range separated from the others, at their own pitch |
| `midi-octaver/features.c` | Audio to one spectrum frame every 10 ms |
| `midi-octaver/model.c`, `weights.h` | The network, one frame at a time |
| `midi-octaver/notes.c` | Network output to note starts and ends |
| `midi-octaver/single.c` | The other detector, for one note at a time (section 2.4) |
| `midi-octaver/engine.c` | The detectors behind one door, and the velocity |

### 2.1 The audio path

Narrow complex filters sort the signal by frequency; each measures the frequency it is passing and is heard only if that is
in the range. A band no note explains keeps that choice, so a note the detector misses is not silenced. With the notes known:

**The octaves** leave out a band where a harmonic (up to the 8th, within 0.35 semitone) of a note **outside** the range is,
unless a note of the range sounds there. They are made without the harmonics of the notes of the range: with them, more of
the other notes came through (3.5 % to 8.6 % of the notes outside E2–E3 octaved).

**Range Out** has two modes (the port `heavy`). In **Normal** a band is heard or muted as a whole, the harmonics of the notes of the range
included, and the bands are added with the phase each one adds at its measured frequency taken out. **Heavy**
(`octaver/note-filter.c`) does more, since what Range Out should sound like is known:

1. **Fixed weights.** The bands are added with complex weights fitted once (least squares, when the plugin starts) so that
   all of them together give the input back 6 ms later. In Normal the attack, where the frequency of a band is not settled yet,
   comes out wrong and late.
2. **Whose power is it?** The first eight harmonics of every likely note are placed, and their powers fitted to the powers of
   the bands (eight multiplicative steps, from a note whose harmonics lose 6 dB each).
3. **A filter in each band** over its present and its past (three taps, 5 ms apart), recomputed every 5 ms: the one that best
   keeps what belongs to the notes of the range and cancels the rest (Wiener). The taps are what tells two harmonics in one
   band apart; they only look back, so they add no delay. A harmonic two notes share is let through in part. The level of
   the 2nd and higher harmonics is the `harmonics` port.

The two are mixed for 20 ms when the port changes, and only the one in use is computed. The filter goes by a **second list of notes**, with lower thresholds (0.5 to start, 0.3 to go on, instead of 0.85 and 0.51):
for MIDI a wrong note is worse than a late one, here a note that does not sound just gets no power. The exception is a
note at a harmonic of another (the detector often lights the twelfth for a moment), which would take a part of that harmonic: it
only counts when the MIDI list has it too.

Range Octaver itself is unchanged: compiled without `-ffast-math`, its output is the same bit for bit as before.

### 2.2 The detector

What comes from Spotify's [basic-pitch](https://github.com/spotify/basic-pitch) (Apache 2.0; no code or weights of it are
used): a spectrum with a third of a semitone per bin, **harmonic stacking**, a small convolutional network and **separate
outputs for sounding and starting notes**, with two thresholds when notes are made from them.

What is different, and why:

| | basic-pitch | Here |
|---|---|---|
| Spectrum | constant-Q transform: about 0.6 s windows at the low E | bank of two complex one-poles per bin, max(11 Hz, f/18) wide: tens of milliseconds; a second plane moves each filter's energy to the frequency it measures |
| Time | convolutions look both ways | only at the past |
| Weights | about 16,800 | 9,226; 1.08 million multiplications a frame |
| Notes | from the whole recording, forwards and backwards | a state per note, frame by frame |
| Pitch bend | yes | no |
| Instruments | any | guitar (trained on guitar only) |

The input is the spectrum stacked at 0.5, 1, 2, 3, 4 and 5 times each frequency (12 planes of 183 bins: the notes E1 to E6),
then two 3×5 convolutions (12 channels, the second dilated in time), one that takes three bins into one note (20 channels),
a depthwise convolution two octaves wide along the pitch and a mixing one, a convolution further back in time, and two
outputs per note.

**Why not basic-pitch's own weights?** They are public. They belong to its spectrum, which needs hundreds of milliseconds
after a low note, and run as published each question about the latest audio computes a window of 2 s again. A streaming
rewrite of basic-pitch that computes only what is new, with those weights and a short lookahead, is a path that was **not
tried**.

### 2.3 Real time

* `run()` does the filter bank, copies the input into a ring and writes MIDI. It never allocates, locks or waits.
* The worker (`work:schedule`) reads the ring between two positions it is given and says it has finished through a shared
  word (not through an answer: mod-host drops answers when its 4 KB buffer is full). Notes come back as answers; if one
  cannot be sent, every note is ended and the detector starts afresh.
* If the worker falls a third of a second behind, the same happens.
* Without the worker feature the detector runs inside `run()`, in lumps of one frame.

### 2.4 One note at a time

The port `mode` on *Single* puts `midi-octaver/single.c` in the place of the spectrum and the network. It is YIN (de Cheveigné and
Kawahara, 2002), written from the paper: at 9.6 kHz, every 5 ms, the sound of the last 15 ms is compared with its past, and
the first dip of the normalised difference under 0.15 is the period. A note starts when three looks in a row agree (ten if nothing
was picked: a slide or a passing sound is not a new note), and it is struck again when the level rises 6 dB. After a note
ends, its tail needs a new pick to count again. `sensitivity` moves the threshold and the level under which there is silence.

`direct_sound` on *Fades* is in `run()`: a pick is heard there from the power (6 dB over the last 40 ms), opens the direct sound
within 1 ms, and the note-on that follows closes it (time constant 12 ms); without a note in 120 ms it closes again if another is still out.

With `mode` on *Quick* or *Vintage*, `single.c` listens too, and the octaves down come from `octaver/divider.c`: a low-pass two semitones under the
top of the range and a frequency divider, with no filter bank before it. A rise of 9 dB inside the range opens it at once; the detector closes it when
the note is not of the range. In *Quick* it plays until the octave of the bank has half of its level (some 30 ms), and they cross in 10 ms, the bank
turned the way round that adds up. Both need the detector, so it runs even with `detection` off. How it was found and what it
gives: RESEARCH.md, 4.11; `fast_octave.py` measures the built plugin beside the prototype.

### 2.5 `Out` without the range

`direct_sound` on *No range*: the bands of the Heavy filters add up to the input again 6.7 ms late (6 ms of the weights and the low-pass
filters of the way down and up in rate, worked out for each sample rate in `octaver_new`), so `Out` is the input that much late minus what those
filters give. They run for it also when Range Out is in the Normal mode; with Range Out in Heavy they are shared. While it is on it costs 0.27 % of an M1
core, or next to nothing more if Heavy is on. `rest.py` measures it (RESEARCH.md, 4.10); the tests check that `Out` and Range Out (Heavy)
add up to the input at 44.1, 48 and 96 kHz.

### 2.6 The delays that the interface shows

The numbers beside the jacks are estimates: a table of note and delay in the script of the interface (`DELAYS`), shown as the soonest and
the latest over the notes of the range. A mean was shown first and misled: a wide range looked faster than a low one, though its low
notes are just as late. `delays.py` measures the audio ones (the fundamental, on pure tones) and
`latency.py`, with and without `--single`, the MIDI ones; under E2 they are those of the bass recordings (RESEARCH.md, 4.8). After a
change that moves them, measure again and correct the table.

## 3. Training

```bash
python3 tools/midi-test/fetch_data.py                     # about 1.2 GB, and basic-pitch
python3 tools/midi-test/train.py --delay 2 --out tools/midi-test/data/model-d2.pt
python3 tools/midi-test/export.py tools/midi-test/data/model-d2.pt      # writes plugins/src/midi-octaver/weights.h
```

Python 3.12+ with the packages of [requirements.txt](requirements.txt). The features come from the C code of the plugin.

* **GuitarSet** (CC BY 4.0), players 00 to 03, each take also played 12 and 5 semitones lower and 4 and 9 higher by
  resampling: 4.2 million frames. Player 04 chooses the epoch and the thresholds; player 05 is only measured on.
* Random smooth changes of the spectrum, of the level and some noise in each batch.
* 16 epochs of 250 batches of 24 stretches of 3 s; about 50 minutes on the GPU of an 8 GB Apple Silicon laptop.
* `--delay D`: the network is asked what sounded D frames of 10 ms before the end of its frame.

Limits that come from the data: acoustic guitar picked up by a magnetic pickup, four players; **no bass was recorded**,
the low notes below E2 are only shifted guitar.

## 4. How it is measured

`evaluate.py` (notes) and `separation.py` (audio). Every note-on counts at the moment a real-time system would send it; the
network is charged 10 ms of processing. The note rules (`notes.c`) are the same for every system, with thresholds chosen
for each on the validation takes (20 of player 04; `tune` keeps, of the settings that score within a thousandth of the best,
the one with the fewest wrong notes). A choice is looked at again on the other 40 takes of player 04 (`check`) before it is
kept, and only then on the test sets. Each measurement is explained at the top of its script.

The test sets, never trained or tuned on:

| Set | What it is | Notes | Beware |
|---|---|---|---|
| `idmt` | IDMT-SMT-Guitar, subsets 2 and 3 | 4362 | |
| `guitarset` | GuitarSet, player 05 | 8715 | the other players are the training set |
| `electric` | Guitar-TECHS, the music of player 3, direct input | 1948 | a quarter of the annotated notes last under 80 ms, many probably left by the pickup that wrote the MIDI: compare versions, do not read the recall as such. The annotation is about 25 ms after the sound |
| `bass` | IDMT-SMT-Bass-Single-Track, 17 lines | 920 | the annotation is 5 to 115 ms before the sound: only "F1, 1 s" and the kinds of mistakes mean something |

To compare two trainings, train each with three seeds (`train.py --seed`) and compare the medians: a difference smaller than the
one between seeds is not a gain.

**basic-pitch** is run from its published ONNX model: *offline* (the whole recording, its own decoder and default
thresholds) and *live* (every 23 ms a window ending now, read some milliseconds before its end: the lookahead).

## 5. Results

### 5.1 Latency

| Output | Delay | How it was measured |
|---|---|---|
| Out (direct sound) | none | it does not go through the filters |
| Range Out | 5 to 14 ms on notes alone | lag of best match with the recording of the note. Its harmonics wait for the detector: half of the level of the note is reached after 45 to 78 ms ([RESEARCH.md](RESEARCH.md), 4.6) |
| Octave Out | 7 to 25 ms | as Range Octaver |
| MIDI | **median 42 ms, 9 in 10 within 58 ms** | `latency.py`: the built plugin, from the sound of the pick to the note-on, 377 notes alone |

| MIDI, notes alone | heard | median | 90 % within |
|---|---|---|---|
| E2 to B2 | 33 of 33 | 49 ms | 66 ms |
| C3 to B3 | 120 of 120 | 44 ms | 58 ms |
| C4 to B4 | 149 of 150 | 41 ms | 54 ms |
| C5 and up | 75 of 75 | 39 ms | 58 ms |

With **Mode** on *Single*, the same notes (`latency.py --single`):

| MIDI, notes alone | heard | median | 90 % within |
|---|---|---|---|
| E2 to B2 | 33 of 33 | 38 ms | 59 ms |
| C3 to B3 | 120 of 120 | 31 ms | 47 ms |
| C4 to B4 | 149 of 150 | 26 ms | 39 ms |
| C5 and up | 75 of 75 | 21 ms | 30 ms |

The host's own buffers and the time a slower processor takes come on top. Notes alone are the easy case.

Measured with blocks of 128 samples. The worker is asked as soon as a frame of the detector is complete, so a note waits for
the end of a block at most: the median goes from 41 ms with blocks of 64 to 46 ms with blocks of 512.

### 5.2 Notes: comparison with basic-pitch

**F1, 1 s**: the note is found at all; **100 ms**: found in time to play; **±50 ms**: the usual measure of transcription,
which no real-time system can reach where the annotation marks the very pick. Latency is counted from the annotated start
of each note (the two sets mark it differently: the same systems read 30 to 40 ms later on IDMT).

**IDMT-SMT-Guitar**, polyphonic subsets 2 and 3, 4362 notes, which no system learnt from:

| system | F1, 1 s | F1, 100 ms | F1, ±50 ms | frame F1 | latency | 9 in 10 within | range found | range wrong |
|---|---|---|---|---|---|---|---|---|
| **Range Octaver MIDI** | 0.87 | 0.68 | 0.01 | 0.78 | 86 ms | 125 ms | 88 % | 14 % |
| harmonic sum, no network | 0.73 | 0.61 | 0.04 | 0.62 | 78 ms | 128 ms | 86 % | 37 % |
| basic-pitch offline (not real time) | 0.64 | 0.63 | 0.58 | 0.75 | – | – | 95 % | 72 % |
| basic-pitch live, 23 ms | 0.68 | 0.52 | 0.03 | 0.75 | 79 ms | 124 ms | 91 % | 68 % |
| basic-pitch live, 46 ms | 0.72 | 0.58 | 0.02 | 0.74 | 81 ms | 119 ms | 91 % | 62 % |
| basic-pitch live, 93 ms | 0.68 | 0.08 | 0.01 | 0.71 | 119 ms | 149 ms | 94 % | 67 % |
| basic-pitch live, 186 ms | 0.73 | 0.01 | 0.01 | 0.62 | 211 ms | 240 ms | 94 % | 66 % |
| basic-pitch live, 372 ms | 0.80 | 0.03 | 0.03 | 0.47 | 458 ms | 482 ms | 93 % | 57 % |
| basic-pitch live, 743 ms | 0.75 | 0.02 | 0.02 | 0.35 | 765 ms | 791 ms | 94 % | 62 % |

**GuitarSet, player 05**, 8715 notes (both networks learnt from GuitarSet; ours not from this player):

| system | F1, 1 s | F1, 100 ms | F1, ±50 ms | frame F1 | latency | 9 in 10 within | range found | range wrong |
|---|---|---|---|---|---|---|---|---|
| **Range Octaver MIDI** | 0.89 | 0.83 | 0.61 | 0.81 | 46 ms | 444 ms | 84 % | 17 % |
| harmonic sum, no network | 0.64 | 0.56 | 0.39 | 0.62 | 50 ms | 703 ms | 75 % | 39 % |
| basic-pitch offline (not real time) | 0.81 | 0.80 | 0.79 | 0.83 | – | – | 92 % | 51 % |
| basic-pitch live, 23 ms | 0.80 | 0.74 | 0.43 | 0.77 | 55 ms | 584 ms | 73 % | 28 % |
| basic-pitch live, 46 ms | 0.85 | 0.78 | 0.53 | 0.76 | 48 ms | 516 ms | 72 % | 26 % |
| basic-pitch live, 93 ms | 0.86 | 0.71 | 0.03 | 0.72 | 83 ms | 426 ms | 86 % | 39 % |
| basic-pitch live, 186 ms | 0.86 | 0.09 | 0.08 | 0.58 | 176 ms | 577 ms | 73 % | 31 % |
| basic-pitch live, 372 ms | 0.88 | 0.16 | 0.12 | 0.48 | 422 ms | 611 ms | 83 % | 27 % |
| basic-pitch live, 743 ms | 0.87 | 0.15 | 0.10 | 0.38 | 729 ms | 776 ms | 85 % | 32 % |

"Range found" and "range wrong" are for the range E2 to B2: the share of its notes that are found, and the share of the
notes sent in it that were not played. In the GuitarSet column, "9 in 10" is large for every system: notes it misses at
the pick and finds when they are struck again.

* **IDMT is the fair test**: nobody learnt from it. There the plugin's model finds more of the notes right than basic-pitch
  in any variant (0.87 against 0.64 to 0.80), mostly because basic-pitch, which is made for any instrument and runs here
  with its published thresholds offline, sends many notes that are not in the annotation (octaves above, notes before
  the first pick).
* On GuitarSet, where both learnt, they are close: 0.89 and 46 ms here, 0.85 and 48 ms for basic-pitch with 46 ms of
  lookahead, 0.81 offline.
* basic-pitch live is accurate with a long lookahead, and then late. With a short one it comes as soon as ours, but as
  published it would cost far too much for the devices (section 6).
* Without the network, the same note rules over a harmonic sum find 0.64 to 0.73.

### 5.3 Separation

Mixtures of notes recorded alone (`separation.py`), with the harmonics of the range at 100 % unless it says h0. SI-SDR of
Range Out against the notes of the range as recorded (dB, higher is better); `rest`: how much of notes all outside the range
comes out anyway; `kept`: level of notes all in the range.

| Range | by frequency only (Range Octaver's rule) | + our detector | + harmonic sum | + perfect notes (the limit) |
|---|---|---|---|---|
| E2 to B2 | −7.0 | **5.0** (2.1) | 5.0 | 9.8 (4.0) |
| E2 to E3 | −5.2 | **5.7** (1.6) | 4.9 | 10.8 (4.1) |
| C3 to B3 | −3.9 | **6.6** (3.1) | 5.9 | 12.1 (5.9) |

Heavy, and in brackets Normal (section 2.1). `kept` goes from −6…−8 dB (the fundamental alone) to
−0.4…−1.1 dB (the whole note). `rest` is −35 to −38 dB with every method: **knowing the notes does not make the rejection of
other notes better**; the rule by frequency already does it. What the notes give is the tone of the notes of the range, and
which part of a shared band is theirs. Most of what separates the detector from perfect notes is that it knows a note some 56 ms after it
sounds; when notes end hardly matters ([RESEARCH.md](RESEARCH.md), 4.1). The perfect notes here are those of the annotation, which is some
40 ms before the sound: a limit no real detector can reach.

Real playing (`playing.py`: GuitarSet, player 05): the level of the partials of the annotated notes in Range Out against the
input, Normal → Heavy.

| Range | fundamentals of the range | harmonics 2 to 4 of the range | of these, above −12 dB | other notes, above −12 dB |
|---|---|---|---|---|
| E2 to B2 | −0.4 → −0.6 dB | −6.8 → −1.1 dB | 64 → 99 % | 1 → 1 % |
| E2 to E3 | −0.4 → −0.7 dB | −5.3 → −1.0 dB | 67 → 99 % | 4 → 4 % |
| C3 to B3 | −0.9 → −0.7 dB | −3.9 → −0.8 dB | 73 → 100 % | 3 → 3 % |

Real playing (GuitarSet, player 05), the octave output judged by the annotated notes, as for Range Octaver
(`hit`: notes of the range octaved; `false`: other notes octaved too):

| Range | hit / false, frequency only | with our detector | with the harmonic sum |
|---|---|---|---|
| E2 to B2 | 100 / 0.8 % | 100 / 0.8 % | 100 / 0.8 % |
| E2 to E3 | 100 / 3.5 % | 100 / 3.5 % | 100 / 3.5 % |
| C3 to B3 | 99.9 / 2.8 % | 98.8 / 2.8 %, clean 80 → 82 % | 93.3 / 2.3 % |

### 5.4 Choosing the model

(Measured with the note rules before notes struck again had their own, section 5.5.)

The network can be asked what sounded some frames before the end of its frame: later is surer, and later.

| model | takes | F1, 1 s | F1, 100 ms | frame F1 | latency | range wrong |
|---|---|---|---|---|---|---|
| asked at once | IDMT | 0.86 | 0.68 | 0.78 | 80 ms | 20 % |
| asked at once | GuitarSet 05 | 0.87 | 0.81 | 0.82 | 41 ms | 21 % |
| 20 ms later (in the plugin) | IDMT | 0.86 | 0.69 | 0.79 | 86 ms | 18 % |
| 20 ms later (in the plugin) | GuitarSet 05 | 0.88 | 0.82 | 0.81 | 47 ms | 23 % |
| 50 ms later | IDMT | 0.86 | 0.07 | 0.75 | 117 ms | 12 % |
| 50 ms later | GuitarSet 05 | 0.88 | 0.81 | 0.76 | 75 ms | 17 % |

The model asked 20 ms later is the one in the plugin. Asked at once it sends MIDI about 8 ms sooner (median 38 against 46 ms
on notes alone, both measured before the worker was asked at the end of each frame) with the same scores, but it separated a little worse (SI-SDR 1.8, 1.5 and 3.5 dB on the mixtures) and more
often heard a note that was not there, which can mute a harmonic of the range. Asked 50 ms later it hears fewer wrong notes
(12 % instead of 18 % in the range on IDMT) and sends them about 30 ms later. `export.py` and the thresholds of `engine.c`
are what changes to put another one in the plugin.

### 5.5 Notes struck again

A note struck again while it sounds was the most common one to be missed on GuitarSet (60 % of the misses). It now has rules of
its own: a lower onset (`again`, 0.70 instead of 0.85) is enough if the level of its fundamental also rose by 3 dB over the last
50 ms. The onset alone, lowered, sent three times more false repeats on the validation takes. With it `on` went from 0.80 to 0.85, which alone did not score better.

| takes | F1, 1 s | right, of the notes sent | struck again, found | false octaves, per 100 notes | range wrong |
|---|---|---|---|---|---|
| player 04, check | 0.822 → 0.839 | 89 → 90 % | 59 → 65 % | 2.2 → 1.8 | 14 → 12 % |
| GuitarSet 05 | 0.875 → 0.894 | 92 → 93 % | 62 → 72 % | 2.2 → 1.6 | 23 → 17 % |
| IDMT | 0.863 → 0.871 | 87 → 89 % | 73 → 78 % | 2.2 → 1.8 | 18 → 14 % |
| electric guitar | 0.761 → 0.762 | 92 → 94 % | 64 → 68 % | 1.7 → 1.0 | 8 → 8 % |
| electric bass | 0.841 → 0.857 | 80 → 84 % | 57 → 65 % | 3.3 → 2.4 | 7 → 5 % |

Drawing the takes again at random (bootstrap, 95 %), the gain in F1 is +0.011 to +0.027 on GuitarSet, +0.005 to +0.012 on IDMT, −0.016 to
+0.020 on the electric guitar and −0.003 to +0.032 on the bass: sure on the first two, not on the others. Range Out is about the same (SI-SDR +0.1, −0.3
and −0.3 dB in the three ranges of section 5.3).

What is still missed on the electric guitar: notes under 80 ms (24 % found; 79 % of those over 300 ms are), notes above E5 (26 %) and
chords of six notes (32 %).

### 5.6 One note at a time

Real playing (`single.py`), the rules chosen on every other solo of GuitarSet player 04:

| | detector | F1, 1 s | F1, 100 ms | right, of the notes sent | frame F1 | latency | 9 in 10 within |
|---|---|---|---|---|---|---|---|
| Solos of GuitarSet 05 | network | 0.950 | 0.920 | 94 % | 0.806 | 41 ms | 60 ms |
| | **one note** | 0.924 | 0.910 | 89 % | 0.855 | **16 ms** | 58 ms |
| Electric bass, 17 lines | network | 0.857 | 0.371 | 84 % | 0.616 | 109 ms | 170 ms |
| | **one note** | **0.898** | 0.833 | 86 % | 0.739 | **59 ms** | 97 ms |
| Chords of GuitarSet 05 | network | 0.875 | 0.797 | 93 % | 0.816 | 52 ms | 550 ms |
| | one note | 0.153 | 0.109 | 33 % | 0.135 | 49 ms | 766 ms |

(Latency from the annotation, which for the bass is before the sound: compare the two rows, do not read it as such.) The notes from B0 to
D#1 were only tried on synthetic strings and slowed-down guitar.

## 6. Cost

Measured on one performance core of an Apple M1, as a share of real time, on guitar audio at 48 kHz:

| Part | Share of a core |
|---|---|
| Range Octaver, range E2 to B2 (for scale) | 0.23 % |
| Filter bank with notes, Range Out and octaves, range E1 to E6, six notes, Normal (audio thread) | 0.64 % |
| The same, Heavy | 1.01 % |
| Spectrum of the detector (worker) | 0.66 % |
| Network, 1.08 million multiplications a frame (worker) | 0.86 % |
| With Mode on Single, in place of the last two (worker) | 0.07 % |

The filter bank costs more than in Range Octaver because with the harmonics it reaches three octaves above the range.

**On the MOD devices this was not measured.** Range Octaver takes 1 to 2 points of DSP load on a Dwarf; by that ratio the
audio thread of this plugin would take about 4 to 8 points in Normal and 6 to 12 in Heavy, and the worker 6 to 20 % of another core. The MOD Duo is not
expected to keep up with the detector. Memory: under 1 MB. For comparison, basic-pitch as published takes about 28 ms of
two cores of the same M1 for each question about the latest audio, asked here every 23 ms.

## 7. Tests

```bash
cd plugins && make build-range-octaver build-range-octaver-midi
python3 tools/midi-test/test_range_octaver_midi.py        # the plugin, in a small host with a worker that can be slow
python3 tools/octaver-test/test_range_octaver.py          # Range Octaver shares the filter bank
python3 tools/midi-test/listen.py                         # compare by ear: tools/octaver-test/data/listen/index.html
```

`listen.py` is the listening page of Range Octaver with this plugin's versions in it (it needs what that page needs, see
its [README](../octaver-test/README.md)).

For the MOD Dwarf, `test_dwarf_binaries.sh` of tools/octaver-test also runs the tests of this plugin when the folder it
is given holds `range-octaver-midi.lv2`. On 28 November 2026 both octavers were built for the Dwarf (GCC 7.5) without
warnings and their tests passed on those binaries in an arm64 container; **neither this plugin nor the new interfaces
have run on a unit**.

## 8. What it does not do, and what could come next

* No pitch bend; bends and slides become new notes.
* Where the fundamental of a note of the range is also a harmonic of a note outside it, both are heard.
* `Out` has no version without the range.
* Not tried: a streaming basic-pitch with its own weights; training with real bass recordings. A larger network was tried and hardly finds more
  notes. The list of what comes next is in [RESEARCH.md](RESEARCH.md).
* [GuitarMidi-LV2](https://github.com/geraldmwangi/GuitarMidi-LV2) does a related job. Nothing of it was used here; the
  plan to analyse it, which waits for its author's permission, is in [docs/plans](../../docs/plans/guitarmidi-analysis.md).
