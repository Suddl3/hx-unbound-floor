#!/usr/bin/env python3
"""The Lite families' kernel switches: image L (plain in the FN6a images step, insured in the FN6c images step) and
F0L 13 / 14 (the FN6c images step) each build under their own NAM_PEDAL / NAM_LAYERS (build_floor2.FN_IMAGE_L_FLAGS /
FN_F0L_FLAGS; nam_floor5 reads them at import, so each family builds in a module graph of its own).

- test_family_envs: the FN6a images step's stage carries image L's switches, the FN6c images step's stage F0L's (and
  image L's on its command line), and fn6c_images' nested image-L stage exactly image L's, nothing of F0L's; beside
  them the profile's Lite layout, STAGE_KEEP and NAM_MAX_BLOCKS only, whatever the parent holds. The Full-only fallback
  (NAM_FN_FULL_ONLY=1) carries none. Run with three different switch sets patched in (so a leak shows) and with the real
  ones (image L: NAM_PEDAL + NAM_LAYERS; F0L: NAM_LAYERS; the stage envs then are the images_stage_env ones and the
  family's switches).
- test_layers_gate: F0L's NAM_LAYERS without NAM_PEDAL reaches the FN6c images stage only. build_floor2 refuses that
  pair in the build's own environment (the Lite-only build's kernel has no such layout); the steps leave that
  environment as it was, so the refusal does not fire for F0L's switches, and it still fires for a caller's.
- test_variant_flags_echo: build_floor2.flags_arrived refuses a stage pickle whose kernels' switches (the process's
  and what the build shows) are not their family's: a field flipped, the families swapped, a kernel missing or extra,
  an empty entry, no echo; in both profiles.
- test_image_l_child: fn6c_images.image_l_insured runs image L insured in a nested stage of its own: its facts equal
  the same build in this module graph, and its echo is measured in the child (a parent graph built under PAIR, the
  child's environment without it: the child reports the default layout).

Every case runs in a child process (nam_floor5 reads its switches at import).
usage: python test_fn_variant_flags.py [-k name]"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

ENV_CHILD = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B, fn_run, fn6c_images as C
os.environ.update(NAM_PAIR="0", NAM_NOSENT="0", NAM_PEDAL="0", NAM_LAYERS="0", NAM_LB_B0="2", NAM_KERNEL="nam_floor5",
                  NAM_LITE_POOL="1", NAM_FULL_A2="a2", NAM_FN_OVERLAY="ov", FN6B_X="1", FN6C_Y="1", OTHER="o")
if sys.argv[2] == "full_only":
    os.environ["NAM_FN_FULL_ONLY"] = "1"
flags = json.loads(sys.argv[3])
if flags is not None:
    B.FN_IMAGE_L_FLAGS, B.FN_F0L_FLAGS = flags
start = dict(os.environ)
got = {}
class Stop(Exception):
    pass
def stage(args, env=None, cwd=None):
    got[os.path.basename(args[0]).split(".")[0]] = dict(env=dict(env), argv=[str(a) for a in args])
    raise Stop()
fn_run.stage = stage
for step in (lambda: B._fn6a_images_step("s3", "b"), lambda: B._fn6c_images_step("s3", "b", ())):
    try:
        step()
    except Stop:
        pass
argv = got["fn6c_images"]["argv"]
l_flags = C.parse_flags(argv[argv.index("--image-l-flags") + 1])
env0 = dict(os.environ)
os.environ.clear()
os.environ.update(got["fn6c_images"]["env"])
got["nested"] = dict(env=C.image_l_env(l_flags), argv=[])
os.environ.clear()
os.environ.update(env0)
print("OUT " + json.dumps(dict(got=got, l_flags=l_flags, layout=B.fn_lite_layout(), keep=B.STAGE_KEEP,
                               fams=[B.FN_IMAGE_L_FLAGS, B.FN_F0L_FLAGS], parent0=start,
                               names=B.KERNEL_FLAGS, plain=dict(fn6a=B.images_stage_env(("NAM_",)),
                                                                fn6c=B.images_stage_env(("NAM_", "FN6B_", "FN6C_"))),
                               parent=dict(os.environ))))
'''


def run_child(code, *args, env=None):
    """code in a child python (HERE, *args) with no NAM_* / FN6* variable but NAM_MAX_BLOCKS 16 (+ env) -> its OUT
    dict."""
    e = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    e.update(NAM_MAX_BLOCKS="16", **(env or {}))
    p = subprocess.run([sys.executable, "-c", code, HERE, *args], env=e, cwd=HERE, capture_output=True, text=True,
                       timeout=1200)
    line = [x for x in p.stdout.splitlines() if x.startswith("OUT ")]
    assert p.returncode == 0 and line, f"the child {args} failed:\n{(p.stdout + p.stderr)[-3000:]}"
    return json.loads(line[-1][4:])


def test_family_envs():
    sys.path.insert(0, HERE)
    import build_floor2 as B
    REAL = [dict(B.FN_IMAGE_L_FLAGS), dict(B.FN_F0L_FLAGS)]     # image L: the pedal and the layer skip; F0L: the skip
    assert REAL == [{"NAM_PEDAL": "1", "NAM_LAYERS": "1"}, {"NAM_LAYERS": "1"}], REAL
    sets = {"real": None,
            "pedal L, layers F0L": [{"NAM_PEDAL": "1"}, {"NAM_LAYERS": "1"}],
            "both L, layers F0L": [{"NAM_PEDAL": "1", "NAM_LAYERS": "1"}, {"NAM_LAYERS": "1"}],
            "layers L, pedal F0L": [{"NAM_LAYERS": "1"}, {"NAM_PEDAL": "1"}]}
    nam = lambda e: {k: v for k, v in e.items() if k.startswith("NAM_")}         # noqa: E731
    n = 0
    for profile in ("release", "full_only"):
        for what, flags in sets.items():
            d = run_child(ENV_CHILD, profile, json.dumps(flags))
            got, lay, parent = d["got"], d["layout"], d["parent"]
            assert sorted(got) == ["fn6a_images", "fn6c_images", "nested"], sorted(got)
            assert sorted(d["names"]) == ["NAM_LAYERS", "NAM_PEDAL"], d["names"]
            assert (lay == {}) == (profile == "full_only"), (profile, lay)
            keep = {k: parent[k] for k in d["keep"] if k in parent}
            l_want, f_want = ({}, {}) if profile == "full_only" else REAL if flags is None else flags
            assert d["fams"] == (REAL if flags is None else flags), (what, d["fams"])
            assert parent == d["parent0"] and (parent["NAM_PEDAL"], parent["NAM_LAYERS"]) == ("0", "0"), \
                f"{profile} {what}: the steps changed the build's own environment"
            assert d["l_flags"] == l_want, f"{profile} {what}: the FN6c step passes image L {d['l_flags']}"
            for name, fl in (("fn6a_images", l_want), ("fn6c_images", f_want), ("nested", l_want)):
                e = got[name]["env"]
                want = {**keep, **lay, **fl, "NAM_MAX_BLOCKS": "16"}
                assert nam(e) == want, \
                    f"{profile} {what} {name}: NAM_* {sorted(nam(e).items())}, want {sorted(want.items())}"
                assert e.get("OTHER") == "o" and "NAM_FN_FULL_ONLY" not in e, f"{profile} {what} {name}"
                n += 1
            for name in ("fn6c_images", "nested"):
                assert not [k for k in got[name]["env"] if k.startswith(("FN6B_", "FN6C_"))], f"{profile} {name}"
            if flags is None:                       # the real switches: the stage envs as images_stage_env gives them
                assert got["fn6a_images"]["env"] == dict(d["plain"]["fn6a"], **l_want, NAM_MAX_BLOCKS="16"), profile
                assert got["fn6c_images"]["env"] == dict(d["plain"]["fn6c"], **f_want, NAM_MAX_BLOCKS="16"), profile
                assert got["nested"]["env"] == {**{k: v for k, v in got["fn6c_images"]["env"].items()
                                                   if k not in d["names"]}, **l_want}, profile
    print(f"  {n} stage envs: each family's switches, nothing of the other's (release and Full-only; real and patched)")


def test_variant_flags_echo():
    sys.path.insert(0, HERE)
    import build_floor2 as B
    off = B.kernel_flags_want({})
    assert off == dict(PEDAL=False, LAYERS=False, PED_TAG=False, S_LEND=False, SLOT=190), off
    assert B.kernel_flags_want({"NAM_PEDAL": "1", "NAM_LAYERS": "1"}) == \
        dict(PEDAL=True, LAYERS=True, PED_TAG=True, S_LEND=True, SLOT=192)
    assert B.kernel_flags_want({"NAM_LAYERS": "1"}) == dict(PEDAL=False, LAYERS=True, PED_TAG=False, S_LEND=True,
                                                            SLOT=192)
    fam = {"L_insured": "image_l", "F0L13": "f0l", "F0L14": "f0l"}
    saved = B.FN_IMAGE_L_FLAGS, B.FN_F0L_FLAGS
    n_bad = 0
    try:
        for flags in (({}, {}), ({"NAM_PEDAL": "1", "NAM_LAYERS": "1"}, {"NAM_LAYERS": "1"})):
            B.FN_IMAGE_L_FLAGS, B.FN_F0L_FLAGS = flags
            for env in ({}, {"NAM_FN_FULL_ONLY": "1"}):
                lw, fw = (off, off) if env else (B.kernel_flags_want(flags[0]), B.kernel_flags_want(flags[1]))
                good = {"L_insured": lw, "F0L13": fw, "F0L14": fw}
                res = {"kernel_flags": {k: dict(v) for k, v in good.items()}}
                assert B.flags_arrived(res, fam, "the step", env) == res["kernel_flags"]
                assert B.flags_arrived({"kernel_flags": {"L": dict(lw)}}, {"L": "image_l"}, "the step", env)
                flip = lambda k, f: dict(good[k], **{f: not good[k][f]})              # noqa: E731
                bad = [{"F0L14": flip("F0L14", "PEDAL")}, {"F0L13": flip("F0L13", "S_LEND")},
                       {"L_insured": flip("L_insured", "LAYERS")}, {"L_insured": flip("L_insured", "PED_TAG")},
                       {"F0L13": dict(good["F0L13"], SLOT=191)}, {"L_insured": {}}, {"F0L15": dict(fw)}]
                if lw != fw:                                                             # the families swapped
                    bad.append({"L_insured": dict(fw), "F0L13": dict(lw), "F0L14": dict(lw)})
                cases = [{"kernel_flags": {**res["kernel_flags"], **b}} for b in bad]
                cases += [{"kernel_flags": {k: v for k, v in res["kernel_flags"].items() if k != "F0L14"}}, {}]
                for r in cases:
                    try:
                        B.flags_arrived(r, fam, "the step", env)
                    except AssertionError as e:
                        assert "the step" in str(e), e
                        n_bad += 1
                        continue
                    raise AssertionError(f"flags_arrived ({'full_only' if env else 'release'}, {flags}) accepted {r}")
    finally:
        B.FN_IMAGE_L_FLAGS, B.FN_F0L_FLAGS = saved
    print(f"  flags_arrived: {n_bad} mismatches refused (release and Full-only; real and patched switches)")


GATE_CHILD = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B, fn_run
got = {}
class Stop(Exception):
    pass
def stage(args, env=None, cwd=None):
    got[os.path.basename(args[0]).split(".")[0]] = dict(env)
    raise Stop()
fn_run.stage = stage
env0 = dict(os.environ)
for step in (lambda: B._fn6a_images_step("s3", "b"), lambda: B._fn6c_images_step("s3", "b", ())):
    try:
        step()
    except Stop:
        pass
print("OUT " + json.dumps(dict(got=got, same=dict(os.environ) == env0, f0l=B.FN_F0L_FLAGS, image_l=B.FN_IMAGE_L_FLAGS,
                               own={k: os.environ.get(k) for k in B.KERNEL_FLAGS})))
'''
GATE = "NAM_LAYERS=1 needs NAM_PEDAL=1 too"


def test_layers_gate():
    """F0L's switches (NAM_LAYERS without NAM_PEDAL in the release profile) are in the FN6c images stage's environment
    and nowhere else; build_floor2's own environment, where that pair is refused, is as the caller left it."""
    d = run_child(GATE_CHILD)
    assert d["f0l"] == {"NAM_LAYERS": "1"}, f"FN_F0L_FLAGS {d['f0l']}"
    f0l, img_l = d["got"]["fn6c_images"], d["got"]["fn6a_images"]
    assert f0l.get("NAM_LAYERS") == "1" and "NAM_PEDAL" not in f0l, "the FN6c images stage: F0L's NAM_LAYERS alone"
    assert {k: img_l.get(k) for k in d["own"]} == {k: d["image_l"].get(k) for k in d["own"]}, "the FN6a images stage"
    assert d["same"] and d["own"] == {"NAM_PEDAL": None, "NAM_LAYERS": None}, f"the build's own environment {d['own']}"
    # the refusal itself: a caller's NAM_LAYERS=1 without NAM_PEDAL=1 stops the build before any stage; without it
    # (the release build's own environment) the build goes past that line to the stock file's check
    src = open(os.path.join(HERE, "build_floor2.py"), encoding="utf-8").read()
    assert src.count(GATE) == 1 and src.index(GATE) < src.index('"not the stock Floor 3.80.0 file"')
    e = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    bad = os.path.join(HERE, "build_floor2.py")              # (any file that is not the stock firmware)
    for env, want in (({"NAM_LAYERS": "1"}, GATE), ({}, "not the stock Floor 3.80.0 file")):
        p = subprocess.run([sys.executable, bad, bad, "--full"], env=dict(e, **env), cwd=HERE, capture_output=True,
                           text=True, timeout=600)
        out = p.stdout + p.stderr
        assert p.returncode != 0 and want in out and (GATE in out) == bool(env), \
            f"{env}: rc {p.returncode}\n{out[-600:]}"
    print("  F0L's NAM_LAYERS: in the FN6c images stage only; the build's own environment unchanged, its refusal of "
          "NAM_LAYERS without NAM_PEDAL not reached by the release build and still there for a caller's")


