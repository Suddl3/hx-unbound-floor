"""The version knob test image (SMNLFIV + NAM_VIOLET + NAM_VERSION_KNOB, v7.2's module in the tables' hole) in unicorn:
the image's main program over the stock's, its own module run through its own hook words (not the rig's), with
test_version_knob_v7's stand-ins for the controller table, the assignment, the row's send and the footswitch Type
call. It shows the image carries this commit's module with its build words (the lock at pack word 59 bit 11, the
controllers kept 0x7fffe), the Model lock's press, a version change (two knobs, step 1: the browser's block-type card,
Floor.vturn) that brings back an EXP entry with its bounds and one that brings back a Momentary footswitch. What it cannot show is everything test_version_knob_v7 names: the
firmware's own assignment, send and engine.

    HX_FLOOR_HXF=stock.hxf HX_VK_IMAGE=the-test-image.hxf python -m pytest test_version_knob_image.py

(HX_VK_IMAGE is the built image, docs/TESTING-VERSION-KNOB.md's; not HX_FLOOR_BUILD, which test_amp_list wants
without the amp list in it.)
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
import version_knob as vk  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_v7 as t7  # noqa: E402
import test_version_knob_v9 as v9  # noqa: E402
import version_knob_live as live  # noqa: E402

IMAGE = os.environ.get("HX_VK_IMAGE", "")
NEED = unittest.skipUnless(tvk.HAVE and os.path.isfile(IMAGE), "HX_FLOOR_HXF and HX_VK_IMAGE (the test image) not set")
_PLAN = None


def plan():
    global _PLAN
    if _PLAN is None:
        _PLAN = live.Plan(IMAGE)
    return _PLAN


class ImageFloor(t7.FloorE):
    """FloorE with the image's main program written over the stock's: its module and hook words, not the rig's."""
    def __init__(self, rows=()):
        super().__init__(rows=rows, hooked=False)
        p = plan()
        for _, at, n, d, _ in p.im.segs:
            self.u.mem_write(d, bytes(p.im.b[at:at + n]))
        self.u.mem_write(tvk.LOCK_WORD, struct.pack("<I", tvk.lock_word(1)))
        for a in (tvk.MSG_TICKS, tvk.MSG_TEXT):             # .bss, which the reset code clears: no message up
            self.u.mem_write(a, bytes(4))
        for i, pid in enumerate((380, 516, 572)):           # the folder's three items, as the rig's stubs read them
            it = bytearray(48)
            struct.pack_into("<IIi", it, 0, 0, tvk.SYM[pid], -1)
            struct.pack_into("<H", it, 0xC, pid)
            self.u.mem_write(p.anc[i], bytes(it))
        for k in range(64):                                 # the table again (the image's RAM image wrote over it)
            self.u.mem_write(t7.ROWS + 0x48 * k, bytes(0x44) + b"\x40\0\0\0")
        for k, r in enumerate(rows):
            self.u.mem_write(t7.ROWS + 0x48 * k, t7.row_bytes(k, *r))
        self.u.mem_write(vk.TRACE, bytes(vk.TRACE_SIZE))
        for i, pid in enumerate((380, 516, 572, 383)):      # the browser's folder for the cards (the image's RAM
            it = bytearray(48)                              # image wrote over the rig's)
            struct.pack_into("<IIi", it, 0, 0, tvk.SYM[pid], -1)
            struct.pack_into("<H", it, 0xC, pid)
            self.u.mem_write(tvk.ITEMS + 48 * i, bytes(it))
        self.u.mem_write(0x281342E8, struct.pack("<I", tvk.ITEMS))
        self.u.mem_write(0x281342E8 + 0x130, struct.pack("<I", 4))
        self.base, self.syms = p.base, vk.load()[1]
        self.select(5, 0, 380)

    def state(self):
        b = self.base + self.syms["vk_bound"]
        if not self.byte(b) or self.u.mem_read(b + 4, 4) != self.u.mem_read(tvk.SEL_WORD, 4):
            return None
        return {0: "unlocked", 1: "locked"}[self.byte(b + 1)]


