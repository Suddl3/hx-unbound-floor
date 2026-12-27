"""auto/version_knob_live.py against the emulator only: its plan, its reads (and refusals), `on` and `off`, on a unicorn
machine holding the image the trial is for (test_version_knob.Floor's stubs, the image's Entry 0 over the stock's: the
unit as it runs that image), floor_peek / floor_poke replaced by the machine's memory (reads only in floor_peek's
SDRAM range; writes only in RAM; patch_atomic word aligned, at most 16 bytes). With the trial on (two knobs, step 2:
ten hook words (the redraw, the page reset's two), the image's name word stays), knob 1's press toggles the trial's lock and its version step (vk_step,
called directly) fills its trace ring; the frame present literal goes back first at `off`; after `off`, the
image's module again. Nothing touches USB.

Needs HX_FLOOR_HXF (stock) and HX_VK_TRIAL (the image on the unit; default: the v2 test image under
firmware-tests\\version-knob-20261218\\v2); skipped without them.
"""
import contextlib
import io
import os
import struct
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
import version_knob as vk  # noqa: E402
import test_version_knob as T  # noqa: E402
import version_knob_live as live  # noqa: E402

V2 = r"E:\Dev\HelixNam\firmware-tests\version-knob-20261218\v2\Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf"
TRIAL = os.environ.get("HX_VK_TRIAL") or (V2 if os.path.isfile(V2) else "")
NEED = unittest.skipUnless(T.HAVE and TRIAL, "HX_FLOOR_HXF and HX_VK_TRIAL (the version knob image) not set")
RAM = ((0x10000000, 0x10100000), (0x20000000, 0x20010000), (0x28000000, 0x2A000000))


class Unit:
    """floor_peek's read and floor_poke's writes over a machine."""
    def __init__(self, f):
        self.f, self.log = f, []

    def read(self, a, n):
        assert 0x28000000 <= a and a + n <= 0x29FFB800, hex(a)
        self.log.append(("read", a, n))
        return bytes(self.f.u.mem_read(a, n))

    def write_bulk(self, a, b):
        assert any(lo <= a and a + len(b) <= hi for lo, hi in RAM)
        self.log.append(("write", a, len(b)))
        self.f.u.mem_write(a, bytes(b))
        self.f.u.ctl_remove_cache(a, a + len(b))

    def patch_atomic(self, a, b):
        assert a % 4 == 0 and len(b) % 4 == 0 and 0 < len(b) <= 16
        self.log.append(("patch", a, bytes(b)))
        self.f.u.mem_write(a, bytes(b))
        self.f.u.ctl_remove_cache(a, a + len(b))


