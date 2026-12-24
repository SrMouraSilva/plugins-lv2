// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The algorithm (the band layout, the complex band-pass filters, the phase scaling and its signs, the fast square root
// and the filters around them) is that of terrarium-poly-octave, Copyright (c) 2024 Steven Schulteis, MIT License
// (LICENSE.txt in the bundle). Rewritten here in C: four bands at a time with the vector extensions of the compiler (NEON
// on the MOD units), a block of samples at a time, and only for the voices that are up. See lt-dsp.md.
#include "lt-dsp.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "lt-filters.h"

#define PI 3.14159265358979323846
// Input samples per sample of the filter bank
#define FACTOR 6
// Samples of the bank that are computed together
#define CHUNKS 32
#define LANES 4
#define MAX_GROUPS (LT_MAX_BANDS / LANES)
// The buffer of each rate conversion filter: a power of two, at least the longest filter and its delay
#define RING 64
// How many samples back the project reads each of its filters, in the order of the tables
#define LINEAR_DELAY_DECIMATOR1 11
#define LINEAR_DELAY_DECIMATOR2 1
#define LINEAR_DELAY_INTERPOLATOR1 7
#define LINEAR_DELAY_INTERPOLATOR2 5
// Below this a voice at level zero is taken as off
#define SILENT 1e-6f

typedef float v4f __attribute__((vector_size(16)));
typedef int32_t v4i __attribute__((vector_size(16)));
typedef uint32_t v4u __attribute__((vector_size(16)));

static inline v4f splat(float x)
{
    const v4f v = {x, x, x, x};
    return v;
}

// Four bands: their filter and what they remember
typedef struct {
    v4f d0, d1_re, d1_im, d2_re, d2_im, c1_re, c1_im, c2_re, c2_im;
    v4f s1_re, s1_im, s2_re, s2_im;
    v4f y_im;            // of the sample before
    v4f down_im;         // the octave below, of the sample before
    v4f sign1, sign2;    // 1 or -1: which half of the circle the half and the quarter phase are on
} Group;

// A buffer of the latest samples, written twice so that a filter reads them in one piece
typedef struct {
    float data[2 * RING];
    uint32_t newest;
} Ring;

typedef struct {
    const float *decimator1, *decimator2, *interpolator1a, *interpolator1b, *interpolator2[3];
    int delay_decimator1, delay_decimator2, delay_interpolator1, delay_interpolator2;
} Filters;

typedef struct {
    float b0, b1, b2, a1, a2;
    float x1, x2, y1, y2;
} Shelf;

struct LtEngine {
    Group group[MAX_GROUPS];
    int groups;
    LtTuning tuning;
    Filters filters;
    Ring decimator1, decimator2, interpolator1, interpolator2;
    Shelf eq1, eq2;
    float input[FACTOR];
    float block[FACTOR];      // the octaves of the latest sample of the bank, at the sample rate
    uint32_t filled;          // samples in `input`
    float level[LT_VOICES];   // as they are now
    int heard;                // a sound has come in
    uint32_t noise;
    void *memory;             // what malloc gave: the engine is aligned inside it
};

LtTuning lt_tuning(int mode)
{
    // LT_OPTIMIZED is the sound of the project. The others were chosen by measurement (lt-dsp.md): fewer bands over the
    // same range, each as much wider as they are further apart, answer sooner and cost less, at the same level
    static const LtTuning tunings[LT_MODES] = {
        {80, 1.0f, 0},
        {56, 1.0f, 1},
        {40, 1.0f, 1},
    };
    return tunings[mode >= 0 && mode < LT_MODES ? mode : LT_OPTIMIZED];
}

// ---------------------------------------------------------------------------------------------------------------------
// The curve of the knobs: LogMapping{0, 1, 20} of the project (util/Mapping.h), with the "fasterexp" of the Q library

float lt_level(float position)
{
    const float offset = 1.0f / 18.0f;
    const float log_min = logf(offset);
    const float p = 1.442695040f * ((logf(20.0f + offset) - log_min) * position + log_min);
    const float clipped = p < -126.0f ? -126.0f : p;
    const uint32_t bits = (uint32_t)((1 << 23) * (clipped + 126.94269504f));
    float power;
    memcpy(&power, &bits, sizeof(power));
    return power - offset;
}

// ---------------------------------------------------------------------------------------------------------------------
// The rate conversion filters and the equaliser

