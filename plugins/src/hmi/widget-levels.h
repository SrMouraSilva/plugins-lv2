/*
 * Copyright 2021-2026 Paulo Mateus
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * A few levels side by side as upright bars, each with its name under it and, where there is room, its value over it:
 * the voices of Range Octaver and the knobs of Light Terrarium Poly Octave.
 */

#ifndef HMI_WIDGET_LEVELS_H
#define HMI_WIDGET_LEVELS_H

#include "widget-canvas.h"

/* the longest name that is written */
#define WIDGET_LEVEL_NAME 3

typedef struct {
    const char* name;
    const char* short_name; /* used where the columns are too narrow for the name */
    const char* value;     /* short text of the value, "" for none */
    float       position;  /* 0 (silent) .. 1 */
} WidgetLevel;

/**
 * Draw `count` levels in the box. `unity` (0..1) is where the level of the input is: marked beside each bar.
 * With `dim` (the effect is off) the bars are grey.
 */
static inline void widget_draw_levels(Canvas* canvas, int x, int y, int width, int height, const WidgetLevel* levels, int count,
                                      float unity, bool dim) {
    const bool names = height >= 18;
    const bool values = height >= 34 && width / count >= 18;
    const int top = values ? 7 : 0;
    const int bottom = names ? height - 7 : height;
    const int bar_height = bottom - top;

    for (int i = 0; i < count; ++i) {
        const int left = x + (i * width) / count;
        const int column = x + ((i + 1) * width) / count - left;
        /* half of the column, between 3 and 10 pixels */
        const int bar_width = column / 2 > 10 ? 10 : (column / 2 < 3 ? 3 : column / 2);
        const int bar_x = left + (column - bar_width) / 2;
        const float position = levels[i].position < 0.0f ? 0.0f : (levels[i].position > 1.0f ? 1.0f : levels[i].position);
        const int filled = position <= 0.0f ? 0 : 1 + (int) (position * (float) (bar_height - 3) + 0.5f);

        canvas_frame(canvas, bar_x, y + top, bar_width, bar_height);
        if (filled > 0) {
            if (dim) {
                canvas_checker(canvas, bar_x + 1, y + bottom - 1 - filled, bar_width - 2, filled);
            } else {
                canvas_fill(canvas, bar_x + 1, y + bottom - 1 - filled, bar_width - 2, filled, true);
            }
        }

        /* the level of the input: a dot on each side of the bar */
        const int mark = y + bottom - 2 - (int) (unity * (float) (bar_height - 3) + 0.5f);
        canvas_pixel(canvas, bar_x - 1, mark, true);
        canvas_pixel(canvas, bar_x + bar_width, mark, true);

        if (names) {
            /* a name needs an empty pixel on each side, or it runs into its neighbour */
            const bool fits = canvas_text_width(FONT_STYLE_SMALL, (int) strlen(levels[i].name)) + 2 <= column;

            const char* const name = fits ? levels[i].name : levels[i].short_name;
            const int length = (int) strnlen(name, WIDGET_LEVEL_NAME);

            /* at most WIDGET_LEVEL_NAME characters: a bound the compiler can see */
            canvas_text_n(canvas, left + (column - canvas_text_width(FONT_STYLE_SMALL, length)) / 2, y + height - 5,
                          FONT_STYLE_SMALL, name, WIDGET_LEVEL_NAME, true);
        }
        if (values) {
            canvas_text_centred(canvas, left, left + column, y, FONT_STYLE_SMALL, levels[i].value, true);
        }
    }
}

#endif
