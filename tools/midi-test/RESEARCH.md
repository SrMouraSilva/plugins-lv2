# Range Octaver MIDI: research log

What was searched, read, tried and measured to make the two octavers tell notes apart better, what came out, and what is
left. It is for whoever continues the work: a person or a language model that was not there. How the plugin works **today** is in
[README.md](README.md); this file says how it got there and where it could go.

Last update: **27 December 2026**, branch `feature/upgrade-precision`.

**How to keep it up to date.** Every experiment gets a row in section 3, also when it fails: the question, the numbers, the
decision and the way to repeat it. Change the status in section 1, move what is done out of section 6, and correct a
conclusion in place when a later measurement overturns it, saying so (section 2 has an example). A new paper goes in section 5
with what we would take from it. Do not delete failed ideas: they are what saves the next person a week.

## 1. Where things stand

The aim, in order: **separate a range of notes** from the rest with little delay and little CPU; octave it; send MIDI.

| Subject | Status | Result |
|---|---|---|
| MIDI asked for as soon as a frame is complete | in the plugin (`7dfb4bf`) | median 46 → 42 ms with blocks of 128 |
| Rule for notes struck again | in the plugin (`33975c9`) | F1 +0.019 on GuitarSet, +0.008 on IDMT |
| A filter for each band in Range Out | in the plugin (`a4560d7`), as the **Heavy** mode (`5b30643`), off by default | separation +3 to +4 dB; about half as much audio processing again |
| More data (Guitar-TECHS) | tried, not adopted | mixed; no gain where it was to be decided |
| Heavier weights in training for hard notes | tried, not adopted | no gain; struck-again notes got worse |
| Harmonic layer (after Harmonica) | tried, not adopted | lower loss, same notes |
| Large teacher, distillation | stopped at the gate | teacher only +1.2 points; +3 were asked for |
| Memory for each note | tried, not adopted | a tie on the check set; fewer wrong notes everywhere, better on electric guitar and bass: the first to try again with more data |
| Weights for short and struck-again notes only | tried, not adopted | less of what it was meant to give: struck-again notes found fell from 0.617 to 0.579 |
| Hearing the end of a note sooner | studied | not for the audio; a small gain for MIDI, mixed on real playing |
| Only the sound after the pick | studied | large possible gain in polyphony, too many wrong notes as it is |
| YIN for one note at a time | in the plugin: **Single note**, off by default | median 42 → 29 ms on notes alone; more notes right on bass, a few more wrong ones on guitar solos; useless in chords |
| Hiding the latency of the synth | in the plugin: **Fade to synth**, off by default | the direct sound is heard until the note goes out |
| `Out` without the range, or without the lowest note | in the plugin (4.10): **Direct sound** on *No range*, off by default | the low note 15 to 22 dB down on real playing, the other notes untouched; its first 50 ms stay |
| A quicker octave for one note at a time: a frequency divider with a gate | in the plugin (4.11): **Mode** on *Quick* (the start only) and *Vintage* (the whole note) | the octave after 4 to 11 ms instead of 17 to 30 when a note starts from silence; wrong turns in the attack of low bass notes. With the bank taking over after some 30 ms, the sound that lasts is today's |
| Guessing a note before the network says it | studied | large gain in easy mixtures, but it leaks; not as it is |

**Never checked on a real unit:** sound, latency and CPU on a MOD Dwarf. Every CPU figure here is from an Apple M1.

## 2. How things are measured, and the traps

The scripts and the test sets are in [README.md](README.md) (section 4). In short: F1 for the notes, SI-SDR of Range Out against the
notes recorded alone for the separation, and the level of the partials for real playing.

Rules that were followed, and should be:

* A choice is made on GuitarSet player 04 (20 takes to tune, the other 40, `check`, to decide). The test sets only confirm.
* A training is run with **3 seeds** and medians are compared. The seed alone moves F1 by up to 1.3 points on `check` and 1.8 on
  GuitarSet: a smaller gain is not a gain.
* The network may not cost more than today's until the CPU has been measured on a Dwarf.

Traps that were fallen into:

* **The annotation of the single notes of IDMT is some 40 ms before the sound.** "Notes known 45 ms late cost almost nothing" was
  concluded from it on 27 December and was **wrong**: those notes were in fact on time. Counted from the sound, a late start is
  the main loss of Range Out (section 4.1). `study.py` cuts the notes where they sound; the "perfect notes" column of the README is
  still that of the annotation, that is, of a detector that knows a note 40 ms before it is heard.
* A lower validation loss did not mean more notes found (harmonic layer).
* Mixtures whose other notes were all *above* the range made the early guess look excellent; with lower notes it leaks (4.5).
  Always test a range with notes on both sides of it, and on real playing.
* Guitar-TECHS: its MIDI is 10 to 50 ms off, by a different amount in each file. `techs_sync.py` measures it.
* The electric guitar set is player 3 of Guitar-TECHS: a gain there after training on players 1 and 2 may be
  familiarity with those recordings.
* SI-SDR also punishes phase differences that may not be heard. Listen before deciding.

## 3. Experiments

