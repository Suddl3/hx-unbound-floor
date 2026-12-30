/* Metronome mode, part 2 of the module (metronome.py): the metronome footswitch and a Looper-like mode for the click
 * engine (m0_click). metro_core (part 3) turns it on and off, sets its words from the settings and runs its tick.
 *
 * mm_filter: the UI event post's literal 0x2808b66c (metro_core puts it in front of the word there): runs first for every event,
 *   then (unless it swallows the event) jumps to the old target saved in D.next. Only class 1 footswitch codes are
 *   acted on, and only when enabled, the perf view (fsPerformView) is the current overlay, the tuner is not shown and
 *   the stock post would not drop the event (0x28177adc). Who owns a gesture is decided at its press (value 1) and
 *   holds until the next press of that code, so stock never sees half a gesture:
 *   - mode off: the metronome switch D.k ("MK" below, code 0x20+k), when the footswitch scan (0x2808b7e0) posts it
 *     (the post's return address lies in the scan: MIDI's footswitch presses stay stock's). Its press is held back
 *     (a copy in D.p_ev, the time in D.p_time from stock's microsecond clock 0x28156d10, the one tap tempo uses).
 *     Released before D.hold_us (the Hold Time setting): the press is replayed to D.next (the rest of the post chain,
 *     so it never comes back through this filter; D.replaying passes anything posted meanwhile), then the release and
 *     stock's 3 pass: stock sees 1, 2, 3 and does the switch's own job on the lift. Still down at D.hold_us: the mode
 *     opens (mm_tick sees the time; stock's own 5, or a release seen late, count as reached too) and the gesture's
 *     5 and 2 are swallowed with no action: stock never sees that press. MK's touch (0x14+k) stays stock's, but the
 *     press held back ends it for stock, as a press stock sees does; the mode's opening ends every switch's (enter).
 *     The click is started and stopped in the mode only (START/STOP), or started as it opens (D.start_open);
 *   - mode on: switches 0..10 are ours and act on press (1), except those with a press (3) and a hold (5):
 *     LEVEL (4) louder / quieter, SOUND (9, with a sound bank; else blank) next / previous entry, START/STOP (10)
 *     start-stop / exit. 5 shows the tempo and beats (no action). TAP (0x2b, 0x1f) and the EXP toe (0x2c) stay stock.
 *   Touch codes (another task) of 0..10 are ours in the mode, from the touch (1): swallowed, never acted on. A stock
 *   touch or press on 0..10 during the mode (begun before it) has ours drawn again at the next tick.
 *   Start/stop only sets D.run: metro_core's tick starts or stops the click (routing first). Beats, accent, level and
 *   sound edits act on the engine at once and count in D.edits (the event side's word): the tick saves the values
 *   that differ as the settings. The BPM keys only add to D.bpm_add; mm_tick applies the steps.
 * mm_tick (metro_core's tick, the scan task): MK's hold time, TAP's beat light, MK's marker, a full redraw of ours after the perf
 *   view or tuner took the strips, and a redraw of any switch stock drew over in the mode (held). mm_off: leaves the mode as EXIT does, gives TAP back, re-sends MK without the marker
 *   and disables the filter (it then passes everything).
 * mm_fsp: 0x280b6238 (fsPerformView's full strip/ring redraw) jumps here (written once at boot by mc_init): returns
 *   while the mode is on, else runs the 8 bytes it replaced (FSP_H0..FSP_H3: the image's own halfwords, given by the
 *   build) and rejoins stock at FSP_BACK.
 * Strips use stock's Looper MODE-strip sequence (0x280b3fc8) with our k; a spare switch uses Looper's blank one.
 * Entry snapshots every strip and ring record; exit restores 0..10 (restore()), then runs Looper's exit pair.
 * mm_tick applies the BPM keys' steps with the tap's setter sequence (tapTempo_onTap 0x280dd8f0..0x280dd930), clamped
 * to 20..240 (stock's own range).
 * Only ctl +8 (accent), +12 (level) and the slots (+48) are written here, one store each. */
typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;
typedef unsigned short u16;

#define R8(a) (*(volatile u8 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define F(addr, type) ((type)((addr) | 1u))

#ifndef CTL
#error CTL
#endif

#define C_ON (D.ctl + 0)
#define C_ACCENT (D.ctl + 8)
#define C_LEVEL (D.ctl + 12)
#define C_COUNT (D.ctl + 20)           /* the engine's state: frames since the beat started (1 at its first frame) */
#define C_BEAT (D.ctl + 24)            /* the next beat's index in the bar (1: the one playing is the downbeat) */
#define C_SLOTS (D.ctl + 48)           /* the engine's sounds: {addr, len} normal, then beat 0..11 (26 words) */
#define FLASH 4800u                    /* frames TAP's ring is lit at each beat (100 ms at 48 kHz) */

/* The sound bank (metro_bank.py, copied at reset): +0 'SNDB', +4 n (1..16), entries of 128 B at +16: name[12], u32 0,
 * then the 26 words for C_SLOTS. Entry i is Sound value i. */
#define BANK 0x29830000u
#define BANK_MAGIC 0x42444e53u
#define BANK_ENTRY(i) (BANK + 16 + 128 * (i))

