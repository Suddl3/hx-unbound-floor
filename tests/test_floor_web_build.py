"""floor-web/floor-worker.js, the in-browser Floor build: it loads every Python module the build's scripts import.
A module missing from its SOURCES list fails only in the browser (the Pyodide run cannot fetch it), so check here.
FULL_SOURCES (NAM Full's modules) are fetched only for a NAM Full build; SOURCES alone build every other mix.
Each mix (a letter per option, the worker's mixOf) is the file build_floor2.py --mix builds on a PC: its REFERENCE MD5."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKER = (ROOT / "floor-web/floor-worker.js").read_text(encoding="utf-8")
DIRS = ("helix-floor/floor", "tools", "tools/sharc")
NOT_IN_BROWSER = {"capstone", "bench2", "look_boot", "zig_env"}  # capstone: stubbed (listing only); bench2: the kernels' --bench only;
                                                     # look_boot: compiles Look A's parts (zig), the browser uses them prebuilt;
                                                     # zig_env: the environment of a zig call (only code that starts zig imports it)


def listed(name="SOURCES"):
    """The files of one of the worker's fetch lists: SOURCES (every build), FULL_SOURCES (NAM Full builds only)."""
    return set(re.findall(r'"((?:helix-floor|tools)/[\w/.-]+)"', WORKER.split(f"var {name} = [")[1].split("];")[0]))


def all_listed():
    return listed() | listed("FULL_SOURCES")


def local_module(name):
    for d in DIRS:
        if (ROOT / d / f"{name}.py").is_file():
            return f"{d}/{name}.py"
    return None


def test_listed_files_exist():
    assert all((ROOT / p).is_file() for p in all_listed())


def test_sources_cover_every_import():
    have = all_listed()
    need, todo = set(), [p for p in have if p.endswith(".py")]
    while todo:
        text = (ROOT / todo.pop()).read_text(encoding="utf-8")
        names = re.findall(r"^\s*import (\w+)", text, re.M) + re.findall(r"^\s*from (\w+) import", text, re.M)
        for name in set(names) - NOT_IN_BROWSER:
            path = local_module(name)
            if path and path not in need:
                need.add(path)
                todo.append(path)
    assert not need - have, f"missing from floor-worker.js SOURCES: {sorted(need - have)}"


def test_data_files_listed():
    """The stages also read assembled modules and data beside them; each must be fetched too."""
    have = all_listed()
    for p in [p for p in have if p.startswith("helix-floor/floor/") and p.endswith(".py")]:
        text = (ROOT / p).read_text(encoding="utf-8")
        for name in re.findall(r'os\.path\.join\(HERE, "m4", "(\w+\.(?:bin|json))"\)', text):
            assert f"helix-floor/floor/m4/{name}" in have, f"{p} reads m4/{name}"
    assert (ROOT / re.search(r'var SPLASH = "([^"]+)"', WORKER).group(1)).is_file()


def test_lite_variants_listed():
    """NAM_STORE_LITE's modules (m4/<name>_lite.bin and .json: the store, the core, AFB, the IR filter, the title) are read
    by name through the Full-only module's path (nam_store / nam_afb / ir_filter / nam_title derive it), so the pattern check
    above cannot see them: every committed *_lite file in m4 must be listed, and every listed one must exist."""
    have = all_listed()
    lite = sorted(p.name for p in (ROOT / "helix-floor/floor/m4").glob("*_lite.*") if p.suffix in (".bin", ".json"))
    assert {"ir_filter_lite.bin", "nam_title_lite.bin", "nam_store_cmd_lite.bin", "nam_store_emmc_lite.bin",
            "nam_afb_lite.bin"} <= set(lite), lite
    for name in lite:
        assert f"helix-floor/floor/m4/{name}" in have, f"m4/{name} is not in floor-worker.js's data list"
    for p in have:
        if "_lite." in p:
            assert (ROOT / p).is_file(), p


def test_store_modules_load_with_the_page():
    """Every build has the lite store (stage_store without NAM Full): its modules are fetched at page load (SOURCES),
    not with NAM Full's: the feed host (nam_afb.py, its source's state-block equates, the host bins and its debug twin's),
    the lite command module and core, the lite title and filter (the lite filter checks ir_filter.s's store equates,
    ir_filter.check_store_constants). AFB itself (nam_afb.bin, nam_afb_lite.bin) and the
    Full-only title (nam_title.bin) stay NAM Full's."""
    base, full = listed(), listed("FULL_SOURCES")
    m4 = "helix-floor/floor/m4/"
    store = {"helix-floor/floor/nam_afb.py", "helix-floor/floor/nam_title.py", m4 + "nam_afb.s", m4 + "ir_filter.s"} | \
        {m4 + n + x for n in ("nam_afb_host", "nam_afb_host_debug", "nam_store_cmd_lite", "nam_store_emmc_lite",
                              "nam_title_lite", "ir_filter_lite") for x in (".bin", ".json")}
    assert store <= base, sorted(store - base)
    assert {m4 + n + x for n in ("nam_afb", "nam_afb_lite", "nam_title") for x in (".bin", ".json")} <= full
    assert {p for p in (ROOT / "helix-floor/floor/m4").glob("nam_afb_host*")} == \
        {ROOT / p for p in store if "nam_afb_host" in p}


def test_look_a_parts_listed():
    """stage_look.py reads its prebuilt parts as m4/look_a.json lists them; each must be fetched, and match its MD5."""
    import hashlib
    import json
    have = listed()
    man = json.loads((ROOT / "helix-floor/floor/m4/look_a.json").read_text(encoding="utf-8"))
    entries = list(man["parts"].values()) + [man["reset"], man["m0"]] + list(man["boot"].values())
    assert "helix-floor/floor/m4/look_a.json" in have
    for e in entries:
        p = f"helix-floor/floor/m4/{e['file']}"
        assert p in have, f"{p} not in SOURCES"
        assert hashlib.md5((ROOT / p).read_bytes()).hexdigest() == e["md5"], p