static inline void ring_push(Ring *ring, float x)
{
    ring->newest = (ring->newest - 1) & (RING - 1);
    ring->data[ring->newest] = x;
    ring->data[ring->newest + RING] = x;
}

// The sum of the samples from `delay` back, each weighed by a tap; `taps` is a multiple of four
static inline float ring_filter(const Ring *ring, int delay, const float *coefficients, int taps)
{
    const float *x = ring->data + ring->newest + delay;
    v4f sum = splat(0.0f);
    for (int i = 0; i < taps; i += LANES) {
        v4f a, b;
        memcpy(&a, x + i, sizeof(a));
        memcpy(&b, coefficients + i, sizeof(b));
        sum += a * b;
    }
    return (sum[0] + sum[1]) + (sum[2] + sum[3]);
}

// 48 kHz to 8 kHz
static float decimate(LtEngine *self, const float *in)
{
    const Filters *f = &self->filters;
    for (int half = 0; half < 2; half++) {
        for (int i = 0; i < FACTOR / 2; i++)
            ring_push(&self->decimator1, in[half * (FACTOR / 2) + i]);
        ring_push(&self->decimator2, ring_filter(&self->decimator1, f->delay_decimator1, f->decimator1, 24));
    }
    return ring_filter(&self->decimator2, f->delay_decimator2, f->decimator2, 16);
}

static inline float shelf_run(Shelf *s, float x)
{
    const float y = s->b0 * x + s->b1 * s->x1 + s->b2 * s->x2 - s->a1 * s->y1 - s->a2 * s->y2;
    s->x2 = s->x1;
    s->x1 = x;
    s->y2 = s->y1;
    s->y1 = y;
    return y;
}

// 8 kHz to 48 kHz, then the two shelves of the project
static void interpolate(LtEngine *self, float sample)
{
    const Filters *f = &self->filters;
    ring_push(&self->interpolator1, sample);
    for (int half = 0; half < 2; half++) {
        ring_push(&self->interpolator2,
                  ring_filter(&self->interpolator1, f->delay_interpolator1,
                              half ? f->interpolator1b : f->interpolator1a, 28));
        for (int phase = 0; phase < 3; phase++) {
            const float x = ring_filter(&self->interpolator2, f->delay_interpolator2, f->interpolator2[phase], 12);
            self->block[half * 3 + phase] = shelf_run(&self->eq2, shelf_run(&self->eq1, x));
        }
    }
}

// A second order shelf as the Q library computes it (q/fx/biquad.hpp, MIT, Joel de Guzman), which the project uses
static void shelf_design(Shelf *shelf, int high, double db_gain, double hz, double rate)
{
    const double omega = 2.0 * PI * hz / rate;
    const double sine = sin(omega), cosine = cos(omega);
    const double a = pow(10.0, db_gain / 40.0);
    const double beta = sqrt(a + a);
    const double s = high ? 1.0 : -1.0;
    const double a0 = (a + 1.0) - s * (a - 1.0) * cosine + beta * sine;
    shelf->b0 = (float)(a * ((a + 1.0) + s * (a - 1.0) * cosine + beta * sine) / a0);
    shelf->b1 = (float)(-s * 2.0 * a * ((a - 1.0) + s * (a + 1.0) * cosine) / a0);
    shelf->b2 = (float)(a * ((a + 1.0) + s * (a - 1.0) * cosine - beta * sine) / a0);
    shelf->a1 = (float)(s * 2.0 * ((a - 1.0) - s * (a + 1.0) * cosine) / a0);
    shelf->a2 = (float)(((a + 1.0) - s * (a - 1.0) * cosine - beta * sine) / a0);
}

// ---------------------------------------------------------------------------------------------------------------------
// The filter bank

// The centre of band n: 60 to 1685 Hz, spaced as in the project (its 80 bands are n = 0 to 79 with a step of 1)
static float centre_hz(float n)
{
    return 480.0f * powf(2.0f, 0.027f * n) - 420.0f;
}

