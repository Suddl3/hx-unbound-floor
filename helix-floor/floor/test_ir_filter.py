"""ir_filter: m4/ir_filter.bin run in unicorn (Thumb) with the firmware's side stubbed.

if_send: classes from the IR load (0xf0) and clear (0xf1) messages, every message passed on to the kernel's send with
r0-r3, lr and sp unchanged. if_step: the stock step is called with the caller's arguments, then the slot knob of IR /
NAM / NAM Pedal blocks moves on to the next slot of its class in the turn's direction (or stays); other parameters and
blocks are left alone; a step of 0 settles the slot on the block's class, and if_assign makes one after every
assignment. The NAM Full block (TestFullStore): with if_full / if_sb written, its Model knob steps through the
store numbers whose name cache word holds a capture, never by the classes. Also the assembled bytes against the
committed binary when zig is installed.
Mutation run (python test_ir_filter.py --mutants): each of MUTANTS (m4/ir_filter.s) must fail a test."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ir_filter as f  # noqa: E402
import settings  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R9, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PC)

BASE = 0x1001F000
NAM_PID, LITE_PID, PEDAL_PID, OTHER_AMP = 380, 516, 768, 100
KERNEL, STEP, RET = 0x1000DFA0, 0x28122A48, f.WINDOW_RET
BODY, ADJUST, BLOCK_DESC = 0x28148908, 0x2814B134, 0x28148CCC
CORE_REST, CORE7_REST = f.CORE + 8, f.CORE7 + 8
CTX, BLOCK, DESC = 0x20005000, 0x0A, 0x20006000
STACK, MSG, BUF, QUERY, META = 0x20008000, 0x20001000, 0x20002000, 0x20003000, 0x20004000
CALLER_LR = 0x28050001
SWITCH = 0x284E89C8                                  # the switch's pack word: the main store's value of ID 58
SWITCH_FIELD = (3, 1, 1, 0, 1, 1)                    # if_fld: lsb 3, mask, default - min, min, max, default (On)
NAM_HEAD = [0x3F000000, 0xBF000000, 0x40400000, 0x3E800000, 0x3FE9E000]          # 0.5, -0.5, 3.0, 2^-2, 1871/1024
PEDAL_HEAD = NAM_HEAD[:4] + [0x3F1CC000]                                          # word 4 = 627/1024
IR_HEAD = [0x3C23D70A, 0x3B800000, 0xBB000000, 0, 0]


def bits(x):
    """A decimal value as the 32-bit word the step reads and writes."""
    return struct.unpack("<I", struct.pack("<f", x))[0]


class Machine:
    def __init__(self):
        code, self.syms = f.build([NAM_PID, LITE_PID], PEDAL_PID)
        self.code = code
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((BASE & ~0xFFF, 0x2000), (KERNEL & ~0xFFF, 0x1000), (0x28120000, 0x40000),
                           (0x20000000, 0x10000), (SWITCH & ~0xFFF, 0x1000)):
            u.mem_map(base, size)
        u.mem_write(BASE, code)
        self.set_switch(1)                                # IR / Slot Filter: On (its default)
        self.step_new = None
        self.step_ret = 0
        self.step_args = None
        u.hook_add(UC_HOOK_CODE, self._stub, begin=STEP, end=STEP + 1)
        self.calls = []
        self.body_ret = 0
        u.hook_add(UC_HOOK_CODE, self._body, begin=BODY, end=BODY + 1)
        u.hook_add(UC_HOOK_CODE, self._adjust, begin=ADJUST, end=ADJUST + 1)
        self.desc, self.desc_ret = (12, 0), 0             # the assigned block's category and type
        u.hook_add(UC_HOOK_CODE, self._desc, begin=BLOCK_DESC, end=BLOCK_DESC + 1)
        u.hook_add(UC_HOOK_CODE, self._core_rest, begin=CORE_REST, end=CORE_REST + 1)
        u.hook_add(UC_HOOK_CODE, self._core_rest, begin=CORE7_REST, end=CORE7_REST + 1)

    def _stub(self, u, addr, size, _):
        """The stock step: record its arguments, write the new value to [out + 4], return step_ret."""
        sp = u.reg_read(UC_ARM_REG_SP)
        out, = struct.unpack("<I", u.mem_read(sp, 4))
        self.step_args = (u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2),
                          u.reg_read(UC_ARM_REG_R3), out, sp)
        if self.step_new is not None:
            u.mem_write(out + 4, struct.pack("<i", self.step_new))
        u.reg_write(UC_ARM_REG_R0, self.step_ret & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _body(self, u, addr, size, _):
        self.calls.append(("body", u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2),
                           u.reg_read(UC_ARM_REG_R3)))
        u.reg_write(UC_ARM_REG_R4, 0xDEAD)                       # a callee may use r4 (it saves it): the wrapper must not rely on it
        u.reg_write(UC_ARM_REG_R0, self.body_ret & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _core_rest(self, u, addr, size, _):
        """The rest of a core assignment: check what the replayed first 8 bytes left, then its own epilogue
        (add sp; pop {r4-r7, pc} / {r4-r8, pc}) with r0 = body_ret."""
        sp = u.reg_read(UC_ARM_REG_SP)
        core7 = addr == CORE7_REST
        frame, n = (0x20, 6) if core7 else (0x14, 5)
        saved = struct.unpack("<%dI" % n, u.mem_read(sp + frame, 4 * n))
        self.calls.append(("core7" if core7 else "core", u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1),
                           u.reg_read(UC_ARM_REG_R2), u.reg_read(UC_ARM_REG_R7) if core7 else u.reg_read(UC_ARM_REG_R3),
                           u.reg_read(UC_ARM_REG_R4) if not core7 else None, saved[0]))
        u.reg_write(UC_ARM_REG_R4, saved[0])
        u.reg_write(UC_ARM_REG_SP, sp + frame + 4 * n)
        u.reg_write(UC_ARM_REG_R0, self.body_ret & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, saved[-1])

    def _desc(self, u, addr, size, _):
        """The block's description (0x34 bytes): its category at +12, its type at +13."""
        assert (u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_SP) % 8) == (CTX, BLOCK, 0)
        out = bytearray(b"\xff" * 0x34)
        out[12:14] = self.desc
        u.mem_write(u.reg_read(UC_ARM_REG_R2), bytes(out))
        u.reg_write(UC_ARM_REG_R0, self.desc_ret & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _adjust(self, u, addr, size, _):
        sp = u.reg_read(UC_ARM_REG_SP)
        q = struct.unpack("<iiB", u.mem_read(u.reg_read(UC_ARM_REG_R2), 9))
        self.calls.append(("adjust", u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1), q, u.reg_read(UC_ARM_REG_R3),
                           u.mem_read(sp, 1)[0], sp % 8))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def assign(self, ret=0, entry="if_assign"):
        """Run if_assign as the browser calls the stub; returns (r0, the calls made)."""
        u = self.u
        self.calls, self.body_ret = [], ret
        regs = {UC_ARM_REG_R0: CTX, UC_ARM_REG_R1: BLOCK, UC_ARM_REG_R2: DESC, UC_ARM_REG_R4: 0x44,
                UC_ARM_REG_R5: 0x55, UC_ARM_REG_LR: CALLER_LR, UC_ARM_REG_SP: STACK}
        for r, v in regs.items():
            u.reg_write(r, v)
        u.emu_start((BASE + self.syms[entry]) | 1, CALLER_LR & ~1, count=500)
        assert u.reg_read(UC_ARM_REG_PC) == CALLER_LR & ~1
        for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP):
            assert u.reg_read(r) == regs[r], (r, hex(u.reg_read(r)))
        return u.reg_read(UC_ARM_REG_R0), self.calls

    def set_switch(self, value):
        """Word 58 with the switch at value (0 Off, 1 On): its bit holds value ^ default."""
        self.set_word(settings.PACK_WORD | (value ^ 1) << 3)

    def set_word(self, word):
        self.u.mem_write(SWITCH, struct.pack("<I", word))

    def classes(self):
        return list(self.u.mem_read(BASE + self.syms["if_cls"], 128))

    def set_classes(self, cls):
        self.u.mem_write(BASE + self.syms["if_cls"], bytes(cls) + bytes(128 - len(cls)))

    def send(self, msg_id, value):
        u = self.u
        u.mem_write(MSG, value)
        regs = {UC_ARM_REG_R0: 1, UC_ARM_REG_R1: msg_id, UC_ARM_REG_R2: MSG, UC_ARM_REG_R3: 0x33333333,
                UC_ARM_REG_LR: CALLER_LR, UC_ARM_REG_SP: STACK}
        for r, v in regs.items():
            u.reg_write(r, v)
        u.emu_start((BASE + self.syms["if_send"]) | 1, KERNEL, count=200)
        assert u.reg_read(UC_ARM_REG_PC) == KERNEL, hex(u.reg_read(UC_ARM_REG_PC))
        return {r: u.reg_read(r) for r in regs} == regs

    def load(self, slot, head, n=0x800):
        self.u.mem_write(BUF, struct.pack("<4I", n + 3, slot, n, 1) + struct.pack("<%dI" % len(head), *head))
        return self.send(0xF0, struct.pack("<B3xI", 6, BUF))

    def step(self, cat, idx, old, new, delta=1, pid=0, sub=0, ret=0, idx_hi=0):
        """Run if_step from the window with a caller frame; returns the frame's new value afterwards."""
        u = self.u
        frame = STACK - 0x200
        u.mem_write(frame, bytes(0x150))
        u.mem_write(frame, struct.pack("<3I", frame + 0x38, 1, 0))         # the step's stack arguments
        u.mem_write(frame + 0x1c, struct.pack("<i", delta))          # the caller keeps its r3 (the step) there
        u.mem_write(frame + 0x34, struct.pack("<i", old))
        u.mem_write(frame + 0x80, struct.pack("<H", pid))
        u.mem_write(frame + 0x88, bytes([cat, sub]))
        u.mem_write(QUERY, struct.pack("<iIB", -2, idx | idx_hi << 24, 0))
        self.step_new, self.step_ret = new, ret
        # r2 and r3 are set by the caller before the window (add r2,sp,#0x30; ldr r3,[sp,#0x1c])
        regs = {UC_ARM_REG_R2: frame + 0x30, UC_ARM_REG_R3: delta & 0xFFFFFFFF, UC_ARM_REG_R4: QUERY, UC_ARM_REG_R5: 0x55, UC_ARM_REG_R6: 0x66,
                UC_ARM_REG_R7: 0x77, UC_ARM_REG_R9: META, UC_ARM_REG_SP: frame}
        for r, v in regs.items():
            u.reg_write(r, v)
        u.emu_start((BASE + self.syms["if_step"]) | 1, RET, count=20000)   # (a full double scan is ~2.6k)
        assert u.reg_read(UC_ARM_REG_PC) == RET, hex(u.reg_read(UC_ARM_REG_PC))
        assert self.step_args == (META, frame + 0x4C, frame + 0x30, delta & 0xFFFFFFFF, frame + 0x38, frame)
        for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R9, UC_ARM_REG_SP):
            assert u.reg_read(r) == regs[r], (r, hex(u.reg_read(r)))
        assert u.reg_read(UC_ARM_REG_R0) == ret & 0xFFFFFFFF, "the step's result is passed back"
        return struct.unpack("<i", u.mem_read(frame + 0x3C, 4))[0]


