"""powercab_vol: m4/powercab_vol.bin run in unicorn (Thumb) with the firmware's side stubbed.

pv_cb (the L6 Link app callback): the stock callback runs first with the caller's arguments and its result is handed
back; then a Powercab's master volume report (class 01 index 09, exactly 16 bytes by the rx header's length) records
the cab's volume and, when a topology event has listed the cab, its Vol Source is not Off and the source has a level,
(re)starts the cab's quiet time: the quiet-th scan tick after its last report (pv_tick -> pv_answer) sends the
source's level then to that cab only, unless it is known to be there (after the vmax cap); a report never goes to
another cab, and a burst of reports gets one answer. A source has no level until its first move that passes the
gates, so nothing is sent after power-on until then. On a topology event (0) it registers the two input listeners
once, with no lock held, then under the store mutex forgets the volume and pending answer of cabs no longer present,
marks new ones as joined and sends each cab that joined its source's level at once (cabs that stayed linked get
nothing at the event). A move of a source no cab uses forgets the source's level,
and so does pv_fini for every source. Each EXP input has its own calibration span. Source levels are scaled by Max
Volume (k = floor(v x 25.5 x (idx + 1) + 0.5) in single precision; a report's own value is not scaled).
pv_exp (the EXP listener): only posts from the scan task count; a move needs the app ready, its jack plugged (EXP 2 /
3) and a calibrated travel; an accepted move becomes its source's level and goes to every present cab with
that source. An EXP event whose learned range (calibration min / max raw) differs from the one seen at the
pedal's previous event (pv_snap) is turned away: nothing goes out while the range still grows, nor, after power-on, a
re-plug or a clearly wider range, before the pedal has been no louder than its source's level or the quiet end (pv_base,
pv_low). EXP 1 sends its latest value every EXP1_TICKS ticks while it moves. EXP 2 / 3 values are held
first (pv_tick, the scan pass's tick listener): sent at the HOLD_TICKS-th tick (pv_holdn, written by the build) with the
same k (+-1), after the jack and travel are read again, so a value posted while a plug is pulled is dropped; pv_fini
drops held values and the source levels. pv_send: k/255 as the link's 4+7+7+7+7 bit float, the vmax cap, the store mutex
held around the send. The build integration: the Vol Source and Max Volume settings, the literal that hands the link
driver its app callback (site_patches / apply, stock bytes checked first). Every run checks r4-r11, d8-d15 and sp come
back unchanged and that the module's own stack use stays small (the link task's stack is 0x400 bytes)."""
import itertools
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import powercab_vol as P  # noqa: E402
import settings as S  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE  # noqa: E402
from unicorn import arm_const as A  # noqa: E402

BASE = 0x29C00000                     # where the live test puts the module (SDRAM)
STACK = 0x20008000
EV = 0x20001000                       # the event struct on the caller's stack
DONE = 0x20000F00                     # a return address that stops the run (mapped, never executed)
KEYS = ("powercab_vol.cab1", "powercab_vol.cab2")
MAX = "powercab_vol.max"
WORD = 62                             # the pack word of all three settings (settings.REGISTRY)
WORD_AT = S.RECORDS + S.RECORD * WORD + S.VALUE
AT1, AT2, ATM = (S.registry(s.key).lsb for s in P.SETTINGS)               # the bits their fields start at
CAB1, CAB2, MAXV = (WORD | at << 8 for at in (AT1, AT2, ATM))             # the fields as the module holds them
CALLEE = [getattr(A, "UC_ARM_REG_R%d" % i) for i in range(4, 12)]
SAVED_D = [getattr(A, "UC_ARM_REG_D%d" % i) for i in range(8, 16)]
SCRATCH_S = [getattr(A, "UC_ARM_REG_S%d" % i) for i in range(16)]
MAX_STACK = 0x48                      # the module's own frames (pv_cb and what it calls), stubs excluded
SCAN = 6                              # the scan task's slot on the unit (the module finds it by its entry)
CTX = 0x0C7C0C7C                      # a listener's ctx word as a handler sees it when called directly


def f32(v):
    return struct.unpack("<I", struct.pack("<f", v))[0]


def report(addr, k=None, bits=None, sub=1, cls=(0x01, 0x09), product=0x23, op=0x72):
    """A Powercab parameter message: F0 00 01 0C <product> <sub> <op> <addr> <class> <idx> v0..v4 F7."""
    if bits is None:
        bits = struct.unpack("<I", struct.pack("<f", k / 255))[0]
    v = [bits >> 28, bits >> 21 & 0x7F, bits >> 14 & 0x7F, bits >> 7 & 0x7F, bits & 0x7F]
    return bytes([0xF0, 0x00, 0x01, 0x0C, product, sub, op, addr, *cls, *v, 0xF7])


def write(addr, k, sub=1):
    return report(addr, k, sub=sub, op=0x73)


class Machine:
    def __init__(self, src=(2, 2), cabs=((1, 1), (2, 1)), keys=KEYS, cal_span=P.CAL_SPAN, hold_ticks=None, linked=False,
                 max_key=MAX, max_idx=9, quiet=None, exp1=None):
        self.hold = P.HOLD_TICKS if hold_ticks is None else hold_ticks
        self.quiet = P.QUIET_TICKS if quiet is None else quiet
        self.exp1 = P.EXP1_TICKS if exp1 is None else exp1
        self.code, self.syms = P.build(keys, cal_span, hold_ticks=self.hold, max_key=max_key, quiet_ticks=self.quiet,
                                       exp1_ticks=self.exp1)
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((BASE, 0x1000), (0x20000000, 0x10000), (0x28082000, 0x1000), (0x280C5000, 0x1000),
                           (0x28156000, 0x1000), (0x284E8000, 0x2000), (0x10007000, 0x1000), (0x10086000, 0x1000),
                           (0x2808C000, 0x1000), (0x28175000, 0x1000), (0x28180000, 0x1000)):
            u.mem_map(base, size)
        u.mem_write(BASE, self.code)
        u.reg_write(A.UC_ARM_REG_C1_C0_2, u.reg_read(A.UC_ARM_REG_C1_C0_2) | 0xF << 20)   # the FPU on
        u.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        self.keys = keys
        self.set_word(S.PACK_WORD)                   # as a fresh unit has it: every field at its default
        self.set_cabs(cabs)
        self.set_src(src)
        self.set_task(SCAN)                          # the scan task posts, the app is ready, every EXP calibrated
        self.set_ready(1)
        self.set_max(max_idx)                        # Max Volume as on a fresh unit: 100 %
        self.set_pedal(0, 242, 750, 1)
        self.set_pedal(1, 200, 900, 1)
        self.set_pedal(2, 200, 900, 1)
        self.stock_ret = 0
        self.calls, self.sends, self.depth = [], [], 0
        self.listeners, self.registered = [], {}     # ("add" / "remove", record) over all runs; class -> record
        self.min_sp = STACK
        u.hook_add(UC_HOOK_CODE, self._stock, begin=P.STOCK_CB & ~1, end=P.STOCK_CB & ~1)
        u.hook_add(UC_HOOK_CODE, self._send, begin=P.SEND, end=P.SEND)
        u.hook_add(UC_HOOK_CODE, self._lock, begin=P.LOCK, end=P.LOCK)
        u.hook_add(UC_HOOK_CODE, self._unlock, begin=P.UNLOCK, end=P.UNLOCK)
        u.hook_add(UC_HOOK_CODE, self._add, begin=P.ADD_LISTENER, end=P.ADD_LISTENER)
        u.hook_add(UC_HOOK_CODE, self._remove, begin=P.REMOVE_LISTENER, end=P.REMOVE_LISTENER)
        u.hook_add(UC_HOOK_CODE, self._sp, begin=BASE, end=BASE + len(self.code))
        if linked:
            self.link()

    def link(self):
        """The cabs in the table are linked: an event 0 (which also registers the listeners)."""
        self.event(0)

    # the firmware's side
    def _ret(self, u, r0):
        """Return from a stub as an AAPCS callee may: r0 = result, r1-r3, r12 and s0-s15 clobbered."""
        u.reg_write(A.UC_ARM_REG_R0, r0 & 0xFFFFFFFF)
        for r in (A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3, A.UC_ARM_REG_R12):
            u.reg_write(r, 0xBAD0BAD0)
        for r in SCRATCH_S:
            u.reg_write(r, 0x7FC00000)
        u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))

    def _stock(self, u, addr, size, _):
        r0, r1 = u.reg_read(A.UC_ARM_REG_R0), u.reg_read(A.UC_ARM_REG_R1)
        self.calls.append(("stock", r0, r1, len(self.sends), self.depth))
        self._ret(u, self.stock_ret)

    def _send(self, u, addr, size, _):
        r0, r1 = u.reg_read(A.UC_ARM_REG_R0), u.reg_read(A.UC_ARM_REG_R1)
        assert r1 == 16, r1
        assert BASE <= r0 < BASE + len(self.code), "the message is built in the module's own data"
        assert u.reg_read(A.UC_ARM_REG_SP) % 8 == 0, "AAPCS: sp 8-byte aligned at the call"
        self.sends.append((bytes(u.mem_read(r0, r1)), self.depth))
        self.calls.append(("send", self.depth))
        self._ret(u, 0)

    def _lock(self, u, addr, size, _):
        assert u.reg_read(A.UC_ARM_REG_R0) == P.MUTEX
        assert u.reg_read(A.UC_ARM_REG_SP) % 8 == 0
        self.depth += 1
        self.calls.append(("lock", self.depth))
        self._ret(u, 0)

    def _unlock(self, u, addr, size, _):
        assert u.reg_read(A.UC_ARM_REG_R0) == P.MUTEX
        assert u.reg_read(A.UC_ARM_REG_SP) % 8 == 0
        assert self.depth > 0, "unlock without lock"
        self.depth -= 1
        self.calls.append(("unlock", self.depth))
        self._ret(u, 0)

    def _listener(self, u):
        """ui_addListener / its removal: r0 the 0x1c-byte record; they take the listener mutex, and stock takes the
        listener mutex before the store mutex, so the store mutex must not be held here."""
        rec = u.reg_read(A.UC_ARM_REG_R0)
        assert self.depth == 0, "a listener is (un)registered with the store mutex held"
        assert u.reg_read(A.UC_ARM_REG_SP) % 8 == 0
        assert BASE <= rec and rec + 0x1C <= BASE + len(self.code) and rec % 4 == 0, hex(rec)
        return rec, u.mem_read(rec + 0x10, 1)[0]

    def _add(self, u, addr, size, _):
        rec, cls = self._listener(u)
        assert cls not in self.registered, "registered twice"
        u.mem_write(rec + 0x11, b"unknown\0")                         # the stock name copy (8 bytes at +0x11)
        u.mem_write(rec, struct.pack("<II", 0x281759D0 + 8 * cls, 0x281759D0 + 8 * cls))   # list links
        self.registered[cls] = rec
        self.listeners.append(("add", rec))
        self.calls.append(("add", cls))
        self._ret(u, 0)

    def _remove(self, u, addr, size, _):
        rec, cls = self._listener(u)
        assert self.registered.get(cls) == rec, "removing a record that is not registered"
        del self.registered[cls]
        self.listeners.append(("remove", rec))
        self.calls.append(("remove", cls))
        self._ret(u, 0)

    def _sp(self, u, addr, size, _):
        self.min_sp = min(self.min_sp, u.reg_read(A.UC_ARM_REG_SP))

    # state
    def set_cabs(self, cabs, product=0x23, count=None):
        """cabs: (address, subtype) per driver record, present; count defaults to len(cabs)."""
        u = self.u
        u.mem_write(P.DRV + 0x18, bytes(4 * 0x18))
        for i, (a, sub) in enumerate(cabs):
            rec = P.DRV + 0x18 + 0x18 * i
            u.mem_write(rec + 0x10, bytes([a, product, sub, 0, 1]))
        u.mem_write(P.DRV + 0x78, struct.pack("<I", len(cabs) if count is None else count))

    def word(self):
        return struct.unpack("<I", self.u.mem_read(WORD_AT, 4))[0]

    def set_word(self, w):
        self.u.mem_write(WORD_AT, struct.pack("<I", w))

    def store(self, key, v):
        """A setting's value as the settings module stores it: value XOR default in its field, the rest of the word kept."""
        s, p = next(s for s in P.SETTINGS if s.key == key), S.registry(key)
        mask = (1 << p.width) - 1
        assert p.word == WORD and 0 <= v <= mask, (key, v)
        self.set_word(self.word() & ~(mask << p.lsb) | (v ^ s.default) << p.lsb)

    def set_max(self, idx):
        """The Max Volume setting's value (choice index: 0 = 10 % .. 9 = 100 %)."""
        self.store(MAX, idx)

    def set_src(self, src):
        for key, v in zip(self.keys, src):
            if key:
                self.store(key, v)

    def set_task(self, index, entry=P.SCAN_ENTRY):
        """The running task's index; task slot `index` (if one of the 40) gets `entry`, every other slot none."""
        self.u.mem_write(P.TASKS, bytes(40 * 0x30))
        if index < 40:
            self.u.mem_write(P.TASKS + 0x30 * index + 0x20, struct.pack("<I", entry))
        self.u.mem_write(P.CUR_TASK, struct.pack("<I", index & 0xFFFFFFFF))

    def set_ready(self, v):
        self.u.mem_write(P.READY, bytes([v]))

    def set_pedal(self, p, lo, hi, connected, learned=True):
        """Pedal p's calibration record: min raw, max raw, connected byte. learned: the module saw this range at the
        pedal's previous event (its snapshot holds it, valid) and picked the pedal up in it, so the range counts as settled;
        learned=False leaves both alone (a range that has just grown, or one the module has not seen)."""
        rec = P.PEDALS + 0x14 * p
        self.u.mem_write(rec, struct.pack("<II", lo, hi))
        self.u.mem_write(rec + 0x12, bytes([connected]))
        if learned:
            self.u.mem_write(self.sym("pv_snap") + 8 * p, struct.pack("<II", lo, hi))
            self.poke("pv_sset", [self.bytes_at("pv_sset", 1)[0] | 1 << p])
            self.u.mem_write(self.sym("pv_base") + 4 * p, struct.pack("<I", max(hi - lo, 0)))

    def base(self, p):
        """The span pedal p was last picked up in (0: not picked up)."""
        return struct.unpack("<I", self.u.mem_read(self.sym("pv_base") + 4 * p, 4))[0]

    def snap(self, p):
        """(valid, min raw, max raw) of pedal p's snapshot."""
        return (self.bytes_at("pv_sset", 1)[0] >> p & 1,
                *struct.unpack("<II", self.u.mem_read(self.sym("pv_snap") + 8 * p, 8)))

    def sym(self, name):
        return BASE + self.syms[name]

    def bytes_at(self, name, n):
        return list(self.u.mem_read(self.sym(name), n))

    def poke(self, name, data):
        self.u.mem_write(self.sym(name), bytes(data))

    def known(self):
        return self.bytes_at("pv_known", 4)

    def cnt(self):
        return list(struct.unpack("<5I", self.u.mem_read(self.sym("pv_cnt"), 20)))

    # runs
    def run(self, entry, args, count=5000):
        """Call `entry` (a module symbol, or a Thumb address) with args in r0-r3."""
        u = self.u
        for r, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        marks = {r: 0x44440000 + i for i, r in enumerate(CALLEE)}
        marks.update({r: 0x0D0D0D0D00000000 + i for i, r in enumerate(SAVED_D)})
        for r, v in marks.items():
            u.reg_write(r, v)
        u.reg_write(A.UC_ARM_REG_SP, STACK)
        u.reg_write(A.UC_ARM_REG_LR, DONE | 1)
        self.calls, self.sends, self.depth, self.min_sp = [], [], 0, STACK
        u.emu_start(self.sym(entry) | 1 if isinstance(entry, str) else entry, DONE, count=count)
        assert u.reg_read(A.UC_ARM_REG_PC) == DONE, hex(u.reg_read(A.UC_ARM_REG_PC))
        assert u.reg_read(A.UC_ARM_REG_SP) == STACK
        for r, v in marks.items():
            assert u.reg_read(r) == v, (r, hex(u.reg_read(r)))
        assert self.depth == 0, "lock and unlock balance"
        assert STACK - self.min_sp <= MAX_STACK, hex(STACK - self.min_sp)
        return u.reg_read(A.UC_ARM_REG_R0)

    def event(self, code, msg=b"", length=None):
        """The link calls the app callback: ev {code, unit, 0} on its stack, r1 the driver state."""
        u = self.u
        u.mem_write(P.RX, bytes(0x40))
        u.mem_write(P.RX, msg)
        u.mem_write(P.RX_HDR + 8, struct.pack("<H", len(msg) if length is None else length))
        u.mem_write(EV, struct.pack("<III", code, P.DRV + 0x18, 0))
        r0 = self.run("pv_cb", (EV, P.DRV))
        stock = [c for c in self.calls if c[0] == "stock"]
        assert stock == [("stock", EV, P.DRV, 0, 0)], "stock first, once, with the caller's args, nothing held"
        return r0

    def send(self, addr, sub, k):
        self.run("pv_send", (addr, sub, k))
        return [m for m, _ in self.sends]

    def post(self, cls, code, value=None, bits=None, via=False):
        """An input event {u8 class, u8 code, 2 unused, float} reaches a listener: straight to pv_exp (class 6) /
        pv_tick (class 3), or with via=True through the registered record's handler and ctx, as the dispatcher calls."""
        self.u.mem_write(EV, struct.pack("<BBHI", cls, code, 0xA5A5, f32(value) if bits is None else bits))
        if via:
            rec = self.registered[cls]
            handler, ctx = struct.unpack("<II", self.u.mem_read(rec + 8, 8))
            return self.run(handler, (EV, ctx))
        return self.run({6: "pv_exp", 3: "pv_tick"}[cls], (EV, CTX))

    def tick(self, via=False):
        """The class-3 tick {3, 0, -, 0.0} that the scan task posts at the end of each pass reaches pv_tick."""
        return self.post(3, 0, 0.0, via=via)

    def pedal(self, p, value=None, bits=None, via=False):
        """An EXP move that passes its gates, as the cabs see it: held and sent at the hold's last tick (each post and tick
        is its own run: m.calls / m.sends are the last one's)."""
        self.post(6, p, value, bits, via)
        assert self.calls == [] and self.sends == [], "a value is held first"
        self.ticks((self.hold if p else self.exp1) - 1, via)
        self.tick(via)

    def ticks(self, n, via=False):
        """n ticks that send nothing and take no lock."""
        for _ in range(n):
            self.tick(via)
            assert self.calls == [], "still held"

    def wait(self, n):
        """n ticks: every message they send, in order (m.calls / m.sends are the last tick's)."""
        out = []
        for _ in range(n):
            self.tick()
            out += [s for s, _ in self.sends]
        return out

    def answer(self):
        """The cabs' quiet time runs out: quiet - 1 ticks that send nothing and take no lock, then the tick that sends
        the answers that are due; returns what that tick sends (m.calls / m.sends are its own)."""
        self.ticks(self.quiet - 1)
        self.tick()
        return [s for s, _ in self.sends]

    def pending(self):
        """pv_aset: bit i = position i has an answer pending."""
        return self.bytes_at("pv_aset", 1)[0]

    def held(self):
        """(pv_hset, pv_hold): bit p = pedal p holds a value; per pedal its k and its ticks."""
        return self.bytes_at("pv_hset", 1)[0], self.bytes_at("pv_hold", 6)

    def gated(self, cls, code, value=0.5):
        """The event is turned away: nothing sent or changed, no lock taken, pv_cnt[4] up by one."""
        before, grp, held = self.cnt(), self.bytes_at("pv_grp", 8), self.held()
        self.post(cls, code, value)
        assert self.calls == [], self.calls
        assert self.cnt() == before[:4] + [before[4] + 1], (before, self.cnt())
        assert self.bytes_at("pv_grp", 8) == grp and self.held() == held

    def unused(self, cls, code, value=0.5):
        """A move of a source no cab uses (past the scan task and app ready tests): nothing sent or counted, and the
        source's value, if it has one, is forgotten under the store mutex, so a cab that joins later does not get a
        stale one; without a value nothing is locked."""
        src = code + 1
        before, held, grp = self.cnt(), self.held(), self.bytes_at("pv_grp", 4)
        had = self.bytes_at("pv_gset", 1)[0] >> src & 1
        self.post(cls, code, value)
        assert self.calls == ([("lock", 1), ("unlock", 0)] if had else []) and self.sends == [], self.calls
        assert self.cnt() == before and self.held() == held
        assert not self.bytes_at("pv_gset", 1)[0] >> src & 1
        assert self.bytes_at("pv_grp", 4)[src] == (0xFF if had else grp[src])

    def ignored(self, cls, code, value=0.5):
        """The event is not a source event (not a pedal, another control, the feature off): nothing at all happens."""
        before, grp, held = self.cnt(), self.bytes_at("pv_grp", 8), self.held()
        self.post(cls, code, value)
        assert self.calls == [] and self.cnt() == before and self.bytes_at("pv_grp", 8) == grp
        assert self.held() == held


