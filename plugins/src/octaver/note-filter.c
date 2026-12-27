// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "note-filter.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "octaver-dsp.h"

#define PI 3.14159265358979
#define BANDS OCTAVER_MAX_BANDS
#define TAPS 3
// Between two taps
#define TAP_MS 5.0f
// Samples of the bands that are kept: a power of two above (TAPS - 1) * the most samples between taps
#define HISTORY 128
#define LONGEST_GAP 63
// How late the bands add up to the input
#define DELAY_MS 6.0

#define HARMONICS 8
#define LOWEST_NOTE 23
#define HIGHEST_NOTE 88
#define NOTES (HIGHEST_NOTE - LOWEST_NOTE + 1)
// The bands on each side of a harmonic in which its power is looked for
#define REACH 12
#define SPAN (2 * REACH + 1)
// Strings are stiff: harmonic h is at h * sqrt(1 + STIFFNESS * h^2)
#define STIFFNESS 5e-5
// How uncertain the frequency of a harmonic is, as a share of it: the longer ago a tap is, the less it is trusted
#define DETUNING 0.006
// Each harmonic is taken to start with this much of the power of the one before it...
#define SLOPE_DB 6.0
// ...and then the powers are fitted to the bands, this many times
#define FITS 8
// The share of the power of a band that no note is ever trusted with: keeps the filters sane
#define DOUBT 0.01f
// Below any sound (-140 dB). Large enough that no product with it leaves the range of a float: with -ffast-math some
// processors take the smallest numbers as zero, and zero divided by zero would follow
#define NOTHING 1e-14f

// A harmonic of a note, as the bank sees it
typedef struct {
    float pitch;                      // MIDI, fractional
    int first;                        // the band of response[0]; -1: the bank does not reach it
    int nearest;
    float response[SPAN];             // the power that each band passes of it
    float turn_re[TAPS], turn_im[TAPS]; // how it turned from each tap to now, and how much that can be trusted
} Partial;

struct NoteFilter {
    int bands;
    int gap;
    unsigned now;
    float prior[HARMONICS];
    float weight_re[BANDS], weight_im[BANDS];
    float past_re[HISTORY][BANDS], past_im[HISTORY][BANDS];
    float tap_re[TAPS][BANDS], tap_im[TAPS][BANDS];   // the filters, the weights included
    float step_re[TAPS][BANDS], step_im[TAPS][BANDS];
    float heard[BANDS];
    Partial partials[NOTES][HARMONICS];
};

// The response of a band to a sinusoid of w radians a sample
static void response(double pole_re, double pole_im, double gain, int stages, double w, double *re, double *im)
{
    // 1 - pole * e^(-jw)
    const double a = 1.0 - (pole_re * cos(w) + pole_im * sin(w));
    const double b = -(pole_im * cos(w) - pole_re * sin(w));
    const double size = a * a + b * b;
    const double one_re = gain * a / size, one_im = -gain * b / size;
    *re = 1.0;
    *im = 0.0;
    for (int i = 0; i < stages; i++) {
        const double next = *re * one_re - *im * one_im;
        *im = *re * one_im + *im * one_re;
        *re = next;
    }
}