def version(rows, read=True):
    """read: the Lite store's name cache in the unit's RAM, number 9 with every version (else as at the boot: zeros)."""
    f = ImageFloor(rows)
    if read:
        v9.store(f, {9: 0b111})
    f.panel()
    f.draw(0, 380)
    return f


@NEED
class TestImage(unittest.TestCase):
    def test_the_image_carries_this_module(self):
        p = plan()
        self.assertTrue(p.image_module.startswith("two knobs"), p.image_module)
        code, syms = vk.load()
        img = p.im.rd(p.base, len(code))
        self.assertEqual(img[:syms["vk_bound"]], p.module[:syms["vk_bound"]], "the committed module, its build words")
        self.assertFalse(p.lock_moved, "the lock where this registry has it")
        self.assertEqual(struct.unpack_from("<I", img, syms["vk_on"])[0], tvk.LOCK_WORD, "pack word 59")
        self.assertEqual(struct.unpack_from("<I", img, syms["vk_emask"])[0], vk.KEEP_ALL, "every controller but the snapshots")

    def test_lock_press(self):
        f = ImageFloor()                                    # the lock setting On (ImageFloor writes it)
        f.panel()
        self.assertIsNone(f.state())
        self.assertEqual(f.turn(delta=1), [], "Locked at the start: a turn reaches nothing")
        seen = []
        for _ in range(3):
            f.short_press()
            seen.append(f.state())
        self.assertEqual(seen, ["unlocked", "locked", "unlocked"])
        self.assertIn("adjust", tvk.kinds(f.turn(delta=1)), "unlocked: the stock turn")

    def test_version_step_exp_entry(self):
        f = version([t7.EXP_BASS])
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516, "A2 Lite -> Lite 16")
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(f.assigned, [(t7.MODEL, 1, 0, 5, 2, 0, 0)], "EXP 1 back")
        row = f.sent[0][2]
        self.assertEqual(struct.unpack_from("<I", row, 0x1C)[0], t7.F012)
        self.assertEqual(struct.unpack_from("<I", row, 0x24)[0], t7.F084)
        self.assertEqual(t7.codes(f)[-3:], [(0x32, 0), (0x34, 0), (0x35, 0)])
        self.assertEqual(f.typed, [])

    def test_snapshot_entry_holds_the_version(self):
        """v8's guard as v9 keeps it: Input on snapshot control (controller 0x13) whose snapshot records do not hold
        the entry (the rig's records are all 0): the card refused (T 39, reason 3). The keep itself:
        test_version_knob_v9 (the rig's module, the same bytes)."""
        f = version([t7.EXP_BASS, t7.SNAP_INPUT])
        self.assertEqual(f.draw(0, 380)[0], b"12", "the value text: the stock one")
        f.vturn(1)
        self.assertEqual(f.blocks[5], 380)
        self.assertEqual([(x[2],) + x[3:6] for x in f.trace() if x[1] == 0x39], [(3, 5, 1, 516)])

    def test_an_amp_not_read_refuses(self):
        """Review 10: the image's own vk_sb, the store's RAM as at the boot: refused, T 43's L_UNREAD."""
        f = version([], read=False)
        f.vturn(1)
        self.assertEqual((f.blocks[5], [x[3:5] for x in f.trace() if x[1] == 0x43]), (380, [(0x4000, 1)]))

    def test_version_step_momentary_footswitch(self):
        """FS5 (controller 10) Momentary: back after the step with its type (the image's mask has the footswitches)."""
        f = version([(10, 0, 5, 2, t7.F012, t7.F084)])
        f.u.mem_write(t7.FS_OBJ + 0x28 + 0x20 * 4, b"\x01")
        f.vturn(1)
        f.u.mem_write(t7.FS_OBJ + 0x28 + 0x20 * 4, b"\x00")
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual([(a[1], a[4]) for a in f.assigned], [(10, 2)])
        self.assertEqual(f.typed, [(t7.FS_OBJ, 4, 1, 1)])
        self.assertEqual(f.u.mem_read(t7.FS_OBJ + 0x28 + 0x20 * 4, 1)[0], 1, "Momentary again")
        self.assertEqual(t7.codes(f)[-4:], [(0x32, 0), (0x34, 0), (0x38, 0), (0x35, 0)])


if __name__ == "__main__":
    unittest.main()
