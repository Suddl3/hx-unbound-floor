"""The capture set (floor_look.py): a send puts every capture picture of nam.set on the Floor (Focus View picture and chain
icon), and a look points the capture slots at any of them in seconds: the slot tables in both store headers on the eMMC and
in their RAM copies (m4/focus_emmc.s reads them there at every paint), the manifest's slots and the record.

The stand-in Floor of test_floor_manifest.py; the store builders are replaced by small ones that honour the capture plan
(the real ones need the firmware's art)."""
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_manifest import LO, floor, fl, fm, floor_emmc  # noqa: E402,F401  (floor: the fixture)

import store_input  # noqa: E402

MODELS = 2                                  # model pictures before the capture pictures, in both stores
N = 10                                      # preset ids
NAM_PID = 9
ICON_FIRST = fl.fea.ICON_STORE + fl.fea.ICON_HDR
LOOK_A = (0x29F60000, 0x29FA0000)


def picture(png):
    return (Path(png).read_bytes() * 512)[:512]


def fake_build(size, scenes, assign, theme, cutout, nam=None):
    import bg_store
    order, tab_of = nam
    pics = [bytes([0x80 + k]) * 512 for k in range(MODELS)] + [picture(p) for p in order]
    hdr = bytearray(fl.fea.HDR_SECTORS * 512)
    hdr[:24] = b"HXPC" + struct.pack("<HH", 1, len(pics)) + bytes(8) + struct.pack("<HHI", 16, N, 0x40000C)
    struct.pack_into(f"<{N}H", hdr, 24, *[k % MODELS for k in range(N)])
    if order:
        tab = [0xFFFF] * 128
        for slot, k in tab_of.items():
            tab[slot - 1] = MODELS + k
        struct.pack_into("<H", hdr, 1784, NAM_PID + 1)
        struct.pack_into("<128H", hdr, 1792, *tab)
    n = len(assign["scenes"])
    hdr[2048:2060] = b"HXBG" + struct.pack("<HHI", n, 900, 0x460000)
    return bytes(hdr), pics, 1, [bytes(bg_store.sectors_per_bg() * 512)] * n


def fake_icons(size, nam=None):
    order, tab_of = nam
    count = MODELS + len(order)
    hdr = bytearray(fl.fea.ICON_HDR * 512)
    hdr[:16] = struct.pack("<4sHHIHH", b"HXPI", 4, N, ICON_FIRST, count, 1)
    struct.pack_into(f"<{N}H", hdr, 144, *[k % MODELS for k in range(N)])
    tab = [0xFFFF] * 128                    # a slot with no icon of its own: none (icons_build)
    for slot, k in tab_of.items():
        tab[slot - 1] = MODELS + k
    struct.pack_into("<H", hdr, 1912, NAM_PID)
    struct.pack_into("<128H", hdr, 1920, *tab)
    data = b"".join(bytes([0x60 + k]) * 512 for k in range(MODELS)) + b"".join(picture(p) for p in order)
    return bytes(hdr), data, 1


OLD_FILL = 1                                # the old tools' A2 Lite picture in the icon store (its map[NAM ids])


def old_tools(monkeypatch, n=800):
    """The stores as the tools before NAM_PIDS sent them: pictures at the NAM blocks' ids in set A's map (fake_build's
    k % 2), a set B map, the icon map's NAM ids at OLD_FILL and every icon slot with no icon of its own filled with it.
    n preset ids, so the NAM ids are below the headers' count. Wraps the store builders in place (fake_build /
    fake_icons, or a test's own)."""
    import bg_store
    monkeypatch.setattr(sys.modules[__name__], "N", n)
    build, icons = fl.fea.build, fl.fea.icons_build

    def old_build(*a, **k):
        hdr, pics, spp, bgs = build(*a, **k)
        hdr = bytearray(hdr)
        struct.pack_into(f"<{n}H", hdr, bg_store.SETB_MAP, *[(k + 1) % MODELS for k in range(n)])
        hdr[bg_store.SETB_SLOT:bg_store.SETB_SLOT + n] = bytes([0xFF]) * n
        return bytes(hdr), pics, spp, bgs

    def old_icons(*a, **k):
        hdr, data, spp = icons(*a, **k)
        hdr = bytearray(hdr)
        for pid in fl.fea.NAM_PIDS:
            struct.pack_into("<H", hdr, 144 + 2 * pid, OLD_FILL)
        struct.pack_into("<128H", hdr, 1920, *[OLD_FILL if v == 0xFFFF else v for v in table(hdr, 1920)])
        return bytes(hdr), data, spp
    monkeypatch.setattr(fl.fea, "build", old_build)
    monkeypatch.setattr(fl.fea, "icons_build", old_icons)


