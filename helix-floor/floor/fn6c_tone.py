#!/usr/bin/env python3
"""FN6c tone: the Full NAM block's tone stack (ep_tone),
Polarity, the F1 flood ride-out and the POKE removal, as text transforms of the FN6b kernel source (nam_full2_floor's
kernel_src() under FN6B_KERNEL_ENV).

This module is pure: str -> str, no environment reads, no kernel / image module imported at load (nam_full2_floor
imports it). Each transform asserts that its anchor text occurs exactly once and keeps every pinned label (PINS) and
every PM section's size by itself, so each legal switch subset assembles with FN6b's addresses:

  apply_no_poke(k)     NAM_NO_POKE: the reader's dispatch `IF NE JUMP pk_pk` (KCODE 0xE4CEA) -> `IF NE JUMP pk_no`
                       (a poke request passes through, the reader stays; the release kernel has no reader and no
                       dispatch: nam_full_floor.carve_fill); POKE's code or fill (pk_pk .. FN_DMA_ABORT, KCODE2
                       0xE4464, 82 instructions) -> the hole PK_HOLE: 82 NOPs, so FN_DMA_ABORT stays 0xE44B6.
  apply_tone(k)        NAM_TONE (needs NO_POKE): the hole -> ep_tone (tone_text(), 82 instructions at 0xE4464: all of it);
                       and apply_tone_jumps(k): ep_gout's two RTS (after ep_oc and ep_og) -> `JUMP ep_tone` (a tail
                       call: ep_tone's RTS returns to ep_gout's caller; 0 EP0 instructions).
  apply_flood_ride(k)  NAM_FLOOD_RIDE (F1): the hold goes (7 instructions at the call's top, 2 at ep_m1); the flood
                       branch counts E_FLOOD, sets the reason FLOOD and the streak 0 and falls into ep_fw (no
                       ES_WAIT, no silence, E_HOLD never read or written). 14 instructions freed: 14 NOPs (the EP0
                       room) before EP0_MAIN_END.
  apply_polarity(k)    NAM_POLARITY (needs FLOOD_RIDE's room): in ep_knob after the output target `F0 = F0 * F1`:
                       `R1 = DM(15, I0); R1 = PASS R1; IF NE F0 = -F0;` (pid 15 nonzero = Inverted; ep_sm smooths the
                       flip); 3 of the room's NOPs go.
  apply_latch_exit(k)  the latch exit (with FLOOD_RIDE, after Polarity: it needs LX_N = 10 of the room's NOPs): ep_m's
                       latched branch `IF EQ JUMP ep_silent` -> `IF EQ JUMP ep_lx` (the same instruction); ep_lx
                       (lx_text(), in the room, after ep_xf's `JUMP ep_play`: nothing falls into it) keeps a latched
                       call silent until LX_CALLS EP0 calls have passed since the latching under-run (E_CALLS -
                       E_UNDER_AT; neither moves in a latched call but E_CALLS), then sets E_STATE OFF and E_RUN_UNDER 0
                       and leaves that call silent: the next call starts a new session, as after the Model left the link
                       values. A latch therefore lasts LX_CALLS calls (about 2 s), never until power-off. No other
                       label moves; the non-latched calls run the words they ran.
  apply_trip_hold(k)   (DSP 1's KCODE; nam_full2_floor applies it under NAM_AFB) FN_TRIP's `R6 = LATCH_HOLD;` ->
                       `R6 = TRIP_HOLD;` (5,740 = HOLD_CALLS << 2, the same type-17 load): the LATCH_TRIPS-th trip in a
                       row holds for 5,740 calls (about 1.9 s) and then runs a full INIT as a HOLD's end does (without
                       it, LATCH_HOLD = HOLD_CALLS << 20, about 131 h: silent until the next push or a resync). One word;
                       no PC moves.
  apply_trip_cap(k)    (DSP 1's KCODE, after apply_trip_hold, under NAM_AFB) the cap: FN_TRIP's `IF EQ R0 = R0 + 1;`
                       (ST_LATCHED) -> `IF EQ CALL fn_cap;` (the same instruction count), and fn_cap (cap_text(), CAP_N
                       instructions) after FN_HOOK_END, in KCODE's own reserve (KCODE_MAX 1,400): every existing label
                       keeps its PC; KCODE grows from KCODE_N 1,391 to KCODE_N + CAP_N. At a latch fn_cap sets
                       ST_LATCHED and keeps TRIP_HOLD when a link restart came since the last latch, else loads
                       LATCH_HOLD: a second latch with no restart since the first (a fault that recurs on its own) is
                       the long latch, which a Model move or a resync clears (FN_STANDBY). A restart is a link resync
                       (S_LK_NOSYNC: + SYNC_RUN at every push and preset change, as the engine leaves 4 or its frames
                       stop), not a call gap (S_GAPS also counts a block stock skips on a loaded DSP, which must not
                       restart the count). S_LK_NOSYNC at the last latch is kept in state word S_LATCH_SYNC (a new
                       equate on S_PK_CNT's word, 0 at boot: FN6c has no POKE, so nothing else writes it).
  apply_release_decode(k)  the release's EP0 decode (Model = slot, the release only: nam_full2_floor applies it under
                       NAM_AFB when the kernel is the release's, NAM_FN_OVERLAY unset): EP0's first decode `COMP(R15,
                       R14);` (path 1's Model against LINK_PLAY, before `IF EQ JUMP ep_a;`) -> `COMP(R14, R14);` (REL_NEW;
                       the same compute instruction, always EQ): every Model takes ep_a, as Model 4 does. In the release
                       the engine plays on Model 4 for every Model (the lock's MAP) and path 1's Model picks the store
                       slot, so DSP 0's endpoint must play on every Model, not only on the link values 4 / 5 / 7. One
                       word; no PC moves. A Model move therefore no longer clears an EP0 latch in the release (the
                       latch exit, LX_CALLS, does); the debug twin keeps FN6c's decode (4 plays, 7 plays 3 blocks, 5
                       loops, any other Model leaves the link values).
  apply_restart(k)     the release's restarts without a pop (with the release decode and the latch exit): what no Model
                       of the release reaches goes (Models 5 / 7, the kernel's path for other values, a latency poked
                       into E_L: RESTART_FREES instructions), and in its room (RESTART_N): the latency of the last
                       probe is kept in EL_HOME (E_HOLD's word, unused under FLOOD_RIDE), so a restarted engine plays
                       from its first VALID frame, that block faded in (without it the probe drops LAT_PROBE - 1 blocks
                       and the engine's own fade-in is half over at the first one heard); on 2 blocks with C - 2
                       absent in a run's first block, C - 3 is searched, for that run only; and the sound that stops (not
                       VALID, a block missing, a latch) decays from its last sample (E_TAIL, TAIL_MS) instead of ending
                       at once, the next run's first block added over what is left. The calls stopped in between: no tail.

apply(k, no_poke, tone, flood_ride, polarity, latch_exit, release_decode) applies the chosen ones in a fixed order and
asserts the Needs (latch_exit: default = flood_ride, which makes its room; release_decode: off unless asked). apply() also drops the kernel's `.equ FLOOD_HOLD` line
under FLOOD_RIDE (no word: the assembler then refuses any use). All four on (variant (b2)), with the latch exit:
KCODE2 pad 0, EP0 room 1 (room_table()); the release's, with apply_restart: 2.

ep_tone: the Lite's four bands (Bass 100 Hz low shelf, Mid 650 Hz peak,
Treble 2.5 kHz / Presence 5.5 kHz high shelves, +-12 dB, flat at 5.0) on the 16 output samples at B11 (PM), in place,
after the output gain. EQ_TAB words (the Lite's table, 2,020 words: 4 bands x 101 steps x 5 coefficients), the Lite's
step law trunc(k x 100 + 0.5), the Lite's order of operations (transposed direct form II). State: the Full's own
instance on DSP 0, I0 + 32 .. I0 + 68 (TONE_STATE). Registers: R0-R9, I4, I5, I10, I11 (EP0's set); reads I0, B11,
M9 and R11 (= C); R10-R15 kept. Invalid knob words (above 1.0's bits compared unsigned: negative, -0, NaN, inf, > 1)
read as 0.5. A flat band at rest is skipped (bit-exact); a band set flat while ringing filters CD_N more blocks, then
its state is zeroed. A call whose C is not the last call's + 1 (a gap) resets every band.

usage: python fn6c_tone.py            (prints room_table(): the FN6b kernel built in a child, then each variant)
"""
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

