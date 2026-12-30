"""metro_mode (metronome mode, part 2 of the M4 module) in the emulator (cortex-m4) on a Look A + NAM Full image
(metro_emu: MNLFI after its own reset code, the module in the tables' hole, Look A's run-time post literal), with
Metronome On (the module installed by its own tick). Crash and hang guards:
- events go through the real post: trampoline -> Look A's post -> mm_filter -> the image's old target -> the stock post
  and its listener lists; ours are swallowed, the rest arrive unchanged; mode off, other switches change nothing in
  memory against the same chain with Metronome Off;
- the 0x280b6238 hook: mode off, the same writes as stock; mode on, it returns at once;
- strips and rings through the real setters (records at 0x28174a38 / 0x281751c0); exit through stock's Looper pair;
- BPM keys through the tap's real setter sequence (only the core tempo reader is replaced: it needs a running core);
- start and stop by metro_core's tick (the switch and START/STOP only ask)."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2  # noqa: E402

import metro_emu as E  # noqa: E402
import metro_mode as M  # noqa: E402

STOCK, MNLFI = E.STOCK, E.MNLFI
MK = 4
CTL = E.CTL
RET, SP, SCRATCH, EV = E.RET, E.SP, E.SCRATCH, E.EV
GV_TABLE, EXT_FLAG = 0x284E80AC, 0x2818A32C
CUR_OVERLAY, FSP_NODE, TUNER_NODE = E.CUR_OVERLAY, E.FSP_NODE, E.TUNER_NODE
STRIPS, RINGS = E.STRIPS, E.RINGS
REGIONS = E.REGIONS
Floor = E.Floor
seed_strips = E.seed_strips
TEXT_SET, LINE_SET, RGB_SET, RMODE_SET = E.TEXT_SET, E.LINE_SET, E.RGB_SET, E.RMODE_SET


def installed(path=None, look_a=True):
    f = E.Floor(path, look_a)
    f.on(MK)
    return f, None


def D_(f):
    return f.syms["mm_data"]


def click(f, on):
    """The click on or off as START/STOP asks (mm_data's run; START/STOP itself: test_start_stop_press_and_hold). A
    tap on MK is stock's (test_metro_fs.py)."""
    f.put(D_(f) + M.OFF["run"], on)


def go(f):
    """One tick (metro_core starts or stops the click), then the engine's on."""
    f.tick()
    return f.get(CTL)


need_mnlfi = pytest.mark.skipif(not MNLFI, reason="set METRO_IMAGE_HXF to a Look A + NAM Full image (MNLFI, METRONOME=0)")
need_stock = pytest.mark.skipif(not STOCK, reason="set HX_FLOOR_HXF to the stock 3.80 .hxf")


def test_hook_bytes():
    assert M.hook({"mm_fsp": 0x10017000}) == bytes.fromhex("dff800f0") + struct.pack("<I", 0x10017001)


@need_mnlfi
def test_chain_mode_off():
    f, fk = installed(MNLFI)
    assert f.get(M.POST_LIT) == f.syms["mm_filter"] | 1
    assert f.data()["next"] == E.LOOK_POST
    assert f.post(3, 0) == [(3, 0, 0)]                             # the tick passes
    assert f.press(0) == [(1, 0x20, 1), (1, 0x20, 2), (1, 0x20, 3)]
    assert f.post(1, 0x14) == [(1, 0x14, 0)]                       # another switch's touch passes
    assert f.post(1, 0x2b, 1) == [(1, 0x2b, 1)] and f.post(1, 2, 1) == [(1, 2, 1)]
    assert f.press(MK) == [(1, 0x24, 1), (1, 0x24, 2), (1, 0x24, 3)] and go(f) == 0   # a tap: stock's (replayed)
    assert f.post(1, 0x14 + MK, 1) == [(1, 0x18, 1)] and f.post(1, 0x14 + MK, 2) == [(1, 0x18, 2)]  # its touch: stock's
    f.put(TUNER_NODE, 1)                                           # the tuner shown: all stock
    assert len(f.press(MK)) == 3 and f.get(CTL) == 0
    f.put(TUNER_NODE, 0)
    f.put(CUR_OVERLAY, 0x28175500)                                 # another overlay: all stock
    assert len(f.press(MK)) == 3 and f.data()["mode"] == 0
    assert set(f.ctl_writes) <= {(0, 4), (4, 4), (8, 4), (12, 4), (16, 4)}


@need_mnlfi
def test_mode_off_changes_nothing_else():
    """Events for other switches and the tick: the same memory with Metronome On (mode off) as with it Off, but the
    module's own words (its data, the run-time sites, the engine's block and pointer, its settings, the status block);
    the first tick's stock redraw, for MK's marker, is given to the Off run too."""
    runs = []
    for ours in (False, True):
        f = installed(MNLFI)[0] if ours else Floor(MNLFI)
        if not ours:
            f.tick(len(E.metronome.STEPS))
            f.call(M.FSP_AT, E.FSP)
        for cls, code, v in [(3, 0, 0), (1, 0x20, 1), (1, 0x20, 2), (1, 0x20, 3), (1, 0x2b, 1), (1, 0x2b, 2),
                             (1, 0x2c, 1), (1, 0x14, 1), (1, 2, 1), (1, 2, 2), (2, 1, 3), (6, 0, 50)]:
            f.post(cls, code, v)
        mem = bytearray(f.read(0x28000000, 0x1900000))
        for a, n, *_ in E.metronome.SITES:
            if a >= 0x28000000:
                mem[a - 0x28000000:a - 0x28000000 + n] = bytes(n)
        for sid in E.S.PACK_WORDS:
            r = E.S.RECORDS + E.S.RECORD * sid - 0x28000000
            mem[r:r + E.S.RECORD] = bytes(E.S.RECORD)
        mem[E.STATUS - 0x28000000:E.STATUS - 0x28000000 + 0x1000] = bytes(0x1000)
        m0 = bytearray(f.read(0x20000000, 0x10000))
        m0[CTL - 0x20000000:CTL - 0x20000000 + 152] = bytes(152)
        m0[0x9518:0x951C] = bytes(4)
        runs.append((list(f.got), bytes(mem), bytes(m0), f.read(0x40000000, 0x100000)))
    (g0, *m0), (g1, *m1) = runs
    assert g0 == g1
    for x, y in zip(m0, m1):
        assert x == y


LABELS = {0: ("-1", "BPM"), 1: ("+1", "BPM"), 2: ("BEATS -", "4 BEATS"), 3: ("BEATS +", "4 BEATS"),
          4: ("LEVEL", "-24 DB"), 5: ("---", "4 BEATS"), 6: ("-10", "BPM"), 7: ("+10", "BPM"),
          8: ("ACCENT", "ON"), 10: ("START", "HOLD: EXIT")}


@need_mnlfi
def test_mode_enter_keys_exit():
    f, fk = installed(MNLFI)
    tap0, exp0 = f.strip(11), f.strip(12)
    assert f.press(MK, hold=True) == [] and f.data()["mode"] == 1
    for k, want in LABELS.items():
        assert f.strip(k) == want, k
    assert f.ring(4) == (2, b"\xc0\x00\xff") and f.ring(5) == (1, b"\0\0\0")  # mode 1 -> device 2; 0 -> 1
    assert f.ring(9)[0] == 1
    assert (f.strip(11), f.strip(12)) == (tap0, exp0)
    assert f.post(1, 0x2b, 1) == [(1, 0x2b, 1)] and f.post(1, 0x1f, 1) == [(1, 0x1f, 1)]
    assert f.post(1, 0x2c, 1) == [(1, 0x2c, 1)]
    assert all(f.press(k) == [] for k in (2, 2, 2, 3))                 # beats 4 -> 2 (floor) -> 3
    assert f.get(CTL + 8) == 3 and f.strip(2)[1] == f.strip(5)[1] == "3 BEATS"
    assert f.press(8) == [] and f.get(CTL + 8) == 0 and f.strip(8)[1] == "OFF"
    assert f.press(4) == [] and f.get(CTL + 12) == 2 and f.strip(4)[1] == "-18 DB"
    assert f.press(10) == [] and go(f) == 1 and f.strip(10) == ("STOP", "HOLD: EXIT")
    assert f.call(M.FSP_AT, 0x281854A0) is not None and not f.writes   # the hook: stock's redraw returns at once
    f.put(TUNER_NODE, 1)                                               # the tuner takes over: all stock
    assert len(f.press(0)) == 3
    f.post(3, 0)
    f.put(TUNER_NODE, 0)
    f.mu.mem_write(STRIPS + 0x21, b"X\0")                              # what the tuner left
    f.post(3, 0)                                                       # the tick redraws ours
    assert f.strip(0) == LABELS[0] and f.data()["need"] == 0
    assert f.press(10, hold=True) == [] and f.data()["mode"] == 0      # hold START/STOP: stock's Looper pair ran
    assert f.get(CTL) == 1                                             # the hold does not toggle
    assert f.strip(5) != LABELS[5]
    assert len(f.press(0)) == 3                                        # stock again
    assert set(f.ctl_writes) <= {(0, 4), (4, 4), (8, 4), (12, 4), (16, 4)}


@need_mnlfi
@pytest.mark.parametrize("select,sid", [(0, 16), (1, 16), (2, 15), (3, None)])
def test_bpm_keys(select, sid):
    f, fk = installed(MNLFI)
    f.setting(14, 1, select)
    f.press(MK, hold=True)
    seen = []
    f.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: seen.append((u.reg_read(UC_ARM_REG_R1),
                                                                 bytes(u.mem_read(u.reg_read(UC_ARM_REG_R2), 8)))),
                  begin=0x28150914, end=0x28150914)
    for k, bpm, want in ((1, 120.0, 121), (7, 235.4, 240), (0, 40.2, 39), (6, 100.6, 91),
                         (0, 28.8, 28), (1, 28.8, 30), (6, 28.8, 20), (0, 20.0, 20), (7, 20.0, 30)):     # stock's range: 20..240
        f.tempo = bpm
        n = len(seen)
        assert f.press(k) == [] and len(seen) == n                     # the event side only queues the step
        f.tick()                                                       # the tick sets the tempo
        if sid is None:
            assert not seen
            continue
        rid, q = seen[-1]
        assert rid == sid and q[0] == 3 and struct.unpack_from("<f", q, 4)[0] == want
    f.mu.mem_write(EXT_FLAG, b"\x01")                                  # external clock: no tempo write
    n = len(seen)
    f.press(1)
    f.tick()
    assert len(seen) == n
    f.tempo = None                                                     # stock's reader, cold: no tag 3, no write
    f.mu.mem_write(EXT_FLAG, b"\x00")
    f.press(1)
    f.tick()
    assert len(seen) == n


