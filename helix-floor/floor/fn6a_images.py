#!/usr/bin/env python3
"""FN6a images: image L, its L5 / L6 insurance variant, image F from
a staged Entry 2, the two TCB chains and the Blob 0 append, on the build's own staged Entry 2 / Entry 5. Offline.

    python fn6a_images.py --fn6a-append S_IN S_OUT RES.pkl [--variant plain|insured] [--no-check] [--stall N]
    python fn6a_images.py --lite-end FULL_END

Base: the staged image's Entry 5, whose Blob 0 ends with Full's model table (stage_kernel appends it last), so image
L's tables start at Blob 0's end.

Image L (B1): fn6_relink.py's placement, imported unchanged: nam_floor5 with SLOTS = 2, R3' split at the
island span 0x9B8C1..0x9B960 (R3 below, R3B above), SLOT0 / SLOT1 in the H4 tail from 0xB7098 (Block 1): to 0xB7214
with 190-word slots, to 0xB7218 with the 192-word slots of NAM_PEDAL / NAM_LAYERS (slot_span), every other item pinned
to its old block; the read-only tables after Full's table in Blob 0.

Insurance variant (B2, "insured"): three changes to Lite's source, made in this process only (nam_floor5.kernel_src
is wrapped, then put back):
  * entry: stock's L6 saved to L6SAVE, then L6 = 0 (beside L0..L5 = 0), so stock's L6 / B6 can never move the
    slot-table reads DM(S_*, I6) under a pre-modify wrap;
  * after the mix stores S_MR: L5 = 0, so pump's DM(0, I5) sentinel read is not done with L5 = 512 (HIST's ring);
  * exit (before RTS (LR), the only way out): L6 = DM(L6SAVE).
  L6SAVE is a word of R3's spare (Block 0: no fetch conflict with the code in Block 3), the first one the layout
  leaves; R2's spare, where A3's sentinel may go, is not touched.

Image F (B3): what a staged Entry 2's LDR stream leaves in the swap ranges (relink.boot_image): the power-on words.

Blob 0 (B4): [Full's table (unchanged)][Lite tables][chain F][chain L][chain F0L reserve 42][image F]
[image L]; K_F / K_L (/ K_F0L) = the chains' DDR2 addresses (the F0L slot and ~3.4K words of cap are kept for FN6b's grow chain and image).
`blob0_plan` fixes every address from sizes alone; `blob0_append` fills it from the images.
"""
import ast
import contextlib
import os
import re
import struct
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import fn6_relink as RL  # noqa: E402  (the gate's placement and Blob 0 layout; imported, never edited)
import fn6a_island as ISLAND  # noqa: E402  (pins-free: IMAGE_L_SLOT)
import fn1_layout  # noqa: E402  (constants only: the host member's instance size)

n5, nm, sasm, L = RL.n5, RL.nm, RL.sasm, RL.L
ssim = nm.ssim
pa, l6ia = RL.pa, RL.l6ia
BLOB0_BASE, BLOB0_CAP = RL.BLOB0_BASE, RL.BLOB0_CAP

FULL_TABLE_MAGIC = 0x464E4D31                 # FULLNAM's model table, word 0 ("NFM1")
FULL_TABLE_WORDS = RL.FULL_TABLE_WORDS        # 13,495 words

ISL, H4, RUNS = RL.ISL, RL.H4, RL.RUNS        # island span; H4 tail common to both DSPs; the swap ranges
SCR, NT = RL.SCR, RL.NT                       # chain scratch (inside the last run, R2'); TCBs per chain

# Image L's slots: SLOT0 / SLOT1 back to back from SLOT_BASE, 2 x the layout's slot size. SLOT_BASE is the first word
# of the H4 tail common to both DSPs: DSP 1's H4 cursor (stock's heap below it is allocated on DSP 1), so the slots never
# start lower. A larger slot grows the span upwards, inside FULLNAM's stage.3 (DSP 1, 0xB7098..0xB7398) and the F0L
# persistent words (DSP 0), below F0L's REP word and the island's H4 data; chains F / L carry the span as their H4 run.
SLOT_BASE = H4[0]                             # 0xB7098
SLOT_END = {190: 0xB7214,                     # the default and the NAM_PAIR kernels: an H4 run of 380 words
            192: 0xB7218}                     # NAM_PEDAL / NAM_LAYERS (the pedal pair / the layer-count pair): 384


def slot_span(slot_size):
    """The two slots' H4 span (first, end) for slots of `slot_size` words (190 or 192)."""
    assert slot_size in SLOT_END, f"image L: a {slot_size}-word slot has no H4 placement (190 or 192)"
    span = (SLOT_BASE, SLOT_BASE + 2 * slot_size)
    assert span[1] == SLOT_END[slot_size] and span[1] <= H4[1]
    return span


# The slot size of the image L the FN build stages (fn6a_island.IMAGE_L_SLOT: the profile's, handed down by the
# build): it selects Blob 0's row in fn6b_images / fn6b_island. image_l() itself builds either size, from this
# process's kernel; fn6a_images_build asserts the image L it built against it.
IMAGE_L_SLOT = ISLAND.IMAGE_L_SLOT
assert IMAGE_L_SLOT in SLOT_END, f"fn6a_island.IMAGE_L_SLOT {IMAGE_L_SLOT}: 190 or 192"


TCB_WORDS = 6                                 # [CP, EM, EI, IC, IM, II] (TCB0 / ChainDma order, as relink)
P_LIM = 16                                    # nam_pedal.P_LIM: the instance word that holds the kind tag
VARIANTS = ("plain", "insured")


# ------------------------------------------------------------------ the staged image's entries


def entries(data):
    """(Entry 2 raw payload as stage_kernel reads it, Entry 5 swapped) of an L6IA."""
    ents = l6ia.parse(data)
    e2 = data[ents[2]["payload_off"]: ents[2]["payload_off"] + ents[2]["payload_len"]]
    return e2, pa.get_entry_swapped(data, 5)


def full_table(e5):
    """(Full's table base, its end = Blob 0's end, its words). FULLNAM stage_kernel appends the table last."""
    tb, end, words = RL.full_tables_base(e5)
    assert words[0] == FULL_TABLE_MAGIC, f"Blob 0's last {FULL_TABLE_WORDS} words are not Full's table"
    w, ln, _off = blob0_tail(e5)
    assert end == BLOB0_BASE + ln
    return tb, end, words