// Solves m * x = v, m Hermitian and positive (n x n, row after row, re and im in turn), by Cholesky. m and v are written over
static void solve(double *m, double *v, int n)
{
#define RE(i, j) m[2 * ((i) * n + (j))]
#define IM(i, j) m[2 * ((i) * n + (j)) + 1]
    for (int j = 0; j < n; j++) {
        for (int i = j; i < n; i++) {
            double re = RE(i, j), im = IM(i, j);
            for (int k = 0; k < j; k++) { // minus L[i][k] * conj(L[j][k])
                re -= RE(i, k) * RE(j, k) + IM(i, k) * IM(j, k);
                im -= IM(i, k) * RE(j, k) - RE(i, k) * IM(j, k);
            }
            if (i == j) {
                RE(j, j) = sqrt(re > 1e-30 ? re : 1e-30);
                IM(j, j) = 0.0;
            } else {
                RE(i, j) = re / RE(j, j);
                IM(i, j) = im / RE(j, j);
            }
        }
    }
    for (int i = 0; i < n; i++) {
        for (int k = 0; k < i; k++) {
            v[2 * i] -= RE(i, k) * v[2 * k] - IM(i, k) * v[2 * k + 1];
            v[2 * i + 1] -= RE(i, k) * v[2 * k + 1] + IM(i, k) * v[2 * k];
        }
        v[2 * i] /= RE(i, i);
        v[2 * i + 1] /= RE(i, i);
    }
    for (int i = n - 1; i >= 0; i--) {
        for (int k = i + 1; k < n; k++) { // the conjugate of L, turned
            v[2 * i] -= RE(k, i) * v[2 * k] + IM(k, i) * v[2 * k + 1];
            v[2 * i + 1] -= RE(k, i) * v[2 * k + 1] - IM(k, i) * v[2 * k];
        }
        v[2 * i] /= RE(i, i);
        v[2 * i + 1] /= RE(i, i);
    }
#undef RE
#undef IM
}

// The weights with which the bands add up to the input DELAY_MS late, by least squares over the pitches of the bank
static bool fit_weights(NoteFilter *self, float rate, int stages, const float *centre, const float *pole_re,
                        const float *pole_im, const float *gain)
{
    const int n = self->bands, pitches = 600;
    double *m = calloc((size_t)(2 * n * n), sizeof(double));
    double *v = calloc((size_t)(2 * n), sizeof(double));
    double *row = calloc((size_t)(2 * n), sizeof(double));
    const bool ready = m && v && row;
    if (ready) {
        const double low = 40.0, high = centre[n - 1];
        for (int p = 0; p < pitches; p++) {
            const double hz = low * pow(high / low, (double)p / (pitches - 1));
            const double w = 2.0 * PI * hz / rate;
            const double turn = -2.0 * PI * hz * DELAY_MS / 1000.0;
            for (int k = 0; k < n; k++) {
                response(pole_re[k], pole_im[k], gain[k], stages, w, &row[2 * k], &row[2 * k + 1]);
                row[2 * k] *= 0.5; // a band passes only the positive frequencies: half of a real sound
                row[2 * k + 1] *= 0.5;
            }
            for (int i = 0; i < n; i++) {
                const double a = row[2 * i], b = -row[2 * i + 1]; // the conjugate
                for (int j = 0; j <= i; j++) {
                    m[2 * (i * n + j)] += a * row[2 * j] - b * row[2 * j + 1];
                    m[2 * (i * n + j) + 1] += a * row[2 * j + 1] + b * row[2 * j];
                }
                v[2 * i] += a * cos(turn) - b * sin(turn);
                v[2 * i + 1] += a * sin(turn) + b * cos(turn);
            }
        }
        double trace = 0.0;
        for (int i = 0; i < n; i++)
            trace += m[2 * (i * n + i)];
        for (int i = 0; i < n; i++)
            m[2 * (i * n + i)] += 1e-3 * trace / n; // no large weights that cancel each other
        solve(m, v, n);
        for (int k = 0; k < n; k++) {
            self->weight_re[k] = (float)v[2 * k];
            self->weight_im[k] = (float)v[2 * k + 1];
        }
    }
    free(m);
    free(v);
    free(row);
    return ready;
}

