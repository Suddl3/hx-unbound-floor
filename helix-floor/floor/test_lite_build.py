#!/usr/bin/env python3
"""NAM_STORE_LITE's wiring into the --full builds (both profiles carry the Lite captures in the store): no build needed.

- test_profile_and_switch_lists: both profiles (the debug twin's and the release's) set NAM_STORE_LITE
  and NAM_LITE_POOL; NAM_FN_FULL_ONLY (fn_profile.FULL_ONLY_ENV: the Full-only fallback) takes exactly those two out of either profile;
  the profile owns both names (every build removes them from the caller's environment first), not the selector;
  build_floor2's, stage_full's and fn6c_checks' switch lists are one list with NAM_STORE_LITE in it, and full_switches /
  full_build_env / FN6C_ENV follow the profile.
- test_release_takes_lite: nam_store.switches and stage_full.fn6c_switches accept NAM_STORE_LITE with NAM_RELEASE=1
  (a release takes the lite store: the lite filter and title are in), and both still refuse
  NAM_STORE_DEBUG in a release; NAM_STORE_LITE needs the title (and so the store). A release with NAM_STORE_LITE and
  without NAM_LITE_POOL or NAM_AFB is refused by stage_full.fn6c_apply_e0 (test_fn6c_main's test_lite_variant).
- test_filter_room: the tables' hole's IR filter room is the Full store filter's size whatever the environment says unless
  the lite variant is asked for (the argument, or NAM_STORE_LITE=1 at call time), then the lite filter's, the info room
  and every place below it lower by the difference; fn_hole's rooms follow. A build with the filter has the settings
  module, so its room is the filter's own size; one without the module has no filter and keeps the 728 / 752 B it had
  (ir_filter.ROOM_WITHOUT_SETTINGS).
- test_module_deltas: the lite variants' sizes against the Full store modules' (the lite filter, title and store modules): the filter
  +48 B, the title module +176 B, ir_title's caves -12 B; the three growths together fit the room the Full store twin
  leaves in each of the three places (the tables' hole after its tail; the FN tail's title slot; the seg0 cave: the
  caves are smaller there, the meter pad takes the 12 B).
- test_lite_stage_wiring: stage_full.lite_filter_build is ir_filter's lite variant for stage_full.filter_ktab()'s ids
  (the Lite and the Full; with fn1_arm_facts.fn_all_blocks() also the NAM Pedal and the NAM Lite n blocks) and the
  store's state block, and stage_full.filter_full_words / title_words check the lite forms (an image with the
  Full store forms is refused as a lite one and the other way round).

    python test_lite_build.py"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PY = sys.executable


def run_child(code, *args, **env_extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    env["PYTHONUTF8"] = "1"
    env.update(env_extra)
    r = subprocess.run([PY, "-c", code, HERE, *args], env=env, cwd=HERE, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-3000:]
    line = [x for x in r.stdout.splitlines() if x.startswith("OUT ")]
    assert line, r.stdout[-2000:]
    return json.loads(line[-1][4:])


_PROFILE = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import build_floor2 as B
import fn_profile as P
import stage_full as SF
import fn6c_checks as G
ov = {"NAM_FN_OVERLAY": "x"}
plain = {P.FULL_ONLY_ENV: "1"}
print("OUT " + json.dumps(dict(dbg=P.switches(ov), rel=P.switches({}), owned=list(P.OWNED), store_env=P.FULL_ONLY_ENV,
                               dbg_full_only=P.switches(dict(ov, **plain)), rel_full_only=P.switches(plain),
                               rel_full_only_sw=list(B.full_switches(plain)), rel_full_only_env=B.full_build_env(plain),
                               dbg_full_only_env=B.full_build_env(dict(ov, **plain)),
                               dbg_sw=list(B.full_switches(ov)), rel_sw=list(B.full_switches({})),
                               dbg_env=B.full_build_env(ov), rel_env=B.full_build_env({}), env=B.FN6C_ENV,
                               lists=[list(B.FN6C_SWITCHES), list(SF.FN6C_SWITCHES), list(G.SWITCHES)],
                               needs=SF.FN6C_NEEDS,
                               full_only_flags={v: [P.full_only({P.FULL_ONLY_ENV: v}), P.switches({P.FULL_ONLY_ENV: v}) == P.RELEASE]
                                          for v in ("1", "0", "", "yes")},
                               names=[P.name({}), P.name(plain), P.name(ov), P.name(dict(ov, **plain)),
                                      P.name({P.FULL_ONLY_ENV: "0"})])))
"""