def nam_entries(blob, off):
    """The u16 map entries at the NAM blocks' ids of a map at byte off."""
    return [struct.unpack_from("<H", blob, off + 2 * pid)[0] for pid in fl.fea.NAM_PIDS]


@pytest.fixture
def setup(floor, tmp_path, monkeypatch):
    monkeypatch.setattr(fl.fea, "build", fake_build)
    monkeypatch.setattr(fl.fea, "icons_build", fake_icons)
    monkeypatch.setattr(fl, "stock_icons_available", lambda: True)
    import art_map
    import bg_store                         # HX Edit's catalog (Helix.sym, HX_ModelCatalog.json) is not needed: no categories
    monkeypatch.setattr(art_map, "build", lambda: {"symbols": [None] * N, "ids": {}, "pictures": []})
    monkeypatch.setattr(bg_store, "categories", lambda: ({}, [None] * N))
    scenes = tmp_path / "scenes"
    scenes.mkdir()
    (scenes / "studio.png").write_bytes(b"")
    art = tmp_path / "full"
    art.mkdir()
    for ident in ("small_blackface_combo", "tweed_bassman", "plexi_100"):
        (art / f"{ident}.png").write_bytes(ident.encode())
    own = tmp_path / "own.png"
    own.write_bytes(b"my own picture")

    def inp(slots, with_set=True, **nam):
        obj = {"format": 1, "pictures": {"size": 16},
               "backgrounds": {"scenes_dir": str(scenes), "assign": {"scenes": ["studio"], "default": "studio"}},
               "nam": dict({"preset_ids": [NAM_PID], "slots": slots}, **nam),
               "packs": {"by": "test", "captures": {"id": "nam-gear-art", "version": "gear-art-2026-11-22"}}}
        if with_set:
            obj["nam"]["set"] = {p.stem: str(p) for p in sorted(art.glob("*.png"))}
        if slots is None:
            del obj["nam"]["slots"]
        return store_input.normalize(obj)
    return floor, inp, str(tmp_path / "floor-sent.json"), art, own, tmp_path


def opened(floor):
    """Focus View and the chain icons have read the stores (their RAM copies), as after their first paint."""
    import bg_store
    floor.mem[fl.HDR - LO:fl.HDR - LO + fl.fea.HDR_SECTORS * 512] = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    floor.mem[fl.STB - LO:fl.STB - LO + 1024] = floor.sectors(bg_store.STORED_SEC, 2)
    floor.mem[fl.ICON_RAM - LO:fl.ICON_RAM - LO + fl.fea.ICON_HDR * 512] = floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR)


def table(blob, at):
    return list(struct.unpack_from("<128H", blob, at))


def sha(path):
    return fm.file_sha(str(path))


