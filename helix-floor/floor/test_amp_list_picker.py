"""NAM captures in Browsing's block picker (browse_picker.c) with Blocks on Click or a delay, on a built image with the
amp list (NAM_AMP_LIST=1) and Browsing (BROWSE=1): the picker rig of test_browse_picker.py on the image's own modules,
the amp list filled from a made-up name cache (four Lite 16 captures, numbers 3, 10, 12, 15).

Every capture of one block type shares its preset id, so the stock's block description names the first entry with the
block's id as the loaded one. Browsing asks it: before al_desc the waiting card's "loaded" highlight was on the first
capture, and after a held load its check (loaded == the item) failed, so it put the highlight and the cursor back on
the first capture (the Floor, 2026-12-19). al_desc answers Browsing's calls with the capture at the block's Model.

  HX_FLOOR_HXF=<stock 3.80 .hxf> BROWSE_IMAGE_HXF=<a BROWSE=1 NAM_AMP_LIST=1 build> python -m pytest test_amp_list_picker.py
  (PYTHONPATH with zig 0.17.1: the rig compiles Browsing's module to compare it with the image's own.)
"""
import functools
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
IMAGE = os.environ.get("AMPLIST_BROWSE_HXF") or os.environ.get("BROWSE_IMAGE_HXF")
if not (os.environ.get("HX_FLOOR_HXF") and IMAGE and os.path.exists(IMAGE)):
    pytest.skip("needs HX_FLOOR_HXF and BROWSE_IMAGE_HXF (a build with the amp list and Browsing)", allow_module_level=True)
import amp_list as al  # noqa: E402
import nam_store as NS  # noqa: E402
import test_browse_core as core  # noqa: E402
import test_browse_picker as P  # noqa: E402

CAPS = {3: "FNDR BFDRI", 10: "BRIT50 Plexi", 12: "FNDR BFSR", 15: "EVH 5150"}   # Lite 16 captures, in list order
PEDALS = {5: "Klon", 7: "TS808"}         # two Pedal captures: after the Lite ones
LITE16 = 516
FOLDER, COUNT = al.FOLDER_PTR, al.FOLDER_PTR + 0x130
HOME, MODELS_NODE, STARTED = 0x2818C21C, 0x28175358, 0x28185320
CALLER = 0x2805F000                     # a stub in Browsing's range (past its module) that calls the description


class Rig:
    def __init__(self, r):
        self.r = r
        self.syms = al.load()[1]
        self.base = self.u32(al.AL_VENEER + 4) - self.syms["al_pic_r4"] - 1
        self.data = self.base + self.syms["al_data"]

    def u32(self, a):
        return struct.unpack("<I", self.r.read(a, 4))[0]

    def names(self):
        """the list as the folder shows it now (a tab's part while the models are open)"""
        e, n = self.u32(FOLDER), self.u32(COUNT)
        return [self.r.read(e + 48 * i + 0xE, 16).split(b"\0")[0].decode() for i in range(n)]

    def desc_n(self, block=1):
        """the block's entry as Browsing's module is told it (its call of the description)"""
        r = self.r
        out = P.SCRATCH + 0x300
        r.mu.mem_write(out, bytes(0x34))
        assert r.quiet(CALLER, r.quiet(0x28114A1C), block, out) == 0
        return struct.unpack("<I", r.read(out + 0x10, 4))[0]


