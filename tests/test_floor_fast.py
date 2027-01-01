"""The picture send's code in the on-chip RAM a build leaves free (fast_room.py, m4/floor_unpack.s, auto/floor_unpack.py)."""
import os
import random
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import floor_cpu  # noqa: E402
import test_floor_send_speed as speed  # noqa: E402
import test_floor_unpack as unpack  # noqa: E402
from test_floor_send_speed import floor, poke, put, world  # noqa: E402,F401
from test_floor_unpack import fc, fu, em, pictures, written  # noqa: E402

M4 = unpack.M4
sys.path.insert(0, str(M4.parent))
import fast_room  # noqa: E402

PLACES = fu.PLACES
AT, SIDES = fu.PLACES[0][0], ((fu.PLACES[0][1][0], b"\x31" * fu.SIDE), (fu.PLACES[0][2][0], b"\x32" * fu.SIDE))


def chip(floor):                                            # noqa: F811
    return floor_cpu.of(floor.state).mu


TABLES = 0x4F8                          # (the code before them)


def holds(floor, at=AT):                                    # noqa: F811
    return bytes(chip(floor).mem_read(at, fu.FAST_SIZE))


@pytest.fixture(autouse=True)
def named(monkeypatch):
    for name in ("HX_FLOOR_FAST", "HX_FLOOR_PACK", "HX_FLOOR_CHECK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(fu, "PLACES", ((AT, *((at, 1) for at, _ in SIDES)), (AT, *((at, zlib.crc32(code)) for at, code in SIDES))))


@pytest.fixture(autouse=True)
def build(request):
    """(the test's Floor has that build: its code on both sides of the place)"""
    if "floor" in request.fixturenames:
        for at, code in SIDES:
            chip(request.getfixturevalue("floor")).mem_write(at, code)


@pytest.fixture
def armed(floor, poke):                                     # noqa: F811
    assert fc.start(poke) and fu.start(poke) and poke.unpacker.fast == AT and poke.fast_note is None
    assert isinstance(poke.unpacker.door, fu.Door)
    floor.counts.clear()
    floor.called.clear()
    return poke


def test_the_bytes_are_the_sources(tmp_path):
    pytest.importorskip("ziglang")
    for name, code in (("floor_go", fu.GO), ("floor_fast_look", fu.LOOK)):
        assert (M4 / f"{name}.bin").read_bytes() == code
        src = tmp_path / f"{name}.s"
        src.write_bytes((M4 / f"{name}.s").read_bytes())
        subprocess.run([sys.executable, str(M4.parent / "asm_live.py"), str(src)], check=True, capture_output=True)
        assert src.with_suffix(".bin").read_bytes() == code


def test_its_places():
    assert fu.FAST_SIZE == fast_room.SIZE and fu.SUM_AT < len(fu.CODE) == TABLES and TABLES + 2 * 68 + 576 + 64 == fu.FAST_SIZE
    assert fu.LOOK_AT + len(fu.LOOK) <= floor_cpu.UNPACK_END
    assert fu.GO_AT + len(fu.GO) <= fu.LOOK_AT
    for file, names in (("floor_unpack", {"TABLES": TABLES, "STEP": fu.STEP}),
                        ("floor_go", {"IMAGE": fu.AT, "WORDS": len(fu.CODE) // 4, "SUM": fu.SUM_AT}),
                        ("floor_check", {"UNPACKER": fu.AT, "UNPACKER_BYTES": len(fu.CODE), "GO_BYTES": len(fu.GO), "CARD_LO": em.WRITE_LO,
                                         "CARD_HI": 0x760000, "COUNT_MAX": em.MAX})):
        text = (M4 / f"{file}.s").read_text(encoding="utf-8")
        for name, value in names.items():
            assert f".equ {name}, {value:#x}" in text or f".equ {name}, {value} " in text, name


def runs(floor):                                            # noqa: F811
    """Where the processor starts what is in the fast place, as it goes: the list this returns."""
    import unicorn
    seen = []
    chip(floor).hook_add(unicorn.UC_HOOK_CODE, lambda mu, pc, *_: seen.append(pc - AT) if pc in (AT, AT + 4, AT + fu.SUM_AT) else None,
                         begin=AT, end=AT + fu.FAST_SIZE - 1)
    return seen


@pytest.mark.parametrize("later", [0, 1, 5, 40, 1000])
def test_pieces_go_by_it(floor, armed, later):              # noqa: F811
    floor.later = later
    spans, notes, seen = pictures(5), [], runs(floor)
    put(armed, spans, notes.append)
    assert written(floor, spans) and armed.unpacker.fast == AT and armed.checker and notes == [0, 1, 2, 3, 4]
    assert seen == ([4] * 4 + [fu.SUM_AT]) * 5 and [s for s, _ in floor.state.writes] == [s for s, _ in spans]
    assert floor.counts["windows"] == 0 and floor.called == []
    packed = sum(-(-(len(b) + 16) // 479) for _, d in spans for b in fu.blocks(d, em.BUF))
    assert floor.counts["requests"] <= packed + 5 * 5 + 1       # (five more a piece, and the peek window put back at the end)


def test_nothing_beside_its_place(floor, poke):             # noqa: F811
    chip(floor).mem_write(AT - 64, b"\x11" * 64)
    chip(floor).mem_write(AT + fu.FAST_SIZE, b"\x22" * 8)            # (up to the code after the free run)
    assert fc.start(poke) and fu.start(poke) and poke.unpacker.fast
    put(poke, pictures(2))
    assert holds(floor)[:TABLES] == fu.CODE
    assert bytes(chip(floor).mem_read(AT - 64, 64)) == b"\x11" * 64
    assert bytes(chip(floor).mem_read(AT + fu.FAST_SIZE, 8 + fu.SIDE)) == b"\x22" * 8 + SIDES[1][1]


@pytest.mark.parametrize("at", [0, 5, 0x3FF, 0x7FF])
def test_a_place_in_use_is_left_alone(floor, poke, at):     # noqa: F811
    chip(floor).mem_write(AT + at, b"\x01")
    before = holds(floor)
    assert fc.start(poke) and fu.start(poke)
    assert poke.unpacker.fast is None and poke.fast_note == "its place is not free"
    spans = pictures(2)
    put(poke, spans)
    assert written(floor, spans) and holds(floor) == before and fu.AT in floor.called and AT not in floor.called


def test_a_second_session_finds_its_own(floor, armed):      # noqa: F811
    assert fu.start(armed) and armed.unpacker.fast == AT


def test_a_piece_is_known_to_be_written_when_the_floor_said_so(floor, armed):      # noqa: F811
    floor.later = 1000
    spans, notes = pictures(4), []
    w = em.Writer(armed, notes.append)
    w.ahead(spans)
    for k, (sector, data) in enumerate(spans):
        w.write(sector, data, k)
        assert notes == list(range(len(floor.state.writes)))[:len(notes)] and len(floor.state.writes) <= k
    w.finish()
    assert notes == [0, 1, 2, 3] and written(floor, spans)


def test_no_second_port(floor, poke, monkeypatch):          # noqa: F811
    monkeypatch.setenv("HX_FLOOR_DOORS", "1")
    assert fc.start(poke) and fu.start(poke) and isinstance(poke.unpacker.door, fu.OneDoor)
    spans, notes = pictures(3), []
    put(poke, spans, notes.append)
    assert written(floor, spans) and notes == [0, 1, 2] and floor.counts["windows"] == 2 and set(floor.streams) == {0x1000, 0x1002}


def test_a_firmware_without_the_second_port(floor, poke, monkeypatch):      # noqa: F811
    monkeypatch.setattr(floor, "no_bridge", True)
    assert fc.start(poke) and fu.start(poke) and isinstance(poke.unpacker.door, fu.OneDoor)
    spans = pictures(2)
    put(poke, spans)
    assert written(floor, spans)


def test_blocks():
    noise = os.urandom(3 * fu.BLOCK // 2 + 512)
    for data in (noise, pictures(1)[0][1], pictures(1)[0][1][:fu.BLOCK] + noise, bytes(512)):
        out, at = bytearray(len(data)), 0
        for block in fu.blocks(data, em.BUF):
            magic, n, addr, size = struct.unpack_from("<4s3I", block)
            assert magic == fu.MAGIC and addr == em.BUF + at and len(block) <= fu.STAGE_END - fu.STAGE and size <= fu.BLOCK
            out[at:at + size] = zlib.decompress(block[16:16 + n], -15)
            at += size
        assert bytes(out) == data and at == len(data)


@pytest.mark.parametrize("later", [0, 7, 1000])
def test_what_does_not_pack_goes_stored(floor, armed, later):               # noqa: F811
    floor.later = later
    spans = [(s, os.urandom(len(d))) for s, d in pictures(2, 450)]
    put(armed, spans)
    assert written(floor, spans) and armed.unpacker.fast == AT


@pytest.mark.parametrize("on_chip", [True, False])
@pytest.mark.parametrize("at", [0, 200, fu.SUM_AT, len(fu.CODE) - 1])
def test_changed_code_is_never_run(floor, armed, at, on_chip):       # noqa: F811
    if on_chip:
        chip(floor).mem_write(AT + at, bytes([fu.CODE[at] ^ 1]))
    else:
        floor.state.mem[fu.AT - speed.sim.LO + at] ^= 1
    spans, seen = pictures(2), runs(floor)
    put(armed, spans)
    assert written(floor, spans) and not seen and armed.checker
    if on_chip:
        assert armed.unpacker and armed.unpacker.fast is None and fu.AT in floor.called
        assert armed.fast_note == "a piece was not as sent"
    else:
        assert armed.unpacker is None and fu.AT not in floor.called and armed.fast_note == "a piece was not as sent"


@pytest.mark.parametrize("at", [0, 4, 40, len(fu.GO) - 1])
def test_a_way_in_that_changed_is_never_run(floor, armed, at):              # noqa: F811
    floor.state.mem[fu.GO_AT - speed.sim.LO + at] ^= 1
    spans, seen = pictures(2), runs(floor)
    put(armed, spans)
    assert written(floor, spans) and not seen and armed.unpacker and armed.unpacker.fast is None
    assert armed.fast_note == "its code is not as sent"


@pytest.mark.parametrize("at", [0, 20, len(fu.GO) - 1])
def test_a_damaged_way_in_is_never_run(floor, poke, at):    # noqa: F811
    assert fc.start(poke)
    floor.damage = speed.flip_in(fu.GO_AT + at, fu.GO_AT + at + 1)
    assert fu.start(poke) and poke.unpacker.fast is None and poke.fast_note == "the way into it is not as sent"
    floor.damage = None
    spans = pictures(1)
    put(poke, spans)
    assert written(floor, spans) and poke.unpacker.fast is None


def test_a_write_that_fails(floor, armed):                  # noqa: F811
    spans, notes = pictures(3), []
    floor.state.fail = {spans[1][0]: -7}
    with pytest.raises(SystemExit, match="error -7"):
        put(armed, spans, notes.append)
    assert notes == [0] and floor.state.writes == [(spans[0][0], 512)]


def test_a_place_that_is_not_the_pictures(floor, armed):    # noqa: F811
    ask, crc = armed.checker.request, armed.unpacker.crc
    for sector, count in ((em.WRITE_LO - 1, 1), (0, 512), (0x75FFFF, 2), (0x760000, 1), (em.WRITE_LO, 513), (em.WRITE_LO, 0), (0xFFFFFFFF, 2),
                          (em.STORE_RESERVED[0], 1)):
        with pytest.raises(fc.Odd, match="-203"):           # (the Floor's own refusal)
            ask(fc.WRITE, sector, count, 0, crc)
    for stage in (0, fu.STAGE + 4, fu.STAGES[2] + 0xA000, em.BUF, AT):
        with pytest.raises(fc.Odd, match="-203"):
            ask(fc.UNPACK, stage, 0, 0, crc)
    assert not floor.state.writes


def test_only_the_piece_that_is_asked_for_is_written(floor, armed):         # noqa: F811
    data = os.urandom(4 * 512)
    armed.write_bulk(em.BUF, data)
    crc = fu.total(data)

    def w(*request):
        return armed.checker.request(fc.WRITE, *request)[0]
    assert w(em.WRITE_LO + 8, 4, crc ^ 1, armed.unpacker.crc) == w(em.WRITE_LO + 8, 3, crc, armed.unpacker.crc) == fc.DIFFERS
    assert w(em.WRITE_LO + 8, 4, crc, armed.unpacker.crc ^ 1) == fc.NO_UNPACKER and not floor.state.writes
    assert w(em.WRITE_LO + 8, 4, crc, armed.unpacker.crc) == fc.DONE and floor.state.sectors(em.WRITE_LO + 8, 4) == data


def test_place(floor, armed):                               # noqa: F811
    r, lo = random.Random(5), speed.sim.LO
    for n in [24, 31, 32, 440, *range(465, 510), 940, *range(945, 990), 5000]:
        for call in (0, fu.AT):              # (it finds no block)
            at, data = em.BUF + r.randrange(9), r.randbytes(n)
            floor.state.mem[em.BUF - lo:em.BUF - lo + 6000] = b"\xA5" * 6000
            floor.called.clear()
            before = floor.counts["requests"]
            armed.place(at, data, call)
            got = bytes(floor.state.mem[em.BUF - lo:em.BUF - lo + 6000])
            assert got == b"\xA5" * (at - em.BUF) + data + b"\xA5" * (6000 - n - at + em.BUF), n
            assert floor.called == [call] * bool(call) and floor.counts["requests"] - before <= n // 479 + 2


def test_a_damaged_upload_is_never_run(floor, poke):        # noqa: F811
    assert fc.start(poke)
    floor.damage = speed.flip_in(AT, AT + fu.FAST_SIZE)
    assert fu.start(poke) and poke.unpacker.fast is None and poke.fast_note == "its code is not as sent"
    floor.damage = None
    spans = pictures(1)
    put(poke, spans)
    assert written(floor, spans) and AT not in floor.called


def test_a_damaged_look_is_never_run(floor, poke):          # noqa: F811
    assert fc.start(poke)
    floor.damage = speed.flip_in(fu.LOOK_AT, fu.LOOK_AT + len(fu.LOOK))
    assert fu.start(poke) and poke.unpacker.fast is None and fu.LOOK_AT not in floor.called
    assert holds(floor) == bytes(fu.FAST_SIZE)


@pytest.mark.parametrize("later", [0, 7, 1000])
@pytest.mark.parametrize("stage", range(3))
@pytest.mark.parametrize("at", [0, 9, 400])
def test_a_damaged_block_is_sent_again(floor, armed, at, stage, later):     # noqa: F811
    floor.later = later
    floor.damage = speed.flip_in(fu.STAGES[stage] + at, fu.STAGES[stage] + at + 1)
    spans, notes = pictures(4), []
    put(armed, spans, notes.append)
    assert written(floor, spans) and armed.checker and notes == [0, 1, 2, 3] and (armed.unpacker is None or armed.unpacker.fast is None)


def test_left_out(floor, poke, monkeypatch):                # noqa: F811
    monkeypatch.setenv("HX_FLOOR_FAST", "0")
    assert fc.start(poke) and fu.start(poke) and poke.unpacker.fast is None and poke.fast_note == "HX_FLOOR_FAST=0"
    assert holds(floor) == bytes(fu.FAST_SIZE)


def test_the_sum(floor, armed):                             # noqa: F811
    r, mem = random.Random(4), floor.state.mem
    for n in (16, 32, 512, 0x8000, 0x40000):
        data = r.randbytes(n)
        at = em.LOOK_A - n
        mem[at - speed.sim.LO:at - speed.sim.LO + n] = data
        a, mu = floor_cpu.of(floor.state).a, chip(floor)
        mu.reg_write(a.UC_ARM_REG_R2, n)
        assert floor_cpu.of(floor.state).run(AT + fu.SUM_AT, 0, at) & 0xFFFFFFFF == fu.total(data)



def test_a_whole_send_leaves_the_same_on_the_card(world, floor):            # noqa: F811
    code, events = world.send(unpack.SLOTS)
    assert code == 0, events[-1]
    speed.finished_like_one_send(world, unpack.SLOTS)
    assert fu.AT not in floor.called


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("at", [0, fu.SIDE - 1])
def test_another_build(floor, poke, side, at):              # noqa: F811
    addr, code = SIDES[side]
    chip(floor).mem_write(addr + at, b"\x99")
    assert fc.start(poke) and fu.start(poke) and poke.unpacker.fast is None
    assert poke.fast_note == "no free place is known for this build" and holds(floor) == bytes(fu.FAST_SIZE)
    spans = pictures(1)
    put(poke, spans)
    assert written(floor, spans) and fu.AT in floor.called


def test_find():
    size, margin, side = fast_room.SIZE, fast_room.MARGIN, fast_room.SIDE
    start = 0x10012000
    data = b"\1" * 300 + bytes(400) + b"\2" * 300 + bytes(size + margin + 40) + b"\3" * side
    end = start + len(data) - side
    at, low, high = fast_room.find(data, start, end)
    assert at % 16 == 0 and end - 16 < at + size <= end and not any(data[at - start - margin:at - start + size])
    assert low == [start + 1000 - side, zlib.crc32(b"\2" * side)] and high == [end, zlib.crc32(b"\3" * side)]
    assert fast_room.find(data, start, end - 32)[0] == at - 32, "zeros past the hole's end are not its"
    assert fast_room.find(b"\1" * side + bytes(size + margin - 1) + b"\1" * side, start, start + side + size + margin - 1) is None
    assert fast_room.find(b"\1" * 600, start, start + 344) is None
    assert side == fu.SIDE


@pytest.mark.parametrize("k, mix", enumerate(["SMNLFIV"]))
def test_the_places_are_the_builds(k, mix):
    """The images the page's references are made from (helix-floor/scripts/builder_references.py), where they are."""
    path = M4.parents[2] / "build" / "references" / f"Helix_Floor_v3.80.0_UNBOUND_{mix}.hxf"
    if not path.exists():
        pytest.skip("no built image here")
    at, low, high = fast_room.of(str(path))
    assert (at, tuple(low), tuple(high)) == PLACES[k], "floor_unpack.PLACES needs this build's place"


def test_shared():
    a, b, c = (os.urandom(512 * 40) for _ in range(3))
    white = b"\xff" * 512 * 60
    one, two = (0x400000, a + white + b), (0x500000, c + a + white + c + b[512 * 30:])
    three = (0x600000, white + b)
    got = fu.shared([one, two, three])
    assert got == [[], [(40, 100, 0x400000), (140, 40, 0)], [(0, 100, 0x400000 + 40)]]
    assert fu.shared([(0x400000, white + white)]) == [[]]
    assert fu.shared([(0x400000, a + a[:512 * 15])]) == [[]]


@pytest.mark.parametrize("later", [0, 3, 1000])
def test_what_repeats_is_copied_by_the_floor(floor, armed, later):          # noqa: F811
    floor.later = later
    a, b, c = (os.urandom(512 * 100) for _ in range(3))
    spans = [(0x400000, a + b + b), (0x400200, c + a), (0x400300, bytes(512) + b + c)]
    sizes = floor.counts["requests"]
    notes = []
    w = em.Writer(armed, notes.append)
    w.ahead(spans)
    for k, (sector, data) in enumerate(spans):
        w.write(sector, data, k)
    w.finish()
    assert written(floor, spans) and notes == [0, 1, 2] and armed.unpacker.fast == AT
    assert floor.counts["requests"] - sizes < 3 * 51200 // 479 + 60


def test_a_copy_of_what_changed_on_the_card_is_noticed(floor, armed):       # noqa: F811
    a, b = os.urandom(512 * 100), os.urandom(512 * 20)
    spans, notes = [(0x400000, a), (0x400200, b), (0x400300, b + a)], []
    w = em.Writer(armed, notes.append)
    w.ahead(spans)
    for k, (sector, data) in enumerate(spans):
        if k == 2:
            while armed.unpacker.running:
                armed.unpacker.turn(True)
            floor.state.put(0x400000 + 50, bytes(512))
        w.write(sector, data, k)
    w.finish()
    assert notes == [0, 1, 2] and armed.unpacker is not None and armed.unpacker.fast is None
    assert floor.state.sectors(0x400300, 120) == b + a


def test_a_source_that_was_not_sent_is_not_used(floor, armed):              # noqa: F811
    a = os.urandom(512 * 100)
    w = em.Writer(armed)
    w.ahead([(0x400000, a), (0x400300, a)])
    w.write(0x400300, a, 0)
    w.finish()
    assert floor.state.sectors(0x400300, 100) == a and armed.unpacker.fast == AT


def test_a_copy_stays_in_its_place(floor, armed):           # noqa: F811
    for words in ((0x400000, 0, 0), (0x400000, 513, 0), (0x400000, 1, 512), (0x400000, 2, 511), (0x3FFFFF, 1, 0), (512, 1, 0), (0x760000, 1, 0),
                  (0x75FFFF, 2, 0), (0xFFFFFFFF, 2, 0), (0, 2, 1), (5, 1, 5), (511, 1, 0), (0x400000, 0xFFFFFFFF, 1), (0x400000, 2, 0xFFFFFFFF)):
        with pytest.raises(fc.Odd, match="-203"):
            armed.checker.request(fc.COPY, *words, 0)
    floor.state.fail = {0x400000: -5}
    assert armed.checker.request(fc.COPY, 0x400000, 1, 0, 0)[0] == (1 << 32) - 5
