"""The Lite placement for the FN6 swap: the relinked two-slot Lite image (image L), the readers of the Full kernel's
boot stream (Entry 2's LDR blocks, the model table at the end of Blob 0) and the swap runs of the two TCB chains.
Nothing else is edited (nam_floor5's region table and PLACE are changed in this process only, and put back).

Image L: nam_floor5 (SLOTS = 2) relinked so the island span 0x9B8C1..0x9B960 stays free: R3' split at the span
(R3 below, R3B above), SLOT0 / SLOT1 in the H4 tail 0xB7098..0xB73B7 (Block 1), RCH0 / RCH1 / IN in R3B; its
read-only tables follow Full's model table in Blob 0. kernel_check (bit-exact, the stage_kernel rule) runs on it
with the rig bounds.

Image F is the Full kernel's power-on words over the same ranges: boot_image interprets Entry 2 block by block, so
it gives what the boot stream leaves there at power-on; the R1 words no block covers hold the unhook routine
(fn6_island.py) in EP0's spare and 0 in the rest.

Swap ranges (both images, both DSPs): R3 0x9B6C1..0x9B8C1, R3B 0x9B960..0x9BA5F, R2' 0xE6634..0xE674A,
R1 0xE729A..0xE8000; image L also the slot words of the H4 tail. Guards and the island span are never written.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fn6_island as IS  # noqa: E402  (sets the SHARC path)

os.environ.setdefault("NAM_MAX_BLOCKS", "16")
L = IS.L
import upstream  # noqa: E402,F401  (TOOLS on sys.path)
sys.path.insert(0, upstream.TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import nam_floor5 as n5  # noqa: E402
import nam_lite  # noqa: E402
from stage_model import BLOB0_BASE, BLOB0_CAP  # noqa: E402

nm, nf, sasm = n5.nm, n5.nf, IS.sasm
FULL_TABLE_WORDS = 13495                      # Full's model table: the last words of Blob 0

ISL = IS.SPAN                                 # 0x9B8C1..0x9B960
H4 = (0xB7098, 0xB73B7)                       # the H4 tail common to both DSPs (DSP 0's starts at 0xB7038)
RUNS = {"R3": (0x9B6C1, ISL[0]), "R3B": (ISL[1], 0x9BA5F), "R2": (0xE6634, 0xE674A), "R1": (0xE729A, 0xE8000)}
SCR = RUNS["R2"][0]                           # the chain's copy lands here: inside the LAST run (R2')
NT = 5                                        # TCBs per chain (image F's R1 is split in two to match image L's H4 run)


# ------------------------------------------------------------------ the Full kernel's Entry 2 and model table
def ldr_blocks(e2):
    """Entry 2's LDR blocks after the 384-word header: (tag, count, addr, payload)."""
    w = struct.unpack('<%dI' % (len(e2) // 4), e2)
    NW = {5: lambda c: ((c + 1) & ~1) * 3 // 2, 4: lambda c: c, 3: lambda c: (c + 1) // 2,
          6: lambda c: c * 2, 0: lambda c: 384, 10: lambda c: c, 9: lambda c: c}
    i, out = 384, []
    while i + 3 <= len(w):
        tag, cnt, addr = w[i:i + 3]
        n = NW.get(tag, lambda c: 0)(cnt)
        if tag == 0:
            break
        out.append((tag, cnt, addr, list(w[i + 3:i + 3 + n])))
        i += 3 + n
    return out


def nw_of_pm(pm):
    return L.nw3(pm) if pm >= L.NW3 else L.nw0(pm)


def boot_image(e2, lo=0x92000, hi=0x100000):
    """{normal word: value} the LDR stream leaves in [lo, hi) (later blocks over earlier), and the blocks that touch
    the swap ranges [(tag, first nw, words)]. Tags: 1 ZERO_LDATA, 4 INIT_L32, 5 INIT_L48 (PM address), 3 INIT_L16."""
    mem, touch = {}, []
    for tag, cnt, addr, p in ldr_blocks(e2):
        if tag == 1:
            words = [(addr + k, 0) for k in range(cnt)]
        elif tag == 4:
            words = [(addr + k, p[k]) for k in range(cnt)]
        elif tag == 5:
            a0 = nw_of_pm(addr)
            words = [(a0 + k, v) for k, v in enumerate(p)]
        elif tag in (2, 3, 6, 7, 8, 9, 10):
            if lo <= addr < hi and tag not in (7, 8, 9, 10):
                raise AssertionError(f"LDR tag {tag} at {addr:#x} inside internal memory: not modelled")
            continue
        else:
            continue
        hit = [(a, v) for a, v in words if any(x <= a < y for x, y in RUNS.values())]
        if hit:
            touch.append((tag, hit[0][0], len(hit)))
        for a, v in words:
            if lo <= a < hi:
                mem[a] = v
    return mem, touch


def full_tables_base(e5):
    """Full's model table: the last FULL_TABLE_WORDS words of its Blob 0 (stage_kernel appends them)."""
    w = list(struct.unpack('<%dI' % (len(e5) // 4), e5))
    ln, off = w[w[3]], w[w[3] + 1]
    return BLOB0_BASE + ln - FULL_TABLE_WORDS, BLOB0_BASE + ln, w[off + ln - FULL_TABLE_WORDS: off + ln]


# ------------------------------------------------------------------ the relink
# every item keeps the memory block it has in nam_floor5's SLOTS = 2 layout (Block 0: R3 / R3B, Block 3: R1 / R2'), but the
# slots, which leave Block 0 for the H4 tail (Block 1): the island span takes 159 of R3's words
PIN = dict(SLOT0=["H4"], SLOT1=["H4"], OUTBUF=["R3"], FTAB=["R3"], RCH0=["R3B"], RCH1=["R3B"], IN=["R3B"],
           **{k: ["R2"] for k in ("SAVE", "X", "HS", "FLAGREP", "FCH0", "FCH1", "LCH", "WADDR")},
           **{k: ["R1"] for k in ("SB", "LB", "JOBS", "WCH0", "SLOTTAB")})
# PAIR + NOSENT (nam_floor5.PAIR: NAM_PAIR=1 at import): a second write-back chain WCH1 and no WADDR. The insured
# variant's R1 (the code grows into it) then has no room for SLOTTAB, so the write-back chains go to Block 0: WCH1 in
# R3, WCH0 and SLOTTAB in R3B. Without PAIR the pins above are the placement.
if n5.PAIR:
    PIN.update(WCH1=["R3"], WCH0=["R3B"], SLOTTAB=["R3B"])
# NAM_PEDAL / NAM_LAYERS (nam_floor5.PEDAL / LAYERS): the pedal's code and the layer-count pair grow the code into R1,
# which then has no room for LB (352 words), and a slot is 192 words. LB goes to R3 (Block 0), OUTBUF from R3 to R3B to
# make its room, and with PAIR WCH1 follows OUTBUF to R3B (R3 has no room left for it beside LB). Spare then: R3 16,
# R3B 45, R1 117 (insured), R2 50. This placement is for NAM_PEDAL + NAM_LAYERS with NAM_PAIR + NAM_NOSENT: without
# PAIR the two-slot image does not place (R3B has no room for RCH0).
if n5.PEDAL or n5.LAYERS:
    PIN.update(LB=["R3"], OUTBUF=["R3B"])
    if n5.PAIR:
        PIN.update(WCH1=["R3B"])


def relinked(tables_base, inst_bounds=None):
    """nam_floor5 (SLOTS = 2) built with the FN6 regions. Returns (asm, lay). Module state is put back."""
    R = n5.REGIONS3                                    # (the same dict as nam_floor2.REGIONS2)
    saved_r, saved_p, saved_s = dict(R), dict(n5.PLACE), n5.SLOTS
    try:
        items = [("R3", (R["R3"][0], ISL[0])), ("R1", R["R1"]), ("R2", R["R2"]), ("RX", R["RX"]),
                 ("R3B", (ISL[1], R["R3"][1])), ("H4", H4)]
        R.clear()
        R.update(items)
        n5.PLACE.clear()
        n5.PLACE.update(saved_p)
        n5.PLACE.update(PIN)
        n5.SLOTS = 2
        asm, lay = n5.build(tables_base=tables_base, inst_bounds=inst_bounds)
        if os.environ.get("NAM_FN_METER") == "1":      # the cycles-meter test image (fn_meter.py; off: never read)
            asm, lay = _metered(asm, lay, tables_base, inst_bounds)
    finally:
        R.clear()
        R.update(saved_r)
        n5.PLACE.clear()
        n5.PLACE.update(saved_p)
        n5.SLOTS = saved_s
    return asm, lay


METER_GAP = 2                                 # (fn meter) spare words left between R1's last item and the stubs


def _metered(asm, lay, tables_base, inst_bounds):
    """(NAM_FN_METER=1) The same build with fn_meter's stubs at the top of R1's spare (Block 3, right below the cold
    code); everything else at the release build's (lay's) addresses, asserted. Returns (asm, lay) of the metered
    build and records lay.fn_meter = dict(pm, nw, n, spare)."""
    import fn_meter as FM
    lo, hi = lay.rg.free["R1"]
    assert hi == lay.cold_nw, "R1's spare does not end at the cold code"
    with FM.installed(n5, 0):
        n = FM.n_stub(n5.kernel_src())
    nw0 = hi - (n + 1) // 2 * 3
    assert (nw0 - nm.NW3) % 3 == 0 and nw0 >= lo + METER_GAP, \
        f"fn meter: the stubs ({n} instructions) do not fit R1's spare {lo:#x}..{hi:#x}"
    pm = nm.NW3 + (nw0 - nm.NW3) * 2 // 3
    with FM.installed(n5, pm):
        masm, mlay = n5.build(tables_base=tables_base, inst_bounds=inst_bounds)
    assert mlay.alloc == lay.alloc and mlay.rg.free == lay.rg.free and mlay.slot == lay.slot, "fn meter: an item moved"
    assert (mlay.n_code, mlay.n_cold, mlay.code_pm, mlay.cold_pm, mlay.ddr2_to) == \
        (lay.n_code, lay.n_cold, lay.code_pm, lay.cold_pm, lay.ddr2_to), "fn meter: the code or the tables moved"
    mlay.fn_meter = dict(pm=pm, nw=nw0, n=n, spare=(lo, hi))
    return masm, mlay


class Rig6(n5.Rig):
    """nam_floor5's rig with DMA allowed into the FN6 regions (R3B and the H4 tail too)."""

    def __init__(self, asm, lay, seed=1, **dma):
        super().__init__(asm, lay, seed, **dma)
        self.allowed = [lay.claims()[0], (0x9B6B1, ISL[0]), (ISL[1], 0x9BA5F), (0xE729A, 0xE8000),
                        (0xE6624, 0xE674A), H4]


def kernel_check(tables_base):
    """stage_kernel's KernelCheck on the relinked build (rig bounds, MAX_STEADY 60000 as the image build sets)."""
    casm, clay = relinked(tables_base, inst_bounds=n5.RIG_BOUNDS)
    nm.REP = clay.rep
    nm.MAX_STEADY = 60000
    nm.Rig, rig0 = Rig6, nm.Rig
    R = n5.REGIONS3
    saved = dict(R)
    try:
        R.clear()
        R.update([("R3", (saved["R3"][0], ISL[0])), ("R1", saved["R1"]), ("R2", saved["R2"]), ("RX", saved["RX"]),
                  ("R3B", (ISL[1], saved["R3"][1])), ("H4", H4)])
        ok, res, k = nm.check(casm, clay, nam_lite.placeholder())
    finally:
        nm.Rig = rig0
        R.clear()
        R.update(saved)
    return ok, res, k


def lite_image(asm, lay):
    """Image L: {normal word: value} over the swap ranges and the slot words: every word Lite's boot content
    writes (code packed as INIT_L48 packs it, data sections), 0 for the rest of the ranges. Also returns the code
    sections' spans and the slots' span."""
    secs, syms = sasm.assemble(asm, "nam_floor5_fn6.asm")
    img = {a: 0 for x, y in RUNS.values() for a in range(x, y)}
    lo_s = min(lay.slot)
    hi_s = max(lay.slot) + lay.slot_size
    for a in range(lo_s, hi_s):
        img[a] = 0
    spans = []
    for s in secs:
        if s.kind == "pm":
            a0 = nw_of_pm(s.addr)
            ws = L.pack48(list(s.words) + [0] * (len(s.words) & 1))
            spans.append(("pm", s.addr, a0, len(ws)))
        elif s.kind == "dm" and s.addr < 0x100000:
            a0, ws = s.addr, list(s.words)
            spans.append(("dm", s.addr, a0, len(ws)))
        else:
            continue
        for k, v in enumerate(ws):
            a = a0 + k
            assert a in img, f"Lite's boot content at {a:#x} is outside the swap ranges and the slots"
            img[a] = v
    return img, spans, syms, (lo_s, hi_s)


# ------------------------------------------------------------------ the chains
def chain_runs(kind, slots=None):
    """The image's runs in chain order (the last one holds the scratch the chain itself is copied to)."""
    r1a = (RUNS["R1"][0], 0xE7AD0)
    r1b = (0xE7AD0, RUNS["R1"][1])
    if kind == "F":
        return [("R3", RUNS["R3"]), ("R3B", RUNS["R3B"]), ("R1a", r1a), ("R1b", r1b), ("R2", RUNS["R2"])]
    return [("H4", slots), ("R3", RUNS["R3"]), ("R3B", RUNS["R3B"]), ("R1", RUNS["R1"]), ("R2", RUNS["R2"])]
