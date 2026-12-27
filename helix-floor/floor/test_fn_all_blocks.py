"""NAM Full with every NAM block (fn1_arm_facts.FN_ALL_BLOCKS), the ARM side: stage_main and stage_full's steps on a
six-model image, with the switch on in this process and in the stages it runs. No DSP image step is run (the six
models' DSP side is another step's), so the input of stage_main is stage_model's output.

- the stages: the stock image's first stages (hxf unpack, stage_slots2), then stage_model and stage_main under --full's
  release settings (build_floor2.FN6C_ENV and its kernel's), each in a child that sets the switch before its imports;
- stage_main: Table 1 rows for the six ids at their costs, the 0x4f table's six blocks, PRE built with NAM Pedal's and
  the NAM Lite n blocks' symbols (132 B more than the three-model PRE), the log's Lite kind line;
- fn_arm_checks.fn6a_arm_checks on that output: the six rows, names, lists, the guard, PRE byte for byte
  (fullnam_cost.check_fn6a with fullnam_cost.pre_kind's arguments, and refused with any other), FN's seg0 block in
  the tables' hole. With the switch off the same image is refused: by fn6a_arm_checks at the browser lists' items, and
  by part R at PRE's bytes ("not FN6a's PRE for these symbols");
- part R and the lock (fullnam_route / fullnam_lock.apply_l6ia), then stage_full.fn6c_apply_e0 and fn6c_verify_e0
  (the Full table for AFB is the release image's: fn_release_image) and fn6c_checks.entry0_part: each rebuilds PRE
  from the image's six symbols and finds it;
- the tables' hole: it ends at the three-model place (stage_full.HOLE_END), the info module's room is sized from the
  six blocks (24 B more), the FN6c 0x4f table fits its slot, and what is left of the hole is the three-model figure
  less PRE's growth and the info room's; the release image (six models) records the same figures;
- the same with NAM_IR_FILTER=1 (the lite filter and the settings module in the hole);
- the filter's blocks: stage_main.filter_pids beside NAM Full, the NAM A2 Lite only; stage_full.filter_ktab (the lite
  filter's), off the NAM A2 Lite and the Full, on also the NAM Pedal and the NAM Lite n blocks;
- the profiles: the switch in force is fn1_arm_facts.fn_all_blocks(), the constant in a NAM Full build (NAM_FULL=1) of
  a lite profile only. In the fallback profile without the lite store (NAM_FN_FULL_ONLY=1; its stages see no
  NAM_LITE_POOL) stage_model's and stage_main's outputs and the Entry 0 after part R, the lock and the FN6c step are
  byte for byte the same with the constant True as with it False; stage_main refuses every NAM block without the lite
  store (NAM_STORE_LITE).
Needs HX_FLOOR_HXF (the stock .hxf; the release image is built from it or HX_FN_IMAGE names it); skips without.
usage: python test_fn_all_blocks.py [-k name]   (run directly, as the other FN tests)"""
import atexit
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_floor2 as B  # noqa: E402  (its env dicts only; main() is never called)

# --full's settings in the release profile, before anything imports fullnam_cost / stage_main / stage_full
for _k in [k for k in os.environ if k.startswith(("NAM_", "FN6"))]:
    del os.environ[_k]
STAGE_ENV = dict({**B.FN6C_ENV, **B.FN6C_KERNEL_ENV}, NAM_SCREEN_MIRROR="1", NAM_DIAG="1", NAM_KERNEL=B.FN3_KERNEL,
                 NAM_MAX_BLOCKS="16", NAM_MAX_STEADY="60000")
os.environ.update(STAGE_ENV)
# the fallback profile's stages (fn_profile: no lite store): the same without the profile's lite variables. A stage
# does not need NAM_FN_FULL_ONLY itself to be the fallback's
FULL_ONLY_ENV = dict({**B.full_build_env({"NAM_FN_FULL_ONLY": "1"}), **B.FN6C_KERNEL_ENV},
               **{k: STAGE_ENV[k] for k in ("NAM_SCREEN_MIRROR", "NAM_DIAG", "NAM_KERNEL", "NAM_MAX_BLOCKS",
                                            "NAM_MAX_STEADY")})

