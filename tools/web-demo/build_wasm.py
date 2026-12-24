#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
#
# SPDX-License-Identifier: Apache-2.0

"""
Compiles the plugins to WebAssembly, for the demos of the documentation site (tools/web-demo/README.md):

    python3 tools/web-demo/build_wasm.py --out _wasm            # every plugin of the site
    python3 tools/web-demo/build_wasm.py --out _wasm kill-switch
    python3 tools/site/build_site.py --out _site --wasm _wasm   # the site, with a "Try it" page for each .wasm

Each one is built with its own recipe of plugins/Makefile (`build-<plugin>`: the same sources and flags as on a unit) with
the compiler of Emscripten, and linked with host.c. Uses the `emcc` of the PATH, else Emscripten's Docker image. Needs the LV2
headers (Debian: lv2-dev; macOS: brew install lv2) and `make -C plugins submodules` once.
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
IMAGE = "emscripten/emsdk:4.0.10" + ("-arm64" if platform.machine() in ("arm64", "aarch64") else "")
RESOURCES = ROOT / "plugins" / "resources"

# (LINK_FLAGS and SHARED of the Makefile are the ones of a shared library: the link is another one here)
LINK = ("-O3 -msimd128 --no-entry -sSTANDALONE_WASM -sINITIAL_MEMORY=33554432 -sALLOW_MEMORY_GROWTH=0 -sSTACK_SIZE=1048576 "
        "-sFILESYSTEM=0")

# Runs in the container or here, at the root of the repository. $1: the folder of the LV2 headers; the rest, the plugins.
# (The headers are copied apart: the include folder of the system also has the C library of the computer)
SCRIPT = f"""
set -e
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -RL "$1" "$work/lv2"; shift
flags="-msimd128 -I$work"
emcc -c -O3 -Wall -Wextra -Wno-unused-parameter $flags tools/web-demo/host.c -o "$work/host.o"
make -C plugins -j4 "${{@/#/build-}}" CC=emcc CXX=em++ CFLAGS="$flags" CXXFLAGS="$flags" BINARY_EXT=.wasm LINK_FLAGS= SHARED="$work/host.o {LINK}"
"""


def lv2_headers() -> Path:
    """The folder `lv2` of the LV2 headers"""
    places = [os.environ.get("LV2_INCLUDE", ""), "/usr/include", "/opt/homebrew/include", "/usr/local/include"]
    for place in filter(None, places):
        if (Path(place) / "lv2" / "lv2plug.in").is_dir():
            return Path(place) / "lv2"
    sys.exit("The LV2 headers are not here (lv2-dev, or brew install lv2). LV2_INCLUDE=<folder> says where they are")


def main() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "site"))
    from build_site import PLUGINS

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plugins", nargs="*", metavar="plugin", help="the plugins to build (all of them by default)")
    parser.add_argument("--out", type=Path, default=ROOT / "_wasm")
    args = parser.parse_args()
    plugins = args.plugins or PLUGINS
    unknown = set(plugins) - set(PLUGINS)
    if unknown:
        parser.error(f"unknown plugin: {', '.join(sorted(unknown))}")

    built = [RESOURCES / f"{name}.lv2" / f"{name}.wasm" for name in plugins]
    try:
        with tempfile.TemporaryDirectory() as folder:
            # A copy: Docker Desktop only shares some folders of the computer, and the temporary one is among them
            headers = shutil.copytree(lv2_headers(), Path(folder).resolve() / "lv2")
            if shutil.which("emcc"):
                command = ["bash", "-c", SCRIPT, "build", str(headers), *plugins]
            else:
                # As the user, so that what it writes in the repository is theirs
                command = ["docker", "run", "--rm", "-u", f"{os.getuid()}:{os.getgid()}", "-v", f"{ROOT}:/src", "-w", "/src",
                           "-v", f"{headers}:/lv2-headers:ro", IMAGE, "bash", "-c", SCRIPT, "build", "/lv2-headers", *plugins]
            subprocess.run(command, cwd=ROOT, check=True)
        args.out.mkdir(parents=True, exist_ok=True)
        for file in built:
            shutil.move(file, args.out / file.name)
            print(f"{args.out / file.name}: {(args.out / file.name).stat().st_size // 1024} KB")
    finally:
        for file in built:      # the Makefile writes inside the bundles: nothing of this stays there
            file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
