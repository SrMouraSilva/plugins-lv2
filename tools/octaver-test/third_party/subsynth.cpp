// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Calls MDA SubSynth (mda-lv2, GPL-2.0-or-later or MIT, fetched by build.sh). For the listening comparison only.
#include <vector>
#include "mdaSubSynth.h"

extern "C" void process(double rate, const float *in, float *out, int n, float type, float level, float tune,
                        float dry, float thresh, float release)
{
    mdaSubSynth plugin(nullptr);
    plugin.setSampleRate(rate);
    const float values[] = {type, level, tune, dry, thresh, release};
    for (int i = 0; i < 6; i++)
        plugin.setParameter(i, values[i]);
    std::vector<float> other(n);
    const float *inputs[] = {in, in};
    float *outputs[] = {out, other.data()};
    plugin.processReplacing(inputs, outputs, n);
}
