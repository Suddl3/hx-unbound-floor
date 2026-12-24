#!/usr/bin/env python3
"""The title row of a NAM block (every build): the knob panel's title over the knobs reads "NAM Full", "NAM Lite",
"NAM L16", "NAM L14" or "NAM Pedal" in place of the category word "Amp", and the capture name follows at one x for the
four amp types (the widest of their words + the stock 11 px gap), so a Version step or a type change never moves it. The
Pedal's name follows its word, as the stock places it. Every other block, and every other screen, is as before.

One position-independent Thumb module, m4/title_row.s, assembled with zig's clang as the store modules (nam_store's
assembler); this file writes its `.equ` lines and its two tables (the preset ids and their words) in front.

Hook (stage_main): the title builder 0x280abe2c ends every block's title at one tail, NAM blocks included (they come back
from the IR Single name branch): title 1 (the category word), title 2 (the name, shortened by the stock), then the two
place calls of title 2 at SITE 0x280ac1b8 (`bl 0x280cd34c` after title 1, `bl 0x280cd398` after the half's picture),
then on at BACK 0x280ac1c0. Those 8 bytes become `ldr.w pc, [pc, #0]; .word tr_entry | 1`; the module makes the two
calls, then, for an Amp-category block (12) whose preset id is in WORDS, and only while no long message holds the title
(the stock setters ignore every call then): sets title 1 to the word, places title 2 (amp types: title 1's x + the
widest amp word + GAP, the width measured with title 1's own font; the Pedal: the stock place after its word) and
shortens the name ("..." as the stock does) while its right edge is past RIGHT. It leaves for BACK with r4-r11 and sp
as they were. The stock's own shortening measured the previous title 1, so this one decides the fit.

The window also sets title icon A to the Amp icon (AMP_ICON, every stock amp's) and title 1 to NAM's colour
(tr_colour, NAM_COLOUR). The stock picture paint (STOCK_PAINT) is hooked to tr_draw: the stock paint, then tr_after,
which leaves at once for any widget but icon A, the home view's 32 block frames and the Favorites list's eight icons:
- icon A, while tr_state holds a NAM title with icon A's id: the Amp icon in NAM's colour (each pixel at half the
  icon's brightest or more), or the Pedal's own small drawing (nam_title_art.py);
- a block frame of a NAM block whose capture has no picture in the icon store (fe_hook draws one when it has): the
  frame's 38 x 38 inside becomes its type's drawing in NAM's colour; bypassed (the frame's picture one of the
  stock's bypassed Amp tiles, TILE_PICTURES row AMP_ROW entries 3..5) at the stock tiles' dimming (11 / 29, as Delay 255 -> 99).
- a Favorites row's Amp icon (not greyed) whose favorite is a NAM block: as icon A.
Look A hooks the same paint at run time: stage_look gives the hook back (unhook_e0) and Look A's own hook calls
tr_after (HOME + 8) after the stock paint; Look A's title asks tr_picture (HOME + 4) for a capture's picture and its
model list tr_card (HOME + 12) for the NAM models' cards.

A capture's picture is found by its number alone. tr_shows (HOME + 20) says whether it is the block's: with the capture
store, only when the number holds a capture (or a version) the block plays; the title icon and tile here and the picture
module's tile and Focus View (focus_emmc.s nam_shown) all ask it, so an empty number never shows an old picture.

The home view's handler asks for a paint on a parameter notice only when the preset becomes edited (its call of EDITED at
PARAM_SITE). That call goes to tr_param, which makes it and also answers 1 for the Model of a NAM block while the home view
and its knob panel are on show: the tile and Focus View show the capture's picture, so they are painted again. The Model of
NAM Full's hidden block on path 2 (ENGINE_PID) is the build's own to set (nam_afb.s, when a preset brings another
capture; fullnam_lock.py): its notice does not mark the preset as edited, here or at the app's own call of EDITED while
another view than home is on show (FAN_SITE: tr_edit). That holds only while the engine lock hides the block (Preset Spillover
off, a NAM Full on path 1); otherwise its Model can be turned by hand, and marks the preset.

The module lives in segment 2's unused DSP-program copy at HOME (no room is left in the seg0 cave), checked to hold the
stock bytes before it is written; the boot loader copies it to SDRAM with the rest of segment 2.

    python title_row.py --assemble [--update-symbols]   write m4/title_row.bin and check its .json
    python title_row.py --check                         verify them without changing them
"""
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

