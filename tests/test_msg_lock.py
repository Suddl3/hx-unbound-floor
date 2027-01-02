"""stage_msg_lock.py: stock's own link code runs in unicorn (an emulator) with two tasks, stock and fixed.

The port is a stand-in that notes every write and then lets the other task run, as the real one does while it copies and while it waits for
room. Stock must let a second message into the first one's writes, the fix never; and with the fix every function must still send the same
bytes, return the same value and leave the same registers. The tasks and the switch between them are stand-ins too; the mutex is stock's.

Needs unicorn and HX_FLOOR_HXF, the stock file."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "helix-floor", "floor"))
import stage_msg_lock as fix  # noqa: E402

CLIENTS = (fix.CLIENT_1 - 0xA4A8, fix.CLIENT_1)
CONSTRUCT = 0x1000F154
SEND = [4 * k for k in range(fix.N) if 4 * k not in (fix.RECEIVE, fix.HOLD)]
# free places for the test. ARGS is low, so that it can be a pointer and a length (8 KB) at once
ARGS, VTABLE, STUBS, STACKS, TASKS = 0x2000, 0x2100, 0x3000, 0x30000000, 0x30010000
WRITE, READ, STREAM, END = STUBS, STUBS + 4, STUBS + 8, STUBS + 12
SPIN, AGAIN = 0x1008922E, 0x10089228                     # the mutex's wait: not ready yet; where it looks again
ENTER, LEAVE, MODE, HEAD, CURRENT = 0x100891B8, 0x100891C8, 0x100891D0, 0x100896A8, 0x100896B4     # the RTOS's
PENDSV = 0xE000ED04
_e0 = []


def stock_e0():
    path = os.environ.get("HX_FLOOR_HXF")
    if not path:
        pytest.skip("HX_FLOOR_HXF is not set")
    pytest.importorskip("unicorn")
    if not _e0:
        _e0.append(fix.pa.get_entry_swapped(fix.pa.load_l6ia_from_any(path)[0], 0))
    return _e0[0]


def fixed_e0():
    return fix.apply(stock_e0())[0]


class Floor:
    """Tasks that call the DSP clients' functions. line: [(DSP, task, the write's length, its first bytes)]"""

    def __init__(self, e0):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
        from unicorn import arm_const as c
        self.c, self.uc = c, Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.regs = [getattr(c, f"UC_ARM_REG_R{i}") for i in range(13)] + [
            c.UC_ARM_REG_SP, c.UC_ARM_REG_LR, c.UC_ARM_REG_PC, c.UC_ARM_REG_XPSR]
        u = self.uc
        for at, n in ((0, 0x4000), (0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x400000), (STACKS, 0x20000),
                      (PENDSV & ~0xFFF, 0x1000)):
            u.mem_map(at, n)
        for _, at, n, dst, _ in fix.stage_main.segments(e0):
            u.mem_write(dst, bytes(e0[at:at + n]))
        u.mem_write(ARGS, struct.pack("<I", VTABLE) + struct.pack("<I", 3) * 63)
        u.mem_write(VTABLE, struct.pack("<2I", STREAM | 1, WRITE | 1))
        for k, client in enumerate(CLIENTS):             # the client's constructor and its port
            port = ARGS + 0x200 + 0x20 * k
            self.word(port, port + 8)
            u.mem_write(port + 8, struct.pack("<3I", READ | 1, WRITE | 1, WRITE | 1))
            self.plain(CONSTRUCT, client, 0)
            self.word(client + 4, port)
        self.tasks, self.now, self.line = [], 0, []
        for at, what in ((WRITE, self.write), (READ, self.wait), (STREAM, self.stream), (SPIN, self.blocked), (ENTER, 0), (LEAVE, 0),
                         (MODE, 0), (HEAD, lambda: TASKS), (CURRENT, lambda: TASKS + 0x40 * self.now)):
            u.hook_add(UC_HOOK_CODE, self.stub, what, at, at + 1)

    def word(self, at, v=None):
        if v is None:
            return struct.unpack("<I", self.uc.mem_read(at, 4))[0]
        self.uc.mem_write(at, struct.pack("<I", v))

    def plain(self, fn, *args):
        for r, v in zip(self.regs, args):
            self.uc.reg_write(r, v)
        self.uc.reg_write(self.c.UC_ARM_REG_SP, STACKS + 0x1000)
        self.uc.reg_write(self.c.UC_ARM_REG_LR, END | 1)
        self.uc.emu_start(fn | 1, END, count=1000)

    def function(self, dsp, off):
        """through the client's table, as every sender calls it"""
        return self.word(self.word(CLIENTS[dsp]) + off)

    # -- the stand-ins
    def stub(self, uc, at, size, what):
        r = what() if callable(what) else what
        if r is not None:
            uc.reg_write(self.regs[0], r)
            uc.reg_write(self.c.UC_ARM_REG_PC, uc.reg_read(self.c.UC_ARM_REG_LR))

    def dsp(self):
        return (self.uc.reg_read(self.regs[0]) - ARGS - 0x200) // 0x20

    def write(self):
        at, n = self.uc.reg_read(self.regs[1]), self.uc.reg_read(self.regs[2])
        self.line.append((self.dsp(), self.now, n, bytes(self.uc.mem_read(at, min(n, 16)))))
        self.uc.reg_write(self.regs[0], n)               # its return, and then another task
        self.uc.reg_write(self.c.UC_ARM_REG_PC, self.uc.reg_read(self.c.UC_ARM_REG_LR))
        self.uc.emu_stop()

    def wait(self):                                      # the port's read: no message ever comes
        self.tasks[self.now]["waits"] = True
        self.uc.emu_stop()

    def stream(self):
        n = self.uc.reg_read(self.regs[2])
        self.uc.mem_write(self.uc.reg_read(self.regs[1]), bytes([0xA0 + self.now]) * n)
        return n

    def blocked(self):                                   # the task waits for a mutex: on with another one
        self.uc.reg_write(self.c.UC_ARM_REG_PC, AGAIN | 1)
        self.uc.emu_stop()

    # -- the tasks
    def add(self, fn, *args, stack=(ARGS, ARGS)):
        k = len(self.tasks)
        regs = [*args] + [ARGS] * (4 - len(args)) + [0x77770000 + i for i in range(4, 13)]
        sp = STACKS + 0x2000 * (k + 1) + 0x1000
        self.uc.mem_write(sp, struct.pack("<2I", *stack))
        self.uc.mem_write(TASKS + 0x40 * k, bytes(0x40))
        self.word(TASKS + 0x40 * k + 0x14, 2)            # ready (bit 1)
        if k:
            self.word(TASKS + 0x40 * (k - 1) + 0x2C, TASKS + 0x40 * k)
        self.tasks.append(dict(state=regs + [sp, END | 1, fn | 1, 1 << 24], was=regs[4:] + [sp], done=False, waits=False))

    def run(self, first=0, steps=4000):
        """Until nothing can run: a task runs until a write, a wait or its end; then the next ready one."""
        self.now = first - 1
        for _ in range(steps):
            ready = [k for k, t in enumerate(self.tasks) if not t["done"] and not t["waits"] and self.word(TASKS + 0x40 * k + 0x14) & 2]
            if not ready:
                return
            self.now = next((k for k in ready if k > self.now), ready[0])
            t = self.tasks[self.now]
            for r, v in zip(self.regs, t["state"]):
                self.uc.reg_write(r, v)
            self.uc.emu_start(t["state"][15] | 1, END)
            t["state"] = [self.uc.reg_read(r) for r in self.regs]
            t["done"] = t["state"][15] & ~1 == END
        raise AssertionError("it never ends")