static void bank_design(LtEngine *self, float rate)
{
    const LtTuning *t = &self->tuning;
    const float step = (float)(LT_MAX_BANDS - 1) / (float)(t->bands - 1);
    for (int band = 0; band < t->bands; band++) {
        const float centre = centre_hz(band * step);
        // the harmonic mean of the distances to the two neighbours
        const float above = centre_hz((band + 1) * step) - centre;
        const float below = centre - centre_hz((band - 1) * step);
        const float width = t->bandwidth_scale * 2.0f * (above * below) / (above + below);

        // A low-pass of the Audio EQ Cookbook (R. Bristow-Johnson) moved up to the centre, which makes it a complex
        // band-pass (A. J. Noga, "Complex band-pass filters for analytic signal generation")
        const double w0 = PI * width / rate;
        const double a0 = 1.0 + sqrt(2.0) * sin(w0) / 2.0;
        const double g = (1.0 - cos(w0)) / (2.0 * a0);
        const double w1 = 2.0 * PI * centre / rate;
        const double c1 = -2.0 * cos(w0) / a0;
        const double c2 = (1.0 - sqrt(2.0) * sin(w0) / 2.0) / a0;

        Group *group = &self->group[band / LANES];
        const int lane = band % LANES;
        group->d0[lane] = (float)g;
        group->d1_re[lane] = (float)(cos(w1) * 2.0 * g);
        group->d1_im[lane] = (float)(sin(w1) * 2.0 * g);
        group->d2_re[lane] = (float)(cos(2.0 * w1) * g);
        group->d2_im[lane] = (float)(sin(2.0 * w1) * g);
        group->c1_re[lane] = (float)(cos(w1) * c1);
        group->c1_im[lane] = (float)(sin(w1) * c1);
        group->c2_re[lane] = (float)(cos(2.0 * w1) * c2);
        group->c2_im[lane] = (float)(sin(2.0 * w1) * c2);
    }
}

#define ALWAYS_INLINE static inline __attribute__((always_inline))

// The approximation of 1 / sqrt(x) of the project (util/FastSqrt.h), four at a time
ALWAYS_INLINE v4f inverse_root(v4f x)
{
    const v4u magic = {0x5F1FFFF9u, 0x5F1FFFF9u, 0x5F1FFFF9u, 0x5F1FFFF9u};
    const v4u bits = magic - ((v4u)x >> 1);
    const v4f y = (v4f)bits;
    return y * (splat(0.703952253f) * (splat(2.38924456f) - (x * y * y)));
}

ALWAYS_INLINE v4f root(v4f x)
{
    return inverse_root(x) * x;
}

// The sign bit where a band has just gone across the negative real axis: real part negative and a new sign of the
// imaginary part
ALWAYS_INLINE v4i crossing(v4f re, v4f im, v4f im_before)
{
    const v4i sign = {INT32_MIN, INT32_MIN, INT32_MIN, INT32_MIN};
    return (re < splat(0.0f)) & (((v4i)im ^ (v4i)im_before) & sign);
}

// (re + j im) with half its angle, its magnitude kept: re' = a c + b d, im' = b c - a d
ALWAYS_INLINE void half_angle(v4f a, v4f b, v4f *re, v4f *im)
{
    const v4i sign = {INT32_MIN, INT32_MIN, INT32_MIN, INT32_MIN};
    const v4f x = splat(0.5f) * a * inverse_root(a * a + b * b);
    const v4f c = root(splat(0.5f) + x);
    const v4f d = (v4f)((v4i)root(splat(0.5f) - x) ^ ((b < splat(0.0f)) & sign));
    *re = a * c + b * d;
    *im = b * c - a * d;
}

