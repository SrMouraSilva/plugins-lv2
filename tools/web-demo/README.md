# Running a plugin in the browser

A plugin of the documentation site can have a **Try it** page: the plugin itself runs in the page, with its real interface, and
a guitar, a file or your own instrument plays through it. Nothing is installed and nothing is sent anywhere.

Nothing is rewritten for the web. The C code of the plugin is compiled to WebAssembly with the recipe of its Makefile, and the
interface is the modgui of the bundle, so a demo cannot fall behind the plugin.

## 1. Build and look

You need Docker (or [Emscripten](https://emscripten.org/) in the `PATH`), the LV2 headers (`lv2-dev`, or `brew install lv2`), the
submodules (`make -C plugins submodules`, once) and `pip install markdown pillow`.

```bash
python3 tools/web-demo/build_wasm.py --out _wasm            # the plugins, as .wasm (add a name to build only one)
node tools/web-demo/test_web_demo.mjs _wasm                 # runs them in Node: do they do their work?
python3 tools/site/build_site.py --out _site --wasm _wasm   # the site, with the Try it pages
node tools/web-demo/check_site.mjs _site                    # opens every demo in Chrome: does it start, does it sound? (and *Listen* on the cards, and the width of every page)
python3 -m http.server -d _site 8000                        # http://localhost:8000
```

Opening the files from disk does not work: AudioWorklet needs `https` or `localhost`. Without `--wasm` the site is built with no
demos, which is enough to work on the manuals and the guides.

## 2. How it works

```
 frame.html                        try.html                         audio thread
 the modgui of the bundle          demo.js                          worklet.js
 frame.js (in MOD UI's place)  ->  port values                  ->  host.c + the plugin (.wasm)
                               <-  output ports, changes, MIDI  <-  one output for each audio or CV jack
                                   guitar -> plugin -> speakers
```

* `host.c` is a tiny LV2 host, linked with one plugin. It makes the ports the TTL declares, gives the plugin `urid:map` and the
  control port change request, and collects what the plugin asks for and the MIDI it sends.
* `worklet.js` calls it for every block of 128 samples in an `AudioWorkletProcessor`.
* `page.py` reads the ports from the TTL and writes the page. The frame is the one of the
  [interactive manuals](../../docs/interactive-manuals.md); `frame.js` replaces their simulated plugin with the real one.
* `tools/site/listen.js` is *Listen* on the cards of the landing page (hidden now: `LISTEN` in `tools/site/build_site.py`): the same plugin and worklet, once through a recording, without the interface.
* `demo.js` is the page: what plays, the comparison with the dry signal, and what the outputs are connected to.

## 3. A demo for another plugin

Add it to `demos.json`, with the name of its bundle:

| Field | What it is |
|---|---|
| `lead` | The sentence at the top of the page |
| `clip` | The recording that is chosen at first (one of `clips`) |
| `jacks` | For a plugin with audio outputs: the `port` of each one. With a `label` it can be switched on and off; `pan` puts it on a side |
| `rig` | For a plugin with only CV outputs: what each `port` controls, an `effect` (0 V off, 10 V on) or a `param` |
| `controller` | `true` draws the controller of its `docs/interactive.json` under the plugin |
| `synth` | `true` offers a synthesizer on the MIDI output |
| `listen` | For *Listen*, on the card of the landing page: the `clip`, and the ports to `set` so that the effect is heard at once |
| `hidden` | `true` leaves the plugin without a demo on the site, and keeps the rest of its entry for later |
| `try` | What to try, in a few sentences. Say only what the plugin does |

Then add a check of what it does to `test_web_demo.mjs`.

## 4. Things to know

* **There is no worker and no display.** The host offers neither the LV2 worker nor the HMI, so the plugin must work without
  them, as an optional feature asks. What a plugin computes in its worker is then computed in the audio thread: check
  the time it takes with `test_web_demo.mjs`.
* **WebAssembly has no flush-to-zero.** Very small numbers can be slow on silence; the test measures that too.
* **The labels of the scenes stay in the interface.** The page does not send `patch:Set` to the plugin: it only uses the labels
  for the display of the device.
* **The CPU figures of a browser say nothing about a MOD unit.**
* The browser only lets sound start after a tap. The first tap on the plugin counts, so it answers even before Play.

## 5. The recordings

`audio/*.mp3` come from [GuitarSet](https://zenodo.org/records/3371780) (CC BY 4.0), cut to a whole number of bars so that they loop. The
take of each one is in `demos.json`; `tools/octaver-test/fetch_audio.py` downloads the originals. The page credits them.
