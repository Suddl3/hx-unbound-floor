"""Global Settings' Unbound category (settings.py) on the page's two images, from the stock Helix Floor 3.80.0 .hxf (not in
the repo: point HX_FLOOR_HXF at Helix_Floor_v3.80.0_0x7d01f5efb.hxf). floor/fn_release_image.py builds SMNLFIV and SPMNLV
once per source tree and keeps them. The built main program is run in unicorn (the stock grid navigation, slot lookup, knob
turn / press and title with our patches in place) and its tables are read back."""
import json
import os
import struct
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
WORKER = (ROOT / "floor-web/floor-worker.js").read_text(encoding="utf-8")
pytestmark = pytest.mark.firmware
sys.path.insert(0, str(FLOOR))


FULL, OFF = "SMNLFIV", "SPMNLV"         # the page's two images: all in one, and without the NAM store


def page_image(mix):
    """The page's image of a mix (floor/fn_release_image.py): built once per source tree and kept; a skip without the stock .hxf."""
    import fn_release_image as RI
    try:
        return Path(RI.page(mix))
    except RI.Missing as e:
        pytest.skip(str(e))


@pytest.fixture(scope="module", params=[FULL, OFF])
def page_build(request):
    """(the build's log, its live.json, Entry 0, the .hxf's L6IA): each of the page's two images."""
    import fn_release_image as RI
    import patch_amp as pa
    import stage_main
    data, _ = pa.load_l6ia_from_any(str(page_image(request.param)))
    return RI.page_log(request.param), RI.page_live(request.param), stage_main.Image(pa.get_entry_swapped(data, 0)), data


class Menu:
    """The built main program in unicorn: its segments, the menu's RAM, stubs for the GUI calls the grid code makes."""
    DATA, INSP, STACK = 0x2818884C, 0x281887FC, 0x2A000000 - 0x100
    GUI = (0x2808EE38, 0x2808EE44, 0x2808E604, 0x2808E080, 0x28092C5C, 0x28092CFC, 0x28092920, 0x28092D9C,
           0x2809305C, 0x28125F98)
    STOPS = (0x28150CB0, 0x28150930, 0x280CD274)       # the knob step, the reset to default, the title setter

    def __init__(self, im):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
        self.R = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_LR, UC_ARM_REG_PC)
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        mapped = set()
        for _, p, length, dst, _ in im.segs:
            lo, hi = dst & ~0xFFFF, (dst + length + 0xFFFF) & ~0xFFFF
            for page in range(lo, hi, 0x10000):
                if page not in mapped:
                    u.mem_map(page, 0x10000)
                    mapped.add(page)
            u.mem_write(dst, bytes(im.b[p:p + length]))
        for page in (0x28180000, 0x29FF0000, 0xDEAD0000):
            if page not in mapped:
                u.mem_map(page, 0x10000)
        self.calls = []
        for at in self.GUI:
            u.hook_add(UC_HOOK_CODE, self._stub, begin=at, end=at + 1)
        u.hook_add(UC_HOOK_CODE, self._stop, begin=0x2808A060, end=0x2808A061)
        for at in self.STOPS:
            u.hook_add(UC_HOOK_CODE, self._stop, begin=at, end=at + 1)

    def _stub(self, u, addr, size, _):
        r0, r1, r2, lr, _ = (u.reg_read(x) for x in self.R)
        self.calls.append((addr, r0, r1))
        u.reg_write(self.R[0], 0)
        u.reg_write(self.R[4], lr)

    def _stop(self, u, addr, size, _):
        self.stopped = (addr, u.reg_read(self.R[0]), u.reg_read(self.R[1]), u.reg_read(self.R[2]))
        u.emu_stop()

    def enter(self, at, regs, insp=None):
        """Run the built code from `at` (the knob panel's +0xa category, +0xb page set first) to the first stop."""
        from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR
        u = self.u
        if insp:
            u.mem_write(self.INSP + 0xA, bytes(insp))
            u.mem_write(self.INSP + 0x44, b"\0")
        for r, v in regs.items():
            u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, self.STACK)
        u.reg_write(UC_ARM_REG_LR, 0xDEAD0001)
        self.stopped = None
        u.emu_start(at | 1, 0xDEAD0000, count=20000)
        return self.stopped

    def turn(self, cat, page, knob, delta=4):
        """The stock knob-turn listener 0x280c3b08(event, panel): returns (where it went, r0 = the ID, r1 = the delta)."""
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1
        ev = 0x281800F0
        self.u.mem_write(ev, struct.pack("<BBHi", 2, knob, 0, delta))
        return self.enter(0x280C3B08, {UC_ARM_REG_R0: ev, UC_ARM_REG_R1: self.INSP}, (cat, page))

    def press(self, cat, page, slot):
        """The stock knob press 0x280c3738(panel, slot): (where it went, r0, r1 = the ID reset, r2)."""
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1
        return self.enter(0x280C3738, {UC_ARM_REG_R0: self.INSP, UC_ARM_REG_R1: slot}, (cat, page))

    def title(self, cat, page):
        """The page paint's title step (0x280c2f52, r6 the panel): the text it sets."""
        from unicorn.arm_const import UC_ARM_REG_R6
        at, r0, _, _ = self.enter(0x280C2F52, {UC_ARM_REG_R6: self.INSP}, (cat, page))
        assert at == 0x280CD274
        return bytes(self.u.mem_read(r0, 64)).split(b"\0")[0].decode()

    def nav(self, col, row, cat, direction):
        """The stock grid move 0x280c3ed4(menu data, direction 0 up / 1 down / 2 left / 3 right) from cell (col, row)."""
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR
        u = self.u
        u.mem_write(self.DATA + 5, bytes([cat]))
        u.mem_write(self.DATA + 8, bytes([col, row]))
        u.reg_write(UC_ARM_REG_R0, self.DATA)
        u.reg_write(UC_ARM_REG_R1, direction)
        u.reg_write(UC_ARM_REG_SP, self.STACK)
        u.reg_write(UC_ARM_REG_LR, 0xDEAD0001)
        self.calls = []
        u.emu_start(0x280C3ED5, 0xDEAD0000, count=20000)
        b = bytes(u.mem_read(self.DATA + 5, 5))
        return b[3], b[4], b[0]                                      # column, row, category

    def slot(self, cat, page, slot):
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR
        u = self.u
        u.mem_write(self.INSP + 0xA, bytes([cat, page]))
        u.reg_write(UC_ARM_REG_R0, self.INSP)
        u.reg_write(UC_ARM_REG_R1, slot)
        u.reg_write(UC_ARM_REG_SP, self.STACK)
        u.reg_write(UC_ARM_REG_LR, 0xDEAD0001)
        u.emu_start(0x280C2CD9, 0xDEAD0000, count=200)
        return u.reg_read(UC_ARM_REG_R0)


