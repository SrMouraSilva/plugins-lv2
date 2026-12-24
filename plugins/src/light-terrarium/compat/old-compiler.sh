#!/bin/sh
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
#
# The compiler of the MOD Duo (GCC 4.9) has no variable templates and no relaxed constexpr (both C++14, GCC 5), which
# three headers of terrarium-poly-octave use. This writes copies of those three into OUT/util with the same arithmetic
# spelled in a way it accepts; the build for that compiler looks there before the submodule, which is never changed.
# Each change must apply: when the project is updated and one no longer does, this fails instead of building something
# else. The copies are of MIT licensed files, Copyright (c) 2024 Steven Schulteis.
#
#   old-compiler.sh UPSTREAM OUT
set -eu
upstream=$1
out=$2
mkdir -p "$out/util"

# change FILE TEXT REPLACEMENT: replaces a text that must be there (both are taken literally)
change() {
    FROM=$2 TO=$3 awk '
        BEGIN { from = ENVIRON["FROM"]; to = ENVIRON["TO"] }
        { while ((at = index($0, from)) > 0) { done = done substr($0, 1, at - 1) to; $0 = substr($0, at + length(from)); found++ }
          print done $0; done = "" }
        END { if (!found) exit 1 }
    ' "$out/util/$1" > "$out/util/$1.new" || { echo "old-compiler.sh: \"$2\" is not in util/$1 any more" >&2; exit 1; }
    mv "$out/util/$1.new" "$out/util/$1"
}

for file in BandShifter.h OctaveGenerator.h Mapping.h; do
    cp "$upstream/util/$file" "$out/util/$file"
done

# no variable templates: the number that std::numbers::pi_v<double> is
change BandShifter.h 'std::numbers::pi_v<double>' '3.14159265358979323846'
change BandShifter.h '#include <numbers>' ''

# no relaxed constexpr: this function of several statements is only called at run time
change OctaveGenerator.h 'static constexpr float bandwidth(' 'static float bandwidth('

# a constexpr constructor cannot read the members it has just set: the same values, computed again
change Mapping.h '_log_min(gcem::log(min + _offset)),' '_log_min(gcem::log(min + calculateOffset(min, center, max))),'
change Mapping.h '_log_range(gcem::log(max + _offset) - _log_min)' '_log_range(gcem::log(max + calculateOffset(min, center, max)) - gcem::log(min + calculateOffset(min, center, max)))'
change Mapping.h '_log_range(gcem::log(max) - _log_min)' '_log_range(gcem::log(max) - gcem::log(min))'