NoteFilter *note_filter_new(float rate, int bands, int stages, const float *centre, const float *pole_re,
                            const float *pole_im, const float *gain)
{
    if (bands < 1 || bands > BANDS)
        return NULL;
    NoteFilter *self = calloc(1, sizeof(NoteFilter));
    if (!self)
        return NULL;
    self->bands = bands;
    self->gap = (int)(TAP_MS * rate / 1000.0f + 0.5f);
    if (self->gap > LONGEST_GAP)
        self->gap = LONGEST_GAP;
    if (!fit_weights(self, rate, stages, centre, pole_re, pole_im, gain)) {
        free(self);
        return NULL;
    }
    for (int h = 0; h < HARMONICS; h++)
        self->prior[h] = (float)pow(10.0, -SLOPE_DB * h / 10.0);

    for (int n = 0; n < NOTES; n++) {
        for (int h = 1; h <= HARMONICS; h++) {
            Partial *p = &self->partials[n][h - 1];
            const double hz = 440.0 * pow(2.0, (n + LOWEST_NOTE - 69) / 12.0) * h * sqrt(1.0 + STIFFNESS * h * h);
            p->pitch = (float)(69.0 + 12.0 * log2(hz / 440.0));
            p->first = -1;
            if (hz > 1.1 * centre[bands - 1] || hz < 0.8 * centre[0])
                continue;
            for (int k = 1; k < bands; k++)
                if (fabs(centre[k] - hz) < fabs(centre[p->nearest] - hz))
                    p->nearest = k;
            p->first = p->nearest > REACH ? p->nearest - REACH : 0;
            for (int i = 0; i < SPAN && p->first + i < bands; i++) {
                const int k = p->first + i;
                double re, im;
                response(pole_re[k], pole_im[k], gain[k], stages, 2.0 * PI * hz / rate, &re, &im);
                p->response[i] = (float)(re * re + im * im);
            }
            for (int t = 0; t < TAPS; t++) {
                const double turn = 2.0 * PI * hz * t * self->gap / rate;
                const double trust = exp(-0.5 * turn * turn * DETUNING * DETUNING);
                p->turn_re[t] = (float)(trust * cos(turn));
                p->turn_im[t] = (float)(-trust * sin(turn));
            }
        }
    }
    return self;
}

double note_filter_delay(void)
{
    return DELAY_MS / 1000.0;
}

void note_filter_free(NoteFilter *self)
{
    free(self);
}

void note_filter_reset(NoteFilter *self)
{
    self->now = 0;
    memset(self->past_re, 0, sizeof(self->past_re));
    memset(self->past_im, 0, sizeof(self->past_im));
    memset(self->tap_re, 0, sizeof(self->tap_re));
    memset(self->tap_im, 0, sizeof(self->tap_im));
    memset(self->step_re, 0, sizeof(self->step_re));
    memset(self->step_im, 0, sizeof(self->step_im));
    memset(self->heard, 0, sizeof(self->heard));
}

void note_filter_clear_band(NoteFilter *self, int band)
{
    for (int i = 0; i < HISTORY; i++)
        self->past_re[i][band] = self->past_im[i][band] = 0.0f;
    for (int t = 0; t < TAPS; t++) {
        self->tap_re[t][band] = self->tap_im[t][band] = 0.0f;
        self->step_re[t][band] = self->step_im[t][band] = 0.0f;
    }
    self->heard[band] = 0.0f;
}

bool note_filter_hears(const NoteFilter *self, int band)
{
    return self->heard[band] > 0.001f;
}

// A harmonic of a likely note during an update
typedef struct {
    const Partial *partial;
    int from, to;            // the bands it reaches, of those that are computed
    float power;
    float reached;           // sum of its responses
    float kept;              // how much of it is to be heard
} Voice;

// The powers to start from: those of a note that loses SLOPE_DB from each harmonic to the next, as loud as its less loud
// harmonics allow (the louder ones may be another note's). Harmonics of two notes that fall together keep, in the fit,
// the shares they start with
static void start_powers(Voice *voices, int count, const float *power, int first, int last)
{
    float levels[HARMONICS];
    for (int i = 0; i < count; i++) {
        const Partial *p = voices[i].partial;
        int k = p->nearest;
        k = k < first ? first : (k >= last ? last - 1 : k);
        const float level = power[k] / (p->response[k - p->first] + 1e-9f) / voices[i].power;
        int at = i;
        for (; at > 0 && levels[at - 1] > level; at--)
            levels[at] = levels[at - 1];
        levels[at] = level;
    }
    const int from = count > 1 ? 1 : 0;
    const int to = count < 4 ? count : 4;
    float sum = 0.0f;
    for (int i = from; i < to; i++)
        sum += levels[i];
    const float level = sum / (float)(to - from);
    for (int i = 0; i < count; i++)
        voices[i].power = level * voices[i].power + NOTHING;
}

