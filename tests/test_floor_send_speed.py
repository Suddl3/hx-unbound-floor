"""How much a picture send moves to and from the Floor, and what its checks still catch: the real floor_look.py send /
floor_emmc.Writer / hx_ctl on floor_usb_sim's Floor (its own USB link, frame by frame, with the Floor's 512 byte stream).

The speed is in the counts: one peek window (768,000 bytes) a piece and one more a send, and one frame a bulk request
with no wait for the Floor's room. The checks: a damaged stub is never called, damaged data is never written, a failed
write stops the send before the next piece and is not counted, and a send cut off goes on from the first piece not
known to be written."""
import json
import os
import struct
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_link_look import World, finished_like_one_send, fl  # noqa: E402
import floor_link_sim as sim  # noqa: E402
import floor_usb_sim  # noqa: E402
import hx_ctl  # noqa: E402

em, fp = fl.fea.floor_emmc, fl.fea.floor_poke
UsbLink = hx_ctl.hxu.UsbLink                    # (the real class: conftest puts a refusal in its place during a test)
SLOTS = {"21": {"ident": "small_blackface_combo"}}
AT = 0x400008


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    w = World(tmp_path, monkeypatch, capsys)
    monkeypatch.setenv("HX_LINK", "usb")
    yield w
    w.close()


def plug(world):
    """A fresh link to the world's Floor (its RAM and eMMC stay)."""
    f = floor_usb_sim.UsbFloor(world.floor)
    world.mp.setattr(hx_ctl.hxu, "UsbLink", lambda *a, **k: f)
    return f


@pytest.fixture
def floor(world):
    f = plug(world)
    f.state.fail = {}
    return f


@pytest.fixture
def poke(floor):
    p = fp.Poke()
    p.enable_bulk()
    floor.counts.clear()
    floor.called.clear()
    yield p
    p.close()


def pieces(n, sectors):
    return [(AT + k * sectors, os.urandom(sectors * 512)) for k in range(n)]


def put(p, spans, done=None):
    w = em.Writer(p, done)
    for k, (sector, data) in enumerate(spans):
        w.write(sector, data, k)
    w.finish()
    return w


# ---- the counts ---------------------------------------------------------------------------------------------------------

def test_a_bulk_request_is_one_frame():
    assert 8 + 9 + fp.BULK_CHUNK == 512 - 16                # (hx_ctl.Channel._write: the Floor's mtu less two headers)
    assert fp.BULK_CHUNK <= fp.BULK_MAX


