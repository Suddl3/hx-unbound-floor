"""The metronome switch (MK) in the emulator on a Look A + NAM Full image (metro_emu), with stock's own listeners
registered as the app registers them: fsPerformView's footswitch listener (0x280b7fd8, its data 0x281854a0 as node and
context), the footswitch state message (0x28080450, its send 0x28111040 recorded) and the tuner's exit listener
(0x280df1e0, a context of its own). Events come from the footswitch scan (the post returns into it) as the scan posts
them: a short press 1, 2, 3; a hold 1, (5 after about 1.4 s), 2. Stock's microsecond clock is the harness's `now`.

- a tap on MK = what stock does with Metronome Off: the same events reach the listeners in the same order, the same
  state messages, and the same memory changes (outside the module, its status block, the stack, the harness's scratch
  and the RTOS's own words: the emulator's kernel objects are not set up, so their counts move with every lock call,
  ours included), in each footswitch mode, and for a quick double tap;
- a hold (Hold Time reached while down) opens the mode, and stock sees nothing of it;
- each Hold Time choice: a lift 1 us before it is a tap, at it a hold;
- presses in the mode are the mode's; Metronome Off passes every event untouched;
- MIDI's footswitch presses (not posted by the scan) are never held back; the replay never comes back through the
  filter; the tuner opening while MK is down; Off while MK is down; the status block after Off."""
import os
import re
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_R0  # noqa: E402

import metro_emu as E  # noqa: E402
import metro_mode as M  # noqa: E402
import metronome  # noqa: E402

pytestmark = [pytest.mark.skipif(not E.MNLFI, reason="set METRO_IMAGE_HXF to a Look A + NAM Full image (MNLFI, METRONOME=0)"),
              pytest.mark.skipif(not E.STOCK, reason="set HX_FLOOR_HXF to the stock 3.80 .hxf")]

MK, FS11 = 4, 10
PERF_HANDLER_LIT = 0x280B91BC          # fsPerformView's show handler: its listener's address (0x280b7fd9)
FS_MSG, FS_SEND = 0x28080450, 0x28111040
TUNER_EXIT = 0x280DF1E0
TUNER_CTX = E.SCRATCH + 0xA00
FSP = E.FSP
KERNEL = (0x10088000, 0x1008A000)      # the RTOS's code (task create 0x10088cb4, its semaphores' counts at 0x100892b0)
HOLD = dict(zip(range(5), (us for _, us in metronome.HOLD_TIMES)))


def floor(on=True, mode=0, k=MK, tuner=False, perf=True):
    """perf False: without fsPerformView's listener (its deeper paths need the app's model, which the emulator does not
    have: some codes read unmapped memory there, and after Looper's exit pair (0x280b5b38, 0x280b6238) its next press
    runs on in the full redraw without end; both alike with Metronome Off and On)."""
    f = E.Floor()
    E.seed_strips(f)
    f.kernel = set()

    def kernel(u, acc, a, s, v, _):
        if KERNEL[0] <= u.reg_read(UC_ARM_REG_PC) < KERNEL[1]:
            f.kernel.update(range(a, a + s))
    f.mu.hook_add(UC_HOOK_MEM_WRITE, kernel)
    f.mu.mem_write(FSP + 0x40, bytes([mode]))
    if perf:
        lit = f.get(PERF_HANDLER_LIT)
        assert lit == 0x280B7FD9
        f.put(FSP + 8, lit)
        f.put(FSP + 0xC, FSP)
        f.mu.mem_write(FSP + 0x10, b"\x01")
        f.mu.mem_write(E.SCRATCH + 0x480, b"perf\0")
        f.call(E.UI_ADD, FSP, E.SCRATCH + 0x480)
    node = E.SCRATCH + 0x500
    f.mu.mem_write(node, bytes(0x40))
    f.put(node + 8, FS_MSG | 1)
    f.mu.mem_write(node + 0x10, b"\x01")
    f.mu.mem_write(E.SCRATCH + 0x4C0, b"fsmsg\0")
    f.call(E.UI_ADD, node, E.SCRATCH + 0x4C0)
    f.msgs = []

    def send(u, a, s, _):
        f.msgs.append(bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2))))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    f.mu.hook_add(UC_HOOK_CODE, send, begin=FS_SEND, end=FS_SEND)
    if tuner:
        node = E.SCRATCH + 0x580
        f.mu.mem_write(TUNER_CTX, bytes(0x40))
        f.mu.mem_write(node, bytes(0x40))
        f.put(node + 8, TUNER_EXIT | 1)
        f.put(node + 0xC, TUNER_CTX)
        f.mu.mem_write(node + 0x10, b"\x01")
        f.mu.mem_write(E.SCRATCH + 0x4E0, b"tuner\0")
        f.call(E.UI_ADD, node, E.SCRATCH + 0x4E0)
    if on:
        f.on(k)
    return f


