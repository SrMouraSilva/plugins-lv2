// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Light Terrarium Poly Octave: the polyphonic octaves of terrarium-poly-octave (MIT License, Copyright (c) 2024 Steven
// Schulteis, https://github.com/schult/terrarium-poly-octave) for the MOD units. This file is the LV2 plugin (ports, the
// mix with the direct sound, the change of mode). The mode "Original" is the project's own code
// (light-terrarium/lt-original.cpp); "Optimized", "Fast" and "Fastest" are its octaves rewritten (light-terrarium/lt-dsp.c).
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include <lv2/lv2plug.in/ns/lv2core/lv2.h>

#include "hmi/terrarium-poly-octave-widgets.h"
#include "light-terrarium/lt-dsp.h"
#include "light-terrarium/lt-original.h"

#define LIGHT_TERRARIUM_URI "http://srmourasilva.github.io/plugins/light-terrarium-poly-octave"

// Samples mixed at a time
#define SEGMENT 256
// In the rewritten modes a knob up to here is off: the voice is silent and is not computed
#define KNOB_OFF 0.001f
// How long the voices of a mode fade before the next mode starts, in seconds
#define MODE_FADE 0.03
// A gain this close to where it is going has arrived: in floating point a ramp would stop just short of it, and let a
// trace of the direct sound through for ever
#define ARRIVED 3e-4f

// The indices of light-terrarium-poly-octave.ttl
typedef enum {
    PORT_IN, PORT_OUT, PORT_ENABLED, PORT_DRY, PORT_DOWN2, PORT_DOWN1, PORT_UP1, PORT_MODE, PORT_COUNT
} PortIndex;

// The values of the port `mode`: kept in pedalboards, never renumber them. From 1 on, mode - 1 is the tuning (LtMode)
typedef enum {
    MODE_ORIGINAL = 0, MODE_OPTIMIZED = 1, MODE_FAST = 2, MODE_FASTEST = 3, MODE_COUNT = 4
} PortMode;

typedef struct {
    const float *in;
    float *out;
    const float *controls[PORT_COUNT];
    float rate;
    float ramp;
    float dry, on;              // as they are now
    LtOriginal *original;
    LtEngine *engine[LT_MODES]; // of the rewritten modes
    int mode;                   // the PortMode that plays
    uint32_t leaving;           // samples of the mode that is playing that have faded, when another is asked for
    int idle;                   // switched off: the engine is as new and is not run
    // The knobs on the screen of devices that can show widgets
    TerrariumWidgets widgets;
} Plugin;

static float knob(const Plugin *self, PortIndex port)
{
    const float v = *self->controls[port];
    return v > 0.0f ? (v < 1.0f ? v : 1.0f) : 0.0f;
}

static float level(float position)
{
    return position <= KNOB_OFF ? 0.0f : lt_level(position);
}

static int mode_of(const Plugin *self)
{
    const float v = *self->controls[PORT_MODE];
    return v >= 0.5f ? (v < MODE_COUNT - 1 ? (int)(v + 0.5f) : MODE_COUNT - 1) : MODE_ORIGINAL;
}

static void mode_reset(Plugin *self, int mode)
{
    if (mode == MODE_ORIGINAL)
        lt_original_reset(self->original);
    else
        lt_reset(self->engine[mode - 1]);
}

static void arrive(float *gain, float target)
{
    if (fabsf(target - *gain) < ARRIVED)
        *gain = target;
}

static void cleanup(LV2_Handle instance)
{
    Plugin *self = (Plugin *)instance;
    lt_original_free(self->original);
    for (int mode = 0; mode < LT_MODES; mode++)
        lt_free(self->engine[mode]);
    free(self);
}

static LV2_Handle instantiate(const LV2_Descriptor *descriptor, double rate, const char *path,
                              const LV2_Feature *const *features)
{
    Plugin *self = (Plugin *)calloc(1, sizeof(Plugin));
    if (!self)
        return NULL;
    self->rate = (float)rate;
    self->ramp = 1.0f - expf(-1000.0f / (5.0f * self->rate)); // 5 ms
    terrarium_widgets_init(&self->widgets, features);
    // every mode is made now: changing it while playing allocates nothing
    self->original = lt_original_new(rate);
    if (!self->original) {
        cleanup(self);
        return NULL;
    }
    for (int mode = 0; mode < LT_MODES; mode++) {
        const LtTuning tuning = lt_tuning(mode);
        self->engine[mode] = lt_new(rate, &tuning);
        if (!self->engine[mode]) {
            cleanup(self);
            return NULL;
        }
    }
    return self;
}