@pytest.mark.parametrize("sectors", [450, 512, 388])        # two pictures; a background's two pieces
def test_one_window_a_piece_and_one_frame_a_request(floor, poke, sectors):
    spans = pieces(4, sectors)
    put(poke, spans)
    for sector, data in spans:
        assert floor.state.sectors(sector, sectors) == data
    c = floor.counts
    assert c["windows"] == 4 + 1
    assert set(floor.bulk_frames) == {1} and c["waits"] == 0
    chunks = -(-sectors * 512 // fp.BULK_CHUNK)
    # a piece: its chunks (a tail under 32 bytes goes byte by byte), two pointers and the stub, the call, the window
    assert c["requests"] <= 4 * (chunks + 32 + 3 + 3 + 1 + 4 + 3) + 3
    assert floor.called == [em.SLOTS[k % 2] for k in range(4)]


def test_a_longer_chunk_waits_for_room(floor, poke):
    """What BULK_CHUNK avoids."""
    data = os.urandom(496 * 10)
    poke.write_bulk(em.BUF, data, fp.BULK_MAX)
    assert floor.bulk_frames[2] == 10 and floor.counts["waits"] == 10
    assert bytes(floor.state.mem[em.BUF - sim.LO:][:len(data)]) == data


def test_the_link_stays_alive_while_the_pictures_are_drawn(world, floor):
    """The Floor drops a stream it has not heard for 4 s, and a first send's drawing can take longer (2026-12-30: 5.5 s)."""
    said, write, draw = [], floor.write, fl.store_drawn
    world.mp.setattr(floor, "write", lambda *a, **k: said.append(time.monotonic()) or write(*a, **k))

    def slowly(*a):
        time.sleep(3)
        return draw(*a)
    world.mp.setattr(fl, "store_drawn", slowly)
    code, events = world.send(SLOTS)
    assert code == 0, events[-1]
    assert max(b - a for a, b in zip(said, said[1:])) < 2


def test_a_whole_send_takes_a_window_a_piece(world, floor):
    windows = []
    real = em.Writer._window
    world.mp.setattr(em.Writer, "_window", lambda w: windows.append(1) or real(w))
    code, events = world.send(SLOTS)
    assert code == 0, events[-1]
    jobs = finished_like_one_send(world, SLOTS)
    assert len(windows) == 1 + len(jobs) + 1 + 3            # (the index first; and at the end the index and the manifest)
    assert floor.counts["waits"] == 0 and set(floor.bulk_frames) == {1}
    steps = [e for e in events if e["event"] == "progress" and "rate" in e]
    assert [e["phase"] for e in steps] == [what for what, _, _ in jobs]
    assert steps[-1]["done"] == steps[-1]["total"]
    assert all({"phase", "done", "total", "rate", "eta", "message"} <= set(e) for e in steps)


def test_no_text_is_made_for_a_transfer_nobody_reads(floor, monkeypatch):
    p = fp.Poke()
    assert floor.quiet is True
    p.close()
    v = hx_ctl.HxCtl(verbose=True, pid=0x4248)
    assert floor.quiet is False
    v.close()


def test_the_link_says_its_transfers_unless_quiet(monkeypatch, capsys):
    class End:
        bEndpointAddress = 1

    class Dev:
        def write(self, ep, data, timeout):
            return len(data)

        def read(self, ep, n, timeout):
            return b"\x0a\x0b"
    link = object.__new__(UsbLink)
    link.dev, link.ep_in, link.ep_out, link.mtu = Dev(), End(), End(), 512
    link.usb = SimpleNamespace(core=SimpleNamespace(USBError=OSError, USBTimeoutError=TimeoutError))
    link.write(b"\x01\x02", "x")
    assert link.read() == b"\x0a\x0b"
    out = capsys.readouterr().out
    assert "OUT ep 0x01" in out and "01 02" in out and "0a 0b" in out       # (hx_dfu_reboot.py on its own)
    link.quiet = True
    monkeypatch.setattr(hx_ctl.hxu, "hexs", None)           # (not made either)
    link.write(b"\x01\x02", "x")
    assert link.read() == b"\x0a\x0b" and not capsys.readouterr().out


# ---- the checks ---------------------------------------------------------------------------------------------------------

def flip_in(lo, hi, nth=1):
    """The nth store that reaches lo..hi leaves one bit wrong there."""
    seen = []

    def damage(addr, data):
        if addr < hi and addr + len(data) > lo:
            seen.append(addr)
            if len(seen) == nth:
                at = max(lo, addr) - addr
                return data[:at] + bytes([data[at] ^ 1]) + data[at + 1:]
        return data
    return damage


@pytest.mark.parametrize("piece", [0, 1, 2])
@pytest.mark.parametrize("at", [0, 28, em.RESULT - em.STUB])         # its code, its sector, its result word
def test_a_damaged_stub_is_never_called(floor, poke, piece, at):
    slot, spans, done = em.SLOTS[piece % 2], pieces(4, 8), []
    floor.damage = flip_in(slot + at, slot + at + 1, nth=piece // 2 + 1)
    with pytest.raises(SystemExit, match="stub did not arrive intact"):
        put(poke, spans, done.append)
    assert len(floor.called) == len(floor.state.writes) == piece
    assert done == list(range(piece)), "the pieces before it are written, and known to be"


def test_damaged_data_is_never_written(floor, poke):
    spans, done = pieces(4, 40), []
    floor.damage = flip_in(em.BUF + 20000, em.BUF + 20001, nth=3)
    with pytest.raises(SystemExit, match="data did not arrive intact"):
        put(poke, spans, done.append)
    assert floor.state.writes == [(s, 40) for s, _ in spans[:2]] and done == [0, 1]


@pytest.mark.parametrize("bad", [0, 2, 3])                  # the first, one between, the last (seen in finish)
def test_a_failed_write_stops_before_the_next(floor, poke, bad):
    spans, done = pieces(4, 8), []
    floor.state.fail = {spans[bad][0]: -5}
    with pytest.raises(SystemExit, match=f"write {spans[bad][0]:#x} x 8: error -5"):
        put(poke, spans, done.append)
    assert done == list(range(bad))
    assert floor.state.writes == [(s, 8) for s, _ in spans[:bad]] and len(floor.called) == bad + 1


def test_a_stub_that_does_not_run(floor, poke):
    floor.calls_lost = True
    done = []
    with pytest.raises(SystemExit, match="did not run"):
        put(poke, pieces(2, 8), done.append)
    assert not done and len(floor.called) == 1
    with pytest.raises(SystemExit, match="did not run"):
        em.write(poke, AT, bytes(512))                      # one span on its own: said before it returns


@pytest.mark.parametrize("pattern", [0x55555555, 0xAAAAAAAA])
def test_a_restart_is_not_taken_for_a_success(floor, poke, pattern):
    """After a restart the RAM holds the boot's test pattern: 0x55555555 as a result word would pass."""
    assert em.ok(0x55555555)
    lo = 0x29F00000 - sim.LO

    def restart(f, addr):
        f.state.mem[lo:lo + 0x60000] = struct.pack("<I", pattern) * (0x60000 // 4)
    floor.on_call = restart
    done = []
    with pytest.raises(SystemExit, match="not known to be written"):
        put(poke, pieces(1, 8), done.append)
    assert not done


def test_another_programs_stub_is_not_taken_for_ours(floor, poke):
    """Its result word says success, but the stub beside it is not the one this piece called."""
    def other(f, addr):
        f.state.mem[em.STUB - sim.LO:em.STUB - sim.LO + 44] = em.stub(0x400000, 8)
        struct.pack_into("<i", f.state.mem, em.RESULT - sim.LO, 4096)
    floor.on_call = other
    done = []
    with pytest.raises(SystemExit, match="not known to be written"):
        put(poke, pieces(2, 8), done.append)
    assert not done and len(floor.called) == 1


def test_a_job_of_two_pieces_counts_once_both_are_written(floor, poke):
    data, done = os.urandom(900 * 512), []
    w = em.Writer(poke, done.append)
    w.write(AT, data, "background")
    assert not done
    w.finish()
    assert done == ["background"] and floor.state.sectors(AT, 900) == data
    w.finish()                                              # nothing waits: no window more
    assert floor.counts["windows"] == 3


# ---- a send that stops and goes on ----------------------------------------------------------------------------------------

def partial(world):
    return json.loads(Path(world.record + ".partial").read_text(encoding="utf-8"))["done"]


def go_on(world, done):
    before = len(world.floor.writes)
    plug(world)
    code, events = world.send(SLOTS)
    assert code == 0, events[-1]
    start = next(e for e in events if e.get("phase") == "start")
    assert start["resumed"] and f"going on from piece {done + 1}" in start["message"]
    jobs = finished_like_one_send(world, SLOTS)
    assert world.floor.writes[before][0] == jobs[done][1]
    assert not Path(world.record + ".partial").exists()


@pytest.mark.parametrize("when", ["before the next piece", "in its data"])
def test_the_link_lost_between_pieces(world, floor, when):
    """The last piece written is not known to be: the record leaves it out, and the next send writes it again."""
    base = []

    def die(f):
        if len(f.state.writes) < 6:                         # (the index and 5 pieces)
            base[:] = [f.counts["frames_out"]]
            return False
        return f.counts["frames_out"] > base[0] + (0 if when.startswith("before") else 6)
    floor.die = die
    code, events = world.send(SLOTS)
    assert code == 1 and events[-1]["event"] == "error" and len(floor.state.writes) == 6
    assert partial(world) == 4
    assert sum("rate" in e for e in events) == 4
    go_on(world, 4)


def test_a_record_of_a_send_cut_off_by_an_older_tool(world, floor):
    jobs, rec = fl.plan(fl.store_input.load(world.input(SLOTS)), False)
    for _, sector, blob in jobs[:3]:
        world.floor.put(sector, blob)
    Path(world.record + ".partial").write_text(json.dumps({"plan": rec["plan"], "done": 3, "jobs": len(jobs)}))
    go_on(world, 3)


def test_a_failed_write_in_a_send_is_not_in_the_record(world, floor):
    jobs, _ = fl.plan(fl.store_input.load(world.input(SLOTS)), False)
    floor.state.fail = {jobs[3][1]: -7}
    code, events = world.send(SLOTS)
    assert code == 1 and events[-1]["event"] == "error" and "error -7" in events[-1]["message"]
    assert partial(world) == 3 and len(floor.state.writes) == 1 + 3
    floor.state.fail = {}
    go_on(world, 3)


def test_damaged_data_in_a_send(world, floor):
    floor.damage = flip_in(em.BUF, em.BUF + 1, nth=7)
    code, events = world.send(SLOTS)
    assert code == 1 and "did not arrive intact" in events[-1]["message"]
    done = partial(world)
    assert done == len(floor.state.writes) - 1
    go_on(world, done)