#define FSP 0x281854a0u                /* fsPerformView data */
#define FSP_MODE (FSP + 0x40)          /* footswitch mode byte (0 stomp .. 3 looper) */
#define FSP_BLINK (FSP + 0xbd)         /* the TAP ring blinks at tempo */
#define FSP_TOUCH (FSP + 0x77)         /* + k: k touched and not pressed (touch 1 sets it, a press clears it) */
#define CUR_OVERLAY 0x28185238u
#define FSP_NODE 0x281855b8u           /* word: fsPerformView's overlay node */
#define TUNER_NODE 0x28175340u         /* bit 0 while the tuner is shown */
#define DROP 0x28177adcu               /* set: the post drops classes 1 and 2 */
#define SCAN_LO 0x2808b7e0u            /* the footswitch scan (its posts return inside it) */
#define SCAN_HI 0x2808b8c0u

typedef void (*f_k)(u32);
typedef void (*f_kk)(u32, u32);
typedef void (*f_kkk)(u32, u32, u32);
typedef void (*f_kkkk)(u32, u32, u32, u32);
typedef void (*f_ks)(u32, const char *);
typedef void (*f_kks)(u32, u32, const char *);
typedef u32 (*f_v)(void);
typedef s32 (*f_get)(u32, void *);
typedef s32 (*f_set)(u32, u32, void *, u32);

#define BEGIN F(0x2808a2cc, f_k)
#define TOGGLE40 F(0x2808a264, f_k)
#define INVERSE F(0x2808a3bc, f_kk)    /* (k, on): queues the strip's inverse style on (0x100) or off (0x200) */
#define L640 F(0x2808a640, f_kkkk)
#define L67C F(0x2808a67c, f_kkk)
#define L608 F(0x2808a608, f_kkk)
#define LINE F(0x2808a524, f_kks)
#define L4C0 F(0x2808a4c0, f_kkk)
#define L4F4 F(0x2808a4f4, f_kk)
#define L490 F(0x2808a490, f_kk)
#define TEXT F(0x2808a420, f_ks)
#define RING_RGB F(0x2808a17c, f_kk)
#define RING_MODE F(0x2808a1d8, f_kk)
#define SET_MODE F(0x280b5b38, f_kk)
#define REDRAW F(0x280b6238, f_k)
#define CUR_PRESET F(0x28114a1c, f_v)
#define CORE_TEMPO F(0x2813aefc, f_get)  /* (preset, out): out[0] 3, f32 at out+1 */
#define GET_VALUE F(0x28150828, f_get)   /* (id, out): u8 tag, u32 at +4 */
#define BRACKET F(0x28148154, f_kk)
#define GLOBALS F(0x28125f98, f_v)
#define SET_GLOBAL F(0x28150914, f_set)
#define EXT_CLOCK F(0x2809305c, f_v)
#define TAP_PERIOD F(0x280dd6a8, f_k)
#define TAP_RING_ON F(0x280dd6dc, f_v)
#define TAP_STOP F(0x280dd73c, f_v)       /* stock's TAP blink task: off (its ring off, its running byte 0) */
#define TAP_RUNNING 0x281b9b40u           /* byte: the task blinks TAP's ring (a1d8(11, 1/0) each half period) */
#define TAP_LAST 0x281b9b3cu              /* word: the period TAP_PERIOD last set (ms) */
#define TAP_COLOUR 0x280ddac0u            /* word: stock's TAP colour (TAP_RING_ON, internal clock) */
#define LOCK F(0x28156758, f_k)          /* the setters' mutex 0x28173a08 */
#define UNLOCK F(0x28156980, f_k)
#define CLOCK F(0x28156d10, f_v)         /* stock's microsecond clock (tapTempo_onTap's) */
#define SIGNAL F(0x281568f0, f_k)        /* wakes the send task (semaphore 0x281752fc) */
#define UI_MUTEX 0x28173a08u
#define UI_SEM 0x281752fcu
#define STRIPS 0x28174a38u               /* 13 x 0x4a; +2 u16 change flags */
#define STRIP_DIRTY 0x28174a1cu
#define STRIP_ANY 0x28174a18u
#define RINGS 0x281751c0u                /* 12 x 0xc */
#define RING_DIRTY 0x28174a2cu
#define RING_ANY 0x28174a19u
#define STRIP_SIZE 0x4a
#define RING_SIZE 0xc

/* The strip packet: the sender copies a dirty record and sends it as is (0x28156a40(2, copy, 0x4a)). Flags (+2):
 * 0x02 text, 0x04/0x08 line 0/1, 0x10/0x20 image slot 0/1, 0x40 clear first (then only the flagged fields are drawn),
 * 0x100/0x200 inverse on/off. Line j: x, y, align, font at +0x1d+16j, text (12) at +0x21+16j. */
#define LINE1 0x2d
#define TEXT_AT 8
#define LINE0_TEXT 0x21
#define F_TEXT 0x02
#define F_LINE0 0x04
#define F_LINE1 0x08
#define F_CLEAR 0x40
#define F_FIELDS 0x3e
#define F_INV 0x300

