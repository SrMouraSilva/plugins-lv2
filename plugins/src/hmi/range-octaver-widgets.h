/*
 * Copyright 2021-2026 Paulo Mateus
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * The display widgets of Range Octaver, for devices with the aLabs HMI widgets extension (see hmi/widget-host.h):
 *
 *   range    the two ends of the range, a map of the notes and the lowest note that is playing
 *   neck     the same on the neck of a guitar
 *   voices   the levels of the direct sound and of the three voices
 *
 * The plugin fills `RangeOctaverView` on every cycle and calls `range_octaver_widgets_run`; everything else (what is on a
 * display, what is drawn, when) is here.
 */

#ifndef HMI_RANGE_OCTAVER_WIDGETS_H
#define HMI_RANGE_OCTAVER_WIDGETS_H

#include <stdbool.h>
#include <stdint.h>

#include "widget-host.h"

/** What the widgets draw, as run() saw it on its last cycle */
typedef struct {
    /** The effect is on (not bypassed) */
    bool  on;
    /** The ends of the range as MIDI notes, in either order */
    int   low;
    int   high;
    /** The lowest note of the range that is playing, 0 for none */
    int   playing;
    bool  lowest_only;
    bool  vintage;
    bool  split;
    /** Levels in dB; at the minimum (-60) the voice is silent */
    float direct;
    float down2;
    float down1;
    float up1;
} RangeOctaverView;

typedef struct {
    WidgetHost       host;
    RangeOctaverView view;
} RangeOctaverWidgets;

/** In instantiate(): `features` is what the host gave */
extern void range_octaver_widgets_init(RangeOctaverWidgets* widgets, const LV2_Feature* const* features);

/** At the end of run(), once the view is up to date: draw what changed on the widgets that are on a display */
extern void range_octaver_widgets_run(RangeOctaverWidgets* widgets, uint32_t frames, double sample_rate);

#endif