def test_report_parsed_and_answered():
    """The report's value is the cab's known volume; a cab off its source's level gets the level once it has been quiet
    for the quiet time, with the store mutex held."""
    m = Machine(linked=True, src=(2, 2))             # no level: recorded only, no answer pending
    m.event(1, report(1, bits=0x3EB0B0B1))
    assert report(1, bits=0x3EB0B0B1).hex() == "f000010c2301720101090375426131f7"
    assert m.sends == [] and m.known() == [88, 0xFF, 0xFF, 0xFF] and m.bytes_at("pv_kset", 1) == [0b1]
    assert m.cnt() == [1, 0, 0, 0, 0] and m.pending() == 0
    set_group(m, 2, 88)
    m.event(1, report(1, bits=0x3EB0B0B1))           # at the level: its answer is left out
    assert m.sends == [] and m.pending() == 0b1
    assert m.answer() == [] and m.pending() == 0
    set_group(m, 2, 40)
    m.event(1, report(1, bits=0x3EB0B0B1))
    assert m.sends == [] and m.pending() == 0b1, "not answered at once"
    assert [s.hex() for s in m.answer()] == [write(1, 40).hex()] and m.pending() == 0
    assert all(d >= 1 for _, d in m.sends), "sent with the store mutex held"
    assert m.known() == [40, 0xFF, 0xFF, 0xFF] and m.bytes_at("pv_grp", 4) == [0xFF, 0xFF, 40, 0xFF]
    assert m.cnt() == [3, 0, 1, 1, 0], "the report at the level: de-duplicated"

def test_off_cab_report_only_recorded():
    m = Machine(linked=True, src=(0, 2))
    m.event(1, report(1, 88))
    assert m.sends == []
    assert m.known() == [88, 0xFF, 0xFF, 0xFF]
    assert m.bytes_at("pv_grp", 4) == [0xFF] * 4
    assert m.cnt() == [1, 0, 0, 0, 0]


def test_dedup():
    m = Machine(linked=True, src=(3, 3))
    m.poke("pv_known", [88, 0xFF, 0xFF, 0xFF])
    m.poke("pv_kset", [0b1])
    m.pedal(2, 88 / 255)
    assert [s for s, _ in m.sends] == [write(2, 88)], "cab 1 is known to be at 88"
    assert m.cnt() == [0, 1, 1, 1, 0]
    m.pedal(2, 89 / 255)
    assert [s for s, _ in m.sends] == [write(1, 89), write(2, 89)]

def test_full_volume_is_not_unknown():
    """k 255 and "unknown" both read 0xff in pv_known: pv_kset / pv_gset tell them apart."""
    m = Machine(linked=True, src=(2, 2))
    m.pedal(1, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)], "an unknown cab gets full volume"
    assert m.known() == [255, 255, 0xFF, 0xFF] and m.bytes_at("pv_kset", 1) == [0b11]
    assert m.bytes_at("pv_grp", 4)[2] == 255 and m.bytes_at("pv_gset", 1) == [1 << 2]
    m.event(1, report(1, 255))                       # at the level 255: nothing
    assert m.answer() == []
    m.event(1, report(1, 254))
    assert m.answer() == [write(1, 255)]

def test_encode():
    m = Machine()
    assert m.send(2, 1, 0)[0][10:15].hex() == "0000000000"
    m = Machine()
    assert m.send(2, 1, 255)[0][10:15].hex() == "037c000000"
    m = Machine()
    assert m.send(2, 1, 88)[0][10:15].hex() == "0375426131"
    for k in range(256):                          # every value: the float k/255, its bits split 4+7+7+7+7
        m = Machine()
        assert m.send(3, 2, k) == [write(3, k, sub=2)], k
        assert m.known() == [0xFF, 0xFF, k, 0xFF] and m.bytes_at("pv_kset", 1) == [0b100]
        assert m.send(3, 2, k) == [] and m.cnt()[2:4] == [1, 1], k
    m = Machine()
    for a in (0, 5, 0x101):                           # not a chain position: nothing sent, nothing locked
        assert m.send(a, 1, 88) == [] and m.calls == [] and m.known() == [0xFF] * 4


def test_decode_round_trip():
    for k in range(256):
        m = Machine(linked=True, src=(1, 1))
        m.event(1, report(2, k))
        assert m.known()[1] == k and m.sends == [], k
    m = Machine(linked=True, src=(1, 1), quiet=1)    # and the encode: a level sent back to a cab
    for k in range(256):
        set_group(m, 1, k)
        m.event(1, report(2, (k + 1) % 256))
        assert m.answer() == [write(2, k)] and m.known()[1] == k, k

def test_decode_clamps():
    for bits, k in ((0x3F800001, 255), (0x40000000, 255), (0x7F800000, 255), (0xBF800000, 0), (0x80000000, 0),
                    (0x7FC00000, 0), (0x3B000000, 0), (0x3B800000, 1)):   # >1, 2, inf, -1, -0, NaN, 1/510-, 1/256
        m = Machine(linked=True, src=(1, 1))
        m.event(1, report(2, bits=bits))
        assert m.known()[1] == k, (hex(bits), m.known())


def test_tail_not_parsed():
    for length in (13, 15, 17, 0, 0x110):
        m = Machine(linked=True, src=(2, 2))
        m.event(1, report(1, 88), length=length)
        assert m.sends == [] and m.known() == [0xFF] * 4, length


def test_foreign_reports_ignored():
    bad = [report(1, 88, cls=(0x02, 0x0E)),         # another parameter
           report(1, 88, cls=(0x01, 0x08)),
           report(1, 88, product=0x15),              # not a Powercab
           report(1, 88, op=0x73),                   # a write, not a report
           report(3, 88),                            # an address with no record
           report(0, 88), report(5, 88),
           b"\xf0\x00\x01\x0d" + report(1, 88)[4:],  # another maker
           report(1, 88)[:15] + b"\xf6",
           report(1, 88)[:10] + b"\x13" + report(1, 88)[11:],      # v0 above 4 bits
           report(1, 88)[:12] + b"\x80" + report(1, 88)[13:]]      # a data byte with bit 7 set
    for msg in bad:
        m = Machine(linked=True, src=(2, 2))
        m.event(1, msg)
        assert m.sends == [] and m.known() == [0xFF] * 4 and m.cnt() == [0] * 5, msg.hex()
    m = Machine(linked=True, src=(2, 2))                          # a record that is not a Powercab at that address
    m.set_cabs(((1, 1), (2, 1)), product=0x15)
    m.event(1, report(1, 88))
    assert m.sends == [] and m.known() == [0xFF] * 4
    m = Machine(linked=True, src=(2, 2))                          # the reporting cab's record not present
    m.u.mem_write(P.DRV + 0x18 + 0x14, b"\0")
    m.event(1, report(1, 88))
    assert m.sends == [] and m.known() == [0xFF] * 4
    m = Machine(linked=True, src=(2, 2), cabs=((2, 1), (1, 1)))   # past the record count
    m.set_cabs(((2, 1), (1, 1)), count=1)
    m.event(1, report(1, 88))
    assert m.sends == [] and m.known() == [0xFF] * 4


def test_targets_from_the_driver_table():
    m = Machine(linked=True, src=(1, 1), cabs=((2, 3), (1, 1)))      # record order and subtype come from the table
    m.pedal(0, 60 / 255)
    assert [s for s, _ in m.sends] == [write(2, 60, sub=3), write(1, 60)]
    m = Machine(linked=True, src=(1, 1))
    m.u.mem_write(P.DRV + 0x18 + 0x18 + 0x14, b"\0")    # cab 2 not present: no send
    m.pedal(0, 60 / 255)
    assert [s for s, _ in m.sends] == [write(1, 60)]
    m = Machine(linked=True, src=(1, 1))
    m.u.mem_write(P.DRV + 0x18 + 0x18 + 0x11, b"\x15")  # record 2 is not a Powercab
    m.pedal(0, 60 / 255)
    assert [s for s, _ in m.sends] == [write(1, 60)]
    m = Machine(linked=True, src=(1, 1))
    m.set_cabs(((1, 1), (2, 1)), count=9)            # a count above 4 reads 4 records only
    m.pedal(0, 60 / 255)
    assert [s for s, _ in m.sends] == [write(1, 60), write(2, 60)]
    m = Machine(linked=True, src=(1, 1), cabs=((2, 3), (1, 1)))      # a report's answer: the cab's own subtype
    set_group(m, 1, 128)
    m.event(1, report(2, 7, sub=3))
    assert m.answer() == [write(2, 128, sub=3)]

def test_vmax():
    m = Machine(linked=True, src=(2, 2))
    m.poke("pv_vmax", [40])
    m.pedal(1, 88 / 255)
    assert [s for s, _ in m.sends] == [write(1, 40), write(2, 40)] and m.known() == [40, 40, 0xFF, 0xFF]
    m.event(1, report(1, 90))                        # off the level: capped to 40 again
    assert m.answer() == [write(1, 40)]
    m.event(1, report(1, 40))                        # at the cap: known to be there, nothing sent
    assert m.answer() == [] and m.cnt()[3] == 1

def test_all_off_sends_nothing():
    m = Machine(linked=True, src=(0, 0))
    m.event(1, report(1, 88))
    m.event(1, report(2, 30))
    assert m.sends == []
    assert m.known() == [88, 30, 0xFF, 0xFF]
    m = Machine(linked=True, src=(0, 0), keys=(None, None))              # positions without a setting are Off
    m.event(1, report(1, 88))
    assert m.sends == []


def test_out_of_range_override_is_off():
    for v in (4, 5, 7, 0xFF):
        m = Machine(linked=True)
        m.poke("pv_over", [v, v, 0, 0])
        m.poke("pv_cfg", [1])
        m.poke("pv_grp", [0xFF, 40, 50, 60])         # every source with a level, and a stray bit 4: a value 4 taken
        m.poke("pv_gset", [0xFE])                    # for a source would find one
        m.event(1, report(1, 88))
        assert m.sends == [] and m.pending() == 0 and m.answer() == [], v