class TestSend(unittest.TestCase):
    def test_classes_from_loads_and_clears(self):
        m = Machine()
        self.assertTrue(m.load(0, IR_HEAD))
        self.assertTrue(m.load(1, NAM_HEAD))
        self.assertTrue(m.load(2, PEDAL_HEAD))
        self.assertTrue(m.load(127, NAM_HEAD))
        self.assertEqual(m.classes()[:3] + m.classes()[127:], [1, 2, 3, 2])
        self.assertTrue(m.send(0xF1, struct.pack("<B3xI", 2, 1)))
        self.assertEqual(m.classes()[:3], [1, 0, 3])
        self.assertTrue(m.load(1, IR_HEAD))                       # a slot re-imported as an IR
        self.assertEqual(m.classes()[1], 1)

    def test_other_messages_and_bad_values_change_nothing(self):
        m = Machine()
        m.set_classes([2] * 128)
        self.assertTrue(m.send(0x84, struct.pack("<B3xI", 3, 0)))           # tempo: passed on
        self.assertTrue(m.send(0xF1, struct.pack("<B3xI", 6, 5)))           # a clear that is not an int
        self.assertTrue(m.send(0xF1, struct.pack("<B3xI", 2, 128)))         # slot out of range
        self.assertTrue(m.load(200, IR_HEAD))                                # slot out of range
        self.assertTrue(m.send(0xF0, struct.pack("<B3xI", 2, BUF)))         # a load that is not a blob
        self.assertEqual(m.classes(), [2] * 128)


class TestStep(unittest.TestCase):
    def setUp(self):
        self.m = Machine()
        # slots 1..8 (1-based): IR, NAM, empty, NAM, IR, pedal, empty, NAM; the rest empty
        self.m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])

    def test_ir_block_steps_over_nam_and_empty(self):
        s = self.m.step
        self.assertEqual(s(15, 0, old=1, new=2), 5)
        self.assertEqual(s(15, 0, old=5, new=4, delta=-1), 1)
        self.assertEqual(s(15, 0, old=5, new=6), 5)               # nothing above: stays
        self.assertEqual(s(15, 0, old=1, new=0, delta=-1), 1)     # below 1: stays
        self.assertEqual(s(15, 0, old=0, new=1), 1)               # from unset onto an IR
        self.assertEqual(s(15, 0, old=1, new=3, delta=3), 5)      # an accelerated step lands on an empty slot

    def test_fast_turn_past_the_last_one(self):
        """Nothing from where the turn lands on: back to the last slot of the class it jumped over."""
        s = self.m.step
        for new in (6, 9, 60, 128):
            self.assertEqual(s(15, 0, old=1, new=new, delta=new - 1), 5)
            self.assertEqual(s(12, 0, old=1, new=new, delta=new - 1, pid=PEDAL_PID), 6)
        self.assertEqual(s(12, 0, old=2, new=128, delta=31, pid=NAM_PID), 8)      # the last of several, not the next
        self.assertEqual(s(12, 0, old=8, new=1, delta=-7, pid=NAM_PID), 2)        # (a turn down likewise)
        self.assertEqual(s(15, 6, old=1, new=128, delta=31, sub=1), 5)            # a Dual IR's second
        self.assertEqual(s(15, 0, old=5, new=128, delta=31), 5)                   # none jumped over: stays
        self.assertEqual(s(15, 0, old=5, new=140, delta=31), 5)

    def test_nam_blocks(self):
        s = self.m.step
        self.assertEqual(s(12, 0, old=2, new=3, pid=NAM_PID), 4)
        self.assertEqual(s(12, 0, old=4, new=5, pid=NAM_PID), 8)
        self.assertEqual(s(12, 0, old=8, new=9, pid=LITE_PID), 8)
        self.assertEqual(s(12, 0, old=4, new=3, delta=-1, pid=LITE_PID), 2)
        self.assertEqual(s(12, 0, old=1, new=2, pid=PEDAL_PID), 6)
        self.assertEqual(s(12, 0, old=6, new=5, delta=-1, pid=PEDAL_PID), 6)

    def test_left_alone(self):
        s = self.m.step
        self.assertEqual(s(12, 0, old=1, new=2, pid=OTHER_AMP), 2)       # an ordinary amp's knob 1
        self.assertEqual(s(12, 1, old=2, new=3, pid=NAM_PID), 3)         # a NAM block's other knob
        self.assertEqual(s(15, 1, old=1, new=2), 2)                      # an IR block's other knob
        self.assertEqual(s(15, 6, old=1, new=2, sub=0), 2)               # index 6 of a Single IR
        self.assertEqual(s(15, 0, old=1, new=2, idx_hi=1), 2)            # an index above 255
        self.assertEqual(s(4, 0, old=1, new=2), 2)                       # another category
        self.assertEqual(s(15, 0, old=1, new=2, ret=-5), 2)              # the stock step failed: untouched

    def test_dual_ir_second(self):
        self.assertEqual(self.m.step(15, 6, old=1, new=2, sub=1), 5)
        self.assertEqual(self.m.step(15, 0, old=1, new=2, sub=1), 5)


class TestSettle(unittest.TestCase):
    """A step of 0 (if_assign's settle): onto the first slot of the block's class unless it is already on one."""
    def setUp(self):
        self.m = Machine()
        self.m.set_classes([0, 2, 1, 2, 1, 3, 0, 2])            # slot 1 empty, 2 NAM, 3 IR, 4 NAM, 5 IR, 6 pedal

    def test_settle(self):
        s = self.m.step
        self.assertEqual(s(15, 0, old=1, new=1, delta=0), 3)      # a new IR block on empty slot 1 -> the first IR
        self.assertEqual(s(15, 0, old=5, new=5, delta=0), 5)      # already on an IR: stays
        self.assertEqual(s(15, 0, old=2, new=2, delta=0), 3)      # on a NAM capture -> the first IR
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=NAM_PID), 2)
        self.assertEqual(s(12, 0, old=4, new=4, delta=0, pid=NAM_PID), 4)
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=PEDAL_PID), 6)
        self.assertEqual(s(12, 0, old=0, new=0, delta=0, pid=NAM_PID), 2)     # unset
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=OTHER_AMP), 1)   # an ordinary amp: untouched
        self.assertEqual(s(15, 0, old=8, new=8, delta=1), 8)      # a turn that changed nothing (at the end): stays

    def test_a_step_of_0_rounds_nothing(self):
        """The stock step rounds a decimal value to its display step also when the step is 0 (AM Ring Mod: 1280 -> 1300 Hz on a
        Helix Floor, 2026-12-27). A new block of another kind keeps its default; a turn takes the stock step's value."""
        s, exact, rounded = self.m.step, bits(1280.0), bits(1300.0)
        for cat, pid in ((3, 100), (12, OTHER_AMP), (0, 0)):
            self.assertEqual(s(cat, 0, old=exact, new=rounded, delta=0, pid=pid), exact)
            self.assertEqual(s(cat, 0, old=exact, new=rounded, delta=1, pid=pid), rounded)
            self.assertEqual(s(cat, 0, old=exact, new=rounded, delta=-1, pid=pid), rounded)
        self.assertEqual(s(15, 0, old=1, new=1, delta=0), 3)      # (an IR block still settles)

    def test_settle_with_none_of_the_class(self):
        s, m = self.m.step, self.m
        m.set_classes([0, 1, 1])                                  # no NAM capture: a new NAM block on empty slot 1
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=NAM_PID), 1)
        m.set_classes([1, 1, 0, 1])                               # no NAM capture, slot 1 an IR: the first empty slot
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=NAM_PID), 3)
        m.set_classes([2, 2, 0, 2])                               # no IR, slot 1 a NAM capture: an IR block never plays it
        self.assertEqual(s(15, 0, old=1, new=1, delta=0), 3)
        self.assertEqual(s(15, 0, old=3, new=3, delta=0), 3)      # (already on the empty one: stays)
        m.set_classes([1] * 128)                                  # all IRs, no empty slot: a NAM block stays put
        self.assertEqual(s(12, 0, old=5, new=5, delta=0, pid=NAM_PID), 5)
        m.set_classes([0] * 128)                                  # nothing on the unit at all
        self.assertEqual(s(15, 0, old=1, new=1, delta=0), 1)
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=NAM_PID), 1)

    def test_turns_with_none_of_the_class(self):
        s, m = self.m.step, self.m
        m.set_classes([1] * 10)                                   # no NAM capture: the NAM block's knob stays
        self.assertEqual(s(12, 0, old=3, new=4, pid=NAM_PID), 3)
        self.assertEqual(s(12, 0, old=3, new=2, delta=-1, pid=NAM_PID), 3)
        m.set_classes([2] * 10)                                   # no IR: the IR block's knob stays
        self.assertEqual(s(15, 0, old=1, new=2), 1)
        m.set_classes([0] * 128)                                  # nothing at all
        self.assertEqual(s(15, 0, old=1, new=2), 1)
        self.assertEqual(s(12, 0, old=128, new=127, delta=-1, pid=NAM_PID), 128)

    def test_assign_settles_knob_1(self):
        r0, calls = self.m.assign(ret=7)
        self.assertEqual(r0, 7)
        self.assertEqual(calls, [("body", CTX, BLOCK, DESC, 0), ("adjust", CTX, BLOCK, (-2, 0, 0), 0, 1, 0)])

    def test_assign_settles_both_halves_of_a_dual_ir(self):
        first, second = (("adjust", CTX, BLOCK, (-2, k, 0), 0, 1, 0) for k in (0, 6))
        for entry in ("if_assign", "if_assign1", "if_core", "if_core7"):
            for desc, ret, want in (((15, 1), 0, [first, second]), ((15, 0), 0, [first]), ((14, 1), 0, [first]),
                                    ((12, 1), 0, [first]), ((15, 1), -3, [first])):
                self.m.desc, self.m.desc_ret = desc, ret
                r0, calls = self.m.assign(ret=5, entry=entry)
                self.assertEqual((r0, calls[1:]), (5, want), (entry, desc, ret))
        self.assertEqual(self.m.step(15, 6, old=1, new=1, delta=0, sub=1), 3)     # slot 1 is empty: the first IR
        self.assertEqual(self.m.step(15, 0, old=1, new=1, delta=0, sub=1), 3)

    def test_assign1_passes_r3_1(self):
        r0, calls = self.m.assign(ret=0, entry="if_assign1")
        self.assertEqual(calls, [("body", CTX, BLOCK, DESC, 1), ("adjust", CTX, BLOCK, (-2, 0, 0), 0, 1, 0)])

    def test_core_assignments_settle(self):
        r0, calls = self.m.assign(ret=3, entry="if_core")
        self.assertEqual(r0, 3)
        # replayed: r3 = 0, r4 = ctx, the caller's r4 (0x44) saved first
        self.assertEqual(calls, [("core", CTX, BLOCK, DESC, 0, CTX, 0x44), ("adjust", CTX, BLOCK, (-2, 0, 0), 0, 1, 0)])
        r0, calls = self.m.assign(ret=0, entry="if_core7")
        self.assertEqual(calls, [("core7", CTX, BLOCK, DESC, 0, None, 0x44), ("adjust", CTX, BLOCK, (-2, 0, 0), 0, 1, 0)])
        r0, calls = self.m.assign(ret=-9, entry="if_core")
        self.assertEqual((r0, [c[0] for c in calls]), ((-9) & 0xFFFFFFFF, ["core"]))

    def test_failed_assign_is_left_alone(self):
        r0, calls = self.m.assign(ret=-5)
        self.assertEqual(r0, (-5) & 0xFFFFFFFF)
        self.assertEqual([c[0] for c in calls], ["body"])


