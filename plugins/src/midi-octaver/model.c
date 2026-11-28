// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
#include "model.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "features.h"
#include "notes.h"
#include "weights.h"

// The shape of the network (tools/midi-test/model.py): weights.h is checked against it below
#define HARMONICS 6
#define INPUTS (MO_PLANES * HARMONICS)
#define WIDTH (MO_NOTES * MO_BINS_PER_SEMITONE)
// zeros beside each row, so that a filter can read past the ends
#define EDGE 2
#define ROW (WIDTH + 2 * EDGE)
#define SPAN_EDGE (CONTEXT_SPAN / 2)
#define LONG_ROW (MO_NOTES + 2 * SPAN_EDGE)

// frames of history each layer keeps of its input: (kernel in time - 1) * dilation + 1
#define NEAR1_FRAMES 3
#define NEAR2_FRAMES 5
#define NOTES_FRAMES 3
#define ALONG_FRAMES 5
#define LATER_FRAMES 17

_Static_assert(sizeof(MO_NEAR1_W) == sizeof(float) * CHANNELS * INPUTS * 3 * 5, "weights of another network");
_Static_assert(sizeof(MO_ALONG_W) == sizeof(float) * CONTEXT * 2 * CONTEXT_SPAN, "weights of another network");

// the first filter of each note's own harmonic (features.h: MO_FIRST_NOTE); a third of a semitone below the note
#define FIRST_BIN (MO_BINS_PER_SEMITONE * (MO_LOW_NOTE - MO_FIRST_NOTE) - 1)
// harmonics 1/2, 1, 2, 3, 4, 5 as distances in filters: round(36 * log2(h))
static const int OFFSETS[HARMONICS] = {-36, 0, 36, 57, 72, 84};

struct MoModel {
    float in[NEAR1_FRAMES][INPUTS][ROW];
    float near1[NEAR2_FRAMES][CHANNELS][ROW];
    float near2[NOTES_FRAMES][CHANNELS][WIDTH];
    float notes[ALONG_FRAMES][CONTEXT][LONG_ROW];
    float mixed[LATER_FRAMES][CONTEXT][MO_NOTES];
    unsigned frame;
};

MoModel *mo_model_new(void)
{
    return calloc(1, sizeof(MoModel));
}

void mo_model_free(MoModel *self)
{
    free(self);
}

void mo_model_reset(MoModel *self)
{
    memset(self, 0, sizeof(MoModel));
}

// The slot of the frame `back` frames ago in a history of `size`
static inline unsigned slot(const MoModel *self, unsigned back, unsigned size)
{
    return (self->frame + size - back) % size;
}

// out += the correlation of five weights with a row; `in` points at the sample under the first weight
static inline void filter5(float *restrict out, const float *restrict in, const float *restrict w)
{
    const float a = w[0], b = w[1], c = w[2], d = w[3], e = w[4];
    for (int f = 0; f < WIDTH; f++)
        out[f] += a * in[f] + b * in[f + 1] + c * in[f + 2] + d * in[f + 3] + e * in[f + 4];
}

// A layer of 3 frames by 5 filters with the width kept (near1 and near2)
static void near_layer(float out[CHANNELS][ROW], const float *const taps[3], int inputs, const float *w,
                       const float *bias)
{
    for (int o = 0; o < CHANNELS; o++) {
        float sum[WIDTH];
        for (int f = 0; f < WIDTH; f++)
            sum[f] = bias[o];
        for (int i = 0; i < inputs; i++)
            for (int t = 0; t < 3; t++)
                filter5(sum, taps[t] + i * ROW, w + ((o * inputs + i) * 3 + t) * 5);
        for (int f = 0; f < WIDTH; f++)
            out[o][EDGE + f] = sum[f] > 0.0f ? sum[f] : 0.0f;
    }
}

