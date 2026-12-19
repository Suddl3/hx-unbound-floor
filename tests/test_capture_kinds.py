"""nam.kinds (store_input CONTRACT 9): each capture slot's kind in the icon store header (bytes 2176..2303), which the
Floor's NAM list reads once a boot for its tabs (m4/amp_list.s). A send writes them all, a look and the live look only
the slots listed, and a changed kind alone is a change; without nam.kinds a look leaves them. The stand-in Floor and
stores of test_capture_set.py / test_floor_live_look.py."""
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_manifest import LO, floor, fl  # noqa: E402,F401  (floor: the fixture)
from test_capture_set import setup, opened, fake_icons, said  # noqa: E402,F401  (setup: the fixture)

KIND_AT = 2176


def icons_with_kinds(size, nam=None, kinds=None):
    """fake_icons, with the kind bytes as icons_build writes them"""
    hdr, data, spp = fake_icons(size, nam)
    hdr = bytearray(hdr)
    hdr[KIND_AT:KIND_AT + 128] = fl.fea.kinds_bytes(kinds)
    return bytes(hdr), data, spp


def kinds(floor_):
    return list(floor_.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR)[KIND_AT:KIND_AT + 128])


def with_kinds(inp, k):
    out = dict(inp)
    out["nam_kinds"] = None if k is None else {int(s): v for s, v in k.items()}
    return out


SLOTS = {"21": {"ident": "small_blackface_combo"}, "5": {"ident": "tweed_bassman"}}


def test_constants():
    assert fl.ICON_KINDS == fl.fea.ICON_KINDS == 2176 == 1920 + 256 and fl.ICON_SECTORS * 512 >= KIND_AT + 128
    assert fl.fea.kinds_bytes({1: 1, "128": 4}) == bytes([1]) + bytes(126) + bytes([4])
    assert fl.fea.kinds_bytes(None) == bytes(128)


def test_send_writes_the_kinds(setup, monkeypatch):
    floor_, inp, path, *_ = setup
    monkeypatch.setattr(fl.fea, "icons_build", icons_with_kinds)
    lines = said(monkeypatch)
    fl.send(with_kinds(inp(SLOTS), {"21": 2, "5": 1, "9": 3}), path, False)
    k = kinds(floor_)
    assert (k[20], k[4], k[8]) == (2, 1, 3) and sum(k) == 6, "every slot: one left out is 0"
    assert lines[-1][0] == "done" and lines[-1][2]["kinds"] == {"5": 1, "9": 3, "21": 2}


def test_send_without_kinds_writes_zeros(setup, monkeypatch):
    floor_, inp, path, *_ = setup
    lines = said(monkeypatch)
    fl.send(inp(SLOTS), path, False)                        # (fake_icons takes no kinds: none are passed)
    assert kinds(floor_) == [0] * 128 and lines[-1][2]["kinds"] is None


def test_a_kind_alone_is_a_look_change(setup, monkeypatch):
    floor_, inp, path, *_ = setup
    monkeypatch.setattr(fl.fea, "icons_build", icons_with_kinds)
    fl.send(with_kinds(inp(SLOTS), {"21": 2, "5": 1}), path, False)
    opened(floor_)
    ram = bytes(floor_.mem[fl.ICON_RAM - LO + KIND_AT:fl.ICON_RAM - LO + KIND_AT + 128])
    lines = said(monkeypatch)
    before = len(floor_.writes)
    fl.look(with_kinds(inp(SLOTS), {"21": 3}), path)        # the same slots, one kind changed
    k = kinds(floor_)
    assert (k[20], k[4]) == (3, 1), "the slot listed changes, the other stays"
    assert (fl.fea.ICON_STORE + 4, 1) in floor_.writes[before:], "icon header sector 4 on the eMMC"
    event, _, data = lines[-1]
    assert event == "look" and data["kinds"] == {"21": 3} and "icon header sectors 4..4" in data["emmc"]
    assert bytes(floor_.mem[fl.ICON_RAM - LO + KIND_AT:fl.ICON_RAM - LO + KIND_AT + 128]) == ram, \
        "no RAM copy: the Floor reads the kinds from the card at boot"
    before = len(floor_.writes)
    fl.look(with_kinds(inp(SLOTS), {"21": 3}), path)        # the same again: nothing to write in the icon header
    assert not [w for w in floor_.writes[before:] if fl.fea.ICON_STORE <= w[0] < fl.fea.ICON_STORE + fl.fea.ICON_HDR]


def test_a_look_without_kinds_leaves_them(setup, monkeypatch):
    floor_, inp, path, *_ = setup
    monkeypatch.setattr(fl.fea, "icons_build", icons_with_kinds)
    fl.send(with_kinds(inp(SLOTS), {"21": 2, "5": 4}), path, False)
    lines = said(monkeypatch)
    fl.look(inp({"21": {"ident": "plexi_100"}}), path)      # slots changed, no nam.kinds
    assert kinds(floor_)[20] == 2 and kinds(floor_)[4] == 4
    assert lines[-1][2]["kinds"] is None
    fl.look(with_kinds(inp(None), {}), path)                # an empty nam.kinds: nothing listed, nothing changes
    assert kinds(floor_)[20] == 2 and kinds(floor_)[4] == 4


def test_icons_target():
    ihdr = bytearray(fl.ICON_SECTORS * 512)
    ihdr[:4] = b"HXPI"
    struct.pack_into("<H", ihdr, 6, 10)
    ihdr[KIND_AT + 3] = 4
    out = fl.icons_target(bytes(ihdr), None, {1: 1, 128: 3})
    assert (out[KIND_AT], out[KIND_AT + 3], out[KIND_AT + 127]) == (1, 4, 3)
    assert fl.icons_target(bytes(ihdr))[KIND_AT:KIND_AT + 128] == bytes(ihdr[KIND_AT:KIND_AT + 128])


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    from test_floor_link_look import World
    w = World(tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(fl, "LIVE_GAP", 0)
    monkeypatch.setattr(fl, "PIPE_CHECK", 0.01)
    yield w
    w.close()


def test_live_kind_change_is_saved(world):
    """The live look: a kind changed alone is a change; the save writes the icon header (the card's kinds), no RAM"""
    world.usb()
    code, ev = world.send({"21": {"ident": "small_blackface_combo"}})
    assert code == 0, ev
    opened(world.floor)
    path = Path(world.input({"21": {"ident": "small_blackface_combo"}}))
    obj = json.loads(path.read_text(encoding="utf-8"))
    obj["nam"]["kinds"] = {"21": 3}
    path.write_text(json.dumps(obj), encoding="utf-8")
    fl.JSON_OUT = True
    w = fl.Live(str(path), world.record)
    w.read()
    w.look()
    live = [json.loads(x) for x in world.capsys.readouterr().out.splitlines() if x.startswith("{")][-1]
    assert live["event"] == "live" and live["kinds"] == {"21": 3} and live["saving"] is True
    w.save()
    saved = [json.loads(x) for x in world.capsys.readouterr().out.splitlines() if x.startswith("{")][-1]
    assert saved["event"] == "saved" and "icon header" in saved["emmc"]
    assert kinds(world.floor)[20] == 3