def blob0_tail(e5):
    """(words, Blob 0 length, its offset in Entry 5): stage_kernel.blob0_tail's rule."""
    w = list(struct.unpack('<%dI' % (len(e5) // 4), e5))
    return w, w[w[3]], w[w[3] + 1]


# ------------------------------------------------------------------ the insurance variant (B2)
INS_ENTRY = ("    DM(SAVE + 63) = L12;\n    L0 = 0; L1 = 0; L2 = 0; L3 = 0; L4 = 0; L5 = 0;\n",
             "    DM(SAVE + 63) = L12;\n"
             "    DM(L6SAVE) = L6;                    // (FN6a B2) stock's L6, then 0: no pre-modify wrap on I6\n"
             "    L0 = 0; L1 = 0; L2 = 0; L3 = 0; L4 = 0; L5 = 0; L6 = 0;\n")
INS_MIX = ("    R0 = I5;\n    R1 = B5;\n    R0 = R0 - R1;\n    DM(S_MR, I6) = R0;\n",
           "    R0 = I5;\n    R1 = B5;\n    R0 = R0 - R1;\n    DM(S_MR, I6) = R0;\n"
           "    L5 = 0;                             // (FN6a B2) HIST's ring done: pump reads DM(0, I5) unwrapped\n")
INS_EXIT = ("    L8 = 0; L9 = 0; L10 = 0; L11 = 0;\n    B0 = DM(SAVE + 30);\n",
            "    L8 = 0; L9 = 0; L10 = 0; L11 = 0;\n"
            "    L6 = DM(L6SAVE);                    // (FN6a B2) stock's L6 back\n"
            "    B0 = DM(SAVE + 30);\n")
# NAM_PEDAL packs the entry (no SAVE + 63, no L4 / L12 zero) and moves the exit's first restore to SAVE + 33;
# NAM_LAYERS trims the exit's L zeroes to L8 / L9 (nam_floor5.kernel_src: layer_trim(PEDAL)). The same two places in
# those sources: stock's L6 saved before the entry's L zeroes and zeroed with them, and put back after the exit's.
# NAM_LAYERS without NAM_PEDAL (F0L's kernel) keeps the default entry and SAVE + 30, with the trimmed L zeroes.
INS_ENTRY_PEDAL = ("    L0 = 0; L1 = 0; L2 = 0; L3 = 0; L5 = 0;\n    L8 = 0; L9 = 0; L10 = 0; L11 = 0;\n    B10 = I1;",
                   "    DM(L6SAVE) = L6;                    // (FN6a B2) stock's L6, then 0: no pre-modify wrap on I6\n"
                   "    L0 = 0; L1 = 0; L2 = 0; L3 = 0; L5 = 0; L6 = 0;\n    L8 = 0; L9 = 0; L10 = 0; L11 = 0;\n"
                   "    B10 = I1;")
INS_EXIT_SAVE_PEDAL = 33                      # the exit's first restore under NAM_PEDAL: B0 = DM(SAVE + 33)


def ins_exit(pedal, layers):
    """The exit's anchor and its insured form for a kernel source with / without NAM_PEDAL and NAM_LAYERS.
    NAM_LAYERS without NAM_PEDAL is F0L's kernel (build_floor2.FN_F0L_FLAGS): nam_floor5.kernel_src builds that
    source (layer_trim(PEDAL)), and its insured form passes KernelCheck bit-exact (test_fn_f0l_layers). Every form
    fails closed: insured_src needs each anchor exactly once, build_lite 4 added instructions."""
    if not pedal and not layers:
        return INS_EXIT
    zero = "    L8 = 0; L9 = 0;\n" if layers else "    L8 = 0; L9 = 0; L10 = 0; L11 = 0;\n"
    b0 = f"    B0 = DM(SAVE + {INS_EXIT_SAVE_PEDAL if pedal else 30});\n"
    return (zero + b0, zero + "    L6 = DM(L6SAVE);                    // (FN6a B2) stock's L6 back\n" + b0)


def ins_patches(pedal, layers):
    """The three insurance changes (entry, mix, exit) for that kernel source: INS_INSTRUCTIONS in every one."""
    return (INS_ENTRY_PEDAL if pedal else INS_ENTRY, INS_MIX, ins_exit(pedal, layers))


assert ins_patches(False, False) == (INS_ENTRY, INS_MIX, INS_EXIT)
INS_PATCHES = ins_patches(n5.PEDAL, n5.LAYERS)  # this process's kernel (nam_floor5's switches are read at its import)
INS_INSTRUCTIONS = 4                          # DM(L6SAVE) = L6; L6 = 0; L5 = 0; L6 = DM(L6SAVE)


def _sub_once(src, old, new):
    n = src.count(old)
    assert n == 1, f"insurance anchor found {n} times (want 1): {old[:60]!r}"
    return src.replace(old, new)


def insured_src(src, l6save):
    """Lite's kernel source with the three insurance changes; L6SAVE as an .equ at the top."""
    assert src.count("RTS (LR)") == 1, "Lite has more than one exit: the L6 restore would not cover them all"
    for old, new in INS_PATCHES:
        src = _sub_once(src, old, new)
    return f".equ L6SAVE, {l6save:#x}\n" + src


@contextlib.contextmanager
def variant_source(variant, l6save=None):
    """nam_floor5.kernel_src as `variant` for the block's duration (code_sizes and build both call it); put back."""
    assert variant in VARIANTS, variant
    if variant == "plain":
        yield
        return
    assert l6save is not None
    k0 = n5.kernel_src
    n5.kernel_src = lambda: insured_src(k0(), l6save)
    try:
        yield
    finally:
        n5.kernel_src = k0


def l6save_word(lay, regions=("R3",), need=2):
    """The insurance's save word: the first spare word of R3 in a plain layout (Block 0, no fetch conflict with
    the code; R2's spare, where A3's sentinel may go, stays free). `regions`: the order to try; `need`: spare
    words the region must have (stallmap's old layout has exactly 1 in R3: enough for a stand-in in Block 0).
    NOT reserved in the layout (R3's reported spare counts it: 176, under PAIR 254): FN6a must keep that word free of
    other uses (image L insured: 0x9B811, under PAIR 0x9B7C3)."""
    for r in regions:
        lo, hi = lay.rg.free[r]
        if hi - lo >= need:
            return lo
    raise AssertionError(f"no spare word in {regions}: {lay.rg.free}")


# ------------------------------------------------------------------ image L (B1 / B2)
def build_lite(tables_base, variant="plain", inst_bounds=None):
    """The relinked two-slot Lite (relink.relinked's regions and pins), plain or insured. Returns (asm, lay, info)."""
    pasm, play = RL.relinked(tables_base, inst_bounds=inst_bounds)
    info = dict(variant=variant, spare_plain=play.report()["spare"], n_code_plain=play.n_code,
                n_cold_plain=play.n_cold)
    if variant == "plain":
        info.update(spare=info["spare_plain"], l6save=None)
        return pasm, play, info
    l6save = l6save_word(play)
    with variant_source(variant, l6save):
        asm, lay = RL.relinked(tables_base, inst_bounds=inst_bounds)
    assert lay.rg.free["R3"][0] == l6save, "the insured layout moved R3's items: L6SAVE is no longer spare"
    assert lay.rg.free["R2"] == play.rg.free["R2"] and lay.slot == play.slot
    grow = (lay.rg.free["R1"][0] - play.rg.free["R1"][0])          # R1's items follow the hot code up
    r1 = RL.RUNS["R1"]
    for k, a in play.alloc.items():
        want = a + grow if r1[0] <= a < r1[1] else a
        assert lay.alloc[k] == want, f"the insured variant moved {k} ({a:#x} -> {lay.alloc[k]:#x})"
    assert lay.ddr2_to == play.ddr2_to, "the insured variant changed Lite's table size"
    sp = lay.report()["spare"]
    info.update(spare=sp, l6save=l6save, n_code=lay.n_code, n_cold=lay.n_cold,
                added_instructions=lay.n_code + lay.n_cold - play.n_code - play.n_cold,
                r1_words_used=info["spare_plain"]["R1"] - sp["R1"])
    assert info["added_instructions"] == INS_INSTRUCTIONS, info
    return asm, lay, info


def lite_image(asm, lay):
    """relink.lite_image: {normal word: value} over the swap ranges + the slots; code spans; syms; the slots' span."""
    return RL.lite_image(asm, lay)


def image_l(tables_base, variant="plain"):
    """Image L as a dict, with its layout facts. Asserts the gate's placement rules."""
    asm, lay, info = build_lite(tables_base, variant)
    img, spans, syms, slots = lite_image(asm, lay)
    assert syms["CUSTOM_AMP_ENTRY"] == L.KCODE_PM, hex(syms["CUSTOM_AMP_ENTRY"])
    assert slots == (H4[0], H4[0] + 2 * lay.slot_size) == slot_span(lay.slot_size), [hex(s) for s in slots]
    for s0 in lay.slot:
        assert H4[0] <= s0 and s0 + lay.slot_size <= H4[1] and s0 % 2 == 0
    for kind, pm, a0, n in spans:
        assert not (a0 < ISL[1] and ISL[0] < a0 + n), f"Lite {kind} {a0:#x} overlaps the island span"
    assert not [a for a in img if ISL[0] <= a < ISL[1]]
    assert lay.report()["OVER (in RX)"] == 0
    # (the Lite-kind blocks share the Full build's host member: Blob 0's rows give every model that instance size)
    assert lay.inst_dm_need <= fn1_layout.INST_DM_WORDS and lay.inst_pm_need <= fn1_layout.INST_PM_WORDS, \
        f"instance rule: image L's kernel needs {lay.inst_dm_need} DM / {lay.inst_pm_need} PM instance words, the " \
        f"host member has {fn1_layout.INST_DM_WORDS} / {fn1_layout.INST_PM_WORDS} (fn1_layout.INST_DM_WORDS / " \
        f"INST_PM_WORDS)"
    if info["l6save"] is not None:
        assert RUNS["R3"][0] <= info["l6save"] < RUNS["R3"][1] and info["l6save"] in img
    return dict(asm=asm, lay=lay, info=info, img=img, spans=spans, syms=syms, slots=slots,
                tables=lite_tables(asm), tables_base=tables_base, tables_end=lay.ddr2_to)


def lite_tables(asm):
    """Lite's read-only tables ({DDR2 address: word}): the asm's dm sections above internal memory."""
    secs, _ = sasm.assemble(asm, "lite.asm")
    out = {}
    for s in secs:
        if s.kind == "dm" and s.addr >= 0x100000:
            for k, v in enumerate(s.words):
                out[s.addr + k] = v
    return out


@contextlib.contextmanager
def fn6_regions():
    """nam_floor5's REGIONS3 as relink's (R3 / R3B / H4) for a rig built outside relink.kernel_check."""
    R = n5.REGIONS3
    saved = dict(R)
    try:
        R.clear()
        R.update([("R3", (saved["R3"][0], ISL[0])), ("R1", saved["R1"]), ("R2", saved["R2"]), ("RX", saved["RX"]),
                  ("R3B", (ISL[1], saved["R3"][1])), ("H4", H4)])
        yield
    finally:
        R.clear()
        R.update(saved)


def _strict_pre():
    assert ssim.Sim.pre.__name__ == "pre", \
        "ssim.Sim.pre is patched in this process (fn_chip_pre's _chip_pre): KernelCheck's bit-exactness is " \
        "defined under ssim's own pre-modify; run it in a process that does not import the FULLNAM rigs"


def kernel_check(tables_base, variant="plain"):
    """stage_kernel's KernelCheck (relink.kernel_check: rig bounds, MAX_STEADY 60,000) on image L's build."""
    _strict_pre()
    l6save = None
    if variant != "plain":
        _a, play = RL.relinked(tables_base, inst_bounds=n5.RIG_BOUNDS)
        l6save = l6save_word(play)
    with variant_source(variant, l6save):
        ok, res, k = RL.kernel_check(tables_base)
    return ok, res, k


def stall_model(n=60, variant="plain"):
    """The stall comparison (stallmap: one recording, two placements scored), for `variant`'s code. Returns
    {placement: (instructions/call, stalls/call, stalls outside the wait loops)}."""
    _strict_pre()
    import stallmap as SM
    s0 = SM.n5.SLOTS
    SM.n5.SLOTS = 2
    try:
        l6save = None
        if variant != "plain":
            _a, olay = n5.build()                         # stallmap records on the old regions: its own spare
            l6save = l6save_word(olay, ("R3",), need=1)   # word in Block 0, as image L's own (old R3: 1 spare)
        with variant_source(variant, l6save):
            sig, objs, cyc = SM.record(n)
    finally:
        SM.n5.SLOTS = s0
    old = SM.current(objs)
    new = dict(old, SLOT0="B1", SLOT1="B1")
    out = {}
    for name, place in (("old", old), ("image_L", new)):
        tot, _ = SM.score(sig, place)
        tw, _ = SM.score(sig, place, waits=False)
        out[name] = (cyc, round(tot), round(tw))
    out["moved"] = {k: (old[k], new[k]) for k in new if old[k] != new[k]}
    return out


# ------------------------------------------------------------------ the pre-modify models for the bare rig (B2)
def _load_chip_pre():
    """fn_chip_pre._chip_pre (the unit-measured pre-modify wrap), compiled from its source without importing the
    module (which patches ssim.Sim.pre process-wide). Returns (function, the list it appends moved accesses to)."""
    path = os.path.join(HERE, "fn_chip_pre.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_chip_pre"]
    assert len(fn) == 1, "fn_chip_pre._chip_pre not found"
    g = dict(ssim=ssim, CHIP_MOVED=[])
    exec(compile(ast.Module(body=fn, type_ignores=[]), path, "exec"), g)
    return g["_chip_pre"], g["CHIP_MOVED"]


CHIP_PRE, CHIP_MOVED = _load_chip_pre()


class LiteRig:
    """A bare rig for image L (rig bounds, relink's Rig6: DMA allowed into R3B and H4): Lite instances called
    under a chosen pre-modify model ("ssim": ssim's own, strict; "chip": fn_chip_pre._chip_pre) and stock L
    ("random": nam_multi.Rig.call's; "zero"). Checks after every call that L6 is back as it was (Rig.call's own
    contract lets an L register become 0) and spies the core's writes into each instance's DM block."""

    def __init__(self, tables_base, variant, pre="ssim", stock_l="random", seed=1, ninst=2):
        self.asm, self.lay, self.info = build_lite(tables_base, variant, inst_bounds=n5.RIG_BOUNDS)
        nm.REP = self.lay.rep
        with fn6_regions():
            self.rig = RL.Rig6(self.asm, self.lay, seed=seed)
        sim = self.sim = self.rig.sim
        self.pre, self.stock_l = pre, stock_l
        if pre == "chip":
            sim.pre = types.MethodType(CHIP_PRE, sim)
        else:
            assert pre == "ssim"
        w = [n5.nam_lite.placeholder(), nm.variant(n5.nam_lite.placeholder(), 2)]
        nm.set_ir(sim, 1, n5.nam_lite.ir_samples(w[0], None))
        nm.set_ir(sim, 9, n5.nam_lite.ir_samples(w[1], None))
        self.insts = []
        for k in range(ninst):
            inst = self.rig.inst(f"L{k}", k)
            inst.knobs(model=(1, 9)[k % 2])
            sim.wr(inst.i0 + P_LIM, 0x4E4C0000 | k)          # a LIM_TAG | n tag, as the member init sets it
            self.insts.append(inst)
        self.inst_writes = {k: {} for k in range(ninst)}     # offset -> count, core writes only
        self.l6_bad = []
        self.running = False
        self.moved0 = len(CHIP_MOVED)
        step0, wr0 = sim.step, sim.wr
        spans = [(k, i.i0, i.i0 + self.lay.inst_dm_need) for k, i in enumerate(self.insts)]

        def step():
            self.running = True
            try:
                return step0()
            finally:
                self.running = False

        def wr(a, v):
            if self.running:
                for k, lo, hi in spans:
                    if lo <= a < hi:
                        d = self.inst_writes[k]
                        d[a - lo] = d.get(a - lo, 0) + 1
            wr0(a, v)
        sim.step, sim.wr = step, wr

    def call(self, k, x, label):
        sim = self.sim
        set0, call0 = sim.set, sim.call
        seen = {}
        if self.stock_l == "zero":
            sim.set = lambda c, v: set0(c, 0 if 0x30 <= c < 0x40 else v)

        def call1(*a, **kw):
            sim.set = set0
            seen["l6"] = sim.get(0x36)
            r = call0(*a, **kw)
            if sim.get(0x36) != seen["l6"]:
                self.l6_bad.append((label, seen["l6"], sim.get(0x36)))
            return r
        sim.call = call1
        try:
            return self.rig.call(self.insts[k], list(x), label)
        finally:
            for n in ("set", "call"):
                sim.__dict__.pop(n, None)

    def moved(self):
        return CHIP_MOVED[self.moved0:]

    def rep(self):
        return self.rig.rep()


def lite_run(tables_base, variant, pre, stock_l, calls=12, ninst=2, knob_change=True, seed=1):
    """`calls` rounds over the instances (the second round onward: a drive / model change on L0 at the middle).
    Returns dict(out=[[16 words] per call], rep, moved, l6_bad, inst_writes, peak, tag_intact)."""
    R = LiteRig(tables_base, variant, pre, stock_l, seed=seed, ninst=ninst)
    import random
    rnd = random.Random(1234)
    out = []
    for c in range(calls):
        if knob_change and c == calls // 2:
            R.insts[0].knobs(drive=0.62, model=9)
        for k in range(ninst):
            x = [ssim.f2b(rnd.uniform(-0.5, 0.5)) for _ in range(16)]
            out.append(R.call(k, x, f"{variant}/{pre}/{stock_l} call {c} L{k}"))
    peak = max(abs(ssim.b2f(v)) for y in out for v in y)
    tags = [R.sim.rd(i.i0 + P_LIM) == (0x4E4C0000 | k) for k, i in enumerate(R.insts)]
    lite_pcs = (L.KCODE_PM, L.KCODE_PM + 0x2000)
    mv = [m for m in R.moved() if lite_pcs[0] <= m[0] < lite_pcs[1]]
    return dict(out=out, rep=R.rep(), moved=mv, l6_bad=R.l6_bad, inst_writes=R.inst_writes, peak=peak,
                tag_intact=all(tags), info=R.info)


# ------------------------------------------------------------------ C4 (part): Lite's stores to the tag word
_STORE = re.compile(r"^(DM|PM)\((.*?)\)=([^()]+?)(\(LW\))?$")
_LOAD = re.compile(r"^(\w+)=(DM|PM)\((.*?)\)(\(LW\))?$")
_IASSIGN = re.compile(r"^[IB](\d+)=(.+)$")            # (writing Bn loads In too)
_RASSIGN = re.compile(r"^R(\d+)=(.+)$")
_MODIFY = re.compile(r"^(?:I(\d+)=)?MODIFY\(I(\d+),(.+)\)$")


def scan_tag_writes(asm, tag_off=P_LIM):
    """Every store of Lite's code, in assembly order with its PM address, classified against the instance block.

    The index registers that hold an instance address are tracked linearly through each pm section: I0 at
    CUSTOM_AMP_ENTRY and at the cold section's start (its routines are CALLed with I0 = the instance), restored by
    `I0 = DM(SAVE + 31)`; copies `Ix = I0`, `Rn = I0` / `Ix = Rn`; `MODIFY(Ix, imm)` moves the known offset; any
    other assignment makes the register "not the instance". Pointers formed by arithmetic (`R0 = I0; R0 = R0 + R1;
    I4 = R0`: the kernel's state at I0 + 145..) are NOT followed: only a run with a write spy covers them. Linear
    tracking, not control flow: a label reached with another I0 is not modelled. Returns dict(
      inst=[(pm, text, I register, offset)] stores through an instance-valued register with a known offset,
      inst_unknown=[(pm, text, register)] stores through an instance-derived register whose offset is not known,
      tag=[...] the inst stores at `tag_off`, i0_other=[(pm, text)] I0 stores while I0 is not the instance,
      n_stores, n_instr)."""
    secs, syms = sasm.assemble(asm, "lite_scan.asm")
    src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), asm, flags=re.S)
    ctx = sasm.Ctx(0, syms, True)

    def val(e):
        try:
            return ctx.val(e)
        except Exception:
            return None
    res = dict(inst=[], inst_unknown=[], tag=[], i0_other=[], n_stores=0, n_instr=0)
    sec_kind, pc, ireg, rreg = None, 0, {}, {}
    entry, cold = syms["CUSTOM_AMP_ENTRY"], syms.get("COLD_PM")
    for line in src.split("\n"):
        line = line.split("//")[0]
        while True:
            m = re.match(r"\s*([A-Za-z_.]\w*):", line)
            if not m:
                break
            line = line[m.end():]
            if sec_kind == "pm" and pc == entry:
                ireg, rreg = {0: 0}, {}
        for s in line.split(";"):
            s = s.strip()
            if not s:
                continue
            d = re.match(r"\.(\w+)\s*(.*)$", s)
            if d:
                if d.group(1).lower() == "section":
                    k, a = d.group(2).split()
                    sec_kind, pc = k, val(a.upper())
                    if k == "pm":
                        ireg, rreg = ({0: 0}, {}) if pc in (entry, cold) else ({}, {})
                continue
            if sec_kind != "pm":
                continue
            res["n_instr"] += 1
            t = sasm.canon(s)
            t, _cc = sasm._cond(t)
            for p in sasm.split_top(t):
                ms = _STORE.match(p)
                if ms:
                    res["n_stores"] += 1
                    mem = sasm.Mem(ms.group(1), ms.group(2), ms.group(3), True, bool(ms.group(4)))
                    if mem.i is None:
                        continue
                    if mem.i in ireg:
                        off = ireg[mem.i]
                        if mem.kind == "preimm":
                            imm = val(mem.imm)
                            off = None if off is None or imm is None else off + imm
                        elif mem.kind == "pre":
                            off = None
                        if off is None:
                            res["inst_unknown"].append((pc, s, f"I{mem.i}"))
                        else:
                            res["inst"].append((pc, s, f"I{mem.i}", off))
                            if off == tag_off:
                                res["tag"].append((pc, s, f"I{mem.i}", off))
                    elif mem.i == 0:
                        res["i0_other"].append((pc, s))
                    if mem.kind in ("post", "postimm") and mem.i in ireg:
                        ireg[mem.i] = None                    # moved by an unknown step
                    continue
                ml = _LOAD.match(p)
                if ml:
                    mem = sasm.Mem(ml.group(2), ml.group(3), ml.group(1), False, bool(ml.group(4)))
                    if mem.kind in ("post", "postimm") and mem.i in ireg:
                        ireg[mem.i] = None                    # a post-modify load moves it too
                    dst = ml.group(1)
                    if p == "I0=DM(SAVE+31)":
                        ireg[0] = 0                           # the exit's restore: I0 is the instance again
                    elif re.fullmatch(r"[IB]\d+", dst):                 # (a Bn load loads In too)
                        ireg.pop(int(dst[1:]), None)
                    elif re.fullmatch(r"R\d+", dst):
                        rreg.pop(int(dst[1:]), None)
                    continue
                mm = _MODIFY.match(p)
                if mm:
                    dst, src_i, step = mm.group(1), int(mm.group(2)), mm.group(3)
                    tgt = int(dst) if dst is not None else src_i
                    if src_i in ireg and ireg[src_i] is not None and val(step) is not None:
                        ireg[tgt] = ireg[src_i] + val(step)
                    elif src_i in ireg:
                        ireg[tgt] = None
                    else:
                        ireg.pop(tgt, None)
                    continue
                mi = _IASSIGN.match(p)
                if mi:
                    i, rhs = int(mi.group(1)), mi.group(2)
                    if rhs == "DM(SAVE+31)" and i == 0:
                        ireg[0] = 0
                    elif re.fullmatch(r"I(\d+)", rhs) and int(rhs[1:]) in ireg:
                        ireg[i] = ireg[int(rhs[1:])]
                    elif re.fullmatch(r"R(\d+)", rhs) and int(rhs[1:]) in rreg:
                        ireg[i] = rreg[int(rhs[1:])]
                    else:
                        ireg.pop(i, None)
                    continue
                mr = _RASSIGN.match(p)
                if mr:
                    r, rhs = int(mr.group(1)), mr.group(2)
                    if re.fullmatch(r"I(\d+)", rhs) and int(rhs[1:]) in ireg:
                        rreg[r] = ireg[int(rhs[1:])]
                    else:
                        rreg.pop(r, None)
            pc += 1
    total = sum(len(s.words) for s in secs if s.kind == "pm")
    assert res["n_instr"] == total, f"scan walked {res['n_instr']} instructions, the assembler emitted {total}"
    return res


# ------------------------------------------------------------------ image F (B3): from a staged Entry 2
def boot_of(e2):
    """{normal word: value} an Entry 2's LDR stream leaves in internal memory, and the blocks touching the ranges."""
    return RL.boot_image(e2)


def image_f(boot, unhook=None, extra=None):
    """Image F over the swap ranges: the power-on words of the Entry 2 `boot` came from; words no boot block covers
    are 0. FN6a's own Entry 2 carries the unhook (EP0's text) and any sentinel INIT as boot words, so neither
    argument is needed for it. For a PLACEHOLDER built on an older Entry 2: `unhook` = (PM address, [48-bit
    instructions]) and `extra` = {normal word: value} are put into words no boot block covers (asserted).
    Returns (image, the uncovered words)."""
    img, unc = {}, []
    for x, y in RUNS.values():
        for a in range(x, y):
            if a in boot:
                img[a] = boot[a]
            else:
                img[a] = 0
                unc.append(a)
    uset = set(unc)
    if unhook:
        pm, ins = unhook
        nw = RL.nw_of_pm(pm)
        for k, v in enumerate(L.pack48(list(ins) + [0] * (len(ins) & 1))):
            assert nw + k in uset, f"the unhook at {nw + k:#x} would overwrite a boot word"
            img[nw + k] = v
    for a, v in (extra or {}).items():
        assert a in uset, f"{a:#x} is a boot word"
        img[a] = v
    return img, unc


def h4_boot_writes(e2, slots):
    """B5: the Entry 2 LDR blocks that write inside the slots' H4 span: [(tag, address, count, all zero?)].
    The staged Entry 2 has one: stock's ZERO_LDATA 0xB2000 x 21,432 (the heap's zero fill, 0xB2000..0xB73B8). No INIT block.
    So the slot words' power-on value is 0 and image F has no H4 run: after L -> F they keep Lite's slot state,
    not 0. That FULLNAM / stock never read them before writing is [inferred] (DSP 1 stage.3 is per-call
    scratch; DSP 0's tail was never handed out on the unit, P1). If integration wants the power-on words exactly,
    chain F can carry the slots' zero run (380 words; 384 with 192-word slots) in place of the R1 split (NT stays
    5)."""
    out = []
    for tag, cnt, addr, p in RL.ldr_blocks(e2):
        if tag in (1, 4):
            lo, hi = addr, addr + cnt
        elif tag == 5:
            lo = RL.nw_of_pm(addr)
            hi = lo + len(p)
        else:
            continue
        if lo < slots[1] and slots[0] < hi:
            zero = tag == 1 or (tag == 4 and not any(p[max(0, slots[0] - lo): slots[1] - lo]))
            out.append((tag, addr, cnt, zero))
    return out


def unhook_home(ep0_n):
    """Where FN6a's unhook starts (A1: EP0_PM + the built EP0's instructions) and its first normal word."""
    pm = L.EP0_PM + ep0_n
    return pm, RL.nw_of_pm(pm)


# ------------------------------------------------------------------ B4: the chains and Blob 0
SEGMENTS = ("lite_tables", "chain_F", "chain_L", "chain_F0L", "image_F", "image_L")
F0L_CHAIN_WORDS = 42          # the grow chain's slot after chain L (6 runs x 6 = 36; 42 with a sentinel run)
F0L_IMAGE_WORDS = 3400        # about 3.4K words for the grow image and FTAB's source, appended by FN6b
                              # after image L (not appended here; counted in the cap projection)


def chain_runs(kind, slots):
    """relink.chain_runs: the image's runs in chain order, (name, (first, end)); the last run holds the scratch."""
    return RL.chain_runs(kind, slots)


def blob0_plan(full_end, lite_end, slots, nt=NT, scr=SCR, f0l_chain=F0L_CHAIN_WORDS, f0l_image=F0L_IMAGE_WORDS):
    """Every Blob 0 address of the append, from sizes alone: [Lite tables full_end..lite_end][chain F][chain L]
    [chain F0L reserve, zeros][image F][image L]. K_F / K_L = the chains' addresses (the kind codes); K_F0L = the
    reserved slot's (distinct from K_F, K_F - 1, K_L and SW). Asserts the cap, also with FN6b's grow image
    (f0l_image words after image L) counted. f0l_chain = f0l_image = 0 gives the gate's relink.blob0_layout.
    The scratch-inside-the-last-run assert is FN6a's chains' (F, L) only (FN6b may relax it for its chain)."""
    assert lite_end >= full_end
    runs = {k: chain_runs(k, slots) for k in ("F", "L")}
    assert all(len(r) == nt for r in runs.values()), "both chains must have NT runs (one TCB0 IC for both)"
    for k, rr in runs.items():
        lo, hi = rr[-1][1]
        assert lo <= scr and scr + TCB_WORDS * nt <= hi, f"chain {k}: the scratch is not inside its last run"
        assert all(not (x <= scr < y) for _, (x, y) in rr[:-1]), f"chain {k}: an earlier run overwrites the scratch"
    k_f = lite_end
    k_l = k_f + TCB_WORDS * nt
    k_f0l = k_l + TCB_WORDS * nt
    a = k_f0l + f0l_chain
    seg = dict(lite_tables=(full_end, lite_end - full_end), chain_F=(k_f, TCB_WORDS * nt),
               chain_L=(k_l, TCB_WORDS * nt), chain_F0L=(k_f0l, f0l_chain))
    src = {}
    for k in ("F", "L"):
        a0 = a
        src[k] = []
        for name, (x, y) in runs[k]:
            src[k].append((name, x, y - x, a))
            a += y - x
        seg[f"image_{k}"] = (a0, a - a0)
    end = a
    cap_end = BLOB0_BASE + BLOB0_CAP
    assert end + f0l_image <= cap_end, f"Blob 0 would end at {end:#x} (+{f0l_image} FN6b), past the cap {cap_end:#x}"
    codes = {k_f, k_f - 1, k_l, k_f0l, 1}                 # 1 = the island's SW
    assert len(codes) == 5 if f0l_chain else len(codes - {k_f0l}) == 4, "kind codes collide"
    order = [seg[s][0] for s in SEGMENTS]
    assert order == sorted(order) and all(seg[s][0] + seg[s][1] == seg[t][0] for s, t in zip(SEGMENTS, SEGMENTS[1:]))
    return dict(full_end=full_end, K_F=k_f, K_L=k_l, K_F0L=k_f0l if f0l_chain else None, scr=scr, nt=nt,
                segments=seg, runs=src, end=end, cap_end=cap_end, headroom=cap_end - end,
                headroom_after_f0l=cap_end - end - f0l_image, append_words=end - full_end)


def chain_words(runs, scr=SCR):
    """One chain's NT TCBs as the island's TCB0 copies them to `scr` (TCB j at scr + 6 j, its CP -> the next TCB's
    IIEP word; the last CP 0): [CP, EM 1, EI = the run's Blob 0 source, IC, IM 1, II = the destination]."""
    out = []
    for j, (name, ii, n, ei) in enumerate(runs):
        cp = (scr + TCB_WORDS * (j + 1) + 5) & 0x7FFFF if j + 1 < len(runs) else 0
        out += [cp, 1, ei, n, 1, ii]
    return out


def blob0_append(plan, lite_tables, img_f, img_l):
    """The words stage_kernel.append_to_blob0 appends after Full's table: [Lite tables][chain F][chain L]
    [chain F0L reserve: zeros][image F][image L], contiguous from plan["full_end"] to plan["end"]."""
    ext = {}
    lo, n = plan["segments"]["lite_tables"]
    for a in range(lo, lo + n):
        ext[a] = lite_tables.get(a, 0)
    assert set(lite_tables) <= set(range(lo, lo + n)), "a Lite table word outside its segment"
    lo, n = plan["segments"]["chain_F0L"]
    for a in range(lo, lo + n):
        ext[a] = 0                                            # FN6b's grow chain slot: zeros until FN6b
    for k, img in (("F", img_f), ("L", img_l)):
        k0 = plan[f"K_{k}"]
        for j, v in enumerate(chain_words(plan["runs"][k], plan["scr"])):
            ext[k0 + j] = v
        for name, ii, cnt, ei in plan["runs"][k]:
            for q in range(cnt):
                ext[ei + q] = img[ii + q]
    words = [ext[a] for a in range(plan["full_end"], plan["end"])]
    assert len(words) == len(ext) == plan["append_words"]
    return words


def apply_chain(mem, plan, words, kind):
    """What chain `kind` leaves in internal memory (a dict, updated in place): Python's model of the DMA."""
    base = plan["full_end"]
    for name, ii, n, ei in plan["runs"][kind]:
        for q in range(n):
            mem[ii + q] = words[ei - base + q]
    return mem


def round_trip(plan, words, img_f, boot):
    """F -> L -> F over the swap ranges; returns (boot words compared, words that differ)."""
    mem = dict(img_f)
    for k in ("L", "F"):
        apply_chain(mem, plan, words, k)
    cmp_ = [a for x, y in RUNS.values() for a in range(x, y) if a in boot]
    return len(cmp_), [a for a in cmp_ if mem[a] != boot[a]]


def entry5_with_append(e5, words):
    """The staged Entry 5 with the append (in memory: stage_kernel.append_to_blob0) and patch_amp's Blob 0
    relocation check. Returns (new Entry 5 bytes, Blob 0 words, the check's error or None)."""
    import stage_kernel as SK
    new5 = SK.append_to_blob0(e5, words)
    w5, l5, o5 = blob0_tail(new5)
    err = pa.sharc_blob0_check(list(w5[o5: o5 + l5]), BLOB0_CAP)
    return new5, l5, err


def chain_sentinel(runs, img):
    """FN6b K5: the completion sentinel derivable per chain: (address, value) = the last word the chain writes (the
    last run's last word; the runs are written in order, ascending) and the target image's value there. Any chain
    given as [(name, first, count, source)] (relink / blob0_plan form) and its target image {address: value}."""
    name, ii, n, _ = runs[-1]
    return ii + n - 1, img[ii + n - 1]


def sentinel_facts(img_f, img_l, plan):
    """For A3: chain_sentinel of chains F and L (both end with R2', so both sentinels are 0xE6749)."""
    out = {}
    for k, img in (("F", img_f), ("L", img_l)):
        a, v = chain_sentinel(plan["runs"][k], img)
        out[k] = dict(run=plan["runs"][k][-1][0], last=a, value=v)
    return out


# ------------------------------------------------------------------ FN6b keep-open (K7)
# DSP 0 addresses (the candidate homes), not re-derived here
H4_TAIL_DSP0 = (0xB7038, 0xB73B8)                         # never handed out or written by stock [measured on a unit]
F0L_PERSIST = (0xB7038, 0xB7038 + 865)                    # FN6b's persistent words in that tail
BIG_CHUNKS_DSP0 = {"fx.13": (0xB5F07, 0xB6518), "fx.14": (0xB65A7, 0xB6BB8)}
DEAD_RUNS_DSP0 = {"H1 + FN_EXIT + H2": (0xE73F8, 0xE7AD0), "LKB": (0xE7FAA, 0xE7FAA + 84),
                  "W_LIST": (0x9B6C1, 0x9B700), "io + W_RNG": (0x9B800, 0x9B8C0),
                  "LK1_PRE .. SEND_BUF + MIRROR": (0x9B960, 0x9BA5F)}


def fn6b_keep_open(img_f, img_l, slots, boot_ref, boot_new=None, extra_f=(), extra_l=()):
    """K7, as far as FN6a's images decide it. Returns a dict of findings (asserts what must hold):
      * neither image has a word in DSP 0's big-record H4 chunks;
      * image L's only H4 words are its slots; image F has none;
      * image F's words over the dead runs are boot words (power-on bytes), and with `boot_new` (FN6a's staged
        Entry 2) equal to `boot_ref` (the Full build FN6a starts from) there: FN6a puts nothing new in them;
      * extra_f / extra_l: addresses FN6a adds (the unhook's words, a sentinel INIT, L6SAVE): none in a dead run
        (image F) / big chunk;
      * the overlap of image L's slots with FN6b's persistent tail words (mutually exclusive modes: reported)."""
    out = {}
    for name, (lo, hi) in BIG_CHUNKS_DSP0.items():
        assert not [a for a in list(img_f) + list(img_l) if lo <= a < hi], f"an image writes {name}'s chunk"
    h4l = sorted(a for a in img_l if H4_TAIL_DSP0[0] <= a < H4_TAIL_DSP0[1])
    assert h4l == list(range(*slots)), "image L writes H4 words outside its slots"
    h4f = [a for a in img_f if H4_TAIL_DSP0[0] <= a < H4_TAIL_DSP0[1]]
    # (image F may carry the slot words as their power-on zeroes, nothing else of the tail)
    assert not h4f or (sorted(h4f) == list(range(*slots)) and not any(img_f[a] for a in h4f)), \
        "image F writes the H4 tail (other than the slots' power-on zeroes)"
    dead = {}
    for name, (lo, hi) in DEAD_RUNS_DSP0.items():
        ws = [a for a in range(lo, hi) if a in img_f]
        assert all(a in boot_ref or img_f[a] == 0 for a in ws)
        changed = [a for a in ws if boot_new is not None and boot_new.get(a) != boot_ref.get(a)]
        assert not changed, f"FN6a's Entry 2 changes {len(changed)} words of the dead run {name}"
        bad = [a for a in extra_f if lo <= a < hi]
        assert not bad, f"FN6a puts {len(bad)} new image F words into the dead run {name}"
        dead[name] = dict(words=hi - lo, in_image_f=len(ws), compared_new=boot_new is not None)
    for a in list(extra_f) + list(extra_l):
        assert not any(lo <= a < hi for lo, hi in BIG_CHUNKS_DSP0.values())
    ov = (max(slots[0], F0L_PERSIST[0]), min(slots[1], F0L_PERSIST[1]))
    out.update(dead_runs=dead, h4_image_l=(slots, len(h4l)), h4_image_f=len(h4f), big_chunks="untouched",
               f0l_overlap=ov if ov[0] < ov[1] else None,
               tail_outside_slots_free=[(H4_TAIL_DSP0[0], slots[0]), (slots[1], H4_TAIL_DSP0[1])])
    return out


# ------------------------------------------------------------------ FN6a integration (B3 / B4 with fn6a_island's kinds)
# build_floor2 --full uses these; blob0_plan / blob0_append / chain_runs above are the gate's form of the layout.
# Differences:
#   * K_F / K_L = fn6a_island.kind_codes(Lite's tables end) (K2's QMASK layout), every chain table CHAIN_SLOT (42)
#     words zero-padded (fn6a_island.chain_words: TCB0's IC is 42 for every chain), the words between are dead zeros;
#   * chain F = [H4 slot words: slot_span's zero run, 380 / 384 words][R3][R3B][R1][R2'] (L -> F
#     restores the exact power-on words; stock ZERO_LDATA 0xB2000 x 21,432 zeroes them at boot), the same five runs
#     as chain L, NT = 5;
#   * the F0L reserve (42 words, zeros) follows chain L; images F / L after it.
FN6A_VARIANT = "insured"                      # B 1 / B2: the shipped image L


def chain_runs_a(kind, slots):
    """FN6a's chains: (name, (first, end)) in chain order; both kinds the same five runs (F's H4 run is the zeroes)."""
    assert kind in ("F", "L")
    assert tuple(slots) in [slot_span(n) for n in SLOT_END], f"not image L's slot span: {[hex(s) for s in slots]}"
    return [("H4", tuple(slots)), ("R3", RUNS["R3"]), ("R3B", RUNS["R3B"]), ("R1", RUNS["R1"]), ("R2", RUNS["R2"])]


FULLNAM_MODULES = ("nam_full_floor", "nam_full2_floor")


def fullnam_loaded():
    """True if this module graph has imported a FULLNAM kernel / rig: importing nam_full_floor changes modules
    nam_floor5 shares (the relinked Lite then finds no room for JOBS: verified 2026-12-07), and fn_chip_pre patches
    ssim.Sim.pre. Image L must then be built in a clean stage (fn_run.stage: clean_env(), this file's CLI)."""
    return any(m in sys.modules for m in FULLNAM_MODULES)


def clean_env():
    """The environment for a clean image-L stage: no NAM_* variable (NAM_KERNEL would make stage_model import the
    FULLNAM kernel, NAM_FN6A / NAM_EP_* select it) but the A2 capture and the overlay, the images steps' Lite layout
    (build_floor2.fn_lite_layout: image L as the images step builds it) and NAM_MAX_BLOCKS 16 as relink sets it."""
    import build_floor2 as bf2
    env = {k: v for k, v in os.environ.items() if k in ("NAM_FULL_A2", "NAM_FN_OVERLAY") or not k.startswith("NAM_")}
    env.update(bf2.fn_lite_layout(), NAM_MAX_BLOCKS="16")
    return env


def lite_layout(k):
    """How a built Lite kernel (image_l's dict, or fn6b_f0l.build_variant's) is laid out: nam_floor5's PAIR / NOSENT in
    this process and what its build shows (PAIR: T_P assembled, WCH1 allocated, no WADDR; NOSENT: DONEM assembled).
    The images steps' pickles carry it; build_floor2.layout_arrived checks it against the profile's."""
    syms, alloc = k["syms"], k["lay"].alloc
    return dict(PAIR=RL.n5.PAIR, NOSENT=RL.n5.NOSENT, T_P="T_P" in syms, WCH1="WCH1" in alloc, WADDR="WADDR" in alloc,
                DONEM="DONEM" in syms)


def kernel_flags(k):
    """A built Lite kernel's switches (image_l's dict, or fn6b_f0l.build_variant's): nam_floor5's PEDAL / LAYERS in
    this process and what its build shows (PEDAL: PED_TAG assembled; LAYERS: S_LEND assembled; either: 192-word
    slots). The images steps' pickles carry it; build_floor2.flags_arrived checks it against the family's switches."""
    return dict(PEDAL=RL.n5.PEDAL, LAYERS=RL.n5.LAYERS, PED_TAG="PED_TAG" in k["syms"], S_LEND="S_LEND" in k["syms"],
                SLOT=k["lay"].slot_size)


def lite_end_env():
    """The `--lite-end` stage's environment: clean_env() and image L's kernel switches (the tables end depends on
    them: NAM_PEDAL's PTAB is 8 words). The switches are those of this process's row (IMAGE_L_SLOT, which the build
    hands every stage; a stage does not see the profile): build_floor2.FN_IMAGE_L_FLAGS, none on the Full-only fallback's
    row. Only this stage gets them: clean_env() also serves the Full kernel's stages (fn6c_images.diff_env), which
    refuse the pedal."""
    import build_floor2 as bf2
    flags = {} if IMAGE_L_SLOT == ISLAND.IMAGE_L_SLOTS["full_only"] else dict(bf2.FN_IMAGE_L_FLAGS)
    assert bf2.kernel_flags_want(flags)["SLOT"] == IMAGE_L_SLOT, (flags, IMAGE_L_SLOT)
    return dict(clean_env(), **flags)


def lite_tables_end(full_end):
    """Image L's read-only tables end (its layout's ddr2_to) for tables from `full_end` on (plain and insured are the
    same size: build_lite asserts it). Kept for the process in fn_run.memo("lite_end") (the same in every module graph,
    so a stage's value serves the next); FN6A_LITE_TABLES ("full_end:lite_end,...", set by build_floor2 --full from its
    clean images stage) is taken next; in a module graph with a FULLNAM module loaded a clean stage
    (`fn6a_images.py --lite-end`, under image L's kernel switches: lite_end_env; its slot size must be
    IMAGE_L_SLOT) computes it, else this graph (its own kernel's, whose slot size must be IMAGE_L_SLOT too)."""
    import fn_run
    kinds = fn_run.memo("lite_end")
    if full_end in kinds:
        return kinds[full_end]
    for pair in filter(None, os.environ.get("FN6A_LITE_TABLES", "").split(",")):
        a, b = (int(x, 0) for x in pair.split(":"))
        if a == full_end:
            return b
    if fullnam_loaded():
        out = fn_run.stage([os.path.abspath(__file__), "--lite-end", hex(full_end)], env=lite_end_env(), cwd=HERE)
        line = [x for x in out.splitlines() if x.startswith("LITE_END ")]
        assert line, f"lite-end stage: no LITE_END line:\n{out[-2000:]}"
        end, slot = (int(x, 0) for x in line[-1].split()[1:3])
        assert slot == IMAGE_L_SLOT, f"lite-end stage: image L built with {slot}-word slots, the build's row is " \
                                     f"{IMAGE_L_SLOT} (fn6a_island.IMAGE_L_SLOT)"
        kinds[full_end] = end
    else:
        _a, lay = RL.relinked(full_end)
        assert lay.slot_size == IMAGE_L_SLOT, f"lite_tables_end: this graph's image L has {lay.slot_size}-word " \
                                              f"slots, the build's row is {IMAGE_L_SLOT} (fn6a_island.IMAGE_L_SLOT)"
        kinds[full_end] = lay.ddr2_to
    return kinds[full_end]


def fn6a_kinds(full_end):
    """(K_F, K_L) for Full's table ending at `full_end`: fn6a_island.kind_codes(Lite's tables end). The kernel
    (nam_full2_floor, NAM_FN6A=1) calls this with tables_base + len(model_table()) and assembles them in."""
    import fn6a_island as FI
    return FI.kind_codes(lite_tables_end(full_end))


def blob0_plan_a(full_end, lite_end, slots, f0l_chain=F0L_CHAIN_WORDS, f0l_image=F0L_IMAGE_WORDS):
    """FN6a's Blob 0 append from sizes alone: [Lite tables][dead to K_F][chain F 42][dead to K_L][chain L 42]
    [F0L reserve 42][image F][image L]. Returns the plan (blob0_plan's keys; runs as [(name, dst, n, src)])."""
    import fn6a_island as FI
    assert lite_end >= full_end
    runs = {k: chain_runs_a(k, slots) for k in ("F", "L")}
    k_f, k_l = FI.kind_codes(lite_end)
    cs = FI.CHAIN_SLOT
    k_f0l = k_l + cs
    for k, rr in runs.items():
        assert 1 <= len(rr) <= FI.NT_MAX and len(rr) == FI.NT
        lo, hi = rr[-1][1]
        assert (lo, hi) == FI.R2P and lo <= FI.SCR and FI.SCR + cs <= hi, f"chain {k}: the copy is not in R2'"
        assert all(not (x <= FI.SCR < y) for _, (x, y) in rr[:-1])
    seg = dict(lite_tables=(full_end, lite_end - full_end), dead_F=(lite_end, k_f - lite_end), chain_F=(k_f, cs),
               dead_L=(k_f + cs, k_l - k_f - cs), chain_L=(k_l, cs), chain_F0L=(k_f0l, f0l_chain))
    a = k_f0l + f0l_chain
    src = {}
    for k in ("F", "L"):
        a0 = a
        src[k] = []
        for name, (x, y) in runs[k]:
            src[k].append((name, x, y - x, a))
            a += y - x
        seg[f"image_{k}"] = (a0, a - a0)
    end = a
    order = ("lite_tables", "dead_F", "chain_F", "dead_L", "chain_L", "chain_F0L", "image_F", "image_L")
    assert all(seg[s][1] >= 0 for s in order)
    assert all(seg[s][0] + seg[s][1] == seg[t][0] for s, t in zip(order, order[1:])), seg
    cap_end = BLOB0_BASE + BLOB0_CAP
    assert end + f0l_image <= cap_end, f"Blob 0 would end at {end:#x} (+{f0l_image} FN6b), past the cap {cap_end:#x}"
    FI.check_kinds(k_f, k_l)
    assert k_f0l not in (k_f, k_f - 1, k_l, FI.SW, 0), "K_F0L collides"
    return dict(full_end=full_end, lite_end=lite_end, K_F=k_f, K_L=k_l, K_F0L=k_f0l if f0l_chain else None,
                scr=FI.SCR, nt=FI.NT, chain_slot=cs, segments=seg, order=order, runs=src, end=end, cap_end=cap_end,
                headroom=cap_end - end, headroom_after_f0l=cap_end - end - f0l_image, append_words=end - full_end)


def blob0_append_a(plan, lite_tables, img_f, img_l):
    """The words appended after Full's table for blob0_plan_a's plan (fn6a_island.chain_words for the tables)."""
    import fn6a_island as FI
    ext = {}
    lo, n = plan["segments"]["lite_tables"]
    assert set(lite_tables) <= set(range(lo, lo + n)), "a Lite table word outside its segment"
    for a in range(lo, lo + n):
        ext[a] = lite_tables.get(a, 0)
    for s in ("dead_F", "dead_L", "chain_F0L"):
        lo, n = plan["segments"][s]
        for a in range(lo, lo + n):
            ext[a] = 0
    for k, img in (("F", img_f), ("L", img_l)):
        for j, v in enumerate(FI.chain_words(plan["runs"][k], plan["scr"])):
            ext[plan[f"K_{k}"] + j] = v
        for name, ii, cnt, ei in plan["runs"][k]:
            for q in range(cnt):
                ext[ei + q] = img[ii + q]
    words = [ext[a] for a in range(plan["full_end"], plan["end"])]
    assert len(words) == len(ext) == plan["append_words"]
    return words


def image_f_a(boot, slots):
    """Image F over the swap ranges AND the slot words (L -> F restores the exact power-on words): the power-on words of the staged Entry 2 the
    boot came from (no placeholder parts: FN6a's Entry 2 carries the unhook and SENT = K_F as boot words). Every
    word must be a boot word except R1's uncovered ones (0). Returns (image, the uncovered words)."""
    img, unc = image_f(boot)
    for a in range(*slots):
        assert a in boot, f"slot word {a:#x}: no boot block covers it (stock's ZERO_LDATA should)"
        img[a] = boot[a]
    return img, unc


def power_on(boot, slots):
    """{word: value} the boot leaves over the swap ranges + slots (only the covered words)."""
    return {a: boot[a] for x, y in list(RUNS.values()) + [tuple(slots)] for a in range(x, y) if a in boot}


def round_trip_a(plan, words, img_f, boot, slots, trips=1):
    """F -> L -> F (x trips) over the swap ranges + slots, from image F; -> (words compared, differing words) against
    the power-on words (every boot-covered word; the uncovered R1 words against image F's 0)."""
    mem = dict(img_f)
    for _ in range(trips):
        for k in ("L", "F"):
            apply_chain(mem, plan, words, k)
    want = dict(img_f)
    po = power_on(boot, slots)
    assert all(want[a] == v for a, v in po.items()), "image F is not the power-on words"
    return len(want), [a for a in want if mem[a] != want[a]]


def fn6a_images_build(e2, e5, variant=FN6A_VARIANT):
    """B3 + B4 on a staged FN6a Entry 2 / Entry 5 (stage_kernel's output: Blob 0 ends with Full's table). Image F =
    the boot words (incl. the unhook in EP0's block and SENT = K_F), image L = `variant` at Full's table end with K_L
    at SENT, the chains and the append. Returns a dict (plan, words, img_f, img_l, lite, boot, uncovered, ...)."""
    import fn6a_island as FI
    w5, ln, _o = blob0_tail(e5)
    full_end = BLOB0_BASE + ln
    words_full = w5[_o + ln - FULL_TABLE_WORDS: _o + ln]
    assert words_full[0] == FULL_TABLE_MAGIC, "Blob 0 does not end with Full's table"
    li = image_l(full_end, variant)
    assert li["lay"].slot_size == IMAGE_L_SLOT, \
        f"image L was built with {li['lay'].slot_size}-word slots, Blob 0's row is for {IMAGE_L_SLOT} " \
        f"(fn6a_island.IMAGE_L_SLOT): image L's NAM_PEDAL / NAM_LAYERS and the constant change together"
    boot, touch = boot_of(e2)
    img_f, unc = image_f_a(boot, li["slots"])
    plan = blob0_plan_a(full_end, li["tables_end"], li["slots"])
    k_f, k_l = plan["K_F"], plan["K_L"]
    assert (k_f, k_l) == fn6a_kinds(full_end), "the kernel's kinds differ from blob0_plan_a's"
    assert img_f[FI.SENT] == k_f, f"the staged Entry 2 holds {img_f[FI.SENT]:#x} at SENT, not K_F {k_f:#x}"
    assert li["img"][FI.SENT] == 0, "image L has content on SENT"
    img_l = dict(li["img"])
    img_l[FI.SENT] = k_l
    words = blob0_append_a(plan, li["tables"], img_f, img_l)
    return dict(e2=e2, e5=e5, full_end=full_end, lite=li, boot=boot, touch=touch, img_f=img_f, img_l=img_l,
                uncovered=unc, plan=plan, words=words, variant=variant)


# ------------------------------------------------------------------ the build's images step
def fn6a_append_cli(s_in, s_out, res_path, variant=FN6A_VARIANT, check=True, stall=0):
    """build_floor2 --full's B3 / B4 step, as a clean stage: s_in (stage_kernel's output) -> s_out with the append
    in Blob 0 (Entry 5), and res_path (a pickle) with everything the checks / the json / the sims need. check: image
    L's KernelCheck (F4, rig bounds, bit-exact) and the Lite tag-write scan (C4) run here (a module graph with no
    FULLNAM module: ssim's own pre-modify)."""
    import pickle
    import stage_kernel as SK
    assert not fullnam_loaded(), "fn6a_append_cli: a FULLNAM module is loaded in this module graph"
    data, _ = pa.load_l6ia_from_any(s_in)
    e2, e5 = entries(data)
    b = fn6a_images_build(e2, e5, variant)
    li, plan = b["lite"], b["plan"]
    new5, l5, err = entry5_with_append(e5, b["words"])
    assert err is None, err
    img, _, _ = l6ia.rebuild_archive(data, {5: new5})
    open(s_out, "wb").write(img)
    lay = li["lay"]
    po = power_on(b["boot"], li["slots"])
    n_cmp, bad = round_trip_a(plan, b["words"], b["img_f"], b["boot"], li["slots"])
    n_cmp20, bad20 = round_trip_a(plan, b["words"], b["img_f"], b["boot"], li["slots"], trips=20)
    res = dict(variant=variant, full_end=b["full_end"], plan=plan, words=b["words"], img_f=b["img_f"],
               img_l=b["img_l"], uncovered=b["uncovered"], power_on=po, slots=tuple(li["slots"]),
               lite_tables=li["tables"], lite_asm=li["asm"], lite_spans=li["spans"],
               lite_syms={k: v for k, v in li["syms"].items() if isinstance(v, int)},
               lite_info={k: v for k, v in li["info"].items()}, lite_free=dict(lay.rg.free),
               lite_spare=lay.report()["spare"], lite_slot=list(lay.slot), lite_slot_size=lay.slot_size,
               lite_sdram_words=lay.sdram_words(), lite_alloc=dict(lay.alloc), lite_rep=lay.rep,
               lite_ddr2_to=lay.ddr2_to, lite_n_code=lay.n_code, lite_n_cold=lay.n_cold,
               h4_boot=h4_boot_writes(e2, li["slots"]), blob0_len=l5, touch=b["touch"],
               round_trip=(n_cmp, bad), round_trip20=(n_cmp20, bad20),
               boot_dead={a: b["boot"].get(a) for lo, hi in DEAD_RUNS_DSP0.values() for a in range(lo, hi)},
               lite_pool=RL.n5.nf.LITE_POOL,          # NAM_LITE_POOL as image L was built (build_floor2.pool_arrived)
               lite_layout={"L": lite_layout(li)},    # its layout (build_floor2.layout_arrived)
               kernel_flags={"L": kernel_flags(li)},  # its switches (build_floor2.flags_arrived)
               fn_meter={"L": getattr(lay, "fn_meter", None)})   # the cycles meter (NAM_FN_METER; build_floor2.meter_arrived)
    if check:
        t = __import__("time").time()
        ok, kres, _k = kernel_check(b["full_end"], variant)
        res["kernel_check"] = (ok, kres if isinstance(kres, str) else {k: str(v) for k, v in kres.items()},
                               round(__import__("time").time() - t))
        sc = scan_tag_writes(li["asm"])
        res["tag_scan"] = {k: (v if isinstance(v, int) else [list(map(str, x)) for x in v]) for k, v in sc.items()}
    if stall:
        res["stall"] = stall_model(stall, variant)
    pickle.dump(res, open(res_path, "wb"))
    print(f"FN6a images: K_F {plan['K_F']:#x}, K_L {plan['K_L']:#x}, K_F0L {plan['K_F0L']:#x}; append "
          f"{plan['append_words']} words {plan['full_end']:#x}..{plan['end']:#x} (Blob 0 {l5:#x} words, headroom "
          f"{plan['headroom']} / after FN6b's {F0L_IMAGE_WORDS}: {plan['headroom_after_f0l']}); image L {variant} "
          f"(L6SAVE {li['info']['l6save'] and hex(li['info']['l6save'])}); round trip F->L->F {n_cmp} words, "
          f"{len(bad)} differ; x20 {len(bad20)} differ" +
          (f"; KernelCheck {'PASS' if res['kernel_check'][0] else 'FAIL'} ({res['kernel_check'][2]} s); tag scan "
           f"{len(res['tag_scan']['tag'])} tag stores, {len(res['tag_scan']['inst_unknown'])} unknown-offset stores"
           if check else ""))
    print(f"wrote {s_out}, {res_path}")
    return res


def main(argv):
    if "--lite-end" in argv:
        assert not fullnam_loaded(), "--lite-end: a FULLNAM module is loaded in this module graph"
        lay = RL.relinked(int(argv[argv.index("--lite-end") + 1], 0))[1]     # (this graph's kernel: the stage's)
        print(f"LITE_END {lay.ddr2_to:#x} {lay.slot_size}")
        return None
    if "--fn6a-append" in argv:
        k = argv.index("--fn6a-append")
        return fn6a_append_cli(argv[k + 1], argv[k + 2], argv[k + 3],
                               variant=argv[argv.index("--variant") + 1] if "--variant" in argv else FN6A_VARIANT,
                               check="--no-check" not in argv,
                               stall=int(argv[argv.index("--stall") + 1]) if "--stall" in argv else 0)
    print(__doc__)
    return None


if __name__ == "__main__":
    main(sys.argv[1:])