def test_send_puts_the_whole_set_on_the_floor(setup):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}, "5": {"picture": str(own), "icon": str(own)}}), path, False)
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    cap = rec["captures"]
    ids = ["plexi_100", "small_blackface_combo", "tweed_bassman"]
    assert rec["pictures"] == MODELS + 4, "the 3 of the set, used or not, and slot 5's own picture"
    assert cap["set"] == {"id": "nam-gear-art", "version": "gear-art-2026-11-22", "ids": ids,
                          "sha": {i: sha(art / f"{i}.png") for i in ids}}
    assert cap["pictures"] == {sha(art / "plexi_100.png"): 2, sha(art / "small_blackface_combo.png"): 3,
                               sha(art / "tweed_bassman.png"): 4, sha(own): 5}
    assert cap["icons"] == cap["pictures"] and cap["icon_pictures"] == MODELS + 4
    assert cap["slots"] == {"5": {"picture": sha(own), "icon": sha(own), "ident": None},
                            "21": {"picture": sha(art / "small_blackface_combo.png"),
                                   "icon": sha(art / "small_blackface_combo.png"), "ident": "small_blackface_combo"}}
    hdr = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    tab = table(hdr, 1792)
    assert tab[20] == 3 and tab[4] == 5 and tab.count(0xFFFF) == 126
    assert floor.sectors(0x40000C + 3, 1) == picture(art / "small_blackface_combo.png")
    itab = table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920)
    assert itab[20] == 3 and itab[4] == 5
    assert floor.sectors(ICON_FIRST + 4, 1) == picture(art / "tweed_bassman.png"), "unused ones get their icon too"
    man = fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]
    assert man["packs"]["captures"] == {
        "count": 2, "slots": {"5": sha(own), "21": sha(art / "small_blackface_combo.png")},
        "set": {"id": "nam-gear-art", "version": "gear-art-2026-11-22", "count": 3, "ids_sha": fm.ids_sha(ids)}}
    assert man["pictures_sha"] == fm.pictures_sha(hdr) == rec["pictures_sha"]


def test_a_look_points_slots_at_the_set_live(setup):
    """A capture's slot 29: a capture added after the send, same gear as slot 21: a look, no send."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}, "5": {"picture": str(own), "icon": str(own)}}), path, False)
    opened(floor)
    before = list(floor.writes)
    fl.look(inp({"21": {"ident": "small_blackface_combo"}, "29": {"ident": "small_blackface_combo"}, "5": None,
                 "6": {"picture": str(own), "icon": str(own)}, "7": {"ident": "tweed_bassman"}}), path)
    hdr = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    want = [0xFFFF] * 128
    want[20] = want[28] = 3
    want[5], want[6] = 5, 4
    assert table(hdr, 1792) == want, "slot 5 gone, 6 has slot 5's own picture, 7 a set picture no slot used"
    assert table(floor.mem, fl.HDR - LO + 1792) == want, "Focus View's RAM copy: shows at the next paint"
    assert table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == want
    assert table(floor.mem, fl.ICON_RAM - LO + 1920) == want, "the chain icons' RAM copy"
    new = floor.writes[len(before):]
    assert (fl.fea.STORE + 3, 1) in new and (fl.fea.ICON_STORE + 3, 1) in new and new[-1] == (fm.SECTOR, fm.SECTORS)
    assert all(s < fl.fea.STORE + fl.fea.HDR_SECTORS or s >= fm.SECTOR or fl.fea.ICON_STORE <= s < ICON_FIRST
               for s, _ in new), "headers and the manifest only: no picture is sent again"
    assert not any(floor.mem[LOOK_A[0] - LO:LOOK_A[1] - LO]), "nothing written over Look A"
    assert fm.pictures_sha(hdr) == json.loads(Path(path).read_text(encoding="utf-8"))["pictures_sha"], "still the same store"
    man = fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]
    assert man["packs"]["captures"]["slots"] == {"6": sha(own), "7": sha(art / "tweed_bassman.png"),
                                                 "21": sha(art / "small_blackface_combo.png"),
                                                 "29": sha(art / "small_blackface_combo.png")}
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    assert rec["captures"]["slots"]["29"]["ident"] == "small_blackface_combo" and "5" not in rec["captures"]["slots"]
    out = fl.status(path)                                   # Art packs: the identify query, the manifest is this record's
    assert out["matches_record"] and out["manifest"]["packs"]["captures"]["count"] == 4


def said(monkeypatch):
    """The look's event, as --json gives it: [(event, text, data)]."""
    lines = []
    monkeypatch.setattr(fl, "say", lambda event, text="", **data: lines.append((event, text, data)))
    return lines


