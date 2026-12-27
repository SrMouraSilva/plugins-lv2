# Range Octaver MIDI — User Manual

Range Octaver MIDI **separates the notes you choose from the rest** of your guitar or bass. Set the lowest and the highest note
of a **range**: play a chord, and the notes inside the range come out **on their own jack**, as you played them. They can also
get an **octave** below or above, and they leave as **MIDI notes** for a synthesizer.

It listens to what you play with a small neural network, after the ideas of Spotify's
[basic-pitch](https://github.com/spotify/basic-pitch), to know which notes are sounding. **The sound never waits for it.**

![Range Octaver MIDI on the pedalboard](images/panel.webp)

![Range Octaver MIDI in use: the range is set, the notes that are heard light up, the neck view, the range level, MIDI is transposed and sends every note](images/range-octaver-midi-demo.webp)

## 1. Quick start

You need a guitar (or a bass) and a pedalboard with an audio input and an output. For MIDI, a synthesizer plugin or a MIDI output.

1. **Add Range Octaver MIDI** to your pedalboard and put it **first in the chain**, right after your guitar input.
2. **Connect `Out`** to the rest of your chain. Play a low chord: the bass notes now have an octave below.
3. **Set the range.** Press **−** and **+** beside **From** and **To**, or tap and drag on the map of notes: the nearer end of the
   range goes to your finger. It starts at **B0 to B2**.

    ![Step 3: the two ends of the range and the map of the notes](images/step-range.webp)

4. **Take the range on its own.** Connect **Range Out** (the third jack) to another chain, such as a bass amp. The **Range** knob
   sets its level and **Harm.** how much of the tone of each note it keeps.

    ![Step 4: the level of Range Out and the harmonics](images/step-range-out.webp)

5. **Detect** is **On**: the notes it hears light up on the map and are written under **Heard**.

    ![Step 5: the Detect key](images/step-detect.webp)

6. **Play a synthesizer.** Connect **MIDI Out** (the lower jack) to a synth. **Range** sends the notes of the range, **All**
   everything that is heard; **Transpose** moves them by semitones (−12 for a bass an octave below).

    ![Step 6: MIDI and transpose](images/step-midi.webp)

> [!TIP] A clean signal
> The notes are heard best before distortion, modulation and delay. Put them after, on any of the outputs.

## 2. The plugin on the pedalboard

<figure class="annotated">
<div class="stage">
<img src="images/panel.webp" alt="The Range Octaver MIDI panel">
<span class="pin" style="--x:72.0%;--y:2.4%">1</span>
<span class="pin" style="--x:5.5%;--y:14.0%">2</span>
<span class="pin" style="--x:72.0%;--y:14.0%">3</span>
<span class="pin" style="--x:72.0%;--y:42.1%">4</span>
<span class="pin" style="--x:14.2%;--y:54.9%">5</span>
<span class="pin" style="--x:23.3%;--y:54.9%">6</span>
<span class="pin" style="--x:32.3%;--y:54.9%">7</span>
<span class="pin" style="--x:52.5%;--y:54.9%">8</span>
<span class="pin" style="--x:70.8%;--y:54.9%">9</span>
<span class="pin" style="--x:37.2%;--y:72.0%">10</span>
<span class="pin" style="--x:16.4%;--y:72.0%">11</span>
<span class="pin" style="--x:61.3%;--y:72.0%">12</span>
<span class="pin" style="--x:39.2%;--y:90.7%">13</span>
<span class="pin" style="--x:72.0%;--y:90.7%">14</span>
<span class="pin" style="--x:83.4%;--y:81.0%">15</span>
<span class="pin" style="--x:1.6%;--y:48.1%">16</span>
<span class="pin" style="--x:95.2%;--y:14.5%">17</span>
<span class="pin" style="--x:95.2%;--y:28.3%">18</span>
<span class="pin" style="--x:95.2%;--y:42.2%">19</span>
<span class="pin" style="--x:94.4%;--y:56.0%">20</span>
<span class="pin" style="--x:52.5%;--y:3.6%">21</span>
<span class="pin" style="--x:49.0%;--y:72.0%">22</span>
<span class="pin" style="--x:26.8%;--y:72.0%">23</span>
<span class="pin" style="--x:71.6%;--y:72.0%">24</span>
<span class="pin" style="--x:75.8%;--y:60.6%">25</span>
</div>
<figcaption>Range Octaver MIDI with the range E2 to E3, hearing an E2 and a B2.</figcaption>
</figure>

Each of the six keys has the words of its options: the brighter one is what it does now, and a tap anywhere on the key goes to the next.
**Mode** and **Direct** have more than two, so they write only the one in use, with a dot for each, and change colour. **Mode**: amber on **Chords**, violet
on **Single**, green on **Quick**, coral on **Vintage**. **Direct**: violet on **Full**, amber on **No range**, blue on **Fades**.

| Item | What it does |
|---|---|
| <span class="num">1</span>**Heard** | The notes of the range that are heard, from the lowest. With **Detect** off it says **Lowest** and shows the lowest note found from the sound. It only shows. |
| <span class="num">2</span>**From** | The lowest note of the range. |
| <span class="num">3</span>**To** | The highest note of the range. Both ends are included. |
| <span class="num">4</span>**Map of the notes** | Amber inside the range, white on the notes that are heard. Tap or drag: the nearer end of the range follows. **Keys** or **Neck** above it change how it looks. |
| <span class="num">5</span>**Direct** | The level of your own sound on `Out`. From Off to +12 dB. |
| <span class="num">6</span>**Range** | The level of `Range Out`. |
| <span class="num">7</span>**Harm.** | How much of the harmonics of the notes of the range is heard in `Range Out`. 100 % is the whole note, 0 % its fundamental alone; the octaves are made without them. Needs Detect on. |
| <span class="num">8</span>**−2 oct, −1 oct, +1 oct** | The level of each octave voice of the range, from Off to +12 dB. Only −1 oct is on at first. |
| <span class="num">9</span>**Tone** | A low-pass filter on the octaves only, from 100 Hz (dark) to 4 kHz (open). |
| <span class="num">10</span>**Take** | **All** the notes of the range, or only the **Lowest** one playing, in the audio and in MIDI (Range). |
| <span class="num">11</span>**Detect** (Note detection) | **On** listens for the notes, to separate them better. |
| <span class="num">12</span>**Octaves** (Split outputs) | Which jacks the octaves leave by. **Out + Oct**: `Out` and `Octave Out`. **Oct only**: `Octave Out` alone. |
| <span class="num">13</span>**MIDI** | What `MIDI Out` sends: **Off**, the notes of the **Range**, or **All** that are heard. |
| <span class="num">14</span>**Transpose** | Semitones added to the MIDI notes, from −36 to +36. |
| <span class="num">15</span>**On** | The footswitch and its light (MOD's bypass). Off, `Out` is your input, the other outputs are silent and the MIDI notes end. |
| <span class="num">16</span>**In** | The audio input. |
| <span class="num">17</span>**Out** | Your direct sound, with the octaves unless **Octaves** is on Oct only. |
| <span class="num">18</span>**Octave Out** | The octaves alone, always. |
| <span class="num">19</span>**Range Out** | The notes of the range alone, at their own pitch. |
| <span class="num">20</span>**MIDI Out** | The notes as MIDI. |
| <span class="num">21</span>**Keys / Neck** | What the map looks like. It changes nothing in the sound and is saved with the pedalboard. |
| <span class="num">22</span>**Filter** (Heavy mode) | **Heavy** makes `Range Out` closer to the notes as you play them, for more of the device. Needs Detect on. |
| <span class="num">23</span>**Mode** | **Chords**, or one note at a time: **Single** finds it sooner, and down to the B string of a bass; **Quick** also starts the octaves down sooner; **Vintage** makes them as the old octave pedals did. |
| <span class="num">24</span>**Direct** (Direct sound) | What your own sound does on `Out`: **Full**, all of it; **No range**, without the notes of the range; **Fades**, gone when the MIDI note goes out, which leaves the synth alone. |
| <span class="num">25</span>**Delay** | About how late each output is with these settings, from its soonest note to its latest. The name and the light of a jack are amber while something leaves by it. It only shows. |

## 3. Interactive manual

Here the plugin is **the real one**. Tap any part of it to read what it does, or follow a guided tour. There is no sound here:
only the interface answers.

```interactive
```

## 4. The four outputs

| Output | What leaves by it | With **Octaves** on **Oct only** |
|---|---|---|
| `Out` | Your sound (the **Direct** knob) and the octaves | Your sound alone |
| `Octave Out` | The octaves of the range alone | The same |
| `Range Out` | The notes of the range alone, at their pitch (the **Range** knob) | The same |
| `MIDI Out` | The notes, as MIDI | The same |

**A bass amp for your low strings:** set the range to **E2 to B2**, connect `Range Out` or `Octave Out` to the bass amp and
`Out` to your guitar amp, and set **Octaves** to **Oct only**.

`Out` has your whole sound, unless you take the range out of it:

### Out without the range

Set **Direct** to **No range** and the notes of the range leave `Out`: with `Range Out` in the bass amp and `Out` in the guitar amp, each amp gets
its own notes. With **Take** on **Lowest** only the lowest note is taken out of the chord. It starts on **Full**, your whole sound.

![The Direct key on the pedal, on No range](images/step-no-range.webp)

* The **first moments of each note stay** (about 50 milliseconds): nobody can know which note it is yet. You hear a pick without a body.
* The other notes are not changed. The low note itself drops a lot when it is played alone or in a melody, and less inside a strummed chord, where the
  notes share harmonics.
* What **Harm.** leaves out of `Range Out` stays in `Out`.
* `Out` is then **7 milliseconds late**, and the plugin takes more of the device. It needs **Detect** on.

### How late each output is

The pedal writes it beside each jack, and the settings page under its top bar, for the options you have selected.
It goes from the soonest note of your range to the latest: **low notes take longer**, so the first number is for the highest note and the
last for the lowest. A wide range is not faster, it only has fast notes too. The colour is the one of the latest note:

| Colour | Latest note | What you notice |
|---|---|---|
| Green | up to 20 ms | Hardly anything |
| White | 21 to 29 ms | A little, on fast picking |
| Red | 30 ms or more | You feel it: use a soft sound on the synth, or **Direct** on **Fades** |

* Your direct sound on `Out` is not delayed, or 7 ms with **Direct** on **No range**. The octaves in it are as late as on `Octave Out`.
* The octaves down are soonest with **Mode** on **Quick** or **Vintage**. The octave up is as late as before.
* On `Range Out` the numbers are for the fundamental; the harmonics of `Range Out` join it when the note is
  recognised, a little after the time shown for `MIDI`.
* `MIDI Out` depends most on **Mode**: **Single**, **Quick** and **Vintage** are sooner than **Chords**. Notes in a chord take longer than the numbers say.

These are **estimates**: of a typical pick of each note, measured on a computer with blocks of 128 samples. The
buffers of your device and the attack of the synth come on top.

## 5. Note detection

The separation works in two steps.

1. **At once**, a bank of narrow filters sorts the sound by frequency: what has the frequency of a note of the range goes
   through. This is what Range Octaver does. The delay is between about 5 and 25 milliseconds, longer on low notes.
2. **A moment later**, the detector knows which notes are playing. Then:
   * in `Range Out`, the **harmonics** of the notes of the range join them, so each note keeps its own tone;
   * a **harmonic of a note outside the range** that falls inside it is muted.

So the very start of a note is round, and its tone opens as it is recognised. A note the detector misses still goes through by
its fundamental.

### Normal and Heavy

`Range Out` can separate the notes in two ways, with the key **Filter**. They change nothing in the octaves or in MIDI.

| Mode | How it separates | When to use it |
|---|---|---|
| **Normal** | Each narrow band of the sound is heard or muted as a whole | On a full pedalboard, or when you only use the octaves or MIDI |
| **Heavy** | Each band gets a small filter that keeps what belongs to the notes of the range and cancels the rest, even when two notes share the band | When `Range Out` is what you listen to: the notes keep more of their tone and attack |

![The Filter key on the pedal, on Heavy](images/step-heavy.webp)

On recordings of real playing, the harmonics of the notes of the range come out 4 to 7 dB too low in Normal and about 1 dB too
low in Heavy. The part of the plugin that makes the sound takes about half as much again (measured on a computer, not on a
MOD unit). If your pedalboard is near its limit, stay in Normal.

Turn **Detect** off to have only the first step. With **MIDI** also Off, the detector rests and the plugin takes less of
the device.

**How well it separates, and how fast it hears,** is measured: see
[the measurements](https://github.com/SrMouraSilva/plugins-lv2/blob/main/tools/midi-test/README.md).

### One note at a time

For a bass line or a solo, set **Mode** to **Single**. The note is found from the period of the sound instead of by the neural network:

* **sooner**: about 29 milliseconds after the pick instead of 42, on notes alone;
* **lower**: down to **B0**, the B string of a five-string bass; the network starts at E1;
* **lighter**: the detector takes a small part of what the network takes.

![The Mode key on the pedal, on Single](images/step-single.webp)

It hears one note only. In a chord it is lost: go back to **Chords** for that. Let go of a note before the next one, as strings that
ring together confuse it too. On guitar solos it sends a few more wrong notes than the network (11 against 6 in 100 on our test
recordings); on bass lines it makes fewer mistakes.

### Quick and Vintage

Both hear one note at a time as **Single** does, and change the octaves **down** (−1 oct and −2 oct), so they answer your picking sooner:

| Mode | How the octaves down are made | When to use it |
|---|---|---|
| **Single** | By the filters, as in Chords | The cleanest start of the note |
| **Quick** | The start of each note by dividing the frequency of what you play; after some 30 milliseconds the filters take over | Fast lines: the octave is under your fingers, and the note that lasts sounds as in Single |
| **Vintage** | The whole note by dividing the frequency | The rougher, synth-like octave of the old pedals |

![The Mode key on the pedal, on Quick](images/step-quick.webp)

On notes picked after a silence, the octave takes about 5 milliseconds on a guitar instead of 17 to 24, and about 12 on a bass
instead of 22 to 30 (measured on a computer).

* The **pick** is rougher than in Single, most of all on the low notes of a bass: the frequency is not yet steady there.
* The gain is for notes that are **picked**. In Quick, a slide or a hammer-on, which brings no new attack, is as late as in Single.
* A little more of the notes outside the range gets in, as they are heard until the detector knows them.
* They need **no Detect**: they listen for the note by themselves.
* The octave **up**, `Range Out` and MIDI are the same in the three.

## 6. MIDI

* A note is sent **some tens of milliseconds after you pick it** (see the Specifications): a computer needs to hear a few
  cycles of a note to know it. Play a sound with a soft start on the synth, or double it with your own, and it feels natural.
* The **velocity** follows how hard you play. **Velocity** on the settings page sets one value for every note.
* **Channel**, on the settings page, picks the MIDI channel, 1 to 16.
* **Take** on **Lowest** also holds for the **Range** setting: one MIDI note at a time, the lowest of the range.
* **Sensitivity** (settings page): higher finds quiet notes sooner and makes more mistakes; lower misses more. 50 % did best on our
  test recordings.
* At most **8 notes** sound together.
* Bends and slides are sent as new notes: there is no pitch bend.

It **will make mistakes**: an extra note an octave or a fifth away, a quiet note missed, a fast phrase blurred. It is much
better on clean, clearly picked notes.

### Fade to synth

A MIDI note leaves a little after the pick, and the synth starts late. **Direct** on **Fades** covers that moment: you hear your
direct sound on `Out` as soon as you pick, and when the MIDI note goes out it fades and leaves the synth alone. It comes back
at once with the next pick, and when no note is out.

![The Direct key on the pedal, on Fades](images/step-fade.webp)

Use it with **Mode** on **Single** and mix `Out` with the synth. In a chord, every pick brings all of your sound back. Notes that are not sent
as MIDI (outside the range, with **Range**) are never faded, unless they sound with one that is.

## 7. The settings page

Open it with the **gear** above the plugin. It has everything the pedal has but the footswitch (MOD's bypass), more room, and
what only it has: the **MIDI channel**, the **velocity** and the **sensitivity**.

![The settings page of Range Octaver MIDI](images/settings.webp)

* The page **never scrolls up and down**: what does not fit goes on another page to the right. Change pages with the
  **arrows** and the dots at the top, or swipe.
* Under the top bar, on every page, the **Range** and the notes **Heard**. They only show.
* Every control has beside it the button with **three sliders**, to assign it to a control of your device.
* **Saved presets** has the factory presets and yours.

On a phone each group is a page of its own:

<img src="images/settings-phone.webp" alt="The settings page on a phone" width="300">

## 8. Playing it live

Assign the controls to your device with the buttons of the settings page:

| To do this with your feet or hands | Assign |
|---|---|
| Turn the effect on and off | **Bypass** (the **On** footswitch of the pedal), to a footswitch |
| Choose what goes out as MIDI | **MIDI notes**, to a footswitch |
| Switch between chords and a single bass note | **Take**, to a footswitch |
| Compare the two ways of separating the range | **Heavy mode**, to a footswitch |
| Go from chords to a solo or a bass line | **Mode**, to a footswitch: it goes through Chords, Single, Quick and Vintage |
| Go from your sound to the synth and back | **Direct sound**, to a footswitch: it goes through Full, No range and Fades |
| Move the split between bass and melody | **Range: highest note**, to a knob |
| Bring the octave in and out | **-1 octave level**, to a knob or an expression pedal |
| Bring the separated notes in and out | **Range Out level**, to a knob or an expression pedal |

## 9. On the screen of the device

On a **MOD Dwarf** or **MOD Duo X** whose system can show **widgets** (the [aLabs HMI widgets](https://github.com/sejerpz/alabs-hmi-widgets)
extension, in the Starless images), Range Octaver MIDI draws on the screen. Other devices, the MOD Duo included, play the same and
draw nothing.

![The widgets on a MOD Dwarf and on a MOD Duo X](images/range-octaver-midi-display.webp)

### Placing a widget

1. Open the **Display** dialog (the Device menu of MOD UI) and choose **Range**, **Neck** or **Voices** in the widgets of the pedalboard.
2. **Place** it on an area of the screen. The dialog only offers the areas that are big enough for it.
3. The dialog offers to assign the controls that go with the widget (the ends of the range and Take, or the four
   levels). Change them or leave them out.
4. **Save**.

The widgets only show: the controls are the ones you assign.

They are the widgets of Range Octaver: the note they show as playing is the lowest one found from the sound. The notes
of the detector and the MIDI settings are not drawn on the screen.

### Range

The two ends of the range, a **map of the notes** with the range lit, and the **lowest note** of the range that is playing,
with a mark under it on the map. At the bottom, `LOW` (Take on Lowest), `SPLIT`, or the voices that sound.

| MOD Dwarf | MOD Duo X | What you see |
|---|---|---|
| ![Range on a footer of the MOD Dwarf](images/range-octaver-midi-range-dwarf-footC.webp)<small>A footer</small> | ![Range on a footer of the MOD Duo X](images/range-octaver-midi-range-duox-foot1.webp)<small>A footer</small> | The range and the note that plays. |
| ![Range on one column of the MOD Dwarf](images/range-octaver-midi-range-dwarf-col1.webp)<small>One column</small> | ![Range on two knobs of the MOD Duo X](images/range-octaver-midi-range-duox-knobs1-2.webp)<small>Two knobs</small> | The range, the note and the map. |
| ![Range on the whole screen of the MOD Dwarf](images/range-octaver-midi-range-dwarf-full.webp)<small>The whole screen</small> | ![Range on the whole screen of the MOD Duo X](images/range-octaver-midi-range-duox-full.webp)<small>The whole screen</small> | A map with one bar a note. |

![The states of Range](images/range-octaver-midi-range-states.webp)

### Neck

The range on the **neck of a guitar**, the thin **e** string on top: a square on every position whose note is in the range, a
bigger one where the note that plays is. As many frets as fit; the dotted line across is the 12th fret. It needs at least two
columns.

| MOD Dwarf | MOD Duo X | What you see |
|---|---|---|
| ![Neck on two columns of the MOD Dwarf](images/range-octaver-midi-neck-dwarf-col1-2.webp)<small>Two columns</small> | ![Neck on the four knobs of the MOD Duo X](images/range-octaver-midi-neck-duox-knobs.webp)<small>The four knobs</small> | The first frets. |
| ![Neck on three columns of the MOD Dwarf](images/range-octaver-midi-neck-dwarf-col1-3.webp)<small>Three columns</small> | ![Neck on the encoder band and knobs of the MOD Duo X](images/range-octaver-midi-neck-duox-enc-knobs.webp)<small>Encoder band and knobs</small> | The whole neck, with the names of the strings. |

![The states of Neck](images/range-octaver-midi-neck-states.webp)

### Voices

The levels of **Direct**, **−2**, **−1** and **+1** as bars, with the value in dB where there is room. The dots beside a bar
mark 0 dB.

![The states of Voices](images/range-octaver-midi-voices-states.webp)

## 10. Factory presets

| Preset | Range | What it is for |
|---|---|---|
| Bass under the chords | B0 to B2 | An octave under the bass notes; MIDI sends the range |
| Low strings to their own amp | E2 to B2 | `Range Out` with the low strings, no octave, Split outputs |
| Octave to a bass amp | E2 to E3 | Octave on `Octave Out`, Split outputs, Tone 1.2 kHz, Range Out off |
| MIDI bass synth | E2 to E3 | MIDI notes an octave below, no audio octave |
| Every note to MIDI | E2 to E6 | MIDI sends All, no audio octave |
| Lowest note of the chord | E2 to B3 | Take on Lowest: one octave, one MIDI note |

## 11. Tips

### Put it first

Distortion, modulation and delay before it blur the notes. Put them after, on any of the outputs.

### Choose a pickup with a clear low end

The neck pickup makes low notes easier to follow than a thin bridge sound.

### Mute what you do not play

A ringing open string inside the range is a note like any other: it is separated, octaved and sent as MIDI.

### Start narrow

The narrower the range, the less of the other notes gets in. If notes you meant as melody come through, lower **To** by a
note or two while you play them.

### Play the synth softly in

MIDI notes arrive a little after the pick. A synth sound with a soft attack, or one doubled with your own sound, hides it.
For a single line, set **Mode** to **Single** and **Direct** to **Fades**.

## 12. Questions & answers

### Range Out is silent.

Check that the note is inside the range (amber on the map), that the **Range** knob is not at **Off** and that **On** is lit.

### Range Out sounds dull.

Turn **Detect** on and **Harm.** up. Without the detector only the fundamental of each note goes through. Then try
**Filter** on **Heavy**, which keeps more of the harmonics.

### I hear a little of the other notes.

Where the fundamental of a note of the range is also a harmonic of a note outside it, both are heard; and a note the
detector misses is not muted. Narrow the range, lower **Harm.**, or mute what you do not play.

### MIDI sends notes I did not play.

Lower **Sensitivity**, play cleaner (before any drive), and use **Range** instead of **All**. If you play chords, check that
**Mode** is on **Chords**.

### The octave feels late.

If you play one note at a time, set **Mode** to **Quick**. If you play chords, a higher range is sooner than a low one.

### Does it add latency?

None to your direct sound on `Out`. `Range Out` and the octaves follow by about 5 to 25 milliseconds. MIDI notes follow by some
tens of milliseconds.

### Can it overload my device?

The detector runs apart from the audio: if the device is too busy, notes come late or are missed, and the sound goes on. On a
MOD Duo it may not keep up. **Heavy** adds to the part that makes the sound: turn it off if you hear dropouts.

## 13. Specifications

| Item | Value |
|---|---|
| Version | v1.0.25 |
| Audio | 1 input, 3 outputs (Out, Octave Out, Range Out) |
| MIDI | 1 output; notes on and off, channel 1 to 16, transpose ±36 |
| Voices | −2, −1 and +1 octave of the range, the range itself, and the direct sound |
| Range | B0 to E6 (MIDI 23 to 88); the detector hears E1 to E6, and B0 to E6 with Mode on Single, Quick or Vintage |
| Audio delay | about 5 to 25 ms on Range Out and the octaves; about 5 to 15 ms on the octaves down with Mode on Quick or Vintage; none on the direct sound |
| MIDI delay | about 42 ms after the pick on a single note (9 in 10 within 58 ms, measured on a computer); more in chords. With Mode on Single, Quick or Vintage: 29 ms (46 ms) |
| Modes of Range Out | Normal, Heavy |
| Polyphony | 8 notes |
| Devices | MOD Dwarf, MOD Duo X |
| Display widgets | Range, Neck, Voices (MOD Dwarf and Duo X with the aLabs HMI widgets) |

The detector was trained for this plugin on [GuitarSet](https://zenodo.org/records/3371780) (Q. Xi et al., CC BY 4.0).
It follows ideas of basic-pitch (Spotify, Apache 2.0) but contains none of its code or weights.