import fn1_arm_facts as F  # noqa: E402
F.FN_ALL_BLOCKS = True                           # this process: every step below reads it when called
from upstream import TOOLS  # noqa: E402
import fullnam_cost as C  # noqa: E402
import stage_main as sm  # noqa: E402
import stage_full as sf  # noqa: E402
import fn_arm_checks  # noqa: E402
import fn6c_checks  # noqa: E402
import fullnam_route  # noqa: E402
import fullnam_lock  # noqa: E402
import unbound_info  # noqa: E402

PY = sys.executable
SIX = [(380, 3250), (383, 100), (517, 7500), (768, 750), (516, 2800), (572, 2575)]
PRE_THREE, PRE_SIX = 784, 956                    # PRE with rules S1 / S2: the three models; with the Lite kind's others
_CACHE = {}
# a stage with the switch set before its own imports
WRAP = ("import sys, runpy; sys.path.insert(0, {here!r}); import fn1_arm_facts as f; f.FN_ALL_BLOCKS = {on}; "
        "sys.argv = {argv!r}; runpy.run_path(sys.argv[0], run_name='__main__')")


class Skip(Exception):
    """A resource the test needs is not here (main prints SKIP and the reason; it is not a failure)."""


class Flag:
    """fn1_arm_facts.FN_ALL_BLOCKS set to `on` for the with-block."""

    def __init__(self, on):
        self.on = on

    def __enter__(self):
        self.old, F.FN_ALL_BLOCKS = F.FN_ALL_BLOCKS, self.on

    def __exit__(self, *a):
        F.FN_ALL_BLOCKS = self.old


def stock():
    p = os.environ.get("HX_FLOOR_HXF")
    if not (p and os.path.isfile(p)):
        raise Skip("HX_FLOOR_HXF (the stock .hxf) is not set")
    return p


def release():
    import fn_release_image as RI
    try:
        RI.path()
    except RI.Missing as e:
        raise Skip(f"no release image: {e}")
    RI.lite()
    return RI


def stage(script, *args, on=True, full_only=False, ok=True, **more):
    """A stage in a child with the constant set to `on`, under the lite profile's settings or (full_only) the fallback's.
    ok False: the stage must fail; -> its output and error text."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    env.update(FULL_ONLY_ENV if full_only else STAGE_ENV, PYTHONUTF8="1")
    env.update(more)
    env = {k: v for k, v in env.items() if v is not None}
    r = subprocess.run([PY, "-c", WRAP.format(here=HERE, on=on, argv=[script, *args])], env=env, capture_output=True,
                       text=True, cwd=HERE)
    if not ok:
        assert r.returncode != 0, f"{os.path.basename(script)} did not fail"
        return r.stdout + r.stderr
    assert r.returncode == 0, f"{os.path.basename(script)} failed:\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    return r.stdout


def folder():
    if "dir" not in _CACHE:
        _CACHE["dir"] = tempfile.mkdtemp(prefix="fn_all_blocks_")
        atexit.register(shutil.rmtree, _CACHE["dir"], ignore_errors=True)      # (main() deletes it too; pytest does not run main)
    return _CACHE["dir"]


def s1():
    """The stock image's first stages (hxf unpack, stage_slots2), once per run."""
    if "s1" not in _CACHE:
        s0, out = (os.path.join(folder(), f"{n}.l6ia") for n in ("s0", "s1"))
        stage(os.path.join(TOOLS, "hxf.py"), "unpack", stock(), s0)
        stage(os.path.join(HERE, "stage_slots2.py"), s0, out)
        _CACHE["s1"] = out
    return _CACHE["s1"]


def s2(on=True, full_only=False):
    """stage_model's output on s1 (the lite profile with the constant True: six models), once per run."""
    key = ("s2", on, full_only)
    if key not in _CACHE:
        out = os.path.join(folder(), f"s2_{int(on)}{int(full_only)}.l6ia")
        stage(os.path.join(HERE, "stage_model.py"), s1(), out, on=on, full_only=full_only)
        _CACHE[key] = out
    return _CACHE[key]


def s4(filt=False, on=True, full_only=False):
    """stage_main on s2 -> (its output, its log); filt: with NAM_IR_FILTER=1."""
    key = ("s4", filt, on, full_only)
    if key not in _CACHE:
        out = os.path.join(folder(), f"s4_{int(filt)}{int(on)}{int(full_only)}.l6ia")
        _CACHE[key] = (out, stage(os.path.join(HERE, "stage_main.py"), s2(on, full_only), out, on=on, full_only=full_only,
                                  **({"NAM_IR_FILTER": "1"} if filt else {})))
    return _CACHE[key]


