"""write_many's chain run as ARM Thumb code (unicorn), not as the sim reads it: the links' gate, their literals, and the
check. READ / WRITE are stand-ins at their real addresses that log the call and return what the test says: by default
what the Floor's do, 512 a sector (READ gave 512 for one sector on 2026-12-09; the first chain, which gated on 0,
stopped after its first read on every save while these stand-ins returned 0)."""
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "helix-floor", "floor", "auto"))
import floor_emmc  # noqa: E402

unicorn = pytest.importorskip("unicorn")
from unicorn import arm_const as A  # noqa: E402

CODE = 0x10005000                      # READ / WRITE's page
RAM = 0x29F00000
STACK = 0x20000000
RET = 0x30000000                       # the address the "PC's call" returns to: the run stops there
# The chain's link as it ran on Nick's Floor on 2026-12-09 (gate: the previous result == 0): kept to show the Floor's
# READ stops it, which the stand-ins returning 0 never did
OLD_CHAIN = struct.pack("<14H", 0xB510, 0x490B, 0x6808, 0x2800, 0xD106, 0x4804, 0x4904, 0x4A05, 0x4B05, 0x4798,
                        0x4905, 0x6008, 0xBD10, 0xBF00)


def floor(buf, sector, count):
    """READ / WRITE's success on the Floor."""
    return 512 * count


_UC = []        # one emulator for the module: unicorn's mem_map trips a (handled) access violation on Windows, which
                # pytest's faulthandler prints; mapping once keeps that to one print


class Cpu:
    def __init__(self, read=floor, write=floor):
        if not _UC:
            u = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
            u.mem_map(CODE, 0x1000)
            u.mem_map(RAM, 0x100000)
            u.mem_map(STACK - 0x10000, 0x10000)
            u.mem_map(RET, 0x1000)
            # READ / WRITE: bx lr, with r0 set by the hook below
            for fn in (floor_emmc.READ, floor_emmc.WRITE):
                u.mem_write(fn & ~1, struct.pack("<H", 0x4770))
            _UC.append([u, None])
        self.u, hook = _UC[0]
        if hook is not None:
            self.u.hook_del(hook)
        self.u.mem_write(RAM, bytes(0x100000))
        self.u.ctl_flush_tb()               # (code translated for an earlier test at the same address would run again)
        self.calls, self.answer = [], {floor_emmc.READ: read, floor_emmc.WRITE: write}
        _UC[0][1] = self.u.hook_add(unicorn.UC_HOOK_CODE, self._fn, begin=CODE, end=CODE + 0xFFF)

    def _fn(self, uc, addr, size, data):
        fn = addr | 1
        if fn in self.answer:
            args = [uc.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2)]
            self.calls.append((fn, *args))
            r = self.answer[fn]
            r = r(*args) if callable(r) else r
            uc.reg_write(A.UC_ARM_REG_R0, r & 0xFFFFFFFF)

    def put(self, addr, data):
        self.u.mem_write(addr, bytes(data))

    def word(self, addr):
        return struct.unpack("<i", self.u.mem_read(addr, 4))[0]

    def call(self, addr, arg=0):
        self.u.reg_write(A.UC_ARM_REG_R0, arg)
        self.u.reg_write(A.UC_ARM_REG_SP, STACK)
        self.u.reg_write(A.UC_ARM_REG_LR, RET | 1)
        self.u.emu_start(addr | 1, RET, count=20000000)


def test_a_link_calls_fn_with_its_literals_and_stores_the_result():
    c = Cpu()
    gate, result = RAM + 0x100, RAM + 0x104
    c.put(gate, struct.pack("<i", 0))
    c.put(result, struct.pack("<i", floor_emmc.PENDING))
    c.put(RAM, floor_emmc.link(0x29F20000, 0x400004, 3, floor_emmc.WRITE, result, gate))
    c.call(RAM)
    assert c.calls == [(floor_emmc.WRITE, 0x29F20000, 0x400004, 3)]
    assert c.word(result) == 3 * 512


def test_the_copy_of_memory():
    """floor_emmc.copy_stub: every word of the span and none past it, then its result word."""
    for length in (4, 8, 7168, 0x2000):
        c = Cpu()
        data = bytes(k * 7 & 0xFF for k in range(length))
        c.put(RAM + 0x60000, data + b"past")
        c.put(floor_emmc.BUF - 4, b"\x55" * (length + 8))
        c.put(floor_emmc.RESULT, struct.pack("<i", floor_emmc.PENDING))
        c.put(floor_emmc.COPY, floor_emmc.copy_stub(RAM + 0x60000, length))
        c.call(floor_emmc.COPY)
        assert bytes(c.u.mem_read(floor_emmc.BUF - 4, length + 8)) == b"\x55" * 4 + data + b"\x55" * 4
        assert c.word(floor_emmc.RESULT) == 1 and not c.calls
    for addr, length in ((RAM + 2, 4), (RAM, 6), (RAM, 0), (0x10000000, 4)):
        with pytest.raises(AssertionError):
            floor_emmc.copy_stub(addr, length)