@need_mnlfi
def test_fsp_hook_mode_off_is_stock():
    runs = []
    for ours in (False, True):
        f = installed(MNLFI)[0] if ours else Floor(MNLFI)
        if not ours:                                                   # the same ticks, Metronome Off, and the
            f.tick(len(E.metronome.STEPS))                             # first tick's stock redraw (MK's marker)
            f.call(M.FSP_AT, E.FSP)
        for mode in (0, 1, 2, 3):
            f.mu.mem_write(0x281854A0 + 0x40, bytes([mode]))
            f.mu.mem_write(0x281854A0 + 0x3C, b"\x01")
            f.call(M.FSP_AT, 0x281854A0)
            runs.append(list(f.writes))
    assert runs[:4] == runs[4:] and any(runs[:4])


@need_mnlfi
def test_uninstall_in_mode():
    f, fk = installed(MNLFI)
    f.press(MK, hold=True)
    assert f.data()["mode"] == 1
    f.set("on", 0)                                                     # the tick leaves the mode, then restores
    f.tick()
    assert f.data()["mode"] == 0 and f.data()["enabled"] == 0
    assert f.get(M.POST_LIT) == E.LOOK_POST and f.get(M.SEND_LIT) == struct.unpack("<I", f.stock[M.SEND_LIT])[0]
    assert len(f.press(MK)) == 3                                     # stock again
    f.on(MK)                                                           # and back in
    assert f.press(MK, hold=True) == [] and f.data()["mode"] == 1