def open_tuner(f):
    """As the tuner's show: shown, the first release to be ignored; the perf view no longer the overlay."""
    f.mu.mem_write(TUNER_CTX + 9, b"\x01\x01")
    f.put(E.TUNER_NODE, 1)


def snap(f):
    return {b: f.read(b, s) for b, s in E.REGIONS}


def changes(f, before):
    """{address: (old, new)} for every byte changed since `before`, outside the module, its status block, the stack and
    the scratch."""
    skip = ((f.at, f.at + len(f.code)), (E.STATUS, E.STATUS + 0x1000), (E.SP - 0x8000, E.SP),
            (E.SCRATCH, E.SCRATCH + 0x1000), (E.EV, E.EV + 0x1000))     # (EV: the browsing rigs move it off SCRATCH)
    out = {}
    for b, s in E.REGIONS:
        old, new = before[b], f.read(b, s)
        if old == new:
            continue
        for o in range(0, s, 4096):
            if old[o:o + 4096] != new[o:o + 4096]:
                for i in range(o, min(o + 4096, s)):
                    a = b + i
                    if old[i] != new[i] and a not in f.kernel and not any(lo <= a < hi for lo, hi in skip):
                        out[a] = (old[i], new[i])
    return out


def run(f, steps, k=MK):
    """steps: (value) footswitch posts of switch k from the scan, ('us', n) time passing with a tick, ('tuner',) the tuner
    opening. -> (events the listeners saw, the state messages, the memory changes)."""
    before, n, m = snap(f), len(f.got), len(f.msgs)
    for st in steps:
        if st == ("tuner",):
            open_tuner(f)
        elif isinstance(st, tuple):
            f.now += st[1]
            f.tick()
        else:
            f.post(1, 0x20 + k, st)
    return [e for e in f.got[n:] if e[0] == 1], f.msgs[m:], changes(f, before)


def data(f):
    return f.data()


# ---- a tap = stock ----

@pytest.mark.parametrize("k", [MK, FS11])
@pytest.mark.parametrize("mode", [0, 1, 2, 3])          # fsPerformView's footswitch mode byte (stomp .. looper)
@pytest.mark.parametrize("steps", [(1, 2, 3), (1, ("us", 300_000), 2, 3), (1, 2, 3, 1, 2, 3)],
                         ids=["tap", "tap-300ms", "double-tap"])
def test_tap_is_stock(mode, steps, k):
    off, on = floor(False, mode), floor(True, mode, k)
    got_off, msg_off, mem_off = run(off, steps, k)
    got_on, msg_on, mem_on = run(on, steps, k)
    assert got_on == got_off == [(1, 0x20 + k, v) for v in steps if not isinstance(v, tuple)]
    assert msg_on == msg_off and len(msg_off) == 2 * steps.count(1)       # press and release messages, as stock
    assert mem_on == mem_off
    assert data(on)["mode"] == 0 and data(on)["replays"] == steps.count(1) and data(on)["run"] == 0


def test_tap_with_the_tuner_opening_while_down():
    """MK down, the tuner opens (another switch's hold), MK up: its release is the tuner's ignored one, as stock."""
    steps = (1, ("tuner",), ("us", 2_000_000), 2, 3)
    off, on = floor(False, tuner=True), floor(True, tuner=True)
    r_off, r_on = run(off, steps), run(on, steps)
    assert r_on[0] == r_off[0] == [(1, 0x24, 1), (1, 0x24, 2), (1, 0x24, 3)]
    assert r_on[1] == r_off[1] and r_on[2] == r_off[2]
    assert on.read(TUNER_CTX + 9, 2) == off.read(TUNER_CTX + 9, 2)
    assert data(on)["mode"] == 0                                              # no mode over the tuner


def test_replay_never_comes_back_through_the_filter():
    f = floor()
    n = data(f)["events"]
    run(f, (1, 2, 3))
    assert data(f)["events"] == n + 3 and data(f)["replays"] == 1 and data(f)["replaying"] == 0


def test_midi_presses_are_not_held_back():
    f = floor()
    n = len(f.got)
    for v in (1, 2, 3):
        f.post(1, 0x20 + MK, v, scan=False)
    assert f.got[n:] == [(1, 0x24, 1), (1, 0x24, 2), (1, 0x24, 3)] and data(f)["replays"] == 0


