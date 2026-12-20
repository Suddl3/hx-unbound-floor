"""The captures store in builds without NAM Full (helix-floor/floor/stage_store.py, the feed host nam_afb.py): the
switches it needs and refuses (the lite store, in every family), its order in the tables' hole, the rooms at the hole's
end, the 0x4f table's kinds marker, the lite filter's blocks, the title's exit words, the boot site it shares with NAM
Full's boot stub, the meter's pin, and the profile build_floor2.py --mix gives a mix without NAM Full. The built images:
helix-floor/floor/test_store_tick.py (unicorn, run directly) and tests/test_floor_web_build.py (the builder's mixes)."""
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
sys.path.insert(0, str(FLOOR))
import fn_hole  # noqa: E402
import ir_filter  # noqa: E402
import ir_title  # noqa: E402
import nam_store  # noqa: E402
import nam_afb  # noqa: E402
import settings  # noqa: E402
import nam_title  # noqa: E402
import stage_store  # noqa: E402
import unbound_info  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))
from test_store_pool_kernel import first_stage_env  # noqa: E402

# the store's switches in a build without NAM Full (build_floor2.py --mix sets them: the release profile)
ENV = {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_STORE_LITE": "1", "NAM_STORE_TITLE": "1",
       "NAM_LITE_POOL": "1", "NAM_RELEASE": "1"}
DEBUG = dict({k: v for k, v in ENV.items() if k != "NAM_RELEASE"}, NAM_STORE_DEBUG="1")   # the debug twin's
LITE = [(380, 3250)]
PEDAL = [(380, 3250), (768, 750), (516, 2800), (572, 2575)]
FAMILIES = {"": LITE, "P": PEDAL}               # the builder's Lite-only mixes and its P mixes: their NAM blocks


def placed(blocks, end=0x1001F1B4, env=ENV):
    h = stage_store.new_hole(end, blocks)
    return h, stage_store.place(h, *unbound_info.unpack_table(unbound_info.table(blocks, env)), env=env)


def table_of(st):
    raw = st["table"]
    t, used = unbound_info.unpack(bytes([raw[0] - 1]) + raw[1:-len(unbound_info.mf_head())])
    assert used == len(raw) - len(unbound_info.mf_head())
    return t


