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
def started():
    r = P.Picking(core.Own(IMAGE))
    g = Rig(r)
    if not g.u32(g.data + al.D["RET4"]) or not g.u32(g.data + al.D["OLDDESC"]):
        pytest.skip("the image has no al_desc (built before it, or without Browsing's picker)")
    for n in range(1, NS.NCAP + 1):
        state = NS.TITLE_STATE["NAMED"] | 1 << 2 | 1 << 4 if n in CAPS else NS.TITLE_STATE["EMPTY"]
        r.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", NS.TITLE_TAG << 24 | 1 << 8 | state)
                       + CAPS.get(n, "").encode().ljust(60, b"\0"))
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
    assert g.names()[:4] == list(CAPS.values())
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


def holding_brit50(g):
    """block 1 a NAM Lite 16 with capture 10, loaded as Default does (each step loads), the picker closed"""
    r = g.r
    r.set("now", 3000)
    r.assign(1, 12, 2, 4)                               # a plain NAM block, its list opens on the Blocks tab
    r.open(1).tick(3)
    for key in (P.UP, P.LEFT, P.DOWN, P.RIGHT):         # the bar, the captures' tab, its first, the next: loads 10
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
    assert r.cursor() == (P.MODELS, (12, 2, 1)) and rig.names() == list(CAPS.values())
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
