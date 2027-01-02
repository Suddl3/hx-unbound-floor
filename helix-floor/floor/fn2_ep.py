"""DSP 0's endpoint, EP0. A text module: nam_full2_floor places EP0_TEXT in `.section pm EP0_PM` (fn2_layout: PM 0xE51E0,
at most 826 instructions; on DSP 1 these words are the near rings) and adds EP0_EQUS's names it does not have.

EP0_ENTRY: reached by JUMP from fn_role when the role word is exactly 0. On entry R0 = the decoded Model knob,
B10 / B11 = the block's input / output (through PM, M9 = 1), L0-L5 / L8-L12 = 0, SISD, DM W_T0_A = the call's EMUCLK.
It leaves by JUMP FN_EXIT (every register and MODE1 restored there) or JUMP fn_peek (the kernel's role-0 path: the
reader or pass-through). Registers: R0-R15, I4, I5, I10, I11 only (all in the kernel's SAVED set); R10 = P (the
forward payload, *DM FWD_TX_PTR), R11 = C (DM BLOCK_CTR), R12 = the frames since the last call, R13 = the latency,
R14 = the mode on the wire (4 or 5), R15 = the Model; R7 / R8 inside IRQ_OFF .. irq_back. Memory written: the stock
output, the payload's channels 44-47 (only if P != 0), E_BASE + 0..31, E_LOOPBUF, S_STATE / S_REASON, the two LP0
pointers (install only), and once E_BASE..+48 and E_RING..E_DATA_END (the magic). Never EP0's own words.

In order:
  1. S_STATE = STANDBY, S_REASON = ROLE (as fn_role); ALUSAT cleared (counters and the echo wrap).
  2. E_MAGIC wrong: E_BASE..+48 and E_RING..E_DATA_END zeroed, E_L = E_L_BOOT, the magic set (not boot data).
  3. E_CALLS + 1; E_SKIPPED0; E_IDLE_MIN (float, 0.0 = unset); R12 = E_RX3 - E_RX3_PREV, E_RX3_PREV = E_RX3;
     E_HOLD (clamped to FLOOD_HOLD) - 1 if > 0 (R5 = its value before).
  4. Model not 4 / 7 / 5: E_STATE = OFF, E_ARM_CNT = E_RUN_UNDER = E_STREAK = 0, marker 0, mirror, fn_peek.
     E_REASON stays for a read in standby; a link value after OFF clears it. Model 7 = link play, latency 3 (the wire
     mode is 4: DSP 1 stays on 4).
  5. LATCHED, or a flood's hold (R5 > 0): marker 0, zeros out, mirror (silent, never dry).
  6. The hook, interrupts off: both pointers ours: go on. Both stock: the first install only in the ARM_BLOCKS-th
     call in a row on a link value (before: ARMING, marker 0, mirror, zeros out), later ones at once (E_LOST + 1);
     install = the wrapper, then the callback; E_INSTALLS + 1. Anything else: E_STATE FOREIGN, reason
     FOREIGN, nothing written to the pointers, marker 0, zeros. E_FOUND93 / 95 = what it found.
  7. R12 > FLOOD_MAX: E_FLOOD + 1, E_HOLD = FLOOD_HOLD, reason FLOOD, state WAIT, streak 0, marker 0, zeros.
  8. Forward (P != 0): channel 45 word 0 = C; 46 = MARKER, the mode; 44 = the 16 input samples.
  9. Ring, interrupts off: the newest entry with echo = C - latency: flags, arrival EMUCLK and the 16
     samples to E_LOOPBUF.
  10. Found and flags & FL_MASK = mode | FL_VALID: the samples out, E_GOOD + 1, slack = t0 - arrival (unsigned) into
      E_SLACK_MIN / MAX (both 0 = unset), LINKED, E_STREAK = C + 1. Found otherwise: zeros, E_NOTVALID + 1, WAIT,
      E_STREAK = 0. Not found, E_STREAK = C (block C - 1 was called and good; not after a gap in the calls): zeros, E_UNDER + 1, WAIT, streak 0; the run of under-runs each within LATCH_WINDOW calls
      of the one before reaching LATCH_UNDER: LATCHED, reason UNDER, marker 0 in the same call. Not found otherwise:
      zeros, E_WAIT + 1, WAIT.
  11. Mirror: E_BASE + 0..15 to channel 47 (P != 0). FN_EXIT.
Interrupts are off for the pointer test / install and for the ring search + copy only; the only
loops have fixed counts (16, 48, 128, at most RING_N search steps); nothing waits on hardware.

ep_rx_cb / ep_rearm: fn_link_hook.hook_code()'s text (the receive hook and re-arm wrapper; the module has the
behaviour) with the state words renamed (T2_BASE + S_x -> E_BASE + E_x, the ring at E_RING, the
scratch HSCR = E_HSCR) and the labels ep_*. No other change (hook_text() asserts it).

The knobs variant (the comment block before KNOB_SUBS has the details):
ep0_parts(True) = this endpoint + the Input (pid 5) / Ch Vol (pid 6) level knobs, applied to channel 44 and to the
returned samples only. ep0_parts(False) = EP0_TEXT_FN2 / EP0_EQUS_FN2, the base endpoint's text. EP0_TEXT /
EP0_EQUS (what nam_full2_floor binds at import) are the base endpoint's unless NAM_EP_KNOBS=1 is in the environment.

The automatic-latency variant (the comment block before AUTOLAT_SUBS has the details):
ep0_parts(True, True) = EP0_TEXT_FN4 / EP0_EQUS_FN4: the knobs endpoint (the knobs unchanged) + the
automatic latency: E_L boots as LAT_AUTO (0) and Models 4 / 5 then choose 2 or 3 blocks at each link start from the
arrival they measure, step 2 -> 3 in a running link without a click, and report the choice in E_BASE + EL_CUR..EL_PK
(the mirror's word E_LOST carries EL_PK). A latency poked into E_L (2, 3) is the knobs endpoint's fixed latency. Selected by
NAM_EP_AUTOLAT=1 (it implies the knobs: KNOBS is then true).

The fix-B variant:
ep0_parts(True, True, True) = EP0_TEXT_FN5 / EP0_EQUS_FN5: the automatic-latency endpoint + 2 instructions in ep_nv: a NOT-VALID
frame (DSP 1's INIT or HOLD: the engine restarted) clears E_RUN_UNDER, so the under-runs of quick preset changes
never add up to the latch. A real run of drops (no NOT-VALID frames between) still latches. Selected by
NAM_EP_AUTOLAT=1 with NAM_EP_FIXB=1 (FIXB).
"""
import math
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fn2_layout as L  # noqa: E402
import fn_irq  # noqa: E402
import fn_link_hook  # noqa: E402
import t2_layout as tl  # noqa: E402

IRQ_OFF = fn_irq.IRQ_OFF
irq_back = fn_irq.irq_back
assert L.RING_N == 4 and L.RING_W == 24 and L.ES_OFF == 0 and tl.RING_N == L.RING_N and tl.RING_W == L.RING_W
assert L.CH_ECHO == L.CH_AUDIO + 1 and L.CH_MARK == L.CH_ECHO + 1      # (the forward writes step by 16 from channel 45)


def _once(text, old, new):
    assert text.count(old) == 1, f"expected once: {old!r}"
    return text.replace(old, new)


