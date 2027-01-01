"""Unicorn (Cortex-M4) tests of the title row module (m4/title_row.bin): the NAM block title's word and name column.

The module is entered from the title builder's window (title_row.SITE, the two title 2 place calls) and leaves at
title_row.BACK. The stock calls it makes are stubs over a small model of the two title texts: each text has a place
(x, y) and a width of 8 px a character (title 1) or 12 px (title 2); the stock place call puts title 2 at title 1's x +
width + 11, as the stock 0x280cd34c does; the setters do nothing while a long message is up, as the stock ones.
Checks: the word of each NAM type in title 1; the name at one x for the four amp types; the Pedal's name after its word;
the name's right edge within 800 px, shortened with "..."; every other block (other ids, Amp+Cab, a long message up)
only the two replayed calls; r4-r11 and sp kept; the module leaves at BACK.
Needs unicorn; no firmware image."""
import os
import struct
import sys

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                               UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
                               UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nam_shown_emu  # noqa: E402
import nam_store as NS  # noqa: E402
import pictures_settings as P  # noqa: E402
import settings  # noqa: E402
import title_row as TR  # noqa: E402

BLK, NAME, STACK = 0x20300000, 0x20301000, 0x20310000
KEPT = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
        UC_ARM_REG_R11, UC_ARM_REG_SP)
OUTPUT_OF, OUTPUT_ICONS, NONE_ICON = 0x28139BB0, 0x28082DCC, 0x1D6      # which output a block is; the stock's title icons of them
OUTPUT_ICON = [0x1D4, 0x1D4] + [0x300 + k for k in range(2, 13)]
W1, W2 = 8, 12                          # the stubs' widths a character: title 1, title 2


class Row:
    def __init__(self, pid, cat=12, name="TF AC30 G12M 3", before="Amp", message=0, busy=0, sentinel=False, state=None, block=5, output=0, fails=False):
        code = TR.load()[0]
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(TR.HOME, TR.HOME_END - TR.HOME)
        uc.mem_write(TR.HOME, code)
        for lo in (0x28080000, 0x280a0000, 0x280c0000, 0x28100000, 0x28120000, 0x281b0000, 0x20300000):
            uc.mem_map(lo, 0x20000)
        uc.mem_write(OUTPUT_ICONS, struct.pack("<13I", *OUTPUT_ICON))
        self.block, self.output, self.fails = block, output, fails
        uc.mem_write(BLK + 1, struct.pack("<I", pid))
        uc.mem_write(BLK + 12, bytes([cat]))
        uc.mem_write(NAME, name.encode() + b"\0")
        if sentinel:
            uc.mem_write(NAME + 64, b"\xa5" * 4)
        uc.mem_write(TR.MSG_FLAG, bytes([message]))
        uc.mem_write(TR.MSG_WORD, struct.pack("<I", busy))
        uc.mem_write(TR.ICON_A, struct.pack("<I", ICON_ID))
        if state is not None:
            uc.mem_write(TR.HOME + TR.load()[1]["tr_state"], struct.pack("<I", state))
        self.t = {TR.TITLE1: dict(text=before, x=50, y=359), TR.TITLE2: dict(text=name, x=0, y=0)}
        self.calls, self.icon, self.colour = [], None, None
        stubs = {TR.ICON_SET: self._icon, TR.COLOUR1: self._colour, TR.PLACE1: self._place1, TR.PLACE_HALF: lambda: None, TR.SET1: self._set1, TR.SET2: self._set2,
                 TR.POS: self._pos, TR.SIZE: self._size, TR.MOVE: self._move,
                 TR.PRESET_OBJ: lambda: 0x20304000, OUTPUT_OF: self._output}
        for a, f in stubs.items():
            uc.hook_add(UC_HOOK_CODE, self._stub(a, f), begin=a, end=a)
        uc.reg_write(UC_ARM_REG_R6, BLK)
        uc.reg_write(UC_ARM_REG_R9, NAME)
        uc.reg_write(UC_ARM_REG_SP, STACK - 0x100)
        for i, r in enumerate(KEPT[:-1]):
            if r not in (UC_ARM_REG_R6, UC_ARM_REG_R9):
                uc.reg_write(r, 0x1111 * (i + 1) if r != UC_ARM_REG_R5 else block)
        self.before = [uc.reg_read(r) for r in KEPT]
        self.end = None
        uc.hook_add(UC_HOOK_CODE, self._stop, begin=TR.BACK, end=TR.BACK)
        self.build()

    def build(self):
        """The title builder up to the window's end."""
        uc = self.uc
        uc.reg_write(UC_ARM_REG_SP, STACK - 0x100)
        self.place1()                    # (the title builder placed title 2 once already, before the window)
        uc.emu_start(TR.HOME + TR.load()[1]["tr_entry"] | 1, 0, count=200000)
        self.after = [uc.reg_read(r) for r in KEPT]

    def place1(self):
        t1, t2 = self.t[TR.TITLE1], self.t[TR.TITLE2]
        busy = struct.unpack("<I", self.uc.mem_read(TR.MSG_WORD, 4))[0]        # (title 1 hidden: the stock's x 50)
        t2.update(x=50 if busy else t1["x"] + W1 * len(t1["text"]) + 11, y=t1["y"])

    def _stub(self, a, f):
        def hook(uc, address, size, _):
            self.calls.append(a)
            got = f()
            if got is not None:
                uc.reg_write(UC_ARM_REG_R0, got)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        return hook

    def _cstr(self, a):
        b = bytes(self.uc.mem_read(a, 64))
        return b.split(b"\0")[0].decode()

    def _up(self):
        return self.uc.mem_read(TR.MSG_FLAG, 1)[0] or struct.unpack("<I", self.uc.mem_read(TR.MSG_WORD, 4))[0]

    def _place1(self):
        self.place1()

    def _flag(self):
        return self.uc.mem_read(TR.MSG_FLAG, 1)[0]

    def _output(self):
        uc = self.uc
        assert (uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)) == (0x20304000, self.block)
        assert uc.reg_read(UC_ARM_REG_SP) % 8 == 0
        if not self.fails:
            uc.mem_write(uc.reg_read(UC_ARM_REG_R2), bytes([self.output]))
        return 0xFFFFFED3 if self.fails else 0

    def _icon(self):
        if self._up():
            return
        self.icon = self.uc.reg_read(UC_ARM_REG_R0)
        self.uc.mem_write(TR.ICON_A, struct.pack("<H", self.icon))

    def _colour(self):                  # (the texts and the colour: MSG_FLAG alone; the icon: both, 0x280cd274 / 0x280ccd78)
        if self._flag():
            return
        self.colour = self.uc.reg_read(UC_ARM_REG_R0)

    def _set1(self):
        if not self._flag():
            self.t[TR.TITLE1]["text"] = self._cstr(self.uc.reg_read(UC_ARM_REG_R0))

    def _set2(self):
        if not self._flag():
            self.t[TR.TITLE2]["text"] = self._cstr(self.uc.reg_read(UC_ARM_REG_R0))

    def _pos(self):
        t = self.t[self.uc.reg_read(UC_ARM_REG_R1)]
        self.uc.mem_write(self.uc.reg_read(UC_ARM_REG_R0), struct.pack("<ii", t["x"], t["y"]))

    def _size(self):
        w = self.uc.reg_read(UC_ARM_REG_R1)
        t = self.t[w]
        self.uc.mem_write(self.uc.reg_read(UC_ARM_REG_R0),
                          struct.pack("<ii", (W1 if w == TR.TITLE1 else W2) * len(t["text"]), 20))

    def _move(self):
        t = self.t[self.uc.reg_read(UC_ARM_REG_R0)]
        t.update(x=self.uc.reg_read(UC_ARM_REG_R1), y=self.uc.reg_read(UC_ARM_REG_R2))

    def _stop(self, uc, address, size, _):
        self.end = address
        uc.emu_stop()

    def title(self, w):
        return self.t[w]["text"]

    def x2(self):
        return self.t[TR.TITLE2]["x"]