def test_a_look_says_what_is_missing(setup, monkeypatch):
    """Capture-set review E2: a capture picture not on the Floor holds back only its own slot. The rest of the look goes
    on, and its event names the missing picture (the editor then asks for one send)."""
    import bg_store
    floor, inp, path, art, own, tmp = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    opened(floor)
    lines = said(monkeypatch)
    tab = table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)
    other = tmp / "other.png"
    other.write_bytes(b"a picture never sent")
    look = inp({"21": {"ident": "small_blackface_combo"}, "30": {"picture": str(other)}, "7": {"ident": "tweed_bassman"}})
    look["assign"]["stored"] = {"5": "studio"}             # (and a preset's own background, in the same look)
    before = floor.sectors(bg_store.STORED_SEC, 2)
    fl.look(look, path)
    event, text, data = lines[-1]
    assert event == "look" and data["missing_captures"] == ["other.png"] and "other.png" in text
    assert floor.sectors(bg_store.STORED_SEC, 2) != before, "the background change reached the Floor"
    now = table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)
    assert now[29] == tab[29] == 0xFFFF and now[6] == 4 and now[20] == tab[20], "slot 30 as it was, slot 7 linked"
    assert set(json.loads(Path(path).read_text(encoding="utf-8"))["captures"]["slots"]) == {"7", "21"}
    # slot 21 already linked, now naming a picture not on the Floor: it keeps the one it shows
    fl.look(inp({"21": {"picture": str(other), "icon": str(other)}, "7": {"ident": "tweed_bassman"}}), path)
    assert lines[-1][2]["missing_captures"] == ["other.png"]
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)[20] == tab[20]
    # an ident the editor knows but this Floor's set does not (an older set): as missing; the file has no set (look only)
    fl.look(inp({"21": {"ident": "new_one_2027"}}, with_set=False), path)
    assert lines[-1][2]["missing_captures"] == ["new_one_2027"]
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)[20] == tab[20]
    # a scene not on the Floor still stops the whole look: nothing written
    writes = list(floor.writes)
    look = inp({"30": {"picture": str(other)}})
    look["assign"]["stored"] = {"6": "no_such_scene"}
    with pytest.raises(fl.Stop) as e:
        fl.look(look, path)
    assert e.value.code == 3 and e.value.extra["missing_scenes"] == ["no_such_scene"]
    assert e.value.extra["missing_captures"] == ["other.png"]
    assert floor.writes == writes


def test_a_look_without_slots_leaves_them(setup):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    tab = table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)
    fl.look(inp(None), path)                               # backgrounds only: the file has no nam.slots
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792) == tab
    fl.look(inp({}), path)                                 # an empty nam.slots: nothing listed, nothing changes
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792) == tab


def test_a_look_changes_only_the_slots_it_lists(setup):
    """Capture-set review E1: the editor lists the capture slots it remembers. One it has forgotten (renamed on the Floor,
    not read back yet), or all of them (its memory file lost), keeps its picture; null takes one off."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}, "5": {"picture": str(own), "icon": str(own)}}), path, False)
    opened(floor)
    tab = table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)
    itab = table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920)
    fl.look(inp({}), path)                                 # (the editor remembers no slot)
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792) == tab
    assert table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == itab
    fl.look(inp({"7": {"ident": "tweed_bassman"}}), path)  # one slot listed: the others stay
    now = table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)
    assert now[20] == tab[20] and now[4] == tab[4] and now[6] == 4 and now.count(0xFFFF) == 125
    assert table(floor.mem, fl.HDR - LO + 1792) == now, "and in Focus View's RAM copy"
    assert set(json.loads(Path(path).read_text(encoding="utf-8"))["captures"]["slots"]) == {"5", "7", "21"}
    assert set(fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]["packs"]["captures"]["slots"]) == {"5", "7", "21"}
    fl.look(inp({"21": None, "7": None, "5": None}), path)  # null: back to the model's picture
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792) == [0xFFFF] * 128
    assert table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == [0xFFFF] * 128
    assert table(floor.mem, fl.ICON_RAM - LO + 1920) == [0xFFFF] * 128
    assert fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]["packs"]["captures"]["slots"] == {}
    assert json.loads(Path(path).read_text(encoding="utf-8"))["captures"]["slots"] == {}


def test_an_empty_slot_has_no_icon(setup):
    """A slot with no icon of its own holds 0xffff in the icon store's table, as icons_build writes it: a look that links
    or unlinks slots keeps that in the eMMC and the RAM copy (no picture filled in from the map)."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}, "5": {"picture": str(own), "icon": str(own)}}), path, False)
    opened(floor)
    itab = table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920)
    assert itab.count(0xFFFF) == 126 and itab[20] == 3 and itab[4] == 5
    fl.look(inp({"7": {"ident": "tweed_bassman"}, "5": None}), path)
    want = [0xFFFF] * 128
    want[20], want[6] = 3, 4
    assert table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == want, "slot 5 unlinked: no icon"
    assert table(floor.mem, fl.ICON_RAM - LO + 1920) == want, "and in the chain icons' RAM copy"
    pic = table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)
    assert pic[4] == 0xFFFF and pic.count(0xFFFF) == 126
    assert set(fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]["packs"]["captures"]["slots"]) == {"7", "21"}
    fl.look(inp({"7": None, "21": None}), path)
    assert table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920) == [0xFFFF] * 128


