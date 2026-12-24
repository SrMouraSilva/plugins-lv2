#!/bin/sh
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
#
# Builds the reference of terrarium-poly-octave into data/third/terrarium.so: its code from the submodule, unchanged,
# with its own libraries. Needs a C++20 compiler.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
out="$here/../data/third"
t="$root/plugins/external/terrarium-poly-octave"
mkdir -p "$out"
make -s -C "$root/plugins" submodules
GIT_TERMINAL_PROMPT=0 git -C "$t/lib/q" submodule update -q --init --depth 1 infra
# without -ffast-math: with it, this host compiler makes its filters blow up
${CXX:-c++} -std=c++20 -O2 -fPIC -shared -w -I"$t" -I"$t/lib/q/q_lib/include" -I"$t/lib/q/infra/include" -I"$t/lib/gcem/include" \
    "$here/terrarium.cpp" -o "$out/terrarium.so"
