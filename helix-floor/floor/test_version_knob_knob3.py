"""Two knobs, step 2: the Version knob (knob 3 on the second page of a NAM A2 Lite / Lite 16 / Lite 14 block), in the
emulator over the stock 3.80.0 image (HX_FLOOR_HXF): the stock page draw's empty slot, vk_slot's draw, the turn through
vk_vturn (vk_step, stubbed type change), the short press on knob 3 (vk_key3), its lock and its padlock.
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings  # noqa: E402
import version_knob as vk  # noqa: E402
import test_version_knob as tvk  # noqa: E402
from test_version_knob import Floor, kinds, PANEL, BASE, FB0, FB1, SCREEN0, STATE60, PRESENT_OLD  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R5, UC_ARM_REG_R10, UC_ARM_REG_R11, \
    UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402

VPLACE = settings.registry("version_knob.version_lock")
VLOCK_WORD = settings.RECORDS + settings.RECORD * VPLACE.word + settings.VALUE
SLOT_AT, SLOT_END = 0x280AE0F2, 0x280AE0F8     # mov r0, sl; bl 0x280cde7c (-> vk_slot); the b after it
CATDESC, FRAME = 0x20006000, 0x20007000
# the knob widget setters vk_slot calls (and the stock's own hide)
WIDGETS = {0x280CDE7C: "visible", 0x280CDE4C: "colour", 0x280CD90C: "skind", 0x280CD954: "styleA",
           0x280CD96C: "styleB", 0x280CD88C: "styleC", 0x280CD93C: "styleD", 0x280F827C: "cat"}
LITE = (380, 516, 572)
CHANGES = ("change", "assign", "adjust", "reset")


class Floor3(Floor):
    """The Floor rig with the Version lock setting's word and the knob widget setters recorded."""
    def __init__(self, vlock=None, **kw):
        super().__init__(**kw)
        self.hooked = kw.get("hooked", True)
        word = settings.PACK_WORD                           # every field at its default
        if vlock is not None:
            word |= (vlock ^ vk.VLOCK.default) << VPLACE.lsb
        self.u.mem_write(VLOCK_WORD, struct.pack("<I", word))
        for a in WIDGETS:
            self.u.hook_add(UC_HOOK_CODE, self._widget, begin=a, end=a)

    def _widget(self, u, addr, size, _):
        r0, r1 = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
        k = WIDGETS[addr]
        if k == "cat":
            u.mem_write(r1, bytes(0x1C) + struct.pack("<I", 0xC0105) + bytes(12))
        self.calls.append((k, r0, r1))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def turn(self, knob=0, delta=1):
        """Knob 3: a twist of its own, enough for one step (vk_gate's rest is TestOneTwistOneStep's); else the event."""
        if knob == 2 and self.hooked and delta in (1, -1):
            self.u.mem_write(self.base + self.syms["vk_tg"] + 8, bytes(5))      # no counts gathered, no twist going on
            delta *= 4
        return super().turn(knob, delta)

    def event(self, delta, after=0):
        """Knob 3's turn event as it comes, `after` (10 us) after the last: the version it leaves."""
        self.now += after
        super().turn(2, delta)
        return self.blocks[5]

    def vstate(self):
        b = self.base + self.syms["vk_vb"]
        if not self.byte(b) or self.u.mem_read(b + 4, 4) != self.u.mem_read(vk.SEL_WORD, 4):
            return None
        return {0: "unlocked", 1: "locked"}[self.byte(b + 1)]

    def vpad(self):
        return self.byte(self.base + self.syms["vk_vb"] + 3)

    def slot(self, slot=2, nohide=0):
        """The page draw's hide of `slot` (its bl at 0x280ae0f4) with r5 a descriptor of category 7, fp 0xabcdef, the
        frame's colour words 0x22 / 0x11 at +0x5c / +0x60: -> the widget calls (and the stock's text / name / slider)."""
        u = self.u
        u.mem_write(PANEL + 0x9C, struct.pack("<I", nohide))
        u.mem_write(CATDESC, bytes(12) + b"\x07" + bytes(3))
        u.mem_write(FRAME + 0x5C, struct.pack("<2I", 0x22, 0x11))
        u.reg_write(UC_ARM_REG_R10, slot)
        u.reg_write(UC_ARM_REG_R1, 0)
        u.reg_write(UC_ARM_REG_R5, CATDESC)
        u.reg_write(UC_ARM_REG_R11, 0xABCDEF)
        u.reg_write(UC_ARM_REG_SP, FRAME)
        self.calls = []
        u.emu_start(SLOT_AT | 1, SLOT_END, count=200_000)
        assert u.reg_read(UC_ARM_REG_PC) == SLOT_END and u.reg_read(UC_ARM_REG_SP) == FRAME
        return list(self.calls)


def drawn(calls):
    """What a slot draw showed: (value text, slider, label)."""
    text = [c[2] for c in calls if c[0] == "text"]
    sl = [c[2] for c in calls if c[0] == "slider"]
    name = [c[2] for c in calls if c[0] == "name"]
    return text[0], sl[0], name[0]


def lite(pid=380, vlock=None, page=1, path=0, **kw):
    """Block 5 of type pid selected (through the selection store), the panel on `page`."""
    f = Floor3(vlock=vlock, **kw)
    f.select(5, path, pid)
    f.store(5, path)
    f.panel(page=page)
    return f