def test_override_sources():
    m = Machine(linked=True, src=(0, 0))
    set_group(m, 3, 40)
    m.poke("pv_over", [3, 3, 0, 0])
    m.poke("pv_cfg", [1])
    m.event(1, report(1, 88))
    assert m.answer() == [write(1, 40)]
    m = Machine(linked=True, src=(3, 3))
    set_group(m, 3, 40)
    m.poke("pv_over", [1, 2, 0, 0])
    m.poke("pv_cfg", [1])
    m.event(1, report(1, 88))
    assert m.pending() == 0 and m.answer() == []
    m = Machine(linked=True, src=(0, 0))
    m.poke("pv_gset", [0b1111])
    m.poke("pv_over", [9, 9, 0, 0])
    m.poke("pv_cfg", [1])
    m.event(1, report(1, 88))
    assert m.pending() == 0 and m.answer() == []

def test_disabled():
    m = Machine(linked=True, src=(2, 2))
    m.poke("pv_cfg", [2])
    m.event(1, report(1, 88))
    assert m.sends == [] and m.known() == [0xFF] * 4 and m.calls == [("stock", EV, P.DRV, 0, 0)]


def test_event_0_registers_listeners_once():
    stock = ("stock", EV, P.DRV, 0, 0)
    m = Machine(src=(2, 2))
    m.event(0, report(1, 88))                        # the rx buffer is not read on a topology event
    assert m.sends == [] and m.known() == [0xFF] * 4 and m.cnt() == [0] * 5
    assert m.calls == [stock, ("add", 6), ("add", 3), ("lock", 1), ("unlock", 0)], "after stock, no lock"
    assert m.bytes_at("pv_reg", 1) == [1]
    m.event(0, report(1, 88))
    assert m.calls == [stock, ("lock", 1), ("unlock", 0)], "registered once"
    m.event(2, report(1, 88))
    assert m.sends == [] and m.known() == [0xFF] * 4 and m.calls == [("stock", EV, P.DRV, 0, 0)]
    m = Machine(src=(2, 2))
    for code in (0x100, 0x101, 0x10000, 0x1000001, 0x400):   # the code is a u32: only 0 and 1 are the feature's
        m.event(code, report(1, 88))
        assert m.calls == [stock] and m.listeners == [] and m.sends == [] and m.cnt() == [0] * 5, hex(code)
    m = Machine(src=(2, 2))
    m.event(1, report(1, 88))                        # a unit message (the link task) never registers
    m.event(2)
    assert m.listeners == [] and m.bytes_at("pv_reg", 1) == [0]
    m = Machine(src=(2, 2))
    m.poke("pv_cfg", [2])                            # the feature off: only the stock callback
    m.poke("pv_grp", [0xFF, 0xFF, 88, 0xFF])
    m.poke("pv_gset", [1 << 2])
    m.event(0)
    assert m.listeners == [] and m.calls == [stock] and m.bytes_at("pv_pres", 1) == [0]


def test_return_value_passthrough():
    m = Machine(src=(2, 2))
    m.stock_ret = 0x1234
    assert m.event(1, report(1, 88)) == 0x1234
    assert m.event(0) == 0x1234 and len(m.listeners) == 2     # the result survives the registration
    assert m.event(0) == 0x1234
    m.stock_ret = -0x21
    assert m.event(1, report(1, 50)) == -0x21 & 0xFFFFFFFF
    assert m.event(2) == -0x21 & 0xFFFFFFFF


def test_lock_order():
    stock = ("stock", EV, P.DRV, 0, 0)
    m = Machine(src=(2, 2), linked=True)             # a report arms its answer under the store mutex, sends nothing
    set_group(m, 2, 40)
    m.event(1, report(1, 88))
    assert m.calls == [stock, ("lock", 1), ("unlock", 0)], m.calls
    m.ticks(m.quiet - 1)                             # the scan ticks before it is due take no lock
    m.tick()                                         # the answer: from the scan task's tick, the store mutex held
    assert m.calls == [("lock", 1), ("lock", 2), ("send", 2), ("unlock", 1), ("unlock", 0)], m.calls
    m = Machine(src=(3, 3), cabs=((1, 1),))          # an EXP move with one cab in its group
    m.pedal(2, 0.5)                                  # (the post and the ticks before the last take no lock)
    assert m.calls == [("lock", 1), ("lock", 2), ("send", 2), ("unlock", 1), ("unlock", 0)], m.calls
    m = Machine(src=(1, 1), cabs=((2, 1),))          # an EXP 1 move
    m.pedal(0, 0.5)
    assert m.calls == [("lock", 1), ("lock", 2), ("send", 2), ("unlock", 1), ("unlock", 0)], m.calls
    m = Machine()                                    # registration: after stock, with no lock held; then the join
    m.event(0)
    assert m.calls == [stock, ("add", 6), ("add", 3), ("lock", 1), ("unlock", 0)]
    m.run("pv_fini", ())
    assert m.calls == [("remove", 6), ("remove", 3), ("lock", 1), ("unlock", 0)]


def test_exp_drives_its_group():
    m = Machine(src=(3, 3))                          # both cabs on EXP 3 (pedal 2)
    m.set_pedal(2, 200, 900, 1)
    m.pedal(2, 0.345098)
    assert [s for s, _ in m.sends] == [write(1, 88), write(2, 88)]
    assert all(d >= 1 for _, d in m.sends), "sent with the store mutex held"
    assert m.bytes_at("pv_grp", 4) == [0xFF, 0xFF, 0xFF, 88] and m.bytes_at("pv_gset", 1) == [1 << 3]
    assert m.known() == [88, 88, 0xFF, 0xFF] and m.cnt() == [0, 1, 2, 0, 0]
    m.pedal(2, 0.345098)                             # the same value again: both cabs are already there
    assert m.sends == [] and m.cnt() == [0, 2, 2, 2, 0]
    m.pedal(2, 0.5)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]


def test_exp_groups_are_separate():
    m = Machine(src=(1, 2))                          # cab 1 on EXP 1, cab 2 on EXP 2
    m.pedal(0, 0.2)
    assert [s for s, _ in m.sends] == [write(1, 51)]
    m.pedal(1, 0.4)
    assert [s for s, _ in m.sends] == [write(2, 102)]
    assert m.bytes_at("pv_grp", 4) == [0xFF, 51, 102, 0xFF] and m.bytes_at("pv_gset", 1) == [0b110]
    m = Machine(src=(0, 0))                          # sources from pv_over
    m.poke("pv_over", [3, 3, 0, 0])
    m.poke("pv_cfg", [1])
    m.pedal(2, 0.5)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]


def test_exp_uncalibrated_ignored():
    m = Machine(src=(1, 1))
    m.set_pedal(0, 450, 750, 1)                      # EXP 1 (the treadle) at its boot seeds: travel 300
    m.gated(6, 0)
    m = Machine(src=(3, 3))
    m.set_pedal(2, 950, 200, 1)                      # a jack's seeds: max below min
    m.gated(6, 2)
    m.set_pedal(2, 200, 549, 1)                      # 349
    m.gated(6, 2, 1.0)
    m.set_pedal(2, 200, 550, 1)                      # 350: counts
    m.pedal(2, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)] and m.cnt() == [0, 1, 2, 0, 2]
    m = Machine(src=(3, 3), cal_span=420)            # the build's span
    m.set_pedal(2, 200, 600, 1)
    m.gated(6, 2)
    m.set_pedal(2, 200, 620, 1)
    m.pedal(2, 0.5)
    assert len(m.sends) == 2


def test_exp_before_app_ready_ignored():
    m = Machine(src=(3, 3))
    m.set_ready(0)
    m.u.mem_write(P.READY + 1, b"\1\1\1")            # the flag is the byte only
    m.gated(6, 2)
    m.set_ready(1)
    m.pedal(2, 0.5)
    assert len(m.sends) == 2


def test_unplugged_exp_ignored():
    m = Machine(src=(3, 3))
    m.set_pedal(2, 200, 900, 0)
    m.gated(6, 2)
    m = Machine(src=(2, 2))
    m.set_pedal(1, 200, 900, 0)
    m.gated(6, 1, 1.0)
    m.set_pedal(1, 200, 900, 1)
    m.pedal(1, 1.0)
    assert len(m.sends) == 2


def test_treadle_as_exp2_without_jack_ignored():
    m = Machine(src=(2, 2))                          # the toe switch posts the treadle as pedal 1 (EXP 2)
    m.set_pedal(1, 242, 750, 0)                      # nothing in the EXP 2 jack
    m.gated(6, 1, 0.7)
    assert m.cnt() == [0, 0, 0, 0, 1]


def test_midi_pedal_ignored():
    m = Machine(src=(2, 2))
    m.set_task(SCAN, entry=0x280C87B9)               # another task posts (MIDI CC 1-3 as a virtual pedal)
    m.gated(6, 1, 1.0)                               # no lock taken in that task either
    m.set_task(22, entry=0x280C87B9)
    m.gated(6, 1, 1.0)
    m = Machine(src=(1, 1))
    m.set_task(4, entry=0x10009AE5)
    m.gated(6, 0, 1.0)


def test_scan_task_found_by_entry():
    m = Machine(src=(2, 2))
    m.set_task(9)                                    # the scan task in another slot; slot 6 something else
    m.u.mem_write(P.TASKS + 0x30 * SCAN + 0x20, struct.pack("<I", 0x10009AE5))
    m.pedal(1, 0.5)
    assert len(m.sends) == 2
    for index in (40, 0x1000, 0xFFFFFFFF):           # not a task slot: not the scan task, nothing read past them
        m = Machine(src=(2, 2))
        m.set_task(index)
        m.gated(6, 1)


def test_exp1_onboard_no_jack_gate():
    m = Machine(src=(1, 1))
    m.set_pedal(0, 242, 750, 0)                      # EXP 1 is the treadle: its connected byte is not looked at
    m.pedal(0, 0.345098)
    assert [s for s, _ in m.sends] == [write(1, 88), write(2, 88)]


def test_cab_knob_does_not_change_level():
    """A cab's own knob only brings the level back to it; the source keeps its level and its next move sets it."""
    m = Machine(src=(3, 3), linked=True)
    m.pedal(2, 88 / 255)
    assert [s for s, _ in m.sends] == [write(1, 88), write(2, 88)]
    m.event(1, report(2, 40))                        # cab 2's knob
    assert m.answer() == [write(2, 88)] and m.bytes_at("pv_grp", 4)[3] == 88
    m.pedal(2, 0.5)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]

def test_word_without_magic_is_defaults():
    """A word that is not a pack word (never written: 0; an older build's or the stock's plain value; a wrong magic) reads as
    the defaults: both cabs Off, and Max Volume 100 %."""
    for w in (0, 1, 3, 1023, 0x0A5, 0xFFFFFFFF, S.PACK_WORD ^ 1 << 27 | 0xA5, S.PACK_WORD | 1 << 31 | 0xA5):
        m = Machine(linked=True)
        m.set_word(w)
        m.poke("pv_grp", [0xFF, 40, 50, 60])         # every source with a level, and a stray bit 4
        m.poke("pv_gset", [0xFE])
        m.unused(6, 2)                               # no cab uses EXP 3 / EXP 1: their levels are forgotten
        m.unused(6, 0)
        assert m.sends == []
        m.event(1, report(1, 200))                   # and a report is recorded only
        assert m.pending() == 0 and m.answer() == [], hex(w)
        m.poke("pv_over", [1, 1, 0, 0])              # Max Volume: the sources from RAM, the cap from the word
        m.poke("pv_cfg", [1])
        m.pedal(0, 1.0)
        assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)], hex(w)


def test_fields_of_the_word():
    """The module decodes the word the way the settings module does (value XOR default, settings.PACK_WORD's magic): a fresh
    word is Off / Off / 100 %, each setting has its own bits, and the word's other bits change nothing."""
    m = Machine(src=(1, 1), linked=True)
    m.set_word(S.PACK_WORD)
    m.unused(6, 0)                                   # every field 0: both cabs Off ...
    m.set_word(S.PACK_WORD | 1 << AT1 | 1 << AT2)
    m.pedal(0, 1.0)                                # ... and Max Volume 100 %
    assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)]
    for other in (0, 0x7FFFFFF & ~(3 << AT1 | 3 << AT2 | 15 << ATM)):
        for c1, c2 in itertools.product(range(4), repeat=2):
            for idx in (0, 4, 8, 9):
                m = Machine(src=(0, 0), linked=True)
                m.set_word(S.PACK_WORD | other | c1 << AT1 | c2 << AT2 | (idx ^ 9) << ATM)
                if 1 not in (c1, c2):
                    m.unused(6, 0)
                    continue
                m.pedal(0, 1.0)
                k = scaled(1.0, idx)
                assert [s for s, _ in m.sends] == [write(a, k) for a, c in ((1, c1), (2, c2)) if c == 1], (other, c1, c2, idx)


def test_unused_source_not_counted():
    m = Machine(src=(1, 2))
    m.unused(6, 2, 1.0)                              # EXP 3: no cab on it
    m.ignored(6, 3, 1.0)                             # not a pedal
    m.ignored(6, 0xFF, 1.0)
    m = Machine(src=(0, 0), keys=(None, None))
    m.unused(6, 0, 1.0)


def test_group_value_kept_without_cab():
    m = Machine(src=(3, 3), cabs=())                 # no cab linked: the value is kept for later
    m.pedal(2, 0.5)
    assert m.sends == [] and m.bytes_at("pv_grp", 4)[3] == 128 and m.bytes_at("pv_gset", 1) == [1 << 3]
    assert m.cnt() == [0, 1, 0, 0, 0]
    m = Machine(src=(3, 3), cabs=((1, 1), (2, 1)))
    m.u.mem_write(P.DRV + 0x18 + 0x18 + 0x11, b"\x15")  # record 2 is not a Powercab
    m.pedal(2, 0.5)
    assert [s for s, _ in m.sends] == [write(1, 128)]


def test_source_value_clamps_and_vmax():
    for bits, k in ((f32(1.5), 255), (0x7F800000, 255), (f32(-0.25), 0), (0x7FC00000, 0), (0x80000000, 0)):
        m = Machine(src=(1, 1), cabs=((1, 1),))
        m.pedal(0, bits=bits)
        assert [s for s, _ in m.sends] == [write(1, k)], hex(bits)
    m = Machine(src=(3, 3))
    m.poke("pv_vmax", [40])
    m.pedal(2, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 40), write(2, 40)] and m.bytes_at("pv_grp", 4)[3] == 255


def test_listeners_disabled():
    m = Machine(src=(3, 1))
    m.poke("pv_cfg", [2])
    m.ignored(6, 2, 1.0)
    m.ignored(6, 0, 1.0)


def test_init_once():
    m = Machine()
    m.run("pv_init", ())
    m.run("pv_init", ())
    assert [c for c, _ in m.listeners] == ["add"] * 2 and m.bytes_at("pv_reg", 1) == [1]
    m.run("pv_fini", ())
    m.run("pv_fini", ())
    assert [c for c, _ in m.listeners] == ["add"] * 2 + ["remove"] * 2
    assert m.bytes_at("pv_reg", 1) == [0] and m.registered == {}
    m.run("pv_init", ())                             # registers again after pv_fini
    assert len(m.listeners) == 6 and set(m.registered) == {3, 6}, "no class-4 (Volume knob) listener"


