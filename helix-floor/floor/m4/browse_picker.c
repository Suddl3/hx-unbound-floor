/* Browsing settings: the block picker (browse.h), and what the home wheel shares with it (br_model_*, br_favorite_*,
 * br_output_*: plain arguments, no view).
 *
 * The picker's own routines keep moving its cursors; every load they make is a `bl` that goes through one of the holds below,
 * which skips it while Blocks isn't Default. The routines themselves are entered through ours, which tell the core where the
 * cursor ended. So whatever opens or moves a column, either the cursor is on the loaded thing or the core waits on it.
 *
 * The view (BP): +0x40 shown, +0x41 / +0x4a the next notice of a favorite / a model is our own, +0x43 the column (0 categories,
 * 1 types, 2 models, 3 split, 4 input, 5 output, 6 favorites, 7 a favorite to replace), +0x44 / +0x47 row and first row of the
 * categories, inputs and outputs, +0x46 / +0x49 of the models, +0x4b / +0x4d the category and type the block's model is from,
 * +0x4f / +0x51 those of the cursor (a byte for each half of a dual block), +0x54 the cursor (a word for each half). */

#define BP 0x28188eb8u
#define BP_COLUMN R8(BP + 0x43u)
#define BP_INSPECTOR_MODE 0x60u                         /* in the block inspector's data: 5 = it edits the favorite */
#define BP_GRID 0x2818c104u                             /* the home grid's copy of the chain */
enum { BP_CATEGORIES, BP_TYPES, BP_MODELS, BP_SPLIT, BP_INPUT, BP_OUTPUT, BP_FAVORITES };
enum { BP_DUAL = 11, BP_CAB = 14, BP_LOOPER = 18 };     /* categories: Amp+Cab, Cab, Looper */

#define BP_PRESET F(0x28114a1cu, u32 (*)(void))
#define BP_SELECTED F(0x281043e8u, u32 (*)(u8 *))       /* (the half, or the row) -> position */
#define BP_DESC F(0x28148cccu, int (*)(u32, u32, void *))
#define BP_REFRESH F(0x2814babcu, int (*)(u32, u32))    /* which models fit this block */
#define BP_COUNT F(0x2814781cu, u32 (*)(u32, u32))
#define BP_AVAILABLE F(0x28147b34u, int (*)(u32, u32, u32, u32, u8 *))
#define BP_ITEM_DESC F(0x28147b7cu, int (*)(u32, u32, u32, void *))
#define BP_ITEM_NAME F(0x2814786cu, int (*)(const void *, char *, u32))
#define BP_ASSIGN F(0x28148a84u, int (*)(u32, u32, void *))
#define BP_MODEL_A F(0x28138680u, int (*)(u32, u32, void *))
#define BP_MODEL_B F(0x28138774u, int (*)(u32, u32, void *))
#define BP_SET_MODELS F(0x281388c8u, int (*)(u32, u32, void *))
#define BP_SETTING F(0x28150828u, int (*)(u32, void *))
#define BP_STORE F(0x280b2dd8u, u32 (*)(void))          /* the favorites */
#define BP_FAV_COUNT F(0x280b20f0u, u32 (*)(u32))
#define BP_FAV_DESC F(0x280b21d0u, void (*)(u32, u32, void *))
#define BP_FAV_OF F(0x28138868u, int (*)(u32, u32, u32 *))
#define BP_FAV_LOAD F(0x280c9190u, void (*)(void *, u32, u32))
#define BP_LOOPER_AT F(0x281073c0u, int (*)(u32 *))
#define BP_SPLIT_OF F(0x28139f28u, int (*)(u32, u32, u32 *))
#define BP_SET_SPLIT F(0x28139f94u, int (*)(u32, u32, u32))
#define BP_INPUT_OF F(0x28139a24u, int (*)(u32, u32, u8 *))
#define BP_SET_INPUT F(0x28139ac0u, int (*)(u32, u32, u32))
#define BP_INPUT_OK F(0x28148fd4u, int (*)(u32, u32, u8 *, u32))
#define BP_OUTPUT_OF F(0x28139bb0u, int (*)(u32, u32, u8 *))
#define BP_SET_OUTPUT F(0x28139c4cu, int (*)(u32, u32, u32))
#define BP_OUTPUT_OK F(0x28147b58u, int (*)(u32, u32, u8 *))
#define BP_SPILLOVER F(0x28091eacu, int (*)(void))      /* Preset Spillover: path 2 is not there */
#define BP_GRID_OWN_INPUT F(0x280d1ac4u, int (*)(u32, u32))     /* (grid, path): its row B has its own input */

