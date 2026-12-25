"""The on-unit switch of the model names (helix-floor/floor/names_switch.py, names_settings.py, m4/names_switch.s; Global
Settings > Unbound "Model Names").

Without the firmware: the rule that says which builds have it (the page's main build, not its fallback) and the setting's
line. With the stock Helix Floor 3.80.0 .hxf (not in the repo: point HX_FLOOR_HXF at it): a build of the captures store
with the names list, as the web builder makes it, without the metronome, browsing and Look A (they come after this stage),
and, when HX_FLOOR_BUILT_HXF names a finished build with the switch (--mix SMNLFIV), that one too. In unicorn, on the
image's own bytes:

- the image has the list's names in both tables, stock's for every model the list leaves alone and ours for our blocks;
- the boot's call with each value of the setting: every name in both tables is the stock file's or the list's, the identify
  reply's word follows, and nothing else in memory changes;
- the settings' own boot, knob, file and reset around it: a change shows at the next start, both ways, a reset gives the
  default (the list's), an install keeps the choice;
- what it costs."""
import csv
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_settings import FLOOR, build  # noqa: E402
sys.path.insert(0, str(FLOOR))
import names_settings as N  # noqa: E402
import settings as S  # noqa: E402
import stage_main as sm  # noqa: E402
import names_switch as sw  # noqa: E402

NAMES = FLOOR.parent / "names" / "real_names.csv"
KEY = "names.shown"
TABLES = (sm.TAB2_BASE_PTR, sm.TAB2_CNT_INSN, sm.BLIST_PTR_TAB, sm.BLIST_CNT_TAB)
HELIX, REAL = N.HELIX, N.REAL


# ---- without the firmware ----

def test_the_setting():
    s, p = S.declared()[KEY], S.registry(KEY)
    assert (s.choices, s.default, s.category, s.hidden) == (("Helix", "Real Gear"), REAL, S.UNBOUND, False)
    assert s.label == ("Model Names", "At Restart") and N.SETTINGS_TITLE == "Model Names"
    assert (p.group, p.word, p.lsb, p.width, p.vid, p.slot) == ("names", 62, 1, 1, 0xE2, 0)
    S.check(s, p)
    at, mask, helix = sw.helix_word()
    assert at == S.RECORDS + S.RECORD * 62 + S.VALUE and helix & ~mask == 0
    assert S.PACK_WORD & mask != helix, "the default is Real Gear"


@pytest.mark.parametrize("mix, there", [("SMNLFIV", True), ("NC", True), ("PMNLCIV", True), ("SMNLF", True),
                                        ("SPMNLV", False), ("SPMN", False), ("SPMC", False), ("C", False), ("", False)])
def test_which_builds_have_it(mix, there):
    """--mix (and the page: tests/test_floor_web_build.py holds the two environments together): a names list and the
    captures store, C or NAM Full's own."""
    code = ("import sys, os; sys.path.insert(0, sys.argv[1]); import build_floor2 as b; e = b.mix_env(sys.argv[2])\n"
            "if 'F' in sys.argv[2]: e = {**e, 'NAM_STORE_CMD': '1'}\n"                 # (its --full profile sets it)
            "import names_settings; print(names_settings.wanted(e))")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "METRO", "BROWSE"))}
    r = subprocess.run([sys.executable, "-c", code, str(FLOOR), mix], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stdout.split()[-1] == str(there), r.stdout + r.stderr


def test_rule_needs_the_tables_in_sdram_and_no_cost_labels():
    env = {"NAM_NAMES": "x.csv", "NAM_STORE_CMD": "1", "NAM_TABLES_SDRAM": "1"}
    assert N.wanted(env)
    for change in ({"NAM_NAMES": ""}, {"NAM_STORE_CMD": "0"}, {"NAM_TABLES_SDRAM": ""}, {"NAM_COST_LABELS": "1"}):
        assert not N.wanted({**env, **change}), change


def test_words_are_the_same_length():
    assert len(sw.REAL_WORD) == len(sw.HELIX_WORD) and sw.REAL_WORD != sw.HELIX_WORD


# ---- with it ----

def entry0(path):
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(str(path))
    return sm.Image(pa.get_entry_swapped(data, 0))


def listed(path):
    """{name index: the list's name} from the stock file's model database, as stage_main.main makes it."""
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(str(path))
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, sm.E_DB))
    return {pa.find_model(db, r["internal"])["words"][2]: r["real_name"]
            for r in csv.DictReader(open(NAMES, encoding="utf-8"))}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    out = {"NC": build(tmp_path_factory.mktemp("nc"), "C", NAM_NAMES=str(NAMES))[3]}
    built = os.environ.get("HX_FLOOR_BUILT_HXF")
    if built and sw.image_has(entry0(built)):
        out["built"] = built
    im = entry0(stock)
    names = sw.names(im, TABLES)
    real = listed(stock)
    want = {(ni, n): real[ni].encode().ljust(n, b"\0") if ni in real else raw for (ni, n), raw in names.items()}
    return {"files": out, "stock": names, "list": want, "real": real}