TIMER = 0x40085008                              # the microsecond counter the tap routine reads
SETTER_CALLS = (0x28150828, 0x28148154, 0x28150914)


def setter_trace(f):
    calls, pcs = [], set()

    def call(u, a, s, _):
        r2 = u.reg_read(UC_ARM_REG_R2)
        calls.append((a, u.reg_read(UC_ARM_REG_R0) if a != 0x28150914 else None,
                      u.reg_read(UC_ARM_REG_R1) if a != 0x28150828 else None,          # (there: a stack pointer)
                      bytes(u.mem_read(r2, 8)) if a == 0x28150914 else None))
    for a in SETTER_CALLS:
        f.mu.hook_add(UC_HOOK_CODE, call, begin=a, end=a)
    f.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: pcs.add(a), begin=0x2814F000, end=0x28151000)
    return calls, pcs


@need_mnlfi
def test_bpm_key_sets_as_stock_tap():
    """The same setter calls (order, id, {3, 120.0}) and the same setter code paths as stock's tap at 120 BPM."""
    tap = Floor(MNLFI)
    tcalls, tpcs = setter_trace(tap)
    for k in range(10):
        tap.put(TIMER, 5_000_000 + 500_000 * k)
        tap.call(0x280DD7C8)
    f, fk = installed(MNLFI)
    f.press(MK, hold=True)
    calls, pcs = setter_trace(f)
    f.tempo = 119.0
    f.press(1)
    assert not calls                                                   # the press only queues the step
    f.tick()
    first = next(i for i, c in enumerate(tcalls) if c[0] == 0x28150828 and c[1] == 14 and
                 any(d[0] == 0x28150914 for d in tcalls[i:]))
    tseq = tcalls[first:first + len(calls)]
    assert [c[:3] for c in calls] == [c[:3] for c in tseq]
    assert (calls[2][3][0], calls[2][3][4:]) == (tseq[2][3][0], tseq[2][3][4:])     # (bytes 1..3: padding)
    assert calls[2][3][0] == 3 and struct.unpack_from("<f", calls[2][3], 4)[0] == 120.0
    assert pcs == tpcs


UI_MUTEX = 0x28173A08
@need_mnlfi
def test_exit_leaves_strips_as_stock():
    """Enter, use, exit: strips and rings 0..10 as on a twin that never entered (the same stock redraw), every field
    flagged for the send; 11/12 left to stock; the setters' lock free again."""
    f, fk = installed(MNLFI)
    twin = Floor(MNLFI)
    for g in (f, twin):
        g.mu.mem_write(0x281854A0 + 0x3C, b"\x01")
        seed_strips(g)
    f.press(MK, hold=True)
    assert f.strip(0) == LABELS[0]
    f.press(3), f.press(4), f.press(8)
    locks = []
    for a, d in ((0x28156758, 1), (0x28156980, -1)):
        f.mu.hook_add(UC_HOOK_CODE, lambda u, a_, s_, _, d=d: locks.append(d) if u.reg_read(UC_ARM_REG_R0) == UI_MUTEX
                      else None, begin=a, end=a)
    f.press(10, hold=True)                                             # EXIT
    twin.call(0x280B5B38, 0x281854A0, twin.read(0x281854A0 + 0x40, 1)[0])
    twin.call(M.FSP_AT, 0x281854A0)
    for k in range(13):
        a, b = f.read(STRIPS + 0x4A * k, 0x4A), twin.read(STRIPS + 0x4A * k, 0x4A)
        assert a[:2] + a[4:] == b[:2] + b[4:], k
        flags = struct.unpack_from("<H", a, 2)[0]
        assert k > 10 or (flags & 0x40 and f.read(0x28174A1C + k, 1) == b"\x01"), (k, hex(flags))
    for k in range(12):
        assert f.read(RINGS + 0xC * k, 0xC) == twin.read(RINGS + 0xC * k, 0xC), k
    assert locks and sum(locks) == 0 and all(sum(locks[:i]) in (0, 1) for i in range(len(locks)))
    assert f.strip(0)[1] == "ORIG0" or f.strip(0) == twin.strip(0)


@need_mnlfi
def test_level_clamped_in_mode():
    """Level out of range (6): its default, -24 dB."""
    f, fk = installed(MNLFI)
    f.set("level", 6)
    f.press(MK, hold=True)
    assert f.get(CTL + 12) == 3 and f.strip(4)[1] == "-24 DB"
    f.press(4)
    assert f.get(CTL + 12) == 2 and f.strip(4)[1] == "-18 DB"