def test_other_switches_untouched():
    off, on = floor(False, perf=False), floor(True, perf=False)
    for f in (off, on):
        f.base_snap = snap(f)
        for k in (0, 3, 5, 10, 11, 12):
            for v in (1, 2, 3, 1, 5, 2):
                f.post(1, 0x20 + k, v)
    assert on.got[-36:] == off.got[-36:]
    assert changes(on, on.base_snap) == changes(off, off.base_snap)


# ---- a hold = the mode, nothing for stock ----

@pytest.mark.parametrize("stock_hold", [False, True])
def test_hold_opens_the_mode_stock_sees_nothing(stock_hold):
    f = floor()
    fsp = f.read(FSP, 0x100)
    steps = (1, ("us", HOLD[2]), 5, 2) if stock_hold else (1, ("us", HOLD[2]), 2)
    got, msgs, _ = run(f, steps)
    assert got == [] and msgs == []
    assert f.read(FSP, 0x100) == fsp                                           # the perf view's state untouched
    d = data(f)
    assert d["mode"] == 1 and d["holds"] == 1 and d["replays"] == 0 and d["run"] == 0
    assert f.strip(10) == ("START", "HOLD: EXIT")


@pytest.mark.parametrize("choice", range(5))
def test_hold_time_setting(choice):
    f = floor()
    f.set("hold_time", choice)
    f.tick()
    us = HOLD[choice]
    assert data(f)["hold_us"] == us
    got, _, _ = run(f, (1, ("us", us - 1), 2, 3))                              # 1 us short: a tap
    assert got == [(1, 0x24, 1), (1, 0x24, 2), (1, 0x24, 3)] and data(f)["mode"] == 0
    got, _, _ = run(f, (1, ("us", us), 2))                                     # at the time: the mode
    assert got == [] and data(f)["mode"] == 1


def test_late_tick_and_stock_hold_count_as_reached():
    f = floor()
    got, _, _ = run(f, (1, 5, 2))                                              # stock's 5 before our tick saw the time
    assert got == [] and data(f)["mode"] == 1
    f.press(10, hold=True)                                                     # EXIT
    assert data(f)["mode"] == 0
    f.post(1, 0x24, 1)
    f.now += HOLD[2]
    assert f.post(1, 0x24, 2) == [] and data(f)["mode"] == 1                   # a lift seen after the time, no tick


def test_hold_with_the_tuner_shown_at_the_time_is_a_tap():
    f = floor(tuner=True)
    got, _, _ = run(f, (1, ("tuner",), ("us", HOLD[4]), 5, 2, 3))
    assert data(f)["mode"] == 0 and got == [(1, 0x24, 1), (1, 0x24, 2), (1, 0x24, 3)]


# ---- in the mode ----

def test_presses_in_the_mode_are_the_modes():
    f = floor(perf=False)
    run(f, (1, ("us", HOLD[2]), 2))
    lvl = f.get(E.CTL + 12)
    got, msgs, _ = run(f, (1, 2, 3))                                           # MK (k4) is LEVEL in the mode
    assert got == [] and msgs == [] and f.get(E.CTL + 12) == (lvl - 1) % 6
    assert f.press(10) == [] and data(f)["run"] == 1                            # START
    f.tick()
    assert f.get(E.CTL) == 1
    assert f.press(10, hold=True) == [] and data(f)["mode"] == 0              # EXIT, the click runs on
    got, _, _ = run(f, (1, 2, 3))                                              # a tap is stock's again
    assert got == [(1, 0x24, 1), (1, 0x24, 2), (1, 0x24, 3)] and data(f)["run"] == 1


def test_mk_on_start_stop_switch_hold_tail_is_swallowed():
    """MK = FS11 (k10, START/STOP in the mode): the hold's own 5 and release never act on the mode just opened."""
    f = floor(k=10)
    f.post(1, 0x2A, 1)
    f.now += HOLD[2]
    f.tick()
    assert data(f)["mode"] == 1
    assert f.post(1, 0x2A, 5) == [] and f.post(1, 0x2A, 2) == []
    assert data(f)["mode"] == 1 and data(f)["run"] == 0


