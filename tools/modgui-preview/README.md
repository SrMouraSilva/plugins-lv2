# modgui preview

Look at (and click through) the interface of the plugins of this repository in your browser, without installing
them on a device. It works with every bundle in `plugins/resources/*.lv2` that has a `modgui`.

```bash
# MOD UI is only needed for its stylesheets and scripts: clone it next to this repository
git clone https://github.com/moddevices/mod-ui ../mod-ui

python3 tools/modgui-preview/serve.py        # or: --mod-ui PATH/mod-ui/html, or MOD_UI_HTML=...
```

Open <http://localhost:8000/> (`?plugin=gossiper` picks the plugin). The files of the plugin are read from disk on
every request, so edit `plugins/resources/<plugin>.lv2/modgui/*` and reload. Only the Python standard library is used.

The server also answers MOD UI's addresses of a built manual, `/effect/file/documentation?uri=<uri>` (it prints one for
each plugin when it starts) and `/resources/<file>?uri=<uri>`, which is where the manual asks for its pictures: opened
from the disk, a manual shows none.

* **Plugin**: any bundle. Ports, parameters, the default state and the factory presets are read from its TTL files
  (`<plugin>.ttl`, `presets.ttl`, `modgui.ttl`), so a new plugin needs no change here
* **View**: the plugin on the pedalboard, or its settings page, if it has its own (`modgui:settingsTemplate`).
  Plugins without one use the generic settings window of MOD UI, which is not previewed
* **Manual**: the plugin's HTML manual (`modgui:documentation`, `modgui/manual.html`), in the same frame, so you can see it at
  the widths of the Screen and As MOD UI shows it buttons. The arrow beside it opens it in a tab of its own, which is how
  MOD UI shows it. The button is disabled for a plugin without a manual (`?view=manual` also picks it). Rebuild it with
  `tools/manual/build_manual_html.py` and reload
* **Screen**: the page is rendered inside a frame of that width, so a responsive layout can be checked
* **As MOD UI shows it**: a phone, a phone on its side or a tablet the way MOD UI really appears on it. MOD UI's page has
  no `<meta name="viewport">` and its body is at least 1024px wide, so a touch device lays it out ~1024px wide and
  shrinks it to the screen; `@media` queries on the viewport then never match. The frame is drawn 1024px wide, scaled
  to the screen, and told it is a touch screen of that size (`screen.width`, `pointer: coarse`): what the Screen buttons
  (a plain narrow frame) cannot show. Hept7's settings page measures itself instead of using media queries
* **Device**: MOD Dwarf, Duo X or Duo (also `?platform=dwarf|duox|duo` in the address of the page). It sets the `PLATFORM` global that MOD UI defines from the hardware descriptor of the
  device (`dwarf` by default). A modgui script can tell the devices apart by it: Tetr4 Switch disables
  its screen pop-up tiles on `duo`
* **Preset**: starts the interface with the values of a factory preset
* **Ports**: change a control port as the host would (a footswitch, a knob, MIDI...), to see how the interface
  reacts, for instance the display of Hept7 Switch announcing a change of preset (filter `selector`, tick one)

* **Host answers after**: for plugins with `Preset_selector_N` ports the frame also simulates MOD UI and the plugin: it
  sends nothing when a port already has that value (as `setPortValue` does), and answers after the chosen delay by
  turning the previous selector off, the new one on and (Tetr4 Switch, where it is an enumeration) moving `Preset_combobox`, leaving out, as mod-host does, the
  port the change came through (the host already holds that value). It reproduces races that a script's instant
  `.click()` never shows. `scenarios.html` runs eight of them (quick clicks, a dropped click, a change from
  outside...) at several delays and says which pass; `scenarios.html?run=1&latency=400` runs them at once and puts
  the number of failures in the page title, for a headless browser
* **Clickable check**: after loading, the frame tests (`elementFromPoint`) that every button/input of the visible view
  can actually be reached, and shows a red bar listing the ones that something covers. MOD UI puts a drag handle
  (`z-index: 20`) over the whole icon, so a control without `position: relative; z-index: 30` cannot be clicked on a
  real pedalboard, even though a script's `.click()` works. The frame also gives the plugin icon and the settings
  window the same `z-index` MOD UI gives them (30 and 1000)

It loads MOD UI's own CSS, jQuery and Mustache and renders the templates the way `modgui.js` does, but there is no
plugin behind it: the ports only hold the values they are given, and what the interface asks the plugin to do is
only logged (`__log` in the frame's console). Apart from the selector simulation above, the plugin does not react
to its own controls. It does not replace a test on a real pedalboard (stacking of the
settings window, the position of the jacks, the device HMI, ...). The C side is not covered here.

`ttl.py` is a small Turtle reader for the subset used by these bundles. If a TTL uses something it does not
understand, the page says so.
