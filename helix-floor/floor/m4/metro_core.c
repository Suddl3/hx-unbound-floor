/* Metronome core, part 4 of the module (metronome.py): the listener, install and removal at run time, the settings,
 * Click To and the saving of metronome-mode edits.
 *
 * mc_init (the FN6c boot stub calls it once, before the app's tasks run):
 *   - registers mc_tick as a class-3 UI listener named "metro" (the scan task's tick, about every 10 ms);
 *   - writes the two code trampolines, tapTempo_onTap (TAP_AT -> metro_tap) and fsPerformView's full redraw
 *     (FSP_AT -> mm_fsp), each only if it holds the image's own 8 bytes (ST_*), with PRIMASK set, in one go. Both are
 *     inert while the metronome is off: they run the replaced instructions and rejoin stock. Their callers (the perf
 *     view, the action dispatcher for MIDI and Command Center actions, the model's notifications) are not shown to
 *     run in the scan task alone, so they are never written while the tasks run. The tap's call at +4 is decoded
 *     here from the image's bytes into metro_data's tap_call.
 * metro_preset.c's hooks are in the image; its two editor commands follow in the ticks, once the app is up.
 * mc_tick: nothing before APP_STARTED. Then, every tick:
 *   - once: the power-cut Destination restore (dest_saved != 0: USB In 1/2 Destination back to the original if it
 *     still holds what the click wrote; dest_saved := 0), whatever Metronome is;
 *   - Off and not installed: reads the pack word of Metronome and (mp_commands) the two commands' handlers, nothing
 *     else (the status block is left as it was);
 *   - Off -> On installs, one step a tick: the engine's control block (off, the slots from bank entry Sound); the M0 tx
 *     pointer -> click_tx; the follower on; the tap and fsp trampolines checked (ours since boot); the send veneer's
 *     literal -> mm_send; the event post's literal -> mm_filter, in front of the word it held: the image's own, or
 *     LOOK_POST, Look A's run-time target. Look A starts only once the home screen has been up for 3 s, so it may put
 *     its target there after this: the next tick then puts mm_filter in front of it again (link_look), the one order
 *     the two run in;
 *   - On -> Off, or a Footswitch change, removes at once, in order: the mode closed as EXIT does (mm_off: strips back,
 *     TAP's blink back, the marker gone, the filter disabled); the click stopped; Destination back; then the post
 *     literal, the send literal and the tx pointer, each only if it still holds ours, to the word it held before (the
 *     image's for send and tx, the saved target for post); the follower off; the status block written once more (mask
 *     0, the sites as left). A changed Footswitch installs again. Footswitch's value v is switch k SWITCH_KS[v] (FS6
 *     is not offered); On/Off's third choice is On without MK's marker;
 *   - while installed: the mode's edits saved in one write of their pack word through stock's setter 0x28150914 (r0 =
 *     0x28125f98(), r3 = 1, the knob; read back and written again if another task's write of the word fell in between),
 *     then every setting read and applied on a change (an out-of-range value acts as its default; the level is a
 *     shift 0..5, never louder than -6 dB; Hold Time -> mm_data's hold_us; Start Click -> its start_open); start and
 *     stop for mm_data's run; the tx
 *     pointer re-armed if stock put its own callback back, the control block written again first (an audio-core
 *     restart may clear it; a foreign value is never written over, only counted); the follower's and the mode's ticks (the BPM keys' steps applied there);
 *   - while installing or installed: the status block at STATUS (SDRAM, the top 4 KB of the bank's room): see
 *     metronome.STATUS_WORDS.
 * A site that holds neither the expected word nor ours is left alone and counted (refused); install stops there until
 * the next Off -> On. Start: routing, restart + 1, on = 1. Stop: on = 0, routing back. Routing: Click To's output
 * (1/4" = 2, XLR = 3) while the click runs, if Click To != Multi and Sound != Off: dest_saved := original | written
 * << 2, then Destination := written; when it stops (or the wish goes), Destination := original if it still holds what
 * was written, then dest_saved := 0. An original outside 1..3 is never switched (counted in dest_skip). A backup made
 * while the click ran brings both back: taken over as our own (dest_changed), so the original is put back.
 * Per Preset (On): the preset's own beats and accent (metro_preset.c, which keeps them in the preset whatever the
 * settings are), and those of the settings for a preset without. The mode's edits of the two go into the preset then (the
 * edit buffer, marked edited); a preset whose values are a newer version's is not changed: its edits go to the settings.
 * An edit while a preset loads is for neither preset.
 * Every address and value the build knows comes in as -D (metronome.py); the stock words are the image's own. */
typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;

#define R8(a) (*(volatile u8 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define F(addr, type) ((type)((addr) | 1u))

typedef s32 (*f_get)(u32, void *);
typedef s32 (*f_set)(u32, u32, void *, u32);
typedef u32 (*f_v)(void);
typedef void (*f_k)(u32);
typedef u32 (*f_put)(u32, u32);
typedef const u8 *(*f_colour)(u32, u32);
typedef s32 (*f_add)(void *, const char *);

#define UI_ADD F(0x2808c1e4, f_add)         /* ui_addListenerNamed(listener, name) */
#define GET_VALUE F(0x28150828, f_get)      /* (id, out): u8 tag, u32 at +4 */
#define GLOBALS F(0x28125f98, f_v)
#define SET_GLOBAL F(0x28150914, f_set)     /* (GLOBALS(), id, {u8 tag; u32 value}, who) */
#define COLOUR F(0x2808ad58, f_colour)      /* ui_categoryImageForType(type, bright) -> R, G, B */
#define APP_STARTED 0x28185321u             /* byte: set after the boot preset load */
#define DEST_ID 159u                        /* USB In 1/2 Destination: 1 Multi, 2 1/4", 3 XLR, ... */
#define LDR_PC 0xf000f8dfu                  /* ldr.w pc, [pc] (at a word-aligned site: the literal follows) */

#define METRO_TICK_F F(METRO_TICK, f_v)
#define MM_TICK_F F(MM_TICK, f_v)
#define MM_OFF_F F(MM_OFF, f_v)
#define MM_ON_F F(MM_ON, f_k)
#define MM_SLOTS_F F(MM_SLOTS, f_k)

#define C_ON (CTL + 0)
#define C_ACCENT (CTL + 8)
#define C_LEVEL (CTL + 12)
#define C_RESTART (CTL + 16)

#define PRE_VALUE R32(MP_DATA + MP_VALUE)  /* metro_preset.c: 0 none, 1 + 2 * (beats - 2) + accent, or a newer version's */
#define PRE_BUSY R32(MP_DATA + MP_BUSY)
#define PRE_LOADS R32(MP_DATA + MP_LOADS)
#define PRE_CODES 22u                       /* beats 2..12, accent off / on */
#define LOADING 0x2818a325u                 /* byte: a preset is loading */

#define MD(o) R32(METRO_DATA + (o))
#define MM(o) R32(MM_DATA + (o))
#define WORD(id) R32(RECORDS + RECORD * (id) + VALUE)   /* a pack word (settings.py): a plain load, no lock */

/* the settings: each one's field of its pack word (metronome.py gives them from settings.py's registry) */
enum { ON, SWITCH, SOUND, LEVEL, BEATS, ACCENT, TAP, TUNER, CLICK_TO, HOLD, DEST, START, PER,
       SETTINGS };
static const struct field { u8 word, lsb, mask, hi, df; } field[SETTINGS] = {
    F_ON, F_SWITCH, F_SOUND, F_LEVEL, F_BEATS, F_ACCENT, F_TAP, F_TUNER, F_CLICK_TO, F_HOLD, F_DEST, F_START, F_PER };

/* install steps (bit n of mask: step n done) */
enum { S_BLOCK, S_TX, S_FOLLOW, S_TAP, S_FSP, S_SEND, S_POST, STEPS };
#define BOOT_TAP 1u
#define BOOT_FSP 2u

enum { A_SOUND, A_LEVEL, A_BEATS, A_ACCENT, A_TAP, A_TUNER, A_CLICK_TO, A_MARKER, A_HOLD, A_N };

