// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "octaver-dsp.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "note-filter.h"

#define PI_F 3.14159265358979f
// The rate the bank of filters runs at is the sample rate divided by a whole number, as close to this as possible
#define BANK_RATE 9600.0
// Samples of the bank between two decisions on what is heard (about 1.7 ms)
#define CONTROL_SAMPLES 16
// From one way of separating the range to the other
#define HEAVY_FADE_MS 20.0f
// Decisions between two updates of the filters of the range at its own pitch (5 ms)
#define RANGE_DECISIONS 3
#define MAX_STAGES 3
#define LOWPASS_SECTIONS 4
// Kept out of the recursive filters: very small numbers are very slow on some processors
#define ANTI_DENORMAL 1e-18f
// The gain below which a band is no longer heard
#define FADED 0.001f
// Added to a magnitude before dividing by it (-300 dB). Its square must still be a normal number: with -ffast-math, GCC
// makes the processor take smaller ones as zero, and a division of zero by zero would follow
#define TINY 1e-15f
// The input kept for the rest of the range: a power of two, enough up to 192 kHz
#define PAST 2048

typedef struct {
    float b0, b1, b2, a1, a2;
    float s1, s2;
} Biquad;

struct Octaver {
    OctaverTuning tuning;
    double sample_rate;
    float bank_rate;
    int factor;                          // sample_rate / bank_rate
    int phase;                           // input samples since the last sample of the bank
    int control;                         // samples of the bank since the last decision
    int bands;
    int first;                           // the bands from first to last - 1 are computed: those that can reach the range
    int last;

    Biquad decimator[LOWPASS_SECTIONS];
    Biquad interpolator[LOWPASS_SECTIONS];
    Biquad range_interpolator[LOWPASS_SECTIONS];
    bool with_range;
    NoteFilter *range_filter;            // the filters of the heavy way. NULL: the range at its own pitch is not wanted
    int range_wait;                      // decisions until the next update of it
    bool range_light, range_heavy;       // which of the two ways to the range are computed: both while one turns into the other
    float heavy_mix;                     // 0: the light way is heard, 1: the filters
    // What is left of the input without the range
    Biquad rest_interpolator[LOWPASS_SECTIONS];
    bool with_rest;
    float filtered;                      // what the filters of the heavy way give, of the last sample of the bank
    int rest_delay;                      // samples from the input to it, once it is back at the sample rate
    float past[PAST];
    unsigned past_at;
    float range_sample;                  // the selected bands at their own pitch, of the last sample of the bank

    // The bank: one array per value, so the compiler can compute several bands at once
    float centre[OCTAVER_MAX_BANDS];
    float spacing[OCTAVER_MAX_BANDS];
    float pole_re[OCTAVER_MAX_BANDS];
    float pole_im[OCTAVER_MAX_BANDS];
    float input_gain[OCTAVER_MAX_BANDS];
    float state_re[MAX_STAGES][OCTAVER_MAX_BANDS];
    float state_im[MAX_STAGES][OCTAVER_MAX_BANDS];
    float y_re[OCTAVER_MAX_BANDS];       // output of the bank
    float y_im[OCTAVER_MAX_BANDS];
    float half_re[OCTAVER_MAX_BANDS];    // one octave down
    float half_im[OCTAVER_MAX_BANDS];
    float quarter_re[OCTAVER_MAX_BANDS]; // two octaves down
    float quarter_im[OCTAVER_MAX_BANDS];
    float sign1[OCTAVER_MAX_BANDS];
    float sign2[OCTAVER_MAX_BANDS];

    // Averages of what each band passes
    float turn_re[OCTAVER_MAX_BANDS];    // y * conj(previous y): its angle is the frequency
    float turn_im[OCTAVER_MAX_BANDS];
    float power[OCTAVER_MAX_BANDS];
    float sum_re[OCTAVER_MAX_BANDS];     // the same, being added up until the next decision
    float sum_im[OCTAVER_MAX_BANDS];
    float sum_power[OCTAVER_MAX_BANDS];
    float coherence1[OCTAVER_MAX_BANDS]; // do the octaves of band k and k - 1 add up or cancel?
    float coherence2[OCTAVER_MAX_BANDS];
    float frequency[OCTAVER_MAX_BANDS];

    float gain[OCTAVER_MAX_BANDS];       // how much of each band is heard now
    float gain_step[OCTAVER_MAX_BANDS];
    float range_gain[OCTAVER_MAX_BANDS]; // and in the range at its own pitch, which has the harmonics too
    float range_step[OCTAVER_MAX_BANDS];
    float rule[OCTAVER_MAX_BANDS];       // how much of it should be, from its frequency alone
    float turn_back_re[OCTAVER_MAX_BANDS]; // undoes the phase of the band for the octave above
    float turn_back_im[OCTAVER_MAX_BANDS];
    float in_step_re[OCTAVER_MAX_BANDS];   // and for the range at its own pitch
    float in_step_im[OCTAVER_MAX_BANDS];

    float estimate_coefficient;
    float attack_coefficient;
    float release_coefficient;
    float level1;                        // brings the sum of the bands to the level of the input
    float level2;
    float level_up;
    float level_direct;

    // "Lowest note": the note that is being followed
    float lowest_hz;                     // 0: none
    float candidate_hz;
    int candidate_blocks;
    int missing_blocks;

    // For one note at a time (divider.h)
    Divider quick;
    DividerUse quick_use;                // as it is computed: until it has faded out after it is left
    float quick_mix;                     // 0: the bank is heard, 1: it

    // Frequency divider of `vintage`
    float divider_envelope;
    bool divider_armed;
    float divider1;
    float divider2;
    float divider_smooth1;
    float divider_smooth2;
    float divider_coefficient;
    float mix_coefficient;