class Env:
    """os.environ's NAM_* / FN6* variables replaced by `env` for the with-block (the steps read the profile there)."""

    def __init__(self, env):
        self.env = env

    def __enter__(self):
        self.old = {k: v for k, v in os.environ.items() if k.startswith(("NAM_", "FN6"))}
        for k in self.old:
            del os.environ[k]
        os.environ.update(self.env)

    def __exit__(self, *a):
        for k in [k for k in os.environ if k.startswith(("NAM_", "FN6"))]:
            del os.environ[k]
        os.environ.update(self.old)


def chain(filt=False, on=True, full_only=False):
    """s4 through the ARM checks, part R, the lock and the FN6c step -> dict(arm, rinfo, linfo, finfo, logs). on: the
    constant, in the stages and here; full_only: the fallback profile's settings, in the stages and here."""
    key = ("chain", filt, on, full_only)
    if key not in _CACHE:
        pa = sm.pa
        template = sf.fn6c_template(release().data())
        src, (out, mlog) = s2(on, full_only), s4(filt, on, full_only)
        with Flag(on), Env(dict(FULL_ONLY_ENV if full_only else STAGE_ENV, **({"NAM_IR_FILTER": "1"} if filt else {}))):
            arm = fn_arm_checks.fn6a_arm_checks(src, out, mlog)
            routed, locked = out + ".routed", out + ".locked"
            rinfo, rlog = fullnam_route.apply_l6ia(out, routed, fn6a=True)
            linfo, llog = fullnam_lock.apply_l6ia(routed, locked, fn6a=True)
            ldata = pa.load_l6ia_from_any(locked)[0]
            e0l = pa.get_entry_swapped(ldata, 0)
            new, finfo, flog = sf.fn6c_apply_e0(e0l, linfo, template)
            flog.append(sf.fn6c_verify_e0(new, e0l, finfo))
            img, _, _ = sm.l6ia.rebuild_archive(ldata, {0: new})
            sw = tuple(k for k in B.FN6C_SWITCHES if os.environ.get(k) == "1")
            part = fn6c_checks.entry0_part(img, ldata, linfo, finfo, sw)
        _CACHE[key] = dict(arm=arm, rinfo=rinfo, linfo=linfo, finfo=finfo, part=part, e0=new, mlog=mlog,
                           log=rlog + llog + flog)
    return _CACHE[key]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


# ---------------------------------------------------------------------------------------------- tests
def test_switch_is_on_here():
    """This process and its stages run with the switch on, the tree's value (test_fn_six_models)."""
    assert F.FN_ALL_BLOCKS is True and sf.fn_all_blocks() and len(sm.EXTRAS) == 5
    assert list(sf.fn6a_blocks()) == SIX and sf.FN6A_BLOCKS == tuple(SIX[:3])
    assert C.PRE_LAYERS_BESIDE_FULL is True          # (one NAM Lite n beside the Full: the tree's value)


def test_filter_pids():
    """The filter's blocks have one source. The plain filter beside NAM Full (stage_main.filter_pids): the NAM A2 Lite
    only, with the switch on or off. The lite filter (stage_full.filter_ktab, the one a six-model build has): off the
    NAM A2 Lite and the Full; on also the NAM Pedal and the NAM Lite n blocks, each with ir_filter.KTAB's kind; the
    engine never."""
    import ir_filter
    ids = [p for p, _ in SIX]
    assert sm.filter_pids(ids[:3], sm.EXTRAS[:2]) == ([380], 0)
    assert sm.filter_pids(ids, sm.EXTRAS) == ([380], 0)
    assert sf.filter_ktab() == [380, 383, 768, 516, 572] and 517 not in sf.filter_ktab()
    assert len(sf.filter_ktab()) <= ir_filter.MAX_KTAB and set(sf.filter_ktab()) <= set(ir_filter.KTAB)
    with Flag(False):
        assert sf.filter_ktab() == [380, 383]


