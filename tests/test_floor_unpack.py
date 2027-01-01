"""A picture send's pieces go to the Floor packed (helix-floor/floor/auto/floor_unpack.py, m4/floor_unpack.s): the machine code in
the emulator with only its own two ranges mapped, and floor_emmc.Writer and a whole send with it on floor_usb_sim's Floor."""
import os
import random
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

pytest.importorskip("unicorn")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import floor_cpu  # noqa: E402
import test_floor_send_speed as speed  # noqa: E402
from test_floor_link_look import finished_like_one_send, fl  # noqa: E402
from test_floor_send_speed import SLOTS, floor, pieces, poke, put, world  # noqa: E402,F401  (fixtures)

fu, fc, em = fl.floor_unpack, fl.floor_check, fl.fea.floor_emmc
M4 = Path(fu.__file__).resolve().parents[1] / "m4"
ROOM = fu.STAGE_END - fu.STAGE - 16
RET = 0x20000100
LENS, TABLES = 0x29F0BA00, (0x4F8, 0x800)                  # what it writes beside the buffer: LENS, and TABLES in its own place


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv("HX_FLOOR_CHECK", "1")
    monkeypatch.setenv("HX_FLOOR_PACK", "1")


# ---- the machine code ---------------------------------------------------------------------------------------------------

class Rig:
    """The code, readable; the packed block's place, readable; the buffer, writable; a stack. All else faults."""
    def __init__(self):
        import unicorn as u
        from unicorn import arm_const as a
        self.a, mu = a, u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB | u.UC_MODE_MCLASS)
        self.mu, self.u = mu, u
        mu.mem_map(fu.AT, 0x1000)
        mu.hook_add(u.UC_HOOK_MEM_WRITE, self.wrote, begin=fu.AT, end=fu.AT + 0xFFF)
        mu.mem_write(fu.AT, fu.CODE)
        mu.mem_map(fu.STAGE, fu.STAGE_END - fu.STAGE, u.UC_PROT_READ)
        mu.mem_map(em.BUF, em.LOOK_A - em.BUF, u.UC_PROT_READ | u.UC_PROT_WRITE)
        mu.mem_map(0x20000000, 0x10000)

    def wrote(self, mu, access, at, n, *_):
        if not (fu.AT + TABLES[0] <= at and at + n <= fu.AT + TABLES[1] or LENS <= at and at + n <= LENS + 320):
            self.beside.append(hex(at))

    def run(self, block):
        self.beside = []
        a, mu = self.a, self.mu
        keep = [getattr(a, f"UC_ARM_REG_R{k}") for k in range(4, 12)]
        for k, reg in enumerate(keep):
            mu.reg_write(reg, 0x1111 * (k + 1))
        mu.mem_write(fu.STAGE, block)
        mu.reg_write(a.UC_ARM_REG_R0, 0x1234)
        mu.reg_write(a.UC_ARM_REG_SP, 0x20008000)
        mu.reg_write(a.UC_ARM_REG_LR, RET | 1)
        mu.emu_start(fu.AT | 1, RET, count=30_000_000)
        assert mu.reg_read(a.UC_ARM_REG_PC) == RET, "it did not end"
        assert not self.beside
        assert mu.reg_read(a.UC_ARM_REG_SP) == 0x20008000
        assert [mu.reg_read(r) for r in keep] == [0x1111 * (k + 1) for k in range(8)], "a register is not kept"
        return mu.reg_read(a.UC_ARM_REG_R0)

    def unpacks(self, body, data, at=em.BUF):
        self.mu.mem_write(em.BUF, b"\xA5" * (em.LOOK_A - em.BUF))
        done = self.run(head(body, at, len(data)))
        all_of_it = bytes(self.mu.mem_read(em.BUF, em.LOOK_A - em.BUF))
        off = at - em.BUF
        assert set(all_of_it[:off]) <= {0xA5} and set(all_of_it[off + len(data):]) <= {0xA5}, "written beside its place"
        return done == 1 and all_of_it[off:off + len(data)] == data


