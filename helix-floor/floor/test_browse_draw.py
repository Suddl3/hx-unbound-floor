"""The waiting highlight of browsing settings (m4/browse_draw.c, faded; m4/look_panel.c built with BROWSE, dashed) in an emulator: the
stock list code and paints run as they are, pictures are compared by pixel.

  python -m pytest test_browse_draw.py      needs HX_FLOOR_HXF (the stock look) and HX_FLOOR_BUILT_HXF (Look A: a BROWSE=0 image
                                            with it), and zig; BROWSE_IMAGE_HXF (a BROWSE=0 build with Look A and the
                                            real gear names, without NAM Full): the tests with everything off;
                                            BROWSE_SHOTS=folder writes a PNG of each state

Text is drawn as a box in its colour, the bold style's wider (the glyphs are not loaded here): where and when a row is drawn, its
style and its colour are the stock's, the letters' shapes are not."""
import functools
import os
import re
import struct

import pytest

import browse
import look_boot as lb
import look_panel as lp
import test_look_panel as tp
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

FB0, FB1 = tp.FB0, tp.FB1
PRESETS, PRESETS_PAINT, PRESETS_SLOT = 0x2818AD84, 0x280D12B8, 0x28175374
NUMBERS, NAMES = 0x2818BA20, 0x2818BDB8             # eight labels, their redraw areas (+0x180) and their list (+0x2c0)
MEASURE, DRAW_TEXT, DIRTY = 0x2808C4D0, 0x2808C760, 0x2808EE28
CLEAR = 0x2808A0E0                                      # makes the next frame black
MUTEX = (0x281567E0, 0x281569F8)
INIT, SET_TEXT, SELECT = 0x2808E43C, 0x2808E390, 0x2808E3F4
FADED, WHITE = 0x999999, 0xFFFFFF

DRAW_ONLY = """#include "browse.h"
__attribute__((section(".head"), used)) const u32 br_head[4] = { BR_MAGIC, PHASE, 0, 0 };
__attribute__((section(".marks"), used)) struct br_marks br_marks = { BR_MAGIC, 0, 0, 0, 0, -1, -1, 0, ~0u, { 0 } };
#include "browse_draw.c"
__attribute__((section(".tail"), used)) u32 br_tail = BR_MAGIC;
"""


def needs(name):
    path = os.environ.get(name)
    if not path:
        pytest.skip(f"set {name}")
    return path


@functools.lru_cache(None)
def segments(name):
    """The image's segments as the app finds them: the reset code moves the blob behind segment 2 away and zeroes its place,
    where the views are."""
    return tuple((at, seg[:lb.BLOB_AT - at] if at == 0x28000000 else seg) for at, seg in tp.segments(needs(name)))


@functools.lru_cache(None)
def module(phase=3):
    """browse_draw.c alone at the module's place, and the drawing hooks' patches."""
    hooks = [h for h in browse.DRAW_HOOKS if h[4] <= phase]
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "draw.c")
        open(src, "w").write(DRAW_ONLY)
        names = ("br_head", "br_marks") + tuple(h[3] for h in hooks)
        code, syms = lb.compile_(src, ["-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin",
                                       "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall",
                                       "-Werror", "-I" + lb.M4, f"-DPHASE={phase}", "-Wl,-e,br_head"], browse.BASE, names,
                                 ld=browse.LD)
    assert syms["br_marks"] == browse.MARKS
    return code, [(site, bytes.fromhex(stock), browse.branch(site, syms[sym], form == "bl"))
                  for site, form, stock, sym, _ in hooks]


@functools.lru_cache(None)
def panel():
    return lp.browsing()


