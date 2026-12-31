"""NAM A2 Full's engine block: when the route block (fullnam_route.WRAP) and the lock (fullnam_lock.WRAP2) place it. The real
modules, assembled at a release build's places, in Unicorn; the core's functions are stubs and the core's block records a table.
Needs no firmware. A notice reaches them after the edit it tells of, so the records can be ahead of the notices."""
import collections
import os
import struct
import sys

import pytest

pytest.importorskip("unicorn")
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_SP)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "helix-floor", "floor"))
import fullnam_lock as L  # noqa: E402
import fullnam_route as FR  # noqa: E402

FULL, ENG = 383, 517
ROUTE, OWN, PRE = 0x10011ea4, 0x10011ea0, 0x10011ae8
ra = FR.build(ROUTE, FULL, True, ENG, OWN, release=True)
rc = ra.assemble()
FR.check(ra, rc)
LOCK = ROUTE + len(rc)
la = L.build(LOCK, *[ra.labels[k] if k != "pre" else PRE for k in ("wrap", "pre", "shadow", "st_add", "st_del", "st_ins", "st_rin")],
             nam_pid=FULL, engine_pid=ENG, own=OWN, hold=True, release=True)
lc = la.assemble()
L.check(la, lc)

OTHER = 100
ADD, CHG, CLR, APPLIED, CLEARED, MOVED = 0x2F05, 0x0A05, 0x0E05, 0x0402, 0x0301, 0x0D05
F = dict(L.FN, set_in=FR.FN_ST["set_in"], cont=FR.CONT)
AT = {v & ~1: k for k, v in F.items()}
RET, SP, NOTE = 0x20001000, 0x200F0000, 0x20002000
block = lambda pos: (pos - 1 if pos < 9 else pos - 3) if pos < 20 else 16 + (pos - 21 if pos < 29 else pos - 23)