def head(body, at, n, packed=None, magic=b"HXFZ"):
    return magic + struct.pack("<3I", len(body) if packed is None else packed, at, n) + body


def deflate(data, strategy=zlib.Z_FIXED, level=6):
    z = zlib.compressobj(level, zlib.DEFLATED, -15, 9, strategy)
    return z.compress(data) + z.flush()


@pytest.fixture(scope="module")
def rig():
    return Rig()


def test_the_bytes_are_the_sources(tmp_path):
    assert (M4 / "floor_unpack.bin").read_bytes() == fu.CODE
    pytest.importorskip("ziglang")
    src = tmp_path / "floor_unpack.s"
    src.write_bytes((M4 / "floor_unpack.s").read_bytes())
    subprocess.run([sys.executable, str(M4.parent / "asm_live.py"), str(src)], check=True, capture_output=True)
    assert src.with_suffix(".bin").read_bytes() == fu.CODE


def test_its_places():
    assert fc.AT + 0x1000 <= fu.AT and fu.AT + len(fu.CODE) <= fu.STAGE < fu.STAGE_END <= em.BUF
    assert (fu.AT, fu.LOOK_AT) == (floor_cpu.UNPACK, fu.AT + 0x900) and LENS >= fu.LOOK_AT + 0x40
    text = (M4 / "floor_unpack.s").read_text(encoding="utf-8")
    for name, value in (("STAGE", fu.STAGE), ("STAGE_END", fu.STAGE_END), ("BUF", em.BUF), ("BUF_END", em.LOOK_A)):
        assert f".equ {name}, {value:#x}\n" in text


@pytest.mark.parametrize("kind", ["picture", "background"])
@pytest.mark.parametrize("n", [1, 2, 3, 511, 512, 0x8000, 0x10000])
def test_pictures(rig, kind, n):
    data = fu.made_up(kind, n)
    assert rig.unpacks(deflate(data), data)


@pytest.mark.parametrize("strategy", [zlib.Z_DEFAULT_STRATEGY, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE, zlib.Z_FIXED])
@pytest.mark.parametrize("memory", [1, 9])
def test_a_blocks_own_codes(rig, strategy, memory):
    r = random.Random(5)
    for n in (1, 40, 3000, 65536):
        for data in (fu.made_up("picture", n), fu.made_up("background", n), bytes(r.choice(b"abcdefghij") for _ in range(n)),
                     bytes(min(255, int(r.expovariate(0.1))) for _ in range(n)), bytes(n)):
            z = zlib.compressobj(9, zlib.DEFLATED, -15, memory, strategy)      # (little memory: many blocks)
            body = z.compress(data) + z.flush()
            assert len(body) > ROOM or rig.unpacks(body, data)