struct data {
    u32 magic, enabled, mode;
    u32 run;                           /* the click wanted on (the switch, START/STOP); metro_core acts on it */
    u32 edits;                         /* +1 after each mode edit (beats, accent, level, sound): written by the event
                                        * side only; metro_core's tick saves the values that differ when it moves */
    u32 next, events, acts, need, bpm_sets, last_bpm;
    u32 beats;                         /* 2..12 */
    u32 accent_on, k, ctl;
    u32 send_next;                     /* the strip/ring send veneer's old literal (0x28156a44; stock 0x100028c1) */
    u32 mark_off[2], mark_on[2];       /* MK's marker outside the mode: up to 8 ASCII chars each (click off / on) */
    u32 mark_geo;                      /* its line 1: x | y << 8 | align << 16 | font << 24; with align 0 (left) x is
                                        * where a 4-char text starts and the text is moved so its right edge stays at
                                        * x + 4 * mark_cw (flush top-right); any other align takes x as it is */
    u32 mark_cw;                       /* the font's char width (px) for that */
    u32 mk_fields, mk_inv, mk_seen;    /* MK's packets: stock's fields since its last clear, its last inverse bit */
    u32 shown_on, pend, booted, marks;
    u32 tap_beat;                      /* 1: TAP's ring flashes on the click's beats while it runs; 0: stock's blink */
    u32 tap_accent;                    /* the downbeat's flash colour (0x00BBGGRR) when ctl accent >= 2 */
    u32 tap_own, tap_lit, tap_count, flashes, yields, sounds;
    u32 level;                         /* the engine's shift 0..5 (-6 .. -36 dB) */
    u32 sound;                         /* the bank entry (the Sound setting's value) */
    u32 marker;                        /* 1: MK's marker shown */
    u32 tap_acc_on;                    /* 1: the downbeat flashes in tap_accent (else TAP's own colour) */
    u32 bpm_add;                       /* the BPM keys' steps, summed (wrapping): written by the event side only */
    u32 bpm_done;                      /* the part of bpm_add the tick has applied: written by the tick only */
    u32 hold_us;                       /* MK's hold time (us): metro_core writes it from the Hold Time setting */
    /* MK's held-back press. All of it runs in the scan task (the scan's posts and its class-3 tick), and each word has
     * one writer: p_seq, p_time, p_ev, p_end, p_hold the event side; p_fired the tick. */
    u32 p_seq;                         /* +1 at each held-back press */
    u32 p_time;                        /* its time (us) */
    u32 p_ev[2];                       /* the press event as the scan posted it */
    u32 p_end;                         /* = p_seq once its release came (replayed or swallowed) */
    u32 p_hold;                        /* = p_seq when the event side opened the mode for it (stock's 5, a late lift) */
    u32 p_fired;                       /* = p_seq when the tick opened the mode for it */
    u32 replays, holds, replaying;
    u32 start_open;                    /* 1: opening the mode starts the click: metro_core writes it from the setting */
    u32 tap_rec[3];                    /* TAP's ring record when we took it */
    u32 tap_seen[3];                   /* TAP's ring record after our last write */
    u8 owner[16];                      /* per press code 0x20+k: 0 stock, 1 metronome switch, 2 mode */
    u8 touch[16];                      /* per touch code 0x14+k: 1 ours (decided at the touch, value 1) */
    u8 strips[13 * STRIP_SIZE];        /* the records at mode entry */
    u8 rings[12 * RING_SIZE];
    u8 shown[12];                      /* in the mode, what the unit shows on strip k: the fields sent since its last
                                        * clear (F_*), bit 0 its inverse style */
};

__attribute__((used, section(".data"))) struct data mm_data = {
    0x31444d4d, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 1, 4, CTL,
    0, { 0x0054454d, 0 } /* "MET" */, { 0x54454d3c, 0x3e } /* "<MET>" */,
    0x06000066 /* x 0x66, y 0, left, font 6 */, 6,
    0, 0, 0, 2, 0, 0, 0,
    1, 0x00ffffff, 0, 0, 0, 0, 0, 0, 3, 0, 1, 1, 0, 0, 600000, 0, 0, { 0, 0 }, 0, 0, 0, 0, 0, 0, 0, { 0 }, { 0 }, { 0 }, { 0 }, { 0 }, { 0 } };
_Static_assert(__builtin_offsetof(struct data, send_next) == 60, "mm_send's literal");
#define D mm_data

/* r0 = the event. Swallowed: return to the post's caller. Else on to the old target, registers as on entry. */
__attribute__((naked, used, section(".text.entry"))) void mm_filter(void)
{
    __asm__("push {r0, r1, r2, r3, r12, lr}\n mov r1, lr\n bl mm_event\n cmp r0, #0\n pop {r0, r1, r2, r3, r12, lr}\n"
            " bne 1f\n ldr.w r12, 2f\n ldr.w pc, [r12]\n 1: bx lr\n .p2align 2\n 2: .word mm_data + 20\n");
}

#define STR_(x) #x
#define STR(x) STR_(x)

/* 0x280b6238's first 8 bytes jump here. */
/* (.text.entry on what metronome.py asks the addresses of and nothing here calls: the linker keeps that section) */
__attribute__((naked, used, section(".text.entry"))) void mm_fsp(void)
{
    __asm__("ldr.w r12, 1f\n ldr.w r12, [r12]\n cmp.w r12, #0\n it ne\n bxne lr\n"
            " .hword " STR(FSP_H0) ", " STR(FSP_H1) ", " STR(FSP_H2) ", " STR(FSP_H3) "\n ldr.w pc, 2f\n"
            " .p2align 2\n 1: .word mm_data + 8\n 2: .word " STR(FSP_BACK) "\n");
}

/* 0x28156a40 (the strip/ring send veneer) jumps here through its literal: r0 device, r1 the packet, r2 its length. */
__attribute__((naked, used, section(".text.entry"))) void mm_send(void)
{
    __asm__("push {r0, r1, r2, r3, r12, lr}\n bl mm_pkt\n pop {r0, r1, r2, r3, r12, lr}\n"
            " ldr.w r12, 1f\n ldr.w pc, [r12]\n .p2align 2\n 1: .word mm_data + 60\n");
}

