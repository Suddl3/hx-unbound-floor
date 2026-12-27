#!/usr/bin/env python3
"""The FN6c image's own checks (build_floor2.py --full), run on the staged image after FN6c's ARM step, before it is
packed; and standalone on a built image. They read no reference image: each compares the image with what the build's
own builders produce, or with a copy the build keeps (the locked Entry 0 before FN6c's ARM step).

    python fn6c_checks.py IMAGE [JSON]          standalone: IMAGE = the .hxf or the stage's s4 .l6ia; JSON = its
                                                .fn6c.json (default IMAGE + ".fn6c.json", or the .hxf's beside s4)
    python fn6c_checks.py --images IMAGE SW     the clean stage (no FULLNAM module): prints "IMAGES {json}"
    python fn6c_checks.py --kernel SW           stage (NAM_FN6B=1): the FN6c kernel's PM sections, "KERNEL {json}"
    python fn6c_checks.py --entry0 IMAGE J [L]  stage (the build's env): Entry 0's content, "ENTRY0 {json}"

The --images / --kernel / --entry0 forms run as stages of the build (fn_run.stage: in the build's process, each in its
own module graph and environment).

- Entry 2: every PM instruction of the six kernel sections == nam_full2_floor.kernel_src(0x297FDE, switches) assembled
  in the --kernel stage (2,631); the power-on words (relink.boot_image) are image F's, and chain F decoded from the
  built Entry 5 == them (decode_tcbs, fn6a_images.image_f_a); EQ_TAB (0x29B495 x 2,020) read from the built Blob 0 ==
  nam_lite.eq_table() (fn6c_tone.check_eq_tab); Entry 5's Full table at sector 0x101AD + 0xA4 (fn6c_images.template_e5),
  its first word NFM1. Entry 5's Lite images (image L, F0L 13 / 14's grow sources: chains L, G13, G14 decoded from the
  built Blob 0, lite_pool_part): n_chk's two instructions at one site each, all the IR slots' or all the Lite pool's;
  the build asserts the profile's (NAM_LITE_POOL, both profiles: the pool; the Full-only fallback, NAM_FN_FULL_ONLY=1: the IR slots).
- Entry 0 against the locked Entry 0 before FN6c's ARM step: every byte run (stage_full.entry0_diff) inside A5's
  regions: the info module [finfo.info_module, + info_size) (in its room in the tables' hole, fullnam_route.info_place),
  the FN6c ARM tail in the hole [finfo.tail = linfo.end, finfo.end), below that room, the boot site [BOOT_SITE, + 8);
  with both sets of model names, model_names.point_feat's word;
  the info trampoline 0x280ee594's 8 bytes unchanged; no segment changes length. Every FN6c ARM switch off: Entry 0 is
  the locked one byte for byte.
- Entry 0's content (the --entry0 stage, in the build's environment; a standalone run on a built image does not run it,
  it has no build environment and no locked copy): the locked Entry 0 is rebuilt from the lock
  module's builder (fullnam_lock.build on linfo's inputs, HOLD with NAM_AFB) and its seg2 sites; A5's step
  (stage_full.fn6c_apply_e0: nam_store.build, nam_afb.build on the image's own Full table, the boot stub, unbound_info's
  FN6c table and module) on it gives the image's Entry 0 byte for byte; linfo == the rebuilt lock's labels; finfo ==
  the builders' info. With NAM_STORE_EMMC the emmc module's descriptor in the image == nam_store.DESC (NF, SPF,
  BASE_SEC, LO, HI; its end == the version region's start, STORE_RESERVED runs to the version region's end). With modules (build_floor2.py --check, and standalone): nam_store.py /
  nam_afb.py / unbound_info.py --check (zig, child processes): the bins == their sources (whose .equ lines are
  nam_store's constants).
- AFB both or neither: the DSP switch (lay.fn6c / the json), NAM_AFB, the lock's HOLD and finfo's afb agree.
- Store geometry: base >= the last partition's end (from this image's partition table, pinned 0x3b7607) +
  STORE_CLEARANCE; end = base + 129 x 0x100 <= 0x400000; (base, version region's end) == partition_guard.STORE_RESERVED ==
  auto/floor_emmc.py's STORE_RESERVED (read from its text: a device tool is never imported here) <= its WRITE_LO; no
  partition touches the range (the version region included); nam_store's descriptor carries the same numbers.
- Partition room (partition_guard.check_data, Entries 0 and 5 reported), l6ia_verify ALL OK, the shared constants
  (template sector, DSP 1's cache reserve, MODEL_BASE) across nam_afb / fn6c_images / nam_full2_floor.
- In the build only: nam_full2_floor's lay.fn6c (this process's kernel) has the build's switches; its diff_nw ==
  fn6c_diff in this graph == the clean stage's; Entries 2 and 5 unchanged after stage_kernel / the images step.
- check_json: the json's FN6C dict matches the built facts (KERNEL's model sites, model base, tables base and per-section
  counts == fn6c_diff's; IMAGES' chains == fn6b_images' K_*; LOCK / ARM through the --entry0 stage; the store, reserve,
  template and tone constants).
Returns the g2 dict build_floor2.fn6b_json reads (island, kinds, k_f0l13_from, hv_sites, f0l, summary) plus diff, lay,
kline and the FN6c summary.

block_instr_of, decode_tcbs and f0l_syms are the readers of Entry 2's blocks, the chain tables and the F0L assemblies
(also used by test_fn_release)."""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.normpath(os.path.join(HERE, ".."))
FLOOR_EMMC = os.path.join(HERE, "auto", "floor_emmc.py")
SWITCHES = ("NAM_FN6C", "NAM_NO_POKE", "NAM_TONE", "NAM_FLOOD_RIDE", "NAM_POLARITY", "NAM_AFB",
            "NAM_STORE_CMD", "NAM_STORE_EMMC", "NAM_STORE_DEBUG", "NAM_STORE_TITLE", "NAM_STORE_LITE")   # the switch set
DSP = {"no_poke": "NAM_NO_POKE", "tone": "NAM_TONE", "flood_ride": "NAM_FLOOD_RIDE", "polarity": "NAM_POLARITY",
       "afb": "NAM_AFB"}
# The store's place: rJFS at 0x3c0000, 129 files x 0x100 sectors, end 0x3c8100,
# in the unreferenced range after the last partition (0x3b7607) and below floor_emmc's WRITE_LO (0x400000).
LAST_PART_END = 0x3B7607                # the last partition's end today (computed from the image, asserted equal)
STORE_CLEARANCE = 0x8000                # sectors (16 MiB) kept free between that end and the store base (ruling, G)
STORE_TOP = 0x400000                    # end <= this
TEMPLATE = (0x101AD, 0xA4)              # Entry 5 sector + byte of the Full table (A6, unit)
MODEL_BASE, RESERVE_END = 0x12E2FFC, 0x12E64FC   # DSP 1's DM reserve (the model table INIT reads under NAM_AFB)
CACHE_OFFSET, RESERVE_WORDS, CAPACITY_WORD = 0x3FCB00, 0x3500, 0x28166658
INFO_TRAMP = 0x280EE594                 # editor_register_all's trampoline (unbound_info.REGALL): unchanged by A5


def _tools():
    from upstream import TOOLS
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    import l6ia
    import patch_amp as pa
    return l6ia, pa


def raw(d, i):
    l6ia, _ = _tools()
    e = l6ia.parse(d)[i]
    return d[e['payload_off']: e['payload_off'] + e['payload_len']]


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


