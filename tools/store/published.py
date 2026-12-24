#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Which plugins are in the MOD store (standard library only).

    python3 tools/store/published.py      # one line per plugin

tools/site/build_site.py asks this each time it builds the site, so that a page never links to a store page that is not there, and a
plugin gets its link once the store has it.
"""

from __future__ import annotations

import base64
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RESOURCES = Path(__file__).resolve().parents[2] / "plugins" / "resources"
STORE = "https://pedalboards.mod.audio/plugins/"


def store_page(name: str) -> str:
    """The address the plugin has (or will have) in the store: its URI in base64"""
    manifest = (RESOURCES / f"{name}.lv2" / "manifest.ttl").read_text(encoding="utf-8")
    uri = re.search(rf"^<([^>]+/{re.escape(name)})>", manifest, re.M)
    if not uri:
        raise SystemExit(f"no URI of {name} in its manifest.ttl")
    return STORE + base64.b64encode(uri.group(1).encode()).decode()


def is_there(url: str, tries: int = 3) -> bool | None:
    """Whether the page exists; None when the store did not say (no network, an error of the server)"""
    for left in reversed(range(tries)):
        try:
            with urllib.request.urlopen(url, timeout=10) as answer:
                return answer.status == 200
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return False
        except OSError:
            pass
        if left:
            time.sleep(2)
    return None


def published(names: list[str]) -> dict[str, str]:
    """{plugin: its store page}, only for the plugins that are in the store. One that could not be checked is left out, with a warning"""
    pages = {name: store_page(name) for name in names}
    with ThreadPoolExecutor(8) as pool:
        found = dict(zip(pages, pool.map(is_there, pages.values())))
    unknown = [name for name, there in found.items() if there is None]
    if unknown:
        print(f"warning: the MOD store did not answer about {', '.join(unknown)}: no store link for them", file=sys.stderr)
    return {name: pages[name] for name, there in found.items() if there}


if __name__ == "__main__":
    plugins = sorted(bundle.name[:-len(".lv2")] for bundle in RESOURCES.glob("*.lv2"))
    there = published(plugins)
    for plugin in plugins:
        print(f"{plugin:32}{there.get(plugin, '-')}")
