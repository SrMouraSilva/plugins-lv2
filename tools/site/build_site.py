#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
#
# SPDX-License-Identifier: Apache-2.0

"""
Builds the documentation site (static HTML, for GitHub Pages) into a folder:

    python3 tools/site/build_site.py --out _site [--repo OWNER/NAME] [--ref BRANCH] [--installs installs.json] [--wasm _wasm]

    _site/index.html                    the landing page: the plugins, the downloads and a link to the guides
    _site/build-your-own.html           the guides for developers, each one as a page and as Markdown
    _site/llms.txt                      the same guides as a list of Markdown files, for an LLM
    _site/plugins/<plugin>/manual.html  the user manual of each plugin (built from its docs/manual.md)
    _site/plugins/<plugin>/pictures/    the pictures of its manual
    _site/plugins/<plugin>/*.webp       the pictures and the animation of the landing page
    _site/plugins/<plugin>/try.html     the plugin running in the page (only with --wasm: tools/web-demo/README.md)
    _site/guides/<guide>.html           the guides for developers (docs/*.md and the preview's README)

The manuals and the guides are rendered by tools/manual/build_manual_html.py, so they look like the manuals the device
serves. A link from a guide to another guide becomes a link to its page; a link to any other file of the repository
becomes a link to that file on GitHub (at --ref). Every manual and guide also links to the .md file it is made from (raw, on
GitHub at --ref), which is what to give to an LLM. Needs `pip install markdown pillow`.

The build asks the MOD store which plugins it has (tools/store/published.py): only those get a "Store page" link, on their card and in
their manual.

--installs is the JSON that tools/store/cloud_build.py writes, {plugin: the page of the MOD Cloud Builder that installs that build on a
unit}: each card with an entry gets an "Install on MOD" link. Without it (or without the plugin in it) the card has no such link.

--wasm is the folder that tools/web-demo/build_wasm.py writes: each plugin with a .wasm there gets a "Try it" page, unless
tools/web-demo/demos.json has it as hidden. Without it the
site has no demos.
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools" / "manual"))
sys.path.insert(0, str(ROOT / "tools" / "web-demo"))
sys.path.insert(0, str(ROOT / "tools" / "store"))
from PIL import Image  # noqa: E402
import build_manual_html as manual  # noqa: E402
import page as web_demo  # noqa: E402
import published as store  # noqa: E402

RESOURCES = ROOT / "plugins" / "resources"

# The order of the Readme
PLUGINS = ["gossiper", "tetr4-switch", "hept7-switch", "kill-switch", "range-octaver", "range-octaver-midi",
           "light-terrarium-poly-octave"]

# On the cover of the landing page, as on a pedalboard: the first one wide, the others under it (site.css places three). The plugins that were
# released, in use: (plugin, a picture of docs/images/ with nothing behind it, its width in pixels)
COVER = [("hept7-switch", "panel.webp", 1200), ("tetr4-switch", "panel.webp", 640), ("gossiper", "gossiper-overview.webp", 640)]

# "Listen" on the cards of the effects (listen.js). Off: a few seconds of sound did not make clear what each effect does
LISTEN = False

# The ones that are not effects: they have a section of their own on the landing page
UTILITIES = {"gossiper", "tetr4-switch", "hept7-switch"}

# The mark of a link that opens another site
ARROW = ('<svg class="arrow" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4 12 12 4M5.5 4H12v6.5" fill="none" '
         'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')

SPEAKER = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M2 6h2.6L8 3v10L4.6 10H2z"/>'
           '<path fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" d="M10.4 6a3 3 0 0 1 0 4M12.3 4a5.6 5.6 0 0 1 0 8"/></svg>')
PLAY_PAUSE = ('<svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true"><path class="play" d="M4.5 2.6v10.8L13 8z"/>'
              '<path class="pause" d="M3.5 3h3v10h-3zM9.5 3h3v10h-3z"/></svg>')

# (source, page, one line for the card)
GUIDES = [
    ("docs/custom-settings-pages.md", "custom-settings-pages",
     "A full-screen, touch-first settings page for your plugin: what MOD UI expects, fitting any screen with pages, accessibility and the cache."),
    ("tools/modgui-preview/README.md", "modgui-preview",
     "Look at, and click through, the interface of a plugin in your browser, on a phone or a tablet as MOD UI shows itself there. No device needed."),
    ("docs/making-animations.md", "making-animations",
     "Record a clean, reproducible animation of your plugin being used, as light animated WebP and keep it up to date with one command."),
    ("docs/alternative-thumbnails.md", "alternative-thumbnails",
     "Draw the simple, abstract picture of a plugin that stores show first, as light WebP with transparency."),
    ("docs/interactive-manuals.md", "interactive-manuals",
     "Put the real plugin inside its own manual: tap a part to read what it does, and follow guided tours with a finger that shows what to tap."),
    ("docs/html-manuals.md", "html-manuals",
     "Write a manual once in Markdown and build a light HTML page for the device: cover, steps, callouts, videos, dark theme."),
    ("tools/web-demo/README.md", "web-demos",
     "Compile a plugin to WebAssembly and let people play through it on a web page, with its real interface and no device."),
]

# The title of a guide card, when the first line of its file is not a good one
GUIDE_TITLES = {"modgui-preview": "Previewing a modgui in the browser"}

GUIDE_TAGLINES = {
    "custom-settings-pages": "A settings page that fits every screen.",
    "modgui-preview": "The interface of your plugin, in a browser.",
    "making-animations": "An animation of your plugin, from a script.",
    "alternative-thumbnails": "A picture that says what the plugin is.",
    "interactive-manuals": "The real plugin, inside its own manual.",
    "html-manuals": "One Markdown file, one beautiful manual.",
    "web-demos": "Your plugin, playing in a web page.",
}

GUIDE_THEME = {
    "eyebrow": "SrMouraSilva · Developer guide",
    "edition": "Developer guide",
    "version": "",
    "hero": "",
    "brand": "#1d2358",
    "brand2": "#0b0e2b",
    "accent": "#3342c4",
    "accentDark": "#a9b6ff",
    "colors": ["#ff6667", "#ffc861", "#66ffff", "#bb7cd2"],
}


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


def repo_from_git() -> str:
    match = re.search(r"github\.com[:/]([^/]+/[^/.]+)", git("config", "remote.origin.url"))
    return match.group(1) if match else "SrMouraSilva/plugins-lv2"


def link_fixer(source: Path, guides: dict, repo: str, ref: str):
    """What a link of a guide points to on the site: another guide, a manual, or a file of the repository on GitHub"""
    def fix(href: str) -> str:
        if re.match(r"(https?:|mailto:|#|data:)", href):
            return href
        target, hash_, fragment = href.partition("#")
        resolved = (source.parent / target).resolve()
        try:
            relative = resolved.relative_to(ROOT)
        except ValueError:
            return href
        if relative in guides:
            return f"{guides[relative]}.html{hash_}{fragment}"
        manual_of = re.match(r"plugins/resources/([^/]+)\.lv2/docs/manual\.md$", relative.as_posix())
        if manual_of:
            return f"../plugins/{manual_of.group(1)}/manual.html{hash_}{fragment}"
        kind = "tree" if resolved.is_dir() else "blob"
        return f"https://github.com/{repo}/{kind}/{ref}/{relative.as_posix()}{hash_}{fragment}"
    return fix


def site_head(folder: str, repo: str, title: str, description: str) -> str:
    """What the <head> of every page of the site has, and a manual on a unit has not: its icon, the picture a shared link shows and the
    font (the manuals of the units use the one of the system: they have to be small). `folder`: where the site starts, seen from the page"""
    owner, project = repo.split("/")
    picture = f"https://{owner.lower()}.github.io/{project}/social-preview.png"      # has to be a full address
    return (f'<link rel="icon" type="image/svg+xml" href="{folder}icon.svg">\n'
            f'<meta property="og:type" content="website">\n<meta property="og:title" content="{esc(title)}">\n'
            f'<meta property="og:description" content="{esc(description)}">\n<meta property="og:image" content="{picture}">\n'
            '<meta property="og:image:width" content="1280">\n<meta property="og:image:height" content="640">\n'
            '<meta name="twitter:card" content="summary_large_image">\n'
            f'<link rel="preload" href="{folder}fonts/figtree.woff2" as="font" type="font/woff2" crossorigin>\n'
            f'<style>@font-face {{ font-family: Figtree; src: url({folder}fonts/figtree.woff2) format("woff2"); font-weight: 300 900; font-display: swap; }} '
            ':root { --font: Figtree, "Avenir Next", "Segoe UI", system-ui, sans-serif; }</style>\n')


def raw(path: str, repo: str, ref: str) -> str:
    """The address of a file of the repository as plain text"""
    return f"https://raw.githubusercontent.com/{repo}/{ref}/{path}"


def file_name(path: str) -> str:
    """The name of a file as a link shows it: a README with its folder"""
    parts = path.split("/")
    return "/".join(parts[-2:]) if parts[-1] == "README.md" else parts[-1]


def point_to_markdown(page: str, address: str, note: str, top: bool, head: str) -> str:
    """Adds to a page what the site has in its `head`, and the link to the Markdown it is made from: in its head, for programs, and at its top or its end"""
    page = page.replace("</head>", f'<link rel="alternate" type="text/markdown" href="{esc(address)}">\n{head}</head>', 1)
    note = f'<p class="as-markdown">{note.format(link=f"""<a href="{esc(address)}">{esc(file_name(address))}</a>""")}</p>'
    style = "<style>.as-markdown { margin: 0; color: var(--muted); font-size: 15px; }</style>"
    mark = '<main class="pages">' if top else '<footer class="footer">'
    if mark not in page:
        raise SystemExit(f"no {mark} in the page to put the link to {address}")
    return page.replace(mark, f"{mark}{style}{note}" if top else f"{style}{note}{mark}", 1)


class Pictures:
    """The pictures of a manual of the site, as files of pictures/ beside its page, so that the browser loads each one when it is near"""

    def __init__(self, folder: Path):
        self.folder = folder / "pictures"
        self.sizes = {}

    def __call__(self, path: Path, name: str | None = None) -> str:
        content, mime = manual.picture_file(path)
        # The content is in the name: a changed picture is a new address, and two pictures with one name do not meet
        suffix = ".webp" if mime == "image/webp" else path.suffix.lower()
        file = f"{Path(name or path.name).stem}-{hashlib.sha1(content).hexdigest()[:8]}{suffix}"
        address = f"./pictures/{file}"
        if address not in self.sizes:
            self.folder.mkdir(exist_ok=True)
            (self.folder / file).write_bytes(content)
            self.sizes[address] = None if suffix == ".svg" else Image.open(self.folder / file).size
        return address

    def reserve(self, page: str) -> str:
        """Writes the size of each picture in its <img>, so that the text does not move when it arrives"""
        def one(match: re.Match) -> str:
            size = self.sizes.get(match.group(1))
            return f'{match.group(0)} width="{size[0]}" height="{size[1]}"' if size else match.group(0)
        return re.sub(r'<img(?: class="[^"]*")? src="(\./pictures/[^"]+)"(?! width)', one, page)


def site_bar(back: str, label: str, actions: list = ()) -> str:
    """The bar at the top of the manuals and the guides of the site: the way back, and what to do with the plugin. actions: [(address, text)]"""
    buttons = "".join(f'<a class="act{" main" if i == 0 else ""}" href="{esc(address)}"' + (f' target="_blank" rel="noopener">{text}{ARROW}</a>' if "://" in address else f">{text}</a>")
                      for i, (address, text) in enumerate(actions))
    return f'<nav class="site-bar" aria-label="Site"><a href="{back}"><span aria-hidden="true">←</span>{label}</a>{buttons}</nav>'


def put(page: str, mark: str, text: str, before: bool = False) -> str:
    """Puts text after (or before) a mark that the page has to have"""
    if mark not in page:
        raise SystemExit(f"no {mark} in the page")
    return page.replace(mark, text + mark if before else mark + text, 1)


def store_link(page: str, address: str, there: bool) -> str:
    """The manual with the link to the store only if the plugin is there (the manual of the units cannot know: it is made before)"""
    link = f'<a href="{address}" target="_blank" rel="noopener">Store page</a>'
    page = page.replace(link, "")
    if there:
        return page.replace('<div class="rail-links">', f'<div class="rail-links">{link}', 1)
    page = re.sub(r"<tr>(?:(?!</tr>).)*?" + re.escape(address) + r".*?</tr>\s*", "", page, flags=re.S)
    if address in page:
        raise SystemExit(f"the manual links to {address}, which is not in the store, out of its table of specifications")
    return page


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def plugin_data(name: str) -> dict:
    bundle = RESOURCES / f"{name}.lv2"
    config = json.loads((bundle / "docs" / "manual.json").read_text())
    return {"name": name, "bundle": bundle, **config}


def build(out: Path, repo: str, ref: str, installs: dict | None = None, wasm: Path | None = None) -> None:
    if out.exists():
        shutil.rmtree(out)
    (out / "plugins").mkdir(parents=True)
    (out / "guides").mkdir()
    (out / ".nojekyll").write_text("")
    shutil.copytree(HERE / "fonts", out / "fonts")
    shutil.copy(HERE / "icon.svg", out)
    shutil.copy(ROOT / "docs/social-preview/social-preview.png", out)

    # --- the manuals and the pictures of the landing page
    plugins = []
    in_store = store.published(PLUGINS)
    print(f"in the MOD store: {', '.join(in_store) or 'none'}")
    installs = installs or {}
    bar_css = f'<style>{(HERE / "bar.css").read_text()}</style>\n'
    tries = [plugin_data(name) for name in PLUGINS
             if wasm is not None and not web_demo.DEMOS[name].get("hidden", False) and (wasm / f"{name}.wasm").is_file()]
    for name in PLUGINS:
        data = plugin_data(name)
        data["links"] = [link for link in data.get("links", []) if not link["url"].startswith(store.STORE)]
        if name in in_store:
            data["links"].append({"label": "Store page", "url": in_store[name]})
        target = out / "plugins" / name
        target.mkdir()
        pictures = Pictures(target)
        manual.build(name, target / "manual.html", pictures)
        head = site_head("../../", repo, f'{data["title"]}: user manual', data["tagline"])
        page = store_link(pictures.reserve((target / "manual.html").read_text(encoding="utf-8")), store.store_page(name), name in in_store)
        data["try"] = any(p["name"] == name for p in tries)
        actions = ([("try.html", "Try it")] if data["try"] else []) + ([(installs[name], "Install on MOD")] if name in installs else [])
        page = put(page, "<body>", site_bar(f"../../index.html#{name}", "All the plugins", actions))
        (target / "manual.html").write_text(point_to_markdown(
            page, raw(f"plugins/resources/{name}.lv2/docs/manual.md", repo, ref), "This manual as plain text: {link}", top=False, head=head + bar_css), encoding="utf-8")
        docs = data["bundle"] / "docs"
        shutil.copy(docs / "alternative-thumbnail.webp", target / "thumbnail.webp")
        shutil.copy(docs / "images" / f"{name}-demo.webp", target / "demo.webp")
        with Image.open(target / "demo.webp") as animation:     # its first frame, for when it does not play
            data["size"] = animation.size
            animation.convert("RGB").save(target / "still.webp", "WEBP", quality=88, method=6)
        if data["try"]:
            web_demo.build(out, data, wasm, site_head("../../", repo, f'Try {data["title"]} in your browser', data["tagline"]),
                           installs.get(name, ""), tries)
        elif wasm is not None and not web_demo.DEMOS[name].get("hidden", False):
            print(f"warning: no {name}.wasm in {wasm}: the site has no demo of it", file=sys.stderr)
        plugins.append(data)

    # --- the guides
    guides = {Path(source): page for source, page, _ in GUIDES}
    for number, (source, page, text) in enumerate(GUIDES):
        path = ROOT / source
        config = {**GUIDE_THEME, "tagline": GUIDE_TAGLINES[page], **({"title": GUIDE_TITLES[page]} if page in GUIDE_TITLES else {}),
                  "links": [{"label": "All the guides", "url": "../build-your-own.html"},
                            {"label": "Source on GitHub", "url": f"https://github.com/{repo}/blob/{ref}/{source}"}]}
        document = manual.render(path.read_text(encoding="utf-8"), path.parent, config, page,
                                 fix_links=link_fixer(path, guides, repo, ref))
        document = point_to_markdown(document, raw(source, repo, ref), "Working with an LLM? Give it the Markdown of this guide: {link}", top=True,
                                     head=site_head("../", repo, guide_title(source, page), text))
        document = document.replace("<li>[ ] ", '<li class="todo">')
        document = document.replace(" — User Manual</title>", " — Guide</title>", 1)
        document = put(document, "<body>", site_bar("../build-your-own.html", "All the guides")).replace("<body>", '<body class="guide-page">', 1)
        way_on = "".join(f'<a href="{GUIDES[n][1]}.html"><small>{word} guide</small>{esc(guide_title(*GUIDES[n][:2]))}</a>'
                         for n, word in ((number - 1, "Previous"), (number + 1, "Next")) if 0 <= n < len(GUIDES))
        document = put(document, '<footer class="footer">', f'<nav class="way-on" aria-label="Other guides">{way_on}</nav>', before=True)
        document = put(document, "</head>", bar_css, before=True)
        (out / "guides" / f"{page}.html").write_text(document, encoding="utf-8")
        print(f"guides/{page}.html: {len(document) // 1024} KB")

    (out / "index.html").write_text(index(plugins, repo, ref, installs, cover_pictures(out)), encoding="utf-8")
    (out / "build-your-own.html").write_text(build_your_own(repo, ref), encoding="utf-8")
    (out / "llms.txt").write_text(llms(repo, ref), encoding="utf-8")
    print("index.html, build-your-own.html, llms.txt")


def shell(title: str, description: str, body: str, repo: str, ref: str, head: str = "") -> str:
    """A page of the site itself (the manuals and the guides have their own look)"""
    sha, date = git("rev-parse", "--short=7", "HEAD"), git("log", "-1", "--format=%cd", "--date=short")
    css = (ROOT / "tools/manual/manual.css").read_text() + (HERE / "site.css").read_text()
    colors = ["#ff6667", "#ffc861", "#2ee6d6", "#5b97ff", "#bb7cd2"]     # the colours the plugins share
    strip = ", ".join(f"{c} {i * 100 // len(colors)}% {(i + 1) * 100 // len(colors)}%" for i, c in enumerate(colors))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
{head}<style>
:root {{ --brand: #1d2358; --brand-2: #0b0e2b; --accent: #3342c4; --accent-dark: #a9b6ff; --strip: linear-gradient(90deg, {strip}); }}
{css}
</style>
{site_head("", repo, title, description)}</head>
<body>
{body}<footer class="site-footer">
 <p><a href="https://github.com/{repo}">{esc(repo)}</a> · Apache-2.0 · built from {esc(ref)} @ {esc(sha)} {esc(date)}</p>
</footer>
</body>
</html>
"""