@need_mnlfi
def test_start_restarts_the_bar_first():
    """Every off->on (START/STOP; the next tick) adds one to restart, then writes on; stop only
    writes on."""
    f, fk = installed(MNLFI)
    f.put(CTL + 16, 7)
    f.ctl_writes.clear()
    click(f, 1)                                                        # start
    assert f.ctl_writes == [] and go(f) == 1
    assert f.ctl_writes == [(16, 4), (0, 4)] and f.get(CTL + 16) == 8
    f.ctl_writes.clear()
    click(f, 0)                                                        # stop
    assert go(f) == 0 and f.ctl_writes == [(0, 4)] and f.get(CTL + 16) == 8
    f.press(MK, hold=True)
    f.ctl_writes.clear()
    f.press(10)                                                        # START in the mode
    assert go(f) == 1 and f.ctl_writes == [(16, 4), (0, 4)] and f.get(CTL + 16) == 9


@need_mnlfi
def test_inverse_off_in_mode_back_on_exit():
    """The selected preset's inverse style (0x2808a3bc, held by the unit, not in the strip record): the mode turns it
    off on every switch it draws; exit turns it back on as stock's exit pair does on a twin (0x280b3970)."""
    f, fk = installed(MNLFI)
    twin = Floor(MNLFI)
    for g in (f, twin):
        g.mu.mem_write(0x281854A0 + 0x3C, b"\x01")
        g.mu.mem_write(0x281854A0 + 0x40, b"\x01\x00")                # preset mode
        g.put(0x281854A0 + 0xAC, 4), g.put(0x281854A0 + 0x44, 1)    # 4 a bank, preset 1 selected
        seed_strips(g)
    inv = {f: [], twin: []}
    for g in (f, twin):
        g.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _, g=g: inv[g].append((u.reg_read(UC_ARM_REG_R0),
                      u.reg_read(UC_ARM_REG_R1))), begin=0x2808A3BC, end=0x2808A3BC)
    twin.call(M.FSP_AT, 0x281854A0)
    sel = [k for k, on in inv[twin] if on]
    assert len(sel) == 1                                               # stock's redraw: one switch inverse
    f.press(MK, hold=True)
    assert f.data()["mode"] == 1
    assert sorted(inv[f]) == [(k, 0) for k in range(11)]
    for k in range(11):
        assert struct.unpack_from("<H", f.read(STRIPS + 0x4A * k + 2, 2))[0] & 0x300 == 0x200, k
    f.press(0)                                                         # a BPM redraw keeps it off
    assert all(on == 0 for k, on in inv[f])
    inv[f].clear(), inv[twin].clear()
    f.press(10, hold=True)                                             # EXIT
    twin.call(0x280B5B38, 0x281854A0, 1)
    twin.call(M.FSP_AT, 0x281854A0)
    assert inv[f] == inv[twin] and (sel[0], 1) in inv[f]
    last = lambda g: {k: on for k, on in inv[g]}
    assert last(f) == last(twin) and last(f)[sel[0]] == 1


@need_mnlfi
def test_start_stop_press_and_hold():
    """START/STOP (k10) in the mode: nothing on the touch-down (1), a short press (3) toggles, a hold (5) exits."""
    f, fk = installed(MNLFI)
    f.press(MK, hold=True)
    assert f.post(1, 0x2a, 1) == [] and go(f) == 0 and f.data()["mode"] == 1
    assert f.post(1, 0x2a, 3) == [] and go(f) == 1
    assert f.press(10) == [] and go(f) == 0 and f.strip(10) == ("START", "HOLD: EXIT")
    assert f.post(1, 0x2a, 1) == [] and f.post(1, 0x2a, 5) == [] and f.data()["mode"] == 0
    assert f.post(1, 0x2a, 2) == [] and go(f) == 0                     # the hold's release stays ours
    assert len(f.press(10)) == 3                                       # stock again


@need_mnlfi
def test_display_shows_tempo_and_beats():
    """k5 shows the tempo (tenths when not whole) and the beats, has no action; the BPM keys keep a plain subtitle."""
    f, fk = installed(MNLFI)
    f.tempo = 120.0
    f.press(MK, hold=True)
    assert f.strip(5) == ("120", "4 BEATS")
    assert all(f.strip(k)[1] == "BPM" for k in (0, 1, 6, 7))
    acts, ctl = f.data()["acts"], [f.get(CTL + o) for o in (0, 8, 12, 16)]
    assert f.press(5) == [] and f.post(1, 0x14 + 5, 1) == []           # swallowed, no effect
    assert [f.get(CTL + o) for o in (0, 8, 12, 16)] == ctl and f.data()["mode"] == 1
    f.tempo = 118.6                                                    # MIDI or a tap moved it: the tick redraws k5
    f.post(3, 0)
    assert f.strip(5) == ("118.6", "4 BEATS")
    assert all(f.strip(k) == LABELS[k] for k in (0, 1, 6, 7))
    f.press(3)
    assert f.strip(5) == ("118.6", "5 BEATS")


FSP = 0x281854A0
BEGIN_SET = 0x2808A2CC


