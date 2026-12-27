# CLAUDE.md

LV2 utility plugins for MOD devices (MOD Dwarf first; Duo and Duo X must keep working). Plugins: **Gossiper**,
**Tetr4 Switch**, **Hept7 Switch**, **Kill Switch**, **Range Octaver**, **Range Octaver MIDI** and **Light Terrarium Poly
Octave**, someone else's effect (an LV2 port of it, plus the same effect rewritten for the MOD units). Code, comments, commits and docs are in English.

## Layout

```
plugins/src/                 C sources (shared code in lv2/, model/, utils/; kill-switch.c and range-octaver.c + octaver/ are standalone)
plugins/resources/<name>.lv2 the bundle: <name>.ttl, manifest.ttl, modgui.ttl, presets.ttl, modgui/, docs/
plugins/Makefile             build-<plugin> targets; srmourasilva-plugins.mk is the mod-plugin-builder package
plugins/tools/minify/        minifies an installed bundle (TTLs, modgui) and the manual; see "Size of the bundles"
tools/modgui-preview/        browser preview of any plugin's modgui (no device needed)
tools/hmi-preview/           pictures of the display widgets on the Dwarf and the Duo X (real plugins in a tiny host); see "Display widgets"
plugins/external/            git submodules (terrarium-poly-octave): `make -C plugins submodules`, once; never edit them here
tools/octaver-test/          Range Octaver: design notes, automated tests on real recordings, listening comparison; Light Terrarium's tests
tools/midi-test/             Range Octaver MIDI: design and comparison with basic-pitch, training, measurements, tests, listening page
docs/plans/                  work agreed or kept for later (guitarmidi-analysis.md: do not start it without the permission it asks for;
                             bundle-size.md: what is left to make the bundles smaller, only when asked)
tools/media/                 animations (animated WebP) and alternative thumbnails (from the preview); see "Animations and alternative thumbnails"
tools/manual/                builds modgui/manual.html from docs/manual.md; see "HTML manuals" (tools/manual/interactive/: the plugin inside the manual)
tools/web-demo/              the plugins in the browser (WebAssembly), for the documentation site; see "Trying a plugin in the browser"
docs/                        guides for other developers: custom-settings-pages, making-animations, alternative-thumbnails, html-manuals, interactive-manuals
docs/social-preview/         the repository's GitHub social preview (1280x640 PNG, made from an HTML page); see "Social preview"
.github/workflows/release.yml  builds Duo, Duo X and Dwarf (PLUGINS lists what is packaged) and, for MOD Desktop, macOS, Windows and Linux
tools/desktop/               package.py: the native builds into <plugin>-<system>.lv2.zip; see "MOD Desktop builds"
```

New files carry `Copyright 2021-2026 Paulo Mateus` and `SPDX-License-Identifier: Apache-2.0`. Third-party code keeps
its own license and is listed in `NOTICE`.

## Build and verify

```bash
cd plugins && make build                       # Linux
make build MACOS=true CFLAGS="-I/opt/homebrew/include"   # macOS (homebrew lv2); both switch plugins and gossiper
```

* The build must have **no warnings**, and always build **all** plugins: they share headers (`config.h` is also
  included by Gossiper; a macro of the same name in two plugins is a warning, e.g. `PLUGIN_URI`, which is why the
  switches use `SWITCH_PLUGIN_URI`). `*.so` is git-ignored: delete what you built before committing.
* The only automated tests are Range Octaver's (below). When you change C code, check it by loading the `.so` in a tiny host (`dlopen`,
  urid map, the change-request feature, optionally a fake `WidgetControl`), and **compare the output traces
  before and after** a refactor (build the previous commit with `git archive`). Do this for every plugin that
  shares the code you touched.
* Check the TTL with `lv2info <uri>` (`LV2_PATH=plugins/resources`) and, better, with MOD UI's own reader:
  `from modtools.utils import init, get_plugin_info` (needs a mod-ui checkout with `libmod_utils.so`). `lv2_validate`
  complains about `lv2:majorVersion` and the HMI URIs; that noise is expected.
* **Testing on a Dwarf** (SSH as root; the plugins are in `/root/.lv2`): build the bundles with the Docker image
  (`mpb`, see the Readme), take them out with `docker cp`, pack them with `COPYFILE_DISABLE=1 tar` (otherwise macOS adds `._*`
  files that make lilv print errors), copy with `scp -O` and swap each bundle directory with `mv` (never overwrite a loaded
  `.so`). Restart `mod-ui`, and `jack2` first when ports changed (see above). The firmware's `addressed` calls show in
  `journalctl -b | grep mod-jackd`. Say that it was tested there, or that it was not.
* **Installing on a unit without a password**: MOD UI installs an archive of a bundle over HTTP, `/sdk/install` (the
  command and its traps are in the Readme, "Install on the device"; the Dwarf over USB is `192.168.51.1`). It refuses to
  replace a plugin that is on the loaded pedalboard. Over HTTP you can also check what the unit reads (`/effect/list`,
  `/effect/get?uri=`), serves (`/effect/file/...`, `/resources/...`) and open the manual in a browser. Without SSH there is
  no restart of `jack2`: after a change of ports, ask for the unit to be rebooted.
* Look at the interface with `python3 tools/modgui-preview/serve.py` (see its README). It does not replace a test
  on a real pedalboard or device: say so when you could not test there.

## Adding a plugin (checklist)

1. Bundle in `plugins/resources/<name>.lv2` (TTLs, `modgui/`). Port symbols and parameter URIs are saved inside
   users' pedalboards: **never rename or renumber them after a release**; add new ones at the end.
2. `plugins/Makefile`: `build-<name>`, and add it to `build`, `clean`, `install`, `install-user`, `uninstall-user`. Its
   `install-<name>` ends with `$(call minify,...)` (section "Size of the bundles").
3. `plugins/srmourasilva-plugins.mk`: add `<name>.lv2` to `SRMOURASILVA_PLUGINS_BUNDLES` and **bump
   `SRMOURASILVA_PLUGINS_VERSION`** (otherwise the builder does not rebuild). Add `install-<name>` to the Makefile and a recipe
   `store/<name>.mk` (copy another one: the MOD store takes **one bundle per package**), then run `python3 tools/store/pin.py`.