#define BP_SYNC F(0x280c921cu, void (*)(u32))           /* the cursors to the block's model */
#define BP_LAYOUT F(0x280c9accu, void (*)(u32))
#define BP_FAV_ROW F(0x280cb81cu, void (*)(u32, u32))   /* the favorites' cursor and first row */
#define BP_DRAW_SPLIT F(0x280c8decu, void (*)(u32))
#define BP_DRAW_INPUT F(0x280c8edcu, void (*)(u32))
#define BP_DRAW_OUTPUT F(0x280c8fd0u, void (*)(u32))
#define BP_DRAW_MODELS F(0x280c9798u, void (*)(u32))
#define BP_DRAW_FAVORITES F(0x280c992cu, void (*)(u32))
#define BP_WIDGETS_LOCK F(0x2808ee38u, void (*)(void))
#define BP_WIDGETS_UNLOCK F(0x2808ee44u, void (*)(void))
#define BP_LOCK F(0x2808c268u, void (*)(void))          /* the event post's lock, which listeners run in; a task that has it */
#define BP_UNLOCK F(0x2808c274u, void (*)(void))        /* can take it again */
#define BP_RENDER F(0x2808a060u, void (*)(int, int))
#define BP_RESHOW_VIEW F(0x28092998u, void (*)(void))
#define BP_RESHOW_LAYER F(0x280929f8u, void (*)(void))

/* The routines our hooks enter instead: their first 4 bytes, then the rest of them. */
#define BP_REST(name, first, rest)                                                                                           \
    __attribute__((naked, used)) static void name(void)                                                                      \
    {                                                                                                                        \
        __asm__(first "\n ldr.w pc, 1f\n .p2align 2\n1: .word " rest " + 1\n");                                              \
    }
BP_REST(bp_enter_rest, "push.w {r4-r11, lr}", "0x280ca008")
BP_REST(bp_model_rest, "push.w {r4-r8, lr}", "0x280caa04")
BP_REST(bp_favorite_rest, "push.w {r4-r10, lr}", "0x280cacec")
BP_REST(bp_input_rest, "push.w {r4-r9, lr}", "0x280caf3c")
BP_REST(bp_output_rest, "push.w {r4-r8, lr}", "0x280cb058")
BP_REST(bp_notice_rest, "push {r4-r7, lr}\n sub sp, #12", "0x280c9d7c")
BP_REST(bp_panel_key_rest, "push.w {r4-r11, lr}", "0x280b0000")
BP_REST(bp_panel_knob_rest, "push.w {r4-r8, lr}", "0x280ae6dc")
BP_REST(bp_show_rest, "push.w {r4-r11, lr}", "0x280cba10")
#define BP_SHOW ((void (*)(u32, u32, u32))bp_show_rest)
#define BP_ENTER ((int (*)(u32, u32))bp_enter_rest)
#define BP_STEP_MODEL ((int (*)(u32, int))bp_model_rest)
#define BP_STEP_FAVORITE ((int (*)(u32, int))bp_favorite_rest)
#define BP_NOTICE ((int (*)(u32, u32))bp_notice_rest)
#define BP_PANEL_KEY ((void (*)(u32, u32))bp_panel_key_rest)
#define BP_PANEL_KNOB ((void (*)(u32, u32))bp_panel_knob_rest)

/* ==== by position: what is loaded, what can be loaded, and the loads (for the picker and the home wheel) ==== */

/* A model as an item: BR_MODEL(half, category, type, its place in that list). An empty block is BR_NONE. */
#define BR_NONE 0u
#define BR_MODEL(half, cat, type, n) (0x40000000u | (u32)(half) << 24 | (u32)(cat) << 16 | (u32)(type) << 8 | (n))
#define BR_HALF(item) ((item) >> 24 & 1u)
#define BR_CAT(item) ((item) >> 16 & 0xffu)
#define BR_TYPE(item) ((item) >> 8 & 0xffu)
#define BR_N(item) ((item) & 0xffu)
#define BR_NO_FAVORITE (~0u)

struct br_desc {                                        /* the firmware's description of a block's model */
    u8 dual, models[8], x[3];                           /* two preset ids, unaligned; the second ~0: none */
    struct { u8 cat, type, x[2]; u32 n, y[3]; } half[2];
};

static u32 br_mix(u32 h, u32 v) { return (h ^ v) * 0x01000193u; }

static int br_block_desc(u32 block, struct br_desc *d)  /* 0: empty, or not a block */
{
    d->half[0].cat = 0;
    return BP_DESC(BP_PRESET(), block, d) >= 0 && d->half[0].cat;
}

/* the model in a block (a dual block's half 0 or 1) */
u32 br_model_loaded(u32 block, u32 half)
{
    struct br_desc d;
    if (!br_block_desc(block, &d)) return BR_NONE;
    return BR_MODEL(half, d.half[half].cat, d.half[half].type, d.half[half].n);
}

