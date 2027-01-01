"""A2 Full on DSP 1 (path 2) alone, in memory borrowed from path 2's empty block records. The one layout module every
Full piece takes addresses from (kernel, simulator tests, ARM guard, host tools).

All DSP addresses are DSP 1's, normal words, ranges [lo, hi) unless marked PM (48-bit instruction addresses).

RECORDS (REC). DSP 1's 16 block-slot records fx.0..fx.15 are the members of class
0x600006 in root graph 0x600001 (Blob 0 of the staged image; the slot layout is stage_slots2's).
Rule: over the graph's members in order,
skipping members with word 4 != 0, a record's
    H0 (instance DM, Block 0)  = 0x96BA4 + sum of the earlier members' DM (word 13), length word 13
    H1 (instance PM, Block 3)  = 0xE4466 + sum of the earlier members' PM (word 14), length word 14
    H4 (render entries, B1)    = 0xB2000 + 8 x (members + earlier objects (word 17)), length 8 x word 17
    H3 (member tables, B0)     = 0x9BB60 + 16 x (1 + earlier composites (word 16)), length 16 x word 16
(DSP 1 has no H0 shift; DSP 0's H0 records sit 32 words lower.) Pinned here as literals. A record is big (fx.13, fx.14) when its H0 is longer than 942 words.

CHUNK RULE ([sim + unit]: two full reads of DSP 1 on 2026-12-04): an empty record uses H0 offsets 0..36 (the slot wrapper), no H1 word and H4
offsets 0..142 (18 render entries); a big record's H0 has a second island at offsets 943..972. Everything else of
an empty record read zero and stayed unchanged. So a record's borrowable part is H0 from offset 37 (a big record's
in two pieces, the island left out), all of H1, H4 from offset 143. Regions below are built from REC by that rule.

BORROW / OWN: the Full block's own record is fx.13 (amp types take 13, 14, 15 in that order);
borrowed: fx.4..fx.12, fx.14, fx.15. fx.0..fx.3 are never touched (small blocks take fx.0 upwards first).
The kernel's checks: I0 in OWN_I0_RANGE, I8 in OWN_I8_RANGE, and every borrowed record's H3 class
words equal BOOT_CLASS (boot harness FxHarnessMono 0x600007, null model NullModelMono 0x6000C9). A class word is
the class's entry in Blob 0's class table: CLASS_TABLE + 7 x (class - 0x600000), CLASS_TABLE = BLOB0_DM (0x21CD06)
+ Blob 0 word 0x10 (0x7A612) = 0x297318. The Full image only appends to Blob 0, so
its word 0x10 must stay 0x7A612: the image build asserts it, else BOOT_CLASS is wrong and the kernel never plays.

REGIONS (the static ones proven since 2026-11; a GUARD of 16 words after each
shrunk heap). Per bank, (name, lo, hi, records): records = the borrowed records a region belongs to, () for static
and own regions.
  B0 (DM, weights):  fx.4..fx.12 H0 chunks (905 each), fx.14 H0 a (906) / b (911), fx.15 H0 (905), R3' (926)
  B3 (code's block): fx.4-12 H1 (4,374, one run), fx.14-15 H1 (1,266), R2' 0xE6634..0xE6694 (96; 0xE6694..0xE674A
                     is left empty for a later loader stub), R1 data 0xE7AD0..0xE7FFE (after the
                     code run; 0xE7FFE / F are left free)
  B1 (the DMA's):    own fx.13 H4 chunk (1,553), fx.14 H4 chunk (1,553), the H4 free tail 0xB7098..0xB73B8 (800,
                     no record's: the zero run after the H4 cursor)
  own instance:      DM I0 + 32 .. I0 + 1418 (words 0..31: the block's parameters, DM(7, I0) = the Model knob),
                     PM I8 + 16 .. I8 + 446; INST_DM_WORDS / INST_PM_WORDS are the NAM Lite kernel's budgets (nam_floor.INST_DM / INST_PM, kept).
Code: one run at PM KCODE_PM (R1's start), at most KCODE_MAX instructions = normal words KCODE_NW..KCODE_NW_END
(Block 3's formula: nw = 0xE0000 + (pm - 0xE0000) x 3 / 2, nam_multi.NW3); R1 data starts where it ends.

PACKING (pack(): a first fit). Fixed items first, in their region, in order: R3' gets
state.pad (63 words, so that the state sits at FN_BASE 0x9B700: the reader and the host tools read the
same address) and state (128 reserved, STATE_WORDS used); R2' gets save (64), glob (32); B1 is all fixed: stream.L15
(968) and tcb (54 TCBs x 6) in the own H4 chunk, stage.1 / stage.2 in fx.14's H4 chunk, stage.3 in the free tail.
Then every other item of the bank, largest first (ties in list order), into the first region with room:
  B0: stream.L<l> (8 + 64 K, the K = 6 layers), w1.L<l> (1x1 blocks, 64, layers 0..21), head (128), rech (8),
      table (24 rows x 16), hring (head ring, 256), io (in / out buffers, 64)
  B3: ring.L<l> for the near layers (d < FAR_D): C x ((K - 1) d + 16)
  own: own_dm.stream.L14 (968 at I0 + 32), own_pm.ascr (A scratch, 160 at I8 + 16), own_pm.bias (23 x 8 at I8 + 176)
Rules (asserted by the tests): per layer the weights and the ring (or a far layer's staging
buffer) sit in different blocks; nothing but stream.L15, tcb and stage.* in Block 1; streams, rings and staging
buffers are each one run.
Variant "lite_open": R1 data dropped, fx.1..fx.3's H1 added (B3 region fx.1-12 H1). Not this image's.

SDRAM: the 9 far layers' rings in the instance's SDRAM block, in layer order; each ring has
columns = (K - 1) d + 16 rounded up to a multiple of 16 (224 / 528 / 1,216 for d = 41 / 101 / 239; C = 8 words a
column) plus a 16-column mirror after it, so a block's 16 new columns never straddle the ring's end: 48,384 words
(0xBD00) of SDRAM_WORDS (0xBE00, the member's SDRAM budget in this image; Lite's was 0x5800). Far layers are staged
through stage.1..3 (STAGE_OF: the i-th layer of each DMA group L4-6, L11-13, L20-22 uses stage.i).

STATE: STATE_WORDS words at FN_BASE in R3'. The kernel's boot data sets S_MAGIC = STATE_MAGIC, the rest
0. Contract for decode_state's derived values: S_CYC_SUM_LO / HI (a 64-bit sum) and the idle sum accumulate over
the PLAY blocks that S_BLOCKS counts, so cyc_mean = sum / S_BLOCKS and idle_mean = S_IDLE_SUM / S_BLOCKS.
S_IDLE_LAST, S_IDLE_MIN are floats (the stock idle word DM IDLE_WORD is a float %); the rest are ints. The kernel
keeps the idle sum as a 64-bit fixed-point sum, S_IDLE_SUM_LO / HI = sum of FIX(idle % x 65536) (a float32
sum stops growing once it passes 2^24 ulps, about 15 minutes of blocks at 6.5 %; this one is exact to 2^-16 % a
block and does not wrap for 2^47 / 100 % = 1.4e12 blocks); decode_state gives S_IDLE_SUM = that sum / 65536 as a
float. Word S_IDLE_SUM (25) is no longer written by the kernel (boot 0); decode_state reads it as a float sum only
when S_IDLE_SUM_LO and HI are both 0 (older dumps).

DEADLINE TABLE: REM[l] = the nominal cycles from the start of layer l (l = 0..22) and of the head
(l = 23) to the kernel's return, in the worst PLAY block (word 3.3, the block after INIT: every ring at column 0,
the fade, the W3 wait), from the stall model and the DMA timeline (the budget simulation), times 1.021, rounded
up; DL[l] = LIMIT - REM[l], which INIT copies into the kernel's work words (W_DL). The factor: that block's
timeline is 108,456 cycles, 107,483 of them from layer 0's hook, so a factor f trips it at layer 0 with no
slowness at all once 108,456 + (f - 1) 107,483 > LIMIT. A block slower than the model by x trips once
(1 + x) (cycles so far) + REM[l] > LIMIT: with LIMIT 122,000 the worst block at about x = 12.8 %, a steady one
(106,462) at about 15 % (the chip: x 1.04 plus the ~2,400-cycle interrupt, measured blocks up to 116,000). (Built with the hot-load hooks in: a CALL and an RTS at 27 points
a block.)

SELF-CHECK numbers: LIMIT 122,000 cycles from entry (81.3 % of the 150,000-cycle block). Set from the
unit (2026-12-05 with 118,000, 2026-12-28): the chip runs every layer x 1.04 the model, and one stock interrupt of
about 2,400 cycles lands in layer 13 every block, so blocks take 107,700..116,000 cycles (mean 108,800); with 118,000
(the hot-load patch serialize_lim: DL + 7,000 and the entry check) 209,095 blocks played with no
trip, stock SKIPPED 0, the idle word at entry at least 8.7 %. 111,000 tripped every block; 114,500 every few
hundred ms (at layer 14, just after the interrupt). That run was 70 s: 118,000 tripped too, once in 4 to 15 minutes, a
0.5 s dropout each (2026-12-28: 11 dropouts in recordings to the sample; four more on a test image whose silence tells the cause:
all at layer 8, 0..255 cycles past its deadline); with 122,000 none in 45 minutes. Each 3,500 cycles more make a trip about 1,000 times rarer: 122,000. Stock's own
load is about 28,200 cycles a block (the idle word 8.7 % with blocks of 108,800), so a block at LIMIT about fills the 150,000 once,
and the next one catches up; a DSP that stays too slow still trips, here or on IDLE_TRIP. IDLE_TRIP 3.0 % (the idle word at entry); OUT_MAX 8.0 (|sample|);
HOLD_BLOCKS 1,500 (0.5 s) after a trip; LATCH_TRIPS 8 trips each within RETRY_WINDOW 3,000 blocks of the last
resume: LATCHED. INIT_WORDS 512 SDRAM words a call in INIT, WSUM_WORDS 128 weight words a call for the rolling
checksum, FADE_SAMPLES 512, PLAY_SLOT 2 (the Model knob value that plays). STOCK_BASE_PCT: DSP 1's stock load with
one block on path 2 (79.2 % idle with the NAM Lite block, [unit]).
"""
import struct

