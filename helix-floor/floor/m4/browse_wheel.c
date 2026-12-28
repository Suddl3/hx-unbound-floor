/* Browsing settings: the joystick wheel on the home screen (browse.h), which changes the selected block's model, or a split,
 * an input or an output.
 *
 * The firmware has no cursor here: its routine for one step (0x28091f38) reads what the block holds, works out the next thing
 * and loads it. While Blocks isn't Default the same routine runs with its reads answered from what waits (bw_at) instead of the
 * block, and with its loads noted (bw_to) instead of made. So the order, the skips, the favorites before the models and the two
 * ends are the firmware's own. What fits (DSP room, the engine lock) it asks of the real block, as always.
 *
 * A press (the joystick let go, not turned while it was held) or the delay then makes the calls that the routine would have
 * made. Two routines outside it are taken too, which only it uses: the next and the previous model read the block themselves.
 *
 * The panel's title shows the waiting thing, dimmed; the knobs and the chain stay with what is loaded. Home puts the loaded
 * one back, also where it only switches Focus View. */

#define PANEL 0x28185254u                               /* the knob panel (block inspector): +0 shown, +0x60 its mode, 0 knobs */
#define PANEL_PAINT F(0x280adca8u, int (*)(u32, int))   /* all of it, the title too; asks for a frame */

#define HOME_PAINT F(0x2808a060u, void (*)(int, int))   /* (1, 0): the home view (Focus View's scene) at the next frame */

#define BW_STORE_AT F(0x280b234cu, u32 (*)(u32, u32))   /* a favorite's record */
#define BW_FAV_NAME F(0x280b20fcu, void (*)(u32, u32, char *, u32))
#define BW_PLACE F(0x28147dc8u, int (*)(u32, u32, u32)) /* a favorite's block, and a looper's */
#define BW_PLACE_LOOPER F(0x28147e94u, int (*)(u32, u32, u32))
#define BW_MARK_FAVORITE F(0x28138c80u, int (*)(u32, u32, u32))
#define BW_SELECT F(0x281043ecu, int (*)(u32, u32))
#define BW_CLEAR F(0x281392f4u, int (*)(u32, u32))
#define BW_ASSIGN F(0x28148a8cu, int (*)(u32, u32, void *))
#define BW_SPLIT_ON F(0x2813a134u, int (*)(u32, u32, u32))
#define BW_ROW_B F(0x280d1ab4u, int (*)(u32, u32))      /* (grid, path): row B is in use */
#define BW_DECODE F(0x281410f4u, int (*)(const void *, void *))         /* a block's ids -> the core's element */
/* what is assigned to a favorite's block goes when a plain model takes its place: switches, then controllers */
#define BW_UNASSIGN_SWITCH F(0x280bd660u, void (*)(u32, u32))
#define BW_UNASSIGN F(0x280a94b4u, void (*)(u32, u32))
#define BW_UNASSIGN_BYPASS F(0x280a9530u, void (*)(u32, u32))
#define BW_SWITCHES 0x281855bcu
#define BW_CONTROLLERS 0x28180750u

/* something the wheel can be on */
enum { BW_NOTHING, BW_NONE, BW_MODEL, BW_FAVORITE, BW_SPLIT, BW_INPUT, BW_OUTPUT };
struct bw_thing {
    u32 kind, half, n;                                  /* n: the favorite, input or output, or the split's type */
    struct br_desc desc;                                /* the model (a favorite's too); None: the empty block's */
};
static struct bw_thing bw_at, bw_to;                    /* what waits; what the running step came to */
static u32 bw_favorite_mark;                            /* what the waiting favorite holds: the editor can move the list */
__attribute__((used)) static volatile u8 bw_stands, bw_takes;   /* a step runs: bw_at stands in for the block; its loads are noted */

#define BW_KIND(kind) ((kind) << 26)                    /* (a model's item has bit 30 and none of these) */

static u32 bw_item(const struct bw_thing *t)
{
    u32 half = t->half & 1u;
    if (t->kind == BW_MODEL)
        return BR_MODEL(half, t->desc.half[half].cat, t->desc.half[half].type, t->desc.half[half].n);
    return t->kind == BW_NONE ? BR_NONE : BW_KIND(t->kind) | t->n;
}

