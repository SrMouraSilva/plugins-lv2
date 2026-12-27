// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Range Octaver MIDI: the LV2 plugin. It separates the notes of a range from the rest, gives them octaves, and sends
// the notes it hears as MIDI.
//
// Two paths. The sound goes through the filter bank of Range Octaver (octaver/octaver-dsp.c) in run(), a few
// milliseconds late. The note detector (midi-octaver/engine.c: a spectrum and a small neural network) runs aside, in
// the host's LV2 worker thread (for one note at a time, midi-octaver/single.c instead), so that it never takes time from the audio thread; what it finds comes back some tens of
// milliseconds later, drives the MIDI output and refines the separation. A late or slow detector costs a refinement,
// never an audio block. In a host without a worker the detector runs inside run().
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <lv2/lv2plug.in/ns/ext/atom/forge.h>
#include <lv2/lv2plug.in/ns/ext/midi/midi.h>
#include <lv2/lv2plug.in/ns/ext/urid/urid.h>
#include <lv2/lv2plug.in/ns/ext/worker/worker.h>
#include <lv2/lv2plug.in/ns/lv2core/lv2.h>

#include "hmi/range-octaver-widgets.h"
#include "midi-octaver/engine.h"
#include "midi-octaver/notes.h"
#include "octaver/octaver-dsp.h"

#define PLUGIN_URI "http://srmourasilva.github.io/plugins/range-octaver-midi"

// Samples handled at a time
#define CHUNK 128
// A level port at its minimum is silence
#define SILENT_DB -60.0f
// The audio waiting for the detector: a power of two, a third of a second at 48 kHz
#define RING 16384
// MIDI messages that can wait for the next block
#define QUEUE 128
// The direct sound that fades: how the direct sound leaves when its MIDI note has gone out and comes back at the next pick
#define HAND_DOWN_MS 12.0f
#define HAND_UP_MS 1.0f
// A pick: the power of the last HAND_FAST_MS this many times that of the last HAND_SLOW_MS, and over a floor (-50 dBFS)
#define HAND_FAST_MS 3.0f
#define HAND_SLOW_MS 40.0f
#define HAND_RISE 4.0f
#define HAND_FLOOR 1e-5f
// The direct sound waits this long for the note of a pick
#define HAND_WAIT_MS 120.0f
// The detected notes of the range shown by output ports
#define SHOWN 6

// The indices of range-octaver-midi.ttl
typedef enum {
    PORT_IN,
    PORT_OUT,
    PORT_OCTAVE_OUT,
    PORT_RANGE_OUT,
    PORT_MIDI_OUT,
    PORT_ENABLED,
    PORT_RANGE_LOW,
    PORT_RANGE_HIGH,
    PORT_TAKE,
    PORT_DETECTION,
    PORT_HARMONICS,
    PORT_DIRECT,
    PORT_RANGE_LEVEL,
    PORT_DOWN1,
    PORT_DOWN2,
    PORT_UP1,
    PORT_TONE,
    PORT_SPLIT,
    PORT_MIDI_NOTES,
    PORT_MIDI_CHANNEL,
    PORT_MIDI_TRANSPOSE,
    PORT_MIDI_VELOCITY,
    PORT_SENSITIVITY,
    PORT_MAP_VIEW,             // how the pedal draws the notes: nothing here depends on it
    PORT_LOWEST_NOTE,
    PORT_NOTE_1,
    PORT_HEAVY = PORT_NOTE_1 + SHOWN,   // new ports go at the end: the others are in pedalboards
    PORT_MODE,
    PORT_DIRECT_SOUND,
    PORT_COUNT
} PortIndex;

typedef enum { MIDI_OFF, MIDI_RANGE, MIDI_ALL } MidiNotes;
// The scale points of `take`, `mode` and `direct_sound`
typedef enum { TAKE_ALL, TAKE_LOWEST } Take;
// (from Single on, one note at a time: Quick and Vintage make its octaves down sooner)
typedef enum { MODE_CHORDS, MODE_SINGLE, MODE_QUICK, MODE_VINTAGE } Mode;
typedef enum { DIRECT_FULL, DIRECT_NO_RANGE, DIRECT_FADES } DirectSound;

// The two threads share the ring (see below) and these two words
#define SHARED_READ(word) __atomic_load_n(&(word), __ATOMIC_ACQUIRE)
#define SHARED_WRITE(word, value) __atomic_store_n(&(word), value, __ATOMIC_RELEASE)