def test_a_link_runs_after_any_success():
    for before in (0, 1, 512, 1024, floor_emmc.PENDING - 1):
        c = Cpu()
        gate, result = RAM + 0x100, RAM + 0x104
        c.put(gate, struct.pack("<i", before))
        c.put(result, struct.pack("<i", floor_emmc.PENDING))
        c.put(RAM, floor_emmc.link(0x29F20000, 0x400004, 1, floor_emmc.WRITE, result, gate))
        c.call(RAM)
        assert len(c.calls) == 1 and c.word(result) == 512, before
        assert floor_emmc.ok(before)


def test_the_old_link_stopped_after_the_floors_read():
    """What happened on the Floor: link 0 READ x 1 gave 512, the next link's gate was not 0, nothing more ran."""
    c = Cpu()
    gate, r0, r1 = RAM + 0x100, RAM + 0x104, RAM + 0x108
    c.put(gate, struct.pack("<3i", 0, floor_emmc.PENDING, floor_emmc.PENDING))
    old = [OLD_CHAIN + struct.pack("<6I", 0x29F20A00, 0x400000, 1, floor_emmc.READ, r0, gate),
           OLD_CHAIN + struct.pack("<6I", 0x29F20C00, 0x400004, 2, floor_emmc.READ, r1, r0)]
    for k, code in enumerate(old):
        c.put(RAM + 64 * k, code)
        c.call(RAM + 64 * k)
    assert c.word(r0) == 512 and c.word(r1) == floor_emmc.PENDING
    new = [floor_emmc.link(0x29F20A00, 0x400000, 1, floor_emmc.READ, r0, gate),
           floor_emmc.link(0x29F20C00, 0x400004, 2, floor_emmc.READ, r1, r0)]
    c.put(gate, struct.pack("<3i", 0, floor_emmc.PENDING, floor_emmc.PENDING))
    for k, code in enumerate(new):
        c.put(RAM + 0x400 + 64 * k, code)
        c.call(RAM + 0x400 + 64 * k)
    assert c.word(r0) == 512 and c.word(r1) == 1024


def test_a_link_fits_its_64_bytes():
    assert len(floor_emmc.link(0, 0, 0, 0, 0, 0)) <= 64 and floor_emmc.CHAIN_LIT % 4 == 0


def test_a_link_after_a_failed_one_does_not_run():
    for before in (-5, -1, floor_emmc.DIFFER, -0x80000000, floor_emmc.PENDING):
        c = Cpu()
        gate, result = RAM + 0x100, RAM + 0x104
        c.put(gate, struct.pack("<i", before))
        c.put(result, struct.pack("<i", floor_emmc.PENDING))
        c.put(RAM, floor_emmc.link(0x29F20000, 0x400004, 1, floor_emmc.WRITE, result, gate))
        c.call(RAM)
        assert c.calls == [] and c.word(result) == floor_emmc.PENDING


def test_an_error_is_stored_as_it_is():
    c = Cpu(write=-7)
    gate, result = RAM + 0x100, RAM + 0x104
    c.put(gate, struct.pack("<i", 0))
    c.put(RAM, floor_emmc.link(0x29F20000, 0x400004, 1, floor_emmc.WRITE, result, gate))
    c.call(RAM)
    assert c.word(result) == -7


def test_the_check_compares_word_by_word():
    for differ_at in (None, 0, 4, 508, 1020):
        c = Cpu()
        a, b = RAM + 0x1000, RAM + 0x2000
        data = bytes(range(256)) * 4
        other = bytearray(data)
        if differ_at is not None:
            other[differ_at] ^= 0x40
        c.put(a, data)
        c.put(b, other)
        same = RAM + 0x3000
        c.put(same, floor_emmc.SAME)
        gate, result = RAM + 0x100, RAM + 0x104
        c.put(gate, struct.pack("<i", 0))
        c.put(RAM, floor_emmc.link(a, b, len(data), same | 1, result, gate))
        c.call(RAM)
        assert c.word(result) == (0 if differ_at is None else floor_emmc.DIFFER), differ_at
        assert floor_emmc.ok(c.word(result)) == (differ_at is None)


class Ctl:
    pass


class Poke:
    """write_many's poke on the unicorn CPU: write_bulk / write into its RAM, call runs it, the peek window reads it."""

    def __init__(self, cpu):
        self.cpu, self.ctl, self.bulk = cpu, Ctl(), True

    def write_bulk(self, addr, data):
        self.cpu.put(addr, data)

    def call(self, addr):
        self.cpu.call(addr)


