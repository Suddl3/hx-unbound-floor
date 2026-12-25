"""The model names' switch (names_switch.py) on a finished build, with the firmware's own screens running in unicorn
(browse_emu): which code reads the two name fields, and that the block picker, the home wheel and the block's title show
Line 6's names after a start with Helix and the list's after one with Real Gear.

  HX_FLOOR_HXF=stock 3.80.0  HX_FLOOR_BUILT_HXF=a build with the switch and Look A (--mix SMNLFIV or MNLFI)
  python -m pytest test_names_switch.py
(The fields themselves, the setting and the boot: tests/test_floor_names_switch.py.)"""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
STOCK, BUILT = os.environ.get("HX_FLOOR_HXF"), os.environ.get("HX_FLOOR_BUILT_HXF")
if not (STOCK and BUILT):
    pytest.skip("needs HX_FLOOR_HXF and HX_FLOOR_BUILT_HXF (a build with the switch and Look A)", allow_module_level=True)
import browse_emu as be  # noqa: E402
import look_panel as lp  # noqa: E402
import names_switch as sw  # noqa: E402
import settings as S  # noqa: E402
import stage_main as sm  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_SP)

TABLES = (sm.TAB2_BASE_PTR, sm.TAB2_CNT_INSN, sm.BLIST_PTR_TAB, sm.BLIST_CNT_TAB)
ITEM_NAME = 0x28126CAC                  # (category, type, row, out; [sp] room): the stock's only reader of an item's name
READER_BL = 0x28126CD8                  # its bl of the bounded copy
UP, DOWN, LEFT, RIGHT = 8, 9, 10, 11
WHEEL = 7
DRIVE, DELUXE = (2, 0, 1), (11, 0, 3)   # a distortion, an amp + cab: models with a real-gear name


def image(path):
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(path)
    return sm.Image(pa.get_entry_swapped(data, 0))


if not sw.image_has(image(BUILT)):
    pytest.skip("HX_FLOOR_BUILT_HXF has no names switch", allow_module_level=True)


class Rig(be.Rig):
    """The firmware's screens after a start with Real Gear or Helix; .handed: every (category, type, row, name) the stock's
    name reader gave a screen; .reads: who read a name field: {(field size, code)}."""
    def __init__(self, path, helix=None):
        self.helix, self.handed, self.reads = helix, [], set()
        super().__init__(path)
        im = self
        spans = []
        self.fields = sorted((va, n) for _, va, n in sw.fields(im, TABLES))
        for va, n in self.fields:
            if spans and va - spans[-1][1] < 64:
                spans[-1][1] = va + n
            else:
                spans.append([va, va + n])
        self.size_at = {va + k: n for va, n in self.fields for k in range(n)}
        for lo, hi in spans:
            self.mu.hook_add(UC_HOOK_MEM_READ, self._read, begin=lo, end=hi - 1)
        self.mu.hook_add(UC_HOOK_CODE, self._name, begin=ITEM_NAME, end=ITEM_NAME)

    def home(self):
        """(browse_emu shows the home screen from its set-up: the start's names go in before it, as on the unit)"""
        if self.helix is not None:
            at, _, word = sw.helix_word()
            keep = [self.mu.reg_read(r) for r in (UC_ARM_REG_SP, UC_ARM_REG_LR)]
            self.put(at, word if self.helix else S.PACK_WORD)
            self.call(sw.BASE + sw.load()[1]["nm_boot"], count=1_000_000)
            for r, v in zip((UC_ARM_REG_SP, UC_ARM_REG_LR), keep):
                self.mu.reg_write(r, v)
            self.helix = None
        super().home()

    def rd(self, at, n):
        return bytes(self.mu.mem_read(at, n))

    def u32(self, at):
        return self.get(at)

    def _read(self, u, access, at, size, value, _):
        n = next((self.size_at[at + k] for k in range(size) if at + k in self.size_at), None)
        if n:
            pc = u.reg_read(UC_ARM_REG_PC)
            ours = lp.VA <= pc < sm.RESERVE or lp.FAR_VA <= pc < lp.FAR_VA + lp.FAR_LIMIT
            self.reads.add((n, "Look A" if ours else
                            "stock" if u.reg_read(UC_ARM_REG_LR) & ~1 == READER_BL + 4 else hex(pc)))

    def _name(self, u, *_):
        cat, sub, row = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        item = self.get(be.ITEM_TABLE + 4 * (sub + 4 * cat)) + sw.ITEM * row
        self.handed.append((cat, sub, row, bytes(u.mem_read(item + sw.ITEM_NAME, 25)).split(b"\0")[0].decode()))

    def item_name(self, cat, sub, row):
        """The name the stock's reader copies out."""
        out = be.TEXT + 0x300
        self.mu.mem_write(out, bytes(32))
        sp = self.mu.reg_read(UC_ARM_REG_SP)
        self.mu.reg_write(UC_ARM_REG_R3, out)
        self.mu.reg_write(UC_ARM_REG_R2, row)
        self.mu.mem_write(be.me.SP, struct.pack("<I", 26))
        self.call(ITEM_NAME, cat, sub)
        self.mu.reg_write(UC_ARM_REG_SP, sp)
        return self.rd(out, 26).split(b"\0")[0].decode()


