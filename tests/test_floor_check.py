"""The Floor checks what arrived itself (helix-floor/floor/auto/floor_check.py, m4/floor_check.s): the module's machine code in the
emulator, and floor_emmc.Writer, floor_check.same and a whole send with it, on floor_usb_sim's Floor, which runs the
bytes that are in its RAM (floor_cpu). With the stock firmware (HX_FLOOR_HXF) the requests go through its own
dispatcher and reply code."""
import json
import os
import random
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import msgpack
import pytest

pytest.importorskip("unicorn")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import floor_cpu  # noqa: E402
import floor_link_sim as sim  # noqa: E402
import test_floor_send_speed as speed  # noqa: E402
from test_floor_link_look import finished_like_one_send, fl  # noqa: E402
from test_floor_send_speed import AT, SLOTS, flip_in, floor, pieces, put, world  # noqa: E402,F401  (fixtures)

fc, em, fp = fl.floor_check, fl.fea.floor_emmc, fl.fea.floor_poke
hxu = speed.hx_ctl.hxu
M4 = Path(fc.__file__).resolve().parents[1] / "m4"
ENTRY = floor_cpu.ENTRY - sim.LO


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv("HX_FLOOR_CHECK", "1")


# ---- the machine code ---------------------------------------------------------------------------------------------------

class Rig:
    def __init__(self):
        self.state = sim.State()
        code = fc.module()
        self.write(fc.AT, code)
        self.cpu = floor_cpu.of(self.state)
        self.cpu.run(fc.AT + fc.ARM)
        self.own = zlib.crc32(code[:fc.MODULE])

    def write(self, addr, data):
        self.state.mem[addr - sim.LO:addr - sim.LO + len(data)] = data

    def request(self, addr, n, crc=0, magic=b"HXFC", own=None):
        req = magic + struct.pack("<6I", 77, addr, n, crc, self.own if own is None else own, 0)
        return req + struct.pack("<I", zlib.crc32(req))

    def ask(self, req, head=b"\xda\x00\x20"):
        return self.cpu.command(0x1234, head + req)

    def crc(self, addr, n, crc=0):
        status, got = self.ask(self.request(addr, n, crc))
        assert status == 0 and len(got) == fc.ANSWER, got
        assert struct.unpack_from("<4sI", got) == (b"HXFC", 77) and struct.unpack_from("<I", got, 12)[0] == self.own
        assert got[16:-4] == self.state.mem[em.STUB - sim.LO:][:fc.SLOTS_LEN]
        assert struct.unpack_from("<I", got, len(got) - 4)[0] == zlib.crc32(got[:-4])
        return struct.unpack_from("<I", got, 8)[0]


@pytest.fixture(scope="module")
def rig():
    return Rig()


def test_the_bytes_are_the_sources(tmp_path):
    assert (M4 / "floor_check.bin").read_bytes() == fc.CODE
    pytest.importorskip("ziglang")
    src = tmp_path / "floor_check.s"
    src.write_bytes((M4 / "floor_check.s").read_bytes())
    subprocess.run([sys.executable, str(M4.parent / "asm_live.py"), str(src)], check=True, capture_output=True)
    assert src.with_suffix(".bin").read_bytes() == fc.CODE


def test_its_place():
    assert len(fc.CODE) <= fc.TABLE_AT and len(fc.module()) == fc.MODULE + 32
    assert struct.unpack("<256I", fc.crc_table())[1] == zlib.crc32(b"\1") ^ zlib.crc32(b"\0")
    assert (fc.AT, fc.STOCK) == (floor_cpu.AT, floor_cpu.STOCK)
    assert em.STUB + 0x1000 < fc.AT and fc.AT + 0x1000 <= em.BUF


def test_known_values(rig):
    rig.write(em.BUF, b"123456789" + bytes(32))
    assert rig.crc(em.BUF, 9) == 0xCBF43926
    assert rig.crc(em.BUF, 0) == 0 and rig.crc(em.BUF, 0, 0x12345678) == 0x12345678
    assert rig.crc(em.BUF, 1) == 0x83DCEFB7