# ================================================================== readers of the image's parts
def block_instr_of(blk, what):
    """instr_of(pm) over one INIT_L48 block (tag, count, PM address, payload): pm outside the block raises."""
    import fn2_layout as L
    tag, cnt, addr, pay = blk
    assert tag == 5
    ins = L.unpack48(list(pay))

    def instr_of(pm):
        if not addr <= pm < addr + cnt:
            raise KeyError(f"{what}: PM {pm:#x} outside the block {addr:#x} x {cnt}")
        return ins[pm - addr]
    return instr_of


LITE_IMAGES = ("L", "G13", "G14")                # the Lite kernels in Blob 0: image L, F0L 13 / 14's grow sources
CODE_BLOCKS = ((0x92000, 0xA0000, 0x8C000), (0xE0000, 0xE8000, 0xE0000))   # (normal words lo, hi, PM at lo): 0, 3


def lite_sites(img, words):
    """img {normal word: word} (a chain's image); words {False: (R1, R2), True: (R1, R2)}: n_chk's two instructions
    for the stock IR slots and for the Lite pool (nam_floor.lite_words). Decodes every instruction the image holds
    whole in code Blocks 0 / 3 (48-bit, packed as Entry 5 holds them: even PM = word 0 + word 1's low half, odd PM =
    word 1's high half + word 2) -> dict(pool, R1, R2: their PM addresses, words: {R1 / R2: the normal words each
    occupies}). Asserts exactly one of each, all in one mode."""
    hits = {(m, r): [] for m in (False, True) for r in ("R1", "R2")}
    want = {words[m][i]: (m, r) for m in (False, True) for i, r in enumerate(("R1", "R2"))}
    for lo, hi, pm0 in CODE_BLOCKS:
        for a in range(lo, hi - 2, 3):
            pm = pm0 + (a - lo) // 3 * 2
            if a in img and a + 1 in img:
                k = want.get(img[a] | (img[a + 1] & 0xFFFF) << 32)
                if k:
                    hits[k].append((pm, [a, a + 1]))
            if a + 1 in img and a + 2 in img:
                k = want.get(img[a + 1] >> 16 | img[a + 2] << 16)
                if k:
                    hits[k].append((pm + 1, [a + 1, a + 2]))
    modes = {m for (m, _r), v in hits.items() if v}
    assert modes, "no n_chk R1 / R2 instruction in the image"
    assert len(modes) == 1, f"n_chk's sites in both modes (stock and pool): {hits}"
    m = modes.pop()
    out = dict(pool=m, words={})
    for i, r in enumerate(("R1", "R2")):
        h = hits[(m, r)]
        assert len(h) == 1, f"n_chk's {r} = {words[m][i] & 0xFFFFFFFF:#x}: {len(h)} sites {h}"
        out[r], out["words"][r] = h[0]
    return out


def lite_pool_part(word_at, chains):
    """Each Lite image Entry 5's Blob 0 holds (chains {name: kind}: LITE_IMAGES' chain tables), decoded from the built
    words (word_at(DDR2 address)): n_chk's sites and their mode (lite_sites). -> dict(pool, images {name: {R1, R2}},
    src: the sorted DDR2 addresses of the words the sites occupy). Asserts every image in one mode."""
    import nam_floor as nf
    words = {m: tuple(nf.lite_words(m)) for m in (False, True)}
    imgs, src, modes = {}, set(), set()
    for name, k in chains.items():
        img, at = {}, {}
        for dst, n, s in decode_tcbs(word_at, k):
            for q in range(n):
                img[dst + q], at[dst + q] = word_at(s + q), s + q
        s_ = lite_sites(img, words)
        modes.add(s_["pool"])
        imgs[name] = {"R1": hex(s_["R1"]), "R2": hex(s_["R2"])}
        src |= {at[w] for r in ("R1", "R2") for w in s_["words"][r]}
    assert len(modes) == 1, f"the Lite images in both modes: {imgs}"
    return dict(pool=modes.pop(), images=imgs, src=sorted(src))


def decode_tcbs(word_at, k):
    """A chain table at DDR2 k (word_at(a) -> the built word): [(dst, n, src)] from TCB 0 along CP, EM = IM = 1, the
    last CP 0, the rest of the CHAIN_SLOT words zero."""
    import fn6a_island as FI
    t = [word_at(k + i) for i in range(FI.CHAIN_SLOT)]
    out, j, seen = [], 0, set()
    while True:
        assert j not in seen and 6 * j + 6 <= FI.CHAIN_SLOT, f"chain {k:#x}: TCB index {j}"
        seen.add(j)
        cp, em, ei, ic, im, ii = t[6 * j:6 * j + 6]
        assert em == 1 and im == 1 and ic > 0, f"chain {k:#x} TCB {j}: EM {em} IM {im} IC {ic}"
        out.append((ii, ic, ei))
        if cp == 0:
            break
        q, r = divmod(cp - (FI.SCR & 0x7FFFF) - 5, 6)
        assert r == 0, f"chain {k:#x} TCB {j}: CP {cp:#x}"
        j = q
    assert not any(t[6 * len(out):]), f"chain {k:#x}: words after the last TCB"
    return out


def f0l_syms(res_b):
    """Each F0L variant's assembly (the pickle's text) re-assembled here (pins-free sasm): its integer symbols."""
    import fn6b_island as BI
    out = {}
    for x in (13, 14):
        _secs, syms = BI.sasm.assemble(res_b["asm"][x], f"f0l{x}_g2.asm")
        out[x] = {k.upper(): v for k, v in syms.items() if isinstance(v, int)}
    return out


def dsp_of(on):
    return {n: e in on for n, e in DSP.items()}


def sw_arg(on):
    return ",".join(n for n, v in dsp_of(on).items() if v) or "none"


def check_switch_names(names, dsp):
    """build_floor2's switch tables == stage_full's (the Needs column) == nam_full2_floor's DSP names == this file's."""
    import stage_full as sf
    assert tuple(names) == tuple(sf.FN6C_SWITCHES) == SWITCHES, (names, sf.FN6C_SWITCHES)
    assert dict(dsp) == DSP, dsp
    if "nam_full2_floor" in sys.modules:
        import nam_full2_floor as K
        assert {n: e for n, e, _ in K.FN6C_SWITCHES} == DSP and tuple(K.FN6C_ENV_NAMES) == ("NAM_FN6C",) + \
            tuple(DSP.values()), K.FN6C_SWITCHES
    return True


