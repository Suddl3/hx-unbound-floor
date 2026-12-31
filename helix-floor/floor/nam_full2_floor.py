#!/usr/bin/env python3
"""The Full kernel: nam_full_floor's (whose source text this module composes with asserted replacements; that file is
not edited) plus the round trip DSP 0 -> DSP 1 -> DSP 0 inside path 1. Addresses: fn2_layout.

One kernel, the same "NAM A2 Full" block on both paths (fn2_layout's MODEL KNOB table):
  path 2 (DSP 1, role 1)  Model 2 / 3 exactly as FULLNAM1. Model 4 (link play) / 5 (loop test): LK1_PRE's gate; open:
                          the NAM's input is forward channel 44 and its output the return frame (4), or channel 44
                          goes back unchanged (5); path 2's own input passes through. LK1_POST sends the frame.
  path 1 (DSP 0, role 0)  the endpoint EP0_ENTRY: Model 4 / 7 / 5 sends its input on channel 44 and plays the frame
                          DSP 1 returned for the block E_L (2; Model 7: 3) blocks ago; any other value: FULLNAM1's
                          role-0 path (pass-through, or the reader). The release kernel (NAM_AFB, the debug overlay
                          unset: fn6c_tone.apply_release_decode) takes every Model 1..128 as 4 (Model = slot); Model 0
                          there plays the built-in blank table (silent).

Changes to FULLNAM1's text (each old text asserted to occur once):
  fn_role     first `R2 = PASS R2; IF EQ JUMP EP0_ENTRY;` (the role word exactly 0; R0 = the decoded Model).
  FN_GUARD    the Model test's `R0 = DM(FN_BASE + S_MODEL);` becomes `CALL LK1_PRE;` (R0 = the model to act on).
  FN_EXIT     `CALL LK1_POST;` after the L registers are zeroed, before the restores (S_CYC_LAST and the self-check
              are taken before it: LIMIT means what it meant in FULLNAM1).
  reader      READER2_N instructions after fn_peek (FULLNAM1's + 1), ending with pk_no; KCODE2: the POKE run
              (POKE2_N), FN_DMA_ABORT, the pk_tgt run (PK_TGT_N), and LK1_PRE's loop-test tail lk_loop
              (LKA is full). Release build: each run `JUMP pk_no;` and NOPs (nam_full_floor.carve_fill); with the
              debug overlay (fn_overlay): its reader with the target test, its POKE and pk_tgt texts.
  equs        PDATA, FN_VERSION (2); the model table's deadline words are fn2_layout.DL (model_table()).

LK1_PRE (LKA; role 1, CALLed by FN_GUARD in SISD, L0-L5 / L8-L12 = 0; keeps R12, the guard's reason; uses R0-R6,
I4, I5, I10, I11; returns R0):
  1. W_LINK = S_LK_MODE = 0.
  2. P = *DM FWD_RX_PTR; P != 0 and P[47 x 16] = EPM_MAGIC: 16 words to MIRROR.
  3. Model not 4 / 5: S_LK_RUN = 0, R0 = the Model (FULLNAM1's path).
  4. The gate (ALUSAT cleared: the echo step wraps): P != 0 and P[46 x 16] = MARKER, else S_LK_NOMARK + 1;
     P[46 x 16 + 1] = the Model, else S_LK_MISMATCH + 1 (both: run = 0); echo = P[45 x 16], step = echo - W_LK_PREV,
     W_LK_PREV = echo; run < SYNC_RUN: step 1 -> run + 1, else run = 0; in sync: step 1..ECHO_WINDOW keeps it, else
     run = 0; run < SYNC_RUN: S_LK_NOSYNC + 1. Any failure: R0 = 0 (FN_STANDBY follows; nothing is sent).
  5. Open: S_LK_ECHO = echo, W_LINK = S_LK_MODE = the Model, W_LK_B0 = S_BLOCKS.
     Model 4: path 2's input copied to the stock output; B10 = P + 44 x 16 (the kernel's input); G_OUTP = SEND_BUF + 5
     (every output path, the silent ones too, writes the frame's samples); R0 = PLAY_SLOT.
     Model 5: channel 44 copied to SEND_BUF + 5; R0 = 0 (the standby path passes path 2 through).
LK1_POST (LKA + LKB: the frame and the sent-frame counters in LKA, the link test, the LP1 start and the refusal
  counters in LKB; CALLed by FN_EXIT on every call; any R / S / I4 / I5 register is free there: the restores
  follow). PEYEN and ALUSAT cleared first (FN_EXIT restores MODE1). Role != 1 or W_LINK = 0: RTS. Else the header
  {3, S_LK_SEQ + 1, S_LK_ECHO, mode | FL_VALID} (VALID: mode 5, or S_BLOCKS advanced in this call: a PLAY block
  passed its output check), the checksum (t2_layout.frame_csum); then LKB with interrupts off (IRQ_OFF / irq_back):
  DM 0xC7494 must be STOCK_LP1START, else S_LK_NOSTART + 1; TX_FREE > 0, then - 1, else S_LK_BUSY + 1; the LP1
  start exactly as the link sender's (LP1_ARG, LP1_CB_PTR, LCTL1 0x49 / 0x9, IILB1, IMLB1, CLB1, LCTL1 0x44B / 0x40B); then the
  counters: S_LK_SEQ, S_LK_SENT + 1, S_LK_VALID + VALID, S_LK_SCYC_MAX = max(send EMUCLK - t0). W_LINK = 0. Both
  EP DMA channels are off at FN_EXIT, so the link DMA never runs beside an EP chain.

EP0 (DSP 0 only): fn2_ep.py's text (EP0_ENTRY, ep_rx_cb, ep_rearm; its docstring has the steps). Without that module
the section is a stub that is FULLNAM1's role-0 path (the image checks refuse to build with it).

FN6a (NAM_FN6A=1 in the environment at import; build_floor2.py --full, C1 / C2):
the source is composed by fn6a_island.compose() (the island module owns the text): the PATCH section is HV0..HV5 +
the island (not the 8 vectors), the unhook follows EP0's text in EP0's section (UNHOOK = EP0_END), the island's span
data is a dm section, plus one dm word SENT = K_F (A3: image F = the power-on words). K_F / K_L come from
fn6a_images.fn6a_kinds(the model table's end) (B4: kind_codes() after image L's tables). The registry entry
(stage_kernel's record word 5) is ISLAND (registry_entry()). Per-variant asserts: PATCH = the island's count (max
fn6a_island.code_room()), the DM sections state / model table / island data / SENT, KCODE2 <= KCODE2_MAX_FN6A (118).
Without NAM_FN6A the module is FULLNAM2..5's, byte for byte.

FN6b (NAM_FN6B=1 as well: FN6B_KERNEL_ENV = FN6A_KERNEL_ENV + NAM_FN6B=1; C1 / C2, route B): the source is composed by fn6b_island.compose() instead
(route B): the PATCH section is the FN6b island alone (99 of code_room() 100; HV0..HV5 freed), the six `CALL HVk` in
KCODE become `FN6B_HVNOPk: NOP` (both DSPs; the labels change no word), the unhook as FN6a's, the island's span data is
8 words (GROWK = K_F0L14, then FN6a's MODE = K_F / TCB0), SENT = K_F as FN6a. Kinds: fn6b_kinds() (K_F / K_L as FN6a,
K_F0L14 = K_L + CHAIN_SLOT, K_F0L13 = fn6b_island.K_F0L13_B1, fn6b_images' 0x2A2077: no kernel word depends on it). The
head test jumps to fn6b_island.F0L_DISP (0x92640). Record word 5 = ISLAND = PATCH_PM (C2). Per-variant asserts:
PATCH = the island's count and labels, no HVk label, the six NOP words (hv_nop_check), the head
test's encoded target (check_f0l_disp), the DM sections state / model table / the 8 span words / SENT. Without
NAM_FN6B the module is FN6a's (and FULLNAM2..5's), byte for byte.

FN6c (NAM_FN6C=1 as well: FN6C_KERNEL_ENV = FN6B_KERNEL_ENV + NAM_FN6C=1 + the DSP switches below; 1.2, 1.3, 1.6, C1 / C2):
FN6b's composition, then
  NAM_NO_POKE     fn6c_tone.apply_no_poke: the reader's dispatch (KCODE 0xE4CEA) to pk_no, POKE's 82 instructions in
                  KCODE2 -> NOPs (FN_DMA_ABORT stays 0xE44B6)                                         needs NAM_FN6C
  NAM_TONE        fn6c_tone.apply_tone: ep_tone at 0xE4464 in that hole (EQ_TAB = the model table's end, tables_base
                  + len(model_table()) = 0x29B495 in the stage build), ep_gout's two RTS -> JUMP ep_tone
                                                                                                 needs NAM_NO_POKE
  NAM_FLOOD_RIDE  fn6c_tone.apply_flood_ride: F1, the hold out, 14 NOPs of EP0 room; and (after Polarity)
                  fn6c_tone.apply_latch_exit: ep_m's latched branch to ep_lx, 10 of those NOPs: a latch lasts
                  LX_CALLS EP0 calls (about 2 s), then a new session                             needs NAM_FN6C
  NAM_POLARITY    fn6c_tone.apply_polarity: 3 ep_knob instructions from that room               needs NAM_FLOOD_RIDE
  NAM_AFB         MODEL_AT / MODEL_RNG / MODEL_ITEMS / MODEL_END (the 8 sites in FN_INIT) take MODEL_BASE = 0x12E2FFC
                  (DSP 1's cache reserve); tables_base, the model table's DM section (Blob 0), fn6a_kinds /
                  fn6b_kinds and EQ_TAB stay tables_base's. The ARM half (nam_afb, fullnam_lock's HOLD) reads the
                  same variable. And fn6c_tone.apply_trip_hold: FN_TRIP's `R6 = LATCH_HOLD;` loads TRIP_HOLD
                  (HOLD_CALLS << 2): DSP 1's trip latch (LATCH_TRIPS trips in a row) holds 5,740 calls and then
                  re-inits, so a latch left by the last push of a Model sweep ends by itself; and
                  fn6c_tone.apply_trip_cap: a second latch with no link resync (S_LK_NOSYNC) since the first is the long
                  latch (LATCH_HOLD: until a Model move or a resync); fn_cap's CAP_N words after FN_HOOK_END, in
                  KCODE's reserve (no label moves); and in the release kernel (NAM_FN_OVERLAY unset) with the EP0
                  switches, fn6c_tone.apply_release_decode: EP0's first decode `COMP(R15, R14);` -> `COMP(R14,
                  R14);`, every path 1 Model plays as Model 4 (Model = slot), one EP0 word; and with it
                  fn6c_tone.apply_restart: a change of capture without a pop (EP0's main text only)   needs NAM_FN6C
The transforms run in that order on kernel_src()'s FN6b text (fn6c_tone.apply; apply_trip_hold and apply_trip_cap
first, under NAM_AFB). build() asserts per switch: the six PM sections exactly fn6c_tone.SECTIONS' sizes (KCODE
fn6c_tone.KCODE_N + CAP_N = 1,399 under NAM_AFB: fn_cap after FN_HOOK_END), every fn6c_tone.PINS label where FN6b has
it and no other KCODE label moved, the KCODE2 pad / EP0 room, and the words that differ from FN6b's (assembled in the
same process, every switch off) are exactly KCODE2 / the dispatch word / EP0 / the 8 MODEL_* sites, FN_TRIP's hold
word, the cap's CALL and fn_cap's words (new, past FN6b's KCODE) as switched (fn6c_diff). fn6c_diff({switch: bool}) gives those words for
I1 / G2 (PM instruction addresses and Entry 2's normal words). Every switch reads "1" or is off; a switch whose Needs are off
fails at import. In the FN6a pins / HV stages (FN6A_PINS_CHILD=1, which build FN6a's kernel for its addresses) every
FN6c switch is off. Without NAM_FN6C (and with it but every DSP switch off) the module is FN6b's, byte for byte (the debug
kernel, NAM_FN_OVERLAY set, also records the island's poll: fn6b_island.apply_poll_record, one PATCH word).

usage: imported by stage_model / stage_kernel (NAM_KERNEL=nam_full2_floor; build_floor2.py --full);
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_full_floor as K  # noqa: E402
from nam_full_floor import *  # noqa: E402,F401,F403
import fn2_layout as L  # noqa: E402
import fn_irq  # noqa: E402
import t2_layout as tl  # noqa: E402

nf, nm, sasm = K.nf, K.nm, K.sasm
FN6A = os.environ.get("NAM_FN6A") == "1"     # FN6a: the island + unhook composition (fn6a_island.compose)
FN6B = os.environ.get("NAM_FN6B") == "1"     # FN6b: fn6b_island.compose (route B) in place of fn6a_island's
assert FN6A or not FN6B, "NAM_FN6B=1 needs NAM_FN6A=1 (FN6B_KERNEL_ENV = FN6A_KERNEL_ENV + NAM_FN6B=1)"
if FN6A:
    import fn6a_island as FI  # noqa: E402
if FN6B:
    import fn6b_island as BI  # noqa: E402  (pins-free; never fn6b_f0l / fn6b_images here: the relink conflict)
# fn6a_island's pins stage and fn6b_island's HV stage (FN6A_PINS_CHILD=1) build FN6a's kernel for its addresses; they
# strip NAM_EP_* / NAM_FN6A* (fn6b_island.pins() holds NAM_FN6B* out; the HV stage strips NAM_FN6*) but not the
# switches below, which an FN6c build's environment holds: there the FN6c switches are off (FN6c keeps every pin, PINS)
PINS_CHILD = os.environ.get("FN6A_PINS_CHILD") == "1"
FN6C = os.environ.get("NAM_FN6C") == "1" and not PINS_CHILD  # FN6c: the DSP switches (FN6C_SWITCHES) on FN6b's
assert FN6B or not FN6C, "NAM_FN6C=1 needs NAM_FN6B=1 (FN6C_KERNEL_ENV = FN6B_KERNEL_ENV + NAM_FN6C=1 + the switches)"
FN6C_SWITCHES = (("no_poke", "NAM_NO_POKE", "fn6c"), ("tone", "NAM_TONE", "no_poke"),
                 ("flood_ride", "NAM_FLOOD_RIDE", "fn6c"), ("polarity", "NAM_POLARITY", "flood_ride"),
                 ("afb", "NAM_AFB", "fn6c"))
"""(switch, its environment variable, the switch it needs); fn6c_tone.apply's order."""
FN6C_ENV_NAMES = ("NAM_FN6C",) + tuple(e for _, e, _ in FN6C_SWITCHES)
MODEL_BASE = 0x12E2FFC                   # NAM_AFB: the model table INIT reads (DSP 1's cache reserve, 0x3500 words)
MODEL_RESERVE_END = 0x12E64FC            # the reserve's end (cache offset 0x3FCB00 + 0x3500 words)


