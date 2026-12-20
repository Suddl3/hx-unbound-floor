#!/usr/bin/env python3
"""The cycles meter in NAM Full's Lite-kind code (a test image only): NAM_FN_METER=1, set by
`build_floor2.py <stock> --mix <mix with F> --meter` (or `--full --meter`). Off (the default) nothing here is imported and every
build is unchanged.

What it measures: the Lite-kind blocks of a NAM Full build run two codes the builder mixes' meter (nam_floor5m) never
ran: image L (fn6_relink: the two-slot Lite relinked around the island, on a DSP with no Full) and F0L (fn6b_f0l: the
one-slot insured Lite packed into DSP 0's dead runs, beside the Full). Their data and code sit elsewhere than the
mixes' Lite, and the memory stalls that placement causes decide what a call really costs. This meter plays, instead
of the block's audio, nam_floor5m's v4 frame (16 samples: eight 2-sample fields, signs + - + - + - + -, each field an
integer n < 32768 played as n / 32768):

  0  +16384                    calibration (any gain after the block scales every field; meter_read divides it out)
  1  -(cycles / 8)             EMUCLK from the call's METER_ENTRY to its exit (x_idle): the window nam_floor5m times
  2  +(I0 - 0x80000) / 16      the caller's DM block (which instance / record)
  3  -(I8 / 64)                the caller's PM block
  4  +FIX(idle % x 100)        the stock idle word of the DSP running the block (DM 0xC3B9B, as nam_floor5i): the
                               WHOLE DSP's load, island, dispatcher and every other block included
  5  -(DM(7, I0) >> 17)        the Model knob word's top bits
  6  +DM(7, I0) & 0x7FFF       its low bits
  7  -(DM(P_SLOT, I0) & 7) x 8 the instance's slot

Placement (the point of the meter: it must time the code where the release puts it). Nothing moves:
  * the two timing points are CALLs that REPLACE one instruction each (the first instruction after METER_ENTRY and
    the first after x_idle); the stub runs the replaced instruction itself and returns. The hot and cold sections
    keep their sizes, so every instruction, every data item and every table stays at its release address;
  * the stubs (METER_PM, one section) go in words the release leaves spare: image L the top of R1's spare (Block 3,
    below the cold code), F0L the chunk's unused words before FSENT (Block 1; the adopt copy writes them, so F0L's
    adopt source carries the stub). DCNT (FLAGREP + 14, a report word no release code uses) holds the call's start.
Overhead inside the timed window: 4 instructions (simulator cycles): the entry stub's DCNT store and RTS, the exit's
CALL and its EMUCLK read (nam_floor5m's inline meter: 2). On the unit CALL and RTS also refill the pipeline: a few
cycles more.

Read it with `meter_read.py`: it tells this frame from nam_floor5m's by field 7 and decodes it (cycles per call, the DSP
load, the instance).
"""
import contextlib
import os
import re

ENV = "NAM_FN_METER"
IDLE_WORD = 0xC3B9B                       # the Floor DSP's stock idle word (nam_floor5i.IDLE_WORD)
ENTRY_ANCHOR = "// METER_ENTRY\n\n    R0 = 0;\n"
EXIT_RE = re.compile(r"\nx_idle:\n(    [^\n;]+;)\n")
SECTION = "METER_PM"                      # the stubs' section (its address an .equ the caller sets)
WINDOW_OVERHEAD = 4                       # instructions the meter adds inside field 1's window (simulator cycles)


def enabled(env=None):
    return (os.environ if env is None else env).get(ENV) == "1"