def test_listener_records():
    m = Machine(src=(3, 3))
    m.run("pv_init", ())
    assert m.registered == {6: m.sym("pv_lexp"), 3: m.sym("pv_ltick")}
    for cls, name, handler in ((6, "pv_lexp", "pv_exp"), (3, "pv_ltick", "pv_tick")):
        rec = m.sym(name)
        assert struct.unpack("<I", m.u.mem_read(rec + 8, 4))[0] == m.sym(handler) | 1
        assert m.u.mem_read(rec + 0x10, 1)[0] == cls
    a, b = sorted((m.syms["pv_lexp"], m.syms["pv_ltick"]))
    assert b - a >= 0x1C, "the stock name copy (rec + 0x11, 8 bytes) stays inside its record"
    m.pedal(2, 0.345098, via=True)                   # as the dispatcher calls it: handler(ev, ctx)
    assert [s for s, _ in m.sends] == [write(1, 88), write(2, 88)]
    m.set_src((1, 1))
    m.pedal(0, 0.5, via=True)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]

def test_exp_value_held_until_stable():
    h = P.HOLD_TICKS
    assert h >= 3, "the sequences below hold a value over at least two ticks"
    m = Machine(src=(3, 3))                          # both cabs on EXP 3 (pedal 2)
    m.post(6, 2, 88 / 255)                           # passes its gates: held, nothing sent or counted yet
    assert m.calls == [] and m.sends == [] and m.cnt() == [0] * 5
    assert m.held() == (1 << 2, [0, 0, 0, 0, 88, 0])
    for t in range(1, h):
        m.tick()
        assert m.calls == [] and m.held() == (1 << 2, [0, 0, 0, 0, 88, t])
    m.tick()                                         # the hold's last tick: sent, under the store mutex
    assert [s for s, _ in m.sends] == [write(1, 88), write(2, 88)]
    assert m.calls == [("lock", 1), ("lock", 2), ("send", 2), ("unlock", 1), ("lock", 2), ("send", 2), ("unlock", 1),
                       ("unlock", 0)], m.calls
    assert m.held()[0] == 0 and m.cnt() == [0, 1, 2, 0, 0] and m.bytes_at("pv_grp", 4)[3] == 88
    for _ in range(5):                               # nothing held: nothing happens
        m.tick()
        assert m.calls == [] and m.cnt() == [0, 1, 2, 0, 0]
    m.run("pv_tick", (EV, CTX), count=6)             # and it returns at once (6 instructions; every 10 ms)

    m = Machine(src=(3, 3))                          # a change of 1 keeps the count going, the newest k is sent
    m.post(6, 2, 128 / 255)
    m.tick()
    m.post(6, 2, 129 / 255)
    assert m.held() == (1 << 2, [0, 0, 0, 0, 129, 1])
    m.ticks(h - 2)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 129), write(2, 129)]
    m.post(6, 2, 101 / 255)                          # downwards too
    m.tick()
    m.post(6, 2, 100 / 255)
    m.ticks(h - 2)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 100), write(2, 100)]
    m.post(6, 2, 50 / 255)                           # a change of 2 starts the count again
    m.ticks(h - 1)
    m.post(6, 2, 52 / 255)
    assert m.held() == (1 << 2, [0, 0, 0, 0, 52, 0])
    m.ticks(h - 1)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 52), write(2, 52)] and m.cnt()[1] == 3

    m = Machine(src=(3, 3))                          # a pedal on the move is sent once it rests
    for k in range(10, 250, 12):
        m.post(6, 2, k / 255)
        m.tick()
        assert m.calls == [], k
    m.ticks(h - 2)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 238), write(2, 238)] and m.cnt()[1:3] == [1, 2]

    m = Machine(src=(2, 3))                          # each pedal holds its own value
    m.post(6, 1, 0.2)
    m.tick()
    m.post(6, 2, 0.4)
    assert m.held() == (0b110, [0, 0, 51, 1, 102, 0])
    m.ticks(h - 2)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 51)]
    m.tick()
    assert [s for s, _ in m.sends] == [write(2, 102)] and m.held()[0] == 0
    m.post(6, 1, 0.6)                                # both due at the same tick
    m.post(6, 2, 0.8)
    m.ticks(h - 1)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 153), write(2, 204)] and m.cnt() == [0, 4, 4, 0, 0]

    m = Machine(src=(1, 1))                          # EXP 1 (the treadle) is held its own count, whatever it does then
    m.pedal(0, 0.2)
    assert [s for s, _ in m.sends] == [write(1, 51), write(2, 51)] and m.held() == (0, [51, P.EXP1_TICKS, 0, 0, 0, 0])

    m = Machine(src=(3, 3))                          # ticks posted by another task do not count
    m.post(6, 2, 0.5)
    m.set_task(22, entry=0x10009AE5)
    for _ in range(h + 1):
        m.tick()
        assert m.calls == [] and m.held() == (1 << 2, [0, 0, 0, 0, 128, 0])
    m.set_task(SCAN)
    m.ticks(h - 1)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]

    for pedal, src in ((1, (2, 2)), (2, (3, 3))):    # the jack and travel gates are read again at the last tick
        for lo, hi, plugged in ((200, 900, 0), (950, 200, 1), (200, 549, 1)):
            m = Machine(src=src)
            m.post(6, pedal, 0.5)
            m.set_pedal(pedal, lo, hi, plugged)
            m.ticks(h - 1)
            assert m.cnt() == [0] * 5
            m.tick()                                 # dropped, counted as gated
            assert m.calls == [] and m.cnt() == [0, 0, 0, 0, 1] and m.held()[0] == 0, (pedal, lo, hi, plugged)
            assert m.bytes_at("pv_gset", 1) == [0]
            m.tick()
            assert m.calls == [] and m.cnt() == [0, 0, 0, 0, 1]

    m = Machine(src=(3, 3))                          # the feature turned off while a value is held: it is dropped
    m.post(6, 2, 0.5)
    m.poke("pv_cfg", [2])
    m.tick()
    assert m.calls == [] and m.held()[0] == 0 and m.cnt() == [0] * 5
    m.poke("pv_cfg", [0])
    m.ticks(h + 1)


def test_transient_then_unplug_sends_nothing():
    """A plug being pulled: the averaged reading can post up to 1.0 while the jack still reads connected; the pass
    that sees the raw sample >= 1000 clears the connected byte (and the calibration) before it posts 0."""
    h = P.HOLD_TICKS
    m = Machine(src=(3, 3))
    m.pedal(2, 77 / 255)
    assert [s for s, _ in m.sends] == [write(1, 77), write(2, 77)]
    m.post(6, 2, 1.0)                                # the transient, still connected
    m.tick()
    m.ticks(h - 2)                                   # passes with no new post (the average stays at the top)
    m.set_pedal(2, 950, 200, 0)                      # the unplug pass: connected cleared, calibration reset
    m.gated(6, 2, 0.0)                               # its post of 0 is turned away
    m.tick()                                         # the hold's last tick: the held 1.0 is dropped
    assert m.calls == [] and m.sends == [] and m.held()[0] == 0 and m.cnt() == [0, 1, 2, 0, 2]
    for _ in range(3):
        m.tick()
        assert m.calls == []
    assert m.known() == [77, 77, 0xFF, 0xFF] and m.bytes_at("pv_grp", 4)[3] == 77

    m = Machine(src=(2, 2))                          # a climb over several passes, then the unplug
    for v in (0.6, 0.85, 1.0):
        m.post(6, 1, v)
        m.tick()
    m.set_pedal(1, 200, 900, 0)                      # only the connected byte cleared: still dropped
    m.ticks(h - 1)
    assert m.calls == [] and m.held()[0] == 0 and m.cnt() == [0, 0, 0, 0, 1] and m.bytes_at("pv_gset", 1) == [0]

    m = Machine(src=(3, 3))                          # the hold's reach: connected still set at the last tick
    m.post(6, 2, 1.0)
    m.ticks(h - 1)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)]


def test_hold_ticks_from_the_build():
    """The hold's length is a data byte (pv_holdn) the build writes from HOLD_TICKS (or hold_ticks), so a live test can
    change it in RAM without a new module."""
    code, syms = P.build()
    assert list(code[syms["pv_holdn"]:syms["pv_holdn"] + 3]) == [P.EXP1_TICKS, P.HOLD_TICKS, P.HOLD_TICKS]
    for n in (1, 2, 5, P.HOLD_TICKS + 1):
        m = Machine(src=(3, 3), hold_ticks=n)
        assert m.bytes_at("pv_holdn", 3) == [P.EXP1_TICKS, n, n]
        m.post(6, 2, 0.5)
        m.ticks(n - 1)
        m.tick()
        assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)], n
        assert m.held()[0] == 0
    m = Machine(src=(3, 3), hold_ticks=5)            # changed in RAM: the next hold uses the new length
    m.poke("pv_holdn", [2] * 3)
    m.post(6, 2, 0.5)
    m.tick()
    assert m.calls == []
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]
    for bad in (0, 256):
        try:
            P.build(hold_ticks=bad)
        except AssertionError:
            continue
        raise AssertionError(f"hold_ticks={bad} accepted")
    for bad in (0, 256):
        try:
            P.build(exp1_ticks=bad)
        except AssertionError:
            continue
        raise AssertionError(f"exp1_ticks={bad} accepted")


def test_fini_drops_held_values():
    """pv_fini forgets what is held, so a value held before the listeners were removed never goes out after they are
    registered again; it forgets the pedals' range snapshots too (the first event after that is not sent)."""
    for registered in (True, False):
        m = Machine(src=(3, 3))
        if registered:
            m.run("pv_init", ())
        m.post(6, 2, 0.5)
        m.tick()
        assert m.held() == (1 << 2, [0, 0, 0, 0, 128, 1])
        m.run("pv_fini", ())
        assert m.held()[0] == 0 and m.calls == (([("remove", 6), ("remove", 3)] if registered else [])
                                                + [("lock", 1), ("unlock", 0)])
        assert m.bytes_at("pv_sset", 1) == [0], "the snapshots are forgotten too"
        m.run("pv_init", ())
        m.ticks(m.hold + 1, via=True)
        assert m.cnt() == [0] * 5 and m.bytes_at("pv_gset", 1) == [0]


def sweep(m, p, steps, value=1.0):
    """A first sweep after power-on / re-plug: each event's pass has learned a range (lo, hi) wider than the last one,
    and the value, scaled against that range, is at the top (the pedal moving towards the loud end). A scan pass each:
    the event, then the tick."""
    for lo, hi in steps:
        m.set_pedal(p, lo, hi, 1, learned=False)
        m.post(6, p, value)
        m.tick()


def test_first_sweep_sends_nothing():
    """While the learned range still grows, nothing goes out: a sweep to the loud end posts values near 1.0 against a
    range that is not yet the pedal's full one, so none of them may reach the cabs, held or not."""
    h = P.HOLD_TICKS
    for p, src, start in ((2, (3, 3), (950, 200)), (1, (2, 2), (950, 200)), (0, (1, 1), (450, 750))):
        m = Machine(src=src)
        m.set_pedal(p, *start, 1)                    # the seeds after power-on / re-plug, as the module last saw them
        if p == 0:
            steps = [(450 - 20 * i, 750) for i in range(1, 11)] + [(242, 750)]     # the treadle: min goes down
        else:
            steps = [(100, 120 + 40 * i) for i in range(1, 22)] + [(100, 990)]     # a knob box: max goes up
        sweep(m, p, steps)
        assert m.sends == [] and m.calls == [] and m.held()[0] == 0, p
        assert m.cnt() == [0, 0, 0, 0, len(steps)], (p, m.cnt())             # every event turned away
        m.ticks(h + 1)                               # the sweep ends at the loud end: still nothing
        assert m.sends == [] and m.bytes_at("pv_gset", 1) == [0] and m.known() == [0xFF] * 4
        assert m.snap(p) == (1, *steps[-1]), "the last event's range is the snapshot"


def test_range_stable_then_sends():
    """After the sweep, a move inside the learned range (min and max as at the previous event) goes out once the pedal has
    been at the quiet end; what it did before that is turned away."""
    for p, src, steps in ((2, (3, 3), [(100, 500), (100, 800), (100, 990)]), (0, (1, 1), [(300, 750), (242, 750)])):
        m = Machine(src=src)
        sweep(m, p, steps)
        assert m.sends == [] and m.base(p) == 0
        m.gated(6, p, 0.5)                           # the range has stopped growing, but the pedal was not at the quiet end
        m.pedal(p, 0.0)
        assert [s for s, _ in m.sends] == [write(1, 0), write(2, 0)], p
        assert m.base(p) == steps[-1][1] - steps[-1][0]
        m.pedal(p, 0.5)                              # picked up: sent (after the hold)
        assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)], p
        assert m.cnt() == [0, 2, 4, 0, len(steps) + 1]
        m.pedal(p, 0.2)
        assert [s for s, _ in m.sends] == [write(1, 51), write(2, 51)], p


def test_range_growth_drops_held_value():
    """An EXP 2 / 3 value is held; if the range grows before it is due, it is dropped (at the tick, or at once when
    the growing event comes in), counted as gated, and nothing is sent."""
    h = P.HOLD_TICKS
    m = Machine(src=(3, 3))                          # max grows between the post and the last tick
    m.post(6, 2, 0.5)
    m.ticks(h - 1)
    m.set_pedal(2, 200, 960, 1, learned=False)
    m.tick()
    assert m.calls == [] and m.held()[0] == 0 and m.cnt() == [0, 0, 0, 0, 1]
    assert m.snap(2) == (1, 200, 960), "the grown range is the new snapshot"
    m.ticks(h + 1)
    m.gated(6, 2)                                    # clearly wider: from the quiet end again
    m.pedal(2, 0.0)
    m.pedal(2, 0.5)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]

    m = Machine(src=(3, 3))                          # up to 1/16 of the span (700 + 43): nothing is dropped
    m.post(6, 2, 0.5)
    m.ticks(h - 1)
    m.set_pedal(2, 200, 943, 1, learned=False)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)] and m.cnt() == [0, 1, 2, 0, 0]
    m.set_pedal(2, 200, 944, 1, learned=False)
    m.gated(6, 2)

    m = Machine(src=(3, 3))                          # min shrinks: the same
    m.post(6, 2, 0.5)
    m.set_pedal(2, 150, 900, 1, learned=False)
    m.ticks(h - 1)
    m.tick()
    assert m.calls == [] and m.held()[0] == 0 and m.cnt() == [0, 0, 0, 0, 1]

    m = Machine(src=(2, 3))                          # an event with a grown range drops that pedal's held value now
    m.post(6, 1, 0.3)
    m.post(6, 2, 0.5)
    m.tick()
    m.set_pedal(2, 200, 1000, 1, learned=False)
    m.post(6, 2, 1.0)
    assert m.calls == [] and m.held() == (1 << 1, [0, 0, 77, 1, 128, 1]) and m.cnt() == [0, 0, 0, 0, 1]
    m.ticks(h - 2)
    m.tick()                                         # pedal 1 (its range unchanged) still goes out
    assert [s for s, _ in m.sends] == [write(1, 77)] and m.held()[0] == 0
    m.ticks(h + 1)
    assert m.cnt() == [0, 1, 1, 0, 1]


def test_first_event_after_boot_not_sent():
    """At power-on no range has been seen (no snapshot): a pedal's first event only takes the snapshot, counted as
    gated; with the range unchanged the next one from the quiet end goes out."""
    h = P.HOLD_TICKS
    for p, src in ((0, (1, 1)), (1, (2, 2)), (2, (3, 3))):
        m = Machine(src=src)
        m.poke("pv_sset", [0])                       # as built: no snapshot
        assert m.snap(p)[0] == 0
        m.post(6, p, 0.5)
        assert m.calls == [] and m.held()[0] == 0 and m.cnt() == [0, 0, 0, 0, 1], p
        assert m.snap(p) == ((1,) + ((242, 750) if p == 0 else (200, 900)))
        m.ticks(h + 1)
        m.gated(6, p, 0.5)                           # nor the next: the pedal has not been at the quiet end
        m.pedal(p, 0.0)
        assert [s for s, _ in m.sends] == [write(1, 0), write(2, 0)], p
        m.pedal(p, 0.5)
        assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)], p
    code, syms = P.build()
    assert code[syms["pv_sset"]] == 0 and code[syms["pv_snap"]:syms["pv_snap"] + 24] == bytes(24)