struct core {
    u32 magic, ticks;
    u32 app;                       /* APP_STARTED seen */
    u32 restored;                  /* the power-cut restore done */
    u32 on;                        /* installing or installed, for k */
    u32 k;
    u32 step;                      /* install steps done */
    u32 mask;
    u32 boot;                      /* BOOT_*: the trampolines mc_init wrote */
    u32 refused, rearm, foreign, chained, waits, dest_skip, saves;
    u32 stalled;                   /* refused: no further install step until Off */
    u32 linked;                    /* mm_filter is in the post chain */
    u32 started;                   /* the click runs (started by the tick) */
    u32 tx_bad;                    /* a foreign tx pointer seen (counted once a run of it) */
    u32 edits;                     /* mm_data's edits when the tick last compared the mode's values */
    u32 a[A_N];                    /* the values applied (A_*); ~0: none yet */
    u32 st[7];                     /* the image's words: tap 0/1, fsp 0/1, send, post, tx */
    u32 block[CTL_WORDS];          /* the engine's control block as m0_click builds it */
    u8 types[16];                  /* TAP Light's colours: the block type of choice 1.. */
    u32 lsn[7];                    /* the listener (0x1c bytes) */
    char name[8];
    u32 dest;                      /* what dest_saved holds: written again should another task's write lose it */
    u32 held;                      /* ticks a dest_saved that is not ours has waited for its Destination */
};
enum { ST_TAP_0, ST_TAP_1, ST_FSP_0, ST_FSP_1, ST_SEND_W, ST_POST_W, ST_TX_W };

__attribute__((used, section(".data"))) struct core mc_data = {
    0x3144434d, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    { ~0u, ~0u, ~0u, ~0u, ~0u, ~0u, ~0u, ~0u, ~0u },
    { ST_TAP0, ST_TAP1, ST_FSP0, ST_FSP1, ST_SEND, ST_POST, ST_TX },
    { CTL_BLOCK }, { TAP_TYPES }, { 0 }, "metro", 0, 0 };
#define C mc_data
#define HELD_TICKS 1000u                    /* about 10 s: an HX Edit restore is done by then */

/* ---- boot ---- */

static u32 irq_off(void)
{
    u32 m;
    __asm__ volatile("mrs %0, primask\n cpsid i" : "=r"(m) :: "memory");
    return m;
}

static void irq_restore(u32 m)
{
    __asm__ volatile("dsb\n isb\n msr primask, %0" :: "r"(m) : "memory");
}

static u32 tramp(u32 at, u32 s0, u32 s1, u32 to)
{
    if (R32(at) != s0 || R32(at + 4) != s1) { C.refused++; return 0; }
    u32 m = irq_off();
    R32(at + 4) = to;
    R32(at) = LDR_PC;
    irq_restore(m);
    return 1;
}

/* the Thumb-2 bl at `at` (halfwords h1, h2) -> its target | 1; 0 if it is not a bl */
static u32 bl_target(u32 at, u32 w)
{
    u32 h1 = w & 0xffff, h2 = w >> 16;
    if ((h1 & 0xf800) != 0xf000 || (h2 & 0xd000) != 0xd000) return 0;
    u32 s = (h1 >> 10) & 1, i1 = 1 ^ ((h2 >> 13) & 1) ^ s, i2 = 1 ^ ((h2 >> 11) & 1) ^ s;
    u32 off = s << 24 | i1 << 23 | i2 << 22 | (h1 & 0x3ff) << 12 | (h2 & 0x7ff) << 1;
    if (s) off |= 0xfe000000u;
    return (at + 4 + off) | 1;
}

__attribute__((used)) s32 mc_tick(u32 event, u32 ctx);

__attribute__((used, section(".text.entry"))) void mc_init(void)
{
    for (u32 i = 0; i < 7; i++) C.lsn[i] = 0;
    C.lsn[2] = (u32)mc_tick | 1;
    ((u8 *)C.lsn)[0x10] = 3;
    UI_ADD(C.lsn, C.name);
    u32 call = bl_target(TAP_AT + 4, C.st[ST_TAP_1]);
    if (!call) C.refused++;
    else {
        MD(MD_TAP_CALL) = call;
        if (tramp(TAP_AT, C.st[ST_TAP_0], C.st[ST_TAP_1], METRO_TAP)) C.boot |= BOOT_TAP;
    }
    if (tramp(FSP_AT, C.st[ST_FSP_0], C.st[ST_FSP_1], MM_FSP)) C.boot |= BOOT_FSP;
}

/* ---- settings ---- */

static u32 setting(u32 n)                     /* a word without the magic, or a value past the last: the default */
{
    const struct field *f = &field[n];
    u32 w = WORD(f->word), v = ((w >> f->lsb) & f->mask) ^ f->df;
    return w >> PACK_LSB == PACK_WORD >> PACK_LSB && v <= f->hi ? v : f->df;
}