### 3.1 Without training (26 December)

| Question | Result | Decision |
|---|---|---|
| Which mistakes does the detector make? | On GuitarSet 60 % of the missed notes were struck again while they sounded; of the false ones, 28 % were an octave or two away. With six notes at once 54 to 63 % are found | led to the next two rows |
| Does the block size matter? | Not for precision (377 of 378 notes with any block from 16 to 1024) nor CPU; it does for delay, and 5 ms were lost for nothing | fixed: 41, 42, 43, 46 ms with blocks of 64, 128, 256, 512 |
| Can thresholds alone help? | `on` 0.80 → 0.85, and a lower onset for a sounding note whose level rose 3 dB | adopted. 0.90, which looked better on the test sets, did not hold on player 04 |

### 3.2 Training (26 and 27 December)

F1 of the notes found within 1 s; median of 3 seeds unless said. `check` decides.

| Model | check | IDMT | GuitarSet 05 | electric | bass | Decision |
|---|---|---|---|---|---|---|
| **Today's recipe** (9,226 weights) | **0.827** | 0.862 | 0.889 | 0.762 | 0.857 | in the plugin (seed 1) |
| + Guitar-TECHS, a third of each batch | 0.823 | 0.872 | 0.883 | 0.783 | 0.869 | no: a tie or less where it is decided. The most useful of these if electric guitar matters more |
| Weight 2 on short notes, struck-again notes, and silence an octave, a twelfth and a semitone away | 0.823 | 0.874 | 0.883 | 0.757 | 0.885 | no: more careful, and struck-again notes found fell from 0.617 to 0.581 on `check` |
| Harmonic layer, same cost | 0.823 | 0.853 | 0.891 | 0.750 | 0.893 | no: notes in time on IDMT fell from 0.694 to 0.617 |
| Teacher: 276,000 weights, hears the future (1 seed) | 0.839 | 0.862 | 0.905 | 0.752 | 0.854 | +1.2 points, under the 3 asked for: **no distillation** |
| Memory for each note (GRU of 16; 10,170 weights) | 0.824 | 0.861 | 0.889 | 0.780 | 0.913 | no: a tie where it is decided, and struck-again notes 0.617 → 0.574 there. But of the notes sent more are right in the five sets (`check` 0.889 → 0.908, bass 0.842 → 0.910) |
| Weight 3 on short and struck-again notes only | 0.816 | 0.862 | 0.878 | 0.759 | 0.861 | no: worse where it is decided, and struck-again notes found fell from 0.617 to 0.579 on `check`, and in every other set (fewer false ones: 1.29 → 0.85) |

What it says: a model 30 times larger, that hears what comes next, hardly finds more notes in the same spectrum and data. **A
larger network is not the way.** The limit is in the data, the annotation or the spectrum.

### 3.3 The filter of Range Out (27 December)

Where the quality was lost, on 40 mixtures a range with the notes given (dB, SI-SDR):

| | E2–B2 | E2–E3 | C3–B3 |
|---|---|---|---|
| The plugin then | 4.5 | 3.7 | 5.6 |
| The plugin then, with *nothing to separate* | 9.3 | 7.0 | 12.5 |
| A similar bank whose bands are added with optimised weights, nothing to separate | 28.5 | 28.4 | 29.9 |
| Best possible gain for each band (it knows the answer) | 7.5 | 7.5 | 7.1 |
| The same with filters half as wide | 9.2 | 9.4 | 10.1 |
| Best possible 3 complex taps for each band (it knows the answer) | 13.5 | 12.7 | 12.9 |

So the bands were being put back together badly. Prototype in Python, 120 new mixtures, with the detector:

| Step | E2–B2 | E2–E3 | C3–B3 |
|---|---|---|---|
| Then | 2.5 | 2.6 | 2.7 |
| 1. Fixed least-squares weights, 6 ms late | 4.7 | 4.5 | 3.8 |
| 2. + a gain between 0 and 1 for each band | 4.5 | 4.1 | 4.3 |
| 3. + 3 taps for each band, 5 ms apart | **5.1** | **5.6** | **5.7** |

Better in 104 of the 120. Tried on the way: 6 ms is as good as 8 to 12 ms for the weights; 3 taps give most of what 4 give; 5 and
10 ms between taps are alike; a second list of notes with lower thresholds (0.5 / 0.3) adds about 1 dB, going lower does not. The C
version, its cost and the results on real playing are in the README (sections 2.1, 5.3 and 6). A trap it had: a likely note at a
harmonic of a real one stole its power; it now needs the MIDI list to confirm it.

## 4. The study of four improvements (27 December)

The four ideas came from comparing with two monophonic bass plugins (section 5.3). They were measured **before** writing any C, on
notes recorded alone, cut where they sound, 1 to 6 at once: `python3 tools/midi-test/study.py <part>`.

### 4.1 What a late start costs, and what a wrong end costs

SI-SDR of Range Out (Heavy, range E2 to E3) by number of notes at once:

