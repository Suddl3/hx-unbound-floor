#!/usr/bin/env python3
"""The NAM Full cycles meter (fn_meter.py) proved in the simulator: image L (both slots) and F0L 13 / 14, each with a
NAM A2 Lite on a full capture, a NAM Lite 16 on a 16-layer capture and a NAM Lite 14 on a 14-layer capture.
Offline; writes only the --out json.

Per Lite code (image L also a NAM Pedal block), the release build and the metered build (the same builder, NAM_FN_METER off / on, rig bounds) run the
same calls (same inputs, registers, DMA model, captures, knobs) side by side, and per call:
  SAME    every data word the call leaves in memory is the release run's, but DCNT (the meter's start word) and the
          output buffer: the metered code does the release's work, word for word;
  FRAME   the metered output is the v4 frame: field 0 = 16384, field 1 = -(window / 8) with the window the metered
          call's own EMUCLK span, field 2 = (I0 - 0x80000) / 16, field 3 = -(I8 / 64), field 4 = the idle word's
          value x 100 (the rig sets it), field 7 = -(slot x 8), every field in both samples;
  WINDOW  the metered window = the release call's (from METER_ENTRY's first instruction to x_idle, counted on the
          release run) + fn_meter.WINDOW_OVERHEAD, call for call;
  DECODE  meter_read.py's decoder, on the metered outputs played at gain 0.7, reads back each run's median
          cycles, slot, DSP load and the gain;
  COST    the release run's instructions per call (whole call and the window) by block kind (the simulator counts
          instructions; the unit's cycles are higher: memory stalls, which is what the unit reading is for).
Image L's code is built as the images step builds it (fn6a_images.build_lite, insured, FN_LITE_LAYOUT +
FN_IMAGE_L_FLAGS); F0L's as fn6b_f0l.build_variant packs it, loaded from its grow image (the stubs from the tail's
words, Block 1) as lite_pool_proof's f0l case loads it.

usage: fn_meter_proof.py [--out PATH]               (each part in a child with its kernel flags)
       fn_meter_proof.py --part imageL|f0l --out PATH
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
IDLE_VALUE = 45.25                       # what the rig puts in the stock idle word: field 4 must read 4525


def part_env(part):
    import build_floor2 as bf2
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    env.update(bf2.FN_LITE_LAYOUT, NAM_MAX_BLOCKS="16", NAM_LITE_POOL="1")
    env.update(bf2.FN_IMAGE_L_FLAGS if part == "imageL" else bf2.FN_F0L_FLAGS)
    return env


# ------------------------------------------------------------------ the call script
def captures(n5):
    """{IR slot: weights}: 1 a full capture, 13 a 16-layer one, 14 a 14-layer one (test_nam_layers.light)."""
    import test_nam_layers as tl
    nm, nl, npk = n5.nm, n5.nam_lite, n5.nam_pack
    w = nl.placeholder()
    return {1: w, 13: tl.light(nm.variant(w, 5), 16, nl, npk), 14: tl.light(nm.variant(w, 6), 14, nl, npk)}


# (label, instance index, P_LIM limit n (LIM_TAG | n: 0 = NAM A2 Lite), IR slot, calls)
SCRIPT_L = [("A2 Lite", 0, 0, 1, 24), ("Lite 16", 1, 16, 13, 24), ("A2 Lite", 0, 0, 1, 8), ("Lite 14", 1, 14, 14, 24),
            ("Lite 16", 0, 16, 13, 24), ("Pedal", 2, "P", 11, 24)]           # ("P": the NAM Pedal block, PED_TAG)
PEDAL_SLOT = 11
SCRIPT_F = [("A2 Lite", 0, 0, 1, 24), ("Lite 16", 0, 16, 13, 24), ("Lite 14", 0, 14, 14, 24)]


def pedal_ir(n5):
    """A NAM Pedal capture's IR words (test_nam_layers' pedal model)."""
    import nam_pedal as npd
    import test_nam_pedal as tp
    coefs = tp.pedal_model()
    e = 0
    while max(abs(x) for x in coefs) / 2.0 ** e > 15.5:
        e += 1
    head = [0.5, -0.5, float(n5.nm.C), 2.0 ** e, npd.PED_N / 1024.0, 0.0, 0.0, 0.0]
    ir = [n5.nam_pack.f2b(x) for x in head + [x / 2.0 ** e for x in coefs]]
    return ir + [0] * (2048 - len(ir))


def decode_check(met, insts, gain=0.7):
    """DECODE: meter_read.py's decoder on the metered outputs (each kind and instance's steady calls in a row,
    played at `gain`, as float32 like the USB capture) reads back the window, the slot, the load and the gain."""
    import numpy as np
    import ssim
    import meter_read as MR
    bad, got = [], {}
    for key in sorted({(r["kind"], r["inst"]) for r in met}):
        rows = [r for r in met if (r["kind"], r["inst"]) == key and r["n"] >= 6]
        ch = np.array([ssim.b2f(x) * gain for r in rows for x in r["out"]], dtype=np.float32)
        res = MR.report_frames(ch, "fn") or {}
        i0 = insts[key[1]].i0 & ~0xF
        d = next((x for a, x in res.items() if abs(a - i0) <= 48), None)
        want = float(np.median([(r["window"] >> 3) << 3 for r in rows]))
        if not d or abs(d["median"] - want) > 16 or abs(d["load"] - (100 - IDLE_VALUE)) > 0.02 or \
                d["slots"] != sorted({r["slot"] for r in rows}) or abs(d["gain"] - gain) > 1e-3:
            bad.append(f"decode {key}: {d}, want median {want}, load {100 - IDLE_VALUE}, I0 {i0:#x}")
        got[f"{key[0]} / inst {key[1]}"] = d and {k: v for k, v in d.items() if k != "i0"}
    return bad, got


class Hook:
    """Instructions between two PMs per call: METER_ENTRY's site and x_idle (counted before each executes)."""

    def __init__(self, sim, entry, exit_):
        self.sim, self.entry, self.exit, self.t = sim, entry, exit_, {}
        step0 = sim.step

        def step():
            if sim.pc == entry:
                self.t["e"] = sim.cycles
            elif sim.pc == exit_:
                self.t["x"] = sim.cycles
            return step0()
        sim.step = step

    def take(self):
        t, self.t = self.t, {}
        return t["x"] - t["e"]


