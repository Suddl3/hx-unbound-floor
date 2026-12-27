"""Emulator test of NAM_FULL_NOTE ("Used by NAM Full" on path 2's row of Look A's home view, look_panel.c's FULL_NOTE
part, full_note.py), on a built image with NAM Full and Look A: the engine lock's own LOCKED routine (the image's,
fullnam_lock.py) decides, from the core's block records, Preset Spillover and the UNLOCK word as the Floor has them;
Look A's lp_home runs as the home view's paint. The stock's home paint is a stand-in (a Python hook, the render loop's
dirty-rectangle way): with the view's full-repaint byte (+0x5f) set it blanks the paths' area and draws both paths'
lines, then clears the byte; without it it draws nothing (nothing changed). The two buffers are painted in turn.

  HX_FLOOR_NOTE=<a build with NAM_FULL_NOTE=1 (or, with NOTE_FRESH=1, any FN6c build with Look A: the note parts in m4
  are run over it, note_locked set from its .fn6c.json)> python test_full_note.py
"""
import json
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import amp_list as al  # noqa: E402
import look_panel as lp  # noqa: E402

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_LR, UC_ARM_REG_SP,  # noqa: E402
                               UC_ARM_REG_PC)

BUILD = os.environ.get("HX_FLOOR_NOTE")
NEED = unittest.skipUnless(BUILD, "HX_FLOOR_NOTE (a NAM_FULL_NOTE=1 build, or NOTE_FRESH=1 with an FN6c Look A build)")
STACK, RET, OLDP, FOCUS = 0x20080000, 0x20098000, 0x20098010, 0x20098100
FB0, FB_SIZE, PAINT_FRAME = 0x285A3F50, 0xBB800, 0x28173654
HOME_VIEW = 0x2818C21C
FULL = HOME_VIEW + 0x5F
P1_SLOTS, P2_SLOTS = HOME_VIEW + 0x64, HOME_VIEW + 0x64 + 0x4C0
CORE = 0x284E03C0
REC0, REC_SIZE, REC_PID = CORE + 0x14, 0x54, 0x10
SPILL = 0x2818F624
FULL_PID, ENGINE_PID, LITE_PID = 383, 517, 380
LINE = 0x2529                           # the stand-in's path colour
P1_Y = 88
# path 2's row as the Floor lays it out under Look A (stock y 270, or 234 / 306 split; Look A's rows: 241, 211 / 272)
P2_Y, P2_SPLIT_Y = 241, 211


def built_places(tag):
    with open(lp.variant_paths(tag)[2], encoding="utf-8") as fh:
        man = json.load(fh)
    return {k: int(v, 16) for k, v in man["places"].items()}