def sender(f, sw=MK):
    """The send task (0x28089xxx): each dirty strip record copied (its k at +0), its change bits cleared, the copy sent
    through the veneer 0x28156a40(2, copy, 0x4a). -> the packets for switch sw."""
    n = len(f.sent)
    for k in range(13):
        if f.read(0x28174A1C + k, 1) != b"\0":
            r = STRIPS + 0x4A * k
            pkt = bytearray(f.read(r, 0x4A))
            pkt[0] = k
            f.mu.mem_write(r + 2, struct.pack("<H", struct.unpack_from("<H", pkt, 2)[0] & ~0x3FE & 0xFFFF))
            f.mu.mem_write(0x28174A1C + k, b"\0")
            f.mu.mem_write(SCRATCH + 0xC00, bytes(pkt))
            f.mu.reg_write(UC_ARM_REG_R2, 0x4A)
            f.call(M.SEND_AT, 2, SCRATCH + 0xC00)
    f.mu.mem_write(0x28174A18, b"\0")
    return [p for d, p in f.sent[n:] if d == 2 and p[0] == sw]


def mark_on(f, text):
    """MK's marker text while the click runs (a data word pair, up to 8 ASCII chars), shown again at the next tick."""
    b = text.encode().ljust(8, b"\0")
    f.put(D_(f) + M.OFF["mark_on"], struct.unpack_from("<I", b, 0)[0])
    f.put(D_(f) + M.OFF["mark_on2"], struct.unpack_from("<I", b, 4)[0])
    f.put(D_(f) + M.OFF["shown_on"], 2)


def flags(p):
    return struct.unpack_from("<H", p, 2)[0]


def line1(p):
    return p[0x2D:0x31], p[0x31:0x3D].split(b"\0")[0].decode()


@need_mnlfi
def test_marker_on_mk_outside_the_mode():
    """Outside the mode MK's strip packets carry the marker on line 1 (the copy only; stock's record untouched; the
    click's state as MET / <MET>); stock's own line 1 wins; none in the mode; uninstall re-sends MK without it."""
    f, fk = installed(MNLFI)
    seed_strips(f)
    f.mu.mem_write(FSP + 0x40, b"\x01\x00")                            # preset view, 8 a bank: draws k4
    f.put(FSP + 0xAC, 8)
    f.put(D_(f) + M.OFF["booted"], 0)
    f.post(3, 0)                                                       # the first tick: stock's full redraw
    assert f.data()["booted"] == 1
    rec = f.read(STRIPS + 0x4A * MK, 0x4A)
    n = len(f.sent)
    mk = sender(f)
    assert mk and flags(mk[-1]) & 0x48 == 0x48 and line1(mk[-1]) == (bytes([0x66 + 6, 0, 0, 6]), "MET")
    assert mk[-1][4:0x2D] == rec[4:0x2D] and mk[-1][0x3D:] == rec[0x3D:]  # the rest as stock's record
    assert f.read(STRIPS + 0x4A * MK + 4, 0x46) == rec[4:]          # the record itself untouched
    for d, p in f.sent[n:]:
        if p[0] != MK:
            assert flags(p) & 0x08 == 0 or line1(p)[1] != "MET"
    fields = flags(mk[-1]) & 0x36
    click(f, 1)
    assert go(f) == 1                                                  # start: MK re-sent, now <MET>
    mk = sender(f)
    assert len(mk) == 1 and flags(mk[0]) & 0x7E == 0x48 | fields and line1(mk[0]) == (bytes([0x66 - 6, 0, 0, 6]),
                                                                                       "<MET>")
    f.post(3, 0)
    assert sender(f) == []                                             # once
    for text in ("TIC", "CLICK ON", "1"):                              # up to 8 chars, the right edge kept
        mark_on(f, text)
        f.post(3, 0)
        geo, got = line1(sender(f)[0])
        assert got == text and geo[0] + 6 * len(text) == 0x66 + 4 * 6 and geo[1:] == bytes([0, 0, 6])
    f.put(D_(f) + M.OFF["mark_geo"], 0x06017040)                      # any other align: x as given
    f.put(D_(f) + M.OFF["shown_on"], 2)
    f.post(3, 0)
    assert line1(sender(f)[0]) == (bytes([0x40, 0x70, 1, 6]), "1")
    f.put(D_(f) + M.OFF["mark_geo"], 0x06000066)
    mark_on(f, "TIC")
    f.post(3, 0)
    assert line1(sender(f)[0])[1] == "TIC"
    f.call(BEGIN_SET, MK)                                            # stock draws MK with line 1 itself
    f.mu.mem_write(SCRATCH + 0x800, b"two\0")
    f.mu.reg_write(UC_ARM_REG_R2, SCRATCH + 0x800)
    f.call(LINE_SET, MK, 1)
    mk = sender(f)
    assert line1(mk[0])[1] == "two" and f.data()["mk_fields"] & 0x08
    click(f, 0)                                                        # stop: no re-send while stock uses line 1
    f.post(3, 0)
    assert sender(f) == []
    f.call(M.FSP_AT, FSP)                                              # stock's redraw without line 1: ours again
    assert line1(sender(f)[-1])[1] == "MET"
    f.press(MK, hold=True)                                           # the mode: ours, no marker
    mk = sender(f)
    assert mk and all(flags(p) & 0x08 == 0 or line1(p)[1] not in ("MET", "TIC") for p in mk)
    f.press(10, hold=True)                                             # exit: stock's redraw, marker back
    assert line1(sender(f)[-1])[1] == "MET"
    f.set("on", 2)                                                     # On, No Marker: MK re-sent without it
    f.tick()
    mk = sender(f)
    assert len(mk) == 1 and flags(mk[0]) & 0x48 == 0x40
    f.set("on", 1)                                                     # On: the marker back
    f.tick()
    assert line1(sender(f)[-1])[1] == "MET"                            # (the click stopped)
    f.set("on", 0)                                                     # Off: MK re-sent as stock drew it
    f.tick()
    mk = sender(f)
    assert len(mk) == 1 and flags(mk[0]) & 0x48 == 0x40
    assert f.get(M.SEND_LIT) == struct.unpack("<I", f.stock[M.SEND_LIT])[0]