def run(rig, insts, script, sites, n5, label_slot, skip):
    """The script on the rig -> [dict per call] (output, whole call, window, a digest of the memory after it but the
    words `skip` names)."""
    import hashlib
    import random
    import ssim
    nm = n5.nm
    sim = rig.sim
    for slot, w in captures(n5).items():
        nm.set_ir(sim, slot, n5.nam_lite.ir_samples(w, None))
    if n5.PEDAL:
        nm.set_ir(sim, PEDAL_SLOT, pedal_ir(n5))
    sim.wr(0xC3B9B, ssim.f2b(IDLE_VALUE))
    hook = Hook(sim, *sites)
    rnd = random.Random(11)
    out = []
    for name, k, lim, slot, n in script:
        inst = insts[k]
        if lim == "P":
            import nam_pedal as npd
            sim.wr(inst.i0 + npd.P_LIM, npd.PED_TAG)
        else:
            sim.wr(inst.i0 + n5.P_LIM, n5.LIM_TAG | lim)
        inst.knobs(model=slot)
        for c in range(n):
            o = inst.call([ssim.f2b(rnd.uniform(-0.5, 0.5)) for _ in range(16)], f"{name} {c}")
            out.append(dict(kind=name, inst=k, n=c, out=o, whole=rig.cycles[-1][1], window=hook.take(),
                            mem=hashlib.sha256(repr(sorted((a, x) for a, x in sim.dm.items() if not skip(a)))
                                               .encode()).hexdigest(), slot=label_slot(inst)))
    return out


def frame(o):
    import ssim
    v = [round(ssim.b2f(x) * 32768) for x in o]
    return [v[2 * k] for k in range(8)], all(v[2 * k] == v[2 * k + 1] for k in range(8))


def compare(rel, met, insts, overhead):
    """SAME / FRAME / WINDOW per call; COST from the release run."""
    bad = []
    for a, b in zip(rel, met):
        tag = f"{a['kind']} #{a['n']} (inst {a['inst']})"
        if a["mem"] != b["mem"]:
            bad.append(f"{tag}: the memory after the call differs")
        f, pairs = frame(b["out"])
        inst = insts[a["inst"]]
        want = [16384, -(b["window"] >> 3), (inst.i0 - 0x80000) >> 4, -(inst.i8 >> 6), round(IDLE_VALUE * 100),
                f[5], f[6], -(b["slot"] * 8)]
        if not pairs or f != want:
            bad.append(f"{tag}: frame {f} (pairs {pairs}), want {want}")
        if b["window"] != a["window"] + overhead:
            bad.append(f"{tag}: metered window {b['window']} != release {a['window']} + {overhead}")
    return bad


