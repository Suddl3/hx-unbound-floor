"""version_knob: the stock knob panel's key listener, turn handler, turn step, selection store and knob draw windows of
firmware 3.80.0, run in unicorn with m4/version_knob.bin and its patches written over them. The leaf calls around
them are stand-ins (the selected block, the preset object, a block's descriptor, the redraw, the text and name
setters, the slider, the parameter reads and writes, and the stock type change itself: "stubbed body" in a test's name
says the type change is the stand-in's, not the firmware's). Needs the stock .hxf (not in the repository): point
HX_FLOOR_HXF at Helix_Floor_v3.80.0_0x7d01f5efb.hxf; skipped without it.

    HX_FLOOR_HXF=... python -m pytest test_version_knob.py
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_knob as vk  # noqa: E402
import settings  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

STOCK_HXF = os.environ.get("HX_FLOOR_HXF")
BASE = 0x1001A8C0                       # where the SMNLFIV amp-list build puts it (any word-aligned RAM address works)
PANEL, SEL_WORD = vk.PANEL, vk.SEL_WORD
LISTENER, TURNS = 0x280AFFFC, 0x280AE6D8
PLACE = settings.registry("version_knob.lock")
LOCK_WORD = settings.RECORDS + settings.RECORD * PLACE.word + settings.VALUE
EVENT, DESC, OBJ, TEXT, NAMEBUF, STACK, RET = 0x20001000, 0x20002000, 0x2A000000, 0x20003000, 0x20003800, 0x20008000, \
    0x20000100
ITEMS, OLD = 0x20004000, 0x20000201     # the fake folder items; the amp list's old assign target (a stand-in)
AMP, IR = 100, 444
SYM = {380: 0x1094, 516: 0x109D, 572: 0x109F, 383: 0x1097, 768: 0x109B}
PID_OF_SYM = {s: p for p, s in SYM.items()}
DEFAULTS = [(2, 1)] + [(3, 0x3F000000)] * 6 + [(1, 0)]     # (type, value) of the 8 parameters after a type change
KEPT = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
        UC_ARM_REG_R11)
STUBS = {
    0x281043E8: "sel", 0x281043EC: "reselect", 0x28114A1C: "obj", 0x28148CCC: "desc",
    0x28148528: "zero", 0x28148548: "zero", 0x281474D8: "zero", 0x281474DC: "zero",
    0x280ADCA8: "redraw", 0x2814A3DC: "reset", 0x280CDE30: "text", 0x280CD804: "name", 0x280CD8C4: "slider",
    0x2814B134: "adjust", 0x280A8D68: "assign", 0x280926DC: "query", 0x28150828: "zero", 0x28148088: "zero",
    0x2809287C: "scratch", 0x2809290C: "zero", 0x28092B54: "zero", 0x28092BAC: "page", 0x28139A24: "zero",
    0x2814A834: "info",
    0x2813AAB8: "get", 0x28148A8C: "change", 0x28134ED0: "model", 0x2813C554: "engine", 0x28137AF0: "one",
    0x2813C454: "one", 0x2813E18C: "resolve", 0x2813E63C: "lock", 0x2813E654: "unlock", 0x2814A238: "default",
    0x2813BA7C: "set", OLD & ~1: "old", 0x2813D05C: "idof", 0x28120EA4: "store",
    0x281439B4: "recin", 0x28105608: "where",
}

_SEGS = None


def segs():
    global _SEGS
    if _SEGS is None:
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(STOCK_HXF)
        im = sm.Image(sm.pa.get_entry_swapped(data, sm.E_MAIN))
        _SEGS = (im, [(d, bytes(im.b[p:p + l])) for _, p, l, d, _ in im.segs])
    return _SEGS


class Mem:
    def __init__(self, u):
        self.u = u

    def rd(self, va, n):
        return bytes(self.u.mem_read(va, n))

    def wr(self, va, b):
        self.u.mem_write(va, bytes(b))


def lock_word(on):
    """The pack word with the lock field at `on` (the field holds value ^ default, settings.py), the other fields 0."""
    return settings.PACK_WORD | ((on ^ 1) << PLACE.lsb)


class Floor:
    def __init__(self, hooked=True, lock=1, word=None, versions=(380, 516, 572)):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000), (OBJ, 0x10000)):
            u.mem_map(b, s)
        for d, b in segs()[1]:
            u.mem_write(d, b)
        anc = []
        for i, pid in enumerate((380, 516, 572)):           # the folder: A2 Lite, Lite 16, Lite 14 items, then the Full
            it = bytearray(48)
            struct.pack_into("<IIi", it, 0, 0, SYM[pid], -1)
            struct.pack_into("<H", it, 0xC, pid)
            u.mem_write(ITEMS + 48 * i, bytes(it))
            anc.append(ITEMS + 48 * i if pid in versions else 0)
        it = bytearray(48)
        struct.pack_into("<IIi", it, 0, 0, SYM[383], -1)
        u.mem_write(ITEMS + 48 * 3, bytes(it))
        u.mem_write(0x281342E8, struct.pack("<I", ITEMS))
        u.mem_write(0x281342E8 + 0x130, struct.pack("<I", 4))
        self.code, self.syms = vk.build(anc, OLD)
        if hooked:
            u.mem_write(BASE, self.code)
            for va, b in vk.site_patches(BASE, self.syms).items():
                u.mem_write(va, b)
        u.mem_write(LOCK_WORD, struct.pack("<I", lock_word(lock) if word is None else word))
        self.blocks, self.params, self.calls = {}, {}, []
        self.refuse = False
        self.preset = (1, 5)                                # the setlist and the preset now
        self.later, self.queued = False, None              # later: the type change lands after the call returns
        self.filter, self.a2only = False, (9,)              # the filter's stand-in: number 9 holds an A2 Lite capture only
        self.select(5, 0, 380)
        for a in STUBS:
            u.hook_add(UC_HOOK_CODE, self._stub, begin=a, end=a)

    def select(self, word, path, pid):
        self.u.mem_write(SEL_WORD, struct.pack("<I", word))
        self.u.mem_write(SEL_WORD + 4, bytes([path]))
        self.blocks[word] = pid
        self.params[word] = [(2, 9), (3, 0x3F1EB852), (3, 0x3E000000), (3, 0x3F400000), (3, 0x3F000000),
                             (3, 0x3F666666), (3, 0x3F333333), (1, 1)]

    def _stub(self, u, addr, size, _):
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        kind, ret = STUBS[addr], 0
        sp = u.reg_read(UC_ARM_REG_SP)
        if kind == "sel":
            if r[0]:
                u.mem_write(r[0], bytes(u.mem_read(SEL_WORD + 4, 1)))
            ret = struct.unpack("<I", u.mem_read(SEL_WORD, 4))[0]
        elif kind == "where":                               # (&setlist, &preset)
            for at, v in zip(r, self.preset):
                if at:
                    u.mem_write(at, struct.pack("<I", v))
        elif kind == "obj":
            ret = OBJ
        elif kind == "desc":
            pid = self.blocks.get(r[1])
            if pid is None:
                ret = -1
            else:
                d = bytearray(u.mem_read(r[2], 0x34))
                d[1:5] = struct.pack("<I", pid)
                d[12] = 12
                d[0x14:0x1C] = struct.pack("<2I", 8, 0)
                u.mem_write(r[2], bytes(d))
        elif kind == "query":
            q = struct.unpack("<I", u.mem_read(sp + 8, 4))[0]
            u.mem_write(q + 4, struct.pack("<I", r[0]))
        elif kind == "info":
            u.mem_write(r[2] + 0x25, b"\x01")
        elif kind == "scratch":
            ret = OBJ + 0x100
        elif kind == "one":
            ret = 1
        elif kind == "text":
            self.calls.append(("text", r[0], bytes(u.mem_read(r[1], 40)).split(b"\0")[0]))
        elif kind == "name":
            self.calls.append(("name", r[0], bytes(u.mem_read(r[1], 40)).split(b"\0")[0]))
        elif kind == "slider":
            self.calls.append(("slider", r[0], r[1]))
        elif kind == "get":                                 # (ctx, block, query, out)
            w0, i = struct.unpack("<iI", u.mem_read(r[2], 8))
            ps = self.params.get(r[1])
            self.calls.append(("get", i))
            if ps is None or w0 != -2 or i >= len(ps):
                ret = -1
            else:
                u.mem_write(r[3], bytes([ps[i][0]]) + struct.pack("<I", ps[i][1]))
        elif kind == "model":                               # (symbol, &u16): the model a key carries (here = symbol)
            u.mem_write(r[1], struct.pack("<H", r[0] & 0xFFFF))
        elif kind == "change":                              # the stock type change: STUBBED (the body is not run)
            key = bytes(u.mem_read(r[2], 9))
            self.calls.append(("change", r[1], key, r[3]))
            if self.refuse:
                ret = -0x2B
            elif self.later:                                # queued: the block changes when finish() runs
                self.queued = (r[1], PID_OF_SYM[key[1] | key[2] << 8])
            else:
                self.blocks[r[1]] = PID_OF_SYM[key[1] | key[2] << 8]
                self.params[r[1]] = list(DEFAULTS)
        elif kind == "default":                             # the reset's default lookup: its record is {1, is-default}
            rec = struct.unpack("<I", u.mem_read(sp, 4))[0]  # (0x2814a35e), never a value (the v1 keep's fault)
            u.mem_write(rec, bytes([1, 1, 0, 0, 0]))
            self.calls.append(("default",))
        elif kind == "resolve":                             # (eng, block, query word 0, out): the block resolved
            self.resolved = r[1]
        elif kind == "idof":                                # (eng, resolved, out 0x50, &id)
            u.mem_write(r[3], struct.pack("<I", 0x700))
        elif kind == "store":                               # (eng + 0x505c, id, 0, index; flag, &record, 1): THE set
            flag, recp, last = struct.unpack("<3I", u.mem_read(sp, 12))
            assert (r[0], r[1], r[2], flag, last) == (0x505C, 0x700, 0, 1, 1), (r, flag, last)
            rec = bytes(u.mem_read(recp, 8))                # the inner form: {u8 type, 3 pad, u32 value at +4}
            ps = self.params[self.resolved]
            assert 1 <= rec[0] <= 5 and rec[0] == ps[r[3]][0], rec
            ps[r[3]] = (rec[0], struct.unpack_from("<I", rec, 4)[0])
            self.calls.append(("set", r[3], ps[r[3]]))
        elif kind == "recin":                               # 0x281439b4 (outer, inner out): the stock's converter
            o = bytes(u.mem_read(r[0], 5))
            v = o[1] if o[0] == 1 else struct.unpack_from("<I", o, 1)[0] if o[0] in (2, 3) else 0
            u.mem_write(r[1], bytes([o[0], 0x11, 0x22, 0x33]) + struct.pack("<I", v))
            u.reg_write(UC_ARM_REG_R0, 0)
        elif kind == "set":                                 # (eng, block, query {-2, i, 0}, record): an announcement
            w0, i, w2 = struct.unpack("<iIi", u.mem_read(r[2], 12))   # only (on the Floor it stores nothing)
            rec = bytes(u.mem_read(r[3], 5))
            assert (w0, w2) == (-2, 0) and 1 <= rec[0] <= 5, (w0, w2, rec)
            self.calls.append(("announce", i))
        elif kind == "adjust" and self.filter and r[3] == 0:  # the IR/NAM filter's settle (step 0): a number the
            ps = self.params.get(r[1])                        # block's version cannot play -> the first it can (1)
            if ps and self.blocks.get(r[1]) in (516, 572) and ps[0][1] in self.a2only:
                ps[0] = (ps[0][0], 1)
        elif kind == "old":
            self.calls.append(("old",) + tuple(r))
        if kind in ("redraw", "reset", "adjust", "assign", "page", "reselect", "lock", "unlock"):
            self.calls.append((kind,) + tuple(r))
        u.reg_write(UC_ARM_REG_R0, ret & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def finish(self):
        """The queued type change lands (its defaults with it)."""
        block, pid = self.queued
        self.blocks[block], self.params[block], self.queued = pid, list(DEFAULTS), None

    def trace(self):
        return vk.decode_trace(bytes(self.u.mem_read(vk.TRACE, vk.TRACE_SIZE)))

    def panel(self, kind=0, page=0, held=0, shown=1):
        u = self.u
        u.mem_write(PANEL, bytes([shown]))
        u.mem_write(PANEL + 0x60, bytes([kind, 0, page]))
        u.mem_write(PANEL + 0x80, bytes(16))
        u.mem_write(PANEL + 0x90, bytes([held]))

    def byte(self, va):
        return self.u.mem_read(va, 1)[0]

    def state(self):
        """The state the module holds for the selection now (None: none yet, the start state applies)."""
        b = BASE + self.syms["vk_bound"]
        if not self.byte(b) or self.u.mem_read(b + 4, 4) != self.u.mem_read(SEL_WORD, 4):
            return None
        return {0: "amp", 1: "locked", 2: "version"}[self.byte(b + 1)]

    def call(self, at, r0=0, r1=0, r2=0, r3=0, sp=STACK, count=2_000_000):
        u = self.u
        self.calls = []
        for reg, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), (r0, r1, r2, r3)):
            u.reg_write(reg, v & 0xFFFFFFFF)
        for k, reg in enumerate(KEPT):
            u.reg_write(reg, 0x1111 * (k + 1))
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_LR, RET | 1)
        u.emu_start(at | 1, RET, count=count)
        pc = u.reg_read(UC_ARM_REG_PC)
        assert pc == RET, hex(pc)
        assert u.reg_read(UC_ARM_REG_SP) == sp, "stack not restored"
        assert [u.reg_read(r) for r in KEPT] == [0x1111 * (k + 1) for k in range(8)], "saved registers changed"
        return u.reg_read(UC_ARM_REG_R0)

    def key(self, code, value):
        self.u.mem_write(EVENT, bytes([1, code, 0, 0]) + struct.pack("<I", value))
        self.call(LISTENER, EVENT, PANEL)
        return self.calls

    def press(self, knob=0):
        return self.key(12 + knob, 1)

    def release(self, knob=0):
        return self.key(12 + knob, 2)

    def hold(self, knob=0):
        return self.key(12 + knob, 5)

    def short_press(self, knob=0):
        self.press(knob)
        return self.release(knob)

    def turn(self, knob=0, delta=1):
        self.u.mem_write(EVENT, bytes([2, knob, 0, 0]) + struct.pack("<i", delta))
        self.call(TURNS, EVENT, PANEL)
        return self.calls

    def store(self, word, path):
        self.call(vk.SEL_STORE, word, path)
        return self.calls

    def draw(self, knob, pid, page=0, kind=0, window=vk.TEXT7, text=b"12", slider=0x3E800000):
        """Knob `knob` drawn from a value text window to the slider call: -> (the text, the slider value)."""
        u = self.u
        u.mem_write(TEXT, text + b"\0")
        u.mem_write(DESC, bytes(0x34))
        u.mem_write(DESC + 1, struct.pack("<I", pid))
        u.mem_write(PANEL + 0x60, bytes([kind, 0, page]))
        u.mem_write(STACK + 0xB0, struct.pack("<I", slider))
        u.reg_write(UC_ARM_REG_R4, knob)
        u.reg_write(UC_ARM_REG_R5, DESC)
        u.reg_write(UC_ARM_REG_R10, NAMEBUF)                # (sl is the name, not the panel, at these windows)
        u.reg_write(UC_ARM_REG_R7 if window == vk.TEXT7 else UC_ARM_REG_R8, TEXT)
        u.reg_write(UC_ARM_REG_SP, STACK)
        self.calls = []
        u.emu_start(window | 1, 0x280AD378, count=100_000)
        assert u.reg_read(UC_ARM_REG_PC) == 0x280AD378 and u.reg_read(UC_ARM_REG_SP) == STACK
        texts = [c for c in self.calls if c[0] == "text"]
        sl = [c for c in self.calls if c[0] == "slider"]
        assert len(texts) == 1 and texts[0][1] == knob and len(sl) == 1 and sl[0][1] == knob, self.calls
        return texts[0][2], sl[0][2]

    def name(self, knob, pid, page=0, label=b"Model"):
        """Knob `knob`'s name set from the name window (0x280ad3b2 on): -> the name."""
        u = self.u
        u.mem_write(NAMEBUF, label + b"\0")
        u.mem_write(DESC, bytes(0x34))
        u.mem_write(DESC + 1, struct.pack("<I", pid))
        u.mem_write(PANEL + 0x60, bytes([0, 0, page]))
        u.reg_write(UC_ARM_REG_R4, knob)
        u.reg_write(UC_ARM_REG_R5, DESC)
        u.reg_write(UC_ARM_REG_R10, NAMEBUF)
        u.reg_write(UC_ARM_REG_SP, STACK)
        self.calls = []
        u.emu_start(0x280AD3B2 | 1, vk.NAME_RET, count=100_000)
        assert u.reg_read(UC_ARM_REG_PC) == vk.NAME_RET and u.reg_read(UC_ARM_REG_SP) == STACK
        names = [c for c in self.calls if c[0] == "name"]
        assert len(names) == 1 and names[0][1] == knob, self.calls
        return names[0][2]