/* Can the block take it now? Asked anew of the firmware (DSP room, the engine lock, one looper ...), not of what was grey when
 * the list opened. */
int br_model_available(u32 block, u32 item)
{
    u8 ok = 0;
    if (item == BR_NONE || BR_N(item) >= BP_COUNT(BR_CAT(item), BR_TYPE(item))) return 0;
    BP_REFRESH(BP_PRESET(), block);
    BP_AVAILABLE(block / 20u, BR_CAT(item), BR_TYPE(item), BR_N(item), &ok);
    return ok;
}

static int br_two_cabs(u32 cat, u32 type) { return cat == BP_CAB && (type & 0xfdu) == 1; }

/* Load a model as the picker does: the second half of a dual block alone, a dual cab's first half alone (unless the two are set
 * to move together), else the whole block. 0: not loaded. */
int br_model_load(u32 block, u32 item)
{
    struct br_desc d, was;
    u32 linked[4] = { 0 }, half = BR_HALF(item);
    int full = br_block_desc(block, &was);
    if (!br_model_available(block, item) || BP_ITEM_DESC(BR_CAT(item), BR_TYPE(item), BR_N(item), &d) < 0) return 0;
    if (half) {
        if (!full || !was.dual) return 0;
        d.dual = 1;
        for (int i = 0; i < 4; i++) d.models[4 + i] = d.models[i];
        BP_MODEL_A(BP_PRESET(), block, d.models);
        BP_SET_MODELS(BP_PRESET(), block, &d);
    } else {
        if (br_two_cabs(d.half[0].cat, d.half[0].type) && full && br_two_cabs(was.half[0].cat, was.half[0].type)) {
            BP_SETTING(0x88, linked);
            if (!linked[1]) {
                d.dual = 1;
                BP_MODEL_B(BP_PRESET(), block, d.models + 4);
            }
        }
        BP_ASSIGN(BP_PRESET(), block, &d);
    }
    return br_model_loaded(block, half) == item;
}

/* its name, at most `room` characters with the 0 (the firmware's copy leaves the 0 out where the name fills the room); empty for
 * BR_NONE and for a number past its list */
void br_model_name(u32 item, char *out, u32 room)
{
    u32 at[2] = { BR_CAT(item) | BR_TYPE(item) << 8, BR_N(item) };
    if (!room) return;
    out[0] = 0;
    if (item == BR_NONE || BR_N(item) >= BP_COUNT(BR_CAT(item), BR_TYPE(item))) return;
    BP_ITEM_NAME(at, out, room);
    out[room - 1] = 0;
}

/* the favorite the firmware says the block came from, whatever was changed since */
u32 br_favorite_loaded(u32 block)
{
    u32 n = BR_NO_FAVORITE;
    if (BP_FAV_OF(BP_PRESET(), block, &n) < 0 || n >= BP_FAV_COUNT(BP_STORE())) return BR_NO_FAVORITE;
    return n;
}

int br_favorite_available(u32 block, u32 n)
{
    struct br_desc d;
    u32 at;
    u8 ok = 0;
    if (n >= BP_FAV_COUNT(BP_STORE())) return 0;
    BP_REFRESH(BP_PRESET(), block);
    BP_FAV_DESC(BP_STORE(), n, &d);
    BP_AVAILABLE(block / 20u, d.half[0].cat, d.half[0].type, d.half[0].n, &ok);
    return ok && (d.half[0].cat != BP_LOOPER || !BP_LOOPER_AT(&at) || at == block);
}

int br_favorite_load(u32 block, u32 n)
{
    struct br_desc d;
    if (!br_favorite_available(block, n)) return 0;
    BP_FAV_DESC(BP_STORE(), n, &d);
    BP_FAV_LOAD(&d, block, n);
    return br_favorite_loaded(block) == n;
}

/* split types in the picker's order */
static const u16 br_splits[4] = { 0x101, 0x100, 0x102, 0x233 };

u32 br_split_loaded(u32 block)
{
    u32 model = 0, n = 0;
    BP_SPLIT_OF(BP_PRESET(), block / 20u, &model);
    while (n < 4 && br_splits[n] != model) n++;
    return n;
}

int br_split_load(u32 block, u32 n)
{
    if (n >= 4) return 0;
    BP_SET_SPLIT(BP_PRESET(), block / 20u, br_splits[n]);
    return br_split_loaded(block) == n;
}

u32 br_input_loaded(u32 block)
{
    u8 n = 0xff;
    BP_INPUT_OF(BP_PRESET(), block, &n);
    return n;
}

int br_input_available(u32 block, u32 n)                /* path 1 always has an input */
{
    u8 ok = 1;
    if (n > 16 || (!n && block < 20)) return 0;
    BP_INPUT_OK(BP_PRESET(), n, &ok, 0);
    return ok;
}

