/* A preset's own metronome values (beats and accent), part 3 of the metronome's module (metronome.py): kept in the preset
 * itself, as one more section at its end. metro_core.c uses them when Per Preset is On; the hooks here work whatever the
 * metronome's settings are, so a preset never loses its values by a save.
 *
 * The section: the map key 13, then a 24-byte string (0xb8), 26 bytes in all, always the last ones of the preset:
 *   0..3 "HXUM"   4 version (1)   5 which values are set (bit 0: beats and accent, bit 1: the Auto marks)
 *   6 beats, 0..10 for 2..12   7 accent, 0 or 1   8..19 the Auto marks   20..22 other values, kept as they are
 *   23 the low byte of the sum of bytes 0..22
 * No value set: a preset without values, saved without the section. A newer version has the same length, mark and sum: it
 * is kept and saved as it is, and not used. Anything else is no section. The preset's table keeps its 12 words; the last
 * two are section 12's place, or the preset's end where there is none: then they move behind the section.
 *
 * The stock firmware builds a preset anew at every save and reads one by its table, so these places are hooked
 * (HOOKS: ldr.w pc, [pc] and the target, over 8 bytes nothing branches into):
 *   0x280fdc60, 0x280fdd3c   the ends of the two builders of a whole preset: the section goes behind stock's last one
 *   0x280fda64               the table's writer, run before and after a builder: the second time the section count, which
 *                            follows the table, is written again, one higher, if the section went in (and only then: a
 *                            save that stops anywhere before is a stock preset with bytes behind it, which no reader minds)
 *   0x28106a60               a whole preset from the computer into the edit buffer: a valid section is taken; without one
 *                            the values stay
 *   0x28106db0, 0x28106e28   a preset loaded from its slot: the values go first, then the file's last 26 bytes are read
 * The build writes them (metronome.preset_hooks), not the boot stub: stock loads the current preset at power-on before that
 * runs, and may save it again at once. mp_commands puts mp_get and mp_put in front of the editor commands 0x18 and 0x19 (read and write one setting) for the number NUMBER: bits 0..7 the value,
 * bits 8..15 the load count, one more with every preset that comes into the edit buffer. A write has the count of the read
 * it is based on: one meant for the preset before is refused.
 *
 * The Auto marks: which NAM blocks choose their capture's version themselves. Three bits for each of the preset's 32 block
 * places, the lowest first: 0 no mark, 1..5 a mark made while the block was the version 0..4 (VERSION_IDS), 6 and 7 never
 * written and read as no mark. A block is on Auto only while it still is that version, so a mark left behind counts for no
 * other model. The place of block b (0x28148ccc's number, 0..39; 20 a path, 10 a row) is 8 * (b / 10) + b % 10 - 1; b % 10
 * of 0 and 9 are inputs, outputs, splits and merges, which have none. With bit 1 of byte 5 clear the 12 bytes mean nothing.
 * mp_mark and mp_mark_set, _clear, _move and _copy are for other modules, called by their address. */
typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;
typedef unsigned short u16;

#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))       /* (any address: this core's plain loads take an unaligned one) */
#define F(addr, type) ((type)((addr) | 1u))
#define USED __attribute__((used))
#define ONCE static __attribute__((noinline))    /* (one copy in the module, whose room is small) */

typedef s32 (*f_write)(u32, const void *, u32);
typedef s32 (*f_seek)(u32, u32, u32);
typedef s32 (*f_read)(u32, void *, u32);
typedef s32 (*f_edited)(u32);
typedef s32 (*f_cmd)(u32, u32);
typedef s32 (*f_reply)(u32, u32, u32, const void *, u32);
typedef s32 (*f_error)(u32, u32, s32);