static int view(void)                       /* the perf view's strips are on the switches */
{
    return R32(CUR_OVERLAY) == R32(FSP_NODE) && (R32(TUNER_NODE) & 1) == 0;
}

static int gate(void)
{
    return R8(DROP) == 0 && R32(CUR_OVERLAY) == R32(FSP_NODE) && (R32(TUNER_NODE) & 1) == 0;
}

/* Looper's MODE strip (0x280b3fc8) with our switch, label and subtitle */
static void strip(u32 k, const char *line, const char *text)
{
    BEGIN(k);
    L640(k, 0, 0x40, 0);
    L67C(k, 0, 1);
    L608(k, 0, 1);
    LINE(k, 0, line);
    L4C0(k, 0x40, 0x19);
    L4F4(k, 1);
    L490(k, 6);
    TEXT(k, text);
}

static void ring(u32 k, u32 rgb)            /* 0x00BBGGRR; 0 = off */
{
    RING_RGB(k, rgb);
    RING_MODE(k, rgb ? 1 : 0);
}

static char *num(char *p, u32 n)
{
    char t[10];
    int i = 0;
    do { t[i++] = (char)('0' + n % 10); n /= 10; } while (n);
    while (i) *p++ = t[--i];
    return p;
}

static const char *fmt(char *b, const char *pre, u32 n, const char *post)   /* b: the caller's (its stack) */
{
    char *p = b;
    while (*pre) *p++ = *pre++;
    p = num(p, n);
    while (*post) *p++ = *post++;
    *p = 0;
    return b;
}

#define LEVELS 6                            /* shifts 0..5: -6 .. -36 dBFS */
#define BLUE 0x00ff3000u
#define YELLOW 0x0000c0ffu
#define PURPLE 0x00ff00c0u
#define ORANGE 0x000060ffu
#define GREEN 0x0000ff00u
#define RED 0x000000ffu
#define CYAN 0x00ffff00u

/* MK's strip packet outside the mode: when stock clears and redraws the strip without line 1, add the marker on line 1
 * of this copy (stock's record is not touched); when stock uses line 1, leave it to stock. */
__attribute__((used)) void mm_pkt(u32 dev, u8 *b, u32 len)
{
    if (dev != 2 || len != STRIP_SIZE || !D.enabled) return;
    u32 fl = (u32)b[2] | (u32)b[3] << 8;
    if (D.mode) {                           /* only noted, for held() */
        if (b[0] > 10) return;
        u32 s = D.shown[b[0]];
        if (fl & F_CLEAR) s &= 1;
        if (fl & F_INV) s = (s & ~1u) | (fl >> 8 & 1);
        D.shown[b[0]] = (u8)(s | (fl & F_FIELDS));
        return;
    }
    if (b[0] != D.k || !view()) return;
    if (fl & F_CLEAR) { D.mk_fields = fl & F_FIELDS; D.mk_seen = 1; D.pend = 0; }
    else D.mk_fields |= fl & F_FIELDS;
    if (fl & F_INV) D.mk_inv = fl & F_INV;
    if (!(fl & F_CLEAR) || (D.mk_fields & F_LINE1)) return;
    u32 on = D.run ? 1 : 0, g = D.mark_geo;
    const u32 *t = on ? D.mark_on : D.mark_off;
    D.shown_on = on;                        /* (also for an empty text: nothing to re-send for) */
    u32 n = 0;
    while (D.marker && n < 8 && (t[n >> 2] >> 8 * (n & 3)) & 0xff) n++;
    if (!n) return;
    s32 x = (s32)(g & 0xff);
    if (!((g >> 16) & 0xff)) x += (4 - (s32)n) * (s32)D.mark_cw;   /* left-aligned: the right edge stays put */
    u8 *l = b + LINE1;
    l[0] = (u8)(x < 0 ? 0 : x > 0xff ? 0xff : x); l[1] = (u8)(g >> 8); l[2] = (u8)(g >> 16); l[3] = (u8)(g >> 24);
    for (u32 i = 0; i < 12; i++) l[4 + i] = i < n ? (u8)(t[i >> 2] >> 8 * (i & 3)) : 0;
    fl |= F_LINE1;
    b[2] = (u8)fl; b[3] = (u8)(fl >> 8);
    D.marks++;
}

/* MK's strip again as stock last drew it (its fields are still in the record), through the sender: mm_pkt adds the
 * marker for the click's state now, or not once disabled. */
static void resend(void)
{
    LOCK(UI_MUTEX);
    *(volatile u16 *)(STRIPS + D.k * STRIP_SIZE + 2) |= (u16)(F_CLEAR | (D.mk_fields & F_FIELDS) | D.mk_inv);
    R8(STRIP_DIRTY + D.k) = 1;
    R8(STRIP_ANY) = 1;
    UNLOCK(UI_MUTEX);
    SIGNAL(UI_SEM);
    D.pend = 1;
}

/* f32 bits -> tenths, rounded (0 for anything negative, tiny or huge) */
static u32 f2t(u32 b)
{
    s32 e = (s32)((b >> 23) & 0xff) - 127;
    if (b >> 31 || e < -1 || e > 22) return 0;
    u32 m = (b & 0x7fffff) | 0x800000;
    u32 sh = (u32)(23 - e);
    return (m * 10u + (1u << (sh - 1))) >> sh;
}

