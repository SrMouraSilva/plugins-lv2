// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "divider.h"

#include <math.h>
#include <string.h>

// The cut of the low-pass, in semitones from the top of the range
#define CUT_ABOVE -2.0f
// The comparator arms at this share of the decaying peak, and over -66 dBFS
#define HYSTERESIS 0.5f
#define FLOOR 0.0005f
// No turn sooner than this share of the period of the note
#define REFRACTORY 0.8f
// A rise: the level of the last ms this many times that of the last 30 ms (9 dB)
#define RISE 2.82f
#define RISE_AGAIN 1.2f
// For so long after a rise the detector is not believed if it still says the note of before
#define HOLD_MS 25.0f
// The bank is there when it has this share of the level, never sooner nor later than these times after the rise
#define ARRIVED 0.5f
#define SOONEST_MS 10.0f
#define LATEST_MS 80.0f
#define CHANGE_MS 10.0f
#define CLOSE_MS 5.0f
// How alike the two are when they cross: they are 10 to 40 degrees apart
#define ALIKE 0.9f
// The turned sound holds 85 % of its level at half the frequency
#define TURNED_LEVEL 1.18f
#define LONG_AGO (1 << 24)
#define ANTI_DENORMAL 1e-15f

static float hz(float note)
{
    return 440.0f * powf(2.0f, (note - 69.0f) / 12.0f);
}

static float one_pole(float ms, float rate)
{
    return 1.0f - expf(-1000.0f / (ms * rate));
}

void divider_init(Divider *self, float rate)
{
    memset(self, 0, sizeof(*self));
    self->rate = rate;
    self->smooth = one_pole(0.25f, rate);
    self->opening = one_pole(1.0f, rate);
    self->closing = one_pole(CLOSE_MS, rate);
    self->quick = one_pole(1.0f, rate);
    self->slow = one_pole(30.0f, rate);
    self->compare = one_pole(10.0f, rate);
    self->level = one_pole(5.0f, rate);
    self->decay = expf(-1000.0f / (20.8f * rate));
    self->change = 1000.0f / (CHANGE_MS * rate);
    divider_reset(self);
}

void divider_reset(Divider *self)
{
    memset(self->section, 0, sizeof(self->section));
    memset(self->voice, 0, sizeof(self->voice));
    for (int i = 0; i < 2; i++)
        self->voice[i].sign = self->voice[i].bank_sign = 1.0f;
    self->low = self->high = 0.0f;
    self->note = self->before = 0;
    self->makeup = self->makeup_now = 1.0f;
    self->peak = self->previous = 0.0f;
    self->armed = self->second_armed = false;
    self->since = self->picked = LONG_AGO;
    self->soonest = 0;
    self->burst = self->usual = self->gate = 0.0f;
    self->ready = self->open = true;
}

void divider_set(Divider *self, float low, float high, int note)
{
    if (low > high) {
        const float other = low;
        low = high;
        high = other;
    }
    const bool moved = low != self->low || high != self->high;
    if (moved) {
        static const float damping[2] = {0.76536686f, 1.8477591f}; // Butterworth, order 4
        self->low = low;
        self->high = high;
        self->cut = fminf(hz(high + CUT_ABOVE), 0.4f * self->rate);
        self->g = tanf(3.14159265f * self->cut / self->rate);
        for (int i = 0; i < 2; i++) {
            self->a1[i] = 1.0f / (1.0f + self->g * (self->g + damping[i]));
            self->a2[i] = self->g * self->a1[i];
            self->a3[i] = self->g * self->a2[i];
        }
    }
    if (moved || note != self->note) {
        self->note = note;
        self->soonest = note ? (int)(REFRACTORY * self->rate / hz((float)note)) : 0;
        if (note >= low && note <= high) {
            const float w = hz((float)note) / self->cut, w2 = w * w;
            self->makeup = sqrtf(1.0f + w2 * w2 * w2 * w2); // what the low-pass takes from it
        } else if (note) {
            self->makeup = 1.0f;
        }
    }
}

static float lowpass(Divider *self, float x)
{
    for (int i = 0; i < 2; i++) { // trapezoidal state variable filters
        DividerSection *s = &self->section[i];
        const float v3 = x - s->s2;
        const float v1 = self->a1[i] * s->s1 + self->a2[i] * v3;
        const float v2 = s->s2 + self->a2[i] * s->s1 + self->a3[i] * v3;
        s->s1 = 2.0f * v1 - s->s1;
        s->s2 = 2.0f * v2 - s->s2;
        x = v2;
    }
    return x;
}

