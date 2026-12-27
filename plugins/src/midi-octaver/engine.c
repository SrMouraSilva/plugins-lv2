// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "engine.h"

#include <math.h>
#include <stdlib.h>

#include "features.h"
#include "model.h"
#include "notes.h"
#include "single.h"

// The thresholds chosen on the validation recordings (tools/midi-test/evaluate.py tune; results/settings.json)
#define SETTINGS_ON 0.85f
#define SETTINGS_OFF 0.51f
#define SETTINGS_ONSET 0.85f
#define SETTINGS_AGAIN 0.7f
#define SETTINGS_RISE_DB 3.0f
#define SETTINGS_CONFIRM 1      // frames
#define SETTINGS_RELEASE 2
#define SETTINGS_RETRIGGER 6
// The likely notes, for the filter that separates the range (octaver/note-filter.h): one too many does no harm there, one
// that comes late or ends early does. Chosen with tools/midi-test/separation.py
#define LIKELY_ON 0.5f
#define LIKELY_OFF 0.3f

// Velocity: this level (dBFS, of the loudest of the first harmonics) is the softest, that many dB more the hardest
#define SOFTEST_DB (-55.0f)
#define VELOCITY_RANGE_DB 40.0f

struct MoEngine {
    MoSingle *alone;            // the detector for one note at a time...
    bool single;                // ...when it is the one in use
    int likely_alone;           // the note of its second list, 0 none
    MoFeatures *features;
    MoModel *model;
    MoNotes notes, likely;
    MoNoteSettings settings, likely_settings;
    float frame[MO_PLANES * MO_BINS];
};

MoEngine *mo_engine_new(double sample_rate)
{
    MoEngine *self = calloc(1, sizeof(MoEngine));
    if (!self)
        return NULL;
    self->features = mo_features_new(sample_rate);
    self->model = mo_model_new();
    self->alone = mo_single_new(sample_rate, NULL);
    if (!self->features || !self->model || !self->alone) {
        mo_engine_free(self);
        return NULL;
    }
    mo_engine_sensitivity(self, 0.5f);
    return self;
}

void mo_engine_free(MoEngine *self)
{
    if (!self)
        return;
    mo_features_free(self->features);
    mo_model_free(self->model);
    mo_single_free(self->alone);
    free(self);
}

void mo_engine_reset(MoEngine *self)
{
    mo_features_reset(self->features);
    mo_model_reset(self->model);
    mo_notes_reset(&self->notes);
    mo_notes_reset(&self->likely);
    mo_single_reset(self->alone);
    self->likely_alone = 0;
}

void mo_engine_single(MoEngine *self, bool single)
{
    if (single == self->single)
        return;
    self->single = single;
    mo_engine_reset(self);
}

uint32_t mo_engine_frame_samples(const MoEngine *self, bool single)
{
    return single ? mo_single_step_samples(self->alone) : mo_features_frame_samples(self->features);
}

void mo_engine_sensitivity(MoEngine *self, float sensitivity)
{
    // (written this way round so that a value that is not a number becomes 0)
    const float s = sensitivity > 0.0f ? (sensitivity < 1.0f ? sensitivity : 1.0f) : 0.0f;
    // the thresholds move towards 1 (nothing is believed) or towards 0 (everything is)
    const float power = powf(3.0f, 2.0f * s - 1.0f);
    self->settings.on = powf(SETTINGS_ON, power);
    self->settings.off = powf(SETTINGS_OFF, power);
    self->settings.onset = powf(SETTINGS_ONSET, power);
    self->settings.again = powf(SETTINGS_AGAIN, power);
    self->settings.rise = SETTINGS_RISE_DB;
    self->settings.confirm = SETTINGS_CONFIRM;
    self->settings.release = SETTINGS_RELEASE;
    self->settings.retrigger = SETTINGS_RETRIGGER;
    self->likely_settings = self->settings;
    self->likely_settings.on = self->likely_settings.onset = powf(LIKELY_ON, power);
    self->likely_settings.off = powf(LIKELY_OFF, power);
    self->likely_settings.again = 2.0f; // never: a note struck again is still there
    mo_single_sensitivity(self->alone, s);
}

