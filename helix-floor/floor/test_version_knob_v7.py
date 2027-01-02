"""version_knob v7, the controller entries kept across a version step: test_version_knob's Floor (the stock knob panel,
turn step and draw windows of 3.80.0 in unicorn, the leaf calls stand-ins) with the UI's controller table added as a
stand-in at MODEL + 0x14c (64 rows of 0x48 B, the layout the Floor's dumps show), the Controller knob's assignment
0x280a8d68 a stand-in that makes a row as the firmware's does (min 0, max 1, the word as passed), and the row's send
0x280a8c10 a stand-in that records the row. The type change's stand-in drops the block's rows, as the Floor does.
What it cannot show: the firmware's own assignment and send (their messages, the engine taking them), the order the
engine handles them in, and whether a draw is a safe place for them: those are the Floor trial's.

    HX_FLOOR_HXF=... python -m pytest test_version_knob_v7.py
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_knob as vk  # noqa: E402
import test_version_knob as tvk  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP  # noqa: E402

MODEL = 0x20009000
ROWS = MODEL + 0x14C
UI_MODEL, ASSIGN, SEND = 0x280928AC, 0x280A8D68, 0x280A8C10
FS_OBJ, FS_TYPE = 0x281855BC, 0x280BE1C8                   # the footswitch object; the Type knob's call
F012, F084, F0, F1 = 0x3DF5C28F, 0x3F570A3D, 0, 0x3F800000


def row_bytes(k, ctl, word, block, slot, lo=F0, hi=F1, byte=0, x=0, kind=0, b40=0):
    r = bytearray(0x48)
    r[0x10] = ctl
    struct.pack_into("<I", r, 0x14, word)
    r[0x18] = 3
    struct.pack_into("<I", r, 0x1C, lo)
    r[0x20] = 3
    struct.pack_into("<I", r, 0x24, hi)
    r[0x28] = kind
    struct.pack_into("<IiI", r, 0x2C, block, -3 if x else -2, slot)
    r[0x38] = byte
    struct.pack_into("<I", r, 0x3C, x)
    r[0x40] = b40
    r[0x44], r[0x45], r[0x46] = k, 1, 0
    return bytes(r)


@unittest.skipUnless(tvk.STOCK_HXF and os.path.isfile(tvk.STOCK_HXF), "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class FloorE(tvk.Floor):
    def __init__(self, rows=(), drop=True, **kw):
        super().__init__(**kw)
        u = self.u
        u.mem_map(0x20010000, 0x10000)                      # v9: the snapshot records (MODEL + 0xd49a ..), all 0 here
        for k in range(64):
            u.mem_write(ROWS + 0x48 * k, bytes(0x44) + b"\x40\0\0\0")
        for k, r in enumerate(rows):
            u.mem_write(ROWS + 0x48 * k, row_bytes(k, *r))
        self.drop, self.sent, self.assigned, self.refuse_ctl, self.typed = drop, [], [], (), []
        for a in (UI_MODEL, SEND, FS_TYPE):
            u.hook_add(UC_HOOK_CODE, self._stub, begin=a, end=a)

    def rows(self):
        out = []
        for k in range(64):
            r = bytes(self.u.mem_read(ROWS + 0x48 * k, 0x48))
            if r[0x44] != 0x40:
                out.append(r)
        return out

    def _stub(self, u, addr, size, _):
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if addr == UI_MODEL:
            u.reg_write(UC_ARM_REG_R0, MODEL)
            u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))
            return
        if addr == SEND:
            self.sent.append((r[0], r[1], bytes(u.mem_read(r[1], 0x48))))
            u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))
            return
        if addr == FS_TYPE:                                 # the Type knob's call: switch r1's type byte = r2
            self.typed.append((r[0], r[1], r[2], len(self.sent)))
            u.mem_write(r[0] + 0x28 + 0x20 * r[1], bytes([r[2] & 0xFF]))
            u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))
            return
        if addr == ASSIGN:                                  # the Controller knob's assignment, as the firmware fills a row
            sp = u.reg_read(UC_ARM_REG_SP)
            w0, slot, byte, x = struct.unpack("<iIII", u.mem_read(sp, 16))
            self.assigned.append((r[0], r[1], r[2], r[3], slot, byte & 0xFF, x))
            if r[1] in self.refuse_ctl:                     # the firmware's refusal (a busy switch): its toast, no row
                u.reg_write(UC_ARM_REG_R0, 0)
                u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))
                return
            for k in range(64):
                if u.mem_read(ROWS + 0x48 * k + 0x44, 1)[0] == 0x40:
                    u.mem_write(ROWS + 0x48 * k, row_bytes(k, r[1], r[2], r[3], slot, byte=byte & 0xFF, x=x))
                    break
            if 6 <= r[1] <= 17:                             # a fresh switch registration: Latching
                u.mem_write(FS_OBJ + 0x28 + 0x20 * (r[1] - 6), b"\0")
            u.reg_write(UC_ARM_REG_R0, 1)
            u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))
            return
        if addr == 0x28148A8C and self.drop and not self.refuse and not self.later:   # the type change drops the rows
            self.drop_rows(r[1])
        super()._stub(u, addr, size, _)

    def drop_rows(self, block):
        for k in range(64):
            a = ROWS + 0x48 * k
            rb = bytes(self.u.mem_read(a, 0x48))
            if rb[0x44] != 0x40 and rb[0x28] == 0 and struct.unpack_from("<I", rb, 0x2C)[0] == block:
                self.u.mem_write(a + 0x44, b"\x40")

    def finish(self):
        if self.queued:
            if self.drop:
                self.drop_rows(self.queued[0])
            super().finish()


EXP_BASS = (1, 0, 5, 2, F012, F084)                         # ctl, word, block, slot, min, max
SNAP_INPUT = (0x13, 4, 5, 1)
OTHER_BLOCK = (2, 4, 7, 0)


def version(rows, **kw):
    f = FloorE(rows=rows, **kw)
    f.panel()
    f.select(5, 0, 380)
    f.draw(0, 380)
    return f


def codes(f):
    return [(c, i) for _, c, i, *_ in f.trace() if c >= 0x30]


@unittest.skipUnless(tvk.STOCK_HXF and os.path.isfile(tvk.STOCK_HXF), "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestEntries(unittest.TestCase):
    def test_exp_entry_back_with_its_bounds_stubbed_body(self):
        f = version([EXP_BASS, OTHER_BLOCK, (0x20, 0, 5, 3)])  # (v8: a snapshot entry on the block refuses the step:
        f.vturn(1)                                         # test_version_knob_guard)
        self.assertEqual(f.blocks[5], 516)
        self.assertEqual([r[0x10] for r in f.rows()], [2], "the step dropped the block's rows (the stand-in)")
        self.assertEqual(f.assigned, [], "nothing re-created in the step itself")
        f.draw(0, 516)                                      # the late restore ends: armed, re-made at once (v9.1)
        self.assertEqual(f.assigned, [(MODEL, 1, 0, 5, 2, 0, 0)], "EXP 1 only: controller 0x20 left out")
        self.assertEqual(len(f.sent), 1)
        model, at, row = f.sent[0]
        self.assertEqual(model, MODEL)
        self.assertEqual(struct.unpack_from("<II", row, 0x1C)[0], F012)
        self.assertEqual(struct.unpack_from("<I", row, 0x24)[0], F084)
        self.assertEqual((row[0x10], struct.unpack_from("<I", row, 0x14)[0], row[0x18], row[0x20]), (1, 0, 3, 3))
        self.assertEqual(sorted(r[0x10] for r in f.rows()), [1, 2], "the other block's row untouched")
        c = codes(f)
        self.assertEqual(c[0], (0x31, 0), "controller 0x20 left out")
        self.assertEqual(c[1], (0x30, 0))
        self.assertEqual(c[-3:], [(0x32, 0), (0x34, 0), (0x35, 0)])
        t = [x for x in f.trace() if x[1] == 0x30][0]
        self.assertEqual(t[3:], (1, 5, 1), "saved 1, block 5, 1 left out")
        f.draw(0, 516)
        self.assertEqual(len(f.assigned), 1, "once")

    def test_kept_when_the_capture_moves_stubbed_body(self):
        """A version that cannot play the capture: the filter moves the block to another number. The entries come back,
        on that step and on the step back; the number is written once, not at every look."""
        for later in (False, True):
            with self.subTest(later=later):
                f = version([EXP_BASS])
                f.filter, f.later = True, later
                for delta, pid, number in ((1, 516, 1), (-1, 380, 9)):
                    f.step(delta)
                    f.finish()
                    n, sets = len(f.assigned), 0
                    for _ in range(4):
                        f.draw(0, pid)
                        sets += len([c for c in f.calls if c[0] == "set" and c[1] == 0])
                    self.assertEqual((f.blocks[5], f.params[5][0][1]), (pid, number))
                    self.assertLessEqual(sets, 1)
                    self.assertEqual([(a[1], a[4]) for a in f.assigned[n:]], [(1, 2)], pid)
                    self.assertEqual([r[0x10] for r in f.rows()], [1])

    def test_two_steps_and_back_stubbed_body(self):
        """A second step 0..2 draws after the first, the type change at once or late: it goes on, or is refused while the
        first's entries are to come. The values, the number and the entry are what they were, and so after a step back."""
        for rows in ([EXP_BASS], []):
            for later in (False, True):
                for drawn in (0, 1, 2):
                    with self.subTest(rows=len(rows), later=later, drawn=drawn):
                        f = version(rows)
                        before = list(f.params[5])
                        f.later = later
                        f.step(1)
                        f.finish()
                        for _ in range(drawn):
                            f.draw(0, 516)
                        f.unaligned = False                 # (a draw here starts from the test's own stack)
                        waits = f.byte(tvk.BASE + f.syms["vk_ents"]) not in (0, 4)
                        f.step(1)
                        f.finish()
                        self.assertFalse(f.unaligned, "the stack at the step's stock calls")
                        pid = 516 if waits else 572
                        self.assertEqual([x[2] for x in f.trace() if x[1] == 0x39], [6] if waits else [])
                        for p, delta in ((pid, -1), ({516: 380, 572: 516}[pid], 0)):
                            for _ in range(5):
                                f.draw(0, p)
                            self.assertEqual((f.blocks[5], f.params[5]), (p, before))
                            self.assertEqual([(r[0x10], struct.unpack_from("<I", r, 0x34)[0]) for r in f.rows()],
                                             [(1, 2)] * len(rows))
                            if rows:
                                self.assertEqual(struct.unpack_from("<I", f.sent[-1][2], 0x1C)[0], F012)
                            f.step(delta)
                            f.finish()

    def test_a_fast_step_back_keeps_a_number_of_one_version(self):
        """Capture 9 holds an A2 Lite only: a step to Lite 16 moves the Model off it (the IR/NAM filter), and a step back is on
        9 again, however few draws came between and whether the type changed at once or late."""
        for later in (False, True):
            for drawn in range(4):
                with self.subTest(later=later, drawn=drawn):
                    f = version([])
                    before = list(f.params[5])
                    f.filter, f.later = True, later
                    f.step(1)
                    f.finish()
                    for _ in range(drawn):
                        f.draw(0, 516)
                    f.step(-1)
                    f.finish()
                    for _ in range(5):
                        f.draw(0, f.blocks[5])
                    self.assertEqual((f.blocks[5], f.params[5]), (380, before))

    def test_a_card_after_a_late_type_stubbed_body(self):
        """The browser's Lite 14 card right after a step whose type landed late, before any draw: the values stay."""
        f = version([])
        before = list(f.params[5])
        f.later = True
        f.step(1)
        f.finish()
        f.card(2)
        f.finish()
        for _ in range(4):
            f.draw(0, 572)
        self.assertEqual((f.blocks[5], f.params[5]), (572, before))

    def test_a_step_before_the_type_landed_refused_stubbed_body(self):
        """The first step's type change still on its way: a second step is refused (T 39 6) and nothing is lost."""
        for rows in ([EXP_BASS], []):
            with self.subTest(rows=len(rows)):
                f = version(rows)
                before = list(f.params[5])
                f.later = True
                f.step(1)
                f.step(1)
                self.assertEqual([x[2] for x in f.trace() if x[1] == 0x39], [6])
                self.assertEqual(f.queued, (5, 516))
                f.finish()
                for _ in range(4):
                    f.draw(0, 516)
                self.assertEqual((f.blocks[5], f.params[5], len(f.assigned)), (516, before, len(rows)))
                f.step(1)
                self.assertEqual(f.queued, (5, 572))

    def test_second_step_without_room_stubbed_body(self):
        """The second step refused by the stock (no DSP room): the first one's entry is there."""
        for drawn in (0, 1):
            with self.subTest(drawn=drawn):
                f = version([EXP_BASS])
                f.step(1)
                for _ in range(drawn):
                    f.draw(0, 516)
                f.refuse = True
                f.step(1)
                for _ in range(4):
                    f.draw(0, 516)
                self.assertEqual(f.blocks[5], 516)
                self.assertEqual([r[0x10] for r in f.rows()], [1])

    def test_another_preset_gets_nothing_stubbed_body(self):
        """The preset changes before the next draws, to one with the same type on the same block."""
        for later in (False, True):
            with self.subTest(later=later):
                f = version([EXP_BASS])
                f.later = later
                f.step(1)
                f.finish()
                f.u.mem_write(tvk.PRESET_IDX, struct.pack("<I", 0x4321))
                f.params[5] = [(2, 3)] + [(3, 0x3F000000)] * 6 + [(1, 0)]
                other = list(f.params[5])
                for _ in range(4):
                    f.draw(0, 516)
                self.assertEqual((f.params[5], f.assigned), (other, []))
                self.assertEqual(f.byte(tvk.BASE + f.syms["vk_ents"]), 0)

    def test_the_word_comes_back_stubbed_body(self):
        f = version([(1, 4, 5, 0, F0, F1), (2, 4, 5, 2, F012, F1)])   # factory EXP 1 / EXP 2 entries carry 4
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual([(a[1], a[2], a[4]) for a in f.assigned], [(1, 4, 0), (2, 4, 2)])
        self.assertEqual([struct.unpack_from("<I", s[2], 0x14)[0] for s in f.sent], [4, 4])
        self.assertEqual(struct.unpack_from("<I", f.sent[1][2], 0x1C)[0], F012)

    def test_rows_not_dropped_waits_then_gives_up_stubbed_body(self):
        f = version([EXP_BASS], drop=False)
        f.vturn(1)
        for _ in range(20):
            f.draw(0, 516)
        self.assertEqual(f.assigned, [])
        self.assertEqual(f.sent, [])
        g = [x for x in f.trace() if x[1] == 0x37]
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0][3], 4, "the block's rows still there")
        self.assertEqual(len([x for x in f.trace() if x[1] == 0x36]), 16)

    def test_another_block_selected_keeps_them_stubbed_body(self):
        """v9.1: another block selected before the first draw: the keep follows its own block (v9: dropped, T 37 2)."""
        f = version([EXP_BASS])
        f.vturn(1)
        f.select(6, 0, 380)                                 # the selection word now another block's
        f.draw(0, 380)
        self.assertEqual([(a[1], a[3]) for a in f.assigned], [(1, 5)], "EXP 1 made again on block 5")
        self.assertEqual([x for x in f.trace() if x[1] == 0x37], [])

    def test_another_preset_drops_them_stubbed_body(self):
        """v9.1: a preset load (PRESET_IDX) before the re-create: nothing made (T 37 2)."""
        f = version([EXP_BASS])
        f.vturn(1)
        f.u.mem_write(tvk.PRESET_IDX, struct.pack("<I", 0x4321))
        f.draw(0, 516)
        self.assertEqual(f.assigned, [])
        self.assertEqual([x[3] for x in f.trace() if x[1] == 0x37], [2])

    def test_off_saves_nothing_stubbed_body(self):
        f = version([EXP_BASS])
        f.u.mem_write(tvk.BASE + f.syms["vk_emask"], bytes(4))
        f.u.mem_write(tvk.BASE + f.syms["vk_skeep"], bytes(1))   # (v9: and the snapshot keep off)
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(f.assigned, [])
        self.assertEqual(codes(f), [])

    def test_more_rows_than_room_gives_up_stubbed_body(self):
        f = version([(1, 0, 5, s) for s in range(9)])
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(f.assigned, [])
        g = [x for x in f.trace() if x[1] == 0x37]
        self.assertEqual((g[0][3], g[0][4]), (1, 8), "eight fit (v7.3), the ninth gives up")

    def test_eight_rows_fit_stubbed_body(self):
        f = version([(1, 0, 5, s) for s in range(8)])
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual([a[4] for a in f.assigned], list(range(8)))

    def test_footswitch_momentary_comes_back_stubbed_body(self):
        """FS5 (controller 10, switch 4) Momentary and FS1 (controller 6) Latching on the block, EXP 1 too: the type
        bytes are read at the save; after the re-create only FS5 gets 0x280be1c8(fs, 4, 1), after its row's send (T 38);
        FS1 and EXP 1 get no call; the row's +0x40 byte (the snapshots leave it alone) comes back as it was."""
        rows = [(10, 0, 5, 2, F012, F084, 0, 0, 0, 1), (6, 0, 5, 4), (1, 0, 5, 3)]
        f = version(rows)
        f.u.mem_write(tvk.BASE + f.syms["vk_emask"], struct.pack("<I", 0x3FFC6))
        f.u.mem_write(FS_OBJ + 0x28 + 0x20 * 4, b"\x01")   # FS5 Momentary
        f.u.mem_write(FS_OBJ + 0x28, b"\x00")              # FS1 Latching
        f.vturn(1)
        f.u.mem_write(FS_OBJ + 0x28 + 0x20 * 4, b"\x00")   # the step frees the switch: its type back to Latching
        self.assertEqual(f.typed, [])
        f.draw(0, 516)                                      # (v9.1: the draw that ends the late restore re-creates)
        self.assertEqual([(a[1], a[2], a[4]) for a in f.assigned], [(10, 0, 2), (6, 0, 4), (1, 0, 3)])
        self.assertEqual(f.typed, [(FS_OBJ, 4, 1, 1)], "FS5 only, after its own row's send")
        self.assertEqual(f.u.mem_read(FS_OBJ + 0x28 + 0x20 * 4, 1)[0], 1)
        fs = f.sent[0][2]
        self.assertEqual((fs[0x10], fs[0x40]), (10, 1), "the row's +0x40 byte as before")
        self.assertEqual(struct.unpack_from("<I", fs, 0x1C)[0], F012)
        self.assertEqual(struct.unpack_from("<I", fs, 0x24)[0], F084)
        c = codes(f)
        self.assertEqual(c[-8:], [(0x32, 0), (0x34, 0), (0x38, 0), (0x32, 1), (0x34, 1), (0x32, 2), (0x34, 2),
                                  (0x35, 0)])
        t38 = [x for x in f.trace() if x[1] == 0x38][0]
        self.assertEqual(t38[3:6], (10, 1, 1), "controller 10, Momentary, the byte read back")

    def test_footswitch_type_not_read_for_exp_stubbed_body(self):
        """An EXP entry's saved type is 0 whatever lies at the footswitch object: no Type call."""
        f = version([EXP_BASS])
        for i in range(12):
            f.u.mem_write(FS_OBJ + 0x28 + 0x20 * i, b"\x01")
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(len(f.assigned), 1)
        self.assertEqual(f.typed, [])

    def test_refused_assignment_goes_on_stubbed_body(self):
        f = version([(10, 0, 5, 2), (1, 0, 5, 3)])
        f.u.mem_write(tvk.BASE + f.syms["vk_emask"], struct.pack("<I", 0x3FFC6))
        f.refuse_ctl = (10,)
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        t32 = [x for x in f.trace() if x[1] == 0x32]
        self.assertEqual([(x[4], x[5]) for x in t32], [(0, 0), (1, f.sent[0][1])], "refused: result 0, no row; then EXP")
        t35 = [x for x in f.trace() if x[1] == 0x35]
        self.assertEqual(t35[0][3:5], (2, 1))

    def test_refused_change_drops_them_stubbed_body(self):
        f = version([EXP_BASS])
        f.refuse = True
        f.vturn(1)
        f.draw(0, 380)
        f.draw(0, 380)
        self.assertEqual(f.assigned, [])
        g = [x for x in f.trace() if x[1] == 0x37]
        self.assertEqual(g[0][3], 5)

    def test_footswitch_only_when_its_bit_is_set_stubbed_body(self):
        f = version([(8, 0, 5, 3)])                         # a footswitch: outside an EXP-only mask
        f.u.mem_write(tvk.BASE + f.syms["vk_emask"], struct.pack("<I", 0x6))
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(f.assigned, [])
        f = version([(8, 0, 5, 3)])
        f.u.mem_write(tvk.BASE + f.syms["vk_emask"], struct.pack("<I", (1 << 1) | (1 << 2) | (1 << 8)))
        f.vturn(1)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual([a[1] for a in f.assigned], [8])

    def test_module_size(self):
        code, syms = vk.load()
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto"))
        import version_knob_live as vkl
        self.assertLessEqual(len(code), vkl.TEND - vkl.TBASE, "the RAM trial's range")
        self.assertLessEqual(len(code), vk.HOME_END - vk.HOME, "the build's home in segment 2")
        self.assertEqual(code[syms["vk_emask"]:syms["vk_emask"] + 4], struct.pack("<I", 6), "EXP 1 and EXP 2")

    def test_build_mask(self):
        """The build writes vk_emask: every controller but the snapshots by default, NAM_VERSION_KNOB_KEEP narrows it,
        anything outside KEEP_ALL (the snapshot controller 0x13 among them) is refused."""
        self.assertEqual(vk.keep_mask({}), 0x7FFFE)
        self.assertEqual(vk.keep_mask({vk.KEEP_ENV: "0x6"}), 0x6)
        self.assertEqual(vk.keep_mask({vk.KEEP_ENV: "0"}), 0)
        for bad in ("0x80000", "0x1", "0x100000"):
            with self.assertRaises(AssertionError):
                vk.keep_mask({vk.KEEP_ENV: bad})
        code, syms = vk.load()
        mod, _ = vk.build((0,) * 5, 1, code, syms, mask=0x46)
        self.assertEqual(struct.unpack_from("<I", mod, syms["vk_emask"])[0], 0x46)

    def test_live_tool_knows_this_module(self):
        """version_knob_live's V16_SYMS is this module's map (a two-knob step 2 image's hooks and words are found by it)."""
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto"))
        import version_knob_live as vkl
        code, syms = vk.load()
        self.assertEqual(vkl.V16_SYMS, {**{k: syms[k] for k in vkl.V16_SYMS if k != "size"}, "size": len(code)})
        self.assertIs(vkl.IMAGE_SYMS[-1][1], vkl.V16_SYMS)


if __name__ == "__main__":
    unittest.main()
