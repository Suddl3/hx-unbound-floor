/* Browsing settings (browse.py, BROWSE=1): the shared core's interface. m4/browse.c includes every part into one module.
 *
 * Words: "loaded" is what is in use (the loaded preset, the block's model, the selected block); the "highlight" is where the
 * player is looking; "waiting" means the highlight is on something else. A place is one of the three settings (presets,
 * blocks, chain); a source is one screen's way into it. A source holds back the firmware's own load, tells the core where
 * the highlight is, and the core says when to load (a press, or the delay) or to go back.
 *
 * Tasks: keys and knobs run on the panel task, the 10 ms tick on the scan task. The event post's lock lets only one
 * listener run at a time, and the core relies on it: br_move, br_arrive, br_press and br_drop are for code that runs in a
 * key, knob or tick listener, or that has taken that lock first (a picker's column opened by the navigation). br_mode, br_waiting and br_loading only read, and br_count_preset_load only counts: those may
 * be called on any task (the drawing and the navigation do). */
#ifndef BROWSE_H
#define BROWSE_H
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;
#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define F(a, t) ((t)((a) | 1u))

enum { BR_PRESETS, BR_BLOCKS, BR_CHAIN, BR_PLACES };
enum { BR_AS_NOW, BR_CLICK, BR_DELAY };     /* br_mode; BR_DELAY: any of the times */

/* One screen's way into a place. `item` is the source's own name for what is highlighted (any u32; equal means the same
 * thing); loaded() gives the loaded thing in the same terms. */
struct br_source {
    u8 place;
    u8 back;                                /* 1: Goes Back works here */
    u32 (*loaded)(void);                    /* what is loaded now */
    u32 (*context)(void);                   /* everything whose change from elsewhere must drop the wait (the block, its
                                             * model, the chain's layout ...), as one value; compared on every tick */
    int (*shown)(void);                     /* the screen and the column are still up; 0: the wait is dropped */
    int (*pause_ok)(u32 item);              /* 0: a pause never loads this item (None), only a press; NULL: always 1 */
    int (*load)(u32 item);                  /* load it through the firmware's own entry point; 0: not possible, dropped */
    void (*home)(void);                     /* every drop: put the highlight back on the loaded thing and ask for a frame. The
                                             * screen may be gone or on another column: it does that for what is up now, and
                                             * nothing if the screen is gone (it starts on the loaded thing again) */
    u8 preset;                              /* 1: the item is a preset (setlist << 8 | preset) and the core loads it, from
                                             * its tick only, as the last thing the tick does: nothing of ours is on the
                                             * stack then, which the firmware's preset load nearly fills. A press waits
                                             * for the next tick. load() is called after it, at the next tick or the next
                                             * call for this place: was the item loaded? (and what is to be redrawn) */
};

u32 br_mode(int place);                     /* the setting now: BR_AS_NOW, BR_CLICK or BR_DELAY */
/* The highlight moved to `item` by the player. 0: Default, the caller lets the firmware do what it does. 1: held: the core
 * has the item (or, on the loaded thing, nothing waits any more) and the caller must not load. */
int br_move(const struct br_source *s, u32 item);
/* A column opened with the highlight on `item`: waiting for a press, without a clock. The same answers as br_move. */
int br_arrive(const struct br_source *s, u32 item);
/* A press on this source: 1: something waited and was loaded (or could not be and was dropped; a preset: is loaded by the
 * next tick, unless the highlight moves before it): the press is used up.
 * 0: nothing waits: the press does what it does in the firmware. */
int br_press(const struct br_source *s);
/* Forget what waits in this place; put_back: also call the source's home(). Nothing waiting: nothing happens. */
void br_drop(int place, int put_back);
/* The source whose item waits in this place (and the item), or 0. */
const struct br_source *br_waiting(int place, u32 *item);
/* Hook on every preset load (any task): counts it. The core drops all three places' waits when the count moved, unless the
 * load is its own. */
void br_count_preset_load(void);
/* Set while the core itself loads (a source's load(), or a preset up to the call after it): hooks on shared stock
 * functions let that call through. */
int br_loading(void);

/* The dashes round what is highlighted but not loaded: this much of the full colour, in percent, over what is under them.
 * Look A's cards and strips and the chain share it. */
#define BR_STRENGTH 60
static inline u16 br_faint(u16 under, u16 over)
{
    u32 out = 0;
    for (int sh = 0; sh <= 10; sh += 5)
        out |= ((under >> sh & 31) * (100 - BR_STRENGTH) + (over >> sh & 31) * BR_STRENGTH + 50) / 100 << sh;
    return (u16)out;
}

#define BR_NAM_COLOUR 0x7b63ffu             /* NAM's, as in its titles (title_row.py NAM_COLOUR), in place of its category's */

static inline int br_is_nam(const u8 *id)   /* a preset id, unaligned: one of the NAM blocks' */
{
    u32 pid = id[0] | (u32)id[1] << 8;
    return !id[2] && !id[3] && (pid == 380 || pid == 383 || pid == 516 || pid == 517 || pid == 572 || pid == 768);
}

/* What the drawing code (Look A's panel module too, at BR_MARKS) reads. A list row that is highlighted but not loaded is
 * drawn faded (Look A: a plain card, its border in dashes); the loaded one's row is drawn as the chosen one. The marks show
 * at the next paint: after changing them without a stock redraw, ask for one (0x2808a060(1, 0)). */
struct br_marks {
    u32 magic;                              /* BR_MAGIC */
    u8 preset_faded;                        /* the preset column's highlighted row is not the loaded preset */
    u8 model_faded;                         /* the picker's highlighted row (its active column) is not the loaded model */
    u8 wheel_faded;                         /* the home knob panel's title shows a waiting model */
    u8 chain_on;                            /* the chain's dashed highlight is shown, at chain_item */
    s16 preset_row;                         /* the loaded preset's number (0..127) in the shown setlist, -1: not in it */
    s16 model_row;                          /* the loaded model's index in the picker's shown list (the cursor's terms,
                                             * not the screen's row), -1: not in it */
    u32 chain_item;                         /* the highlighted stop: sel_block_id's id | its half << 8 (a path's own
                                             * second input or output shares an id with the split or merge) */
    u32 chain_was;                          /* the stop it was on before, for the redraw; ~0: none */
    u8 chain_rgb[4];                        /* the block's colour (R, G, B); [3] 0: no category colour (white) */
};
#define BR_MAGIC 0x31575242u                /* "BRW1" */
extern struct br_marks br_marks;            /* at BR_MARKS (browse.py: BASE + 0x10) */
#endif