@pytest.mark.parametrize("hold", range(5))
def test_open_start_and_exit_all_on_fs11(hold):
    """FS11 opens the mode, starts the click and closes the mode: each its own gesture, at every Hold Time. The hold that
    closes the mode never opens it again, however long it lasts."""
    f = floor(k=FS11, perf=False)
    f.set("hold_time", hold)
    f.tick()
    run(f, (1, ("us", HOLD[hold]), ("us", 2_000_000), 5, ("us", 2_000_000), 2), FS11)
    assert (data(f)["mode"], data(f)["run"], data(f)["holds"]) == (1, 0, 1)
    assert f.press(FS11) == [] and (data(f)["mode"], data(f)["run"]) == (1, 1)
    run(f, (1, ("us", 1_400_000), 5, ("us", 2_000_000), ("us", 2_000_000), 2), FS11)
    f.tick(3)
    assert (data(f)["mode"], data(f)["run"], data(f)["holds"]) == (0, 1, 1)
    got, _, _ = run(f, (1, 2, 3), FS11)                                        # a tap is stock's again
    assert got == [(1, 0x2A, 1), (1, 0x2A, 2), (1, 0x2A, 3)] and data(f)["run"] == 1


# ---- Start Click when opened ----

def starts(f):
    """The engine's restart count: +1 at each start of the click."""
    return f.get(E.CTL + 16)


@pytest.mark.parametrize("k", [MK, FS11])
@pytest.mark.parametrize("late", [False, True])          # opened by the tick, or by a lift seen after the time
def test_start_when_opened(k, late):
    f = floor(k=k, perf=False)
    f.set("start_open", 1)
    f.tick()
    assert data(f)["run"] == 0 and f.get(E.CTL) == 0                          # the setting alone starts nothing
    n = starts(f)
    if late:
        f.post(1, 0x20 + k, 1)
        f.now += HOLD[2]
        f.post(1, 0x20 + k, 2)
    else:
        run(f, (1, ("us", HOLD[2]), 2), k)
    assert (data(f)["mode"], data(f)["run"]) == (1, 1) and f.strip(10) == ("STOP", "HOLD: EXIT")
    f.tick()
    assert f.get(E.CTL) == 1 and starts(f) == n + 1
    f.press(10, hold=True)                                                     # exit: it runs on
    f.tick()
    assert data(f)["mode"] == 0 and f.get(E.CTL) == 1
    run(f, (1, ("us", HOLD[2]), 2), k)                                         # opened again: no restart
    f.tick()
    assert (data(f)["mode"], f.get(E.CTL), starts(f)) == (1, 1, n + 1)
    f.press(10)                                                                # STOP works, and stays
    f.tick(3)
    assert (data(f)["mode"], data(f)["run"], f.get(E.CTL)) == (1, 0, 0)


def test_not_started_when_opened_by_default():
    f = floor(perf=False)
    run(f, (1, ("us", HOLD[2]), 2))
    f.tick()
    assert (data(f)["mode"], data(f)["run"], f.get(E.CTL)) == (1, 0, 0)


def test_start_when_opened_not_over_the_tuner():
    f = floor(tuner=True)
    f.set("start_open", 1)
    f.tick()
    run(f, (1, ("tuner",), ("us", HOLD[4]), 5, 2, 3))
    f.tick()
    assert (data(f)["mode"], data(f)["run"], f.get(E.CTL)) == (0, 0, 0)


def test_start_when_opened_only_at_the_opening():
    """Turned on with the mode open, or a full redraw of the perf view (a preset change): nothing starts."""
    f = floor(perf=False)
    run(f, (1, ("us", HOLD[2]), 2))
    f.set("start_open", 1)
    f.tick(3)
    f.call(M.FSP_AT, FSP)
    f.tick(3)
    assert (data(f)["mode"], data(f)["run"], f.get(E.CTL)) == (1, 0, 0)


@pytest.mark.parametrize("k", [MK, FS11])
def test_switch_held_since_before_the_install_opens_nothing(k):
    f = floor(False, perf=False)
    f.set("start_open", 1)
    f.post(1, 0x20 + k, 1)                                                     # down before the metronome is there
    f.on(k)
    f.now += 2_000_000
    f.tick(3)
    f.post(1, 0x20 + k, 5)
    f.post(1, 0x20 + k, 2)
    f.tick(3)
    assert (data(f)["mode"], data(f)["run"], f.get(E.CTL)) == (0, 0, 0)


# ---- the settings ----

# What the field's 4 bits mean, for good: a unit may hold any of them. 0 is a setting nobody touched; 13 is FS11 picked
# by hand; the codes that mean nothing act as the default.
CODES = {0: 11, 1: 7, 2: 8, 3: 9, 4: 1, 5: 2, 6: 3, 7: 4, 8: 11, 9: 11, 10: 11, 11: 11, 12: 10, 13: 11, 14: 5, 15: 11}


@pytest.mark.parametrize("code", range(16))
def test_footswitch_codes_never_move(code):
    f = floor(False, perf=False)
    f.setting(58, 2, 0xA << 27 | code << 8 | 1 << 6)                          # word 58: Footswitch's bits, and On
    f.tick(len(metronome.STEPS))
    assert data(f)["enabled"] == 1 and data(f)["k"] == f.core()["k"] == CODES[code] - 1

