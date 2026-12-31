"""A look reads all it needs of the Floor at once (floor_look.py LookedAt), on floor_usb_sim's Floor: how often it reads, and that
it knows what changed on the Floor while it wrote."""
import json
import struct
from pathlib import Path

import pytest

from test_floor_link_look import fl, fm
from test_floor_send_changed import SLOTS, Sender
import floor_link_sim as sim
import floor_usb_sim
import hx_ctl

LO, fea = sim.LO, fl.fea
OTHER = {"21": {"ident": "tweed_bassman"}, "22": {"ident": "tweed_bassman"}}


class Looker(Sender):
    def look(self, slots):
        self.link = floor_usb_sim.UsbFloor(self.floor)
        self.mp.setattr(hx_ctl.hxu, "UsbLink", lambda *a, **k: self.link)
        code, events = self.run("look", "--input", self.input(slots), "--record", self.record)
        return code, events[-1]

    def ram(self, at, sector, n):
        """The Floor's RAM at `at` holds what is on the card."""
        self.floor.mem[at - LO:at - LO + n * 512] = self.floor.sectors(sector, n)

    def slot(self, table, at, n=21):
        return struct.unpack_from("<H", table, at + 2 * (n - 1))[0]


@pytest.fixture(params=["1", "0"], ids=["checked by the Floor", "by windows"])
def world(tmp_path, monkeypatch, capsys, request):
    monkeypatch.setenv("HX_FLOOR_CHECK", request.param)
    w = Looker(tmp_path, monkeypatch, capsys)
    w.checked = request.param == "1"
    w.go()
    assert w.code == 0
    yield w
    w.close()


def test_nothing_changed_is_one_window(world):
    world.look(SLOTS)
    card, writes = dict(world.floor.emmc), len(world.floor.writes)
    code, event = world.look(SLOTS)
    assert code == 0 and event["event"] == "look" and event["emmc"] == [] and world.link.counts["windows"] == 1
    assert len(world.floor.writes) == writes and world.floor.emmc == card


def test_a_picture_linked(world):
    world.ram(fl.HDR, fea.STORE, 12)
    world.ram(fl.ICON_RAM, fea.ICON_STORE, 5)
    was = world.slot(world.floor.sectors(fea.STORE, 12), fl.SLOTS)
    code, event = world.look(OTHER)
    hdr, icons = world.floor.sectors(fea.STORE, 12), world.floor.sectors(fea.ICON_STORE, 5)
    assert code == 0 and (event["ram"], event["icons_ram"]) in (("live", "live"), ("live-no-table", "live"))
    assert world.slot(hdr, fl.SLOTS) == world.slot(hdr, fl.SLOTS, 22) != was
    for at, table, off in ((fl.HDR, hdr, fl.SLOTS), (fl.ICON_RAM, icons, fl.ICON_SLOTS)):
        assert world.floor.mem[at - LO + off:at - LO + off + 256] == table[off:off + 256], "the RAM copy too"
    if world.checked:
        assert world.link.counts["windows"] == 2
    state, man, _ = fm.parse(world.floor.sectors(fm.SECTOR, fm.SECTORS))
    assert state == "ok" and man["index"] and man["pictures_sha"] == fm.pictures_sha(hdr)
    assert json.loads(Path(world.record).read_text(encoding="utf-8"))["pictures_sha"] == man["pictures_sha"]
    events = world.go(OTHER)
    assert events[-1]["event"] == "done" and world.data() == [], "the next send knows all the pictures"


def test_focus_view_opened_while_it_wrote(world, monkeypatch):
    """Focus View reads the old header between the look's reading and its writes: its copy is brought up to date too."""
    real, opened = fl._look_icons_emmc, []

    def opening(*a, **k):
        if not opened:
            opened.append(world.ram(fl.HDR, fea.STORE, 12))
        return real(*a, **k)
    monkeypatch.setattr(fl, "_look_icons_emmc", opening)
    code, event = world.look(OTHER)
    hdr = world.floor.sectors(fea.STORE, 12)
    assert code == 0 and opened and event["ram"] in ("live", "live-no-table")
    assert world.floor.mem[fl.HDR - LO + fl.SLOTS:fl.HDR - LO + fl.SLOTS + 256] == hdr[fl.SLOTS:fl.SLOTS + 256]


def test_a_write_that_fails(world):
    world.floor.fail = {fea.STORE + 3: -5}
    code, event = world.look(OTHER)
    assert code != 0 and event["event"] == "error"
    world.floor.fail = {}
    code, event = world.look(OTHER)
    hdr = world.floor.sectors(fea.STORE, 12)
    assert code == 0 and world.slot(hdr, fl.SLOTS) == world.slot(hdr, fl.SLOTS, 22), "the next one finishes it"