@functools.lru_cache(None)
def started(pedals=0, many=False, rig=P.Picking, more=()):
    """pedals: how many of PEDALS are stored; more: other captures, (number, state's kind and class bits, name)"""
    caps = {**CAPS, **dict(list(PEDALS.items())[:pedals])} if pedals else {n: f"Cap {n:02d}" for n in range(20, 40)} if many else CAPS
    r = rig(core.Own(IMAGE))
    g = Rig(r)
    if not g.u32(g.data + al.D["RET4"]) or not g.u32(g.data + al.D["OLDDESC"]):
        pytest.skip("the image has no al_desc (built before it, or without Browsing's picker)")
    for n in range(1, NS.NCAP + 1):
        state = (NS.TITLE_STATE["NAMED"] | (2 << 2 if n in PEDALS else 1 << 2 | 1 << 4)) if n in caps else NS.TITLE_STATE["EMPTY"]
        name = caps.get(n, "")
        for at, bits, other in more:
            if at == n:
                state, name = NS.TITLE_STATE["NAMED"] | bits, other
        r.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", NS.TITLE_TAG << 24 | 1 << 8 | state)
                       + name.encode().ljust(60, b"\0"))
    r.put(NS.SB, NS.FN6C_MAGIC)
    r.put(NS.SB + NS.SB_OFF["TREADY"], 1)
    r.put(g.data + al.D["KSTATE"], 1)                   # the kind table read: none (no groups)
    r.put(COUNT, g.u32(g.data + al.D["NTYPES"]))        # (the rig's folder shows every type: as the build hides them)
    keep = [(a, r.read(a, 4)) for a in (HOME, MODELS_NODE, STARTED)]
    r.put(HOME, 1)
    r.put(MODELS_NODE, 0)
    r.mu.mem_write(STARTED + 1, b"\x01")
    assert r.call(g.base + g.syms["al_fill"]) == 1
    for a, v in keep:
        r.mu.mem_write(a, v)
    assert more or g.names()[:len(caps)] == list(caps.values())
    r.mu.mem_write(CALLER, bytes.fromhex("10b5 014c a047 10bd") + struct.pack("<I", 0x28148CCD))
    return r.keep()


@pytest.fixture
def rig():
    return Rig(started().back_to_start())


def number(g):
    """the block's Model (parameter 0), as the block title reads it"""
    r = g.r
    r.mu.mem_write(P.SCRATCH + 0x340, struct.pack("<I", 0xFFFFFFFE) + bytes(20))
    r.quiet(0x2813AAB8, r.quiet(0x28114A1C), 1, P.SCRATCH + 0x340, P.SCRATCH + 0x34C)
    return struct.unpack_from("<I", r.read(P.SCRATCH + 0x34C, 8), 1)[0]


def turn(g, by):
    """the Model knob, by so many"""
    r, code, query = g.r, P.SCRATCH + 0x400, P.SCRATCH + 0x340
    r.mu.mem_write(query, (0xFFFFFFFE).to_bytes(4, "little") + bytes(20))
    # push {r4, lr}; sub sp, #8; movs r4, #0; str r4, [sp]; ldr r4, [pc, #4]; blx r4; add sp, #8; pop {r4, pc}
    r.mu.mem_write(code, bytes.fromhex("10b5 82b0 0024 0094 014c a047 02b0 10bd") + (0x2814B135).to_bytes(4, "little"))
    r.quiet(code, r.quiet(0x28114A1C), 1, query, by & 0xFFFFFFFF)


def tabs(g):
    """These are Look A's own (its grid, with the NAM bar's tabs): the stock's list is one whole list."""
    if not g.r.look_a:
        pytest.skip("Look A's tabs")


def holding_brit50(g):
    """block 1 a NAM Lite 16 with capture 10, loaded as Default does (each step loads), the picker closed"""
    r = g.r
    r.set("now", 3000)
    r.assign(1, 12, 2, 4)                               # a plain NAM block, its list opens on the Blocks tab
    r.open(1).tick(3)
    keys = (P.UP, P.LEFT, P.DOWN, P.RIGHT)              # the bar, the captures' tab, its first, the next: loads 10
    for key in keys if r.look_a else [P.UP] * (r.cursor()[1][2] - 1):       # (the stock's list: up to it)
        r.press(key)
        r.tick(3)
    assert number(g) == 10 and r.cursor() == (P.MODELS, (12, 2, 1))
    r.press(P.JOY_PRESS)
    r.tick(3)
    assert r.view() == 0
    return g