def check_needs(sw, fn6c=True):
    """Asserts the Needs column for a switch dict {name: bool} (fn6c: NAM_FN6C itself)."""
    have = dict(sw, fn6c=fn6c)
    for name, env, need in FN6C_SWITCHES:
        envn = dict((n, e) for n, e, _ in FN6C_SWITCHES).get(need, "NAM_FN6C")
        assert not have.get(name) or have[need], f"{env}=1 needs {envn}=1"
    return True


FN6C_SW = {name: os.environ.get(env) == "1" and not PINS_CHILD for name, env, _ in FN6C_SWITCHES}
check_needs(FN6C_SW, FN6C)               # (at import, as NAM_FN6B's: a stray switch never builds silently)
REGIONS3 = dict(L.REGIONS)
MAP, SAVE, GLOB, IO = K.MAP, K.SAVE, K.GLOB, K.IO
FN_VERSION = L.FN_VERSION
KCODE_NEW = 4                            # instructions this module adds to FULLNAM1's R1 run
_TABLES = {}


def _once(text, old, new):
    assert text.count(old) == 1, f"expected once: {old!r}"
    return text.replace(old, new)


def model_table(w=None):
    """FULLNAM1's model table with the deadline words (the 24-word copy item to W_DL) replaced by fn2_layout.DL
    and the sum redone. Same length, same items otherwise."""
    key = None if w is None else id(w)
    if key not in _TABLES:
        tab = K.model_table(w)
        k, hit = K.ITEMS_OFF, []
        while k < len(tab):
            h, n = tab[k], tab[k + 1]
            if not h & K.F_FILL:
                if (h >> 20 & 3, h & 0xFFFFF, n) == (K.SEL_ABS, K.W_DL, len(L.DL)):
                    hit.append(k + 2)
                k += n
            k += 2
        assert len(hit) == 1 and tab[hit[0]:hit[0] + 24] == [d & K.M32 for d in K.L.DL], "the W_DL item moved"
        tab[hit[0]:hit[0] + 24] = [d & K.M32 for d in L.DL]
        tab[2] = sum(tab[K.MODEL_HDR:]) & K.M32
        _TABLES[key] = tab
    return list(_TABLES[key])