def test_look_a_parts_not_stale():
    """The prebuilt parts were made from the sources as they are now (else: stage_look.py --prebuild)."""
    import json
    import sys
    sys.path.insert(0, str(ROOT / "helix-floor/floor"))
    import stage_look
    man = json.loads((ROOT / "helix-floor/floor/m4/look_a.json").read_text(encoding="utf-8"))
    assert man["sources"] == stage_look.sources_md5(), "Look A's sources changed: run stage_look.py --prebuild"


def page_mixes():
    """Every mix the page can build, in the worker's REFERENCE order (builder_references.py writes that table)."""
    s3 = ["", "S", "P", "M", "SP", "SM", "PM", "SPM"]
    mixes = s3 + [m + "N" for m in s3]
    mixes += [m + "L" for m in mixes if "M" in m]           # Look A needs the meter
    mixes += [m + "F" for m in mixes if "P" not in m]       # NAM Full already includes NAM Pedal and Lite blocks
    mixes += [m + "I" for m in mixes]                       # the filter: with every mix
    return mixes + [m + "V" for m in mixes if "M" in m]     # live look needs the meter too


def reference(name="REFERENCE"):
    return re.findall(r'"([SPMNLFIV]*)": "([0-9a-f]{32})"', WORKER.split(f"var {name} = {{")[1].split("};")[0])


def test_every_toggle_mix_has_a_reference():
    assert [m for m, _ in reference()] == page_mixes() and len(page_mixes()) == 120


def test_references_are_for_these_build_inputs():
    """REFERENCE was built from the files the worker fetches as they are now (issue #67: #66 changed every image and the
    table stayed, so every browser build said "not the same file"). CI has no stock firmware to rebuild with, so it
    checks the inputs' fingerprint instead."""
    import sys
    sys.path.insert(0, str(ROOT / "helix-floor/scripts"))
    import builder_references as br
    _, recorded = br.recorded()
    now = br.fingerprint()
    assert recorded == now, (f"the build inputs changed (INPUTS_SHA256 {recorded}, now {now}): regenerate the references "
                             "with python helix-floor/scripts/builder_references.py <stock Helix_Floor_v3.80.0 .hxf>")


def test_fingerprint_covers_what_the_worker_fetches():
    import sys
    sys.path.insert(0, str(ROOT / "helix-floor/scripts"))
    import builder_references as br
    fetched = all_listed() | {re.search(rf'var {n} = "([^"]+)"', WORKER).group(1) for n in ("NAMES_CSV", "SPLASH")}
    assert set(br.inputs()) == fetched
    assert set(re.findall(r'(?<!function )\bput\((\w+)', WORKER)) <= {"SOURCES", "FULL_SOURCES", "NAMES_CSV", "SPLASH"}
    assert br.mixes() == page_mixes() == [m for m, _ in reference()]


def test_page_toggles_match_the_worker():
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert re.findall(r'data-opt="(\w+)" checked', page) == ["splash", "pedal", "meter", "names"]
    assert re.findall(r'<input type="checkbox" data-opt="(\w+)"', page) == \
        ["splash", "pedal", "meter", "names", "look", "full", "filter", "live"]   # Look A, NAM Full, the filter, live look off
    assert [o for o, _ in js_letters()] == ["splash", "pedal", "meter", "names", "look", "full", "filter", "live"]
    # live look: the bridge port (with its reply lock) and per-block looks together, behind one toggle that needs the meter
    assert 'live: { NAM_BRIDGE_PORT: "1", NAM_BLOCK_LOOK: "1" }' in WORKER
    assert 'if (options.live && !options.meter) throw new Error(' in WORKER
    assert not re.search(r"NAM_BRIDGE_PORT|NAM_BLOCK_LOOK", WORKER.split("var BASE_ENV")[1].split("};")[0])
    # one toggle builds the NAM Pedal and the NAM Lite 16 / 14 blocks together (layer code laid out for the pedal kernel)
    assert 'pedal: { NAM_PEDAL: "1", NAM_LAYERS: "1" }' in WORKER
    assert "NAM_LAYERS" not in WORKER.split("var BASE_ENV")[1].split("};")[0]


def test_developer_file_is_handed_out():
    """stage_main writes <image>.live.json (the live tools' addresses); the page offers it beside the firmware, as
    build_floor2.py writes <out.hxf>.live.json, so a builder-page firmware works with helix-floor/floor/auto's tools."""
    assert '.live.json"' in WORKER and "live.hxf_md5 = out" in WORKER and "live: live ?" in WORKER
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert 'id="liveLink"' in page and 'id="devBox"' in page and '".live.json"' in page


def test_hidden_rows_stay_hidden():
    """The download row is hidden when a build differs from its reference; a display rule on .row must not show it."""
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert re.search(r"^\[hidden\] \{ display: none !important; \}", page, re.M)


def test_dma_abort_fix_stays_on():
    """NAM_PR1=0 builds the kernel without PR #1 (wait for DMA to be idle before clearing an aborted transfer)."""
    assert "NAM_PR1" not in WORKER


def test_tested_mixes_are_their_reference_build():
    """A mix marked as run on a Floor must be the exact file the page builds for it (its reference MD5)."""
    ref, tested = dict(reference()), dict(reference("TESTED"))
    assert all(ref.get(mix) == md5 for mix, md5 in tested.items()), tested


# ---- the worker's tables, read from its source (the way build_floor2.py --mix must read them: test_full_mix_env)

