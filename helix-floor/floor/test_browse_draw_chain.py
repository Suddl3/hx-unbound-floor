"""The faded highlight on the chain (m4/browse_draw_chain.c) in an emulator: the home screen of browse_emu.py's rig, painted
by the render task's own code with the stock's pictures, compared by pixel with the same screen without the feature.

  python -m pytest test_browse_draw_chain.py

HX_FLOOR_HXF: the stock file (the stock look). BROWSE_METER_HXF: a build with the DSP meter and block pictures, without
Look A. BROWSE_IMAGE_HXF: a build with Look A. Each look is skipped without its file. BROWSE_SHOTS=folder writes PNGs.

The frame's copy into the other one is made here (the stock's is a DMA: from the finished frame to the next). The block
pictures' store is made up: one picture for every block. The lower panel's layer is not painted."""
import functools
import json
import os
import struct
import tempfile

import pytest

import browse
import browse_emu as be
import look_boot as lb
import metro_emu as me
import test_look_panel as tp                            # puts the image tools on the path
import patch_amp as pa
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_SP)

WIDE, HIGH, SIZE = 800, 480, 768000
FRAMES, FRAME_NOW = 0x285A3F50, 0x28173654
RENDER, RENDER_END = 0x28089ECE, 0x28089F38             # the render task: the requests read, to the frame being done
REQUESTS, REQUEST_LOCK, LAYER_REQUEST, FRAME_LOCK = 0x28175304, 0x281752F4, 0x281752F0, 0x2817590C
IMAGE_INFO, IMAGE_LOOKUP, BLIT, BLIT_MASKED = 0x2808AF3C, 0x2808AF14, 0x2808CBEC, 0x2808CCCC
CARD_READ, ICON_STORE, BLOCK_DESC = 0x1000504C, 0x440000, 0x28148CCC
IN_TYPE, OUT_TYPE = 0x28139A24, 0x28139BB0              # of a path's end, by its position
HOME, GRID, MODE = be.HOME, be.GRID, 0x2809307C         # MODE: a literal; its word + 0x60 is the app's mode (1, 2: move)
WHITE = 19                                              # of 31, a stop without a colour: 60 % white (browse.h)
MOST = 110_000                                          # instructions a frame, for any stop
IMAGES = {"stock": "HX_FLOOR_HXF", "meter": "BROWSE_METER_HXF", "A": "BROWSE_IMAGE_HXF"}
# the rigs' own scratch, moved off the block pictures' place
for _mod, _names in ((me, ("EV", "HANDLER")), (be, ("NAME_BUF", "EVENT_BUF", "NOTICE_BUF", "TEXT", "BUS"))):
    for _name in _names:
        if getattr(_mod, _name) >> 20 == 0x29A:
            setattr(_mod, _name, getattr(_mod, _name) + 0x300000)
DIST, DYN, MOD, DELAY, REVERB, AMP, LOOPER = 2, 3, 5, 6, 7, 0xC, 0x12
COLOUR = {DIST: (30, 18, 4), DYN: (28, 26, 6), MOD: (0, 18, 28), DELAY: (8, 31, 8), REVERB: (31, 11, 3), AMP: (29, 3, 4)}

DRAW_ONLY = """#include "browse.h"
__attribute__((section(".head"), used)) const u32 br_head[4] = { BR_MAGIC, PHASE, 0, 0 };
__attribute__((section(".marks"), used)) struct br_marks br_marks = { BR_MAGIC, 0, 0, 0, 0, -1, -1, 0, ~0u, { 0 } };
#include "browse_meter.c"
#include "browse_draw_chain.c"
__attribute__((section(".tail"), used)) u32 br_tail = BR_MAGIC;
"""


