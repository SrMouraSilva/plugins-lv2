// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// An LV2 port of terrarium-poly-octave, the polyphonic octave pedal firmware by Steven Schulteis (MIT License),
// https://github.com/schult/terrarium-poly-octave. THIS FILE IS ONLY THE PORT: the signal processing is the project's own,
// compiled from its sources in plugins/external/terrarium-poly-octave (a git submodule), unchanged:
//   util/OctaveGenerator.h, util/BandShifter.h, util/Multirate.h, util/EffectState.h, util/Mapping.h
// What this file does is what its main.cpp does on the Daisy Seed (processAudioBlock), driven by LV2 ports instead of
// knobs and a footswitch. How it differs from the pedal: README.md in this folder.
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <new>
#include <vector>

#include <lv2/lv2plug.in/ns/lv2core/lv2.h>

#include "../hmi/terrarium-poly-octave-widgets.h"

#include <util/EffectState.h>
#include <util/Multirate.h>
#include <util/OctaveGenerator.h>

#define PLUGIN_URI "urn:terrarium-poly-octave:lv2-port"

// (C++14 needs the definition that C++17 implies)
constexpr LogMapping EffectState::volume_mapping;

namespace {

// The indices of terrarium-poly-octave.ttl
enum Port { PORT_IN, PORT_OUT, PORT_ENABLED, PORT_DRY, PORT_DOWN2, PORT_DOWN1, PORT_UP1, PORT_COUNT };

// A second order shelf as the Q library computes it (q/fx/biquad.hpp, MIT, Joel de Guzman), which main.cpp uses
class Shelf {
public:
    Shelf(bool high, double db_gain, double hz, double rate, double q = 0.707)
    {
        const double omega = 2.0 * 3.14159265358979323846 * hz / rate;
        const double sine = std::sin(omega), cosine = std::cos(omega);
        const double a = std::pow(10.0, db_gain / 40.0);
        const double beta = std::sqrt(a + a);
        const double s = high ? 1.0 : -1.0;
        const double b0 = a * ((a + 1.0) + s * (a - 1.0) * cosine + beta * sine);
        const double b1 = -s * 2.0 * a * ((a - 1.0) + s * (a + 1.0) * cosine);
        const double b2 = a * ((a + 1.0) + s * (a - 1.0) * cosine - beta * sine);
        const double a0 = (a + 1.0) - s * (a - 1.0) * cosine + beta * sine;
        const double a1 = s * 2.0 * ((a - 1.0) - s * (a + 1.0) * cosine);
        const double a2 = (a + 1.0) - s * (a - 1.0) * cosine - beta * sine;
        (void)q; // Q's shelves take a Q, but their formulas use beta instead
        _b0 = b0 / a0;
        _b1 = b1 / a0;
        _b2 = b2 / a0;
        _a1 = a1 / a0;
        _a2 = a2 / a0;
    }
    float operator()(float s)
    {
        const float r = _b0 * s + _b1 * _x1 + _b2 * _x2 - _a1 * _y1 - _a2 * _y2;
        _x2 = _x1;
        _x1 = s;
        _y2 = _y1;
        _y1 = r;
        return r;
    }

private:
    float _b0, _b1, _b2, _a1, _a2;
    float _x1 = 0, _x2 = 0, _y1 = 0, _y2 = 0;
};

// Everything that has a memory of the sound, made anew on activate
struct Engine {
    Decimator decimate;
    Interpolator interpolate;
    OctaveGenerator octave;
    Shelf eq1, eq2;
    std::array<float, resample_factor> input;
    std::array<float, resample_factor> wet;
    std::size_t filled = 0;
    bool heard = false;            // a sound has come in
    std::uint32_t noise = 1;