class Pedal:
    """A pedal on EXP input p as the scan task handles it, one pass per 10 ms: the raw reading widens the learned range, a
    changed reading posts its value scaled against that range, then the pass's tick. up: the loud end is the raw maximum
    (a knob box), else the minimum (the treadle)."""

    def __init__(self, m, p, raw, up=True):
        self.m, self.p, self.up, self.raw = m, p, up, raw
        self.replug()

    def replug(self):
        """The range as after power-on or a re-plug: only where the pedal stands."""
        self.lo = self.hi = self.raw
        self.m.set_pedal(self.p, self.lo, self.hi, 1, learned=False)

    def to(self, raw):
        """One pass with the pedal at raw: the ks sent to cab 1 in it."""
        m, out = self.m, []
        if raw != self.raw:
            self.raw, self.lo, self.hi = raw, min(self.lo, raw), max(self.hi, raw)
            m.set_pedal(self.p, self.lo, self.hi, 1, learned=False)
            v = (raw - self.lo) / (self.hi - self.lo)
            m.post(6, self.p, v if self.up else 1 - v)
            out += m.sends
        m.tick()
        return [sent_k(s) for s, _ in out + m.sends if s[7] == 1]

    def move(self, raw, step=20, rest=12, still=False):
        """To raw, step counts a pass, then rest passes there, with the last count of noise or (still) without."""
        out = []
        while self.raw != raw:
            out += self.to(self.raw + max(-step, min(step, raw - self.raw)))
        for i in range(rest):
            out += self.to(raw + (0 if i % 2 or still else 1 if raw < self.hi else -1))
        return out + self.to(raw)


def test_part_way_first_push_does_not_jump():
    """After power-on or a re-plug a pedal pushed only part-way has a settled range that is not its whole travel, so half way
    reads as the loud end. Nothing goes out until it has been at the quiet end; then the cabs start from there."""
    for p, src, up in ((0, (1, 1), False), (1, (2, 2), True), (2, (3, 3), True)):
        at = (lambda x: 200 + x) if up else (lambda x: 900 - x)          # x: 0 the quiet end .. 700 the loud end
        for max_idx in (9, 0):
            m = Machine(src=src, max_idx=max_idx)
            m.poke("pv_sset", [0])
            m.poke("pv_base", [0] * 12)
            d = Pedal(m, p, at(0), up)
            assert d.move(at(400)) == [], "pushed part-way and left there"
            assert d.move(at(380)) == [] and d.move(at(390)) == [], "small moves there: 0.98 of the learned range"
            sent = d.move(at(0))
            assert sent and sent[0] <= P.LOW_K and sent[-1] <= 1, (p, sent)
            sent = d.move(at(300), step=5)
            assert abs(sent[-1] - scaled(0.75, max_idx)) <= 1, "from the quiet end it follows (0.75 of the range learned so far)"
            d.move(at(700))
            assert d.move(at(0))[-1] <= 1 and abs(d.move(at(350))[-1] - scaled(0.5, max_idx)) <= 1
            top = d.move(at(700))[-1]
            assert top >= scaled(1.0, max_idx) - 1, "and the whole travel is Max Volume"

    m = Machine(src=(3, 3))                          # the test sees the jump: with the pick-up test let through (every k
    m.poke("pv_sset", [0])                           # counts as quiet) the small move sends nearly full volume
    m.poke("pv_low", [255])
    d = Pedal(m, 2, 200)
    d.move(600)
    assert max(d.move(590)) >= 240


def test_replug_follows_from_the_level_it_has():
    """A re-plugged pedal moves its source again once it is no louder than the level the cabs already have."""
    m = Machine(src=(3, 3))
    d = Pedal(m, 2, 200)
    d.move(900), d.move(200)
    assert d.move(480)[-1] in (102, 103)             # 0.4
    m.set_pedal(2, 950, 200, 0)                      # pulled out, and in again
    m.gated(6, 2, 0.0)
    d.replug()
    assert d.move(900) == [], "up to the loud end: nothing"
    sent = d.move(200, step=2, rest=0) + d.move(200)
    assert all(k <= 103 for k in sent) and sent[-1] <= 1
    level = m.bytes_at("pv_grp", 4)[3]
    assert level <= 1 and d.move(900)[-1] >= 254


def test_small_growth_keeps_the_pedal():
    """A used pedal still gains a few counts now and then: up to 1/16 more than the span it was picked up in changes
    nothing, more than that has to be picked up again; many small gains add up."""
    m = Machine(src=(3, 3))
    d = Pedal(m, 2, 200)
    d.move(840), d.move(200)
    assert m.base(2) == 640
    assert d.move(880)[-1] >= 254, "640 + 40: still picked up"
    m = Machine(src=(3, 3))
    d = Pedal(m, 2, 200)
    d.move(840), d.move(200)
    assert d.move(899, step=300) == [], "59 counts more at once: not picked up any more"
    assert m.base(2) == 640 and m.bytes_at("pv_grp", 4)[3] <= 1
    d.move(200)                                      # (the cabs are still at the quiet end: nothing to send)
    assert m.base(2) == 699 and d.move(550)[-1] in (127, 128)


def test_last_count_of_a_fast_push():
    """A push that ends a count further than ever, the pedal dead still from then on (no more events): the end value still goes
    out, at either end, on every input."""
    for p, step, up in itertools.product(range(3), (9, 60, 176, 700), (True, False)):
        m = Machine(src=(p + 1, p + 1))
        d = Pedal(m, p, 200, up)
        d.move(900), d.move(200), d.move(900), d.move(200)
        for goal in (901, 199, 903, 197):
            d.move(goal, step=step, still=True)
            loud = (goal > 500) == up
            assert m.bytes_at("pv_grp", 4)[p + 1] == (255 if loud else 0), (p, step, up, goal)
            assert m.known()[:2] == [255 if loud else 0] * 2


def test_never_a_jump_up():
    """Any movement after power-on, on any input: a write is louder than the one before (the first: than the quiet end) only
    by what the pedal has travelled since then, plus the 1/16 a range may gain."""
    import random
    for seed in range(12):
        rnd = random.Random(seed)
        p = seed % 3
        up, step = p != 0, rnd.choice((3, 15, 60))
        m = Machine(src=(p + 1, p + 1))
        m.poke("pv_sset", [0])
        m.poke("pv_base", [0] * 12)
        d = Pedal(m, p, rnd.randrange(200, 901), up)
        last, travelled = None, 0                    # travelled: raw counts since the last write (before the first one:
        quiet = lambda: (d.raw - d.lo if up else d.hi - d.raw) <= P.LOW_K / 255 * (d.hi - d.lo)     # since the quiet end)
        for _ in range(14):
            goal = rnd.choice((200, 900, rnd.randrange(200, 901), rnd.randrange(200, 901)))
            rest = rnd.choice((0, 1, 8))
            while d.raw != goal or rest:
                was = d.raw
                if d.raw == goal:
                    rest -= 1
                sent = d.to(d.raw + max(-step, min(step, goal - d.raw)))
                travelled = 0 if last is None and d.hi - d.lo >= P.CAL_SPAN and quiet() else travelled + abs(d.raw - was)
                for k in sent:
                    before = P.LOW_K if last is None else last
                    assert k - before <= 255 * travelled / (d.hi - d.lo) + 255 / 16 + 2, (seed, last, k, travelled)
                    last, travelled = k, 0


def test_exp1_send_rate():
    """A treadle kept on the move sends its latest value once every EXP1_TICKS scan passes, not once per pass, and the
    value it rests at always goes out."""
    for n in (P.EXP1_TICKS, 2):
        m = Machine(src=(1, 1), exp1=n)
        sent = []
        for i in range(100):
            m.post(6, 0, (i + 1) / 100)
            assert m.sends == []
            m.tick()
            sent.append([sent_k(s) for s, _ in m.sends if s[7] == 1])
        assert [i for i, s in enumerate(sent) if s] == list(range(n - 1, 100, n))
        assert [s[0] for s in sent if s] == [scaled((i + 1) / 100, 9) for i in range(n - 1, 100, n)]
        assert m.cnt()[1:3] == [100 // n, 2 * (100 // n)]
        m.post(6, 0, 0.3)                            # one last move, then at rest
        assert m.wait(n) == [write(1, 77), write(2, 77)] and m.wait(3 * n) == []


def test_settings_declared():
    """Global Settings > Unbound > Powercab: a Vol Source per chain position 1 / 2, Off by default; the
    choice index is the source code the module reads (0 Off, 1..3 EXP 1..3)."""
    choices = ("Off", "EXP 1", "EXP 2", "EXP 3")
    assert [(s.key, s.label, s.choices, s.default, s.category) for s in P.SETTINGS[:2]] == [
        ("powercab_vol.cab1", ("Powercab 1", "Vol Source"), choices, 0, S.UNBOUND),
        ("powercab_vol.cab2", ("Powercab 2", "Vol Source"), choices, 0, S.UNBOUND)]
    for s in P.SETTINGS:
        S.check(s)
    S.check_registry()
    assert [(p.key, p.word, p.lsb, p.width, p.vid, p.slot) for p in S.REGISTRY if p.group == "powercab_vol"] == [
        ("powercab_vol.cab1", 62, 14, 2, 0xE9, 0), ("powercab_vol.cab2", 62, 16, 2, 0xEA, 1),
        ("powercab_vol.max", 62, 18, 4, 0xEB, 2)]
    assert P.SETTINGS_TITLE == "Powercab"
    assert P.CAB_KEYS == KEYS and P.MAX_KEY == MAX
    assert P.ENABLED == (os.environ.get("NAM_PC_VOLUME") == "1")
    m = Machine(src=(0, 0))                          # each choice index drives (or not) as its name says
    for v, name in enumerate(choices):
        m.set_src((v, v))
        m.u.mem_write(m.sym("pv_grp"), bytes([0xFF] * 4))
        m.poke("pv_gset", [0])
        if name == "Off":
            for p in range(3):
                m.unused(6, p)
        else:
            m.pedal(v - 1, 0.5)
        assert m.bytes_at("pv_gset", 1) == ([0] if name == "Off" else [1 << v]), name

def test_every_stored_source_is_a_choice():
    """The 2-bit field has no value past the last choice (a fifth source needs a wider field, so a new registry line)."""
    for s in P.SETTINGS[:2]:
        assert len(s.choices) - 1 == (1 << S.registry(s.key).width) - 1 == 3 and s.default == 0


def scaled(v, idx):
    """The documented rule: v clamped to at most 1.0, then k = floor(v x (25.5 x (idx + 1)) + 0.5), each step in
    single precision (the factor is exact; the product and the sum round to nearest), clamped to 0..255, negative and
    NaN 0; so k never exceeds Max Volume. For idx 9 this is round(v x 255), the cab knob's rule; a half rounds up
    (127.5 -> 128, 25.5 -> 26)."""
    def f(x):
        return struct.unpack("<f", struct.pack("<f", x))[0]
    if v == v:
        v = min(v, 1.0)
    x = f(f(f(v) * (25.5 * (idx + 1))) + 0.5)
    return 0 if x != x or x < 0 else int(min(x, 255))


def test_max_volume_declared():
    """Global Settings > Unbound > Powercab / Max Volume: 10 % .. 100 %, default 100 % (index 9), after the
    two Vol Source settings on the same page; the build writes its field into the module."""
    s = P.SETTINGS[2]
    assert len(P.SETTINGS) == 3
    assert (s.key, s.label, s.default, s.category) == (MAX, ("Powercab", "Max Volume"), 9, S.UNBOUND)
    assert s.choices == tuple(f"{10 * (i + 1)}%" for i in range(10)) and len(s.choices) == 10
    S.check(s)
    feature = types.SimpleNamespace(ENABLED=True, SETTINGS=P.SETTINGS, SETTINGS_TITLE="Powercab", __name__="powercab_vol")
    pages = S.unbound_pages([feature], S.collect([feature]))
    assert pages == [("Unbound: Powercab", [0xE9, 0xEA, 0xEB, S.EMPTY, S.EMPTY, S.EMPTY])]
    code, syms = P.build()
    assert struct.unpack_from("<H", code, syms["pv_maxid"])[0] == MAXV
    assert struct.unpack_from("<H", P.build(max_key=None)[0], syms["pv_maxid"])[0] == 0
    assert struct.unpack_from("<H", P.load()[0], syms["pv_maxid"])[0] == 0, "assembled: no setting (100 %)"
    try:
        P.build(max_key=KEYS[0])         # a Vol Source: not the field the module decodes there
    except AssertionError:
        return
    raise AssertionError("a Vol Source accepted as Max Volume")


def test_source_scaled_by_max():
    """A source move sends k = scaled(v, idx): EXP 2 / 3 and EXP 1 alike."""
    for idx, k in ((4, 128), (9, 255), (0, 26)):
        m = Machine(src=(2, 2), max_idx=idx)         # EXP 2: held, then sent scaled
        m.pedal(1, 1.0)
        assert [s for s, _ in m.sends] == [write(1, k), write(2, k)], idx
        assert m.bytes_at("pv_grp", 4)[2] == k, "the group holds the scaled value"
        m = Machine(src=(1, 1), max_idx=idx)         # EXP 1
        m.pedal(0, 1.0)
        assert [s for s, _ in m.sends] == [write(1, k), write(2, k)], idx
    assert (scaled(1.0, 4), scaled(1.0, 0), scaled(0.5, 9), scaled(1 / 255, 0)) == (128, 26, 128, 0)
    m = Machine(src=(1, 1))                          # past full travel: no more than Max Volume
    for idx, k in ((0, 26), (4, 128)):
        m.set_max(idx)
        for v in (1.5, float("inf")):
            m.pedal(0, 0.0)
            m.pedal(0, v)
            assert [s for s, _ in m.sends] == [write(1, k), write(2, k)], (idx, v)
            assert scaled(v, idx) == k
    m = Machine(src=(1, 1))                          # the rule, for every idx over a sweep of values
    values = [i / 255 for i in range(256)] + [i / 997 for i in range(998)] + [-0.5, 1.5, float("inf"), float("nan")]
    for idx in range(10):
        m.set_max(idx)
        for v in values:
            m.pedal(0, v)
            assert m.bytes_at("pv_grp", 4)[1] == scaled(v, idx), (idx, v)


def test_report_answered_with_scaled_level():
    """The level a report gets back is the source's scaled level; the report's own value is not scaled."""
    m = Machine(src=(2, 2), max_idx=4, linked=True)
    m.pedal(1, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]
    m.event(1, report(1, 200))
    assert m.answer() == [write(1, 128)] and m.bytes_at("pv_grp", 4)[2] == 128
    m.event(1, report(1, 128))
    assert m.answer() == []

def test_max_out_of_range_is_100():
    """A Max Volume value out of 0..9, or no setting in the build, is 100 % (half travel: 128, not more)."""
    for idx in range(10, 16):                        # (what the 4-bit field can hold past the last choice)
        m = Machine(src=(1, 1), max_idx=idx)
        m.pedal(0, 0.5)
        assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)], idx
        m.pedal(0, 1.0)
        assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)], idx
    m = Machine(src=(1, 1), max_key=None, max_idx=0)     # no Max Volume setting in the build: 100 %
    m.pedal(0, 0.5)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]