# ================================================================== the clean stage: Entries 1..15 but 0
def images_part(path, on):
    """Entry 2 and Entry 5 of the built image against what the builders give, in a module graph without a FULLNAM
    module: every PM instruction of the six kernel sections == a fresh assembly of the FN6c kernel with these switches
    (kernel_child_run); chain F decoded from Entry 5 == Entry 2's power-on words; EQ_TAB; the Full table's template
    place. -> the summary dict (JSON-ready) and fn6c_diff's dict."""
    import fn6a_images as FI6
    assert not FI6.fullnam_loaded(), "fn6c_checks images part: a FULLNAM module is loaded (run it as a clean stage)"
    import fn6c_images as C
    import fn6c_tone as TN
    import build_floor2 as BF2
    _l6ia, pa = _tools()
    sw = dsp_of(on)
    data = pa.load_l6ia_from_any(path)[0]
    d = C.fn6c_diff(sw)
    assert d["switches"] == sw, (d["switches"], sw)
    e2 = raw(data, 2)
    _w, bb = BF2._ldr_blocks(e2)
    sec_pm = {name: pm for name, pm, _n in TN.SECTIONS}
    want_pm = {name: set(v) for name, v in d["pm"].items() if v}
    boot, _t = FI6.boot_of(e2)
    # Entry 2's values: every PM instruction of the six kernel sections == a fresh assembly of the FN6c kernel
    kpm = kernel_child_run(on)
    built = {}
    for b in bb:
        if b[0] == 5:
            ib = block_instr_of(b, "FN6c")
            for pm in range(b[2], b[2] + b[1]):
                built[pm] = ib(pm)
    assert sorted(kpm) == sorted(sec_pm.values()), f"the assembled kernel's sections {sorted(map(hex, kpm))}"
    n_ins, bad = 0, []
    for a0, ws in kpm.items():
        for k, v in enumerate(ws):
            n_ins += 1
            if built.get(a0 + k) != v:
                bad.append(hex(a0 + k))
    assert not bad, f"Entry 2: {len(bad)} built instructions != the FN6c kernel assembled now: {bad[:6]}"
    # Entry 5: chain F == the built Entry 2's power-on words; EQ_TAB; the template place
    e5 = pa.get_entry_swapped(data, 5)
    w, ln, o = FI6.blob0_tail(e5)
    base = FI6.BLOB0_BASE
    word_at = lambda a: w[o + a - base]                      # noqa: E731
    img_cf = {}
    for dst, cnt, src in decode_tcbs(word_at, C.B.K_F):
        for q in range(cnt):
            img_cf[dst + q] = word_at(src + q)
    img_f, _unc = FI6.image_f_a(boot, C.B.SLOTS)
    assert img_cf == img_f, "chain F decoded from the built Entry 5 != the built Entry 2's power-on words"
    eq = [word_at(TN.EQ_TAB + k) for k in range(TN.EQ_TAB_WORDS)]
    TN.check_eq_tab(eq)
    assert C.EQ_TAB == TN.EQ_TAB == C.B.FULL_END, "EQ_TAB != the Full table's end"
    sec_tpl, words = C.template_e5(e5)
    assert sec_tpl == TEMPLATE, f"the Full table sits at sector {sec_tpl[0]:#x} + {sec_tpl[1]:#x}, not {TEMPLATE}"
    assert len(words) == FI6.FULL_TABLE_WORDS and words[0] == FI6.FULL_TABLE_MAGIC, "the template's first word is not NFM1"
    tpl_a = C.template_archive(data)
    assert tpl_a[0] == TEMPLATE and tpl_a[1] == words, "the template on the archive"
    tpl = dict(sector=hex(sec_tpl[0]), byte=hex(sec_tpl[1]), words=len(words), first=[hex(x) for x in words[:2]])
    summary = dict(entry2=dict(bytes=len(e2), blocks=len(bb), assembled=n_ins, assembled_differ=0),
                   template=tpl, image_f=dict(words=len(img_f), chain_f="== power-on words"),
                   eq_tab=dict(addr=hex(TN.EQ_TAB), words=TN.EQ_TAB_WORDS, ok=True),
                   diff=dict(nw=len(d["nw"]), pm={k: len(v) for k, v in want_pm.items()},
                             model_sites=[hex(x) for x in d["model_sites"]],
                             model_base=None if d["model_base"] is None else hex(d["model_base"]),
                             tables_base=hex(d["tables_base"])),
                   chains={"F": hex(C.B.K_F), "L": hex(C.B.K_L), "G13": hex(C.B.K_F0L13), "G14": hex(C.B.K_F0L14)},
                   lite_pool=lite_pool_part(word_at, {"L": C.B.K_L, "G13": C.B.K_F0L13, "G14": C.B.K_F0L14}))
    return summary, d


def build_env(on):
    """The environment build_floor2 --full checks and applies A5 in: FN6B_ENV + the switches on + the
    kernel env (FN6B_KERNEL_ENV + the kernel's switch names on) + NAM_MAX_BLOCKS 16 (build_floor2.main's full_env)."""
    import build_floor2 as BF2
    env = dict(BF2.FN6B_ENV, **{k: "1" for k in on})
    env.update(BF2.FN6B_KERNEL_ENV, **{k: "1" for k in on if k in BF2.FN6C_KERNEL_NAMES})
    env["NAM_MAX_BLOCKS"] = "16"
    if "NAM_STORE_LITE" in on:
        env["NAM_LITE_POOL"] = "1"                     # (fn_profile.LITE: stage_full's fail-closed check reads it)
    if "NAM_STORE_DEBUG" not in on and not BF2.fn_profile.debug():
        env["NAM_RELEASE"] = "1"                       # the release profile's NAM_RELEASE (full_build_env sets it too)
    return env


def _clean_env():
    return {k: v for k, v in os.environ.items() if k in ("NAM_FULL_A2", "NAM_FN_OVERLAY") or
            not k.startswith(("NAM_", "FN6A_", "FN6B_", "FN6C_"))}


def kernel_pm(on):
    """(the --kernel stage: NAM_FN6B=1, no NAM_FN6C) the six PM sections of nam_full2_floor.kernel_src(FN6b's
    tables_base, these switches), as fn6c_diff assembles them -> {address: [instructions]}."""
    import nam_full2_floor as K
    import fn6c_tone as TN
    assert K.FN6B and not K.FN6C, "the kernel stage: NAM_FN6B=1, NAM_FN6C unset (the switches are explicit)"
    assert TN.FN6B_TABLES_BASE == 0x297FDE        # (== stage_full.FULL_TABLE_BASE; stage_full needs the ARM env)
    secs, _syms = K.sasm.assemble(K.kernel_src(TN.FN6B_TABLES_BASE, dsp_of(on)), "nam_full2_floor.asm")
    return {s.addr: list(s.words) for s in secs if s.kind == "pm"}


def _stage_line(args, env, prefix):
    """This file's CLI (args) as a stage (fn_run.stage, cwd this folder) -> the JSON of its `prefix` line."""
    import fn_run
    out = fn_run.stage([os.path.abspath(__file__), *args], env=env, cwd=HERE)
    line = [x for x in out.splitlines() if x.startswith(prefix + " ")]
    assert line, f"fn6c_checks {args[0]}: no {prefix} line:\n{out[-3000:]}"
    return json.loads(line[-1][len(prefix) + 1:])


def kernel_child_run(on):
    """kernel_pm as a stage (FN6B_KERNEL_ENV, no FN6C variable) -> {address: [instructions]}."""
    import build_floor2 as BF2
    env = dict(_clean_env(), **BF2.FN6B_KERNEL_ENV, NAM_MAX_BLOCKS="16")
    return {int(a): ws for a, ws in _stage_line(["--kernel", sw_arg(on)], env, "KERNEL").items()}


def images_child_run(path, on):
    """images_part as a clean stage (no NAM_* / FN6B_* / FN6C_*): -> (summary, the diff's nw set)."""
    return _stage_line(["--images", path, sw_arg(on)], dict(_clean_env(), NAM_MAX_BLOCKS="16"), "IMAGES")


