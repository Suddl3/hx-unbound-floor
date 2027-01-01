"""A send to a Floor that has some or all of the pictures already (floor_look.py Todo, floor_index.py): what is written, what
is left out and why nothing wrong can be, on floor_usb_sim's Floor.

The index on the Floor counts only when the manifest (or the open mark of a send that stopped) names it, and every picture
left out has had a sector read from the card. Anything else: a full send."""
import json
import os
import re
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_link_look import World, fl, fm  # noqa: E402
import test_capture_set as cs  # noqa: E402
import floor_index as fx  # noqa: E402
import floor_link_sim as sim  # noqa: E402
import floor_usb_sim  # noqa: E402
import hx_ctl  # noqa: E402

em, fea = fl.fea.floor_emmc, fl.fea
SLOTS = {"21": {"ident": "small_blackface_combo"}, "22": {"ident": "tweed_bassman"}}
INDEX = range(fx.SLOTS[0], fx.SLOTS[1] + fx.SLOT_SECTORS)
FIRST = fea.STORE + fea.HDR_SECTORS             # the pictures: 2 models', then the captures', a sector each
PIECE = re.compile(r"going on from piece (\d+)")


class Sender(World):
    def __init__(self, *a):
        super().__init__(*a)
        self.mp.setenv("HX_LINK", "usb")
        self.gear, self.size, self.flags = {}, 1, []
        build = fl.fea.build

        def sized(size, scenes, assign, theme, cutout, nam=None):
            hdr, pics, _, bgs = build(size, scenes, assign, theme, cutout, nam)
            for k, colour in self.gear.items():
                pics[k] = bytes([colour, 1]) * 256
            hdr = bytearray(hdr)
            struct.pack_into("<H", hdr, 16, 16 * self.size)
            rows = fl.fea.sys.modules["bg_store"].sectors_per_bg()
            bgs = [bytes([k + 1, 7]) * (rows * 256) for k in range(len(bgs))]
            return bytes(hdr), [p * self.size for p in pics], self.size, bgs
        self.mp.setattr(fl.fea, "build", sized)

    def go(self, slots=SLOTS, *flags, default="studio", record=None):
        """One send over a fresh link -> its events; self.usb: the link's counts, self.wrote: [(sector, sectors)] written."""
        before = len(self.floor.writes)
        self.link = floor_usb_sim.UsbFloor(self.floor)
        self.link.die = self.die if hasattr(self, "die") else None
        self.mp.setattr(hx_ctl.hxu, "UsbLink", lambda *a, **k: self.link)
        self.path = self.input(slots, default)
        self.code, events = self.run("send", "--input", self.path, "--record", record or self.record, "--no-look-a", *flags)
        self.wrote = self.floor.writes[before:]
        self.start = next((e for e in events if e.get("phase") == "start"), None)
        return events

    def data(self):
        """The picture, background and icon sectors written."""
        return [s for s, n in self.wrote for s in range(s, s + n)
                if s >= FIRST and s not in INDEX and not fm.SECTOR <= s < 0x460000 and not 0x440000 <= s < 0x44000A]

    def right(self):
        """The Floor shows what this input asks for: every model's and slot's picture and icon, the backgrounds, tables."""
        inp = fl.store_input.load(self.path)
        jobs, rec = fl.plan(inp, False)
        want = {what: (s, b) for what, s, b in jobs if what in fl.TABLES}
        hdr, ihdr = self.floor.sectors(fea.STORE, 12), self.floor.sectors(fea.ICON_STORE, 10)
        assert hdr[:1792] == want["header"][1][:1792] and hdr[2048:] == want["header"][1][2048:]
        assert ihdr[:1920] == want["icon header"][1][:1920] and ihdr[2176:] == want["icon header"][1][2176:]
        assert self.floor.sectors(*(want["scene table"][0], 2)) == want["scene table"][1]
        store = fl.build_store(inp, False)
        n = self.size
        for k in range(cs.MODELS):
            assert self.floor.sectors(FIRST + k * n, n) == store["pics"][k]
        for at, units, count, head, base in ((1792, store["pics"], n, (hdr, want["header"][1]), FIRST),
                                             (1920, [store["icons"][1][k:k + 512] for k in range(0, len(store["icons"][1]), 512)],
                                              1, (ihdr, want["icon header"][1]), fea.ICON_STORE + 10)):
            for a, b in zip(cs.table(head[0], at), cs.table(head[1], at)):
                assert (a == 0xFFFF) == (b == 0xFFFF)
                assert a == 0xFFFF or self.floor.sectors(base + a * count, count) == units[b]
        for k, bg in enumerate(store["bgs"]):
            assert self.floor.sectors(0x460000 + k * 40, 40) == bg
        state, man, _ = fm.parse(self.floor.sectors(fm.SECTOR, fm.SECTORS))
        assert state == "ok" and man["pictures_sha"] == fm.pictures_sha(hdr)
        got = json.loads(Path(self.record).read_text(encoding="utf-8"))
        assert got["pictures_sha"] == man["pictures_sha"]
        for sha, i in got["captures"]["pictures"].items():
            blob = next(p for p in self.art.glob("*.png") if fm.file_sha(str(p)) == sha)
            assert self.floor.sectors(FIRST + i * n, n) == cs.picture(str(blob)) * n
        assert not Path(self.record + ".partial").exists()
        return man


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    w = Sender(tmp_path, monkeypatch, capsys)
    events = w.go()
    assert w.code == 0 and events[-1]["event"] == "done", events[-1]
    assert w.start["full"] == "not-known" and w.start["skipped"] == 0
    assert w.right()["index"]
    yield w
    w.close()