#define SEEK F(0x281123ec, f_seek)          /* (file, position, 0 from the start) */
#define READ F(0x28112338, f_read)          /* (file, out, n) -> how many, at most to the end of a block */
#define EDITED F(0x28091ec4, f_edited)      /* (1): the preset is marked edited; nothing while one loads */
#define PAINT F(0x2808a060, void (*)(u32, u32)) /* (1, 0): the view is painted; as stock asks after its mark, for the dot */
#define REPLY F(0x280ed960, f_reply)        /* (stream, sequence, 0, result, its length) */
#define REPLY_ERROR F(0x280edac0, f_error)
#define LOADING 0x2818a325u                 /* byte: a preset is loading */
#define FILE_OBJ 0x281ee64cu                /* the preset file being loaded: its file at +0x18, its table read at +0x6c */
#define COMMANDS 0x281c927cu                /* the editor's commands, 20 bytes each: number, +4 check, +8 handler */
#define LIMIT 20480u                        /* stock's buffers for a whole preset */
#define LEN 26u
#define SEC 24u
#define MARK 0x4d555848u                    /* "HXUM" */
#define NEWER 0xffu
#define BEATS_SET 1u                        /* byte 5's bits */
#define MARKS_SET 2u
#define MARKS 8u                            /* the marks' first byte, and how many there are */
#define MARKS_LEN 12u
#define NOWHERE 0xffffffffu
#define VALUES 22u                          /* beats 2..12, accent off / on */

void mp_tail_a(void), mp_tail_b(void), mp_table(void), mp_blob(void), mp_load_a(void), mp_load_b(void);

struct data {
    u8 sec[SEC];                            /* the edit buffer's section; all 0: none */
    u32 value;                              /* 0 none, 1 + 2 * (beats - 2) + accent, NEWER */
    u32 busy;                               /* a preset is coming into the edit buffer */
    u32 loads;                              /* the load count (its low byte is the editor's) */
    struct { u32 table, end, count; } done[4];      /* saves with the section in, their count not yet written */
    u8 reply[12];
};
__attribute__((used, section(".data"))) struct data mp_data = { { 0 }, 0, 0, 0, { { 0, 0, 0 } },
    { 0x82, 0x76, 0xcd, NUMBER >> 8, NUMBER & 0xff, 0x77, 0xcd, 0, 0 } };    /* {0x76: NUMBER, 0x77: the word} */
#define D mp_data

/* The hooks' way in and out. Each runs the instructions its jump covers. */
__asm__(
    ".syntax unified\n.thumb\n.balign 4\n"
    ".thumb_func\nmp_tail_a:\n"             /* r0 = r4 the writer, r5 the table, r2 whether there is a section 12 */
    "  mov r1, r5\n  ldr r3, =0x280fba41\n  blx r3\n"
    "  mov r0, r4\n  mov r1, r5\n  bl mp_append\n"
    "  mov r0, r9\n  ldr pc, =0x280fdc69\n"
    ".thumb_func\nmp_tail_b:\n"
    "  mov r1, r5\n  ldr r3, =0x280fba41\n  blx r3\n"
    "  mov r0, r4\n  mov r1, r5\n  bl mp_append\n"
    "  movs r0, #0\n  ldr pc, =0x280fdd45\n"
    ".thumb_func\nmp_table:\n"              /* (writer, table) */
    "  push {r4, r5, r6, lr}\n  mov r4, r0\n  mov r5, r1\n  bl 1f\n"
    "  mov r0, r4\n  mov r1, r5\n  bl mp_count\n"
    "  movs r0, #0\n  pop {r4, r5, r6, pc}\n"
    "1: push {r4, r5, lr}\n  sub sp, #0xc\n  movs r2, #2\n  movs r3, #0xda\n  ldr pc, =0x280fda6d\n"
    ".thumb_func\nmp_blob:\n"               /* r6 the preset, r5 its length; the caller goes on by r4's sign */
    "  mov r0, r6\n  bl mp_receive\n  mov r4, r0\n  cmp r4, #0\n  ldr pc, =0x28106a69\n"
    ".thumb_func\nmp_load_a:\n"
    "  bl mp_load\n  mov r4, r0\n  cmp r4, #0\n  ldr pc, =0x28106db9\n"
    ".thumb_func\nmp_load_b:\n"
    "  bl mp_load\n  mov r4, r0\n  ldr pc, =0x28106e31\n"
    "  .ltorg\n");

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