@pytest.mark.parametrize("mode", ["click", 1000])
def test_the_loaded_capture_is_the_one_at_the_blocks_model(rig, mode):
    r = holding_brit50(rig).r
    r.set(mode, 3000)
    r.open(1).tick(3)
    assert r.cursor() == (P.MODELS, (12, 2, 1)) and rig.names()[:4] == list(CAPS.values())
    assert r.marks() == (0, 1), "the loaded highlight is not on BRIT50 (10)"
    r.step(1).tick(3)
    assert r.cursor() == (P.MODELS, (12, 2, 2)) and r.waiting() is not None
    assert r.marks() == (1, 1), "while FNDR BFSR waits, the loaded one shown is not BRIT50"
    assert number(rig) == 10
    if mode == "click":
        r.press(P.JOY_PRESS)
        r.tick(3)
    else:
        r.tick(150)
    assert number(rig) == 12, "the wait did not load capture 12"
    assert r.waiting() is None and r.view() == 1
    assert r.cursor() == (P.MODELS, (12, 2, 2)), "the cursor went back after the load"
    assert r.marks() == (0, 2), "the loaded highlight is not on the card just loaded"
    r.tick(50)
    assert r.cursor() == (P.MODELS, (12, 2, 2)) and r.marks() == (0, 2)
    r.step(-1).tick(3)                                  # the next move starts from the loaded card
    assert r.cursor() == (P.MODELS, (12, 2, 1)) and r.marks() == (1, 2)


def test_browsing_is_told_the_capture_others_the_stock_entry(rig):
    r = holding_brit50(rig).r
    assert rigs_desc_stock(r) == 0                      # any other caller: the stock's first entry with the id
    assert rig.desc_n() == 1                            # Browsing: BRIT50's place in the whole list


def rigs_desc_stock(r):
    assert r.quiet(P.DESC, 0, 1, P.SCRATCH + 0x300) == 0
    return struct.unpack("<I", r.read(P.SCRATCH + 0x310, 4))[0]


@pytest.mark.parametrize("site", [*al.FAVNAME_SITES, al.LABEL_SITE], ids=["Add New", "Replace", "footswitch label"])
def test_a_block_is_named_as_its_capture(rig, site):
    """What the favorites' Add New and Replace name a new favorite, and the footswitches' labels in Pedal Edit mode: the
    capture at the block's Model, whatever tab is open and whichever block type that plays it; a NAM block at a number
    without a capture by its block type's name; any other block as the firmware does."""
    import ir_filter
    r, code, out = rig.r, P.SCRATCH + 0x380, P.SCRATCH + 0x3C0

    def named():
        target = bl_target(r.read(site, 4), site)
        # push {r4, lr}; sub sp, #8; movs r4, #0x11; str r4, [sp]; ldr r4, [pc, #4]; blx r4; add sp, #8; pop {r4, pc}
        r.mu.mem_write(code, bytes.fromhex("10b5 82b0 1124 0094 014c a047 02b0 10bd") + struct.pack("<I", target | 1))
        r.mu.mem_write(out, b"\xee" * 0x20)
        assert r.quiet(code, r.quiet(0x28114A1C), 1, 1, out) == 0
        got = r.read(out, 0x20)
        assert got[0x11:] == b"\xee" * 0xF, "past the name's room"
        return got.split(b"\0")[0].decode()
    holding_brit50(rig)
    assert named() == "BRIT50 Plexi"
    r.open(1).tick(3)
    if r.look_a:
        r.press(P.UP)                                   # another tab: the list is a part that hasn't it
        r.tick(1)
    assert named() == "BRIT50 Plexi"
    r.put(FOLDER, rig.u32(rig.data + al.D["ITEMS"]))
    r.put(COUNT, rig.u32(rig.data + al.D["COUNT"]))
    n, types = rig.u32(COUNT), len(al.VISIBLE)
    entry = lambda i: r.read(rig.u32(FOLDER) + 48 * i, 48)
    said = lambda i: entry(i)[0xE:0x1E].split(b"\0")[0].decode()
    block_types = {struct.unpack_from("<H", entry(i), 0xC)[0]: i for i in range(n - types, n)}
    assert set(block_types) == set(al.VISIBLE)
    r.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * 9 + NS.TITLE_MASK, b"\x0e")         # number 10 holds all three Lite versions
    for pid, i in block_types.items():
        r.assign(1, 12, 2, i)
        if ir_filter.KTAB[pid][0] != 2:                 # no Lite block: the store holds nothing it plays
            assert named() == said(i), (pid, named())
        else:
            turn(rig, 10 - number(rig))
            assert (number(rig), named()) == (10, "BRIT50 Plexi"), pid
            gone = rig.u32(FOLDER) + 48 + 0x29
            r.mu.mem_write(gone, b"\x63")                # that capture no longer in the list
            assert named() == said(i), (pid, named())
            r.mu.mem_write(gone, b"\x0a")
    r.assign(1, 12, 0, 3)                               # an ordinary amp
    assert named() and named() not in CAPS.values()


