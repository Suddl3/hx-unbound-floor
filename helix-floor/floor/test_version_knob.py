"""version_knob: the stock knob panel's key listener, turn handler, turn step, selection store and knob draw windows of
firmware 3.80.0, run in unicorn with m4/version_knob.bin and its patches written over them. The leaf calls around
them are stand-ins (the selected block, the preset object, a block's descriptor, the redraw, the text and name
setters, the slider, the parameter reads and writes, and the stock type change itself: "stubbed body" in a test's name
says the type change is the stand-in's, not the firmware's). Two knobs, step 1: knob 1 is the stock Model knob with a
press lock (TestLock*), the padlock beside its label (TestPadlock); a version change comes from the browser's block-type
cards (Floor.vturn: vk_assign -> vk_keep), and vk_step, step 2's Version knob, is called directly (TestVersionStep). Needs the stock .hxf (not in the repository): point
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
BASE = vk.HOME                          # where the build puts it (bl vk_slot from 0x280ae0f4 must reach it)
PANEL, SEL_WORD = vk.PANEL, vk.SEL_WORD
PRESET_IDX = 0x281EE64C                  # v9.1: the loaded preset's index (fullnam_route.PRESET_IDX): a keep's preset
LISTENER, TURNS = 0x280AFFFC, 0x280AE6D8
PLACE = settings.registry("version_knob.lock")
LOCK_WORD = settings.RECORDS + settings.RECORD * PLACE.word + settings.VALUE
EVENT, DESC, OBJ, TEXT, NAMEBUF, STACK, RET = 0x20001000, 0x20002000, 0x2A000000, 0x20003000, 0x20003800, 0x20008000, \
    0x20000100
ITEMS, OLD = 0x20004000, 0x20000201     # the fake folder items; the amp list's old assign target (a stand-in)
AL_RET1 = 0x280CA499                    # the browser's first call of al_assign (its lr): a block-type card
CHANGE = 0x28148A8C                     # the stock type change (its stand-in takes a joystick key or a card's)
VERSIONS = (380, 516, 572)              # A2 Lite, Lite 16, Lite 14: the folder items 0, 1, 2
FB0, FB1 = 0x285A3F50, 0x285A3F50 + 0xBB800
SCREEN0, STATE60, PRESENT_OLD = 0x281737D8, 0x281852B4, 0x20000300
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
    0x281439B4: "recin", 0x28156C78: "timer", 0x280CD194: "msgshow", 0x280CD240: "msgend",
}
MSG_TICKS, MSG_TEXT = 0x281B97DC, 0x281B8B2C  # the title row's stock message: what is left of it (10 ms), its text's pointer
DSP_FULL = -306                          # the type change's result when the path's DSP is full (0x2813ed1a; dsp-edge 12-20)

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
    return settings.PACK_WORD | ((on ^ vk.LOCK.default) << PLACE.lsb)


class Floor:
    def __init__(self, hooked=True, lock=0, word=None, versions=(380, 516, 572)):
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
        struct.pack_into("<H", it, 0xC, 383)
        u.mem_write(ITEMS + 48 * 3, bytes(it))
        anc.append(ITEMS + 48 * 3 if 383 in versions else 0)
        struct.pack_into("<IIi", it, 0, 0, SYM[768], -1)    # and the Pedal
        struct.pack_into("<H", it, 0xC, 768)
        u.mem_write(ITEMS + 48 * 4, bytes(it))
        anc.append(ITEMS + 48 * 4 if 768 in versions else 0)
        u.mem_write(0x281342E8, struct.pack("<I", ITEMS))
        u.mem_write(0x281342E8 + 0x130, struct.pack("<I", 5))
        self.versions, self.base = versions, BASE
        self.code, self.syms = vk.build(anc, OLD)
        if hooked:
            u.mem_write(BASE, self.code)
            for va, b in vk.site_patches(BASE, self.syms).items():
                u.mem_write(va, b)
        u.mem_write(LOCK_WORD, struct.pack("<I", lock_word(lock) if word is None else word))
        self.blocks, self.params, self.calls = {}, {}, []
        self.refuse, self.refuse_rc = False, DSP_FULL
        self.unaligned = False                              # a stock call made with a stack that is not 8-aligned
        self.now, self.real_msg = 5000, False              # the 10 us timer; True: the stock's own message code runs
        self.later, self.queued = False, None              # later: the type change lands after the call returns
        self.filter, self.a2only = False, (9,)              # the filter's stand-in: number 9 holds an A2 Lite capture only
        self.stuck = 0                                      # Model stores that do not take (a write lost)
        self.real = set()                                   # stubbed addresses whose stock code runs all the same
        self.real_reselect = False                          # the reselect goes on to the selection store (as the stock's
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
        if addr in self.real:
            return
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        kind, ret = STUBS[addr], 0
        self.unaligned |= u.reg_read(UC_ARM_REG_SP) % 8 != 0
        if kind in ("msgshow", "msgend"):
            self.calls.append((kind, bytes(u.mem_read(r[0], 64)).split(b"\0")[0].decode(), r[1])
                              if kind == "msgshow" else (kind,))
            if self.real_msg:
                return
            if kind == "msgshow":
                u.mem_write(MSG_TEXT, struct.pack("<I", r[0]))
            u.mem_write(MSG_TICKS, struct.pack("<I", r[1] // 10 + 1 if kind == "msgshow" else 0))
        if kind == "timer":
            ret = self.now & 0xFFFFFFFF
        sp = u.reg_read(UC_ARM_REG_SP)
        if kind == "sel":
            if r[0]:
                u.mem_write(r[0], bytes(u.mem_read(SEL_WORD + 4, 1)))
            ret = struct.unpack("<I", u.mem_read(SEL_WORD, 4))[0]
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
            key = bytes(u.mem_read(r[2], 20))
            if key[0xC:0xE] == b"\x0c\x02":                 # a block-type card's key (vk_old set to here: vturn)
                pid = VERSIONS[struct.unpack_from("<I", key, 0x10)[0]]
            else:                                           # the joystick's {0, model u16, 0, 0, -1 x 4}
                pid = PID_OF_SYM[key[1] | key[2] << 8]
            key = key[:9]
            self.calls.append(("change", r[1], key, r[3]))
            if self.refuse:
                ret = self.refuse_rc
            elif self.later:                                # queued: the block changes when finish() runs
                self.queued = (r[1], pid)
            else:
                self.blocks[r[1]] = pid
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
            if self.stuck and r[3] == 0:
                self.stuck -= 1
                self.calls.append(("stuck", r[3]))
            else:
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
        if kind == "reselect" and self.real_reselect:       # 0x281043ec always calls the selection store (0x2810440a):
            u.reg_write(UC_ARM_REG_PC, vk.SEL_STORE | 1)    # its tail, with the block and path, back to the caller
            return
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
        b = self.base + self.syms["vk_bound"]
        if not self.byte(b) or self.u.mem_read(b + 4, 4) != self.u.mem_read(SEL_WORD, 4):
            return None
        return {0: "unlocked", 1: "locked"}[self.byte(b + 1)]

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

    def card(self, idx, ret=AL_RET1, change=True):
        """The browser's block-type card for folder item `idx` picked on the selected block: al_assign's call of the old
        target (vk_assign). change: the old target is the stock type change's stand-in, so the card changes the type."""
        word = struct.unpack("<I", self.u.mem_read(SEL_WORD, 4))[0]
        if change:
            self.u.mem_write(self.base + self.syms["vk_old"], struct.pack("<I", CHANGE | 1))
        frame = STACK - 0x100
        self.u.mem_write(frame + 124, struct.pack("<I", ret))   # al_assign's caller's lr in its frame
        key = 0x20005000
        k = bytearray(20)
        k[0xC], k[0xD] = 12, 2
        struct.pack_into("<I", k, 0x10, idx)
        self.u.mem_write(key, bytes(k))
        self.call(self.base + self.syms["vk_assign"], OBJ, word, key, 0, sp=frame)
        return self.calls

    def vturn(self, delta=1):
        """A version change as step 1 reaches it: the card of the next version that way (as vk_step picks it: the image's
        versions, stopping at the ends), or nothing ([]) at an end or on a block not of the Lite family."""
        word = struct.unpack("<I", self.u.mem_read(SEL_WORD, 4))[0]
        pid = self.blocks.get(word)
        if pid not in VERSIONS or delta == 0:
            self.calls = []
            return []
        i = VERSIONS.index(pid)
        while True:
            i += 1 if delta > 0 else -1
            if not 0 <= i < len(VERSIONS):
                self.calls = []
                return []
            if VERSIONS[i] in self.versions:
                return self.card(i)

    def step(self, delta=1):
        """vk_step itself (step 2's Version knob turns it; nothing calls it on the unit in step 1)."""
        self.call(self.base + self.syms["vk_step"], delta)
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

    def word(self, va):
        return struct.unpack("<I", self.u.mem_read(va, 4))[0]

    def padon(self):
        return self.byte(self.base + self.syms["vk_padon"])


