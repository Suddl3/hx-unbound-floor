#!/usr/bin/env python3
"""Image L's two slots at 190 and at 192 words a slot. No device; one test reads the page's NAM Full image.

A slot is 190 words in the default and the NAM_PAIR kernels and 192 under NAM_PEDAL / NAM_LAYERS (the pedal pair /
the layer-count pair). The slots always start at 0xB7098, the first word of the H4 tail common to both DSPs (DSP 1's
H4 cursor: stock's heap below it is allocated on DSP 1), and run 2 x the slot size: to 0xB7214 or 0xB7218. Chains F and L
carry that span as their H4 run (380 / 384 words); everything else in the plan follows from the sizes.

- test_slot_span_rule: fn6a_images.slot_span for 190 / 192 (other sizes refused); the span starts at DSP 1's H4 cursor
  and stage.3's first word, and ends inside stage.3, inside the F0L persistent words and the grow's tail run, below
  F0L's REP word (0xB734C) and the island's H4 data.
- test_default_and_pair_slots: the default kernel and NAM_PAIR + NAM_NOSENT keep 190-word slots: image L plain and
  insured at 0xB7098..0xB7214, an H4 run of 380 words in both chains, the append ending at 0x29E613.
- test_pedal_layers_image_l: NAM_PEDAL + NAM_LAYERS (+ NAM_PAIR + NAM_NOSENT): image L plain and insured pass
  image_l's asserts with 192-word slots at 0xB7098..0xB7218. In the plan both H4 runs are 384 words, K_F / K_L / K_F0L14
  are unchanged (the Full kernel's Entry 2 holds them), and the append is 8 words longer. The chains pass
  fn6a_island.check_chains, and the round trip F -> L -> F (x1, x20) over a synthetic power-on image leaves 0 words
  different. Those variables are the NAM Full builds' image L (build_floor2.FN_LITE_LAYOUT + FN_IMAGE_L_FLAGS), and
  what the built kernels show (fn6a_images.kernel_flags) is what the build expects of image L
  (build_floor2.kernel_flags_want): the pedal's tag, the layer end and 192-word slots.
- test_pedal_layers_kernel_check: KernelCheck (bit-exact, the rig bounds) on the insured image L under those flags.
- test_checked_image_l_is_the_pages: the image L that check ran on is the one in the page's NAM Full build (fn_release_image):
  its words, as Blob 0's append holds them, are in the image's Entry 5, once. Skipped without HX_FN_IMAGE / HX_FLOOR_HXF.
- test_pins_and_anchors: the layout pins (fn6_relink.PIN) and the insurance's anchors (fn6a_images.INS_PATCHES) each
  kernel gets: the default's and NAM_PAIR's unchanged; under NAM_PEDAL / NAM_LAYERS LB in R3, OUTBUF and WCH1 in R3B,
  the entry anchored on the pedal's packed entry and the exit on that source's L zeroes and SAVE word; 4 instructions
  in every one.
- test_blob0_rows: Blob 0's layout for both slot sizes (fn6a_island.IMAGE_L_SLOT, set in the child): the 190 row is
  the literal layout; the 192 row has image L's tables end, FN6a's append end and every FN6b item 8 words higher, the
  kinds K_F / K_L / K_F0L14 and FN6b's size unchanged, image L's tables still below K_F. fn6b_island's K_F0L13 literal
  agrees with fn6b_images in a clean child (check_k_f0l13_b1) and FN6a's plan with the row (fn6a_items), in both.
  The image L built under NAM_PEDAL + NAM_LAYERS is the 192 row's: its tables end and slots.
- test_slot_selector: the row a process takes (fn6a_island.IMAGE_L_SLOT): 192, 190 in the Full-only fallback
  (NAM_FN_FULL_ONLY=1), and FN_IMAGE_L_SLOT before either (the value build_floor2 --full hands its stages; another size
  refused). build_floor2.image_l_slot gives the same sizes from image L's switch constant, and --full's
  environment handling removes the caller's FN_IMAGE_L_SLOT.

The children use the module's own pins and anchors: nothing is patched in but, in test_blob0_rows, the slot-size
row.

    python test_fn_slot192.py"""
import json
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PY = sys.executable
import build_floor2 as B2  # noqa: E402

TB = 0x29B495                       # Full's table end: image L's tables base in the FN builds
PAIR = {"NAM_PAIR": "1", "NAM_NOSENT": "1"}
PEDAL_LAYERS = dict(PAIR, NAM_PEDAL="1", NAM_LAYERS="1")
F0L_REP = 0xB734C                   # F0L's REP word (DSP 0's tail)