// Runs four bands over `count` samples and adds their voices to the sums. The flags are constants where it is called,
// so that the compiler makes a loop for each set of voices
ALWAYS_INLINE void group_run(Group *restrict group, const float *restrict x, int count, v4f *restrict up,
                             v4f *restrict down1, v4f *restrict down2, bool with_up, bool with_down1, bool with_down2)
{
    const v4f d0 = group->d0, d1_re = group->d1_re, d1_im = group->d1_im, d2_re = group->d2_re, d2_im = group->d2_im;
    const v4f c1_re = group->c1_re, c1_im = group->c1_im, c2_re = group->c2_re, c2_im = group->c2_im;
    v4f s1_re = group->s1_re, s1_im = group->s1_im, s2_re = group->s2_re, s2_im = group->s2_im;
    v4f y_im = group->y_im, down_im = group->down_im, sign1 = group->sign1, sign2 = group->sign2;

    for (int i = 0; i < count; i++) {
        const v4f in = splat(x[i]);
        const v4f im_before = y_im;
        const v4f re = s2_re + d0 * in;
        y_im = s2_im;
        s2_re = s1_re + d1_re * in - (c1_re * re - c1_im * y_im);
        s2_im = s1_im + d1_im * in - (c1_re * y_im + c1_im * re);
        s1_re = d2_re * in - (c2_re * re - c2_im * y_im);
        s1_im = d2_im * in - (c2_re * y_im + c2_im * re);
        sign1 = (v4f)((v4i)sign1 ^ crossing(re, y_im, im_before));

        if (with_up)
            up[i] += (re * re - y_im * y_im) * inverse_root(re * re + y_im * y_im);

        if (with_down1 || with_down2) {
            v4f half_re, half_im;
            half_angle(re, y_im, &half_re, &half_im);
            half_re *= sign1;
            half_im *= sign1;
            if (with_down1)
                down1[i] += half_re;
            if (with_down2) {
                sign2 = (v4f)((v4i)sign2 ^ crossing(half_re, half_im, down_im));
                v4f quarter_re, quarter_im;
                half_angle(half_re, half_im, &quarter_re, &quarter_im);
                down2[i] += sign2 * quarter_re;
            }
            down_im = half_im;
        }
    }

    group->s1_re = s1_re;
    group->s1_im = s1_im;
    group->s2_re = s2_re;
    group->s2_im = s2_im;
    group->y_im = y_im;
    group->down_im = down_im;
    group->sign1 = sign1;
    group->sign2 = sign2;
}

#define VOICES_CASE(flags, a, b, c)                                                                                     \
    case flags:                                                                                                         \
        for (int g = 0; g < self->groups; g++)                                                                          \
            group_run(&self->group[g], x, count, up, down1, down2, a, b, c);                                            \
        break

// The sum of the voices of all the bands, each at its level, into `mix`
static void bank_run(LtEngine *self, const float *x, int count, float level[LT_VOICES][CHUNKS], int voices, float *mix)
{
    v4f down2[CHUNKS], down1[CHUNKS], up[CHUNKS];
    memset(down2, 0, (size_t)count * sizeof(v4f));
    memset(down1, 0, (size_t)count * sizeof(v4f));
    memset(up, 0, (size_t)count * sizeof(v4f));

    switch (voices) {
        VOICES_CASE(0, false, false, false);
        VOICES_CASE(1, false, false, true);
        VOICES_CASE(2, false, true, false);
        VOICES_CASE(3, false, true, true);
        VOICES_CASE(4, true, false, false);
        VOICES_CASE(5, true, false, true);
        VOICES_CASE(6, true, true, false);
    default:
        for (int g = 0; g < self->groups; g++)
            group_run(&self->group[g], x, count, up, down1, down2, true, true, true);
        break;
    }

    for (int i = 0; i < count; i++) {
        const v4f sum = down2[i] * splat(level[LT_DOWN2][i]) + down1[i] * splat(level[LT_DOWN1][i])
                      + up[i] * splat(level[LT_UP1][i]);
        mix[i] = (sum[0] + sum[1]) + (sum[2] + sum[3]);
    }
}

// ---------------------------------------------------------------------------------------------------------------------

void lt_reset(LtEngine *self)
{
    for (int g = 0; g < self->groups; g++) {
        Group *group = &self->group[g];
        group->s1_re = group->s1_im = group->s2_re = group->s2_im = splat(0.0f);
        group->y_im = group->down_im = splat(0.0f);
        group->sign1 = group->sign2 = splat(1.0f);
    }
    memset(&self->decimator1, 0, sizeof(Ring));
    memset(&self->decimator2, 0, sizeof(Ring));
    memset(&self->interpolator1, 0, sizeof(Ring));
    memset(&self->interpolator2, 0, sizeof(Ring));
    self->eq1.x1 = self->eq1.x2 = self->eq1.y1 = self->eq1.y2 = 0.0f;
    self->eq2.x1 = self->eq2.x2 = self->eq2.y1 = self->eq2.y2 = 0.0f;
    memset(self->input, 0, sizeof(self->input));
    memset(self->block, 0, sizeof(self->block));
    self->filled = 0;
    self->level[0] = self->level[1] = self->level[2] = 0.0f;
    self->heard = 0;
    self->noise = 1;
}

