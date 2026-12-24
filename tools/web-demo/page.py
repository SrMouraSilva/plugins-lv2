# Copyright 2021-2026 Paulo Mateus
#
# SPDX-License-Identifier: Apache-2.0

"""
The "Try it" pages of the documentation site (tools/web-demo/README.md): a plugin, compiled to WebAssembly, with its real
interface and a guitar to play through it. tools/site/build_site.py calls build(). Run alone it prints the ports of every
plugin as JSON, which is what test_web_demo.mjs reads.
"""
import html
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RESOURCES = ROOT / "plugins" / "resources"
sys.path.insert(0, str(ROOT / "tools" / "manual"))
sys.path.insert(0, str(ROOT / "tools" / "modgui-preview"))
import ttl  # noqa: E402

DEMOS = json.loads((HERE / "demos.json").read_text(encoding="utf-8")) if (HERE / "demos.json").is_file() else {}


def atom_ports(bundle: Path) -> list:
    """Every atom port (MIDI or not): the model of the preview only has the MIDI ones"""
    lv2 = ttl.NS["lv2"]
    graph = ttl.parse_file(bundle / f"{bundle.name[:-4]}.ttl")
    ports = next(p[lv2 + "port"] for p in graph.values() if lv2 + "port" in p and len(p[lv2 + "port"]) > 2)
    found = []
    for port in ports:
        types = [str(t) for t in port.get(ttl.RDF_TYPE, [])]
        if ttl.NS["atom"] + "AtomPort" in types:
            found.append({"index": port[lv2 + "index"][0], "symbol": port[lv2 + "symbol"][0],
                          "kind": "atomIn" if lv2 + "InputPort" in types else "atomOut"})
    return found


def ports_of(name: str) -> dict:
    """What worklet.js and demo.js need to know of the ports"""
    bundle = RESOURCES / f"{name}.lv2"
    ports = ttl.load_bundle(bundle)["ports"]
    signals = [p for kind in ("audio", "cv") for side in ("input", "output") for p in ports[kind][side]]
    controls = [p for side in ("input", "output") for p in ports["control"][side]]
    every = ([{"index": p["index"], "symbol": p["symbol"], "kind": "signal"} for p in signals]
             + [{"index": p["index"], "symbol": p["symbol"], "kind": "control", "value": p["default"] or 0} for p in controls]
             + atom_ports(bundle))
    every.sort(key=lambda p: p["index"])
    if [p["index"] for p in every] != list(range(len(every))):
        raise SystemExit(f"{name}: the demo does not know every port of the TTL")
    return {"ports": every,
            "ins": [p["index"] for p in ports["audio"]["input"]],
            "outs": [p["index"] for kind in ("audio", "cv") for p in ports[kind]["output"]],
            "cv": [p["index"] for p in ports["cv"]["output"]],
            "midi": bool(ports["midi"]["output"]),
            "watch": [p["index"] for p in ports["cv"]["output"] + ports["control"]["output"]]}


def frame(bundle: Path) -> str:
    """The page of the frame of the interactive manuals, with frame.js before its host"""
    import build_manual_html as manual
    import interactive
    import minify
    document, _ = interactive.frame_document(bundle, manual.data_uri)
    at = document.rindex("<script>")        # the script of the host is the last one
    script = minify.js((HERE / "frame.js").read_text(encoding="utf-8"))
    return f"{document[:at]}<script>\n{interactive.script_safe(script)}\n</script>\n{document[at:]}"


def listen(name: str) -> dict:
    """What "Listen", on the card of the landing page, needs: the plugin with the ports it plays with (tools/site/listen.js)"""
    demo, model = DEMOS[name], ports_of(name)
    spec = demo["listen"]
    symbols = {p["symbol"]: p["index"] for p in model["ports"]}
    ports = [{**p, "value": spec["set"][p["symbol"]]} if p["symbol"] in spec.get("set", {}) else p for p in model["ports"]]
    unknown = set(spec.get("set", {})) - set(symbols)
    if unknown:
        raise SystemExit(f"{name}: demos.json sets ports that are not there: {', '.join(unknown)}")
    return {"clip": spec["clip"], "seconds": next(c["seconds"] for c in DEMOS["clips"] if c["id"] == spec["clip"]),
            "ports": ports, "ins": model["ins"], "outs": model["outs"],
            "jacks": [{"output": model["outs"].index(symbols[j["port"]]), "pan": j.get("pan", 0)} for j in demo["jacks"] if j.get("on") or "label" not in j]}