def test_profile_and_switch_lists():
    d = run_child(_PROFILE)
    lite = ("NAM_STORE_LITE", "NAM_LITE_POOL")
    for k in lite:
        assert d["dbg"].get(k) == "1" and d["rel"].get(k) == "1", (k, d["dbg"], d["rel"])
        assert k not in d["dbg_full_only"] and k not in d["rel_full_only"], (k, d["dbg_full_only"], d["rel_full_only"])
        assert k in d["owned"], (k, d["owned"])
        assert d["dbg_env"].get(k) == "1" and d["rel_env"].get(k) == "1" and d["env"].get(k) == "1", k
        assert k not in d["rel_full_only_env"] and k not in d["dbg_full_only_env"], k
    # the selector takes out exactly the two (the Full store profiles are the ones without the lite store), and is not a profile variable
    assert d["rel_full_only"] == {"NAM_RELEASE": "1"} and d["dbg_full_only"] == {"NAM_STORE_DEBUG": "1", "NAM_FN_TEST_MODELS": "1"}, d
    assert {k: v for k, v in d["rel"].items() if k not in lite} == d["rel_full_only"], d["rel"]
    assert d["store_env"] == "NAM_FN_FULL_ONLY" and d["store_env"] not in d["owned"], (d["store_env"], d["owned"])
    assert set(d["rel_env"]) - set(d["rel_full_only_env"]) == set(lite), (sorted(d["rel_env"]), sorted(d["rel_full_only_env"]))
    assert "NAM_STORE_LITE" in d["dbg_sw"] and "NAM_STORE_LITE" in d["rel_sw"], (d["dbg_sw"], d["rel_sw"])
    assert "NAM_STORE_LITE" not in d["rel_full_only_sw"] and set(d["rel_sw"]) - set(d["rel_full_only_sw"]) == {"NAM_STORE_LITE"}, \
        (d["rel_sw"], d["rel_full_only_sw"])
    assert d["lists"][0] == d["lists"][1] == d["lists"][2] and "NAM_STORE_LITE" in d["lists"][0], d["lists"]
    assert d["needs"]["NAM_STORE_LITE"] == "NAM_STORE_TITLE", d["needs"]
    assert "NAM_RELEASE" in d["rel"] and "NAM_RELEASE" not in d["dbg"], "the profile pair is not release / debug"
    # NAM_FN_FULL_ONLY is a flag: "1" selects the fallback, any other value (0, empty, ...) is the lite profile
    assert d["full_only_flags"] == {"1": [True, False], "0": [False, True], "": [False, True], "yes": [False, True]}, d["full_only_flags"]
    # the build json's profile name says which: the fallback is named apart from the release it falls back from
    assert d["names"] == ["release", "release-full-only", "debug", "debug-full-only", "release"], d["names"]


_REFUSE = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import nam_store as NS
import stage_full as SF
base = {k: "1" for k in ("NAM_FN6B", "NAM_FN6C", "NAM_AFB", "NAM_STORE_CMD", "NAM_STORE_EMMC", "NAM_STORE_TITLE")}


def tries(f, env):
    try:
        f(dict(env))
        return "ok"
    except AssertionError as e:
        return str(e)


out = {}
for name, f in (("store", NS.switches), ("full", SF.fn6c_switches)):
    out[name] = dict(
        debug=tries(f, dict(base, NAM_STORE_LITE="1")),
        release=tries(f, dict(base, NAM_STORE_LITE="1", NAM_RELEASE="1")),
        full_release=tries(f, dict(base, NAM_RELEASE="1")),
        release_pool=tries(f, dict(base, NAM_STORE_LITE="1", NAM_RELEASE="1", NAM_LITE_POOL="1")),
        release_debug=tries(f, dict(base, NAM_STORE_LITE="1", NAM_RELEASE="1", NAM_STORE_DEBUG="1")),
        no_title=tries(f, {k: v for k, v in dict(base, NAM_STORE_LITE="1").items() if k != "NAM_STORE_TITLE"}))