EQ_TAB = 0x29B495          # image L's tables block in FN6b's Blob 0 (= the model table's end, FULL_END): EQ_TAB first
EQ_TAB_WORDS = 2020
TONE_PM = 0xE4464          # ep_tone: POKE's place in KCODE2 (PK_PK in FN6b)
FN_DMA_ABORT_PM = 0xE44B6  # pinned (DSP 1's KCODE calls it)
HOLE_N = FN_DMA_ABORT_PM - TONE_PM     # 82: POKE's instructions
TONE_N = 82                # ep_tone's instructions (the hole's 82: no pad)
KCODE2_PAD = HOLE_N - TONE_N           # 0
DISPATCH_PM = 0xE4CEA      # the reader's dispatch word (KCODE)
RIDE_FREES = 14            # F1: instructions the hold's removal frees in EP0
POL_N = 3                  # Polarity's instructions in ep_knob
LX_N = 10                  # the latch exit's instructions (ep_lx) in the EP0 room
LX_CALLS = 6000            # EP0 calls a latch holds (about 2 s at 3,000 calls a second; > LATCH_WINDOW 3,000)
TRIP_HOLD = 5740           # DSP 1: the LATCH_TRIPS-th trip's hold in calls (HOLD_CALLS << 2; nam_full2_floor asserts)
CAP_N = 8                  # DSP 1: fn_cap's instructions (after FN_HOOK_END, in KCODE's reserve)
KCODE_N = 1391             # KCODE's instructions without the cap (SECTIONS' KCODE)
TS = 32                    # the tone state: I0 + TS ..
TS_WORDS = 37              # .. I0 + 68
CD_N = 300                 # blocks a band set flat still filters (its state rings out) before its state := 0
UNITY_BITS, HALF_BITS = 0x3F800000, 0x3F000000
TONE_STATE = dict(IDX=(0, 4), CNT=(4, 8), S1=(8, 12), S2=(12, 16), CALL=(16, 17), COEF=(17, 37))
"""Offsets from I0 + TS (one word per band in IDX..S2): IDX = step + 1 (0: none), CNT = the flat countdown, S1 / S2 the
biquad state, CALL = the last call's C, COEF = 4 x [b0 b1 b2 -a1 -a2]."""
P_BAND0, P_POLARITY = 8, 15                    # pids: Bass, Mid, Treble, Presence = 8..11; Polarity = 15
PINS = ("FN_DMA_ABORT", "PK_TGT", "LK_LOOP", "EP_RX_CB", "EP_REARM", "UNHOOK", "UNHOOK_END", "EP0_ENTRY", "FN_PLAY",
        "FN_GUARD", "FN_EXIT", "FN_PEEK", "FN_PASS", "FN_ROLE", "LK1_PRE", "ISLAND", "EP0_MAIN_END")
SECTIONS = (("KCODE", 0xE4C68, 1391), ("KCODE2", 0xE4464, 117), ("PATCH", 0x925D6, 99), ("LKA", 0x92640, 144),
            ("EP0", 0xE51E0, 825), ("LKB", 0xE551C, 55))
"""FN6b's PM sections (name, PM address, instructions) [verified: the source build's sections are the FN6b kernel's]. Every transform keeps them."""
FN6B_TABLES_BASE = 0x297FDE                    # FN6b's stage build (BLOB0_BASE + Blob 0's length before the kernel)
FN6B_KERNEL_ENV = {"NAM_EP_AUTOLAT": "1", "NAM_EP_FIXB": "1", "NAM_FN6A": "1", "NAM_FN6B": "1"}
"""build_floor2.FN6B_KERNEL_ENV (asserted equal in the tests), for the child that builds the FN6b text."""
NOP = "    NOP;\n"


