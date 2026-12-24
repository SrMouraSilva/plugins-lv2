/*
 * Copyright 2021-2026 Paulo Mateus
 *
 * SPDX-License-Identifier: Apache-2.0
 *
 * The LV2 host of the browser demos (tools/web-demo/README.md). It is linked with one plugin, compiled to WebAssembly from the
 * same sources and the same Makefile recipe as the one of the units, and driven by worklet.js, which tells it what each
 * port is (from the TTL) and calls it once for every block of 128 samples.
 *
 * It gives the plugin what mod-host gives it and it needs: urid:map and the control port change request. There is no
 * worker (the plugins that use one work without it, in the cycle), no HMI and no display widgets.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <lv2/lv2plug.in/ns/ext/atom/atom.h>
#include <lv2/lv2plug.in/ns/ext/atom/util.h>
#include <lv2/lv2plug.in/ns/ext/midi/midi.h>
#include <lv2/lv2plug.in/ns/ext/urid/urid.h>
#include <lv2/lv2plug.in/ns/lv2core/lv2.h>

#include "../../plugins/src/lv2/extension/control-input-port-change-request.h"

#define EXPORT(name) __attribute__((export_name(name)))

#define MAX_PORTS 128
#define MAX_FRAMES 128
#define MAX_URIS 128
#define MAX_CHANGES 128
#define MAX_MIDI 128
#define ATOM_BYTES 8192

/* worklet.js has the same numbers */
typedef enum { KIND_NONE = 0, KIND_CONTROL, KIND_SIGNAL, KIND_ATOM_IN, KIND_ATOM_OUT } Kind;

static const LV2_Descriptor *descriptor;
static LV2_Handle instance;

static Kind kinds[MAX_PORTS];
static void *buffers[MAX_PORTS];

static char *uris[MAX_URIS];
static uint32_t uri_count;

typedef struct {
    int32_t port;
    float value;
} Change;

/* What the plugin asked of its own input ports in the last cycle */
static Change changes[MAX_CHANGES];
static int change_count;

/* The MIDI messages of the last cycle, 4 bytes each: the message and a zero */
static uint8_t midi[MAX_MIDI][4];

static LV2_URID map_uri(LV2_URID_Map_Handle handle, const char *uri)
{
    for (uint32_t i = 0; i < uri_count; i++)
        if (!strcmp(uris[i], uri))
            return i + 1;
    if (uri_count == MAX_URIS)
        return 0;
    const size_t size = strlen(uri) + 1;
    char *copy = malloc(size);
    if (!copy)
        return 0;
    memcpy(copy, uri, size);
    uris[uri_count] = copy;
    return ++uri_count;
}

/* As mod-host: nothing for a value the port already holds, else the port has it at once and the interface is told */
static LV2_ControlInputPort_Change_Status request_change(LV2_ControlInputPort_Change_Request_Handle handle, uint32_t port,
                                                         float value)
{
    if (port >= MAX_PORTS || kinds[port] != KIND_CONTROL)
        return LV2_CONTROL_INPUT_PORT_CHANGE_ERR_INVALID_INDEX;
    float *held = buffers[port];
    if (*held == value)
        return LV2_CONTROL_INPUT_PORT_CHANGE_SUCCESS;
    if (change_count == MAX_CHANGES)
        return LV2_CONTROL_INPUT_PORT_CHANGE_ERR_UNKNOWN;
    *held = value;
    changes[change_count++] = (Change){(int32_t)port, value};
    return LV2_CONTROL_INPUT_PORT_CHANGE_SUCCESS;
}

static LV2_URID_Map map = {NULL, map_uri};
static LV2_ControlInputPort_Change_Request change_request = {NULL, request_change};

/* Makes the plugin. 0: it could not be made */
EXPORT("demo_new") int demo_new(double rate)
{
    static const LV2_Feature map_feature = {LV2_URID__map, &map};
    static const LV2_Feature change_feature = {LV2_CONTROL_INPUT_PORT_CHANGE_REQUEST_URI, &change_request};
    static const LV2_Feature *const features[] = {&map_feature, &change_feature, NULL};

    descriptor = lv2_descriptor(0);
    if (!descriptor)
        return 0;
    instance = descriptor->instantiate(descriptor, rate, "", features);
    return instance != NULL;
}

/* Makes and connects a port. Returns where its value (a control) or its MAX_FRAMES samples (audio, CV) are */
EXPORT("demo_port") void *demo_port(uint32_t port, int kind)
{
    if (port >= MAX_PORTS)
        return NULL;
    const size_t size = kind == KIND_CONTROL ? sizeof(float) : kind == KIND_SIGNAL ? sizeof(float) * MAX_FRAMES : ATOM_BYTES;
    /* aligned for the vectors of the plugins and the atoms */
    void *buffer = aligned_alloc(16, (size + 15) & ~(size_t)15);
    if (!buffer)
        return NULL;
    memset(buffer, 0, size);
    kinds[port] = (Kind)kind;
    buffers[port] = buffer;
    descriptor->connect_port(instance, port, buffer);
    return buffer;
}

EXPORT("demo_activate") void demo_activate(void)
{
    if (descriptor->activate)
        descriptor->activate(instance);
}

EXPORT("demo_run") void demo_run(uint32_t frames)
{
    const LV2_URID sequence = map_uri(NULL, LV2_ATOM__Sequence);
    for (int i = 0; i < MAX_PORTS; i++) {
        if (kinds[i] == KIND_ATOM_IN) { /* an empty sequence */
            LV2_Atom_Sequence *in = buffers[i];
            in->atom.type = sequence;
            in->atom.size = sizeof(LV2_Atom_Sequence_Body);
            in->body.unit = in->body.pad = 0;
        } else if (kinds[i] == KIND_ATOM_OUT) { /* the room there is */
            LV2_Atom_Sequence *out = buffers[i];
            out->atom.type = 0;
            out->atom.size = ATOM_BYTES - sizeof(LV2_Atom);
        }
    }
    change_count = 0;
    descriptor->run(instance, frames);
}

EXPORT("demo_change_count") int demo_change_count(void) { return change_count; }
EXPORT("demo_changes") const Change *demo_changes(void) { return changes; }
EXPORT("demo_midi") const uint8_t *demo_midi(void) { return midi[0]; }

/* Collects the MIDI messages of the last cycle from every atom output. Returns how many */
EXPORT("demo_midi_count") int demo_midi_count(void)
{
    const LV2_URID sequence = map_uri(NULL, LV2_ATOM__Sequence);
    const LV2_URID event = map_uri(NULL, LV2_MIDI__MidiEvent);
    int count = 0;
    for (int i = 0; i < MAX_PORTS; i++) {
        if (kinds[i] != KIND_ATOM_OUT)
            continue;
        const LV2_Atom_Sequence *out = buffers[i];
        if (out->atom.type != sequence)
            continue;
        LV2_ATOM_SEQUENCE_FOREACH (out, ev) {
            if (ev->body.type != event || ev->body.size > 3 || count == MAX_MIDI)
                continue;
            memset(midi[count], 0, 4);
            memcpy(midi[count++], ev + 1, ev->body.size);
        }
    }
    return count;
}