@NEED
class TestTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = live.Plan(TRIAL)

    def unit(self):
        f = T.Floor(hooked=False)
        for _, p, n, d, _ in self.plan.im.segs:                 # the image the unit runs, over the stock's
            f.u.mem_write(d, bytes(self.plan.im.b[p:p + n]))
        f.u.mem_write(T.LOCK_WORD, struct.pack("<I", T.lock_word(1)))
        for a in (T.MSG_TICKS, T.MSG_TEXT):                     # .bss, which the reset code clears: no message up
            f.u.mem_write(a, bytes(4))
        for i, pid in enumerate((380, 516, 572)):               # its folder's three items, as the rig's stubs read them
            it = bytearray(48)
            struct.pack_into("<IIi", it, 0, 0, T.SYM[pid], -1)
            struct.pack_into("<H", it, 0xC, pid)
            f.u.mem_write(self.plan.anc[i], bytes(it))
        free = bytearray(b"\x55" * vk.TRACE_SIZE)                # never-written RAM: 0x55, some bits flipped
        free[::9] = b"\x57" * len(free[::9])
        f.u.mem_write(vk.TRACE, bytes(free))
        f.u.mem_write(live.HOME_VIEW, struct.pack("<I", 1))
        if self.plan.look:                                      # Look A's boot code done, as on the unit
            f.u.mem_write(self.plan.look, struct.pack("<I", 2))
        f.panel()
        return f, Unit(f)

    def trial_step(self, f):
        """The trial's lock toggles at knob 1's press (its state, not the image's); its version step (vk_step: no knob
        turns it in step 1) runs the trial's keep."""
        b = live.TBASE + self.plan.syms["vk_bound"]
        f.short_press()
        first = f.byte(b + 1)
        self.assertEqual(f.byte(b), 1, "the trial's lock is bound to the selection")
        f.short_press()
        self.assertEqual(f.byte(b + 1), first ^ 1, "the press toggles the trial's lock")
        f.call(live.TBASE + self.plan.syms["vk_step"], 1)

    def version(self, f, base, syms):
        """Presses until the module at `base` holds Version for the selection, then knob 1 drawn."""
        for _ in range(4):
            b = base + syms["vk_bound"]
            if f.byte(b) and f.byte(b + 1) == 2:
                break
            f.short_press()
        self.assertEqual(f.byte(base + syms["vk_bound"] + 1), 2)
        f.draw(0, f.blocks[5])

    def test_dry_run_connects_nothing(self):
        out = io.StringIO()
        sys.modules.pop("floor_poke", None)
        sys.argv = ["version_knob_live.py", TRIAL]
        with contextlib.redirect_stdout(out):
            live.main()
        self.assertIn("dry run: nothing connected", out.getvalue())
        self.assertNotIn("floor_poke", sys.modules)
        self.assertIn("0x280ab064  turn: a9a70110 (image)", out.getvalue())

    def test_the_image_found(self):
        self.assertEqual(self.plan.base, 0x1001A700)
        self.assertEqual([b.hex()[:4] for _, _, b in self.plan.v2],
                         ["1da8", "51a8", "55a8", "1ff0", "2de9", "a301", "01a7", "b9f4", "b9f4", "a9a7"])

    def test_reads_on_step_off(self):
        f, u = self.unit()
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        self.assertTrue(all(k == "read" for k, *_ in u.log))
        out = live.on(self.plan, u.read, u)
        self.assertEqual([k for k, *_ in u.log if k != "read"], ["write"] + ["patch"] * (len(self.plan.v3) + 1), out)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"], [a for _, a, _ in self.plan.v3] +
                         [vk.PRESENT_LITERAL], "(the store's log,) selection store, draws, press, turn, the padlock last")
        self.assertEqual(live.state(self.plan, u.read)[0], "this")
        # a version step runs the trial's module: its trace ring fills, its state is the trial's
        self.trial_step(f)
        self.assertEqual(f.blocks[5], 516)
        t = vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE))
        self.assertEqual([r[1] for r in t[:11]], [1] + [2] * 8 + [0x30, 3], "v7: the save (T 30) before the change")
        self.assertTrue(any("T01" in x for x in live.trace(u.read)))
        # off: the image's words again, the other way round; the module's bytes stay
        u.log.clear()
        live.off(self.plan, u.read, u)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"],
                         [vk.PRESENT_LITERAL] + [a for _, a, _ in reversed(self.plan.v2)])
        self.assertEqual(u.read(vk.PRESENT_LITERAL, 4), struct.pack("<I", 0x100032F9), "the present put back")
        self.assertEqual(live.state(self.plan, u.read)[0], "clean")
        for _, a, b in self.plan.v2:
            self.assertEqual(u.read(a, 4), b)
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)                               # the module left, the ring's magic: on again is fine
        n = len(vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE)))
        f.select(5, 0, 516)
        self.version(f, self.plan.base, {"vk_bound": 2016})       # the image's own module (v2's vk_bound)
        f.turn(delta=1)
        self.assertEqual(f.blocks[5], 572, "the image's module steps")
        self.assertEqual(len(vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE))), n, "the trial's no longer runs")

    def test_bw(self):
        """The store log's b.w (a trial module with vk_logset, v4 / v5; the build's has none: ten hooks)."""
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
        a = live.STORE
        self.assertNotIn("vk_logset", self.plan.syms)
        self.assertEqual(len(self.plan.v3), 10)
        for to in (a + 0x100000, a - 0x100000, a + 2):
            for word in (live.bw(a, to), vk.bw(a, to)):
                i = next(md.disasm(word, a))
                self.assertEqual((i.mnemonic, int(i.op_str.lstrip("#"), 16)), ("b.w", to))

    def test_v3_module_left_is_accepted(self):
        f, u = self.unit()
        keep = live.LEFT
        what, fixed, size, sha = keep[0]
        g = bytearray(u.read(live.TBASE, live.TEND - live.TBASE))
        g[:size] = b"\x01" * size
        u.write_bulk(live.TBASE, bytes(g))
        self.assertFalse(live.reads(self.plan, u.read)[0], "an unknown module: refused")
        live.LEFT = ((what, fixed, size, __import__("hashlib").sha256(bytes(g[:fixed])).hexdigest()),)
        try:
            ok, lines = live.reads(self.plan, u.read)
            self.assertTrue(ok, lines)
            self.assertIn("v3", "\n".join(lines))
        finally:
            live.LEFT = keep

    def test_an_earlier_trial_on_off_puts_it_back(self):
        """The v5 trial (seven words, its store log) still on: the reads refuse, `off` puts all seven back."""
        f, u = self.unit()
        u.patch_atomic(live.STORE, live.bw(live.STORE, live.TBASE + live.OLD_LOGS["v5"]))
        for k, (_, a, _) in enumerate(self.plan.v2):
            u.patch_atomic(a, struct.pack("<I", (live.TBASE + 0x40 * k) | 1))
        u.patch_atomic(vk.SLOT_BL, vk.bl(vk.SLOT_BL, live.TBASE + 0x400))
        u.patch_atomic(vk.REDRAW, vk.bw(vk.REDRAW, live.TBASE + 0x500))
        self.assertEqual(live.state(self.plan, u.read)[0], "partial")
        self.assertFalse(live.reads(self.plan, u.read)[0])
        u.log.clear()
        out = live.off(self.plan, u.read, u)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"], [a for _, a, _ in reversed(self.plan.v2)] +
                         [live.STORE], out)
        self.assertEqual(live.state(self.plan, u.read)[0], "clean")
        self.assertEqual(u.read(live.STORE, 4), live.STORE_WORD)

    def test_refuses(self):
        spoil = (lambda f: f.u.mem_write(vk.TURN + 4, b"\x01\x02\x03\x04"),
                 lambda f: f.u.mem_write(live.TBASE + 100, b"\x01"),
                 lambda f: f.u.mem_write(vk.TRACE + 64, bytes(range(256))),
                 lambda f: f.u.mem_write(live.HOME_VIEW, b"\0"),
                 lambda f: f.u.mem_write(vk.PANEL + 0x80, b"\x01"),
                 lambda f: f.u.mem_write(vk.PANEL + 0x90, b"\x01"))
        for k, s in enumerate(spoil):
            f, u = self.unit()
            s(f)
            ok, lines = live.reads(self.plan, u.read)
            self.assertFalse(ok, (k, lines))

    def test_half_on_then_off(self):
        """A read-back that failed half way: `on` refuses, `off` puts back the trial's words only."""
        f, u = self.unit()
        for _, a, b in self.plan.v3[:3]:
            u.patch_atomic(a, b)
        u.write_bulk(live.TBASE, self.plan.module)
        self.assertEqual(live.state(self.plan, u.read)[0], "partial")
        ok, lines = live.reads(self.plan, u.read)
        self.assertFalse(ok)
        self.assertIn("`off` first", "\n".join(lines))
        u.log.clear()
        live.off(self.plan, u.read, u)
        self.assertEqual(len([k for k, *_ in u.log if k == "patch"]), 3)
        self.assertEqual(live.state(self.plan, u.read)[0], "clean")

    def test_failed_module_read_back_moves_no_hook(self):
        f, u = self.unit()
        u.write_bulk = lambda a, b: None                          # the bulk write did not land
        out = live.on(self.plan, u.read, u)
        self.assertIn("no hook moved", out[-1])
        self.assertEqual(live.state(self.plan, u.read)[0], "clean")

    def test_off_on_a_clean_unit_writes_nothing(self):
        f, u = self.unit()
        out = live.off(self.plan, u.read, u)
        self.assertIn("nothing written", out[-1])
        self.assertTrue(all(k == "read" for k, *_ in u.log))