class Rig:
    def __init__(self):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)): u.mem_map(b, s)
        u.mem_write(ROUTE, rc); u.mem_write(LOCK, lc)
        for k, v in F.items(): u.mem_write(v & ~1, b"\x70\x47")
        u.mem_write(FR.CONT, bytes.fromhex("15b0f0bd"))          # add sp, #0x54; pop {r4-r7, pc}
        for b in range(32): self.rec(b, -1)
        self.w(FR.CORE + FR.STATE_OFF, 2, 1)
        self.w(ra.labels["shadow"], FR.SHADOW_TAG << 16 | 0xFF)
        self.models, self.q, self.calls, self.held = {}, collections.deque(), [], 0
        self.ready, self.refuse, self.lr, self.fanout = 1, 0, RET | 1, 0
        for v in AT: u.hook_add(UC_HOOK_CODE, self.stub, begin=v, end=v)

    def w(self, a, v, n=4): self.u.mem_write(a, (v & (1 << 8 * n) - 1).to_bytes(n, "little"))
    def rd(self, a, n=4): return int.from_bytes(self.u.mem_read(a, n), "little")
    def rec(self, b, pid): self.w(FR.REC0 + b * FR.REC_SIZE + FR.REC_PID, pid)
    def pid(self, b): return self.rd(FR.REC0 + b * FR.REC_SIZE + FR.REC_PID)

    def stub(self, u, addr, size, _):
        n, r = AT[addr], [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if n == "cont": self.fanout += 1; return
        ans = 0
        if n == "ready": ans = self.ready
        elif n == "lock": self.held += 1
        elif n == "unlock": self.held -= 1
        elif n == "set_model":
            pid = struct.unpack("<xIi", u.mem_read(r[2], 9))[0]
            assert self.held and self.rd(OWN) == 1 and (r[1], pid) == (21, ENG)
            ans = self.refuse
            self.calls.append("insert" + (f" refused {ans}" if ans else ""))
            if not ans:
                self.rec(16, pid); self.models[21] = 1; self.q.append((ADD, 21, 0))
        elif n == "clear":
            self.calls.append(f"clear {r[1]}"); old = self.pid(block(r[1]))
            self.rec(block(r[1]), -1); self.q.append((CLR, r[1], old))
        elif n == "get_param": u.mem_write(r[3], struct.pack("<BI", 2, self.models.get(r[1], 1)))
        elif n == "set_param":
            self.models[r[1]] = struct.unpack("<xI", u.mem_read(r[3], 5))[0]; self.q.append((0x1406, r[1], 0))
        elif n == "set_in": self.w(FR.IN2A, r[2], 1)
        elif n == "set_out": self.w(FR.OUT1A, r[2], 1)
        u.reg_write(UC_ARM_REG_R0, ans & 0xFFFFFFFF)

    def notice(self, code, pos=0, old=0):
        u = self.u
        u.mem_write(NOTE, struct.pack("<IIIIi", 0, code, pos, 0, old))
        u.reg_write(UC_ARM_REG_SP, SP); u.reg_write(UC_ARM_REG_R0, NOTE); u.reg_write(UC_ARM_REG_LR, self.lr)
        end = self.lr & ~1
        u.emu_start(la.labels["wrap2"] | 1, end, count=20000)
        assert u.reg_read(UC_ARM_REG_PC) == end and u.reg_read(UC_ARM_REG_SP) == SP and self.held == 0

    def drain(self):
        n = 0
        while self.q:
            self.notice(*self.q.popleft()); n += 1; assert n < 50

    def put(self, pos, pid): self.rec(block(pos), pid); self.models[pos] = 1



def with_full(before=0xFF):
    """The records already hold a new Full at position 1; the route block last saw one at `before` (0xff: none)."""
    r = Rig()
    r.put(1, FULL)
    r.w(ra.labels["shadow"], FR.SHADOW_TAG << 16 | before)
    return r


def placed(r):
    r.drain()
    return r.pid(16) == ENG and r.calls.count("insert") == 1


def shadow(r): return r.rd(ra.labels["shadow"])


@pytest.mark.parametrize("own", [ADD, CHG])
@pytest.mark.parametrize("late", [
    [], [(CLR, 1, OTHER)], [(CLR, 2, OTHER)], [(CLR, 1, FULL)], [(CLR, 25, OTHER)], [(CLEARED, 0, 0)], [(APPLIED, 0, 0)],
    [(MOVED, 2, 0)], [(CLR, n, OTHER) for n in range(1, 9)]],
    ids=["none", "same place", "another place", "an old Full", "path 2", "all cleared", "applied", "move", "eight"])
def test_placed_whatever_was_told_late(late, own):
    r = with_full()
    for n in late:
        r.notice(*n)
    r.notice(own, 1)
    assert placed(r)
    assert shadow(r) == FR.SHADOW_TAG << 16 | 1                     # ours, not adopted
    r.notice(CHG, 1)                                                 # the edit's second notice: nothing more
    assert placed(r) and shadow(r) == FR.SHADOW_TAG << 16 | 1


@pytest.mark.parametrize("on, off", [
    (lambda r: r.w(FR.CORE + FR.STATE_OFF, 1, 1), lambda r: r.w(FR.CORE + FR.STATE_OFF, 2, 1)),
    (lambda r: r.w(FR.BUSY, 1, 1), lambda r: r.w(FR.BUSY, 0, 1)),
    (lambda r: setattr(r, "refuse", -0x133), lambda r: setattr(r, "refuse", 0))], ids=["state", "busy", "refused"])
def test_placed_by_the_next_notice_after_a_busy_core(on, off):
    r = with_full()
    on(r)
    r.notice(ADD, 1)
    r.drain()
    assert r.pid(16) != ENG
    off(r)
    r.notice(CHG, 1)
    assert placed(r)


@pytest.mark.parametrize("model", [3, 4])
def test_our_own_engine_is_never_adopted(model):
    """Model 3: the engine on standby while a capture is changed."""
    r = with_full(before=1)
    r.put(21, ENG)
    r.models[21] = model
    r.notice(CHG, 1)
    r.drain()
    assert r.calls == [] and r.models[21] == model and shadow(r) == FR.SHADOW_TAG << 16 | 1


def test_an_engine_found_on_standby_is_adopted():
    r = with_full()
    r.put(21, ENG)
    r.models[21] = 3
    r.notice(ADD, 1)
    r.drain()
    assert r.calls == [] and r.models[21] == 4 and shadow(r) == FR.SHADOW_TAG << 16 | 3 << 8 | 1


def nothing(r, *notices):
    for n in notices:
        r.notice(*n)
    r.drain()
    assert r.calls == []


@pytest.mark.parametrize("before", [0xFF, 1])
def test_never_placed(before):
    r = with_full(before)
    r.put(25, OTHER)
    nothing(r, (ADD, 1), (CHG, 1))                                   # a block of the user's on path 2
    r = with_full(before)
    r.w(FR.SPILL, 1, 1)
    nothing(r, (ADD, 1), (CHG, 1))                                   # Preset Spillover
    nothing(with_full(before), (ADD, 2), (CHG, 3), (CLR, 2, OTHER), (MOVED, 1), (APPLIED,), (CLEARED,))   # another block's
    r = with_full(before)
    r.lr = FR.PRESET_RET
    nothing(r, (ADD, 1), (CHG, 1))                                   # a preset load's events: a stored Full stays as stored


def test_a_delete_after_a_late_placing_takes_the_engine_away():
    r = with_full()
    r.notice(CLR, 2, OTHER)
    r.notice(ADD, 1)
    assert placed(r)
    r.rec(0, -1)
    r.notice(CLR, 1, FULL)
    r.drain()
    assert "clear 21" in r.calls and r.pid(16) != ENG


# ---- the watch's own notice (nam_afb.py): the Full's block notices were lost, the engine is asked for by code 0x4E46
HEAL = L.CODE_HEAL


def lost(last=0):
    """A Full at position 1 whose notices were lost; LAST as an earlier block edit left it (0xff: none since a load)."""
    r = with_full()
    r.w(la.labels["last"], last)
    return r


def heal(r, pos=1):
    fan, sh = r.fanout, shadow(r)
    r.notice(HEAL, pos)
    assert r.fanout == fan and r.u.reg_read(UC_ARM_REG_R0) == 0     # stock and the route block never see it
    return sh


def test_the_watchs_notice_places_the_engine():
    r, usual = lost(), with_full()
    for x in (r, usual):
        x.w(FR.IN2A, 5, 1)
    heal(r)
    usual.notice(ADD, 1)
    assert r.calls == usual.calls == ["insert"] and r.pid(16) == ENG and r.models == usual.models and r.rd(OWN) == 0
    for at, n in ((FR.IN2A, 1), (FR.OUT1A, 1), (ra.labels["mem2a"], 8)):         # the paths and their memory as the route block's insert
        assert r.rd(at, n) == usual.rd(at, n), hex(at)
    assert r.rd(FR.IN2A, 1) != 5
    heal(r)                                                          # a second one waiting: the engine stands
    assert r.calls == ["insert"]
    assert placed(r) and r.rd(la.labels["last"]) == 1                # its own block notice draws path 2 as locked
    heal(r)
    assert placed(r)
    r.rec(0, -1)
    r.notice(CLR, 1, FULL)                                           # the Full deleted: the engine goes as ever
    r.drain()
    assert "clear 21" in r.calls and r.pid(16) != ENG


NO_HEAL = dict(
    spillover=lambda r: r.w(FR.SPILL, 1, 1), unlocked=lambda r: r.w(la.labels["unlock"], 1), busy=lambda r: r.w(FR.BUSY, 1, 1),
    state=lambda r: r.w(FR.CORE + FR.STATE_OFF, 1, 1), loaded=lambda r: r.w(la.labels["last"], 0xFF),
    locked=lambda r: r.w(la.labels["last"], 1), own_block=lambda r: r.put(25, OTHER), engine=lambda r: r.put(21, ENG),
    no_full=lambda r: r.rec(0, -1), not_ready=lambda r: setattr(r, "ready", 0))


@pytest.mark.parametrize("why", NO_HEAL)
def test_the_watchs_notice_does_nothing(why):
    r = lost()
    NO_HEAL[why](r)
    before = bytes(r.u.mem_read(0x28000000, 0x2000000))
    heal(r)
    assert r.calls == [] and not r.q and bytes(r.u.mem_read(0x28000000, 0x2000000)) == before


def test_a_refused_heal_is_tried_again():
    r = lost()
    r.refuse = -0x133
    heal(r)
    assert r.calls == ["insert refused -307"] and r.rd(OWN) == 0
    r.refuse, r.calls = 0, []
    heal(r)
    assert r.calls == ["insert"]


def test_other_notices_still_reach_the_fan_out():
    r = lost()
    for k, n in enumerate([(ADD, 5), (0x1406, 3, 1), (0x1808, 1), (APPLIED,), (HEAL + 1, 1), (HEAL ^ 0x100, 1)], 1):
        r.notice(*n)
        assert r.fanout == k
    assert HEAL & 0xFF not in range(1, 0xF) and HEAL >> 8 > 0x2F and HEAL != 0xD3C8     # no stock kind, no stock code


def test_only_the_module_with_hold_knows_the_code():
    k = dict(nam_pid=FULL, engine_pid=ENG, own=OWN)
    args = [ra.labels[x] if x != "pre" else PRE for x in ("wrap", "pre", "shadow", "st_add", "st_del", "st_ins", "st_rin")]
    assert "k_heal" not in (lambda a: (a.assemble(), a.labels)[1])(L.build(LOCK, *args, **k))


def last(r): return r.rd(la.labels["last"])


def test_when_a_block_edit_opens_the_watch():
    """LAST by real notices. After a load it stays 0xff while no Full is on path 1 (WRAP2's fast exit writes nothing); a
    block notice handled with the Full in the records makes it 0, and the watch may post from then on."""
    r = with_full()
    r.rec(0, -1)
    r.notice(APPLIED)
    r.put(3, OTHER)
    r.notice(ADD, 3)
    assert last(r) == 0xFF and r.calls == []
    r.put(1, FULL)                                                   # its own notices are lost
    heal(r)
    assert last(r) == 0xFF and r.calls == []
    r.notice(CHG, 3)                                                 # any other block's
    assert last(r) == 0 and r.calls == []
    heal(r)
    assert placed(r) and last(r) == 1
    r.notice(APPLIED)
    assert last(r) == 0xFF