// (of a level in dBFS)
static uint8_t velocity_at(float db)
{
    const float share = (db - SOFTEST_DB) / VELOCITY_RANGE_DB;
    return (uint8_t)(20.0f + 107.0f * (share > 0.0f ? (share < 1.0f ? share : 1.0f) : 0.0f));
}

// How hard the note was played, from the level of its first harmonics in the spectrum
static uint8_t velocity_of(const MoEngine *self, int note)
{
    static const int harmonics[3] = {0, 36, 57};
    float loudest = 0.0f;
    for (int h = 0; h < 3; h++) {
        const int centre = MO_BINS_PER_SEMITONE * (note - MO_FIRST_NOTE) + harmonics[h];
        for (int bin = centre - 1; bin <= centre + 1; bin++)
            if (bin >= 0 && bin < MO_BINS && self->frame[bin] > loudest)
                loudest = self->frame[bin];
    }
    // a frame value is relative to the reference: 1 at its level, 0 fifty dB below
    const float db = mo_features_reference(self->features) + (loudest - 1.0f) * 50.0f;
    return velocity_at(db);
}

static void process_single(MoEngine *self, const float *in, uint32_t samples, MoEmit emit, void *context)
{
    MoSingleEvent found[MO_SINGLE_EVENTS];
    MoEvent events[MO_SINGLE_EVENTS + 2];
    while (samples > 0) {
        int count = 0;
        const uint32_t taken = mo_single_process(self->alone, in, samples, found, &count);
        in += taken;
        samples -= taken;
        for (int i = 0; i < count; i++)
            events[i] = (MoEvent){found[i].note, found[i].on, found[i].on ? velocity_at(found[i].level_db) : 0, 0};
        const int likely = mo_single_likely(self->alone);
        if (likely != self->likely_alone) {
            if (self->likely_alone)
                events[count++] = (MoEvent){(uint8_t)self->likely_alone, 0, 0, 1};
            if (likely)
                events[count++] = (MoEvent){(uint8_t)likely, 1, 0, 1};
            self->likely_alone = likely;
        }
        if (count > 0)
            emit(context, events, count);
    }
}

void mo_engine_process(MoEngine *self, const float *in, uint32_t samples, MoEmit emit, void *context)
{
    float active[MO_NOTES], onset[MO_NOTES], rise[MO_NOTES];
    MoNoteEvent found[MO_MAX_EVENTS];
    MoEvent events[MO_MAX_EMITTED];

    if (self->single) {
        process_single(self, in, samples, emit, context);
        return;
    }
    while (samples > 0) {
        int ready = 0;
        const uint32_t taken = mo_features_process(self->features, in, samples, self->frame, &ready);
        in += taken;
        samples -= taken;
        if (!ready)
            continue;
        mo_model_run(self->model, self->frame, active, onset);
        mo_features_rise(self->features, MO_LOW_NOTE, MO_NOTES, rise);
        int count = mo_notes_step(&self->notes, &self->settings, active, onset, rise, found);
        for (int i = 0; i < count; i++) {
            events[i].note = (uint8_t)(found[i].note + MO_LOW_NOTE);
            events[i].on = found[i].on;
            events[i].velocity = found[i].on ? velocity_of(self, events[i].note) : 0;
            events[i].likely = 0;
        }
        const int more = mo_notes_step(&self->likely, &self->likely_settings, active, onset, rise, found);
        for (int i = 0; i < more; i++)
            events[count++] = (MoEvent){(uint8_t)(found[i].note + MO_LOW_NOTE), found[i].on, 0, 1};
        if (count > 0)
            emit(context, events, count);
    }
}