def test_switches():
    """The store without NAM Full is the lite store: the tables in SDRAM, the core, the lite store, its title and the
    Lite kernels on the pool, the same set in every family; only AFB needs NAM Full; the debug ops are the debug twin's
    (never with NAM_RELEASE)."""
    want = {"cmd": True, "emmc": True, "debug": False, "afb": False, "lite": True, "title": True}
    assert stage_store.switches(True, ENV) == want
    assert stage_store.switches(True, DEBUG) == dict(want, debug=True)
    assert stage_store.FULL_ONLY == ("NAM_AFB",)
    assert stage_store.enabled(ENV) and not stage_store.enabled(dict(ENV, NAM_FULL="1"))
    with pytest.raises(AssertionError, match="NAM_TABLES_SDRAM"):
        stage_store.switches(False, ENV)
    with pytest.raises(AssertionError, match="needs NAM_FULL"):
        stage_store.switches(True, dict(ENV, NAM_AFB="1"))
    with pytest.raises(AssertionError, match="refused in a release"):
        stage_store.switches(True, dict(ENV, NAM_STORE_DEBUG="1"))
    with pytest.raises(AssertionError):
        stage_store.switches(True, {"NAM_STORE_EMMC": "1"})
    # (a NAM Full mix's Look A stage imports stage_main in the mix's own environment, the store's two switches without
    #  NAM_FULL: the import-time check passes, the rule is place()'s)
    assert stage_store.switches(True, {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1"})["cmd"]


@pytest.mark.parametrize("missing", ["NAM_LITE_POOL", "NAM_STORE_LITE", "NAM_STORE_TITLE", "NAM_STORE_EMMC"])
def test_store_rule(missing):
    """A build carries the store only if every Lite kernel in it reads the pool: a store without NAM_LITE_POOL stops,
    and so does one without the lite store, its core or its title."""
    env = {k: v for k, v in ENV.items() if k != missing}
    with pytest.raises(AssertionError, match=missing + "=1"):
        stage_store.rule(env)
    with pytest.raises(AssertionError, match=missing + "=1"):
        placed(LITE, env=env)
    stage_store.rule(ENV)
    stage_store.rule(DEBUG)


def test_pool_needs_the_store():
    """Without NAM Full, NAM_LITE_POOL without the store stops stage_main's build (pool_check, build_e0's first
    step): the Lite kernels would read a pool no feed fills."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    env.update(PYTHONUTF8="1", NAM_LITE_POOL="1", NAM_TABLES_SDRAM="1")
    run = "import stage_main as s, inspect; assert 'pool_check()' in inspect.getsource(s.build_e0).split('im = ')[0]; s.pool_check()"
    r = subprocess.run([sys.executable, "-c", run], cwd=FLOOR, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode != 0 and "NAM_LITE_POOL=1 needs the captures store" in r.stderr, r.stderr[-1500:]
    r = subprocess.run([sys.executable, "-c", run], cwd=FLOOR, capture_output=True, text=True,
                       timeout=300, env=dict(env, NAM_UNBOUND_INFO="1", **ENV))
    assert r.returncode == 0, r.stderr[-1500:]


def test_hole_order_and_rooms():
    """From the hole's start, back to back and word aligned: the lite command module, the lite core, the feed host (its
    twin in the debug twin), the table's slot (the lite table's), the lite title; from the end: the IR filter's room
    (the lite filter's size), then the info module's (the largest for the blocks)."""
    for blocks, end in ((LITE, 0x1001F1B4), (PEDAL, 0x1001F40C)):
        h, st = placed(blocks, end)
        names = [n for n, _, _ in st["parts"]]
        assert names == ["cmd", "emmc", "host", "table", "title"]
        at = stage_store.hole_start()
        for n, va, b in st["parts"]:
            assert va == at and va % 4 == 0, n
            at = va + fn_hole.r4(stage_store.TABLE_SLOT if n == "table" else len(b))
        size = {n: len(b) for n, _, b in st["parts"]}
        assert size["cmd"] == len(nam_store.load("cmd", True)[0]) and size["emmc"] == len(nam_store.load("emmc", True)[0])
        assert st["parts"][4][2] == nam_title.load(True)[0]
        assert stage_store.TABLE_SLOT == fn_hole.r4(unbound_info.MAX_TABLE_LITE) >= len(st["table"])
        with settings.assume(True):                     # a build with the filter has the settings module: its size
            assert stage_store.filter_room() == fn_hole.r4(len(ir_filter.load(lite=True)[0])) == 804
        with settings.assume(False):                    # one without keeps the room builds always had
            assert stage_store.filter_room() == ir_filter.ROOM_WITHOUT_SETTINGS[1] == 752
        assert h.at("filter") == end - stage_store.filter_room()
        assert h.at("info") == h.at("filter") - stage_store.info_room(blocks)
        assert stage_store.info_room(blocks) >= unbound_info.load(fn6c=True)[1]["ui_table"]
        assert h.free() > 36_000
        assert st["feat"] == nam_store.FEAT_EMMC | nam_store.FEAT_HOST
        hva, hcode = st["parts"][2][1:]
        assert size["host"] == len(nam_afb.load(host=True)[0]) and hcode == nam_afb.build_host(st["entries"]["nc_init"])
        assert st["entries"]["host_boot"] == hva + nam_afb.load(host=True)[1]["afb_boot"] | 1
        ccode = st["parts"][0][2]
        assert ccode == nam_store.build(st["parts"][0][1], st["parts"][1][1], ENV, host=True)[0]
        twin = placed(blocks, end, DEBUG)[1]
        assert twin["parts"][2][2] == nam_afb.build_host(twin["entries"]["nc_init"], debug=True)
        assert twin["parts"][0][2] == nam_store.build(twin["parts"][0][1], twin["parts"][1][1], DEBUG, host=True)[0]
        assert twin["entries"]["host_boot"] == twin["parts"][2][1] + nam_afb.load(host=True, debug=True)[1]["afb_boot"] | 1
        assert st["entries"]["store_read_lite"] == st["parts"][0][1] + nam_store.load("cmd", True)[1]["store_read_lite"] | 1
    assert stage_store.info_room(LITE) == 392 and stage_store.info_room(PEDAL) == 416


@pytest.mark.parametrize("family", list(FAMILIES))
def test_table_has_the_kinds_marker(family):
    """The 0x4f table in every family: `store` with kinds [1, 2, 3], the layout and value map ids; feat ends with
    "store", "store_emmc" (no "afb"); the debug twin's also says "store_debug"."""
    blocks = FAMILIES[family]
    t = table_of(placed(blocks)[1])
    assert t["store"] == nam_store.store_table(True)
    assert t["store"]["kinds"] == [1, 2, 3] and t["store"]["layout"] == f"{nam_store.LAYOUT:08x}"
    assert t["store"]["vmap"] == f"{nam_store.VMAP:08x}"
    assert t["blocks"] == [list(b) for b in blocks] and t["ver"] == unbound_info.VERSION == 1
    assert t["feat"][-2:] == ["store", "store_emmc"] and "afb" not in t["feat"] and "store_debug" not in t["feat"]
    st = placed(blocks, env=DEBUG)[1]
    assert table_of(st)["feat"][-3:] == ["store", "store_emmc", "store_debug"]
    assert st["feat"] == nam_store.FEAT_EMMC | nam_store.FEAT_DEBUG | nam_store.FEAT_HOST


@pytest.mark.parametrize("family", list(FAMILIES))
def test_filter_ktab(family):
    """The IR / NAM slot filter of a store build: the lite variant with the build's own blocks, in the tables' order
    ([380]; with P [380, 768, 516, 572]), each with ir_filter.KTAB's kind and classes, and the store's state block."""
    pids = [p for p, _ in FAMILIES[family]]
    assert pids == {"": [380], "P": [380, 768, 516, 572]}[family]
    code, syms = stage_store.filter_build(pids)
    assert (code, syms) == ir_filter.build([], 0, sb=nam_store.SB, ktab=pids)
    with settings.assume(True):                         # (a build with the filter has the settings module)
        assert len(code) <= stage_store.filter_room()
    rows = [struct.unpack_from("<HBB", code, syms["if_ktab"] + 4 * i) for i in range(ir_filter.MAX_KTAB + 1)]
    assert rows[:len(pids)] == [(p, *ir_filter.KTAB[p]) for p in pids]
    assert all(r == (0, 0, 0) for r in rows[len(pids):])
    assert struct.unpack_from("<I", code, syms["if_sb"])[0] == nam_store.SB


@pytest.mark.parametrize("family", list(FAMILIES))
def test_title_exit_words(family):
    """ir_title's caves are built with no preset id of their own and their two exit words name the lite title module
    in the hole: nt_title | 1 and nt_knob | 1 (as NAM Full's title_words)."""
    h, st = placed(FAMILIES[family])
    base = 0x1001F40C
    code, ca, cb = ir_title.build(base, [])
    out = stage_store.title_words(base, code, st)
    ex, tva = ir_title.exits(base, []), dict((n, va) for n, va, _ in st["parts"])["title"]
    syms = nam_title.load(True)[1]
    got = {k: struct.unpack_from("<I", out, ex[k] - base)[0] for k in ex}
    assert got == {"w_non_ir": (tva + syms["nt_title"]) | 1, "w_b_ret": (tva + syms["nt_knob"]) | 1}
    assert all(stage_store.hole_start() <= w < h.top() for w in got.values()), "an exit word leaves the hole"
    assert struct.unpack_from("<I", code, ex["w_non_ir"] - base)[0] == ir_title.NON_IR | 1
    assert struct.unpack_from("<I", code, ex["w_b_ret"] - base)[0] == ir_title.B_RET | 1
    diff = [i for i in range(len(code)) if code[i] != out[i]]
    assert len(out) == len(code) and set(i & ~3 for i in diff) == {ex[k] - base for k in ex}
    assert st["title_words"] == {ex["w_non_ir"]: (ir_title.NON_IR | 1, got["w_non_ir"]),
                                 ex["w_b_ret"]: (ir_title.B_RET | 1, got["w_b_ret"])}
    with pytest.raises(AssertionError, match="exit"):       # caves with a preset id of their own: not the store's
        stage_store.title_words(base, out, st)


# ------------------------------------------------------------------ build_floor2.py --mix: the profile
@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["C", "PC", "PMNLCI"])
def test_mix_without_full_sets_the_store_profile(monkeypatch, tmp_path, mix):
    """A builder store mix without NAM Full (C): the release profile (the lite store, the Lite kernels on the pool, no debug op)
    and the store's title, the same in every family."""
    import build_floor2 as b
    env = first_stage_env(monkeypatch, tmp_path, ["--mix", mix])
    got = {k: env.get(k) for k in ("NAM_STORE_CMD", "NAM_STORE_EMMC", "NAM_STORE_LITE", "NAM_STORE_TITLE",
                                   "NAM_LITE_POOL", "NAM_RELEASE", "NAM_STORE_DEBUG", "NAM_AFB", "NAM_FN_OVERLAY")}
    assert got == dict(ENV, NAM_STORE_DEBUG=None, NAM_AFB=None, NAM_FN_OVERLAY=None), mix
    stage_store.switches(True, env)
    stage_store.rule(env)
    assert {k: b.mix_env(mix).get(k) for k in got} == got, "mix_env has the same profile"