def walk(r):
    """The screens that show a model's name: the picker's three columns, the home screen's wheel and the title, the other
    views (each rebuilds the title as home returns)."""
    r.picker(1, DRIVE)
    for key in (DOWN, DOWN, RIGHT, DOWN, RIGHT, DOWN, DOWN, LEFT, LEFT, UP):
        r.press(key)
    r.home_wheel(1, DELUXE)
    for _ in range(3):
        r.knob(WHEEL, 4)
    r.tick(20)
    r.chain(be.PICKER_LAYOUT, 1)
    for pos in (1, 2, 3):
        r.external_select(pos, 0)
        r.flush()
    for view in (7, 5, 6, 4, 0):
        r.show(view, 1)
    return r


@pytest.fixture(scope="module")
def rigs():
    return {"stock": walk(Rig(STOCK)), "helix": walk(Rig(BUILT, True)), "real": walk(Rig(BUILT, False))}


def test_who_reads_the_names(rigs):
    """An item's name: the stock's one reader, and Look A's drawing of the model list (which reads the table as it paints).
    Table 2's short name: nothing. So the names are right everywhere once the two tables are."""
    assert rigs["stock"].reads == {(26, "stock")}
    for who in ("helix", "real"):
        assert rigs[who].reads == {(26, "stock"), (26, "Look A")}, rigs[who].reads


def test_the_screens_show_the_setting(rigs):
    """The same walk asks for the same models' names on all three; Helix gives the stock file's names, Real Gear the
    list's."""
    def ours(name):
        return name.startswith("NAM")
    stock, helix, real = ([h for h in rigs[k].handed if not ours(h[3])] for k in ("stock", "helix", "real"))
    known = {h[:3]: h[3] for h in stock}
    both = [h for h in helix if h[:3] in known]
    assert len(both) > 20 and all(h[3] == known[h[:3]] for h in both)
    assert [h[:3] for h in helix] == [h[:3] for h in real]
    differ = [(a[3], b[3]) for a, b in zip(helix, real) if a[3] != b[3]]
    assert len(differ) > 10, differ


def test_every_item_through_the_stock_reader(rigs):
    """The name the stock's reader gives for every model of every list: Helix, the stock image's own; Real Gear, the
    build's table as the list has it."""
    tables = {k: rigs[k] for k in rigs}
    n = 0
    for cat in range(19):
        for sub in range(4):
            slot = sub + 4 * cat
            if not tables["stock"].get(be.ITEM_TABLE + 4 * slot):
                continue
            for row in range(tables["stock"].get(sm.BLIST_CNT_TAB + 4 * slot)):
                want = tables["stock"].item_name(cat, sub, row)
                assert tables["helix"].item_name(cat, sub, row) == want, (cat, sub, row)
                n += tables["real"].item_name(cat, sub, row) != want
    assert n == 751                                                         # (the items the list renames)
