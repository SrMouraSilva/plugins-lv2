/*
 * Copyright 2021-2026 Paulo Mateus
 *
 * SPDX-License-Identifier: Apache-2.0
 */

/*
 * The display widgets of Range Octaver: see range-octaver-widgets.h.
 */

#include <stdio.h>
#include <string.h>

#include "range-octaver-widgets.h"
#include "widget-levels.h"

/** The widgets of the display: the order of WIDGET_SYMBOLS and of the `ahw:widget`s of range-octaver.ttl */
typedef enum {
    WIDGET_RANGE = 0,
    WIDGET_NECK,
    WIDGET_VOICES,
    WIDGET_COUNT
} WidgetIndex;

static const char* const WIDGET_SYMBOLS[WIDGET_COUNT] = { "range", "neck", "voices" };

/** The notes the ports of the range take */
#define FIRST_NOTE 23
#define LAST_NOTE  88
#define NOTE_COUNT (LAST_NOTE - FIRST_NOTE + 1)

#define SILENT_DB (-60.0f)
#define STRINGS 6
#define FRETS 22

static const char* const NOTE_NAMES[12] = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };
/** Standard tuning, the thinnest string first (it is drawn on top) */
static const int OPEN_NOTES[STRINGS] = { 64, 59, 55, 50, 45, 40 };

static void note_name(char* text, size_t size, int note) {
    if (note <= 0 || note > 127) {
        snprintf(text, size, "--");
    } else {
        snprintf(text, size, "%s%d", NOTE_NAMES[note % 12], note / 12 - 1);
    }
}

void range_octaver_widgets_init(RangeOctaverWidgets* widgets, const LV2_Feature* const* features) {
    memset(&widgets->view, 0, sizeof(widgets->view));
    widgets_init(&widgets->host, widgets_find_feature(features), WIDGET_SYMBOLS, WIDGET_COUNT);
}

static int range_low(const RangeOctaverView* view) {
    return view->low < view->high ? view->low : view->high;
}

static int range_high(const RangeOctaverView* view) {
    return view->low < view->high ? view->high : view->low;
}

/** "B0-B2" */
static void range_text(char* text, size_t size, const RangeOctaverView* view) {
    char low[8], high[8];

    note_name(low, sizeof(low), range_low(view));
    note_name(high, sizeof(high), range_high(view));
    snprintf(text, size, "%s-%s", low, high);
}

/** What is switched on besides the range, the most telling first, as much as fits in `max_chars` small characters */
static void mode_text(char* text, size_t size, const RangeOctaverView* view, int max_chars) {
    const char* const words[3] = { view->lowest_only ? "LOW" : NULL, view->vintage ? "VIN" : NULL, view->split ? "SPLIT" : NULL };
    size_t length = 0;

    text[0] = '\0';
    if (!view->on) {
        snprintf(text, size, "OFF");
        return;
    }
    for (int i = 0; i < 3; ++i) {
        if (words[i] == NULL) {
            continue;
        }

        const size_t with = length + strlen(words[i]) + (length > 0 ? 1 : 0);
        if (with <= (size_t) max_chars && with < size) {
            if (length > 0) {
                text[length++] = ' ';
            }
            memcpy(text + length, words[i], strlen(words[i]) + 1); // it fits: checked above
            length = with;
        }
    }
}

/**
 * The lowest note that plays, ending at `right`, with a small triangle before it. (Not in a lit box: dark letters of the
 * small font are hard to read.) @return the x where it starts (`right` with none)
 */
static int draw_playing(Canvas* canvas, const RangeOctaverView* view, int right, int y, FontStyle style) {
    char text[8];

    if (!view->on || view->playing <= 0) {
        return right;
    }
    note_name(text, sizeof(text), view->playing);

    const int height = canvas_font_height(style);
    const int left = right - canvas_text_width(style, (int) strlen(text)) - 5;

    for (int i = 0; i < 3; ++i) {
        canvas_fill(canvas, left + i, y + height / 2 - 2 + i, 1, 5 - 2 * i, true);
    }
    canvas_text(canvas, left + 5, y, style, text, true);
    return left;
}