int br_input_load(u32 block, u32 n)
{
    if (!br_input_available(block, n)) return 0;
    BP_SET_INPUT(BP_PRESET(), block, n);
    return br_input_loaded(block) == n;
}

u32 br_output_loaded(u32 block)
{
    u8 n = 0xff;
    BP_OUTPUT_OF(BP_PRESET(), block, &n);
    return n;
}

int br_output_available(u32 block, u32 n)               /* 2, 3, 4: into path 2, its row B and both */
{
    u8 ok = 0;
    if (!n || n > 12) return 0;
    if (n >= 2 && n <= 4)
        return block < 20 && !BP_SPILLOVER() && (n == 2 || BP_GRID_OWN_INPUT(BP_GRID, 1));
    BP_OUTPUT_OK(BP_PRESET(), n, &ok);
    return ok;
}

int br_output_load(u32 block, u32 n)
{
    if (!br_output_available(block, n)) return 0;
    BP_SET_OUTPUT(BP_PRESET(), block, n);
    return br_output_loaded(block) == n;
}

/* Everything whose change from elsewhere must drop a waiting model: which block and half is selected, what is in it, the
 * favorite it came from, how many favorites there are, and the rest of the chain (not bypass, not the block's own place in the
 * grid's copy, which follows our own load a moment later). */
u32 br_block_context(void)
{
    struct br_desc d;
    u8 half;
    u32 block = BP_SELECTED(&half), h = br_mix(br_mix(0x811c9dc5u, block), half);
    if (br_block_desc(block, &d)) {
        h = br_mix(h, d.dual);
        for (int i = 0; i < 8; i++) h = br_mix(h, d.models[i]);
        for (int i = 0; i <= (d.dual != 0); i++) h = br_mix(h, BR_MODEL(i, d.half[i].cat, d.half[i].type, d.half[i].n));
    }
    h = br_mix(br_mix(h, br_favorite_loaded(block)), BP_FAV_COUNT(BP_STORE()));
    for (u32 i = 0x21; i < 0x2b; i++) h = br_mix(h, R8(BP_GRID + i));
    for (u32 i = 0; i < 32; i++) {                      /* by path, row, column; an empty place's model word means nothing */
        u32 at = 10u * (i >> 3) + (i & 7u) + 1u;
        if (at != block) h = br_mix(h, R8(BP_GRID + 0x4du + i) ? R32(BP_GRID + 0x70u + 4u * at) : 0);
    }
    return h;
}

/* ==== the picker ==== */

static u32 bp_block(void) { return BP_SELECTED(0); }

static u32 bp_half(void)
{
    u8 half;
    BP_SELECTED(&half);
    return half & 1u;
}

static u32 bp_favorite_sum(u32 n)
{
    u32 h = n, at = BP_STORE() + n * 0x150u;
    for (u32 i = 0; i < 0x150u; i += 4) h = br_mix(h, R32(at + i));
    return h;
}

static u32 bp_cursor(u32 column)                        /* the highlight, as that column's item */
{
    u32 half;
    if (column == BP_INPUT || column == BP_OUTPUT) return R8(BP + 0x4fu);
    if (column != BP_MODELS) return R32(BP + 0x54u);
    half = bp_half();
    return BR_MODEL(half, R8(BP + 0x4fu + half), R8(BP + 0x51u + half), R32(BP + 0x54u + 4u * half) & 0xffu);
}

/* shown(): the picker is up, in this column, and the highlight is still where it was left: when the firmware moves it (the view
 * is shown again, the block was moved), what waited is not what is highlighted any more. */
static int bp_shown(u32 column)
{
    u32 item;
    if (R8(0x28185241u) != 1 || !R8(BP + 0x40u) || BP_COLUMN != column) return 0;
    if (!br_waiting(BR_BLOCKS, &item) || item == bp_cursor(column)) return 1;
    br_marks.model_faded = 0;
    BP_RENDER(1, 0);
    return 0;
}

static int bp_models_shown(void) { return bp_shown(BP_MODELS); }
static int bp_split_shown(void) { return bp_shown(BP_SPLIT); }
static int bp_input_shown(void) { return bp_shown(BP_INPUT); }
static int bp_output_shown(void) { return bp_shown(BP_OUTPUT); }

static int bp_favorites_shown(void) { return bp_shown(BP_FAVORITES); }

/* what the waiting favorite (or the one about to wait) holds is in it too: the editor can change the list */
static u32 bp_favorites_context(void)
{
    u32 n;
    if (!br_waiting(BR_BLOCKS, &n)) n = R32(BP + 0x54u);
    return br_mix(br_block_context(), bp_favorite_sum(n));
}