/* ---- the section ---- */

ONCE u32 sum(const u8 *s)
{
    u32 n = 0;
    for (u32 i = 0; i < SEC - 1; i++) n += s[i];
    return n & 0xff;
}

ONCE u32 marked(const u8 *s)
{
    return R32(s) == MARK && s[4] && s[SEC - 1] == sum(s);
}

/* The 24 bytes become the edit buffer's (0: none). */
ONCE void take(const u8 *s)
{
    u32 v = 0, m;
    if (s) {
        if (s[4] != 1) v = NEWER;
        else if (!s[5]) s = 0;
        else if (s[5] & BEATS_SET && s[6] <= 10 && s[7] <= 1) v = 1 + 2 * s[6] + s[7];
    }
    m = irq_off();
    for (u32 i = 0; i < SEC; i++) D.sec[i] = s ? s[i] : 0;
    D.value = v;
    irq_restore(m);
}

/* a preset's last 26 bytes -> its section, or 0 */
static const u8 *section_of(const u8 *p)
{
    return p[0] == 13 && p[1] == (0xa0 | SEC) && marked(p + 2) ? p + 2 : 0;
}

/* The edit buffer's section for a change -> 1 (s its copy), 0 refused (a preset is coming in), 2 a newer version's.
 * Interrupts are off. */
ONCE u32 copy(u8 *s)
{
    if (D.busy || R8(LOADING)) return 0;
    if (D.value == NEWER) return 2;
    for (u32 i = 0; i < SEC; i++) s[i] = D.sec[i];
    return 1;
}

/* The changed copy becomes the edit buffer's, interrupts are as before (m), and the preset is marked edited. -> 1 */
ONCE u32 store(u8 *s, u32 m)
{
    *(u32 *)s = MARK;
    s[4] = 1;
    s[SEC - 1] = sum(s);
    take(s);
    irq_restore(m);
    EDITED(1);
    PAINT(1, 0);
    return 1;
}

/* The edit buffer's value := v (0 none .. VALUES), if `count` is still the load count (their low bytes). -> 0 refused, 1 taken (the
 * preset is marked edited if it changed), 2 not the preset's to hold: a newer version's section. */
USED u32 mp_set(u32 v, u32 count)
{
    u8 s[SEC] __attribute__((aligned(4)));
    u32 m, r;
    if (v > VALUES) return 0;
    m = irq_off();                          /* (to the end: no load of another preset falls in between) */
    r = (count ^ D.loads) & 0xff ? 0 : copy(s);
    if (r != 1 || v == D.value) { irq_restore(m); return r; }
    s[5] = v ? s[5] | BEATS_SET : s[5] & ~BEATS_SET;
    s[6] = v ? (v - 1) >> 1 : 0;
    s[7] = v ? (v - 1) & 1 : 0;
    return store(s, m);
}

/* ---- the Auto marks ---- */

static const u16 VERSION_IDS[5] = { 380, 516, 572, 383, 768 };     /* the versions' models (preset ids), places 0..4 */

/* a model's preset id -> its mark, 1..5; 0: no version of a capture */
ONCE u32 mark_of(u32 id)
{
    u32 v = 5;
    while (v && VERSION_IDS[v - 1] != id) v--;
    return v;
}

/* a block's number -> its mark's first bit, counted from byte MARKS; NOWHERE: it has none */
ONCE u32 bit_of(u32 block)
{
    u32 k = block % 10 - 1;
    return block < 40 && k < 8 ? 24 * (block / 10) + 3 * k : NOWHERE;
}

ONCE u32 mark_at(const u8 *s, u32 bit)
{
    return R32(s + MARKS + (bit >> 3)) >> (bit & 7) & 7;
}