/**
 * The map of the notes from B0 to E6 across the width: a bar for a note of the range (shorter for a sharp, where there
 * is room to see it), a dot on the baseline for the others, and a caret under the note that plays. Where the area is
 * narrower than the notes, a column stands for the notes it covers.
 */
static void draw_map(Canvas* canvas, const RangeOctaverView* view, int x, int y, int width, int height) {
    const int caret = height >= 9 ? 3 : 0;
    const int bars = height - caret;
    /* about two pixels a note: each one can be drawn apart from the next */
    const bool keys = width >= 2 * NOTE_COUNT - 8;

    if (keys) {
        for (int i = 0; i < NOTE_COUNT; ++i) {
            const int note = FIRST_NOTE + i;
            const int left = x + (i * width) / NOTE_COUNT;
            const int room = x + ((i + 1) * width) / NOTE_COUNT - left;
            const int bar = room > 1 ? room - 1 : 1;

            if (note >= range_low(view) && note <= range_high(view)) {
                const int tall = strlen(NOTE_NAMES[note % 12]) > 1 ? (bars * 2) / 3 : bars;

                if (view->on) {
                    canvas_fill(canvas, left, y, bar, tall, true);
                } else {
                    canvas_checker(canvas, left, y, bar, tall);
                }
            } else {
                canvas_pixel(canvas, left, y + bars - 1, true);
            }
        }
    } else {
        for (int column = 0; column < width; ++column) {
            const int note = FIRST_NOTE + (column * NOTE_COUNT) / width;

            if (note >= range_low(view) && note <= range_high(view)) {
                if (view->on) {
                    canvas_fill(canvas, x + column, y, 1, bars, true);
                } else {
                    canvas_checker(canvas, x + column, y, 1, bars);
                }
            } else {
                canvas_pixel(canvas, x + column, y + bars - 1, true);
            }
        }
    }

    if (caret > 0 && view->on && view->playing >= FIRST_NOTE && view->playing <= LAST_NOTE) {
        const int middle = x + ((2 * (view->playing - FIRST_NOTE) + 1) * width) / (2 * NOTE_COUNT);

        canvas_pixel(canvas, middle, y + bars + 1, true);
        canvas_fill(canvas, middle - 1, y + bars + 2, 3, 1, true);
    }
}

/** The voices that sound: "-2 -1 +1" */
static void voices_text(char* text, size_t size, const RangeOctaverView* view) {
    snprintf(text, size, "%s%s%s", view->down2 > SILENT_DB + 0.05f ? "-2 " : "", view->down1 > SILENT_DB + 0.05f ? "-1 " : "",
             view->up1 > SILENT_DB + 0.05f ? "+1" : "");
    for (size_t length = strlen(text); length > 0 && text[length - 1] == ' '; --length) {
        text[length - 1] = '\0';
    }
}

