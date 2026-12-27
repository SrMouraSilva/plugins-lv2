// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "single.h"

#include <math.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

#define PI_F 3.14159265f
#define WORK_RATE 9600.0        // the period is looked for at about this rate
#define LOWPASS_HZ 2400.0f
#define STEP 48                 // samples of that rate between two looks: 5 ms
#define WINDOW 3                // steps the sound is compared with its past over
#define LEVELS 15               // steps of level kept
#define LEVEL_STEPS 7           // steps the level of a sounding note is taken over: more than a period of the lowest note
#define MAX_LAGS 360            // the longest period, in samples of that rate, and room for other rates
#define LOWEST_HZ 29.5f
#define HIGHEST_HZ 1380.0f
#define ANTI_DENORMAL 1e-15f

typedef struct {
    float b0, b1, b2, a1, a2, s1, s2;
} Section;

struct MoSingle {
    MoSingleTuning base, tuning;
    float rate;                 // the working rate
    int factor;                 // input samples in one of it
    int phase;
    Section lowpass[2];

    int lags, first_lag;
    float past[MAX_LAGS + STEP];        // the sound: `lags` samples of the past and the step that is being filled
    int filled;
    float differences[WINDOW][MAX_LAGS];
    int newest;
    float power[LEVELS];                // of the last steps, the newest first

    int note;                   // that sounds, 0 none
    int last;                   // the one that ended, until something else is heard: its tail is not a new note
    int candidate, seen;        // the note of the last steps, and how many in a row
    int unpitched;              // steps without a pitch
    int age;                    // steps since the start of the note
    int picked;                 // steps left in which a note is believed as after a pick
    bool armed;                 // the level stopped rising since the last start
};

MoSingleTuning mo_single_default_tuning(void)
{
    return (MoSingleTuning){
        .threshold = 0.15f,
        .gate_db = -55.0f,
        .damped_db = 12.0f,
        .rise_db = 6.0f,
        .steady = 3,
        .steady_change = 10,
        .lost = 12,
    };
}

// A Butterworth low-pass of the fourth order: the harmonics above it only blur short periods
static void lowpass_design(MoSingle *self, float sample_rate)
{
    static const float quality[2] = {0.54119610f, 1.3065630f};
    const float w = 2.0f * PI_F * fminf(LOWPASS_HZ, 0.4f * self->rate) / sample_rate;
    for (int i = 0; i < 2; i++) {
        Section *s = &self->lowpass[i];
        const float alpha = sinf(w) / (2.0f * quality[i]);
        const float a0 = 1.0f + alpha;
        s->b0 = s->b2 = (1.0f - cosf(w)) / 2.0f / a0;
        s->b1 = 2.0f * s->b0;
        s->a1 = -2.0f * cosf(w) / a0;
        s->a2 = (1.0f - alpha) / a0;
    }
}

MoSingle *mo_single_new(double sample_rate, const MoSingleTuning *tuning)
{
    MoSingle *self = calloc(1, sizeof(MoSingle));
    if (!self)
        return NULL;
    self->base = tuning ? *tuning : mo_single_default_tuning();
    self->factor = (int)floor(sample_rate / WORK_RATE + 0.5);
    if (self->factor < 1)
        self->factor = 1;
    self->rate = (float)(sample_rate / self->factor);
    self->lags = (int)(self->rate / LOWEST_HZ) + 2;
    if (self->lags > MAX_LAGS)
        self->lags = MAX_LAGS;
    self->first_lag = (int)(self->rate / HIGHEST_HZ);
    if (self->first_lag < 2)
        self->first_lag = 2;
    lowpass_design(self, (float)sample_rate);
    mo_single_sensitivity(self, 0.5f);
    mo_single_reset(self);
    return self;
}

void mo_single_free(MoSingle *self)
{
    free(self);
}

void mo_single_reset(MoSingle *self)
{
    for (int i = 0; i < 2; i++)
        self->lowpass[i].s1 = self->lowpass[i].s2 = 0.0f;
    self->phase = self->filled = self->newest = 0;
    memset(self->past, 0, sizeof(self->past));
    memset(self->differences, 0, sizeof(self->differences));
    memset(self->power, 0, sizeof(self->power));
    self->note = self->last = self->candidate = self->seen = 0;
    self->unpitched = self->age = self->picked = 0;
    self->armed = true;
}

void mo_single_sensitivity(MoSingle *self, float sensitivity)
{
    // (written this way round so that a value that is not a number becomes 0)
    const float s = sensitivity > 0.0f ? (sensitivity < 1.0f ? sensitivity : 1.0f) : 0.0f;
    self->tuning = self->base;
    self->tuning.threshold = self->base.threshold * powf(2.0f, 2.0f * s - 1.0f);
    self->tuning.gate_db = self->base.gate_db - 30.0f * (s - 0.5f);
}

uint32_t mo_single_step_samples(const MoSingle *self)
{
    return (uint32_t)(self->factor * STEP);
}

int mo_single_likely(const MoSingle *self)
{
    return self->candidate && self->candidate != self->note ? self->candidate : self->note;
}

