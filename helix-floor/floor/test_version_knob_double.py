"""The Version knob's place (version_knob.s vk_dkey; Global Settings > Unbound "Version Knob / Place"), in unicorn. Double
Press: knob 1 on a NAM block's first page is the Version knob until the next double press, its label "Model/Version" with
the one it is bold (TestLabel: the stock's own label widget, paint and glyphs), and page 2 is the stock's. The stock's key listener,
turn listener and panel tick, the module behind their hook words, test_auto_knob's stand-ins for the store, the preset's
marks and the type change; the wait ends by the panel's own tick alone. What only the real Floor shows: how the panel
reports a press and the counts a press makes, and how the swap looks.

    HX_FLOOR_HXF=stock.hxf python -m pytest test_version_knob_double.py
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "auto")]
import settings  # noqa: E402
import test_auto_knob as A  # noqa: E402
import test_auto_version as AV  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_knob3 as k3  # noqa: E402
import test_version_knob_v7 as v7  # noqa: E402
import version_knob as VK  # noqa: E402
from test_auto_knob import A2_FULL, FULL, L14, L16, LITE, PEDAL  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R10,
                               UC_ARM_REG_SP)

PANEL = tvk.PANEL
DOUBLE_WORD = settings.RECORDS + settings.RECORD * 63 + settings.VALUE      # pack word 63, bit 3
TICK_LISTENER = 0x280B1854              # the panel's class 3 listener, as the stock registers it at every show
TICK = 1000                             # 10 ms (the 10 us timer)
COUNT = A.COUNT                         # the stock's gathered counts of a whole-number knob
SHOW = 0x280B1740                       # the panel's (?, 1 show / 0 hide, panel)
SHOW_CALLS = (0x2809285C, 0x280D6BBC, 0x2808A060, 0x2809290C, 0x2808C1A4, 0x2808C248, 0x2814BABC, 0x280CDA90)
NAMES, ALL = AV.NAMES, AV.ALL
BOTH = b"Model/Version\n"                # knob 1's label with the setting on Double Press; the line feed: the stock's small font


class FloorD(AV.FloorV):
    """Block 5 on its first page, at number 9; lock / vlock: the two locks' settings (0: start unlocked)."""
    def __init__(self, pid=LITE, number=9, auto=False, on=1, lock=0, vlock=0, **kw):
        self.shown = []
        super().__init__(number, pid, auto=auto, lock=lock, vlock=vlock, **kw)
        self.double(on)
        self.panel()
        self.draw(0, pid)

    def _stub(self, u, addr, *rest):
        if addr == v7.ASSIGN:
            self.calls.append(("assign",))
            if struct.unpack("<I", u.mem_read(u.reg_read(UC_ARM_REG_SP) + 4, 4))[0] >= 8:       # an empty slot's: refused
                u.reg_write(UC_ARM_REG_R0, 0xFFFFFFFF)
                u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
                return
        super()._stub(u, addr, *rest)

    def double(self, on):
        self.u.mem_write(DOUBLE_WORD, struct.pack("<I", settings.PACK_WORD | on << 3))

    def draw(self, knob, pid, page=0, **kw):
        """-> (label, text, slider): the label the draw sets after the slider."""
        self.u.mem_write(tvk.NAMEBUF, b"Model".ljust(28, b"\0"))
        text, slider = super().draw(knob, pid, page=page, **kw)
        self.shown = (bytes(self.u.mem_read(tvk.NAMEBUF, 28)).split(b"\0")[0], text, slider)
        return self.shown

    def shows(self, **kw):
        return self.draw(0, self.blocks[5], **kw)[:2]

    def role(self):
        return "Model" if self.shows()[1] == b"12" else "Version"

    def tick(self, n=1):
        """The panel's tick, n times 10 ms: -> the calls."""
        out = []
        for _ in range(n):
            self.now += TICK
            self.u.mem_write(tvk.EVENT, struct.pack("<II", 3, 0))
            self.call(self.word(TICK_LISTENER) & ~1, tvk.EVENT, PANEL)
            out += self.calls
        return out

    def press1(self, held=3, after=3):
        """A short press of knob 1, held and followed by ticks -> the calls of its release."""
        self.press()
        self.tick(held)
        calls = list(self.release())
        self.tick(after)
        return calls

    def double_press(self):
        self.press1()
        self.press1()

    def lock_of(self):
        return self.state(), self.vstate()

    def arms(self):
        return bytes(self.u.mem_read(PANEL + 0x80, 16))

    def version(self, **kw):
        """On the Version, unlocked."""
        self.double_press()
        assert self.role() == "Version"
        return self

    def twist(self, delta=4, draws=3):
        """Knob 1, a twist of its own after a rest -> (the version, on Auto)."""
        self.tick(160)
        self.unaligned = False
        self.turn(0, delta)
        assert not self.unaligned, "the stack at the stock calls"
        self.did = list(self.calls)
        for _ in range(draws):
            self.draw(0, self.blocks[5])
        return self.blocks[5], self.marks.get(5) == self.blocks[5]

    def show(self, on):
        """The stock's show / hide of the panel, its own redraw through vk_redraw; the drawing itself not run."""
        u, hooks = self.u, []

        def out(u, *_):
            u.reg_write(UC_ARM_REG_R0, 0)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

        def rest(u, *_):                                    # (after vk_redraw's push.w {r4-r11, lr})
            self.calls.append(("drawn", self.byte(PANEL)))
            sp = u.reg_read(UC_ARM_REG_SP)
            u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp + 32, 4))[0])
            u.reg_write(UC_ARM_REG_SP, sp + 36)
        for a in SHOW_CALLS:
            hooks.append(u.hook_add(UC_HOOK_CODE, out, begin=a, end=a))
        hooks.append(u.hook_add(UC_HOOK_CODE, rest, begin=VK.REDRAW + 4, end=VK.REDRAW + 4))
        self.real.add(VK.REDRAW)
        self.call(SHOW, 0, on, PANEL)
        self.real.discard(VK.REDRAW)
        for h in hooks:
            u.hook_del(h)
        return list(self.calls)


NEED = unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
EVENTS = ("adjust", "assign", "change", "reset", "page", "redraw")


def kinds(calls):
    return [c[0] for c in calls if c[0] in EVENTS]


@NEED
class TestSetting(unittest.TestCase):
    def test_its_place(self):
        p = settings.registry("version_knob.place")
        self.assertEqual((p.word, p.lsb, p.width, p.vid, p.slot), (63, 3, 1, 0xF1, 4))
        s = settings.declared()["version_knob.place"]
        self.assertEqual((s.label, s.choices, s.default), (("Version Knob", "Place"), ("Second Page", "Double Press"), 0))

    def test_off_is_the_default(self):
        for word in (0, settings.PACK_WORD, 0xFFFFFFFF):    # (no pack yet, a pack without it, another build's junk)
            f = FloorD()
            f.u.mem_write(DOUBLE_WORD, struct.pack("<I", word))
            self.assertEqual(kinds(f.press1()), ["redraw"])
            self.assertEqual(f.state(), "locked")


@NEED
class TestOff(unittest.TestCase):
    """The setting Off: every press at once, as before; hold, press-and-turn and the tick as the stock."""
    def test_each_press_at_once(self):
        f = FloorD(on=0)
        seen = []
        for _ in range(4):
            f.press()
            self.assertEqual(kinds(f.release()), ["redraw"])
            seen.append(f.state())
            self.assertEqual(f.role(), "Model")
        self.assertEqual(seen, ["locked", "unlocked"] * 2)
        self.assertEqual(f.tick(50), [], "nothing left to do")

    def test_hold_press_and_turn_and_tick_as_the_stock(self):
        def run(f):
            out = []
            for what in ("press", "hold", "release", "press", 1, 1, 1, 1, "release", 4, "tick"):
                if what == "tick":
                    f.u.mem_write(PANEL + 0x9C, struct.pack("<I", 2))
                    for _ in range(4):
                        f.call(f.word(TICK_LISTENER) & ~1, tvk.EVENT, PANEL)
                        out.append((list(f.calls), f.word(PANEL + 0x9C)))
                    continue
                c = f.turn(0, what) if isinstance(what, int) else getattr(f, what)()
                out.append((what, [x for x in c if x[0] in EVENTS], bytes(f.u.mem_read(PANEL + 0x80, 16))))
            return out
        f, stock = FloorD(on=0), FloorD(hooked=False)
        self.assertEqual(run(f), run(stock))


