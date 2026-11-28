/*
 * Copyright 2021-2026 Paulo Mateus
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * The display widget of the LV2 port of terrarium-poly-octave (`voices`: its four knobs), for devices with the aLabs HMI
 * widgets extension (see hmi/widget-host.h). It is an addition of the port: the pedal the project was written for has no
 * display. It only shows the knobs; it has no part in the sound.
 *
 * C, used from the C++ wrapper: the plugin fills `TerrariumView` on every cycle and calls the run function.
 */

#ifndef HMI_TERRARIUM_POLY_OCTAVE_WIDGETS_H
#define HMI_TERRARIUM_POLY_OCTAVE_WIDGETS_H

#include <stdbool.h>
#include <stdint.h>

#include "widget-host.h"

/** What the widget draws, as run() saw it on its last cycle */
typedef struct {
    bool  on;
    /** The positions of the knobs, 0..1 */
    float dry;
    float down2;
    float down1;
    float up1;
} TerrariumView;

typedef struct {
    WidgetHost    host;
    TerrariumView view;
} TerrariumWidgets;

#ifdef __cplusplus
extern "C" {
#endif

/** In instantiate(): `features` is what the host gave */
void terrarium_widgets_init(TerrariumWidgets* widgets, const LV2_Feature* const* features);

/** At the end of run(), once the view is up to date */
void terrarium_widgets_run(TerrariumWidgets* widgets, uint32_t frames, double sample_rate);

#ifdef __cplusplus
}
#endif

#endif