4. `.github/workflows/release.yml`: add it to `PLUGINS`.
5. An entry in `tools/web-demo/demos.json` and a check in `test_web_demo.mjs` (section "Trying a plugin in the browser"), `Readme.md` section, `NOTICE` title, a user manual (below), screenshot and thumbnail, the two animations and the alternative
   thumbnail (and the plugin in `PLUGINS` of `tools/site/build_site.py`, so it is on the documentation site) (section "Animations and alternative thumbnails": add the plugin to `tools/media/scenarios.mjs` and `thumbnails.mjs`).
6. **Social preview**: make the repository's cover again so it shows the new plugin (section "Social preview"). It is uploaded by hand on GitHub.

## C code and LV2

* **Light Terrarium Poly Octave** is one plugin with four modes (port `mode`: 0 *Original*, 1 *Optimized*, the default, 2 *Fast*, 3
  *Fastest*; `src/light-terrarium/README.md`). `src/light-terrarium-poly-octave.c` is the plugin (ports, mix, change of mode).
  * *Original* (`lt-original.cpp`) **must stay a faithful port** of schult/terrarium-poly-octave: the signal processing is compiled from the
    submodule, unchanged, and nothing that changes the sound belongs there. It is compiled as C++14 for GCC 7 (Dwarf, Duo X) with
    stand-ins in `compat/`, **without** `-ffast-math`. For the GCC 4.9 of the MOD Duo, `compat/old-compiler.sh` makes copies of three
    headers at build time with the same arithmetic (it fails if the project changed under it). *never edit the submodule*.
  * The other modes are `lt-dsp.c` (C99 with GCC vector extensions so that the Duo builds it), tunings in `lt_tuning`, chosen by
    measurement (`lt-dsp.md`). Built with `-ffast-math -fno-associative-math`: with reassociation the Dwarf's sound depended on the
    block size.
  * The pedal's brand is "Steven Schulteis (ported by SrMouraSilva)" (the user's choice); MOD UI cuts `mod:brand` to 16 characters in its lists.
    Credit for the effect is the author's; say so in the manual and the Readme.
  * After any change run `python3 tools/octaver-test/test_light_terrarium.py` (build it and the reference first). Its display widget is
    `src/hmi/terrarium-poly-octave-widgets.c`. It has a custom settings page (voices, mode, saved presets): a control added to the icon
    goes there too. CPU figures come from a MOD Dwarf: a computer ranks the modes differently.
* **A binary that passes on a computer may fail on a unit.** With `-ffast-math` GCC flushes denormals to zero on ARM, which turned Range
  Octaver's output into NaN on the Dwarf only. Before releasing a change of either octaver, build for the Dwarf and run
  `tools/octaver-test/test_dwarf_binaries.sh <folder with the octavers' bundles>`.
* **Range Octaver** is `src/range-octaver.c` (ports and mixing) and `src/octaver/octaver-dsp.c` (the processing, no LV2). After any change to
  either, run `python3 tools/octaver-test/test_range_octaver.py` (build first; `fetch_audio.py` once for the real recordings) and keep its limits
  honest: a change that only passes with looser limits is a regression to explain. How it works and why:
  `tools/octaver-test/README.md`. The values of `OctaverTuning` were chosen by measurement; repeat the measurement to change one, and update the
  tables of that README and the manual. The knob limits and defaults are repeated in the modgui script (`KNOBS`, `RANGE_DEFAULTS`) and in
  `tools/octaver-test/octaver.py` (`DEFAULTS`). Never compile it with a different float model without running the tests. It has a custom settings
  page (asked for by the user): the pedal and the page share the parts that look alike (same classes), and the knobs of the pedal are grouped
  in frames as the panels of the page.
* **Range Octaver MIDI** (`src/range-octaver-midi.c`, `src/midi-octaver/`) uses the filter bank of Range Octaver, told which notes sound by a
  small causal network. Rules: the sound never waits for the detector, which runs in the LV2 worker (inline only in a host without one); the
  note list in `OctaverSettings` is optional and **without it Range Octaver's output is bit for bit as before** (compare without `-ffast-math`
  after a change); `weights.h` is written by `tools/midi-test/export.py`, never by hand, and the thresholds of `engine.c` are the ones
  `evaluate.py tune` chose for that model. Features come from the same C code in training and in the plugin: changing `features.c` means
  training again. basic-pitch is only measured against (no code or weights of it). The port `mode` (an enumeration, for more ways to listen) on Single puts `single.c` (YIN, our own code) in the network's place: its rules are
  chosen with `tools/midi-test/single.py tune`; Quick and Vintage use it too and make the octaves down with `octaver/divider.c` (Quick: only the start of a
  note, then the filter bank), measured with `fast_octave.py`. What was tried, read and is left is in
  `tools/midi-test/RESEARCH.md`: read it before an experiment and add every result to it, also the failed ones. After a change run
  `python3 tools/midi-test/test_range_octaver_midi.py` and, for the notes or the model, `evaluate.py` (its README).

* **Kill Switch is one standalone file** (`src/kill-switch.c`, only LV2's core header; its display widget is apart, in `src/hmi/kill-switch-widgets.c`, which only needs the headers of `src/hmi/` that every plugin shares, and draws the endings with the plugin's own `ending_gate`, handed to it).
  It is stereo: a row of steps for each side, plus *endings*, one-shot effects that are functions of the time since the effect was switched on
  (`ending_gate` in C, `ENDINGS[].gate` in the modgui script: keep them in step, the script draws the ending along its time). A step has three levels
  ('0' cut, '1' half, '2' pass). `PATTERNS` (the first ten have the same row on both sides: the single-channel kill switch; then nine with a row for each
  side; then Custom, value 19 of `pattern`), the scale points of `pattern` and `ending` and the modgui script must agree. The custom pattern is the ports
  `custom_length`, `custom_steps_per_beat`, `custom_left_step_1..16` and `custom_right_step_1..16`. The ports are `mode`, `pattern`, `ending`, ...,
  and `kill` last (index 47). A new port goes before `kill` only while the plugin is unreleased (the TTL indices, `PortIndex` and the harness must agree).