@NEED
class TestDouble(unittest.TestCase):
    def test_both_ways_on_every_nam_type(self):
        for pid in (FULL, LITE, L16, L14, PEDAL):
            f = FloorD(pid)
            self.assertEqual(f.shows(), (BOTH, b"12"))
            f.double_press()
            self.assertEqual(f.shows(), (BOTH, NAMES[pid]), pid)
            self.assertEqual(f.lock_of(), (None, None), "no lock touched")
            f.double_press()
            self.assertEqual(f.shows(), (BOTH, b"12"), pid)
            self.assertEqual(f.lock_of(), (None, None))
            self.assertEqual(f.tick(60), [], "nothing left over")
            self.assertEqual(f.blocks[5], pid)

    def test_the_second_release_draws_it(self):
        f = FloorD()
        self.assertEqual(kinds(f.press1()), [], "the first press waits")
        self.assertEqual(kinds(f.press1()), ["redraw"])

    def test_text_slider_and_colour_as_page_2(self):
        for auto in (False, True):
            for pid in (FULL, LITE, L16, L14, PEDAL):
                f = FloorD(pid, auto=auto).version()
                label, text, slider = f.draw(0, pid)
                seen = [c for c in f.calls if c[0] in ("cat", "colour", "skind")]
                g = FloorD(pid, auto=auto, on=0)
                g.panel(page=1)
                self.assertEqual((label, text, slider), (BOTH,) + k3.drawn(g.slot())[:2], (pid, auto))
                self.assertEqual([c[:2] for c in seen], [("cat", 0), ("colour", 0), ("skind", 0)])
                self.assertEqual((seen[1][2], seen[2][2]), (0xC0105, 0))
                f.panel()
                self.assertEqual(f.draw(0, pid, window=VK.TEXT8), (label, text, slider), "a Model per snapshot")
                for k in range(1, 6):
                    self.assertEqual(f.draw(k, pid)[:2], (b"Model", b"12"), f"knob {k + 1}")

    def test_the_gap(self):
        """The second press counts from the first's release to its own going down; then it may take its time."""
        for gap, want in ((1, "Version"), (15, "Version"), (28, "Version"), (33, "Model")):
            f = FloorD()
            f.press1(after=gap)
            f.press1(held=60)
            f.tick(60)
            self.assertEqual(f.role(), want, gap)

    def test_three_and_four_presses(self):
        f = FloorD()
        for _ in range(3):
            f.press1()
        f.tick(40)
        self.assertEqual((f.role(), f.lock_of()), ("Version", (None, "locked")), "a double press, then a single one")
        f = FloorD()
        for _ in range(4):
            f.press1()
        f.tick(40)
        self.assertEqual((f.role(), f.lock_of()), ("Model", (None, None)))

    def test_other_blocks_knobs_and_pages_as_the_stock(self):
        for pid, page, knob in ((tvk.AMP, 0, 0), (tvk.IR, 0, 0), (LITE, 1, 0), (LITE, 0, 1), (LITE, 0, 5)):
            out = []
            for f in (FloorD(), tvk.Floor(hooked=False)):
                f.select(5, 0, pid)
                f.panel(page=page)
                seen = []
                for _ in range(2):
                    f.press(knob)
                    seen.append([c for c in f.release(knob) if c[0] in EVENTS + ("default",)])
                    f.now += TICK
                out.append(seen)
            self.assertEqual(out[0], out[1], (pid, page, knob))
            self.assertTrue(out[0][0])

    def test_a_second_model_is_stock(self):
        f = FloorD()
        f.select(5, 1, LITE)
        self.assertNotEqual(kinds(f.press1()), [])

    def test_second_page_keeps_its_version_knob(self):
        f = FloorD(on=0)
        f.panel(page=1)
        self.assertEqual(k3.drawn(f.slot())[2], b"Version")
        f.short_press(2)
        self.assertEqual(f.vstate(), "locked", "at once, as ever")
        f.short_press(2)
        f.now += 200_000
        f.turn(2, 4)
        self.assertEqual(f.blocks[5], L16)

    def test_the_stock_has_no_double_press_there(self):
        """Two presses on the stock: twice the single one; the listener knows press, release and hold only."""
        f = tvk.Floor(hooked=False)
        f.panel()
        f.press()
        one = list(f.release())
        f.press()
        self.assertEqual(f.release(), one)
        for value in (3, 4, 6, 7):
            self.assertEqual(f.key(12, value), [])


@NEED
class TestSingle(unittest.TestCase):
    def test_after_the_wait_without_any_input(self):
        for role in ("Model", "Version"):
            f = FloorD()
            if role == "Version":
                f.version()
            f.press1(after=0)
            self.assertEqual(f.tick(29), [], "waiting")
            self.assertEqual(f.lock_of(), (None, None))
            self.assertEqual(kinds(f.tick(2)), ["redraw"])
            want = ("locked", None) if role == "Model" else (None, "locked")
            self.assertEqual(f.lock_of(), want, role)
            self.assertEqual((f.role(), f.tick(40)), (role, []))
            f.press1(after=40)
            self.assertEqual(f.lock_of(), tuple(w and "unlocked" for w in want))

    def test_the_stacks_alignment(self):
        f = FloorD(vlock=1)
        f.unaligned = False
        f.press1(after=40)
        f.double_press()
        self.assertFalse(f.unaligned)
        f.press1(after=0)
        f.unaligned = False
        f.turn(0, 4)
        self.assertFalse(f.unaligned)

    def test_the_timer_wraps(self):
        f = FloorD()
        f.now = (1 << 32) - 1500
        f.press1(held=1, after=10)
        self.assertEqual(f.state(), None)
        f.tick(25)
        self.assertEqual(f.state(), "locked")

    def test_the_stocks_tick_goes_on(self):
        f = FloorD()
        f.u.mem_write(PANEL + 0x9C, struct.pack("<I", 50))
        f.press1(held=1, after=34)
        self.assertEqual(f.word(PANEL + 0x9C), 15, "35 ticks")