static u32 tempo_tenths(void)               /* the current tempo x 10, 0 if unreadable */
{
    u8 out[8] = { 0 };
    CORE_TEMPO(CUR_PRESET(), out);
    if (out[0] != 3) return 0;
    return f2t((u32)out[1] | (u32)out[2] << 8 | (u32)out[3] << 16 | (u32)out[4] << 24);
}

static const char *tempo_text(char *b)      /* "120", "118.6" ("---" if unreadable); the shown value kept in last_bpm */
{
    u32 t = tempo_tenths();
    D.last_bpm = t;
    if (!t) return "---";
    char *p = num(b, t / 10);
    if (t % 10) { *p++ = '.'; *p++ = (char)('0' + t % 10); }
    *p = 0;
    return b;
}

static void draw(u32 k);

static u32 bank_n(void)                     /* the bank's entries, 0 without a bank */
{
    u32 n = R32(BANK + 4);
    return R32(BANK) == BANK_MAGIC && n >= 1 && n <= 16 ? n : 0;
}

static const char *sound_name(char *b)      /* the current entry's name (12 chars at most) */
{
    u32 e = BANK_ENTRY(D.sound < bank_n() ? D.sound : 0), i = 0;
    for (; i < 12 && R8(e + i); i++) b[i] = (char)R8(e + i);
    b[i] = 0;
    return b;
}

/* Bank entry i into the engine's slots, each pair as len 0, addr, len (a torn pair is at worst one silent beat);
 * no bank or no such entry: every slot silent. metro_core calls it too (the Sound setting). */
__attribute__((used)) void mm_slots(u32 i)
{
    u32 ok = i < bank_n(), src = BANK_ENTRY(i) + 16;
    for (u32 j = 0; j < 26; j += 2) {
        R32(C_SLOTS + 4 * j + 4) = 0;
        R32(C_SLOTS + 4 * j) = ok ? R32(src + 4 * j) : 0;
        R32(C_SLOTS + 4 * j + 4) = ok ? R32(src + 4 * j + 4) : 0;
    }
    D.sound = i;
    D.sounds++;
}

/* SOUND: the entry d steps on (wrapping), then k9 */
static void sound_step(s32 d)
{
    u32 n = bank_n();
    if (!n) return;
    mm_slots(((D.sound < n ? D.sound : 0) + n + (u32)d) % n);
    D.edits++;
    draw(9);
}

/* Switch k in the mode: its two texts and ring colour (0 off); no line: an unused switch. The texts are made on the
 * caller's stack (b, t): the event side and the tick both draw. */
struct face { const char *line, *text; u32 rgb; };

static struct face face(u32 k, char *b, char *t)
{
    static const char step[4][4] = { "-1", "+1", "-10", "+10" };
    switch (k) {
    case 0: case 1: case 6: case 7: return (struct face){ step[k > 1 ? k - 4 : k], "BPM", BLUE };
    case 4: return (struct face){ "LEVEL", fmt(b, "-", 6 + 6 * (D.level < LEVELS ? D.level : LEVELS - 1), " DB"), PURPLE };
    case 8: return (struct face){ "ACCENT", D.accent_on ? "ON" : "OFF", D.accent_on ? ORANGE : 0 };
    case 9:
        if (bank_n()) return (struct face){ "SOUND", sound_name(b), CYAN };
        return (struct face){ 0, 0, 0 };                       /* no bank: Looper's unused switch (0x280b6210) */
    case 10: return (struct face){ D.run ? "STOP" : "START", "HOLD: EXIT", D.run ? GREEN : RED };   /* press: stop/start; hold: exit */
    }
    fmt(b, "", D.beats, " BEATS");
    if (k == 5) return (struct face){ tempo_text(t), b, 0 };    /* display only */
    return (struct face){ k == 2 ? "BEATS -" : "BEATS +", b, YELLOW };
}

static void draw(u32 k)
{
    /* Off first, as stock's strip draws do: the selected preset's inverse style is held by the unit, not in the strip
     * record. Exit's 0x280b5b38/0x280b6238 pair sets it again on the selected switch (0x280b3970). */
    char b[16], t[16];
    struct face f = face(k, b, t);
    D.shown[k] = f.line ? F_TEXT | F_LINE0 : 0;    /* as it will be: the sender takes all strips at once and sends them one
                                                    * by one, so a tick meanwhile finds nothing to draw again */
    INVERSE(k, 0);
    if (f.line) strip(k, f.line, f.text);
    else TOGGLE40(k);
    ring(k, f.rgb);
}

static int same(u32 at, const char *s)
{
    do if (R8(at++) != (u8)*s) return 0; while (*s++);
    return 1;
}

/* Strip and ring k are still as draw(k) made them. Stock redraws single switches past mm_fsp (a block's bypass from
 * BYPASS, MIDI or the editor: 0x280b510c), and its blank switch only clears the unit's strip: the record keeps our
 * texts. So: what the unit shows (D.shown, from the packets sent), then the record's texts and the ring. */
static int held(u32 k)
{
    char b[16], t[16];
    u32 s = STRIPS + k * STRIP_SIZE, r = RINGS + k * RING_SIZE;
    if (R8(STRIP_DIRTY + k)) return 1;      /* not sent yet: looked at once it is */
    struct face f = face(k, b, t);
    if (D.shown[k] != (f.line ? F_TEXT | F_LINE0 : 0)) return 0;
    if (f.line && !(same(s + LINE0_TEXT, f.line) && same(s + TEXT_AT, f.text))) return 0;
    if (R8(r + 1) != (f.rgb ? 2 : 1)) return 0;
    return !f.rgb || (R32(r + 8) & 0xffffff) == f.rgb;
}