def whole(line):
    """Does every task's message arrive in one piece on each DSP's line?"""
    for dsp in (0, 1):
        tasks = [t for d, t, _, _ in line if d == dsp]
        if sum(a != b for a, b in zip(tasks, tasks[1:])) + 1 > len(set(tasks)) and tasks:
            return False
    return True


def stream_args(f, dsp):
    return f.function(dsp, fix.MSG11), CLIENTS[dsp], ARGS, ARGS, ARGS      # the captures' message: 8 KB in pieces of 512


def test_every_function_sends_the_same():
    """Alone: the same writes, the same return value, and the caller's registers, stack pointer and mutexes as before."""
    stock, fixed = stock_e0(), fixed_e0()
    for dsp in (0, 1):
        for off in SEND:
            got = []
            for e0 in (stock, fixed):
                f = Floor(e0)
                f.add(f.function(dsp, off), CLIENTS[dsp], stack=(ARGS + 4, ARGS + 8))
                f.run()
                t = f.tasks[0]
                assert t["done"] and t["state"][4:12] + [t["state"][13]] == t["was"][:8] + [t["was"][9]], hex(off)
                got.append((t["state"][0], f.line))
                assert f.line and all(d == dsp for d, *_ in f.line), hex(off)
            assert got[0] == got[1], hex(off)
            assert not any(f.uc.mem_read(fix.module()[3], 16)), hex(off)


