#!/usr/bin/env python3
"""PRE, the pre-hook in front of arm_guards' budget HOOK. Built like fullnam_guard.py
(its GuardAsm, its capstone self-check). stage_full.py (NAM_FULL_COST=1, with NAM_FULL=1) puts PRE in the seg0 cave
after the FULLNAM1 guard (with NAM_FN6A=1 both at the start of the tables' hole, fullnam_route.fn6a_place) and
writes PRE's address into the word at 0x28135074 (the jump the stock budget check 0x28135070 already is:
`ldr.w pc, [pc]; .word`). HOOK itself (arm_guards.py) and every other cave item stay where they are, byte for byte.

Why: Table 1 holds one DSP cost per model. With the NAM row at 100 (the path 1 endpoint's real price) nothing keeps
path 2 (DSP 1) for the Full block alone, a second NAM block off a DSP, or the amp + cab NAM items greyed. PRE does.

PRE_DOC (below) is the behaviour. Stock facts it rests on (all read in the stock Entry 0):
- both callers of 0x28135070 pass the DSP index in r0 (ldrb r0, [r6] at 0x2811de68; ldrb.w r0, [fp] at 0x2814b7ec) and
  the DSP's cost total with the change in r1;
- the browser's availability pass (return 0x2814b7fe): fp = the DSP struct, [sp + 0x38] = the model's browser item
  (a descriptor: byte 0 type, word 4 the model symbol), sp + 0x60 = the descriptor of the block at the target
  position, filled by 0x28140484 -> 0x2811fccc: for an fx block {type [rec + 0x28], symbols [rec + 0x54],
  [rec + 0x70]} (0x2811fdd6..), for an empty position type 0 and both symbols -1 (0x2811fcf8.., 0x2811fdf0..);
- the move / paste / add check 0x2811de44 (return 0x2811de74): r6 = the DSP struct; its frame is 32 bytes, its
  caller's return address at +28. Caller 0x28125a2c (return 0x28125ade): the descriptor in r8 (saved at +24), the
  replaced record or 0 in its own [sp + 0x14] = +0x34 here (0x28125a3e / 0x28125a7a..0x28125ad2). Caller 0x28125c80
  (the add: paste, move, preset load; return 0x28125cf8): the descriptor in r6 (saved at +16), nothing replaced;
- a record: in use = bit 0 of word +0x24; its model's symbol = word +0x54 (loadBlock 0x2811f45a -> 0x280e01fa).
usage: fullnam_cost.py   (prints FN6a's PRE listing at its --full address, fullnam_route.fn6a_place)"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arm_guards as ag  # noqa: E402
import fn1_arm_facts as F  # noqa: E402
import fullnam_guard as G  # noqa: E402

COST = 100                                   # Table 1's NAM row in this image (NAM_DSP_COST)
FULL_COST = 7500                             # what a NAM block counts on DSP 1 (FULLNAM1's cost)
SUR = FULL_COST - COST                       # R3's surcharge
NAM_BTYPE = F.FULL_BTYPE                     # 0x11: the plain amp type (R2)
REC_SYM_OFF = 0x54                           # a record's model A symbol
FRAME = 36                                   # PRE's push {r0-r7, lr}
AV_ITEM, AV_REPL = 0x38, 0x60                # the availability pass's frame: the browser item; the replaced descriptor
MV_RET, MV_R8, MV_R6, MV_C1_REC = 28, 24, 16, 32 + 0x14   # the move check's frame (32 bytes), then caller C1's [sp + 0x14]
REC0_OFF, BIG0_OFF = F.REC_OFF(0), F.REC_OFF(13)
assert (REC0_OFF, BIG0_OFF, F.REC_SIZE, F.N_FX_OFF, F.N_FX) == (0xAF0, 0x8C54, 0x9F4, 0xAC4, 13)
assert F.REC_OFF(14) == BIG0_OFF + F.REC_SIZE and F.REC_OFF(15) == BIG0_OFF + 2 * F.REC_SIZE
assert F.REC_INUSE == (0x24, 0) and F.DSP_STRUCT_SIZE == ag.DSP_STRUCT == 0xB424 and F.DSP_INDEX_OFF == 0

PRE_DOC = """\
FULLNAM3 budget pre-hook PRE (fullnam_cost.py; stage_full.py NAM_FULL_COST=1).
Where: the stock budget check 0x28135070 jumps to PRE instead of HOOK; PRE ends by jumping to HOOK (arm_guards.py,
unchanged) with every register, sp and lr as it got them, except r1 when rule R3 applies; or it returns 0 itself.
Rules, for the block that is about to be offered (browser), added, pasted, moved or loaded (preset):
  R1  a NAM block is refused when the DSP would then hold more than one NAM block.
  R2  a NAM block whose block type is not 0x11 (the amp + cab items) is refused, on either DSP.
  R3  on DSP 1, when the DSP would hold a NAM block after the change, 7,400 is added to the cost total before
      HOOK's "at most 9,000": 1,500 + 100 + 7,400 = 9,000, FULLNAM1's sum. So Full fits only on an empty path 2
      and nothing fits beside it. The 7,400 is added once, not per NAM block (with R1 there is never more than
      one).