class Floor:
    def __init__(self):
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(BUILD)
        im = sm.Image(sm.pa.get_entry_swapped(data, 0))
        with open(BUILD + ".fn6c.json", encoding="utf-8") as fh:
            lock = json.load(fh)["LOCK"]
        num = lambda v: v if isinstance(v, int) else int(v, 16)       # noqa: E731
        self.unlock, locked = num(lock["unlock"]), num(lock["locked"])
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
            u.mem_map(b, s)
        for _, p, l, d, _ in im.segs:
            u.mem_write(d, bytes(im.b[p:p + l]))
            if d < 0x28156D20 < d + l:                   # a reset-copy blob past stock segment 2 (the metronome's):
                u.mem_write(0x28156D20, bytes(d + l - 0x28156D20))  # the reset code zeroes it after the copy
        for a, w, q in al.look_blob(im)[1]:              # Look A's reset copy
            u.mem_write(a, bytes(im.b[q:q + 4 * w]))
        tag = self.tag = os.environ.get("NOTE_TAG") or self.tag_of(im)
        if os.environ.get("NOTE_FRESH") == "1":
            for a, path in zip((lp.VA, lp.FAR_VA), lp.variant_paths(tag)[:2]):
                u.mem_write(a, open(path, "rb").read())
            self.places = built_places(tag)
            self.w32(self.places["note_locked"], locked | 1)
        else:
            self.places = built_places(tag)
        assert self.u32(self.places["note_locked"]) == locked | 1, "note_locked is not the lock's"
        u.mem_write(RET, b"\x00\xbf\x00\xbf")
        u.mem_write(OLDP, b"\x70\x47")                   # the stock's home paint: the hook below stands in
        self.w32(lp.VA + 148, OLDP | 1)
        self.w32(lp.VA + 152, 0)                         # no settings bytes (Focus View off)
        self.paints, self.instructions = [], 0
        u.hook_add(UC_HOOK_CODE, self.stock_paint, begin=OLDP, end=OLDP)
        u.hook_add(UC_HOOK_CODE, self.count)
        if tag.startswith("nam_note_violet"):    # NAM_VIOLET reads the selected block (SEL_BLOCK, its preset's description):
            self.selected, self.pids = 0, {}        # stand-ins, none selected unless a test says (test_nam_violet.py)
            for at, f in ((0x281043E8, self.sel_stub), (0x28114A1C, self.obj_stub), (0x28148CCC, self.desc_stub)):
                u.hook_add(UC_HOOK_CODE, f, begin=at, end=at)
        self.p2_y, self.p2_shown, self.marked = P2_Y, True, False
        self.empty_core()
        self.w32(PAINT_FRAME, 0)
        for n in (0, 1):                                # the screen as the stock drew it before: both buffers
            self.u.mem_write(FB0 + FB_SIZE * n, bytes(FB_SIZE))
            for y in (P1_Y, self.p2_y):
                self.u.mem_write(FB0 + FB_SIZE * n + y * 1600 + 60 * 2, struct.pack("<H", LINE) * 680)

    @staticmethod
    def tag_of(im):
        """the image's note variant, by its far part's MD5 with note_locked put back to 0"""
        import hashlib
        a, w, q = [x for x in al.look_blob(im)[1] if x[0] == lp.FAR_VA][0]
        for tag in ("note", "nam_note", "nam_note_violet", "note_browse", "nam_note_browse", "nam_note_violet_browse"):
            far = bytearray(im.b[q:q + 4 * w])
            o = built_places(tag)["note_locked"] - lp.FAR_VA
            far[o:o + 4] = bytes(4)
            with open(lp.variant_paths(tag)[2], encoding="utf-8") as fh:
                if hashlib.md5(bytes(far)).hexdigest() == json.load(fh)["parts"]["far"]["md5"]:
                    return tag
        raise AssertionError("not a note variant's far part (NOTE_FRESH=1 and NOTE_TAG to run m4's over it)")

    # NAM_VIOLET's stand-ins: the selection, the preset, a block's description (+1 its preset id, 24 bits + 8 at +4)
    def sel_stub(self, uc, a, s, _):
        self.u.mem_write(uc.reg_read(UC_ARM_REG_R0), b"\0")
        self.ret(uc, self.selected)

    def obj_stub(self, uc, a, s, _):
        self.ret(uc, 0x28700000)

    def desc_stub(self, uc, a, s, _):
        pid = self.pids.get(uc.reg_read(UC_ARM_REG_R1))
        if pid is not None:
            self.u.mem_write(uc.reg_read(UC_ARM_REG_R2) + 1, struct.pack("<I", pid))
        self.ret(uc, 0 if pid is not None else 0xFFFFFFFF)

    @staticmethod
    def ret(uc, r0):
        uc.reg_write(UC_ARM_REG_R0, r0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    # memory
    def u32(self, a):
        return struct.unpack("<I", self.u.mem_read(a, 4))[0]

    def w32(self, a, v):
        self.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))

    def count(self, uc, a, s, _):
        self.instructions += 1

    # the Floor's state
    def empty_core(self):
        for k in range(32):
            self.w32(REC0 + REC_SIZE * k + REC_PID, 0xFFFFFFFF)
        self.u.mem_write(SPILL, b"\x00")
        self.w32(self.unlock, 0)

    def block(self, k, pid):
        self.w32(REC0 + REC_SIZE * k + REC_PID, pid)

    def full_preset(self):
        """path 1: a Full at position 3 (DSP 0); path 2: the engine (DSP 1, record 16)"""
        self.empty_core()
        self.block(3, FULL_PID)
        self.block(16, ENGINE_PID)

    def slots(self):
        """the slot pictures as the Floor has them (read on a unit): x 103 + 85 k, the row's y; shown (+0x1d) only
        where a block or the cursor is: path 1's block (k 3) and the cursor on it; every slot of path 2 is empty while
        locked, so none of its pictures is shown (row B 31 px under row A). p2_shown False: path 2's row not laid out
        (its places 0, as before the first layout)"""
        for p, y in ((0, P1_Y), (1, self.p2_y)):
            for k in range(16):
                w = HOME_VIEW + 0x64 + 0x4C0 * p + 0x4C * k
                laid = p == 0 or self.p2_shown
                self.w32(w + 0xC, 103 + 85 * (k & 7) if laid else 0)
                self.w32(w + 0x10, (y + (31 if k >= 8 else 0)) if laid else 0)
                self.u.mem_write(w + 0x1D, bytes([1 if p == 0 and k == 3 else 0]))

    # the paint
    def stock_paint(self, uc, a, s, _):
        n = self.u32(PAINT_FRAME) & 1
        full = self.u.mem_read(FULL, 1)[0]
        self.paints.append((n, full))
        if getattr(self, "line_only", False):
            self.u.mem_write(FB0 + FB_SIZE * n + self.p2_y * 1600 + 60 * 2, struct.pack("<H", LINE) * 680)
        if full and self.marked:                                          # (an item is drawn only while it is marked, once)
            self.marked = False
            fb = FB0 + FB_SIZE * n
            self.u.mem_write(fb + 60 * 1600, bytes(1600 * 280))           # the paths' area blanked
            for y in (P1_Y,) + ((self.p2_y,) if self.p2_shown else ()):
                self.u.mem_write(fb + y * 1600 + 60 * 2, struct.pack("<H", LINE) * 680)
        self.u.mem_write(FULL, b"\x00")
        uc.reg_write(UC_ARM_REG_R0, 0x77)

    def paint(self):
        """one home paint into the buffer the render loop is on, then the swap"""
        self.slots()
        u = self.u
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, RET | 1)
        u.ctl_flush_tb()
        self.instructions = 0
        u.emu_start(self.places["lp_home"] | 1, RET, count=20_000_000)
        assert u.reg_read(UC_ARM_REG_PC) == RET and u.reg_read(UC_ARM_REG_SP) == STACK
        assert u.reg_read(UC_ARM_REG_R0) == 0x77, "the stock paint's result"
        n = self.u32(PAINT_FRAME) & 1
        self.w32(PAINT_FRAME, n ^ 1)
        u.mem_write(FB0 + FB_SIZE * (n ^ 1), bytes(u.mem_read(FB0 + FB_SIZE * n, FB_SIZE)))     # the finished frame's copy
        return n

    def redraw(self):
        """the stock marks its items (a new preset, the row laid out anew): its next paint draws them all"""
        self.marked = True
        self.u.mem_write(FULL, b"\x01")

    def frame(self, n):
        return struct.unpack("<384000H", bytes(self.u.mem_read(FB0 + FB_SIZE * n, FB_SIZE)))

    def ink(self):
        rgb = 0x7F66FF if self.tag.startswith("nam_note_violet") else self.u32(0x280F87D4 + 0x2C * 12 + 0x1C)    # (NAM_VIOLET)
        return (rgb >> 19 & 31) * 3 // 4 << 10 | (rgb >> 11 & 31) * 3 // 4 << 5 | (rgb >> 3 & 31) * 3 // 4

    def note_in(self, n):
        """(box drawn in buffer n as the module recorded it, ink pixels anywhere in that buffer)"""
        f = self.frame(n)
        rec = self.u32(self.places["noted"] + 4 * n)
        return rec, sum(1 for v in f[60 * 800:340 * 800] if v == self.ink())