/* ---- in place of the step's own reads and loads ---- */

/* At a `bl` of the firmware's: to ours while the flag is set, else on to the routine it calls, with everything (the way back
 * too) as it was. */
#define BW_SITE(name, flag, ours, stock)                                                                                     \
    __attribute__((naked)) void name(void)                                                                                   \
    {                                                                                                                        \
        __asm__("ldr.w ip, 2f\n ldrb.w ip, [ip]\n cmp.w ip, #0\n beq 1f\n b.w " ours "\n1: ldr.w pc, 3f\n"                   \
                " .p2align 2\n2: .word " flag "\n3: .word " stock " + 1\n");                                                 \
    }
#define BW_OURS __attribute__((used)) static

BW_OURS int bw_byte_of(u32 preset, u32 block, u8 *out)  /* the input, the output */
{
    (void)preset, (void)block;
    *out = (u8)bw_at.n;
    return 0;
}

BW_OURS int bw_split_of(u32 preset, u32 path, u32 *out)
{
    (void)preset, (void)path;
    *out = bw_at.n;
    return 0;
}

BW_OURS int bw_full(void) { return bw_at.kind != BW_NONE; }

BW_OURS u32 bw_favorite_of(void) { return bw_at.kind == BW_FAVORITE ? bw_at.n : BR_NO_FAVORITE; }

static void bw_zero(void *at, u32 bytes)
{
    for (u32 i = 0; i < bytes; i++) ((volatile u8 *)at)[i] = 0;
}

static void bw_copy(void *to, const void *from, u32 bytes)
{
    for (u32 i = 0; i < bytes; i++) ((volatile u8 *)to)[i] = ((const u8 *)from)[i];
}

BW_OURS int bw_desc_of(u32 preset, u32 block, void *out)
{
    (void)preset, (void)block;
    bw_copy(out, &bw_at.desc, sizeof bw_at.desc);
    return 0;
}

BW_OURS int bw_ids_of(u32 preset, u32 block, void *out) /* dual or not and the two models */
{
    (void)preset, (void)block;
    bw_copy(out, &bw_at.desc, 9);
    return 0;
}

BW_OURS int bw_element_of(u32 core, const void *element, void *out)
{
    (void)core, (void)element;
    return BW_DECODE(&bw_at.desc, out);
}

BW_SITE(br_wheel_byte_in, "bw_stands", "bw_byte_of", "0x28139a24")
BW_SITE(br_wheel_byte_out, "bw_stands", "bw_byte_of", "0x28139bb0")
BW_SITE(br_wheel_split_of, "bw_stands", "bw_split_of", "0x28139f28")
BW_SITE(br_wheel_full, "bw_stands", "bw_full", "0x280d1ae4")
BW_SITE(br_wheel_favorite_of, "bw_stands", "bw_favorite_of", "0x280b2a38")
BW_SITE(br_wheel_desc_of, "bw_stands", "bw_desc_of", "0x28148ccc")
BW_SITE(br_wheel_ids_of, "bw_stands", "bw_ids_of", "0x281383bc")
BW_SITE(br_wheel_element_of, "bw_stands", "bw_element_of", "0x2813cee0")

static int bw_note(u32 kind, u32 n)
{
    bw_to.kind = kind;
    bw_to.n = n;
    return 0;
}

static void bw_empty(struct br_desc *d)
{
    for (u32 i = 0; i < sizeof *d; i++) ((volatile u8 *)d)[i] = i - 1u < 8u ? 0xff : 0;
}

BW_OURS int bw_skip(void) { return 0; }

BW_OURS int bw_note_model(u32 preset, u32 block, const void *desc)
{
    (void)preset, (void)block;
    bw_copy(&bw_to.desc, desc, sizeof bw_to.desc);
    return bw_note(BW_MODEL, 0);
}

BW_OURS int bw_note_favorite(u32 preset, u32 block, u32 n)
{
    (void)preset, (void)block;
    BP_FAV_DESC(BP_STORE(), n, &bw_to.desc);
    return bw_note(BW_FAVORITE, n);
}

BW_OURS int bw_note_none(void)
{
    bw_empty(&bw_to.desc);
    return bw_note(BW_NONE, 0);
}