def hook_text():
    """fn_link_hook's code with the state words renamed to the endpoint's; nothing else changes."""
    t = fn_link_hook.hook_code()
    assert ".section" not in t
    t = _once(t, "T2_BASE + S_RING;", "E_RING;")
    t, n = re.subn(r"T2_BASE \+ S_(\w+)", r"E_BASE + E_\1", t)
    assert n > 10
    t = t.replace("T2_RX_CB", "EP_RX_CB").replace("t2_", "ep_")
    assert not re.search(r"T2_|t2_|\bS_", t), re.findall(r"(?:T2_|t2_|\bS_)\w+", t)
    used = set(re.findall(r"E_BASE \+ (E_\w+)", t))
    assert used <= set(L.E_NAMES.values()), used - set(L.E_NAMES.values())
    return t


def _equs():
    v = dict(IRPTEN=fn_irq.IRPTEN, SKIPPED=L.SKIPPED, HSCR=L.E_HSCR, RX_BUF=tl.RX_BUF, FRAME_TYPE3=tl.FRAME_TYPE3,
             FRAME_WORDS=tl.FRAME_WORDS, RING_MASK=L.RING_N - 1, RING_W=L.RING_W, RING_SPAN=L.RING_N * L.RING_W,
             RING_N=L.RING_N, STOCK_CB=tl.STOCK_CB, STOCK_REARM=tl.STOCK_REARM, LP0_REARM_PTR=tl.LP0_REARM_PTR,
             LP0_CB_PTR=tl.LP0_CB_PTR, LCTL0=tl.LCTL0, IILB0=tl.IILB0, IMLB0=tl.IMLB0, CLB0=tl.CLB0,
             FWD_TX_PTR=L.FWD_TX_PTR, OFF_AUDIO=16 * L.CH_AUDIO, OFF_ECHO=16 * L.CH_ECHO, OFF_MARK=16 * L.CH_MARK,
             OFF_MIRROR=16 * L.CH_MIRROR, MARKER=L.MARKER, EPM_MAGIC=L.EPM_MAGIC, FL_VALID=L.FL_VALID,
             FL_MASK=L.FL_MASK, LINK_PLAY=L.LINK_PLAY, LINK_LOOP=L.LINK_LOOP, LINK_PLAY3=L.LINK_PLAY3,
             E_BASE=L.E_BASE, E_WORDS=L.E_WORDS, E_RING=L.E_RING, E_RING_E1=L.E_RING + 1, E_LOOPBUF=L.E_LOOPBUF,
             E_DATA_WORDS=L.E_DATA_END - L.E_RING, ARM_LAST=L.ARM_BLOCKS - 1, LATCH_UNDER=L.LATCH_UNDER,
             LATCH_WINDOW=L.LATCH_WINDOW, FLOOD_HOLD=L.FLOOD_HOLD, FLOOD_MAX=L.FLOOD_MAX, E_L_BOOT=L.E_L_BOOT)
    v.update({n: getattr(tl, n) for n in dir(tl) if n.startswith("FR_")})
    v.update({n: k for k, n in L.E_NAMES.items()})
    v.update({n: getattr(L, n) for n in dir(L) if n.startswith(("ES_", "ER_")) and isinstance(getattr(L, n), int)})
    return "".join(f".equ {k}, {x:#x}\n" for k, x in v.items())


# Every name EP0_TEXT uses beyond the kernel's equs (FN_BASE, S_STATE, S_REASON, ST_STANDBY, RS_ROLE, W_T0_A, BLOCK_CTR,
# IDLE_WORD, ALUSAT) and the labels fn_peek, FN_EXIT. The kernel skips the ones it has (same value asserted).
EP0_EQUS = _equs()