def test_the_favorites_list_shows_nam_blocks_with_nams_icon(rig):
    """The stock's Favorites list (a build without Look A): it sets a NAM favorite's icon to the Amp icon, as an ordinary
    amp's; the title row's tr_after then draws the one in NAM's colour and leaves the other."""
    import title_row as TR
    r = rig.r
    r.favorites([(2, 0, 1), (12, 1, 2), (12, 2, 0)])        # a distortion, an ordinary amp, a NAM block
    r.quiet(0x280C992C, 0x28188EB8)
    assert rig.u32(0x28188EB8 + 0x794 + 0x20) == TR.FAV_ICONS, "not the list's icons"
    for page in range(TR.FB0 >> 12 << 12, TR.FB0 + TR.FB_SIZE, 0x1000):
        try:
            r.mu.mem_map(page, 0x1000)
        except Exception:                                   # there already
            pass
    red, got = struct.pack("<H", 29 << 10 | 3 << 5 | 4), []
    for i in range(4):
        w = TR.FAV_ICONS + 0x24 * i
        icon, shown = rig.u32(w), r.read(w + 0x1D, 1)[0]
        r.mu.mem_write(w + 0xC, struct.pack("<4i", 273, 25 + 39 * i, 30, 30))   # the stock paint fills in the size
        at = TR.FB0 + 2 * ((40 + 39 * i) * 800 + 273)
        r.mu.mem_write(at, red)
        r.quiet(TR.HOME + 8, TR.FB0, w)
        got.append((icon == TR.AMP_ICON, shown, r.read(at, 2) != red))
    r.favorites([])
    assert got == [(False, 1, False), (True, 1, False), (True, 1, True), (False, 0, False)]


def bl_target(b, at):
    hi, lo = struct.unpack("<2H", b)
    s = hi >> 10 & 1
    i1, i2 = 1 - ((lo >> 13 & 1) ^ s), 1 - ((lo >> 11 & 1) ^ s)
    off = (s << 24 | i1 << 23 | i2 << 22 | (hi & 0x3FF) << 12 | (lo & 0x7FF) << 1) - (s << 25)
    return at + 4 + off


def test_another_tab_or_window(rig):
    """The list as a tab's part: the capture's place in it; a part without it (the Blocks tab): no place, not the
    plain block's entry; a Model with no capture stored: the plain block's entry"""
    holding_brit50(rig)
    r, items = rig.r, rig.u32(rig.data + al.D["ITEMS"])
    whole = (rig.u32(FOLDER), rig.u32(COUNT))
    r.put(FOLDER, items + 48 * 2)                       # a part from FNDR BFSR on: no BRIT50
    r.put(COUNT, 2)
    assert rig.desc_n() == 0xFF
    r.put(FOLDER, items + 48 * 4)                       # the Blocks tab (the plain types): no BRIT50
    r.put(COUNT, 5)
    assert rig.desc_n() == 0xFF
    r.put(FOLDER, items + 48)                           # a part from BRIT50 on: its first
    r.put(COUNT, 3)
    assert rig.desc_n() == 0
    r.put(FOLDER, whole[0])
    r.put(COUNT, whole[1])
    for e in range(4):                                  # no capture 10 any more: the plain Lite 16 (whole list: 7)
        if r.read(items + 48 * e + 0x29, 1)[0] == 10:
            r.mu.mem_write(items + 48 * e + 0x29, b"\x0b")
    assert rig.desc_n() == 7 and rig.names()[7] == "NAM Lite 16"


# ---- the highlight goes back: to the block's own capture, not to the first entry with the block's preset id ----
LOADED = {"second Lite": (1, 10), "last Lite": (3, 15), "first Pedal": (4, 5), "second Pedal": (5, 7)}


@pytest.fixture
def six():
    return Rig(started(2).back_to_start())


