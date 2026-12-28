/* Focus View's drawing of the input or output chosen (io_art.py: the drawings, their format and this module's place).
 * m4/focus_emmc.s calls io_draw where it has no stored picture to show, and io_desc for what the selected block is. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define SEL_BLOCK ((u32 (*)(u8 *))0x281043e9u)                          /* the selected block's id; its half */
#define PRESET_OBJ ((void *(*)(void))0x28114a1du)
#define BLOCK_DESC ((int (*)(void *, u32, void *))0x28148ccdu)          /* < 0: cannot be read; the preset id at + 1 */
#define INPUT_OF ((int (*)(void *, u32, u8 *))0x28139a25u)              /* the stock's own picker: which input, < 0 on error */
#define OUTPUT_OF ((int (*)(void *, u32, u8 *))0x28139bb1u)
#define ICON_A (*(volatile u16 *)0x281b899cu)                           /* the title icon's picture id */
#define STATE (*(volatile u32 *)TR_STATE)       /* title_row.s: bit 3 an input / bit 4 an output waits (Browsing), its number in
                                                 * bits 8..12, the title icon's picture id then in bits 16..31 */
#define FADED (*(volatile u8 *)WHEEL_FADED)     /* browse: 1 while something waits there */

#define ROW 800
#define INK 0x6739u
#define SHADOW 18                               /* of 32; DOWN pixels lower and further right */
#define DOWN 3

__asm__(".section .head,\"ax\"\n .syntax unified\n"         /* the module's two entries, at HOME and HOME + 4 */
        ".global io_draw\n .thumb_func\nio_draw: b.w draw_chosen\n"
        ".global io_desc\n .thumb_func\nio_desc: b.w describe\n .text\n");

/* The selected block's description, as BLOCK_DESC gives it, but for row B's own input and output: they are the second half of the
 * split's and the merge's positions, whose description is all the stock has there. Their preset id is as row A's. */
__attribute__((used)) static int describe(void *preset, u32 block, u8 *desc)
{
    int r = BLOCK_DESC(preset, block, desc);
    u8 half = 0;
    u32 n = block % 20;
    SEL_BLOCK(&half);
    if (r >= 0 && half && (n == 10 || n == 19)) {
        desc[1] = n == 19 ? 181 : 147 + block / 20;
        desc[2] = desc[3] = desc[4] = 0;
    }
    return r;
}

/* The choice on show: the one that waits while the title shows it, else the loaded one. -> its place in the table, or -1 */
static int chosen(void)
{
    u32 desc[13], waits = STATE;
    u8 n = 0xff;
    void *preset;
    u32 block = SEL_BLOCK(0), pid;
    for (u32 i = 0; i < 13; i++) ((volatile u32 *)desc)[i] = 0;
    preset = PRESET_OBJ();
    if (describe(preset, block, (u8 *)desc) < 0) return -1;
    pid = desc[0] >> 8 | desc[1] << 24;
    int out = pid == 181;                       /* every output; the inputs of path 1 and 2: */
    if (!out && pid - 147 > 1) return -1;
    if (waits & (out ? 16 : 8) && waits >> 16 == ICON_A && FADED) n = waits >> 8 & 31;
    else if ((out ? OUTPUT_OF : INPUT_OF)(preset, block, &n) < 0) return -1;
    if (n >= (out ? OUTPUTS : INPUTS)) return -1;
    return out ? INPUTS + n : n;
}

/* alpha 0..32 of the ink (its fields already apart) over the pixel */
static inline void over(u16 *px, u32 ink, u32 alpha)
{
    u32 d = (*px | *px << 16) & 0x03e07c1fu;
    d = (d + ((ink - d) * alpha >> 5)) & 0x03e07c1fu;
    *px = d | d >> 16;
}

static void draw(u16 *row, const u8 *p, u32 ink, u32 full)
{
    u32 n;
    ink = (ink | ink << 16) & 0x03e07c1fu;
    while ((n = *p++)) {
        const u8 *from = p;
        do {
            u16 *px = row;
            u32 t;
            p = from;
            while ((t = *p++)) {
                if (t < 0x80) px += t;
                else if (t < 0xc0) {
                    t -= 0x7f;
                    if (full == 32) while (t--) *px++ = ink | ink >> 16;
                    else while (t--) over(px++, ink, full);
                } else {
                    t -= 0xbf;
                    for (u32 i = 0; i < t; i++) over(px++, ink, (p[i >> 1] >> (i & 1) * 4 & 15) * full / 15);
                    p += (t + 1) >> 1;
                }
            }
            row += ROW;
        } while (--n);
    }
}

__attribute__((used)) static void draw_chosen(u16 *frame, u32 centre)
{
    int k = chosen();
    if (k < 0) return;
    const u8 *p = (const u8 *)ART + ((const u32 *)(ART + 32))[((const u8 *)ART)[k]];
    u16 *at = frame + (centre - SIDE / 2) * ROW + (ROW - SIDE) / 2;
    draw(at + DOWN * ROW + DOWN, p, 0, SHADOW);
    draw(at, p, INK, 32);
}