GRID = [[0, 1, 2, 3], [4, 5, 6, None]]                               # category by (row, column); None: the empty cell


def every_move(im):
    """Every joystick move on the grid from every category's cell, run in the built code: as GRID says."""
    m = Menu(im)
    for row in range(2):
        for col in range(4):
            cat = GRID[row][col]
            if cat is None:
                continue
            for direction, (dc, dr) in enumerate(((0, -1), (0, 1), (-1, 0), (1, 0))):
                c, r = col + dc, row + dr
                if not (0 <= c < 4 and 0 <= r < 2) or GRID[r][c] is None:
                    c, r = col, row                                 # an edge or the empty cell: the cursor stays
                assert m.nav(col, row, cat, direction) == (c, r, GRID[r][c]), (col, row, direction)


def test_grid_navigation_all_moves(page_build):
    every_move(page_build[2])


def test_category6_arrays_in_bounds(page_build):
    _, live, im, _ = page_build
    import settings as S
    base, syms = int(live["settings"], 16), S.load()[1]
    for lit, sym in ((0x280C301C, "fs_counts7"), (0x280C3B00, "fs_counts7"), (0x280C31EC, "fs_titles7"),
                     (0x280C302C, "fs_icons7"), (0x280C31F4, "fs_icons7")):
        assert im.u32(lit) == base + syms[sym], hex(lit)
    counts = struct.unpack("<7I", im.rd(base + syms["fs_counts7"], 28))
    assert counts == (4, 2, 2, 1, 1, 1, 11 if "ir_cls" in live else 9)
    titles = struct.unpack("<7I", im.rd(base + syms["fs_titles7"], 28))
    assert im.rd(titles[6], 8) == b"Unbound\0" and titles[:6] == S.STOCK_TITLE_PTRS
    assert struct.unpack("<7I", im.rd(base + syms["fs_icons7"], 28))[6] == 435