def cut(world, writes):
    """The link is lost once so many pieces of the next send are written."""
    before = len(world.floor.writes)
    world.die = lambda f: len(f.state.writes) >= before + writes


def heal(world):
    del world.die


# ---- what a send writes ---------------------------------------------------------------------------------------------------

def test_nothing_changed_writes_nothing(world):
    card = dict(world.floor.emmc)
    events = world.go()
    assert world.code == 0 and world.wrote == [] and world.floor.emmc == card
    # the headers, tables and index in one window; the sample: its stubs, then its sectors
    assert world.link.counts["windows"] == 3
    assert world.start["total"] == world.start["done"] == 0 and world.start["skipped"] == (5 + 80 + 5) * 512
    assert world.start["skipped_units"] == {"pictures": 5, "backgrounds": 2, "icons": 5} and world.start["full"] is None
    assert events[-1]["event"] == "done" and events[-1]["sent"] == 0 and events[-1]["manifest"]["index"]
    world.right()


def test_one_picture(world):
    world.gear[1] = 0x33
    events = world.go()
    assert world.code == 0 and world.data() == [FIRST + 1]
    assert [e["phase"] for e in events if "rate" in e] == ["clear", "clear", "pictures", "header"], \
        "the header is cleared first and written last; the icons' stays"
    assert [s for s, _ in world.wrote if s not in INDEX] == [fea.STORE, fm.SECTOR, FIRST + 1, fea.STORE, fm.SECTOR]
    steps = [e for e in events if "rate" in e]
    assert steps[-1]["done"] == steps[-1]["total"] == world.start["total"] == (12 + 8 + 1 + 12) * 512
    # the look at the Floor 1, the sample 2, a piece each (with the index) 5 + 1, the check 2, index and manifest 3, read back 1
    assert world.link.counts["windows"] == 15
    world.right()


def test_a_capture_added_moves_no_other(world):
    (world.art / "aardvark.png").write_bytes(b"new")             # (first in the standard order)
    world.go({**SLOTS, "23": {"ident": "aardvark"}})
    assert world.code == 0 and world.data() == [0x44000A + 5, FIRST + 5][::-1]
    world.right()
    world.go({**SLOTS, "23": {"ident": "aardvark"}})
    assert world.wrote == []


def test_a_capture_removed_is_one_write(world):
    (world.art / "plexi_100.png").unlink()                       # (the first of them: the last one fills its place)
    world.go()
    assert world.code == 0 and world.data() == [FIRST + 2, 0x44000A + 2]
    world.right()
    (world.art / "tweed_bassman.png").unlink()                   # (now not the last place's)
    world.go({"21": SLOTS["21"]})
    assert world.code == 0 and len(world.data()) <= 2
    world.right()


