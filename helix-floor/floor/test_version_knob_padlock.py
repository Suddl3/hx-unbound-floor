"""The version knob's padlock (version_knob.s, its own section: vk_frame) in unicorn, from the paint task's call of the
frame present (0x28089f56, a bl to vk_frame in the build) to the present's trampoline (0x28156870), over the stock 3.80.0
segments with the module and its patches as test_version_knob's Floor has them.

    HX_FLOOR_HXF=... python -m pytest test_version_knob_padlock.py
"""
import gc
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_knob as vk  # noqa: E402
import test_version_knob as tvk  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)  # noqa: E402

FB0, FB1 = 0x285A3F50, 0x2865F750      # the two frame buffers (800 x 480, RGB565)
W, H = 800, 480
PAD_X, PAD_Y, COLOUR = 101, 448, 0x7FFF
PAD = (0x07C, 0x0C6, 0x082, 0x082, 0x1FF, 0x1FF, 0x1EF, 0x1EF, 0x1FF, 0x1FF)
BRIGHT = ((33, 447), (34, 463), (48, 447), (49, 463), (77, 446), (78, 455), (95, 446), (96, 462))
DARK = ((40, 446), (65, 447), (86, 446), (50, 468))
SP = tvk.STACK


def floor(**kw):
    """test_version_knob's Floor with the module at its build's place (vk.HOME, segment 2: in a bl's reach of the call;
    the Floor's own BASE, local SRAM, is not)."""
    f = tvk.Floor(hooked=False, **kw)
    f.u.mem_write(vk.HOME, f.code)
    for va, b in {**vk.site_patches(vk.HOME, f.syms), **vk.frame_patch(vk.HOME, f.syms)}.items():
        f.u.mem_write(va, b)
    f.panel()
    return f


def reset(f, lock=1):
    """A Floor as floor() left it, without a new emulator (each maps 33 MB): no state held, the panel on knob 1's page,
    block 5 path 0 NAM A2 Lite selected, the lock setting `lock`."""
    f.u.mem_write(vk.HOME + f.syms["vk_bound"], b"\0")
    f.u.mem_write(tvk.LOCK_WORD, struct.pack("<I", tvk.lock_word(lock)))
    f.panel()
    f.select(5, 0, 380)


def state(f):
    b = vk.HOME + f.syms["vk_bound"]
    if not f.byte(b) or f.u.mem_read(b + 4, 4) != f.u.mem_read(tvk.SEL_WORD, 4):
        return None
    return {0: "amp", 1: "locked", 2: "version"}[f.byte(b + 1)]


def padlock_pixels():
    """{(x, y): colour} of a drawn padlock: 9 x 10 cells of 2 x 2 pixels."""
    out = {}
    for r, bits in enumerate(PAD):
        for c in range(9):
            v = COLOUR if bits >> (8 - c) & 1 else 0
            for dy in (0, 1):
                for dx in (0, 1):
                    out[(PAD_X + 2 * c + dx, PAD_Y + 2 * r + dy)] = v
    return out


class Frame:
    def __init__(self, f, fb=FB0):
        self.f, self.fb = f, fb

    def clear(self, colour=0):
        self.f.u.mem_write(self.fb, struct.pack("<H", colour) * (W * H))

    def put(self, x, y, v):
        self.f.u.mem_write(self.fb + (y * W + x) * 2, struct.pack("<H", v))

    def get(self, x, y):
        return struct.unpack("<H", self.f.u.mem_read(self.fb + (y * W + x) * 2, 2))[0]

    def label(self):
        """The 'Model' label as pl_label reads it: its 8 pixels white, the 4 around them black."""
        for x, y in BRIGHT:
            self.put(x, y, 0xFFFF)
        for x, y in DARK:
            self.put(x, y, 0)

    def padlock(self):
        for (x, y), v in padlock_pixels().items():
            self.put(x, y, v)

    def region(self):
        return {(x, y): self.get(x, y) for (x, y) in padlock_pixels()}


