// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Range Octaver: the LV2 plugin. Mono in; "Out" has the direct sound (and the octaves, unless they are split off) and
// "Octave Out" has the octaves alone, for a chain of their own. The signal processing is in octaver/octaver-dsp.c, and
// the display widgets (for devices with the aLabs HMI widgets extension) are drawn by hmi/range-octaver-widgets.c.
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <lv2/lv2plug.in/ns/lv2core/lv2.h>

#include "hmi/range-octaver-widgets.h"
#include "octaver/octaver-dsp.h"

#define PLUGIN_URI "http://srmourasilva.github.io/plugins/range-octaver"

// Samples handled at a time (the octaves are written here before the outputs, which may be the input buffer)
#define CHUNK 128
// A level port at its minimum is silence
#define SILENT_DB -60.0f

// The indices of range-octaver.ttl
typedef enum {
    PORT_IN,
    PORT_OUT,
    PORT_OCTAVE_OUT,
    PORT_ENABLED,
    PORT_RANGE_LOW,
    PORT_RANGE_HIGH,
    PORT_LOWEST_ONLY,
    PORT_MODE,
    PORT_DIRECT,
    PORT_DOWN1,
    PORT_DOWN2,
    PORT_UP1,
    PORT_TONE,
    PORT_SPLIT,
    PORT_MAP_VIEW,             // how the pedal draws the notes: nothing here depends on it
    PORT_LOWEST_NOTE,
    PORT_COUNT
} PortIndex;

typedef struct {
    float *ports[PORT_COUNT];
    Octaver *octaver;
    float sample_rate;
    float ramp;                // one-pole coefficient of the gains
    // gains as they are now
    float direct;
    float octave_in_main;      // 0 when split off
    float on;                  // 0 bypassed, 1 on
    // tone: a second order low-pass on the octaves
    float tone_hz;
    float b0, a1, a2;
    float z1, z2;
    // The display widgets: what they show and which are on a display
    RangeOctaverWidgets widgets;
} RangeOctaver;

static LV2_Handle instantiate(const LV2_Descriptor *descriptor, double rate, const char *bundle_path,
                              const LV2_Feature *const *features)
{
    RangeOctaver *self = calloc(1, sizeof(RangeOctaver));
    if (!self)
        return NULL;
    self->octaver = octaver_new(rate, NULL);
    if (!self->octaver) {
        free(self);
        return NULL;
    }
    self->sample_rate = (float)rate;
    self->ramp = 1.0f - expf(-1000.0f / (5.0f * (float)rate)); // 5 ms
    range_octaver_widgets_init(&self->widgets, features);
    return self;
}

static void connect_port(LV2_Handle instance, uint32_t port, void *data)
{
    RangeOctaver *self = instance;
    if (port < PORT_COUNT)
        self->ports[port] = data;
}

static void activate(LV2_Handle instance)
{
    RangeOctaver *self = instance;
    octaver_reset(self->octaver);
    self->direct = 0.0f;
    self->octave_in_main = 0.0f;
    self->on = 0.0f;
    self->tone_hz = 0.0f;
    self->z1 = self->z2 = 0.0f;
}

static float value(const RangeOctaver *self, PortIndex port, float low, float high)
{
    const float v = *self->ports[port];
    // (written this way round so that a value that is not a number becomes `low`)
    return v > low ? (v < high ? v : high) : low;
}

static float gain_of(const RangeOctaver *self, PortIndex port)
{
    const float db = value(self, port, SILENT_DB, 12.0f);
    return db <= SILENT_DB + 0.05f ? 0.0f : powf(10.0f, db / 20.0f);
}

static void design_tone(RangeOctaver *self, float hz)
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