def test_stock_categories_unchanged(page_build):
    _, _, im, _ = page_build
    import patch_amp as pa
    import stage_main
    stock = stage_main.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(os.environ["HX_FLOOR_HXF"])[0], 0))
    built, ref = Menu(im), Menu(stock)
    for cat, pages in enumerate((4, 2, 2, 1, 1, 1)):
        for page in range(pages):
            for slot in range(6):
                assert built.slot(cat, page, slot) == ref.slot(cat, page, slot), (cat, page, slot)


def test_unbound_pages(page_build):
    log, live, im, data = page_build
    import settings as S
    m = Menu(im)
    assert [m.slot(6, 0, k) for k in range(6)] == [0xCC, 0xCD] + [S.EMPTY] * 4
    pages = S.read_blob(im.rd)["pages"]
    assert pages[0] == ("Unbound: DSP Meter", [0xCC, 0xCD]) and len(pages) == (11 if "ir_cls" in live else 9)
    for n, (title, vids) in enumerate(pages):
        assert [m.slot(6, n, k) for k in range(6)] == list(vids) + [S.EMPTY] * (6 - len(vids)) and m.title(6, n) == title, title
    assert m.slot(6, len(pages), 0) == S.EMPTY, "past the last page"
    base, syms = int(live["settings"], 16), S.load()[1]
    titles = im.u32(base + syms["fs_ub_titles"])
    assert im.rd(im.u32(titles), 19) == b"Unbound: DSP Meter\0"
    assert any(line.startswith("Unbound icon:") for line in log.splitlines())
    import patch_amp as pa
    e8, e9 = pa.get_entry_swapped(data, 8), pa.get_entry_swapped(data, 9)
    rtable, table = struct.unpack_from("<I", e8, 0x14)[0], struct.unpack_from("<I", e9, 12)[0]
    item = struct.unpack_from("<I", e8, rtable + 48 * 691 + 8)[0]
    ln, off = struct.unpack_from("<2I", e9, table + 8 * item)
    assert e9[off:off + ln] == S.padlock(35, 38, lit=True), "the lit padlock in the picture store"


def test_knobs_and_titles_on_the_built_image(page_build):
    """Knob turn, knob press and the page title, run from the built main program (the hooks entered by their trampolines)."""
    _, _, im, _ = page_build
    m = Menu(im)
    assert m.turn(6, 0, 0, delta=4)[:3] == (0x28150CB0, 0xCC, 4), "the first knob steps DSP Meter / Blocks (vid 0xCC)"
    assert m.turn(6, 0, 1, delta=-4)[:3] == (0x28150CB0, 0xCD, 0xFFFFFFFC), "the second Paths (0xCD)"
    assert m.turn(6, 0, 3) is None, "an empty slot's knob does nothing (back to the caller, no step)"
    assert m.press(6, 0, 1)[0] == 0x28150930 and m.press(6, 0, 1)[2] == 0xCD, "a press resets Paths"
    assert m.press(6, 0, 4) is None, "nor does its press"
    assert m.title(6, 0) == "Unbound: DSP Meter"
    assert m.title(1, 0) == "Preferences" and m.title(0, 2) == "Ins/Outs", "stock titles"
    assert m.turn(1, 0, 0)[:2] == (0x28150CB0, 73), "Preferences' first knob is still Snapshot Edits (73)"


def test_settings_in_the_hole(page_build):
    """The settings module in its room in the tables' hole, with nothing of it after segment 1.
    The reserve above Look A's place is free in SMNLFIV; in SPMNLV the info module stands in it."""
    log, live, im, _ = page_build
    import stage_main  # noqa: E402
    import stage_store  # noqa: E402
    assert stage_store.hole_start() < int(live["settings"], 16) < 0x1001F40C
    assert "settings module appended after segment 1" not in log
    if "ir_cls" in live:                                            # SMNLFIV
        assert im.segs[1][3] + im.segs[1][2] <= stage_main.RESERVE
    else:
        assert f"unbound info appended after segment 1 at {stage_main.RESERVE:#x} " in log


def looked():
    """SMNLFIV's Entry 0 before Look A (the image as FN's checks read it) and in the .hxf."""
    import fn_release_image as RI
    import patch_amp as pa
    import stage_main
    page_image(FULL)
    return stage_main.Image(pa.get_entry_swapped(open(RI.checked(), "rb").read(), 0)), stage_main.Image(RI.entry0())