def js_object(name):
    """A flat `var NAME = { KEY: "value", ... };` table."""
    return dict(re.findall(r'(\w+): "([^"]*)"', re.search(r"var " + name + r" = \{(.*?)\n\};", WORKER, re.S)[1]))


def js_toggles():
    """TOGGLE_ENV: option -> its variables."""
    body = re.search(r"var TOGGLE_ENV = \{(.*?)\n\};", WORKER, re.S)[1]
    return {o: dict(re.findall(r'(\w+): "([^"]*)"', v)) for o, v in re.findall(r"(\w+): \{([^}]*)\}", body)}


def js_letters():
    """mixOf: [(option, letter)] in the mix's letter order."""
    return re.findall(r'o\.(\w+) \? "(\w)"', re.search(r"function mixOf\(o\) \{(.*?)\n\}", WORKER, re.S)[1])


def options(mix):
    return {o: letter in mix for o, letter in js_letters()}


def worker_env(mix):
    """The environment the worker sets for a mix, from its tables: BASE_ENV, less FULL_DROPS with NAM Full, plus each
    option's TOGGLE_ENV."""
    env = js_object("BASE_ENV")
    if "F" in mix:
        for k in re.findall(r'"(\w+)"', re.search(r"var FULL_DROPS = \[(.*?)\];", WORKER, re.S)[1]):
            del env[k]
    toggles = js_toggles()
    for o, letter in js_letters():
        if letter in mix:
            env.update(toggles.get(o, {}))
    return env


def build_floor2():
    sys.path.insert(0, str(ROOT / "helix-floor/floor"))
    import build_floor2 as b
    return b


NAMES_CSV = re.search(r'var NAMES_CSV = "([^"]+)"', WORKER)[1]
SPLASH = re.search(r'var SPLASH = "([^"]+)"', WORKER)[1]
CLI_ONLY = ("NAM_DSP_OPT", "NAM_SPLASH")   # the worker's own stages (the faster DSP code, the boot screen) for a mix
                                           # without F; build_floor2.py --mix runs them from these variables


STORE_PROFILE = ("NAM_STORE_LITE", "NAM_STORE_TITLE", "NAM_LITE_POOL", "NAM_RELEASE")   # the lite store's release


def test_full_mix_env():
    """For every mix, build_floor2.py --mix sets the worker's environment (parsed from both): BASE_ENV, the four base
    settings NAM Full replaces and the lite store's profile dropped with NAM Full, each option's variables. Every mix has
    the model tables in SDRAM and the captures store (BASE_ENV); a mix without NAM Full has the lite store's release
    profile too (build_floor2.store_mix_env: the Lite kinds, the store's title, the Lite kernels on the pool), so its
    NAM A2 Lite, Pedal and Lite 16 / 14 blocks play from the store. The CLI adds only the variables of the worker's own
    stages, and names the same files."""
    b = build_floor2()
    assert b.page_mixes() == page_mixes()
    for mix in page_mixes():
        cli, w = b.mix_env(mix), worker_env(mix)
        assert cli["NAM_DSP_OPT"] == "1", mix        # every mix has the faster DSP code, NAM Full too
        assert ("NAM_SPLASH" in cli) == ("S" in mix), mix
        if "S" in mix:
            assert Path(cli["NAM_SPLASH"]).samefile(ROOT / SPLASH)
        assert ("NAM_NAMES" in cli) == ("NAM_NAMES" in w) == ("N" in mix), mix
        assert ("NAM_IR_FILTER" in cli) == ("NAM_IR_FILTER" in w) == ("I" in mix), mix
        if "N" in mix:                           # the worker copies the CSV to /work/names.csv
            assert Path(cli["NAM_NAMES"]).samefile(ROOT / NAMES_CSV) and w["NAM_NAMES"] == "/work/names.csv"
        drop = set(CLI_ONLY) | {"NAM_NAMES"}
        assert {k: v for k, v in cli.items() if k not in drop} == {k: v for k, v in w.items() if k not in drop}, mix
        assert w["NAM_TABLES_SDRAM"] == w["NAM_STORE_CMD"] == w["NAM_STORE_EMMC"] == "1", mix
        assert "NAM_STORE_DEBUG" not in w and "NAM_AFB" not in w, mix
        if "F" in mix:
            assert w["NAM_TABLES_SDRAM"] == "1" and not {"NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_DSP_COST",
                                                         "NAM_PEDAL", "NAM_LAYERS"} & set(w), (mix, w)
            assert not set(STORE_PROFILE) & set(w), (mix, w)      # (NAM Full: --full's own profile)
        else:
            assert {k: w.get(k) for k in STORE_PROFILE} == dict.fromkeys(STORE_PROFILE, "1") == \
                b.store_mix_env({}), (mix, w)


def test_full_mix_is_the_store_mix():
    """STORE_MIX is the one definition of the Full-only mix: the page's mix with the new screens, names, meter, NAM Full and the
    IR/NAM filter (MNLFI) is that mix less the settings only the page's builds carry; without the filter (MNLF) it is
    the Full-only mix less NAM_IR_FILTER."""
    b = build_floor2()
    assert set(b.STORE_MIX) - set(b.mix_env("MNLF")) == {"NAM_IR_FILTER"}
    assert set(b.STORE_MIX) - set(b.mix_env("MNLFI")) == set()
    mix_store = b.store_env()
    for mix in page_mixes():
        for k, v in b.mix_env(mix).items():
            if k in mix_store and k != "NAM_NAMES":
                assert v == mix_store[k], (mix, k)
    page_only = {"NAM_KERNEL", "NAM_MAX_BLOCKS", "NAM_DIAG", "NAM_TABLES_SDRAM", "NAM_STORE_CMD", "NAM_STORE_EMMC"}
    assert ({k: v for k, v in b.mix_env("MNLFI").items() if k not in page_only} == mix_store)
    assert ({k: v for k, v in b.mix_env("MNLF").items() if k not in page_only}
            == {k: v for k, v in mix_store.items() if k != "NAM_IR_FILTER"})
    w = worker_env("MNLFI")                           # the worker's own table: the same, less its own stages' variables
    assert {k: v for k, v in w.items() if k not in page_only | {"NAM_NAMES"}} ==         {k: v for k, v in mix_store.items() if k not in {"NAM_DSP_OPT", "NAM_NAMES"}}


