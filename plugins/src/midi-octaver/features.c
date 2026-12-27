// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "features.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#define PI_F 3.14159265358979f
// The bank runs at the sample rate divided by a whole number, as close to this as possible
#define BANK_RATE 16000.0
#define STAGES 2
// The width of a filter: max(WIDTH_MIN_HZ, frequency / QUALITY)
#define WIDTH_MIN_HZ 11.0f
#define QUALITY 18.0f
#define LOWPASS_SECTIONS 4
// A frame value is 0 this far below the reference
#define RANGE_DB 50.0f
// The reference never falls below this (dB of full scale): noise alone does not fill the picture
#define REFERENCE_FLOOR_DB (-55.0f)
// How fast the reference falls after a loud moment
#define REFERENCE_FALL_DB_PER_SECOND 18.0f
// Kept out of the recursive filters: very small numbers are very slow on some processors
#define ANTI_DENORMAL 1e-18f
// Added to a power before its logarithm
#define TINY_POWER 1e-14f

typedef struct {
    float b0, b1, b2, a1, a2, s1, s2;
} Biquad;

struct MoFeatures {
    float bank_rate;
    int factor;
    int phase;
    int hop;                            // samples of the bank in a frame
    int filled;
    int bins;                           // the filters below the limit of the bank
    Biquad lowpass[LOWPASS_SECTIONS];

    float pole_re[MO_BINS], pole_im[MO_BINS], input_gain[MO_BINS];
    float state_re[STAGES][MO_BINS], state_im[STAGES][MO_BINS];
    float power[MO_BINS];               // summed over the frame
    float turn_re[MO_BINS], turn_im[MO_BINS];
    float reference;                    // dB
    float level[MO_RISE_FRAMES + 1][MO_BINS]; // of the last frames, in dB (no lower than what a frame shows)
    int newest, levels;                 // the row of the last frame, and how many rows are filled
};

static void lowpass_design(Biquad *sections, float cutoff, float rate)
{
    for (int i = 0; i < LOWPASS_SECTIONS; i++) {
        const float q = 1.0f / (2.0f * cosf(PI_F * (2.0f * i + 1.0f) / (4.0f * LOWPASS_SECTIONS)));
        const float w = 2.0f * PI_F * cutoff / rate;
        const float alpha = sinf(w) / (2.0f * q);
        const float a0 = 1.0f + alpha;
        Biquad *s = &sections[i];
        s->b0 = (1.0f - cosf(w)) / 2.0f / a0;
        s->b1 = 2.0f * s->b0;
        s->b2 = s->b0;
        s->a1 = -2.0f * cosf(w) / a0;
        s->a2 = (1.0f - alpha) / a0;
        s->s1 = s->s2 = 0.0f;
    }
}

static inline float lowpass_run(Biquad *sections, float x)
{
    for (int i = 0; i < LOWPASS_SECTIONS; i++) {
        Biquad *s = &sections[i];
        const float y = s->b0 * x + s->s1;
        s->s1 = s->b1 * x - s->a1 * y + s->s2 + ANTI_DENORMAL;
        s->s2 = s->b2 * x - s->a2 * y;
        x = y;
    }
    return x;
}

static float bin_hz(float bin)
{
    return 440.0f * powf(2.0f, (MO_FIRST_NOTE + bin / MO_BINS_PER_SEMITONE - 69.0f) / 12.0f);
}

void mo_features_reset(MoFeatures *self)
{
    for (int i = 0; i < LOWPASS_SECTIONS; i++)
        self->lowpass[i].s1 = self->lowpass[i].s2 = 0.0f;
    memset(self->state_re, 0, sizeof(self->state_re));
    memset(self->state_im, 0, sizeof(self->state_im));
    memset(self->power, 0, sizeof(self->power));
    memset(self->turn_re, 0, sizeof(self->turn_re));
    memset(self->turn_im, 0, sizeof(self->turn_im));
    self->phase = 0;
    self->filled = 0;
    self->reference = REFERENCE_FLOOR_DB;
    self->newest = self->levels = 0;
}