static void draw_all(void)
{
    for (u32 k = 0; k <= 10; k++)
        draw(k);
}

/* f32 bits -> the nearest integer (0 for anything below 0.5 or not a number in 0..2^23) */
static u32 f2u(u32 b)
{
    s32 e = (s32)((b >> 23) & 0xff) - 127;
    if (b >> 31 || e < -1 || e > 22) return 0;
    u32 m = (b & 0x7fffff) | 0x800000;
    u32 sh = (u32)(23 - e);
    return (m + (1u << (sh - 1))) >> sh;
}

static u32 u2f(u32 n)                       /* n > 0 */
{
    u32 e = 31 - (u32)__builtin_clz(n);
    return (e + 127) << 23 | ((n << (23 - e)) & 0x7fffff);
}

static void bpm(s32 d)                      /* the tick's: the BPM keys' steps through the setter */
{
    if (EXT_CLOCK()) return;                /* the tap only sends its event then */
    u8 out[8] = { 0 };
    CORE_TEMPO(CUR_PRESET(), out);
    if (out[0] != 3) return;
    s32 n = (s32)f2u((u32)out[1] | (u32)out[2] << 8 | (u32)out[3] << 16 | (u32)out[4] << 24) + d;
    n = n < 20 ? 20 : n > 240 ? 240 : n;
    u32 s[2] = { 0, 0 };                    /* Tempo Select: u8 tag, u32 at +4 */
    u32 q[2] = { 3, u2f((u32)n) };          /* u8 3, f32 BPM at +4 */
    GET_VALUE(14, s);
    BRACKET(CUR_PRESET(), 1);
    if (s[1] <= 1) SET_GLOBAL(GLOBALS(), 16, q, 3);
    else if (s[1] == 2) SET_GLOBAL(GLOBALS(), 15, q, 3);
    BRACKET(CUR_PRESET(), 0);
    if (R8(FSP_BLINK)) {                    /* as 0x280b6238's tail, which the mode blocks */
        if (D.tap_own) R32(TAP_LAST) = 60000u / (u32)n;   /* the beat light has TAP: the period for its give-back */
        else { TAP_PERIOD(60000u / (u32)n); TAP_RING_ON(); }
    }
    D.bpm_sets++;
}

static void set_on(u32 on)                 /* metro_core's next tick starts or stops the click */
{
    D.run = on;
    if (D.mode) draw(10);
}

static void copy(u32 to, u32 from, u32 n)
{
    for (u32 i = 0; i < n; i++)
        R8(to + i) = R8(from + i);
}

/* All strip and ring records as they are, under the setters' lock */
static void snapshot(void)
{
    LOCK(UI_MUTEX);
    copy((u32)D.strips, STRIPS, sizeof D.strips);
    copy((u32)D.rings, RINGS, sizeof D.rings);
    UNLOCK(UI_MUTEX);
}

/* Ours (0..10) back as they were at entry, byte for byte, then flagged as the setters do: the full-refresh bit 0x40
 * (stock's begin 0x2808a2cc sets it; a second begin keeps only it) and every field bit (the sender clears both after
 * a send, so a snapshot has none). Stock's redraw then writes over what it draws. 11 (TAP) and 12 (EXP) stay stock's:
 * they change during the mode (BPM text, ring period, EXP 1/2). */
static void restore(void)
{
    LOCK(UI_MUTEX);
    for (u32 k = 0; k <= 10; k++) {
        u32 r = STRIPS + k * STRIP_SIZE;
        copy(r, (u32)D.strips + k * STRIP_SIZE, STRIP_SIZE);
        *(volatile u16 *)(r + 2) |= 0x7e;
        R8(STRIP_DIRTY + k) = 1;
        copy(RINGS + k * RING_SIZE, (u32)D.rings + k * RING_SIZE, RING_SIZE);
        R8(RING_DIRTY + k) = 1;
    }
    R8(STRIP_ANY) = 1;
    R8(RING_ANY) = 1;
    UNLOCK(UI_MUTEX);
    SIGNAL(UI_SEM);
}

static void enter(void)
{
    snapshot();
    for (u32 k = 0; k <= 10; k++)           /* a finger resting on a switch: its touch is over for stock, as a press */
        R8(FSP_TOUCH + k) = 0;              /* makes it; else its long hold opens Bypass Assign */
    D.mode = 1;
    D.need = 0;
    if (D.start_open) D.run = 1;            /* (a click that runs is left alone) */
    draw_all();
}

static void leave(void)                     /* as Looper's exit */
{
    D.mode = 0;
    restore();
    SET_MODE(FSP, R8(FSP_MODE));
    REDRAW(FSP);
}

static void accent_out(void)
{
    R32(C_ACCENT) = D.accent_on ? D.beats : 0;
}

static void level_step(s32 d)               /* the shift: 0 loudest .. LEVELS - 1 quietest, wrapping */
{
    u32 l = D.level;
    l = d < 0 ? (l == 0 || l >= LEVELS ? LEVELS - 1 : l - 1) : (l >= LEVELS - 1 ? 0 : l + 1);
    D.level = l;
    R32(C_LEVEL) = l;
    D.edits++;
    draw(4);
}