def test_vmax_after_max():
    m = Machine(src=(1, 1), max_idx=4)               # 50 % -> 128, then the RAM cap
    m.poke("pv_vmax", [40])
    m.pedal(0, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 40), write(2, 40)]
    m = Machine(src=(1, 1), max_idx=4)
    m.poke("pv_vmax", [200])
    m.pedal(0, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]


def test_join_sends_scaled_value():
    m = Machine(src=(3, 3), cabs=((1, 1),), max_idx=4)
    m.event(0)
    m.pedal(2, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 128)]
    m.set_cabs(((1, 1), (2, 1)))
    m.event(0)
    assert [s for s, _ in m.sends] == [write(2, 128)]


def test_max_read_each_event():
    m = Machine(src=(1, 1))
    m.pedal(0, 1.0)
    assert [s for s, _ in m.sends] == [write(1, 255), write(2, 255)]
    m.set_max(4)
    m.pedal(0, 0.8)
    assert [s for s, _ in m.sends] == [write(1, 102), write(2, 102)]
    m.set_max(0)
    m.pedal(0, 0.8)
    assert [s for s, _ in m.sends] == [write(1, 20), write(2, 20)]


def test_due_value_for_unused_source_dropped():
    """An EXP 3 value is held; its cab is set Off before the due tick: nothing is sent and the source's value is
    forgotten (a cab set to EXP 3 later does not get it)."""
    m = Machine(src=(3, 0))
    m.event(0)
    m.pedal(2, 0.2)
    assert [s for s, _ in m.sends] == [write(1, 51)] and m.bytes_at("pv_gset", 1) == [1 << 3]
    m.post(6, 2, 0.5)
    m.ticks(m.hold - 1)
    m.set_src((0, 0))
    m.tick()
    assert m.sends == [] and m.calls == [("lock", 1), ("unlock", 0)] and m.held()[0] == 0
    assert m.bytes_at("pv_gset", 1) == [0] and m.cnt() == [0, 1, 1, 0, 0]
    m.set_src((3, 0))
    m.set_cabs(())
    m.event(0)
    m.set_cabs(((1, 1), (2, 1)))
    m.event(0)
    assert m.sends == []


def test_report_snaps_back_to_source_level():
    """A report from a cab on a source with a level that differs from it gets the level back once the cab has been
    quiet for the quiet time, that cab only."""
    m = Machine(src=(2, 2), linked=True)
    m.pedal(1, 38 / 255)
    assert [s for s, _ in m.sends] == [write(1, 38), write(2, 38)]
    before = m.cnt()
    m.event(1, report(1, 120))
    assert m.sends == [] and m.known()[:2] == [120, 38]
    assert m.answer() == [write(1, 38)] and m.known()[:2] == [38, 38]
    assert m.bytes_at("pv_grp", 4)[2] == 38 and m.cnt() == [before[0] + 1, before[1], before[2] + 1] + before[3:]
    m.event(1, report(2, 255))
    assert m.answer() == [write(2, 38)]


def test_report_equal_to_level_sends_nothing():
    stock = ("stock", EV, P.DRV, 0, 0)
    m = Machine(src=(2, 2), linked=True)
    m.pedal(1, 38 / 255)
    m.event(1, report(1, 38))
    assert m.sends == [] and m.calls == [stock, ("lock", 1), ("unlock", 0)], m.calls
    assert m.answer() == [] and m.known()[:2] == [38, 38] and m.cnt()[3] == 1, "known to be at the level"
    assert m.calls == [("lock", 1), ("lock", 2), ("unlock", 1), ("unlock", 0)], m.calls
    m = Machine(src=(2, 2), linked=True)             # level 200 capped at vmax 40: the cab at 40 is where it belongs
    m.poke("pv_vmax", [40])
    m.pedal(1, 200 / 255)
    assert [s for s, _ in m.sends] == [write(1, 40), write(2, 40)]
    m.event(1, report(1, 40))
    assert m.answer() == []


def test_link_change_pair_restores_level():
    """After a link change every linked cab reports 0, then its knob: the pair ends in exactly one answer per cab, the
    quiet time after the cab's second report; nothing goes out between the two reports."""
    for between in (0, 2, P.QUIET_TICKS - 1):        # scan ticks between the pair's two reports
        m = Machine(src=(2, 2), linked=True)
        m.pedal(1, 38 / 255)
        m.event(0)
        assert m.sends == []
        for addr, knob in ((1, 126), (2, 134)):
            m.event(1, report(addr, 0))
            assert m.sends == [] and m.wait(between) == [], addr
            m.event(1, report(addr, knob))
            assert m.sends == [], addr
            assert m.answer() == [write(addr, 38)], (between, addr)
            assert m.wait(3 * m.quiet) == [] and m.pending() == 0, "one answer per pair"
        assert m.known()[:2] == [38, 38] and m.bytes_at("pv_grp", 4)[2] == 38
    m = Machine(src=(2, 2), linked=True)             # both cabs' pairs interleaved: one answer each
    m.pedal(1, 38 / 255)
    m.event(0)
    for msg in (report(1, 0), report(2, 0), report(1, 126), report(2, 134)):
        m.event(1, msg)
        assert m.sends == []
    assert m.pending() == 0b11
    assert m.answer() == [write(1, 38), write(2, 38)] and m.wait(3 * m.quiet) == []


def test_exp_without_level_sends_nothing():
    m = Machine(src=(2, 2), linked=True)
    m.event(1, report(1, 120))
    assert m.sends == [] and m.known()[0] == 120 and m.bytes_at("pv_gset", 1) == [0]
    m.set_cabs(((1, 1),))
    m.event(0)
    m.set_cabs(((1, 1), (2, 1)))
    m.event(0)
    assert m.sends == []


def test_joined_cab_gets_level_at_event0():
    """A cab that joins gets its source's level at the topology event, if its known volume differs; the cabs that
    stayed linked are not sent anything there."""
    m = Machine(src=(2, 2), cabs=((1, 1),))
    m.event(0)
    m.pedal(1, 38 / 255)
    assert [s for s, _ in m.sends] == [write(1, 38)]
    m.set_cabs(((1, 1), (2, 3)))
    m.event(0)
    assert [s for s, _ in m.sends] == [write(2, 38, sub=3)] and m.known()[:2] == [38, 38]
    m.event(1, report(2, 38))
    assert m.sends == []
    m = Machine(src=(1, 1))                          # no source has a level at power-on: a join sends nothing
    m.event(0)
    assert m.sends == [] and m.bytes_at("pv_pres", 1) == [0b11]
    m = Machine(src=(2, 2), cabs=((1, 1),))          # a joining cab already at the level: nothing sent
    m.event(0)
    m.pedal(1, 38 / 255)
    m.set_cabs(((1, 1), (2, 1)))
    m.event(1, report(2, 38))                        # found before the topology event lists it: recorded only
    m.event(0)
    assert m.sends == [] and m.cnt()[3] == 1


def test_report_off_cab_recorded_only():
    m = Machine(src=(0, 2), linked=True)
    m.pedal(1, 38 / 255)
    assert [s for s, _ in m.sends] == [write(2, 38)]
    m.event(1, report(1, 120))
    assert m.sends == [] and m.known()[:2] == [120, 38]
    m = Machine(src=(2, 2))                          # not yet listed by a topology event: recorded only
    set_group(m, 2, 38)
    m.event(1, report(1, 120))
    assert m.sends == [] and m.known()[0] == 120


def test_no_cab_to_cab_forward():
    """A report never goes to another cab, on the same source or not: only the reporting cab gets its level back."""
    for src in ((2, 2), (2, 3), (1, 1)):
        m = Machine(src=src, linked=True)
        m.poke("pv_grp", [0xFF, 128, 38, 60])        # EXP 1, 2 and 3 with a level each
        m.poke("pv_gset", [1 << 1 | 1 << 2 | 1 << 3])
        grp = m.bytes_at("pv_grp", 4)
        m.event(1, report(1, 120))
        out = m.answer()
        assert out and all(s[7] == 1 for s in out), src
        m.event(1, report(2, 10))
        out = m.answer()
        assert out and all(s[7] == 2 for s in out), src
        assert m.bytes_at("pv_grp", 4) == grp, "a report changes no level"

def test_report_at_uncapped_level_capped():
    """A cab reporting exactly the source's level when that level is above pv_vmax is sent the capped level."""
    m = Machine(src=(1, 1), cabs=((1, 1),), linked=True)
    m.poke("pv_vmax", [40])
    m.pedal(0, 128 / 255)                          # level 128, sent capped
    assert [s for s, _ in m.sends] == [write(1, 40)] and m.bytes_at("pv_grp", 4)[1] == 128
    m.event(1, report(1, 128))
    assert m.answer() == [write(1, 40)] and m.known()[0] == 40
    m = Machine(src=(2, 2), linked=True)
    m.poke("pv_vmax", [40])
    m.pedal(1, 200 / 255)
    m.event(1, report(2, 200))
    assert m.answer() == [write(2, 40)]


def test_levels_forgotten_by_fini():
    """pv_fini (the feature off) forgets every source's level: after it, a source has none until its next move."""
    m = Machine(src=(2, 1), linked=True)
    m.pedal(1, 38 / 255)
    m.pedal(0, 0.2)
    assert [s for s, _ in m.sends] == [write(2, 51)] and m.bytes_at("pv_gset", 1) == [1 << 1 | 1 << 2]
    m.run("pv_fini", ())
    assert m.bytes_at("pv_gset", 1) == [0] and m.bytes_at("pv_grp", 4) == [0xFF] * 4
    m.event(0)                                       # on again (listeners registered again)
    m.event(1, report(1, 120))
    assert m.sends == [], "EXP 2: no level until it moves"
    m.event(1, report(2, 200))
    assert m.sends == [], "EXP 1: no level until it moves"

class FakeImage:
    """Just enough of stage_main.Image: rd / wr at firmware addresses over the stock bytes STOCK names."""
    def __init__(self, stock):
        self.mem = {}
        for va, want, _ in stock:
            for i, x in enumerate(bytes.fromhex(want)):
                self.mem[va + i] = x

    def rd(self, va, n):
        return bytes(self.mem[va + i] for i in range(n))

    def wr(self, va, data):
        for i, x in enumerate(data):
            assert va + i in self.mem
            self.mem[va + i] = x


def test_site_patch():
    """The image patch: the literal the boot hands the link driver as its app callback (0x280c61f0, stock 0x280c59a1)
    becomes pv_cb in the placed module; apply checks every stock byte the module relies on first."""
    code, syms = P.build()
    assert P.CB_LITERAL == 0x280C61F0
    stock = {va: bytes.fromhex(want) for va, want, _ in P.STOCK}
    assert stock[P.CB_LITERAL] == struct.pack("<I", P.STOCK_CB)
    assert stock[0x280C61E8] == bytes.fromhex("0148"), "the ldr r0 that loads the literal"
    for va in (P.STOCK_CB & ~1, P.SEND, P.LOCK, P.UNLOCK, P.ADD_LISTENER, P.REMOVE_LISTENER, P.SCAN_ENTRY & ~1):
        assert va in stock, hex(va)
    for base in (BASE, 0x10011870, 0x1008C0AC):
        assert P.site_patches(base, syms) == {0x280C61F0: struct.pack("<I", (base + syms["pv_cb"]) | 1)}
        im = FakeImage(P.STOCK)
        before = dict(im.mem)
        line = P.apply(im, base, syms)
        assert im.rd(0x280C61F0, 4) == struct.pack("<I", (base + syms["pv_cb"]) | 1)
        assert {va: x for va, x in im.mem.items() if not 0x280C61F0 <= va < 0x280C61F4} == \
            {va: x for va, x in before.items() if not 0x280C61F0 <= va < 0x280C61F4}, "nothing else written"
        assert f"{base:#x}" in line and "Powercab" in line
    try:
        P.site_patches(BASE + 2, syms)
    except AssertionError:
        pass
    else:
        raise AssertionError("an unaligned base accepted")
    for va, want, _ in P.STOCK:                      # any stock byte off: refused, nothing written
        im = FakeImage(P.STOCK)
        im.mem[va] ^= 0xFF
        before = dict(im.mem)
        try:
            P.apply(im, BASE, syms)
        except AssertionError:
            assert im.mem == before
            continue
        raise AssertionError(f"{va:#x} not checked")


def test_fields_written():
    for code, syms in (P.build(), P.build(KEYS)):
        assert list(struct.unpack_from("<4H", code, syms["pv_ids"])) == [CAB1, CAB2, 0, 0]
    code, syms = P.build((None, KEYS[0]))
    assert list(struct.unpack_from("<4H", code, syms["pv_ids"])) == [0, CAB1, 0, 0]


def set_group(m, src, k):
    """Source src's current value is k (as a move or a report would leave it)."""
    m.poke("pv_grp", [k if s == src else 0xFF for s in range(4)])
    m.poke("pv_gset", [1 << src])


def test_join_gets_group_value():
    stock = ("stock", EV, P.DRV, 0, 0)
    m = Machine(src=(3, 3))                          # the case: grp[3] = 88, cab 1 already at it, cab 2 new
    set_group(m, 3, 88)
    m.poke("pv_known", [88, 0xFF, 0xFF, 0xFF])
    m.poke("pv_kset", [0b1])
    m.event(0)
    assert m.calls == [stock, ("add", 6), ("add", 3), ("lock", 1), ("lock", 2), ("unlock", 1),  # cab 1
                       ("lock", 2), ("send", 2), ("unlock", 1), ("unlock", 0)], m.calls
    assert [s for s, _ in m.sends] == [write(2, 88)]
    assert m.known() == [88, 88, 0xFF, 0xFF] and m.bytes_at("pv_kset", 1) == [0b11]
    assert m.bytes_at("pv_grp", 4) == [0xFF, 0xFF, 0xFF, 88] and m.bytes_at("pv_gset", 1) == [1 << 3]
    assert m.cnt() == [0, 0, 1, 1, 0] and m.bytes_at("pv_pres", 1) == [0b11]
    m.event(0)                                       # a topology event with nothing new: no cab joined, none is sent
    assert m.calls == [stock, ("lock", 1), ("unlock", 0)] and m.cnt() == [0, 0, 1, 1, 0]

    m = Machine(src=(3, 3), cabs=((1, 1),))          # cab 1 linked, its group moved, then cab 2 joins
    m.event(0)
    m.pedal(2, 88 / 255)
    assert [s for s, _ in m.sends] == [write(1, 88)]
    m.set_cabs(((1, 1), (2, 3)))                     # subtype from the table
    m.event(0)
    assert [s for s, _ in m.sends] == [write(2, 88, sub=3)] and m.calls[0] == stock
    assert m.known() == [88, 88, 0xFF, 0xFF]

    m = Machine(src=(3, 3))                          # vmax caps a join send too; the group keeps its value
    set_group(m, 3, 255)
    m.poke("pv_vmax", [40])
    m.event(0)
    assert [s for s, _ in m.sends] == [write(1, 40), write(2, 40)] and m.bytes_at("pv_grp", 4)[3] == 255

    m = Machine(src=(1, 3), cabs=((2, 1), (1, 1)))   # each cab gets its own group's value
    m.poke("pv_grp", [0xFF, 20, 0xFF, 255])
    m.poke("pv_gset", [1 << 1 | 1 << 3])
    m.event(0)
    assert sorted(s for s, _ in m.sends) == sorted([write(1, 20), write(2, 255)])
    assert m.known() == [20, 255, 0xFF, 0xFF]

    m = Machine(src=(3, 3))                          # sources from pv_over
    set_group(m, 2, 70)
    m.poke("pv_over", [2, 0, 0, 0])
    m.poke("pv_cfg", [1])
    m.event(0)
    assert [s for s, _ in m.sends] == [write(1, 70)]