def changed(calls):
    return [k for k in kinds(calls) if k in CHANGES]


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestEmptySlotStock(unittest.TestCase):
    """The stock, no module: knob 3 on page 2 is hidden by the page draw, yet its presses come (and arm it)."""
    def test_stock_hides_slot_3_and_arms_its_press(self):
        f = Floor3(hooked=False)
        f.panel(page=1)
        self.assertEqual(f.slot(), [("visible", 2, 0)], "the stock hide")
        f.press(2)
        self.assertEqual(list(f.u.mem_read(PANEL + 0x80, 6)), [0, 0, 1, 0, 0, 0], "knob 3's press armed")
        self.assertEqual(f.u.mem_read(vk.KEY_WORD3, 4), struct.pack("<I", vk.KEY_STOCK), "its release: the stock's")


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestDraw(unittest.TestCase):
    def test_lite_family_page_2_draws_version(self):
        for pid, want in zip(LITE, ((b"A2 Lite", 0), (b"Lite 16", 0x3F000000), (b"Lite 14", 0x3F800000))):
            f = lite(pid)
            calls = f.slot()
            self.assertEqual(drawn(calls), want + (b"Version",), pid)
            self.assertEqual(kinds(calls)[:5], ["styleA", "styleB", "styleC", "styleD", "cat"])
            for c in (("styleA", 2, 0x11), ("styleB", 2, 0xABCDEF), ("styleC", 2, 0x00FFFFFF), ("styleD", 2, 0x22),
                      ("colour", 2, 0xC0105), ("skind", 2, 0), ("visible", 2, 1)):
                self.assertIn(c, calls, (pid, c))
            self.assertEqual(calls[4][1], 7, "the block's category")
            self.assertNotIn(("visible", 2, 0), calls)

    def test_hidden_elsewhere(self):
        for what, kw in (("Full", dict(pid=383)), ("Pedal", dict(pid=768)), ("an amp", dict(pid=tvk.AMP)),
                         ("page 1", dict(page=0)), ("a second model", dict(path=1))):
            f = lite(**kw)
            self.assertEqual(f.slot(), [("visible", 2, 0)], what)
        f = lite()
        f.panel(kind=1, page=1)
        self.assertEqual(f.slot(), [("visible", 2, 0)], "another panel kind")
        f = lite()
        self.assertEqual(f.slot(nohide=1), [("visible", 2, 0)], "the panel's hide-all word")
        for s in (0, 1, 3, 4, 5):
            f = lite()
            self.assertEqual(f.slot(slot=s), [("visible", s, 0)], f"slot {s}")

    def test_padlock_wanted_while_locked(self):
        f = lite()
        f.slot()
        self.assertEqual((f.vstate(), f.vpad()), (None, 1), "the setting's (locked), not bound yet")
        f = lite(vlock=0)
        f.slot()
        self.assertEqual((f.vstate(), f.vpad()), (None, 0))


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestLockAndPress(unittest.TestCase):
    def test_default_locked_and_setting(self):
        self.assertEqual(vk.VLOCK.default, 1)
        self.assertEqual(settings.vid("version_knob.version_lock"), 0xE1)
        f = lite()
        f.short_press(2)
        self.assertEqual(f.vstate(), "unlocked", "the default (locked), toggled")
        f = lite(vlock=0)
        f.short_press(2)
        self.assertEqual(f.vstate(), "locked")

    def test_press_toggles_and_redraws(self):
        f = lite()
        calls = f.short_press(2)
        self.assertEqual((f.vstate(), f.vpad()), ("unlocked", 0))
        self.assertIn(("redraw", PANEL, 1), [c[:3] for c in calls])
        self.assertEqual(list(f.u.mem_read(PANEL + 0x80, 6)), [0] * 6, "disarmed")
        self.assertEqual(changed(calls), [], "no reset")
        f.short_press(2)
        self.assertEqual((f.vstate(), f.vpad()), ("locked", 1))

    def test_locks_are_independent(self):
        f = lite()
        f.short_press(2)
        self.assertEqual((f.state(), f.vstate()), (None, "unlocked"), "the Model lock untouched")
        f.panel(page=0)
        f.short_press(0)
        self.assertEqual((f.state(), f.vstate()), ("locked", "unlocked"))

    def test_press_on_page_1_or_other_blocks_is_stock(self):
        for what, kw in (("page 1", dict(page=0)), ("Full", dict(pid=383)), ("Pedal", dict(pid=768)),
                         ("an amp", dict(pid=tvk.AMP))):
            f = lite(**kw)
            f.short_press(2)
            self.assertIsNone(f.vstate(), what)

    def test_hold_is_stock(self):
        f = lite()
        f.press(2)
        f.hold(2)
        f.release(2)
        self.assertIsNone(f.vstate(), "a hold's release: the stock's")

    def test_selection_starts_again(self):
        f = lite()
        f.short_press(2)
        self.assertEqual(f.vstate(), "unlocked")
        f.select(6, 0, 380)
        f.store(6, 0)
        f.select(5, 0, 380)
        f.store(5, 0)
        f.panel(page=1)
        self.assertIsNone(f.vstate(), "from the setting again")
        f.slot()
        self.assertEqual(f.vpad(), 1, "locked")


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestTurn(unittest.TestCase):
    def test_locked_turn_does_nothing(self):
        f = lite()
        self.assertEqual(changed(f.turn(2, 1)), [])
        self.assertEqual(f.blocks[5], 380)

    def test_unlocked_turn_steps_through_the_keep_stubbed_body(self):
        f = lite(vlock=0)
        before = list(f.params[5])
        self.assertIn("change", kinds(f.turn(2, 1)))
        self.assertEqual(f.blocks[5], 516)
        self.assertIsNone(f.vstate(), "not bound: still the setting's (unlocked)")
        f.draw(0, 516, page=1)
        self.assertEqual(f.params[5], before, "the number and every value back")
        f.turn(2, 1)
        self.assertEqual(f.blocks[5], 572)
        self.assertNotIn("change", kinds(f.turn(2, 1)), "Lite 14 is the last")
        f.turn(2, -1)
        self.assertEqual(f.blocks[5], 516)

    def test_unlocked_by_press_stays_unlocked_across_steps_stubbed_body(self):
        f = lite()
        f.short_press(2)
        for pid in (516, 572):
            f.turn(2, 1)
            self.assertEqual((f.blocks[5], f.vstate()), (pid, "unlocked"), "the step's own reselect keeps it")
        f.select(6, 0, 380)
        f.store(6, 0)
        f.select(5, 0, 572)
        f.store(5, 0)
        f.panel(page=1)
        self.assertEqual(changed(f.turn(2, -1)), [], "another selection: locked again")

    def test_press_and_turn_does_nothing(self):
        f = lite(vlock=0)
        f.press(2)
        got = [f.turn(2, 1) for _ in range(6)]               # past the stock's third detent too (it disarms there)
        self.assertEqual(tvk.refused(got), [])
        self.assertEqual(f.blocks[5], 380)
        f.release(2)
        self.assertEqual(f.vstate(), None, "a press-and-turn's release toggles nothing")
        self.assertEqual(list(f.u.mem_read(PANEL + 0x80, 16)), [0] * 16, "armed and turn counts clear")
        self.assertIn("change", kinds(f.turn(2, 1)), "released: a turn steps again")

    def test_a_press_that_slips_a_detent_is_a_press(self):
        """One or two detents while pressed (before the stock disarms), then the release: the version stays, the lock
        toggles (knob 1's rule)."""
        for n in (1, 2):
            f = lite(vlock=0)
            f.press(2)
            for _ in range(n):
                self.assertNotIn("change", kinds(f.turn(2, 1)))
            f.release(2)
            self.assertEqual((f.vstate(), f.blocks[5]), ("locked", 380), n)
            f.short_press(2)
            self.assertEqual(f.vstate(), "unlocked", n)

    def test_full_and_pedal_knob_3_turns_go_to_the_stock(self):
        """Review 4: knob 3 on page 2 of a Full or Pedal block: the stock's turn runs (its parameter adjust)."""
        for pid in (383, 768):
            f = lite(vlock=0, pid=pid)
            self.assertEqual(kinds(f.turn(2, 1)), ["adjust"], pid)

    def test_other_knobs_pages_blocks_stock(self):
        f = lite(vlock=0, page=0)
        self.assertNotIn("change", kinds(f.turn(2, 1)), "page 1's knob 3: the stock")
        self.assertEqual(f.blocks[5], 380)
        f = lite(vlock=0, pid=383)
        self.assertNotIn("change", kinds(f.turn(2, 1)), "a Full block's knob 3: the stock")
        f = lite(vlock=0)
        self.assertNotIn("change", kinds(f.turn(1, 1)), "knob 2 on page 2: the stock")


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestPadlock2(unittest.TestCase):
    """The Version knob's padlock right of knob 3's label (PAD2), from the same vk_frame."""
    def floor(self, vlock=None):
        f = lite(vlock=vlock)
        u = f.u
        u.mem_write(SCREEN0, struct.pack("<I", 1))
        u.mem_write(STATE60, b"\0")
        u.mem_write(PRESENT_OLD, bytes.fromhex("77207047"))
        u.mem_write(BASE + f.syms["vk_pnext"], struct.pack("<I", PRESENT_OLD | 1))
        return f

    def label(self, f, fb, on=True):
        for k, (x, y) in enumerate(vk.SIG2):
            f.u.mem_write(fb + (y * 800 + x) * 2, struct.pack("<H", (0x7FFF if on else 0) if k < 8 else 0))

    def fill(self, f, fb, v, labelled=True):
        for y in range(-2, 22):
            f.u.mem_write(fb + ((vk.PAD_Y + y) * 800 + vk.PAD2_X - 2) * 2, struct.pack("<H", v) * 24)
        self.label(f, fb, labelled)

    def region(self, f, fb, x=vk.PAD2_X):
        return [bytes(f.u.mem_read(fb + ((vk.PAD_Y + y) * 800 + x) * 2, 36)) for y in range(20)]

    def test_drawn_from_the_paint_tasks_call(self):
        """By the static hook (test_version_knob.TestFrameHook), with the stock's present and with Look A's behind it."""
        for literal in (0x100032F9, 0x1008E555):
            f = self.floor()
            u = f.u
            for at, b in vk.frame_patch(BASE, f.syms).items():
                u.mem_write(at, b)
            u.mem_write(BASE + f.syms["vk_pnext"], struct.pack("<I", vk.PRESENT | 1))
            u.mem_write(vk.PRESENT_LITERAL, struct.pack("<I", literal))
            f.slot()
            for fb in (FB0, FB1):
                self.fill(f, fb, 0x4321)
                u.reg_write(UC_ARM_REG_R0, fb)
                u.reg_write(UC_ARM_REG_SP, tvk.STACK)
                u.emu_start(vk.PRESENT_CALL | 1, literal & ~1, count=2_000_000)
                self.assertEqual((u.reg_read(UC_ARM_REG_PC), u.reg_read(UC_ARM_REG_R0)), (literal & ~1, fb))
                self.assertEqual(self.region(f, fb), tvk.pad_rows(), (hex(literal), hex(fb)))

    def test_nothing_takes_the_present_at_run_time(self):
        """The hook is the build's: no draw and no press writes the trampoline's literal (Look A's to take)."""
        for page, do in ((1, lambda f: f.draw(0, 380, page=1)), (1, lambda f: f.slot()), (0, lambda f: f.short_press(0)),
                         (1, lambda f: f.short_press(2))):
            f = lite(page=page)
            f.u.mem_write(vk.PRESENT_LITERAL, struct.pack("<I", 0x1008E555))
            do(f)
            self.assertEqual(f.word(vk.PRESENT_LITERAL), 0x1008E555)
            self.assertEqual(f.word(BASE + f.syms["vk_pnext"]), vk.PRESENT | 1)

    def test_drawn_while_locked_on_page_2(self):
        f = self.floor()
        f.slot()
        self.fill(f, FB0, 0)
        f.call(BASE + f.syms["vk_frame"], FB0)
        self.assertEqual(self.region(f, FB0), tvk.pad_rows())
        f.short_press(2)                                    # unlocked: wiped from both buffers
        self.assertEqual((self.region(f, FB0), self.region(f, FB1)), (tvk.pad_rows(False), tvk.pad_rows(False)))
        f.short_press(2)
        self.assertEqual(self.region(f, FB0), tvk.pad_rows())

    def test_not_without_its_label_or_on_page_1(self):
        f = self.floor()
        f.slot()
        self.fill(f, FB0, 0x4321, labelled=False)
        f.call(BASE + f.syms["vk_frame"], FB0)
        self.assertEqual(self.region(f, FB0), [struct.pack("<H", 0x4321) * 18] * 20, "no label: nothing")
        f = self.floor()
        f.slot()
        self.fill(f, FB0, 0)
        f.call(BASE + f.syms["vk_frame"], FB0)
        f.u.mem_write(PANEL + 0x62, b"\0")
        f.call(BASE + f.syms["vk_frame"], FB0)
        self.assertEqual(self.region(f, FB0), tvk.pad_rows(False), "page 1: wiped")

    def test_model_padlock_not_on_page_2(self):
        f = self.floor()
        tvk.TestPadlock.label(None, f, FB0)
        f.slot()
        f.call(BASE + f.syms["vk_frame"], FB0)
        self.assertNotEqual(self.region(f, FB0, vk.PAD_X), tvk.pad_rows(), "Model's padlock is page 1's")

    def test_place_beside_the_label(self):
        self.assertEqual((vk.PAD_X, vk.PAD_Y, vk.PAD2_X), (103, 446, 380))
        self.assertEqual(vk.PAD_Y + 19, 465, "the bottom on the labels' baseline (y 465)")
        self.assertEqual(vk.PAD2_X - vk.PAD_X, 380 - 103)
        self.assertTrue(all(not (vk.PAD2_X <= x < vk.PAD2_X + 18) for x, _ in vk.SIG2))