V6 = r"E:\Dev\HelixNam\firmware-tests\version-knob-20261218\v6\Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf"
NEED6 = unittest.skipUnless(T.HAVE and os.path.isfile(V6), "HX_FLOOR_HXF and the v6 image not here")


@NEED6
class TestTrialOverV6(TestTrial):
    """The same trial over the v6 image (the Floor's since 2026-12-18): its module found from its hook words, a cb_log
    module left in the range accepted only while every cb_log word is off, v7's save running in a step."""
    @classmethod
    def setUpClass(cls):
        cls.plan = live.Plan(V6)

    def test_dry_run_connects_nothing(self):
        out = io.StringIO()
        sys.modules.pop("floor_poke", None)
        sys.argv = ["version_knob_live.py", V6, "--emask", "0x106"]
        with contextlib.redirect_stdout(out):
            live.main()
        self.assertIn("dry run: nothing connected", out.getvalue())
        self.assertNotIn("floor_poke", sys.modules)
        self.assertIn("0x280ab064  turn: c9a30110 (image)", out.getvalue())
        self.assertIn("vk_emask 0x106", out.getvalue())

    def test_the_image_found(self):
        self.assertEqual((self.plan.base, self.plan.image_module), (0x1001A320, "v6 (commit 8db891d)"))
        self.assertEqual([b.hex()[:4] for _, _, b in self.plan.v2],
                         ["3da4", "83a4", "87a4", "1ff0", "2de9", "a301", "21a3", "b9f4", "b9f4", "c9a3"])

    def test_reads_on_step_off(self):
        f, u = self.unit()
        self.assertTrue(live.reads(self.plan, u.read)[0])
        live.on(self.plan, u.read, u)
        self.assertEqual(live.state(self.plan, u.read)[0], "this")
        self.trial_step(f)
        self.assertEqual(f.blocks[5], 516)
        codes = [r[1] for r in vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE))]
        self.assertEqual(codes[:11], [1] + [2] * 8 + [0x30, 3], "v7: the save (T 30; no rows of this block in the rig)")
        live.off(self.plan, u.read, u)
        self.assertEqual(live.state(self.plan, u.read)[0], "clean")
        for _, a, b in self.plan.v2:
            self.assertEqual(u.read(a, 4), b)

    def test_cb_log_module_left(self):
        import cb_log_live as cb
        f, u = self.unit()
        cbp = self.plan.cb_plan()
        u.write_bulk(cb.TBASE, cbp.codes["E"][1])
        e = struct.unpack("<I", u.read(cb.ENGINE_PTR, 4))[0]
        if not (e % 4 == 0 and 0x28000000 <= e < 0x29F00000):
            u.write_bulk(cb.ENGINE_PTR, struct.pack("<I", 0x28400000))
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        self.assertIn("cb_log: this tool's set E module", "\n".join(lines))
        site = cbp.codes["E"][0][0]
        u.patch_atomic(site, cbp.trials["E"][site])                   # a cb_log word still on: refused
        ok, lines = live.reads(self.plan, u.read)
        self.assertFalse(ok, lines)
        self.assertIn("cb_log_live.py off", "\n".join(lines))