static u32 bp_models_loaded(void) { return br_model_loaded(bp_block(), bp_half()); }
static u32 bp_favorites_loaded(void) { return br_favorite_loaded(bp_block()); }
static u32 bp_split_loaded(void) { return br_split_loaded(bp_block()); }
static u32 bp_input_loaded(void) { return br_input_loaded(bp_block()); }
static u32 bp_output_loaded(void) { return br_output_loaded(bp_block()); }

/* the category and type the block's model is from: the picker compares them with the cursor's when it opens a column */
static void bp_remember(void)
{
    struct br_desc d;
    int full = br_block_desc(bp_block(), &d);
    R8(BP + 0x4bu) = full ? d.half[0].cat : 0;
    R8(BP + 0x4du) = full ? d.half[0].type : 0;
    if (bp_half()) {
        R8(BP + 0x4cu) = full ? d.half[1].cat : 0;
        R8(BP + 0x4eu) = full ? d.half[1].type : 0;
    }
}

/* The models' cursors to the block's own, in the lists they are in. The firmware's own way there (BP_SYNC) takes the first with
 * the model's id: NAM captures share theirs. */
static void bp_own_rows(void)
{
    struct br_desc d;
    if (!br_block_desc(bp_block(), &d)) return;
    for (u32 i = 0; i <= bp_half(); i++)
        if (R8(BP + 0x4fu + i) == d.half[i].cat && R8(BP + 0x51u + i) == d.half[i].type)
            R32(BP + 0x54u + 4u * i) = d.half[i].n;
}

static const struct br_source bp_sources[7];

static int bp_waiting(void)
{
    const struct br_source *s = br_waiting(BR_BLOCKS, 0);
    return s >= bp_sources && s < bp_sources + 7;
}

/* what the drawing code reads: is the highlight faded, and the loaded one's place in the same list */
static void bp_marks(void)
{
    u32 column = BP_COLUMN, loaded;
    s16 row = -1;
    if (column == BP_MODELS) {
        loaded = bp_models_loaded();
        if (loaded != BR_NONE && !((loaded ^ bp_cursor(column)) & ~0xffu)) row = (s16)BR_N(loaded);
    } else if (column > BP_MODELS && column <= BP_FAVORITES) {
        loaded = bp_sources[column].loaded();
        if (loaded != BR_NO_FAVORITE) row = (s16)loaded;
    }
    br_marks.model_row = row;
    br_marks.model_faded = (u8)bp_waiting();
}

static void bp_draw(void)
{
    u32 column = BP_COLUMN;
    bp_marks();
    if (column == BP_MODELS) BP_DRAW_MODELS(BP);
    else if (column == BP_SPLIT) BP_DRAW_SPLIT(BP);
    else if (column == BP_INPUT) BP_DRAW_INPUT(BP);
    else if (column == BP_OUTPUT) BP_DRAW_OUTPUT(BP);
    else if (column == BP_FAVORITES) BP_DRAW_FAVORITES(BP);
    BP_RENDER(1, 0);
}

static int bp_models_load(u32 item)
{
    R8(BP + 0x4au) = 1;                                 /* the load's own notice moves nothing */
    if (!br_model_load(bp_block(), item)) {
        R8(BP + 0x4au) = 0;
        return 0;
    }
    bp_remember();
    bp_draw();
    return 1;
}

static int bp_favorites_load(u32 n)
{
    R8(BP + 0x41u) = 1;
    if (!br_favorite_load(bp_block(), n)) {
        R8(BP + 0x41u) = 0;
        return 0;
    }
    bp_remember();
    bp_draw();
    return 1;
}

static int bp_redrawn(int done)
{
    if (done) bp_draw();
    return done;
}

/* None as an input silences the path: only a press loads it (None as an output can't be chosen) */
static int bp_end_pause_ok(u32 n) { return n != 0; }

static int bp_split_load(u32 n) { return bp_redrawn(br_split_load(bp_block(), n)); }
static int bp_input_load(u32 n) { return bp_redrawn(br_input_load(bp_block(), n)); }
static int bp_output_load(u32 n) { return bp_redrawn(br_output_load(bp_block(), n)); }

/* home(): to the loaded thing in full. A model's list is left for the one the block's model is in, the favorites too unless the
 * block came from one; an empty block is None in the categories. */
