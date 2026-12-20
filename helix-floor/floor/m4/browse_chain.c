/* Browsing settings: the signal chain on the home screen (browse.h). The joystick, and its wheel where Joystick Encoder
 * makes it the cursor, move a highlight; the selected block follows after the delay or on a press.
 *
 * The firmware works out every move itself, in its two cursor routines (0x280d285c left / right, 0x280d2c80 up / down):
 * they start from the selection and end in a select call (0x281043ec). While Chain isn't Default they start from the
 * highlight (br_chain_at; likewise the path their two callers work out first) and their select call moves the highlight
 * (br_chain_to), so it takes the same stops, wraps and skips. Only those routines' own calls are taken: the one that leaves
 * a stop that is gone (0x280d1e7c) and everybody else's select at once. What the knobs, BYPASS and a press act on is read
 * as before: the selected block.
 *
 * In Focus View, where the chain and so the highlight can't be seen, and in move mode everything is as now.
 *
 * The item is the stop as the select call takes it: position | half << 8. The half counts only at a path's second input
 * and output (position 10 and 19 of its 20): with an input of its own, 1 is that input and 0 the split, and likewise the
 * output and the merge. In a block it is which cab of a dual one is selected, and no stop of its own. */

#define CHAIN_SELECT F(0x281043ecu, int (*)(u32, u32))  /* (position, half): the engine lock may refuse path 2 */
#define CHAIN_SELECTED F(0x281043e8u, u32 (*)(u8 *))    /* (out half or 0) -> position */
#define CHAIN_POSITION R32(0x281f2030u)                 /* the selection, as that gives it without its lock: read on every */
#define CHAIN_HALF R8(0x281f2034u)                      /* tick while something waits */
#define CHAIN_GRID 0x2818c104u                          /* the grid model */
#define CHAIN_REFRESH R8(CHAIN_GRID + 0x20u)            /* ticks until the model list is read for the new selection */
#define CHAIN_MODE R8(0x28185254u + 0x60u)              /* the block inspector's: 1, 2 move mode, 3 assign */
#define CHAIN_HELD R8(0x28188dacu)                      /* the joystick is held, and was turned while it was */
#define CHAIN_TURNED R8(0x28188dadu)
#define CHAIN_INPUT F(0x28139ac0u, int (*)(u32, u32, u32))      /* (core, position, source): sets a path's input */

void br_chain_redraw(void);                             /* browse_draw_chain.c */
void br_chain_colour(u32 item);
int br_chain_focus(void);                               /* Focus View is on */

static int br_chain_lifted(void) { return CHAIN_MODE - 1u < 2u; }

static int br_chain_off(void) { return br_chain_lifted() || br_chain_focus(); }

static u32 br_chain_loaded(void) { return CHAIN_POSITION | (u32)CHAIN_HALF << 8; }

static u32 br_chain_stop(u32 item)                      /* the same value for the same stop */
{
    u32 n = (item & 0xffu) % 20u;
    return n == 10 || n == 19 ? item : item & 0xffu;
}

/* ---- the layout, as the last look at it found it ----
 * A change drops the wait, but for another model in one block. The grid is rebuilt in place by another task (after a
 * snapshot or a bypass too, with nothing changed), so a difference counts only once it has stood for some ticks. */
static struct {
    u32 blocks[32];                                     /* model ids; ~0: an empty slot */
    u8 ends[10];                                        /* split, merge, row B in use, its own input, its own output */
    u8 odd;                                             /* looks in a row that found a difference */
    u32 changes;
} br_layout;

static u32 br_chain_block(u32 k)                        /* k: path << 4 | column (8.. row B) */
{
    u32 position = 20u * (k >> 4) + (k & 15u) + ((k & 8u) ? 3 : 1);
    return R8(CHAIN_GRID + 0x4du + k) ? R32(CHAIN_GRID + 0x70u + 4u * position) : ~0u;
}

static void br_chain_look(void)
{
    for (u32 k = 0; k < 32; k++) br_layout.blocks[k] = br_chain_block(k);
    for (u32 k = 0; k < 10; k++) br_layout.ends[k] = R8(CHAIN_GRID + 0x21u + k);
    br_layout.odd = 0;
}

static u32 br_chain_context(void)
{
    u32 other = 0;                                      /* 1: another model in one block; more: another layout */
    for (u32 k = 0; k < 32; k++) {
        u32 now = br_chain_block(k), was = br_layout.blocks[k];
        if (now != was) other += now == ~0u || was == ~0u ? 2 : 1;
    }
    for (u32 k = 0; k < 10; k++)
        if (R8(CHAIN_GRID + 0x21u + k) != br_layout.ends[k]) other += 2;
    if (!other) br_layout.odd = 0;
    else if (++br_layout.odd > 5) {
        if (other > 1) br_layout.changes++;
        br_chain_look();
    }
    return br_layout.changes << 1 | (u32)br_chain_lifted();
}