def test_every_mix_has_the_powercab_volume():
    """The Powercab volume (NAM_PC_VOLUME=1) is in every build, with no box and no letter of its own: the worker's
    BASE_ENV and build_floor2.py --mix both set it for every mix, and it does nothing until a cab's source is set on the
    Floor (Global Settings > Unbound > Powercab; default Off)."""
    b = build_floor2()
    for mix in page_mixes():
        assert b.mix_env(mix)["NAM_PC_VOLUME"] == worker_env(mix)["NAM_PC_VOLUME"] == "1", mix
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert "pcvol" not in page and "Powercab" not in page and "pcvol" not in WORKER.split("var TOGGLE_ENV")[1].split("};\n")[0]
    assert {"helix-floor/floor/powercab_vol.py", "helix-floor/floor/m4/powercab_vol.bin",
            "helix-floor/floor/m4/powercab_vol.json"} <= listed()
    assert not any("pcvol" in k or "Powercab" in k for k in re.findall(r"(\w+): ", WORKER.split("var TOGGLE_ENV")[1].split("};\n")[0]))


FULL_HAS_PEDAL = "NAM Full already includes NAM Pedal and Lite blocks: switch NAM Pedal and Lite blocks off."


def test_full_refuses_pedal():
    """NAM Full with NAM Pedal and Lite blocks: NAM Full already includes those blocks (fn1_arm_facts.FN_ALL_BLOCKS), so
    the worker refuses the pair before any work, with FULL_HAS_PEDAL (the page unticks the other box,
    test_page_full_unticks_pedal; this is the backstop), and so does build_floor2.py --mix, with the same text."""
    body = re.search(r"async function build\(stock, options\) \{\r?\n(.*?)\n\}", WORKER, re.S)[1]
    first = body.splitlines()[0].strip()
    m = re.fullmatch(r'if \(options\.full && options\.pedal\) throw new Error\("([^"]+)"\);', first)
    assert m and m[1] == FULL_HAS_PEDAL, first
    b = build_floor2()
    for mix in ("PF", "SPMNF", "FP"):
        with pytest.raises(SystemExit, match="^" + re.escape(FULL_HAS_PEDAL) + "$"):
            b.mix_check(mix)
    with pytest.raises(SystemExit, match="meter"):
        b.mix_check("LF")
    for mix in ("V", "SNFIV", "FV"):                      # live look needs the meter too, as the page and the worker say
        with pytest.raises(SystemExit, match="^Live look needs the DSP meter and Focus View: switch it on too.$"):
            b.mix_check(mix)
    # (every live look mix fits beside the store, NAM Full's included: test_live_look_fits_with_the_store)
    for mix in ("MV", "PMNLIV", "SPMNLIV", "MNLFIV", "SMNLFIV", "VILNPM"):
        assert b.mix_check(mix) == "".join(c for c in b.MIX_LETTERS if c in mix)
    # (all fit: the info module, the IR filter and the settings module are in the tables' hole, test_pmnli_fits)
    for mix in ("PMLI", "SPMLI", "PMNL", "PMNI", "MNLI", "SMNLI", "PMNLI", "SPMNLI", "ILNPM"):
        assert b.mix_check(mix) == "".join(c for c in b.MIX_LETTERS if c in mix)
    assert b.mix_check("MLI") == "MLI" and b.mix_check("PMI") == "PMI" and b.mix_check("PML") == "PML"
    assert b.mix_check("FNMS") == "SMNF" and b.mix_check("") == ""


def test_page_full_unticks_pedal():
    """Ticking NAM Full unticks NAM Pedal and Lite blocks (NAM Full already includes them), and the other way round (as
    Look A ticks the meter)."""
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert 'fullOpt.addEventListener("change", function () { if (fullOpt.checked) pedalOpt.checked = false; });' in page
    assert 'pedalOpt.addEventListener("change", function () { if (pedalOpt.checked) fullOpt.checked = false; });' in page


def test_page_says_full_includes_the_other_blocks():
    """The NAM Full option says it includes the NAM Pedal, NAM Lite 16 and NAM Lite 14 blocks, and that beside it on path
    1 one NAM A2 Lite, NAM Lite 16 or NAM Lite 14 block can sit and a NAM Pedal block can't be added (PRE's rules:
    fullnam_cost.PRE_LAYERS_BESIDE_FULL, PRE_DOC_FN6A's X); that a preset load can still put a NAM Pedal there, which
    then plays as a Lite (fn6a_island's note N5), and that NAM Full can't be added on path 1, or chosen for a block
    there, until it is deleted (PRE's row F: no Full as the new block while DSP 0 holds an X); the filter option names
    the Pedal's kind. No text says NAM Full can't be combined with them."""
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    full = re.search(r'data-opt="full">.*?</label>', page).group(0)
    assert "includes the NAM Pedal, NAM Lite 16 and NAM Lite 14 blocks" in full, full
    assert "One NAM A2 Lite, NAM Lite 16 or NAM Lite 14 block can sit beside it on path 1; a NAM Pedal block can't be " \
        "added there" in full, full
    assert "A preset can still load a NAM Pedal beside it: it then plays as a Lite block" in full, full
    assert "NAM Full can't be added on path 1, or chosen for a block there, until that NAM Pedal is deleted" in full, full
    assert "never a NAM Pedal" not in page
    assert "not a NAM Pedal, NAM Lite 16 or NAM Lite 14 block" not in page
    assert "already includes NAM Pedal and Lite blocks" in full and "can't be combined" not in full, full
    assert "One NAM (Lite) block" not in page
    filt = re.search(r'data-opt="filter">.*?</label>', page).group(0)
    assert "each NAM block, Lite, Pedal or Full," in filt, filt