# ================================================================== Entry 0
def entry0_part(data, locked, linfo, finfo, on):
    """Entry 0 against the locked Entry 0 before FN6c's ARM step (A5's regions, and with NAM_STORE_TITLE ir_title's two
    exit words: stage_full.title_words, the title module itself is in the tail; with the IR / NAM slot filter too, the
    filter's two words for the Full: stage_full.filter_full_words); AFB both or neither."""
    import stage_full as sf
    import model_names
    import stage_main as sm
    _l6ia, pa = _tools()
    e0 = pa.get_entry_swapped(data, 0)
    afb, cmd = "NAM_AFB" in on, "NAM_STORE_CMD" in on
    assert afb == ("hold" in linfo) == ("afb" in finfo), \
        f"AFB both or neither: NAM_AFB {afb}, the lock's HOLD {'hold' in linfo}, finfo afb {'afb' in finfo}"
    assert cmd == ("store" in finfo), f"NAM_STORE_CMD {cmd}, finfo store {'store' in finfo}"
    if afb:
        assert linfo["hold"] > linfo["last"], "the HOLD lock's labels"
    out = dict(lock_size=linfo["size"])
    if locked is None:                                           # (standalone: the build's copy is not there)
        out.update(entry0="not compared with the locked copy (standalone)", runs=0)
        return out
    e0l = pa.get_entry_swapped(locked, 0)
    if not finfo:
        assert not (afb or cmd)
        assert e0 == e0l, "every FN6c ARM switch off, but Entry 0 differs from the locked one"
        out.update(entry0="== the locked Entry 0 byte for byte", runs=0)
        return out
    allowed = [(0, finfo["info_module"], finfo["info_module"] + finfo["info_size"]),
               (0, finfo["tail"], finfo["end"]),
               (2, sf.BOOT_SITE, sf.BOOT_SITE + 8)]
    if model_names.there(sm.Image(e0l)):                         # (both sets of model names: where the 0x4f table says which)
        want = sm.Image(e0l)
        model_names.point_feat(want, finfo["place"]["table"], bytes.fromhex(finfo["table"]))
        at = model_names.HOME + model_names.HEAD_FEAT
        assert sm.Image(e0).u32(at) == want.u32(at), "the names' module does not point at the 0x4f table"
        allowed.append((2, at, at + 4))
    title = "NAM_STORE_TITLE" in on
    assert title == ("title" in finfo), f"NAM_STORE_TITLE {title}, finfo title {'title' in finfo}"
    lite = "NAM_STORE_LITE" in on
    assert lite == bool(finfo.get("lite")), f"NAM_STORE_LITE {lite}, finfo lite {finfo.get('lite')}"
    if title:
        tw = sf.title_words(sm.Image(e0l), finfo["place"]["title"], lite)
        assert {f"{va:#x}": list(v) for va, v in tw.items()} == finfo["title"]["words"], "the title's exit words"
        assert all(sm.Image(e0).u32(va) == w for va, (_, w) in tw.items()), "the title's exit words in the image"
        allowed += [(0, va, va + 4) for va in tw]
        fw = sf.filter_full_words(sm.Image(e0l), None, lite)   # (the IR filter beside the title: the Full's two words)
        assert {f"{va:#x}": list(v) for va, v in fw.items()} == finfo.get("filter_full", {}), "the Full filter's words"
        assert all(sm.Image(e0).u32(va) == w for va, (_, w) in fw.items()), "the Full filter's words in the image"
        allowed += [(0, va, va + 4) for va in fw]
    runs = sf.entry0_diff(e0l, e0)
    bad = [r for r in runs if not any(r[0] == s and lo <= r[1] and r[2] <= hi for s, lo, hi in allowed)]
    assert not bad, f"Entry 0 differs from the locked one outside A5's regions: {[(s, hex(a), hex(b)) for s, a, b in bad[:6]]}"
    hit = {k for k, (s, lo, hi) in enumerate(allowed) for r in runs if r[0] == s and lo <= r[1] and r[2] <= hi}
    assert hit == set(range(len(allowed))), f"Entry 0: A5's regions changed {sorted(hit)}, want all {len(allowed)}"
    im, iml = sm.Image(e0), sm.Image(e0l)
    assert im.rd(INFO_TRAMP, 8) == iml.rd(INFO_TRAMP, 8), "the info trampoline 0x280ee594 differs from the locked one's"
    import fullnam_route as FR
    hole = FR.image_fn_hole(im, lite)                  # (with the settings module's room when it is in the hole)
    assert finfo["info_module"] == hole.at("info") and finfo["info_size"] <= FR.info_room() and \
        finfo["tail"] == linfo["end"] and finfo["end"] <= hole.top(), \
        "the info module is not in its room in the tables' hole, or the FN6c ARM tail reaches it"
    assert [x[2] for x in im.segs] == [x[2] for x in iml.segs], "a segment's length differs from the locked one's"
    assert im.rd(sf.BOOT_SITE, 8) == bytes.fromhex(finfo["boot_tramp"]) and iml.rd(sf.BOOT_SITE, 8) == sf.BOOT_STOCK
    out.update(runs=len(runs), regions=[(s, hex(lo), hex(hi)) for s, lo, hi in allowed],
               tail=[hex(finfo["tail"]), hex(finfo["end"])], used=finfo["used"], left=finfo["left"])
    return out


LOCK_IN = ("base", "wrap", "pre", "route", "shadow", "st_add", "st_del", "st_ins", "st_rin", "mem2a", "mem2id", "sym",
           "fn6a", "full_pid", "engine_pid", "own", "syms")          # the lock's inputs: the route's
LOCK_OUT = ("g1n", "g1q", "g3", "g2", "g4", "g5", "pre2", "wrap2", "sweep", "locked", "unlock", "last")
LOCK_HOLD = ("hold", "scan0", "cens1", "getm", "setm", "map", "follow")


def _norm(x):
    return json.loads(json.dumps(x))


