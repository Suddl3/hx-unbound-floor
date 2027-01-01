"""AFB for FN6c (env NAM_AFB=1): the ARM merges a stored NAM A2 Full capture into the built-in Full table and pushes
it into DSP 1's resource-cache reserve with message 0x11, then bounces the engine so its INIT re-reads it.

m4/nam_afb.s is position independent (its own words are reached pc-relative), so the integration (A5) places it at
any word-aligned address in writable local SRAM, as the lock module. It is assembled with zig's clang like the
mirror: `python nam_afb.py --assemble` writes m4/nam_afb.bin and checks m4/nam_afb.json (symbol offsets); `--check`
verifies both without changing them; `--assemble --update-symbols` accepts a reviewed change of the offsets.

Entries (offsets in the json, Thumb: | 1):
    afb_init  ()             the boot hook calls it once, after the store module's init: AFB's words, HOLD := 0,
                             the tick listener registered (ui_addListenerNamed, class 3, name "nam_afb").
    afb_tick  (event, ctx)   the listener's handler (registered by afb_init; not called by anyone else).
build(lock, ...) returns the module's bytes: the code, the build's words (the lock's entries and HOLD, FN4's SHADOW,
the template's place and hash, the table geometry, C_SELM) and the run tables generated from nam_full_raw.value_map().
C_SELM (selm=1, the release profile: stage_full passes NAM_RELEASE): AFB writes the store's SEL from path 1's Full Model
(Model = slot); 0 (the debug twin): SEL is the store's (op 9).

NAM_STORE_LITE=1 (off by default) builds the lite variant (m4/nam_afb_lite.bin / .json,
`.if LITE` blocks, preamble(lite)): the Lite feed (FEED_DOC) in AFB's tick, DSP 0's cap and both DSPs' caps at POOL_CAP.
Without the switch the committed Full store bin is used unchanged (byte-identical: `--check`).

The feed host (HOST_DOC): the same source assembled `FULL 0` (with LITE 1) for a store build without NAM Full,
m4/nam_afb_host.bin / .json, and its debug twin m4/nam_afb_host_debug.bin / .json (HDBG). It is the Lite feed with the
tick that runs it and nothing of AFB's: build_host(nc_init) writes its one build word, entries_host(base) names its
entries (the boot hook's target afb_boot, afb_init, the listener's handler afb_tick), boot_tramp(target) is the boot
site's jump. That path uses neither the lock nor the generator (no nam_full_raw / nam_full_floor import).

The behaviour (one bounded stage a tick; every lock but the event queue's own by try-lock) is described at the top of m4/nam_afb.s and in
AFB_DOC below. AFB writes no store word but FLIP_REQ (cleared after a flipped push, as the interface says) and, with
C_SELM, SEL; it calls the store's store_idle (SB_FN_IDLE) from IDLE and OFF.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

import nam_store as NS

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "m4", "nam_afb.s")
BIN = os.path.join(HERE, "m4", "nam_afb.bin")
SYMS = os.path.join(HERE, "m4", "nam_afb.json")
BIN_LITE = os.path.join(HERE, "m4", "nam_afb_lite.bin")      # the NAM_STORE_LITE variant (the Lite feed)
SYMS_LITE = os.path.join(HERE, "m4", "nam_afb_lite.json")
BIN_HOST = os.path.join(HERE, "m4", "nam_afb_host.bin")      # the feed host (FULL 0: a store build without NAM Full)
SYMS_HOST = os.path.join(HERE, "m4", "nam_afb_host.json")
BIN_HOST_DEBUG = os.path.join(HERE, "m4", "nam_afb_host_debug.bin")      # its debug twin (HDBG)
SYMS_HOST_DEBUG = os.path.join(HERE, "m4", "nam_afb_host_debug.json")
VARIANTS = (dict(), dict(lite=True), dict(host=True), dict(host=True, debug=True))    # assemble / load keywords
ENABLED = os.environ.get("NAM_AFB") == "1"
NAM_FULL_DIR = os.environ.get("NAM_FULL_RAW_DIR") or HERE    # nam_full_raw's folder (a test override; the build removes it)
M32 = 0xFFFFFFFF

# ---- fixed values: the built-in table's place, size and magic
TPL_SECTOR, TPL_OFF = 0x101AD, 0xA4         # the built-in table on the eMMC (Entry 5), little-endian words
TABLE_WORDS, TABLE_COUNT, MAGIC = 13495, 13492, 0x464E4D31
RAW_BYTES = 48428
RESERVE_OFFSET, RESERVE_WORDS = 0x3FCB00, 0x3500
CAP_FULL = 0x400000
CAPACITY_WORD = 0x28166658                  # DSP 1's record 0x28166654 + 4
KEY = 0x464E4D31                            # the 0x11 header's key (the DSP does not use it)
# ---- SDRAM: AFB's part of FN's block (nam_store.SB .. SB + FN_SPAN), after the store's staging buffer and up to the
# store's name cache (nam_store.TITLE); the .equ lines of nam_afb.s come from preamble()
SB, SB_SIZE = NS.SB, 0x100                  # the shared state block
CAPBUF, TPLBUF, MRGBUF = NS.SB + 0xE000, NS.SB + 0x1A000, NS.SB + 0x28000
REGION_END = NS.TITLE
assert CAPBUF == NS.STAGING_END
HASH_SEED, HASH_MUL = 0x811C9DC5, 0x9E3779B1
# ---- the Lite feed (NAM_STORE_LITE): the Lite pool at the top of each DSP's resource cache, just below the Full reserve
# (nam_floor.POOL_CAP / POOL_WORDS, asserted equal by test_lite_feed): flag of number n at POOL_CAP + n - 1, its 2,048
# words (the store's WAV-order payload reversed) at POOL_DATA + (n - 1) * SLOT_WORDS
POOL_WORDS = 128 + 128 * 0x800
POOL_CAP = RESERVE_OFFSET - POOL_WORDS          # 0x3BCA80: both DSPs' capacity words with the feed
POOL_DATA, SLOT_WORDS = POOL_CAP + 128, 0x800
assert POOL_CAP == 0x3BCA80
RC_DSP0 = NS.RC_DSP[0]                          # DSP 0's record (ctx 0x28156d28 + 0x5484); DSP 1's is CAPACITY_WORD - 4
assert NS.RC_DSP[1] == CAPACITY_WORD - 4
LBUF = CAPBUF + 0x2000                          # store_read_lite's destination (WAV order), reversed into CAPBUF
# The version tables (#76 part 3; nam_afb.s V_*: VMASK, PMIR0 / 1, VSCAN, TYPES, LSRC, the type poll): 412 B in the 512 B
# between the Full's capture buffer (CAPBUF + RAW_BYTES = SB + 0x19D2C) and the template buffer
VT, VT_SIZE = NS.SB + 0x19E00, 0x19C
assert CAPBUF + RAW_BYTES <= VT and VT + VT_SIZE <= TPLBUF
FEED_OFF = {1: "its capacity word is not 0x400000 (DSP 0: nor the feed's POOL_CAP; DSP 1: AFB off, reason 1)",
            2: "an entry ends above POOL_CAP at the cap (DSP 1: capped at 0x3FCB00 as the Full store, AFB on; or AFB off, reason 2, "
               "when one ends above 0x3FCB00 too)",
            3: "a later entry ends above the cap (DSP 1: AFB off, reason 10)",
            4: "4 sends to the DSP failed in a row",
            5: "DSP 1: AFB off for another reason (SB_REASON)"}
# LDSP, a byte a DSP (DSP 1 at bit 8): bits 0..1 cap (0 waiting, 1 capped, 2 off), 2 its flag table cleared, 3 its off
# pass done (fd_drop), 4..7 the FEED_OFF reason; bit 16 (+ 8 d): the off pass ended on MAX_TRIES failed sends (guards may
# be left; a later cache reset on that DSP re-arms it once); bit 17 (+ 8 d): its record not usable now (valid byte 0 or no ctx)
# With AFB, DSP 1's cap is AFB's (its bits 8..9 are 0 or 2: a fed DSP 1 reads 0x04); in the feed host DSP 1's byte is
# as DSP 0's (0x05 capped and cleared).
# The feed host's off reasons, either DSP (HOST_DOC): no AFB, so no reason 5 and no 0x3FCB00
HOST_FEED_OFF = {1: "its capacity word is neither 0x400000 nor the feed's own POOL_CAP",
                 2: "an entry ends above POOL_CAP at the cap", 3: "a later entry ends above POOL_CAP",
                 4: "4 sends to the DSP failed in a row"}
WATCH_REC = 0xD300                              # the watch's notice (0xa8 B): its offset in MRGBUF, after the table
assert 4 * TABLE_WORDS <= WATCH_REC and MRGBUF + WATCH_REC + 0xA8 <= NS.SB + NS.TITLE_OFF
HOST_D_SIZE = 0x60                              # the host's run-time words (nam_afb.s D_SIZE with FULL 0)

STATE_INIT, STATE_ON, STATE_OFF = 0, 1, 2
MODEL_POLL = 5                              # C_SELM: IDLE ticks from one Model poll to the next (nam_afb.s MODEL_POLL)
# nam_afb.s's hand-kept state-block offsets: each must be nam_store's (sb_check, in assemble and build)
SB_EQU = {"SB_MAGIC": "MAGIC", "SB_SEL": "SEL", "SB_SELST": "SELST", "SB_STLEN": "STAGED", "SB_FLIP": "FLIP",
          "SB_FNREAD": "FN_READ", "SB_STATE": "AFB_STATE", "SB_REASON": "AFB_REASON", "SB_CAP": "CAP",
          "SB_TOK": "TEMPLATE_OK", "SB_HAVE": "HAVE", "SB_PUS": "PUSH_US", "SB_PUSHES": "PUSHES",
          "SB_PFAILS": "PUSH_FAILS", "SB_GEN": "GEN", "SB_FNIDLE": "FN_IDLE", "SB_FNLITE": "FN_LITE",
          "SB_TREADY": "TREADY", "SB_LDIRTY": "LDIRTY", "SB_LMIR0": "LMIR0",
          "SB_LMIR1": "LMIR1", "SB_LSTEP": "LSTEP", "SB_LREQ": "LREQ", "SB_LRES": "LRES", "SB_LCNT": "LCNT",
          "SB_LSTALE0": "LSTALE0", "SB_LSTALE1": "LSTALE1", "SB_LFAIL": "LFAIL", "SB_LDSP": "LDSP",
          "SB_FNVREAD": "FN_VREAD", "SB_WATCH": "WATCH", "SB_MOUNT": "MOUNT"}
REASONS = {1: "cap: the capacity word is not 0x400000", 2: "cap: an entry ends above 0x3FCB00 (or a bad count)",
           3: "template: card read failed 3 times", 4: "template: magic", 5: "template: count",
           6: "template: W[2] != sum", 7: "template: hash", 8: "push / bounce failed 4 times in a row",
           9: "HOLD held past 300 ticks: the cycle given up (a failure; retried)",
           10: "after the cap, a stock cache entry ends above 0x3FCB00 (off, no further push)",
           0x201: "capture: wrong length (built-in pushed)", 0x202: "capture: W[2] != sum (built-in pushed)",
           0x203: "capture: a rolling-checksum run (built-in pushed)", 0x204: "capture: S_WSUM_REF (built-in pushed)",
           0x300: "no store_read_capture (built-in pushed)", 0x301: "SEL_STAGED with nothing staged (built-in)"}
# 0x100 + n: store_read_capture returned -n (0x13c empty, 0x13d damaged, 0x13e needs-fix, 0x13f foreign, 0x141 not
# mounted); the built-in table was pushed.

AFB_DOC = """\
AFB (nam_afb.s). Stages, one per tick of the UI scan task (class-3 listener, about every 10 ms):
BOOT nothing until 0x28185321 (app started). CAP: DSP 1's capacity word 0x28166658 capped to 0x3FCB00 only when it
reads exactly 0x400000, the record is valid (+0x5010) and every entry's offset + size <= 0x3FCB00, all under the
record's mutex (+0x5014, by try-lock: the mutex dspResCache_lookup takes and the uploads hold; busy: next tick). Any
other value: AFB off (0: wait). Every later tick re-reads the word: our 0x3FCB00 = fine; anything else = a cache reset
(HAVE 0, a cycle in progress restarts, HOLD cleared) and the cap again. And every tick after the cap: if the entry count
or the last entry's end differs from the last check, the entries added since (all of them when the count fell) are
checked under the record's mutex (busy: next tick, nothing else that tick); one ending above 0x3FCB00: AFB off (reason
10, no further push).
TPL: 106 sectors from 0x101AD, 16 a tick, under the card mutex by try-lock. TCHK: FNM1, 13,492, W[2] = sum W[3..], the
build's hash; any miss: AFB off (the Full stays silent, never wrong data). Then AFB on.
IDLE: first store_idle(0) through the store's SB_FN_IDLE (0x50; only with MAGIC FN6C and the entry set): 1 = it read the
card this tick or its boot mount is pending (at most nam_store.IDLE_GATE busy tries): nothing else this tick. With
The engine watch (eng_watch, first in every IDLE tick; it never ends the tick): a Full on path 1 whose engine is missing
because its block notice was lost in a full event queue. Static reads only: SCAN0 != 0, CENS1 = 0 (DSP 1 empty), the
lock's LAST = 0 (a block edit since the last load: a stored Full without an engine stays as stored), UNLOCK 0, Spillover
off, core state 2, busy 0. All of it for 30 ticks in a row with the Full at one position: the notice 0x4E46
(fullnam_lock.CODE_HEAL) posted as stock posts a core notice (0x2808f708: copied into the event queue, whose short mutex it
takes; a full queue drops it), and the lock's H1 places the engine in the event task. At most 5 posts a case, 100 ticks
apart, then given up. A case ends when the Full goes or moves, DSP 1 is not empty, or LAST is not 0 (a load); anything
else only starts the 30 ticks again. Counts: nam_store.SB_OFF["WATCH"].
C_SELM (release): every MODEL_POLL (5) IDLE ticks, path 1's Full Model read under the core mutex (try-lock): SEL := the
Model if 1..128 else 0; no Full on path 1, the core busy or a refused read: SEL kept and the poll stays due; a poll
tick does nothing else. Every IDLE tick that starts no cycle ends with store_idle(1); OFF calls store_idle(1) every
tick. Never in BOOT / CAP / TPL / TCHK or READ .. MAP.
WANT = 0xff if SEL_STAGED == 1, else SEL if 1..128 (nam_store LO..HI), else 0 (the built-in table); GEN = the
store's 0x4C; the store's words only when its MAGIC is FN6C (else WANT 0, GEN 0). A cycle starts when WANT != DONE
(the WANT last served), GEN != the GEN it was served under, or FLIP_REQ != 0, and DSP 1 holds exactly our engine:
the static census (SCAN0 != 0, CENS1 == 1) then, under the core mutex (try-lock, state 2, busy 0), SHADOW's adopted
bits 0 and the engine's Model 3..5 (H3's predicate; else 50 ticks before the next probe). Path 1's Model 6 never
starts a cycle: only WANT / GEN / FLIP_REQ / a reset do.
READ (1..128, 0xff with STAGED_LEN > 0): store_read_capture(WANT, CAPBUF, 48428): 48,428 = the capture; -64 = again
next tick; else the built-in (AFB_REASON 0x100 + code, or 0x201). MERGE: template -> MRGBUF; the capture by the
run table; W[2] == sum W[3..], the 30 rolling runs == their references, sum of references == S_WSUM_REF, else the
built-in (0x202..0x204); then rest_fill: the history the engine starts from (each ring's pattern) becomes what the
capture holds in silence, worked out from its weights, and W[2] the sum with it: from zeros it swings for up to 75 ms, a
pop at every change. A value of 65,536 or more, or not a number, stays as it came. FLIP_REQ: one structure word XOR 1 in
the merge buffer.
PUSH, the engine playing on (it reads the table only in its INIT, which sums all of it before it writes anything): under
the core mutex, the engine still ours (else IDLE, probed again later): record valid, ctx set, the core mutex by try-lock (else wait); 0x1001068c(ctx, 1);
msg11(ctx + 0x10, {key, 0x3FCB00, 13495}, the RAM stream, 53,980, token -2); 0x1001068c(ctx, 0); PUSH_US; a negative
send = a failure. HAVE := the table's source (0x100 the built-in table, or the number / 0xff; a flipped table too,
FLIP_REQ := 0: it stays until GEN moves). HAVE 0: nothing pushed.
HOLD: under the core mutex: the lock's HOLD := 1, then SETM(engine, 3) unless already 3. The engine gone since the
push: done, the next one starts from the table. The silence of a change is from here to the end of the engine's INIT.
MAP: from the next tick, 3 ms after HOLD at the earliest (the engine must miss a block to start again), under the core mutex: no Full / no engine / not ours: HOLD := 0, done. Engine off 3 (a new engine from a preset
load, or a missed H3): SETM 3 again, one tick, MAP again (3 times at most, then a failure). On 3: T = map(GETM(path 1)),
HOLD := 0, SETM(engine, T) unless 3; DONE := the cycle's WANT, with its GEN. Busy core or a failed GETM: the same
stage next tick.
HOLD budget: HOLD set for more than 300 ticks (MAP, WAIT2: a MAP that cannot finish): a failure (reason 9).
A failure (send < 0, SETM < 0, too many re-bounces, the HOLD budget): HAVE := 0, HOLD := 0, PUSH_FAILS + 1, DONE :=
none (retried); the 4th failure in a row: AFB off (reason 8). A cycle given up or AFB off from HOLD .. WAIT2: the
engine's restore, one try a tick (core by try-lock), at most 300 ticks: our engine on 3 goes to map(path 1's Model).
"""

FEED_DOC = """\
The Lite feed (NAM_STORE_LITE: m4/nam_afb_lite.bin). One unit a tick at most: one card
read or one 0x11 (with AFB's own stages and store_idle's reads: never two in a tick).
CAP: DSP 1's capacity word is capped at POOL_CAP (0x3BCA80) instead of 0x3FCB00 (cap_check, CAP1: the cap value, every
entry bound at the cap and later; an entry above it: AFB off as before, reasons 2 / 10, so the Full fails closed with
the pool). AFB's Full push stays at 0x3FCB00, above the pool. DSP 0's record 0x2815C1AC is the feed's (fd_cap0, every
tick from CAP on, after DSP 1's check, only with the feed on): 0x400000 -> POOL_CAP under its mutex (try-lock) when every
entry ends at or below POOL_CAP; re-read every tick: the feed's POOL_CAP = the watch (entries added since); rewritten = a
cache reset (cap, CLEAR, every Lite again); another value or an entry above POOL_CAP at the cap or later: DSP 0's feed off
(LDSP reasons 1 / 2 / 3), never AFB's. A tick that took DSP 0's mutex does nothing else.
The DSP 1 split: an entry ending above POOL_CAP at the cap but every one at or below 0x3FCB00: DSP 1 capped at
0x3FCB00 (the Full store's cap; D_CAPV, the cap as written, is then the watch's bound; a reset re-caps at POOL_CAP, or at 0x3FCB00
once DSP 1's feed is off, whatever the reason: one rule, cc_target), AFB on, DSP 1's feed off
(reason 2); one above 0x3FCB00 too: AFB off (reason 2) as the Full store. A later entry above the cap as written: AFB off (reason 10)
as the Full store. AFB off (any reason) turns DSP 1's feed off (FEED_OFF 1 / 2 / 3 / 5) and nothing else of the feed: in OFF the tick
runs DSP 0's cap, CLEAR, store_idle(1) and the feed (DSP 0 only).
A DSP whose feed goes off, in any off state (reasons 1..5, feed-only at boot, refused at boot, a later entry, failed
sends; mirrored or not), runs the off pass (fd_drop, before any other feed work, one target a tick): every run of its
flag table and every slot's top word (the payload's word 0, 0.5, what the kernel's n_chk reads first) that no stock
entry covers is zeroed, each send under the record's mutex held from the coverage scan (fd_gap) through the send; a
target under stock is stock's and skipped; a failed send is retried, MAX_TRIES in a row ends the pass with LDSP bit 16
(+ 8 d). Done: LMIR emptied, bit 3. Up to 129 sends (about 1.3 s), once per off. A cache reset seen on a DSP whose pass
gave up (bit 16 + 8 d) or has not finished re-arms it once against the new stock layout (fd_rearm: progress, tries, bits
3 and 16 cleared). A reset is seen as: DSP 1's word rewritten, by cap_check (lost) while AFB is on, by t_off (D_C1CAP,
seeded at go_off) in OFF; DSP 0's word changed while it is off (fd_cap0, D_C0CAP); either record usable again after
not (fd_recbits: a reset drops the valid byte first), which covers a reset that leaves the word as it was (DSP 0 off
for reason 1 / 2, AFB off for reason 1 / 2: DSP 1 never capped). Left unseen: such a same-word reset whose valid-byte
drop falls between two feed ticks (fd_recbits samples once a feed tick). A clean pass is not re-run. Between resets a
given-up pass is not retried (the other DSP is fed). After it nothing in the area passes
n_chk but stock data that carries the three floats: no warm-boot leftover, no header over a body stock overwrote.
A capped DSP whose record is not usable (valid byte 0 or no ctx) is not ready: its numbers wait, the other DSP is fed;
LDSP bit 17 (+ 8 d) shows it (fd_recbits, every feed tick).
Still coupled (M3): DSP 0's cap and CLEAR run after cap_check returns 0, so outside OFF a DSP 1 whose capacity word stays
0 or whose record never becomes valid (cc_wait), or an engine restore pending (D_REST), holds DSP 0's feed too
(bring-up corners). Any AFB off silences every DSP 1 Lite for the session (DSP 1's feed off, its pool invalidated).
CLEAR (fd_clear, in TPL / TCHK / IDLE and OFF after the caps): a capped DSP whose flag table is not cleared: one 0x11 of 128 zero
words at POOL_CAP; its LMIR emptied and every number stale for it (LSTALE all); a step in progress at that DSP back to
its sub-step 0 (a reset between its data and flag on lost the data: data again before the flag on). Boot: CAP DSP 1, CAP DSP 0, CLEAR DSP 0,
CLEAR DSP 1, then the template (TPL / TCHK) and IDLE.
FEED (fd_feed, at IDLE's exits that start no Full cycle, after store_idle(1) when it did not read the card; in OFF too
but never on a tick that read path 1's Model (C_SELM: a due poll that read nothing - no Full, the core busy, refused -
leaves the tick to the feed)): the step in progress (LSTEP), else the POOL request (LREQ, op 0x4C), else the numbers:
LDIRTY folded into both LSTALE sets and cleared under IR mutex A (try-lock); with TREADY 1, the numbers a ready DSP (capped
and cleared) has stale, ascending: an entry not read yet waits; not an OK Lite / Pedal (name cache state & 3 NAMED /
NONAME, kind bits 1 / 2): each ready DSP's stale bit cleared at once, or, where LMIR has it, a flag off (a step); a Lite /
Pedal: a step. Numbers that need no read and no send cost no tick.
A step: READ store_read_lite(n, LBUF) (-64: next tick; any other refusal: LFAIL + 1, flag off only) reversed into CAPBUF;
then DSP 0, then DSP 1, each if ready and stale: flag off (only if LMIR has n) -> data (2,048 words at POOL_DATA + (n - 1)
* 0x800) -> flag on (LMIR set only after it returned >= 0; then its stale bit cleared), one send a tick. A Full cycle
between the steps takes CAPBUF (its READ): the feed reads n again before the data (D_BUFV). A send < 0: LFAIL + 1, the
same send next tick; the 4th in a row to a DSP: that DSP's feed off (reason 4). GEN and SEL are never the feed's.
POOL (op 0x4C, the debug twin): LREQ = n | mask << 8 | action << 12 | 1 << 31, run when no step is in progress: action 0
COPY (under IR mutex A: STAGED 8,192 and S_KIND 2 / 3, else every asked DSP refused) the staging reversed into CAPBUF,
then per asked ready DSP flag off (always) -> data -> flag on; 1 the flag off; 2 the cap states only. LRES per DSP (cap
state, result 1 done / 2 refused / 3 a send failed, pushes), bit 31 done; LREQ's bit 31 cleared. No card access.
"""

HOST_DOC = """\
The feed host (nam_afb.s assembled FULL 0, LITE 1: m4/nam_afb_host.bin; a store build without NAM Full). The Lite feed
(FEED_DOC: CLEAR, FEED, the off pass, the POOL request, one card read or one 0x11 a tick) with its own tick in place
of AFB's stages. No template, no capture read, no Full push, no lock call, no HOLD word, no Model poll, no 0x3FCB00.
afb_boot: the boot hook's target (the boot site's 8 bytes are boot_tramp(afb_boot)); r4 = app_init2's result. r4 < 0
(a failed boot step): the stock code only. Else nc_init through the build's word afb_ncinit (the state block, the name
cache; no card access), then afb_init; then the three displaced instructions (mov r0, r4; add.w sp, sp, #0x208;
pop {r4, pc}).
afb_init: the host's words zeroed, the listener (in them) registered: class 3, handler afb_tick, name "nam_afb".
afb_tick (event, ctx), AFB's OFF path for both DSPs: nothing before APP_STARTED (0x28185321); then
CAP: fd_cap(0), then fd_cap(1): DSP d's capacity word capped 0x400000 -> POOL_CAP (0x3BCA80) under its record's mutex
(try-lock) when the record is valid and every entry ends at or below POOL_CAP; re-read every tick: the feed's POOL_CAP =
the watch (entries added since); rewritten = a cache reset (cap, CLEAR, every Lite again, that DSP alone); 0, a record
not valid yet or a busy mutex: that DSP waits and nothing else does. Its feed off, for good (HOST_FEED_OFF, LDSP bits
4..7 of its byte): 1 another capacity value, 2 an entry above POOL_CAP at the cap (the word stays 0x400000), 3 a later
entry above it, 4 failed sends. A tick that worked under a record's mutex does nothing else.
CLEAR (fd_clear): a capped DSP whose flag table is not cleared: one 0x11 of 128 zero words; the tick's unit.
store_idle(1) through SB_FN_IDLE (the store's read-only mount, its name reads, the arm's time limit): 1 = it read the
card: no feed this tick. Never store_idle(0).
FEED (fd_feed), as with AFB: the off pass of a DSP whose feed is off, the step in progress, the POOL request, the
numbers (TREADY 1; kind 2 with any layer byte and kind 3 alike). Both DSPs are the feed's: LDSP byte d is 0x05 once
DSP d is capped and cleared. Its feed is off when bits 0..1 are 2, whatever bits 2 and 3 hold (a DSP that goes off
after its flag table was cleared keeps bit 2), so its low nibble is 2, 6, A or E and the high nibble the reason.
The debug twin (HDBG, m4/nam_afb_host_debug.bin): LCNT's bits 0..15 count the sends that returned >= 0 (mod 65,536)
and its byte 2 + d the flag-on sends to DSP d (mod 256), so INFO 37 tells for each DSP alone whether Lites were sent
and switched on. The bytes wrap: after 256 flag-on sends to a DSP its byte reads 0 again, as for a DSP never fed, so
read INFO 37 soon after boot (one flag-on send per stored Lite) or count a wrap in. The release host's LCNT is the
plain 32-bit count. Op 0x4C POOL reaches the feed in the twin only
(nam_store.build(host=True): FEAT_HOST and the op table's switch byte).
"""

# The firmware bytes nam_afb.s relies on (Entry 0, 3.80.0; FN6b equal): (address, first bytes, what)
STOCK = (
    (0x2809300C, "014b18787047", "the app-started getter (ldr r3, =0x28185321; ldrb r0, [r3])"),
    (0x28093014, "21531828", "its literal 0x28185321"),
    (0x2813E63C, "20b9044b18680830", "dsp_model_lock (the core mutex at [0x284e5758] + 8)"),
    (0x2813E650, "58574e28", "its literal 0x284e5758"),
    (0x28093018, "014b1878", "the busy getter"),
    (0x28093020, "25a31828", "its literal 0x2818a325"),
    (0x28156C90, "5ff800f059920810", "the try-lock veneer (-> 0x10089259)"),
    (0x281569F8, "5ff800f069910810", "the mutex unlock veneer (-> 0x10089169)"),
    (0x10089168, "08b500f097f80020", "the unlock: bl 0x1008929c (the recursive mutex's release); movs r0, #0"),
    (0x10089258, "70b50546", "the try-lock"),
    (0x1000504C, "2de9f04f4d4c", "emmc_read_blocks (ldr r4, =card driver)"),
    (0x10005188, "00000810", "its literal: the card driver 0x10080000 (mutex at +0)"),
    (0x1000E2BC, "0348", "the bring-up's literal load of DSP 1's record"),
    (0x1000E2CC, "54661628", "the literal 0x28166654"),
    (0x1000E2A6, "0848", "the bring-up's literal load of DSP 0's record (-> 0x1001130c, as DSP 1's)"),
    (0x1000E2C8, "acc11528", "the literal 0x2815C1AC (DSP 0's record: the Lite feed's cap)"),
    (0x1001068C, "70b503690446", "the per-DSP cork / uncork (ctx, on)"),
    (0x1001142C, "00f5a0471437", "dspResCache_lookup: r7 = the record + 0x5014 (its mutex, then stream_lock)"),
    (0x100114D8, "00f5a0401430", "dspResCache_release: the record + 0x5014 (the unlock)"),
    (0x10011562, "fff793f8", "stock dspResCache_upload: bl 0x1001068c (cork)"),
    (0x10011582, "fff783f8", "stock dspResCache_upload: bl 0x1001068c (uncork)"),
    (0x1000E5A4, "10b588b00192", "dspCtl_msg11"),
    (0x1000F224, "a5e50010", "the DSP client vtable's msg11 slot (+0x5c)"),
    (0x10009BCC, "0120fff77fbf", "the microsecond clock"),
    (0x2808C1E4, "10b582b00446", "ui_addListenerNamed"),
    (0x2808F708, "0146a822012068f0efba", "the core notice's post: (record) -> post(1, record, 0xa8)"),
    (0x280F7CF0, "10b584b04ff0020c", "the event queue's post (the record copied; a full queue drops it)"),
    (0x28114A1C, "32f050bd", "the current preset (b.w to its body): the Lite feed's block-type read"),
)
# (The feed's other preset call, the block descriptor 0x28148ccc, is stock where the feed host runs (dsp_meter.STOCK checks
# it) and NAM Full's lock jump there (fullnam_lock: the grid's source) where AFB runs: the same answers for path 1 / 2's
# Lite and Pedal blocks.)


def check_stock(im):
    """Every firmware fact the module relies on, against an Entry 0 (stage_main.Image)."""
    for va, want, what in STOCK:
        got = im.rd(va, len(want) // 2).hex()
        assert got == want, f"{va:#x} ({what}) is not stock: {got}"


# The feed host's boot hook: 0x2811431c's join after `bl app_init2` (0x28114362; `mov r4, r0` at 0x28114366) is
# 0x28114368 (mov r0, r4; add.w sp, sp, #0x208; pop {r4, pc}; word aligned; also the join of the three error paths,
# r4 < 0). NAM Full's boot stub uses the same site (stage_full.BOOT_SITE).
BOOT_CALL, BOOT_CALL_STOCK = 0x28114362, bytes.fromhex("7ff72bf80446")    # bl app_init2 (0x280933bc); mov r4, r0
BOOT_SITE, BOOT_STOCK = 0x28114368, bytes.fromhex("20460df5027d10bd")     # mov r0, r4; add.w sp, sp, #0x208; pop {r4, pc}
BOOT_FUNC, BOOT_FUNC_STOCK = 0x2811431C, bytes.fromhex("10b5adf5027d")     # push {r4, lr}; sub.w sp, sp, #0x208
HOST_UNUSED = (0x1000504C, 0x10005188, 0x10009BCC)      # STOCK's entries the host does not use: the card read, the clock
HOST_BOOT_STOCK = (
    (BOOT_FUNC, BOOT_FUNC_STOCK.hex(), "the boot function's head (push {r4, lr}; sub.w sp, sp, #0x208)"),
    (BOOT_CALL, BOOT_CALL_STOCK.hex(), "bl app_init2; mov r4, r0"),
    (BOOT_SITE, BOOT_STOCK.hex(), "the boot site (mov r0, r4; add.w sp, sp, #0x208; pop {r4, pc})"),
)

BLOCK_DESC = 0x28148CCC
HOST_STOCK = ((BLOCK_DESC, "f0b5064697b00846", "the block descriptor (preset, block id, out): the feed's block types"),)


def check_host_stock(im, boot_site=True):
    """Every firmware fact the feed host relies on, against an Entry 0: STOCK without the card read and the clock, and
    the boot function around the hook. boot_site False: without the boot site's own 8 bytes (an image whose boot site
    is taken already: the tests' NAM Full image)."""
    for va, want, what in tuple(s for s in STOCK if s[0] not in HOST_UNUSED) + HOST_BOOT_STOCK + HOST_STOCK:
        if va in (BOOT_SITE, BLOCK_DESC) and not boot_site:
            continue                    # (NAM Full's image: its boot stub and its lock's jump at the descriptor)
        got = im.rd(va, len(want) // 2).hex()
        assert got == want, f"{va:#x} ({what}) is not stock: {got}"


def boot_tramp(target):
    """BOOT_SITE's 8 bytes: ldr.w pc, [pc, #0]; .word target | 1 (BOOT_SITE is word aligned: the literal is BOOT_SITE
    + 4). target: afb_boot (entries_host's boot)."""
    assert BOOT_SITE % 4 == 0
    return bytes.fromhex("dff800f0") + struct.pack("<I", target | 1)


def tpl_hash(words):
    """The template hash nam_afb.s computes over the 13,495 words it reads (h ^= w; h *= HASH_MUL; h = rotr(h, 17))."""
    h = HASH_SEED
    for w in words:
        h = ((h ^ w) * HASH_MUL) & M32
        h = ((h >> 17) | (h << 15)) & M32
    return h


def _raw_module():
    if NAM_FULL_DIR not in sys.path:
        sys.path.insert(0, NAM_FULL_DIR)
    import nam_full_raw
    return nam_full_raw


def tables():
    """The run tables and table constants from the generator's value map (nam_full_raw), self-checked:
    -> dict(runs=[(pos, len)] (floats then integers, the raw payload's order), roll=[(pos, len, refpos)],
    wsum_pos, flip_pos, builtin (the built-in table's 13,495 words), hash (of builtin), rest (rest_table()))."""
    R = _raw_module()
    import nam_full_floor as K1
    from fn1_layout import FN_BASE, S_WSUM_REF
    vm = R.value_map()
    runs = R._runs(vm.floats) + R._runs(vm.ints)
    assert sum(n for _, n in runs) == R.RAW_WORDS == 12107
    assert all(0 <= p and p + n <= TABLE_WORDS and 0 < n < 1 << 16 for p, n in runs)
    src = R._table()
    assert len(src) == TABLE_WORDS and src[0] == MAGIC and src[1] == TABLE_COUNT
    inv = {}
    for p, d in R._walk(src).items():            # the table position INIT writes last for each destination
        inv[d] = p
    roll = []
    for k, (sel, off, m) in enumerate(vm.roll_runs):
        ps = [inv[(sel, off + q)] for q in range(m)]
        assert ps == list(range(ps[0], ps[0] + m)), f"rolling run {k} is not one table run"
        roll.append((ps[0], m, inv[(K1.SEL_ABS, K1.W_LIST + 2 * k + 1)]))
    wsum_pos = inv[(K1.SEL_ABS, FN_BASE + S_WSUM_REF)]
    assert sorted([r for _, _, r in roll] + [2, wsum_pos]) == vm.ints
    values = set(vm.floats) | set(vm.ints)
    flip_pos = max(i for i in range(3, TABLE_WORDS) if i not in values)    # a structure word W[2] covers
    for t in (src,):
        assert (sum(t[3:]) & M32) == t[2]
        for p, n, r in roll:
            assert (sum(t[p:p + n]) & M32) == t[r]
        assert (sum(t[r] for _, _, r in roll) & M32) == t[wsum_pos]
    return dict(runs=runs, roll=roll, wsum_pos=wsum_pos, flip_pos=flip_pos, builtin=list(src), hash=tpl_hash(src),
                rest=rest_table(R, inv))


def rest_table(R, inv):
    """What rest_fill (nam_afb.s) needs of the table's layout, from the generator: (the first layer's bias, the head ring's
    pattern, [(taps, how many, 1x1 or 0, pattern)] a layer), all table positions. Found by packing weights that are their own
    numbers, so each table word says which weight it is; a layout rest_fill does not know is refused here."""
    import a2_ref
    import nam_full_floor as K1
    from fn1_layout import FAR, NL
    C, first = R.CHANNELS, 1 << 16                   # (whole numbers a float32 holds exactly)
    t = R._table([float(first + i) for i in range(R.N_WEIGHTS)])
    at = {}
    for p in range(K1.ITEMS_OFF, TABLE_WORDS):
        at.setdefault(struct.unpack("<f", struct.pack("<I", t[p]))[0], p)
    n, layers, prev = C, [], None                    # n: the weight's number (after the C input weights)
    matrix = lambda f: [at[float(first + f(o, i))] for i in range(C) for o in range(C)]
    for l, K in enumerate(a2_ref.KERNEL):
        taps = [p for k in range(K) for p in matrix(lambda o, i: n + (o * C + i) * K + k)]
        assert taps == list(range(taps[0], taps[0] + K * C * C)), f"layer {l}'s taps"
        n += K * C * C + 2 * C                       # (the bias and the input's weights)
        one = 0
        if l < NL - 1:                               # (the last layer's 1x1 is not used)
            ones = matrix(lambda o, i: n + o * C + i)
            assert ones == list(range(ones[0], ones[0] + C * C)), f"layer {l}'s 1x1"
            one = ones[0]
        n += C * C + C
        layers.append([taps[0], K, one])
    bias = at[float(first + C + a2_ref.KERNEL[0] * C * C)]      # layer 0's (its history has no offset: as in the file)
    fills = []
    i = K1.ITEMS_OFF
    while i < TABLE_WORDS:                           # each fill's pattern: the 8 words of the item before it
        h, m = t[i], t[i + 1]
        if h & K1.F_FILL:
            fills.append(prev)
            i += 2
        else:
            prev = i + 2
            i += 2 + m
    order = [l for l in range(NL) if l not in FAR] + [None] + [l for l in range(NL) if l in FAR]
    assert len(fills) == len(order)
    where = dict(zip(order, fills))
    return bias, where[None], [(*row, where[l]) for l, row in enumerate(layers)]


def _variant(lite=False, host=False, debug=False):
    """(bin, symbol map, LITE, FULL, HDBG) of a variant: the Full alone, the lite one, the feed host, the host's debug twin."""
    assert not (debug and not host), "the debug twin is the feed host's"
    if host:
        return (BIN_HOST_DEBUG, SYMS_HOST_DEBUG, 1, 0, 1) if debug else (BIN_HOST, SYMS_HOST, 1, 0, 0)
    return (BIN_LITE, SYMS_LITE, 1, 1, 0) if lite else (BIN, SYMS, 0, 1, 0)


def preamble(lite=False, host=False, debug=False):
    """The `.equ` lines nam_afb.s is assembled with in front: its SDRAM addresses (nam_store.py owns SB) and the
    store's numbers LO..HI (nam_store's: WANT is SEL only inside them); LITE (1: the NAM_STORE_LITE variant) and the
    Lite feed's constants (the pool, DSP 0's record, the store's staging, session kind and name cache); FULL (0: the
    feed host, which has LITE 1), HDBG (1: the host's debug twin) and KEY (the host's 0x11 key)."""
    _, _, lite, full, hdbg = _variant(lite, host, debug)
    eq = (("SB", SB), ("CAPBUF", CAPBUF), ("TPLBUF", TPLBUF), ("MRGBUF", MRGBUF), ("LO", NS.LO), ("HI", NS.HI),
          ("FULL", full), ("HDBG", hdbg), ("KEY", KEY),
          ("LITE", int(bool(lite))), ("POOL_CAP", POOL_CAP), ("POOL_DATA", POOL_DATA), ("SLOT_W", SLOT_WORDS),
          ("LITE_PLEN", NS.LITE_PLEN), ("LITE_NW", NS.LITE_NW), ("RC0", RC_DSP0), ("LBUF", LBUF),
          ("STAGING", NS.STAGING), ("SESS_KIND", NS.REGION["SESS"][0] + NS.SESS["S_KIND"]), ("TITLE", NS.TITLE),
          ("T_SHIFT", NS.TITLE_ENTRY.bit_length() - 1), ("T_TAG", NS.TITLE_TAG), ("T_VER", NS.TITLE_VER), ("IR_MUTEX_A", NS.IR_MUTEX_A),
          ("KIND_LITE", NS.KIND_LITE), ("KIND_PEDAL", NS.KIND_PEDAL), ("VT", VT), ("WATCH_REC", WATCH_REC))
    return "".join(f".equ {k}, {v:#x}" + "\n" for k, v in eq)


def sb_check(src=None):
    """nam_afb.s's `.equ SB_*` offsets (kept by hand) against nam_store.SB_OFF (SB_EQU): every one equal, none missing."""
    import re
    text = open(src or SRC, encoding="utf-8").read()
    got = {k: int(v, 0) for k, v in re.findall(r"^\.equ (SB_[A-Z0-9_]+), (0x[0-9A-Fa-f]+)", text, re.M)
           if k != "SB_MAGIC_V"}
    assert got == {k: NS.SB_OFF[v] for k, v in SB_EQU.items()}, \
        f"nam_afb.s's state-block offsets differ from nam_store.SB_OFF: {got}"


def assemble(*, check=False, update_symbols=False, lite=False, source_text=None, host=False, debug=False):
    """Assemble in temporary files; validate the symbol layout before publishing (as unbound_info.assemble). lite: the
    NAM_STORE_LITE variant (its own bin and map); host: the feed host (FULL 0), debug: its twin. source_text: the .s
    text to use instead of the file (mutants): then nothing is written or compared; returns (code, symbols). A symbol
    the variant uses and does not define (code left out by a switch) or a relocation stops it."""
    sb_check()
    pbin, psyms = _variant(lite, host, debug)[:2]
    with tempfile.TemporaryDirectory() as d:
        source, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
        text = source_text.encode("ascii") if source_text is not None else open(SRC, "rb").read()
        with open(source, "wb") as g:
            g.write(preamble(lite, host, debug).encode("ascii") + text)
        zig = [sys.executable, "-m", "ziglang"]
        import zig_env
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", source, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        with open(obj, "rb") as f:
            b = f.read()
        with open(binary, "rb") as f:
            code = f.read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, shstr = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms, undef = {}, []
    rel = [s for s in secs if b[secs[shstr][4] + s[0]:].split(b"\0")[0] in (b".rel.text", b".rela.text") and s[5]]
    assert not rel, "nam_afb.s: relocations in .text (a reference the assembler could not resolve)"
    for s in secs:
        if s[1] == 2:                                   # SHT_SYMTAB
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, _, _, _, shndx = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                if name and shndx == 0:
                    undef.append(name)
                if name.startswith(("afb_", "st_", "t_", "m_", "fd_")) or name in (
                        "cap_check", "entries_ok", "lost", "go_off", "fail_cycle", "want", "core_enter",
                        "core_leave", "adopted", "engine_ours", "copy_tpl", "scatter", "verify_merge", "rc_unlock", "rest_fill",
                        "eng_watch", "ent_last", "ent_mark", "ent_watch", "abandon", "restore", "idle_call", "model_poll"):
                    syms[name] = val
    assert not undef, f"nam_afb.s uses symbols this variant does not define: {sorted(undef)}"
    syms = dict(sorted(syms.items()))
    if source_text is not None:
        return code, syms
    expected = json.load(open(psyms)) if os.path.isfile(psyms) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled AFB symbols differ from the committed map; review before --update-symbols.")
    if check:
        with open(pbin, "rb") as f:
            if f.read() != code:
                raise ValueError("Assembled AFB bytes differ from the committed binary.")
    else:
        with open(pbin, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(psyms, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load(lite=False, host=False, debug=False):
    """The committed (code, symbols); lite: the NAM_STORE_LITE variant's; host: the feed host's (debug: its twin's)."""
    pbin, psyms = _variant(lite, host, debug)[:2]
    return open(pbin, "rb").read(), json.load(open(psyms))


# the build's words, in afb_cfg order (nam_afb.s C_*)
CFG = ("scan0", "cens1", "getm", "setm", "map", "hold", "shadow", "tpl_sector", "tpl_off", "tpl_nsec", "tpl_hash",
       "nruns", "nroll", "wsum_pos", "flip_pos", "key", "selm", "unlock", "last")


def check_template(template, tab=None):
    """The image's built-in table (Entry 5's words at the template sector, as the build reads them from its own
    image) against the generator's layout: magic, count, W[2], the rolling runs, and the same layout id, so the run
    tables built from the generator's value map apply to it. -> its hash (the TCHK constant)."""
    tab = tab or tables()
    R = _raw_module()
    t = list(template)
    assert len(t) == TABLE_WORDS and t[0] == MAGIC and t[1] == TABLE_COUNT, "not the Full table"
    assert (sum(t[3:]) & M32) == t[2], "the template's W[2]"
    for p, n, r in tab["roll"]:
        assert (sum(t[p:p + n]) & M32) == t[r], "the template's rolling runs"
    assert R.layout_id(t) == R.layout_id(tab["builtin"]) and t[R.SUM_WORD] == tab["builtin"][R.SUM_WORD], \
        "the template's layout differs from the generator's"
    return tpl_hash(t)


def config(lock, tpl_sector=TPL_SECTOR, tpl_off=TPL_OFF, tab=None, template=None, selm=0):
    """The build's words. lock: the lock module's addresses (fullnam_lock.apply_e0's info with NAM_AFB=1: scan0,
    cens1, getm, setm, map, hold, unlock, last) and FN4's SHADOW (info "shadow"). selm: C_SELM (1 the release, 0 the debug twin)."""
    assert selm in (0, 1), selm
    tab = tab or tables()
    nsec = -(-(tpl_off + 4 * TABLE_WORDS) // 512)
    assert tpl_off % 4 == 0 and 0 <= tpl_off < 512 and nsec * 512 <= MRGBUF - TPLBUF, (tpl_off, nsec)
    for k in ("scan0", "cens1", "getm", "setm", "map"):
        assert lock[k] % 2 == 0, k
    assert all(lock[k] % 4 == 0 for k in ("hold", "shadow", "unlock", "last"))
    return dict(scan0=lock["scan0"] | 1, cens1=lock["cens1"] | 1, getm=lock["getm"] | 1, setm=lock["setm"] | 1,
                map=lock["map"] | 1, hold=lock["hold"], shadow=lock["shadow"], tpl_sector=tpl_sector,
                tpl_off=tpl_off, tpl_nsec=nsec,
                tpl_hash=tab["hash"] if template is None else check_template(template, tab),
                nruns=len(tab["runs"]), nroll=len(tab["roll"]),
                wsum_pos=tab["wsum_pos"], flip_pos=tab["flip_pos"], key=KEY, selm=selm,
                unlock=lock["unlock"], last=lock["last"])


def build(lock, tpl_sector=TPL_SECTOR, tpl_off=TPL_OFF, tab=None, template=None, selm=0, lite=False, code=None):
    """The module's bytes (any word-aligned address in writable RAM): the code, the build's words, the tables.
    template: the 13,495 words the image holds at the template sector (A5 passes its own Entry 5's table, I4); the
    hash is computed from them (check_template). None: the generator's built-in table (tests). selm: C_SELM (1: the
    release profile's Model = slot; 0: the debug twin's). lite: the NAM_STORE_LITE variant. code: (code, symbols) to
    use instead of the committed bin (mutants)."""
    sb_check()
    code, syms = code or load(lite)
    assert len(code) == syms["afb_tables"], "the tables must follow the code"
    tab = tab or tables()
    cfg = config(lock, tpl_sector, tpl_off, tab, template, selm)
    out = bytearray(code)
    struct.pack_into("<%dI" % len(CFG), out, syms["afb_cfg"], *(cfg[k] for k in CFG))
    assert syms["afb_cfg"] + 4 * len(CFG) == syms["afb_tables"]
    for p, n in tab["runs"]:
        out += struct.pack("<I", p | n << 16)
    for p, n, r in tab["roll"]:
        out += struct.pack("<II", p | n << 16, r)
    bias, head, layers = tab["rest"]
    out += struct.pack("<2H", bias, head) + b"".join(struct.pack("<4H", *row) for row in layers)
    assert len(out) % 4 == 0
    return bytes(out)


def entries(base, lite=False):
    """The integration's addresses for a module at base: init / tick (Thumb) and the module's own words."""
    syms = load(lite)[1]
    return dict(init=(base + syms["afb_init"]) | 1, tick=(base + syms["afb_tick"]) | 1, data=base + syms["afb_data"],
                cfg=base + syms["afb_cfg"], tables=base + syms["afb_tables"])


def build_host(nc_init, debug=False, code=None):
    """The feed host's bytes (any word-aligned address in writable RAM): the code with its one build word afb_ncinit =
    nc_init (the store's boot init, Thumb: | 1), which afb_boot calls. debug: the twin. code: (code, symbols) to use
    instead of the committed bin (mutants). No table, no lock word: nothing of the generator is loaded."""
    sb_check()
    code, syms = code or load(host=True, debug=debug)
    assert nc_init & 1, "nc_init is a Thumb entry (| 1)"
    assert syms["afb_data"] == syms["afb_ncinit"] + 4 and len(code) == syms["afb_end"] == syms["afb_data"] + HOST_D_SIZE
    assert not any(code[syms["afb_ncinit"]:]), "the host's words are not zero in the bin"
    out = bytearray(code)
    struct.pack_into("<I", out, syms["afb_ncinit"], nc_init)
    return bytes(out)


def entries_host(base, debug=False):
    """The integration's addresses for a feed host at base: boot (the boot hook's target, boot_tramp's), init, tick
    (Thumb) and the module's own words, its end."""
    code, syms = load(host=True, debug=debug)
    assert base % 4 == 0
    return dict(boot=(base + syms["afb_boot"]) | 1, init=(base + syms["afb_init"]) | 1,
                tick=(base + syms["afb_tick"]) | 1, data=base + syms["afb_data"], end=base + len(code))


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        for v in VARIANTS:
            code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv, **v)
            name = "host debug twin: " if v.get("debug") else "host: " if v.get("host") else "lite: " if v.get("lite") else ""
            tail = f"boot {syms['afb_boot']:#x}, ncinit {syms['afb_ncinit']:#x}" if v.get("host") else \
                f"cfg {syms['afb_cfg']:#x}, tables {syms['afb_tables']:#x}"
            print(f"{name}{len(code)} bytes; init {syms['afb_init']:#x}, tick {syms['afb_tick']:#x}, "
                  f"data {syms['afb_data']:#x}, {tail}")
    else:
        print(__doc__)