@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["none", "P", "SPMLI"])
def test_mix_without_store_has_no_store(monkeypatch, tmp_path, mix):
    """A builder mix without the store (no C, no F): none of the store's variables reach the build, NAM_FN_OVERLAY in
    the shell included (no debug twin: there is no store), so its NAM blocks play captures from User IR slots."""
    ov = tmp_path / "overlay"
    ov.mkdir()
    env = first_stage_env(monkeypatch, tmp_path, ["--mix", mix], shell=[("NAM_FN_OVERLAY", str(ov))])
    assert not {k for k in env if k.startswith("NAM_STORE") or k in ("NAM_LITE_POOL", "NAM_RELEASE", "NAM_AFB",
                                                                     "NAM_FN_OVERLAY")}, (mix, env)
    assert env.get("NAM_TABLES_SDRAM") == "1"


@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["C", "PC"])
def test_debug_twin_of_a_mix_without_full(monkeypatch, tmp_path, mix):
    """NAM_FN_OVERLAY set (as NAM Full's debug twin): the mix's debug twin, with the store's debug ops and no
    NAM_RELEASE; its 0x4f table says "store_debug"."""
    ov = tmp_path / "overlay"
    ov.mkdir()
    env = first_stage_env(monkeypatch, tmp_path, ["--mix", mix], shell=[("NAM_FN_OVERLAY", str(ov))],
                          out="o_DEBUG.hxf")
    assert env.get("NAM_STORE_DEBUG") == "1" and "NAM_RELEASE" not in env and env.get("NAM_FN_OVERLAY") == str(ov)
    assert {k: env.get(k) for k in DEBUG} == DEBUG
    assert stage_store.switches(True, env)["debug"]
    stage_store.rule(env)
    st = placed(FAMILIES[mix.replace("C", "")], env=env)[1]
    assert "store_debug" in table_of(st)["feat"]


