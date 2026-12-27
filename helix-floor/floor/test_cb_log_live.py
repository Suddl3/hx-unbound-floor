"""auto/cb_log_live.py against the emulator only: unicorn with the image's Entry 0 (the v6 version knob image by default,
HX_CB_IMAGE; the stock's code under it), a stand-in engine whose ten callback words point at stand-in callbacks, the
stock notifiers themselves (0x2813ba7c the value change, 0x2813bad4, ...) run unchanged, and floor_peek / floor_poke
replaced by the machine's memory (test_version_knob_live.Unit). Shows: the plan, the reads and refusals, `on` / `off`
/ `clear`, that a notified call reaches the original callback with the same r0-r3, sp and lr as without the trial,
and that the ring holds the message and the notifier's return address. Cannot show: which notifiers the Floor's
actions fire, what its real callbacks do, the engine word's value on the unit, interrupts or another task calling a
notifier during a log, or the firmware rewriting a callback word while the trial is on.

Needs HX_FLOOR_HXF (stock) and the image; skipped without them.
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
import test_version_knob as T  # noqa: E402
from test_version_knob_live import Unit  # noqa: E402
import cb_log_live as cb  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,  # noqa: E402
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R4)

V6 = r"E:\Dev\HelixNam\firmware-tests\version-knob-20261218\v6\Helix_Floor_v3.80.0_UNBOUND_SMNLFIV_NAMVIOLET_VERSIONKNOB.hxf"
IMAGE = os.environ.get("HX_CB_IMAGE") or (V6 if os.path.isfile(V6) else "")
NEED = unittest.skipUnless(T.HAVE and IMAGE, "HX_FLOOR_HXF and the image (HX_CB_IMAGE) not set")
MODULES = r"E:\Dev\HelixNam\firmware-tests\version-knob-20261218\cb_log_modules"
ENGINE, CBS, STACK, RET = 0x29000000, 0x20000300, 0x20008000, 0x20000100
QUERY, REC = 0x20001000, 0x20001100
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)


class Machine:
    def __init__(self, plan, zero=()):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
            u.mem_map(b, s)
        for d, b in T.segs()[1]:
            u.mem_write(d, b)
        for _, p, n, d, _ in plan.im.segs:
            u.mem_write(d, bytes(plan.im.b[p:p + n]))
        u.mem_write(cb.ENGINE_PTR, struct.pack("<I", ENGINE))
        u.mem_write(ENGINE, struct.pack("<I", 0xE0E0E0E0))
        for k in range(cb.NSLOT):
            u.mem_write(CBS + 16 * k, b"\x70\x47")                 # bx lr: callback k
            u.mem_write(ENGINE + cb.SLOT0 + 4 * k, struct.pack("<I", 0 if k in zero else (CBS + 16 * k) | 1))
        u.hook_add(UC_HOOK_CODE, self._cb, begin=CBS, end=CBS + 16 * cb.NSLOT)
        u.mem_write(QUERY, struct.pack("<iIi", -2, 3, 0))
        u.mem_write(REC, bytes([3]) + struct.pack("<I", 0x3EC28F5C))
        self.got = []

    def _cb(self, u, addr, size, _):
        r = [u.reg_read(x) for x in REGS]
        self.got.append(((addr - CBS) // 16, r, u.reg_read(UC_ARM_REG_SP), u.reg_read(UC_ARM_REG_LR),
                         bytes(u.mem_read(r[0], 0x28))))

    def fire(self, k, code):
        """Callback word k called as a notifier calls it (the meters' own notifiers need the DSP's records): r0 = a
        message with `code` at +4, through the word as it is now."""
        msg = STACK - 0x100
        self.u.mem_write(msg, struct.pack("<IHH", 0xE0E0E0E0, code, 0) + bytes(0xC8))
        at = struct.unpack("<I", self.u.mem_read(ENGINE + cb.SLOT0 + 4 * k, 4))[0]
        self.call(at & ~1, msg)

    def leaf(self, at):
        """The function at `at` returns at once with r0 + 0x100 (a stand-in for what a leaf site goes on to)."""
        def ret(u, a, size, _):
            u.reg_write(UC_ARM_REG_R0, u.reg_read(UC_ARM_REG_R0) + 0x100)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        self.u.hook_add(UC_HOOK_CODE, ret, begin=at, end=at)

    def call(self, at, *args):
        u = self.u
        for reg, v in zip(REGS, list(args) + [0] * (4 - len(args))):
            u.reg_write(reg, v)
        u.reg_write(UC_ARM_REG_R4, 0x4444)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, RET | 1)
        u.emu_start(at | 1, RET, count=200_000)
        assert u.reg_read(UC_ARM_REG_PC) == RET and u.reg_read(UC_ARM_REG_SP) == STACK
        assert u.reg_read(UC_ARM_REG_R4) == 0x4444


@NEED
class TestCbLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = cb.Plan(IMAGE)

    def on(self, hooks=("notify",), log=(), **kw):
        m = Machine(self.plan, **kw)
        u = Unit(m)
        ok, ss, lines = cb.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        out = cb.on(self.plan, u.read, u, ss, hooks, log)
        self.assertNotIn("STOP", "\n".join(out))
        return m, u

    def notes(self, u):
        return [r for r in cb.decode(self.plan, u.read)[1] if r[0] == "notify"]

    def test_layout_and_plan(self):
        self.assertLessEqual(len(self.plan.code), cb.RING)
        self.assertEqual(self.plan.range, self.plan.im.rd(cb.TBASE, cb.TEND - cb.TBASE))
        self.assertIn(0x28120EA4, self.plan.sites)
        stock = T.segs()[0]
        for name, (sites, _) in self.plan.codes.items():
            self.assertEqual(self.plan.drops[name], [], name)
            self.assertLessEqual(len(sites), cb.NSITE, name)
            for a in sites:
                self.assertEqual(self.plan.im.rd(a - 8, 16), stock.rd(a - 8, 16), f"{a:#x}: the stock's bytes around it")
                self.assertTrue(all(a + 4 <= h - 12 or a >= h + 12 for h in cb.V6_HOOKS), f"{a:#x} near a v6 hook")

    def test_hooked_words_are_refused(self):
        """An image module's hook (0x28139ac0, 0x28148ccc, 0x28150be8 carry one) or the version knob's six, their
        ldr.w pc words and the words beside them are no sites."""
        for a in (0x28139AC0, 0x28139C4C, 0x28147DC8, 0x28148CCC, 0x28150BE8, 0x28125EA8):
            self.assertFalse(self.plan.hookable(a), hex(a))
        for h in cb.V6_HOOKS:
            for a in range(h - 12, h + 12, 4):
                self.assertFalse(self.plan.hookable(a), f"{a:#x} beside {h:#x}")

    def test_earlier_modules_left_are_known(self):
        """The modules the earlier recordings left (cb52793; b195304 sets A and B), as built for the v6 image and kept
        in MODULES: each hashes to its LEFT entry, and with it in the range the reads accept it and `on` writes over it."""
        if self.plan.hxf_md5 != "a73c417efb5be91f17b1202bc629294f" or not os.path.isdir(MODULES):
            self.skipTest("LEFT holds the hashes for the v6 image; the modules' copies are not here")
        for name, what in (("cb52793", "cb52793"), ("b195304-A", "b195304 set A"), ("b195304-B", "b195304 set B"),
                           ("dd37c41-C", "dd37c41 set C"), ("dd37c41-D", "dd37c41 set D")):
            code = open(os.path.join(MODULES, name + ".bin"), "rb").read()
            left = [x for x in cb.LEFT if what in x[0]]
            self.assertEqual(len(left), 1, name)
            self.assertEqual(__import__("hashlib").sha256(code[:left[0][1]]).hexdigest(), left[0][2], name)
            m = Machine(self.plan)
            u = Unit(m)
            u.write_bulk(cb.TBASE, code + bytes(0x800 - len(code)) + b"CBLG")
            ok, ss, lines = cb.reads(self.plan, u.read)
            self.assertTrue(ok, lines)
            self.assertIn(what, "\n".join(lines))
            self.assertNotIn("STOP", "\n".join(cb.on(self.plan, u.read, u, ss, ("notify", "store"))))

    def test_peek_reads_only(self):
        m = Machine(self.plan)
        u = Unit(m)
        m.u.mem_write(0x28400000, bytes(range(64)))
        u.log.clear()
        lines = cb.peek(u.read, 0x28400000, 40)
        self.assertEqual(lines[0], "0x28400000  03020100 07060504 0b0a0908 0f0e0d0c 13121110 17161514 1b1a1918 1f1e1d1c")
        self.assertEqual(lines[1], "0x28400020  23222120 27262524")
        self.assertEqual([x for x in u.log if x[0] != "read"], [], "peek writes nothing")
        with self.assertRaises(AssertionError):
            cb.peek(u.read, 0x29F04000, 4)

    def test_return_dump(self):
        """A site followed to its return (a test set with the leaf 0x28125f90, whose b.w goes on to 0x28116818; there a
        stand-in writes the 'query result' into the structures r1 / r2 point at and returns 0x77): the caller gets the
        result and its own lr back, the trace holds the entry dumps, then at return the 96 B at the entry's r1, the 48 B
        at its r2 and r0; a second call while one is out is not followed; bad pointers are not read."""
        site, info, aux = 0x28125F90, 0x20002000, 0x20002100
        keep = dict(cb.SETS)
        cb.SETS["T"] = (site,)
        try:
            p = cb.Plan(IMAGE, "T")
        finally:
            cb.SETS.clear()
            cb.SETS.update(keep)
        m = Machine(p)
        u = Unit(m)
        ok, ss, lines = cb.reads(p, u.read)
        self.assertTrue(ok, lines)
        self.assertNotIn("STOP", "\n".join(cb.on(p, u.read, u, ss, ("store",), (site,), {site: (1, 2)}, {site: (1, 2)})))

        def query(mu, a, size, _):
            mu.mem_write(info + 0x40, struct.pack("<2f", 0.12, 0.84))
            mu.mem_write(aux + 4, struct.pack("<I", 0x13))
            mu.reg_write(UC_ARM_REG_R0, 0x77)
            mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))
        m.u.hook_add(UC_HOOK_CODE, query, begin=0x28116818, end=0x28116818)
        m.u.mem_write(0x20003000 + 0xC, struct.pack("<I", 0x20003800))
        m.u.mem_write(info, bytes(range(96)))
        m.u.mem_write(aux, bytes(48))
        m.call(site, 0x20003000, info, aux, 0x33)
        self.assertEqual(m.u.reg_read(UC_ARM_REG_R0), 0x77, "the result reaches the caller")
        out = cb.decode(p, u.read)[1]
        self.assertEqual([r[0] for r in out], ["store", "dump", "dump2", "ret", "ret2", "res"])
        self.assertEqual(out[1][3], list(struct.unpack("<12I", bytes(range(48)))))
        ret = struct.pack("<24I", *out[3][3])
        self.assertEqual(ret[:0x40], bytes(range(64)))
        self.assertEqual(struct.unpack_from("<2f", ret, 0x40), struct.unpack("<2f", struct.pack("<2f", 0.12, 0.84)))
        self.assertEqual(out[4][3][1], 0x13)
        self.assertEqual(out[5][3][0], 0x77)
        self.assertIn(" T60 ret   0x28125f90  03020100", "\n".join(cb.trace(p, u.read)))
        rlr = p.syms["st_rlr"]
        self.assertEqual(u.read(cb.TBASE + rlr, 4), bytes(4), "nothing out any more")
        u.patch_atomic(cb.TBASE + rlr, struct.pack("<I", 0x12345679))        # as if a call were out
        cb.clear(p, u.read, u)
        m.call(site, 0x20003000, info, aux, 0x33)
        self.assertEqual([r[0] for r in cb.decode(p, u.read)[1]], ["store", "dump", "dump2"])
        u.patch_atomic(cb.TBASE + rlr, bytes(4))
        cb.clear(p, u.read, u)
        m.call(site, 0x20003000, 0x20002002, 0x12345678, 0x33)               # neither pointer is read
        self.assertEqual([r[0] for r in cb.decode(p, u.read)[1]], ["store", "res"])
        cb.off(p, u.read, u)
        self.assertEqual(cb.state(p, u.read)[0], "clean")

    def test_caller_filter(self):
        """--lr: a site in st_lrf's mask is logged only when its caller's lr is in lo..hi - 1, counted always; `log`
        changes the range while on."""
        site = 0x28125F90
        keep = dict(cb.SETS)
        cb.SETS["T"] = (site,)
        try:
            p = cb.Plan(IMAGE, "T")
        finally:
            cb.SETS.clear()
            cb.SETS.update(keep)
        m = Machine(p)
        m.leaf(0x28116818)
        u = Unit(m)
        ok, ss, lines = cb.reads(p, u.read)
        self.assertTrue(ok, lines)
        out = cb.on(p, u.read, u, ss, ("store",), (site,), {site: 1}, None, ((site,), 0x2807C000, 0x280C0000))
        self.assertNotIn("STOP", "\n".join(out))
        m.call(site, 0x20003000, 0x20002000, 0, 0)                    # lr RET | 1: outside
        self.assertEqual(cb.decode(p, u.read)[1], [])
        self.assertEqual(cb.counts(p, u.read)[2][0], 1, "counted")
        cb.relog(p, u.read, u, (site,), {site: 1}, None, ((site,), RET, RET + 2))
        m.call(site, 0x20003000, 0x20002000, 0, 0)
        out = cb.decode(p, u.read)[1]
        self.assertEqual([r[0] for r in out], ["store", "dump"])
        self.assertEqual(out[0][4], RET | 1)
        cb.relog(p, u.read, u, (site,), {site: 1}, None, ((site,), RET + 2, RET + 0x100))
        cb.clear(p, u.read, u)
        m.call(site, 0x20003000, 0x20002000, 0, 0)                    # RET | 1 < lo: outside
        self.assertEqual(cb.decode(p, u.read)[1], [])
        cb.relog(p, u.read, u, (site,), {site: 1}, None, None)           # no filter: every call
        m.call(site, 0x20003000, 0x20002000, 0, 0)
        self.assertEqual([r[0] for r in cb.decode(p, u.read)[1]], ["store", "dump"])
        cb.off(p, u.read, u)
        self.assertEqual(cb.state(p, u.read)[0], "clean")

    def test_set_f(self):
        """Set F's sites are all hookable (none dropped); its dumps, returns and caller filter fit the module."""
        p = cb.Plan(IMAGE, "F")
        self.assertEqual(p.sites, list(cb.SETS["F"]))
        self.assertEqual(p.dropped, [])
        for a in cb.RETS["F"]:
            self.assertLess(p.sites.index(a), cb.NRET)
        sites, lo, hi = cb.LRS["F"]
        c = p.module([0] * cb.NSLOT, p.sites, cb.DUMPS["F"], cb.RETS["F"], cb.LRS["F"])
        self.assertEqual(struct.unpack_from("<3I", c, p.syms["st_lrf"]), (1 << p.sites.index(0x280EA068), lo, hi))
        self.assertEqual(c[p.syms["st_ret"]], 0x02, "0x280a8c14: 96 B at r1 at return")

    def test_version_knob_module_left(self):
        """A version knob trial module (LEFT_VK) left in the range is accepted while the version knob's six hook words
        are the image's, refused while one points elsewhere; `on` writes over it."""
        if self.plan.hxf_md5 != "a73c417efb5be91f17b1202bc629294f":
            self.skipTest("LEFT_VK holds the hashes for the v6 image")
        # (2026-12-21: the modules LEFT_VK names, as saved; this commit's version_knob_live module is not one of them,
        # it changes with every version_knob.s change and that tool's reads accept a cb_log module, not this way round)
        mods = [open(p, "rb").read() for p in (os.path.join(MODULES, "vk-02facda.bin"),) if os.path.isfile(p)]
        if not mods:
            self.skipTest("the saved version knob modules (cb_log_modules)")
        for mod in mods:
            self.assertIsNotNone(cb.vk_left(mod), "a LEFT_VK module")
            m = Machine(self.plan)
            u = Unit(m)
            u.write_bulk(cb.TBASE, mod)
            ok, ss, lines = cb.reads(self.plan, u.read)
            self.assertTrue(ok, lines)
            self.assertIn("version knob v7", "\n".join(lines))
            self.assertIn("ok  version knob hook words", "\n".join(lines))
            h = cb.V6_HOOKS[0]
            m.u.mem_write(h, struct.pack("<I", cb.TBASE | 1))
            ok, _, lines = cb.reads(self.plan, u.read)
            self.assertFalse(ok, lines)
            self.assertIn(f"BAD version knob hook words: not the image's at {h:#x}", "\n".join(lines))
            m.u.mem_write(h, self.plan.im.rd(h, 4))
            self.assertNotIn("STOP", "\n".join(cb.on(self.plan, u.read, u, ss, ("notify", "store"))))
            cb.off(self.plan, u.read, u)

    def test_scan_and_save_read_only(self):
        """scan finds floats (within 2e-6) anywhere in its range; save copies bytes; neither writes."""
        import tempfile
        m = Machine(self.plan)
        u = Unit(m)
        m.u.mem_write(0x28400010, struct.pack("<3f", 0.12, 0.5, 0.83))
        m.u.mem_write(0x28500004, struct.pack("<f", 0.8300001))
        u.log.clear()
        got = cb.scan(u.read, [0.12, 0.83], 0x28400000, 0x28600000)
        self.assertEqual([x.split()[0] for x in got], ["0x28400010", "0x28400018", "0x28500004"])
        self.assertIn("@0x28400000 ", got[0])
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x.bin")
            cb.save(u.read, 0x28400000, 0x20, f)
            self.assertEqual(open(f, "rb").read()[16:28], struct.pack("<3f", 0.12, 0.5, 0.83))
        self.assertEqual([x for x in u.log if x[0] != "read"], [])

    def test_dump_logs_the_record_at_a_register(self):
        """Set C: 0x28120ea4 logged with a dump of r2: the 48 B there follow its T50 records; an r2 that is not an
        aligned SRAM / SDRAM address logs no dump; `log` turns the dump off on the unit without a new `on`."""
        c = cb.Plan(IMAGE, "C")
        self.assertEqual(c.dropped, [])
        m, u = Machine(c), None
        u = Unit(m)
        ok, ss, lines = cb.reads(c, u.read)
        self.assertTrue(ok, lines)
        self.assertNotIn("STOP", "\n".join(cb.on(c, u.read, u, ss, ("store",), (0x28120EA4,), {0x28120EA4: 2})))
        rec = bytes(range(0x30, 0x60))
        m.u.mem_write(0x20002000, rec)

        def run(r2):
            mu = m.u
            sp = STACK - 0x40
            for reg, v in zip(REGS, (0x505C, 0x700, r2, 2)):
                mu.reg_write(reg, v)
            mu.reg_write(UC_ARM_REG_SP, sp)
            mu.reg_write(UC_ARM_REG_LR, RET | 1)
            mu.emu_start(0x28120EA4 | 1, 0x28120EA8, count=10_000)
            self.assertEqual(mu.reg_read(UC_ARM_REG_PC), 0x28120EA8)
            self.assertEqual([mu.reg_read(x) for x in REGS], [0x505C, 0x700, r2, 2])
        run(0x20002000)
        out = cb.decode(c, u.read)[1]
        self.assertEqual([r[0] for r in out], ["store", "dump"])
        self.assertEqual(out[1][2], 0x28120EA4)
        self.assertEqual(out[1][3], list(struct.unpack("<12I", rec)))
        self.assertTrue(any(" T58 dump  0x28120ea4  33323130" in x for x in cb.trace(c, u.read)))
        for bad in (0x20002002, 0x12345678, 0x29F00000):
            cb.clear(c, u.read, u)
            run(bad)
            self.assertEqual([r[0] for r in cb.decode(c, u.read)[1]], ["store"], hex(bad))
        before = u.read(cb.TBASE, c.fixed)
        self.assertIn("logged now: 0x28120ea4; dumps: none", cb.relog(c, u.read, u, (0x28120EA4,), {})[-1])
        self.assertEqual(u.read(cb.TBASE, c.fixed), before, "relog: the code untouched")
        cb.clear(c, u.read, u)
        run(0x20002000)
        self.assertEqual([r[0] for r in cb.decode(c, u.read)[1]], ["store"])
        self.assertIn("nothing written", cb.relog(self.plan, u.read, u, (), {})[0], "another set's plan: refused")
        cb.off(c, u.read, u)
        self.assertEqual(cb.state(c, u.read)[0], "clean")

    def test_set_b_on_then_off_and_state_with_set_a(self):
        """state, clear, trace and off work whichever set is on; `on` with the other set refuses while one is on and
        may write over the other's module once it is off."""
        b = cb.Plan(IMAGE, "B")
        self.assertEqual(self.plan.watch, b.watch)
        m = Machine(b)
        u = Unit(m)
        ok, ss, lines = cb.reads(b, u.read)
        self.assertTrue(ok, lines)
        self.assertNotIn("STOP", "\n".join(cb.on(b, u.read, u, ss, ("notify", "store"), (0x2813D720,))))
        self.assertEqual(cb.state(self.plan, u.read)[0], "on")
        self.assertFalse(cb.reads(self.plan, u.read)[0], "set A while B is on: refused")
        self.assertIn("ring and counts 0", cb.clear(self.plan, u.read, u)[0])
        cb.off(self.plan, u.read, u)
        self.assertEqual(cb.state(b, u.read)[0], "clean")
        self.assertTrue(all(u.read(a, 4) == b.site_image[a] for a in b.watch))
        ok, ss, lines = cb.reads(self.plan, u.read)
        self.assertTrue(ok, lines)
        self.assertIn("set B module, left", "\n".join(lines))

    def test_a_value_change_logged_and_passed_on(self):
        base = Machine(self.plan)
        base.call(0x2813BA7C, ENGINE, 5, QUERY, REC)
        m, u = self.on()
        self.assertEqual(cb.state(self.plan, u.read)[0], "on")
        m.call(0x2813BA7C, ENGINE, 5, QUERY, REC)
        self.assertEqual(len(m.got), 1)
        self.assertEqual(m.got[0], base.got[0], "the callback sees the call as without the trial")
        k, r, sp, lr, msg = m.got[0]
        self.assertEqual(k, 2)                                       # engine + 0x42b8
        (calls, skipped, scalls, _), out = cb.decode(self.plan, u.read)
        self.assertEqual(calls[2], 1)
        self.assertEqual(len(out), 1)
        _, i, k, code, words, lrs, senders = out[0]
        self.assertEqual((k, code), (2, 0x1406))
        self.assertEqual(words[:2], list(struct.unpack_from("<2I", msg, 8)))
        self.assertEqual(lrs, [RET | 1], "the notifier's return address: its caller")
        self.assertIn(0x2813BA7C, [n[0] for n in senders])
        self.assertTrue(any("code 0x1406" in x and "ret 0x20000101" in x for x in cb.trace(self.plan, u.read)))

    def test_meters_counted_not_logged(self):
        m, u = self.on()
        for _ in range(3):
            m.fire(7, 0x280C)                                         # a meter on engine + 0x42cc
        m.fire(9, 0x2B0E)                                             # a meter on engine + 0x42d4
        m.call(0x2813BAD4, ENGINE, 5, 7)                              # 0x1707: logged
        self.assertEqual([g[0] for g in m.got], [7, 7, 7, 9, 3], "every call still reaches its callback")
        (calls, skipped, _, _), out = cb.decode(self.plan, u.read)
        self.assertEqual((calls[7], calls[9], calls[3]), (3, 1, 1))
        self.assertEqual(skipped, (3, 0, 1, 0))
        self.assertEqual([(o[2], o[3]) for o in out], [(3, 0x1707)])

    def test_other_words_and_a_word_of_0(self):
        m, u = self.on(zero=(9,))
        self.assertEqual(struct.unpack("<I", u.read(ENGINE + cb.SLOT0 + 36, 4))[0], 0, "no listener: left 0")
        m.call(0x2813BAD4, ENGINE, 5, 7)                              # 0x1707 on engine + 0x42bc
        m.call(0x2813BB14, ENGINE, 5, 7)                              # 0x1808 on engine + 0x42c0
        self.assertEqual([g[0] for g in m.got], [3, 4])
        self.assertEqual([(o[2], o[3], o[5]) for o in self.notes(u)], [(3, 0x1707, [RET | 1]), (4, 0x1808, [RET | 1])])

    def test_ring_wraps_and_clear(self):
        m, u = self.on()
        for _ in range(60):
            m.call(0x2813BA7C, ENGINE, 5, QUERY, REC)
        (calls, *_), out = cb.decode(self.plan, u.read)
        self.assertEqual(calls[2], 60)
        self.assertEqual(len(out), cb.N // 5)
        self.assertEqual([o[1] for o in out], list(range(300 - 5 * len(out), 300, 5)))
        cb.clear(self.plan, u.read, u)
        (calls, skipped, scalls, _), out = cb.decode(self.plan, u.read)
        self.assertEqual((out, sum(calls), sum(skipped), sum(scalls)), ([], 0, 0, 0), "clear: the ring and the counts")
        m.call(0x2813BA7C, ENGINE, 5, QUERY, REC)
        self.assertEqual(len(cb.decode(self.plan, u.read)[1]), 1)

    def test_store_site_runs_as_before_and_logs(self):
        """A leaf site (0x28125f90: ldr r0, [r0, #0xc]; adds r0, #4; b.w ...): the same result with the hook, counted,
        logged with its arguments and the caller's return address."""
        site, obj = 0x28125F90, 0x20002000
        base = Machine(self.plan)
        base.leaf(0x28116818)
        base.u.mem_write(obj + 0xC, struct.pack("<I", 0x20003000))
        base.call(site, obj, 0x11, 0x22, 0x33)
        want = [base.u.reg_read(x) for x in REGS]
        m, u = self.on(hooks=("notify", "store"), log=(site, 0x28120EA4))
        self.assertEqual(u.read(site, 4), self.plan.site_trial[site])
        m.leaf(0x28116818)
        m.u.mem_write(obj + 0xC, struct.pack("<I", 0x20003000))
        m.call(site, obj, 0x11, 0x22, 0x33)
        self.assertEqual([m.u.reg_read(x) for x in REGS], want)
        (_, _, scalls, entries), out = cb.decode(self.plan, u.read)
        self.assertEqual(scalls[entries.index(site)], 1)
        st = [r for r in out if r[0] == "store"]
        self.assertEqual([(r[2], r[3][:4], r[4]) for r in st], [(site, [obj, 0x11, 0x22, 0x33], RET | 1)])

    def test_store_prologue_replayed(self):
        """0x28120ea4 (push.w {r4-r9, lr}): through its thunk it reaches 0x28120ea8 with that push done, r0-r3 kept
        and the caller's stack words logged."""
        m, u = self.on(hooks=("store",), log=(0x28120EA4,))
        mu = m.u
        sp = STACK - 0x40
        mu.mem_write(sp, struct.pack("<3I", 1, 0x20001100, 1))
        for reg, v in zip(REGS, (0x505C, 0x700, 0, 2)):
            mu.reg_write(reg, v)
        mu.reg_write(UC_ARM_REG_SP, sp)
        mu.reg_write(UC_ARM_REG_LR, RET | 1)
        mu.emu_start(0x28120EA4 | 1, 0x28120EA8, count=10_000)
        self.assertEqual(mu.reg_read(UC_ARM_REG_PC), 0x28120EA8)
        self.assertEqual(mu.reg_read(UC_ARM_REG_SP), sp - 28)
        self.assertEqual([mu.reg_read(x) for x in REGS], [0x505C, 0x700, 0, 2])
        self.assertEqual(struct.unpack("<I", bytes(mu.mem_read(sp - 4, 4)))[0], RET | 1, "lr pushed as the caller left it")
        st = [r for r in cb.decode(self.plan, u.read)[1] if r[0] == "store"]
        self.assertEqual(st[-1][2:], (0x28120EA4, [0x505C, 0x700, 0, 2, 1, 0x20001100, 1, st[-1][3][7]], RET | 1))

    def test_off_puts_every_word_back(self):
        m, u = self.on(hooks=("notify", "store"), zero=(9,))
        before = [struct.pack("<I", (CBS + 16 * k) | 1) for k in range(9)]
        u.log.clear()
        cb.off(self.plan, u.read, u)
        patched = [a for kd, a, *_ in u.log if kd == "patch"]
        self.assertEqual(patched, sorted(self.plan.sites, reverse=True) +
                         [ENGINE + cb.SLOT0 + 4 * k for k in range(8, -1, -1)])
        self.assertEqual([u.read(ENGINE + cb.SLOT0 + 4 * k, 4) for k in range(9)], before)
        self.assertTrue(all(u.read(a, 4) == self.plan.site_image[a] for a in self.plan.sites))
        self.assertEqual(cb.state(self.plan, u.read)[0], "clean")
        n = cb.decode(self.plan, u.read)[0][0][2]
        m.call(0x2813BA7C, ENGINE, 5, QUERY, REC)
        self.assertEqual(cb.decode(self.plan, u.read)[0][0][2], n, "off: no longer logged")
        self.assertEqual(m.got[-1][0], 2)
        ok, _, lines = cb.reads(self.plan, u.read)
        self.assertTrue(ok, lines)                                    # the module left: on again is fine

    def test_an_earlier_module_left_is_accepted(self):
        """With every word clean, an earlier cb_log module (LEFT, by its code's hash; its ring whatever it holds) may be
        written over; an unknown one may not."""
        m = Machine(self.plan)
        u = Unit(m)
        old = bytes(range(1, 0xE9)) + bytes(0x200 - 0xE8) + b"CBLG" + bytes(range(200))
        u.write_bulk(cb.TBASE, old)
        self.assertFalse(cb.reads(self.plan, u.read)[0], "unknown: refused")
        keep = cb.LEFT
        cb.LEFT = (("cb_log 025876f", 0xE8, __import__("hashlib").sha256(old[:0xE8]).hexdigest()),)
        try:
            ok, ss, lines = cb.reads(self.plan, u.read)
            self.assertTrue(ok, lines)
            self.assertIn("025876f module, left", "\n".join(lines))
            self.assertNotIn("STOP", "\n".join(cb.on(self.plan, u.read, u, ss)))
        finally:
            cb.LEFT = keep
        cb.off(self.plan, u.read, u)
        u.write_bulk(cb.TBASE + cb.RING + 16, bytes(range(256)))          # this module's ring: anything
        self.assertTrue(cb.reads(self.plan, u.read)[0])

    def test_refusals(self):
        spoil = (lambda m: m.u.mem_write(cb.TBASE + 8, b"\x01"),                      # another module there
                 lambda m: m.u.mem_write(cb.ENGINE_PTR, b"\x02\0\0\0"),               # no engine
                 lambda m: m.u.mem_write(ENGINE + cb.SLOT0, struct.pack("<I", cb.TBASE + 0x21)),  # into the range
                 lambda m: m.u.mem_write(ENGINE + cb.SLOT0 + 4, struct.pack("<I", 0x20000300)),   # even
                 lambda m: m.u.mem_write(0x28120EA4, b"\x01\x02\x03\x04"),            # a store site not the image's
                 lambda m: m.u.mem_write(0x28118168, b"\x01\x02\x03\x04"))            # nor one of the first list's
        for k, s in enumerate(spoil):
            m = Machine(self.plan)
            s(m)
            u = Unit(m)
            self.assertFalse(cb.reads(self.plan, u.read)[0], k)

    def test_half_on_then_off(self):
        m = Machine(self.plan)
        u = Unit(m)
        ok, ss, _ = cb.reads(self.plan, u.read)
        u.write_bulk = lambda a, b: None
        self.assertIn("no word moved", cb.on(self.plan, u.read, u, ss)[-1])
        self.assertEqual(cb.state(self.plan, u.read)[0], "clean")
        m, u = self.on(hooks=("store",))
        u.patch_atomic(self.plan.sites[3], self.plan.site_image[self.plan.sites[3]])
        self.assertEqual(cb.state(self.plan, u.read)[0], "on")
        self.assertFalse(cb.reads(self.plan, u.read)[0])
        cb.off(self.plan, u.read, u)
        self.assertEqual(cb.state(self.plan, u.read)[0], "clean")

    def test_dry_run_connects_nothing(self):
        import contextlib
        import io
        out = io.StringIO()
        sys.modules.pop("floor_poke", None)
        sys.argv = ["cb_log_live.py", "on", IMAGE, "--hooks", "notify,store", "--log", "0x28120ea4"]
        with contextlib.redirect_stdout(out):
            cb.main()
        self.assertIn("dry run: nothing connected", out.getvalue())
        self.assertIn("store sites logged: 0x28120ea4", out.getvalue())
        out = io.StringIO()
        sys.argv = ["cb_log_live.py", "on", IMAGE, "--set", "B", "--hooks", "notify,store", "--log", "set"]
        with contextlib.redirect_stdout(out):
            cb.main()
        self.assertIn("set B: 32 store sites", out.getvalue())
        self.assertNotIn("0x2811d4ec", out.getvalue().split("store sites logged:")[1].split("\n")[0], "HOT: counted only")
        self.assertNotIn("floor_poke", sys.modules)


if __name__ == "__main__":
    unittest.main()