@pytest.fixture(params=["NC", "built"])
def image(world, request):
    if request.param not in world["files"]:
        pytest.skip("HX_FLOOR_BUILT_HXF names no build with the switch")
    return world["files"][request.param]


class Mem:
    """The unit's memory as an Image reads one."""
    def __init__(self, u):
        self.u = u

    def rd(self, at, n):
        return bytes(self.u.mem_read(at, n))

    def u32(self, at):
        return struct.unpack("<I", self.rd(at, 4))[0]


def floor(path):
    from test_floor_settings_packs import Fw
    return Fw(path)


def start(path, file=None, install=False, word=None):
    """One start of the unit: the program as loaded, the settings' boot (with the Globals file's words, or an install's),
    then app_init2's call at SITE. word: the setting's pack word, written over what the settings' boot left."""
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn import arm_const as a
    f = floor(path)
    f.built = entry0(path)
    f.boot(file=file, install=install)
    if word is not None:
        f.set(62, word)
    f.count, f.wrote = 0, set()
    u = f.u

    def code(*_):
        f.count += 1

    def write(u_, access, at, size, value, _):
        f.wrote.update(range(at, at + size))
    keep = {getattr(a, f"UC_ARM_REG_R{i}"): 0x1000 + i for i in range(4, 12)}
    for r, v in keep.items():
        u.reg_write(r, v)
    sp = 0x2A000000 - 0x1000
    u.reg_write(a.UC_ARM_REG_SP, sp)
    hooks = [u.hook_add(UC_HOOK_CODE, code), u.hook_add(UC_HOOK_MEM_WRITE, write)]
    u.emu_start(sw.SITE | 1, sw.SITE + 4, count=1_000_000)
    for h in hooks:
        u.hook_del(h)
    assert u.reg_read(a.UC_ARM_REG_PC) == sw.SITE + 4 and u.reg_read(a.UC_ARM_REG_SP) == sp
    assert {r: u.reg_read(r) for r in keep} == keep, "r4..r11 are the boot's"
    f.wrote -= set(range(sp - 0x100, sp))                                  # (its stack)
    return f


def shown(f, world):
    """"helix" or "list": whose names both tables hold, every one of them; the test fails on any mix."""
    seen = {}
    im = Mem(f.u)
    ours = 0
    for ni, va, n in sw.fields(im, TABLES):
        raw = im.rd(va, n)
        if (ni, n) not in world["stock"]:
            assert raw == f.built.rd(va, n), "our own blocks' names: never touched"
            ours += 1
        else:
            assert seen.setdefault((ni, n), raw) == raw
    assert ours > 3
    assert set(seen) == set(world["stock"])
    who = [w for w in ("stock", "list") if seen == world[w]]
    assert who, [(k, v, world["stock"][k], world["list"][k]) for k, v in seen.items() if v != world["list"][k]][:4]
    return {"stock": "helix", "list": "list"}[who[0]]


def feat(f):
    """`feat` of the identify reply's table as the info module would send it now."""
    import unbound_info
    im = Mem(f.u)
    tabp = im.u32(sw.BASE + sw.load()[1]["nm_tabp"])
    raw = im.rd(im.u32(tabp), im.u32(tabp - 8))                             # ui_tabp, ui_len
    tail = unbound_info.mf_head()
    assert raw.endswith(tail)
    return unbound_info.unpack(bytes([raw[0] - 2]) + raw[1:-len(tail)])[0]["feat"]     # (its last two keys come after it)


def word(value, rest=0):
    """Pack word 62 with the setting at `value` and other settings' bits."""
    p = S.registry(KEY)
    return S.PACK_WORD | rest | (value ^ REAL) << p.lsb