BW_OURS int bw_note_input(u32 preset, u32 block, u32 n) { return (void)preset, (void)block, bw_note(BW_INPUT, n); }
BW_OURS int bw_note_output(u32 preset, u32 block, u32 n) { return (void)preset, (void)block, bw_note(BW_OUTPUT, n); }
BW_OURS int bw_note_split(u32 preset, u32 path, u32 n) { return (void)preset, (void)path, bw_note(BW_SPLIT, n); }

BW_OURS int bw_note_half(u32 block, u32 half)           /* (the select call that ends every load) */
{
    (void)block;
    bw_to.half = half & 1u;
    return 0;
}

BW_SITE(br_wheel_set_input, "bw_takes", "bw_note_input", "0x28139ac0")
BW_SITE(br_wheel_set_output, "bw_takes", "bw_note_output", "0x28139c4c")
BW_SITE(br_wheel_set_split, "bw_takes", "bw_note_split", "0x28139f94")
BW_SITE(br_wheel_split_on, "bw_takes", "bw_skip", "0x2813a134")
BW_SITE(br_wheel_place, "bw_takes", "bw_skip", "0x28147dc8")
BW_SITE(br_wheel_place_looper, "bw_takes", "bw_skip", "0x28147e94")
BW_SITE(br_wheel_mark, "bw_takes", "bw_note_favorite", "0x28138c80")
BW_SITE(br_wheel_select, "bw_takes", "bw_note_half", "0x281043ec")
BW_SITE(br_wheel_clear, "bw_takes", "bw_note_none", "0x281392f4")
BW_SITE(br_wheel_assign, "bw_takes", "bw_note_model", "0x28148a8c")
BW_SITE(br_wheel_unassign_switch, "bw_takes", "bw_skip", "0x280bd660")
BW_SITE(br_wheel_unassign, "bw_takes", "bw_skip", "0x280a94b4")
BW_SITE(br_wheel_unassign_bypass, "bw_takes", "bw_skip", "0x280a9530")

/* ---- the source ---- */

static int bw_shown(void) { return VIEW == 0 && R8(PANEL) && !R8(PANEL + 0x60u); }

static u32 bw_kind(u32 block, u32 half)                 /* of what is at a position; BW_NOTHING: the merge */
{
    u32 n = block % 20u;
    if (n == 0 || (n == 10 && half)) return BW_INPUT;
    if (n == 9 || (n == 19 && half)) return BW_OUTPUT;
    return n == 10 ? BW_SPLIT : n == 19 ? BW_NOTHING : BW_MODEL;
}

static u32 bw_loaded(void)
{
    u8 half;
    u32 block = BP_SELECTED(&half), kind = bw_kind(block, half), n = 0;
    if (kind == BW_NOTHING) return BR_NONE;
    if (kind == BW_MODEL) {
        n = half ? BR_NO_FAVORITE : br_favorite_loaded(block);
        return n == BR_NO_FAVORITE ? br_model_loaded(block, half) : BW_KIND(BW_FAVORITE) | n;
    }
    if (kind == BW_SPLIT) BP_SPLIT_OF(BP_PRESET(), block / 20u, &n);
    else n = kind == BW_INPUT ? br_input_loaded(block) : br_output_loaded(block);
    return BW_KIND(kind) | n;
}

/* A pause empties no block and silences no path: None, of the ends only path 2's input has one here, takes a press. */
static int bw_pause_ok(u32 item) { return item != BR_NONE && item != BW_KIND(BW_INPUT); }

static u32 bw_context(void)                             /* and another favorite at the waiting one's number */
{
    return br_mix(br_block_context(), bw_at.kind == BW_FAVORITE && bp_favorite_sum(bw_at.n) != bw_favorite_mark);
}

static int bw_load_model(u32 block, u32 half, u32 item)
{
    if (!br_model_available(block, item)) return 0;
    if (!half && br_favorite_loaded(block) != BR_NO_FAVORITE) {
        BW_UNASSIGN_SWITCH(BW_SWITCHES, block);
        BW_UNASSIGN(BW_CONTROLLERS, block);
        BW_UNASSIGN_BYPASS(BW_CONTROLLERS, block);
    }
    BW_ASSIGN(BP_PRESET(), block, &bw_at.desc);
    BW_SELECT(block, half);
    return 1;
}