# ---------------------------------------------------------------------------------------------- self-check, modes
LIMIT = 122000
LIMIT_V1 = 118000        # the first releases': the captures stored on units carry their table's sum (nam_full_floor.BUILTIN_SUM)
IDLE_TRIP = 3.0
OUT_MAX = 8.0
HOLD_BLOCKS = 1500
RETRY_WINDOW = 3000
LATCH_TRIPS = 8
INIT_WORDS = 512
WSUM_WORDS = 128
FADE_SAMPLES = 512
PLAY_SLOT = 2
STOCK_BASE_PCT = 20.8
CYCLES_PER_BLOCK = 150000
# the deadline table (the docstring's DEADLINE TABLE): cycles still to run from layer l's start, l = 0..22,
# and from the head's (23), to the return; they stay within x 1.02..1.06 of the simulated
# trace
REM = [109740, 105251, 100959, 96904, 92824, 88768, 84713, 79634, 75106, 70797, 66741, 62661, 58606, 54551, 50495,
       40716, 31948, 27431, 23121, 19066, 14986, 10931, 6875, 3418]
DL = [LIMIT - r for r in REM]
assert len(REM) == 24 and all(0 < d < LIMIT for d in DL)

# ---------------------------------------------------------------------------------------------- code, SDRAM
KCODE_PM = 0xE4C68          # PM: CUSTOM_AMP_ENTRY, R1's start (even), as the NAM Lite kernel's
KCODE_MAX = 1400            # instructions
NW3 = 0xE0000               # Block 3 starts here in both views (nam_multi.NW3)