def entry0_content(path, on, linfo, finfo, locked_path):
    """(the --entry0 stage, in the build's env) WHAT Entry 0 holds: the expected Entry 0 is rebuilt from the builders,
    independently of the image: the locked Entry 0 (the build's copy before FN6c's ARM step) with the lock module
    rebuilt (fullnam_lock.build on linfo's inputs, HOLD with NAM_AFB) at its place in the tables' hole
    (fullnam_route.fn6a_place) and its sites, then A5's step
    (stage_full.fn6c_apply_e0: nam_store / nam_afb on the image's own Full table / the boot stub / unbound_info's FN6c
    table and module) at places it computes itself. The image's Entry 0 == that, byte for byte; linfo / finfo (the
    build's) == what the builders return; the locked copy == the rebuilt locked Entry 0; the emmc module's descriptor
    == nam_store.DESC (NF, SPF, BASE_SEC, LO, HI)."""
    import stage_full as sf
    import stage_main as sm
    import fullnam_lock as FL
    import nam_store as NS
    _l6ia, pa = _tools()
    afb = "NAM_AFB" in on
    data = pa.load_l6ia_from_any(path)[0]
    e0, e0r = pa.get_entry_swapped(data, 0), pa.get_entry_swapped(pa.load_l6ia_from_any(locked_path)[0], 0)
    lk = {k: _norm(linfo[k]) for k in LOCK_IN + ("end", "size")}      # (the locked copy's lock: linfo's inputs)
    # the lock module from its builder
    ids = dict(nam_pid=lk["full_pid"], engine_pid=lk["engine_pid"], own=lk["own"])
    if afb:
        ids["hold"] = True
    import fullnam_route as FR0
    assert bool(linfo.get("release")) == FR0.release_profile(), "the lock's release form is not this profile's"
    if linfo.get("release"):                                          # the release's MAP / H1 (LOCK_DOC_RELEASE)
        ids["release"] = True
    a = FL.build(lk["base"], lk["wrap"], lk["pre"], lk["shadow"], lk["st_add"],
                 lk["st_del"], lk["st_ins"], lk["st_rin"], **ids)
    code = a.assemble()
    FL.check(a, code)
    code += bytes((-len(code)) & 3)
    base = lk["base"]
    want_l = dict(base=base, end=base + len(code), size=len(code), code=a.labels["pool"] - base,
                  **{k: a.labels[k] for k in LOCK_OUT + (LOCK_HOLD if afb else ())})
    assert {k: linfo.get(k) for k in want_l} == want_l, _first_diff({k: linfo.get(k) for k in want_l}, want_l)
    assert afb == ("hold" in linfo), "NAM_AFB and the lock's HOLD"
    if not afb:
        assert not {"hold", "getm", "setm", "map", "follow"} & set(linfo), "HOLD's keys without NAM_AFB"
    import fullnam_route as FR
    imr = sm.Image(e0r)
    lo, hi = FR.image_hole(imr)
    assert base == FR.fn6a_place(lk["syms"], lk["full_pid"], lk["engine_pid"])["lock"] and lo < base, \
        f"the lock at {base:#x}: not right after FN's seg0 block in the tables' hole (fullnam_route.fn6a_place)"
    assert lk["size"] == lk["end"] - base and lk["end"] <= hi and not any(imr.rd(lk["end"], hi - lk["end"])), \
        f"the locked copy: the tables' hole after the lock ({lk['end']:#x}..{hi:#x}) is not zeros"
    assert code == imr.rd(base, lk["size"]), "the lock module rebuilt != the locked copy's lock bytes"
    # the locked Entry 0: the copy with the rebuilt module at the lock's place, the sites set
    nim = sm.Image(e0r)
    nim.wr(base, code)
    for va, _stock, lab in FL.SITES:
        nim.wr(va, FL.patch_bytes(a.labels[lab]))
    nim.wr(FL.FAN_WORD, struct.pack("<I", a.labels["wrap2"] | 1))
    nim.wr(FL.TRAMP_WORD, struct.pack("<I", a.labels["pre2"] | 1))
    locked = sm.l6ia.fix_internal_crcs(bytes(nim.b))
    out_ = dict(lock_bytes=len(code), lock_rebuilt="HOLD, == the locked copy" if afb else "== the locked copy")
    assert e0r == locked, "the build's locked Entry 0 != the locked Entry 0 rebuilt from the builders"
    out_["locked_copy"] = "== rebuilt"
    # A5's step on it, from the builders, at places it computes
    template = sf.fn6c_template(data) if afb else None
    lin = dict(linfo, **want_l)
    new, info, _log = sf.fn6c_apply_e0(locked, lin, template, dict(os.environ))
    if new != e0:
        runs = sf.entry0_diff(new, e0) if len(new) == len(e0) else "(length differs)"
        raise AssertionError(f"Entry 0 != the rebuilt lock + A5's builders: {str(runs)[:600]}")
    assert _norm(info) == _norm(finfo), f"the ARM info (finfo / the json's FN6C.ARM) != the builders': " \
        f"{_first_diff(_norm(finfo), _norm(info))}"
    out_.update(entry0="== rebuilt from the builders, byte for byte", entry0_md5=hashlib.md5(e0).hexdigest())
    if "NAM_STORE_EMMC" in on:                        # the store's geometry in the image's bytes
        ecode = NS.load("emmc", "NAM_STORE_LITE" in on)[0]
        off = ecode.find(NS.DESC)
        assert off >= 0 and ecode.find(NS.DESC, off + 1) < 0, "the emmc module holds nam_store.DESC once"
        got = sm.Image(e0).rd(info["place"]["emmc"] + off, len(NS.DESC))
        magic, fmt, _z, nf, spf, bsec, lo, hi, _r = struct.unpack("<4sHHIIIHHI", got[:28])
        assert got == NS.DESC and (magic, nf, spf, bsec, lo, hi) == (b"NAMS", NS.NF, NS.SPF, NS.BASE_SEC, NS.LO, NS.HI), \
            f"the emmc module's descriptor: NF {nf}, SPF {spf:#x}, BASE {bsec:#x}, LO {lo}, HI {hi}"
        assert bsec + nf * spf == NS.END_SEC and (bsec, NS.VEND_SEC) == tuple(__import__("partition_guard").STORE_RESERVED)
        out_["descriptor"] = dict(at=hex(info["place"]["emmc"] + off), nf=nf, spf=hex(spf), base=hex(bsec),
                                  end=hex(bsec + nf * spf), lo=lo, hi=hi)
    return out_


def entry0_content_run(path, on, linfo, finfo, locked_path):
    """entry0_content as a stage with the build's environment (nam_afb's tables import nam_full_raw, which imports
    nam_full2_floor: the kernel's env must be the build's)."""
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".json", prefix="fn6c_e0_")
    with os.fdopen(fd, "w") as f:
        json.dump(dict(linfo=_norm(linfo), finfo=_norm(finfo), on=list(on)), f)
    try:
        return _stage_line(["--entry0", path, tmp, locked_path], dict(_clean_env(), **build_env(on)), "ENTRY0")
    finally:
        os.remove(tmp)


def module_checks():
    """The three module sources assemble to their committed binaries (nam_store.py / nam_afb.py / unbound_info.py
    --check: zig, in child processes; read only) -> the bins' md5s. Only with build_floor2.py --check and standalone:
    the build itself uses the committed binaries."""
    for m in ("nam_store.py", "nam_afb.py", "unbound_info.py"):
        r = subprocess.run([sys.executable, os.path.join(HERE, m), "--check"], env=_clean_env(), cwd=HERE,
                           capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, f"{m} --check:\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    return {n: md5(os.path.join(HERE, "m4", n))[:8] for n in ("nam_store_cmd.bin", "nam_store_emmc.bin", "nam_afb.bin",
                                                              "unbound_info.bin", "unbound_info_fn6c.bin",
                                                              "unbound_info_set.bin", "unbound_info_fn6c_set.bin")}


# ================================================================== geometry, reserve, room, verify
def floor_emmc_constants(path=FLOOR_EMMC):
    """STORE_RESERVED and WRITE_LO from auto/floor_emmc.py's text (a device tool: never imported here)."""
    src = open(path, encoding="utf-8").read()
    m = re.search(r"^STORE_RESERVED = \((0x[0-9A-Fa-f]+), (0x[0-9A-Fa-f]+)\)", src, re.M)
    w = re.search(r"^WRITE_LO = (0x[0-9A-Fa-f]+)", src, re.M)
    assert m and w, "floor_emmc.py: no STORE_RESERVED / WRITE_LO line"
    return (int(m[1], 16), int(m[2], 16)), int(w[1], 16)


def store_geometry_facts():
    import nam_store as NS
    import partition_guard as PG
    fe, wlo = floor_emmc_constants()
    h = lambda v: f"{v:#x}"                 # noqa: E731
    return dict(base=h(NS.BASE_SEC), spf=h(NS.SPF), files=NS.NF, end=h(NS.END_SEC), lo=NS.LO, hi=NS.HI,
                numbers=NS.NCAP, descriptor_file=0, layout=h(NS.LAYOUT), vmap=h(NS.VMAP), fmt=NS.STORE_FMT,
                put_max=NS.PUT_MAX, float_bound=NS.FLOAT_BOUND, reserved_partition_guard=[h(x) for x in PG.STORE_RESERVED],
                reserved_floor_emmc=[h(x) for x in fe], floor_emmc_write_lo=h(wlo),
                last_partition_end=h(LAST_PART_END), clearance=h(STORE_CLEARANCE), top=h(STORE_TOP))