static void run(LV2_Handle instance, uint32_t samples)
{
    RangeOctaver *self = instance;
    const float *in = self->ports[PORT_IN];
    float *out = self->ports[PORT_OUT];
    float *octave_out = self->ports[PORT_OCTAVE_OUT];

    const OctaverSettings settings = {
        .range_low = roundf(value(self, PORT_RANGE_LOW, 23.0f, 88.0f)),
        .range_high = roundf(value(self, PORT_RANGE_HIGH, 23.0f, 88.0f)),
        .lowest_only = *self->ports[PORT_LOWEST_ONLY] > 0.5f,
        .vintage = *self->ports[PORT_MODE] > 0.5f,
        .down2 = gain_of(self, PORT_DOWN2),
        .down1 = gain_of(self, PORT_DOWN1),
        .up1 = gain_of(self, PORT_UP1),
    };
    const float tone = value(self, PORT_TONE, 100.0f, 4000.0f);
    if (tone != self->tone_hz)
        design_tone(self, tone);

    // Bypassed, "Out" is the input and "Octave Out" is silent. The processing goes on, so the octaves are there at once
    // when the effect comes back
    const float on = *self->ports[PORT_ENABLED] > 0.5f ? 1.0f : 0.0f;
    const float direct = on > 0.5f ? gain_of(self, PORT_DIRECT) : 1.0f;
    const float in_main = on > 0.5f && *self->ports[PORT_SPLIT] <= 0.5f ? 1.0f : 0.0f;

    float octaves[CHUNK];
    for (uint32_t start = 0; start < samples; start += CHUNK) {
        const uint32_t size = samples - start < CHUNK ? samples - start : CHUNK;
        octaver_process(self->octaver, &settings, in + start, octaves, size);

        for (uint32_t i = 0; i < size; i++) {
            const float x = in[start + i];
            // tone, as a transposed direct form II (b = b0 * (1, 2, 1))
            const float v = octaves[i];
            const float low = self->b0 * v + self->z1;
            self->z1 = 2.0f * self->b0 * v - self->a1 * low + self->z2 + 1e-18f;
            self->z2 = self->b0 * v - self->a2 * low;

            self->direct += self->ramp * (direct - self->direct);
            self->octave_in_main += self->ramp * (in_main - self->octave_in_main);
            self->on += self->ramp * (on - self->on);

            const float wet = low * self->on;
            out[start + i] = x * self->direct + wet * self->octave_in_main;
            octave_out[start + i] = wet;
        }
    }

    const int lowest = on > 0.5f ? octaver_lowest_note(self->octaver) : 0;
    *self->ports[PORT_LOWEST_NOTE] = (float)lowest;

    RangeOctaverView *view = &self->widgets.view;
    view->on = on > 0.5f;
    view->low = (int)settings.range_low;
    view->high = (int)settings.range_high;
    view->playing = lowest;
    view->lowest_only = settings.lowest_only;
    view->vintage = settings.vintage;
    view->split = *self->ports[PORT_SPLIT] > 0.5f;
    view->direct = value(self, PORT_DIRECT, SILENT_DB, 12.0f);
    view->down2 = value(self, PORT_DOWN2, SILENT_DB, 12.0f);
    view->down1 = value(self, PORT_DOWN1, SILENT_DB, 12.0f);
    view->up1 = value(self, PORT_UP1, SILENT_DB, 12.0f);
    range_octaver_widgets_run(&self->widgets, samples, (double)self->sample_rate);
}

static void widget_shown(LV2_Handle instance, const char *symbol, ALABS_HMI_Widget widget, const ALABS_HMI_WidgetArea *area)
{
    widgets_shown(&((RangeOctaver *)instance)->widgets.host, symbol, widget, area);
}

static void widget_hidden(LV2_Handle instance, ALABS_HMI_Widget widget)
{
    widgets_hidden(&((RangeOctaver *)instance)->widgets.host, widget);
}

static const void *extension_data(const char *uri)
{
    static const ALABS_HMI_WidgetNotification notification = {
        sizeof(ALABS_HMI_WidgetNotification), widget_shown, widget_hidden,
    };
    return strcmp(uri, ALABS_HMI__WidgetNotification) == 0 ? &notification : NULL;
}

static void cleanup(LV2_Handle instance)
{
    RangeOctaver *self = instance;
    octaver_free(self->octaver);
    free(self);
}

static const LV2_Descriptor descriptor = {
    PLUGIN_URI, instantiate, connect_port, activate, run, NULL, cleanup, extension_data,
};

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index)
{
    return index == 0 ? &descriptor : NULL;
}