def kinds(calls):
    return [c[0] for c in calls]


def refused(turned):
    """What the stock step did for a press-and-turn's detents: [] when refused (the handler's own redraw of the
    panel, (panel, 0), on the third detent is the stock's, before the step)."""
    return [c for calls in turned for c in calls if c[0] in ("assign", "adjust", "change", "reset")]


HAVE = bool(STOCK_HXF and os.path.isfile(STOCK_HXF))


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestLockOn(unittest.TestCase):
    """The lock setting On (default): Locked -> Amp -> Version -> Locked on a Lite-family block."""
    def setUp(self):
        self.f = Floor()
        self.f.panel()

    def test_without_hook(self):
        f = Floor(hooked=False)
        f.panel()
        self.assertIn("adjust", kinds(f.turn()))
        self.assertIn("reset", kinds(f.short_press()))

    def test_starts_locked_turn_and_press_and_turn_refused(self):
        f = self.f
        self.assertIsNone(f.state())
        for delta in (1, -1, 4):
            self.assertEqual(f.turn(delta=delta), [], "a locked turn reached the stock step")
        f.press()
        self.assertEqual(refused([f.turn() for _ in range(3)]), [], "a locked press-and-turn reached the stock")
        self.assertEqual(kinds(f.release()), [], "a release after turns: nothing")

    def test_press_cycles_locked_amp_version(self):
        f = self.f
        for want in ("amp", "version", "locked", "amp"):
            calls = f.short_press()
            self.assertEqual(f.state(), want)
            self.assertNotIn("reset", kinds(calls))
            self.assertEqual([c[:3] for c in calls if c[0] == "redraw"], [("redraw", PANEL, 1)], calls)
            self.assertEqual(f.byte(PANEL + 0x80), 0, "knob 1 disarmed")

    def test_full_and_pedal_cycle_locked_amp(self):
        for pid in (383, 768):
            f = Floor()
            f.panel()
            f.select(5, 0, pid)
            self.assertEqual(f.turn(), [], pid)
            seen = []
            for _ in range(4):
                f.short_press()
                seen.append(f.state())
            self.assertEqual(seen, ["amp", "locked", "amp", "locked"], pid)

    def test_amp_mode_is_stock(self):
        f = self.f
        f.short_press()
        stock = Floor(hooked=False)
        stock.panel()
        self.assertEqual(f.turn(delta=-2), stock.turn(delta=-2), "a turn: the stock's calls")
        for g in (f, stock):
            g.press()
            g.turned = [g.turn() for _ in range(3)]
            g.after = g.release()
        self.assertIn("assign", kinds(f.turned[2]), "press-and-turn: the stock's controller page")
        self.assertEqual(f.turned, stock.turned)
        self.assertEqual(kinds(f.after), kinds(stock.after))
        self.assertEqual(f.state(), "amp", "a press-and-turn leaves the state")

    def test_hold_is_stock_in_every_state(self):
        for presses in (0, 1, 2):
            f = Floor()
            f.panel()
            for _ in range(presses):
                f.short_press()
            before = f.state()
            stock = Floor(hooked=False)
            stock.panel()
            for g in (f, stock):
                g.press()
                g.hold_calls = g.hold()
                g.after = g.release()
            self.assertIn("page", kinds(f.hold_calls))
            self.assertEqual(f.hold_calls, stock.hold_calls, presses)
            self.assertEqual(kinds(f.after), kinds(stock.after), presses)
            self.assertEqual(f.state(), before)

    def test_version_mode_press_and_turn_refused(self):
        f = self.f
        f.short_press()
        f.short_press()
        self.assertEqual(f.state(), "version")
        f.press()
        self.assertEqual(refused([f.turn() for _ in range(3)]), [])
        self.assertEqual(kinds(f.release()), [])
        self.assertEqual(f.blocks[5], 380, "no type change")

    def test_reselect_starts_locked(self):
        f = self.f
        f.short_press()
        f.short_press()
        self.assertEqual(f.state(), "version")
        self.assertEqual(f.store(5, 0), [])
        self.assertIsNone(f.state())
        self.assertEqual(f.turn(), [], "locked again")
        f.short_press()
        self.assertEqual(f.state(), "amp", "Locked -> Amp after the reselect")

    def test_other_blocks_knobs_pages_stock(self):
        f = self.f
        for knob in range(1, 6):
            self.assertIn("adjust", kinds(f.turn(knob)), knob)
            self.assertIn("reset", kinds(f.short_press(knob)), knob)
        f.panel(page=1)
        self.assertIn("adjust", kinds(f.turn()))
        self.assertIn("reset", kinds(f.short_press()))
        for pid in (AMP, IR):
            g = Floor()
            g.panel()
            g.select(7, 0, pid)
            self.assertIn("adjust", kinds(g.turn()), pid)
            self.assertIn("reset", kinds(g.short_press()), pid)

    def test_second_model_path_is_stock(self):
        f = self.f
        f.select(5, 1, 380)
        self.assertIn("adjust", kinds(f.turn()))

    def test_no_pack_magic_reads_the_default_on(self):
        f = Floor(word=0)
        f.panel()
        self.assertEqual(f.turn(), [])


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestLockOff(unittest.TestCase):
    """The lock setting Off: Amp <-> Version on a Lite-family block, the stock press on Full / Pedal."""
    def test_starts_in_amp_and_flips(self):
        f = Floor(lock=0)
        f.panel()
        self.assertIn("adjust", kinds(f.turn()), "Amp: a stock turn")
        seen = []
        for _ in range(3):
            f.short_press()
            seen.append(f.state())
        self.assertEqual(seen, ["version", "amp", "version"])

    def test_full_pedal_press_is_stock(self):
        for pid in (383, 768):
            f = Floor(lock=0)
            f.panel()
            f.select(5, 0, pid)
            self.assertIn("reset", kinds(f.short_press()), pid)
            self.assertIn("adjust", kinds(f.turn()), pid)

    def test_reselect_starts_in_amp(self):
        f = Floor(lock=0)
        f.panel()
        f.short_press()
        self.assertEqual(f.state(), "version")
        f.store(6, 0)
        f.blocks[6] = 516
        self.assertIn("adjust", kinds(f.turn()), "Amp after a selection")

    def test_draw_amp_mode_stock(self):
        f = Floor(lock=0)
        self.assertEqual(f.draw(0, 380), (b"12", 0x3E800000))
        self.assertEqual(f.name(0, 380), b"Model")


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestVersionStep(unittest.TestCase):
    """A turn in Version mode: the keep wrapper around the joystick's type change (stubbed body)."""
    def version(self, pid, lock=1):
        f = Floor(lock=lock)
        f.panel()
        f.select(5, 0, pid)
        while f.state() != "version":
            f.short_press()
        f.draw(0, pid)                                      # the press's redraw: knob 1 shown as "Version"
        return f

    def test_step_order_and_values_kept_stubbed_body(self):
        f = self.version(380)
        before = list(f.params[5])
        calls = f.turn(delta=1)
        k = kinds(calls)
        self.assertEqual(k[:9], ["get"] * 9, "the number (for vk_versions), then the 8 parameters read first")
        self.assertEqual(k[9], "change")
        self.assertEqual(calls[9][2], bytes([0, 0x9D, 0x10, 0, 0, 0xFF, 0xFF, 0xFF, 0xFF]), "the joystick's key, Lite 16")
        self.assertEqual(calls[9][3], 1, "the joystick's r3")
        self.assertEqual(f.blocks[5], 516)
        self.assertEqual(f.params[5], before, "the number and every value back")
        sets = [c for c in calls if c[0] == "set"]
        self.assertEqual([c[1] for c in sets], [0, 1, 2, 3, 5, 6, 7], "only what came out different (Treble was 0.5)")
        self.assertLess(k.index("change"), k.index("set"))
        self.assertNotIn("default", k, "a knob turn's set with the saved value, not the reset's default record")
        adj = [c for c in calls if c[0] == "adjust"]
        self.assertEqual(len(adj), 1, "the number settled once, as a new block's")
        self.assertEqual(adj[0][4], 0, "a step of 0")
        self.assertLess(k.index("set"), k.index("adjust"))
        self.assertEqual(k.count("lock"), k.count("unlock"))
        self.assertIn("reselect", k)
        self.assertEqual(k[-1], "redraw")
        self.assertEqual(f.state(), "version", "still Version after the change")

    def test_steps_stop_at_the_ends_stubbed_body(self):
        f = self.version(380)
        self.assertNotIn("change", kinds(f.turn(delta=-1)), "A2 Lite is the first")
        f.turn(delta=1)
        f.turn(delta=1)
        self.assertEqual(f.blocks[5], 572)
        self.assertNotIn("change", kinds(f.turn(delta=1)), "Lite 14 is the last")
        f.turn(delta=-3)
        self.assertEqual(f.blocks[5], 516, "one version a detent")

    def test_refused_change_leaves_everything_stubbed_body(self):
        f = self.version(516)
        f.refuse = True
        before = list(f.params[5])
        calls = f.turn(delta=1)
        k = kinds(calls)
        self.assertIn("change", k)
        self.assertNotIn("set", k)
        self.assertNotIn("reselect", k)
        self.assertEqual((f.blocks[5], f.params[5]), (516, before))

    def test_missing_version_skipped_stubbed_body(self):
        f = Floor(versions=(380, 572))
        f.panel()
        f.short_press()
        f.short_press()
        f.draw(0, 380)
        f.turn(delta=1)
        self.assertEqual(f.blocks[5], 572, "no Lite 16 in the image: the next is Lite 14")

    def test_number_memory_with_the_filter_stubbed_body(self):
        f = self.version(380)
        f.filter = True
        f.turn(delta=1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (516, 1), "Lite 16 cannot play 9: the filter's first")
        self.assertEqual(f.params[5][2], (3, 0x3E000000), "Bass kept")
        f.turn(delta=-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 9), "back on A2 Lite: 9 again")
        f.turn(delta=1)
        f.draw(0, 516)                                      # (the restore ends: a turn by hand comes draws later)
        f.draw(0, 516)
        f.params[5][0] = (2, 4)                             # the number changed by hand (Amp mode) on Lite 16
        f.turn(delta=-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 4), "a number changed by hand starts the memory again")

    def test_number_128_comes_back_stubbed_body(self):
        """The store's last number is a capture as any other."""
        f = self.version(380)
        f.filter, f.a2only = True, (128,)
        f.params[5][0] = (2, 128)
        f.turn(delta=1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (516, 1), "Lite 16 cannot play 128")
        f.turn(delta=-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 128))

    def test_number_memory_ends_with_the_selection_stubbed_body(self):
        f = self.version(380)
        f.filter = True
        f.turn(delta=1)
        f.store(5, 0)                                       # selected again (a preset load, the joystick)
        while f.state() != "version":
            f.short_press()
        f.draw(0, 516)
        f.turn(delta=-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 1), "a new selection: the number it has now")

    def test_filter_off_keeps_the_number_stubbed_body(self):
        f = self.version(380)
        f.turn(delta=1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (516, 9))

    def test_version_door_stubbed_body(self):
        """The step needs the panel shown, knob 1 not pressed, no key held, and knob 1 drawn as "Version" for this
        selection; else a turn (a -32 too) does nothing."""
        for spoil in ("shown", "armed", "held", "undrawn", "other"):
            f = self.version(380)
            if spoil == "shown":
                f.u.mem_write(PANEL, b"\0")
            elif spoil == "armed":
                f.u.mem_write(PANEL + 0x80, b"\1")
            elif spoil == "held":
                f.u.mem_write(PANEL + 0x90, b"\1")
            elif spoil == "undrawn":
                f.u.mem_write(BASE + f.syms["vk_drawn"], b"\0")
            else:                                           # drawn for another selection word
                f.u.mem_write(BASE + f.syms["vk_drawn"] + 4, struct.pack("<I", 6))
            self.assertNotIn("change", kinds(f.turn(delta=1)), spoil)
            self.assertNotIn("change", kinds(f.turn(delta=-32)), spoil)
            self.assertEqual(f.blocks[5], 380, spoil)

    def test_amp_draw_takes_the_mark_away_stubbed_body(self):
        f = self.version(380)
        f.short_press()                                     # Locked
        f.draw(0, 380)
        f.short_press()                                     # Amp
        f.short_press()                                     # Version again, not drawn yet
        self.assertEqual(f.state(), "version")
        self.assertNotIn("change", kinds(f.turn(delta=1)), "not shown as Version yet")
        f.draw(0, 380)
        self.assertIn("change", kinds(f.turn(delta=1)))

    def test_late_restore_after_a_queued_change_stubbed_body(self):
        f = self.version(380)
        f.later = True
        before = list(f.params[5])
        calls = f.turn(delta=1)
        self.assertNotIn("set", kinds(calls), "the change has not landed: all still in place")
        f.draw(0, 380)                                      # a draw before it lands: nothing
        self.assertNotIn("set", kinds(f.calls))
        f.finish()
        self.assertNotEqual(f.params[5], before)
        f.draw(0, 516)                                      # the first draw of the new type: the late restore
        self.assertEqual([c[1] for c in f.calls if c[0] == "set"], [0, 1, 2, 3, 5, 6, 7])
        self.assertEqual((f.blocks[5], f.params[5]), (516, before))
        f.draw(0, 516)                                      # all in place: done
        self.assertNotIn("set", kinds(f.calls))
        self.assertEqual(f.byte(BASE + f.syms["vk_pend"]), 0)
        t = f.trace()
        codes = [r[1] for r in t]
        self.assertTrue({0x14, 0x24, 0x25, 0x26, 0x09, 0x0C} <= set(codes), "v4: 5 records a parameter, the ring wraps")
        self.assertIn(8, codes)
        self.assertEqual([r for r in t if r[1] == 0x25][0][2:4], (0, 0), "T 25 0: set returned 0")
        self.assertEqual(t[-1][1:4], (0x0A, 0, 0), "T 0A 0: done")
        self.assertEqual([r[0] for r in t], list(range(t[0][0], t[0][0] + len(t))), "in order, numbered")

    def test_late_restore_number_memory_stubbed_body(self):
        f = self.version(380)
        f.later = True
        f.turn(delta=1)
        f.finish()
        f.draw(0, 516)
        f.turn(delta=-1)
        f.finish()
        f.draw(0, 380)
        self.assertEqual((f.blocks[5], f.params[5][0][1], f.params[5][2]), (380, 9, (3, 0x3E000000)))

    def test_late_restore_gives_up_stubbed_body(self):
        f = self.version(380)
        f.later = True
        f.turn(delta=1)
        for _ in range(32):
            f.draw(0, 380)
        self.assertEqual(f.byte(BASE + f.syms["vk_pend"]), 0)
        self.assertEqual(f.trace()[-1][1::2][:2], (0x0A, 1), "T 0A: a = 1, too many looks")
        g = self.version(380)
        g.later = True
        g.turn(delta=1)
        g.finish()
        g.select(6, 0, 516)
        g.draw(0, 516)
        self.assertNotIn("set", kinds(g.calls), "another block selected")
        self.assertEqual(g.trace()[-1][1::2][:2], (0x0A, 2), "T 0A: a = 2, another block")

    def test_trace_ring_wraps(self):
        f = self.version(380)
        for _ in range(12):
            f.turn(delta=1)
            f.turn(delta=-1)
        t = f.trace()
        self.assertEqual(len(t), vk.TR_N)
        self.assertEqual([r[0] for r in t], list(range(t[0][0], t[0][0] + vk.TR_N)))

    def test_set_stores_then_announces_stubbed_body(self):
        f = self.version(380)
        calls = f.turn(delta=1)
        k = kinds(calls)
        for i in (0, 1, 2):
            self.assertLess(k.index("set"), k.index("announce"))
        self.assertEqual(k.count("set"), k.count("announce"))
        t = f.trace()
        r9 = [r for r in t if r[1] == 9]
        self.assertTrue(r9 and all(r[4] == 0x700 and r[5] == 0 for r in r9), "T 09: the id, the lookup's result")
        rc = [r for r in t if r[1] == 0x0C]
        self.assertEqual(len(rc), len(r9))

    def test_set_never_stores_a_model_out_of_range_stubbed_body(self):
        for bad in (0, 129, 0x80000000):
            self._model_refused(bad)

    def _model_refused(self, bad):
        f = self.version(380)
        f.later = True
        f.turn(delta=1)
        f.finish()
        f.params[5][0] = (2, 3)
        f.u.mem_write(BASE + f.syms["vk_pend"] + 8 + 4 + 1, struct.pack("<I", bad))   # the saved Model
        f.draw(0, 516)
        self.assertNotIn(0, [c[1] for c in f.calls if c[0] == "set"], f"Model {bad} never stored")
        self.assertEqual(f.params[5][0], (2, 3))
        r = [x for x in f.trace() if x[1] == 0x25 and x[2] == 0]
        self.assertTrue(r and r[-1][5] == 7, r)

    def test_full_and_pedal_never_version(self):
        for pid in (383, 768):
            f = Floor(lock=0)
            f.panel()
            f.select(5, 0, pid)
            f.short_press()
            self.assertNotIn("change", kinds(f.turn()))

    def test_versions_hook(self):
        self.assertEqual(vk.assemble.__name__, "assemble")
        code, syms = vk.load()
        self.assertEqual(code[syms["vk_versions"]:syms["vk_versions"] + 4], bytes.fromhex("07207047"),
                         "vk_versions: every version (movs r0, #7; bx lr) until the store answers")

    def test_draw_version_and_lock(self):
        f = self.version(516)
        for window in (vk.TEXT7, vk.TEXT8):
            self.assertEqual(f.draw(0, 516, window=window), (b"Lite 16", 0x3F000000))
            self.assertEqual(f.draw(0, 380, window=window), (b"A2 Lite", 0))
            self.assertEqual(f.draw(0, 572, window=window), (b"Lite 14", 0x3F800000))
            self.assertEqual(f.draw(1, 516, window=window), (b"12", 0x3E800000), "knob 2")
            self.assertEqual(f.draw(0, 516, page=1, window=window), (b"12", 0x3E800000), "page 2")
        self.assertEqual(f.name(0, 516), b"Version")
        self.assertEqual(f.name(1, 516, label=b"Input"), b"Input")
        self.assertEqual(f.draw(0, 383), (b"12", 0x3E800000), "a Full: not a version")
        f.short_press()
        self.assertEqual(f.state(), "locked")
        self.assertEqual(f.draw(0, 516), (b"LOCK 12", 0x3E800000))
        self.assertEqual(f.name(0, 516), b"Model")
        self.assertEqual(f.draw(0, 516, text=b"x" * 40)[0], b"LOCK " + b"x" * 26, "cut to the setter's room")

    def test_windows_free_of_branch_targets(self):
        im, _ = segs()
        self.assertTrue(vk.check_windows(im.rd))


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestBrowserCard(unittest.TestCase):
    """vk_assign: the amp list's call for a block-type card (stubbed body)."""
    def run_assign(self, f, idx, pid, ret=0x280CA499):
        f.blocks[5] = pid
        frame = STACK - 0x100
        f.u.mem_write(frame + 116, struct.pack("<I", ret))  # al_assign's caller's lr in its frame
        key = 0x20005000
        k = bytearray(20)
        k[0xC], k[0xD] = 12, 2
        struct.pack_into("<I", k, 0x10, idx)
        f.u.mem_write(key, bytes(k))
        f.call(BASE + f.syms["vk_assign"], OBJ, 5, key, 0, sp=frame)
        return f.calls

    def test_version_card_on_a_lite_block_keeps_stubbed_body(self):
        f = Floor()
        before = list(f.params[5])
        calls = self.run_assign(f, 1, 380)                 # the Lite 16 card (folder item 1)
        k = kinds(calls)
        self.assertEqual(k[:8], ["get"] * 8)
        self.assertIn("old", k, "the change goes through the old target")
        self.assertEqual(f.params[5], before)

    def test_other_cards_and_blocks_go_on(self):
        f = Floor()
        self.assertEqual(kinds(self.run_assign(f, 3, 380)), ["old"], "the Full card")
        self.assertEqual(kinds(self.run_assign(f, 1, 383)), ["old"], "on a Full block")
        self.assertEqual(kinds(self.run_assign(f, 1, 380, ret=0x280CA001)), ["old"], "another caller")
        self.assertEqual(kinds(self.run_assign(f, 9, 380)), ["old"], "past the count")

    def test_browsing_pick_is_a_fourth_browser_call(self):
        """Blocks on Click / a delay: Browsing's own call of the stub (vk_ret4, as the build writes it from the amp
        list's D_RET4) is a browser card like the stock three; with vk_ret4 0 it is another caller's."""
        ret4 = 0x28050EC3
        f = Floor()
        self.assertEqual(kinds(self.run_assign(f, 1, 380, ret=ret4)), ["old"], "vk_ret4 0: not the browser")
        f = Floor()
        f.u.mem_write(BASE + f.syms["vk_ret4"], struct.pack("<I", ret4))
        before = list(f.params[5])
        k = kinds(self.run_assign(f, 1, 380, ret=ret4))
        self.assertEqual(k[:8], ["get"] * 8)
        self.assertIn("old", k)
        self.assertEqual(f.params[5], before, "the Lite 16 card keeps the number and values")

    def test_build_writes_vk_ret4(self):
        code, syms = vk.build([1, 2, 3], OLD, ret4=0x28050EC3)
        self.assertEqual(struct.unpack_from("<I", code, syms["vk_ret4"])[0], 0x28050EC3)
        self.assertEqual(struct.unpack_from("<I", vk.build([1, 2, 3], OLD)[0], syms["vk_ret4"])[0], 0)