class TestFullBesideLite(unittest.TestCase):
    """NAM Full's build (fn1_arm_facts.FN6A_PIDS: Lite, Full, the engine): the filter holds the Lite's id only, so knob 1
    of a Full or engine block is never filtered, while the Lite's is, and an IR block's still is."""
    def setUp(self):
        import fn1_arm_facts as F
        self.ids = F.FN6A_PIDS
        self.m = Machine()
        code, self.m.syms = f.build([self.ids["lite"]], 0)         # the filter as the NAM Full build makes it
        self.m.u.mem_write(BASE, code)
        self.m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])               # IR, NAM, empty, NAM, IR, pedal, empty, NAM

    def test_full_and_engine_pass_knob_1_through(self):
        s, i = self.m.step, self.ids
        for name in ("full", "engine"):
            pid = i[name]
            self.assertEqual(s(12, 0, old=2, new=3, pid=pid), 3, name)            # a turn onto an empty slot: kept
            self.assertEqual(s(12, 0, old=4, new=3, delta=-1, pid=pid), 3, name)
            self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=pid), 1, name)   # the settle on a new block: untouched
            self.assertEqual(s(12, 0, old=0, new=0, delta=0, pid=pid), 0, name)
            self.assertEqual(s(12, 0, old=3, new=7, delta=4, pid=pid), 7, name)    # a fast turn onto an IR slot: kept

    def test_lite_and_ir_blocks_are_filtered(self):
        s, i = self.m.step, self.ids
        self.assertEqual(s(12, 0, old=2, new=3, pid=i["lite"]), 4)               # the same turn, the Lite's: next capture
        self.assertEqual(s(12, 0, old=1, new=1, delta=0, pid=i["lite"]), 2)       # a new Lite block settles on a capture
        self.assertEqual(s(15, 0, old=1, new=2), 5)                               # an IR block: next IR

    def test_the_list_holds_the_lite_only(self):
        code, syms = f.build([self.ids["lite"]], 0)
        pids = struct.unpack_from("<8H", code, syms["if_pids"])
        self.assertEqual(pids, (self.ids["lite"],) + (0,) * 7)
        self.assertTrue(self.ids["full"] not in pids and self.ids["engine"] not in pids)


class TestSwitch(unittest.TestCase):
    """Global Settings > Unbound "IR / Slot Filter": Off leaves knob 1 and every assignment stock."""
    def setUp(self):
        self.m = Machine()
        self.m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])

    def test_off_step_untouched(self):
        self.m.set_switch(0)
        self.assertEqual(self.m.step(15, 0, old=1, new=2), 2)                 # onto the NAM in slot 2, as stock
        self.assertEqual(self.m.step(12, 0, old=2, new=3, pid=NAM_PID), 3)    # onto the empty slot 3

    def test_off_no_settle(self):
        self.m.set_switch(0)
        for entry, first in (("if_assign", "body"), ("if_assign1", "body"), ("if_core", "core"), ("if_core7", "core7")):
            r0, calls = self.m.assign(ret=7, entry=entry)
            self.assertEqual(r0, 7)
            self.assertEqual([c[0] for c in calls], [first], entry)

    def test_off_send_still_classifies(self):
        self.m.set_switch(0)
        self.assertTrue(self.m.load(2, NAM_HEAD))
        self.assertEqual(self.m.classes()[2], 2)

    def assert_on(self, why):
        self.assertEqual(self.m.step(15, 0, old=1, new=2), 5, why)
        r0, calls = self.m.assign(ret=0)
        self.assertEqual([c[0] for c in calls], ["body", "adjust"], why)

    def assert_off(self, why):
        self.assertEqual(self.m.step(15, 0, old=1, new=2), 2, why)
        r0, calls = self.m.assign(ret=0)
        self.assertEqual([c[0] for c in calls], ["body"], why)

    def test_word_without_the_magic_is_on(self):
        for word in (0, 1 << 3, 0x12345678, 0xD0000008, 0x58000008):
            self.m.set_word(word)
            self.assert_on(hex(word))

    def test_only_its_own_bit_counts(self):
        others = 0x07FFFFFF & ~(1 << 3)                                       # every other field's bits
        self.m.set_word(settings.PACK_WORD | others)
        self.assert_on("the other settings' bits")
        self.m.set_word(settings.PACK_WORD | others | 1 << 3)
        self.assert_off("the other settings' bits")

    def test_value_out_of_range_is_on(self):
        """The decode's range rule (the filter's own field is one bit, so: with a two-bit field, max 1)."""
        self.m.u.mem_write(BASE + self.m.syms["if_fld"] + 1, b"\x03")
        self.m.set_word(settings.PACK_WORD | 3 << 3)                          # (3 ^ 1 = 2, past max)
        self.assert_on("past max")
        self.m.set_word(settings.PACK_WORD | 1 << 3)
        self.assert_off("in range")


class FullMachine(Machine):
    """The filter as the NAM Full build with the store title makes it (Lite's id; if_full = the Full's, if_sb = the
    store's state block), with the store's state block and name cache in SDRAM (nam_store.SB, TITLE)."""
    def __init__(self, magic=None, tready=1, lite=False):
        import fn1_arm_facts as F
        import nam_store as NS
        super().__init__()
        self.NS, self.ids = NS, F.FN6A_PIDS
        self.lite = lite
        if lite:                                      # the NAM_STORE_LITE variant: every store block in if_ktab
            code, self.syms = f.build([], 0, sb=NS.SB, ktab=list(f.KTAB))
        else:
            code, self.syms = f.build([self.ids["lite"]], 0, full_pid=self.ids["full"], sb=NS.SB)
        self.u.mem_write(BASE, code)
        self.u.mem_map(NS.SB, NS.FN_SPAN + 0x1000)
        self.u.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC if magic is None else magic))
        self.u.mem_write(NS.SB + NS.SB_OFF["TREADY"], struct.pack("<I", tready))
        self.sdram_writes, self.sdram_reads = [], []
        self.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, a, addr, n, v, _: self.sdram_writes.append(addr),
                        begin=NS.SB, end=NS.SB + NS.FN_SPAN - 1)
        self.u.hook_add(UC_HOOK_MEM_READ, lambda u, a, addr, n, v, _: self.sdram_reads.append((addr, n)),
                        begin=NS.SB, end=NS.SB + NS.FN_SPAN - 1)

    def word(self, n, w):
        self.u.mem_write(self.NS.TITLE + self.NS.TITLE_ENTRY * (n - 1), struct.pack("<I", w))

    def store(self, filled, states=None, gen=1):
        """Numbers in `filled` hold a named capture; `states` {n: word} other words; every other number EMPTY."""
        NS = self.NS
        for n in range(1, NS.NCAP + 1):
            self.word(n, NS.TITLE_TAG << 24 | gen << 8 | NS.TITLE_STATE["EMPTY"])
        for n in filled:
            self.word(n, NS.TITLE_TAG << 24 | gen << 8 | NS.TITLE_STATE["NAMED"])
        for n, w in (states or {}).items():
            self.word(n, w)

    def full(self, old, new, delta=1, **kw):
        return self.step(12, 0, old=old, new=new, delta=delta, pid=self.ids["full"], **kw)

    def kword(self, n, kind, cls=0, state="NAMED", gen=1):
        """Number n's word as the lite store writes it: state | (kind - 1) << 2 | class << 4 (a Full: the Full store word)."""
        NS = self.NS
        self.word(n, NS.TITLE_TAG << 24 | gen << 8 | NS.TITLE_STATE[state] | (kind - 1) << NS.TITLE_KIND_SHIFT
                  | cls << NS.TITLE_CLASS_SHIFT)