def test_every_short_length_and_start(rig):
    data = os.urandom(64)
    rig.write(em.BUF, data)
    for start in range(5):
        for n in range(0, 24):
            assert rig.crc(em.BUF + start, n) == zlib.crc32(data[start:start + n]), (start, n)


@pytest.mark.parametrize("n", [4095, 4096, 0x7FFF, 0x8000])
def test_lengths(rig, n):
    data = os.urandom(n)
    rig.write(em.BUF + 3, data)
    assert rig.crc(em.BUF + 3, n, 99) == zlib.crc32(data, 99)


def test_768000_bytes_in_a_chain(rig):
    data, at, crc = os.urandom(768000), 0x28800000, 0
    rig.write(at, data)
    for off in range(0, len(data), fc.CHUNK):
        crc = rig.crc(at + off, min(fc.CHUNK, len(data) - off), crc)
    assert crc == zlib.crc32(data)


def test_the_ends_of_sdram(rig):
    assert rig.crc(0x29FFFFFF, 1) == zlib.crc32(rig.state.mem[-1:])
    assert rig.crc(0x2A000000, 0) == 0


@pytest.mark.parametrize("addr,n", [(0x27FFFFFF, 1), (0x27FFFFFF, 2), (0x2A000000, 1), (0x29FFFFFF, 2), (0x29FF8001, 0x8000), (0, 0),
                                    (0x10000000, 4), (0x40000000, 4), (0xE000E000, 4), (0xFFFFFFFF, 1), (0xFFFFFFF0, 0x8000),
                                    (0x28000000, 0x8001), (0x28000000, 0xFFFFFFFF), (0x29000000, 0x80000000)])
def test_bad_ranges(rig, addr, n):
    assert rig.ask(rig.request(addr, n)) == (255, {0x6F: -203})


def test_what_is_no_request(rig):
    good = rig.request(em.BUF, 4)
    for head in (b"\xda\x00\x20", b"\xc5\x00\x20", b"\xd9\x20", b"\xc4\x20"):
        assert rig.ask(good, head)[0] == 0
    bad = [(good[:-1] + bytes([good[-1] ^ 1]), b"\xd9\x20"), (bytes([good[0] ^ 1]) + good[1:], b"\xd9\x20"),
           (rig.request(em.BUF, 4, magic=b"HXFD"), b"\xd9\x20"), (good[:-1], b"\xd9\x20"), (good[:-1], b"\xda\x00\x20"), (good, b"\xd9\x21"),
           (good, b"\xda\x01\x20"), (good, b"\xdb\x00\x20"), (b"", b"\xc0"), (b"", b"\xda"), (b"", b"\xd9\x20")]
    for req, head in bad:
        assert rig.ask(req, head) == (255, {0x6F: -201}), (req.hex(), head)
    for head in (b"\xda\x00\x20", b"\xd9\x20"):              # (cut off, its last byte still there behind the end)
        assert rig.ask(good, head)[0] == 0 and rig.ask(good[:-1], head) == (255, {0x6F: -201}), head
    assert rig.ask(rig.request(em.BUF, 4, own=1)) == (255, {0x6F: -202})


def test_nothing_is_read_after_an_error(rig):
    rig.write(em.BUF, b"".join(struct.pack("<3I", em.BUF + 1024 + 512 * k, 0x400000 + k, 1) for k in range(70)) + bytes(12))
    rig.write(em.RESULT, bytes(4))
    rig.state.fail, rig.cpu.reads = {0x400000 + 40: -5}, []
    for group in range(3):
        rig.cpu.run(fc.AT + fc.READ_GROUP, group)
    assert rig.cpu.reads == [0x400000 + k for k in range(41)]
    assert struct.unpack_from("<i", rig.state.mem, em.RESULT - sim.LO)[0] == -5
    rig.state.fail = {}


def test_how_long_a_request_is(rig):
    """The instructions of the longest range (the time on the Floor's own processor is not known from here)."""
    import unicorn
    seen = []
    h = rig.cpu.mu.hook_add(unicorn.UC_HOOK_CODE, lambda *a: seen.append(1), begin=fc.AT, end=fc.AT + fc.MODULE)
    rig.crc(em.BUF, fc.CHUNK)
    rig.cpu.mu.hook_del(h)
    assert len(seen) < 18 * fc.CHUNK // 4 + 11000