static void bp_home(void)
{
    u32 column = BP_COLUMN, n;
    if (R8(0x28185241u) != 1 || !R8(BP + 0x40u)) return;
    if (column == BP_SPLIT) {
        n = bp_split_loaded();
        if (n < 4) R32(BP + 0x54u) = n;
        bp_draw();
    } else if (column == BP_INPUT || column == BP_OUTPUT) {
        BP_ENTER(BP, column);                           /* reads what is set, loads nothing */
        bp_draw();
    } else if (column == BP_FAVORITES && (n = bp_favorites_loaded()) != BR_NO_FAVORITE) {
        BP_FAV_ROW(BP, n);
        bp_draw();
    } else if (column == BP_MODELS || column == BP_FAVORITES) {
        BP_SYNC(BP);
        bp_own_rows();
        BP_ENTER(BP, R8(BP + 0x4bu + bp_half()) ? BP_MODELS : BP_CATEGORIES);   /* (the block's own list: loads nothing) */
        bp_marks();
        /* (0xff: not in the tab shown, amp_list.s al_desc: Look A opens the list on its own tab again) */
        if (column == BP_FAVORITES || R32(BP + 0x54u + 4u * bp_half()) == 0xffu) BP_RESHOW_VIEW();
        else BP_LAYOUT(BP);
        BP_RESHOW_LAYER();
        BP_RENDER(1, 0);
    }
}

static const struct br_source bp_sources[7] = {        /* by column */
    [BP_MODELS] = { BR_BLOCKS, 1, bp_models_loaded, br_block_context, bp_models_shown, 0, bp_models_load, bp_home },
    [BP_SPLIT] = { BR_BLOCKS, 1, bp_split_loaded, br_block_context, bp_split_shown, 0, bp_split_load, bp_home },
    [BP_INPUT] = { BR_BLOCKS, 1, bp_input_loaded, br_block_context, bp_input_shown, bp_end_pause_ok, bp_input_load,
                   bp_home },
    [BP_OUTPUT] = { BR_BLOCKS, 1, bp_output_loaded, br_block_context, bp_output_shown, bp_end_pause_ok, bp_output_load,
                    bp_home },
    [BP_FAVORITES] = { BR_BLOCKS, 1, bp_favorites_loaded, bp_favorites_context, bp_favorites_shown, 0, bp_favorites_load,
                       bp_home },
};

/* ---- the holds: in place of each load's `bl`; the firmware's routine returns to its caller as before ---- */

__attribute__((used)) static int bp_held(void) { return br_mode(BR_BLOCKS) != BR_AS_NOW; }

#define BP_HOLD(name, ask, stock)                                                                                            \
    __attribute__((naked)) void name(void)                                                                                   \
    {                                                                                                                        \
        __asm__("push {r0-r4, lr}\n bl " ask "\n cmp r0, #0\n pop.w {r0-r4, lr}\n bne 1f\n ldr.w pc, 2f\n"                   \
                "1: movs r0, #0\n bx lr\n .p2align 2\n2: .word " stock " + 1\n");                                            \
    }
BP_HOLD(br_hold_assign, "bp_held", "0x28148a84")
BP_HOLD(br_hold_models, "bp_held", "0x281388c8")
BP_HOLD(br_hold_favorite, "bp_held", "0x280c9190")
BP_HOLD(br_hold_input, "bp_held", "0x28139ac0")
BP_HOLD(br_hold_output, "bp_held", "0x28139c4c")
BP_HOLD(br_hold_split, "bp_split_held", "0x28139f94")   /* (the key routine steps the split types itself) */

static void bp_moved(u32 column)
{
    br_move(&bp_sources[column], bp_cursor(column));
    bp_marks();
}

__attribute__((used)) static int bp_split_held(void)
{
    if (!bp_held()) return 0;
    bp_moved(BP_SPLIT);
    return 1;
}

/* ---- in place of the picker's own routines ---- */

int br_pick_model(u32 view, int dir)                    /* a step in the models: 1: moved, the caller draws the list */
{
    int moved;
    if (!bp_held()) return BP_STEP_MODEL(view, dir);
    moved = BP_STEP_MODEL(view, dir);
    R8(BP + 0x4au) = 0;                                 /* nothing was loaded: the next notice is not ours */
    if (moved) bp_moved(BP_MODELS);
    return moved;
}

int br_pick_favorite(u32 view, int dir)                 /* column 6, and 7 where a step never loads */
{
    int moved = BP_STEP_FAVORITE(view, dir);
    if (moved && BP_COLUMN == BP_FAVORITES && bp_held()) {
        R8(BP + 0x41u) = 0;
        bp_moved(BP_FAVORITES);
    }
    return moved;
}

/* A step in the inputs or outputs. The firmware draws them on the load's notice, so a held step is drawn here; and where
 * nothing further can be chosen its cursor is left on a grey row, so it goes back. */
static int bp_end(u32 column, int (*step)(u32, int), int (*available)(u32, u32), u32 view, int dir)
{
    u8 was = R8(BP + 0x4fu), row = R8(BP + 0x44u), first = R8(BP + 0x47u), now;
    int moved = step(view, dir);
    if (!bp_held()) return moved;
    now = R8(BP + 0x4fu);
    if (now == was) return moved;
    if (!available(bp_block(), now)) {
        R8(BP + 0x4fu) = was;
        R8(BP + 0x44u) = row;
        R8(BP + 0x47u) = first;
        return 0;
    }
    bp_moved(column);
    bp_draw();
    return moved;
}