def kinds(calls):
    return [c[0] for c in calls]


def refused(turned):
    """What the stock step did for a press-and-turn's detents: [] when refused (the handler's own redraw of the
    panel, (panel, 0), on the third detent is the stock's, before the step)."""
    return [c for calls in turned for c in calls if c[0] in ("assign", "adjust", "change", "reset")]


HAVE = bool(STOCK_HXF and os.path.isfile(STOCK_HXF))


NAM = (380, 516, 572, 383, 768)         # every NAM block type: A2 Lite, Lite 16, Lite 14, A2 Full, Pedal


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestLockOff(unittest.TestCase):
    """The lock setting Off: knob 1 of a NAM block starts unlocked, the stock Model knob; a short press
    toggles the lock."""
    def test_without_hook(self):
        f = Floor(hooked=False)
        f.panel()
        self.assertIn("adjust", kinds(f.turn()))
        self.assertIn("reset", kinds(f.short_press()))

    def test_default_is_on(self):
        self.assertEqual(vk.LOCK.default, 1)
        for word in (0, settings.PACK_WORD):                # no pack magic; every setting at its default
            f = Floor(word=word)
            f.panel()
            self.assertNotIn("adjust", kinds(f.turn()), "the default: locked")
            f.short_press()
            self.assertIn("adjust", kinds(f.turn()), "a press unlocks it")

    def test_unlocked_is_stock(self):
        for pid in NAM:
            f, stock = Floor(), Floor(hooked=False)
            for g in (f, stock):
                g.panel()
                g.select(5, 0, pid)
            self.assertEqual(f.turn(delta=-2), stock.turn(delta=-2), pid)
            for g in (f, stock):
                g.press()
                g.turned = [g.turn() for _ in range(3)]
                g.after = g.release()
            self.assertIn("assign", kinds(f.turned[2]), "press-and-turn: the stock's per-snapshot assign")
            self.assertEqual(f.turned, stock.turned, pid)
            self.assertNotIn("reset", kinds(f.after), "a release after turns: nothing more")
            self.assertIn(f.state(), (None, "unlocked"), "a press-and-turn leaves the lock")

    def test_press_toggles_on_every_nam_type(self):
        for pid in NAM:
            f = Floor()
            f.panel()
            f.select(5, 0, pid)
            seen = []
            for _ in range(3):
                calls = f.short_press()
                seen.append(f.state())
                self.assertNotIn("reset", kinds(calls), "the press no longer resets the Model")
                self.assertEqual([c[:3] for c in calls if c[0] == "redraw"], [("redraw", PANEL, 1)], calls)
                self.assertEqual(f.byte(PANEL + 0x80), 0, "knob 1 disarmed")
            self.assertEqual(seen, ["locked", "unlocked", "locked"], pid)

    def test_a_press_that_slips_a_detent_is_a_press(self):
        """Nick, 2026-12-23: presses were lost. One or two detents while pressed (the stock disarms at the third, and
        until then its own release still counts as a press), then the release: the lock toggles."""
        for n in (1, 2):
            f = Floor()
            f.panel()
            f.press(0)
            for _ in range(n):
                f.turn(0, 1)
            f.release(0)
            self.assertEqual(f.state(), "locked", n)
            self.assertEqual((f.byte(PANEL + 0x80), f.byte(PANEL + 0x88)), (0, 0), "armed and turn counts clear")
            f.short_press()
            self.assertEqual(f.state(), "unlocked", n)

    def test_inside_a_step_only_its_own_block_keeps_the_locks(self):
        """Review 5: a selection inside the step window (vk_busy) keeps the locks only for the step's block and path
        (vk_mem); another block or path (a preset load from another task) starts them again."""
        for word, path, kept in ((5, 0, True), (6, 0, False), (5, 1, False)):
            f = Floor()
            f.panel()
            f.short_press()
            self.assertEqual(f.state(), "locked")
            f.u.mem_write(f.base + f.syms["vk_busy"], b"\1")
            f.u.mem_write(f.base + f.syms["vk_mem"], struct.pack("<IB", 5, 0))
            f.store(word, path)
            self.assertEqual(bool(f.byte(f.base + f.syms["vk_bound"])), kept, (word, path))

    def test_reselect_starts_from_the_setting(self):
        f = Floor()
        f.panel()
        f.short_press()
        self.assertEqual(f.state(), "locked")
        self.assertEqual(f.store(5, 0), [])
        self.assertIsNone(f.state())
        self.assertIn("adjust", kinds(f.turn()), "unlocked again after a selection")

    def test_draw_is_stock(self):
        f = Floor()
        f.panel()
        self.assertEqual(f.draw(0, 380), (b"12", 0x3E800000))
        f.short_press()
        self.assertEqual(f.state(), "locked")
        for window in (vk.TEXT7, vk.TEXT8):
            self.assertEqual(f.draw(0, 380, window=window), (b"12", 0x3E800000), "locked: the value text as it is")
            self.assertEqual(f.draw(0, 380, window=window, text=b"[9]"), (b"[9]", 0x3E800000))