def test_every_length_and_distance(rig):
    r = random.Random(2)
    for distance in [*range(1, 40), 255, 256, 257, 4096, 24577, 32768 - 262, 32000]:
        seed = r.randbytes(distance)
        data = seed
        for n in r.sample(range(3, 259), 6) + [3, 4, 10, 11, 257, 258]:
            data += (data[-distance:] * (n // distance + 1))[:n] + r.randbytes(1)
        assert rig.unpacks(deflate(data, level=9), data), distance


def test_every_byte_and_stored_blocks(rig):
    every = bytes(range(256)) * 3
    assert rig.unpacks(deflate(every), every)
    noise = random.Random(3).randbytes(30000)
    for body in (deflate(noise), deflate(noise, level=0), deflate(noise, level=1)):
        assert rig.unpacks(body, noise)
    z = zlib.compressobj(6, zlib.DEFLATED, -15, 9, zlib.Z_FIXED)        # several blocks, some of them stored and empty
    body = b"".join(z.compress(every[k:k + 100]) + z.flush(zlib.Z_SYNC_FLUSH) for k in range(0, len(every), 100)) + z.flush()
    assert rig.unpacks(body, every)


def test_the_last_byte_of_the_buffer(rig):
    data = fu.made_up("picture", 5000)
    for at in (em.LOOK_A - len(data), em.BUF + 1, em.BUF + 3):
        assert rig.unpacks(deflate(data), data, at)


def test_what_it_refuses(rig):
    data = fu.made_up("picture", 5000)
    body, n = deflate(data), len(data)
    for block in (head(body, em.BUF, n, magic=b"HXFC"), head(body, em.BUF - 1, n), head(body, em.LOOK_A - n + 1, n),
                  head(body, em.LOOK_A + 1, 0), head(body, 0xFFFFFFFF, n), head(body, em.BUF, 0xFFFFFFFF), head(body, em.BUF, n - 1),
                  head(body, em.BUF, n + 1), head(body, em.BUF, n, ROOM + 1), head(body, em.BUF, n, 0xFFFFFFFF),
                  head(body, em.BUF, n, len(body) - 1), head(body, em.BUF, n, 0)):
        assert rig.run(block) == 0
    assert rig.run(head(body, em.BUF, n)) == 1


def test_damaged_blocks_stay_in_their_place(rig):
    """A read or write outside the mapped ranges raises, and one that never ends fails: whatever the block holds."""
    r, ends = random.Random(4), {0: 0, 1: 0}
    for _ in range(2500):
        data = fu.made_up(r.choice(("picture", "background")), 3000)[r.randrange(500):r.randrange(600, 3000)]
        body = bytearray(deflate(data, r.choice((zlib.Z_FIXED, zlib.Z_DEFAULT_STRATEGY)), r.choice((0, 1, 6))))
        how = r.random()
        if how < 0.5:
            for _ in range(r.randrange(1, 5)):
                body[r.randrange(len(body))] ^= 1 << r.randrange(8)
        elif how < 0.7:
            del body[r.randrange(len(body)):]
        else:
            body = r.randbytes(r.randrange(1, 2000))
        at = r.choice((em.BUF, em.BUF + 1, em.LOOK_A - len(data)))
        ends[rig.run(head(bytes(body), at, len(data) + r.choice((0, 0, 1, 70000)), r.choice((None, None, None, ROOM))))] += 1
    assert ends[0] > 1500


def test_how_long_a_block_is(rig):
    """Below what the check takes for its longest range: the editor's task is held no longer than by that."""
    seen = []
    rig.mu.ctl_flush_tb()                       # (code that ran before is not counted otherwise)
    h = rig.mu.hook_add(rig.u.UC_HOOK_CODE, lambda *a: seen.append(1))
    for kind in ("picture", "background"):
        data = fu.made_up(kind, fu.BLOCK)
        assert rig.unpacks(deflate(data), data)
        assert len(seen) < 24 * fu.BLOCK, kind    # (20 a byte take 31 ms on the Floor, as long as the check's longest range)
        seen.clear()
    rig.mu.hook_del(h)


# ---- packing --------------------------------------------------------------------------------------------------------------

def test_packed():
    data = fu.made_up("picture", fu.BLOCK)
    block = fu.packed(data, em.BUF)
    assert len(block) < len(data) // 2
    magic, n, at, size = struct.unpack_from("<4s3I", block)
    assert (magic, at, size) == (b"HXFZ", em.BUF, len(data)) and zlib.decompress(block[16:16 + n], -15) == data
    assert not any(block[16 + n:])
    assert fu.packed(os.urandom(fu.BLOCK), em.BUF) is None and fu.packed(os.urandom(512), em.BUF) is None


def test_no_last_chunk_goes_byte_by_byte():
    chunk = em.floor_poke.BULK_CHUNK
    for n in range(2000, 2000 + 4 * 600, 7):
        block = fu.packed(fu.made_up("background", n), em.BUF)
        assert block is None or not 0 < len(block) % chunk < fu.TAIL


# ---- on the Floor -----------------------------------------------------------------------------------------------------------

@pytest.fixture
def armed(floor, poke):                                     # noqa: F811
    assert fc.start(poke) and fu.start(poke) and poke.unpacker and poke.unpack_note is None
    floor.counts.clear()
    floor.called.clear()
    return poke


def pictures(n, sectors=512):
    return [(s, fu.made_up("picture", len(d) - 512) + os.urandom(512)) for s, d in pieces(n, sectors)]


def written(floor, spans):                                  # noqa: F811
    return all(floor.state.sectors(s, len(d) // 512) == d for s, d in spans)


def test_pieces_go_packed(floor, armed):                    # noqa: F811
    spans = pictures(3)
    put(armed, spans)
    assert written(floor, spans) and armed.unpacker and armed.checker
    assert floor.called.count(fu.AT) == 3 * 4 and floor.counts["windows"] == 0


def test_what_does_not_pack_goes_as_it_is(floor, armed):    # noqa: F811
    spans = pieces(2, 200)
    put(armed, spans)
    assert written(floor, spans) and armed.unpacker and fu.AT not in floor.called


@pytest.mark.parametrize("at", [0, 100, len(fu.CODE) - 1])
def test_damaged_code_is_never_run(floor, armed, at):       # noqa: F811
    floor.state.mem[fu.AT - speed.sim.LO + at] ^= 1
    spans = pictures(2)
    put(armed, spans)
    assert written(floor, spans) and fu.AT not in floor.called
    assert armed.unpacker is None and "not as sent" in armed.unpack_note and armed.checker


def test_a_damaged_upload_is_never_run(floor, poke):        # noqa: F811
    assert fc.start(poke)
    floor.damage = speed.flip_in(fu.AT, fu.AT + len(fu.CODE))
    assert not fu.start(poke) and poke.unpacker is None and poke.checker
    floor.damage = None
    spans = pictures(1)
    put(poke, spans)
    assert written(floor, spans) and fu.AT not in floor.called


@pytest.mark.parametrize("at", [5, 13, 16])
def test_damage_that_changes_no_byte_unpacked(floor, armed, at):            # noqa: F811
    """(A longer count of packed bytes, or something after the last code: what arrived is right, so it is used.)"""
    floor.damage = speed.flip_in(fu.STAGE + at, fu.STAGE + at + 1)
    spans = pictures(2)
    put(armed, spans)
    assert written(floor, spans) and armed.checker


@pytest.mark.parametrize("at", [0, 9, 400])
def test_a_damaged_block_is_sent_again_as_it_is(floor, armed, at):          # noqa: F811
    floor.damage = speed.flip_in(fu.STAGE + at, fu.STAGE + at + 1)
    spans = pictures(2)
    put(armed, spans)
    assert written(floor, spans) and armed.unpacker is None and armed.checker and floor.called.count(fu.AT) == 4
    assert armed.unpack_note == "a piece did not unpack as sent"


def test_without_the_floors_check(floor, poke):             # noqa: F811
    assert not fu.start(poke) and poke.unpacker is None and poke.unpack_note


def test_the_check_goes_out_of_use(floor, armed):           # noqa: F811
    fc.drop(armed, "a try")
    spans = pictures(2)
    put(armed, spans)
    assert written(floor, spans) and armed.unpacker is None and fu.AT not in floor.called


def test_left_out(floor, poke, monkeypatch):                # noqa: F811
    monkeypatch.setenv("HX_FLOOR_PACK", "0")
    assert fc.start(poke) and not fu.start(poke) and poke.unpack_note == "HX_FLOOR_PACK=0"


def test_by_hand(floor, monkeypatch, capsys):               # noqa: F811
    monkeypatch.setattr(sys, "argv", ["floor_unpack.py", "try"])
    fu.main()
    said = capsys.readouterr().out
    assert said.count("right") == 2 and "WRONG" not in said and not floor.state.writes


@pytest.mark.parametrize("pack", ["1", "0"])
def test_a_whole_send_leaves_the_same_on_the_card(world, floor, monkeypatch, pack):       # noqa: F811
    monkeypatch.setenv("HX_FLOOR_PACK", pack)
    code, events = world.send(SLOTS)
    assert code == 0, events[-1]
    finished_like_one_send(world, SLOTS)
    assert (fu.AT in floor.called) is (pack == "1")
