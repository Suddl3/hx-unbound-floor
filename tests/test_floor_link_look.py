"""floor_look.py through HX Edit Unbound's link bridge (HX_LINK=pipe) and over USB as before (HX_LINK=usb, or no pipe).

The bridge: tests/floor_link_sim.py, a simulated Floor behind the pipe that runs the real hx_ctl / floor_poke /
floor_peek / floor_emmc requests (the poke, the peek windows, the eMMC stubs) on test_floor_manifest's stand-in Floor, with
HX Edit's own frames going by. USB: test_floor_manifest's stand-in Poke and Peek on the same Floor, so a send can stop on
one link and go on over the other. The store builders are test_capture_set's small ones."""
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_manifest import Floor, Poke, Peek, LO, fl, fm, floor_peek  # noqa: E402
from test_capture_set import fake_build, fake_icons, opened, table, NAM_PID, N  # noqa: E402
import floor_link_sim as sim  # noqa: E402
import hx_link  # noqa: E402
import hx_ctl  # noqa: E402

LOOK_A = (0x29F60000, 0x29FA0000)


class World:
    def __init__(self, tmp_path, monkeypatch, capsys):
        import art_map
        import bg_store
        self.tmp, self.mp, self.capsys = tmp_path, monkeypatch, capsys
        self.floor = Floor()
        self.sims = []
        monkeypatch.setattr(fl.fea, "build", fake_build)
        monkeypatch.setattr(fl.fea, "icons_build", fake_icons)
        monkeypatch.setattr(fl, "stock_icons_available", lambda: True)
        monkeypatch.setattr(art_map, "build", lambda: {"symbols": [None] * N, "ids": {}, "pictures": []})
        monkeypatch.setattr(bg_store, "categories", lambda: ({}, [None] * N))
        monkeypatch.setattr(bg_store, "sectors_per_bg", lambda rows=None: 40)      # small backgrounds: a quick send
        live = tmp_path / "test.live.json"
        live.write_text(json.dumps({"fm_ptr": "0x28100000"}), encoding="utf-8")
        monkeypatch.setattr(fl.fea.floor_poke, "LIVE", str(live))
        self.real_poke, self.real_peek = fl.fea.floor_poke.Poke, floor_peek.Peek
        self.real_write = fl.fea.floor_emmc.Writer.write
        scenes = tmp_path / "scenes"
        scenes.mkdir()
        (scenes / "studio.png").write_bytes(b"")
        (scenes / "dusk.png").write_bytes(b"")
        self.art = tmp_path / "full"
        self.art.mkdir()
        for ident in ("small_blackface_combo", "tweed_bassman", "plexi_100"):
            (self.art / f"{ident}.png").write_bytes(ident.encode())
        self.scenes = scenes
        self.record = str(tmp_path / "floor-sent.json")

    def input(self, slots, default="studio"):
        obj = {"format": 1, "pictures": {"size": 16},
               "backgrounds": {"scenes_dir": str(self.scenes), "assign": {"scenes": ["studio", "dusk"], "default": default}},
               "nam": {"preset_ids": [NAM_PID], "slots": slots,
                       "set": {p.stem: str(p) for p in sorted(self.art.glob("*.png"))}},
               "packs": {"by": "test", "captures": {"id": "nam-gear-art", "version": "gear-art-2026-11-22"}}}
        path = self.tmp / "store.json"
        path.write_text(json.dumps(obj), encoding="utf-8")
        return str(path)

    def bridge(self, **kw):
        """HX Edit runs with the link bridge: HX_LINK=pipe, the simulated Floor behind the pipe."""
        f = sim.SimFloor(state=self.floor, **kw)
        self.sims.append(f)
        self.mp.setenv("HXU_LINK_PIPE", f.name)
        self.mp.setenv("HX_LINK", "pipe")
        self.mp.setattr(fl.fea.floor_poke, "Poke", self.real_poke)
        self.mp.setattr(floor_peek, "Peek", self.real_peek)
        return f

    def usb(self, link="usb"):
        """HX Edit closed: the USB stand-in on the same Floor (HX_LINK=usb, or unset with no pipe)."""
        f = self.floor

        def poke():
            if f.busy:
                raise Exception("[Errno 13] Access denied (insufficient permissions)")
            return Poke(f)
        self.mp.setattr(fl.fea.floor_poke, "Poke", poke)
        self.mp.setattr(floor_peek, "Peek", lambda ctl=None: Peek(f))
        if link:
            self.mp.setenv("HX_LINK", link)
        else:
            self.mp.delenv("HX_LINK", raising=False)

    def run(self, *args):
        """fl.main(args + --json) -> (exit code, [events])."""
        self.capsys.readouterr()
        code = fl.main([*args, "--json"])
        return code, [json.loads(x) for x in self.capsys.readouterr().out.splitlines() if x.startswith("{")]

    def send(self, slots):
        return self.run("send", "--input", self.input(slots), "--record", self.record, "--no-look-a")

    def close(self):
        for f in self.sims:
            f.close()
        hx_ctl._STREAMS.clear()


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    w = World(tmp_path, monkeypatch, capsys)
    yield w
    w.close()