def test_words():
    assert TR.WORDS == {380: "NAM Lite", 383: "NAM Full", 516: "NAM L16", 572: "NAM L14", 768: "NAM Pedal"}
    for pid, word in TR.WORDS.items():
        r = Row(pid)
        assert r.title(TR.TITLE1) == word, pid
        assert r.end == TR.BACK


@pytest.mark.parametrize("pid, cat", [(517, 12), (555, 12), (12, 12), (380, 11), (380, 15), (383, 1)])
def test_other_blocks_untouched(pid, cat):
    r = Row(pid, cat=cat)
    assert r.title(TR.TITLE1) == "Amp"
    assert r.calls == [TR.PLACE1, TR.PLACE_HALF]
    assert r.end == TR.BACK


@pytest.mark.parametrize("block", [9, 19, 29, 39])
def test_an_output_shows_its_own_icon(block):
    """The stock has the output's icon on row B only; None: the cross, as an input's."""
    for k in range(13):
        r = Row(181, cat=17, block=block, output=k)
        assert r.icon == (OUTPUT_ICON[k] if k else NONE_ICON), k
        assert r.title(TR.TITLE1) == "Amp" and r.colour is None and r.after == r.before and r.end == TR.BACK
        assert struct.unpack("<I", r.uc.mem_read(TR.HOME, 4))[0] == 0


def test_an_output_that_cannot_be_read_keeps_the_stock_icon():
    assert [Row(181, cat=17, block=9, output=k, fails=f).icon for k, f in ((5, True), (13, False), (255, False))] == [None] * 3
    r = Row(181, cat=17, block=9, output=5, message=1)
    assert r.icon is None and r.calls == [TR.PLACE1, TR.PLACE_HALF]


def test_column_same_for_amp_types():
    want = 50 + W1 * max(len(TR.WORDS[p]) for p in TR.AMP_IDS) + TR.GAP
    assert {Row(p).x2() for p in TR.AMP_IDS} == {want}


def test_pedal_after_word():
    r = Row(TR.PEDAL_PID)
    assert r.x2() == 50 + W1 * len("NAM Pedal") + 11


@pytest.mark.parametrize("before", ["Distortion", "Amp", "NAM L16"])
@pytest.mark.parametrize("pid", [380, 516, 768])
def test_long_name_fits_after_any_previous_title(before, pid):
    name = "Some Very Long Capture Name That Goes On And On, Mid Shift 3"
    r = Row(pid, name=name, before=before)
    shown = r.title(TR.TITLE2)
    head, tail = shown.split("...")                           # the middle goes, as the stock does it: the ending tells takes apart
    assert name.startswith(head) and name.endswith(tail) and len(tail) == 5
    assert r.x2() + W2 * len(shown) <= TR.RIGHT
    assert r.x2() + W2 * (len(shown) + 1) > TR.RIGHT          # one character more would not fit


def test_short_name_kept():
    r = Row(380, name="AC30")
    assert r.title(TR.TITLE2) == "AC30"


def test_name_already_shortened_by_stock():
    """The stock measures against the title before (a shorter word: too few characters taken out): more of the middle goes,
    the dots stay one set and the ending stays."""
    r = Row(383, name="Some Very Long Capture Name That Goes On And On, Mid S...eak A2")
    shown = r.title(TR.TITLE2)
    assert shown.endswith("...ak A2") and shown.count(".") == 3
    assert r.x2() + W2 * len(shown) <= TR.RIGHT < r.x2() + W2 * (len(shown) + 1)
    assert Row(383, name=shown).title(TR.TITLE2) == shown     # built again: the same


def test_long_message_does_nothing():
    r = Row(380, message=1)
    assert r.calls == [TR.PLACE1, TR.PLACE_HALF]
    assert r.end == TR.BACK


@pytest.mark.parametrize("pid", list(TR.WORDS))
@pytest.mark.parametrize("name", ["AC30", "Some Very Long Capture Name That Goes On And On, Mid Shift 3"])
def test_rebuilt_under_a_timed_message(pid, name):
    """A timed message (MSG_WORD: "DSP Full!", the Version knob's notice) hides the title and the stock shows it again as
    it is then; its setters still take the texts and the colour. A title built meanwhile must be the one built without."""
    r, want = Row(pid, name=name, busy=700), Row(pid, name=name)
    assert (r.t, r.colour) == (want.t, want.colour)
    assert r.end == TR.BACK


@pytest.mark.parametrize("icon, nam", [(TR.AMP_ICON, True), (0x120, False)])
def test_state_under_a_timed_message(icon, nam):
    """The icon's setter ignores the call under a message: a NAM title only when the icon already is the Amp's."""
    r = Row(380)
    r.uc.mem_write(TR.MSG_WORD, struct.pack("<I", 700))
    r.uc.mem_write(TR.ICON_A, struct.pack("<I", icon))
    r.build()
    state = struct.unpack("<I", r.uc.mem_read(TR.HOME + TR.load()[1]["tr_state"], 4))[0]
    assert state == ((TR.AMP_ICON << 16 | 1) if nam else 0)