def model_equs(base, tb, mb):
    """K.equs' four MODEL_* lines (tables_base tb's) moved to the model base mb (NAM_AFB); the rest unchanged."""
    n = len(model_table())
    for name, off in (("MODEL_AT", 0), ("MODEL_RNG", K.MODEL_HDR), ("MODEL_ITEMS", K.ITEMS_OFF), ("MODEL_END", n)):
        base = _once(base, f".equ {name}, {tb + off:#x}\n", f".equ {name}, {mb + off:#x}\n")
    return base


def equs(tables_base=None, model_base=None):
    """The kernel's equates; model_base (NAM_AFB): the model table INIT reads, in place of tables_base's."""
    tb = nf.FLOOR_DDR2 if tables_base is None else tables_base
    base = K.equs(tb)
    if model_base is not None:
        base = model_equs(base, tb, model_base)
    base = _once(base, f".equ PDATA, {K.L.PDATA:#x}\n", f".equ PDATA, {L.PDATA:#x}\n")
    base = _once(base, f".equ FN_VERSION, {K.FN_VERSION:#x}\n", f".equ FN_VERSION, {FN_VERSION:#x}\n")
    v = dict(IRPTEN=fn_irq.IRPTEN, SKIPPED=L.SKIPPED,
             # the links (t2_layout)
             HSCR=L.E_HSCR, RX_BUF=tl.RX_BUF, FRAME_TYPE3=tl.FRAME_TYPE3, FRAME_WORDS=tl.FRAME_WORDS,
             RING_MASK=L.RING_N - 1, RING_W=L.RING_W, RING_SPAN=L.RING_N * L.RING_W, RING_N=L.RING_N,
             STOCK_CB=tl.STOCK_CB, STOCK_REARM=tl.STOCK_REARM, LP0_REARM_PTR=tl.LP0_REARM_PTR,
             LP0_CB_PTR=tl.LP0_CB_PTR, LCTL0=tl.LCTL0, IILB0=tl.IILB0, IMLB0=tl.IMLB0, CLB0=tl.CLB0,
             LCTL1=tl.LCTL1, IILB1=tl.IILB1, IMLB1=tl.IMLB1, CLB1=tl.CLB1, LINK_OBJ=tl.LINK_OBJ, TX_FREE=tl.TX_FREE,
             LP1_FN_PTR=tl.LP1_FN_PTR, STOCK_LP1START=tl.STOCK_LP1START, LP1_ARG=tl.LP1_ARG,
             LP1_CB_PTR=tl.LP1_CB_PTR, STOCK_TXDONE=tl.STOCK_TXDONE, REVPID=tl.REVPID,
             FWD_TX_PTR=L.FWD_TX_PTR, FWD_RX_PTR=L.FWD_RX_PTR, OFF_AUDIO=16 * L.CH_AUDIO, OFF_ECHO=16 * L.CH_ECHO,
             OFF_MARK=16 * L.CH_MARK, OFF_MIRROR=16 * L.CH_MIRROR, MARKER=L.MARKER, EPM_MAGIC=L.EPM_MAGIC,
             SYNC_RUN=L.SYNC_RUN, ECHO_WIN1=L.ECHO_WINDOW - 1, FL_VALID=L.FL_VALID, FL_MASK=L.FL_MASK,
             LINK_PLAY=L.LINK_PLAY, LINK_LOOP=L.LINK_LOOP, LINK_PLAY3=L.LINK_PLAY3,
             SEND_BUF=L.SEND_BUF, MIRROR=L.MIRROR, W_LINK_A=L.W_LINK, W_LK_PREV_A=L.W_LK_PREV, W_LK_B0_A=L.W_LK_B0,
             # DSP 0's endpoint
             E_BASE=L.E_BASE, E_WORDS=L.E_WORDS, E_RING=L.E_RING, E_RING_E1=L.E_RING + 1, E_LOOPBUF=L.E_LOOPBUF,
             E_DATA_WORDS=L.E_DATA_END - L.E_RING, ARM_LAST=L.ARM_BLOCKS - 1, LATCH_UNDER=L.LATCH_UNDER,
             LATCH_WINDOW=L.LATCH_WINDOW, FLOOD_HOLD=L.FLOOD_HOLD, FLOOD_MAX=L.FLOOD_MAX, E_L_BOOT=L.E_L_BOOT)
    v.update({n: getattr(tl, n) for n in dir(tl) if n.startswith("FR_")})
    v.update({n: getattr(L, n) for n in L.LK_NAMES})
    v.update({n: k for k, n in L.E_NAMES.items()})
    v.update({n: getattr(L, n) for n in dir(L) if n.startswith(("ES_", "ER_")) and isinstance(getattr(L, n), int)})
    have = set(re.findall(r"^\.equ (\w+),", base, re.M))
    assert not have & set(v), sorted(have & set(v))
    base += "".join(f".equ {k}, {x:#x}\n" for k, x in v.items())
    return base + ep_equs(base)


# ---- FULLNAM1's text with the four changes in R1 and the two in KCODE2
PASS2 = _once(K.PASS, "fn_role:\n",
              "fn_role:\n    R2 = PASS R2;                       // the role word exactly 0 (DSP 0): the endpoint\n"
              "    IF EQ JUMP EP0_ENTRY;               // (R0 = the decoded Model knob)\n")
T4_2 = _once(K.T4, "    R0 = DM(FN_BASE + S_MODEL);\n    R1 = PLAY_SLOT;\n",
             "    CALL LK1_PRE;                       // R0 = the model to act on (FULLNAM2: the link gate)\n"
             "    R1 = PLAY_SLOT;\n")
EXIT2 = _once(K.EXIT, f"    {K.L_ZERO_EXIT[-1]} = 0;\n",
              f"    {K.L_ZERO_EXIT[-1]} = 0;\n    CALL LK1_POST;                      // FULLNAM2: the return frame (role 1, gate open)\n")
PK_TGT_N = 9                             # the pk_tgt run (KCODE2, after FN_DMA_ABORT)
POKE2_N = K.POKE_N + 4                   # the POKE run: FULLNAM1's + the role test on word 5
READER2_N = K.READER_N + 1               # the reader's run: FULLNAM1's + the target test's jump


def pk_tgt_text(debug=K.DEBUG):
    """The pk_tgt run (PK_TGT_N instructions from the label pk_tgt): the overlay's reader target test (debug), else
    nam_full_floor.carve_fill."""
    t = K.DK.PK_TGT if debug else "\n" + K.carve_fill(PK_TGT_N, "pk_tgt:\n")
    assert "pk_tgt:\n" in t and K.n_instr(t) == PK_TGT_N, f"the pk_tgt run is {K.n_instr(t)} instructions, not {PK_TGT_N}"
    return t


def poke2_text(debug=K.DEBUG):
    """The POKE run (POKE2_N instructions from KCODE2_PM, the label pk_pk first): the overlay's FULLNAM2 POKE (the
    role test on word 5, the patch range to fn2_layout's) in the debug build, else nam_full_floor.carve_fill."""
    t = K.DK.poke2(K.L, L) if debug else K.carve_fill(POKE2_N, "pk_pk:\n") + "\n"
    assert t.startswith("pk_pk:\n") and K.n_instr(t) == POKE2_N, \
        f"the POKE run is {K.n_instr(t)} instructions, not {POKE2_N}"
    return t


LK_LOOP = """
// LK1_PRE's loop-test tail (LKA is full): R1 = the address of forward channel 44; RTS to FN_GUARD with R0 = 0
lk_loop:                                // loop test: channel 44 back unchanged; the standby path follows
    I4 = R1;
    I5 = SEND_BUF + FR_SAMPLES;
    LCNTR = 16, DO lk_lc UNTIL LCE;
      R0 = DM(I4, 1);
lk_lc: DM(I5, 1) = R0;
    R0 = 0;
    RTS;
"""
KCODE2_2 = poke2_text() + K.DMA_ABORT + pk_tgt_text() + LK_LOOP


def reader_text(debug=K.DEBUG):
    """The reader's run (READER2_N instructions after fn_peek, ending with pk_no): FULLNAM1's reader with the target
    test once both magic words match (the overlay's, debug), else nam_full_floor.carve_fill."""
    t = K.DK.reader2(K.reader_text(True)) if debug else K.carve_fill(READER2_N, tail="pk_no:\n")
    assert t.rstrip().endswith("pk_no:") and K.n_instr(t) == READER2_N, \
        f"the reader's run is {K.n_instr(t)} instructions, not {READER2_N}"
    return t


def peek_src():
    return reader_text()


IRQ_OFF = fn_irq.IRQ_OFF
irq_back = fn_irq.irq_back