class TestFullStore(unittest.TestCase):
    """NAM_IR_FILTER with the store title: the Full block's Model knob steps only through store numbers
    that hold a capture (the name cache's words), in both directions; none that way: it stays; a new Full block settles
    on the first filled number; never by the IR / NAM classes; stock stepping until the store's init ran and the cache
    is complete; the Lite's, an IR block's and every other knob as before."""
    FILLED = (3, 7, 50, 128)

    def setUp(self):
        self.m = FullMachine()
        self.m.store(self.FILLED)
        self.m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])

    def test_sweep_up_and_down_skips_empties(self):
        m = self.m
        up, v = [], 3
        for _ in range(130):                                          # (bounded: never hangs)
            n = m.full(v, v + 1)
            if n == v:
                break
            up.append(n)
            v = n
        self.assertEqual(up, [7, 50, 128])
        self.assertEqual(m.full(128, 128, delta=1), 128)              # at the knob's end: no change, stays
        self.assertEqual(m.full(128, 129), 128)                       # (past the store's numbers: stays)
        down, v = [], 128
        for _ in range(130):
            n = m.full(v, v - 1, delta=-1)
            if n == v:
                break
            down.append(n)
            v = n
        self.assertEqual(down, [50, 7, 3])
        self.assertEqual(m.full(3, 2, delta=-1), 3)                   # none below: stays
        self.assertEqual(m.full(3, 6, delta=3), 7)                    # an accelerated turn lands on an empty one
        self.assertEqual(m.full(50, 48, delta=-2), 7)
        self.assertEqual(m.full(1, 2), 3)                             # from an empty number
        self.assertEqual(m.full(0, 1), 3)
        self.assertEqual(m.full(1, 0, delta=-1), 1)                   # below 1: stays
        self.assertEqual(m.full(3, 4, ret=-5), 4)                     # the stock step failed: untouched

    def test_fast_turn_past_the_last_one(self):
        """Nothing from where the turn lands on: back to the last number it jumped over."""
        m = self.m
        m.store((1, 4, 9))
        for new in (10, 40, 128, 129):
            self.assertEqual(m.full(1, new, delta=new - 1), 9)
            self.assertEqual(m.full(9, new, delta=new - 9), 9)        # none jumped over: stays
        self.assertEqual(m.full(20, 0, delta=-20), 1)
        m.word(m.NS.NCAP + 1, m.NS.TITLE_TAG << 24 | 1 << 8 | m.NS.TITLE_STATE["NAMED"])   # just outside the cache: never read
        self.assertEqual(m.full(1, 131, delta=130), 9)
        m.store((4, 9))
        self.assertEqual(m.full(9, 1, delta=-8), 4)
        self.assertEqual(m.full(4, 1, delta=-3), 4)

    def test_filled_states(self):
        """Filled: tag 0x4E and state bit 0 (NAMED, NONAME); not filled: EMPTY, not read yet (0, gen only), another
        tag, state 0 / 2 / 4."""
        NS, m = self.m.NS, self.m
        T, S = NS.TITLE_TAG << 24, NS.TITLE_STATE
        m.store([], {2: T | 5 << 8 | S["NONAME"], 4: 0, 5: 7 << 8, 6: 0x4D << 24 | S["NAMED"], 8: T | 4, 9: T | 0,
                     10: T | 0xFF00 | S["EMPTY"], 11: T | 9 << 8 | S["NAMED"]})
        self.assertEqual(m.full(1, 2), 2)
        self.assertEqual(m.full(2, 3), 11)
        self.assertEqual(m.full(11, 10, delta=-1), 2)

    def test_none_filled_stays(self):
        m = self.m
        m.store([])
        self.assertEqual(m.full(5, 6), 5)
        self.assertEqual(m.full(5, 4, delta=-1), 5)
        self.assertEqual(m.full(1, 1, delta=0), 1)                    # a new block stays on its default
        self.assertEqual(m.full(0, 0, delta=0), 0)

    def test_settle_on_the_first_filled(self):
        m = self.m
        m.store([1, 9])
        self.assertEqual(m.full(5, 5, delta=0), 1)                    # number 1 itself when it holds a capture
        m.store(self.FILLED)
        named = m.NS.TITLE_TAG << 24 | 1 << 8 | m.NS.TITLE_STATE["NAMED"]
        m.word(0, named)                                              # (the words just outside the cache: never read)
        m.word(m.NS.NCAP + 1, named)
        self.assertEqual(m.full(129, 129, delta=0), 3)
        self.assertEqual(m.full(1, 0, delta=-1), 1)
        self.assertEqual(m.full(128, 129), 128)
        self.assertEqual(m.full(1, 1, delta=0), 3)                    # a new Full block (Model 1, empty) -> 3
        self.assertEqual(m.full(50, 50, delta=0), 50)                 # already on a filled number: stays
        self.assertEqual(m.full(9, 9, delta=0), 3)
        self.assertEqual(m.full(0, 0, delta=0), 3)
        self.assertEqual(m.full(200, 200, delta=0), 3)
        self.assertEqual(m.full(128, 128, delta=1), 128)              # a turn that changed nothing: no settle
        self.assertEqual(m.full(9, 9, delta=1), 9)
        r0, calls = m.assign(ret=0)                                   # the assignment settles through knob 1's path
        self.assertEqual(calls[-1], ("adjust", CTX, BLOCK, (-2, 0, 0), 0, 1, 0))

    def test_never_by_the_ir_nam_classes(self):
        m = self.m
        for cls in ([2] * 128, [1] * 128, [0] * 128, [3] * 128):
            m.set_classes(cls)
            self.assertEqual(m.full(3, 4), 7)
            self.assertEqual(m.full(7, 6, delta=-1), 3)
            self.assertEqual(m.full(1, 1, delta=0), 3)

    def test_stock_until_the_store_is_ready(self):
        """No store init (MAGIC not FN6C_MAGIC) or the cache not complete (TREADY 0): the Full's knob steps as stock,
        no cache word read."""
        NS = self.m.NS
        for magic, tready in ((0, 1), (NS.FN6C_MAGIC ^ 0x100, 1), (NS.FN6C_MAGIC, 0)):
            m = FullMachine(magic=magic, tready=tready)
            m.store(self.FILLED)
            m.sdram_reads.clear()
            self.assertEqual(m.full(3, 4), 4)
            self.assertEqual(m.full(1, 1, delta=0), 1)
            self.assertEqual(m.full(7, 5, delta=-2), 5)
            self.assertFalse([a for a, n in m.sdram_reads if a >= NS.TITLE], (hex(magic), tready))
        m = FullMachine()                                             # (if_full written, if_sb 0: stock)
        m.store(self.FILLED)
        m.u.mem_write(BASE + m.syms["if_sb"], bytes(4))
        self.assertEqual(m.full(3, 4), 4)
        self.assertEqual(m.full(1, 1, delta=0), 1)

    def test_switch_off_full_steps_as_stock(self):
        """IR/NAM / Slot Filter Off: the Full's Model knob steps as stock (onto empty numbers too), a new Full block
        does not settle, and no name cache word is read; On again: filtered."""
        m, NS = self.m, self.m.NS
        m.set_switch(0)
        m.sdram_reads.clear()
        self.assertEqual(m.full(3, 4), 4)                             # onto an empty number, as stock
        self.assertEqual(m.full(7, 5, delta=-2), 5)
        self.assertEqual(m.full(1, 1, delta=0), 1)                    # a new Full block (Model 1, empty) stays
        self.assertEqual(m.full(9, 9, delta=0), 9)
        r0, calls = m.assign(ret=0)                                   # the assignment: no settle
        self.assertEqual([c[0] for c in calls], ["body"])
        self.assertFalse([a for a, n in m.sdram_reads if a >= NS.TITLE])
        m.set_switch(1)                                               # (the control: On filters again)
        self.assertEqual(m.full(3, 4), 7)
        self.assertEqual(m.full(1, 1, delta=0), 3)

    def test_reads_only_the_words_and_writes_nothing(self):
        m, NS = self.m, self.m.NS
        m.sdram_reads.clear()
        self.assertEqual(m.full(3, 4), 7)
        want = {(NS.SB, 4), (NS.SB + NS.SB_OFF["TREADY"], 4)} | {(NS.TITLE + NS.TITLE_ENTRY * (n - 1), 4) for n in (4, 5, 6, 7)}
        self.assertEqual(words_read(self, m, (4, 5, 6, 7)), want)
        m.sdram_reads.clear()
        self.assertEqual(m.full(1, 1, delta=0), 3)
        self.assertEqual(words_read(self, m, (1, 2, 3)), {(NS.SB, 4), (NS.SB + NS.SB_OFF["TREADY"], 4)} |
                         {(NS.TITLE + NS.TITLE_ENTRY * (n - 1), 4) for n in (1, 2, 3)})
        self.assertEqual(m.sdram_writes, [])

    def test_other_blocks_and_knobs_as_before(self):
        m, i = self.m, self.m.ids
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=i["lite"]), 4)        # the Lite: the next NAM capture slot
        self.assertEqual(m.step(12, 0, old=1, new=1, delta=0, pid=i["lite"]), 2)
        self.assertEqual(m.step(15, 0, old=1, new=2), 5)                       # an IR block: the next IR
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=i["engine"]), 3)      # the engine: never filtered
        self.assertEqual(m.step(12, 1, old=2, new=3, pid=i["full"]), 3)        # the Full's other knobs
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=i["full"], idx_hi=1), 3)
        self.assertEqual(m.step(11, 0, old=2, new=3, pid=i["full"]), 3)        # the Full's id in another category
        self.assertEqual(m.step(15, 0, old=3, new=4, pid=i["full"]), 5)        # (category 15: an IR block's knob)
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=OTHER_AMP), 3)

    def test_the_build_writes(self):
        import nam_store as NS
        i = self.m.ids
        code, syms = f.build([i["lite"]], 0, full_pid=i["full"], sb=NS.SB)
        bare = f.build([i["lite"]], 0)[0]
        self.assertEqual(struct.unpack_from("<HH", code, syms["if_pedal"]), (0, i["full"]))
        self.assertEqual(struct.unpack_from("<I", code, syms["if_sb"])[0], NS.SB)
        self.assertEqual(syms["if_full"], syms["if_pedal"] + 2)
        diff = [k for k in range(len(code)) if code[k] != bare[k]]
        self.assertTrue(all(syms["if_full"] <= k < syms["if_full"] + 2 or syms["if_sb"] <= k < syms["if_sb"] + 4
                            for k in diff), diff)
        self.assertEqual(struct.unpack_from("<HI", bare, syms["if_full"])[0], 0)
        self.assertEqual(struct.unpack_from("<I", bare, syms["if_sb"])[0], 0)
        with self.assertRaises(AssertionError):
            f.build([i["lite"]], 0, full_pid=i["full"])                       # one without the other
        with self.assertRaises(AssertionError):
            f.build([i["lite"]], 0, full_pid=i["lite"], sb=NS.SB)              # the Full's id in the NAM list
        self.assertEqual(f.check_store_constants(), f.store_constants())