print("OUT " + json.dumps(out))
"""


def test_release_takes_lite():
    d = run_child(_REFUSE)
    for name in ("store", "full"):
        r = d[name]
        assert r["debug"] == r["full_release"] == r["release"] == r["release_pool"] == "ok", (name, r)
        assert "NAM_STORE_DEBUG is refused in a release build" in r["release_debug"], (name, r["release_debug"])
    assert "needs NAM_STORE_TITLE" in d["full"]["no_title"], d["full"]["no_title"]
    assert d["store"]["no_title"] == "ok", "nam_store alone only needs NAM_STORE_CMD"


_ROOM = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import fullnam_route as FR
import ir_filter as IFL
END = 0x10020000
out = dict(plain=FR.filter_room(), lite=FR.filter_room(True), full_arg=FR.filter_room(False), sizes=[len(IFL.load()[0]), len(IFL.load(True)[0])])
h0, h1 = FR.fn_hole(END), FR.fn_hole(END, lite=True)
out["places"] = {k: [h0.at(k), h1.at(k)] for k in ("filter", "info")}
out["top"] = [h0.top(), h1.top()]
out["place_fn"] = [FR.filter_place(END), FR.filter_place(END, True), FR.info_place(END), FR.info_place(END, True)]
os.environ["NAM_STORE_LITE"] = "1"
out["env_lite"] = [FR.filter_room(), FR.filter_room(False), FR.fn_hole(END).at("info"), FR.fn_hole(END, lite=False).at("info")]
print("OUT " + json.dumps(out))
"""


def test_filter_room():
    for env in ({"NAM_IR_FILTER": "1"}, {}):                      # with the filter (and the settings module), without both
        d = run_child(_ROOM, **env)
        full, lite = [(n + 3) & ~3 for n in d["sizes"]] if env else (728, 752)
        assert d["plain"] == d["full_arg"] == full and d["lite"] == lite, (env, d)
        (f0, f1), (i0, i1) = d["places"]["filter"], d["places"]["info"]
        end = 0x10020000
        assert f0 == end - full and f1 == end - lite, (env, hex(f0), hex(f1))
        assert i0 - i1 == d["top"][0] - d["top"][1] == lite - full > 0, (env, d["places"], d["top"])
        assert d["place_fn"] == [f0, f1, i0, i1], (env, d["place_fn"])
        assert d["env_lite"] == [lite, full, i1, i0], (env, d["env_lite"])     # (the environment, at call time; an argument wins)


_DELTAS = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import ir_filter as IFL
import nam_title as NT
import ir_title as IT
import nam_store as NS
import nam_afb as AFB
import unbound_info as U
import stage_full as SF
r4 = lambda n: (n + 3) & ~3
ca = 0x10018000
out = dict(filter=[len(IFL.load()[0]), len(IFL.load(True)[0])], title=[len(NT.load()[0]), len(NT.load(True)[0])],
           caves=[len(IT.build(ca, [380])[0]), len(IT.build(ca, [])[0])],
           cmd=[len(NS.load("cmd")[0]), len(NS.load("cmd", True)[0])], emmc=[len(NS.load("emmc")[0]), len(NS.load("emmc", True)[0])],
           afb=[len(AFB.load()[0]), len(AFB.load(True)[0])], slot=[SF.TABLE_SLOT, SF.TABLE_SLOT_LITE])
print("OUT " + json.dumps(out))
"""


def test_module_deltas():
    d = run_child(_DELTAS)
    f, t, c = d["filter"], d["title"], d["caves"]
    assert (f[1] - f[0], t[1] - t[0], c[1] - c[0]) == (48, 176, -12), (f, t, c)
    # the growths against the room the Full store twin leaves (its json, the Full store mix: FN6C.ARM.left 36,332 B in the tables' hole
    # after the tail, which holds the store modules, AFB, the stub, the 0x4f slot and the title module; the filter's 48 B
    # come out of the same hole's top rooms, so out of the same figure): every module's growth, once
    grow = sum(d[k][1] - d[k][0] for k in ("cmd", "emmc", "afb", "slot")) + (t[1] - t[0]) + (f[1] - f[0])
    assert 0 < grow < FULL_ONLY_TWIN_HOLE_LEFT, (grow, d)
    assert FULL_ONLY_TWIN_HOLE_LEFT - grow >= MIN_LEFT, (FULL_ONLY_TWIN_HOLE_LEFT - grow, "B left: under the room kept free")


FULL_ONLY_TWIN_HOLE_LEFT = 36332      # fn6c.json FN6C.ARM.left of the Full store mix's debug twin bytes
MIN_LEFT = 16384                # the room the lite twin must still leave (the next phases' growth)


_STAGE = r"""
import hashlib, json, struct, sys
sys.path.insert(0, sys.argv[1])
import fn1_arm_facts
fn1_arm_facts.FN_ALL_BLOCKS = sys.argv[2] == "on"      # (the constant; the switch in force also needs the lite profile)
import ir_filter as IFL
import nam_store as NS
import stage_full as SF
code, syms = SF.lite_filter_build()
ids = SF.filter_ktab()
want = IFL.build([], 0, sb=NS.SB, ktab=ids)
plain, rsyms = IFL.build([380], 0)
other = IFL.build([], 0, sb=NS.SB, ktab=[380, 383] if len(ids) > 2 else [380, 383, 768, 516, 572])


