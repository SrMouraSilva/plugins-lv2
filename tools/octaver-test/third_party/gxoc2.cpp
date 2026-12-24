// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Calls the processing of GxOC-2 (guitarix, GPL-2.0-or-later, fetched by build.sh) without its LV2 wrapper, which needs
// x86. For the listening comparison on this computer only: what this makes is never distributed.
#include <cmath>
#include <cstdint>
#include "gx_pluginlv2.h"
#define FAUSTFLOAT float
#define always_inline inline __attribute__((always_inline))
#define __rt_func
template <int N> inline double faustpower(double x) { return faustpower<N / 2>(x) * faustpower<N - N / 2>(x); }
template <> inline double faustpower<1>(double x) { return x; }
typedef enum { DIRECT, OCTAVE1, OCTAVE2 } PortIndex;
#include "oc_2.cc"

extern "C" void process(double rate, const float *in, float *out, int n, float direct, float one, float two)
{
    PluginLV2 *p = oc_2::plugin();
    p->set_samplerate((uint32_t)rate, p);
    p->connect_ports(DIRECT, &direct, p);
    p->connect_ports(OCTAVE1, &one, p);
    p->connect_ports(OCTAVE2, &two, p);
    p->mono_audio(n, const_cast<float *>(in), out, p);
    p->delete_instance(p);
}