EP0_MAIN = f"""
EP0_ENTRY:                              // role 0 (DSP 0): R0 = the decoded Model knob; B10 / B11 = input / output
    BIT CLR MODE1 ALUSAT;               // counters and the echo wrap (FN_EXIT restores MODE1)
    R15 = PASS R0;                      // R15 = the Model
    R0 = ST_STANDBY;                    // (as the kernel's fn_role)
    DM(FN_BASE + S_STATE) = R0;
    R0 = RS_ROLE;
    DM(FN_BASE + S_REASON) = R0;
    R0 = DM(E_BASE + E_MAGIC);
    R1 = EPM_MAGIC;
    COMP(R0, R1);
    IF EQ JUMP ep_go;
    R0 = 0;                             // the first call: the endpoint's words are not boot data
    I4 = E_BASE;
    LCNTR = E_WORDS, DO ep_z0 UNTIL LCE;
ep_z0: DM(I4, 1) = R0;
    I4 = E_RING;
    LCNTR = E_DATA_WORDS, DO ep_z1 UNTIL LCE;
ep_z1: DM(I4, 1) = R0;
    R0 = E_L_BOOT;
    DM(E_BASE + E_L) = R0;
    DM(E_BASE + E_MAGIC) = R1;
ep_go:
    R0 = DM(E_BASE + E_CALLS);
    R0 = R0 + 1;
    DM(E_BASE + E_CALLS) = R0;
    R0 = DM(SKIPPED);
    DM(E_BASE + E_SKIPPED0) = R0;
    F3 = DM(IDLE_WORD);                 // stock's idle % (float): the lowest seen (0.0: none yet)
    F1 = DM(E_BASE + E_IDLE_MIN);
    F1 = MIN(F3, F1);
    IF EQ F1 = PASS F3;
    DM(E_BASE + E_IDLE_MIN) = R1;
    R0 = DM(E_BASE + E_RX3);
    R1 = DM(E_BASE + E_RX3_PREV);
    DM(E_BASE + E_RX3_PREV) = R0;
    R12 = R0 - R1;                      // R12 = the frames since the last call
    R5 = DM(E_BASE + E_HOLD);           // R5 = a flood's hold before this call (> 0: no link in it)
    R0 = FLOOD_HOLD;
    COMPU(R5, R0);
    IF GT R5 = PASS R0;                 // (never longer than FLOOD_HOLD, whatever the word holds)
    R0 = R5 - 1;
    IF LT R0 = R0 - R0;
    DM(E_BASE + E_HOLD) = R0;
    R11 = DM(BLOCK_CTR);                // R11 = C
    R10 = DM(FWD_TX_PTR);               // R10 = P, this block's forward payload (0: none, nothing written)
    R13 = DM(E_BASE + E_L);             // R13 = the latency in blocks
    R14 = LINK_PLAY;                    // R14 = the link mode on the wire
    COMP(R15, R14);
    IF EQ JUMP ep_m;
    R0 = LINK_PLAY3;
    COMP(R15, R0);
    IF NE JUMP ep_m5;
    R13 = 3;                            // Model 7: link play, 3 blocks (DSP 1 stays on 4)
    JUMP ep_m;
ep_m5:
    R14 = LINK_LOOP;
    COMP(R15, R14);
    IF EQ JUMP ep_m;
    R0 = ES_OFF;                        // not a link value: the kernel's role-0 path
    DM(E_BASE + E_STATE) = R0;
    DM(E_BASE + E_ARM_CNT) = R0;
    DM(E_BASE + E_RUN_UNDER) = R0;
    DM(E_BASE + E_STREAK) = R0;
    CALL ep_mk0;
    CALL ep_mirror;
    JUMP fn_peek;
ep_m:
    R0 = DM(E_BASE + E_STATE);
    R1 = ES_LATCHED;
    COMP(R0, R1);
    IF EQ JUMP ep_silent;               // latched: silent until the Model leaves the link values
    R0 = PASS R0;
    IF NE JUMP ep_m1;
    DM(E_BASE + E_REASON) = R0;         // a link value after OFF: a new session, no reason yet
ep_m1:
    R5 = PASS R5;
    IF GT JUMP ep_silent;               // a flood's hold
    R6 = 0;                             // the hook: 0 ours, 1 stock (arming), 2 foreign, 3 installed now
{IRQ_OFF}    R0 = DM(LP0_REARM_PTR);
    R1 = DM(LP0_CB_PTR);
    R2 = EP_REARM;
    COMP(R0, R2);
    IF NE JUMP ep_h1;
    R2 = EP_RX_CB;
    COMP(R1, R2);
    IF EQ JUMP ep_hx;
ep_h1:
    R6 = 2;
    R2 = STOCK_REARM;
    COMP(R0, R2);
    IF NE JUMP ep_hx;
    R2 = STOCK_CB;
    COMP(R1, R2);
    IF NE JUMP ep_hx;
    R6 = 1;
    R2 = DM(E_BASE + E_INSTALLS);
    R2 = PASS R2;
    IF NE JUMP ep_hi;                   // installed before: again at once
    R2 = DM(E_BASE + E_ARM_CNT);
    R3 = ARM_LAST;
    COMP(R2, R3);
    IF LT JUMP ep_hx;                   // the first install: only in the ARM_BLOCKS-th call on a link value
ep_hi:
    R2 = EP_REARM;
    DM(LP0_REARM_PTR) = R2;             // the wrapper first: never our callback with the stock re-arm
    R2 = EP_RX_CB;
    DM(LP0_CB_PTR) = R2;
    R6 = 3;
ep_hx:
{irq_back("ep_hx1")}    DM(E_BASE + E_FOUND93) = R0;
    DM(E_BASE + E_FOUND95) = R1;
    R6 = PASS R6;
    IF EQ JUMP ep_hooked;
    R0 = 3;
    COMP(R6, R0);
    IF EQ JUMP ep_new;
    R0 = 1;
    COMP(R6, R0);
    IF EQ JUMP ep_arming;
    R0 = ES_FOREIGN;                    // pointers neither stock nor ours: nothing installed, silent
    DM(E_BASE + E_STATE) = R0;
    R0 = ER_FOREIGN;
    DM(E_BASE + E_REASON) = R0;
    JUMP ep_silent;
ep_arming:
    R0 = DM(E_BASE + E_ARM_CNT);
    R0 = R0 + 1;
    DM(E_BASE + E_ARM_CNT) = R0;
    R0 = ES_ARMING;
    DM(E_BASE + E_STATE) = R0;
    CALL ep_mk0;
    CALL ep_mirror;
    JUMP ep_silent;                     // silent until the Full answers: the guitar never passes through unplayed
ep_new:
    R0 = DM(E_BASE + E_INSTALLS);
    R0 = PASS R0;
    IF EQ JUMP ep_n1;
    R1 = DM(E_BASE + E_LOST);           // found stock again after an install
    R1 = R1 + 1;
    DM(E_BASE + E_LOST) = R1;
ep_n1:
    R0 = R0 + 1;
    DM(E_BASE + E_INSTALLS) = R0;
ep_hooked:                              // both pointers verified in this call
    R0 = FLOOD_MAX;
    COMP(R12, R0);
    IF LE JUMP ep_fw;
    R0 = DM(E_BASE + E_FLOOD);
    R0 = R0 + 1;
    DM(E_BASE + E_FLOOD) = R0;
    R0 = FLOOD_HOLD;
    DM(E_BASE + E_HOLD) = R0;
    R0 = ER_FLOOD;
    DM(E_BASE + E_REASON) = R0;
    R0 = ES_WAIT;
    DM(E_BASE + E_STATE) = R0;
    R0 = 0;
    DM(E_BASE + E_STREAK) = R0;         // (the misses after the hold are waits, not under-runs)
    JUMP ep_silent;
ep_fw:                                  // the forward frame (P != 0): echo, marker + mode, the input
    R10 = PASS R10;
    IF EQ JUMP ep_ring;
    R0 = OFF_ECHO;
    R0 = R0 + R10;
    I4 = R0;
    DM(0, I4) = R11;                    // channel 45 word 0 = C
    R0 = MARKER;
    DM(16, I4) = R0;                    // channel 46 word 0
    DM(17, I4) = R14;                   // channel 46 word 1 = the mode
    MODIFY(I4, -16);                    // channel 44
    I10 = B10;
    LCNTR = 16, DO ep_fa UNTIL LCE;
      R0 = PM(I10, M9);
ep_fa: DM(I4, 1) = R0;
ep_ring:                                // the newest ring entry with echo C - latency, interrupts off
    R9 = R11 - R13;
    R12 = RING_MASK;
    R6 = E_RING_E1;                     // entry 0's echo word
    R3 = RING_W;
    R2 = RING_SPAN;
    R4 = RING_N;
{IRQ_OFF}    R1 = DM(E_BASE + E_RING_IDX);
    R1 = R1 - 1;
    R1 = R1 AND R12;                    // the newest entry (ep_rx_cb writes at E_RING_IDX next)
    R5 = LSHIFT R1 BY 4;
    R1 = LSHIFT R1 BY 3;
    R5 = R5 + R1;                       // x RING_W (24)
    R5 = R5 + R6;
ep_lf:
    I4 = R5;
    R0 = DM(0, I4);
    COMP(R0, R9);
    IF EQ JUMP ep_lcp;
    R5 = R5 - R3;                       // the next older entry
    COMP(R5, R6);
    IF LT R5 = R5 + R2;
    R4 = R4 - 1;
    IF NE JUMP ep_lf;
    R6 = 0;                             // none
    JUMP ep_lok;
ep_lcp:
    R0 = DM(3, I4);                     // (I4 = the entry's echo word) flags
    DM(E_LOOPBUF + 0) = R0;
    R0 = DM(2, I4);                     // arrival EMUCLK
    DM(E_LOOPBUF + 1) = R0;
    MODIFY(I4, 7);                      // the samples
    I5 = E_LOOPBUF + 2;
    LCNTR = 16, DO ep_lc UNTIL LCE;
      R0 = DM(I4, 1);
ep_lc: DM(I5, 1) = R0;
    R6 = 1;
ep_lok:
{irq_back("ep_lok1")}    R6 = PASS R6;
    IF EQ JUMP ep_none;
    R0 = DM(E_LOOPBUF + 0);
    R1 = FL_MASK;
    R0 = R0 AND R1;
    R1 = FL_VALID;
    R1 = R1 OR R14;
    COMP(R0, R1);
    IF NE JUMP ep_nv;
    I4 = E_LOOPBUF + 2;                 // a valid frame of this mode: its samples out
    I11 = B11;
    LCNTR = 16, DO ep_oc UNTIL LCE;
      R0 = DM(I4, 1);
ep_oc: PM(I11, M9) = R0;
    R0 = DM(E_BASE + E_GOOD);
    R0 = R0 + 1;
    DM(E_BASE + E_GOOD) = R0;
    R0 = ES_LINKED;
    DM(E_BASE + E_STATE) = R0;
    R0 = R11 + 1;
    DM(E_BASE + E_STREAK) = R0;         // the block a miss would be an under-run in (C + 1; 0 = none)
    R1 = DM(W_T0_A);                    // slack: this call's time - the frame's arrival (unsigned, wraps)
    R0 = DM(E_LOOPBUF + 1);
    R1 = R1 - R0;
    R2 = DM(E_BASE + E_SLACK_MIN);
    R3 = DM(E_BASE + E_SLACK_MAX);
    R0 = R2 OR R3;
    IF EQ R2 = NOT R2;                  // both 0: unset
    COMPU(R1, R2);
    IF LT R2 = PASS R1;
    COMPU(R3, R1);
    IF LT R3 = PASS R1;
    DM(E_BASE + E_SLACK_MIN) = R2;
    DM(E_BASE + E_SLACK_MAX) = R3;
    JUMP ep_end;
ep_nv:                                  // a frame, not VALID or another mode: DSP 1's NAM is silent
    R0 = DM(E_BASE + E_NOTVALID);
    R0 = R0 + 1;
    DM(E_BASE + E_NOTVALID) = R0;
    JUMP ep_w;
ep_none:
    R0 = DM(E_BASE + E_STREAK);         // an under-run only if block C - 1 was called and was good (not after a
    COMP(R0, R11);                      // bypass or any gap in the calls)
    IF EQ JUMP ep_under;
    R0 = DM(E_BASE + E_WAIT);           // start-up, DSP 1 not linked
    R0 = R0 + 1;
    DM(E_BASE + E_WAIT) = R0;
ep_w:
    R0 = ES_WAIT;
    DM(E_BASE + E_STATE) = R0;
    R0 = 0;
    DM(E_BASE + E_STREAK) = R0;
    JUMP ep_zero;
ep_under:                               // nothing for a block after a good one: a real drop
    R0 = DM(E_BASE + E_UNDER);
    R0 = R0 + 1;
    DM(E_BASE + E_UNDER) = R0;
    R0 = 0;
    DM(E_BASE + E_STREAK) = R0;
    R0 = ES_WAIT;
    DM(E_BASE + E_STATE) = R0;
    R0 = DM(E_BASE + E_CALLS);          // within LATCH_WINDOW calls of the last one: one more in the run
    R1 = DM(E_BASE + E_UNDER_AT);
    DM(E_BASE + E_UNDER_AT) = R0;
    R0 = R0 - R1;
    R3 = LATCH_WINDOW;
    R1 = DM(E_BASE + E_RUN_UNDER);
    COMPU(R0, R3);
    IF GT R1 = R1 - R1;
    R1 = R1 + 1;
    DM(E_BASE + E_RUN_UNDER) = R1;
    R3 = LATCH_UNDER;
    COMP(R1, R3);
    IF LT JUMP ep_zero;
    R0 = ES_LATCHED;                    // the latch: no marker from this call on (DSP 1 stops sending)
    DM(E_BASE + E_STATE) = R0;
    R0 = ER_UNDER;
    DM(E_BASE + E_REASON) = R0;
ep_silent:                              // marker 0, zeros out
    CALL ep_mk0;
ep_zero:
    I11 = B11;
    R0 = 0;
    LCNTR = 16, DO ep_zl UNTIL LCE;
ep_zl: PM(I11, M9) = R0;
ep_end:
    CALL ep_mirror;
    JUMP FN_EXIT;

ep_mk0:                                 // channel 46 word 0 = 0 (the TX buffers are reused, never cleared). R0, I4
    R10 = PASS R10;
    IF EQ RTS;                          // no payload pointer: nothing written
    R0 = OFF_MARK;
    R0 = R0 + R10;
    I4 = R0;
    R0 = 0;
    DM(0, I4) = R0;
    RTS;
ep_mirror:                              // channel 47 = E_BASE + 0..15. R0, I4, I5
    R10 = PASS R10;
    IF EQ RTS;
    R0 = OFF_MIRROR;
    R0 = R0 + R10;
    I4 = R0;
    I5 = E_BASE;
    LCNTR = 16, DO ep_mi UNTIL LCE;
      R0 = DM(I5, 1);
ep_mi: DM(I4, 1) = R0;
    RTS;
EP0_MAIN_END:

// ---- the LP0 receive hook (fn_link_hook's): ep_rx_cb (*DM 0xC7495), ep_rearm (*DM 0xC7493)
"""

