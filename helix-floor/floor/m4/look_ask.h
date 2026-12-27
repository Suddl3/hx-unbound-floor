/* look_ask.h - the first-time question, a part of look_boot.c: which screens, Default or Look A?
 *
 * A box over the paths of the plain home screen. Knob 1 pressed is Default, knob 6 Look A (their releases answer, as with
 * the stock's own questions); both are held back from the stock while the box is on the screen, and nothing else is.
 * On any other screen (the tuner, the Menu, Focus View, the Action menu, the tempo's knobs) the box is away and no key is
 * held; it comes back with the plain home screen. Only an answer, or the setting changed by hand or by an editor, ends it.
 *
 * The box is drawn by the home view's paint (its pointer in the view's node), after the stock's: what it covers is kept
 * aside and put back before the stock paints again, so the stock always paints on its own pixels. Both frames have the
 * box, as the firmware copies a finished frame to the other one.
 *
 * The keys: the event post's first instruction loads its target from the free word ASK_PAD in place of the word behind
 * it, which stays what it was: the metronome puts its own target there and takes it back while the question is up. */
#define ASK_X 84                        /* even: the rows are copied by words */
#define ASK_Y 66
#define ASK_W 632
#define ASK_H 206                       /* above the knob panel (row 300), below the title (row 53) */
#define ASK_POLL 50000                  /* us */
#define KNOB_1 12
#define KNOB_6 17
#define PATHS_PAINT 0x2808a061u         /* (1, 0): the view painted again, by the render task */
#define REPAINT() ((void (*)(u32, u32))PATHS_PAINT)(1, 0)
#define SET_GLOBAL ((int (*)(u32, u32, void *, u32))0x28150915u)
#define GLOBALS ((u32 (*)(void))0x28125f99u)
#define ROW 800

_Static_assert(ASK_W * ASK_H * 2 <= ASK_KEEP_SIZE, "what the box covers");
_Static_assert(ASK_PAD - POST_LITERAL < 4096, "the load's reach");

#define C555(r, g, b) ((u16)(((r) >> 3) << 10 | ((g) >> 3) << 5 | (b) >> 3))
#define PAPER C555(18, 20, 28)
#define CARD C555(44, 48, 62)
#define EDGE C555(178, 116, 226)
#define INK C555(236, 238, 242)
#define SOFT C555(172, 178, 192)
#define KEY_INK C555(240, 201, 74)

volatile u32 lb_drawn __attribute__((section(".data"), used)) = 0;      /* the frames hold the box, ASK_KEEP what is under it */
volatile u32 lb_up __attribute__((section(".data"), used)) = 0;         /* it is on the screen, also while it is painted again */
static volatile u32 ask_answer __attribute__((section(".data"))) = 0;   /* the key that answered */
static volatile u32 ask_over __attribute__((section(".data"))) = 0;     /* the box goes, for good */
static volatile u32 ask_held __attribute__((section(".data"))) = 0;     /* keys whose press was held back, by code */
static volatile u32 ask_tail __attribute__((section(".data"))) = 0;     /* released: their last event may follow */

static int home(void) { return R32(HOME_VIEW) == 1 && (R32(SCREEN0) & 1); }

/* the home screen with nothing else on it, as after the start */
static int plain(void)
{
    return home() && !R8(STATE60) && R8(LAYER) == 1 && !R8(DM_CFG + 2) && !R8(SURE);
}

/* ---- the box ---- */

struct glyph { u8 adv, w, top, rows; u32 at; };
struct atlas { u16 h, pad; struct glyph g[95]; };
struct font { u32 magic, size; signed char digit[8]; u8 centre[8]; u32 at[9]; };        /* look_header.py */
#define BIG 0
#define SMALL 1                         /* the two sizes with every letter */

static void fill(u16 *fb, int x, int y, int w, int h, u16 c)      /* x and w even */
{
    for (int j = y; j < y + h; j++) {
        volatile u32 *row = (volatile u32 *)(fb + j * ROW + x);
        for (int i = 0; i < w / 2; i++)
            row[i] = c * 0x10001u;
    }
}

static u16 blend(u16 b, u16 c, int v)
{
    int out = 0;
    for (int sh = 10; sh >= 0; sh -= 5) {
        int bg = b >> sh & 31, fg = c >> sh & 31;
        out |= (bg + ((fg - bg) * v + (fg >= bg ? 7 : -7)) / 15) << sh;
    }
    return (u16)out;
}

