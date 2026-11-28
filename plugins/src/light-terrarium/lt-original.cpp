// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// The mode "Original": an LV2 port of terrarium-poly-octave, the polyphonic octave pedal firmware by Steven Schulteis
// (MIT License), https://github.com/schult/terrarium-poly-octave. THIS FILE IS ONLY THE PORT: the signal processing is
// the project's own, compiled from its sources in plugins/external/terrarium-poly-octave (a git submodule), unchanged:
//   util/OctaveGenerator.h, util/BandShifter.h, util/Multirate.h, util/EffectState.h, util/Mapping.h
// What this file does is what its main.cpp does on the Daisy Seed (processAudioBlock). How it differs from the pedal:
// README.md in this folder. Built without -ffast-math (see the Makefile). Nothing that changes the sound of the project
// belongs here: the other modes are in lt-dsp.c.
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <new>
#include <vector>

#include "lt-original.h"

#include <util/EffectState.h>
#include <util/Multirate.h>
#include <util/OctaveGenerator.h>

// (C++14 needs the definition that C++17 implies)
constexpr LogMapping EffectState::volume_mapping;

namespace {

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

// Everything that has a memory of the sound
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

// 0 for what would stay in the filters for ever (not a number, infinite): looked at as bits
inline float usable(float x)
{
    std::uint32_t bits;
    std::memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7fffffffu) < 0x47800000u ? x : 0.0f; // |x| < 65536
}

} // namespace

struct LtOriginal {
    explicit LtOriginal(float rate) : fresh(rate), engine(fresh) {}

    Engine fresh;                      // never played: what a reset copies
    Engine engine;
    float level[LT_VOICES] = {};       // the gains of the voices as they are now
    float ramp = 1;
};

LtOriginal *lt_original_new(double sample_rate)
{
    const float rate = static_cast<float>(sample_rate);
    try {
        LtOriginal *self = new LtOriginal(rate);
        self->ramp = 1.0f - std::exp(-1000.0f / (5.0f * rate)); // 5 ms
        return self;
    } catch (...) {
        return nullptr;
    }
}

void lt_original_free(LtOriginal *self)
{
    delete self;
}

void lt_original_reset(LtOriginal *self)
{
    // a copy over an engine of the same size: its buffers are written, none is allocated
    self->engine = self->fresh;
    self->level[LT_DOWN2] = self->level[LT_DOWN1] = self->level[LT_UP1] = 0.0f;
}

float lt_original_level(float position)
{
    EffectState state;
    state.setDryRatio(position);
    return state.dryLevel();
}

void lt_original_process(LtOriginal *self, const float voices[LT_VOICES], float dry_target, float on_target, float *dry,
                         float *on, const float *in, float *out, std::uint32_t samples)
{
    Engine &e = self->engine;
    for (std::uint32_t i = 0; i < samples; i++) {
        const float x = in[i];
        *dry += self->ramp * (dry_target - *dry);
        for (int v = 0; v < LT_VOICES; v++)
            self->level[v] += self->ramp * (voices[v] - self->level[v]);
        *on += self->ramp * (on_target - *on);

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
            mix += self->level[LT_UP1] * e.octave.up1();
            mix += self->level[LT_DOWN1] * e.octave.down1();
            mix += self->level[LT_DOWN2] * e.octave.down2();
            const auto block = e.interpolate(mix);
            for (std::size_t j = 0; j < block.size(); ++j)
                e.wet[j] = e.eq2(e.eq1(block[j]));
        }
        const float effect = e.wet[e.filled] + *dry * x;
        out[i] = x + *on * (effect - x); // off: the input
    }
}