@pytest.mark.parametrize("pid", [380, 768, 517])
def test_regs_kept(pid):
    r = Row(pid, name="Some Very Long Capture Name That Goes On And On, Mid Shift 3")
    assert r.after == r.before
    assert r.end == TR.BACK


def test_assembled_matches_source():
    pytest.importorskip("ziglang")
    TR.assemble(check=True)


def test_buffer_bounds():
    """A 63-character name (the stock buffer's most) is shortened inside its 64 bytes."""
    name = ("Capture " * 8)[:63]
    r = Row(380, name=name, sentinel=True)
    assert bytes(r.uc.mem_read(NAME + 64, 4)) == b"\xa5" * 4
    assert r.title(TR.TITLE2).count("...") == 1 and r.title(TR.TITLE2).endswith(name[-5:])


STOCK_HXF = os.environ.get("HX_FLOOR_HXF")
needs_stock = pytest.mark.skipif(not STOCK_HXF, reason="HX_FLOOR_HXF (the stock 3.80.0 file) not set")


def stock_image():
    if not STOCK_HXF:
        pytest.skip("HX_FLOOR_HXF (the stock 3.80.0 file) not set")
    import stage_main as sm
    data, _ = sm.pa.load_l6ia_from_any(STOCK_HXF)
    return sm.Image(sm.pa.get_entry_swapped(data, 0))


@needs_stock
def test_install_writes_module_and_window():
    im = stock_image()
    TR.install(im)
    code = TR.load()[0]
    assert im.rd(TR.HOME, len(code)) == code
    assert im.rd(TR.SITE, 8) == TR.site_patch()[TR.SITE]
    assert struct.unpack("<I", im.rd(TR.SITE + 4, 4))[0] == (TR.HOME + TR.load()[1]["tr_entry"]) | 1


@needs_stock
def test_install_refuses_a_taken_home():
    im = stock_image()
    im.wr(TR.HOME + 0x3F0, b"\x01")
    with pytest.raises(SystemExit):
        TR.install(im)


@needs_stock
def test_install_refuses_a_changed_window():
    im = stock_image()
    im.wr(TR.SITE, b"\x00\xbf")
    with pytest.raises(AssertionError):
        TR.install(im)


