"""version_knob v8, the guard: a version change (two knobs, step 1: the browser's NAM A2 Lite / Lite 16 / Lite 14
block-type cards, vk_assign -> vk_keep; Floor.vturn picks the card a version step would) on a block that has a snapshot
entry (controller 0x13 on any of its parameters, a row of the UI's controller table) the keep cannot carry changes
nothing (T 39 says why; knob 1's value text stays the stock one). test_version_knob_v7's Floor (the stock knob panel, turn step and draw windows of
3.80.0 in unicorn, the UI's controller table a stand-in at MODEL + 0x14c, the type change a stand-in that drops the
block's rows as the Floor does). What it cannot show: that the Floor fills a snapshot-controlled Model's row like the
Input row the v7 trial saw (T 31: 0x13, slot 1, word 4); that is the Floor check's.
v9 keeps the guard where the snapshot keep cannot work: here the rig's snapshot records are all 0, so no record holds
the entry (reason 3) and every case below is refused as in v8. The keep itself: test_version_knob_v9.

    HX_FLOOR_HXF=... python -m pytest test_version_knob_guard.py
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_knob as vk  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_v7 as v7  # noqa: E402

SNAP_MODEL = (0x13, 4, 5, 0)                                # ctl, word, block, slot: the amp per snapshot ("[9]")
SNAP_INPUT = (0x13, 4, 5, 1)                                # Input per snapshot
EXP_BASS = v7.EXP_BASS
SNAP_OTHER = (0x13, 4, 7, 0)                                # another block's snapshot entry


def refusals(f):
    return [x for x in f.trace() if x[1] == 0x39]


def changes(calls):
    return [c for c in calls if c[0] in ("change", "set", "assign")]


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestGuard(unittest.TestCase):
    def held(self, rows, slot):
        f = v7.version(rows)
        before = list(f.params[5])
        self.assertEqual(f.draw(0, 380), (b"12", 0x3E800000), "the value text: the stock one")
        calls = f.vturn(1)
        self.assertEqual(changes(calls), [], "no type change, no set")
        self.assertNotIn("reselect", tvk.kinds(calls))
        self.assertEqual(f.blocks[5], 380)
        self.assertEqual(f.params[5], before, "number and values untouched")
        self.assertEqual(len(f.rows()), len(rows), "the entries stay")
        r = refusals(f)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][3:6], (5, slot, 516), "T 39: block, the entry's slot, the target")
        f.vturn(-1)                                    # the other way: A2 Lite is the end
        self.assertEqual(f.blocks[5], 380)
        self.assertIsNone(f.state(), "the lock untouched")
        for _ in range(3):
            f.draw(0, 380)
        self.assertEqual(f.assigned, [], "nothing re-created later")
        return f

    def test_snapshot_model_refused_stubbed_body(self):
        self.held([SNAP_MODEL], 0)

    def test_snapshot_input_refused_stubbed_body(self):
        self.held([EXP_BASS, SNAP_INPUT], 1)

    def test_lite16_block_held_text_stubbed_body(self):
        f = v7.FloorE(rows=[SNAP_INPUT])
        f.panel()
        f.select(5, 0, 516)
        f.draw(0, 516)
        f.vturn(1)
        f.vturn(-1)
        self.assertEqual(f.blocks[5], 516)
        self.assertEqual(len(refusals(f)), 2)

    def test_exp_only_still_changes_stubbed_body(self):
        f = v7.version([EXP_BASS])
        f.draw(0, 380)
        before = list(f.params[5])
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(f.params[5], before, "number and values kept")
        self.assertEqual([a[1] for a in f.assigned], [1], "EXP 1 back")
        self.assertEqual(refusals(f), [])

    def test_plain_block_still_changes_stubbed_body(self):
        f = v7.version([])
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516)
        f.draw(0, 516)
        f.draw(0, 516)
        self.assertEqual(refusals(f), [])

    def test_another_blocks_snapshot_entry_does_not_hold_stubbed_body(self):
        f = v7.version([SNAP_OTHER, EXP_BASS])
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516)
        self.assertEqual(refusals(f), [])

    def test_free_snapshot_row_does_not_hold_stubbed_body(self):
        """A row marked free (0x40) or of another kind (+0x28 not 0) is not the block's entry."""
        f = v7.version([SNAP_INPUT, (0x13, 4, 5, 0, 0, 0, 0, 0, 1)])
        f.u.mem_write(v7.ROWS + 0x44, b"\x40")                  # the Input row freed
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516)

    def test_entry_made_while_selected_holds_at_once_stubbed_body(self):
        """The table is read at each change, not at the selection: a snapshot entry made with press-and-turn (or from
        HX Edit) while the block stays selected holds the next card."""
        f = v7.version([])
        f.u.mem_write(v7.ROWS, v7.row_bytes(0, *SNAP_MODEL))
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[5], 380)
        f.u.mem_write(v7.ROWS + 0x44, b"\x40")                  # the entry removed: the version turns again
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516)

    def test_locked_and_unlocked_texts_stock_stubbed_body(self):
        f = v7.FloorE(rows=[SNAP_MODEL], lock=1)
        f.panel()
        f.select(5, 0, 380)
        self.assertEqual(f.draw(0, 380, text=b"[9]")[0], b"[9]", "Locked: the stock text (the padlock is the mark)")
        f.short_press()
        self.assertEqual(f.state(), "unlocked")
        self.assertEqual(f.draw(0, 380, text=b"[9]")[0], b"[9]")

    def test_version_card_on_a_snapshot_block_refused_stubbed_body(self):
        """The browser's Lite 16 card on an A2 Lite block with a snapshot entry: vk_keep refuses (result < 0, the old
        target never called); without the entry the card changes the type (the old target)."""
        t = tvk.TestBrowserCard
        f = v7.FloorE(rows=[SNAP_MODEL])
        calls = t.run_assign(None, f, 1, 380)
        self.assertNotIn("old", tvk.kinds(calls))
        self.assertEqual(f.u.reg_read(tvk.UC_ARM_REG_R0), 0xFFFFFFFF, "a refusal")
        self.assertEqual(refusals(f)[0][3:6], (5, 0, 516))
        f = v7.FloorE(rows=[EXP_BASS])
        self.assertIn("old", tvk.kinds(t.run_assign(None, f, 1, 380)))
        self.assertEqual(refusals(f), [])

    def test_other_cards_go_on_stubbed_body(self):
        """The Full card and capture cards are not vk_keep's: the guard does not touch them."""
        f = v7.FloorE(rows=[SNAP_MODEL])
        self.assertEqual(tvk.kinds(tvk.TestBrowserCard.run_assign(None, f, 3, 380)), ["old"])


if __name__ == "__main__":
    unittest.main()