def _once(text, old, new, what=""):
    n = text.count(old)
    assert n == 1, f"fn6c_tone{': ' + what if what else ''}: anchor found {n} times (expected once): {old[:70]!r}"
    return text.replace(old, new)


def n_instr(text):
    """Instructions in a piece of kernel text: one `;` per instruction outside // comments (labels carry none)."""
    return sum(line.split("//")[0].count(";") for line in text.splitlines())


# ------------------------------------------------------------------ ep_tone
def tone_text(eq_tab=EQ_TAB):
    """ep_tone's text (no .section line): the draft + 1 NOP at the outer loop's end, 82 instructions. eq_tab: EQ_TAB's DM address (the build
    passes fn6b_images' FULL_END and asserts its 2,020 words == nam_lite.eq_table(): check_eq_tab)."""
    t = f"""ep_tone:                                // (FN6c) the Lite's tone stack on the 16 output samples at B11 (PM)
    I4 = I0;
    MODIFY(I4, {TS});                   // I4 = band 0's words (I0 + {TS}: the Full's tone state)
    R1 = DM(16, I4);
    DM(16, I4) = R11;                   // CALL = C
    R0 = R11 - 1;
    COMP(R0, R1);
    IF EQ JUMP ts_go;                   // the call before played too: the state carries on
    R1 = 0;                             // a gap (first call, zeros, standby, an L / F switch): every band at rest,
    I5 = I4;                            // its coefficients read again (IDX 0 matches no step)
    LCNTR = 16, DO ts_r UNTIL LCE;
ts_r: DM(I5, 1) = R1;
ts_go:
    I5 = I4;
    MODIFY(I5, 17);                     // I5 = band 0's coefficients
    I10 = {eq_tab - 5:#x};              // (I10 used as a word) EQ_TAB - 5: + (step + 1) x 5 = the step's five words
    LCNTR = 4, DO ts_k UNTIL LCE;
      R0 = DM({P_BAND0 - TS}, I4);            // the knob (pid 8 + band): above 1.0's bits (negative, NaN, inf, > 1) -> 0.5
      R1 = {UNITY_BITS:#x};
      COMPU(R0, R1);
      R1 = {HALF_BITS:#x};
      IF GT R0 = PASS R1;
      F1 = 100.0;                       // the Lite's step = trunc(k x 100 + 0.5) (0..100 after the guard)
      F0 = F0 * F1;
      F1 = 0.5;
      F0 = F0 + F1;
      R0 = TRUNC F0;
      R0 = R0 + 1;                      // R0 = step + 1
      R1 = DM(0, I4);
      COMP(R0, R1);
      IF EQ JUMP ts_ks;
      DM(0, I4) = R0;                   // a new step: its five words from EQ_TAB (DDR2), as the Lite's n_eqw
      R1 = {CD_N};
      DM(4, I4) = R1;
      R1 = R0 + R0;
      R1 = R1 + R1;
      R1 = R1 + R0;
      R2 = I10;
      R1 = R1 + R2;
      R2 = I4;
      I4 = R1;
      LCNTR = 5, DO ts_c UNTIL LCE;
        R1 = DM(I4, 1);
ts_c:   DM(I5, 1) = R1;
      I4 = R2;
      MODIFY(I5, -5);
ts_ks:
      F2 = DM(I5, 1);                   // b0, b1, b2, -a1, -a2 (I5 then at the next band's)
      F3 = DM(I5, 1);
      F4 = DM(I5, 1);
      F5 = DM(I5, 1);
      F6 = DM(I5, 1);
      F7 = DM(8, I4);                   // s1, s2
      F8 = DM(12, I4);
      R1 = 51;
      R1 = R0 - R1;
      IF NE JUMP ts_f;                  // not flat: filter
      R9 = R7 OR R8;
      IF EQ JUMP ts_nx;                 // flat at rest: an identity, skipped (bit-exact)
      R9 = DM(4, I4);                   // flat, still ringing: CD_N blocks, then the state := 0
      R9 = R9 - 1;
      DM(4, I4) = R9;
      IF GT JUMP ts_f;
      R7 = R7 - R7;
      R8 = R8 - R8;
      JUMP ts_st;
ts_f:
      I11 = B11;
      LCNTR = 16, DO ts_s UNTIL LCE;    // transposed direct form II, the Lite's order of operations
        F0 = PM(0, I11);
        F9 = F0 * F2;                   // b0 x
        F1 = F9 + F7;                   // y = b0 x + s1
        F9 = F0 * F3;                   // b1 x
        F7 = F1 * F5;                   // -a1 y
        F9 = F9 + F7;
        F7 = F9 + F8;                   // s1 = (b1 x - a1 y) + s2
        F9 = F0 * F4;                   // b2 x
        F0 = F1 * F6;                   // -a2 y
        F8 = F9 + F0;                   // s2 = b2 x - a2 y
ts_s:   PM(I11, M9) = F1;
ts_st:
      DM(8, I4) = F7;
      DM(12, I4) = F8;
ts_nx:                                  // (a jump target 2 before the loop's end, not 1: the Lite's fp_t shape)
      MODIFY(I10, 505);
      NOP;
ts_k: MODIFY(I4, 1);
    RTS;
"""
    assert n_instr(t) == TONE_N, n_instr(t)
    return t


def check_eq_tab(words, eq_tab=EQ_TAB):
    """The build's assert: the 2,020 words at EQ_TAB (read from the image's Blob 0) == nam_lite.eq_table()."""
    sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "tools", "sharc")))
    import nam_lite
    eq = nam_lite.eq_table()
    assert len(eq) == EQ_TAB_WORDS and list(words) == list(eq), f"EQ_TAB at {eq_tab:#x} != nam_lite.eq_table()"
    return True