// Whether the sound inside the range starts, from its level alone; and whether the gate is open
static void listen(Divider *self, float x)
{
    const float level = fabsf(x);
    self->burst += self->quick * (level - self->burst);
    self->usual += self->slow * (level - self->usual);
    if (self->picked < LONG_AGO)
        self->picked++;
    if (self->burst < RISE_AGAIN * self->usual)
        self->ready = true;
    if (self->ready && self->burst > RISE * self->usual + FLOOR) {
        self->ready = false;
        self->picked = 0;
        self->before = self->note;
        for (int i = 0; i < 2; i++)
            self->voice[i].leading = true;
    }
    const bool old = self->picked < (int)(0.001f * HOLD_MS * self->rate) && self->note == self->before;
    self->open = !self->note || old || ((float)self->note >= self->low && (float)self->note <= self->high);
}

// `peak`: at this sample the octave is at its peak, the one its sign says: the moment to see which way round the bank is
static float mix(Divider *self, DividerVoice *v, DividerUse use, float turned, float bank, bool peak)
{
    v->smooth += self->smooth * (turned - v->smooth);
    if (use == DIVIDER_WHOLE) {
        v->lead = 1.0f;
        v->leading = false;
        return v->smooth * self->gate;
    }
    v->power += self->compare * (v->smooth * v->smooth - v->power);
    v->bank_power += self->compare * (bank * bank - v->bank_power);
    const float since = (float)self->picked * 1000.0f / self->rate;
    const bool arrived = since > SOONEST_MS && v->bank_power > ARRIVED * ARRIVED * v->power;
    if (v->leading && (!self->open || since > LATEST_MS || (arrived && peak))) {
        v->leading = false;
        // an octave down is as right upside down: the bank comes in the way round that adds to the divider
        if (peak && v->lead > 0.99f)
            v->bank_sign = bank * v->sign < 0.0f ? -1.0f : 1.0f;
    }
    if (v->leading)
        v->lead += self->opening * (1.0f - v->lead);
    else
        v->lead = fmaxf(v->lead - (self->open ? self->change : self->change * CHANGE_MS / CLOSE_MS), 0.0f);
    const float rest = 1.0f - v->lead;
    const float sum = v->lead * v->lead + rest * rest + 2.0f * v->lead * rest * (v->leading || !self->open ? 1.0f : ALIKE);
    return (v->lead * v->smooth + rest * v->bank_sign * bank) / sqrtf(sum);
}

void divider_run(Divider *self, DividerUse use, float x, float *bank1, float *bank2)
{
    x = lowpass(self, x + ANTI_DENORMAL);
    listen(self, x);
    self->gate += (self->open ? self->opening : self->closing) * ((self->open ? 1.0f : 0.0f) - self->gate);
    self->makeup_now += self->level * (self->makeup - self->makeup_now);

    const float level = fabsf(x);
    self->peak = level > self->peak ? level : self->peak * self->decay + ANTI_DENORMAL;
    const float threshold = fmaxf(HYSTERESIS * self->peak, FLOOR);
    DividerVoice *one = &self->voice[0], *two = &self->voice[1];
    bool turned = false, turned_twice = false;
    if (x < -threshold)
        self->armed = true;
    if (self->since < LONG_AGO)
        self->since++;
    if (self->armed && x >= 0.0f && self->previous < 0.0f && self->since >= self->soonest) {
        self->armed = false;
        self->since = 0;
        one->sign = -one->sign;
        turned = true;
    }
    // The second octave divides the first one, which goes up through zero where the input goes down, every other time
    if (one->sign < 0.0f && x > threshold)
        self->second_armed = true;
    if (self->second_armed && x < 0.0f) {
        self->second_armed = false;
        if (one->sign < 0.0f) {
            two->sign = -two->sign;
            turned_twice = true;
        }
    }
    self->previous = x;
    const float once = TURNED_LEVEL * self->makeup_now * x * one->sign;
    *bank1 = mix(self, one, use, once, *bank1, turned);
    *bank2 = mix(self, two, use, TURNED_LEVEL * once * two->sign, *bank2, turned_twice);
}