def look(g, grid):
    """the model list's view: the list (0) or the grid (1)"""
    g.r.setting("look_a.model_list_view", grid)


def step(g, grid, dir):
    if grid and g.r.look_a:
        g.r.step(dir)
    else:
        g.r.press(P.DOWN if dir > 0 else P.UP)
    g.r.tick(3)


def on(g):
    """the highlighted entry's name, in the list as the folder shows it now"""
    column, at = g.r.cursor()
    assert column == P.MODELS and at[:2] == (12, 2), (column, at)
    names = g.names()
    assert at[2] < len(names), (at, names)
    top = g.r.byte(P.VIEW + 0x49)
    assert top <= at[2] < top + 8, "the highlight is not among the eight shown"
    return names[at[2]]


def with_loaded(g, what, grid, mode="click"):
    """block 1 with that capture, loaded from the list view as Default does (each step loads); the list open again"""
    r, (row, model) = g.r, LOADED[what]
    look(g, 0)
    r.set("now", 3000)
    r.assign(1, 12, 2, 0)
    r.open(1).tick(3)
    for _ in range(8):                                  # the list's top (it may have opened further down)
        r.press(P.UP)
    r.tick(3)
    for _ in range(row):
        r.press(P.DOWN)
        r.tick(3)
    if row == 0:
        r.press(P.DOWN)
        r.press(P.UP)
    assert number(g) == model
    r.press(P.JOY_PRESS)
    r.tick(3)
    assert r.view() == 0
    look(g, grid)
    r.set(mode, 3000)
    r.open(1).tick(3)
    r.loads()
    assert on(g) == {**CAPS, **PEDALS}[model]
    return {**CAPS, **PEDALS}[model]


def back_on(g, name, model, marked=True):
    """marked: the loaded one's row is marked (Click and a delay; Default marks none)"""
    r = g.r
    assert (on(g), number(g)) == (name, model)
    assert r.waiting() is None and r.marks() == (0, r.cursor()[1][2] if marked else -1) and r.loads() == []


def version_knob(g):
    """does the image's assignment go through the Version knob's module (version_knob.py)?"""
    import version_knob as VK
    return VK.HOME <= g.u32(g.data + al.D["OLDASSIGN"]) < VK.HOME_END


def pid_of(g):
    """the block's preset id"""
    out = P.SCRATCH + 0x300
    assert g.r.quiet(P.DESC, 0, 1, out) == 0
    return struct.unpack("<H", g.r.read(out + 1, 2))[0]


@pytest.mark.parametrize("dir", [1, -1])
@pytest.mark.parametrize("what", LOADED)
@pytest.mark.parametrize("grid", [0, 1])
def test_goes_back_to_the_blocks_own_capture(six, grid, what, dir):
    name, r = with_loaded(six, what, grid), six.r
    at = r.cursor()[1][2]
    if not 0 <= at + dir < len(six.names()):
        dir = -dir
    step(six, grid, dir)
    assert on(six) != name and r.waiting() is not None and r.marks() == (1, at)
    r.tick(300)
    back_on(six, name, LOADED[what][1])
    step(six, grid, dir)                                 # the next move starts from there
    assert r.cursor()[1][2] == at + dir and r.marks() == (1, at)


@pytest.mark.parametrize("what", ["second Lite", "second Pedal"])
@pytest.mark.parametrize("grid", [0, 1])
def test_a_press_that_loads_nothing_goes_back_to_the_blocks_own_capture(six, grid, what):
    name, r = with_loaded(six, what, grid), six.r
    step(six, grid, -1)
    assert on(six) != name and r.waiting() is not None
    r.nothing_fits = True                               # it became grey while it waited
    r.press(P.JOY_PRESS)
    r.tick(3)
    back_on(six, name, LOADED[what][1])