/* s centred on column cx, its capitals on row cy */
static void text(u16 *fb, int size, int cx, int cy, const char *s, u16 c)
{
    const struct font *f = (const struct font *)FONT_VA;
    const struct atlas *a = (const struct atlas *)(FONT_VA + f->at[size]);
    int x = 0;
    for (const char *p = s; *p; p++)
        x += a->g[*p - 32].adv;
    x = cx - x / 2;
    for (; *s; s++) {
        const struct glyph *g = &a->g[*s - 32];
        const u32 *bits = (const u32 *)(FONT_VA + g->at);
        for (int j = 0; j < g->rows; j++, bits += (g->w + 7) / 8) {
            u16 *row = fb + (cy - f->centre[size] + g->top + j) * ROW + x;
            for (int i = 0; i < g->w; i++) {
                int v = (int)(bits[i >> 3] >> 4 * (i & 7) & 15);
                if (v)
                    row[i] = blend(row[i], c, v);
            }
        }
        x += g->adv;
    }
}

static void choice(u16 *fb, int x, const char *name, const char *what, const char *key)
{
    int w = 296, y = ASK_Y + 50;
    fill(fb, x, y, w, 116, CARD);
    text(fb, BIG, x + w / 2, y + 25, name, INK);
    text(fb, SMALL, x + w / 2, y + 60, what, SOFT);
    text(fb, SMALL, x + w / 2, y + 92, key, KEY_INK);
}

static void box(u16 *fb)
{
    fill(fb, ASK_X, ASK_Y, ASK_W, 2, EDGE);
    fill(fb, ASK_X, ASK_Y + ASK_H - 2, ASK_W, 2, EDGE);
    fill(fb, ASK_X, ASK_Y + 2, 2, ASK_H - 4, EDGE);
    fill(fb, ASK_X + ASK_W - 2, ASK_Y + 2, 2, ASK_H - 4, EDGE);
    fill(fb, ASK_X + 2, ASK_Y + 2, ASK_W - 4, ASK_H - 4, PAPER);
    text(fb, BIG, ROW / 2, ASK_Y + 23, "Choose your screens", INK);
    choice(fb, ASK_X + 14, "Default", "The original Helix screens", "Press knob 1");
    choice(fb, ASK_X + ASK_W - 14 - 296, "Look A", "The new screens", "Press knob 6");
    text(fb, SMALL, ROW / 2, ASK_Y + 186, "You can change this later: Global Settings > Unbound > Interface", SOFT);
}

/* the box is in this frame: another view, which painted over it, has none of its edge */
static int boxed(const u16 *fb)
{
    for (int i = 0; i < ASK_W; i += 79)
        if (fb[ASK_Y * ROW + ASK_X + i] != EDGE || fb[(ASK_Y + ASK_H - 1) * ROW + ASK_X + i] != EDGE)
            return 0;
    return 1;
}

_Static_assert(ASK_W % 8 == 0, "four words at a time");

/* the box's place in the frame and ASK_KEEP change contents: 1.5 instructions a word */
__attribute__((naked, noinline)) static void swap(u16 *place, u32 keep)
{
    __asm__("push {r4, r5, r6, r7, r8, r9, r10, lr}\n movs r2, #" STR(ASK_H) "\n"
            " 1: movs r3, #" STR(ASK_W) " / 8\n"
            " 2: ldmia r0, {r4, r5, r6, r7}\n ldmia r1, {r8, r9, r10, r12}\n stmia r0!, {r8, r9, r10, r12}\n"
            " stmia r1!, {r4, r5, r6, r7}\n subs r3, #1\n bne 2b\n"
            " add.w r0, r0, #(" STR(ROW) " - " STR(ASK_W) ") * 2\n subs r2, #1\n bne 1b\n"
            " pop {r4, r5, r6, r7, r8, r9, r10, pc}\n");
}

/* in the place of the home view's paint (the render task). The box is drawn when it comes up; while it stays, the
 * stock's paint gets its own pixels for the moment and the box as it was goes back over them */
__attribute__((used)) static void ask_paint(u32 frame, u32 view)
{
    u16 *fb = (u16 *)frame, *place = fb + ASK_Y * ROW + ASK_X;
    int kept = lb_drawn && boxed(fb);
    if (kept)
        swap(place, ASK_KEEP);
    ((void (*)(u32, u32))HOME_PAINT)(frame, view);
    int stays = !ask_over && plain();
    if (stays) {
        swap(place, ASK_KEEP);
        if (!kept)
            box(fb);
    }
    lb_drawn = lb_up = (u32)stays;
}

/* ---- the keys ---- */

/* an event on its way to the stock (any task): 1 if it is the question's. It only notes: the boot task does the work */
__attribute__((used)) static int ask_key(const u8 *event)
{
    u32 code = event[1], bit = 1u << (code & 31), value = *(const u32 *)(event + 4);
    if (event[0] != 1 || (code != KNOB_1 && code != KNOB_6))
        return 0;
    if (value == 1) {
        ask_tail &= ~bit;
        ask_held &= ~bit;
        if (!lb_up || !plain() || ask_answer || ask_over)
            return 0;
        ask_held |= bit;
        return 1;
    }
    if (value != 2)                     /* a release before the hold, a hold */
        return ((ask_held | ask_tail) & bit) != 0;
    if (!(ask_held & bit))
        return 0;                       /* pressed before the question: the stock's */
    ask_held &= ~bit;
    ask_tail |= bit;
    if (lb_up && plain() && !ask_answer)
        ask_answer = code;
    return 1;
}

