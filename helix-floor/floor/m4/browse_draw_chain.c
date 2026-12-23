/* Browsing settings: the dashed highlight on the chain (browse.h's marks: chain_on, chain_item, chain_rgb).
 *
 * The render task's two calls round a frame's paint come here. Before any paint the pixels under the last highlight are
 * put back; after every paint (the stock's, the block pictures', Look A's) the highlight is drawn over the frame. So each
 * paint finds the frame as it is without the feature, and nothing has to be marked for redraw: a preset load, a lifted
 * block, another screen leave no trace. The stock copies every finished frame into the next one, so one copy of what is
 * under the highlight serves both. Only pixels that are still the highlight's are put back, and none if most are gone
 * (Focus View blanks both frames from another task).
 *
 * The highlight is an outline in dashes, in the block's colour or, for a stop without a category colour, in white, at
 * browse.h's strength. Between the dashes the frame stays as it is. The outline, by what the stop looks like in this frame:
 *   a block with an outline of its own (the stock's grey one, the block pictures' in its colour): a ring round that, where
 *     the selected block picture has its white one
 *   Look A's tile: the selected block's ring
 *   a block without a colour: as one with an outline; the stock's input or output: a ring round it; Look A's input or
 *     output tile: inside its edge line, which the level meter knows the tile by; a split or merge: its circle; an empty
 *     stop, where nothing else is drawn: the selected one's small box */
#define CH_FRAME_NOW R32(0x28173654)                    /* the frame being drawn, 0 or 1 */
#define CH_FRAME(n) ((volatile u16 *)(0x285a3f50 + 0xbb800 * (n)))
#define CH_WIDE 800
#define CH_HIGH 480
#define CH_GIVE F(0x28156980, u32 (*)(u32))             /* the two calls the hooks take the place of */
#define CH_LCD F(0x281569b0, u32 (*)(void))
#define CH_HOME 0x2818c21cu                             /* the home view: +0 1 while shown */
#define CH_HOME_NODE R32(0x2818dbd8)                    /* its node: bit 0 shown, +4 its paint */
#define CH_GRID 0x2818c104u                             /* per path +0x27 / +0x29: an own second input / output */
#define CH_CATEGORY(path, k) R8(CH_GRID + 0x4d + 16 * (path) + (k))     /* 0: empty; k 0..7 row A, 8..15 row B */
#define CH_SELECTED F(0x281043e8, u32 (*)(u8 *))
#define CH_LIFTED F(0x28093068, u32 (*)(void))          /* move mode: the selected stop is lifted */
#define CH_ONE_PATH F(0x28091eac, u32 (*)(void))        /* one path is shown, and which */
#define CH_PATH F(0x28091e88, u32 (*)(void))
#define CH_REDRAW F(0x2808a060, void (*)(u32, u32))
#define CH_PRESET F(0x28114a1c, u32 (*)(void))
#define CH_DESC F(0x28148ccc, int (*)(u32, u32, void *))   /* a block's model: + 1 its preset id, unaligned; 52 bytes */
#define CH_TILE_EDGE (8 << 10 | 9 << 5 | 11)            /* Look A's input and output tiles */
#define CH_MOST 640                                     /* the most pixels an outline has: 54 x 54, 4 thick, with its gaps */

struct outline {
    short x, y;                                         /* the box's corner */
    u8 w, h, thick, round;                              /* round: the corners' radius in half pixels */
    u16 ink;
};

static struct {
    u32 at;                                             /* the box's corner, in pixels from the frame's */
    int n;                                              /* the pixels the highlight changed; 0: it is not drawn */
    struct { u16 at, under, ours; } px[CH_MOST];        /* at: from the box's corner */
} chain_drawn;

/* How many of pixel (i, j)'s 4 x 4 samples are in a rounded box; (i, j) is in the box's top left quarter. Only a pixel on
 * the corner's edge is sampled: one with its nearest sample outside has none, one with its farthest inside has all. */
static int chain_cover(int i, int j, int round)
{
    if (i < 0 || j < 0)
        return 0;
    if (2 * i >= round || 2 * j >= round)
        return 16;
    int n = 0, r = 4 * round, x = r - 8 * i - 1, y = r - 8 * j - 1;                    /* in eighths of a pixel */
    if (x * x + y * y <= r * r)
        return 16;
    int x3 = x > 6 ? x - 6 : 0, y3 = y > 6 ? y - 6 : 0;
    if (x3 * x3 + y3 * y3 > r * r)
        return 0;
    for (int s = 0; s < 4; s++, y -= 2) {
        int most = r * r - (y > 0 ? y * y : 0);
        for (int k = 0, at = x; k < 4; k++, at -= 2)
            n += (at > 0 ? at * at : 0) <= most;
    }
    return n;
}

/* Is pixel (i, j) of the box's top left quarter drawn? (The other quarters mirror it.) A box has a dash of 8 pixels in the
 * middle of each side, a gap of 6 at both its ends, and its corners whole (the small box 4 and 3). A circle has 12 dashes,
 * every 30 degrees, about as long as they are far apart; the split's small one 4. */