def nw3(pm):
    """Block 3: the normal-word address of PM instruction address pm (nam_multi.NW3's formula; pm even)."""
    return NW3 + (pm - NW3) * 3 // 2


KCODE_NW = nw3(KCODE_PM)                    # 0xE729C
KCODE_NW_END = nw3(KCODE_PM + KCODE_MAX)    # 0xE7AD0
SDRAM_WORDS = 0xBE00        # the NAM member's SDRAM budget in this image (Entry 5; Lite: 0x5800)
INST_DM_WORDS, INST_PM_WORDS = 1418, 446    # the instance's DM / PM (the NAM Lite kernel's, nam_floor.INST_DM / INST_PM)
OWN_DM_OFF, OWN_PM_OFF = 32, 16             # the instance's first words are the block's (DM(7, I0) = Model)

# ---------------------------------------------------------------------------------------------- the network (A2)
C = 8                       # channels
NL = 23                     # layers: two arrays of 7 dilations, the K = 15 pair, a third array
K = [6] * 14 + [15, 15] + [6] * 7
D = [1, 3, 7, 17, 41, 101, 239] * 2 + [1, 13] + [1, 3, 7, 17, 41, 101, 239]
FAR_D = 41                  # d >= FAR_D: the ring lives in SDRAM and is staged by DMA
FAR = tuple(l for l in range(NL) if D[l] >= FAR_D)              # (4, 5, 6, 11, 12, 13, 20, 21, 22)
FAR_GROUPS = (FAR[0:3], FAR[3:6], FAR[6:9])                     # the DMA chains R1, R2, R3
STAGE_OF = {l: i + 1 for g in FAR_GROUPS for i, l in enumerate(g)}