IMAGE_L_CHILD = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
import fn6a_images as FI6, fn6c_images as C, fn6b_images as GI
if sys.argv[2] == "child_default":
    for k in ("NAM_PAIR", "NAM_NOSENT"):
        os.environ.pop(k, None)
li = C.image_l_insured({})
here = FI6.image_l(GI.FULL_END, "insured")
same = dict(tables_end=here["tables_end"], slots=list(here["slots"]), tables=sorted(here["tables"].items()),
            syms={k: v for k, v in here["syms"].items() if isinstance(v, int)})
print("OUT " + json.dumps(dict(
    child={k: (sorted(li[k].items()) if k == "tables" else list(li[k]) if k == "slots" else li[k]) for k in same},
    here=same, child_layout=li["lite_layout"], child_flags=li["kernel_flags"], here_layout=FI6.lite_layout(here),
    here_flags=FI6.kernel_flags(here), keys=sorted(li))))
'''


def test_image_l_child():
    pair = {"NAM_PAIR": "1", "NAM_NOSENT": "1"}
    for case in ("same", "child_default"):
        d = run_child(IMAGE_L_CHILD, case, env=pair)
        assert d["keys"] == sorted(("tables_end", "slots", "tables", "syms", "lite_layout", "kernel_flags",
                                    "lite_pool", "fn_meter")), d["keys"]
        for k in d["here"]:
            if case == "same":
                assert d["child"][k] == d["here"][k], f"{case}: the child's image L {k} != this graph's"
        off = dict(PEDAL=False, LAYERS=False, PED_TAG=False, S_LEND=False, SLOT=190)
        assert d["child_flags"] == d["here_flags"] == off, (case, d["child_flags"], d["here_flags"])
        on = dict(PAIR=True, NOSENT=True, T_P=True, WCH1=True, WADDR=False, DONEM=True)
        assert d["here_layout"] == on, d["here_layout"]
        want = on if case == "same" else dict(PAIR=False, NOSENT=False, T_P=False, WCH1=False, WADDR=True, DONEM=False)
        assert d["child_layout"] == want, f"{case}: the child's echo {d['child_layout']}, want {want}"
        if case == "child_default":
            assert d["child"]["tables_end"] == d["here"]["tables_end"] and d["child"]["syms"] != d["here"]["syms"]
    print("  image L insured in its own stage: the same facts as in this graph; the echo measured in the child")


TESTS = [test_family_envs, test_variant_flags_echo, test_layers_gate, test_image_l_child]


def main(argv):
    sel = argv[argv.index("-k") + 1] if "-k" in argv else ""
    fails = 0
    for t in TESTS:
        if sel not in t.__name__:
            continue
        print(t.__name__)
        try:
            t()
            print("  PASS")
        except Exception as e:                     # noqa: BLE001  (a test's failure, counted)
            fails += 1
            print(f"  FAIL: {type(e).__name__}: {e}")
    print(f"{fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
