"""Auto as the first position of the Version knob, and the controllers kept over a type change (version_knob.s vk_step,
vk_slot, vk_esave), in unicorn.

TestKnob, TestText, TestFirstPage: the module over the stock's program with test_auto_knob's stand-ins. TestWidth: the texts
with the stock's own measure and font. TestImage, TestControllers: a built image with the stock's own model core; the
second with the stock's own controller table, its assignment, its send and its move of a parameter by a controller.

    HX_FLOOR_HXF=stock.hxf [AMPLIST_BROWSE_HXF=image.hxf] python -m pytest test_auto_version.py
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "auto")]
import test_auto_knob as A  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_knob3 as k3  # noqa: E402
import test_version_knob_v7 as v7  # noqa: E402
import version_knob as VK  # noqa: E402
from test_auto_knob import (A2_FULL, A2_LITE, EDITOR_NOTICE, FULL, IMAGE, L14, L16, LITE, LITE_14, LITE_16, PEDAL,  # noqa: E402
                            SWITCH_TOLD)
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_SP)

ALL = {n: (0, 0x1E) for n in range(1, 10)}                  # every version of every number
CORE_POST = 0x2808F708                                      # the app's queue for the core's notices
NAMES = {FULL: b"A2 Full", LITE: b"A2 Lite", L16: b"Lite 16", L14: b"Lite 14", PEDAL: b"Pedal"}


def flt(w):
    return round(struct.unpack("<f", struct.pack("<I", w))[0], 3)


class FloorV(A.FloorA, k3.FloorP):
    """The Version knob unlocked on page 2 of block 5, at a number, fixed or on Auto."""
    def __init__(self, number=9, pid=LITE, auto=True, rows=(), snaps=None, vlock=0, **kw):
        kw.setdefault("store", ALL)
        super().__init__(rows, snaps, vlock=vlock, **kw)
        if A.largest_at() == k3.VLOCK_WORD:                 # (two fields of one word: both)
            w = A.largest_word(kw.get("largest", A2_LITE)) ^ (vlock ^ VK.VLOCK.default) << k3.VPLACE.lsb
            self.u.mem_write(k3.VLOCK_WORD, struct.pack("<I", w))
        self.select(5, 0, pid)
        self.params[5][0] = (2, number)
        self.store_at(pid)
        self.panel(page=1)
        self.u.mem_write(tvk.PANEL + 0x63, b"\2")
        self.marks[5] = pid if auto else None

    def store_at(self, pid):
        self.call(VK.SEL_STORE, 5, 0)

    def knob(self, delta, draws=3):
        """One twist of knob 3 -> (the version, on Auto)."""
        self.unaligned = False
        self.turn(2, delta)
        assert not self.unaligned, "the stack at the step's stock calls"
        self.did = list(self.calls)
        for _ in range(draws):
            self.draw(0, self.blocks[5], page=1)
        return self.blocks[5], self.marks.get(5) == self.blocks[5]

    def changes(self):
        return [c for c in self.did if c[0] == "change"]

    def shows(self):
        t, s, label = k3.drawn(self.slot())
        assert label == b"Version"
        return t, flt(s)

    def notice(self):
        if self.word(tvk.MSG_TICKS):
            return bytes(self.u.mem_read(self.word(tvk.MSG_TEXT), 64)).split(b"\0")[0].decode()


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestKnob(unittest.TestCase):
    def test_every_position_right_and_left(self):
        f = FloorV()
        way = [(FULL, False), (LITE, False), (L16, False), (L14, False), (PEDAL, False)]
        self.assertEqual([f.knob(1) for _ in range(6)], way + way[-1:])
        self.assertEqual([f.knob(-1) for _ in range(6)], way[-2::-1] + [(LITE, True), (LITE, True)])
        self.assertEqual(f.params[5][0], (2, 9))

    def test_auto_takes_the_largest_allowed(self):
        for largest, want in ((A2_FULL, FULL), (A2_LITE, LITE), (LITE_16, L16), (LITE_14, L14)):
            f = FloorV(pid=FULL, auto=False, largest=largest)
            self.assertEqual(f.knob(-1), (want, True))
            self.assertEqual(len(f.changes()), int(want != FULL))

    def test_the_version_it_has_is_only_marked(self):
        f = FloorV(pid=FULL, auto=False, largest=A2_FULL)
        self.assertEqual(f.knob(-1), (FULL, True))
        self.assertEqual((f.changes(), f.marked), ([], [(5, FULL)]))
        self.assertEqual(f.knob(1), (FULL, False))
        self.assertEqual((f.changes(), f.marked), ([], [(5, FULL), (5,)]))

    def test_the_end_on_auto(self):
        f = FloorV()
        self.assertEqual(f.knob(-1), (LITE, True))
        self.assertEqual((f.changes(), f.marked), ([], []))

    def test_auto_is_not_there_when_nothing_is_allowed(self):
        """A Full alone with Largest A2 Lite."""
        f = FloorV(2, FULL, auto=False, store=A.STORE)
        self.assertEqual(f.knob(-1), (FULL, False))
        self.assertEqual((f.changes(), f.marked), ([], []))

    def test_the_snapshots_rule(self):
        """The Model per snapshot, snapshot 3 at number 4 (an A2 Lite alone): Auto takes the A2 Lite under Largest A2 Full."""
        rows = [(0x13, 4, 5, 0)]
        f = FloorV(9, LITE, auto=False, rows=rows, snaps={0: [9, 9, 4, 9, 9, 9, 9, 9]}, store=A.STORE, largest=A2_FULL)
        self.assertEqual(f.knob(-1), (LITE, True))
        self.assertEqual(f.records(0), [9, 9, 4, 9, 9, 9, 9, 9])

    def test_the_records_over_autos_type_change(self):
        rows = [v7.EXP_BASS, (0x13, 4, 5, 0)]
        f = FloorV(9, FULL, auto=False, rows=rows, snaps={1: [9, 9, 4, 9, 7, 9, 9, 9]})
        links = f.links()
        self.assertEqual(f.knob(-1), (LITE, True))
        self.assertEqual((f.records(0), f.links()), ([9, 9, 4, 9, 7, 9, 9, 9], links))

    def test_no_room_from_auto(self):
        """A2 Full does not fit: the step from Auto goes past it, and the notice says so."""
        f = FloorV()
        f.full_at = {FULL}
        self.assertEqual(f.knob(1), (LITE, False))
        self.assertEqual(f.notice(), "Not enough DSP for A2 Full")
        f = FloorV(pid=L16, largest=LITE_16)
        f.full_at = {FULL}
        self.assertEqual(f.knob(1), (LITE, False))
        self.assertEqual(f.notice(), "Not enough DSP for A2 Full")

    def test_no_room_on_the_way_to_auto(self):
        f = FloorV(auto=False)
        f.full_at = {FULL}
        self.assertEqual(f.knob(-1), (LITE, True))
        self.assertEqual(f.notice(), "Not enough DSP for A2 Full")
        f = FloorV(pid=LITE, auto=False, store={9: (1, 0)}, largest=LITE_16)
        f.full_at = {FULL}
        self.assertEqual(f.knob(-1), (LITE, False), "nothing allowed: no Auto")

    def test_no_room_to_the_right_stays_as_without_auto(self):
        f = FloorV(pid=LITE, auto=False)
        f.full_at = {L16}
        self.assertEqual(f.knob(1), (LITE, False))
        self.assertEqual(f.notice(), "Not enough DSP for Lite 16")

    def test_a_mark_of_another_type_does_not_count(self):
        f = FloorV(auto=False)
        f.marks[5] = PEDAL
        self.assertEqual(f.shows(), (b"A2 Lite", 0.4))
        self.assertEqual(f.knob(1), (L16, False))

    def test_locked_nothing(self):
        for auto in (True, False):
            f = FloorV(auto=auto, vlock=1)
            for d in (1, -1):
                self.assertEqual(f.knob(d), (LITE, auto))
            self.assertEqual(f.marked, [])

    def test_while_a_change_is_pending(self):
        f = FloorV(pid=FULL, auto=False, rows=[v7.EXP_BASS], drop=True)
        f.later = True
        f.knob(-1, draws=0)
        marked = list(f.marked)
        for d in (-1, 1):
            f.knob(d, draws=0)
            self.assertEqual((f.changes(), f.marked), ([], marked))
        f.later = False
        f.finish()
        for _ in range(4):
            f.draw(0, LITE, page=1)
        self.assertEqual(len(f.links()), 1)
        self.assertEqual(f.knob(1), (FULL, False))

    def test_without_the_marks_no_auto(self):
        """A build without the marks: the same calls as a module that never knew them, at both ends."""
        for pid, d, want in ((FULL, -1, FULL), (PEDAL, 1, PEDAL), (LITE, -1, FULL), (LITE, 1, L16)):
            f = FloorV(pid=pid, auto=False, links=False)
            self.assertEqual(f.knob(d)[0], want)
            self.assertEqual((f.marked, len(f.changes())), ([], int(want != pid)))


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestTold(unittest.TestCase):
    """A turn that changes the mark alone is told to the editor service, once, by a notice that nothing on the Floor hears."""
    def floor(self, *a, **kw):
        f = FloorV(*a, **kw)
        self.posted = []
        f.u.hook_add(UC_HOOK_CODE, lambda *_: self.posted.append(1), begin=CORE_POST, end=CORE_POST)
        return f

    def test_once_after_the_mark(self):
        """Either way, in each version."""
        for pid, largest, store in ((FULL, A2_FULL, ALL), (LITE, A2_LITE, {9: (1, 0x1E)}), (L16, LITE_16, {9: (1, 0x14)}),
                                    (L14, LITE_14, {9: (1, 0x18)}), (PEDAL, LITE_14, {9: (2, 0)})):
            for way, auto, after in ((-1, False, pid), (1, True, None)):
                f = self.floor(pid=pid, auto=auto, largest=largest, store=store)
                f.full_at = {LITE} - {pid}                  # (no room for the A2 Lite between: stepped past)
                self.assertEqual(f.knob(way), (pid, not auto))
                self.assertEqual((f.changes() if pid in (FULL, LITE, PEDAL) else [], f.told, self.posted),
                                 ([], [(SWITCH_TOLD, after)], []), (pid, way))

    def test_what_a_program_on_usb_gets(self):
        """The stock's own writer on the module's record: {0x69 the notice: 37, 0x6a its data: {0x46 the switch: 0}}."""
        job, out, got = 0x20001100, 0x20001200, []
        f = self.floor(pid=FULL, auto=False, largest=A2_FULL)
        f.u.hook_add(UC_HOOK_CODE, lambda u, *_: got.append(u.reg_read(UC_ARM_REG_R1)), begin=EDITOR_NOTICE, end=EDITOR_NOTICE)
        f.knob(-1)
        f.u.mem_write(job + 0x20, struct.pack("<I", out))

        def answer(r):
            def _(u, *a):
                u.reg_write(UC_ARM_REG_R0, r)
                u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
            return _
        f.u.hook_add(UC_HOOK_CODE, answer(job), begin=0x280EB4C0, end=0x280EB4C0)       # a free job; its way to USB
        f.u.hook_add(UC_HOOK_CODE, answer(0), begin=0x280EB478, end=0x280EB478)
        self.assertEqual(f.call(0x280EB668, SWITCH_TOLD[0], got[0]), 0)
        self.assertEqual(bytes(f.u.mem_read(out, f.word(job + 12))), bytes.fromhex("8269256a814600"))

    def test_each_turn_its_own(self):
        f = self.floor(pid=FULL, auto=False, largest=A2_FULL)
        for k in range(6):
            f.knob(1 if k % 2 else -1)
            self.assertEqual(f.told, [(SWITCH_TOLD, None if j % 2 else FULL) for j in range(k + 1)])

    def test_not_when_nothing_changed(self):
        f = self.floor()
        f.knob(-1)                                          # on Auto, the knob's end
        self.assertEqual(f.told, [])
        for auto in (True, False):                          # locked
            f = self.floor(auto=auto, vlock=1)
            f.knob(1), f.knob(-1)
            self.assertEqual(f.told, [])
        f = self.floor(2, FULL, auto=False, store=A.STORE)  # no version Auto may take
        f.knob(-1)
        self.assertEqual((f.told, f.marked), ([], []))
        for answer in (0, 2):                               # a preset is coming in; a newer version's section
            for auto, way in ((False, -1), (True, 1)):
                f = self.floor(pid=FULL, auto=auto, largest=A2_FULL)
                f.mark_answer = answer
                f.knob(way)
                self.assertEqual((len(f.marked), f.told), (1, []))

    def test_not_when_the_turn_is_dropped(self):
        f = self.floor(pid=FULL, auto=False, rows=[v7.EXP_BASS], drop=True)
        f.later = True
        f.knob(-1, draws=0)
        for d in (-1, 1, -1):
            f.knob(d, draws=0)
        self.assertEqual(f.told, [])

    def test_another_version_has_the_stocks_own(self):
        """The core tells of it itself."""
        f = self.floor()
        for d in (1, 1, 1, 1, 1, -1, -1, -1, -1):
            f.knob(d)
        self.assertEqual((f.blocks[5], f.told), (FULL, []))
        f.knob(-1)
        self.assertEqual((f.blocks[5], f.marks[5], f.told), (LITE, LITE, []))

    def test_without_the_marks_none(self):
        for pid, d in ((FULL, -1), (PEDAL, 1), (LITE, -1)):
            f = self.floor(pid=pid, auto=False, links=False)
            f.knob(d)
            self.assertEqual(f.told, [])

    def test_the_dsp_message_stays(self):
        """No room for the A2 Full between the A2 Lite and Auto as the A2 Lite: past it, and the message is there."""
        for way, auto, after in ((-1, False, LITE), (1, True, None)):
            f = self.floor(auto=auto)
            f.full_at = {FULL}
            f.knob(way)
            self.assertEqual((f.told, f.notice()), ([(SWITCH_TOLD, after)], "Not enough DSP for A2 Full"))

    def test_the_page_and_the_lock_stay(self):
        f = self.floor(pid=FULL, auto=False, largest=A2_FULL)

        def state():
            return (bytes(f.u.mem_read(f.base + f.syms["vk_pg"], 4)), bytes(f.u.mem_read(f.base + f.syms["vk_vb"], 3)),
                    bytes(f.u.mem_read(tvk.PANEL + 0x60, 3)), f.word(tvk.PANEL + 0x9C))
        f.draw(0, FULL, page=1)
        f.turn(2, 0)                                        # (the lock bound to the selection)
        was = state()
        for d in (-1, 1, -1):
            f.knob(d)
            self.assertEqual((state(), f.changes()), (was, []))
            self.assertEqual([c[0] for c in f.did if c[0] in ("reselect", "reset", "set", "page", "announce", "redraw")], ["redraw"])
        self.assertEqual(len(f.told), 3)                    # (no turn was refused)

    def test_no_deeper_than_the_redraw(self):
        """The call is made where the panel's redraw is called too, which can make the same call itself (0x280ae040)."""
        for auto, way in ((False, -1), (True, 1)):
            f, sp = self.floor(pid=FULL, auto=auto, largest=A2_FULL), []
            f.u.hook_add(UC_HOOK_CODE, lambda u, *_: sp.append(u.reg_read(UC_ARM_REG_SP)), begin=VK.REDRAW, end=VK.REDRAW)
            f.knob(way, draws=0)
            self.assertEqual(len(f.told_sp), 1)
            self.assertGreaterEqual(f.told_sp[0], min(sp))


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestText(unittest.TestCase):
    def test_six_places(self):
        for pid, at in ((FULL, .2), (LITE, .4), (L16, .6), (L14, .8), (PEDAL, 1.0)):
            self.assertEqual(FloorV(pid=pid, auto=False).shows(), (NAMES[pid], at))
            self.assertEqual(FloorV(pid=pid).shows(), (b"Auto: " + NAMES[pid], 0.0))

    def test_without_the_marks_as_before(self):
        for pid, at in ((FULL, 0.0), (LITE, .25), (L16, .5), (L14, .75), (PEDAL, 1.0)):
            self.assertEqual(FloorV(pid=pid, links=False).shows(), (NAMES[pid], at))

    def test_the_same_widget_calls(self):
        """Auto changes the value's text and the slider, nothing else of the slot."""
        def rest(f):
            return [c for c in f.slot() if c[0] not in ("text", "slider")]
        self.assertEqual(rest(FloorV()), rest(FloorV(links=False)))


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestFirstPage(unittest.TestCase):
    """The Model knob's turn on Auto from page 1: the stock's reset after the type change hides no knob."""
    def turned(self, sync=None, auto=True):
        f = FloorV(4, LITE, auto=auto, store=A.STORE, lock=1)
        f.panel(page=0)
        f.draw(0, LITE)
        f.short_press()
        assert f.state() == "unlocked"
        f.sync = sync
        f.turn(0, 4)
        return f

    def shown(self, f, slot):
        """The page draw's call for a slot while the count runs: True when it goes on to draw it."""
        u, got = f.u, []
        u.mem_write(tvk.PANEL + 0x9C, struct.pack("<I", 20))
        u.reg_write(UC_ARM_REG_R1, 0)
        h = u.hook_add(UC_HOOK_CODE, lambda u, *_: (got.append([u.reg_read(r) for r in (UC_ARM_REG_R2, UC_ARM_REG_SP)]), u.emu_stop()),
                       begin=0x280AE094, end=0x280AE094)
        for r, v in ((UC_ARM_REG_R2, slot), (UC_ARM_REG_R4, tvk.PANEL), (UC_ARM_REG_R5, k3.CATDESC), (UC_ARM_REG_R7, 8),
                     (UC_ARM_REG_R9, slot), (UC_ARM_REG_R10, slot), (UC_ARM_REG_SP, k3.FRAME)):
            u.reg_write(r, v)
        f.calls = []
        u.emu_start(k3.SLOT_AT | 1, k3.SLOT_END, count=200_000)
        u.hook_del(h)
        if got:
            self.assertEqual(got, [[slot, k3.FRAME]])
            self.assertEqual(f.calls, [])
        else:
            self.assertEqual(f.calls, [("visible", slot, 0)])
        return bool(got)

    def test_the_knobs_stay(self):
        for sync, code in ((0x0A, None), (0x0F, None), (None, 0x0A), (None, 0x0F)):
            f = self.turned(sync)
            self.assertEqual(f.blocks[5], PEDAL)
            if code:
                f.msg(code)
            self.assertEqual(f.page(), 0)
            self.assertEqual([self.shown(f, s) for s in range(6)], [True] * 6, (sync, code))

    def test_else_the_stocks(self):
        f = self.turned()
        f.now += k3.PG_HOLD
        for _ in range(3):
            f.msg(0x0A)
        self.assertFalse(self.shown(f, 0), "a reset the turn does not owe")
        f = self.turned(0x0A)
        f.panel(page=1)
        self.assertEqual(f.slot(slot=0, nohide=20), [("visible", 0, 0)], "another page")
        f = self.turned(0x0A)
        f.select(6, 0, LITE)
        self.assertFalse(self.shown(f, 0), "another block")
        f = self.turned(auto=False)
        f.msg(0x0A)
        self.assertFalse(self.shown(f, 0), "not on Auto")


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestWidth(unittest.TestCase):
    """The stock's measure of a value text (its setter makes the text's surface that wide) with its own font."""
    MEASURE, FONTS, RECORD, VALUE_FONT, PITCH = 0x2808C4D0, 0x2971B950, 718, 0, 131    # (PITCH: Look A's, the narrower)

    def test_every_text_fits_its_knob(self):
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(os.environ["HX_FLOOR_HXF"])
        e8, f = bytes(sm.pa.get_entry_swapped(data, 8)), tvk.Floor()
        r = struct.unpack_from("<12I", e8, struct.unpack_from("<I", e8, 0x14)[0] + 48 * (self.RECORD + self.VALUE_FONT))
        f.u.mem_write(self.FONTS + 0x604 * self.VALUE_FONT, struct.pack("<I", r[5]) + e8[r[11]:r[11] + 12 * min(r[10], 128)])

        def width(s):
            f.u.mem_write(0x20005800, s + b"\0")
            f.call(self.MEASURE, 0x20005900, 0x20005800, len(s), self.VALUE_FONT)
            return f.word(0x20005900)
        code, syms = VK.load()
        texts = [code[syms["vk_anames"] + 16 * k:][:16].split(b"\0")[0] for k in range(5)]
        self.assertEqual(texts, [b"Auto: " + NAMES[p] for p in VK.PIDS])
        for s in texts:
            self.assertLess(len(s), 16)
            self.assertLessEqual(width(s), width(b"Footswitch 10"), "no wider than the stock's own widest")
            self.assertLess(width(s), self.PITCH - 8)