# ---- LKA (Block 0, R3'): LK1_PRE, LK1_POST's frame and its sent-frame counters
LKA = f"""
LK1_PRE:                                // role 1, from FN_GUARD: R0 = the model to act on. Keeps R12.
    R0 = 0;
    DM(W_LINK_A) = R0;
    DM(FN_BASE + S_LK_MODE) = R0;
    R2 = DM(FWD_RX_PTR);                // P: this block's forward payload (0: none)
    R2 = PASS R2;
    IF EQ JUMP lk_m;
    R0 = OFF_MIRROR;                    // channel 47: DSP 0's endpoint words, if its magic is there
    R0 = R0 + R2;
    I4 = R0;
    R0 = DM(0, I4);
    R1 = EPM_MAGIC;
    COMP(R0, R1);
    IF NE JUMP lk_m;
    I5 = MIRROR;
    LCNTR = 16, DO lk_mc UNTIL LCE;
      R0 = DM(I4, 1);
lk_mc: DM(I5, 1) = R0;
lk_m:
    R3 = DM(FN_BASE + S_MODEL);
    R0 = LINK_PLAY;
    COMP(R3, R0);
    IF EQ JUMP lk_gate;
    R0 = LINK_LOOP;
    COMP(R3, R0);
    IF EQ JUMP lk_gate;
    R0 = 0;                             // not a link value: FULLNAM1's path
    DM(FN_BASE + S_LK_RUN) = R0;
    R0 = PASS R3;
    RTS;
lk_gate:                                // R3 = the Model (4 / 5), R2 = P
    BIT CLR MODE1 ALUSAT;               // the echo step wraps (FN_EXIT restores MODE1)
    I5 = FN_BASE + S_LK_NOMARK;
    R2 = PASS R2;
    IF EQ JUMP lk_bad;
    R0 = OFF_MARK;
    R0 = R0 + R2;
    I4 = R0;
    R0 = DM(0, I4);
    R1 = MARKER;
    COMP(R0, R1);
    IF NE JUMP lk_bad;
    I5 = FN_BASE + S_LK_MISMATCH;
    R0 = DM(1, I4);
    COMP(R0, R3);
    IF NE JUMP lk_bad;
    R0 = OFF_ECHO;
    R0 = R0 + R2;
    I4 = R0;
    R4 = DM(0, I4);                     // the echo: DSP 0's block counter
    R1 = DM(W_LK_PREV_A);
    DM(W_LK_PREV_A) = R4;
    R1 = R4 - R1;                       // the step
    R5 = DM(FN_BASE + S_LK_RUN);
    R6 = SYNC_RUN;
    COMP(R5, R6);
    IF GE JUMP lk_in;
    R0 = 1;                             // getting in sync: SYNC_RUN steps of exactly 1 in a row
    COMP(R1, R0);
    IF NE JUMP lk_r0;
    R5 = R5 + 1;
    JUMP lk_rs;
lk_in:                                  // in sync: 1..ECHO_WINDOW ahead keeps it (a skipped block costs no resync)
    R1 = R1 - 1;
    R0 = ECHO_WIN1;
    COMPU(R0, R1);
    IF GE JUMP lk_rs;
lk_r0:
    R5 = 0;
lk_rs:
    DM(FN_BASE + S_LK_RUN) = R5;
    COMP(R5, R6);
    IF GE JUMP lk_open;
    I5 = FN_BASE + S_LK_NOSYNC;
    JUMP lk_cnt;
lk_bad:                                 // no marker / another mode: the run ends
    R0 = 0;
    DM(FN_BASE + S_LK_RUN) = R0;
lk_cnt:                                 // the gate is closed: counted (I5), standby, nothing sent
    R0 = DM(0, I5);
    R0 = R0 + 1;
    DM(0, I5) = R0;
    R0 = 0;
    RTS;
lk_open:
    DM(FN_BASE + S_LK_ECHO) = R4;
    DM(W_LINK_A) = R3;
    DM(FN_BASE + S_LK_MODE) = R3;
    R0 = DM(FN_BASE + S_BLOCKS);
    DM(W_LK_B0_A) = R0;
    R1 = OFF_AUDIO;
    R1 = R1 + R2;                       // channel 44: the endpoint's 16 input samples
    R0 = LINK_LOOP;
    COMP(R3, R0);
    IF EQ JUMP lk_loop;
    I10 = B10;                          // link play: path 2's input to the stock output (path 2 passes through)
    I11 = B11;
    LCNTR = 16, DO lk_pt UNTIL LCE;
      R0 = PM(I10, M9);
lk_pt: PM(I11, M9) = R0;
    B10 = R1;                           // the kernel's input: channel 44 (fn_cin reads through B10)
    R0 = SEND_BUF + FR_SAMPLES;
    DM(G_OUTP_A) = R0;                  // its output, and every silent path's zeros: the frame's samples
    R0 = PLAY_SLOT;
    RTS;

LK1_POST:                               // from FN_EXIT, every call: the return frame if this call's gate was open
    BIT CLR MODE1 PEYEN | ALUSAT;       // (SISD, sums wrap; FN_EXIT restores MODE1)
    R0 = DM(ROLE);
    R1 = 1;
    COMP(R0, R1);
    IF NE RTS;                          // DSP 0: never (its W_LINK word is the endpoint's)
    R15 = DM(W_LINK_A);
    R15 = PASS R15;
    IF EQ RTS;
    R4 = DM(FN_BASE + S_LK_SEQ);
    R4 = R4 + 1;                        // seq
    R11 = DM(FN_BASE + S_LK_ECHO);
    R14 = FL_VALID;                     // VALID: loop audio, or a PLAY block completed in this call
    R0 = LINK_LOOP;
    COMP(R15, R0);
    IF EQ JUMP lp_v;
    R0 = DM(FN_BASE + S_BLOCKS);
    R1 = DM(W_LK_B0_A);
    COMP(R0, R1);
    IF EQ R14 = R14 - R14;
lp_v:
    R3 = R14 OR R15;                    // flags: the mode | VALID
    R0 = FRAME_TYPE3;
    DM(SEND_BUF + FR_TYPE) = R0;
    DM(SEND_BUF + FR_SEQ) = R4;
    DM(SEND_BUF + FR_ECHO) = R11;
    DM(SEND_BUF + FR_FLAGS) = R3;
    R2 = R4 + R11;
    R2 = R2 + R3;                       // the checksum (t2_layout.frame_csum)
    I4 = SEND_BUF + FR_SAMPLES;
    LCNTR = 16, DO lp_cs UNTIL LCE;
      R0 = DM(I4, 1);
lp_cs: R2 = R2 + R0;
    DM(SEND_BUF + FR_CSUM) = R2;
    JUMP LK1_POST2;                     // (LKB) the link test, the LP1 start; a frame sent: back at lp_sent
lp_sent:                                // R3 = EMUCLK at the send, R4 = seq, R14 = VALID
    DM(FN_BASE + S_LK_SEQ) = R4;
    R0 = DM(FN_BASE + S_LK_SENT);
    R0 = R0 + 1;
    DM(FN_BASE + S_LK_SENT) = R0;
    R14 = PASS R14;
    IF EQ JUMP lp_t;
    R0 = DM(FN_BASE + S_LK_VALID);
    R0 = R0 + 1;
    DM(FN_BASE + S_LK_VALID) = R0;
lp_t:
    R1 = DM(W_T0_A);
    R3 = R3 - R1;                       // cycles from the kernel's entry to the send
    R0 = DM(FN_BASE + S_LK_SCYC_MAX);
    R0 = MAX(R0, R3);
    DM(FN_BASE + S_LK_SCYC_MAX) = R0;
    RTS;
LKA_END:
"""

