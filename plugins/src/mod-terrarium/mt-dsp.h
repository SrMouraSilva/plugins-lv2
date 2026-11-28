// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The signal processing of the modes "Optimized", "Fast" and "Fastest" of Mod Terrarium Poly Octave: the polyphonic
// octaves of terrarium-poly-octave (MIT License, Copyright (c) 2024 Steven Schulteis,
// https://github.com/schult/terrarium-poly-octave), rewritten in C to cost less on the processors of the MOD units and,
// in two of the modes, to answer sooner. How and why: mt-dsp.md. No LV2 here. (The mode "Original": mt-original.h.)
#ifndef MOD_TERRARIUM_DSP_H
#define MOD_TERRARIUM_DSP_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define MT_MAX_BANDS 80

// The tunings (the port `mode` of the plugin is one more than these: its 0 is the original)
typedef enum {
    MT_OPTIMIZED = 0,
    MT_FAST = 1,
    MT_FASTEST = 2,
    MT_MODES = 3
} MtMode;

// The order of the levels given to mt_process
typedef enum { MT_DOWN2 = 0, MT_DOWN1 = 1, MT_UP1 = 2, MT_VOICES = 3 } MtVoice;

typedef struct {
    int32_t bands;           // of the filter bank, 4 to MT_MAX_BANDS, a multiple of four
    float bandwidth_scale;   // times the width a band of the project would have with this many of them
    int32_t minimum_phase;   // 0: the rate conversion of the project; 1: the same responses, answering at once
} MtTuning;

typedef struct MtEngine MtEngine;

// The tuning of a mode (MT_OPTIMIZED if the number is none of them)
MtTuning mt_tuning(int mode);

// NULL if there is no memory. Filters and bands are made for this sample rate
MtEngine *mt_new(double sample_rate, const MtTuning *tuning);
void mt_free(MtEngine *self);

// As new: no memory of the sound, voices silent. Real-time safe
void mt_reset(MtEngine *self);

// The level of a voice (and of the direct sound) for a knob from 0 to 1, with the curve of the project
float mt_level(float position);

// Writes the octaves alone into `wet` (not the same buffer as `in`). `levels` are linear gains in the order of MtVoice,
// approached by `ramp` of the difference on every sample. Any block size. A voice at zero is not computed.
void mt_process(MtEngine *self, const float levels[MT_VOICES], float ramp, const float *in, float *wet, uint32_t samples);

#ifdef __cplusplus
}
#endif

#endif
