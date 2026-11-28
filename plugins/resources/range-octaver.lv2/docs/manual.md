# Range Octaver — User Manual

Range Octaver is an octaver that **only octaves the notes you choose**. Set the lowest and the highest note of a **range**:
play a chord, and the notes inside the range get an octave below (or two, or one above) while the others sound exactly as you
play them. It works with **chords and single notes**, so you can walk a bass line on the low strings and keep clear chords and
melodies above it.

The octaves also have an **output of their own**, so they can go through a different chain, such as a bass amp and cabinet.

![Range Octaver on the pedalboard](images/panel.webp)

![Range Octaver in use: the range is moved on the keys and on the neck, a voice is added, Lowest only and Split outputs are switched on](images/range-octaver-demo.webp)

## 1. Quick start

You need a guitar (or a bass) and a pedalboard with an audio input and an output.

1. **Add Range Octaver** to your pedalboard and put it **first in the chain**, right after your guitar input. It follows the notes
   best with a clean signal.
2. **Connect `Out`** to the rest of your chain. Play a low chord: the bass notes now have an octave below.
3. **Set the range.** Press **−** and **+** beside **From** and **To**, or tap and drag on the map of notes: the nearer end of the
   range goes to your finger. It starts at **B0 to B2**, which on a guitar in standard tuning covers the notes up to the B on the
   second fret of the A string.

    ![Step 3: the two ends of the range and the map of the notes](images/step-range.webp)

    Rather see a guitar? Tap **Neck**: the same map as the neck of a guitar, and a tap on a fret moves the nearer end there.

    ![Step 3: the neck view, with a tap on a fret](images/step-neck.webp)

4. **Balance the voices.** Drag a knob up or down. **Direct** is your own sound, **−1 oct** the octave below, **−2 oct** two octaves
   below and **+1 oct** the octave above. Tap a knob twice to bring it back to where it started.

    ![Step 4: the levels of the voices](images/step-levels.webp)

5. **One bass note per chord?** Turn on **Lowest only**: of the notes in the range, only the lowest one playing gets the octave.

    ![Step 5: Lowest only](images/step-lowest.webp)

6. **A chain for the octaves?** Connect **Octave Out** (the lower jack) to a bass amp or any other effect, and turn on
   **Split outputs**: `Out` keeps only your direct sound.

    ![Step 6: Split outputs](images/step-split.webp)

> [!TIP] Tune first
> The range is made of notes. A guitar that is far out of tune moves notes across the ends of the range.

## 2. The plugin on the pedalboard

<figure class="annotated">
<div class="stage">
<img src="images/panel.webp" alt="The Range Octaver panel">
<span class="pin" style="--x:70.3%;--y:3.1%">1</span>
<span class="pin" style="--x:6.0%;--y:17.8%">2</span>
<span class="pin" style="--x:70.3%;--y:17.8%">3</span>
<span class="pin" style="--x:70.3%;--y:53.7%">4</span>
<span class="pin" style="--x:18.0%;--y:69.9%">5</span>
<span class="pin" style="--x:33.3%;--y:69.9%">6</span>
<span class="pin" style="--x:68.2%;--y:69.9%">7</span>
<span class="pin" style="--x:26.6%;--y:88.2%">8</span>
<span class="pin" style="--x:48.4%;--y:88.2%">9</span>
<span class="pin" style="--x:70.3%;--y:88.2%">10</span>
<span class="pin" style="--x:82.3%;--y:75.8%">11</span>
<span class="pin" style="--x:1.8%;--y:61.4%">12</span>
<span class="pin" style="--x:94.7%;--y:18.5%">13</span>
<span class="pin" style="--x:94.7%;--y:36.2%">14</span>
<span class="pin" style="--x:53.1%;--y:4.6%">15</span>
</div>
<figcaption>Range Octaver with the range B0 to B2, playing a G2.</figcaption>
</figure>