EP0_TEXT = EP0_MAIN + hook_text() + "EP0_END:\n"


# ---------------------------------------------------------------------------------------------------------------
# The knobs variant: the same endpoint plus two level knobs, a
# variant beside the text above, which stays byte for byte the base endpoint's (EP0_TEXT / EP0_EQUS: the default).
#   Input  = the block's pid 5 (DM(5, I0), 0..1): Lite's law, step = trunc(k x 100 + 0.5) in 0..100, gain
#            10^((step - 50) x 0.4 / 20) (-20..+20 dB; 0.5 = unity), computed as SCALB(2^f, n) (no table);
#   Ch Vol = pid 6 (DM(6, I0)): 4 k^2 (0.5 = unity, 1.0 = +12 dB, 0 = mute).
#   A word above 1.0's bits as unsigned (negative, -0, NaN, inf, > 1) is read as 0.5: unity, never mute.
# Only in calls that reach ep_fw (Model 4 / 7 / 5, hooked, not latched, held or flooded): ep_knob, before the
# P != 0 test, computes both targets; if the call before also reached ep_fw (EK_GCALL = C - 1, and EK_GI_B not 0: never
# computed) each gain's B moves
# towards its target by the one-pole A_SMOOTH (tau 10 ms) and snaps to it within |target| x 1e-4 + 1e-6 (an
# absolute threshold stalls ~15 ulp short in float32); otherwise A = B = the target (a snap: a new arm starts at
# the knob's gain). A = the gain at this block's start (the last B). Channel 44 = the input x the gain ramped
# linearly A -> B over the 16 samples (A + k (B - A) / 16), the returned samples the same with the output gain;
# when A = B = 1.0 (bits) the base endpoint's copy loops run: bit-exact. Nothing else is scaled: channels 45..47, the
# zeros, standby and every other path are the base endpoint's. DSP 1 is not touched (its knobs do nothing).
# Words: E_BASE + EK_GI_A.. (32..36 of the endpoint's 48: zeroed at the magic init, written only here). Not on
# the channel 47 mirror: its 16 words are all named (E_MAGIC .. E_SKIPPED0), and DSP 1 copies those 16 only.
# Registers: R0-R5, R8, R9, R12, I4, I10, I11 (EP0's set); ep_knob runs before R12 / R9 are set for the ring.
EK_GI_A, EK_GI_B, EK_GO_A, EK_GO_B, EK_GCALL = range(32, 37)
EK_NAMES = {EK_GI_A: "EK_GI_A", EK_GI_B: "EK_GI_B", EK_GO_A: "EK_GO_A", EK_GO_B: "EK_GO_B", EK_GCALL: "EK_GCALL"}
assert min(EK_NAMES) >= len(L.E_NAMES) and max(EK_NAMES) < L.E_WORDS
A_SMOOTH = 1.0 - math.exp(-16.0 / (48000.0 * 0.010))      # per block: tau 10 ms at 48 kHz, 16 samples a block
STEP_L2 = 0.4 / 20.0 * math.log2(10.0)                    # one 0.4 dB step in log2 units
SNAP_REL, SNAP_ABS = 1e-4, 1e-6
UNITY_BITS, HALF_BITS = 0x3F800000, 0x3F000000