def notice(pid=380, sub=0x14, param=0, home=1, panel=1, edited=0, found=0, block=7, marks=True,
           cls=6, entry="tr_param", path1=(100, 383), spill=0):
    """tr_param, called as the home view's handler calls the stock's EDITED -> its answer. marks: EDITED must run (once)."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(TR.HOME, TR.HOME_END - TR.HOME)
    uc.mem_write(TR.HOME, TR.load()[0])
    for lo in (0x280c0000, 0x28100000, 0x28140000, 0x28180000, 0x284e0000, 0x20300000):
        uc.mem_map(lo, 0x20000)
    for k in range(32):                                # the core's block records: path 1's from the first, path 2's from 16
        there = path1[k] if k < len(path1) else pid if k == 16 else -1
        uc.mem_write(0x284E03E4 + 0x54 * k, struct.pack("<i", there))
    uc.mem_write(0x2818F624, bytes([spill]))
    event, view = 0x20300800, 0x2818C21C
    uc.mem_write(event, struct.pack("<I2BH4I", 0, cls, sub, 0, block, 0, param, 0))
    uc.mem_write(view, struct.pack("<I", home))
    uc.mem_write(TR.PANEL, bytes([panel]))
    seen = []

    def stub(answer):
        def hook(u, *_):
            assert u.reg_read(UC_ARM_REG_SP) % 8 == 0
            u.reg_write(UC_ARM_REG_R0, answer(u))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return hook

    def became_edited(u):
        seen.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
        return edited

    def desc(u):
        assert u.reg_read(UC_ARM_REG_R1) == block
        u.mem_write(u.reg_read(UC_ARM_REG_R2) + 1, struct.pack("<I", pid))
        return found & 0xFFFFFFFF

    for a, f in {TR.EDITED: became_edited, TR.PRESET_OBJ: lambda u: 0x20304000, TR.BLOCK_DESC: desc}.items():
        uc.hook_add(UC_HOOK_CODE, stub(f), begin=a, end=a)
    keep = {r: 0x1111 * (k + 1) for k, r in enumerate(KEPT[:-1])}
    for r, v in keep.items():
        uc.reg_write(r, v)
    for r, v in ((UC_ARM_REG_R0, view), (UC_ARM_REG_R1, 1), (UC_ARM_REG_R4, event), (UC_ARM_REG_SP, STACK - 0x100),
                 (UC_ARM_REG_LR, 0x20300101)):
        uc.reg_write(r, v)
    keep[UC_ARM_REG_R4] = event
    uc.emu_start(TR.HOME + TR.load()[1][entry] | 1, 0x20300100, count=2000)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x20300100 and uc.reg_read(UC_ARM_REG_SP) == STACK - 0x100
    assert seen == [(view, 1)] * marks and all(uc.reg_read(r) == v for r, v in keep.items())
    return uc.reg_read(UC_ARM_REG_R0)


@pytest.mark.parametrize("pid", sorted(TR.WORDS))
def test_a_nam_blocks_model_paints_the_home_view(pid):
    assert notice(pid) == 1


@pytest.mark.parametrize("kw", [dict(pid=12), dict(pid=0), dict(sub=0x15), dict(sub=0x16), dict(param=1), dict(home=0), dict(panel=0),
                                dict(found=-1)])
def test_other_notices_as_the_stock(kw):
    assert notice(**kw) == 0
    assert notice(edited=1, **kw) == 1


@pytest.mark.parametrize("home", [0, 1])
def test_the_hidden_engines_model_is_no_edit(home):
    """The build sets the Model of NAM Full's hidden block on path 2 itself, as a preset with another capture loads: the
    preset is not edited by that. Every other notice of path 2 marks it as in the stock, and so does the Model while the
    block can be reached (the engine lock is off): Preset Spillover on, or no NAM Full on path 1."""
    import fn1_arm_facts
    engine = fn1_arm_facts.FN6A_PIDS["engine"]
    assert notice(engine, block=21, home=home, edited=1, marks=False) == 0
    assert notice(engine, block=21, home=home, edited=1, marks=False, entry="tr_edit") == 0
    assert notice(engine, block=21, home=home, edited=1, marks=False, path1=(100,) * 15 + (383,)) == 0
    for kw in (dict(pid=engine, param=1), dict(pid=engine, sub=0x15), dict(pid=engine, found=-1), dict(pid=100), dict(pid=380),
               dict(pid=engine, cls=5), dict(pid=engine, spill=1), dict(pid=engine, path1=()),
               dict(pid=engine, path1=(380,) * 16)):
        for entry in ("tr_param", "tr_edit"):
            assert notice(block=21, home=home, edited=1, entry=entry, **kw) == 1
            assert notice(block=21, home=0, edited=0, entry=entry, **kw) == 0


# ---- the title picture: the state the window leaves, the shared lookup, the picture paint hook ----------
ICON_ID = 0x1A5


def state_after(pid, cat=12, message=0, before=0xDEAD):
    r = Row(pid, cat=cat, message=message, state=before)
    return struct.unpack("<I", r.uc.mem_read(TR.HOME + TR.load()[1]["tr_state"], 4))[0]


def test_state_written_by_window():
    assert state_after(380) == TR.AMP_ICON << 16 | 1
    assert state_after(768) == TR.AMP_ICON << 16 | 3                 # bit 1: the Pedal
    assert state_after(12) == 0
    assert state_after(380, cat=11) == 0
    assert state_after(380, message=1) == 0xDEAD          # a long message holds the title: nothing changes


@pytest.mark.parametrize("pid", sorted(TR.WORDS))
def test_window_sets_the_amp_icon_and_nam_colour(pid):
    r = Row(pid)
    assert (r.icon, r.colour) == (TR.AMP_ICON, TR.NAM_COLOUR) == (0x175, 0x7B63FF)


@pytest.mark.parametrize("kw", [dict(pid=12), dict(pid=517), dict(pid=380, cat=11), dict(pid=380, message=1)])
def test_window_leaves_icon_and_colour(kw):
    r = Row(**kw)
    assert (r.icon, r.colour) == (None, None)


ICONS, FB0, FB1 = 0x29A00000, 0x285A3F50, 0x285A3F50 + 0xBB800
SECS = 6


class Pick:
    """tr_picture (Look A calls it at HOME + 4) with the icon store at ICONS; SEL_BLOCK, PRESET_OBJ and PARAM_FN are
    stubs giving the selected block and its Model. pic: the picture's address (0 none), side: what it wrote."""

    def __init__(self, model=5, store=True, table=None, marker=380, pid=380, holds=None, versions=(), unscanned=(), word=0):
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(TR.HOME, TR.HOME_END - TR.HOME)
        uc.mem_write(TR.HOME, TR.load()[0])
        for lo in (0x28100000, 0x28120000, 0x20300000):
            uc.mem_map(lo, 0x20000)
        uc.mem_map(ICONS, 0x40000)
        uc.mem_map(P.AT & ~0xFFF, 0x1000)
        uc.mem_write(P.AT, struct.pack("<I", word))
        if store:
            uc.mem_write(ICONS, struct.pack("<I2H", 0x49505848, 36, 800))
            uc.mem_write(ICONS + 12, struct.pack("<2H", 4, SECS))
            uc.mem_write(ICONS + 1912, struct.pack("<H", marker))
            uc.mem_write(ICONS + 1920, struct.pack("<128H", *[0xFFFF] * 128))
            for m, p in (table or {4: 2}).items():
                uc.mem_write(ICONS + 1920 + 2 * m, struct.pack("<H", p))
        self.model, self.pid = model, pid
        uc.mem_map(0x28140000, 0x20000)
        uc.mem_map(NS.SB, 0x40000)
        if holds is not None:
            nam_shown_emu.store(uc, holds, versions, unscanned=unscanned)
        for a, f in {TR.SEL_BLOCK: self._sel, TR.PRESET_OBJ: self._ctx, TR.PARAM_FN: self._param,
                     TR.BLOCK_DESC: self._desc}.items():
            uc.hook_add(UC_HOOK_CODE, f, begin=a, end=a)
        side_at = 0x20302000
        uc.mem_write(side_at, struct.pack("<I", 0xDEAD))
        uc.reg_write(UC_ARM_REG_R0, side_at)
        uc.reg_write(UC_ARM_REG_SP, STACK - 0x100)
        uc.reg_write(UC_ARM_REG_LR, 0x20300101)
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: u.emu_stop(), begin=0x20300100, end=0x20300100)
        uc.emu_start(TR.HOME + TR.load()[1]["tr_picture"] | 1, 0, count=200000)
        assert uc.reg_read(UC_ARM_REG_SP) == STACK - 0x100 and uc.reg_read(UC_ARM_REG_PC) == 0x20300100
        self.pic = uc.reg_read(UC_ARM_REG_R0)
        self.side = struct.unpack("<I", uc.mem_read(side_at, 4))[0]

    def _ret(self, v=None):
        if v is not None:
            self.uc.reg_write(UC_ARM_REG_R0, v)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def _sel(self, uc, a, s, _):
        self._ret(0x77)

    def _ctx(self, uc, a, s, _):
        self._ret(0x20304000)

    def _desc(self, uc, a, s, _):
        assert uc.reg_read(UC_ARM_REG_R1) == 0x77 and uc.reg_read(UC_ARM_REG_SP) % 8 == 0
        uc.mem_write(uc.reg_read(UC_ARM_REG_R2) + 1, struct.pack("<I", self.pid))
        self._ret(0)

    def _param(self, uc, a, s, _):
        assert uc.reg_read(UC_ARM_REG_R1) == 0x77
        assert struct.unpack("<i", uc.mem_read(uc.reg_read(UC_ARM_REG_R2), 4))[0] == -2
        out = uc.reg_read(UC_ARM_REG_R3)
        uc.mem_write(out, struct.pack("<I", (self.model << 8) & 0xFFFFFFFF) + bytes([self.model >> 24 & 0xFF]))
        self._ret(0)


def test_picture_of_the_capture():
    p = Pick(model=5, table={4: 2})
    assert (p.pic, p.side) == (ICONS + 5120 + 2 * SECS * 512, 36)


@pytest.mark.parametrize("kw", [dict(store=False), dict(model=6), dict(model=0), dict(model=129),
                                dict(table={4: 9}), dict(marker=0)])
def test_no_picture_without_a_capture_picture(kw):
    """No store, no marker, no Model in 1..128, no table entry, an entry past the pictures: 0, and Look A keeps the
    stock icon (the IR path's squiggle)."""
    assert Pick(**kw).pic == 0