// A request to the worker: detect the notes of the ring from `from` to `upto`
typedef struct {
    uint32_t from, upto;
    uint32_t generation;
    float sensitivity;
    uint8_t single;            // one note at a time
    uint8_t reset;             // what came before is not what comes now
} Request;

// What the worker answers: the notes of one frame. Only the events there are are sent
typedef struct {
    uint32_t generation;
    uint32_t count;
    MoEvent events[MO_MAX_EMITTED];
} Reply;

typedef struct {
    void *ports[PORT_COUNT];
    Octaver *octaver;
    MoEngine *engine;          // the worker's, or run()'s when there is no worker
    float sample_rate;
    float ramp;                // one-pole coefficient of the gains
    float direct, range_gain;
    float octave_in_main;      // 0 when split off
    float on;                  // 0 bypassed, 1 on
    float without_range;       // 0: the direct sound is the input, 1: the input without the range
    // the direct sound handed over to the synth
    float hand;                // its gain: 1 heard, 0 handed over
    float hand_down, hand_up, hand_fast, hand_slow; // one-pole coefficients
    float power_fast, power_slow;
    bool hand_armed;
    int hand_wait;             // samples left in which the note of a pick may come
    int sent;                  // MIDI notes sounding
    float tone_hz;
    float b0, a1, a2;
    float z1, z2;

    LV2_Worker_Schedule *schedule;
    LV2_Atom_Forge forge;
    LV2_URID midi_event;

    // The ring: written by run(), read by the worker between `from` and `upto` of a request, which run() leaves alone
    // until the worker says it is done by writing `upto` into `done` (not by an answer: a host drops answers when its
    // buffer is full, and one lost would stop the detector for good)
    float ring[RING];
    uint32_t written, asked;
    uint32_t frame;            // samples of a frame of the detector
    uint32_t next_frame;       // where in the ring's count the next frame that was not asked for is complete
    uint32_t done;             // shared: written by the worker
    uint32_t lost;             // shared: an answer with notes could not be sent
    bool busy;                 // a request is with the worker
    bool restart;              // the next request starts the detector afresh
    bool rewind;               // and the ring starts again, once nothing reads it
    bool detecting;
    bool single;
    uint32_t generation;       // of the notes: answers of an older one are ignored
    LV2_Worker_Respond_Function respond;
    LV2_Worker_Respond_Handle respond_handle;
    uint32_t work_generation;

    // What the detector says, as run() knows it
    OctaverNotes notes;
    uint8_t velocity[128];
    // MIDI notes sent and not yet ended: channel + 1 and note, by detected note
    uint8_t sent_channel[128], sent_note[128];
    uint8_t queue[QUEUE][3];
    int queued;

    // the settings of this block, for the notes
    bool enabled;
    bool lowest_only;
    MidiNotes midi_notes;
    int channel, transpose, fixed_velocity;
    int low, high;

    RangeOctaverWidgets widgets;
} RangeOctaverMidi;

static LV2_Handle instantiate(const LV2_Descriptor *descriptor, double rate, const char *bundle_path,
                              const LV2_Feature *const *features)
{
    LV2_URID_Map *map = NULL;
    LV2_Worker_Schedule *schedule = NULL;
    for (int i = 0; features[i]; i++) {
        if (strcmp(features[i]->URI, LV2_URID__map) == 0)
            map = features[i]->data;
        else if (strcmp(features[i]->URI, LV2_WORKER__schedule) == 0)
            schedule = features[i]->data;
    }
    if (!map)
        return NULL;
    RangeOctaverMidi *self = calloc(1, sizeof(RangeOctaverMidi));
    if (!self)
        return NULL;
    self->octaver = octaver_new(rate, NULL);
    self->engine = mo_engine_new(rate);
    if (!self->octaver || !self->engine || !octaver_with_range(self->octaver)) {
        octaver_free(self->octaver);
        mo_engine_free(self->engine);
        free(self);
        return NULL;
    }
    self->schedule = schedule;
    self->frame = self->next_frame = mo_engine_frame_samples(self->engine, false);
    lv2_atom_forge_init(&self->forge, map);
    self->midi_event = map->map(map->handle, LV2_MIDI__MidiEvent);
    self->sample_rate = (float)rate;
    self->ramp = 1.0f - expf(-1000.0f / (5.0f * (float)rate)); // 5 ms
    self->hand_down = 1.0f - expf(-1000.0f / (HAND_DOWN_MS * (float)rate));
    self->hand_up = 1.0f - expf(-1000.0f / (HAND_UP_MS * (float)rate));
    self->hand_fast = 1.0f - expf(-1000.0f / (HAND_FAST_MS * (float)rate));
    self->hand_slow = 1.0f - expf(-1000.0f / (HAND_SLOW_MS * (float)rate));
    range_octaver_widgets_init(&self->widgets, features);
    return self;
}