class TestFullStoreOnLite(TestFullStore):
    """Every TestFullStore check again on the NAM_STORE_LITE variant (the Full is the kind-1 entry of if_ktab): a store of
    Full numbers (the Full store words) steps as before; the A2 Lite block, which the Full store filter took by the IR slot classes,
    is now served by the store like the Full."""
    def setUp(self):
        self.m = FullMachine(lite=True)
        self.m.store(self.FILLED)
        self.m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])

    def test_stock_until_the_store_is_ready(self):
        """Not on the lite variant: a turn goes by the entries read so far, before the store's init it stays
        (TestLiteStore.test_before_the_cache_is_complete)."""
        m = FullMachine(tready=0, lite=True)
        m.store(self.FILLED)
        self.assertEqual((m.full(3, 4), m.full(7, 5, delta=-2), m.full(1, 1, delta=0)), (7, 3, 1))
        m = FullMachine(magic=0, lite=True)
        m.store(self.FILLED)
        self.assertEqual((m.full(3, 4), m.full(7, 5, delta=-2), m.full(1, 1, delta=0)), (3, 7, 1))

    def test_switch_off_full_steps_as_stock(self):
        """Not on the lite variant: the switch is the IR blocks' only (TestLiteStore.test_switch_off_*)."""
        self.m.set_switch(0)
        self.assertEqual((self.m.full(3, 4), self.m.full(1, 1, delta=0)), (7, 3))

    def test_other_blocks_and_knobs_as_before(self):
        m, i = self.m, self.m.ids
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=i["lite"]), 2)        # the A2 Lite: by the store (no kind 2 there): stays
        self.assertEqual(m.step(15, 0, old=1, new=2), 5)                       # an IR block: the next IR (the slot classes)
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=i["engine"]), 3)      # the engine: never filtered
        self.assertEqual(m.step(12, 1, old=2, new=3, pid=i["full"]), 3)        # the Full's other knobs
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=i["full"], idx_hi=1), 3)
        self.assertEqual(m.step(11, 0, old=2, new=3, pid=i["full"]), 3)        # the Full's id in another category
        self.assertEqual(m.step(15, 0, old=3, new=4, pid=i["full"]), 5)        # (category 15: an IR block's knob)
        self.assertEqual(m.step(12, 0, old=2, new=3, pid=OTHER_AMP), 3)

    def test_the_build_writes(self):
        import nam_store as NS
        code, syms = f.build([], 0, sb=NS.SB, ktab=list(f.KTAB))
        self.assertEqual(struct.unpack_from("<I", code, syms["if_sb"])[0], NS.SB)
        self.assertEqual(struct.unpack_from("<20B", code, syms["if_ktab"]),
                         struct.unpack("<20B", b"".join(struct.pack("<HBB", p, *f.KTAB[p]) for p in f.KTAB)))


def words_read(tc, m, numbers):
    """The 4-byte reads of m since sdram_reads was cleared; the lite variant may also read the places mask byte of the
    numbers it tried (only of those: asserted), the Full variant never."""
    NS = m.NS
    got = set(m.sdram_reads)
    masks = {r for r in got if r[1] == 1}
    allowed = {(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, 1) for n in numbers} if m.lite else set()
    tc.assertTrue(masks <= allowed, (sorted(masks), sorted(allowed)))
    return got - masks