/* ---- the source ---- */

static int br_chain_shown(void) { return VIEW == 0 && R8(HOME) && !br_chain_focus(); }

/* the marks as things stand now; was: the stop highlighted before, ~0: none */
static void br_chain_show(u32 was)
{
    u32 item;
    if (br_waiting(BR_CHAIN, &item)) {
        item = br_chain_stop(item);
        br_marks.chain_item = item;
        br_chain_colour(item);
        br_marks.chain_on = 1;
    }
    br_marks.chain_was = was;
    br_chain_redraw();
}

/* (in Focus View too: there the chain is drawn while the selected block is empty) */
static void br_chain_home(void) { if (VIEW == 0 && R8(HOME)) br_chain_show(br_marks.chain_item); }

static int br_chain_load(u32 item)
{
    if (br_layout.odd) return 0;                        /* the layout is changing */
    CHAIN_SELECT(item & 0xffu, item >> 8);
    CHAIN_REFRESH = 15;                                 /* as after every move of the cursor */
    if (br_chain_stop(br_chain_loaded()) != br_chain_stop(item)) return 0;
    br_chain_show(br_marks.chain_item);
    return 1;
}

static const struct br_source br_chain_source = { BR_CHAIN, 1, br_chain_loaded, br_chain_context, br_chain_shown, 0,
                                                  br_chain_load, br_chain_home };

/* The NAM engine on path 2 is locked: the select call takes no stop there, so the highlight takes none. The lock also
 * keeps path 2's input from getting a source, before anything else is looked at: that answer is asked for, with a core
 * that isn't one, which the firmware turns away (-0x2c) without touching anything. */
static int br_chain_locked(void) { return CHAIN_INPUT(1, 20, 0x40) == -0x12d; }

/* ---- the hooks ---- */

/* in place of the selection's read where a move starts */
u32 br_chain_at(u8 *half)
{
    u32 item;
    if (br_chain_off() || !br_waiting(BR_CHAIN, &item)) return CHAIN_SELECTED(half);
    if (half) *half = (u8)(item >> 8);
    return item & 0xffu;
}

static u8 br_chain_down;                                /* the joystick was pressed while a stop waited */

/* The key listener's read: the highlight for the four directions, the selection for every other key. */
__attribute__((used)) static u32 br_chain_from(u8 *half, u32 event)
{
    if (R32(event + 4) == 1) {
        if (R8(event + 1) == 19) br_chain_down = !br_chain_off() && !br_posted() && br_waiting(BR_CHAIN, 0);
        if (R8(event + 1) - 8u < 4u) return br_chain_at(half);
    }
    return CHAIN_SELECTED(half);
}

__attribute__((naked)) void br_chain_key(void)          /* (r6: the event) */
{
    __asm__("mov r1, r6\n b.w br_chain_from\n");
}

/* in place of the cursor routines' select calls */
int br_chain_to(u32 position, u32 half)
{
    u32 selected = br_chain_loaded(), item = position | (half == 1) << 8;
    u32 was = br_marks.chain_on ? br_marks.chain_item : ~0u;
    int off = br_chain_off(), locked = !off && position - 20u < 20u && br_mode(BR_CHAIN) != BR_AS_NOW && br_chain_locked();
    if (locked && (selected & 0xffu) < 20) return 0;    /* the lock refuses it: the highlight stays */
    if (locked || off) br_drop(BR_CHAIN, 1);              /* (it brings a selection left on path 2 to path 1) */
    else {
        if (br_chain_stop(item) == br_chain_stop(selected)) item = selected;
        if (!br_waiting(BR_CHAIN, 0)) br_chain_look();
        if (br_move(&br_chain_source, item)) {
            br_chain_show(was);
            return 0;
        }
        if (was != ~0u) br_chain_show(was);
    }
    return CHAIN_SELECT(position, half);
}

/* The press counts as the joystick is let go. If the wait ended while it was held (the delay, Goes Back), it was still a
 * press on what waited, and does nothing else. */
__attribute__((used)) static int br_chain_pressed(void)
{
    int down = br_chain_down;
    br_chain_down = 0;
    if (!CHAIN_HELD || CHAIN_TURNED || br_chain_lifted() || br_posted()) return 0;
    return br_press(&br_chain_source) || down;
}

/* in place of the joystick's release's first call (the block inspector, for its mode) */
__attribute__((naked)) void br_chain_press(void)
{
    __asm__("push {r3, lr}\n bl br_chain_pressed\n pop.w {r3, lr}\n cbnz r0, 1f\n ldr.w pc, 2f\n"
            "1: ldr.w pc, 3f\n .p2align 2\n2: .word 0x28092875\n3: .word 0x280d527b\n");     /* 3: the listener's end */
}