def test_filter_covers_every_block():
    """The release rule (stage_full.filter_covers_every_block): with every NAM block the lite filter's blocks hold the
    NAM Pedal (768), the NAM Lite 16 (516) and the NAM Lite 14 (572). The real list passes, and filter_ktab() checks it
    itself when the switch is on; a list without any one of the three is refused with the rule in the message; the
    three-model build's list is not asked (it has none of them)."""
    import fn1_arm_facts
    assert sf.FILTER_EVERY_BLOCK == tuple(fn1_arm_facts.FN_ALL_PIDS[k] for k in fn1_arm_facts.FN_ALL_NAMES) == (768, 516, 572)
    real = sf.filter_ktab()
    assert F.fn_all_blocks() and set(sf.FILTER_EVERY_BLOCK) <= set(real)
    sf.filter_covers_every_block(real)
    for gone in sf.FILTER_EVERY_BLOCK:
        try:
            sf.filter_covers_every_block([p for p in real if p != gone])
        except AssertionError as e:
            assert "release rule" in str(e) and f"lack [{gone}]" in str(e), e
        else:
            raise AssertionError(f"a lite filter without {gone} passed the release rule")
    old = fn1_arm_facts.FN_ALL_PIDS                     # filter_ktab() itself: a build whose list lost the Pedal stops there
    fn1_arm_facts.FN_ALL_PIDS = dict(old, pedal=old["lite"])
    try:
        try:
            sf.filter_ktab()
        except AssertionError as e:
            assert "release rule" in str(e) and "lack [768]" in str(e), e
        else:
            raise AssertionError("filter_ktab() passed without the NAM Pedal")
    finally:
        fn1_arm_facts.FN_ALL_PIDS = old
    with Flag(False):
        assert sf.filter_ktab() == [380, 383]


def test_info_room():
    """The info module's room follows the block list in force: 404 B for the three, 24 B more (21 B of table, word
    aligned) for the six; the base module with six blocks and every feature fits it, and so does the FN6c variant."""
    with Flag(False):
        off = fullnam_route.info_room()
    on = fullnam_route.info_room()
    assert (off, on) == (404, 428), (off, on)
    every = {flag: "1" for _, flag in unbound_info.FEATURES}
    t3, t6 = unbound_info.table(SIX[:3], every), unbound_info.table(SIX, every)
    assert len(t6) == len(t3) + 21 and len(t6) <= unbound_info.MAX_TABLE
    assert len(unbound_info.build(0x1000, SIX, 0x1001, every)) <= on
    assert unbound_info.load(fn6c=True)[1]["ui_table"] <= off


def test_stage_main_on():
    """stage_main on the six-model image: the six Table 1 rows, the 0x4f table's blocks, PRE with the Lite kind."""
    _, mlog = s4()
    for disp, pid, cost in (("NAM A2 Full", 383, 100), ("-", 517, 7500), ("NAM Pedal", 768, 750),
                            ("NAM Lite 16", 516, 2800), ("NAM Lite 14", 572, 2575)):
        assert f"Table 1: {disp} preset id {pid}, DSP cost {cost}" in mlog, (disp, pid)
    assert "NAM preset id 380" in mlog and "DSP cost 3250" in mlog and "new folder 'NAM'" in mlog and "6 item(s)" in mlog
    # the NAM folder: every block, the engine last (the boot stub's count less one leaves it out of the browser)
    out, _ = s4()
    syms = F.fn6a_symbols(out)
    im = sm.Image(sm.pa.get_entry_swapped(sm.pa.load_l6ia_from_any(out)[0], 0))
    idx = 4 * sm.FOLDER[0] + 2
    lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
    assert [im.u32(lp + 48 * k + 4) for k in range(lc)] == \
        [syms[k] for k in ("lite", "full", "pedal", "l16", "l14", "engine")], "the NAM folder's order"
    m = re.search(r"editor command 0x4f, table ([0-9a-f]+)", mlog)
    blocks, _feat = unbound_info.unpack_table(bytes.fromhex(m[1]))
    assert [tuple(b) for b in blocks] == SIX
    assert f"FN6a PRE: {PRE_SIX} B at " in mlog
    assert re.search(r"FN6a Lite kind: pedal 0x[0-9a-f]+ \(id 768\), l16 0x[0-9a-f]+ \(id 516\), l14 0x[0-9a-f]+ "
                     r"\(id 572\); PRE takes each as a Lite; beside a Full on DSP 0: the NAM A2 Lite or one NAM Lite n "
                     r"\(the NAM Pedal never\)", mlog)