class Side:
    # the bytes filter_full_words reads: the module at base and its six sites (an Entry 0's Image has them in place)
    def __init__(self, base, blob, syms):
        self.base, self.blob, self.side = base, bytes(blob), IFL.site_patches(base, syms)

    def rd(self, va, n):
        for a, b in self.side.items():
            if a <= va and va + n <= a + len(b):
                return b[va - a: va - a + n]
        return self.blob[va - self.base: va - self.base + n]

    def u32(self, va):
        return struct.unpack("<I", self.rd(va, 4))[0]


base = 0x10015000
kt = syms["if_ktab"]
out = dict(same=(code, syms) == want, ids=ids, kt=[kt, "if_pedal" in syms, "if_pids" in syms],
           switch=SF.fn_all_blocks(), size=len(code), md5=hashlib.md5(code).hexdigest(),
           ktab=[list(struct.unpack_from("<HBB", code, kt + 4 * i)) for i in range(IFL.MAX_KTAB + 1)])
lite_im, full_im, other_im = Side(base, code, syms), Side(base, plain, rsyms), Side(base, *other)
out["lite_ok"] = SF.filter_full_words(lite_im, None, True)
res = {}
for name, im, flag in (("lite_as_full", lite_im, False), ("full_as_lite", full_im, True), ("other_as_lite", other_im, True)):
    try:
        SF.filter_full_words(im, None, flag)
        res[name] = "accepted"
    except AssertionError as e:
        res[name] = "refused"
out["cross"] = res
print("OUT " + json.dumps(out))
"""


LITE_FILTER_MD5 = "f3301cf3ce7d5c3b83063b34a79fa6e8"     # lite_filter_build()'s bytes for [380, 383] (940 B)
LITE_ENV = {"NAM_FULL": "1", "NAM_LITE_POOL": "1"}      # NAM Full in a lite profile (fn1_arm_facts.fn_all_blocks)


def test_lite_stage_wiring():
    """The lite filter's blocks follow the switch in force (fn1_arm_facts.fn_all_blocks: the constant, in a NAM Full
    build, NAM_FULL=1, of a lite profile): off (the constant off; or on without NAM_LITE_POOL or without NAM_FULL;
    or on in the fallback profile, NAM_FN_FULL_ONLY=1) the NAM A2 Lite and the Full, the same bytes whatever the
    constant says; on, also the NAM Pedal, NAM Lite 16 and NAM Lite 14, each with ir_filter.KTAB's kind and mask,
    the same size. filter_full_words' lite check takes the filter of the switch in force and refuses the other."""
    two, five = [380, 383], [380, 383, 768, 516, 572]
    import ir_filter as IFL
    for on, env in (("off", {}), ("off", LITE_ENV), ("on", {}), ("on", dict(LITE_ENV, NAM_FN_FULL_ONLY="1")),
                    ("on", {"NAM_LITE_POOL": "1"}), ("on", LITE_ENV)):
        d = run_child(_STAGE, on, **env)
        ids = five if d["switch"] else two
        assert d["switch"] == (on == "on" and env == LITE_ENV), (on, env, d["switch"])
        assert d["same"] and d["ids"] == ids and d["kt"][0] is not None and not any(d["kt"][1:]), d
        assert d["ktab"] == [[p, *IFL.KTAB[p]] for p in ids] + [[0, 0, 0]] * (IFL.MAX_KTAB + 1 - len(ids)), d["ktab"]
        assert d["size"] == 940 and (d["md5"] == LITE_FILTER_MD5) == (ids == two), (on, env, d["md5"])
        assert d["lite_ok"] == {}, "the lite filter has no word left for the FN6c step"
        assert d["cross"] == {"lite_as_full": "refused", "full_as_lite": "refused", "other_as_lite": "refused"}, d["cross"]


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)


if __name__ == "__main__":
    main()