def test_look_a_builds_over_the_settings_module():
    """Look A (stage_look.py) goes on in the zeros left for it, before the reserve; the settings module is the same before and
    after, and the value-text trampoline is in the form Look A's boot code copies."""
    import fn_release_image as RI  # noqa: E402
    import stage_look  # noqa: E402
    import stage_main  # noqa: E402
    before, after = looked()
    live = RI.page_live(FULL)
    a, e = int(live["settings"], 16), int(live["pcvol"], 16)
    assert after.rd(a, e - a) == before.rd(a, e - a) and any(after.rd(a, e - a))
    end = before.segs[1][3] + before.segs[1][2]
    assert end <= stage_main.LOOK_A and not any(after.rd(end, stage_main.LOOK_A - end))
    man = json.loads((FLOOR / "m4" / "look_a.json").read_text(encoding="utf-8"))
    parts = {name: (int(x["at"], 16), (FLOOR / "m4" / x["file"]).read_bytes()) for name, x in man["parts"].items()}
    built = stage_look.nam_parts({"built": parts}, "nam_note_violet_browse")["built"]     # (SMNLFIV's)
    for part in ("header", "panel"):
        at, code = built[part]
        assert after.rd(at, len(code)) == code and at + len(code) <= stage_main.RESERVE
    assert after.rd(0x280941C0, 4) == bytes.fromhex("5ff800f0")     # look_boot.c's LDR_PC


def test_look_a_keeps_the_grid():
    """Look A (stage_look.py) in SMNLFIV, whose Global Settings has the Unbound category: the grid's code, map
    and places stay the settings module's, none of the stock routines Look A hooks is in them, and every joystick move
    is the same. Look A only reads the map's 7th byte (6: the 4 x 2 grid) to draw its cards four a row
    (test_look_panel.py)."""
    import settings as S  # noqa: E402
    import look_panel as lp  # noqa: E402
    im, look = looked()
    grid = [(va, len(ours)) for va, (_, ours) in S.TAB_CODE.items()] + [(S.GRID_X, 3 * 24)]
    for va, n in grid:
        assert look.rd(va, n) == im.rd(va, n), hex(va)
    assert look.rd(S.GRID_MAP + 6, 1) == bytes([6])
    hooks = [at for at, _ in lp.HOOKS.values()]                     # the stock routines Look A's boot code hooks
    assert not [hex(w) for w in hooks for va, n in grid if w < va + n and va < w + 8], "Look A hooks the grid"
    every_move(look)