    float voice[3];                      // gains of the voices, ramped
    float vintage_mix;                   // 0: filter bank, 1: frequency divider
    bool with_down2;
    bool with_up;
    float previous_output;
};

OctaverTuning octaver_default_tuning(void)
{
    OctaverTuning tuning = {
        .low_hz = 29.0f,
        .high_hz = 1400.0f,
        .spacing_min_hz = 5.0f,
        .spacing_ratio = 0.030f,
        .bandwidth_min_hz = 10.0f,
        .bandwidth_ratio = 0.070f,
        .stages = 2,
        .estimate_ms = 12.0f,
        .gain_attack_ms = 2.0f,
        .gain_release_ms = 15.0f,
        .own_width = 3.0f,
        .edge_inside = 0.30f,
        .edge_outside = 0.60f,
        .lowest_floor_db = -22.0f,
        .gate_db = -62.0f,
        .align_signs = true,
    };
    return tuning;
}

// -------------------------------------------------------------------------------------------------------------------
// Filters

// An 8th order Butterworth low-pass, as four biquads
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

// How late it is at low frequencies, in samples: that of each section, 1 - (a1 + 2 a2) / (1 + a1 + a2)
static double lowpass_delay(const Biquad *sections)
{
    double delay = 0.0;
    for (int i = 0; i < LOWPASS_SECTIONS; i++) {
        const double a1 = sections[i].a1, a2 = sections[i].a2;
        delay += 1.0 - (a1 + 2.0 * a2) / (1.0 + a1 + a2);
    }
    return delay;
}

static float coefficient(float milliseconds, float rate)
{
    return milliseconds <= 0.0f ? 1.0f : 1.0f - expf(-1000.0f / (milliseconds * rate));
}

static float clamp01(float x)
{
    return x < 0.0f ? 0.0f : (x > 1.0f ? 1.0f : x);
}

static float note_of(float hz)
{
    return 69.0f + 12.0f * log2f(hz / 440.0f);
}

// The response of band k to a sinusoid, as magnitude and angle
static void band_response(const Octaver *self, int k, float hz, float *magnitude, float *angle)
{
    const float w = 2.0f * PI_F * hz / self->bank_rate;
    // 1 - p * e^(-jw)
    const float re = 1.0f - (self->pole_re[k] * cosf(w) + self->pole_im[k] * sinf(w));
    const float im = -(self->pole_im[k] * cosf(w) - self->pole_re[k] * sinf(w));
    const float one = self->input_gain[k] / sqrtf(re * re + im * im);
    *magnitude = powf(one, (float)self->tuning.stages);
    *angle = -atan2f(im, re) * (float)self->tuning.stages;
}

static float own_weight(const Octaver *self, float width, int k, float hz)
{
    const float distance = fabsf(hz - self->centre[k]) / self->spacing[k];
    return clamp01((width - distance) / (0.5f * width));
}

// The level of a sinusoid after the sum of the bands, its phase multiplied by `scale`, averaged over the range of a guitar
static float sum_level(const Octaver *self, float width, float scale)
{
    float total = 0.0f;
    int count = 0;
    for (float hz = 70.0f; hz < 700.0f; hz *= 1.0293f, count++) {
        float re = 0.0f, im = 0.0f;
        for (int k = 0; k < self->bands; k++) {
            const float weight = own_weight(self, width, k, hz);
            if (weight <= 0.0f)
                continue;
            float magnitude, angle;
            band_response(self, k, hz, &magnitude, &angle);
            re += weight * magnitude * cosf(scale * angle);
            im += weight * magnitude * sinf(scale * angle);
        }
        total += sqrtf(re * re + im * im);
    }
    return total / count;
}

static void bank_design(Octaver *self)
{
    const OctaverTuning *t = &self->tuning;
    // In series, each filter has to be wider for the whole to have the width asked for
    const float widening = 1.0f / sqrtf(powf(2.0f, 1.0f / t->stages) - 1.0f);

    float hz = t->low_hz;
    int k = 0;
    while (hz <= t->high_hz && k < OCTAVER_MAX_BANDS) {
        const float spacing = fmaxf(t->spacing_min_hz, t->spacing_ratio * hz);
        const float width = fmaxf(t->bandwidth_min_hz, t->bandwidth_ratio * hz);
        const float radius = expf(-PI_F * width * widening / self->bank_rate);
        const float w = 2.0f * PI_F * hz / self->bank_rate;

        self->centre[k] = hz;
        self->spacing[k] = spacing;
        self->pole_re[k] = radius * cosf(w);
        self->pole_im[k] = radius * sinf(w);
        self->input_gain[k] = 1.0f - radius;
        hz += spacing;
        k++;
    }
    self->bands = k;

    // The bank passes only the positive frequencies (a complex signal of half the amplitude): the factor 2 brings it back
    const float width = self->tuning.own_width;
    self->level1 = 2.0f / sum_level(self, width, 0.5f);
    self->level2 = 2.0f / sum_level(self, width, 0.25f);
    self->level_up = 2.0f / sum_level(self, width, 0.0f); // all in step
    self->level_direct = 2.0f / sum_level(self, width, 1.0f);
}

// -------------------------------------------------------------------------------------------------------------------