def test_join_without_group_value_sends_nothing():
    m = Machine(src=(3, 3))                          # boot: no group has a value
    m.event(0)
    assert m.sends == [] and m.cnt() == [0] * 5 and m.known() == [0xFF] * 4
    m = Machine(src=(3, 3))                          # an entry without its gset bit is no value
    m.poke("pv_grp", [88] * 4)
    m.event(0)
    assert m.sends == []
    m = Machine(src=(3, 3))                          # another source has a value, not this group's
    set_group(m, 1, 88)
    m.event(0)
    assert m.sends == [] and m.bytes_at("pv_grp", 4) == [0xFF, 88, 0xFF, 0xFF]
    m = Machine(src=(0, 0))                          # Off cabs are in no group
    m.poke("pv_grp", [0xFF, 88, 88, 88])
    m.poke("pv_gset", [0b11110])                     # and a stray bit 4 (no entry: never read)
    m.event(0)
    assert m.sends == []
    for v in (5, 0xFF):                              # out of range (only pv_over can hold it) is Off
        m = Machine()
        m.poke("pv_over", [v, v, 0, 0])
        m.poke("pv_cfg", [1])
        m.poke("pv_gset", [0b1111])
        m.event(0)
        assert m.sends == [], v
    m = Machine(src=(3, 3))                          # a record that is not a Powercab, or not present
    set_group(m, 3, 88)
    m.u.mem_write(P.DRV + 0x18 + 0x11, b"\x15")
    m.u.mem_write(P.DRV + 0x18 + 0x18 + 0x14, b"\0")
    m.event(0)
    assert m.sends == [] and m.bytes_at("pv_pres", 1) == [0]


def test_leave_forgets_known():
    m = Machine(src=(3, 3))
    m.event(0)
    m.pedal(2, 88 / 255)
    assert m.known() == [88, 88, 0xFF, 0xFF] and m.bytes_at("pv_pres", 1) == [0b11]
    m.set_cabs(((1, 1),))                            # cab 2 gone from the table
    m.event(0)
    assert m.sends == [] and m.known() == [88, 0xFF, 0xFF, 0xFF] and m.known()[1] == 0xFF
    assert m.bytes_at("pv_kset", 1) == [0b1] and m.bytes_at("pv_pres", 1) == [0b1]
    assert m.bytes_at("pv_grp", 4)[3] == 88 and m.bytes_at("pv_gset", 1) == [1 << 3], "the group keeps its value"
    m.set_cabs(((1, 1), (2, 1)))                     # it comes back: its volume is unknown, so it gets the value
    m.event(0)
    assert [s for s, _ in m.sends] == [write(2, 88)]

    for gone in ("count", "present", "product"):     # each way a record stops being a present Powercab
        m = Machine(src=(0, 0))
        m.poke("pv_known", [10, 255, 0xFF, 0xFF])
        m.poke("pv_kset", [0b11])
        m.event(0)
        assert m.known() == [10, 255, 0xFF, 0xFF], gone
        if gone == "count":
            m.set_cabs(((1, 1), (2, 1)), count=1)
        else:
            m.u.mem_write(P.DRV + 0x18 + 0x18 + (0x14 if gone == "present" else 0x11), b"\0")
        m.event(0)
        assert m.known() == [10, 0xFF, 0xFF, 0xFF] and m.bytes_at("pv_kset", 1) == [0b1], gone
    m = Machine(src=(0, 0), cabs=())                 # no cab at all: every volume forgotten, nothing sent
    m.poke("pv_known", [1, 2, 3, 4])
    m.poke("pv_kset", [0b1111])
    m.event(0)
    assert m.known() == [0xFF] * 4 and m.bytes_at("pv_kset", 1) == [0] and m.calls[-1] == ("unlock", 0)
    m = Machine(src=(0, 0), cabs=((3, 1), (4, 1)))   # positions 3 and 4 count too
    m.poke("pv_known", [1, 2, 3, 4])
    m.poke("pv_kset", [0b1111])
    m.event(0)
    assert m.known() == [0xFF, 0xFF, 3, 4] and m.bytes_at("pv_kset", 1) == [0b1100]
    assert m.bytes_at("pv_pres", 1) == [0b1100]
    m = Machine(src=(0, 0), cabs=((0, 1), (5, 1)))   # records at no chain position are not cabs
    m.event(0)
    assert m.bytes_at("pv_pres", 1) == [0]


def test_topology_sends_only_to_joined_cabs():
    """A topology event sends a source's value only to cabs that joined at it (present now, not at the previous one);
    cabs that stayed linked keep their volume, whatever the source's value."""
    stock = ("stock", EV, P.DRV, 0, 0)
    m = Machine(src=(3, 3), linked=True)
    set_group(m, 3, 88)                              # a value the cabs do not have (cab 1 at its own 50)
    m.poke("pv_known", [50, 0xFF, 0xFF, 0xFF])
    m.poke("pv_kset", [0b1])
    m.event(0)
    assert m.calls == [stock, ("lock", 1), ("unlock", 0)] and m.cnt() == [0] * 5
    m.set_cabs(((1, 1),))                            # cab 2 leaves: cab 1 is not sent anything
    m.event(0)
    assert m.sends == [] and m.known() == [50, 0xFF, 0xFF, 0xFF]
    m.set_cabs(((1, 1), (2, 1)))                     # it comes back: only cab 2 gets the value
    m.event(0)
    assert [s for s, _ in m.sends] == [write(2, 88)] and m.known() == [50, 88, 0xFF, 0xFF]
    m = Machine(src=(3, 1), cabs=((2, 1),), linked=True)   # a join next to a cab on another source
    m.poke("pv_grp", [0xFF, 30, 0xFF, 88])
    m.poke("pv_gset", [1 << 1 | 1 << 3])
    m.set_cabs(((2, 1), (1, 1)))
    m.event(0)
    assert [s for s, _ in m.sends] == [write(1, 88)]


def test_stale_group_value_not_sent():
    """The reproduced case: cab 1 on a source at 230, then set Off, its knob to 40, the source moved (no cab on it),
    cab 1 set back to the source: 230 never comes back. The source has no level until its next move."""
    for pedal in (1, 0):                             # EXP 2 and EXP 1
        src = pedal + 1
        m = Machine(src=(src, 0))
        m.event(0)
        assert m.sends == []
        m.pedal(pedal, 230 / 255)
        assert [s for s, _ in m.sends] == [write(1, 230)], src
        m.set_src((0, 0))                            # cab 1 Off
        m.event(1, report(1, 40))                    # its own knob to 40 (Off: recorded only)
        assert m.sends == []
        m.post(6, pedal, 0.1)                        # the source moves with no cab on it: its level is forgotten
        assert m.calls == [("lock", 1), ("unlock", 0)] and m.sends == []
        assert not m.bytes_at("pv_gset", 1)[0] >> src & 1
        m.ticks(m.hold + 1)
        m.set_src((src, 0))                          # cab 1 back on the source: nothing sent by that
        m.set_cabs(((1, 1),))                        # cab 2 unplugged
        m.event(0)
        assert m.sends == [] and m.known()[0] == 40, src
        m.event(1, report(1, 40))                    # cab 1's report: no level to send
        assert m.sends == [], src
        m.set_cabs(())                               # cab 1 leaves and joins again
        m.event(0)
        m.set_cabs(((1, 1),))
        m.event(0)
        assert m.sends == [], src
        m.pedal(pedal, 0.3)                          # the source's next move sets it
        assert [s for s, _ in m.sends] == [write(1, 77)], src

def test_report_before_listing_recorded_then_level_at_join():
    """A cab found by the link reports its knob before the first topology event that lists it: the report records
    its volume only (counted); at that event it joins and gets its source's level, and its reports after that get it
    back when they differ."""
    m = Machine(src=(2, 2), cabs=((1, 1),))
    m.event(0)
    m.pedal(1, 51 / 255)                             # EXP 2 level 51 on cab 1
    assert [s for s, _ in m.sends] == [write(1, 51)]
    m.set_cabs(((1, 1), (2, 1)))                     # cab 2 discovered, no event 0 yet
    m.event(1, report(2, 255))
    assert m.sends == [] and m.calls[-2:] == [("lock", 1), ("unlock", 0)] and m.pending() == 0
    assert m.known() == [51, 255, 0xFF, 0xFF] and m.bytes_at("pv_grp", 4)[2] == 51 and m.cnt()[0] == 1
    assert m.wait(2 * m.quiet) == [], "recorded only: no answer"
    m.event(0)                                       # it joins: the source's level wins, at once
    assert [s for s, _ in m.sends] == [write(2, 51)] and m.known()[:2] == [51, 51]
    m.event(1, report(2, 0))                         # its pair: one answer once it has been quiet
    m.event(1, report(2, 255))
    assert m.sends == [] and m.answer() == [write(2, 51)]

def sent_k(msg):
    """The k a write message carries (v = k / 255 as a float, 4+7+7+7+7 bits)."""
    v = msg[10:15]
    return round(struct.unpack("<f", struct.pack("<I", v[0] << 28 | v[1] << 21 | v[2] << 14 | v[3] << 7 | v[4]))[0]
                 * 255)


def test_power_on_then_cab_rejoin_every_order():
    """Floor power-on with both cabs on EXP 1, the app ready: the topology event and both cabs' 0-then-knob pairs come
    before any source has a level (nothing sent, nothing pending), then EXP 1 is swept (its first event only learns
    the range) and gets a level L; then cab 2 leaves and joins again, with cab 1's pair before or after each topology
    event (or none at the leave), cab 2's pair before the event that lists it (the link finds a cab first) or after,
    the driver table kept or compacted, cab 2 in the first record or the second. Two cab models: A, a cab plays its
    knob from the start of its pair and then the last write it gets; B, as A, but a cab also ignores every write from
    the start of its pair until `deaf` ticks (fewer than the quiet time) after its second report (its own link change).
    The steps come at once (model A) or a little more than the quiet time apart (both models; the link finds a cab
    about 2 s before the topology event lists it). Every present cab on EXP 1 ends at L, and gets at most one write
    per pair or join it saw."""
    quiet, deaf = 4, 2                               # scan ticks: the answers' quiet time; model B's deaf time
    knob = {1: 90, 2: 140}
    leave = (([(1, 1), (2, 0)], None), ([(1, 1)], None), ([(2, 0), (1, 1)], None), ([(2, 0), (1, 1)], 1))
    for (model, gap), boot_first, c1_leave, c1_join, c2_first, (ltab, lcount), join in itertools.product(
            (("A", 0), ("A", quiet + 2), ("B", quiet + 2)), (True, False), ("before", "after", None),
            ("before", "after"), (True, False), leave, ([(1, 1), (2, 1)], [(2, 1), (1, 1)])):
        case = (model, gap, boot_first, c1_leave, c1_join, c2_first, ltab, lcount, join)
        m = Machine(src=(1, 1), cabs=(), quiet=quiet)
        m.poke("pv_sset", [0])                       # power-on: no range seen yet
        vol, now, until = dict(knob), [0], {1: -1, 2: -1}
        writes, seen = {1: 0, 2: 0}, {1: 0, 2: 0}    # writes each cab got, pairs and joins it saw (rejoin phase)

        def got(sends):
            for w, _ in sends:
                writes[w[7]] += 1
                if model == "A" or now[0] > until[w[7]]:
                    vol[w[7]] = sent_k(w)

        def run(code, msg=b""):
            m.event(code, msg)
            got(m.sends)

        def wait(n):
            for _ in range(n):
                now[0] += 1
                m.tick()
                got(m.sends)

        def pair(a):
            vol[a], until[a] = knob[a], 1 << 30
            run(1, report(a, 0))
            wait(1)
            run(1, report(a, knob[a]))
            until[a], seen[a] = now[0] + deaf, seen[a] + 1

        def table(recs, count=None):
            m.set_cabs([(a, 1) for a, _ in recs], count=count)
            for i, (_, present) in enumerate(recs):
                m.u.mem_write(P.DRV + 0x18 + 0x18 * i + 0x14, bytes([present]))

        table([(1, 1), (2, 1)])
        for step in ((pair, 1), (pair, 2), (run, 0)) if boot_first else ((run, 0), (pair, 1), (pair, 2)):
            step[0](step[1])
            wait(gap)
        wait(2 * quiet)
        assert vol == knob and m.pending() == 0, case   # nothing sent before EXP 1 has a level
        m.set_pedal(0, 242, 750, 1, learned=False)
        for v in (0.0, 0.4):
            m.pedal(0, v)
            got(m.sends)
        level = 102
        assert vol == {1: level, 2: level}, case
        writes = {1: 0, 2: 0}
        table(ltab, lcount)                          # cab 2 leaves
        steps = ([(pair, 1)] if c1_leave == "before" else []) + [(run, 0)] + \
            ([(pair, 1)] if c1_leave == "after" else [])
        for f, a in steps:
            f(a)
            wait(gap)
        table(join)                                  # cab 2 found again, at its own knob
        vol[2] = knob[2]
        seen[2] += 1                                 # the topology event that lists it (a join send)
        steps = ([(pair, 2)] if c2_first else []) + ([(pair, 1)] if c1_join == "before" else []) + [(run, 0)] + \
            ([(pair, 1)] if c1_join == "after" else []) + ([] if c2_first else [(pair, 2)])
        for f, a in steps:
            f(a)
            wait(gap)
        wait(2 * quiet + deaf)
        assert vol == {1: level, 2: level} and m.pending() == 0, (case, vol)
        assert all(writes[a] <= seen[a] for a in (1, 2)), (case, writes, seen)


def test_burst_answered_once_after_quiet():
    """A cab's knob turned back and forth fast (E8): a burst of differing reports, each within the quiet time of the
    one before, gets no answer during the burst and exactly one once the cab has been quiet for the quiet time
    (QUIET_TICKS scan ticks after its last report), at the source's level as it is then (Max Volume scaling at the
    move, then the vmax cap at the send)."""
    assert P.QUIET_TICKS == 20 and P.build()[0][P.build()[1]["pv_quiet"]] == 20, "about 0.2 s of 10 ms ticks"
    for n in (2, 5, 60):
        m = Machine(src=(2, 2), linked=True)
        m.pedal(1, 38 / 255)
        before = m.cnt()
        for i in range(n):
            if i:
                assert m.wait(1 + i % (m.quiet - 1)) == [], i   # 1 .. quiet - 1 ticks apart: still in the burst
            m.event(1, report(2, 60 + (i % 7) * 10))
            assert m.sends == [] and m.pending() == 0b10, i
        assert m.answer() == [write(2, 38)], n       # the quiet-th tick after the last report
        assert m.wait(3 * m.quiet) == [] and m.pending() == 0
        assert m.cnt() == [before[0] + n, before[1], before[2] + 1, before[3], before[4]], (n, m.cnt())
        assert m.known()[:2] == [38, 38]
    m = Machine(src=(2, 2), linked=True)             # the cap as it is when the answer goes out
    m.pedal(1, 200 / 255)
    m.event(1, report(2, 10))
    m.poke("pv_vmax", [30])
    assert m.answer() == [write(2, 30)]
    m = Machine(src=(1, 1), max_idx=4, linked=True)  # the level is the scaled one
    m.pedal(0, 1.0)
    m.event(1, report(1, 255))
    assert m.answer() == [write(1, 128)]
    m = Machine(src=(2, 2), linked=True, quiet=1)    # the build's quiet time: 1 tick
    m.pedal(1, 38 / 255)
    m.event(1, report(1, 99))
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 38)]


