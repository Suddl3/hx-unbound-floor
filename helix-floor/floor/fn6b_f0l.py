#!/usr/bin/env python3
"""FN6b B0: the F0L relink and the F0L
dispatcher. Offline; writes no file. fn6b_images / fn6c_images build the variants with build_variant and their grow
images with grow_image.

It runs in a CLEAN module graph (no FULLNAM module: importing nam_full_floor breaks nam_floor5's relink).
The FN6a kernel's symbols come from a stage (fn_run.stage) under build_floor2.FN6A_KERNEL_ENV (kernel_syms());
image F (the power-on words the grow images keep) is the caller's: word_of reads it once bound
(fn6c_images.bind_image_f binds the build's own image F); the island's re-entries, data words and the tail layout
from fn6b_island (pins-free).

F0L = image F (the power-on words) + a one-slot INSURED Lite (nam_floor5, SLOTS = 1, FN6a's three insurance
changes) + the dispatcher, all in DSP 0's dead runs, entered by E2 (Lite's text, its own save / restore), less
three report-counter stores (REP_TRIM: nam_pedal.REP_TRIM_PATCHES, R_NOSLOT / R_OWNERS / R_DMAC: 11 Block 3 and 1 Block 0
instructions; the json's F0L.LITE_REP_DROPPED names them for the host readers). The trim is on in the FN Lite layout
(nam_floor5.PAIR); the Full-only fallback, built without it, keeps the Full store's F0L.
With NAM_LAYERS (+ NAM_PAIR + NAM_NOSENT; never NAM_PEDAL) the slot runs a light capture (16 or 14 layers): the slot is
192 words, and the hot code is 1,135 instructions in Block 3's 1,135 (no spare: it needs REP_TRIM and nam_floor5's
LAYER_TRIM, which drops B3's save and restore). The insurance's save word and every data item are tail or chunk words,
so nothing else wants a Block 3 word.

Data homes:
  chunk(x) + 0 .. + 1,440   scratch (SB LB OUTBUF X HS IN) + SAVE + FTAB, placed by nam_floor5's allocator in one
                            region of 1,441 words; the region's last word (+ 1,440, pinned) is FSENT = the variant's
                            kind. The adopt copy writes the whole 1,441 (zeros but FTAB, then FSENT last). Under PAIR
                            (OUTBUF 96) the items take 1,344 words: 96 more zero words before FSENT.
  tail 0xB7038 ..           the persistent items (JOBS SLOT0 RCH0 RCH1 WCH0 FLAGREP FCH0 FCH1 LCH WADDR SLOTTAB; under
                            PAIR WCH1 and no WADDR) in N_PERSIST = 865 words, FLAGREP at 0xB733C (REP 0xB734C) in
                            both layouts (under PAIR the unused words are a pad, written 0: the items take 739
                            words, 741 with NAM_LAYERS' 192-word slot),
                            then fn6b_island.tail_layout(): I0_L, C_L, FSEEN, the adopt TCB (6) (the grow's tail run,
                            874 words); then L6SAVE = tail_layout()["END"] (0xB73A2), NOT grown: the insurance writes
                            it before any read (FN6a's 0x9B811 is inside the io run, which is code in F0L).
Code homes (the dead runs, PM instruction ranges derived from the FN6a kernel's own symbols):
  Block 3   H1  FN_PLAY .. FN_EXIT        H2  FN_GUARD .. EP0_ENTRY     LKB  LKB_PM .. + LKB_MAX
  Block 0   W_LIST (from its odd first instruction)   io + W_RNG   LK1_PRE (LKA_PM .. LK1_POST)   LKA after
            LK1_POST's role-0 head + SEND_BUF + MIRROR
  SHARED pairs (inside existing grow runs, used only with shared=True): H1's last instruction (its pair's middle word
  is shared with FN_EXIT, which the grow rewrites identically) and LK1_POST + 5 (shares a word with the live
  `IF NE RTS`). The image is merged per INSTRUCTION, so the live half of a shared word keeps image F's bits.
  CANDIDATES (not used: they would widen a plan run): EP0's 2 instructions past EP0_MAX (nw 0xE7FA7..9, uncovered,
  0 in image F) before LKB, and the pad word 0x9B8C0 after io + W_RNG.

The relink is routine level (fallback F-a built in): Lite's text and the dispatcher's are cut into fall-through
units (each ends in an unconditional JUMP / RTS outside any DO loop and delayed-branch shadow); units are packed whole
into the runs by an exact search, Lite's hot section (CODE_PM) into Block 3, its cold section and the dispatcher into
Block 0, F0L_DISP pinned first in LK1_PRE (a fixed address for both variants and every repack). No unit is split, so
no JUMP is added. (Units record their legal split points, but no split pass is implemented: with Block 0 full, a split
cannot help.)

Two variants (F0L13 / F0L14) differ only in the chunk: built from the same packing; asserted to differ only in words
that hold a chunk address (13 vs 14 at the same offset: code, tail data, DDR2 tables) or the adopt source address.
The DDR2 tables are per variant (24 words differ between the variants, 36 from image L's): both are built here at
image L's tables base (PROVISIONAL); fn6b_images (B1) gives each variant its own table block and rebuilds with it.

Dispatcher options (defaults in CAPS): ADOPT_BUSY (the adopt tests channel 0 busy first, +4; adopt_busy=False),
REGROW_NOW (a regrow joins the leave's tail: GROWK = the new kind, R1 = K_L, MODE = K_F, JUMP ISL_FOR1, whose
quiet test fails and grows in the same call, -2; regrow_now=False: the next Lite call grows), FSENT := 0 before the copy
(+1; always), shared pairs (shared=False). With the dispatcher defaults, Block 0 is exactly full untrimmed (REP_TRIM
False: the Full-only fallback's default, no PAIR) and has 1 spare trimmed (REP_TRIM True: the FN Lite layout's default).
Block 3's spare with REP_TRIM: 12 (the default kernel), 18 (PAIR + NOSENT), 0 (+ NAM_LAYERS).
"""
import contextlib
import functools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.environ.setdefault("NAM_MAX_BLOCKS", "16")
import fn6a_images as FI6  # noqa: E402  (relink, nam_floor5, sasm, the insurance, image F)
import fn6b_island as BI  # noqa: E402  (labels, data words, tail layout; pins-free)

n5, nm, sasm, L = FI6.n5, FI6.nm, FI6.sasm, FI6.L
npd = n5.npd                                        # nam_pedal: REP_TRIM_PATCHES
ROOT = os.path.dirname(HERE)

# ------------------------------------------------------------------ constants asserted against derivations
I0_UNIT = {13: 0x9A316, 14: 0x9AA72}               # PB A..F2 / G, G2 and FN6a's DSP 0 reads [unit]
CHUNK_UNIT = {13: (0xB5F07, 0xB6518), 14: (0xB65A7, 0xB6BB8)}
CHUNK_N = 1553
H4_HEAD = 143                                       # a record's render entries; the chunk follows (pb_probe)
I0_OFF = 0x24                                       # I0 = H0 + 0x24 for an amp-type block (PB, the FN6a reads)
COPY_N = 1441                                       # the adopt copy: scratch + SAVE + FTAB (1,440) + FSENT
FSENT_OFF = COPY_N - 1                              # FSENT: the chunk's last word (+ 1,440), pinned
SCRATCH = ("SB", "LB", "OUTBUF", "X", "HS", "IN")
PER_CALL = SCRATCH + ("SAVE",)
CHUNK_ITEMS = PER_CALL + ("FTAB",)
PERSIST = ("SLOT0", "RCH0", "RCH1", "JOBS", "WCH0", "FLAGREP", "FCH0", "FCH1", "LCH", "WADDR", "SLOTTAB")
if n5.PAIR:                                         # PAIR + NOSENT: a second write-back chain, no WADDR
    PERSIST = tuple(k for k in PERSIST if k != "WADDR") + ("WCH1",)