void octaver_reset(Octaver *self)
{
    for (int i = 0; i < LOWPASS_SECTIONS; i++) {
        self->decimator[i].s1 = self->decimator[i].s2 = 0.0f;
        self->interpolator[i].s1 = self->interpolator[i].s2 = 0.0f;
        self->range_interpolator[i].s1 = self->range_interpolator[i].s2 = 0.0f;
        self->rest_interpolator[i].s1 = self->rest_interpolator[i].s2 = 0.0f;
    }
    memset(self->past, 0, sizeof(self->past));
    self->past_at = 0;
    self->with_rest = false;
    self->filtered = 0.0f;
    self->range_sample = 0.0f;
    self->range_wait = 0;
    self->range_light = self->range_heavy = false;
    self->heavy_mix = 0.0f;
    if (self->range_filter)
        note_filter_reset(self->range_filter);
    memset(self->state_re, 0, sizeof(self->state_re));
    memset(self->state_im, 0, sizeof(self->state_im));
#define CLEAR(field) memset(self->field, 0, sizeof(self->field))
    CLEAR(y_re); CLEAR(y_im); CLEAR(half_re); CLEAR(half_im); CLEAR(quarter_re); CLEAR(quarter_im);
    CLEAR(turn_re); CLEAR(turn_im); CLEAR(power); CLEAR(sum_re); CLEAR(sum_im); CLEAR(sum_power);
    CLEAR(coherence1); CLEAR(coherence2); CLEAR(gain); CLEAR(gain_step); CLEAR(turn_back_re); CLEAR(turn_back_im);
    CLEAR(range_gain); CLEAR(range_step); CLEAR(rule);
    CLEAR(in_step_re); CLEAR(in_step_im);
#undef CLEAR
    for (int k = 0; k < OCTAVER_MAX_BANDS; k++) {
        self->sign1[k] = self->sign2[k] = 1.0f;
        self->frequency[k] = k < self->bands ? self->centre[k] : 0.0f;
    }
    self->phase = 0;
    self->control = 0;
    self->lowest_hz = self->candidate_hz = 0.0f;
    self->candidate_blocks = self->missing_blocks = 0;
    self->divider_envelope = 0.0f;
    self->divider_armed = false;
    self->divider1 = self->divider2 = 1.0f;
    self->divider_smooth1 = self->divider_smooth2 = 0.0f;
    self->voice[0] = self->voice[1] = self->voice[2] = 0.0f;
    self->previous_output = 0.0f;
    self->vintage_mix = 0.0f;
    self->first = self->last = 0;
    self->quick_use = DIVIDER_OFF;
    self->quick_mix = 0.0f;
    divider_reset(&self->quick);
}

Octaver *octaver_new(double sample_rate, const OctaverTuning *tuning)
{
    Octaver *self = calloc(1, sizeof(Octaver));
    if (!self)
        return NULL;
    self->tuning = tuning ? *tuning : octaver_default_tuning();
    if (self->tuning.stages < 1)
        self->tuning.stages = 1;
    if (self->tuning.stages > MAX_STAGES)
        self->tuning.stages = MAX_STAGES;
    self->sample_rate = sample_rate;
    self->factor = (int)floor(sample_rate / BANK_RATE + 0.5);
    if (self->factor < 1)
        self->factor = 1;
    self->bank_rate = (float)(sample_rate / self->factor);

    // The input keeps the range of the bank; the output keeps up to the octave above of the notes of a guitar
    lowpass_design(self->decimator, fminf(1900.0f, 0.4f * self->bank_rate), (float)sample_rate);
    lowpass_design(self->interpolator, fminf(3200.0f, 0.4f * self->bank_rate), (float)sample_rate);
    lowpass_design(self->range_interpolator, fminf(3200.0f, 0.4f * self->bank_rate), (float)sample_rate);
    lowpass_design(self->rest_interpolator, fminf(3200.0f, 0.4f * self->bank_rate), (float)sample_rate);
    self->rest_delay = (int)(note_filter_delay() * sample_rate + lowpass_delay(self->decimator)
                             + lowpass_delay(self->rest_interpolator) + 0.5);
    if (self->rest_delay > PAST - 1)
        self->rest_delay = PAST - 1;

    bank_design(self);

    const float control_rate = self->bank_rate / CONTROL_SAMPLES;
    self->estimate_coefficient = coefficient(self->tuning.estimate_ms, control_rate);
    self->attack_coefficient = coefficient(self->tuning.gain_attack_ms, control_rate);
    self->release_coefficient = coefficient(self->tuning.gain_release_ms, control_rate);
    self->divider_coefficient = coefficient(0.25f, self->bank_rate);
    self->mix_coefficient = coefficient(5.0f, self->bank_rate);
    divider_init(&self->quick, self->bank_rate);

    octaver_reset(self);
    return self;
}

bool octaver_with_range(Octaver *self)
{
    if (!self->range_filter)
        self->range_filter = note_filter_new(self->bank_rate, self->bands, self->tuning.stages, self->centre, self->pole_re,
                                             self->pole_im, self->input_gain);
    return self->range_filter != NULL;
}

void octaver_free(Octaver *self)
{
    if (!self)
        return;
    note_filter_free(self->range_filter);
    free(self);
}

int octaver_lowest_note(const Octaver *self)
{
    return self->lowest_hz > 0.0f ? (int)floorf(note_of(self->lowest_hz) + 0.5f) : 0;
}

// -------------------------------------------------------------------------------------------------------------------
// The decisions, once every CONTROL_SAMPLES samples of the bank

// 1 inside the notes of the range, 0 outside, with a soft edge
static float range_weight(const Octaver *self, const OctaverSettings *settings, float note)
{
    const float inside = self->tuning.edge_inside;
    const float edge = fmaxf(self->tuning.edge_outside - inside, 0.01f);
    const float low = fminf(settings->range_low, settings->range_high);
    const float high = fmaxf(settings->range_low, settings->range_high);
    return clamp01((note - (low - self->tuning.edge_outside)) / edge)
         * clamp01(((high + self->tuning.edge_outside) - note) / edge);
}

