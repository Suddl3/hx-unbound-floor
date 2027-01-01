@ ir_filter.s: on the Floor, knob 1 of an IR block steps only through IR slots, and knob 1 of a NAM block only through
@ NAM captures (env NAM_IR_FILTER=1, ir_filter.py).
@
@ if_cls holds a class per User IR slot: 0 empty, 1 an IR, 2 a NAM capture, 3 a NAM Pedal model. if_send keeps it: the
@ DSP send veneer (0x281567b0, ldr.w pc,[pc] with its word at 0x281567b4) names if_send instead of the kernel's send.
@ Every User IR reaches the DSPs as message 0xf0 {6, buffer} (at boot and on every import; buffer = {n*ch+3, slot, n,
@ ch, samples}) and every clear as 0xf1 {2, slot}, so if_send reads the slot and the capture header there, then goes on
@ to the kernel's send with r0-r3 and lr as they came. A NAM capture starts 0.5, -0.5, 3.0 (tools/nam2ir.py) and a NAM
@ Pedal model the same with word 4 = 627/1024 (nam_pedal.py).
@
@ if_step replaces the window 0x2814ae30 (add r1,sp,#0x4c; mov r0,sb; bl 0x28122a48: the parameter step of a knob
@ turn, in 0x2814ad70) by a jump. It does those, then for the slot knob of an IR block (category 15: index 0, or index
@ 6 of a Dual IR) or of a NAM block (category 12, a preset id from if_pids / if_pedal, index 0) moves the new value on,
@ in the direction of the turn, to the next slot of the block's class; with none that way (a fast turn, past the last
@ one) it goes back to the last slot of the class the turn jumped over; with none there either the value stays. The stock
@ code then stores the value and loads it as before. HX Edit and preset loads set the value elsewhere: not filtered.
@
@ if_assign / if_assign1 replace the 8-byte stubs 0x28148a84 / 0x28148a8c (movs r3,#0 / #1; b.w 0x28148908; nop) the
@ model choices go through (the model browser, the joystick on a selected block, the inspector's restore default, the
@ editor's set-model command; not preset loads, not snapshots, not favourites' own path). After the stock
@ assignment it adjusts knob 1 (and a Dual IR's second IR, index 6) with a step of 0 through the knob's own path (0x2814b134), and if_step, seeing a step
@ of 0, settles the slot: when it is not of the block's class, the first slot of the class (from 1 up); with none
@ of the class on the unit, the first empty slot (silent: never one of the other kind, so an IR block never plays a
@ NAM capture as an IR); with no empty slot either it stays. So a new IR block starts on the first IR and a new NAM
@ block on the first NAM capture. Blocks of other kinds see a step of 0 too: knob 1 stays exact (the stock step rounds it).
@ A knob turn with no slot of the class that way nor jumped over leaves the value as it is.
@ Global Settings > Unbound "IR / Slot Filter" (settings.py, ID 61) switches the knob rule and the settle: Off
@ (value 0) leaves both stock, the NAM Full block's knob too; any other value is On. if_send keeps the class table
@ either way.
@ The NAM Full block (if_full, its preset id; if_sb, the captures store's state block: both 0 unless the build sets
@ them) is never filtered by these classes: its Model (index 0) is a store number 1..NCAP, and its knob steps only
@ through the numbers that hold a capture, read lock-free from the store's name cache (if_sb + T_OFF, an entry of
@ 1 << T_SHIFT bytes per number; filled: the word's top byte T_TAG and bit 0 set, i.e. a named capture or one without a
@ name). A turn moves on to the next filled number that way, else to the last one it jumped over, or stays; a step of 0 (the settle) keeps a filled number
@ and else takes the first filled one, or stays when there is none. Until the store's boot init has written the state
@ block (SB_MAGIC_V) and the cache holds every number of the mount (SB_TREADY), the Full's knob steps as stock.
@ No card access, no store call, no lock: one aligned word per number tried.
@ Position independent: the build places it anywhere in RAM and writes if_pids / if_pedal / if_on (and if_full /
@ if_sb).
@
@ The NAM_STORE_LITE variant (LITE 1; ir_filter.py assembles it as m4/ir_filter_lite.bin): the store holds Full, Lite
@ and Pedal captures, and the name cache's state byte carries the kind and the layer class (nam_store.TITLE_KIND_SHIFT /
@ TITLE_CLASS_SHIFT: state | (kind - 1) << 2 | class << 4, class 0 original, 1 = Lite 16, 2 = Lite 14). Every NAM block
@ the store serves is then in if_ktab (the build writes it: 8 entries of {pid u16, kind u8, class mask u8}, a pid of 0
@ ends it; if_pedal / if_full / if_pids are not there) and its knob steps only through numbers that hold a capture of
@ its kind whose class bit is in the entry's mask (bit c = class c; a Full: kind 1; the Lite blocks: kind 2 with the
@ block's own class only; a Pedal: kind 3), also with a step of 0 (the settle). A pid that is not in the table is not
@ filtered. IR blocks keep the slot classes.
@ In this variant the switch is the IR blocks' only (Nick, 2026-12-22): a block in if_ktab is filtered and settled whatever
@ it says; Off leaves an IR block's knob and a new IR block's slot stock (a model assignment still makes its step of 0,
@ which then changes nothing). With no number that way a turn goes back to the last one it jumped over, else stays on its number. A number whose entry
@ is not read yet (no tag) counts as not held, so a turn never lands on a number nobody knows: while the first read of a
@ mount runs it reaches the numbers read so far, or stays; numbers of an earlier read keep counting until they are read
@ again. Before the store's boot init a turn stays. A step of 0 changes nothing until the cache holds every number
@ (SB_TREADY): a capture not read yet is not taken for a missing one.
.syntax unified
.thumb