def _exp2_coeffs():
    """2^f on [0, 1): least squares, degree 4, c0 fixed at 1.0 (exact unity at f = 0). Rounded to 9 digits so the
    text (and the image) does not depend on the last bits of a library's solver."""
    import numpy as np
    f = np.linspace(0.0, 1.0, 2001)
    c = np.linalg.lstsq(np.stack([f, f ** 2, f ** 3, f ** 4], 1), 2.0 ** f - 1.0, rcond=None)[0]
    return tuple(float(f"{x:.9f}") for x in c)


EXP2_C = (0.693018562, 0.24140525, 0.052072971, 0.013494054)   # _exp2_coeffs(), fixed here


def knob_value(word):
    """The kernel's reading of a knob word (32 bits) -> float k (Python model of the guard)."""
    word &= 0xFFFFFFFF
    return struct.unpack("<f", struct.pack("<I", HALF_BITS if word > UNITY_BITS else word))[0]


def input_gain(word):
    """Lite's Input law for a knob word: 10^((step - 50) x 0.4 / 20) (the exact value; the kernel's is within
    0.0001 dB of it and exactly 1.0 at step 50)."""
    k = knob_value(word)
    f = lambda x: struct.unpack("<f", struct.pack("<f", x))[0]
    step = min(100, max(0, int(f(f(f(k) * 100.0) + 0.5))))
    return 10.0 ** ((step - 50) * 0.4 / 20.0)


def output_gain(word):
    """Lite's Ch Vol law for a knob word: 4 k^2."""
    k = knob_value(word)
    return 4.0 * k * k


KNOB_SUBS = f"""
ep_knob:                                // (FN3) the two gains' targets, then each smoothed or snapped
    R9 = DM(E_BASE + EK_GCALL);         // R9 = 0: the call before came here too (smooth), else snap
    DM(E_BASE + EK_GCALL) = R11;
    R0 = R11 - 1;
    R9 = R9 - R0;
    R0 = DM(E_BASE + EK_GI_B);          // a gain never computed (0: the magic init's zeros; the input gain is never
    R1 = 1;                             // 0): a snap, whatever EK_GCALL holds (C = 1 after a zeroed EK_GCALL)
    R0 = PASS R0;
    IF EQ R9 = PASS R1;
    R2 = {HALF_BITS:#x};                // the guard's 0.5 (unity under both laws)
    R1 = {UNITY_BITS:#x};
    R0 = DM(5, I0);                     // Input (pid 5): above 1.0's bits (negative, NaN, inf, > 1) -> 0.5
    COMPU(R0, R1);
    IF GT R0 = PASS R2;
    F1 = 100.0;                         // Lite's step = trunc(k x 100 + 0.5), 0..100
    F0 = F0 * F1;
    F1 = 0.5;
    F0 = F0 + F1;
    R0 = TRUNC F0;
    R1 = 0;
    R0 = MAX(R0, R1);
    R1 = 100;
    R0 = MIN(R0, R1);
    R1 = 50;
    R0 = R0 - R1;
    F0 = FLOAT R0;
    F1 = {STEP_L2!r};
    F0 = F0 * F1;                       // log2 of the gain: (step - 50) x 0.4 dB
    F1 = 4.0;
    F0 = F0 + F1;                       // + 4: positive, so TRUNC is the floor
    R1 = TRUNC F0;
    F3 = FLOAT R1;
    F0 = F0 - F3;                       // f in [0, 1)
    F3 = {EXP2_C[3]!r};                 // 2^f: c0 = 1.0 exactly, so f = 0 (step 50) gives exactly 1.0
    F3 = F3 * F0;
    F4 = {EXP2_C[2]!r};
    F3 = F3 + F4;
    F3 = F3 * F0;
    F4 = {EXP2_C[1]!r};
    F3 = F3 + F4;
    F3 = F3 * F0;
    F4 = {EXP2_C[0]!r};
    F3 = F3 + F4;
    F3 = F3 * F0;
    F4 = 1.0;
    F3 = F3 + F4;
    R0 = 4;
    R1 = R1 - R0;
    F0 = SCALB F3 BY R1;                // F0 = the input target
    I4 = E_BASE + EK_GI_A;
    CALL ep_sm;
    R1 = {UNITY_BITS:#x};
    R0 = DM(6, I0);                     // Ch Vol (pid 6): the same guard, then 4 k^2
    COMPU(R0, R1);
    IF GT R0 = PASS R2;
    F0 = F0 * F0;
    F1 = 4.0;
    F0 = F0 * F1;                       // F0 = the output target
    CALL ep_sm;
    RTS;
ep_sm:                                  // one gain at I4 {{A, B}}: A = B; B towards F0 or = F0 (R9 != 0); I4 += 2
    F1 = DM(1, I4);
    DM(0, I4) = F1;
    R9 = PASS R9;
    IF NE JUMP ep_sn;
    F3 = F0 - F1;
    F4 = {A_SMOOTH!r};
    F3 = F3 * F4;
    F1 = F1 + F3;
    F3 = F0 - F1;
    F3 = ABS F3;
    F4 = ABS F0;                        // close enough: |target| x SNAP_REL + SNAP_ABS
    F5 = {SNAP_REL!r};
    F4 = F4 * F5;
    F5 = {SNAP_ABS!r};
    F4 = F4 + F5;
    COMP(F3, F4);
    IF GT JUMP ep_sk;
    F1 = PASS F0;                       // the snap while smoothing: B = the target (A stays the last B)
    JUMP ep_sk;
ep_sn:
    F1 = PASS F0;                       // a snap at a new arm: A = B = the target
    DM(0, I4) = F1;
ep_sk:
    DM(1, I4) = F1;
    MODIFY(I4, 2);
    RTS;
ep_gin:                                 // (FN3) channel 44 (at I4) = the input (B10, I10 = B10) x the input gain
    R0 = DM(E_BASE + EK_GI_A);
    R1 = DM(E_BASE + EK_GI_B);
    R2 = {UNITY_BITS:#x};
    COMP(R0, R2);
    IF NE JUMP ep_gir;
    COMP(R1, R2);
    IF NE JUMP ep_gir;
    LCNTR = 16, DO ep_fa UNTIL LCE;     // A = B = 1.0: the base endpoint's copy, bit-exact
      R0 = PM(I10, M9);
ep_fa: DM(I4, 1) = R0;
    RTS;
ep_gir:
    F8 = PASS F0;                       // the gain of sample k: A + k (B - A) / 16
    F1 = F1 - F0;
    F2 = 0.0625;
    F12 = F1 * F2;
    LCNTR = 16, DO ep_fg UNTIL LCE;
      F1 = PM(I10, M9);
      F0 = F1 * F8;
      F8 = F8 + F12;
ep_fg: DM(I4, 1) = F0;
    RTS;
ep_gout:                                // (FN3) the output (B11, at I11) = the frame's samples (at I4) x the output gain
    R0 = DM(E_BASE + EK_GO_A);
    R1 = DM(E_BASE + EK_GO_B);
    R2 = {UNITY_BITS:#x};
    COMP(R0, R2);
    IF NE JUMP ep_gor;
    COMP(R1, R2);
    IF NE JUMP ep_gor;
    LCNTR = 16, DO ep_oc UNTIL LCE;     // A = B = 1.0: the base endpoint's copy, bit-exact
      R0 = DM(I4, 1);
ep_oc: PM(I11, M9) = R0;
    RTS;
ep_gor:
    F8 = PASS F0;
    F1 = F1 - F0;
    F2 = 0.0625;
    F12 = F1 * F2;
    LCNTR = 16, DO ep_og UNTIL LCE;
      F1 = DM(I4, 1);
      F0 = F1 * F8;
      F8 = F8 + F12;
ep_og: PM(I11, M9) = F0;
    RTS;
"""


