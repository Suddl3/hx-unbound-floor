"""The last step of a send (auto/floor_refresh.py): the Floor reads its new pictures' tables without a restart, on
floor_usb_sim's Floor with a Focus module in its RAM. What that module does with its words is test_focus_emmc.py's."""
import struct
from pathlib import Path

import pytest

from test_floor_link_look import fl
from test_floor_send_changed import SLOTS, Sender
import floor_link_sim as sim
import floor_refresh as fr
import focus_emmc

LO, fea = sim.LO, fl.fea


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fr, "STEP", 0.01)
    monkeypatch.setattr(fr, "WAIT", 0.05)
    monkeypatch.setenv("HX_FLOOR_CHECK", "1")
    w = Sender(tmp_path, monkeypatch, capsys)
    w.floor.focus = sim.Focus()
    w.floor.paints = []
    w.called = called = []
    real = sim.SimFloor.call

    def call(self, addr):
        called.append(addr)
        return real(self, addr)
    monkeypatch.setattr(sim.SimFloor, "call", call)
    kept = sim.SimFloor.store

    def store(self, addr, data):
        spoil = getattr(self.state, "spoil", None)
        if spoil is not None and addr <= spoil < addr + len(data):
            data = data[:spoil - addr] + bytes([data[spoil - addr] ^ 1]) + data[spoil - addr + 1:]
        kept(self, addr, data)
    monkeypatch.setattr(sim.SimFloor, "store", store)
    yield w
    w.close()


def ram(world, at, n):
    return bytes(world.floor.mem[at - LO:at - LO + n])


def card(world, sector, n):
    return bytes(world.floor.sectors(sector, n))


def test_the_first_send_shows_at_once(world):
    done = world.go()[-1]
    assert world.code == 0 and (done["ram"], done["icons_ram"]) == ("live", "next-open")
    assert done["message"].endswith("They show without a restart.") and world.floor.paints == ["layer"] * 2
    assert ram(world, fl.HDR, 12 * 512) == card(world, fea.STORE, 12)
    assert ram(world, fl.ICON_RAM, 15 * 512) == card(world, fea.ICON_STORE, 15), "the title's small pictures, all five"
    assert struct.unpack_from("<I", world.floor.focus.code, fr.FI_STATE)[0] == 0, "the chain reads them itself when it is drawn"


def test_small_pictures_not_read(world, monkeypatch):
    real = fr.small_pictures

    def failing(p, look, icons):
        world.floor.fail = {fea.ICON_STORE + 10: -5}
        real(p, look, icons)
    monkeypatch.setattr(fr, "small_pictures", failing)
    assert world.go()[-1]["ram"] == "restart" and world.code == 0


def test_a_capture_more_shows_at_once(world):
    world.go()
    before = ram(world, fl.HDR, 12 * 512)
    world.floor.mem[fl.HDR - LO + 2062:fl.HDR - LO + 2064] = struct.pack("<H", 248)      # (Look A's own change)
    (world.art / "aardvark.png").write_bytes(b"new")
    done = world.go({**SLOTS, "23": {"ident": "aardvark"}})[-1]
    now = ram(world, fl.HDR, 12 * 512)
    assert done["ram"] == "live" and now == card(world, fea.STORE, 12) != before
    assert struct.unpack_from("<H", now, fl.SLOTS + 2 * 22)[0] != 0xFFFF
    world.right()


def test_the_chains_icons(world):
    world.floor.focus.view = False
    world.go()
    (world.art / "aardvark.png").write_bytes(b"new")
    done = world.go({**SLOTS, "23": {"ident": "aardvark"}})[-1]
    assert (done["ram"], done["icons_ram"]) == ("next-open", "live") and done["message"].endswith("They show without a restart.")
    assert ram(world, fl.ICON_RAM, 5 * 512) == card(world, fea.ICON_STORE, 5)


@pytest.mark.parametrize("at", [focus_emmc.IMG, fr.FE_STATE + 16])
def test_another_firmware_is_left_alone(world, at):
    world.floor.focus.code[at] ^= 1
    was = bytes(world.floor.focus.code)
    done = world.go()[-1]
    assert world.code == 0 and (done["ram"], done["icons_ram"]) == ("restart", "restart")
    assert done["message"].endswith("Restart the Floor to see them.")
    assert bytes(world.floor.focus.code) == was and world.floor.paints == []


def test_no_module(world):
    world.floor.focus = None
    assert world.go()[-1]["ram"] == "restart" and world.floor.paints == []