@NEED
class TestTurns(unittest.TestCase):
    def test_a_turn_in_the_wait_ends_it(self):
        f = FloorD(lock=1)                                  # locked: the press unlocks, then the turn turns
        f.press1()
        calls = f.turn(0, 4)
        self.assertEqual(kinds(calls), ["redraw", "adjust"], "in the order done")
        self.assertEqual([c[4] for c in calls if c[0] == "adjust"], [4])
        self.assertEqual(f.state(), "unlocked")
        f.press1()
        f.press1(after=40)
        self.assertEqual(f.role(), "Version", "the press after it is a first one again")
        f = FloorD()                                        # unlocked: the press locks, and the turn finds it locked
        f.press1()
        self.assertEqual(kinds(f.turn(0, 8)), ["redraw"])
        self.assertEqual((f.state(), f.tick(40)), ("locked", []))

    def test_a_turn_in_the_wait_on_the_version(self):
        f = FloorD(vlock=1).version()
        f.tick(160)
        f.press1()
        f.turn(0, 4)
        self.assertEqual((f.vstate(), f.blocks[5]), ("unlocked", L16))
        f.tick(160)
        f.press1()
        f.turn(0, 4)
        self.assertEqual((f.vstate(), f.blocks[5]), ("locked", L16))

    def test_small_turns_do_not_spoil_it(self):
        """Less than the 4 counts of one number, either way and back; and the stock's two events while it is down."""
        for turns in ((1,), (3,), (-3,), (1, 1, 1), (2, -3, 2), (1, -1) * 5):
            f = FloorD()
            f.press1()
            for d in turns:
                self.assertEqual(f.turn(0, d), [], turns)
            f.press()
            f.turn(0, 1)
            f.turn(0, -1)
            f.release()
            self.assertEqual((f.role(), f.lock_of()), ("Version", (None, None)), turns)
            self.assertEqual(f.word(COUNT), 0, "the press's own counts go")

    def test_small_turns_are_not_lost(self):
        """Gathered to 4 they end the wait, all of them; fewer count with the next turn."""
        f = FloorD(lock=1)
        f.press1()
        self.assertEqual([kinds(f.turn(0, d)) for d in (1, 2)], [[], []])
        self.assertEqual([c[4] for c in f.turn(0, 2) if c[0] == "adjust"], [5])
        f = FloorD(lock=1)
        f.press1()
        f.turn(0, 3)
        f.tick(40)
        self.assertEqual((f.state(), f.word(COUNT)), ("unlocked", 3))
        f = FloorD()                                        # locked by that press: as a turn on a locked knob
        f.press1()
        f.turn(0, 3)
        f.tick(40)
        self.assertEqual((f.state(), f.word(COUNT)), ("locked", 0))
        f = FloorD(vlock=1).version()
        f.tick(160)
        f.press1()
        f.turn(0, 3)
        f.tick(31)
        self.assertEqual((f.vstate(), f.blocks[5]), ("unlocked", LITE))
        f.turn(0, 1)
        self.assertEqual(f.blocks[5], L16, "3 and 1")

    def test_press_then_hold(self):
        for role in ("Model", "Version"):
            f = FloorD()
            if role == "Version":
                f.version()
            f.press1()
            f.press()
            self.assertEqual(kinds(f.tick(60)), [], "down: not decided yet")
            self.assertEqual(kinds(f.hold()), ["page"], "the stock's Controller Assign")
            f.tick(1)
            f.release()
            self.assertEqual(f.lock_of(), ("locked", None) if role == "Model" else (None, "locked"), "the first press")
            self.assertEqual((f.role(), f.tick(60)), (role, []))

    def test_hold_alone(self):
        for role in ("Model", "Version"):
            f = FloorD()
            if role == "Version":
                f.version()
            f.press()
            f.tick(100)
            self.assertEqual(kinds(f.hold()), ["page"])
            f.release()
            self.assertEqual((f.tick(60), f.lock_of(), f.role()), ([], (None, None), role))

    def test_press_and_turn(self):
        f = FloorD()
        f.press()
        seen = [kinds(f.turn(0, 1)) for _ in range(4)]
        self.assertEqual(seen, [[], [], ["assign", "adjust", "redraw"], ["adjust"]], "the stock's")
        f.release()
        self.assertEqual((f.tick(40), f.lock_of(), f.role()), ([], (None, None), "Model"))

    def test_press_then_press_and_turn(self):
        """The first press is a single one and comes first: it unlocks the Model, which the press-and-turn then assigns."""
        f = FloorD(lock=1)
        f.press1()
        f.press()
        seen = [kinds(f.turn(0, 1)) for _ in range(3)]
        self.assertEqual(seen, [[], [], ["redraw", "assign", "adjust", "redraw"]])
        f.release()
        self.assertEqual((f.tick(40), f.state()), ([], "unlocked"))

    def test_press_and_turn_on_the_version_does_nothing(self):
        """As knob 3 on page 2: nothing until the release, however far it turns."""
        f = FloorD().version()
        f.tick(160)
        f.press()
        seen = [kinds(f.turn(0, 4)) for _ in range(6)]
        self.assertEqual(seen, [[], [], ["redraw"], [], [], []], "(the stock listener's own redraw)")
        f.release()
        self.assertEqual((f.tick(40), f.blocks[5], f.lock_of()), ([], LITE, (None, None)))
        self.assertEqual(f.twist(), (L16, False))


