#!/usr/bin/env python3
"""FN6c images (I1..I4): FN6c's Entry 5 (Blob 0 append) from the
build's own staged Entry 2 and input stage. Offline; writes no file unless asked.

    python fn6c_images.py --fn6c-append S_IN S_OUT RES.pkl --switches SW    G's step (the build's images step)
    python fn6c_images.py --diff SW                                          fn6c_diff(SW)'s word set, as JSON

SW: "all" (every DSP switch), "none" (FN6b's DSP; NAM_FN6C alone), or names joined by ",": no_poke, tone, flood_ride,
polarity, afb (nam_full2_floor.FN6C_SWITCHES' names; the Needs column is asserted by nam_full2_floor).

What is built. FN6c's DSP edits (KCODE2's POKE hole / ep_tone, the reader dispatch 0xE4CEA, EP0, and with NAM_AFB the
8 MODEL_* immediates in FN_INIT) are Entry 2 boot words inside image F's swap runs (R2 / R1). Image F is generated from
this build's staged Entry 2's power-on words (fn6a_images.image_f_a), and is chain F's source in Blob 0. Everything
else is built from its sources (fn6b_images' pure functions: build_variants, build_append, the chain helpers). The
only image read is the build's own input stage; every check below is the build's own consistency:

  I1  image F == the staged Entry 2's boot words over chain F's runs + the slots (HV sites NOP, strict); every word
      fn6c_diff(switches)["nw"] changes (computed in a stage under FN6B_KERNEL_ENV, never listed by hand; in release
      also the carved runs' words) lies inside image F's runs.
  I2  the append (0x29B495..0x2A20A1; ..0x2A20A9 with 192-word slots in image L): kinds K_F / K_L / K_F0L13 / K_F0L14
      at their places, image L, the F0L13 / F0L14
      table blocks, grow images and adopt sources decoded from the built blob == the variants this build made; Blob 0
      length, append size, the Full table (0x297FDE x 13,495, the input's) and EQ_TAB (0x29B495 x 2,020 ==
      nam_lite.eq_table(), fn6c_tone.check_eq_tab); ep_tone's hole, the reader (FN_PEEK..FN_PASS), EP0 and every
      changed word but the MODEL_* sites outside every grow run (runs_check, on the built symbols).
      The MODEL_* sites, FN_TRIP's hold word, the cap's CALL and fn_cap's words with KCODE's pad (NAM_AFB) lie in
      grow run R1 (DSP 1's KCODE, a dead run on DSP 0): each is F0L code in both variants. The F0L grow images and adopt sources are built on this build's image F (fn6b_f0l.word_of bound to it
      by bind_image_f before the variants are made), with fn6b_f0l.check_image and check_f0l_images on that base.
      The F0L build reads the FN6a kernel's labels (fn6b_f0l.kernel_syms): every label FN6c moves lies in KCODE2's
      hole or EP0's text, the only changed equates are the MODEL_* four (afb) and FLOOD_HOLD (flood_ride), and none of
      them is a label the F0L build or the island's pins read (recorded while the F0L build runs).
  I3  round trips F -> F0L14 -> F0L13 -> L -> F and F0L -> F, x1 / x20, two start states (fn6b_images.round_trips,
      chains applied from the built words): 0 words differ; chain coverage and the grow-chain list.
  I4  the A6 template: the Full table's first word at Entry 5 partition sector 0x101AD + 0xA4, little-endian, 13,495
      words == the input's Full table, computed from the built Entry 5 (and from the archive: template_archive).

Input (G's step): S_IN = the FN6a images step's output (fn6a_images --fn6a-append on FN6c's staged Entry 2: Blob 0
ends with FN6a's append, image F already FN6c's). Runs as a CLEAN stage (fn_run.stage: no FULLNAM module, no NAM_*:
importing nam_full_floor breaks nam_floor5's relink); fn6c_diff runs in a stage of its own, and so does image L insured
(image_l_insured: under image L's kernel switches, --image-l-flags; this stage's environment holds F0L's).
"""
import functools
import hashlib
import json
import os
import pickle
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.environ.setdefault("NAM_MAX_BLOCKS", "16")
import fn6a_images as FI6  # noqa: E402
import fn6b_images as B    # noqa: E402  (pure functions only)
import fn6b_island as BI   # noqa: E402
import fn6b_f0l as F       # noqa: E402
import fn6c_tone as TN     # noqa: E402  (constants and check_eq_tab; no FULLNAM import)

L, pa, l6ia = FI6.L, FI6.pa, FI6.l6ia
BASE = FI6.BLOB0_BASE

# ================================================================== constants
SWITCHES = ("no_poke", "tone", "flood_ride", "polarity", "afb")   # nam_full2_floor.FN6C_SWITCHES (the stage asserts)
FULL_TABLE_BASE = B.FULL_END - FI6.FULL_TABLE_WORDS                # 0x297FDE (the Full table's tables_base)
assert FULL_TABLE_BASE == 0x297FDE
EQ_TAB, EQ_TAB_WORDS = TN.EQ_TAB, TN.EQ_TAB_WORDS                   # 0x29B495 x 2,020 (= FULL_END: image L's tables)
assert EQ_TAB == B.FULL_END
PART5_SECTOR = 0x9110      # Entry 5's eMMC partition: its first sector holds the payload's byte 0 (sharc_ramboot opens
                           # stream 0x282c57ec at 0x9110; A6 found FN6b's table at the sector this gives)
TEMPLATE = (0x101AD, 0xA4)  # the built-in table's place: Entry 5 sector 0x101AD + 0xA4 [verified: unit]
APPEND_WORDS = B.FN6B_END - B.FULL_END                             # 27,660 (FN6a's 12,670 + FN6b's 14,990);
#                                                                    27,668 (12,678 + 14,990) with 192-word slots