MoFeatures *mo_features_new(double sample_rate)
{
    MoFeatures *self = calloc(1, sizeof(MoFeatures));
    if (!self)
        return NULL;
    self->factor = (int)floor(sample_rate / BANK_RATE + 0.5);
    if (self->factor < 1)
        self->factor = 1;
    self->bank_rate = (float)(sample_rate / self->factor);
    self->hop = (int)floorf(self->bank_rate / MO_FRAME_RATE + 0.5f);
    lowpass_design(self->lowpass, 0.44f * self->bank_rate, (float)sample_rate);

    const float widening = 1.0f / sqrtf(powf(2.0f, 1.0f / STAGES) - 1.0f);
    for (int k = 0; k < MO_BINS; k++) {
        const float hz = bin_hz((float)k);
        if (hz > 0.46f * self->bank_rate)
            break;
        const float width = fmaxf(WIDTH_MIN_HZ, hz / QUALITY);
        const float radius = expf(-PI_F * width * widening / self->bank_rate);
        const float w = 2.0f * PI_F * hz / self->bank_rate;
        self->pole_re[k] = radius * cosf(w);
        self->pole_im[k] = radius * sinf(w);
        self->input_gain[k] = 1.0f - radius;
        self->bins = k + 1;
    }
    mo_features_reset(self);
    return self;
}

void mo_features_free(MoFeatures *self)
{
    free(self);
}

uint32_t mo_features_frame_samples(const MoFeatures *self)
{
    return (uint32_t)(self->factor * self->hop);
}

float mo_features_reference(const MoFeatures *self)
{
    return self->reference;
}

static void bank_run(MoFeatures *self, float x)
{
    const int n = self->bins;
    float *restrict re0 = self->state_re[0], *restrict im0 = self->state_im[0];
    float *restrict re1 = self->state_re[1], *restrict im1 = self->state_im[1];
    const float *restrict p_re = self->pole_re, *restrict p_im = self->pole_im, *restrict g = self->input_gain;
    float *restrict power = self->power, *restrict turn_re = self->turn_re, *restrict turn_im = self->turn_im;

    for (int k = 0; k < n; k++) {
        const float a = p_re[k] * re0[k] - p_im[k] * im0[k] + g[k] * x + ANTI_DENORMAL;
        const float b = p_re[k] * im0[k] + p_im[k] * re0[k];
        re0[k] = a;
        im0[k] = b;
        const float c = p_re[k] * re1[k] - p_im[k] * im1[k] + g[k] * a;
        const float d = p_re[k] * im1[k] + p_im[k] * re1[k] + g[k] * b;
        turn_re[k] += c * re1[k] + d * im1[k];
        turn_im[k] += d * re1[k] - c * im1[k];
        power[k] += c * c + d * d;
        re1[k] = c;
        im1[k] = d;
    }
}