int br_pick_input(u32 view, int dir)
{
    return bp_end(BP_INPUT, (int (*)(u32, int))bp_input_rest, br_input_available, view, dir);
}

int br_pick_output(u32 view, int dir)
{
    return bp_end(BP_OUTPUT, (int (*)(u32, int))bp_output_rest, br_output_available, view, dir);
}

/* A column opens. The firmware expects the cursors of the block's own list to be on its model, as every step loads; after
 * browsing they are put there first. Any other list opens on its first model that fits, waiting for a press. Favorites wait also
 * where none fits: the press finds that out and goes back. */
static int bp_enter(u32 view, u32 column)
{
    struct br_desc d;
    u32 from = BP_COLUMN, n, item;
    int full, result;
    br_drop(BR_BLOCKS, 0);
    full = br_block_desc(bp_block(), &d);
    if (column == BP_TYPES) {
        if (from == BP_MODELS) R8(BP + 0x4bu) = R8(BP + 0x4fu);                 /* left: stay on this type */
        else if (full && R8(BP + 0x4fu) == d.half[0].cat) {
            R8(BP + 0x4bu) = d.half[0].cat;
            R8(BP + 0x51u) = d.half[0].type;
        }
    } else if (column == BP_MODELS) {
        bp_remember();
        bp_own_rows();
    } else if (column == BP_FAVORITES) {
        n = bp_favorites_loaded();
        R32(BP + 0x54u) = n != BR_NO_FAVORITE ? n : 0;  /* (0: where none fits the firmware leaves another list's place) */
    }
    result = BP_ENTER(view, column);
    if (column != BP_TYPES && column != BP_MODELS && column != BP_FAVORITES) {
        bp_marks();
        return result;
    }
    bp_remember();                                      /* (it noted the list it opened as the block's) */
    column = BP_COLUMN;                                 /* (once: the core's notices can change it) */
    if (column == BP_MODELS || column == BP_FAVORITES) {
        item = bp_cursor(column);
        if (item != bp_sources[column].loaded()
            && (column == BP_MODELS ? br_model_available(bp_block(), item) : item < BP_FAV_COUNT(BP_STORE())))
            br_arrive(&bp_sources[column], item);
    }
    bp_marks();
    return result;
}

/* Two tasks come here: the key listener, and the navigation when it shows the view. What waits is changed only under the
 * listeners' lock, so the second takes it; the firmware's show routine takes it too there, for its own listeners. */
int br_pick_enter(u32 view, u32 column)
{
    int result;
    if (!bp_held()) return BP_ENTER(view, column);
    BP_LOCK();
    result = bp_enter(view, column);
    BP_UNLOCK();
    return result;
}

/* Blocks is Default and nothing waits or is drawn faded */
__attribute__((used)) static int bp_idle(void)
{
    return !bp_held() && !br_waiting(BR_BLOCKS, 0) && !br_marks.model_faded && !br_marks.wheel_faded;
}

/* The view shown or hidden. While idle the firmware's routine runs alone, with the registers and the stack as they came: opening
 * a column there can be the deepest path of the task that changes the views. */
__attribute__((naked)) void br_pick_show(void)
{
    __asm__("push {r0-r4, lr}\n bl bp_idle\n cmp r0, #0\n pop.w {r0-r4, lr}\n beq.w bp_show\n b.w bp_show_rest\n");
}

/* An output, a split and an empty block open without the routine above, and path 2's split on path 1's type. */
__attribute__((used)) static void bp_show(u32 layer, u32 show, u32 view)
{
    s16 row = br_marks.model_row;
    u8 up = R8(BP + 0x40u);
    u32 n;
    BP_SHOW(layer, show, view);
    if (layer || !show || !bp_held()) return;
    BP_LOCK();
    if (!up && BP_COLUMN == BP_SPLIT && (n = bp_split_loaded()) < 4 && n != R32(BP + 0x54u)) {
        R32(BP + 0x54u) = n;
        row = -1;
    }
    bp_marks();
    if (br_marks.model_row != row) bp_draw();
    BP_UNLOCK();
}

/* The view's columns laid out, as it is shown. The screen has just been made black, but each divider and arrow still knows the
 * place it had, and the paint would black that out again: over the types' names after a split's list (its divider is further
 * right), over a split's name where the types' arrow was. So those places are forgotten first; the layout and the paint note
 * the new ones. A tail call, and nothing of Browsing's is asked: this is for every setting. */