/* Fields gathered for one write of their word: `clear` their bits, `set` their new ones. */
struct edit { u32 word, clear, set; };

static void edit(struct edit *e, u32 n, u32 v)
{
    const struct field *f = &field[n];
    e->word = f->word;
    e->clear |= (u32)f->mask << f->lsb;
    e->set |= ((v ^ f->df) & f->mask) << f->lsb;
}

/* The word with those fields, through stock's setter, as the knob does. The setter has the settings' lock for its own
 * store only, so a knob or an editor write of the same word from another task can fall between the read and the store:
 * the word is read back, and written again if our bits are not in it. */
static void save(const struct edit *e)
{
    for (u32 i = 0; i < 3; i++) {
        u32 w = WORD(e->word);
        if (w >> PACK_LSB != PACK_WORD >> PACK_LSB) w = PACK_WORD;       /* (it starts again at the defaults) */
        u32 q[2] = { 2, (w & ~e->clear) | e->set };
        SET_GLOBAL(GLOBALS(), e->word, q, 1);
        C.saves++;
        if ((WORD(e->word) & (0x1fu << PACK_LSB | e->clear)) == (PACK_WORD | e->set)) return;
    }
}

static u32 dest_get(u32 *v)
{
    u32 q[2] = { 0, 0 };
    if (GET_VALUE(DEST_ID, q) || !(q[0] & 0xff)) return 0;
    *v = q[1];
    return q[0] & 0xff;
}

static void dest_set(u32 tag, u32 v)
{
    u32 q[2] = { tag, v };
    SET_GLOBAL(GLOBALS(), DEST_ID, q, 1);
    C.saves++;
}

static void dest_save(u32 v)
{
    struct edit e = { 0, 0, 0 };
    C.dest = v;
    edit(&e, DEST, v);
    save(&e);
}

/* Destination for the click: w = 0 (none) or 2/3 */
static void route(u32 w)
{
    u32 tag, cur, ds = C.dest;
    if (!(tag = dest_get(&cur))) return;
    u32 orig = ds & 3, ours = ds >> 2;
    if (ds && cur != ours) { dest_save(0); ds = 0; }   /* changed by hand while the click ran: the player's now */
    if (ds) {
        if (w == ours) return;
        if (!w || w == orig) { dest_set(tag, orig); dest_save(0); return; }
        dest_save(orig | w << 2);
        dest_set(tag, w);
        return;
    }
    if (!w || cur == w) return;
    if (cur < 1 || cur > 3) { C.dest_skip++; return; }
    dest_save(cur | w << 2);
    dest_set(tag, w);
}

/* dest_saved holds v, not what we wrote. An HX Edit restore of a backup made while the click ran gives v and, at once or
 * some ticks later, the Destination v says the click wrote: both are ours from then on, so the original goes back now,
 * or when the running click stops. Anything else is another task's write of the word: ours again. */
static void dest_changed(u32 v)
{
    u32 cur;
    if (v >> 2 >= 2 && v & 3) {
        if (dest_get(&cur) && cur == v >> 2) {
            C.dest = v;
            if (!C.started) route(0);
            return;
        }
        if (C.held++ < HELD_TICKS) return;
    }
    dest_save(C.dest);
}

static void power_on(void)                    /* the power-cut restore */
{
    u32 tag, cur, ds = C.dest = setting(DEST);
    if (ds) {
        if (ds >> 2 >= 2 && ds & 3) {         /* (anything else holds nothing to put back) */
            if (!(tag = dest_get(&cur))) return;      /* not readable yet: the next tick */
            if (cur == ds >> 2) dest_set(tag, ds & 3);
        }
        dest_save(0);
    }
    C.restored = 1;
}

static u32 wanted(void)
{
    return C.a[A_CLICK_TO] && C.a[A_SOUND] != SOUND_OFF ? C.a[A_CLICK_TO] + 1 : 0;
}

static void engine_on(u32 on)                 /* through the follower's tuner mute while it holds the click */
{
    if (MD(MD_MUTED)) MD(MD_SAVED) = on;
    else R32(C_ON) = on;
}

static void start(void)
{
    route(wanted());
    R32(C_RESTART) = R32(C_RESTART) + 1;      /* the engine kept its count while off: the bar starts again */
    engine_on(1);
    C.started = 1;
}

static void stop(void)
{
    engine_on(0);
    C.started = 0;
    route(0);
}