def test_arm_checks_on():
    """fn6a_arm_checks passes on the six-model output, and PRE there is the Lite kind's (check_fn6a with the six
    symbols); with the switch off the image is refused."""
    out, mlog = s4()
    arm = chain()["arm"]
    assert arm["IDS"] == F.FN_ALL_PIDS and list(arm["SYMS"]) == list(F.FN_ALL_PIDS) and arm["PRE_BYTES"] == PRE_SIX
    assert len(set(arm["SYMS"].values())) == 6 and arm["LITES_WITH_FULL"] == 1
    syms = F.fn6a_symbols(out)
    kind = C.pre_kind(syms)
    assert kind == dict(layer_symbols=(syms["l16"], syms["l14"]), pedal_symbol=syms["pedal"], layers_beside_full=True,
                        x_replace=True)
    pva = int(arm["PRE"], 16)
    im = sm.Image(sm.pa.get_entry_swapped(sm.pa.load_l6ia_from_any(out)[0], 0))
    three = C.build_fn6a(pva, sm.CAVE, syms["full"], syms["engine"], syms["lite"]).assemble()
    assert len(three) == PRE_THREE and im.rd(pva, len(three)) != three
    six = C.build_fn6a(pva, sm.CAVE, syms["full"], syms["engine"], syms["lite"], **kind)
    code = six.assemble()
    assert len(code) == PRE_SIX and im.rd(pva, len(code)) == code
    C.check_fn6a(six, code, **kind)
    for wrong in ({}, dict(kind, layers_beside_full=False), dict(kind, pedal_symbol=None)):
        try:                                         # (check_fn6a with other Lite-kind arguments refuses this PRE)
            C.check_fn6a(six, code, **wrong)
        except AssertionError:
            continue
        raise AssertionError(f"check_fn6a passed the image's PRE with {wrong}")
    with Flag(False):                                # the switch off: the image is not the three-model one
        assert list(F.fn6a_symbols(out)) == ["lite", "full", "engine"]
        try:
            fn_arm_checks.fn6a_arm_checks(s2(), out, mlog)
        except AssertionError as e:                  # (the first check that names the difference: a browser list
            idx, tail = e.args[0]                    #  holding Lite does not end Lite, Full; PRE's bytes come later)
            assert idx // 4 != sm.FOLDER[0] and tail == [syms[k] for k in ("pedal", "l16", "l14")], e.args
        else:
            raise AssertionError("the switch off: the six-model image passed the three-model checks")
        try:                                         # and part R's PRE compare, which the same symbols reach
            fullnam_route.apply_l6ia(out, out + ".refused", fn6a=True)
        except AssertionError as e:
            assert "the bytes at PRE's address are not FN6a's PRE for these symbols" in str(e), e
        else:
            raise AssertionError("the switch off: part R took the six-model image's PRE for the three-model one")


def test_route_lock_fn6c_on():
    """Part R, the lock and the FN6c step each find the Lite kind's PRE and place FN's modules after it; the FN6c
    Entry 0 differs from the locked one in the FN6c regions only; the 0x4f table names the six blocks."""
    c = chain()
    arm, rinfo, linfo, finfo = c["arm"], c["rinfo"], c["linfo"], c["finfo"]
    block_end = int(arm["BLOCK"][1], 16)
    assert rinfo["pre"] == int(arm["PRE"], 16) and rinfo["end"] == block_end
    assert linfo["base"] == block_end and finfo["tail"] == linfo["end"] and list(linfo["syms"]) == list(F.FN_ALL_PIDS)
    assert (linfo["full_pid"], linfo["engine_pid"]) == (383, 517) and linfo["own"] == int(arm["OWN"], 16)
    place = fullnam_route.fn6a_place(linfo["syms"], 383, 517)
    assert place["route"] - place["pre"] == PRE_SIX and place["lock"] == linfo["base"]
    with Flag(False):                                # (the three symbols alone would place the lock 132 B lower)
        three = {k: linfo["syms"][k] for k in ("lite", "full", "engine")}
        assert fullnam_route.fn6a_place(three, 383, 517)["lock"] == linfo["base"] - (PRE_SIX - PRE_THREE)
    traw = bytes.fromhex(finfo["table"])
    assert finfo["lite"] == 1 and len(traw) <= finfo["table_slot"] == sf.table_slot(True) == 256
    import msgpack
    for pid, cost in SIX:
        assert msgpack.packb([pid, cost]) in traw, (pid, cost)
    assert c["part"]["runs"] > 0 and c["part"]["left"] == finfo["left"]


def hole_size(mlog):
    return fn_arm_checks.tables_hole(mlog)["size"]