SCR_SIZES = dict(SB=576, LB=352, OUTBUF=96 if n5.PAIR else 192, X=48, HS=48, IN=16, SAVE=64)
TAIL0 = BI.TAIL[0]                                  # 0xB7038
N_PERSIST = 865                                     # the persistent words from TAIL0 (padded to it under PAIR):
                                                    #   fn6b_island.tail_layout, GROW_RUNS_PLAN's tail run (874)
REP_ADDR = 0xB734C                                  # REP (FLAGREP + 16: the census) in both layouts: host readers
FLAGREP_ADDR = REP_ADDR - 16                        #   peek it at this address
assert BI.tail_layout()["PERSIST"] == FI6.F0L_PERSIST == (TAIL0, TAIL0 + N_PERSIST), "the persistent size is not 865"
assert ("TAIL", *BI.tail_layout()["RUN"]) in BI.GROW_RUNS_PLAN, "GROW_RUNS_PLAN's tail run is not tail_layout()'s"
LK1_POST_LIVE = 5                                   # LK1_POST's role-0 head: BIT CLR, R0 = ROLE, R1 = 1, COMP, IF NE RTS
ADOPT_POLL = 3000                                   # the adopt copy's bound (DMAC0 reads); its own literal, so the
                                                    # island's POLL_MAX does not reach the grow images (Entry 5)
ADOPT_BUSY = True                                   # the adopt tests channel 0 busy first (route B's rule; see report)
REGROW_NOW = True                                   # a regrow joins the leave's tail: ISL_FOR1 grows in the same call (-2)
REP_TRIM = n5.PAIR                                  # the Lite stores no R_NOSLOT / R_OWNERS / R_DMAC (Block 3 room;
                                                    # rep_dropped()); False: Lite's text with them (read at each build).
# On with the FN Lite layout (PAIR: build_floor2.fn_lite_layout), so the Full-only fallback, whose images stages build without
# it, keeps the Full store's F0L bytes; a test may set it either way.


# ------------------------------------------------------------------ the FN6a kernel's symbols (a stage)
_KSYMS_CHILD = r"""
import json, sys, os
sys.path.insert(0, sys.argv[1])
import nam_full2_floor as K
src, lay = K.build()
secs, syms = K.sasm.assemble(src, "fn6b_f0l_k.asm")
lp = src[src.index("\nLK1_POST:"):].split("\n")[1:1 + 12]
print("KSYMS " + json.dumps(dict(syms={k: v for k, v in syms.items() if isinstance(v, int)},
                                 pm=[(s.addr, list(s.words)) for s in secs if s.kind == "pm"], lk1_post=lp)))
"""


@functools.lru_cache(maxsize=None)
def kernel_syms():
    """The FN6a kernel (nam_full2_floor under build_floor2.FN6A_KERNEL_ENV) built in a stage: its symbols, its pm
    sections and LK1_POST's first lines. The stage's environment: no NAM_* of ours, the FN6a kernel env, NAM_MAX_BLOCKS
    16 (as FN6a's build)."""
    import build_floor2 as bf2
    env = {k: v for k, v in os.environ.items() if k in ("NAM_FULL_A2", "NAM_FN_OVERLAY") or not k.startswith("NAM_")}
    env.update(bf2.FN6A_KERNEL_ENV, NAM_MAX_BLOCKS="16")
    import fn_run
    out = fn_run.stage(["-c", _KSYMS_CHILD, HERE], env=env, cwd=HERE)
    line = [x for x in out.splitlines() if x.startswith("KSYMS ")]
    assert line, f"kernel_syms: no KSYMS line:\n{out[-2000:]}"
    d = json.loads(line[-1][6:])
    d["syms"] = {k.upper(): v for k, v in d["syms"].items()}
    return d


# ------------------------------------------------------------------ image F (the caller's)
def word_of(a):
    """Image F's (= the power-on) value of normal word a. Unbound until the caller binds image F (fn6c_images.
    bind_image_f assigns this name): the grow images are never built on an image read from a file."""
    raise AssertionError("fn6b_f0l.word_of: no image F is bound (fn6c_images.bind_image_f binds the build's own)")


def nw_of_pm(pm):
    if METER_B1[0] <= pm < METER_B1[1]:                # (fn meter) Block 1: only the meter build's stubs
        return METER_B1[2] + (pm - METER_B1[0]) * 3 // 2
    return L.nw3(pm) if pm >= L.NW3 else L.nw0(pm)


METER_B1 = (0xAC000, 0xB4000, 0xB2000)                  # Block 1's 48-bit range and first normal word (fn_meter.BLOCKS)


def pair_words(pm):
    """The 3 normal words of the instruction pair holding PM address pm."""
    p = pm & ~1
    a = nw_of_pm(p)
    return a, (a, a + 1, a + 2)


def instr_words(pm):
    """The normal words instruction pm occupies (even: w0 + w1's low half; odd: w1's high half + w2)."""
    a, w = pair_words(pm)
    return (w[0], w[1]) if pm % 2 == 0 else (w[1], w[2])