static void render_range(const RangeOctaverView* view, Canvas* canvas) {
    const int w = canvas->width;
    const int h = canvas->height;
    char range[20], modes[20];

    range_text(range, sizeof(range), view);

    if (h < 14) {
        /* a footer: the range and the note that plays */
        const int y = h >= 9 ? 1 : (h - 5) / 2;
        const bool big = h >= 9 && canvas_text_width(FONT_STYLE_BIG, (int) strlen(range)) + 24 <= w;
        int right = w;

        if (!view->on) {
            canvas_text_right(canvas, w, (h - 5) / 2, FONT_STYLE_SMALL, "OFF", true);
            right = w - 14;
        } else {
            right = draw_playing(canvas, view, w, big ? y : (h - 5) / 2, big ? FONT_STYLE_BIG : FONT_STYLE_SMALL) - 2;
        }
        canvas_text_fit(canvas, 0, big ? y : (h - 5) / 2, right, big, range, true);
        return;
    }

    const bool large = h >= 34;
    const int title = large ? 9 : 7;
    const int note_left = draw_playing(canvas, view, w, 0, large ? FONT_STYLE_BIG : FONT_STYLE_SMALL);

    canvas_text_fit(canvas, 0, large ? 1 : 1, note_left - 2, large, range, true);

    const int footer = large ? 7 : 0;
    draw_map(canvas, view, 0, title + 1, w, h - title - 1 - footer);

    if (footer > 0) {
        mode_text(modes, sizeof(modes), view, canvas_chars_that_fit(FONT_STYLE_SMALL, w));
        if (modes[0] == '\0') {
            voices_text(modes, sizeof(modes), view);
        }
        canvas_text(canvas, 0, h - 5, FONT_STYLE_SMALL, modes, true);
    } else if (!view->on) {
        canvas_text_right(canvas, w, 1, FONT_STYLE_SMALL, "OFF", true);
    }
}

/** A lower case e, 3 x 5, for the thinnest string (the small font has capitals only) */
static void draw_small_e(Canvas* canvas, int x, int y) {
    static const uint8_t rows[5] = { 0x2, 0x5, 0x7, 0x4, 0x3 };

    for (int j = 0; j < 5; ++j) {
        for (int i = 0; i < 3; ++i) {
            if (rows[j] & (0x4u >> i)) {
                canvas_pixel(canvas, x + i, y + j, true);
            }
        }
    }
}

/**
 * The neck of a guitar, the thinnest string on top: the open strings at the left and as many frets as fit. A square on
 * each position whose note is in the range, a ringed one where the note that plays is.
 */
static void render_neck(const RangeOctaverView* view, Canvas* canvas) {
    const int w = canvas->width;
    const int h = canvas->height;
    const bool titled = h >= 46;
    const int top = titled ? 9 : 0;
    const int row = (h - top) / STRINGS;
    const bool letters = row >= 6;
    /* the names of the strings, then the notes of the open strings, then the nut */
    const int open_x = letters ? 6 : 1;
    const int nut = open_x + 3;
    int fret_width = (w - nut - 1) / FRETS;

    if (fret_width < 5) {
        fret_width = 5;
    }

    int frets = (w - nut - 1) / fret_width;
    if (frets > FRETS) {
        frets = FRETS;
    }

    if (row < 4 || frets < 1) {
        render_range(view, canvas);
        return;
    }

    if (titled) {
        char range[20];

        range_text(range, sizeof(range), view);
        canvas_text_fit(canvas, 0, 0, draw_playing(canvas, view, w, 0, FONT_STYLE_BIG) - 2, true, range, true);
        if (!view->on) {
            canvas_text_right(canvas, w, 1, FONT_STYLE_SMALL, "OFF", true);
        }
    }

    const int dot = row >= 6 ? 3 : 2;
    const int board = nut + frets * fret_width;

    for (int string = 0; string < STRINGS; ++string) {
        const int middle = top + string * row + row / 2;

        /* the string: dotted, so the notes stand out */
        canvas_dotted_hline(canvas, nut + 1, middle, board - nut, 3);

        if (letters) {
            const char* name = NOTE_NAMES[OPEN_NOTES[string] % 12];

            if (string == 0) {
                draw_small_e(canvas, 0, middle - 2);
            } else {
                canvas_text(canvas, 0, middle - 2, FONT_STYLE_SMALL, name, true);
            }
        }

        for (int fret = 0; fret <= frets; ++fret) {
            const int note = OPEN_NOTES[string] + fret;
            /* the note of the open string is before the nut; a fretted one in the middle of its fret */
            const int centre = fret == 0 ? open_x : nut + (fret - 1) * fret_width + fret_width / 2 + 1;
            const bool inside = note >= range_low(view) && note <= range_high(view);

            if (view->on && note == view->playing) {
                canvas_fill(canvas, centre - 2, middle - 2, 5, 5, true);
                canvas_pixel(canvas, centre, middle, false);
            } else if (inside) {
                if (view->on) {
                    canvas_fill(canvas, centre - dot / 2, middle - dot / 2, dot, dot, true);
                } else {
                    canvas_checker(canvas, centre - dot / 2, middle - dot / 2, dot, dot);
                }
            }
        }
    }

    /* the nut, and a mark over the 12th fret */
    canvas_fill(canvas, nut, top + row / 2, 1, (STRINGS - 1) * row + 1, true);
    if (frets >= 12) {
        const int x = nut + 12 * fret_width;

        for (int y = top + row / 2; y <= top + row / 2 + (STRINGS - 1) * row; y += 2) {
            canvas_pixel(canvas, x, y, true);
        }
    }
}