| Notes for the filter | 1 | 2 | 3 | 4 | 6 |
|---|---|---|---|---|---|
| **the detector** (a note is known 56 ms after it sounds) | 9.5 | 7.1 | 6.3 | 4.0 | 1.8 |
| right notes, at once | 14.5 | 11.8 | 11.8 | 9.9 | 7.7 |
| right notes, 20 ms late | 13.2 | 10.3 | 10.1 | 8.9 | 7.2 |
| right notes, 40 ms late | 9.9 | 8.1 | 8.3 | 7.3 | 5.7 |
| right notes, 70 ms late | 7.0 | 5.5 | 6.2 | 4.9 | 3.8 |

Every 10 ms sooner is worth about 1 dB. Putting only the **ends** right gives −0.8 to +0.8 dB. (Other mixtures of the
same kind: detector 9.2, 7.1, 6.2, 4.0, 2.1; ends right 8.4, 6.3, 6.1, 4.8, 2.6; ends and starts right 14.3, 11.7, 11.7, 9.5, 5.9.)

### 4.2 Hearing that a string was damped

Rule: the note ends when its level falls 6 dB in 40 ms, and not before it is 20 dB under its peak (chosen on 80 mixtures).

| MIDI note-off against the true end | today | with the rule |
|---|---|---|
| Damped notes, median | 119 ms late | 67 ms late |
| Notes left to ring, ended over 60 ms too early | 18 % | 4 % |
| Range Out | – | +0.0 to +0.5 dB |

| Real playing: time on the right notes (frame F1) | today | damping alone | with the rule |
|---|---|---|---|
| GuitarSet 05 | 0.816 | 0.819 | 0.817 |
| IDMT | 0.705 | 0.710 | 0.714 |
| electric guitar | 0.770 | 0.757 | 0.833 |
| electric bass | 0.416 | 0.416 | 0.389 |

**Verdict: not for the separation, and not yet for MIDI.** It would shorten the tails of a synth, but it gains on one set and loses on
another. (The bass figures are low for every version because of its annotation.) The part of holding a note is what helps the
electric guitar and hurts the bass: try it by register.

### 4.3 Only the sound after the pick

A note struck while others ring, against the same note struck alone. "What was added": the network is given the spectrum with what
rang just before taken out. **The moment of the pick was given**, a real system has to find it.

| Notes at once | heard within 100 ms: today / what was added / alone | median delay | wrong notes for each pick |
|---|---|---|---|
| 2 | 76 / 88 / 100 % | 56 / 56 / 46 ms | 0.03 / 0.09 / 0.00 |
| 3 | 65 / 88 / 100 % | 66 / 56 / 46 ms | 0.11 / 0.28 / 0.00 |
| 4 | 55 / 86 / 98 % | 76 / 56 / 46 ms | 0.12 / 0.36 / 0.02 |
| 6 | 22 / 81 / 99 % | 106 / 66 / 46 ms | 0.07 / 0.61 / 0.00 |

**Verdict: the best lead for polyphony, but not as it is.** Notes that ring are what makes the detector late and deaf, and the network
was never trained on such a spectrum, which explains part of the wrong notes. Next step: give it to the network as one more input
and train. It is most useful in arpeggios and melodies over chords: 32 % of the notes of GuitarSet start while another sounds.

### 4.4 YIN for one note at a time

Our own YIN (window 15 ms, threshold 0.2, same note three times 5 ms apart), against the network and the lowest note the filter bank follows.

| | YIN | network | filter bank |
|---|---|---|---|
| One note, E2 to B2: median, 9 in 10 within | **30**, 51 ms | 50, 70 ms | 70, 96 ms |
| One note, C3 to B3 | **25**, 40 ms | 40, 60 ms | 38, 51 ms |
| One note, E1 to B1 (guitar slowed down) | **50**, 75 ms | 80, 97 ms | 95, 116 ms |
| One note, B0 to D#1 (guitar slowed down) | **70**, 135 ms | not heard | 30 % heard |
| Lowest of 2 notes, heard within 300 ms | 22 % | 100 % | 100 % |
| Lowest of 3 | 10 % | 90 % | 100 % |
| Lowest of 4 | 8 % | 92 % | 100 % |
| Lowest of 6 | 0 % | 72 % | 100 % |
| Real bass lines, time on the right note in the middle of the notes | 80 % | 81 % | 67 % |

**Verdict: worth it as an explicit mode for single notes** (bass, solos): 15 to 30 ms sooner, and the only way to the B string. In a chord
of 2 to 4 notes it says a wrong note first in 32 to 60 % of the cases, so it must not decide by itself when to be used. The filter bank finds the lowest note of
a chord more often than the network (98 against 75 % of the time with six notes), but it always says a wrong one during the attack. Not
checked: a real five-string bass; the notes under E2 are slowed-down guitar.

### 4.5 Guessing the note before the network says it

It came out of 4.1. The spectrum is ready some 30 ms before the network answers. Guess: a note of the range whose fundamental rose 6 dB in
50 ms, is louder than its neighbours and within 20 dB of the loudest band counts as likely for 80 ms.