#define BP_REDRAW(i) (view + ((i) < 2 ? 0x94u : 0x16cu) + 0x28u * (i))  /* the two dividers' redraw areas, the six arrows' */
void br_pick_layout(u32 view)
{
    BP_WIDGETS_LOCK();
    for (u32 i = 0; i < 8; i++) {
        u32 at = BP_REDRAW(i);
        R32(at) = R32(at + 4) = 0;                      /* what is blacked out: width, height */
        R32(at + 0x10) = R32(at + 0x14) = 0;            /* the place before: likewise */
    }
    BP_WIDGETS_UNLOCK();
    BP_LAYOUT(view);
}

/* in place of `the next notice is our own` after right opened the models (r4: 1, r6: the view) */
__attribute__((naked)) void br_pick_own(void)
{
    __asm__("bl bp_held\n cbnz r0, 1f\n strb.w r4, [r6, #0x4a]\n1: mov r0, r6\n ldr.w pc, 2f\n"
            " .p2align 2\n2: .word 0x280cb39b\n");
}

__attribute__((used)) static int bp_pressed(void)
{
    u32 column = BP_COLUMN;
    return !br_posted() && column > BP_TYPES && column <= BP_FAVORITES && br_press(&bp_sources[column]);
}

/* in place of a press's branch by the column (r4: the column): 1: the types; past them the picker closes, unless something
 * waited */
__attribute__((naked)) void br_pick_press(void)
{
    __asm__("cmp r4, #1\n beq 1f\n bl bp_pressed\n cbnz r0, 2f\n ldr.w pc, 3f\n1: ldr.w pc, 4f\n2: ldr.w pc, 5f\n"
            " .p2align 2\n3: .word 0x280cb677\n4: .word 0x280cb3bd\n5: .word 0x280cb24b\n");
}

/* The core's notices (on another task). While something waits here the picker doesn't follow them: a change that matters is in
 * the context, and the next tick drops what waits and puts the highlight back. The preset manager's own pass: they close the
 * picker. */
static int bp_edit_left(void);

int br_pick_notice(u32 view, u32 notice)
{
    int result;
    u8 kind = R8(notice + 4);
    int preset = R16(notice + 4) == 0xd3c8u && R32(notice + 8);
    if (!preset && (kind == 5 || kind == 7 || kind == 8) && bp_waiting()) return 0;
    result = BP_NOTICE(view, notice);
    bp_edit_left();                                     /* (the list can have left Favorites) */
    return result;
}

/* The inspector while the highlighted favorite isn't the one the block came from: with a wait, ACTION doesn't open the favorite's
 * editing, and where that is open already its keys and knobs do nothing: all of it is for the highlighted favorite. That holds on
 * Default too: between Clear Favorite and the list's leaving, the next favorite stands at the cleared one's place, and the block
 * came from none. (What is changed in the block, a move and a new name leave it the favorite's.) The highlight itself is asked,
 * not what waits. Of a key everything is held back (pressed, held and let go, which is what the firmware acts on). */
static int bp_favorite_other(void)
{
    return VIEW == 1 && R8(BP + 0x40u) && BP_COLUMN == BP_FAVORITES && R32(BP + 0x54u) != bp_favorites_loaded();
}

/* The favorite's editing is over: the list has left Favorites under it (Clear Favorite took away the one the block came from), and
 * its keys and knobs would take the highlighted model's place for a favorite's. 1: it was on still. */
#define BP_PANEL_MODE R8(0x28185254u + BP_INSPECTOR_MODE)
static int bp_edit_over(void)
{
    if (BP_PANEL_MODE != 5 || VIEW != 1 || !R8(BP + 0x40u) || BP_COLUMN == BP_FAVORITES) return 0;
    BP_PANEL_MODE = 0;
    return 1;
}

/* in place of the inspector's `strb.w r0, [r2, #0xa4]` where it is shown again, as after Clear: what it lays out next is the
 * block's knobs then, not the favorite's buttons */
__attribute__((naked)) void br_pick_panel_again(void)
{
    __asm__("strb.w r0, [r2, #0xa4]\n push {r2, lr}\n bl %c0\n pop {r2, pc}\n" : : "i"(bp_edit_over));
}

static int bp_edit_left(void)                           /* likewise where nothing has shown it again since */
{
    if (!bp_edit_over()) return 0;
    BP_RESHOW_LAYER();
    return 1;
}

void br_pick_panel_key(u32 event, u32 panel)
{
    u8 code = R8(event + 1), mode = R8(panel + BP_INSPECTOR_MODE);
    if (bp_edit_left()) return;
    if (((mode == 0 && code == 5 && bp_held()) || (mode == 5 && code >= 12 && code <= 17)) && bp_favorite_other()) return;
    BP_PANEL_KEY(event, panel);
}

void br_pick_panel_knob(u32 event, u32 panel)
{
    if (bp_edit_left()) return;
    if (R8(panel + BP_INSPECTOR_MODE) == 5 && R8(event + 1) < 6 && bp_favorite_other()) return;
    BP_PANEL_KNOB(event, panel);
}