static const u32 hold_us[] = { HOLD_US };     /* Hold Time's choices (us) */
static const unsigned char switch_k[] = { SWITCH_KS };   /* Footswitch's choices -> k (FS6 is not offered) */

static u32 colour(u32 t)                      /* TAP Light choice t (1..) -> 0x00BBGGRR */
{
    const u8 *p = COLOUR(C.types[t - 1], 1);
    return p ? (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 : 0x00ffffffu;
}

/* A preset loads: the mode's edit of beats and accent is for neither preset, and what was in force stays. */
static __attribute__((noinline)) void drop_edit(void)
{
    u32 b = C.a[A_BEATS] + 2, a = C.a[A_ACCENT];
    if (MM(MM_BEATS) == b && MM(MM_ACCENT_ON) == a) return;
    MM(MM_BEATS) = b;
    MM(MM_ACCENT_ON) = a;
    R32(C_ACCENT) = a ? b : 0;
    MM(MM_NEED) = 1;
}

/* the mode's edits first (saved as the settings), then every setting applied where it changed. The edits count is the
 * event side's word, read once; this side only compares it with its own copy (no read-then-clear across tasks). */
static void apply(void)
{
    u32 n = MM(MM_EDITS), reroute = 0, redraw = 0, v;
    u32 per = setting(PER), pre = 0, loads = PRE_LOADS;     /* (the count before the look at a load) */
    if (per && (R8(LOADING) || PRE_BUSY) && C.a[A_SOUND] != ~0u) goto drop;
    if (n != C.edits) {
        struct edit e = { 0, 0, 0 };            /* (the four are in one word: metronome.py checks it) */
        u32 nb = MM(MM_BEATS) - 2, na = MM(MM_ACCENT_ON);
        if (per && (nb != C.a[A_BEATS] || na != C.a[A_ACCENT])) {
            u32 r = F(MP_SET, f_put)(1 + 2 * nb + na, loads);
            if (!r) {                           /* a load began since; the other edits at the next tick */
drop:           drop_edit();
                return;
            }
            if (r == 1) {                       /* (2: the settings are in force, so the edit is theirs) */
                C.a[A_BEATS] = nb;
                C.a[A_ACCENT] = na;
            }
        }
        C.edits = n;
        if ((v = MM(MM_BEATS) - 2) != C.a[A_BEATS]) { C.a[A_BEATS] = v; edit(&e, BEATS, v); }
        if ((v = MM(MM_ACCENT_ON)) != C.a[A_ACCENT]) { C.a[A_ACCENT] = v; edit(&e, ACCENT, v); }
        if ((v = MM(MM_LEVEL)) != C.a[A_LEVEL]) { C.a[A_LEVEL] = v; edit(&e, LEVEL, v); }
        if ((v = MM(MM_SOUND)) != C.a[A_SOUND]) { C.a[A_SOUND] = v; edit(&e, SOUND, v); C.a[A_TAP] = ~0u; reroute = 1; }
        if (e.clear) save(&e);
    }
    if ((v = setting(DEST)) != C.dest) dest_changed(v);
    else C.held = 0;
    if ((v = setting(SOUND)) != C.a[A_SOUND]) {
        MM_SLOTS_F(v);
        C.a[A_SOUND] = v;
        C.a[A_TAP] = ~0u;
        redraw = reroute = 1;
    }
    if ((v = setting(LEVEL)) != C.a[A_LEVEL]) {
        MM(MM_LEVEL) = v;
        R32(C_LEVEL) = v;
        C.a[A_LEVEL] = v;
        redraw = 1;
    }
    u32 b = setting(BEATS), ac = setting(ACCENT);
    if (per) pre = PRE_VALUE;
    if (pre - 1 < PRE_CODES) {
        b = (pre - 1) >> 1;
        ac = (pre - 1) & 1;
    }
    if (b != C.a[A_BEATS] || ac != C.a[A_ACCENT] || R32(C_ACCENT) != (ac ? b + 2 : 0)) {
        MM(MM_BEATS) = b + 2;
        MM(MM_ACCENT_ON) = ac;
        R32(C_ACCENT) = ac ? b + 2 : 0;
        C.a[A_BEATS] = b;
        C.a[A_ACCENT] = ac;
        redraw = 1;
    }
    if ((v = setting(TAP)) != C.a[A_TAP]) {
        MM(MM_TAP_ACCENT) = v ? colour(v) : 0;
        MM(MM_TAP_ACC_ON) = v ? 1 : 0;
        MM(MM_TAP_BEAT) = v || C.a[A_SOUND] == SOUND_OFF;   /* Sound Off: the flash is the click */
        C.a[A_TAP] = v;
    }
    if ((v = setting(TUNER)) != C.a[A_TUNER]) {
        MD(MD_MUTE) = v;
        C.a[A_TUNER] = v;
    }
    if ((v = setting(CLICK_TO)) != C.a[A_CLICK_TO]) {
        C.a[A_CLICK_TO] = v;
        reroute = 1;
    }
    if ((v = setting(ON) == ON_NO_MARKER) != C.a[A_MARKER]) {
        MM(MM_MARKER) = v == 0;
        MM(MM_SHOWN_ON) = 2;                   /* the marker drawn again (or taken away) */
        C.a[A_MARKER] = v;
    }
    if ((v = setting(HOLD)) != C.a[A_HOLD]) {
        MM(MM_HOLD_US) = hold_us[v];
        C.a[A_HOLD] = v;
    }
    MM(MM_START_OPEN) = setting(START);         /* read as the mode opens */
    if (redraw && MM(MM_MODE)) MM(MM_NEED) = 1;
    if (reroute && C.started) route(wanted());
}

/* ---- install, removal ---- */

#ifdef LOOK_OLD
/* Look A's target is in the post literal: mm_filter in front of it, in one go. Look A saved the word it found (LOOK_OLD);
 * that was mm_filter's if this module was there first, and gets the image's word back: else the two would call each other
 * for ever. */
static void link_look(void)
{
    u32 mask;
    __asm__ volatile("mrs %0, primask\n cpsid i" : "=r"(mask) :: "memory");
    if (R32(LOOK_OLD) == MM_FILTER) R32(LOOK_OLD) = C.st[ST_POST_W];
    MM(MM_NEXT) = LOOK_POST;
    R32(POST_LIT) = MM_FILTER;
    C.linked = 1;
    __asm__ volatile("dsb\n isb\n msr primask, %0" :: "r"(mask) : "memory");
}
#endif

static void refuse(void)
{
    C.refused++;
    C.stalled = 1;
}

static void install_step(void)
{
    u32 v;
    switch (C.step) {
    case S_BLOCK:
        for (u32 i = 0; i < CTL_WORDS; i++) R32(CTL + 4 * i) = C.block[i];
        for (u32 i = 0; i < A_N; i++) C.a[i] = ~0u;
        C.edits = MM(MM_EDITS);                 /* (edits before this install are not ours to save) */
        apply();                                /* the slots, level and accent from the settings */
        break;
    case S_TX:
        v = R32(TX_PTR);
        if (v == C.st[ST_TX_W]) R32(TX_PTR) = CLICK_TX;
        else if (v != CLICK_TX) {
            if (!v) { C.waits++; return; }      /* the audio core not started yet */
            C.foreign++;
            refuse();
            return;
        }
        break;
    case S_FOLLOW:
        MD(MD_LAST) = 0;
        MD(MD_FOLLOW) = 1;
        break;
    case S_TAP:
        if (!(C.boot & BOOT_TAP) || R32(TAP_AT) != LDR_PC || R32(TAP_AT + 4) != METRO_TAP) { refuse(); return; }
        break;
    case S_FSP:
        if (!(C.boot & BOOT_FSP) || R32(FSP_AT) != LDR_PC || R32(FSP_AT + 4) != MM_FSP) { refuse(); return; }
        break;
    case S_SEND:
        v = R32(SEND_LIT);
        if (v == C.st[ST_SEND_W]) { MM(MM_SEND_NEXT) = v; R32(SEND_LIT) = MM_SEND; }
        else if (v != MM_SEND) { refuse(); return; }
        break;
    case S_POST:
        v = R32(POST_LIT);
        if (C.linked) MM_ON_F(C.k);             /* still in the chain (behind someone): enabled again */
        else if (v == C.st[ST_POST_W]) {        /* (with Look A: it has not started yet) */
            MM(MM_NEXT) = v;
            MM_ON_F(C.k);
            R32(POST_LIT) = MM_FILTER;
            C.linked = 1;
        }
#ifdef LOOK_OLD
        else if (v == LOOK_POST) {
            MM_ON_F(C.k);
            link_look();
        }
#endif
        else { refuse(); return; }
        break;
    }
    C.mask |= 1u << C.step;
    C.step++;
}

static void uninstall(void)
{
    MM_OFF_F();
    if (C.mask & 1u << S_BLOCK) {
        stop();
    }
    if (C.linked) {
        if (R32(POST_LIT) == MM_FILTER) { R32(POST_LIT) = MM(MM_NEXT); C.linked = 0; }
        else C.chained++;                       /* someone chained behind us: we stay in, passing everything */
    }
    if (R32(SEND_LIT) == MM_SEND) R32(SEND_LIT) = C.st[ST_SEND_W];
    if (R32(TX_PTR) == CLICK_TX) R32(TX_PTR) = C.st[ST_TX_W];
    MD(MD_FOLLOW) = 0;
    MD(MD_MUTE) = 0;
    MD(MD_MUTED) = 0;
    MD(MD_SAVED) = 0;
    C.on = C.step = C.mask = C.stalled = C.started = 0;
}

/* the control block as installed, then the words the settings and the run put there (the engine still unarmed) */
static void rewrite(void)
{
    for (u32 i = 0; i < CTL_WORDS; i++) R32(CTL + 4 * i) = C.block[i];
    MM_SLOTS_F(C.a[A_SOUND]);
    R32(C_LEVEL) = C.a[A_LEVEL];
    R32(C_ACCENT) = C.a[A_ACCENT] ? C.a[A_BEATS] + 2 : 0;
    MD(MD_LAST) = 0;                            /* the follower writes the period again */
    if (C.started) engine_on(1);
}

static void running(void)
{
    u32 v = R32(TX_PTR);
    if (v == CLICK_TX) C.tx_bad = 0;
    else if (v == C.st[ST_TX_W]) {              /* the audio core restarted: its RAM may be cleared as well */
        rewrite();
        R32(TX_PTR) = CLICK_TX;
        C.rearm++;
        C.tx_bad = 0;
    }
    else if (!C.tx_bad) { C.foreign++; C.tx_bad = 1; }
    apply();
    if (MM(MM_RUN) && !C.started) start();
    else if (!MM(MM_RUN) && C.started) stop();
    METRO_TICK_F();
    MM_TICK_F();
}

static void status(void)
{
    volatile u32 *s = (volatile u32 *)STATUS;
    s[1] = C.ticks;
    s[2] = C.mask;
    s[3] = C.step | C.on << 8 | C.k << 16 | C.started << 24;
    s[4] = R32(TAP_AT);
    s[5] = R32(TAP_AT + 4);
    s[6] = R32(FSP_AT);
    s[7] = R32(FSP_AT + 4);
    s[8] = R32(SEND_LIT);
    s[9] = R32(POST_LIT);
    s[10] = R32(TX_PTR);
    s[11] = setting(DEST);
    s[12] = C.refused;
    s[13] = C.rearm;
    s[14] = C.foreign;
    s[15] = C.chained;
    s[16] = C.waits;
    s[17] = C.dest_skip;
    s[18] = (u32)&mc_data;
    s[19] = MM_DATA;
    s[20] = METRO_DATA;
    s[21] = C.boot;
    s[0] = STATUS_MAGIC;
}

__attribute__((used)) s32 mc_tick(u32 event, u32 ctx)
{
    (void)event;
    (void)ctx;
    C.ticks++;
    if (!R8(APP_STARTED)) return 0;
    C.app = 1;
    F(MP_COMMANDS, f_k)(0);
    if (!C.restored) power_on();
    u32 want = setting(ON), removed = 0;
    if (want || C.on) {
        u32 k = switch_k[setting(SWITCH)];
#ifdef LOOK_OLD
        if (C.linked && R32(POST_LIT) == LOOK_POST) link_look();      /* Look A started after us */
#endif
        if (C.on && (!want || k != C.k)) { uninstall(); removed = 1; }
        if (want && !C.on) { C.on = 1; C.k = k; C.step = 0; C.mask = 0; C.stalled = 0; }
        if (C.on && C.step < STEPS && !C.stalled) install_step();
        if (C.on && C.step == STEPS) running();
    }
    if (C.on || removed) status();              /* Off and not installed: nothing more than the setting's read (the
                                                 * removal's own tick writes the block once more: mask 0, sites back) */
    return 0;
}
