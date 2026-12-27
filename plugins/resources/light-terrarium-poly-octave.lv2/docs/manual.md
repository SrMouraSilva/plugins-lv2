# Light Terrarium Poly Octave — User Manual

It adds octaves to what you play, chords included: **one octave down**, **two octaves down** and **one octave up**, each
with its own knob, next to your direct sound. A **Mode** lets you choose between the original effect, the same sound
using a fraction of your unit's processor, and two faster ones.

> [!NOTE] Where the sound comes from
> It is [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), a polyphonic octave pedal by
> **Steven Schulteis** (MIT License). The **Original** mode runs that project's code as it is; the other modes are the same
> effect rewritten for MOD units. Report problems of this plugin to its maintainer, not to the author of that project.

![The plugin on the pedalboard](images/panel.webp)

![A voice comes in, then each mode](images/light-terrarium-poly-octave-demo.webp)

## 1. Quick start

1. **Add the plugin** first in the chain, after your guitar input, and connect its output.
2. **Turn the knobs.** **Dry** is your own sound and **Down 1** the octave below: both start in the middle. Drag a knob up or
   down; tap it twice to bring it back.

    ![Step 2: the four knobs](images/step-voices.webp)

3. **Choose a mode.** It starts in **Optimized**; try **Fast** or **Fastest** if the octaves feel late.

    ![Step 3: the modes](images/step-mode.webp)

4. **The footswitch** turns the effect on and off. Off, the input passes unchanged.

## 2. Interactive manual

Here the plugin is **the real one**. Tap a part to read what it does. There is no sound here: only the interface answers.

```interactive
```

## 3. The controls

