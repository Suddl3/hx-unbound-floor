"""auto/amp_list_live.py against the emulator only: its reads, its writes and `off`, on a unicorn machine holding the
image the trial is for (test_amp_list.Floor without the module: the unit as it boots that image), with floor_peek /
floor_poke replaced by the machine's memory (reads only in floor_peek's SDRAM range; writes only in floor_poke's RAM
ranges; patch_atomic word aligned, at most 16 bytes; a call runs the code). Nothing touches USB.

Needs HX_FLOOR_HXF (stock) and HX_FLOOR_TRIAL (the image on the unit, without the amp list and with the pinned Look A far
part, amp_list.FAR_MD5; else HX_FLOOR_BUILD); skipped without them.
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
import amp_list as al  # noqa: E402
import test_amp_list as T  # noqa: E402
import amp_list_live as live  # noqa: E402

TRIAL = os.environ.get("HX_FLOOR_TRIAL") or T.BUILD
NEED = unittest.skipUnless(T.STOCK_HXF and TRIAL, "HX_FLOOR_HXF and HX_FLOOR_TRIAL (or HX_FLOOR_BUILD) not set")
RAM = ((0x10000000, 0x10020000), (0x10080000, 0x10092000), (0x20000000, 0x20010000), (0x28000000, 0x2A000000))


class Unit:
    """floor_peek's read and floor_poke's writes over a machine."""
    def __init__(self, f):
        self.f, self.log = f, []

    def read(self, a, n):
        assert 0x28000000 <= a and a + n <= 0x29FFB800, hex(a)
        self.log.append(("read", a, n))
        return self.f.rd(a, n)

    def write_bulk(self, a, b):
        assert any(lo <= a and a + len(b) <= hi for lo, hi in RAM)
        self.log.append(("write", a, len(b)))
        self.f.u.mem_write(a, bytes(b))
        self.f.u.ctl_remove_cache(a, a + len(b))         # unicorn keeps code it translated before (an earlier trial's)

    def patch_atomic(self, a, b):
        assert a % 4 == 0 and len(b) % 4 == 0 and 0 < len(b) <= 16
        self.log.append(("patch", a, bytes(b)))
        self.f.u.mem_write(a, bytes(b))
        self.f.u.ctl_remove_cache(a, a + len(b))

    def call(self, a, arg=0):
        self.log.append(("call", a))
        self.f.call(a, arg)


@NEED
class TestTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid, cls.named = (site + 4 for site in al.PIC_SITES)     # Look A's two picture calls
        cls.plan = live.Plan(TRIAL)

    def unit(self, **ready):
        f = T.Floor(amp=False, path=TRIAL)
        free = bytearray(b"\x55" * live.FREE_AROUND)          # never-written RAM as on the unit: 0x55, some bits flipped
        free[::9] = b"\x57" * len(free[::9])
        f.u.mem_write(al.AL_VENEER, bytes(free))
        a = self.plan.info["folder"]                          # the firmware's pass has run: +0x28 and the word +0x2c
        f.u.mem_write(a + al.ISIZE + 0x28, b"\0")
        f.w32(a + al.ISIZE + 0x2C, 100)
        f.ready(**ready)
        f.store({3: ("lite", 0, "NAMED", "Trial Three"), 4: ("l16", 1, "NAMED", "Trial Four"),
                 6: ("pedal", 0, "NAMED", "Trial Six"), 7: ("full", 0, "NAMED", "Full")})
        T.TestPictures.icons(None, f, {3: 5})
        return f, Unit(f)

    def test_dry_run_connects_nothing(self):
        out = io.StringIO()
        sys.modules.pop("floor_poke", None)
        sys.argv = ["amp_list_live.py", TRIAL]
        with contextlib.redirect_stdout(out):
            live.main()
        self.assertIn("dry run: nothing connected", out.getvalue())
        self.assertNotIn("floor_poke", sys.modules)
        self.assertIn("READS", out.getvalue())

    @mock.patch.object(T, "look", lambda: dict(al.LOOK_PLAIN, picture_of_name=al.PON | 1, row_name=al.ROW_SITE | 1))
    def test_reads_then_on(self):
        f, u = self.unit()
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        self.assertIn("[(3, 380, 'Trial Three'), (4, 516, 'Trial Four'), (6, 768, 'Trial Six')]", lines[-1])
        self.assertTrue(all(k == "read" for k, *_ in u.log))
        out = live.on(self.plan, u.read, u)
        self.assertEqual(f.folder(), (live.TITEMS, 8))
        self.assertEqual([(i[0x29], T.pid_of(i), T.name_of(i)) for i in f.items()[:3]],
                         [(3, 380, "Trial Three"), (4, 516, "Trial Four"), (6, 768, "Trial Six")])
        kinds = [k for k, *_ in u.log]
        self.assertEqual([x for x in kinds if x != "read"], ["write", "write", "call"] + ["patch"] * 5)
        self.assertEqual(live.state(self.plan, u.read)[0], "this")
        self.assertEqual(f.rd(live.TNAMES, 26).split(b"\0")[0], b"Trial Three")
        # the assign path and the pictures, as in the build
        f.w32(T.FILTER, T.settings.PACK_WORD)                   # (the filter On: every pack field at its default)
        r, calls = T.TestAssign.run_assign(None, f, al.RETS[1], idx=1, cur=1)
        self.assertEqual(calls[-1], ("adjust", T.CTX, T.BLOCK, (-2, 0, 0), 3, 0, 0))
        self.assertEqual(T.TestPictures.by_name(None, f, "Trial Three"), T.ICONS + 5120 + 5 * T.SECTORS * 512)
        # the stock's rows, then Look A's row_name over them: the whole name, the number's picture
        rows = T.TestRows()
        for a in T.LOCKS:
            f.stubs[a] = f._zero
        f.stubs[T.SEL] = lambda: (f.u.mem_write(f.u.reg_read(T.UC_ARM_REG_R0), b"\0"),
                                  f.u.reg_write(T.UC_ARM_REG_R0, 0))
        f.call(T.CTOR, T.VIEW, count=20_000_000)
        rows.view(f, 2, 12, 2, 0)
        self.assertEqual(rows.row_name(f, 0)[::2], ("Trial Three", T.ICONS + 5120 + 5 * T.SECTORS * 512))
        self.assertEqual(rows.row_name(f, 2)[0], "Trial Six")
        # off: the image's words again; the folder as built
        live.off(self.plan, u.read, u)
        self.assertEqual(f.folder(), (self.plan.info["folder"], 5))
        self.assertEqual(f.rd(al.ASSIGN_STUB, 8), self.plan.im.rd(al.ASSIGN_STUB, 8))
        for what, a, old, _ in self.plan.sites:
            self.assertEqual(f.rd(a, len(old)), old, what)
        self.assertEqual(live.state(self.plan, u.read)[0], "leftovers")
        r, calls = T.TestAssign.run_assign(None, f, al.RETS[1], idx=1, cur=1)
        self.assertNotIn("get", [c[0] for c in calls])
        self.assertTrue(out)

    def test_refuses(self):
        for kw, poke in ((dict(models=1), None), (dict(home=0), None), (dict(tready=0), None),
                         (dict(), lambda f: f.w32(al.FOLDER_CNT, 6)),
                         (dict(), lambda f: f.u.mem_write(live.TBASE + 8, b"\x01")),
                         (dict(), lambda f: f.u.mem_write(self.named, b"\0\0\0\0")),
                         (dict(), lambda f: f.u.mem_write(al.AL_VENEER, bytes(range(1, 17)))),
                         (dict(), lambda f: f.u.mem_write(al.AL_VENEER + 64, bytes(range(256)))),
                         (dict(), lambda f: f.u.mem_write(self.plan.info["folder"] + 0x29, b"\x07")),
                         (dict(), lambda f: f.u.mem_write(self.plan.info["folder"] + 12, b"\x07"))):
            f, u = self.unit(**kw)
            if poke:
                poke(f)
            ok, lines = live.reads(self.plan, u.read)
            self.assertFalse(ok, (kw, lines))

    def test_off_writes_only_where_the_trial_is(self):
        """Not on the unit (a restart undid it), or other bytes there (another image): `off` writes nothing."""
        for poke in (None, lambda f: f.u.mem_write(al.ASSIGN_WORD, b"\x12\x34\x56\x78")):
            f, u = self.unit()
            if poke:
                live.on(self.plan, u.read, u)
                poke(f)
                u.log.clear()
            out = live.off(self.plan, u.read, u)
            self.assertIn("nothing written", out[-1])
            self.assertTrue(all(k == "read" for k, *_ in u.log))

    def earlier(self, f):
        """The first trial (8bc76a5) as it was on a Floor: its module, its 16 B of veneers, its list, its hooks."""
        import json
        import subprocess
        git = lambda path: subprocess.run(["git", "show", "8bc76a5:helix-floor/floor/" + path], cwd=HERE,
                                          capture_output=True, check=True).stdout
        code, syms = bytearray(git("m4/amp_list.bin")), json.loads(git("m4/amp_list.json"))
        i = self.plan.info
        struct.pack_into("<6I", code, syms["al_data"], live.TITEMS, i["folder"], i["ntypes"], 0, i["oldassign"],
                         al.SPIC | 1)
        struct.pack_into("<4I", code, syms["al_data"] + 24, *i["anchors"])
        f.u.mem_write(live.TBASE, bytes(code))
        f.u.mem_write(al.AL_VENEER, al.TRAMP + struct.pack("<I", (live.TBASE + syms["al_pic_r4"]) | 1) +
                      al.TRAMP + struct.pack("<I", (live.TBASE + syms["al_pic_r3"]) | 1))
        self.assertEqual(f.call(live.TBASE + syms["al_fillnow"]), 1)
        f.w32(al.ASSIGN_WORD, (live.TBASE + syms["al_assign"]) | 1)
        f.u.mem_write(self.grid, al.bl(self.grid, al.AL_VENEER))
        f.u.mem_write(self.named, al.bl(self.named, al.AL_VENEER + 8))

    def test_an_earlier_trial_still_on(self):
        """The first trial left on (no restart since): `state` names it, `on` refuses, `off` takes it out (every
        hook back as the image has it), then `on` goes ahead over its leftovers."""
        f, u = self.unit()
        self.earlier(f)
        self.assertEqual(f.folder()[0], live.TITEMS)
        st, _ = live.state(self.plan, u.read)
        self.assertEqual(st, "earlier")
        ok, lines = live.reads(self.plan, u.read)
        self.assertFalse(ok)
        self.assertIn("`off` first", "\n".join(lines))
        u.log.clear()
        out = live.off(self.plan, u.read, u)
        self.assertEqual(f.folder(), (self.plan.info["folder"], 5))
        self.assertEqual(f.rd(al.ASSIGN_WORD, 4), self.plan.stub_old)
        for what, a, old, _ in self.plan.sites:
            self.assertEqual(f.rd(a, len(old)), old, what)
        self.assertEqual([k for k, *_ in u.log if k != "read"], ["patch"] * 5, out)
        self.assertEqual(live.state(self.plan, u.read)[0], "leftovers")
        ok, lines = live.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        live.on(self.plan, u.read, u)
        self.assertEqual(live.state(self.plan, u.read)[0], "this")
        self.assertEqual(f.folder(), (live.TITEMS, 8))
        self.assertEqual(T.name_of(f.items()[0]), "Trial Three")

    def test_fill_refused_writes_no_hook(self):
        f, u = self.unit()
        f.w32(T.MODELS_NODE, 1)                           # the browser opened between the reads and the call
        out = live.on(self.plan, u.read, u)
        self.assertIn("not written", out[-1])
        self.assertEqual(f.rd(al.ASSIGN_STUB, 8), self.plan.im.rd(al.ASSIGN_STUB, 8))
        self.assertEqual(f.folder(), (self.plan.info["folder"], 5))
        self.assertNotIn("patch", [k for k, *_ in u.log])


if __name__ == "__main__":
    unittest.main()