@pytest.mark.parametrize("what, key", [("second Lite", P.RIGHT), ("second Pedal", P.LEFT)])
def test_goes_back_from_another_tab(six, what, key):
    """The grid: the highlight moved into another tab, where the block's capture is not: its own tab again"""
    tabs(six)
    name, r = with_loaded(six, what, 1), six.r
    for k in (P.UP, key, P.DOWN):                       # the bar, the tab beside, its first
        r.press(k)
        r.tick(3)
    assert name not in six.names()
    step(six, 1, 1)
    assert r.waiting() is not None and r.marks() == (1, 0xFF) and number(six) == LOADED[what][1]
    r.tick(300)
    assert (on(six), number(six)) == (name, LOADED[what][1]) and r.waiting() is None and r.loads() == []
    at = r.cursor()[1][2]
    step(six, 1, -1)                                    # the next move starts from there, the loaded one marked
    assert on(six) != name and r.waiting() is not None and r.marks() == (1, at)


@pytest.mark.parametrize("what", LOADED)
def test_the_list_opens_on_the_blocks_own_capture(six, what):
    """Blocks on Default, where nothing of Browsing's looks at the list: with_loaded() looks where it opened; the next key goes
    on from there."""
    name, r = with_loaded(six, what, 0, "now"), six.r
    at = r.cursor()[1][2]
    step(six, 0, -1)
    assert r.cursor()[1][2] == at - 1 and on(six) != name


# ---- the grid: down from the tab bar, with a NAM block's own capture loaded ----
def keys(g, *ks):
    for k in ks:
        g.r.press(k)
        g.r.tick(3)


@pytest.mark.parametrize("mode", ["click", "now"])
@pytest.mark.parametrize("tab, right", [("Pedals", 1), ("Blocks", 2)])
@pytest.mark.parametrize("pedals", [1, 2])
def test_down_into_another_tab_picks_its_first(pedals, tab, right, mode):
    """The tab's first card, also where it is the only one: it waits (Click) or is loaded (Default), as a step onto it"""
    g = Rig(started(pedals).back_to_start())
    tabs(g)
    name, r = with_loaded(g, "second Lite", 1, mode), g.r
    first = "Klon" if tab == "Pedals" else "NAM A2 Lite"
    keys(g, P.UP, *[P.RIGHT] * right)
    assert r.loads() == [] and r.waiting() is None and number(g) == 10
    keys(g, P.DOWN)
    assert on(g) == first and r.cursor()[1][2] == 0
    if mode == "now":
        assert r.loads() and r.waiting() is None and (tab == "Blocks" or number(g) == 5)
        return
    assert r.waiting() is not None and r.marks() == (1, 0xFF) and r.loads() == [] and number(g) == 10
    keys(g, P.UP, P.DOWN)                               # out to the bar and in again: it waits again
    assert on(g) == first and r.waiting() is not None and r.loads() == [] and number(g) == 10
    r.tick(300)
    assert (on(g), number(g)) == (name, 10) and r.waiting() is None and r.loads() == []
    keys(g, P.UP, *[P.RIGHT] * right, P.DOWN, P.JOY_PRESS)      # the press loads it
    assert r.loads() and r.waiting() is None
    if tab == "Blocks" and version_knob(g):             # number 10 has no A2 Lite: the Version knob's rule refuses the
        assert (number(g), pid_of(g)) == (10, LITE16)   # card, the block keeps its capture and the list goes back to it
        first = name
    elif tab == "Blocks":
        assert pid_of(g) == 380
    else:
        assert number(g) == 5
    assert on(g) == first and r.marks()[0] == 0


@pytest.mark.parametrize("mode", ["click", "now"])
@pytest.mark.parametrize("what, there, back", [("second Lite", P.RIGHT, P.LEFT), ("second Pedal", P.LEFT, P.RIGHT)])
@pytest.mark.parametrize("away", [0, 1])
def test_down_into_the_blocks_own_tab_picks_nothing(six, away, what, there, back, mode):
    """The bar and down again, also over another tab: the highlight on the block's own capture, nothing loaded"""
    tabs(six)
    name, r = with_loaded(six, what, 1, mode), six.r
    at = r.cursor()[1][2]
    keys(six, P.UP, *([there, back] if away else []), P.DOWN)
    assert (on(six), number(six), r.cursor()[1][2]) == (name, LOADED[what][1], at)
    assert r.waiting() is None and r.loads() == []