def test_page_has_no_look_pedal_names_filter_clash():
    """Look A, NAM Pedal and Lite blocks, real-gear names and the IR/NAM filter build together (test_pmnli_fits): no
    clash notice on the page, Build is not held off for them, and the worker refuses nothing but P with F, and L or V
    without M. ready() is last among the toggles' listeners (after the boxes that untick others)."""
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert "clashNote" not in page and "function clash()" not in page and "can't be built" not in page
    assert "function ready() { buildBtn.disabled = busy || !stock.files.length || !agree.checked;" in page
    assert page.index('toggles.forEach(function (t) { t.addEventListener("change", ready); })') > \
        page.index('pedalOpt.addEventListener("change"')
    assert "options.filter" not in WORKER and "too many" not in WORKER


@pytest.mark.slow
@pytest.mark.firmware
def test_pmnli_fits(tmp_path):
    """Everything with Look A (P, M, N, L and I) builds: the info
    module, the IR filter and the settings module are in the tables' hole (stage_store), so segment 1 ends with the
    screen mirror at 0x1008cb68, 408 bytes below Look A's header at 0x1008cd00, and Look A is added."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    F = ROOT / "helix-floor/floor"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "LOOK_", "FN6"))}
    env.update(PYTHONUTF8="1", NAM_STAGE_DIR=str(tmp_path / "stage"))
    out = tmp_path / "x.hxf"
    r = subprocess.run([sys.executable, str(F / "build_floor2.py"), stock, "--mix", "PMNLI", "-o", str(out)],
                       capture_output=True, text=True, timeout=900, cwd=F, env=env)
    assert r.returncode == 0 and out.is_file(), (r.returncode, r.stderr[-600:])
    assert "screen mirror: 1572 B at 0x1008c544" in r.stdout and "stage_look.py" in r.stdout, r.stdout[-2000:]
    assert "unbound info appended" not in r.stdout and "IR filter appended" not in r.stdout


@pytest.mark.slow
@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["PMNLIV", "MNLFIV"])
def test_live_look_fits_with_the_store(tmp_path, mix):
    """Live look (V) beside the captures store and every NAM type, in the fullest mixes: without NAM Full (PMNLIV: the
    store's modules, the info module, the IR filter and the settings module in the tables' hole) and with it (MNLFIV).
    The block-look module goes in the seg0 cave (608 bytes left after it), the bridge port in the Entry 2 copy clear of
    the tables, the identify table says "blk", and Look A is added: nothing is dropped to make room."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    F = ROOT / "helix-floor/floor"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "LOOK_", "FN6"))}
    env.update(PYTHONUTF8="1", NAM_STAGE_DIR=str(tmp_path / "stage"))
    out = tmp_path / "x.hxf"
    r = subprocess.run([sys.executable, str(F / "build_floor2.py"), stock, "--mix", mix, "-o", str(out)],
                       capture_output=True, text=True, timeout=1800, cwd=F, env=env)
    log = r.stdout + (out.with_name(out.name + ".log").read_text(encoding="utf-8") if "F" in mix else "")
    assert r.returncode == 0 and out.is_file(), (r.returncode, r.stdout[-1500:], r.stderr[-600:])
    assert "block looks: 344 B at 0x1001fc48 (seg0 cave)" in log and "cave 0x10011870..0x1001fda0, 608 bytes left" in log
    assert "bridge port: 632 B at 0x28078000" in log
    last = re.search(r"\(12,2\) (0x[0-9a-f]+) \(SDRAM, the Entry 2 copy\)", log)      # the tables' last list: far below
    assert last and int(last[1], 16) < 0x28010000, last                               # the bridge port's region
    table = re.search(r"0x4f table \((\d+) B[^)]*\) ([0-9a-f]+)", log)
    assert table and "a3626c6b" in table[2] and int(table[1]) <= 256, table and table[0][:80]     # "blk" in feat
    assert "stage_look.py" in log and REFERENCE_OF(mix) == hashlib.md5(out.read_bytes()).hexdigest()


def REFERENCE_OF(mix):
    return dict(reference())[mix]