class Image(unittest.TestCase):
    """test_auto_knob's image and its start; the Version knob's step."""
    setUp, word, start, draw, auto = (getattr(A.TestImage, n) for n in ("setUp", "word", "start", "draw", "auto"))

    def knob(self, way):
        self.rig.quiet(self.at["vk_step"], way & 0xFFFFFFFF)
        self.rig.flush()
        self.draw()
        v = self.f.values()
        self.assertEqual(v[1:], self.N.KNOBS[1:])
        return self.f.blocks()[1], v[0], self.auto()


@unittest.skipUnless(tvk.HAVE and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestImage(Image):
    def test_every_position_right_and_left(self):
        self.f.store({9: (0, 0x1E)})
        self.start(LITE, 9)
        way = [(p, 9, False) for p in (FULL, LITE, L16, L14, PEDAL)]
        self.assertEqual([self.knob(1) for _ in range(6)], way + way[-1:])
        self.assertEqual([self.knob(-1) for _ in range(6)], way[-2::-1] + [(LITE, 9, True)] * 2)
        self.assertEqual(self.f.blocks(), {1: LITE})

    def test_only_the_mark(self):
        """No message to the DSP when Auto has the version already, either way."""
        self.f.store({9: (0, 0x1E)})
        self.start(FULL, 9, A2_FULL, auto=False)
        sent, told, posted = [], [], []
        mu = self.f.mu
        hooks = [mu.hook_add(UC_HOOK_CODE, lambda *_: sent.append(1), begin=self.T.SENT, end=self.T.SENT),
                 mu.hook_add(UC_HOOK_CODE, lambda *_: posted.append(1), begin=CORE_POST, end=CORE_POST),
                 mu.hook_add(UC_HOOK_CODE, lambda u, *_: told.append(A.told(u)[1:]), begin=EDITOR_NOTICE, end=EDITOR_NOTICE)]
        self.assertEqual([self.knob(-1), self.knob(1)], [(FULL, 9, True), (FULL, 9, False)])
        for h in hooks:
            mu.hook_del(h)
        self.assertEqual((sent, told, posted), ([], [SWITCH_TOLD[1:]] * 2, []))    # (the rig's own stand-in took the code)

    def test_path_2_taken(self):
        """The firmware's own refusal of a Full: past it both ways."""
        self.f.store({9: (0, 0x1E)})
        self.start(LITE, 9, LITE_16, auto=False, beside=True)
        self.assertEqual([self.knob(-1), self.knob(1), self.knob(1)], [(L16, 9, True), (LITE, 9, False), (L16, 9, False)])

    def test_the_model_knob_after_it(self):
        """Auto by the Version knob, then the Model knob goes through every type."""
        self.start(LITE, 4, auto=False)
        self.assertEqual(self.knob(-1), (LITE, 4, True))
        self.f.mu.mem_write(self.T.SCRATCH + 0x100, struct.pack("<BBHi", 2, 0, 0, 4))
        self.rig.quiet(self.T.PANEL_KNOB, self.T.SCRATCH + 0x100, VK.PANEL)
        self.rig.flush()
        self.draw()
        self.assertEqual((self.f.blocks(), self.f.values()[0], self.auto()), ({1: PEDAL}, 5, True))

    def test_nothing_allowed(self):
        self.start(FULL, 2, auto=False)
        self.assertEqual(self.knob(-1), (FULL, 2, False))


_TABLE = None
UI, ROWS, ASSIGN, SEND, MOVED = 0x28180750, 0x28180750 + 0x14C, 0x280A8D68, 0x280A8C10, 0x280A7950
LINK, LINK_CARD = 0x282C580C, 0x282C581C                    # the third parameter database, its stream


def table():
    """A Floor of its own whose controller table is the stock's: made by its start, rows assigned, dropped and sent by it."""
    global _TABLE
    if _TABLE:
        return _TABLE
    import test_browse_picker as T
    import test_nam_number as N
    at = T.Picking._at
    T.Picking._at = lambda rig, a, hook: None if a in T.PEDAL_CLEAR else at(rig, a, hook)
    try:
        f = N.Floor()
    finally:
        T.Picking._at = at
    rig, mu = f.rig, f.mu

    def back(u, *_):
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, back, begin=VK.REDRAW, end=VK.REDRAW)
    data, pos, ops = T.entries(N.IMAGE)(4)[rig.quiet(0x281566E8):], [0], T.STUB + 0x40
    mu.mem_write(ops, b"\x70\x47" * 8)                      # the card: read and seek

    def card(u, a, *_):
        r1, r2 = u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2)
        if a == ops:
            u.mem_write(r1, data[pos[0]:pos[0] + r2])
            pos[0] += r2
            u.reg_write(UC_ARM_REG_R0, r2)
        else:
            assert (a, r2) == (ops + 4, 0)
            pos[0] = r1
            u.reg_write(UC_ARM_REG_R0, 0)
    mu.hook_add(UC_HOOK_CODE, card, begin=ops, end=ops + 15)
    for k in range(8):
        rig.put(ops + 0x40 + 4 * k, ops + 2 * k | 1)
    rig.put(LINK_CARD, ops + 0x40)
    assert rig.quiet(0x281567B8, LINK, LINK_CARD) == 0
    f.args = None

    def enter(u, *_):                                       # (the call's four words on the stack)
        if f.args:
            u.mem_write(u.reg_read(UC_ARM_REG_SP), struct.pack("<4I", *f.args))
            f.args = None
    mu.hook_add(UC_HOOK_CODE, enter, begin=ASSIGN, end=ASSIGN)
    _TABLE = f, T
    return _TABLE