@need_mnlfi
def test_marker_on_fs11():
    """The same marker in the same corner of FS11's strip (the default switch), away while the mode is open."""
    f = E.Floor(MNLFI)
    seed_strips(f)
    f.on(10)
    f.mu.mem_write(FSP + 0x40, b"\x01\x00")                            # preset view, 8 a bank: draws k10
    f.put(FSP + 0xAC, 8)
    f.put(D_(f) + M.OFF["booted"], 0)
    f.post(3, 0)
    assert line1(sender(f, 10)[-1]) == (bytes([0x66 + 6, 0, 0, 6]), "MET")
    f.press(10, hold=True)
    f.press(10)
    f.tick()
    mode = sender(f, 10)
    assert mode and all(flags(p) & 0x08 == 0 for p in mode) and f.strip(10) == ("STOP", "HOLD: EXIT")
    f.press(10, hold=True)
    f.tick()
    assert line1(sender(f, 10)[-1])[1] == "<MET>"


TAP_PERIOD_FN, TAP_RING_ON_FN, TAP_RUNNING, TAP_LAST = 0x280DD6A8, 0x280DD6DC, 0x281B9B40, 0x281B9B3C
TAP_RED = b"\xff\x00\x03"                                              # stock's TAP colour 0x000300ff (RR GG BB)


def tap_blinking(path=None):
    """A Floor with stock's TAP blinking at 120 BPM (fsPerformView's blink on, 0x280b6238's tail run): ours or a twin."""
    f, fk = installed(MNLFI) if path is None else (Floor(path), None)
    f.mu.mem_write(FSP + 0xBD, b"\x01")
    f.call(TAP_PERIOD_FN, 500)
    f.call(TAP_RING_ON_FN)
    assert f.read(TAP_RUNNING, 1) == b"\x01" and f.get(TAP_LAST) == 500
    if path is None:
        f.put(D_(f) + M.OFF["booted"], 1)                              # (no marker redraw in these)
        f.put(D_(f) + M.OFF["tap_accent"], 0x00FFFFFF)                 # the downbeat white
    return f, fk


def beat(f, count, nxt):
    f.put(CTL + 20, count)
    f.put(CTL + 24, nxt)
    f.post(3, 0)


def tap_state(f):
    return f.read(RINGS + 0xC * 11, 0xC), f.read(TAP_RUNNING, 1), f.get(TAP_LAST)


@need_mnlfi
def test_tap_flashes_on_the_beat():
    """While the click runs, TAP's ring is ours: lit FLASH frames from each beat, the downbeat white when accent is on,
    else stock's TAP colour; stop gives stock its blink and ring record back (as a twin that only blinked)."""
    f, fk = tap_blinking()
    twin, _ = tap_blinking(MNLFI)
    click(f, 1)                                                        # start
    beat(f, 1, 1)                                                      # the downbeat (accent 4)
    assert f.data()["tap_own"] == 1 and f.read(TAP_RUNNING, 1) == b"\x00"
    assert f.ring(11) == (2, b"\xff\xff\xff")
    beat(f, 2400, 1)
    assert f.ring(11)[0] == 2
    beat(f, 4801, 1)                                                   # 100 ms on: off
    assert f.ring(11)[0] == 1
    beat(f, 3, 2)                                                      # the next beat
    assert f.ring(11) == (2, TAP_RED)
    beat(f, 4900, 2)
    f.set("accent", 0)                                                 # accent off: every beat stock's colour
    beat(f, 1, 1)
    assert f.ring(11) == (2, TAP_RED) and f.data()["flashes"] == 3
    f.put(D_(f) + M.OFF["tap_accent"], 0x00FF0000)
    f.set("accent", 1)
    beat(f, 4900, 1)
    beat(f, 1, 1)
    assert f.ring(11) == (2, b"\x00\x00\xff")                          # tap_accent
    click(f, 0)                                                        # stop: stock's blink back
    f.post(3, 0)
    assert f.data()["tap_own"] == 0 and tap_state(f) == tap_state(twin)


@need_mnlfi
def test_tap_not_driven_with_the_tuner():
    f, fk = tap_blinking()
    twin, _ = tap_blinking(MNLFI)
    click(f, 1)
    f.put(TUNER_NODE, 1)
    beat(f, 1, 1)
    assert f.data()["tap_own"] == 0 and tap_state(f) == tap_state(twin)
    f.put(TUNER_NODE, 0)
    beat(f, 2, 1)
    assert f.data()["tap_own"] == 1
    f.put(TUNER_NODE, 1)                                               # the tuner opens: stock's blink back at once
    beat(f, 3, 1)
    assert f.data()["tap_own"] == 0 and tap_state(f) == tap_state(twin)
    f.set("tap_light", 0)                                              # TAP Light Off: never ours
    f.put(TUNER_NODE, 0)
    beat(f, 1, 1)
    assert f.data()["tap_own"] == 0 and tap_state(f) == tap_state(twin)