# ---- putting it on the Floor ----------------------------------------------------------------------------------------------

@pytest.fixture
def poke(floor):                                            # noqa: F811
    p = fp.Poke()
    p.enable_bulk()
    floor.counts.clear()
    floor.called.clear()
    yield p
    p.close()


@pytest.fixture
def armed(floor, poke):                                     # noqa: F811
    assert fc.start(poke) and poke.checker and poke.check_note is None
    assert floor.counts["windows"] == 2 and floor.called == [fc.AT + fc.ARM]
    floor.counts.clear()
    floor.called.clear()
    return poke


def written(floor, spans):                                  # noqa: F811
    return all(floor.state.sectors(s, len(d) // 512) == d for s, d in spans)


def goes_on_with_windows(floor, p, why):                    # noqa: F811
    """Not in use, and a write works as without it."""
    assert p.checker is None and why in p.check_note
    asked, spans = floor.asked, pieces(2, 8)
    floor.counts.clear()
    put(p, spans)
    assert written(floor, spans) and floor.counts["windows"] == 3 and floor.asked == asked


@pytest.mark.parametrize("at", [0, 100, 0x178, 0x240, fc.TABLE_AT, fc.MODULE - 1, fc.MODULE])
def test_a_damaged_upload_is_never_run(floor, poke, at):    # noqa: F811
    floor.damage = flip_in(fc.AT + at, fc.AT + at + 1)
    assert not fc.start(poke)
    assert not floor.called and not floor.asked and floor.state.mem[ENTRY:ENTRY + 20] == bytes(20)
    goes_on_with_windows(floor, poke, "did not arrive intact")


def test_an_unknown_firmware(floor, poke):                  # noqa: F811
    floor.state.firmware = False
    assert not fc.start(poke)
    assert floor.state.mem[ENTRY:ENTRY + 20] == bytes(20) and not floor.asked
    goes_on_with_windows(floor, poke, "a firmware it does not know")


@pytest.mark.parametrize("entry", [(0x280F0001, 0x280F0101, 0), (0, 0, 0x280F0101), (0x280F77FD, 0x280F0101, 0),
                                   (0, 0x280F0101, 0), (0x280F77FD, fc.AT + 1, 0x280F0101), (0x280F0101, fc.AT + 1, 0)])
def test_a_command_of_someone_elses(floor, poke, entry):    # noqa: F811
    was = struct.pack("<5I", 0x1D, *entry, 0)
    floor.state.mem[ENTRY:ENTRY + 20] = was
    assert not fc.start(poke) and not floor.asked and floor.state.mem[ENTRY:ENTRY + 20] == was
    goes_on_with_windows(floor, poke, "another's")


def test_the_call_that_switches_it_on_is_lost(floor, poke):  # noqa: F811
    floor.calls_lost = True
    assert not fc.start(poke) and not floor.asked
    floor.calls_lost = False
    goes_on_with_windows(floor, poke, "it did not run")


def test_first_answers_are_compared_with_a_window(floor, poke, monkeypatch):    # noqa: F811
    real = fc.Check._window
    monkeypatch.setattr(fc.Check, "_window", lambda self: real(self)[:-700000] + bytes(700000))
    floor.state.mem[em.BUF - sim.LO:em.LOOK_A - sim.LO] = os.urandom(em.LOOK_A - em.BUF)
    assert not fc.start(poke)
    goes_on_with_windows(floor, poke, "not what a window shows")


def test_a_session_after_another_uploads_and_looks_again(floor, armed):     # noqa: F811
    assert fc.start(armed) and floor.counts["windows"] == 2 and floor.called == [fc.AT + fc.ARM]


def test_left_out(floor, poke, monkeypatch):                # noqa: F811
    monkeypatch.setenv("HX_FLOOR_CHECK", "0")
    assert not fc.start(poke) and not floor.counts["requests"]


def cli(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, "argv", ["floor_check.py", *args])
    try:
        fc.main()
        code = 0
    except SystemExit as e:
        code = e.code
    return code, capsys.readouterr().out


def test_the_first_steps_by_hand(floor, monkeypatch, capsys):       # noqa: F811
    assert fc.ENTRY == floor_cpu.ENTRY
    code, out = cli(monkeypatch, capsys, "look")
    assert code == 1 and out.count("NO") == 3 and "is free: yes" in out
    for k, crc in enumerate(fc.STOCK_CRC):
        addr, n = struct.unpack_from("<2I", fc.CODE, fc.STOCK + 12 * k)
        if addr >= sim.LO:
            floor.state.mem[addr - sim.LO:addr - sim.LO + n] = floor_cpu.same_crc(n, crc)
    assert cli(monkeypatch, capsys, "look")[0] == 0 and not floor.called and not floor.counts["bulk"]
    code, out = cli(monkeypatch, capsys, "put")
    assert code == 0 and "has not been run" in out and floor.called == [sim.BULK_AT + sim.BULK_SET]
    code, out = cli(monkeypatch, capsys, "try")
    assert code == 0 and out.count("right") == 8 and "WRONG" not in out and "the same bytes" in out and "refused" in out
    assert not floor.state.writes
    floor.state.put(0x400000, os.urandom(56 * 8 * 512))
    code, out = cli(monkeypatch, capsys, "read")
    assert code == 0 and out.endswith("the same\n") and not floor.state.writes


# ---- the writes ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sectors", [1, 450, 512])
def test_no_window_a_piece(floor, armed, sectors):          # noqa: F811
    spans, done = pieces(4, sectors), []
    put(armed, spans, done.append)
    assert written(floor, spans) and done == [0, 1, 2, 3] and floor.counts["windows"] == 0
    assert floor.called == [em.SLOTS[k % 2] for k in range(4)]
    assert floor.asked == 4 + 4 * (1 + -(-sectors * 512 // fc.CHUNK))
    assert set(floor.bulk_frames) == {1} and floor.counts["waits"] == 0


def test_a_result_is_known_at_once(floor, armed):           # noqa: F811
    done = []
    w = em.Writer(armed, done.append)
    w.write(AT, bytes(512), "a")
    assert done == ["a"] and w.last is None


@pytest.mark.parametrize("piece", [0, 1, 2])
@pytest.mark.parametrize("at", [0, 28, em.RESULT - em.STUB])
def test_a_damaged_stub_is_never_called(floor, armed, piece, at):               # noqa: F811
    slot, done = em.SLOTS[piece % 2], []
    floor.damage = flip_in(slot + at, slot + at + 1, nth=piece // 2 + 1)
    with pytest.raises(SystemExit, match="stub did not arrive intact"):
        put(armed, pieces(4, 8), done.append)
    assert len(floor.called) == len(floor.state.writes) == piece and done == list(range(piece))


@pytest.mark.parametrize("at", [0, 20000, 450 * 512 - 1])
def test_damaged_data_is_never_written(floor, armed, at):   # noqa: F811
    spans, done = pieces(4, 450), []
    floor.damage = flip_in(em.BUF + at, em.BUF + at + 1, nth=3)
    with pytest.raises(SystemExit, match="data did not arrive intact"):
        put(armed, spans, done.append)
    assert floor.state.writes == [(s, 450) for s, _ in spans[:2]] and done == [0, 1]
    assert floor.counts["windows"] == 1, "the window decides"


@pytest.mark.parametrize("bad", [0, 2, 3])
def test_a_failed_write_stops_before_the_next(floor, armed, bad):               # noqa: F811
    spans, done = pieces(4, 8), []
    floor.state.fail = {spans[bad][0]: -5}
    with pytest.raises(SystemExit, match=f"write {spans[bad][0]:#x} x 8: error -5"):
        put(armed, spans, done.append)
    assert done == list(range(bad)) and len(floor.called) == bad + 1


def test_a_stub_that_does_not_run(floor, armed):            # noqa: F811
    floor.calls_lost, done = True, []
    with pytest.raises(SystemExit, match="did not run"):
        put(armed, pieces(2, 8), done.append)
    assert not done and len(floor.called) == 1


@pytest.mark.parametrize("pattern", [0x55555555, 0xAAAAAAAA])
def test_a_restart_during_a_write(floor, armed, pattern):   # noqa: F811
    """Nothing of ours is run after it, and the piece is not taken for written."""
    floor.on_call = lambda f, addr: f.restart(pattern)
    done = []
    with pytest.raises(SystemExit, match="not known to be written"):
        put(armed, pieces(2, 8), done.append)
    assert not done and len(floor.called) == 1 and armed.checker is None


def test_a_restart_between_two_pieces(floor, armed):        # noqa: F811
    spans, done = pieces(3, 8), []
    w = em.Writer(armed, done.append)
    w.write(*spans[0], 0)
    floor.restart()
    with pytest.raises(SystemExit, match="did not arrive intact: not written"):
        w.write(*spans[1], 1)
    assert done == [0] and len(floor.called) == 1 and "-45" in armed.check_note


def test_a_restart_before_the_stub_is_called(floor, armed):  # noqa: F811
    """While the data's CRC is asked."""
    n = floor.asked
    floor.answer = lambda *got: floor.restart() or got if floor.asked == n + 2 else got
    with pytest.raises(SystemExit, match="not written"):
        put(armed, pieces(1, 450))
    assert not floor.called and not floor.state.writes


@pytest.mark.parametrize("at", [fc.STOCK + 8, fc.TABLE_AT + 40, fc.MODULE - 1])
def test_another_program_used_its_place(floor, armed, at):  # noqa: F811
    spans = pieces(4, 40)
    w = em.Writer(armed)
    w.write(*spans[0])
    floor.state.mem[fc.AT - sim.LO + at] ^= 0x10
    for span in spans[1:]:
        w.write(*span)
    w.finish()
    assert written(floor, spans) and armed.checker is None and "-20" in armed.check_note
    assert floor.counts["windows"] == 4


def test_another_programs_stub_is_not_taken_for_ours(floor, armed):             # noqa: F811
    def other(f, addr):
        f.state.mem[em.STUB - sim.LO:em.STUB - sim.LO + 44] = em.stub(0x400000, 8)
        struct.pack_into("<i", f.state.mem, em.RESULT - sim.LO, 4096)
    floor.on_call, done = other, []
    with pytest.raises(SystemExit, match="not known to be written"):
        put(armed, pieces(2, 8), done.append)
    assert not done and len(floor.called) == 1


def test_a_lost_answer_stops_the_send(floor, armed, monkeypatch):               # noqa: F811
    monkeypatch.setattr(fc, "TIMEOUT", 0.3)
    done = []
    w = em.Writer(armed, done.append)
    w.write(AT, bytes(512), 0)
    floor.answer = lambda *got: None
    with pytest.raises(hxu.ProtocolError):
        w.write(AT + 1, bytes(512), 1)
    assert done == [0] and len(floor.called) == 1


def test_the_answer_after_a_write_is_lost(floor, armed, monkeypatch):           # noqa: F811
    monkeypatch.setattr(fc, "TIMEOUT", 0.3)
    floor.answer = lambda *got: got if not floor.called else None
    done = []
    with pytest.raises(hxu.ProtocolError):
        put(armed, pieces(2, 1), done.append)
    assert not done and len(floor.called) == 1


def forged(raw):
    return raw[:-4] + struct.pack("<I", zlib.crc32(raw[:-4]))


ODD = {
    "refused": lambda s, r: (255, {0x6F: -45}),
    "nil": lambda s, r: (0, None),
    "a number": lambda s, r: (0, 0),
    "short": lambda s, r: (0, r[:-1]),
    "one bit": lambda s, r: (0, r[:40] + bytes([r[40] ^ 1]) + r[41:]),
    "another request's": lambda s, r: (0, forged(r[:4] + bytes([r[4] ^ 1]) + r[5:])),
    "another module's": lambda s, r: (0, forged(r[:12] + bytes([r[12] ^ 1]) + r[13:])),
    "another kind's": lambda s, r: (0, forged(b"HXPH" + r[4:])),
    "a wrong CRC": lambda s, r: (0, forged(r[:8] + bytes([r[8] ^ 1]) + r[9:])),
}


@pytest.mark.parametrize("odd", ODD)
@pytest.mark.parametrize("damaged", [False, True])
def test_an_odd_answer_leaves_it_to_the_windows(floor, armed, odd, damaged):    # noqa: F811
    """At the second piece's data: a window decides, for it and for all after it."""
    spans, done = pieces(4, 40), []
    w = em.Writer(armed, done.append)
    w.write(*spans[0], 0)
    floor.answer, asked = ODD[odd], floor.asked
    if damaged:
        floor.damage = flip_in(em.BUF + 900, em.BUF + 901)
        with pytest.raises(SystemExit, match="data did not arrive intact"):
            w.write(*spans[1], 1)
        assert done == [0] and floor.state.writes == [(spans[0][0], 40)]
        return
    for k in (1, 2, 3):
        w.write(*spans[k], k)
    w.finish()
    assert written(floor, spans) and done == [0, 1, 2, 3] and floor.counts["windows"] == 4 and floor.asked == asked + 1


# ---- the card compared on the Floor ---------------------------------------------------------------------------------------

def test_same(floor, armed):                                # noqa: F811
    rng = random.Random(3)
    spans = [(0x400000 + 700 * k, os.urandom(512 * rng.choice([1, 1, 1, 8, 13]))) for k in range(300)]
    spans += [(0x4E0000, os.urandom(400 * 512))]
    for s, d in spans:
        floor.state.put(s, d)
    assert fc.same(armed, spans) and floor.counts["windows"] == 0
    assert not floor.state.writes and armed.checker
    for k in (0, 31, 32, 299, 300):
        s, d = spans[k]
        floor.state.put(s, d[:-1] + bytes([d[-1] ^ 1]))
        assert not fc.same(armed, spans), k
        assert fc.start(armed)
        assert fl.differs(armed, spans) == (s, d), "the windows name it"
        floor.state.put(s, d)
        assert fc.start(armed) and fl.differs(armed, spans) is None


@pytest.mark.parametrize("n", [1, 31, 32, 33, 64, fc.ENTRIES])
def test_same_counts_its_groups(floor, armed, n):           # noqa: F811
    spans = [(0x400000 + k, os.urandom(512)) for k in range(min(n, 480))]
    for s, d in spans:
        floor.state.put(s, d)
    assert fc.same(armed, spans)
    assert sum(a == fc.AT + fc.READ_GROUP for a in floor.called) == -(-len(spans) // fc.GROUP)


def test_same_does_not_believe_what_was_there(floor, armed):  # noqa: F811
    """A read that fails, or does not run, while the place it reads to holds the very bytes already."""
    spans = [(0x400000 + k, os.urandom(512)) for k in range(40)]
    for s, d in spans:
        floor.state.put(s, d)
    assert fc.same(armed, spans)
    floor.state.fail = {spans[3][0]: -5}
    assert not fc.same(armed, spans)
    floor.state.fail = {}
    assert fc.start(armed) and fc.same(armed, spans)
    floor.calls_lost = True
    assert not fc.same(armed, spans)


def test_a_damaged_list_is_never_read(floor, armed):        # noqa: F811
    floor.damage = flip_in(em.BUF + 4, em.BUF + 5)
    assert not fc.same(armed, [(0x400000, bytes(512))]) and not floor.called


# ---- a whole send -------------------------------------------------------------------------------------------------------

def test_a_whole_send(world, floor):                        # noqa: F811
    code, events = world.send(SLOTS)
    assert code == 0, events[-1]
    finished_like_one_send(world, SLOTS)
    assert events[-1]["check"] == "floor"
    assert floor.counts["windows"] == 1                     # what is there, and the upload of the command
    floor.counts.clear()
    speed.plug(world)
    code, events = world.send(SLOTS)
    assert code == 0 and events[-1]["sent"] == 0


def test_a_send_on_a_firmware_it_does_not_know(world, floor):    # noqa: F811
    floor.state.firmware = False
    code, events = world.send(SLOTS)
    assert code == 0 and events[-1]["check"] == "windows"
    finished_like_one_send(world, SLOTS)


def test_a_restart_in_mid_send_and_the_next_goes_on(world, floor):              # noqa: F811
    def restart(f, addr):
        if len(f.state.writes) == 6:
            f.restart()
    floor.on_call = restart
    code, events = world.send(SLOTS)
    assert code == 1 and "not known to be written" in events[-1]["message"] and speed.partial(world) == 4
    speed.go_on(world, 4)


def test_through_hx_edits_link(world):                      # noqa: F811
    world.bridge()
    code, events = world.send(SLOTS)
    assert code == 0 and events[-1]["check"] == "floor", events[-1]


# ---- the stock firmware's own dispatcher and reply --------------------------------------------------------------------------

def image(tmp_path_factory, name):
    path = os.environ.get(name)
    if not path:
        pytest.skip(f"{name} is not set")
    root = Path(__file__).resolve().parents[1]
    out = tmp_path_factory.mktemp("check") / "s0.l6ia"
    subprocess.run([sys.executable, str(root / "tools" / "hxf.py"), "unpack", path, str(out)], check=True, capture_output=True)
    import stage_main as sm
    return sm.Image(sm.pa.get_entry_swapped(sm.pa.load_l6ia_from_any(str(out))[0], 0))


@pytest.fixture(scope="module")
def stock(tmp_path_factory):
    return image(tmp_path_factory, "HX_FLOOR_HXF")


class StockFloor:
    """The stock program: the dispatcher 0x280ee2a8 with a request's bytes, down to what it writes to the stream."""
    STREAM, VTABLE, SESSION, BYTES = 0x20004000, 0x20004800, 0x20004900, 0x20005001

    def __init__(self, image):
        import unicorn
        from unicorn import arm_const as a
        self.a = a
        mu = self.mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
        for base, size in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
            mu.mem_map(base, size)
        for _, p, n, d, _ in image.segs:
            mu.mem_write(d, bytes(image.b[p:p + n]))
        self.stubs = {0x281567E0: "lock", 0x281569F8: "unlock", 0x28109CE8: "log", 0x20000200: "write", 0x20000210: "flush",
                      0x10089148: "lock", 0x10089168: "unlock", 0x281569A8: "task", 0x1000504C: "read", 0x10005194: "never"}
        self.out, self.locks = [], []
        mu.mem_write(self.STREAM, struct.pack("<I", self.VTABLE))
        mu.mem_write(self.STREAM + 0x500, struct.pack("<H", 6))
        mu.mem_write(self.VTABLE, struct.pack("<4I", 0, 0x20000201, 0, 0x20000211))
        mu.hook_add(unicorn.UC_HOOK_CODE, self.hook)
        mu.reg_write(a.UC_ARM_REG_SP, 0x100011E0)           # the end of the reset code: a build's parts are copied out of
        mu.emu_start(0x10000115, 0x1000011C)                # the data's place, then that is cleared
        self.run(0x280ED488)                                # (the replies' heads, as the start sets them up)

    def hook(self, mu, pc, size, _):
        name, a = self.stubs.get(pc), self.a
        if not name:
            return
        assert name != "never", "the sector write"
        r0, r1, r2 = (mu.reg_read(r) for r in (a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2))
        if name == "write":
            self.out.append(bytes(mu.mem_read(r1, r2)))
        elif name in ("lock", "unlock"):
            self.locks.append(name)
        elif name == "read":
            mu.mem_write(r0, struct.pack("<I", r1) * (128 * r2))
        mu.reg_write(a.UC_ARM_REG_R0, r2 if name == "write" else 0)
        mu.reg_write(a.UC_ARM_REG_PC, mu.reg_read(a.UC_ARM_REG_LR))

    def run(self, addr, *args):
        a, mu = self.a, self.mu
        for reg, v in zip((a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3), args):
            mu.reg_write(reg, v)
        mu.reg_write(a.UC_ARM_REG_SP, 0x2007F000)
        mu.reg_write(a.UC_ARM_REG_LR, 0x20000101)
        mu.emu_start(addr | 1, 0x20000100, count=5_000_000)
        assert mu.reg_read(a.UC_ARM_REG_PC) == 0x20000100
        return mu.reg_read(a.UC_ARM_REG_R0)

    def request(self, seq, params, cmd=fc.CMD):
        """As hx_ctl.Channel.request sends it and reads the answer."""
        body = msgpack.packb({0x66: seq, 0x64: cmd, 0x65: params}, use_bin_type=False)
        self.mu.mem_write(self.BYTES, body)
        self.mu.mem_write(self.SESSION, struct.pack("<HHI", 1, 6, len(body)) + bytes(24))
        self.out, self.locks = [], []
        self.run(0x280EE2A8, self.STREAM, self.BYTES, len(body), self.SESSION)
        assert self.locks in (["lock", "unlock"], ["lock", "lock", "unlock", "unlock"])      # (a build's reply lock)
        msg = b"".join(self.out)
        zero, svc, n = struct.unpack_from("<HHI", msg)
        assert (zero, svc, n) == (0, 6, len(msg) - 8)
        rep = msgpack.unpackb(msg[8:], raw=True, strict_map_key=False)
        assert rep[0x66] == seq
        return rep[0x67], rep[0x68]


@pytest.mark.firmware
@pytest.mark.parametrize("name", ["HX_FLOOR_HXF", "HX_FLOOR_BUILT_HXF"])
def test_through_the_dispatcher(tmp_path_factory, name):
    """The stock file's, and an HX Unbound build's."""
    f = StockFloor(image(tmp_path_factory, name))
    req = Rig.request
    rig = type("R", (), {"own": zlib.crc32(fc.module()[:fc.MODULE])})()
    assert f.request(5, req(rig, em.BUF, 4)) == (255, {0x6F: -45}), "stock, or a Floor after a restart"
    f.mu.mem_write(fc.AT, fc.module())
    f.run(fc.AT + fc.ARM)
    verdict = struct.unpack("<i4I", f.mu.mem_read(fc.VERDICT, 20))
    assert verdict == (1, 0, 0, 0, 0), "the stock code is as listed and the command free"
    data = os.urandom(fc.CHUNK)
    f.mu.mem_write(em.BUF, data)
    f.mu.mem_write(em.STUB, bytes(range(196)))
    for seq, n in ((1, 0), (127, 1), (128, 4095), (0xFFFF, fc.CHUNK)):
        status, got = f.request(seq, req(rig, em.BUF, n))
        assert status == 0 and struct.unpack_from("<4s3I", got) == (b"HXFC", 77, zlib.crc32(data[:n]), rig.own)
        assert got[16:-4] == bytes(range(196)) and len(got) == fc.ANSWER
    for r, code in ((req(rig, 0x40000000, 4), -203), (b"x" * 32, -201), (None, -201), (req(rig, em.BUF, 4, own=9), -202)):
        assert f.request(9, r) == (255, {0x6F: code})
    assert f.request(10, None, cmd=0x1F) == (255, {0x6F: -45}), "the other free commands are as they were"
    f.mu.mem_write(em.BUF, struct.pack("<6I", em.BUF + 512, 0x400000, 2, em.BUF + 1536, 0x400009, 1) + bytes(12))
    f.mu.mem_write(em.RESULT, bytes(4))
    f.run(fc.AT + fc.READ_GROUP, 0)
    assert struct.unpack("<I", f.mu.mem_read(em.RESULT, 4))[0] == 1
    assert bytes(f.mu.mem_read(em.BUF + 512, 1536)) == struct.pack("<I", 0x400000) * 256 + struct.pack("<I", 0x400009) * 128


@pytest.mark.firmware
def test_a_start_clears_the_command_table(stock):
    """The start-up code zeroes this range: its two ends are the literals at 0x10000190 (loaded at 0x10000114), the loop is
    at 0x10000144."""
    lo, hi = struct.unpack("<2I", stock.rd(0x10000190, 8))
    assert lo <= floor_cpu.TABLE and floor_cpu.TABLE + 20 * 0x7C <= hi