LtEngine *lt_new(double sample_rate, const LtTuning *tuning)
{
    // vectors need an alignment that malloc does not promise on every system
    void *memory = calloc(1, sizeof(LtEngine) + 63);
    if (!memory)
        return NULL;
    LtEngine *self = (LtEngine *)(((uintptr_t)memory + 63) & ~(uintptr_t)63);
    self->memory = memory;
    self->tuning = *tuning;
    if (self->tuning.bands < LANES)
        self->tuning.bands = LANES;
    if (self->tuning.bands > LT_MAX_BANDS)
        self->tuning.bands = LT_MAX_BANDS;
    self->tuning.bands -= self->tuning.bands % LANES;
    self->groups = self->tuning.bands / LANES;

    Filters *f = &self->filters;
    if (self->tuning.minimum_phase) {
        f->decimator1 = minimum_decimator1;
        f->decimator2 = minimum_decimator2;
        f->interpolator1a = minimum_interpolator1a;
        f->interpolator1b = minimum_interpolator1b;
        f->interpolator2[0] = minimum_interpolator2a;
        f->interpolator2[1] = minimum_interpolator2b;
        f->interpolator2[2] = minimum_interpolator2c;
    } else {
        f->decimator1 = linear_decimator1;
        f->decimator2 = linear_decimator2;
        f->interpolator1a = linear_interpolator1a;
        f->interpolator1b = linear_interpolator1b;
        f->interpolator2[0] = linear_interpolator2a;
        f->interpolator2[1] = linear_interpolator2b;
        f->interpolator2[2] = linear_interpolator2c;
        f->delay_decimator1 = LINEAR_DELAY_DECIMATOR1;
        f->delay_decimator2 = LINEAR_DELAY_DECIMATOR2;
        f->delay_interpolator1 = LINEAR_DELAY_INTERPOLATOR1;
        f->delay_interpolator2 = LINEAR_DELAY_INTERPOLATOR2;
    }

    bank_design(self, (float)sample_rate / FACTOR);
    shelf_design(&self->eq1, 1, -11.0, 140.0, sample_rate);
    shelf_design(&self->eq2, 0, 5.0, 160.0, sample_rate);
    lt_reset(self);
    return self;
}

void lt_free(LtEngine *self)
{
    if (self)
        free(self->memory);
}

// 0 for what would stay in the filters for ever (not a number, infinite): looked at as bits, because -ffast-math lets the
// compiler assume there is no such thing
static inline float usable(float x)
{
    uint32_t bits;
    memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

void lt_process(LtEngine *self, const float levels[LT_VOICES], float ramp, const float *in, float *wet, uint32_t samples)
{
    while (samples > 0) {
        const uint32_t size = samples < CHUNKS * FACTOR ? samples : CHUNKS * FACTOR;
        float x[CHUNKS], mix[CHUNKS], level[LT_VOICES][CHUNKS];
        int count = 0;
        uint32_t filled = self->filled;

        // The input, six samples into one of the bank
        for (uint32_t i = 0; i < size; i++) {
            for (int v = 0; v < LT_VOICES; v++)
                self->level[v] += ramp * (levels[v] - self->level[v]);
            float sample = usable(in[i]);
            // In digital silence after a sound the filters would decay into numbers that are very slow on some
            // processors: a noise at -180 dB keeps them away. Nothing is added before the first sound
            if (fabsf(sample) >= 1e-9f) {
                self->heard = 1;
            } else if (self->heard) {
                self->noise = self->noise * 196314165u + 907633515u;
                sample = (self->noise & 0x80000000u) ? 1e-9f : -1e-9f;
            }
            self->input[filled] = sample;
            if (++filled == FACTOR) {
                filled = 0;
                for (int v = 0; v < LT_VOICES; v++)
                    level[v][count] = self->level[v];
                x[count++] = decimate(self, self->input);
            }
        }

        // The voices that are heard now or are on their way
        int voices = 0;
        for (int v = 0; v < LT_VOICES; v++) {
            if (levels[v] <= 0.0f && fabsf(self->level[v]) < SILENT && (count == 0 || fabsf(level[v][0]) < SILENT))
                self->level[v] = 0.0f;
            else
                voices |= v == LT_UP1 ? 4 : (v == LT_DOWN1 ? 2 : 1);
        }
        if (count > 0)
            bank_run(self, x, count, level, voices, mix);

        // The output: each sample of the bank back into six
        filled = self->filled;
        for (uint32_t i = 0, next = 0; i < size; i++) {
            if (++filled == FACTOR) {
                filled = 0;
                interpolate(self, mix[next++]);
            }
            wet[i] = self->block[filled];
        }
        self->filled = filled;

        in += size;
        wet += size;
        samples -= size;
    }
}