// Semitones from a note to its harmonics 1 to 8
static const float HARMONIC[8] = {0.0f, 12.0f, 19.02f, 24.0f, 27.86f, 31.02f, 33.69f, 36.0f};
#define OWN_HARMONICS 8
// A partial this close to where a note puts it, in semitones, is taken as that note's
#define NOTE_NEAR 0.7f
#define HARMONIC_NEAR 0.35f

// The sounding notes, those of the range apart from the others
typedef struct {
    uint8_t inside[32], outside[32];
    int insides, outsides;
} NoteLists;

static void list_notes(const Octaver *self, const OctaverSettings *settings, const uint8_t *notes, NoteLists *lists)
{
    lists->insides = lists->outsides = 0;
    for (int note = 0; note < 128; note++) {
        if (!notes[note])
            continue;
        bool inside = range_weight(self, settings, (float)note) >= 1.0f;
        // "lowest note only": the other notes of the range count as the rest
        if (inside && settings->lowest_only)
            inside = self->lowest_hz > 0.0f && fabsf(note - note_of(self->lowest_hz)) < 1.0f;
        if (inside) {
            if (lists->insides < 32)
                lists->inside[lists->insides++] = (uint8_t)note;
        } else if (lists->outsides < 32) {
            lists->outside[lists->outsides++] = (uint8_t)note;
        }
    }
}

// Whether one of the notes has a harmonic from `first` to `last` at this pitch
static bool carries(const uint8_t *notes, int count, float note, int first, int last, float near)
{
    for (int i = 0; i < count; i++)
        for (int h = first; h <= last; h++)
            if (fabsf(note - notes[i] - HARMONIC[h - 1]) < near)
                return true;
    return false;
}

// What the notes change in the weight a band got from its frequency alone (`weight`; `own` is how much the partial it
// passes is the band's own)
static float note_weight(const NoteLists *lists, float note, float own, float weight, float harmonics)
{
    if (carries(lists->inside, lists->insides, note, 1, 1, NOTE_NEAR))
        return weight;                       // a note of the range is there: nothing to doubt
    const bool harmonic = carries(lists->inside, lists->insides, note, 2, OWN_HARMONICS, HARMONIC_NEAR);
    if (carries(lists->outside, lists->outsides, note, 1, 8, HARMONIC_NEAR))
        return 0.0f;                         // it belongs to a note outside the range (shared harmonics are left out)
    if (harmonic)
        return fmaxf(weight, own * clamp01(harmonics));
    return weight;                           // no note explains it: the detector may have missed one
}

typedef struct {
    const Octaver *self;
    const OctaverSettings *settings;
} Keeper;

// How much of a partial of a note of the range is heard in the range at its own pitch
static float keep_partial(const void *context, float note)
{
    const Keeper *keeper = context;
    const float harmonics = clamp01(keeper->settings->harmonics);
    if (keeper->settings->lowest_only) // (in the range, but it may be another note that is not the lowest)
        return fabsf(note - note_of(keeper->self->lowest_hz + 1e-3f)) < 1.0f ? 1.0f : harmonics;
    return fmaxf(range_weight(keeper->self, keeper->settings, note), harmonics);
}

// Whether a note is where a harmonic of a lower one of the list is. The detector takes one for the other at first, and the
// filter would give it a part of the harmonic that is not its own
static bool is_harmonic(const uint8_t *listed, int note)
{
    static const int distance[] = {12, 19, 24, 28, 31, 34, 36};
    for (size_t i = 0; i < sizeof(distance) / sizeof(distance[0]); i++)
        if (note >= distance[i] && listed[note - distance[i]])
            return true;
    return false;
}

static void update_range(Octaver *self, const OctaverSettings *settings)
{
    NoteFilterNote notes[NOTE_FILTER_NOTES];
    int count = 0;
    if (settings->notes) {
        NoteLists lists;
        uint8_t believed[128];
        for (int note = 0; note < 128; note++)
            believed[note] = settings->notes->likely[note]
                && (settings->notes->sounding[note] || !is_harmonic(settings->notes->likely, note));
        list_notes(self, settings, believed, &lists);
        for (int i = 0; i < lists.insides && count < NOTE_FILTER_NOTES; i++)
            notes[count++] = (NoteFilterNote){lists.inside[i], true};
        for (int i = 0; i < lists.outsides && count < NOTE_FILTER_NOTES; i++)
            notes[count++] = (NoteFilterNote){lists.outside[i], false};
    }
    const Keeper keeper = {self, settings};
    note_filter_update(self->range_filter, self->first, self->last, self->power, self->rule, notes, count, keep_partial,
                       &keeper, RANGE_DECISIONS * CONTROL_SAMPLES);
}

// Everything a band remembers, forgotten
static void band_clear(Octaver *self, int k)
{
    for (int stage = 0; stage < MAX_STAGES; stage++)
        self->state_re[stage][k] = self->state_im[stage][k] = 0.0f;
    self->y_re[k] = self->y_im[k] = 0.0f;
    self->half_re[k] = self->half_im[k] = self->quarter_re[k] = self->quarter_im[k] = 0.0f;
    self->turn_re[k] = self->turn_im[k] = self->power[k] = 0.0f;
    self->sum_re[k] = self->sum_im[k] = self->sum_power[k] = 0.0f;
    self->coherence1[k] = self->coherence2[k] = 0.0f;
    self->gain[k] = self->gain_step[k] = self->turn_back_re[k] = self->turn_back_im[k] = 0.0f;
    self->in_step_re[k] = self->in_step_im[k] = 0.0f;
    self->range_gain[k] = self->range_step[k] = 0.0f;
    self->rule[k] = 0.0f;
    if (self->range_heavy)
        note_filter_clear_band(self->range_filter, k);
    self->sign1[k] = self->sign2[k] = 1.0f;
    self->frequency[k] = self->centre[k];
}