static void connect_port(LV2_Handle instance, uint32_t port, void *data)
{
    RangeOctaverMidi *self = instance;
    if (port < PORT_COUNT)
        self->ports[port] = data;
}

static void activate(LV2_Handle instance)
{
    RangeOctaverMidi *self = instance;
    octaver_reset(self->octaver);
    self->direct = self->range_gain = 0.0f;
    self->octave_in_main = 0.0f;
    self->on = 0.0f;
    self->without_range = 0.0f;
    self->hand = 1.0f;
    self->power_fast = self->power_slow = 0.0f;
    self->hand_armed = true;
    self->hand_wait = self->sent = 0;
    self->tone_hz = 0.0f;
    self->z1 = self->z2 = 0.0f;
    self->generation++;
    self->restart = self->rewind = true;
    self->detecting = false;
    memset(&self->notes, 0, sizeof(self->notes));
    memset(self->sent_channel, 0, sizeof(self->sent_channel));
    self->queued = 0;
}

static float value(const RangeOctaverMidi *self, PortIndex port, float low, float high)
{
    const float v = *(const float *)self->ports[port];
    // (written this way round so that a value that is not a number becomes `low`)
    return v > low ? (v < high ? v : high) : low;
}

static int whole(const RangeOctaverMidi *self, PortIndex port, float low, float high)
{
    return (int)roundf(value(self, port, low, high));
}

static float gain_of(const RangeOctaverMidi *self, PortIndex port)
{
    const float db = value(self, port, SILENT_DB, 12.0f);
    return db <= SILENT_DB + 0.05f ? 0.0f : powf(10.0f, db / 20.0f);
}

static void design_tone(RangeOctaverMidi *self, float hz)
{
    self->tone_hz = hz;
    const float cutoff = fminf(hz, 0.45f * self->sample_rate);
    const float w = 2.0f * 3.14159265f * cutoff / self->sample_rate;
    const float alpha = sinf(w) * 0.70710678f; // Butterworth
    const float a0 = 1.0f + alpha;
    self->b0 = (1.0f - cosf(w)) / 2.0f / a0;
    self->a1 = -2.0f * cosf(w) / a0;
    self->a2 = (1.0f - alpha) / a0;
}

// -------------------------------------------------------------------------------------------------------------------
// MIDI

static bool queue_midi(RangeOctaverMidi *self, uint8_t status, uint8_t note, uint8_t velocity)
{
    if (self->queued >= QUEUE)
        return false;
    uint8_t *message = self->queue[self->queued++];
    message[0] = status;
    message[1] = note;
    message[2] = velocity;
    return true;
}

// Makes what was sent for one detected note agree with what should sound now
static void send_note(RangeOctaverMidi *self, int note)
{
    const int out = note + self->transpose;
    const bool inside = note >= self->low && note <= self->high;
    bool wanted = self->enabled && self->notes.sounding[note] && out >= 0 && out <= 127
        && (self->midi_notes == MIDI_ALL || (self->midi_notes == MIDI_RANGE && inside));
    // "Lowest" holds for the notes of the range sent as MIDI too
    if (wanted && self->midi_notes == MIDI_RANGE && self->lowest_only)
        for (int lower = self->low; lower < note && wanted; lower++)
            wanted = !self->notes.sounding[lower];

    if (self->sent_channel[note]
        && (!wanted || self->sent_note[note] != out || self->sent_channel[note] != self->channel)) {
        const uint8_t channel = (uint8_t)(self->sent_channel[note] - 1);
        if (queue_midi(self, (uint8_t)(0x80 | channel), self->sent_note[note], 0)) {
            self->sent_channel[note] = 0;
            self->sent--;
        }
    }
    if (wanted && !self->sent_channel[note]) {
        const int velocity = self->fixed_velocity ? self->fixed_velocity : self->velocity[note];
        if (queue_midi(self, (uint8_t)(0x90 | (self->channel - 1)), (uint8_t)out, (uint8_t)(velocity ? velocity : 1))) {
            self->sent_channel[note] = (uint8_t)self->channel;
            self->sent_note[note] = (uint8_t)out;
            self->sent++;
            self->hand_wait = 0;
        }
    }
}