class Screen:
    """One list view: look "stock", "A" (its model list as a list) or "grid"; feature: with the browsing settings' drawing in
    ("panel": Look A's part of it alone)."""

    def __init__(self, look, feature):
        self.look = look
        ours = look != "stock"
        keep = tp.CODE, tp.FAR
        if ours and feature:
            tp.CODE, tp.FAR = panel()
        try:
            f = self.f = tp.Floor(segments("HX_FLOOR_BUILT_HXF" if ours else "HX_FLOOR_HXF"), ours)
        finally:
            tp.CODE, tp.FAR = keep
        mu = self.mu = f.mu
        stock = {a: b for a, b in segments("HX_FLOOR_BUILT_HXF" if ours else "HX_FLOOR_HXF")}[0x28000000]
        for at in (DIRTY,) + tp.RAIL_PAINT:                     # the stock's own again (Floor stubs them)
            mu.mem_write(at, bytes(stock[at - 0x28000000:][:4]))
        for at in MUTEX:
            mu.mem_write(at, bytes.fromhex("7047"))
        mu.hook_add(UC_HOOK_CODE, self.measure, begin=MEASURE, end=MEASURE)
        mu.hook_add(UC_HOOK_CODE, self.draw, begin=DRAW_TEXT, end=DRAW_TEXT)
        if feature is True:
            code, hooks = module()
            mu.mem_write(browse.BASE, code)
            for site, stock, new in hooks:
                assert bytes(mu.mem_read(site, 4)) == stock, hex(site)
                mu.mem_write(site, new)

    def put(self, at, v):
        self.mu.mem_write(at, struct.pack("<I", v & 0xFFFFFFFF))

    def frame(self):
        """The render task's next frame: the two are painted in turn, and each finished one is copied into the other."""
        self.turn = not getattr(self, "turn", False)
        here, other = (FB0, FB1) if self.turn else (FB1, FB0)
        now = self.paint(here)
        self.mu.mem_write(other, now)
        return now

    def back(self, r0=0):
        self.mu.reg_write(UC_ARM_REG_R0, r0)
        self.mu.reg_write(UC_ARM_REG_PC, self.mu.reg_read(UC_ARM_REG_LR))

    @staticmethod
    def size(text, font):
        return (11 if font == 1 else 8) * len(text), 24 if font == 1 else 20

    def text(self, at):
        return bytes(self.mu.mem_read(at, 64)).split(b"\0")[0] if at else b""

    def measure(self, mu, *_):
        out, s, _, font = (mu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        mu.mem_write(out, struct.pack("<2I", *self.size(self.text(s), font & 0xFF)))
        self.back(1)

    def draw(self, mu, *_):
        fb, s, x = (mu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3))
        y, font, colour, anchor = struct.unpack("<4I", mu.mem_read(mu.reg_read(UC_ARM_REG_SP), 16))
        w, h = self.size(self.text(s), font & 0xFF)
        assert anchor & 0xFF == 0
        ink = struct.pack("<H", (colour >> 19 & 31) << 10 | (colour >> 11 & 31) << 5 | colour >> 3 & 31)
        for j in range(h):                                  # a black cell a character, as the stock's, the ink inside
            row = b"".join((ink if 3 <= j < h - 3 and i % (w // len(self.text(s))) >= 2 else bytes(2)) for i in range(w))
            mu.mem_write(fb + 2 * ((y + j) * 800 + x), row)
        self.back(w)


class Lists(Screen):
    """The preset list."""

    def __init__(self, look, feature):
        super().__init__(look, feature)
        mu, f = self.mu, self.f
        mu.mem_write(PRESETS, bytes(0x1360))
        self.put(0x28175370, 1)
        self.put(PRESETS_SLOT, (lp.VA + lp.PRESETS_AT if look == "A" else PRESETS_PAINT) | 1)
        self.put(lp.VA + lp.OLD_PRESETS_AT, PRESETS_PAINT | 1)
        self.n = 0
        for k, (first, x, kind) in enumerate(((NUMBERS, 350, 0), (NAMES, 414, 0))):
            buffers = 0x28F00000 + 0x1000 * k
            mu.mem_write(buffers, struct.pack("<8I", *(buffers + 0x40 + 0x20 * i for i in range(8))))
            mu.mem_write(first + 0x2C0, struct.pack("<5I4B4B5I", 8, 0, x, 25, 39, 0, 0, 0, 0, 2, 1, 0, 0, WHITE, first,
                                                    first + 0x180, buffers, 0x20))
            f.call(INIT, first + 0x2C0)
        if look == "A":
            self.mu.mem_write(lp.VA + lp.OLD_PL_AT, struct.pack("<I", tp.OLD | 1))
            f.call(lp.VA + lp.PL_AT, 0, 1, PRESETS)
        self.highlight(0, 0)

    def highlight(self, number, top=None):
        """The player's highlight, as the stock's list code sets it."""
        top = self.top if top is None else top
        self.top = top
        self.mu.mem_write(PRESETS + 0x59, bytes([number]))
        self.put(PRESETS + 0x5C, top)
        scratch = 0x28F08000
        for i in range(8):
            for first, t in ((NUMBERS, f"{(top + i) // 4 + 1:02d}{'ABCD'[(top + i) % 4]}"), (NAMES, f"Preset {top + i}")):
                self.mu.mem_write(scratch, t.encode() + b"\0")
                self.f.call(SET_TEXT, first + 0x2C0, i, scratch)
        for first in (NUMBERS, NAMES):
            self.f.call(SELECT, first + 0x2C0, number - top)

    def marks(self, faded, loaded, magic=browse.MAGIC):
        self.mu.mem_write(browse.MARKS, struct.pack("<I4B2h", magic, faded, 0, 0, 0, loaded, -1))

    def paint(self, fb=FB0):
        self.f.mu.ctl_flush_tb()
        at = lp.VA + lp.PRESETS_AT if self.look == "A" else PRESETS_PAINT
        self.f.call(at, fb, PRESETS, count=60_000_000)
        return bytes(self.mu.mem_read(fb, 768000))

    def both(self):
        """Painted into both frames, each with every row asked for, as a change reaches the two."""
        out = []
        for fb in (FB0, FB1):
            for first in (NUMBERS, NAMES):
                for i in range(8):
                    self.mu.mem_write(first + 0x180 + 0x28 * i + 0x24, b"\1")
            out.append(self.paint(fb))
        return out

    def style(self, i):
        at = NAMES + 0x30 * i
        return self.mu.mem_read(at + 0x18, 1)[0], self.f.word(at + 0x1C)


def box(look, i):
    return (236 + 282 * (i & 1), 54 + 70 * (i >> 1), 278, 62) if look == "A" else (340, 25 + 39 * i, 300, 30)


def cut(picture, b):
    x, y, w, h = b
    return [picture[2 * ((y + j) * 800 + x):2 * ((y + j) * 800 + x + w)] for j in range(h)]


def shot(name, picture):
    folder = os.environ.get("BROWSE_SHOTS")
    if folder:
        from PIL import Image
        px = struct.unpack("<384000H", picture)
        im = Image.new("RGB", (800, 480))
        im.putdata([tuple((v >> s & 31) * 255 // 31 for s in (10, 5, 0)) for v in px])
        im.save(os.path.join(folder, name + ".png"))


CARD, CHOSEN, EDGE = 2 << 10 | 3 << 5 | 4, 5 << 10 | 3 << 5 | 7, 22 << 10 | 14 << 5 | 28


def dashes(length, corner=9):
    """The places of one side that a dash covers: 12 on, 8 off, one in the middle, the corners open, no stump under 6."""
    out, middle = set(), length // 2 - 6
    for at in range(middle % 20 - 20, length, 20):
        some = set(range(max(at, corner), min(at + 12, length - corner)))
        out |= some if len(some) >= 6 else set()
    return out


@functools.lru_cache(None)
def outline(w, h, corner=9):
    """A waiting card's dashes, 2 wide, and the rest of its border: the gaps. Without the corners."""
    across, down = dashes(w, corner), dashes(h, corner)
    side = [(i, j, i in across) for i in range(corner, w - corner) for j in (0, 1, h - 2, h - 1)]
    side += [(i, j, j in down) for j in range(corner, h - corner) for i in (0, 1, w - 2, w - 1)]
    return frozenset((i, j) for i, j, on in side if on), frozenset((i, j) for i, j, on in side if not on)


def faint(under, over):
    """A dash's colour: BR_STRENGTH percent of the edge's over the ground (browse.h)."""
    with open(os.path.join(lb.M4, "browse.h"), encoding="utf-8") as f:
        part = int(re.search(r"^#define BR_STRENGTH (\d+)$", f.read(), re.M)[1])
    assert part == 60
    return sum(((under >> s & 31) * (100 - part) + (over >> s & 31) * part + 50) // 100 << s for s in (0, 5, 10))


def looks(picture, boxes):
    """Each of Look A's cards by its ground and every pixel of its border (the corners left out): "plain"; "loaded", another ground
    in an unbroken line; "waiting", the plain ground in dashes; or what is wrong with it."""
    out = []
    for x, y, w, h in boxes:
        px = lambda i, j: struct.unpack_from("<H", picture, 2 * ((y + j) * 800 + x + i))[0]     # noqa: B023, E731
        ground = px(w // 2, 2)
        on, off = ({px(*at) for at in part} - {0x7FFF} for part in outline(w, h))   # (a long name's letters lie over it)
        if len(on) != 1:
            out.append(("dashes", sorted(map(hex, on))))
        elif on == off:
            out.append("plain" if on == {ground} == {CARD} else "loaded" if ground not in (0, CARD) and on != {ground} else
                       ("ground", hex(ground), "line", hex(*on)))
        else:
            out.append("waiting" if off == {ground} == {CARD} else ("ground", hex(ground), "gaps", sorted(map(hex, off))))
    return out


def outlined(now, whole, box, plain=None):
    """The waiting card's pixels against the same card drawn as the loaded one: its letters and its shape, on the plain ground,
    and of the border the dashes alone, fainter; the corners' part of it is ground. plain: the card as a plain one,
    for the grid, whose letters have soft edges: it is that and the dashes."""
    _, _, w, h = box
    a, b = (struct.unpack(f"<{w * h}H", p) for p in (now, whole))
    fill, edge, on = b[3 * w + w // 2], b[h // 2 * w], outline(w, h)[0]
    dash = faint(CARD, edge)
    assert CARD not in (fill, edge, dash) and fill != edge
    want = [CARD if c == fill else (dash if (k % w, k // w) in on else CARD) if c == edge else c for k, c in enumerate(b)]
    if plain:
        want = [dash if (k % w, k // w) in on else c for k, c in enumerate(struct.unpack(f"<{w * h}H", plain))]
    off = [(k % w, k // w, hex(m), hex(n)) for k, (m, n) in enumerate(zip(a, want)) if m != n]
    assert not off, (len(off), off[:8])


LOOKS = pytest.mark.parametrize("look", ["stock", "A"])
EVERY_COLOUR = struct.pack("<384000H", *(k * 12347 & 0x7FFF for k in range(384000)))    # in any 32768 pixels in a row


def same_over_every_colour(with_, without):
    """Nothing waits: whatever the frames hold (a drawing's soft edge can have any colour), the paint takes the same pixels
    for an old card's as without the feature."""
    for fb in (FB0, FB1):
        for v in (with_, without):
            v.mu.mem_write(fb, EVERY_COLOUR)
        a, b = (struct.unpack("<384000H", v.paint(fb)) for v in (with_, without))
        off = [(k % 800, k // 800, hex(m), hex(n)) for k, (m, n) in enumerate(zip(a, b)) if m != n]
        assert not off, (len(off), off[:8])


@LOOKS
def test_nothing_waiting_is_the_picture_without_the_feature(look):
    with_, without = Lists(look, True), Lists(look, False)
    for number, top in ((0, 0), (3, 0), (9, 4), (8, 4)):
        for v in (with_, without):
            v.highlight(number, top)
        with_.marks(0, number)
        assert with_.paint() == without.paint(), (number, top)


@LOOKS
def test_nothing_waiting_the_paint_changes_the_same_pixels(look):
    with_, without = Lists(look, True), Lists(look, False)
    for v in (with_, without):
        v.highlight(3, 0)
    with_.marks(0, 3)
    same_over_every_colour(with_, without)
    for v in (with_, without):                              # and again after a wait that ended
        v.highlight(6)
        with_.marks(1, 3)
        v.both()
        with_.marks(0, 6)
        v.both()
    same_over_every_colour(with_, without)


def test_look_a_without_the_module_takes_no_marks():
    with_, without = Lists("A", "panel"), Lists("A", False)
    for v in (with_, without):
        v.highlight(3, 0)
    with_.marks(1, 5, magic=0)
    assert with_.paint() == without.paint()


@LOOKS
def test_waiting_the_loaded_card_stays_and_the_highlight_is_marked(look):
    v = Lists(look, True)
    v.highlight(1, 0)
    v.marks(0, 1)
    before = v.both()[0]
    v.highlight(4, 0)                                       # as now, number 4 would be drawn as number 1 was
    v.marks(0, 4)
    whole = v.both()[0]
    v.marks(1, 1)
    waiting = v.both()
    assert waiting[0] == waiting[1]
    shot(f"presets_{look}_waiting", waiting[0])
    now = waiting[0]
    assert cut(now, box(look, 1)) == cut(before, box(look, 1)), "the loaded preset's row changed"
    for i in (0, 2, 3, 5, 6, 7):
        assert cut(now, box(look, i)) == cut(whole, box(look, i)), i
    a, b = (b"".join(cut(p, box(look, 4))) for p in (now, whole))
    assert v.style(1) == (1, WHITE) and v.style(4) == (1, FADED if look == "stock" else WHITE)
    marked(look, a, b, box(look, 4))
    if look == "A":
        assert looks(now, [box(look, i) for i in range(8)]) == ["waiting" if i == 4 else "loaded" if i == 1 else "plain"
                                                                for i in range(8)]
        assert struct.unpack_from("<H", now, 2 * (54 * 800 + 236 + 282 + 139))[0] == EDGE
        assert struct.unpack_from("<H", now, 2 * ((54 + 140) * 800 + 236 + 139))[0] == faint(CARD, EDGE) != EDGE


@LOOKS
def test_the_wait_ends_and_the_kept_frames_are_as_without_the_feature(look):
    for end in (6, 2):                                      # the waiting one loads; the highlight goes back
        with_, without = Lists(look, True), Lists(look, False)
        for v in (with_, without):
            v.highlight(2, 0)
            with_.marks(0, 2)
            v.both()
            v.highlight(6)
            with_.marks(1, 2)
            v.both()
            v.highlight(end)
        with_.marks(0, end)
        assert with_.both() == without.both(), end
        assert [with_.style(i) for i in range(8)] == [without.style(i) for i in range(8)]


@LOOKS
def test_the_mark_goes_without_a_move(look):
    """The waiting preset loads: only the marks change, and the next paint alone puts the rows right."""
    with_, without = Lists(look, True), Lists(look, False)
    for v in (with_, without):
        v.highlight(6, 0)
    with_.marks(1, 2)
    with_.paint()
    with_.marks(0, 6)
    without.paint()
    with_.paint()
    for i in (2, 6):
        assert cut(with_.paint(), box(look, i)) == cut(without.paint(), box(look, i)), i


@LOOKS
@pytest.mark.parametrize("loaded", [-1, 3, 40])
def test_the_loaded_preset_is_not_among_the_eight(look, loaded):
    v = Lists(look, True)
    v.highlight(3, 0)
    v.marks(0, 3)
    v.both()
    v.highlight(12, 8)                                      # scrolled: row 3 was the loaded one, is now preset 11
    v.marks(1, loaded)
    now = v.both()[0]
    assert [v.style(i)[0] for i in range(8)] == [1 if i == 4 else 2 for i in range(8)]
    plain, mine = (b"".join(cut(now, box(look, i))) for i in (3, 4))
    assert plain != mine
    if look == "A":
        assert struct.pack("<H", 5 << 10 | 3 << 5 | 7) not in {plain[k:k + 2] for k in range(0, len(plain), 2)}


def test_a_frame_a_move_leaves_no_dash_behind():
    """One paint for each change, with the firmware's copy of the finished frame into the other one."""
    with_, without = Lists("A", True), Lists("A", False)
    cards = [box("A", i) for i in range(8)]
    for v in (with_, without):
        v.highlight(2, 0)
        with_.marks(0, 2)
        v.frame()
    for high, top in ((3, 0), (4, 0), (5, 0), (4, 0), (7, 0), (8, 1), (9, 2), (10, 3), (3, 0), (4, 0)):     # scrolled, and back
        for v in (with_, without):
            v.highlight(high, top)
        with_.marks(1, 2)
        without.frame()
        assert looks(with_.frame(), cards) == ["loaded" if i == 2 - top else "waiting" if i == high - top else "plain"
                                               for i in range(8)], (high, top)
    with_.marks(0, 4)                                       # it loads
    assert with_.frame() == without.frame()


# ---- the block picker ---------------------------------------------------------------------------------------------

PICKER, PICKER_PAINT, PICKER_SLOT = 0x28188EB8, 0x280CB84C, 0x2817535C
PICKER_INIT, PICKER_LAYOUT = 0x280CC1BC, 0x280C9ACC
MODELS, FAVORITES, SPLIT, INPUT, OUTPUT = 2, 6, 3, 4, 5         # the view's columns (+0x43)
ROWS_OF = {MODELS: 0x280C9798, FAVORITES: 0x280C992C, SPLIT: 0x280C8DEC, INPUT: 0x280C8EDC, OUTPUT: 0x280C8FD0}
PICTURE_DRAWS = (0x2808E7BC, 0x2808E810, 0x2808E4E0, 0x2808E56C)   # pictures (their files are not loaded here)
GREY = 0x666666
LIST = {MODELS: 0x13FC, FAVORITES: 0x13FC, SPLIT: 0x13FC, INPUT: 0xBD4, OUTPUT: 0xBD4}


class Picker(Screen):
    """The block picker, its lists built and filled by the stock's own code; what that asks the core is answered here."""

    def __init__(self, look, feature, column, path=1):
        super().__init__(look, feature)
        import look_header as lh
        f, mu = self.f, self.mu
        self.column, self.grey = column, set()
        self.list = PICKER + LIST[column]
        if look != "stock":
            mu.mem_write(lh.FONT_VA, lh.font_blob())
            self.put(lp.PACK_AT, lp.word(grid=int(look == "grid")))
        self.put(0x28175358, 1)
        self.put(PICKER_SLOT, (PICKER_PAINT if look == "stock" else lp.VA + lp.MODELS_AT) | 1)
        self.put(lp.VA + lp.OLD_MODELS_AT, PICKER_PAINT | 1)
        for at in PICTURE_DRAWS:
            mu.mem_write(at, bytes.fromhex("7047"))
        r = lambda n: mu.reg_read((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)[n])
        byte = lambda at, v: at and mu.mem_write(at, bytes([v]))
        fits = lambda: byte(f.word(r(4)), r(3) not in self.grey)

        def favorite():
            mu.mem_write(r(2), struct.pack("<3I4BI", 0, 0, 0, 3, 0, 0, 0, r(1)))

        def favorite_name():
            mu.mem_write(r(2), f"Fav {r(1)}".encode() + b"\0")

        for at, answer, act in (
                (0x281043E8, 20 * (path - 1), lambda: byte(r(0), 0)), (0x28114A1C, 0, None), (0x280928A4, 0, None),
                (0x28147AE4, 0, lambda: byte(r(2), 1)), (0x28147B04, 0, lambda: byte(r(3), 1)), (0x28147B34, 0, fits),
                (0x28147B58, 0, lambda: byte(r(2), r(1) not in self.grey)),
                (0x28148FD4, 0, lambda: byte(r(2), r(1) not in self.grey)),
                (0x28091EAC, 0, None), (0x280D1AC4, 1, None), (0x280B2114, 1, None), (0x280B2DD8, 0x28F20000, None),
                (0x280C9374, 0, None), (0x28137AF0, 1, None),         # the category arrows' pictures; a core is there
                (0x280B20F0, 12, None), (0x280B21D0, 0, favorite), (0x280B20FC, 0, favorite_name)):
            mu.hook_add(UC_HOOK_CODE, self.answered, (answer, act), begin=at, end=at)
        self.f.call(PICKER_INIT, PICKER, count=20_000_000)
        mu.mem_write(PICKER + 0x43, bytes([column]))
        mu.mem_write(PICKER + 0x4F, bytes([1 if column == FAVORITES else 3, 0, 0, 0]))
        self.top = self.cursor = 0
        self.highlight(1 if column in (INPUT, OUTPUT) else 0, 0, PICKER_LAYOUT)

    def answered(self, mu, at, size, how):
        if how[1]:
            how[1]()
        self.back(how[0])

    def highlight(self, cursor, top=None, by=None):
        """The player's highlight, as the stock's step routines leave it; its own routine fills the rows."""
        top = self.top if top is None else top
        self.cursor, self.top = cursor, top
        if self.column in (INPUT, OUTPUT):
            self.mu.mem_write(PICKER + 0x4F, bytes([cursor]))
            self.mu.mem_write(PICKER + 0x47, bytes([top]))
        else:
            self.put(PICKER + 0x54, cursor)
            self.mu.mem_write(PICKER + 0x49, bytes([top]))
        self.f.call(by or ROWS_OF[self.column], PICKER, count=20_000_000)

    def leave(self, column):
        self.mu.mem_write(PICKER + 0x43, bytes([column]))
        self.f.call(PICKER_LAYOUT, PICKER, count=20_000_000)

    def marks(self, faded, loaded, magic=browse.MAGIC):
        self.mu.mem_write(browse.MARKS, struct.pack("<I4B2h", magic, 0, faded, 0, 0, -1, loaded))

    def paint(self, fb=FB0):
        self.mu.ctl_flush_tb()
        self.f.call(self.f.word(PICKER_SLOT) & ~1, fb, PICKER, count=800_000_000)
        return bytes(self.mu.mem_read(fb, 768000))

    def both(self):
        out = []
        for fb in (FB0, FB1):
            for surfaces in (0xA94, 0xEDC, 0x12BC):
                for i in range(8):
                    self.mu.mem_write(PICKER + surfaces + 0x28 * i + 0x24, b"\1")
            for line in (0x94, 0xBC):                           # the lines between the columns
                self.mu.mem_write(PICKER + line + 0x24, b"\1")
            out.append(self.paint(fb))
        return out

    def fresh(self):
        """The same from black frames."""
        self.mu.mem_write(FB0, bytes(FB1 - FB0 + 768000))
        return self.both()

    def style(self, i):
        at = self.f.word(self.list + 0x20) + 0x30 * i
        return self.mu.mem_read(at + 0x18, 1)[0], self.f.word(at + 0x1C)

    def name(self, i):
        return self.text(self.f.word(self.f.word(self.list + 0x20) + 0x30 * i))

    def box(self, i):
        if self.look == "grid" and self.column in (MODELS, FAVORITES):
            return 198 + 150 * (i & 3), 58 + 138 * (i >> 2), 146, 134
        left = self.column in (INPUT, OUTPUT)
        if self.look == "A":
            return 4 if left else 472, 22 + 39 * i, 240 if left else 324, 36
        return 48 if left else 480, 22 + 39 * i, 190 if left else 310, 36

    def rows(self):
        return 4 if self.column == SPLIT else 8


COLUMNS = pytest.mark.parametrize("column", [MODELS, FAVORITES, SPLIT, INPUT, OUTPUT],
                                  ids=["models", "favorites", "split", "input", "output"])
PICKERS = pytest.mark.parametrize("look", ["stock", "A", "grid"])


def places(column):
    """Cursor and first row shown, the first two in one view."""
    return ((1, 0), (3, 0)) if column == SPLIT else ((2, 1), (5, 1), (9, 4)) if column == OUTPUT else ((2, 1), (5, 1), (9, 5))


@PICKERS
@COLUMNS
def test_picker_nothing_waiting_is_the_picture_without_the_feature(look, column):
    with_, without = Picker(look, True, column), Picker(look, False, column)
    for cursor, top in places(column):
        for v in (with_, without):
            v.highlight(cursor, top)
        with_.marks(0, cursor)
        assert with_.paint() == without.paint(), (cursor, top)
        assert with_.paint(FB1) == without.paint(FB1), (cursor, top)


@PICKERS
@COLUMNS
def test_picker_nothing_waiting_the_paint_changes_the_same_pixels(look, column):
    with_, without = Picker(look, True, column), Picker(look, False, column)
    (loaded, top), (high, _) = places(column)[:2]
    for v in (with_, without):
        v.highlight(loaded, top)
    with_.marks(0, loaded)
    same_over_every_colour(with_, without)
    for v in (with_, without):                              # and again after a wait that ended
        v.highlight(high)
        with_.marks(1, loaded)
        v.both()
        with_.marks(0, high)
        v.both()
    same_over_every_colour(with_, without)


@pytest.mark.parametrize("look", ["A", "grid"])
@COLUMNS
def test_picker_look_a_without_the_module_takes_no_marks(look, column):
    with_, without = Picker(look, "panel", column), Picker(look, False, column)
    for v in (with_, without):
        v.highlight(3, 0)
    with_.marks(1, 1, magic=0)
    assert with_.paint() == without.paint()


def marked(look, now, whole, box, plain=None):
    """The waiting row's pixels against the same row drawn whole: in the stock look the same shape in grey, in Look A outlined."""
    if look != "stock":
        return outlined(now, whole, box, plain if look == "grid" else None)
    px = [struct.unpack(f"<{len(p) // 2}H", p) for p in (now, whole)]
    assert px[0] != px[1] and set(px[0]) == {0, 19 << 10 | 19 << 5 | 19}
    assert [c != 0 for c in px[0]] == [c != 0 for c in px[1]], "not the bold row's shape"


def kept(look, pictures):
    """Kept frames as they are compared. Look A's list leaves an edge's few pixels in the corners of a card that was the
    chosen one, with the feature and without, and draws a card anew only when its colour changes, so the black boxes of
    this test's letters stay on the others: the corners are left out, and black inside a card is the card."""
    if look != "A":
        return pictures
    out = []
    for p in pictures:
        p = bytearray(p)
        for x, w in ((4, 240), (472, 324)):
            for y in range(22, 22 + 39 * 8, 39):
                fill = bytes(p[2 * ((y + 2) * 800 + x + w // 2):][:2])
                for j in range(36):
                    at = 2 * ((y + j) * 800 + x)
                    if j < 9 or j >= 27:
                        p[at:at + 18] = p[at + 2 * w - 18:at + 2 * w] = bytes(18)
                    for k in range(at + 18, at + 2 * w - 18, 2):
                        if p[k:k + 2] == b"\0\0":
                            p[k:k + 2] = fill
        out.append(bytes(p))
    return out


def is_strips(look, column):
    return look == "grid" and column in (SPLIT, INPUT, OUTPUT)


@PICKERS
@COLUMNS
def test_picker_waiting_the_loaded_row_stays_and_the_highlight_is_marked(look, column):
    if is_strips(look, column):
        pytest.skip("the strips show one choice: their own test")
    v = Picker(look, True, column)
    (loaded, top), (high, _) = places(column)[:2]
    here, there = loaded - top, high - top
    v.highlight(loaded, top)
    v.marks(0, loaded)
    before = v.both()[0]
    v.highlight(high)
    v.marks(0, high)
    whole = v.both()[0]
    v.marks(1, loaded)
    waiting = v.both()
    assert waiting[0] == waiting[1]
    now = waiting[0]
    shot(f"picker_{look}_{column}_waiting", now)
    assert cut(now, v.box(here)) == cut(before, v.box(here)), "the loaded row changed"
    for i in set(range(v.rows())) - {here, there}:
        assert cut(now, v.box(i)) == cut(whole, v.box(i)), i
    marked(look, *(b"".join(cut(p, v.box(there))) for p in (now, whole)), v.box(there), b"".join(cut(before, v.box(there))))
    if look != "stock":
        edges = [struct.unpack_from("<H", now, 2 * ((y + h // 2) * 800 + x))[0] for x, y, w, h in (v.box(here), v.box(there))]
        assert column in (INPUT, OUTPUT) or faint(CARD, edges[0]) == edges[1], "the two borders' colour"     # (each in its own there)
    assert v.style(here) == (1, WHITE) and v.style(there) == (1, FADED if look == "stock" else WHITE)
    x, y, w, h = v.box(there)                                   # and nothing else on the screen
    x0, y0, w0, h0 = v.box(here)
    for j in range(480):
        for i, (a, b) in enumerate(zip(*(struct.unpack("<800H", p[1600 * j:1600 * (j + 1)]) for p in (now, whole)))):
            assert a == b or (x <= i < x + w and y <= j < y + h) or (x0 <= i < x0 + w0 and y0 <= j < y0 + h0), (i, j)


@PICKERS
@COLUMNS
def test_picker_the_wait_ends_and_the_kept_frames_are_as_without_the_feature(look, column):
    (loaded, top), (high, _) = places(column)[:2]
    for end in (high, loaded):                                  # the waiting one loads; the highlight goes back
        with_, without = Picker(look, True, column), Picker(look, False, column)
        for v in (with_, without):
            v.highlight(loaded, top)
            with_.marks(0, loaded)
            v.both()
            v.highlight(high)
            with_.marks(1, loaded)
            v.both()
            v.highlight(end)
        with_.marks(0, end)
        assert kept(look, with_.both()) == kept(look, without.both()), end
        assert [with_.style(i) for i in range(8)] == [without.style(i) for i in range(8)]


def test_picker_a_nam_row_is_violet_in_the_list(monkeypatch):
    """Look A's list view (its NAM builds' parts): the loaded row's card and edge, and the highlighted one's dashes, in NAM's
    colour in Amp > NAM, in the category's in every other list; no dash stays where the highlight was."""
    parts = tuple(open(p, "rb").read() for p in lp.variant_paths("nam_note_violet" + lp.BROWSE_SUFFIX)[:2])
    monkeypatch.setitem(globals(), "panel", lambda: parts)
    c5 = lambda r, g, b: r << 10 | g << 5 | b
    violet, red = (c5(3, 3, 7), c5(15, 12, 31) ^ 1), (c5(6, 1, 2), c5(31, 0, 0) ^ 1)
    for category, kind, (ground, edge) in ((12, 2, violet), (12, 0, red), (12, 1, red), (11, 2, red)):
        v = Picker("A", True, MODELS)
        v.mu.mem_write(PICKER + 0x4F, bytes([category, 0, kind, 0]))
        cards = [v.box(i) for i in range(8)]
        for i in range(8):                                      # the categories' own column: Amp's red, one chosen
            v.put(0x281897CC + 0x30 * i + 0x1C, 0xFF0000)
            v.mu.mem_write(0x281897CC + 0x30 * i + 0x18, bytes([1 if i == 3 else 3]))
        look = lambda now, i: tuple(struct.unpack_from("<H", now, 2 * (y * 800 + x))[0]
                                    for x, y in ((cards[i][0] + 300, cards[i][1] + 18), (cards[i][0], cards[i][1] + 18)))
        v.highlight(1, 0)
        v.marks(0, 1)
        assert look(v.frame(), 1) == (ground, edge), (category, kind)
        for high in (2, 0, 2):
            v.highlight(high)
            v.marks(1, 1)
            now = v.frame()
            assert look(now, 1) == (ground, edge) and look(now, high) == (CARD, faint(CARD, edge)), (category, kind, high)
            assert {look(now, i) for i in set(range(8)) - {1, high}} <= {(CARD, CARD), (0, 0)}, (category, kind, high)
        v.marks(0, 2)
        now = v.frame()
        assert look(now, 2) == (ground, edge) and look(now, 1) == (CARD, CARD), (category, kind)


@pytest.mark.parametrize("look", ["A", "grid"])
@COLUMNS
def test_picker_a_frame_a_move_leaves_no_dash_behind(look, column):
    """One paint for each change, with the firmware's copy of the finished frame into the other one."""
    (loaded, top), (high, _) = places(column)[:2]
    steps = [(high, top), (high - 1, top), (high, top)] + ([(places(column)[2])] if column != SPLIT else []) + [(high, top)]
    for end in (high, loaded):
        with_, without = Picker(look, True, column), Picker(look, False, column)
        cards = [with_.box(i) for i in range(with_.rows())]
        for v in (with_, without):
            v.highlight(loaded, top)
            with_.marks(0, loaded)
            v.frame()
        for cursor, at in steps:
            for v in (with_, without):
                v.highlight(cursor, at)
            with_.marks(int(cursor != loaded), loaded)
            now = with_.frame()
            without.frame()
            if not is_strips(look, column):
                none = ["none" if column in (INPUT, OUTPUT) else "plain"]      # on the left a plain row has no card
                assert [none[0] if k == ("ground", "0x0", "line", "0x0") else k for k in looks(now, cards)] == \
                    ["loaded" if i == loaded - at else "waiting" if i == cursor - at else none[0] for i in range(len(cards))], (cursor, at)
        for v in (with_, without):
            v.highlight(end)
        with_.marks(0, end)                                 # the waiting one loads; the highlight goes back
        assert kept(look, [with_.frame()]) == kept(look, [without.frame()]), end


@pytest.mark.parametrize("feature", [True, False], ids=["waiting", "plain"])
@COLUMNS
def test_picker_no_letter_stays_on_its_black_box(column, feature):
    """Look A's list view: the stock writes every row again at each step of the highlight, a black box behind each letter. No
    card keeps one, whichever way the highlight goes and with nothing changed at the next paint."""
    (loaded, top), (high, _) = places(column)[:2]
    v = Picker("A", feature, column)
    left = column in (INPUT, OUTPUT)                            # there only the loaded and the highlighted row have a card
    black = {}
    for step, cursor in enumerate((loaded, high, high - 1, high, loaded, loaded)):
        v.highlight(cursor, top)
        if feature:
            v.marks(int(cursor != loaded), loaded)
        now = struct.unpack("<384000H", v.frame())
        for i in range(v.rows()):
            if left and i + top not in ((loaded, cursor) if feature else (cursor,)):
                continue
            x, y, w, h = v.box(i)
            n = sum(now[(y + j) * 800 + x + 12:(y + j) * 800 + x + w - 12].count(0) for j in range(3, h - 3))
            if n:
                black[step, i] = n
    assert not black, f"(step, row): black pixels {black}"


@pytest.mark.parametrize("feature", [True, False], ids=["waiting", "plain"])
@COLUMNS
def test_picker_a_row_the_highlight_left_is_as_painted_afresh(column, feature):
    """Look A's list view: no part of the chosen card's edge stays, its round corners included."""
    (loaded, top), (high, _) = places(column)[:2]

    def at(v, cursor):
        v.highlight(cursor, top)
        if feature:
            v.marks(int(cursor != loaded), loaded)
        for i in range(8):
            v.put(0x281897CC + 0x30 * i + 0x1C, 0xFF0000)       # Amp's colour
        return v

    def cards(v, picture):
        for i in range(v.rows()):
            x, y, w, h = v.box(i)
            yield [picture[2 * ((y + j) * 800 + x):2 * ((y + j) * 800 + x + w)] for j in range(h)]
    v = Picker("A", feature, column)
    at(v, loaded).frame()
    for cursor in (high, high - 1, high, loaded):
        now, fresh = at(v, cursor).frame(), at(Picker("A", feature, column), cursor).fresh()[0]
        assert [i for i, (a, b) in enumerate(zip(cards(v, now), cards(v, fresh))) if a != b] == [], cursor


def a_letter():
    """Where the grid's cards draw a letter of a name: after the card and its dashes."""
    assert lp.compiled(lp.browsing_defs(), lp.prebuilt_tables(), symbols=("glyph",), debug=True) == panel()
    return lp.LAST_SYMBOLS["glyph"]


@pytest.mark.parametrize("look", ["A", "grid"])
def test_picker_a_highlight_that_moves_during_the_paint_leaves_no_dash_behind(look):
    """The keys' task can move it while its card is being drawn."""
    v = Picker(look, True, MODELS)
    cards = [v.box(i) for i in range(8)]
    v.highlight(1, 0)
    v.marks(0, 1)
    v.frame()
    v.highlight(3)
    v.marks(1, 1)
    x, y, w, _ = v.box(3)
    edge = struct.unpack("<H", v.mu.mem_read(FB0 + 2 * ((v.box(1)[1] + 18) * 800 + v.box(1)[0]), 2))[0]
    at, moved = FB1 + 2 * (y * 800 + x + w // 2), []

    def move(now):
        if faint(CARD, edge) in now and not moved:
            moved.append(at)
            v.put(v.list + 4, 4)
    if look == "grid":              # at the name's first letter: a hook on the writes makes the emulator skip a return there
        letter = a_letter()
        hook = v.mu.hook_add(UC_HOOK_CODE, lambda mu, *_: move(struct.unpack("<2H", mu.mem_read(at, 4))), begin=letter, end=letter)
        v.mu.ctl_flush_tb()
    else:
        hook = v.mu.hook_add(UC_HOOK_MEM_WRITE, lambda mu, access, to, size, value, _: move([value & 0xFFFF]), begin=at, end=at + 3)
    v.frame()
    v.mu.hook_del(hook)
    assert moved
    v.highlight(4)
    assert looks(v.frame(), cards) == ["loaded" if i == 1 else "waiting" if i == 4 else "plain" for i in range(8)]


@PICKERS
@COLUMNS
def test_picker_the_mark_goes_without_a_move(look, column):
    """The waiting one loads: only the marks change, and the next paint alone puts the rows right."""
    (loaded, top), (high, _) = places(column)[:2]
    with_, without = Picker(look, True, column), Picker(look, False, column)
    for v in (with_, without):
        v.highlight(high, top)
        v.paint()
    with_.marks(1, loaded)
    with_.paint()
    with_.marks(0, high)
    with_.paint()
    without.paint()
    assert kept(look, [with_.paint()]) == kept(look, [without.paint()])


@PICKERS
@pytest.mark.parametrize("column", [MODELS, FAVORITES])
def test_picker_left_while_waiting_the_column_is_as_the_stock_has_it(look, column):
    """Left to the categories with a model waiting, and back: no row keeps our style."""
    with_, without = Picker(look, True, column), Picker(look, False, column)
    for v in (with_, without):
        v.highlight(2, 1)
        with_.marks(0, 2)
        v.both()
        v.highlight(5)
        with_.marks(1, 2)
        v.both()
        v.leave(0)
        with_.marks(0, 2)
        assert with_.f.word(with_.list) == 8
        v.both()
        assert v.both()
    assert with_.paint() == without.paint()
    for v in (with_, without):
        v.leave(column)
        with_.marks(0, 5)
    assert with_.both() == without.both()
    assert [with_.style(i) for i in range(8)] == [without.style(i) for i in range(8)]


@PICKERS
@pytest.mark.parametrize("column", [MODELS, FAVORITES, INPUT, OUTPUT])
@pytest.mark.parametrize("loaded", [-1, 1, 40])
def test_picker_the_loaded_one_is_not_among_the_eight(look, column, loaded):
    v = Picker(look, True, column)
    v.highlight(7, 4)
    v.marks(1, loaded)
    v.both()
    assert [v.style(i)[0] for i in range(8)] == [1 if i == 3 else 3 for i in range(8)]
    if not is_strips(look, column):
        now = v.fresh()[0]
        v.marks(0, 7)
        whole = v.fresh()[0]
        v.highlight(6)
        v.marks(0, 6)
        marked(look, *(b"".join(cut(p, v.box(3))) for p in (now, whole)), v.box(3), b"".join(cut(v.fresh()[0], v.box(3))))
        for i in set(range(8)) - {3}:
            assert cut(now, v.box(i)) == cut(whole, v.box(i)), i


@PICKERS
@pytest.mark.parametrize("column", [MODELS, FAVORITES, INPUT])
def test_picker_unavailable_rows_keep_their_grey(look, column):
    v = Picker(look, True, column)
    v.grey = {2, 3, 6}
    v.highlight(5, 1)
    v.marks(0, 5)
    whole = v.fresh()[0]
    v.marks(1, 2)                                               # the loaded one has no room itself any more
    now = v.fresh()[0]
    styles = [v.style(i) for i in range(8)]
    high = FADED if look == "stock" else WHITE
    assert styles == [(3, WHITE), (1, GREY), (3, GREY), (3, WHITE), (1, high), (3, GREY), (3, WHITE), (3, WHITE)]
    if not is_strips(look, column):
        for i in (0, 2, 3, 5, 6, 7):
            assert cut(now, v.box(i)) == cut(whole, v.box(i)), i
    v.grey |= {5}                                               # the highlighted one lost its room while it waited
    v.highlight(5)
    v.both()
    assert v.style(4) == (1, GREY)


@PICKERS
def test_picker_outputs_of_path_2_leave_rows_out(look):
    """Path 2 has no path outputs: the loaded one's row isn't its number from the first shown."""
    v = Picker(look, True, OUTPUT, path=2)
    v.highlight(6, 1)
    shown = [v.name(i) for i in range(8)]
    v.highlight(9)
    row = [v.style(i)[0] for i in range(8)].index(1)
    v.highlight(6)
    v.marks(1, 9)
    v.both()
    assert [v.style(i)[0] for i in range(8)].count(1) == 2 and v.style(row)[0] == 1, shown
    for number in (2, 3, 4):                                    # never offered there
        v.marks(1, number)
        v.both()
        assert [v.style(i)[0] for i in range(8)].count(1) == 1


@pytest.mark.parametrize("column", [SPLIT, INPUT, OUTPUT], ids=["split", "input", "output"])
def test_picker_the_strip_shows_the_highlight_marked(column):
    """Look A's grid shows a split's, an input's or an output's type as one strip: the highlighted one, its box in
    dashes and its drawing dimmed while it waits; the loaded one beside it stands out. The knobs' strips stay."""
    v = Picker("grid", True, column)
    high = 2
    v.highlight(high, 0 if column == SPLIT else 1)
    v.marks(0, high)
    whole = v.both()[0]
    pictures = {}
    for loaded in (1, 3):
        v.marks(1, loaded)
        waiting = v.both()
        assert waiting[0] == waiting[1]
        now = pictures[loaded] = waiting[0]
        shot(f"picker_strip_{column}_waiting_{loaded}", now)
        box = 3 + 6, 160, 112, 196
        mine, full = (struct.unpack(f"<{112 * 196}H", b"".join(cut(p, box))) for p in (now, whole))
        on, off = outline(112, 196, 8)
        dark = 1 << 10 | 1 << 5 | 2
        assert {mine[j * 112 + i] for i, j in on} == {faint(dark, EDGE)} and {mine[j * 112 + i] for i, j in off} == {dark}
        assert mine.count(faint(dark, EDGE)) == len(on) and EDGE not in mine, "the corners are open"
        assert 14 << 10 | 10 << 5 | 18 in mine, "the drawing"
        assert all(a >> s & 31 <= b >> s & 31 for a, b in zip(mine, full) for s in (10, 5, 0))
        assert cut(now, (134, 60, 666, 420)) == cut(whole, (134, 60, 666, 420)), "a knob's strip changed"
        assert cut(now, (0, 0, 800, 60)) == cut(whole, (0, 0, 800, 60))
    above, below = (3, 125, 124, 34), (3, 360, 124, 32)
    assert cut(pictures[1], above) != cut(whole, above) and cut(pictures[1], below) == cut(whole, below)
    assert cut(pictures[3], below) != cut(whole, below) and cut(pictures[3], above) == cut(whole, above)
    v.marks(0, high)
    assert v.both()[0] == whole


def test_a_build_with_presets_only_leaves_the_picker_alone():
    code, hooks = module(1)
    assert [site for site, _, _ in hooks] == [0x280D12CC] and len(code) < len(module()[0])


def test_the_panel_without_the_feature_is_the_prebuilt_one():
    """Compiled without BROWSE from the prebuilt drawings and font, the screen module is the committed one."""
    assert lp.compiled((), lp.prebuilt_tables()) == (tp.CODE, tp.FAR)


def test_the_panel_with_the_feature_fits():
    code, far = panel()
    assert len(code) <= lp.CODE_LIMIT and len(far) <= lp.FAR_LIMIT
    assert open(lp.BIN, "rb").read() == tp.CODE and open(lp.FAR_BIN, "rb").read() == tp.FAR


def test_the_look_a_stage_takes_the_panel_with_the_feature():
    import json
    import stage_look as sl
    man = json.load(open(sl.MANIFEST))
    assert man["sources"] == sl.sources_md5(), "m4/look_a.json's source MD5s"
    dm, boot = next(iter(man["boot"].items()))
    p = sl.prebuilt(int(dm, 16), {k: int(v, 16) for k, v in boot["layout"].items()})
    q = sl.with_browsing(p)
    assert {k for k in p["built"] if p["built"][k] != q["built"][k]} == {"panel", "far"}
    assert (q["built"]["panel"][1], q["built"]["far"][1]) == panel()
    assert all(p[k] == q[k] for k in p if k != "built")


# ---- everything at its default: a build with browsing settings against one without, with the stock's real drawings ----
CATEGORIES = [(1, 0), (2, 0), (3, 1), (4, 1), (5, 0), (6, 1), (7, 2), (8, 0), (9, 1), (10, 1), (11, 3), (12, 0), (13, 1),
              (14, 1), (15, 0), (16, 0), (17, 0), (18, 0)]                  # and one of each one's types
WAH, VOLUME = 10, 16    # no move to another model there: the rig's core has no data for those, with the feature or without


def off_rig(feature, grid):
    """The whole app on a build with Look A, every setting of ours at its default but the model list's view. feature: False,
    True (the module, its hooks and the screen module put into the build without them) or the path of another build."""
    import browse_emu as be
    import metro_emu as me
    import test_browse_draw_chain as dc
    path = feature if isinstance(feature, str) else needs("BROWSE_IMAGE_HXF")
    if feature is True:
        name = path + " with browsing settings"
        if name not in me._BASE:
            memory = {b: bytearray(v) for b, v in me.base(path).items()}
            code, far = panel()
            for at, stock, new in browse.patches() + [(lp.VA, tp.CODE, code), (lp.FAR_VA, tp.FAR, far)]:
                b = max(b for b in memory if b <= at)
                assert stock is None or bytes(memory[b][at - b:at - b + 4]) == stock[:4], hex(at)
                memory[b][at - b:at - b + len(new)] = new
            me._BASE[name] = {b: bytes(v) for b, v in memory.items()}
        path = name

    class Rig(dc.Screen):
        size, text, back = staticmethod(Screen.size), Screen.text, Screen.back

        def __init__(self):
            self.store = dc.icons()
            be.Rig.__init__(self, path)
            assert self.look_a
            self.put(lp.PACK_AT, lp.word(grid=grid))

        def _replace(self):
            dc.Screen._replace(self)
            self._at(MEASURE, lambda u, *_: Screen.measure(self, u))
            self._at(DRAW_TEXT, lambda u, *_: Screen.draw(self, u))
            self._at(CLEAR, self.clear)

        def clear(self, u, *_):
            """The next frame made black (the firmware's is a DMA), as a view does before it is drawn whole."""
            u.mem_write(dc.FRAMES + dc.SIZE * self.get(dc.FRAME_NOW), bytes(dc.SIZE))
            self._back(u)

    return Rig()


def the_same(with_, without, where):
    for frame in range(2):
        a, b = with_.render(), without.render()
        if a != b:
            off = [(k % 800, k // 800, hex(m), hex(n)) for k, (m, n) in
                   enumerate(zip(*(struct.unpack("<384000H", p) for p in (a, b)))) if m != n]
            raise AssertionError((where, frame, len(off), off[:8]))
    return b


@pytest.mark.parametrize("part", range(9))
@pytest.mark.parametrize("grid", [1, 0], ids=["grid", "list"])
def test_off_the_picker_is_the_build_without_the_feature_in_every_category(grid, part, feature=True):
    pair = [off_rig(f, grid) for f in (feature, False)]
    seen = set()
    for cat, sub in CATEGORIES[part::9]:
        for v in pair:
            if cat == 1:
                v.favorites([(2, 0, 3), (3, 0, 1), (2, 0, 0), (5, 1, 2)])
                v.picker(favorite=0)
            else:
                v.picker(model=(cat, sub, 0))
        seen.add(the_same(*pair, (cat, "opened")))
        for key in (9, 10, 10, 9, 8)[cat in (WAH, VOLUME):]:          # down a model, left to the categories, the next one, back
            for v in pair:
                v.press(key)
            the_same(*pair, (cat, "key", key))
    assert len(seen) == len(CATEGORIES[part::9]), "the same picture for two categories"


def test_off_the_preset_list_is_the_build_without_the_feature(feature=True):
    pair = [off_rig(f, 1) for f in (feature, False)]
    for setlist, preset in ((0, 0), (1, 5), (0, 126)):
        for v in pair:
            v.preset_list(setlist, preset)
        the_same(*pair, (setlist, preset))
        for key in (9, 9, 8, 10, 9, 11):
            for v in pair:
                v.press(key)
            the_same(*pair, (setlist, preset, "key", key))
        for v in pair:
            v.home()


def real_names(v):
    """The names of the gear in the rig's tables, as with Model Names at Real: put there by the image's own code (model_names.py;
    its tables hold Line 6's, and the rig does not run app init). An image from before it has them in the tables already."""
    import model_names as mn
    if v.get(mn.HOME) == mn.MAGIC:
        v.call(mn.load()[1]["nm_apply"], 1, count=40_000_000)
        assert v.get(mn.HOME + mn.HEAD_STATE) == 1


@pytest.mark.parametrize("cat,sub,cab", [(14, 1, 3), (14, 0, None), (2, 0, None)], ids=["dual cab", "single cab", "distortion"])
@pytest.mark.parametrize("before", [0, 1])
def test_off_a_label_over_a_cards_edge_is_left_as_without_the_feature(cat, sub, cab, before):
    """The grid's cards are drawn again when what they show changes, not for a name the stock wrote over a border: nothing is
    in dashes, so nothing looks for any. A frame for each input, and one more at first: the two frames take turns. With the
    real gear names: none of Line 6's here is long enough to reach the middle of an edge."""
    pair = [off_rig(f, 1) for f in (True, False)]
    for v in pair:
        real_names(v)
        v.picker(model=(cat, sub, 0), **({"cab": cab} if cab else {}))
        for _ in range(2 + before):
            v.render()
    over = set()
    for k, step in enumerate((lambda v: v.knob(6, 1), lambda v: v.knob(7, -1), lambda v: v.tick(40), lambda v: v.knob(1, 1),
                              lambda v: v.press(10), lambda v: v.press(8), lambda v: v.press(9), lambda v: v.press(10),
                              lambda v: v.press(11), lambda v: v.knob(7, 1), lambda v: v.press(10), lambda v: v.press(9))):
        for v in pair:
            step(v)
        a, b = (struct.unpack("<384000H", v.render()) for v in pair)
        off = [(i % 800, i // 800, hex(m), hex(n)) for i, (m, n) in enumerate(zip(a, b)) if m != n]
        assert not off, (k, len(off), off[:4])
        over |= {i for i in range(8) if not b[(58 + 138 * (i >> 2) + 67) * 800 + 198 + 150 * (i & 3)]}
    if cab and before:
        assert over, "no name lay over the middle of a card's edge: nothing was tested (has the build the real gear names?)"


def test_no_category_colour_makes_a_chosen_card_look_like_a_waiting_one():
    """list_card() knows a waiting card by the plain card's ground and another edge: no chosen card has that ground."""
    v = off_rig(True, 1)
    for cat, sub in CATEGORIES:
        if cat != 1:
            v.picker(model=(cat, sub, 0))
            v.render()
            for i in range(8):
                c = v.get(0x281897CC + 0x30 * i + 0x1C)
                r, g, b = (c >> s & 31 for s in (19, 11, 3))
                assert (r // 6 + 1) << 10 | (g // 6 + 1) << 5 | b // 6 + 2 != CARD, (cat, i, hex(c))


@pytest.mark.parametrize("view", ["picker", "list"])
def test_off_a_frame_costs_about_the_same(view):
    """Instructions of a frame, at rest and after a knob's step: at most 3 % more than without the feature."""
    cost = []
    for feature in (False, True):
        v = off_rig(feature, 1)
        v.picker() if view == "picker" else v.preset_list(0, 3)
        v.render(), v.render()
        n = [0]

        def one(*_):
            n[0] += 1
        v.mu.ctl_flush_tb()
        v.mu.hook_add(UC_HOOK_CODE, one)
        v.render()
        rest = n[0]
        v.knob(7 if view == "picker" else 6, 1)
        n[0] = 0
        v.render()
        cost.append((rest, n[0]))
    assert all(a <= b * 1.03 for b, a in zip(*cost)), cost