def guide_title(source: str, page: str) -> str:
    return GUIDE_TITLES.get(page) or next(line for line in (ROOT / source).read_text().splitlines() if line.startswith("# "))[2:]


def build_your_own(repo: str, ref: str) -> str:
    """The page of the guides for developers"""
    cards = "".join(
        f'<article class="guide"><h3><a href="guides/{page}.html">{esc(guide_title(source, page))}</a></h3><p>{esc(text)}</p>'
        f'<p class="guide-md"><a href="{esc(raw(source, repo, ref))}">{esc(file_name(source))}</a></p></article>'
        for source, page, text in GUIDES)
    body = f"""<header class="cover">
  <div class="cover-inner">
    <div class="cover-text">
      <p class="cover-eyebrow"><a href="index.html">SrMouraSilva · Plugins for MOD devices</a></p>
      <h1>Build your own</h1>
      <p class="cover-tagline">What we learned making these plugins, written so that you can do the same.</p>
    </div>
  </div>
  <div class="cover-strip"></div>
</header>
<main class="site">
  <section class="block" id="llm">
    <h2>Working with an LLM</h2>
    <p class="lead">The guides are Markdown files, and these pages are made from them. Give your assistant the files, not the pages:
    <a href="llms.txt">llms.txt</a> lists them all, and <a href="{esc(raw("CLAUDE.md", repo, ref))}">CLAUDE.md</a> has the rules we follow in this
    project, from the C code to the release.</p>
  </section>
  <section class="block" id="guides">
    <h2>The guides</h2>
    <p class="lead">Read one as a page, or take its Markdown file.</p>
    <div class="guides">{cards}</div>
  </section>
</main>
"""
    return shell("Build your own plugin for MOD devices", "Guides for developers of LV2 plugins for MOD devices, as pages and as Markdown.", body, repo, ref,
                 '<link rel="alternate" type="text/markdown" href="llms.txt">\n')


