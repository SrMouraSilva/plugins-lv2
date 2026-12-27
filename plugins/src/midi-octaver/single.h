// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The other note detector of Range Octaver MIDI: for who plays one note at a time. It finds the period of the sound with YIN
// (de Cheveigne and Kawahara, "YIN, a fundamental frequency estimator for speech and music", 2002: the difference function,
// normalised by its cumulative mean, and the first dip under a threshold). It says a note sooner than the network, reaches
// the B string of a bass and costs less; in a chord it is lost. Written from the paper. Measured in
// tools/midi-test/RESEARCH.md. No LV2 here.
#ifndef MIDI_OCTAVER_SINGLE_H
#define MIDI_OCTAVER_SINGLE_H

#include <stdint.h>

// The notes it tells, as MIDI: B0 to E6
#define MO_SINGLE_LOW 23
#define MO_SINGLE_HIGH 88
// Events a step can produce at most: the end of a note and the start of another
#define MO_SINGLE_EVENTS 2

typedef struct {
    float threshold;    // of the dip: lower asks for a cleaner note
    float gate_db;      // quieter than this (dBFS, of the last 15 ms) is silence
    float damped_db;    // a note ends when its level falls this much in 40 ms...
    float rise_db;      // ...and starts again when it rises this much
    int steady;         // steps in a row that must agree on a note after silence or a pick
    int steady_change;  // and when the note changes with no pick
    int lost;           // steps without a pitch that end a note
} MoSingleTuning;

typedef struct {
    uint8_t note;       // MIDI
    uint8_t on;
    float level_db;     // of a start
} MoSingleEvent;

typedef struct MoSingle MoSingle;

MoSingleTuning mo_single_default_tuning(void);

MoSingle *mo_single_new(double sample_rate, const MoSingleTuning *tuning); // NULL: the default
void mo_single_free(MoSingle *self);
void mo_single_reset(MoSingle *self);
// How easily a note is believed: 0 to 1, 0.5 is the tuning
void mo_single_sensitivity(MoSingle *self, float sensitivity);

// The samples of a step (5 ms)
uint32_t mo_single_step_samples(const MoSingle *self);

// Feeds samples until a step is complete or the input ends. Returns how many were taken; *count says how many events were
// written (the end of a note before the start of the next). Real-time safe.
uint32_t mo_single_process(MoSingle *self, const float *in, uint32_t samples, MoSingleEvent *events, int *count);

// The note that sounds, or the one it is about to say (seen in the last step only): 0 when there is none
int mo_single_likely(const MoSingle *self);

#endif