static int bw_load_favorite(u32 block, u32 n)
{
    u32 block_at;
    if (!br_favorite_available(block, n)) return 0;
    block_at = BW_STORE_AT(BP_STORE(), n) + 0x2cu;
    if (R8(block_at) == 7) BW_PLACE_LOOPER(BP_PRESET(), block, block_at);
    else BW_PLACE(BP_PRESET(), block, block_at);
    BW_MARK_FAVORITE(BP_PRESET(), block, n);
    BW_SELECT(block, 0);
    return 1;
}

static int bw_load_none(u32 block)                      /* (the last of row B: the cursor can't stay there) */
{
    BW_CLEAR(BP_PRESET(), block);
    if (block % 20u > 10 && !BW_ROW_B(BP_GRID, block / 20u)) BW_SELECT(block - 10u, 0);
    return 1;
}

static int bw_load_split(u32 block, u32 half, u32 type)
{
    u32 path = block / 20u;
    BP_SET_SPLIT(BP_PRESET(), path, type);
    if (BP_GRID_OWN_INPUT(BP_GRID, path)) BW_SPLIT_ON(BP_PRESET(), path, 1);
    BW_SELECT(block, half);
    return 1;
}

static int bw_load(u32 item)
{
    u8 half;
    u32 block = BP_SELECTED(&half), kind = bw_at.kind;
    if (item != bw_item(&bw_at)) return 0;
    if (kind == BW_INPUT) return br_input_load(block, bw_at.n);
    if (kind == BW_OUTPUT) return br_output_load(block, bw_at.n);
    if (kind == BW_NONE) return bw_load_none(block);
    if (!(kind == BW_MODEL ? bw_load_model(block, bw_at.half, item) : kind == BW_FAVORITE ? bw_load_favorite(block, bw_at.n)
          : bw_load_split(block, half, bw_at.n))) return 0;
    return bw_loaded() == item;
}

/* An input or an output has its own picture in Focus View, which the home view paints: it is asked for too. */
static void bw_home(void)
{
    if (!bw_shown()) return;
    PANEL_PAINT(PANEL, 0);
    if (bw_at.kind >= BW_INPUT) HOME_PAINT(1, 0);
}

static const struct br_source bw_source = { BR_BLOCKS, 1, bw_loaded, bw_context, bw_shown, bw_pause_ok, bw_load, bw_home };

/* ---- the wheel and the press ---- */

#define BW_STEP F(0x28091f38u, void (*)(int))

/* Is what the step came to the block's own kind? Past an input's last the step goes on to the split types, the favorites and the
 * models, and below None to 255: calls the core refuses, or takes for the split. */
static int bw_fits(void)
{
    u8 half;
    u32 block = BP_SELECTED(&half), kind = bw_kind(block, half);
    if (kind == BW_MODEL) return bw_to.kind - BW_NONE <= BW_FAVORITE - BW_NONE;
    return kind != BW_NOTHING && bw_to.kind == kind && (kind == BW_SPLIT || bw_to.n <= (kind == BW_INPUT ? 16 : 12));
}

/* in place of the panel's call of the step, when the joystick's wheel is turned (it changes the selected block, so the chain's
 * highlight goes back there first) */
void br_wheel(int turned)
{
    br_drop(BR_CHAIN, 1);
    if (br_mode(BR_BLOCKS) == BR_AS_NOW) {
        BW_STEP(turned);
        return;
    }
    bw_to.kind = BW_NOTHING;
    bw_to.half = 0;
    bw_stands = br_waiting(BR_BLOCKS, 0) == &bw_source;
    bw_takes = 1;
    BW_STEP(turned);
    bw_takes = bw_stands = 0;
    if (!bw_fits()) return;                             /* past the last one: what waits goes on waiting */
    bw_copy(&bw_at, &bw_to, sizeof bw_at);
    if (bw_at.kind == BW_FAVORITE) bw_favorite_mark = bp_favorite_sum(bw_at.n);
    br_move(&bw_source, bw_item(&bw_at));
    br_marks.wheel_faded = br_waiting(BR_BLOCKS, 0) == &bw_source;
    bw_home();
}

static u8 bw_down;                                      /* the joystick was pressed while something waited here */