@need_mnlfi
def test_tap_not_driven_unless_tempo_light():
    """Ring 11 not in its blink-at-tempo state (fsPerformView's TAP blink off, or the task not running) is left alone;
    stock drawing ring 11 as something else while ours makes us let go; stock re-starting its blink does not."""
    f, fk = installed(MNLFI)
    f.put(D_(f) + M.OFF["booted"], 1)
    click(f, 1)
    before = f.read(RINGS + 0xC * 11, 0xC)
    beat(f, 1, 1)                                                      # no blink (cold): not the tempo light
    assert f.data()["tap_own"] == 0 and f.read(RINGS + 0xC * 11, 0xC) == before
    f, fk = tap_blinking()
    click(f, 1)
    beat(f, 1, 1)
    assert f.data()["tap_own"] == 1
    f.call(TAP_PERIOD_FN, 400)                                         # stock's tap: its blink again, still TAP
    f.call(TAP_RING_ON_FN)
    beat(f, 2, 1)
    assert f.data()["tap_own"] == 1 and f.read(TAP_RUNNING, 1) == b"\x00" and f.ring(11) == (2, b"\xff\xff\xff")
    beat(f, 4801, 2)
    f.call(RGB_SET, 11, 0x00123456)                                    # stock makes k11 something else
    f.call(RMODE_SET, 11, 1)
    beat(f, 1, 1)
    assert f.data()["tap_own"] == 0 and f.data()["yields"] == 1 and f.ring(11) == (2, b"\x56\x34\x12")
    beat(f, 4801, 2)
    beat(f, 1, 1)
    assert f.data()["tap_own"] == 0 and f.ring(11) == (2, b"\x56\x34\x12")


BANK, SLOTS = 0x29830000, CTL + 48


def bank(f, names, cur=0):
    """The sound bank (metro_bank): 'SNDB', n, 0, 0, then 128-B entries: name[12], 0, the 26 slot words (distinct
    here)."""
    f.mu.mem_write(BANK, struct.pack("<4I", 0x42444E53, len(names), cur, 0))
    for i, name in enumerate(names):
        f.mu.mem_write(BANK + 16 + 128 * i, name.encode().ljust(12, b"\0") + struct.pack("<I", 0) +
                       struct.pack("<26I", *entry_words(i)))