static int chain_dash(const struct outline *o, int i, int j)
{
    int x = o->w - 1 - 2 * i, y = o->h - 1 - 2 * j, small = o->w < 30;
    if (o->round < o->w - 1) {
        int dash = small ? 4 : 8, corner = small ? 10 : 20;                /* x and y: twice the way from the middle */
        if (x >= corner && y >= corner)
            return 1;
        return x < dash || y < dash;
    }
    int far = x > y ? x : y, near = x > y ? y : x;      /* near / far: the tangent of the angle from the nearest side */
    if (small)
        return 11 * near <= 4 * far;
    return 20 * near <= 3 * far || (5 * near >= 2 * far && 5 * near <= 4 * far);
}

/* the new pixel where `ink` of 16 parts are the outline's and `keep` the old one's */
static u16 chain_pixel(const struct outline *o, int keep, int ink, u16 old)
{
    u32 v = 0;
    for (int sh = 0; sh <= 10; sh += 5)
        v |= (u32)(((old >> sh & 31) * keep + (o->ink >> sh & 31) * ink + 8) / 16) << sh;
    return (u16)v;
}

static void chain_put_back(volatile u16 *fb)
{
    int n = chain_drawn.n, all = 0, left = 0;
    chain_drawn.n = 0;
    fb += chain_drawn.at;
    for (int k = 0; k < n; k++)
        if (chain_drawn.px[k].ours) {
            all++;
            left += fb[chain_drawn.px[k].at] == chain_drawn.px[k].ours;
        }
    if (4 * left < all)
        return;
    for (int k = 0; k < n; k++)
        if (fb[chain_drawn.px[k].at] == chain_drawn.px[k].ours)
            fb[chain_drawn.px[k].at] = chain_drawn.px[k].under;
}

static int chain_look_a(void) { return R32(CH_HOME_NODE + 4) != METER_PAINT; }    /* it has put its own paint there */

/* Focus View's picture is where the chain is. (Look A shows the chain all the same while the selected block is empty.) */
static int chain_hidden(void)
{
    u32 cfg = br_meter();
    if (!cfg || R8(cfg + 2) != 1)
        return 0;
    u8 half;
    u32 id = CH_SELECTED(&half), k = id % 20 % 10 - 1;
    return !chain_look_a() || id >= 40 || k > 7 || CH_CATEGORY(id / 20, k + (id % 20 > 10 ? 8 : 0)) != 0;
}

/* Is Focus View switched on? For the input task, which may come in the middle of a paint. If the selected block was empty
 * as it began, Look A has set the switch to off until the paint's end: so off counts only outside a frame, or in one that
 * began with it off, or once Home was pressed in it. */
static volatile u32 chain_focus_began;                  /* from a frame's start to its end, if it was on, with Look A: 1, or 2 if
                                                         * Home was held then; 0 otherwise. Only the render task writes it */

__attribute__((used)) int br_chain_focus(void)
{
    u32 cfg = br_meter();
    if (!cfg)
        return 0;
    return R8(cfg + 2) == 1 || chain_focus_began > (R8(cfg + 3) & 1u);
}

/* the outline for the stop `item`, as it looks in this frame; 0: none */
static int chain_outline(struct outline *o, const volatile u16 *fb, u32 item, const u8 *rgb)
{
    u32 path = (item & 0xff) / 20, k = (item & 0xff) % 20, half = item >> 8, row_b = k >= 10, w;
    if (path > 1 || (CH_ONE_PATH() && CH_PATH() != path))
        return 0;
    int end = k % 10 == 0 || k % 10 == 9, out = k % 10 == 9;
    int joint = end && row_b && !(half && R8(CH_GRID + (out ? 0x29 : 0x27) + path));   /* a split or a merge */
    if (joint)
        w = (out ? 0xcdc : 0xc44) + 0x4c * path;
    else if (end)
        w = (out ? 0xb14 : 0x9e4) + 0x98 * path + 0x4c * row_b;
    else
        w = 0x64 + 0x4c0 * path + 0x4c * (k - 1 - 2 * row_b);
    int x = (int)R32(CH_HOME + w + 0xc), y = (int)R32(CH_HOME + w + 0x10);             /* the picture's centre */
    if (x < 0 || x >= CH_WIDE || y < 30 || y >= CH_HIGH - 30)
        return 0;
    o->ink = br_faint(0, 31 << 10 | 31 << 5 | 31);
    if (joint) {
        o->w = 23, o->h = 24, o->thick = 2, o->round = 23;
    } else if (end && fb[(y - 24) * CH_WIDE + (out ? 772 : 28)] == CH_TILE_EDGE) {
        x = out ? 772 : 28;
        o->w = o->h = 46, o->thick = 3, o->round = 16;
    } else if (end) {
        o->w = 44, o->h = 46, o->thick = 2, o->round = 44;
    } else if (!CH_CATEGORY(path, k - 1 - 2 * row_b)) {
        o->w = o->h = 24, o->thick = 2, o->round = 10;
    } else {
        int thin = !rgb[3] || fb[(y - 23) * CH_WIDE + x];       /* in the 48 x 48 picture's outline; under a tile's edge line */
        o->w = o->h = 54, o->thick = thin ? 2 : 4, o->round = thin ? 18 : 22;
        if (rgb[3])
            o->ink = br_faint(0, (u16)((rgb[0] >> 3) << 10 | (rgb[1] >> 3) << 5 | rgb[2] >> 3));
    }
    o->x = (short)(x - o->w / 2);
    o->y = (short)(y - o->h / 2);
    return o->x >= 0 && o->x + o->w <= CH_WIDE;
}