# ---------------------------------------------------------------------------------------------- stock addresses
ROLE = 0xC7360              # DM: 1 on DSP 1
BLOCK_CTR = 0xC7EA1         # DM: stock block counter
IDLE_WORD = 0xC3B9B         # DM: stock live idle %, float
SKIPPED = 0xC74C6           # DM: stock skipped-block counter
# EP DMA channels (nam_multi.py: channel 0; nam_floor5.py: channel 1, ADSP-214xx HRM rev 1.1 register table)
DMAC0, EIEP0, EMEP0, ECEP0, IIEP0, IMEP0, ICEP0, CPEP0 = 0x180B, 0x1820, 0x1821, 0x1822, 0x1823, 0x1824, 0x1825, 0x1826
DMAC1, EIEP1, EMEP1, ECEP1, IIEP1, IMEP1, ICEP1, CPEP1 = 0x180C, 0x1830, 0x1831, 0x1832, 0x1833, 0x1834, 0x1835, 0x1836
DEN, TRAN, CHEN, DFLSH, DMAS, CHS, EXTS = 1, 2, 4, 0x20, 1 << 20, 1 << 21, 1 << 24   # DMACx bits (nam_multi)

# internal RAM blocks (normal words): block n = [0x80000 + n x 0x20000, + 0x20000)
_INT_LO, _INT_HI, _BLOCK_SPAN = 0x80000, 0x100000, 0x20000


def block_of(addr):
    """The internal RAM block (0..3) of a normal-word address; ValueError outside internal RAM."""
    if not _INT_LO <= addr < _INT_HI:
        raise ValueError(f"{addr:#x} is not an internal normal-word address")
    return (addr - _INT_LO) // _BLOCK_SPAN


# ---------------------------------------------------------------------------------------------- records (DSP 1)
OWN = 13
BORROW = (4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15)
H0_SKIP, H4_SKIP = 37, 143                  # an empty record's own words: H0 0..36, H4 0..142
ISLAND = (943, 973)                         # a big record's second H0 island, offsets [943, 973)
NORMAL_H0 = 942                             # a normal record's H0 length; longer = big


def _rec(h0, h0n, h1, h1n, h4, h4n, h3):
    return {"h0": (h0, h0 + h0n), "h1": (h1, h1 + h1n), "h4": (h4, h4 + h4n), "h3": (h3, h3 + 128)}


# the slot layout rule, graph 0x600001 (H0 base 0x96BA4, H1 0xE4466, H4 0xB2000, H3 0x9BB60)
REC = {n: _rec(0x96BA4 + 942 * n, 942, 0xE4466 + 486 * n, 486, 0xB2770 + 904 * n, 904, 0x9BB70 + 128 * n)
       for n in range(13)}
REC[13] = _rec(0x99B7A, 1884, 0xE5D14, 780, 0xB5558, 1696, 0x9C1F0)
REC[14] = _rec(0x9A2D6, 1884, 0xE6020, 780, 0xB5BF8, 1696, 0x9C270)
REC[15] = _rec(0x9AA32, 942, 0xE632C, 486, 0xB6298, 904, 0x9C2F0)
OWN_I0_RANGE = REC[OWN]["h0"]               # (0x99B7A, 0x9A2D6)
OWN_I8_RANGE = REC[OWN]["h1"]               # (0xE5D14, 0xE6020)


def is_big(n):
    return REC[n]["h0"][1] - REC[n]["h0"][0] > NORMAL_H0


def chunks(n):
    """{heap: [(lo, hi)]}: record n's borrowable part by the chunk rule."""
    (a0, b0), (a4, b4) = REC[n]["h0"], REC[n]["h4"]
    h0 = [(a0 + H0_SKIP, a0 + ISLAND[0]), (a0 + ISLAND[1], b0)] if is_big(n) else [(a0 + H0_SKIP, b0)]
    return {"h0": h0, "h1": [REC[n]["h1"]], "h4": [(a4 + H4_SKIP, b4)]}


# the boot state's H3 class words (FxHarnessMono + NullModelMono; the read of 2026-12-04 16:54)
BLOB0_DM = 0x21CD06
CLASS_TABLE = BLOB0_DM + 0x7A612            # 0x297318: Blob 0 word 0x10 (must not move)
FX_HARNESS_MONO, NULL_MODEL_MONO = 0x600007, 0x6000C9


def class_word(cid):
    return CLASS_TABLE + 7 * (cid - 0x600000)