| Control | What it does |
|---|---|
| **Dry** | The level of the direct sound. |
| **Down 2** | The level of the voice two octaves down. |
| **Down 1** | The level of the voice one octave down. |
| **Up 1** | The level of the voice one octave up. |
| **Mode** | Original, Optimized, Fast or Fastest (see below). It can be assigned to a control of the device. |
| **On** | The footswitch (MOD's bypass). |

Each knob goes from silent at the bottom, through about the level of your guitar in the middle, to +26 dB at the top. High
settings can clip what follows.

## 4. The four modes

| Mode | The sound | Octave down answers in | Octave up answers in | Processor, on a MOD Dwarf |
|---|---|---|---|---|
| **Original** | The author's own code, unchanged | about 22 ms | about 45 ms | about 17 % of a core |
| **Optimized** | Sounds like the original | about 22 ms | about 45 ms | about 3 to 6 % |
| **Fast** | Very close to the original | about 14 ms | about 32 ms | about 2 to 5 % |
| **Fastest** | Close notes of a chord blur a little more, mostly in the octave up | about 11 ms | about 24 ms | about 2 to 4 % |

* Each mode, from top to bottom, is **lighter on the processor** than the one above it.
* "Answers in" is the time until the octave reaches half its level, on test notes from E2 to E5. Low notes take longer.
  Your direct sound is never delayed.
* The processor figures were measured on a MOD Dwarf, for one of its four cores; the lower number is with one voice up,
  the higher with all of them. The Original always uses the same.
* All modes play at the same level.
* Changing the mode while you play fades the octaves out for a moment and brings them back.
* Except in **Original**, a voice whose knob is at the minimum is completely silent and costs nothing, and the plugin
  costs almost nothing while it is off. In **Original**, as on the pedal, it goes on computing while off, and a knob at
  the minimum lets a very faint trace through.

> [!TIP] Which one?
> Start with **Optimized**. Fast lines or bass parts that must feel tight: **Fast**. Single notes, where speed matters
> most, or a pedalboard that is short of processor: **Fastest**. **Original** is there to hear the author's code itself.

## 5. The settings page

Open the plugin's **settings** (the gear that appears over it on the pedalboard): a page made for a phone or a tablet,
with everything to play and to assign.

![The settings page](images/settings.webp)

![Going through the settings page](images/light-terrarium-poly-octave-settings.webp)

* **Voices**: the four levels as sliders.
* **Mode**: the four modes, with what each does and how long its octaves take.
* **Saved presets**: load one of the six [factory presets](#7-factory-presets), or save and load your own.
* On a small screen the page is split: use the **arrows** or the dots of the top bar, or swipe. **Close** leaves it.

To put a control on a footswitch or a knob of your device, tap the **button with three sliders** beside it, choose the
control in the dialog and save. The button lights up when the control is assigned.

![The settings page on a phone](images/settings-phone.webp)

The footswitch (**On**) stays on the pedalboard.

## 6. On the screen of the device

On a **MOD Dwarf** or **MOD Duo X** whose system can show **widgets** (the
[aLabs HMI widgets](https://github.com/sejerpz/alabs-hmi-widgets) extension, in the Starless images), the widget **Knobs**
shows the four knobs as bars. The dots beside a bar mark the middle of the knob. The **MOD Duo** has no widgets: the
plugin works the same without them.

![The widget on a MOD Dwarf and on a MOD Duo X](images/light-terrarium-poly-octave-display.webp)

1. Open the **Display** dialog (the Device menu of MOD UI) and choose **Knobs** in the widgets of the pedalboard.
2. **Place** it on an area of the screen. The dialog offers to assign the four knobs to the controls of the device.
3. **Save**.

| MOD Dwarf | MOD Duo X |
|---|---|
| ![Knobs on one column of the MOD Dwarf](images/light-terrarium-poly-octave-voices-dwarf-col1.webp)<small>One column</small> | ![Knobs on two knobs of the MOD Duo X](images/light-terrarium-poly-octave-voices-duox-knobs1-2.webp)<small>Two knobs</small> |
| ![Knobs on two columns of the MOD Dwarf](images/light-terrarium-poly-octave-voices-dwarf-col1-2.webp)<small>Two columns</small> | ![Knobs on the four knobs of the MOD Duo X](images/light-terrarium-poly-octave-voices-duox-knobs.webp)<small>The four knobs</small> |

![The states of Knobs](images/light-terrarium-poly-octave-voices-states.webp)

## 7. Factory presets

Load them in **Saved presets**, on the settings page, and turn the knobs from there.

| Preset | Voices | Mode | For |
|---|---|---|---|
| **Deep chords** | Dry 0.0, Down 2 −5.5, Down 1 0.0 dB | Optimized | Both lower octaves under your chords |
| **Guitar as a bass** | Down 1 +8.0 dB | Fast | Only the octave below: a bass line on the guitar |
| **Heavy riff** | Dry 0.0, Down 1 +5.3 dB | Fast | A loud octave below that follows a riff closely |
| **Only the octaves** | Down 2 −5.5, Down 1 +2.7, Up 1 +8.0 dB | Optimized | All the octaves without the guitar: try a reverb after it |
| **Organ** | Dry −5.5, Down 2 −5.5, Down 1 +2.7, Up 1 +10.6 dB | Optimized | Every voice at once, for held chords |
| **Twelve strings** | Dry 0.0, Up 1 +8.0 dB | Optimized | The octave above, in the manner of a 12-string guitar |

A voice that is not listed is off. **Up 1** is turned up more than the others because its voice comes out weaker. On average,
the presets play about as loud as your guitar.
A preset also sets the mode, so choose yours again after loading one if you prefer another.

## 8. Questions & answers

### I want only some notes to get the octave.

This effect octaves everything. For that, try
[Range Octaver](https://srmourasilva.github.io/plugins-lv2/plugins/range-octaver/manual.html), another plugin by the
developer of this one.

### Optimized and Original sound the same. Why both?

**Original** runs the code exactly as its author wrote it; **Optimized** is the same effect rewritten to cost several
times less of the processor. Keep **Optimized** for playing, and use **Original** if you want to compare.

### The upper octave sounds weak on high notes.

That is how the original effect sounds: its equaliser takes the octaves down by about 11 dB above 140 Hz and lifts the
lows.

## 9. Specifications

| Item | Value |
|---|---|
| Version | v0.0.15 |
| Audio | 1 input, 1 output |
| Voices | −2, −1 and +1 octave, and the direct sound |
| Modes | Original and Optimized (80 filter bands), Fast (56), Fastest (40) |
| Sample rate | designed for 48 kHz, the rate of MOD units |
| Devices | MOD Duo, MOD Duo X, MOD Dwarf |
| Original project | schult/terrarium-poly-octave, commit bc7ddf3, MIT License, Steven Schulteis |
| Maintainer | Paulo Mateus |
| Factory presets | 6 |
| Display widget | Knobs |
