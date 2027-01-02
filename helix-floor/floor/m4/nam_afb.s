@ nam_afb.s: AFB, the FN6c capture push into DSP 1's cache reserve (env NAM_AFB=1, nam_afb.py).
@
@ A UI tick listener (class 3, the UI scan task, about every 10 ms) runs one bounded stage per tick:
@   BOOT   nothing until the app-started byte is set;
@   CAP    DSP 1's resource-cache capacity word capped from 0x400000 to 0x3FCB00 (only when it reads exactly
@          0x400000 and every entry ends at or below 0x3FCB00), so the reserve 0x3FCB00 .. +0x3500 words stays ours;
@          the word is re-checked every tick: a cache reset (the word rewritten) re-caps and re-pushes; the cap under
@          the record's mutex (try-lock); after it, every entry stock adds is checked (one above 0x3FCB00: AFB off);
@   TPL    the built-in Full table read from the eMMC (raw sectors, card mutex by try-lock), a chunk a tick;
@   TCHK   magic FNM1, count 13,492, W[2] = sum of W[3..], the build's hash: else AFB off (fail closed);
@   IDLE   first the store's idle work, store_idle(0) through SB_FN_IDLE (its read-only mount with no host, its arm
@          time limit): 1 = it read the card this tick (or its boot mount is still pending): nothing else this tick;
@          then (C_SELM, the release) the Model poll: every MODEL_POLL IDLE ticks path 1's Full Model is read under the
@          core mutex (try-lock) and SEL := the Model if LO..HI, else 0 (no Full, the core busy, a refused read: SEL
@          kept, the poll stays due); a poll tick does nothing else. Then WANT (SEL / SEL_STAGED from the store's state
@          block) and GEN against the WANT and GEN last served, or FLIP_REQ; a push starts only when DSP 1 holds
@          exactly our engine (the lock's H3 predicate). A flipped table stays (HAVE = its source) until GEN moves: the
@          host's next SELECT brings the good push. Every IDLE tick that starts no cycle ends with store_idle(1);
@   READ   store_read_capture (FN_READ) into the capture buffer; -64 busy: again next tick; any other refusal: the
@          built-in table;
@   MERGE  the template copied to the merge buffer, the capture's raw values scattered by the run table, then
@          W[2] = sum, the 30 rolling-checksum runs and S_WSUM_REF checked (a mismatch: the built-in table);
@          then rest_fill: the capture's history starts at what it holds in silence, not at zeros (no pop);
@          FLIP_REQ flips one structure word in the merge buffer only;
@   PUSH   under the core mutex (try-lock, as the stock sweep's uploads run under dsp_model_lock): msg 0x11
@          {key, 0x3FCB00, 13495} with a RAM stream, corked and uncorked as stock dspResCache_upload does
@          (0x1001068c(ctx, 1 / 0)), token -2. The engine plays on meanwhile: it reads the table only in its INIT,
@          and INIT sums the whole table before it writes anything (a half-sent one is refused, silent until a gap);
@   HOLD   the lock's HOLD word set, then the engine to Model 3 (the lock's SETM) under the core mutex (try-lock):
@          the silence of a change starts here;
@   MAP    from the next tick, STANDBY_US after HOLD at the earliest (the engine must miss a block to start again):
@          the engine still ours and on 3: HOLD cleared, the engine to map(path 1's Model) read now. The engine off 3
@          (a preset load's new engine): standby again and one more tick (at most 3 times). Engine gone: done.
@   OFF    nothing of AFB's own; store_idle(1) every tick (the store's idle work does not depend on AFB).
@ Failures (push error, setParam error, too many re-bounces, HOLD set past HOLD_MAX ticks): HAVE := 0, HOLD := 0,
@ retried; the 4th failure in a row: AFB off. A cycle given up from HOLD on: the engine restored to map(path 1's Model).
@ Every lock of the core, the card, the cache and the store is taken with the try-lock: the tick never waits on one. The
@ engine watch's post takes the event queue's own mutex, held only for a list step (never while an event is handled).
@ The engine watch (eng_watch; nam_afb.AFB_DOC) runs first in every IDLE tick and never ends it.
@ NAM_STORE_LITE (`.if LITE`, nam_afb.preamble(lite)): the Lite feed (fd_*; nam_afb.FEED_DOC). DSP 1's cap is POOL_CAP
@ (CAP1: the cap value and every entry bound; the Full's push stays at CAP_OURS, above the pool), DSP 0's is the feed's
@ (fd_cap0, every tick after DSP 1's check); the FEED stage runs at IDLE's exits that start no Full cycle, after
@ store_idle(1) when it did not read the card. Without the switch every LITE block is out: The Full store's bytes.
@ The feed host (`FULL 0`, with LITE 1: nam_afb.preamble(lite, full), nam_afb.HOST_DOC; m4/nam_afb_host.bin): a store
@ build without NAM Full. Every `.if FULL` block is out (the stages, cap_check, the lock's words, the run tables); the
@ module is the feed, its helpers and three entries: afb_boot (the boot hook's target: nc_init through the build's word
@ afb_ncinit, then afb_init, then the boot site's displaced instructions), afb_init (the listener) and afb_tick: AFB's
@ OFF path for both DSPs. After APP_STARTED: fd_cap(0), fd_cap(1) (each DSP's capacity word 0x400000 -> POOL_CAP, or
@ that DSP's feed off, reasons 1..4), fd_clear, store_idle(1), fd_feed; one card read or one 0x11 a tick. With FULL 1
@ every such block is in: the two variants above, byte for byte. HDBG (the host's debug twin, m4/nam_afb_host_debug.bin):
@ LCNT's bits 0..15 count the sends, its byte 2 + d the flag-on sends to DSP d (INFO 37; mod 256: 256 sends read 0).
.syntax unified
.thumb
.fpu fpv4-sp-d16

@ ---- firmware 3.80.0 (nam_afb.STOCK checks the bytes)
.equ APP_STARTED, 0x28185321        @ byte: set after the boot preset load (0x2809300c reads it)
.equ CORE_PTR, 0x284e5758           @ -> HelixCore; its recursive mutex at +8 (dsp_model_lock), state byte at +0x10
.equ BUSY, 0x2818a325               @ the app's busy byte
.equ SPILL, 0x2818f624              @ Preset Spillover (byte)
.equ TRYLOCK, 0x28156c91            @ (mutex) -> 0 taken, -1 busy (veneer of 0x10089258)
.equ MUNLOCK, 0x281569f9            @ (mutex) (veneer of 0x10089168 -> 0x1008929c)
.equ CARD_MUTEX, 0x10080000         @ the card driver's mutex (emmc_read_blocks takes it at 0x1000509c)
.equ EMMC_READ, 0x1000504d          @ (buffer, sector, count) -> < 0 on error
.equ RC_DSP1, 0x28166654                @ DSP 1's resource-cache record: +0 ctx, +4 capacity, +8 room, +0xc entries
                                    @ {key, key, offset, size}, +0x500c count, +0x5010 valid byte, +0x5014 its
                                    @ mutex (dspResCache_lookup 0x10011428 takes it and returns with it held on a
                                    @ hit or a miss; the callers 0x1000cb..., 0x1000d8... upload under it and
                                    @ release with dspResCache_release 0x100114d8; dspResCache_evict takes it too)
.equ RC_MUTEX, 0x5014
.equ DSP_HOLD, 0x1001068d           @ (ctx, on): stock dspResCache_upload's cork / uncork (0x10011562 / 0x10011582)
.equ MSG11, 0x1000e5a5              @ (client = ctx + 0x10, header {key, offset, size}, stream, bytes, [sp] token)
.equ USEC, 0x10009bcd               @ () -> microseconds
.equ UI_ADD, 0x2808c1e5             @ ui_addListenerNamed(listener, name)
.equ CORE_POST, 0x2808f709          @ (record 0xa8 B) -> post(1, record, 0xa8): copied into the app's event queue
.equ PRESET_OBJ, 0x28114a1d         @ () -> the current preset (the DSP meter's and the block icons' call)
.equ BLOCK_DESC, 0x28148ccd         @ (preset, block id, desc 0x34 B) -> < 0 none; preset id = desc +1 (24 bits) | +4 << 24
@ The version tables (VT, nam_afb.VT; #76 part 3, the per-DSP rule): byte n - 1 of VMASK the number's version places
@ (bit k: place k), of PMIR0 / PMIR1 the source DSP d's pool holds for it (0 nothing, 1 file n, 1 + k place k); VSCAN
@ the numbers whose VMASK is due (bit i: number i + 1); TYPES byte d the NAM block types on DSP d's path (bit 0 A2 Lite
@ 380, 1 Lite 16 516, 2 Lite 14 572, 3 Pedal 768; bit 31: read); LSRC the step's source (byte 0) and DSPs (byte 1).
.equ V_MASK, 0x000
.equ V_PMIR0, 0x080
.equ V_SCAN, 0x180
.equ V_TYPES, 0x190
.equ V_LSRC, 0x194
.equ V_TPOLL, 0x198
.equ V_SIZE, 0x19C
.equ TPOLL, 10                      @ feed ticks from one block-type read to the next (about 100 ms)

@ ---- the shared SDRAM state block
.equ SB_MAGIC, 0x00
.equ SB_SEL, 0x0C
.equ SB_SELST, 0x10
.equ SB_STLEN, 0x14
.equ SB_FLIP, 0x18
.equ SB_MOUNT, 0x20                 @ the store's mount word (volume 0): 0 none
.equ SB_FNREAD, 0x24
.equ SB_FNIDLE, 0x50                @ store_idle | 1 (nam_store.SB_OFF["FN_IDLE"], asserted by nam_afb.py)
.equ SB_STATE, 0x28
.equ SB_REASON, 0x2C
.equ SB_CAP, 0x30
.equ SB_TOK, 0x34
.equ SB_HAVE, 0x38
.equ SB_PUS, 0x3C
.equ SB_PUSHES, 0x40
.equ SB_PFAILS, 0x44
.equ SB_GEN, 0x4C                   @ the store's generation: bumped by SELECT, SELECT_STAGED, PUSH_FLIPPED, a
                                    @ COMMIT / REPLACE / DELETE touching SEL
.equ SB_MAGIC_V, 0x43364E46         @ "FN6C" (the store's init writes it)
@ the Lite feed's words (NAM_STORE_LITE; nam_store.SB_OFF documents them)
.equ SB_TREADY, 0x5C
.equ SB_FNLITE, 0x78                @ store_read_lite | 1
.equ SB_LMIR0, 0x80
.equ SB_LMIR1, 0x90
.equ SB_LDIRTY, 0xA0
.equ SB_LSTEP, 0xB0
.equ SB_LREQ, 0xB4
.equ SB_LRES, 0xB8
.equ SB_LCNT, 0xBC
.equ SB_LSTALE0, 0xC0
.equ SB_LSTALE1, 0xD0
.equ SB_LFAIL, 0xE0
.equ SB_LDSP, 0xE4
.equ SB_FNVREAD, 0xE8               @ store_read_version | 1 (#76 part 3: the version slots)
.equ SB_WATCH, 0xEC                 @ the engine watch's counts: halfword posts, byte + 2 engines placed, + 3 given up

.equ CAP_FULL, 0x400000
.equ CAP_OURS, 0x3FCB00
.equ TBL_WORDS, 13495
.equ TBL_BYTES, 53980
.equ TBL_COUNT, 13492
.equ RAW_BYTES, 48428
.equ FNM1, 0x464E4D31
.equ MAX_ENTRIES, 1280              @ the record's slots ((0x500c - 0xc) / 16)
.equ TPL_CHUNK, 16                  @ sectors read a tick
.equ PROBE_WAIT, 50                 @ ticks between engine probes once a probe found the engine not ours
.equ MAX_TRIES, 4                   @ failures in a row before AFB off (the first try and 3 retries)
.equ MAX_BOUNCE, 3
.equ HOLD_MAX, 300                  @ ticks (about 3 s) HOLD may stay set before the cycle is given up: a normal
                                    @ cycle holds it 3 ticks (9 with 3 re-bounces); a preset load holding the core
                                    @ or the cache lasts well under that [inferred]
.equ REST_TICKS, 300                @ ticks to try the engine's restore (map(path 1's Model)) after a cycle is given up
.equ WATCH_CODE, 0x4E46             @ the engine watch's notice (fullnam_lock.CODE_HEAL)
.equ WATCH_TICKS, 30                @ the engine watch: ticks in a row without the engine before a post,
.equ WATCH_GAP, 100                 @ from one post to the next (about 1 s),
.equ WATCH_POSTS, 5                 @ and the posts of one case
.equ MODEL_POLL, 5                  @ C_SELM: IDLE ticks from one Model poll to the next (about 50 ms)
.if LITE
.equ CAP1, POOL_CAP                 @ DSP 1's cap with the Lite feed (the pool below the Full's reserve)
.else
.equ CAP1, CAP_OURS                 @ DSP 1's cap
.endif

@ stages (D_ST)
.equ ST_BOOT, 0
.equ ST_CAP, 1
.equ ST_TPL, 2
.equ ST_TCHK, 3
.equ ST_IDLE, 4
.equ ST_READ, 5
.equ ST_MERGE, 6
.equ ST_PUSH, 7
.equ ST_HOLD, 8
.equ ST_WAIT, 9                     @ (no stage: HOLD goes on to MAP)
.equ STANDBY_US, 3000                @ the standby lasts this long at least: the engine must miss a block to start again
.equ ST_MAP, 10
.equ ST_WAIT2, 11
.equ ST_OFF, 12

@ AFB_REASON
.equ R_CAP_VALUE, 1
.equ R_CAP_ENTRY, 2
.equ R_TPL_READ, 3
.equ R_TPL_MAGIC, 4
.equ R_TPL_COUNT, 5
.equ R_TPL_SUM, 6
.equ R_TPL_HASH, 7
.equ R_PUSH, 8
.equ R_HOLD, 9                      @ HOLD past HOLD_MAX ticks: the cycle given up (a failure; the 4th: reason 8)
.equ R_CAP_LATE, 10                 @ after the cap, a stock entry ends above 0x3FCB00: AFB off, no further push
.equ R_STORE, 0x100                 @ + the store's code negated (0x13c = -60 empty, ...): the built-in was pushed
.equ R_LEN, 0x201                   @ a capture of the wrong length
.equ R_W2, 0x202                    @ W[2] != sum(W[3..]) after the merge
.equ R_ROLL, 0x203                  @ a rolling-checksum run's sum != its reference
.equ R_WSUM, 0x204                  @ the references' sum != S_WSUM_REF
.equ R_NO_READER, 0x300             @ no store_read_capture
.equ R_NO_STAGED, 0x301             @ SEL_STAGED with nothing staged

@ WANT / HAVE: 0 = the image's built-in table (the template TPL reads: the blank table in the release and the debug twin,
@ the A2 capture's in the overlay's check build), LO..HI (1..128) = that store number, 0xFF = the staging. HAVE (SB_HAVE,
@ and D_SRC, what the merge buffer holds) codes the built-in table as BLANK, so 0 stays "nothing pushed".
.equ BLANK, 0x100

@ the module's own words (afb_data; r11 in the tick)
.if FULL
.equ D_ST, 0x00
.equ D_TPOS, 0x04
.equ D_TRIES, 0x08
.equ D_DONE, 0x0C                   @ the WANT last served (-1: none, push)
.equ D_PWANT, 0x10                  @ the WANT of the cycle in progress
.equ D_SRC, 0x14                    @ what the merge buffer holds (HAVE's code)
.equ D_FLIP, 0x18
.equ D_BOUNCE, 0x1C
.equ D_WAITK, 0x20
.equ D_HOLDUS, 0x24                @ the time at HOLD (USEC)
.equ D_CAPPED, 0x28
.equ D_RDTRY, 0x2C
.equ D_CORE, 0x30
.equ D_STREAM, 0x34                 @ {vtable, source, bytes left}
.equ D_VTAB, 0x40                   @ {afb_sread | 1}
.equ D_HDR, 0x44                    @ {key, offset, size}
.equ D_LSN, 0x50                    @ the listener (0x1c bytes)
.equ D_PGEN, 0x6C                   @ GEN when the cycle in progress started
.equ D_DGEN, 0x70                   @ GEN the last served cycle was pushed under (with D_DONE)
.equ D_NENT, 0x74                   @ the cache record's entry count when last checked (after the cap)
.equ D_NLAST, 0x78                  @ its last entry's end (offset + size) then
.equ D_HOLDT, 0x7C                  @ ticks since HOLD := 1
.equ D_REST, 0x80                   @ > 0: the engine's restore pending (attempts left)
.equ D_POLL, 0x84                   @ C_SELM: IDLE ticks until the next Model poll (0: due)
.if LITE
.equ D_N0ENT, 0x88                  @ DSP 0's entry count when last checked (as D_NENT)
.equ D_N0LAST, 0x8C                 @ its last entry's end then
.equ D_BUFV, 0x90                   @ 1: CAPBUF holds the feed step's payload in DSP order (0 at a step's start and
                                    @ when a Full cycle starts: its READ writes CAPBUF)
.equ D_FTRY, 0x94                   @ byte d: sends to DSP d failed in a row
.equ D_CAPV, 0x98                   @ DSP 1's cap as written (0: none yet): POOL_CAP, or 0x3FCB00 with DSP 1's feed off
.equ D_DROPP, 0x9C                  @ the off pass: halfword d its progress (fd_drop), byte 4 + d its failed sends in a row
.equ D_C0CAP, 0xA4                  @ DSP 0's capacity word as last seen (fd_cap0): a change while off is a reset
.equ D_C1CAP, 0xA8                  @ DSP 1's capacity word as last seen in OFF (t_off; set at go_off): a change is a reset
.equ D_WTICK, 0xAC
.else
.equ D_WTICK, 0x88                  @ the engine watch: ticks in a row without the engine
.endif
.equ D_WPOS, D_WTICK + 0x04         @ the Full's position in this case (0: none)
.equ D_WPOSTS, D_WTICK + 0x08       @ this case's posts (WATCH_POSTS + 1: given up)
.equ D_WGAP, D_WTICK + 0x0C         @ ticks until the next post may go
.equ D_SIZE, D_WTICK + 0x10
.else
@ the feed host's words (FULL 0): no stage, no cycle; DSP 1's cap words follow DSP 0's (fd_cap: + 4 d)
.equ D_CORE, 0x00
.equ D_STREAM, 0x04                 @ {vtable, source, bytes left}
.equ D_VTAB, 0x10                   @ {the stream's read | 1}
.equ D_HDR, 0x14                    @ {key, offset, size}
.equ D_LSN, 0x20                    @ the listener (0x1c bytes)
.equ D_N0ENT, 0x3C                  @ DSP d's entry count when last checked, at + 4 d
.equ D_N0LAST, 0x44                 @ its last entry's end then, at + 4 d
.equ D_C0CAP, 0x4C                  @ DSP d's capacity word as last seen, at + 4 d
.equ D_FTRY, 0x54                   @ byte d: sends to DSP d failed in a row
.equ D_DROPP, 0x58                  @ the off pass: halfword d its progress, byte 4 + d its failed sends in a row
.equ D_SIZE, 0x60
.endif
@ the build's words (afb_cfg = afb_data + D_SIZE)
.equ C_SCAN0, D_SIZE + 0x00         @ the lock's SCAN0 | 1
.equ C_CENS1, D_SIZE + 0x04         @ CENS1 | 1
.equ C_GETM, D_SIZE + 0x08          @ GETM | 1
.equ C_SETM, D_SIZE + 0x0C          @ SETM | 1
.equ C_MAP, D_SIZE + 0x10           @ MAP | 1
.equ C_HOLD, D_SIZE + 0x14          @ the lock's HOLD word (address)
.equ C_SHADOW, D_SIZE + 0x18        @ FN4's SHADOW word (address)
.equ C_TPLSEC, D_SIZE + 0x1C        @ the template's first sector
.equ C_TPLOFF, D_SIZE + 0x20        @ the table's byte offset in it
.equ C_TPLNSEC, D_SIZE + 0x24       @ sectors to read
.equ C_TPLHASH, D_SIZE + 0x28
.equ C_NRUNS, D_SIZE + 0x2C         @ merge runs {pos | len << 16} at afb_tables
.equ C_NROLL, D_SIZE + 0x30         @ rolling runs {pos | len << 16, reference position} after them
.equ C_WSUMPOS, D_SIZE + 0x34
.equ C_FLIPPOS, D_SIZE + 0x38
.equ C_KEY, D_SIZE + 0x3C
.equ C_SELM, D_SIZE + 0x40          @ 1: SEL := path 1's Model (the release's Model = slot); 0: SEL is the store's
.equ C_UNLOCK, D_SIZE + 0x44        @ the lock's UNLOCK word (address)
.equ C_LAST, D_SIZE + 0x48          @ the lock's LAST word (address)
.equ C_TABLES, D_SIZE + 0x4C

.if LITE
@ ---------------------------------------------------------------------------------------------------- the Lite feed
@ (NAM_STORE_LITE; nam_afb.FEED_DOC). First in the module, so every adr.w (+-4 KB) reaches afb_data. DSP d's state (fd_dspst): bits 0..1 its cap (0 waiting, 1 capped, 2 off), bit 2 its
@ flag table cleared; 5 = ready (the feed sends to it), 1 = its CLEAR is due. DSP 0's cap is the feed's (LDSP), DSP 1's
@ AFB's (D_CAPPED, cap_check: CAP1 = POOL_CAP). Sets of 128 bits (LMIR, LSTALE) a DSP at +16 d, bit i = number LO + i.

fd_on:                              @ -> r0 = 1: the store's state block (MAGIC FN6C) with store_read_lite (SB_FN_LITE)
    ldr r0, [r10, #SB_MAGIC]
    ldr r1, =SB_MAGIC_V
    cmp r0, r1
    bne 1f
    ldr r0, [r10, #SB_FNLITE]
    cmp r0, #0
    it ne
    movne r0, #1
    bx lr
1:  movs r0, #0
    bx lr

fd_dspst:                           @ r0 = d -> r0 = DSP d's state (5 ready, 1 its CLEAR due; capped with its record not
    mov r12, r0                     @ usable (fd_rec): bit 0 cleared, so a DSP that takes no send stalls nothing)
    ldr r1, [r10, #SB_LDSP]
.if FULL
    cbnz r0, 1f
    and r0, r1, #7
    b 2f
1:  ubfx r0, r1, #8, #3
    tst r0, #3
    bne 3f                          @ DSP 1's feed off
    ldr r1, [r11, #D_CAPPED]
    cmp r1, #1
    it eq
    orreq r0, r0, #1
.else
    lsls r0, r0, #3                 @ the host: DSP 1's cap is the feed's as DSP 0's (LDSP byte d)
    lsrs r1, r0
    and r0, r1, #7
.endif
2:  and r1, r0, #3
    cmp r1, #1
    bne 3f
    push {r0, lr}
    mov r0, r12
    bl fd_rec
    mov r1, r0
    pop {r0, lr}
    cmp r1, #0
    it eq
    biceq r0, r0, #1
3:  bx lr

fd_rec:                             @ r0 = d -> r0 = DSP d's record when usable (valid byte set, a ctx), else 0
    cmp r0, #0
    ite eq
    ldreq r0, =RC0
    ldrne r0, =RC_DSP1
    add r1, r0, #0x5000
    ldrb r1, [r1, #0x10]
    cbz r1, 1f
    ldr r1, [r0]
    cbz r1, 1f
    bx lr
1:  movs r0, #0
    bx lr

fd_isoff:                           @ r0 = d -> r0 = LDSP byte d (Z clear with bits 0..1 = 2: off) ; flags: cmp done
    lsls r0, r0, #3
    ldr r1, [r10, #SB_LDSP]
    lsr.w r0, r1, r0
    and r1, r0, #3
    cmp r1, #2
    bx lr

fd_ldsp:                            @ (r0 d, r1 bits cleared, r2 bits set; DSP 0's layout, DSP 1's 8 bits up) in LDSP
    lsls r0, r0, #3
    lsls r1, r1, r0
    lsls r2, r2, r0
    ldr r3, [r10, #SB_LDSP]
    bics r3, r1
    orrs r3, r2
    str r3, [r10, #SB_LDSP]
    bx lr

fd_bit:                             @ (r0 a set's state block offset, r1 n) -> r2 its word's address, r3 n's bit
    subs r1, #1
    add r2, r10, r0
    lsrs r0, r1, #5
    add r2, r2, r0, lsl #2
    and r1, r1, #31
    movs r3, #1
    lsls r3, r1
    bx lr

fd_rev:                             @ (r0 src, r1 dst): dst[j] = src[LITE_NW - 1 - j]: the payload into DSP order
    add r0, r0, #LITE_PLEN
    mov.w r2, #LITE_NW
1:  ldr r3, [r0, #-4]!
    str r3, [r1], #4
    subs r2, #1
    bne 1b
    bx lr

fd_res:                             @ (r0 d, r1 result 1..3): LRES byte d's result (bits 2..3)
    lsls r0, r0, #3
    lsls r1, r1, #2
    lsls r1, r1, r0
    movs r2, #0xC
    lsls r2, r2, r0
    ldr r3, [r10, #SB_LRES]
    bics r3, r2
    orrs r3, r1
    str r3, [r10, #SB_LRES]
    bx lr

fd_rpush:                           @ (r0 d): LRES byte d's pushes (bits 4..7, at most 15) + 1
    lsls r0, r0, #3
    adds r0, #4
    ldr r3, [r10, #SB_LRES]
    lsr.w r1, r3, r0
    and r1, r1, #15
    cmp r1, #15
    beq 1f
    movs r1, #1
    lsl.w r1, r1, r0
    add r3, r1
    str r3, [r10, #SB_LRES]
1:  bx lr

fd_asked:                           @ (r0 d) -> r0 = 1 when the POOL request's mask names DSP d
    ldr r1, [r10, #SB_LREQ]
    adds r0, #8
    lsr.w r0, r1, r0
    and r0, r0, #1
    bx lr

@ fd_msg(r0 d, r1 offset, r2 words, r3 the source buffer, or the fill word when < 0x100) -> r0: 0 sent (the send >= 0;
@ LCNT + 1), 1 nothing sent (the record not valid, no ctx, the core busy: next tick), -1 the send failed (LFAIL + 1; the
@ 4th in a row to DSP d: d's feed off). Under the core mutex (try-lock), corked and uncorked as AFB's push, token -2.
fd_msg:
    push {r4-r10, lr}
    mov r9, r0
    mov r6, r1
    mov r7, r2
    mov r8, r3
    ldr r4, =RC0
    cmp r9, #0
    beq 1f
    ldr r4, =RC_DSP1
1:  add r0, r4, #0x5000
    ldrb r0, [r0, #0x10]
    cmp r0, #0
    beq 8f                          @ the cache is not up
    ldr r5, [r4]                    @ DSP d's context
    cmp r5, #0
    beq 8f
    bl core_enter
    cmp r0, #0
    bne 8f
    adr.w r0, fd_sread
    cmp r8, #0x100
    bhs 2f
    adr.w r0, afb_fread
2:  orr r0, r0, #1
    str r0, [r11, #D_VTAB]
    add r0, r11, #D_VTAB
    str r0, [r11, #D_STREAM]
    str r8, [r11, #D_STREAM + 4]
    lsls r0, r7, #2
    str r0, [r11, #D_STREAM + 8]
.if FULL
    ldr r0, [r11, #C_KEY]
.else
    ldr r0, =KEY
.endif
    str r0, [r11, #D_HDR]
    str r6, [r11, #D_HDR + 4]
    str r7, [r11, #D_HDR + 8]
    mov r0, r5
    movs r1, #1
    ldr r3, =DSP_HOLD
    blx r3                          @ cork
    sub sp, #8
    mvn r0, #1
    str r0, [sp]                    @ token -2: no reply awaited
    add r0, r5, #0x10
    add r1, r11, #D_HDR
    add r2, r11, #D_STREAM
    lsls r3, r7, #2
    ldr r6, =MSG11
    blx r6
    add sp, #8
    mov r6, r0
    mov r0, r5
    movs r1, #0
    ldr r3, =DSP_HOLD
    blx r3                          @ uncork, whatever the send returned
    bl core_leave
    add r2, r11, #D_FTRY
    cmp r6, #0
    blt 3f
    movs r0, #0
    strb r0, [r2, r9]
.if HDBG
    ldrh r0, [r10, #SB_LCNT]        @ the host's debug twin: the sends in LCNT's bits 0..15 (bytes 2 / 3: w_on's)
    adds r0, #1
    strh r0, [r10, #SB_LCNT]
.else
    ldr r0, [r10, #SB_LCNT]
    adds r0, #1
    str r0, [r10, #SB_LCNT]
.endif
    movs r0, #0
    b 9f
3:  ldrb r0, [r2, r9]
    adds r0, #1
    strb r0, [r2, r9]
    cmp r0, #MAX_TRIES
    blo 4f
    mov r0, r9
    bl fd_isoff
    beq 4f                          @ off already (a drop's send): its reason kept
    mov r0, r9
    movs r1, #0xF3
    movs r2, #(2 | (4 << 4))        @ off, reason 4 (FEED_OFF)
    bl fd_ldsp
4:  ldr r0, [r10, #SB_LFAIL]
    adds r0, #1
    str r0, [r10, #SB_LFAIL]
    mov.w r0, #-1
    b 9f
8:  movs r0, #1
9:  pop {r4-r10, pc}

@ fd_cap0() -> r0 = 1: it worked under DSP 0's record mutex (this tick is done), else 0. DSP 0's capacity word capped
@ 0x400000 -> POOL_CAP only when every entry ends at or below POOL_CAP, under the record's mutex (try-lock); re-read every
@ tick: POOL_CAP of the feed's = the watch (entries added since, as ent_watch); rewritten = a cache reset (capped and
@ cleared gone: the cap, CLEAR and every Lite again); any other value, an entry above POOL_CAP at the cap or later: DSP 0's
@ feed off (reasons 1 / 2 / 3), never AFB's. Only with the feed on (fd_on).
@ The host (FULL 0): fd_cap(r0 = d), the same rule for either DSP: r7 = d, DD = DSP d's words (D_N0ENT / D_N0LAST /
@ D_C0CAP + 4 d), RCD its record, DSPD its number for fd_ldsp / fd_rearm.
.if FULL
DD .req r11
.macro RCD reg
    ldr \reg, =RC0
.endm
.macro DSPD
    movs r0, #0
.endm
fd_cap0:
    push {r4-r8, lr}
.else
DD .req r8
.macro RCD reg
    ldr \reg, =RC0
    cmp r7, #0
    it ne
    ldrne \reg, =RC_DSP1
.endm
.macro DSPD
    mov r0, r7
.endm
fd_cap:
    push {r4-r8, lr}
    mov r7, r0
    add r8, r11, r0, lsl #2
.endif
    bl fd_on
    cmp r0, #0
    beq c0_go
    RCD r1
    ldr r1, [r1, #4]
    ldr r0, [DD, #D_C0CAP]
    str r1, [DD, #D_C0CAP]          @ the word as last seen
    ldr r6, [r10, #SB_LDSP]
.if !FULL
    lsls r2, r7, #3
    lsrs r6, r2
.endif
    and r6, r6, #3                  @ DSP 0's cap state
    cmp r6, #2
    bne 0f
    cmp r0, r1
    beq c0_go                       @ off: for good (fail closed)
    DSPD
    bl fd_rearm                     @ off and the word rewritten: a reset (its off pass once more, if it gave up)
    b c0_go
0:
    RCD r4
    ldr r5, [r4, #4]                @ the capacity word
    ldr r0, =POOL_CAP
    cmp r5, r0
    bne c0_new
    cmp r6, #1
    bne c0_offv                     @ POOL_CAP that the feed did not write
    bl ent_last
    ldr r2, [DD, #D_N0ENT]
    ldr r3, [DD, #D_N0LAST]
    cmp r0, r2
    bne 1f
    cmp r1, r3
    beq c0_go                       @ nothing new
1:  bl c0_lock
    cmp r0, #0
    bne c0_go                       @ busy: next tick
    add r3, r4, #0x5000
    ldr r5, [r3, #0xc]              @ the count now
    ldr r0, [r4, #8]
    movw r2, #MAX_ENTRIES
    cmp r0, r2
    bhi c0_late
    cmp r5, r0
    bhi c0_late                     @ a count above the room
    ldr r6, [DD, #D_N0ENT]          @ from: 0 when the count fell, else the last entry checked before
    cmp r5, r6
    ite lo
    movlo r6, #0
    subhs r6, r6, #1
    cmp r6, #0
    it lt
    movlt r6, #0
    add r3, r4, r6, lsl #4
    adds r3, #0x14                  @ entry r6's offset
    ldr r12, =POOL_CAP
2:  cmp r6, r5
    bhs 3f
    ldr r1, [r3]
    ldr r2, [r3, #4]
    cmp r1, r12
    bhi c0_late
    sub r1, r12, r1
    cmp r2, r1
    bhi c0_late                     @ offset + size > POOL_CAP
    adds r3, #16
    adds r6, #1
    b 2b
3:  bl c0_mark
    bl rc_unlock
    b c0_done
c0_late:
    bl rc_unlock
    movs r0, #3
    bl c0_off
    b c0_done
c0_new:
    cmp r6, #1
    bne 4f
    DSPD                            @ rewritten under the feed: a cache reset
    movs r1, #7
    movs r2, #0
    bl fd_ldsp
4:  cmp r5, #0
    beq c0_go                       @ not set yet (bring-up), or a reset in progress
    ldr r0, =CAP_FULL
    cmp r5, r0
    bne c0_offv
    add r0, r4, #0x5000
    ldrb r0, [r0, #0x10]
    cmp r0, #0
    beq c0_go                       @ the cache is not valid yet
    bl c0_lock
    cmp r0, #0
    bne c0_go
    ldr r0, [r4, #4]
    ldr r1, =CAP_FULL
    cmp r0, r1
    bne 5f                          @ (changed before the mutex)
    bl entries_ok                   @ (CAP1 = POOL_CAP)
    cmp r0, #0
    beq 6f
    ldr r0, =POOL_CAP
    str r0, [r4, #4]                @ the cap
    bl c0_mark
    bl rc_unlock
    DSPD
    movs r1, #3
    movs r2, #1
    bl fd_ldsp                      @ capped; its flag table not cleared yet
    b c0_done
5:  bl rc_unlock
    b c0_go
6:  bl rc_unlock
    movs r0, #2
    bl c0_off
    b c0_done
c0_offv:
    movs r0, #1
    bl c0_off
c0_go:
    movs r0, #0
    pop {r4-r8, pc}
c0_done:
    movs r0, #1
    pop {r4-r8, pc}

c0_lock:                            @ r4 = the record -> r0 = 0 with its mutex held (try-lock), else busy
    push {r4, lr}
    add r0, r4, #0x5000
    adds r0, #(RC_MUTEX - 0x5000)
    ldr r3, =TRYLOCK
    blx r3
    pop {r4, pc}

c0_mark:                            @ r4 = DSP 0's record (its mutex held): D_N0ENT / D_N0LAST := now
    push {r4, lr}
    bl ent_last
    str r0, [DD, #D_N0ENT]
    str r1, [DD, #D_N0LAST]
    pop {r4, pc}

c0_off:                             @ r0 = the reason: DSP 0's feed off
    lsls r2, r0, #4
    orr r2, r2, #2
    DSPD
    movs r1, #0xF3
    b fd_ldsp

@ fd_clear() -> r0 = 1: a CLEAR sent (or failed) this tick, nothing else then; 0: none due, or the core busy. Run in
@ TPL, TCHK and IDLE after the caps (boot: CAP DSP 1, CAP DSP 0, CLEAR DSP 0, CLEAR DSP 1, then the template), and after a
@ DSP's cache reset: 128 zero words at POOL_CAP (its flag table), its mirrored set emptied, every number stale for it.
fd_clear:
    push {r4, lr}
    bl fd_on
    cmp r0, #0
    beq 9f
.if FULL
    ldr r0, [r11, #D_ST]
    cmp r0, #ST_OFF
    beq 0f                          @ OFF: DSP 0's feed goes on
    subs r0, #ST_TPL
    cmp r0, #(ST_IDLE - ST_TPL)
    bhi 8f
0:  movs r4, #0
.else
    movs r4, #0                     @ (the host has no stage: every tick after the caps)
.endif
1:  mov r0, r4
    bl fd_dspst
    cmp r0, #1
    beq 2f
    adds r4, #1
    cmp r4, #2
    blo 1b
8:  movs r0, #0
9:  pop {r4, pc}
2:  mov r0, r4
    ldr r1, =POOL_CAP
    movs r2, #128
    movs r3, #0
    bl fd_msg
    cmp r0, #0
    bgt 8b                          @ nothing sent (the core busy): the stage goes on
    blt 7f
    mov r0, r4
    movs r1, #0
    movs r2, #4
    bl fd_ldsp                      @ cleared
    add r0, r10, #SB_LMIR0
    add r0, r0, r4, lsl #4
    add r1, r10, #SB_LSTALE0
    add r1, r1, r4, lsl #4
    movs r2, #0
    mvn r3, #0
    str r2, [r0]
    str r2, [r0, #4]
    str r2, [r0, #8]
    str r2, [r0, #12]
    str r3, [r1]
    str r3, [r1, #4]
    str r3, [r1, #8]
    str r3, [r1, #12]
    ldr r0, [r10, #SB_LSTEP]        @ a step in progress at this DSP: its sub-step back to 0 (the reset may have taken
    tst r0, #0x700                  @ data already sent; with LMIR empty the flag off is skipped, then data, flag on)
    beq 7f
    ubfx r1, r0, #11, #1
    cmp r1, r4
    bne 7f
    bic r0, r0, #(3 << 12)
    str r0, [r10, #SB_LSTEP]
7:  movs r0, #1
    pop {r4, pc}

@ fd_feed(): the FEED stage (IDLE's exits that start no Full cycle, after store_idle(1) when it read nothing), at most one
@ 0x11 or one card read: the step in progress, else the POOL request (LREQ), else the numbers (LDIRTY folded into both
@ LSTALE sets; TREADY 1: the lowest number a ready DSP has stale).
fd_feed:
    push {r4-r10, lr}
    bl fd_on
    cmp r0, #0
    beq f_ret
    bl fd_recbits
    bl fd_drop
    cmp r0, #0
    bne f_ret                       @ an off pass's 0x11: this tick's unit
    ldr r0, [r10, #SB_LSTEP]
    tst r0, #0x700
    bne f_step                      @ a step in progress
    ldr r0, [r10, #SB_LREQ]
    cmp r0, #0
    blt f_req                       @ the POOL request (bit 31)
    bl fd_fold
    bl fd_types
    bl fd_vscan
    cmp r0, #0
    bne f_ret                       @ a version scan read: this tick's unit
    ldr r0, [r10, #SB_TREADY]
    cmp r0, #1
    bne f_ret                       @ the name cache not refilled yet
    bl fd_scan
    cmp r0, #0
    beq f_ret
f_step:
    bl fd_work
f_ret:
    pop {r4-r10, pc}
f_req:
    bl fd_req_start
    cmp r0, #0
    bne f_step
    b f_ret

@ fd_drop() -> r0 = 1: a 0x11 sent (or failed) this tick. A DSP whose feed is off (LDSP bits 0..1 = 2), its off not
@ yet handled (bit 3 clear), invalidates every guard of its pool, one target a tick (D_DROPP halfword d: p < 128 the
@ flag table from POOL_CAP + p, 128 + s slot s's top word, 256 done): under the record's mutex, held from the coverage
@ scan (fd_gap) through the send (try-locks; busy or not usable: next tick, the other work goes on). A target under a
@ stock entry: skipped (stock's). Else zero words: the table's uncovered run, or the slot's top word (the payload's
@ word 0: n_chk fails on it). A send < 0: the same target next tick; MAX_TRIES in a row: bit 16 + 8 d (left), the pass
@ ends. The pass done: LMIR emptied, bit 3. Nothing in the area then passes n_chk but stock data with the three floats.
fd_drop:
    push {r3-r9, lr}
    movs r6, #0                     @ d
1:  mov r0, r6
    bl fd_isoff
    bne 5f
    tst r0, #8
    bne 5f                          @ handled
    mov r0, r6
    bl fd_rec
    movs r4, r0
    beq 5f                          @ not usable: next tick
    bl c0_lock
    cmp r0, #0
    bne 5f                          @ busy: next tick
    add r7, r11, #D_DROPP
    ldrh r5, [r7, r6, lsl #1]       @ p
    cmp r5, #128
    bhs 2f
    ldr r0, =POOL_CAP
    add r0, r5
    ldr r1, =(POOL_CAP + 128)
    b 3f
2:  ldr r0, =(POOL_DATA + SLOT_W - 1)
    sub r1, r5, #128
    add r0, r0, r1, lsl #11         @ slot s's top
    adds r1, r0, #1
3:  mov r8, r0                      @ lo
    bl fd_gap                       @ -> r0 0 free up to r1, 2 under stock up to r1
    cmp r0, #0
    beq 4f
    bl d_adv                        @ under stock: past it, nothing sent
    bl rc_unlock
    b 5f
4:  mov r9, r1                      @ hi
    mov r0, r6
    mov r1, r8
    sub r2, r9, r8
    movs r3, #0
    bl fd_msg
    cmp r0, #0
    bgt 8f                          @ nothing sent (core busy): next tick
    blt 7f
    add r0, r7, #4
    movs r1, #0
    strb r1, [r0, r6]               @ the tries
    mov r1, r9
    bl d_adv
    b 9f
7:  add r1, r7, #4
    ldrb r0, [r1, r6]
    adds r0, #1
    strb r0, [r1, r6]
    cmp r0, #MAX_TRIES
    blo 9f                          @ the same target next tick
    mov r0, r6
    movs r1, #0
    ldr r2, =0x10008
    bl fd_ldsp                      @ left, the pass ends (LMIR kept)
9:  bl rc_unlock
    movs r0, #1
    pop {r3-r9, pc}
8:  bl rc_unlock
5:  adds r6, #1
    cmp r6, #2
    blo 1b
    movs r0, #0
    pop {r3-r9, pc}

d_adv:                              @ (r1 the end reached, r5 p, r6 d, r7 D_DROPP): p past it; at 256: LMIR emptied, handled
    cmp r5, #128
    bhs 1f
    ldr r0, =POOL_CAP
    sub r5, r1, r0                  @ the table: the next word after the run
    cmp r5, #128
    it hi
    movhi r5, #128
    b 2f
1:  adds r5, #1
2:  strh r5, [r7, r6, lsl #1]
    cmp r5, #256
    it lo
    bxlo lr
    add r0, r10, #SB_LMIR0
    add r0, r0, r6, lsl #4
    movs r1, #0
    str r1, [r0]
    str r1, [r0, #4]
    str r1, [r0, #8]
    str r1, [r0, #12]
    mov r0, r6
    movs r1, #0
    movs r2, #8
    b fd_ldsp

fd_gap:                             @ (r4 the record, its mutex held; r0 lo, r1 hi) -> r0 0: lo not under a stock entry,
    push {r4, r5, r6, lr}           @ r1 the first entry start after it (or hi); 2: lo under one, r1 its furthest end
    mov r6, r0                      @ (a count past the room: 2, r1 = hi)
    mov r5, r1
    mov r12, #0                     @ the furthest end over lo
    ldr r1, [r4, #8]
    movw r2, #MAX_ENTRIES
    add r3, r4, #0x5000
    ldr r0, [r3, #0xc]
    cmp r1, r2
    bhi 6f
    cmp r0, r1
    bhi 6f
    add r3, r4, #0x14
1:  cbz r0, 4f
    ldr r1, [r3]                    @ offset
    ldr r2, [r3, #4]
    add r2, r1                      @ end
    cmp r1, r6
    bhi 2f
    cmp r2, r6
    bls 3f                          @ ends at or below lo
    cmp r2, r12
    it hi
    movhi r12, r2                   @ over lo
    b 3f
2:  cmp r1, r5
    it lo
    movlo r5, r1                    @ starts inside lo .. hi: the run ends there
3:  adds r3, #16
    subs r0, #1
    b 1b
4:  cmp r12, #0
    bne 5f
    mov r1, r5
    movs r0, #0
    pop {r4, r5, r6, pc}
5:  mov r1, r12
    movs r0, #2
    pop {r4, r5, r6, pc}
6:  mov r1, r5
    movs r0, #2
    pop {r4, r5, r6, pc}

fd_rearm:                           @ r0 = d: a cache reset seen on DSP d. Its feed off and its off pass given up (bit 16
    push {r4, lr}                   @ + 8 d) or not finished (bit 3 + 8 d clear): the pass from the start, once, against
    mov r4, r0                      @ the new stock layout (D_DROPP, the tries, bits 3 / 16 cleared). Else nothing.
    bl fd_isoff
    bne 9f
    tst r0, #8
    beq 1f
    tst r0, #0x10000
    beq 9f                          @ finished clean: its guards are zero or stock's
1:  add r1, r11, #D_DROPP
    movs r2, #0
    strh r2, [r1, r4, lsl #1]
    adds r1, #4
    strb r2, [r1, r4]
    mov r0, r4
    ldr r1, =0x10008
    bl fd_ldsp
9:  pop {r4, pc}

fd_recbits:                         @ LDSP bit 17 + 8 d: DSP d's record not usable now (valid byte 0 or no ctx); usable
    push {r4, lr}                   @ again after not: a reset may have passed (it drops the valid byte first) with the
    movs r4, #0                     @ capacity word as it was: fd_rearm(d)
1:  mov r0, r4
    bl fd_rec
    cmp r0, #0
    ite eq
    ldreq r2, =0x20000
    movne r2, #0
    cbnz r2, 2f
    ldr r0, [r10, #SB_LDSP]
    lsls r1, r4, #3
    adds r1, #17
    lsrs r0, r0, r1
    tst r0, #1
    beq 2f
    mov r0, r4
    bl fd_rearm                     @ usable again
    movs r2, #0
2:  mov r0, r4
    ldr r1, =0x20000
    bl fd_ldsp
    adds r4, #1
    cmp r4, #2
    blo 1b
    pop {r4, pc}

fd_fold:                            @ LDIRTY into both LSTALE sets and cleared, under IR mutex A (try-lock: busy, later)
    push {r4, lr}
    ldr r0, [r10, #SB_LDIRTY]
    ldr r1, [r10, #(SB_LDIRTY + 4)]
    orrs r0, r1
    ldr r1, [r10, #(SB_LDIRTY + 8)]
    orrs r0, r1
    ldr r1, [r10, #(SB_LDIRTY + 12)]
    orrs r0, r1
    beq 9f                          @ (lock-free: nothing changed)
    ldr r0, =IR_MUTEX_A
    ldr r3, =TRYLOCK
    blx r3
    cmp r0, #0
    bne 9f
    movs r4, #0
1:  add r3, r10, r4
    ldr r0, [r3, #SB_LDIRTY]
    ldr r1, [r3, #SB_LSTALE0]
    orrs r1, r0
    str r1, [r3, #SB_LSTALE0]
    ldr r1, [r3, #SB_LSTALE1]
    orrs r1, r0
    str r1, [r3, #SB_LSTALE1]
    ldr r2, =(VT + V_SCAN)          @ and its version places read again (fd_vscan)
    ldr r1, [r2, r4]
    orrs r1, r0
    str r1, [r2, r4]
    movs r0, #0
    str r0, [r3, #SB_LDIRTY]
    adds r4, #4
    cmp r4, #16
    blo 1b
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUNLOCK
    blx r3
9:  pop {r4, pc}

fd_kind:                            @ r0 = n -> r0: 0 its name cache entry not read yet, else 1 (what it holds: fd_src)
    ldr r1, =TITLE
    subs r0, #1
    lsls r0, r0, #T_SHIFT
    ldr r0, [r1, r0]
    lsrs r0, r0, #24
    cmp r0, #T_TAG
    ite eq
    moveq r0, #1
    movne r0, #0
    bx lr


@ fd_vinit(): the version tables zeroed (no versions known, no NAM block types read, every pool's source 0), every
@ number's version places due (VSCAN all set).
fd_vinit:
    ldr r0, =VT
    movs r1, #0
    movs r2, #(V_SIZE / 4)
1:  str r1, [r0], #4
    subs r2, #1
    bne 1b
    ldr r0, =(VT + V_SCAN)
    mvn r1, #0
    str r1, [r0]
    str r1, [r0, #4]
    str r1, [r0, #8]
    str r1, [r0, #12]
    bx lr

@ fd_src(r0 n, r1 d) -> r0 the source DSP d's pool should hold for number n: 0 nothing, 1 file n, 1 + k version place k.
@ The per-DSP rule (#76 part 3): a block plays its own type only (the kernels would take a lighter net). One Lite type on
@ the DSP: file n when it is of that type, else its place, else nothing; a Pedal block beside it: also file n when that is a
@ Pedal (before the Lite's place), and place 4 where the number has nothing of the Lite's. Several Lite types: one slot a
@ number, so the heaviest net they all play (A2 Lite 23 layers, Lite 16 16, Lite 14 14: the lightest type present sets the limit),
@ file n first at a tie, else file n; a Pedal beside them: file n. No Lite block: a Pedal block takes place 4 when stored, else,
@ as without a NAM block, the heaviest Lite net (place 4 when there is none): ready for the block to come, which then starts
@ without a read of the card.
@ "File n" is 0 when the name cache says nothing a Lite block plays, the entry is a version's (T_VER: file n holds
@ nothing) or it is not read. Keeps r4..r11.
fd_src:
    push {r4, r5, lr}
    mov r4, r0
    ldr r2, =(VT + V_TYPES)
    ldr r2, [r2]
    lsls r1, r1, #3
    lsr.w r5, r2, r1
    and r5, r5, #0xF                @ T: DSP d's block types
    ldr r2, =(VT + V_MASK - 1)
    ldrb r2, [r2, r4]               @ m: the number's version places
    ldr r1, =TITLE
    subs r0, r4, #1
    lsls r0, r0, #T_SHIFT
    ldr r0, [r1, r0]
    movs r3, #4                     @ file n's class: 0..2 a Lite (23 / 16 / 14 layers), 3 a Pedal, 4 nothing
    lsrs r1, r0, #24
    cmp r1, #T_TAG
    bne 1f
    tst r0, #T_VER
    bne 1f                          @ a version's kind and class, not file n's
    and r1, r0, #3
    cmp r1, #1
    it ne
    cmpne r1, #3
    bne 1f                          @ not NAMED / NONAME
    ubfx r1, r0, #2, #2
    cmp r1, #2
    it eq
    moveq r3, #3
    cmp r1, #1
    bne 1f
    ubfx r3, r0, #4, #2
    cmp r3, #2
    it hi
    movhi r3, #4
1:  ands r1, r5, #7
    bne 3f
    tst r5, #8
    beq 7f                          @ no NAM block: as for an A2 Lite
    tst r2, #(1 << 4)
    itt ne
    movne r0, #5                    @ a Pedal block, no Lite block: place 4,
    popne {r4, r5, pc}
    cmp r3, #3
    beq 5f                          @ or file n, a Pedal itself; a number without a Pedal's: as for an A2 Lite
7:  movs r1, #0
    b 4f
2:  movs r0, #1                     @ file n, as before versions
    cmp r3, #4
    bne 8f
    movs r0, #0
    tst r5, #7
    bne 8f
    tst r2, #(1 << 4)
    it ne
    movne r0, #5                    @ (no Lite block, a Pedal's net only)
8:  pop {r4, r5, pc}
3:  subs r0, r1, #1
    ands r0, r1                     @ 0: one Lite type
    clz r1, r1
    rsb r1, r1, #31                 @ c: the heaviest class all the Lite blocks here play
    beq 9f
    tst r5, #8
    bne 2b                          @ a Pedal beside several: file n
4:  cmp r3, r1
    beq 5f
    adds r0, r1, #1
    movs r12, #1
    lsl.w r12, r12, r0
    tst r2, r12
    bne 6f
    adds r1, #1
    cmp r1, #3
    blo 4b
    b 2b
5:  movs r0, #1
    pop {r4, r5, pc}
6:  adds r0, r1, #2
    pop {r4, r5, pc}
9:  cmp r3, r1                      @ one Lite type: file n, its own
    beq 5b
    lsrs r5, r5, #3                 @ 1: a Pedal beside it
    beq 91f
    cmp r3, #3
    beq 5b                          @ file n, the Pedal's
91: adds r0, r1, #1
    lsr.w r0, r2, r0
    lsls r0, r0, #31
    bne 6b                          @ its place
    and r5, r5, r2, lsr #4
    add r0, r5, r5, lsl #2          @ place 4, or nothing
    pop {r4, r5, pc}

@ fd_vset(r0 n, r1 mask): VMASK of n := mask, its VSCAN bit cleared; a change: n stale on both DSPs.
fd_vset:
    push {r4, lr}
    mov r4, r0
    ldr r2, =(VT + V_MASK - 1)
    ldrb r3, [r2, r0]
    strb r1, [r2, r0]
    cmp r3, r1
    beq 1f
    movs r0, #SB_LSTALE0
    mov r1, r4
    bl fd_bit
    ldr r0, [r2]
    orrs r0, r3
    str r0, [r2]
    movs r0, #SB_LSTALE1
    mov r1, r4
    bl fd_bit
    ldr r0, [r2]
    orrs r0, r3
    str r0, [r2]
1:  ldr r0, =(VT - SB + V_SCAN)
    mov r1, r4
    bl fd_bit
    ldr r0, [r2]
    bics r0, r3
    str r0, [r2]
    pop {r4, pc}

@ fd_vscan() -> r0 = 1: the store read the card this tick. The lowest number with its VSCAN bit: its version places
@ through store_read_version(n, 0) (SB_FN_VREAD); -64 busy: 0 (the feed goes on; a later mask that differs makes the
@ number stale again); -65 (the region blank or not ours): every number's mask 0; no reader: that number's mask 0.
@ The store not mounted (a blank card, an old store): 0, no card access, the VSCAN bits kept for when it mounts.
fd_vscan:
    push {r4, r5, r6, lr}
    ldr r0, [r10, #SB_MOUNT]
    cbz r0, 5f
    ldr r5, [r10, #SB_FNVREAD]
    ldr r4, =(VT + V_SCAN)
    movs r6, #0
1:  ldr r0, [r4, r6]
    cbnz r0, 2f
    adds r6, #4
    cmp r6, #16
    blo 1b
    movs r0, #0
    pop {r4, r5, r6, pc}
2:  rbit r0, r0
    clz r0, r0
    add r0, r0, r6, lsl #3
    adds r4, r0, #1                 @ n
    cbz r5, 4f
    orr r3, r5, #1
    mov r0, r4
    movs r1, #0
    movs r2, #0
    blx r3
    cmn r0, #64
    beq 5f
    cmn r0, #65
    beq 6f
    cmp r0, #0
    it lt
    movlt r0, #0
    and r1, r0, #0x1E
    mov r0, r4
    bl fd_vset
    movs r0, #1
    pop {r4, r5, r6, pc}
4:  mov r0, r4
    movs r1, #0
    bl fd_vset
5:  movs r0, #0
    pop {r4, r5, r6, pc}
6:  movs r4, #1
7:  mov r0, r4
    movs r1, #0
    bl fd_vset
    adds r4, #1
    cmp r4, #(HI - LO + 2)
    blo 7b
    movs r0, #1
    pop {r4, r5, r6, pc}

@ fd_types(): every TPOLL feed ticks, the NAM block types on each DSP's path into TYPES, from the preset's 32 block
@ slots (block id 10 (i / 8) + i % 8 + 1 for slot i = 16 p + k: path p is DSP p) through BLOCK_DESC, under the core
@ mutex (try-lock: busy, next tick). TYPES changed: every read number whose source on a DSP (fd_src) is not what that
@ DSP's pool holds (PMIR) is stale there. No card access, no message.
fd_types:
    push {r4-r9, lr}
    sub sp, #0x3C
    ldr r4, =(VT + V_TPOLL)
    ldr r0, [r4]
    cbz r0, 1f
    subs r0, #1
    str r0, [r4]
    b 9f
1:  ldr r5, =CORE_PTR
    ldr r5, [r5]
    cmp r5, #0
    beq 9f
    adds r5, #8
    mov r0, r5
    ldr r3, =TRYLOCK
    blx r3
    cmp r0, #0
    bne 9f
    movs r0, #(TPOLL - 1)
    str r0, [r4]
    ldr r3, =PRESET_OBJ
    blx r3
    mov r6, r0                      @ the preset (0 on the unit: a handle, not a pointer)
    movs r7, #0                     @ slot i = 16 p + k
    mov.w r8, #0x80000000
2:  lsrs r0, r7, #3
    movs r1, #10
    muls r0, r1
    and r1, r7, #7
    add r1, r0
    adds r1, #1                     @ the block id
    movs r0, #0
    movs r2, #0
3:  str r0, [sp, r2]
    adds r2, #4
    cmp r2, #0x34
    blo 3b
    mov r0, r6
    mov r2, sp
    ldr r3, =BLOCK_DESC
    blx r3
    cmp r0, #0
    blt 5f
    ldr r0, [sp]
    lsrs r0, r0, #8
    ldrb r1, [sp, #4]
    orr r0, r0, r1, lsl #24         @ its preset id
    movs r1, #1
    cmp r0, #380
    beq 4f
    movs r1, #2
    cmp r0, #516
    beq 4f
    movs r1, #4
    cmp r0, #572
    beq 4f
    movs r1, #8
    cmp r0, #768
    bne 5f
4:  lsrs r2, r7, #4
    lsls r2, r2, #3
    lsls r1, r2
    orr r8, r8, r1
5:  adds r7, #1
    cmp r7, #32
    blo 2b
    mov r0, r5
    ldr r3, =MUNLOCK
    blx r3
    ldr r0, =(VT + V_TYPES)
    ldr r1, [r0]
    cmp r1, r8
    beq 9f
    str r8, [r0]
    movs r4, #1                     @ n
6:  mov r0, r4
    bl fd_kind
    cmp r0, #0
    beq 8f                          @ not read yet: its read sees the new types
    movs r9, #0                     @ d
7:  mov r0, r4
    mov r1, r9
    bl fd_src
    ldr r2, =(VT + V_PMIR0 - 1)
    add r2, r2, r9, lsl #7
    ldrb r2, [r2, r4]
    cmp r0, r2
    beq 71f
    lsls r0, r9, #4
    adds r0, #SB_LSTALE0
    mov r1, r4
    bl fd_bit
    ldr r0, [r2]
    orrs r0, r3
    str r0, [r2]
71: adds r9, #1
    cmp r9, #2
    blo 7b
8:  adds r4, #1
    cmp r4, #(HI - LO + 2)
    blo 6b
9:  add sp, #0x3C
    pop {r4-r9, pc}
.ltorg

@ fd_scan() -> r0 = 1: a step started (LSTEP, LSRC); 0: nothing to do. The numbers some ready DSP has stale, ascending:
@ not read yet: skipped; per ready DSP with the number stale, its source (fd_src): nothing and not mirrored: its stale
@ bit cleared at once (PMIR 0); else the step takes the first such DSP and the other when its source is the same (a
@ step of its own later, else): nothing: a flag off; a source: READ it first. So one tick passes every number that needs
@ no read and no message.
fd_scan:
    push {r4-r10, lr}
    sub sp, #8                      @ [sp + d] DSP d's source, +2 the step's DSPs, +3 its source
    movs r0, #0
    bl fd_dspst
    mov.w r8, #0
    cmp r0, #5
    it eq
    moveq r8, #0xFFFFFFFF           @ DSP 0 ready: its stale bits count
    movs r0, #1
    bl fd_dspst
    mov.w r9, #0
    cmp r0, #5
    it eq
    moveq r9, #0xFFFFFFFF
    movs r4, #0
s_word:
    add r3, r10, r4
    ldr r0, [r3, #SB_LSTALE0]
    and r0, r0, r8
    ldr r1, [r3, #SB_LSTALE1]
    and r1, r1, r9
    orr r5, r0, r1
s_bit:
    cmp r5, #0
    beq s_next
    rbit r0, r5
    clz r0, r0                      @ the lowest bit left
    movs r1, #1
    lsls r1, r0
    bic r5, r5, r1
    add r6, r0, r4, lsl #3
    adds r6, #1                     @ n
    mov r0, r6
    bl fd_kind
    cmp r0, #0
    beq s_bit                       @ not read yet: later
    movs r7, #0
    strh r7, [sp, #2]
s_dsp:
    cmp r7, #0
    ite eq
    moveq r0, r8
    movne r0, r9
    cmp r0, #0
    beq s_dnext                     @ not ready
    lsls r0, r7, #4
    adds r0, #SB_LSTALE0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    tst r0, r3
    beq s_dnext                     @ not stale here
    mov r0, r6
    mov r1, r7
    bl fd_src
    strb r0, [sp, r7]
    cbnz r0, s_want
    lsls r0, r7, #4
    adds r0, #SB_LMIR0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    tst r0, r3
    bne s_want                      @ mirrored: its flag off (a step)
    lsls r0, r7, #4
    adds r0, #SB_LSTALE0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    bic r0, r0, r3
    str r0, [r2]
    ldr r2, =(VT + V_PMIR0 - 1)
    add r2, r2, r7, lsl #7
    movs r0, #0
    strb r0, [r2, r6]
    b s_dnext
s_want:
    ldrb r0, [sp, #2]
    ldrb r1, [sp, r7]
    cbnz r0, 1f
    movs r0, #1                     @ the first DSP: the step's source
    lsls r0, r7
    strb r0, [sp, #2]
    strb r1, [sp, #3]
    b s_dnext
1:  ldrb r2, [sp, #3]
    cmp r1, r2
    bne s_dnext                     @ another source: its own step later
    orr r0, r0, #2
    strb r0, [sp, #2]
s_dnext:
    adds r7, #1
    cmp r7, #2
    blo s_dsp
    ldrh r1, [sp, #2]
    lsrs r0, r1, #8
    orr r1, r0, r1, lsl #8          @ source | DSPs << 8 (and junk above)
    uxth r1, r1
    tst r1, #0xFF00
    beq s_bit                       @ nothing to send for n
    ldr r2, =(VT + V_LSRC)
    str r1, [r2]
    tst r1, #0xFF
    ite eq
    orreq r0, r6, #(3 << 8)         @ WORK from DSP 0, flag off only
    orrne r0, r6, #((1 << 8) | (1 << 15))   @ READ, then per DSP flag off / data / flag on
s_go:
    str r0, [r10, #SB_LSTEP]
.if FULL
    movs r0, #0
    str r0, [r11, #D_BUFV]
.endif
    movs r0, #1
    b s_ret
s_next:
    adds r4, #4
    cmp r4, #16
    blo s_word
    movs r0, #0
s_ret:
    add sp, #8
    pop {r4-r10, pc}

@ fd_req_start() -> r0 = 1: the POOL request's step started. LREQ = n | mask << 8 | action << 12 | 1 << 31: action 0
@ the staging pushed (COPY, then per asked DSP flag off / data / flag on), 1 the flag off, 2 the cap states only.
fd_req_start:
    push {r4, lr}
    ldr r4, [r10, #SB_LREQ]
    movs r0, #0
    str r0, [r10, #SB_LRES]
.if FULL
    str r0, [r11, #D_BUFV]
.endif
    ubfx r0, r4, #12, #4
    cmp r0, #2
    beq 3f
    uxtb r1, r4
    orr r1, r1, #(1 << 14)
    cmp r0, #0
    bne 1f
    orr r1, r1, #((2 << 8) | (1 << 15))
    b 2f
1:  orr r1, r1, #(3 << 8)
2:  str r1, [r10, #SB_LSTEP]
    movs r0, #1
    pop {r4, pc}
3:  bl fd_req_end
    movs r0, #0
    pop {r4, pc}

fd_req_end:                         @ the request done: each asked DSP's cap state (and, with no result yet, 1 ready /
    push {r4, r5, r6, lr}           @ 2 not) in LRES, LRES bit 31, LREQ's bit 31 cleared, LSTEP idle
    movs r4, #0
1:  mov r0, r4
    bl fd_asked
    cmp r0, #0
    beq 2f
    mov r0, r4
    bl fd_dspst
    and r6, r0, #3
    movs r2, #(1 << 2)
    cmp r0, #5
    it ne
    movne r2, #(2 << 2)
    ldr r1, [r10, #SB_LRES]
    lsls r3, r4, #3
    lsr.w r0, r1, r3
    tst r0, #0xC
    it ne
    movne r2, #0                    @ (a result already)
    orrs r2, r6
    lsl.w r2, r2, r3
    orrs r1, r2
    str r1, [r10, #SB_LRES]
2:  adds r4, #1
    cmp r4, #2
    blo 1b
    ldr r1, [r10, #SB_LRES]
    orr r1, r1, #0x80000000
    str r1, [r10, #SB_LRES]
    ldr r1, [r10, #SB_LREQ]
    bic r1, r1, #0x80000000
    str r1, [r10, #SB_LREQ]
    movs r0, #0
    str r0, [r10, #SB_LSTEP]
    pop {r4, r5, r6, pc}

@ fd_work(): the step in progress (LSTEP: n, phase, DSP d, sub-step, request, data), at most one card read or one 0x11.
@ READ store_read_lite(n, LBUF) reversed into CAPBUF (-64: next tick; any other refusal: LFAIL, flag off only); COPY the
@ staging (STAGED 8,192 and S_KIND 2 / 3, under IR mutex A) reversed into CAPBUF (else every asked DSP refused); WORK per
@ DSP 0 then 1, if it is in the step (ready, and its LSTALE bit / the request's mask): flag off (a number: only if its LMIR
@ bit; LMIR cleared), data (2,048 words from CAPBUF; READ / COPY again first when a Full cycle took CAPBUF), flag on (LMIR
@ set, its LSTALE bit cleared). A failed send: a number retries next tick, a request's DSP gets result 3.
fd_work:
    push {r4-r10, lr}
w_loop:
    ldr r4, [r10, #SB_LSTEP]
    uxtb r6, r4                     @ n
    ubfx r0, r4, #8, #3
    cmp r0, #1
    beq w_read
    cmp r0, #2
    beq w_copy
    ubfx r7, r4, #11, #1            @ d
    ubfx r5, r4, #12, #2            @ the sub-step
    mov r0, r7
    bl fd_dspst
    cmp r0, #5
    bne w_skip
    tst r4, #(1 << 14)
    bne 1f
    ldr r0, =(VT + V_LSRC + 1)      @ a number: the step's DSPs (fd_scan: stale there, the step's source)
    ldrb r0, [r0]
    lsr.w r0, r0, r7
    tst r0, #1
    beq w_nextd                     @ not in this step (not stale, or another source: a step of its own)
    b 2f
1:  mov r0, r7
    bl fd_asked
    cmp r0, #0
    beq w_nextd                     @ a request: this DSP not asked
2:  cmp r5, #1
    beq w_data
    cmp r5, #2
    beq w_on
    tst r4, #(1 << 14)
    bne 3f                          @ a request: the flag off always
    lsls r0, r7, #4
    adds r0, #SB_LMIR0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    tst r0, r3
    beq w_offd                      @ not mirrored: nothing to flag off
3:  mov r0, r7
    ldr r1, =(POOL_CAP - 1)
    add r1, r6
    movs r2, #1
    movs r3, #0
    bl fd_msg
    cmp r0, #0
    bgt w_ret
    blt w_fail
    bl w_count
    lsls r0, r7, #4
    adds r0, #SB_LMIR0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    bic r0, r0, r3
    str r0, [r2]
    tst r4, #(1 << 15)
    beq w_endd_ret                  @ flag off only: this DSP done
    bic r4, r4, #(3 << 12)
    orr r4, r4, #(1 << 12)
    str r4, [r10, #SB_LSTEP]
    b w_ret
w_offd:
    tst r4, #(1 << 15)
    beq w_endd
    bic r4, r4, #(3 << 12)
    orr r4, r4, #(1 << 12)
    str r4, [r10, #SB_LSTEP]
    b w_loop                        @ the data, this tick
w_data:
.if FULL
    ldr r0, [r11, #D_BUFV]
    cmp r0, #0
    bne 1f
    bic r4, r4, #(7 << 8)           @ CAPBUF taken by a Full cycle: READ / COPY again (the DSP and sub-step kept)
    tst r4, #(1 << 14)
    ite ne
    orrne r4, r4, #(2 << 8)
    orreq r4, r4, #(1 << 8)
    str r4, [r10, #SB_LSTEP]
    b w_loop
1:  mov r0, r7
.else
    mov r0, r7                      @ (the host: no Full cycle takes CAPBUF between a step's read and its sends)
.endif
    sub r1, r6, #1
    lsls r1, r1, #11                @ (n - 1) * SLOT_W
    ldr r2, =POOL_DATA
    add r1, r2
    mov.w r2, #LITE_NW
    ldr r3, =CAPBUF
    bl fd_msg
    cmp r0, #0
    bgt w_ret
    blt w_fail
    bl w_count
    bic r4, r4, #(3 << 12)
    orr r4, r4, #(2 << 12)
    str r4, [r10, #SB_LSTEP]
    b w_ret
w_on:
    mov r0, r7
    ldr r1, =(POOL_CAP - 1)
    add r1, r6
    movs r2, #1
    movs r3, #1
    bl fd_msg
    cmp r0, #0
    bgt w_ret
    blt w_fail
    bl w_count
    lsls r0, r7, #4
    adds r0, #SB_LMIR0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    orr r0, r0, r3
    str r0, [r2]                    @ mirrored: set only after a flag on sent
.if HDBG
    add r0, r10, #(SB_LCNT + 2)     @ the host's debug twin: the flag-on sends to DSP d, LCNT's byte 2 + d (mod 256)
    ldrb r1, [r0, r7]
    adds r1, #1
    strb r1, [r0, r7]
.endif
w_endd_ret:
    mov.w r8, #1
    b w_end
w_endd:
    mov.w r8, #0
w_end:                              @ DSP d done: a number's stale bit cleared, a request's result 1
    tst r4, #(1 << 14)
    bne 1f
    lsls r0, r7, #4
    adds r0, #SB_LSTALE0
    mov r1, r6
    bl fd_bit
    ldr r0, [r2]
    bic r0, r0, r3
    str r0, [r2]
    ldr r2, =(VT + V_PMIR0 - 1)     @ what the pool now holds: the step's source, or nothing after a flag off only
    add r2, r2, r7, lsl #7
    movs r0, #0
    tst r4, #(1 << 15)
    beq 5f
    ldr r0, =(VT + V_LSRC)
    ldrb r0, [r0]
5:  strb r0, [r2, r6]
    b w_next
1:  mov r0, r7
    movs r1, #1
    bl fd_res
    b w_next
w_fail:                             @ a send < 0: a number retries next tick (d skipped once off); a request: result 3
    tst r4, #(1 << 14)
    beq w_ret
    mov r0, r7
    movs r1, #3
    bl fd_res
    mov.w r8, #1
    b w_next
w_skip:                             @ DSP d not ready: a number's stale bit stays; an asked DSP's result 2
    mov.w r8, #0
    tst r4, #(1 << 14)
    beq w_next
    mov r0, r7
    bl fd_asked
    cmp r0, #0
    beq w_next
    mov r0, r7
    movs r1, #2
    bl fd_res
    b w_next
w_nextd:
    mov.w r8, #0
w_next:                             @ DSP 1 (from its flag off), or the step done
    ldr r4, [r10, #SB_LSTEP]
    cmp r7, #0
    bne w_done
    bic r4, r4, #(3 << 12)
    orr r4, r4, #(1 << 11)
    str r4, [r10, #SB_LSTEP]
    cmp r8, #0
    bne w_ret
    b w_loop
w_done:
    tst r4, #(1 << 14)
    beq 1f
    bl fd_req_end
    b w_ret
1:  movs r0, #0
    str r0, [r10, #SB_LSTEP]
w_ret:
    pop {r4-r10, pc}
w_read:
    ldr r0, =(VT + V_LSRC)
    ldrb r1, [r0]
    subs r1, #1                     @ the place (0: file n)
    mov r0, r6
    cbz r1, 5f
    ldr r3, [r10, #SB_FNVREAD]
    ldr r2, =LBUF
    b 6f
5:  ldr r3, [r10, #SB_FNLITE]
    ldr r1, =LBUF
6:  orr r3, r3, #1
    blx r3                          @ store_read_lite(n, LBUF) / store_read_version(n, place, LBUF) -> 8,192, r1 = kind | layer << 8
    cmn r0, #64
    beq w_ret                       @ busy: next tick
    cmp r0, #LITE_PLEN
    bne 1f
    uxth r1, r1
    bfi r4, r1, #16, #16
    bic r4, r4, #(7 << 8)
    orr r4, r4, #(3 << 8)           @ WORK (the DSP and sub-step kept)
    str r4, [r10, #SB_LSTEP]
    ldr r0, =LBUF
    ldr r1, =CAPBUF
    bl fd_rev
.if FULL
    movs r0, #1
    str r0, [r11, #D_BUFV]
.endif
    b w_ret                         @ the card read: this tick's unit
1:  ldr r0, [r10, #SB_LFAIL]        @ not readable as a Lite now: fail closed, the DSPs' flags off only
    adds r0, #1
    str r0, [r10, #SB_LFAIL]
    bic r4, r4, #((7 << 8) | (3 << 12))
    bic r4, r4, #(1 << 15)
    orr r4, r4, #(3 << 8)
    str r4, [r10, #SB_LSTEP]
    b w_ret
w_copy:
    ldr r0, =IR_MUTEX_A
    ldr r3, =TRYLOCK
    blx r3
    cmp r0, #0
    bne w_ret                       @ busy: next tick
    ldr r0, [r10, #SB_STLEN]
    cmp r0, #LITE_PLEN
    bne 2f
    ldr r1, =SESS_KIND
    ldr r5, [r1]
    uxtb r0, r5
    cmp r0, #KIND_LITE
    beq 1f
    cmp r0, #KIND_PEDAL
    bne 2f
1:  ldr r0, =STAGING
    ldr r1, =CAPBUF
    bl fd_rev
    bl w_irun
    uxth r5, r5
    bfi r4, r5, #16, #16
    bic r4, r4, #(7 << 8)
    orr r4, r4, #(3 << 8)
    str r4, [r10, #SB_LSTEP]
.if FULL
    movs r0, #1
    str r0, [r11, #D_BUFV]
.endif
    b w_loop
2:  bl w_irun                       @ no complete Lite / Pedal staged: every asked DSP refused
    movs r7, #0
3:  mov r0, r7
    bl fd_asked
    cmp r0, #0
    beq 4f
    mov r0, r7
    movs r1, #2
    bl fd_res
4:  adds r7, #1
    cmp r7, #2
    blo 3b
    bl fd_req_end
    b w_ret

w_irun:                             @ IR mutex A released
    ldr r0, =IR_MUTEX_A
    ldr r3, =MUNLOCK
    bx r3

w_count:                            @ (r4 LSTEP, r7 d): a request's send counted in LRES
    tst r4, #(1 << 14)
    it eq
    bxeq lr
    mov r0, r7
    b fd_rpush

fd_sread:                           @ afb_sread, within adr.w's reach of fd_msg
    b.w afb_sread

afb_fread:                          @ (stream, buf, n) -> n: the fill word (stream + 4), n / 4 times (n a multiple of 4)
    ldr r3, [r0, #8]
    cmp r2, r3
    it hi
    movhi r2, r3
    sub r3, r3, r2
    str r3, [r0, #8]
    ldr r3, [r0, #4]
    mov r0, r2
    lsrs r12, r2, #2
1:  cmp r12, #0
    beq 2f
    str r3, [r1], #4
    sub r12, r12, #1
    b 1b
2:  bx lr

.ltorg
.endif

@ ---------------------------------------------------------------------------------------------------- entries
.if FULL
afb_init:                           @ () -> 0: the boot hook (A5), after the store's init
    push {r4, r5, r10, r11, lr}
    sub sp, #4
    adr.w r11, afb_data
    ldr r10, =SB
    movs r0, #0
    mov r1, r11
    movs r2, #(D_SIZE / 4)
1:  str r0, [r1], #4
    subs r2, #1
    bne 1b
    mvn r1, #0
    str r1, [r11, #D_DONE]
    str r0, [r10, #SB_STATE]
    str r0, [r10, #SB_REASON]
    str r0, [r10, #SB_CAP]
    str r0, [r10, #SB_TOK]
    str r0, [r10, #SB_HAVE]
    str r0, [r10, #SB_PUS]
    str r0, [r10, #SB_PUSHES]
    str r0, [r10, #SB_PFAILS]
    str r0, [r10, #SB_WATCH]
    ldr r1, [r11, #C_HOLD]
    str r0, [r1]                    @ HOLD := 0
.if LITE
    bl fd_vinit
.endif
    add r4, r11, #D_LSN
    adr.w r1, afb_tick
    orr r1, r1, #1
    str r1, [r4, #8]                @ handler
    movs r1, #3
    strb r1, [r4, #0x10]            @ class 3: the tick
    mov r0, r4
    adr.w r1, afb_name
    ldr r3, =UI_ADD
    blx r3
    movs r0, #0
    add sp, #4
    pop {r4, r5, r10, r11, pc}

afb_tick:                           @ (event, ctx): one stage
    push {r3, r4, r5, r6, r7, r8, r9, r10, r11, lr}
    adr.w r11, afb_data
    ldr r10, =SB
    ldr r0, [r11, #D_REST]
    cmp r0, #0
    beq 1f
    bl restore                      @ a given-up cycle's engine back to map(path 1's Model): this tick's work
    b t_ret
1:  ldr r0, [r11, #D_ST]
    cmp r0, #ST_OFF
.if LITE
    beq t_off                       @ OFF: DSP 0's cap and CLEAR, the store's idle work, the feed (DSP 0)
.else
    beq i_exit                      @ OFF: the store's idle work only
.endif
    cmp r0, #ST_CAP
    bhs t_cap
    ldr r1, =APP_STARTED            @ BOOT: nothing before the app has started
    ldrb r1, [r1]
    cmp r1, #0
    beq t_ret
    movs r0, #ST_CAP
    str r0, [r11, #D_ST]
t_cap:
    ldr r0, [r11, #D_ST]            @ HOLD set (MAP, WAIT2): at most HOLD_MAX ticks
    subs r0, #ST_WAIT
    cmp r0, #(ST_WAIT2 - ST_WAIT)
    bhi 1f
    ldr r0, [r11, #D_HOLDT]
    adds r0, #1
    str r0, [r11, #D_HOLDT]
    movw r1, #HOLD_MAX
    cmp r0, r1
    bls 1f
    movs r0, #R_HOLD
    str r0, [r10, #SB_REASON]
    bl fail_cycle                   @ HOLD := 0, the engine's restore, a failure counted
    b t_ret
1:  bl cap_check                    @ every tick: 0 = the cap is ours (go on), else this tick is done
    cmp r0, #0
    bne t_ret
.if LITE
    bl fd_cap0                      @ DSP 0's cap (the feed's): 1 = it worked under the record's mutex, the tick is done
    cmp r0, #0
    bne t_ret
    bl fd_clear                     @ a DSP's CLEAR (TPL, TCHK, IDLE): 1 = sent (or failed), the tick's 0x11
    cmp r0, #0
    bne t_ret
.endif
    ldr r0, [r11, #D_ST]
    subs r0, #ST_TPL
    cmp r0, #(ST_WAIT2 - ST_TPL)
    bhi t_ret
    tbh [pc, r0, lsl #1]
t_tab:
    .hword (st_tpl - t_tab) / 2
    .hword (st_tchk - t_tab) / 2
    .hword (st_idle - t_tab) / 2
    .hword (st_read - t_tab) / 2
    .hword (st_merge - t_tab) / 2
    .hword (st_push - t_tab) / 2
    .hword (st_hold - t_tab) / 2
    .hword (t_ret - t_tab) / 2
    .hword (st_map - t_tab) / 2
    .hword (st_wait2 - t_tab) / 2
t_ret:
    pop {r3, r4, r5, r6, r7, r8, r9, r10, r11, pc}
i_exit:                             @ IDLE starting no cycle, and OFF: store_idle(1), then this tick is done
    movs r0, #1
    bl idle_call
.if LITE
    cmp r0, #1
    beq t_ret                       @ store_idle read the card: no feed this tick (one read or one 0x11 a tick)
    ldr r0, [r11, #D_ST]
    cmp r0, #ST_IDLE
    beq 1f
    cmp r0, #ST_OFF
    bne t_ret                       @ (IDLE and OFF only)
1:  bl fd_feed                      @ the FEED stage (in OFF: DSP 1's feed is off with AFB)
    b t_ret
t_off:
    ldr r1, =RC_DSP1
    ldr r1, [r1, #4]
    ldr r0, [r11, #D_C1CAP]
    str r1, [r11, #D_C1CAP]         @ the word as last seen
    cmp r0, r1
    beq 0f
    movs r0, #1
    bl fd_rearm                     @ DSP 1's word rewritten in OFF: a reset (its off pass once more, if it gave up)
0:  bl fd_cap0
    cmp r0, #0
    bne t_ret
    bl fd_clear
    cmp r0, #0
    bne t_ret
    b i_exit
i_nofeed:                           @ the Model poll's tick: store_idle(1) only
    movs r0, #1
    bl idle_call
.endif
    b t_ret

@ ---- TPL: one chunk of the template's sectors
st_tpl:
    ldr r0, =CARD_MUTEX
    ldr r3, =TRYLOCK
    blx r3
    cmp r0, #0
    bne t_ret                       @ the card is busy: next tick
    ldr r4, [r11, #D_TPOS]
    ldr r5, [r11, #C_TPLNSEC]
    subs r6, r5, r4
    cmp r6, #TPL_CHUNK
    it hi
    movhi r6, #TPL_CHUNK
    ldr r0, =TPLBUF
    add r0, r0, r4, lsl #9
    ldr r1, [r11, #C_TPLSEC]
    add r1, r4
    mov r2, r6
    ldr r3, =EMMC_READ
    blx r3
    mov r7, r0
    ldr r0, =CARD_MUTEX
    ldr r3, =MUNLOCK
    blx r3
    cmp r7, #0
    bge 1f
    ldr r0, [r11, #D_RDTRY]
    adds r0, #1
    str r0, [r11, #D_RDTRY]
    cmp r0, #3
    blo t_ret
    movs r0, #R_TPL_READ
    bl go_off
    b t_ret
1:  add r4, r6
    str r4, [r11, #D_TPOS]
    cmp r4, r5
    blo t_ret
    movs r0, #ST_TCHK
    str r0, [r11, #D_ST]
    b t_ret

@ ---- TCHK: magic, count, W[2], hash
st_tchk:
    ldr r4, =TPLBUF
    ldr r0, [r11, #C_TPLOFF]
    add r4, r0
    ldr r0, [r4]
    ldr r1, =FNM1
    cmp r0, r1
    beq 1f
    movs r0, #R_TPL_MAGIC
    b tc_off
1:  ldr r0, [r4, #4]
    movw r1, #TBL_COUNT
    cmp r0, r1
    beq 2f
    movs r0, #R_TPL_COUNT
    b tc_off
2:  ldr r5, =0x811C9DC5             @ hash
    ldr r6, =0x9E3779B1
    movs r7, #0                     @ sum of W[3..]
    mov r1, r4
    movw r2, #TBL_WORDS
    movs r3, #0
3:  ldr r0, [r1], #4
    eors r5, r0
    mul r5, r5, r6
    ror r5, r5, #17
    cmp r3, #3
    it hs
    addhs r7, r0
    adds r3, #1
    cmp r3, r2
    blo 3b
    ldr r0, [r4, #8]
    cmp r0, r7
    beq 4f
    movs r0, #R_TPL_SUM
    b tc_off
4:  ldr r0, [r11, #C_TPLHASH]
    cmp r0, r5
    beq 5f
    movs r0, #R_TPL_HASH
tc_off:
    bl go_off
    b t_ret
5:  movs r0, #1
    str r0, [r10, #SB_TOK]
    str r0, [r10, #SB_STATE]        @ AFB on
    movs r0, #ST_IDLE
    str r0, [r11, #D_ST]
    b t_ret

@ ---- IDLE: a push wanted, and DSP 1 holds our engine?
st_idle:
    bl eng_watch                    @ a Full without its engine (static reads; at most one post)
    movs r0, #0
    bl idle_call                    @ store_idle(0): its boot mount before any cycle
    cmp r0, #1
    beq t_ret                       @ it read the card (or waits for its boot mount): nothing else this tick
    ldr r0, [r11, #C_SELM]
    cbz r0, 6f
    bl model_poll
    cmp r0, #0
.if LITE
    beq 6f
    cmp r0, #2
    beq i_nofeed                    @ this tick read path 1's Model: store_idle(1) only
    b i_exit                        @ due, nothing read (no Full, core busy, refused): store_idle(1), the feed
.else
    bne i_exit                      @ this tick was the Model poll
.endif
6:  ldr r0, [r11, #D_WAITK]
    cmp r0, #0
    beq 1f
    subs r0, #1
    str r0, [r11, #D_WAITK]
    b i_exit
1:  bl want
    mov r6, r0                      @ WANT
    mov r7, r1                      @ FLIP_REQ
    mov r5, r2                      @ GEN
    ldr r2, [r11, #D_DONE]
    cmp r6, r2
    bne 2f
    ldr r2, [r11, #D_DGEN]
    cmp r5, r2
    bne 2f                          @ GEN moved (a SELECT / REPLACE / ... of SEL): push again, WANT the same or not
    cmp r7, #0
    beq i_exit                      @ served, nothing asked: nothing
2:  ldr r3, [r11, #C_SCAN0]         @ the static census first (no lock): no Full on path 1, or DSP 1 not
    blx r3                          @ exactly one engine: wait
    cmp r0, #0
    beq i_exit
    ldr r3, [r11, #C_CENS1]
    blx r3
    cmp r0, #1
    bne i_exit
    bl core_enter
    cmp r0, #0
    bne i_exit
    bl engine_ours
    mov r4, r0
    bl core_leave
    cmp r4, #0
    bne 3f
    movs r0, #PROBE_WAIT            @ a user's engine (Model, adopted): look again later
    str r0, [r11, #D_WAITK]
    b i_exit
3:
.if LITE
    movs r0, #0
    str r0, [r11, #D_BUFV]          @ the cycle's READ writes CAPBUF: the feed reads its number again
.endif
    str r6, [r11, #D_PWANT]
    str r7, [r11, #D_FLIP]
    str r5, [r11, #D_PGEN]
    mov.w r0, #BLANK
    str r0, [r11, #D_SRC]           @ (the built-in unless READ gets the capture)
    cmp r6, #0
    beq 5f
    cmp r6, #0xFF
    bne 4f
    ldr r0, [r10, #SB_STLEN]
    cmp r0, #0
    bne 4f
    movw r0, #R_NO_STAGED
    str r0, [r10, #SB_REASON]
    b 5f
4:  movs r0, #ST_READ
    str r0, [r11, #D_ST]
    b t_ret
5:  movs r0, #ST_MERGE
    str r0, [r11, #D_ST]
    b t_ret

@ ---- READ: store_read_capture(idx, CAPBUF, 48428)
st_read:
    ldr r3, [r10, #SB_FNREAD]
    cmp r3, #0
    bne 1f
    movw r0, #R_NO_READER
    b 4f
1:  orr r3, r3, #1
    ldr r0, [r11, #D_PWANT]
    ldr r1, =CAPBUF
    movw r2, #RAW_BYTES
    blx r3
    movw r1, #RAW_BYTES
    cmp r0, r1
    bne 2f
    ldr r1, [r11, #D_PWANT]
    str r1, [r11, #D_SRC]
    b 5f
2:  cmn r0, #64
    beq t_ret                       @ -64: IR mutex A busy, again next tick
    cmp r0, #0
    bge 3f
    rsbs r0, r0, #0
    add r0, r0, #R_STORE
    b 4f
3:  movw r0, #R_LEN
4:  str r0, [r10, #SB_REASON]       @ the built-in table instead (D_SRC stays BLANK)
5:  movs r0, #ST_MERGE
    str r0, [r11, #D_ST]
    b t_ret

@ ---- MERGE: template -> merge buffer; the capture scattered and checked; the flip
st_merge:
    ldr r4, =TPLBUF
    ldr r0, [r11, #C_TPLOFF]
    add r4, r0
    ldr r5, =MRGBUF
    bl copy_tpl
    ldr r0, [r11, #D_SRC]
    cmp.w r0, #BLANK
    beq 1f
    bl scatter
    bl verify_merge
    cbnz r0, 3f
    bl rest_fill
    b 1f
3:  str r0, [r10, #SB_REASON]       @ a bad merge: the built-in table
    mov.w r0, #BLANK
    str r0, [r11, #D_SRC]
    bl copy_tpl
1:  ldr r0, [r11, #D_FLIP]
    cmp r0, #0
    beq 2f
    ldr r1, [r11, #C_FLIPPOS]       @ B3: one structure word flipped, the merge buffer only
    ldr r2, [r5, r1, lsl #2]
    eor r2, r2, #1
    str r2, [r5, r1, lsl #2]
2:  movs r0, #ST_PUSH
    str r0, [r11, #D_ST]
    b t_ret

@ ---- HOLD: HOLD := 1, then our engine to standby
st_hold:
    bl core_enter
    cmp r0, #0
    bne t_ret
    bl engine_ours
    mov r4, r0
    mov r5, r1
    cmp r4, #0
    beq m_gone                      @ not ours any more: served, the table is whole (the next engine starts from it)
    movs r0, #0
    str r0, [r11, #D_HOLDT]
    ldr r1, [r11, #C_HOLD]
    movs r0, #1
    str r0, [r1]                    @ HOLD before the standby: H3 now keeps T = 3
    cmp r5, #3
    beq 2f
    mov r1, r4
    movs r2, #3
    ldr r3, [r11, #C_SETM]
    blx r3
    cmp r0, #0
    bge 2f
    bl core_leave
    bl fail_cycle
    b t_ret
2:  ldr r3, =USEC
    blx r3
    str r0, [r11, #D_HOLDUS]
    bl core_leave
    movs r0, #ST_MAP
    str r0, [r11, #D_ST]
    b t_ret

st_wait2:
    movs r0, #ST_MAP
    str r0, [r11, #D_ST]
    b t_ret

@ ---- PUSH: cork, msg 0x11 {key, 0x3FCB00, 13495} from the merge buffer, uncork
st_push:
    ldr r4, =RC_DSP1
    add r0, r4, #0x5000
    ldrb r0, [r0, #0x10]
    cmp r0, #0
    beq t_ret                       @ the cache is not up (a reset in progress): wait, HOLD kept
    ldr r5, [r4]                    @ DSP 1's context
    cmp r5, #0
    beq t_ret
    bl core_enter                   @ serialised as the stock sweep's uploads (under dsp_model_lock): try-lock,
    cmp r0, #0                      @ busy core (a preset load): next tick, HOLD kept
    bne t_ret
    add r0, r11, #D_VTAB
    str r0, [r11, #D_STREAM]
    ldr r0, =MRGBUF
    str r0, [r11, #D_STREAM + 4]
    movw r0, #TBL_BYTES
    str r0, [r11, #D_STREAM + 8]
    adr.w r0, afb_sread
    orr r0, r0, #1
    str r0, [r11, #D_VTAB]
    ldr r0, [r11, #C_KEY]
    str r0, [r11, #D_HDR]
    ldr r0, =CAP_OURS
    str r0, [r11, #D_HDR + 4]
    movw r0, #TBL_WORDS
    str r0, [r11, #D_HDR + 8]
    ldr r3, =USEC
    blx r3
    mov r7, r0
    mov r0, r5
    movs r1, #1
    ldr r3, =DSP_HOLD
    blx r3                          @ cork
    sub sp, #8
    mvn r0, #1
    str r0, [sp]                    @ token -2: no reply awaited
    add r0, r5, #0x10
    add r1, r11, #D_HDR
    add r2, r11, #D_STREAM
    movw r3, #TBL_BYTES
    ldr r6, =MSG11
    blx r6
    add sp, #8
    mov r6, r0
    mov r0, r5
    movs r1, #0
    ldr r3, =DSP_HOLD
    blx r3                          @ uncork, whatever the send returned
    bl core_leave
    ldr r3, =USEC
    blx r3
    subs r0, r0, r7
    str r0, [r10, #SB_PUS]
    cmp r6, #0
    bge 1f
    bl fail_cycle
    b t_ret
1:  ldr r0, [r10, #SB_PUSHES]
    adds r0, #1
    str r0, [r10, #SB_PUSHES]
    ldr r0, [r11, #D_SRC]
    str r0, [r10, #SB_HAVE]         @ HAVE: the table's source (also for a flipped one: it stays until GEN moves)
    ldr r0, [r11, #D_FLIP]
    cmp r0, #0
    beq 3f
    movs r0, #0
    str r0, [r10, #SB_FLIP]         @ FLIP_REQ served (the interface: AFB clears it)
3:  movs r0, #0
    str r0, [r11, #D_BOUNCE]
    movs r0, #ST_HOLD
    str r0, [r11, #D_ST]
    b t_ret

@ ---- MAP: HOLD off, the engine to map(path 1's Model); or standby again if it left 3 since
st_map:
    ldr r3, =USEC
    blx r3
    ldr r1, [r11, #D_HOLDUS]
    subs r0, r0, r1
    movw r1, #STANDBY_US
    cmp r0, r1
    blo t_ret                       @ two ticks close together: the standby is not long enough yet
    bl core_enter
    cmp r0, #0
    bne t_ret
    ldr r3, [r11, #C_SCAN0]
    blx r3
    movs r6, r0                     @ path 1's NAM position
    beq m_gone
    ldr r3, [r11, #C_CENS1]
    blx r3
    cmp r0, #1
    bne m_gone
    mov r4, r1                      @ the engine's position
    bl adopted
    cmp r0, #0
    bne m_gone
    mov r1, r4
    ldr r3, [r11, #C_GETM]
    blx r3
    mov r5, r0                      @ E
    cmp r5, #0
    blt m_stay
    subs r0, r5, #3
    cmp r0, #2
    bhi m_gone                      @ not ours any more
    cmp r5, #3
    beq m_final
    ldr r0, [r11, #D_BOUNCE]        @ off standby since HOLD: standby again, MAP after one more tick
    adds r0, #1
    str r0, [r11, #D_BOUNCE]
    cmp r0, #MAX_BOUNCE
    bhi m_fail
    mov r1, r4
    movs r2, #3
    ldr r3, [r11, #C_SETM]
    blx r3
    cmp r0, #0
    blt m_fail
    bl core_leave
    movs r0, #ST_WAIT2
    str r0, [r11, #D_ST]
    b t_ret
m_final:
    mov r1, r6
    ldr r3, [r11, #C_GETM]
    blx r3                          @ path 1's Model, now
    cmp r0, #0
    blt m_stay
    ldr r3, [r11, #C_MAP]
    blx r3
    mov r7, r0                      @ T
    ldr r1, [r11, #C_HOLD]
    movs r0, #0
    str r0, [r1]                    @ HOLD := 0, then the engine to T
    cmp r7, #3
    beq m_done
    mov r1, r4
    mov r2, r7
    ldr r3, [r11, #C_SETM]
    blx r3
    cmp r0, #0
    blt m_fail
    b m_done
m_gone:
    ldr r1, [r11, #C_HOLD]
    movs r0, #0
    str r0, [r1]
m_done:
    bl core_leave
    ldr r0, [r11, #D_PWANT]
    str r0, [r11, #D_DONE]
    ldr r0, [r11, #D_PGEN]
    str r0, [r11, #D_DGEN]          @ served under this GEN
    movs r0, #0
    str r0, [r11, #D_TRIES]
    movs r0, #ST_IDLE
    str r0, [r11, #D_ST]
    b t_ret
m_stay:
    bl core_leave
    b t_ret
m_fail:
    bl core_leave
    bl fail_cycle
    b t_ret

@ ---------------------------------------------------------------------------------------------------- helpers
.if LITE
.ltorg                              @ (the stages' literals within reach of the longer lite module)
.endif
cap_check:                          @ -> r0 = 0: the cap is ours and in place; else this tick is done
    push {r4, r5, r6, r7, r8, lr}
    ldr r4, =RC_DSP1
    ldr r5, [r4, #4]                @ the capacity word
.if LITE
    ldr r7, [r11, #D_CAPPED]
    ldr r6, [r11, #D_CAPV]          @ the cap as written; not capped: the target (cc_target)
    cbnz r7, 0f
    bl cc_target
    mov r6, r0
0:
.else
    ldr r6, =CAP1
    ldr r7, [r11, #D_CAPPED]
.endif
    cmp r5, r6
    bne 1f
    cmp r7, #0
    beq cc_offv                     @ 0x3FCB00 that we did not write
    bl ent_watch                    @ the entries stock added since the last check
    pop {r4, r5, r6, r7, r8, pc}
1:  str r5, [r10, #SB_CAP]
    cmp r7, #0
    beq 2f
    bl lost                         @ rewritten under us: a cache reset
.if LITE
    bl cc_target                    @ one rule: the re-cap at cc_target (0x3FCB00 once DSP 1's feed is off)
    mov r6, r0
.endif
2:  cmp r5, #0
    beq cc_wait                     @ not set yet (bring-up), or a reset in progress
    ldr r0, =CAP_FULL
    cmp r5, r0
    bne cc_offv
    add r0, r4, #0x5000
    ldrb r0, [r0, #0x10]
    cmp r0, #0
    beq cc_wait                     @ the cache is not valid yet
    add r0, r4, #0x5000
    adds r0, #(RC_MUTEX - 0x5000)
    ldr r3, =TRYLOCK
    blx r3                          @ the record's mutex: no stock allocation runs while we cap
    cmp r0, #0
    bne cc_wait                     @ busy (a load allocating): next tick
    ldr r0, [r4, #4]
    ldr r1, =CAP_FULL
    cmp r0, r1
    bne cc_unwait                   @ (changed before we got the mutex: look again next tick)
.if LITE
    mov r12, r6
    bl entries_okb
    cmp r0, #0
    bne 2f
    ldr r12, =CAP_OURS              @ an entry above POOL_CAP: The Full store's bound (DSP 1 stays at 0x3FCB00 with its feed off)
    cmp r6, r12
    beq cc_offeu
    bl entries_okb
    cmp r0, #0
    beq cc_offeu                    @ above 0x3FCB00 too: AFB off, reason 2, as the Full store
    mov r6, r12                     @ at or below it: the cap 0x3FCB00 (the Full store's), DSP 1's feed off (reason 2)
    movs r0, #1
    movs r1, #0xF3
    movs r2, #(2 | (2 << 4))
    bl fd_ldsp
2:  str r6, [r4, #4]                @ the cap
    mov r12, r6
    bl entries_okb                  @ again (the mutex makes it hold; kept as a guard)
.else
    bl entries_ok
    cmp r0, #0
    beq cc_offeu
    str r6, [r4, #4]                @ the cap
    bl entries_ok                   @ again (the mutex makes it hold; kept as a guard)
.endif
    cmp r0, #0
    bne 3f
    ldr r0, =CAP_FULL
    str r0, [r4, #4]
    b cc_offeu
3:  bl ent_mark
    bl rc_unlock
    movs r0, #1
    str r0, [r11, #D_CAPPED]
    str r6, [r10, #SB_CAP]
.if LITE
    str r6, [r11, #D_CAPV]
.endif
    ldr r0, [r11, #D_ST]
    cmp r0, #ST_CAP
    bne cc_wait
    movs r0, #ST_TPL
    str r0, [r11, #D_ST]
cc_wait:
    movs r0, #1
    pop {r4, r5, r6, r7, r8, pc}
cc_unwait:
    bl rc_unlock
    b cc_wait
cc_offeu:
    bl rc_unlock
    b cc_offe
cc_offv:
    movs r0, #R_CAP_VALUE
    b 4f
cc_offe:
    movs r0, #R_CAP_ENTRY
4:  bl go_off
    movs r0, #2
    pop {r4, r5, r6, r7, r8, pc}

.if LITE
cc_target:                          @ -> r0: DSP 1's cap to write: POOL_CAP; 0x3FCB00 (the Full store's) when DSP 1's feed is off
    push {lr}
    movs r0, #1
    bl fd_isoff
    ite eq
    ldreq r0, =CAP_OURS
    ldrne r0, =POOL_CAP
    pop {pc}
.endif
.else
@ ---- the feed host (FULL 0; nam_afb.HOST_DOC): a store build without NAM Full
afb_boot:                           @ the boot hook's target (the boot site's 8 bytes jump here): r4 = app_init2's result
    cmp r4, #0
    bmi 1f                          @ a failed boot step (r4 < 0): the stock code only
    ldr r3, afb_ncinit
    blx r3                          @ nc_init: the state block, the name cache (no card access)
    bl afb_init
1:  mov r0, r4                      @ the three displaced instructions, as at the boot site
    add.w sp, sp, #0x208
    pop {r4, pc}

afb_init:                           @ () -> 0: the host's words zeroed, the tick listener registered (class 3)
    push {r4, r11, lr}
    sub sp, #4
    adr.w r11, afb_data
    movs r0, #0
    mov r1, r11
    movs r2, #(D_SIZE / 4)          @ every word of the host's
1:  str r0, [r1], #4
    subs r2, #1
    bne 1b
    bl fd_vinit
    add r4, r11, #D_LSN
    adr.w r1, afb_tick
    orr r1, r1, #1
    str r1, [r4, #8]                @ the handler: afb_tick
    movs r1, #3
    strb r1, [r4, #0x10]            @ class 3 (the UI scan task's tick)
    mov r0, r4
    adr.w r1, afb_name
    ldr r3, =UI_ADD
    blx r3
    movs r0, #0
    add sp, #4
    pop {r4, r11, pc}

afb_tick:                           @ (event, ctx): AFB's OFF path for both DSPs, one unit a tick
    push {r3, r4, r5, r6, r7, r8, r9, r10, r11, lr}
    adr.w r11, afb_data
    ldr r10, =SB
    ldr r1, =APP_STARTED
    ldrb r1, [r1]
    cmp r1, #0
    beq t_ret                       @ nothing before the app has started
    movs r4, #0
1:  mov r0, r4
    bl fd_cap
    cmp r0, #0
    bne t_ret                       @ DSP d's cap worked under its record's mutex: this tick is done
    adds r4, #1
    cmp r4, #2
    blo 1b
    bl fd_clear
    cmp r0, #0
    bne t_ret                       @ a CLEAR sent (or failed): the tick's 0x11
    movs r0, #1
    bl idle_call
    cmp r0, #1
    beq t_ret                       @ store_idle(1) read the card: no feed this tick
    bl fd_feed
t_ret:
    pop {r3, r4, r5, r6, r7, r8, r9, r10, r11, pc}
.endif

rc_unlock:                          @ r4 = the record: its mutex released
    push {r4, lr}
    add r0, r4, #0x5000
    adds r0, #(RC_MUTEX - 0x5000)
    ldr r3, =MUNLOCK
    blx r3
    pop {r4, pc}

ent_last:                           @ r4 = the record -> r0 = the count, r1 = the last entry's end (0: none)
    add r3, r4, #0x5000
    ldr r0, [r3, #0xc]
    movs r1, #0
    cmp r0, #0
    beq 1f
    movw r2, #MAX_ENTRIES
    cmp r0, r2
    bhi 1f
    add r3, r4, r0, lsl #4          @ entry count - 1 at +0xc + 16 (count - 1) = +count * 16 - 4
    ldr r1, [r3, #4]                @ its offset (+0x14 - 16)
    ldr r2, [r3, #8]                @ its size
    add r1, r1, r2
1:  bx lr

.if FULL
ent_mark:                           @ r4 = the record (its mutex held): D_NENT / D_NLAST := now
    push {r4, lr}
    bl ent_last
    str r0, [r11, #D_NENT]
    str r1, [r11, #D_NLAST]
    pop {r4, pc}

ent_watch:                          @ (r4 = the record, the cap ours) -> r0 = 0 go on, 1 this tick is done, 2 off
    push {r4, r5, r6, lr}           @ M1: an entry stock added after the cap must end at or below 0x3FCB00
    bl ent_last
    ldr r2, [r11, #D_NENT]
    ldr r3, [r11, #D_NLAST]
    cmp r0, r2
    bne 1f
    cmp r1, r3
    bne 1f
    movs r0, #0                     @ the count and the last entry as last checked: nothing new
    pop {r4, r5, r6, pc}
1:  add r0, r4, #0x5000
    adds r0, #(RC_MUTEX - 0x5000)
    ldr r3, =TRYLOCK
    blx r3                          @ under the record's mutex (no allocation half done)
    cmp r0, #0
    beq 2f
    movs r0, #1                     @ busy: next tick
    pop {r4, r5, r6, pc}
2:  add r3, r4, #0x5000
    ldr r5, [r3, #0xc]              @ the count now
    ldr r0, [r4, #8]
    movw r2, #MAX_ENTRIES
    cmp r0, r2
    bhi 8f
    cmp r5, r0
    bhi 8f                          @ a count above the room: off
    ldr r6, [r11, #D_NENT]          @ from: 0 when the count fell (a compaction: all of them), else the last
    cmp r5, r6                      @ entry checked before (a replace moves the new one to the end)
    ite lo
    movlo r6, #0
    subhs r6, r6, #1
    cmp r6, #0
    it lt
    movlt r6, #0
    add r3, r4, r6, lsl #4
    adds r3, #0x14                  @ entry r6's offset
.if LITE
    ldr r12, [r11, #D_CAPV]         @ the cap as written (POOL_CAP, or 0x3FCB00 feed-only)
.else
    ldr r12, =CAP1
.endif
3:  cmp r6, r5
    bhs 4f
    ldr r1, [r3]
    ldr r2, [r3, #4]
    cmp r1, r12
    bhi 8f
    sub r1, r12, r1
    cmp r2, r1
    bhi 8f                          @ offset + size > 0x3FCB00
    adds r3, #16
    adds r6, #1
    b 3b
4:  bl ent_mark
    bl rc_unlock
    movs r0, #1                     @ checked: this tick is done
    pop {r4, r5, r6, pc}
8:  bl rc_unlock
    movs r0, #R_CAP_LATE
    bl go_off                       @ fail closed: no further push (the capacity stays 0x3FCB00)
    movs r0, #2
    pop {r4, r5, r6, pc}
.endif

entries_ok:                         @ r4 = the record -> r0 = 1 when every entry ends at or below 0x3FCB00
.if LITE
    ldr r12, =CAP1
entries_okb:                        @ (r12 the bound)
.endif
    ldr r1, [r4, #8]                @ the record's room
    movw r2, #MAX_ENTRIES
    cmp r1, r2
    bhi 3f
    add r3, r4, #0x5000
    ldr r0, [r3, #0xc]              @ the count
    cmp r0, r1
    bhi 3f
    add r3, r4, #0x14               @ entry 0's offset
.if LITE
.else
    ldr r12, =CAP1
.endif
1:  cmp r0, #0
    beq 2f
    ldr r1, [r3]
    ldr r2, [r3, #4]
    cmp r1, r12
    bhi 3f
    sub r1, r12, r1
    cmp r2, r1
    bhi 3f                          @ offset + size > 0x3FCB00
    adds r3, #16
    subs r0, #1
    b 1b
2:  movs r0, #1
    bx lr
3:  movs r0, #0
    bx lr

.if FULL
lost:                               @ a cache reset: DSP 1 holds nothing of ours; a cycle in progress restarts
.if LITE
    ldr r0, [r10, #SB_LDSP]
    bic r0, r0, #0x400              @ the feed: DSP 1's flag table is to be cleared again (then every Lite re-sent)
    str r0, [r10, #SB_LDSP]
    push {r4, lr}
    movs r0, #1
    bl fd_rearm                     @ DSP 1's feed off: its off pass once more, if it gave up
    pop {r4, lr}
.endif
    movs r0, #0
    str r0, [r10, #SB_HAVE]
    str r0, [r11, #D_CAPPED]
    mvn r1, #0
    str r1, [r11, #D_DONE]
    ldr r1, [r11, #D_ST]
    cmp r1, #ST_READ
    blo 1f
    push {r4, lr}
    bl abandon
    pop {r4, lr}
    movs r1, #ST_IDLE
    str r1, [r11, #D_ST]
1:  bx lr

go_off:                             @ r0 = the reason: AFB off for good (the Full stays silent: fail closed)
    push {r4, lr}
    str r0, [r10, #SB_REASON]
.if LITE
    mov r4, r0                      @ DSP 1's feed off with AFB (its cap no longer watched), unless off already:
    movs r0, #1                     @ FEED_OFF 1 / 2 (AFB's reasons 1 / 2), 3 (10, a later entry), 5 (any other)
    bl fd_isoff
    beq 1f
    movs r2, #5
    cmp r4, #R_CAP_LATE
    it eq
    moveq r2, #3
    cmp r4, #R_CAP_ENTRY
    it ls
    movls r2, r4
    lsls r2, r2, #4
    orr r2, r2, #2
    movs r0, #1
    movs r1, #0xF3
    bl fd_ldsp
1:  ldr r0, =RC_DSP1
    ldr r0, [r0, #4]
    str r0, [r11, #D_C1CAP]         @ DSP 1's word at the off: OFF watches it from here (t_off)
.endif
    bl abandon
    movs r0, #2
    str r0, [r10, #SB_STATE]
    movs r0, #ST_OFF
    str r0, [r11, #D_ST]
    pop {r4, pc}

abandon:                            @ a cycle given up: HOLD := 0; from HOLD .. WAIT2 the engine may be on our
    movs r0, #0                     @ standby: its restore pending (restore, a try a tick)
    ldr r1, [r11, #C_HOLD]
    str r0, [r1]
    ldr r0, [r11, #D_ST]
    subs r0, #ST_HOLD
    cmp r0, #(ST_WAIT2 - ST_HOLD)
    bhi 1f
    movw r0, #REST_TICKS
    str r0, [r11, #D_REST]
1:  bx lr

restore:                            @ the engine (ours, on 3) to map(path 1's Model), as MAP would: one try a tick
    push {r4, r5, r6, lr}
    ldr r0, [r11, #D_REST]
    subs r0, #1
    str r0, [r11, #D_REST]
    bl core_enter
    cmp r0, #0
    bne 9f                          @ busy: next tick
    bl engine_ours
    movs r4, r0
    beq 8f                          @ no engine of ours any more: nothing to restore
    cmp r1, #3
    bne 8f                          @ not on standby
    ldr r3, [r11, #C_SCAN0]
    blx r3
    movs r1, r0
    beq 8f
    ldr r3, [r11, #C_GETM]
    blx r3                          @ path 1's Model
    cmp r0, #0
    blt 7f                          @ (again next tick)
    ldr r3, [r11, #C_MAP]
    blx r3
    cmp r0, #3
    beq 8f
    mov r2, r0
    mov r1, r4
    ldr r3, [r11, #C_SETM]
    blx r3
    cmp r0, #0
    blt 7f
8:  movs r0, #0
    str r0, [r11, #D_REST]
7:  bl core_leave
9:  pop {r4, r5, r6, pc}

fail_cycle:                         @ a push / bounce failure: HAVE none, HOLD off (the engine's restore), retried;
    push {r4, lr}                   @ the 4th in a row: off
    bl abandon
    movs r0, #0
    str r0, [r10, #SB_HAVE]
    mvn r0, #0
    str r0, [r11, #D_DONE]
    ldr r0, [r10, #SB_PFAILS]
    adds r0, #1
    str r0, [r10, #SB_PFAILS]
    ldr r0, [r11, #D_TRIES]
    adds r0, #1
    str r0, [r11, #D_TRIES]
    cmp r0, #MAX_TRIES
    blo 1f
    movs r0, #R_PUSH
    bl go_off
    pop {r4, pc}
1:  movs r0, #ST_IDLE
    str r0, [r11, #D_ST]
    pop {r4, pc}

want:                               @ -> r0 = WANT (0 built-in, LO..HI, 0xff staging), r1 = 1 if FLIP_REQ, r2 = GEN
    ldr r2, [r10, #SB_MAGIC]
    ldr r3, =SB_MAGIC_V
    cmp r2, r3
    beq 1f
    movs r0, #0                     @ no store state block: the built-in, GEN 0
    movs r1, #0
    movs r2, #0
    bx lr
1:  ldr r2, [r10, #SB_GEN]
    ldr r1, [r10, #SB_FLIP]
    cmp r1, #0
    it ne
    movne r1, #1
    ldr r0, [r10, #SB_SELST]
    cmp r0, #1
    bne 2f
    movs r0, #0xFF
    bx lr
2:  ldr r0, [r10, #SB_SEL]
    subs r3, r0, #LO
    cmp r3, #(HI - LO)
    it hi
    movhi r0, #0                    @ 0 (none) or out of range: the built-in
    bx lr
.endif

.if FULL
eng_watch:                          @ () : one tick of the engine watch (r4..r6 kept)
    push {r4, r5, r6, lr}
    ldr r0, [r11, #D_WGAP]
    cmp r0, #0
    beq 1f
    subs r0, #1
    str r0, [r11, #D_WGAP]
1:  ldr r3, [r11, #C_SCAN0]
    blx r3
    mov r4, r0                      @ the Full's position, 0 none
    ldr r1, [r11, #D_WPOS]
    cmp r0, r1
    bne ew_case                     @ gone, moved or new
    cmp r0, #0
    beq ew_streak
    ldr r5, [r11, #C_LAST]
    ldr r5, [r5]
    ldr r3, [r11, #C_CENS1]
    blx r3
    cmp r0, #0
    beq 2f
    cmp r0, #1                      @ DSP 1 not empty: the case ends; our engine alone, after a post and no load: placed
    bne ew_case
    ldr r0, [r11, #D_WPOSTS]
    subs r0, #1
    cmp r0, #WATCH_POSTS
    bhs ew_case
    cmp r5, #0xFF
    beq ew_case
    ldrb r0, [r10, #(SB_WATCH + 2)]
    adds r0, #1
    strb r0, [r10, #(SB_WATCH + 2)]
    b ew_case
2:  cmp r5, #0
    bne ew_case                     @ no block edit since the last load
    ldr r0, [r11, #C_UNLOCK]
    ldr r0, [r0]
    cmp r0, #0
    bne ew_streak
    ldr r0, =SPILL
    ldrb r0, [r0]
    cmp r0, #0
    bne ew_streak
    ldr r0, =CORE_PTR
    ldr r0, [r0]
    cmp r0, #0
    beq ew_streak
    ldrb r0, [r0, #0x10]
    cmp r0, #2
    bne ew_streak
    ldr r0, =BUSY
    ldrb r0, [r0]
    cmp r0, #0
    bne ew_streak
    ldr r0, [r11, #D_WTICK]
    cmp r0, #WATCH_TICKS
    bhs 3f
    adds r0, #1
    str r0, [r11, #D_WTICK]
    cmp r0, #WATCH_TICKS
    blo 9f
3:  ldr r0, [r11, #D_WGAP]
    cmp r0, #0
    bne 9f
    ldr r5, [r11, #D_WPOSTS]
    cmp r5, #WATCH_POSTS
    bhi 9f                          @ given up
    add r0, r5, #1
    str r0, [r11, #D_WPOSTS]
    beq 5f
    movs r0, #WATCH_GAP
    str r0, [r11, #D_WGAP]
    add r0, r10, #(MRGBUF - SB)     @ the notice, after the buffer's table: zeros, its code at +4, the position at +8
    add r0, r0, #WATCH_REC
    movs r1, #0
    movs r2, #0xA8
4:  subs r2, #4
    str r1, [r0, r2]
    bne 4b
    movw r1, #WATCH_CODE
    strh r1, [r0, #4]
    str r4, [r0, #8]
    ldr r3, =CORE_POST
    blx r3
    ldrh r0, [r10, #SB_WATCH]
    adds r0, #1
    strh r0, [r10, #SB_WATCH]
    b 9f
5:  ldrb r0, [r10, #(SB_WATCH + 3)] @ the last post's time is over: given up
    adds r0, #1
    strb r0, [r10, #(SB_WATCH + 3)]
    b 9f
ew_case:                            @ another case: r4 the Full's position
    str r4, [r11, #D_WPOS]
    movs r0, #0
    str r0, [r11, #D_WPOSTS]
    str r0, [r11, #D_WGAP]
ew_streak:
    movs r0, #0
    str r0, [r11, #D_WTICK]
9:  pop {r4, r5, r6, pc}
.endif

idle_call:                          @ r0 = allow_flush -> r0 = store_idle(r0) through SB_FN_IDLE; 0 without the store's
    ldr r2, [r10, #SB_MAGIC]        @ state block (MAGIC not FN6C) or without the entry (no NAM_STORE_CMD)
    ldr r3, =SB_MAGIC_V
    cmp r2, r3
    bne 1f
    ldr r3, [r10, #SB_FNIDLE]
    cbz r3, 1f
    push {r4, lr}
    orr r3, r3, #1
    blx r3                          @ (AAPCS: r0..r3, r12 clobbered; never waits: its locks are try-locks)
    pop {r4, pc}
1:  movs r0, #0
    bx lr

.if FULL
model_poll:                         @ (C_SELM) -> r0 = 0: not due, IDLE goes on; 1: this tick was the poll (LITE: 1 due,
                                    @ nothing read; 2 path 1's Model read)
    push {r4, lr}
    ldr r0, [r11, #D_POLL]
    cbz r0, 1f
    subs r0, #1
    str r0, [r11, #D_POLL]
    movs r0, #0
    pop {r4, pc}
1:  ldr r3, [r11, #C_SCAN0]         @ path 1's NAM position (the static census, no lock): none -> SEL kept
    blx r3
    movs r4, r0
    beq 9f
    bl core_enter
    cmp r0, #0
    bne 9f                          @ the core busy: SEL kept, the poll stays due
    mov r1, r4
    ldr r3, [r11, #C_GETM]
    blx r3                          @ path 1's Model, or -1
    mov r4, r0
    bl core_leave
    cmp r4, #0
    blt 9f                          @ a refused read: SEL kept, due
    subs r0, r4, #LO
    cmp r0, #(HI - LO)
    it hi
    movhi r4, #0                    @ outside LO..HI: 0 (the built-in table)
    str r4, [r10, #SB_SEL]
    movs r0, #(MODEL_POLL - 1)
    str r0, [r11, #D_POLL]
.if LITE
    movs r0, #2                     @ LITE: 2 = the Model read; 1 = due, nothing read (the feed may run)
    pop {r4, pc}
.endif
9:  movs r0, #1
    pop {r4, pc}
.endif

core_enter:                         @ -> r0 = 0 with the core mutex held (state 2, busy byte 0), else 1, nothing held
    push {r4, lr}
    ldr r0, =CORE_PTR
    ldr r4, [r0]
    cmp r4, #0
    beq 2f
    add r0, r4, #8
    ldr r3, =TRYLOCK
    blx r3
    cmp r0, #0
    bne 2f
    ldrb r0, [r4, #0x10]
    cmp r0, #2
    bne 1f
    ldr r0, =BUSY
    ldrb r0, [r0]
    cmp r0, #0
    bne 1f
    str r4, [r11, #D_CORE]
    movs r0, #0
    pop {r4, pc}
1:  add r0, r4, #8
    ldr r3, =MUNLOCK
    blx r3
2:  movs r0, #1
    pop {r4, pc}

core_leave:
    push {r4, lr}
    ldr r0, [r11, #D_CORE]
    adds r0, #8
    ldr r3, =MUNLOCK
    blx r3
    pop {r4, pc}

.if FULL
adopted:                            @ -> r0 = FN4's SHADOW bits 8..15 (non-zero: an adopted engine, the user's)
    ldr r0, [r11, #C_SHADOW]
    ldr r0, [r0]
    ubfx r0, r0, #8, #8
    bx lr

engine_ours:                        @ (core held) -> r0 = the engine's position when DSP 1 holds exactly our engine
    push {r4, r5, r6, lr}           @ (H3's predicate: Full on path 1, one engine block, not adopted, Model 3..5),
    ldr r3, [r11, #C_SCAN0]         @ else 0; r1 = its Model
    blx r3
    cmp r0, #0
    beq 1f
    ldr r3, [r11, #C_CENS1]
    blx r3
    cmp r0, #1
    bne 1f
    mov r4, r1
    bl adopted
    cmp r0, #0
    bne 1f
    mov r1, r4
    ldr r3, [r11, #C_GETM]
    blx r3
    mov r5, r0
    subs r0, #3
    cmp r0, #2
    bhi 1f
    mov r0, r4
    mov r1, r5
    pop {r4, r5, r6, pc}
1:  movs r0, #0
    pop {r4, r5, r6, pc}

copy_tpl:                           @ r4 = the template's words -> r5 = the merge buffer (13,495 words)
    mov r1, r4
    mov r2, r5
    movw r3, #TBL_WORDS
1:  ldr r0, [r1], #4
    str r0, [r2], #4
    subs r3, #1
    bne 1b
    bx lr

scatter:                            @ r5 = the merge buffer: the capture's raw values by the run table
    push {r4, r6, r7, lr}
    add r6, r11, #C_TABLES
    ldr r7, [r11, #C_NRUNS]
    ldr r1, =CAPBUF
1:  cmp r7, #0
    beq 3f
    ldr r0, [r6], #4
    uxth r2, r0
    lsrs r3, r0, #16
    add r2, r5, r2, lsl #2
2:  ldr r0, [r1], #4
    str r0, [r2], #4
    subs r3, #1
    bne 2b
    subs r7, #1
    b 1b
3:  pop {r4, r6, r7, pc}

verify_merge:                       @ r5 = the merge buffer -> r0 = 0, or the reason
    push {r4, r6, r7, lr}
    add r1, r5, #12
    movw r2, #(TBL_WORDS - 3)
    movs r0, #0
1:  ldr r3, [r1], #4
    add r0, r3
    subs r2, #1
    bne 1b
    ldr r3, [r5, #8]
    cmp r0, r3
    beq 2f
    movw r0, #R_W2
    b 6f
2:  ldr r7, [r11, #C_NRUNS]
    add r6, r11, #C_TABLES
    add r6, r6, r7, lsl #2          @ the rolling runs
    ldr r7, [r11, #C_NROLL]
    movs r4, #0                     @ the references' sum
3:  cmp r7, #0
    beq 5f
    ldr r0, [r6], #4
    ldr r12, [r6], #4               @ the reference's position
    uxth r1, r0
    lsrs r2, r0, #16
    add r1, r5, r1, lsl #2
    movs r0, #0
4:  ldr r3, [r1], #4
    add r0, r3
    subs r2, #1
    bne 4b
    ldr r3, [r5, r12, lsl #2]
    add r4, r3
    subs r7, #1
    cmp r0, r3
    beq 3b
    movw r0, #R_ROLL
    b 6f
5:  ldr r1, [r11, #C_WSUMPOS]
    ldr r3, [r5, r1, lsl #2]
    movw r0, #R_WSUM
    cmp r4, r3
    it eq
    moveq r0, #0
6:  pop {r4, r6, r7, pc}

@ rest_fill: r5 = the merge buffer, checked. Each layer's history is filled from an 8-word pattern of the table (one value a
@ channel). The capture brings the patterns of an all-zero history, from which a NAM swings for some 60 ms until it is at
@ rest: the pop of a model change. Here they become the values the history holds after a long silence: with no input every
@ layer's input is constant, so one pass through the layers finds them (u = the layer's input, z = its convolution, h = the
@ head's sum):  z = bias + (the sum of its taps) u;  z = 0.01 z where negative;  h += z;  u += the layer's 1x1 z.
@ W[2] (the table's sum) follows every word. The rest table after the rolling runs (nam_afb.tables): {the first bias's
@ position, the head pattern's}, then per layer {the taps' position, how many, the 1x1's position (0: the last layer), the
@ pattern's}, halfwords; a matrix is 8 columns of 8 words, a layer's bias 8 words after the one before. s0-s15, r0-r3, r12.
.equ REST_LAYERS, 23
.equ REST_MAX, 127 + 15               @ the exponent of 32768: a capture's resting values are some tens at most
rest_fill:
    push {r4, r6, r7, r8, r9, lr}
    sub sp, #96                     @ u[8], z[8], h[8]
    mov r0, sp
    movs r1, #0
    movs r2, #24
1:  str r1, [r0], #4
    subs r2, #1
    bne 1b
    add r6, r11, #C_TABLES
    ldr r0, [r11, #C_NRUNS]
    add r6, r6, r0, lsl #2
    ldr r0, [r11, #C_NROLL]
    add r6, r6, r0, lsl #3
    ldrh r8, [r6], #2
    add r8, r5, r8, lsl #2          @ the layer's bias
    ldrh r9, [r6], #2
    movs r7, #REST_LAYERS
2:  ldrh r1, [r6, #6]
    mov r0, sp
    bl rest_put                     @ the layer's pattern := u
    add r2, sp, #32
    vldmia r8!, {s8-s15}            @ z := the bias
    vstmia r2, {s8-s15}
    ldrh r0, [r6]
    add r0, r5, r0, lsl #2
    ldrh r4, [r6, #2]
3:  mov r1, sp
    bl rest_mat                     @ z += a tap's matrix x u
    subs r4, #1
    bne 3b
    add r0, sp, #32
    add r1, sp, #64
    movs r3, #8
    vldr s2, rest_slope
4:  vldr s0, [r0]
    vcmp.f32 s0, #0.0
    vmrs APSR_nzcv, fpscr
    it lt
    vmullt.f32 s0, s0, s2
    vstmia r0!, {s0}
    vldr s1, [r1]
    vadd.f32 s1, s1, s0
    vstmia r1!, {s1}
    subs r3, #1
    bne 4b
    ldrh r0, [r6, #4]
    cbz r0, 5f
    add r0, r5, r0, lsl #2
    add r1, sp, #32
    mov r2, sp
    bl rest_mat                     @ u += the 1x1 x z
    adds r6, #8
    subs r7, #1
    bne 2b
5:  mov r1, r9
    add r0, sp, #64
    bl rest_put                     @ the head's pattern := h
    add sp, #96
    pop {r4, r6, r7, r8, r9, pc}

rest_mat:                           @ [r2] += the 8 columns at r0 (left after them) x the 8 values at r1
    vldmia r2, {s8-s15}
    movs r3, #8
1:  vldmia r1!, {s0}
    vldmia r0!, {s4-s7}
    vmla.f32 s8, s4, s0
    vmla.f32 s9, s5, s0
    vmla.f32 s10, s6, s0
    vmla.f32 s11, s7, s0
    vldmia r0!, {s4-s7}
    vmla.f32 s12, s4, s0
    vmla.f32 s13, s5, s0
    vmla.f32 s14, s6, s0
    vmla.f32 s15, s7, s0
    subs r3, #1
    bne 1b
    vstmia r2, {s8-s15}
    bx lr

rest_put:                           @ 8 words from r0 to the table's position r1, W[2] with them
    push {r4, lr}
    add r1, r5, r1, lsl #2
    ldr r12, [r5, #8]
    movs r4, #8
1:  ldr r2, [r0], #4
    ldr r3, [r1], #4
    ubfx lr, r2, #23, #8
    cmp lr, #REST_MAX               @ too large to be a resting value (or not a number): the word stays as it came
    bhi 2f
    str r2, [r1, #-4]
    subs r2, r2, r3
    add r12, r12, r2
2:  subs r4, #1
    bne 1b
    str r12, [r5, #8]
    pop {r4, pc}
.balign 4
rest_slope:
    .word 0x3C23D70A                @ 0.01, the activation's slope below 0
.endif

afb_sread:                          @ (stream, buf, n) -> n: dspCtl_sendStream's read (pieces of up to 0x200 bytes)
    push {r4, lr}
    ldr r3, [r0, #8]                @ bytes left
    cmp r2, r3
    it hi
    movhi r2, r3
    mov r4, r2
    ldr r3, [r0, #4]                @ the source
    lsrs r12, r2, #2
1:  cmp r12, #0
    beq 2f
    ldr r2, [r3], #4
    str r2, [r1], #4
    subs r12, #1
    b 1b
2:  ands r12, r4, #3
3:  cmp r12, #0
    beq 4f
    ldrb r2, [r3], #1
    strb r2, [r1], #1
    subs r12, #1
    b 3b
4:  str r3, [r0, #4]
    ldr r2, [r0, #8]
    subs r2, r2, r4
    str r2, [r0, #8]
    mov r0, r4
    pop {r4, pc}


afb_name:
    .asciz "nam_afb"
.ltorg
.balign 4
.if FULL
afb_data:                           @ the module's run-time words (afb_init writes them all)
    .space D_SIZE
afb_cfg:                            @ the build's words (nam_afb.build), then the tables
    .space C_TABLES - D_SIZE
afb_tables:
.else
afb_ncinit:                         @ the build's word: nc_init | 1 (nam_afb.build_host)
    .word 0
afb_data:                           @ the host's run-time words (afb_init writes them all)
    .space D_SIZE
afb_end:
.endif