// The notes of one frame of the detector, in order
static void apply(RangeOctaverMidi *self, const MoEvent *events, int count)
{
    for (int i = 0; i < count; i++) {
        const int note = events[i].note & 127;
        if (events[i].likely) {
            self->notes.likely[note] = events[i].on;
            continue;
        }
        self->notes.sounding[note] = events[i].on;
        if (events[i].on)
            self->velocity[note] = events[i].velocity;
        send_note(self, note);
    }
}

// What was heard no longer holds: the notes end, and answers on their way are not for what follows
static void forget_notes(RangeOctaverMidi *self)
{
    self->generation++;
    memset(&self->notes, 0, sizeof(self->notes));
    for (int note = 0; note < 128; note++)
        if (self->sent_channel[note])
            send_note(self, note);
}

static void apply_inline(void *context, const MoEvent *events, int count)
{
    apply(context, events, count);
}

static void write_midi(RangeOctaverMidi *self)
{
    LV2_Atom_Sequence *out = self->ports[PORT_MIDI_OUT];
    if (!out)
        return;
    const uint32_t capacity = out->atom.size;
    lv2_atom_forge_set_buffer(&self->forge, (uint8_t *)out, capacity);
    LV2_Atom_Forge_Frame frame;
    lv2_atom_forge_sequence_head(&self->forge, &frame, 0);
    int written = 0;
    for (; written < self->queued; written++) {
        // an event takes its time, its atom header and three bytes, padded: 24 bytes
        if (self->forge.offset + 24 > self->forge.size)
            break;
        lv2_atom_forge_frame_time(&self->forge, 0);
        lv2_atom_forge_atom(&self->forge, 3, self->midi_event);
        lv2_atom_forge_write(&self->forge, self->queue[written], 3);
    }
    lv2_atom_forge_pop(&self->forge, &frame);
    memmove(self->queue, self->queue + written, sizeof(self->queue[0]) * (size_t)(self->queued - written));
    self->queued -= written;
}

// -------------------------------------------------------------------------------------------------------------------
// The worker

static void emit_reply(void *context, const MoEvent *events, int count)
{
    RangeOctaverMidi *self = context;
    Reply reply = {.generation = self->work_generation, .count = (uint32_t)count};
    memcpy(reply.events, events, sizeof(MoEvent) * (size_t)count);
    const uint32_t size = (uint32_t)(offsetof(Reply, events) + sizeof(MoEvent) * (size_t)count);
    if (self->respond(self->respond_handle, size, &reply) != LV2_WORKER_SUCCESS)
        SHARED_WRITE(self->lost, 1u);
}

static LV2_Worker_Status work(LV2_Handle instance, LV2_Worker_Respond_Function respond, LV2_Worker_Respond_Handle handle,
                              uint32_t size, const void *data)
{
    RangeOctaverMidi *self = instance;
    if (size != sizeof(Request))
        return LV2_WORKER_ERR_UNKNOWN;
    Request request;
    memcpy(&request, data, sizeof(request));

    self->respond = respond;
    self->respond_handle = handle;
    self->work_generation = request.generation;
    if (request.reset)
        mo_engine_reset(self->engine);
    mo_engine_single(self->engine, request.single);
    mo_engine_sensitivity(self->engine, request.sensitivity);
    for (uint32_t at = request.from; at != request.upto;) {
        const uint32_t index = at % RING;
        uint32_t length = request.upto - at;
        if (length > RING - index)
            length = RING - index;
        mo_engine_process(self->engine, self->ring + index, length, emit_reply, self);
        at += length;
    }
    SHARED_WRITE(self->done, request.upto);
    return LV2_WORKER_SUCCESS;
}

static LV2_Worker_Status work_response(LV2_Handle instance, uint32_t size, const void *body)
{
    RangeOctaverMidi *self = instance;
    Reply reply;
    if (size < offsetof(Reply, events) || size > sizeof(reply))
        return LV2_WORKER_ERR_UNKNOWN;
    memcpy(&reply, body, size);
    if (reply.generation == self->generation && self->detecting && reply.count <= MO_MAX_EMITTED
        && size >= offsetof(Reply, events) + sizeof(MoEvent) * reply.count)
        apply(self, reply.events, (int)reply.count);
    return LV2_WORKER_SUCCESS;
}