.ifndef LITE
.equ LITE, 0
.endif

.equ KERNEL_SEND, 0x1000dfa1        @ the veneer's stock target
.equ STEP_FN, 0x28122a49            @ the stock parameter step (its stack arguments stay in the caller's frame)
.equ STEP_RET, 0x2814ae39           @ after the window
.equ NAM_W0, 0x3f000000             @ 0.5
.equ NAM_W1, 0xbf000000             @ -0.5
.equ NAM_W2, 0x40400000             @ 3.0
.equ PEDAL_W4, 0x3f1cc000           @ 627 / 1024
.equ ASSIGN_BODY, 0x28148909        @ the model assignment's body (the stub at 0x28148a84 enters it with r3 = 0)
.equ CORE_ADJUST, 0x2814b135        @ the knob's parameter adjust (ctx, block, query, delta; [sp] accel)
.equ BLOCK_DESC, 0x28148ccd         @ a block's description (ctx, block, out)
.equ CORE_REST, 0x28147dd1          @ 0x28147dc8 after its first 8 bytes
.equ CORE7_REST, 0x28147e9d         @ 0x28147e94 after its first 8 bytes
.equ SAVED, 20                      @ push {r0, r4-r7} in if_step: the caller's frame is at sp + SAVED
.equ F_DELTA, 0x1c                  @ the caller's frame: the step (its r3 argument)
.equ F_OLD, 0x34                    @ the current value
.equ F_NEW, 0x3c                    @ the new value (the step's output)
.equ F_PID, 0x80                    @ the block's preset id
.equ F_CAT, 0x88                    @ its category
.equ F_SUB, 0x89                    @ its subcategory
.equ SB_MAGIC_V, 0x43364E46         @ the store's state block: word 0 once its boot init ran ("FN6C", nam_store.FN6C_MAGIC)
.equ SB_TREADY, 0x5C                @ 1 once the name cache holds every number of the mount (nam_store.SB_OFF)
.equ T_OFF, 0x36000                 @ the name cache from the state block (nam_store.TITLE_OFF)
.equ T_SHIFT, 6                     @ its entry size, 64 B (nam_store.TITLE_ENTRY)
.equ T_TAG, 0x4E                    @ an entry word's top byte once read (nam_store.TITLE_TAG)
.equ T_KSHIFT, 2                    @ the state byte's kind - 1 field, 2 bits (nam_store.TITLE_KIND_SHIFT)
.equ T_CSHIFT, 4                    @ its layer class field, 2 bits (nam_store.TITLE_CLASS_SHIFT)
.equ T_MASK, 63                     @ an entry's places mask byte: bit k, version place k OK (nam_store.TITLE_MASK)
.equ NCAP, 128                      @ store numbers 1..NCAP (nam_store.NCAP)

    .text
    .align 2
if_send:                            @ r0 dsp, r1 message id, r2 -> value {u8 tag, -, -, -, u32}
    cmp r1, #0xf0
    beq if_load
    cmp r1, #0xf1
    beq if_clear
if_go:
    ldr pc, =KERNEL_SEND

if_load:
    push {r0-r3}
    ldrb r3, [r2]
    cmp r3, #6                      @ a blob
    bne if_done
    ldr r3, [r2, #4]                @ the IR buffer
    ldr r0, [r3, #4]                @ its slot (0-based)
    cmp r0, #128
    bhs if_done
    adds r3, #16                    @ sample 0
    movs r1, #1                     @ an IR, unless the NAM header is there
    ldr r2, [r3]
    ldr r12, =NAM_W0
    cmp r2, r12
    bne if_store
    ldr r2, [r3, #4]
    ldr r12, =NAM_W1
    cmp r2, r12
    bne if_store
    ldr r2, [r3, #8]
    ldr r12, =NAM_W2
    cmp r2, r12
    bne if_store
    movs r1, #2                     @ a NAM capture
    ldr r2, [r3, #16]
    ldr r12, =PEDAL_W4
    cmp r2, r12
    bne if_store
    movs r1, #3                     @ a NAM Pedal model
if_store:
    adr r2, if_cls
    strb r1, [r2, r0]
if_done:
    pop {r0-r3}
    b if_go

if_clear:
    push {r0-r3}
    ldrb r3, [r2]
    cmp r3, #2                      @ an int: the slot (0-based)
    bne if_done
    ldr r0, [r2, #4]
    cmp r0, #128
    bhs if_done
    movs r1, #0
    b if_store

if_step:                            @ jumped to from 0x2814ae30; sp is the caller's frame, r4 its query, sb the meta context
    add r1, sp, #0x4c               @ the window's instructions
    mov r0, r9
    ldr r12, =STEP_FN
    blx r12                         @ the stock step
    cmp r0, #0
    blt if_back
.ifeq LITE
    bl if_value                     @ the switch Off: the step stays stock
    cmp r12, #0
    beq if_back
.endif
    ldr r1, [sp, #F_DELTA]
    cbnz r1, if_moved
    ldr r1, [sp, #F_OLD]            @ a step of 0: the value as it was, not rounded to its display step
    str r1, [sp, #F_NEW]
if_moved:
    push {r0, r4-r7}
    ldrb r5, [r4, #5]               @ the parameter index (query + 4, read by bytes as the caller does)
    ldrb r6, [r4, #6]
    orrs r5, r6
    ldrb r6, [r4, #7]
    orrs r5, r6
    bne if_keep
    ldrb r5, [r4, #4]
    ldrb r6, [sp, #SAVED + F_CAT]
    movs r7, #1                     @ an IR block wants IR slots
    cmp r6, #15
    bne if_amp
    cbz r5, if_filter               @ the IR (Single, or a Dual's first)
    cmp r5, #6
    bne if_keep
    ldrb r6, [sp, #SAVED + F_SUB]
    cmp r6, #1                      @ a Dual IR's second IR
    beq if_filter
    b if_keep
if_amp:
    cmp r6, #12
    bne if_keep
    cmp r5, #0
    bne if_keep
    ldrh r6, [sp, #SAVED + F_PID]
.if LITE
    adr r2, if_ktab
if_kscan:
    ldrh r5, [r2]
    cbz r5, if_keep                 @ not a block the store serves: not filtered
    cmp r6, r5
    beq if_kfound
    adds r2, #4
    b if_kscan
if_kfound:
    ldrb r7, [r2, #2]               @ the kind (1..3) -> the state byte's kind - 1 field
    subs r7, #1
    ldrb r3, [r2, #3]               @ the class mask
    b if_fstep
.else
    adr r2, if_pedal
    ldrh r5, [r2, #2]               @ if_full
    cbz r5, 1f
    cmp r6, r5
    beq if_fstep                    @ the NAM Full block: store numbers that hold a capture
1:  ldrh r5, [r2]
    movs r7, #3                     @ the NAM Pedal block wants pedal models
    cbz r5, if_nam
    cmp r6, r5
    beq if_filter
if_nam:
    adr r2, if_pids
    movs r7, #2                     @ a NAM block wants NAM captures
if_pid:
    ldrh r5, [r2], #2
    cbz r5, if_keep
    cmp r6, r5
    beq if_filter
    b if_pid
.endif

if_filter:                          @ r7: the class wanted
.if LITE
    bl if_value                     @ the switch Off: an IR block's step stays stock (a NAM block never comes here)
    cmp r12, #0
    beq if_keep
.endif
    movs r3, #0                     @ (r3 = 1 when settling; set before the compare: movs sets the flags)
    movs r4, #1                     @ upwards (a turn down: if_turn)
    ldr r5, [sp, #SAVED + F_NEW]
    ldr r6, [sp, #SAVED + F_OLD]
    cmp r5, r6
    bne if_turn
    ldr r1, [sp, #SAVED + F_DELTA]  @ no change: only a step of 0 (if_assign's settle) goes on
    cmp r1, #0
    bne if_keep
    adr r0, if_cls
    subs r2, r6, #1
    cmp r2, #128
    bhs if_first                    @ (0 or out of range: not a slot)
    ldrb r1, [r0, r2]
    cmp r1, r7
    beq if_keep                     @ already on a slot of its class
if_first:
    movs r5, #1                     @ from slot 1 upwards to the first of its class
    movs r3, #1                     @ (settling: with none of its class, an empty slot, never one of the other kind)
    b if_scan
if_turn:
    bgt 1f
    negs r4, r4                     @ the turn's direction: down
1:  adr r0, if_cls
if_scan:                            @ r5 the slot tried, r4 the direction, r6 the value to keep when none is found
    cmp r5, #1
    blt if_none
    cmp r5, #128
    bgt if_none
    adds r2, r0, r5
    ldrb r1, [r2, #-1]
    cmp r1, r7
    beq if_found
    adds r5, r5, r4
    b if_scan
if_none:
    cbz r3, if_passed               @ a turn with none that way: the last one it jumped over
    cbz r7, if_stay                 @ settling, and no empty slot either: stays
    movs r7, #0                     @ settling with none of its class: the first empty slot (silent)
    movs r5, #1
    b if_scan
if_stay:
    mov r5, r6
if_found:
    str r5, [sp, #SAVED + F_NEW]
if_keep:
    pop {r0, r4-r7}
if_back:
    ldr pc, =STEP_RET
if_passed:                          @ back from where the turn landed; at the old value: none, it stays
    ldr r5, [sp, #SAVED + F_NEW]
1:  subs r5, r5, r4
    cmp r5, r6
    beq if_found
    subs r2, r5, #1
    cmp r2, #128
    bhs 1b                          @ (not a slot)
    ldrb r1, [r0, r2]
    cmp r1, r7
    bne 1b
    b if_found

if_fstep:                           @ a served block's Model (Full store: the NAM Full's; .if LITE: every if_ktab entry's, by its kind and
                                    @ class mask): the store numbers that hold a capture of its kind (the name cache)
    adr r0, if_sb
    ldr r0, [r0]                    @ the store's state block (0: none in this build)
    cmp r0, #0
    beq if_keep
    movs r4, #1                     @ upwards (a turn down: 2 below)
.if LITE
    ldr r5, [sp, #SAVED + F_NEW]
    ldr r6, [sp, #SAVED + F_OLD]
.endif
    ldr r1, [r0]
    ldr r2, =SB_MAGIC_V
    cmp r1, r2
.if LITE
    bne if_stay                     @ the store's boot init never ran: no number is known to hold a capture
    ldr r1, [r0, #SB_TREADY]
    add.w r0, r0, #T_OFF            @ the name cache: entry n - 1 for number n
    cmp r5, r6
    bne 2f                          @ a turn: by the entries read so far
    cmp r1, #0
    beq if_keep                     @ the settle waits for every number of the mount
.else
    bne if_keep                     @ the store's boot init never ran: stock stepping
    ldr r1, [r0, #SB_TREADY]
    cmp r1, #0
    beq if_keep                     @ the cache does not hold every number of the mount yet: stock stepping
    add.w r0, r0, #T_OFF            @ the name cache: entry n - 1 for number n
    ldr r5, [sp, #SAVED + F_NEW]
    ldr r6, [sp, #SAVED + F_OLD]
    cmp r5, r6
    bne 2f
.endif
    ldr r1, [sp, #SAVED + F_DELTA]  @ no change: only a step of 0 (the settle) goes on
    cmp r1, #0
    bne if_keep
    subs r2, r6, #1
    cmp r2, #NCAP
    bhs 1f                          @ (not a store number)
    bl if_okn
    bne if_keep                     @ already on a number that holds a capture of its kind
1:  movs r5, #1                     @ from number 1 upwards to the first that holds a capture
    b 3f
2:  bgt 3f
    negs r4, r4                     @ the turn's direction: down
3:  cmp r5, #1                      @ r5 the number tried, r4 the direction, r6 the value kept when none is found
    blt 5f
    cmp r5, #NCAP
    bgt 5f
    subs r2, r5, #1
    bl if_okn
    bne if_found                    @ a capture of the block's kind (named or without a name; .if LITE: in its classes)
4:  adds r5, r5, r4
    b 3b
5:  ldr r5, [sp, #SAVED + F_NEW]    @ none that way: back from where the turn landed to the last one it jumped over
    cmp r5, r6
    beq if_stay                     @ (a settle: it stays)
6:  subs r5, r5, r4
    cmp r5, r6
    beq if_found                    @ at the old value: it stays
    subs r2, r5, #1
    cmp r2, #NCAP
    bhs 6b                          @ (not a store number)
    bl if_okn
    beq 6b
    b if_found
.if LITE
if_okn:                             @ r0 the name cache, r2 the entry (0-based), r7 kind - 1, r3 the class mask
    add.w r12, r0, r2, lsl #T_SHIFT @ -> NE when the entry holds a capture of that kind in a class of the mask, or its
    ldr r1, [r12]                   @ places mask a version of the block's own (a Lite block's class c is
    lsrs r2, r1, #24                @ place c + 1, a Pedal's place 4; a Full plays no version yet)
    cmp r2, #T_TAG
    bne 1f
    lsls r2, r1, #31                @ state bit 0: a named capture or one without a name (EMPTY has none)
    bpl 2f
    ubfx r2, r1, #T_KSHIFT, #2
    cmp r2, r7
    bne 2f
    ubfx r2, r1, #T_CSHIFT, #2
    lsr.w r2, r3, r2                @ the class bit (class 3 reaches the mask's bit 3: never set)
    ands r2, r2, #1                 @ (r1 stays the word: the check after the mask)
    it ne
    bxne lr
2:  ldrb r2, [r12, #T_MASK]
    dmb sy
    ldr.w r12, [r12]                @ the word again: changed meanwhile, the mask is not that entry's -> not filled
    cmp r12, r1
    bne 1f
    mov r1, r2
    cmp r7, #1
    beq 3f
    cmp r7, #2
    bne 1f
    ands r1, r1, #(1 << 4)          @ a Pedal: place 4
    bx lr
3:  lsrs r1, r1, #1                 @ a Lite block: places 1..3, its classes
    ands r1, r3
    bx lr
.else
if_okn:                             @ r0 the name cache, r2 the entry (0-based) -> NE when the entry holds a capture
    lsls r2, r2, #T_SHIFT
    ldr r1, [r0, r2]
    lsrs r2, r1, #24
    cmp r2, #T_TAG                  @ (a word without the tag: not read yet)
    bne 1f
    lsls r1, r1, #31                @ state bit 0: a named capture or one without a name (EMPTY has none)
    bpl 1f
    movs r1, #1
    bx lr
.endif
1:  movs r1, #0
    bx lr

if_assign:                          @ replaces the stub 0x28148a84 (movs r3,#0; b.w the body): (ctx, block, model)
    movs r3, #0
    b if_assign_any
if_assign1:                         @ replaces its twin 0x28148a8c (movs r3,#1; b.w the body): the joystick on a
    movs r3, #1                     @ selected block (app.c) and the editor's set-model command
if_assign_any:
    push {r0, r1, r4, lr}
    ldr r12, =ASSIGN_BODY
    blx r12                         @ the model goes on the block as before
if_settle:                          @ r0 the assignment's result; the stack: ctx, block, r4, the caller's lr
    mov r4, r0
    cmp r0, #0
    blt if_assigned
.ifeq LITE
    bl if_value                     @ the switch Off: no settle, the assignment stays stock
    cmp r12, #0
    beq if_assigned
.endif
    movs r2, #0
    ldrd r0, r1, [sp]               @ ctx, block (pushed)
    bl if_adjust                    @ knob 1
    sub sp, #56                     @ the block's description (0x34 bytes: its category at +12, its subcategory at +13)
    ldrd r0, r1, [sp, #56]
    mov r2, sp
    ldr r12, =BLOCK_DESC
    blx r12
    ldrh r2, [sp, #12]
    add sp, #56
    cmp r0, #0
    blt if_assigned
    movw r0, #(1 << 8 | 15)
    cmp r2, r0
    bne if_assigned
    movs r2, #6                     @ a Dual IR: its second IR too
    ldrd r0, r1, [sp]
    bl if_adjust
if_assigned:
    mov r0, r4
    add sp, #8
    pop {r4, pc}

if_adjust:                          @ (ctx, block, parameter index): a step of 0, so that if_step settles the slot on the
    push {r4, lr}                   @ block's class, as a knob turn: stored, loaded to the DSP, shown (other blocks: no change)
    sub sp, #24                     @ [sp] accel; sp+8: the query {-2: the block's model, the index, 0}
    str r2, [sp, #12]
    movs r3, #0
    str r3, [sp, #16]
    mvn r2, #1
    str r2, [sp, #8]
    movs r2, #1
    str r2, [sp]
    add r2, sp, #8
    ldr r12, =CORE_ADJUST
    blx r12
    add sp, #24
    pop {r4, pc}

@ The core's own assignments, which favourites, the joystick's favourites mode and the editor's parameter commands call
@ directly: their first 8 bytes become a jump here, which replays them with lr = the settle, then runs the rest.
if_core:                            @ 0x28147dc8 (ctx, block, model)
    push {r0, r1, r4, lr}
    adr r12, if_core_back
    orr lr, r12, #1
    push {r4, r5, r6, r7, lr}       @ its first 8 bytes
    sub sp, #0x14
    movs r3, #0
    mov r4, r0
    ldr pc, =CORE_REST
if_core_back:
    b if_settle

if_core7:                           @ 0x28147e94 (ctx, block, model): the same for block kind 7
    push {r0, r1, r4, lr}
    adr r12, if_core_back
    orr lr, r12, #1
    push.w {r4, r5, r6, r7, r8, lr} @ its first 8 bytes
    sub sp, #0x20
    movs r7, #0
    ldr pc, =CORE7_REST

if_value:                           @ -> r12 the switch's value: its field of the pack word (settings.py), decoded here
    push {r0, r1, lr}               @ with a plain load (no lock: the hooks run inside the stock knob and model code);
    ldr r12, if_on                  @ a word without the pack magic, or a value past max, reads as the default. Every
    ldr r12, [r12]                  @ other register kept
    adr r1, if_fld
    lsrs r0, r12, #27
    cmp r0, #0xa
    bne 1f
    ldrb r0, [r1, #0]
    lsr r12, r12, r0
    ldrb r0, [r1, #1]
    and r12, r12, r0
    ldrb r0, [r1, #2]
    eor r12, r12, r0
    ldrb r0, [r1, #3]
    add r12, r12, r0
    ldrb r0, [r1, #4]
    cmp r12, r0
    bls 2f
1:  ldrb r12, [r1, #5]
2:  pop {r0, r1, pc}

    .ltorg
    .align 2
if_on:
    .word 0                         @ the address of its pack word's value (the build writes it, from settings.py)
if_fld:
    .byte 0, 0, 0, 0, 0, 0          @ its field: lsb, mask, default - min, min, max, default (the build writes them)
    .align 2
.if LITE
if_ktab:
    .space 32                       @ the store's NAM blocks: 8 x {pid u16, kind u8, class mask u8} (the build writes it)
.else
if_pedal:
    .hword 0                        @ the NAM Pedal block's preset id (the build writes it; 0: none)
if_full:
    .hword 0                        @ the NAM Full block's preset id (the build writes it with if_sb; 0: none)
if_pids:
    .hword 0, 0, 0, 0, 0, 0, 0, 0   @ the NAM capture blocks' preset ids (the build writes them; 0 ends the list)
.endif
if_sb:
    .word 0                         @ the captures store's state block (the build writes it with if_full; 0: none)
    .align 2
if_cls:
    .space 128                      @ per User IR slot (0-based): 0 empty, 1 IR, 2 NAM capture, 3 NAM Pedal model