# (H3 class-word address, expected word): member table 0 (depth 1, the harness) and 1 (depth 2, the model);
# class at word 11 of each 16-word table. Defined for every record but the own one.
BOOT_CLASS = {n: [(REC[n]["h3"][0] + 11, class_word(FX_HARNESS_MONO)),
                  (REC[n]["h3"][0] + 16 + 11, class_word(NULL_MODEL_MONO))] for n in range(16) if n != OWN}

# ---------------------------------------------------------------------------------------------- regions
REGIONS = {"R3": (0x9B6B1, 0x9BA5F), "R2": (0xE6624, 0xE674A), "R1": (0xE729A, 0xE8000)}
GUARD = 16
R2_FREE = (0xE6694, REGIONS["R2"][1])       # left empty (a later loader stub)
R1_DATA = (KCODE_NW_END, 0xE7FFE)           # 0xE7FFE / F: left free
H4_TAIL = (0xB7098, 0xB73B8)                # the H4 free tail (no record's)

# ---- hot-load. KCODE2: the kernel's second code run, in R2' (Block 3): the POKE run
# (nam_full_floor.poke_text) and cold routines. PATCH: R3' after the range list (Block 0, executable: Block 0's
# 48-bit words start at PM 0x8C000 = normal word 0x92000, as stock's code at PM 0x8C100 = nw 0x92180 read on the
# unit): HV_N vector instructions (boot: RTS each; the kernel CALLs HV0 + k at hook k), then a patch's code; its last
# PDATA_N normal words are the patch's data. Two instructions = three normal words, the six bytes of each instruction
# little-endian in turn (the LDR INIT_L48 payload's packing, which a unit read of stock code matches word for word).
NW0, PM0 = 0x92000, 0x8C000                 # Block 0: normal words / 48-bit words from
KCODE2_PM = 0xE4464                         # nw 0xE6696 (R2_FREE[0] rounded up to a pair's start)
KCODE2_MAX = 120                            # to nw 0xE674A = R2_FREE[1]
PATCH_PM = 0x925D6                          # nw 0x9B8C1, past the range list (0x9B840 + 128)
PATCH_NW_END = REGIONS["R3"][1]             # 0x9BA5F
PDATA_N = 64                                # the patch's data words: PATCH_NW_END - 64 ..
HV_N = 8                                    # hooks 0..5 used: entry, core start, layer, DMA failure, trip, PLAY end
HOOK_NAMES = ("entry", "core", "layer", "fail", "trip", "end", "spare6", "spare7")


def nw0(pm):
    """A Block 0 48-bit address -> its first normal word."""
    return NW0 + (pm - PM0) * 3 // 2


KCODE2_NW = nw3(KCODE2_PM)
PATCH_NW = nw0(PATCH_PM)
PDATA = PATCH_NW_END - PDATA_N
PATCH_MAX = (PDATA - PATCH_NW) // 3 * 2     # instructions: vectors + a patch's code
assert KCODE2_NW == 0xE6696 and KCODE2_NW >= R2_FREE[0] and nw3(KCODE2_PM + KCODE2_MAX) <= R2_FREE[1]
assert PATCH_NW == 0x9B8C1 and PATCH_PM % 2 == 0 and KCODE2_PM % 2 == 0