HANDLER, REDRAW, MSG = 0x280AEDA0, 0x280ADCA8, 0x20006400
GUI = {0x2808EE38: "gui_lock", 0x2808EE44: "gui_unlock"}     # the case's two calls into the GUI's lock (stand-ins)


class FloorP(Floor3):
    """The unit's two defects (2026-12-21, trial of 50cf33b). The reset: the panel's own message handler (0x280aeda0)
    runs as the stock has it, its class 5 dispatch, table and case (vk_rst's words in the table); only the GUI lock
    calls the case makes are stand-ins. `keep_in_draw`: the step's own redraw is where the keep re-made the rows
    (vk_tr's mark, as T 35 / 3D in knob 1's draw inside it). The reselect goes on to the selection store."""
    def __init__(self, **kw):
        self.keep_in_draw, self.nocount_seen, self.sync, self.takes = False, [], None, 0
        super().__init__(**kw)
        self.real_reselect = True
        for a in GUI:
            self.u.hook_add(UC_HOOK_CODE, self._gui, begin=a, end=a)

    def _gui(self, u, addr, size, _):
        self.calls.append((GUI[addr],))
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _stub(self, u, addr, size, _):
        if addr == 0x28148A8C:
            self.now += self.takes                                  # how long the type change takes (10 us)
        if addr == 0x28148A8C and self.sync and not self.refuse:    # the reset handled inside the type change: its
            super()._stub(u, addr, size, _)                         # end goes through the panel's handler (r0 0, as the
            self._msg(self.sync, 5)                                 # stock's success)
            for reg, v in ((UC_ARM_REG_R0, PANEL), (UC_ARM_REG_R1, MSG), (UC_ARM_REG_PC, HANDLER | 1)):
                u.reg_write(reg, v)
            return
        if addr == REDRAW:
            busy = self.base + self.syms["vk_busy"]
            self.nocount_seen.append(self.byte(self.base + self.syms["vk_pg"] + 3))
            if self.keep_in_draw and self.byte(busy):
                self.keep_in_draw = False
                u.mem_write(busy + 2, b"\1")
        return super()._stub(u, addr, size, _)

    def page(self):
        return self.byte(PANEL + 0x62)

    def mark(self):
        return self.byte(self.base + self.syms["vk_pg"])

    def owed(self):
        return tuple(self.u.mem_read(self.base + self.syms["vk_pg"] + 12, 2))

    def _msg(self, code, block, cls=5):
        m = bytearray(16)
        m[4], m[5] = cls, code
        struct.pack_into("<I", m, 8, block)
        self.u.mem_write(MSG, bytes(m))

    def msg(self, code, block=5, cls=5):
        """The engine's message (class, code, block) to the panel's handler, as its queue delivers it."""
        self._msg(code, block, cls)
        self.call(HANDLER, PANEL, MSG)
        return self.calls


