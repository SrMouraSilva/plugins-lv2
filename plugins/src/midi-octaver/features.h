// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// What the note model of Range Octaver MIDI listens to: a causal, short-window spectrum on a third-of-a-semitone scale,
// one frame every 10 ms. The same code makes the features the model is trained on (tools/midi-test) and the ones the
// plugin computes, so the two cannot differ.
//
// The role of the constant-Q transform of Spotify's basic-pitch is played here by a bank of complex one-pole filters
// whose windows are far shorter (a few tens of milliseconds, not several hundred at the low notes), so that a note can be
// told soon after it starts. What that costs in resolution is partly won back by a second view in which the energy of
// each filter is moved to the frequency the filter measures (reassignment).
#ifndef MIDI_OCTAVER_FEATURES_H
#define MIDI_OCTAVER_FEATURES_H

#include <stdint.h>

#define MO_BINS_PER_SEMITONE 3
// The first filter: MIDI note 16 (20.6 Hz), below the sub-harmonic of the lowest note that is looked for
#define MO_FIRST_NOTE 16
// Filters, up to MIDI note 116 (about 6.6 kHz), the fifth harmonic and more of the highest notes
#define MO_BINS 300
// Two views of the spectrum: the energy of the filters, and the same moved to the frequencies they measure
#define MO_PLANES 2
// Frames a second
#define MO_FRAME_RATE 100

typedef struct MoFeatures MoFeatures;

MoFeatures *mo_features_new(double sample_rate);
void mo_features_free(MoFeatures *self);
void mo_features_reset(MoFeatures *self);

// Feeds samples until a frame is complete or the input ends. Returns how many samples were taken; *ready says whether
// `frame` (MO_PLANES x MO_BINS values from 0 to 1, plane after plane) was written. Real-time safe.
uint32_t mo_features_process(MoFeatures *self, const float *in, uint32_t samples, float *frame, int *ready);

// How many samples of the input a frame takes: they are complete at the multiples of it since the start or the last reset
uint32_t mo_features_frame_samples(const MoFeatures *self);

// How much the fundamental of each of `count` notes from `first` (MIDI) rose in the last frame: dB above the lowest of the
// MO_RISE_FRAMES frames before it, 0 when it fell. A string struck again while it sounds shows here.
#define MO_RISE_FRAMES 5
void mo_features_rise(const MoFeatures *self, int first, int count, float *rise);

// The level of the loudest filter of the last frames, in dB (what the frame values are relative to)
float mo_features_reference(const MoFeatures *self);

#endif