static float level_position(float db) {
    return db <= SILENT_DB + 0.05f ? 0.0f : (db - SILENT_DB) / (12.0f - SILENT_DB);
}

static void level_text(char* text, size_t size, float db) {
    if (db <= SILENT_DB + 0.05f) {
        snprintf(text, size, "OFF");
    } else {
        const int whole = (int) (db < 0.0f ? db - 0.5f : db + 0.5f);

        snprintf(text, size, "%s%d", whole > 0 ? "+" : "", whole);
    }
}

static void render_voices(const RangeOctaverView* view, Canvas* canvas) {
    static const char* const names[4] = { "DIR", "-2", "-1", "+1" };
    static const char* const short_names[4] = { "D", "-2", "-1", "+1" };
    const float values[4] = { view->direct, view->down2, view->down1, view->up1 };
    WidgetLevel levels[4];
    char texts[4][8];

    for (int i = 0; i < 4; ++i) {
        level_text(texts[i], sizeof(texts[i]), values[i]);
        levels[i].name = names[i];
        levels[i].short_name = short_names[i];
        levels[i].value = texts[i];
        levels[i].position = level_position(values[i]);
    }
    widget_draw_levels(canvas, 0, 0, canvas->width, canvas->height, levels, 4, level_position(0.0f), !view->on);
}

static void render_widget(const void* plugin, int widget, Canvas* canvas) {
    const RangeOctaverView* view = &((const RangeOctaverWidgets*) plugin)->view;

    if (widget == WIDGET_RANGE) {
        render_range(view, canvas);
    } else if (widget == WIDGET_NECK) {
        render_neck(view, canvas);
    } else if (widget == WIDGET_VOICES) {
        render_voices(view, canvas);
    }
}

void range_octaver_widgets_run(RangeOctaverWidgets* widgets, uint32_t frames, double sample_rate) {
    if (widgets->host.draw == NULL) {
        return;
    }

    const RangeOctaverView* view = &widgets->view;
    uint32_t map = WIDGET_HASH_SEED;

    map = widget_hash(map, (uint32_t) view->on);
    map = widget_hash(map, (uint32_t) view->low);
    map = widget_hash(map, (uint32_t) view->high);
    map = widget_hash(map, (uint32_t) view->playing);

    uint32_t range = widget_hash(map, (uint32_t) view->lowest_only);
    range = widget_hash(range, (uint32_t) view->vintage);
    range = widget_hash(range, (uint32_t) view->split);

    uint32_t voices = widget_hash(WIDGET_HASH_SEED, (uint32_t) view->on);
    const float levels[4] = { view->direct, view->down2, view->down1, view->up1 };
    for (int i = 0; i < 4; ++i) {
        voices = widget_hash(voices, (uint32_t) (int) ((levels[i] - SILENT_DB) * 2.0f));
    }

    const uint32_t signatures[WIDGET_COUNT] = { range, map, voices };
    widgets_run(&widgets->host, frames, sample_rate, signatures, render_widget, widgets);
}