def present(f, fb=FB0):
    """The paint task's call: from the bl at 0x28089f56 with r0 the frame, to the trampoline. -> (r0, lr) there."""
    u = f.u
    u.reg_write(UC_ARM_REG_R0, fb)
    for k, reg in enumerate(tvk.KEPT):
        u.reg_write(reg, 0x1111 * (k + 1))
    u.reg_write(UC_ARM_REG_SP, SP)
    u.reg_write(UC_ARM_REG_LR, 0xDEAD0001)
    u.emu_start(vk.PRESENT_CALL | 1, vk.PRESENT, count=2_000_000)
    assert u.reg_read(UC_ARM_REG_PC) == vk.PRESENT, hex(u.reg_read(UC_ARM_REG_PC))
    assert u.reg_read(UC_ARM_REG_SP) == SP, "stack not restored"
    assert [u.reg_read(r) for r in tvk.KEPT] == [0x1111 * (k + 1) for k in range(8)], "saved registers changed"
    return u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_LR)


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestPadlock(unittest.TestCase):
    def setUp(self):
        self.f = floor()                    # lock On; block 5, path 0, NAM A2 Lite selected: Locked
        self.fr = Frame(self.f)
        self.fr.clear()

    def tearDown(self):
        del self.f, self.fr
        gc.collect()

    def shown(self):
        return self.fr.region() == padlock_pixels()

    def blank(self):
        return set(self.fr.region().values()) == {0}

    def test_locked_draws_then_presents(self):
        self.fr.label()
        r0, lr = present(self.f)
        self.assertEqual((r0, lr), (FB0, (vk.PRESENT_CALL + 4) | 1), "the trampoline gets the frame and the call's lr")
        self.assertTrue(self.shown())
        self.assertEqual(self.fr.get(PAD_X - 1, PAD_Y), 0, "nothing left of it")
        self.assertEqual(self.fr.get(PAD_X + 18, PAD_Y + 19), 0, "nothing past it")

    def test_second_frame_buffer(self):
        fr = Frame(self.f, FB1)
        fr.clear()
        fr.label()
        present(self.f, FB1)
        self.assertTrue(fr.region() == padlock_pixels())
        self.assertTrue(self.blank(), "the other buffer untouched")

    def test_every_nam_block(self):
        for pid in (380, 516, 572, 383, 768):
            self.f.select(5, 0, pid)
            self.fr.clear()
            self.fr.label()
            present(self.f)
            self.assertTrue(self.shown(), pid)

    def test_not_drawn(self):
        cases = {
            "no label": lambda: None,
            "a label pixel dark": lambda: self.fr.put(*BRIGHT[3], 0),
            "a dark pixel lit": lambda: self.fr.put(*DARK[1], 0xFFFF),
            "panel not shown": lambda: self.f.panel(shown=0),
            "not a block's parameters": lambda: self.f.panel(kind=1),
            "second page": lambda: self.f.panel(page=1),
            "not a NAM block": lambda: self.f.select(5, 0, tvk.AMP),
            "the block's second model": lambda: self.f.select(5, 1, 380),
        }
        for what, set_up in cases.items():
            reset(self.f)
            self.fr.clear()
            if what != "no label":
                self.fr.label()
            set_up()
            present(self.f)
            self.assertTrue(self.blank(), what)

    def test_amp_and_version_wipe(self):
        self.fr.label()
        present(self.f)
        self.assertTrue(self.shown())
        self.f.short_press()                # Locked -> Amp
        self.assertEqual(state(self.f), "amp")
        present(self.f)
        self.assertTrue(self.blank(), "Amp: wiped")
        self.f.short_press()                # Amp -> Version
        self.fr.padlock()
        present(self.f)
        self.assertTrue(self.blank(), "Version: wiped")
        self.f.short_press()                # Version -> Locked
        present(self.f)
        self.assertTrue(self.shown())

    def test_lock_off_never(self):
        f, fr = self.f, self.fr
        for pid in (380, 383, 768):
            reset(f, lock=0)
            f.select(5, 0, pid)
            fr.clear()
            fr.label()
            for _ in range(3):
                present(f)
                self.assertEqual(set(fr.region().values()), {0}, pid)
                f.short_press()

    def test_wipe_only_a_whole_padlock(self):
        """Not Locked: a padlock the stock painted over in part is left as the stock painted it."""
        self.f.select(5, 0, tvk.AMP)
        self.fr.padlock()
        self.fr.put(PAD_X + 6, PAD_Y + 8, 0x1234)
        before = self.fr.region()
        present(self.f)
        self.assertEqual(self.fr.region(), before)
        self.fr.padlock()
        present(self.f)
        self.assertTrue(self.blank())

    def test_new_selection_starts_locked(self):
        self.fr.label()
        self.f.short_press()                # Amp
        present(self.f)
        self.assertTrue(self.blank())
        self.f.store(6, 0)                  # another block: the state starts again (Locked, the lock On)
        self.f.select(6, 0, 516)
        present(self.f)
        self.assertTrue(self.shown())