@unittest.skipUnless(tvk.HAVE and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestControllers(unittest.TestCase):
    def setUp(self):
        (self.f, self.T), self.rig = table(), table()[0].rig
        import test_nam_number as N
        self.f.store({9: (0, 0x1E)})
        self.assertEqual(self.f.place(LITE, 1, N.KNOBS), 0)
        self.rig.quiet(0x280A9F78, UI)                      # the table empty, as at the start
        self.rig.quiet(self.T.SWITCHES_INIT, self.T.SWITCHES)
        self.knobs = N.KNOBS

    def rows(self):
        """{parameter: (controller, its word, the bounds, the reference byte, the word, the snapshots' flag)}"""
        out = {}
        for k in range(64):
            r = self.f.read(ROWS + 0x48 * k, 0x48)
            if r[0x44] != 0x40:
                self.assertEqual(struct.unpack_from("<I", r, 0x2C)[0], 1)
                out[struct.unpack_from("<I", r, 0x34)[0]] = (r[0x10], struct.unpack_from("<I", r, 0x14)[0], r[0x18:0x28].hex(),
                                                             r[0x38], struct.unpack_from("<I", r, 0x3C)[0], r[0x40])
        return out

    def assign(self, ctl, slot, word=0, lo=None, hi=None, flag=0):
        self.f.args = (0xFFFFFFFE, slot, 0, 0)
        self.assertEqual(self.rig.quiet(ASSIGN, UI, ctl, word, 1), 1)
        self.rig.flush()
        for k in range(64):
            at = ROWS + 0x48 * k
            r = self.f.read(at, 0x48)
            if r[0x44] != 0x40 and struct.unpack_from("<I", r, 0x34)[0] == slot:
                if lo is not None:
                    self.f.mu.mem_write(at + 0x1C, struct.pack("<f", lo))
                    self.f.mu.mem_write(at + 0x24, struct.pack("<f", hi))
                self.f.mu.mem_write(at + 0x40, bytes([flag]))
                self.rig.quiet(SEND, UI, at)
                self.rig.flush()

    def change(self, pid):
        self.assertEqual(self.f.version(pid), 0)
        self.assertEqual(self.f.blocks()[1], pid)
        for _ in range(4):
            for s in ("vk_late", "vk_erun"):
                self.rig.quiet(self.f.knob + self.f.knob_syms[s])
                self.rig.flush()

    def move(self, ctl, word, value):
        """The controller moved (0..1), as its pedal or its message calls it -> the block's parameters."""
        self.rig.quiet(MOVED, UI, ctl, word, struct.unpack("<I", struct.pack("<f", value))[0])
        self.rig.flush()
        return self.f.values()

    SET = ((1, 1, 0, .1, .9), (3, 2, 0, .2, .8), (18, 3, 20, .3, .7, 1), (18, 4, 64, .4, .6), (8, 5), (4, 6))

    def test_every_controller_over_every_version(self):
        for a in self.SET:
            self.assign(*a)
        rows = self.rows()
        self.assertEqual({s: r[:2] for s, r in rows.items()}, {1: (1, 0), 2: (3, 0), 3: (18, 20), 4: (18, 64), 5: (8, 0), 6: (4, 0)})
        self.assertEqual(rows[3][5], 1)
        for pid in (FULL, L16, L14, PEDAL, LITE):
            self.change(pid)
            self.assertEqual(self.rows(), rows, pid)
            self.assertEqual(self.f.values(), self.knobs)

    def test_they_move_their_parameter_afterwards(self):
        """EXP 3, and a CC by its number alone, with their range, in the new version."""
        for a in self.SET[1:4]:
            self.assign(*a)
        moves = (((3, 0, 1.0), 2, .8), ((3, 0, 0.0), 2, .2), ((18, 20, 0.0), 3, .3), ((18, 21, 1.0), 3, .3), ((18, 64, 0.0), 4, .4),
                 ((18, 20, 1.0), 3, .7), ((18, 64, 1.0), 4, .6), ((3, 0, 0.5), 2, .5))
        for pid in (None, L14, FULL, PEDAL):
            if pid:
                self.change(pid)
            want = list(self.f.values())
            for move, slot, value in moves:
                want[slot] = value
                got = list(self.move(*move))
                self.assertEqual([got[0]] + [flt(x) for x in got[1:7]],
                                 [want[0]] + [x if isinstance(x, float) else flt(x) for x in want[1:7]], (pid, move))
            for move in ((3, 0, 0.0), (18, 20, 1.0), (18, 64, 0.0)):    # back where the knobs stood
                self.move(*move)
            self.assertEqual(self.f.values(), self.knobs)

    def test_the_old_mask_dropped_them(self):
        """What this rig shows of the mask before (0x3ffc6)."""
        at = self.f.knob + self.f.knob_syms["vk_emask"]
        self.addCleanup(self.rig.put, at, VK.KEEP_ALL)
        self.assertEqual(struct.unpack("<I", self.f.read(at, 4))[0], VK.KEEP_ALL)
        self.rig.put(at, 0x3FFC6)
        for a in self.SET:
            self.assign(*a)
        self.change(L16)
        self.assertEqual(sorted(self.rows()), [1, 5])


if __name__ == "__main__":
    unittest.main()