def build(out: Path, plugin: dict, wasm: Path, head: str = "", install: str = "", others: list = ()) -> None:
    """Writes plugins/<name>/try.html and what it loads. `plugin`: docs/manual.json, with its `name`. `head`: more for its <head>.
    `install`: the page that installs it on a unit. `others`: the plugins that have a demo too, as `plugin`"""
    import interactive
    import markdown
    name = plugin["name"]
    bundle = RESOURCES / f"{name}.lv2"
    demo = DEMOS[name]
    target = out / "plugins" / name
    assets = out / "demo"
    if not assets.is_dir():
        assets.mkdir()
        for file in ("worklet.js", "demo.js"):
            shutil.copy(HERE / file, assets / file)
        for clip in DEMOS["clips"]:
            shutil.copy(HERE / "audio" / f"{clip['id']}.mp3", assets / f"{clip['id']}.mp3")
    shutil.copyfile(wasm / f"{name}.wasm", target / f"{name}.wasm")
    if "listen" in demo:
        (target / "listen.json").write_text(json.dumps(listen(name)), encoding="utf-8")
    (target / "frame.html").write_text(frame(bundle), encoding="utf-8")

    config = {"name": name, "title": plugin["title"], **ports_of(name), "clips": DEMOS["clips"],
              "settings": (bundle / "modgui.ttl").read_text().count("settingsTemplate") > 0,
              **{k: demo[k] for k in ("clip", "jacks", "rig", "synth") if k in demo}}
    if demo.get("controller"):
        spec = json.loads((bundle / "docs" / "interactive.json").read_text(encoding="utf-8"))["controller"]
        config["controller"] = {**spec, "note": "drawn by this page; it stands for yours"}

    esc = html.escape
    css = "".join((ROOT / path).read_text(encoding="utf-8") for path in ("tools/manual/manual.css", "tools/site/site.css", "tools/web-demo/demo.css"))
    strip = ", ".join(f"{c} {i * 100 // len(plugin['colors'])}% {(i + 1) * 100 // len(plugin['colors'])}%" for i, c in enumerate(plugin["colors"]))
    tips = "".join(f"<li>{markdown.markdown(tip)[3:-4]}</li>" for tip in demo["try"])
    credit = "; ".join(f"{esc(c['label'])}: {esc(c['take'])}" for c in DEMOS["clips"])
    install_button = f'<a class="btn on-dark" href="{esc(install)}" target="_blank" rel="noopener">Install on MOD</a>' if install else ""
    more = "".join(f'<a href="../{esc(o["name"])}/try.html"><img src="../{esc(o["name"])}/thumbnail.webp" alt="" width="64" height="64" loading="lazy">{esc(o["title"])}</a>'
                   for o in others if o["name"] != name)
    more = f'<nav class="demo-others" aria-labelledby="others"><h2 id="others">Try another effect</h2><div>{more}</div></nav>' if more else ""
    (target / "try.html").write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Try {esc(plugin["title"])} in your browser</title>
<meta name="description" content="{esc(plugin["title"])}, running in this page: play a guitar, your own file or your instrument through it.">
<style>
:root {{ --brand: {plugin["brand"]}; --brand-2: {plugin["brand2"]}; --accent: {plugin["accent"]}; --accent-dark: {plugin["accentDark"]}; --strip: linear-gradient(90deg, {strip}); }}
{css}
</style>
{head}</head>
<body class="try">
<header class="try-head">
  <a class="try-back" href="../../index.html#plugins"><span aria-hidden="true">←</span> All the plugins</a>
  <h1>{esc(plugin["title"])}</h1>
  <div class="try-links"><a class="btn on-dark" href="manual.html">User manual</a>{install_button}</div>
</header>
<div class="cover-strip"></div>
<main class="site">
  <p class="lead">{esc(demo["lead"])}</p>
  <div class="demo-app" id="demo"><noscript>The demo needs JavaScript.</noscript></div>
  <section class="sheet demo-notes">
    <h2>What to try</h2>
    <ul>{tips}</ul>
    <h3>What is running here</h3>
    <p>The plugin itself: its source code, compiled to WebAssembly instead of for a MOD unit, and its real interface. {esc(DEMOS["notes"])}
    Your file and your instrument stay on this computer: nothing is sent anywhere.</p>
    <p class="demo-credit">Guitar recordings: <a href="https://zenodo.org/records/3371780">GuitarSet</a> by Q. Xi, R. Bittner, J. Pauwels, X. Ye and J. P. Bello
    (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>), shortened and with the level changed. {credit}.</p>
  </section>
  {more}
</main>
<script type="application/json" id="demo-config">{interactive.json_safe(config)}</script>
<script src="../../demo/demo.js"></script>
</body>
</html>
""", encoding="utf-8")
    print(f"plugins/{name}/try.html")


if __name__ == "__main__":
    print(json.dumps({p.name[:-4]: ports_of(p.name[:-4]) for p in sorted(RESOURCES.glob("*.lv2"))}))