@pytest.mark.parametrize("pid", sorted(TR.WORDS))
def test_the_title_picture_is_of_a_capture_the_block_plays(pid):
    """With the capture store: an empty number or another type's capture gives none, one not read yet keeps it, a version
    the block plays counts."""
    for what in nam_shown_emu.KIND:
        assert bool(Pick(pid=pid, holds={5: what}).pic) == (what in nam_shown_emu.PLAYS[pid]), what
    assert Pick(pid=pid, holds={4: "lite", 6: "full"}).pic == 0
    assert Pick(pid=pid, holds={5: None}).pic
    assert bool(Pick(pid=pid, holds={}, versions={5: [3]}).pic) == (pid == 572)
    assert bool(Pick(pid=pid, holds={}, versions={5: [4]}).pic) == (pid == 768)


import nam_title_art as ART                                       # noqa: E402

MASKS = ART.load()
FRAME0 = TR.HOME_VIEW + 0x64


def tc(f):
    """tc_colour: NAM's colour at strength f of 29, RGB555."""
    c = TR.NAM_COLOUR
    return (c >> 16 & 255) * f // 232 << 10 | (c >> 8 & 255) * f // 232 << 5 | (c & 255) * f // 232


def rgb(r, g, b):
    return r << 10 | g << 5 | b


class After:
    """tr_after(canvas, widget) after the stock paint left `paint` in the widget's rect. The block frames: BLOCK_DESC
    gives each block id's preset id (pids), the icon store (store=True) a picture for Model 5 only; PARAM_FN gives
    every block Model `model`."""

    def __init__(self, widget, canvas=FB0, state=TR.AMP_ICON << 16 | 1, icon_id=TR.AMP_ICON, shown=1, rect=None,
                 paint=None, pids=None, store=False, model=6, desc_ok=True, pic=0, holds=None, word=0):
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(TR.HOME, TR.HOME_END - TR.HOME)
        uc.mem_write(TR.HOME, TR.load()[0])
        uc.mem_write(TR.HOME, struct.pack("<I", state))
        for lo in (0x28100000, 0x28120000, 0x28140000, 0x28180000, 0x281a0000, 0x20300000):
            uc.mem_map(lo, 0x20000)
        uc.mem_map(0x285A0000, 0x180000)
        uc.mem_map(P.AT & ~0xFFF, 0x1000)
        uc.mem_write(P.AT, struct.pack("<I", word))
        uc.mem_map(ICONS, 0x40000)
        uc.mem_map(NS.SB, 0x40000)
        if holds is not None:
            nam_shown_emu.store(uc, holds)
        uc.mem_map(0x280D0000, 0x10000)                     # the stock's tile pictures (TILE_PICTURES), as shipped
        uc.mem_write(TR.TILE_PICTURES, stock_image().rd(TR.TILE_PICTURES, 24 * 19))
        if store:
            uc.mem_write(ICONS, struct.pack("<I2H", 0x49505848, 36, 800))
            uc.mem_write(ICONS + 12, struct.pack("<2H", 4, SECS))
            uc.mem_write(ICONS + 1912, struct.pack("<H", 380))
            uc.mem_write(ICONS + 1920, struct.pack("<128H", *[0xFFFF] * 128))
            uc.mem_write(ICONS + 1920 + 2 * 4, struct.pack("<H", 1))
        uc.mem_write(TR.ICON_A, struct.pack("<H", icon_id))
        x, y, w, h, anchor = rect or ((25, 359, 28, 28, 1) if widget == TR.ICON_A else (100, 100, 48, 48, 0))
        uc.mem_write(widget + 0xC, struct.pack("<4I", x, y, w, h))
        uc.mem_write(widget + 0x1C, bytes([anchor, shown]))
        if widget != TR.ICON_A:                             # a frame's picture: +0 / +4 its id (a NAM block's: 0 on,
            uc.mem_write(widget, struct.pack("<2iI", pic, pic, 0xFFFFFFFF))     # 9 bypassed), +8 no tint (as on the unit)
        self.canvas, self.pids, self.model, self.desc_ok, self.steps = canvas, pids or {}, model, desc_ok, 0
        if canvas in (FB0, FB1):
            uc.mem_write(canvas, bytes(800 * 480 * 2))
        if widget == TR.ICON_A:
            self.left, self.top, self.w, self.h = x - (anchor % 3) * w // 2, y - (anchor // 3) * h // 2, w, h
        else:
            self.left, self.top, self.w, self.h = x - (anchor % 3) * w // 2 + w // 2 - 19, \
                y - (anchor // 3) * h // 2 + h // 2 - 19 - (8 if h == 68 else 0), 38, 38
        if paint and canvas in (FB0, FB1):
            for j in range(self.h):
                for i in range(self.w):
                    self.put(i, j, paint(i, j))
        self.before = self.read()
        for a, f in {TR.PRESET_OBJ: self._ctx, TR.BLOCK_DESC: self._desc, TR.SEL_BLOCK: self._sel,
                     TR.PARAM_FN: self._param}.items():
            uc.hook_add(UC_HOOK_CODE, f, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, self._count, begin=TR.HOME, end=TR.HOME_END)
        uc.reg_write(UC_ARM_REG_R0, canvas)
        uc.reg_write(UC_ARM_REG_R1, widget)
        uc.reg_write(UC_ARM_REG_SP, STACK - 0x100)
        uc.reg_write(UC_ARM_REG_LR, 0x20300101)
        for i, r in enumerate(KEPT[:-1]):
            uc.reg_write(r, 0x2222 * (i + 1))
        kept = [uc.reg_read(r) for r in KEPT]
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: u.emu_stop(), begin=0x20300100, end=0x20300100)
        uc.emu_start(TR.HOME + TR.load()[1]["tr_after_v"] | 1, 0, count=3000000)
        assert uc.reg_read(UC_ARM_REG_PC) == 0x20300100 and [uc.reg_read(r) for r in KEPT] == kept

    def _count(self, uc, a, s, _):
        self.steps += 1

    def _ret(self, v=None):
        if v is not None:
            self.uc.reg_write(UC_ARM_REG_R0, v & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def _ctx(self, uc, a, s, _):
        self._ret(0x20304000)

    def _sel(self, uc, a, s, _):
        self._ret(0x77)

    def _desc(self, uc, a, s, _):
        assert uc.reg_read(UC_ARM_REG_R0) == 0x20304000
        bid, out = uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2)
        assert bytes(uc.mem_read(out, 52)) == bytes(52)
        pid = self.pids.get(bid, 12)
        uc.mem_write(out, bytes([0]) + struct.pack("<I", pid))
        self._ret(0 if self.desc_ok else -1)

    def _param(self, uc, a, s, _):
        out = uc.reg_read(UC_ARM_REG_R3)
        uc.mem_write(out, struct.pack("<I", (self.model << 8) & 0xFFFFFFFF) + bytes([self.model >> 24 & 0xFF]))
        self._ret(0)

    def at(self, i, j):
        return self.canvas + 2 * ((self.top + j) * 800 + self.left + i)

    def put(self, i, j, v):
        self.uc.mem_write(self.at(i, j), struct.pack("<H", v))

    def read(self):
        if self.canvas not in (FB0, FB1):
            return None
        return [struct.unpack("<H", self.uc.mem_read(self.at(i, j), 2))[0] for j in range(self.h) for i in range(self.w)]