void mo_model_run(MoModel *self, const float *features, float *active, float *onset)
{
    // harmonic stacking: the harmonics of each note laid on top of it
    float(*in)[ROW] = self->in[slot(self, 0, NEAR1_FRAMES)];
    for (int h = 0; h < HARMONICS; h++) {
        for (int p = 0; p < MO_PLANES; p++) {
            float *row = in[h * MO_PLANES + p] + EDGE;
            const int first = FIRST_BIN + OFFSETS[h];
            for (int f = 0; f < WIDTH; f++) {
                const int bin = first + f;
                row[f] = bin >= 0 && bin < MO_BINS ? features[p * MO_BINS + bin] : 0.0f;
            }
        }
    }

    const float *taps[3];
    for (int t = 0; t < 3; t++)
        taps[t] = &self->in[slot(self, 2 - t, NEAR1_FRAMES)][0][0];
    near_layer(self->near1[slot(self, 0, NEAR2_FRAMES)], taps, INPUTS, MO_NEAR1_W, MO_NEAR1_B);

    float near2[CHANNELS][ROW];
    for (int t = 0; t < 3; t++)
        taps[t] = &self->near1[slot(self, 2 * (2 - t), NEAR2_FRAMES)][0][0];
    near_layer(near2, taps, CHANNELS, MO_NEAR2_W, MO_NEAR2_B);
    for (int c = 0; c < CHANNELS; c++)
        memcpy(self->near2[slot(self, 0, NOTES_FRAMES)][c], near2[c] + EDGE, sizeof(float) * WIDTH);

    // from thirds of a semitone to notes
    float(*notes)[LONG_ROW] = self->notes[slot(self, 0, ALONG_FRAMES)];
    for (int o = 0; o < CONTEXT; o++) {
        float sum[MO_NOTES];
        for (int n = 0; n < MO_NOTES; n++)
            sum[n] = MO_NOTES_B[o];
        for (int i = 0; i < CHANNELS; i++) {
            for (int t = 0; t < 3; t++) {
                const float *row = self->near2[slot(self, 2 - t, NOTES_FRAMES)][i];
                const float *w = MO_NOTES_W + ((o * CHANNELS + i) * 3 + t) * 3;
                const float a = w[0], b = w[1], c = w[2];
                for (int n = 0; n < MO_NOTES; n++)
                    sum[n] += a * row[3 * n] + b * row[3 * n + 1] + c * row[3 * n + 2];
            }
        }
        for (int n = 0; n < MO_NOTES; n++)
            notes[o][SPAN_EDGE + n] = sum[n] > 0.0f ? sum[n] : 0.0f;
    }

    // along the pitch, channel by channel
    float along[CONTEXT][MO_NOTES];
    for (int c = 0; c < CONTEXT; c++) {
        for (int n = 0; n < MO_NOTES; n++)
            along[c][n] = MO_ALONG_B[c];
        for (int t = 0; t < 2; t++) {
            const float *row = self->notes[slot(self, 4 * (1 - t), ALONG_FRAMES)][c];
            const float *w = MO_ALONG_W + (c * 2 + t) * CONTEXT_SPAN;
            for (int k = 0; k < CONTEXT_SPAN; k++) {
                const float weight = w[k];
                for (int n = 0; n < MO_NOTES; n++)
                    along[c][n] += weight * row[n + k];
            }
        }
    }

    // the channels mixed, added to what came in
    float(*mixed)[MO_NOTES] = self->mixed[slot(self, 0, LATER_FRAMES)];
    for (int o = 0; o < CONTEXT; o++) {
        float sum[MO_NOTES];
        for (int n = 0; n < MO_NOTES; n++)
            sum[n] = MO_MIX_B[o];
        for (int i = 0; i < CONTEXT; i++) {
            const float weight = MO_MIX_W[o * CONTEXT + i];
            for (int n = 0; n < MO_NOTES; n++)
                sum[n] += weight * along[i][n];
        }
        for (int n = 0; n < MO_NOTES; n++)
            mixed[o][n] = notes[o][SPAN_EDGE + n] + (sum[n] > 0.0f ? sum[n] : 0.0f);
    }

    // further back in time, added again
    float last[CONTEXT][MO_NOTES];
    for (int o = 0; o < CONTEXT; o++) {
        float sum[MO_NOTES];
        for (int n = 0; n < MO_NOTES; n++)
            sum[n] = MO_LATER_B[o];
        for (int i = 0; i < CONTEXT; i++) {
            for (int t = 0; t < 3; t++) {
                const float weight = MO_LATER_W[(o * CONTEXT + i) * 3 + t];
                const float *row = self->mixed[slot(self, 8 * (2 - t), LATER_FRAMES)][i];
                for (int n = 0; n < MO_NOTES; n++)
                    sum[n] += weight * row[n];
            }
        }
        for (int n = 0; n < MO_NOTES; n++)
            last[o][n] = mixed[o][n] + (sum[n] > 0.0f ? sum[n] : 0.0f);
    }

    for (int o = 0; o < 2; o++) {
        float *result = o ? onset : active;
        for (int n = 0; n < MO_NOTES; n++)
            result[n] = MO_OUT_B[o];
        for (int i = 0; i < CONTEXT; i++) {
            const float weight = MO_OUT_W[o * CONTEXT + i];
            for (int n = 0; n < MO_NOTES; n++)
                result[n] += weight * last[i][n];
        }
        for (int n = 0; n < MO_NOTES; n++)
            result[n] = 1.0f / (1.0f + expf(-result[n]));
    }

    // 3 * 5 * 17: after this many frames every history is where it started
    self->frame = (self->frame + 1) % (NEAR1_FRAMES * NEAR2_FRAMES * LATER_FRAMES);
}