def only_the_bridge(f):
    out = f.bridge_frames()
    assert {x["src"] for x in out} == {0x10F0} and {x["dst"] for x in out} == {0x3F1}, "the bridge stream only"
    assert set(f.commands) <= {0x4F, 0x50, 0x52}, set(f.commands)
    assert sum(1 for x in out if x["flags"] is not None and x["flags"] & sim.F_FIN) == f.clients, "a FIN each run"


# ---- a look through the bridge ------------------------------------------------------------------------------------------

def test_a_look_through_the_bridge(world):
    """Sent before (USB), Focus View open: a look with HX Edit running changes the capture slots and the background
    live, through the bridge only."""
    world.usb()
    code, _ = world.send({"21": {"ident": "small_blackface_combo"}})
    assert code == 0
    opened(world.floor)
    f = world.bridge()
    code, events = world.run("look", "--input", world.input({"21": {"ident": "small_blackface_combo"},
                                                             "29": {"ident": "tweed_bassman"}}, default="dusk"),
                             "--record", world.record)
    assert code == 0, events
    assert events and all(e["link"] == "bridge" for e in events)
    look = events[-1]
    assert look["event"] == "look" and look["ram"] == "live" and look["icons_ram"] == "live", look
    want = [0xFFFF] * 128
    want[20], want[28] = 3, 4
    hdr = world.floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    assert table(hdr, 1792) == want and table(world.floor.mem, fl.HDR - LO + 1792) == want, "eMMC and Focus View's RAM"
    assert table(world.floor.mem, fl.ICON_RAM - LO + 1920) == want, "the chain icons' RAM copy"
    assert set(world.floor.mem[fl.HDR - LO + fl.BG_SLOTS:fl.HDR - LO + fl.BG_SLOTS + N]) == {1}, "every kind: dusk"
    assert not any(world.floor.mem[LOOK_A[0] - LO:LOOK_A[1] - LO]), "nothing written over Look A"
    assert fm.parse(world.floor.sectors(fm.SECTOR, fm.SECTORS))[1]["packs"]["captures"]["count"] == 2
    only_the_bridge(f)


def test_status_through_the_bridge(world):
    world.usb()
    assert world.send({"21": {"ident": "small_blackface_combo"}})[0] == 0
    f = world.bridge()
    code, events = world.run("status", "--record", world.record)
    assert code == 0 and len(events) == 1
    ev = events[0]
    assert ev["event"] == "status" and ev["link"] == "bridge" and ev["via"] == "identify" and ev["matches_record"]
    assert f.commands == [0x4F], "one request: the identify query"
    only_the_bridge(f)


# ---- the bridge's errors ------------------------------------------------------------------------------------------------

def error_shape(ev, why):
    assert ev["event"] == "error" and ev["why"] == why and ev["link"] == "bridge" and ev["code"] == 1
    assert "busy" not in ev, "busy: true is USB's only"
    assert ev["message"]


def test_no_bridge_port(world):
    f = world.bridge(bridge_port=False)
    code, events = world.run("status")
    assert code == 1 and len(events) == 1
    error_shape(events[0], "no-bridge-port")
    assert "no bridge port" in events[0]["message"]
    assert [x["flags"] & 3 for x in f.bridge_frames() if x["flags"] is not None] == [sim.F_SYN, sim.F_FIN]


def test_bridge_busy(world, monkeypatch):
    world.bridge()

    def taken(name):
        error = OSError(231, "All pipe instances are busy")
        error.winerror = hx_link.ERROR_PIPE_BUSY
        raise error
    monkeypatch.setattr(hx_link, "connect_pipe", taken)
    code, events = world.run("status")
    assert code == 1
    error_shape(events[-1], "bridge-busy")


def test_pipe_asked_for_and_not_there(world, monkeypatch):
    """HX_LINK=pipe while HX Edit is not holding the link: bridge-gone, so the editor goes the usual USB way."""
    tried = []
    monkeypatch.setattr(hx_ctl.hxu, "UsbLink", lambda *a: tried.append(a))     # (USB is never tried)
    monkeypatch.setenv("HX_LINK", "pipe")
    code, events = world.run("status")
    assert code == 1
    error_shape(events[-1], "bridge-gone")
    assert tried == []