def stub_src(entry_ins, exit_ins):
    """The two stubs: M_ENT (the call's start into DCNT, then the replaced entry instruction) and M_EXIT (the frame,
    then the replaced exit instruction). Registers as nam_floor5m's meter at the same two places: the exit restores
    R0..R15, I4, I5, I11 from SAVE after x_idle, the entry's R0 is the replaced instruction's."""
    fields = "".join(f"""    F{k} = FLOAT R{k} BY R9;
    PM(I11, M9) = R{k};
    PM(I11, M9) = R{k};
""" for k in range(8))
    return f"""
.section pm {SECTION}
M_ENT:
    R0 = EMUCLK;                        // (fn meter) this call's start
    DM(DCNT) = R0;
{entry_ins}
    RTS;
M_EXIT:
    R0 = EMUCLK;                        // (fn meter) v4 frame, signs + - + - + - + -
    R1 = DM(DCNT);
    R1 = R0 - R1;
    R1 = LSHIFT R1 BY -3;
    R1 = -R1;                           // 1: -cycles / 8
    R0 = 16384;                         // 0: calibration
    R2 = DM(SAVE + 31);                 // 2: (the caller's I0 - 0x80000) / 16
    I4 = R2;
    R3 = 0x80000;
    R2 = R2 - R3;
    R2 = LSHIFT R2 BY -4;
    R3 = DM(SAVE + 46);                 // 3: -(the caller's I8 / 64)
    R3 = LSHIFT R3 BY -6;
    R3 = -R3;
    R8 = 0x7FFF;
    F4 = DM({IDLE_WORD:#X});                   // 4: the DSP's idle % x 100 (stock idle word)
    F9 = 100.0;
    F4 = F4 * F9;
    R4 = FIX F4;
    R4 = R4 AND R8;
    R5 = DM(7, I4);                     // 5: -(DM(7, I0) >> 17); 6: DM(7, I0) & 0x7FFF
    R6 = R5 AND R8;
    R5 = LSHIFT R5 BY -17;
    R5 = -R5;
    R7 = DM(P_SLOT, I4);                // 7: -(the slot x 8)
    R9 = 7;
    R7 = R7 AND R9;
    R7 = LSHIFT R7 BY 3;
    R7 = -R7;
    R9 = -15;                           // n / 32768
    I11 = B11;
{fields}{exit_ins}
    RTS;
"""


def meter_src(src):
    """A Lite kernel source with the two CALL sites and the stub section (METER_PM must be an .equ the caller adds).
    Each anchor must occur exactly once; the instruction counts of the existing sections do not change."""
    assert src.count(ENTRY_ANCHOR) == 1, "fn meter: METER_ENTRY's first instruction (R0 = 0) not found once"
    m = list(EXIT_RE.finditer(src))
    assert len(m) == 1, f"fn meter: x_idle's first instruction found {len(m)} times"
    exit_ins = m[0].group(1)
    assert exit_ins.count(";") == 1 and not re.search(r"\b(JUMP|CALL|RTS|RTI|DO)\b", exit_ins.upper()), exit_ins
    for need in ("DM(SAVE + 31) = I0;", "DM(SAVE + 46) = I8;"):
        assert src.count(need) == 1, f"fn meter: the entry's save {need!r} (the frame's fields 2 / 3) not found once"
    assert SECTION not in src and "M_ENT" not in src and "M_EXIT" not in src
    s, e = m[0].span()
    assert src.index(ENTRY_ANCHOR) < s
    src = src[:s] + f"\nx_idle:\n    CALL M_EXIT;                        // (fn meter) {exit_ins.strip()} in the stub\n" + src[e:]
    src = src.replace(ENTRY_ANCHOR, "// METER_ENTRY\n\n    CALL M_ENT;                         // (fn meter) R0 = 0 in the stub\n")
    return src + stub_src("    R0 = 0;", exit_ins)


def strip_stubs(src):
    """The source without the stub section (for the section sizes: code_sizes counts every pm section after the first
    as cold code)."""
    return src[:src.index(f"\n.section pm {SECTION}\n") + 1]


def n_stub(src):
    """The stubs' instruction count in a metered source (assembled alone with dummy equates)."""
    import nam_floor as nf
    body = src[src.index(f".section pm {SECTION}\n"):]
    eq = "".join(f".equ {k}, 0\n" for k in ("METER_PM", "DCNT", "SAVE", "P_SLOT"))
    secs, _ = nf.sasm.assemble(eq + body.replace(f".section pm {SECTION}", ".section pm METER_PM"), "fn_meter.asm")
    return sum(len(s.words) for s in secs if s.kind == "pm")


def equ(addr):
    return f".equ {SECTION}, {addr:#x}\n"


