#!/usr/bin/env python3
"""KeyTap: InputTap (input_tap.py) with two sides (NAM_KEY_PAIRS=1, docs/SIDECHAIN.md): a stereo key on one Key knob.

A Sidechain/Key block has two taps, one per side, each on its own 16-sample buffer; the Key knob writes both. A single
source (Guitar, Aux, Mic, a Return) goes to both sides; a pair gives its left half to the left tap and its right half
to the right tap. What the block does with the two buffers is its model's business (stage_sidechain.py): a stereo
detector takes both, a mono one their mix.

The list is the owner's (2026-12-25): it replaces InputTap's before any release. Self .. Return 4 keep their numbers;
Digital, Variax and the single USB channels are gone. Presets store the number, so from now on it only grows at its end.

Same place as InputTap: the dead code of primitives 0x100 (36 of 38 instructions) and 0x209 (21 of 21). The left tap
takes 0x100's registry row, the right one 0x209's; both rows are InputTap's but for the id and the entry. State word 0 =
the Key number; word 1 = the link channel (DSP1) or the reader's channel (DSP0); words 2, 3 = the Guitar reader's state.
  0 (Self): returns at once and writes nothing (the buffer keeps the block's own signal)
  1..13:    DSP1 -> the stock link receive of that input's channel; DSP0 -> the stock reader of that input
  else:     16 zeros
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import input_tap as it  # noqa: E402  (also puts the assembler and the simulator on the path)
import sasm  # noqa: E402

A_LO, A_HI, B_LO, B_HI = it.A_LO, it.A_HI, it.B_LO, it.B_HI
TAP_ID, TAIL_ID, TAP_REC, TAIL_REC = it.TAP_ID, it.TAIL_ID, it.TAP_REC, it.TAIL_REC
IDS = {"L": TAP_ID, "R": TAIL_ID}
STOCK_CRC, STOCK_RECS, DM_WORDS = it.STOCK_CRC, it.STOCK_RECS, it.DM_WORDS
KEYS = (["Self", "Guitar", "Aux", "Mic"] + [f"Return {k}" for k in range(1, 5)] + ["Return 1-2", "Return 3-4"]
        + [f"USB {k}-{k + 1}" for k in (1, 3, 5, 7)])
N_IDX = len(KEYS)
# (range start, its first link channel, the DSP0 reader); a pair's channel = 2 * (index - start) + side
PAIRS = [(10, 36, it.USB), (8, 24, it.RET)]
SINGLES = [(4, 24, it.RET), (3, 28, it.MIC), (2, 33, it.AUX)]
_ONE = {1: (29, it.GTR, 2), 2: (33, it.AUX, 0), 3: (28, it.MIC, 0), **{4 + k: (24 + k, it.RET, k) for k in range(4)}}
# side -> {index: (link channel on DSP1, DSP0 reader, its channel)}
MAPS = {s: {**_ONE, **{8 + k: (24 + 2 * k + j, it.RET, 2 * k + j) for k in range(2)},
            **{10 + k: (36 + 2 * k + j, it.USB, 2 * k + j) for k in range(4)}} for j, s in enumerate("LR")}
assert N_IDX == 14 and all(sorted(m) == list(range(1, N_IDX)) for m in MAPS.values())

_chain = "\n".join(f"""        R1 = {lo};
        R3 = {ch};
        R5 = {rd:#x};
        R2 = R0 - R1;
        IF GE JUMP {to};""" for to, rows in (("pair", PAIRS), ("go", SINGLES)) for lo, ch, rd in rows)
SRC = f"""
.section pm {A_LO:#x}
TAPR:   R4 = 1;                     // the right tap (0x209's row)
        JUMP both;
TAPL:   R4 = 0;                     // the left tap (0x100's row)
both:   R0 = DM(0, I0);             // the Key number
        R0 = PASS R0;
        IF LE RTS (LR);             // Self: the buffer keeps the block's own signal
        MODIFY(I0, 1);              // word 1 = the channel, words 2, 3 the reader's state
        R1 = {N_IDX};
        COMP(R0, R1);
        IF GE JUMP zero;
{_chain}
        JUMP gtr;                   // only 1 is left
.section pm {B_LO:#x}
gtr:    R2 = 2;                     // 1, Guitar: link 29, reader 0x2a94 ch 2 (both ADC halves)
        R3 = 27;
        R5 = {it.GTR:#x};
        JUMP go;
pair:   R2 = R2 + R2;               // a pair: its left or right half
        R2 = R2 + R4;
go:     R4 = DM({it.DSPID:#x});     // 0 on DSP0, 1 on DSP1 (stock, set at boot)
        R4 = PASS R4;
        IF NE JUMP dsp1;
        DM(0, I0) = R2;             // DSP0: the stock reader, its channel in word 1
        I12 = R5;
        M12 = 0;
        JUMP (M12, I12);
dsp1:   R2 = R2 + R3;               // DSP1: the stock link receive of that channel
        DM(0, I0) = R2;
        JUMP {it.RECV:#x};
zero:   R0 = 0;
        L2 = 0;
        LCNTR = 16, DO z1 UNTIL LCE;
z1:     DM(I2, 1) = R0;
        RTS (LR);
"""


def assemble():
    secs, syms = sasm.assemble(SRC, "key_tap.asm")
    code = {s.addr + k: w for s in secs for k, w in enumerate(s.words)}
    na = sum(1 for a in code if A_LO <= a < A_HI)
    nb = sum(1 for a in code if B_LO <= a < B_HI)
    assert na + nb == len(code) == sum(len(s.words) for s in secs), "KeyTap's code outside its two regions"
    assert syms["TAPR"] == A_LO and syms["GTR"] == B_LO
    return secs, syms, code, (na, nb)


def rows():
    """{registry row address: its 8 words} of the two taps."""
    syms = assemble()[1]
    return {rec: [i] + it.NEW_REC[1:5] + [syms["TAP" + s]] + it.NEW_REC[6:]
            for s, i, rec in (("L", TAP_ID, TAP_REC), ("R", TAIL_ID, TAIL_REC))}


def simulate(pm, dm, seed=15):
    """Both taps against the stock readers and link receive of the same image (input_tap.simulate)."""
    syms = assemble()[1]
    return it.simulate(pm, dm, seed, [(syms["TAP" + s], MAPS[s], s + " ") for s in "LR"])