def _knob_main():
    t = EP0_MAIN
    t = _once(t, """ep_fw:                                  // the forward frame (P != 0): echo, marker + mode, the input
    R10 = PASS R10;
""", """ep_fw:                                  // the forward frame (P != 0): echo, marker + mode, the input
    CALL ep_knob;                       // (FN3) the gains, in every call that gets here
    R10 = PASS R10;
""")
    t = _once(t, """    I10 = B10;
    LCNTR = 16, DO ep_fa UNTIL LCE;
      R0 = PM(I10, M9);
ep_fa: DM(I4, 1) = R0;
""", """    I10 = B10;
    CALL ep_gin;                        // (FN3) x the input gain
""")
    t = _once(t, """    I11 = B11;
    LCNTR = 16, DO ep_oc UNTIL LCE;
      R0 = DM(I4, 1);
ep_oc: PM(I11, M9) = R0;
""", """    I11 = B11;
    CALL ep_gout;                       // (FN3) x the output gain
""")
    t = _once(t, "EP0_MAIN_END:\n", KNOB_SUBS + "EP0_MAIN_END:\n")
    return t


def _knob_equs():
    v = {n: k for k, n in EK_NAMES.items()}
    return "".join(f".equ {k}, {x:#x}\n" for k, x in v.items())