/* -> whether that changed it */
ONCE u32 mark_put(u8 *s, u32 bit, u32 v)
{
    u32 d = mark_at(s, bit) ^ v;
    R32(s + MARKS + (bit >> 3)) ^= d << (bit & 7);
    return d;
}

/* The mark at the bit `to` := v, or with v = TAKE the one at `from`; with `move` that one goes. Returns as mp_mark_set. */
#define TAKE 0xffu
ONCE u32 mark_edit(u32 to, u32 v, u32 from, u32 move)
{
    u8 s[SEC] __attribute__((aligned(4)));
    u32 m, r, i, any = 0;
    if (to == NOWHERE || from == NOWHERE) return 0;
    m = irq_off();
    r = copy(s);
    if (r != 1) goto out;
    if (!(s[5] & MARKS_SET)) for (i = 0; i < MARKS_LEN; i++) s[MARKS + i] = 0;
    if (v == TAKE) v = mark_at(s, from);
    i = mark_put(s, to, v);
    if (move && from != to) i |= mark_put(s, from, 0);
    if (!i) goto out;
    for (i = 0; i < MARKS_LEN; i++) any |= s[MARKS + i];
    s[5] = any ? s[5] | MARKS_SET : s[5] & ~MARKS_SET;
    return store(s, m);
out:
    irq_restore(m);
    return r;
}

/* Is this block, now the model `id` (its preset id), on Auto? 1 or 0; 0 too while a preset is coming in. */
USED u32 mp_mark(u32 block, u32 id)
{
    u32 bit = bit_of(block), v = mark_of(id), m, r;
    if (bit == NOWHERE || !v) return 0;
    m = irq_off();
    r = !D.busy && D.value != NEWER && D.sec[5] & MARKS_SET && mark_at(D.sec, bit) == v;
    irq_restore(m);
    return r;
}

/* The block, now the model `id`, on Auto or (on = 0) not. -> 0 refused (a preset is coming in, a block without a place, on
 * for a model that is no version), 1 done (the preset is marked edited if it changed), 2 a newer version's section. */
USED u32 mp_mark_set(u32 block, u32 id, u32 on)
{
    u32 v = on ? mark_of(id) : 0;
    return on && !v ? 0 : mark_edit(bit_of(block), v, 0, 0);
}

/* The block's mark goes, whatever it was made for. */
USED u32 mp_mark_clear(u32 block)
{
    return mark_edit(bit_of(block), 0, 0, 0);
}

/* The block at `from` is now at `to`: its mark with it. Without one, `to` has none either. */
USED u32 mp_mark_move(u32 from, u32 to)
{
    return mark_edit(bit_of(to), TAKE, bit_of(from), 1);
}

/* The block at `from` is now at `to` too. */
USED u32 mp_mark_copy(u32 from, u32 to)
{
    return mark_edit(bit_of(to), TAKE, bit_of(from), 0);
}

/* ---- the hooks' work ---- */

/* The writer w: {a word that counts the bytes so far, the writing function}; t: the 12 words, stock's sections written. */
USED void mp_append(volatile u32 *w, volatile u32 *t)
{
    u8 b[LEN];
    u32 m, at, last, i;
    for (i = 0; i < 4; i++) if (D.done[i].table == (u32)t) D.done[i].table = 0;
    b[0] = 13;
    b[1] = 0xa0 | SEC;
    m = irq_off();
    for (i = 0; i < SEC; i++) b[i + 2] = D.sec[i];
    irq_restore(m);
    if (!marked(b + 2)) return;             /* (none, or this data was never set up: stock's preset) */
    at = R32(w[0]);
    last = t[10];
    if (t[11] != last || last > at || last <= t[0] || at + LEN > LIMIT) return;
    if (((f_write)w[1])(w[0], b, LEN) < 0 || R32(w[0]) != at + LEN) return;
    if (last == at) t[10] = t[11] = at + LEN;
    m = irq_off();
    for (i = 0; i < 4 && D.done[i].table; i++) ;
    if (i < 4) {
        D.done[i].table = (u32)t;
        D.done[i].end = t[10];
        D.done[i].count = 0x80 | (last == at ? 10 : 11);
    }
    irq_restore(m);
}

