/*
 * Copyright 2021-2026 Paulo Mateus
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * The display widget of the LV2 port of terrarium-poly-octave: see terrarium-poly-octave-widgets.h.
 */

#include <string.h>

#include "terrarium-poly-octave-widgets.h"
#include "widget-levels.h"

/** The order of WIDGET_SYMBOLS and of the `ahw:widget`s of terrarium-poly-octave.ttl */
typedef enum {
    WIDGET_VOICES = 0,
    WIDGET_COUNT
} WidgetIndex;

static const char* const WIDGET_SYMBOLS[WIDGET_COUNT] = { "voices" };

void terrarium_widgets_init(TerrariumWidgets* widgets, const LV2_Feature* const* features) {
    memset(&widgets->view, 0, sizeof(widgets->view));
    widgets_init(&widgets->host, widgets_find_feature(features), WIDGET_SYMBOLS, WIDGET_COUNT);
}

static void render_widget(const void* plugin, int widget, Canvas* canvas) {
    const TerrariumView* view = &((const TerrariumWidgets*) plugin)->view;
    static const char* const names[4] = { "DRY", "D2", "D1", "UP" };
    static const char* const short_names[4] = { "DR", "D2", "D1", "UP" };
    const float positions[4] = { view->dry, view->down2, view->down1, view->up1 };
    WidgetLevel levels[4];

    if (widget != WIDGET_VOICES) {
        return;
    }

    for (int i = 0; i < 4; ++i) {
        levels[i].name = names[i];
        levels[i].short_name = short_names[i];
        /* the knobs of the pedal have no scale: only silence is named */
        levels[i].value = positions[i] <= 0.001f ? "OFF" : "";
        levels[i].position = positions[i];
    }
    widget_draw_levels(canvas, 0, 0, canvas->width, canvas->height, levels, 4, 0.5f, !view->on);
}

void terrarium_widgets_run(TerrariumWidgets* widgets, uint32_t frames, double sample_rate) {
    if (widgets->host.draw == NULL) {
        return;
    }

    const TerrariumView* view = &widgets->view;
    const float positions[4] = { view->dry, view->down2, view->down1, view->up1 };
    uint32_t signature = widget_hash(WIDGET_HASH_SEED, (uint32_t) view->on);

    for (int i = 0; i < 4; ++i) {
        signature = widget_hash(signature, (uint32_t) (positions[i] * 128.0f + 0.5f));
    }

    const uint32_t signatures[WIDGET_COUNT] = { signature };
    widgets_run(&widgets->host, frames, sample_rate, signatures, render_widget, widgets);
}