// 0 for what would stay in the followers for ever (not a number, infinite). Looked at as bits: with -ffast-math the
// compiler assumes such values do not exist
static inline float usable(float x)
{
    uint32_t bits;
    memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

// The gain of the direct sound when it covers for the synth: heard from a pick until the MIDI note of it goes out, and
// whenever no note is out. It hears the picks itself, at once: the detector is what it covers for
static inline float hand_over(RangeOctaverMidi *self, float x, bool wanted)
{
    const float y = usable(x), power = y * y + 1e-18f;
    self->power_fast += self->hand_fast * (power - self->power_fast);
    self->power_slow += self->hand_slow * (power - self->power_slow);
    if (self->power_fast < 0.5f * HAND_RISE * self->power_slow) {
        self->hand_armed = true;
    } else if (self->hand_armed && self->power_fast > HAND_RISE * self->power_slow && self->power_fast > HAND_FLOOR) {
        self->hand_armed = false;
        self->hand_wait = (int)(HAND_WAIT_MS * self->sample_rate / 1000.0f);
    }
    if (self->hand_wait > 0)
        self->hand_wait--;
    const bool away = wanted && self->sent > 0 && self->hand_wait == 0;
    self->hand += away ? self->hand_down * (0.0f - self->hand) : self->hand_up * (1.0f - self->hand);
    return self->hand;
}

// Hands the audio of this block to the detector and asks it for the notes
static void detect(RangeOctaverMidi *self, const float *in, uint32_t samples)
{
    const float sensitivity = value(self, PORT_SENSITIVITY, 0.0f, 100.0f) / 100.0f;
    if (!self->schedule) {
        if (self->restart) {
            mo_engine_reset(self->engine);
            forget_notes(self);
            self->restart = false;
        }
        mo_engine_single(self->engine, self->single);
        mo_engine_sensitivity(self->engine, sensitivity);
        mo_engine_process(self->engine, in, samples, apply_inline, self);
        return;
    }

    // the end of what was asked, once the worker has read it all
    uint32_t done = SHARED_READ(self->done);
    if (self->busy && done == self->asked)
        self->busy = false;
    if (SHARED_READ(self->lost)) {
        // notes were lost on the way: an end among them would leave a note hanging
        SHARED_WRITE(self->lost, 0u);
        self->restart = self->rewind = true;
        forget_notes(self);
    }
    if (!self->busy && self->rewind) {
        self->written = self->asked = 0;
        self->next_frame = self->frame;
        done = 0;
        SHARED_WRITE(self->done, 0u); // nobody else writes it now
        self->rewind = false;
    }
    // what the worker has not finished with starts where the last request ended
    const uint32_t freed = self->busy ? done : self->asked;
    if (samples > RING - (self->written - freed)) {
        // the detector is far behind (or the block is longer than the ring): it will start afresh
        if (!self->restart)
            forget_notes(self);
        self->restart = self->rewind = true;
        return;
    }
    for (uint32_t i = 0; i < samples; i++)
        self->ring[(self->written + i) % RING] = in[i];
    self->written += samples;

    // The detector is asked as soon as a frame is complete, not when a frame's worth of audio waits: blocks and frames do
    // not end together, and the notes would come up to a frame later. (The difference is signed: the count wraps.)
    // While a rewind is still due, what is in the ring is about to be dropped
    if (!self->busy && !self->rewind && (int32_t)(self->written - self->next_frame) >= 0) {
        if (self->restart)
            forget_notes(self);
        const Request request = {
            .from = self->asked,
            .upto = self->written,
            .generation = self->generation,
            .sensitivity = sensitivity,
            .single = self->single,
            .reset = self->restart,
        };
        if (self->schedule->schedule_work(self->schedule->handle, sizeof(request), &request) == LV2_WORKER_SUCCESS) {
            self->busy = true;
            self->restart = false;
            self->asked = self->written;
            while ((int32_t)(self->written - self->next_frame) >= 0)
                self->next_frame += self->frame;
        }
    }
}

// -------------------------------------------------------------------------------------------------------------------

// The note of the detector for one note at a time, as soon as it has an idea of it. 0: none
static int heard_note(const RangeOctaverMidi *self)
{
    for (int note = 1; note < 128; note++)
        if (self->notes.likely[note])
            return note;
    return 0;
}

static void run(LV2_Handle instance, uint32_t samples)
{
    RangeOctaverMidi *self = instance;
    const float *in = self->ports[PORT_IN];
    float *out = self->ports[PORT_OUT];
    float *octave_out = self->ports[PORT_OCTAVE_OUT];
    float *range_out = self->ports[PORT_RANGE_OUT];

    const bool enabled = value(self, PORT_ENABLED, 0.0f, 1.0f) > 0.5f;
    const bool smart = value(self, PORT_DETECTION, 0.0f, 1.0f) > 0.5f;
    const int low = whole(self, PORT_RANGE_LOW, 23.0f, 88.0f);
    const int high = whole(self, PORT_RANGE_HIGH, 23.0f, 88.0f);

    self->enabled = enabled;
    self->lowest_only = whole(self, PORT_TAKE, TAKE_ALL, TAKE_LOWEST) == TAKE_LOWEST;
    self->low = low < high ? low : high;
    self->high = low < high ? high : low;
    self->midi_notes = (MidiNotes)whole(self, PORT_MIDI_NOTES, MIDI_OFF, MIDI_ALL);
    self->channel = whole(self, PORT_MIDI_CHANNEL, 1.0f, 16.0f);
    self->transpose = whole(self, PORT_MIDI_TRANSPOSE, -36.0f, 36.0f);
    self->fixed_velocity = whole(self, PORT_MIDI_VELOCITY, 0.0f, 127.0f);

    // The detector runs while something uses it
    const Mode mode = (Mode)whole(self, PORT_MODE, MODE_CHORDS, MODE_VINTAGE);
    const bool single = mode != MODE_CHORDS;
    const bool detecting = smart || self->midi_notes != MIDI_OFF || mode >= MODE_QUICK;
    if (detecting != self->detecting || single != self->single) {
        self->detecting = detecting;
        self->single = single;
        self->frame = mo_engine_frame_samples(self->engine, single);
        self->restart = self->rewind = true;
        forget_notes(self);
    }
    // the settings may have changed what is sent
    for (int note = 0; note < 128; note++)
        if (self->sent_channel[note] || self->notes.sounding[note])
            send_note(self, note);
    if (detecting)
        detect(self, in, samples); // before the outputs are written: they may be the input

    const OctaverSettings settings = {
        .range_low = (float)low,
        .range_high = (float)high,
        .lowest_only = self->lowest_only,
        .down2 = gain_of(self, PORT_DOWN2),
        .down1 = gain_of(self, PORT_DOWN1),
        .up1 = gain_of(self, PORT_UP1),
        .notes = smart ? &self->notes : NULL,
        .harmonics = value(self, PORT_HARMONICS, 0.0f, 100.0f) / 100.0f,
        .heavy = value(self, PORT_HEAVY, 0.0f, 1.0f) > 0.5f,
        .divider = mode == MODE_QUICK ? DIVIDER_START : mode == MODE_VINTAGE ? DIVIDER_WHOLE : DIVIDER_OFF,
        .heard = mode >= MODE_QUICK ? heard_note(self) : 0,
    };
    const float tone = value(self, PORT_TONE, 100.0f, 4000.0f);
    if (tone != self->tone_hz)
        design_tone(self, tone);

    // Bypassed, "Out" is the input and the other outputs are silent. The processing goes on, so everything is there at
    // once when the effect comes back
    const float on = enabled ? 1.0f : 0.0f;
    const float direct = enabled ? gain_of(self, PORT_DIRECT) : 1.0f;
    const float range_gain = enabled ? gain_of(self, PORT_RANGE_LEVEL) : 0.0f;
    const DirectSound direct_sound = (DirectSound)whole(self, PORT_DIRECT_SOUND, DIRECT_FULL, DIRECT_FADES);
    const bool covering = enabled && direct_sound == DIRECT_FADES;
    // (without the notes there is only their fundamentals to take out: the sound stays whole)
    const float without_range = enabled && smart && direct_sound == DIRECT_NO_RANGE ? 1.0f : 0.0f;
    const float in_main = enabled && value(self, PORT_SPLIT, 0.0f, 1.0f) <= 0.5f ? 1.0f : 0.0f;

    float dry[CHUNK], octaves[CHUNK], separated[CHUNK], rest[CHUNK];
    for (uint32_t start = 0; start < samples; start += CHUNK) {
        const uint32_t size = samples - start < CHUNK ? samples - start : CHUNK;
        memcpy(dry, in + start, sizeof(float) * size);
        // computed while it is heard: the filters it needs are not free
        const bool with_rest = without_range > 0.0f || self->without_range > 0.0005f;
        if (!with_rest)
            self->without_range = 0.0f;
        octaver_process_split(self->octaver, &settings, dry, octaves, separated, with_rest ? rest : NULL, size);

        for (uint32_t i = 0; i < size; i++) {
            // tone, as a transposed direct form II (b = b0 * (1, 2, 1))
            const float v = octaves[i];
            const float low_passed = self->b0 * v + self->z1;
            self->z1 = 2.0f * self->b0 * v - self->a1 * low_passed + self->z2 + 1e-18f;
            self->z2 = self->b0 * v - self->a2 * low_passed;

            self->direct += self->ramp * (direct - self->direct);
            self->range_gain += self->ramp * (range_gain - self->range_gain);
            self->octave_in_main += self->ramp * (in_main - self->octave_in_main);
            self->on += self->ramp * (on - self->on);

            float own = dry[i];
            if (with_rest) {
                self->without_range += self->ramp * (without_range - self->without_range);
                own += self->without_range * (rest[i] - own);
            }
            const float wet = low_passed * self->on;
            out[start + i] = own * self->direct * hand_over(self, dry[i], covering) + wet * self->octave_in_main;
            octave_out[start + i] = wet;
            range_out[start + i] = separated[i] * self->range_gain;
        }
    }

    write_midi(self);

    const int lowest = enabled ? octaver_lowest_note(self->octaver) : 0;
    *(float *)self->ports[PORT_LOWEST_NOTE] = (float)lowest;
    int note = self->low;
    for (int i = 0; i < SHOWN; i++) {
        while (note <= self->high && !(enabled && self->notes.sounding[note]))
            note++;
        *(float *)self->ports[PORT_NOTE_1 + i] = note <= self->high ? (float)note++ : 0.0f;
    }

    RangeOctaverView *view = &self->widgets.view;
    view->on = enabled;
    view->low = low;
    view->high = high;
    view->playing = lowest;
    view->lowest_only = settings.lowest_only;
    view->vintage = mode == MODE_VINTAGE;
    view->split = value(self, PORT_SPLIT, 0.0f, 1.0f) > 0.5f;
    view->direct = value(self, PORT_DIRECT, SILENT_DB, 12.0f);
    view->down2 = value(self, PORT_DOWN2, SILENT_DB, 12.0f);
    view->down1 = value(self, PORT_DOWN1, SILENT_DB, 12.0f);
    view->up1 = value(self, PORT_UP1, SILENT_DB, 12.0f);
    range_octaver_widgets_run(&self->widgets, samples, (double)self->sample_rate);
}

static void widget_shown(LV2_Handle instance, const char *symbol, ALABS_HMI_Widget widget, const ALABS_HMI_WidgetArea *area)
{
    widgets_shown(&((RangeOctaverMidi *)instance)->widgets.host, symbol, widget, area);
}

static void widget_hidden(LV2_Handle instance, ALABS_HMI_Widget widget)
{
    widgets_hidden(&((RangeOctaverMidi *)instance)->widgets.host, widget);
}

static const void *extension_data(const char *uri)
{
    static const ALABS_HMI_WidgetNotification notification = {
        sizeof(ALABS_HMI_WidgetNotification), widget_shown, widget_hidden,
    };
    static const LV2_Worker_Interface worker = {work, work_response, NULL};
    if (strcmp(uri, LV2_WORKER__interface) == 0)
        return &worker;
    return strcmp(uri, ALABS_HMI__WidgetNotification) == 0 ? &notification : NULL;
}

static void cleanup(LV2_Handle instance)
{
    RangeOctaverMidi *self = instance;
    octaver_free(self->octaver);
    mo_engine_free(self->engine);
    free(self);
}

static const LV2_Descriptor descriptor = {
    PLUGIN_URI, instantiate, connect_port, activate, run, NULL, cleanup, extension_data,
};

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index)
{
    return index == 0 ? &descriptor : NULL;
}