| | network alone | with the guess |
|---|---|---|
| Mixtures, other notes above the range: 1, 2, 3, 4, 6 notes | 9.5, 7.1, 6.3, 4.0, 1.8 dB | 15.0, 7.0, 9.1, 4.8, 2.5 dB |
| Mixtures, other notes on both sides: E2–B2, E2–E3, C3–B3 | 5.7, 5.8, 6.0 dB | 6.3, 6.1, 5.0 dB |
| Real playing, first 120 ms, harmonics of the notes of the range | −2.0 dB | −0.7 dB |
| Real playing, first 120 ms, **other notes** let through (above −12 dB) | **3 %** | **17 to 23 %** |

**Verdict: not as it is.** It lets the attack of other notes in, mostly the harmonics of lower ones. It is almost free, so a stricter guess
is worth another try: ask for the 2nd and 3rd harmonics to rise too, refuse a note at a harmonic of a stronger lower rise, or
use it only in the single-note mode.

The network asked at once (the model without the 20 ms of waiting) as the source of the likely notes: the same as today
(better in 45 %, worse in 35 % of the mixtures).

### 4.6 Hiding the latency

Time for a note alone to reach half of its level at the input (median):

| | input | Range Out, Normal | Range Out, Heavy | MIDI (9 in 10 within) |
|---|---|---|---|---|
| E2 to B2 | 8 ms | 78 ms | 61 ms | 66 ms (76) |
| C3 to B3 | 6 ms | 45 ms | 55 ms | 46 ms (66) |

**Verdict: it works with the direct sound, not with Range Out,** whose attack grows as the note is recognised and arrives when the MIDI
does. A fade from the direct sound to the synth is good for a single line. In chords one fade for everything would mute the attack of
new notes: 9 to 19 % of the notes of a range start while another of it sounds. It belongs in the single-note mode, with YIN.

### 4.7 What to do with it

1. **Single-note mode**: YIN, the B string, and a fade from the direct sound. **Done** (4.8).
2. **What the pick added, as an input of the network**, and train again with 3 seeds. The largest possible gain in polyphony.
3. **A stricter early guess** for the Heavy filter. Up to 5 dB are there, if it can be made not to leak.
4. The rule for damped strings, by register, for MIDI only.

### 4.8 The single-note mode, built

`midi-octaver/single.c`; numbers in the README (2.4, 5.1, 5.6). What was learnt on the way, on the solos of player 04:

* With the rules of the study (4.4) it was fast but nervous: 74 % of the notes it sent were right. What helped: asking for ten looks in a row
  when nothing was picked, and not letting the tail of a note that ended start it again. 84 % after that.
* The optimum is flat: no value of the tuning moves the score by more than 0.015 around the chosen one. Of ties, the quicker was taken.
* Most of the wrong notes that are left are at the change of a note, a semitone or two away (slides the annotation counts as one note), or an
  octave away.
* The gain is not the same everywhere: 11 ms on notes alone from E2 to B2 and 18 ms from C5 up; only 8 ms on one synthetic note (E3).

Left to try: a real five-string bass; the likely note of the first look as a source for the Heavy filter; and telling a chord from a note to
choose the detector by itself (the study says YIN alone cannot).

### 4.9 The single-note detector for the lowest note of a chord

Asked: could the lowest note go to MIDI, the synth and Range Out by YIN, and the rest of the chord on its own way? The sound is cut at the top
of the range (Butterworth, order 8) before YIN hears it. `lowest_in_chords.py`; share of the time on the right note / notes found in 200 ms:

| Range | YIN as it is | YIN, cut | network + *Lowest only* |
|---|---|---|---|
| Chords made of single notes, E2–A2 | 10 / 2 % | **79 / 88 %** | 68 / 74 % |
| E2–B2 | 10 / 2 % | 71 / 75 % | 68 / 74 % |
| E2–E3 | 11 / 2 % | 48 / 51 % | **67 / 74 %** |
| Real accompaniment, E2–A2 | 24 / 42 % | 52 / 74 % | **87 / 91 %** |
| E2–B2 | 27 / 46 % | 56 / 71 % | **87 / 93 %** |
| E2–E3 | 30 / 48 % | 56 / 71 % | **83 / 92 %** |

**Verdict: no.** The cut makes YIN several times better, and on clean chords with a narrow range it even wins, but on real playing the network
is far ahead. What the request needs exists for the most part (*Lowest only* with the range). What is missing is an output with
**the rest, without the low note**. Not tried: YIN to say the note first and the network to confirm or correct it. (A note already
sounding counts as found at once, so the latencies the script prints for real playing are not those of `latency.py`.)

### 4.10 `Out` without the low note

The bands of the Heavy mode add up to the input again 6.7 ms late, so the input, that much late, **minus Range Out** is the guitar without the
range; with *Lowest only*, without its lowest note. `rest.py` makes it from the built plugin with its own detector (the subtraction is the only
part outside). Real playing (GuitarSet, player 05), level of the partials against the input:

| Range | fundamentals of the range | their harmonics 2–4 | other notes |
|---|---|---|---|
| E2–B2 | −22.6 dB | −14.9 dB | 0.0 dB |
| E2–E3 | −21.1 dB | −17.2 dB | 0.0 dB (a tenth of them below −0.6) |