# ---- LKB (Block 3, R1's free tail): LK1_POST's link test, LP1 start and refusal counters
LKB = f"""
LK1_POST2:                              // the link, interrupts off: stock's LP1 re-start installed (read only), the
    R6 = 2;                             // free transmit slot taken, LP1 started as sw:00177a68 (the link sender)
{IRQ_OFF}    R0 = DM(LP1_FN_PTR);                // sw:00177a68 only after stock's first LP1 send
    R1 = STOCK_LP1START;
    COMP(R0, R1);
    IF NE JUMP lp_tk;
    R6 = 0;
    R0 = DM(TX_FREE);
    R0 = PASS R0;
    IF LE JUMP lp_tk;                   // (signed, as stock's sw:00174afa)
    R0 = R0 - 1;
    DM(TX_FREE) = R0;
    R0 = LINK_OBJ;
    DM(LP1_ARG) = R0;                   // the TX-done callback's R4
    R0 = STOCK_TXDONE;
    DM(LP1_CB_PTR) = R0;                // sw:00174b26: gives the slot back
    R1 = DM(REVPID);
    R0 = 0xF0;
    R1 = R1 AND R0;
    R0 = 0x9;
    R2 = 0x49;
    R1 = PASS R1;
    IF NE R0 = PASS R2;
    DM(LCTL1) = R0;
    R0 = SEND_BUF;
    DM(IILB1) = R0;
    R0 = 1;
    DM(IMLB1) = R0;
    R0 = FRAME_WORDS;
    DM(CLB1) = R0;
    R0 = 0x40B;
    R2 = 0x44B;
    R1 = PASS R1;
    IF NE R0 = PASS R2;
    R3 = EMUCLK;                        // the send time
    DM(LCTL1) = R0;                     // LP1 on: the DMA reads FRAME_WORDS from SEND_BUF
    R6 = 1;
lp_tk:
{irq_back("lp_tk1")}    R0 = 0;                             // R6: 0 busy, 1 sent, 2 no start
    DM(W_LINK_A) = R0;
    R6 = R6 - 1;
    IF EQ JUMP lp_sent;                 // (LKA) the counters of a sent frame
    I4 = FN_BASE + S_LK_BUSY;
    IF LT JUMP lp_c;
    I4 = FN_BASE + S_LK_NOSTART;
lp_c:
    R0 = DM(0, I4);
    R0 = R0 + 1;
    DM(0, I4) = R0;
    RTS;
LKB_END:
"""


# ---- EP0 (Block 3, DSP 0 only: DSP 1's near-ring words): fn2_ep.EP0_TEXT (the endpoint module; a missing module is an
# import error, never a stub image)
import fn2_ep  # noqa: E402
EP0, EP0_EQUS = fn2_ep.EP0_TEXT, getattr(fn2_ep, "EP0_EQUS", "")


def ep_equs(base):
    """fn2_ep.EP0_EQUS's lines the kernel's equs do not have yet (a name both define must have one value)."""
    have = {m[0].upper(): int(m[1], 0) for m in re.findall(r"^\.equ (\w+), (\w+)", base, re.M)}
    out = ""
    for line in EP0_EQUS.splitlines():
        m = re.match(r"\s*\.equ (\w+),\s*(\w+)", line)
        if not m:
            assert not line.strip() or line.strip().startswith("//"), f"EP0_EQUS: not an .equ line: {line!r}"
            continue
        if m[1].upper() in have:
            assert have[m[1].upper()] == int(m[2], 0), f"EP0_EQUS: {m[1]} differs from the kernel's"
        else:
            have[m[1].upper()] = int(m[2], 0)
            out += line.strip() + "\n"
    return out


def fn6a_kinds(tables_base):
    """FN6a: (K_F, K_L) for the model table at tables_base (fn6a_images.fn6a_kinds of its end)."""
    import fn6a_images as I                # (lazily: it imports stage_model, which imports this module)
    return I.fn6a_kinds(tables_base + len(model_table()))


def fn6b_kinds(tables_base):
    """FN6b: (fn6b_island.Kinds(K_F, K_L, K_F0L13, K_F0L14), where K_F0L13 came from). K_F / K_L as FN6a (fn6a_kinds);
    K_F0L14 = K_L + CHAIN_SLOT (FN6a's F0L reserve: 0x29BFFB in the stage build). K_F0L13: the env FN6B_K_F0L13 if set
    (an override, for tests), else in the stage build fn6b_island.K_F0L13_B1 (fn6b_images.K_F0L13, a literal
    so this module never imports fn6b_images; fn6b_island.check_k_f0l13_b1() compares them in a clean child), else (any
    other tables base) fn6b_island.KINDS_PLACEHOLDER's. K_F0L13 is an equate the island never uses, so no kernel word
    depends on it [verified: four values, identical sections]; it reaches the json's kinds only."""
    k_f, k_l = fn6a_kinds(tables_base)
    k14 = k_l + BI.CHAIN_SLOT
    stage = k_l == BI.KINDS_FN6B.k_l                 # the stage build: FN6a's built K_L
    if stage:
        assert (k_f, k14) == (BI.KINDS_FN6B.k_f, BI.K_F0L14_FN6A), "K_F / K_F0L14 are not FN6a's built ones"
    v = os.environ.get("FN6B_K_F0L13")
    if v:
        k13, src = int(v, 0), "FN6B_K_F0L13"
    elif stage:
        k13, src = BI.K_F0L13_B1, "K_F0L13_B1"
    else:
        k13, src = BI.KINDS_PLACEHOLDER.k_f0l13, "placeholder"
    kinds = BI.Kinds(k_f, k_l, k13, k14)
    BI.check_kinds(kinds)
    return kinds, src


def registry_entry(syms):
    """stage_kernel's record word 5: the kernel's entry; FN6a: ISLAND (C2); FN6b: ISLAND = PATCH_PM (route B, C2)."""
    if FN6B:
        assert syms["ISLAND"] == BI.isl_pm() == L.PATCH_PM, f"FN6b: ISLAND {syms['ISLAND']:#x} is not PATCH_PM"
    return syms["ISLAND"] if FN6A else syms["CUSTOM_AMP_ENTRY"]


def eq_tab(tables_base):
    """FN6c: EQ_TAB, where ep_tone reads the Lite's EQ table: the model table's end in Blob 0 (= image L's tables
    block, FN6a's append start; fn6b_images' FULL_END). Always tables_base's, never MODEL_BASE's (NAM_AFB)."""
    return tables_base + len(model_table())


def fn6c_switches(sw=None):
    """The FN6c switch dict {name: bool}: this process's (FN6C_SW) or sw's (missing names off); Needs asserted."""
    if sw is None:
        return dict(FN6C_SW) if FN6C else {n: False for n, _, _ in FN6C_SWITCHES}
    bad = set(sw) - {n for n, _, _ in FN6C_SWITCHES}
    assert not bad, f"unknown FN6c switches: {sorted(bad)}"
    out = {n: bool(sw.get(n)) for n, _, _ in FN6C_SWITCHES}
    check_needs(out)
    return out


def kernel_src(tables_base=None, fn6c=None):
    """The kernel's source text. fn6c: the FN6c switch dict (fn6c_switches; default this process's, all off without
    NAM_FN6C); any switch on needs NAM_FN6B's composition (FN6B)."""
    tb = nf.FLOOR_DDR2 if tables_base is None else tables_base
    sw = fn6c_switches(fn6c)
    assert FN6B or not any(sw.values()), "the FN6c switches need NAM_FN6B=1 (FN6b's composition)"
    src = _kernel_src(tb, MODEL_BASE if sw["afb"] else None)
    if not FN6A:
        return src
    if FN6B:                                         # route B: fn6b_island's composition, HV0..HV5 freed
        kinds, _ = fn6b_kinds(tb)
        src, n_hv = BI.hv_free(src)                  # the six CALL HVk -> FN6B_HVNOPk: NOP (the kernel's half)
        assert n_hv == BI.HV_USED, f"FN6b: {n_hv} CALL HVk sites NOPed, not {BI.HV_USED}"
        src = BI.compose(src, kinds, BI.F0L_DISP, route=BI.ROUTE, hvfree=True) + \
            f"\n// FN6b: the sentinel = K_F at boot (as FN6a)\n.section dm {BI.SENT:#x}\n    .word {kinds.k_f:#x}\n"
        if K.DEBUG:                                  # the debug twin: the island's poll record (fn6b_island.PL)
            src = BI.apply_poll_record(src)
        import fn6c_tone as TN                       # (pure: imports nothing from the build at load)
        if sw["afb"]:                                # DSP 1's timed trip latch: FN_TRIP's one word
            assert TN.TRIP_HOLD == K.HOLD_CALLS << 2, (TN.TRIP_HOLD, K.HOLD_CALLS)
            src = TN.apply_trip_cap(TN.apply_trip_hold(src))
        if not any(sw[n] for n in ("no_poke", "tone", "flood_ride", "polarity")):
            return src                               # (FN6b's text; NAM_AFB alone: the equates and FN_TRIP's word)
        et = eq_tab(tb)
        if tb == TN.FN6B_TABLES_BASE:                # the stage build: FN6b's EQ_TAB (fn6c_tone)
            assert et == TN.EQ_TAB, f"FN6c: EQ_TAB {et:#x} is not {TN.EQ_TAB:#x}"
        return TN.apply(src, no_poke=sw["no_poke"], tone=sw["tone"], flood_ride=sw["flood_ride"],
                        polarity=sw["polarity"], eq_tab=et, release_decode=sw["afb"] and not K.DEBUG)
    k_f, k_l = fn6a_kinds(tb)
    FI.check_no_pedal(src)                           # (never the pedal in the Full kernel: it is image L's)
    return FI.compose(src, k_f, k_l) + \
        f"\n// FN6a: the sentinel = K_F at boot (A3: image F = the power-on words)\n.section dm {FI.SENT:#x}\n" \
        f"    .word {k_f:#x}\n"