# Mutants: each takes one check out of the padlock (same size, so the symbols stay); every one must fail a test above.
MUTANTS = (
    ("drawn in any state", "    cmp r0, #S_LOCKED\n    bne 1f\n", "    cmp r0, #S_LOCKED\n    nop\n"),
    ("no label check", "    bl pl_label\n    cbz r0, 1f\n", "    bl pl_label\n    nop\n"),
    ("any block", "    bl vk_selkind                   @ a NAM block, its first model\n    cbz r0, 1f\n",
     "    bl vk_selkind                   @ a NAM block, its first model\n    nop\n"),
    ("any page", "    ldrb r0, [r1, #P_PAGE]\n    cbnz r0, 1f\n", "    ldrb r0, [r1, #P_PAGE]\n    nop\n"),
    ("never wiped", "1:  bl pl_hide\n", "1:  nop.w\n"),
    ("a part of a padlock wiped", "    cmp r0, r1\n    bne 3f\n    adds r3, #1\n    cmp r3, #9\n    bne 2b\n    add.w r7",
     "    cmp r0, r1\n    nop\n    adds r3, #1\n    cmp r3, #9\n    bne 2b\n    add.w r7"),
)


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestMutants(unittest.TestCase):
    def test_mutants(self):
        try:
            import ziglang  # noqa: F401
        except ImportError:
            self.skipTest("zig is not installed")
        src = open(vk.SRC, encoding="ascii").read().replace("\r\n", "\n")
        tests = [n for n in dir(TestPadlock) if n.startswith("test_")]
        for what, old, new in MUTANTS:
            self.assertEqual(src.count(old), 1, what)
            code, syms = vk.assemble(source=src.replace(old, new))
            self.assertEqual(syms, vk.load()[1], what)
            survived = True
            for name in tests:
                t = TestPadlock(name)
                t.setUp()
                f = t.f
                c = bytearray(f.code)
                c[:syms["vk_on"]] = code[:syms["vk_on"]]
                f.u.mem_write(vk.HOME, bytes(c))
                try:
                    getattr(t, name)()
                except AssertionError:
                    survived = False
                finally:
                    t.tearDown()
                if not survived:
                    break
            self.assertFalse(survived, f"mutant survived: {what}")


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestHook(unittest.TestCase):
    def test_stock_call(self):
        im, _ = tvk.segs()
        self.assertEqual(im.rd(vk.PRESENT_CALL, 4), vk.bl(vk.PRESENT_CALL, vk.PRESENT), "the stock bl to the trampoline")
        self.assertEqual(im.rd(vk.PRESENT, 4), bytes.fromhex("5ff800f0"))

    def test_patch(self):
        code, syms = vk.build([1, 2, 3], tvk.OLD)
        p = {**vk.site_patches(vk.HOME, syms), **vk.frame_patch(vk.HOME, syms)}
        self.assertEqual(p[vk.PRESENT_CALL], vk.bl(vk.PRESENT_CALL, vk.HOME + syms["vk_frame"]))
        self.assertEqual(struct.unpack_from("<I", code, syms["vk_pnext"])[0], vk.PRESENT | 1)
        self.assertNotIn(vk.PRESENT + 4, p, "the trampoline's literal stays Look A's to take")

    def test_bl(self):
        for at, to in ((0x28089F56, 0x28156870), (0x28089F56, 0x28043000), (0x28100000, 0x10012000 & 0xFFFFFFFE)):
            try:
                b = vk.bl(at, to)
            except AssertionError:
                continue
            import capstone
            md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
            i = next(md.disasm(b, at))
            self.assertEqual((i.mnemonic, i.op_str), ("bl", f"#{to:#x}"))


if __name__ == "__main__":
    unittest.main()