// The three taps g with R * g = r, where R is Hermitian with the same values along each diagonal: c[0] (real), c[1], c[2] at
// and below it, everything already divided by c[0]
static void solve_taps(const float *c_re, const float *c_im, const float *r_re, const float *r_im, float *g_re, float *g_im)
{
    // L D L^H with ones in the diagonal of L
    const float a_re = c_re[1], a_im = c_im[1];
    const float b_re = c_re[2], b_im = c_im[2];
    float d1 = 1.0f - (a_re * a_re + a_im * a_im);
    d1 = d1 > 1e-4f ? d1 : 1e-4f;
    // L[2][1] = (a - b * conj(a)) / d1
    const float l_re = (a_re - (b_re * a_re + b_im * a_im)) / d1;
    const float l_im = (a_im - (b_im * a_re - b_re * a_im)) / d1;
    float d2 = 1.0f - (b_re * b_re + b_im * b_im) - (l_re * l_re + l_im * l_im) * d1;
    d2 = d2 > 1e-4f ? d2 : 1e-4f;

    const float x0_re = r_re[0], x0_im = r_im[0];
    const float x1_re = r_re[1] - (a_re * x0_re - a_im * x0_im);
    const float x1_im = r_im[1] - (a_re * x0_im + a_im * x0_re);
    const float x2_re = r_re[2] - (b_re * x0_re - b_im * x0_im) - (l_re * x1_re - l_im * x1_im);
    const float x2_im = r_im[2] - (b_re * x0_im + b_im * x0_re) - (l_re * x1_im + l_im * x1_re);

    g_re[2] = x2_re / d2;
    g_im[2] = x2_im / d2;
    g_re[1] = x1_re / d1 - (l_re * g_re[2] + l_im * g_im[2]);
    g_im[1] = x1_im / d1 - (l_re * g_im[2] - l_im * g_re[2]);
    g_re[0] = x0_re - (a_re * g_re[1] + a_im * g_im[1]) - (b_re * g_re[2] + b_im * g_im[2]);
    g_im[0] = x0_im - (a_re * g_im[1] - a_im * g_re[1]) - (b_re * g_im[2] - b_im * g_re[2]);
}