M4 = os.path.join(HERE, "m4")
SRC, BIN, SYMS = (os.path.join(M4, "title_row" + x) for x in (".s", ".bin", ".json"))
PREFIXES = ("tr_",)

WORDS = {380: "NAM Lite", 383: "NAM Full", 516: "NAM L16", 572: "NAM L14", 768: "NAM Pedal"}
AMP_IDS = (380, 383, 516, 572)          # one name column for these four (a Version step swaps 380 / 516 / 572)
PEDAL_PID = 768
FULL_PID = 383                          # NAM A2 Full (FN6A_PIDS["full"])
SPILL, PATH1_PID, REC_SIZE = 0x2818F624, 0x284E03E4, 0x54   # Preset Spillover (byte); the core's 16 block records of path 1: preset id
ENGINE_PID = 517                        # NAM Full's hidden block on path 2 (FN6A_PIDS["engine"]): no title, no drawing; its
#                                         picture is the Full's
CAT_AMP = 12
GAP, RIGHT = 11, 800                    # the stock's gap after title 1; the name's right edge (the stock's 789 + 11)

SITE, BACK = 0x280AC1B8, 0x280AC1C0
SITE_STOCK = bytes.fromhex("21f0c8f821f0ecf8")    # bl 0x280cd34c; bl 0x280cd398
BACK_STOCK = bytes.fromhex("9df81030")            # ldrb.w r3, [sp, #0x10] (the title colour's test)
PLACE1, PLACE_HALF = 0x280CD34C, 0x280CD398       # title 2 after title 1 / after the half's picture
SET1, SET2 = 0x280CD274, 0x280CD30C               # title 1 / title 2 text
POS, SIZE, MOVE = 0x2808E1D8, 0x2808E1E8, 0x2808E008   # (out, widget) x, y / (out, widget) width, height / (w, x, y)
TITLE1, TITLE2 = 0x281B8ACC, 0x281B8AFC
MSG_FLAG, MSG_WORD = 0x281B8913, 0x281B97DC       # a long message holds the title: the setters do nothing

ICON_A = 0x281B899C                               # the title's picture widget (+0 its picture id, +0xc x, +0x10 y,
#                                                   +0x14 w, +0x18 h, +0x1c anchor, +0x1d shown)
EDITED = 0x280D5D14                               # (home view, 1): 1 when the preset has just become edited
PARAM_SITE = 0x280D63A0                           # its call for a parameter notice (class 6) in the home view's handler: tr_param's
FAN_SITE = 0x28090308                             # the app's call of EDITED for a notice while another view is on show (r4: the notice)
# The home view's handler at a setting notice (dsp_meter.patches): its branch for an ID it does not answer, its own request
# for a paint of the view, its end
NOTICE_SITE, NOTICE_PAINT, NOTICE_END = 0x280D6362, 0x280D6340, 0x280D6096
PANEL = 0x28185254                                # the layer with the title and the knob panel: +0 1 while shown
STOCK_PAINT = 0x2808E56C                          # the stock picture paint (canvas, clip, widget); 8 bytes replayed
STOCK_PAINT_BYTES = bytes.fromhex("70b5144686b00546")   # push {r4, r5, r6, lr}; mov r4, r2; sub sp, #0x18; mov r5, r0
FB0, FB_SIZE = 0x285A3F50, 0xBB800                # the two frame buffers
HOME_VIEW, FRAMES_LEN = 0x2818C21C, 0x980         # the home view; its 32 block frames from + 0x64, 0x4c apart
BLOCK_DESC = 0x28148CCC                           # (ctx, block id, out 13 words) -> < 0 no block; out + 1 its preset id
AMP_ICON, ICON_SET = 0x175, 0x280CCD78            # the Amp icon (every stock amp's title); title icon A's setter
TILE_PICTURES, AMP_ROW = 0x280D837C, 12           # the stock home view's block-frame pictures, 6 per category (on: plain,
                                                    # selected, other row; then the same bypassed); the Amp row
FAV_ICONS, FAV_FIRST = 0x281893EC, 0x28188F01     # the Favorites list's eight icons, 0x24 apart; its first row's favorite
FAV_STORE, FAV_COUNT, FAV_DESC = 0x280B2DD8, 0x280B20F0, 0x280B21D0   # the favorites; (them) how many; (them, i, out 13 words)
COLOUR1 = 0x280CD290                              # title 1's colour (0xRRGGBB)
NAM_COLOUR = 0x7B63FF                             # NAM's colour (123, 99, 255: Look A's violet), every build
SEL_BLOCK, PRESET_OBJ, PARAM_FN = 0x281043E8, 0x28114A1C, 0x2813AAB8   # the selected block's id; the knob reader
ICONS, ICONS_MAGIC = 0x29A00000, 0x49505848       # the icon store in RAM ("HXPI"), as the chain tiles read it