def entry_words(i):
    return [0x29831000 + 0x10000 * i + 0x100 * (j // 2) if j % 2 == 0 else 100 * i + j for j in range(26)]


def slots(f):
    return list(struct.unpack("<26I", f.read(SLOTS, 104)))


@need_mnlfi
def test_sound_switch():
    """k9 in the mode with a bank: SOUND / the entry's name; a press the next entry, a hold the one before, wrapping;
    each applied as 13 pairs, len 0 then addr then len, into the engine's slots; nothing on value 1."""
    f, fk = installed(MNLFI)
    bank(f, ["CLICK", "WOOD", "COWBELL"])
    n0 = f.data()["sounds"]
    f.press(MK, hold=True)
    assert f.strip(9) == ("SOUND", "CLICK") and f.ring(9) == (2, b"\x00\xff\xff")
    before = slots(f)
    assert f.post(1, 0x29, 1) == [] and slots(f) == before and f.data()["sound"] == 0
    assert f.post(1, 0x29, 3) == []                                    # a short press: the next
    w = [(a, v) for a, s, v in f.writes if SLOTS <= a < SLOTS + 104]
    want = []
    for j in range(0, 26, 2):
        want += [(SLOTS + 4 * j + 4, 0), (SLOTS + 4 * j, entry_words(1)[j]), (SLOTS + 4 * j + 4, entry_words(1)[j + 1])]
    assert w == want
    assert slots(f) == entry_words(1) and f.data()["sound"] == 1 and f.strip(9) == ("SOUND", "WOOD")
    f.press(9)
    assert f.data()["sound"] == 2 and f.strip(9)[1] == "COWBELL"
    f.press(9)                                                         # wraps
    assert f.data()["sound"] == 0 and slots(f) == entry_words(0) and f.strip(9)[1] == "CLICK"
    assert f.press(9, hold=True) == []                                 # a hold: the one before, wrapping; release ours
    assert f.data()["sound"] == 2 and slots(f) == entry_words(2) and f.strip(9)[1] == "COWBELL"
    f.press(9, hold=True)
    assert f.data()["sound"] == 1 and f.data()["sounds"] == n0 + 5 and f.data()["mode"] == 1
    f.press(10, hold=True)                                             # exit: k9 restored as before the mode
    assert f.strip(9) != ("SOUND", "WOOD")


@need_mnlfi
def test_sound_switch_without_a_bank():
    """No bank magic (or n out of 1..16): k9 stays blank in the mode and its presses do nothing."""
    for magic, n in ((0, 3), (0x42444E53, 0), (0x42444E53, 17)):
        f, fk = installed(MNLFI)
        bank(f, ["CLICK", "WOOD"])
        f.mu.mem_write(BANK, struct.pack("<2I", magic, n))
        n0 = f.data()["sounds"]
        f.press(MK, hold=True)
        assert f.ring(9)[0] == 1 and f.strip(9)[0] != "SOUND"
        before, rec = slots(f), f.read(STRIPS + 0x4A * 9, 0x4A)
        assert f.press(9) == [] and f.press(9, hold=True) == []
        assert slots(f) == before and f.read(STRIPS + 0x4A * 9, 0x4A) == rec and f.data()["sound"] == 0
        assert f.data()["sounds"] == n0


@need_mnlfi
def test_level_press_louder_hold_quieter():
    """LEVEL (k4): nothing on 1, a short press one step louder, a hold one step quieter, each wrapping; release ours."""
    f, fk = installed(MNLFI)
    f.press(MK, hold=True)                                           # level 3 (-24 dB)
    assert f.post(1, 0x24, 1) == [] and f.get(CTL + 12) == 3
    assert f.post(1, 0x24, 3) == [] and f.get(CTL + 12) == 2 and f.strip(4) == ("LEVEL", "-18 DB")
    f.press(4), f.press(4)
    assert f.get(CTL + 12) == 0 and f.strip(4)[1] == "-6 DB"
    f.press(4)                                                         # loudest -> quietest
    assert f.get(CTL + 12) == 5 and f.strip(4)[1] == "-36 DB"
    assert f.press(4, hold=True) == []                                 # quietest -> loudest
    assert f.get(CTL + 12) == 0 and f.strip(4)[1] == "-6 DB"
    f.press(4, hold=True), f.press(4, hold=True)
    assert f.get(CTL + 12) == 2 and f.strip(4)[1] == "-18 DB" and f.data()["mode"] == 1


STOMP_REDRAW, BLANK = 0x280B510C, 0x2808A320       # stock's redraw at a block's bypass; its blank switch (strip cleared)


def send_all(f):
    """The send task: every dirty strip sent (sender: MK's packets come back from it, all go through mm_send)."""
    sender(f)


@need_mnlfi
@pytest.mark.parametrize("per_tick", [1, 2, 4])
def test_each_strip_is_sent_once_by_a_slow_sender(per_tick):
    """Stock's sender takes every dirty strip at once, then sends them one by one: a tick between two of them draws none
    of those still to come again."""
    f, fk = installed(MNLFI)
    bank(f, ["Click", "Clave"])
    f.press(MK, hold=True)
    waiting, sent = [], []

    def send_one():
        if not waiting:
            for k in range(13):
                if f.read(0x28174A1C + k, 1) != b"\0":
                    at = STRIPS + 0x4A * k
                    p = bytearray(f.read(at, 0x4A))
                    p[0] = k
                    f.mu.mem_write(at + 2, struct.pack("<H", struct.unpack_from("<H", p, 2)[0] & ~0x3FE & 0xFFFF))
                    f.mu.mem_write(0x28174A1C + k, b"\0")
                    waiting.append(bytes(p))
        if waiting:
            sent.append(waiting[0][0])
            f.mu.mem_write(SCRATCH + 0xC00, waiting.pop(0))
            f.mu.reg_write(UC_ARM_REG_R2, 0x4A)
            f.call(M.SEND_AT, 2, SCRATCH + 0xC00)
    for _ in range(30):
        for _ in range(per_tick):
            send_one()
        f.tick()
    assert sorted(k for k in sent if k <= 10) == list(range(11)), sent
    assert not waiting and not any(f.read(0x28174A1C, 11))


@need_mnlfi
@pytest.mark.parametrize("how", ["blank", "named", "ring", "inverse"])
def test_switches_stock_draws_over_come_back(how):
    """A single switch redrawn by stock in the mode (not through 0x280b6238) is ours again at the next tick."""
    f, fk = installed(MNLFI)
    bank(f, ["Click", "Clave"])
    f.press(MK, hold=True)
    send_all(f)
    f.tick()
    assert not any(f.read(0x28174A1C, 11)), "nothing to redraw while they hold"
    for k in range(11):
        want, ring = f.strip(k), f.ring(k)
        if how == "blank":
            f.call(BLANK, k)
            f.call(RMODE_SET, k, 0)
            assert f.strip(k) == want                                  # the record keeps our texts
        elif how == "named":
            f.mu.mem_write(SCRATCH + 0x900, b"Drive\0")
            f.call(TEXT_SET, k, SCRATCH + 0x900)
            assert f.strip(k) != want
        elif how == "ring":
            f.call(RGB_SET, k, 0x123456)
            f.call(RMODE_SET, k, 2)
        else:
            f.call(0x2808A3BC, k, 1)
        send_all(f)
        n = len(f.sent)
        f.tick()
        send_all(f)
        assert (f.strip(k), f.ring(k)) == (want, ring), k
        if how != "ring":
            fl = struct.unpack_from("<H", [p for d, p in f.sent[n:] if d == 2 and p[0] == k][-1], 2)[0]
            assert fl & 0x40 and fl & 6 == 6 and not fl & 0x100, (k, hex(fl))
        f.tick()
        assert not any(f.read(0x28174A1C, 11)), "drawn once"


@need_mnlfi
def test_stomp_redraw_at_a_bypass_in_the_mode():
    """Stock's own redraw of the stomp switches (a block's bypass, the BYPASS key) in the mode: ours a tick later."""
    f, fk = installed(MNLFI)
    bank(f, ["Click", "Clave"])
    f.press(MK, hold=True)
    f.put(0x281854A0 + 0xB0, 8)                                        # eight stomp switches
    ctx = f.call(0x280928CC)
    for k in (1, 2, 3, 4, 7, 8, 9, 10):
        f.mu.mem_write(ctx + 4 + 2 * k, b"\x02")
    send_all(f)
    n = len(f.sent)
    f.call(STOMP_REDRAW, 0x281854A0)
    send_all(f)
    over = {p[0] for d, p in f.sent[n:] if d == 2 and p[0] <= 10}
    assert over == {1, 2, 3, 4, 7, 8, 9, 10}
    n = len(f.sent)
    f.tick()
    send_all(f)
    assert {p[0] for d, p in f.sent[n:] if d == 2 and p[0] <= 10} == over
    for k, want in LABELS.items():
        assert f.strip(k) == want, k
    assert f.ring(4) == (2, b"\xc0\x00\xff")
