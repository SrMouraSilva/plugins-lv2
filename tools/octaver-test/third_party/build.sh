#!/bin/sh
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
#
# Fetches the other octavers of the listening comparison and builds them for this computer, into data/third (git-ignored).
# Their code keeps its own licenses (GxOC-2: GPL-2.0-or-later; MDA SubSynth: GPL-2.0-or-later or MIT;
# terrarium-poly-octave: MIT): it is not part of this repository and what is built here is not distributed.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out="$here/../data/third"
src="$out/src"
mkdir -p "$src"
export GIT_TERMINAL_PROMPT=0

clone() { [ -d "$src/$2" ] || git clone -q --depth 1 $3 "$1" "$src/$2"; }
clone https://gitlab.com/drobilla/mda-lv2.git mda ""
clone https://github.com/brummer10/guitarix.git guitarix "--filter=blob:none --no-checkout"
mkdir -p "$src/oc2"
for file in gx_oc_2.lv2/oc_2.cc gx_oc_2.lv2/triggers_logic.h DSP/gx_pluginlv2.h; do
    path=$(git -C "$src/guitarix" ls-tree -r HEAD --name-only | grep "$(basename "$file")\$" | head -1)
    git -C "$src/guitarix" show "HEAD:$path" > "$src/oc2/$(basename "$file")"
done

CXX=${CXX:-c++}
flags="-O2 -ffast-math -fPIC -shared -w"
$CXX -std=c++14 $flags -I"$src/oc2" "$here/gxoc2.cpp" -o "$out/oc2.so"
lv2=$(pkg-config --cflags lv2 2>/dev/null || echo -I/opt/homebrew/include)
$CXX -std=c++17 $flags $lv2 -I"$src/mda/lvz" -I"$src/mda/src" "$here/subsynth.cpp" "$src/mda/src/mdaSubSynth.cpp" -o "$out/subsynth.so"
# terrarium-poly-octave: the submodule of this repository, built as its authors wrote it (C++20 and the Q library). It is
# the reference the LV2 port is compared with (test_light_terrarium.py)
sh "$here/terrarium.sh"
echo "built: $(ls "$out"/*.so)"
