# Making the bundles smaller: what was done and what is left

**Status (November 2026): the first round is done; nothing else is planned.** Do not start any of the actions below
without being asked. This file keeps the measurements, so that the work can be taken up again without repeating them.

The MOD units have little storage, and a musician with many plugins pays for every one of them. The rules that came out
of the first round are in [CLAUDE.md](../../CLAUDE.md), section "Size of the bundles".

## 1. What was done

| | Action | How |
|---|---|---|
| A | No GIF | every animation is only an animated WebP |
| B | The pictures of a manual are files | `modgui/manual/`, asked as `/resources/manual/<file>?uri=<plugin>&v=<hash>` |
| D | Everything is minified | the manual by its builder; TTLs and modgui at install time ([minify.py](../../plugins/tools/minify/minify.py)) |

Installed size of the seven plugins on a MOD Dwarf (every file of the bundle; MB = 1 000 000 bytes). "Before" is commit
`da3e97f`. Both columns of this table have the same binaries, cross compiled with the toolchain of the builder:

| Plugin | Before | After | Saved |
|---|---|---|---|
| Hept7 Switch | 5.28 | 2.18 | 59% |
| Tetr4 Switch | 5.10 | 2.16 | 58% |
| Kill Switch | 4.73 | 1.83 | 61% |
| Gossiper | 3.97 | 1.68 | 58% |
| Light Terrarium Poly Octave | 2.64 | 1.18 | 55% |
| Range Octaver MIDI | 2.32 | 1.31 | 43% |
| Range Octaver | 2.16 | 1.20 | 45% |
| **Total** | **26.20** | **11.54** | **56%** |

The manuals went from 24.13 to 9.71 MB, the modgui (without the manual) from 0.65 to 0.45 MB and the TTLs from 0.24 to
0.20 MB. Counted in 4 KB blocks of a disk: 26.38 to 12.48 MB (83 files became 349).

The build of `./build moddwarf srmourasilva-plugins` itself gives **11.65 MB** (its binaries are 0.11 MB bigger). That
build was installed on a MOD Dwarf (firmware v1.14.0.3370-stls19) through `/sdk/install`: MOD UI read the ports of the
seven plugins as the sources say, served every modgui file and manual picture byte for byte, and the seven manuals and
their guided tours ran in Chrome from the unit without errors. The unit was then rebooted and the plugins were tried on a
pedalboard.

## 2. Where the 11.65 MB are now

| Part | Bytes | Files |
|---|---|---|
| Animations of the settings pages, in the manuals | 3 183 496 | 5 |
| Still pictures of the manuals | 2 671 606 | 163 |
| `manual.html` (text, CSS, scripts, the interactive section) | 2 141 997 | 7 |
| Animations of the plugins on the pedalboard, in the manuals | 1 491 614 | 7 |
| `screenshot.png` and `thumbnail.png` | 781 558 | 14 |
| Binaries | 510 400 | 7 |
| modgui JavaScript, CSS and HTML | 454 493 | 28 |
| TTLs and license | 198 004 | 27 |
| Animations of the device display, in the manuals | 112 208 | 7 |
| Pictures of MOD UI used by the interactive section | 106 575 | 84 |

## 3. What is left

Savings are for the seven plugins together. The ones marked *measured* were obtained by converting the files of the
installed build; nobody looked at the quality of the converted pictures, and none of these is implemented.

| | Action | Saves | Effort | Kind of number |
|---|---|---|---|---|
| 1 | Take the settings page animations out of the manuals | 3.18 MB | low | measured |
| 2 | Still pictures as WebP quality 75 (2.67 → 1.65 MB) | 1.02 MB | low | measured |
| 3 | Screenshots and thumbnails with 256 colours (0.78 → 0.12 MB) | 0.66 MB | low | measured |
| 4 | Animations at WebP quality 60 (4.68 → 3.80 MB) | 0.88 MB | low | measured |
| 5 | The interactive section loads what is already on the unit | about 1.1 MB | medium | estimate |
| C | The animations of the interface made by JavaScript | about 4.6 MB | high | estimate |

1, 4 and C act on the same files: **their savings do not add up**.

**Suggested order.** First 1, 2 and 3 (about 4.9 MB, to some 6.8 MB), which are little work. Then see whether C is
still worth it: after 1, only the 1.49 MB of the pedalboard animations are left for it to save. C with 2, 3 and 5 was
estimated at about 4.3 MB.

### 1. Settings page animations

