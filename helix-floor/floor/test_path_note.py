"""Emulator test of "Used by NAM Full" on the stock's home screen (m4/path_note.s, path_note.py): test_home_focus.py's
screen with the module put in as path_note.py puts it, LOCKED answered here.

  python -m pytest test_path_note.py

HX_FLOOR_HXF: the stock file. BROWSE_METER_HXF: a build with NAM Full, the DSP meter and block pictures, without Look A.
BROWSE_SHOTS=folder writes PNGs."""
import struct

import pytest
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

import look_panel
import path_note
import test_browse_draw_chain as dc
import test_home_focus as hf
import title_row
from test_browse_draw_chain import AMP, BLOCKS, DIST, LAYOUT, focus, pixels, shot
from test_home_focus import CFG, ONE_ROW

LOCKED = 0x29D30000                                       # a routine of our own: r0 = the word at +12
FULL = {1: AMP, 2: DIST}                                  # path 2 empty, as the lock shows it
SPLIT_1 = (LAYOUT[0], ONE_ROW[1])                         # path 1 on two rows, path 2 on one
X, HALF_W, HALF_H = 400, 84, 12
FONTS, SMALL_FONT = 0x2971B950, 718                       # the glyph tables read at boot; the first one's record in the stock's store

GLYPH_CALL = 0x2808C8C6                                   # the stock text's drawing of one glyph (frame, picture, x, y, w, h, colour)
REGISTERS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)


class Noted(hf.Home):
    """With the stock's small font, which the firmware reads from its picture store at boot."""

    def _replace(self):
        super()._replace()
        e8, e9 = dc.store()
        record = struct.unpack_from("<12I", e8, struct.unpack_from("<I", e8, 0x14)[0] + 48 * SMALL_FONT)
        self.mu.mem_write(FONTS, struct.pack("<I", record[5]) + e8[record[11]:record[11] + 12 * record[10]])

        def glyph(u, *_):
            fb, index, x, y = (u.reg_read(r) for r in REGISTERS)
            w, h, rgb = struct.unpack("<3I", u.mem_read(u.reg_read(UC_ARM_REG_SP), 12))
            n, at = struct.unpack_from("<2I", e9, struct.unpack_from("<I", e9, 12)[0] + 8 * index)
            assert n == 2 * w * h
            tint = (rgb >> 19 & 31) << 10 | (rgb >> 11 & 31) << 5 | rgb >> 3 & 31
            for j in range(h):
                row = struct.unpack_from(f"<{w}H", e9, at + 2 * w * j)
                u.mem_write(fb + 2 * ((y + j) * dc.WIDE + x), struct.pack(f"<{w}H", *(p & tint for p in row)))
            u.reg_write(UC_ARM_REG_PC, GLYPH_CALL + 4 | 1)

        self._at(GLYPH_CALL, glyph)


@pytest.fixture(scope="module")
def noted():
    dc.have("meter")
    s = Noted("meter", False)
    s.look = "meter"
    s.chain(hf.be.PICKER_LAYOUT, 1)
    s._core()
    node = s.get(s.get(hf.be.MAIN_NODE))
    s.call(hf.be.INSPECTOR_INIT, hf.be.LAYER_MAIN)
    s.put(node + 8, s.get(hf.be.INSPECTOR_SHOW))
    s.show(0, 0)
    s.show(0, 1)
    s.mu.mem_write(LOCKED, bytes.fromhex("0148 0068 7047 00bf") + struct.pack("<I", LOCKED + 12) + bytes(4))      # ldr r0, =that; ldr r0, [r0]; bx lr
    s.body = s.meter + path_note.body_at()
    at = 0x1001D800                                       # (free in the tables' hole, and not the place a build gives it)
    s.parts = path_note.linked(at, s.meter, LOCKED)
    assert not any(s.mu.mem_read(at, len(s.parts[at])))
    s.mu.mem_write(at, s.parts[at])
    s.first = bytes(s.mu.mem_read(s.body, 4))
    yield s


@pytest.fixture
def home(noted):
    s = noted
    hook(s, False)
    dc.fresh(s)
    lock(s, 0)
    return s


def lock(s, on):
    s.put(LOCKED + 12, 7 if on else 0)


def hook(s, on=True):
    """The meter's paint with the note, or without."""
    s.mu.mem_write(s.body, s.parts[s.body] if on else s.first)
    s.mu.ctl_flush_tb()