def test_footswitch_choices_skip_fs6_and_tap():
    s = {x.key: x for x in metronome.SETTINGS_ALL}["metronome.switch"]
    assert s.choices == ("FS1", "FS2", "FS3", "FS4", "Default (FS11)", "FS7", "FS8", "FS9", "FS10", "FS11", "FS5")
    assert s.default == 4
    for name, k in zip(s.choices, metronome.SWITCH_KS, strict=True):
        assert re.search(r"FS(\d+)", name)[1] == str(k + 1), name
    f = floor(k=6)                                                             # FS7: value 5
    assert f.core()["k"] == 6 and data(f)["k"] == 6


def test_on_without_marker():
    f = floor()
    assert data(f)["marker"] == 1
    f.set("on", 2)                                                              # On, No Marker: still on
    f.tick()
    assert data(f)["marker"] == 0 and data(f)["enabled"] == 1 and f.core()["on"] == 1


# ---- Off ----

def test_off_passes_every_event():
    f = floor(perf=False)
    f.set("on", 0)
    f.tick()
    assert f.core()["on"] == 0 and f.site("post") == struct.pack("<I", E.LOOK_POST)
    n = len(f.got)
    seq = [(c, v) for c in range(0x14, 0x2D) for v in (1, 5, 2, 3)]
    for c, v in seq:
        f.post(1, c, v)
    assert f.got[n:] == [(1, c, v) for c, v in seq]


def test_off_while_down_and_the_status_block():
    f = floor()
    f.post(1, 0x24, 1)                                                          # held back
    f.set("on", 0)
    f.tick()
    st = f.status()
    assert st["mask"] == 0 and st["state"] & 0xFF00FFFF == 0
    assert st["tx"] == f.get(0x20009518) and f.site("tx") == f.stock[0x20009518]
    assert st["post"] == E.LOOK_POST
    n = len(f.got)
    f.post(1, 0x24, 2)
    f.post(1, 0x24, 3)
    assert f.got[n:] == [(1, 0x24, 2), (1, 0x24, 3)]                            # the lift reaches stock (a lone one)


# ---- a finger resting on the switch (touch codes 0x14+k) ----

HELD_TOUCH_ASKS = 0x28092920           # the first thing the listener asks once a held touch (5) may assign the switch


def touch_held(on, steps, late=False):
    """A touch of MK (late: only noticed after `steps`), `steps` (run()), then stock's long-touch event. -> does the
    listener go on to Bypass Assign."""
    f = floor(on)
    asked = []
    if not late:
        f.post(1, 0x14 + MK, 1)
    run(f, steps)
    if late:
        f.post(1, 0x14 + MK, 1)
    f.mu.mem_write(f.call(0x280928CC) + 4 + 2 * MK, b"\x02")                  # the function table: MK a stomp switch
    f.setting(0x11, 2, 1)                                                     # touch select on

    def ask(u, a, s, _):                                                      # (answered no: nothing more happens)
        asked.append(u.reg_read(UC_ARM_REG_R0))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    f.mu.hook_add(UC_HOOK_CODE, ask, begin=HELD_TOUCH_ASKS, end=HELD_TOUCH_ASKS)
    f.post(1, 0x14 + MK, 5)
    return f, bool(asked)


def test_touched_tap_is_stock():
    off, on = floor(False), floor(True)
    for f in (off, on):
        f.post(1, 0x14 + MK, 1)
    r_off, r_on = (run(f, (1, ("us", 300_000), 2, 3)) for f in (off, on))
    assert r_on == r_off and data(on)["replays"] == 1


def test_held_touch_assigns_only_without_a_press():
    assert touch_held(False, ())[1] and touch_held(True, ())[1]               # a touch alone: stock's Bypass Assign
    assert not touch_held(False, (1,))[1]                                     # pressed as well: stock does not ask
    f, asked = touch_held(True, (1,))                                         # the press held back, the mode not open yet
    assert data(f)["mode"] == 0 and not asked
    f, asked = touch_held(True, (1,), late=True)                              # its touch noticed after the press: the same
    assert data(f)["mode"] == 0 and not asked
    assert touch_held(True, (1, 2, 3), late=True)[1]                          # let go, then touched: stock's
    for steps in ((1, ("us", 700_000)), (1, ("us", 700_000), 2)):             # MK held (and let go): only the mode opens
        f, asked = touch_held(True, steps)
        assert data(f)["mode"] == 1 and not asked, steps