The interactive section of every manual already shows the settings page, live and with guided tours. Remove the figure
`images/<name>-settings.webp` from `docs/manual.md` (check that the text around it still reads well), rebuild, raise the
versions. The animations stay in `docs/images/` for the Readme and the site, which are not on a unit. Range Octaver and
Range Octaver MIDI do not show theirs in the manual. The site builds its manuals from the same Markdown, so it loses the
figure too.

### 2 and 3. Lighter pictures

* Still pictures: `tools/media/shots.mjs` writes WebP at quality 90, and `to_webp.py` too. Try 75 on a step with small
  text, in the light and the dark theme, before converting everything. Pictures of the display widgets are 1 bit pixels:
  keep those lossless.
* `screenshot.png` and `thumbnail.png` stay PNG (MOD UI reads them). The number was obtained with Pillow
  (`Image.quantize(256, method=FASTOCTREE)`, `optimize=True`); look at the gradients and the transparent shadow, and try
  `pngquant`, which dithers better. Do it in `shots.mjs`, or the next screenshot is big again.

### 4. Animations at a lower quality

`WEBP_QUALITY` in [build_webp.py](../../tools/media/build_webp.py) (80 today). Look at text at 4x zoom.

### 5. Use what the unit already has

The frame of the interactive section ([interactive.py](../../tools/manual/interactive.py)) carries its own copy of jQuery
1.9.1 (92 625 bytes in each manual, 0.65 MB in all) and of the plugin's stylesheet, script and templates (about 0.45 MB).
On a unit both exist: MOD UI serves `/js/lib/jquery-1.9.1.min.js` (checked on a Dwarf) and
`/effect/file/{javascript,stylesheet,iconTemplate,settingsTemplate}?uri=...`. The templates and the stylesheet are
Mustache, rendered at build time today: the frame would have to render them. Keep the embedded copy for the site (as the
pictures do: a function that gives the address). Think about what happens when the manual and the installed modgui differ.

### C. Animations by JavaScript

The pedalboard and settings animations would be the plugin itself, running in the frame the interactive section already
has, driven by a script. What exists: `Host.tap(selector)` and `Host.type(selector, text)` in
[host.js](../../tools/manual/interactive/host.js), and the player of the guided tours (finger, rings) in `panel.js`; an
animation could be a tour that plays by itself. What is missing: drags (`turnKnob` and `slideTo` of
`tools/media/scenarios.mjs` use real mouse events through Chrome's DevTools), a looping player, and the scenarios written
in a form the page can run (ideally the same ones the recorder uses, or there are two to keep in step). The Readme and the
site would still use recorded WebP, and the animations of the device display stay pictures (they are not the web
interface). The estimate assumed 12 KB of player and script per manual; nothing was prototyped.

### Not measured

* Leaving on the unit only a page that links to the manual on the documentation site: the seven plugins would take about
  2 MB, but reading a manual would need the internet.
* The binaries (already stripped) and the TTL comments' text (`rdfs:comment`), which MOD UI shows.

## 4. Measuring again

```bash
# 1. build for the Dwarf in the builder (Readme, "Build") and copy the bundles out of the container, into dwarf/
# 2. add them up
python3 - dwarf <<'EOF'
import sys
from pathlib import Path
total = 0
for bundle in sorted(Path(sys.argv[1]).glob("*.lv2")):
    size = sum(f.stat().st_size for f in bundle.rglob("*") if f.is_file())
    total += size
    print(f"{bundle.name:40} {size / 1e6:6.2f} MB")
print(f"{'total':40} {total / 1e6:6.2f} MB")
EOF
```

Without the builder, `make -C plugins install DESTDIR=<empty folder>` after a build gives the same files, with the
binaries of the computer instead of the unit's.

## 5. Things learned on the way

* MOD UI serves any file of `modgui:resourcesDirectory`, subfolders included, as `/resources/<file>?uri=<plugin>`; a
  relative link in the manual does not work. It asks the browser to cache for a year.
* The MOD UI of the Dwarf (Python 3.4) serves `.webp` as `application/octet-stream`. Chrome shows the pictures anyway;
  other browsers were not tried.
* The builder of the units has Python 3 (3.11 for the Dwarf, 3.6 for the Duo), so the minifier can run there. Node cannot
  be counted on.
* rJSmin 1.3.0 takes spaces out of the text of a template literal inside another one (`` `a ${`${b} ${c}`}` ``). Tetr4 and
  Hept7 Switch write such literals: this is why the JavaScript minifier is our own.