def cost(rel):
    """Release instructions per call by kind: steady calls (each kind's run after its first 6 calls)."""
    out = {}
    for kind in sorted({r["kind"] for r in rel}):
        rows = [r for r in rel if r["kind"] == kind and r["n"] >= 6]
        w = sorted(r["window"] for r in rows)
        h = sorted(r["whole"] for r in rows)
        out[kind] = dict(calls=len(rows), window_median=w[len(w) // 2], window_max=w[-1], whole_median=h[len(h) // 2],
                         whole_max=h[-1], outside_window=h[len(h) // 2] - w[len(w) // 2])
    return out


# ------------------------------------------------------------------ image L
def code_of(asm, n5):
    secs, syms = n5.nf.sasm.assemble(asm, "lite.asm")
    return {s.addr + k: w for s in secs if s.kind == "pm" for k, w in enumerate(s.words)}, syms


def call_sites(off, on, syms_on):
    """(METER_ENTRY's first instruction, x_idle) as PM addresses: the two instructions the metered build changes in
    the release's code (its CALL sites), the later one x_idle."""
    diff = sorted(p for p in off if on.get(p) != off[p])
    assert len(diff) == 2 and diff[1] == syms_on["X_IDLE"], [hex(p) for p in diff]
    return diff[0], diff[1]


def part_image_l():
    import fn6a_images as FI
    import fn6b_images as B6
    import fn_meter as FM
    RL, n5 = FI.RL, FI.n5
    nm = n5.nm
    assert n5.PEDAL and n5.LAYERS and n5.PAIR and n5.NOSENT, "not image L's kernel flags"
    nm.MAX_STEADY = 60000
    builds = {}
    for m in ("off", "on"):
        os.environ.pop(FM.ENV, None)
        if m == "on":
            os.environ[FM.ENV] = "1"
        asm, lay, _info = FI.build_lite(B6.FULL_END, "insured", inst_bounds=n5.RIG_BOUNDS)
        builds[m] = (asm, lay) + code_of(asm, n5)
    os.environ.pop(FM.ENV, None)
    sites = call_sites(builds["off"][2], builds["on"][2], builds["on"][3])
    mt = builds["on"][1].fn_meter
    dcnt = builds["on"][1].b3 + 14
    skip = lambda a: a == dcnt or 0xB8100 <= a < 0xB8110 or mt["nw"] <= a < mt["spare"][1]      # noqa: E731
    runs = {}
    for m in ("off", "on"):
        asm, lay = builds[m][:2]
        nm.REP = lay.rep
        with FI.fn6_regions():
            rig = RL.Rig6(asm, lay, seed=3)
            insts = [rig.inst("A", 0), rig.inst("B", 1), rig.inst("P", 2)]
            for i in insts:
                i.knobs(model=1)
            runs[m] = run(rig, insts, SCRIPT_L, sites, n5, lambda inst: rig.sim.rd(inst.i0 + nm.P["P_SLOT"]) & 7, skip)
    lay = builds["on"][1]
    bad = compare(runs["off"], runs["on"], insts, FM.WINDOW_OVERHEAD)
    dbad, dec = decode_check(runs["on"], insts)
    return dict(calls=len(runs["on"]), bad=bad + dbad, decoded=dec, cost=cost(runs["off"]), sites=[hex(p) for p in sites],
                slots=sorted({(r["inst"], r["slot"]) for r in runs["on"]}),
                stub=dict(pm=hex(mt["pm"]), nw=hex(mt["nw"]), n=mt["n"]), spare=lay.report()["spare"])


# ------------------------------------------------------------------ F0L
def part_f0l():
    import lite_pool_proof as LP
    import fn6b_f0l as F
    import fn6b_images as B6
    import fn_meter as FM
    n5, nm, L = F.n5, F.nm, F.L
    assert n5.LAYERS and not n5.PEDAL and n5.PAIR, "not F0L's kernel flags"
    nm.MAX_STEADY = 60000
    ks = F.kernel_syms()
    F.word_of = lambda a: 0              # (no image F: the sim loads only the grow image's code and tail, as LP's)
    out = {}
    for x in (13, 14):
        runs, vs = {}, {}
        for m in ("off", "on"):
            os.environ.pop(FM.ENV, None)
            if m == "on":
                os.environ[FM.ENV] = "1"
            v = F.build_variant(x, B6.KINDS, B6.ADOPT_SRC, tables_base=B6.TABLES_BASE[x], inst_bounds=n5.RIG_BOUNDS,
                                ks=ks)
            vs[m] = v
            img, src = F.grow_image(v, ks)
            lo, hi = v["chunk"]
            nm.REP = v["lay"].rep
            with F._Regions(lo):
                rig = LP._F0LRig.get()(v["asm"], v["lay"], seed=5)
            sim, code = rig.sim, F.code_words(v)
            pms = [p for _n, _b, a, k in v["runs"] for p in range(a, a + k)]
            if v.get("fn_meter"):
                pms += [p for a, k in v["fn_meter"]["sections"] for p in range(a, a + k)]
            for p in pms:                # every instruction decoded from the grow image's normal words (stubs too)
                _w, ws = F.pair_words(p)
                ins = L.unpack48([img.get(w, 0) for w in ws])[p & 1]
                if p in code:
                    assert ins == code[p] == sim.pm[p], f"F0L{x}: the grow image's instruction at {p:#x}"
                sim.pm[p] = ins
            for a in range(F.TAIL0, v["tail"]["END"]):
                sim.dm[a] = img[a]
            for k in range(F.COPY_N):
                sim.dm[lo + k] = src[k]
            LP.f0l_models(sim)
            inst = rig.inst("F", 0)
            inst.knobs(model=1)
            syms = v["syms"]
            if m == "off":
                code_off = code
            else:
                sites = call_sites(code_off, code, syms)
            runs[m] = (rig, inst)
        # (the sites are known only once both are built: run both now, the release first)
        res = {}
        os.environ.pop(FM.ENV, None)
        mt = vs["on"]["fn_meter"]
        pads = [(nw, nw + (k + 1) // 2 * 3) for nw, k in ((F.nw_of_pm(a), k) for a, k in mt["sections"])]
        dcnt = vs["on"]["lay"].b3 + 14
        skip = lambda a: a == dcnt or 0xB8100 <= a < 0xB8110 or any(p0 <= a < p1 for p0, p1 in pads)   # noqa: E731
        for m in ("off", "on"):
            rig, inst = runs[m]
            runs[m] = run(rig, [inst], SCRIPT_F, sites, n5, lambda i, sim=rig.sim: sim.rd(i.i0 + nm.P["P_SLOT"]) & 7, skip)
        bad = compare(runs["off"], runs["on"], [inst], FM.WINDOW_OVERHEAD)
        dbad, dec = decode_check(runs["on"], [inst])
        res.update(calls=len(runs["on"]), bad=bad + dbad, decoded=dec, cost=cost(runs["off"]),
                   stub=dict(sections=[(hex(a), k) for a, k in mt["sections"]], pads=[(hex(a), hex(b)) for a, b in pads],
                             jumps=mt["jumps"]))
        out[f"F0L{x}"] = res
    return out


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else os.path.join(HERE, "fn_meter_proof.json")
    if "--part" in argv:
        part = argv[argv.index("--part") + 1]
        t = time.time()
        res = part_image_l() if part == "imageL" else part_f0l()
        res = dict(part=part, seconds=round(time.time() - t), result=res)
        json.dump(res, open(out, "w"), indent=1, default=str)
        return 0
    allres, ok = {}, True
    procs = {}
    for part in ("imageL", "f0l"):
        o = out + f".{part}"
        procs[part] = (subprocess.Popen([sys.executable, __file__, "--part", part, "--out", o], env=part_env(part),
                                        cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), o)
    for part, (p, o) in procs.items():
        log = p.communicate()[0]
        if p.returncode:
            print(f"{part}: FAILED\n{log[-3000:]}")
            ok = False
            continue
        allres[part] = json.load(open(o))
        os.remove(o)
    json.dump(allres, open(out, "w"), indent=1, default=str)
    for part, r in allres.items():
        items = r["result"].items() if part == "f0l" else [("image L", r["result"])]
        for name, x in items:
            print(f"{name}: {x['calls']} calls, {'PASS' if not x['bad'] else 'FAIL'}"
                  + "".join(f"\n  {b}" for b in x["bad"][:6]))
            for kind, c in x["cost"].items():
                print(f"  {kind:8} release window median {c['window_median']:,} (max {c['window_max']:,}), whole call "
                      f"{c['whole_median']:,}; outside the window {c['outside_window']}")
            ok = ok and not x["bad"]
    print(f"wrote {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