static void act(u32 k)
{
    D.acts++;
    switch (k) {
    case 0: D.bpm_add -= 1; break;          /* the BPM keys: queued for the tick (mm_tick), which sets the tempo */
    case 1: D.bpm_add += 1; break;
    case 6: D.bpm_add -= 10; break;
    case 7: D.bpm_add += 10; break;
    case 2: case 3:
        if (k == 2 ? D.beats > 2 : D.beats < 12) D.beats += k == 2 ? (u32)-1 : 1;
        accent_out();
        D.edits++;
        draw(2); draw(3); draw(5);
        break;
    case 8: D.accent_on ^= 1; accent_out(); D.edits++; draw(8); break;
    }
}

/* TAP's ring on the click's beats, only while stock shows TAP as the tempo light (the perf view current, the tuner
 * closed, fsPerformView's TAP blink on and stock's blink task running when we take it): the task stopped (TAP_STOP),
 * the ring lit for FLASH frames from each beat the engine starts (its count wraps), the downbeat in tap_accent when
 * tap_acc_on and accent is on, else stock's TAP colour. Anyone else's write to ring 11 is seen against tap_seen: with stock's blink
 * running again (a redraw's or a tap's TAP_PERIOD/TAP_RING_ON) TAP is still the tempo light and ours wins; without it,
 * k11 is something else now and stays stock's. */
static void tap_seen_now(void)
{
    LOCK(UI_MUTEX);
    copy((u32)D.tap_seen, RINGS + 11 * RING_SIZE, RING_SIZE);
    UNLOCK(UI_MUTEX);
}

static int tap_changed(void)
{
    u32 d = 0;
    LOCK(UI_MUTEX);
    for (u32 i = 0; i < RING_SIZE; i++) d |= R8(RINGS + 11 * RING_SIZE + i) ^ ((u8 *)D.tap_seen)[i];
    UNLOCK(UI_MUTEX);
    return d != 0;
}

static void tap_take(void)
{
    LOCK(UI_MUTEX);
    copy((u32)D.tap_rec, RINGS + 11 * RING_SIZE, RING_SIZE);
    UNLOCK(UI_MUTEX);
    TAP_STOP();
    D.tap_own = 1;
    D.tap_lit = 0;
    D.tap_count = ~0u;
    tap_seen_now();
}

/* TAP back to stock while it is the tempo light: its ring record as taken, then 0x280b6238's tail with stock's last
 * period (TAP_PERIOD's full path, its blink task running again). Else nothing: stock's already. */
static void tap_give(void)
{
    D.tap_own = 0;
    D.tap_lit = 0;
    if (!R8(FSP_BLINK) || !R32(TAP_LAST)) return;
    TAP_STOP();
    LOCK(UI_MUTEX);
    copy(RINGS + 11 * RING_SIZE, (u32)D.tap_rec, RING_SIZE);
    R8(RING_DIRTY + 11) = 1;
    R8(RING_ANY) = 1;
    UNLOCK(UI_MUTEX);
    SIGNAL(UI_SEM);
    TAP_PERIOD(R32(TAP_LAST));
    TAP_RING_ON();
}

static void tap_tick(void)
{
    u32 ok = D.enabled && D.tap_beat && D.run && R32(C_ON) && view() && R8(FSP_BLINK);
    if (D.tap_own) {
        if (tap_changed()) {
            if (!R8(TAP_RUNNING)) { D.tap_own = 0; D.tap_lit = 0; D.yields++; return; }   /* k11 is something else */
            TAP_STOP();                                    /* stock blinks TAP at tempo again: ours wins */
            D.tap_lit = 0;
            tap_seen_now();
        }
        if (!ok) { tap_give(); return; }
    } else {
        if (!ok || !R8(TAP_RUNNING)) return;
        tap_take();
    }
    u32 c = R32(C_COUNT), beat = c < D.tap_count, lit = c < FLASH;
    D.tap_count = c;
    if (lit && (beat || !D.tap_lit)) {
        RING_RGB(11, D.tap_acc_on && R32(C_BEAT) == 1 && R32(C_ACCENT) >= 2 ? D.tap_accent : R32(TAP_COLOUR));
        RING_MODE(11, 1);
        D.tap_lit = 1;
        D.flashes++;
        tap_seen_now();
    } else if (!lit && D.tap_lit) {
        RING_MODE(11, 0);
        D.tap_lit = 0;
        tap_seen_now();
    }
}

/* Outside the mode: MK's marker. Once after the enable, a full stock redraw (so the marker shows without waiting for
 * one); then a re-send of MK's strip when the click's on/off no longer matches the marker shown. */
static void mark_tick(void)
{
    if (!view()) return;
    if (!D.booted) { D.booted = 1; REDRAW(FSP); return; }
    if (D.pend && ++D.pend > 50) D.pend = 0;  /* (the sender never took it: try again) */
    if (D.mk_seen && !D.pend && !(D.mk_fields & F_LINE1) && D.shown_on != (D.run ? 1u : 0u)) resend();
}

/* metro_core's Off (or a Footswitch change), in the scan task: the mode closed as EXIT does, TAP given back, MK
 * re-sent as stock drew it (no marker), the filter disabled (it passes everything from now on). */
__attribute__((used, section(".text.entry"))) void mm_off(void)
{
    if (D.mode) leave();
    D.enabled = 0;
    D.run = 0;
    if (D.tap_own) tap_give();
    if (D.mk_seen && !(D.mk_fields & F_LINE1) && view()) resend();
    D.booted = D.mk_seen = D.pend = 0;
    D.shown_on = 2;
}

