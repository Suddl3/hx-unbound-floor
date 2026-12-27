/* names.c - the two sets of model names (model_names.py builds it; every build with NAM_NAMES).
 *
 * The firmware has a model's name in two kinds of places: its row of Table 2 (16 bytes) and its item in each list of the
 * model browser that has it (26 bytes). The image holds Line 6's names there. The pack behind this code has, for each model
 * with a real name, both sets; nm_apply writes one of them over every row and item of those models. It finds them through
 * the pointers and counts the firmware itself uses, so it does not matter where a build keeps the tables or what another
 * module put in a list; a row or item of a model that the pack does not name (NAM's, a capture) is not written.
 *
 * nm_boot is in the place of app init's call of the settings' start: the settings are loaded there and no view has
 * been made. After that nm_tick, a listener for the UI's tick (about every 10 ms), compares the setting with the set in
 * place: the knob, the editor, Restore Global Settings and the first-time question all come through here.
 *
 * A change waits while a screen that took names from the tables is open (the model list; over the home view, any layer but
 * the block's knobs). Listeners run one at a time, and the names are written with the render task's own frame lock held:
 * no frame is drawn from half of each set. Then the block's knob panel, if it is on show, is drawn anew by the stock. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define F(at, type) ((type)((at) | 1u))

#define SETTINGS_INIT F(0x28151320u, int (*)(void *))   /* the settings' start: loads them, < 0 when it could not */
#define UI_ADD F(0x2808c1e4u, void (*)(void *, const char *))   /* ui_addListenerNamed(listener, name) */
#define TRYLOCK F(0x28156c90u, int (*)(u32))            /* 0: taken */
#define UNLOCK F(0x28156980u, void (*)(u32))
#define FRAME_LOCK 0x2817590cu                          /* the render task has it from before a frame's paint until it is out */
#define TABLE2 0x280e027cu                              /* the word that names Table 2 */
#define TABLE2_COUNT 0x280e01dcu                        /* its reader's movw: the rows */
#define LISTS 0x28134220u                               /* 19 x 4 pointers to lists, and their lengths */
#define LENGTHS 0x28134350u
#define MODELS_NODE 0x28175358u                         /* the model list's view: bit 0 shown */
#define HOME_VIEW 0x2818c21cu                           /* 1 while the home view is shown */
#define LAYER 0x28185240u                               /* the layer below the view: 1 the block's knobs */
#define PANEL 0x28185254u                               /* that layer: +0 shown, +0x9c ticks until it draws itself anew */

struct model { u16 index; char real[16], row[16], item[26]; };         /* 60 bytes; the pack: ordered by index */

/* the head: fixed places (model_names.py writes count and feat) */
volatile struct {
    u32 magic, count;
    u32 feat;                           /* where the identify reply's table says which set it is, or 0 */
    u32 state;                          /* the set in the tables: 1 the real names */
    u32 listener[7];
} nm_head __attribute__((section(".head"), used)) = { NM_MAGIC, 0, 0, 0, { 0 } };

/* the setting: its field of the pack word, read without a lock. A word without the pack's mark is Default */
static u32 wanted(void)
{
    u32 w = R32(NM_WORD);
    return w >> PACK_LSB == PACK && (w >> NM_LSB & 1);
}

static const struct model *find(u32 index)
{
    const struct model *m = (const struct model *)NM_PACK;
    u32 lo = 0, hi = nm_head.count;
    while (lo < hi) {
        u32 mid = (lo + hi) / 2;
        if (m[mid].index == index)
            return &m[mid];
        if (m[mid].index < index)
            lo = mid + 1;
        else
            hi = mid;
    }
    return 0;
}

/* a name of `size` bytes, the rest of its field zeros, with interrupts masked: no task sees half of one */
static void put(u32 at, const char *name, u32 length, u32 size)
{
    u32 mask;
    __asm__ volatile("mrs %0, primask\n cpsid i" : "=r"(mask) :: "memory");
    for (u32 i = 0; i < size; i++)
        R8(at + i) = i < length ? (u8)name[i] : 0;
    __asm__ volatile("msr primask, %0" :: "r"(mask) : "memory");
}

__attribute__((used, noinline)) void nm_apply(u32 real)
{
    u32 row = R32(TABLE2), a = R16(TABLE2_COUNT), b = R16(TABLE2_COUNT + 2);
    u32 rows = (a & 15) << 12 | (a >> 10 & 1) << 11 | (b >> 12 & 7) << 8 | (b & 255);
    for (; rows; rows--, row += 44) {
        const struct model *m = find(R32(row));
        if (m)
            put(row + 4, real ? m->real : m->row, 16, 16);
    }
    for (u32 k = 0; k < 19 * 4; k++) {
        u32 item = R32(LISTS + 4 * k), n = item ? R32(LENGTHS + 4 * k) : 0;
        for (; n; n--, item += 48) {
            const struct model *m = find(R32(item + 4));
            if (m)
                put(item + 14, real ? m->real : m->item, real ? 16 : 26, 26);
        }
    }
    if (nm_head.feat) {
        static const char word[2][4] = { { 'l', 'i', 'n', 'e' }, { 'r', 'e', 'a', 'l' } };
        put(nm_head.feat, word[real], 4, 4);
    }
    nm_head.state = real;
}

static void nm_tick(void)
{
    u32 real = wanted();
    if (real == nm_head.state || (R32(MODELS_NODE) & 1) || (R32(HOME_VIEW) == 1 && R8(LAYER) != 1))
        return;
    if (TRYLOCK(FRAME_LOCK))
        return;                         /* a frame is being drawn: the next tick */
    nm_apply(real);
    UNLOCK(FRAME_LOCK);
    if (R8(PANEL) && !R32(PANEL + 0x9c))
        R32(PANEL + 0x9c) = 1;          /* (its own tick draws title and knobs when this gets to 0) */
}

__attribute__((used)) int nm_boot(void *context)
{
    int result = SETTINGS_INIT(context);
    if (result < 0)
        return result;
    if (wanted() != nm_head.state)
        nm_apply(wanted());
    for (int i = 0; i < 7; i++)
        nm_head.listener[i] = 0;
    nm_head.listener[2] = (u32)nm_tick | 1;
    R8((u32)&nm_head.listener[4]) = 3;  /* class 3: the UI's tick */
    UI_ADD((void *)nm_head.listener, "names");
    return result;
}
