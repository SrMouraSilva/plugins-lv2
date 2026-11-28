// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Part of the LV2 port of terrarium-poly-octave, included before everything else: C++20's std::lerp, which
// util/Mapping.h uses, for the compilers of the MOD units (GCC 7).
#pragma once
#include <cmath>

namespace std {
inline float lerp(float a, float b, float t)
{
    return a + t * (b - a);
}
}
