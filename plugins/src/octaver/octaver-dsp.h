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

#include "divider.h"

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

// What is known of the notes that sound, from a note detector. Optional (Range Octaver MIDI): without it the bands are
// chosen by their frequency alone.
typedef struct {
    uint8_t sounding[128];   // 1 for each MIDI note that is sounding
    uint8_t likely[128];     // the same, believed more easily, for `heavy`: there a note too many does no harm unless
                             // it is at a harmonic of another, and those are only taken when they are in `sounding` too
} OctaverNotes;

typedef struct {
    float range_low;         // MIDI note, inclusive
    float range_high;        // MIDI note, inclusive
    bool lowest_only;        // only the lowest note of the range that is playing
    bool vintage;            // octave down by frequency division (monophonic, like the old pedals)
    float down2;             // linear gains of the voices
    float down1;
    float up1;
    // With the notes known: a band of the range that carries a harmonic of a note outside it is muted (unless a note of
    // the range sounds there), and in the range at its own pitch (not in the octaves) the harmonics of the notes of the
    // range are heard too, at `harmonics` (0 to 1). NULL: neither. The sound never waits for the notes: a band follows its
    // frequency until they say otherwise.
    const OctaverNotes *notes;
    float harmonics;
    // The range at its own pitch, separated by a filter in each band (note-filter.h) instead of hearing or muting whole
    // bands: closer to the notes as played, for about half as much processing again
    bool heavy;
    // The octaves down of one note at a time, sooner than the bank gives them (divider.h), and the MIDI note that is heard, 0 for
    // none. DIVIDER_OFF: neither is looked at
    DividerUse divider;
    int heard;
} OctaverSettings;

typedef struct Octaver Octaver;

OctaverTuning octaver_default_tuning(void);

// NULL when there is no memory. `tuning` may be NULL for the defaults.
Octaver *octaver_new(double sample_rate, const OctaverTuning *tuning);
void octaver_free(Octaver *self);
// Gets ready to give the range at its own pitch too (`range` of octaver_process_split). Not real-time safe: call it once,
// after octaver_new. False when there is no memory.
bool octaver_with_range(Octaver *self);
void octaver_reset(Octaver *self);

// Real-time safe. `out` receives only the octave voices; it may be the same buffer as `in`. Any block size.
void octaver_process(Octaver *self, const OctaverSettings *settings, const float *in, float *out, uint32_t samples);

// The same, and `range` receives what was selected as it was played, at its own pitch: the range separated from the rest.
// `range` may be NULL; it must not be `in` or `out`. It is silent without octaver_with_range.
// `rest` receives what is left of the input without it: the input, as late as the filters of `heavy` give the range (6.7 ms),
// minus what they give, whichever way `range` is made. So with `heavy` the two add up to the input. It may be NULL, and costs
// nothing then; it needs `range`, and must not be one of the others.
void octaver_process_split(Octaver *self, const OctaverSettings *settings, const float *in, float *out, float *range,
                           float *rest, uint32_t samples);

// The MIDI note of the lowest note of the range that is playing, 0 when there is none
int octaver_lowest_note(const Octaver *self);

#endif