# ------------------------------------------------------------------ the transforms
DISPATCH_OLD = "    IF NE JUMP pk_pk;\n"
DISPATCH_NEW = "    IF NE JUMP pk_no;                   // (FN6c: no POKE) any other request passes through\n"
POKE_HEAD, POKE_TAIL = "pk_pk:\n", "// Both channels off"
HOLE_HEAD = ("// (FN6c, NAM_NO_POKE) POKE removed: the hole up to FN_DMA_ABORT (pinned); NAM_TONE puts ep_tone here\n"
             "PK_HOLE:\n")
HOLE = HOLE_HEAD + NOP * HOLE_N + "\n"
TONE_HEAD = "// (FN6c, NAM_TONE) ep_tone in POKE's place, then NOPs up to FN_DMA_ABORT (pinned)\n"
JUMPS = (("ep_oc: PM(I11, M9) = R0;\n    RTS;\n",
          "ep_oc: PM(I11, M9) = R0;\n    JUMP ep_tone;                       // (FN6c) the tone stack: its RTS returns "
          "to ep_gout's caller\n"),
         ("ep_og: PM(I11, M9) = F0;\n    RTS;\n",
          "ep_og: PM(I11, M9) = F0;\n    JUMP ep_tone;                       // (FN6c) the tone stack, as above\n"))
HOLD_TOP = """    R5 = DM(E_BASE + E_HOLD);           // R5 = a flood's hold before this call (> 0: no link in it)
    R0 = FLOOD_HOLD;
    COMPU(R5, R0);
    IF GT R5 = PASS R0;                 // (never longer than FLOOD_HOLD, whatever the word holds)
    R0 = R5 - 1;
    IF LT R0 = R0 - R0;
    DM(E_BASE + E_HOLD) = R0;
"""
HOLD_M1 = "    R5 = PASS R5;\n    IF GT JUMP ep_silent;               // a flood's hold\n"
FLOOD_OLD = """    R0 = FLOOD_HOLD;
    DM(E_BASE + E_HOLD) = R0;
    R0 = ER_FLOOD;
    DM(E_BASE + E_REASON) = R0;
    R0 = ES_WAIT;
    DM(E_BASE + E_STATE) = R0;
    R0 = 0;
    DM(E_BASE + E_STREAK) = R0;         // (the misses after the hold are waits, not under-runs)
    JUMP ep_silent;
ep_fw:"""
FLOOD_NEW = """    R0 = ER_FLOOD;                      // (FN6c: the ride-out) counted, then this call goes on: the ring holds
    DM(E_BASE + E_REASON) = R0;         // the newest frames, the search takes C - latency as always
    R0 = 0;
    DM(E_BASE + E_STREAK) = R0;         // (a miss right after it is a wait, not an under-run)
ep_fw:"""
POL_OLD = "    F0 = F0 * F1;                       // F0 = the output target\n"
POL_NEW = POL_OLD + ("    R1 = DM(15, I0);                    // (FN6c) Polarity (pid 15): Inverted (nonzero) negates "
                     "the target\n    R1 = PASS R1;\n    IF NE F0 = -F0;\n")
ROOM_HEAD = "// (FN6c) the EP0 room: NOPs, so EP0_MAIN_END, the hook and the unhook stay where FN6b has them\n"
_ROOM_RE = re.compile(re.escape(ROOM_HEAD) + r"((?:    NOP;\n)*)EP0_MAIN_END:\n")


def ep0_room(k):
    """The NOPs before EP0_MAIN_END that the transforms keep (0: none)."""
    m = _ROOM_RE.search(k)
    return len(m.group(1)) // len(NOP) if m else 0


