// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The audio callback of terrarium-poly-octave (MIT, Steven Schulteis, the submodule of this repository), run on a
// buffer: the pedal is firmware for another processor. Built by terrarium.sh with the project's own headers and
// libraries: the reference the LV2 port is compared with.
#include <cstddef>
#include <span>
#include <vector>
#include <q/support/literals.hpp>
#include <q/fx/biquad.hpp>
#include <util/Multirate.h>
#include <util/OctaveGenerator.h>
namespace q = cycfi::q;
using namespace q::literals;

extern "C" void process(double rate, const float *in, float *out, int n, float up1, float down1, float down2)
{
    Decimator decimate;
    Interpolator interpolate;
    OctaveGenerator octave(rate / resample_factor);
    q::highshelf eq1(-11, 140_Hz, rate);
    q::lowshelf eq2(5, 160_Hz, rate);
    for (int i = 0; i + static_cast<int>(resample_factor) <= n; i += resample_factor) {
        std::span<const float, resample_factor> chunk(&in[i], resample_factor);
        octave.update(decimate(chunk));
        auto block = interpolate(up1 * octave.up1() + down1 * octave.down1() + down2 * octave.down2());
        for (std::size_t j = 0; j < block.size(); ++j)
            out[i + j] = eq2(eq1(block[j]));
    }
}