def llms(repo: str, ref: str) -> str:
    """llms.txt (https://llmstxt.org): what an LLM should read to make a plugin, as links to Markdown"""
    guides = "\n".join(f"- [{guide_title(source, page)}]({raw(source, repo, ref)}): {text}" for source, page, text in GUIDES)
    manuals = "\n".join(f"- [{plugin_data(name)['title']}]({raw(f'plugins/resources/{name}.lv2/docs/manual.md', repo, ref)}): {plugin_data(name)['tagline']}"
                        for name in PLUGINS)
    return f"""# SrMouraSilva plugins

> LV2 plugins for MOD devices (MOD Dwarf, MOD Duo X and MOD Duo), and guides to make your own. Source: https://github.com/{repo}

## Build a plugin

- [CLAUDE.md]({raw("CLAUDE.md", repo, ref)}): the rules of the project: C code, TTL, modgui, tests, manuals and releases
{guides}

## User manuals

{manuals}
"""


def cover_pictures(out: Path) -> list:
    """Writes the pictures of the cover; [(plugin, width, height)]"""
    sizes = []
    for name, file, width in COVER:
        with Image.open(RESOURCES / f"{name}.lv2" / "docs" / "images" / file) as picture:
            picture = picture.convert("RGBA")
            picture = picture.crop(picture.getbbox())
            picture = picture.resize((width, round(picture.height * width / picture.width)), Image.LANCZOS)
            picture.save(out / f"cover-{name}.webp", "WEBP", quality=88, method=6)
            sizes.append((name, *picture.size))
    return sizes


