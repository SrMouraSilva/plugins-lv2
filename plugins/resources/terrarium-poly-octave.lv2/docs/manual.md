# Terrarium Poly Octave (LV2 port) — User Manual

> [!IMPORTANT] This is only a port
> The effect is [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), a polyphonic octave pedal
> firmware by **Steven Schulteis** (MIT License). The sound is that project's own code, unchanged. This plugin only makes it
> run on a MOD unit. Report problems of the plugin to the maintainer of the port, not to the author of the project.

It adds octaves to what you play, chords included: **one octave down**, **two octaves down** and **one octave up**, each
with its own knob, next to your direct sound.

![The port on the pedalboard](images/panel.webp)

![The knobs bring in the voices](images/terrarium-poly-octave-demo.webp)

## 1. Quick start

1. **Add the plugin** first in the chain, after your guitar input, and connect its output.
2. **Turn the knobs.** **Dry** is your own sound and **Down 1** the octave below: both start in the middle. Drag a knob up or
   down; tap it twice to bring it back.

    ![Step 2: the four knobs](images/step-voices.webp)

3. **The footswitch** turns the effect on and off. Off, the input passes unchanged.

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
| **On** | The footswitch (MOD's bypass). |

Each knob goes from silent at the bottom, through about the level of your guitar in the middle, to +26 dB at the top, like
the knobs of the pedal. High settings can clip what follows.

## 4. On the screen of the device

An **addition of the port**: the original pedal has no screen. On a **MOD Dwarf** or **MOD Duo X** whose system can show
**widgets** (the [aLabs HMI widgets](https://github.com/sejerpz/alabs-hmi-widgets) extension, in the Starless images), the
widget **Knobs** shows the four knobs as bars. The dots beside a bar mark the middle of the knob.

![The widget on a MOD Dwarf and on a MOD Duo X](images/terrarium-poly-octave-display.webp)

1. Open the **Display** dialog (the Device menu of MOD UI) and choose **Knobs** in the widgets of the pedalboard.
2. **Place** it on an area of the screen. The dialog offers to assign the four knobs to the controls of the device.
3. **Save**.

| MOD Dwarf | MOD Duo X |
|---|---|
| ![Knobs on one column of the MOD Dwarf](images/terrarium-poly-octave-voices-dwarf-col1.webp)<small>One column</small> | ![Knobs on two knobs of the MOD Duo X](images/terrarium-poly-octave-voices-duox-knobs1-2.webp)<small>Two knobs</small> |
| ![Knobs on two columns of the MOD Dwarf](images/terrarium-poly-octave-voices-dwarf-col1-2.webp)<small>Two columns</small> | ![Knobs on the four knobs of the MOD Duo X](images/terrarium-poly-octave-voices-duox-knobs.webp)<small>The four knobs</small> |

![The states of Knobs](images/terrarium-poly-octave-voices-states.webp)

## 5. How it differs from the pedal

* Built for **MOD Duo**, **MOD Duo X** and **MOD Dwarf**. The screen widget (section 4) does not exist on the MOD Duo.
* The project was designed for 48 kHz, the rate of MOD units. Other rates run, with the filters scaled.
* The octaves come 0.1 ms later than on the pedal, so that any buffer size works. Gains and the bypass change over 5 ms.
* On pure tones, the octave one down reaches half its level about 22 to 30 ms after the note.

## 6. Questions & answers

### The upper octave sounds weak on high notes.

That is how the project sounds: its equaliser takes the octaves down by about 11 dB above 140 Hz and lifts the lows.

### I want only some notes to get the octave.

This effect octaves everything. For that, try
[Range Octaver](https://srmourasilva.github.io/plugins-lv2/plugins/range-octaver/manual.html), another plugin by the
developer of this port.

### I want a lower latency, or to use less of the processor.

Try [Mod Terrarium Poly Octave](https://srmourasilva.github.io/plugins-lv2/plugins/mod-terrarium-poly-octave/manual.html),
a separate plugin based on the same project, with the same knobs and a mode that chooses what to save. This plugin stays
the faithful port.

## 7. Specifications

| Item | Value |
|---|---|
| Version | v1.0.7 |
| Audio | 1 input, 1 output |
| Voices | −2, −1 and +1 octave, and the direct sound |
| Original project | schult/terrarium-poly-octave, commit bc7ddf3, MIT License |
| Port | Paulo Mateus; wrapper under the Apache License 2.0 |
| Devices | MOD Duo, MOD Duo X, MOD Dwarf |
| Display widget | Knobs, added by the port |
