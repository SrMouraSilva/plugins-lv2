# Mod Terrarium Poly Octave — User Manual

It adds octaves to what you play, chords included: **one octave down**, **two octaves down** and **one octave up**, each
with its own knob, next to your direct sound. A **Mode** lets you choose between the original sound and a faster answer,
and every mode is light on your unit's processor.

> [!NOTE] Where the sound comes from
> It is based on [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), a polyphonic octave pedal by
> **Steven Schulteis** (MIT License), rewritten to run lighter on MOD units. Report problems of this plugin to its
> maintainer, not to the author of that project.

![The plugin on the pedalboard](images/panel.webp)

![A voice comes in, then each mode](images/mod-terrarium-poly-octave-demo.webp)

## 1. Quick start

1. **Add the plugin** first in the chain, after your guitar input, and connect its output.
2. **Turn the knobs.** **Dry** is your own sound and **Down 1** the octave below: both start in the middle. Drag a knob up or
   down; tap it twice to bring it back.

    ![Step 2: the four knobs](images/step-voices.webp)

3. **Choose a mode** under **Less**: start with **CPU**; try **Latency** or **Both** if the octaves feel late.

    ![Step 3: the modes](images/step-mode.webp)

4. **The footswitch** turns the effect on and off. Off, the input passes unchanged and the plugin rests.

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
| **Mode** | **Less** CPU, Latency or Both (see below). It can be assigned to a control of the device. |
| **On** | The footswitch (MOD's bypass). |

Each knob goes from silent at the bottom, through about the level of your guitar in the middle, to +26 dB at the top. High
settings can clip what follows.

## 4. The three modes

| On the pedal | Name | The sound | Octave down answers in | Octave up answers in |
|---|---|---|---|---|
| **CPU** | Less CPU | The original one | about 22 ms | about 45 ms |
| **Latency** | Less latency | Very close to the original | about 14 ms | about 32 ms |
| **Both** | Less CPU + less latency | Close notes of a chord blur a little more, mostly in the octave up | about 11 ms | about 24 ms |

* **All three modes use much less of the processor** than the original code, and about the same as each other: choose
  by how fast the octaves answer. Measured in tests on a computer, not yet on a MOD unit.
* "Answers in" is the time until the octave reaches half its level, on test notes from E2 to E5. Low notes take longer.
  Your direct sound is never delayed.
* The three modes play at the same level.
* Changing the mode while you play fades the octaves out for a moment and brings them back.
* A voice whose knob is at the minimum is not computed, so it saves processor too.

> [!TIP] Which one?
> Playing slow chords or pads: **CPU**. Fast lines or bass parts that must feel tight: **Latency**. Single notes, where
> speed matters most: **Both**.

## 5. The settings page

Open the plugin's **settings** (the gear that appears over it on the pedalboard): a page made for a phone or a tablet,
with everything to play and to assign.

![The settings page](images/settings.webp)

![Going through the settings page](images/mod-terrarium-poly-octave-settings.webp)

* **Voices**: the four levels as sliders.
* **Mode**: the three modes, with what each does and how long its octaves take.
* **Saved presets**: save and load your settings.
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

![The widget on a MOD Dwarf and on a MOD Duo X](images/mod-terrarium-poly-octave-display.webp)

1. Open the **Display** dialog (the Device menu of MOD UI) and choose **Knobs** in the widgets of the pedalboard.
2. **Place** it on an area of the screen. The dialog offers to assign the four knobs to the controls of the device.
3. **Save**.

| MOD Dwarf | MOD Duo X |
|---|---|
| ![Knobs on one column of the MOD Dwarf](images/mod-terrarium-poly-octave-voices-dwarf-col1.webp)<small>One column</small> | ![Knobs on two knobs of the MOD Duo X](images/mod-terrarium-poly-octave-voices-duox-knobs1-2.webp)<small>Two knobs</small> |
| ![Knobs on two columns of the MOD Dwarf](images/mod-terrarium-poly-octave-voices-dwarf-col1-2.webp)<small>Two columns</small> | ![Knobs on the four knobs of the MOD Duo X](images/mod-terrarium-poly-octave-voices-duox-knobs.webp)<small>The four knobs</small> |

![The states of Knobs](images/mod-terrarium-poly-octave-voices-states.webp)

## 7. Questions & answers

### I want only some notes to get the octave.

This effect octaves everything. For that, try
[Range Octaver](https://srmourasilva.github.io/plugins-lv2/plugins/range-octaver/manual.html), another plugin by the
developer of this one.

### How is it different from Terrarium Poly Octave (port)?

[The port](https://srmourasilva.github.io/plugins-lv2/plugins/terrarium-poly-octave/manual.html) runs the original
project's code as it is, and has no modes. This plugin rewrites it: **CPU** mode sounds like the port while using much
less of the processor, and the other two modes also answer sooner. A knob at the minimum is completely silent here.

### The upper octave sounds weak on high notes.

That is how the original effect sounds: its equaliser takes the octaves down by about 11 dB above 140 Hz and lifts the
lows.

## 8. Specifications

| Item | Value |
|---|---|
| Version | v0.0.3 |
| Audio | 1 input, 1 output |
| Voices | −2, −1 and +1 octave, and the direct sound |
| Modes | Less CPU (80 filter bands), Less latency (56), Less CPU + less latency (40) |
| Sample rate | designed for 48 kHz, the rate of MOD units |
| Devices | MOD Duo, MOD Duo X, MOD Dwarf |
| Based on | schult/terrarium-poly-octave, commit bc7ddf3, MIT License |
| Maintainer | Paulo Mateus |
| Display widget | Knobs |