def test_a_look_clears_the_nam_ids_in_every_map(setup, monkeypatch):
    """A store sent with pictures at the NAM blocks' preset ids (fea.NAM_PIDS): every look, with capture slots or without,
    leaves 0xffff there in set A's map, set B's and the icon store's, on the eMMC and in the RAM copies; every other id
    keeps its picture. The pictures hash changes once: the record and the manifest take it, so the next look and the
    manifest's check (status) still believe the store."""
    import bg_store
    floor, inp, path, art, own, _ = setup
    n = 800
    old_tools(monkeypatch, n)
    nam = list(fl.fea.NAM_PIDS)
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    opened(floor)

    def maps(hdr, ihdr):
        return [list(struct.unpack_from(f"<{n}H", hdr, 24)), list(struct.unpack_from(f"<{n}H", hdr, bg_store.SETB_MAP)),
                list(struct.unpack_from(f"<{n}H", ihdr, 144))]

    def emmc():
        return floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR)

    def ram():
        return (bytes(floor.mem[fl.HDR - LO:fl.HDR - LO + fl.fea.HDR_SECTORS * 512]),
                bytes(floor.mem[fl.ICON_RAM - LO:fl.ICON_RAM - LO + fl.fea.ICON_HDR * 512]))
    before = maps(*emmc())
    assert all(m[pid] != 0xFFFF for m in before for pid in nam) and maps(*ram()) == before, "pictures there"
    want = [[(0xFFFF if j < 2 else 0xFFFE) if k in nam else v for k, v in enumerate(m)] for j, m in enumerate(before)]
    lines = said(monkeypatch)
    fl.look(inp(None), path)                 # (no nam.slots: the maps all the same)
    assert maps(*emmc()) == want, "eMMC: no picture at the NAM ids, the other ids as they were"
    assert maps(*ram()) == want, "and in Focus View's and the chain icons' RAM copies"
    hdr, ihdr = emmc()
    assert table(hdr, 1792)[20] == 3 and table(ihdr, 1920)[20] == 3, "the capture slots as they were"
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    state, man, _ = fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))
    assert rec["pictures_sha"] == man["pictures_sha"] == fm.pictures_sha(hdr) and fm.check(state, man, hdr) == "ok"
    assert "manifest" in lines[-1][2]["emmc"]
    fl.look(inp({"7": {"ident": "tweed_bassman"}}), path)     # the next look: believed, and the maps stay so
    assert maps(*emmc()) == want and maps(*ram()) == want
    assert table(emmc()[0], 1792)[6] == 4
    state, man, _ = fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))
    assert fm.check(state, man, emmc()[0]) == "ok"
    fl.look(inp(None), path)
    assert not any(w.startswith("header") or w.startswith("icon header") for w in lines[-1][2]["emmc"]), "nothing more"


def test_a_look_cut_off_after_its_record_still_finds_its_store(setup, monkeypatch):
    """The record takes the new pictures hash before the header is written: a look cut off between the two is still
    believed by the next one (its check takes the header with the NAM ids' entries cleared), which finishes it."""
    floor, inp, path, art, own, _ = setup
    monkeypatch.setattr(sys.modules[__name__], "N", 800)
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    hdr = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    rec["pictures_sha"] = fm.pictures_sha(fl.clear_nam_maps(hdr))    # as a look leaves it when cut off there
    fl.save_record(path, rec)
    fl.look(inp(None), path)
    assert floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)[:1792] == fl.clear_nam_maps(hdr)[:1792]


