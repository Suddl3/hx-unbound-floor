#!/usr/bin/env python3
"""The Full kernel: NAM A2 Full (8 channels, stage 2's SIMD compute core)
on DSP 1 alone, in memory borrowed from path 2's empty block records (the core on the real map, the Floor entry / exit,
the modes, the DMA, the guards and init, the self-check). Every address comes from fn1_layout.

It replaces the NAM kernel in the same staged regions with the same entry / exit contract and instance sizes (DM
1,418 / PM 446) as the NAM Lite kernel (nam_floor), and meets t2_layout.py's STAGING CONTRACT (NAM_KERNEL=nam_full_floor): build(),
Layout() (sdram_words() = 0xBE00), REGIONS3, nm, nf, sasm, CUSTOM_AMP_ENTRY.

Each call (one 16-sample mono block of the NAM block's instance; I0 / I8 = the instance's DM / PM, I1 / I2 = the
16 input / output samples):
  FN_ENTRY   (= CUSTOM_AMP_ENTRY) t0 = EMUCLK to W_T0 (the self-check's clock, every call), MODE1 to SAVE, PEYEN and BDCST9 cleared, CBUFEN set; every register the kernel uses
             saved (SAVED: 72 words, the first 64 in "save", the rest in "glob" + G_SAVE; among them I7 / B7 / L7
             as they were, which the renderer uses as its render-list cursor: the core uses primary I7 as its layer-table pointer and L7 = 0 while it runs, and
             M15, which the call needs as 0, is restored too); L0-L5, L8-L12 = 0;
             B10 / B11 = I1 / I2 (input / output, read and written through PM as the NAM kernel does); M9 = 1,
             M10 = 2. Then S_VERSION = FN_VERSION, S_LIMIT = LIMIT (written every call: the state's boot data is
             STATE_MAGIC and zeros only), S_MODEL = the Model knob DM(7, I0) decoded as the NAM Lite kernel decodes a slot (an int,
             or a float truncated), S_ROLE = DM ROLE.
  modes      role != 1 (DSP 0, path 1): S_STATE = STANDBY, S_REASON = ROLE, then the standby path whatever the
             Model knob says (role 0 is a stub; DSP 0 never computes and never borrows, Model 2
             included). Role 1: FN_GUARD, then Model =
             PLAY_SLOT: the play path (below); else FN_STANDBY: S_STATE = STANDBY, S_REASON = NONE, S_HOLD = 0 (the
             knob off 2 ends a HOLD or LATCHED). The standby path
             (fn_peek): the reader's run (READER_N instructions, reader_text(): in the release build `JUMP pk_no;`
             and NOPs; with the debug overlay, fn_overlay, its reader), then pk_no = fn_pass: output = input,
             bit-exact. Standby and role != 1 touch no borrowed word and do not reach FN_LAYER_HOOK.
  FN_GUARD   (role 1, every call, standby included, so that read A sees them) G_OUTP = I2 (every silent
             path writes its zeros there); S_I0, S_I8, S_SDRAM, S_SDRAM_END (the instance struct's +6 / +7); the
             interlock: each record's two H3 class words (harness, model; BOOT_CLASS) for fx.4..fx.15 against the
             boot state, S_NOTBOOT_MASK = the records that differ (bit n = fx.n; fx.13, the own record, masked
             out). Then Model != PLAY_SLOT: FN_STANDBY. Else the first failing check in FN_GUARD's order: the
             instance (I0 + INST_DM_WORDS, I8 + INST_PM_WORDS) not inside OWN_I0_RANGE / OWN_I8_RANGE
             (WRONG_RECORD), end - start < SDRAM_NEED (0xBD00, SDRAM_SMALL), a mask bit (NOT_BOOT, S_NOTBOOT_CNT + 1): fn_refuse, S_STATE = REFUSED, S_REASON = it,
             zeros; nothing borrowed read or written. All passed: FN_GUARD_OK. Its cost in a PLAY call, the
             rolling checksum and the fade test included: 276..296 instructions.
  FN_GUARD_OK  MODE1's ALUSAT cleared (inherited from stock; FN_EXIT restores MODE1): the sums and the rest of
             the call's integer adds wrap, as ssim and model_table compute them. R5 = t0 - W_TP, W_TP = t0 (the
             period, kept by FN_PLAY). The call gap: DM BLOCK_CTR != S_LAST_CTR + 1 (the kernel did not run in the last block: a new
             block, a preset change, bypass, standby, a refusal): S_GAPS + 1, FN_REINIT. S_LAST_CTR = BLOCK_CTR
             (only here: standby and refused calls leave it, so the next Model 2 call after them is a gap). Then
             S_HOLD > 0 (HOLD or LATCHED): S_HOLD - 1, zeros (fn_hold; a gap in it shows INIT, still silent).
             Then by S_STATE: PLAY -> FN_PLAY; INIT -> FN_INIT; reason CHECKSUM (REFUSED by a bad model table) -> zeros,
             until a call gap; anything else (boot, STANDBY, REFUSED, HOLD at its end) -> FN_REINIT, FN_INIT.
  FN_INIT    zeros out; one slice of the model table (model_table(): at tables_base, read only,
             after Blob 0): the table's magic checked first (wrong: REFUSED, CHECKSUM). Then the read-only pre-pass
             (fix I1: INIT_WORDS table words a call, pre_calls() = 27 calls; W_PRE = the next word to sum, 0 at
             REINIT, MODEL_END once summed): every word after the header summed (W_PSUM), the first call also
             copying the range list (RNG_N [lo, hi] pairs) to W_RNG from the same reads; in the last call the sum
             against the header's; wrong: REFUSED, CHECKSUM, before INIT has written anything but its own words. Core
             reads of external memory in any call: at most INIT_WORDS + 8 (on the chip
             each such read stalls the core). Then items from S_INIT_POS
             (item words consumed) and the place inside an item (W_DST, W_REM, W_VADD, W_OP), summing every table
             word read (W_SUM, from the range list's sum), until INIT_WORDS SDRAM words are used (a header counts
             2, a copied word 1, FILL_WORDS = 8 words of a fill into SDRAM 1: it only writes; an F_FREE fill, the near rings and the head ring, all at once: 6,976 words in the
             first item call). Each header is bounded before its item writes (fix R13, R14): 1 <= count <= 0xFFFF
             (checked by a shift, an image constant), a fill's count a multiple of 8, and the offset inside the
             range its bits 26-31 pick with count <= the room left in it (hi - offset; no addition that can wrap,
             whatever ALUSAT is), with the same base, F_FILL and F_FREE (the ranges: where the built table writes, merged where they touch, each inside the
             instance, the SDRAM need, or a B0 / B1 / B3 region: _ranges); else REFUSED, CHECKSUM, nothing more
             written. A copy: core reads from SDRAM, the value base added, core writes (no DMA in INIT); a
             fill: the 8-word pattern at W_PAT (I12 circular) repeated, a dual move a word. The last item done: the
             sum against the table's (wrong: REFUSED, CHECKSUM, silent until a call gap), else S_STATE = PLAY: the
             next call plays, the table having set the fade's first gain (W_FADE = 1 / FADE_SAMPLES) and the
             rolling checksum's start. 65 calls (27 pre-pass); the largest 9,998 instructions (the first item call).
  FN_REINIT  CALLable from any state (SISD: PEYEN clear; uses R0 only): S_STATE = INIT, S_REASON = NONE, S_INITS + 1,
             S_INIT_POS = W_REM = W_PRE = 0, W_BASE[0] = 0 (W_SUM: set by the pre-pass's first call). The next Model 2 call whose checks pass starts INIT
             from the table's start (a full init: every borrowed word rewritten). Used by the gap, the dispatch,
             fn_busy / fn_fail (a DMA failure), the rolling checksum and the end of a HOLD (the full INIT
             re-zeroes the rings in slices). INIT's last call sets S_STATE = PLAY, S_REASON = NONE; the table also
             sets the core's globals (NAM_IN = io, NAM_OUT = io + 32, ASCR_AT = I8 + own_pm.ascr) and DL (W_DL).
  FN_PLAY    (S_STATE is PLAY.) The self-check's entry part: S_PERIOD_MAX = max(it, R5); S_CYC_LAST (the last
             PLAY call's cycles) over LIMIT: the trip (S_TRIP_ENTRY), nothing computed; the stock idle word (float
             %) to S_IDLE_LAST, under IDLE_TRIP: the trip (S_TRIP_IDLE). Then the 16 input samples to io (and io[16] = 0: the core reads one past the block);
             FN_DMA_ENTRY; the compute core (nam_full_simd.generate(BEST, lay=core_layout())); fn_w3 (W3 waited
             for, both channels off); FN_WSUM; the 16 outputs from io + 32 to the stock output (fn_out), or, while
             W_FADE <= 1, times the fade's gain (k + 1) / FADE_SAMPLES for the k-th sample since PLAY began. Both
             loops keep the largest |x| (an int compare of the bits & 0x7FFFFFFF: a NaN and an infinity are above
             OUT_MAX's); fn_oc: above OUT_MAX's bits: the trip (S_TRIP_OUT; the zeros overwrite the stock output).
             Then the meter (PLAY blocks only): S_CYC_LAST = EMUCLK - t0, S_CYC_MAX / MIN (0 = none yet), the
             64-bit S_CYC_SUM, S_BLOCKS + 1, S_IDLE_MIN, the 64-bit idle sum S_IDLE_SUM_LO / HI (idle % x 65536,
             fn1_layout); FN_EXIT. Borrowed memory is read or written only in INIT and PLAY, after FN_GUARD_OK in the same call.
  FN_WSUM    The rolling checksum, after fn_w3 (both channels off: it reads Block 1 too): WSUM_WORDS
             weight words a call, run by run from the list at W_LIST ([address | length << 22, sum] ..., 0, 0;
             written by INIT; every weight word but the layer table's, whose fields 2 / 3 change every block, and
             glob's; runs of at most RUN_MAX = 512 words, multiples of 8), position in W_WLP / W_WPTR / W_WREM /
             W_WSUM / W_WREF; a run's sum is compared with its reference when the run ends, so a changed word is
             found within a round (93 calls) plus a run (4 calls). A mismatch, or a second wrap of the list in one
             call (a broken list), S_WSUM_BAD + 1, FN_REINIT, zeros.
  FN_DMA_ENTRY  a channel found on at entry (DMAC0 / DMAC1 & (DEN | DMAS | CHS | EXTS)): fn_busy, no
             chain and no core. Else ICEPx = CPEPx = 0 (both idle: what an expired abort left behind), the 54 TCBs to this block (fn_tl per far layer: the write-back's EIEP 16
             columns on, mod the ring; the 5 reads' EIEPs from it; the tap-0 read TCB's CP and IIEP rebuilt; G_MIR
             bit i = the stage-i layers' rings are at column 0), then R1 on channel 0. The input copy comes first:
             the stock buffers may sit in Block 1, which the core does not touch while a chain runs.
  FN_LAYER_HOOK  CALLed by the core at the start of every layer and of the head, R2 = the layer index (0..22; 23 =
             the head), in the core's mode (PEYEN | BDCST1 | BDCST9 | CBUFEN set). It clears PEYEN | CBUFEN first
             (SISD: a store writes one word; no circular buffers, so any I register addresses plainly) and sets
             them again before RTS. First the deadline: EMUCLK - t0 (unsigned: EMUCLK may wrap)
             above DL[R2] (W_DL, = LIMIT - REM[R2], fn1_layout): the trip (fn_tdl, S_TRIP_DL, S_TRIP_LAYER = R2).
             It keeps the core's L4 in W_HL4 and sets L4 = 0 until it returns (no circular-buffer wrap can move a
             pre-modify address through I4, whatever the chip's rule). Layers not in HOOK_ACT then return (18 instructions). At HOOK_ACT: fn_wait
             (both channels idle, at most POLLMAX status reads) at every one; then at 3, 10, 15, 19 fn_rec (the
             chain group's time, S_CH_MAX); at 7 W1 (fn_wst, group 0) and R2 (fn_rst, group 1); at 14 W2; at 16 R3;
             at 23 (the head) W3. The waits sit where the core first touches Block 1 after a chain group (L3's,
             L10's, L19's pass B write window 0 of stage.1; L15 reads its weights there), so the core never
             touches Block 1 while a chain runs, whatever the chain's speed. It keeps F5 and every I / M / B / L
             register (I4: saved in W_HI4, Block 0); R0-R4, R6-R15 are free.
  fn_wst     A write-back chain of 3 TCBs; a layer whose ring is at column 0 this block (G_MIR) also needs its
             16-column mirror (no read window wraps): its tap-0 read TCB, done since the group's wait, becomes a
             mirror TCB (window 0 -> the mirror) at the chain's end; FN_DMA_ENTRY rebuilds it next block.
  fn_fail / fn_busy  A wait's bound reached, or a channel on at entry: S_DMA_FAIL + 1, FN_REINIT, S_REASON = DMA
             (a full init); then FN_BAIL (out of the hook's frame and, at layers 0..21, of
             the core's layer loop: POP PCSTK / POP LOOP), fn_out0: SIMD and circular buffers off, FN_DMA_ABORT,
             16 zeros to the stock output (fn_zero, which every silent path uses), FN_EXIT. The self-check's trip JUMPs
             to FN_BAIL from the hook with R2 = the index (after its own counters).
  FN_DMA_ABORT  Both channels off: DMAC0 = DMAC1 = 0, then up to 1,000 status reads for the status bits to clear
             (HRM p. 3-124); once both are idle, ICEP0 = CPEP0 = ICEP1 = CPEP1 = 0 (upstream dma_abort). If the
             bound is reached the descriptors are kept and the next admission clears them (Lite's PR #1). The self-check's
             trip uses it.
  FN_EXIT    (= n_back) L0-L6, L8-L11, L13-L15 = 0; every saved register back (Bn before In;
             L7, L12 as saved); MODE1 last; NOP; RTS (LR). No delayed branch, LIRPTL and IRPTEN never touched.
             Every PLAY path leaves both EP channels off (DMACx = 0); standby and role != 1 never touch them.

Hot-load. The kernel CALLs a vector at six points: HV0 at fn_mode
(every call, after the saves), HV1 at the core's start, HV2 at every layer's hook once its deadline passed (R2 = the
index, R0 = EMUCLK - t0), HV3 at a DMA failure (fn_busy, R2 = the wait point), HV4 at any trip (FN_TRIP, R2, R4),
HV5 at a PLAY block's end. The vectors (PATCH_PM, Block 0, R3' past the range list) are RTS at boot; a patch
replaces them with JUMPs into its own code after them. A patch may change R0, R3, R6..R15 only (the patch-hook simulation
overwrites all of them at every hook and the output stays bit-exact). KCODE2 (R2') starts with
the POKE run (POKE_N instructions at KCODE2_PM, poke_text(): in the release build `JUMP pk_no;` and NOPs; with the
debug overlay its host-write handler), then FN_DMA_ABORT. fn_wait's bound is S_POLLMAX (boot 400); 0 or less fails a
wait at once.

DMA: channel 0 reads (SDRAM -> stage.1..3 windows 1..5), channel 1 writes back (window 0 -> SDRAM).
Chains: R1 at FN_DMA_ENTRY (L4-L6), W1 at L6's hook, R2 at L7's (once W1 is done), W2 at L14's, R3 at L16's, W3 at
the head's, waited for after the head. A read chain and a write chain never run together: on the chip the EP moves a
word in 2.14 cycles with one channel and 75 with a read and a write chain at once (ep_bench, 2026-12-05). A block moves 5,760 words in and 1,152 out, plus 128 for each layer whose ring is at column 0 (its
mirror; the d = 41 layers every 14 blocks, d = 101 every 33, d = 239 every 76). TCB layout: tcb_image and the TCB
comment by TCB_AT. A TCB's chain pointer is the address of its IIEP & 0x7FFFF (nam_multi); a chain is done when
DMACx shows none of DMAS, CHS, EXTS (the test nam_floor5's NAM_NOSENT used on the unit). S_POLLS counts the status
reads that found a chain running, S_DMA_FAIL the failures, S_CH_MAX[k] the longest time (EMUCLK) from a chain
group's start to where the kernel found it done: 0 R1, 1 R2, 2 W2 and R3, 3 W3.

The core on the map (fn1_layout.pack): streams, 1x1 blocks, head weights, rechannel, table, head ring, io
in B0 (borrowed fx.4..fx.12, fx.14, fx.15 H0 chunks, and R3'); L14's stream in the own instance DM (I0 + 32); near
rings in B3 (borrowed H1, R1 data); A scratch and conv biases in the own instance PM (I8 + 16, I8 + 176); L15's stream
in the own H4 chunk; the 9 far layers (d >= 41) staged through stage.1..3 (B1): K windows of 16 columns (the core's
staged-layer table values, nam_full_simd docstring), window 0 = the block's new columns, windows 1..5 = taps 0..4.
The far rings themselves are in the instance's SDRAM block (Map.sdram). Table entries pointing into the own instance
(L14's stream, the biases) are absolute, built from I0 / I8 (core_layout(i0, i8)); ASCR is loaded from ASCR_AT.

Glob words (R2' "glob", 32): G_NAM_IN 0, G_NAM_OUT 1, G_WH 2 (the head ring's write offset, persistent), G_HSTART 4,
G_HSTART6 6, G_HBP 8 (head bias, 0), G_SCP 10 (scale, scale), G_ASCR 12, G_OUTP 13, G_MIR 14 (the mirror mask),
G_HI4 15 (the hook's I4), G_TCH 16 (EMUCLK at the last chain start), G_SAVE 24..31 (SAVED[64:]). Words 3, 5 and 7
are taken too: the core stores WH, HSTART, HSTART6 in SIMD, which writes PEy's S register into the next word.
17..23 are free for the self-check (the init takes none). (FN_LAYER_HOOK clears PEYEN before it stores anything.)

Work words (R3', static, the kernel's own, not boot data): the state's reserved words after STATE_WORDS, WK =
FN_BASE + 64: W_BASE 0..3 (the item bases 0, I0, I8, the SDRAM block), W_DST 4, W_REM 5, W_VADD 6, W_OP 7, W_SUM 8
(INIT's place), W_PAT 9..16 (a fill's pattern), W_FADE 17, W_WLP 18, W_WPTR 19, W_WREM 20, W_WSUM 21, W_WREF 22 (the
rolling checksum), W_PRE 23, W_PSUM 24 (the pre-pass), W_DL 25..48 (the deadline table), W_T0 49, W_TP 50, W_TB 51, W_HI4 52, W_HL4 53 (the hook's I4 and L4); WK + 54 .. FN_BASE + 127 free (10 words). state.pad (63
words before FN_BASE): the rolling checksum's run list (62 words used). W_RNG: RNG_WORDS (128) in R3' after io
(no map item there): INIT's destination ranges, copied by the pre-pass.

usage: imported by stage_model / stage_kernel (NAM_KERNEL=nam_full_floor)
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# the stage 2 core generator (nam_full_simd, a2_ref) is in this folder
import fn1_layout as L  # noqa: E402
import fn_overlay  # noqa: E402
import nam_floor5 as n5  # noqa: E402
import nam_full_simd as N  # noqa: E402

nf = n5.nf                               # nam_floor: nw(), FLOOR_IR_TOP, FLOOR_DDR2, sasm
nm = nf.nm                               # upstream nam_multi: NW3, MAX_STEADY (stage_kernel, build_floor2)
sasm = nf.sasm
DEBUG = fn_overlay.debug()               # the debug overlay (NAM_FN_OVERLAY): the reader and POKE runs' texts
READER_N = 106                           # the reader's run, fn_peek .. pk_no (instructions)
POKE_N = 78                              # KCODE2's POKE run, KCODE2_PM .. FN_DMA_ABORT


def _overlay_texts():
    """(nam_floor5k, fn_debug_kernel) from the overlay. nam_floor5k patches nam_floor5 when imported (its
    kernel_src, SLOTS) and puts its folder on sys.path; this process keeps nam_floor5 and sys.path as they were, and no
    nam_floor5k stays in sys.modules (a later import of it, by the overlay's own pipelines, runs the module again with
    its patches). The check compares every name of nam_floor5 with a snapshot taken before the load."""
    before = dict(vars(n5))
    keep = (n5.kernel_src, n5.SLOTS)
    k5 = fn_overlay.load("nam_floor5k")
    n5.kernel_src, n5.SLOTS = keep
    sys.modules.pop("nam_floor5k", None)
    missing = object()
    changed = sorted(k for k in set(before) | set(vars(n5)) if before.get(k, missing) is not vars(n5).get(k, missing))
    assert not changed, f"the overlay's nam_floor5k changed nam_floor5: {changed}"
    assert fn_overlay.path() not in sys.path, "the overlay folder is on sys.path"
    return k5, fn_overlay.load("fn_debug_kernel")


K5, DK = _overlay_texts() if DEBUG else (None, None)
REGIONS3 = dict(L.REGIONS)               # no "RX"
PEDAL = False
LAYERS = False
RIG_BOUNDS = nf.RIG_BOUNDS
OPTS = N.BEST
FN_VERSION = 1

MAP = L.pack("fn1")
SAVE = MAP.addr["save"]
GLOB = MAP.addr["glob"]
IO = MAP.addr["io"]
G_NAM_IN, G_NAM_OUT, G_WH, G_HSTART, G_HSTART6, G_HBP, G_SCP, G_ASCR, G_OUTP, G_SAVE = 0, 1, 2, 4, 6, 8, 10, 12, 13, 24
SAVE_WORDS = MAP.size["save"]            # 64
GLOB_WORDS = MAP.size["glob"]            # 32

# The registers saved on entry and restored on exit, in SAVE order: MODE1 first (restored last), then everything the
# kernel and the core touch except I1-I3 (the NAM kernel's precedent: it restores B1-B3 only, so I1-I3 are the
# caller's scratch) and the L registers it zeroes. Each Bn comes before its In: restoring Bn loads In too.
SAVED = (["MODE1"] + [f"R{i}" for i in range(16)] + [f"S{i}" for i in range(16)] +
         ["B3", "B4", "I4", "B5", "I5", "I6", "I7", "I0", "I8", "B9", "I9", "B10", "I10", "B11", "I11", "B12", "I12",
          "I13", "I14", "B15", "I15"] + [f"M{i}" for i in range(16)] + ["L7", "L12"])
assert len(set(SAVED)) == len(SAVED) == SAVE_WORDS + 8 and G_SAVE + 8 <= GLOB_WORDS
L_ZERO_ENTRY = ["L0", "L1", "L2", "L3", "L4", "L5", "L8", "L9", "L10", "L11", "L12"]
L_ZERO_EXIT = [f"L{i}" for i in range(16) if f"L{i}" not in SAVED]


# ---- the DMA. The 54 TCBs in "tcb" (Block 1), 6 words each [CP, EMEP, EIEP, ICEP, IMEP, IIEP] (nam_multi
# TCB; a chain pointer is the address of a TCB's IIEP, & 0x7FFFF). Group g (far layers FAR_GROUPS[g]) has 18 TCBs
# from TCB_AT + 108 g: layer i's reads, taps j = 0..4 (window j + 1, (5 - j) d columns back), at + 30 i + 6 j, one
# chain over all 15; then its write-backs (window 0 -> this block's 16 columns) at + 90 + 6 i, a chain of 3.
TCB_AT = MAP.addr["tcb"]
TCBG = 18 * 6                            # one group's TCBs (words)
TCB_W = 90                               # its write-back TCBs from here (layer i at + 6 i)
STG = [MAP.addr[f"stage.{i}"] for i in (1, 2, 3)]
SDO = [MAP.sdram[l][0] for l in L.FAR_GROUPS[0]]                     # ring offsets in a group's SDRAM run
SDG = MAP.sdram[L.FAR_GROUPS[1][0]][0]                              # one group's SDRAM run (rings + mirrors)
COLS = [MAP.sdram[l][2] for l in L.FAR_GROUPS[0]]
DS = [L.D[l] for l in L.FAR_GROUPS[0]]
assert MAP.size["tcb"] == 3 * TCBG and all(MAP.size[f"stage.{i}"] == 6 * N.WIN for i in (1, 2, 3))
assert all(MAP.sdram[L.FAR_GROUPS[g][i]][0] == g * SDG + SDO[i] and L.D[L.FAR_GROUPS[g][i]] == DS[i]
           for g in range(3) for i in range(3))
assert N.WIN == L.C * N.BLK == 128 and all((K - 1) * d < c for K, d, c in zip((6, 6, 6), DS, COLS))
POLLMAX = L.POLLMAX_BOOT                 # status reads that may find a chain running, a wait (7 instructions each);
                                         # the kernel reads S_POLLMAX (boot POLLMAX; a POKE may change it)
HOOK_ACT = (3, 6, 7, 10, 14, 15, 16, 19, 23)     # FN_LAYER_HOOK's DMA points (the rest return at once)
HOOK_START = (6, 7, 14, 16, 23)                  # of them, the chain starts: never a read and a write chain at once
                                                 # (the chip's EP: 2.14 cycles a word alone, 75 each together)
G_MIR, G_TCH = 14, 16                            # glob: mirror mask, the last chain start (EMUCLK)


def tcb_ptr(a):
    """A chain pointer to the TCB at a (its IIEP word, 19 bits)."""
    return (a + 5) & 0x7FFFF


def save_at(k):
    return f"SAVE + {k}" if k < SAVE_WORDS else f"GSAVE + {k - SAVE_WORDS}"


class CoreLayout:
    """nam_full_simd's layout fields for the core on the FN map. i0 / i8: the instance's DM / PM base,
    for the absolute addresses in the own instance (L14's stream, the conv biases, the A scratch); None for code
    generation (the code takes them from the table and ASCR_AT at run time)."""

    def __init__(self, i0=None, i8=None, m=MAP):
        self.o = OPTS
        self.staged = frozenset(L.FAR)
        self.layer_hook = "FN_LAYER_HOOK"
        self.ascr_at = GLOB + G_ASCR
        self.standalone = False
        self.i0, self.i8 = i0, i8
        self.wc, self.w1, self.slen, self.cb, self.rb, self.rl = [], [], [], [], [], []
        for l in range(L.NL):
            K = L.K[l]
            self.slen.append(L.stream_words(l))
            if l == 14:
                self.wc.append(None if i0 is None else i0 + m.addr["own_dm.stream.L14"])
            else:
                self.wc.append(m.addr[f"stream.L{l}"])
                assert m.size[f"stream.L{l}"] == self.slen[l]
            self.w1.append(m.addr.get(f"w1.L{l}"))        # none for L22 (skip_last)
            self.cb.append(None if i8 is None else i8 + m.addr["own_pm.bias"] + N.C * l)
            if l in L.FAR:
                self.rb.append(m.addr[f"stage.{L.STAGE_OF[l]}"])
                self.rl.append(K * N.WIN)
                assert m.size[f"stage.{L.STAGE_OF[l]}"] == K * N.WIN
            else:
                self.rb.append(m.addr[f"ring.L{l}"])
                self.rl.append(N.C * N.ring_cols(l))
                assert m.size[f"ring.L{l}"] == self.rl[l]
        self.rb.append(0)                                 # row NL: no ring (the last layer's 1x1 is skipped)
        self.rl.append(0)
        assert self.w1[L.NL - 1] is None and OPTS.skip_last
        self.hw, self.rech, self.table, self.hring = m.addr["head"], m.addr["rech"], m.addr["table"], m.addr["hring"]
        assert (m.size["head"], m.size["rech"], m.size["table"], m.size["hring"]) == \
            (2 * 4 * N.HEAD_TAPS, N.C, (L.NL + 1) * N.TS, 2 * N.BLK * N.C)
        self.inbuf, self.outbuf = IO, IO + 2 * N.BLK
        assert m.size["io"] == 4 * N.BLK
        g = GLOB
        self.nam_in, self.nam_out, self.wh, self.hstart, self.hstart6 = \
            g + G_NAM_IN, g + G_NAM_OUT, g + G_WH, g + G_HSTART, g + G_HSTART6
        self.hbp, self.scp = g + G_HBP, g + G_SCP
        self.ascr_n = N.BLK * OPTS.G + 32
        assert m.own["own_pm.ascr"][2] == self.ascr_n and m.own["own_pm.bias"][2] == N.C * L.NL
        self.ascr = None if i8 is None else i8 + m.addr["own_pm.ascr"]

    def equs(self):
        return dict(NAM_IN=self.nam_in, NAM_OUT=self.nam_out, WH=self.wh, HSTART=self.hstart,
                    HSTART6=self.hstart6, TABLE=self.table, ASCR_AT=self.ascr_at, HRING=self.hring, HW=self.hw,
                    HBP=self.hbp, SCP=self.scp, RECH=self.rech, RB0=self.rb[0], RL0=self.rl[0], TS=N.TS,
                    M1X1RST=2 - 2 * 4 * self.o.G)


def core_layout(i0=None, i8=None):
    return CoreLayout(i0, i8)


def equs(tables_base=None):
    tb = nf.FLOOR_DDR2 if tables_base is None else tables_base
    v = dict(PEYEN=0x200000, ALUSAT=0x2000, BDCST9=0x400000, CBUFEN=0x1000000, SAVE=SAVE, GSAVE=GLOB + G_SAVE,
             IR_TOP=nf.FLOOR_IR_TOP, FN_BASE=L.FN_BASE, ROLE=L.ROLE, PLAY_SLOT=L.PLAY_SLOT, FN_VERSION=FN_VERSION,
             LIMIT=L.LIMIT, FN_IO_IN=IO, FN_IO_OUT=IO + 2 * N.BLK, G_NAM_IN_A=GLOB + G_NAM_IN,
             G_NAM_OUT_A=GLOB + G_NAM_OUT, G_ASCR_A=GLOB + G_ASCR, G_OUTP_A=GLOB + G_OUTP,
             OWN_ASCR=MAP.addr["own_pm.ascr"], BDCST1=0x800000,
             DMAC0=L.DMAC0, DMAC1=L.DMAC1, CPEP0=L.CPEP0, CPEP1=L.CPEP1, ICEP0=L.ICEP0, ICEP1=L.ICEP1, DFLSH=L.DFLSH, DEN_CHEN=L.DEN | L.CHEN,
             DEN_CHEN_TRAN=L.DEN | L.CHEN | L.TRAN, BUSYM=L.DEN | L.DMAS | L.CHS | L.EXTS,
             IDLEM=L.DMAS | L.CHS | L.EXTS, POLLMAX=POLLMAX, TCB_AT=TCB_AT, TCB_G1=TCB_AT + TCBG, TCB_G2=TCB_AT + 2 * TCBG,
             TCB_CP0=5 - 0x80000,
             G_MIR_A=GLOB + G_MIR, G_TCH_A=GLOB + G_TCH, W_DL_A=W_DL, W_T0_A=W_T0, W_TP_A=W_TP, W_TB_A=W_TB,
             W_HI4_A=W_HI4, W_HL4_A=W_HL4, IDLE_WORD=L.IDLE_WORD, RETRY_WINDOW=L.RETRY_WINDOW, LATCH_TRIPS=L.LATCH_TRIPS,
             HOLD_CALLS=HOLD_CALLS, LATCH_HOLD=HOLD_CALLS << 20, OUT_BITS=struct.unpack("<I", struct.pack("<f", L.OUT_MAX))[0],
             HOOK_ACT=sum(1 << k for k in HOOK_ACT), HOOK_START=sum(1 << k for k in HOOK_START),
             MODEL_AT=tb, MODEL_RNG=tb + MODEL_HDR, MODEL_ITEMS=tb + ITEMS_OFF, MODEL_END=tb + len(model_table()),
             MODEL_MAGIC=MODEL_MAGIC, RNG_WORDS=RNG_WORDS, W_RNG_A=W_RNG, KEY_MASK=KEY_MASK, W_PRE_A=W_PRE,
             W_PSUM_A=W_PSUM, INIT_FIRST=INIT_FIRST, PRE_ITEMS=len(model_table()) - ITEMS_OFF,
             W_BASE_A=W_BASE, W_DST_A=W_DST, W_REM_A=W_REM, W_VADD_A=W_VADD, W_OP_A=W_OP, W_SUM_A=W_SUM,
             W_PAT_A=W_PAT, W_FADE_A=W_FADE, W_WLP_A=W_WLP, W_WPTR_A=W_WPTR, W_WREM_A=W_WREM, W_WSUM_A=W_WSUM,
             W_WREF_A=W_WREF, W_LIST=W_LIST, H3_AT=H3_AT, CLS_H=CLS_H, CLS_M=CLS_M, BORROW_MASK=BORROW_MASK,
             SDRAM_NEED=SDRAM_NEED, I0_LO=L.OWN_I0_RANGE[0], I0_HI=L.OWN_I0_RANGE[1] - L.INST_DM_WORDS + 1,
             I8_LO=L.OWN_I8_RANGE[0], I8_HI=L.OWN_I8_RANGE[1] - L.INST_PM_WORDS + 1, BLOCK_CTR=L.BLOCK_CTR,
             FADE_STEP=FADE_STEP, WSUM_WORDS=L.WSUM_WORDS,
             INIT_WORDS=L.INIT_WORDS, FILL_SHIFT=FILL_SHIFT, PDATA=L.PDATA)
    v.update({k: getattr(L, k) for k in dir(L) if k.startswith(("S_", "ST_", "RS_")) and isinstance(getattr(L, k), int)})
    return "".join(f".equ {k}, {x:#x}\n" if x >= 0 else f".equ {k}, {x}\n" for k, x in v.items())


ENTRY = ("CUSTOM_AMP_ENTRY:\nFN_ENTRY:\n    DM(W_T0_A) = EMUCLK;                // t0: the self-check's clock\n"
         "fn_t5ee:\n    DM(SAVE + 0) = MODE1;\n    BIT CLR MODE1 PEYEN | BDCST9;\n"
         "    BIT SET MODE1 CBUFEN;\n" +
         "".join(f"    DM({save_at(k)}) = {r};\n" for k, r in enumerate(SAVED) if k) +
         "".join(f"    {r} = 0;\n" for r in L_ZERO_ENTRY) +
         "    B10 = I1;                           // the block's input and output, through PM (as the NAM kernel)\n"
         "    B11 = I2;\n"
         "    M9 = 1;\n    M10 = 2;\n")

MODES = """fn_mode:
    CALL HV0;                           // hook 0 (hot-load): every call, any state, after the saves
    R0 = FN_VERSION;
    DM(FN_BASE + S_VERSION) = R0;
    R0 = LIMIT;
    DM(FN_BASE + S_LIMIT) = R0;
    R0 = DM(7, I0);                     // the Model knob: an int, or a float (truncated), as the NAM Lite kernel decodes a slot
    R1 = 0x800000;
    COMP(R0, R1);
    IF LT JUMP fn_mint;
    R0 = TRUNC F0;
fn_mint:
    DM(FN_BASE + S_MODEL) = R0;
    R2 = DM(ROLE);
    DM(FN_BASE + S_ROLE) = R2;
    R1 = 1;
    COMP(R2, R1);
    IF NE JUMP fn_role;                 // role != 1 (DSP 0): never computes, never borrows (the reader only)
    JUMP FN_GUARD;                      // role 1: FN_GUARD's checks (in standby too: they fill the state)
FN_STANDBY:
    R0 = ST_STANDBY;
    DM(FN_BASE + S_STATE) = R0;
    R0 = RS_NONE;
    DM(FN_BASE + S_REASON) = R0;
    DM(FN_BASE + S_HOLD) = R0;          // the Model knob off 2 ends a HOLD or LATCHED
fn_peek:                                // the standby path: the reader (a request in the slot) or pass-through
"""

PASS = """fn_pass:                                // output = input, bit-exact
    I10 = B10;
    I11 = B11;
    LCNTR = 16, DO fn_ptl UNTIL LCE;
      R0 = PM(I10, M9);
fn_ptl: PM(I11, M9) = R0;
    JUMP FN_EXIT;
fn_role:
    R0 = ST_STANDBY;
    DM(FN_BASE + S_STATE) = R0;
    R0 = RS_ROLE;
    DM(FN_BASE + S_REASON) = R0;
    JUMP fn_peek;                       // the standby path (never FN_PLAY: the role test comes first)

"""

PLAY_IN = """FN_PLAY:                                // (S_STATE is PLAY; INIT set the core's globals once)
    R3 = DM(FN_BASE + S_PERIOD_MAX);    // R5 = this call's t0 - the last checked call's (FN_GUARD_OK)
    R5 = MAX(R5, R3);
    DM(FN_BASE + S_PERIOD_MAX) = R5;
    R2 = 24;                            // the self-check's entry part; a trip here: not in a layer
    R4 = S_TRIP_ENTRY - S_TRIPS;
    R0 = DM(FN_BASE + S_CYC_LAST);      // the last PLAY call's cycles over LIMIT: trip, nothing computed
    R1 = LIMIT;
    COMPU(R0, R1);
    IF GT JUMP fn_trip;
    R4 = S_TRIP_IDLE - S_TRIPS;
    R0 = DM(IDLE_WORD);                 // stock's live idle % (float) under IDLE_TRIP: trip
    DM(FN_BASE + S_IDLE_LAST) = R0;
    F1 = IDLE_TRIP_F;
    COMP(F0, F1);
    IF LT JUMP fn_trip;
fn_t5in:
    I10 = B10;                          // the 16 input samples to io (B0, beside the weights)
    I4 = FN_IO_IN;
    LCNTR = 16, DO fn_cin UNTIL LCE;
      R0 = PM(I10, M9);
fn_cin: DM(I4, 1) = R0;
    R0 = 0;
    DM(FN_IO_IN + 16) = R0;             // (the core reads one sample past the block; its value is not used)
""".replace("IDLE_TRIP_F", repr(float(L.IDLE_TRIP)))

PLAY_OUT = """fn_out:                                 // the 16 outputs to the stock buffer (core: PEYEN, CBUFEN clear)
    L4 = 0;                             // (FN_WSUM left R3 = 0, R1 = 1.0's bits: the output check's start)
    L11 = 0;
    M9 = 1;
    I4 = FN_IO_OUT;
    I11 = DM(G_OUTP_A);
    LCNTR = 16, DO fn_co UNTIL LCE;
      R3 = MAX(R3, R1), R0 = DM(I4, 1);
fn_co: R1 = R0 AND R7, PM(I11, M9) = R0;
fn_oc:                                  // the output check (the fade's loop comes here too): the largest
    R3 = MAX(R3, R1);                   // |x| bits; above OUT_MAX's, an infinity or a NaN: trip (zeros overwrite it)
    R0 = OUT_BITS;
    R2 = 24;
    R4 = S_TRIP_OUT - S_TRIPS;
    COMP(R3, R0);
    IF GT JUMP fn_trip;
    CALL fn_el;                         // the counters, PLAY blocks only: R0 = this call's cycles
    R1 = DM(FN_BASE + S_CYC_MAX);
    R1 = MAX(R0, R1);
    DM(FN_BASE + S_CYC_MAX) = R1;
    R1 = DM(FN_BASE + S_CYC_MIN);
    R1 = MIN(R0, R1);
    IF EQ R1 = PASS R0;                 // (0: none yet)
    DM(FN_BASE + S_CYC_MIN) = R1;
    R1 = DM(FN_BASE + S_CYC_SUM_LO);
    R2 = DM(FN_BASE + S_CYC_SUM_HI);
    R1 = R1 + R0;
    R2 = R2 + CI;
    DM(FN_BASE + S_CYC_SUM_LO) = R1;
    DM(FN_BASE + S_CYC_SUM_HI) = R2;
    R0 = DM(FN_BASE + S_BLOCKS);
    R0 = R0 + 1;
    DM(FN_BASE + S_BLOCKS) = R0;
    F3 = DM(FN_BASE + S_IDLE_LAST);     // the idle word read at entry
    F1 = DM(FN_BASE + S_IDLE_MIN);
    F1 = MIN(F3, F1);
    IF EQ F1 = PASS F3;                 // (0.0: none yet; a word under IDLE_TRIP tripped)
    DM(FN_BASE + S_IDLE_MIN) = R1;
    R2 = 16;                            // the idle sum: 64-bit, idle % x 65536 a block (fn1_layout: a float sum
    R0 = FIX F3 BY R2;                  // stops growing after about 15 minutes)
    R1 = DM(FN_BASE + S_IDLE_SUM_LO);
    R2 = DM(FN_BASE + S_IDLE_SUM_HI);
    R1 = R1 + R0;
    R2 = R2 + CI;
    DM(FN_BASE + S_IDLE_SUM_LO) = R1;
    DM(FN_BASE + S_IDLE_SUM_HI) = R2;
    CALL HV5;                           // hook 5 (hot-load): a PLAY block's end, the counters done
"""

EXIT = ("FN_EXIT:\nn_back:\n" +
        "".join(f"    {r} = 0;\n" for r in L_ZERO_EXIT) +
        "".join(f"    {r} = DM({save_at(k)});\n" for k, r in enumerate(SAVED) if k) +
        "    MODE1 = DM(SAVE + 0);\n    NOP;\n    RTS (LR);\n")

HOOK = """
FN_LAYER_HOOK:                          // R2 = the layer index (23 = the head), in the core's mode
    BIT CLR MODE1 PEYEN | CBUFEN;       // SISD, no circular buffers: a store writes one word, any I register
    R1 = HOOK_ACT;                      // (this one still runs in SIMD: S1 too, a free register)
    DM(W_HL4_A) = L4;                   // L4 = 0 while in the hook: no circular-buffer wrap can move a pre-modify
    L4 = 0;                             // address through I4, whatever the chip's rule for it
fn_t5d:
fn_hclk:
    R0 = EMUCLK;                        // the deadline: cycles since t0 (unsigned, wraps) against
    R3 = DM(W_T0_A);                    // DL[R2] = LIMIT - REM[R2]; later: the trip, from here
    R0 = R0 - R3;
    DM(W_HI4_A) = I4;
    I4 = R2;
    MODIFY(I4, W_DL_A);                 // DL[R2]: the address in I4 first, then offset 0. On the chip
    R3 = DM(0, I4);                     // DM(W_DL_A, I4) (a 20-bit offset) read 0 (FN1_DIAG, 2026-12-05)
    COMPU(R0, R3);
    IF GT JUMP fn_tdl;
fn_t5de:
    CALL HV2;                           // hook 2 (hot-load): every layer and the head, R2 = the index, R0 = EMUCLK - t0
    BTST R1 BY R2;
    IF NOT SZ JUMP fn_hk;
fn_hx:
    L4 = DM(W_HL4_A);                   // the core's L4 (its head ring) back
    I4 = DM(W_HI4_A);
    BIT SET MODE1 PEYEN | CBUFEN;
    RTS;
fn_hk:                                  // a DMA point: both channels idle first (bounded)
    CALL fn_wait;
    R0 = HOOK_START;
    BTST R0 BY R2;
    IF NOT SZ JUMP fn_hs;
    CALL fn_rec;                        // 3, 10, 15, 19: a chain group found done (before B1 is touched again)
    JUMP fn_hx;
fn_hs:
    I4 = TCB_G2;
    R0 = 16;
    COMP(R2, R0);
    IF EQ JUMP fn_hr;                   // 16: R3 (L20-L22) on channel 0
    R0 = 23;
    COMP(R2, R0);
    IF EQ JUMP fn_hw;                   // the head: W3 (L20-L22 window 0) on channel 1
    I4 = TCB_G1;
    R0 = 14;
    COMP(R2, R0);
    IF EQ JUMP fn_hw;                   // 14: W2 (L11-L13)
    R0 = 7;
    COMP(R2, R0);
    IF EQ JUMP fn_hr;                   // 7: R2 (L11-L13) alone (fn_wait above: W1 done)
    I4 = TCB_AT;                        // 6: W1 (L4-L6's window 0, complete once L5 is done; R1 done at 3)
    JUMP fn_hw;
fn_hr:
    CALL fn_rst;
    JUMP fn_hx;
fn_hw:
    CALL fn_wst;
    JUMP fn_hx;

// Both channels idle (no chain running: DMAS, CHS, EXTS clear), at most POLLMAX status reads; S_POLLS counts the
// reads that found a chain running. The bound reached: fn_fail. R2 = the wait point (kept); R0, R1, R3, R4.
fn_wait:
    R1 = IDLEM;
    R0 = DM(DMAC0);
    R3 = DM(DMAC1);
    R0 = R0 OR R3;
    R0 = R0 AND R1;
    IF EQ RTS;
    R3 = DM(FN_BASE + S_POLLMAX);
fn_wl:
    R3 = R3 - 1;
    IF LE JUMP fn_wd;
    R0 = DM(DMAC0);
    R4 = DM(DMAC1);
    R0 = R0 OR R4;
    R0 = R0 AND R1;
    IF NE JUMP fn_wl;
fn_wd:
    R0 = DM(FN_BASE + S_POLLS);
    R1 = DM(FN_BASE + S_POLLMAX);
    R0 = R0 + R1;
    R0 = R0 - R3;
    DM(FN_BASE + S_POLLS) = R0;
    R3 = PASS R3;
    IF GT RTS;
    JUMP fn_fail;

// S_CH_MAX[k] = max(it, cycles from G_TCH to here), k = (R2 + 1) / 8: 0 R1 (L3), 1 R2 (L10: from R2's start at L7;
// W1, L6's, is waited for at L7 and not timed), 2 W2 (L15; from W2's start) and R3 (L19; from R3's), 3 W3 (after the head,
// R2 = 24). R0, R1, I4.
fn_rec:
    R0 = EMUCLK;
    R1 = DM(G_TCH_A);
    R0 = R0 - R1;
    R1 = R2 + 1;
    R1 = LSHIFT R1 BY -3;
    I4 = R1;
    MODIFY(I4, FN_BASE + S_CH_MAX);
    R1 = DM(0, I4);
    R0 = MAX(R0, R1);
    DM(0, I4) = R0;
    RTS;

// I4 = a group's first TCB: its read chain on channel 0 (HRM: flush, CP 0, enable with CHEN, then CP). R0, R1.
fn_rst:
    DM(G_TCH_A) = EMUCLK;
fn_rst1:
    R0 = DFLSH;
    DM(DMAC0) = R0;
    R0 = 0;
    DM(CPEP0) = R0;
    R0 = DEN_CHEN;
    DM(DMAC0) = R0;
    R0 = I4;
    R1 = TCB_CP0;
    R0 = R0 + R1;
    DM(CPEP0) = R0;
    RTS;

// I4 = a group's first TCB: its write-back chain on channel 1. A layer whose ring is at column 0 this block (bit i
// of G_MIR) writes window 0 to the ring's mirror too: its tap-0 read TCB (done since the group's wait) becomes a
// mirror TCB at the chain's end (FN_DMA_ENTRY puts it back). R0, R1, R3, R7.
fn_wst:
    R7 = DM(G_MIR_A);
    R3 = 0;
""" + "".join(f"""    BTST R7 BY {i};
    IF SZ JUMP fn_wm{i};
    R0 = DM({TCB_W + 6 * i + 2}, I4);
    R1 = {8 * COLS[i]};
    R0 = R0 + R1;
    DM({30 * i + 2}, I4) = R0;
    R0 = {STG[i]:#x};
    DM({30 * i + 5}, I4) = R0;
    DM({30 * i}, I4) = R3;
    R3 = I4;
    R0 = {30 * i + 5 - 0x80000};
    R3 = R3 + R0;
fn_wm{i}:
""" for i in (2, 1, 0)) + f"""    DM({TCB_W + 12}, I4) = R3;
    DM(G_TCH_A) = EMUCLK;
    R0 = DFLSH;
    DM(DMAC1) = R0;
    R0 = 0;
    DM(CPEP1) = R0;
    R0 = DEN_CHEN_TRAN;
    DM(DMAC1) = R0;
    R0 = I4;
    R1 = {TCB_W + 5 - 0x80000};
    R0 = R0 + R1;
    DM(CPEP1) = R0;
    RTS;


// A chain did not end (fn_wait, from its frame), or a channel was on at entry (fn_busy, R2 = 24): S_DMA_FAIL + 1,
// state INIT, reason DMA (a full init); then out of the core, the block silent.
fn_fail:
    POP PCSTK;
fn_busy:
    CALL HV3;                           // hook 3 (hot-load): a DMA failure, R2 = the wait point (24: entry / W3)
    R0 = DM(FN_BASE + S_DMA_FAIL);
    R0 = R0 + 1;
    DM(FN_BASE + S_DMA_FAIL) = R0;
    CALL FN_REINIT;                     // state INIT from the model table's start
    R0 = RS_DMA;
    DM(FN_BASE + S_REASON) = R0;
fn_bx:                                  // (the self-check's trip joins here: R2 = the layer, 24 none)
    R0 = 23;
    COMP(R2, R0);
    IF GT JUMP fn_out0;                 // (24: not in FN_LAYER_HOOK)
// Out of FN_LAYER_HOOK's frame (R2 = its index) and, at layers 0..21, of the core's layer loop (on the chip a DO
// loop holds a PC stack entry too; ssim keeps none, and its POP PCSTK on an empty stack does nothing).
FN_BAIL:
    POP PCSTK;
    R0 = 21;
    COMP(R2, R0);
    IF GT JUMP fn_out0;
    POP LOOP;
    POP PCSTK;
fn_out0:                                // both channels off, 16 zeros out
    BIT CLR MODE1 PEYEN | BDCST1 | BDCST9 | CBUFEN;
    NOP;
    CALL FN_DMA_ABORT;
fn_zero:                                // 16 zeros to the stock output (G_OUTP, written by FN_GUARD), FN_EXIT
    L11 = 0;
    M9 = 1;
    I11 = DM(G_OUTP_A);
    R0 = 0;
    LCNTR = 16, DO fn_zl UNTIL LCE;
fn_zl: PM(I11, M9) = R0;
    JUMP FN_EXIT;
"""

# ---- the self-check's trip, the HOLD countdown, the cycle meter. From FN_LAYER_HOOK (fn_tdl: in
# the hook's frame, SISD, I4 saved), from FN_PLAY's entry checks and from the output check (R2 = 24); R4 = the
# cause's counter - S_TRIPS. S_TRIPS and the cause + 1, S_TRIP_LAYER = R2, S_TRIP_CYC = S_CYC_LAST = the call's
# cycles so far; S_RUN = the trips in a row (each within RETRY_WINDOW PLAY blocks, S_BLOCKS, of the last: W_TB);
# then HOLD for HOLD_CALLS calls (INIT's calls follow: HOLD_BLOCKS silent calls in all) or, at each LATCH_TRIPS-th
# in a row, LATCHED (S_HOLD = LATCH_HOLD = HOLD_CALLS << 20: silent until FN_STANDBY clears S_HOLD, i.e. the Model
# knob leaves 2 or a resync; FN6c's NAM_AFB loads fn6c_tone.TRIP_HOLD = HOLD_CALLS << 2 instead, about 1.8 s, then a
# full INIT as at a HOLD's end: nam_full2_floor / fn6c_tone.apply_trip_hold);
# then FN_BAIL's exit (fn_bx): out of the hook and the core's loop, SIMD off, FN_DMA_ABORT, 16 zeros, FN_EXIT.
# S_REASON and the borrowed memory are left alone (a full INIT follows the hold).
T5 = """fn_t5:
fn_tdl:
    R4 = S_TRIP_DL - S_TRIPS;
FN_TRIP:
    CALL HV4;                           // hook 4 (hot-load): any trip, R2 = the layer (24 none), R4 = the cause
    CALL fn_el;
    DM(FN_BASE + S_TRIP_CYC) = R0;
    DM(FN_BASE + S_TRIP_LAYER) = R2;
    I4 = FN_BASE + S_TRIPS;
    M4 = R4;
    LCNTR = 2, DO fn_tc UNTIL LCE;      // S_TRIPS + 1, then the cause's counter + 1
      R0 = DM(0, I4);
      R0 = R0 + 1;
fn_tc: DM(I4, M4) = R0;
    R0 = DM(FN_BASE + S_BLOCKS);        // within RETRY_WINDOW PLAY blocks of the last trip: one more in a row
    R1 = DM(W_TB_A);
    DM(W_TB_A) = R0;
    R0 = R0 - R1;
    R3 = RETRY_WINDOW;
    COMPU(R0, R3);
    R1 = DM(FN_BASE + S_RUN);
    IF GT R1 = R1 - R1;
    R1 = R1 + 1;
    DM(FN_BASE + S_RUN) = R1;
    R3 = LATCH_TRIPS - 1;
    R1 = R1 AND R3;                     // 0: the LATCH_TRIPS-th in a row
    R0 = ST_HOLD;
    R3 = HOLD_CALLS;
    R6 = LATCH_HOLD;
    IF EQ R3 = R6;                      // (a register move: AZ kept for the next condition)
    IF EQ R0 = R0 + 1;                  // ST_LATCHED
    DM(FN_BASE + S_STATE) = R0;
    DM(FN_BASE + S_HOLD) = R3;
    JUMP fn_bx;
fn_hold:                                // a HOLD / LATCHED call: S_HOLD - 1 kept, zeros (nothing borrowed touched)
    DM(FN_BASE + S_HOLD) = R1;
    JUMP fn_zero;
// R0 = S_CYC_LAST = EMUCLK - t0, the call's cycles so far (unsigned: EMUCLK may wrap). R1.
fn_el:
    R0 = EMUCLK;
    R1 = DM(W_T0_A);
    R0 = R0 - R1;
    DM(FN_BASE + S_CYC_LAST) = R0;
    RTS;
FN_T5_END:
"""
T5_SPANS = [("FN_ENTRY", "FN_T5EE"), ("FN_T5P", "FN_T5PE"), ("FN_NG", "FN_T5HE"), ("FN_PLAY", "FN_T5IN"),
            ("FN_T5W", "FN_T5WE"), ("FN_T5D", "FN_T5DE"), ("FN_T5F", "FN_T5FE"), ("FN_T5G", "FN_FD"), ("FN_OC", "FN_EXIT"),
            ("FN_T5", "FN_T5_END")]   # the self-check's code: [label, label) PC spans (the tests count it apart)


# FN_PLAY, after the input copy (the stock buffers may be in Block 1: no chain runs yet): the DMA entry part.
DMA_ENTRY = f"""FN_DMA_ENTRY:                           // both channels free, the TCBs to this block's columns, then R1
    R2 = 24;                            // (fn_busy: not in the hook)
    R0 = DM(DMAC0);
    R1 = DM(DMAC1);
    R0 = R0 OR R1;
    R1 = BUSYM;
    R0 = R0 AND R1;
    IF NE JUMP fn_busy;
    R0 = 0;                             // both idle: a count / chain pointer an earlier abort left behind cleared
    DM(ICEP0) = R0;                     // (only here, after idle: Lite's PR #1, m_idle)
    DM(CPEP0) = R0;
    DM(ICEP1) = R0;
    DM(CPEP1) = R0;
    I4 = DM(2, I3);                     // the instance struct (call-list entry + 2) -> its SDRAM block (+ 6)
    R8 = DM(6, I4);
    I5 = TCB_AT;
    M5 = -6;
    R13 = {N.WIN};
    R14 = {11 - 0x80000};
    R7 = 0;
    LCNTR = 3, DO fn_tg UNTIL LCE;      // the three groups
""" + "".join(f"""      R{'9 = R8' if i == 0 else '1 = ' + str(SDO[i])};
{'' if i == 0 else '      R9 = R8 + R1;' + chr(10)}      R10 = {8 * COLS[i]};
      R11 = {8 * DS[i]};
      R12 = {STG[i] + N.WIN:#x};
      R6 = {1 << i};
      M4 = {TCB_W + 6 * i + 2 - 30 * i};
      CALL fn_tl;
      MODIFY(I5, {34 if i < 2 else TCBG - 56});
""" for i in range(3)) + f"""      R1 = {SDG};
fn_tg: R8 = R8 + R1;
    DM(G_MIR_A) = R7;
    I4 = TCB_AT;
    CALL fn_rst;                        // R1: L4, L5, L6 into stage.1..3, windows 1..5
    CALL HV1;                           // hook 1 (hot-load): the core's start, R1 running
"""

# One far layer's TCBs for this block: its write-back's EIEP 16 columns on (mod the ring), its 5 reads' from that
# (tap j: (5 - j) d columns back, mod the ring), its tap-0 read TCB's CP and IIEP as built (fn_wst may have made it
# a mirror TCB). I5 = the layer's first read TCB (returns 4 words before it); M4 = from there to its write-back's
# EIEP; R9 = the ring, R10 = 8 cols, R11 = 8 d, R12 = window 1; R13 = 128, R14 = 11 - 0x80000, M5 = -6;
# R6 = the layer's bit, R7 |= it if column 0 (the mirror). R0, R1, R2.
TL = """fn_tl:
    R0 = DM(M4, I5);
    R0 = R0 + R13;
    R1 = R9 + R10;
    COMP(R0, R1);
    IF GE R0 = R0 - R10;
    COMP(R0, R9);
    IF EQ R7 = R7 OR R6;
    DM(M4, I5) = R0;
    R1 = I5;
    R1 = R1 + R14;
    DM(0, I5) = R1;
    DM(5, I5) = R12;
    MODIFY(I5, 26);
    R1 = R0 - R11;
    LCNTR = 5, DO fn_tt UNTIL LCE;
      R2 = R1 + R10;
      COMP(R1, R9);
      IF GE R2 = PASS R1;
fn_tt: R1 = R1 - R11, DM(I5, M5) = R2;
    RTS;
"""

# FN_PLAY, after the core (its EXIT cleared SIMD; L4 = 0, as the core leaves L4 = 256: no circular-buffer wrap can
# move fn_rec's address through I4): W3 waited for, both channels off.
DMA_EXIT = """fn_w3:                                  // W3 (waited for after the head), then both channels off
fn_t5w:
    R7 = 0x7FFFFFFF;                    // the output check's mask (|x| as an int: FN_WSUM keeps R7)
fn_t5we:
    R2 = 24;
    L4 = 0;                             // the core leaves its L4 = 256: fn_rec's pre-modify through I4 would wrap
    CALL fn_wait;
    CALL fn_rec;
    R0 = 0;
    DM(DMAC0) = R0;
    DM(DMAC1) = R0;
    JUMP FN_WSUM;                       // the rolling checksum, then fn_out or the fade
"""


# ---- the checks of FN_GUARD, INIT from the built-in model, the call gap, the rolling checksum,
# the fade-in. The kernel's work words: state words 64..127 (the rest of the state's 128 reserved words; not boot
# data) and state.pad (the rolling checksum's run list). Both are in R3', static, the kernel's own.
WK = L.FN_BASE + L.STATE_WORDS
W_BASE = WK                              # 4: the bases an item's selector picks: 0, I0, I8, the SDRAM block
W_DST, W_REM, W_VADD, W_OP, W_SUM = WK + 4, WK + 5, WK + 6, WK + 7, WK + 8    # INIT's place inside an item
W_PAT = WK + 9                           # 8: the pattern a fill item repeats
W_FADE = WK + 17                         # the fade's gain for the next sample (float; above 1: no fade)
W_WLP, W_WPTR, W_WREM, W_WSUM, W_WREF = WK + 18, WK + 19, WK + 20, WK + 21, WK + 22   # the rolling checksum
W_PRE, W_PSUM = WK + 23, WK + 24        # the read-only pre-pass: the next table word to sum (0: not begun,
                                         # MODEL_END: done, the sum right); its partial sum
W_DL = WK + 25                           # 24: the deadline table DL[0..23] (INIT copies it)
W_T0, W_TP, W_TB, W_HI4 = WK + 49, WK + 50, WK + 51, WK + 52   # t0 (entry), the last checked call's t0, S_BLOCKS
                                         # at the last trip, the hook's I4 (all Block 0: no fetch stall)
W_HL4 = WK + 53                          # the hook's L4 (the core's; L4 = 0 inside the hook)
W_END = WK + 54                          # words WK + 54 .. FN_BASE + 127 are free
W_LIST = MAP.addr["state.pad"]           # the rolling checksum's runs: [address | length << 22, sum] ..., 0, 0
assert W_END <= L.FN_BASE + L.STATE_RESERVED and MAP.span["state.pad"][1] == L.FN_BASE
RNG_N = 64                               # INIT's destination ranges (an item's header bits 26-31 pick one)
RNG_WORDS = 2 * RNG_N
W_RNG = MAP.span["io"][1]                # RNG_WORDS in R3' after io (no map item there): the ranges, copied from the
R3_HI = L.REGIONS["R3"][1]               # model table by the pre-pass (the words it summed are the words it keeps)
assert MAP.span["io"][0] >= L.REGIONS["R3"][0] and W_RNG + RNG_WORDS <= R3_HI
assert not any(a < W_RNG + RNG_WORDS and W_RNG < b for a, b in MAP.span.values())
MODEL_MAGIC = 0x464E4D31                 # "FNM1": the model table's first word
MODEL_HDR = 3                            # MODEL_MAGIC, the count of the words after these 3, their 32-bit wrapping sum
SEL_ABS, SEL_I0, SEL_I8, SEL_SD = range(4)
F_FILL, F_FREE = 1 << 24, 1 << 25        # item header flags (below)
KEY_MASK = 0x033FFFFF                    # a header's offset, base, F_FILL, F_FREE (not the value base, not the range)
RNG_NONE = (0x7FFFFFFF, 0)               # an unused range: matches no item
BUILTIN_SUM = 0x5BFB5131                 # the built-in table's sum in the first releases (fn1_layout.LIMIT_V1), kept in every one:
#                                          a stored capture brings the sum of its whole table, structure words included
RUN_MAX = 512                            # the rolling checksum's runs: at most this many words (multiples of 8)
SDRAM_NEED = MAP.sdram_total             # the far rings and their mirrors (0xBD00)
FADE_STEP = struct.unpack("<I", struct.pack("<f", 1.0 / L.FADE_SAMPLES))[0]
H3_AT = L.BOOT_CLASS[4][0][0]            # fx.4's harness class word; record n's at + 128 (n - 4), its model's + 16
CLS_H, CLS_M = L.BOOT_CLASS[4][0][1], L.BOOT_CLASS[4][1][1]
assert all(L.BOOT_CLASS[n] == [(H3_AT + 128 * (n - 4), CLS_H), (H3_AT + 128 * (n - 4) + 16, CLS_M)]
           for n in L.BORROW) and min(L.BORROW) == 4 and max(L.BORROW) == 15
BORROW_MASK = sum(1 << n for n in L.BORROW)
M32 = 0xFFFFFFFF
_SENT = ((0x10000000, 0x20000000), (0x30000000, 0x28000000))   # stand-in I0 / I8 for the packer: two sets


def _bits(k, v):
    return struct.unpack("<I", struct.pack("<f", v))[0] if k == "f" else v & M32


def _f32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def a2_nam_path():
    """A local A2 8-channel Full .nam capture for debug and overlay comparison builds: the absolute path in the
    environment variable NAM_FULL_A2 (the capture is not part of the repository)."""
    p = os.environ.get("NAM_FULL_A2")
    if not p:
        raise SystemExit("NAM_FULL_A2 is not set: set it to the absolute path of the A2 8-channel Full .nam capture "
                         "(a debug / comparison build's built-in table)")
    if not os.path.isfile(p):
        raise SystemExit(f"NAM_FULL_A2={p}: no such file")
    return p


def builtin_weights():
    """The Full weights built into the image's table: the A2 8-channel generator's structure with every
    weight 0.0 (a blank table: the Full is silent until a stored capture is pushed). NAM_FULL_A2 set (a debug or
    overlay comparison build): that capture's 8-channel weights instead."""
    if "w" not in _MODEL:
        import a2_ref
        _MODEL["w"] = a2_ref.load(a2_nam_path(), L.C) if os.environ.get("NAM_FULL_A2") else \
            [0.0] * a2_ref.n_weights(L.C)
    return _MODEL["w"]


_MODEL = {}


def _place(a, i0, i8):
    if i0 <= a < i0 + L.INST_DM_WORDS:
        return SEL_I0, a - i0
    if i8 <= a < i8 + L.INST_PM_WORDS:
        return SEL_I8, a - i8
    assert 0 <= a < 0x100000, hex(a)
    return SEL_ABS, a


def init_image(w):
    """What INIT writes, position-independent: (fills, copies, runs, Bl). fills = [(sel, offset, count, the 8-word
    pattern, free)] (the rings at a2_ref's zero state: 0 - B_l per channel; the head ring 0); copies = {(sel,
    offset): (word, value selector)} (nam_full_simd.pack's words, the TCBs at time 0, the rolling checksum's list,
    S_WSUM_REF); runs = [(sel, offset, count, sum)] (the weight words the rolling checksum covers). The
    own-instance words and values are found by packing with two stand-in I0 / I8 sets."""
    packs = []
    for i0, i8 in _SENT:
        _, words, Bl = N.pack(w, OPTS, CoreLayout(i0, i8))
        packs.append(words)
    (i0a, i8a), (i0b, i8b) = _SENT
    wa, wb = packs
    assert len(wa) == len(wb)
    vsel_of = {0: SEL_ABS, (i0b - i0a) & M32: SEL_I0, (i8b - i8a) & M32: SEL_I8}
    copies = {}
    for a, (k, v) in wa.items():
        sel, off = _place(a, i0a, i8a)
        kb, vb = wb[(0, i0b, i8b)[sel] + off]
        x = _bits(k, v)
        vsel = vsel_of[(_bits(kb, vb) - x) & M32]
        copies[(sel, off)] = ((x - (0, i0a, i8a)[vsel]) & M32, vsel)
    sd = 0x100000
    ta, tb = tcb_image(0, 0), tcb_image(sd, 0)
    for a, x in ta.items():
        assert tb[a] - x in (0, sd)
        copies[(SEL_ABS, a)] = (x, SEL_SD if tb[a] != x else SEL_ABS)
    # the rolling checksum: every weight word but the layer table's (fields 2, 3 change every block) and glob's
    tlo, thi = MAP.span["table"]
    wts = sorted(k for k in ((sel, off) for sel, off in (_place(a, i0a, i8a) for a in wa))
                 if not (k[0] == SEL_ABS and (tlo <= k[1] < thi or GLOB <= k[1] < GLOB + GLOB_WORDS)))
    runs, i = [], 0
    while i < len(wts):
        j = i
        while j + 1 < len(wts) and wts[j + 1] == (wts[i][0], wts[i][1] + j + 1 - i):
            j += 1
        n = j + 1 - i
        assert n % 8 == 0, (wts[i], n)
        parts = -(-n // RUN_MAX)
        size = -(-n // parts // 8) * 8
        for p in range(0, n, size):
            m = min(size, n - p)
            sel, off = wts[i][0], wts[i][1] + p
            runs.append((sel, off, m, sum(copies[(sel, off + q)][0] for q in range(m)) & M32))
        i = j + 1
    lst = []
    for sel, off, m, ref in runs:
        lst += [(off | m << 22, sel), (ref, SEL_ABS)]
    lst += [(0, SEL_ABS), (0, SEL_ABS)]
    assert len(lst) <= MAP.size["state.pad"], len(lst)
    for k, (x, vsel) in enumerate(lst):
        copies[(SEL_ABS, W_LIST + k)] = (x, vsel)
    copies[(SEL_ABS, L.FN_BASE + L.S_WSUM_REF)] = (sum(r[3] for r in runs) & M32, SEL_ABS)
    for a, x in ((W_FADE, FADE_STEP), (W_WLP, W_LIST), (W_WPTR, 0), (W_WREM, 0), (W_WSUM, 0), (W_WREF, 0)):
        copies[(SEL_ABS, a)] = (x, SEL_ABS)           # PLAY's start: the fade's first gain, the checksum's first run
    copies[(SEL_ABS, GLOB + G_NAM_IN)] = (IO, SEL_ABS)            # the core's globals (set once, here)
    copies[(SEL_ABS, GLOB + G_NAM_OUT)] = (IO + 2 * N.BLK, SEL_ABS)
    copies[(SEL_ABS, GLOB + G_ASCR)] = (MAP.addr["own_pm.ascr"], SEL_I8)
    assert len(L.DL) == L.NL + 1
    for l, x in enumerate(L.DL):                      # the deadline table
        copies[(SEL_ABS, W_DL + l)] = (x & M32, SEL_ABS)
    fills = []
    for l in range(L.NL):
        pat = [_f32(0.0 - float(Bl[l][ch])) for ch in range(L.C)]
        if l in L.FAR:
            fills.append((SEL_SD, MAP.sdram[l][0], MAP.sdram[l][1] + L.C * 16, pat, False))
        else:
            fills.append((SEL_ABS, MAP.addr[f"ring.L{l}"], MAP.size[f"ring.L{l}"], pat, True))
    fills.append((SEL_ABS, MAP.addr["hring"], MAP.size["hring"], [0] * 8, True))
    fills.sort(key=lambda f: not f[4])                    # the free (internal) fills first
    return fills, copies, runs, Bl


def _hdr(sel, off, n, vsel=SEL_ABS, flags=0):
    assert 0 <= off < 1 << 20 and 0 < n < 1 << 16
    return [off | sel << 20 | vsel << 22 | flags, n]


def _ranges(items):
    """INIT's destination ranges: per (base, F_FILL, F_FREE) the items' destinations merged where they touch (never
    across a word no item writes). [(lo | key, hi | key)], key = the header bits KEY_MASK keeps above the offset.
    Each must lie in the kernel's own or borrowed memory: I0 / I8 items inside the instance (INST_DM_WORDS /
    INST_PM_WORDS), SDRAM items inside SDRAM_NEED, absolute items inside a B0 / B1 / B3 region and off INIT's and
    the pre-pass's own words, the range list, and the state words (S_WSUM_REF the one exception)."""
    spans = {}
    for h, n in items:
        spans.setdefault(h & KEY_MASK & ~0xFFFFF, []).append((h & 0xFFFFF, (h & 0xFFFFF) + n))
    out = []
    for key in sorted(spans):
        v = sorted(spans[key])
        cur = list(v[0])
        for a, b in v[1:]:
            if a <= cur[1]:
                cur[1] = max(cur[1], b)
            else:
                out.append((cur[0] | key, cur[1] | key))
                cur = [a, b]
        out.append((cur[0] | key, cur[1] | key))
    regs = [(a, b) for bank in ("B0", "B1", "B3") for _, a, b, _ in MAP.regions[bank]]
    keep_out = [(WK, W_PAT), (W_PRE, W_DL), (W_DL + L.NL + 1, L.FN_BASE + L.STATE_RESERVED), (W_RNG, W_RNG + RNG_WORDS),
                (L.FN_BASE, L.FN_BASE + L.S_WSUM_REF), (L.FN_BASE + L.S_WSUM_REF + 1, L.FN_BASE + L.STATE_WORDS)]
    for lo, hi in out:
        sel, a, b = lo >> 20 & 3, lo & 0xFFFFF, hi & 0xFFFFF
        assert a < b and b - a < 1 << 16 and b < 1 << 20
        lim = (None, L.INST_DM_WORDS, L.INST_PM_WORDS, SDRAM_NEED)[sel]
        if lim is not None:
            assert b <= lim, (hex(lo), hex(hi))
        else:
            assert any(r0 <= a and b <= r1 for r0, r1 in regs), (hex(a), hex(b))
            assert not any(a < k1 and k0 < b for k0, k1 in keep_out), (hex(a), hex(b))
    assert len(out) <= RNG_N, len(out)
    return out


def model_table(w=None):
    """The model table, one read-only run after Blob 0 at tables_base: [MODEL_MAGIC, the count of the
    words after these 3, their 32-bit wrapping sum] + [RNG_WORDS] + the range list (RNG_N pairs [lo, hi]: _ranges,
    then RNG_NONE) + the items in copy order. Item = [header, count] + payload. Header: the destination offset
    (bits 0-19) from the base selected by bits 20-21 (0 none, 1 I0, 2 I8, 3 the instance's SDRAM block), the value
    base added to each copied word by bits 22-23 (same codes), F_FILL (bit 24: no payload; count words of the
    8-word pattern last copied to W_PAT, repeated), F_FREE (bit 25: an internal fill, outside INIT's slice budget),
    the range k (bits 26-31) that must hold the item: lo_k <= header & KEY_MASK and (header & KEY_MASK) + count <=
    hi_k. Order: per fill a copy of its pattern to W_PAT and the fill (free fills first), then the copies grouped
    into runs of the same base and value base. Position-independent; w: the a2_ref weights (default the built-in
    model)."""
    key = None if w is None else id(w)
    if key in _TABLES:
        return list(_TABLES[key])
    fills, copies, _, _ = init_image(builtin_weights() if w is None else w)
    its = []                                              # [(header, count, payload)]
    for sel, off, n, pat, free in fills:
        its.append((*_hdr(SEL_ABS, W_PAT, 8), pat))
        its.append((*_hdr(sel, off, n, flags=F_FILL | (F_FREE if free else 0)), []))
    keys = sorted(copies)
    i = 0
    while i < len(keys):
        sel, off = keys[i]
        vsel = copies[keys[i]][1]
        j = i
        while j + 1 < len(keys) and keys[j + 1] == (sel, off + j + 1 - i) and copies[keys[j + 1]][1] == vsel:
            j += 1
        its.append((*_hdr(sel, off, j + 1 - i, vsel), [copies[k][0] for k in keys[i:j + 1]]))
        i = j + 1
    assert not any(SEL_ABS == k[0] and WK <= k[1] < W_FADE for k in copies)  # never INIT's own (W_PAT: its fills)
    rng = _ranges([(h, n) for h, n, _ in its])
    items = []
    for h, n, pay in its:
        key = h & KEY_MASK
        k = next(k for k, (lo, hi) in enumerate(rng) if lo <= key and key + n <= hi)
        items += [h | k << 26, n] + pay
    lst = [x for r in rng + [RNG_NONE] * (RNG_N - len(rng)) for x in r]
    body = [RNG_WORDS] + lst + items
    assert len(rng) < RNG_N                               # the last, unused range's hi takes up what changed structure words (the
    body[RNG_WORDS] = ((BUILTIN_SUM - sum(body)) & M32 if w is None else   # deadlines) add to the sum; its lo alone refuses every item
                       model_table()[MODEL_HDR + RNG_WORDS])
    tab = [MODEL_MAGIC, len(body), sum(body) & M32] + body
    _TABLES[key] = tab
    if w is None:
        _TABLES[id(builtin_weights())] = tab
    return list(tab)


_TABLES = {}
ITEMS_OFF = MODEL_HDR + 1 + RNG_WORDS    # the items' first word in the table


FILL_SHIFT = 3                           # INIT: a fill's words written for one of the budget, 1 << FILL_SHIFT
FILL_WORDS = 1 << FILL_SHIFT
INIT_FIRST = L.INIT_WORDS - 1 - RNG_WORDS      # the pre-pass's first call: the range list (its length word and
assert INIT_FIRST >= 8                          # RNG_WORDS) and this many item words, INIT_WORDS table words in all


def pre_calls(tab=None):
    """The read-only pre-pass's calls (fix I1): it sums the table's words after the header, INIT_WORDS a call (the
    first call's include the range list it copies to W_RNG); the last call gives the verdict."""
    tab = model_table() if tab is None else tab
    body = len(tab) - MODEL_HDR
    assert len(tab) - ITEMS_OFF >= 1 and body > L.INIT_WORDS
    return -(-body // L.INIT_WORDS)


def init_calls(tab=None):
    """The calls FN_INIT takes for model table tab (default the built one), as the kernel slices it: the pre-pass's
    (pre_calls()), then INIT_WORDS SDRAM words a call (a header 2, a copied word 1, a fill's column of FILL_WORDS
    words 1; an F_FREE fill all at once, outside the budget; a header is read even past the budget), the last item's
    call setting PLAY."""
    tab = model_table() if tab is None else tab
    k, rem, fill, free, calls = ITEMS_OFF, 0, False, False, pre_calls(tab)
    while True:
        calls += 1
        b = L.INIT_WORDS
        while True:
            if rem == 0:
                if k >= len(tab):
                    return calls
                h, rem = tab[k], tab[k + 1]
                k += 2 + (0 if h & F_FILL else rem)
                b -= 2
                fill, free = bool(h & F_FILL), bool(h & F_FREE)
            if free:
                x = rem
            else:
                x = min(rem, b * FILL_WORDS if fill else b)
                b -= x // FILL_WORDS if fill else x
                if x <= 0:
                    break
            rem -= x


HOLD_CALLS = 1435                        # a trip's HOLD calls: HOLD_BLOCKS - init_calls() (build() checks it)


# The checks of FN_GUARD (role 1, every call), the dispatch, INIT, FN_REINIT, the rolling checksum and the fade:
# one block of code, FN_GUARD .. FN_T4_END (the tests count the instructions spent in it).
T4 = """
FN_GUARD:                               // role 1: FN_GUARD's checks; they also fill the state in standby (read A)
    DM(G_OUTP_A) = I2;                  // the stock output: every silent path writes its zeros there
    DM(FN_BASE + S_I0) = I0;
    DM(FN_BASE + S_I8) = I8;
    DM(W_BASE_A + 1) = I0;
    DM(W_BASE_A + 2) = I8;
    I4 = DM(2, I3);                     // the instance struct -> its SDRAM block [+6, +7)
    R8 = DM(6, I4);
    R9 = DM(7, I4);
    DM(FN_BASE + S_SDRAM) = R8;
    DM(FN_BASE + S_SDRAM_END) = R9;
    DM(W_BASE_A + 3) = R8;
    I4 = H3_AT;                         // the interlock: each record's H3 class words, fx.4 .. fx.15 (fx.13 masked)
    M4 = 16;
    M5 = 112;
    R10 = 0;
    R11 = 0x10;
    R12 = CLS_H;
    R13 = CLS_M;
    R0 = DM(I4, M4);
    LCNTR = 12, DO fn_ib UNTIL LCE;
      R0 = R0 XOR R12, R1 = DM(I4, M5);
      R1 = R1 XOR R13;
      R0 = R0 OR R1;
      IF NE R10 = R10 OR R11;
fn_ib: R11 = R11 + R11, R0 = DM(I4, M4);
    R0 = BORROW_MASK;
    R10 = R10 AND R0;
    DM(FN_BASE + S_NOTBOOT_MASK) = R10;
    R12 = RS_NONE;                      // the reason: the first failing check in FN_GUARD's order wins
    R0 = RS_NOT_BOOT;
    R10 = PASS R10;
    IF NE R12 = PASS R0;
    R0 = RS_SDRAM_SMALL;
    R9 = R9 - R8;
    R1 = SDRAM_NEED;
    COMP(R9, R1);
    IF LT R12 = PASS R0;
    R0 = RS_WRONG_RECORD;
    R2 = I8;
    R1 = I8_LO;
    COMP(R2, R1);
    IF LT R12 = PASS R0;
    R1 = I8_HI;
    COMP(R2, R1);
    IF GE R12 = PASS R0;
    R2 = I0;
    R1 = I0_LO;
    COMP(R2, R1);
    IF LT R12 = PASS R0;
    R1 = I0_HI;
    COMP(R2, R1);
    IF GE R12 = PASS R0;
    R0 = DM(FN_BASE + S_MODEL);
    R1 = PLAY_SLOT;
    COMP(R0, R1);
    IF NE JUMP FN_STANDBY;
    R12 = PASS R12;
    IF NE JUMP fn_refuse;
FN_GUARD_OK:                            // every check passed: borrowed memory may be read and written in this call
    BIT CLR MODE1 ALUSAT;               // integer adds wrap from here (the sums; MODE1 restored at FN_EXIT)
fn_t5p:
    R5 = DM(W_T0_A);                    // the period: R5 = t0 - the last checked call's t0 (FN_PLAY
    R3 = DM(W_TP_A);                    // keeps the largest; R5 lives until there)
    DM(W_TP_A) = R5;
    R5 = R5 - R3;
fn_t5pe:
    R0 = DM(BLOCK_CTR);                 // the call gap: the stock block counter against the last call's + 1
    R1 = DM(FN_BASE + S_LAST_CTR);
    DM(FN_BASE + S_LAST_CTR) = R0;
    R1 = R1 + 1;
    COMP(R0, R1);
    IF EQ JUMP fn_ng;
    R0 = DM(FN_BASE + S_GAPS);
    R0 = R0 + 1;
    DM(FN_BASE + S_GAPS) = R0;
    CALL FN_REINIT;
fn_ng:
    R1 = DM(FN_BASE + S_HOLD);          // HOLD / LATCHED: silent while S_HOLD counts down to 0
    R1 = R1 - 1;
    IF GE JUMP fn_hold;
fn_t5he:
    R0 = DM(FN_BASE + S_STATE);
    R1 = ST_PLAY;
    COMP(R0, R1);
    IF EQ JUMP FN_PLAY;
    R1 = ST_INIT;
    COMP(R0, R1);
    IF EQ JUMP FN_INIT;
    R0 = DM(FN_BASE + S_REASON);        // (only REFUSED carries CHECKSUM: REINIT and standby write NONE)
    R1 = RS_CHECKSUM;
    COMP(R0, R1);
    IF EQ JUMP fn_zero;                 // the model table failed its sum: silent until a call gap
    CALL FN_REINIT;                     // any other state (boot, standby, refused): a full init
FN_INIT:                                // INIT: a slice of the model table, zeros out
    R0 = DM(MODEL_AT);
    R1 = MODEL_MAGIC;
    COMP(R0, R1);
    IF NE JUMP fn_cks;                  // no model table: refused, CHECKSUM
    M4 = 1;
    M5 = 1;
    B12 = W_PAT_A;                      // a fill's pattern, circular
    L12 = 8;
    R0 = DM(W_PRE_A);                   // the read-only pre-pass first (fix R13; fix I1: INIT_WORDS table words a
    R5 = MODEL_END;                     // call): W_PRE = the next word to sum (0: not begun; MODEL_END: all summed,
    R4 = R5 - R0;                       // the sum right); R4 = the words left
    IF EQ JUMP fn_go;
    R2 = INIT_WORDS;                    // this call's budget: table words (the magic word aside)
    I5 = R0;
    R1 = DM(W_PSUM_A);
    R0 = PASS R0;
    IF NE JUMP fn_ps;
    I5 = MODEL_RNG;                     // the first slice: the range list to W_RNG; the words summed are the words kept
    R1 = DM(I5, M5);
    I4 = W_RNG_A;
    LCNTR = RNG_WORDS, DO fn_pc UNTIL LCE;
      R0 = DM(I5, M5);
      R1 = R1 + R0;
fn_pc: DM(I4, M4) = R0;
    DM(W_SUM_A) = R1;                   // (INIT's own sum, checked at its end, starts with the list's)
    R2 = INIT_FIRST;                    // the first slice's budget left: INIT_WORDS - 1 - RNG_WORDS
    R4 = PRE_ITEMS;                     // the items' words, all left
fn_ps:                                  // a sum only: nothing written but the kernel's own words
    R3 = MIN(R4, R2);                   // this call's words (>= 1: R4 > 0, R2 > 0)
    R0 = 0;
    LCNTR = R3, DO fn_pl UNTIL LCE;
fn_pl: R1 = R1 + R0, R0 = DM(I5, M5);
    R1 = R1 + R0;
    DM(W_PSUM_A) = R1;
    DM(W_PRE_A) = I5;
    COMP(R3, R4);
    IF NE JUMP fn_zero;                 // more to sum: the next call
    R0 = DM(MODEL_AT + 2);
    COMP(R0, R1);
    IF NE JUMP fn_cks;                  // not the table built: refused before INIT wrote anything
    JUMP fn_zero;
fn_go:
    R1 = DM(W_SUM_A);
    R2 = DM(W_REM_A);
    R6 = DM(W_VADD_A);
    R7 = DM(W_OP_A);
    I4 = DM(W_DST_A);
    I5 = DM(FN_BASE + S_INIT_POS);
    MODIFY(I5, MODEL_ITEMS);
    R3 = INIT_WORDS;                    // this call's budget: SDRAM words read or written
    R9 = 2;
    R10 = 7;
    R15 = KEY_MASK;
fn_it:
    R2 = PASS R2;
    IF NE JUMP fn_ic;
    R0 = I5;                            // the next item
    R5 = MODEL_END;
    COMP(R0, R5);
    IF GE JUMP fn_ifin;
    R0 = DM(I5, M5);                    // header: offset | base << 20 | value base << 22 | F_FILL | F_FREE
    R2 = DM(I5, M5);                    // count
    R1 = R1 + R0;
    R1 = R1 + R2;
    R3 = R3 - R9;                       // (the header's two words count)
    R5 = LSHIFT R2 BY -16;              // the run-time bounds (fix R13, R14): 1 <= count <= 0xFFFF (a constant
    R5 = PASS R5;                       // of the image, whatever the table says), and the item inside its range k
    IF NE JUMP fn_cks;                  // (header bits 26-31): F_FREE only on a fill, every destination one where
    R2 = PASS R2;                       // the built table writes. No addition can wrap: count < 2^16, offsets and
    IF EQ JUMP fn_cks;                  // range words < 2^26, so ALUSAT (MODE1, inherited) changes nothing here
    R5 = FEXT R0 BY 26:6;
    R5 = R5 + R5;
    M6 = R5;
    I4 = W_RNG_A;
    R11 = DM(M6, I4);                   // lo | key
    I4 = W_RNG_A + 1;
    R12 = DM(M6, I4);                   // hi | key
    R13 = R0 AND R15;
    COMP(R13, R11);
    IF LT JUMP fn_cks;
    R12 = R12 - R13;                    // the room left in the range: hi - (offset | key) >= count
    COMP(R2, R12);
    IF GT JUMP fn_cks;
    R7 = LSHIFT R0 BY -24;
    R5 = R2 AND R10;                    // a fill: whole 8-word columns
    BTST R7 BY 0;
    IF SZ R5 = R5 XOR R5;
    IF NE JUMP fn_cks;
    I4 = W_BASE_A;
    R5 = FEXT R0 BY 22:2;
    M6 = R5;
    R6 = DM(M6, I4);                    // the value base
    R5 = FEXT R0 BY 20:2;
    M6 = R5;
    R5 = DM(M6, I4);                    // the destination base
    R0 = FEXT R0 BY 0:20;
    R0 = R0 + R5;
    I4 = R0;
fn_ic:                                  // R2 > 0 words of the item left
    R0 = PASS R2, R5 = R3;
    BTST R7 BY 1;
    IF NOT SZ JUMP fn_in;               // F_FREE: all of it now
    BTST R7 BY 0;                       // a fill only writes: FILL_WORDS words (a whole column) for one of the
    IF NOT SZ R5 = ASHIFT R3 BY FILL_SHIFT;     // budget (SZ stays clear: a result of 0 is a budget used up)
    R0 = MIN(R2, R5);
    R5 = PASS R0;
    IF NOT SZ R5 = ASHIFT R0 BY -FILL_SHIFT;
    IF LE JUMP fn_ix;                   // the budget is used up
    R3 = R3 - R5;
fn_in:
    R2 = R2 - R0;
    BTST R7 BY 0;
    IF NOT SZ JUMP fn_if;
    LCNTR = R0, DO fn_cl UNTIL LCE;     // a copy: summed, the value base added
      R0 = DM(I5, M5);
      R1 = R1 + R0;
      R0 = R0 + R6;
fn_cl: DM(I4, M4) = R0;
    JUMP fn_it;
fn_if:                                  // a fill (R0 >= 8 words, a multiple of 8): the pattern repeated
    I12 = W_PAT_A;
    R4 = PM(I12, M9);
    LCNTR = R0, DO fn_fl UNTIL LCE;
fn_fl: DM(I4, M4) = R4, R4 = PM(I12, M9);
    JUMP fn_it;
fn_ifin:                                // every item done: the sum, then PLAY from the next call (the table has
    R0 = DM(MODEL_AT + 2);              // set the fade's first gain and the rolling checksum's start)
    COMP(R0, R1);
    IF NE JUMP fn_cks;
    R0 = ST_PLAY;
    DM(FN_BASE + S_STATE) = R0;
    R0 = RS_NONE;                       // (a DMA failure's reason kept through INIT; PLAY: none)
    DM(FN_BASE + S_REASON) = R0;
fn_ix:                                  // where the slice stopped
    DM(W_SUM_A) = R1;
    DM(W_REM_A) = R2;
    DM(W_VADD_A) = R6;
    DM(W_OP_A) = R7;
    DM(W_DST_A) = I4;
    MODIFY(I5, -MODEL_ITEMS);
    DM(FN_BASE + S_INIT_POS) = I5;
    JUMP fn_zero;
fn_cks:
    R12 = RS_CHECKSUM;
    JUMP fn_rf;
fn_refuse:                              // a check failed: silent, nothing borrowed touched
    R0 = RS_NOT_BOOT;
    COMP(R12, R0);
    IF NE JUMP fn_rf;
    R0 = DM(FN_BASE + S_NOTBOOT_CNT);
    R0 = R0 + 1;
    DM(FN_BASE + S_NOTBOOT_CNT) = R0;
fn_rf:
    R0 = ST_REFUSED;
    DM(FN_BASE + S_STATE) = R0;
    DM(FN_BASE + S_REASON) = R12;
    JUMP fn_zero;

// INIT from the model table's start, from any state (S_INITS + 1, reason NONE); the next Model 2 call whose checks
// pass runs it. SISD (PEYEN clear). R0.
FN_REINIT:
    R0 = ST_INIT;
    DM(FN_BASE + S_STATE) = R0;
    R0 = DM(FN_BASE + S_INITS);
    R0 = R0 + 1;
    DM(FN_BASE + S_INITS) = R0;
    R0 = RS_NONE;
    DM(FN_BASE + S_REASON) = R0;
    DM(FN_BASE + S_INIT_POS) = R0;
    DM(W_REM_A) = R0;                   // (W_SUM: the pre-pass's first slice sets it, before any item)
    DM(W_BASE_A) = R0;
    DM(W_PRE_A) = R0;
    RTS;

// The rolling checksum: WSUM_WORDS weight words a PLAY call (both channels off), run by run from the
// list at W_LIST; a run's sum against its reference as it ends. A mismatch: S_WSUM_BAD + 1, a full init, silence.
FN_WSUM:
    R13 = -1;                           // the list's wraps in this call: a second one means a broken list (fix R13)
    R3 = WSUM_WORDS;
    R1 = DM(W_WSUM_A);
    R2 = DM(W_WREM_A);
    I4 = DM(W_WPTR_A);
    I5 = DM(W_WLP_A);
    R2 = PASS R2;
    IF NE JUMP fn_wr;
fn_wn:                                  // a run done: its sum, then the next run
    R0 = DM(W_WREF_A);
    COMP(R0, R1);
    IF NE JUMP fn_wbad;
    R0 = DM(I5, 1);                     // address | length << 22
    R1 = DM(I5, 1);                     // its sum
    DM(W_WREF_A) = R1;
    R1 = 0;
    R2 = LSHIFT R0 BY -22;
    R2 = PASS R2;
    IF NE JUMP fn_wa;
    I5 = W_LIST;                        // the list's end: round again
    R13 = R13 + 1;
    IF GT JUMP fn_wbad;
    JUMP fn_wn;
fn_wa:
    R0 = FEXT R0 BY 0:20;
    I4 = R0;
fn_wr:                                  // R2, R3 > 0, multiples of 8
    R4 = MIN(R2, R3);
    R2 = R2 - R4;
    R3 = R3 - R4;
    R0 = 0;
    LCNTR = R4, DO fn_wx UNTIL LCE;
fn_wx: R1 = R1 + R0, R0 = DM(I4, 1);
    R1 = R1 + R0;
    R3 = PASS R3;
    IF NE JUMP fn_wn;
    DM(W_WSUM_A) = R1;
    DM(W_WREM_A) = R2;
    DM(W_WPTR_A) = I4;
    DM(W_WLP_A) = I5;
    F4 = DM(W_FADE_A);                  // the fade-in: the gain still at most 1?
    F1 = 1.0;
    COMP(F4, F1);
    IF GT JUMP fn_out;
    M9 = 1;                             // the 16 outputs times (k + 1) / FADE_SAMPLES, k = the sample since PLAY
    I4 = FN_IO_OUT;
    I11 = DM(G_OUTP_A);
    R12 = FADE_STEP;
    R0 = DM(I4, 1);                     // (pipelined: sample k + 1 read while k is scaled)
    LCNTR = 16, DO fn_fd UNTIL LCE;
fn_t5f: R1 = R0 AND R7;                 // (the self-check's output check: the sample before the gain)
fn_t5fe: F2 = F0 * F4, R0 = DM(I4, 1);
fn_t5g: R3 = MAX(R3, R1);
fn_fd: F4 = F4 + F12, PM(I11, M9) = R2;
    DM(W_FADE_A) = R4;
    JUMP fn_oc;
fn_wbad:                                // a weight changed: something wrote into a borrowed chunk
    R0 = DM(FN_BASE + S_WSUM_BAD);
    R0 = R0 + 1;
    DM(FN_BASE + S_WSUM_BAD) = R0;
    CALL FN_REINIT;
    JUMP fn_zero;
FN_T4_END:
"""


def core_src():
    src, lay, _ = N.generate(OPTS, lay=CoreLayout())
    return src


def tcb_image(sdram, t=0):
    """{address: word} of the 54 TCBs as the kernel expects them before the play block whose first sample is time t
    (multiple of 16), for an SDRAM block at `sdram` (Map.sdram layout): every static field, and each write-back's
    EIEP at the previous block's columns ((t - 16) mod cols; FN_DMA_ENTRY advances it by 16 columns first, then
    derives the reads from it). the test harness writes it; the init builds the same words."""
    out = {}
    for g in range(3):
        base = TCB_AT + g * TCBG
        for i in range(3):
            ring = sdram + g * SDG + SDO[i]
            pw = (t - 16) % COLS[i]
            for j in range(5):
                a = base + 30 * i + 6 * j
                nxt = 0 if (i, j) == (2, 4) else tcb_ptr(a + 6)
                q = (pw - (5 - j) * DS[i]) % COLS[i]
                out.update(zip(range(a, a + 6), (nxt, 1, ring + 8 * q, N.WIN, 1, STG[i] + N.WIN * (j + 1))))
            a = base + TCB_W + 6 * i
            nxt = 0 if i == 2 else tcb_ptr(a + 6)
            out.update(zip(range(a, a + 6), (nxt, 1, ring + 8 * pw, N.WIN, 1, STG[i])))
    return out


def boot_state():
    """The state's boot data: STATE_MAGIC at S_MAGIC, POLLMAX_BOOT at S_POLLMAX, every other word 0."""
    w = [0] * L.STATE_WORDS
    w[L.S_MAGIC] = L.STATE_MAGIC
    w[L.S_POLLMAX] = L.POLLMAX_BOOT
    return w


# ---- KCODE2 (R2'): the POKE run (POKE_N, poke_text()), then FN_DMA_ABORT (cold).
DMA_ABORT ="// Both channels off: DEN cleared, then the status (bounded; HRM p. 3-124); once both are idle, the count and the\n// chain pointer cleared (ICEPx = CPEPx = 0, as upstream dma_abort). The bound reached (a channel still draining):\n// the descriptors are left alone, FN_DMA_ENTRY's admission clears them once idle (Lite's PR #1, m_idle).\n// R0, R1, R3, R4. The self-check's trip uses it.\nFN_DMA_ABORT:\n    R0 = 0;\n    DM(DMAC0) = R0;\n    DM(DMAC1) = R0;\n    R1 = BUSYM;\n    R3 = 1000;\nfn_ab:\n    R0 = DM(DMAC0);\n    R4 = DM(DMAC1);\n    R0 = R0 OR R4;\n    R0 = R0 AND R1;\n    IF EQ JUMP fn_ai;\n    R3 = R3 - 1;\n    IF NE JUMP fn_ab;\n    RTS;                                // still busy: descriptors kept\nfn_ai:\n    R0 = 0;\n    DM(ICEP0) = R0;\n    DM(CPEP0) = R0;\n    DM(ICEP1) = R0;\n    DM(CPEP1) = R0;\n    RTS;\n"


def n_instr(text):
    """Instructions in a piece of kernel text: one `;` per instruction outside // comments (labels carry none)."""
    return sum(line.split("//")[0].count(";") for line in text.splitlines())


def carve_fill(n, head="", tail=""):
    """A release run: `head` (its first label), `JUMP pk_no;` (the standby path's pass-through), NOPs to n
    instructions, `tail` (pk_no, for the reader). Every label after it keeps its address."""
    return (head + "    JUMP pk_no;                         // (release) the debug run's place: pass-through\n" +
            "    NOP;\n" * (n - 1) + tail)


def poke_text(debug=DEBUG):
    """KCODE2's POKE run (POKE_N instructions from KCODE2_PM, starting with the label pk_pk): the overlay's host-write
    handler (debug), else carve_fill."""
    t = DK.poke1(L) if debug else carve_fill(POKE_N, "pk_pk:\n") + "\n"
    assert t.startswith("pk_pk:\n") and n_instr(t) == POKE_N, f"the POKE run is {n_instr(t)} instructions, not {POKE_N}"
    return t


KCODE2 = poke_text() + DMA_ABORT


def reader_text(debug=DEBUG):
    """The reader's run (READER_N instructions after fn_peek, ending with the label pk_no): the overlay's reader
    (nam_floor5k's PEEK, its first magic test sending a non-PEEK slot to pk_pk) in the debug build, else carve_fill."""
    t = DK.reader1(K5.PEEK) if debug else carve_fill(READER_N, tail="pk_no:\n")
    assert t.rstrip().endswith("pk_no:") and n_instr(t) == READER_N, \
        f"the reader's run is {n_instr(t)} instructions, not {READER_N}"
    return t


def peek_src():
    return reader_text()


def kernel_src(tables_base=None):
    tb = nf.FLOOR_DDR2 if tables_base is None else tables_base
    return ("// nam_full_floor.py: the FULLNAM1 kernel (A2 Full on DSP 1, borrowed memory)\n" + equs(tb) +
            f"\n.section pm {L.KCODE_PM:#x}\n\n" + ENTRY + MODES + peek_src() + PASS + PLAY_IN + DMA_ENTRY + "FN_CORE:\n" +
            core_src() + "\n" + DMA_EXIT + PLAY_OUT + EXIT + T4 + HOOK + T5 + TL + "FN_HOOK_END:\n" +
            f"\n.section pm {L.KCODE2_PM:#x}\n\n" + KCODE2 +
            f"\n.section pm {L.PATCH_PM:#x}\n// the hook vectors (hot-load): RTS each at boot; a patch replaces them\n" +
            "".join(f"HV{k}: RTS;\n" for k in range(L.HV_N)) +
            "\n// ---- the FN state at boot: S_MAGIC = STATE_MAGIC, the rest 0\n" +
            f".section dm {L.FN_BASE:#x}\n" + "".join(f"    .word {v:#010x}\n" for v in boot_state()) +
            "\n// ---- the model table: read only, one run after Blob 0 (model_table())\n" +
            f".section dm {tb:#x}\n" + "".join(f"    .word {v:#010x}\n" for v in model_table()))


class Layout:
    """What the staging needs of a kernel layout (t2_layout.py's STAGING CONTRACT), and what nam_multi.Rig uses."""

    def __init__(self, backoff=None, inst_bounds=None, tables_base=None):
        self.inst_dm_need, self.inst_pm_need = L.INST_DM_WORDS, L.INST_PM_WORDS
        self.tables_base = nf.FLOOR_DDR2 if tables_base is None else tables_base
        self.ddr2_to = self.tables_base + len(model_table())      # the model table: [tables_base, ddr2_to)
        self.code_pm, self.save, self.glob, self.map = L.KCODE_PM, SAVE, GLOB, MAP
        self.n_code = None
        self.rep = None

    def sdram_words(self):
        return L.SDRAM_WORDS

    def claims(self):
        """The static ranges the kernel writes (nam_multi.Rig randomises claims()[1:2] at start: SAVE and glob)."""
        return [(L.FN_BASE, L.FN_BASE + L.STATE_WORDS), (SAVE, GLOB + GLOB_WORDS), (IO, IO + MAP.size["io"])]

    def report(self):
        return {"code": f"{self.n_code} instr at PM {self.code_pm:#x} (of {L.KCODE_MAX})",
                "state": f"{L.STATE_WORDS} words at {L.FN_BASE:#x}", "save + glob": f"{SAVE:#x}..{GLOB + GLOB_WORDS:#x}",
                "instance DM words": self.inst_dm_need, "instance PM words": self.inst_pm_need,
                "sdram words": L.SDRAM_WORDS}


def build(backoff=None, **kw):
    """(asm, lay). Asserts the placement (fn1_layout): the code run at KCODE_PM, CUSTOM_AMP_ENTRY first, at most
    KCODE_MAX instructions, ending before R1's data; KCODE2 in R2' (at most KCODE2_MAX); the HV_N hook vectors at
    PATCH_PM; the state the only DM section in R1 / R2' / R3' (boot_state()), the model table the only one outside:
    one run [tables_base, lay.ddr2_to)."""
    lay = Layout(**kw)
    src = kernel_src(lay.tables_base)
    secs, syms = sasm.assemble(src, "nam_full_floor.asm")
    pm = [s for s in secs if s.kind == "pm"]
    dm = [s for s in secs if s.kind == "dm"]
    assert syms["CUSTOM_AMP_ENTRY"] == syms["FN_ENTRY"] == L.KCODE_PM
    assert (syms["FN_PASS"] - syms["FN_PEEK"], syms["FN_DMA_ABORT"] - L.KCODE2_PM) == (READER_N, POKE_N) and \
        syms["PK_NO"] == syms["FN_PASS"], "the reader / POKE runs moved"
    assert [s.addr for s in pm] == [L.KCODE_PM, L.KCODE2_PM, L.PATCH_PM], [hex(s.addr) for s in pm]
    assert len(pm[1].words) <= L.KCODE2_MAX and nm.NW3 + (L.KCODE2_PM - nm.NW3) * 3 // 2 + nf.nw(len(pm[1].words))         <= L.R2_FREE[1] and len(pm[2].words) == L.HV_N
    assert HOLD_CALLS == L.HOLD_BLOCKS - init_calls(), (HOLD_CALLS, L.HOLD_BLOCKS - init_calls())
    lay.n_code = n = len(pm[0].words)
    assert n <= L.KCODE_MAX, f"kernel code {n} instructions over its budget {L.KCODE_MAX}"
    nw0 = nm.NW3 + (L.KCODE_PM - nm.NW3) * 3 // 2           # stage_kernel's conversion
    assert nw0 == L.KCODE_NW and nw0 + nf.nw(n) <= L.KCODE_NW_END <= L.REGIONS["R1"][1]
    assert [(s.addr, len(s.words)) for s in dm] == [(L.FN_BASE, L.STATE_WORDS),
                                                   (lay.tables_base, lay.ddr2_to - lay.tables_base)] \
        and dm[0].words == boot_state() and list(dm[1].words) == model_table(), \
        "DM sections: the FN state (STATE_WORDS at FN_BASE, STATE_MAGIC + zeros) and the model table, nothing else"
    assert not any(a <= lay.tables_base < b for a, b in L.REGIONS.values())
    lo, hi = L.REGIONS["R3"]
    assert lo + L.GUARD <= L.FN_BASE and L.FN_BASE + L.STATE_WORDS <= hi
    assert L.REGIONS["R2"][0] + L.GUARD <= SAVE and GLOB + GLOB_WORDS <= L.R2_FREE[0]
    return src, lay


def check(*a, **kw):
    """No KernelCheck (the Lite model check does not apply): stage with NAM_DIAG=1."""
    raise SystemExit("nam_full_floor has no KernelCheck: stage it with NAM_DIAG=1")


if __name__ == "__main__":
    asm, lay = build()
    print(f"FULLNAM1 kernel: {lay.n_code} of {L.KCODE_MAX} instructions at PM {L.KCODE_PM:#x}")