def test_hole_room():
    """The tables' hole with six models: it ends where the three-model build's does (stage_full.HOLE_END: the three
    more models' table rows are not given to it, so the IR title and the meter keep their places), and what the FN6c
    tail leaves is the three-model figure (the same stages with the constant False) less PRE's growth, the info
    room's 24 B and the table slot's change; the rooms at the hole's end and FN's modules do not meet. The release
    image is the six-model build: its json records these figures."""
    RI = release()
    c, three = chain(), chain(on=False)
    finfo, off, rel = c["finfo"], three["finfo"], RI.arm()
    hole, hole3 = (fn_arm_checks.tables_hole(x["mlog"]) for x in (c, three))
    assert hole["hole"] == hole3["hole"] and int(hole["hole"][1], 16) == sf.HOLE_END, (hole, hole3)
    with Flag(False):
        room_off = fullnam_route.info_room()
    assert off["info_size"] == room_off and finfo["info_size"] == fullnam_route.info_room() == room_off + 24
    assert three["arm"]["PRE_BYTES"] == PRE_THREE and c["arm"]["PRE_BYTES"] == PRE_SIX
    want = off["left"] - (PRE_SIX - PRE_THREE) - 24 - (finfo["table_slot"] - off["table_slot"])
    assert finfo["left"] == want, (finfo["left"], want)
    assert finfo["used"] == off["used"] + finfo["table_slot"] - off["table_slot"]
    assert finfo["end"] + finfo["left"] <= finfo["info_module"] and finfo["left"] > 16384
    assert finfo["info_module"] == off["info_module"] - 24
    keys = ("info_module", "info_size", "end", "left", "used", "table_slot", "table_len")
    assert RI.info()["FN6A_ARM"]["PRE_BYTES"] == PRE_SIX and RI.info()["FN6C"]["TABLES"]["hole"] == hole["hole"] and \
        {k: rel[k] for k in keys} == {k: finfo[k] for k in keys}, ({k: rel[k] for k in keys}, {k: finfo[k] for k in keys})
    print(f"    the tables' hole: {hole['size']} B, ending at {hole['hole'][1]} as with three models; PRE {PRE_SIX} B "
          f"(+{PRE_SIX - PRE_THREE}), info room {finfo['info_size']} B (+24) at {finfo['info_module']:#x}, table "
          f"{finfo['table_len']} B of {finfo['table_slot']}; FN6c tail {finfo['used']} B, {finfo['left']} B of the hole "
          f"left (three models: {off['left']}); the release image records the same")


def test_with_the_ir_filter():
    """NAM_IR_FILTER=1 (the lite filter at the hole's end, the settings module below the info room): the same chain
    passes; the info module and the filter keep their rooms; the hole has room left."""
    _, mlog = s4(True)
    assert "IR/NAM slot filter: module" in mlog and "settings: module" in mlog
    c, plain = chain(True), chain()
    assert c["arm"]["PRE_BYTES"] == PRE_SIX and c["finfo"]["info_module"] == plain["finfo"]["info_module"]
    assert c["linfo"]["base"] == plain["linfo"]["base"] and c["finfo"]["end"] == plain["finfo"]["end"]
    assert 16384 < c["finfo"]["left"] < plain["finfo"]["left"]
    print(f"    with the IR filter and its settings page: {c['finfo']['left']} B of the hole left")