* **The on/off is the `kill` port, not `lv2:enabled`**: MOD UI draws `lv2:enabled` as its own `:bypass`, a made-up port whose properties are fixed
  (`toggled`, `integer`), so a `mod:preferMomentaryOnByDefault` on it never reaches the assignment dialog; a plain toggled port with that property does,
  and the dialog then comes as *Momentary*. It is off by default; the effect (the pattern or the ending) starts from its first step each time it goes on,
  and goes back to the clean signal with a 10 ms ramp. MOD's own bypass of the plugin is still the host's. The pedal's footswitch and the settings page's
  *Kill* button write `kill` themselves (a tap toggles it).
* **One code base, several plugins.** Tetr4 and Hept7 Switch are the same sources sized by `src/config.h`
  (`-DHEPT7_SWITCH`). Do not copy files to make a variant: parametrise (`TOTAL_PRESETS`, `TOTAL_OUTPUTS`).
* **Port layout lives in `src/model/ports.h`** as contiguous ranges (`PORT_*_FIRST`), never as one `case` per port.
  The TTL indices must match it; `_Static_assert`s pin the Tetr4 layout. Changing a port means changing, together:
  `ports.h`, the TTL (indices, groups), `presets.ttl`, the modgui JS, the manual.
* Keep `run()` cheap and real-time friendly: no logging per cycle, no unbounded work, no allocations (the switches
  keep their labels in fixed buffers; Gossiper still allocates when it applies a label from a `patch:Set`: do not add
  more). Port values the plugin sets itself (selector radio behaviour, the combobox) go through
  `control_input_port->request_change`, which may only be called from `run()`; never write into an input port. mod-host
  ignores a request for the value a port already holds, and writes the port at once otherwise.
* **The HMI is optional** (`LV2_HMI__WidgetControl` is `false` in `lv2_features_query` and `optionalFeature` in the
  TTL): the MOD Duo has none, and the plugin must still load and work. Guard every use of `widgetControl`.
  The HMI has seven LED colours (`LV2_HMI_LED_Colour_*`): a preset-per-footswitch plugin can have at most seven distinct ones.
* **Talk to the HMI as little as possible, and not from `run()`.** mod-host locks a mutex and writes to the HMI channel
  for every LED, label and pop-up. The switches send only what a change of preset touches, only when the preset really
  changes (a momentary footswitch being released is not a change), and from the LV2 worker (`work:schedule`, optional:
  without it, from `run()`). `addressed()` shows the state on that one widget and never pops up.
* **Hept7 has three buttons where Tetr4 has one enumeration**: `Current preset` (the port `Preset_combobox`, index 15, which
  loops forward), `Next preset` and `Previous preset`. All three are `lv2:toggled` with `mod:preferMomentaryOffByDefault` and
  default 1, and they act when released (the port goes 0 to 1: `Controller.button_mask`, `pressed`). A step is taken in the
  cycle (`Preset_N_in_cycle`) from the **active preset**, so nothing depends on where the device is. Why not an enumeration: the
  firmware keeps its own step, draws the text of the value from the `scalePoint` of that step, refuses `set_value` on a
  footswitch (`cb_change_assigment_value`), and only MOD UI's web side (`paramhmi_set`) tells it a new value, never a write
  by the plugin; the B+C pair is one control per footswitch, each with its own label, of which mod-host hands the plugin only one
  addressing. The B&C actuator accepts only `enumeration` and `colouredlist` (`/etc/mod-hardware-descriptor.json`), so the
  buttons cannot be assigned to it, and nothing in MOD UI keeps a toggled port off a knob (it then works as a button).
  Tetr4 keeps the enumeration (its scale points are "1" to "4": a one-character value leaves the label 6 characters).
  The selectors and the `Active_preset` output (`modgui:monitoredOutputs`) say which preset is on.
* **What the Dwarf draws is the firmware's** (`mod-audio/mod-dwarf-controller`, `app/src/screen.c`, `mode_control.c`,
  `protocol.c`), so check it there before promising a look. A footer of a toggled or momentary control draws the name (at most 7
  characters in that source) and inverts when the value is on; an enumeration shares 7 characters between name and value. The
  firmware rewrites the LED of a **momentary** control on every press and release, over the plugin's colour and brightness
  (`lock_led_actions` guards only enumerations): the plugin's LED and label go out after the release, which is why the three
  buttons are momentary-off and why the plugin sends them again after each release (`labels_changed`). A name that was never
  changed ("Preset 3") is written "Prst 3" (`format_display_name`).
* **mod-host lives inside jackd** (the log says "Internal client mod-host"): restarting `mod-ui` does not reload the TTL it
  reads. After a change of ports (or of the defaults of a port) restart `jack2` and then `mod-ui` on the device, or the host
  never calls `addressed` for the new ports.
* **Display widgets** (`src/hmi/`, section below) are drawn through the optional aLabs `ahw:WidgetDraw` feature. Never make a plugin
  depend on it (stock firmware and the Duo do not have it): `widgets_init` leaves `draw` NULL and everything else does nothing.
* **Pop-ups (`popup_message`) only show on a device page that has an `Assign to notify` control addressed.** Keep
  the four notify ports and say so in the manual.
* Labels are plugin *properties* (`lv2:Parameter`, `atom:String`, `patch:writable`) read/written with
  `patch:Get`/`patch:Set` and saved through `state:interface`. After a state restore, send them back to the GUI
  (`labels_restored`). Sanitise them (`utils.c`: letters, digits, space, `+-:_.`, max 15) and keep the JavaScript
  `sanitizeLabel` in sync with it.
* Use `snprintf`, never `sprintf`, in new code. Check `malloc` results. Free what `*_cleanup` owns.

## TTL

* Every control port: `lv2:name`, `lv2:default/minimum/maximum`, `rdfs:comment` that says what it does and how to
  assign it, `pg:group` so the device's assignment screen is organised. Toggles are `lv2:toggled`;
  footswitch-like ones add `mod:preferMomentaryOnByDefault`.
* Keep `state:state` defaults (labels) and `patch:writable` equal to the parameters the code handles.
* Repetitive TTLs (dozens of dip-switch ports) are generated by a script, but only the result is committed: after
  generating, check the count with `get_plugin_info`, and keep the index comment at the top of the file.