class Window:
    cpu = None

    def __init__(self, ctl):
        pass

    def window(self, addr):
        return bytes(self.cpu.u.mem_read(addr, floor_emmc.floor_peek.FRAME))

    def close(self):
        pass


def _run(monkeypatch, card, spans, expect, write=None, read_error=None):
    """write_many on the CPU, its card a dict sector -> 512 bytes. -> (the exception or None, the WRITE calls)."""
    def read(buf, sector, count):
        if read_error is not None and sector == read_error[0]:
            return read_error[1]
        c.put(buf, b"".join(card.get(sector + k, bytes(512)) for k in range(count)))
        return 512 * count

    def wrote(buf, sector, count):
        r = write(sector) if callable(write) else (512 * count if write is None else write)
        if r >= 0:
            data = bytes(c.u.mem_read(buf, count * 512))
            for k in range(count):
                card[sector + k] = data[k * 512:(k + 1) * 512]
        return r
    c = Cpu(read=read, write=wrote)
    Window.cpu = c
    monkeypatch.setattr(floor_emmc.floor_peek, "Peek", Window)
    try:
        floor_emmc.write_many(Poke(c), spans, expect)
        err = None
    except SystemExit as e:
        err = e
    return err, [call for call in c.calls if call[0] == floor_emmc.WRITE]


def test_write_many_on_the_cpu_writes_after_the_check(monkeypatch):
    card = {0x400000: b"H" * 512, 0x400004: b"a" * 512, 0x45FFF0: b"m" * 512}
    err, writes = _run(monkeypatch, card, [(0x400004, b"b" * 512), (0x45FFF0, b"n" * 512)],
                       [(0x400000, b"H" * 512), (0x400004, b"a" * 512), (0x45FFF0, b"m" * 512)])
    assert err is None, err
    assert [w[2] for w in writes] == [0x400004, 0x45FFF0]
    assert card[0x400004] == b"b" * 512 and card[0x45FFF0] == b"n" * 512


def test_write_many_on_the_cpu_writes_nothing_when_the_card_changed(monkeypatch):
    card = {0x400000: b"H" * 512, 0x400004: b"X" * 512}
    err, writes = _run(monkeypatch, card, [(0x400004, b"b" * 512)], [(0x400000, b"H" * 512), (0x400004, b"a" * 512)])
    assert isinstance(err, floor_emmc.NotWritten) and err.why == "changed"
    assert writes == [] and card[0x400004] == b"X" * 512


def test_write_many_on_the_cpu_stops_at_the_first_failed_span(monkeypatch):
    card = {}
    err, writes = _run(monkeypatch, card, [(0x400004, b"b" * 512), (0x400008, b"c" * 512), (0x45FFF0, b"n" * 512)], [],
                       write=lambda sector: -5 if sector == 0x400008 else 0)
    assert isinstance(err, floor_emmc.WriteFailed)
    assert err.written == [0] and err.not_written == [1, 2] and err.error == -5
    assert [w[2] for w in writes] == [0x400004, 0x400008]      # (the manifest's link never called WRITE)
    assert 0x45FFF0 not in card


def test_write_many_on_the_cpu_writes_the_first_save_of_2026_12_09(monkeypatch):
    """The save that failed on Nick's Floor (the dump of BUF): expect 0x400000 x 1 and 0x400004 x 2, write 0x400004 x 2."""
    card = {0x400000: b"H" * 512, 0x400004: b"a" * 512, 0x400005: b"b" * 512}
    err, writes = _run(monkeypatch, card, [(0x400004, b"c" * 1024)],
                       [(0x400000, b"H" * 512), (0x400004, b"a" * 512 + b"b" * 512)])
    assert err is None, err
    assert [w[2:] for w in writes] == [(0x400004, 2)] and card[0x400005] == b"c" * 512


def test_write_many_on_the_cpu_tells_a_read_error_from_a_changed_card(monkeypatch):
    card = {0x400000: b"H" * 512, 0x400004: b"a" * 512}
    err, writes = _run(monkeypatch, card, [(0x400004, b"b" * 512)], [(0x400000, b"H" * 512), (0x400004, b"a" * 512)],
                       read_error=(0x400004, -3))
    assert isinstance(err, floor_emmc.NotWritten) and err.why == "check-failed" and "error -3" in str(err)
    assert writes == [] and card[0x400004] == b"a" * 512


def test_write_many_on_the_cpu_counts_a_positive_write_as_written(monkeypatch):
    card = {}
    err, writes = _run(monkeypatch, card, [(0x400004, b"b" * 512), (0x45FFF0, b"n" * 1024)], [],
                       write=lambda sector: 7)
    assert err is None, err
    assert [w[2] for w in writes] == [0x400004, 0x45FFF0]