def test_a_store_sent_before_the_set(setup, monkeypatch):
    """A record without "captures" (sent before this): its slots stay; a changed one is named (it needs a send), and the
    rest of the look goes on."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"5": {"picture": str(own)}}, with_set=False), path, False)
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    del rec["captures"]
    hdr = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    import hashlib
    rec["pictures_sha"] = hashlib.sha256(hdr[:2048]).hexdigest()            # the hash sends made before the set
    Path(path).write_text(json.dumps(rec), encoding="utf-8")
    assert fm.matches(hdr, rec["pictures_sha"])
    lines = said(monkeypatch)
    fl.look(inp({"5": {"picture": str(own)}}, with_set=False), path)       # the same slots: the look goes on
    assert lines[-1][2]["missing_captures"] == []
    fl.look(inp({"6": {"picture": str(own)}}, with_set=False), path)
    assert lines[-1][0] == "look" and lines[-1][2]["missing_captures"]
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792) == table(hdr, 1792), "the slots stay as sent"


def test_the_released_editors_look_on_a_store_sent_before_the_set(floor, tmp_path, monkeypatch):
    """Capture-set review item 2: the editor as released before the set (its look file lists every capture slot, by file),
    a Floor sent before the set (slot 9), a capture added since (slot 29), and a background changed. The background
    change reaches the Floor, as it did with the tools before the set."""
    import art_map
    import bg_store
    from test_floor_manifest import header, record, stored_floor
    monkeypatch.setattr(art_map, "build", lambda: {"symbols": [None] * 10, "ids": {}, "pictures": []})
    monkeypatch.setattr(bg_store, "categories", lambda: ({}, [None] * 10))
    stored_floor(floor)
    import hashlib
    path, rec = record(tmp_path, pictures_sha=hashlib.sha256(header()[:2048]).hexdigest())
    new = tmp_path / "slot29.png"
    new.write_bytes(b"capture twenty-nine")
    scenes = tmp_path / "scenes"
    scenes.mkdir()
    for name in ("desert_dusk", "studio"):
        (scenes / f"{name}.png").write_bytes(b"")
    look = {"format": 1, "pictures": {"size": 240},
            "backgrounds": {"scenes_dir": str(scenes), "cutout": True, "mode": 0,
                            "assign": {"scenes": ["desert_dusk", "studio"], "default": "studio", "stored": {"5": "studio"}}},
            "nam": {"preset_ids": [380], "slots": {"9": {"picture": rec["nam"]["9"], "icon": rec["nam"]["9"]},
                                                   "29": {"picture": str(new), "icon": str(new)}}}}
    before = floor.sectors(bg_store.STORED_SEC, 2)
    lines = said(monkeypatch)
    fl.look(store_input.normalize(look), path)
    assert floor.sectors(bg_store.STORED_SEC, 2) != before, "the background change reached the Floor"
    assert lines[-1][0] == "look" and lines[-1][2]["missing_captures"] == ["slot29.png"]


def test_plan_counts_the_set(setup):
    floor, inp, path, art, own, _ = setup
    jobs, rec = fl.plan(inp({}), False)
    assert rec["pictures"] == MODELS + 3 and rec["captures"]["slots"] == {}
    assert struct.unpack_from("<H", [b for w, _, b in jobs if w == "header"][0], 1784)[0] == NAM_PID + 1, \
        "the NAM table is there with no slot in use, so a look can add one"


def _cut_once(monkeypatch, lo, hi):
    """The next RAM write into lo..hi fails (a lost USB link): a look cut off after its eMMC write."""
    import test_floor_manifest as tfm
    armed = [True]

    def wrap(real):
        def write(self, addr, data):
            if armed[0] and lo <= addr < hi:
                armed[0] = False
                raise OSError("USB link lost")
            return real(self, addr, data)
        return write
    monkeypatch.setattr(tfm.Poke, "write", wrap(tfm.Poke.write))
    monkeypatch.setattr(tfm.Poke, "write_bulk", wrap(tfm.Poke.write_bulk))
    return armed


@pytest.mark.parametrize("ram, at", [("HDR", 1792), ("ICON_RAM", 1920)])
def test_a_look_cut_off_before_its_ram_write_is_finished_by_the_next(setup, monkeypatch, ram, at):
    """Capture-set review F3: the USB link drops during Apply now after the header sectors are written. The look that
    goes again at the next start finishes Focus View's (HDR) or the chain icons' (ICON_RAM) RAM copy of the slot table."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    opened(floor)
    base = getattr(fl, ram)
    armed = _cut_once(monkeypatch, base, base + 0x2000)
    two = {"21": {"ident": "small_blackface_combo"}, "29": {"ident": "small_blackface_combo"}}
    with pytest.raises(OSError):
        fl.look(inp(two), path)
    assert not armed[0], "the cut happened"
    store = (fl.fea.STORE, fl.fea.HDR_SECTORS) if ram == "HDR" else (fl.fea.ICON_STORE, fl.fea.ICON_HDR)
    assert table(floor.sectors(*store), at)[28] == 3, "the eMMC table was written before the cut"
    assert table(floor.mem, base - LO + at)[28] == 0xFFFF, "the RAM copy was not"
    fl.look(inp(two), path)                                 # the editor tries the look again at its next start
    assert table(floor.mem, fl.HDR - LO + 1792)[28] == 3, "Focus View's RAM copy finished"
    assert table(floor.mem, fl.ICON_RAM - LO + 1920)[28] == 3, "the chain icons' RAM copy finished"