void note_filter_update(NoteFilter *self, int first, int last, const float *power, const float *rule,
                        const NoteFilterNote *notes, int count, float (*keep)(const void *context, float note),
                        const void *context, int samples)
{
    if (last <= first)
        return;
    Voice voices[NOTE_FILTER_NOTES * HARMONICS];
    int voiced = 0;
    for (int n = 0; n < count && n < NOTE_FILTER_NOTES; n++) {
        if (notes[n].note < LOWEST_NOTE || notes[n].note > HIGHEST_NOTE)
            continue;
        int own = 0;
        for (int h = 0; h < HARMONICS; h++) {
            const Partial *p = &self->partials[notes[n].note - LOWEST_NOTE][h];
            if (p->first < 0)
                continue;
            Voice *v = &voices[voiced + own];
            const int end = p->first + SPAN < self->bands ? p->first + SPAN : self->bands;
            v->partial = p;
            v->from = p->first > first ? p->first : first;
            v->to = end < last ? end : last;
            if (v->from >= v->to)
                continue;
            v->power = self->prior[h];
            v->kept = notes[n].inside ? keep(context, p->pitch) : 0.0f;
            v->reached = NOTHING;
            for (int k = v->from; k < v->to; k++)
                v->reached += p->response[k - p->first];
            own++;
        }
        if (own)
            start_powers(voices + voiced, own, power, first, last);
        voiced += own;
    }

    // the powers that explain the bands best (each step cannot make the fit worse, and none becomes negative)
    float share[BANDS];
    for (int fit = 0; fit < FITS && voiced; fit++) {
        for (int k = first; k < last; k++)
            share[k] = NOTHING;
        for (int i = 0; i < voiced; i++) {
            const Voice *v = &voices[i];
            const float *restrict q = v->partial->response;
            const int start = v->partial->first;
            for (int k = v->from; k < v->to; k++)
                share[k] += v->power * q[k - start];
        }
        for (int k = first; k < last; k++)
            share[k] = (power[k] + NOTHING) / share[k];
        for (int i = 0; i < voiced; i++) {
            Voice *v = &voices[i];
            const float *restrict q = v->partial->response;
            const int start = v->partial->first;
            float sum = 0.0f;
            for (int k = v->from; k < v->to; k++)
                sum += q[k - start] * share[k];
            v->power *= sum / v->reached;
        }
    }

    // How each band agrees with its own past, all that is in it and what is to be kept
    float all_re[TAPS][BANDS], all_im[TAPS][BANDS], kept_re[TAPS][BANDS], kept_im[TAPS][BANDS];
    for (int t = 0; t < TAPS; t++)
        for (int k = first; k < last; k++)
            all_re[t][k] = all_im[t][k] = kept_re[t][k] = kept_im[t][k] = 0.0f;
    for (int i = 0; i < voiced; i++) {
        const Voice *v = &voices[i];
        const float *restrict q = v->partial->response;
            const int start = v->partial->first;
        for (int t = 0; t < TAPS; t++) {
            const float re = v->power * v->partial->turn_re[t];
            const float im = v->power * v->partial->turn_im[t];
            const float kept = v->kept;
            for (int k = v->from; k < v->to; k++) {
                all_re[t][k] += re * q[k - start];
                all_im[t][k] += im * q[k - start];
                kept_re[t][k] += kept * re * q[k - start];
                kept_im[t][k] += kept * im * q[k - start];
            }
        }
    }

    const float pace = 1.0f / (float)samples;
    for (int k = first; k < last; k++) {
        const float p = power[k] + NOTHING;
        float rest = p - all_re[0][k];
        rest = (rest > 0.0f ? rest : 0.0f) + DOUBT * p;
        const float scale = 1.0f / (all_re[0][k] + rest);
        float c_re[TAPS], c_im[TAPS], r_re[TAPS], r_im[TAPS], g_re[TAPS], g_im[TAPS];
        for (int t = 0; t < TAPS; t++) {
            c_re[t] = all_re[t][k] * scale;
            c_im[t] = all_im[t][k] * scale;
            r_re[t] = kept_re[t][k] * scale;
            r_im[t] = kept_im[t][k] * scale;
        }
        r_re[0] += rest * rule[k] * scale;
        solve_taps(c_re, c_im, r_re, r_im, g_re, g_im);
        float heard = 0.0f;
        for (int t = 0; t < TAPS; t++) {
            // the conjugate of g times the weight of the band
            const float re = g_re[t] * self->weight_re[k] + g_im[t] * self->weight_im[k];
            const float im = g_re[t] * self->weight_im[k] - g_im[t] * self->weight_re[k];
            self->step_re[t][k] = (re - self->tap_re[t][k]) * pace;
            self->step_im[t][k] = (im - self->tap_im[t][k]) * pace;
            heard += fabsf(g_re[t]) + fabsf(g_im[t]) + fabsf(self->tap_re[t][k]) + fabsf(self->tap_im[t][k]);
        }
        self->heard[k] = heard;
    }
}

float note_filter_run(NoteFilter *self, int first, int last, const float *restrict re, const float *restrict im)
{
    memcpy(&self->past_re[self->now][first], re + first, sizeof(float) * (size_t)(last - first));
    memcpy(&self->past_im[self->now][first], im + first, sizeof(float) * (size_t)(last - first));
    float sum = 0.0f;
    for (int t = 0; t < TAPS; t++) {
        const unsigned at = (self->now + HISTORY - (unsigned)(t * self->gap)) % HISTORY;
        const float *restrict y_re = self->past_re[at];
        const float *restrict y_im = self->past_im[at];
        float *restrict tap_re = self->tap_re[t];
        float *restrict tap_im = self->tap_im[t];
        const float *restrict step_re = self->step_re[t];
        const float *restrict step_im = self->step_im[t];
        for (int k = first; k < last; k++) {
            sum += tap_re[k] * y_re[k] - tap_im[k] * y_im[k];
            tap_re[k] += step_re[k];
            tap_im[k] += step_im[k];
        }
    }
    self->now = (self->now + 1) % HISTORY;
    return sum;
}
