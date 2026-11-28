# SrMouraSilva - Plugins

Lv2 Utilitary plugins focused on [Mod Dwarf](https://mod.audio/dwarf/) devices.

## Documentation

**[srmourasilva.github.io/plugins-lv2](https://srmourasilva.github.io/plugins-lv2/)**: the user manual of each plugin, the guides for plugin developers (custom settings pages, GIFs, alternative thumbnails, HTML manuals, the preview) and the downloads, in one site. It is built from this repository by [a workflow](./.github/workflows/docs.yml) and published on GitHub Pages; to build it here:

```bash
pip install markdown pillow
python3 tools/site/build_site.py --out _site      # then open _site/index.html
```

## Gossiper

<img src="./plugins/resources/gossiper.lv2/docs/alternative-thumbnail.webp" alt="Gossiper" width="120" align="right">

Shows a lv2-hmi notification when a button is turned on or turned off. Useful if you use an external midi controller that doesn't have feedback resources like LED. As an educated gossiper, it will only gossipes if you are looking to it (i.e., an "assignable" parameter is showing on device' screen).

* **New look**: a graphite pedal with an amber accent: a display, a disc per footswitch in its own colour, a meter per knob and the 11 CV jacks on a back plate that is part of the plugin
* 7 footswitches (each mirrored on a `CV Foot - Out N` output) and 4 potentiometers (scaled into a `[Minimum, Maximum]` CV range)
* **Custom footswitch labels**: click on a footswitch label in the plugin GUI and type a name (up to 15 characters). The notification shows this name, and it is saved with the pedalboard/preset
* **A display with the last control used** (the name of a footswitch and `ON` or `OFF`, or `Pot 3` and `63%`) on the plugin itself, so devices that cannot show notifications, such as the MOD Duo, still tell which footswitch was pressed
* **A full-screen settings page** with the assignments grouped by purpose (footswitches, potentiometers, screen pop-ups), editable names and Min/Max voltages. It never scrolls vertically: what does not fit goes on another page, to the right (arrows, dots or a swipe)
* Ports organised in groups (footswitches, notifications, each potentiometer, CV outputs), so they are easier to find on the device's assignment screen
* Requires MOD Dwarf firmware v1.13 or newer for the notifications; on older firmware, or on devices without HMI such as the MOD Duo, the plugin still loads and the CV outputs still work (just without notifications)

The pedal, with the controls moved from outside as a MIDI controller would, and its settings page:

<picture>
  <source srcset="./plugins/resources/gossiper.lv2/docs/images/gossiper-demo.webp" type="image/webp">
  <img src="./plugins/resources/gossiper.lv2/docs/images/gossiper-demo.gif" alt="Gossiper on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/gossiper.lv2/docs/images/gossiper-settings.webp" type="image/webp">
  <img src="./plugins/resources/gossiper.lv2/docs/images/gossiper-settings.gif" alt="The settings page of Gossiper">
</picture>

[User manual](./plugins/resources/gossiper.lv2/docs/manual.md) · [Store page](https://pedalboards.mod.audio/plugins/aHR0cDovL3NybW91cmFzaWx2YS5naXRodWIuaW8vcGx1Z2lucy9nb3NzaXBlcg==) · [Forum thread](https://forum.mod.audio/t/gossiper-plugin-to-say-what-is-happening-when-you-are-looking-it/9660)

## Tetr4 Switch

<img src="./plugins/resources/tetr4-switch.lv2/docs/alternative-thumbnail.webp" alt="Tetr4 Switch" width="120" align="right">

LV2 audio plugin inspired on loop/preset switchers for guitar rigs, but focused on the MOD Devices universe.

With it, is possible to define four presets of active CV and change between them with a footswitch.

<picture>
  <source srcset="./plugins/resources/tetr4-switch.lv2/docs/images/tetr4-switch-demo.webp" type="image/webp">
  <img src="./plugins/resources/tetr4-switch.lv2/docs/images/tetr4-switch-demo.gif" alt="Tetr4 Switch on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/tetr4-switch.lv2/docs/images/tetr4-switch-settings.webp" type="image/webp">
  <img src="./plugins/resources/tetr4-switch.lv2/docs/images/tetr4-switch-settings.gif" alt="The settings page of Tetr4 Switch">
</picture>

* 4 CV outputs, with a dip switch per output in each of the 4 presets, and a footswitch-assignable selector per preset
* **MIDI out**: when the preset changes, a MIDI control change per CV output (127 when the output is on in the new preset, 0 when off). The channel, the CC number of each output and "changes only" are set on the settings page. Started from the work of stiv bennett in [PR #4](https://github.com/SrMouraSilva/plugins-lv2/pull/4). The ports are new (31 to 37), so saved pedalboards keep working
* **New look**: the four banks of mini DIP switches stay, and the bank of the playing preset lights up in the colour of its preset. Each footswitch is a ring that is part of the casing (it is the LED) with a raised cap in the middle: only the cap goes down when it is pressed. The names are edited on the pedal, and *Edit scenes* opens the settings page
* **Full-screen settings page**: instead of MOD UI's generic settings window, the plugin brings its own page (`modgui:settingsTemplate`, see [tetr4-switch-settings.html](./plugins/resources/tetr4-switch.lv2/modgui/tetr4-switch-settings.html)). It is built for touch: one card per preset with its name, its four DIP switches and the button that assigns the preset to a hardware control, the *Current preset* and screen pop-up assignments (the pop-up tiles are disabled on the MOD Duo, which has no widgets on its screen), the MIDI out settings and the saved presets list. What does not fit the screen goes on another page, to the right (arrows, dots or a swipe)
* **Custom preset labels**: each of the four presets can be renamed (instead of `Preset 1`...`Preset 4`) from the plugin GUI. The labels are saved with the pedalboard/preset and are sent back to the GUI after a state restore
* **Custom HMI**: the preset footswitches and the preset selector knob get their own LED colour (preset 1 red, 2 yellow, 3 cyan, 4 magenta; lit while the preset is active, off otherwise), the footswitches show the name of the preset, and the label of the active preset is shown as a notification on the device screen (like Gossiper, it needs a page with one of the notify parameters assigned). The HMI `WidgetControl` feature is optional, so the plugin also loads on hosts without it, such as the MOD Duo
* Ports organised in groups (preset selection, MIDI, one group per preset)
* 4 factory presets: *Four-scene guitar rig*, *One-of-four selector*, *Arrangement builder* and *Rhythm / Lead / Ambient / Kill*
* [User manual](./plugins/resources/tetr4-switch.lv2/docs/manual.md) (an HTML page with the same text is what the device opens: [manual.html](./plugins/resources/tetr4-switch.lv2/modgui/manual.html)) · [Store page](https://pedalboards.mod.audio/plugins/aHR0cDovL3NybW91cmFzaWx2YS5naXRodWIuaW8vcGx1Z2lucy90ZXRyNC1zd2l0Y2g=) · [Forum thread](https://forum.mod.audio/t/tetr4-switch-plugin-in-beta-store/8998)

## Hept7 Switch

<img src="./plugins/resources/hept7-switch.lv2/docs/alternative-thumbnail.webp" alt="Hept7 Switch" width="120" align="right">

The big sibling of Tetr4 Switch, in turquoise: **7 presets** (one footswitch each, as many as the colours of the HMI footswitch LEDs) and **8 CV outputs**, with a dip switch per output in each preset. Same code base as Tetr4 Switch (the plugins differ only by [config.h](./plugins/src/config.h)).

* **MIDI out**: when the preset changes, a MIDI control change per CV output (127 when the output is on in the new preset, 0 when off), as in Tetr4 Switch. The channel, the CC number of each of the 8 outputs and "changes only" are set on the settings page. The ports are new (86 to 96), so saved pedalboards keep working
* **A display on the pedalboard**: a mini display on top of the plugin shows the active preset, its name (editable right there, it is the text the HMI pop-up shows) and which CV outputs are on (click a square to turn that output on or off in the active preset, without opening the settings page). Every change of preset is announced on it with the colour of the preset, so devices with no screen for plugin pop-ups (MOD Duo) still show which preset a footswitch has just selected. The seven buttons sit side by side below it
* **Full-screen settings page**: instead of MOD UI's generic settings window, the plugin brings its own page (`modgui:settingsTemplate`, see [hept7-switch-settings.html](./plugins/resources/hept7-switch.lv2/modgui/hept7-switch-settings.html)). It is built for touch: a preset x switch matrix with big cells, names edited in place, the button that assigns each preset to a hardware control beside the number of its row, the *Current preset*, *Next preset* and *Previous preset* and screen pop-up assignments (the pop-up tiles are disabled on the MOD Duo, which has no widgets on its screen), the MIDI out settings and the saved presets list. It never scrolls vertically: what does not fit the screen goes on another page, to the right (arrows, dots or a swipe), and the number of pages is measured by the script, because MOD UI has no viewport meta tag and media queries cannot tell a phone from a desktop there (see [the guide](./docs/custom-settings-pages.md))
* **Three buttons to go through the presets**: *Current preset* loops forward with one footswitch, *Next preset* and *Previous preset* take one footswitch each. They are momentary-off buttons, acting when the footswitch is released, so the plugin has the last word on the LED and the name that the Dwarf shows on them (the name of the active preset on *Current preset*; the name and the dim colour of the destination on *Next* and *Previous*). They are not offered for the B+C pair, which takes only lists
* **Choose which presets the buttons go through**: a *Cycle* switch per preset leaves it out of the cycle of the three buttons, so a press goes straight to the next preset you use. The preset buttons and the *Preset 1-7* footswitches still select any preset
* **The host has the last word**: a click on a button is shown at once, and what the plugin reports (a footswitch, MIDI, a knob) wins over answers that arrive late, so fast clicks never leave the display on the wrong preset
* **Custom preset labels**, **custom HMI** (LED colours, active preset pop-up) and the optional HMI `WidgetControl` feature work as in Tetr4 Switch
* The eight CV jacks sit on a back plate that is part of the plugin, in two columns (1-4 and 5-8), instead of floating next to it; the MIDI out jack is under the second column
* 3 factory presets: *One-to-one selector*, *Seven-scene guitar rig* and *Layer builder*
* [User manual](./plugins/resources/hept7-switch.lv2/docs/manual.md); the device opens the HTML version, [manual.html](./plugins/resources/hept7-switch.lv2/modgui/manual.html) · [Store page](https://pedalboards.mod.audio/plugins/aHR0cDovL3NybW91cmFzaWx2YS5naXRodWIuaW8vcGx1Z2lucy9oZXB0Ny1zd2l0Y2g=)

<picture>
  <source srcset="./plugins/resources/hept7-switch.lv2/docs/images/hept7-switch-demo.webp" type="image/webp">
  <img src="./plugins/resources/hept7-switch.lv2/docs/images/hept7-switch-demo.gif" alt="Hept7 Switch on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/hept7-switch.lv2/docs/images/hept7-switch-settings.webp" type="image/webp">
  <img src="./plugins/resources/hept7-switch.lv2/docs/images/hept7-switch-settings.gif" alt="The settings page of Hept7 Switch">
</picture>

## Kill Switch

<img src="./plugins/resources/kill-switch.lv2/docs/alternative-thumbnail.webp" alt="Kill Switch" width="120" align="right">

A rhythmic signal-cut effect, like the momentary kill switch some guitars have: while it is on, a looping step pattern lets the signal through or cuts it, in time with the tempo. It is **stereo**: **the left and the right side each have a row of steps**, so the sound can change with the side (a ping-pong, an ear that is chopped while the other is not); the first ten patterns have the same row on both sides, which is the plain single-channel kill switch. In white (left), red (right) and charcoal.

* **Two families.** *Patterns* loop for as long as the effect is on: ten with the same row on both sides (six generic grooves, *Chop 8ths*, *Chop 16ths*, *Triplet chop*, *Machine gun*, *Syncopated 3-3-2*, *Gallop*, and four inspired by guitarists famous for the kill switch, an approximation and not a transcription), nine with a row for each side (*Ping-pong 8ths* and *16ths*, *Triplet pong*, *Half deaf: left* and *right*, *Gallop sides*, *Stagger*, *Seesaw*, *Syncopated sides*) and one you write. *Endings* play **once** when the effect is switched on and finish in silence, for the end of a song: *Bouncing ball* (tam---tam--tam-tam-ta-ta-t-t-ttt), *Helicopter* (blades that go from one side to the other, slower and fainter), *Stutter out*, *Side fade* and *Ping-pong out*. The endings are chosen, not drawn: only Ending, Length (in beats), Tempo, Depth and Edge
* **Kill, a momentary footswitch.** The effect is on while the `kill` control is on, and the control asks the device to be assigned as *Momentary* (`mod:preferMomentaryOnByDefault`): it chops while the footswitch is held, like the switch on a guitar, with a 10 ms ramp back to the dry signal. (It is not `lv2:enabled`: MOD UI draws that one as a bypass whose assignment has no such default.) A pattern or an ending starts from its beginning each time it is switched on
* **A settings page with the whole plugin** (`modgui:settingsTemplate`): the pattern or ending to pick with one tap (or with *‹ name ›* arrows on a small screen), a small strip under the top bar that tells what plays on every page, tempo, speed or length, depth, edge, Mono and Kill. What each side does is shown as **LEDs** (white for the left side, red for the right one): a tap on a step of your own pattern goes through its **three levels** (cut, half, pass), and a tap on a built-in pattern asks whether to define a *Custom* pattern from it. The custom pattern has up to 16 steps for each side, a length and the steps per beat; the steps are control ports (`custom_left_step_N`, `custom_right_step_N`), so it is saved with the pedalboard, the presets and the snapshots. The page also holds the assignment tiles and the saved presets, spread over pages like the other settings pages; the two rows fit a phone upright or on its side
* **Tempo** (40-240 BPM) and **Speed** (1/2x, 1x, 2x, 4x) set how fast a pattern plays; **Depth** (how much of the signal a cut removes) and **Edge** (how long a cut takes to close and open, 0.1-20 ms) set how hard it is. The plugin has its own tempo: it does not follow the pedalboard's
* **Mono input** switch: the left input feeds both sides, for a single instrument
* A single C file against LV2's core header, with no dependencies and no allocation after `instantiate`; no latency. The endings are functions of the time since the effect was switched on, repeated in the modgui script to draw them along their time
* 22 factory presets (they do not touch the custom pattern)
* [User manual](./plugins/resources/kill-switch.lv2/docs/manual.md); the device opens the HTML version, [manual.html](./plugins/resources/kill-switch.lv2/modgui/manual.html) · [Store page](https://pedalboards.mod.audio/plugins/aHR0cDovL3NybW91cmFzaWx2YS5naXRodWIuaW8vcGx1Z2lucy9raWxsLXN3aXRjaA==) (coming soon)

<picture>
  <source srcset="./plugins/resources/kill-switch.lv2/docs/images/kill-switch-demo.webp" type="image/webp">
  <img src="./plugins/resources/kill-switch.lv2/docs/images/kill-switch-demo.gif" alt="Kill Switch on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/kill-switch.lv2/docs/images/kill-switch-settings.webp" type="image/webp">
  <img src="./plugins/resources/kill-switch.lv2/docs/images/kill-switch-settings.gif" alt="The settings page of Kill Switch">
</picture>

## Range Octaver

<img src="./plugins/resources/range-octaver.lv2/docs/alternative-thumbnail.webp" alt="Range Octaver" width="120" align="right">

A **polyphonic octaver that only octaves the notes you choose**, inspired by the *Range* of the Boss OC-3 and OC-5 ([the request on the MOD forum](https://forum.mod.audio/t/alternative-for-boss-oc5-oc3-select-range-to-octave/6821)). Set the lowest and the highest note: in a chord, the notes inside the range get an octave and the others sound as played. Mono in, two outputs.

* **A range in notes, both ends**, from B0 to E6, on a map of the notes on the pedal (tap or drag) or with the − and + buttons
* **Polyphonic**: a bank of narrow complex filters, each band octaved by scaling its phase and heard only when what it carries is a note of the range. The octave follows the note by about 7 to 25 ms; the direct sound is not delayed
* **Lowest note only**, for a single bass note under any chord
* **−2, −1 and +1 octave** with their own levels, a **tone** control on the octaves, and a **Vintage** mode (frequency division, monophonic, like the old pedals)
* **Octave Out**, an output with the octaves alone, for a chain of their own (a bass amp and cabinet); **Split outputs** takes them out of `Out`
* A **settings page** with every control; 6 factory presets
* **Display widgets** (Dwarf and Duo X with the aLabs HMI widgets): the range on a map of the notes, on a guitar neck, and the voice levels
* Tested on real guitar recordings against their note by note annotation, with a page to compare by ear: [tools/octaver-test](./tools/octaver-test/README.md) (design, measurements and limits). Loaded on a MOD Dwarf, where it takes 1 to 2 points of DSP load; **not yet played there**
* [User manual](./plugins/resources/range-octaver.lv2/docs/manual.md); the device opens the HTML version, [manual.html](./plugins/resources/range-octaver.lv2/modgui/manual.html)

<picture>
  <source srcset="./plugins/resources/range-octaver.lv2/docs/images/range-octaver-demo.webp" type="image/webp">
  <img src="./plugins/resources/range-octaver.lv2/docs/images/range-octaver-demo.gif" alt="Range Octaver on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/range-octaver.lv2/docs/images/range-octaver-settings.webp" type="image/webp">
  <img src="./plugins/resources/range-octaver.lv2/docs/images/range-octaver-settings.gif" alt="The settings page of Range Octaver">
</picture>

## Range Octaver MIDI

<img src="./plugins/resources/range-octaver-midi.lv2/docs/alternative-thumbnail.webp" alt="Range Octaver MIDI" width="120" align="right">

Range Octaver that **separates the notes of a range** and **sends them as MIDI**. It listens for which notes are playing with a small neural network, after the ideas of Spotify's [basic-pitch](https://github.com/spotify/basic-pitch) (no code or weights of it), causal and made to run on a MOD unit. The sound never waits for it.

* **Range Out**: the notes of the range alone, as played, with their harmonics, about 5 to 14 ms later
* **MIDI Out**: the notes of the range or all of them, some 45 ms after the pick on a single note (measured on a computer); channel, transpose, velocity, sensitivity
* The **octaves** of the range (−2, −1, +1) on Octave Out, **Lowest note only**, **Split outputs**, as in Range Octaver
* The detector runs in the LV2 worker, away from the audio thread
* **Settings page** with every control; 6 factory presets; the display widgets of Range Octaver
* **Compared with basic-pitch**, on real recordings: [tools/midi-test](./tools/midi-test/README.md) (design, training, measurements, cost and limits). The detector was trained on guitar only ([GuitarSet](https://zenodo.org/records/3371780)), and it makes mistakes
* Builds for the MOD Dwarf without warnings and passes its tests on those binaries; **not yet tried on a MOD unit**, and not expected to keep up on the MOD Duo
* [User manual](./plugins/resources/range-octaver-midi.lv2/docs/manual.md); the device opens the HTML version, [manual.html](./plugins/resources/range-octaver-midi.lv2/modgui/manual.html)

<picture>
  <source srcset="./plugins/resources/range-octaver-midi.lv2/docs/images/range-octaver-midi-demo.webp" type="image/webp">
  <img src="./plugins/resources/range-octaver-midi.lv2/docs/images/range-octaver-midi-demo.gif" alt="Range Octaver MIDI on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/range-octaver-midi.lv2/docs/images/range-octaver-midi-settings.webp" type="image/webp">
  <img src="./plugins/resources/range-octaver-midi.lv2/docs/images/range-octaver-midi-settings.gif" alt="The settings page of Range Octaver MIDI">
</picture>

## Terrarium Poly Octave (an LV2 port)

<img src="./plugins/resources/terrarium-poly-octave.lv2/docs/alternative-thumbnail.webp" alt="Terrarium Poly Octave" width="120" align="right">

> **This is only a port.** The effect is [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave), a polyphonic octave pedal firmware by **Steven Schulteis** (MIT License) for the Daisy Seed. Credit for the sound is theirs; the author of the project has no part in this port.

Its code runs unchanged, from a git submodule: this repository adds only the LV2 wrapper, a pedal face and small stand-ins for the C++20 the MOD compilers lack. Dry, Down 2, Down 1 and Up 1 as the four knobs of the pedal. **MOD Duo, Duo X and Dwarf** (and MOD Desktop builds). Plugin URI: `urn:terrarium-poly-octave:lv2-port`. What differs from the pedal and how it is checked against the original: [its README](./plugins/src/terrarium-poly-octave/README.md). Loaded on a MOD Dwarf (1.1 to 1.4 points of DSP load); **not yet played there**. [User manual](./plugins/resources/terrarium-poly-octave.lv2/docs/manual.md)

<picture>
  <source srcset="./plugins/resources/terrarium-poly-octave.lv2/docs/images/terrarium-poly-octave-demo.webp" type="image/webp">
  <img src="./plugins/resources/terrarium-poly-octave.lv2/docs/images/terrarium-poly-octave-demo.gif" alt="The Terrarium Poly Octave port on a pedalboard">
</picture>

## Mod Terrarium Poly Octave

<img src="./plugins/resources/mod-terrarium-poly-octave.lv2/docs/alternative-thumbnail.webp" alt="Mod Terrarium Poly Octave" width="120" align="right">

Polyphonic octaves tuned for MOD units, based on [terrarium-poly-octave](https://github.com/schult/terrarium-poly-octave) by **Steven Schulteis** (MIT License) and rewritten in C. Plugin URI: `http://srmourasilva.github.io/plugins/mod-terrarium-poly-octave`.

* **−2, −1 and +1 octave** and the direct sound, chords included
* **Mode**: *Less CPU* (the original sound), *Less latency* (the octave down answers in about 14 ms instead of 22) and *Less CPU + less latency* (about 11 ms; close notes blur a little more)
* Every mode uses much less processor than the port, and about the same as each other: with the Dwarf's compiler, run on an ARM64 computer, 7 to 12 times less, depending on the voices that are on. **Not measured on a MOD unit**
* A **settings page** made for touch, with the voices, the modes, the assignments and the saved presets
* **MOD Duo, Duo X and Dwarf** (and MOD Desktop); the knobs as a display widget where the device has the aLabs HMI widgets
* How it was made and measured: [mt-dsp.md](./plugins/src/mod-terrarium/mt-dsp.md). **Not yet loaded or played on a MOD unit**
* [User manual](./plugins/resources/mod-terrarium-poly-octave.lv2/docs/manual.md); the device opens the HTML version, [manual.html](./plugins/resources/mod-terrarium-poly-octave.lv2/modgui/manual.html)

<picture>
  <source srcset="./plugins/resources/mod-terrarium-poly-octave.lv2/docs/images/mod-terrarium-poly-octave-demo.webp" type="image/webp">
  <img src="./plugins/resources/mod-terrarium-poly-octave.lv2/docs/images/mod-terrarium-poly-octave-demo.gif" alt="Mod Terrarium Poly Octave on a pedalboard">
</picture>

<picture>
  <source srcset="./plugins/resources/mod-terrarium-poly-octave.lv2/docs/images/mod-terrarium-poly-octave-settings.webp" type="image/webp">
  <img src="./plugins/resources/mod-terrarium-poly-octave.lv2/docs/images/mod-terrarium-poly-octave-settings.gif" alt="The settings page of Mod Terrarium Poly Octave">
</picture>

## Download

Binaries for **MOD Duo**, **MOD Duo X**, **MOD Dwarf** and, for [MOD Desktop](#use-it-in-mod-desktop), **macOS**, **Windows** and **Linux** are built by [GitHub Actions](./.github/workflows/release.yml) on every push and published on the [Releases](../../releases) page. The releases of the main branch (and of any other branch started by hand, *Actions > Build and release > Run workflow*) also list an **Install on a MOD unit** page for each plugin, made by the [MOD Cloud Builder](https://builder.mod.audio). Releases have no version number; they are named after the commit they were built from:

```
<commit date UTC>-<branch>-<commit hash>
20261113-1530-main-87a3e32
```

Each release has one archive per plugin and device (`gossiper-duo.lv2.tar.gz`, `tetr4-switch-duo-x.lv2.tar.gz`, `gossiper-dwarf.lv2.tar.gz`, ...) and one per plugin and computer system (`gossiper-macos.lv2.zip`, `kill-switch-windows.lv2.zip`, `hept7-switch-linux.lv2.zip`, ...); each one contains the `.lv2` bundle folder. The **Install on a MOD unit** links are added to the notes a few minutes after the release is published.

The release marked **Latest** is the most recent build of `main`. Builds from other branches are published as pre-releases.

### Install on the device

MOD UI has an endpoint that installs a plugin archive, the same one the plugin SDK uses: no SSH, no copying files, no restart. It removes the installed version of the bundle, installs the new one and tells the open MOD UI pages to rescan. Replace the address with your device's (`192.168.51.1` is the MOD Dwarf over USB; the Duo and Duo X answer on `modduo.local`, or on the address of their network).

```bash
DEVICE=192.168.51.1
TAG=20261114-1642-feature-hept7-switch-ffb748d    # the release to install, from the Releases page
for plugin in gossiper tetr4-switch hept7-switch kill-switch range-octaver range-octaver-midi terrarium-poly-octave mod-terrarium-poly-octave; do
  curl -sL -o $plugin.tar.gz "https://github.com/SrMouraSilva/plugins-lv2/releases/download/$TAG/$plugin-dwarf.lv2.tar.gz"
  base64 -i $plugin.tar.gz | curl -s -F "package=@-;filename=$plugin.tar.gz" http://$DEVICE/sdk/install
  echo
done
```

For the Duo or Duo X, download `$plugin-duo.lv2.tar.gz` or `$plugin-duo-x.lv2.tar.gz` instead. A successful call answers with the plugins that were removed and installed:

```json
{"ok": true, "installed": ["http://srmourasilva.github.io/plugins/gossiper"], "removed": ["http://srmourasilva.github.io/plugins/gossiper"]}
```

* The archive must go **base64-encoded**, in a multipart field named `package` (that is what `base64 ... | curl -F "package=@-;..."` does). A raw `.tar.gz` (`curl -F package=@file.tar.gz`) is not decoded and fails with `No plugins found in bundle`; `--data-binary` fails with `500` / `KeyError: 'package'`.
* On Linux use `base64 -w0 $plugin.tar.gz` (macOS' `base64 -i` writes a single line already).
* The archive is extracted as it is: the `.lv2` bundle folder must be at its root, as in the release archives. The bundle goes to `~/.lv2` on the device, which is writable (on the Dwarf, `/root/.lv2`).
* The plugin is unloaded while it is replaced, so do not install it while a pedalboard that uses it is playing. After an update of the interface, reload the MOD UI page.
* Tested on a MOD Dwarf; the Duo and Duo X run the same MOD UI endpoint, but this was not tried there.
* Another plugin version in the same folder is replaced by the one installed. To go back, install an older release the same way.

### Use it in MOD Desktop

A bundle of a unit holds an ARM Linux binary, which MOD Desktop cannot load, so the releases have one built for each system ([how MOD Desktop loads plugins](https://github.com/mod-audio/mod-desktop/blob/main/docs/plugins.md)):

| Archive | Binary | Built for |
| --- | --- | --- |
| `<plugin>-macos.lv2.zip` | `.dylib` | macOS 10.15 or later, universal (Apple Silicon and Intel), signed ad hoc |
| `<plugin>-windows.lv2.zip` | `.dll` | Windows, 64 bits |
| `<plugin>-linux.lv2.zip` | `.so` | Linux, x86_64 (glibc 2.35 or later) |

1. Unzip it: the folder is the bundle (`hept7-switch.lv2`). On **macOS**, remove the quarantine flag first: `xattr -cr hept7-switch.lv2` (needs MOD Desktop **0.14.2 or later**, which loads plugins that MOD did not sign).
2. Put the folder in `Documents/MOD Desktop/lv2/` (create the `lv2` folder: MOD Desktop does not).
3. Press **Stop** and then **Start** in the MOD Desktop window, and reload its web interface.

The binaries use only the C runtime of the system (nothing else to install). If a plugin does not load, MOD Desktop writes why in `Documents/MOD Desktop/launcher.log`. Only the Linux and macOS builds were opened here (`dlopen`, in a tiny host); the Windows one was cross-compiled and not run, and none of them was tried inside MOD Desktop itself. To build them yourself: `make build` with `BINARY_EXT=.dylib` (and `MACOS=true`) or `.dll` (and `WIN32=true`), then `python3 tools/desktop/package.py <macos|windows|linux>`; the flags are in `.github/workflows/release.yml`.

## Development

Requirements
```bash
sudo apt install lv2-dev
```

The Terrarium port is built from a git submodule; fetch it once (`make build` needs it):
```bash
make -C plugins submodules
```

Compile
```bash
cd plugins
make build
```

Install
```bash
make install-user
# uninstalling
#make uninstall-user
```

On macOS (with `brew install lv2`):
```bash
make build MACOS=true CFLAGS="-I/opt/homebrew/include"
```

Alternatively, compile on docker environment
```bash
docker build . -t builder
```

### Looking at the interface without a device

```bash
python3 tools/modgui-preview/serve.py        # http://localhost:8000/?plugin=hept7-switch
```

[tools/modgui-preview](./tools/modgui-preview/README.md) shows the interface of any plugin in a browser: the pedalboard icon, the settings page at several screen sizes (including a phone or a tablet *as MOD UI shows itself on it*), factory presets, and a simulated host that answers late, as the real one does. It does not replace a test on a device.

* [docs/custom-settings-pages.md](./docs/custom-settings-pages.md): how to build a custom settings page (what MOD UI expects, fitting any screen with pages instead of scrolling, touch and accessibility, the cache)
* [docs/making-animations.md](./docs/making-animations.md), [docs/alternative-thumbnails.md](./docs/alternative-thumbnails.md), [docs/html-manuals.md](./docs/html-manuals.md), [docs/interactive-manuals.md](./docs/interactive-manuals.md): animations (animated WebP with a GIF fallback), alternative thumbnails, HTML manuals and the interactive section of a manual for your own plugin
* [CLAUDE.md](./CLAUDE.md): the practices of this repository (C and LV2, TTL, modgui, documentation, git)

### Display widgets (MOD Dwarf and Duo X)

Every plugin can draw on the display of a device that implements the [aLabs HMI widgets](https://github.com/sejerpz/alabs-hmi-widgets) extension (the Starless images for the Dwarf and the Duo X; stock firmware does not, and the plugins simply draw nothing there): the two sides of Kill Switch, the active preset of Tetr4 and Hept7 Switch, the footswitches and knobs of Gossiper, the range, neck and voices of both Range Octavers and the knobs of both Terrarium octavers. Each widget adapts to the area it is given, from a footer to the full screen.

```bash
python3 tools/hmi-preview/preview.py all   # sheets of every widget on every area, and a Dwarf and a Duo X (needs pillow and the .so files)
```

See [tools/hmi-preview](./tools/hmi-preview/README.md).

### Animations and alternative thumbnails

```bash
node tools/media/record.mjs all          # the animations: docs/images/<plugin>-demo and -settings, each as .webp (animated) and .gif (fallback)
node tools/media/shots.mjs all           # the pictures of the manuals, modgui/screenshot.png and thumbnail.png
node tools/media/thumbnails.mjs          # plugins/resources/<plugin>.lv2/docs/alternative-thumbnail.webp
```

The animations (an animated WebP, with a GIF of the same name as its fallback) are recorded from the preview (a script taps the interface; the circle is the finger), so re-record them whenever the interface changes. `alternative-thumbnail.webp` is a simpler, more abstract picture of each plugin (400x400), drawn by `docs/alternative-thumbnail.html`; it is for internal use and is not read by MOD UI. Needs Node 22+, Google Chrome and `pip install pillow`. Guides for doing the same in another plugin: [making animations](./docs/making-animations.md) and [alternative thumbnails](./docs/alternative-thumbnails.md).

### HTML manuals

```bash
python3 tools/manual/build_manual_html.py all     # plugins/resources/<plugin>.lv2/modgui/manual.html, from docs/manual.md
```

Each manual is written once in Markdown and built into one self-contained page (cover, navigation, steps, callouts, video cards, dark theme, print style) that MOD UI can serve as `modgui:documentation`. See [docs/html-manuals.md](./docs/html-manuals.md). Needs `pip install markdown pillow`.

A manual can also hold an **interactive section** (every plugin has one): the real plugin loaded in a frame of the page, with its pedalboard and settings views, parts to tap to read what they do, and guided tours (played, or one step at a time) in which a finger shows where to tap. It is drawn by JavaScript from the real files of the plugin, so it follows the interface when the manual is rebuilt. See [docs/interactive-manuals.md](./docs/interactive-manuals.md).

## Build

```bash
docker run --rm -ti --name mpb -p 9000:9000 -v $(pwd)/plugins:/root/mod-plugin-builder/plugins/package/srmourasilva-plugins cbix/mod-plugin-builder:moddwarf
#sudo apt install iputils-ping --yes
# ping alternative
cat > /usr/bin/ping << 'EOF'
#!/bin/bash
host="${@: -1}"
timeout 2 bash -c "echo > /dev/tcp/$host/22" 2>/dev/null && echo "$host is alive" && exit 0
exit 1
EOF
chmod +x /usr/bin/ping

./build moddwarf srmourasilva-plugins
./build moddwarf srmourasilva-plugins-publish

# To force a build without changing the version number into srmourasilva-plugins.mk
rm -r /root/mod-workdir/moddwarf/build/srmourasilva-plugins-*

# Copy files from container (optional, CI already does this - see Releases)
# Note: open a new tab
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/tetr4-switch.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/hept7-switch.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/gossiper.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/kill-switch.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/range-octaver.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/range-octaver-midi.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/terrarium-poly-octave.lv2/ binaries/dwarf
docker cp mpb:/root/mod-workdir/moddwarf/target/usr/local/lib/lv2/mod-terrarium-poly-octave.lv2/ binaries/dwarf
```

### One package per plugin, for the MOD store

`plugins/srmourasilva-plugins.mk` builds the eight plugins together, which is what the CI and a local `./build` use. The
store (and [builder.mod.audio](https://builder.mod.audio/buildroot)) takes **one bundle per package**, so that a person
installs only the plugin they want: each plugin has its own recipe in [store/](./store), `gossiper.mk`, `tetr4-switch.mk`,
`hept7-switch.mk`, `kill-switch.mk`, `range-octaver.mk`, `range-octaver-midi.mk`, `terrarium-poly-octave.mk` and `mod-terrarium-poly-octave.mk`. A recipe clones this repository at a commit, builds `build-<plugin>` and installs
`install-<plugin>` (see [plugins/Makefile](./plugins/Makefile)). The commit has to exist on GitHub:

```bash
git push
python3 tools/store/pin.py        # writes the checked out commit in the eight recipes (or: pin.py <commit>)
```

then upload the recipe of the plugin at <https://builder.mod.audio/buildroot>. After a change of any plugin, pin again.

## About 

* https://wiki.mod.audio/wiki/How_To_Build_and_Deploy_LV2_Plugin_to_MOD_Duo
* https://wiki.mod.audio/wiki/Preparing_the_Bundle
* https://wiki.mod.audio/wiki/Creating_the_GUI
* https://wiki.mod.audio/wiki/LV2#Logging

## License

Licensed under the [Apache License, Version 2.0](./LICENSE). See [NOTICE](./NOTICE) for third-party components that keep their original licenses.