class TestHome(unittest.TestCase):
    """v7.3: the module's place is HOME in segment 2's unused DSP-program copy, checked stock before it is written."""
    @unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
    def test_home_on_the_stock_image_and_refused_when_used(self):
        import stage_main as sm
        im = sm.Image(bytes(segs()[0].b))                  # (a copy: segs() is shared)
        self.assertEqual(vk.place(im, len(vk.load()[0])), vk.HOME)
        im.wr(vk.HOME_END - 4, b"\0\0\0\0" if im.rd(vk.HOME_END - 4, 4) != bytes(4) else b"\1\0\0\0")
        with self.assertRaises(SystemExit):
            vk.place(im, 100)

    def test_room_and_neighbours(self):
        import amp_list as AL
        import browse
        self.assertTrue(AL.BLOCK <= AL.LISTS_END <= vk.HOME < vk.HOME_END <= AL.BLOCK_FREE <= AL.BLOCK_END == browse.BASE,
                        "in the NAM block above the amp list's lists, below Browsing")
        self.assertLessEqual(len(vk.load()[0]), vk.HOME_END - vk.HOME)
        self.assertEqual(vk.HOME % 0x1000, 0)
        import stage_main as sm
        self.assertTrue(sm.TABLES_HOME + 55912 <= 0x28011000 <= vk.HOME and vk.HOME_END <= sm.E2_COPY[1])


class TestModule(unittest.TestCase):
    def test_build(self):
        code, syms = vk.build([1, 2, 3], OLD)
        self.assertEqual(struct.unpack_from("<I", code, syms["vk_on"])[0], LOCK_WORD)
        self.assertEqual(struct.unpack_from("<4I", code, syms["vk_old"]), (OLD, 1, 2, 3))
        self.assertEqual(code[syms["vk_fld"]:syms["vk_fld"] + 6], bytes([PLACE.lsb, 1, 1, 0, 1, 1]))

    def test_registry_line(self):
        self.assertEqual((PLACE.word, PLACE.lsb, PLACE.width, PLACE.vid), (59, 11, 1, 0xDC))
        settings.check_registry()
        self.assertNotIn(PLACE.word, settings.NO_SETTINGS_IN)

    def test_assembled_matches_committed(self):
        try:
            import ziglang  # noqa: F401
        except ImportError:
            self.skipTest("zig is not installed")
        vk.assemble(check=True)


if __name__ == "__main__":
    unittest.main()