/* The table is out: the count behind it again, if this is the second time for a save with the section in. */
USED void mp_count(volatile u32 *w, volatile u32 *t)
{
    for (u32 i = 0; i < 4; i++) {
        if (D.done[i].table != (u32)t) continue;
        u8 c = D.done[i].count;
        u32 end = D.done[i].end;
        D.done[i].table = 0;
        if (t[0] && t[10] == end) ((f_write)w[1])(w[0], &c, 1);
        return;
    }
}

/* A preset begins to come in: from here to the end of it no write is taken, and none based on the one before later. */
static void arriving(void)
{
    u32 m = irq_off();
    D.busy = 1;
    D.loads++;
    irq_restore(m);
}

/* Stock's reader of a whole preset from the computer (p, n and its other two), then the section. */
USED s32 mp_receive(const u8 *p, u32 n, u32 table, u32 fn)
{
    const u8 *s;
    arriving();
    s32 r = F(0x280fdeb4, s32 (*)(const u8 *, u32, u32, u32))(p, n, table, fn);
    if (r >= 0 && n > LEN && n <= LIMIT && (s = section_of(p + n - LEN))) take(s);
    D.busy = 0;
    return r;
}

/* Stock's load of the open file, with the values gone before it and read after it. An empty slot has no table read. */
USED s32 mp_load(void)
{
    u8 b[LEN];
    u32 file = FILE_OBJ + 0x18, n, got = 0;
    s32 r, k;
    arriving();
    take(0);
    r = F(0x280fe4e0, s32 (*)(u32))(FILE_OBJ);
    if (r >= 0 && R32(FILE_OBJ + 0x6c) && R8(file + 0x42) && (n = R32(file + 0x30)) > LEN && SEEK(file, n - LEN, 0) >= 0) {
        while (got < LEN && (k = READ(file, b + got, LEN - got)) > 0) got += k;
        if (got == LEN) take(section_of(b));
    }
    D.busy = 0;
    return r;
}

/* ---- the editor's commands ---- */

USED s32 mp_get(u32 stream, u32 q)
{
    u8 *r = D.reply;
    u32 v, m;
    if (R16(q + 0x10) != NUMBER) return F(0x280f3f8c, f_cmd)(stream, q);
    m = irq_off();
    v = (D.loads & 0xff) << 8 | D.value;
    irq_restore(m);
    if (D.busy || R8(LOADING)) return REPLY_ERROR(stream, R16(q + 0xc), -3);
    r[7] = v >> 8;
    r[8] = v;
    return REPLY(stream, R16(q + 0xc), 0, r, 9);
}

USED s32 mp_put(u32 stream, u32 q)
{
    static const u8 nil = 0xc0;
    if (R16(q + 0x10) != NUMBER) return F(0x280f2464, f_cmd)(stream, q);
    u32 v = R32(q + 0x18);
    if (R8(q + 0x14) != 2 || v >> 16 || mp_set(v & 0xff, v >> 8) != 1) return REPLY_ERROR(stream, R16(q + 0xc), -3);
    return REPLY(stream, R16(q + 0xc), 0, &nil, 1);
}

/* Every tick with the app up: ours in the place of stock's handlers, also after they are registered (again) later. */
USED __attribute__((section(".text.entry"))) void mp_commands(void)
{
    if (R32(COMMANDS + 20 * 0x18 + 8) == 0x280f3f8d) R32(COMMANDS + 20 * 0x18 + 8) = (u32)mp_get | 1;
    if (R32(COMMANDS + 20 * 0x19 + 8) == 0x280f2465) R32(COMMANDS + 20 * 0x19 + 8) = (u32)mp_put | 1;
}

/* ---- boot ---- */

