#!/usr/bin/env python3
"""The store title module (NAM_STORE_TITLE): the NAM Full block's inspector title shows the name of the captures store
slot its Model selects, the way the stock title shows a User IR block's IR name; an empty slot shows the stock
empty-slot text; the Model knob keeps showing the number (as the IR block's knob does).

One position-independent Thumb module, m4/nam_title.s, assembled with zig's clang like the store modules (nam_store's
assembler; this file writes its own `.equ` lines, preamble()). It reads the store's name cache (nam_store.TITLE, filled
by the 0x13 command module) lock-free and never calls the store or touches the card.

Hooks: no new site. ir_title's caves (ir_title.build, seg0 cave) end in two exit literals that this module takes over
(stage_full.fn6c_apply_e0 writes them; ir_title.exits gives their addresses):
  caveA's NON_IR exit (site A 0x280ac164, the title builder): -> nt_title; for the Full (FULL_PID, shown as an Amp
      block: category 12, as ir_title takes the Lite) once the store's boot init has written the state block's MAGIC
      (FN6C_MAGIC, as AFB checks it), the Model's slot name at NAMED_JOIN (as the stock IR branch, after its name copy)
      or the empty text at EMPTY_JOIN; else NON_IR;
  caveB's B_RET exit (site B 0x280ad37c, a knob was drawn): -> nt_knob; the Full's Model redraws the title (B_REDRAW,
      as the IR block's knob 0), else B_RET.
Every other block reaches NON_IR / B_RET exactly as before. The relay at 0x28135078 keeps its form.

Stock facts the module relies on (check_stock asserts the bytes at the two joins):
  NAMED_JOIN 0x280ac948: right after the stock IR branch's `ldr r1, [sp, #0x14]; movs r2, #0x3f; mov r0, r9;
      bl strncpy` (the IR name into the title buffer r9); from here stock measures the title and shortens the name
      with "..." while it does not fit, then goes on with the title. There r4 = 0 (the subcategory) and r8 = 0 (the
      name lookup's result).
  EMPTY_JOIN 0x280aca80 (ir_title.EMPTY): the stock IR branch's unused-slot exit: the stock empty-slot text (its
      literal at 0x280acb2c, 0x11 bytes) into the title buffer, then on with the title.

    python nam_title.py --assemble [--update-symbols]   write m4/nam_title.bin and check its .json (and the
                                                        NAM_STORE_LITE variant's m4/nam_title_lite.bin / .json)
    python nam_title.py --check                         verify it without changing it
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_store as NS  # noqa: E402
import ir_title as IT  # noqa: E402
import ir_filter as IF  # noqa: E402

M4 = os.path.join(HERE, "m4")
SRC, BIN, SYMS = (os.path.join(M4, "nam_title" + x) for x in (".s", ".bin", ".json"))
BIN_LITE, SYMS_LITE = (os.path.join(M4, "nam_title_lite" + x) for x in (".bin", ".json"))     # the NAM_STORE_LITE variant
PREFIXES = ("nt_",)
FULL_PID = 383                          # NAM A2 Full (fn1_arm_facts.FN6A_PIDS["full"]; stage_main's preset ids)
LITE_PIDS = dict(A2=380, L16=516, L14=572, PEDAL=768)   # NAM_STORE_LITE: the other blocks the title serves (ir_filter.KTAB's)
NAMED_JOIN = 0x280AC948
EMPTY_JOIN = IT.EMPTY
assert set(IF.KTAB) == {FULL_PID, *LITE_PIDS.values()}
assert NS.SB_OFF["MAGIC"] == 0 and NS.TITLE - NS.TITLE_OFF == NS.SB   # nt_title reads the state block's MAGIC at TITLE - T_OFF
STOCK = (
    (0x280AC93E, "05993f224846a9f0f4f9", "the IR branch's name copy (ldr r1, [sp, #0x14]; movs r2, #0x3f; mov r0, r9; "
                                         "bl strncpy) before NAMED_JOIN"),
    (NAMED_JOIN, "0aa820f0c3fc", "NAMED_JOIN: add r0, sp, #0x28; bl (the title's width)"),
    (EMPTY_JOIN, "2a4911224846", "EMPTY_JOIN: ldr r1, =(the empty-slot text); movs r2, #0x11; mov r0, r9"),
    (IT.NON_IR, "0120", "NON_IR: movs r0, #1"),
)


def kind_mask_equs():
    """KM_<block>: the lite title's per-id word, ir_filter.KTAB's {kind, class mask} as (kind - 1) | mask << 2."""
    pids = {"FULL": FULL_PID, **{k: v for k, v in LITE_PIDS.items()}}
    km = {f"KM_{k}": (IF.KTAB[p][0] - 1) | IF.KTAB[p][1] << 2 for k, p in pids.items()}
    km["KM_OFF"] = 4 * (len(pids) + 1) - 4         # nt_km - nt_pids - 4: from the word after a matched id to its km word
    return km


def preamble(lite=False):
    eq = {"LITE": int(lite), "FULL_PID": FULL_PID, **{f"PID_{k}": v for k, v in LITE_PIDS.items()}, "CTX_FN": IT.CTX_FN, "PARAM_FN": IT.PARAM_FN, "NON_IR": IT.NON_IR,
          "NAMED_JOIN": NAMED_JOIN, "EMPTY_JOIN": EMPTY_JOIN, "B_RET": IT.B_RET, "B_REDRAW": IT.B_REDRAW,
          "CAT_AMP": IT.CAT_AMP, "T_OFF": NS.TITLE_OFF, "SB_MAGIC_V": NS.FN6C_MAGIC,
          "TITLE": NS.TITLE, "NCAP": NS.NCAP, "T_SHIFT": NS.TITLE_ENTRY.bit_length() - 1, "T_NAME": NS.TITLE_NAME,
          "T_TAG": NS.TITLE_TAG}
    eq.update({f"T_{k}": v for k, v in NS.TITLE_STATE.items()})
    if lite:
        eq.update(T_KSHIFT=NS.TITLE_KIND_SHIFT, T_CSHIFT=NS.TITLE_CLASS_SHIFT, T_MASK=NS.TITLE_MASK, **kind_mask_equs())
    lines = [".syntax unified", ".thumb", ".text"] + [f".equ {k}, {v:#x}" for k, v in eq.items()]
    return "\n".join(lines) + "\n"


def assemble(*, check=False, update_symbols=False, source=None, lite=False):
    """(code, symbols). source: the .s text to use instead of the file (mutants): nothing written or compared.
    lite: the NAM_STORE_LITE variant (LITE 1: m4/nam_title_lite.bin / .json)."""
    text = source if source is not None else open(SRC, encoding="ascii").read()
    pbin, psyms = (BIN_LITE, SYMS_LITE) if lite else (BIN, SYMS)
    with tempfile.TemporaryDirectory() as d:
        b, code = NS._zig(preamble(lite) + text, d)
    syms = NS._symbols(b, PREFIXES)
    if source is not None:
        return code, syms
    expected = json.load(open(psyms)) if os.path.isfile(psyms) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled nam_title symbols differ from the committed map; review before --update-symbols.")
    if check:
        with open(pbin, "rb") as f:
            if f.read() != code:
                raise ValueError("Assembled nam_title bytes differ from the committed binary.")
    else:
        with open(pbin, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(psyms, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load(lite=False):
    return open(BIN_LITE if lite else BIN, "rb").read(), json.load(open(SYMS_LITE if lite else SYMS))


def entries(va, syms=None, lite=False):
    """{nt_title, nt_knob}: the two exits' new targets (Thumb bit set) for the module at va."""
    syms = syms or load(lite)[1]
    assert va % 4 == 0
    return {k: (va + syms[k]) | 1 for k in ("nt_title", "nt_knob")}


def check_stock(im):
    for va, want, what in STOCK:
        got = im.rd(va, len(want) // 2).hex()
        assert got == want, f"{va:#x} ({what}) is not stock: {got}"


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        for lite in (False, True):
            code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv, lite=lite)
            print(f"title{' (lite)' if lite else ''}: {len(code)} bytes; {len(syms)} symbols")
    else:
        print(__doc__)