def reserve_facts():
    h = lambda v: f"{v:#x}"                 # noqa: E731
    return dict(model_base=h(MODEL_BASE), dm=[h(MODEL_BASE), h(RESERVE_END - 1)], words=h(RESERVE_WORDS),
                cache_offset=h(CACHE_OFFSET), capacity_word=h(CAPACITY_WORD), tables_base="0x297fde (unchanged)")


def geometry_part(data):
    """Store geometry and the reserved range, against this image's partition table."""
    import nam_store as NS
    import partition_guard as PG
    _l6ia, pa = _tools()
    parts = PG.table(pa.get_entry_swapped(data, 0))
    last = max(sec + size for sec, size in parts.values())
    assert last == LAST_PART_END, f"the last partition ends at {last:#x}, not {LAST_PART_END:#x}: review the store base"
    assert NS.BASE_SEC >= last + STORE_CLEARANCE, f"store base {NS.BASE_SEC:#x} < {last:#x} + {STORE_CLEARANCE:#x}"
    assert NS.END_SEC == NS.BASE_SEC + NS.NF * NS.SPF <= STORE_TOP, hex(NS.END_SEC)
    assert (NS.BASE_SEC, NS.SPF, NS.NF, NS.END_SEC) == (0x3C0000, 0x100, 129, 0x3C8100), "the store's geometry"
    assert (NS.LO, NS.HI) == (1, 128) and NS.HI - NS.LO + 1 == NS.NF - 1 == NS.NCAP
    fe, wlo = floor_emmc_constants()
    assert NS.VBASE_SEC == NS.END_SEC and tuple(PG.STORE_RESERVED) == fe == (NS.BASE_SEC, NS.VEND_SEC), \
        f"reserved range: partition_guard {PG.STORE_RESERVED}, floor_emmc {fe}, store and versions {NS.BASE_SEC:#x}..{NS.VEND_SEC:#x}"
    assert NS.VEND_SEC <= wlo, f"floor_emmc WRITE_LO {wlo:#x} below the version region's end"
    touch = [i for i, (sec, size) in parts.items() if sec < NS.VEND_SEC and NS.BASE_SEC < sec + max(size, 1)]
    assert not touch, f"partitions {touch} touch the store"
    desc = struct.unpack("<HHIIIHHI", NS.DESC[4:28])
    assert NS.DESC[:4] == b"NAMS" and len(NS.DESC) == 32 and desc == (NS.STORE_FMT, 0, NS.NF, NS.SPF, NS.BASE_SEC, NS.LO, NS.HI, 0), desc
    bad, lines = PG.check_data(data)
    assert not bad, bad
    room = {}
    for ln_ in lines:
        f = ln_.split()
        room[int(f[1].rstrip(":"))] = (int(f[2]), int(f[5]))
    spare = {i: room[i][1] - room[i][0] for i in room}
    assert spare[0] > 0 and spare[5] > 0
    return dict(last_partition_end=hex(last), base=hex(NS.BASE_SEC), end=hex(NS.END_SEC),
                gap_sectors=hex(NS.BASE_SEC - last), reserved=[hex(x) for x in fe], write_lo=hex(wlo),
                partition_spare={str(i): spare[i] for i in sorted(spare)},
                entry0=dict(bytes=room[0][0], room=room[0][1], spare=spare[0]),
                entry5=dict(bytes=room[5][0], room=room[5][1], spare=spare[5]))


def constants_part(on, finfo):
    """The shared constants across modules (no FULLNAM import): template, reserve, capacity, the AFB template hash."""
    import nam_afb as NA
    import nam_store as NS
    import fn6c_images as C
    import stage_full as sf
    assert (NA.TPL_SECTOR, NA.TPL_OFF) == C.TEMPLATE == TEMPLATE, "the template sector (nam_afb / fn6c_images)"
    assert (NA.RESERVE_OFFSET, NA.RESERVE_WORDS, NA.CAPACITY_WORD) == (CACHE_OFFSET, RESERVE_WORDS, CAPACITY_WORD)
    assert MODEL_BASE + RESERVE_WORDS == RESERVE_END and NA.TABLE_WORDS == sf.FULL_TABLE_WORDS == 13495
    assert MODEL_BASE + NA.TABLE_WORDS <= RESERVE_END
    assert NA.SB == NS.SB, "the shared state block"
    out = dict(template=[hex(x) for x in TEMPLATE], reserve=[hex(MODEL_BASE), hex(RESERVE_END)],
               float_bound=NS.FLOAT_BOUND)
    if "NAM_AFB" in on:
        out["tpl_hash"] = hex(finfo["afb"]["tpl_hash"])
    if "NAM_STORE_CMD" in on:
        env = {k: "1" for k in on}                    # (NAM Full: AFB runs the feed, so never the feed host's bit)
        assert not NS.feed_host(env), "a NAM Full build whose Lite feed would be the feed host's"
        assert finfo["store"]["feat"] == NS.features(env, host=NS.feed_host(env)), finfo["store"]["feat"]
    return out


def l6ia_verify(path):
    import fn_run
    from upstream import TOOLS
    out = fn_run.stage([os.path.join(TOOLS, "l6ia_verify.py"), path])
    assert "ALL OK" in out, f"l6ia_verify:\n{out[-2000:]}"
    return "ALL OK"


# ================================================================== the build's own part (FULLNAM loaded)
def kernel_part(on, diff_nw_child, s2, klog=None, kline=None):
    """nam_full2_floor as the build's module graph built it (FN6c env): lay.fn6c's switches == the build's; fn6c_diff
    in this graph == the clean stage's set; the "FN6c:" stage line; FN6b's json facts (island, kinds, HV sites, F0L
    symbols)."""
    import nam_full2_floor as K
    import stage_kernel as sk
    import fn6b_island as BI
    _l6ia, pa = _tools()
    sw = dsp_of(on)
    assert getattr(K, "FN6B", False) and K.FN6C == ("NAM_FN6C" in on), "nam_full2_floor: not this build's env"
    assert K.fn6c_switches() == sw, f"nam_full2_floor's switches {K.fn6c_switches()}, the build's {sw}"
    d2 = pa.load_l6ia_from_any(s2)[0]
    _w2, ln2, _o2 = sk.blob0_tail(pa.get_entry_swapped(d2, 5))
    src, lay = K.build(tables_base=sk.BLOB0_BASE + ln2)
    assert lay.fn6c is not None and lay.fn6c["switches"] == sw, "lay.fn6c: a leaked FN6A_PINS_CHILD?"
    d = K.fn6c_diff(sw)
    assert sorted(d["nw"]) == sorted(lay.fn6c["diff_nw"]) == sorted(diff_nw_child), \
        "fn6c_diff: this graph / lay.fn6c / the clean stage disagree"
    assert K.MODEL_BASE == MODEL_BASE and K.MODEL_RESERVE_END == RESERVE_END, "MODEL_BASE / the reserve end"
    assert K.eq_tab(lay.tables_base) == 0x29B495
    if klog is not None:
        lines = [x for x in klog.splitlines() if x.startswith("FN6c:")]
        assert lines == [kline], (lines, kline)
    _secs, syms = K.sasm.assemble(src, "nam_full2_floor.asm")
    p = BI.pins()
    BI.check_pins(syms, p=p)
    kinds = lay.fn6b["kinds"]
    assert tuple(kinds) == tuple(BI.KINDS_FN6B) and lay.fn6b["k_f0l13_from"] == "K_F0L13_B1"
    sites, nop = BI.hv_sites()
    hv = {k: pm for k, (pm, _c) in sites.items()}
    n_isl, n_uh, isyms, _isecs = BI.assemble(kinds, p=p)
    uh_syms = {k: isyms[k] for k in ("UNHOOK", "UH_OURS", "UH_Q", "UH_RST", "UH_WAIT", "UH_REF", "UNHOOK_END")
               if k in isyms}
    isl_syms = {k: isyms[k] for k in BI.LABELS if k != "N" and k in isyms}
    isl = dict(n_isl=n_isl, n_uh=n_uh, ep0_n=p.ep0_n, unhook_pm=p.unhook_pm, uh_syms=uh_syms, isl_syms=isl_syms)
    lay_j = {k: v for k, v in lay.fn6c.items() if k not in ("diff_nw",)}
    return dict(d=d, lay=json.loads(json.dumps(lay_j, default=str)), island=isl, kinds=kinds,
                k_f0l13_from=lay.fn6b["k_f0l13_from"], hv_sites=hv)