/* In the home screen's key routine, in place of a call every key makes (the grid's address). Home: what waits is dropped, as
 * the meter module leaves the home screen and comes back when Home is let go. */
__attribute__((used)) static u32 bw_key(u32 event)
{
    if (R32(event + 4) == 1) {
        int waits = br_waiting(BR_BLOCKS, 0) == &bw_source;
        if (R8(event + 1) == 19) bw_down = waits && !br_posted();
        if (R8(event + 1) == 2 && waits) br_drop(BR_BLOCKS, 1);
    }
    return BP_GRID;
}

__attribute__((naked)) void br_wheel_key(void)          /* (r6: the event) */
{
    __asm__("mov r0, r6\n b.w bw_key\n");
}

/* Where the joystick is let go on the home screen, after it was held: in place of `was it turned?`. A press that loads what
 * waits is used up: the firmware does as after a turn, nothing. So is one that began while something waited, if the delay or
 * Goes Back ended the wait before the release. The meter module's own press is none. (The chain's own press is asked for
 * before this.) */
int br_wheel_press(void)
{
    int turned = F(0x2809303cu, int (*)(void))(), down = bw_down;
    bw_down = 0;
    return turned || (!br_posted() && (br_press(&bw_source) || down));
}

/* ---- the title ---- */

/* Pictures: the category's (0x281b899c), a half's or a type's beside it (0x281b89c0), a type's (0x281b89e4). Texts: the
 * category (0x281b8acc), the name (0x281b8afc). All through the firmware's own setters, so its redraw areas stay right. */
#define TITLE_PICTURE F(0x280ccd78u, void (*)(u32))
#define TITLE_HALF_ON F(0x280cce18u, void (*)(int))
#define TITLE_HALF_PLACE F(0x280ccda8u, void (*)(void))
#define TITLE_TYPE_ON F(0x280cce48u, void (*)(int))
#define TITLE_CATEGORY_ON F(0x280cd250u, void (*)(int))
#define TITLE_CATEGORY F(0x280cd274u, void (*)(const char *))
#define TITLE_CATEGORY_COLOUR F(0x280cd290u, void (*)(u32))
#define TITLE_NAME F(0x280cd30cu, void (*)(const char *))
#define TITLE_NAME_COLOUR F(0x280cd328u, void (*)(u32))
#define TITLE_PLACE F(0x280cd34cu, void (*)(void))      /* the name after the category, or after the half's picture */
#define TITLE_PLACE_HALF F(0x280cd398u, void (*)(void))
#define CATEGORY_NAME F(0x281478c8u, int (*)(u32, char *, u32))
#define CATEGORY_INFO F(0x280f827cu, int (*)(u32, void *))      /* [7] its colour, [9] its picture */
#define INPUT_NAMES 0x28082e00u                         /* 0x40 bytes each */
#define OUTPUT_NAMES 0x28083240u
#define INPUT_PICTURES 0x28083580u                      /* words */
#define OUTPUT_PICTURES 0x28082dccu
#define PICTURE_NONE 0x1deu
#define PICTURE_FAVORITE 0x1a4u

static u32 bw_dimmed(u32 colour)                        /* to 60 %, as a waiting row in the lists */
{
    u32 out = 0;
    for (u32 at = 0; at < 24; at += 8) out |= ((colour >> at & 0xffu) * 3u / 5u) << at;
    return out;
}

static const char *bw_split_name(u32 type)
{
    return type == 0x101 ? "Y" : type == 0x100 ? "A/B" : type == 0x102 ? "Crossover" : "Dynamic";
}

#define TITLE_ROW_STATE 0x28030000u                     /* the title row's (title_row.py, every build): whose title it is */
#define TITLE_ROW_WAITS 4u                              /* a NAM model that waits */
#define TITLE_ROW_PEDAL 2u
#define TITLE_ROW_INPUT 8u                              /* an input or an output that waits, its number in bits 8..12: */
#define TITLE_ROW_OUTPUT 16u                            /* Focus View's picture is its (focus_emmc.s fe_io) */
#define TITLE_ICON R32(0x281b899cu)                     /* the title's picture widget: its picture's id */

static int bw_nam_pedal(const u8 *id) { return (id[0] | id[1] << 8) == 768; }