Strummed chords of a low note (E2–A2) and 1 to 3 above C3. What is left of the low note, plus what is wrong in the others, against the level of
the low note, by the time since the pick; and SI-SDR of the rest against the others alone (2.2 dB if nothing is done):

| | 0–50 ms | 50–150 ms | 150–800 ms | SI-SDR |
|---|---|---|---|---|
| The plugin's detector | −0.4 dB | −2.6 dB | −6.3 dB | 6.2 dB |
| Notes known 40 ms after the pick | −1.5 dB | −7.8 dB | −9.0 dB | 9.0 dB |
| Notes known at the pick | −3.6 dB | −7.8 dB | −9.0 dB | 10.3 dB |
| A high-pass at the top of the range (only the low note's level) | −0.6 dB | −0.5 dB | −0.8 dB | – |

* The two tables do not contradict each other: the first leaves out the partials that two notes share, and most chords share some.
* When there is no low note, the rest is the input (SI-SDR 37 to 40 dB): nothing else is damaged.
* A plain filter does nothing useful: a low string is mostly harmonics, and they are above the range.
* The **attack stays in**: for some 50 ms nobody knows which note it is. It is heard as a pick without a body. Muting it would mute the pick of
  the whole chord.

**Built on 27 December** as the state *No range* of the port `direct_sound`; the default stays the whole sound, which is what the user wants in the
guitar amp. The figures above are now those of the plugin's own `Out`, and are the same as the prototype's. It is 6.7 ms late and costs 0.27 % of an
M1 core while it is on. A sooner detector would be worth 3 dB here. Not judged by ear by a musician yet; `rest.py --listen FOLDER` writes examples.

### 4.11 A quicker octave for one note at a time

Asked: can the octave down come sooner with **Mode** on *Single*? The input goes straight to a low-pass (order 4, two semitones *under* the top of
the range) and a frequency divider, with no filter bank; YIN closes a gate on the notes outside the range. `fast_octave.c` and `fast_octave.py`,
outside the plugins; the answer of YIN counts 128 samples late. Settings chosen on lines put together from single notes (others than
those below); nothing was chosen on real playing. "Sooner" depends on who opens the gate:

* **when YIN is sure**: later than the bank (26 to 48 ms), so of no use;
* **at the pick** (a rise of the treble): quick after silence, but the pick of a note after another is often missed (22 to 38 ms);
* **at a rise of the level inside the range**, after the low-pass (9 dB): the best, below.

Lines of single notes (guitar, and the same at half speed as a bass), median and 9 in 10. "Heard": how long a note outside, after
another one outside, stays over -12 dB.

| Range | plugin, after silence | divider | plugin, after a note outside | divider | plugin, heard | divider |
|---|---|---|---|---|---|---|
| Guitar E2–B2 | 24, 49 ms | **5**, 27 | 24, 44 ms | **10**, 32 | 3 ms | 4 |
| E2–E3 | 21, 41 ms | **4**, 25 | 19, 35 ms | **7**, 31 | 1 ms | 4 |
| C3–C4 | 17, 32 ms | **4**, 23 | 16, 37 ms | 18, 29 | 26 ms | 14 |
| Bass E1–B1 | 30, 88 ms | **11**, 60 | 49, 87 ms | 39, 60 | 9 ms | 6 |
| E1–E2 | 22, 63 ms | **10**, 45 | 28, 69 ms | 26, 52 | 7 ms | 6 |

Real playing (bass lines of IDMT, solos of GuitarSet player 05), notes that sound alone, from 60 ms after their start:

| Range | octave there, plugin / divider | energy where it belongs | wrong turns of the divider | leak of other notes |
|---|---|---|---|---|
| Bass E1–B1 | 100 / 98 % | 94 / 90 % | 13.1 % | −19.4 / −19.7 dB |
| Bass E1–E2 | 100 / 98 % | 94 / 91 % | 10.7 % | −18.5 / −18.2 dB |
| Guitar E3–E4 | 100 / 100 % | 94 / 92 % | 1.8 % | −27.6 / −26.1 dB |
| Guitar C3–B3 | 99 / 98 % | 91 / 86 % | 5.4 % | −29.4 / −27.8 dB |

* In the **first 80 ms** the divider turns at the wrong time more often: 3 to 10 % of the turns on guitar, 25 to 33 % on the slowed-down bass. The time
  that is won is there, so this has to be judged by ear.
* A turn is not believed sooner than 0.8 of the period YIN told: with a softer filter (order 2) that takes the wrong turns on bass from 23–25 to
  9–10 %. A filter that follows the note gave less.
* With no gate at all, the low-pass alone leaves 13 to 16 dB of leak, and notes *under* the range come through whole.
* CPU: 0.20 % of an M1 core with YIN, against 0.41 % for the bank alone.
* Only for the octaves down, one note at a time, and the sound is that of an OC-2. *Vintage* of Range Octaver, the divider after the
  bank, is in between (10 to 17 ms after silence).

**The divider for the start only, then the bank** (*divider, then the plugin*; the octave of the built plugin is the second half). At a rise inside the
range the divider plays; when the level of the bank reaches half of the divider's (compared over 10 ms, never before 10 ms nor after 80), they
cross in 10 ms. The bank comes in the way round that adds to the divider (an octave down is as right upside down); after that, the two
are 10 to 39 degrees apart (median, by the line; 9 in 10 within 48), so no hole appears. A note that starts with no rise stays with the bank, as today.

| Range | after silence: plugin / combined | after a note outside | divider plays | octave's energy in the first 100 ms: plugin / divider / combined | lowest level in 150 ms, 1 in 10: plugin / combined |
|---|---|---|---|---|---|
| Guitar E2–B2 | 24 / **5 ms** | 24 / **12 ms** | 27 ms | 90 / 97 / 91 % | −20 / −7 dB |
| E2–E3 | 21 / **5 ms** | 19 / **7 ms** | 32 ms | 92 / 98 / 87 % | −18 / −10 dB |
| C3–C4 | 17 / **4 ms** | 16 / 12 ms | 25 ms | 94 / 97 / 94 % | −13 / −8 dB |
| Bass E1–B1 | 30 / **12 ms** | 49 / 38 ms | 37 ms | 76 / 86 / 81 % | −30 / −18 dB |
| E1–E2 | 22 / **11 ms** | 28 / 23 ms | 36 ms | 82 / 90 / 83 % | −31 / −20 dB |

* On real playing the notes, from 60 ms on, measure as the plugin's: the octave is there in 99 to 100 % and 91 to 94 % of the energy is where it belongs.
  The leak is 0.8 to 1.5 dB more than the plugin's (−17.1 to −27.9 dB).
* The settings hardly matter (`--tune-combined`): the bank arriving at 35 to 90 % of the level, crossing in 5 to 20 ms.
* The wrong turns of the attack are still there, as it is the divider that plays it; crossing costs some of the purity of the first 100 ms (E2–E3 most).
* CPU: YIN and the bank run already in *Single*; the divider and its low-pass come on top (all of the prototype with YIN: 0.20 % of an M1 core).

**Verdict: the combined way is the one to build, if the attack convinces by ear.** It gives the delay of the divider and the sound of today for all but some
30 ms. `fast_octave.py --listen FOLDER` writes examples. Not checked: a real bass with known instants of the picks, a Dwarf, a
musician's ears; the octave up cannot gain from it.

**Built on 27 December** (the user's request) as two values of the port `mode`, both with YIN: *Quick*, the divider and then the bank, and *Vintage*, the
divider alone. `octaver/divider.c`, at the rate of the bank (9.6 kHz) and before its way up, so there is one low-pass more to compute and no more. What
is not as in the prototype:

* The bank comes in at a **turn** of the divider: its octave is then at its peak, so the sign of the bank says which way round it is.
* **Two octaves down** divides the octave down again where that one goes up through zero (the *Vintage* of Range Octaver divides the input
  by four, and most of what comes out is at 3/4 of the frequency). Each octave crosses over by itself.
* What the low-pass takes from the high notes of the range is given back once the note is known. It must be left out for notes outside the range: when
  it stayed on, the leak was 1 to 2 dB more.

The built plugin (`fast_octave.py`), median after silence / after a note outside; leak on real playing:

| Range | Single | Quick | Vintage | | leak: Single | Quick | Vintage |
|---|---|---|---|---|---|---|---|
| Guitar E2–B2 | 24 / 24 ms | 6 / 12 | 7 / 13 | Bass E1–B1 | −19.4 dB | −17.7 | −18.2 |
| E2–E3 | 21 / 19 ms | 6 / 8 | 6 / 8 | Bass E1–E2 | −18.5 dB | −16.9 | −16.8 |
| C3–C4 | 17 / 16 ms | 4 / 12 | 5 / 18 | Guitar E3–E4 | −27.6 dB | −26.4 | −23.9 |
| Bass E1–B1 | 30 / 49 ms | 12 / 38 | 13 / 42 | Guitar C3–B3 | −29.4 dB | −27.3 | −25.5 |
| E1–E2 | 22 / 28 ms | 12 / 23 | 12 / 28 | | | | |

From 60 ms on, Quick measures as Single (99 to 100 % of the notes, 91 to 94 % of the energy where it belongs); Vintage 98 to 99 % and 86 to 92 %. The whole
plugin takes 1.44 % of an M1 core in Single, 1.48 % in the other two.

## 5. What was read

"Opened": the text was fetched and the passages that matter were read. "Seen": only the search result. Read the paper before relying on a
"seen" one.

### 5.1 Telling the notes

| Work | Depth | What it gives us | Limits |
|---|---|---|---|
| [basic-pitch](https://arxiv.org/abs/2203.09893) (Spotify, 2022; [code and weights](https://github.com/spotify/basic-pitch), Apache 2.0) | opened | harmonic stacking, separate outputs for sounding and starting; our comparison | its spectrum needs hundreds of ms on low notes; about 16,800 weights that only fit that spectrum |
| [Harmonica](https://arxiv.org/abs/2609.04640) (2026) | opened | harmonics combined in several layers. *Nano*, 26,000 weights: 0.86 against basic-pitch's 0.78 on GuitarSet | not real time, 32 ms frames. Our causal version of the layer did not help (3.2) |
| [Low-latency transcription with band-split RNN and lookahead](https://zenodo.org/records/25466448) (ISMIR 2026) | opened | recurrent memory for each note; the reason for our memory test | 9 million weights, 94 ms; on guitar 92 → 79 % without the future |
| [System adaptations for minimum latency piano transcription](https://arxiv.org/abs/2509.07586) (Hu et al., 2025) | opened | how to turn an offline model into one of minimum latency | piano only |
| [Generalizability to tone and content, amplified electric guitar](https://arxiv.org/abs/2504.07406) (2025) | opened | training with many amplifiers and tones: **not tried yet** | a Transformer; only the data technique is of use |
| [Onsets and velocities, real-time piano](https://arxiv.org/abs/2303.04485) | opened | small convolutional real-time model | piano |
| Klapuri, *Multiple fundamental frequency estimation by summing harmonic amplitudes*, ISMIR 2006 | used | our comparison without a network (`dsp`) | many false notes |
| de Cheveigné and Kawahara, *YIN*, 2002 | used | section 4.4 | one note at a time |
| [Real-time technique recognition in a smart guitar](https://link.springer.com/article/10.1186/s13636-025-00413-6), [percussive techniques](https://arxiv.org/abs/2307.07426) | seen | fast decisions from the attack | technique, not pitch |
| [Polyphonic pitch tracking embedded system](https://nime.org/proceedings/2018/nime2018_paper0027.pdf) (NIME 2018) | seen | real-time tracking on small hardware | – |

### 5.2 Separating and filtering

| Work | Depth | What it gives us | Limits |
|---|---|---|---|
| Thuillier, [Real-time polyphonic octave doubling for the guitar](https://aaltodoc.aalto.fi/items/6fd2cfc9-db61-4b0a-b11f-ea8c2925509f) (thesis, Aalto) | used | the filter bank of both octavers; still the best method we found for guitar | – |
| [Deep Filter-bank Equalizer](https://arxiv.org/abs/2202.06764) | seen | a small network that gives a gain for each band of a low-latency bank: **not tried**, our gains are computed from the notes | speech |
| [Music source separation on a low-power audio DSP](https://arxiv.org/abs/2609.12201) (2026) | opened | short complex filters for each band, from the past only; behind the 3 taps of Heavy | gained only 0.38 dB there without latency; ours comes from knowing the notes |
| [HS-TasNet](https://arxiv.org/abs/2402.17701), [practical low-latency separation](https://arxiv.org/abs/2511.13146) | seen | – | HS-TasNet: 23 ms and at least 16 million weights |
| [Sliding with a constant Q](http://legacy.spa.aalto.fi/dafx08/papers/dafx08_63.pdf) (DAFx 2008), [rt-cqt](https://github.com/jmerkt/rt-cqt) | seen | – | close to what our bank does already |
| [Asymmetric windows for low latency](https://arxiv.org/abs/2106.11794), [minimum-latency time-frequency analysis](https://arxiv.org/abs/1606.09047) | seen | could shorten the wait on low notes: **not tried** | speech |
| [Synchrosqueezing](https://arxiv.org/abs/0912.2437) | seen | – | the detector already gets the energy moved to the measured frequency |
| [Guitar string separation with NMF](https://www.semanticscholar.org/paper/Guitar-String-Separation-Using-Non-Negative-Matrix-Senvaityte-Pauwels/9aa8542c1b72b375087892fbf60a4d58372cd56a) | seen | the fit of the powers in Heavy is of the same family | offline |

### 5.3 Other plugins

| Project | Licence | What we took |
|---|---|---|
| [JTBassMIDI](https://github.com/jtemple967/JTBassMIDI) and the [version of awkinnunen](https://github.com/awkinnunen/mod-plugin-builder/commit/9807cbe3d80c83b1dc0a618706b9dc6c32312517) | GPL-3 | **the four ideas of section 4, no code**: our licence is Apache 2.0 and theirs does not allow copying into it. One note at a time. By their own synthetic test, 43 ms on the E string of a bass and 53 ms on the B |
| [GuitarMidi-LV2](https://github.com/geraldmwangi/GuitarMidi-LV2) | – | nothing: do not analyse it before its author allows it ([plan](../../docs/plans/guitarmidi-analysis.md)) |

**A summary on modelling the Boss OC-3 and OC-5** (written by an AI search, brought by the user, 27 December). Its claims about what is inside the
pedals are guesses: Boss's page says what they do (Vintage recreates the mono OC-2; Range on *Lowest* octaves only the lowest note of a chord), not how, and
the OC-3 service notes it cites could not be found by a search. What it recommends, against what is known here:

| Recommended | Here |
|---|---|
| Zero crossings and flip-flops for the OC-2 sound | *Vintage* of Range Octaver has them, after the filter bank. **New idea from it: section 6, item 9** |
| YIN after a low-pass filter for the lowest note | tried with the cut at the top of the range (4.9): 52 to 56 % of the time on the right note in real playing, the network 83 to 87 %. A cut that follows the note was not tried |
| TD-PSOLA for the octaves of chords | no: it needs the period of *one* note. And "under 5 to 10 ms" does not hold on low notes: one period of E2 lasts 12 ms, of B0 32 ms |
| Phase vocoder or granular for the octave up | no: long windows on low notes. The bank doubles the phase of each band with no extra delay |
| "Networks cannot track chords fast enough" | true for the sound, which never waits for ours; not for MIDI and for helping the separation |
| Models of the analogue stages, Drive | not our aim: we do not copy a pedal |

### 5.4 Data

| Set | What it is | Licence | Use here |
|---|---|---|---|
| [GuitarSet](https://zenodo.org/records/3371780) | acoustic guitar, 6 players | CC BY 4.0 | training (00 to 03), choice (04), test (05) |
| [Guitar-TECHS](https://zenodo.org/records/14963133) | electric guitar, direct and amplified, about 5 h | CC BY 4.0 | players 1 and 2 tried for training, player 3 for the test |
| [IDMT-SMT-Guitar](https://zenodo.org/records/7544110) and [bass lines](https://zenodo.org/records/7544099) | guitar; 17 bass lines | restrictive (NC-ND): **test only** | tests, and the single notes of the mixtures |
| [IDMT-SMT-Bass](https://zenodo.org/records/7188892) | 3.6 h of single bass notes | CC BY-NC-ND: test only | not used yet; would replace the slowed-down guitar of 4.4 |
| [Slakh2100](https://zenodo.org/records/4599666) | synthesised, with bass and guitar, 104 GB | CC BY 4.0 | not tried: the first candidate for bass in training |
| [FiloBass](https://zenodo.org/records/10069709) | 48 jazz double bass lines | CC BY 4.0 | not tried; check audio and annotation |
| [EGDB](https://ss12f32v.github.io/Guitar-Transcription/) | 240 tablatures, electric guitar, several tones | not found | not used |
| [GOAT](https://arxiv.org/abs/2509.22655) | almost 6 h of guitar | research, on request | not used |
| [GAPS](https://arxiv.org/abs/2408.08653) | 14 h of classical guitar | audio from YouTube | not used: rights unclear |

### 5.5 Searches made

In December 2026: causal and streaming guitar transcription; lightweight versions of basic-pitch; guitar and bass datasets and their licences;
polyphonic octave with filter banks; sliding DFT and constant Q; short complex filters for each band; reassignment and
synchrosqueezing; separation of guitar strings; low-latency windows; fast onset of guitar notes; works that cite Harmonica.

## 6. What is left

**To finish this version**

1. Listen to **Direct sound** on *No range* (4.10): do the attacks that stay disturb?
2. On a MOD Dwarf: CPU of Normal, Heavy and the network, latency, and how it sounds. **Everything about size and cost waits for this.**
3. Build for the Dwarf and run `tools/octaver-test/test_dwarf_binaries.sh`; run the address sanitizer on Linux (it hangs on this macOS).
4. Listen to Normal and Heavy side by side.

**To make it better**, in order: the four points of 4.7, then

5. Bass in training: part of Slakh2100, or FiloBass; with the memory for each note (3.2).
6. Amplifiers, pickups and noise applied to the audio before the spectrum. Today only the finished spectrum is varied.
7. A network that gives the gains of the bands and learns to separate, instead of telling notes.
8. Whether the Heavy filter would help the octaves too. Only Range Out was measured.
9. Listen to *Quick* and *Vintage* (4.11), above all to the pick on low bass notes. If it is too rough: a steadier start of the divider there.

**What is known to be missed:** notes above E5 on electric guitar (26 % found), chords of six notes (32 %), notes under 80 ms (24 %).

**Do not repeat without a new reason:** a larger network on the same data and spectrum; distillation from basic-pitch (it finds
fewer notes than ours on IDMT); another transform; large separation networks.

**What news would change these decisions:** a causal guitar model under about 50,000 weights that beats 0.87 on IDMT without training on
it; a public bass or electric guitar set with audio and exact annotation under a free licence; a filter bank with better
resolution at the same delay under 200 Hz; separation of notes, not instruments, in under 20 ms.

## 7. Repeating it

| What | How |
|---|---|
| Data | `fetch_data.py`; `techs_sync.py` for Guitar-TECHS |
| Train | `train.py --seed N [--techs 0.33] [--hard 2] [--beside 1] [--kind harmonic \| memory \| teacher]` |
| Notes | `evaluate.py activations`, `tune`, then the report (its header) |
| Separation | `separation.py oracle net-d2 dsp --only mixtures`; real playing: `playing.py` |
| The study | `study.py ends \| ends-played \| starts \| guess \| ring \| lowest \| hide` (1 to 5 minutes each) |
| The filter in Python, 12 examples to listen to | `data/filter-prototype/`, only on the computer where it was made (not in the repository) |

A new experiment, as a row of section 3 or a part of section 4: *question; what was compared and on which data; number of
seeds or cases; numbers; decision; command*.