def index(plugins: list, repo: str, ref: str, installs: dict, cover: list) -> str:
    def card(p: dict) -> str:
        name = p["name"]
        accent = p["colors"][0]
        # One button that stands out, installing next to it, and the rest as plain links
        actions = f'<a class="btn primary" href="plugins/{name}/try.html">Try it</a>' if p["try"] else ""
        if name in installs:
            actions += (f'<a class="btn {"outline" if p["try"] else "primary"}" href="{esc(installs[name])}" target="_blank" rel="noopener">'
                        f'Install on MOD{ARROW}</a>')
        # (the source code is the same address for all of them, and the page has it at the top)
        links = f'<a href="plugins/{name}/manual.html">User manual</a>' + "".join(f'<a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l["label"])}</a>' for l in p.get("links", [])
                        if l["label"] != "Source code")
        actions = f'<p class="actions">{actions}</p>' if actions else ""
        listen = (f'<div class="plugin-listen" data-plugin="{name}" data-name="{esc(p["title"])}" hidden><button type="button" class="listen">{SPEAKER}<span>Listen</span></button>'
                  '<button type="button" class="effect" hidden>Effect on</button></div>') if LISTEN and p["try"] and "listen" in web_demo.DEMOS[name] else ""
        # The colours of its manual, for its button and its links
        colours = f'--accent: {p["accent"]}; --accent-dark: {p["accentDark"]}'
        return (f'<article class="plugin" id="{name}" style="{colours}">'
                f'<div class="plugin-media" data-name="{esc(p["title"])}" data-animation="plugins/{name}/demo.webp">'
                f'<img src="plugins/{name}/still.webp" alt="{esc(p["title"])} on a pedalboard" width="{p["size"][0]}" height="{p["size"][1]}" loading="lazy">'
                f'<button type="button" class="move" hidden>{PLAY_PAUSE}</button>{listen}</div>'
                f'<h3>{esc(p["title"])}</h3>'
                f'<p>{esc(p.get("card") or p.get("subtitle", ""))}</p>'
                f'{actions}<p class="more">{links}</p></article>')

    title = {p["name"]: p["title"] for p in plugins}
    board = "".join(f'<a href="#{name}"><img src="cover-{name}.webp" alt="{esc(title[name])}" width="{width}" height="{height}"></a>' for name, width, height in cover)
    install_help = ('<br><b>Install on MOD</b> needs no download: plug the unit into the computer with the USB cable, then press it.' if installs else "")
    demos = any(p["try"] for p in plugins)
    lead = "Play a guitar through them here, in your browser." if demos else "Each one has a user manual, written for someone who has never used it."
    cards = lambda utilities: "".join(card(p) for p in plugins if (p["name"] in UTILITIES) == utilities)

    body = f"""<header class="cover">
  <div class="cover-inner">
    <div class="cover-text">
      <h1>Plugins for MOD devices</h1>
      <p class="cover-tagline">Switches and effects for your pedalboard.</p>
      <p class="cover-sub">LV2 plugins for MOD Dwarf, MOD Duo X and MOD Duo, and everything we learned making their touch-friendly interfaces.</p>
      <p class="actions hero-actions"><a class="btn primary on-dark" href="#download">Download</a>{'<a class="btn on-dark" href="#effects">Try the effects</a>' if demos else ""}<a class="btn on-dark" href="https://github.com/{repo}" target="_blank" rel="noopener">Source code</a></p>
    </div>
    <div class="board">{board}</div>
  </div>
  <div class="cover-strip"></div>
</header>
<main class="site">
  <span id="plugins"></span>
  <section class="block" id="utilities">
    <h2>Utilities</h2>
    <p class="lead">They make no sound of their own: they switch your other plugins, or show what your controller did.{install_help}</p>
    <div class="plugins">{cards(True)}</div>
  </section>
  <section class="block" id="effects">
    <h2>Effects</h2>
    <p class="lead">{lead}</p>
    <div class="plugins pairs">{cards(False)}</div>
  </section>
  <section class="block" id="download">
    <h2>Download</h2>
    <p class="lead">Every plugin, ready for <b>MOD Dwarf</b>, <b>MOD Duo X</b> and <b>MOD Duo</b>, and for <b>MOD Desktop</b> on macOS, Windows and Linux.</p>
    <p class="actions"><a class="btn primary" href="https://github.com/{repo}/releases/latest">Get the latest release</a></p>
  </section>
  <section class="block" id="guides">
    <h2>Build your own</h2>
    <p class="lead">What we learned making these is written down in {len(GUIDES)} guides for plugin developers, and for the LLM that helps them.</p>
    <p class="actions"><a class="btn primary" href="build-your-own.html">Read the guides</a></p>
  </section>
</main>
<script>
{(HERE / "cards.js").read_text()}{(HERE / "listen.js").read_text() if LISTEN and demos else ""}</script>
"""
    return shell("SrMouraSilva plugins for MOD devices",
                 "LV2 plugins for MOD Dwarf, MOD Duo X and MOD Duo: try them in your browser, read their manuals and download them.", body, repo, ref)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "_site")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY") or repo_from_git())
    parser.add_argument("--ref", default=os.environ.get("GITHUB_REF_NAME") or git("branch", "--show-current") or "main")
    parser.add_argument("--installs", type=Path, help="JSON {plugin: install page} from tools/store/cloud_build.py: adds the Install links")
    parser.add_argument("--wasm", type=Path, help="the folder of tools/web-demo/build_wasm.py: adds the Try it pages")
    args = parser.parse_args()
    if args.wasm and not args.wasm.is_dir():
        parser.error(f"--wasm: {args.wasm} is not there")
    build(args.out.resolve(), args.repo, args.ref, json.loads(args.installs.read_text()) if args.installs else None,
          args.wasm.resolve() if args.wasm else None)