static void bw_title_model(const struct bw_thing *t, char *text, u32 room)
{
    char category[0x14];
    u32 info[11], half = t->half & 1u, cat = t->desc.half[0].cat;
    u32 loaded = br_model_loaded(BP_SELECTED(0), half);
    int halves = t->desc.dual && loaded != BR_NONE && !((loaded ^ bw_item(t)) & 0xffff00u);
    bw_zero(category, sizeof category);
    bw_zero(info, sizeof info);
    CATEGORY_INFO(cat, info);
    CATEGORY_NAME(cat, category, 0x11);
    if (t->kind == BW_FAVORITE) BW_FAV_NAME(BP_STORE(), t->n, text, room - 1);
    else br_model_name(bw_item(t), text, room);
    int nam = br_is_nam(t->desc.models + 4 * half);
    TITLE_PICTURE(t->kind == BW_FAVORITE ? PICTURE_FAVORITE : info[9]);
    if (nam && t->kind == BW_MODEL)                     /* the title row draws the icon in NAM's colour, or the Pedal's */
        *(volatile u32 *)TITLE_ROW_STATE = (TITLE_ICON & 0xffffu) << 16 | TITLE_ROW_WAITS |
                                           (bw_nam_pedal(t->desc.models + 4 * half) ? TITLE_ROW_PEDAL : 0);
    TITLE_CATEGORY(category);
    TITLE_CATEGORY_COLOUR(bw_dimmed(nam ? BR_NAM_COLOUR : info[7]));
    TITLE_CATEGORY_ON(1);
    if (halves) TITLE_HALF_PLACE();                     /* the same dual block: which half it is still holds */
    else TITLE_HALF_ON(0);
    TITLE_TYPE_ON(0);
}

static void bw_title(const struct bw_thing *t)
{
    char text[0x40];
    const char *name = text;
    *(volatile u32 *)TITLE_ROW_STATE = 0;               /* ours is no NAM block's title: no capture's picture */
    bw_zero(text, sizeof text);
    if (t->kind == BW_MODEL || t->kind == BW_FAVORITE) bw_title_model(t, text, sizeof text);
    else if (t->kind == BW_NONE) {
        name = "None";
        TITLE_PICTURE(PICTURE_NONE);
        TITLE_CATEGORY_ON(0);
        TITLE_HALF_ON(0);
        TITLE_TYPE_ON(0);
    } else if (t->kind == BW_SPLIT) name = bw_split_name(t->n);
    else {
        int in = t->kind == BW_INPUT;
        name = (const char *)((in ? INPUT_NAMES : OUTPUT_NAMES) + 0x40u * t->n);
        TITLE_PICTURE(R32((in ? INPUT_PICTURES : OUTPUT_PICTURES) + 4u * t->n));
        *(volatile u32 *)TITLE_ROW_STATE = (TITLE_ICON & 0xffffu) << 16 | t->n << 8 | (in ? TITLE_ROW_INPUT : TITLE_ROW_OUTPUT);
    }
    TITLE_NAME(name);
    TITLE_PLACE();
    TITLE_PLACE_HALF();
    TITLE_NAME_COLOUR(FADED_TEXT);
}

BP_REST(bw_title_rest, "push.w {r4-r11, lr}", "0x280abe30")

/* in place of the routine that puts a block's title in the panel's texts, whoever calls it. While nothing waits here the
 * firmware's routine runs alone, with the stack, the arguments and the way back as they came: it is on the deepest path of the
 * task that takes the core's notices. */
__attribute__((naked)) void br_wheel_title(void)
{
    __asm__("ldr.w ip, 2f\n ldrb.w ip, [ip]\n cmp.w ip, #0\n beq 1f\n b.w bw_title_waits\n1: b.w bw_title_rest\n"
            " .p2align 2\n2: .word br_marks + 6\n");
}
_Static_assert(__builtin_offsetof(struct br_marks, wheel_faded) == 6, "br_wheel_title reads wheel_faded");

__attribute__((used)) static int bw_title_waits(u32 desc, u32 info)
{
    int result = ((int (*)(u32, u32))bw_title_rest)(desc, info);
    if (br_marks.wheel_faded && br_waiting(BR_BLOCKS, 0) == &bw_source && bw_shown()) bw_title(&bw_at);
    return result;
}