class TestLiteStore(unittest.TestCase):
    """NAM_STORE_LITE: the Full, A2 Lite, Lite 16, Lite 14 and Pedal blocks each step only through store numbers whose
    name cache state byte holds a capture of their kind (and layer class), in both directions, with a settle on the
    first of them; none: stays; a number not read yet: not held; whatever the switch says (it is the IR blocks'); never by
    the IR slot classes;
    IR blocks, unlisted blocks and other knobs as before."""
    FULL, A2, L16, L14, PEDAL = 383, 380, 516, 572, 768
    # number -> (kind, class, state)
    CACHE = {1: (1, 0, "NAMED"), 2: (2, 0, "NAMED"), 3: (2, 1, "NAMED"), 4: (2, 2, "NAMED"), 5: (3, 0, "NAMED"),
             7: (1, 0, "NONAME"), 8: (2, 0, "NONAME"), 9: (1, 0, "NAMED"), 10: (2, 2, "NAMED"), 11: (3, 0, "NONAME"),
             12: (2, 1, "NAMED"), 20: (2, 1, "NONAME"), 30: (2, 2, "NONAME"), 128: (1, 0, "NAMED")}
    WANT = {FULL: [1, 7, 9, 128], A2: [2, 8], L16: [3, 12, 20], L14: [4, 10, 30],
            PEDAL: [5, 11]}

    def setUp(self):
        self.m = FullMachine(lite=True)
        self.fill(self.m)
        self.m.set_classes([2] * 128)                     # every IR slot a NAM capture: the Full store rule would walk them all

    @classmethod
    def fill(cls, m):
        NS = m.NS
        for n in range(1, NS.NCAP + 1):
            m.word(n, NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["EMPTY"])
        for n, (kind, c, st) in cls.CACHE.items():
            m.kword(n, kind, c, st)
        S, T = NS.TITLE_STATE, NS.TITLE_TAG << 24
        m.word(14, T | S["NAMED"] | 3 << NS.TITLE_KIND_SHIFT)                       # kind field 3 (a kind 4): nobody's
        m.word(15, T | S["NAMED"] | 1 << NS.TITLE_KIND_SHIFT | 3 << NS.TITLE_CLASS_SHIFT)   # a Lite of class 3: nobody's
        m.word(16, T | S["EMPTY"] | 1 << NS.TITLE_KIND_SHIFT | 1 << NS.TITLE_CLASS_SHIFT)   # empty with a kind: not filled
        m.word(17, 0x4D << 24 | S["NAMED"] | 1 << NS.TITLE_KIND_SHIFT)              # another tag
        m.word(18, T | 0 | 1 << NS.TITLE_KIND_SHIFT)                                # state 0
        m.word(19, T | 4 | 1 << NS.TITLE_KIND_SHIFT | 1 << NS.TITLE_CLASS_SHIFT)   # state 4 (bit 2 only)

    def at(self, pid, old, new, delta=1, **kw):
        return self.m.step(12, 0, old=old, new=new, delta=delta, pid=pid, **kw)

    def sweep(self, pid, up=True):
        out, v = [], 0 if up else 129
        for _ in range(140):
            n = self.at(pid, v, v + 1 if up else v - 1, 1 if up else -1)
            if n == v:
                break
            out.append(n)
            v = n
        return out

    def test_sweep_each_block_through_its_own_kind(self):
        for name, pid in (("full", self.FULL), ("a2", self.A2), ("l16", self.L16), ("l14", self.L14), ("pedal", self.PEDAL)):
            self.assertEqual(self.sweep(pid), self.WANT[pid], name)
            self.assertEqual(self.sweep(pid, up=False), self.WANT[pid][::-1], name)

    def test_the_full_knob_never_steps_onto_lite_or_pedal_numbers(self):
        """The Full store module on this store would: number 2 is a Lite (bit 0 of its state byte is set); this one skips it."""
        full_mod = FullMachine()
        self.fill(full_mod)
        self.assertEqual(full_mod.full(1, 2), 2)
        self.assertEqual(self.at(self.FULL, 1, 2), 7)
        self.assertEqual(self.at(self.FULL, 9, 8, -1), 7)
        self.assertEqual(self.at(self.FULL, 7, 6, -1), 1)

    def test_lite_knobs_skip_full_and_pedal_numbers(self):
        self.assertEqual(self.at(self.A2, 0, 1), 2)
        self.assertEqual(self.at(self.A2, 5, 6), 8)                      # over the Pedal (5), the empty 6 and the Full 7
        self.assertEqual(self.at(self.L16, 1, 2), 3)                     # over the Lite of class 0
        self.assertEqual(self.at(self.L16, 2, 1, -1), 2)                 # (nothing of its classes below 3: stays)
        self.assertEqual(self.at(self.L14, 3, 4), 4)
        self.assertEqual(self.at(self.L14, 10, 11), 30)
        self.assertEqual(self.at(self.PEDAL, 5, 6), 11)

    def test_each_lite_knob_stops_on_its_own_class_only(self):
        """The rule settled on 2026-12-21: a knob lands only on numbers that have the block's own version, also where its
        kernel would play a lighter one."""
        self.assertEqual(self.at(self.A2, 2, 3), 8)                      # over a 16 (3) and a 14 (4)
        self.assertEqual(self.at(self.L16, 3, 4), 12)                    # over the 14s (4, 10)
        self.assertEqual(self.at(self.L16, 12, 11, -1), 3)
        self.assertEqual(self.at(self.L14, 3, 2, -1), 3)                 # the Lite 14 knob: its own class only (3 is a 16)
        self.assertEqual(self.at(self.L14, 12, 11, -1), 10)
        self.assertEqual((f.KTAB[380], f.KTAB[516]), ((2, 0b001), (2, 0b010)))
        self.assertEqual(f.KTAB[572], (2, 0b100))

    def test_fast_turn_past_the_last_one(self):
        """Back to the last number of the block's own kind and classes that the turn jumped over."""
        for pid, want in self.WANT.items():
            self.assertEqual(self.at(pid, want[0], 128, 31), want[-1], pid)
            self.assertEqual(self.at(pid, want[-1], 1, -31), want[0], pid)
            self.assertEqual(self.at(pid, want[-1], 128, 31), want[-1], pid)     # none jumped over: stays
        self.assertEqual(self.at(self.L14, 1, 128, 31), 30)
        self.assertEqual(self.at(self.PEDAL, 5, 40, 31), 11)

    def test_traps_are_nobodys(self):
        for pid in self.WANT:
            for n in (6, 13, 14, 15, 16, 17, 18, 19, 21, 29, 31, 127):
                self.assertNotIn(n, self.sweep(pid), (pid, n))
                self.assertNotIn(n, self.sweep(pid, up=False), (pid, n))

    def test_settle_on_the_first_number_of_the_kind(self):
        for pid, want in self.WANT.items():
            for n in want:
                self.assertEqual(self.at(pid, n, n, 0), n, (pid, n))        # already on one: stays
            for n in (0, 6, 13, 14, 129, 200):
                self.assertEqual(self.at(pid, n, n, 0), want[0], (pid, n))
            self.assertEqual(self.at(pid, 6, 6, 1), 6, pid)                  # a turn that changed nothing: no settle
        self.assertEqual(self.at(self.A2, 7, 7, 0), 2)                    # a Full number under a Lite block: first of its kind
        self.assertEqual(self.at(self.L14, 3, 3, 0), 4)                   # a Lite 16 under a Lite 14 block
        self.assertEqual(self.at(self.PEDAL, 4, 4, 0), 5)
        self.assertEqual(self.at(self.FULL, 4, 4, 0), 1)

    def test_none_of_the_kind_stays(self):
        m, NS = self.m, self.m.NS
        for n in range(1, NS.NCAP + 1):
            m.word(n, NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["EMPTY"])
        m.kword(7, 1)                                                     # only a Full
        for pid in (self.A2, self.L16, self.L14, self.PEDAL):
            self.assertEqual(self.at(pid, 5, 6), 5, pid)
            self.assertEqual(self.at(pid, 5, 4, -1), 5, pid)
            self.assertEqual(self.at(pid, 1, 1, 0), 1, pid)
            self.assertEqual(self.at(pid, 7, 7, 0), 7, pid)
        self.assertEqual(self.at(self.FULL, 5, 6), 7)
        m.kword(8, 2, 0)                                                  # a Lite of class 0: only the A2 Lite's
        self.assertEqual(self.at(self.A2, 1, 2), 8)
        self.assertEqual(self.at(self.L16, 1, 2), 1)
        self.assertEqual(self.at(self.L14, 1, 2), 1)

    def test_before_the_cache_is_complete(self):
        """Before the store's boot init a turn stays (stock would walk onto any number) and the cache is not read; while a
        mount's numbers are being read (SB_TREADY 0) a turn takes the numbers read so far and goes past, or stays at, the
        ones not read; the settle moves nothing until all are read."""
        NS = self.m.NS
        for switch in (1, 0):
            for magic in (0, NS.FN6C_MAGIC ^ 0x100):
                m = FullMachine(magic=magic, lite=True)
                m.set_switch(switch)
                self.fill(m)
                m.sdram_reads.clear()
                for pid in self.WANT:
                    self.assertEqual(m.step(12, 0, old=3, new=4, pid=pid), 3, (pid, magic))
                    self.assertEqual(m.step(12, 0, old=7, new=5, delta=-2, pid=pid), 7, (pid, magic))
                    self.assertEqual(m.step(12, 0, old=6, new=6, delta=0, pid=pid), 6, (pid, magic))
                self.assertFalse([a for a, n in m.sdram_reads if a >= NS.TITLE], hex(magic))
            self.m = m = FullMachine(tready=0, lite=True)
            m.set_switch(switch)
            for n in range(1, NS.NCAP + 1):                               # the boot's cache: zeros, no tag
                m.word(n, 0)
            for pid in self.WANT:
                self.assertEqual((self.sweep(pid), self.sweep(pid, up=False)), ([], []), pid)
                self.assertEqual(self.at(pid, 6, 6, 0), 6, pid)
            self.fill(m)
            for n in range(9, NS.NCAP + 1):                               # read up to 8
                m.word(n, 0)
            for pid, want in self.WANT.items():
                self.assertEqual(self.sweep(pid), [n for n in want if n <= 8], pid)
                self.assertEqual(self.at(pid, 6, 6, 0), 6, (pid, "the settle waits"))
        m = FullMachine(lite=True)                                        # (if_sb 0, no build: stock)
        self.fill(m)
        m.u.mem_write(BASE + m.syms["if_sb"], bytes(4))
        self.assertEqual(m.step(12, 0, old=3, new=4, pid=self.A2), 4)

    def test_switch_off_nam_blocks_still_skip(self):
        """Nick, 2026-12-22: on a NAM block the Model knob always skips numbers without the block's own version, whatever
        the switch says (on the unit, Off let it walk 30, 31 .. 34 <EMPTY>)."""
        m = self.m
        m.set_switch(0)
        for pid, want in self.WANT.items():
            self.assertEqual(self.sweep(pid), want, pid)
            self.assertEqual(self.sweep(pid, up=False), want[::-1], pid)
            self.assertEqual(self.at(pid, 6, 6, 0), want[0], pid)         # a new block: the first of its kind
        self.assertEqual(self.at(self.PEDAL, 5, 6), 11)
        self.assertEqual(self.at(self.A2, 30, 31), 30)

    def test_switch_off_ir_blocks_are_stock(self):
        m = self.m
        m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])
        for switch, up, settled in ((0, 2, 2), (1, 5, 1)):
            m.set_switch(switch)
            self.assertEqual(m.step(15, 0, old=1, new=2), up)             # Off: onto the NAM in slot 2, as stock
            self.assertEqual(m.step(15, 6, old=1, new=2, sub=1), up)      # a Dual IR's second
            self.assertEqual(m.step(15, 0, old=2, new=2, delta=0), settled)
            self.assertEqual(m.step(15, 6, old=2, new=2, delta=0, sub=1), settled)

    def test_a_step_of_0_rounds_nothing(self):
        """As TestSettle's: a new block of another kind keeps its default, whatever the switch says."""
        exact, rounded = bits(0.55), bits(0.6)
        for switch in (0, 1):
            self.m.set_switch(switch)
            self.assertEqual(self.m.step(5, 0, old=exact, new=rounded, delta=0), exact)
            self.assertEqual(self.m.step(5, 0, old=exact, new=rounded, delta=1), rounded)

    def test_switch_off_every_assignment_settles(self):
        """The assignment does not know the block's kind: its step of 0 runs always, if_step moves NAM blocks only."""
        self.m.set_switch(0)
        for entry, first in (("if_assign", "body"), ("if_assign1", "body"), ("if_core", "core"), ("if_core7", "core7")):
            r0, calls = self.m.assign(ret=7, entry=entry)
            self.assertEqual((r0, [c[0] for c in calls]), (7, [first, "adjust"]), entry)
        r0, calls = self.m.assign(ret=-3)
        self.assertEqual([c[0] for c in calls], ["body"], "a refused assignment: nothing after it")

    def test_from_a_number_the_block_does_not_hold(self):
        """A Model a preset, a snapshot or HX Edit put on another number: the first turn goes to the next held number that
        way, or stays where it is when there is none."""
        for switch in (0, 1):
            self.m.set_switch(switch)
            for pid, want in self.WANT.items():
                for n in (6, 13, 25, 127):
                    self.assertEqual(self.at(pid, n, n + 1), min([w for w in want if w > n], default=n), (pid, n))
                    self.assertEqual(self.at(pid, n, n - 1, -1), max([w for w in want if w < n], default=n), (pid, n))

    def test_never_by_the_slot_classes(self):
        m = self.m
        for cls in ([2] * 128, [1] * 128, [0] * 128, [3] * 128):
            m.set_classes(cls)
            self.assertEqual(self.at(self.A2, 2, 3), 8)
            self.assertEqual(self.at(self.PEDAL, 4, 5), 5)
            self.assertEqual(self.at(self.FULL, 1, 2), 7)

    def test_ir_blocks_unlisted_blocks_and_other_knobs_as_before(self):
        m = self.m
        m.set_classes([1, 2, 0, 2, 1, 3, 0, 2])
        self.assertEqual(m.step(15, 0, old=1, new=2), 5)                  # an IR block: the next IR slot
        self.assertEqual(m.step(15, 0, old=1, new=1, delta=0), 1)
        self.assertEqual(m.step(15, 0, old=2, new=2, delta=0), 1)         # settles on an IR
        for pid in (OTHER_AMP, 517, 0, 381, 384):                         # unlisted ids: stock
            self.assertEqual(self.at(pid, 3, 4), 4, pid)
            self.assertEqual(self.at(pid, 3, 3, 0), 3, pid)
        for pid in self.WANT:
            self.assertEqual(m.step(12, 1, old=2, new=3, pid=pid), 3, pid)        # another knob
            self.assertEqual(m.step(12, 0, old=2, new=3, pid=pid, idx_hi=1), 3, pid)
            self.assertEqual(m.step(11, 0, old=2, new=3, pid=pid), 3, pid)       # another category (Amp+Cab: stock, as the Full store)
            self.assertEqual(m.step(12, 0, old=2, new=3, pid=pid, ret=-5), 3, pid)

    def test_send_keeps_the_classes_and_assign_settles(self):
        m = self.m
        m.set_classes([0] * 8)
        self.assertTrue(m.load(0, NAM_HEAD) and m.load(1, PEDAL_HEAD) and m.load(2, IR_HEAD))
        self.assertEqual(m.classes()[:3], [2, 3, 1])
        self.assertTrue(m.send(0xF1, struct.pack("<B3xI", 2, 1)))
        self.assertEqual(m.classes()[:3], [2, 0, 1])
        r0, calls = m.assign(ret=0)
        self.assertEqual(calls[-1], ("adjust", CTX, BLOCK, (-2, 0, 0), 0, 1, 0))

    def test_reads_only_the_words_and_writes_nothing(self):
        m, NS = self.m, self.m.NS
        m.sdram_reads.clear()
        self.assertEqual(self.at(self.A2, 1, 2), 2)
        self.assertEqual(words_read(self, m, (2,)),
                         {(NS.SB, 4), (NS.SB + NS.SB_OFF["TREADY"], 4), (NS.TITLE + NS.TITLE_ENTRY, 4)})
        m.sdram_reads.clear()
        self.assertEqual(self.at(self.PEDAL, 3, 3, 0), 5)
        self.assertEqual(words_read(self, m, (1, 2, 3, 4)), {(NS.SB, 4), (NS.SB + NS.SB_OFF["TREADY"], 4)} |
                         {(NS.TITLE + NS.TITLE_ENTRY * (n - 1), 4) for n in (3, 1, 2, 3, 4, 5)})
        self.assertEqual(m.sdram_writes, [])

    def test_the_build_writes_the_table(self):
        import nam_store as NS
        code, syms = f.build([], 0, sb=NS.SB, ktab=[383, 380, 516, 572, 768])
        rows = [struct.unpack_from("<HBB", code, syms["if_ktab"] + 4 * i) for i in range(8)]
        self.assertEqual(rows, [(383, 1, 1), (380, 2, 1), (516, 2, 2), (572, 2, 4), (768, 3, 1), (0, 0, 0), (0, 0, 0), (0, 0, 0)])
        self.assertEqual(struct.unpack_from("<I", code, syms["if_sb"])[0], NS.SB)
        self.assertEqual(struct.unpack_from("<I", code, syms["if_on"])[0], SWITCH)
        self.assertEqual(struct.unpack_from("<6B", code, syms["if_fld"]), SWITCH_FIELD)
        self.assertEqual(code[syms["if_cls"]:], bytes(128))
        self.assertTrue(set(syms) == {"if_send", "if_step", "if_assign", "if_assign1", "if_core", "if_core7", "if_ktab",
                                      "if_cls", "if_on", "if_fld", "if_sb"})
        one = f.build([], 0, sb=NS.SB, ktab={380: (2, 7)})[0]
        self.assertEqual(struct.unpack_from("<HBB", one, syms["if_ktab"] + 4), (0, 0, 0))
        for bad in ({}, {380: (4, 7)}, {380: (2, 0)}, {380: (2, 8)}, {0: (2, 1)}, {p: (2, 1) for p in range(1, 9)}):
            with self.assertRaises(AssertionError):
                f.build([], 0, sb=NS.SB, ktab=bad)
        with self.assertRaises(AssertionError):
            f.build([], 0, ktab=[380])                                    # no state block
        with self.assertRaises(AssertionError) as unknown:                # an unknown pid in the list form: a clear assert, not a KeyError
            f.build([], 0, sb=NS.SB, ktab=[380, 999])
        self.assertIn("999", str(unknown.exception))
        for args in (([380], 0), ([], 768), ([], 0, 383)):                # the Full store arguments are refused, not silently ignored
            with self.assertRaises(AssertionError):
                f.build(*args, sb=NS.SB, ktab=[380])
        self.assertEqual(f.check_store_constants(), f.store_constants())

    def test_lite_assembled_matches_committed(self):
        try:
            import ziglang  # noqa: F401
        except ImportError:
            self.skipTest("ziglang not installed")
        f.assemble(check=True, lite=True)