def f0l_facts(res):
    """fn6b_json's F0L symbols (the pickle's assembly re-assembled)."""
    import fn6b_island as BI
    fs = f0l_syms(res)
    for x in (13, 14):
        assert fs[x]["F0L_DISP"] == BI.F0L_DISP and all(fs[x][k] == v for k, v in res["syms"][x].items())
    pick = ("F0L_DISP", "CUSTOM_AMP_ENTRY", "D_NEW", "D_REGROW", "D_LEAVE", "D_LITE", "D_OFF", "REP", "SAVE")
    return dict(syms={x: {k: hex(fs[x][k]) for k in pick if k in fs[x]} for x in (13, 14)},
                rep={k: hex(v) for k, v in sorted(fs[13].items()) if k.startswith("R_") and k in fs[14]
                     and fs[14][k] == v and v < 0x100} if "REP" in fs[13] else None)


# ================================================================== the checks
def fn6c_checks(s4, res, linfo, finfo, on, *, s2=None, s3=None, s4m=None, s4l=None, klog=None, kline=None,
                variant="FN6c", modules=True, pool=None):
    """In the build: s4 = the final staged image (after FN6c's ARM step); res = the images step's pickle; linfo /
    finfo = the lock's / FN6c's ARM step's info; on = the switches; s2 / s3 / s4m / s4l = stage_model's output, the
    images steps' s3, stage_main's output, the locked copy; modules: run module_checks (zig). Asserts; returns g2 for
    build_floor2.fn6b_json / fn6c_json."""
    import stage_full as sf
    _l6ia, pa = _tools()
    on = tuple(on)
    sf.fn6c_switches(dict({k: "1" for k in on}, NAM_FN6B="1"))   # (the Needs column)
    data = pa.load_l6ia_from_any(s4)[0]
    build = s3 is not None
    if build:                                                    # Entries 2 / 5 unchanged after their stages
        later = [pa.load_l6ia_from_any(x)[0] for x in (s3, s4m, s4l)]
        for x in later:
            assert raw(x, 2) == raw(data, 2), "Entry 2 changed after stage_kernel"
            assert pa.get_entry_swapped(x, 5) == pa.get_entry_swapped(data, 5), "Entry 5 changed after the images step"
        assert res["fn6c"]["switches"] == dsp_of(on)
    img = images_child_run(s4, on)
    if pool is not None:                                         # the profile's NAM_LITE_POOL: in Entry 5's Lite images
        lp = img["lite_pool"]["pool"]
        assert lp is pool, f"Entry 5's Lite images read the {'pool' if lp else 'IR slots'}, NAM_LITE_POOL is {pool}"
    nw_child = img.pop("_nw")
    assert len(nw_child) == img["diff"]["nw"]
    if build:                                                    # the images step's pickle: the same set
        assert res["fn6c"]["diff_nw"] == len(nw_child)
    e0 = entry0_part(data, pa.load_l6ia_from_any(s4l)[0] if s4l else None, linfo, finfo, on)
    e0c = entry0_content_run(s4, on, linfo, finfo, locked_path=s4l) if s4l else None
    geo = geometry_part(data)
    cst = constants_part(on, finfo)
    mods = module_checks() if modules else "not run (build_floor2.py --check: the committed binaries)"
    mline = f"OK {mods}" if modules else mods
    ver = l6ia_verify(s4)
    kern = kernel_part(on, nw_child, s2, klog, kline) if build else None
    summary = dict(variant=variant, switches=[k for k in SWITCHES if k in on],
                   images=img, entry0=e0, entry0_content=e0c, store=geo, constants=cst, modules=mods,
                   l6ia_verify=ver)
    print(f"FN6c checks ({variant}): all {img['entry2']['assembled']} kernel instructions == the FN6c assembly; chain F == "
          f"power-on words, EQ_TAB == nam_lite.eq_table(), template {img['template']['sector']} + {img['template']['byte']}; "
          f"Entry 0: {e0.get('entry0') or str(e0['runs']) + ' runs in A5 regions ' + str(e0['regions'])}" +
          (f"; Entry 0 {e0c['entry0']}" + (f", descriptor {e0c['descriptor']}" if "descriptor" in e0c else "")
           if e0c else "") +
          f"; lock {e0['lock_size']} B; module --checks {mline}; store {geo['base']}..{geo['end']} (last partition "
          f"{geo['last_partition_end']}, gap {geo['gap_sectors']}, reserved {geo['reserved']}); spare Entry 0 "
          f"{geo['entry0']['spare']}, Entry 5 {geo['entry5']['spare']}; l6ia_verify {ver}" +
          ("; kernel lay.fn6c == the build's switches, fn6c_diff in this graph == the clean stage's" if build else ""))
    g2 = dict(summary=summary, variant=variant)
    if build:
        g2.update(island=kern["island"], kinds=kern["kinds"], k_f0l13_from=kern["k_f0l13_from"],
                  hv_sites=kern["hv_sites"], f0l=f0l_facts(res), lay=kern["lay"], kline=kline, diff=kern["d"])
        summary["entry2"] = dict(island=kern["island"]["n_isl"])
    return g2