class FilterFloor(Floor):
    """Floor with the lite slot filter behind the knob: the stock's turn step 0x280ab060, its adjust 0x2814b134 and the
    parameter step 0x2814ad70 run, with the filter's window in it; their callees are stand-ins. held: the numbers with
    every version, a Full and a Pedal; switch: IR / Slot Filter."""
    FILTER = 0x1001EF94
    MORE = {0x2813EE40: "value", 0x281245C8: "zero", 0x28122A48: "step", 0x28143960: "recout", 0x2813E7C4: "zero",
            0x28143A48: "zero"}

    def __init__(self, held, switch=0, **kw):
        import ir_filter as IFL
        import nam_store as NS
        super().__init__(**kw)
        u = self.u
        code, syms = IFL.build([], 0, sb=NS.SB, ktab=list(IFL.KTAB))
        u.mem_write(self.FILTER, code)
        u.mem_write(IFL.WINDOW, IFL.site_patches(self.FILTER, syms)[IFL.WINDOW])
        at = struct.unpack_from("<I", code, syms["if_on"])[0]
        u.mem_write(at, struct.pack("<I", IFL.settings.PACK_WORD | (switch ^ 1) << 3))
        u.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC))
        u.mem_write(NS.SB + NS.SB_OFF["TREADY"], struct.pack("<I", 1))
        for n in range(1, NS.NCAP + 1):
            e = bytearray(NS.TITLE_ENTRY)
            struct.pack_into("<I", e, 0, NS.TITLE_TAG << 24 | NS.TITLE_STATE["NAMED" if n in held else "EMPTY"])
            e[NS.TITLE_MASK] = 0b11110 if n in held else 0      # places 1..4: the three Lites and the Pedal
            u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), bytes(e))
        self.real = {0x2814B134}
        self.order = []
        u.hook_add(UC_HOOK_CODE, lambda u, a, n, _: self.order.append("lock"), begin=self.base + self.syms["vk_turn"],
                   end=self.base + self.syms["vk_turn"])
        u.hook_add(UC_HOOK_CODE, lambda u, a, n, _: self.order.append("filter"), begin=self.FILTER + syms["if_step"],
                   end=self.FILTER + syms["if_step"])
        for a in self.MORE:
            u.hook_add(UC_HOOK_CODE, self._more, begin=a, end=a)

    def _stub(self, u, addr, size, _):
        kind, out = STUBS[addr], u.reg_read(UC_ARM_REG_R2)
        super()._stub(u, addr, size, _)
        if kind == "idof":                                  # the block's description: its preset id, its category
            u.mem_write(out + 0xC, struct.pack("<I", self.blocks[self.resolved]))
            u.mem_write(out + 0x14, bytes([12, 0]))
        elif kind == "assign":
            self.order.append("assign")
            u.reg_write(UC_ARM_REG_R0, 1)                   # taken: the stock turns on

    def _more(self, u, addr, size, _):
        kind = self.MORE[addr]
        if kind == "value":                                 # (engine, resolved, query, out): the parameter's record
            t, v = self.params[self.resolved][0]
            u.mem_write(u.reg_read(UC_ARM_REG_R3), bytes([t]) + struct.pack("<I", v))
        elif kind == "recout":                              # (inner, outer out): the converter back
            o = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 8))
            u.mem_write(u.reg_read(UC_ARM_REG_R1), o[:1] + o[4:8])
        elif kind == "step":                                # the stock's: old + delta, 1..128
            sp = u.reg_read(UC_ARM_REG_SP)
            d = struct.unpack("<i", struct.pack("<I", u.reg_read(UC_ARM_REG_R3)))[0]
            new = min(128, max(1, self.params[self.resolved][0][1] + d))
            u.mem_write(self.word(sp), struct.pack("<Ii", 2, new))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def model(self):
        return self.params[5][0][1]


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestFilterBehindTheLock(unittest.TestCase):
    """The Model knob from the panel's turn to the value stored: the lock (vk_turn) sees the turn first, then the
    press-and-turn's per-snapshot assign, then the slot filter. Slot Filter Off: the NAM blocks skip all the same."""
    PIDS = (380, 516, 572, 768)

    def floor(self, pid, at, **kw):
        f = FilterFloor((4, 12, 40), **kw)
        f.panel()
        f.select(5, 0, pid)
        f.params[5][0] = (2, at)
        return f

    def test_a_turn_from_a_number_without_the_version(self):
        for pid in self.PIDS:
            for switch in (0, 1):
                for at, d, want in ((30, 1, 40), (30, -1, 12), (4, 1, 12), (40, 1, 40), (4, -1, 4), (50, 1, 50)):
                    f = self.floor(pid, at, switch=switch)
                    f.turn(delta=d)
                    self.assertEqual((f.model(), f.order), (want, ["lock", "filter"]), (pid, switch, at, d))

    def test_press_and_turn(self):
        for pid in self.PIDS:
            f = self.floor(pid, 30)
            f.press()
            seen = []
            for _ in range(5):
                f.turn(delta=1)
                seen.append(f.model())
            self.assertEqual(seen, [30, 30, 40, 40, 40], "the stock assigns at the third detent, and turns from there")
            self.assertEqual(f.order[:3], ["lock", "assign", "filter"], pid)
            f.release()
            self.assertEqual(f.model(), 40)

    def test_locked_nothing_reaches_the_filter(self):
        for pid in self.PIDS:
            f = self.floor(pid, 30, lock=1)
            f.turn(delta=1)
            f.press()
            for _ in range(4):
                f.turn(delta=1)
            f.release()
            self.assertEqual((f.model(), set(f.order)), (30, {"lock"}), pid)


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestLockOn(unittest.TestCase):
    """The lock setting On: knob 1 of a NAM block starts locked; a turn and a press-and-turn change nothing."""
    def setUp(self):
        self.f = Floor(lock=1)
        self.f.panel()

    def test_starts_locked_turn_and_press_and_turn_refused(self):
        for pid in NAM:
            f = Floor(lock=1)
            f.panel()
            f.select(5, 0, pid)
            self.assertIsNone(f.state())
            for delta in (1, -1, 4):
                self.assertEqual(f.turn(delta=delta), [], "a locked turn reached the stock step")
            f.press()
            self.assertEqual(refused([f.turn() for _ in range(3)]), [], "a locked press-and-turn reached the stock")
            self.assertEqual(kinds(f.release()), [], "a release after turns: nothing")
            self.assertIn(f.state(), (None, "locked"), pid)
            self.assertEqual(f.blocks[5], pid)

    def test_press_unlocks_then_stock(self):
        f = self.f
        f.short_press()
        self.assertEqual(f.state(), "unlocked")
        self.assertIn("adjust", kinds(f.turn()))
        f.short_press()
        self.assertEqual(f.turn(), [])

    def test_hold_is_stock_locked_or_not(self):
        for presses in (0, 1):
            f = Floor(lock=1)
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

    def test_reselect_starts_locked(self):
        f = self.f
        f.short_press()
        self.assertEqual(f.state(), "unlocked")
        self.assertEqual(f.store(5, 0), [])
        self.assertIsNone(f.state())
        self.assertEqual(f.turn(), [], "locked again")
        f.short_press()
        self.assertEqual(f.state(), "unlocked")

    def test_other_blocks_knobs_pages_stock(self):
        f = self.f
        for knob in range(1, 6):
            self.assertIn("adjust", kinds(f.turn(knob)), knob)
            self.assertIn("reset", kinds(f.short_press(knob)), knob)
        f.panel(page=1)
        self.assertIn("adjust", kinds(f.turn()))
        self.assertIn("reset", kinds(f.short_press()))
        for pid in (AMP, IR):
            g = Floor(lock=1)
            g.panel()
            g.select(7, 0, pid)
            self.assertIn("adjust", kinds(g.turn()), pid)
            self.assertIn("reset", kinds(g.short_press()), pid)

    def test_second_model_path_is_stock(self):
        f = self.f
        f.select(5, 1, 380)
        self.assertIn("adjust", kinds(f.turn()))


