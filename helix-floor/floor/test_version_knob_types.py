"""Global Settings > Unbound "Version Knob / Types" (version_knob.types): All, the Version knob steps through every NAM type and
the number stays where the capture has no such type. A built image with the stock's own model core, its filter and its messages
to the DSP (test_auto_knob's image, test_auto_version's controller table). What it cannot show is the sound.

    HX_FLOOR_HXF=stock.hxf AMPLIST_BROWSE_HXF=image.hxf python -m pytest test_version_knob_types.py
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "auto")]
import settings  # noqa: E402
import test_auto_knob as A  # noqa: E402
import test_auto_version as V  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import version_knob as VK  # noqa: E402
from test_auto_knob import A2_FULL, A2_LITE, ENGINE, FULL, IMAGE, L14, L16, LITE, PEDAL  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2  # noqa: E402

PARAMETER = 0x28156D44                                      # the link object of a parameter message
SNAP_PUT = 0x280D9C34                                       # (the snapshots, row, type | value << 8, value >> 24)
ORDER = (FULL, LITE, L16, L14, PEDAL)                       # the knob's
PLACE = {LITE: 1 << 1, L16: 1 << 2, L14: 1 << 3, PEDAL: 1 << 4}




class Types(V.Image):
    def types(self, on):
        p = settings.registry("version_knob.types")
        at = settings.RECORDS + settings.RECORD * p.word + settings.VALUE
        self.rig.put(at, settings.PACK_WORD | on << p.lsb)
        self.addCleanup(self.rig.put, at, settings.PACK_WORD)

    def numbers(self, **held):
        """n9=(LITE,): number 9 holds an A2 Lite and nothing else."""
        out = {n: None for n in range(1, 129)}
        for k, pids in held.items():
            places = sum(PLACE[p] for p in pids if p != FULL)
            out[int(k[1:])] = (0, places) if FULL in pids else (3, places)
        self.f.store(out)

    def listen(self):
        """Every Model number the DSP is given from here on."""
        got = []

        def sent(u, *_):
            n = u.reg_read(UC_ARM_REG_R2)
            if n == 12:
                _, slot, v = struct.unpack("<3I", u.mem_read(u.reg_read(UC_ARM_REG_R1), 12))
                if slot == 1 and u.reg_read(UC_ARM_REG_R0) == PARAMETER:    # (a block's first parameter, in whatever object)
                    got.append(v)
        h = self.f.mu.hook_add(UC_HOOK_CODE, sent, begin=self.T.SENT, end=self.T.SENT)
        self.addCleanup(self.f.mu.hook_del, h)
        return got


@unittest.skipUnless(tvk.HAVE and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestNumberStays(Types):
    def test_every_type_both_ways(self):
        """Number 9 holds one type; 3 and 12 hold every other: the number stays at each step and the DSP is given no other."""
        for has in ORDER:
            with self.subTest(has=has):
                rest = tuple(p for p in ORDER if p != has)
                self.numbers(n3=rest, n9=(has,), n12=rest)
                self.types(1)
                self.start(has, 9, auto=False)
                sent = self.listen()
                i = ORDER.index(has)
                for way, todo in ((1, ORDER[i + 1:]), (-1, ORDER[:-1][::-1]), (1, ORDER[1:i + 1])):
                    for want in todo:
                        self.assertEqual(self.knob(way), (want, 9, False))
                        self.assertEqual(self.f.blocks(), {1: FULL, 21: ENGINE} if want == FULL else {1: want})
                self.assertEqual(set(sent), {9})


    def far(self, pid=L14, **held):
        """Number 9 an A2 Lite alone, 3 and 12 everything; the block on 9 stepped to pid, which 9 has not."""
        self.numbers(n3=ORDER, n9=(LITE,), n12=ORDER, **held)
        self.types(1)
        self.start(LITE, 9, auto=False)
        steps = ORDER.index(pid) - ORDER.index(LITE)
        for _ in range(abs(steps)):
            self.assertEqual(self.knob(1 if steps > 0 else -1)[1:], (9, False))
        self.assertEqual(self.f.blocks()[1], pid)

    def at_rest(self):
        """Draws from here on change and send nothing."""
        b = self.f.read(self.at["vk_pend"], 1) + self.f.read(self.at["vk_lockb"], 2)
        self.assertEqual(b, bytes(3))
        sent, was = self.listen(), (self.f.blocks(), self.f.values())
        for _ in range(40):
            self.rig.quiet(self.at["vk_late"])
            self.rig.quiet(self.at["vk_erun"])
            self.rig.flush()
        self.assertEqual((sent, self.f.blocks(), self.f.values()), ([], *was))

    def test_the_restore_ends(self):
        for pid in ORDER:
            with self.subTest(pid=pid):
                self.far(pid)
                self.at_rest()

    def test_a_snapshot_recall(self):
        for pid in (L16, L14, PEDAL, FULL):
            with self.subTest(pid=pid):
                self.far(pid)
                sent = self.listen()
                for n in (1, 0):
                    self.assertEqual(self.rig.quiet(self.T.SNAPSHOT, self.T.SNAPSHOTS, n), 0)
                    self.rig.flush()
                    self.draw()
                    self.assertEqual((self.f.blocks()[1], self.f.values()[0]), (pid, 9))
                self.assertLessEqual(set(sent), {9})

    def test_a_move(self):
        for pid in (L16, L14, PEDAL, FULL):
            with self.subTest(pid=pid):
                self.far(pid)
                sent = self.listen()
                self.assertEqual(self.rig.quiet(self.T.MOVE, 0, 1, 4) >> 31, 0)
                self.rig.flush()
                self.draw()
                self.assertEqual((self.f.blocks().get(1), self.f.blocks()[4], self.f.values(4)[0]), (None, pid, 9))
                self.assertLessEqual(set(sent), {9})
                self.assertEqual(self.rig.quiet(self.T.MOVE, 0, 4, 1) >> 31, 0)
                self.rig.flush()

    def test_the_preset_saved_and_loaded(self):
        """The core's part of the stock's save and load."""
        at, size = self.T.SCRATCH + 0x2000, 0x16A9
        for pid in (L16, L14, PEDAL, FULL):
            with self.subTest(pid=pid):
                self.far(pid)
                self.assertEqual(self.rig.quiet(0x28137FD8, 0, 0, at, size), 0)
                self.rig.flush()
                self.assertEqual(self.f.place(LITE, 1, [3] + self.N.KNOBS[1:]), 0)
                sent = self.listen()
                self.assertEqual(self.rig.quiet(0x28137F30, 0, 0, at, size), 0)
                self.rig.flush()
                self.draw()
                self.assertEqual((self.f.blocks()[1], self.f.values()[0]), (pid, 9))
                self.assertEqual({v for v in sent if 0 < v <= 128}, {9})   # (the input's and the output's too: 0, .5)

    def test_the_model_knob_from_it(self):
        """To the next and the previous capture that has the type."""
        turn = lambda d: V.A.TestImage.turn(self, d)
        for pid in (L16, L14, PEDAL, FULL):
            for way, want in ((4, 12), (-4, 3)):
                with self.subTest(pid=pid, way=way):
                    self.far(pid)
                    self.assertEqual(turn(way), (pid, want))
                    self.assertEqual(turn(-way), (pid, 15 - want))

    def test_auto_from_it(self):
        """Left of A2 Full: Auto with the version the capture has; and no type on Auto that it has not."""
        for pid in (L16, L14, PEDAL, FULL):
            with self.subTest(pid=pid):
                self.far(pid)
                for want in ORDER[:ORDER.index(pid)][::-1]:
                    self.assertEqual(self.knob(-1), (want, 9, False))
                self.assertEqual(self.knob(-1), (LITE, 9, True))
                self.assertEqual(V.A.TestImage.turn(self), (LITE, 12))

    def test_back_to_in_capture(self):
        """The setting changed under a block on a missing type: nothing moves until a knob is turned."""
        for pid, left, right in ((L16, LITE, L16), (L14, LITE, L14), (PEDAL, LITE, PEDAL), (FULL, FULL, LITE)):
            for way, want in ((-1, left), (1, right)):
                with self.subTest(pid=pid, way=way):
                    self.far(pid)
                    self.types(0)
                    self.at_rest()
                    self.assertEqual(self.f.values()[0], 9)
                    got = self.knob(way)
                    self.assertEqual(got[:2], (want, 9) if want == LITE else got[:2])
                    self.assertIn(got[0], (want, LITE))
                    self.at_rest()

    def test_changed_while_a_step_is_pending(self):
        """All at the step, In Capture at the draws after it: the number is held to the end."""
        self.numbers(n3=ORDER, n9=(LITE,))
        self.types(1)
        self.start(LITE, 9, auto=False)
        sent = self.listen()
        self.rig.quiet(self.at["vk_step"], 1)
        self.types(0)
        self.rig.flush()
        self.draw()
        self.assertEqual((self.f.blocks(), self.f.values()[0], set(sent)), ({1: L16}, 9, {9}))
        self.at_rest()

    def test_in_capture_is_the_default(self):
        self.assertEqual((VK.TYPES.default, VK.TYPES.choices), (0, ("In Capture", "All")))
        self.numbers(n3=ORDER, n9=(LITE, L14), n12=ORDER)
        self.start(L14, 9, auto=False)
        self.assertEqual([self.knob(w) for w in (1, -1, 1)], [(L14, 9, False), (LITE, 9, False), (L14, 9, False)])

    def test_no_room_is_stepped_past(self):
        """Path 2 taken: no Full, whatever the setting."""
        self.numbers(n9=(LITE,))
        self.types(1)
        self.start(LITE, 9, auto=False, beside=True)
        self.assertEqual(self.knob(-1), (LITE, 9, True))
        self.assertEqual([self.knob(1)[0] for _ in range(4)], [LITE, L16, L14, PEDAL])
        self.at_rest()

    def test_a_number_not_read_refuses(self):
        self.numbers(n9=(LITE,))
        self.types(1)
        self.start(LITE, 9, auto=False)
        import nam_store as NS
        self.rig.put(NS.TITLE + NS.TITLE_ENTRY * 8, 0)
        self.assertEqual(self.knob(1), (LITE, 9, False))
        self.at_rest()

    def test_other_type_changes_settle_as_ever(self):
        """After a step that held its number: the stock's own assignment, and the knob's with In Capture, find the type."""
        for pid in (L16, L14, PEDAL):
            with self.subTest(pid=pid):
                self.far(pid)
                self.assertEqual(self.f.place(pid, 1, [9] + self.N.KNOBS[1:]), 0)
                self.assertEqual((self.f.blocks(), self.f.values()[0]), ({1: pid}, 3))


@unittest.skipUnless(tvk.HAVE and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestController(V.TestControllers):
    """A pedal over the Model, the stock's own controller table."""
    for _n in [n for n in dir(V.TestControllers) if n.startswith("test_")]:
        locals()[_n] = None
    del _n
    types, listen, numbers = Types.types, Types.listen, Types.numbers
    start, auto = A.TestImage.start, A.TestImage.auto

    def setUp(self):
        super().setUp()
        import test_nam_number as N
        self.N, self.at = N, {k: self.f.knob + v for k, v in self.f.knob_syms.items()}
        self.mget, self.mset, self.mclr = struct.unpack("<3I", self.f.read(self.at["vk_mget"], 12))

    def test_the_model_on_a_pedal(self):
        """Steps over types no end of its range has: its row stays as it was, and it moves the Model in each."""
        self.numbers(n9=(LITE,), n12=ORDER)
        self.types(1)
        self.start(LITE, 9, auto=False)
        self.assign(1, 0)
        rows, want = self.rows(), [self.move(1, 0, x)[0] for x in (0.0, .5, 1.0)]
        self.assertEqual(want[0::2], [1, 128])
        for pid in (L16, L14, PEDAL):
            at = self.move(1, 0, .5)[0]
            sent = self.listen()
            self.rig.quiet(self.at["vk_step"], 1)
            self.rig.flush()
            for _ in range(4):
                for s in ("vk_late", "vk_erun"):
                    self.rig.quiet(self.at[s])
                    self.rig.flush()
            self.assertEqual((self.f.blocks(), self.f.values()[0], self.rows()), ({1: pid}, at, rows))
            self.assertLessEqual(set(sent), {at})
            self.assertEqual([self.move(1, 0, x)[0] for x in (0.0, .5, 1.0)], want)


    def test_the_model_in_snapshots(self):
        """Snapshot 1 on a number without the type, 2 on one that has it: each keeps its own at the step and at every recall."""
        self.numbers(n9=(LITE,), n12=ORDER)
        self.types(1)
        self.start(LITE, 9, auto=False)
        recall = lambda n: (self.assertEqual(self.rig.quiet(self.T.SNAPSHOT, self.T.SNAPSHOTS, n), 0), self.rig.flush())
        recall(0)
        self.assign(0x13, 0)
        row = next(k for k in range(64) if self.f.read(V.ROWS + 0x48 * k, 0x45)[0x44] != 0x40)
        recall(1)
        self.rig.quiet(SNAP_PUT, self.T.SNAPSHOTS, row, 2 | 12 << 8, 0)
        recall(0)
        self.assertEqual(self.f.values()[0], 9)
        for pid in (L16, L14, PEDAL):
            sent = self.listen()
            self.rig.quiet(self.at["vk_step"], 1)
            self.rig.flush()
            for _ in range(4):
                for s in ("vk_late", "vk_erun"):
                    self.rig.quiet(self.at[s])
                    self.rig.flush()
            self.assertEqual((self.f.blocks(), self.f.values()[0]), ({1: pid}, 9))
            self.assertEqual(set(sent), {9})
            for n, want in ((1, 12), (0, 9), (1, 12), (0, 9)):
                recall(n)
                self.assertEqual((self.f.blocks(), self.f.values()[0]), ({1: pid}, want))
            self.assertEqual(set(sent), {9, 12})


if __name__ == "__main__":
    unittest.main()