__attribute__((naked, used)) static void ask_post(void)
{
    __asm__("push {r0, r1, r2, r3, r4, lr}\n bl ask_key\n cmp r0, #0\n pop.w {r0, r1, r2, r3, r4, lr}\n"
            " it ne\n bxne lr\n ldr.w r12, 1f\n ldr.w pc, [r12]\n .p2align 2\n 1: .word " STR(POST_LITERAL) "\n");
}

/* The boot task's wait, for good. The post's first instruction goes back once no knob is down whose press was held back:
 * its release is held back too, however late and whatever look has started (a release's last event is there at once) */
static void rest(void)
{
    static u32 quiet __attribute__((section(".data"))) = 0;
    quiet = ask_held ? 0 : quiet + 1;
    if (quiet == 2 && R32(POST_LITERAL - 4) == LDR_PC_PAD) {
        patch1(POST_LITERAL - 4, LDR_PC);
        patch1(ASK_PAD, 0);
    }
    DELAY(100000);
}

/* ---- the answer ---- */

/* a pack word's bits `clear` made `set`, in one write through the stock's setter, as a knob does it (metro_core.c's save):
 * written to the card with the other settings, some seconds later, and the screens that show it are told. Another task may
 * write the word at the same time: read back, and again. No write when they are so already */
static void store(u32 id, u32 clear, u32 set)
{
    for (int n = 0; n < 4; n++) {
        u32 w = R32(LOOK_WORD + 0x28 * (id - LOOK_ID));
        if (w >> PACK_LSB != PACK)
            w = PACK << PACK_LSB;
        else if ((w & clear) == set)
            return;
        u32 q[2] = { 2, (w & ~clear) | set };
        SET_GLOBAL(GLOBALS(), id, q, 1);
    }
}

/* the look chosen, and `more` of its word's fields (clear, set) */
static void choose(u32 field, u32 more, u32 more_set)
{
    store(LOOK_ID, ASKED | LOOK_MASK << LOOK_LSB | more, ASKED | field << LOOK_LSB | more_set);
}

/* the answer: the look, and what is on and off with it (ANSWER_SET: a row a setting, {its word, its bits there, them at
 * off, them at on}; look_boot.py answer_set). Default: every one off. Look A: those that are off go on, any other value
 * stays. A word is written once, the look's, which says that there was an answer, last: without power in between, the
 * question comes again */
static void answered(int look_a)
{
    for (u32 k = 0; k < sizeof ANSWER_WORDS / 4; k++) {
        u32 id = ANSWER_WORDS[k], w = R32(LOOK_WORD + 0x28 * (id - LOOK_ID)), bits = 0, set = 0;
        if (w >> PACK_LSB != PACK)
            w = 0;                      /* (every field at its default) */
        for (u32 n = 0; n < sizeof ANSWER_SET / sizeof ANSWER_SET[0]; n++) {
            const u32 *row = ANSWER_SET[n];
            if (row[0] == id && (!look_a || (w & row[1]) == row[2])) {
                bits |= row[1];
                set |= row[look_a ? 3 : 2];
            }
        }
        if (id == LOOK_ID)
            choose(look_a ? 0 : LOOK_DEFAULT, bits, set);
        else
            store(id, bits, set);
    }
}

/* -> 1: Default. Asks until there is an answer; without what it needs there is no question and the look is Look A */
static int ask(void)
{
    if (default_look()) {               /* set by hand before it could be asked */
        choose(LOOK_DEFAULT, 0, 0);
        return 1;
    }
    if (check() || R32(ASK_PAD))
        return 0;
    u32 paint = R32(NODE_PTR) + 4;
    patch1(paint, (u32)ask_paint | 1);
    patch1(ASK_PAD, (u32)ask_post | 1);
    patch1(POST_LITERAL - 4, LDR_PC_PAD);
    while (!ask_answer && !asked() && !default_look()) {
        int now = plain();
        if (!now)
            lb_up = 0;                  /* (another view paints over the box itself, and gets no request) */
        if (now ? !lb_up : lb_drawn && home())
            REPAINT();
        DELAY(ASK_POLL);
    }
    if (ask_answer)
        answered(ask_answer == KNOB_6);
    else if (!asked())
        choose(LOOK_DEFAULT, 0, 0);     /* (set by hand meanwhile) */
    ask_over = 1;
    while (lb_drawn && home()) {        /* (another view has painted over the box) */
        REPAINT();
        DELAY(ASK_POLL);
    }
    patch1(paint, HOME_PAINT);
    lb_drawn = lb_up = 0;
    if (default_look())
        return 1;
    while (!plain())                    /* Look A starts on the home screen */
        DELAY(ASK_POLL);
    return 0;
}