def test_bad_link_setting(world, monkeypatch):
    monkeypatch.setenv("HX_LINK", "bluetooth")
    code, events = world.run("status")
    assert code == 1 and events[-1]["event"] == "error" and events[-1]["why"] == "error" and "HX_LINK" in events[-1]["message"]


# ---- USB, as before -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("link", [None, "usb", "auto"])
def test_no_pipe_goes_by_usb(world, link):
    """No pipe (HX Edit closed): unset or auto takes USB; usb always does."""
    world.usb(link)
    assert world.send({"21": {"ident": "small_blackface_combo"}})[0] == 0
    code, events = world.run("status", "--record", world.record)
    assert code == 0 and events[-1]["link"] == "usb" and events[-1]["matches_record"]


def test_usb_asked_with_the_pipe_there(world):
    f = world.bridge()
    world.usb("usb")
    code, events = world.run("status")
    assert code == 0 and events[-1]["link"] == "usb" and f.clients == 0, "HX_LINK=usb never opens the pipe"


def test_usb_busy_as_before(world):
    world.usb()
    world.floor.busy = True
    code, events = world.run("status")
    assert code == 1
    assert events[-1] == {"event": "error", "message": "The Floor's USB link is in use: close HX Edit, then try again.",
                          "code": 1, "busy": True, "why": "busy", "link": "usb"}


def test_plan_names_no_link(world):
    code, events = world.run("plan", "--input", world.input({}))
    assert code == 0 and "link" not in events[-1]


# ---- a send stopped on one link goes on over the other --------------------------------------------------------------------

def cancel_after(world, pieces):
    """The editor's Cancel: <record>.cancel appears once `pieces` pieces are sent."""
    real = fl.fea.floor_emmc.Writer.write
    n = []

    def write(w, sector, blob, note=None):
        real(w, sector, blob, note)
        n.append(sector)
        if len(n) == pieces:
            Path(world.record + ".cancel").write_text("")
    world.mp.setattr(fl.fea.floor_emmc.Writer, "write", write)
    return n


def finished_like_one_send(world, slots):
    jobs, rec = fl.plan(fl.store_input.load(world.input(slots)), False)
    for what, sector, blob in jobs:
        if what != "clear":
            assert world.floor.sectors(sector, len(blob) // 512) == blob, what
    man = fm.parse(world.floor.sectors(fm.SECTOR, fm.SECTORS))
    assert man[0] == "ok" and man[1]["pictures_sha"] == rec["pictures_sha"]
    return jobs


def test_cancel_on_the_bridge_then_go_on_by_usb(world):
    """Send to Floor through HX Edit, Cancel, then "Close HX Edit for a faster send": the same send over USB goes on from
    the piece after the last one written."""
    slots = {"21": {"ident": "small_blackface_combo"}}
    f = world.bridge()
    cancel_after(world, 5)                  # (the index, then 4 pieces)
    code, events = world.send(slots)
    assert code == 2 and events[-1]["event"] == "cancelled" and events[-1]["link"] == "bridge", events[-1]
    assert all(e["link"] == "bridge" for e in events)
    part = json.loads(Path(world.record + ".partial").read_text(encoding="utf-8"))
    assert part["done"] == 4
    only_the_bridge(f)
    resume(world, slots, 4)


def resume(world, slots, done):
    """The same send over USB (HX_LINK=usb, the stand-in on the same Floor): it goes on from piece done + 1, or from a later one
    when the answer about a piece was lost with the link: the index says that it is there."""
    world.mp.setattr(fl.fea.floor_emmc.Writer, "write", world.real_write)
    world.usb()
    floor = world.floor
    before = len(floor.writes)
    code, events = world.send(slots)
    assert code == 0, events
    start = next(e for e in events if e.get("phase") == "start")
    assert start["resumed"] and start["link"] == "usb"
    first = int(start["message"].split("going on from piece ")[1].split(";")[0]) - 1
    assert first >= done
    assert events[-1]["event"] == "done" and events[-1]["link"] == "usb"
    jobs = finished_like_one_send(world, slots)
    assert floor.writes[before][0] == jobs[first][1], "the first piece written over USB is the one it says"
    assert not Path(world.record + ".partial").exists()


def test_bridge_gone_mid_send_then_go_on_by_usb(world):
    """HX Edit closed during a send through it: the send stops with bridge-gone and RECORD.partial; the editor's next
    send (USB, HX Edit closed) goes on from there."""
    slots = {"21": {"ident": "small_blackface_combo"}}
    f = world.bridge()
    f.die_pieces = 3                             # (the index, then two pieces: the last answer may be lost)
    code, events = world.send(slots)
    assert code == 1
    error_shape(events[-1], "bridge-gone")
    done = json.loads(Path(world.record + ".partial").read_text(encoding="utf-8"))["done"]
    assert 0 < done
    assert len(f.state.writes) == 3
    resume(world, slots, done)
