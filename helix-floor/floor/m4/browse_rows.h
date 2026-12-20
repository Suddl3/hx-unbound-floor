/* Browsing settings: which shown row of the block picker is the loaded one (br_marks.model_row). For the stock look
 * (browse_draw.c) and for Look A (look_panel.c), which defines BR_ROWS to place it. */
#ifndef BROWSE_ROWS_H
#define BROWSE_ROWS_H
#ifndef BR_ROWS
#define BR_ROWS
#endif
#define PICKER_VIEW 0x28188eb8u         /* +0x43 the column the joystick is in, +0x47 and +0x49 the first row shown */
enum { COL_MODELS = 2, COL_SPLIT, COL_INPUT, COL_OUTPUT, COL_FAVORITES };       /* 0 categories, 1 types */
#define PICKER_LIST(column) (PICKER_VIEW + ((column) == COL_INPUT || (column) == COL_OUTPUT ? 0xbd4u : 0x13fcu))

/* the shown row of entry `at` of the list in `column`; -1: not among the eight */
BR_ROWS static int br_shown_row(int column, int at)
{
    int first = column == COL_SPLIT ? 0 : R8(PICKER_VIEW + (column == COL_INPUT || column == COL_OUTPUT ? 0x47 : 0x49));
    int row = at - first;
    /* path 2's outputs: the stock leaves out 2..4, the ones to path 2 */
    if (column == COL_OUTPUT && (F(0x281043e8, u32 (*)(u32))(0) & 0xff) >= 20) {
        if (at >= 2 && at <= 4)
            return -1;
        for (int i = first < 2 ? 2 : first; i <= 4 && i < at; i++)
            row--;
    }
    return at >= first && row < 8 ? row : -1;
}
#endif
