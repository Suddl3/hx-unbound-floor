/* Browsing settings: the faded highlight in the stock look (browse.h's marks). Each list's paint comes here as it takes the
 * widgets' lock: before it erases and draws, the rows are put in the styles the marks ask for, through the stock's own
 * setters, so its redraw areas stay right. The loaded row is bold white, the highlighted one bold at 60 % white; a row the
 * list greys (no room for it) keeps its grey. Nothing waiting (and nothing left to undo): not a widget is touched. Look A
 * draws cards of its own from the same marks (look_panel.c): there only the style is set here, the letters stay white.
 * A change of the marks shows with the next paint: who changes them asks for one (0x2808a060). */
#define WIDGETS_LOCK F(0x2808ee38, void (*)(void))      /* recursive */
#define LABEL_STYLE F(0x2808e0b0, void (*)(u32, u32))
#define LABEL_COLOUR F(0x2808e080, void (*)(u32, u32))
#define FADED_TEXT 0x999999u                            /* no stock text has this grey */

struct rows {                                           /* the stock's text list: a label a row, 0x30 apart */
    u32 count, picked;
    u32 x, y, step, anchor;
    u8 style, picked_style;
    u32 colour, labels;
};

static void fade_rows(const struct rows *l, int loaded, int faded, int grey)
{
    for (u32 i = 0; i < l->count; i++) {
        u32 label = l->labels + 0x30 * i, colour = R32(label + 0x1c);
        int here = i == l->picked;
        LABEL_STYLE(label, here || (faded && (int)i == loaded) ? l->picked_style : l->style);
        int dim = faded && here && grey;
        if (dim && colour == l->colour)
            LABEL_COLOUR(label, FADED_TEXT);
        else if (!dim && colour == FADED_TEXT)
            LABEL_COLOUR(label, l->colour);
    }
}

#define PRESET_LIST 0x2818ad84u                         /* the preset list's view: +0x5c the first preset shown */
#define PRESET_PAINT_SLOT 0x28175374u                   /* its layer node's paint: the stock's, or Look A's */

__attribute__((used)) void br_draw_presets(void)
{
    static u8 left;                                     /* rows in our styles */
    int faded = br_marks.preset_faded;
    WIDGETS_LOCK();
    if (!faded && !left)
        return;
    int loaded = br_marks.preset_row < 0 ? -1 : br_marks.preset_row - (int)R32(PRESET_LIST + 0x5c);
    int grey = R32(PRESET_PAINT_SLOT) == 0x280d12b9u;
    fade_rows((const struct rows *)(PRESET_LIST + 0xf5c), loaded, faded, grey);     /* the numbers, then the names */
    fade_rows((const struct rows *)(PRESET_LIST + 0x12f4), loaded, faded, grey);
    left = (u8)faded;
}

#ifndef BR_WITH_PICKER                                  /* (compiled alone: by the phase) */
#define BR_WITH_PICKER (PHASE >= 2)
#endif
#if BR_WITH_PICKER
#include "browse_rows.h"
#define PICKER_PAINT_SLOT 0x2817535cu                   /* the block picker's likewise */

/* the picker's list in the joystick's column: models, Favorites, split types, inputs or outputs */
__attribute__((used)) void br_draw_picker(void)
{
    static u8 left;                                     /* lists with rows in our styles: 1 the left one, 2 the models' */
    int column = R8(PICKER_VIEW + 0x43);
    u32 list = PICKER_LIST(column);
    int which = list == PICKER_LIST(COL_INPUT) ? 1 : 2;
    int now = br_marks.model_faded && column >= COL_MODELS ? which : 0;
    WIDGETS_LOCK();
    for (int k = 1; k <= 2; k++)                        /* also those of a column left since */
        if (left & ~now & k)
            fade_rows((const struct rows *)PICKER_LIST(k == 1 ? COL_INPUT : COL_MODELS), -1, 0, 0);
    if (now)
        fade_rows((const struct rows *)list, br_shown_row(column, br_marks.model_row), 1,
                  R32(PICKER_PAINT_SLOT) == 0x280cb84du);
    left = (u8)now;
}
#endif