"Would hold" = NAM records in use on that DSP, less the replaced block if it is NAM, plus the new block if it is NAM.
PRE changes nothing (HOOK alone decides, as without PRE) when: the return address is not one of the two stock
callers'; the move check's caller is not one of its two; the DSP struct or the descriptor pointer is 0; the
descriptor lies inside the target DSP's struct (see below); the replaced-record pointer is not 0 and not inside the
target DSP struct's records; the DSP index in r0 is not 0 or 1 or is not the struct's own; the struct's record count
is not 1..13; no NAM block is involved.
The "descriptor inside the struct" test is HOOK's own first test, kept so that PRE never decides where HOOK would
not. No stock caller passes such a pointer (the add's descriptor is in its caller's request, the insert's in the
core's block model), so it is unreachable from stock code. It is NOT what
lets a NAM block move within its DSP: left / right and a swap never reach the budget check, and up / down onto an
empty position removes the block first (its record released, the total recomputed) and then adds it, so PRE sees
an ordinary add onto a DSP without a NAM record in use.
"""


PRE_DOC_G = """\
Part R adds rule G to PRE (fullnam_cost.build(..., grey=True); fullnam_route.py places it). Without rule G (grey=False,
the default) PRE is the budget pre-hook described above.
  G   a NAM block (after R2: the plain amp type) offered by the browser's availability pass, or checked by the
      fit check's canPlace (caller C1: the browser's assign, a live paste 0x281395e0, a favourite or editor command
      through setBlockAtPosition 0x28147dc8 / 0x28147e94, split / merge), for DSP 0 is refused when DSP 1 holds any
      block that is not NAM (a record in use, bit 0 of +0x24, with a browser block type 1..0x21 at +0x28 and a
      symbol at +0x54 other than the NAM symbol). The engine itself (a NAM block on DSP 1) does not count.
      Not applied for the add 0x28125c80 (caller C2: preset load, a move, and the commit half of every add), so a
      saved preset with NAM on path 1 and anything on path 2 still loads; not applied on DSP 1; not applied when
      DSP 1's struct record count is not 1..13 (unknown: HOOK alone).
  S   the same NAM block, on EITHER DSP, offered by the availability pass or checked by C1, is refused while Preset
      Spillover is on (byte 0x2818f624: Global Setting 128's mirror, set by 0x28091eb8 right after the settings write
      of id 0x80 at 0x280d8634, and stored directly at init 0x280930a0 and by the bus settings case 0x28091348;
      read by 0x28091eac, the getter the UI's output stepper uses before it offers Path 2A).
      Not on C2: a saved NAM preset still loads with Spillover on (silent).
"""
SPILL = 0x2818F624                          # rule S: Preset Spillover (byte)


def build(base, hook, full_symbol, grey=False):
    """PRE at `base` (word aligned, Thumb), jumping on to `hook` (arm_guards' HOOK). full_symbol: the NAM model's
    symbol in the image being built (as fullnam_guard.build's). grey: rule G (PRE_DOC_G); False gives
    the PRE without rule G byte for byte."""
    assert base % 4 == 0 and hook % 2 == 0 and 0 < full_symbol < 1 << 32
    a = G.GuardAsm(base)
    sp_ld = lambda rt, off: (f"ldr r{rt}, [sp, {G.hx(off)}]" if off else f"ldr r{rt}, [sp]", ag.ldr_sp(rt, off))
    a.label("pre")
    a.i("push {r0, r1, r2, r3, r4, r5, r6, r7, lr}", 0xB5FF)
    a.i("mov r4, lr", ag.mov(4, ag.LR))
    a.lit(7, "avail_ret")
    a.i("cmp r4, r7", ag.cmpr(4, 7))
    a.b("eq", "avail")
    a.lit(7, "move_ret")
    a.i("cmp r4, r7", ag.cmpr(4, 7))
    a.b("ne", "pass")
    # ---- the move / paste / add check: r6 = the DSP struct (the caller's, not yet touched here)
    a.i(*sp_ld(0, FRAME + MV_RET))
    a.lit(7, "c1_ret")
    a.i("cmp r0, r7", ag.cmpr(0, 7))
    a.b("eq", "m_c1")
    a.lit(7, "c2_ret")
    a.i("cmp r0, r7", ag.cmpr(0, 7))
    a.b("ne", "pass")
    a.i(*sp_ld(2, FRAME + MV_R6))                       # r2 = the descriptor (0x28125c80's r6)
    a.i("movs r3, #0", ag.movs(3, 0))                   # nothing replaced
    a.b("al", "m_chk")
    a.label("m_c1")
    a.i(*sp_ld(2, FRAME + MV_R8))                       # r2 = the descriptor (0x28125a2c's r8)
    a.i(*sp_ld(3, FRAME + MV_C1_REC))                   # r3 = the replaced record or 0 (its [sp + 0x14])
    a.label("m_chk")
    a.i("cmp r6, #0", ag.cmpi(6, 0))
    a.b("eq", "pass")
    a.i("cmp r2, #0", ag.cmpi(2, 0))
    a.b("eq", "pass")
    a.lit(7, "kb424")
    a.i("adds r7, r6, r7", ag.adds3(7, 6, 7))           # r7 = the struct's end
    a.i("cmp r2, r6", ag.cmpr(2, 6))
    a.b("lo", "m_out")
    a.i("cmp r2, r7", ag.cmpr(2, 7))
    a.b("lo", "pass")                                   # the descriptor inside the target struct: HOOK's test (PRE_DOC: unreachable from stock)
    a.label("m_out")
    a.i("movs r5, #0", ag.movs(5, 0))                   # r5 = the replaced block is NAM
    a.i("cmp r3, #0", ag.cmpi(3, 0))
    a.b("eq", "have")
    a.i("cmp r3, r7", ag.cmpr(3, 7))
    a.b("hs", "pass")                                   # a record pointer outside the struct's records: not ours to read
    a.lit(0, "kaf0")
    a.i("adds r0, r6, r0", ag.adds3(0, 6, 0))
    a.i("cmp r3, r0", ag.cmpr(3, 0))
    a.b("lo", "pass")
    a.i(f"ldr r0, [r3, {G.hx(REC_SYM_OFF)}]", ag.ldr_imm(0, 3, REC_SYM_OFF))
    a.lit(7, "sym")
    a.i("cmp r0, r7", ag.cmpr(0, 7))
    a.b("ne", "have")
    a.i("movs r5, #1", ag.movs(5, 1))
    a.b("al", "have")
    # ---- the two exits (here, in reach of every conditional branch)
    a.label("pass")
    a.i("pop.w {r0, r1, r2, r3, r4, r5, r6, r7, lr}", 0xE8BD, 0x40FF)
    a.ldrpc("hook")
    a.label("no")
    a.i("pop.w {r0, r1, r2, r3, r4, r5, r6, r7, lr}", 0xE8BD, 0x40FF)
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("bx lr", ag.BX_LR)
    # ---- the browser's availability pass: fp = the DSP struct
    a.label("avail")
    a.i("mov r6, fp", ag.mov(6, ag.FP))
    a.i("cmp r6, #0", ag.cmpi(6, 0))
    a.b("eq", "pass")
    a.i(*sp_ld(2, FRAME + AV_ITEM))                     # r2 = the browser item (a descriptor)
    a.i("cmp r2, #0", ag.cmpi(2, 0))
    a.b("eq", "pass")
    a.i(f"add r3, sp, {G.hx(FRAME + AV_REPL)}", ag.add_sp(3, FRAME + AV_REPL))
    a.i("movs r5, #0", ag.movs(5, 0))
    a.i("ldrb r0, [r3]", ag.ldrb_imm(0, 3, 0))          # the replaced block's type: 0 = an empty position
    a.i("cmp r0, #0", ag.cmpi(0, 0))
    a.b("eq", "have")
    a.i("ldr r0, [r3, #4]", ag.ldr_imm(0, 3, 4))
    a.lit(7, "sym")
    a.i("cmp r0, r7", ag.cmpr(0, 7))
    a.b("ne", "have")
    a.i("movs r5, #1", ag.movs(5, 1))
    # ---- r2 = the new block's descriptor, r5 = the replaced block is NAM, r6 = the DSP struct
    a.label("have")
    a.i("ldr r0, [sp]", ag.ldr_sp(0, 0))                # the DSP index as the caller passed it
    a.i("ldrb r3, [r6]", ag.ldrb_imm(3, 6, F.DSP_INDEX_OFF))
    a.i("cmp r0, r3", ag.cmpr(0, 3))
    a.b("ne", "pass")
    a.i("cmp r0, #1", ag.cmpi(0, 1))
    a.b("hi", "pass")
    a.lit(7, "sym")
    a.i("ldr r1, [r2, #4]", ag.ldr_imm(1, 2, F.FULL_SYMBOL_OFF))
    a.i("cmp r1, r7", ag.cmpr(1, 7))
    a.b("ne", "c_not")
    a.i("ldrb r1, [r2]", ag.ldrb_imm(1, 2, F.DESC_BTYPE_OFF))
    a.i(f"cmp r1, {G.hx(NAM_BTYPE)}", ag.cmpi(1, NAM_BTYPE))
    a.b("ne", "no")                                     # R2
    a.i("movs r2, #1", ag.movs(2, 1))                   # r2 = the new block is NAM
    a.b("al", "grey" if grey else "count")
    a.label("c_not")
    a.i("movs r2, #0", ag.movs(2, 0))
    a.label("count")                                    # r4 = NAM records in use on this DSP
    a.lit(3, "kac4")
    a.i("ldrb r1, [r6, r3]", ag.ldrb_reg(1, 6, 3))      # the struct's count of normal records
    a.i("cmp r1, #0", ag.cmpi(1, 0))
    a.b("eq", "pass")
    a.i(f"cmp r1, {G.hx(F.N_FX)}", ag.cmpi(1, F.N_FX))
    a.b("hi", "pass")
    a.i("movs r4, #0", ag.movs(4, 0))
    a.lit(0, "kaf0")
    a.i("adds r0, r6, r0", ag.adds3(0, 6, 0))
    for tag in ("s1", "s2"):
        if tag == "s2":
            a.lit(0, "k8c54")                           # the 3 big records
            a.i("adds r0, r6, r0", ag.adds3(0, 6, 0))
            a.i("movs r1, #3", ag.movs(1, 3))
        a.label(tag)
        a.i("ldr r3, [r0, #0x24]", ag.ldr_imm(3, 0, 0x24))
        a.i("lsls r3, r3, #0x1f", ag.lsls(3, 3, 31))
        a.b("pl", f"{tag}_n")                           # not in use
        a.i(f"ldr r3, [r0, {G.hx(REC_SYM_OFF)}]", ag.ldr_imm(3, 0, REC_SYM_OFF))
        a.i("cmp r3, r7", ag.cmpr(3, 7))
        a.b("ne", f"{tag}_n")
        a.i("adds r4, #1", ag.addsi(4, 1))
        a.label(f"{tag}_n")
        a.lit(3, "k9f4")
        a.i("adds r0, r0, r3", ag.adds3(0, 0, 3))
        a.i("subs r1, #1", ag.subsi(1, 1))
        a.b("ne", tag)
    a.i("subs r4, r4, r5", 0x1A00 | 5 << 6 | 4 << 3 | 4)   # less the replaced one
    a.b("pl", "n_ok")
    a.i("movs r4, #0", ag.movs(4, 0))
    a.label("n_ok")
    a.i("adds r4, r4, r2", ag.adds3(4, 4, 2))           # plus the new one: r4 = NAM blocks after the change
    a.i("cmp r4, #0", ag.cmpi(4, 0))
    a.b("eq", "pass")                                   # no NAM block involved
    a.i("cmp r2, #0", ag.cmpi(2, 0))
    a.b("eq", "sur")
    a.i("cmp r4, #1", ag.cmpi(4, 1))
    a.b("hi", "no")                                     # R1
    a.label("sur")
    a.i("ldr r0, [sp]", ag.ldr_sp(0, 0))
    a.i("cmp r0, #1", ag.cmpi(0, 1))
    a.b("ne", "pass")
    a.i("ldr r1, [sp, #4]", ag.ldr_sp(1, 4))            # R3: the saved r1 (the total) + SUR
    a.lit(3, "sur_k")
    a.i("adds r1, r1, r3", ag.adds3(1, 1, 3))
    a.i("str r1, [sp, #4]", 0x9000 | 1 << 8 | 1)
    a.b("al", "pass")
    if grey:                                            # ---- rule G (PRE_DOC_G): r0 = the DSP index, r4 = PRE's lr
        a.label("grey")                                 # (the caller), r6 = the DSP struct, r7 = the NAM symbol
        a.lit(3, "avail_ret")
        a.i("cmp r4, r3", ag.cmpr(4, 3))
        a.b("eq", "g_live")                             # the browser's availability pass
        a.i(*sp_ld(1, FRAME + MV_RET))                  # the move check: its caller
        a.lit(3, "c1_ret")
        a.i("cmp r1, r3", ag.cmpr(1, 3))
        a.b("ne", "count")                              # C2 (load, paste, move, an add's commit): no rule G / S
        a.label("g_live")
        a.lit(3, "k_spill")                             # rule S: Preset Spillover on -> refused, either DSP
        a.i("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
        a.i("cmp r3, #0", ag.cmpi(3, 0))
        a.b("ne", "g_no")
        a.i("cmp r0, #0", ag.cmpi(0, 0))
        a.b("ne", "count")                              # DSP 1: no rule G
        a.label("g_scan")
        a.lit(3, "kb424")
        a.i("adds r4, r6, r3", ag.adds3(4, 6, 3))       # r4 = DSP 1's struct (DSP 0's + 0xb424)
        a.lit(3, "kac4")
        a.i("ldrb r1, [r4, r3]", ag.ldrb_reg(1, 4, 3))
        a.i("cmp r1, #0", ag.cmpi(1, 0))
        a.b("eq", "count")                              # a record count PRE does not know: no rule G
        a.i(f"cmp r1, {G.hx(F.N_FX)}", ag.cmpi(1, F.N_FX))
        a.b("hi", "count")
        a.lit(0, "kaf0")
        a.i("adds r0, r4, r0", ag.adds3(0, 4, 0))
        for tag in ("g1", "g2"):
            if tag == "g2":
                a.lit(0, "k8c54")                       # the 3 big records
                a.i("adds r0, r4, r0", ag.adds3(0, 4, 0))
                a.i("movs r1, #3", ag.movs(1, 3))
            a.label(tag)
            a.i("ldr r3, [r0, #0x24]", ag.ldr_imm(3, 0, 0x24))
            a.i("lsls r3, r3, #0x1f", ag.lsls(3, 3, 31))
            a.b("pl", f"{tag}_n")                       # not in use
            a.i("ldrb.w r3, [r0, #0x28]", 0xF890, 0x3028)
            a.i("cmp r3, #0", ag.cmpi(3, 0))
            a.b("eq", f"{tag}_n")                       # no block type: not a block (as HOOK's counter)
            a.i("cmp r3, #0x21", ag.cmpi(3, 0x21))
            a.b("hi", f"{tag}_n")
            a.i(f"ldr r3, [r0, {G.hx(REC_SYM_OFF)}]", ag.ldr_imm(3, 0, REC_SYM_OFF))
            a.i("cmp r3, r7", ag.cmpr(3, 7))
            a.b("ne", "g_no")                           # a block that is not NAM on DSP 1: refused
            a.label(f"{tag}_n")
            a.lit(3, "k9f4")
            a.i("adds r0, r0, r3", ag.adds3(0, 0, 3))
            a.i("subs r1, #1", ag.subsi(1, 1))
            a.b("ne", tag)
        a.b("al", "count")
        a.label("g_no")
        a.b("al", "no")
    if sum(a.size(it, 0) for it in a.items) % 4:        # (the pool word aligned by an instruction, for check())
        a.i("nop", 0xBF00)
    a.align4()
    a.label("pool")
    for name, v in (("avail_ret", ag.AVAIL_RET), ("move_ret", ag.MOVE_RET), ("c1_ret", ag.C1_RET),
                    ("c2_ret", ag.C2_RET), ("kb424", ag.DSP_STRUCT), ("kaf0", REC0_OFF), ("k8c54", BIG0_OFF),
                    ("k9f4", F.REC_SIZE), ("kac4", F.N_FX_OFF), ("sym", full_symbol), ("sur_k", SUR),
                    ("hook", hook | 1), *((("k_spill", SPILL),) if grey else ())):
        a.word(name, v)
    return a


PRE_DOC_FN6A = """\
FN6a PRE (fullnam_cost.build_fn6a; stage_full.py NAM_FN6A=1). Replaces PRE (with or without rule G) in an FN6a image (same place in
the cave, same callers, same pass-to-HOOK / refuse exits; fullnam_lock's PRE2 still fronts it). Three NAM kinds, each
model known by its symbol (Entry 4 words[2], read from the image by name, never assumed):
  F = NAM A2 Full (preset id 383, the path 1 endpoint), E = the engine (517, path 2, added by the route block / H1),
  L = the Lite kind, the blocks that run in the Lite kernel's slots: NAM A2 Lite (380, symbol of HD2_AmpNAMLite) and,
      when the image has them (build_fn6a's layer_symbols / pedal_symbol), NAM Lite 16 (516), NAM Lite 14 (572) and
      NAM Pedal (768). "Left to stock's budget": no FULLNAM rule refuses one on C2.
  X = the L blocks not allowed beside a Full: NAM Pedal, and NAM Lite 16 / Lite 14 unless layers_beside_full
      (PRE_LAYERS_BESIDE_FULL). A2 Lite is never an X.
Counts are per kind and "would hold": the records in use on the DSP (bit 0 of +0x24) with that kind's symbols, less
the replaced block (C1: the record in its caller's [sp + 0x14]; availability pass: the descriptor at sp + 0x60), plus
the new block; "other" = a record in use with a browser block type 1..0x21 and none of the F / E / L symbols.
On every caller (parity with PRE: only crafted presets reach these with F / E):
  R2  F or E whose block type is not 0x11: refused.
  R1  F or E: refused when the DSP would hold more than one F + E.
  R3  DSP 1 would hold an F (crafted only: Full on path 2): 7,400 added to the total before HOOK (PRE's price
      of a Full kernel on DSP 1). The engine is priced by Table 1 (7,500) alone: no surcharge.
On the availability pass and C1 only (C2: preset load, move, paste commit, never refused by these):
  S   F or E while Preset Spillover is on: refused (either DSP).
  F on DSP 1: refused (Full belongs on path 1; path 2's NAM is the route's engine).
  F on DSP 0: refused when DSP 0 would hold more than LITES_WITH_FULL Lites (FN6a: 0; FN6b: 1), or DSP 1 holds any block
      that is not E (rule G, an engine exemption: our engine never greys Full; a Lite on path 2 does), or DSP 0 holds
      an X (records in use, also when F replaces that X: delete it first). With x_replace (pre_x_replace():
      NAM_FULL_NOTE=1) the one F replaces is left out: C1's replaced record, the availability pass's replaced
      descriptor when it is an X, so a Pedal -> Full in place passes and any other X still refuses.
  E: refused, except C1 on DSP 1 while the OWN word is not 0 (the route block's insert and fullnam_lock's H1 set it
      around their setBlockModel call). The availability pass never offers it (its item is not listed: stage_full.hide_engine).
  L on DSP 0: refused when DSP 0 would hold an F and more than LITES_WITH_FULL Lites (FN6b: one Lite beside Full on
      path 1, before or after it, either lane; a second Lite is greyed; Full is greyed beside two Lites), and when
      DSP 0 would hold an F and the new block is an X. Without an F any mix of L is left to stock's budget.
  L on DSP 1: refused when DSP 1 would hold an E, or DSP 0 holds an F.
  S2-L: L on DSP 0 while DSP 0 would hold an F: refused when its browser item's type is not 0x11 (the plain Amp list's
      Lite only; its Amp+Cab items 0x12 / 0x21 are greyed beside Full).
  S2-F: F on DSP 0: refused while DSP 0 holds an L in an amp + cab record (type 0x12 / 0x21), also when F replaces that
      L (delete it first).
On C1 only (the availability pass greys these by HOOK's own count; C2 never refused):
  S1  a replace in place (C1 with a replaced record; HOOK takes the counts there as unchanged) on a DSP that would hold
      an F or an L: refused when the new block is an amp type (0x10 / 0x11 / 0x12 / 0x21, HOOK's big-slot set), the
      replaced one is not, and the DSP already holds MAX_BIG (2) or more amp-type blocks (records in use), so the
      replace would add a third. A replace that adds no amp-type block (a non-amp new block, or an amp for an amp)
      passes, also on a DSP a preset load left over the limit. Stock-only replaces stay as they are.
A DSP whose record count is not 1..13 is unknown: on the target DSP PRE passes to HOOK; on the other
DSP its rows are skipped (as in rule G). Everything else (caller, struct, descriptor checks) is PRE's.
OWN: a word at the end of PRE (RAM, 0 at boot); written only by the route block / fullnam_lock under dsp_model_lock.
"""
# FN6b (1.4 / E1): NAM_FN6B=1 in the environment AT IMPORT -> LITES_WITH_FULL = 1,
# PRE's only change (the two Lite-count compares' immediates; size, layout and every other byte as FN6a's). It is the
# default of build_fn6a / check_fn6a, which stage_full, fn_arm_checks.fn6a_arm_checks, fullnam_route.apply_e0_fn6a and
# fullnam_lock rebuild PRE with: every process that builds or checks an FN6b image needs NAM_FN6B=1 before importing
# this module (stage_full asserts its value). Unset: FN6a's 0, byte for byte.
FN6B = os.environ.get("NAM_FN6B") == "1"
LITES_WITH_FULL = 1 if FN6B else 0           # FN6a (phase 1): no Lite beside Full on DSP 0; FN6b: one
# Rules S1 and S2 (PRE_DOC_FN6A): the default of build_fn6a / check_fn6a, set at import, so every PRE rebuild agrees
# (stage_full, fn_arm_checks, fullnam_route.fn6a_place, which sizes PRE by it, and fullnam_lock): with them PRE is 200 B
# longer and every module placed after it in the tables' hole follows. False: PRE as before them, byte for byte.
PRE_S1S2 = True
# The Lite kind beside a Full (PRE_DOC_FN6A's X): the default of build_fn6a / check_fn6a's layers_beside_full. True: one
# NAM Lite 16 / Lite 14 may stand beside the Full on DSP 0 in A2 Lite's place (the Lite kernel beside the Full there,
# F0L 13 / 14, has the layer code: build_floor2.FN_F0L_FLAGS); False: PRE refuses them there as it refuses NAM Pedal.
# NAM Pedal is refused beside a Full either way. It only matters to a PRE built with the layer blocks' symbols (12 B
# shorter with True: no layer block is an X). The builders pass it through pre_kind(), which reads it when called.
PRE_LAYERS_BESIDE_FULL = True


# build_floor2 sets this from NAM_FULL_NOTE=1 (and removes it otherwise) before any stage: the stages' cleaned
# environments drop NAM_* but keep it, so every PRE rebuild and check of one build agrees
X_REPLACE_ENV = "FULLNAM_PRE_XREP"


def pre_x_replace():
    """Pedal -> Full in place (PRE_DOC_FN6A's row F, x_replace): the X the Full replaces is not counted (XREP: PRE
    40 B longer with an X, everything placed after it in the tables' hole 40 B on). On with NAM_FULL_NOTE=1 (the
    NAM_VIOLET builds' switch; X_REPLACE_ENV in a build's stages), read by pre_kind() when called; off, PRE byte for
    byte as before."""
    return os.environ.get(X_REPLACE_ENV) == "1" or os.environ.get("NAM_FULL_NOTE") == "1"
# The Lite kind's other models: preset id -> internal name (stage_model's NAM_MODELS). A builder reads their symbols
# from the image by name, as fn1_arm_facts.fn6a_symbols reads A2 Lite's. PRE prices none of them (Table 1 does).
LITE_KIND_LAYERS = {516: "HD2_AmpNAMLite16", 572: "HD2_AmpNAMLite14"}
LITE_KIND_PEDAL = {768: "HD2_AmpNAMPedal"}
AMP_TYPES = (0x10, 0x11, 0x12, 0x21)          # HOOK's big-slot block types (arm_guards' MAX_BIG set)
CAB_TYPES = (0x12, 0x21)                      # amp + cab (legacy cab / cab)


def lite_kind(layer_symbols=(), pedal_symbol=None, layers_beside_full=PRE_LAYERS_BESIDE_FULL):
    """The Lite kind's symbols beyond A2 Lite's as PRE's pool words -> ([(pool name, symbol)], [the X ones' pool
    names]) (PRE_DOC_FN6A's L and X)."""
    pedal = pedal_symbol is not None
    more = [(f"k_ly{i}", s) for i, s in enumerate(layer_symbols)] + ([("k_ped", pedal_symbol)] if pedal else [])
    xs = ([] if layers_beside_full else [n for n, _ in more if n != "k_ped"]) + (["k_ped"] if pedal else [])
    return more, xs


def pre_kind(syms):
    """An image's symbols by name (fn1_arm_facts.fn6a_symbols: {lite, full, engine}, with fn1_arm_facts.FN_ALL_BLOCKS
    also {pedal, l16, l14}) -> build_fn6a's and check_fn6a's keyword arguments for the rest of the Lite kind:
    layer_symbols, pedal_symbol and layers_beside_full (PRE_LAYERS_BESIDE_FULL, read now). Every PRE rebuild and check
    of one image (stage_full, fn_arm_checks, fullnam_route, fullnam_lock) passes these, so they agree. The three
    symbols only: the defaults, PRE byte for byte as without the Lite kind's other blocks."""
    return dict(layer_symbols=tuple(syms[k] for k in ("l16", "l14") if k in syms), pedal_symbol=syms.get("pedal"),
                layers_beside_full=PRE_LAYERS_BESIDE_FULL, x_replace=pre_x_replace())


def build_fn6a(base, hook, full_symbol, engine_symbol, lite_symbol, lites_with_full=LITES_WITH_FULL, s1s2=PRE_S1S2,
               *, layer_symbols=(), pedal_symbol=None, layers_beside_full=PRE_LAYERS_BESIDE_FULL, x_replace=False):
    """FN6a's PRE at `base` (PRE_DOC_FN6A), jumping on to `hook`. Full's, the engine's and A2 Lite's symbols come from
    the image (by name: fn1_arm_facts.fn6a_symbols); every symbol given must differ. s1s2: rules S1 and S2.
    layer_symbols (NAM Lite 16 / Lite 14's) and pedal_symbol (NAM Pedal's), from the image by name (LITE_KIND_LAYERS /
    LITE_KIND_PEDAL): the rest of the Lite kind, with layers_beside_full (PRE_LAYERS_BESIDE_FULL) choosing whether the
    layer blocks are X. Neither given: PRE byte for byte as without them. Every PRE rebuild and check_fn6a of one image
    passes the same values: pre_kind(the image's symbols by name), which reads the switch when called (this
    function's own default is bound at import). -> fullnam_lock.LockAsm (labels: pre, own, pool, ...)."""
    import fullnam_lock as LK                   # (its assembler; fullnam_lock imports this module at its top)
    more, xs = lite_kind(layer_symbols, pedal_symbol, layers_beside_full)
    syms = (full_symbol, engine_symbol, lite_symbol) + tuple(s for _, s in more)
    assert base % 4 == 0 and hook % 2 == 0 and all(0 < s < 1 << 32 for s in syms) and len(set(syms)) == len(syms), syms
    assert 0 <= lites_with_full < 3
    a = LK.LockAsm(base)
    t = a.t
    a.label("pre")
    t("push {r0, r1, r2, r3, r4, r5, r6, r7, lr}")
    t("mov r4, lr")
    a.lit(7, "avail_ret")
    t("cmp r4, r7")
    a.b("eq", "avail")
    a.lit(7, "move_ret")
    t("cmp r4, r7")
    a.b("ne", "pass")
    # ---- the move / paste / add check: r6 = the DSP struct
    t(f"ldr r0, [sp, {G.hx(FRAME + MV_RET)}]")
    a.lit(7, "c1_ret")
    t("cmp r0, r7")
    a.b("eq", "m_c1")
    a.lit(7, "c2_ret")
    t("cmp r0, r7")
    a.b("ne", "pass")
    t(f"ldr r2, [sp, {G.hx(FRAME + MV_R6)}]")          # r2 = the descriptor (0x28125c80's r6)
    t("movs r3, #0")                                   # nothing replaced
    t("movs r4, #0")                                   # r4 = 0: C2
    a.b("al", "m_chk")
    a.label("m_c1")
    t(f"ldr r2, [sp, {G.hx(FRAME + MV_R8)}]")          # r2 = the descriptor (0x28125a2c's r8)
    t(f"ldr r3, [sp, {G.hx(FRAME + MV_C1_REC)}]")      # r3 = the replaced record or 0 (its [sp + 0x14])
    t("movs r4, #2")                                   # r4 = 2: C1
    a.label("m_chk")
    t("cmp r6, #0")
    a.b("eq", "pass")
    t("cmp r2, #0")
    a.b("eq", "pass")
    a.lit(7, "kb424")
    t("adds r7, r6, r7")                               # r7 = the struct's end
    t("cmp r2, r6")
    a.b("lo", "m_out")
    t("cmp r2, r7")
    a.b("lo", "pass")                                  # the descriptor inside the target struct: HOOK's test
    a.label("m_out")
    t("movs r5, #0")                                   # r5 = the replaced block's kind unit (none)
    t("cmp r3, #0")
    a.b("eq", "have")
    t("cmp r3, r7")
    a.b("hs", "pass")                                  # a record pointer outside the struct's records
    a.lit(0, "kaf0")
    t("adds r0, r6, r0")
    t("cmp r3, r0")
    a.b("lo", "pass")
    t(f"ldr r3, [r3, {G.hx(REC_SYM_OFF)}]")
    a.bt("kind")
    t("mov r5, r3")
    a.b("al", "have")
    # ---- the exits
    a.label("pass")
    t("pop.w {r0, r1, r2, r3, r4, r5, r6, r7, lr}")
    a.ldrpc("hook")
    a.label("no")
    t("pop.w {r0, r1, r2, r3, r4, r5, r6, r7, lr}")
    t("movs r0, #0")
    t("bx lr")
    # ---- the browser's availability pass: fp = the DSP struct
    a.label("avail")
    t("movs r4, #1")                                   # r4 = 1: the availability pass
    t("mov r6, fp")
    t("cmp r6, #0")
    a.b("eq", "pass")
    t(f"ldr r2, [sp, {G.hx(FRAME + AV_ITEM)}]")        # r2 = the browser item (a descriptor)
    t("cmp r2, #0")
    a.b("eq", "pass")
    t(f"add r3, sp, {G.hx(FRAME + AV_REPL)}")
    t("movs r5, #0")
    t("ldrb r0, [r3]")                                 # the replaced block's type: 0 = an empty position
    t("cmp r0, #0")
    a.b("eq", "have")
    t("ldr r3, [r3, #4]")
    a.bt("kind")
    t("mov r5, r3")
    # ---- r2 = the new block's descriptor, r4 = the caller (0 C2, 1 availability, 2 C1), r5 = the replaced block's
    # kind unit, r6 = the DSP struct
    a.label("have")
    t("ldr r0, [sp]")                                  # the DSP index as the caller passed it
    t("ldrb r3, [r6]")
    t("cmp r0, r3")
    a.b("ne", "pass")
    t("cmp r0, #1")
    a.b("hi", "pass")
    t(f"ldr r3, [r2, #{F.FULL_SYMBOL_OFF}]")
    a.bt("kind")                                       # r3 = the new block's kind unit
    t("cmp r3, #1")
    a.b("eq", "r2_chk")
    t("lsrs r1, r3, #8")
    t("cmp r1, #1")
    a.b("ne", "r2_ok")
    a.label("r2_chk")                                  # R2: F / E need the plain amp type
    t("ldrb r1, [r2]")
    t(f"cmp r1, {G.hx(NAM_BTYPE)}")
    a.b("ne", "no")
    t("cmp r4, #0")
    a.b("eq", "r2_ok")
    a.lit(1, "k_spill")                                # S: F / E offered or checked (not C2) under Spillover
    t("ldrb r1, [r1]")
    t("cmp r1, #0")
    a.b("ne", "no")
    a.b("al", "r2_ok")
    a.label("p2")                                     # (the exits again, in reach of the rows' branches)
    a.b("al", "pass")
    a.label("n2")
    a.b("al", "no")
    a.label("r2_ok")
    t("mov r2, r3")                                    # r2 = the new block's kind unit
    t("mov r0, r6")
    a.bt("cnt")                                        # r1 = this DSP's counts
    t("adds r0, r1, #1")
    a.b("eq", "p2")                                  # a record count PRE does not know: HOOK alone
    t("lsls r3, r5, #8")
    t("subs r3, r3, r5")                               # r3 = 0xff x the replaced block's unit
    t("ands r3, r1")
    a.b("eq", "w_add")                                 # (none of its kind counted: nothing to take away)
    t("subs r1, r1, r5")
    a.label("w_add")
    t("adds r7, r1, r2")                               # r7 = what this DSP would hold
    # R1 (every caller): F / E, more than one F + E on this DSP
    t("lsls r0, r2, #0x10")
    a.b("eq", "r3_chk")
    t("uxtb r0, r7")
    t("lsrs r1, r7, #8")
    t("uxtb r1, r1")
    t("adds r0, r0, r1")
    t("cmp r0, #1")
    a.b("hi", "n2")
    # R3 (every caller): DSP 1 would hold an F -> the total + SUR
    a.label("r3_chk")
    t("ldr r0, [sp]")
    t("cmp r0, #1")
    a.b("ne", "rows")
    t("uxtb r1, r7")
    t("cmp r1, #0")
    a.b("eq", "rows")
    t("ldr r1, [sp, #4]")
    a.lit(3, "sur_k")
    t("adds r1, r1, r3")
    t("str r1, [sp, #4]")
    # ---- the gating rows: the availability pass and C1 only
    a.label("rows")
    t("cmp r4, #0")
    a.b("eq", "p2")                                  # C2: never refused by the rows
    if s1s2:
        t("cmp r4, #2")                              # S1: C1 only (the availability pass greys these by HOOK's count)
        a.b("ne", "rows1")
        a.bt("s1")
        t("cmp r0, #0")
        a.b("ne", "n2")
        a.label("rows1")
    t("cmp r2, #1")
    a.b("eq", "row_f")
    t("lsrs r0, r2, #8")
    t("cmp r0, #1")
    a.b("eq", "row_e")
    t("lsrs r0, r2, #0x10")
    t("cmp r0, #1")
    a.b("eq", "row_l")
    a.b("al", "p2")
    a.label("row_e")                                   # E: only our own add (C1 on DSP 1, OWN set)
    t("cmp r4, #2")
    a.b("ne", "n2")
    t("ldr r0, [sp]")
    t("cmp r0, #1")
    a.b("ne", "n2")
    a.lit(0, "k_own")
    t("ldr r0, [r0]")
    t("cmp r0, #0")
    a.b("eq", "n2")
    a.b("al", "p2")
    a.label("row_f")                                   # F: DSP 0 only; Lites beside it; DSP 1 only the engine
    t("ldr r0, [sp]")
    t("cmp r0, #0")
    a.b("ne", "n2")
    t("lsrs r0, r7, #0x10")
    t("uxtb r0, r0")
    t(f"cmp r0, #{lites_with_full}")
    a.b("hi", "n2")
    if xs and x_replace:                               # no Full while DSP 0 holds an X, the one it replaces left out
        a.bt("xscan")                                  # r1 = DSP 0's records in use holding an X
        a.bt("xrep")                                   # r3 = 1 when the block the Full replaces is one of them
        t("cmp r1, r3")
        a.b("hi", "n2")                                # an X beside the Full after the change
    elif xs:                                           # no Full while DSP 0 holds an X (x_replace off)
        a.bt("xscan")
        t("cmp r1, #0")
        a.b("ne", "n2")
    if s1s2:                                           # S2-F: no Full while DSP 0 holds a Lite in an amp + cab record
        a.bt("scan")
        t("lsrs r0, r1, #8")
        a.b("ne", "n2")
    a.bt("other")                                      # r1 = DSP 1's counts
    t("adds r0, r1, #1")
    a.b("eq", "p2")                                  # (unknown: no rule G)
    t("uxtb r0, r1")
    t("lsrs r1, r1, #0x10")
    t("orrs r0, r1")
    a.b("ne", "n2")                                    # an F, a Lite or another block on DSP 1 (rule G)
    a.b("al", "p2")
    a.label("row_l")                                   # L
    t("ldr r0, [sp]")
    t("cmp r0, #0")
    a.b("ne", "row_l1")
    t("uxtb r0, r7")
    t("cmp r0, #0")
    a.b("eq", "p2")                                  # no Full on DSP 0: stock's budget alone
    if s1s2 or xs:
        t(f"ldr r0, [sp, {G.hx(FRAME + MV_R8)}]")      # C1: the descriptor
        t("cmp r4, #2")
        a.b("eq", "l_ty")
        t(f"ldr r0, [sp, {G.hx(FRAME + AV_ITEM)}]")    # the availability pass: the browser item
        a.label("l_ty")
    if xs:                                             # X: not beside a Full
        t(f"ldr r3, [r0, #{F.FULL_SYMBOL_OFF}]")
        a.bt("xsym")
        t("cmp r3, #0")
        a.b("ne", "n2")
    if s1s2:                                           # S2-L: a Lite beside Full only from the plain Amp list
        t("ldrb r0, [r0]")
        t(f"cmp r0, {G.hx(NAM_BTYPE)}")
        a.b("ne", "n2")
    t("lsrs r0, r7, #0x10")
    t("uxtb r0, r0")
    t(f"cmp r0, #{lites_with_full}")
    a.b("hi", "n2")
    a.b("al", "p2")
    a.label("row_l1")                                  # L on DSP 1: no engine there, no Full on DSP 0
    t("lsrs r0, r7, #8")
    t("uxtb r0, r0")
    t("cmp r0, #0")
    a.b("ne", "n2")
    a.bt("other")                                      # r1 = DSP 0's counts
    t("adds r0, r1, #1")
    a.b("eq", "p2")
    t("uxtb r0, r1")
    t("cmp r0, #0")
    a.b("ne", "n2")
    a.b("al", "p2")
    # ---- OTHER -> r1 = the other DSP's counts (CNT); its struct = ours +- 0xb424 (the DSP index in [sp] of PRE's
    # frame: a leaf call, sp unchanged)
    a.label("other")
    a.lit(0, "kb424")
    t("ldr r3, [sp]")
    t("cmp r3, #0")
    a.b("eq", "o_up")
    t("subs r0, r6, r0")
    a.b("al", "cnt")
    a.label("o_up")
    t("adds r0, r6, r0")
    # ---- CNT: r0 = a DSP struct -> r1 = F | E << 8 | L << 16 | other blocks << 24 in use, or -1 when its record
    # count is not 1..13; r0, r3 clobbered, r2 and r4..r7 kept
    a.label("cnt")
    t("push {r2, r4, r5, lr}")
    a.lit(3, "kac4")
    a.i("ldrb r4, [r0, r3]", ag.ldrb_reg(4, 0, 3))      # the struct's count of normal records
    t("movs r1, #0")
    t("mvns r1, r1")
    t("cmp r4, #0")
    a.b("eq", "c_ret")
    t(f"cmp r4, {G.hx(F.N_FX)}")
    a.b("hi", "c_ret")
    t("movs r1, #0")
    t("mov r2, r0")
    a.lit(3, "kaf0")
    t("adds r5, r2, r3")
    a.bt("c_run")                                      # the normal records
    a.lit(3, "k8c54")
    t("adds r5, r2, r3")
    t("movs r4, #3")
    a.bt("c_run")                                      # the 3 big records
    a.label("c_ret")
    t("pop {r2, r4, r5, pc}")
    # C_RUN: r5 = the first record, r4 = how many (> 0): each record in use adds its kind's unit to r1
    a.label("c_run")
    t("push {lr}")
    a.label("cr_loop")
    t("ldr r3, [r5, #0x24]")
    t("lsls r3, r3, #0x1f")
    a.b("pl", "cr_next")                               # not in use
    t(f"ldr r3, [r5, {G.hx(REC_SYM_OFF)}]")
    a.bt("kind")
    t("cmp r3, #0")
    a.b("ne", "cr_add")
    t("ldrb.w r3, [r5, #0x28]")                        # not NAM: another block when its type is 1..0x21 (HOOK's test)
    t("cmp r3, #0")
    a.b("eq", "cr_next")
    t("cmp r3, #0x21")
    a.b("hi", "cr_next")
    t("movs r3, #1")
    t("lsls r3, r3, #0x18")
    a.label("cr_add")
    t("adds r1, r1, r3")
    a.label("cr_next")
    a.lit(3, "k9f4")
    t("adds r5, r5, r3")
    t("subs r4, #1")
    a.b("ne", "cr_loop")
    t("pop {pc}")
    if s1s2:
        # ---- S1 -> r0 = 1 (refuse) when C1 replaces a record on a DSP that would hold an F or an L (r7) with an
        # amp-type block for a block that is not one, and the DSP already holds MAX_BIG or more amp-type blocks; else 0
        a.label("s1")
        t("push {lr}")
        t("movs r0, #0")
        t(f"ldr r3, [sp, {G.hx(FRAME + MV_C1_REC + 4)}]")
        t("cmp r3, #0")
        a.b("eq", "s1_ret")                            # an empty position: HOOK counts it
        a.lit(1, "kff00ff")
        t("ands r1, r7")
        a.b("eq", "s1_ret")                            # no F, no L on this DSP after the change
        t(f"ldr r3, [sp, {G.hx(FRAME + MV_R8 + 4)}]")
        t("ldrb r3, [r3]")
        a.bt("isbig")
        t("cmp r3, #0")
        a.b("eq", "s1_ret")                            # the new block is not an amp type: it adds no big block
        t(f"ldr r3, [sp, {G.hx(FRAME + MV_C1_REC + 4)}]")
        t("ldrb.w r3, [r3, #0x28]")
        a.bt("isbig")
        t("cmp r3, #0")
        a.b("ne", "s1_ret")                            # an amp type replaces one: the count does not grow
        a.bt("scan")
        t("uxtb r1, r1")                               # the DSP's amp-type blocks
        t("movs r0, #0")
        t(f"cmp r1, #{ag.MAX_BIG}")
        a.b("lo", "s1_ret")                            # room for one more
        t("movs r0, #1")
        a.label("s1_ret")
        t("pop {pc}")
        # ---- ISBIG: r3 = a block type -> 1 if an amp type (AMP_TYPES), else 0
        a.label("isbig")
        for ty in AMP_TYPES:
            t(f"cmp r3, {G.hx(ty)}")
            a.b("eq", "ib1")
        t("movs r3, #0")
        t("bx lr")
        a.label("ib1")
        t("movs r3, #1")
        t("bx lr")
        # ---- SCAN: r6 = a DSP struct (its record count 1..13, as CNT found) -> r1 = its records in use of an amp
        # type | those of them holding an L in an amp + cab record (CAB_TYPES) << 8; r0, r3, r5 clobbered
        a.label("scan")
        t("push {r2, r4, lr}")
        t("movs r1, #0")
        a.lit(3, "kac4")
        a.i("ldrb r4, [r6, r3]", ag.ldrb_reg(4, 6, 3))
        a.lit(3, "kaf0")
        t("adds r5, r6, r3")
        a.bt("sc_run")                                 # the normal records
        a.lit(3, "k8c54")
        t("adds r5, r6, r3")
        t("movs r4, #3")
        a.bt("sc_run")                                 # the 3 big records
        t("pop {r2, r4, pc}")
        # SC_RUN: r5 = the first record, r4 = how many (> 0)
        a.label("sc_run")
        t("push {lr}")
        a.label("sc_lp")
        t("ldr r3, [r5, #0x24]")
        t("lsls r3, r3, #0x1f")
        a.b("pl", "sc_nx")                             # not in use
        t("ldrb.w r3, [r5, #0x28]")
        for ty in AMP_TYPES:
            if ty not in CAB_TYPES:
                t(f"cmp r3, {G.hx(ty)}")
                a.b("eq", "sc_big")
        t(f"cmp r3, {G.hx(CAB_TYPES[0])}")
        a.b("eq", "sc_cab")
        t(f"cmp r3, {G.hx(CAB_TYPES[1])}")
        a.b("ne", "sc_nx")
        a.label("sc_cab")
        t(f"ldr r3, [r5, {G.hx(REC_SYM_OFF)}]")
        for name, _ in more:                           # (the Lite kind's other symbols)
            a.lit(2, name)
            t("cmp r3, r2")
            a.b("eq", "sc_l")
        a.lit(2, "k_lite")
        t("cmp r3, r2")
        a.b("ne", "sc_big")
        if more:
            a.label("sc_l")
        t("movs r3, #1")
        t("lsls r3, r3, #8")
        t("adds r1, r1, r3")
        a.label("sc_big")
        t("adds r1, #1")
        a.label("sc_nx")
        a.lit(3, "k9f4")
        t("adds r5, r5, r3")
        t("subs r4, #1")
        a.b("ne", "sc_lp")
        t("pop {pc}")
    if xs:
        # ---- XSCAN: r6 = DSP 0's struct (its record count 1..13, as CNT found) -> r1 = its records in use holding
        # an X; r3, r5 clobbered, r0, r2 and r4 kept
        a.label("xscan")
        t("push {r2, r4, lr}")
        t("movs r1, #0")
        a.lit(3, "kac4")
        a.i("ldrb r4, [r6, r3]", ag.ldrb_reg(4, 6, 3))
        a.lit(3, "kaf0")
        t("adds r5, r6, r3")
        a.bt("xs_run")                                 # the normal records
        a.lit(3, "k8c54")
        t("adds r5, r6, r3")
        t("movs r4, #3")
        a.bt("xs_run")                                 # the 3 big records
        t("pop {r2, r4, pc}")
        # XS_RUN: r5 = the first record, r4 = how many (> 0)
        a.label("xs_run")
        t("push {lr}")
        a.label("xs_lp")
        t("ldr r3, [r5, #0x24]")
        t("lsls r3, r3, #0x1f")
        a.b("pl", "xs_nx")                             # not in use
        t(f"ldr r3, [r5, {G.hx(REC_SYM_OFF)}]")
        a.bt("xsym")
        t("adds r1, r1, r3")
        a.label("xs_nx")
        a.lit(3, "k9f4")
        t("adds r5, r5, r3")
        t("subs r4, #1")
        a.b("ne", "xs_lp")
        t("pop {pc}")
        if x_replace:
            # ---- XREP (row F): r4 = the caller (1 availability, 2 C1) -> r3 = 1 when the block replaced is an X, else 0;
            # r0, r2 clobbered. C1: the replaced record or 0 (in DSP 0's struct, as m_out found); the availability pass:
            # the replaced block's descriptor (type 0: an empty position). PRE's frame is 4 bytes further here (lr)
            a.label("xrep")
            t("push {lr}")
            t("cmp r4, #2")
            a.b("eq", "xr_c1")
            t(f"add r3, sp, {G.hx(FRAME + AV_REPL + 4)}")
            t("ldrb r0, [r3]")
            t("cmp r0, #0")
            a.b("eq", "xr_0")
            t("ldr r3, [r3, #4]")
            a.b("al", "xr_sym")
            a.label("xr_c1")
            t(f"ldr r3, [sp, {G.hx(FRAME + MV_C1_REC + 4)}]")
            t("cmp r3, #0")
            a.b("eq", "xr_ret")                            # (r3 = 0: nothing replaced)
            t(f"ldr r3, [r3, {G.hx(REC_SYM_OFF)}]")
            a.label("xr_sym")
            a.bt("xsym")
            t("pop {pc}")
            a.label("xr_0")
            t("movs r3, #0")
            a.label("xr_ret")
            t("pop {pc}")
        # ---- XSYM: r3 = a symbol -> r3 = 1 if an X's, else 0; r2 clobbered (row L keeps the descriptor in r0)
        a.label("xsym")
        for name in xs:
            a.lit(2, name)
            t("cmp r3, r2")
            a.b("eq", "xs_1")
        t("movs r3, #0")
        t("bx lr")
        a.label("xs_1")
        t("movs r3, #1")
        t("bx lr")
    # ---- KIND: r3 = a symbol -> r3 = its kind's unit: F 1, E 0x100, L 0x10000 (any of the Lite kind), else 0; r0
    # clobbered (never ip: HOOK gets r0..r12 as the caller passed them)
    a.label("kind")
    for lab, name in (("k_f", "k_full"), ("k_e", "k_eng"), ("k_l", "k_lite"), *(("k_l", n) for n, _ in more)):
        a.lit(0, name)
        t("cmp r3, r0")
        a.b("eq", lab)
    t("movs r3, #0")
    t("bx lr")
    a.label("k_f")
    t("movs r3, #1")
    t("bx lr")
    a.label("k_e")
    t("movs r3, #1")
    t("lsls r3, r3, #8")
    t("bx lr")
    a.label("k_l")
    t("movs r3, #1")
    t("lsls r3, r3, #0x10")
    t("bx lr")
    if sum(a.size(it, 0) for it in a.items) % 4:
        t("nop")
    a.align4()
    a.label("pool")
    for name, v in (("avail_ret", ag.AVAIL_RET), ("move_ret", ag.MOVE_RET), ("c1_ret", ag.C1_RET),
                    ("c2_ret", ag.C2_RET), ("kb424", ag.DSP_STRUCT), ("kaf0", REC0_OFF), ("k8c54", BIG0_OFF),
                    ("k9f4", F.REC_SIZE), ("kac4", F.N_FX_OFF), ("k_full", full_symbol), ("k_eng", engine_symbol),
                    ("k_lite", lite_symbol), ("sur_k", SUR), ("k_spill", SPILL), ("hook", hook | 1),
                    *((("kff00ff", 0x00FF00FF),) if s1s2 else ()), *more):
        a.word(name, v)
    a.word("k_own", 0)                                 # (patched below: the address of OWN)
    a.word("own", 0)                                   # run-time: our own engine add is running (0 at boot)
    a.assemble()
    a.items = [("word", "k_own", a.labels["own"]) if it[0] == "word" and it[1] == "k_own" else it for it in a.items]
    return a


def check_fn6a(a, code, lites_with_full=LITES_WITH_FULL, s1s2=PRE_S1S2,
               *, layer_symbols=(), pedal_symbol=None, layers_beside_full=PRE_LAYERS_BESIDE_FULL, x_replace=False):
    """build_fn6a's capstone self-check (fullnam_lock.check: every instruction, the pool's words), and the two
    Lite-count compares (rows F and L on DSP 0: lsrs r0, r7, #0x10; uxtb r0, r0; cmp r0, #N) carry N =
    lites_with_full in the code (FN6b E1). s1s2: rules S1 / S2 are in the code (S1 called once, on C1 only, its
    limit MAX_BIG; S2-L's type test against 0x11; S2-F's test of SCAN's amp + cab Lites; SCAN called by S1 and S2-F,
    ISBIG twice by S1); without them none of their labels is. The Lite kind (layer_symbols, pedal_symbol,
    layers_beside_full as built): KIND and SCAN test exactly its symbols, XSYM exactly the X ones (called by row L and
    XSCAN, XSCAN once by row F); without an X neither label is."""
    import fullnam_lock as LK
    LK.check(a, code)
    ls = LK.listing(a)
    at = [pc for (_, t0), (_, t1), (pc, t2) in zip(ls, ls[1:], ls[2:])
          if t0 == "lsrs r0, r7, #0x10" and t1 == "uxtb r0, r0" and t2.startswith("cmp r0, #")]
    assert len(at) == 2, ("the two Lite-count compares", [hex(x) for x in at])
    for pc in at:
        assert struct.unpack_from("<H", code, pc - a.base)[0] == 0x2800 | lites_with_full, \
            (hex(pc), code[pc - a.base:pc - a.base + 2].hex(), lites_with_full)
    more, xs = lite_kind(layer_symbols, pedal_symbol, layers_beside_full)
    words = {it[1]: it[2] for it in a.items if it[0] == "word"}
    assert {n: v for n, v in words.items() if n.startswith(("k_ly", "k_ped"))} == dict(more), \
        ("the Lite kind's symbols", {n: hex(v) for n, v in words.items()}, more)

    def lits(start, stop):                             # the pool words loaded between two labels
        assert ("label", start) in a.items, ("no label", start)
        k, out = a.items.index(("label", start)), []
        for it in a.items[k + 1:]:
            if it == ("label", stop):
                return out
            if it[0] == "lit":
                out.append(it[2])
        raise AssertionError(("no label", stop))
    lk = ["k_lite"] + [n for n, _ in more]
    assert lits("kind", "k_f") == ["k_full", "k_eng"] + lk, ("KIND", lits("kind", "k_f"))
    lab = a.labels
    xsubs = ("xscan", "xs_run", "xsym", "xrep")
    if xs and not x_replace:
        assert lits("xsym", "xs_1") == xs, ("XSYM: the X set", lits("xsym", "xs_1"), xs)
        assert "xrep" not in lab, "XREP in a PRE built without x_replace"
        calls = {x: [i for i, (_, tx) in enumerate(ls) if tx == f"bl #{lab[x]:#x}"] for x in xsubs[:3]}
        assert [len(calls[x]) for x in xsubs[:3]] == [1, 2, 2], ("the X calls", calls)
        k = calls["xscan"][0]
        assert ls[k + 1][1] == "cmp r1, #0" and ls[k + 2][1].startswith("bne "), ("row F's X test", ls[k:k + 3])
    elif xs:
        assert lits("xsym", "xs_1") == xs, ("XSYM: the X set", lits("xsym", "xs_1"), xs)
        assert "xrep" in lab, "no XREP in a PRE built with x_replace"
        calls = {x: [i for i, (_, tx) in enumerate(ls) if tx == f"bl #{lab[x]:#x}"] for x in xsubs}
        assert [len(calls[x]) for x in xsubs] == [1, 2, 3, 1], ("the X calls", calls)
        k = calls["xscan"][0]
        assert calls["xrep"] == [k + 1] and ls[k + 2][1] == "cmp r1, r3" and ls[k + 3][1].startswith("bhi "), \
            ("row F's X test: the replaced X left out", ls[k:k + 4])
        xr = [tx for pc, tx in ls if lab["xrep"] <= pc < lab["xsym"]]
        assert f"add r3, sp, #{FRAME + AV_REPL + 4:#x}" in xr and f"ldr r3, [sp, #{FRAME + MV_C1_REC + 4:#x}]" in xr \
            and f"ldr r3, [r3, #{REC_SYM_OFF:#x}]" in xr, ("XREP's frame words", xr)
    else:
        assert not set(xsubs) & set(lab), ("X code in a PRE built without an X", set(xsubs) & set(lab))
    if s1s2:
        assert [n for n in lits("sc_cab", "sc_big") if n != "k9f4"] == [n for n, _ in more] + ["k_lite"], \
            ("SCAN's Lite kind", lits("sc_cab", "sc_big"))
    subs = ("s1", "isbig", "scan", "sc_run")
    if not s1s2:
        assert not set(subs) & set(a.labels), ("S1 / S2 code in a PRE built without them", set(subs) & set(a.labels))
        return
    assert all(x in a.labels for x in subs), ("S1 / S2: labels missing", [x for x in subs if x not in a.labels])
    lab = a.labels
    calls = {x: [pc for pc, tx in ls if tx == f"bl #{lab[x]:#x}"] for x in subs}
    assert [len(calls[x]) for x in subs] == [1, 2, 2, 2], ("S1 / S2: calls", {x: [hex(p) for p in v] for x, v in calls.items()})
    txt = [tx for _, tx in ls]
    k = txt.index(f"bl #{lab['s1']:#x}")
    assert txt[k - 2] == "cmp r4, #2" and txt[k - 1].startswith("bne ") and txt[k + 1] == "cmp r0, #0", \
        ("S1 is not called on C1 only", txt[k - 2:k + 2])
    s1 = [tx for pc, tx in ls if lab["s1"] <= pc < lab["isbig"]]
    assert [tx for tx in s1 if tx.startswith("cmp r1, #")] == [f"cmp r1, #{ag.MAX_BIG}"], ("S1's limit", s1)
    ty = [i for i, (x, y) in enumerate(zip(txt, txt[1:])) if x == "ldrb r0, [r0]" and y == f"cmp r0, {G.hx(NAM_BTYPE)}"]
    assert len(ty) == 1 and txt[ty[0] + 2].startswith("bne "), ("S2-L's type test", ty)
    f2 = [i for i, x in enumerate(txt) if x == "lsrs r0, r1, #8"]
    assert len(f2) == 1 and txt[f2[0] - 1] == f"bl #{lab['scan']:#x}" and txt[f2[0] + 1].startswith("bne "), \
        ("S2-F's record test", f2)


def check(a, code):
    G.check(a, code)


def tramp_bytes(pre_addr):
    """The 8 bytes at arm_guards.TRAMP (0x28135070): ldr.w pc, [pc]; .word PRE | 1."""
    assert ag.TRAMP % 4 == 0 and pre_addr % 2 == 0
    return struct.pack("<HHI", 0xF8DF, 0xF000, pre_addr | 1)


def main():
    import fullnam_route as FR
    syms, _pids, place, _own = FR.demo_place()
    base, lwf = place["pre"], 1                        # FN's seg0 block, after the guard; --full: one Lite beside Full
    a = build_fn6a(base, ag.CAVE, syms["full"], syms["engine"], syms["lite"], lwf)
    code = a.assemble()
    check_fn6a(a, code, lwf)
    print(f"FN6a PRE at {base:#x}: {len(code)} bytes (code {a.labels['pool'] - base}), symbols Lite / Full / engine "
          f"{syms['lite']:#x} / {syms['full']:#x} / {syms['engine']:#x}, OWN {a.labels['own']:#x}, "
          f"LITES_WITH_FULL {lwf}, SUR {SUR}")
    import fullnam_lock as LK                          # (build_fn6a's assembler and its listing)
    for addr, text in LK.listing(a):
        print(f"{addr:#x}: {text}")
    print(f"word at {ag.TRAMP + 4:#x}: {tramp_bytes(base)[4:].hex()}")


if __name__ == "__main__":
    main()
