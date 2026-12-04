"""The capture rules area (helix-floor/floor/auto/capture_rules.py): what lets a firmware built with NAM_CAPTURE_PICK=1 pick a
NAM capture's picture by itself from the slot's name (m4/capture_pick.s; docs/CAPTURE_PICK.md). floor_look.py send writes it
with the capture set when the store input has nam.rules; a look rewrites its guard sector (eMMC and the firmware's RAM copy).

No HX Edit, no Floor: the stand-in Floor and the small store builders of test_capture_set.py. The firmware itself runs in
helix-floor/floor/test_capture_pick.py (emulator), against the same Python algorithm tested here."""
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_capture_set import LOOK_A, MODELS, opened, setup, sha, table  # noqa: E402,F401  (setup: the fixture)
from test_floor_manifest import LO, floor, fl, fm  # noqa: E402,F401  (floor: the fixture)

import capture_rules as cr  # noqa: E402
import store_input  # noqa: E402

RULES = {"icons": [{"id": "small_blackface_combo", "group": "rig", "keywords": ["blackface", "velvet verb", "velvet"]},
                   {"id": "tweed_bassman", "group": "amp", "keywords": ["tweed", "bassmonster 59"]},
                   {"id": "plexi_100", "group": "amp", "keywords": ["zorbax", "super lead"]},
                   {"id": "only_in_the_editor", "group": "amp", "keywords": ["phantom"]}],
         "weak": ["velvet"], "generic": {"amp": ["tweed_bassman"], "other": ["plexi_100", "tweed_bassman"]}}


# ---- the area, pure --------------------------------------------------------------------------------------------------------

def test_name_hash_is_fnv1a_of_the_floor_name():
    assert cr.name_hash("a") == 0xE40C292C                       # FNV-1a's published value for "a"
    assert cr.name_hash("") == 0 and cr.name_hash(None) == 0 and cr.name_hash("\0x") == 0
    assert cr.name_hash("x" * 63) == cr.name_hash("x" * 63 + "more"), "the Floor keeps 63 bytes"
    assert cr.name_hash("ab\0cd") == cr.name_hash("ab") and cr.name_hash(b"ab") == cr.name_hash("ab")
    assert cr.name_bytes("é" * 40) == ("é" * 40).encode()[:63]


def test_texts_follow_the_editor():
    assert cr.texts("JHS_MorningGlory_Red G3") == (b" jhs morning glory red g3 ", b" jhs morningglory red g3 ")
    assert cr.texts("__4x12  (V30)__") == (b" 4x12 v30 ", b" 4x12 v30 ")
    assert cr.texts("ZX.2+ AC30") == (b" zx.2+ ac30 ", b" zx.2+ ac30 ")
    assert cr.texts("") == (b" ", b" ")
    assert cr.keyword_text("Super-Lead ") == b"super lead" and cr.keyword_text("  ") is None


def test_rows_scores_and_order():
    rows, generic, skipped = cr.rows_of([RULES], ["plexi_100", "small_blackface_combo", "tweed_bassman"])
    cues = [r for r in rows if r[1] & cr.F_CUE]
    assert [r[0] for r in cues] == [k.encode() for k in cr.CAB_CUE] and rows[:len(cues)] == cues, "the cab cues first"
    kw = {r[0]: r for r in rows if not r[1] & cr.F_CUE}
    assert kw[b"velvet verb"][2:] == (11, 11, 1) and kw[b"velvet"][2:] == (1, 1, 1), "weak words score 1"
    assert kw[b"bassmonster 59"][1] == cr.F_DIGIT and kw[b"tweed"][1] == 0
    assert generic == [0, 2] and skipped == ["only_in_the_editor"]
    cab = {"icons": [{"id": "plexi_100", "group": "cab", "keywords": ["v30"]}]}
    rows, _, _ = cr.rows_of([cab], ["plexi_100"])
    assert rows[-1][1:] == (cr.F_DIGIT, 0, 13, 0), "a cab's keyword: -3 without a cab cue, +10 with one"
    # two packs: the first wins a tie, and its generic pool is used
    brand = {"icons": [{"id": "tweed_bassman", "group": "amp", "keywords": ["zorbax"]}], "generic": {"other": ["tweed_bassman"]}}
    area = cr.build([brand, RULES], [(i, k, k) for k, i in enumerate(["plexi_100", "small_blackface_combo", "tweed_bassman"])])
    assert cr.pick(area, "Zorbax crunch") == 2 and cr.pick(area, "nothing here") == 2