@functools.lru_cache(None)
def module():
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "draw.c")
        open(src, "w").write(DRAW_ONLY)
        names = ("br_head", "br_marks", "br_chain_redraw", "br_chain_colour") + tuple(h[3] for h in browse.CHAIN_DRAW_HOOKS)
        return lb.compile_(src, ["-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin",
                                 "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall", "-Werror",
                                 "-I" + lb.M4, "-DPHASE=3", "-Wl,-e,br_head"], browse.BASE, names, ld=browse.LD)


@functools.lru_cache(None)
def store():
    data, _ = pa.load_l6ia_from_any(os.environ["HX_FLOOR_HXF"])
    return pa.get_entry_swapped(data, 8), pa.get_entry_swapped(data, 9)


@functools.lru_cache(None)
def picture(index):
    """(w, h, pixels) of one of the stock's pictures."""
    e8, e9 = store()
    rec = struct.unpack_from("<12I", e8, struct.unpack_from("<I", e8, 0x14)[0] + 48 * index)
    n, at = struct.unpack_from("<2I", e9, struct.unpack_from("<I", e9, 12)[0] + 8 * rec[2])
    return rec[5], rec[6], e9[at:at + 2 * rec[5] * rec[6]]


def icons():
    """A block picture store: the real frame tables, one 36 x 36 picture for every model."""
    j = json.load(open(os.path.join(lb.M4, "stock_blocks.json")))
    n, spp = 833, 6
    hdr = struct.pack("<4sHHIHH", b"HXPI", 36, n, ICON_STORE + 10, 1, spp) + bytes.fromhex(j["off_bitmap"]) + bytes(2 * n)
    hdr += bytes(1912 - len(hdr)) + struct.pack("<H", 832) + bytes(6 + 256)
    hdr += bytes(2304 - len(hdr)) + struct.pack("<1024H", *j["colours"])
    hdr += bytes(5120 - len(hdr))
    px = b"".join(struct.pack("<H", 0x2529 if (x - 18) ** 2 + (y - 18) ** 2 < 150 else 0) for y in range(36) for x in range(36))
    return hdr + px + bytes(spp * 512 - len(px))