@pytest.mark.parametrize("ram, at", [("HDR", 24), ("ICON_RAM", 144)])
def test_a_look_cut_off_before_its_map_ram_write_is_finished_by_the_next(setup, monkeypatch, ram, at):
    """A look without nam.slots cut off after its eMMC writes: the next one (without slots too) still clears the NAM ids'
    map entries in Focus View's (HDR) and the chain icons' (ICON_RAM) RAM copies, and leaves the slot tables alone."""
    floor, inp, path, art, own, _ = setup
    n = 800
    monkeypatch.setattr(sys.modules[__name__], "N", n)
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    opened(floor)
    base = getattr(fl, ram)
    armed = _cut_once(monkeypatch, base, base + 0x2000)
    with pytest.raises(OSError):
        fl.look(inp(None), path)
    assert not armed[0], "the cut happened"
    nam = list(fl.fea.NAM_PIDS)

    def entries(blob, off):
        return [struct.unpack_from("<H", blob, off + 2 * pid)[0] for pid in nam]
    store = (fl.fea.STORE, fl.fea.HDR_SECTORS) if ram == "HDR" else (fl.fea.ICON_STORE, fl.fea.ICON_HDR)
    assert entries(floor.sectors(*store), at) == [0xFFFF if ram == "HDR" else 0xFFFE] * 6, "the eMMC map was written before the cut"
    assert 0xFFFF not in entries(floor.mem, base - LO + at), "the RAM copy was not"
    fl.look(inp(None), path)
    assert entries(floor.mem, fl.HDR - LO + 24) == [0xFFFF] * 6, "Focus View's RAM copy finished"
    assert entries(floor.mem, fl.ICON_RAM - LO + 144) == [0xFFFE] * 6, "the chain icons' RAM copy finished"
    assert table(floor.mem, fl.HDR - LO + 1792)[20] == 3 and table(floor.mem, fl.ICON_RAM - LO + 1920)[20] == 3


def _cut_nth(monkeypatch, lo, hi, nth):
    """The nth RAM write into lo..hi fails (a lost USB link); the others go through."""
    import test_floor_manifest as tfm
    seen = [0]

    def wrap(real):
        def write(self, addr, data):
            if lo <= addr < hi:
                seen[0] += 1
                if seen[0] == nth:
                    raise OSError("USB link lost")
            return real(self, addr, data)
        return write
    monkeypatch.setattr(tfm.Poke, "write", wrap(tfm.Poke.write))
    monkeypatch.setattr(tfm.Poke, "write_bulk", wrap(tfm.Poke.write_bulk))
    return seen