def test_build_and_parse():
    choices = [("plexi_100", 2, 12), ("small_blackface_combo", 3, None), ("tweed_bassman", 4, 14)]
    area = cr.build([RULES], choices, {21: cr.name_hash("Velvet Verb"), "3": 7})
    assert len(area) % 512 == 0 and len(area) <= cr.SIZE and area[:4] == b"HXCR"
    a = cr.parse(area)
    assert a["P"] == 3 and a["choices"] == [(2, 12), (3, 0xFFFF), (4, 14)] and a["generic"] == [0, 2]
    assert a["guards"][20] == cr.name_hash("Velvet Verb") and a["guards"][2] == 7 and a["guards"].count(0) == 126
    assert cr.parse(area[:512])["rows"] == [], "rows past the sectors in use are not read"
    assert cr.parse(b"HXCX" + area[4:]) is None and cr.parse(None) is None
    assert cr.slot_picture(area, 21, "Velvet Verb", 9) == 9, "the link, for its own capture"
    assert cr.slot_picture(area, 21, "Tweed lead", 9) == 4 and cr.slot_picture(area, 21, "Tweed lead", 9, 1) == 14
    assert cr.slot_picture(area, 22, "Tweed lead", 9) == 9, "a link without a guard always wins"
    assert cr.slot_picture(area, 21, "", 9) == 0xFFFF and cr.slot_picture(None, 21, "Tweed", 9) == 9
    s1 = cr.summary(area, [RULES], [c[0] for c in choices])
    s2 = cr.summary(cr.build([RULES], choices, {}), [RULES], [c[0] for c in choices])
    assert s1 == s2 and s1["keywords"] == 7 and s1["skipped"] == ["only_in_the_editor"], "the guards are not the rules"
    with pytest.raises(cr.RulesError):
        cr.build([RULES], [("x%d" % k, k, k) for k in range(cr.MAX_CHOICES + 1)])
    many = {"icons": [{"id": "plexi_100", "group": "amp", "keywords": ["k%05d" % k for k in range(3000)]}]}
    with pytest.raises(cr.RulesError):
        cr.build([many], choices)


def test_guards_of_the_store_input():
    slots = {21: {"ident": "small_blackface_combo", "picture": "p", "icon": "p", "name": "Velvet Verb"},
             5: {"picture": "own", "icon": "own", "ident": None},              # no name: no guard (the link always wins)
             6: {"picture": None, "icon": None, "ident": None, "name": "x"}}   # no link: nothing to guard
    assert cr.guards_of(slots) == {21: cr.name_hash("Velvet Verb")}


def test_store_input_rules_and_names(tmp_path):
    path = tmp_path / "icons.json"
    path.write_text(json.dumps(RULES), encoding="utf-8")
    base = {"format": 1, "nam": {"slots": {"3": {"picture": "/p.png", "name": "Velvet Verb"}}}}
    for rules in (RULES, str(path), [str(path), RULES]):
        n = store_input.normalize(dict(base, nam=dict(base["nam"], rules=rules)), check_files=False)
        assert n["nam_rules"][0] == RULES and n["nam"][3]["name"] == "Velvet Verb"
    for bad in ({"icons": "no"}, str(tmp_path / "none.json"), [{"icons": [{"id": 3}]}]):
        with pytest.raises(store_input.StoreInputError):
            store_input.normalize(dict(base, nam=dict(base["nam"], rules=bad)), check_files=False)
    with pytest.raises(store_input.StoreInputError):
        store_input.normalize({"format": 1, "nam": {"slots": {"3": {"picture": "/p.png", "name": 5}}}}, check_files=False)


# ---- send and look on the stand-in Floor --------------------------------------------------------------------------------

def area_on(floor):
    return floor.sectors(cr.SECTOR, cr.SECTORS)


def test_send_writes_the_rules(setup):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo", "name": "Velvet Verb clean"}}, rules=RULES), path, False)
    a = cr.parse(area_on(floor))
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    cap = rec["captures"]
    ids = ["plexi_100", "small_blackface_combo", "tweed_bassman"]
    assert a["choices"] == [(cap["pictures"][cap["set"]["sha"][i]], cap["icons"][cap["set"]["sha"][i]]) for i in ids] \
        == [(MODELS + k, MODELS + k) for k in range(3)], "the set's pictures, in ident order, Focus View and chain icon"
    assert a["guards"][20] == cr.name_hash("Velvet Verb clean") and cap["guards"] == {"21": a["guards"][20]}
    assert cap["rules"]["keywords"] == 7 and cap["rules"]["choices"] == 3 and cap["rules"]["skipped"] == ["only_in_the_editor"]
    man = fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]
    assert man["packs"]["captures"]["rules"] == {k: cap["rules"][k] for k in ("keywords", "choices", "sha")}
    # what the firmware will show: slot 21's link while its capture is there; any other slot, its name's pick
    assert cr.slot_picture(a, 21, "Velvet Verb clean", MODELS + 1) == MODELS + 1
    assert cr.slot_picture(a, 9, "Bassmonster 59 dimed", 0xFFFF) == MODELS + 2
    assert cr.slot_picture(a, 21, "Zorbax", MODELS + 1) == MODELS + 0, "slot 21 now holds another capture"
    assert not any(floor.mem[LOOK_A[0] - LO:LOOK_A[1] - LO])