@contextlib.contextmanager
def installed(n5, addr):
    """nam_floor5.kernel_src metered (meter_src; METER_PM = addr) for the block's duration, with code_sizes held at
    the unmetered source's (the stubs' section is not cold code: the layout must be the release's); put back."""
    k0, c0 = n5.kernel_src, n5.code_sizes
    sizes = c0()
    n5.kernel_src = lambda: equ(addr) + meter_src(k0())
    n5.code_sizes = lambda: sizes
    try:
        yield sizes
    finally:
        n5.kernel_src, n5.code_sizes = k0, c0


# ------------------------------------------------------------------ 48-bit addresses per block (ADSP-2146x map)
# Block 0: instruction 0x8C000 = normal word 0x92000; Block 1: 0xAC000 = 0xB2000; Block 3: both views from 0xE0000.
# Block 0 and 3 are the kernel's own (stage_kernel, fn1_layout); Block 1 follows the same map (the data sheet's
# memory map; FINDINGS' Block 1 0xB2000..0xBE000). Only F0L's meter stubs execute there.
BLOCKS = ((0x8C000, 0x92000, 0x94000), (0xAC000, 0xB2000, 0xB4000), (0xE0000, 0xE0000, 0xE5555))


def nw_of(pm):
    """A 48-bit address -> its pair's first normal word + (pm & 1 ? 1 : 0), as stage_kernel converts (even pm: the
    pair's first word)."""
    for p0, n0, p1 in BLOCKS:
        if p0 <= pm < p1:
            return n0 + (pm - p0) * 3 // 2
    raise AssertionError(f"fn meter: PM {pm:#x} in no block")


def pm_of(nw):
    """A pair's first normal word -> its (even) 48-bit address."""
    for p0, n0, p1 in BLOCKS:
        if n0 <= nw < n0 + (p1 - p0) * 3 // 2:
            assert (nw - n0) % 3 == 0, f"fn meter: normal word {nw:#x} does not start a pair"
            return p0 + (nw - n0) * 2 // 3
    raise AssertionError(f"fn meter: normal word {nw:#x} in no block")


def pair_start(nw, block_nw0):
    """The first pair start at or after nw (pairs are 3 normal words from the block's base)."""
    return nw + (-(nw - block_nw0)) % 3


def pad_pms(pads, block_nw0):
    """[(first even PM, instructions)] for spare normal-word ranges [(lo, hi)] (whole pairs only)."""
    out = []
    for lo, hi in pads:
        a = pair_start(lo, block_nw0)
        n = (hi - a) // 3 * 2
        if n > 0:
            out.append((pm_of(a), n))
    return out


def stub_statements(src):
    """The stub section's statements ([(kind, text)], fn6b_f0l.statements) from a metered source."""
    import fn6b_f0l as F
    body = src[src.index(f"\n.section pm {SECTION}\n") + 1:]
    st = F.statements(body)
    assert st[0] == ("stmt", f".section pm {SECTION}"), st[:1]
    out = []
    for k, s in st[1:]:
        if k == "stmt" and s.lower().startswith(".section"):
            break
        out.append((k, s))
    return out


def place(stmts, pads):
    """The stub statements cut into the pads [(PM, instructions)] in order: each piece ends in a JUMP to the next
    one's label (the stubs are straight-line code: any instruction boundary is a legal cut). -> source text."""
    lines, k, items, n = [], 0, list(stmts), 0
    for j, (pm, room) in enumerate(pads):
        if not items:
            break
        last = j == len(pads) - 1
        lines.append(f".section pm {pm:#x}")
        if j:
            lines.append(f"M_CUT{j}:")
        left = sum(1 for kk, _ in items if kk == "stmt")
        cap = room if (left <= room or last) else room - 1
        used = 0
        while items and used < cap:                    # (a label goes with the instruction after it)
            kk, s = items.pop(0)
            lines.append(f"{s}:" if kk == "label" else f"    {s};")
            used += kk == "stmt"
        if items:
            assert not last, f"fn meter: the stubs do not fit the pads {pads}"
            lines.append(f"    JUMP M_CUT{j + 1};")
            n += 1
    assert not items, f"fn meter: the stubs do not fit the pads {pads}"
    return "\n".join(lines) + "\n", n