KEEP = os.environ.get("HX_VK_KEEP") or \
    r"E:\Dev\HelixNam\firmware-tests\snapshot-keep-20261220\install\SMNLFIV-keep.hxf"
NEEDK = unittest.skipUnless(T.HAVE and os.path.isfile(KEEP), "HX_FLOOR_HXF and the installed v9 image (HX_VK_KEEP)")


@NEEDK
class TestTrialOverKeep(unittest.TestCase):
    """Two knobs, step 2 over the image installed on the Floor (SMNLFIV, its module v9, md5 9fda59e2...): ten hook
    words (step 2's two from the stock words the image has), the name word the image's; the padlock's step
    goes in front of Look A's present (last, its boot done) and comes out first at `off`."""
    @classmethod
    def setUpClass(cls):
        cls.plan = live.Plan(KEEP)

    def unit(self):
        return TestTrial.unit(self)

    def test_plan(self):
        p = self.plan
        self.assertEqual(p.hxf_md5[:8], "9fda59e2")
        self.assertTrue(p.image_module.startswith("v9"), p.image_module)
        self.assertEqual(len(p.v3), 10)
        self.assertNotIn(vk.NAME + 4, [a for _, a, _ in p.v3], "the image's name word stays")
        self.assertTrue(p.version_knob)
        w = dict((a, b) for _, a, b in p.v2)
        self.assertEqual((w[vk.KEY_WORD3], w[vk.SLOT_BL]), (struct.pack("<I", vk.KEY_STOCK), vk.bl(vk.SLOT_BL, vk.VISIBLE)),
                         "step 2's words: the stock's in the installed image")
        w3 = dict((a, b) for _, a, b in p.v3)
        self.assertEqual(w3[vk.SLOT_BL], vk.bl(vk.SLOT_BL, live.TBASE + p.syms["vk_slot"]))
        import settings
        self.assertEqual(struct.unpack_from("<I", p.module, p.syms["vk_on2"])[0],
                         settings.RECORDS + settings.RECORD * 62 + settings.VALUE, "the Version lock: pack word 62")

    def test_a_hook_word_not_stock(self):
        """Review 9: each hook word the image's own module does not write must be the stock's in the image, the panel
        redraw's first instruction too: a trial would put a word back that it did not know."""
        import stage_main as sm
        mine = [a for _, a, sym, _ in live.HOOKS if sym not in self.plan.isyms]
        self.assertIn(vk.REDRAW, mine)
        rd = sm.Image.rd
        for at in mine:
            with mock.patch.object(sm.Image, "rd", lambda im, a, n, at=at: b"\xfe\xde\xfe\xde" if a == at else rd(im, a, n)):
                with self.assertRaisesRegex(AssertionError, "is not stock", msg=hex(at)):
                    live.Plan(KEEP)

    def test_knob_3_on_page_2_runs_the_trial(self):
        p = self.plan
        f, u = self.unit()
        live.on(p, u.read, u)
        f.select(5, 0, 380)                                     # (the image's data wrote over the rig's selection)
        f.u.mem_write(T.PANEL + 0x62, b"\1")                   # page 2
        vb = live.TBASE + p.syms["vk_vb"]
        f.turn(2, 1)
        self.assertEqual(f.blocks[5], 380, "locked (the default): a turn steps nothing")
        f.short_press(2)
        self.assertEqual((f.byte(vb), f.byte(vb + 1)), (1, 0), "the press unlocks the trial's Version knob")
        f.turn(2, 1)
        self.assertEqual(f.blocks[5], 516, "unlocked: the turn steps through the trial's keep")
        live.off(p, u.read, u)
        self.assertEqual(live.state(p, u.read)[0], "clean")
        self.assertEqual(u.read(vk.KEY_WORD3, 4), struct.pack("<I", vk.KEY_STOCK))
        self.assertTrue(p.padlock and p.default_moved and not p.lock_moved)

    def test_on_padlock_off(self):
        p = self.plan
        f, u = self.unit()
        lp = 0x1008E555                                         # Look A's lp_present (VA + 20 | 1), as its boot leaves it
        u.patch_atomic(vk.PRESENT_LITERAL, struct.pack("<I", lp))
        self.assertIsNotNone(p.look, "the image has Look A")
        for st in (0, 1):                                       # its boot code not done with the literal: refused
            u.write_bulk(p.look, struct.pack("<I", st))
            ok, lines = live.reads(p, u.read)
            self.assertFalse(ok, lines)
        u.write_bulk(p.look, struct.pack("<I", 2))
        ok, lines = live.reads(p, u.read)
        self.assertTrue(ok, lines)
        u.log.clear()
        out = live.on(p, u.read, u)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"][-1], vk.PRESENT_LITERAL, out)
        self.assertEqual(live.state(p, u.read)[0], "this")
        mine = (live.TBASE + p.syms["vk_frame"]) | 1
        self.assertEqual(u.read(vk.PRESENT_LITERAL, 4), struct.pack("<I", mine), "in front of Look A")
        self.assertEqual(u.read(live.TBASE + p.syms["vk_pnext"], 4), struct.pack("<I", lp))
        ok, lines = live.reads(p, u.read)
        self.assertFalse(ok, "on again with the present on the trial: refused")
        u.log.clear()
        out = live.off(p, u.read, u)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"][0], vk.PRESENT_LITERAL, out)
        self.assertEqual(u.read(vk.PRESENT_LITERAL, 4), struct.pack("<I", lp), "Look A's present back")
        self.assertEqual(live.state(p, u.read)[0], "clean")
        self.assertTrue(live.reads(p, u.read)[0])

    def test_the_padlock_over_the_image(self):
        """The paint task's own call in the installed image, through the trampoline, the trial's step and on to Look A's
        present: the closed padlock in the frame, none after `off`."""
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP
        p = self.plan
        f, u = self.unit()
        lp = 0x1008E555
        u.patch_atomic(vk.PRESENT_LITERAL, struct.pack("<I", lp))
        live.on(p, u.read, u)
        f.base, f.syms = live.TBASE, p.syms
        f.select(5, 0, 380)
        f.u.mem_write(T.SCREEN0, struct.pack("<I", 1))
        f.u.mem_write(T.STATE60, b"\0")
        f.draw(0, 380)                                          # (the rig's setting: locked)
        t = T.TestPadlock()

        def present():
            t.fill(f, T.FB0, 0x4321)
            f.u.reg_write(UC_ARM_REG_R0, T.FB0)
            f.u.reg_write(UC_ARM_REG_SP, T.STACK)
            f.u.reg_write(UC_ARM_REG_LR, 0xDEAD0001)
            f.u.emu_start(vk.PRESENT_CALL | 1, lp & ~1, count=2_000_000)
            self.assertEqual((f.u.reg_read(UC_ARM_REG_PC), f.u.reg_read(UC_ARM_REG_R0)), (lp & ~1, T.FB0))
            return t.region(f, T.FB0)
        self.assertEqual(present(), T.pad_rows())
        live.off(p, u.read, u)
        self.assertEqual(present(), [struct.pack("<H", 0x4321) * 18] * 20)

    def test_the_rule_is_off_over_an_earlier_store(self):
        """The installed image's name cache has no places mask (PR 107): vk_sb 0, every version offered, and --sb cannot
        turn the rule on over it."""
        import nam_store as NS
        p = self.plan
        self.assertEqual(struct.unpack_from("<I", p.module, p.syms["vk_sb"])[0], 0)
        self.assertEqual(vk.store_sb_of(p.im.rd), 0)
        with self.assertRaises(AssertionError):
            live.Plan(KEEP, sb=NS.SB)

    def left_foreign(self, module):
        """A unit with `module` left at TBASE by a tool this one does not know, its words all off, Look A's present."""
        import cb_log_live as cb
        f, u = self.unit()
        u.write_bulk(live.TBASE, module)
        u.patch_atomic(vk.PRESENT_LITERAL, struct.pack("<I", 0x1008E555))
        e = struct.unpack("<I", u.read(cb.ENGINE_PTR, 4))[0]
        if not (e % 4 == 0 and 0x28000000 <= e < 0x29F00000):
            u.write_bulk(cb.ENGINE_PTR, struct.pack("<I", 0x28400000))
        return f, u

    def foreign_refusals(self, module):
        """Accepted with nothing pointing in; refused when any hook site, release table word, the stock store's word
        or the frame present literal points into the range."""
        p = self.plan
        f, u = self.left_foreign(module)
        ok, lines = live.reads(p, u.read)
        self.assertTrue(ok, lines)
        self.assertIn("bytes not known here, nothing pointing in", "\n".join(lines))
        t = live.TBASE + 0x41
        for a, word in ((vk.TURN + 4, struct.pack("<I", t)), (vk.KEY_WORD3, struct.pack("<I", t)),
                        (live.REL_TABLE[0] + 4 * 15, struct.pack("<I", t)), (vk.SLOT_BL, vk.bl(vk.SLOT_BL, t - 1)),
                        (vk.REDRAW, vk.bw(vk.REDRAW, t - 1)),
                        (live.STORE, live.bw(live.STORE, t - 1)), (vk.PRESENT_LITERAL, struct.pack("<I", t))):
            old = u.read(a, 4)
            u.patch_atomic(a, word)
            ok, lines = live.reads(p, u.read)
            self.assertFalse(ok, f"{a:#x}: {lines}")
            u.patch_atomic(a, old)
        self.assertTrue(live.reads(p, u.read)[0])
        out = live.on(p, u.read, u)
        m = bytearray(p.module)                                 # what the literal held, in the module as written
        m[p.syms["vk_pnext"]:p.syms["vk_pnext"] + 4] = struct.pack("<I", 0x1008E555)
        self.assertEqual(u.read(live.TBASE, len(p.module)), bytes(m), out)

    STEP1 = os.environ.get("HX_VK_STEP1_MODULE") or \
        r"E:\Dev\HelixNam\firmware-tests\two-knobs-20261221\step1-module-938af1f.bin"

    def test_step_1_module_left(self):
        """The unit on 2026-12-21: the step-1 trial (commit 938af1f, 5352 B) left at TBASE by its `off`; this tool's
        left_by does not know it, nothing points in: written over."""
        if not os.path.isfile(self.STEP1):
            self.skipTest("the step-1 module's bytes (HX_VK_STEP1_MODULE)")
        m = open(self.STEP1, "rb").read()
        self.assertEqual(len(m), 5352)
        self.assertIsNone(live.left_by(self.plan, m + self.plan.range[len(m):]))
        self.foreign_refusals(m)

    def test_unknown_bytes_left(self):
        import random
        self.foreign_refusals(bytes(random.Random(7).randrange(256) for _ in range(6000)))


if __name__ == "__main__":
    unittest.main()