static bool still_heard(const Octaver *self, int k)
{
    return self->gain[k] > FADED || self->range_gain[k] > FADED
        || (self->range_heavy && note_filter_hears(self->range_filter, k));
}

// Only the bands around the range are computed: the others could never be heard
static void choose_bands(Octaver *self, const OctaverSettings *settings)
{
    const float low = fminf(settings->range_low, settings->range_high) - 1.0f;
    // with the harmonics of the notes of the range, up to the eighth of the highest (36 semitones above)
    const float reach = self->with_range && settings->notes && settings->harmonics > 0.0f ? 36.5f : 1.0f;
    const float high = fmaxf(settings->range_low, settings->range_high) + reach;
    const float low_hz = 440.0f * powf(2.0f, (low - 69.0f) / 12.0f);
    const float high_hz = 440.0f * powf(2.0f, (high - 69.0f) / 12.0f);
    // the reach of a band, and two more for the search of the peaks
    const float margin = self->tuning.own_width + 2.0f;

    int first = 0;
    while (first < self->bands && self->centre[first] + margin * self->spacing[first] < low_hz)
        first++;
    int last = self->bands;
    while (last > first && self->centre[last - 1] - margin * self->spacing[last - 1] > high_hz)
        last--;

    // A band that can still be heard stays until it has faded out: when the range jumps, as with a preset, dropping it at
    // once would click
    if (self->last > self->first) {
        for (int k = self->first; k < first && k < self->last; k++)
            if (still_heard(self, k)) {
                first = k;
                break;
            }
        for (int k = self->last - 1; k >= last && k >= self->first; k--)
            if (still_heard(self, k)) {
                last = k + 1;
                break;
            }
    }

    for (int k = first; k < last; k++)
        if (k < self->first || k >= self->last)
            band_clear(self, k);
    self->first = first;
    self->last = last;
}

// Follows the lowest note of the range: the first peak of the spectrum that is loud enough and holds a steady frequency
static void follow_lowest(Octaver *self, const OctaverSettings *settings)
{
    float loudest = 0.0f;
    for (int k = self->first; k < self->last; k++)
        if (self->power[k] > loudest)
            loudest = self->power[k];

    // (the power of a band is that of half the signal: -6 dB)
    const float gate = 0.25f * powf(10.0f, self->tuning.gate_db / 10.0f);
    const float floor_power = fmaxf(loudest * powf(10.0f, self->tuning.lowest_floor_db / 10.0f), gate);

    float found = 0.0f;
    bool still_there = false;
    for (int k = self->first + 2; k < self->last - 2; k++) {
        const float p = self->power[k];
        if (p < floor_power || p < self->power[k - 1] || p < self->power[k + 1]
            || p < self->power[k - 2] || p < self->power[k + 2])
            continue;
        const float hz = self->frequency[k];
        if (fabsf(hz - self->centre[k]) > 1.5f * self->spacing[k])
            continue;
        if (range_weight(self, settings, note_of(hz)) <= 0.0f)
            continue;
        if (found == 0.0f)
            found = hz;
        if (self->lowest_hz > 0.0f && fabsf(12.0f * log2f(hz / self->lowest_hz)) < 0.7f) {
            still_there = true;
            // follows bends and vibrato
            self->lowest_hz += 0.3f * (hz - self->lowest_hz);
        }
    }

    // A lower note is taken after a few milliseconds; a higher one only after the one being followed is gone for longer
    const bool lower = found > 0.0f && (self->lowest_hz == 0.0f || 12.0f * log2f(found / self->lowest_hz) < -0.7f);
    self->missing_blocks = still_there ? 0 : self->missing_blocks + 1;
    const bool gone = self->lowest_hz > 0.0f && self->missing_blocks > 18;

    if (lower || (gone && found > 0.0f)) {
        if (self->candidate_hz > 0.0f && fabsf(12.0f * log2f(found / self->candidate_hz)) < 0.7f)
            self->candidate_blocks++;
        else
            self->candidate_blocks = 1;
        self->candidate_hz = found;
        if (self->lowest_hz == 0.0f || self->candidate_blocks > 4) {
            self->lowest_hz = found;
            self->candidate_blocks = 0;
            self->missing_blocks = 0;
        }
    } else {
        self->candidate_blocks = 0;
        if (gone)
            self->lowest_hz = 0.0f;
    }
}

// Neighbouring bands that pass the same partial must make octaves that add up. Halving a phase leaves a choice of sign
// that each band takes on its own: when the two disagree, the weaker one changes its mind.
static void align_signs(Octaver *self, float *octave_re, float *octave_im, float *sign, float *coherence)
{
    for (int k = self->first + 1; k < self->last; k++) {
        const int j = k - 1;
        const float together = self->y_re[k] * self->y_re[j] + self->y_im[k] * self->y_im[j];
        const float scale = sqrtf((self->y_re[k] * self->y_re[k] + self->y_im[k] * self->y_im[k])
                                * (self->y_re[j] * self->y_re[j] + self->y_im[j] * self->y_im[j])) + 1e-20f;
        const bool same = fabsf(self->frequency[k] - self->frequency[j]) < self->spacing[k];
        float agreement = 0.0f;
        if (same && together > 0.5f * scale)
            agreement = (octave_re[k] * octave_re[j] + octave_im[k] * octave_im[j]) / scale;
        coherence[k] += 0.5f * (agreement - coherence[k]);
        if (coherence[k] < -0.3f) {
            const int weaker = self->power[k] < self->power[j] ? k : j;
            sign[weaker] = -sign[weaker];
            octave_re[weaker] = -octave_re[weaker];
            octave_im[weaker] = -octave_im[weaker];
            coherence[k] = -coherence[k];
        }
    }
}