@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["C", "PC"])
def test_debug_twin_never_takes_a_release_name(monkeypatch, tmp_path, mix):
    """NAM_FN_OVERLAY set and -o naming a file without _DEBUG: the build stops before its first stage, so the twin is
    never written under a release's file name."""
    ov = tmp_path / "overlay"
    ov.mkdir()
    with pytest.raises(SystemExit, match=r"debug twin.*_DEBUG\.hxf.*unset NAM_FN_OVERLAY"):
        first_stage_env(monkeypatch, tmp_path, ["--mix", mix], shell=[("NAM_FN_OVERLAY", str(ov))])


@pytest.mark.firmware
def test_full_mix_ignores_the_overlay(monkeypatch, tmp_path):
    """A mix with NAM Full is the page's build whatever the shell holds: the overlay never reaches it."""
    ov = tmp_path / "overlay"
    ov.mkdir()
    env = first_stage_env(monkeypatch, tmp_path, ["--mix", "MNLFI"], shell=[("NAM_FN_OVERLAY", str(ov))])
    assert "NAM_FN_OVERLAY" not in env and env.get("NAM_RELEASE") == "1" and "NAM_STORE_DEBUG" not in env


@pytest.mark.firmware
@pytest.mark.parametrize("tables", [True, False])
def test_store_from_the_callers_environment(monkeypatch, tmp_path, tables):
    """Without --mix and without --full: a caller's builder environment (the tables in SDRAM and the store) keeps the
    store's variables as given; without the tables in SDRAM they are removed as every FN6c switch is. (Without the
    metronome and browsing settings, which need --mix.)"""
    import build_floor2 as b
    shell = [(k, v) for k, v in b.mix_env("C").items()
             if k not in ("METRONOME", "METRO_MIX", "BROWSE") and (tables or k != "NAM_TABLES_SDRAM")]
    env = first_stage_env(monkeypatch, tmp_path, [], shell=shell)
    if tables:
        assert {k: env.get(k) for k in ENV} == ENV and "NAM_STORE_DEBUG" not in env
        stage_store.rule(env)
    else:
        assert not [k for k in list(ENV) + ["NAM_STORE_DEBUG"] if k in env]


def test_boot_site_is_full_stubs():
    """The feed host's boot site is NAM Full's boot stub's: one site, the same stock bytes."""
    import stage_full
    assert (nam_afb.BOOT_SITE, nam_afb.BOOT_STOCK) == (stage_full.BOOT_SITE, stage_full.BOOT_STOCK)
    assert (nam_afb.BOOT_CALL, nam_afb.BOOT_CALL_STOCK) == (stage_full.BOOT_CALL, stage_full.BOOT_CALL_STOCK)
    assert (nam_afb.BOOT_FUNC, nam_afb.BOOT_FUNC_STOCK) == (stage_full.BOOT_FUNC, stage_full.BOOT_FUNC_STOCK)
    assert nam_afb.boot_tramp(0x10013A6C) == stage_full.boot_tramp(0x10013A6C)


def test_meter_pin():
    """The meter's place per layout is one of Look A's prebuilt places; zeros up to it; a build past it stops."""
    assert set(stage_store.METER_AT.values()) == set(stage_store.meter_places())
    assert stage_store.meter_pin(0x1001F480, True, True) == bytes(4)
    assert stage_store.meter_pin(0x1001F480, False, True) == b""
    with pytest.raises(AssertionError, match="past its place"):
        stage_store.meter_pin(0x1001F488, True, True)
    with pytest.raises(AssertionError, match="past its place"):
        stage_store.meter_pin(0x1001F830, True, False)