* A new plugin starts at `lv2:minorVersion 0 ; lv2:microVersion 0` (LV2's "unstable"); raise it after device tests.
* The installed files are minified (section "Size of the bundles"): nothing may depend on the white space or the
  comments of a source file (a script that reads its own text, an HTML template with `white-space: pre`).
* **Raise `lv2:microVersion` whenever the modgui (HTML/CSS/JS) changes.** MOD UI serves those files with
  `Cache-Control: max-age=31536000` and its URL only changes with the plugin version
  (`?v=builder_micro_minor_release`): a changed file with the same version is not fetched again, so the device keeps
  running the old interface. While in development use odd numbers (1, 3, 5...), which LV2 reads as "nightly".
* Factory presets: one `pset:Preset` per scene setup, listing **every** port it sets and the `state:state` labels.
  Presets are listed in `manifest.ttl` with `rdfs:seeAlso <presets.ttl>`.

## modgui (HTML / CSS / JS)

* The plugin **stylesheet is global** (MOD UI appends it to the page) and it is run through Mustache: namespace every
  class (`.hept7`, `.h7s-*`), never write `{{`, and use zero-specificity resets (`:where()`) so component rules win.
* **One JavaScript function serves every instance** of the plugin: keep per-instance state in `event.data`, never in
  the closure. Events: `start` (ports and parameters), `change` (`symbol` or, for a `patch:Get` reply, `uri`),
  `patch_set`. Talk to the plugin with `funcs.set_port_value`, `patch_get`, `patch_set`. Show the effect of a click
  at once, and let the host's events have the last word: the host answers late, several clicks can be in flight, and
  MOD UI sends **nothing** when a port already holds the value (`setPortValue`: `port.value == value`), so a click can
  go unanswered. Never let a late answer to an old click undo a newer one, and never ignore a press because the page
  thinks it is already in that state. MOD UI's copy of a selector stays at 1 until the host answers, so a quick click
  back to it was dropped: Tetr4's buttons set `Preset_combobox`; Hept7's follow MOD UI's
  copy of each selector and send 0 then 1 when it is already 1, and take the answer from `Active_preset` (its `Preset_combobox` is a button the page never writes). The preview simulates this (host latency, dropped clicks): run
  `tools/modgui-preview/scenarios.html` after touching click handling. `event.icon` and `event.settings` are the two DOM roots.
* **MOD UI covers the whole icon with `.mod-drag-handle` (absolute, `z-index: 20`)** so the plugin can be dragged.
  Every clickable element of the icon (buttons, inputs) needs `position: relative; z-index: 30`, or it cannot be
  clicked on a real pedalboard. A script's `.click()` does not notice this; the preview shows a red bar for it.
  The settings window is opened by MOD UI with `z-index: 1000`, above the pedals.
* **MOD UI's Performance view (aLabs) shows the settings page too**, in `.js-performance-plugin-settings`, and breaks it twice.
  First, its stylesheet has `#performance header {position: fixed; height: 45px; ...}` and `#performance h1 {...}`: an ID beats any
  class, so **never use `<header>` or `<h1>` in a settings template** (a `div` with a class, `role="heading"` for the title).
  Second, it renders the template a *second* time (`isPerformanceView`), which no script ever receives (`event.settings` is the first
  copy): it stays the bare HTML. Each script has `adoptInPerformanceView`, which swaps the live page in while the view shows the
  plugin and gives it back to `<body>` (where MOD UI keeps its window, hidden) when the view closes or shows another plugin;
  `[data-performance]` hides the Close button. Test it by loading the device's MOD UI in a Chrome whose requests for
  `/effect/file/{iconTemplate,settingsTemplate,stylesheet,javascript}` are answered with the local files (CDP `Fetch`, as
  `text/plain`: the device serves them like that, and `application/javascript` makes jQuery run them).
  An overlay drawn over those controls (an announcement, a tooltip) then needs a higher one still, with `pointer-events: none`.
* The icon must not rely on MOD UI's film/knob widgets; draw it yourself. Outputs are laid out by MOD UI
  (`.mod-pedal-output`: 56 px per jack and 13 px under it, so labels drawn beside them are 69 px apart): with many outputs use a CSS grid with several columns.
* **A custom settings page** (`modgui:settingsTemplate`; the full guide is `docs/custom-settings-pages.md`, read it first): root absolutely positioned over the whole window, a
  `.js-close` button (the window closes with it), the assignment buttons as `[mod-role=input-control-address]` with
  `mod-port-symbol` (MOD UI adds the `addressed` class), and the saved-presets block copied from MOD UI's
  `html/resources/settings.html` (`.mod-presets` ...) so it keeps working. Rules `.mod-presets {width: 322px !important}`
  etc. need overriding.
* **Touch first**: targets of at least 44 px, `touch-action: manipulation`, no hover-only information,
  `prefers-reduced-motion` respected, layouts checked from 320 px to 1920 px with no horizontal scroll. Provide a
  fallback before any `color-mix()`.
* On the MOD Duo there are no plugin pop-ups: if the plugin changes something the musician should notice, the
  icon itself must show it.
* **The vendor is on the face of the plugin**: the header of every icon has the name of the plugin and, under it, the vendor
  in small type (`{{brand}}`, which is the `modgui:brand` of `modgui.ttl`: never write it by hand). The plugins other than Gossiper have no
  mark beside the name; Gossiper keeps its speech bubble.
* `screenshot.png` is about 500 px wide and `thumbnail.png` about 150 px, both transparent around the plugin. They stay **PNG**:
  MOD UI and MOD's tools read them (`modgui:screenshot`, `modgui:thumbnail`). The standard picture of a MOD pedal shows the
  **sockets** on both sides (the part of a jack box that sticks out: 6 to 16 px) and **no plug**: `shots.mjs` makes them with
  `plugs=0` and a crop that takes the sockets, the 2 px ring of the body and its shadow, so nothing is cut. A socket must stick out
  of the ring: a body with a `box-shadow` ring needs its output column moved out by the width of the ring (Tetr4 does).
* **Read-only information must not look like a control.** On the settings pages, what only shows a state (the pattern that plays,
  the active preset, the last control used, the preview of a pattern, the number tags of the rows) is flat: no fill, no shadow, no
  pill, no sunken box (raised means button, sunken means text field). A rule at its side in the colour of the state, the caption in small capitals and the value
  as plain text. Details in `docs/custom-settings-pages.md` (section 9).
* **The settings page has every control the icon has** (and more room to show it): the page of a plugin with a pedal face is the
  place to play it from a phone or a tablet, so nothing that is on the pedal may exist only there. Kill Switch: the top bar has Mono,
  Kill, the page arrows and Close; under it, on every page, **what plays** as a flat strip (`.kss-glance`: its name and the two rows of the
  steps); then the pages: the choice of pattern (every one at hand as a grid, or `< name >` arrows when the screen is too small for the grid:
  `data-choice` of `.kss`, decided by trying the layouts), the **steps as LEDs** (a recessed cell that lights, as Hept7's outputs do; white for
  the left side, red for the right one) which are also the editor, tempo and feel, and the saved presets. The LEDs of Custom change level
  with a tap; those of a built-in pattern open a dialog (`.kss-modal`, inside the page, so it has the theme of the plugin and survives the
  Performance view) that asks whether to define a Custom pattern from it: *yes* writes the length, the steps per beat and every step into the
  custom ports first and only then switches `pattern`. Length and steps per beat are with the LEDs and only show while Custom plays (`data-custom`;
  the layout measures with them shown, so the page does not jump).

## Size of the bundles

The units have little storage, and musicians install many plugins: what a bundle puts on a unit is kept small. Check it
when a change adds files: install into an empty folder (`make -C plugins install DESTDIR=/tmp/x`, with the Dwarf binaries)
and add up the bytes.

* **No GIF.** An animation is one animated WebP (every browser MOD UI runs in plays it, and so does GitHub). Never record,
  commit or embed a GIF.
* **The manual is not one big file.** `modgui/manual.html` holds the text, the CSS and the scripts; its pictures are files
  of `modgui/manual/`, written by the builder and asked as `/resources/manual/<file>?uri=<plugin uri>&v=<hash>`. Nothing is
  put in base64 on the device (it costs a third more). A relative link does not work in MOD UI (the page is
  `/effect/file/documentation`), and `/resources/` serves the files of `modgui/` (`modgui:resourcesDirectory`). The
  documentation site writes them as files too (`Pictures` in `build_site.py`: `plugins/<name>/pictures/`), with their sizes in the page.
* **Everything is minified**: the manual by its builder; the TTLs and the modgui (JS, CSS, HTML templates) **when they are
  installed**, by `plugins/tools/minify/minify.py`, which every `install-<plugin>` target and `tools/desktop/package.py`
  run on their copy. **Write and commit the sources readable**; never minify them by hand. A new plugin's install target
  needs the `$(call minify,...)` line. The minifier runs inside the unit's builder: standard library only (plus the
  vendored `rcssmin`), nothing newer than Python 3.6. Its JavaScript part is our own tokenizer, because the Python
  minifiers break template literals inside template literals; after changing it, or after using new syntax in a script,
  compare before and after (`esbuild --minify` of the original and of the minified file must be the same; `serdi` for
  the TTLs).