class TestBuild(unittest.TestCase):
    def test_tables_and_patches(self):
        code, syms = f.build([NAM_PID], 0)
        self.assertEqual(struct.unpack_from("<HH", code, syms["if_pids"]), (NAM_PID, 0))
        self.assertEqual(struct.unpack_from("<H", code, syms["if_pedal"])[0], 0)
        self.assertEqual(code[syms["if_cls"]:], bytes(128))
        self.assertEqual(struct.unpack_from("<I", code, syms["if_on"])[0], SWITCH)
        self.assertEqual(struct.unpack_from("<6B", code, syms["if_fld"]), SWITCH_FIELD)
        ir = "IR" if f.STORE else "IR/NAM"                                    # (what the switch is for in the build)
        self.assertEqual(f.SETTINGS, (settings.Setting("ir_filter.enabled", (ir, "Slot Filter"), ("Off", "On"),
                                                       default=1),))
        self.assertEqual(f.SETTINGS_TITLE, ir + " Filter")
        p58 = settings.registry("ir_filter.enabled")                          # the words the build writes are its line's
        self.assertEqual((p58.word, p58.lsb, p58.width), (58, 3, 1))
        self.assertEqual(SWITCH, settings.RECORDS + settings.RECORD * p58.word + settings.VALUE)
        p = f.site_patches(BASE, syms)
        self.assertEqual(p[f.VENEER], bytes.fromhex("5ff800f0") + struct.pack("<I", (BASE + syms["if_send"]) | 1))
        self.assertEqual(p[f.WINDOW], bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["if_step"]) | 1))
        self.assertEqual(p[f.ASSIGN], bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["if_assign"]) | 1))
        self.assertEqual(p[f.ASSIGN1], bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["if_assign1"]) | 1))
        self.assertEqual(p[f.CORE], bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["if_core"]) | 1))
        self.assertEqual(p[f.CORE7], bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["if_core7"]) | 1))
        with self.assertRaises(AssertionError):
            f.build([NAM_PID], NAM_PID)

    def test_assembled_matches_committed(self):
        try:
            import ziglang  # noqa: F401
        except ImportError:
            self.skipTest("ziglang not installed")
        f.assemble(check=True)


MUTANTS = [  # (old, new, what) in m4/ir_filter.s: the NAM Full block's branch; new None: old is ((old, new), ...), applied in turn
    ("    cbnz r1, if_moved\n", "    b if_moved\n", "a step of 0 rounds a new block's knob 1"),
    ("    cbnz r1, if_moved\n", "    nop\n", "a turn of a decimal value is undone"),
    ("    cmp r6, r5\n    beq if_fstep", "    cmp r6, r5\n    nop", "the Full not filtered"),
    ("1:  ldrh r5, [r2]\n", "1:  ldrh r5, [r2, #2]\n", "the pedal's id read from the Full's word"),
    ("    bne if_keep                     @ the store's boot init never ran: stock stepping", "    nop", "no store init check"),
    ("    beq if_keep                     @ the cache does not hold every number of the mount yet: stock stepping",
     "    nop", "no cache-complete check"),
    ("    cmp r0, #0\n    beq if_keep\n    movs r4, #1                     @ upwards (a turn down: 2 below)\n.if LITE",
     "    cmp r0, #0\n    nop\n    movs r4, #1\n.if LITE", "no store word check"),
    ("    add.w r0, r0, #T_OFF            @ the name cache: entry n - 1 for number n\n    ldr r5",
     "    add.w r0, r0, #(T_OFF + 0x1000)\n    ldr r5", "the cache at the wrong place"),
    ("2:  bgt 3f\n    negs r4, r4 ", "2:  bgt 3f\n    nop         ", "a turn down scans up"),
    ("4:  adds r5, r5, r4", "4:  adds r5, r5, #1", "the scan always up"),
    ("(a word without the tag: not read yet)\n    bne 1f", "\n    nop", "a word without the tag taken"),
    ("    lsls r1, r1, #31                @ state bit 0", "    lsls r1, r1, #30                @ state bit 0", "an empty number taken"),
    ("6:  subs r5, r5, r4", "6:  adds r5, r5, r4", "a turn past the last one searches on instead of back"),
    ("    bhs 6b                          @ (not a store number)", "    nop", "the way back reads past the last number"),
    ("    beq if_stay                     @ (a settle: it stays)", "    nop", "a settle with none filled searches back"),
    ("1:  subs r5, r5, r4", "1:  adds r5, r5, r4", "a turn past the last slot searches on instead of back"),
    ("    cmp r5, #NCAP\n    bgt 5f\n    subs r2, r5, #1", "    cmp r5, #NCAP\n    bgt if_found\n    subs r2, r5, #1",
     "past the last number: lands there"),
    ("3:  cmp r5, #1                      @ r5 the number tried", "3:  cmp r5, #0                      @ r5 the number tried",
     "number 0 taken"),
    ("    bne if_keep                     @ already on a number that holds a capture", "    nop                             @ already on a number that holds a capture",
     "the settle leaves a filled number"),
    ("1:  movs r5, #1                     @ from number 1", "1:  movs r5, #2                     @ from number 1",
     "the settle skips number 1"),
    ("    ldr r1, [sp, #SAVED + F_DELTA]  @ no change: only a step of 0 (the settle) goes on\n    cmp r1, #0\n    bne if_keep\n    subs r2, r6, #1",
     "    ldr r1, [sp, #SAVED + F_DELTA]  @ no change: only a step of 0 (the settle) goes on\n    cmp r1, #0\n    nop\n    subs r2, r6, #1",
     "a turn that changed nothing settles"),
    ("    cmp r2, #NCAP\n    bhs 1f", "    cmp r2, #(NCAP + 1)\n    bhs 1f", "the settle reads past the last number"),
    ((("    bl if_value                     @ the switch Off: the step stays stock\n    cmp r12, #0\n"
       "    beq if_back\n.endif\n    ldr r1, [sp, #F_DELTA]\n", ".endif\n    ldr r1, [sp, #F_DELTA]\n"),
      ("1:  ldrh r5, [r2]\n", "1:  bl if_value\n    cmp r12, #0\n    beq if_keep\n    ldrh r5, [r2]\n")),
     None, "the switch tested after the Full's branch"),
]