def test_filter_switch_with_full(monkeypatch):
    """SMNLFIV: Global Settings > Unbound has its eleven pages, the filter's switch's knob steps its vid 0xCE, marker 2 names
    the ten groups (0x2F4003FF), the filter is the lite variant (stage_full.lite_filter_build), its if_on is pack word 58's
    value address 0x284E89C8 (its field in if_fld), its kinds table holds every NAM block of the build
    (stage_full.filter_ktab: the NAM A2 Lite, kind 2, the Full, kind 1, the NAM Pedal, kind 3, and the NAM Lite 16 and NAM
    Lite 14, kind 2; not the engine 517), and the seg0 cave ends below 0x1001ff00."""
    import fn_release_image as RI  # noqa: E402
    out = page_image(FULL)
    live = RI.page_live(FULL)
    import patch_amp as pa  # noqa: E402
    import stage_main  # noqa: E402
    import settings as S  # noqa: E402
    import ir_filter as IF  # noqa: E402
    import dsp_meter as DM  # noqa: E402
    import metro_settings as MS  # noqa: E402
    import browse_settings as BS  # noqa: E402
    import version_knob_settings as VK  # noqa: E402
    import interface_settings as INT  # noqa: E402
    import look_settings as LS  # noqa: E402
    import pictures_settings as PS  # noqa: E402
    import names_settings as NS  # noqa: E402
    import powercab_vol as PV  # noqa: E402
    import fn1_arm_facts as F  # noqa: E402
    im = stage_main.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(str(out))[0], 0))
    m = Menu(im)
    assert [m.slot(6, 0, k) for k in range(3)] == [0xCC, 0xCD, 0x17E] and m.slot(6, 1, 0) == 0xCE
    assert m.title(6, 0) == "Unbound: DSP Meter" and m.title(6, 1) == "Unbound: IR Filter"
    assert m.turn(6, 1, 0)[:2] == (0x28150CB0, 0xCE), "the switch's knob steps its vid"
    decl = S.collect([types.SimpleNamespace(ENABLED=True, SETTINGS=x.SETTINGS, __name__=x.__name__) for x in (DM, IF, MS, BS, VK, INT, LS, PS, NS, PV)])
    assert struct.unpack("<30I", S.words(decl))[2 * S.WORD_IDS.index(60)] == 0x2F4003FF and S.groups_mask(decl) == 0x3FF
    assert S.read_blob(lambda va, n: im.rd(va, n))["pages"] == [("Unbound: DSP Meter", [0xCC, 0xCD]),
                                                               ("Unbound: IR Filter", [0xCE]),
                                                               ("Unbound: NAM Knobs", [0xDC, 0xE1, 0xEF, 0xF0, 0xF1, 0xF2]),
                                                               ("Unbound: Metronome", [*range(0xD1, 0xD7)]),
                                                               ("Unbound: Metronome", [*range(0xD7, 0xDB), 0xEC, 0xED]),
                                                               ("Unbound: Browsing", [*range(0xDD, 0xE1)]),
                                                               ("Unbound: Interface (restart to apply)", [0xE4]),
                                                               ("Unbound: Look A", [0xCF, 0xD0]),
                                                               ("Unbound: Pictures", [0xE6, 0xE7]),
                                                               ("Unbound: Model Names", [0xE8]),
                                                                ("Unbound: Powercab", [*range(0xE9, 0xEC)])]
    sett = int(live["settings"], 16)
    if sett >= stage_main.RESERVE:
        module = im.rd(sett, im.segs[1][3] + im.segs[1][2] - sett)      # (segment 1's last bytes)
    else:                                                               # (NAM Full: the tables' hole, below the info room)
        import fullnam_route as FR  # noqa: E402
        module = im.rd(sett, FR.image_fn_hole(im, lite=True).at("info") - sett)  # (the image's own hole end and info room)
    assert S.words(decl) in module, "IDs 57..60's defaults: the markers and the pack words"
    import stage_full  # noqa: E402
    import fn_profile  # noqa: E402
    import fullnam_route  # noqa: E402
    assert fullnam_route.image_every(im), "the page's NAM Full build has every NAM block"
    for k, v in fn_profile.LITE.items():                # the build's profile, for the filter of the switch in force:
        monkeypatch.setenv(k, v)                        # this process has none (fn1_arm_facts.fn_all_blocks)
    monkeypatch.delenv(fn_profile.FULL_ONLY_ENV, raising=False)
    assert not F.fn_all_blocks()                        # (a lite profile without NAM Full: three)
    monkeypatch.setenv("NAM_FULL", "1")
    assert F.fn_all_blocks()
    code, syms = stage_full.lite_filter_build()
    base = int(live["ir_cls"], 16) - syms["if_cls"]
    assert im.u32(base + syms["if_on"]) == S.RECORDS + S.RECORD * 58 + S.VALUE == 0x284E89C8
    assert im.rd(base + syms["if_fld"], 6) == bytes((3, 1, 1, 0, 1, 1)), "lsb 3, mask, default - min, min, max, default"
    ktab = [struct.unpack_from("<HBB", im.rd(base + syms["if_ktab"] + 4 * k, 4)) for k in range(IF.MAX_KTAB + 1)]
    ktab = ktab[:[k[0] for k in ktab].index(0)]
    assert ktab == [(380, 2, 1), (383, 1, 1), (768, 3, 1), (516, 2, 2), (572, 2, 4)], ktab
    assert ktab == [(p,) + IF.KTAB[p] for p in stage_full.filter_ktab()] and 517 not in [k[0] for k in ktab], ktab
    import version_knob as VKN  # noqa: E402
    at, held = VKN.settle_word(), im.rd(base, len(code))    # (the Version knob's one word in the filter: into its module)
    word = struct.unpack_from("<I", held, at)[0]
    assert held[:at] + held[at + 4:] == code[:at] + code[at + 4:], "the lite filter, as stage_main builds it"
    assert word & 1 and VKN.HOME <= word < VKN.HOME_END, hex(word)
    assert im.segs[0][3] + im.segs[0][2] <= 0x1001FF00, hex(im.segs[0][3] + im.segs[0][2])