def picture(s, n=2):
    for _ in range(n):
        out = s.render()
    return pixels(out)


def differ(a, b):
    return [(k % dc.WIDE, k // dc.WIDE) for k, (p, q) in enumerate(zip(a, b)) if p != q]


@pytest.mark.parametrize("layout, blocks", [(ONE_ROW, FULL), (SPLIT_1, {**FULL, 14: AMP})])
def test_the_note_stands_on_path_2s_line_while_locked(home, layout, blocks):
    hook(home, False)
    home.grid(layout, blocks, 1)
    plain = picture(home)
    hook(home)
    home.grid(layout, blocks, 1)
    assert picture(home) == plain, "not locked: nothing of it"
    lock(home, 1)
    with_note = home.render()
    shot("path note", with_note)
    where = differ(pixels(with_note), plain)
    assert len(where) > 400
    assert all(X - HALF_W <= x < X + HALF_W and 270 - HALF_H <= y < 270 + HALF_H for x, y in where)
    assert max(pixels(with_note)[y * dc.WIDE + x] for x, y in where) == 0x7F66FF >> 9 & 0x7C00 | 0x7F66FF >> 6 & 0x3E0 | 31, "violet"
    assert picture(home) == pixels(with_note), "drawn again the same"
    lock(home, 0)
    assert pixels(home.render()) == plain, "the Full removed: the line is whole at the next paint"


def test_another_preset_leaves_nothing_of_it(home):
    """Another preset's rows, and path 2 in use: as if the note had never been there."""
    for layout, blocks in ((LAYOUT, BLOCKS), (ONE_ROW, BLOCKS), (SPLIT_1, FULL)):
        seen = []
        for on in (0, 1):
            hook(home)
            lock(home, on)
            home.grid(ONE_ROW, FULL, 1)
            picture(home)
            lock(home, 0)
            home.grid(layout, blocks, 1)
            seen.append(picture(home))
        assert not differ(*seen)


def test_the_note_is_on_the_chain_focus_view_shows(home):
    """For an empty block, and while the Action menu is open: as with Focus View off; gone with the chain."""
    def walk(on):
        lock(home, 1)
        home.grid(ONE_ROW, FULL, 3)
        focus(home, on)
        home.refresh()
        out = [picture(home, 3)]
        home.select(1)
        scene = picture(home, 3)
        home.tap(hf.ACTION_KEY)
        out.append(picture(home, 3))
        lock(home, 0)
        without = picture(home, 3)
        home.tap(hf.HOME_KEY)
        assert len(differ(out[1], without)) > 400, "the note is there"
        return out, scene, picture(home, 3)
    hook(home)
    off, on = walk(0), walk(1)
    focus(home, 0)
    assert on[0] == off[0]
    assert on[1] == on[2] != off[1], "the scene, without it"


def test_look_a_up_draws_none_and_takes_away_what_stood_there(home):
    """Look A paints through the meter's paint too, and has its own note."""
    stock_hook = home.get(path_note.PAINT_HOOK)
    hook(home)
    home.grid(ONE_ROW, FULL, 1)
    plain = picture(home)
    lock(home, 1)
    assert differ(picture(home), plain)
    try:
        look = look_panel.VA + look_panel.HOOKS["picture"][1]         # (standing in: on to the title row's paint)
        home.mu.mem_write(look, title_row.paint_patch()[title_row.STOCK_PAINT])
        home.put(path_note.PAINT_HOOK, look | 1)
        home.mu.ctl_flush_tb()
        assert pixels(home.render()) == plain, "the note from before Look A started is gone at its first paint"
        assert picture(home) == plain
    finally:
        home.put(path_note.PAINT_HOOK, stock_hook)
        home.mu.ctl_flush_tb()
    assert differ(picture(home), plain)


def test_no_note_in_focus_view_nor_on_a_path_2_of_two_rows(home):
    hook(home)
    lock(home, 0)
    home.grid(ONE_ROW, FULL, 1)
    chain = picture(home)
    home.mu.mem_write(home.meter + CFG + 2, b"\1")
    home.refresh()
    scene = picture(home)
    lock(home, 1)
    assert picture(home) == scene
    home.mu.mem_write(home.meter + CFG + 2, b"\0")
    home.refresh()
    assert differ(picture(home), chain)
    lock(home, 0)
    home.grid(LAYOUT, BLOCKS, 1)
    two = picture(home)
    lock(home, 1)
    assert picture(home) == two
