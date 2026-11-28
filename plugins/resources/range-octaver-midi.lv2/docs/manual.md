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

5. **Note detection** is on: the notes it hears light up on the map and are written under **Heard**.

    ![Step 5: Detect notes](images/step-detect.webp)

6. **Play a synthesizer.** Connect **MIDI Out** (the lower jack) to a synth. **Range** sends the notes of the range, **All**
   everything that is heard; **Transpose** moves them by semitones (−12 for a bass an octave below).

    ![Step 6: MIDI and transpose](images/step-midi.webp)

> [!TIP] A clean signal
> The notes are heard best before distortion, modulation and delay. Put them after, on any of the outputs.

## 2. The plugin on the pedalboard

<figure class="annotated">
<div class="stage">
<img src="images/panel.webp" alt="The Range Octaver MIDI panel">
<span class="pin" style="--x:72.0%;--y:2.6%">1</span>
<span class="pin" style="--x:5.5%;--y:16.3%">2</span>
<span class="pin" style="--x:72.0%;--y:16.3%">3</span>
<span class="pin" style="--x:72.0%;--y:47.0%">4</span>
<span class="pin" style="--x:14.2%;--y:53.8%">5</span>
<span class="pin" style="--x:23.3%;--y:53.8%">6</span>
<span class="pin" style="--x:32.3%;--y:53.8%">7</span>
<span class="pin" style="--x:49.4%;--y:78.7%">8</span>
<span class="pin" style="--x:39.2%;--y:89.9%">9</span>
<span class="pin" style="--x:72.0%;--y:89.9%">10</span>
<span class="pin" style="--x:83.4%;--y:79.3%">11</span>
<span class="pin" style="--x:1.6%;--y:52.5%">12</span>
<span class="pin" style="--x:91.8%;--y:57.1%">13</span>
<span class="pin" style="--x:91.3%;--y:72.2%">14</span>
</div>
<figcaption>Range Octaver MIDI with the range E2 to E3, hearing an E2 and a B2.</figcaption>
</figure>