/* draw one pixel and note it, if that changes it */
static void chain_ink(const struct outline *o, volatile u16 *fb, int i, int j, int keep, int ink)
{
    u32 at = (u32)(j * CH_WIDE + i);
    int n = chain_drawn.n;
    u16 old = fb[at], v = chain_pixel(o, keep, ink, old);
    if (v == old || n >= CH_MOST)
        return;
    chain_drawn.px[n].at = (u16)at;
    chain_drawn.px[n].under = old;
    chain_drawn.px[n].ours = v;
    chain_drawn.n = n + 1;
    fb[at] = v;
}

static void chain_draw(volatile u16 *fb)
{
    struct outline o;
    volatile struct br_marks *m = &br_marks;            /* the input task's: read once a frame */
    if (!m->chain_on)
        return;
    u32 item = m->chain_item, colour = *(volatile u32 *)m->chain_rgb;
    if (R32(CH_HOME) != 1 || !(R32(CH_HOME_NODE) & 1) || CH_LIFTED() || chain_hidden() ||
        !chain_outline(&o, fb, item, (const u8 *)&colour))
        return;
    chain_drawn.at = (u32)(o.y * CH_WIDE + o.x);
    fb += chain_drawn.at;
    int t = o.thick;
    for (int j = 0; 2 * j < o.h; j++)                   /* one quarter, and each pixel's mirror images with it */
        for (int i = 0; 2 * i < o.w; i++) {
            int in = chain_cover(i - t, j - t, o.round - 2 * t), out;
            if (in == 16)
                break;                                  /* the rest of the row is inside */
            if (!chain_dash(&o, i, j) || !(out = chain_cover(i, j, o.round)))
                continue;
            int ink = out - in, keep = 16 - ink, i2 = o.w - 1 - i, j2 = o.h - 1 - j;
            chain_ink(&o, fb, i, j, keep, ink);
            if (i2 != i)
                chain_ink(&o, fb, i2, j, keep, ink);
            if (j2 == j)
                continue;
            chain_ink(&o, fb, i, j2, keep, ink);
            if (i2 != i)
                chain_ink(&o, fb, i2, j2, keep, ink);
        }
}

__attribute__((used)) u32 br_chain_before(u32 lock)     /* the requests are read, no paint yet */
{
    u32 r = CH_GIVE(lock), cfg = br_meter();
    chain_focus_began = cfg && R8(cfg + 2) == 1 && chain_look_a() ? 1 + (R8(cfg + 3) & 1u) : 0;
    chain_put_back(CH_FRAME(CH_FRAME_NOW));
    return r;
}

__attribute__((used)) u32 br_chain_after(void)          /* every paint is done, the frame not handed over yet */
{
    chain_focus_began = 0;
    chain_draw(CH_FRAME(CH_FRAME_NOW));
    return CH_LCD();
}

/* For the chain's moves. After the marks are written: ask for a frame. The old stop needs no mark of its own. */
__attribute__((used)) void br_chain_redraw(void)
{
    CH_REDRAW(1, 0);
}

/* Fill chain_rgb for a stop (chain_item's terms) from the block in it now. */
__attribute__((used)) void br_chain_colour(u32 item)
{
    static const u16 colours[19] = {                    /* by category; 0: none (empty, Looper) */
        0, 0, 0x7a44, 0x7346, 0x7346, 0x025c, 0x23e8, 0x7d63, 0x553b, 0x553b, 0x553b, 0x7464, 0x7464, 0x7c00, 0x7c00,
        0x74d2, 0x22f6, 0x0bff, 0 };
    u32 id = item & 0xff, k = id % 20 % 10 - 1, c = 0;
    if (id < 40 && k < 8)
        c = CH_CATEGORY(id / 20, k + (id % 20 > 10 ? 8 : 0));
    c = c < 19 ? colours[c] : 0;
    u8 desc[52] __attribute__((aligned(4)));
    if (c && CH_DESC(CH_PRESET(), id, desc) >= 0 && br_is_nam(desc + 1))
        c = (BR_NAM_COLOUR >> 19 & 31) << 10 | (BR_NAM_COLOUR >> 11 & 31) << 5 | (BR_NAM_COLOUR >> 3 & 31);
    br_marks.chain_rgb[0] = (u8)(c >> 10 << 3);
    br_marks.chain_rgb[1] = (u8)((c >> 5 & 31) << 3);
    br_marks.chain_rgb[2] = (u8)((c & 31) << 3);
    br_marks.chain_rgb[3] = c != 0;
}
