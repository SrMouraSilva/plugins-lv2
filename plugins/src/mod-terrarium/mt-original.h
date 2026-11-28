// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The mode "Original" of Mod Terrarium Poly Octave: terrarium-poly-octave (MIT License, Copyright (c) 2024 Steven
// Schulteis, https://github.com/schult/terrarium-poly-octave) itself, its signal processing compiled from the sources of
// the project, unchanged. C++ behind a C interface: see mt-original.cpp.
#ifndef MOD_TERRARIUM_ORIGINAL_H
#define MOD_TERRARIUM_ORIGINAL_H

#include <stdint.h>

#include "mt-dsp.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct MtOriginal MtOriginal;

// NULL if there is no memory
MtOriginal *mt_original_new(double sample_rate);
void mt_original_free(MtOriginal *self);

// As new: no memory of the sound, voices silent. Real-time safe
void mt_original_reset(MtOriginal *self);

// The level of a knob from 0 to 1 as the project computes it. At 0 it is not quite silent (about -76 dB)
float mt_original_level(float position);

// What the pedal does, with the direct sound and the bypass: out = in + on * (octaves + dry * in - in). `voices` are the
// linear gains in the order of MtVoice; `dry` and `on` are the plugin's gains as they are now, and are moved towards their
// targets here, as the voices are, over 5 ms. `in` and `out` may be the same buffer. Any block size.
void mt_original_process(MtOriginal *self, const float voices[MT_VOICES], float dry_target, float on_target, float *dry,
                         float *on, const float *in, float *out, uint32_t samples);

#ifdef __cplusplus
}
#endif

#endif