@pytest.mark.slow
@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["M", "SPMNLI", "MNLFI", "MNLFIV"])
def test_powercab_volume_fits_with_the_store(tmp_path, mix):
    """The Powercab volume module beside the captures store and every NAM type, in the fullest mixes of both layouts
    (the lite store: SPMNLI and the meter-only M; NAM Full: MNLFI, and MNLFIV with live look): the module is in the
    settings module's room in the tables' hole, right behind the settings module and below the info module, so nothing
    goes after segment 1 and no NAM type is dropped to make room. In the final image (after NAM Full's steps, Look A, the
    DSP rewrites) the module's stock bytes are as it wants at every address it calls or reads, and the app callback
    literal points at the module."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    F = ROOT / "helix-floor/floor"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "LOOK_", "FN6"))}
    env.update(PYTHONUTF8="1", NAM_STAGE_DIR=str(tmp_path / "stage"))
    out = tmp_path / "x.hxf"
    r = subprocess.run([sys.executable, str(F / "build_floor2.py"), stock, "--mix", mix, "-o", str(out)],
                       capture_output=True, text=True, timeout=1800, cwd=F, env=env)
    log = r.stdout + (out.with_name(out.name + ".log").read_text(encoding="utf-8") if "F" in mix else "")
    assert r.returncode == 0 and out.is_file(), (r.returncode, r.stdout[-1500:], r.stderr[-600:])
    assert REFERENCE_OF(mix) == hashlib.md5(out.read_bytes()).hexdigest()
    live = json.loads(out.with_name(out.name + ".live.json").read_text(encoding="utf-8"))
    pv, settings_at = int(live["pcvol"], 16), int(live["settings"], 16)
    sys.path.insert(0, str(F))
    import powercab_vol  # noqa: E402
    import stage_main  # noqa: E402
    import stage_store  # noqa: E402
    code, syms = powercab_vol.load()
    info = re.search(r"info module (0x[0-9a-f]+) \(" if "F" in mix else r"info (0x[0-9a-f]+)\.\.", log)
    assert f"Powercab volume: {len(code)} B at {pv:#x}" in log and "module appended after segment 1" not in log
    # in the hole: the module right behind the settings module (word aligned), below the info module
    sb = stage_main.pa.get_entry_swapped(stage_main.pa.load_l6ia_from_any(str(out))[0], 0)
    im = stage_main.Image(sb)
    assert stage_store.hole_start() <= settings_at < pv < pv + len(code) <= int(info[1], 16) and pv % 4 == 0, (settings_at, pv, info)
    assert im.rd(pv, 8) == code[:8] and im.rd(pv + syms["pv_cb"], 4) == code[syms["pv_cb"]:][:4]
    assert im.rd(powercab_vol.CB_LITERAL, 4) == ((pv + syms["pv_cb"]) | 1).to_bytes(4, "little")
    for va, want, what in powercab_vol.STOCK:                 # every other address the module calls or reads is stock
        if va != powercab_vol.CB_LITERAL:
            assert im.rd(va, len(want) // 2).hex() == want, f"{va:#x}: {what}"


def test_page_frees_the_full_worker():
    """After a NAM Full build (done or failed) the page ends its worker, so the build's Python heap (about 1.1 GB) is
    freed; the next build starts a new one."""
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    assert "function free() { if (full) { worker.terminate(); worker = null; } }" in page
    assert page.count("free(); busy = false; ready();") == 2


def test_firmware_map_has_the_reference_table():
    """docs/firmware_map.json's builder_mixes (FIRMWARE_MAP.md's builder-mixes table) is the worker's REFERENCE table,
    in its order, with TESTED's marks."""
    m = json.loads((ROOT / "helix-floor/docs/firmware_map.json").read_text(encoding="utf-8"))
    tested = dict(reference("TESTED"))
    assert [(x["mix"], x["reference_md5"], x["tested_mark"]) for x in m["builder_mixes"]] ==         [(mix, md5, tested.get(mix) == md5) for mix, md5 in reference()]


def test_full_sources_apart():
    """FULL_SOURCES are not in SOURCES, and a build without NAM Full needs none of them: the import closure of
    SOURCES (top-level imports) stays in SOURCES; a SOURCES module imports a FULL_SOURCES module only inside a function
    that runs with NAM Full alone (LAZY; stage_main loads stage_full, stage_model / stage_kernel NAM_KERNEL's module, by
    importlib)."""
    base, full = listed(), listed("FULL_SOURCES")
    assert not base & full and full
    LAZY = {("helix-floor/floor/stage_model.py", "fn6a_island"),       # fn6a_model_checks: NAM_FN6A=1 only
            ("helix-floor/floor/stage_model.py", "fn1_arm_facts"),
            ("helix-floor/floor/stage_kernel.py", "fn6c_tone"),       # fn6c_line: NAM_FN6C=1 only
            ("helix-floor/floor/nam_afb.py", "nam_full_raw"),         # AFB's tables (NAM Full); the feed host
            ("helix-floor/floor/nam_afb.py", "nam_full_floor"),       # (build_host) uses none of them
            ("helix-floor/floor/nam_afb.py", "fn1_layout")}
    lazy = set()
    for p in [p for p in base if p.endswith(".py")]:
        text = (ROOT / p).read_text(encoding="utf-8")
        for indent, imp, frm in re.findall(r"^([ \t]*)(?:import (\w+)|from (\w+) import)", text, re.M):
            name = imp or frm
            path = local_module(name)
            if path in full:
                assert indent, f"{p} imports {name} (FULL_SOURCES) at module level"
                lazy.add((p, name))
            elif path and name not in NOT_IN_BROWSER and not indent:
                assert path in base, f"{p} imports {name}: not in SOURCES"
    assert lazy == LAZY, lazy


# ---- the worker itself, run by node against a stand-in Pyodide (tests/floor_worker_fake.js)

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed: the worker's own JS (the "
                                "lazy FULL_SOURCES, each mix's environment and scripts, the progress count) is NOT tested")


