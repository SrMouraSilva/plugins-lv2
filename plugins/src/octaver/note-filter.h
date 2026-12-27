// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Separates the notes of a range from the others at their own pitch, from the bands of octaver-dsp.c and the notes that
// are likely to be sounding. Two things:
//
// 1. Fixed weights with which the bands add up to the input again, a few milliseconds late. They are fitted once, when the
//    bank is made.
// 2. For each band, a small filter over its present and its past (three taps, 5 ms apart). Where the harmonics of the
//    likely notes are is known; how strong each one is is fitted to the power of the bands; from both follows the filter
//    that best keeps what belongs to the notes of the range and cancels the rest (a Wiener filter). A harmonic that a note
//    of the range shares with another is let through in part. What no note explains follows the rule of the caller.
//
// A note in the list that does not sound gets no power and does no harm, so the list may be generous, unless it is at a
// harmonic of another note: the two cannot be told apart, and each gets a part of it.
#ifndef NOTE_FILTER_H
#define NOTE_FILTER_H

#include <stdbool.h>
#include <stdint.h>

// Notes looked at in one update; more are ignored
#define NOTE_FILTER_NOTES 12

typedef struct NoteFilter NoteFilter;

typedef struct {
    uint8_t note;            // MIDI
    bool inside;             // to be kept
} NoteFilterNote;

// The bank: `bands` filters, each `stages` times gain / (1 - pole * z^-1). NULL when there is no memory
NoteFilter *note_filter_new(float rate, int bands, int stages, const float *centre, const float *pole_re,
                            const float *pole_im, const float *gain);
void note_filter_free(NoteFilter *self);
void note_filter_reset(NoteFilter *self);
// Forgets what one band did
void note_filter_clear_band(NoteFilter *self, int band);

// New filters for the bands from `first` to `last` - 1, reached little by little during the next `samples` samples.
// `power`: of each band. `rule`: how much of a band is heard where no note explains it (0 to 1). `keep(context, note)`: how
// much of a partial at that pitch (MIDI, fractional) is heard when it belongs to a note of the range. Real-time safe.
void note_filter_update(NoteFilter *self, int first, int last, const float *power, const float *rule,
                        const NoteFilterNote *notes, int count, float (*keep)(const void *context, float note),
                        const void *context, int samples);

// How late the bands add up to the input, in seconds
double note_filter_delay(void);

// One sample of the bands in, one of the separated range out
float note_filter_run(NoteFilter *self, int first, int last, const float *restrict re, const float *restrict im);

// Whether the band is still heard
bool note_filter_hears(const NoteFilter *self, int band);

#endif
