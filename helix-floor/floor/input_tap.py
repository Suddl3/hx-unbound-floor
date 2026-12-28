#!/usr/bin/env python3
"""InputTap: one SHARC primitive that gives a block any hardware input as its key, on either DSP
(NAM_SIDECHAIN, docs/SIDECHAIN.md).

The code sits in the dead code of two primitives no graph uses: 0x100 (entry, 38 instructions) and 0x209
(tail, 21). Nothing branches into either region from outside it. InputTap takes 0x100's registry row:
  [0x100, 0x60fd4d (stock 4-word DM clear, row 0x236), 0, 0, 0x611246 (the link receive's control:
   pid 1 -> state word 0, an int), InputTap, 4 DM words, 0 PM]
State word 0 = the Key index; word 1 = scratch (DSP1: the link channel; DSP0: the reader's channel); words 2, 3 =
the Guitar reader's state.
  index 0 (Self): returns at once and writes nothing (the block keeps its own signal in the key buffer)
  index 1..17: DSP1 -> the stock link receive of that input's channel; DSP0 -> the stock reader of that input
  anything else: 16 zeros
Key list (owner, 2026-12-14; stored in presets, so new sources are only ever appended): Self, Guitar, Aux, Mic,
Return 1..4, USB 1..8, Variax, Variax Mags. (The builds up to HGT1 also had Digital L / R, at 8 and 9; taken out by the
owner 2026-12-24: a preset saved with one of those builds needs its Key picked again if it was USB, Variax or Digital.) DSP0 identity: DM(0xc7360) (0 on DSP0, 1 on DSP1,
set at boot by 0x609daf from pin register 0x1c31 bit 13; the stock port setup branches on it).

simulate(pm, dm) runs InputTap against the stock code (readers and link receive) of the same image in ssim:
every index on both DSPs, 4 cycles each, outputs, reader state, registers and every DM write compared.
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, os.path.join(TOOLS, "sharc"))
import sasm  # noqa: E402
import ssim  # noqa: E402

TAP_ID, TAP_REC = 0x100, 0x2000d8
TAIL_ID, TAIL_REC = 0x209, 0x200198
A_LO, A_HI = 0x8d0a5, 0x8d0cb      # 0x100's code: 38 instructions
B_LO, B_HI = 0x8d3c1, 0x8d3d6      # 0x209's code: 21 instructions
STOCK_CRC = {(A_LO, A_HI): 0xec9c51ac, (B_LO, B_HI): 0xdfd2a31b}  # crc32 of the stock 48-bit words, 3.80.0
DSPID = 0xc7360
RECV = 0x8da35                     # stock link receive (0x232b)
RET, GTR, AUX, MIC, VDI, USB = 0x8ce60, 0x8ce55, 0x8ce6e, 0x8ce71, 0x8ce8c, 0x8ce74
STOCK_RECS = {TAP_REC: [0x100, 0x60d0cf, 0x0, 0x0, 0x60cf7d, A_LO, 0x7, 0x4],
              TAIL_REC: [0x209, 0x60deae, 0x0, 0x0, 0x60de64, B_LO, 0x2, 0x1],
              0x200238: [0x236, 0x60fd4d, 0x0, 0x0, 0x60fcf1, 0x8d69d, 0x4, 0x0],
              0x200348: [0x232b, 0x611262, 0x0, 0x0, 0x611246, RECV, 0x1, 0x0]}
NEW_REC = [TAP_ID, 0x60fd4d, 0, 0, 0x611246, A_LO, 4, 0]
DM_WORDS = 4
KEYS = (["Self", "Guitar", "Aux", "Mic"] + [f"Return {k}" for k in range(1, 5)]
        + [f"USB {k}" for k in range(1, 9)] + ["Variax", "Variax Mags"])
N_IDX = len(KEYS)
# (index range start, its first link channel, the DSP0 reader); the reader's channel = index - start
RANGES = [(16, 30, VDI), (8, 36, USB), (4, 24, RET), (3, 28, MIC), (2, 33, AUX)]
# index -> (link channel on DSP1, DSP0 reader, its channel)
MAP = {1: (29, GTR, 2), 2: (33, AUX, 0), 3: (28, MIC, 0), **{4 + k: (24 + k, RET, k) for k in range(4)},
       **{8 + k: (36 + k, USB, k) for k in range(8)}, 16: (30, VDI, 0), 17: (31, VDI, 1)}
assert N_IDX == 18 and sorted(MAP) == list(range(1, N_IDX))

_chain = "\n".join(f"""        R1 = {lo};
        R3 = {ch};
        R5 = {rd:#x};
        R2 = R0 - R1;
        IF GE JUMP go;""" for lo, ch, rd in RANGES)
SRC = f"""
.section pm {A_LO:#x}
ITAP:   R0 = DM(0, I0);             // the Key index
        R0 = PASS R0;
        IF LE RTS (LR);             // Self: the key buffer keeps the block's own signal
        MODIFY(I0, 1);              // word 1 = the channel / reader channel, words 2, 3 the reader's state
        R1 = {N_IDX};
        COMP(R0, R1);
        IF GE JUMP zero;
{_chain}
        JUMP gtr;                   // only index 1 is left
.section pm {B_LO:#x}
gtr:    R2 = 2;                     // index 1, Guitar: link 29, reader 0x2a94 ch 2 (both ADC halves)
        R3 = 27;
        R5 = {GTR:#x};
go:     R4 = DM({DSPID:#x});        // 0 on DSP0, 1 on DSP1 (stock, set at boot)
        R4 = PASS R4;
        IF NE JUMP dsp1;
        DM(0, I0) = R2;             // DSP0: the stock reader, its channel in word 1
        I12 = R5;
        M12 = 0;
        JUMP (M12, I12);
dsp1:   R2 = R2 + R3;               // DSP1: the stock link receive of that channel
        DM(0, I0) = R2;
        JUMP {RECV:#x};
zero:   R0 = 0;
        L2 = 0;
        LCNTR = 16, DO z1 UNTIL LCE;
z1:     DM(I2, 1) = R0;
        RTS (LR);
"""


def rows():
    """{registry row address: its 8 words}, as key_tap.rows()."""
    return {TAP_REC: NEW_REC}


def assemble():
    secs, syms = sasm.assemble(SRC, "input_tap.asm")
    code = {s.addr + k: w for s in secs for k, w in enumerate(s.words)}
    na = sum(1 for a in code if A_LO <= a < A_HI)
    nb = sum(1 for a in code if B_LO <= a < B_HI)
    assert na + nb == len(code), "InputTap code outside its two regions"
    assert syms["ITAP"] == A_LO and syms["GTR"] == B_LO
    return secs, syms, code, (na, nb)


# ---------------------------------------------------------------- simulator
def _frac_ops():
    """The Guitar reader's fractional multiplies (SSF), which ssim doesn't model, added for this test only.
    Opcodes 01yxf10r (MRF = Rx * Ry), 01yxf00r (Rn = Rx * Ry), 11yxf00r (Rn = MRF - Rx * Ry); y = x = f = 1, r = 0."""
    if getattr(ssim.Sim, "_input_tap_frac", False):
        return
    orig = ssim.Sim._compute1
    M32 = 0xffffffff

    def acc80(s):
        return (ssim.sx(s.mrf[2] & 0xffff, 16) << 64) | (s.mrf[1] << 32) | s.mrf[0]

    def comp(self, c):
        if c and not c >> 22 and (c >> 20 & 3) == 1 and (c >> 12 & 0xff) in (0x7c, 0x78, 0xf8):
            op, n, x, y = c >> 12 & 0xff, c >> 8 & 15, c >> 4 & 15, c & 15
            p = (ssim.s32(self.u[x]) * ssim.s32(self.u[y])) << 1
            if op == 0x7c:
                self.mrf[0], self.mrf[1], self.mrf[2] = p & M32, (p >> 32) & M32, (p >> 64) & 0xffff
            else:
                v = p if op == 0x78 else acc80(self) - p
                self.u[n] = (v >> 32) & M32
            return
        return orig(self, c)
    ssim.Sim._compute1 = comp
    ssim.Sim._input_tap_frac = True


CODEC, USBB, SPD, VAR, FRAME = 0x20000, 0x20200, 0x20400, 0x20500, 0x20800
ST_T, OUT_T, ST_R, OUT_R = 0x10000, 0x10200, 0x11000, 0x11200
SKIP = {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x10, 0x1c, 0x2c}      # R0..R5, I0, I12, M12: InputTap's scratch


def simulate(pm, dm, seed=15, entries=((A_LO, MAP, ""),)):
    """pm / dm: the image's loader view with InputTap in. entries: (entry address, index map, name) of each tap
    (KeyTap has two). Returns (failures, most instructions a call, Self's)."""
    _frac_ops()
    rnd = random.Random(seed)
    f2b = ssim.f2b
    fails = []
    n_max = [0]

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    def fill(mem, loud=False):
        amp = 0x7fffffff if loud else 0x00ffffff
        for k in range(128):
            mem[CODEC + k] = rnd.randint(-amp, amp) & 0xffffffff
            mem[USBB + k] = rnd.randint(-amp, amp) & 0xfffffffe          # LSB = frame marker
        mem[USBB + 5] |= 1                                              # one marker: the reader realigns
        for k in range(32):
            mem[SPD + k] = rnd.randint(-amp, amp) & 0xffffffff
            mem[VAR + k] = rnd.randint(-amp, amp) & 0xffffffff
        for k in range(64 * 16):
            mem[FRAME + k] = f2b(rnd.uniform(-1, 1))

    def run(entry, mem, state, out):
        s = ssim.Sim()
        s.pm.update(pm)
        s.dm.update(mem)
        for k, v in ((5, 0), (6, 1), (7, 0xffffffff), (13, 0), (14, 1), (15, 0xffffffff)):
            s.set(0x20 + k, v)
        s.set(0x16, 0x9000)
        s.set(0x17, 0x9000)
        s.set(0x40, state)
        s.set(0x41, 0x10f00)
        s.set(0x42, out)
        ws, wr0 = [], s.wr
        s.wr = lambda a, v: (ws.append(a & 0xffffffff), wr0(a, v))[1]
        n = s.call(entry, limit=20000)
        n_max[0] = max(n_max[0], n)
        return s, set(ws), n

    base = dict(dm)
    base.update({0xc74db: CODEC, 0xc74dc: USBB, 0xc7e9e: SPD, 0xc7ea0: VAR, 0xc74d3: FRAME})
    idxs = list(range(-3, 40)) + [0x7fffffff, 0x80000000]
    n_self = 0
    for dsp, (tap, chans, side) in [(d, e) for d in (0, 1) for e in entries]:
        mem = dict(base)
        mem[DSPID] = dsp
        for ix in idxs:
            env_t, env_r = [0, 0], [0, 0]
            for cyc in range(4):
                fill(mem, loud=cyc in (1, 2))
                m_t = dict(mem)
                m_t.update({ST_T: ix & 0xffffffff, ST_T + 1: 0x5a5a5a5a, ST_T + 2: env_t[0], ST_T + 3: env_t[1]})
                m_t.update({OUT_T + k: f2b(-9.0) for k in range(16)})
                s_t, ws_t, n = run(tap, m_t, ST_T, OUT_T)
                got = [s_t.dm.get(OUT_T + k) for k in range(16)]
                env_t = [s_t.dm[ST_T + 2], s_t.dm[ST_T + 3]]
                tag = f"DSP{dsp} {side}index {ix} cycle {cyc}"
                check(s_t.dm[ST_T] == ix & 0xffffffff, f"{tag}: the index word changed")
                signed = ix - (1 << 32) if ix & 0x80000000 else ix
                if signed <= 0:                                      # Self (and nonsense below it): nothing at all
                    check(not ws_t, f"{tag}: Self wrote {sorted(map(hex, ws_t))}")
                    n_self = max(n_self, n)
                    continue
                if ix not in chans:
                    check(got == [0] * 16, f"{tag}: not silent")
                    check(ws_t <= set(range(OUT_T, OUT_T + 16)), f"{tag}: writes {sorted(map(hex, ws_t))}")
                    continue
                ch, rd, rch = chans[ix]
                m_r = dict(mem)
                m_r.update({OUT_R + k: f2b(-9.0) for k in range(16)})
                if dsp == 1:
                    entry, rst = RECV, [ch]
                else:
                    entry, rst = rd, [rch] + env_r
                m_r.update({ST_R + k: v for k, v in enumerate(rst)})
                s_r, ws_r, _ = run(entry, m_r, ST_R, OUT_R)
                want = [s_r.dm.get(OUT_R + k) for k in range(16)]
                check(got == want, f"{tag}: output differs from the stock code")
                if dsp == 0:
                    env_r = [s_r.dm[ST_R + 1], s_r.dm[ST_R + 2]]
                    check(env_t == env_r, f"{tag}: reader state differs")
                diff = [hex(c) for c in range(128) if c not in SKIP and s_t.u[c] != s_r.u[c]
                        and not (0x10 <= c < 0x18 and s_t.u[c] - OUT_T == s_r.u[c] - OUT_R)
                        and not (0x40 <= c < 0x48 and (c - 0x40) in (0, 2))]
                check(not diff, f"{tag}: registers differ from the stock code: {diff}")
                rel_t = {a - OUT_T if OUT_T <= a < OUT_T + 16 else (a - ST_T + 0x1000 if ST_T <= a < ST_T + 4 else a)
                         for a in ws_t}
                rel_r = {a - OUT_R if OUT_R <= a < OUT_R + 16 else (a - ST_R + 0x1001 if ST_R <= a < ST_R + 3 else a)
                         for a in ws_r} | {0x1001}
                check(rel_t == rel_r, f"{tag}: writes {sorted(map(hex, rel_t))} vs stock {sorted(map(hex, rel_r))}")
    return fails, n_max[0], n_self