LITE_MUTANTS = [  # (old, new, what) in m4/ir_filter.s's LITE blocks (assembled with LITE 1, run on the lite variant)
    ("2:  bgt 3f\n    negs r4, r4 ", "2:  bgt 3f\n    nop         ", "a turn down scans up"),
    ("    cbnz r1, if_moved\n", "    b if_moved\n", "a step of 0 rounds a new block's knob 1"),
    ("    cbnz r1, if_moved\n", "    nop\n", "a turn of a decimal value is undone"),
    ("    cbz r5, if_keep                 @ not a block the store serves: not filtered",
     "    nop                             @ not a block the store serves: not filtered", "an unlisted pid walks the table's end"),
    ("    cmp r6, r5\n    beq if_kfound", "    cmp r6, r5\n    nop", "the first table entry always taken"),
    ("    adds r2, #4\n    b if_kscan", "    adds r2, #8\n    b if_kscan", "the table scanned every other entry"),
    ("    ldrb r7, [r2, #2]               @ the kind", "    ldrb r7, [r2, #3]               @ the kind", "the mask read as the kind"),
    ("    subs r7, #1\n    ldrb r3, [r2, #3]", "    nop\n    ldrb r3, [r2, #3]", "the kind not turned into the state field"),
    ("    ldrb r3, [r2, #3]               @ the class mask\n", "    movs r3, #7                     @ the class mask\n", "every class taken"),
    ("    bne if_keep                     @ already on a number that holds a capture of its kind",
     "    nop                             @ already on a number that holds a capture of its kind", "the settle leaves a number of any kind"),
    ("    bne if_found                    @ a capture of the block's kind", "    nop                             @ a capture of the block's kind",
     "the scan takes every number"),
    ("    bne 1f\n    lsls r2, r1, #31                @ state bit 0", "    nop\n    lsls r2, r1, #31                @ state bit 0",
     "a word without the tag taken"),
    ("    lsls r2, r1, #31                @ state bit 0: a named capture or one without a name (EMPTY has none)\n    bpl 2f",
     "    lsls r2, r1, #31                @ state bit 0: a named capture or one without a name (EMPTY has none)\n    nop",
     "an empty number taken"),
    ("    ubfx r2, r1, #T_KSHIFT, #2\n    cmp r2, r7\n    bne 2f", "    ubfx r2, r1, #T_KSHIFT, #2\n    cmp r2, r7\n    nop",
     "the kind not compared"),
    ("    ubfx r2, r1, #T_KSHIFT, #2", "    ubfx r2, r1, #T_KSHIFT, #1", "kind field 3 read as 1"),
    ("    ubfx r2, r1, #T_CSHIFT, #2", "    ubfx r2, r1, #T_CSHIFT, #1", "class 3 read as 1"),
    ("    ubfx r2, r1, #T_KSHIFT, #2", "    ubfx r2, r1, #(T_KSHIFT + 1), #2", "the kind field misplaced"),
    ("    ubfx r2, r1, #T_CSHIFT, #2", "    ubfx r2, r1, #(T_CSHIFT - 1), #2", "the class field misplaced"),
    ("    lsr.w r2, r3, r2 ", "    lsl.w r2, r3, r2 ", "the class bit shifted the wrong way"),
    ("    ands r2, r2, #1                 @ (r1 stays the word: the check after the mask)\n    it ne", "    ands r2, r2, #3\n    it ne", "two mask bits tested"),
    ("    ands r2, r2, #1                 @ (r1 stays the word: the check after the mask)\n    it ne", "    movs r2, #1\n    it ne", "the class never tested"),
    ("    add.w r12, r0, r2, lsl #T_SHIFT", "    add.w r12, r0, r2, lsl #(T_SHIFT + 1)", "the entry stride wrong"),
    ("2:  ldrb r2, [r12, #T_MASK]", "2:  movs r2, #0", "the places mask not read"),
    ("2:  ldrb r2, [r12, #T_MASK]", "2:  ldrb r2, [r12, #(T_MASK - 1)]", "the places mask misplaced"),
    ("    cmp r12, r1\n    bne 1f\n    mov r1, r2", "    cmp r12, r1\n    nop\n    mov r1, r2", "the word not read again after the mask"),
    ("    ands r1, r1, #(1 << 4)          @ a Pedal: place 4", "    ands r1, r1, #(1 << 5)          @ a Pedal: place 4",
     "a Pedal takes the Full's place"),
    ("3:  lsrs r1, r1, #1                 @ a Lite block: places 1..3", "3:  nop                             @ a Lite block: places 1..3",
     "a Lite block's places off by one"),
    ("    ands r1, r3\n    bx lr", "    ands r1, r1, #7\n    bx lr", "a Lite block takes every Lite place"),
    ("    cmp r7, #2\n    bne 1f", "    cmp r7, #2\n    nop", "a Full takes the Pedal's place"),
    ("    bne 1f\n    lsls r2, r1, #31", "    bne 2f\n    lsls r2, r1, #31", "a word without the tag: its mask taken"),
    ("    bl if_okn\n    beq 6b", "    nop\n    nop", "the way back takes any number"),
    ("6:  subs r5, r5, r4", "6:  adds r5, r5, r4", "a turn past the last one searches on instead of back"),
    ("    bl if_okn\n    bne if_keep ", "    bl if_okn\n    beq if_keep ", "the settle's test inverted"),
    (".ifeq LITE\n    bl if_value                     @ the switch Off: the step stays stock\n    cmp r12, #0\n    beq if_back\n.endif\n",
     "    bl if_value                     @ the switch Off: the step stays stock\n    cmp r12, #0\n    beq if_back\n",
     "Off leaves the NAM knob stock"),
    (".ifeq LITE\n    bl if_value                     @ the switch Off: no settle, the assignment stays stock\n    cmp r12, #0\n    beq if_assigned\n.endif\n",
     "    bl if_value                     @ the switch Off: no settle, the assignment stays stock\n    cmp r12, #0\n    beq if_assigned\n",
     "Off leaves a new block unsettled"),
    ("    cmp r12, #0\n    beq if_keep\n.endif", "    cmp r12, #0\n    nop\n.endif", "Off does not reach the IR blocks"),
    ("    bne if_stay                     @ the store's boot init", "    nop                             @ the store's boot init",
     "no store init check"),
    ("    bne if_stay                     @ the store's boot init", "    bne if_keep                     @ the store's boot init",
     "stock stepping before the store's init"),
    ("    add.w r0, r0, #T_OFF            @ the name cache: entry n - 1 for number n\n    cmp r5, r6",
     "    add.w r0, r0, #(T_OFF + 0x1000)\n    cmp r5, r6", "the cache at the wrong place"),
    ("    beq if_keep                     @ the settle waits", "    nop                             @ the settle waits",
     "the settle does not wait"),
    ("    bne 2f                          @ a turn: by", "    cmp r1, #0\n    beq if_keep\n    cmp r5, r6\n    bne 2f                          @ a turn: by",
     "stock stepping until every number is read"),
]


class TestLiteVersions(unittest.TestCase):
    """NAM_STORE_LITE with the version region, on the entries the store writes (test_cache_cases): a Lite or Pedal knob stops
    exactly on the numbers that hold its own class, at file n or as a version (A2 Lite place 1, Lite 16 2, Lite 14 3,
    Pedal 4); a Full plays no version yet (file n only). A number not read yet counts for nobody, whatever mask is left
    in its entry; an entry rewritten between its word and its mask counts for nobody either."""
    FULL, A2, L16, L14, PEDAL = TestLiteStore.FULL, TestLiteStore.A2, TestLiteStore.L16, TestLiteStore.L14, TestLiteStore.PEDAL
    PLACE = {A2: 1, L16: 2, L14: 3, PEDAL: 4}
    at, sweep = TestLiteStore.at, TestLiteStore.sweep

    def setUp(self):
        import test_cache_cases as NC
        self.NC = NC
        self.m = FullMachine(lite=True)
        for n, e in NC.entries().items():
            self.put(n, e)
        self.m.set_classes([2] * 128)

    def put(self, n, e):
        self.m.u.mem_write(self.m.NS.TITLE + self.m.NS.TITLE_ENTRY * (n - 1), e)

    def want(self, pid):
        if pid == self.FULL:
            return [n for n, (file, _) in sorted(self.NC.CASES.items()) if file == (1, 0)]
        return [n for n in sorted(self.NC.CASES) if self.PLACE[pid] in self.NC.holds(n)]

    def test_sweep_each_block_through_its_versions(self):
        self.assertEqual(self.want(self.A2), [2, 3, 21, 26, 31])
        self.assertEqual(self.want(self.L16), [3, 22, 26, 27, 30])
        for pid in (self.FULL, *self.PLACE):
            self.assertEqual(self.sweep(pid), self.want(pid), pid)
            self.assertEqual(self.sweep(pid, up=False), self.want(pid)[::-1], pid)

    def test_fast_turn_past_the_last_one(self):
        """Back to the last number that holds the block's version, at file n or as a version, never to another's."""
        for pid in (self.FULL, *self.PLACE):
            first, *_, last = self.want(pid)
            for new in (last + 1, 128, 129):
                self.assertEqual(self.at(pid, first, new, new - first), last, (pid, new))
                self.assertEqual(self.at(pid, last, new, new - last), last, (pid, new))   # none jumped over: stays
            self.assertEqual(self.at(pid, last, 1 if first > 1 else 0, -last), first, pid)

    def test_settle_stays_on_a_version_number(self):
        for pid, n in ((self.A2, 21), (self.L16, 22), (self.L14, 23), (self.PEDAL, 24)):
            self.assertEqual(self.at(pid, n, n, 0), n, (pid, n))
        self.assertEqual(self.at(self.L14, 21, 21, 0), 2)  # a Lite 14 on an A2-Lite-only number: to its first

    def test_a_number_not_read_yet(self):
        for n in (21, 26):
            self.put(n, self.NC.unread(self.NC.entry(n)))
        self.assertEqual(self.sweep(self.A2), [2, 3, 31])

    def test_an_entry_rewritten_before_its_mask(self):
        """Number 21's word is read while it is empty, then its entry is rewritten with a version before the mask is read:
        the mask is not that word's, so this turn goes past it; the next one stops there."""
        u, a = self.m.u, self.m.NS.TITLE + self.m.NS.TITLE_ENTRY * 20
        self.put(21, self.NC.entry(20))                    # an empty number's entry
        done = []

        def swap(u, access, addr, size, value, _):
            if not done:
                done.append(addr)
                u.mem_write(a, self.NC.entry(21, gen=2))
        h = u.hook_add(UC_HOOK_MEM_READ, swap, begin=a + self.m.NS.TITLE_MASK, end=a + self.m.NS.TITLE_MASK)
        try:
            self.assertEqual(self.at(self.A2, 3, 4), 26)
        finally:
            u.hook_del(h)
        self.assertTrue(done)
        self.assertEqual(self.at(self.A2, 3, 4), 21)


def run_mutants(lite=False):
    """Each mutant of MUTANTS (or LITE_MUTANTS: lite) assembled (ir_filter.assemble(source=...)) and run through the
    test classes of its variant (the loaded bin replaced); a mutant no test fails survives."""
    src = open(f.SRC, encoding="ascii").read().replace("\r\n", "\n")
    real_load = f.load
    killed, survived = [], []
    mutants = LITE_MUTANTS if lite else MUTANTS
    classes = (TestLiteStore, TestLiteVersions, TestFullStoreOnLite) if lite else (TestStep, TestSettle, TestFullBesideLite, TestSwitch, TestFullStore)
    try:
        for old, new, what in mutants:
            msrc = src
            for o, n in (old if new is None else ((old, new),)):
                assert msrc.count(o) == 1, (what, msrc.count(o))
                msrc = msrc.replace(o, n)
            mcode, msyms = f.assemble(source=msrc, lite=lite)
            f.load = lambda lite=False, c=mcode, s=msyms, mine=lite: (c, dict(s)) if lite == mine else real_load(lite)
            suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in classes)
            r = unittest.TestResult()
            suite.run(r)
            bad = r.failures + r.errors
            (killed if bad else survived).append((what, bad[0][0].id() if bad else None))
            print(f"    {'killed' if bad else 'SURVIVED'}: {what}" + (f" by {bad[0][0].id()}" if bad else ""))
    finally:
        f.load = real_load
    return killed, survived


if __name__ == "__main__":
    if "--mutants" in sys.argv:
        k, s = run_mutants()
        print(f"    {len(k)} of {len(MUTANTS)} mutants killed")
        k2, s2 = run_mutants(lite=True)
        print(f"    {len(k2)} of {len(LITE_MUTANTS)} lite mutants killed")
        sys.exit(1 if s or s2 else 0)
    unittest.main()