HOME, HOME_END = 0x28030000, 0x28031000           # segment 2's unused DSP-program copy (FIRMWARE_MAP e2-copy)
HOME_MD5 = "b78c449ce4539e7ed543c7b708246cb7"     # 3.80.0's bytes at HOME..HOME_END (the DSP-program copy)

assert set(AMP_IDS) | {PEDAL_PID} == set(WORDS) and all(len(w) < 16 for w in WORDS.values())


def plays():
    """tr_plays, by tr_ids' order with the Full's engine last: what makes a number's picture a block's (tr_shows). The
    kind - 1 and the layer classes << 2 are the store title's rule (ir_filter.KTAB; the engine plays the Full's); the
    version places << 8 are the Lite classes' own (nam_store.VPLACE_KIND: 1 A2 Lite, 2 Lite 16, 3 Lite 14) and the
    Pedal's, 4. A Full plays no version place."""
    import ir_filter
    out = []
    for pid in list(AMP_IDS) + [PEDAL_PID, FULL_PID]:
        kind, classes = ir_filter.KTAB[pid]
        out.append(kind - 1 | classes << 2 | {1: 0, 2: classes << 1, 3: 1 << 4}[kind] << 8)
    return out


def preamble():
    import settings
    import nam_afb
    import nam_store as NS
    import nam_title_art as art
    eq = dict(ICON_A=ICON_A, STOCK_CONT=STOCK_PAINT + 8, FB0=FB0, FB1=FB0 + FB_SIZE, HOME_VIEW=HOME_VIEW,
              FRAMES_LEN=FRAMES_LEN, BLOCK_DESC=BLOCK_DESC, AMP_ICON=AMP_ICON, ICON_SET=ICON_SET, AMP_OFF=TILE_PICTURES + 24 * AMP_ROW + 12, COLOUR1=COLOUR1,
              NAM_COLOUR=NAM_COLOUR, ART_SIDE=art.SIDE, ART_ROW=art.ROW, PEDAL_TITLE=art.PEDAL, SEL_BLOCK=SEL_BLOCK, PRESET_OBJ=PRESET_OBJ, PARAM_FN=PARAM_FN,
              EDITED=EDITED, PANEL=PANEL, ENGINE_PID=ENGINE_PID, FULL_PID=FULL_PID, SPILL=SPILL,
              PATH1_PID=PATH1_PID, REC_SIZE=REC_SIZE,
              METER_WORD=settings.registry("dsp_meter.blocks").word,
              NOTICE_PAINT=NOTICE_PAINT - HOME, NOTICE_END=NOTICE_END - HOME,
              FAV_ICONS=FAV_ICONS, FAV_FIRST=FAV_FIRST, FAV_STORE=FAV_STORE,
              FAV_COUNT=FAV_COUNT, FAV_DESC=FAV_DESC,
              ICONS=ICONS, ICONS_MAGIC=ICONS_MAGIC,
              CAT_AMP=CAT_AMP, GAP=GAP, RIGHT=RIGHT, BACK=BACK, PLACE1=PLACE1, PLACE_HALF=PLACE_HALF, SET1=SET1,
              SET2=SET2, POS=POS, SIZE=SIZE, MOVE=MOVE, TITLE1=TITLE1, TITLE2=TITLE2, MSG_FLAG=MSG_FLAG,
              MSG_WORD=MSG_WORD, NAMP=len(AMP_IDS), NWORDS=len(WORDS), NPLAYS=len(plays()),
              STORE_SB=NS.SB, STORE_MAGIC=NS.FN6C_MAGIC, T_OFF=NS.TITLE_OFF, T_SHIFT=NS.TITLE_ENTRY.bit_length() - 1,
              T_TAG=NS.TITLE_TAG, T_KSHIFT=NS.TITLE_KIND_SHIFT, T_CSHIFT=NS.TITLE_CLASS_SHIFT, V_OFF=nam_afb.VT - NS.SB,
              V_SCAN=0x180)                                # (the version tables' scan bits, nam_afb.s V_SCAN)
    return "\n".join([".syntax unified", ".thumb", ".text"] + [f".equ {k}, {v:#x}" for k, v in eq.items()]) + "\n"


