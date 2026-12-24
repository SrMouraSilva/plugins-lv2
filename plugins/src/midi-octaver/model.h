// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The note model of Range Octaver MIDI, one frame at a time: the network of tools/midi-test/model.py, whose weights are in
// weights.h (written by tools/midi-test/export.py). Every convolution looks only at the past, so each layer keeps the
// few frames of its input that it still needs and nothing is computed twice.
#ifndef MIDI_OCTAVER_MODEL_H
#define MIDI_OCTAVER_MODEL_H

typedef struct MoModel MoModel;

MoModel *mo_model_new(void);
void mo_model_free(MoModel *self);
void mo_model_reset(MoModel *self);

// `features`: one frame of features.h (MO_PLANES x MO_BINS). `active` and `onset` receive MO_NOTES values from 0 to 1:
// how sure the model is that each note sounds and that it has just started. Real-time safe, about a million
// multiplications.
void mo_model_run(MoModel *self, const float *features, float *active, float *onset);

#endif