def test_another_size_sends_the_pictures_only(world):
    world.size = 3
    world.go()
    assert world.code == 0 and world.data() == list(range(FIRST, FIRST + 15))
    assert world.start["skipped_units"] == {"pictures": 0, "backgrounds": 2, "icons": 5}
    world.right()
    world.size = 1
    world.go()
    assert world.data() == list(range(FIRST, FIRST + 5))
    world.right()


def test_a_look_alone_writes_only_tables_in_place(world):
    real = world.input

    def stored(*a):
        path = Path(real(*a))
        obj = json.loads(path.read_text())
        obj["backgrounds"]["assign"]["stored"] = {"5": "dusk"}
        path.write_text(json.dumps(obj))
        return str(path)
    world.input = stored
    events = world.go()
    assert world.code == 0 and world.data() == [] and not [s for s, _ in world.wrote if s in INDEX]
    assert [s for s, _ in world.wrote] == [fm.SECTOR, 0x45FFFE, fm.SECTOR]      # (the mark, the scene table, the manifest)
    assert [e["phase"] for e in events if "rate" in e] == ["clear", "scene table"]
    world.right()


def test_a_look_keeps_the_index(world):
    code, events = world.run("look", "--input", world.input({"21": {"ident": "plexi_100"}}), "--record", world.record)
    assert code == 0, events[-1]
    assert fm.parse(world.floor.sectors(fm.SECTOR, 8))[1]["index"] == events[-1]["manifest"]["index"]
    world.go({"21": {"ident": "plexi_100"}, "22": SLOTS["22"]})
    assert world.code == 0 and world.data() == []
    world.right()


def test_other_packs_words_are_only_a_manifest(world):
    real = world.input

    def named(*a):
        path = Path(real(*a))
        path.write_text(path.read_text().replace('"by": "test"', '"by": "other"'))
        return str(path)
    world.input = named
    world.go()
    assert world.wrote == [(fm.SECTOR, 8)] and world.right()["by"] == "other"


def test_a_forced_full_send(world):
    world.go(SLOTS, "--full")
    assert world.code == 0 and len(world.data()) == 90 and world.start["full"] == "asked" and world.start["skipped"] == 0
    world.right()


def test_another_pc_knows_it_too(world):
    world.go(record=str(world.tmp / "other.json"))
    assert world.code == 0 and world.wrote == []


# ---- when nothing is believed -----------------------------------------------------------------------------------------------

def older_send(world, stop=None):
    """What a tool without the index does: its plan's jobs in order, then its manifest. stop: after so many jobs."""
    jobs, rec = fl.plan(fl.store_input.load(world.input(SLOTS)), False)
    for _, sector, blob in jobs[:stop]:
        world.floor.put(sector, blob)
    if stop is None:
        world.floor.put(fm.SECTOR, fm.pack(fm.build(rec)))
    return jobs, rec


def everything(world, why="not-known", sectors=90):
    world.go()
    assert world.code == 0 and len(world.data()) == sectors and world.start["full"] == why
    world.right()
    world.go()
    assert world.wrote == []


@pytest.mark.parametrize("how", ["missing", "damaged", "older", "stale", "index gone", "index damaged", "no header"])
def test_no_evidence_is_a_full_send(world, how):
    man = bytearray(world.floor.sectors(fm.SECTOR, 8))
    if how == "missing":
        man = bytes(4096)
    elif how == "damaged":
        man[40] ^= 1
    elif how == "older":
        obj = fm.parse(man)[1]
        man = fm.pack({k: v for k, v in obj.items() if k != "index"})
    elif how == "stale":
        man = fm.pack(dict(fm.parse(man)[1], pictures_sha="0" * 64))
    world.floor.put(fm.SECTOR, bytes(man))
    for slot in fx.SLOTS:
        if how == "index gone":
            world.floor.put(slot, bytes(fx.SIZE))
        if how == "index damaged":
            blob = bytearray(world.floor.sectors(slot, 1))
            blob[60] ^= 1
            world.floor.put(slot, bytes(blob))
    if how == "no header":
        world.floor.put(fea.STORE, bytes(12 * 512))
    everything(world)


