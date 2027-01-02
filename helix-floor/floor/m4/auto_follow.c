/* The Auto marks go with their blocks (auto_follow.py): a module of its own for the builds with the metronome (whose
 * metro_preset.c keeps the marks, in the preset's own section) and the Version knob.
 *
 * The core tells the app of every change with a notice, from inside the operation: its lock is held, the change is made.
 * The app gives it one function for that, the literal 0x28093b4c (read by 0x28093992 alone); here it is af_notice, which
 * does its work first and then goes on to the app's own 0x2808f709 with the same message, whose answer is the operation's.
 * So a mark is right before anybody hears of the change. What calls 0x2808f709 itself (nam_afb.s's own notice) does not
 * come by here. The notices {+0 ctx, +4 code, +8 ..}:
 *   0x0d05  {from, to}     a move or a swap with the neighbour; from == to: refused, nothing moved
 *   0x2705  {40 words}     a row was shifted: the new place of each old one
 *   0x0e05  {block}        cleared
 *   0x0a05, 0x0f05 {block} another block there: a model chosen, a favorite, the editor's, a paste, our own version change
 *   0x0301                 all blocks cleared
 * Then a mark stays only where its own model is. That alone settles a model chosen (another one: the mark goes, the same
 * one: it stays), a move onto a block (the notice is a swap's, but the old place is empty) and a clear of all.
 * While a preset comes in (mp_data's busy, stock's LOADING) nothing is changed here: the section read with it is right.
 *
 * Three things the notices do not say, each at the one call (bl) inside the operation, under the same lock:
 *   0x281396cc              the paste's notice: what 0x0a05 tells of is the copied block, with the mark it had
 *   0x28139510, 0x281395aa  the two copies: the copied block's mark. An empty clipboard pastes as a clear (0x0e05)
 *   0x28138dea              the move: where it fails after it took the block out, it tells nothing
 *
 * Nothing here waits or tells: the marks are changed in place with the interrupts off, not by mp_mark_set and the others,
 * which also mark the preset edited and ask for a paint, and so take the app's locks, which its own task may hold while it
 * waits for the core's. Stock marks the preset edited for each of these notices itself.
 *
 * A version change by the Version knob or the list posts 0x0a05 too: the old mark goes, and mp_mark_set puts the new one
 * after the change. Code that wants a block's mark left alone meanwhile writes the block's number + 1 to the module's first
 * word (auto_follow.OURS), and 0 after it. Nothing in the builds does. */
typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;
typedef unsigned short u16;

#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))       /* (any address: this core's plain loads take an unaligned one) */
#define F(addr, type) ((type)((addr) | 1u))
#define USED __attribute__((used))
#define ONCE static __attribute__((noinline))

#define NOTICE F(0x2808f708, s32 (*)(u32))  /* the app's own: the message into its queue */
#define MODEL F(0x281383bc, s32 (*)(u32, u32, void *))      /* (ctx, block, 9 bytes: +1 its preset id, -1 none) */
#define PASTED F(0x2813b778, s32 (*)(u32, u32, u32))        /* (core, block, 0xff): 0x0a05 */
#define RECORD F(0x2813f9ec, s32 (*)(u32, const u32 *, u32, u32))   /* (core, place, which half, out): a block's record */
#define WORK F(0x28145b0c, s32 (*)(u32, const u32 *, const u32 *))
#define LOADING 0x2818a325u                 /* byte: a preset is loading */

/* metro_preset.c's struct data and its section: the offsets, and what they hold */
#define SEC 24u
#define VALUE 24u
#define BUSY 28u
#define NEWER 0xffu
#define MARK 0x4d555848u
#define MARKS_SET 2u
#define MARKS 8u
#define MARKS_LEN 12u
#define PLACES 32u
#define NOWHERE 0xffu

struct words {
    volatile u32 ours;                      /* the block + 1 whose version the knob is changing; 0 none */
    u32 mp;                                 /* mp_data, written by the build */
    volatile u32 pasting;                   /* the block + 1 a paste is telling of; 0 none (the core's lock) */
    volatile u32 clip;                      /* the copied block's mark, 0 none (the core's lock) */
};
extern struct words af;
__asm__(".syntax unified\n.thumb\n.section .text.entry,\"ax\",%progbits\n.balign 4\n.globl af, entry\nentry:\naf:\n"
        "  .word 0, 0, 0, 0\n  .word af_notice, af_paste, af_copy, af_move\n.text\n"   /* (the sites' targets, kept by this) */
        ".balign 4\n.globl af_move\n.thumb_func\naf_move:\n"     /* (core, from, to: places); r5, r6 their blocks */
        "  push {r6, lr}\n  mov r3, r5\n  bl af_moved\n  pop {r1, pc}\n");

static const u16 VERSION_IDS[5] = { 380, 516, 572, 383, 768 };      /* metro_preset.c's */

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

/* a block's number -> its place 0..31; NOWHERE: it has no mark */
ONCE u32 place_of(u32 block)
{
    u32 k = block % 10 - 1;
    return block < 40 && k < 8 ? 8 * (block / 10) + k : NOWHERE;
}

ONCE u32 get(const u8 *s, u32 place)
{
    u32 bit = 3 * place;
    return place >= PLACES ? 0 : R32(s + MARKS + (bit >> 3)) >> (bit & 7) & 7;
}

ONCE void put(u8 *s, u32 place, u32 v)
{
    u32 bit = 3 * place;
    if (place < PLACES) R32(s + MARKS + (bit >> 3)) ^= (get(s, place) ^ v) << (bit & 7);
}