| Item | What it does |
|---|---|
| <span class="num">1</span>**Lowest** | Shows the lowest note of the range that is playing. A dash when there is none. It only shows. |
| <span class="num">2</span>**From** | The lowest note that gets an octave. |
| <span class="num">3</span>**To** | The highest note that gets an octave. |
| <span class="num">4</span>**Map of the notes** | Amber inside the range, white on the lowest note playing. Tap or drag: the nearer end of the range follows. In **Keys** it has every note from B0 to E6. In **Neck** it is a guitar in standard tuning, the thin **e** string on top, open strings and 22 frets; **↓** and a note under the open strings say the range goes below the low E. |
| <span class="num">5</span>**Direct** | The level of your own sound on `Out`. From Off to +12 dB. |
| <span class="num">6</span>**−2 oct, −1 oct, +1 oct** | The level of each voice. From Off to +12 dB. Only −1 oct is on at first. |
| <span class="num">7</span>**Tone** | A low-pass filter on the octaves only, from 100 Hz (dark) to 4 kHz (open). |
| <span class="num">8</span>**Lowest only** | Octaves only the lowest note playing in the range. |
| <span class="num">9</span>**Vintage** | Makes the octaves below by frequency division, like the old analog pedals. |
| <span class="num">10</span>**Split outputs** | The octaves leave only by `Octave Out`. |
| <span class="num">11</span>**On** | The footswitch and its light. Lit, the octaves play. Off (MOD's bypass), `Out` is your input and `Octave Out` is silent. |
| <span class="num">12</span>**In** | The audio input. |
| <span class="num">13</span>**Out** | Your direct sound, with the octaves unless Split outputs is on. |
| <span class="num">14</span>**Octave Out** | The octaves alone, always. |
| <span class="num">15</span>**Keys / Neck** | What the map looks like. It changes nothing in the sound and is saved with the pedalboard. |

## 3. Interactive manual

Here the plugin is **the real one**. Tap any part of it to read what it does, or follow a guided tour. There is no sound here:
only the interface answers.

```interactive
```

## 4. Choosing the range

The two ends are **notes, and both are included**. A note a little out of tune or slightly bent is still taken: a note counts as
inside up to about a third of a semitone beyond an end, and is gone completely about two thirds of a semitone beyond it. The next
note is outside.

| You want | From | To |
|---|---|---|
| A bass under open chords (default) | B0 | B2 |
| Only the two lowest strings, first frets | E2 | A2 |
| A bass player's low register | B0 | G2 |
| A middle voice only | C3 | G3 |
| Everything, like a plain polyphonic octaver | B0 | E6 |

* **Harmonics count too.** The octave is made from what is inside the range. With a narrow range, the octave of a note is mostly its
  fundamental, round and smooth. Raise **To** to let the harmonics of low notes in, for a brighter and more natural octave, at the
  price of also octaving higher notes.
* **Bends** are followed. A note bent out of the range fades out of the octave.
* **Lowest only** takes the lowest note *of the range*: with **From** at E2, a lower note is ignored.
* A note that **keeps ringing** keeps its octave. When you play a higher chord over a ringing bass string, the bass keeps sounding
  below until you mute it.

## 5. Two outputs

| Split outputs | `Out` | `Octave Out` |
|---|---|---|
| Off | Direct sound and octaves | Octaves |
| On | Direct sound | Octaves |
| Plugin off | Your input | Silence |

**One cable:** use `Out` and leave Split outputs off.

**A bass rig for the octaves:** turn Split outputs on, send `Out` to your guitar amp and `Octave Out` to a bass amp and cabinet.
Lower **Tone** if the amp does not cut enough of the highs by itself. The **Direct** knob only changes `Out`; the voice knobs change
both outputs.

## 6. The voices

**Poly** (Vintage off) octaves every note of the range, chords included. It works by splitting the signal into narrow bands and
giving each band that holds a note of the range its octave.

**Vintage** makes −1 and −2 octaves by **frequency division**: every other cycle of the signal of the range is turned upside down,
the way the classic analog pedals did it. It has their growl, and like them it is made for **one note at a time**: with two notes
in the range it follows them badly. Combine it with a narrow range. +1 oct is always made the Poly way.

The octave starts a little after the note: about **15 milliseconds**, more on the lowest notes (around 20) and less on high ones
(under 10). The direct sound is not delayed at all.

## 7. The settings page

Open it with the **gear** above the plugin. It has everything the pedal has but the footswitch (MOD's bypass), with more room.

![The settings page of Range Octaver](images/settings.webp)

* The page **never scrolls up and down**: what does not fit goes on another page to the right. Change pages with the
  **arrows** and the dots at the top, or swipe.
* At the top, on every page, the **Range** and the **lowest note** that plays. They only show.
* Every control has beside it the button with **three sliders**, to assign it to a control of your device.
* **Saved presets** has the factory presets and yours.

On a phone each group is a page of its own:

<img src="images/settings-phone.webp" alt="The settings page on a phone" width="300">

## 8. Playing it live

Assign the controls to your device with the buttons of the settings page:

| To do this with your feet or hands | Assign |
|---|---|
| Turn the octave on and off | **Bypass** (the **On** footswitch of the pedal), to a footswitch |
| Switch between chords and a single bass note | **Lowest note only**, to a footswitch |
| Switch between the modern and the old sound | **Mode**, to a footswitch |
| Move the split between bass and melody | **Range: highest note**, to a knob |
| Bring the octave in and out | **-1 octave level**, to a knob or an expression pedal |

## 9. On the screen of the device

On a **MOD Dwarf** or **MOD Duo X** whose system can show **widgets** (the [aLabs HMI widgets](https://github.com/sejerpz/alabs-hmi-widgets)
extension, in the Starless images), Range Octaver draws on the screen. Other devices, the MOD Duo included, play the same and
draw nothing.

![The widgets on a MOD Dwarf and on a MOD Duo X](images/range-octaver-display.webp)

### Placing a widget

1. Open the **Display** dialog (the Device menu of MOD UI) and choose **Range**, **Neck** or **Voices** in the widgets of the pedalboard.
2. **Place** it on an area of the screen. The dialog only offers the areas that are big enough for it.
3. The dialog offers to assign the controls that go with the widget (the ends of the range and Lowest note only, or the four
   levels). Change them or leave them out.
4. **Save**.

The widgets only show: the controls are the ones you assign.

### Range

The two ends of the range, a **map of the notes** with the range lit, and the **lowest note** of the range that is playing,
with a mark under it on the map. At the bottom, `LOW` (Lowest only), `VIN` (Vintage), `SPLIT`, or the voices that sound.

| MOD Dwarf | MOD Duo X | What you see |
|---|---|---|
| ![Range on a footer of the MOD Dwarf](images/range-octaver-range-dwarf-footC.webp)<small>A footer</small> | ![Range on a footer of the MOD Duo X](images/range-octaver-range-duox-foot1.webp)<small>A footer</small> | The range and the note that plays. |
| ![Range on one column of the MOD Dwarf](images/range-octaver-range-dwarf-col1.webp)<small>One column</small> | ![Range on two knobs of the MOD Duo X](images/range-octaver-range-duox-knobs1-2.webp)<small>Two knobs</small> | The range, the note and the map. |
| ![Range on the whole screen of the MOD Dwarf](images/range-octaver-range-dwarf-full.webp)<small>The whole screen</small> | ![Range on the whole screen of the MOD Duo X](images/range-octaver-range-duox-full.webp)<small>The whole screen</small> | A map with one bar a note. |

![The states of Range](images/range-octaver-range-states.webp)

### Neck

The range on the **neck of a guitar**, the thin **e** string on top: a square on every position whose note is in the range, a
bigger one where the note that plays is. As many frets as fit; the dotted line across is the 12th fret. It needs at least two
columns.

| MOD Dwarf | MOD Duo X | What you see |
|---|---|---|
| ![Neck on two columns of the MOD Dwarf](images/range-octaver-neck-dwarf-col1-2.webp)<small>Two columns</small> | ![Neck on the four knobs of the MOD Duo X](images/range-octaver-neck-duox-knobs.webp)<small>The four knobs</small> | The first frets. |
| ![Neck on three columns of the MOD Dwarf](images/range-octaver-neck-dwarf-col1-3.webp)<small>Three columns</small> | ![Neck on the encoder band and knobs of the MOD Duo X](images/range-octaver-neck-duox-enc-knobs.webp)<small>Encoder band and knobs</small> | The whole neck, with the names of the strings. |

![The states of Neck](images/range-octaver-neck-states.webp)

### Voices

The levels of **Direct**, **−2**, **−1** and **+1** as bars, with the value in dB where there is room. The dots beside a bar
mark 0 dB.

![The states of Voices](images/range-octaver-voices-states.webp)

## 10. Factory presets

| Preset | Range | Voices | Also |
|---|---|---|---|
| Bass under the chords | B0 to B2 | Direct 0 dB, −1 oct 0 dB | |
| Lowest note of the chord | B0 to G3 | Direct 0 dB, −1 oct 0 dB | Lowest only |
| Split to a bass amp | B0 to E3 | Direct 0 dB, −1 oct 0 dB | Split outputs, Tone 1.2 kHz |
| Organ: two down and one up | B0 to E6 | Direct −3, −2 oct −12, −1 oct −6, +1 oct −6 dB | |
| Vintage growl | B0 to E4 | Direct 0, −2 oct −9, −1 oct 0 dB | Vintage, Tone 800 Hz |
| Octave up on the top strings | G3 to E6 | Direct 0 dB, +1 oct −3 dB | −1 oct off |

## 11. Tips

### Put it first

Distortion, modulation and delay before it blur the notes. Put them after, on either output.

### Choose a pickup with a clear low end

The neck pickup makes low notes easier to follow than a thin bridge sound.

### Mute what you do not play

A ringing open string inside the range is a note like any other.

### Start narrow

If notes you meant as melody get an octave, lower **To** by a note or two while you play them.

## 12. Questions & answers

### I hear no octave.

Check that the note is inside the range (the map is amber there), that its voice knob is not at **Off**, and that the **On** light is lit. With
**Split outputs** on, the octave is only on `Octave Out`.

### A higher note gets an octave too.

Is it ringing from before, or is it close to **To**? The end includes its note and a little more. Lower **To** by one.

### My low note sometimes loses its octave in a chord.

With **Lowest only**, a very soft lowest note can be missed in favour of a louder one. Play it a little harder, or turn Lowest only
off and narrow the range.

### The octave sounds dull.

Raise **To** so that harmonics are included, and open **Tone**.

### Does it add latency?

None to your direct sound. The octave follows the note by about 7 to 25 milliseconds, depending on how low it is.

### Does it work with a bass?

Yes. The range starts at B0, the lowest string of a five-string bass.

## 13. Specifications

| Item | Value |
|---|---|
| Version | v1.0.11 |
| Audio | 1 input, 2 outputs (Out, Octave Out) |
| Voices | −2, −1 and +1 octave, and the direct sound |
| Range | B0 to E6 (MIDI 23 to 88) |
| Levels | Off (−60 dB) to +12 dB |
| Tone | 100 Hz to 4 kHz, low-pass on the octaves |
| Modes | Poly, Vintage |
| Octave delay | about 7 to 25 ms; none on the direct sound |
| Devices | MOD Dwarf, MOD Duo X, MOD Duo |
| Display widgets | Range, Neck, Voices (MOD Dwarf and Duo X with the aLabs HMI widgets) |