class Screen(be.Rig):
    def __init__(self, look, feature):
        self.store = icons()
        super().__init__(os.environ[IMAGES[look]])
        self.present = False                            # frames are handed over in render()
        self.syms = None
        if feature:
            code, self.syms = module()
            self.mu.mem_write(browse.BASE, code)
            for site, form, stock, sym, _ in browse.CHAIN_DRAW_HOOKS:
                assert bytes(self.mu.mem_read(site, 4)) == bytes.fromhex(stock), hex(site)
                self.mu.mem_write(site, browse.branch(site, self.syms[sym], form == "bl"))
            self.mu.ctl_flush_tb()

    def _replace(self):
        super()._replace()

        def info(u, *_):
            at, size, index = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            if index >= 723:                            # a block type nobody set yet
                self._back(u)
                return
            u.mem_write(at, struct.pack("<I", index))
            u.mem_write(size, struct.pack("<2I", *picture(index)[:2]))
            self._back(u)

        def lookup(u, *_):
            u.mem_write(u.reg_read(UC_ARM_REG_R1), struct.pack("<I", u.reg_read(UC_ARM_REG_R0)))
            self._back(u)

        def blit(u, at, *_):
            fb, index, x, y, sp = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                                           UC_ARM_REG_SP))
            w, h, px = picture(index)
            anchor = u.mem_read(sp + (8 if at == BLIT else 12), 1)[0]
            x, y = x - (0, w >> 1, w)[anchor % 3], y - (0, h >> 1, h)[anchor // 3]
            for j in range(h):
                if 0 <= y + j < HIGH and 0 <= x and x + w <= WIDE:
                    u.mem_write(fb + 2 * ((y + j) * WIDE + x), px[2 * w * j:2 * w * (j + 1)])
            self._back(u)

        def card(u, *_):
            at, sector, n = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            data = self.store[512 * (sector - ICON_STORE):][:512 * n] if sector >= ICON_STORE and sector < ICON_STORE + 64 else b""
            u.mem_write(at, data + bytes(512 * n - len(data)))
            self._back(u, 512 * n)

        def desc(u, *_):                                # a block has the model with its category's number
            block, out = u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2)
            c = self.category(block)
            if c is None:
                self._back(u, 0xFFFFFFFF)
                return
            if not self.core:                           # nothing else fills the rest, and the firmware takes the category from it
                u.mem_write(out + 5, be.NO_BLOCK[5:be.SIDE_A] + bytes([c]) + be.NO_BLOCK[be.SIDE_A + 1:])
            u.mem_write(out, struct.pack("<I", (c << 8) & 0xFFFFFFFF if c else 0xFFFFFF00) + (b"\0" if c else b"\xff"))
            self._back(u)

        def multi(u, *_):
            u.mem_write(u.reg_read(UC_ARM_REG_R2), b"\1")
            self._back(u)
        for at in (IN_TYPE, OUT_TYPE):
            self._at(at, multi)
        for at, hook in ((IMAGE_INFO, info), (IMAGE_LOOKUP, lookup), (BLIT, blit), (BLIT_MASKED, blit), (CARD_READ, card),
                         (BLOCK_DESC, desc)):
            self._at(at, hook)

    @staticmethod
    def column(block):
        k = block % 20
        return None if k % 10 in (0, 9) else 16 * (block // 20) + (k - 1 if k < 10 else k - 3)

    def category(self, block):
        col = self.column(block)
        return None if col is None else self.byte(GRID + be.G_CATEGORY + col)

    def grid(self, layout, blocks, start, half=0, off=()):
        """blocks: {position: category}."""
        rows = []
        for p, (b, split, merge, own_in, own_out) in enumerate(layout):
            a, c = ("".join("x" if 20 * p + o + k in blocks else "." for k in range(8)) for o in (1, 11))
            rows.append((a, c if b else None, split, merge, own_in, own_out))
        self.chain(rows, start=1)
        for block, c in blocks.items():
            self.mu.mem_write(GRID + be.G_CATEGORY + self.column(block), bytes([c]))
            self.mu.mem_write(GRID + be.G_BYPASS + self.column(block), bytes([block in off]))
        self.select(start, half)

    def select(self, block, half=0):
        self.external_select(block, half)
        self.refresh()

    def refresh(self):
        self.call(be.HOME_REFRESH, HOME, count=40_000_000)
        self.flush()

    def mark(self, item, colour=True):
        """The highlight, as the chain's moves set it; None: none."""
        if not self.syms:
            return
        self.mu.mem_write(browse.MARKS + 7, bytes([item is not None]))
        if item is not None:
            self.put(browse.MARKS + 12, item)
            if colour:
                self.call(self.syms["br_chain_colour"], item)
        self.call(self.syms["br_chain_redraw"])

    def render(self, view=1):
        """The render task, once round; -> the finished frame, which is copied into the next one."""
        mu, now = self.mu, self.get(FRAME_NOW)
        self.mu.mem_write(REQUESTS, bytes([view]))
        self.mu.mem_write(LAYER_REQUEST, b"\0")
        for reg, v in ((UC_ARM_REG_R5, REQUEST_LOCK), (UC_ARM_REG_R6, FRAME_LOCK), (UC_ARM_REG_R7, FRAME_NOW),
                       (UC_ARM_REG_R8, REQUESTS), (UC_ARM_REG_R9, LAYER_REQUEST), (UC_ARM_REG_SP, me.SP - 0x800), (UC_ARM_REG_R3, 0)):
            mu.reg_write(reg, v)
        mu.emu_start(RENDER | 1, RENDER_END, count=200_000_000)
        assert mu.reg_read(UC_ARM_REG_PC) == RENDER_END, hex(mu.reg_read(UC_ARM_REG_PC))
        assert mu.reg_read(UC_ARM_REG_SP) == me.SP - 0x800
        frame = FRAMES + SIZE * now
        self.call(be.PRESENT, frame, count=200_000_000)
        self.put(FRAME_NOW, now ^ 1)
        done = bytes(mu.mem_read(frame, SIZE))
        mu.mem_write(FRAMES + SIZE * (now ^ 1), done)
        return done

    def centre(self, item):
        path, k = (item & 255) // 20, (item & 255) % 20
        if joint(self, item):
            w = (0xC44 if k == 10 else 0xCDC) + 0x4C * path
        elif k % 10 in (0, 9):
            w = (0x9E4 if k % 10 == 0 else 0xB14) + 0x98 * path + 0x4C * (k >= 10)
        else:
            w = 0x64 + 0x4C * self.column(item & 255)
        return self.get(HOME + w + 12), self.get(HOME + w + 16)


# (no block at 16: the meter build's Focus View clean-up takes its outline for a leftover and blanks the chain)
# path 1 with a split, path 2 with its own second input and output
LAYOUT = ((1, 2, 6, 0, 0), (1, 2, 5, 1, 1))
BLOCKS = {1: AMP, 2: DIST, 4: DYN, 5: LOOPER, 8: REVERB, 14: DELAY, 15: MOD, 21: AMP, 22: DELAY, 31: MOD, 38: DIST}
OFF = (4, 15)
STOPS = [0, 2, 3, 4, 5, 6, 8, 9, 10, 14, 15, 16, 19, 20, 22, 24, 29, 30, 30 | 256, 31, 36, 39, 39 | 256]


def have(look):
    for name in {"HX_FLOOR_HXF", IMAGES[look]}:
        if not os.environ.get(name):
            pytest.skip(f"set {name}")


@functools.lru_cache(None)
def pair(look):
    return Screen(look, True), Screen(look, False)


@pytest.fixture(params=list(IMAGES))
def screens(request):
    """(with the feature, without), the same chain, both frames drawn and without a highlight."""
    have(request.param)
    out = pair(request.param)
    for s in out:
        s.home()
        s.mark(None)
        s.mu.mem_write(s.get(MODE) + 0x60, b"\0")
        focus(s, 0)
        s.grid(LAYOUT, BLOCKS, 1, off=OFF)
        s.mu.mem_write(FRAMES, bytes(2 * SIZE))
        s.mu.mem_write(HOME + 0x5F, b"\1")
        s.render()
        s.render()
    assert out[0].render() == out[1].render()
    out[0].look = request.param
    return out


def focus(s, on):
    """Focus View's switch in the meter module's settings bytes."""
    paint = s.get(0x2809372C)
    if paint == 0x280D6BE9:
        return False
    s.mu.mem_write((paint & ~1) + 1712 + 2, bytes([on]))
    return True


def pixels(picture):
    return struct.unpack("<384000H", picture)


def changed(a, b):
    """{(x, y): new pixel} of what differs in a from b."""
    return {(k % WIDE, k // WIDE): v for k, (v, w) in enumerate(zip(pixels(a), pixels(b))) if v != w}


def shot(name, picture):
    folder = os.environ.get("BROWSE_SHOTS")
    if folder:
        from PIL import Image
        im = Image.new("RGB", (WIDE, HIGH))
        im.putdata([tuple((v >> s & 31) * 255 // 31 for s in (10, 5, 0)) for v in pixels(picture)])
        im.crop((0, 50, WIDE, 340)).save(os.path.join(folder, name + ".png"))


def rgb(v):
    return v >> 10 & 31, v >> 5 & 31, v & 31


def test_nothing_marked_is_the_picture_without_the_feature(screens):
    with_, without = screens
    for step in (lambda s: s.select(14), lambda s: s.select(19), lambda s: s.select(30, 1), lambda s: s.select(6),
                 lambda s: s.grid(((0, None, None, 0, 0), (0, None, None, 0, 0)), {3: DYN}, 3)):
        for s in screens:
            step(s)
        assert with_.render() == without.render()
        assert with_.render() == without.render()


def test_the_highlight_is_one_outline_in_its_colour(screens):
    with_, without = screens
    plain = without.render()
    for item in STOPS:
        with_.mark(item)
        with_.render()
        now = with_.render()
        new = changed(now, plain)
        assert new, item
        cx, cy = with_.centre(item)
        if with_.look == "A" and item % 256 % 10 in (0, 9) and not joint(with_, item):
            cx = 28 if item % 256 % 20 in (0, 10) else 772
        assert all(abs(x - cx) <= 27 and abs(y - cy) <= 27 for x, y in new), item
        c = with_.category(item & 255)
        inks = {}
        for v in new.values():
            inks[v] = inks.get(v, 0) + 1
        ink = rgb(max(inks, key=inks.get))
        if c in COLOUR:
            want = tuple((v * 60 + 50) // 100 for v in COLOUR[c])
            assert ink == want, (item, ink)
        else:
            assert ink == (WHITE,) * 3, (item, ink)
            # a grey: it must be new lines, not the stock's grey ones (16) made a little lighter
            px = pixels(plain)
            over = sum(rgb(px[y * WIDE + x]) == (16,) * 3 for x, y in new)
            assert 4 * over < len(new), (item, over, len(new))


def joint(s, item):
    """A split or merge, not the path's own second input or output (the half 1 of the same id)."""
    path, k, half = (item & 255) // 20, (item & 255) % 20, item >> 8
    return k in (10, 19) and not (half and s.byte(GRID + (be.G_OWN_IN if k == 10 else be.G_OWN_OUT) + path))


def pieces(points):
    """How many pieces a set of pixels falls into, corner to corner being together."""
    left, n = set(points), 0
    while left:
        n, todo = n + 1, [left.pop()]
        while todo:
            x, y = todo.pop()
            near = {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)} & left
            left -= near
            todo += near
    return n


def test_the_outline_is_dashes_and_the_gaps_keep_the_picture(screens):
    """A box: a dash in the middle of each side and the corners, 8 pieces; a circle: 12 dashes, a split's 4."""
    with_, without = screens
    plain = without.render()
    for item in STOPS:
        with_.mark(item)
        with_.render()
        new = changed(with_.render(), plain)
        k = item % 256 % 20
        cx, cy = with_.centre(item)
        if joint(with_, item):
            assert pieces(new) == 4, item
            continue
        if k % 10 in (0, 9) and with_.look != "A":
            assert pieces(new) == 12, item
            continue
        if k % 10 in (0, 9):
            cx = 28 if k % 10 == 0 else 772
        assert pieces(new) == 8, (item, pieces(new))
        empty = k % 10 not in (0, 9) and not with_.category(item & 255)
        dash, corner = (2, 5) if empty else (4, 10)                                         # half a dash; that and the gap
        away = {(max(x - cx, cx - 1 - x), max(y - cy, cy - 1 - y)) for x, y in new}         # 0: next to the middle
        assert not [a for a in away if dash <= min(a) < corner], item
        assert {min(a) for a in away if min(a) < corner} == set(range(dash)), item


def test_an_empty_stop_keeps_the_path_line(screens):
    """Its dashes lie where the selected empty stop has its box; inside it the picture stays, the path line too."""
    with_, without = screens
    plain = without.render()
    with_.mark(3)
    with_.render()
    new = changed(with_.render(), plain)
    without.select(3)
    selected = pixels(without.render())
    cx, cy = with_.centre(3)
    was = pixels(plain)
    assert all(was[cy * WIDE + x] for x in range(cx - 10, cx + 10)) or all(was[(cy - 1) * WIDE + x] for x in range(cx - 10, cx + 10))
    assert all(max(abs(x - cx + .5), abs(y - cy + .5)) > 8 for x, y in new), "the inside"
    assert all(selected[y * WIDE + x] for (x, y), v in new.items() if rgb(v) == (WHITE,) * 3), "beside the selected one's box"


def test_the_selected_block_keeps_its_look(screens):
    with_, without = screens
    plain = without.render()
    with_.mark(4)
    new = changed(with_.render(), plain)
    cx, cy = with_.centre(1)
    assert not [p for p in new if abs(p[0] - cx) <= 27 and abs(p[1] - cy) <= 27]


def test_no_trace_where_the_highlight_was(screens):
    with_, without = screens
    plain = without.render()
    for item in STOPS + STOPS[::-1]:
        with_.mark(item)
        with_.render()
        with_.mark(None)
        assert with_.render() == plain, item
    for item in STOPS:                                  # straight from stop to stop, one frame each
        with_.mark(item)
        with_.render()
    with_.mark(None)
    assert with_.render() == plain
    assert with_.render() == plain


def test_no_trace_when_the_screen_changes_under_it(screens):
    with_, without = screens
    other = ((1, 1, 4, 0, 0), (0, None, None, 0, 0))
    for change in (lambda s: s.grid(other, {3: DYN, 12: DELAY}, 12),            # a preset load
                   lambda s: s.grid(LAYOUT, BLOCKS, 2, off=(2,)),                # back, another selected, one bypassed
                   lambda s: s.grid(((0, None, None, 0, 0),) * 2, {4: AMP}, 4)):
        for stop in (4, 14, 10, 3, 0):
            with_.mark(stop)
            with_.render()
        for s in screens:
            change(s)
        with_.render()                                  # the highlight still there over the new chain
        with_.mark(None)
        assert [with_.render() for _ in range(2)][1] == [without.render() for _ in range(3)][2]


def test_a_frame_without_the_home_view_has_it_too(screens):
    """Only the lower panel asked for a frame: the highlight follows the marks there as well."""
    with_, without = screens
    plain = without.render()
    with_.mark(4)
    a = with_.render()
    with_.mark(14)
    b = with_.render(view=0)
    with_.mark(None)
    assert a != b != plain and with_.render(view=0) == plain


def test_move_mode_draws_none_and_leaves_no_trace(screens):
    with_, without = screens
    with_.mark(2)
    with_.render()
    for s in screens:
        s.mu.mem_write(s.get(MODE) + 0x60, b"\1")
        s.refresh()
    with_.mark(2)
    assert [with_.render() for _ in range(2)] == [without.render() for _ in range(2)]
    for s in screens:
        s.mu.mem_write(s.get(MODE) + 0x60, b"\0")


def test_another_screen_draws_none_and_home_has_no_trace(screens):
    with_, without = screens
    with_.mark(2)
    with_.render()
    for s in screens:
        s.show(4, 5)
        assert s.get(HOME) != 1
    assert [with_.render() for _ in range(2)] == [without.render() for _ in range(2)]
    with_.mark(None)
    for s in screens:
        s.home()
    assert [with_.render() for _ in range(3)] == [without.render() for _ in range(3)]


def test_focus_view_draws_none(screens):
    with_, without = screens
    with_.mark(2)
    with_.render()
    if not all(focus(s, 1) for s in screens):
        pytest.skip("no Focus View in this look")
    for s in screens:
        s.mu.mem_write(FRAMES, bytes(2 * SIZE))         # its switch blanks both frames
    assert [with_.render() for _ in range(2)] == [without.render() for _ in range(2)]
    with_.mark(None)
    for s in screens:
        focus(s, 0)
    assert [with_.render() for _ in range(3)] == [without.render() for _ in range(3)]


def test_blanked_frames_get_nothing_put_back(screens):
    with_, _ = screens
    for item in (3, 2, 10):
        with_.mark(item)
        with_.render()
        with_.mu.mem_write(FRAMES, bytes(2 * SIZE))
        with_.mark(None)
        assert not any(with_.render(view=0)[2 * 70 * WIDE:2 * 330 * WIDE]), item
        with_.mu.mem_write(HOME + 0x5F, b"\1")
        with_.refresh()
        with_.render()


def test_look_a_tiles_keep_what_the_level_meter_knows_them_by(screens):
    with_, without = screens
    if with_.look != "A":
        pytest.skip("Look A only")
    plain = pixels(without.render())
    for item in (0, 9, 20, 30 | 256, 39 | 256):
        with_.mark(item)
        now = pixels(with_.render())
        cx, cy = 28 if item % 256 % 20 in (0, 10) else 772, with_.centre(item)[1]
        for x, y in ((cx, cy - 24), (cx - 19, cy - 10)):
            assert now[y * WIDE + x] == plain[y * WIDE + x] != 0


def test_the_marks_are_read_once_a_frame(screens):
    with_, _ = screens
    with_.mark(4)
    reads = []
    hook = with_.mu.hook_add(UC_HOOK_MEM_READ, lambda u, a, at, n, v, _: reads.append(at - browse.MARKS),
                             begin=browse.MARKS, end=browse.MARKS + 23)
    with_.mu.ctl_flush_tb()
    with_.render()
    with_.mu.hook_del(hook)
    assert sorted(reads) == [7, 12, 20]


def test_the_cost_of_every_kind_of_stop(screens):
    """The module's instructions in a frame, the last highlight put back and the same one drawn."""
    with_, _ = screens
    cost = {}
    n = [0]
    hook = with_.mu.hook_add(UC_HOOK_CODE, lambda *_: n.__setitem__(0, n[0] + 1),
                             begin=browse.BASE, end=browse.BASE + len(module()[0]))
    with_.mu.ctl_flush_tb()
    for item in [None] + STOPS:
        with_.mark(item)
        with_.render()
        n[0] = 0
        with_.render()
        cost[item] = n[0]
    with_.mu.hook_del(hook)
    with_.mu.ctl_flush_tb()
    print(with_.look, cost)
    assert 0 < cost.pop(None) < 100
    assert min(cost.values()) > 1000 and max(cost.values()) <= MOST, cost


def test_shots(screens):
    with_, _ = screens
    for name, item in (("block", 2), ("bypassed", 15), ("looper", 5), ("empty", 3), ("input", 0), ("split", 10),
                       ("own_input", 30 | 256), ("merge", 19)):
        with_.mark(item)
        with_.render()
        shot(f"chain_{with_.look}_{name}", with_.render())


def test_colours_are_the_stock_pictures():
    have("stock")
    s = pair("stock")[0]
    colours = json.load(open(os.path.join(lb.M4, "stock_blocks.json")))["colours"]
    s.grid(LAYOUT, BLOCKS, 1)
    for c in range(0x16):
        s.mu.mem_write(GRID + be.G_CATEGORY, bytes([c]))
        s.call(s.syms["br_chain_colour"], 1)
        got = bytes(s.mu.mem_read(browse.MARKS + 20, 4))
        want = colours[s.get(0x280D837C + 24 * c)] if 2 <= c <= 0x12 else 0
        assert tuple(v >> 3 for v in got[:3]) == rgb(want) and got[3] == bool(want), hex(c)
    for item in (0, 9, 10, 19, 256 | 30, 39):
        s.call(s.syms["br_chain_colour"], item)
        assert not any(s.mu.mem_read(browse.MARKS + 20, 4))


def test_the_dashes_white_is_no_stock_grey():
    """The stock's unselected outline is 16 of 31, a bypassed one 6, the selected one 31."""
    have("stock")
    for index, grey in ((24, 16), (27, 6), (28, 31)):
        w, h, px = picture(index)
        assert rgb(struct.unpack_from("<H", px, 2 * (w + 24))[0]) == (grey,) * 3
        assert grey != WHITE


def test_the_meter_modules_settings_bytes():
    syms = json.load(open(os.path.join(lb.M4, "floor_dsp_meter.json")))
    syms = syms.get("syms", syms)
    assert syms["dm_cfg"] - syms["dm_paint"] == 1712