@pytest.mark.parametrize("first", (0, 1))
def test_a_second_message_waits(first):
    """The captures' message and each of the others at the same DSP: mixed on stock, never with the fix."""
    mixed = {}
    for name, e0 in (("stock", stock_e0()), ("fixed", fixed_e0())):
        mixed[name] = 0
        for dsp in (0, 1):
            for off in SEND:
                f = Floor(e0)
                f.add(*stream_args(f, dsp))
                f.add(f.function(dsp, off), CLIENTS[dsp])
                f.run(first)
                assert all(t["done"] for t in f.tasks), (name, hex(off))
                mixed[name] += not whole(f.line)
    print(mixed)
    assert mixed["fixed"] == 0
    assert mixed["stock"] >= 2 * len(SEND) - 2           # (one function writes once: as the first it is always whole)


def test_three_tasks():
    f = Floor(fixed_e0())
    for off in (fix.MSG11, 0x18, 0x6C):
        f.add(f.function(1, off), CLIENTS[1], ARGS, ARGS, ARGS)
    f.run()
    assert all(t["done"] for t in f.tasks) and whole(f.line)


def test_the_other_dsp_does_not_wait():
    """A long message to DSP 0 holds up nothing for DSP 1."""
    f = Floor(fixed_e0())
    f.add(*stream_args(f, 0))
    f.add(f.function(1, 0x18), CLIENTS[1])
    f.run()
    last = max(k for k, (d, *_) in enumerate(f.line) if d == 1)
    assert whole(f.line) and last < len(f.line) - 5


def test_the_receiver_holds_nothing():
    """A task waits for a message from the DSP, for ever here; the senders still get through."""
    f = Floor(fixed_e0())
    f.add(f.function(0, fix.RECEIVE), CLIENTS[0], ARGS)
    f.add(*stream_args(f, 0))
    f.run()
    assert f.tasks[0]["waits"] and not f.tasks[0]["done"] and f.tasks[1]["done"]


def test_only_these_places_change():
    a, b = fix.stage_main.Image(stock_e0()), fix.stage_main.Image(fixed_e0())
    for _, at, n, dst, _ in fix.stage_main.segments(a.b):
        x, y = a.b[at:at + n], b.b[at:at + n]
        for k in range(n):
            if x[k] != y[k]:
                va = dst + k
                assert fix.CODE <= va < fix.CODE + fix.ROOM or fix.LITERAL <= va < fix.LITERAL + 4, hex(va)
    fix.check(fixed_e0())
    with pytest.raises(AssertionError):
        fix.check(stock_e0())
    with pytest.raises(AssertionError):
        fix.apply(fixed_e0())


def test_a_feeder_that_calls_by_address_goes_through_it_too():
    im = fix.stage_main.Image(stock_e0())
    im.wr(0x1000F16C + 0x1400, struct.pack("<I", 0x1000E5A5))      # (any word of the segment)
    new, at = fix.apply(bytes(im.b))
    assert at == [0x1000F16C + 0x1400]
    got = struct.unpack("<I", fix.stage_main.Image(new).rd(at[0], 4))[0]
    assert got == fix.module()[1][fix.MSG11]


def test_nothing_else_uses_the_table():
    """The stock table's address is in one place, and no code calls or names one of its functions but the table."""
    e0 = stock_e0()
    im = fix.stage_main.Image(e0)
    b = bytes(im.b)
    assert b.count(struct.pack("<I", fix.TABLE)) == 1
    for off in SEND:
        assert b.count(im.rd(fix.TABLE + off, 4)) == 1, hex(off)