# ------------------------------------------------------------------ the dead runs (PM instruction ranges)
def runs(ks=None, shared=True):
    """[(name, block, first PM, instructions)] in packing order, derived from the FN6a kernel's symbols and asserted.
    shared=True adds the two shared-pair instructions (H1's last, LK1_POST + 5)."""
    ks = ks or kernel_syms()
    s = ks["syms"]
    fn_play, fn_exit, fn_guard, ep0 = s["FN_PLAY"], s["FN_EXIT"], s["FN_GUARD"], s["EP0_ENTRY"]
    lk1_pre, lk1_post, lkb = s["LK1_PRE"], s["LK1_POST"], s["LK1_POST2"]
    assert ep0 == L.EP0_PM and lk1_pre == L.LKA_PM and lkb == L.LKB_PM
    assert (fn_play, fn_exit, fn_guard) == (0xE4D50, 0xE4F6B, 0xE4FC4), "FN6a's FN_PLAY / FN_EXIT / FN_GUARD moved"
    assert s["FN_HOOK_END"] <= ep0 and s["UNHOOK_END"] <= L.EP0_PM + L.EP0_MAX and s["LKB_END"] <= L.LKB_PM + L.LKB_MAX
    # LK1_POST's role-0 head: exactly these five, the fifth an `IF NE RTS` (DSP 0 returns there; + 5 is DSP 1 code)
    head = [x.split("//")[0].strip().rstrip(";") for x in ks["lk1_post"]
            if x.split("//")[0].strip() and not x.startswith("LK1_POST:")][:LK1_POST_LIVE]
    assert head[1].replace(" ", "") == "R0=DM(ROLE)" and head[4].replace(" ", "") == "IFNERTS", head
    # W_LIST: from its first word; the odd instruction whose pair starts one word below (a guard word) is usable
    wl = (0x9B6C1, 0x9B700)
    assert BI.GROW_RUNS_PLAN[2][1:] == (wl[0], wl[1] - wl[0])
    pm0 = L.PM0 + -(-(wl[0] - L.NW0) // 3) * 2                    # the first whole pair inside
    pm_lo = pm0 - 1 if instr_words(pm0 - 1)[0] >= wl[0] else pm0     # its predecessor's odd instruction, if in
    pm_hi = L.PM0 + (wl[1] - L.NW0) * 2 // 3
    while instr_words(pm_hi - 1)[-1] >= wl[1]:
        pm_hi -= 1
    io = (0x9B800, 0x9B8C0)                                           # io + W_RNG (0x9B8C0: the pad word, not used)
    io_lo = L.PM0 + -(-(io[0] - L.NW0) // 3) * 2
    while instr_words(io_lo)[0] < io[0]:
        io_lo += 1
    io_hi = io_lo
    while instr_words(io_hi)[-1] < io[1]:
        io_hi += 1
    lka_end = L.LKA_PM + (0x9BA5F - L.nw0(L.LKA_PM)) * 2 // 3        # SEND_BUF + MIRROR end at R3B's end 0x9BA5F
    rr = [("H1", 3, fn_play, fn_exit - fn_play - (0 if shared else 1)),
          ("H2", 3, fn_guard, ep0 - fn_guard),
          ("LKB", 3, lkb, L.LKB_MAX),
          ("LK1_PRE", 0, lk1_pre, lk1_post - lk1_pre),
          ("IO_WRNG", 0, io_lo, io_hi - io_lo),
          ("LKA_SEND", 0, lk1_post + LK1_POST_LIVE + (0 if shared else 1),
           lka_end - lk1_post - LK1_POST_LIVE - (0 if shared else 1)),
          ("W_LIST", 0, pm_lo, pm_hi - pm_lo)]
    for name, blk, a, n in rr:
        for p in (a, a + n - 1):
            assert (p >= L.NW3) == (blk == 3)
    return rr


SHARED_PM = lambda ks=None: {(ks or kernel_syms())["syms"]["FN_EXIT"] - 1, (ks or kernel_syms())["syms"]["LK1_POST"]
                             + LK1_POST_LIVE}


def run_words(rr):
    """{normal word} any instruction of the runs touches (shared words included)."""
    out = set()
    for _, _, a, n in rr:
        for p in range(a, a + n):
            out.update(instr_words(p))
    return out


def live_pm(ks=None):
    """The live instructions whose pair shares a word with a run (their bits must stay image F's)."""
    s = (ks or kernel_syms())["syms"]
    return {s["FN_EXIT"], s["LK1_POST"] + LK1_POST_LIVE - 1}


# ------------------------------------------------------------------ the chunks (Blob 0's DSP 0 record map)
@functools.lru_cache(maxsize=None)
def records():
    """{13: (I0, chunk lo, chunk hi), 14: ...}: the two big records' amp-type I0 and the chunk after the record's
    render entries. The values were derived from FN6a's Blob 0 (the record map of its DSP 0 records: each big record's
    H0 start + I0_OFF, its H4 span from H4_HEAD to the end) and checked on a unit; they are pinned here
    (I0_UNIT, CHUNK_UNIT, CHUNK_N), so the build does not read the image."""
    out = {x: (I0_UNIT[x], CHUNK_UNIT[x][0], CHUNK_UNIT[x][1]) for x in (13, 14)}
    for x, (i0, lo, hi) in out.items():
        assert hi - lo == CHUNK_N, (x, hex(lo), hex(hi))
        assert i0 == I0_UNIT[x] and (lo, hi) == CHUNK_UNIT[x], (x, hex(i0))
    return out


# ------------------------------------------------------------------ the F0L Lite layout (data) and its source
PIN = {**{k: ["CH"] for k in CHUNK_ITEMS}, **{k: ["H4"] for k in PERSIST}}
# PAIR: the persistent items are smaller (739 words), so packed from TAIL0 FLAGREP would land below FLAGREP_ADDR. The
# tail is split there: H4 (TAIL0 .. FLAGREP_ADDR) takes every item but FLAGREP, H4R (FLAGREP_ADDR .. TAIL0 +
# N_PERSIST) starts with FLAGREP (an item that does not fit H4 follows it). The words neither uses are the pad (the
# grow writes them 0), so the persistent part keeps its N_PERSIST words. Without PAIR the items fill H4 from TAIL0 to
# exactly TAIL0 + N_PERSIST with FLAGREP at FLAGREP_ADDR (lite_build and persist_end assert both).
if n5.PAIR:
    PIN.update({k: ["H4", "H4R"] for k in PERSIST}, FLAGREP=["H4R"])
PERSIST_REGIONS = ("H4", "H4R") if n5.PAIR else ("H4",)


class _Regions:
    """nam_floor5's REGIONS3 / PLACE as F0L's for the block's duration (code regions kept for Layout's code math;
    nothing is placed in them: PIN covers every item)."""

    def __init__(self, chunk_lo):
        tail = [("H4", (TAIL0, FLAGREP_ADDR)), ("H4R", (FLAGREP_ADDR, TAIL0 + N_PERSIST))] if n5.PAIR else \
            [("H4", (TAIL0, BI.H4D))]
        self.items = [("R3", (0x9B6C1 - 16, 0x9B6C1)), ("R1", n5.REGIONS3["R1"]), ("R2", (0xE6624, 0xE6634)),
                      ("RX", n5.REGIONS3["RX"]), ("CH", (chunk_lo, chunk_lo + COPY_N))] + tail

    def __enter__(self):
        R = n5.REGIONS3
        self.saved = (dict(R), dict(n5.PLACE), n5.SLOTS)
        R.clear()
        R.update(self.items)
        n5.PLACE.clear()
        n5.PLACE.update(PIN)
        n5.SLOTS = 1
        return self

    def __exit__(self, *a):
        R = n5.REGIONS3
        R.clear()
        R.update(self.saved[0])
        n5.PLACE.clear()
        n5.PLACE.update(self.saved[1])
        n5.SLOTS = self.saved[2]


def rep_dropped():
    """The report counters the F0L Lite does not store (REP_TRIM on: nam_pedal.REP_TRIM; off: none)."""
    return list(npd.REP_TRIM) if REP_TRIM else []


def trim_src(src):
    """Lite's kernel source without the REP_TRIM stores (nam_pedal.REP_TRIM_PATCHES, each exactly once; a NAM_PEDAL
    source has none left: PEDAL_PATCHES holds them)."""
    for a, b in npd.REP_TRIM_PATCHES:
        if n5.PEDAL:
            assert src.count(a) == 0, a[:70]
            continue
        assert src.count(a) == 1, a[:70]
        src = src.replace(a, b)
    return src


@contextlib.contextmanager
def trimmed_source():
    """nam_floor5.kernel_src through trim_src for the block's duration (REP_TRIM on; code_sizes and build both call
    it); put back."""
    if not REP_TRIM:
        yield
        return
    k0 = n5.kernel_src
    n5.kernel_src = lambda: trim_src(k0())
    try:
        yield
    finally:
        n5.kernel_src = k0


def lite_build(chunk_lo, l6save, tables_base, inst_bounds=None, meter_pm=None):
    """nam_floor5 (SLOTS = 1, insured with L6SAVE, REP_TRIM's stores out) at F0L's data homes. Returns (asm, lay).
    meter_pm (NAM_FN_METER=1 only): the same build with fn_meter's CALL sites and stub section (METER_PM = meter_pm)."""
    with _Regions(chunk_lo):
        with trimmed_source(), FI6.variant_source("insured", l6save), _meter(meter_pm):
            asm, lay = n5.build(tables_base=tables_base, inst_bounds=inst_bounds)
    for k, a in lay.alloc.items():
        if a < 0x100000:
            want = (chunk_lo, chunk_lo + COPY_N) if k in CHUNK_ITEMS else (TAIL0, BI.H4D)
            assert want[0] <= a < want[1], f"{k} at {a:#x} outside its home"
    fsent = chunk_lo + FSENT_OFF
    ch = lay.rg.free["CH"]
    assert ch[0] <= fsent and ch[1] == chunk_lo + COPY_N, f"the chunk items do not leave FSENT free: {ch}"
    if not n5.PAIR:                                    # (PAIR: OUTBUF 96, not 192: 96 more zero words before FSENT)
        assert ch[0] == fsent, f"the chunk items do not leave exactly FSENT free: {ch}"
    assert lay.alloc["FLAGREP"] == FLAGREP_ADDR and lay.rep == REP_ADDR, \
        f"REP at {lay.rep:#x}, not {REP_ADDR:#x}: host readers peek the census there"
    assert lay.report()["OVER (in RX)"] == 0
    return asm, lay


@contextlib.contextmanager
def _meter(pm):
    if pm is None:
        yield
        return
    import fn_meter as FM
    with FM.installed(n5, pm):
        yield


METER_GAP = 1                                           # (fn meter) a spare word after each pad's items


def meter_pads(lay, t):
    """(fn meter) The persistent tail's unused words under PAIR (the grow writes them 0; nothing reads them): H4's
    after SLOTTAB, H4R's after FLAGREP up to tail_layout's I0_L. [(lo, hi)] normal words, Block 1."""
    assert n5.PAIR, "fn meter: F0L's stubs use the PAIR layout's tail pad"
    h4, h4r = lay.rg.free["H4"], lay.rg.free["H4R"]
    assert h4[1] == FLAGREP_ADDR and h4r[1] == t["I0_L"], (h4, h4r, t)
    return [(h4[0] + METER_GAP, h4[1]), (h4r[0] + METER_GAP, h4r[1])]


def persist_end(lay):
    """The persistent part's end: TAIL0 + N_PERSIST (the items end at or below it; under PAIR the rest is pad)."""
    used = max(lay.rg.free[r][0] for r in PERSIST_REGIONS)
    why = "tail_layout, the grow's tail run (874) and the json assume N_PERSIST"
    assert used <= TAIL0 + N_PERSIST, f"the persistent items take {used - TAIL0} words, more than {N_PERSIST}: {why}"
    assert n5.PAIR or used == TAIL0 + N_PERSIST, f"the persistent items take {used - TAIL0} words, not {N_PERSIST}: {why}"
    return TAIL0 + N_PERSIST


def persist_items(lay):
    """{name: (address, words)} of the persistent items (the ones in TAIL0 .. + N_PERSIST), address order."""
    out = {k: (a, lay.sizes[k]) for k, a in lay.alloc.items() if TAIL0 <= a < TAIL0 + N_PERSIST}
    assert all(a + n <= TAIL0 + N_PERSIST for a, n in out.values()), out
    return dict(sorted(out.items(), key=lambda kv: kv[1][0]))


# ------------------------------------------------------------------ statements, units
_LBL = re.compile(r"\s*([A-Za-z_.]\w*):")


def statements(text):
    """sasm's statement split: [(kind, text)] with kind "label" / "stmt" (comments dropped)."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out = []
    for line in text.split("\n"):
        line = line.split("//")[0]
        while True:
            m = _LBL.match(line)
            if not m:
                break
            out.append(("label", m.group(1)))
            line = line[m.end():]
        for s in line.split(";"):
            if s.strip():
                out.append(("stmt", s.strip()))
    return out


def split_source(asm):
    """(head: equs etc. before the first pm section, {section name: [statements]}, tail: the data sections)."""
    st = statements(asm)
    head, secs, tail, cur = [], {}, [], None
    for k, s in st:
        if k == "stmt" and s.lower().startswith(".section"):
            kind, where = s.split()[1:3]
            if kind == "pm":
                cur = where
                secs[cur] = []
                continue
            cur = "DATA"
        if cur is None:
            head.append((k, s))
        elif cur == "DATA":
            tail.append((k, s))
        else:
            secs[cur].append((k, s))
    return head, secs, tail


class Unit:
    def __init__(self, src, idx):
        self.src, self.idx, self.items, self.n, self.splits, self.loops, self.pin = src, idx, [], 0, [], 0, None

    @property
    def labels(self):
        return [s for k, s in self.items if k == "label"]

    def __repr__(self):
        return f"<{self.src}#{self.idx} {self.n} {self.labels[:2]}>"


def units_of(stmts, src):
    """Cut a pm section into fall-through units. A unit ends after an unconditional JUMP / RTS / RTI outside every DO
    loop body (nested loops tracked as a stack) and delayed-branch shadow (after the shadow for a (DB) one). Legal
    split points (between two instructions, outside loops and shadows) are recorded per unit."""
    out, u = [], Unit(src, 0)
    open_, closing, shadow, end_after = [], [], 0, False
    for k, s in stmts:
        if k == "label":
            u.items.append((k, s))
            if s.upper() in open_:
                closing.append(s.upper())
            continue
        t = re.sub(r"\s+", " ", s.upper())
        if shadow == 0 and not open_ and u.n:
            u.splits.append(len(u.items))
        u.items.append((k, s))
        u.n += 1
        m = re.search(r"\bDO \(?(\w+)\)? UNTIL\b", t)
        assert not (m and closing), f"{src}: a DO as a loop's last instruction: {s!r}"
        for e in closing:
            open_.remove(e)
        closing = []
        if m:
            open_.append(m.group(1))
            u.loops += 1
        db = "(DB)" in t
        if shadow:
            shadow -= 1
        if db:
            shadow = 2
        uncond = re.match(r"^(JUMP|RTS|RTI)\b", t) is not None
        if uncond and db:
            end_after = True
        elif uncond and shadow == 0 and not open_:
            out.append(u)
            u = Unit(src, len(out))
            continue
        if end_after and shadow == 0 and not open_:
            out.append(u)
            u = Unit(src, len(out))
            end_after = False
    assert not open_ and shadow == 0, (src, open_)
    assert u.n == 0, f"{src}: the section ends in a fall-through ({u.n} instructions after the last transfer)"
    return out


# ------------------------------------------------------------------ the dispatcher (B0.3)
def dispatcher_src(adopt_busy=ADOPT_BUSY, regrow_now=REGROW_NOW):
    """F0L_DISP and its rows (plan B0.3's order). Entered by JUMP from the island's head test while MODE = GROWK:
    R0 = MODE, R1 = the call's kind (K_F / K_L), SV0..SV2 = stock's R0..R2, I0..I3 stock's, L0 = 0. Leaves by JUMP
    ISL_OWN (Full), ISL_FOR1 (the leave: MODE = K_F, R1 = K_L), ISL_SIL (silence) or Lite's entry (R0..R2 back).
    Equates: fn6b_island.f0l_equs + I0_13 / I0_14, D_IL / D_CL / D_FSEEN / ATCB_CP (the tail), FSENT (the variant's),
    ADOPT_POLL, LITE_ENTRY (= Lite's CUSTOM_AMP_ENTRY)."""
    busy = ("    R0 = DM(DMAC0);                     // channel 0 busy (route B's rule): silent, untouched\n"
            "    R2 = ISL_BUSYM;\n"
            "    R0 = R0 AND R2;\n"
            "    IF NE JUMP ISL_SIL;\n") if adopt_busy else ""
    fsent0 = '''    DM(FSENT) = R0;                     // FSENT := 0 (R0 = 0: the busy test fell through): a cut copy is
                                        //   never served
''' if adopt_busy else '''    R0 = 0;
    DM(FSENT) = R0;                     // FSENT := 0: a cut copy is never served
'''
    regrow = '''    R1 = K_L;                           // regrow now: into d_leave -> ISL_FOR1 with R1 = K_L, MODE = K_F; the
                                        //   quiet test fails there (C - SEEN <= N_QUIET) -> isl_gr grows GROWK now
''' if regrow_now else '''    R0 = K_F;                           // the next Lite call grows (ISL_FOR1's quiet-fail)
    DM(I_MODE) = R0;
    JUMP ISL_SIL;
'''
    return """
F0L_DISP:                               // R0 = MODE (= GROWK), R1 = the call's kind, SV0..SV2 saved
    R2 = K_F;
    COMP(R1, R2);
    IF NE JUMP d_lite;
    DM(D_FSEEN) = R1;                   // Full: a Full call since the grow (K_F is not 0; the grow writes 0)
    JUMP ISL_OWN;                       // SEEN = BLOCK_CTR, R0..R2 back, JUMP KENTRY
d_lite:                                 // a Lite call: R1 = K_L
    R0 = DM(BLOCK_CTR);
    R2 = DM(I_SEEN);
    R0 = R0 - R2;
    R2 = N_QUIET;
    COMPU(R0, R2);
    IF GT JUMP d_leave;                 // leave: no Full call for N_QUIET blocks
    R0 = DM(D_FSEEN);
    R0 = PASS R0;
    IF EQ JUMP ISL_SIL;                 // FSEEN: no Full call since the grow: silent
    R0 = I0;                            // record: which big record -> R1 = its variant
    R2 = I0_14;
    COMP(R0, R2);
    R1 = K_F0L14;
    IF EQ JUMP d_rec;
    R2 = I0_13;
    COMP(R0, R2);
    R1 = K_F0L13;
    IF NE JUMP ISL_SIL;                 // not a big record: silent
d_rec:
    R0 = DM(BLOCK_CTR);                 // live check: C - C_L <= N_QUIET
    R2 = DM(D_CL);
    R2 = R0 - R2;
    R0 = N_QUIET;
    COMPU(R2, R0);
    IF GT JUMP d_new;                   // no live Lite: adopt (or regrow)
    R0 = I0;
    R2 = DM(D_IL);
    COMP(R0, R2);
    IF NE JUMP ISL_SIL;                 // another Lite is live: at most one
    R0 = DM(I_GROWK);
    R2 = DM(FSENT);
    COMP(R0, R2);
    IF NE JUMP d_new;                   // the chunk's copy is not whole (or not this variant's): copy again
    R0 = DM(BLOCK_CTR);                 // serve
    DM(D_CL) = R0;
    R0 = DM(I_SV0);
    R1 = DM(I_SV1);
    R2 = DM(I_SV2);
    JUMP CUSTOM_AMP_ENTRY;              // E2: Lite's own entry with stock's registers
d_new:                                  // R1 = this record's variant
    R0 = DM(I_GROWK);
    COMP(R0, R1);
    IF NE JUMP d_regrow;                // regrow: another variant resident
""" + busy + fsent0 + """    DM(D_IL) = I0;                      // adopt: the census, then one TCB copies the chunk's 1,441 words
    R0 = DM(BLOCK_CTR);
    DM(D_CL) = R0;
    R0 = DFLSH;                         // (HRM, as the island: flush, CP 0, enable with CHEN, then CP)
    DM(DMAC0) = R0;
    R0 = 0;
    DM(CPEP0) = R0;
    R0 = DEN_CHEN;
    DM(DMAC0) = R0;
    R0 = ATCB_CP;
    DM(CPEP0) = R0;
    R2 = ADOPT_POLL;
d_pl:
    R2 = R2 - 1;
    IF EQ JUMP d_off;
    R0 = DM(DMAC0);
    R0 = FEXT R0 BY 20:5;               // DMAS / CHS / 22 / 23 / EXTS: the island's poll (unit-verified bits)
    IF NOT SZ JUMP d_pl;
d_off:
    R0 = 0;
    DM(DMAC0) = R0;                     // channel 0 off; this call silent (FSENT is checked on the next)
    JUMP ISL_SIL;
d_regrow:
    DM(I_GROWK) = R1;                   // the only writer of GROWK, always with MODE = K_F (below)
""" + regrow + """d_leave:
    R0 = K_F;
    DM(I_MODE) = R0;
    JUMP ISL_FOR1;                      // the island drains, unhooks and swaps to L (R1 = K_L)
"""


DISP_EXITS = ("ISL_OWN", "ISL_FOR1", "ISL_SIL", "CUSTOM_AMP_ENTRY")


# ------------------------------------------------------------------ packing
FULL_STEPS = 2_000_000     # _dfs with `full`: the most placements it tries before it gives up (None)


def _sums(sizes, cap):
    """The subset sums of sizes up to cap (a set)."""
    got = {0}
    for n in sizes:
        got |= {g + n for g in got if g + n <= cap}
    return got


def _dfs(items, caps, pin=None, full=(), steps=FULL_STEPS):
    """Exact search: assign every item (size) to a bin (cap) with no bin over. items sorted descending; pin = {item
    index: bin}. Returns [bin per item] or None. Spare is allowed (caps are upper bounds), except in the bins `full`
    names (exactly full). Bins with the same room left are tried once per item (they are interchangeable), a full bin
    and a spare-allowed one apart. With `full`: None at once when no subset of the free items fills a full bin's room,
    and None after `steps` placements (bounded: the caller keeps its other packing)."""
    order = sorted(range(len(items)), key=lambda i: (-(pin is not None and i in pin), -items[i], i))
    left = list(caps)
    out = [None] * len(items)
    for i, b in (pin or {}).items():
        left[b] -= items[i]
        out[i] = b
        if left[b] < 0:
            return None
    free = [i for i in order if out[i] is None]
    full = set(full)
    if full:
        sums = _sums([items[i] for i in free], max(left[b] for b in full))
        if any(left[b] not in sums for b in full):
            return None
    budget = [steps if full else None]

    def go(k):
        if k == len(free):
            return all(left[b] == 0 for b in full)
        i = free[k]
        seen = set()
        for b in range(len(caps)):
            key = (left[b], b in full)
            if left[b] >= items[i] and key not in seen:
                seen.add(key)
                if budget[0] is not None:
                    if budget[0] <= 0:
                        return False
                    budget[0] -= 1
                left[b] -= items[i]
                out[i] = b
                if go(k + 1):
                    return True
                left[b] += items[i]
                out[i] = None
        return False
    return out if go(0) else None


FILL = ("H2",)          # runs packed exactly full when a packing can: H2's last instructions are KCODE's tail, where
#                          NAM_AFB puts fn_cap (fn6c_images.check_model_sites_code: every such word is F0L code)


def pack(units3, units0, rr, f0l_unit):
    """Pack the Block 3 units into the Block 3 runs and the Block 0 units into the Block 0 runs, whole (no JUMP added).
    f0l_unit (the unit starting at F0L_DISP) is pinned first in LK1_PRE. Returns {run name: [units]} or raises with
    the deficit."""
    out = {}
    for blk, us in ((3, units3), (0, units0)):
        bins = [r for r in rr if r[1] == blk]
        caps = [r[3] for r in bins]
        need, room = sum(u.n for u in us), sum(caps)
        assert need <= room, f"Block {blk}: {need} instructions against {room}: DOESN'T FIT by {need - room} before JUMPs"
        pin = {}
        if f0l_unit in us:
            pin[us.index(f0l_unit)] = [r[0] for r in bins].index("LK1_PRE")
        a = _dfs([u.n for u in us], caps, pin)
        assert a is not None, f"Block {blk}: no whole-unit packing of {[u.n for u in us]} into {caps} (F-a: split)"
        fill = [b for b, r in enumerate(bins) if r[0] in FILL]
        if any(sum(u.n for u, x in zip(us, a) if x == b) < caps[b] for b in fill):
            a = _dfs([u.n for u in us], caps, pin, fill) or a     # (none: the first packing; the images step's
            #                                                       model-site check then names the uncovered word)
        for (name, *_), cap in zip(bins, caps):
            got = [u for u, b in zip(us, a) if bins[b][0] == name]
            got.sort(key=lambda u: (u is not f0l_unit, -u.n, u.src, u.idx))
            out[name] = got
    return out


def emit(rr, placed):
    """The code part of the source: one pm section per run, its units in order."""
    lines = []
    for name, blk, a, n in rr:
        lines.append(f"// ---- {name} (Block {blk}): {n} instructions at PM {a:#x}")
        lines.append(f".section pm {a:#x}")
        for u in placed.get(name, []):
            for k, s in u.items:
                lines.append(f"{s}:" if k == "label" else f"    {s};")
    return "\n".join(lines) + "\n"


def stmt_text(stmts):
    return "\n".join(f"{s}:" if k == "label" else (f"    {s};" if not s.startswith(".") else s) for k, s in stmts) + "\n"


# ------------------------------------------------------------------ the build
def tail_words(lay, kinds, x, chunk_lo, adopt_src):
    """The tail after the persistent items: tail_layout()'s words (census 0, the adopt TCB) and L6SAVE."""
    n_p = persist_end(lay) - TAIL0
    t = BI.tail_layout(n_p)
    tcb = t["ADOPT_TCB"][0]
    # [CP, EM, EI, IC, IM, II] (fn6a_images.TCB_WORDS order); CP 0: the copy is the chain's only TCB
    words = {t["I0_L"]: 0, t["C_L"]: 0, t["FSEEN"]: 0}
    for k, v in enumerate([0, 1, adopt_src, COPY_N, 1, chunk_lo]):
        words[tcb + k] = v
    l6save = t["END"]                                  # write-before-read (Lite's entry saves L6 there): not
    assert l6save < BI.H4D                             #   grown, a free tail word below the island's H4 data
    return t, words, l6save, (tcb + 5) & 0x7FFFF


def build_variant(x, kinds=None, adopt_src=None, tables_base=None, shared=True, inst_bounds=None, ks=None,
                  adopt_busy=ADOPT_BUSY, regrow_now=REGROW_NOW):
    """One F0L variant (x = 13 / 14): asm (Lite + dispatcher, packed), layout, symbols, the packing, the tail."""
    ks = ks or kernel_syms()
    kinds, adopt_src, tables_base = real_values(x, kinds, adopt_src, tables_base, refuse=False)
    rec = records()
    i0, chunk_lo, chunk_hi = rec[x]
    # pass 1: the layout (L6SAVE's address depends on the persistent end; any spare word gives the same layout)
    _a, lay0 = lite_build(chunk_lo, BI.H4D - 1, tables_base, inst_bounds)
    t, tw, l6save, atcb_cp = tail_words(lay0, kinds, x, chunk_lo, adopt_src[x])
    asm, lay = lite_build(chunk_lo, l6save, tables_base, inst_bounds)
    assert lay.alloc == lay0.alloc and persist_end(lay) == persist_end(lay0)
    fsent = chunk_lo + FSENT_OFF                       # pinned: the chunk's last word (lite_build: left free)
    assert lay.rg.free["CH"][0] <= fsent < lay.rg.free["CH"][1] == chunk_lo + COPY_N
    n_persist = t["PERSIST"][1] - t["PERSIST"][0]           # (persist_end holds the guard: this restates it)
    assert n_persist == N_PERSIST, \
        f"{n_persist} persistent words, not {N_PERSIST}: tail_layout, the grow's tail run and the json assume it"
    meter = None
    if os.environ.get("NAM_FN_METER") == "1":            # the cycles-meter test image (fn_meter.py; off: never read)
        asm, lay, meter = _metered_variant(asm, lay, chunk_lo, l6save, tables_base, inst_bounds, t)
    head, secs, tail = split_source(asm)
    meter_st = secs.pop("METER_PM", None)
    assert (meter_st is None) == (meter is None)
    assert list(secs) == ["CODE_PM", "COLD_PM"], list(secs)
    hot, cold = units_of(secs["CODE_PM"], "hot"), units_of(secs["COLD_PM"], "cold")
    if meter is not None:
        assert [u.n for u in hot] == meter["hot_n"] and [u.n for u in cold] == meter["cold_n"], \
            "fn meter: the CALL sites changed the units"
    eq = dict(BI.f0l_equs(kinds), I0_13=rec[13][0], I0_14=rec[14][0], D_IL=t["I0_L"], D_CL=t["C_L"],
              D_FSEEN=t["FSEEN"], ATCB_CP=atcb_cp, FSENT=fsent, ADOPT_POLL=ADOPT_POLL)
    dsrc = "".join(f".equ {k}, {v:#x}\n" for k, v in eq.items())
    dst = statements(dispatcher_src(adopt_busy, regrow_now))
    disp = units_of(dst, "disp")
    f0l = disp[0]
    assert f0l.labels[0] == "F0L_DISP"
    rr = runs(ks, shared)
    placed = pack(hot, cold + disp, rr, f0l)
    msrc = ""
    if meter is not None:
        import fn_meter as FM
        msrc, meter["jumps"] = FM.place(meter_st, meter["pads"])
    src = stmt_text(head) + dsrc + emit(rr, placed) + msrc + stmt_text(tail)
    secs_a, syms = sasm.assemble(src, f"f0l{x}.asm")
    syms = {k: v for k, v in syms.items() if isinstance(v, int)}
    # every run's section fits its run
    pmsec = {s.addr: len(s.words) for s in secs_a if s.kind == "pm"}
    for name, blk, a, n in rr:
        assert pmsec.get(a, 0) <= n, f"{name}: {pmsec.get(a)} instructions in {n}"
    assert syms["F0L_DISP"] == dict((r[0], r[2]) for r in rr)["LK1_PRE"], "F0L_DISP is not LK1_PRE's first"
    assert syms["REP"] == REP_ADDR, f"REP at {syms['REP']:#x}, not {REP_ADDR:#x}: host readers peek the census there"
    if meter is not None:
        key = lambda pl: {k: [(u.src, u.idx, u.n) for u in us] for k, us in pl.items()}          # noqa: E731
        assert key(placed) == key(pack(meter.pop("hot_r"), meter.pop("cold_r") + disp, rr, f0l)), \
            "fn meter: the packing moved"
        msecs = [sc for sc in secs_a if sc.kind == "pm" and METER_B1[0] <= sc.addr < METER_B1[1]]
        assert msecs, "fn meter: no stub section"
        for sc in msecs:
            a0, a1 = nw_of_pm(sc.addr), nw_of_pm(sc.addr) + (len(sc.words) + 1) // 2 * 3
            assert any(lo <= a0 and a1 <= hi for lo, hi in meter["pad_nw"]), f"fn meter: a stub outside its pad {a0:#x}"
        meter["sections"] = [(sc.addr, len(sc.words)) for sc in msecs]
    return dict(x=x, asm=src, lay=lay, syms=syms, secs=secs_a, runs=rr, placed=placed, i0=i0, chunk=(chunk_lo, chunk_hi),
                fn_meter=meter,
                fsent=fsent, n_persist=n_persist, items=persist_items(lay), rep_dropped=rep_dropped(), tail=t,
                tail_words=tw, l6save=l6save, atcb_cp=atcb_cp, kinds=kinds, eq=eq,
                hot=hot, cold=cold, disp=disp, adopt_src=adopt_src[x], tables_base=tables_base,
                n_hot=sum(u.n for u in hot), n_cold=sum(u.n for u in cold), n_disp=sum(u.n for u in disp),
                pm_used={r[0]: pmsec.get(r[2], 0) for r in rr})


def _metered_variant(asm, lay, chunk_lo, l6save, tables_base, inst_bounds, t):
    """(NAM_FN_METER=1) The variant's Lite rebuilt with fn_meter's CALL sites and stubs; every item, unit and run
    placement asserted to be the release build's (asm, lay). The stubs go in the tail pads (meter_pads), cut by
    fn_meter.place. Returns (asm, lay, meter info)."""
    import fn_meter as FM
    _h, secs, _t = split_source(asm)
    hot_r, cold_r = units_of(secs["CODE_PM"], "hot"), units_of(secs["COLD_PM"], "cold")
    pad_nw = meter_pads(lay, t)
    pads = FM.pad_pms(pad_nw, METER_B1[2])
    masm, mlay = lite_build(chunk_lo, l6save, tables_base, inst_bounds, meter_pm=pads[0][0])
    assert mlay.alloc == lay.alloc and mlay.rg.free == lay.rg.free and mlay.ddr2_to == lay.ddr2_to, "fn meter: an item moved"
    assert (mlay.n_code, mlay.n_cold) == (lay.n_code, lay.n_cold)
    return masm, mlay, dict(pads=pads, pad_nw=pad_nw, hot_r=hot_r, cold_r=cold_r, hot_n=[u.n for u in hot_r],
                            cold_n=[u.n for u in cold_r])


ADOPT_SRC_PLACEHOLDER = {13: 0x2C0000, 14: 0x2C0600}   # the old placeholder (past Blob 0's cap): refused, kept for
#   fn6b_images' own S4 check
REFUSED_ADOPT = (ADOPT_SRC_PLACEHOLDER, {13: 0x2A0000, 14: 0x2A0600})   # + the stale snapshot values: never used


def real_values(x, kinds=None, adopt_src=None, tables_base=None, refuse=True):
    """The fixed values (fn6b_images: KINDS, ADOPT_SRC, TABLES_BASE per variant) for whatever is not given.
    refuse (the default): the placeholders are refused (KINDS_PLACEHOLDER, the old adopt sources,
    image L's tables base). build_variant passes explicit values through (refuse=False), so tests can build a
    deliberate mutant (fn6b_images' S1 check at image L's base, B0's synthetic kind)."""
    import fn6b_images as GI
    kinds = kinds or GI.KINDS
    adopt_src = adopt_src or GI.ADOPT_SRC
    tables_base = tables_base or GI.TABLES_BASE[x]
    BI.check_kinds(kinds)
    if not refuse:
        return kinds, adopt_src, tables_base
    assert kinds != BI.KINDS_PLACEHOLDER, "fn6b_f0l: the placeholder kinds are refused (fn6b_images.KINDS)"
    assert all(adopt_src[y] != r[y] for r in REFUSED_ADOPT for y in (13, 14)),         "fn6b_f0l: a placeholder adopt source is refused (fn6b_images.ADOPT_SRC)"
    assert tables_base != GI.FULL_END, "fn6b_f0l: image L's tables base is refused (fn6b_images.TABLES_BASE)"
    return kinds, adopt_src, tables_base


# ------------------------------------------------------------------ images
def code_words(v):
    """{PM address: 48-bit instruction} of the variant's code."""
    out = {}
    for s in v["secs"]:
        if s.kind == "pm":
            for k, w in enumerate(s.words):
                out[s.addr + k] = w
    return out


def data_words(v):
    """{address: word} of the variant's internal dm sections (boot data), and its DDR2 tables."""
    internal, ddr2 = {}, {}
    for s in v["secs"]:
        if s.kind == "dm":
            for k, w in enumerate(s.words):
                (internal if s.addr + k < 0x100000 else ddr2)[s.addr + k] = w
    return internal, ddr2


def grow_image(v, ks=None):
    """{normal word: value} the variant's grow writes over GROW_RUNS_PLAN's runs (R1 .. TAIL; SENT is fn6b_images'):
    image F's words with the code merged per instruction pair, the persistent boot data, the tail words.
    Also returns the adopt source (1,441 words: the chunk's image, FSENT last)."""
    ks = ks or kernel_syms()
    code = code_words(v)
    internal, _ddr2 = data_words(v)
    img = {}
    runs_plan = [r for r in BI.GROW_RUNS_PLAN if r[0] != "SENT"]
    for name, a, n in runs_plan:
        if name == "TAIL":
            assert (a, n) == v["tail"]["RUN"], (hex(a), n, v["tail"]["RUN"])
        for k in range(n):
            img[a + k] = word_of(a + k)
    code_nw = set()                                        # (fn meter: the stubs' words in the tail are code)
    for p in sorted(code):                                 # per instruction: only the words it occupies change
        a, ws = pair_words(p)
        ins = list(L.unpack48([img.get(w, word_of(w)) for w in ws]))
        ins[p & 1] = code[p]
        new = dict(zip(ws, L.pack48(ins)))
        for w in instr_words(p):
            assert w in img, f"code at pm {p:#x} writes {w:#x}, outside the grow runs"
            img[w] = new[w]
            code_nw.add(w)
    chunk_lo = v["chunk"][0]
    src = [0] * COPY_N
    for a, w in internal.items():
        if chunk_lo <= a < chunk_lo + COPY_N:
            src[a - chunk_lo] = w
        else:
            assert TAIL0 <= a < BI.H4D, f"Lite boot data at {a:#x}: neither the chunk nor the tail"
            img[a] = w
    for a, w in v["tail_words"].items():
        assert a in img and a not in internal
        img[a] = w
    for a in range(TAIL0, v["tail"]["END"]):
        if a not in internal and a not in v["tail_words"] and a not in code_nw:
            img[a] = 0                                     # (unused persistent words: the grow writes 0)
    src[COPY_N - 1] = v["kinds"].k_f0l13 if v["x"] == 13 else v["kinds"].k_f0l14
    ft = v["lay"].alloc["FTAB"]
    assert all(src[a - chunk_lo] == 0 for a in range(chunk_lo, chunk_lo + COPY_N - 1) if not ft <= a < ft + 144), \
        "a chunk word other than FTAB / FSENT has boot data (the adopt zero-fill would not be its boot value)"
    return img, src


# ------------------------------------------------------------------ asserts
def check_image(v, img, ks=None):
    """B0.2's asserts on one variant's grow image:
      * no live DSP 0 word written: every word that differs from image F is a run word (a dead instruction's) or a
        tail word; a shared word keeps its live instruction's bits (instruction-level compare);
      * no island span / island H4 data / tail-top word (0xB73B0..) written;
      * image F's live words identical: every word of the grow runs outside the runs' instructions and the tail use
        equals image F."""
    ks = ks or kernel_syms()
    rr = v["runs"]
    dead = run_words(rr)
    live = live_pm(ks)
    tail = set(range(TAIL0, v["tail"]["END"]))
    allowed = [(lo, hi) for name, lo, hi in BI.GROW_ALLOWED if name != "SENT"]
    assert all(any(lo <= a < hi for lo, hi in allowed) for a in img), "a grow word outside GROW_ALLOWED"
    plan = {d + k for name, d, n in BI.GROW_RUNS_PLAN if name != "SENT" for k in range(n)}
    assert set(img) == plan, "the grow image is not exactly the grow runs"
    assert v["l6save"] not in img and not BI.SPAN[0] <= v["l6save"] < BI.SPAN[1]
    span = set(range(*BI.SPAN))
    bad = [a for a, w in img.items() if w != word_of(a) and a not in dead and a not in tail]
    assert not bad, f"{len(bad)} live words changed, first {bad[:4]}"
    assert not [a for a in img if a in span or BI.H4D <= a < 0xB73B8], "the grow image writes the island's words"
    for p in live:
        a, ws = pair_words(p)
        ins_f = L.unpack48([word_of(w) for w in ws])
        ins_g = L.unpack48([img[w] for w in ws])
        assert ins_f[p & 1] == ins_g[p & 1], f"the live instruction {p:#x} changed in a shared word"
    keep = [a for a in img if a not in dead and a not in tail]
    assert all(img[a] == word_of(a) for a in keep)
    return dict(words=len(img), changed=sum(1 for a, w in img.items() if w != word_of(a)), live_kept=len(keep),
                shared_live=sorted(hex(p) for p in live))


def _deltas(v13, v14):
    """The address deltas two variants may differ by: the chunk's, and the tables base's (when they differ)."""
    d = {v14["chunk"][0] - v13["chunk"][0]}
    if v14["tables_base"] != v13["tables_base"]:
        d.add(v14["tables_base"] - v13["tables_base"])
    return d


CODE_DELTA_SHIFTS = (0, 1)    # the fields a code delta may sit in: the built variants use 0 (154) and 1 (1)


def _by_delta(a, b, ds):
    """b - a is one of the deltas, over the WHOLE 32-bit word (every real tail / FTAB / table delta is a
    whole-word one; a low-19-bit compare would pass a word whose high bits differ)."""
    x = (b - a) & 0xFFFFFFFF
    return any(x == (dd & 0xFFFFFFFF) for dd in ds)


def _sibling_refs(v, img, src, sib):
    """Where variant v names the sibling record's chunk sib = (lo, hi): code instructions with the address
    at a CODE_DELTA_SHIFTS field, grow-image data words (not code words) and adopt-source words by the whole word or its
    low 19 bits, table words by the whole word. A builder that left a word unrelocated (still the other variant's
    address) shows here; the built variants have none."""
    lo, hi = sib
    code = code_words(v)
    cnw = set()
    for p in code:
        cnw.update(pair_words(p)[1])
    inn = lambda w: lo <= (w & 0xFFFFFFFF) < hi or lo <= (w & 0x7FFFF) < hi                   # noqa: E731
    return dict(code=[hex(p) for p, w in code.items() if any(lo <= ((w >> s) & 0xFFFFFFFF) < hi
                                                                for s in CODE_DELTA_SHIFTS)],
                data=[hex(a) for a, w in img.items() if a not in cnw and inn(w)],
                adopt=[k for k, w in enumerate(src) if inn(w)],
                tables=[hex(a) for a, w in data_words(v)[1].items() if lo <= w < hi])


def variant_diff(v13, v14, img13, img14, src13, src14):
    """The two variants differ only by class: an instruction / word whose value differs by an address delta (the
    chunk's; the tables base's when the variants have their own table blocks) in an address field (code: shifted to
    a CODE_DELTA_SHIFTS field; data: the whole word), or the adopt TCB's source / FSENT (the kind). Neither variant
    may name the other's chunk anywhere (_sibling_refs: an unrelocated word). Returns the counts by class."""
    ds = _deltas(v13, v14)
    d = v14["chunk"][0] - v13["chunk"][0]
    c13, c14 = code_words(v13), code_words(v14)
    assert set(c13) == set(c14), "the variants' code is not at the same addresses"
    code_diff = [p for p in c13 if c13[p] != c14[p]]
    for p in code_diff:
        x = c14[p] - c13[p]
        assert any(x == dd << sh for dd in ds for sh in CODE_DELTA_SHIFTS), \
            f"code {p:#x}: differs by {x:#x}, not an address delta {[hex(dd) for dd in ds]} at shift {CODE_DELTA_SHIFTS}"
    ddiff = [a for a in img13 if img13[a] != img14.get(a)]
    assert set(img13) == set(img14)
    tcb = v13["tail"]["ADOPT_TCB"][0]
    data_d, other = [], []
    code_nw = set()
    for p in code_diff:
        code_nw.update(pair_words(p)[1])
    for a in ddiff:
        if a in code_nw:
            continue
        if a == tcb + 2:
            other.append(("adopt source", a))
        elif _by_delta(img13[a], img14[a], ds):
            data_d.append(a)
        else:
            raise AssertionError(f"tail word {a:#x} differs by {(img14[a] - img13[a]) & 0xFFFFFFFF:#x}: not an address")
    sd = [k for k in range(COPY_N) if src13[k] != src14[k]]
    for k in sd:
        if k == COPY_N - 1:
            continue
        assert _by_delta(src13[k], src14[k], ds), f"FTAB word {k} differs by {(src14[k] - src13[k]) & 0xFFFFFFFF:#x}"
    sym_diff = sorted(k for k in v13["syms"] if v13["syms"][k] != v14["syms"].get(k) and k not in v13["eq"])
    syms_same = sym_diff
    for x, v, img, src, sib in ((13, v13, img13, src13, v14["chunk"]), (14, v14, img14, src14, v13["chunk"])):
        hits = _sibling_refs(v, img, src, (sib[0], sib[1] + 1))
        assert not any(hits.values()), f"variant {x} names the sibling chunk {sib[0]:#x}..{sib[1]:#x} (unrelocated?): " \
            + ", ".join(f"{k} {h[:4]} ({len(h)})" for k, h in hits.items() if h)
    return dict(code=len(code_diff), data=len(data_d), other=other, ftab=len(sd) - 1, delta=d,
                deltas=sorted(ds), syms_same=syms_same)


def tables_check(v13, v14, ref_tables, ref_base=None):
    """F0L's DDR2 tables, compared word by word at the same OFFSET from each one's tables base: against a reference
    (image L's, at ref_base; default v13's own base) and between the variants. A word that differs holds an internal
    data address (both values below 0x100000), or an address inside the tables (it moves with the base); between the
    variants, by an address delta (_deltas). Each variant has its own table block in Blob 0 (fn6b_images.TABLES_BASE)."""
    t13, t14 = data_words(v13)[1], data_words(v14)[1]
    b13, b14 = v13["tables_base"], v14["tables_base"]
    ref_base = b13 if ref_base is None else ref_base
    o13 = {a - b13: w for a, w in t13.items()}
    o14 = {a - b14: w for a, w in t14.items()}
    oref = {a - ref_base: w for a, w in ref_tables.items()}
    assert set(o13) == set(o14) == set(oref), "the table blocks differ in shape"
    dl = b13 - ref_base
    vs_l = [k for k in o13 if o13[k] != oref[k]]
    bad = [k for k in vs_l if not (o13[k] < 0x100000 and oref[k] < 0x100000) and o13[k] - oref[k] != dl]
    assert not bad, f"{len(bad)} table words differ from the reference by other than an address, first offset {bad[0]}"
    ds = _deltas(v13, v14)
    vv = [k for k in o13 if o13[k] != o14[k]]
    assert all(_by_delta(o13[k], o14[k], ds) for k in vv), "a variant table word differs by other than an address delta"
    return dict(words=len(t13), differ_from_L=len(vs_l), differ_13_14=len(vv),
                internal_vs_L=sum(1 for k in vs_l if o13[k] < 0x100000), bases=(hex(b13), hex(b14)))


def fit_table(v13):
    """The packing table, measured."""
    rr = v13["runs"]
    rows = []
    for name, blk, a, n in rr:
        us = v13["placed"].get(name, [])
        rows.append(dict(run=name, block=blk, pm=hex(a), nw=hex(nw_of_pm(a)), room=n, used=sum(u.n for u in us),
                         units=[f"{u.src}:{u.labels[0] if u.labels else '?'}({u.n})" for u in us]))
    per = {}
    for b in (3, 0):
        per[b] = dict(room=sum(r[3] for r in rr if r[1] == b), used=sum(x["used"] for x in rows if x["block"] == b))
    return rows, per