def tables():
    """The ids (amp types first, then the Pedal) and their words, in the same order; behind the ids the Full's engine
    (tr_shows only) and tr_plays."""
    ids = list(AMP_IDS) + [PEDAL_PID]
    return ("\n.align 2\ntr_magic:\n    .word STORE_MAGIC\ntr_ids:\n" + "".join(f"    .hword {p}\n" for p in ids + [ENGINE_PID]) +
            "tr_plays:\n" + "".join(f"    .hword {p:#x}\n" for p in plays()) +
            "tr_words:\n" + "".join(f'    .asciz "{WORDS[p]}"\n' for p in ids) + ".align 2\n" + art_table())


def art_table():
    """The drawings (nam_title_art.py: m4/title_art.bin), in tr_ids' order then the Pedal's title icon."""
    import nam_title_art as art
    assert [WORDS[p].split()[1] for p in AMP_IDS] == list(art.WORDS), "the drawings' order is tr_ids'"
    b = open(art.BIN, "rb").read()
    assert len(b) == art.MASKS * art.SIDE * art.ROW
    return "tr_art:\n" + "".join("    .byte " + ", ".join(str(x) for x in b[i:i + 16]) + "\n"
                                  for i in range(0, len(b), 16)) + ".align 2\n"


def assemble(*, check=False, update_symbols=False, source=None):
    """(code, symbols). source: the .s text to use instead of the file (mutants): nothing written or compared."""
    import nam_store as NS
    text = source if source is not None else open(SRC, encoding="ascii").read()
    with tempfile.TemporaryDirectory() as d:
        b, code = NS._zig(preamble() + text + tables(), d)
    syms = NS._symbols(b, PREFIXES)
    if source is not None:
        return code, syms
    expected = json.load(open(SYMS)) if os.path.isfile(SYMS) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled title_row symbols differ from the committed map; review before --update-symbols.")
    if check:
        with open(BIN, "rb") as f:
            if f.read() != code:
                raise ValueError("Assembled title_row bytes differ from the committed binary.")
    else:
        with open(BIN, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(SYMS, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def blob(store=True):
    """HOME..HOME_END as the build writes it: the module, then zeros. store: every NAM block's Model is a number of the
    capture store (NAM_STORE_LITE); else it is an IR slot for some, and tr_magic is a word the store never writes, so
    tr_shows keeps every picture."""
    code, syms = load()
    if not store:
        import nam_store as NS
        at = syms["tr_magic"]
        assert struct.unpack_from("<I", code, at)[0] == NS.FN6C_MAGIC
        code = code[:at] + struct.pack("<I", ~NS.FN6C_MAGIC & 0xFFFFFFFF) + code[at + 4:]
    assert (syms["tr_state"], syms["tr_picture_v"], syms["tr_after_v"], syms["tr_card_v"], syms["tr_colour"],
            syms["tr_shows_v"]) == (0, 4, 8, 12, 16, 20), "the head's fixed offsets (Look A and focus_emmc.s name them)"
    assert len(code) <= HOME_END - HOME, f"title row: {len(code)} B, room {HOME_END - HOME}"
    return code + bytes(HOME_END - HOME - len(code))


def paint_patch(va=HOME):
    """{STOCK_PAINT: 8 bytes}: ldr.w pc, [pc, #0]; .word (the module at va)'s tr_draw | 1."""
    assert STOCK_PAINT % 4 == 0
    return {STOCK_PAINT: struct.pack("<HHI", 0xF8DF, 0xF000, (va + load()[1]["tr_draw"]) | 1)}


class Entry0:
    """Entry 0's bytes by load address (rd / wr), for stages that do not load stage_main."""

    def __init__(self, e0):
        self.b, self.segs, off = bytearray(e0), [], 0x34
        for _ in range(struct.unpack_from("<I", self.b, 16)[0]):
            slen, dst, nxt = struct.unpack_from("<3I", self.b, off)
            self.segs.append((off + 12, slen, dst))
            off = nxt

    def fo(self, va, n):
        for p, ln, d in self.segs:
            if d <= va and va + n <= d + ln:
                return p + va - d
        raise ValueError(f"{va:#x} not mapped")

    def rd(self, va, n):
        return bytes(self.b[self.fo(va, n):self.fo(va, n) + n])

    def wr(self, va, data):
        f = self.fo(va, len(data))
        self.b[f:f + len(data)] = data


def unhook_e0(e0):
    """unhook() on Entry 0's bytes -> (the new bytes, the log line)."""
    im = Entry0(e0)
    line = unhook(im)
    return bytes(im.b), line


def unhook(im):
    """Look A hooks the stock picture paint at run time, refusing unless its first 8 bytes are stock, and calls tr_after
    itself after the stock paint: stage_look puts the 8 bytes back first. -> a log line."""
    assert im.rd(STOCK_PAINT, 8) == paint_patch()[STOCK_PAINT], "the stock picture paint is not the title row's hook"
    im.wr(STOCK_PAINT, STOCK_PAINT_BYTES)
    return f"title row: the picture paint {STOCK_PAINT:#x} back to stock for Look A (it calls tr_after itself)"


def site_patch(va=HOME):
    """{SITE: 8 bytes}: ldr.w pc, [pc, #0]; .word (the module at va)'s tr_entry | 1."""
    assert SITE % 4 == 0, "a literal-jump site must be word aligned"
    return {SITE: struct.pack("<HHI", 0xF8DF, 0xF000, (va + load()[1]["tr_entry"]) | 1)}


def bl(at, to):
    """The four bytes of a Thumb bl at `at` to `to`."""
    d = to - at - 4
    assert -(1 << 24) <= d < 1 << 24 and not d & 1, (hex(at), hex(to))
    s = d >> 31 & 1
    return struct.pack("<2H", 0xF000 | s << 10 | d >> 12 & 0x3FF,
                       0xD000 | (~(d >> 23) ^ s) << 13 & 0x2000 | (~(d >> 22) ^ s) << 11 & 0x800 | d >> 1 & 0x7FF)


def notice_patch(va=HOME):
    """{NOTICE_SITE: 4 bytes}: bne.w (the module at va)'s tr_notice (dsp_meter.patches, in its builds)."""
    d = va + load()[1]["tr_notice"] - NOTICE_SITE - 4
    assert -(1 << 20) <= d < 1 << 20 and not d & 1
    s, ne = d >> 31 & 1, 1
    return {NOTICE_SITE: struct.pack("<2H", 0xF000 | s << 10 | ne << 6 | d >> 12 & 0x3F,
                                     0x8000 | (d >> 18 & 1) << 13 | (d >> 19 & 1) << 11 | d >> 1 & 0x7FF)}


def param_patch(va=HOME):
    """{PARAM_SITE, FAN_SITE: 4 bytes}: bl (the module at va)'s tr_param / tr_edit."""
    return {at: bl(at, va + load()[1][to]) for at, to in ((PARAM_SITE, "tr_param"), (FAN_SITE, "tr_edit"))}


def check_stock(im):
    for at in (PARAM_SITE, FAN_SITE):
        assert im.rd(at, 4) == bl(at, EDITED), f"{at:#x} is not the stock call: {im.rd(at, 4).hex()}"
    assert im.rd(SITE, 8) == SITE_STOCK, f"{SITE:#x} is not the stock pair of title 2 place calls: {im.rd(SITE, 8).hex()}"
    assert im.rd(BACK, 4) == BACK_STOCK, f"{BACK:#x} is not stock: {im.rd(BACK, 4).hex()}"


def install(im, store=True):
    """Every build (stage_main, no condition): the module at HOME, once HOME..HOME_END is
    checked to hold the stock DSP-program copy, the window and the picture paint hook (tr_after: a NAM block's title
    icon and chain tile; Look A builds give the hook back, stage_look, and call tr_after themselves). -> a log line."""
    import hashlib
    check_stock(im)
    if hashlib.md5(im.rd(HOME, HOME_END - HOME)).hexdigest() != HOME_MD5:
        raise SystemExit(f"title row: {HOME:#x}..{HOME_END:#x} no longer holds the stock bytes: something else in this "
                         "build is there")
    assert im.rd(STOCK_PAINT, 8) == STOCK_PAINT_BYTES, f"{STOCK_PAINT:#x} is not the stock picture paint"
    im.wr(HOME, blob(store))
    for va, b in {**site_patch(HOME), **paint_patch(HOME), **param_patch(HOME)}.items():
        im.wr(va, b)
    return (f"title row: {len(load()[0])} B at {HOME:#x}; window {SITE:#x} -> tr_entry, "
            f"picture paint {STOCK_PAINT:#x} -> tr_draw, parameter notice {PARAM_SITE:#x} -> tr_param, {FAN_SITE:#x} -> tr_edit")


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"title_row: {len(code)} bytes; {len(syms)} symbols")
    else:
        print(__doc__)