def amp_icon(i, j):                          # the stock Amp icon, as drawn: full red, a darker red edge, black
    return rgb(29, 3, 4) if (i + j) % 3 == 0 else rgb(8, 0, 0) if (i + j) % 3 == 1 else 0


class Favorite(After):
    """a row's icon of the Favorites list: `favs` the favorites' preset ids, `first` the view's first row"""

    def __init__(self, row, favs, first=0, icon=TR.AMP_ICON, **kw):
        self.favs, self.first = favs, first
        super().__init__(TR.FAV_ICONS + 0x24 * row, rect=(273, 25 + 39 * row, 38, 38, 1), pic=icon, state=0, **kw)

    def _count(self, uc, a, s, _):
        if not self.steps:
            uc.mem_map(0x280B0000, 0x10000)
            uc.mem_write(TR.FAV_FIRST, bytes([self.first]))
            for at, f in ((TR.FAV_STORE, lambda *_: self._ret(0x20305000)), (TR.FAV_COUNT, self._many),
                          (TR.FAV_DESC, self._favorite)):
                uc.hook_add(UC_HOOK_CODE, f, begin=at, end=at)
        super()._count(uc, a, s, _)

    def _many(self, uc, *_):
        assert uc.reg_read(UC_ARM_REG_R0) == 0x20305000 and uc.reg_read(UC_ARM_REG_SP) % 8 == 0
        self._ret(len(self.favs))

    def _favorite(self, uc, *_):
        assert uc.reg_read(UC_ARM_REG_R0) == 0x20305000 and uc.reg_read(UC_ARM_REG_SP) % 8 == 0
        i, out = uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2)
        uc.mem_write(out, bytes(1) + struct.pack("<I", self.favs[i]) + bytes(47))
        self._ret(0)


def test_favorites_of_nam_blocks_have_nam_icons():
    amp, stock = TR.AMP_IDS[0], 100
    icon = [tc(29) if (i + j) % 3 == 0 else 0 for j in range(38) for i in range(38)]
    pedal = [tc(29) if p else 0 for row in MASKS[ART.PEDAL - 1] for p in row]       # the chain tile's: it fills the icon
    for pid in TR.AMP_IDS:
        assert Favorite(0, [pid], paint=amp_icon).read() == icon, pid
    assert Favorite(1, [stock, TR.PEDAL_PID], paint=amp_icon).read() == pedal != icon
    few = [amp if i == 3 else stock for i in range(7)]
    many = [amp if i == 5 else stock for i in range(12)]
    for row in range(7):                                    # up to seven: from the first, whatever the view's row says
        a = Favorite(row, few, first=2, paint=amp_icon)
        assert (a.read() == icon) if row == 3 else (a.read() == a.before), row
    for row in range(8):                                    # more: from the view's first row
        a = Favorite(row, many, first=2, paint=amp_icon)
        assert (a.read() == icon) if row == 3 else (a.read() == a.before), row


def test_other_favorites_as_before():
    amp = TR.AMP_IDS[0]
    for a in (Favorite(0, [amp], icon=0x17C, paint=amp_icon),       # greyed: no room for it
              Favorite(0, [amp], shown=0, paint=amp_icon),
              Favorite(1, [amp], paint=amp_icon),                   # a row past the last favorite
              Favorite(0, [100], paint=amp_icon)):
        assert a.read() == a.before
    Favorite(0, [amp], canvas=0x20302000)                           # not a frame


def test_title_amp_icon_in_nam_colour():
    a = After(TR.ICON_A, paint=amp_icon)
    want = [tc(29) if (i + j) % 3 == 0 else 0 for j in range(28) for i in range(28)]
    assert a.read() == want and tc(29) == rgb(15, 12, 31)


@pytest.mark.parametrize("bits,like", [(4, 1), (6, 3)])
def test_title_of_a_waiting_nam_model(bits, like):
    """Bit 2, a NAM model that waits (the browsing settings' title): drawn as a loaded one's icon."""
    shots = [After(TR.ICON_A, state=TR.AMP_ICON << 16 | b, paint=amp_icon) for b in (bits, like)]
    assert any(shots[0].read()) and shots[0].read() == shots[1].read()


def test_title_pedal_outline():
    """Pixel for pixel in the icon's rect (30 x 23 with Look A, at 10, 303): no line lost or doubled, the drawing's top
    on the letters' top (y 306), its right edge 12 px before them (x 50)."""
    a = After(TR.ICON_A, state=TR.AMP_ICON << 16 | 3, paint=amp_icon, rect=(25, 303, 30, 23, 1))
    m = MASKS[ART.PEDAL]
    assert a.read() == [tc(29) if m[1 + j][1 + i] else 0 for j in range(23) for i in range(30)]
    lit = [(10 + i, 303 + j) for j in range(23) for i in range(30) if m[1 + j][1 + i]]
    assert len(lit) == sum(map(sum, m)), "all of it is inside the rect"
    assert (min(y for _, y in lit), max(y for _, y in lit), max(x for x, _ in lit)) == (306, 325, 38)


@pytest.mark.parametrize("kw", [dict(state=0), dict(state=0x1A4 << 16 | 1), dict(icon_id=0x1BB), dict(shown=0),
                                dict(canvas=0x20308000), dict(rect=(25, 359, 0, 28, 1)), dict(rect=(25, 359, 28, 38, 1)),
                                dict(rect=(25, 359, 28, 28, 9))])
def test_title_left_alone(kw):
    a = After(TR.ICON_A, paint=amp_icon, **kw)
    assert a.read() == a.before


def slot_widget(path, slot):
    return FRAME0 + 0x4C0 * path + 0x4C * slot