// Neighbouring bands pass the same partial with different phases, so their sum partly cancels, and the more so in the
// octave above, which doubles the differences. The phase band k adds at the frequency it is passing is known from its
// design, so it is taken out: (D / |D|)^stages, with D = 1 - pole * e^(-jw), twice that for the octave above
static void turn_back(Octaver *self, int k, int times, float *turn_re, float *turn_im)
{
    const float size = sqrtf(self->turn_re[k] * self->turn_re[k] + self->turn_im[k] * self->turn_im[k]) + 1e-30f;
    const float cos_w = self->turn_re[k] / size;
    const float sin_w = self->turn_im[k] / size;
    float re = 1.0f - (self->pole_re[k] * cos_w + self->pole_im[k] * sin_w);
    float im = -(self->pole_im[k] * cos_w - self->pole_re[k] * sin_w);
    const float length = sqrtf(re * re + im * im) + 1e-30f;
    re /= length;
    im /= length;
    float out_re = 1.0f, out_im = 0.0f;
    for (int i = 0; i < times; i++) {
        const float next = out_re * re - out_im * im;
        out_im = out_re * im + out_im * re;
        out_re = next;
    }
    *turn_re = out_re;
    *turn_im = out_im;
}

static void decide(Octaver *self, const OctaverSettings *settings)
{
    const float c = self->estimate_coefficient;
    const float to_hz = self->bank_rate / (2.0f * PI_F);
    choose_bands(self, settings);
    for (int k = self->first; k < self->last; k++) {
        self->turn_re[k] += c * (self->sum_re[k] / CONTROL_SAMPLES - self->turn_re[k]) + ANTI_DENORMAL;
        self->turn_im[k] += c * (self->sum_im[k] / CONTROL_SAMPLES - self->turn_im[k]);
        self->power[k] += c * (self->sum_power[k] / CONTROL_SAMPLES - self->power[k]) + ANTI_DENORMAL;
        self->sum_re[k] = self->sum_im[k] = self->sum_power[k] = 0.0f;
        const float hz = atan2f(self->turn_im[k], self->turn_re[k]) * to_hz;
        self->frequency[k] = hz > 1.0f ? hz : 1.0f;
    }

    follow_lowest(self, settings);

    NoteLists lists;
    if (settings->notes)
        list_notes(self, settings, settings->notes->sounding, &lists);

    for (int k = self->first; k < self->last; k++) {
        const float own = own_weight(self, self->tuning.own_width, k, self->frequency[k]);
        const float note = own > 0.0f ? note_of(self->frequency[k]) : 0.0f;
        float target = own;
        if (target > 0.0f) {
            target *= range_weight(self, settings, note);
            if (settings->lowest_only) {
                if (self->lowest_hz > 0.0f)
                    target *= clamp01((1.5f - fabsf(note - note_of(self->lowest_hz))) / 0.7f);
                else
                    target = 0.0f;
            }
        }
        self->rule[k] = target;
        // what the notes say: the octaves are made without the harmonics of the notes of the range (they would bring in
        // more of the other notes), the range at its own pitch with them
        float range_target = target;
        if (settings->notes && own > 0.0f) {
            range_target = note_weight(&lists, note, own, target, settings->harmonics);
            target = note_weight(&lists, note, own, target, 0.0f);
        }
        if (self->with_up && (target > 0.0f || self->gain[k] > 0.0f))
            turn_back(self, k, 2 * self->tuning.stages, &self->turn_back_re[k], &self->turn_back_im[k]);
        if (self->range_light) {
            if (range_target > 0.0f || self->range_gain[k] > 0.0f)
                turn_back(self, k, self->tuning.stages, &self->in_step_re[k], &self->in_step_im[k]);
            const float heard = self->range_gain[k];
            const float speed = range_target > heard ? self->attack_coefficient : self->release_coefficient;
            self->range_step[k] = speed * (range_target - heard) / CONTROL_SAMPLES;
        }
        const float now = self->gain[k];
        const float rate = target > now ? self->attack_coefficient : self->release_coefficient;
        self->gain_step[k] = rate * (target - now) / CONTROL_SAMPLES;
    }

    if (self->range_heavy && --self->range_wait < 0) {
        self->range_wait = RANGE_DECISIONS - 1;
        update_range(self, settings);
    }

    if (self->tuning.align_signs) {
        align_signs(self, self->half_re, self->half_im, self->sign1, self->coherence1);
        if (self->with_down2)
            align_signs(self, self->quarter_re, self->quarter_im, self->sign2, self->coherence2);
    }
}

// -------------------------------------------------------------------------------------------------------------------
// One sample of the bank

// (re, im) of magnitude m with half its angle. The larger of the two parts comes from a square root of a sum, the
// smaller one from the imaginary part: taking it from a difference (m - a) would round it to zero near the angle 0,
// and the sign it carries, which says when to flip, would be lost.
static inline void half_angle(float a, float b, float m, float *re, float *im)
{
    const float large = sqrtf(0.5f * m * (m + fabsf(a)));
    const float small = 0.5f * m * fabsf(b) / large;
    *re = a >= 0.0f ? large : small;
    *im = copysignf(a >= 0.0f ? small : large, b);
}

