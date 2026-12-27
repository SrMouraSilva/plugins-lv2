// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// From what the model says of each frame to MIDI notes, looking only at the past. basic-pitch decodes a whole recording
// at once (from each onset forwards, then what energy is left, in both directions); a plugin cannot, so this keeps the
// same two thresholds (one for starts, one for sustain) in a state for each note. Used by the plugin and, so that what is
// measured is what runs, by tools/midi-test.
#ifndef MIDI_OCTAVER_NOTES_H
#define MIDI_OCTAVER_NOTES_H

#include <stdint.h>

// The notes the model tells: E1 (MIDI 28) to E6 (88)
#define MO_LOW_NOTE 28
#define MO_NOTES 61
// Notes that can sound together
#define MO_VOICES 8
// Events one step can produce at most: every voice ending and starting
#define MO_MAX_EVENTS (2 * MO_VOICES)

typedef struct {
    float on;           // a note starts when its activation reaches this...
    float off;          // ...and ends when it stays below this
    float onset;        // an onset at least this strong starts a note already above `off`
    float again;        // an onset at least this strong strikes a sounding note again...
    float rise;         // ...if the level of the note also rose by this (dB)
    int confirm;        // frames in a row a start needs
    int release;        // frames in a row below `off` that end a note
    int retrigger;      // frames at least between two starts of one note
} MoNoteSettings;

typedef struct {
    uint8_t note;       // 0 is MO_LOW_NOTE
    uint8_t on;
} MoNoteEvent;

typedef struct {
    uint8_t sounding[MO_NOTES];
    uint8_t armed[MO_NOTES];    // the onset fell since the last start
    uint16_t count[MO_NOTES];   // frames of evidence (off) or of silence (sounding)
    uint16_t age[MO_NOTES];     // frames since the start
    int voices;
} MoNotes;

void mo_notes_reset(MoNotes *self);

// One frame: `active` and `onset` hold MO_NOTES values from 0 to 1, `rise` how much the level of each note rose (dB;
// NULL: not known, the onset decides alone). Writes up to MO_MAX_EVENTS events (the ends before
// the starts of the same frame matter to MIDI and come in that order) and returns how many. Real-time safe.
int mo_notes_step(MoNotes *self, const MoNoteSettings *settings, const float *active, const float *onset,
                  const float *rise, MoNoteEvent *events);

#endif