def test_answers_per_cab():
    """Each cab has its own quiet time: one cab's reports neither delay nor bring forward another cab's answer, and a
    report never makes another cab's answer go out."""
    m = Machine(src=(2, 3), linked=True)
    m.poke("pv_grp", [0xFF, 0xFF, 38, 60])
    m.poke("pv_gset", [1 << 2 | 1 << 3])
    log = []
    m.event(1, report(1, 100))                       # cab 1: one report, before tick 1
    cab2 = [t for t in range(5, 2 * m.quiet + 6, 2)]  # cab 2: a report every other tick, long past cab 1's quiet time
    for t in range(1, 4 * m.quiet):
        if t in cab2:
            m.event(1, report(2, 100 + t))
            assert m.sends == []
        m.tick()
        log += [(t, s) for s, _ in m.sends]
    assert log == [(m.quiet, write(1, 38)), (cab2[-1] + m.quiet - 1, write(2, 60))], log
    m = Machine(src=(2, 2), linked=True)             # both due at the same tick: one tick sends both
    m.pedal(1, 38 / 255)
    m.event(1, report(2, 1))
    m.event(1, report(1, 2))
    assert m.pending() == 0b11 and m.answer() == [write(1, 38), write(2, 38)]
    m = Machine(src=(1, 1), cabs=((1, 1), (2, 1), (3, 1), (4, 1)), keys=KEYS + KEYS, linked=True)
    m.set_src((1, 1, 1, 1))                          # four positions, each its own answer
    m.pedal(0, 0.2)
    for a in (4, 2):
        m.event(1, report(a, 200))
    assert m.answer() == [write(2, 51), write(4, 51)]


def test_source_move_during_quiet_time():
    """Source moves are as before (sent at once to every cab on the source, a cab with an answer pending too). The
    pending answer then goes out at its time with the source's new level, or is left out when the cab is known to
    be there already. Held EXP 2 / 3 values go out before the answers of the same tick."""
    m = Machine(src=(2, 2), linked=True)
    m.pedal(1, 38 / 255)
    m.event(1, report(2, 120))                       # cab 2's knob: its answer pending
    assert m.wait(3) == []
    m.pedal(1, 77 / 255)                             # EXP 2 moves: both cabs get it now
    assert [s for s, _ in m.sends] == [write(1, 77), write(2, 77)] and m.pending() == 0b10
    dedup = m.cnt()[3]
    assert m.wait(m.quiet) == [] and m.pending() == 0 and m.cnt()[3] == dedup + 1, "already there: left out"
    m.event(1, report(2, 120))                       # a report after the move: the new level
    m.pedal(1, 90 / 255)
    m.event(1, report(2, 121))
    assert m.answer() == [write(2, 90)]
    m = Machine(src=(1, 1), linked=True)             # EXP 1 during the quiet time
    m.pedal(0, 0.2)
    m.event(1, report(1, 200))
    m.pedal(0, 0.4)
    assert [s for s, _ in m.sends] == [write(1, 102), write(2, 102)]
    m.event(1, report(1, 201))
    assert m.answer() == [write(1, 102)]
    m = Machine(src=(3, 3), linked=True)             # an answer due at the tick a held value goes out: one write
    m.pedal(2, 38 / 255)
    m.event(1, report(1, 200))
    assert m.wait(m.quiet - m.hold) == []
    m.post(6, 2, 70 / 255)
    m.ticks(m.hold - 1)
    m.tick()
    assert [s for s, _ in m.sends] == [write(1, 70), write(2, 70)] and m.pending() == 0


def test_off_cabs_never_answered():
    """A cab whose source is Off (or out of range, or a source with no level) never gets an answer: its reports arm
    nothing. An answer whose cab turns Off, whose source loses its level, or whose cab leaves before it is due is
    dropped; so is every pending answer when the feature is turned off (pv_cfg bit 1, or pv_fini)."""
    m = Machine(src=(0, 2), linked=True)
    m.pedal(1, 38 / 255)
    for i in range(30):                              # cab 1 (Off) twiddled: nothing, ever
        m.event(1, report(1, i * 8))
        assert m.pending() == 0 and m.wait(1) == []
    assert m.wait(3 * m.quiet) == [] and m.known()[0] == 29 * 8
    m = Machine(src=(2, 2), linked=True)             # turned Off while pending: dropped at its time, not re-armed
    m.pedal(1, 38 / 255)
    m.event(1, report(1, 200))
    m.set_src((0, 2))
    assert m.wait(3 * m.quiet) == [] and m.pending() == 0
    m = Machine(src=(1, 1), linked=True)             # the source's level forgotten while pending (moved with no
    m.pedal(0, 0.2)                                  # cab on it): dropped
    m.event(1, report(2, 200))
    m.set_src((0, 0))
    m.unused(6, 0, 0.3)
    m.set_src((1, 1))
    assert m.wait(3 * m.quiet) == [] and m.pending() == 0
    m = Machine(src=(2, 2), linked=True)             # cab 2 leaves while pending: dropped at the topology event
    m.pedal(1, 38 / 255)
    m.event(1, report(2, 200))
    m.set_cabs(((1, 1),))
    m.event(0)
    assert m.pending() == 0 and m.wait(3 * m.quiet) == []
    m.set_cabs(((1, 1), (2, 1)))                     # and when it joins again it gets the join send only
    m.event(0)
    assert [s for s, _ in m.sends] == [write(2, 38)] and m.wait(3 * m.quiet) == []
    m = Machine(src=(2, 2), linked=True)             # a record gone from the table (no topology event yet): dropped
    m.pedal(1, 38 / 255)
    m.event(1, report(2, 200))
    m.u.mem_write(P.DRV + 0x18 + 0x18 + 0x14, b"\0")
    assert m.wait(3 * m.quiet) == [] and m.pending() == 0
    m = Machine(src=(2, 2), linked=True)             # the feature off: the next scan tick drops what is pending
    m.pedal(1, 38 / 255)
    m.event(1, report(1, 200))
    m.poke("pv_cfg", [2])
    m.tick()
    assert m.calls == [] and m.pending() == 0
    m.poke("pv_cfg", [0])
    assert m.wait(3 * m.quiet) == []
    m = Machine(src=(2, 2), linked=True)             # pv_fini drops what is pending, under the store mutex
    m.pedal(1, 38 / 255)
    m.event(1, report(1, 200))
    m.run("pv_fini", ())
    assert m.pending() == 0 and ("lock", 1) in m.calls
    m.event(0)
    assert m.wait(3 * m.quiet) == []


def test_answer_clock():
    """The answers' clock (pv_now, 8 bits) counts the scan task's ticks only, and only while something is pending or
    held (otherwise pv_tick returns at once); an answer is due the quiet-th tick after the report across a wrap."""
    m = Machine(src=(2, 2), linked=True)
    m.pedal(1, 38 / 255)
    now = m.bytes_at("pv_now", 1)[0]
    assert m.wait(10) == [] and m.bytes_at("pv_now", 1)[0] == now, "nothing pending: the clock stands"
    m.event(1, report(1, 200))
    m.set_task(4, entry=0x10009AE5)                  # another task's class-3 post (the init post): not a tick
    for _ in range(3 * m.quiet):
        m.tick()
        assert m.calls == [] and m.sends == []
    assert m.bytes_at("pv_now", 1)[0] == now and m.pending() == 0b1
    m.set_task(SCAN)
    assert m.answer() == [write(1, 38)]
    for start in (250, 255, 128 - 10, 0):
        m = Machine(src=(2, 2), linked=True)
        m.pedal(1, 38 / 255)
        m.poke("pv_now", [start])
        m.event(1, report(1, 200))
        assert m.bytes_at("pv_due", 1)[0] == (start + m.quiet) & 0xFF
        assert m.answer() == [write(1, 38)], start
    m = Machine(src=(2, 2), linked=True, quiet=127)  # the longest quiet time the build takes
    m.pedal(1, 38 / 255)
    m.event(1, report(1, 200))
    assert m.answer() == [write(1, 38)]
    for bad in (0, 128, 255):
        try:
            P.build(quiet_ticks=bad)
        except AssertionError:
            continue
        raise AssertionError(f"quiet_ticks={bad} accepted")


def test_calibration_span_per_pedal():
    """Each EXP input has its own travel threshold (pv_cal, three halfwords): build takes one for all or three."""
    code, syms = P.build()
    assert struct.unpack_from("<3H", code, syms["pv_cal"]) == (P.CAL_SPAN,) * 3
    code, syms = P.build(cal_span=420)
    assert struct.unpack_from("<3H", code, syms["pv_cal"]) == (420, 420, 420)
    code, syms = P.build(cal_span=(300, 400, 500))
    assert struct.unpack_from("<3H", code, syms["pv_cal"]) == (300, 400, 500)
    for bad in ((300, 400), (0, 400, 500), (300, 400, 0x10000), 0, -1):
        try:
            P.build(cal_span=bad)
        except AssertionError:
            continue
        raise AssertionError(f"cal_span={bad} accepted")
    for p, src, span in ((0, (1, 1), 300), (1, (2, 2), 400), (2, (3, 3), 500)):
        m = Machine(src=src, cal_span=(300, 400, 500))
        lo = 242 if p == 0 else 200
        m.set_pedal(p, lo, lo + span - 1, 1)
        m.gated(6, p)
        m.set_pedal(p, lo, lo + span, 1)
        m.pedal(p, 0.5)
        assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)], p
    m = Machine(src=(1, 1), cal_span=(300, 400, 500))   # the treadle's 300 is its own: EXP 2 / 3's do not apply
    m.set_pedal(0, 450, 750, 1)
    m.pedal(0, 0.5)
    assert len(m.sends) == 2


def test_failed_gate_forgets_snapshot():
    """A pedal turned away by the jack or travel test forgets its range snapshot, so after a re-plug its first event
    only takes the snapshot again, even if the range happens to match the old one."""
    for lo, hi, plugged in ((200, 900, 0), (200, 549, 1), (950, 200, 1)):
        m = Machine(src=(3, 3))
        assert m.snap(2)[0] == 1
        m.set_pedal(2, lo, hi, plugged, learned=False)
        m.gated(6, 2)
        assert m.snap(2)[0] == 0, (lo, hi, plugged)
        m.set_pedal(2, 200, 900, 1, learned=False)   # plugged again, the same range as before
        m.gated(6, 2)
        assert m.snap(2) == (1, 200, 900) and m.base(2) == 0, "and it has to be picked up again"
        m.gated(6, 2)
        m.pedal(2, 0.05)
        m.pedal(2, 0.5)
        assert [s for s, _ in m.sends] == [write(1, 128), write(2, 128)]
    m = Machine(src=(3, 3))                          # at the hold's last tick too
    m.post(6, 2, 0.5)
    m.set_pedal(2, 200, 900, 0, learned=False)
    m.ticks(m.hold - 1)
    m.tick()
    assert m.calls == [] and m.snap(2)[0] == 0 and m.cnt()[4] == 1


def test_symbols_listed():
    """Every pv_ label in the assembled source is either exported (SYMBOLS, in the map) or internal (INTERNAL), so a
    new label cannot slip out of the map unnoticed. Needs zig; skipped without it (as the committed-binary check)."""
    try:
        import ziglang  # noqa: F401
    except ImportError:
        print("test_symbols_listed: skipped (ziglang not installed)")
        return
    labels = P.labels()
    assert not set(P.SYMBOLS) & set(P.INTERNAL)
    assert labels == set(P.SYMBOLS) | set(P.INTERNAL), sorted(labels ^ (set(P.SYMBOLS) | set(P.INTERNAL)))
    assert set(P.load()[1]) == set(P.SYMBOLS)


def test_build():
    code, syms = P.build(cal_span=420)
    assert struct.unpack_from("<4H", code, syms["pv_ids"]) == (CAB1, CAB2, 0, 0)
    assert struct.unpack_from("<3H", code, syms["pv_cal"]) == (420, 420, 420)
    assert code[syms["pv_vmax"]] == 255 and code[syms["pv_cfg"]] == 0
    assert list(code[syms["pv_known"]:syms["pv_known"] + 4]) == [0xFF] * 4
    assert list(code[syms["pv_grp"]:syms["pv_grp"] + 4]) == [0xFF] * 4 and syms["pv_grp"] % 4 == 0
    assert code[syms["pv_cnt"]:syms["pv_cnt"] + 20] == bytes(20)
    assert code[syms["pv_kset"]] == 0 and code[syms["pv_gset"]] == 0
    assert code[syms["pv_pres"]] == 0
    assert code[syms["pv_hset"]] == 0 and code[syms["pv_hold"]:syms["pv_hold"] + 6] == bytes(6)
    assert code[syms["pv_sset"]] == 0 and code[syms["pv_snap"]:syms["pv_snap"] + 24] == bytes(24)
    assert syms["pv_snap"] % 4 == 0 and syms["pv_cal"] % 2 == 0
    raw, rsyms = P.load()                            # the module as assembled is safe to load without build()
    assert list(raw[rsyms["pv_holdn"]:rsyms["pv_holdn"] + 3]) == [P.EXP1_TICKS, P.HOLD_TICKS, P.HOLD_TICKS], "as assembled"
    assert raw[rsyms["pv_low"]] == P.LOW_K == code[syms["pv_low"]]
    assert code[syms["pv_base"]:syms["pv_base"] + 12] == bytes(12) and syms["pv_base"] % 4 == 0
    assert struct.unpack_from("<3H", raw, rsyms["pv_cal"]) == (P.CAL_SPAN,) * 3
    assert list(P.build(hold_ticks=7, exp1_ticks=9)[0][syms["pv_holdn"]:syms["pv_holdn"] + 3]) == [9, 7, 7]
    assert raw[rsyms["pv_quiet"]] == P.QUIET_TICKS == code[syms["pv_quiet"]], "the assembled default: QUIET_TICKS"
    assert P.build(quiet_ticks=5)[0][syms["pv_quiet"]] == 5
    assert code[syms["pv_aset"]] == 0 and code[syms["pv_now"]] == 0
    assert code[syms["pv_due"]:syms["pv_due"] + 4] == bytes(4)
    assert P.build()[0][syms["pv_cal"]:syms["pv_cal"] + 6] == struct.pack("<3H", 350, 350, 350)
    for bad in ((), KEYS + KEYS + KEYS[:1], (KEYS[0], MAX)):
        try:
            P.build(bad)
        except AssertionError:
            continue
        raise AssertionError(f"build({bad}) accepted")
    assert code[syms["pv_reg"]] == 0
    assert code[syms["pv_lexp"] + 0x10] == 6 and "pv_lpot" not in syms and "pv_pot" not in syms
    assert code[syms["pv_ltick"] + 0x10] == 3
    assert set(syms) == set(P.SYMBOLS), "every exported symbol is in the map"
    for fn in ("pv_cb", "pv_send", "pv_exp", "pv_tick", "pv_init", "pv_fini"):
        assert syms[fn] % 2 == 0, fn
    for rec in ("pv_lexp", "pv_ltick"):
        assert syms[rec] % 4 == 0, rec


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
print("powercab_vol: report path (length rule, known volume, de-dup, vmax), "
      "k/255 encode and round decode, stock chained with its result, EXP listeners (scan task, "
      "ready, jack, calibration gates; EXP 2 / 3 held for the build's ticks, an unplug transient "
      "dropped, pv_fini drops held values; nothing sent while the learned range grows or before the pedal is picked up; "
      "EXP 1 limited to one send per EXP1_TICKS ticks; Max Volume scaling), "
      "settings and the image patch, "
      "listeners registered once with no lock held, topology "
      "(a joined cab gets its source's level, leave forgets), the Floor in charge (a report off the level gets the "
      "level back once the cab has been quiet, one answer per burst, per cab, never forwarded; no level before a "
      "source's first move), symbol lists: OK")
