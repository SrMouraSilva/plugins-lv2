// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Range Octaver: the signal processing, without LV2.
//
// A polyphonic octaver that only octaves the notes of a chosen range. The input is split by a bank of narrow complex
// band-pass filters; each band is (almost) one partial, and its octave is made by scaling the phase of the band (half
// for one octave down, double for one up): the technique of E. Thuillier, "Real-time polyphonic octave doubling for
// the guitar" (Aalto University, 2016), also used by https://github.com/schult/terrarium-poly-octave (MIT, no code
// taken). What is added here: every band measures the frequency of what it is passing, and only the bands that carry a
// partial of the range are heard; the lowest note that plays can be followed; and the signs of neighbouring bands are
// kept in step, so they do not cancel each other.
#ifndef OCTAVER_DSP_H
#define OCTAVER_DSP_H

#include <stdbool.h>
#include <stdint.h>

// Enough for every tuning that is tried; the default uses about 100 bands
#define OCTAVER_MAX_BANDS 160

// What shapes the sound and the response. The defaults (octaver_default_tuning) were chosen by measurement, see
// tools/octaver-test; the plugin uses them, the tests may change them.
typedef struct {
    float low_hz;            // centre of the first band
    float high_hz;           // no band is centred above it
    float spacing_min_hz;    // distance between centres: max(spacing_min_hz, spacing_ratio * f)
    float spacing_ratio;
    float bandwidth_min_hz;  // -3 dB width of a band: max(bandwidth_min_hz, bandwidth_ratio * f)
    float bandwidth_ratio;
    int stages;              // complex one-pole filters in series in each band (1..3)
    float estimate_ms;       // averaging of the frequency and of the energy of a band
    float gain_attack_ms;    // how fast a band comes in and goes out of the sound
    float gain_release_ms;
    float own_width;         // a band is heard while its frequency is within this many spacings of its centre
    float edge_inside;       // semitones around the notes of the range that are fully in
    float edge_outside;      // semitones around the notes of the range from which nothing is heard
    float lowest_floor_db;   // "lowest note only": a peak this far below the loudest one is not a note
    float gate_db;           // and neither is a peak below this level (dBFS)
    bool align_signs;        // keep neighbouring bands in step
} OctaverTuning;

typedef struct {
    float range_low;         // MIDI note, inclusive
    float range_high;        // MIDI note, inclusive
    bool lowest_only;        // only the lowest note of the range that is playing
    bool vintage;            // octave down by frequency division (monophonic, like the old pedals)
    float down2;             // linear gains of the voices
    float down1;
    float up1;
} OctaverSettings;

typedef struct Octaver Octaver;

OctaverTuning octaver_default_tuning(void);

// NULL when there is no memory. `tuning` may be NULL for the defaults.
Octaver *octaver_new(double sample_rate, const OctaverTuning *tuning);
void octaver_free(Octaver *self);
void octaver_reset(Octaver *self);

// Real-time safe. `out` receives only the octave voices; it may be the same buffer as `in`. Any block size.
void octaver_process(Octaver *self, const OctaverSettings *settings, const float *in, float *out, uint32_t samples);

// The MIDI note of the lowest note of the range that is playing, 0 when there is none
int octaver_lowest_note(const Octaver *self);

#endif