# ---------------------------------------------------------------------------------------------------------------
# The automatic-latency variant (part L): the knobs endpoint (the knobs unchanged) plus the
# automatic latency: the endpoint chooses 2 or 3 blocks per link start from the arrival it measures. A variant beside
# the two above (they stay byte for byte the base / knobs endpoints'). The word map is fn2_layout's (EL_*, LR_*, LAT_*).
#
# E_L = LAT_AUTO (0: the magic init's value in this variant) makes Models 4 / 5 automatic; a latency poked into E_L
# (2, 3) is the knobs endpoint's fixed latency and none of what follows runs. Model 7 is the knobs endpoint's 3 blocks; with E_L =
# LAT_AUTO it is reported (EL_CUR = 3, reason FORCED) and a direct 7 -> 4 / 5 change keeps the 3 blocks.
# R15 (free after the Model decode) carries the call's latency role: 0 fixed (the knobs endpoint's paths), 1 automatic and
# decided (R13 = EL_CUR = 2 / 3), 3 probing for C - 2, 4 probing for C - 3 (C - 2 absent). A second ring search
# (JUMP ep_ring with R13 = 3) happens only then, at most once a call, with interrupts off for its own span as the
# first.
#   Probing (EL_CUR = 0; silent: zeros out, a WAIT): C - 2 VALID with slack >= LAT_SAFE adds 1 to EL_PN; LAT_PROBE
#     in a row: 2 blocks (IN_TIME), this frame played. C - 2 absent and C - 3 VALID: 3 (LATE: the late power-on
#     phase), C - 3's frame played. C - 2 VALID but under LAT_SAFE: 3 (TIGHT: the late phase in loop mode, where
#     C - 2 arrived 817..8,933 cycles before its call): C - 2's frame plays now (on time), and the next block, on 3,
#     finds the same frame and crossfades it (EL_PN = C + 1: pending for that block only, as STEP_SLACK below; a
#     block between that is not a good one on 3 lets it lapse). No VALID frame (no engine
#     yet, INIT's not-valid frames, another mode): no evidence, EL_PN = 0, keep probing.
#   A decision: EL_CUR, EL_WHY, EL_DECS + 1, E_SLACK_MIN / MAX unset (a read shows this choice's margin), EL_PN 0;
#     the frame it plays fades in: the output gain ramps from 0 over the block (ep_gor with A = 0: x k / 16 x Ch
#     Vol's gain; the next block starts at the full gain).
#   Decided on 2, a step up to 3 (EL_STEPS + 1, not E_UNDER: never towards the latch; the slack unset). The step's
#     block plays the frame the block before it played, as a one-block crossfade from it backwards to it forwards:
#     y[k] = y[15 - k] = s[15 - k] + k / 15 (s[k] - s[15 - k]), k = 0..7: y[0] = s[15] continues that block's last
#     sample, and y[15] = s[15] is what the next frame continues: no step in the signal at either edge.
#     STEP_MISS: C - 2 missing right after a good block (the knobs endpoint counted an under-run there): 3 at once; E_LOOPBUF
#       still holds the frame block C - 1 played (C - 3), crossfaded in this block (no second search).
#     STEP_SLACK: C - 2 VALID but in by less than LAT_STEP: it plays now (on time), 3 from the next block, which
#       finds the same frame (C + 1 - 3) and crossfades it (EL_PN = C + 1: pending; its slack min / max unset there:
#       the block before recorded its margin at 2).
#   Never down within a link run: on 3 a miss after a good block is the knobs endpoint's under-run (the latency kept). A new
#     start re-decides: the Model off the link values and back (a new session), or a call that ends in WAIT (no
#     VALID frame of this mode: the link stopped, e.g. a gap in the calls or the engine gone) sets EL_CUR = 0 and
#     the next VALID frames probe again. Latched, a flood's hold and foreign pointers are the knobs endpoint's.
#   The read: the mirror's word E_LOST carries EL_PK (fn2_layout: latency, reason, step-ups and decisions mod 256);
#     ep_mirror ORs it in after the copy, so DSP 0's own words are unchanged and DSP 1 copies it as any word.
# Registers: the knobs endpoint's set (R0-R15, I4, I5, I10, I11); R1 is also used by ep_mirror (its callers go to fn_peek or
# FN_EXIT after it). Memory written beyond the knobs endpoint's: E_BASE + EL_CUR..EL_PK, E_LOOPBUF's samples (in place).
AUTOLAT_SUBS = f"""
ep_a:                                   // (FN4) Models 4 / 5: R15 = 1 automatic (E_L = LAT_AUTO), 0 fixed
    R13 = PASS R13;
    R15 = 0;
    IF EQ R15 = R15 + 1;
    JUMP ep_m;
ep_al:                                  // (FN4) after the session test. R15 = 0: nothing. 1: R13 = EL_CUR, or (0)
    R15 = PASS R15;                     // probing: R15 = 3, R13 = 2. 2 (Model 7, automatic): EL_CUR = 3, reason
    IF EQ RTS;                          // FORCED (if not so already), R15 = 0 (the knobs endpoint's Model 7). R0, R1
    R0 = 2;
    COMP(R15, R0);
    IF EQ JUMP ep_al7;
    R13 = DM(E_BASE + EL_CUR);
    R13 = PASS R13;
    IF NE RTS;
    R15 = 3;                            // probing: C - 2 first
    R13 = 2;
    RTS;
ep_al7:
    R15 = 0;
    R0 = DM(E_BASE + EL_CUR);
    COMP(R0, R13);
    IF EQ RTS;
    DM(E_BASE + EL_CUR) = R13;
    R0 = LR_FORCED;
    DM(E_BASE + EL_WHY) = R0;
    JUMP ep_lpk;
ep_lw:                                  // (FN4) ep_w, automatic: the link is not playing: probe again. R0, R1
    R15 = PASS R15;
    IF EQ RTS;
    R0 = 0;
    DM(E_BASE + EL_PN) = R0;
    R1 = DM(E_BASE + EL_CUR);
    R1 = PASS R1;
    IF EQ RTS;
    DM(E_BASE + EL_CUR) = R0;
    JUMP ep_lpk;
ep_lpk:                                 // (FN4) EL_PK = EL_CUR << 8 | EL_WHY << 12 | (EL_STEPS mod 256) << 16 |
    R0 = DM(E_BASE + EL_DECS);          // (EL_DECS mod 256) << 24 (fn2_layout.lat_fields). R0, R1
    R0 = LSHIFT R0 BY 24;
    R1 = DM(E_BASE + EL_STEPS);
    R0 = R0 OR FDEP R1 BY 16:8;
    R1 = DM(E_BASE + EL_WHY);
    R0 = R0 OR FDEP R1 BY 12:4;
    R1 = DM(E_BASE + EL_CUR);
    R0 = R0 OR FDEP R1 BY 8:4;
    DM(E_BASE + EL_PK) = R0;
    RTS;
ep_dec:                                 // (FN4) a latency chosen: R2 = it, R0 = why, I4 = its counter (EL_DECS or
    DM(E_BASE + EL_CUR) = R2;           // EL_STEPS) + 1; the slack min / max unset, the probe count 0. R0, R1
    DM(E_BASE + EL_WHY) = R0;
    R0 = DM(0, I4);
    R0 = R0 + 1;
    DM(0, I4) = R0;
    R0 = 0;
    DM(E_BASE + E_SLACK_MIN) = R0;
    DM(E_BASE + E_SLACK_MAX) = R0;
    DM(E_BASE + EL_PN) = R0;
    JUMP ep_lpk;
ep_ag:                                  // (FN4) automatic, a VALID frame of this mode in E_LOOPBUF. R15: 1 decided,
    R0 = 3;                             // 3 probing (C - 2), 4 probing (C - 3: C - 2 absent)
    COMP(R15, R0);
    IF GT JUMP ep_ag4;
    R1 = DM(W_T0_A);                    // R1 = t0, R0 = the arrival (loads: COMP's flags kept)
    R0 = DM(E_LOOPBUF + 1);
    IF EQ JUMP ep_ap;
    R1 = R1 - R0;                       // R1 = the slack (unsigned)
ep_ad:                                  // decided. On 3: a crossfade pending (EL_PN: STEP_SLACK, TIGHT) is this block's
    R0 = 2;
    COMP(R13, R0);
    IF EQ JUMP ep_ad2;
    R0 = DM(E_BASE + EL_PN);            // (= C: set by block C - 1 for this block; anything else: none)
    COMP(R0, R11);
    IF NE JUMP ep_play;
    R0 = 0;
    DM(E_BASE + EL_PN) = R0;
    DM(E_BASE + E_SLACK_MIN) = R0;      // (the block before recorded its margin at 2)
    DM(E_BASE + E_SLACK_MAX) = R0;
    JUMP ep_xf;
ep_ag4:
    R0 = LR_LATE;                       // C - 3 while C - 2 is absent: 3 (LATE)
    R2 = 3;
ep_ag3:
    I4 = E_BASE + EL_DECS;
    CALL ep_dec;
ep_fin:
    I4 = E_LOOPBUF + 2;                 // the first block after a decision fades in: the output gain from 0
    I11 = B11;
    R0 = 0;
    R1 = DM(E_BASE + EK_GO_B);
    CALL ep_gor;
    JUMP ep_pl1;
ep_ap:                                  // probing, C - 2 VALID: in time by LAT_SAFE counts, LAT_PROBE in a row: 2
    R1 = R1 - R0;
    R0 = LAT_SAFE;
    COMPU(R1, R0);
    IF LT JUMP ep_apt;
    R0 = DM(E_BASE + EL_PN);
    R0 = R0 + 1;
    DM(E_BASE + EL_PN) = R0;
    R2 = LAT_PROBE;
    COMP(R0, R2);
    IF LT JUMP ep_psil;
    R0 = LR_INTIME;
    R2 = 2;
    JUMP ep_ag3;
ep_apt:                                 // C - 2 in, but under LAT_SAFE: 3 (TIGHT). It plays now, faded in; the next
    R0 = LR_TIGHT;                      // block (on 3) finds it again and crossfades it (EL_PN = C + 1)
    R2 = 3;
    I4 = E_BASE + EL_DECS;
    CALL ep_dec;
    R0 = R11 + 1;
    DM(E_BASE + EL_PN) = R0;
    JUMP ep_fin;
ep_psil:                                // probing, not decided yet: silent (a wait), the count kept
    R0 = DM(E_BASE + E_WAIT);
    R0 = R0 + 1;
    DM(E_BASE + E_WAIT) = R0;
    JUMP ep_w1;
ep_ad2:                                 // on 2: a slack under LAT_STEP: STEP_SLACK (this frame plays, 3 from C + 1)
    R0 = LAT_STEP;
    COMPU(R1, R0);
    IF GE JUMP ep_play;
    R0 = LR_STEP_SLACK;
    R2 = 3;
    I4 = E_BASE + EL_STEPS;
    CALL ep_dec;
    R0 = R11 + 1;
    DM(E_BASE + EL_PN) = R0;
    JUMP ep_play;
ep_p3:                                  // probing, C - 2 absent: C - 3 VALID would be the late phase
    R15 = 4;
    R13 = 3;
    JUMP ep_ring;
ep_up:                                  // STEP_MISS (from ep_under, R0 = why): 3 now; E_LOOPBUF holds C - 3's frame
    R2 = 3;
    I4 = E_BASE + EL_STEPS;
    CALL ep_dec;
ep_xf:                                  // the step's block: y[k] = y[15 - k] = s[15 - k] + k / 15 (s[k] - s[15 - k])
    I4 = E_LOOPBUF + 2;
    I5 = E_LOOPBUF + 17;
    F2 = 0.0;
    F3 = {1.0 / 15.0!r};
    LCNTR = 8, DO ep_xl UNTIL LCE;
      F0 = DM(0, I4);
      F1 = DM(0, I5);
      F0 = F0 - F1;
      F0 = F0 * F2;
      F0 = F0 + F1;
      F2 = F2 + F3, DM(I4, 1) = F0;
ep_xl: DM(I5, -1) = F0;
    JUMP ep_play;
"""