FN6C_DISPATCH_PM = 0xE4CEA               # the reader's POKE dispatch word (KCODE; = fn6c_tone.DISPATCH_PM)
FN6C_MODEL_SITES = 8                     # MODEL_AT / MODEL_RNG / MODEL_ITEMS / MODEL_END uses in FN_INIT


def boot_words(secs, tables_base, ddr2_to):
    """({normal word: value} the assembled sections leave in internal memory as stage_kernel stages them into Entry 2
    (PM: INIT_L48, an odd count padded with one 0; DM: INIT_L32 / zero runs), the model table's words (the DM run
    [tables_base, ddr2_to), appended to Blob 0, not Entry 2)). The same words relink.boot_image reads back."""
    nw, tab = {}, None
    for s in secs:
        if s.kind == "pm":
            a0 = L.nw3(s.addr) if s.addr >= L.NW3 else L.nw0(s.addr)
            for k, v in enumerate(L.pack48(list(s.words) + [0] * (len(s.words) & 1))):
                nw[a0 + k] = v
        elif tables_base <= s.addr < ddr2_to:
            tab = list(s.words)
        else:
            for k, v in enumerate(s.words):
                nw[s.addr + k] = v & K.M32
    return nw, tab


def fn6c_diff(fn6c=None, tables_base=None):
    """FN6c: the words a switch set changes against FN6b, for I1's / G2's allowed-difference sets. Both kernels are
    assembled here (FN6b's: every switch off), so this process needs NAM_FN6B=1 (not NAM_FN6C). fn6c: the switch
    dict (fn6c_switches; default this process's); tables_base: default FN6b's stage build (0x297FDE). Returns
      switches, tables_base, model_base (NAM_AFB) / None,
      pm        {section: [PM instruction addresses whose word differs]} for the six PM sections (all six keys),
      nw        [Entry 2 normal-word addresses whose boot word differs] (boot_words; what relink.boot_image and image
                F see; a changed instruction changes 1 or 2 of its pair's 3 words),
      model_sites [the PM addresses of the 8 MODEL_* immediates] (NAM_AFB, else []), dispatch_pm,
      trip_hold  the PM address of FN_TRIP's hold word (NAM_AFB: fn6c_tone.apply_trip_hold, else None),
      cap_call / cap  FN_TRIP's `IF EQ CALL fn_cap` and fn_cap's CAP_N PM addresses after FN_HOOK_END (NAM_AFB: the
                 cap, KCODE CAP_N longer than FN6b's; else None / []),
      syms / base_syms (the two kernels' labels), sizes {section: instructions}.
    Asserts: the sections' sizes and fn6c_tone.PINS unchanged; KCODE == {0xE4CEA if
    no_poke} + {the 8 MODEL_* sites in FN_INIT, the hold word and the cap's CALL between FN_TRIP and fn_hold, fn_cap's
    words if afb}; KCODE2 only under
    no_poke, inside 0xE4464..FN_DMA_ABORT; EP0 only under tone / flood_ride / polarity, before EP0_MAIN_END; PATCH, LKA,
    LKB, every DM word and the model table equal."""
    import fn6c_tone as TN
    assert FN6B, "fn6c_diff needs NAM_FN6B=1 (FN6b's composition) in this process"
    tb = TN.FN6B_TABLES_BASE if tables_base is None else tables_base
    sw = fn6c_switches(fn6c)
    ddr2_to = tb + len(model_table())
    names = [n for n, _, _ in SECTIONS]

    def asm(s):
        secs, syms = sasm.assemble(kernel_src(tb, s), "nam_full2_floor.asm")
        return {s_.addr: list(s_.words) for s_ in secs if s_.kind == "pm"}, syms, boot_words(secs, tb, ddr2_to)

    bpm, bsyms, (bnw, btab) = asm({})
    pm, syms, (nw, tab) = asm(sw)
    assert [a for a in pm] == [a for _, a, _ in SECTIONS] == [a for a in bpm], "FN6c: the PM sections moved"
    sizes = {n: len(pm[a]) for n, a, _ in SECTIONS}
    grow = {n: TN.CAP_N if n == "KCODE" and sw["afb"] else 0 for n, _, _ in SECTIONS}   # (NAM_AFB: the cap)
    assert all(len(bpm[a]) + grow[n] == sizes[n] for n, a, _ in SECTIONS), f"FN6c: a section's size changed: {sizes}"
    assert [(n, a, sizes[n] - grow[n]) for n, a, _ in SECTIONS] == list(TN.SECTIONS), f"FN6c: not fn6b's sections: {sizes}"
    assert all(p in bsyms for p in TN.PINS) and all(syms.get(p) == bsyms[p] for p in TN.PINS), \
        f"FN6c: pinned labels moved: {[p for p in TN.PINS if syms.get(p) != bsyms.get(p)]}"
    diff = {n: [a + k for k, (x, y) in enumerate(zip(pm[a], bpm[a])) if x != y] +
            list(range(a + len(bpm[a]), a + len(pm[a]))) for n, a, _ in SECTIONS}
    sites, trip, call, cap = [], None, None, []
    if sw["afb"]:                                    # the MODEL_* sites, FN_TRIP's hold word and the cap: AFB alone
        apm = pm if not any(v for k, v in sw.items() if k != "afb") else asm({"afb": True})[0]
        both = [a + k for n, a, _ in SECTIONS for k, (x, y) in enumerate(zip(apm[a], bpm[a])) if x != y]
        lo, hi = bsyms["FN_INIT"], bsyms["FN_REINIT"]
        sites = [a for a in both if lo <= a < hi]
        rest = [a for a in both if not lo <= a < hi]
        assert len(sites) == FN6C_MODEL_SITES, \
            f"NAM_AFB: the MODEL_* sites {[hex(a) for a in sites]} are not 8 words in FN_INIT {lo:#x}..{hi:#x}"
        assert len(rest) == 2 and bsyms["FN_TRIP"] < rest[0] < rest[1] == rest[0] + 2 < bsyms["FN_HOLD"], \
            f"NAM_AFB: {[hex(a) for a in rest]} besides the MODEL_* sites, not FN_TRIP's hold word and the cap's CALL"
        trip, call = rest
        k0 = L.KCODE_PM
        cap = list(range(k0 + len(bpm[k0]), k0 + len(apm[k0])))
        assert len(cap) == TN.CAP_N and cap[0] == bsyms["FN_HOOK_END"] == syms["FN_CAP"], \
            f"NAM_AFB: fn_cap {[hex(a) for a in cap]} is not CAP_N words at FN_HOOK_END"
        assert MODEL_BASE + len(model_table()) <= MODEL_RESERVE_END, "the model table does not fit the reserve"
    want_k = sorted(({FN6C_DISPATCH_PM} if sw["no_poke"] and K.DEBUG else set()) | set(sites) |   # (release: no reader)
                    ({trip, call} if trip else set()) | set(cap))
    assert diff["KCODE"] == want_k, f"FN6c: KCODE differs at {[hex(a) for a in diff['KCODE']]}, not {want_k}"
    assert FN6C_DISPATCH_PM == TN.DISPATCH_PM
    k2 = diff["KCODE2"]
    assert bool(k2) == sw["no_poke"] and all(TN.TONE_PM <= a < bsyms["FN_DMA_ABORT"] for a in k2), \
        f"FN6c: KCODE2 differs at {[hex(a) for a in k2]}"
    ep = diff["EP0"]
    assert bool(ep) == any(sw[n] for n in ("tone", "flood_ride", "polarity")) and \
        all(L.EP0_PM <= a < bsyms["EP0_MAIN_END"] for a in ep), f"FN6c: EP0 differs outside EP0's main text"
    assert not any(diff[n] for n in names if n not in ("KCODE", "KCODE2", "EP0")), \
        f"FN6c: {[n for n in names if diff[n] and n not in ('KCODE', 'KCODE2', 'EP0')]} changed"
    assert tab == btab == model_table(), "FN6c: the model table's words changed"
    extra = set(nw) - set(bnw)                       # (NAM_AFB: fn_cap's words, after FN6b's KCODE)
    cap_nw = {w for a in cap for w in range(L.nw3(a - (a - L.KCODE_PM) % 2), L.nw3(a - (a - L.KCODE_PM) % 2) + 3)}
    assert set(bnw) <= set(nw) and extra <= cap_nw and bool(extra) == bool(cap), \
        "FN6c: Entry 2's boot words cover other addresses"
    dnw = sorted(a for a in nw if nw[a] != bnw.get(a))
    pm_nw = {L.nw3(a) if a >= L.NW3 else L.nw0(a) for n in names for a in diff[n]}
    assert all(a in extra or any(p <= a <= p + 1 for p in pm_nw) for a in dnw), \
        "FN6c: a boot word differs outside the PM words"
    return dict(switches=sw, tables_base=tb, model_base=MODEL_BASE if sw["afb"] else None, pm=diff, nw=dnw,
                model_sites=sites, trip_hold=trip, cap_call=call, cap=cap, dispatch_pm=FN6C_DISPATCH_PM, syms=syms,
                base_syms=bsyms, sizes=sizes, release=not K.DEBUG, runs=carve_runs(bsyms))