def stepper(**kw):
    """Page 2 of block 5 (A2 Lite), the Version knob unlocked, two pages."""
    f = FloorP(vlock=0, **kw)
    f.select(5, 0, 380)
    f.store(5, 0)
    f.panel(page=1)
    f.u.mem_write(PANEL + 0x63, b"\2")
    return f


def codes(f, *want):
    return [x for x in f.trace() if x[1] in want]


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestOneTwistOneStep(unittest.TestCase):
    """Nick on the unit, 2026-12-23: a twist ran from A2 Lite past Lite 16 to Lite 14 (every turn event was a step)."""
    def test_a_twist_is_one_step(self):
        for delta in (1, 2, 4, 9):                          # whatever an event carries
            f = stepper()
            got = [f.event(delta, 1500) for _ in range(30)]  # 0.45 s of turning, an event every 15 ms
            self.assertEqual(got[-1], 516, delta)
            self.assertEqual(got.index(516), -(-4 // delta) - 1, "at 4 counts, as a whole-number knob")
            self.assertEqual(f.event(delta, 26000) if delta >= 4 else [f.event(delta, g) for g in (26000, 1500, 1500,
                                                                                                  1500)][-1], 572)

    def test_events_queued_behind_a_step(self):
        f = stepper()
        f.takes = 40000                                     # a type change of 0.4 s: the events behind it come at once
        self.assertEqual([f.event(4, 0) for _ in range(6)], [516] * 6)

    def test_a_knob_that_keeps_turning(self):
        f = stepper()
        got = [f.event(4, 2000) for _ in range(60)]         # 1.2 s
        self.assertEqual((got[0], got[48], got[51]), (516, 516, 572))

    def test_the_other_way_and_a_rest_start_again(self):
        f = stepper(); f.event(4)
        self.assertEqual([f.event(d, a) for d, a in ((-3, 50000), (3, 1000), (-3, 1000), (-1, 1000))],
                         [516, 516, 516, 380])
        f = stepper()
        self.assertEqual([f.event(3, 0), f.event(3, 150000), f.event(1, 1000)], [380, 380, 516])

    def test_a_short_rest_too_soon_after_the_step(self):
        f = stepper()
        f.event(4)
        self.assertEqual([f.event(4, 27000), f.event(4, 24000), f.event(4, 26000)], [516, 516, 572])

    def test_another_selection_forgets_the_counts(self):
        f = stepper()
        f.event(3)
        f.store(5, 0)
        self.assertEqual([f.event(1, 100), f.event(3, 100)], [380, 516])

    def test_the_timer_wraps(self):
        f = stepper()
        f.now = 0xFFFFFF00
        self.assertEqual([f.event(4, 100)] + [f.event(4, 1000) for _ in range(20)], [516] * 21)
        self.assertEqual(f.event(4, 26000), 572)


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestNoFlash(unittest.TestCase):
    """The stock hides every knob for 20 ticks after a type change; after a Version step page 2's knobs stay."""
    def stepped(self, code=0x0A):
        f = stepper()
        f.turn(2, 1)
        f.msg(code)
        return f

    def test_the_knobs_stay_and_version_shows_the_new_one(self):
        for code in (0x0A, 0x0F):
            f = self.stepped(code)
            self.assertEqual([f.slot(slot=s, nohide=20) for s in (0, 1)], [[], []], "Ch Vol, Polarity: left alone")
            calls = f.slot(nohide=20)
            self.assertEqual(drawn(calls), (b"Lite 16", 0x3F000000, b"Version"))
            self.assertNotIn(("visible", 2, 0), calls)
            self.assertEqual([f.slot(slot=s, nohide=20) for s in (3, 4, 5)], [[("visible", s, 0)] for s in (3, 4, 5)])

    def hides(self, f):
        self.assertEqual([f.slot(slot=s, nohide=20) for s in range(3)], [[("visible", s, 0)] for s in range(3)])

    def full(self, f, full=1, nohide=20):
        """The panel's redraw (panel, full) through vk_redraw: the `full` the stock's code goes on with."""
        got = []
        f.u.mem_write(PANEL + 0x9C, struct.pack("<I", nohide))

        def rest(u, addr, size, _):
            sp = u.reg_read(UC_ARM_REG_SP)
            got.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
            u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp + 32, 4))[0])
            u.reg_write(UC_ARM_REG_SP, sp + 36)             # its push.w {r4-r11, lr} undone
        h = f.u.hook_add(UC_HOOK_CODE, rest, begin=REDRAW + 4, end=REDRAW + 4)
        f.call(f.base + f.syms["vk_redraw"], PANEL, full)
        f.u.hook_del(h)
        self.assertEqual([g[0] for g in got], [PANEL])
        return got[0][1]

    def test_the_full_redraw_after_the_reset_wipes_nothing(self):
        """The unit, 2026-12-23: the reset came inside the type change, then the step's own full redraw hid Ch Vol and
        Polarity, which the page draw leaves alone."""
        f = stepper()
        f.sync = 0x0A
        f.turn(2, 1)
        self.assertEqual((f.page(), self.full(f), self.full(f, 0)), (1, 0, 0))
        self.assertEqual(self.full(f, nohide=0), 1, "the count over: as the stock")
        f.panel(page=0)
        self.assertEqual(self.full(f), 1, "page 1")
        f.panel(page=1)
        f.select(5, 0, 383)
        self.assertEqual(self.full(f), 1, "not of the Lite family any more")
        f.select(6, 0, 516)
        self.assertEqual(self.full(f), 1, "another block")
        self.assertEqual(self.full(stepper()), 1, "no step")

    def test_the_action_menu_ends_it(self):
        """Review 9: the Action menu opened and closed inside the count: its icons are wiped, as the stock does."""
        for full in (0, 1):
            f = self.stepped()
            self.assertEqual(self.full(f), 0)
            f.panel(kind=1, page=1)
            self.assertEqual(self.full(f, full), full, "the menu's own redraw")
            f.panel(page=1)
            self.assertEqual(self.full(f), 1, "back to the knobs: the wipe")
            self.hides(f)

    def test_the_knobs_stay_before_the_count_starts(self):
        """Review 9: another task's draw between vk_rst's writes: the block and the mark are there when the count is."""
        from unicorn import UC_HOOK_MEM_WRITE
        f, seen = stepper(), []
        pg = f.base + f.syms["vk_pg"]
        f.turn(2, 1)
        h = f.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, n, v, _: seen.append(
            (f.byte(pg + 28), f.word(pg + 32))), begin=PANEL + 0x9C, end=PANEL + 0x9C)
        f.msg(0x0A)
        f.u.hook_del(h)
        self.assertEqual(seen, [(1, 5)])

    def test_every_other_reset_hides_as_the_stock(self):
        f = stepper()
        self.hides(f)                                       # no step
        f = self.stepped()
        f.select(6, 0, 516)
        self.hides(f)                                       # another block selected
        f = self.stepped()
        f.store(5, 0)
        self.hides(f)                                       # a selection
        f = self.stepped()
        f.now += PG_HOLD
        f.msg(0x0F)
        f.msg(0x0F)                                         # a reset no step owes
        f.panel(page=1)
        self.hides(f)
        f = self.stepped()
        f.panel(page=0)
        self.hides(f)                                       # page 1


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestThePageReset(unittest.TestCase):
    """A (the unit, 2026-12-21): after a Version step from page 2 the panel came back on page 1. The type change's
    message (class 5, code 0x0a / 0x0f) reaches the panel's handler after the step; its case sets P_PAGE 0 and rebuilds.
    vk_rst runs that case with the page the step marked, at every reset the steps owe (review 7)."""
    def test_stock_case_resets_the_page(self):
        f = Floor3(vlock=0, hooked=False)
        f.select(5, 0, 380)
        f.panel(page=1)
        for a in GUI:
            f.u.hook_add(UC_HOOK_CODE, FloorP._gui.__get__(f), begin=a, end=a)
        m = bytearray(16)
        m[4], m[5] = 5, 0x0A
        struct.pack_into("<I", m, 8, 5)
        f.u.mem_write(MSG, bytes(m))
        f.call(HANDLER, PANEL, MSG)
        self.assertEqual(f.byte(PANEL + 0x62), 0, "the stock: page 1")
        self.assertEqual(struct.unpack("<I", f.u.mem_read(PANEL + 0x9C, 4))[0], 0x14)
        got = [c[:3] for c in f.calls if c[0] in ("redraw", "gui_lock", "gui_unlock")]
        self.assertEqual((got[0], got[-2:]), (("gui_lock",), [("gui_unlock",), ("redraw", PANEL, 0)]))
        return got

    def test_the_step_marks_the_page_and_the_reset_puts_it_back(self):
        for code in (0x0A, 0x0F):
            f = stepper()
            calls = f.turn(2, 1)
            self.assertEqual((f.blocks[5], f.page(), f.mark()), (516, 1, 2), "the step leaves the page; marked")
            self.assertEqual(kinds(f.turn(1, 1)), ["adjust"], "no turn is dropped: page 2's knob 2")
            self.assertIn("reselect", kinds(calls))
            got = f.msg(code)
            self.assertEqual(f.u.reg_read(UC_ARM_REG_R0), 0, "the handler's result, as the stock case's")
            self.assertEqual(f.page(), 1, "page 2 at once, in the same pass")
            self.assertEqual(struct.unpack("<I", f.u.mem_read(PANEL + 0x9C, 4))[0], 0x14, "as the stock's case")
            self.assertEqual([c[:3] for c in got if c[0] in ("redraw", "gui_lock", "gui_unlock")],
                             self.test_stock_case_resets_the_page(), "the stock case's calls, in its order")
            t = codes(f, 0x41, 0x42)
            self.assertEqual([(x[1], x[3], x[4]) for x in t], [(0x41, code, 1), (0x42, 1, code)])
            self.assertEqual(t[0][5] & 0xFF, 1, "the mark's page")
            f.now += PG_HOLD
            f.msg(code)
            self.assertEqual(f.page(), 0, "one more than owed: the stock's page 1")

    def test_two_quick_detents(self):
        """Review 7: two steps before the first one's reset: each reset puts the page back, whichever codes come."""
        for codes_ in ((0x0A, 0x0A), (0x0F, 0x0F), (0x0A, 0x0F, 0x0A, 0x0F), (0x0A, 0x0A, 0x0F, 0x0F)):
            f = stepper()
            f.turn(2, 1)
            f.turn(2, 1)
            self.assertEqual((f.blocks[5], f.owed()), (572, (2, 2)))
            f.now += PG_HOLD                                # late: the count alone
            for c in codes_:
                f.msg(c)
                self.assertEqual(f.page(), 1, (codes_, c))
            self.assertEqual(len(codes(f, 0x41)), len(codes_), "T 41: each reset")
            self.assertEqual(len(codes(f, 0x42)), len(codes_), "T 42: each put back")
            self.assertEqual(kinds(f.turn(1, 1)), ["adjust"], "page 2's knob 2 (not Bass)")

    def test_both_codes_done_ends_the_mark(self):
        f = stepper()
        f.turn(2, 1)
        f.now += PG_HOLD
        f.msg(0x0A)
        self.assertEqual((f.mark(), f.owed()), (2, (0, 1)))
        f.msg(0x0F)
        self.assertEqual((f.mark(), f.owed(), f.page()), (0, (0, 0), 1))

    def test_a_refused_turn_keeps_the_owed_reset(self):
        """Review 7: a second turn refused (no DSP room; the keep still pending, T 39 6) before the first step's reset."""
        for how in ("dsp", "keep"):
            f = stepper()
            f.turn(2, 1)
            if how == "dsp":
                f.refuse = True
            else:
                f.u.mem_write(f.base + f.syms["vk_ents"], b"\2")
            for _ in range(3):
                f.turn(2, 1)
            self.assertEqual((f.blocks[5], f.mark(), f.owed()), (516, 2, (1, 1)), how)
            if how == "keep":
                self.assertEqual([x[2] for x in codes(f, 0x39)], [6] * 3)
            f.now += PG_HOLD
            f.msg(0x0A)
            self.assertEqual(f.page(), 1, how)
            f.msg(0x0A)
            self.assertEqual(f.page(), 0, f"{how}: the refused turns owe none")

    def test_a_turn_with_nowhere_to_go_keeps_it(self):
        f = stepper()
        f.turn(2, -1)                                       # at the end: A2 Lite is the first
        self.assertEqual(f.mark(), 0)
        f.turn(2, 1)
        f.turn(2, 1)
        f.turn(2, 1)                                        # Lite 14 is the last
        self.assertEqual((f.mark(), f.owed()), (2, (2, 2)))

    def test_the_reset_inside_the_type_change(self):
        """The class 5 message handled synchronously, inside the stock type change, before the step knows its result."""
        for code, now in ((0x0A, 5000), (0x0F, 5000), (0x0A, 0x40000000), (0x0F, 0xFFFFFFF0)):
            f = stepper()
            f.now = now
            f.sync = code
            for pid in (516, 572):
                f.turn(2, 1)
                self.assertEqual((f.blocks[5], f.page()), (pid, 1), hex(code))
            self.assertEqual(codes(f, 0x42)[-1][5], 2 | 2 << 16, "as many resets as steps")
            f.sync = None
            f.refuse = True
            f.turn(2, -1)
            self.assertEqual((f.blocks[5], f.page()), (572, 1))

    def test_steps_and_resets_interleaved(self):
        f = stepper()
        f.turn(2, 1)
        f.msg(0x0A)
        f.turn(2, 1)
        f.msg(0x0F)                                         # the first step's
        f.refuse = True
        f.turn(2, -1)
        f.refuse = False
        f.now += PG_HOLD
        for c in (0x0A, 0x0F):
            f.msg(c)
            self.assertEqual(f.page(), 1)
        self.assertEqual((f.mark(), codes(f, 0x42)[-1][5]), (0, 2 | 4 << 16), "2 steps (the refused one not), 4 resets")

    def test_a_code_posted_twice_just_after_the_step(self):
        f = stepper()
        f.turn(2, 1)
        for t in (0, 0, PG_HOLD - 1):
            f.now += t
            f.msg(0x0A)
            self.assertEqual(f.page(), 1)
        f.now += 1
        f.msg(0x0A)
        self.assertEqual(f.page(), 0, "PG_HOLD after the step: the stock's")
        f = stepper()                                       # both codes done, one of them again
        f.turn(2, 1)
        for c in (0x0A, 0x0F, 0x0A):
            f.msg(c)
            self.assertEqual(f.page(), 1)

    def test_the_hold_counts_from_the_type_changes_end(self):
        f = stepper()
        f.takes = PG_HOLD
        f.turn(2, 1)
        for c in (0x0A, 0x0F, 0x0A):
            f.msg(c)
            self.assertEqual(f.page(), 1)

    def test_another_blocks_message_is_not_the_steps(self):
        f = stepper()
        f.turn(2, 1)
        f.msg(0x0A, block=6)
        self.assertEqual((f.mark(), f.owed(), codes(f, 0x41, 0x42)), (2, (1, 1), []))

    def test_a_message_without_a_mark_is_the_stocks(self):
        f = stepper()
        f.msg(0x0A)
        self.assertEqual((f.page(), f.mark(), codes(f, 0x41, 0x42)), (0, 0, []))

    def test_a_stale_mark_is_not_honoured(self):
        """Review 7 LOW c: the code that never came is not owed for ever."""
        for start in (5000, 0xFFFFFF00):                    # the timer wraps
            for late, want in ((PG_MAX - 1, 1), (PG_MAX, 0), (0x90000000, 0)):
                f = stepper()
                f.now = start
                f.turn(2, 1)
                f.now += 100
                f.msg(0x0A)
                f.now += late - 100
                f.msg(0x0F)
                self.assertEqual(f.page(), want, (start, late))
                self.assertEqual(f.mark(), 0)

    def test_a_late_second_step_with_a_synchronous_reset(self):
        """Review 8: 2.99 s after the first step, the second one's reset inside its type change: its time is now."""
        for code in (0x0A, 0x0F):
            f = stepper()
            f.turn(2, 1)
            f.now += PG_MAX - 1000
            f.sync = code
            late = f.now
            real = f._msg

            def msg(*a, **k):                               # the type change itself takes a while
                f.now = late + 5000
                real(*a, **k)
            f._msg = msg
            f.turn(2, 1)
            self.assertEqual((f.blocks[5], f.page()), (572, 1), hex(code))

    def test_a_refused_step_leaves_the_time(self):
        f = stepper()
        f.turn(2, 1)
        f.refuse = True
        f.now += PG_MAX - 1
        f.turn(2, 1)                                        # refused: the first step's time stays
        f.now += 1
        f.msg(0x0A)
        self.assertEqual(f.page(), 0)

    def test_the_time_counts_from_the_last_step(self):
        f = stepper()
        f.turn(2, 1)
        f.now += PG_MAX - 1
        f.turn(2, 1)
        f.now += PG_MAX - 1
        for _ in range(2):
            f.msg(0x0A)
            self.assertEqual(f.page(), 1)
        f = stepper()                                       # an old mark timed out: a new one, its count its own
        f.turn(2, 1)
        f.now += PG_MAX
        f.turn(2, 1)
        self.assertEqual(f.owed(), (1, 1))

    def test_no_step_no_mark(self):
        f = stepper()
        f.msg(0x0A)
        self.assertEqual(f.page(), 0, "the stock")
        self.assertEqual(codes(f, 0x41, 0x42), [])

    def test_a_step_from_page_1_marks_nothing(self):
        f = stepper()
        f.panel(page=0)
        f.step(1)
        self.assertEqual(f.mark(), 0)

    def test_a_refused_step_marks_nothing(self):
        f = stepper()
        f.refuse = True
        f.turn(2, 1)
        self.assertEqual((f.blocks[5], f.mark()), (380, 0))

    def test_another_blocks_message_leaves_it(self):
        f = stepper()
        f.turn(2, 1)
        f.msg(0x0A, block=6)
        self.assertEqual((f.page(), f.mark()), (1, 2), "not the selected block: nothing, the mark stays")
        f.msg(0x0A)
        self.assertEqual(f.page(), 1)

    def test_the_mark_ends(self):
        def stepped():
            f = stepper()
            f.turn(2, 1)
            self.assertEqual(f.mark(), 2)
            return f
        f = stepped()                                       # a selection
        f.real_reselect = False
        f.select(6, 0, 380)
        f.store(6, 0)
        f.select(5, 0, 516)
        f.store(5, 0)
        f.panel(page=1)
        self.assertEqual(f.mark(), 0, "a selection")
        f = stepped()                                       # another preset
        idx = f.word(0x281EE64C)                            # PRESET_IDX
        f.u.mem_write(0x281EE64C, struct.pack("<I", idx + 1))
        f.msg(0x0A)
        self.assertEqual((f.page(), f.mark()), (0, 0), "another preset: the stock's")
        f = stepped()                                       # the time limit, at a draw
        f.now += PG_MAX
        f.draw(0, 516, page=1)
        self.assertEqual(f.mark(), 0, "PG_MAX")
        f = stepped()                                       # a block no longer of the Lite family
        f.blocks[5] = tvk.AMP
        f.msg(0x0A)
        self.assertEqual((f.page(), f.mark()), (0, 0), "the kind")
        f = stepped()                                       # the block's second model (the path byte)
        f.u.mem_write(vk.SEL_WORD + 4, b"\1")
        f.msg(0x0A)
        self.assertEqual((f.page(), f.mark()), (0, 0), "the second model")
        f = stepped()                                       # another panel kind
        f.u.mem_write(PANEL + 0x60, b"\1")
        f.msg(0x0A)
        self.assertEqual((f.page(), f.mark(), codes(f, 0x42)), (0, 0, []), "the panel kind: the stock's")
        f = stepped()                                       # another block selected (no store seen)
        f.select(6, 0, 516)
        f.msg(0x0A, block=6)
        self.assertEqual((f.page(), f.mark(), codes(f, 0x42)), (0, 0, []), "another block: the stock's")

    def test_the_users_page_key_is_followed(self):
        f = stepper()
        f.turn(2, 1)
        f.draw(0, 516, page=0)                              # the user paged to page 1
        f.msg(0x0A)
        self.assertEqual((f.page(), codes(f, 0x42)[-1][3]), (0, 0), "page 1 stays")
        f.draw(0, 516, page=1)                              # and back before the next reset
        f.msg(0x0F)
        self.assertEqual(f.page(), 1)

    def test_a_draw_in_another_preset_ends_it(self):
        f = stepper()
        f.turn(2, 1)
        f.u.mem_write(0x281EE64C, struct.pack("<I", f.word(0x281EE64C) + 1))
        f.draw(0, 516, page=1)
        self.assertEqual(f.mark(), 0)

    def test_no_mark_off_a_blocks_panel(self):
        f = stepper()
        f.u.mem_write(f.base + f.syms["vk_pg"], b"\2")         # an old mark ends at the next step
        f.u.mem_write(PANEL + 0x60, b"\1")
        f.call(f.base + f.syms["vk_pgmark"], 5)
        self.assertEqual(f.mark(), 0)
        f.u.mem_write(PANEL + 0x60, b"\0")
        f.call(f.base + f.syms["vk_pgmark"], 5)
        self.assertEqual(f.mark(), 2)

    def test_the_stack_is_8_aligned_at_the_stock_calls(self):
        """Review 6 LOW: the step's type change and redraws, vk_after's redraw and vk_rst's calls, sp 8-aligned (the
        turn entered aligned, as AAPCS has it)."""
        from unicorn.arm_const import UC_ARM_REG_SP
        f = stepper()
        f.keep_in_draw = True
        seen = []
        for a in (REDRAW, 0x2808EE38, 0x280CDA90, 0x2808EE44, 0x28148A8C):
            f.u.hook_add(UC_HOOK_CODE, lambda u, a, s, _: seen.append((a, u.reg_read(UC_ARM_REG_SP) % 8)), begin=a, end=a)
        f.turn(2, 1)
        f.msg(0x0A)
        self.assertEqual(f.page(), 1)
        self.assertEqual({a for a, _ in seen}, {REDRAW, 0x2808EE38, 0x280CDA90, 0x2808EE44, 0x28148A8C})
        self.assertEqual({m for _, m in seen}, {0})

    def test_draws_do_not_end_it(self):
        f = stepper()
        f.turn(2, 1)
        for _ in range(300):
            f.draw(0, 516, page=1)
        self.assertEqual(f.mark(), 2)
        f.msg(0x0A)
        self.assertEqual((f.page(), codes(f, 0x41)[0][5]), (1, 1 | 255 << 8), "T 41: the draws, at most 255")
        f.now += PG_MAX                                     # a new mark counts its own
        f.turn(2, 1)
        f.msg(0x0A)
        self.assertEqual(codes(f, 0x41)[-1][5], 1)