def _autolat_main():
    """the knobs endpoint's main text with the automatic latency's entry points (the subroutines: AUTOLAT_SUBS)."""
    t = _knob_main()
    t = _once(t, """    R0 = E_L_BOOT;
""", """    R0 = LAT_AUTO;                      // (FN4) the latency word: automatic
""")
    t = _once(t, """    R13 = DM(E_BASE + E_L);             // R13 = the latency in blocks
    R14 = LINK_PLAY;                    // R14 = the link mode on the wire
    COMP(R15, R14);
    IF EQ JUMP ep_m;
    R0 = LINK_PLAY3;
    COMP(R15, R0);
    IF NE JUMP ep_m5;
    R13 = 3;                            // Model 7: link play, 3 blocks (DSP 1 stays on 4)
    JUMP ep_m;
ep_m5:
    R14 = LINK_LOOP;
    COMP(R15, R14);
    IF EQ JUMP ep_m;
""", """    R13 = DM(E_BASE + E_L);             // R13 = the latency word (FN4: LAT_AUTO = automatic; 2 / 3 poked: fixed)
    R14 = LINK_PLAY;                    // R14 = the link mode on the wire
    COMP(R15, R14);
    IF EQ JUMP ep_a;
    R0 = LINK_PLAY3;
    COMP(R15, R0);
    IF NE JUMP ep_m5;
    R0 = PASS R13;                      // (FN4) R15 = 2: automatic (reported as forced), else 0
    R13 = 3;                            // Model 7: link play, 3 blocks (DSP 1 stays on 4)
    R15 = 2;
    IF NE R15 = R15 - R15;
    JUMP ep_m;
ep_m5:
    R14 = LINK_LOOP;
    COMP(R15, R14);
    IF EQ JUMP ep_a;
""")
    t = _once(t, """    DM(E_BASE + E_REASON) = R0;         // a link value after OFF: a new session, no reason yet
ep_m1:
""", """    DM(E_BASE + E_REASON) = R0;         // a link value after OFF: a new session, no reason yet
    DM(E_BASE + EL_CUR) = R0;           // (FN4) and no latency: it probes
    DM(E_BASE + EL_PN) = R0;
    CALL ep_lpk;
ep_m1:
    CALL ep_al;                         // (FN4) R13 = the automatic latency (0: probing); Model 7 reported
""")
    t = _once(t, """    IF NE JUMP ep_nv;
    I4 = E_LOOPBUF + 2;                 // a valid frame of this mode: its samples out
""", """    IF NE JUMP ep_nv;
    R15 = PASS R15;                     // (FN4) automatic: probe, decide, step up
    IF NE JUMP ep_ag;
ep_play:
    I4 = E_LOOPBUF + 2;                 // a valid frame of this mode: its samples out
""")
    t = _once(t, """    CALL ep_gout;                       // (FN3) x the output gain
    R0 = DM(E_BASE + E_GOOD);
""", """    CALL ep_gout;                       // (FN3) x the output gain
ep_pl1:
    R0 = DM(E_BASE + E_GOOD);
""")
    t = _once(t, """ep_none:
""", """ep_none:
    R0 = 3;                             // (FN4) probing and C - 2 absent: look for C - 3
    COMP(R15, R0);
    IF EQ JUMP ep_p3;
""")
    t = _once(t, """ep_w:
""", """ep_w:
    CALL ep_lw;                         // (FN4) automatic: no frame plays: the next VALID frames probe again
ep_w1:
""")
    t = _once(t, """ep_under:                               // nothing for a block after a good one: a real drop
""", """ep_under:                               // nothing for a block after a good one: a real drop
    R0 = 1;                             // (FN4) automatic on 2: a step up to 3 instead (no under-run)
    COMP(R15, R0);
    IF NE JUMP ep_u0;
    R0 = 2;
    COMP(R13, R0);
    R0 = LR_STEP_MISS;
    IF EQ JUMP ep_up;
ep_u0:
""")
    t = _once(t, """ep_mi: DM(I4, 1) = R0;
    RTS;
""", f"""ep_mi: DM(I4, 1) = R0;
    R0 = DM(E_BASE + E_LOST);           // (FN4) the wire's word E_LOST: E_LOST (at most 255) | EL_PK. R1
    R1 = MIRROR_LOST_MAX;
    COMPU(R0, R1);
    IF GT R0 = PASS R1;
    R1 = DM(E_BASE + EL_PK);
    R0 = R0 OR R1;
    DM({L.E_LOST - L.MIRROR_N}, I4) = R0;
    RTS;
""")
    t = _once(t, "EP0_MAIN_END:\n", AUTOLAT_SUBS + "EP0_MAIN_END:\n")
    return t


def _autolat_equs():
    v = {n: k for k, n in L.EL_NAMES.items()}
    v.update({n: getattr(L, n) for n in dir(L) if n.startswith("LR_") and isinstance(getattr(L, n), int)})
    v.update(LAT_AUTO=L.LAT_AUTO, LAT_PROBE=L.LAT_PROBE, LAT_SAFE=L.LAT_SAFE, LAT_STEP=L.LAT_STEP,
             MIRROR_LOST_MAX=L.MIRROR_LOST_MAX)
    return "".join(f".equ {k}, {x:#x}\n" for k, x in v.items())


FIXB_OLD = """    DM(E_BASE + E_NOTVALID) = R0;
    JUMP ep_w;
"""
FIXB_NEW = """    DM(E_BASE + E_NOTVALID) = R0;
    R0 = 0;                             // (FN5, fix B) DSP 1 restarted (INIT / HOLD): not a run of drops
    DM(E_BASE + E_RUN_UNDER) = R0;
    JUMP ep_w;
"""


def ep0_parts(knobs=False, autolat=False, fixb=False):
    """(EP0 text, EP0 equs) for the image: knobs=False is the base endpoint (EP0_TEXT_FN2, EP0_EQUS_FN2,
    unchanged), knobs=True the knobs endpoint's (the level knobs), knobs=True with autolat=True the automatic-latency endpoint's (the knobs + the
    automatic latency), and with fixb=True the fix-B endpoint's (the automatic-latency endpoint's + fix B in ep_nv). The entry label is EP0_ENTRY in
    all four."""
    assert knobs or not autolat, "the automatic latency is built on the knobs endpoint (knobs=True)"
    assert autolat or not fixb, "fix B is built on the automatic-latency endpoint (autolat=True)"
    if not knobs:
        return EP0_TEXT_FN2, EP0_EQUS_FN2
    if not autolat:
        return _knob_main() + hook_text() + "EP0_END:\n", EP0_EQUS_FN2 + _knob_equs()
    text = _autolat_main()
    if fixb:
        text = _once(text, FIXB_OLD, FIXB_NEW)
    return text + hook_text() + "EP0_END:\n", EP0_EQUS_FN2 + _knob_equs() + _autolat_equs()


EP0_TEXT_FN2, EP0_EQUS_FN2 = EP0_TEXT, EP0_EQUS       # (kept: EP0_TEXT / EP0_EQUS follow the environment below)
EP0_TEXT_FN3, EP0_EQUS_FN3 = ep0_parts(True)
EP0_TEXT_FN4, EP0_EQUS_FN4 = ep0_parts(True, True)
EP0_TEXT_FN5, EP0_EQUS_FN5 = ep0_parts(True, True, True)
# The environment when nam_full2_floor is imported (it binds fn2_ep.EP0_TEXT / EP0_EQUS then): NAM_EP_AUTOLAT=1:
# the automatic-latency endpoint (with NAM_EP_FIXB=1 too: the fix-B endpoint's); else NAM_EP_KNOBS=1: the knobs endpoint's; neither: the base endpoint's, byte
# for byte. KNOBS: the endpoint has the knobs (the knobs, automatic-latency or fix-B endpoint); AUTOLAT: the automatic latency (the automatic-latency or fix-B endpoint);
# FIXB: fix B (the fix-B endpoint).
AUTOLAT = os.environ.get("NAM_EP_AUTOLAT") == "1"
KNOBS = os.environ.get("NAM_EP_KNOBS") == "1" or AUTOLAT
FIXB = os.environ.get("NAM_EP_FIXB") == "1"
assert AUTOLAT or not FIXB, "NAM_EP_FIXB=1 needs NAM_EP_AUTOLAT=1"
if FIXB:
    EP0_TEXT, EP0_EQUS = EP0_TEXT_FN5, EP0_EQUS_FN5
elif AUTOLAT:
    EP0_TEXT, EP0_EQUS = EP0_TEXT_FN4, EP0_EQUS_FN4
elif KNOBS:
    EP0_TEXT, EP0_EQUS = EP0_TEXT_FN3, EP0_EQUS_FN3
