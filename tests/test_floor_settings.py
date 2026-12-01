"""The Floor build with and without feature settings (settings.py), from the stock Helix Floor 3.80.0 .hxf (not in the
repo: point HX_FLOOR_HXF at Helix_Floor_v3.80.0_0x7d01f5efb.hxf). Each build runs build_floor2.py with the web builder's
environment (floor-web/floor-worker.js BASE_ENV + toggles; the page always runs the DSP rewrites), about 15 s each.

- With no feature that declares a setting, the plain mix is its reference MD5: the framework adds nothing.
- With the DSP meter, Global Settings gets the Unbound category: the built main program is run in unicorn (the stock
  grid navigation, slot lookup, knob turn / press and title with our patches in place) and its tables are read back."""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
WORKER = (ROOT / "floor-web/floor-worker.js").read_text(encoding="utf-8")
pytestmark = pytest.mark.firmware
sys.path.insert(0, str(FLOOR))


def build(tmp_path, mix="", **extra):
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    env = dict(os.environ)
    env.update(re.findall(r'(\w+): "([^"]*)"', WORKER.split("var BASE_ENV")[1].split("};")[0]))
    toggles = WORKER.split("var TOGGLE_ENV")[1].split("};\n")[0]
    for letter, key in (("P", "pedal"), ("M", "meter")):
        if letter in mix:
            env.update(re.findall(r'(\w+): "([^"]*)"', re.search(key + r": \{([^}]*)\}", toggles).group(1)))
    env["NAM_DSP_OPT"] = "1"
    for k in ("NAM_IR_FILTER", "NAM_NAMES", "NAM_SPLASH"):
        env.pop(k, None)
    env.update(extra)
    out = tmp_path / "out.hxf"
    r = subprocess.run([sys.executable, str(FLOOR / "build_floor2.py"), stock, "-o", str(out)],
                       env=env, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    live = out.with_name(out.name + ".live.json")
    return hashlib.md5(out.read_bytes()).hexdigest(), r.stdout, json.loads(live.read_text()) if live.exists() else {}, out


def reference(mix):
    return dict(re.findall(r'"([SPMN]*)": "([0-9a-f]{32})"', WORKER.split("var REFERENCE")[1].split("};")[0]))[mix]


def test_no_settings_no_module(tmp_path):
    md5, log, live, _ = build(tmp_path)
    assert md5 == reference("")
    assert "settings:" not in log and "settings" not in live


@pytest.fixture(scope="module")
def meter_build(tmp_path_factory):
    md5, log, live, out = build(tmp_path_factory.mktemp("m"), "M")
    assert md5 == reference("M")
    import patch_amp as pa  # noqa: E402  (tools/, via upstream)
    import stage_main  # noqa: E402
    data, _ = pa.load_l6ia_from_any(str(out))
    return log, live, stage_main.Image(pa.get_entry_swapped(data, 0)), data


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


def test_grid_navigation_all_moves(meter_build):
    _, _, im, _ = meter_build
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


def test_category6_arrays_in_bounds(meter_build):
    _, live, im, _ = meter_build
    import settings as S
    base, syms = int(live["settings"], 16), S.load()[1]
    for lit, sym in ((0x280C301C, "fs_counts7"), (0x280C3B00, "fs_counts7"), (0x280C31EC, "fs_titles7"),
                     (0x280C302C, "fs_icons7"), (0x280C31F4, "fs_icons7")):
        assert im.u32(lit) == base + syms[sym], hex(lit)
    counts = struct.unpack("<7I", im.rd(base + syms["fs_counts7"], 28))
    assert counts == (4, 2, 2, 1, 1, 1, 1)
    titles = struct.unpack("<7I", im.rd(base + syms["fs_titles7"], 28))
    assert im.rd(titles[6], 8) == b"Unbound\0" and titles[:6] == S.STOCK_TITLE_PTRS
    assert struct.unpack("<7I", im.rd(base + syms["fs_icons7"], 28))[6] == 435


def test_stock_categories_unchanged(meter_build, tmp_path):
    _, _, im, _ = meter_build
    import patch_amp as pa
    import stage_main
    stock = stage_main.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(os.environ["HX_FLOOR_HXF"])[0], 0))
    built, ref = Menu(im), Menu(stock)
    for cat, pages in enumerate((4, 2, 2, 1, 1, 1)):
        for page in range(pages):
            for slot in range(6):
                assert built.slot(cat, page, slot) == ref.slot(cat, page, slot), (cat, page, slot)


def test_unbound_pages(meter_build):
    log, live, im, data = meter_build
    import settings as S
    m = Menu(im)
    assert [m.slot(6, 0, k) for k in range(6)] == [74, 122] + [S.EMPTY] * 4
    assert m.slot(6, 1, 0) == S.EMPTY, "past the last page"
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


def test_knobs_and_titles_on_the_built_image(meter_build):
    """Knob turn, knob press and the page title, run from the built main program (the hooks entered by their trampolines)."""
    _, _, im, _ = meter_build
    m = Menu(im)
    assert m.turn(6, 0, 0, delta=4)[:3] == (0x28150CB0, 74, 4), "the first knob steps DSP Meter / Blocks (74)"
    assert m.turn(6, 0, 1, delta=-4)[:3] == (0x28150CB0, 122, 0xFFFFFFFC), "the second Paths (122)"
    assert m.turn(6, 0, 3) is None, "an empty slot's knob does nothing (back to the caller, no step)"
    assert m.press(6, 0, 1)[0] == 0x28150930 and m.press(6, 0, 1)[2] == 122, "a press resets ID 122"
    assert m.press(6, 0, 4) is None, "nor does its press"
    assert m.title(6, 0) == "Unbound: DSP Meter"
    assert m.title(1, 0) == "Preferences" and m.title(0, 2) == "Ins/Outs", "stock titles"
    assert m.turn(1, 0, 0)[:2] == (0x28150CB0, 73), "Preferences' first knob is still Snapshot Edits (73)"


def test_meter_and_filter_build(tmp_path):
    """Two features on the Unbound category: the DSP meter's page, then the IR/NAM filter's switch."""
    md5, log, live, out = build(tmp_path, "M", NAM_IR_FILTER="1")
    assert "read back" in log                                    # stage_main.verify ran (it asserts the patches)
    import patch_amp as pa
    import stage_main
    m = Menu(stage_main.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(str(out))[0], 0)))
    assert [m.slot(6, 0, k) for k in range(3)] == [74, 122, 0x17E] and m.slot(6, 1, 0) == 118
    assert m.title(6, 0) == "Unbound: DSP Meter" and m.title(6, 1) == "Unbound: IR/NAM Filter"
    assert m.turn(6, 1, 0)[:2] == (0x28150CB0, 118), "the switch's knob steps ID 118"