def fake(mixes):
    r = subprocess.run(["node", str(ROOT / "tests/floor_worker_fake.js"), str(ROOT / "floor-web/floor-worker.js"),
                        json.dumps([options(m) for m in mixes])], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_full_sources_fetched_only_for_full():
    """A build without NAM Full (the first one: the page load) fetches SOURCES and none of FULL_SOURCES; the first NAM
    Full build fetches FULL_SOURCES, and later builds never fetch them again."""
    base, full = {"../" + p for p in listed()}, {"../" + p for p in listed("FULL_SOURCES")}
    r = fake(["SPMN", "", "SMNF", "F", "SPMNL"])
    assert all("error" not in b["result"] for b in r), [b["result"] for b in r]
    assert base <= set(r[0]["fetched"]) and not full & set(r[0]["fetched"] + r[1]["fetched"])
    assert full <= set(r[2]["fetched"]) and len(r[2]["fetched"]) == len(set(r[2]["fetched"]))
    assert not full & set(r[3]["fetched"] + r[4]["fetched"])


@needs_node
def test_worker_runs_each_mix():
    """Every mix in one worker: the environment it sets is worker_env (its tables); a mix without F runs the stage
    sequence; a NAM Full mix runs build_floor2.py --mix <mix> (no worker stage: the CLI's own sequence, so it builds
    the REFERENCE file, faster DSP code included); the progress count is exact; nothing is left in /work."""
    F = "helix-floor/floor/"
    mixes = page_mixes()
    for mix, b in zip(mixes, fake(mixes)):
        assert b["result"].get("mix") == mix and b["result"]["reference"] != "none", (mix, b["result"])
        assert b["result"]["live"], mix
        steps = [s for s, _ in b["progress"]]
        assert steps == list(range(1, len(steps) + 1)) and {n for _, n in b["progress"]} == {len(steps)}, b["progress"]
        env = dict(b["env"])
        if "F" in mix:
            assert env.pop("NAM_STAGE_DIR") == "/work/fn"
            assert b["runs"] == [[F + "build_floor2.py", "/work/stock.hxf", "--mix", mix, "-o", "/work/fn/out.hxf"]]
            assert len(steps) == 2
        else:
            names = [Path(a[0]).name for a in b["runs"]]
            assert names == ["hxf.py", "stage_slots2.py", "stage_model.py", "stage_kernel.py", "stage_main.py",
                             "l6ia_verify.py", "stage_dsp_opt.py"] + ["stage_splash.py"] * ("S" in mix) + \
                ["stage_look.py"] * ("L" in mix) + ["floor_hxf.py"], (mix, names)
            assert len(steps) == 8 + ("S" in mix) + ("L" in mix)
        assert env == worker_env(mix), mix
        assert set(b["left"]) <= {"/work/names.csv"}, (mix, b["left"])
    bad = fake(["SPMNF", "LF"])
    assert "NAM Pedal" in bad[0]["result"]["error"] and bad[0]["runs"] == [] and bad[0]["fetched"] == []
    assert "meter" in bad[1]["result"]["error"] and bad[1]["runs"] == []


# ---- firmware: the REFERENCE files, built from the browser's file set as the worker builds them

_DRIVER_BUILDS = r'''
import hashlib, json, os, re, sys
top, stock, plan = os.path.abspath(sys.argv[1]), sys.argv[2], json.loads(sys.argv[3])
src = open(sys.argv[4], encoding="utf-8").read()
body = re.search(r"var DRIVER = \[\r?\n(.*?)\r?\n\]\.join", src, re.S)[1]
driver = "\n".join(json.loads(x.strip().rstrip(",")) for x in body.splitlines())
g = {"__name__": "driver"}
exec(driver.replace("'/repo/'", repr(top + os.sep)).replace("'/repo'", repr(top)), g)
F, res = "helix-floor/floor/", {}
for item in plan:                                    # floor-worker.js build(), Python side
    mix, w, env = item["mix"], item["work"], item["env"]
    os.makedirs(w)
    g["setenv"](env)
    out = os.path.join(w, "out.hxf")
    if "F" in mix:
        g["run"]([F + "build_floor2.py", stock, "--mix", mix, "-o", out])
    else:
        cur, k = os.path.join(w, "s0.l6ia"), 0
        g["run"](["tools/hxf.py", "unpack", stock, cur])
        steps = [[s] for s in ("stage_slots2.py", "stage_model.py", "stage_kernel.py", "stage_main.py")] + ["verify",
                 ["stage_dsp_opt.py", F + "dsp_opt_floor.json"]] + [["stage_splash.py", F + "splash/unbound_boot.png"]] * ("S" in mix)
        for step in steps:
            if step == "verify":
                live = cur + ".live.json"
                assert "ALL OK" in g["run"](["tools/l6ia_verify.py", cur])
                continue
            k += 1
            nxt = os.path.join(w, f"s{k}.l6ia")
            g["run"]([F + step[0], cur, nxt, *step[1:]])
            cur = nxt
        if "L" in mix:
            k += 1
            nxt = os.path.join(w, f"s{k}.l6ia")
            g["run"]([F + "stage_look.py", "--l6ia", cur, nxt, "--live", live])
            cur = nxt
        g["run"]([F + "floor_hxf.py", "pack", cur, out, "--donor", stock])
    res[mix] = hashlib.md5(open(out, "rb").read()).hexdigest()
print("MD5S " + json.dumps(res))
'''


def browser_builds(tmp_path, mixes, full):
    """Build mixes as the worker does (its DRIVER, one process, capstone None) in a tree holding only the files the
    browser fetches: SOURCES (+ FULL_SOURCES when full), the boot picture and the names. -> {mix: md5}."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    tree = tmp_path / "repo"
    for p in (all_listed() if full else listed()) | {SPLASH, NAMES_CSV}:
        (tree / p).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / p, tree / p)
    plan = []
    for mix in mixes:
        env = worker_env(mix)
        if "N" in mix:
            env["NAM_NAMES"] = str(ROOT / NAMES_CSV)         # (the worker's /work/names.csv: a copy of it)
        if "F" in mix:
            env["NAM_STAGE_DIR"] = str(tmp_path / f"stages_{mix}")
        plan.append(dict(mix=mix, env=env, work=str(tmp_path / f"w_{mix or 'none'}")))
    r = subprocess.run([sys.executable, "-c", _DRIVER_BUILDS, str(tree), stock, json.dumps(plan),
                        str(ROOT / "floor-web/floor-worker.js")], capture_output=True, text=True, timeout=3600,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "LOOK_", "FN6"))},
                            "PYTHONUTF8": "1"})
    line = [x for x in r.stdout.splitlines() if x.startswith("MD5S ")]
    assert r.returncode == 0 and line, f"{r.stdout[-3000:]}\n{r.stderr[-3000:]}"
    return json.loads(line[-1][5:])


@pytest.mark.slow
@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["F", "MF", "SMNF", "SMNLF", "SMNLFI"])
def test_full_reference_mixes(tmp_path, mix):
    """NAM Full mixes (alone, with the meter, the widest without Look A, with Look A) as the worker builds them from
    the files it fetches == their REFERENCE MD5s (build_floor2.py --mix all prints that table). One test per mix (the
    five builds, each in its own folder): pytest -n runs them side by side."""
    ref = dict(reference())
    got = browser_builds(tmp_path, [mix], full=True)
    assert got == {m: ref[m] for m in got} == {mix: ref[mix]}, got


@pytest.mark.slow
@pytest.mark.firmware
def test_page_store_mix_is_the_lite_release(tmp_path):
    """The page's NAM Full build with the new screens, names, meter and the IR/NAM filter (MNLFI), built as the worker
    builds it (its environment and its fetched files only: the lite store's modules among them), is the release with Look
    A byte for byte: the lite release, test_fn_release's LITE_RELEASE_MD5 (that build: build_floor2.STORE_MIX,
    --full, stage_look.py; the Full-only fallback, NAM_FN_FULL_ONLY, is not a page build), which is also its REFERENCE MD5. Without
    the filter (MNLF) the page's file is another one."""
    pinned = re.search(r'^LITE_RELEASE_MD5 = "([0-9a-f]{32})"', (ROOT / "helix-floor/floor/test_fn_release.py").read_text(
        encoding="utf-8"), re.M)[1]
    ref = dict(reference())
    assert ref["MNLFI"] == pinned != ref["MNLF"]
    got = browser_builds(tmp_path, ["MNLFI"], full=True)
    assert got == {"MNLFI": pinned}, (got, pinned)


@pytest.mark.slow
@pytest.mark.firmware
def test_reference_without_full_sources(tmp_path):
    """Mixes without NAM Full build their REFERENCE file from SOURCES alone (no FULL_SOURCES in the tree): the lite store
    with the Lite-only blocks and with NAM Pedal and the Lite blocks, the meter's pinned place (M, PM), Look A, the
    filter."""
    ref = dict(reference())
    got = browser_builds(tmp_path, ["", "P", "MLI", "PMNLI", "SPMNLI", "SPMNL", "SPMNI", "SPMLI"], full=False)
    assert got == {m: ref[m] for m in got}, got


PC_BUILD = ('This page has no IR-slot option: a build that plays captures from User IR slots is made on a PC, see '
            '<a href="https://github.com/Suddl3/hx-unbound-floor/blob/main/helix-floor/README.md#build">Build</a>.')


def test_page_says_every_build_plays_from_the_store():
    """Every mix has the lite store (stage_store, or NAM Full's): its NAM A2 Lite, NAM Pedal and NAM Lite 16 / 14 blocks
    play only captures in the Floor's NAM store, never User IR slots, and the page has no IR-slot option. It says so
    beside the options (the store note): captures go on with HX Edit Unbound's NAM store support (Put on Floor); a Floor
    coming from a build that plays from User IR slots moves its Lite captures with the editor's Lite migration first
    (until then those blocks are silent), keeping the IR-slot copies; an IR-slot build is made on a PC (a link to the
    README's Build section, whose heading the anchor names). The options, the converter (its .wav files are for a PC
    build without the NAM store) and the printed slot list say the same. The editor by its feature, with no version
    number."""
    page = (ROOT / "floor-web/index.html").read_text(encoding="utf-8")
    note = re.search(r'<div class="warn" id="storeNote">.*?</div>', page, re.S).group(0)
    assert page.index('id="storeNote"') < page.index('<div class="opts noprint">'), "the note before the options"
    for words in ("Every build", "NAM store", "NAM A2 Lite", "NAM Pedal", "NAM Lite 16 / 14", "not from User IR slots",
                  "Put on Floor", "Lite migration", "silent", "Keep the IR-slot copies", "no IR-slot option"):
        assert words in note, (words, note)
    assert note.endswith(PC_BUILD + "</div>"), note[-300:]
    readme = (ROOT / "helix-floor/README.md").read_text(encoding="utf-8")
    assert "\n## Build\n" in readme, "the link's #build anchor is the README's Build heading"
    pedal = re.search(r'data-opt="pedal" checked>.*?</label>', page).group(0)
    assert "NAM store" in pedal, pedal
    full = re.search(r'data-opt="full">.*?</label>', page).group(0)
    assert "NAM store" in full and "Put on Floor" in full and "User IR" not in full, full
    filt = re.search(r'data-opt="filter">.*?</label>', page).group(0)
    assert "NAM store" in filt and "NAM Full" not in filt, filt
    conv = page.split('<section id="s2">', 1)[1].split("</section>", 1)[0]
    assert "(a PC build without the NAM store)" in conv and "Put on Floor" in conv and "NAM store" in conv, conv[:600]
    assert "Without NAM Full" not in page and "builds without NAM Full" not in page
    assert "<h2>NAM captures by User IR slot (for a PC build without the NAM store)</h2>" in page
    assert not re.search(r"upstream's builder|port's builder|savedadodo\.github\.io", page), "no hosted IR-slot builder"
    assert not re.search(r"HX Edit Unbound v?\d|wip/|unbound-lite", page), "the editor by feature only"
