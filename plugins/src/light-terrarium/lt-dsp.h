// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The signal processing of the modes "Optimized", "Fast" and "Fastest" of Light Terrarium Poly Octave: the polyphonic
// octaves of terrarium-poly-octave (MIT License, Copyright (c) 2024 Steven Schulteis,
// https://github.com/schult/terrarium-poly-octave), rewritten in C to cost less on the processors of the MOD units and,
// in two of the modes, to answer sooner. How and why: lt-dsp.md. No LV2 here. (The mode "Original": lt-original.h.)
#ifndef LIGHT_TERRARIUM_DSP_H
#define LIGHT_TERRARIUM_DSP_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LT_MAX_BANDS 80

// The tunings (the port `mode` of the plugin is one more than these: its 0 is the original)
typedef enum {
    LT_OPTIMIZED = 0,
    LT_FAST = 1,
    LT_FASTEST = 2,
    LT_MODES = 3
} LtMode;

// The order of the levels given to lt_process
typedef enum { LT_DOWN2 = 0, LT_DOWN1 = 1, LT_UP1 = 2, LT_VOICES = 3 } LtVoice;

typedef struct {
    int32_t bands;           // of the filter bank, 4 to LT_MAX_BANDS, a multiple of four
    float bandwidth_scale;   // times the width a band of the project would have with this many of them
    int32_t minimum_phase;   // 0: the rate conversion of the project; 1: the same responses, answering at once
} LtTuning;

typedef struct LtEngine LtEngine;

// The tuning of a mode (LT_OPTIMIZED if the number is none of them)
LtTuning lt_tuning(int mode);

// NULL if there is no memory. Filters and bands are made for this sample rate
LtEngine *lt_new(double sample_rate, const LtTuning *tuning);
void lt_free(LtEngine *self);

// As new: no memory of the sound, voices silent. Real-time safe
void lt_reset(LtEngine *self);

// The level of a voice (and of the direct sound) for a knob from 0 to 1, with the curve of the project
float lt_level(float position);

// Writes the octaves alone into `wet` (not the same buffer as `in`). `levels` are linear gains in the order of LtVoice,
// approached by `ramp` of the difference on every sample. Any block size. A voice at zero is not computed.
void lt_process(LtEngine *self, const float levels[LT_VOICES], float ramp, const float *in, float *wet, uint32_t samples);

#ifdef __cplusplus
}
#endif

#endif