def carve_runs(syms):
    """{run: (first PM instruction, end)} of the three runs the release build fills (nam_full_floor.carve_fill) and the
    debug overlay supplies: the reader (fn_peek .. pk_no = fn_pass), POKE (KCODE2_PM .. FN_DMA_ABORT), pk_tgt (pk_tgt
    .. lk_loop). Asserted at their lengths on the kernel's symbols."""
    runs = {"reader": (syms["FN_PEEK"], syms["FN_PASS"]), "poke": (L.KCODE2_PM, syms["FN_DMA_ABORT"]),
            "pk_tgt": (syms["PK_TGT"], syms["LK_LOOP"])}
    assert syms["PK_NO"] == syms["FN_PASS"] and [b - a for a, b in runs.values()] == [READER2_N, POKE2_N, PK_TGT_N], runs
    return runs


def fn6c_build_checks(src, syms, tables_base):
    """build()'s FN6c asserts (this process's switches): fn6c_diff's set, then per switch: ep_tone at TONE_PM with the
    pad before FN_DMA_ABORT (NAM_TONE), the hole there and no PK_PK (NAM_NO_POKE), the EP0 room (FLOOD_RIDE 14, the
    latch exit LX_N and POLARITY 3 of it; ep_lx right before the room's NOPs), the MODEL_* equates at MODEL_BASE and
    FN_TRIP's TRIP_HOLD load (NAM_AFB). Returns lay.fn6c."""
    import fn6c_tone as TN
    sw = fn6c_switches()
    d = fn6c_diff(tables_base=tables_base)
    assert d["syms"] == syms, "FN6c: fn6c_diff's kernel is not this build's"
    assert syms["FN_DMA_ABORT"] == TN.FN_DMA_ABORT_PM
    if sw["no_poke"]:
        assert "PK_PK" not in syms and "pk_pk" not in re.sub(r"//[^\n]*", "", src), "NAM_NO_POKE: POKE still there"
        hole = "EP_TONE" if sw["tone"] else "PK_HOLE"
        assert syms[hole] == TN.TONE_PM, f"{hole} {syms[hole]:#x} is not {TN.TONE_PM:#x}"
    else:
        assert "PK_PK" in syms and "PK_HOLE" not in syms and "EP_TONE" not in syms
    pad = None
    if sw["tone"]:
        pad = syms["FN_DMA_ABORT"] - syms["EP_TONE_END"]
        assert syms["EP_TONE_END"] - syms["EP_TONE"] == TN.TONE_N and pad == TN.KCODE2_PAD, "NAM_TONE: ep_tone's size"
        assert len(d["pm"]["EP0"]) >= 2
    room = TN.ep0_room(src)
    restart = sw["afb"] and sw["flood_ride"] and not K.DEBUG      # the release's restarts without a pop
    assert room == (TN.RIDE_FREES - TN.LX_N) * sw["flood_ride"] - TN.POL_N * sw["polarity"] + \
        (TN.RESTART_FREES - TN.RESTART_N) * restart, f"FN6c: EP0 room {room}"
    assert ("EP_NH" in syms) == ("EP_FT" in syms) == restart, "FN6c: the restarts' edits"
    if sw["flood_ride"]:                             # the latch exit: ep_lx, then the room's NOPs, then EP0_MAIN_END
        assert syms["EP_LX"] + TN.LX_N + room == syms["EP0_MAIN_END"] and TN.lx_text() in src, "the latch exit"
    else:
        assert "EP_LX" not in syms
    assert src.count(TN.TRIP_NEW) == sw["afb"] and src.count(TN.TRIP_OLD) == 1 - sw["afb"], "FN_TRIP's hold word"
    assert (d["trip_hold"] is not None) == sw["afb"]
    if sw["afb"]:                                    # the cap: fn_cap at KCODE's old end, FN_TRIP's CALL
        assert syms["FN_CAP"] == syms["FN_HOOK_END"] == L.KCODE_PM + TN.KCODE_N and src.count(TN.cap_text()) == 1
        assert src.count(TN.CAP_NEW) == 1 and TN.CAP_OLD not in src and d["cap_call"] == d["trip_hold"] + 2
    else:
        assert "FN_CAP" not in syms and TN.CAP_NEW not in src
    mb = MODEL_BASE if sw["afb"] else tables_base
    for name, off in (("MODEL_AT", 0), ("MODEL_RNG", K.MODEL_HDR), ("MODEL_ITEMS", K.ITEMS_OFF),
                      ("MODEL_END", len(model_table()))):
        assert f".equ {name}, {mb + off:#x}\n" in src, f"{name} is not at {mb:#x} + {off:#x}"
    return dict(switches=sw, env={e: "1" for n, e, _ in FN6C_SWITCHES if sw[n]}, tables_base=tables_base,
                model_base=d["model_base"], eq_tab=eq_tab(tables_base) if sw["tone"] else None,
                tone_pm=syms.get("EP_TONE"), kcode2_pad=pad, ep0_room=room, dispatch_pm=FN6C_DISPATCH_PM,
                model_sites=d["model_sites"], trip_hold=d["trip_hold"], cap_call=d["cap_call"], cap=d["cap"],
                ep_lx=syms.get("EP_LX"),
                diff_pm={n: v for n, v in d["pm"].items() if v}, diff_nw=d["nw"])


def _kernel_src(tb, mb=None):
    return ("// nam_full2_floor.py: the FULLNAM2 kernel (FULLNAM1 + the round trip DSP 0 -> DSP 1 -> DSP 0)\n" +
            equs(tb, mb) +
            f"\n.section pm {L.KCODE_PM:#x}\n\n" + K.ENTRY + K.MODES + peek_src() + PASS2 + K.PLAY_IN + K.DMA_ENTRY +
            "FN_CORE:\n" + K.core_src() + "\n" + K.DMA_EXIT + K.PLAY_OUT + EXIT2 + T4_2 + K.HOOK + K.T5 + K.TL +
            "FN_HOOK_END:\n" +
            f"\n.section pm {L.KCODE2_PM:#x}\n\n" + KCODE2_2 +
            f"\n.section pm {L.PATCH_PM:#x}\n// the hook vectors (hot-load): RTS each at boot; a patch replaces them\n" +
            "".join(f"HV{k}: RTS;\n" for k in range(L.HV_N)) +
            f"\n.section pm {L.LKA_PM:#x}\n// LKA: DSP 1's link code (Block 0, R3')\n" + LKA +
            f"\n.section pm {L.EP0_PM:#x}\n// EP0: DSP 0's endpoint and receive hook (DSP 1: the near rings' words)\n" + EP0 +
            f"\n.section pm {L.LKB_PM:#x}\n// LKB: LK1_POST part 2 (R1's free tail)\n" + LKB +
            "\n// ---- the FN state at boot: S_MAGIC = STATE_MAGIC, S_POLLMAX, the rest 0\n" +
            f".section dm {L.FN_BASE:#x}\n" + "".join(f"    .word {v:#010x}\n" for v in K.boot_state()) +
            "\n// ---- the model table: read only, one run after Blob 0 (model_table())\n" +
            f".section dm {tb:#x}\n" + "".join(f"    .word {v:#010x}\n" for v in model_table()))


class Layout(K.Layout):
    """nam_full_floor.Layout (the staging contract); n_ep0 / n_lka / n_lkb / n_code2: build()'s section sizes."""

    def __init__(self, backoff=None, inst_bounds=None, tables_base=None):
        super().__init__(backoff, inst_bounds, tables_base)
        self.n_ep0 = self.n_lka = self.n_lkb = self.n_code2 = None
        self.fn6a = None                     # FN6a: K_F, K_L, n_isl, ep0_n (the endpoint's own text), n_uh
        self.fn6b = None                     # FN6b: kinds, route, island / room, F0L_DISP, the HV NOP sites, ...
        self.fn6c = None                     # FN6c: switches, model_base, eq_tab, ep_tone, the words that differ, ...

    def claims(self):
        return super().claims() + [(L.SEND_BUF, L.MIRROR + L.MIRROR_N)]

    def report(self):
        r = super().report()
        r.update({"KCODE2": f"{self.n_code2} of {L.KCODE2_MAX}", "LKA": f"{self.n_lka} of {L.LKA_MAX}",
                  "EP0": f"{self.n_ep0} of {L.EP0_MAX}", "LKB": f"{self.n_lkb} of {L.LKB_MAX}"})
        return r


