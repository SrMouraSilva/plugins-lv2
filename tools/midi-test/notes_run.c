// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
// The plugin's note states (notes.c) over the activations of a whole take, for the measurements.
#include "notes.h"

// events: up to `room` rows of (frame, note, on). Returns how many were written.
int mo_notes_run(const MoNoteSettings *settings, const float *active, const float *onset, int frames, int *events,
                 int room)
{
    MoNotes notes;
    MoNoteEvent step[MO_MAX_EVENTS];
    int n = 0;
    mo_notes_reset(&notes);
    for (int t = 0; t < frames; t++) {
        const int made = mo_notes_step(&notes, settings, active + (long)t * MO_NOTES, onset + (long)t * MO_NOTES, step);
        for (int i = 0; i < made && n < room; i++, n++) {
            events[3 * n] = t;
            events[3 * n + 1] = step[i].note;
            events[3 * n + 2] = step[i].on;
        }
    }
    return n;
}