# ================================================================== the json
def check_json(fj, res, linfo, finfo, g2):
    """The json's FN6C dict against the built facts (the store, reserve, template and tone constants; the kernel's
    differing words; the chains; LOCK / ARM; TABLES: the tables' hole right after HOOK). Standalone (res None, g2
    without lay / diff): the same, but the kernel layout and the images pickle's facts are taken from the image checks'
    summary."""
    fc = fj["FN6C"]
    on = tuple(k for k in SWITCHES if fc["switches"][k])
    sw = dsp_of(on)
    assert fj["VARIANT"] == g2["variant"] and fj["VARIANT"].startswith("FN6c") and fc["variant"] == fj["VARIANT"]
    assert fc["dsp"] == sw
    assert ("hold" in fj["LOCK"]) == sw["afb"], "the json's LOCK: HOLD's keys without NAM_AFB (or the reverse)"
    i = lambda v: int(v, 16) if isinstance(v, str) else v     # noqa: E731
    assert fc["ARM"] == json.loads(json.dumps(finfo))
    import arm_guards
    import stage_main as sm
    t, hook = fc["TABLES"], len(arm_guards.build().assemble())
    lo, hi = (i(x) for x in t["hole"])
    assert i(t["home"]) == sm.TABLES_HOME and lo == arm_guards.CAVE + ((hook + 3) & ~3) and hi - lo == t["size"] > 0, \
        f"the json's TABLES (NAM Full: the tables in SDRAM, the hole after HOOK) {t}"
    assert {k: (i(v) if v is not None else None) for k, v in fc["LOCK"].items()} == \
        {k: (i(linfo[k]) if linfo.get(k) is not None else None) for k in ("base", "end", "size", "unlock", "last",
                                                                         "hold")}
    st = fc["STORE"]
    assert (i(st["base"]), i(st["end"]), i(st["spf"]), st["files"], st["lo"], st["hi"]) == \
        (0x3C0000, 0x3C8100, 0x100, 129, 1, 128)
    assert [i(x) for x in st["reserved_partition_guard"]] == [i(x) for x in st["reserved_floor_emmc"]] == \
        [0x3C0000, 0x3F0200]
    rs = fc["RESERVE"]
    assert (i(rs["model_base"]), i(rs["cache_offset"]), i(rs["capacity_word"])) == (MODEL_BASE, CACHE_OFFSET,
                                                                                   CAPACITY_WORD)
    assert [i(x) for x in rs["dm"]] == [0x12E2FFC, 0x12E64FB] and rs["in_use"] == sw["afb"]
    assert (i(fc["TEMPLATE"]["sector"]), i(fc["TEMPLATE"]["byte"])) == TEMPLATE
    assert i(fc["EQ_TAB"]["addr"]) == 0x29B495 and fc["EQ_TAB"]["words"] == 2020
    assert fc["FLOOD"]["FLOOD_HOLD"] == (0 if sw["flood_ride"] else 1500) and fc["FLOOD"]["FLOOD_MAX"] == 2
    assert fc["POKE"]["removed"] == sw["no_poke"] and i(fc["POKE"]["dispatch_pm"]) == 0xE4CEA
    if sw["tone"]:
        t = fc["EP_TONE"]
        assert (i(t["pm"]), t["instructions"], t["kcode2_pad"], i(t["fn_dma_abort"])) == (0xE4464, 82, 0, 0xE44B6)
        ts = fc["TONE_STATE"]
        assert ts["i0_offset"] == 32 and ts["words"] == 37 and ts["last"] == "I0 + 68"
        assert sum(f["words"] for f in ts["fields"].values()) == 37
        if "lay" in g2:
            assert g2["lay"]["tone_pm"] == 0xE4464 and g2["lay"]["kcode2_pad"] == 0
    else:
        assert fc["EP_TONE"] is None and fc["TONE_STATE"] is None
    assert (fc["POLARITY"] is not None) == sw["polarity"]
    kr = fc["KERNEL"]
    nw = len(g2["diff"]["nw"]) if "diff" in g2 else g2["summary"]["images"]["diff"]["nw"]
    assert kr["diff_nw"] == nw and (res is None or nw == res["fn6c"]["diff_nw"])
    assert len(kr["model_sites"]) == (8 if sw["afb"] else 0)
    assert (kr["model_base"] is not None) == sw["afb"]
    imd = g2["summary"]["images"]                 # (the clean stage's facts from the image and fn6c_diff)
    for k in ("model_sites", "model_base", "tables_base"):
        assert kr[k] == imd["diff"][k], f"json KERNEL.{k} {kr[k]} != fn6c_diff's {imd['diff'][k]}"
    assert kr["diff_pm"] == imd["diff"]["pm"], "json KERNEL.diff_pm"
    assert fc["IMAGES"]["items"]["chains"] == imd["chains"], f"json IMAGES.items.chains {fc['IMAGES']['items']['chains']}"
    assert fc["IMAGES"]["switches"] == sw
    if res is not None:
        assert fc["IMAGES"]["template"] == json.loads(json.dumps(res["fn6c"]["template"], default=str))
    return True


def _first_diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                return f"{path}/{k}: only in {'ours' if k in a else 'expected'}"
            r = _first_diff(a[k], b[k], f"{path}/{k}")
            if r:
                return r
        return None
    if a != b:
        return f"{path}: {str(a)[:120]} != {str(b)[:120]}"
    return None


# ================================================================== standalone
def standalone(image, jpath=None):
    """The checks on a built image without its stages: Entry 2 / 5 against the kernel assembled now (clean, in this
    process), the geometry, room, constants and l6ia_verify; the switches, LOCK and the ARM info from the json;
    check_json (without the build's pickle and kernel layout and the locked copy). -> the summary."""
    import fn6a_images as FI6
    assert not FI6.fullnam_loaded()
    if jpath is None:
        cands = [image + ".fn6c.json"]
        if image.endswith(".l6ia"):
            st = os.path.dirname(os.path.abspath(image))
            cands += [os.path.join(os.path.dirname(st), "Helix_Floor_v3.80.0_NAM_FN6C.hxf.fn6c.json")]
        jpath = next((c for c in cands if os.path.exists(c)), None)
        assert jpath, f"no .fn6c.json for {image} (tried {cands})"
    fj = json.load(open(jpath))
    fc = fj["FN6C"]
    on = tuple(k for k in SWITCHES if fc["switches"][k])
    linfo = fj["LOCK"]
    finfo = fc["ARM"]
    path = image
    if image.endswith(".hxf"):                              # (l6ia_verify and the stage take an L6IA)
        _l6ia, pa = _tools()
        tmp = os.path.join(os.environ.get("TEMP", "."), f"fn6c_checks_{os.getpid()}.l6ia")
        open(tmp, "wb").write(pa.load_l6ia_from_any(image)[0])
        path = tmp
        if "hxf_md5" in fj:
            assert md5(image) == fj["hxf_md5"], f"{image}: MD5 {md5(image)}, the json says {fj['hxf_md5']}"
    try:
        g2 = fn6c_checks(path, None, linfo, finfo, on, variant=fj["VARIANT"])
    finally:
        if path != image:
            os.remove(path)
    s = g2["summary"]
    assert s["images"]["diff"]["nw"] == fc["KERNEL"]["diff_nw"], "the json's diff count != fn6c_diff's"
    assert all(s["images"]["template"][k] == fc["TEMPLATE"][k] for k in s["images"]["template"]), "json TEMPLATE"
    check_json(fj, None, linfo, finfo, g2)
    print(f"standalone OK: {image} ({fj['VARIANT']}, json {os.path.basename(jpath)})")
    return s


if __name__ == "__main__":
    if "--images" in sys.argv:
        k = sys.argv.index("--images")
        p, swa = sys.argv[k + 1], sys.argv[k + 2]
        names = set() if swa == "none" else set(DSP) if swa == "all" else set(swa.split(","))
        assert names <= set(DSP), names
        on_ = ("NAM_FN6C",) + tuple(DSP[n] for n in DSP if n in names)
        summ, dd = images_part(p, on_)
        summ["_nw"] = sorted(dd["nw"])
        print("IMAGES " + json.dumps(summ, default=str))
    elif "--kernel" in sys.argv:
        swa = sys.argv[sys.argv.index("--kernel") + 1]
        names = set() if swa == "none" else set(swa.split(","))
        assert names <= set(DSP), names
        kp = kernel_pm(("NAM_FN6C",) + tuple(DSP[n] for n in DSP if n in names))
        print("KERNEL " + json.dumps({str(a): ws for a, ws in kp.items()}))
    elif "--entry0" in sys.argv:
        k = sys.argv.index("--entry0")
        args = sys.argv[k + 1:]
        a0 = json.load(open(args[1]))
        print("ENTRY0 " + json.dumps(entry0_content(args[0], tuple(a0["on"]), a0["linfo"], a0["finfo"],
                                                    args[2])))
    elif len(sys.argv) > 1:
        standalone(os.path.abspath(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        sys.exit(__doc__)
