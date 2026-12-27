// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// A prototype, not part of any plugin (fast_octave.py measures it): the octave down of one note at a time, by dividing the
// frequency of the input itself, with no filter bank before it. The detector for one note (single.c) closes a gate when
// the note is not of the range, and can also help the divider.
// With the octave of the plugin too (`bank`), the divider only plays the start of a note, until that one has arrived.
#include "single.h"

#include <math.h>
#include <stdlib.h>

enum { GATE_NONE, GATE_FIRST, GATE_LAST, GATE_SURE };   // open; open until the note is known; as the last note; when it is known

typedef struct {
    float low, high;        // the range, MIDI notes
    int order;              // of the low-pass before the divider: 2 or 4
    float above;            // its cut, in semitones over the top of the range
    float follow;           // and over the note once it is known; 0: it stays at the top
    float hysteresis;       // of the comparator, share of the decaying peak
    float refractory;       // no flip sooner than this share of the period of the note; 0: any time
    int gate;
    float open_ms, close_ms;
    float pick_db;          // GATE_FIRST: a rise by this much is a new note, not known yet; 0: does not look
    int band;               // where the rise is looked for. 0: in the treble (the pick), 1: in the range, after the low-pass
    float hold_ms;          // for this long after it, the answer is not believed if it is still the note of before
    int late;               // samples the detector's answer takes to arrive
    // With `bank`:
    float arrived;          // the bank is there when its level is this share of that of the divider
    float level_ms;         // the time over which the two are compared
    float soonest_ms, latest_ms; // of the change to the bank, after the rise
    float change_ms;        // how long the change takes
} Fast;

typedef struct { float s1, s2; } Svf;

// Second order low-pass that may move while it runs (trapezoidal state variable filter)
static float lowpass(Svf *f, float g, float k, float x)
{
    const float a1 = 1.0f / (1.0f + g * (g + k)), a2 = g * a1, a3 = g * a2;
    const float v3 = x - f->s2, v1 = a1 * f->s1 + a2 * v3, v2 = f->s2 + a2 * f->s1 + a3 * v3;
    f->s1 = 2.0f * v1 - f->s1;
    f->s2 = 2.0f * v2 - f->s2;
    return v2;
}

static float hz(float note) { return 440.0f * powf(2.0f, (note - 69.0f) / 12.0f); }