/* metro_core's On with switch k: every gesture's owner reset, the marker drawn at the next tick */
__attribute__((used, section(".text.entry"))) void mm_on(u32 k)
{
    for (u32 i = 0; i < 16; i++) D.owner[i] = D.touch[i] = 0;
    D.k = k;
    D.mode = D.run = D.need = 0;
    D.booted = D.mk_seen = D.pend = 0;
    D.shown_on = 2;
    D.enabled = 1;
}

static int fired(void)                      /* the held-back press opened the mode */
{
    return D.p_fired == D.p_seq || D.p_hold == D.p_seq;
}

static int pending(void)                    /* MK's press held back, its release not yet seen */
{
    return D.owner[D.k] == 1 && D.p_end != D.p_seq && !fired();
}

/* metro_core's tick (the scan task) */
__attribute__((used, section(".text.entry"))) void mm_tick(void)
{
    if (!D.enabled) return;
    if (!D.mode && pending() && gate() && CLOCK() - D.p_time >= D.hold_us) {
        D.p_fired = D.p_seq;                   /* MK still down at the hold time: the mode */
        D.holds++;
        enter();
    }
    u32 q = D.bpm_add;                         /* the BPM keys' queued steps (read once) */
    if (q != D.bpm_done) { s32 d = (s32)(q - D.bpm_done); D.bpm_done = q; bpm(d); }
    tap_tick();
    if (!D.mode) { mark_tick(); return; }
    if (!gate()) D.need = 1;
    else if (D.need) { D.need = 0; draw_all(); }
    else {
        if (tempo_tenths() != D.last_bpm) draw(5);   /* BPM keys, taps, MIDI: show the new tempo */
        for (u32 k = 0; D.mode && k <= 10; k++)    /* (the mode may end meanwhile) */
            if (!held(k)) draw(k);             /* stock drew over it */
    }
}

/* MK's held-back press to the rest of the chain (not through the filter), from a copy on this stack */
static void replay(void)
{
    u32 e[2] = { D.p_ev[0], D.p_ev[1] };
    D.replaying = 1;
    ((void (*)(void *))D.next)(e);
    D.replaying = 0;
    D.replays++;
}

/* -> 1: swallow the event. from: the post's return address. */
__attribute__((used)) int mm_event(const u8 *ev, u32 from)
{
    D.events++;
    u32 cls = ev[0], code = ev[1];
    if (cls != 1 || !D.enabled || D.replaying) return 0;
    s32 v = *(const s32 *)(ev + 4);
    if (code >= 0x20 && code <= 0x2c) {
        u32 k = code - 0x20;
        if (v == 1) {
            u32 scan = (from & ~1u) >= SCAN_LO && (from & ~1u) < SCAN_HI;
            D.owner[k] = !gate() ? 0 : D.mode ? (k <= 10 ? 2 : 0) : (k == D.k && scan ? 1 : 0);
            if (D.owner[k] == 1) {             /* MK: held back */
                D.p_ev[0] = ((const u32 *)ev)[0];
                D.p_ev[1] = ((const u32 *)ev)[1];
                D.p_time = CLOCK();
                D.p_seq++;
                R8(FSP_TOUCH + k) = 0;         /* its touch is over for stock, as at a press it sees */
                return 1;
            }
        }
        u32 o = D.owner[k];
        if (o == 0) {
            if (D.mode && k <= 10) D.need = 1;      /* stock redrew that strip: put ours back at the next tick */
            return 0;
        }
        if (o == 1) {
            if (D.p_end == D.p_seq || fired()) {   /* the hold's 5 and release: no action */
                if (v == 2) D.p_end = D.p_seq;
                return 1;
            }
            if ((v == 5 || (v == 2 && CLOCK() - D.p_time >= D.hold_us)) && gate() && !D.mode) {
                D.p_hold = D.p_seq;            /* the hold time reached before the tick saw it */
                D.holds++;
                enter();
                if (v == 2) D.p_end = D.p_seq;
                return 1;
            }
            if (v != 2) return 1;              /* (5 with the perf view gone: decided at the release) */
            D.p_end = D.p_seq;                 /* a short press: stock's, from its press */
            D.owner[k] = 0;
            replay();
            return 0;                          /* the release, then stock's 3, pass */
        } else if (D.mode && k == 10) {          /* START/STOP: a press (released before the hold) toggles, a hold exits */
            if (v == 3) set_on(D.run ? 0 : 1);
            else if (v == 5) leave();
        } else if (D.mode && k == 4) {           /* LEVEL: a press one step louder, a hold one step quieter, wrapping */
            if (v == 3) level_step(-1);
            else if (v == 5) level_step(1);
        } else if (D.mode && k == 9) {           /* SOUND: a press the next entry, a hold the one before */
            if (v == 3) sound_step(1);
            else if (v == 5) sound_step(-1);
        } else if (v == 1 && D.mode) {
            act(k);                             /* k5 (the display) has no action */
        }
        return 1;
    }
    if (code >= 0x14 && code <= 0x1f) {
        u32 k = code - 0x14;
        if (v == 5 && D.owner[k] == 1 && D.p_end != D.p_seq) return 1;    /* MK is down: no Bypass Assign, as at a stock press */
        if (v == 1)
            D.touch[k] = gate() && D.mode && k <= 10;
        if (!D.touch[k] && D.mode && k <= 10) D.need = 1;   /* a stock touch from before the mode: ours drawn again */
        return D.touch[k];
    }
    return 0;
}