def pad_rows(on=True):
    """The padlock's 18 x 20 pixels as vk_padblit draws them (on) or its rectangle black."""
    rows = []
    for y in range(20):
        r = b""
        for x in range(18):
            bit = vk.PAD[y // 2] >> (8 - x // 2) & 1 if on else 0
            r += struct.pack("<H", 0x7FFF if bit else 0)
        rows.append(r)
    return rows


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestPadlock(unittest.TestCase):
    """The lock's mark: savedadodo's padlock right of knob 1's "Model" label (vk_frame in front of the frame present;
    the hook itself: TestFrameHook; vk_padon set by knob 1's draw and the press, cleared by a selection)."""
    def floor(self, lock=1, pid=380):
        f = Floor(lock=lock)
        f.panel()
        f.select(5, 0, pid)
        u = f.u
        u.mem_write(SCREEN0, struct.pack("<I", 1))
        u.mem_write(STATE60, b"\0")
        u.mem_write(PRESENT_OLD, bytes.fromhex("77207047"))     # the old present: movs r0, #0x77; bx lr
        u.mem_write(BASE + f.syms["vk_pnext"], struct.pack("<I", PRESENT_OLD | 1))
        return f

    def label(self, f, fb, on=True, lit=0x7FFF):
        for k, (x, y) in enumerate(vk.SIG):
            f.u.mem_write(fb + (y * 800 + x) * 2, struct.pack("<H", (lit if on else 0) if k < 8 else 0))

    def fill(self, f, fb, v, labelled=True):
        """The padlock's place (and a margin) painted v as a repaint would, with the label beside it or not."""
        for y in range(-2, 22):
            f.u.mem_write(fb + ((vk.PAD_Y + y) * 800 + vk.PAD_X - 2) * 2, struct.pack("<H", v) * 24)
        self.label(f, fb, labelled)

    def region(self, f, fb):
        return [bytes(f.u.mem_read(fb + ((vk.PAD_Y + y) * 800 + vk.PAD_X) * 2, 36)) for y in range(20)]

    def present(self, f, fb):
        return f.call(BASE + f.syms["vk_frame"], fb)

    def test_knob_1_draw_and_selection_set_padon(self):
        for lock, pid, want in ((1, 380, 1), (1, 768, 1), (1, 383, 1), (0, 380, 0), (1, AMP, 0)):
            f = self.floor(lock=lock, pid=pid)
            f.draw(0, pid)
            self.assertEqual(f.padon(), want, (lock, pid))
        f = self.floor()
        f.draw(1, 380)
        self.assertEqual(f.padon(), 0, "knob 2's draw")
        f.draw(0, 380, page=1)
        self.assertEqual(f.padon(), 0, "page 2's draw")
        f.draw(0, 380)
        self.assertEqual(f.padon(), 1)
        f.draw(1, 380)
        f.draw(0, 380, page=1)
        self.assertEqual(f.padon(), 1, "other knobs and pages leave it")
        f.store(6, 0)
        self.assertEqual(f.padon(), 0, "a selection clears it")
        f = self.floor()
        f.draw(0, 380, kind=1)
        self.assertEqual(f.padon(), 0, "another panel kind's knob 1 (review 4: the kind check)")

    def test_press_draws_and_wipes_both_buffers(self):
        f = self.floor(lock=0)
        for fb in (FB0, FB1):
            self.fill(f, fb, 0x4321)
        f.short_press()
        self.assertEqual((f.state(), f.padon()), ("locked", 1))
        self.assertEqual((self.region(f, FB0), self.region(f, FB1)), (pad_rows(), pad_rows()))
        px = f.u.mem_read(FB0 + (vk.PAD_Y * 800 + vk.PAD_X - 1) * 2, 2)
        self.assertEqual(bytes(px), struct.pack("<H", 0x4321), "around it untouched")
        f.short_press()
        self.assertEqual((f.state(), f.padon()), ("unlocked", 0))
        self.assertEqual((self.region(f, FB0), self.region(f, FB1)), (pad_rows(False), pad_rows(False)))

    def test_present_keeps_it_up_and_takes_it_away(self):
        f = self.floor()
        f.draw(0, 380)
        self.fill(f, FB0, 0)
        self.assertEqual(self.present(f, FB0), 0x77, "the old present's result")
        self.assertEqual(self.region(f, FB0), pad_rows())
        self.fill(f, FB1, 0x4321)
        self.present(f, FB1)
        self.assertEqual(self.region(f, FB1), pad_rows(), "drawn over what is there")
        self.label(f, FB0, lit=16 << 5)                     # a greyed label counts
        self.present(f, FB0)
        self.assertEqual(self.region(f, FB0), pad_rows())
        other = 0x28400000                                  # not a frame buffer: nothing
        self.fill(f, other, 0x4321)
        self.present(f, other)
        self.assertEqual(self.region(f, other), [struct.pack("<H", 0x4321) * 18] * 20)
        # no label in the frame (another screen, the panel not drawn yet): nothing drawn
        self.fill(f, FB0, 0x4321, labelled=False)
        self.present(f, FB0)
        self.assertEqual(self.region(f, FB0), [struct.pack("<H", 0x4321) * 18] * 20)
        self.fill(f, FB0, 0x4321)
        f.u.mem_write(FB0 + (446 * 800 + 40) * 2, struct.pack("<H", 0x7FFF))   # other text: a dark pixel lit
        self.present(f, FB0)
        self.assertEqual(self.region(f, FB0), [struct.pack("<H", 0x4321) * 18] * 20)

    def test_guards_wipe_a_left_padlock(self):
        leave = (("menu screen", lambda f: f.u.mem_write(SCREEN0, struct.pack("<I", 0))),
                 ("action menu / move mode", lambda f: f.u.mem_write(STATE60, b"\1")),
                 ("page 2", lambda f: f.u.mem_write(PANEL + 0x62, b"\1")),
                 ("another panel kind", lambda f: f.u.mem_write(PANEL + 0x60, b"\1")),
                 ("panel hidden (the tuner, a menu)", lambda f: f.u.mem_write(PANEL, b"\0")),
                 ("another block", lambda f: f.store(6, 0)),
                 ("unlocked", lambda f: f.u.mem_write(BASE + f.syms["vk_padon"], b"\0")))
        for name, spoil in leave:
            for labelled in (True, False):
                f = self.floor()
                f.draw(0, 380)
                self.fill(f, FB0, 0)
                self.present(f, FB0)
                self.assertEqual(self.region(f, FB0), pad_rows(), name)
                spoil(f)
                self.label(f, FB0, labelled)
                self.assertEqual(self.present(f, FB0), 0x77)
                self.assertEqual(self.region(f, FB0), pad_rows(False), (name, labelled))
                for v in (0x7FFF, 0x4321):                  # what is painted on the spot is left alone
                    self.fill(f, FB0, v, labelled)
                    self.present(f, FB0)
                    self.assertEqual(self.region(f, FB0), [struct.pack("<H", v) * 18] * 20, (name, labelled, v))


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestCardKeep(unittest.TestCase):
    """Step 1's way to a version: the block-type card through vk_keep (stubbed body), locked or not."""
    def test_card_keeps_number_and_values_stubbed_body(self):
        for lock in (0, 1):
            f = Floor(lock=lock)
            f.panel()
            f.draw(0, 380)
            before = list(f.params[5])
            calls = f.vturn(1)
            k = kinds(calls)
            self.assertEqual(k[:8], ["get"] * 8, "the 8 parameters read first")
            self.assertIn("change", k)
            self.assertEqual(f.blocks[5], 516)
            f.draw(0, 516)
            self.assertEqual(f.params[5], before, "the number and every value back")
            self.assertEqual(f.vturn(1) and f.blocks[5], 572)
            self.assertEqual(f.vturn(1), [], "Lite 14 is the last")

    def test_card_refused_leaves_everything_stubbed_body(self):
        f = Floor()
        f.panel()
        f.refuse = True
        before = list(f.params[5])
        self.assertIn("change", kinds(f.vturn(1)))
        self.assertEqual((f.blocks[5], f.params[5]), (380, before))


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestVersionStep(unittest.TestCase):
    """vk_step, the version step step 2's Version knob will turn (called directly; the keep around the joystick's type
    change, stubbed body)."""
    def version(self, pid, lock=0):
        f = Floor(lock=lock)
        f.panel()
        f.select(5, 0, pid)
        f.draw(0, pid)
        return f

    def test_step_order_and_values_kept_stubbed_body(self):
        f = self.version(380)
        before = list(f.params[5])
        calls = f.step(1)
        k = kinds(calls)
        self.assertEqual(k[:9], ["get"] * 9, "the number (for vk_needs), then the 8 parameters read first")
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
        self.assertEqual(f.state(), None, "(the reselect stubbed: nothing bound the lock in this test)")

    def test_the_lock_survives_the_steps_own_reselect_stubbed_body(self):
        """Review 4, finding 2: the stock reselect goes through the selection store (vk_sel); at the step's own reselect
        (vk_busy) the Model lock, its padlock and the Version lock stay; a selection after it starts them again."""
        f = Floor()
        f.panel()
        f.short_press()
        f.draw(0, 380)
        self.assertEqual(f.state(), "locked")
        self.assertTrue(f.byte(f.base + f.syms["vk_padon"]))
        f.real_reselect = True
        f.step(1)
        self.assertEqual(f.blocks[5], 516)
        self.assertIn("reselect", kinds(f.calls))
        self.assertEqual(f.state(), "locked", "the Model lock stays through the step")
        self.assertTrue(f.byte(f.base + f.syms["vk_padon"]), "its padlock too")
        f.store(5, 0)
        self.assertEqual(f.state(), None, "a selection after it: from the setting again")

    def test_steps_stop_at_the_ends_stubbed_body(self):
        f = self.version(380)
        self.assertNotIn("change", kinds(f.step(-1)), "A2 Lite is the first")
        f.step(1)
        f.step(1)
        self.assertEqual(f.blocks[5], 572)
        self.assertNotIn("change", kinds(f.step(1)), "Lite 14 is the last")
        f.step(-3)
        self.assertEqual(f.blocks[5], 516, "one version a detent")

    def test_refused_change_leaves_everything_stubbed_body(self):
        f = self.version(516)
        f.refuse = True
        before = list(f.params[5])
        calls = f.step(1)
        k = kinds(calls)
        self.assertIn("change", k)
        self.assertNotIn("set", k)
        self.assertNotIn("reselect", k)
        self.assertEqual((f.blocks[5], f.params[5]), (516, before))

    def test_missing_version_skipped_stubbed_body(self):
        f = Floor(versions=(380, 572))
        f.panel()
        f.draw(0, 380)
        f.step(1)
        self.assertEqual(f.blocks[5], 572, "no Lite 16 in the image: the next is Lite 14")

    def test_number_memory_with_the_filter_stubbed_body(self):
        f = self.version(380)
        f.filter = True
        f.step(1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (516, 1), "Lite 16 cannot play 9: the filter's first")
        self.assertEqual(f.params[5][2], (3, 0x3E000000), "Bass kept")
        f.step(-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 9), "back on A2 Lite: 9 again")
        f.step(1)
        f.params[5][0] = (2, 4)                             # the number changed by hand (the Model knob) on Lite 16
        f.step(-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 4), "a number changed by hand starts the memory again")

    def test_number_128_comes_back_stubbed_body(self):
        """The store's last number is a capture as any other."""
        f = self.version(380)
        f.filter, f.a2only = True, (128,)
        f.params[5][0] = (2, 128)
        f.step(1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (516, 1), "Lite 16 cannot play 128")
        f.step(-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 128))

    def test_number_memory_ends_with_the_selection_stubbed_body(self):
        f = self.version(380)
        f.filter = True
        f.step(1)
        f.store(5, 0)                                       # selected again (a preset load, the joystick)
        f.draw(0, 516)
        f.step(-1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (380, 1), "a new selection: the number it has now")

    def test_a_number_write_that_did_not_take_is_written_again_stubbed_body(self):
        """v9.2 (review 2, LOW 3): the step's Model write lost (read back: the new type's default 1), then settled: the
        settle's number is not taken as in place (v9.1 took it, and the block stayed on 1); the late restore writes 9
        again in the next draw."""
        f = self.version(380)
        f.stuck = 1
        f.step(1)
        self.assertIn("stuck", kinds(f.calls))
        self.assertEqual(f.params[5][0], (2, 1), "the write did not take")
        f.draw(0, 516)
        self.assertEqual(f.params[5][0], (2, 9), "written again")

    def test_filter_off_keeps_the_number_stubbed_body(self):
        f = self.version(380)
        f.step(1)
        self.assertEqual((f.blocks[5], f.params[5][0][1]), (516, 9))

    def test_late_restore_after_a_queued_change_stubbed_body(self):
        f = self.version(380)
        f.later = True
        before = list(f.params[5])
        calls = f.step(1)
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
        f.step(1)
        f.finish()
        f.draw(0, 516)
        f.step(-1)
        f.finish()
        f.draw(0, 380)
        self.assertEqual((f.blocks[5], f.params[5][0][1], f.params[5][2]), (380, 9, (3, 0x3E000000)))

    def test_late_restore_gives_up_stubbed_body(self):
        f = self.version(380)
        f.later = True
        f.step(1)
        for _ in range(32):
            f.draw(0, 380)
        self.assertEqual(f.byte(BASE + f.syms["vk_pend"]), 0)
        self.assertEqual(f.trace()[-1][1::2][:2], (0x0A, 1), "T 0A: a = 1, too many looks")
        g = self.version(380)
        g.later = True
        kept = list(g.params[5])
        g.step(1)
        g.finish()
        g.select(6, 0, 516)
        g.draw(0, 516)                                      # it wrote (the defaults landed): ends at the next look
        self.assertIn("set", kinds(g.calls), "v9.1: another block selected: the keep's own block still restored")
        g.draw(0, 516)
        self.assertEqual(g.params[5], kept)
        self.assertEqual(g.trace()[-1][1::2][:2], (0x0A, 0), "T 0A 0: done")
        h = self.version(380)
        h.later = True
        h.step(1)
        h.finish()
        h.u.mem_write(PRESET_IDX, struct.pack("<I", 0x1234))     # another preset loaded (its block 5 of the target)
        after = list(h.params[5])
        h.draw(0, 516)
        self.assertNotIn("set", kinds(h.calls), "another preset: nothing written")
        self.assertEqual(h.params[5], after)
        self.assertEqual(h.trace()[-1][1::2][:2], (0x0A, 2), "T 0A: a = 2, another preset")
        self.assertEqual(h.byte(BASE + h.syms["vk_pend"]), 0)

    def test_late_restore_ends_when_the_block_changes_stubbed_body(self):
        """v9.1: the new type shown once, then the block deleted or replaced: ended, nothing written (T 0A 3)."""
        f = self.version(380)
        f.step(1)                                          # shown at once (byte 2)
        f.blocks[5] = 768                                   # replaced (a NAM Pedal) before the first look
        f.draw(0, 768)
        self.assertNotIn("set", kinds(f.calls))
        self.assertEqual(f.trace()[-1][1::2][:2], (0x0A, 3))

    def test_trace_ring_wraps(self):
        f = self.version(380)
        for _ in range(12):
            f.step(1)
            f.step(-1)
        t = f.trace()
        self.assertEqual(len(t), vk.TR_N)
        self.assertEqual([r[0] for r in t], list(range(t[0][0], t[0][0] + vk.TR_N)))

    def test_set_stores_then_announces_stubbed_body(self):
        f = self.version(380)
        calls = f.step(1)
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
        f.step(1)
        f.finish()
        f.params[5][0] = (2, 3)
        f.u.mem_write(BASE + f.syms["vk_pend"] + 8 + 4 + 1, struct.pack("<I", bad))   # the saved Model
        f.draw(0, 516)
        self.assertNotIn(0, [c[1] for c in f.calls if c[0] == "set"], f"Model {bad} never stored")
        self.assertEqual(f.params[5][0], (2, 3))
        r = [x for x in f.trace() if x[1] == 0x25 and x[2] == 0]
        self.assertTrue(r and r[-1][5] == 7, r)

    def test_pedal_never_version(self):
        f = self.version(768)
        self.assertNotIn("change", kinds(f.step(1)))
        self.assertNotIn("change", kinds(f.vturn(1)))

    def test_versions_without_the_store_every_version(self):
        """vk_sb 0 (a build without the Lite store: store_sb()): vk_needs refuses nothing, nothing read."""
        f = Floor()
        f.u.mem_write(f.base + f.syms["vk_sb"], bytes(4))
        self.assertEqual([f.call(f.base + f.syms["vk_needs"], n) for n in (1, 9, 128)], [63, 63, 63])
        im, _ = segs()
        self.assertEqual(vk.store_sb_of(im.rd), 0, "the stock image: no lite filter")

    def test_only_this_filter_turns_the_rule_on(self):
        """store_sb_of: the store's state block for this commit's lite filter, 0 for any other code there (an earlier
        filter: an earlier store, without the places mask) or for one without the store."""
        import ir_filter as IFL
        import nam_store as NS
        code, syms = IFL.load(lite=True)
        base = 0x1001EF94

        def found(code, sb=NS.SB):
            m = bytearray(code)
            struct.pack_into("<I", m, syms["if_sb"], sb)
            window = bytes.fromhex("dff800f0") + struct.pack("<I", (base + syms["if_step"]) | 1)

            def rd(va, n):
                at, b = (IFL.WINDOW, window) if va < IFL.WINDOW + 8 and va >= IFL.WINDOW else (base, m)
                return bytes(b[va - at:va - at + n])
            return vk.store_sb_of(rd)
        self.assertEqual(found(code), NS.SB)
        self.assertEqual(found(code, 0), 0)
        for at in (0, syms["if_on"] - 1):
            other = bytearray(code)
            other[at] ^= 1
            self.assertEqual(found(other), 0, at)

    def test_the_earlier_107_filter_keeps_the_rule(self):
        """store_sb_of over an image with one of FILTERS_107 (its own offsets): the rule on, as with this commit's."""
        import hashlib
        from unittest import mock
        import ir_filter as IFL
        import nam_store as NS
        base, m = 0x1001EF94, bytearray(range(256)) * 4
        window = bytes.fromhex("dff800f0") + struct.pack("<I", (base + IFL.load(lite=True)[1]["if_step"]) | 1)

        def rd(va, n):
            at, b = (IFL.WINDOW, window) if IFL.WINDOW <= va < IFL.WINDOW + 8 else (base, m)
            return bytes(b[va - at:va - at + n])
        for sb, want in ((NS.SB, NS.SB), (0, 0)):
            struct.pack_into("<I", m, 716, sb)
            self.assertEqual(vk.store_sb_of(rd), 0, "not known")
            with mock.patch.object(vk, "FILTERS_107", ((672, 716, hashlib.md5(m[:672]).hexdigest()),)):
                self.assertEqual(vk.store_sb_of(rd), want)
        self.assertTrue(all(sb > on for on, sb, _ in vk.FILTERS_107))

    def test_windows_free_of_branch_targets(self):
        im, _ = segs()
        self.assertTrue(vk.check_windows(im.rd))


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestBrowserCard(unittest.TestCase):
    """vk_assign: the amp list's call for a block-type card (stubbed body)."""
    def run_assign(self, f, idx, pid, ret=AL_RET1):
        f.blocks[5] = pid
        return f.card(idx, ret=ret, change=False)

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
        code, syms = vk.build([1, 2, 3, 4, 5], OLD, ret4=0x28050EC3)
        self.assertEqual(struct.unpack_from("<I", code, syms["vk_ret4"])[0], 0x28050EC3)
        self.assertEqual(struct.unpack_from("<I", vk.build([1, 2, 3, 4, 5], OLD)[0], syms["vk_ret4"])[0], 0)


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


