"""floor_look.py live: the live look (hx-edit-unbound docs/LIVE_LOOK.md). The Floor's look is read once; a change then
goes to the RAM copies at once with no reads, and to the eMMC a moment later, quick changes in one save.

The Floor: test_floor_manifest's stand-in (USB: it counts peek windows and poke requests) and tests/floor_link_sim.py
behind the bridge's pipe (the real hx_ctl / floor_poke / floor_peek / floor_emmc requests). The world and its stores are
test_floor_link_look's."""
import json
import queue
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_link_look import World, only_the_bridge, LOOK_A  # noqa: E402
from test_floor_manifest import LO, fl, fm  # noqa: E402
from test_capture_set import opened, table, N  # noqa: E402
import hx_link  # noqa: E402


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    w = World(tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(fl, "LIVE_GAP", 0)          # (no pauses between windows in the tests)
    monkeypatch.setattr(fl, "PIPE_CHECK", 0.01)
    yield w
    w.close()


def sent(world, slots=None, default="studio"):
    """Sent by USB (HX Edit closed) and Focus View and the chain icons opened since: their RAM copies are this store's."""
    world.usb()
    code, events = world.send(slots or {"21": {"ident": "small_blackface_combo"}})
    assert code == 0, events
    opened(world.floor)


def events(world):
    return [json.loads(x) for x in world.capsys.readouterr().out.splitlines() if x.startswith("{")]


def worker(world, slots, default):
    fl.JSON_OUT = True
    return fl.Live(world.input(slots, default=default), world.record)


def ram_slots(world):
    return set(world.floor.mem[fl.HDR - LO + fl.BG_SLOTS:fl.HDR - LO + fl.BG_SLOTS + N])


def emmc_slots(world):
    hdr = world.floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    return set(hdr[fl.BG_SLOTS:fl.BG_SLOTS + N])


SLOTS = {"21": {"ident": "small_blackface_combo"}}


# ---- the state read, then a change with no reads ----------------------------------------------------------------------

def test_a_change_needs_no_reads_and_shows_at_once(world):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    f = world.floor
    f.windows = f.requests = 0
    w.read()
    assert f.windows == 1, "the state read: the eMMC, Focus View's RAM and the chain icons' RAM in one"
    st = events(world)[-1]
    assert st["event"] == "state" and st["ram"] == "live" and st["icons_ram"] == "live" and st["bulk"] is True
    f.windows = f.requests = 0
    writes = len(f.writes)
    w.look()
    live = events(world)[-1]
    assert f.windows == 0, "a change reads nothing"
    assert len(f.writes) == writes, "and writes no eMMC yet"
    assert ram_slots(world) == {1} and emmc_slots(world) == {0}, "on the Floor now (RAM), saved later (eMMC)"
    # every kind of block takes dusk: N slot bytes in one run, the pointer and a byte a request
    assert live["event"] == "live" and live["ram"] == "live" and live["saving"] is True
    assert (live["writes"], live["bytes"], live["requests"]) == (1, N, 3 + N) and f.requests == 3 + N
    assert w.due() is not None


def test_the_save_follows_in_two_windows(world):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()
    f = world.floor
    f.windows = 0
    before = len(f.writes)
    w.save()
    saved = events(world)[-1]
    assert saved["event"] == "saved" and saved["emmc"] == ["header"] and saved["manifest"] is None
    assert f.windows == 2, "write_many: one window checks everything sent, one reads the results"
    assert f.writes[before:] == [(fl.fea.STORE + 4, 1)], "one header sector (the background slots)"
    assert emmc_slots(world) == {1} and w.due() is None
    assert not any(f.mem[LOOK_A[0] - LO:LOOK_A[1] - LO]), "nothing written over Look A"


def test_quick_changes_go_in_one_save(world, monkeypatch):
    sent(world)
    clock = [100.0]
    w = worker(world, SLOTS, "dusk")
    w.clock = lambda: clock[0]
    w.read()
    for default in ("dusk", "studio", "dusk"):
        Path(world.input(SLOTS, default=default))
        w.look()
        clock[0] += 0.5
    assert ram_slots(world) == {1}
    assert w.due() == pytest.approx(fl.SAVE_QUIET - 0.5), "a moment after the last change"
    clock[0] += 10
    assert w.due() == 0
    before = len(world.floor.writes)
    w.save()
    assert world.floor.writes[before:] == [(fl.fea.STORE + 4, 1)], "three changes, one save"


def test_a_steady_stream_of_changes_still_saves(world):
    sent(world)
    clock = [0.0]
    w = worker(world, SLOTS, "dusk")
    w.clock = lambda: clock[0]
    w.read()
    for k in range(10):                             # (two looks, neither the saved one, one after the other)
        world.input(dict(SLOTS, **{"29": {"ident": ("tweed_bassman", "plexi_100")[k % 2]}}), default="dusk")
        w.look()
        clock[0] += fl.SAVE_QUIET - 1.0
    assert w.due() == 0, "at most SAVE_LATEST after the first change, however quick the next ones"


def test_back_to_what_is_saved_needs_no_save(world):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()
    world.input(SLOTS, default="studio")
    w.look()
    assert w.due() is None and ram_slots(world) == {0}


def test_a_capture_slot_change(world):
    sent(world)
    slots = dict(SLOTS, **{"29": {"ident": "tweed_bassman"}})
    w = worker(world, slots, "studio")
    w.read()
    world.floor.requests = 0
    w.look()
    live = events(world)[-1]
    f = world.floor
    # one u16 in Focus View's slot table and one in the chain icons': with the fast transfer, one 32-byte bulk write
    # each (the pointer and one request)
    assert (live["writes"], live["bytes"], live["requests"]) == (2, 64, 8)
    assert table(f.mem, fl.HDR - LO + 1792)[28] == 4 and table(f.mem, fl.ICON_RAM - LO + 1920)[28] == 4
    assert table(f.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)[28] == 0xFFFF, "not saved yet"
    assert live["slots"] == {"21": "small_blackface_combo", "29": "tweed_bassman"}
    w.save()
    saved = events(world)[-1]
    assert saved["emmc"] == ["icon header", "header", "manifest"]
    assert table(f.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)[28] == 4
    assert table(f.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920)[28] == 4
    state, man, _ = fm.parse(f.sectors(fm.SECTOR, fm.SECTORS))
    assert state == "ok" and man == json.loads(json.dumps(saved["manifest"]))
    rec = json.loads(Path(world.record).read_text(encoding="utf-8"))
    assert rec["captures"]["slots"]["29"]["ident"] == "tweed_bassman"


def test_an_empty_slot_has_no_icon(world, tmp_path):
    """As look's (test_capture_set): a slot a change leaves with no icon of its own holds 0xffff, in the chain icons' RAM
    copy at once and in the eMMC at the save."""
    own = tmp_path / "own.png"
    own.write_bytes(b"my own picture")
    sent(world, dict(SLOTS, **{"5": {"picture": str(own), "icon": str(own)}}))
    f = world.floor
    itab = table(f.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920)
    assert itab.count(0xFFFF) == 126 and itab[20] == 3 and itab[4] == 5
    w = worker(world, dict(SLOTS, **{"7": {"ident": "tweed_bassman"}, "5": None}), "studio")    # 5 unlinked, 7 linked
    w.read()
    w.look()
    want = [0xFFFF] * 128
    want[20], want[6] = 3, 4
    assert table(f.mem, fl.ICON_RAM - LO + 1920) == want, "slot 5: no icon"
    assert table(f.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == itab, "not saved yet"
    w.save()
    assert table(f.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == want
    assert table(f.mem, fl.HDR - LO + 1792)[4] == 0xFFFF


def test_a_capture_picture_not_on_the_floor(world, tmp_path):
    sent(world)
    own = tmp_path / "own.png"
    own.write_bytes(b"not sent")
    w = worker(world, dict(SLOTS, **{"5": {"picture": str(own), "icon": str(own)}}), "dusk")
    w.read()
    w.look()
    live = events(world)[-1]
    assert live["event"] == "live" and live["missing_captures"] == ["own.png"] and ram_slots(world) == {1}, \
        "the rest of the look is on the Floor"
    assert table(world.floor.mem, fl.HDR - LO + 1792)[4] == 0xFFFF


def test_a_scene_not_on_the_floor_writes_nothing(world):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    obj = json.loads(Path(world.input(SLOTS)).read_text(encoding="utf-8"))
    obj["backgrounds"]["assign"]["default"] = "neon"
    obj["backgrounds"]["assign"]["scenes"].append("neon")
    Path(w.store).write_text(json.dumps(obj), encoding="utf-8")
    requests = world.floor.requests
    with pytest.raises(fl.Stop) as e:
        w.look()
    assert e.value.code == 3 and e.value.extra["missing_scenes"] == ["neon"]
    assert world.floor.requests == requests and w.due() is None


# ---- RAM copies not this store's ----------------------------------------------------------------------------------------

def test_focus_view_not_open_yet_then_opened_before_the_save(world):
    """Not opened since the restart: nothing goes to RAM, the save puts it on the eMMC. Opened between the change and the
    save (it read the eMMC from before the save): the save catches it up."""
    world.usb()
    code, _ = world.send(SLOTS)
    assert code == 0
    w = worker(world, SLOTS, "dusk")
    w.read()
    assert events(world)[-1]["ram"] == "next-open"
    w.look()
    live = events(world)[-1]
    assert live["ram"] == "next-open" and live["writes"] == 0 and live["message"] == fl.LIVE_TEXT["next-open"]
    opened(world.floor)                             # Focus View opens on the Floor now: the eMMC as it still is
    assert ram_slots(world) == {0}
    w.save()
    saved = events(world)[-1]
    assert saved["late"] == ["focus", "icons"] and saved["ram"] == "live" and saved["icons_ram"] == "live"
    assert ram_slots(world) == {1} and emmc_slots(world) == {1}


def test_ram_holds_an_older_store(world):
    """Sent again without a restart: Focus View still shows the store from before. Nothing goes to RAM (its indexes are
    another store's); the save keeps it for the restart."""
    sent(world)
    (world.scenes / "neon.png").write_bytes(b"")     # (another store: one more background)
    code, _ = world.send({"21": {"ident": "tweed_bassman"}})
    assert code == 0
    w = worker(world, {"21": {"ident": "tweed_bassman"}}, "dusk")
    w.read()
    assert events(world)[-1]["ram"] == "restart"
    ram = bytes(world.floor.mem[fl.HDR - LO:fl.HDR - LO + fl.fea.HDR_SECTORS * 512])
    w.look()
    live = events(world)[-1]
    # (the chain icons' store is the same one, so their RAM copy takes the slot change: a byte of one u16)
    assert live["ram"] == "restart" and live["icons_ram"] == "live" and live["writes"] == 1
    assert bytes(world.floor.mem[fl.HDR - LO:fl.HDR - LO + fl.fea.HDR_SECTORS * 512]) == ram
    w.save()
    assert emmc_slots(world) == {1}


# ---- a cut between the RAM write and the save -----------------------------------------------------------------------

def test_cut_between_the_ram_write_and_the_save(world, monkeypatch):
    """The link goes (HX Edit closed) after the change reached RAM and before its save: the Floor shows the new look, the
    eMMC has the old one. The next look, by the live look or by today's look over USB, finds RAM in step and saves."""
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()

    def cut(p, spans, *more, **kw):
        raise hx_link.BridgeGone(hx_link.GONE)
    real_write_many, real_live = fl.fea.floor_emmc.write_many, fl.Live
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", cut)
    q = queue.Queue()
    q.put({"do": "save"})
    monkeypatch.setattr(fl, "Live", lambda *a, **k: w)     # (the loop's own worker: the one that read the Floor)
    monkeypatch.setattr(w, "read", lambda: None)
    assert fl.live(w.store, w.record_path, q) == 1
    err = events(world)[-1]
    assert err["event"] == "error" and err["why"] == "bridge-gone" and err["unsaved"] is True
    assert ram_slots(world) == {1} and emmc_slots(world) == {0}, "shown, not saved"
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", real_write_many)
    monkeypatch.setattr(fl, "Live", real_live)
    # next connect: the state read sees RAM ahead of the eMMC; the same look writes no RAM and saves
    w3 = worker(world, SLOTS, "dusk")
    w3.read()
    w3.look()
    live = events(world)[-1]
    assert live["writes"] == 0 and live["saving"] is True
    w3.save()
    assert emmc_slots(world) == {1}


def test_cut_then_todays_look_over_usb_repairs_it(world, monkeypatch):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()                                        # (then the link goes: never saved)
    assert emmc_slots(world) == {0}
    code, evs = world.run("look", "--input", world.input(SLOTS, default="dusk"), "--record", world.record)
    assert code == 0 and evs[-1]["ram"] == "live"
    assert emmc_slots(world) == {1} and ram_slots(world) == {1}


def test_floor_restarts_before_the_save(world):
    """A restart between the change and its save: the Floor comes back with the eMMC's look (the old one). The next
    connect reads it and the same look goes to RAM again and is saved."""
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()
    world.floor.mem[fl.HDR - LO:fl.HDR - LO + 0x3000] = bytes(0x3000)     # the restart
    opened(world.floor)
    assert ram_slots(world) == {0}
    w2 = worker(world, SLOTS, "dusk")
    w2.read()
    w2.look()
    assert ram_slots(world) == {1}
    w2.save()
    assert emmc_slots(world) == {1}


# ---- through the bridge --------------------------------------------------------------------------------------------------

def test_the_worker_through_the_bridge(world):
    sent(world)
    f = world.bridge()
    world.input(SLOTS, default="dusk")
    q = queue.Queue()
    for ask in ({"do": "look"}, {"do": "quit"}):
        q.put(ask)
    fl.JSON_OUT = True
    fl.CHOICE = hx_link.choose()
    try:
        assert fl.live(str(world.tmp / "store.json"), world.record, q) == 0
    finally:
        fl.CHOICE = None
    evs = events(world)
    assert [e["event"] for e in evs] == ["state", "live", "saved"], evs
    assert all(e["link"] == "bridge" for e in evs)
    assert evs[1]["requests"] == 3 + N and evs[2]["emmc"] == ["header"]
    assert ram_slots(world) == {1} and emmc_slots(world) == {1}
    only_the_bridge(f)
    peeks = [k for k in f.pokes if k[2] == "peek"]
    assert len([c for c in f.commands if c == 0x52]) == 3, "1 window to read, 2 to save"
    assert peeks
    assert not any(world.floor.mem[LOOK_A[0] - LO:LOOK_A[1] - LO])


def test_stale_state_after_a_restart_is_read_again(world):
    """The Floor restarted after the state was read, and nothing said so: the fast transfer is gone, so the save's check
    finds the buffer not as sent and writes nothing. The worker reads the Floor again and the look goes on from there."""
    sent(world)
    f = world.bridge()
    world.input(SLOTS, default="dusk")
    fl.JSON_OUT = True
    fl.CHOICE = hx_link.choose()
    q = queue.Queue()
    w = fl.Live(str(world.tmp / "store.json"), world.record)
    try:
        w.read()
        w.look()
        # the restart: RAM is the boot's again (Focus View not open), the fast transfer gone
        world.floor.mem[fl.HDR - LO:fl.HDR - LO + 0x3000] = bytes(0x3000)
        world.floor.mem[fl.ICON_RAM - LO:fl.ICON_RAM - LO + 0x1000] = bytes(0x1000)
        f.bulk = False
        before = len(world.floor.writes)
        with pytest.raises(fl.Stop) as e:
            w.save()
        assert e.value.extra["why"] == "stale" and w.st is None
        assert len(world.floor.writes) == before, "nothing written"
        w.read()
        assert w.st.ram == "next-open"
        w.look()
        w.save()
        assert emmc_slots(world) == {1}
    finally:
        fl.CHOICE = None


def test_gone_when_the_pipe_goes(world, monkeypatch):
    sent(world)
    f = world.bridge()
    world.input(SLOTS, default="dusk")
    fl.JSON_OUT = True
    fl.CHOICE = hx_link.choose()
    q = queue.Queue()
    monkeypatch.setattr(fl.hx_link, "pipe_exists", lambda name: False)     # (HX Edit closes after the read)
    try:
        assert fl.live(str(world.tmp / "store.json"), world.record, q) == 0
    finally:
        fl.CHOICE = None
    assert events(world)[-1]["event"] == "gone"


def test_once_from_the_command_line(world):
    sent(world)
    world.bridge()
    code, evs = world.run("live", "--once", "--input", world.input(SLOTS, default="dusk"), "--record", world.record)
    assert code == 0 and [e["event"] for e in evs] == ["state", "live", "saved"]
    assert emmc_slots(world) == {1} and ram_slots(world) == {1}


def test_bulk_runs_one_write_a_region():
    """A category's scene: runs all over the slot bytes. With the fast transfer they go as one write a region."""
    base = fl.HDR + fl.BG_SLOTS
    old = bytes(600)
    new = bytearray(old)
    for k in (10, 11, 200, 590):
        new[k] = 7
    runs = fl._diff(base, 0, old, bytes(new))
    assert len(runs) == 3 and fl.requests_for(runs) == 3 * 3 + 4
    merged = fl._bulk_runs(runs, [(base, bytes(new))])
    assert merged == [(base + 10, bytes(new[10:591]))] and fl.requests_for(merged) == 3 + 2
    short = fl._bulk_runs([(base + 598, b"\x07")], [(base, bytes(new))])
    assert short == [(base + 568, bytes(new[568:600]))], "at least 32 bytes, inside the region"
    mode = fl._bulk_runs([(fl.HDR + fl.BG_MODE, b"\x01")], [(fl.HDR + fl.BG_MODE, b"\x01\x00")])
    assert mode == [(fl.HDR + fl.BG_MODE, b"\x01")], "a region under 32 bytes stays byte by byte (Look A's word is next to it)"


# ---- write_many -----------------------------------------------------------------------------------------------------------

def test_write_many_writes_nothing_when_a_span_did_not_arrive(world, monkeypatch):
    sent(world)
    world.usb()
    from test_floor_manifest import Poke
    p = Poke(world.floor)
    p.bulk = True
    real = p.write_bulk

    def lossy(addr, data):
        real(addr, data[:-1] + bytes([data[-1] ^ 1]))
    p.write_bulk = lossy
    before = len(world.floor.writes)
    with pytest.raises(fl.fea.floor_emmc.NotWritten) as e:
        fl.fea.floor_emmc.write_many(p, [(0x400000, bytes(512)), (0x45FFFE, bytes(1024))])
    assert e.value.why == "not-intact" and len(world.floor.writes) == before


def test_write_many_bounds():
    em = fl.fea.floor_emmc
    with pytest.raises(AssertionError):
        em.write_many(None, [(0x3FFFFF, bytes(512))])
    with pytest.raises(AssertionError):
        em.write_many(None, [(0x400000, bytes(em.MAX * 512))])     # (with its stub it would reach Look A)


def test_the_sim_runs_the_chain_the_tool_sends():
    import floor_link_sim
    assert floor_link_sim.CHAIN == fl.fea.floor_emmc.CHAIN and floor_link_sim.SAME == fl.fea.floor_emmc.SAME


# ---- the save's check, a failed span, the retry ------------------------------------------------------------------------

def _capture_change(world):
    sent(world)
    w = worker(world, dict(SLOTS, **{"29": {"ident": "tweed_bassman"}}), "studio")
    w.read()
    w.look()
    return w


def test_a_failed_span_stops_the_rest(world):
    """The header's write fails: the manifest after it is not written (it would name slots the header doesn't have)."""
    w = _capture_change(world)
    f = world.floor
    header = [sector for what, sector, _ in w.st.waiting["emmc"] if what == "header"][0]
    f.fail = {header: -5}
    man = f.sectors(fm.SECTOR, fm.SECTORS)
    before = len(f.writes)
    with pytest.raises(fl.Stop) as e:
        w.save()
    x = e.value.extra
    assert x["why"] == "save-failed" and x["written"] == ["icon header"] and x["not_written"] == ["header", "manifest"]
    assert "error -5" in str(e.value)
    assert w.not_saving == "save-failed" and w.st is not None and w.st.waiting is None, "saving off, the state kept"
    assert [s for s, _ in f.writes[before:]] == [fl.fea.ICON_STORE + 3], "the icon header only"
    assert f.sectors(fm.SECTOR, fm.SECTORS) == man, "the manifest untouched"


def test_the_save_checks_the_card_before_it_writes(world):
    """Someone wrote the store header since the state was read (a send from elsewhere, a look over USB): the save writes
    nothing rather than put the state's old sectors back, and says stale."""
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()
    f = world.floor
    other = bytearray(f.sectors(fl.fea.STORE + 4, 1))
    other[100] ^= 0xFF
    f.put(fl.fea.STORE + 4, bytes(other))
    f.windows = 0
    before = len(f.writes)
    with pytest.raises(fl.Stop) as e:
        w.save()
    assert e.value.extra["why"] == "stale" and e.value.extra["written"] == []
    assert len(f.writes) == before and f.sectors(fl.fea.STORE + 4, 1) == bytes(other)
    assert f.windows == 2, "the check costs no window"


def test_the_check_covers_the_store_and_every_sector_written(world):
    w = _capture_change(world)
    spans = [(sector, blob) for _, sector, blob in w.st.waiting["emmc"]] + [(fm.SECTOR, bytes(fm.SIZE))]
    expect = fl.saved_as(w.st, spans)
    covered = {s + k for s, data in expect for k in range(len(data) // 512)}
    assert fl.fea.STORE in covered
    assert all(s + k in covered for s, data in spans for k in range(len(data) // 512))
    for s, data in expect:
        assert world.floor.sectors(s, len(data) // 512) == data, "the card as the state says"


def test_the_save_pauses_between_its_windows(world, monkeypatch):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()
    f = world.floor
    f.windows = 0
    at = []
    monkeypatch.setattr(w, "_gap", lambda p: at.append(f.windows))
    w.save()
    assert at == [1], "after the window that checks what was sent, before the one that reads the results"


def _loop(world, monkeypatch, w, asks, keep=False, mid_save=True):
    """fl.live() with this worker. keep: live()'s first read keeps the worker's state as it is (a change waiting).
    mid_save False: a save takes no asks meanwhile (each ask after a save waits for it, as before)."""
    reads = []
    if not mid_save:
        monkeypatch.setattr(w, "_between", lambda: None)
    real = w.read

    def read():
        reads.append(1)
        if not (keep and len(reads) == 1):
            real()
    monkeypatch.setattr(w, "read", read)
    monkeypatch.setattr(fl, "Live", lambda *a, **k: w)
    q = queue.Queue()
    for ask in asks:
        q.put(ask)
    code = fl.live(w.store, w.record_path, q)
    return code, reads


def test_stale_is_tried_once_then_left_to_apply_now(world, monkeypatch):
    """A card that keeps changing under the save: one read and try again, then a plain error (the editor's Apply now),
    and no more windows until the next change is asked."""
    sent(world)
    w = worker(world, SLOTS, "dusk")

    def changed(p, spans, *more, **kw):
        raise fl.fea.floor_emmc.NotWritten("changed", "the eMMC does not hold what the state says: nothing written")
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", changed)
    code, reads = _loop(world, monkeypatch, w, [{"do": "look", "look": "A"}, {"do": "save"}, {"do": "save"},
                                                {"do": "save"}, {"do": "quit"}])
    assert code == 0
    errs = [e for e in events(world) if e["event"] == "error"]
    assert [e["why"] for e in errs] == ["stale", "stale-again"], errs
    assert errs[-1]["look"] == "A" and errs[-1]["unsaved"] is True
    assert len(reads) == 2, "the first read and one more"


def test_a_failed_write_is_not_tried_again_by_itself(world, monkeypatch):
    """A write that failed: saving stops for this worker. The next changes go to RAM from the state as it is (no read:
    the first window showed everything as sent, so the Floor did not restart), and no save is tried, by itself or at
    the end; each "live" says saving is off, so the editor leaves the look pending (Apply now)."""
    w = _capture_change(world)
    events(world)
    f = world.floor
    header = [sector for what, sector, _ in w.st.waiting["emmc"] if what == "header"][0]
    f.fail = {header: -5}
    calls = []
    real = fl.fea.floor_emmc.write_many
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    other = world.input(dict(SLOTS, **{"29": {"ident": "tweed_bassman"}}), default="dusk")
    code, reads = _loop(world, monkeypatch, w, [{"do": "save"}, {"do": "look", "input": other, "look": "B"},
                                                {"do": "save"}, {"do": "quit"}], keep=True, mid_save=False)
    assert code == 0 and len(reads) == 1, "no read after the failure"
    evs = events(world)
    errs = [e for e in evs if e["event"] == "error"]
    assert len(errs) == 1 and errs[0]["why"] == "save-failed" and errs[0]["written"] == ["icon header"], errs
    assert errs[0]["not_saving"] == "save-failed"
    live = [e for e in evs if e["event"] == "live"]
    assert live and live[-1]["look"] == "B" and live[-1]["not_saving"] == "save-failed" and live[-1]["saving"] is False
    assert live[-1]["requests"] > 0 and ram_slots(world) == {1}, "the change went to RAM"
    assert calls == [1], "one save only: the one that failed"
    assert not [e for e in evs if e["event"] == "saved"]


def test_a_failed_check_read_stops_saving_and_keeps_the_state(world, monkeypatch):
    """A read for the save's check fails (NotWritten "check-failed": nothing written): saving stops, the state is kept,
    the next change goes to RAM with no read."""
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()

    def check_failed(p, spans, *more, **kw):
        raise fl.fea.floor_emmc.NotWritten("check-failed", "read 0x400000 x 1 for the check: error -3: nothing written")
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", check_failed)
    with pytest.raises(fl.Stop) as e:
        w.save()
    assert e.value.extra["why"] == "save-failed" and e.value.extra["not_saving"] == "save-failed"
    st = w.st
    assert st is not None and st.waiting is None
    world.input(SLOTS, default="studio")
    w.look(None, "B")
    assert w.st is st and st.waiting is None and w.due() is None


def test_a_window_that_failed_stops_saving_and_reads_again_at_the_next_change(world, monkeypatch):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()

    def gone(p, spans, *more, **kw):
        raise SystemExit("peek: no reply")
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", gone)
    with pytest.raises(fl.Stop) as e:
        w.save()
    assert e.value.extra["why"] == "save-failed" and w.st is None and w.not_saving == "save-failed"
    w.look(None, "B")
    assert w.st is not None and w.st.waiting is None, "read again, RAM only"


def test_stale_again_stops_saving(world, monkeypatch, tmp_path):
    sent(world)
    other = tmp_path / "b.json"
    other.write_text(Path(world.input(SLOTS, default="studio")).read_text(encoding="utf-8"), encoding="utf-8")
    w = worker(world, SLOTS, "dusk")

    def changed(p, spans, *more, **kw):
        raise fl.fea.floor_emmc.NotWritten("changed", "the eMMC does not hold what the state says: nothing written")
    monkeypatch.setattr(fl.fea.floor_emmc, "write_many", changed)
    code, reads = _loop(world, monkeypatch, w, [{"do": "look", "look": "A"}, {"do": "save"}, {"do": "save"},
                                                {"do": "look", "input": str(other), "look": "B"}, {"do": "save"},
                                                {"do": "quit"}])
    evs = events(world)
    assert [e.get("why") for e in evs if e["event"] == "error"] == ["stale", "stale-again"], evs
    live = [e for e in evs if e["event"] == "live"]
    assert live[-1]["look"] == "B" and live[-1]["not_saving"] == "stale-again" and live[-1]["saving"] is False
    assert len(reads) == 3, "the first read, the stale one, and once more for the change after stale-again"


def test_the_look_asked_is_named_in_live_and_saved(world, tmp_path):
    """Each change its own store file and name: the answer says which look it was, and a save says which one it saved
    (the latest), so the editor marks exactly that one applied."""
    sent(world)
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(Path(world.input(SLOTS, default="dusk")).read_text(encoding="utf-8"), encoding="utf-8")
    b.write_text(Path(world.input(SLOTS, default="studio")).read_text(encoding="utf-8"), encoding="utf-8")
    w = worker(world, SLOTS, "neon")                # (--input: neither)
    w.read()
    w.look(str(a), "A")
    assert events(world)[-1]["look"] == "A" and ram_slots(world) == {1}
    a.write_text("{}", encoding="utf-8")            # (the asker moved on: A's file is not read again)
    w.look(str(b), "B")
    world.input(dict(SLOTS, **{"29": {"ident": "plexi_100"}}), default="dusk")
    w.look(None, "C")
    w.save()
    evs = events(world)
    assert [e.get("look") for e in evs] == ["B", "C", "C"] and evs[-1]["event"] == "saved"


# ---- the paint after a change, and the stream kept between quick changes ------------------------------------------------

def test_no_paint_unless_asked(world):
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.read()
    w.look()
    assert world.floor.paints == [] and events(world)[-1]["painted"] is None


def test_paint_all_after_a_change_that_wrote_ram(world):
    """--paint all: INVALIDATE_ALL called straight after the RAM writes (nothing of ours runs), 4 requests more; a look
    that writes no RAM asks no paint."""
    sent(world)
    w = worker(world, SLOTS, "dusk")
    w.paint = "all"
    w.read()
    f = world.floor
    f.requests = 0
    w.look()
    live = events(world)[-1]
    assert f.paints == ["all"] and live["painted"] == "all"
    assert live["requests"] == 3 + N + 4 and f.requests == 3 + N + 4
    w.look()                                        # (the same look again: nothing to write)
    assert f.paints == ["all"] and events(world)[-1]["painted"] is None


def test_paint_layer_calls_only_a_stub_the_state_read_saw(world, monkeypatch):
    """--paint layer: the stub goes in before the state read, whose first window shows it: no extra window. A stub that
    did not arrive is never called."""
    sent(world)
    f = world.floor
    w = worker(world, SLOTS, "dusk")
    w.paint = "layer"
    f.windows = 0
    w.read()
    assert f.windows == 1, "the stub checked in the read's window"
    assert w.st.paint_ok
    w.look()
    assert f.paints == ["layer"] and events(world)[-1]["painted"] == "layer"
    f.paints.clear()
    monkeypatch.setattr(fl, "paint_stub", lambda p: None)
    f.mem[fl.PAINT_STUB - LO:fl.PAINT_STUB - LO + 12] = bytes(12)
    w2 = worker(world, SLOTS, "studio")
    w2.paint = "layer"
    w2.read()
    assert not w2.st.paint_ok
    w2.look()
    assert f.paints == [] and events(world)[-1]["painted"] is None


def test_the_paint_stub_is_the_request_with_1_0():
    import struct as st_
    words = st_.unpack("<4HI", fl.PAINT_CODE)
    assert words == (0x2001, 0x2100, 0x4B00, 0x4718, 0x2808A061)       # movs r0,#1; movs r1,#0; ldr r3,[pc]; bx r3
    assert fl.PAINT_STUB % 4 == 0 and (fl.PAINT_STUB + 4 + 4) & ~3 == fl.PAINT_STUB + 8, "the literal where ldr reads it"
    assert not (0x29F02000 <= fl.PAINT_STUB < 0x29F02080 or 0x29F02100 <= fl.PAINT_STUB < 0x29F0212C)
    assert fl.PAINT_STUB + 12 <= fl.fea.floor_emmc.BUF and fl.PAINT_STUB + 12 <= 0x29F60000


def test_paint_once(world):
    sent(world)
    world.usb()
    fl.JSON_OUT = True
    assert fl._main(["paint", "--paint", "layer", "--json"]) == 0
    assert fl._main(["paint", "--paint", "all", "--json"]) == 0
    evs = [e for e in events(world) if e["event"] == "painted"]
    assert [e["how"] for e in evs] == ["layer", "all"] and world.floor.paints == ["layer", "all"]


def _bridge_run(world, tmp_path, asks, hold=None, later=None, monkeypatch=None):
    """live() through the simulated bridge with these asks (a look's "input" may name "a" or "b": two looks of their
    own). later: (seconds, ask) put on the queue that long after the first "live" event. -> (events, the sim)."""
    import threading
    sent(world)
    files = {}
    for name, slots in (("a", SLOTS), ("b", dict(SLOTS, **{"29": {"ident": "tweed_bassman"}}))):
        files[name] = tmp_path / (name + ".json")
        files[name].write_text(Path(world.input(slots, default="dusk")).read_text(encoding="utf-8"), encoding="utf-8")
    f = world.bridge()
    q = queue.Queue()
    for ask in asks:
        q.put(dict(ask, input=str(files[ask["input"]])) if "input" in ask else ask)
    if later:
        say = fl.say

        def said(event, *a, **k):
            if event == "live" and not said.started:
                said.started = True
                threading.Timer(later[0], q.put, (later[1],)).start()
            return say(event, *a, **k)
        said.started = False
        monkeypatch.setattr(fl, "say", said)
    fl.JSON_OUT = True
    fl.CHOICE = hx_link.choose()
    try:
        assert fl.live(str(world.tmp / "store.json"), world.record, q, paint="all", hold=hold) == 0
    finally:
        fl.CHOICE = None
    return events(world), f


def test_quick_changes_share_one_stream(world, tmp_path):
    """Two quick changes: the second needs no new stream (no purge, no SYN), nor does the save after them."""
    evs, f = _bridge_run(world, tmp_path, [{"do": "look", "input": "a", "look": "A"},
                                          {"do": "look", "input": "b", "look": "B"}, {"do": "quit"}])
    assert [e["event"] for e in evs] == ["state", "live", "live", "saved"], evs
    assert f.clients == 2, "the read, then one stream for both changes and the save"
    assert world.floor.paints == ["all", "all"]
    only_the_bridge(f)


def test_without_a_hold_each_change_opens_a_stream(world, tmp_path):
    evs, f = _bridge_run(world, tmp_path, [{"do": "look", "input": "a", "look": "A"},
                                          {"do": "look", "input": "b", "look": "B"}, {"do": "quit"}], hold=0)
    assert f.clients == 4
    only_the_bridge(f)


def test_a_kept_stream_is_let_go_when_its_hold_is_over(world, tmp_path, monkeypatch):
    """Kept 0.2 s, read meanwhile; nothing more asked: let go (its FIN out) before the quit that comes later."""
    evs, f = _bridge_run(world, tmp_path, [{"do": "look", "input": "a", "look": "A"}], hold=0.2,
                         later=(0.8, {"do": "quit"}), monkeypatch=monkeypatch)
    assert [e["event"] for e in evs][:2] == ["state", "live"]
    assert f.clients == 3, "the read, the change, the save"
    only_the_bridge(f)


# ---- a change never waits for a save ------------------------------------------------------------------------------------
# A save: the buffer up, window 1 (checks it), the chain (the only step that writes the card), the gap, window 2 (the
# results). Look A is being saved; look B is asked at each of those steps.

def _two_looks(world, b_slots=None, b_default="dusk"):
    sent(world)                                     # (saved: studio, capture slot 21)
    a = world.tmp / "a.json"
    a.write_text(Path(world.input(SLOTS, default="dusk")).read_text(encoding="utf-8"), encoding="utf-8")
    b = world.tmp / "b.json"
    b.write_text(Path(world.input(b_slots or dict(SLOTS, **{"29": {"ident": "tweed_bassman"}}), default=b_default))
                 .read_text(encoding="utf-8"), encoding="utf-8")
    fl.JSON_OUT = True
    w = fl.Live(str(a), world.record, paint="all", hold=0)
    w.commands = queue.Queue()
    w.read()
    w.look(None, "A")
    events(world)
    return w, str(a), str(b)


def _ask_b(w, b):
    w.commands.put({"do": "look", "input": b, "look": "B"})


def _on_window(monkeypatch, k, then):
    """then() when the save's k-th window (1 or 2) starts."""
    mod = fl.fea.floor_emmc.floor_peek
    make = mod.Peek
    seen = [0]

    class Watched:
        def __init__(self, ctl):
            self.real = make(ctl)

        def window(self, base):
            seen[0] += 1
            if seen[0] == k:
                then()
            return self.real.window(base)

        def __getattr__(self, name):
            return getattr(self.real, name)
    monkeypatch.setattr(mod, "Peek", Watched)


def _in_gap(monkeypatch, w, b):
    """B asked when the first save's gap starts (once)."""
    real = w._gap
    asked = []

    def gap(p):
        if not asked:
            asked.append(1)
            _ask_b(w, b)
        return real(p)
    monkeypatch.setattr(w, "_gap", gap)


def _finish(world, w):
    """What live() does after the save: the asks still waiting, then the saves left."""
    while not w.commands.empty() or w.deferred:
        ask = w.deferred.pop(0) if w.deferred else w.commands.get_nowait()
        w.look(ask["input"], ask["look"])
    for _ in range(3):
        if w.due() is None:
            break
        w.save()
    return events(world)


def _settled(world, w, path):
    """The look in `path` is on the Floor and saved: nothing left to write, to RAM or the eMMC, and the card as the state
    says."""
    fl.fea.STORE_INPUT = fl.store_input.load(path)
    plan = fl.live_plan(fl.fea.STORE_INPUT, fl.load_record(world.record), w.st)
    assert plan["emmc"] == [] and plan["ram"] == [] and plan["slots"] is None
    assert world.floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS) == w.st.emmc_hdr
    assert w.st.waiting is None


def _order(evs):
    return [(e["event"], e.get("look")) for e in evs if e["event"] in ("live", "saved")]


@pytest.mark.parametrize("phase", ["upload", "window 1"])
def test_a_change_before_the_chain_goes_at_once_and_puts_the_save_off(world, monkeypatch, phase):
    """B goes to RAM (and is painted) as soon as the step under way ends; A's save writes nothing; one save, of B."""
    w, a, b = _two_looks(world)
    f = world.floor
    if phase == "upload":
        _ask_b(w, b)                                # (on the queue when the buffer is up)
    else:
        _on_window(monkeypatch, 1, lambda: _ask_b(w, b))
    writes, f.windows = len(f.writes), 0
    w.save()
    evs = events(world)
    assert _order(evs) == [("live", "B")], "B at once; A's save put off, nothing said saved"
    assert evs[0]["painted"] == "all" and evs[0]["requests"] > 0
    assert len(f.writes) == writes, "nothing written to the card"
    assert f.windows == (0 if phase == "upload" else 1), "put off before the next window"
    assert w.st.waiting["look"] == "B"
    evs = _finish(world, w)
    assert _order(evs) == [("saved", "B")]
    _settled(world, w, b)


@pytest.mark.parametrize("phase", ["chain", "gap"])
def test_a_change_after_the_chain_goes_at_once_and_is_saved_next(world, monkeypatch, phase):
    """B goes to RAM in the gap, before window 2; A's save finishes; B is planned again against the eMMC as saved."""
    w, a, b = _two_looks(world)
    f = world.floor
    if phase == "chain":
        real = w._commit
        monkeypatch.setattr(w, "_commit", lambda: (lambda go: (go and f.windows == 1 and _ask_b(w, b), go)[1])(real()))
    else:
        _in_gap(monkeypatch, w, b)
    f.windows = 0
    windows_at_b = []
    say = fl.say
    monkeypatch.setattr(fl, "say", lambda event, *x, **k: (event == "live" and windows_at_b.append(f.windows),
                                                           say(event, *x, **k))[1])
    w.save()
    assert windows_at_b == [1], "B went before window 2"
    assert _order(events(world)) == [("live", "B"), ("saved", "A")]
    assert w.st.waiting is not None and w.st.waiting["look"] == "B"
    assert [e for e, _, _ in w.st.waiting["emmc"]] == ["icon header", "header"], "only what B adds to the saved A"
    assert _order(_finish(world, w)) == [("saved", "B")]
    _settled(world, w, b)


def test_a_change_during_window_2_goes_right_after_it(world, monkeypatch):
    w, a, b = _two_looks(world)
    _on_window(monkeypatch, 2, lambda: _ask_b(w, b))
    w.save()
    assert _order(events(world)) == [("saved", "A")]
    assert _order(_finish(world, w)) == [("live", "B"), ("saved", "B")]
    _settled(world, w, b)


def test_back_to_the_saved_look_before_the_chain_saves_nothing(world, monkeypatch):
    w, a, b = _two_looks(world, b_slots=SLOTS, b_default="studio")
    f = world.floor
    _on_window(monkeypatch, 1, lambda: _ask_b(w, b))
    writes = len(f.writes)
    w.save()
    assert _order(events(world)) == [("live", "B")] and w.st.waiting is None and w.due() is None
    assert len(f.writes) == writes and ram_slots(world) == {0} and emmc_slots(world) == {0}


def test_back_to_the_saved_look_after_the_chain_is_saved_back(world, monkeypatch):
    w, a, b = _two_looks(world, b_slots=SLOTS, b_default="studio")
    _in_gap(monkeypatch, w, b)
    w.save()
    assert emmc_slots(world) == {1} and ram_slots(world) == {0}, "A saved, B on the screen"
    assert _order(events(world)) == [("live", "B"), ("saved", "A")]
    assert _order(_finish(world, w)) == [("saved", "B")]
    assert emmc_slots(world) == {0}
    _settled(world, w, b)


def test_past_save_latest_a_change_no_longer_puts_the_save_off(world, monkeypatch):
    w, a, b = _two_looks(world)
    clock = [w.st.first + fl.SAVE_LATEST]
    w.clock = lambda: clock[0]
    _on_window(monkeypatch, 1, lambda: _ask_b(w, b))
    w.save()
    assert _order(events(world)) == [("live", "B"), ("saved", "A")], "A saved all the same, B next"
    assert _order(_finish(world, w)) == [("saved", "B")]
    _settled(world, w, b)


def test_asks_other_than_looks_wait_for_the_save(world, monkeypatch):
    """A "quit" asked during a save is the loop's next, with what came after it; the save takes no look after it."""
    w, a, b = _two_looks(world)
    _on_window(monkeypatch, 1, lambda: (w.commands.put({"do": "quit"}), _ask_b(w, b)))
    w.save()
    assert _order(events(world)) == [("saved", "A")]
    assert w.deferred == [{"do": "quit"}] and w.commands.qsize() == 1


def test_a_failing_change_during_a_save_is_said_and_the_save_goes_on(world, monkeypatch):
    w, a, b = _two_looks(world)
    bad = world.tmp / "bad.json"
    bad.write_text("{", encoding="utf-8")
    _on_window(monkeypatch, 1, lambda: w.commands.put({"do": "look", "input": str(bad), "look": "bad"}))
    w.save()
    evs = events(world)
    assert [e["event"] for e in evs] == ["error", "saved"] and evs[0]["look"] == "bad"
    assert emmc_slots(world) == {1}


def test_the_loop_sends_a_change_during_a_save(world, monkeypatch):
    """Through live(): a save is due (SAVE_QUIET 0), B is asked while window 1 runs: B's "live" comes before the save
    ends, and quit saves B."""
    w, a, b = _two_looks(world)
    monkeypatch.setattr(fl, "SAVE_QUIET", 0)
    _on_window(monkeypatch, 1, lambda: (_ask_b(w, b), w.commands.put({"do": "quit"})))
    monkeypatch.setattr(w, "read", lambda: None)
    monkeypatch.setattr(fl, "Live", lambda *x, **k: w)
    q = w.commands
    q.put({"do": "tick"})
    assert fl.live(w.store, w.record_path, q) == 0
    assert _order(events(world)) == [("live", "B"), ("saved", "B")]
    _settled(world, w, b)


def test_a_change_during_a_save_never_closes_the_save_s_stream(world, monkeypatch):
    """(With --hold 0 a change lets its stream go at once: not the save's, which the save closes itself.)"""
    w, a, b = _two_looks(world)
    closed = []
    real = w._link

    def link():
        p = real()
        if not hasattr(p, "_watched"):
            p._watched, close = True, p.close
            p.close = lambda: (closed.append(len(events_seen)), close())
        return p
    events_seen = []
    say = fl.say
    monkeypatch.setattr(fl, "say", lambda event, *x, **k: (events_seen.append(event), say(event, *x, **k))[1])
    monkeypatch.setattr(w, "_link", link)
    _on_window(monkeypatch, 1, lambda: _ask_b(w, b))
    w.save()
    assert events_seen == ["live"] and closed == [1], "closed once, by the save, after B went"


def test_saved_says_when_a_newer_look_still_waits(world, monkeypatch):
    """B went out after A's chain: A's "saved" says B still waits (saving, waiting "B"); B's own says nothing waits."""
    w, a, b = _two_looks(world)
    _in_gap(monkeypatch, w, b)
    w.save()
    saved = [e for e in events(world) if e["event"] == "saved"]
    assert [(e["look"], e["saving"], e["waiting"]) for e in saved] == [("A", True, "B")]
    saved = [e for e in _finish(world, w) if e["event"] == "saved"]
    assert [(e["look"], e["saving"], e["waiting"]) for e in saved] == [("B", False, None)]


def test_saved_says_nothing_waits_when_the_newer_look_is_the_one_saved(world, monkeypatch):
    """B back to A after the chain (A asked again): nothing left to save, so A's "saved" says nothing waits."""
    w, a, b = _two_looks(world)
    real = w._gap
    monkeypatch.setattr(w, "_gap", lambda p: (w.commands.put({"do": "look", "input": a, "look": "A"}), real(p))[1]
                        if not getattr(w, "_asked_once", False) and not setattr(w, "_asked_once", True) else real(p))
    w.save()
    saved = [e for e in events(world) if e["event"] == "saved"]
    assert [(e["look"], e["saving"], e["waiting"]) for e in saved] == [("A", False, None)]
    assert w.st.waiting is None


# ---- look sync, stage 2: two looks, the one shown (RAM) and the one saved (the card) -------------------------------------
# (hx-edit-unbound docs/LIVE_LOOK.md section 11: a preset's own look is a draft until the preset is saved in HX Edit)

def _look(world, name, stored, default="studio"):
    """A store file of its own: the defaults `default`, and the presets' own backgrounds {setlist * 128 + preset: scene}."""
    obj = json.loads(Path(world.input(SLOTS, default=default)).read_text(encoding="utf-8"))
    obj["backgrounds"]["assign"]["stored"] = {str(k): v for k, v in stored.items()}
    path = world.tmp / f"{name}.json"
    path.write_text(json.dumps(obj), encoding="utf-8")
    return str(path)


def _stb_ram(world):
    return bytes(world.floor.mem[fl.STB - LO:fl.STB - LO + 1024])


def _stb_card(world):
    import bg_store
    return world.floor.sectors(bg_store.STORED_SEC, 2)


def _scene(blob, preset):
    return blob[8 + preset]


SCENE = {"studio": 0, "dusk": 1}


def _two_look_worker(world):
    sent(world)
    w = worker(world, SLOTS, "studio")
    w.read()
    events(world)
    return w


def test_a_draft_shows_at_once_and_is_not_saved(world):
    w = _two_look_worker(world)
    card, writes = _stb_card(world), len(world.floor.writes)
    w.look(_look(world, "draft", {5: "dusk"}), "D", _look(world, "saved", {}))
    live = events(world)[-1]
    assert _scene(_stb_ram(world), 5) == SCENE["dusk"], "on the Floor's screen now"
    assert live["draft"] is True and live["saving"] is False and live["writes"] >= 1
    assert w.due() is None and len(world.floor.writes) == writes and _stb_card(world) == card, "nothing for the card"


def test_save_preset_saves_the_draft_with_no_ram_write(world):
    w = _two_look_worker(world)
    w.look(_look(world, "draft", {5: "dusk"}), "D", _look(world, "saved", {}))
    events(world)
    ram = _stb_ram(world)
    w.look(_look(world, "shown", {5: "dusk"}), "S", _look(world, "kept", {5: "dusk"}))
    live = events(world)[-1]
    assert live["writes"] == 0 and live["draft"] is False and live["saving"] is True, "RAM shows it already"
    assert _stb_ram(world) == ram
    import bg_store
    writes = len(world.floor.writes)
    w.save()
    saved = events(world)[-1]
    assert saved["event"] == "saved" and saved["look"] == "S" and saved["emmc"] == ["scene table"]
    assert world.floor.writes[writes:] == [(bg_store.STORED_SEC, 2)], "the scene table's two sectors, nothing else"
    assert _scene(_stb_card(world), 5) == SCENE["dusk"] and _stb_card(world) == _stb_ram(world)


def test_discard_puts_the_saved_look_back_on_the_screen_and_saves_nothing(world):
    w = _two_look_worker(world)
    before_ram, card, writes = _stb_ram(world), _stb_card(world), len(world.floor.writes)
    w.look(_look(world, "draft", {5: "dusk"}), "D", _look(world, "saved", {}))
    w.look(_look(world, "back", {}), "B", _look(world, "saved2", {}))
    live = events(world)[-1]
    assert live["draft"] is False and live["saving"] is False and live["writes"] >= 1
    assert _stb_ram(world) == before_ram and w.due() is None
    assert len(world.floor.writes) == writes and _stb_card(world) == card


def test_a_default_change_with_a_draft_open_saves_only_the_default(world):
    w = _two_look_worker(world)
    card_stb = _stb_card(world)
    w.look(_look(world, "draft", {5: "dusk"}), "D", _look(world, "saved", {}))
    w.look(_look(world, "draft-dusk", {5: "dusk"}, default="dusk"), "E", _look(world, "saved-dusk", {}, default="dusk"))
    live = events(world)[-1]
    assert live["draft"] is True and live["saving"] is True
    assert ram_slots(world) == {SCENE["dusk"]} and _scene(_stb_ram(world), 5) == SCENE["dusk"]
    writes = len(world.floor.writes)
    w.save()
    saved = events(world)[-1]
    assert saved["emmc"] == ["header"] and world.floor.writes[writes:] == [(fl.fea.STORE + 4, 1)]
    assert emmc_slots(world) == {SCENE["dusk"]}, "the default is on the card"
    assert _stb_card(world) == card_stb, "the draft did not ride along"


def test_a_draft_never_reaches_the_card(world):
    """Draft, a default change, another draft, a discard, a save: after each step the card's scene table is the saved
    one, and the only scene table write is the save's."""
    import bg_store
    w = _two_look_worker(world)
    empty = _stb_card(world)
    start = len(world.floor.writes)
    steps = [({5: "dusk"}, {}, "studio"),                   # a draft
             ({5: "dusk"}, {}, "dusk"),                     # a default change while it is open
             ({5: "dusk", 6: "studio"}, {}, "dusk"),        # more of the draft
             ({}, {}, "dusk"),                              # discarded
             ({6: "dusk"}, {}, "dusk"),                     # another draft
             ({6: "dusk"}, {6: "dusk"}, "dusk")]            # saved
    for k, (shown, kept, default) in enumerate(steps):
        w.look(_look(world, f"s{k}", shown, default), f"L{k}", _look(world, f"k{k}", kept, default))
        assert [_scene(_stb_ram(world), p) for p in (5, 6)] == \
            [SCENE.get(shown.get(p), 0xFF) for p in (5, 6)], f"step {k}: the screen shows the draft"
        if w.due() is not None:
            w.save()
        card = _stb_card(world)
        assert [_scene(card, p) for p in (5, 6)] == [SCENE.get(kept.get(p), 0xFF) for p in (5, 6)], f"step {k}"
    stb_writes = [x for x in world.floor.writes[start:] if x[0] == bg_store.STORED_SEC]
    assert stb_writes == [(bg_store.STORED_SEC, 2)], "the scene table written once: at the save"
    assert _stb_card(world) != empty and _scene(_stb_card(world), 6) == SCENE["dusk"]


def test_one_look_as_before(world):
    """An ask without "saved" (an editor before CONTRACT 6): one look, shown and saved alike."""
    w = _two_look_worker(world)
    w.look(_look(world, "one", {5: "dusk"}), "O")
    live = events(world)[-1]
    assert live["draft"] is False and live["saving"] is True
    w.save()
    assert _scene(_stb_card(world), 5) == SCENE["dusk"] == _scene(_stb_ram(world), 5)


def test_the_loop_takes_the_saved_look(world, monkeypatch):
    w = _two_look_worker(world)
    card = _stb_card(world)
    code, _ = _loop(world, monkeypatch, w, [{"do": "look", "look": "D", "input": _look(world, "draft", {5: "dusk"}),
                                             "saved": _look(world, "saved", {})}, {"do": "quit"}])
    evs = events(world)
    assert code == 0 and [e["event"] for e in evs if e["event"] in ("live", "saved")] == ["live"]
    assert _scene(_stb_ram(world), 5) == SCENE["dusk"] and _stb_card(world) == card, "quit saves nothing of a draft"


def test_a_late_focus_view_gets_the_draft_not_only_the_saved_look(world):
    """Focus View not opened at the change, opened before the save: it is caught up with what is shown (the draft too)."""
    world.usb()
    code, _ = world.send(SLOTS)
    assert code == 0
    w = worker(world, SLOTS, "studio")
    w.read()
    w.look(_look(world, "draft", {5: "dusk"}, default="dusk"), "D", _look(world, "saved", {}, default="dusk"))
    opened(world.floor)
    w.save()
    saved = events(world)[-1]
    assert "focus" in saved["late"]
    assert _scene(_stb_ram(world), 5) == SCENE["dusk"] and _scene(_stb_card(world), 5) == 0xFF
    assert ram_slots(world) == {SCENE["dusk"]} == emmc_slots(world)


def test_contract_6_says_live_takes_two_looks():
    import store_input
    assert store_input.CONTRACT >= 6


def test_scenes_reads_the_card_and_the_screen_and_writes_nothing(world):
    """floor_look.py scenes (the live checklist's read-only check): a draft is on the screen, not on the card."""
    w = _two_look_worker(world)
    w.look(_look(world, "draft", {5: "dusk"}), "D", _look(world, "saved", {6: "studio"}))
    w.save()
    events(world)
    f = world.floor
    writes, mem = len(f.writes), bytes(f.mem)
    stub = slice(fl.fea.floor_emmc.STUB - LO, fl.fea.floor_emmc.BUF - LO + 0x20000)
    fl.scenes(world.record)
    ev = events(world)[-1]
    assert ev["event"] == "scenes" and ev["card"] == {"6": "studio"}
    assert ev["ram"] == {"5": "dusk"} and ev["differ"] == ["5", "6"]
    assert len(f.writes) == writes, "nothing written to the card"
    outside = bytearray(f.mem)
    outside[stub] = mem[stub]                       # (the read's own stub and window: free SDRAM, below Look A)
    assert bytes(outside) == mem, "no RAM written outside the read's stub and window"


def test_a_live_look_clears_the_nam_ids_and_the_old_icon_fill(world, monkeypatch):
    """As look's (test_capture_set): on a store the old tools sent (pictures at the NAM blocks' ids, the icon slots with
    none filled with the A2 Lite's old picture), a live change puts 0xffff in the maps at those ids (set A, set B, the
    icon store's) and in those icon slots in the RAM copies at once, and on the card at the save, the record and the
    manifest taking the new pictures hash; the next state read and change still believe the store."""
    import bg_store
    import test_capture_set as tcs
    import test_floor_link_look as tll
    monkeypatch.setattr(tll, "N", 800)                  # (World's catalog stand-ins: the NAM ids below the count)
    tcs.old_tools(monkeypatch)
    sent(world)
    f = world.floor
    nam = tcs.nam_entries

    def picture_maps(blob):
        return nam(blob, 24) + nam(blob, bg_store.SETB_MAP)
    card, icard = f.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), f.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR)
    assert 0xFFFF not in picture_maps(card) and nam(icard, 144) == [tcs.OLD_FILL] * 6
    assert table(icard, 1920).count(tcs.OLD_FILL) == 127
    w = worker(world, SLOTS, "studio")
    w.read()
    w.look()
    assert picture_maps(f.mem[fl.HDR - LO:]) == [0xFFFF] * 12, "Focus View's RAM copy at once"
    assert nam(f.mem, fl.ICON_RAM - LO + 144) == [0xFFFE] * 6
    want = [0xFFFF] * 128
    want[20] = 3
    assert table(f.mem, fl.ICON_RAM - LO + 1920) == want, "the old fill off, slot 21's icon kept"
    assert f.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS) == card, "the card at the save"
    w.save()
    hdr, ihdr = f.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), f.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR)
    assert picture_maps(hdr) == [0xFFFF] * 12 and nam(ihdr, 144) == [0xFFFE] * 6 and table(ihdr, 1920) == want
    rec = json.loads(Path(world.record).read_text(encoding="utf-8"))
    state, man, _ = fm.parse(f.sectors(fm.SECTOR, fm.SECTORS))
    assert rec["pictures_sha"] == man["pictures_sha"] == fm.pictures_sha(hdr) and fm.check(state, man, hdr) == "ok"
    events(world)
    w2 = worker(world, SLOTS, "dusk")
    w2.read()
    w2.look()
    w2.save()
    saved = [e for e in events(world) if e["event"] in ("saved", "error")]
    assert saved and saved[-1]["event"] == "saved" and saved[-1]["emmc"] == ["header"], saved