/* the preset id of a block's model; -1: no block */
ONCE u32 model_of(u32 block)
{
    u8 d[12] __attribute__((aligned(4)));
    return MODEL(0, block, d) < 0 ? 0xffffffffu : R32(d + 1);
}

/* the mark the model at a place makes, 1..5; 0: none, or no version of a capture */
ONCE u32 made_by(u32 place)
{
    u32 id = model_of(place + 2 * (place >> 3) + 1), v = 5;
    while (v && VERSION_IDS[v - 1] != id) v--;
    return v;
}

/* The section now, its marks zeros where it has none -> 1; 0: not ours to change (a preset is coming in, or a newer
 * version's section). Interrupts are off. */
ONCE u32 copy(u32 *s)
{
    if (!af.mp || R32(af.mp + BUSY) || R8(LOADING) || R32(af.mp + VALUE) == NEWER) return 0;
    for (u32 i = 0; i < SEC / 4; i++) s[i] = R32(af.mp + 4 * i);
    if (!(s[1] >> 8 & MARKS_SET)) s[2] = s[3] = s[4] = 0;
    return 1;
}

/* Every mark of n whose place has no block of its own model goes; but for the knob's block. -> whether one is left */
ONCE u32 settle(u8 *n)
{
    u32 i, v, any = 0;
    for (i = 0; i < PLACES; i++) {
        if (!(v = get(n, i))) continue;
        if (place_of(af.ours - 1) != i && made_by(i) != v) put(n, i, 0);
        else any = 1;
    }
    return any;
}

/* n in the place of the section, if that still is s. -> 0: somebody changed it meanwhile */
ONCE u32 commit(const u32 *s, const u32 *n)
{
    u32 c[SEC / 4], i, m = irq_off(), r = copy(c);
    for (i = 0; r && i < SEC / 4; i++) r = c[i] == s[i];
    for (i = 0; r && i < SEC / 4; i++) R32(af.mp + 4 * i) = n[1] >> 8 & 0xff ? n[i] : 0;
    irq_restore(m);
    return r;
}

/* The marks after a change: {code, its blocks a and b, or the 40 words at t}. A change by another task in between (the
 * metronome's values, the knob's mark) starts it again from what is there then. */
ONCE void follow(u32 code, u32 a, u32 b, u32 t)
{
    u32 s[SEC / 4], n[SEC / 4], i, v, m, tries = 4;
    u8 *const o = (u8 *)s, *const w = (u8 *)n;
    do {
        m = irq_off();
        v = copy(s);
        irq_restore(m);
        if (!v || !(s[2] | s[3] | s[4] | (af.pasting ? af.clip : 0))) return;
        for (i = 0; i < SEC / 4; i++) n[i] = s[i];
        if (code == 0x0d05) {
            put(w, b, get(o, a));
            put(w, a, get(o, b));
        } else if (code == 0x2705) {
            n[2] = n[3] = n[4] = 0;
            for (i = 0; i < PLACES; i++)
                if ((v = get(o, i))) put(w, place_of(R32(t + 4 * (i + 2 * (i >> 3) + 1))), v);
        } else if (code == 0x0e05) {
            put(w, a, 0);
        } else if (af.pasting) {
            put(w, a, af.clip);
        }
        v = settle(w);
        if (n[2] == s[2] && n[3] == s[3] && n[4] == s[4]) return;
        n[0] = MARK;
        w[4] = 1;
        w[5] = v ? w[5] | MARKS_SET : w[5] & ~MARKS_SET;
        for (i = v = 0; i < SEC - 1; i++) v += w[i];
        w[SEC - 1] = v;
    } while (!commit(s, n) && --tries);
}

/* The app's function for the core's notices. */
USED s32 af_notice(u32 msg)
{
    u32 code = R16(msg + 4), a = R32(msg + 8), b = R32(msg + 12);
    if (code == 0x0d05 ? a != b : code == 0x2705 || code == 0x0e05 || code == 0x0a05 || code == 0x0f05 || code == 0x0301)
        follow(code, place_of(a), place_of(b), msg + 8);
    return NOTICE(msg);
}

USED s32 af_paste(u32 core, u32 block, u32 half)
{
    s32 r;
    af.pasting = block + 1;
    r = PASTED(core, block, half);
    af.pasting = 0;
    return r;
}

/* place: {6 or 7 a block of a chain, its number: 0..7 row A, 8..15 row B, + 16 path 2} */
USED s32 af_copy(u32 core, const u32 *place, u32 half, u32 out)
{
    u32 s[SEC / 4], v = 0, m;
    s32 r = RECORD(core, place, half, out);
    if (r >= 0 && ((place[0] & 0xff) | 1) == 7) {
        m = irq_off();
        if (copy(s)) v = get((u8 *)s, place[1]);
        irq_restore(m);
        if (v && made_by(place[1]) != v) v = 0;
    }
    af.clip = v;
    return r;
}

/* The move's work (from, to: as af_copy's place). -35 is a refusal, which has its notice. Any other error comes without one,
 * and the block is gone, or at its new place all the same; what was there may still be there. */
USED s32 af_moved(u32 core, const u32 *from, const u32 *to, u32 block, u32 onto)
{
    u32 was = model_of(onto);
    s32 r = WORK(core, from, to);
    if (r < 0 && r != -35 && model_of(block) == 0xffffffffu)
        follow(model_of(onto) != was ? 0x0d05 : 0x0e05, place_of(block), place_of(onto), 0);
    return r;
}