    explicit Engine(float rate)
        : octave(rate / resample_factor), eq1(true, -11, 140.0, rate), eq2(false, 5, 160.0, rate)
    {
        // (not `{}` above: the compiler of the MOD Duo warns about it)
        input.fill(0.0f);
        wet.fill(0.0f);
    }
};

struct Plugin {
    const float *in = nullptr;
    float *out = nullptr;
    const float *controls[PORT_COUNT] = {};
    float rate = 48000;
    float ramp = 1;
    float dry = 0, down2 = 0, down1 = 0, up1 = 0, on = 0; // gains as they are now
    EffectState state;
    Engine *engine = nullptr;
    // An addition of the port (the pedal has no display): the knobs on the screen of devices that can show widgets
    TerrariumWidgets widgets;
};

// 0 for what would stay in the filters for ever (not a number, infinite): looked at as bits
inline float usable(float x)
{
    std::uint32_t bits;
    std::memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

inline float knob(const Plugin *self, Port port)
{
    const float v = *self->controls[port];
    return v > 0.0f ? (v < 1.0f ? v : 1.0f) : 0.0f;
}

LV2_Handle instantiate(const LV2_Descriptor *, double rate, const char *, const LV2_Feature *const *features)
{
    Plugin *self = new (std::nothrow) Plugin;
    if (!self)
        return nullptr;
    self->rate = static_cast<float>(rate);
    self->ramp = 1.0f - std::exp(-1000.0f / (5.0f * self->rate)); // 5 ms
    terrarium_widgets_init(&self->widgets, features);
    try {
        self->engine = new Engine(self->rate);
    } catch (...) {
        delete self;
        return nullptr;
    }
    return self;
}

void connect_port(LV2_Handle instance, std::uint32_t port, void *data)
{
    Plugin *self = static_cast<Plugin *>(instance);
    if (port == PORT_IN)
        self->in = static_cast<const float *>(data);
    else if (port == PORT_OUT)
        self->out = static_cast<float *>(data);
    else if (port < PORT_COUNT)
        self->controls[port] = static_cast<const float *>(data);
}

void activate(LV2_Handle instance)
{
    Plugin *self = static_cast<Plugin *>(instance);
    // activate is not on the audio thread: the engine may be allocated again. If there is no memory, the old one goes on
    try {
        Engine *fresh = new Engine(self->rate);
        delete self->engine;
        self->engine = fresh;
    } catch (...) {
    }
    self->dry = self->down2 = self->down1 = self->up1 = self->on = 0.0f;
}

void run(LV2_Handle instance, std::uint32_t samples)
{
    Plugin *self = static_cast<Plugin *>(instance);
    Engine &e = *self->engine;

    self->state.setDryRatio(knob(self, PORT_DRY));
    self->state.setDown2Ratio(knob(self, PORT_DOWN2));
    self->state.setDown1Ratio(knob(self, PORT_DOWN1));
    self->state.setUp1Ratio(knob(self, PORT_UP1));
    const float dry = self->state.dryLevel(), down2 = self->state.down2Level();
    const float down1 = self->state.down1Level(), up1 = self->state.up1Level();
    const float on = *self->controls[PORT_ENABLED] > 0.5f ? 1.0f : 0.0f;

    for (std::uint32_t i = 0; i < samples; i++) {
        const float x = self->in[i];
        self->dry += self->ramp * (dry - self->dry);
        self->down2 += self->ramp * (down2 - self->down2);
        self->down1 += self->ramp * (down1 - self->down1);
        self->up1 += self->ramp * (up1 - self->up1);
        self->on += self->ramp * (on - self->on);

        // The processing takes the samples six at a time, whatever the size of the host's blocks: the octaves are five
        // samples (0.1 ms) later than the sample that completes their six
        float sample = usable(x);
        // In digital silence after a sound (a noise gate before this plugin), the filters would decay into numbers that are
        // very slow on some processors. A noise at -180 dB keeps them away. Nothing is added before the first sound: the
        // sign each band of the octaves down takes depends on every sample since the beginning, and the sound would differ
        // from the original's
        if (std::fabs(sample) >= 1e-9f) {
            e.heard = true;
        } else if (e.heard) {
            e.noise = e.noise * 196314165u + 907633515u;
            sample = (e.noise & 0x80000000u) ? 1e-9f : -1e-9f;
        }
        e.input[e.filled] = sample;
        if (++e.filled == resample_factor) {
            e.filled = 0;
            const std::span<const float, resample_factor> chunk(e.input.data(), resample_factor);
            e.octave.update(e.decimate(chunk));
            float mix = 0;
            mix += self->up1 * e.octave.up1();
            mix += self->down1 * e.octave.down1();
            mix += self->down2 * e.octave.down2();
            const auto block = e.interpolate(mix);
            for (std::size_t j = 0; j < block.size(); ++j)
                e.wet[j] = e.eq2(e.eq1(block[j]));
        }
        const float effect = e.wet[e.filled] + self->dry * x;
        self->out[i] = x + self->on * (effect - x); // off: the input
    }

    TerrariumView &view = self->widgets.view;
    view.on = on > 0.5f;
    view.dry = knob(self, PORT_DRY);
    view.down2 = knob(self, PORT_DOWN2);
    view.down1 = knob(self, PORT_DOWN1);
    view.up1 = knob(self, PORT_UP1);
    terrarium_widgets_run(&self->widgets, samples, self->rate);
}

void widget_shown(LV2_Handle instance, const char *symbol, ALABS_HMI_Widget widget, const ALABS_HMI_WidgetArea *area)
{
    widgets_shown(&static_cast<Plugin *>(instance)->widgets.host, symbol, widget, area);
}

void widget_hidden(LV2_Handle instance, ALABS_HMI_Widget widget)
{
    widgets_hidden(&static_cast<Plugin *>(instance)->widgets.host, widget);
}

const void *extension_data(const char *uri)
{
    static const ALABS_HMI_WidgetNotification notification = {
        sizeof(ALABS_HMI_WidgetNotification), widget_shown, widget_hidden,
    };
    return std::strcmp(uri, ALABS_HMI__WidgetNotification) == 0 ? &notification : nullptr;
}

void cleanup(LV2_Handle instance)
{
    Plugin *self = static_cast<Plugin *>(instance);
    delete self->engine;
    delete self;
}

const LV2_Descriptor descriptor = {PLUGIN_URI, instantiate, connect_port, activate, run, nullptr, cleanup, extension_data};

} // namespace

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(std::uint32_t index)
{
    return index == 0 ? &descriptor : nullptr;
}