@pytest.mark.firmware
def test_the_image(world, image):
    """As built (no boot): the list's names, as in a build without the switch; a record for each field the list changed,
    with the stock bytes, and none for anything else."""
    im = entry0(image)
    got = {(ni, n): im.rd(va, n) for ni, va, n in sw.fields(im, TABLES)}
    assert {k: got[k] for k in world["stock"]} == world["list"]
    changed = {va: world["stock"][ni, n] for ni, va, n in sw.fields(im, TABLES)
               if (ni, n) in world["stock"] and world["stock"][ni, n] != world["list"][ni, n]}
    assert dict(sw.read(im)) == changed and len(sw.read(im)) == len(changed) > 1000
    assert im.rd(sw.word_at(im) - 1, 5) == b"\xa4real"
    assert len(world["real"]) == 533


@pytest.mark.firmware
@pytest.mark.parametrize("value, who", [
    (word(REAL), "list"), (word(HELIX), "helix"),
    (word(HELIX, 0x7FFFFFD), "helix"), (word(REAL, 0x7FFFFFD), "list"),    # every other bit of the word set
    (0, "list"), (0xFFFFFFFF, "list"), (0x2, "list"), (0xD2000002, "list")])     # no pack word: the default, as GET_VALUE reads it
def test_boot_with_each_value(world, image, value, who):
    f = start(image, word=value)
    assert shown(f, world) == who
    im = entry0(image)
    syms = sw.load()[1]
    state = set(range(sw.BASE + syms["nm_state"], sw.BASE + syms["nm_state"] + 4))
    fields = {a for va, raw in sw.read(im) + [(sw.word_at(im), b"helx")] for a in range(va, va + len(raw))} \
        if who == "helix" else set()
    assert f.wrote == fields | state
    assert f.r32(sw.BASE + syms["nm_state"]) == {"list": 1, "helix": 2}[who]
    words = feat(f)
    assert ("real" in words, "helx" in words) == ((True, False) if who == "list" else (False, True)), words


@pytest.mark.firmware
def test_the_knob_then_a_restart_both_ways(world, image):
    """The knob writes the pack word through the stock setter (which the unit saves); nothing changes on the running unit;
    the next start with that file shows it. Then back."""
    vid = S.vid(KEY)
    f = start(image)
    assert shown(f, world) == "list" and f.get(vid) == REAL
    assert f.label(vid) == "Model Names\nAt Restart" and [f.text(vid, i) for i in (0, 1)] == ["Helix", "Real Gear"]
    for delta, value, before, after in ((-4, HELIX, "list", "helix"), (4, REAL, "helix", "list")):
        assert f.step(vid, delta) == 1 and f.get(vid) == value
        assert shown(f, world) == before, "the names change at the next start"
        f = start(image, file=f.file_now())
        assert f.get(vid) == value and shown(f, world) == after


@pytest.mark.firmware
def test_resets_and_installs(world, image):
    """Helix set, then "Restore Global Settings": the setting reads the default at once, the names at the next start. A
    start with no Globals file (a factory reset) shows the default. An install of a build keeps the choice."""
    vid = S.vid(KEY)
    f = start(image, word=word(HELIX))
    f.restore()
    assert f.get(vid) == REAL and shown(f, world) == "helix"
    assert shown(start(image, file=f.file_now()), world) == "list"
    assert shown(start(image), world) == "list"
    kept = start(image, word=word(HELIX)).file_now()
    f = start(image, file=kept, install=True)
    assert f.get(vid) == HELIX and shown(f, world) == "helix"


@pytest.mark.firmware
def test_what_it_costs(world, image):
    """Once a boot: a compare on Real Gear, a copy of 28 KB on Helix. (No listener, no other call: the build
    writes one site, names_switch.SITE.)"""
    assert start(image).count < 40
    assert start(image, word=word(HELIX)).count < 300_000


@pytest.mark.firmware
def test_the_editor_sees_the_setting(image):
    blob = S.read_blob(entry0(image).rd)
    e = next(x for x in blob["entries"] if x["vid"] == S.vid(KEY))
    assert (e["choices"], e["default"], e["word"], e["lsb"], e["group"]) == (["Helix", "Real Gear"], 1, 62, 1, "names")
    assert ("Unbound: Model Names", [S.vid(KEY)]) in blob["pages"]


@pytest.mark.firmware
def test_a_build_without_the_switch_has_none(tmp_path):
    """The names without the store: the list's names for good, no module, no setting."""
    path = build(tmp_path, "", NAM_NAMES=str(NAMES))[3]
    im = entry0(path)
    assert not sw.image_has(im) and S.read_blob(im.rd) is None
    import hashlib
    assert hashlib.md5(im.rd(sw.BASE, sw.END - sw.BASE)).hexdigest() == sw.REGION_MD5