def switches(sw=None):
    """{name: bool} over SWITCHES from None (all off), a dict, an iterable of names or a CLI string ("all", "none",
    "a,b")."""
    if sw is None:
        return {n: False for n in SWITCHES}
    if isinstance(sw, str):
        sw = SWITCHES if sw == "all" else () if sw in ("none", "") else [s.strip() for s in sw.split(",") if s.strip()]
    if not isinstance(sw, dict):
        sw = {n: True for n in sw}
    bad = set(sw) - set(SWITCHES)
    assert not bad, f"unknown FN6c switches: {sorted(bad)}"
    return {n: bool(sw.get(n)) for n in SWITCHES}


def sw_key(sw):
    return ",".join(n for n in SWITCHES if sw[n]) or "none"


# ================================================================== fn6c_diff, in a stage (FN6B_KERNEL_ENV)
_DIFF_CHILD = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import nam_full2_floor as N
assert [n for n, _e, _d in N.FN6C_SWITCHES] == json.loads(sys.argv[3]), "fn6c_images.SWITCHES != FN6C_SWITCHES"
d = N.fn6c_diff(json.loads(sys.argv[2]))
ints = lambda s: {k: v for k, v in s.items() if isinstance(v, int)}
print("FN6CDIFF " + json.dumps(dict(switches=d["switches"], tables_base=d["tables_base"], model_base=d["model_base"],
      pm=d["pm"], nw=d["nw"], model_sites=d["model_sites"], trip_hold=d["trip_hold"], cap_call=d["cap_call"], cap=d["cap"],
      dispatch_pm=d["dispatch_pm"],
      syms=ints(d["syms"]),
      base_syms=ints(d["base_syms"]), sizes=d["sizes"], release=d["release"], runs=d["runs"])))
"""


def diff_env():
    """The stage's environment: no NAM_* / FN6* of ours, FN6B_KERNEL_ENV, NAM_MAX_BLOCKS 16, FN6a's Lite tables end.
    It assembles the Full kernel only (the Lite tables end is given): the build's own environment, so without the
    images steps' Lite layout (build_floor2.FN_LITE_LAYOUT) that clean_env carries."""
    import build_floor2 as bf2
    env = {k: v for k, v in FI6.clean_env().items() if not k.startswith("FN6") and k not in bf2.FN_LITE_LAYOUT}
    env.update(bf2.FN6B_KERNEL_ENV, NAM_MAX_BLOCKS="16", FN6A_LITE_TABLES=f"{B.FULL_END:#x}:{B.LITE_END:#x}")
    return env


@functools.lru_cache(maxsize=None)
def _diff(key):
    sw = switches(key)
    import fn_run
    out = fn_run.stage(["-c", _DIFF_CHILD, HERE, json.dumps(sw), json.dumps(list(SWITCHES))], env=diff_env(), cwd=HERE)
    line = [x for x in out.splitlines() if x.startswith("FN6CDIFF ")]
    assert line, f"fn6c_diff: no FN6CDIFF line:\n{out[-2000:]}"
    d = json.loads(line[-1][9:])
    assert d["switches"] == sw, (d["switches"], sw)
    return d


def fn6c_diff(sw):
    """nam_full2_floor.fn6c_diff(sw) (its asserts included), computed in a stage: dict(switches, nw, pm, model_sites,
    dispatch_pm, syms, base_syms, sizes, model_base, tables_base)."""
    return _diff(sw_key(switches(sw)))


# ================================================================== I1: image F
def image_f_fn6c(e2):
    """Image F (chain F's runs + the slots) from FN6c's staged Entry 2: its power-on words; the six HV sites must hold
    NOP already (strict, route B). Returns (image, uncovered, boot)."""
    boot, _t = FI6.boot_of(e2)
    img, unc = FI6.image_f_a(boot, B.SLOTS)
    sites, nop, _w = B.hv_info()
    B.check_hv_image_f(img, sites, nop)
    return img, unc, boot


def bind_image_f(img_f, boot):
    """fn6b_f0l.word_of bound to this build's image F: the power-on word over chain F's runs and the slots, else the
    boot word, else 0. The F0L grow images and adopt sources are built on this base (bind before variants())."""
    F.word_of = lambda a: img_f[a] if a in img_f else boot.get(a, 0)


def carve_words(d):
    """The release build's carved words: the normal words of fn6c_diff's three runs (d["runs"]: the reader, POKE,
    pk_tgt; nam_full2_floor.carve_runs), which the release kernel fills; none in the debug build (d["release"] false)."""
    if not d.get("release"):
        return set()
    return set().union(*(pm_words(lo, hi) for lo, hi in d["runs"].values()))


def check_image_f(img_f, nw):
    """I1: every word in nw (fn6c_diff's changed words, with the carved runs' in release) is a word of image F's runs,
    never the slots. Returns dict(words, per run counts)."""
    out = sorted(set(nw) - set(img_f))
    assert not out, f"I1: {len(out)} changed boot words outside image F's runs, first {[hex(a) for a in out[:4]]}"
    runs = dict(FI6.RUNS, slots=B.SLOTS)
    per = {r: sum(1 for a in nw if lo <= a < hi) for r, (lo, hi) in runs.items()}
    assert sum(per.values()) == len(nw) and per["slots"] == 0
    return dict(words=len(nw), per_run={r: n for r, n in per.items() if n})


def src_map():
    """{image F word: its source address in Blob 0} (chain F's runs, FN6a's plan)."""
    plan, _ = B.fn6a_items()
    return {d + q: s + q for _n, d, n, s in plan["runs"]["F"] for q in range(n)}


# ================================================================== I2: the grow runs (runs_check), the F0L rebuild
def grow_words():
    return {d + k for _n, d, n in BI.GROW_RUNS_PLAN for k in range(n)}