def _room(k, delta):
    m = list(_ROOM_RE.finditer(k))
    assert len(m) <= 1
    n = (len(m[0].group(1)) // len(NOP) if m else 0) + delta
    assert n >= 0, f"fn6c_tone: the EP0 room is {n - delta} NOPs, {-delta} needed (NAM_POLARITY needs NAM_FLOOD_RIDE)"
    new = (ROOM_HEAD + NOP * n if n else "") + "EP0_MAIN_END:\n"
    if m:
        return k[:m[0].start()] + new + k[m[0].end():]
    return _once(k, "EP0_MAIN_END:\n", new, "EP0_MAIN_END")


def apply_no_poke(k):
    """NAM_NO_POKE: the reader's dispatch to pk_no; POKE's 82 instructions -> the 82-NOP hole (PK_HOLE). The release
    kernel's reader run is a fill without the dispatch (nam_full_floor.carve_fill): only the hole then."""
    if DISPATCH_OLD in k:                    # (the debug reader; a missed anchor leaves pk_pk named outside POKE below)
        k = _once(k, DISPATCH_OLD, DISPATCH_NEW, "the reader's POKE dispatch")
    assert k.count(POKE_HEAD) == 1 and k.count(POKE_TAIL) == 1, "fn6c_tone: POKE's text (pk_pk .. FN_DMA_ABORT)"
    a, b = k.index(POKE_HEAD), k.index(POKE_TAIL)
    assert a < b and "\n.section" not in k[a:b], "fn6c_tone: pk_pk .. FN_DMA_ABORT is not one piece of KCODE2"
    assert k.rindex(".section pm", 0, a) == k.index(f".section pm {TONE_PM:#x}"), "fn6c_tone: pk_pk is not KCODE2's"
    assert n_instr(k[a:b]) == HOLE_N, f"fn6c_tone: POKE is {n_instr(k[a:b])} instructions, not {HOLE_N}"
    assert "pk_pk" not in k[:a] + k[b:], "fn6c_tone: pk_pk still named outside POKE"
    return k[:a] + HOLE + k[b:]


LATCHED_OLD = "    IF EQ JUMP ep_silent;               // latched: silent until the Model leaves the link values\n"
LATCHED_NEW = "    IF EQ JUMP ep_lx;                   // latched: ep_lx (silent for LX_CALLS calls, then a new session)\n"
LX_HEAD = "// (FN6c) the latch exit: ep_m's latched branch comes here (ep_xf's JUMP ep_play is before: nothing falls in)\n"
TRIP_OLD = "    R6 = LATCH_HOLD;\n"
TRIP_NEW = f"    R6 = {TRIP_HOLD};                        // (FN6c, NAM_AFB) the LATCH_TRIPS-th: TRIP_HOLD calls, then INIT\n"


def lx_text(calls=LX_CALLS):
    """ep_lx (LX_N instructions; R0, R1): a latched call. E_CALLS - E_UNDER_AT (the latching under-run's E_CALLS:
    latched calls never reach ep_under, so it stays) below `calls`: ep_silent, the latched call as before. Else E_STATE
    = ES_OFF (0) and E_RUN_UNDER = 0, and this call too is silent (ep_silent): the next one is a new session. E_STREAK
    is 0 already (ep_under cleared it before the latch); E_ARM_CNT is left (the hook was installed: a latch needs good
    blocks)."""
    t = f"""ep_lx:                                  // latched: silent for {calls} calls from the latch, then a new session
    R0 = DM(E_BASE + E_CALLS);
    R1 = DM(E_BASE + E_UNDER_AT);       // the latching under-run's E_CALLS (latched calls never reach ep_under)
    R0 = R0 - R1;                       // EP0 calls since the latch (ALUSAT clear: an unsigned wrap)
    R1 = {calls};
    COMPU(R0, R1);
    IF LT JUMP ep_silent;               // still held: the latched call as before (marker 0, zeros)
    R0 = ES_OFF;                        // the hold is over: OFF and the run 0, as the non-link path leaves them;
    DM(E_BASE + E_STATE) = R0;          // this call stays silent, the next one starts a new session
    DM(E_BASE + E_RUN_UNDER) = R0;
    JUMP ep_silent;
"""
    assert n_instr(t) == LX_N, n_instr(t)
    return t


def apply_latch_exit(k, calls=LX_CALLS):
    """The latch exit (needs LX_N of the room's NOPs: FLOOD_RIDE's room): ep_m's latched branch -> ep_lx; ep_lx in the
    room's place, before its remaining NOPs (EP0_MAIN_END stays)."""
    assert "\nep_lx:" not in k, "fn6c_tone: the latch exit is in EP0 already"
    k = _once(k, LATCHED_OLD, LATCHED_NEW, "ep_m's latched branch")
    k = _room(k, -LX_N)
    m = list(_ROOM_RE.finditer(k))
    if m:
        at = m[0].start()
    else:
        assert k.count("EP0_MAIN_END:\n") == 1
        at = k.index("EP0_MAIN_END:\n")
    return k[:at] + LX_HEAD + lx_text(calls) + k[at:]


REL_OLD = """    R14 = LINK_PLAY;                    // R14 = the link mode on the wire
    COMP(R15, R14);
    IF EQ JUMP ep_a;
"""
REL_NEW = """    R14 = LINK_PLAY;                    // R14 = the link mode on the wire
    COMP(R14, R14);                     // (FN6c release, Model = slot) always EQ: every Model plays as Model 4
    IF EQ JUMP ep_a;
"""


def apply_release_decode(k):
    """The release's EP0 decode: EP0's first decode `COMP(R15, R14);` -> `COMP(R14, R14);` (REL_OLD -> REL_NEW, the
    one occurrence in EP0's main text), so every Model takes ep_a. One word, the same instruction class: no PC moves."""
    return _once(k, REL_OLD, REL_NEW, "EP0's first decode (COMP(R15, R14) before IF EQ JUMP ep_a)")


# ------------------------------------------------------------------ the release's restarts without a pop
EL_HOME, E_TAIL = 30, 47   # endpoint words: E_HOLD's place (free under FLOOD_RIDE), and one past the drain's 43..46
TAIL_MS = 3.0              # the last sample's decay when the sound stops
TAIL_A = math.exp(-1.0 / (48.0 * TAIL_MS))
RESTART_FREES, RESTART_N = 39, 38      # instructions the release never reaches; the ones added
RESTART_EDITS = (
    # ---- what the release never reaches: Models 5 and 7, the kernel's path for other values, a poked latency
    ("    R13 = DM(E_BASE + E_L);             // R13 = the latency word (FN4: LAT_AUTO = automatic; 2 / 3 poked: fixed)\n",
     ""),
    ("    R0 = LINK_PLAY3;\n", "\nep_m:\n",
     "ep_a:\n    R15 = 1;                            // the latency is always the automatic one\nep_m:\n"),
    ("ep_a:                                   // (FN4)", "ep_al:                                  // (FN4)", None),
    ("    R15 = PASS R15;                     // probing: R15 = 3, R13 = 2.", "    R13 = DM(E_BASE + EL_CUR);\n",
     "    R13 = DM(E_BASE + EL_CUR);          // probing: R15 = 3, R13 = 2. R0, R1\n"),
    ("ep_al7:\n", "ep_lw:  ", None),
    ("ep_w, automatic: the link is not playing: probe again. R0, R1\n    R15 = PASS R15;\n    IF EQ RTS;\n",
     "ep_w: the link is not playing. R0, R1\n"),
    ("    R15 = PASS R15;                     // (FN4) automatic: probe, decide, step up\n    IF NE JUMP ep_ag;\n",
     "    JUMP ep_ag;                         // (FN4) probe, decide, step up\n"),
    # ---- the latency is kept: EL_HOME = the last probe's (0: none yet). A restart plays from its first VALID frame
    ("ep_ag3:\n", """ep_ag3:
    R1 = 5;                             // the latency from now on, unless only this run's (ep_nh: R15 = 5)
    COMP(R15, R1);
    IF EQ JUMP ep_ah;
    DM(E_BASE + EL_HOME) = R2;
ep_ah:
"""),
    ("(EL_PN = C + 1)\n    R2 = 3;\n", "(EL_PN = C + 1)\n    R2 = 3;\n    DM(E_BASE + EL_HOME) = R2;\n"),
    ("    R1 = DM(E_BASE + EL_CUR);\n    R1 = PASS R1;\n    IF EQ RTS;\n    DM(E_BASE + EL_CUR) = R0;\n", """    R1 = DM(E_BASE + EL_CUR);
    R0 = DM(E_BASE + EL_HOME);          // the next run starts on the latency known (0: it probes)
    COMP(R0, R1);
    IF EQ RTS;
    DM(E_BASE + EL_CUR) = R0;
"""),
    ("    DM(E_BASE + EL_CUR) = R0;           // (FN4) and no latency: it probes\n", """    R1 = DM(E_BASE + EL_HOME);          // and the latency known (0: it probes)
    DM(E_BASE + EL_CUR) = R1;
"""),
    ("    IF EQ JUMP ep_under;\n", """    IF EQ JUMP ep_under;
    R0 = 1;                             // on 2, a run's first block, C - 2 absent: C - 3 for this run (R15 = 5), as
    COMP(R15, R0);                      // the probe does
    IF NE JUMP ep_nh;
    R0 = 2;
    COMP(R13, R0);
    IF NE JUMP ep_nh;
    R15 = 5;
    R13 = 3;
    JUMP ep_ring;
ep_nh:
"""),
    ("ep_ad:                                  // decided. On 3:", """ep_ad:                                  // decided. A run's first good block fades in
    R0 = DM(E_BASE + E_STREAK);
    COMP(R0, R11);
    IF NE JUMP ep_fin;
                                        // On 3:"""),
    # ---- the sound that stops: its last sample decays (E_TAIL), where a cut to 0 clicked
    ("    IF EQ R9 = PASS R1;\n", """    IF EQ R9 = PASS R1;
    R0 = DM(E_BASE + E_TAIL);           // the calls stopped in between: nothing left to decay
    R9 = PASS R9;
    IF NE R0 = R0 - R0;
    DM(E_BASE + E_TAIL) = R0;
"""),
    ("ep_pl1:\n", """ep_pl1:
    I11 = B11;
    R0 = PM(15, I11);                   // the last sample as it left (gain, tone and polarity in it)
    DM(E_BASE + E_TAIL) = R0;
"""),
    ("""    I11 = B11;
    R0 = 0;
    LCNTR = 16, DO ep_zl UNTIL LCE;
ep_zl: PM(I11, M9) = R0;
""", f"""    I11 = B11;                          // no sound: the last sample decays from where it was ({TAIL_MS:g} ms)
    F1 = DM(E_BASE + E_TAIL);
    F2 = {TAIL_A!r};
    LCNTR = 16, DO ep_zl UNTIL LCE;
      F1 = F1 * F2;
ep_zl: PM(I11, M9) = F1;
    DM(E_BASE + E_TAIL) = F1;
"""),
    ("    CALL ep_gor;\n    JUMP ep_pl1;\n", """    CALL ep_gor;
    F1 = DM(E_BASE + E_TAIL);           // over what is left of the last run's decay (one block dropped)
    F2 = 0.0625;
    F2 = F1 * F2;
    I11 = B11;
    LCNTR = 16, DO ep_ft UNTIL LCE;
      F1 = F1 - F2;
      F0 = PM(0, I11);
      F0 = F0 + F1;
ep_ft: PM(I11, M9) = F0;
    JUMP ep_pl1;
"""),
)


def apply_restart(k):
    """The release's restarts without a pop (after the release decode, which makes the room: every Model is a link value
    there, so Models 5 / 7, the poked latency and the kernel's own path are never reached). A restart of the engine (a
    new capture) plays from its first VALID frame, on the latency already known, faded in over that block; the sound
    that stops decays from its last sample. EP0 only; EP0_MAIN_END, the hook and the unhook stay."""
    assert k.count(REL_NEW) == 1 and "FLOOD_HOLD) = " not in k and "\nep_lx:" in k, "the release decode, FLOOD_RIDE first"
    a = k.index("\nEP0_ENTRY:")
    b = k.index(LX_HEAD)
    t, n0 = k[a:b], n_instr(k[a:b])
    for e in RESTART_EDITS:
        if len(e) == 2:
            t = _once(t, e[0], e[1], "restart")
            continue
        first, last, new = e
        assert t.count(first) == 1, f"fn6c_tone: restart: {first[:60]!r} found {t.count(first)} times"
        i = t.index(first)
        j = t.index(last, i)
        t = t[:i] + (new + t[j + len(last):] if new is not None else t[j:])
    assert n0 - n_instr(t) == RESTART_FREES - RESTART_N, (n0, n_instr(t))
    k = k[:a] + t + k[b:]
    k = _once(k, ".equ E_HOLD, 0x1e\n", f".equ E_HOLD, 0x1e\n.equ EL_HOME, {EL_HOME:#x}\n.equ E_TAIL, {E_TAIL:#x}\n", "E_HOLD")
    return _room(k, RESTART_FREES - RESTART_N)


def apply_trip_hold(k):
    """DSP 1's timed trip latch: FN_TRIP's `R6 = LATCH_HOLD;` -> `R6 = TRIP_HOLD;` (the same instruction, one word)."""
    a, b = k.find("FN_TRIP:\n"), k.find("fn_hold:")
    assert 0 <= a < b and k.count(TRIP_OLD) == 1 and a < k.index(TRIP_OLD) < b, "fn6c_tone: FN_TRIP's LATCH_HOLD load"
    return _once(k, TRIP_OLD, TRIP_NEW, "FN_TRIP's LATCH_HOLD load")


CAP_OLD = "    IF EQ R0 = R0 + 1;                  // ST_LATCHED\n"
CAP_NEW = "    IF EQ CALL fn_cap;                  // (FN6c, NAM_AFB) the latch: ST_LATCHED and its hold (fn_cap)\n"
CAP_HEAD = "// (FN6c, NAM_AFB) the trip latch's hold, in KCODE's reserve after FN_HOOK_END (no label before it moves)\n"


def cap_text():
    """fn_cap (CAP_N instructions; R0, R1, R3, R6: FN_TRIP's): CALLed by FN_TRIP at a latch with R0 = ST_HOLD and R3 =
    TRIP_HOLD. R0 = ST_LATCHED; S_LK_NOSYNC against S_LATCH_SYNC (S_LK_NOSYNC at the last latch), then S_LATCH_SYNC
    = S_LK_NOSYNC; equal (no link restart since the last latch): R3 = LATCH_HOLD."""
    t = """fn_cap:                                 // a latch: TRIP_HOLD, or LATCH_HOLD when no restart came since the last
    R0 = R0 + 1;                        // ST_LATCHED
    R1 = DM(FN_BASE + S_LK_NOSYNC);     // the link's resync calls so far (a push, a preset change; not a skipped call)
    R6 = DM(FN_BASE + S_LATCH_SYNC);    // ... at the last latch (0 at boot)
    DM(FN_BASE + S_LATCH_SYNC) = R1;
    R6 = R1 - R6;                       // 0: none since the last latch, the fault recurs on its own
    R6 = LATCH_HOLD;                    // (a load: AZ kept)
    IF EQ R3 = R6;                      // the long latch: silent until FN_STANDBY (a Model move, a resync)
    RTS;
"""
    assert n_instr(t) == CAP_N, n_instr(t)
    return t


def apply_trip_cap(k):
    """The cap (after apply_trip_hold): FN_TRIP's ST_LATCHED increment -> `IF EQ CALL fn_cap;`; fn_cap after
    FN_HOOK_END (KCODE's end)."""
    a, b = k.find("FN_TRIP:\n"), k.find("fn_hold:")
    assert 0 <= a < b and TRIP_NEW in k[a:b], "fn6c_tone: the cap needs apply_trip_hold first"
    assert k.count(CAP_OLD) == 1 and a < k.index(CAP_OLD) < b, "fn6c_tone: FN_TRIP's ST_LATCHED increment"
    k = _once(k, CAP_OLD, CAP_NEW, "FN_TRIP's ST_LATCHED increment")
    m = re.findall(r"^\.equ S_PK_CNT, (\w+)\n", k, re.M)
    assert len(m) == 1, "fn6c_tone: S_PK_CNT's equate"
    k = _once(k, f".equ S_PK_CNT, {m[0]}\n", f".equ S_PK_CNT, {m[0]}\n.equ S_LATCH_SYNC, {m[0]}\n", "S_PK_CNT's equate")
    return _once(k, "FN_HOOK_END:\n", "FN_HOOK_END:\n" + CAP_HEAD + cap_text(), "FN_HOOK_END")


def apply_tone_jumps(k):
    """NAM_TONE's EP0 half: ep_gout's two RTS -> JUMP ep_tone (the same instruction count)."""
    for old, new in JUMPS:
        k = _once(k, old, new, "ep_gout's RTS")
    return k


def apply_tone(k, eq_tab=EQ_TAB):
    """NAM_TONE (needs NAM_NO_POKE): ep_tone in the hole (all 82 words); the tail jumps (apply_tone_jumps)."""
    assert k.count(HOLE) == 1, "fn6c_tone: NAM_TONE needs NAM_NO_POKE's hole (apply_no_poke first)"
    t = tone_text(eq_tab)
    k = k.replace(HOLE, TONE_HEAD + t + "EP_TONE_END:\n" + NOP * (HOLE_N - n_instr(t)) + "\n")
    return apply_tone_jumps(k)


def apply_flood_ride(k):
    """NAM_FLOOD_RIDE (F1): the hold out (top 7, ep_m1 2), the flood branch rides on (5 fewer); 14 NOPs of room."""
    k = _once(k, HOLD_TOP, "", "the hold's countdown at the call's top")
    k = _once(k, HOLD_M1, "", "ep_m1's hold test")
    k = _once(k, FLOOD_OLD, FLOOD_NEW, "the flood branch")
    freed = n_instr(HOLD_TOP) + n_instr(HOLD_M1) + n_instr(FLOOD_OLD) - n_instr(FLOOD_NEW)
    assert freed == RIDE_FREES, freed
    assert "FLOOD_HOLD" not in re.sub(r"//[^\n]*", "", k[k.index("\nEP0_ENTRY:"):k.index("\nEP0_MAIN_END:")]), \
        "fn6c_tone: FLOOD_HOLD still used in EP0"
    return _room(k, RIDE_FREES)


def apply_polarity(k):
    """NAM_POLARITY (needs NAM_FLOOD_RIDE's room): 3 instructions after the output target in ep_knob, 3 NOPs less."""
    assert POL_NEW not in k, "fn6c_tone: Polarity is in ep_knob already"
    k = _once(k, POL_OLD, POL_NEW, "ep_knob's output target")
    assert n_instr(POL_NEW) - n_instr(POL_OLD) == POL_N
    return _room(k, -POL_N)


def apply(k, no_poke=False, tone=False, flood_ride=False, polarity=False, eq_tab=EQ_TAB, latch_exit=None,
          release_decode=False, restart=None):
    """The chosen transforms in a fixed order (no_poke -> tone -> flood_ride -> polarity -> latch_exit ->
    release_decode), the Needs asserted (TONE needs NO_POKE, POLARITY and the latch exit need FLOOD_RIDE). latch_exit
    None: flood_ride's. release_decode: the release kernel's EP0 decode word (apply_release_decode). restart
    (apply_restart) None: with the release decode and the latch exit."""
    latch_exit = flood_ride if latch_exit is None else latch_exit
    restart = (release_decode and latch_exit) if restart is None else restart
    assert no_poke or not tone, "NAM_TONE needs NAM_NO_POKE"
    assert flood_ride or not polarity, "NAM_POLARITY needs NAM_FLOOD_RIDE (EP0 room)"
    assert flood_ride or not latch_exit, "the latch exit needs NAM_FLOOD_RIDE (EP0 room)"
    if no_poke:
        k = apply_no_poke(k)
    if tone:
        k = apply_tone(k, eq_tab)
    if flood_ride:
        k = apply_flood_ride(k)
    if polarity:
        k = apply_polarity(k)
    if latch_exit:
        k = apply_latch_exit(k)
    if release_decode:
        k = apply_release_decode(k)
    if restart:
        k = apply_restart(k)
    if flood_ride:
        k = drop_flood_hold_equ(k)
    return k


FLOOD_HOLD_EQU = re.compile(r"^\.equ FLOOD_HOLD, [^\n]*\n", re.M)


def drop_flood_hold_equ(k):
    """FLOOD_RIDE in the kernel text (apply()): the `.equ FLOOD_HOLD` line (nam_full2_floor's equs; no word) goes, so
    any instruction still naming it fails to assemble. (fn2_ep's EP0_EQUS keeps it: a rig that runs apply_flood_ride alone
    uses the equates apart from the EP0 text.)"""
    n = len(FLOOD_HOLD_EQU.findall(k))
    assert n == 1, f"fn6c_tone: `.equ FLOOD_HOLD` found {n} times"
    return FLOOD_HOLD_EQU.sub("", k)


# ------------------------------------------------------------------ the FN6b text, the room table
_CHILD = r"""
import sys
sys.path.insert(0, sys.argv[1])
import nam_full2_floor as N
src, lay = N.build(tables_base=int(sys.argv[2], 0))
sys.stdout.write("KTEXT\n" + src)
"""


def fn6b_kernel_text(tables_base=FN6B_TABLES_BASE):
    """FN6b's kernel text (nam_full2_floor.build under FN6B_KERNEL_ENV, NAM_MAX_BLOCKS 16, at FN6b's tables base), built
    in a child process (the module binds its variant from the environment at import)."""
    env = {k: v for k, v in os.environ.items() if k in ("NAM_FULL_A2", "NAM_FN_OVERLAY") or not k.startswith(("NAM_", "FN6B_", "FN6A_"))}
    env.update(FN6B_KERNEL_ENV, NAM_MAX_BLOCKS="16")
    r = subprocess.run([sys.executable, "-c", _CHILD, HERE, hex(tables_base)], env=env, capture_output=True, text=True,
                       cwd=HERE)
    assert r.returncode == 0 and "KTEXT\n" in r.stdout, f"FN6b kernel child failed:\n{r.stderr[-2000:]}"
    return r.stdout.split("KTEXT\n", 1)[1]


VARIANTS = (("FN6b", {}), ("no POKE", dict(no_poke=True)), ("(b0) no POKE + tone", dict(no_poke=True, tone=True)),
            ("F1 alone", dict(flood_ride=True)), ("F1 + Polarity", dict(flood_ride=True, polarity=True)),
            ("no POKE + F1", dict(no_poke=True, flood_ride=True)),
            ("no POKE + tone + F1", dict(no_poke=True, tone=True, flood_ride=True)),
            ("no POKE + F1 + Polarity", dict(no_poke=True, flood_ride=True, polarity=True)),
            ("(b2) no POKE + tone + F1 + Polarity", dict(no_poke=True, tone=True, flood_ride=True, polarity=True)))


def _sasm():
    p = os.path.normpath(os.path.join(HERE, "..", "..", "tools", "sharc"))
    if p not in sys.path:
        sys.path.insert(0, p)
    import sasm
    return sasm


def room_row(base_text, name="(b2)", base=None, **sw):
    """One variant of base_text (FN6b's kernel text) assembled: KCODE2 pad, EP0 room, section sizes, pinned labels
    moved, PM words differing from FN6b's per section. base: FN6b's (secs, syms), if already assembled."""
    sasm = _sasm()
    bsecs, bsyms = base or sasm.assemble(base_text, "fn6b.asm")
    assert all(p in bsyms for p in PINS), [p for p in PINS if p not in bsyms]
    t = apply(base_text, **sw)
    secs, syms = sasm.assemble(t, "fn6c.asm")
    pm = {s.addr: list(s.words) for s in secs if s.kind == "pm"}
    bpm = {s.addr: list(s.words) for s in bsecs if s.kind == "pm"}
    sizes = {n: len(pm.get(a, ())) for n, a, _ in SECTIONS}
    diff = {n: sum(1 for x, y in zip(pm[a], bpm[a]) if x != y) + abs(len(pm[a]) - len(bpm[a])) for n, a, _ in SECTIONS}
    kcode_at = [SECTIONS[0][1] + i for i, (x, y) in enumerate(zip(pm[SECTIONS[0][1]], bpm[SECTIONS[0][1]])) if x != y]
    moved = [p for p in PINS if p not in syms or syms[p] != bsyms[p]]
    pad_k = (syms["FN_DMA_ABORT"] - syms["EP_TONE_END"]) if "EP_TONE_END" in syms else None
    return dict(name=name, switches={k: v for k, v in sw.items() if v}, kcode2_pad=pad_k, ep0_room=ep0_room(t),
                sizes=sizes, sizes_ok=all(sizes[n] == m for n, _, m in SECTIONS), pins_moved=moved,
                fn_dma_abort=syms["FN_DMA_ABORT"], ep_tone=syms.get("EP_TONE"), diff=diff, kcode_diff_at=kcode_at,
                text=t, syms=syms, secs=secs)


def room_table(base_text=None):
    """The variants of each legal switch subset (the room rows) on FN6b's kernel text (built in a child if not given): a list
    of room_row dicts; the (b2) row is the last. (b2): KCODE2 pad 0, EP0 room 1 (11 less the latch exit's LX_N), sizes
    unchanged, no pin moved."""
    base_text = base_text or fn6b_kernel_text()
    base = _sasm().assemble(base_text, "fn6b.asm")
    return [room_row(base_text, name, base, **sw) for name, sw in VARIANTS]


def _fmt(r):
    d = ", ".join(f"{k} {v}" for k, v in r["diff"].items() if v)
    return (f"{r['name']}: KCODE2 pad {r['kcode2_pad']}, EP0 room {r['ep0_room']}; sizes "
            f"{'unchanged' if r['sizes_ok'] else r['sizes']}; pinned labels moved: {r['pins_moved'] or 'none'}; "
            f"FN_DMA_ABORT {r['fn_dma_abort']:#x}; PM instructions differing from FN6b: {d or 'none'}"
            + (f" (KCODE at {[hex(a) for a in r['kcode_diff_at']]})" if r["kcode_diff_at"] else ""))


if __name__ == "__main__":
    for row in room_table():
        print(_fmt(row))