* **A picture is only as big as it is shown**: WebP, cropped to the point of the step.

## Display widgets

Plugins can draw on the display of a MOD Dwarf or Duo X where the device implements the aLabs HMI widgets extension
(https://github.com/sejerpz/alabs-hmi-widgets, header copied in `src/hmi/`; ISC, listed in `NOTICE`). Details and the preview tool: `tools/hmi-preview/README.md`.

* Range Octaver (`range`, `neck`, `voices`) and Light Terrarium Poly Octave (`voices`) have
  widgets too: `src/hmi/range-octaver-widgets.c` and `terrarium-poly-octave-widgets.c`, with the level bars of `widget-levels.h`.
* **The widget code stays out of the plugin's main file**: the plugin fills a view (what to show) and calls `*_widgets_run`; drawing, the list of what is on a display and the signature are in the widget file (`src/hmi/<plugin>-widgets.c`, `src/lv2/*/lv2-*-widgets.c`). Add the file to the plugin's `build-<name>` target.
* A widget is declared in the TTL (`ahw:widget`, with `ahw:minWidth/minHeight`, a natural size and `ahw:suggestedPorts`) and has a
  symbol that is kept in a pedalboard: **never rename it after a release**. The order of `WIDGET_SYMBOLS` is the plugin's own enum.
* A widget **never assumes a size**: it learns the area in `widget_shown`, and draws the whole area every time. Dwarf areas run from
  40 x 37 to 128 x 64 and footers of 10 px, the Duo X's from 63 x 8 to 128 x 64; a widget declares the smallest area it reads well in
  (at most 51 x 8 for a footer, 40 x 30 for a column) and adapts by size, not by device.
* The display is **1 bit**: no grey. Use the checker (`canvas_checker`) as a grey, the 5 x 7 font (6 px a character) where it fits
  and the 3 x 5 one where it does not; a text is cut, never wrapped. Read-only widgets show state: do not draw buttons.
* Drawing happens in `run()` through `widgets_run` (a *signature* of the state, redrawn when it changes, at most 20 Hz; the host
  merges and queues, it never blocks). `widget_shown` and `widget_hidden` come from another thread: use the seqlock slots of
  `hmi/widget-host.h`, do not keep the handle anywhere else.
* **A widget cannot learn from the host what MIDI, CC or CV assignments there are**: mod-host calls `addressed` for the device's own controls only. Gossiper's
  settings page watches the `addressed` class that MOD UI puts on its assign buttons and writes it into the `footswitch_in_use_N` ports (not on any page, not
  `notOnGUI`: that would take them out of the script's `set_port_value`). The widget shows the union of both.
* **Compare before and after** like any change to `run()` (`host.c` has `hash` for the audio and CV outputs), check with
  ASan/UBSan on every area size, and look at `tools/hmi-preview/preview.py gallery`. There is no device test here: say so.

## Documentation

* `Readme.md`: one section per plugin (what it is, features, links); update the build/`docker cp` lists.
* User manual: `plugins/resources/<name>.lv2/docs/manual.md` (+ `images/`), built into `modgui/manual.html` (section "HTML manuals").
  There are no PDF manuals: do not generate or commit them. `modgui:documentation` points to the HTML.
  `docs/` is not installed on the device, only `modgui/` is. Images come from the preview tool.

## MOD Desktop builds

The releases also hold the plugins built for the computer (job `desktop` of `release.yml`; guide: https://github.com/mod-audio/mod-desktop/blob/main/docs/plugins.md). A unit's
`.so` is ARM Linux and MOD Desktop cannot load it, so each system gets a native binary in `<plugin>-<system>.lv2.zip` (macOS: universal arm64 + x86_64, minimum 10.15, `.dylib`,
signed ad hoc; Windows: 64 bits `.dll` from MSYS2 UCRT64 (its MINGW64 has no LV2 package any more; the C runtime is Windows 10's); Linux: x86_64 `.so` on the oldest runner, for the oldest glibc).

* `plugins/Makefile` builds `<plugin>$(BINARY_EXT)` (`.so` by default, which is what the manifests say and what the units load); the desktop jobs pass `BINARY_EXT=.dylib`/`.dll`
  and `MACOS=true`/`WIN32=true`. `tools/desktop/package.py` copies the bundle without `docs/`, writes the extension in the manifest of the copy (`lv2:binary`), minifies the copy and zips it.
  The bundles of the repository are never changed: the manifests keep saying `.so`.
* **Keep the binaries self-contained**: only the system's C runtime (`otool -L`, `ldd`, `objdump -p` show it). No library from Homebrew or MSYS2, no `libgcc_s` DLL (`-static-libgcc`).
* To try it here: build with the flags of `release.yml`, run `package.py`, check `lipo -archs` / `file`, and `dlopen` the binary in a tiny host and call `lv2_descriptor(0)`.
  macOS and Linux were checked that way; the Windows build was cross-compiled with mingw-w64 (Docker: Debian's `gcc-mingw-w64-ucrt64`, whose `.a` files need `ranlib` first)
  and never run on Windows. Say so.
* The build must have no warnings on gcc as well (Linux CI): `-Wformat-truncation` found a `char text[4]` for an `int` once.

## Animations and alternative thumbnails

Every plugin has, in `plugins/resources/<name>.lv2/docs/` (not installed on the device; the manual copies the ones it
shows to `modgui/manual/`), and all of them are shown in the
plugin's section of `Readme.md`:

* `images/<name>-demo`: the plugin on the pedalboard, used the way a musician would (a few taps on the footswitches
  and switches, a rename). `images/<name>-settings`: its settings page, going through every page with the arrows of
  the top bar. A plugin without a settings page of its own has no second animation. **Each one is one animated WebP; there is no
  GIF** (section "Size of the bundles"): in the Readme and on the site as `<img src="x.webp">`, in `manual.md` as
  `![caption](images/x.webp)`.
* `alternative-thumbnail.webp` (400x400, transparent outside the rounded square), drawn by `alternative-thumbnail.html`
  next to it: a **simpler, more abstract** picture than `thumbnail.png`, like the first image of a plugin in the Anagram
  marketplace: flat shapes in the colours of the plugin, **no text**, no real UI. It is for internal use (MOD UI does not
  read it); keep it in the Readme next to the title of the plugin.

The full guides, written for other developers, are [docs/making-animations.md](docs/making-animations.md) and
[docs/alternative-thumbnails.md](docs/alternative-thumbnails.md): keep them in step with the tools. In short (needs Node 22+, Google Chrome and `pip install pillow`; the preview starts by itself):

```bash
node tools/media/record.mjs all                    # every animation (.webp)
node tools/media/record.mjs tetr4-switch settings  # one: <plugin> <demo|settings>
node tools/media/thumbnails.mjs                    # every alternative-thumbnail.webp
node tools/media/shots.mjs all                     # the pictures of the manuals (docs/images/*.webp), modgui/screenshot.png and thumbnail.png
node tools/media/shots.mjs kill-switch screenshot.png   # one picture of one plugin
```

* `record.mjs` drives the preview (`tools/modgui-preview/frame.html`) through the Chrome DevTools, runs the script of
  `tools/media/scenarios.mjs`, captures frames while it runs and `build_webp.py` puts them together (identical frames are
  merged, endless loop). The input is shown as a **finger** (a circle that glides to what is tapped), not as
  a mouse pointer: the interfaces are touch first. The taps are real mouse events, so `:active` states are recorded.
* **Chrome must be cleaned up** (full rules: [docs/making-animations.md](docs/making-animations.md#9-cleaning-up-after-chrome)).
  Each picture/animation starts a headless Chrome with a 50-150 MB profile (`media-chrome-*` in the temporary folder);
  the tools remove it on a normal end only. Scratch scripts use `launch()` from `cdp.mjs` with `try/finally { page.close() }`
  (or `--user-data-dir="$(mktemp -d)"` and `rm -rf` it), never a Chrome started with `&`. After a failed or interrupted run, and
  at the end of any session that recorded a lot: `pgrep -fl 'media-chrome-'`, `pkill -f 'media-chrome-'`, then
  `rm -rf "${TMPDIR:-/tmp}"/media-chrome-* "${TMPDIR:-/tmp}"/frames-*`. Leaked profiles have filled the disk before.
* **Pictures in `docs/` are WebP, not PNG** (`docs/images/*.webp`, `alternative-thumbnail.webp`): they need transparency
  (JPEG cannot), and WebP keeps it at a fifth of the size of PNG. The tools write WebP directly; for a picture that comes from
  elsewhere, `python3 tools/media/to_webp.py FILE.png` converts it and rewrites the Markdown that mentions it (`--docs`: every
  PNG of the docs). The PNGs that MOD UI reads (`modgui/screenshot.png`, `thumbnail.png`) stay PNG. The animations are written by `record.mjs` as WebP; photos (JPEG) stay as they are.
* A scenario is short (10 to 20 s, under about 1 MB), starts and ends on the first preset, and shows the point of the plugin:
  what a press does, which output lights up, that a name is editable. The settings animation is recorded at 860 px wide
  (tablet size: it has pages); the pedalboard one is clipped to the plugin on the dark of a pedalboard. Plugins that only
  show what a controller did (Gossiper) are driven from outside with `send({type: 'change', symbol, value})`. Taps on
  hardware-assignment tiles mark them as `addressed`, which is what MOD UI does once its dialog is confirmed; do not
  show anything the real plugin does not do.
* **Re-record in the commit that changes the interface** (like the screenshot and the pictures of the manual), and look at
  the result: pull some frames out with Pillow before committing. When a selector of the interface changes, update the
  scenario.
* The alternative thumbnail is plain HTML/CSS using the colours of the plugin (copy the variables from its stylesheet);
  render it with `thumbnails.mjs` and look at it small, next to the others.

## Social preview

`docs/social-preview/social-preview.html` is the repository's cover on GitHub and in links shared on social networks (1280 x 640): the name of the
project, a line about it, the plugins' `alternative-thumbnail.webp` in a grid and the list of plugin names, each with the colour of its plugin.
`render.sh` turns it into `social-preview.png` with headless Chrome (a temporary profile, removed at the end). It stays **PNG**: GitHub only accepts
PNG, JPG or GIF there.

* **When a plugin is added (or removed or renamed), update it in the same commit**: add its `<img>` to the grid and its `<li>` to the list (colour as a
  variable on `:root`, taken from the plugin's `alternative-thumbnail.html`), keep the list in the order of the grid, run `docs/social-preview/render.sh`
  and **look at the PNG** (Read it). Resize the grid (the thumbnails, `gap`, `grid-template-columns`) so it still fits the box of
  500 x 512 px and nothing comes within 64 px of the edge: GitHub crops the card in some places. Five plugins fit as 3 + 2; do not shrink the
  thumbnails below about 150 px.
* The colour of a plugin's dot is the dominant colour of its thumbnail, not necessarily the one of its LEDs.
* GitHub has no API for this: tell the user to upload the new PNG (Settings > General > Social preview > Edit). Never say it was updated there.

## HTML manuals

`modgui:documentation` points to `modgui/manual.html`, built from `docs/manual.md` (+ `docs/manual.json`, the cover and the
colours of the plugin) by `python3 tools/manual/build_manual_html.py <plugin>|all` (`pip install markdown pillow`). The
conventions of the Markdown (steps, callouts, video cards, recipes, FAQ, pins on a picture) and of the JSON are in
[docs/html-manuals.md](docs/html-manuals.md).

* **Put a picture in every step that happens in our interface** (not in MOD UI's own dialogs); a list item with a picture is
  indented by four spaces with a blank line around it, or the numbered list breaks.
* **`manual.md` is the source; never edit `manual.html`.** Rebuild in the commit that changes the text or the interface.
* The page carries its CSS and JavaScript, minified; its pictures are files of `modgui/manual/`, which the builder writes
  and cleans (commit them with `manual.html`; never edit them: the sources are in `docs/images/`). See "Size of the
  bundles" for the addresses. Keep images small; animations only where they tell something. To read a built manual, start
  `tools/modgui-preview/serve.py` and open the address it prints (opening the file from disk shows no pictures).
* Pictures must stay in proportion at every width (phone 390, tablet 820, desktop 1440; light and dark theme): look at
  the three widths before committing, especially the cover picture.
* **Pictures of the interface in a manual go stale when the interface changes** (a step that shows a button, a settings
  page). The ones of the steps are made by `tools/media/shots.mjs` from `tools/media/shot-specs.mjs` (state, ring, finger,
  crop): run it in the same commit, with the target highlighted and the finger on it, and search the
  manuals for what you changed. Pictures of MOD UI's own dialogs are not ours to redo.
* Facts in a manual come from the plugin (the TTL, the factory presets, the code), not from memory: check a recipe or a
  port against `presets.ttl` / the TTL.
* **The manual carries the version of the plugin it was written or updated for**: the `lv2:majorVersion.minorVersion.microVersion`
  of its TTL at that moment (`1.2.5`). Put it in `manual.json` (`"version": "v1.2.5"`, the cover) and in `manual.md` (the `Version` row of
  the Specifications table, or a last line *This manual is for version 1.2.5 of ...* when there is no table). Update both whenever you
  change the manual or rebuild it for a changed interface, in the same commit as the version bump; the builder warns when
  `manual.json` and the TTL differ.
* Raise `lv2:microVersion` when the manual changes (the modgui cache).

### The interactive manual

A manual can have one section in which **the real plugin runs inside the page**: a ```` ```interactive ```` block in `manual.md` plus `docs/interactive.json`
(the areas to tap and the guided tours). Full guide: [docs/interactive-manuals.md](docs/interactive-manuals.md); read it first. Every plugin has one (section 3 of Kill Switch, Hept7 Switch and Gossiper, section 4 of Tetr4 Switch).

* **It is never a copy of the interface.** `tools/manual/interactive.py` embeds the bundle's own icon and settings templates, stylesheet and script
  (in a same-origin `srcdoc` iframe) and runs them against `tools/manual/interactive/host.js`, a stand-in for MOD UI (jQuery 1.9.1, the start event, `funcs`,
  the simulated host of `Preset_selector_N`, the settings window, MOD UI's assignment dialog drawn in a simplified way). Rebuild the manual and it follows the
  interface. Do not put plugin-specific code in `host.js`: add what the TTL gives (ports), as `tools/modgui-preview/frame.html` does.
* **A change to the interface can break it**: the selectors of `interactive.json` (`select`, `tap`, `ring`) are the classes of the modgui. When you rename a
  class or move a control, search `docs/interactive.json` and run every tour (Next to the end, then Back to the middle). Rebuild the manual in the same commit,
  with the version bump of the manual.
* **Tours must be replayable from the clean plugin**: Back and the step list reload the frame and redo what the steps before did, at once.
  Write the first step for the defaults of the TTL, and do not show what the plugin does not do.
* The area `text` and the tours say facts about the plugin: take them from the TTL, the factory presets and the code, like the rest of the manual.
* Drive the page with `launch()` of `tools/media/cdp.mjs` and close it (`try/finally`): see "Chrome must be cleaned up". The way in is
  `document.querySelector('.ix-frame').contentWindow.Host`.

## Documentation site

`tools/site/build_site.py` builds a static site (landing page, the user manual of each plugin, the guides of `docs/` and
the preview's README) that `.github/workflows/docs.yml` builds and `release.yml` (job `site`) publishes on GitHub Pages: `python3 tools/site/build_site.py --out _site`
(`pip install markdown pillow`; Python 3.12+). It renders the manuals and the guides with `tools/manual/build_manual_html.py`,
so they look like the manuals of the device (the pictures of a manual are files beside its page, loaded when they are near).

* **"Install on MOD"** (a prominent button on each card, first or right after *Try it*) goes to the page of the MOD Cloud Builder that installs a stored build on a unit plugged in over USB.
  `tools/store/cloud_build.py` makes it: it sends `store/<plugin>.mk` (pinned in memory to a commit that is on GitHub) to `builder.mod.audio` over socket.io
  (`build`, type `buildroot`, `persistent`: the Duo, Duo X and Dwarf builds are kept, minutes in all) and gets the id of the stored build, so the page is
  `http://builder.mod.audio/install/<id>`. `release.yml` runs it (job `cloud`; a failure only leaves the links out, and the release does not wait for it: the job `links` adds them to its notes) **on every push to the main branch, and on any other
  branch only when started by hand** (Actions > Build and release > Run workflow, `cloud_build` on): the links go in the notes of the release and, from the main
  branch, to the site (`docs.yml` is called by the job `site` and gives `build_site.py` the JSON, `--installs`). The main branch is `MAIN_BRANCH` in the job `version`. The page must be that one: **mod-ui only accepts the `rplsocket` of pages of `*.mod.audio` and `localhost:8010`** (`check_origin`), so an
  install button of our own on the GitHub Pages site is refused with a 403. Never forge the `Origin` header to get round it. Every run stores a new build on
  the builder (about 20 MB per plugin): do not call it more often than a release of the main branch or a test version somebody asked for.
  The job `cloud` keeps the links in a cache keyed by the hash of `plugins/` (without `docs/`), `store/` and `cloud_build.py`: when none changed (a push of only documentation)
  it reuses them and builds nothing; only a build that succeeded is cached.
* **What only the site has around a manual or a guide** (the bar with the way back, *Try it* and *Install on MOD*, the previous and next guide, `bar.css`) is added by `build_site.py`
  to its own copy. Never put it in `manual.md`, `manual.json` or the manual builder: the manual of a unit is the plugin's documentation, not a page of the site.
* **"Listen" on the cards is hidden** (`LISTEN` in `build_site.py`; the user's choice: it did not make clear what the effects do). Do not show it again without a
  better idea agreed with the user. It runs the plugin itself (`listen.js`; the ports it sets are `listen` of `demos.json`), never a recording of it, and loads nothing before the tap.
* **Store links are checked, not trusted**: each build of the site asks the MOD store which plugins it has (`tools/store/published.py`) and only those get a *Store page*
  link, on the card and in the site's copy of the manual, whatever `manual.json` says. If the store does not answer, the link is left out with a warning. A plugin that
  enters the store gets its link at the next build of the site. The manuals on the units and the Readme are not checked: their links are written by hand.
* **The landing page has two sections**, *Utilities* first (the plugins that were officially released) and then *Effects* (`UTILITIES` in `build_site.py`). The text of a card is `card` of `manual.json` (else its
  `subtitle`), one sentence; the cover shows the three utilities of `COVER`, real pedals in use, whole and
  legible, never the abstract thumbnails; only the utilities say "for MOD devices". No badges on the cards, and one filled button in each, in the colour of
  the plugin; the strip of colours is only on the cover. A card shows the first frame of `<name>-demo.webp` and plays it one card at a time, with a pause button
  (`cards.js`). The site has its own font (Figtree, `tools/site/fonts/`); the manuals on a unit do not, to stay small.
* **A new plugin** appears on the site by being added to `PLUGINS` in `tools/site/build_site.py` and having `docs/manual.md`,
  `docs/manual.json` (title, tagline, badges, colours, links), `docs/alternative-thumbnail.webp` and the two animations (.webp). **A new guide**
  is added to `GUIDES` (and `GUIDE_TAGLINES`) in the same file.
* **The landing page is for musicians; the guides are on `build-your-own.html`**, which the landing page only links to. The Markdown
  files are what an LLM should read, so every page made from one links to it (raw, on GitHub): the cards, the top of each guide, the end of each
  manual, `<link rel="alternate" type="text/markdown">` and `llms.txt`. Keep that when adding a page.
* A link from a guide to another guide becomes a link to its page; a link to any other file becomes a link to it on GitHub: write
  guides with relative links to files (`../CLAUDE.md`, `./making-animations.md`), never with absolute URLs of this repository.
* Fenced code blocks inside a list item are turned into code blocks after the item (Python-Markdown does not nest them);
  prefer a fence at the left margin.
### Trying a plugin in the browser

A plugin can have a `plugins/<name>/try.html` on the site where it really runs (guide: [tools/web-demo/README.md](tools/web-demo/README.md)): its C code compiled to
WebAssembly with its own `build-<name>` recipe, its own modgui, and a guitar, a file or an instrument as the input.

```bash
python3 tools/web-demo/build_wasm.py --out _wasm            # Docker (or emcc) and the LV2 headers
node tools/web-demo/test_web_demo.mjs _wasm                 # the plugins, in Node (docs.yml runs it too)
python3 tools/site/build_site.py --out _site --wasm _wasm   # without --wasm: the site with no demos
node tools/web-demo/check_site.mjs _site --shots out        # every demo in Chrome (it starts, sounds and answers), Listen on the cards, no page wider than the screen
```

* **Never copy or simulate a plugin for its demo**: the DSP is the `.wasm` and the interface is the bundle's. `demos.json` only says what is around it.
* **Gossiper, Tetr4 Switch and Hept7 Switch are `hidden`** in `demos.json` (the user's choice: controlling effects of the page through CV outputs was
  confusing). They are still built and tested; do not show them again without a better idea agreed with the user.
* Sound the page adds (the rig that CV outputs switch, the synthesizer) must be labelled as the page's, not the plugin's.
* A new port needs nothing here (the ports come from the TTL); a new **required** LV2 feature must be added to `host.c`, or the demo does not start.
* `frame.js` relies on how `tools/manual/interactive/host.js` calls the script of the plugin: run `check_site.mjs` after changing that host.

### Publishing

* **The main branch is `main`** (`MAIN_BRANCH` in the job `version` of `release.yml`): the site is published from it, its releases are the "Latest" one and it builds on the
  MOD Cloud Builder on every push. Settings needed once: *Pages > Source: GitHub Actions*, and `main` allowed in
  *Environments > github-pages > Deployment branches* (GitHub only allows the default branch at first).

## Git

* Never commit build output or editor/Python leftovers: `*.so`, `__pycache__/`, `*.pyc`, `.DS_Store`, `out/`,
  `binaries/` (all in `.gitignore`). Run `git status` before every commit and add files deliberately.
* Commit messages: `<plugin or area>: what changed` in the subject, the why in the body. Small, reviewable commits;
  generated files (PNG, WebP, manual.html) go in the commit of the change that produced them.