def test_the_own_tab_is_the_loaded_captures(six):
    """Default: a Pedal loaded from its tab makes that tab the block's own; down into the first one loads its first"""
    tabs(six)
    with_loaded(six, "second Lite", 1, "now")
    r = six.r
    keys(six, P.UP, P.RIGHT, P.DOWN, P.RIGHT)
    assert (on(six), number(six)) == ("TS808", 7)
    r.loads()
    keys(six, P.UP, P.DOWN)
    assert (on(six), number(six)) == ("TS808", 7) and r.loads() == []
    keys(six, P.UP, P.LEFT, P.DOWN)
    assert (on(six), number(six)) == ("FNDR BFDRI", 3) and r.loads()


@pytest.mark.parametrize("row", [2, 9, 14, 19])
@pytest.mark.parametrize("grid", [0, 1])
def test_goes_back_in_a_long_list(grid, row):
    """Twenty captures: the block's own, and the eight shown with it among them (on() looks)"""
    g = Rig(started(many=True).back_to_start())
    r, name = g.r, f"Cap {20 + row:02d}"
    look(g, 0)
    r.set("now", 3000)
    r.assign(1, 12, 2, 0)
    r.open(1).tick(3)
    for key, times in ((P.UP, 28), (P.DOWN, row)):
        for _ in range(times):
            r.press(key)
        r.tick(3)
    assert on(g) == name and number(g) == 20 + row
    r.press(P.JOY_PRESS)
    r.tick(3)
    look(g, grid)
    r.set("click", 3000)
    r.open(1).tick(3)
    r.loads()
    top = r.byte(P.VIEW + 0x49)
    assert on(g) == name
    step(g, grid, -1)
    assert on(g) == f"Cap {19 + row:02d}" and r.waiting() is not None
    r.tick(300)
    back_on(g, name, 20 + row)
    assert r.byte(P.VIEW + 0x49) == top, "not the rows the list opens on"


# ---- the block on another version of its capture than the one the list names it by (the Version knob) ----
def listed_as(g, model, pid):
    """number `model`'s entry carries `pid`, its first version: the block keeps Lite 16"""
    items = g.u32(g.data + al.D["ITEMS"])
    at = [e for e in range(len(CAPS)) if g.r.read(items + 48 * e + 0x29, 1)[0] == model]
    assert len(at) == 1
    g.r.mu.mem_write(items + 48 * at[0] + 0xC, struct.pack("<H", pid))
    if pid in (383, 768):                               # (the number holds that one only)
        g.r.mu.mem_write(items + 48 * at[0] + al.VERS_AT, bytes([1 << al.VERS_PIDS.index(pid)]))


@pytest.mark.parametrize("mode", ["click", 1000, "now"])
@pytest.mark.parametrize("grid", [0, 1])
@pytest.mark.parametrize("pid", [380, 572])
def test_block_on_another_version_of_its_capture(rig, pid, grid, mode):
    """The list opens on the block's own capture and marks it; out to the tabs and back loads nothing; what waits goes
    back to it. (Its preset id is not the entry's: the plain card was taken for it, and Down loaded another capture.)"""
    name, r = with_loaded(rig, "second Lite", grid, mode), rig.r
    r.press(P.JOY_PRESS)
    r.tick(3)
    listed_as(rig, 10, pid)
    r.open(1).tick(3)
    r.loads()
    assert rig.desc_n() == r.cursor()[1][2] == 1
    marked = mode != "now"
    back_on(rig, name, 10, marked)
    if grid and r.look_a:
        keys(rig, P.UP, P.DOWN)
        back_on(rig, name, 10, marked)
        keys(rig, P.UP, P.RIGHT, P.LEFT, P.DOWN)
        back_on(rig, name, 10, marked)
    if mode == "click":
        step(rig, grid, 1)
        assert on(rig) != name and r.waiting() is not None and r.marks() == (1, 1)
        r.tick(300)
        back_on(rig, name, 10)


@pytest.mark.parametrize("pid", [383, 768])
def test_another_type_at_the_blocks_number_is_not_its_capture(rig, pid):
    """Only the three Lite versions count as one: a Full's or a Pedal's entry at that number is not the block's"""
    with_loaded(rig, "second Lite", 0)
    listed_as(rig, 10, pid)
    assert rig.names()[rig.desc_n()] == "NAM Lite 16"