def pack48(ins):
    """Instructions (an even count) -> their normal words (as INIT_L48's payload)."""
    assert len(ins) % 2 == 0
    raw = b"".join(int(w).to_bytes(6, "little") for w in ins)
    return list(struct.unpack("<%dI" % (len(raw) // 4), raw))


def unpack48(words):
    """Normal words (a multiple of 3) -> instructions."""
    assert len(words) % 3 == 0
    raw = b"".join(int(w).to_bytes(4, "little") for w in words)
    return [int.from_bytes(raw[k:k + 6], "little") for k in range(0, len(raw), 6)]


def _b0_regions():
    out = []
    for n in BORROW:
        ck = chunks(n)["h0"]
        if len(ck) == 1:
            out.append((f"fx.{n} H0", ck[0][0], ck[0][1], (n,)))
        else:
            out += [(f"fx.{n} H0 {s}", a, b, (n,)) for s, (a, b) in zip("ab", ck)]
    return out + [("R3'", REGIONS["R3"][0] + GUARD, REGIONS["R3"][1], ())]


def _b3_regions(first):
    recs = tuple(range(first, 13))
    return [(f"fx.{first}-12 H1", REC[first]["h1"][0], REC[12]["h1"][1], recs),
            ("fx.14-15 H1", REC[14]["h1"][0], REC[15]["h1"][1], (14, 15)),
            ("R2'", REGIONS["R2"][0] + GUARD, R2_FREE[0], ())]


B0_REGIONS = _b0_regions()
B3_REGIONS = _b3_regions(4) + [("R1 data", R1_DATA[0], R1_DATA[1], ())]
B1_REGIONS = [("fx.13 H4 (own)", chunks(OWN)["h4"][0][0], chunks(OWN)["h4"][0][1], ()),
              ("fx.14 H4", chunks(14)["h4"][0][0], chunks(14)["h4"][0][1], (14,)),
              ("H4 free tail", H4_TAIL[0], H4_TAIL[1], ())]

# ---------------------------------------------------------------------------------------------- state words
FN_BASE = 0x9B700
STATE_WORDS = 64
STATE_RESERVED = 128        # words kept for the state at FN_BASE (STATE_WORDS used)
STATE_MAGIC = 0x464E3101    # "FN1", 01
(S_MAGIC, S_VERSION, S_STATE, S_REASON, S_ROLE, S_MODEL, S_INITS, S_GAPS, S_BLOCKS, S_TRIPS, S_TRIP_DL, S_TRIP_ENTRY,
 S_TRIP_IDLE, S_TRIP_OUT, S_TRIP_LAYER, S_TRIP_CYC, S_RUN, S_HOLD, S_CYC_LAST, S_CYC_MIN, S_CYC_MAX, S_CYC_SUM_LO,
 S_CYC_SUM_HI, S_IDLE_LAST, S_IDLE_MIN, S_IDLE_SUM, S_PERIOD_MAX, S_POLLS, S_DMA_FAIL) = range(29)
S_CH_MAX = 29               # 4 words, one per chain group
CH_GROUPS = 4
(S_NOTBOOT_MASK, S_NOTBOOT_CNT, S_WSUM_BAD, S_WSUM_REF, S_I0, S_I8, S_SDRAM, S_SDRAM_END, S_LAST_CTR, S_INIT_POS,
 S_LIMIT, S_SKIP0) = range(33, 45)
S_IDLE_SUM_LO, S_IDLE_SUM_HI = 45, 46      # the idle sum, 64-bit, idle % x 65536 a PLAY block
S_PK_ST, S_PK_ADDR, S_PK_CNT, S_PK_N = 47, 48, 49, 50   # hot-load: the last POKE's status, target, count; POKEs seen
S_POLLMAX = 51              # fn_wait's bound (status reads): boot POLLMAX_BOOT, a POKE may change it
POLLMAX_BOOT = 400
POKE_RANGES = ((FN_BASE, FN_BASE + STATE_RESERVED), (PATCH_NW, PATCH_NW_END))   # all a POKE may write
IDLE_Q = 65536
FLOAT_FIELDS = (S_IDLE_LAST, S_IDLE_MIN, S_IDLE_SUM)

ST_STANDBY, ST_INIT, ST_PLAY, ST_HOLD, ST_LATCHED, ST_REFUSED = range(1, 7)
RS_NONE, RS_ROLE, RS_WRONG_RECORD, RS_NOT_BOOT, RS_SDRAM_SMALL, RS_CHECKSUM, RS_DMA = range(7)
ST_NAMES = {v: k[3:] for k, v in globals().items() if k.startswith("ST_") and isinstance(v, int)}
RS_NAMES = {v: k[3:] for k, v in globals().items() if k.startswith("RS_") and isinstance(v, int)}


def _f32(w):
    if isinstance(w, float):
        return w
    return struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0]


def decode_state(words):
    """STATE_WORDS words from FN_BASE (ints, as read) -> {S_ name: value} with the idle words as floats, S_CH_MAX a
    list of CH_GROUPS, and derived: magic_ok, state_name, reason_name, cyc_sum (64-bit), cyc_mean and idle_mean (per
    PLAY block, None before the first), notboot (the records named by S_NOTBOOT_MASK)."""
    if len(words) < STATE_WORDS:
        raise ValueError(f"{len(words)} words; the state is {STATE_WORDS}")
    out = {}
    for k, v in globals().items():
        if k.startswith("S_") and isinstance(v, int):
            out[k] = _f32(words[v]) if v in FLOAT_FIELDS else words[v]
    out["S_CH_MAX"] = list(words[S_CH_MAX:S_CH_MAX + CH_GROUPS])
    n = out["S_BLOCKS"]
    out["magic_ok"] = out["S_MAGIC"] == STATE_MAGIC
    out["state_name"] = ST_NAMES.get(out["S_STATE"], f"? {out['S_STATE']}")
    out["reason_name"] = RS_NAMES.get(out["S_REASON"], f"? {out['S_REASON']}")
    out["cyc_sum"] = (out["S_CYC_SUM_HI"] << 32) | out["S_CYC_SUM_LO"]
    out["cyc_mean"] = out["cyc_sum"] / n if n else None
    q = (words[S_IDLE_SUM_HI] << 32) | words[S_IDLE_SUM_LO]
    if q:
        out["S_IDLE_SUM"] = q / IDLE_Q
    out["idle_mean"] = out["S_IDLE_SUM"] / n if n else None
    out["notboot"] = [r for r in range(16) if out["S_NOTBOOT_MASK"] >> r & 1]
    return out


# ---------------------------------------------------------------------------------------------- the packer
VARIANTS = ("fn1", "lite_open")


class Map:
    """pack()'s result. items: [(name, lo, hi, region)] sorted by address (absolute items); span[name] = (lo, hi);
    region[name]; addr[name] = lo, and for the own-instance items the offset from I0 (own_dm.*) or I8 (own_pm.*);
    size[name]; own[name] = ("I0" | "I8", offset, size); regions = {"B0" | "B3" | "B1": [(name, lo, hi, records)]};
    borrow = the borrowed records; sdram[l] = (offset, ring_words, columns) per far layer in the instance's SDRAM
    block (each followed by a 16-column mirror); sdram_total."""

    def __init__(self, variant, borrow, regions):
        self.variant, self.borrow, self.regions = variant, tuple(borrow), regions
        self.items, self.addr, self.size, self.span, self.region, self.own = [], {}, {}, {}, {}, {}
        self.sdram, self.sdram_total = {}, 0

    def _place(self, name, lo, size, region):
        assert name not in self.addr, name
        self.items.append((name, lo, lo + size, region))
        self.addr[name], self.size[name], self.span[name], self.region[name] = lo, size, (lo, lo + size), region

    def _own(self, name, base, off, size):
        self.own[name] = (base, off, size)
        self.addr[name], self.size[name] = off, size

    def borrowed_ranges(self):
        """[(lo, hi)] sorted: every borrowed region cut at record boundaries (one range = one record's heap part).
        The kernel's whole claim on borrowed records; the items it places are inside."""
        out = []
        for regs in self.regions.values():
            for _, lo, hi, recs in regs:
                for n in recs:
                    for h in ("h0", "h1", "h4"):
                        a, b = max(lo, REC[n][h][0]), min(hi, REC[n][h][1])
                        if a < b:
                            out.append((a, b))
        return sorted(out)

    def report(self):
        L = []
        titles = {"B0": "B0 (weights, table, head ring, I/O, state: DM)", "B3": "B3 (code's block: near rings, PM-read)",
                  "B1": "B1 (the DMA's block)"}
        for bank in ("B0", "B3", "B1"):
            L.append("")
            L.append(titles[bank])
            for rn, a, b, recs in self.regions[bank]:
                its = [x for x in self.items if x[3] == rn]
                used = sum(y - x for _, x, y, _ in its)
                L.append(f"  {rn:16s} {a:#x}..{b - 1:#x} ({b - a}): used {used}, spare {b - a - used}"
                         + (f"   [borrowed: {','.join(f'fx.{n}' for n in recs)}]" if recs else ""))
                for nm, x, y, _ in sorted(its, key=lambda t: t[1]):
                    L.append(f"      {x:#x}..{y - 1:#x} {y - x:5d}  {nm}")
            if bank == "B0":
                L.append(f"  own instance DM (I0 + {OWN_DM_OFF} ..): " + ", ".join(
                    f"{nm} at +{o} ({s})" for nm, (base, o, s) in self.own.items() if base == "I0")
                         + f" of {INST_DM_WORDS - OWN_DM_OFF}")
            if bank == "B3":
                L.append(f"  code: PM {KCODE_PM:#x}.. ({KCODE_MAX} instructions max) = nw {KCODE_NW:#x}..{KCODE_NW_END - 1:#x}")
                L.append(f"  own instance PM (I8 + {OWN_PM_OFF} ..): " + ", ".join(
                    f"{nm} at +{o} ({s})" for nm, (base, o, s) in self.own.items() if base == "I8")
                         + f" of {INST_PM_WORDS - OWN_PM_OFF}")
        tot = {bk: sum(y - x for _, x, y, r in self.items if any(r == q[0] for q in self.regions[bk]))
               for bk in self.regions}
        cap = {bk: sum(b - a for _, a, b, _ in regs) for bk, regs in self.regions.items()}
        own_dm = sum(s for base, _, s in self.own.values() if base == "I0")
        own_pm = sum(s for base, _, s in self.own.values() if base == "I8")
        L.append("")
        L.append(f"totals: B0 {tot['B0']} of {cap['B0']} (+{own_dm} own); B3 {tot['B3']} of {cap['B3']} "
                 f"(+{own_pm} own PM); B1 {tot['B1']} of {cap['B1']}")
        L.append(f"SDRAM far rings (padded to 16-column multiples + a 16-column mirror each): {self.sdram_total} "
                 f"words = {self.sdram_total:#x} of {SDRAM_WORDS:#x}")
        for l, (o, w, c) in self.sdram.items():
            L.append(f"  L{l:<2d} d {D[l]:3d}: +{o:#07x}, {c} columns ({w} words) + mirror")
        L.append(f"borrowed records: {','.join(f'fx.{n}' for n in self.borrow)}; own fx.{OWN}")
        return "\n".join(L)


def _first_fit(m, regions, items, fixed=()):
    free = [[n, a, b] for n, a, b, _ in regions]
    for name, size, reg in fixed:
        f = next(x for x in free if x[0] == reg)
        if f[2] - f[1] < size:
            raise ValueError(f"no room for {name} ({size}) in {reg}")
        m._place(name, f[1], size, reg)
        f[1] += size
    for name, size in sorted(items, key=lambda x: -x[1]):
        f = next((x for x in free if x[2] - x[1] >= size), None)
        if f is None:
            raise ValueError(f"no room for {name} ({size})")
        m._place(name, f[1], size, f[0])
        f[1] += size


def stream_words(l):
    return 8 + C * C * K[l]


def ring_words(l):
    return C * ((K[l] - 1) * D[l] + 16)


def pack(variant="fn1"):
    """The FULLNAM1 memory map -> Map. variant "fn1" (this image) or "lite_open"."""
    if variant not in VARIANTS:
        raise ValueError(f"variant {variant!r}: one of {VARIANTS}")
    if variant == "fn1":
        borrow, b3 = BORROW, B3_REGIONS
    else:
        borrow, b3 = tuple(range(1, 13)) + (14, 15), _b3_regions(1)
    m = Map(variant, borrow, {"B0": list(B0_REGIONS), "B3": list(b3), "B1": list(B1_REGIONS)})
    # B0: weights, table, head ring, I/O, state
    r3 = B0_REGIONS[-1]
    streams = [(f"stream.L{l}", stream_words(l)) for l in range(NL) if K[l] == 6]
    ones = [(f"w1.L{l}", C * C) for l in range(NL - 1)]
    small = [("head", 128), ("rech", C), ("table", 24 * 16), ("hring", 256), ("io", 64)]
    _first_fit(m, m.regions["B0"], streams + ones + small,
               fixed=[("state.pad", FN_BASE - r3[1], r3[0]), ("state", STATE_RESERVED, r3[0])])
    # B3: the near rings, SAVE and globals
    rings = [(f"ring.L{l}", ring_words(l)) for l in range(NL) if l not in FAR]
    _first_fit(m, m.regions["B3"], rings, fixed=[("save", 64, "R2'"), ("glob", 32, "R2'")])
    # B1: the K = 15 stream of L15, the TCBs, the staging buffers (the DMA's block)
    sb = C * 6 * 16
    _first_fit(m, m.regions["B1"], [], fixed=[("stream.L15", stream_words(15), "fx.13 H4 (own)"),
                                              ("tcb", len(FAR) * 6 * 6, "fx.13 H4 (own)"),
                                              ("stage.1", sb, "fx.14 H4"), ("stage.2", sb, "fx.14 H4"),
                                              ("stage.3", sb, "H4 free tail")])
    m.items.sort(key=lambda x: x[1])
    # own instance
    m._own("own_dm.stream.L14", "I0", OWN_DM_OFF, stream_words(14))
    m._own("own_pm.ascr", "I8", OWN_PM_OFF, 160)
    m._own("own_pm.bias", "I8", OWN_PM_OFF + 160, NL * C)
    if OWN_DM_OFF + stream_words(14) > INST_DM_WORDS or OWN_PM_OFF + 160 + NL * C > INST_PM_WORDS:
        raise ValueError("the own instance is too small")
    # SDRAM far rings
    off = 0
    for l in FAR:
        cols = -(-((K[l] - 1) * D[l] + 16) // 16) * 16
        m.sdram[l] = (off, C * cols, cols)
        off += C * (cols + 16)
    m.sdram_total = off
    if off > SDRAM_WORDS:
        raise ValueError(f"SDRAM rings {off:#x} > {SDRAM_WORDS:#x}")
    return m


if __name__ == "__main__":
    import sys
    print(pack("lite_open" if "--lite-open" in sys.argv else "fn1").report())
