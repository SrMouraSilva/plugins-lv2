#!/bin/sh
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
#
# Runs the tests of Range Octaver, of Range Octaver MIDI, of the Terrarium port and of Mod Terrarium Poly Octave on binaries
# built for the MOD Dwarf, in an arm64 Linux container (Docker; native and fast on Apple silicon). Binaries that pass on a computer can still fail there: with
# -ffast-math, GCC makes the processor take very small numbers as zero, which once turned the output of Range Octaver
# into "not a number" on this build only.
#
#   sh tools/octaver-test/test_dwarf_binaries.sh DIRECTORY
#
# DIRECTORY holds range-octaver.lv2, terrarium-poly-octave.lv2 and mod-terrarium-poly-octave.lv2 as the plugin builder made them (docker cp from
# /root/mod-workdir/moddwarf/target/usr/local/lib/lv2/). The recordings must have been fetched (fetch_audio.py) and the
# submodule must be there, with lib/q/infra (third_party/terrarium.sh fetches it). Range Octaver MIDI is tested when
# DIRECTORY holds range-octaver-midi.lv2 too (its recordings: tools/midi-test/fetch_data.py).
set -eu
bundles=$(cd "$1" && pwd)
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/plugins/resources" "$work/plugins/src" "$work/plugins/external" "$work/tools/octaver-test/data/third"
cp -R "$bundles/range-octaver.lv2" "$bundles/terrarium-poly-octave.lv2" "$bundles/mod-terrarium-poly-octave.lv2" \
    "$work/plugins/resources/"
cp -R "$root/plugins/src/octaver" "$root/plugins/src/mod-terrarium" "$work/plugins/src/"
cp -R "$root/plugins/external/terrarium-poly-octave" "$work/plugins/external/"
cp "$root"/tools/octaver-test/*.py "$work/tools/octaver-test/"
cp -R "$root/tools/octaver-test/third_party" "$work/tools/octaver-test/"
cp -R "$root/tools/octaver-test/data/audio" "$root/tools/octaver-test/data/annotation" "$work/tools/octaver-test/data/"
# (the TTLs the tests read are those of the repository)
cp "$root"/plugins/resources/range-octaver.lv2/*.ttl "$work/plugins/resources/range-octaver.lv2/"
if [ -d "$bundles/range-octaver-midi.lv2" ]; then
    cp -R "$bundles/range-octaver-midi.lv2" "$work/plugins/resources/"
    cp "$root"/plugins/resources/range-octaver-midi.lv2/*.ttl "$work/plugins/resources/range-octaver-midi.lv2/"
    midi="$work/tools/midi-test"
    mkdir -p "$midi/data/guitarset/audio" "$midi/data/guitarset/annotation"
    cp "$root"/tools/midi-test/*.py "$midi/"
    cp "$root"/tools/midi-test/data/guitarset/audio/05_*.wav "$midi/data/guitarset/audio/"      # the player the tests use
    cp "$root"/tools/midi-test/data/guitarset/annotation/05_*.jams "$midi/data/guitarset/annotation/"
fi

docker run --rm --platform linux/arm64 -v "$work":/w -w /w debian:bookworm-slim sh -c '
    set -e
    apt-get update -qq >/dev/null
    apt-get install -y -qq python3 python3-numpy python3-scipy g++ libc6-dev >/dev/null 2>&1
    T=plugins/external/terrarium-poly-octave
    g++ -std=c++20 -O2 -fPIC -shared -w -I$T -I$T/lib/q/q_lib/include -I$T/lib/q/infra/include -I$T/lib/gcem/include \
        tools/octaver-test/third_party/terrarium.cpp -o tools/octaver-test/data/third/terrarium.so
    python3 tools/octaver-test/test_range_octaver.py
    if [ -d tools/midi-test ]; then python3 tools/midi-test/test_range_octaver_midi.py; fi
    python3 tools/octaver-test/test_terrarium_port.py
    python3 tools/octaver-test/test_mod_terrarium.py'