def pm_words(lo, hi):
    """The normal words PM instructions lo..hi-1 occupy."""
    return {w for p in range(lo, hi) for w in F.instr_words(p)}


def afb_sites(diff):
    """NAM_AFB's KCODE words: the 8 MODEL_* sites, FN_TRIP's hold word, the cap's CALL and fn_cap's words (none
    without NAM_AFB)."""
    t = [diff["trip_hold"], diff["cap_call"]] if diff.get("trip_hold") is not None else []
    cap = list(diff.get("cap") or [])
    if cap and diff["sizes"]["KCODE"] % 2:           # (KCODE's odd length: the INIT_L48 pad after fn_cap, a 0 word)
        cap.append(cap[-1] + 1)
    return list(diff["model_sites"]) + t + cap


def runs_check(diff, changed=None):
    """runs_check on the built symbols: ep_tone's hole (0xE4464..FN_DMA_ABORT), the reader
    (FN_PEEK..FN_PASS), EP0's section and every changed word but NAM_AFB's (afb_sites) share no word with any grow run
    (GROW_RUNS_PLAN, SENT included); changed: the changed words (default fn6c_diff's; release: with the carved runs'
    words). Returns {range: (first nw, last nw, words)} and NAM_AFB's words in grow runs."""
    s, bs = diff["syms"], diff["base_syms"]
    for p in TN.PINS:
        assert s[p] == bs[p], f"I2: pinned label {p} moved"
    assert s["FN_DMA_ABORT"] == TN.FN_DMA_ABORT_PM
    holes = {"ep_tone hole (0xE4464..FN_DMA_ABORT)": (TN.TONE_PM, s["FN_DMA_ABORT"]),
             "reader (FN_PEEK..FN_PASS)": (s["FN_PEEK"], s["FN_PASS"]),
             "EP0": (L.EP0_PM, L.EP0_PM + diff["sizes"]["EP0"])}
    if diff["switches"]["tone"]:
        assert TN.TONE_PM <= s["EP_TONE"] < s["EP_TONE_END"] <= s["FN_DMA_ABORT"]
    g = grow_words()
    out = {}
    for name, (lo, hi) in holes.items():
        ws = pm_words(lo, hi)
        hit = sorted(ws & g)
        assert not hit, f"I2: {name} shares {len(hit)} words with a grow run, first {hex(hit[0])}"
        out[name] = (hex(min(ws)), hex(max(ws)), len(ws))
    msites = {w for p in afb_sites(diff) for w in F.instr_words(p)}
    changed = set(diff["nw"] if changed is None else changed)
    hit = sorted((changed & g) - msites)
    assert not hit, f"I2: {len(hit)} changed words (not NAM_AFB's) in a grow run, first {hex(hit[0])}"
    in_grow = sorted(changed & g)
    if not diff["switches"]["afb"]:
        assert not in_grow
    return out, in_grow


def check_model_sites_code(diff, vs):
    """NAM_AFB: each of its words (afb_sites: the MODEL_* sites, FN_TRIP's hold word) whose normal words lie in a
    grow run is an instruction of both F0L variants' code (the grow overwrites it whole). Returns {variant: sites
    covered}."""
    g = grow_words()
    out = {}
    for x in B.VARIANTS:
        code = F.code_words(vs[(x, x)][0])
        n = 0
        for p in afb_sites(diff):
            if set(F.instr_words(p)) & g:
                assert p in code, f"I2: NAM_AFB's word {p:#x} lies in a grow run but is not F0L{x} code"
                n += 1
        out[x] = n
    return out


class _Rec(dict):
    """A dict that records the keys read (iteration over it records "*": every key)."""

    def __init__(self, d, used):
        super().__init__(d)
        self.used = used

    def __getitem__(self, k):
        self.used.add(k)
        return super().__getitem__(k)

    def get(self, k, default=None):
        self.used.add(k)
        return super().get(k, default)

    def __contains__(self, k):
        self.used.add(k)
        return super().__contains__(k)

    def _all(self, f):
        self.used.add("*")
        return f()

    def keys(self):
        return self._all(super().keys)

    def items(self):
        return self._all(super().items)

    def values(self):
        return self._all(super().values)

    def __iter__(self):
        return self._all(super().__iter__)


@functools.lru_cache(maxsize=None)
def f0l_label_use():
    """The kernel labels the F0L build reads: fn6b_f0l.kernel_syms()'s symbols looked up while build_variants,
    grow_image, check_image and check_f0l_images run (kernel_syms rebound to a recording copy for the call, then put
    back), plus fn6a_island's pins stage's labels (its `keep` tuple). Returns (labels, the top-level ks keys read)."""
    import re
    import fn6a_island as FIsl
    ks = F.kernel_syms()
    used, top = set(), set()
    ks2 = _Rec({**ks, "syms": _Rec(ks["syms"], used)}, top)
    sites, nop, _w = B.hv_info()
    k0 = F.kernel_syms
    F.kernel_syms = lambda: ks2
    try:
        vs = B.build_variants(ks2)
        for x in B.VARIANTS:
            v, img, _src = vs[(x, x)]
            F.grow_image(v, ks2)
            F.check_image(v, img, ks2)
        B.check_f0l_images(vs, sites, nop, ks2)
    finally:
        F.kernel_syms = k0
    keep = re.search(r"keep = \(([^)]*)\)", FIsl._PINS_CHILD)
    assert keep, "fn6a_island._PINS_CHILD: no keep tuple"
    pins = {x.strip().strip('"') for x in keep.group(1).split(",") if x.strip()}
    return frozenset(k.upper() for k in used | pins), frozenset(top)