static float bank_run(Octaver *self, const OctaverSettings *settings, float x, float *restrict voice_step)
{
    const int first = self->first;
    const int last = self->last;
    const int stages = self->tuning.stages;
    float *restrict y_re = self->y_re;
    float *restrict y_im = self->y_im;

    for (int k = first; k < last; k++) {
        y_re[k] = self->input_gain[k] * x + ANTI_DENORMAL;
        y_im[k] = 0.0f;
    }
    // Complex one-pole filters in series: s = pole * s + gain * in
    for (int stage = 0; stage < stages; stage++) {
        float *restrict s_re = self->state_re[stage];
        float *restrict s_im = self->state_im[stage];
        const float *restrict p_re = self->pole_re;
        const float *restrict p_im = self->pole_im;
        const float *restrict g = self->input_gain;
        for (int k = first; k < last; k++) {
            const float scale = stage ? g[k] : 1.0f;
            const float re = p_re[k] * s_re[k] - p_im[k] * s_im[k] + scale * y_re[k];
            const float im = p_re[k] * s_im[k] + p_im[k] * s_re[k] + scale * y_im[k];
            // how the output of the last stage turns from one sample to the next
            if (stage == stages - 1) {
                self->sum_re[k] += re * s_re[k] + im * s_im[k];
                self->sum_im[k] += im * s_re[k] - re * s_im[k];
                self->sum_power[k] += re * re + im * im;
            }
            s_re[k] = re;
            s_im[k] = im;
            y_re[k] = re;
            y_im[k] = im;
        }
    }

    float down1 = 0.0f, down2 = 0.0f, up = 0.0f, direct = 0.0f;
    for (int k = first; k < last; k++) {
        const float a = y_re[k];
        const float b = y_im[k];
        const float m = sqrtf(a * a + b * b) + TINY;

        // Half of the phase: m * e^(j * angle / 2). The angle jumps from pi to -pi on the negative side of the real axis;
        // the sign changes there, so the half keeps going
        float re, im;
        half_angle(a, b, m, &re, &im);
        const float previous_b = self->sign1[k] * self->half_im[k]; // has the sign of the previous b
        const float flip1 = (a < 0.0f && previous_b * b < 0.0f) ? -1.0f : 1.0f;
        self->sign1[k] *= flip1;
        self->half_re[k] = re * self->sign1[k];
        self->half_im[k] = im * self->sign1[k];

        const float g = self->gain[k];
        down1 += g * self->half_re[k];
        direct += g * a;
    }
    if (self->with_down2) { // and half of that
        for (int k = first; k < last; k++) {
            const float a = self->half_re[k];
            const float b = self->half_im[k];
            const float m = sqrtf(a * a + b * b) + TINY;
            float re, im;
            half_angle(a, b, m, &re, &im);
            const float previous_b = self->sign2[k] * self->quarter_im[k];
            const float flip = (a < 0.0f && previous_b * b < 0.0f) ? -1.0f : 1.0f;
            self->sign2[k] *= flip;
            self->quarter_re[k] = re * self->sign2[k];
            self->quarter_im[k] = im * self->sign2[k];
            down2 += self->gain[k] * self->quarter_re[k];
        }
    }
    if (self->with_up) { // the double of the phase
        for (int k = first; k < last; k++) {
            const float a = y_re[k];
            const float b = y_im[k];
            const float turned = (a * a - b * b) * self->turn_back_re[k] - 2.0f * a * b * self->turn_back_im[k];
            up += self->gain[k] * turned / (sqrtf(a * a + b * b) + TINY);
        }
    }
    if (self->with_range) {
        float light = 0.0f;
        if (self->range_light) {
            float sum = 0.0f;
            for (int k = first; k < last; k++)
                sum += self->range_gain[k] * (y_re[k] * self->in_step_re[k] - y_im[k] * self->in_step_im[k]);
            light = sum * self->level_up; // all in step
            for (int k = first; k < last; k++)
                self->range_gain[k] += self->range_step[k];
        }
        self->range_sample = light;
        if (self->range_heavy) {
            const float heavy = note_filter_run(self->range_filter, first, last, y_re, y_im);
            self->filtered = heavy;
            self->range_sample += self->heavy_mix * (heavy - light);
            const float step = 1000.0f / (HEAVY_FADE_MS * self->bank_rate);
            self->heavy_mix = clamp01(self->heavy_mix + (settings->heavy ? step : -step));
        }
    }
    for (int k = first; k < last; k++)
        self->gain[k] += self->gain_step[k];
    down1 *= self->level1;
    down2 *= self->level2;
    up *= self->level_up;

    const float vintage_target = settings->vintage ? 1.0f : 0.0f;
    self->vintage_mix += self->mix_coefficient * (vintage_target - self->vintage_mix);
    if (settings->vintage || self->vintage_mix > 0.001f) {
        // The old way: every other cycle of the signal of the range is turned upside down. The comparator has a
        // hysteresis that follows the level, so the harmonics do not make it count twice.
        // (the turned signal holds 85 % of its level at half the frequency)
        const float s = 1.18f * direct * self->level_direct;
        const float level = fabsf(s);
        self->divider_envelope = level > self->divider_envelope ? level : self->divider_envelope * 0.998f + ANTI_DENORMAL;
        const float threshold = fmaxf(0.35f * self->divider_envelope, 0.0005f);
        // armed on the way down; flips on the next way up through zero, where turning the signal over makes no step
        if (s < -threshold)
            self->divider_armed = true;
        if (self->divider_armed && s >= 0.0f && self->previous_output < 0.0f) {
            self->divider_armed = false;
            self->divider1 = -self->divider1;
            if (self->divider1 > 0.0f)
                self->divider2 = -self->divider2;
        }
        self->previous_output = s;
        self->divider_smooth1 += self->divider_coefficient * (s * self->divider1 - self->divider_smooth1);
        self->divider_smooth2 += self->divider_coefficient * (s * self->divider2 - self->divider_smooth2);
        down1 += self->vintage_mix * (self->divider_smooth1 - down1);
        down2 += self->vintage_mix * (self->divider_smooth2 - down2);
    }

    if (self->quick_use != DIVIDER_OFF) {
        float quick1 = down1, quick2 = down2;
        divider_run(&self->quick, self->quick_use, x, &quick1, &quick2);
        self->quick_mix += self->mix_coefficient * ((settings->divider != DIVIDER_OFF ? 1.0f : 0.0f) - self->quick_mix);
        down1 += self->quick_mix * (quick1 - down1);
        down2 += self->quick_mix * (quick2 - down2);
    }

    self->voice[0] += voice_step[0];
    self->voice[1] += voice_step[1];
    self->voice[2] += voice_step[2];
    return self->voice[0] * down2 + self->voice[1] * down1 + self->voice[2] * up;
}

