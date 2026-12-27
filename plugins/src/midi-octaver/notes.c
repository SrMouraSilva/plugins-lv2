// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "notes.h"

#include <string.h>

#define LONGEST 60000

void mo_notes_reset(MoNotes *self)
{
    memset(self, 0, sizeof(MoNotes));
}

int mo_notes_step(MoNotes *self, const MoNoteSettings *settings, const float *active, const float *onset,
                  const float *rise, MoNoteEvent *events)
{
    int n = 0;

    // ends first: they free voices for the starts
    for (int k = 0; k < MO_NOTES; k++) {
        if (!self->sounding[k])
            continue;
        if (self->age[k] < LONGEST)
            self->age[k]++;
        if (active[k] < settings->off)
            self->count[k]++;
        else
            self->count[k] = 0;
        if (self->count[k] >= settings->release) {
            self->sounding[k] = 0;
            self->count[k] = 0;
            self->voices--;
            events[n].note = (uint8_t)k;
            events[n++].on = 0;
        }
    }

    // Struck again while sounding. The network alone is unsure of these (another string can light the onset of a note that
    // rings on), and the level alone too (a note an octave below lifts it): together they are asked for less
    for (int k = 0; k < MO_NOTES; k++) {
        if (!self->sounding[k])
            continue;
        if (onset[k] < 0.5f * settings->again) {
            self->armed[k] = 1;
        } else if (onset[k] >= settings->again && (!rise || rise[k] >= settings->rise) && self->armed[k]
                   && self->age[k] >= settings->retrigger && n + 2 <= MO_MAX_EVENTS) {
            self->armed[k] = 0;
            self->age[k] = 0;
            events[n].note = (uint8_t)k;
            events[n++].on = 0;
            events[n].note = (uint8_t)k;
            events[n++].on = 1;
        }
    }

    for (int k = 0; k < MO_NOTES; k++) {
        if (self->sounding[k])
            continue;
        const int wanted = active[k] >= settings->on || (onset[k] >= settings->onset && active[k] >= settings->off);
        // of two neighbouring semitones only the stronger starts: one string bent or out of tune lights both
        const int strongest = (k == 0 || active[k] >= active[k - 1]) && (k == MO_NOTES - 1 || active[k] > active[k + 1]);
        if (!wanted || !strongest) {
            self->count[k] = 0;
            continue;
        }
        if (self->count[k] < LONGEST)
            self->count[k]++;
        if (self->count[k] >= settings->confirm && self->voices < MO_VOICES && n < MO_MAX_EVENTS) {
            self->sounding[k] = 1;
            self->armed[k] = 0;
            self->age[k] = 0;
            self->count[k] = 0;
            self->voices++;
            events[n].note = (uint8_t)k;
            events[n++].on = 1;
        }
    }
    return n;
}