def label_check(diff):
    """The labels / equates FN6c changes against FN6b (fn6c_diff's two symbol tables): every code label that moved,
    appeared or went lies in KCODE2's hole (0xE4464..FN_DMA_ABORT) or EP0's main text (EP0_PM..EP0_MAIN_END); none of
    them, and no changed equate, is a label the F0L build or the island's pins read (f0l_label_use). Returns
    dict(code = the number of moved code labels, equ = the changed equates, f0l_reads = the labels the F0L build reads).
    """
    s = {k.upper(): v for k, v in diff["syms"].items()}
    bs = {k.upper(): v for k, v in diff["base_syms"].items()}
    ch = sorted(k for k in set(s) | set(bs) if s.get(k) != bs.get(k))
    hole = (TN.TONE_PM, bs["FN_DMA_ABORT"])          # (end labels may equal the range's end: inclusive)
    ep0 = (L.EP0_PM, bs["EP0_MAIN_END"])
    inside = lambda v: v is None or hole[0] <= v <= hole[1] or ep0[0] <= v <= ep0[1]     # noqa: E731
    code = [k for k in ch if inside(s.get(k)) and inside(bs.get(k))]
    equ = sorted(k for k in ch if k not in code)
    sw = diff["switches"]
    want = ({"MODEL_AT", "MODEL_RNG", "MODEL_ITEMS", "MODEL_END", "FN_CAP", "S_LATCH_SYNC"} if sw["afb"] else set()) | \
        ({"FLOOD_HOLD"} if sw["flood_ride"] else set()) | \
        ({"EL_HOME", "E_TAIL"} if "EP_NH" in s else set())       # model_base, the cap / FLOOD_HOLD removed / apply_restart's words
    assert set(equ) == want, f"I2: FN6c changes symbols outside KCODE2's hole / EP0's text: {sorted(set(equ) ^ want)}"
    used, top = f0l_label_use()
    assert "*" not in used, "the F0L build iterates over the kernel symbols: every label counts as read"
    assert "pm" not in top, "the F0L build reads the FN6a kernel's PM words"
    hit = sorted((set(code) | set(equ)) & used)
    assert not hit, f"I2: the F0L build reads labels FN6c changes: {hit}"
    return dict(code=len(code), equ=equ, f0l_reads=sorted(used))


# ================================================================== I2: the input stage and the append
def input_words(e5_in, img_f):
    """The input stage (FN6a's images step on FN6c's Entry 2): Blob 0 ends at FN6A_END; the G14 slot is zero; chain F's
    source in it = img_f. Returns (the FN6a part's words, Blob 0's words before Full's table end)."""
    w, ln, o = FI6.blob0_tail(e5_in)
    assert BASE + ln == B.FN6A_END, f"the input's Blob 0 ends at {BASE + ln:#x}, not FN6a's append end"
    words = list(w[o + B.FULL_END - BASE: o + ln])
    inp = B.Blob(B.FULL_END, words)
    assert not any(inp[a] for a in range(B.K_F0L14, B.K_F0L14 + B.CHAIN_SLOT)), \
        "the input's G14 slot is not zero (not the FN6a step's output)"
    got_f = {d + q: inp[s + q] for d, n, s in B.decode_chain(inp, B.K_F) for q in range(n)}
    assert got_f == img_f, "the input's chain F source != image F from this Entry 2 (Entry 2 / 5 of different builds?)"
    return words, tuple(w[o: o + B.FULL_END - BASE])