| Item | What it does |
|---|---|
| <span class="num">1</span>**Heard** | The notes of the range that are heard, from the lowest. With **Detect notes** off it says **Lowest** and shows the lowest note found from the sound. It only shows. |
| <span class="num">2</span>**From** | The lowest note of the range. |
| <span class="num">3</span>**To** | The highest note of the range. Both ends are included. |
| <span class="num">4</span>**Map of the notes** | Amber inside the range, white on the notes that are heard. Tap or drag: the nearer end of the range follows. **Keys** or **Neck** above it change how it looks. |
| <span class="num">5</span>**Direct** | The level of your own sound on `Out`. From Off to +12 dB. |
| <span class="num">6</span>**Range** | The level of `Range Out`. |
| <span class="num">7</span>**Harm.** | How much of the harmonics of the notes of the range is heard in `Range Out`. 100 % is the whole note, 0 % its fundamental alone; the octaves are made without them. Needs Detect notes. |
| <span class="num">8</span>**Detect notes** | Listens for the notes, to separate them better. |
| <span class="num">9</span>**MIDI** | What `MIDI Out` sends: **Off**, the notes of the **Range**, or **All** that are heard. |
| <span class="num">10</span>**Transpose** | Semitones added to the MIDI notes, from −36 to +36. |
| <span class="num">11</span>**On** | The footswitch and its light (MOD's bypass). Off, `Out` is your input, the other outputs are silent and the MIDI notes end. |
| <span class="num">12</span>**In** | The audio input. |
| <span class="num">13</span>**Range Out** | The notes of the range alone, at their own pitch. |
| <span class="num">14</span>**MIDI Out** | The notes as MIDI. |

Between them are **−2 oct**, **−1 oct**, **+1 oct** (the levels of the octave voices of the range; only −1 oct is on at first),
**Tone** (a low-pass filter on the octaves), **Lowest only** and **Split outputs**. The two upper jacks are `Out` and
`Octave Out`.

## 3. Interactive manual

Here the plugin is **the real one**. Tap any part of it to read what it does, or follow a guided tour. There is no sound here:
only the interface answers.

```interactive
```

## 4. The four outputs

| Output | What leaves by it | With **Split outputs** on |
|---|---|---|
| `Out` | Your sound (the **Direct** knob) and the octaves | Your sound alone |
| `Octave Out` | The octaves of the range alone | The same |
| `Range Out` | The notes of the range alone, at their pitch (the **Range** knob) | The same |
| `MIDI Out` | The notes, as MIDI | The same |

**A bass amp for your low strings:** set the range to **E2 to B2**, connect `Range Out` or `Octave Out` to the bass amp and
`Out` to your guitar amp, and turn **Split outputs** on.

`Out` always has your whole sound: the range is not taken out of it.

## 5. Note detection

The separation works in two steps.

1. **At once**, a bank of narrow filters sorts the sound by frequency: what has the frequency of a note of the range goes
   through. This is what Range Octaver does. The delay is between about 5 and 25 milliseconds, longer on low notes.
2. **A moment later**, the detector knows which notes are playing. Then:
   * in `Range Out`, the **harmonics** of the notes of the range join them, so each note keeps its own tone;
   * a **harmonic of a note outside the range** that falls inside it is muted.

So the very start of a note is round, and its tone opens as it is recognised. A note the detector misses still goes through by
its fundamental.

Turn **Detect notes** off to have only the first step. With **MIDI** also Off, the detector rests and the plugin takes less of
the device.

**How well it separates, and how fast it hears,** is measured: see
[the measurements](https://github.com/SrMouraSilva/plugins-lv2/blob/main/tools/midi-test/README.md).

## 6. MIDI

* A note is sent **some tens of milliseconds after you pick it** (see the Specifications): a computer needs to hear a few
  cycles of a note to know it. Play a sound with a soft start on the synth, or double it with your own, and it feels natural.
* The **velocity** follows how hard you play. **Velocity** on the settings page sets one value for every note.
* **Channel**, on the settings page, picks the MIDI channel, 1 to 16.
* **Lowest only** also holds for the **Range** setting: one MIDI note at a time, the lowest of the range.
* **Sensitivity** (settings page): higher finds quiet notes sooner and makes more mistakes; lower misses more. 50 % did best on our
  test recordings.
* At most **8 notes** sound together.
* Bends and slides are sent as new notes: there is no pitch bend.

It **will make mistakes**: an extra note an octave or a fifth away, a quiet note missed, a fast phrase blurred. It is much
better on clean, clearly picked notes.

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
| Switch between chords and a single bass note | **Lowest note only**, to a footswitch |
| Move the split between bass and melody | **Range: highest note**, to a knob |
| Bring the octave in and out | **-1 octave level**, to a knob or an expression pedal |
| Bring the separated notes in and out | **Range Out level**, to a knob or an expression pedal |

## 9. On the screen of the device

On a **MOD Dwarf** or **MOD Duo X** whose system can show **widgets** (the [aLabs HMI widgets](https://github.com/sejerpz/alabs-hmi-widgets)
extension, in the Starless images), the plugin draws on the screen the same three widgets as Range Octaver: **Range** (the ends
of the range, a map of the notes and the lowest note), **Neck** (the range on a guitar neck) and **Voices** (the levels of the
direct sound and of the octaves). Place them in the **Display** dialog of the Device menu. Other devices, the MOD Duo
included, play the same and draw nothing.

## 10. Factory presets

| Preset | Range | What it is for |
|---|---|---|
| Bass under the chords | B0 to B2 | An octave under the bass notes; MIDI sends the range |
| Low strings to their own amp | E2 to B2 | `Range Out` with the low strings, no octave, Split outputs |
| Octave to a bass amp | E2 to E3 | Octave on `Octave Out`, Split outputs, Tone 1.2 kHz, Range Out off |
| MIDI bass synth | E2 to E3 | MIDI notes an octave below, no audio octave |
| Every note to MIDI | E2 to E6 | MIDI sends All, no audio octave |
| Lowest note of the chord | E2 to B3 | Lowest only: one octave, one MIDI note |

## 11. Questions & answers

### Range Out is silent.

Check that the note is inside the range (amber on the map), that the **Range** knob is not at **Off** and that **On** is lit.

### Range Out sounds dull.

Turn **Detect notes** on and **Harm.** up. Without the detector only the fundamental of each note goes through.

### I hear a little of the other notes.

Where the fundamental of a note of the range is also a harmonic of a note outside it, both are heard; and a note the
detector misses is not muted. Narrow the range, lower **Harm.**, or mute what you do not play.

### MIDI sends notes I did not play.

Lower **Sensitivity**, play cleaner (before any drive), and use **Range** instead of **All**.

### Does it add latency?

None to your direct sound on `Out`. `Range Out` and the octaves follow by about 5 to 25 milliseconds. MIDI notes follow by some
tens of milliseconds.

### Can it overload my device?

The detector runs apart from the audio: if the device is too busy, notes come late or are missed, and the sound goes on. On a
MOD Duo it may not keep up.

## 12. Specifications

| Item | Value |
|---|---|
| Version | v1.0.5 |
| Audio | 1 input, 3 outputs (Out, Octave Out, Range Out) |
| MIDI | 1 output; notes on and off, channel 1 to 16, transpose ±36 |
| Voices | −2, −1 and +1 octave of the range, the range itself, and the direct sound |
| Range | B0 to E6 (MIDI 23 to 88); the detector hears E1 to E6 |
| Audio delay | about 5 to 25 ms on Range Out and the octaves; none on the direct sound |
| MIDI delay | about 45 ms after the pick on a single note (9 in 10 within 62 ms, measured on a computer); more in chords |
| Polyphony | 8 notes |
| Devices | MOD Dwarf, MOD Duo X |
| Display widgets | Range, Neck, Voices (MOD Dwarf and Duo X with the aLabs HMI widgets) |

The detector was trained for this plugin on [GuitarSet](https://zenodo.org/records/3371780) (Q. Xi et al., CC BY 4.0).
It follows ideas of basic-pitch (Spotify, Apache 2.0) but contains none of its code or weights.