def test_an_older_tools_send_in_between(world):
    """The old index stays in its sectors; the manifest that tool writes does not name it."""
    world.gear[0] = 0x44
    older_send(world)
    assert any(fx.parse(world.floor.sectors(s, 64)) for s in fx.SLOTS)
    world.gear.clear()
    everything(world)


@pytest.mark.parametrize("stop", [1, 2, 4, 6])
def test_an_older_tools_send_stopped_in_between(world, stop):
    world.gear[0] = 0x44
    older_send(world, stop)
    world.gear.clear()
    everything(world)


@pytest.mark.parametrize("sector", [FIRST, FIRST + 4, 0x44000A + 3])
def test_a_picture_changed_behind_the_manifest(world, sector):
    world.floor.put(sector, os.urandom(512))
    everything(world, "changed")


def test_a_background_replaced_behind_the_manifest(world):
    world.floor.put(0x460000 + 40, bytes([9, 9, 1, 2]) * (40 * 128))
    everything(world, "changed")


def test_the_sample_is_a_sector_with_a_picture_in_it():
    blob = bytearray(8 * 512)
    blob[5 * 512 + 100] = 1
    for _ in range(20):
        assert fl.sample([("pictures", 1000, bytes(blob))]) == [(1005, bytes(blob[5 * 512:6 * 512]))]
    assert fl.sample([(1000, bytes(1024))])[0][1] == bytes(512)
    flat = {fl.sample([(0, os.urandom(4096))])[0][0] for _ in range(60)}
    assert len(flat) > 3, "another sector each time"


def test_something_else_in_the_indexs_sectors_is_left_alone(world):
    other = b"other" + bytes(507)
    world.floor.put(fx.SLOTS[1], other)
    world.floor.put(fx.SLOTS[0], other)
    world.go()
    assert world.code == 0 and len(world.data()) == 90 and "index" not in world.right()
    assert not [s for s, _ in world.wrote if s in INDEX] and world.floor.sectors(fx.SLOTS[0], 1) == other


