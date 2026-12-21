"""auto/version_knob_live.py against the emulator only: its plan, its reads (and refusals), `on` and `off`, on a unicorn
machine holding the image the trial is for (test_version_knob.Floor's stubs, the image's Entry 0 over the stock's: the
unit as it runs that image), floor_peek / floor_poke replaced by the machine's memory (reads only in floor_peek's
SDRAM range; writes only in RAM; patch_atomic word aligned, at most 16 bytes). With the trial on, a version step runs
the trial's module (its trace ring fills); after `off`, the image's module again. Nothing touches USB.

Needs HX_FLOOR_HXF (stock) and HX_VK_TRIAL (the image on the unit; default: the v2 test image under
firmware-tests\\version-knob-20261218\\v2); skipped without them.
"""
import contextlib
import io
import os
import struct
import sys
import unittest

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
        for i, pid in enumerate((380, 516, 572)):               # its folder's three items, as the rig's stubs read them
            it = bytearray(48)
            struct.pack_into("<IIi", it, 0, 0, T.SYM[pid], -1)
            struct.pack_into("<H", it, 0xC, pid)
            f.u.mem_write(self.plan.anc[i], bytes(it))
        free = bytearray(b"\x55" * vk.TRACE_SIZE)                # never-written RAM: 0x55, some bits flipped
        free[::9] = b"\x57" * len(free[::9])
        f.u.mem_write(vk.TRACE, bytes(free))
        f.u.mem_write(live.HOME_VIEW, struct.pack("<I", 1))
        f.panel()
        return f, Unit(f)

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
        self.assertEqual([b.hex()[:4] for _, _, b in self.plan.v2], ["1da8", "51a8", "55a8", "cda8", "01a7", "a9a7"])

    def test_reads_on_step_off(self):
        f, u = self.unit()
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        self.assertTrue(all(k == "read" for k, *_ in u.log))
        lit = u.read(live.PRESENT_LIT, 4)
        frame = [live.PRESENT_LIT] * self.plan.frame             # v7.4: the padlock's hook, last on and first off
        out = live.on(self.plan, u.read, u)
        self.assertEqual([k for k, *_ in u.log if k != "read"], ["write"] + ["patch"] * (len(self.plan.v3) + len(frame)),
                         out)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"], [a for _, a, _ in self.plan.v3] + frame,
                         "(the store's log,) selection store, draws, press, turn, (the frame present) last")
        if frame:
            self.assertEqual(u.read(live.TBASE + self.plan.syms["vk_pnext"], 4), lit, "vk_pnext: the literal it took")
            self.assertEqual(u.read(live.PRESENT_LIT, 4), struct.pack("<I", self.plan.frame_word))
            self.assertIn("this trial's module at 0x28064000: yes", live.state(self.plan, u.read)[1][0])
        self.assertEqual(live.state(self.plan, u.read)[0], "this")
        # a version step runs the trial's module: its trace ring fills, its state is the trial's
        self.version(f, live.TBASE, self.plan.syms)
        f.turn(delta=1)
        self.assertEqual(f.blocks[5], 516)
        t = vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE))
        self.assertEqual([r[1] for r in t[:11]], [1] + [2] * 8 + [0x30, 3], "v7: the save (T 30) before the change")
        self.assertTrue(any("T01" in x for x in live.trace(u.read)))
        # off: the image's words again, the other way round; the module's bytes stay
        u.log.clear()
        live.off(self.plan, u.read, u)
        self.assertEqual([a for k, a, *_ in u.log if k == "patch"], frame + [a for _, a, _ in reversed(self.plan.v2)])
        self.assertEqual(u.read(live.PRESENT_LIT, 4), lit)
        self.assertEqual(live.state(self.plan, u.read)[0], "clean")
        for _, a, b in self.plan.v2:
            self.assertEqual(u.read(a, 4), b)
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)                               # the module left, the ring's magic: on again is fine
        self.assertTrue(any("this trial's module" in x for x in lines), lines)
        n = len(vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE)))
        f.select(5, 0, 516)
        self.version(f, self.plan.base, {"vk_bound": 2016})       # the image's own module (v2's vk_bound)
        f.turn(delta=1)
        self.assertEqual(f.blocks[5], 572, "the image's module steps")
        self.assertEqual(len(vk.decode_trace(u.read(vk.TRACE, vk.TRACE_SIZE))), n, "the trial's no longer runs")

    def test_bw(self):
        """The store log's b.w (a trial module with vk_logset, v4 / v5; the build's has none: six hooks)."""
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
        a = live.STORE
        self.assertNotIn("vk_logset", self.plan.syms)
        self.assertEqual(len(self.plan.v3), 6)
        for to in (a + 0x100000, a - 0x100000, a + 2):
            i = next(md.disasm(live.bw(a, to), a))
            self.assertEqual(int(i.op_str.lstrip("#"), 16), to)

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
        self.assertEqual([b.hex()[:4] for _, _, b in self.plan.v2], ["3da4", "83a4", "87a4", "ffa4", "21a3", "c9a3"])

    def test_reads_on_step_off(self):
        f, u = self.unit()
        self.assertTrue(live.reads(self.plan, u.read)[0])
        live.on(self.plan, u.read, u)
        self.assertEqual(live.state(self.plan, u.read)[0], "this")
        self.version(f, live.TBASE, self.plan.syms)
        f.turn(delta=1)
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


if __name__ == "__main__":
    unittest.main()
