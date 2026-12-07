"""auto/floor_addresses.py: the live addresses found on the Floor, in order (the identify answer, the probe, the developer
file), with a stand-in Floor. The probe's code itself runs in the emulator (helix-floor/floor/test_addr_probe.py)."""
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
AUTO = FLOOR / "auto"
sys.path[:0] = [str(AUTO), str(AUTO / "hx"), str(FLOOR)]
pytest.importorskip("usb")

import floor_addresses as fa  # noqa: E402
import floor_peek  # noqa: E402
import screen_mirror  # noqa: E402

MIRROR = 0x1008c544
MCODE, MSYMS = screen_mirror.load()
FM_PTR = MIRROR + MSYMS["fm_ptr"]
LA = [MIRROR, FM_PTR, 0x1001f484, 0x1001fabc, 0x1001fb34]


class Ed:
    def __init__(self, floor):
        self.floor = floor

    def request(self, cmd, params=None, timeout=None):
        assert cmd == 0x4f
        if self.floor.reply is None:
            raise RuntimeError("cmd 0x4f refused")
        return self.floor.reply


class Floor:
    """The probe as the firmware runs it: the copy of local SRAM around the poke's return address, with the pointer word
    holding the probe's address while it runs."""

    def __init__(self, reply=None, poke=True, mirror=MIRROR):
        self.reply, self.poke, self.mirror = reply, poke, mirror
        self.sdram = {}
        self.calls = self.windows = 0
        self.ed = Ed(self)

    def write(self, addr, data):
        if not self.poke:
            raise RuntimeError("cmd 0x50 refused")
        self.sdram[addr] = bytes(data)

    def call(self, addr, arg=0):
        if not self.poke:
            raise RuntimeError("cmd 0x50 refused")
        self.calls += 1
        assert self.sdram[addr] == fa.probe_code()
        ram = bytearray(0x12000)                         # the bank 0x10080000..0x10092000
        base = 0x10080000
        ram[self.mirror - base:self.mirror - base + len(MCODE)] = MCODE
        struct.pack_into("<I", ram, self.mirror + MSYMS["fm_ptr"] - base, addr)
        lr = (self.mirror + MSYMS["fm_peekset"] + 40) | 1
        lo, hi = (lr & ~3) - 2048, min((lr & ~3) + 2048, 0x10092000)
        self.sdram[fa.PROBE_COPY] = struct.pack("<3I", lr, lo, hi) + bytes(ram[lo - base:hi - base])


class Poke:
    def __init__(self, floor):
        self.f, self.ctl = floor, floor

    def write(self, addr, data):
        self.f.write(addr, data)

    def call(self, addr, arg=0):
        self.f.call(addr, arg)


class Peek:
    def __init__(self, floor):
        self.f = floor

    def read(self, addr, n):
        self.f.windows += 1
        assert addr == fa.PROBE_COPY
        return (self.f.sdram.get(addr, b"") + bytes(n))[:n]

    def close(self):
        pass


@pytest.fixture
def floor(monkeypatch, tmp_path):
    f = Floor()
    monkeypatch.setattr(floor_peek, "Peek", lambda ctl: Peek(ctl))
    monkeypatch.setattr(fa.floor_poke, "LIVE", str(tmp_path / "none.live.json"))
    return f


def live_file(tmp_path, **values):
    path = tmp_path / "x.hxf.live.json"
    path.write_text(json.dumps({k: hex(v) for k, v in values.items()}), encoding="utf-8")
    return str(path)


def test_the_identify_answer_first(floor):
    floor.reply = {"fmt": 1, "ver": 2, "la": LA}
    got = fa.resolve(Poke(floor))
    assert got == dict(zip(fa.KEYS, LA), source="identify")
    assert floor.calls == 0 and floor.windows == 0, "no probe when the firmware says"


def test_the_probe_for_older_firmware(floor):
    floor.reply = {"fmt": 1, "ver": 1}
    got = fa.resolve(Poke(floor))
    assert got["source"] == "probe" and got["fm_ptr"] == FM_PTR and got["mirror"] == MIRROR
    assert got["meter"] is None and floor.calls == 1 and floor.windows == 1


def test_the_probe_with_no_identify_query(floor):
    floor.reply = None
    assert fa.resolve(Poke(floor))["fm_ptr"] == FM_PTR


def test_a_file_of_this_build_fills_in_the_rest(floor, tmp_path):
    path = live_file(tmp_path, **dict(zip(fa.KEYS, LA)))
    got = fa.resolve(Poke(floor), reply=None, file_path=path)
    assert got["source"] == "probe" and got["fm_ptr"] == FM_PTR and got["meter"] == LA[2] and got["dm_cfg"] == LA[4]


def test_a_file_of_another_build_is_set_aside(floor, tmp_path):
    other = dict(zip(fa.KEYS, LA), fm_ptr=0x1008c000)
    path = live_file(tmp_path, **other)
    got = fa.resolve(Poke(floor), reply=None, file_path=path)
    assert got["fm_ptr"] == FM_PTR and got["meter"] is None, "the Floor's own answer, nothing from the other build"


def test_the_file_only_where_nothing_else_answers(floor, tmp_path):
    floor.poke = False
    path = live_file(tmp_path, **dict(zip(fa.KEYS, LA)))
    assert fa.resolve(Poke(floor), reply=None, file_path=path)["source"] == "file"


def test_no_poke_and_no_file(floor):
    floor.poke = False
    with pytest.raises(fa.NotFound) as e:
        fa.resolve(Poke(floor), reply=None)
    assert e.value.why == "no-poke"


def test_the_poke_finds_them_once_a_session(floor, monkeypatch):
    poke = fa.floor_poke.Poke.__new__(fa.floor_poke.Poke)
    poke.own, poke.bulk, poke.found, poke.ctl = False, False, None, floor
    monkeypatch.setattr(poke, "write", floor.write, raising=False)
    monkeypatch.setattr(poke, "call", floor.call, raising=False)
    assert poke.addresses(reply=None)["fm_ptr"] == FM_PTR and poke.addresses()["fm_ptr"] == FM_PTR
    assert floor.calls == 1