def test_send_without_rules_clears_them(setup):
    floor, inp, path, art, own, _ = setup
    floor.put(cr.SECTOR, cr.build([RULES], [("plexi_100", 1, 1)]))      # an older send's rules
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    assert cr.parse(area_on(floor)) is None and not any(floor.sectors(cr.SECTOR, 1))
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    assert "rules" not in rec["captures"]
    assert "rules" not in fm.parse(floor.sectors(fm.SECTOR, fm.SECTORS))[1]["packs"]["captures"]


def test_send_refuses_foreign_rules_sectors(setup):
    floor, inp, path, art, own, _ = setup
    floor.put(cr.SECTOR, b"something else" + bytes(498))
    with pytest.raises(fl.Stop) as e:
        fl.send(inp({}, rules=RULES), path, False)
    assert "capture rules" in str(e.value) and not floor.writes


def test_a_look_rewrites_the_guards_live(setup):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo", "name": "Velvet Verb clean"}}, rules=RULES), path, False)
    opened(floor)
    floor.mem[cr.RAM - LO:cr.RAM - LO + cr.SIZE] = area_on(floor)       # the firmware has read the area (its first paint)
    before = list(floor.writes)
    fl.look(inp({"21": {"ident": "small_blackface_combo", "name": "Velvet Verb clean"},
                 "29": {"ident": "tweed_bassman", "name": "My amp"}}, rules=RULES), path)
    want = cr.guards_sector({21: cr.name_hash("Velvet Verb clean"), 29: cr.name_hash("My amp")})
    assert floor.sectors(cr.SECTOR + 1, 1) == want and (cr.SECTOR + 1, 1) in floor.writes[len(before):]
    assert bytes(floor.mem[cr.RAM - LO + cr.GUARDS:cr.RAM - LO + cr.GUARDS + 512]) == want, "the RAM copy: the next paint"
    assert floor.sectors(cr.SECTOR + 2, cr.SECTORS - 2) == area_on(floor)[1024:], "the rules themselves stay"
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    assert rec["captures"]["guards"] == {"21": cr.name_hash("Velvet Verb clean"), "29": cr.name_hash("My amp")}
    assert table(floor.mem, fl.HDR - LO + 1792)[28] == MODELS + 2
    assert not any(floor.mem[LOOK_A[0] - LO:LOOK_A[1] - LO])
    # the same again: nothing to write; a file without names (an editor that sends none): links always win again
    before = list(floor.writes)
    fl.look(inp({"21": {"ident": "small_blackface_combo", "name": "Velvet Verb clean"},
                 "29": {"ident": "tweed_bassman", "name": "My amp"}}, rules=RULES), path)
    assert (cr.SECTOR + 1, 1) not in floor.writes[len(before):]
    fl.look(inp({"21": {"ident": "small_blackface_combo"}}, rules=RULES), path)
    assert not any(floor.sectors(cr.SECTOR + 1, 1)) and not any(floor.mem[cr.RAM - LO + cr.GUARDS:cr.RAM - LO + cr.GUARDS + 512])


def test_a_look_before_the_firmware_read_the_rules(setup, capsys):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({}, rules=RULES), path, False)
    fl.JSON_OUT = True
    try:
        fl.look(inp({"21": {"ident": "small_blackface_combo", "name": "Velvet Verb"}}, rules=RULES), path)
    finally:
        fl.JSON_OUT = False
    event = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert event["rules_ram"] == "next-open" and "capture guards" in event["emmc"]
    assert cr.parse(area_on(floor))["guards"][20] == cr.name_hash("Velvet Verb")
    assert not any(floor.mem[cr.RAM - LO:cr.RAM - LO + 1024]), "no RAM write where the firmware has read nothing"


def test_a_look_on_a_send_without_rules_leaves_the_area(setup):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({"21": {"ident": "small_blackface_combo"}}), path, False)
    fl.look(inp({"21": {"ident": "small_blackface_combo", "name": "Velvet Verb"}}), path)
    assert not any(area_on(floor))


def test_tools_that_rewrite_pictures_clear_the_rules(setup):
    floor, inp, path, art, own, _ = setup
    fl.send(inp({}, rules=RULES), path, False)
    p = fl.connect()
    fm.invalidate(p, fl.fea.floor_emmc)
    assert not any(floor.sectors(cr.SECTOR, 1)) and not any(floor.sectors(fm.SECTOR, fm.SECTORS))