static void connect_port(LV2_Handle instance, uint32_t port, void *data)
{
    Plugin *self = (Plugin *)instance;
    if (port == PORT_IN)
        self->in = (const float *)data;
    else if (port == PORT_OUT)
        self->out = (float *)data;
    else if (port < PORT_COUNT)
        self->controls[port] = (const float *)data;
}

static void activate(LV2_Handle instance)
{
    Plugin *self = (Plugin *)instance;
    for (int mode = 0; mode < MODE_COUNT; mode++)
        mode_reset(self, mode);
    self->dry = self->on = 0.0f;
    self->mode = MODE_OPTIMIZED;
    self->leaving = 0;
    self->idle = 1;
}

static void run(LV2_Handle instance, uint32_t samples)
{
    Plugin *self = (Plugin *)instance;

    const float k_dry = knob(self, PORT_DRY), k_down2 = knob(self, PORT_DOWN2);
    const float k_down1 = knob(self, PORT_DOWN1), k_up1 = knob(self, PORT_UP1);
    const float on = *self->controls[PORT_ENABLED] > 0.5f ? 1.0f : 0.0f;
    const int mode = mode_of(self);
    const uint32_t fade = (uint32_t)(MODE_FADE * self->rate);

    uint32_t done = 0;
    while (done < samples) {
        const uint32_t size = samples - done < SEGMENT ? samples - done : SEGMENT;
        const float *in = self->in + done;
        float *out = self->out + done;

        // Another mode: at once if nothing is playing, else after the voices of this one have faded
        if (mode != self->mode && (self->idle || self->leaving >= fade)) {
            self->mode = mode;
            mode_reset(self, mode);
            self->leaving = 0;
        }
        const int original = self->mode == MODE_ORIGINAL;

        // Switched off, and faded: the input, at no cost. Not in the original, whose code goes on listening while it is
        // bypassed, as the pedal does
        if (!original && on == 0.0f && self->on == 0.0f) {
            if (!self->idle) {
                mode_reset(self, self->mode);
                self->idle = 1;
            }
            self->dry = level(k_dry);
            if (out != in)
                memcpy(out, in, size * sizeof(float));
            done += size;
            continue;
        }

        const int changing = mode != self->mode;
        self->leaving = changing ? self->leaving + size : 0;
        self->idle = 0;
        float voices[LT_VOICES] = {0.0f, 0.0f, 0.0f};

        if (original) {
            if (!changing) {
                voices[LT_DOWN2] = lt_original_level(k_down2);
                voices[LT_DOWN1] = lt_original_level(k_down1);
                voices[LT_UP1] = lt_original_level(k_up1);
            }
            lt_original_process(self->original, voices, lt_original_level(k_dry), on, &self->dry, &self->on, in, out,
                                size);
        } else {
            if (!changing) {
                voices[LT_DOWN2] = level(k_down2);
                voices[LT_DOWN1] = level(k_down1);
                voices[LT_UP1] = level(k_up1);
            }
            const float dry = level(k_dry);
            float wet[SEGMENT];
            lt_process(self->engine[self->mode - 1], voices, self->ramp, in, wet, size);

            for (uint32_t i = 0; i < size; i++) {
                const float x = in[i];
                self->dry += self->ramp * (dry - self->dry);
                self->on += self->ramp * (on - self->on);
                const float effect = wet[i] + self->dry * x;
                out[i] = x + self->on * (effect - x); // off: the input
            }
            arrive(&self->on, on);
            arrive(&self->dry, dry);
        }
        done += size;
    }

    TerrariumView *view = &self->widgets.view;
    view->on = on > 0.5f;
    view->dry = knob(self, PORT_DRY);
    view->down2 = knob(self, PORT_DOWN2);
    view->down1 = knob(self, PORT_DOWN1);
    view->up1 = knob(self, PORT_UP1);
    terrarium_widgets_run(&self->widgets, samples, self->rate);
}

static void widget_shown(LV2_Handle instance, const char *symbol, ALABS_HMI_Widget widget,
                         const ALABS_HMI_WidgetArea *area)
{
    widgets_shown(&((Plugin *)instance)->widgets.host, symbol, widget, area);
}

static void widget_hidden(LV2_Handle instance, ALABS_HMI_Widget widget)
{
    widgets_hidden(&((Plugin *)instance)->widgets.host, widget);
}

static const void *extension_data(const char *uri)
{
    static const ALABS_HMI_WidgetNotification notification = {
        sizeof(ALABS_HMI_WidgetNotification), widget_shown, widget_hidden,
    };
    return strcmp(uri, ALABS_HMI__WidgetNotification) == 0 ? &notification : NULL;
}

static const LV2_Descriptor descriptor = {
    LIGHT_TERRARIUM_URI, instantiate, connect_port, activate, run, NULL, cleanup, extension_data,
};

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index)
{
    return index == 0 ? &descriptor : NULL;
}