// 0 for what would stay in the filters for ever (not a number, infinite) or is far beyond any audio signal. Looked at
// as bits: with -ffast-math the compiler assumes such values do not exist
static inline float usable(float x)
{
    uint32_t bits;
    memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

// Which ways to the range at its own pitch are computed: the one asked for, and the other until it has faded out
static void choose_way(Octaver *self, bool heavy)
{
    const bool light_heard = self->with_range && (!heavy || self->heavy_mix < 1.0f);
    const bool heavy_heard = self->with_range && (heavy || self->heavy_mix > 0.0f || self->with_rest);
    if (heavy_heard && !self->range_heavy) {
        note_filter_reset(self->range_filter); // what it remembers is of another time
        self->range_wait = 0;
        self->filtered = 0.0f;
    }
    if (!light_heard && self->range_light) {
        memset(self->range_gain, 0, sizeof(self->range_gain));
        memset(self->range_step, 0, sizeof(self->range_step));
    }
    self->range_light = light_heard;
    self->range_heavy = heavy_heard;
}

void octaver_process(Octaver *self, const OctaverSettings *settings, const float *in, float *out, uint32_t samples)
{
    octaver_process_split(self, settings, in, out, NULL, NULL, samples);
}

void octaver_process_split(Octaver *self, const OctaverSettings *settings, const float *in, float *out, float *range,
                           float *rest, uint32_t samples)
{
    if (!samples)
        return;
    // The levels of the voices move to their new values along the block
    const float bank_samples = fmaxf((float)samples / self->factor, 1.0f);
    float voice_step[3] = {
        (settings->down2 - self->voice[0]) / bank_samples,
        (settings->down1 - self->voice[1]) / bank_samples,
        (settings->up1 - self->voice[2]) / bank_samples,
    };
    const float target[3] = {settings->down2, settings->down1, settings->up1};
    // a voice that is not heard is not computed
    self->with_down2 = settings->down2 > 0.0f || self->voice[0] > 0.0f;
    self->with_up = settings->up1 > 0.0f || self->voice[2] > 0.0f;
    self->with_range = range != NULL && self->range_filter;
    if (rest && self->with_range && !self->with_rest)
        for (int i = 0; i < LOWPASS_SECTIONS; i++) // what it remembers is of another time
            self->rest_interpolator[i].s1 = self->rest_interpolator[i].s2 = 0.0f;
    self->with_rest = rest != NULL && self->with_range;
    choose_way(self, settings->heavy);
    if (settings->divider != DIVIDER_OFF) {
        if (self->quick_use == DIVIDER_OFF)
            divider_reset(&self->quick);             // what it remembers is of another time
        self->quick_use = settings->divider;
        divider_set(&self->quick, settings->range_low, settings->range_high, settings->heard);
    } else if (self->quick_use != DIVIDER_OFF && self->quick_mix < 0.0005f) {
        self->quick_use = DIVIDER_OFF;
        self->quick_mix = 0.0f;
    }
    if (self->last == 0)
        choose_bands(self, settings);

    for (uint32_t i = 0; i < samples; i++) {
        const float clean = usable(in[i]);
        const float x = lowpass_run(self->decimator, clean);
        float stuffed = 0.0f, stuffed_range = 0.0f, stuffed_rest = 0.0f;
        if (self->phase == 0) {
            for (int v = 0; v < 3; v++) // never past the target
                if ((target[v] - self->voice[v]) * voice_step[v] <= 0.0f) {
                    self->voice[v] = target[v];
                    voice_step[v] = 0.0f;
                }
            stuffed = (float)self->factor * bank_run(self, settings, x, voice_step);
            stuffed_range = self->with_range ? (float)self->factor * self->range_sample : 0.0f;
            stuffed_rest = self->with_rest ? (float)self->factor * self->filtered : 0.0f;
            if (++self->control >= CONTROL_SAMPLES) {
                self->control = 0;
                decide(self, settings);
            }
        }
        if (++self->phase >= self->factor)
            self->phase = 0;
        out[i] = lowpass_run(self->interpolator, stuffed);
        if (range)
            range[i] = lowpass_run(self->range_interpolator, stuffed_range);
        if (self->with_range) { // (kept also while it is not asked for, so it is there at once)
            self->past[self->past_at] = clean;
            if (rest)
                rest[i] = self->past[(self->past_at + PAST - (unsigned)self->rest_delay) % PAST]
                    - lowpass_run(self->rest_interpolator, stuffed_rest);
            self->past_at = (self->past_at + 1) % PAST;
        } else if (rest) {
            rest[i] = clean;
        }
    }
}
