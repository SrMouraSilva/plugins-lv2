// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The note detector of Range Octaver MIDI as a whole: audio in, the starts and ends of notes out. It chains the spectrum
// (features.h), the network (model.h) and the note states (notes.h). For who plays one note at a time there is another
// detector, sooner and lighter (single.h), chosen with mo_engine_single. No LV2 here.
#ifndef MIDI_OCTAVER_ENGINE_H
#define MIDI_OCTAVER_ENGINE_H

#include <stdbool.h>
#include <stdint.h>

#include "notes.h"

typedef struct {
    uint8_t note;       // MIDI
    uint8_t on;
    uint8_t velocity;   // of a start: from the level of the note, 1 to 127
    uint8_t likely;     // 1: of the second list, of notes believed more easily and followed longer, for the filter
} MoEvent;

// Events `emit` gets at most at once: those of both lists
#define MO_MAX_EMITTED (2 * MO_MAX_EVENTS)

typedef void (*MoEmit)(void *context, const MoEvent *events, int count);

typedef struct MoEngine MoEngine;

MoEngine *mo_engine_new(double sample_rate);
void mo_engine_free(MoEngine *self);
void mo_engine_reset(MoEngine *self);

// How easily a note is believed: 0 to 1, 0.5 is what was found best on the validation recordings
void mo_engine_sensitivity(MoEngine *self, float sensitivity);

// One note at a time instead of the network. A change starts the detector afresh: what sounded is not ended by it
void mo_engine_single(MoEngine *self, bool single);

// The samples of a frame (10 ms, 5 ms for one note at a time): there is something new to say at each multiple of it since the start or the last reset
uint32_t mo_engine_frame_samples(const MoEngine *self, bool single);

// Takes the audio, any number of samples, and calls `emit` for every frame that starts or ends notes. Real-time
// safe; the cost comes in lumps, once a frame (see tools/midi-test/README.md).
void mo_engine_process(MoEngine *self, const float *in, uint32_t samples, MoEmit emit, void *context);

#endif