@NEED
class TestVersion(unittest.TestCase):
    def test_every_position(self):
        f = FloorD(auto=True).version()
        self.assertEqual(f.shows(), (BOTH, b"Auto: A2 Lite"))
        way = [(FULL, False), (LITE, False), (L16, False), (L14, False), (PEDAL, False)]
        seen = []
        for _ in range(6):
            seen.append(f.twist())
            self.assertEqual(f.shows(), (BOTH, NAMES[seen[-1][0]]))
        self.assertEqual(seen, way + way[-1:])
        self.assertEqual([f.twist(-4) for _ in range(6)], way[-2::-1] + [(LITE, True), (LITE, True)])
        self.assertEqual((f.shows(), f.params[5][0]), ((BOTH, b"Auto: A2 Lite"), (2, 9)))

    def test_the_same_as_knob_3(self):
        """Every version, both ways, with and without room for A2 Full: the same calls, marks and notice as page 2's knob."""
        for pid in (FULL, LITE, L16, L14, PEDAL):
            for auto in (False, True):
                for delta in (4, -4):
                    for full in (set(), {FULL}):
                        out = []
                        for knob in (0, 2):
                            f = FloorD(pid, auto=auto, rows=[v7.EXP_BASS], on=int(not knob))
                            if not knob:
                                f.version()
                            f.panel(page=knob // 2)
                            f.full_at = full
                            f.now += 200_000
                            f.turn(knob, delta)
                            out.append((list(f.calls), f.blocks[5], f.marks, f.notice(), f.params[5]))
                        self.assertEqual(out[0], out[1], (pid, auto, delta, full))

    def test_auto_alone_is_told(self):
        """Auto on or off with the version as it is, by knob 1: told to the editor service once, after the mark."""
        for pid, largest, store in ((FULL, A2_FULL, AV.ALL), (LITE, A.A2_LITE, {9: (1, 0x1E)}), (L16, A.LITE_16, {9: (1, 0x14)}),
                                    (L14, A.LITE_14, {9: (1, 0x18)}), (PEDAL, A.LITE_14, {9: (2, 0)})):
            f = FloorD(pid, auto=True, largest=largest, store=store).version()
            f.full_at = {LITE} - {pid}                      # (no room for the A2 Lite between: stepped past)
            told = []
            self.assertEqual(f.told, told, "two presses tell nothing")
            for delta, auto in ((4, False), (-4, True), (4, False)):
                self.assertEqual(f.twist(delta), (pid, auto))
                told.append((A.SWITCH_TOLD, pid if auto else None))
                self.assertEqual(f.told, told, (pid, delta))

    def test_one_twist_one_step(self):
        f = FloorD().version()
        f.tick(160)
        for _ in range(6):
            f.turn(0, 4)
            f.tick(2)
        self.assertEqual(f.blocks[5], L16)

    def test_locked_nothing(self):
        f = FloorD(vlock=1, auto=True).version()
        for d in (4, -4):
            self.assertEqual(f.twist(d), (LITE, True))
            self.assertEqual(kinds(f.did), [])

    def test_the_locks_are_apart(self):
        f = FloorD()
        f.press1(after=40)                                  # the Model locked
        f.double_press()
        self.assertEqual(f.twist(), (L16, False), "the Version is not")
        f.double_press()
        self.assertEqual((f.role(), f.state()), ("Model", "locked"))
        self.assertEqual(kinds(f.turn(0, 8)), [])

    def test_the_assignments_are_kept(self):
        rows = [v7.EXP_BASS, (0x13, 4, 5, 0), (10, 0, 5, 2, v7.F012, v7.F084)]
        f = FloorD(rows=rows, snaps={1: [9, 9, 4, 9, 7, 9, 9, 9]}, number=9).version()
        links = f.links()
        for d, want in ((4, L16), (4, L14), (-4, L16), (-4, LITE), (-4, FULL)):
            self.assertEqual(f.twist(d)[0], want)
            self.assertEqual((f.records(0), f.links()), ([9, 9, 4, 9, 7, 9, 9, 9], links))
            self.assertEqual(f.role(), "Version", "the step's own reselect ends nothing")
        f = FloorD(FULL, rows=rows, snaps={1: [9, 9, 4, 9, 7, 9, 9, 9]}).version()
        self.assertEqual(f.twist(-4), (LITE, True), "and to Auto")
        self.assertEqual((f.records(0), f.links()), ([9, 9, 4, 9, 7, 9, 9, 9], links))

    def test_a_bypassed_block(self):
        f = FloorD().version()
        f.bypassed = 1
        self.assertEqual(f.twist()[0], L16)
        self.assertEqual(f.byte(f.base + f.syms["vk_byp"]), 1, "made bypassed")

    def test_no_room(self):
        """A2 Full refused (a Full there is on path 1, or no DSP for it): the notice, the knob as it was."""
        f = FloorD().version()
        f.full_at = {FULL}
        f.twist(-4)
        self.assertEqual((f.blocks[5], f.notice()), (LITE, "Not enough DSP for A2 Full"))
        self.assertEqual(f.role(), "Version")

    def test_from_a_full(self):
        f = FloorD(FULL, largest=A2_FULL).version()
        self.assertEqual([f.twist()[0], f.twist(-4)[0]], [LITE, FULL])
        self.assertEqual(f.twist(-4), (FULL, True))

    def test_the_knobs_stay_after_the_type_change(self):
        """The reset the type change posts, seen on the first page: a step's (its knobs stay on screen)."""
        for knob, stay in (("Version", 1), ("Model", 0)):
            f = FloorD()
            if knob == "Version":
                f.version()
                f.twist(draws=0)
                self.assertEqual(f.byte(f.base + f.syms["vk_pg"]), 1, "the first page marked")
            f.msg(0x0A)
            self.assertEqual(f.page(), 0)
            f.calls = []
            slots = [f.slot(s, nohide=20) for s in (0, 2, 5)] if not stay else None
            if slots:
                self.assertEqual(slots, [[("visible", s, 0)] for s in (0, 2, 5)])
            else:
                self.assertEqual(f.byte(f.base + f.syms["vk_pg"] + 28), 2)


@NEED
class TestEnds(unittest.TestCase):
    """Back to the Model: another block, another preset, Home left. In the wait: the press goes with its block's locks, or
    takes effect."""
    def test_a_selection_ends_it(self):
        for what in ("another block", "the same again", "a preset"):
            for waiting in (False, True):
                f = FloorD().version()
                f.tick(40)
                if waiting:
                    f.press1()
                if what == "another block":
                    f.select(7, 0, L16)
                    f.call(VK.SEL_STORE, 7, 0)
                    f.select(5, 0, LITE)
                if what == "a preset":
                    f.u.mem_write(tvk.PRESET_IDX, struct.pack("<I", 77))
                f.call(VK.SEL_STORE, 5, 0)
                self.assertEqual(f.role(), "Model", (what, waiting))
                self.assertEqual((f.tick(40), f.lock_of()), ([], (None, None)), "the locks start again: no late press")

    def test_another_page_keeps_it(self):
        f = FloorD().version()
        f.u.mem_write(PANEL + 0x62, b"\1")
        f.draw(0, LITE, page=1)
        self.assertEqual(f.shown[0], b"Model", "page 2's knob 1 is Ch Vol's own")
        self.assertEqual(f.role(), "Version")

    def test_a_page_turned_in_the_wait(self):
        for role in ("Model", "Version"):
            f = FloorD()
            if role == "Version":
                f.version()
            f.press1()
            f.u.mem_write(PANEL + 0x62, b"\1")
            f.tick(40)
            self.assertEqual(f.lock_of(), ("locked", None) if role == "Model" else (None, "locked"))

    def test_home_left(self):
        for waiting in (False, True):
            f = FloorD().version()
            f.tick(40)
            if waiting:
                f.press1()
            f.show(0)
            self.assertEqual(f.byte(PANEL), 0)
            self.assertIn(("drawn", 0), f.show(1), "the stock draws a panel before it says it is shown")
            self.assertEqual(f.byte(PANEL), 1)
            self.assertEqual(f.lock_of(), (None, "locked" if waiting else None), "the press takes effect")
            self.assertEqual(f.role(), "Model")
            self.assertEqual(f.word(PANEL + 0x44), f.word(TICK_LISTENER), "the tick's listener, registered anew")
            self.assertEqual(f.tick(40), [])

    def test_the_action_menu_keeps_it(self):
        f = FloorD().version()
        f.panel(kind=1)
        self.assertEqual(f.draw(0, LITE, kind=1)[0], b"Model")
        self.assertEqual(f.role(), "Version")

    def test_the_type_changed_to_no_nam(self):
        f = FloorD().version()
        f.blocks[5] = tvk.AMP
        self.assertEqual(f.shows(), (b"Model", b"12"))
        self.assertIn("adjust", kinds(f.turn(0, 1)))


@NEED
class TestPage2(unittest.TestCase):
    """Double Press: knob 3 on page 2 is the empty slot the stock has there. Second Page: the Version knob."""
    def run_all(self, f):
        out = []
        f.panel(page=1)
        for hide in (0, 20):
            out.append(f.slot(nohide=hide))
        f.u.mem_write(PANEL + 0x9C, bytes(4))
        for what in (4, -4, "press", "release", "press", 1, 1, 1, 1, 4, "release", "press", "hold", "release", 8):
            c = tvk.Floor.turn(f, 2, what) if isinstance(what, int) else getattr(f, what)(2)
            out.append((what, list(c), f.arms(), bytes(f.u.mem_read(PANEL, 0xA0)), f.blocks[5]))
            f.now += 200_000
        return out

    def test_double_press_is_the_stock(self):
        for pid in (FULL, LITE, L16, L14, PEDAL):
            for vlock in (0, 1):
                f, stock = FloorD(pid, vlock=vlock), FloorD(pid, hooked=False)
                self.assertEqual(self.run_all(f), self.run_all(stock), (pid, vlock))
                self.assertEqual((f.vstate(), f.vpad()), (None, 0))

    def test_second_page_is_the_knob(self):
        f = FloorD(on=0, vlock=1)
        f.panel(page=1)
        self.assertEqual(k3.drawn(f.slot()), (b"A2 Lite", 0x3ECCCCCD, b"Version"))
        self.assertEqual(f.vpad(), 1)
        f.short_press(2)
        f.now += 200_000
        f.turn(2, 4)
        self.assertEqual((f.vstate(), f.blocks[5]), ("unlocked", L16))

    def test_after_a_step_by_knob_1(self):
        """Page 2 while the stock counts after the type change: Ch Vol and Polarity as ever, the third slot hidden."""
        f = FloorD().version()
        f.twist(draws=0)
        f.panel(page=1)
        f.draw(0, L16, page=1)
        f.msg(0x0A)
        self.assertEqual(f.page(), 1)
        self.assertEqual([f.slot(s, nohide=20) for s in (0, 1, 2)], [[], [], [("visible", 2, 0)]])

    def test_changed_while_the_panel_is_up(self):
        """Set by a program on USB: the panel is drawn again, once; page 2's knob comes and goes with its padlock."""
        for page in (0, 1):
            f = FloorD(on=0, vlock=1)
            f.panel(page=page)
            f.tick(3)
            for on in (1, 0):
                f.double(on)
                self.assertEqual(kinds(f.tick(5)), ["redraw"], (page, on))
                if page:
                    shown = f.slot()
                    self.assertEqual(shown == [("visible", 2, 0)], bool(on))
                    self.assertEqual(f.vpad(), 1 - on)
        f = FloorD().version()
        f.tick(3)
        for on in (0, 1):
            f.double(on)
            f.tick(3)
        self.assertEqual(f.role(), "Model", "the Model again")

    def test_changed_in_the_settings_menu(self):
        f = FloorD(on=0)
        f.tick(3)
        f.show(0)
        f.double(1)
        f.show(1)
        self.assertEqual(kinds(f.tick(5)), [], "the show drew it")


FONTS, FONT_SIZE = 0x2971B950, 0x604                # the glyph tables the firmware reads at boot, by font
FONT_RECORDS = {0: 718, 1: 719, 3: 720}             # their records in the stock's picture store (0 a value's, 3 a label's)
NAME_TEXT, VALUE_TEXT, SLIDER = 0x280CD804, 0x280CDE30, 0x280CD8C4
GLYPH_OPEN = 0x2808AF14                             # a picture opened (its number, out the object, out its size)
OPENED, READ = 0x20005A00, 0x20000180               # the rig's picture object and its read routine (object, to, bytes)
TEXT_COLOUR, CATEGORY, AMP_CATEGORY = 0x280CDE4C, 0x280F827C, 11
VALUES = 0x281B8F60 + 0x30 * 3                      # the knobs' value widgets, 0x30 apart: +0 the text, +0x1c its colour
SHOTS = os.environ.get("LABEL_SHOTS")               # a folder: a PNG of each state


class Screen(FloorD):
    """FloorD with the stock's own label, value and slider widgets, their paint and its glyphs, in two frame buffers."""
    NAMES0 = (None, b"Input", b"Bass", b"Mid", b"Treble", b"Presence")

    def __init__(self, *a, **kw):
        import stage_main as sm
        import test_version_knob_notice as tn
        super().__init__(*a, **kw)
        self.tn, u = tn, self.u
        data, _ = sm.pa.load_l6ia_from_any(tvk.STOCK_HXF)
        e8, self.e9 = (bytes(sm.pa.get_entry_swapped(data, n)) for n in (8, 9))
        for n, rec in FONT_RECORDS.items():
            r = struct.unpack_from("<12I", e8, struct.unpack_from("<I", e8, 0x14)[0] + 48 * rec)
            u.mem_write(FONTS + FONT_SIZE * n, struct.pack("<I", r[5]) + e8[r[11]:r[11] + 12 * 128])
        for at in tn.QUIET:
            u.mem_write(at, bytes.fromhex("00207047"))
        u.mem_write(tvk.PRESENT_OLD, b"\x70\x47\x70\x47")
        u.mem_write(self.base + self.syms["vk_pnext"], struct.pack("<I", tvk.PRESENT_OLD | 1))
        for at, v in ((tvk.SCREEN0, 1), (tvk.STATE60, 0)):
            u.mem_write(at, struct.pack("<I", v))
        u.hook_add(UC_HOOK_CODE, self._open, begin=GLYPH_OPEN, end=GLYPH_OPEN)
        u.hook_add(UC_HOOK_CODE, self._read, begin=READ, end=READ)
        self.real |= {NAME_TEXT, VALUE_TEXT, SLIDER}
        self.widgets = True
        self.call(tn.INIT)
        self.page1()
        self.frames()

    def _widget(self, u, addr, size, _):
        if getattr(self, "widgets", False):
            return                                          # the stock's own
        super()._widget(u, addr, size, _)

    def _back(self):
        self.u.reg_write(UC_ARM_REG_R0, 0)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def _open(self, u, *_):
        """A picture: an object whose first routine reads its next bytes, as the stock's glyph drawing takes them."""
        self.at = struct.unpack_from("<2I", self.e9, struct.unpack_from("<I", self.e9, 12)[0] + 8 * u.reg_read(UC_ARM_REG_R0))[1]
        u.mem_write(OPENED, struct.pack("<2I", OPENED + 4, READ | 1))
        u.mem_write(u.reg_read(UC_ARM_REG_R1), struct.pack("<I", OPENED))
        self._back()

    def _read(self, u, *_):
        n = u.reg_read(UC_ARM_REG_R2)
        u.mem_write(u.reg_read(UC_ARM_REG_R1), self.e9[self.at:self.at + n])
        self.at += n
        self._back()

    def draw(self, knob, pid, page=0, **kw):
        if not getattr(self, "widgets", False):
            return super().draw(knob, pid, page=page, **kw)
        self.u.mem_write(tvk.NAMEBUF, b"Model".ljust(28, b"\0"))
        u = self.u
        for reg, v in ((UC_ARM_REG_R0, knob), (UC_ARM_REG_R1, 1)):
            u.reg_write(reg, v)
        self.call(0x280CDE7C, knob, 1)
        self.call(CATEGORY, AMP_CATEGORY, 0x20005900)       # a parameter's own colour, white with a controller
        self.call(TEXT_COLOUR, knob, 0xFFFFFF if kw.get("text", b"")[:1] == b"[" else self.word(0x20005900 + 0x1C))
        window, text = kw.get("window", VK.TEXT7), kw.get("text", b"12")
        u.mem_write(tvk.TEXT, text + b"\0")
        u.mem_write(tvk.DESC, bytes(0x34))
        u.mem_write(tvk.DESC + 1, struct.pack("<I", pid))
        u.mem_write(tvk.DESC + 0xC, bytes([AMP_CATEGORY]))
        u.mem_write(tvk.STACK + 0xB0, struct.pack("<I", 0x3E800000))
        for reg, v in ((UC_ARM_REG_R4, knob), (UC_ARM_REG_R5, tvk.DESC), (UC_ARM_REG_R10, tvk.NAMEBUF),
                       (UC_ARM_REG_R7, tvk.TEXT), (UC_ARM_REG_R8, tvk.TEXT), (UC_ARM_REG_SP, tvk.STACK)):
            u.reg_write(reg, v)
        u.emu_start(window | 1, 0x280AD378, count=200_000)
        assert u.reg_read(UC_ARM_REG_PC) == 0x280AD378
        at = self.word(VALUES + 0x30 * knob)                # as the widget has it
        self.shown = (bytes(u.mem_read(tvk.NAMEBUF, 28)).split(b"\0")[0], bytes(u.mem_read(at, 32)).split(b"\0")[0], 0)
        return self.shown

    def label(self, knob, s):
        self.u.mem_write(0x20005800, s + b"\0")
        self.call(NAME_TEXT, knob, 0x20005800)

    def page1(self, pid=None, names=NAMES0, hide=False):
        """The page draw: every knob, its label as the knob draw leaves it. hide: after the full redraw's hide of them all."""
        for k in range(6):
            if hide:
                self.call(0x280CDE7C, k, 0)
            self.draw(k, pid or self.blocks[5])
            self.label(k, names[k] or self.shown[0])

    def page2(self):
        self.u.mem_write(PANEL + 0x62, b"\1")
        for k, s in ((0, b"Ch Vol"), (1, b"Polarity")):
            self.draw(k, self.blocks[5], page=1)
            self.label(k, s)
        for k in range(2, 6):
            self.call(0x280CDE7C, k, 0)

    def paint(self, fb):
        """The paint task's work on one frame: the widgets that changed, then vk_frame in front of the present."""
        self.call(self.tn.PAINT, fb, fb, count=50_000_000)
        self.present(fb)

    def present(self, fb):
        if self.hooked:
            self.call(self.base + self.syms["vk_frame"], fb)

    def frames(self):
        """One frame after the other, the finished one copied into the other as the render task does."""
        for here, other in ((tvk.FB0, tvk.FB1), (tvk.FB1, tvk.FB0)):
            self.paint(here)
            self.u.mem_write(other, bytes(self.u.mem_read(here, 0xBB800)))

    def rows(self, fb, x0=0, x1=170, y0=438, y1=476):
        return [struct.unpack(f"<{x1 - x0}H", self.u.mem_read(fb + 2 * (y * 800 + x0), 2 * (x1 - x0))) for y in range(y0, y1)]

    def padlock(self, fb):
        """How many whole padlocks are in the frame's label row by knob 1."""
        rows = self.rows(fb)
        want = [[0x7FFF if b >> (8 - c // 2) & 1 else 0 for c in range(18)] for b in VK.PAD for _ in (0, 1)]
        return sum(all(list(rows[y + j][x:x + 18]) == want[j] for j in range(20))
                   for y in range(len(rows) - 19) for x in range(100, 152) if rows[y + 8][x] == 0x7FFF)

    def lit(self, fb, x0, x1):
        return sum(p != 0 for r in self.rows(fb, x0, x1) for p in r)

    def shot(self, name, fb=None):
        if SHOTS:
            from PIL import Image
            fb = fb or tvk.FB0
            im = Image.new("RGB", (400, 92))
            for y, r in enumerate(self.rows(fb, 0, 400, 388, 480)):
                for x, p in enumerate(r):
                    im.putpixel((x, y), tuple((p >> s & 31) * 255 // 31 for s in (10, 5, 0)))
            im.resize((1200, 276), Image.LANCZOS).save(os.path.join(SHOTS, f"label_emu_{name}.png"))


def plain_label():
    """The stock's "Model/Version" in its small font, 128 x 23 at (1, 446), as painted in white."""
    f = Screen(on=0)
    f.label(0, BOTH)
    f.call(f.tn.PAINT, tvk.FB0, tvk.FB0, count=50_000_000)
    return [list(r) for r in f.rows(tvk.FB0, 0, 131, 446, 469)]


def styled(plain, role):
    """plain with role's word bold (each letter twice, 1 px apart) in white, the rest in grey (125, 130, 140)."""
    out = []
    for r in plain:
        level = [p & 31 for p in r]
        row = []
        for x in range(131):
            word = "Model" if x <= 51 else "Version" if x >= 62 else None
            if word == role:
                side = x - 1 if role == "Model" else x + 1
                v = max(level[x], level[side] if 0 < side < 129 else 0)
                row.append(v << 10 | v << 5 | v)
            else:
                v = level[x]
                row.append((v >> 1) << 10 | (v + 1 >> 1) << 5 | v * 9 >> 4)
        out.append(row)
    return out


@NEED
class TestLabel(unittest.TestCase):
    """Knob 1's label and its padlock in both frame buffers, painted by the stock."""
    @classmethod
    def setUpClass(cls):
        cls.plain = plain_label()
        cls.want = {r: styled(cls.plain, r) for r in ("Model", "Version")}

    def word(self, f, fb):
        """Which word the frame shows bold: the whole label as it should be, or "?"."""
        rows = [list(r) for r in f.rows(fb, 0, 131, 446, 469)]
        for role, want in self.want.items():
            if rows == want:
                return role
        return "?"

    def seen(self, f):
        out = []
        for fb in (tvk.FB0, tvk.FB1):
            n = f.padlock(fb)
            self.assertLessEqual(n, 1)
            if not n:
                self.assertEqual(f.lit(fb, 130, 170), 0, "a part of a padlock")
            out.append((self.word(f, fb), n))
        return out

    def test_the_stocks_own_label_is_known(self):
        """The rig's "Model" has the pixels version_knob.SIG took from a Floor's frame."""
        f = Screen(on=0)
        px = [f.rows(tvk.FB0, x, x + 1, y, y + 1)[0][0] for x, y in VK.SIG]
        self.assertEqual(px, [0x7FFF] * 8 + [0] * 4)
        self.assertEqual(f.padlock(tvk.FB0), 0)

    def test_second_page_is_as_ever(self):
        """Label "Model", its padlock at its place."""
        f = Screen(on=0, lock=1)
        for fb in (tvk.FB0, tvk.FB1):
            self.assertEqual([bytes(f.u.mem_read(fb + 2 * ((VK.PAD_Y + y) * 800 + VK.PAD_X), 36)) for y in range(20)], tvk.pad_rows())
            self.assertEqual(f.lit(fb, 121, 170), 0)
        f.shot("second_page_locked")

    def test_both_roles_locked_and_not(self):
        for lock in (0, 1):
            f = Screen(lock=lock, vlock=lock)
            for role in ("Model", "Version", "Model"):
                self.assertEqual(self.seen(f), [(role, lock)] * 2)
                f.shot(f"{role.lower()}_{'locked' if lock else 'unlocked'}")
                f.frames()
                self.assertEqual(self.seen(f), [(role, lock)] * 2, "painted again: the same")
                f.double_press()
                f.page1()
                f.frames()

    def test_every_nam_type(self):
        for pid in (FULL, LITE, L16, L14, PEDAL):
            f = Screen(pid, lock=1, vlock=1)
            self.assertEqual(self.seen(f), [("Model", 1)] * 2, pid)
            for fb in (tvk.FB0, tvk.FB1):
                self.assertEqual(f.lit(fb, VK.PAD3_X + 18, 174), 0, "clear of knob 2's Input")
                self.assertEqual(f.lit(fb, 129, VK.PAD3_X), 0)

    def test_no_blink_over_a_double_press(self):
        """At every moment each buffer has one padlock (the lock of what it shows) and a whole label."""
        for lock, vlock in ((1, 1), (1, 0), (0, 1), (0, 0)):
            f = Screen(lock=lock, vlock=vlock)
            pads = {"Model": lock, "Version": vlock}
            for a, b in (("Model", "Version"), ("Version", "Model")):
                old, new = (a, pads[a]), (b, pads[b])

                def step(what, want):
                    self.assertEqual(self.seen(f), want, (lock, vlock, a, what))
                step("before", [old] * 2)
                f.press()
                step("down", [old] * 2)
                self.assertEqual(kinds(f.release()), [], "the first press draws nothing")
                for _ in range(3):
                    f.tick()
                    f.paint(tvk.FB0)
                    f.paint(tvk.FB1)
                    step("the wait", [old] * 2)
                f.press()
                step("down again", [old] * 2)
                self.assertEqual(kinds(f.release()), ["redraw"])
                step("the second release", [old] * 2)
                f.present(tvk.FB0)
                f.present(tvk.FB1)
                step("shown again before the label is drawn", [old] * 2)
                f.page1()
                step("the label set, not painted", [old] * 2)
                f.present(tvk.FB1)
                step("and the other frame shown", [old] * 2)
                f.paint(tvk.FB0)
                step("one buffer has it", [new, old])
                f.present(tvk.FB1)
                step("the other shown once more", [new, old])
                f.u.mem_write(tvk.FB1, bytes(f.u.mem_read(tvk.FB0, 0xBB800)))
                f.present(tvk.FB1)
                step("both", [new] * 2)
                f.tick(40)
                f.frames()
                step("after", [new] * 2)

    def test_the_swaps_redraw_hides_nothing(self):
        """The redraw with 1 hides every knob before it draws them, and a frame may be shown between."""
        f = Screen(lock=1, vlock=1)
        f.press1()
        f.press()
        seen = []
        h = f.u.hook_add(UC_HOOK_CODE, lambda u, *_: seen.append(u.reg_read(UC_ARM_REG_R1)), begin=VK.REDRAW, end=VK.REDRAW)
        f.release()
        f.u.hook_del(h)
        self.assertEqual(seen, [0])

    def test_the_flags_never_drop_while_a_knob_is_drawn(self):
        """The paint task may come between any two stores of the knob draw: a locked knob's flag is never 0 on the way."""
        for role in ("Model", "Version"):
            f = Screen(lock=1, vlock=1)
            if role == "Version":
                f.version()
                f.page1()
                f.frames()
            at = [f.base + f.syms["vk_padon"], f.base + f.syms["vk_dp"] + 3]
            writes = []
            h = [f.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, acc, a, n, v, *_: writes.append((a, v)), begin=a, end=a) for a in at]
            mine = at[role == "Version"]
            f.draw(0, LITE)
            for x in h:
                f.u.hook_del(x)
            self.assertTrue([v for a, v in writes if a == mine])
            self.assertNotIn(0, [v for a, v in writes if a == mine], role)

    def test_a_single_press_adds_and_removes_it(self):
        for role in ("Model", "Version"):
            f = Screen()
            if role == "Version":
                f.version()
                f.page1()
                f.frames()
            for want in (1, 0, 1):
                f.press1(after=20)
                self.assertEqual(self.seen(f), [(role, 1 - want)] * 2, "waiting")
                f.tick(15)
                self.assertEqual(self.seen(f), [(role, want)] * 2, "both buffers at once")
                f.page1()
                f.frames()
                self.assertEqual(self.seen(f), [(role, want)] * 2)

    def leave(self, f, how):
        if how == "page 2":
            f.page2()
        elif how == "another block":
            f.select(6, 0, tvk.AMP)
            f.call(VK.SEL_STORE, 6, 0)
            f.page1(tvk.AMP, (b"Drive", b"Presence Cut", b"Bass", b"Mid", b"Treble", b"Master"))
        elif how == "a block with one wide label":
            f.select(6, 0, tvk.AMP)
            f.call(VK.SEL_STORE, 6, 0)
            f.page1(tvk.AMP, (b"Compression", b"Input", b"Bass", b"Mid", b"Treble", b"Master"))
        elif how == "the Action menu":
            f.u.mem_write(tvk.STATE60, b"\1")
            f.u.mem_write(PANEL + 0x60, b"\1")
            for k in range(6):
                f.call(0x280CDE7C, k, 0)
        elif how == "the panel hidden":
            f.u.mem_write(PANEL, b"\0")
            for k in range(6):
                f.call(0x280CDE7C, k, 0)

    def test_nothing_is_left_behind(self):
        """A swap, and at once something else: with the label painted in no frame, in one, in both. The same frames as from a
        Floor that never had the label there."""
        for how in ("page 2", "another block", "a block with one wide label", "the Action menu", "the panel hidden"):
            for role in ("Model", "Version"):
                for painted in (0, 1, 2):
                    out = []
                    for locked in (1, 0):
                        f = Screen(lock=locked, vlock=locked)
                        if role == "Version":
                            f.double_press()
                            f.page1()
                            f.frames()
                        f.double_press()
                        if painted:
                            f.page1()
                            f.paint(tvk.FB0)
                        if painted == 2:
                            f.paint(tvk.FB1)
                            f.u.mem_write(tvk.FB1, bytes(f.u.mem_read(tvk.FB0, 0xBB800)))
                        self.leave(f, how)
                        f.frames()
                        out += [f.rows(tvk.FB0, 0, 400), f.rows(tvk.FB1, 0, 400)]
                    self.assertEqual(out[0], out[1], (how, role, painted))
                    self.assertEqual(out[:2], out[2:], (how, role, painted, "a padlock"))
                    g = Screen(on=0)
                    for fb in (tvk.FB0, tvk.FB1):
                        g.u.mem_write(fb, bytes(0xBB800))
                    for k in range(6):
                        g.call(0x280CDE7C, k, 0)
                    g.frames()
                    self.leave(g, how)
                    g.frames()
                    self.assertEqual(out[0], g.rows(tvk.FB0, 0, 400), (how, role, painted, "a label"))
            f.shot("left_" + how.replace(" ", "_"))

    def test_a_label_over_a_part_of_the_padlock(self):
        """Another block at once, its knob 2's label ending the padlock's place anywhere: no column of it stays."""
        starts = set()
        for on in (1, 0):                                   # (Second Page: knob 1's own label over the one beside "Model")
            for n in range(3, 11):
                for end in (b"", b"i", b"l."):
                    out = []
                    for locked in (1, 0):
                        f = Screen(lock=locked, on=on)
                        f.select(6, 0, tvk.AMP)
                        f.call(VK.SEL_STORE, 6, 0)
                        names = [b"Gain", b"Bass", b"Mid", b"Treble", b"Master", b"Level"]
                        names[on] = b"o" * (n // 2) + b"s" * (n - n // 2) + end
                        f.page1(tvk.AMP, names)
                        f.frames()
                        out.append([f.rows(fb, 0, 400) for fb in (tvk.FB0, tvk.FB1)])
                    self.assertEqual(out[0], out[1], (on, names[on]))
                    if on:
                        starts.add(f.word(f.word(0x281B8ACC + 0x30 * 4 + 0x2C) + 0x18))
        self.assertGreater(len([x for x in starts if VK.PAD3_X < x < VK.PAD3_X + 18]), 2, sorted(starts))

    def test_a_label_wider_than_its_knob_is_the_stocks(self):
        """Its first letter starts left of the screen: the same pixels without our module, and with either place."""
        names = (b"Compression", b"Input", b"Bass", b"Mid", b"Treble", b"Master")
        out = []
        for kw in (dict(hooked=False), dict(on=0, lock=1), dict(on=1, lock=1, vlock=1)):
            f = Screen(**kw)
            f.select(6, 0, tvk.AMP)
            f.call(VK.SEL_STORE, 6, 0)
            f.page1(tvk.AMP, names)
            f.frames()
            out.append([f.rows(fb, 0, 800) for fb in (tvk.FB0, tvk.FB1)])
        self.assertEqual(out[1], out[0])
        self.assertEqual(out[2], out[0])

    def test_the_value_keeps_its_colour(self):
        """The category's, in both roles, as the stock gives it: in the widget and in the frame."""
        f = Screen(lock=1, vlock=1)
        g = Screen(hooked=False)
        self.assertEqual(f.word(VALUES + 0x1C), 0xFF0000, "the stock's Amp")
        for role in ("Model", "Version", "Model"):
            self.assertEqual(f.role(), role)
            self.assertEqual(f.word(VALUES + 0x1C), g.word(VALUES + 0x1C), role)
            inks = {p for r in f.rows(tvk.FB0, 0, 130, 394, 420) for p in r}
            self.assertEqual(max(inks), 0x7C00, role)
            f.double_press()
            f.page1()
            f.frames()

    def test_an_assigned_model(self):
        """A controller on it: the stock writes the value in brackets and white; the label is as without one."""
        f = Screen(lock=1)
        f.draw(0, LITE, text=b"[12]")
        f.label(0, f.shown[0])
        f.frames()
        self.assertEqual(self.seen(f), [("Model", 1)] * 2)
        f.shot("model_assigned")

    def test_a_grey_label_is_left_alone(self):
        """Not the stock's for a NAM block: a label it drew in grey keeps its look, its padlock is the knob's lock."""
        f = Screen(lock=1)
        f.call(0x280CD88C, 0, 0x888888)
        f.label(0, BOTH)
        f.frames()
        rows = [list(r) for r in f.rows(tvk.FB0, 0, 131, 446, 469)]
        self.assertEqual(rows, [[p & 0x4631 for p in r] for r in self.plain])
        self.assertEqual(f.padlock(tvk.FB0), 1)


@unittest.skipUnless(tvk.HAVE and os.path.isfile(A.IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestImage(AV.Image):
    """A built image, the stock's own model core and the preset's own marks: knob 1's events from the panel's listeners."""
    clock = 0

    def setUp(self):
        super().setUp()
        self.f.store({9: (0, 0x1E)})
        TestImage.clock += 1 << 24                          # (one Floor for all: its timer goes on)
        self.now = TestImage.clock
        h = self.f.mu.hook_add(UC_HOOK_CODE, self._timer, begin=0x28156C78, end=0x28156C78)
        self.addCleanup(self.f.mu.hook_del, h)
        self.addCleanup(self.rig.put, DOUBLE_WORD, self.word(DOUBLE_WORD))
        self.addCleanup(self.f.mu.mem_write, self.at["vk_dp"], bytes(20))
        self.rig.put(DOUBLE_WORD, settings.PACK_WORD | 1 << 3)

    def _timer(self, u, *_):
        u.reg_write(UC_ARM_REG_R0, self.now & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def send(self, listener, cls, code, value):
        at = self.T.SCRATCH + 0x100
        self.f.mu.mem_write(at, struct.pack("<BBHi", cls, code, 0, value))
        self.rig.quiet(listener & ~1, at, PANEL)
        self.rig.flush()
        self.draw()

    def press(self, *then):
        for value in (1,) + (then or (2,)):
            self.send(0x280AFFFC, 1, 12, value)
            self.now += 4 * TICK

    def tick(self, n):
        for _ in range(n):
            self.now += TICK
            self.send(self.word(TICK_LISTENER), 3, 0, 0)

    def twist(self, delta=4):
        self.now += 200_000
        self.send(0x280AE6D8, 2, 0, delta)
        v = self.f.values()
        self.assertEqual(v[1:], self.N.KNOBS[1:])
        return self.f.blocks()[1], v[0], self.auto()

    def begin(self, pid, number, **kw):
        self.start(pid, number, **kw)
        sel = self.f.read(VK.SEL_WORD, 8)                   # the Version lock open too
        self.f.mu.mem_write(self.at["vk_vb"], bytes([1, 0, sel[4], 0]) + sel[:4])
        self.f.mu.mem_write(self.at["vk_dp"], bytes(20))

    def test_the_whole_way(self):
        self.begin(LITE, 9, auto=False)
        self.press()
        self.press()
        way = [(p, 9, False) for p in (L16, L14, PEDAL)]
        self.assertEqual([self.twist() for _ in range(3)], way)
        self.assertEqual([self.twist(-4) for _ in range(5)], way[1::-1] + [(LITE, 9, False), (FULL, 9, False), (LITE, 9, True)])
        self.press()
        self.press()
        self.assertEqual(self.f.read(self.at["vk_dp"] + 1, 1), b"\0")
        self.f.store({9: (0, 0x1E), 10: (0, 0x1E)})
        self.assertEqual(self.twist(), (LITE, 10, True), "the Model knob again")

    def test_a_single_press_by_the_tick(self):
        self.begin(LITE, 9, auto=False)
        self.press()
        self.tick(20)
        self.assertEqual(self.f.read(self.at["vk_state"], 1), b"\0")
        self.tick(8)
        self.assertEqual(self.f.read(self.at["vk_state"], 1), b"\1", "locked")
        self.assertEqual(self.twist(), (LITE, 9, False))

    def test_a_full_on_path_1(self):
        """Path 2 free: the Full on path 1, and back; taken: the firmware refuses it, past it to Auto."""
        self.begin(LITE, 9, auto=False)
        self.press()
        self.press()
        self.assertEqual(self.twist(-4), (FULL, 9, False))
        self.assertEqual(self.twist(), (LITE, 9, False))
        self.begin(LITE, 9, auto=False, beside=True)
        self.press()
        self.press()
        self.assertEqual(self.twist(-4), (LITE, 9, True))

    def test_every_type_by_knob_1(self):
        """Double Press with "Version Knob / Types" on All: the number stays on a type its capture has not, and knob 1 as the
        Model knob again goes on to the next capture that has it."""
        self.rig.put(DOUBLE_WORD, settings.PACK_WORD | 1 << 3 | 1 << 4)
        self.f.store({9: (3, 1 << 1), 12: (0, 0x1E)})       # 9: an A2 Lite alone
        self.begin(LITE, 9, auto=False)
        self.press()
        self.press()
        self.assertEqual([self.twist() for _ in range(3)], [(p, 9, False) for p in (L16, L14, PEDAL)])
        self.assertEqual([self.twist(-4) for _ in range(2)], [(L14, 9, False), (L16, 9, False)])
        self.press()
        self.press()
        self.assertEqual(self.twist(), (L16, 12, False))

    def test_a_bypassed_block_stays_bypassed(self):
        self.begin(LITE, 9, auto=False)
        self.assertEqual(self.rig.quiet(self.T.BYPASS, 0, 1, 1), 0)
        self.rig.flush()
        was = self.f.record(1)[15]
        self.press()
        self.press()
        self.assertEqual(self.twist()[0], L16)
        self.assertEqual((was, self.f.record(1)[15]), (0, 0), "0 bypassed, 1 on")


@unittest.skipUnless(tvk.HAVE and os.path.isfile(A.IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestControllers(unittest.TestCase):
    """test_auto_version's controller table, the stock's own: a version change by knob 1's turn event keeps every entry."""
    setUp, rows, assign, SET = (getattr(AV.TestControllers, n) for n in ("setUp", "rows", "assign", "SET"))

    def test_every_controller_over_every_version(self):
        f, mu, rig = self.f, self.f.mu, self.rig
        at = {k: f.knob + v for k, v in f.knob_syms.items()}
        for a in self.SET:
            self.assign(*a)
        rows = self.rows()
        self.assertEqual(len(rows), len(self.SET))
        clock = [1 << 24]

        def timer(u, *_):
            u.reg_write(UC_ARM_REG_R0, clock[0])
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        self.addCleanup(mu.hook_del, mu.hook_add(UC_HOOK_CODE, timer, begin=0x28156C78, end=0x28156C78))
        self.addCleanup(mu.mem_write, at["vk_dp"], bytes(20))
        self.addCleanup(mu.mem_write, at["vk_on4"], f.read(at["vk_on4"], 4))
        self.addCleanup(mu.mem_write, at["vk_fld4"], f.read(at["vk_fld4"], 6))
        mu.mem_write(at["vk_on4"], struct.pack("<I", DOUBLE_WORD))
        mu.mem_write(at["vk_fld4"], bytes((3, 1, 0, 0, 1, 0)))
        mu.mem_write(DOUBLE_WORD, struct.pack("<I", settings.PACK_WORD | 1 << 3))
        mu.mem_write(PANEL, b"\1")
        mu.mem_write(PANEL + 0x60, bytes(3))
        mu.mem_write(PANEL + 0x80, bytes(0x10))
        self.addCleanup(mu.mem_write, VK.SEL_WORD, f.read(VK.SEL_WORD, 8))
        rig.quiet(0x281043EC, 1, 0)                         # block 1 selected
        rig.flush()
        sel = f.read(VK.SEL_WORD, 8)
        for rec in ("vk_dp", "vk_vb"):                      # the Version knob, unlocked
            mu.mem_write(at[rec], bytes([1, rec == "vk_dp", sel[4], 0]) + sel[:4])
        for delta, pid in ((4, L16), (4, L14), (4, PEDAL), (-4, L14), (-4, L16), (-4, LITE), (-4, FULL), (4, LITE)):
            clock[0] += 200_000
            mu.mem_write(self.T.SCRATCH + 0x100, struct.pack("<BBHi", 2, 0, 0, delta))
            rig.quiet(0x280AE6D8, self.T.SCRATCH + 0x100, PANEL)
            rig.flush()
            self.assertEqual(f.blocks()[1], pid)
            for _ in range(4):
                for name in ("vk_late", "vk_erun"):
                    rig.quiet(at[name])
                    rig.flush()
            self.assertEqual(self.rows(), rows, pid)
            self.assertEqual(f.values(), self.knobs)


if __name__ == "__main__":
    unittest.main()