static void finish_frame(MoFeatures *self, float *frame)
{
    float *energy = frame;              // plane 0
    float *moved = frame + MO_BINS;     // plane 1
    float linear[MO_BINS];
    memset(linear, 0, sizeof(linear));

    float loudest = 0.0f;
    for (int k = 0; k < self->bins; k++) {
        const float p = self->power[k] / self->hop;
        if (p > loudest)
            loudest = p;
    }
    const float loudest_db = 10.0f * log10f(loudest + TINY_POWER);
    float reference = self->reference - REFERENCE_FALL_DB_PER_SECOND / MO_FRAME_RATE;
    if (loudest_db > reference)
        reference = loudest_db;
    if (reference < REFERENCE_FLOOR_DB)
        reference = REFERENCE_FLOOR_DB;
    self->reference = reference;

    // below this a filter shows nothing: skipping it saves its logarithm and arctangent
    const float silent = powf(10.0f, (reference - RANGE_DB) / 10.0f);
    const float bins_per_radian = self->bank_rate / (2.0f * PI_F);

    for (int k = 0; k < MO_BINS; k++) {
        float value = 0.0f;
        if (k < self->bins) {
            const float p = self->power[k] / self->hop;
            if (p > silent) {
                value = (10.0f * log10f(p) - reference) / RANGE_DB + 1.0f;
                value = value < 0.0f ? 0.0f : (value > 1.0f ? 1.0f : value);

                // the energy goes to the frequency the filter measures, shared between the two nearest bins
                const float hz = atan2f(self->turn_im[k], self->turn_re[k]) * bins_per_radian;
                if (hz > 1.0f) {
                    const float note = 69.0f + 12.0f * log2f(hz / 440.0f);
                    const float position = (note - MO_FIRST_NOTE) * MO_BINS_PER_SEMITONE;
                    // a filter that measures a frequency far from its own is hearing the skirt of a loud one
                    if (fabsf(position - k) < 4.0f * MO_BINS_PER_SEMITONE && position >= 0.0f && position < MO_BINS - 1) {
                        const int low = (int)position;
                        const float part = position - low;
                        if (p * (1.0f - part) > linear[low])
                            linear[low] = p * (1.0f - part);
                        if (p * part > linear[low + 1])
                            linear[low + 1] = p * part;
                    }
                }
            }
        }
        energy[k] = value;
    }
    for (int k = 0; k < MO_BINS; k++) {
        float value = 0.0f;
        if (linear[k] > silent) {
            value = (10.0f * log10f(linear[k]) - reference) / RANGE_DB + 1.0f;
            value = value < 0.0f ? 0.0f : (value > 1.0f ? 1.0f : value);
        }
        moved[k] = value;
    }

    self->newest = (self->newest + 1) % (MO_RISE_FRAMES + 1);
    if (self->levels <= MO_RISE_FRAMES)
        self->levels++;
    for (int k = 0; k < MO_BINS; k++)
        self->level[self->newest][k] = reference + (energy[k] - 1.0f) * RANGE_DB;

    memset(self->power, 0, sizeof(self->power));
    memset(self->turn_re, 0, sizeof(self->turn_re));
    memset(self->turn_im, 0, sizeof(self->turn_im));
}

void mo_features_rise(const MoFeatures *self, int first, int count, float *rise)
{
    for (int i = 0; i < count; i++) {
        const int centre = MO_BINS_PER_SEMITONE * (first + i - MO_FIRST_NOTE);
        rise[i] = 0.0f;
        for (int bin = centre - 1; bin <= centre + 1; bin++) {
            if (bin < 0 || bin >= MO_BINS)
                continue;
            const float now = self->level[self->newest][bin];
            for (int back = 1; back < self->levels; back++) {
                const int row = (self->newest + MO_RISE_FRAMES + 1 - back) % (MO_RISE_FRAMES + 1);
                if (now - self->level[row][bin] > rise[i])
                    rise[i] = now - self->level[row][bin];
            }
        }
    }
}

// 0 for what would stay in the filters for ever (not a number, infinite). Looked at as bits: with -ffast-math the
// compiler assumes such values do not exist
static inline float usable(float x)
{
    uint32_t bits;
    memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

uint32_t mo_features_process(MoFeatures *self, const float *in, uint32_t samples, float *frame, int *ready)
{
    *ready = 0;
    for (uint32_t i = 0; i < samples; i++) {
        const float x = lowpass_run(self->lowpass, usable(in[i]));
        if (self->phase == 0) {
            bank_run(self, x);
            self->filled++;
        }
        if (++self->phase >= self->factor)
            self->phase = 0;
        if (self->filled >= self->hop) {
            self->filled = 0;
            finish_frame(self, frame);
            *ready = 1;
            return i + 1;
        }
    }
    return samples;
}