// 0 for what would stay in the filters for ever (not a number, infinite). Looked at as bits: with -ffast-math the
// compiler assumes such values do not exist
static inline float usable(float x)
{
    uint32_t bits;
    memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

static float level_db(const MoSingle *self, int from, int steps)
{
    float sum = 0.0f;
    for (int i = from; i < from + steps; i++)
        sum += self->power[i];
    return 10.0f * log10f(sum / (float)(steps * STEP) + 1e-12f);
}

// The pitch of the last steps as a MIDI note with its fraction, 0 when there is none
static float pitch(MoSingle *self)
{
    const float *now = self->past + self->lags;
    float *restrict difference = self->differences[self->newest];
    for (int lag = 1; lag < self->lags; lag++) {
        const float *before = now - lag;
        float sum = 0.0f;
        for (int i = 0; i < STEP; i++) {
            const float d = now[i] - before[i];
            sum += d * d;
        }
        difference[lag] = sum;
    }
    self->newest = (self->newest + 1) % WINDOW;
    if (level_db(self, 0, WINDOW) < self->tuning.gate_db)
        return 0.0f;

    float dip[MAX_LAGS];
    float total = 0.0f;
    dip[0] = 1.0f;
    for (int lag = 1; lag < self->lags; lag++) {
        float sum = 0.0f;
        for (int w = 0; w < WINDOW; w++)
            sum += self->differences[w][lag];
        total += sum;
        dip[lag] = sum * (float)lag / (total + 1e-12f);
    }
    int lag = self->first_lag;
    while (lag < self->lags - 1 && dip[lag] >= self->tuning.threshold)
        lag++;
    while (lag < self->lags - 1 && dip[lag + 1] < dip[lag])
        lag++;
    if (lag >= self->lags - 1)
        return 0.0f;
    // the bottom of the dip lies between two samples
    const float bend = dip[lag - 1] - 2.0f * dip[lag] + dip[lag + 1];
    const float period = (float)lag + (bend > 1e-9f ? 0.5f * (dip[lag - 1] - dip[lag + 1]) / bend : 0.0f);
    return 69.0f + 12.0f * log2f(self->rate / period / 440.0f);
}

static int step(MoSingle *self, MoSingleEvent *events)
{
    const MoSingleTuning *t = &self->tuning;
    memmove(self->power + 1, self->power, sizeof(float) * (LEVELS - 1));
    float power = 0.0f;
    for (int i = 0; i < STEP; i++)
        power += self->past[self->lags + i] * self->past[self->lags + i];
    self->power[0] = power;

    const float heard = pitch(self);
    int found = (int)floorf(heard + 0.5f);
    // a string bent or out of tune does not flicker between two notes
    if (self->note && fabsf(heard - (float)self->note) < 0.65f)
        found = self->note;
    if (found < MO_SINGLE_LOW || found > MO_SINGLE_HIGH)
        found = 0;
    self->seen = found && found == self->candidate ? self->seen + 1 : 1;
    self->candidate = found;
    self->unpitched = found ? 0 : self->unpitched + 1;
    if (self->age < 100000)
        self->age++;

    // a pick: the level of the last 10 ms against the 30 ms before
    const float now = level_db(self, 0, 2);
    const float rise = now - level_db(self, 4, LEVEL_STEPS);
    if (rise < 0.5f * t->rise_db) {
        self->armed = true;
    } else if (rise >= t->rise_db && self->armed && now >= t->gate_db) {
        self->armed = false;
        self->picked = 20;
    }
    if (self->picked > 0)
        self->picked--;

    int count = 0;
    if (self->last && (self->picked || now < t->gate_db - 6.0f))
        self->last = 0;
    const int needed = (!self->note && !self->last) || self->picked ? t->steady : t->steady_change;
    const bool sure = found && self->seen >= needed;
    const bool again = self->note && found == self->note && sure && self->picked && self->age > 20 - self->picked + t->steady
        && self->age >= 12;
    const bool other = self->note && found != self->note && sure;
    bool over = false;
    if (self->note && !other && !again) {
        const float level = level_db(self, 0, LEVEL_STEPS);
        over = level_db(self, 0, WINDOW) < t->gate_db || self->unpitched >= t->lost
            || (self->age > LEVELS && level < level_db(self, LEVELS - LEVEL_STEPS, LEVEL_STEPS) - t->damped_db);
    }
    if (self->note && (other || again || over)) {
        events[count++] = (MoSingleEvent){(uint8_t)self->note, 0, 0.0f};
        self->last = self->note;
        self->note = 0;
    }
    if (!self->note && sure && !over && (again || found != self->last)) {
        self->note = found;
        self->last = 0;
        self->age = 0;
        self->picked = 0;
        events[count++] = (MoSingleEvent){(uint8_t)found, 1, now};
    }
    return count;
}

uint32_t mo_single_process(MoSingle *self, const float *in, uint32_t samples, MoSingleEvent *events, int *count)
{
    *count = 0;
    for (uint32_t n = 0; n < samples; n++) {
        float x = usable(in[n]) + ANTI_DENORMAL;
        for (int i = 0; i < 2; i++) {
            Section *s = &self->lowpass[i];
            const float y = s->b0 * x + s->s1;
            s->s1 = s->b1 * x - s->a1 * y + s->s2;
            s->s2 = s->b2 * x - s->a2 * y;
            x = y;
        }
        if (++self->phase < self->factor)
            continue;
        self->phase = 0;
        self->past[self->lags + self->filled] = x;
        if (++self->filled < STEP)
            continue;
        self->filled = 0;
        *count = step(self, events);
        memmove(self->past, self->past + STEP, sizeof(float) * (size_t)self->lags);
        return n + 1;
    }
    return samples;
}