void fast_octave(double rate, const Fast *p, const float *in, const float *bank, float *out, float *flips, int samples)
{
    MoSingle *detector = mo_single_new(rate, NULL);
    MoSingleEvent events[MO_SINGLE_EVENTS];
    Svf filter[2] = {{0}};
    const float fs = (float)rate, top = hz(p->high + p->above);
    const float smooth = 1.0f - expf(-1.0f / (0.00025f * fs));
    const float opening = 1.0f - expf(-1.0f / (0.001f * p->open_ms * fs)), closing = 1.0f - expf(-1.0f / (0.001f * p->close_ms * fs));
    const float decay = expf(-1.0f / (0.0104f * fs * 2.0f)), moving = 1.0f - expf(-1.0f / (0.003f * fs));
    float cut = top, peak = 0.0f, sign = 1.0f, previous = 0.0f, gate = 0.0f, smoothed = 0.0f;
    int armed = 0, since = 1 << 20, known = 0, fed = 0, steps = 0, taken = 0, due[8], answer[8];
    int open = p->gate == GATE_NONE || p->gate == GATE_FIRST;
    const float quick = 1.0f - expf(-1.0f / (0.001f * fs)), slow = 1.0f - expf(-1.0f / (0.030f * fs));
    const float treble = 1.0f - expf(-2.0f * 3.14159265f * 1500.0f / fs), jump = powf(10.0f, p->pick_db / 20.0f);
    const int hold = (int)(0.001f * p->hold_ms * fs);
    float under = 0.0f, burst = 0.0f, usual = 0.0f;
    const float compare = 1.0f - expf(-1.0f / (0.001f * p->level_ms * fs)), change = bank ? 1000.0f / (p->change_ms * fs) : 0.0f;
    float lead = 0.0f, turned = 1.0f, power = 0.0f, bank_power = 0.0f, both = 0.0f, alike = 0.0f;
    int leading = 0;
    int picked = 1 << 20, before = 0, ready = 1;
    for (int n = 0; n < samples; n++) {
        if (n >= fed) {     // the detector hears what has come in; its answer counts `late` samples after the step
            int count;
            fed += (int)mo_single_process(detector, in + n, (uint32_t)(samples - n), events, &count);
            due[steps & 7] = fed + p->late;     // the step ends at `fed`
            answer[steps++ & 7] = mo_single_likely(detector);
        }
        if (taken < steps && n >= due[taken & 7]) {
            known = answer[taken++ & 7];
            if (picked < hold && known == before)
                known = 0;
            const int inside = known >= p->low && known <= p->high;
            if (p->gate == GATE_FIRST)
                open = !known || inside;
            else if (p->gate == GATE_LAST)
                open = known ? inside : open;
            else if (p->gate == GATE_SURE)
                open = inside;
        }
        const float wanted = p->follow > 0.0f && known ? fminf(hz((float)known + p->follow), top) : top;
        cut += moving * (wanted - cut);
        const float g = tanf(3.14159265f * cut / fs);
        float x = in[n] + 1e-15f;
        if (p->order == 4)
            x = lowpass(&filter[1], g, 1.8477591f, lowpass(&filter[0], g, 0.76536686f, x));
        else
            x = lowpass(&filter[0], g, 1.4142136f, x);

        under += treble * (in[n] - under);
        const float high = fabsf(p->band ? x : in[n] - under);
        burst += quick * (high - burst);
        usual += slow * (high - usual);
        if (picked < 1 << 20)
            picked++;
        if (burst < 1.2f * usual)
            ready = 1;
        if (p->gate == GATE_FIRST && p->pick_db > 0.0f && ready && burst > jump * usual + 0.0005f) {
            ready = 0;
            picked = 0;
            before = known;
            known = 0;
            open = leading = 1;
        }

        const float level = fabsf(x);
        peak = level > peak ? level : peak * decay;
        if (x < -fmaxf(p->hysteresis * peak, 0.0005f))
            armed = 1;
        since++;
        flips[n] = 0.0f;
        if (armed && x >= 0.0f && previous < 0.0f
            && !(p->refractory > 0.0f && known && (float)since < p->refractory * fs / hz((float)known))) {
            armed = 0;
            sign = -sign;
            since = 0;
            flips[n] = 1.0f;
        }
        previous = x;
        gate += (open ? opening : closing) * ((float)open - gate);
        smoothed += smooth * (1.18f * x * sign - smoothed);
        if (!bank) {
            out[n] = smoothed * gate;
            continue;
        }
        const float b = bank[n];
        power += compare * (smoothed * smoothed - power);
        bank_power += compare * (b * b - bank_power);
        both += compare * (smoothed * b - both);
        if (leading && (!open || picked > (int)(0.001f * p->latest_ms * fs)
                        || (picked > (int)(0.001f * p->soonest_ms * fs) && bank_power > p->arrived * p->arrived * power))) {
            leading = 0;
            // An octave down is as right upside down: the bank comes in the way round that adds to the divider
            const float likeness = both / sqrtf(power * bank_power + 1e-20f);
            if (lead > 0.99f)
                turned = likeness < 0.0f ? -1.0f : 1.0f;
            alike = open ? fmaxf(likeness * turned, 0.0f) : 1.0f;
        }
        if (leading)
            lead += opening * (1.0f - lead);
        else
            lead = fmaxf(lead - (open ? change : 1000.0f / (p->close_ms * fs)), 0.0f);
        const float rest = 1.0f - lead;
        const float sum = lead * lead + rest * rest + 2.0f * lead * rest * (leading ? 1.0f : alike);
        out[n] = (lead * smoothed + rest * turned * b) / sqrtf(sum);
        flips[n] = lead;
    }
    mo_single_free(detector);
}
