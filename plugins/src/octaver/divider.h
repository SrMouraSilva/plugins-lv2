// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Range Octaver MIDI: the octaves down of one note at a time by dividing the frequency of the input itself, with no filter
// bank before it, so they start some 15 ms sooner. A low-pass at the top of the range takes most of the harmonics away; at
// each way up through zero the sound is turned upside down. It opens when the level inside the range rises, and closes when the
// note detector says that the note is not of the range. It can play the whole note (the sound of the old pedals), or only its start,
// until the octave of the filter bank has arrived. Measured in tools/midi-test/RESEARCH.md, 4.11. No LV2 here.
#ifndef OCTAVER_DIVIDER_H
#define OCTAVER_DIVIDER_H

#include <stdbool.h>

typedef enum {
    DIVIDER_OFF,
    DIVIDER_START,      // the start of each note, then the filter bank
    DIVIDER_WHOLE,      // the whole note
} DividerUse;

typedef struct {
    float s1, s2;
} DividerSection;

// One of the octaves down
typedef struct {
    float sign;             // the way round it is now
    float smooth;           // it, without the corners of the turns
    float power, bank_power;
    float lead;             // 1: it is heard, 0: the bank is
    float bank_sign;        // the way round of the bank that adds to it
    bool leading;
} DividerVoice;

typedef struct {
    float rate;
    // settings
    float low, high;
    int note;               // what the detector hears, MIDI, 0 nothing
    // coefficients
    float g, a1[2], a2[2], a3[2];   // the low-pass: both sections have the same cut
    float smooth, opening, closing, quick, slow, decay, compare, level;
    float change;
    float cut;
    // the low-pass, and how much it takes from the note
    DividerSection section[2];
    float makeup, makeup_now;
    // the comparator
    float peak, previous;
    bool armed, second_armed;
    int since, soonest;     // samples since the last turn, and before which there is none
    // the gate
    float burst, usual, gate;
    bool ready, open;
    int picked, before;     // samples since the last rise, and the note known then
    DividerVoice voice[2];  // one octave down, two octaves down
} Divider;

void divider_init(Divider *self, float rate);
void divider_reset(Divider *self);
// The range (MIDI notes, in either order) and the note the detector hears. Cheap when nothing changes: call it for every block
void divider_set(Divider *self, float low, float high, int note);
// One sample. `bank1` and `bank2`, the octaves of the filter bank, become what is to be heard
void divider_run(Divider *self, DividerUse use, float x, float *bank1, float *bank2);

#endif