@NEED
class TestNote(unittest.TestCase):
    def both(self, f):
        return [f.paint() for _ in range(2)]

    def test_locked_draws_on_path2s_line(self):
        f = Floor()
        f.full_preset()
        self.both(f)
        for n in (0, 1):
            rec, ink = f.note_in(n)
            self.assertTrue(rec, n)
            self.assertGreater(ink, 40, "the note's letters")
            x, y = (rec - 1) >> 16, (rec - 1) & 0xFFFF
            self.assertEqual(x + 84, (103 + 103 + 85 * 7) // 2, "centred between the row's first and last slot")
            self.assertEqual(y + 11, P2_Y, "centred on the line")
            fr = f.frame(n)
            self.assertEqual(fr[P2_Y * 800 + 70], LINE, "the line outside the box kept")
            self.assertEqual(fr[P2_Y * 800 + x - 1], LINE)
            self.assertEqual(sum(1 for v in fr[:P2_Y * 800 - 20 * 800] if v == f.ink()), 0, "nothing above the box")

    def test_every_slot_of_path2_empty(self):
        """The Floor shows no picture of an empty slot (+0x1d 0), and the lock leaves all of path 2's slots empty: the
        note goes by the row's places, not its pictures (on the unit the note never showed while it went by them)"""
        f = Floor()
        f.full_preset()
        f.slots()
        self.assertEqual([f.u.mem_read(P2_SLOTS + 0x4C * k + 0x1D, 1)[0] for k in range(16)], [0] * 16)
        self.both(f)
        for n in (0, 1):
            rec, ink = f.note_in(n)
            self.assertTrue(rec, n)
            self.assertGreater(ink, 40)

    def test_row_not_one_line_draws_nothing(self):
        """A row whose slots are not on one line (one place set apart) is not taken for path 2's row: nothing"""
        f = Floor()
        f.full_preset()
        f.slots()
        f.w32(P2_SLOTS + 0x4C * 5 + 0x10, P2_Y + 40)
        u = f.u
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, RET | 1)
        u.ctl_flush_tb()
        u.emu_start(f.places["note_box"] | 1, RET, count=1_000_000)
        self.assertEqual(u.reg_read(UC_ARM_REG_R0), 0)

    def test_not_locked_cases(self):
        """no Full; only the engine left over (Full removed by hand, the lock's heal not yet run); Spillover on;
        UNLOCK set; a Lite on path 1 with the engine: nothing drawn"""
        cases = {"empty": lambda f: f.empty_core(),
                 "engine only": lambda f: (f.empty_core(), f.block(16, ENGINE_PID)),
                 "full only": lambda f: (f.empty_core(), f.block(3, FULL_PID)),
                 "spillover": lambda f: (f.full_preset(), f.u.mem_write(SPILL, b"\x01")),
                 "unlocked": lambda f: (f.full_preset(), f.w32(f.unlock, 1)),
                 "lite": lambda f: (f.empty_core(), f.block(3, LITE_PID), f.block(16, ENGINE_PID))}
        for name, set_up in cases.items():
            f = Floor()
            set_up(f)
            self.both(f)
            for n in (0, 1):
                self.assertEqual(f.note_in(n), (0, 0), name)

    def test_full_removed_leaves_nothing(self):
        """locked, then the Full goes, with the stock's own redraw (another preset) or none: from the first paint on both
        buffers are as they were before the note, the line whole and no part of a letter left; what the stock draws there
        in that paint stays; nothing is asked of the stock"""
        for redrawn in (True, False):
            f = Floor()
            before = f.frame(0)
            f.full_preset()
            self.both(f)
            self.assertNotEqual(f.frame(0), before)
            f.empty_core()
            f.block(16, ENGINE_PID)
            if redrawn:
                f.redraw()
            f.paints.clear()
            for k in range(3):
                f.paint()
                for n in (0, 1):
                    self.assertEqual(f.note_in(n), (0, 0))
                    left = [(i % 800, i // 800) for i, (a, b) in enumerate(zip(f.frame(n), before)) if a != b]
                    self.assertEqual(left[:4], [], (redrawn, k, n, len(left)))
            self.assertEqual([p[1] for p in f.paints], [int(redrawn), 0, 0], "nothing asked")

    def test_steady_no_flicker_no_repaint(self):
        """locked and nothing changing: every paint draws the same box again, never asks for a full repaint; cost"""
        f = Floor()
        f.full_preset()
        self.both(f)
        f.paints.clear()
        costs = []
        for _ in range(6):
            before = [f.frame(n) for n in (0, 1)]
            n = f.paint()
            costs.append(f.instructions)
            self.assertEqual(f.frame(n), before[n], "the buffer as it was: no flicker")
        self.assertEqual([p[1] for p in f.paints], [0] * 6)
        print(f"\nlp_home with the note: {max(costs)} instructions a paint (the stand-in paint not counted)")

    def test_moves_with_the_row_and_goes_with_it(self):
        """path 2's row moves (here to the split layout's row A, 241 -> 211): the old box wiped, the new one drawn,
        nothing left at the old place; path 2's row not laid out: nothing, wiped"""
        f = Floor()
        f.full_preset()
        self.both(f)
        f.p2_y = P2_SPLIT_Y
        f.redraw()
        self.both(f)
        for n in (0, 1):
            rec, ink = f.note_in(n)
            self.assertEqual((rec - 1) & 0xFFFF, P2_SPLIT_Y - 11)
            fr = f.frame(n)
            self.assertEqual(sum(1 for v in fr[(P2_Y - 15) * 800:(P2_Y + 15) * 800] if v == f.ink()), 0,
                             "nothing at the old place")
        f.p2_shown = False
        self.both(f)
        for n in (0, 1):
            self.assertEqual(f.note_in(n), (0, 0))

    def test_stock_redraws_the_line(self):
        """locked, and the stock redraws path 2's line alone (a dirty rectangle, no full repaint): the note is drawn
        again over it in that buffer; with nothing redrawn it is not drawn again"""
        f = Floor()
        f.full_preset()
        self.both(f)
        f.line_only = True
        n = f.paint()
        f.line_only = False
        self.assertGreater(f.note_in(n)[1], 40)
        fr = f.frame(n)
        rec = f.note_in(n)[0] - 1
        self.assertEqual(fr[P2_Y * 800 + (rec >> 16) + 2], 0, "the box black at its margin, not the line")

    def test_preset_change_full_repaint(self):
        """a preset change (the stock repaints everything) keeps the note on a locked preset, both buffers"""
        f = Floor()
        f.full_preset()
        self.both(f)
        f.redraw()
        self.both(f)
        for n in (0, 1):
            self.assertGreater(f.note_in(n)[1], 40)

    def test_focus_view(self):
        """Focus View on (the settings' byte 2 = 1, a block chosen): no note, the old one wiped"""
        f = Floor()
        f.full_preset()
        self.both(f)
        f.u.mem_write(FOCUS, bytes([0, 0, 1, 0]))
        f.w32(lp.VA + 152, FOCUS)
        # no_picture(): the selection (0x281043e8), the preset (0x28114a1c), the block's description (0x28148ccc,
        # 0 and no word of it -1 here: a block with a picture, so Focus View shows): stand-ins
        for at, r0 in ((0x281043E8, 3), (0x28114A1C, 0x28700000), (0x28148CCC, 0)):
            f.u.hook_add(UC_HOOK_CODE, lambda uc, a, s, ud, r=r0: (uc.reg_write(UC_ARM_REG_R0, r),
                                                                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))),
                         begin=at, end=at)
        self.both(f)
        for n in (0, 1):
            self.assertEqual(f.note_in(n), (0, 0))


if __name__ == "__main__":
    unittest.main()