def test_without_the_floors_own_check(world, monkeypatch):
    monkeypatch.setenv("HX_FLOOR_CHECK", "0")
    was = bytes(world.floor.focus.code)
    done = world.go()[-1]
    assert world.code == 0 and done["ram"] == done["icons_ram"] == "restart"
    assert bytes(world.floor.focus.code) == was and world.floor.paints == []


@pytest.mark.parametrize("addr", ["COPY", "PAINT"])
def test_a_stub_that_does_not_arrive_is_not_called(world, addr):
    at = {"COPY": fl.fea.floor_emmc.COPY, "PAINT": fl.PAINT_STUB}[addr]
    world.floor.spoil = at + 2
    world.go()
    assert world.code == 0 and at not in world.called and world.floor.paints == []


def test_the_block_table(world):
    """Its copy in RAM is made the card's, entries first, where the firmware has one, and left alone where it has none."""
    import block_look
    import types
    old, new = block_look.table({block_look.key(3, 9): block_look.value(1, 2)}), block_look.table(
        {block_look.key(k, 9): block_look.value(1, 2) for k in range(40)})
    for there, after in ((old, new), (bytes(3072), bytes(3072)), (new, new)):
        mem, writes = bytearray(there), []

        def write(at, data):
            mem[at - fl.BLT:at - fl.BLT + len(data)] = data
            writes.append(at - fl.BLT)
        ask = lambda at, n: (__import__("zlib").crc32(bytes(mem[at - fl.BLT:at - fl.BLT + n])), b"")  # noqa: E731
        p = types.SimpleNamespace(write=write, write_bulk=write, checker=types.SimpleNamespace(ask=ask))
        fr.block_table(p, fl, new)
        assert bytes(mem) == after and writes == ([4, 8, 4] if there == old else [])


def test_a_floor_that_does_not_read_them(world, monkeypatch):
    monkeypatch.setattr(world.floor.focus, "paint", lambda state: None)
    done = world.go()[-1]
    assert (done["ram"], done["icons_ram"]) == ("next-open", "next-open")


def test_a_header_that_did_not_come(world, monkeypatch):
    def paint(state):
        struct.pack_into("<I", state.focus.code, fr.FE_STATE, 2)
    monkeypatch.setattr(world.floor.focus, "paint", paint)
    assert world.go()[-1]["ram"] == "restart"


def test_an_error_here_is_no_failed_send(world, monkeypatch):
    monkeypatch.setattr(fr, "show", lambda *a: (_ for _ in ()).throw(SystemExit("gone")))
    done = world.go()[-1]
    assert world.code == 0 and done["event"] == "done" and done["ram"] == "restart"
    world.right()


def test_a_send_that_stops_touches_nothing(world):
    world.go()
    was, paints = bytes(world.floor.focus.code), list(world.floor.paints)
    world.gear[1] = 0x33
    world.die = lambda f: len(f.state.writes) >= before + 2
    before = len(world.floor.writes)
    world.go()
    assert world.code != 0 and bytes(world.floor.focus.code) == was and world.floor.paints == paints


def test_the_words_are_where_the_source_has_them():
    code = focus_emmc.load()
    at = fr.FE_STATE
    assert struct.unpack_from("<4I6H", code, at) == (0, 0xFFFFFFFF, 0xFFFFFFFF, 0, 380, 383, 516, 517, 572, 768)
    assert fr.FI_STATE == focus_emmc.LIT + 8 and code[fr.FI_STATE:][:4] == bytes(4)


def test_through_hx_edits_link(world):
    world.bridge()
    code, events = world.send(SLOTS)
    assert code == 0 and (events[-1]["ram"], events[-1]["icons_ram"]) == ("live", "next-open")
    assert world.floor.paints == ["layer"] * 2 and ram(world, fl.HDR, 12 * 512) == card(world, fea.STORE, 12)


@pytest.mark.parametrize("link", ["usb", "bridge"])
def test_the_link_lost_in_this_step(world, monkeypatch, link):
    """The pictures are on the card and the manifest is written: the send is finished, and the next one has nothing to do."""
    real = fr.show

    def show(p, *more):
        def gone(*a, **k):
            raise fl.hx_link.BridgeError("bridge-gone", "gone") if link == "bridge" else OSError("no such device")
        monkeypatch.setattr(p.ctl.ed, "request", gone)
        return real(p, *more)
    monkeypatch.setattr(fr, "show", show)
    if link == "bridge":
        world.bridge()
        code, events = world.send(SLOTS)
    else:
        events = world.go()
        code = world.code
    assert code == 0 and events[-1]["event"] == "done" and events[-1]["ram"] == "restart"
    assert not Path(world.record + ".partial").exists()
    monkeypatch.setattr(fr, "show", real)
    if link == "usb":
        assert world.go()[-1]["ram"] == "live" and world.wrote == []