SECTIONS = (("KCODE", L.KCODE_PM, L.KCODE_MAX), ("KCODE2", L.KCODE2_PM, FI.KCODE2_MAX_FN6A if FN6A else L.KCODE2_MAX),
            ("PATCH", L.PATCH_PM, BI.code_room() if FN6B else FI.code_room() if FN6A else L.HV_N),
            ("LKA", L.LKA_PM, L.LKA_MAX), ("EP0", L.EP0_PM, L.EP0_MAX), ("LKB", L.LKB_PM, L.LKB_MAX))


def build(backoff=None, **kw):
    """(asm, lay). Asserts the placement (fn2_layout): the PM sections exactly SECTIONS, each at its address and
    within its maximum (KCODE: FULLNAM1's count + KCODE_NEW); the DM sections as FULLNAM1's (the state's boot data,
    the model table); the hook's labels inside EP0."""
    lay = Layout(**kw)
    src = kernel_src(lay.tables_base)
    secs, syms = sasm.assemble(src, "nam_full2_floor.asm")
    pm = [s for s in secs if s.kind == "pm"]
    dm = [s for s in secs if s.kind == "dm"]
    assert syms["CUSTOM_AMP_ENTRY"] == syms["FN_ENTRY"] == L.KCODE_PM
    carve_runs(syms)                                 # (the three runs at their lengths)
    assert [s.addr for s in pm] == [a for _, a, _ in SECTIONS], [hex(s.addr) for s in pm]
    for s, (name, _, mx) in zip(pm, SECTIONS):
        assert len(s.words) <= mx, f"{name}: {len(s.words)} instructions over its budget {mx}"
    if FN6B:                                         # PATCH = the FN6b island alone (route B); EP0 as FN6a
        kinds, k13_from = fn6b_kinds(lay.tables_base)
        k_f, n_isl = kinds.k_f, len(pm[2].words)
        lay.fn6a = dict(K_F=k_f, K_L=kinds.k_l, n_isl=n_isl, ep0_n=syms["EP0_END"] - L.EP0_PM,
                        n_uh=syms["UNHOOK_END"] - syms["UNHOOK"])
        assert syms["ISLAND"] == BI.isl_pm() == L.PATCH_PM and n_isl == syms["ISL_END"] - L.PATCH_PM
        lab = BI.labels(BI.ROUTE)
        assert n_isl == lab["N"] and all(syms[k] == v for k, v in lab.items() if k != "N"), "the island's labels moved"
        assert n_isl + (n_isl & 1) <= BI.code_room()
        assert L.nw0(L.PATCH_PM + n_isl + (n_isl & 1)) <= BI.SPAN[1] - BI.D, "the island overlaps its span data"
        kc = pm[0]
        hv = BI.hv_nop_check(syms, lambda a: kc.words[a - kc.addr])    # (no HVk label; NOP at the six sites)
        assert not re.search(r"\bCALL HV\d;", src)
        s3 = BI.check_f0l_disp(patch_words=pm[2].words)              # the head test's encoded target
        assert syms["UNHOOK"] == syms["EP0_END"] and len(pm[4].words) == lay.fn6a["ep0_n"] + lay.fn6a["n_uh"]
        assert lay.fn6a["ep0_n"] % 2 == 0 and len(pm[1].words) <= FI.KCODE2_MAX_FN6A
        lay.fn6b = dict(kinds=kinds, k_f0l13_from=k13_from, route=BI.ROUTE, isl_pm=syms["ISLAND"], n_isl=n_isl,
                        room=BI.code_room(), f0l_disp=BI.F0L_DISP, head_test=s3["head_test"], hv_nop_sites=hv,
                        nop=BI.nop_word(), span_data=(BI.SPAN[1] - BI.D, BI.D))
    elif FN6A:                                       # PATCH = HV0..HV5 + the island; EP0 = the endpoint + the unhook
        k_f, k_l = fn6a_kinds(lay.tables_base)
        lay.fn6a = dict(K_F=k_f, K_L=k_l, n_isl=len(pm[2].words), ep0_n=syms["EP0_END"] - L.EP0_PM,
                        n_uh=syms["UNHOOK_END"] - syms["UNHOOK"])
        assert syms["ISLAND"] == FI.ISL_PM and len(pm[2].words) == syms["ISL_END"] - L.PATCH_PM
        assert all(syms[f"HV{k}"] == L.PATCH_PM + k for k in range(FI.HV_USED)) and "HV6" not in syms
        assert L.nw0(L.PATCH_PM + len(pm[2].words) + (len(pm[2].words) & 1)) <= FI.SPAN[1] - FI.D
        assert syms["UNHOOK"] == syms["EP0_END"] and len(pm[4].words) == lay.fn6a["ep0_n"] + lay.fn6a["n_uh"]
        assert lay.fn6a["ep0_n"] % 2 == 0 and len(pm[1].words) <= FI.KCODE2_MAX_FN6A
    else:
        assert len(pm[2].words) == L.HV_N
    if FN6C:                                         # (FN6b's asserts above hold unchanged) + FN6c's: fn6c_diff's set
        lay.fn6c = fn6c_build_checks(src, syms, lay.tables_base)
    lay.n_code, lay.n_code2, lay.n_lka, lay.n_ep0, lay.n_lkb = (len(pm[k].words) for k in (0, 1, 3, 4, 5))
    assert L.KCODE_NW + nf.nw(lay.n_code) <= L.KCODE_NW_END == L.EP0_NW
    assert L.KCODE2_NW + nf.nw(lay.n_code2) <= L.R2_FREE[1]
    assert L.EP0_NW + nf.nw(lay.n_ep0) <= L.EP0_NW_END and L.LKB_NW + nf.nw(lay.n_lkb) <= L.LKB_NW_END
    assert L.LKA_NW + nf.nw(lay.n_lka) <= L.LKA_NW_END == L.SEND_BUF
    assert syms["EP0_ENTRY"] == L.EP0_PM and syms["LK1_PRE"] == L.LKA_PM and syms["LK1_POST2"] == L.LKB_PM
    for name in ("EP_RX_CB", "EP_REARM"):
        assert L.EP0_PM < syms[name] < L.EP0_PM + lay.n_ep0, name
    for name in ("LK1_POST", "LP_SENT"):
        assert L.LKA_PM < syms[name] < L.LKA_PM + lay.n_lka, name
    assert K.HOLD_CALLS == L.HOLD_BLOCKS - K.init_calls()
    want_dm = [(L.FN_BASE, L.STATE_WORDS), (lay.tables_base, lay.ddr2_to - lay.tables_base)]
    if FN6B:                                         # + the island's 8 span words (GROWK first) and the sentinel
        want_dm += [(BI.SPAN[1] - BI.D, BI.D), (BI.SENT, 1)]
        assert list(dm[2].words) == BI.island_boot(kinds) and list(dm[3].words) == [k_f], "FN6b's boot data"
    elif FN6A:                                       # + the island's span data and the sentinel word
        want_dm += [(FI.SPAN[1] - FI.D, FI.D), (FI.SENT, 1)]
        assert list(dm[2].words) == FI.island_boot(k_f) and list(dm[3].words) == [k_f], "FN6a's boot data"
    assert [(s.addr, len(s.words)) for s in dm] == want_dm \
        and dm[0].words == K.boot_state() and list(dm[1].words) == model_table(), \
        "DM sections: the FN state (boot_state()) and the model table (FN6a: + the island data, SENT), nothing else"
    assert not any(a <= lay.tables_base < b for a, b in L.REGIONS.values())
    return src, lay


def symbols(tables_base=None):
    """The assembled kernel's symbols (for <out>.fn2.json and the host tools)."""
    src, _ = build(tables_base=tables_base) if tables_base is not None else build()
    return sasm.assemble(src, "nam_full2_floor.asm")[1]


def check(*a, **kw):
    raise SystemExit("nam_full2_floor has no KernelCheck: stage it with NAM_DIAG=1")


if __name__ == "__main__":
    asm, lay = build()
    print(f"FULLNAM2 kernel: {lay.report()}")