def block_id(path, slot):
    return 10 * (2 * path + slot // 8) + slot % 8 + 1


def stock_box(f):
    return lambda i, j: rgb(f, f * 3 // 29, f * 4 // 29) if 3 <= i < 35 and j in (8, 9, 30, 31) else 0


@pytest.mark.parametrize("pid, k", [(380, 0), (383, 1), (516, 2), (572, 3), (768, ART.PEDAL_NAM)])
@pytest.mark.parametrize("path, slot", [(0, 0), (1, 13)])
def test_tile_drawing(pid, k, path, slot):
    a = After(slot_widget(path, slot), pids={block_id(path, slot): pid}, paint=stock_box(29))
    assert a.read() == [tc(29) if MASKS[k][j][i] else 0 for j in range(38) for i in range(38)]


@pytest.mark.parametrize("pic, f", [(0x0, 29), (0x7, 29), (0xA, 29), (0x9, 11), (0x8, 11), (0xB, 11), (0x16, 29),
                                    (0x17, 29), (0x1, 29)])
def test_tile_dimmed_as_the_stock(pic, f):
    """The frame's picture is one of the stock's six for its category (TILE_PICTURES, the Amp row: plain, selected and
    other-row tiles, on 0x0 / 0x7 / 0xA, bypassed 0x9 / 0x8 / 0xB; read on the unit: 1A 0 -> 9, 1B 0xA -> 0xB; the tint
    at +8 stays none): bypassed, the stock tiles' dimming, about 39 % (Delay 255 -> 99), whatever pixels the stock left;
    else (another category's pictures included) full colour."""
    assert struct.unpack("<6I", stock_image().rd(TR.TILE_PICTURES + 24 * TR.AMP_ROW, 24)) == (0, 7, 0xA, 9, 8, 0xB)
    a = After(slot_widget(0, 2), pids={block_id(0, 2): 380}, paint=stock_box(23), pic=pic)
    assert set(a.read()) == {0, tc(f)}


def test_tile_of_the_lifted_block():
    a = After(slot_widget(0, 3), pids={block_id(0, 3): 383}, rect=(100, 100, 52, 68, 0), paint=stock_box(29))
    assert a.read() == [tc(29) if MASKS[1][j][i] else 0 for j in range(38) for i in range(38)]


@pytest.mark.parametrize("kw", [dict(pids={1: 12}), dict(pids={1: 517}), dict(pids={1: 380}, store=True, model=5),
                                dict(pids={1: 380}, desc_ok=False), dict(pids={1: 380}, shown=0),
                                dict(pids={1: 380}, canvas=0x20308000), dict(pids={1: 380}, paint=lambda i, j: 0)])
def test_tile_left_alone(kw):
    """A stock block, 517, a capture with a picture (fe_hook draws it), no block, hidden, off screen, nothing drawn."""
    kw.setdefault("paint", stock_box(29))
    a = After(slot_widget(0, 0), **kw)
    assert a.read() == a.before


PICTURES_OFF = settings.PACK_WORD | 1 << P.LSB


@pytest.mark.parametrize("word, off", [(PICTURES_OFF, 1), (settings.PACK_WORD, 0), (0, 0), (1 << P.LSB, 0), (0xFFFFFFFF, 0)])
def test_block_pictures_off(word, off):
    """A capture with a picture: the tile (the lifted block's too) and the title show its type's drawing, as with none."""
    assert (Pick(word=word).pic == 0) == off
    for rect in (None, (100, 100, 52, 68, 0)):
        a = After(slot_widget(0, 3), pids={block_id(0, 3): 383}, rect=rect, paint=stock_box(29), store=True, model=5, word=word)
        assert a.read() == ([tc(29) if MASKS[1][j][i] else 0 for j in range(38) for i in range(38)] if off else a.before)


@pytest.mark.parametrize("model", [1, 8, 9, 32, 33, 100, 128])
def test_a_picture_stays_until_the_numbers_versions_are_read(model):
    """A Lite 14 block at a number with a Full and a Lite 14 version, after a start: the names come first."""
    kw = dict(pid=572, model=model, table={model - 1: 2}, holds={model: "full"})
    assert Pick(unscanned=[model], **kw).pic and Pick(versions={model: [3]}, **kw).pic
    assert not Pick(unscanned=[n for n in range(1, 129) if n != model], **kw).pic
    assert not Pick(unscanned=[model], **dict(kw, pid=383, holds={model: "lite"})).pic       # (a Full plays no version)


def test_the_scan_bits_are_where_the_store_feed_keeps_them():
    s = open(os.path.join(TR.M4, "nam_afb.s"), encoding="utf-8").read()
    assert ".equ V_SCAN, 0x180" in s and TR.preamble().count(".equ V_SCAN, 0x180") == 1


def test_a_build_whose_numbers_are_ir_slots_keeps_every_picture(monkeypatch):
    """title_row.blob(store=False): the store's state, there or left in RAM, says nothing about a Model that is an IR slot."""
    code, syms = TR.load()
    monkeypatch.setattr(TR, "load", lambda b=TR.blob(store=False)[:len(code)]: (b, syms))
    assert Pick(holds={}).pic and Pick(holds={5: "full"}).pic


def test_tile_of_a_number_the_block_cannot_play():
    """With the capture store, a number that is empty or holds another type's capture: the type's drawing, though the
    icon store has a picture for the number (fe_hook leaves that one out too)."""
    for holds, picture in (({}, False), ({5: "full"}, False), ({5: "pedal"}, False), ({5: "l16"}, True), ({5: None}, True)):
        a = After(slot_widget(0, 0), pids={1: 516}, store=True, model=5, holds=holds, paint=stock_box(29))
        want = a.before if picture else [tc(29) if MASKS[2][j][i] else 0 for j in range(38) for i in range(38)]
        assert a.read() == want, holds


@pytest.mark.parametrize("w", [FRAME0 + 2, FRAME0 + 0x980, FRAME0 - 0x4C, TR.ICON_A + 0x24, 0x20302000])
def test_other_widgets_cost_a_few_steps(w):
    a = After(w, pids={b: 380 for b in range(1, 40)}, rect=(100, 100, 48, 48, 0), paint=stock_box(29))
    assert a.read() == a.before
    if w != FRAME0 + 2:
        assert a.steps <= 13, a.steps                              # the head's branch, then three compares


def test_card_pictures():
    for k in range(ART.PEDAL + 1):
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(TR.HOME, TR.HOME_END - TR.HOME)
        uc.mem_write(TR.HOME, TR.load()[0])
        uc.mem_map(0x20300000, 0x20000)
        uc.reg_write(UC_ARM_REG_R0, k)
        uc.reg_write(UC_ARM_REG_R1, 0x20310000)
        uc.reg_write(UC_ARM_REG_SP, STACK - 0x100)
        uc.reg_write(UC_ARM_REG_LR, 0x20300101)
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, _: u.emu_stop(), begin=0x20300100, end=0x20300100)
        uc.emu_start(TR.HOME + TR.load()[1]["tr_card_v"] | 1, 0, count=1000000)
        got = struct.unpack("<1296H", uc.mem_read(0x20310000, 2592))
        assert list(got) == [tc(29) if MASKS[k][1 + j][1 + i] else 0 for j in range(36) for i in range(36)], k


def test_art_file():
    assert len(open(ART.BIN, "rb").read()) == ART.MASKS * ART.SIDE * ART.ROW == 1140
    for k, m in enumerate(MASKS):
        assert sum(map(sum, m)) > 100, k
        assert not any(m[0]) and not any(m[-1]) and not any(r[0] or r[-1] for r in m), "a 1-pixel margin"
    assert len({str(m) for m in MASKS}) == ART.MASKS


def test_art_file_matches_its_drawing():
    try:
        import look_header
        if not os.path.exists(look_header.font_path()):
            pytest.skip("no Roboto-Bold.ttf")
    except Exception:
        pytest.skip("no font")
    assert ART.pack(ART.draw()) == open(ART.BIN, "rb").read()


def test_home_holds_only_the_module():
    code, syms = TR.load()
    assert TR.HOME_END - TR.HOME == 0x1000 and len(code) <= TR.HOME_END - TR.HOME
    assert TR.blob() == code + bytes(TR.HOME_END - TR.HOME - len(code))
    assert not hasattr(TR, "fallback") and not hasattr(TR, "FALLBACK_OFF")


@needs_stock
def test_install_hooks_the_picture_paint():
    im = stock_image()
    TR.install(im)
    assert im.rd(TR.STOCK_PAINT, 8) == TR.paint_patch()[TR.STOCK_PAINT]
    assert im.rd(TR.HOME, TR.HOME_END - TR.HOME) == TR.blob()
    assert im.rd(TR.SITE, 8) == TR.site_patch()[TR.SITE]


def test_look_a_takes_the_hook_when_it_starts():
    """The image keeps the hook (NAM's icons with the stock's screens); Look A's boot code looks for exactly these bytes."""
    import look_boot
    import look_panel
    assert look_boot.resting()["picture"] == TR.paint_patch()[TR.STOCK_PAINT]
    assert look_panel.HOOKS["picture"][0] == TR.STOCK_PAINT


# ---- every mix carries it (never optional, no switch of any kind) ------------------------------------------
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def calls_under_no_if(path, func, call):
    """The calls `call` (dotted) in function `func` (None: the module) of the file at path, each with whether any `if`
    (or conditional expression, loop or try) encloses it inside that function."""
    import ast
    tree = ast.parse(open(path, encoding="utf-8").read())
    scope = tree if func is None else next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == func)
    found = []

    def walk(node, guarded):
        for child in ast.iter_child_nodes(node):
            g = guarded or isinstance(node, (ast.If, ast.IfExp, ast.For, ast.While, ast.Try, ast.With))
            if isinstance(child, ast.Call) and ast.unparse(child.func) == call:
                found.append(g)
            walk(child, g)
    walk(scope, False)
    return found