def test_the_switch_follows_the_profile():
    """fn_all_blocks(): the constant in a NAM Full build (NAM_FULL=1) of a lite profile only. The fallback profile
    (NAM_FN_FULL_ONLY=1, or a stage of it, which has no NAM_LITE_POOL), a build without NAM_FULL and the constant False
    give the three-model build's names, blocks and room."""
    import fn_profile
    lite = dict(STAGE_ENV)
    assert fn_profile.switches({}) .get("NAM_LITE_POOL") == "1" and "NAM_LITE_POOL" not in FULL_ONLY_ENV
    assert "NAM_STORE_LITE" not in FULL_ONLY_ENV and "NAM_FN_FULL_ONLY" not in FULL_ONLY_ENV
    assert F.fn_all_blocks() and F.fn_all_blocks(lite) and lite["NAM_FULL"] == "1"
    no_full = {k: v for k, v in lite.items() if k != "NAM_FULL"}     # a build without NAM Full, the lite store in it
    for env in (FULL_ONLY_ENV, dict(FULL_ONLY_ENV, NAM_FN_FULL_ONLY="1"), dict(lite, NAM_FN_FULL_ONLY="1"), {}, no_full):
        assert F.fn_all_blocks(env) is False, env
        with Env(env):
            assert not sf.fn_all_blocks() and sf.fn6a_keys() == ("lite", "full", "engine")
            assert list(F.fn6a_names()) == ["lite", "full", "engine"] and sf.fn6a_blocks() == tuple(SIX[:3])
            assert fullnam_route.info_room() == 404
    with Flag(False):
        assert F.fn_all_blocks(lite) is False
    import stage_model as SM
    with Env(FULL_ONLY_ENV):
        assert SM.fn_all_blocks() is False and SM.FN_ALL_BLOCKS is False and SM.fn6a_model_list() == SM.FN6A_MODELS
    assert SM.fn_all_blocks() is True and SM.FN_ALL_BLOCKS is True and len(SM.fn6a_model_list()) == 6
    SM.FN_ALL_BLOCKS = False                         # setting stage_model's name is refused, not ignored
    try:
        SM.fn_all_blocks()
    except AssertionError as e:
        assert "set fn1_arm_facts.FN_ALL_BLOCKS" in str(e), e
    else:
        raise AssertionError("stage_model.FN_ALL_BLOCKS was set and nothing refused it")
    finally:
        del SM.FN_ALL_BLOCKS


def test_fallback_profile_is_unchanged():
    """The fallback profile with the constant True is its build with the constant False, byte for byte: stage_model's
    and stage_main's outputs and logs (a child each), and Entry 0 after the ARM checks, part R, the lock and the FN6c
    step in this process; three models, the three-model PRE, the 404 B info room, the 208 B table slot."""
    for filt in (False, True):
        (a, alog), (b, blog) = s4(filt, True, True), s4(filt, False, True)
        assert md5(s2(True, True)) == md5(s2(False, True)) and md5(a) == md5(b)
        assert alog.replace(a, b) == blog and "FN6a Lite kind" not in alog and f"FN6a PRE: {PRE_THREE} B" in alog
        on, off = chain(filt, True, True), chain(filt, False, True)
        assert on["e0"] == off["e0"] and on["finfo"] == off["finfo"] and on["linfo"] == off["linfo"]
        assert on["arm"] == off["arm"] and list(on["arm"]["SYMS"]) == ["lite", "full", "engine"]
        assert on["arm"]["PRE_BYTES"] == PRE_THREE and on["finfo"]["info_size"] == 404
        assert "lite" not in on["finfo"] and on["finfo"]["table_slot"] == sf.table_slot(False) == 208
    assert md5(s2(True, True)) != md5(s2())           # (and the lite profile's stage_model does add the six)
    print(f"    the fallback profile, constant True == False: s2 {md5(s2(True, True))}, s4 {md5(s4(False, True, True)[0])}, "
          f"s4 with the IR filter {md5(s4(True, True, True)[0])}")


def test_every_block_needs_the_lite_store():
    """stage_main refuses NAM Full with every NAM block without the lite store (NAM_STORE_LITE unset while the switch
    is in force): the plain filter and ir_title would name the NAM A2 Lite only."""
    out = os.path.join(folder(), "refused.l6ia")
    for more in ({}, {"NAM_IR_FILTER": "1"}):
        err = stage(os.path.join(HERE, "stage_main.py"), s2(), out, ok=False, NAM_STORE_LITE=None, **more)
        assert "AssertionError: NAM Full with every NAM block (fn1_arm_facts.FN_ALL_BLOCKS) needs NAM_STORE_LITE=1" \
            in err, err[-600:]
        assert not os.path.exists(out)


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


def main():
    sel = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else None
    ok = bad = skipped = 0
    try:
        for t in TESTS:
            if sel and sel not in t.__name__:
                continue
            try:
                t()
                print(f"PASS {t.__name__}")
                ok += 1
            except Skip as e:
                print(f"SKIP {t.__name__}: {e}")
                skipped += 1
            except Exception as e:                       # noqa: BLE001
                import traceback
                traceback.print_exc()
                print(f"FAIL {t.__name__}: {e!r}")
                bad += 1
    finally:
        if "dir" in _CACHE:
            shutil.rmtree(_CACHE["dir"], ignore_errors=True)
    print(f"{ok} passed, {bad} failed" + (f", {skipped} skipped" if skipped else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