def test_an_older_tool_sends_over_a_new_store(world):
    (world.art / "aardvark.png").write_bytes(b"new")
    world.go()
    jobs, rec = older_send(world)
    for what, sector, blob in jobs:
        assert what == "clear" or world.floor.sectors(sector, len(blob) // 512) == blob
    everything(world, sectors=92)


def test_older_tools_read_the_open_mark_as_a_damaged_manifest():
    blob = fx.mark(fx.new_name("ab" * 12), fm.SIZE)
    assert len(blob) == fm.SIZE and fm.parse(blob)[0] == "bad" and fx.marked(blob)[:24] == "ab" * 12
    assert fx.marked(blob[:20] + b"\0" + blob[21:]) is None and fx.marked(bytes(fm.SIZE)) is None


# ---- cut off and resumed ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("after", range(1, 14))
@pytest.mark.parametrize("pc", ["same", "other"])
def test_cut_off_anywhere_then_right(world, after, pc):
    """A send of three changes cut off after each of its writes: the header is never there beside pictures that are not its
    own, and the next send, from this PC or another, ends right and does not write what was not touched."""
    world.gear[0] = 0x55
    (world.art / "aardvark.png").write_bytes(b"new")
    (world.art / "plexi_100.png").unlink()
    slots = {**SLOTS, "23": {"ident": "aardvark"}}
    cut(world, after)
    old_header = world.floor.sectors(fea.STORE, 12)
    world.go(slots)
    if world.code == 0:
        assert after >= 11
        return
    n = len(world.data())
    header = world.floor.sectors(fea.STORE, 12)
    if header == old_header:
        assert n == 0
    elif any(header):
        assert n == 3 and any(s == fea.STORE for s, _ in world.wrote[2:])
    heal(world)
    if pc == "other":
        Path(world.record + ".partial").unlink(missing_ok=True)
    world.go(slots)
    assert world.code == 0
    if after != 2:                                  # (header cleared, manifest not yet replaced: nothing is known)
        assert len(world.data()) <= 3 and world.start["full"] is None
    world.right()


@pytest.mark.parametrize("after", range(2, 14))
def test_a_full_send_cut_off_goes_on(world, after):
    cut(world, after)
    world.go(SLOTS, "--full")
    if world.code == 0:
        return
    first = world.data()
    done = json.loads(Path(world.record + ".partial").read_text())
    heal(world)
    world.go(SLOTS, "--full")
    assert world.code == 0
    if 5 < after < 12:                              # (12: the manifest is there, and a full send asked for starts again)
        assert world.start["resumed"] and world.start["done"] > 0
        assert all(int(k) > done["done"] for k in PIECE.findall(world.start["message"]))
        assert len(first) + len(world.data()) <= 90 + 80, "only the piece not known to be written goes again"
    world.right()


def test_a_stopped_send_of_other_pictures_keeps_what_it_can(world):
    """Stopped, then one more picture changes: what was written stays, and only the rest goes."""
    world.gear.update({0: 0x55, 1: 0x56})
    cut(world, 9)
    world.go(SLOTS, "--full")
    assert world.code == 1
    heal(world)
    world.gear[1] = 0x57
    world.go()
    assert world.code == 0 and FIRST + 1 in world.data() and FIRST not in world.data() and len(world.data()) < 90
    world.right()


def test_another_pcs_send_after_a_stopped_one(world):
    """This PC's record of a stopped send is not the Floor's any more: not believed, whatever it says."""
    world.gear[0] = 0x55
    cut(world, 9)
    world.go(SLOTS, "--full")
    assert world.code == 1
    heal(world)
    mine = Path(world.record + ".partial").read_text()
    world.gear[0] = 0x66
    cut(world, 9)
    world.go(SLOTS, "--full", record=str(world.tmp / "other.json"))     # (stopped too: the same layout, the same index)
    heal(world)
    assert Path(world.record + ".partial").read_text() == mine
    world.gear[0] = 0x55
    world.go()
    assert world.code == 0 and not world.start["resumed"] and FIRST in world.data()
    world.right()


def test_an_older_tools_stopped_send_goes_on(world):
    jobs, rec = older_send(world, 4)
    Path(world.record + ".partial").write_text(json.dumps({"plan": rec["plan"], "done": 4, "jobs": len(jobs)}))
    world.floor.put(fea.ICON_STORE, bytes(5120))
    world.go()
    assert world.code == 0 and world.start["resumed"] and world.wrote[0][0] == jobs[4][1]
    assert world.start["done"] == 5 * 512
    world.right()


def test_an_older_tools_record_that_is_not_the_floors(world):
    """That tool's send stopped, then another PC's put other pictures there: the sample says so."""
    jobs, rec = older_send(world, 4)
    Path(world.record + ".partial").write_text(json.dumps({"plan": rec["plan"], "done": 4, "jobs": len(jobs)}))
    world.floor.put(FIRST, os.urandom(512 * 5))
    world.go()
    assert world.code == 0 and len(world.data()) == 90 and world.start["full"] == "changed"
    world.right()


@pytest.mark.parametrize("after", range(3, 12))
def test_an_older_tool_goes_on_from_a_new_tools_record(world, after):
    """`plan` and `done` mean to it what they always did: every job before `done` is on the card."""
    world.gear[1] = 0x33
    cut(world, after)
    world.go()
    if world.code == 0:
        return
    part = json.loads(Path(world.record + ".partial").read_text())
    jobs, rec = fl.plan(fl.store_input.load(world.path), False)
    assert part["plan"] == rec["plan"]
    for what, sector, blob in jobs[:part["done"]]:
        assert what == "clear" or world.floor.sectors(sector, len(blob) // 512) == blob, what
    assert part["done"] <= next(k for k, j in enumerate(jobs) if j[0] in fl.TABLES), "another look may be asked next"


def test_the_check_reads_every_picture_written(world):
    world.gear[1] = 0x33
    real = sim.State.put

    def put(s, data):
        real(world.floor, s, bytes([0x77]) * len(data) if s == FIRST + 1 else data)
    world.floor.put = put
    events = world.go()
    assert world.code == 1 and "pictures at sector 0x40000d differs" in events[-1]["message"]
    assert fm.parse(world.floor.sectors(fm.SECTOR, 8))[0] == "bad", "no finished send"
    del world.floor.put
    world.go()
    assert world.code == 0
    world.right()


# ---- the parts ----------------------------------------------------------------------------------------------------------------

def test_index_round_trip():
    units = [(100, 5, b"a" * 12), (105, 5, None), (110, 5, b"b" * 12), (400, 1, b"c" * 12)]
    blob, digest = fx.pack(units)
    assert len(blob) % 512 == 0 and fx.parse(blob + b"junk" * 128) == ({(s, n): h for s, n, h in units}, digest)
    assert fx.parse(bytes(512)) is None and fx.parse(blob[:40]) is None
    assert fx.pack([(k * 7, 5, None) for k in range(4000)]) == (None, None)
    full = fx.pack([(0x40000C + 225 * k, 225, b"x" * 12) for k in range(1165)] + [(0x44000A + 6 * k, 6, b"y" * 12) for k in range(1165)])
    assert full[0] and len(full[0]) <= fx.SIZE


def test_the_index_is_in_free_sectors():
    assert fx.SLOTS[0] >= 0x44000A + fea.ICON_MAX_SECTORS and fx.SLOTS[1] == fx.SLOTS[0] + fx.SLOT_SECTORS
    assert fx.SLOTS[1] + fx.SLOT_SECTORS == fm.SECTOR


@pytest.mark.parametrize("known, want", [({}, [5, 6, 7]), ({5: b"a", 6: b"c", 7: b"d"}, [5, 7, 6]),
                                         ({4: b"a", 5: b"b", 6: b"c"}, [7, 5, 6]), ({5: b"c", 6: b"a", 7: b"b"}, [6, 7, 5])])
def test_place(known, want):
    assert fx.place([b"a", b"b", b"c"], 5, known) == want


def test_place_the_same_picture_twice():
    assert fx.place([b"a", b"a", b"b"], 0, {0: b"a", 1: b"a"}) == [0, 1, 2]
    assert sorted(fx.place([b"a", b"a", b"b"], 0, {2: b"a"})) == [0, 1, 2]


def test_a_full_manifest_drops_the_digest_first():
    man = {"v": 1, "pictures_sha": "a", "index": "b" * 24, "packs": {"scenes": {"ids": ["x" * 3990]}, "captures": {}}}
    got = json.loads(fm.fit(man))
    assert "index" not in got and got["packs"]["scenes"]["ids"]


def test_read_spans(world):
    link = floor_usb_sim.UsbFloor(world.floor)
    world.mp.setattr(hx_ctl.hxu, "UsbLink", lambda *a, **k: link)
    data = os.urandom(512 * 900)
    world.floor.put(0x500000, data)
    spans = [(0x500000 + k, 1) for k in range(892)] + [(0x500000 + 892, 8)]
    p = fea.floor_poke.Poke()
    p.enable_bulk()
    link.counts.clear()
    link.called.clear()
    assert b"".join(em.read_spans(p, spans)) == data
    assert link.counts["windows"] == 1 + 3 and len(link.called) == 893
    seen = []
    link.damage = lambda addr, d: d if seen or addr != em.BUF else seen.append(1) or bytes([d[0] ^ 1]) + d[1:]
    link.called.clear()
    with pytest.raises(SystemExit, match="did not arrive intact"):
        em.read_spans(p, spans[:20])
    assert not link.called
    link.damage = None

    def restart(f, addr):
        if addr == em.BUF + 64 * 19:                        # (the last call)
            f.state.mem[em.BUF - sim.LO:em.LOOK_A - sim.LO] = b"\x55" * (em.LOOK_A - em.BUF)
    link.on_call = restart
    with pytest.raises(SystemExit, match="no longer in the Floor's memory"):
        em.read_spans(p, spans[:20])
    p.close()