def check_other_blobs(e5_a, e5_b):
    """Every blob but Blob 0 equal (Entry 5's directory: w[2] blobs, (length, offset) pairs from w[3])."""
    wa = struct.unpack('<%dI' % (len(e5_a) // 4), e5_a)
    wb = struct.unpack('<%dI' % (len(e5_b) // 4), e5_b)
    assert wa[2] == wb[2] and wa[3] == wb[3]
    d = wa[3]
    for k in range(1, wa[2]):
        la, oa = wa[d + 2 * k], wa[d + 2 * k + 1]
        lb, ob = wb[d + 2 * k], wb[d + 2 * k + 1]
        assert la == lb and wa[oa: oa + la] == wb[ob: ob + lb], f"blob {k} differs"
    return wa[2]


def check_items(blob, vs):
    """I2, itemised, each decoded from the built blob: the kinds at their places and the four chain tables decode;
    image L's size; the F0L13 / F0L14 grow images, adopt sources and table blocks == the variants this build made;
    EQ_TAB == nam_lite.eq_table()."""
    out = {}
    kinds = {"F": B.K_F, "L": B.K_L, "G13": B.KINDS.k_f0l13, "G14": B.KINDS.k_f0l14}
    assert (B.K_F, B.K_L, B.KINDS.k_f0l13, B.KINDS.k_f0l14) == (0x29BFA0, 0x29BFD1, BI.K_F0L13_B1, 0x29BFFB) and \
        BI.K_F0L13_B1 == {190: 0x2A2077, 192: 0x2A207F}[B.IMAGE_L_SLOT], "kinds moved"
    for c, k in kinds.items():
        assert B.decode_chain(blob, k), f"I2: chain {c}'s table at {k:#x} decodes to nothing"
    out["chains"] = {c: hex(k) for c, k in kinds.items()}
    out["image_L"] = len({d + q for d, n, s in B.decode_chain(blob, B.K_L) for q in range(n)})
    for x in B.VARIANTS:
        k = kinds[f"G{x}"]
        g = {d + q: blob[s + q] for d, n, s in B.decode_chain(blob, k) for q in range(n)}
        assert g == {**vs[(x, x)][1], BI.SENT: B.KIND[x]}, f"I2: F0L{x}'s grow image != the variant's"
        src = [blob[B.ADOPT_SRC[x] + q] for q in range(B.ADOPT_WORDS)]
        assert src == list(vs[(x, x)][2]), f"I2: F0L{x}'s adopt source != the variant's"
        t = B.tables_of(vs[(x, x)][0])
        assert all(blob[a] == w for a, w in t.items()), f"I2: F0L{x}'s tables != the variant's"
        out[f"F0L{x}"] = dict(grow=len(g), adopt=len(src), tables=B.TABLES_WORDS)
    eq = [blob[EQ_TAB + q] for q in range(EQ_TAB_WORDS)]
    TN.check_eq_tab(eq)
    out["eq_tab"] = f"{EQ_TAB:#x} x {EQ_TAB_WORDS} == nam_lite.eq_table()"
    return out


# ================================================================== Entry 5
def entry5_fn6c(e5_in, blob):
    """The input stage's Entry 5 with FN6c's append: the FN6a part patched in place, the FN6b part appended
    (stage_kernel.append_to_blob0); Blob 0 before the append and every other blob unchanged; patch_amp's Blob 0 check.
    Returns (new Entry 5, Blob 0 length)."""
    import stage_kernel as SK
    w, ln, o = FI6.blob0_tail(e5_in)
    assert BASE + ln == B.FN6A_END
    w = list(w)
    for a in range(B.FULL_END, B.FN6A_END):
        w[o + a - BASE] = blob[a]
    e5p = struct.pack('<%dI' % len(w), *w)
    new5 = SK.append_to_blob0(e5p, [blob[a] for a in range(B.FN6A_END, blob.end())])
    w5, l5, o5 = FI6.blob0_tail(new5)
    assert BASE + l5 == blob.end(), "Blob 0's length does not cover the append"
    b0 = w5[o5: o5 + l5]
    assert b0[: B.FULL_END - BASE] == w[o: o + B.FULL_END - BASE], "Blob 0 before the append changed"
    assert all(b0[a - BASE] == blob[a] for a in range(B.FULL_END, blob.end()))
    err = pa.sharc_blob0_check(list(b0), FI6.BLOB0_CAP)
    assert err is None, err
    check_other_blobs(e5_in, new5)
    return new5, l5


# ================================================================== I4: the A6 template
def template_e5(e5, base=FULL_TABLE_BASE):
    """The Full table's place in Entry 5's partition, from the Entry 5 payload (swapped, little-endian words):
    (sector, byte offset), its 13,495 words."""
    w = struct.unpack('<%dI' % (len(e5) // 4), e5)
    ln, off = w[w[3]], w[w[3] + 1]
    assert BASE <= base and base + FI6.FULL_TABLE_WORDS <= BASE + ln, "the Full table is not inside Blob 0"
    k = off + base - BASE
    b = 4 * k
    return (PART5_SECTOR + b // 512, b % 512), list(w[k: k + FI6.FULL_TABLE_WORDS])


def template_archive(data):
    """The same computation from the L6IA: Entry 5's payload, swap32."""
    e = [x for x in l6ia.parse(data) if x["index"] == 5][0]
    sw = l6ia.swap32(data[e["payload_off"]: e["payload_off"] + e["payload_len"]])
    assert sw == pa.get_entry_swapped(data, 5), "Entry 5: swap32(payload) != patch_amp's swapped entry"
    return template_e5(sw)


def check_template(e5, pre):
    """I4: FN6c's Entry 5 puts the Full table at TEMPLATE, its 13,495 words == the input's Full table (pre: Blob 0's
    words before Full's table end), the first word NFM1."""
    sec, words = template_e5(e5)
    assert sec == TEMPLATE, f"I4: the Full table sits at sector {sec[0]:#x} + {sec[1]:#x}, not {TEMPLATE}"
    assert words == list(pre[FULL_TABLE_BASE - BASE:]) and len(words) == FI6.FULL_TABLE_WORDS, \
        "I4: the template words != the input's Full table"
    assert words[0] == FI6.FULL_TABLE_MAGIC, f"I4: the template's first word {words[0]:#x} is not NFM1"
    return dict(sector=hex(sec[0]), byte=hex(sec[1]), words=len(words), first=[hex(x) for x in words[:2]])


# ================================================================== I3 and keep-open
def keep_open_fn6c(img_f, img_l, imgs_g, sites, nop):
    """The keep-open checks: no image writes a big record's chunk; image L's only H4 words are its slots, image F's the
    slots' power-on zeros; the HV sites NOP."""
    for name, (lo, hi) in FI6.BIG_CHUNKS_DSP0.items():
        for c, img in [("F", img_f), ("L", img_l)] + list(imgs_g.items()):
            assert not [a for a in img if lo <= a < hi], f"keep-open: image {c} writes {name}'s chunk"
    h4 = FI6.H4_TAIL_DSP0
    assert sorted(a for a in img_l if h4[0] <= a < h4[1]) == list(range(*B.SLOTS))
    hf = sorted(a for a in img_f if h4[0] <= a < h4[1])
    assert hf == list(range(*B.SLOTS)) and not any(img_f[a] for a in hf)
    B.check_hv_image_f(img_f, sites, nop)
    return dict(big_chunks="untouched", h4="slots only", hv="NOP")


# ================================================================== the build
_CACHE = {}


def parse_flags(arg):
    """image L's kernel switches from the command line (build_floor2.flags_arg): "NAME=value,..." or "none" -> dict;
    only build_floor2.KERNEL_FLAGS' names."""
    import build_floor2 as bf2
    out = dict(x.split("=", 1) for x in arg.split(",") if x) if arg not in ("none", "") else {}
    assert set(out) <= set(bf2.KERNEL_FLAGS), f"--image-l-flags {arg}: not a family switch"
    return out


def image_l_env(l_flags):
    """The nested image-L stage's environment: this stage's (the F0L family's: the profile's Lite layout, STAGE_KEEP,
    NAM_MAX_BLOCKS) without any family switch (build_floor2.KERNEL_FLAGS), then image L's (l_flags)."""
    import build_floor2 as bf2
    env = {k: v for k, v in os.environ.items() if k not in bf2.KERNEL_FLAGS}
    env.update(l_flags)
    return env


_IMAGE_L_CHILD = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import fn6a_images as FI6
li = FI6.image_l(int(sys.argv[2], 0), "insured")
print("IMAGEL " + json.dumps(dict(tables_end=li["tables_end"], slots=list(li["slots"]),
                                  tables=sorted(li["tables"].items()),
                                  syms={k: v for k, v in li["syms"].items() if isinstance(v, int)},
                                  lite_layout=FI6.lite_layout(li), kernel_flags=FI6.kernel_flags(li),
                                  lite_pool=FI6.n5.nf.LITE_POOL,
                                  fn_meter=getattr(li["lay"], "fn_meter", None))))
"""


def image_l_insured(l_flags):
    """Image L insured at Full's table end, built in a stage of its own under image L's kernel switches (image_l_env;
    nam_floor5 reads them at import, and this stage's are F0L's): dict(tables_end, slots, tables, syms (the ints),
    lite_layout, kernel_flags, lite_pool), the last three measured in that stage (fn6a_images.lite_layout /
    kernel_flags, NAM_LITE_POOL: the same as this graph's, asserted)."""
    import fn_run
    out = fn_run.stage(["-c", _IMAGE_L_CHILD, HERE, hex(B.FULL_END)], env=image_l_env(l_flags), cwd=HERE)
    line = [x for x in out.splitlines() if x.startswith("IMAGEL ")]
    assert line, f"image_l_insured: no IMAGEL line:\n{out[-2000:]}"
    d = json.loads(line[-1][7:])
    d["slots"], d["tables"] = tuple(d["slots"]), {a: w for a, w in d["tables"]}
    assert d["lite_pool"] is FI6.n5.nf.LITE_POOL, \
        f"image L insured built with NAM_LITE_POOL {d['lite_pool']}, F0L with {FI6.n5.nf.LITE_POOL}"
    return d


def variants(l_flags=None):
    """(kernel_syms, the F0L variants (2 x 2), image L insured), from their sources, independent of the switches; the
    grow images and adopt sources on the image F bind_image_f bound; F0L in this module graph, image L insured in a
    stage of its own under l_flags (image_l_insured; default none) (made once per process)."""
    if "vs" not in _CACHE:
        ks = F.kernel_syms()
        _CACHE["ks"] = ks
        _CACHE["vs"] = B.build_variants(ks)
        _CACHE["li"] = image_l_insured(l_flags or {})
    return _CACHE["ks"], _CACHE["vs"], _CACHE["li"]


def build(e2, e5, sw=None, diff=None, l_flags=None):
    """I1..I4 on the FN6c Entry 2 (stage_kernel's) and the input Entry 5 (the FN6a images step's output on it), for
    the switch set `sw` (default: all off). diff: fn6c_diff(sw)'s dict (default: computed in a stage). l_flags: image
    L's kernel switches (variants). Returns a dict with the images step's keys (plus "fn6c", "blob0_len"; "_new5" is
    the output Entry 5)."""
    assert not FI6.fullnam_loaded(), \
        "fn6c_images.build: a FULLNAM module is loaded in this module graph (use a clean stage)"
    sw = switches(sw)
    B.check_layout_inputs()
    d = diff if diff is not None else fn6c_diff(sw)
    assert d["switches"] == sw, f"the diff is for {d['switches']}, not {sw}"
    # I1: image F, the F0L images' base
    img_f, unc, boot = image_f_fn6c(e2)
    bind_image_f(img_f, boot)
    ks, vs, li = variants(l_flags)
    sites, nop, _hv = B.hv_info()
    nw = set(d["nw"]) | carve_words(d)
    i1 = check_image_f(img_f, nw)
    # I2: the grow runs, the F0L images on this image F
    holes, in_grow = runs_check(d, nw)
    labels = label_check(d)
    msite = check_model_sites_code(d, vs) if d["switches"]["afb"] else {}
    imgchk = B.check_f0l_images(vs, sites, nop, ks)
    assert li["tables_end"] == B.LITE_END and tuple(li["slots"]) == B.SLOTS
    s1 = B.check_s1(vs, li["tables"])
    same = {b: B.check_same_base(vs, b) for b in B.VARIANTS}
    # the append
    words_in, pre = input_words(e5, img_f)
    blob, runs = B.build_append(words_in, img_f, vs)
    items = check_items(blob, vs)
    reads = [("F", s, n, "image_F") for _n, _d, n, s in runs["F"]] + \
            [("L", s, n, "image_L") for _n, _d, n, s in runs["L"]]
    for x in B.VARIANTS:
        reads += [(f"G{x}", s, n, f"grow_{x}") for _n, _d, n, s in runs[f"G{x}"]]
        reads += [(f"adopt{x}", vs[(x, x)][1][vs[(x, x)][0]["tail"]["ADOPT_TCB"][0] + 2], B.ADOPT_WORDS, f"adopt_{x}")]
    reads += [("TCB0 " + c, k, B.CHAIN_SLOT, it) for c, k, it in (
        ("F", B.K_F, "chain_F"), ("L", B.K_L, "chain_L"), ("G13", B.KINDS.k_f0l13, "chain_G13"),
        ("G14", B.KINDS.k_f0l14, "chain_G14"))]
    s4 = B.check_s4(B.items_all(), blob, reads)
    s1b = B.check_s1_blob(blob, vs, li["tables"])
    dec_f = {dd + q: blob[s + q] for dd, n, s in B.decode_chain(blob, B.K_F) for q in range(n)}
    assert dec_f == img_f, "chain F's source in the built blob != image F"
    img_l = {dd + q: blob[s + q] for dd, n, s in B.decode_chain(blob, B.K_L) for q in range(n)}
    imgs = {"F": dict(img_f), "L": img_l}
    for x in B.VARIANTS:
        imgs[f"G{x}"] = {**vs[(x, x)][1], BI.SENT: B.KIND[x]}
    assert imgs["F"][BI.SENT] == B.K_F and imgs["L"][BI.SENT] == B.K_L
    # I3
    cov = B.chain_coverage(blob, imgs)
    grow = B.check_grow_chains(blob, imgs, runs)
    rt = B.round_trips(blob, img_f, vs)
    assert len(rt) == 16 and all(v["differ"] == 0 for v in rt.values())
    ko = keep_open_fn6c(img_f, img_l, {c: imgs[c] for c in ("G13", "G14")}, sites, nop)
    # Entry 5 and I4
    new5, l5 = entry5_fn6c(e5, blob)
    tpl = check_template(new5, pre)
    assert BASE + l5 == blob.end() == B.FN6B_END and blob.end() - B.FULL_END == APPEND_WORDS
    fn6c = dict(switches=sw, diff_nw=len(d["nw"]), diff_pm={k: len(v) for k, v in d["pm"].items() if v},
                model_sites=[hex(a) for a in d["model_sites"]], model_base=d["model_base"] and hex(d["model_base"]),
                trip_hold=d["trip_hold"] and hex(d["trip_hold"]), cap_call=d["cap_call"] and hex(d["cap_call"]),
                cap=[hex(a) for a in d["cap"]], image_f=i1,
                carve=dict(release=d["release"], runs={k: [hex(lo), hex(hi)] for k, (lo, hi) in d["runs"].items()}),
                grow_runs_check=dict(outside=holes, model_site_words_in_grow=[hex(a) for a in in_grow],
                                     model_sites_f0l_code=msite),
                labels=labels,
                items=items, template=tpl, full_table=f"{FULL_TABLE_BASE:#x} x {FI6.FULL_TABLE_WORDS} == the input's",
                blob0_len=l5, append_words=APPEND_WORDS)
    assert all(vs[(x, x)][0][k] == vs[(13, 13)][0][k] for x in B.VARIANTS for k in ("items", "rep_dropped")), \
        "F0L13 / F0L14: different persistent items or dropped counters (the json has one F0L layout)"
    out = dict(kinds=B.KINDS._asdict(), k_f0l13_qmask=B.KINDS.k_f0l13 & BI.QMASK, tables_base=B.TABLES_BASE,
               adopt_src=B.ADOPT_SRC, grow_src=B.GROW_SRC, f0l_disp=B.F0L_DISP, segments=dict(B._SEG),
               items=B.items_all(), fn6a_end=B.FN6A_END, end=blob.end(), append_words=blob.end() - B.FULL_END,
               fn6b_words=blob.end() - B.FN6A_END, headroom=B.CAP_END - blob.end(), cap_end=B.CAP_END,
               words=list(blob.w), runs=runs, img_f=img_f, img_l=img_l,
               imgs_g={x: imgs[f"G{x}"] for x in B.VARIANTS}, adopt={x: list(vs[(x, x)][2]) for x in B.VARIANTS},
               tables={x: B.tables_of(vs[(x, x)][0]) for x in B.VARIANTS},
               hv=dict(patched=[], words=[], sites={k: hex(p) for k, (p, _c) in sites.items()}),
               s1=s1, s1_blob=s1b, same_base=same, f0l_images=imgchk, s4=s4, coverage=cov, grow=grow,
               round_trips={f"{a} {b_} x{c}": v for (a, b_, c), v in rt.items()}, keep_open=ko,
               asm={x: vs[(x, x)][0]["asm"] for x in B.VARIANTS},
               syms={x: {k: vs[(x, x)][0]["syms"][k] for k in ("F0L_DISP", "CUSTOM_AMP_ENTRY", "D_NEW", "D_REGROW")}
                     for x in B.VARIANTS},
               fsent={x: vs[(x, x)][0]["fsent"] for x in B.VARIANTS},
               tail=vs[(13, 13)][0]["tail"], l6save=vs[(13, 13)][0]["l6save"], records=F.records(),
               f0l_items=vs[(13, 13)][0]["items"], rep_dropped=vs[(13, 13)][0]["rep_dropped"],
               spy_targets=dict(nw=sorted(F.run_words(vs[(13, 13)][0]["runs"]) |
                                          set(range(F.TAIL0, vs[(13, 13)][0]["tail"]["END"])))),
               hv_overlay=False, uncovered=unc, blob0_len=l5, fn6c=fn6c,
               lite_pool=FI6.n5.nf.LITE_POOL,         # NAM_LITE_POOL as F0L 13 / 14 were built (build_floor2.pool_arrived)
               lite_layout={"L_insured": li["lite_layout"],         # their layouts (build_floor2.layout_arrived)
                            **{f"F0L{x}": FI6.lite_layout(vs[(x, x)][0]) for x in B.VARIANTS}},
               kernel_flags={"L_insured": li["kernel_flags"],       # their switches (build_floor2.flags_arrived)
                             **{f"F0L{x}": FI6.kernel_flags(vs[(x, x)][0]) for x in B.VARIANTS}},
               lite_kernels=lite_kernel_facts(li, vs),
               fn_meter={"L_insured": li.get("fn_meter"),           # the cycles meter (build_floor2.meter_arrived)
                         **{f"F0L{x}": vs[(x, x)][0].get("fn_meter") for x in B.VARIANTS}},
               src_md5={m: hashlib.md5(open(os.path.join(HERE, m + ".py"), "rb").read()).hexdigest()[:8]
                        for m in ("fn6c_images", "fn6b_images", "fn6b_f0l", "fn6b_island", "fn6a_images",
                                  "fn6a_island", "fn6c_tone")})
    out["_new5"] = new5
    out["_e5"] = e5
    out["_vs"] = vs
    out["_blob"] = blob
    out["_diff"] = d
    return out


LITE_KERNEL_SYMS = ("W_OFF", "G_SDR", "S_STREAM")   # where a Lite instance's model stream is (the host readers)


def lite_kernel_facts(li, vs):
    """Per Lite kernel in Blob 0 (image L, F0L 13 / 14): LITE_KERNEL_SYMS from its own assembly. The stream a slot
    plays is at DM(G_SDR) + W_OFF (the instance's SDRAM), its state words from S_STREAM."""
    out = {"L": {k: li["syms"][k] for k in LITE_KERNEL_SYMS}}
    for x in B.VARIANTS:
        out[f"F0L{x}"] = {k: vs[(x, x)][0]["syms"][k] for k in LITE_KERNEL_SYMS}
    return out


def picklable(b):
    return {k: v for k, v in b.items() if not k.startswith("_")}


def report(b):
    c = b["fn6c"]
    gr = c["grow_runs_check"]
    lines = [f"FN6c images: switches {sw_key(c['switches'])}; fn6c_diff: {c['diff_nw']} Entry 2 words "
             f"(PM {c['diff_pm']}), MODEL_* sites {len(c['model_sites'])}, FN_TRIP's hold word {c['trip_hold']}, the cap's "
             f"CALL {c['cap_call']} and fn_cap {c['cap'][:1]} x {len(c['cap'])}",
             f"I1: the changed words ({c['image_f']['words']}"
             f"{', the carved runs included' if c['carve']['release'] else ''}) lie in image F's runs "
             f"{c['image_f']['per_run']}",
             f"I2: append {B.FULL_END:#x}..{b['end']:#x} ({c['append_words']} words); kinds {c['items']['chains']}; "
             f"image L {c['items']['image_L']} words; F0L13 {c['items']['F0L13']}; F0L14 {c['items']['F0L14']}; "
             f"{c['items']['eq_tab']}; Full table {c['full_table']}",
             f"I2: outside every grow run {gr['outside']}; NAM_AFB's words (MODEL_* sites, FN_TRIP's hold word, the cap's "
             f"CALL, fn_cap and KCODE's pad) in grow "
             f"run R1 {len(gr['model_site_words_in_grow'])}"
             f" (F0L code in both variants: {gr['model_sites_f0l_code']}); grow images / adopt sources built on this "
             f"image F",
             f"I2: labels FN6c changes: {c['labels']['code']} code labels in KCODE2's hole / EP0, equates "
             f"{c['labels']['equ']}; none read by the F0L build ({len(c['labels']['f0l_reads'])} labels read)",
             "I3: " + "; ".join(f"{k}: {v['differ']}" for k, v in b["round_trips"].items()),
             f"I3: coverage " + ", ".join(f"{k} {v['words']}" for k, v in b["coverage"].items()) +
             f"; grow {b['grow']}; keep-open {b['keep_open']}",
             f"I4: template {c['template']}",
             f"Blob 0 {c['blob0_len']:#x} words; S4 {b['s4']}; src {b['src_md5']}"]
    return "\n".join(lines)


def fn6c_append_cli(s_in, s_out, res_path, sw, l_flags=None):
    """G's step, as a clean stage: s_in (the FN6a images step's output on FN6c's staged Entry 2) -> s_out with FN6c's
    Blob 0, and res_path (a pickle, fn6b_images' keys + "fn6c"). I4 is re-checked on the written archive. l_flags:
    image L's kernel switches (this stage's environment holds F0L's)."""
    assert not FI6.fullnam_loaded(), "fn6c_append_cli: a FULLNAM module is loaded in this module graph"
    data, _ = pa.load_l6ia_from_any(s_in)
    e2, e5 = FI6.entries(data)
    b = build(e2, e5, sw, l_flags=l_flags)
    img, _, _ = l6ia.rebuild_archive(data, {5: b["_new5"]})
    sec, words = template_archive(img)
    assert sec == TEMPLATE and words == template_e5(b["_new5"])[1], "I4: the archive's template != the Entry 5's"
    ei, eo = l6ia.parse(data), l6ia.parse(img)
    for k in range(len(ei)):
        if k != 5:
            assert data[ei[k]["payload_off"]: ei[k]["payload_off"] + ei[k]["payload_len"]] == \
                img[eo[k]["payload_off"]: eo[k]["payload_off"] + eo[k]["payload_len"]], f"entry {k} changed"
    open(s_out, "wb").write(img)
    res = picklable(b)
    pickle.dump(res, open(res_path, "wb"))
    print(report(b))
    print(f"wrote {s_out}, {res_path}")
    return res


def main(argv):
    sw = argv[argv.index("--switches") + 1] if "--switches" in argv else None
    if "--fn6c-append" in argv:
        assert sw is not None, "--fn6c-append needs --switches (all / none / a,b,...)"
        k = argv.index("--fn6c-append")
        lf = parse_flags(argv[argv.index("--image-l-flags") + 1]) if "--image-l-flags" in argv else None
        return fn6c_append_cli(argv[k + 1], argv[k + 2], argv[k + 3], sw, lf)
    if "--diff" in argv:
        d = fn6c_diff(argv[argv.index("--diff") + 1])
        print(json.dumps({k: d[k] for k in ("switches", "nw", "pm", "model_sites", "model_base")}))
        return d
    print(__doc__)
    return None


if __name__ == "__main__":
    main(sys.argv[1:])