@unittest.skipUnless(HAVE, "HX_FLOOR_HXF (the stock 3.80.0 .hxf) is not set")
class TestFrameHook(unittest.TestCase):
    """The static hook (savedadodo's, PR 106): the paint task's own call at 0x28089f56 runs, the module at its build's
    place, through vk_frame to the frame present's trampoline, whose literal is the stock's or Look A's."""
    def floor(self, literal=0x100032F9):
        f = Floor(lock=1, hooked=False)
        f.u.mem_write(vk.HOME, f.code)
        for va, b in {**vk.site_patches(vk.HOME, f.syms), **vk.frame_patch(vk.HOME, f.syms)}.items():
            f.u.mem_write(va, b)
        f.base = vk.HOME
        f.u.mem_write(vk.PRESENT_LITERAL, struct.pack("<I", literal))
        f.panel()
        f.select(5, 0, 380)
        f.u.mem_write(SCREEN0, struct.pack("<I", 1))
        f.u.mem_write(STATE60, b"\0")
        return f

    def present(self, f, fb):
        """-> (r0, lr, sp) where the trampoline's literal points, from the call."""
        u, at = f.u, struct.unpack("<I", f.u.mem_read(vk.PRESENT_LITERAL, 4))[0] & ~1
        for k, reg in enumerate(KEPT):
            u.reg_write(reg, 0x1111 * (k + 1))
        for reg, v in ((UC_ARM_REG_R0, fb), (UC_ARM_REG_R1, 0x51), (UC_ARM_REG_R2, 0x52), (UC_ARM_REG_R3, 0x53),
                       (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, 0xDEAD0001)):
            u.reg_write(reg, v)
        u.emu_start(vk.PRESENT_CALL | 1, at, count=2_000_000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), at)
        self.assertEqual([u.reg_read(r) for r in KEPT], [0x1111 * (k + 1) for k in range(8)])
        self.assertEqual([u.reg_read(r) for r in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)], [0x51, 0x52, 0x53])
        return u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_LR), u.reg_read(UC_ARM_REG_SP)

    def test_the_stock_call(self):
        im, _ = segs()
        self.assertEqual(im.rd(vk.PRESENT_CALL, 4), vk.bl(vk.PRESENT_CALL, vk.PRESENT))
        self.assertEqual(im.rd(vk.PRESENT, 8), bytes.fromhex("5ff800f0") + struct.pack("<I", 0x100032F9))

    def test_the_patch(self):
        """In a bl's reach of the home; the trampoline and its literal stay as they are, so Look A's check 8 (its
        ldr.w pc, [pc] and a literal in local SRAM) reads what it reads without the version knob."""
        _, syms = vk.load()
        for base in (vk.HOME, vk.HOME_END - len(vk.load()[0]) & ~3):
            p = vk.frame_patch(base, syms)
            self.assertEqual(list(p), [vk.PRESENT_CALL])
        with self.assertRaises(AssertionError):
            vk.frame_patch(0x1001A700, syms)                # local SRAM: out of reach
        for p in (vk.site_patches(vk.HOME, syms), vk.frame_patch(vk.HOME, syms)):
            self.assertFalse([a for a, b in p.items() if a < vk.PRESENT + 8 and a + len(b) > vk.PRESENT])

    def test_drawn_with_the_stock_and_with_look_a(self):
        for literal in (0x100032F9, 0x1008E555):            # the stock's present, Look A's lp_present
            for fb in (FB0, FB1):
                f = self.floor(literal)
                before = bytes(f.u.mem_read(vk.PRESENT, 8))
                t = TestPadlock()
                t.fill(f, fb, 0x4321)
                self.assertEqual(self.present(f, fb), (fb, vk.PRESENT_CALL + 4 | 1, STACK))
                self.assertEqual(t.region(f, fb), [struct.pack("<H", 0x4321) * 18] * 20, "no draw yet: nothing")
                f.draw(0, 380)
                self.present(f, fb)
                self.assertEqual(t.region(f, fb), pad_rows(), (hex(literal), hex(fb)))
                f.store(6, 0)
                self.present(f, fb)
                self.assertEqual(t.region(f, fb), pad_rows(False), "a selection: wiped")
                self.assertEqual(bytes(f.u.mem_read(vk.PRESENT, 8)), before, "nothing of it written at run time")

    def test_before_anything_ran(self):
        """The hook runs from the first frame of the boot: the panel's words 0, nothing drawn, the frame untouched."""
        f = self.floor()
        f.u.mem_write(PANEL, bytes(0xA0))
        f.u.mem_write(SCREEN0, bytes(4))
        for v in (0, 0x7FFF, 0x4321):
            f.u.mem_write(FB0, struct.pack("<H", v) * (800 * 480))
            self.present(f, FB0)
            self.assertEqual(bytes(f.u.mem_read(FB0, 768000)), struct.pack("<H", v) * (800 * 480))