def test_every_mix_carries_it():
    import build_floor2
    mixes = build_floor2.page_mixes()
    assert len(mixes) == 196
    # every build: stage_main installs the module, the window and the picture hook with no condition
    assert calls_under_no_if(os.path.join(ROOT, "helix-floor/floor/stage_main.py"), None, "title_row.install") == [False]
    # Look A mixes: the hook stays in the image; Look A takes its place at start-up and draws the picture through tr_picture in every one of its parts
    import json
    import re
    import stage_look
    m4 = os.path.join(ROOT, "helix-floor/floor/m4")
    src = open(os.path.join(m4, "look_panel.c"), encoding="utf-8").read()
    assert f"#define TR_STATE {TR.HOME:#x}u" in src and f"#define TR_PICTURE ((u32 (*)(int *))({TR.HOME + 4:#x}u + 1))" in src
    depth, uses = 0, 0                                  # the NAM picture lines sit outside every #if: in each variant
    for line in src.splitlines():
        if re.match(r"\s*#\s*if", line):
            depth += 1
        elif re.match(r"\s*#\s*endif", line):
            depth -= 1
        elif "TR_PICTURE(" in line or "R32(TR_STATE)" in line:
            assert depth == 0, line
            uses += 1
    assert uses == 2
    assert "m4/look_panel.c" in stage_look.SOURCES
    manifests = [f for f in os.listdir(m4) if re.fullmatch(r"look_a(_\w+)?\.json", f)]
    assert len(manifests) == 1 + 2 * 4                  # the default parts and the 4 variants, each with browsing too
    for f in manifests:
        man = json.load(open(os.path.join(m4, f), encoding="utf-8"))
        assert man["sources"] == stage_look.sources_md5(), f"m4/{f} was not built from the sources as they are now"
    assert all("L" not in m or "M" in m for m in mixes)               # (Look A mixes have the icon store too)
    # the web builder fetches it all; no switch names it anywhere
    worker = open(os.path.join(ROOT, "floor-web/floor-worker.js"), encoding="utf-8").read()
    sources = worker.split("var SOURCES ")[1].split("];")[0]
    for f in ("title_row.py", "m4/title_row.bin", "m4/title_row.json", "nam_title_art.py", "m4/title_art.bin"):
        assert f'"helix-floor/floor/{f}"' in sources, f
    for path in ("floor-web/floor-worker.js", "helix-floor/floor/build_floor2.py", "helix-floor/floor/stage_main.py",
                 "helix-floor/floor/stage_look.py", "helix-floor/floor/title_row.py"):
        import re
        names = set(re.findall(r"\b((?:NAM|LOOK|HX)_[A-Z0-9_]*(?:TITLE|ICON|ROW)[A-Z0-9_]*)\b",
                               open(os.path.join(ROOT, path), encoding="utf-8").read()))
        assert names <= {"NAM_STORE_TITLE", "NAM_CAPTURE_ICONS", "NAM_ICON_PIX", "NAM_KEY_TITLE"}, (path, names)    # (the last: the Sidechain blocks' own)
    assert "environ" not in open(TR.__file__, encoding="utf-8").read(), "title_row.py reads no switch"


def test_module_bin_is_not_ignored():
    """m4/title_row.bin is read by every build (and fetched by the web builder): git must not ignore it."""
    import subprocess
    r = subprocess.run(["git", "check-ignore", "-q", TR.BIN], cwd=os.path.dirname(TR.BIN))
    assert r.returncode == 1, "m4/title_row.bin is git-ignored"