@pytest.mark.parametrize("cut", [None, 1, 2])
def test_a_look_takes_the_old_icon_fill_off(setup, monkeypatch, cut):
    """A store sent by the old tools: the icon slots with no icon of their own point at the A2 Lite's old picture (its
    map entry). One look (without nam.slots) sets them to 0xffff and the NAM ids' icon map entries too, on the eMMC (one
    write) and in the chain icons' RAM copy (the table first, then the map); the slots' own icons stay. Cut off before
    its first or second RAM write into the icon copy, the next look finishes it."""
    floor, inp, path, art, own, _ = setup
    old_tools(monkeypatch)
    fl.send(inp({"21": {"ident": "small_blackface_combo"}, "5": {"picture": str(own), "icon": str(own)}}), path, False)
    opened(floor)
    itab = table(floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR), 1920)
    assert itab.count(OLD_FILL) == 126 and itab[20] == 3 and itab[4] == 5, "the old fill and two icons of their own"
    if cut:
        _cut_nth(monkeypatch, fl.ICON_RAM, fl.ICON_RAM + 0x2000, cut)
        with pytest.raises(OSError):
            fl.look(inp(None), path)
        if cut == 2:
            assert table(floor.mem, fl.ICON_RAM - LO + 1920).count(OLD_FILL) == 0, "the table went first"
            assert nam_entries(floor.mem, fl.ICON_RAM - LO + 144) == [OLD_FILL] * 6, "the map not yet"
    fl.look(inp(None), path)
    want = [0xFFFF] * 128
    want[20], want[4] = 3, 5
    ihdr = floor.sectors(fl.fea.ICON_STORE, fl.fea.ICON_HDR)
    assert table(ihdr, 1920) == want and nam_entries(ihdr, 144) == [0xFFFE] * 6
    assert table(floor.mem, fl.ICON_RAM - LO + 1920) == want, "and in the chain icons' RAM copy"
    assert nam_entries(floor.mem, fl.ICON_RAM - LO + 144) == [0xFFFE] * 6


def test_the_manifest_after_a_look_cut_off_in_its_ram_writes(setup, monkeypatch):
    """Capture-set review F4: a look cut off after its header write (a lost USB link). A reading (Art packs, another PC)
    must not find an "ok" manifest naming other slots than the header links."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    opened(floor)
    _cut_once(monkeypatch, fl.HDR, fl.HDR + 0x2000)
    with pytest.raises(OSError):
        fl.look(inp({"21": {"ident": "small_blackface_combo"}, "29": {"ident": "small_blackface_combo"}}), path)
    out = fl.status(path, full=True)
    hdr = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    on_floor = {str(k + 1) for k, v in enumerate(table(hdr, 1792)) if v != 0xFFFF}
    assert on_floor == {"21", "29"}
    assert out["manifest_state"] == "ok"
    assert set(out["manifest"]["packs"]["captures"]["slots"]) == on_floor,         f"the manifest reads ok but names slots {sorted(out['manifest']['packs']['captures']['slots'])}"
    assert set(json.loads(Path(path).read_text(encoding="utf-8"))["captures"]["slots"]) == on_floor


def test_a_look_refuses_an_index_past_the_store(setup):
    """Capture-set review F5: Focus View does not check a slot's picture index, so the tool does. A damaged or hand-edited
    record (a picture or icon index past the store) stops the look with exit 4 before anything is written."""
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    for part in ("pictures", "icons"):
        rec = json.loads(Path(path).read_text(encoding="utf-8"))
        good = dict(rec["captures"][part])
        rec["captures"][part][sha(art / "tweed_bassman.png")] = 60000
        Path(path).write_text(json.dumps(rec), encoding="utf-8")
        before = list(floor.writes)
        with pytest.raises(fl.Stop) as e:
            fl.look(inp({"7": {"ident": "tweed_bassman"}}), path)
        assert e.value.code == 4 and floor.writes == before, part
        rec["captures"][part] = good
        Path(path).write_text(json.dumps(rec), encoding="utf-8")
    fl.look(inp({"7": {"ident": "tweed_bassman"}}), path)  # (the record put right: the look goes)
    assert table(floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS), 1792)[6] == 4