def run_child(code, **env_extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    env.update(PYTHONUTF8="1", NAM_LITE_POOL="1", **env_extra)
    r = subprocess.run([PY, "-c", code, HERE], env=env, cwd=HERE, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-4000:]
    line = [x for x in r.stdout.splitlines() if x.startswith("OUT ")]
    assert line, r.stdout[-2000:]
    return json.loads(line[-1][4:])


_IMPORT = r"""
import fn6a_images as FI
RL, n5 = FI.RL, FI.n5
"""

_IMAGES = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
""" + _IMPORT + r"""
import fn6a_island as ISL
TB = %d
out = dict(flags=[n5.PAIR, n5.NOSENT, n5.PEDAL, n5.LAYERS])
for variant in ("plain", "insured"):
    try:
        li = FI.image_l(TB, variant)
    except AssertionError as e:
        out[variant] = dict(error=str(e)[:300])
        continue
    lay, slots = li["lay"], li["slots"]
    plan = FI.blob0_plan_a(TB, li["tables_end"], slots)
    h4 = sorted(a for a in li["img"] if FI.H4_TAIL_DSP0[0] <= a < FI.H4_TAIL_DSP0[1])
    d = dict(slot_size=lay.slot_size, slots=list(slots), slot=list(lay.slot), tables_end=li["tables_end"],
             h4_is_slots=h4 == list(range(*slots)), free_h4=list(lay.rg.free["H4"]),
             kinds=[plan["K_F"], plan["K_L"], plan["K_F0L"]], end=plan["end"], append=plan["append_words"],
             runs={k: [(r[0], r[1], r[2]) for r in v] for k, v in plan["runs"].items()},
             images=[plan["segments"]["image_F"][1], plan["segments"]["image_L"][1]])
    if variant == "insured":
        # a synthetic power-on image (every run word and slot word covered; the slots 0, as stock's zero fill),
        # image F / L with their sentinels, the append, the chain checks and the round trips
        boot = {a: (a * 2654435761) & 0xFFFFFFFF for x, y in FI.RUNS.values() for a in range(x, y)}
        boot.update({a: 0 for a in range(*slots)})
        img_f, _unc = FI.image_f_a(boot, slots)
        img_f[ISL.SENT] = boot[ISL.SENT] = plan["K_F"]
        img_l = dict(li["img"])
        img_l[ISL.SENT] = plan["K_L"]
        words = FI.blob0_append_a(plan, li["tables"], img_f, img_l)
        runs = {k: plan["runs"][k] for k in ("F", "L")}
        ISL.check_chains(runs, plan["K_F"], plan["K_L"], img_f, img_l, lay.rg.free["R2"], lay.rg.free["H4"])
        mem = FI.apply_chain(dict(img_f), plan, words, "L")
        d["chain_l_exact"] = all(mem[a] == v for a, v in img_l.items())
        d["round_trip"] = [len(FI.round_trip_a(plan, words, img_f, boot, slots, trips=t)[1]) for t in (1, 20)]
        ic = [w for j, w in enumerate(ISL.chain_words(plan["runs"]["L"], plan["scr"])) if j %% 6 == 3][:FI.NT]
        d["chain_l_ic"] = ic
        d["keep_open"] = FI.fn6b_keep_open(img_f, img_l, slots, boot)["h4_image_l"][1]
        d["ins"] = [li["info"]["added_instructions"], li["info"]["l6save"]]
    d["spare"] = {r: lay.rg.free[r][1] - lay.rg.free[r][0] for r in ("R3", "R3B", "R1", "R2")}
    d["kernel_flags"] = FI.kernel_flags(li)
    out[variant] = d
print("OUT " + json.dumps(out))
""" % TB


def test_slot_span_rule():
    code = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import fn6a_images as FI, fn6b_island as BI, fn1_layout as L1
st = L1.pack("fn1")
s3 = (st.addr["stage.3"], st.addr["stage.3"] + st.size["stage.3"])
out = dict(spans={n: list(FI.slot_span(n)) for n in (190, 192)}, base=FI.SLOT_BASE, cursor=L1.H4_TAIL[0], stage3=s3,
           persist=list(BI.tail_layout()["PERSIST"]), tail_run=list(BI.tail_layout()["RUN"]), h4d=BI.H4D,
           tail0=BI.TAIL[0])
bad = {}
for n in (188, 191, 194):
    try:
        FI.slot_span(n)
        bad[n] = "accepted"
    except AssertionError:
        bad[n] = "refused"
out["bad"] = bad
print("OUT " + json.dumps(out))
"""
    d = run_child(code)
    assert d["spans"] == {"190": [0xB7098, 0xB7214], "192": [0xB7098, 0xB7218]}, d["spans"]
    assert d["bad"] == {"188": "refused", "191": "refused", "194": "refused"}, d["bad"]
    base = d["base"]
    assert base == d["cursor"] == d["stage3"][0] == 0xB7098, "the slots start at DSP 1's H4 cursor / stage.3's start"
    tail_end = d["tail_run"][0] + d["tail_run"][1]
    for n, (lo, hi) in d["spans"].items():
        assert lo == base and hi <= d["stage3"][1], f"{n}: the slots leave stage.3 (DSP 1's per-call scratch)"
        assert d["tail0"] <= lo and hi <= d["persist"][1] <= tail_end, f"{n}: the slots leave the F0L persistent words"
        assert hi <= F0L_REP and hi <= d["h4d"], f"{n}: the slots reach F0L's REP word or the island's H4 data"


def test_default_and_pair_slots():
    for env in ({}, PAIR):
        d = run_child(_IMAGES, **env)
        for variant in ("plain", "insured"):
            v = d[variant]
            assert "error" not in v, (env, variant, v)
            assert v["slot_size"] == 190 and v["slots"] == [0xB7098, 0xB7214] and v["h4_is_slots"], (env, variant, v)
            assert v["kinds"] == [0x29BFA0, 0x29BFD1, 0x29BFFB] and v["end"] == 0x29E613, (env, variant, v)
            assert [r[1:] for r in v["runs"]["F"]] == [r[1:] for r in v["runs"]["L"]]
            assert v["runs"]["L"][0] == ["H4", 0xB7098, 380] and v["images"] == [4855, 4855], v
        assert d["insured"]["round_trip"] == [0, 0] and d["insured"]["chain_l_exact"], d["insured"]
        assert d["insured"]["chain_l_ic"][0] == 380 and d["insured"]["keep_open"] == 380
        for variant in ("plain", "insured"):                   # (the Full-only fallback's image L: no switch)
            assert d[variant]["kernel_flags"] == B2.kernel_flags_want({}), (env, variant, d[variant]["kernel_flags"])


def test_pedal_layers_image_l():
    assert PEDAL_LAYERS == dict(B2.FN_LITE_LAYOUT, **B2.FN_IMAGE_L_FLAGS), "not the NAM Full builds' image L"
    assert B2.FN_F0L_FLAGS == {"NAM_LAYERS": "1"} and B2.fn_kernel_flags("image_l", {"NAM_FN_FULL_ONLY": "1"}) == {}
    want = B2.kernel_flags_want(B2.FN_IMAGE_L_FLAGS)
    assert want == dict(PEDAL=True, LAYERS=True, PED_TAG=True, S_LEND=True, SLOT=192), want
    d = run_child(_IMAGES, **PEDAL_LAYERS)
    assert d["flags"] == [True, True, True, True], d["flags"]
    for variant in ("plain", "insured"):
        v = d[variant]
        assert "error" not in v, (variant, v)
        assert v["kernel_flags"] == want, (variant, v["kernel_flags"])     # the echo's "on" side, as built
        assert v["slot_size"] == 192 and v["slots"] == [0xB7098, 0xB7218] and v["slot"] == [0xB7098, 0xB7158], v
        assert v["h4_is_slots"] and v["free_h4"][0] == 0xB7218, v
        # Entry 2's words: K_F / K_L (the island's kinds) and K_F0L14 (GROWK's boot value) do not move
        assert v["kinds"] == [0x29BFA0, 0x29BFD1, 0x29BFFB], [hex(k) for k in v["kinds"]]
        assert v["runs"]["L"][0] == ["H4", 0xB7098, 384] and v["runs"]["F"][0] == ["H4", 0xB7098, 384], v["runs"]
        assert [r[1:] for r in v["runs"]["F"][1:]] == [r[1:] for r in v["runs"]["L"][1:]] == \
            [[0x9B6C1, 512], [0x9B960, 255], [0xE729A, 3430], [0xE6634, 278]], v["runs"]
        assert v["images"] == [4859, 4859] and v["end"] == 0x29E613 + 8, (v["images"], hex(v["end"]))
        assert v["tables_end"] == 0x29BF99, hex(v["tables_end"])       # the 192 row's LITE_END (test_blob0_rows)
    ins = d["insured"]
    assert ins["round_trip"] == [0, 0] and ins["chain_l_exact"], ins
    assert ins["chain_l_ic"] == [384, 512, 255, 3430, 278] and ins["keep_open"] == 384, ins
    assert ins["ins"] == [4, 0x9B8B1], ins["ins"]                       # the insurance: 4 instructions, L6SAVE in R3
    assert ins["spare"] == {"R3": 16, "R3B": 45, "R1": 117, "R2": 50}, ins["spare"]     # (R3's 16: L6SAVE the first)


def test_pedal_layers_kernel_check():
    code = r"""
import json, sys, time
sys.path.insert(0, sys.argv[1])
""" + _IMPORT + r"""
t = time.time()
ok, res, _k = FI.kernel_check(%d, "insured")
out = dict(ok=ok, secs=round(time.time() - t), slot=FI.RL.relinked(%d)[1].slot_size)
out["res"] = res if isinstance(res, str) else {k: str(v) for k, v in res.items()}
print("OUT " + json.dumps(out))
""" % (TB, TB)
    d = run_child(code, **PEDAL_LAYERS)
    print("  KernelCheck insured (PEDAL + LAYERS):", d["ok"], d["secs"], "s", d["res"])
    assert d["slot"] == 192 and d["ok"], d


_WORDS = r"""
import struct, sys
sys.path.insert(0, sys.argv[1])
""" + _IMPORT + r"""
import fn6a_island as ISL
TB = %d
li = FI.image_l(TB, "insured")
slots = li["slots"]
plan = FI.blob0_plan_a(TB, li["tables_end"], slots)
boot = {a: 0 for x, y in FI.RUNS.values() for a in range(x, y)}
boot.update({a: 0 for a in range(*slots)})
img_f, _unc = FI.image_f_a(boot, slots)                  # (image F: made up; only image L's words are read)
img_l = dict(li["img"])
img_l[ISL.SENT] = plan["K_L"]
words = FI.blob0_append_a(plan, li["tables"], img_f, img_l)
at, n = plan["segments"]["image_L"]
at -= min(words) if isinstance(words, dict) else plan["full_end"]
words = [words[a] for a in sorted(words)] if isinstance(words, dict) else list(words)
print("OUT " + '"' + struct.pack("<%%dI" %% n, *words[at:at + n]).hex() + '"')
""" % TB


def test_checked_image_l_is_the_pages():
    import fn_release_image as RI
    try:
        image = RI.page_data(RI.FULL)
    except RI.Missing as e:
        print(f"SKIP test_checked_image_l_is_the_pages: {e}")
        return
    want = bytes.fromhex(run_child(_WORDS, **PEDAL_LAYERS))
    assert len(want) == 4 * 4859 and any(want), len(want)
    sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
    import l6ia
    e = l6ia.parse(image)[5]
    entry5 = image[e["payload_off"]:e["payload_off"] + e["payload_len"]]
    n = max(entry5.count(want), struct.pack(f">{len(want) // 4}I", *struct.unpack(f"<{len(want) // 4}I", want)) in entry5)
    assert n == 1, f"image L as checked is {n} times in the page's Entry 5"


_PINS = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
""" + _IMPORT + r"""
src = n5.kernel_src()
ins = FI.insured_src(src, 0x9B800)
out = dict(pin={k: v for k, v in RL.PIN.items()}, anchors=[src.count(a) for a, _b in FI.INS_PATCHES],
           patches=[[a, b] for a, b in FI.INS_PATCHES], default=FI.INS_PATCHES == (FI.INS_ENTRY, FI.INS_MIX, FI.INS_EXIT),
           l6=[ins.count("DM(L6SAVE) = L6;"), ins.count("L6 = 0;"), ins.count("L6 = DM(L6SAVE);"), ins.count("L5 = 0;")
               - src.count("L5 = 0;")],
           order=ins.index("DM(L6SAVE) = L6;") < ins.index("L6 = 0;") < ins.index("L6 = DM(L6SAVE);")
           < ins.index("RTS (LR)"))
print("OUT " + json.dumps(out))
"""
PIN_DEFAULT = dict(SLOT0=["H4"], SLOT1=["H4"], OUTBUF=["R3"], FTAB=["R3"], RCH0=["R3B"], RCH1=["R3B"], IN=["R3B"],
                   **{k: ["R2"] for k in ("SAVE", "X", "HS", "FLAGREP", "FCH0", "FCH1", "LCH", "WADDR")},
                   **{k: ["R1"] for k in ("SB", "LB", "JOBS", "WCH0", "SLOTTAB")})
PIN_PAIR = dict(PIN_DEFAULT, WCH1=["R3"], WCH0=["R3B"], SLOTTAB=["R3B"])


def test_pins_and_anchors():
    for env, pin, default in (({}, PIN_DEFAULT, True), (PAIR, PIN_PAIR, True),
                              (PEDAL_LAYERS, dict(PIN_PAIR, LB=["R3"], OUTBUF=["R3B"], WCH1=["R3B"]), False),
                              (dict(PAIR, NAM_PEDAL="1"), dict(PIN_PAIR, LB=["R3"], OUTBUF=["R3B"], WCH1=["R3B"]), False),
                              ({"NAM_PEDAL": "1", "NAM_LAYERS": "1"}, dict(PIN_DEFAULT, LB=["R3"], OUTBUF=["R3B"]), False)):
        d = run_child(_PINS, **env)
        assert d["pin"] == pin, (env, d["pin"])
        assert d["anchors"] == [1, 1, 1] and d["default"] is default, (env, d["anchors"], d["default"])
        assert d["l6"] == [1, 1, 1, 1] and d["order"], (env, d["l6"])      # save, zero, restore; the mix's L5 = 0
        entry, _mix, exit_ = d["patches"]
        if "NAM_PEDAL" in env:
            assert entry[0].startswith("    L0 = 0; L1 = 0; L2 = 0; L3 = 0; L5 = 0;\n") and "B10 = I1;" in entry[0]
            assert exit_[0].endswith("    B0 = DM(SAVE + 33);\n"), exit_[0]
            assert exit_[0].startswith("    L8 = 0; L9 = 0;\n" if "NAM_LAYERS" in env else "    L8 = 0; L9 = 0; L10 = 0;")


_ROWS = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import fn6a_island as A
A.IMAGE_L_SLOT = %d
import fn6b_images as B, fn6b_island as BI, fn6c_images as C
plan, items = B.fn6a_items()
k = BI.check_k_f0l13_b1()
out = dict(slot=B.IMAGE_L_SLOT, lite_end=B.LITE_END, fn6a_end=B.FN6A_END, slots=list(B.SLOTS), kinds=list(B.KINDS),
           checked=list(k), bi=[BI.K_F0L13_B1, list(BI.KINDS_FN6B)], tables={str(x): v for x, v in B.TABLES_BASE.items()},
           grow={str(x): v for x, v in B.GROW_SRC.items()}, adopt={str(x): v for x, v in B.ADOPT_SRC.items()},
           end=B.FN6B_END, fn6b=B.FN6B_APPEND_WORDS, append=C.APPEND_WORDS, fn6a_append=B.FN6A_APPEND_WORDS,
           headroom=B.HEADROOM, f0l_tables=B.TABLES_WORDS, lite_tables=B.LITE_TABLES_WORDS, plan_end=plan["end"],
           dead_f=plan["segments"]["dead_F"][1], images=[plan["segments"]["image_F"][1], plan["segments"]["image_L"][1]],
           placeholder=list(BI.KINDS_PLACEHOLDER), inputs=B.check_layout_inputs(),
           items=[[n, a, w] for n, a, w in B.items_all()])
print("OUT " + json.dumps(out))
"""
ROW_190 = dict(lite_end=0x29BF91, fn6a_end=0x29E613, slots=[0xB7098, 0xB7214], k13=0x2A2077,
               tables={"13": 0x29E613, "14": 0x29F10F}, grow={"13": 0x29FC0B, "14": 0x2A08A0},
               adopt={"13": 0x2A1535, "14": 0x2A1AD6}, end=0x2A20A1, append=27660, fn6a_append=12670, headroom=54699,
               lite_tables=2812, dead_f=15, images=[4855, 4855])
ROW_192 = dict(lite_end=0x29BF99, fn6a_end=0x29E61B, slots=[0xB7098, 0xB7218], k13=0x2A207F,
               tables={"13": 0x29E61B, "14": 0x29F117}, grow={"13": 0x29FC13, "14": 0x2A08A8},
               adopt={"13": 0x2A153D, "14": 0x2A1ADE}, end=0x2A20A9, append=27668, fn6a_append=12678, headroom=54691,
               lite_tables=2820, dead_f=7, images=[4859, 4859])


def test_blob0_rows():
    got = {}
    for n, row, env in ((190, ROW_190, {}), (192, ROW_192, {}), (192, ROW_192, PEDAL_LAYERS), (190, ROW_190, PAIR)):
        d = got[n] = run_child(_ROWS % n, **env)            # the row never depends on the process's kernel switches
        kinds = [0x29BFA0, 0x29BFD1, row["k13"], 0x29BFFB]
        assert d["slot"] == n and d["kinds"] == d["checked"] == d["bi"][1] == kinds and d["bi"][0] == row["k13"], d
        for k in ("lite_end", "fn6a_end", "slots", "tables", "grow", "adopt", "end", "append", "fn6a_append", "headroom",
                  "lite_tables", "dead_f", "images"):
            assert d[k] == row[k], (n, k, d[k], row[k])
        assert d["plan_end"] == d["fn6a_end"] and d["fn6b"] == 14990 and d["f0l_tables"] == 2812 and d["inputs"]
        assert d["lite_end"] <= kinds[0] and row["k13"] & 0x11 == 0x11                # the tables below K_F; QMASK
        assert d["placeholder"] == [0x29BFA0, 0x29BFD1, 0x29E613 + 2 * 3220 + 2 * 1441, 0x29BFFB]
        its = d["items"]
        assert all(a + w == b for (_n, a, w), (_m, b, _w) in zip(its, its[1:])) and its[-1][1] + its[-1][2] == d["end"]
    # the 192 row = the 190 row with image L's tables + 8 inside the dead words and everything from image F on + 4 / + 8
    a, b = ({n: (x, w) for n, x, w in got[k]["items"]} for k in (190, 192))
    for name in a:
        d_addr, d_words = b[name][0] - a[name][0], b[name][1] - a[name][1]
        want = {"full_table": (0, 0), "tables_L": (0, 8), "pad_F": (8, -8), "chain_F": (0, 0), "pad_L": (0, 0),
                "chain_L": (0, 0), "chain_G14": (0, 0), "image_F": (0, 4), "image_L": (4, 4)}.get(name, (8, 0))
        assert (d_addr, d_words) == want, (name, d_addr, d_words)


_SELECT = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import fn6a_island as A, fn6a_images as FI, fn6b_images as B, fn6b_island as BI
print("OUT " + json.dumps(dict(slot=A.IMAGE_L_SLOT, name=A.IMAGE_L_SLOT_ENV, slots=A.IMAGE_L_SLOTS, fi=FI.IMAGE_L_SLOT,
                               b=B.IMAGE_L_SLOT, lite_end=B.LITE_END, k13=BI.K_F0L13_B1)))
"""


def test_slot_selector():
    import fn6a_island as A
    name = A.IMAGE_L_SLOT_ENV
    assert name == "FN_IMAGE_L_SLOT" and not name.startswith(("NAM_", "FN6")), name      # no stage's filter drops it
    assert A.IMAGE_L_SLOTS == {"release": 192, "full_only": 190}
    for env, slot in (({}, 192), ({"NAM_FN_FULL_ONLY": "1"}, 190), ({"NAM_FN_FULL_ONLY": "0"}, 192), ({name: "190"}, 190),
                      ({name: "192", "NAM_FN_FULL_ONLY": "1"}, 192), ({name: "190", "NAM_FN_OVERLAY": "x"}, 190),
                      ({name: ""}, 192)):
        d = run_child(_SELECT, **env)
        row = ROW_192 if slot == 192 else ROW_190
        assert d["slot"] == d["fi"] == d["b"] == slot and (d["lite_end"], d["k13"]) == (row["lite_end"], row["k13"]), \
            (env, d)
    try:
        run_child(_SELECT, **{name: "191"})
        raise SystemExit("FN_IMAGE_L_SLOT=191 was accepted")
    except AssertionError as e:
        assert "190 or 192" in str(e), str(e)[-600:]
    # the build's value: from image L's switch constant, in the profile; the caller's variable never reaches a build
    assert B2.image_l_slot({}) == B2.kernel_flags_want(B2.FN_IMAGE_L_FLAGS)["SLOT"] == 192
    assert B2.image_l_slot({"NAM_FN_OVERLAY": "x"}) == 192 and B2.image_l_slot({"NAM_FN_FULL_ONLY": "1"}) == 190
    assert name in B2.FN6C_STRAYS


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)


if __name__ == "__main__":
    main()