class TestModule(unittest.TestCase):
    def test_build(self):
        code, syms = vk.build([1, 2, 3, 4, 5], OLD)
        self.assertEqual(struct.unpack_from("<I", code, syms["vk_on"])[0], LOCK_WORD)
        self.assertEqual(struct.unpack_from("<5I", code, syms["vk_old"]), (OLD, 1, 2, 3, 4))
        self.assertEqual(code[syms["vk_fld"]:syms["vk_fld"] + 6], bytes([PLACE.lsb, 1, 1, 0, 1, 1]))
        self.assertEqual(struct.unpack_from("<I", code, syms["vk_pnext"])[0], vk.PRESENT | 1)

    def test_the_callers_place_in_the_lists_frame(self):
        """AL_LR, where vk_assign reads al_assign's caller, is what al_assign's own prologue makes it."""
        import re
        m4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "m4")
        with open(os.path.join(m4, "amp_list.s"), encoding="utf-8") as f:
            regs, frame = re.search(r"^al_assign:.*\n\s+push \{(.*), lr\}\n\s+sub sp, #(\d+)", f.read(), re.M).groups()
        with open(os.path.join(m4, "version_knob.s"), encoding="utf-8") as f:
            at = int(re.search(r"^\.equ AL_LR, (\d+)", f.read(), re.M)[1])
        self.assertEqual(at, int(frame) + 4 * len(regs.split(",")))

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