def equ(name):
    import re
    return int(re.search(rf"\.equ {name}, (\d+)", open(vk.SRC).read()).group(1))


PG_HOLD, PG_MAX = equ("PG_HOLD"), equ("PG_MAX")


@unittest.skipUnless(tvk.HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestRowsDrawnAgain(unittest.TestCase):
    """B (the unit): the Model drawn without its brackets after a step: the rows are re-made inside the step's own
    redraw, after knob 1 was drawn."""
    def test_rows_remade_in_the_steps_draw_drawn_again(self):
        f = stepper()
        f.keep_in_draw = True
        calls = f.turn(2, 1)
        self.assertEqual([c[:3] for c in calls if c[0] == "redraw"], [("redraw", PANEL, 1)] * 2,
                         "the step's redraw, then one after the rows")
        self.assertEqual(f.nocount_seen, [0, 1], "the second is not one of the keep's draws")
        self.assertEqual(f.byte(f.base + f.syms["vk_pg"] + 3), 0)
        self.assertEqual(f.byte(f.base + f.syms["vk_busy"] + 2), 0)

    def test_no_rows_one_redraw(self):
        f = stepper()
        calls = f.turn(2, 1)
        self.assertEqual([c[:3] for c in calls if c[0] == "redraw"], [("redraw", PANEL, 1)])

    def test_the_marks_codes(self):
        f = stepper()
        for code, want in ((0x35, 1), (0x3D, 1), (0x37, 1), (0x34, 0), (0x3C, 0)):
            f.u.mem_write(f.base + f.syms["vk_busy"] + 2, b"\0")
            f.call(f.base + f.syms["vk_tr"], code, 1, 2, 5)
            self.assertEqual(f.byte(f.base + f.syms["vk_busy"] + 2), want, hex(code))

    def test_nocount_skips_the_late_steps(self):
        f = stepper()
        f.u.mem_write(f.base + f.syms["vk_pend"], b"\1")
        f.u.mem_write(f.base + f.syms["vk_pg"] + 3, b"\1")
        n = len(f.trace())
        f.draw(0, 516, page=1)
        self.assertEqual(len(f.trace()), n, "no late look counted")
        f.u.mem_write(f.base + f.syms["vk_pg"] + 3, b"\0")
        f.draw(0, 516, page=1)
        self.assertGreater(len(f.trace()), n, "a late look")


if __name__ == "__main__":
    unittest.main()
