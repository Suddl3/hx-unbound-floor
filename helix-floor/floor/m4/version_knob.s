@ version_knob.s: the Model knob's lock and the version keep of NAM blocks (env NAM_VERSION_KNOB=1, version_knob.py).
@
@ Two knobs (the layout: Model on page 1, Version alone on page 2):
@   Model   knob 1 on the first page of a NAM block (A2 Lite, Lite 16, Lite 14, A2 Full, Pedal) is the stock Model
@           knob: a turn changes the amp, press-and-turn is the stock per-snapshot assign ("[9]"), hold stays stock.
@           A short press (a release before a third detent, the stock's own rule) toggles its lock, not the stock reset.
@           Locked: a turn and a press-and-turn change nothing; the value text reads with the lock mark (vk_lockmark,
@           the one place a padlock drawing can replace the text "LOCK ").
@           The lock is RAM only: every block selection (a preset load's too: the selection store) starts again from
@           Global Settings > Unbound "Model Knob / Lock" (Off, the default: unlocked; On: locked).
@   Version (step 2) knob 3 on the second page of a NAM A2 Lite / Lite 16 / Lite 14 block, a slot the stock leaves
@           empty (hidden): vk_slot draws it ("Version", the version's name, the slider at 0 / 0.5 / 1). A turn steps
@           the block to the next version that way (vk_step) that every Model number of the block has (each
@           snapshot's with snapshot control; vk_svers, from the store's RAM: vk_needs), stopping at the ends; none:
@           nothing happens; one twist, one step (vk_gate). A browser card to a version some of them lack is refused (T 39 7). A short press toggles its own lock (default: locked,
@           Global Settings > Unbound "Version Knob / Lock"); press-and-turn does nothing; locked, a turn does nothing
@           and a closed padlock is drawn right of its label. RAM only, from the setting at every selection.
@           The browser's NAM A2 Lite / Lite 16 / Lite 14 block-type cards on a block of that family (vk_assign) go
@           the same way: the type change keeps the capture number and the knob values (vk_keep), the block's
@           EXP / footswitch entries (v7) and each snapshot's values (v9); v8's guard refuses where that cannot be done
@           (vk_snapped's reasons; T 39).
@
@ Hooks (version_knob.py checks each against its stock bytes; no branch lands inside a window):
@ vk_key: the knob panel key listener's release table word for code 12 (0x280b0170, stock 0x280b01a3).
@ vk_turn: the first 8 bytes of the knob turn step 0x280ab060 (panel, knob, delta, r3: 1 = press-and-turn).
@ vk_sel: the first 8 bytes of the selection store 0x28105694 (replayed with the bl they cut).
@ vk_text8 / vk_text7: the 8-byte windows 0x280ad368 / 0x280ad4c4 of the knob draw (knob r4's value text); knob 1's
@   draws also run the keep's late restore and the v7 / v9 re-creation (vk_late, vk_erun).
@ vk_key3: the release table word for code 14 (knob 3; 0x280b0178, stock 0x280b01a3).
@ vk_slot: the page draw's bl at 0x280ae0f4 (an empty slot hidden: 0x280cde7c(slot, 0)).
@ vk_assign: the amp list's al_data old-assign word (al_assign's call for every folder entry that is not one of its
@   captures): a NAM A2 Lite / Lite 16 / Lite 14 block-type card from the browser on a block of that family goes
@   through vk_keep; everything else goes on to the old target as it came.
@ Position independent: the build writes vk_on / vk_fld (the setting), vk_anc (the folder's items) and vk_old.
.syntax unified
.thumb

.equ KEY_STOCK, 0x280b01a3          @ the release table's stock target for codes 12..17
.equ KEY_DONE, 0x280b0021           @ the listener's epilogue (add sp, #0x19c; pop)
.equ TURN_REST, 0x280ab069          @ 0x280ab060 after its first 8 bytes
.equ SEL_REST, 0x2810569f           @ 0x28105694 after its first 10 bytes (its bl replayed here)
.equ TEXT_RET, 0x280ad371           @ after the value text's bl (it sets the slider from [sp, #0xb0] next)
.equ PRESET_OBJ, 0x28114a1d         @ the current preset object (ctx)
.equ PRESET_IDX, 0x281ee64c         @ v9.1: the loaded preset's index (setlist x 128 + preset), stored by every preset
                                    @ load before it loads (fullnam_route.PRESET_IDX): a keep's preset identity
.equ SEL_BLOCK, 0x281043e9          @ the selected block (r0 -> its path byte)
.equ RESELECT, 0x281043ed           @ (block, path): the joystick's selection after its type change
.equ BLOCK_DESC, 0x28148ccd         @ (ctx, block, out 52 B) -> < 0 none; preset id at +1
.equ REDRAW, 0x280adca9             @ the knob panel's redraw (panel, 1)
.equ REDRAW_REST, 0x280adcad        @ it after its first instruction (vk_redraw)
.equ VALUE_TEXT, 0x280cde31         @ a knob's value text (knob, text)
.equ GET_PARAM, 0x2813aab9          @ (ctx, block, query, out): out byte 0 the type, bytes 1..4 the value
.equ DSP_FULL, 306                  @ ASSIGN1's result when the path's DSP has no room, negated (0x2813ed1a, dsp-edge 12-20)
.equ ASSIGN1, 0x28148a8d            @ the joystick's model assignment (ctx, block, key)
.equ ITEM_MODEL, 0x28134ed1         @ (an item's word +4, &u16) -> the model a key carries
.equ ENGINE, 0x2813c555             @ (ctx) -> the engine
.equ READY, 0x28137af1              @ () -> 0 when the engine takes no change
.equ CTX_OK, 0x2813c455             @ (ctx) -> 0 when not
.equ RESOLVE, 0x2813e18d            @ (engine, block, query word 0, out 8 B) -> < 0 when the block has no such model
.equ CTX_LOCK, 0x2813e63d           @ (ctx): the stock's lock around a parameter change
.equ CTX_UNLOCK, 0x2813e655
.equ SET_VALUE, 0x2813ba7d          @ (engine, block, query, value record {type, value}): the knob turn's set
.equ CORE_ADJUST, 0x2814b135        @ (ctx, block, query, step; [sp] accel): a knob turn's own path (ir_filter's settle)
.equ ID_OF, 0x2813d05d              @ (engine, resolved, out 0x50 B, &id): a parameter's id in the store (0x2814ad70's)
.equ STORE_SET, 0x28120ea5          @ (engine + 0x505c, id, 0, index; flag, &record, 1): the store's set (0x2814ad70's)
.equ REC_IN, 0x281439b5             @ (outer {type, value at +1}, out): the store's form {u8 type, pad, u32 at +4}
.equ MODEL_MIN, 1                   @ the Model numbers vk_set stores: Entry 4's Index range for the three Lite types is
.equ MODEL_MAX, 128                 @ 1..128 (version_knob.check_params), the store's numbers
.equ SEL_WORD, 0x281f2030           @ the selection the store writes: the block (word), its path (byte at +4)
.equ PANEL, 0x28185254              @ the knob panel's state (the listener's r5, the draw's panel)
.equ FOLDER_PTR, 0x281342e8         @ the NAM folder's list pointer (amp_list.s), its count at +0x130
.equ CNT_OFF, 0x130
.equ SB_MAGIC_V, 0x43364E46         @ the store's state block word 0 once its boot init ran (nam_store.FN6C_MAGIC)
.equ SB_DIRTY, 0x60                 @ 128 bits, bit n - 1: number n changed, its entry not read again yet (nam_store.SB_OFF)
.equ SB_IDLE_ST, 0x54               @ the store's mount: its low byte (nam_store.IDLE)
.equ IDLE_BLANK, 2                  @ the region was never written: no store on this unit, so no amp in it
.equ T_OFF, 0x36000                 @ the name cache (nam_store.TITLE_OFF), 64 B an entry
.equ T_SHIFT, 6
.equ T_TAG, 0x4E
.equ T_MASK, 63                     @ an entry's places mask byte: bit k, version place k OK (nam_store.TITLE_MASK)
.equ NCAP, 128
.equ AL_RET1, 0x280ca499            @ the browser's three calls of the assign stub (their return addresses)
.equ AL_RET2, 0x280caab3
.equ AL_RET3, 0x280cab8f
.equ AL_LR, 116                     @ al_assign's caller's lr in its frame: sub sp, #96 + 5 saved registers
.equ P_SHOWN, 0x00
.equ P_KIND, 0x60                   @ 0: a block's parameters
.equ P_PAGE, 0x62
.equ P_ARM, 0x80                    @ knob k pressed (+k)
.equ P_TURNS, 0x88                  @ turns while pressed (+k)
.equ P_HELD, 0x90                   @ another key held
.equ DESC, 0x34
.equ PG_SHOW, 28                   @ vk_pg's byte: the knobs stay on screen (vk_shown)
.equ S_AMP, 0
.equ S_LOCKED, 1
.equ NPARAM, 8                      @ the Lite-family blocks' parameters (version_knob.py checks Entry 4's tables)
.equ TRACE, 0x29f04000              @ the trace ring (1 KB to 0x29f04400): sdram-top between trace_send's log and
.equ TR_MAGIC, 0x52544b56           @ floor_sharc's control block; the v1 dumps show it untouched (the power-on 0x55 noise)
.equ TR_N, 63

    .text
    .align 2
@ ---- the press -------------------------------------------------------------------------------------------------------
vk_key:                             @ the listener: r2 the code (12), r4 the event, r5 the panel
    push {r0-r5, r12, lr}
    ldrb r0, [r5, #P_SHOWN]
    cmp r0, #0
    beq key_stock
    ldrb r0, [r5, #P_KIND]
    cmp r0, #0
    bne key_stock
    ldrb r0, [r5, #P_PAGE]
    cmp r0, #0
    bne key_stock
    ldrb r0, [r5, #P_ARM]
    cmp r0, #0
    beq key_stock
    ldrb r0, [r5, #P_HELD]
    cmp r0, #0
    bne key_stock
    bl vk_selkind                   @ r0 0 none, 1 Full / Pedal, 2 Lite family
    cmp r0, #0
    beq key_stock
    movs r0, #0                     @ ours: knob 1 disarmed, as the stock does after a release
    strb r0, [r5, #P_ARM]
    strb r0, [r5, #P_TURNS]         @ (still armed = at most two detents: a finger's slip, a press as the stock's)
    bl vk_now                       @ a short press: the lock toggles (Locked <-> Amp)
    eor r0, r0, #(S_LOCKED ^ S_AMP)
    bl vk_bind
    bl vk_now
    cmp r0, #S_LOCKED
    ite eq
    moveq r0, #1
    movne r0, #0
    adr r1, vk_bound
    strb r0, [r1, #3]               @ vk_padon (the press is on a NAM block's knob 1, first page)
    bl vk_padnow                    @ the padlock into (or out of) both frame buffers now: a toggle repaints nothing
    mov r0, r5
    movs r1, #1
    ldr r3, =REDRAW
    blx r3
key_done:
    pop {r0-r5, r12, lr}
    ldr pc, =KEY_DONE
key_stock:
    pop {r0-r5, r12, lr}
    ldr pc, =KEY_STOCK

@ ---- the turn --------------------------------------------------------------------------------------------------------
vk_turn:                            @ r0 the panel, r1 the knob, r2 the delta, r3 1 for press-and-turn
    cmp r1, #2
    beq.w vk_vturn                  @ knob 3: the Version knob's (step 2)
    cmp r1, #0
    bne turn_stock
    push {r0-r5, r12, lr}
    ldrb r4, [r0, #P_KIND]
    cmp r4, #0
    bne turn_go
    ldrb r4, [r0, #P_PAGE]
    cmp r4, #0
    bne turn_go
    bl vk_selkind
    cmp r0, #0
    beq turn_go
    bl vk_now
    cmp r0, #S_LOCKED
    bne turn_go                     @ unlocked: the stock turn and press-and-turn
turn_no:                            @ locked: neither a turn nor a press-and-turn
    pop {r0-r5, r12, lr}
    bx lr
turn_go:
    pop {r0-r5, r12, lr}
turn_stock:
    push.w {r4-r9, lr}
    mov r4, r0
    sub sp, #0x74
    ldr pc, =TURN_REST

@ ---- the selection store ---------------------------------------------------------------------------------------------
vk_sel:                             @ (r0 the block, r1 its path): the locks start again from the settings and the
    push {r3, r4, r5, lr}           @ number memory ends, unless the version step itself reselects (vk_busy: review 4,
    mov r4, r1                      @ the Model lock and its padlock survive the step's own reselect, as the Version
    mov r5, r0                      @ lock always did)
    mov r12, #0
    adr r3, vk_busy
    ldrb r3, [r3]
    cbz r3, 0f
    adr r3, vk_mem                  @ (review 5: and only the step's own block and path, vk_mem's; a selection of
    ldr r0, [r3]                    @ another block from another task inside the step starts the locks again)
    cmp r0, r5
    bne 0f
    ldrb r0, [r3, #4]
    cmp r0, r4
    beq 1f
0:  adr r3, vk_bound
    strb r12, [r3]
    strb r12, [r3, #3]              @ vk_padon: no padlock until the new block's knob 1 is drawn
    bl vk_vsel                      @ the Version lock likewise (r12 kept)
    adr r3, vk_mem
    strb r12, [r3, #5]
    adr r3, vk_pg                   @ and no page to put back (vk_rst)
    strb r12, [r3]
    strb r12, [r3, #PG_SHOW]
1:  adr r3, vk_pend                 @ T 0B: a selection store while a restore is pending (block, path, the flag);
    ldrb r3, [r3]                   @ none otherwise: the ring is written only around a version step
    cbz r3, 2f
    movs r0, #0x0b
    mov r1, r5
    mov r2, r4
    bl vk_tr
2:  bl vk_nsel                      @ another block: the notice ends
    ldr r12, =PRESET_OBJ
    blx r12
    ldr pc, =SEL_REST

@ ---- the knob draw ---------------------------------------------------------------------------------------------------
vk_text8:
    mov r1, r8
    b vk_text
vk_text7:
    mov r1, r7
vk_text:                            @ r1 the text, r4 the knob, r5 its block's descriptor; sp the draw's frame
    push {r1}
    bl vk_drawstate                 @ (knob 1's draws: the keep's late restore and the v7 / v9 re-creation); keeps r4, r5
    pop {r12}
text_set:
    mov r1, r12
    mov r0, r4
    ldr r3, =VALUE_TEXT
    blx r3
    ldr pc, =TEXT_RET

vk_drawstate:                       @ r4 the knob, r5 the descriptor; knob 1 on any page: the keep's late steps, the
    push {r4, lr}                   @ padlock's step put in front of the frame present; on a first page vk_padon set
                                    @ (r0-r3, r12)
    cmp r4, #0
    bne 1f
    bl vk_ndraw                     @ the notice's ends
    ldr r1, =PANEL
    ldrb r0, [r1, #P_KIND]
    cmp r0, #0
    bne 1f
    bl vk_pgdraw                    @ the page mark's ends (vk_rst)
    adr r0, vk_pg                   @ vk_after's own redraw: not one of the keep's draws
    ldrb r0, [r0, #3]
    cbnz r0, 2f
    bl vk_late                     @ a pending restore, once the new type shows (any page: the Version knob's step
    bl vk_erun                      @ leaves the panel on page 2, where knob 1 is Ch Vol); v7: armed controller entries
2:  ldr r1, =PANEL                  @ re-created (v9.1: in the draw the late restore ended)
    ldrb r0, [r1, #P_PAGE]
    cmp r0, #0
    bne 1f                          @ the Model's padlock: first page only
    ldr r0, [r5]                    @ the block's preset id: bytes 1..4
    lsrs r0, r0, #8
    ldrb r1, [r5, #4]
    orr r0, r0, r1, lsl #24
    bl vk_kind                      @ r0 kind, r1 place
    cmp r0, #0
    beq 0f
    bl vk_now
    cmp r0, #S_LOCKED
    ite eq
    moveq r0, #1
    movne r0, #0
0:  adr r1, vk_bound
    strb r0, [r1, #3]               @ vk_padon
1:  pop {r4, pc}

@ ---- the version step ------------------------------------------------------------------------------------------------
@ The selected Lite-family block to the next version that way (A2 Lite, Lite 16, Lite 14, stopping at the ends, only
@ versions vk_svers offers) through vk_keep, with the number memory, then selected again and redrawn. Step 1 has no
@ knob for it (nothing calls it on the unit; the tests do): step 2's Version knob on page 2 turns it.
@ frame: sp+0 the key (20 B), sp+20 get_param's out (12 B), sp+32 the query (12 B), sp+44 the path byte (4 B), sp+48
@ the descriptor (52 B), sp+100 the model (u16)
vk_step:                            @ r0 the delta (its sign)
    push {r4-r8, lr}
    sub sp, #104
    mov r8, r0
    movs r0, #0
    movs r1, #0
1:  str r0, [sp, r1]
    adds r1, #4
    cmp r1, #104
    blo 1b
    add r0, sp, #44
    ldr r3, =SEL_BLOCK
    blx r3
    mov r5, r0                      @ the block
    ldr r3, =PRESET_OBJ
    blx r3
    mov r4, r0                      @ ctx
    mov r1, r5
    add r2, sp, #48
    ldr r3, =BLOCK_DESC
    blx r3
    cmp r0, #0
    blt step_ret
    ldr r0, [sp, #48]
    lsrs r0, r0, #8
    ldrb r1, [sp, #52]
    orr r0, r0, r1, lsl #24
    bl vk_kind
    cmp r0, #2
    bne step_ret
    mov r6, r1                      @ the block's version
    bl vk_catch                     @ (the last step's values first, when its type landed since)
    mvn r0, #1                      @ its capture number: parameter 0
    str r0, [sp, #32]
    mov r0, r4
    mov r1, r5
    add r2, sp, #32
    add r3, sp, #20
    ldr r12, =GET_PARAM
    blx r12
    cmp r0, #0
    blt step_ret
    ldr r0, [sp, #20]
    lsrs r0, r0, #8
    ldrb r1, [sp, #24]
    orr r0, r0, r1, lsl #24
    bl vk_svers                     @ -> the versions every Model number of the block has
    mov r7, r0
    bl vk_present                   @ the versions this image has a folder item for
    and r7, r7, r0
    adr r1, vk_nall                 @ those, and none refused yet
    strb r0, [r1]
    movs r2, #0
    strb r2, [r1, #1]
2:  cmp r8, #0                      @ the next version that way with its bit, or none
    blt 3f
    beq step_ret
    adds r6, #1
    cmp r6, #2
    bhi step_why
    b 4f
3:  subs r6, #1
    bmi step_why
4:  lsr r0, r7, r6
    lsls r0, r0, #31
    bne step_go
    adr r1, vk_nall                 @ one some Model number lacks (the playing snapshot's too): the nearest is the notice's
    ldrb r0, [r1, #1]
    cmp r0, #0
    bne 2b
    ldrb r0, [r1]
    lsr r0, r0, r6
    lsls r0, r0, #31
    beq 2b
    mov r0, r6
    bl vk_slack
    cmp r0, #0
    beq 2b                          @ (no per-snapshot Model and only the amp now lacks it: nobody to name)
    adds r0, r6, #1
    adr r1, vk_nall
    strb r0, [r1, #1]
    b 2b
step_why:                           @ none that way: the notice, when the snapshots refused one
    adr r1, vk_nall
    ldrb r0, [r1, #1]
    cmp r0, #0
    beq step_ret
    subs r0, #1
    bl vk_notice
    b step_ret
step_go:
    adr r0, vk_anc                  @ the key, as the joystick makes it: {0, model u16, 0, 0, -1 x 4}
    ldr r0, [r0, r6, lsl #2]
    ldr r0, [r0, #4]
    add r1, sp, #100
    ldr r3, =ITEM_MODEL
    blx r3
    cmp r0, #0
    blt step_ret
    ldrh r0, [sp, #100]
    strb r0, [sp, #1]
    lsrs r0, r0, #8
    strb r0, [sp, #2]
    mvn r0, #0
    strb r0, [sp, #5]
    strb r0, [sp, #6]
    strb r0, [sp, #7]
    strb r0, [sp, #8]
    bl vk_held                      @ vk_keep refuses this one: the number memory stays as it is
    cmp r0, #0
    bne 7f
    adr r0, vk_mem                  @ the number memory: this block's number from before its first step, kept while
    ldrb r1, [r0, #5]               @ the block stays selected and its number is the one the last step left (else
    cbz r1, 6f                      @ the number now starts it again)
    ldr r1, [r0]
    cmp r1, r5
    bne 6f
    ldrb r1, [r0, #4]
    ldrb r2, [sp, #44]
    cmp r1, r2
    bne 6f
    movs r2, #4
5:  add r1, r0, #16
    ldrb r1, [r1, r2]
    add r3, sp, #20
    ldrb r3, [r3, r2]
    cmp r1, r3
    bne 6f
    subs r2, #1
    bpl 5b
    b 7f
6:  str r5, [r0]
    ldrb r1, [sp, #44]
    strb r1, [r0, #4]
    movs r1, #1
    strb r1, [r0, #5]
    movs r2, #4
8:  add r3, sp, #20
    ldrb r1, [r3, r2]
    add r3, r0, #8
    strb r1, [r3, r2]
    subs r2, #1
    bpl 8b
7:  adr r0, vk_busy                 @ from here vk_keep puts the remembered number back, and the reselect keeps it
    movs r1, #1
    strb r1, [r0]
    movs r1, #0                     @ v9.1: byte 1, set by vk_keep's own refusal (T 39)
    strb r1, [r0, #1]
    strb r1, [r0, #2]               @ byte 2: the keep's rows re-made in a draw (vk_tr), the step's redraw covers it
    adr r0, vk_pids                 @ the target: this version's preset id
    ldrh r0, [r0, r6, lsl #1]
    adr r1, vk_tgt
    str r0, [r1]
    mov r0, r5                      @ the unit, 2026-12-21: the page the panel is on and the resets this step owes,
    bl vk_pgmark                    @ before the type change (vk_rst puts the page back at each)
    mov r0, r4
    mov r1, r5
    mov r2, sp
    movs r3, #1
    ldr r12, =ASSIGN1
    bl vk_keep
    cmp r0, #0
    blt step_no                     @ refused (no DSP room): the stock left the block as it was
    adr r0, vk_mem                  @ the number it was left on (vk_idx: vk_restore's last read), for the next step's
    adr r1, vk_idx                  @ check; the late restore updates it once all is in place
    ldr r2, [r1]
    str r2, [r0, #16]
    ldr r2, [r1, #4]
    str r2, [r0, #20]
    bl vk_pgdone                    @ the resets owed count from here
    ldrb r1, [sp, #44]              @ selected again, as the joystick does after its change
    mov r0, r5
    ldr r3, =RESELECT
    blx r3
    b step_draw
step_no:                            @ v9.1: refused by vk_keep itself (T 39: the guard, or this block's keep still
    mov r8, r0                      @ (no type change: what this step added to the page mark goes, an earlier step's
    bl vk_pgback                    @ owed resets stay)
    adr r0, vk_busy                 @ pending): the panel is drawn again, as after a step (the stock's own refusal,
    ldrb r0, [r0, #1]               @ no DSP room, leaves the panel to the stock); the draw carries a pending keep on
    cmp r0, #0
    bne step_draw
    movw r1, #DSP_FULL              @ the path's DSP is full: the notice
    cmn r8, r1
    bne step_off
    mov r0, r6
    bl vk_ndsp
    b step_off
step_draw:
    ldr r0, =PANEL
    movs r1, #1
    ldr r3, =REDRAW
    blx r3
step_off:
    adr r0, vk_busy
    movs r1, #0
    strb r1, [r0]
    bl vk_after                     @ the rows re-made in that draw: drawn again
step_ret:
    add sp, #104
    pop {r4-r8, pc}

vk_present:                         @ -> r0 the versions with a folder item (vk_anc not 0) (r0-r3)
    adr r1, vk_anc
    movs r0, #0
    movs r2, #0
1:  ldr r3, [r1, r2, lsl #2]
    cmp r3, #0
    beq 2f
    movs r3, #1
    lsls r3, r2
    orrs r0, r3
2:  adds r2, #1
    cmp r2, #3
    blo 1b
    bx lr

@ ---- vk_keep: the stock type change with the capture number and the knob values carried over -------------------------
@ (r0 ctx, r1 block, r2 key, r3 the assignment's r3, r12 the assignment) -> its result. Reads the 8 parameters
@ (GET_PARAM), runs the assignment (the stock type change: its DSP check and its refusal stay stock), and on success
@ writes back each parameter that came out different and is still of its type (vk_set: a knob turn's set). In a version
@ step (vk_busy) the number is the number memory's (vk_mem: the block's number from before its first step, while it
@ stays selected and nobody changed the number). A number written back is then settled as a new block's is (a step of
@ 0 through the knob's own path): with the IR/NAM slot filter a version that cannot play it takes the first number
@ it can, and stepping back brings the remembered number again. (Once vk_needs asks the store, a version without a
@ capture for the number is not offered at all.)
@ v7: the block's controller entries (EXP 1 / EXP 2 by default: vk_emask) are saved before the type change
@ (vk_esave) and re-created after the late restore (vk_earm, vk_erun): see "v7" below. NOT kept: snapshot control
@ (its re-creation would overwrite every snapshot's value) and other controllers (MIDI, footswitches: untried).
@ frame: sp+0 8 x 8 B saved records (bytes 0..4 the record, byte 7 1 = read), sp+64 the query (12 B), sp+76 out (12 B)
@ v3: the restore runs twice. Right after the assignment (as v2: on the Floor nothing it wrote survived) and again,
@ late, from knob 1's next draws (vk_late) once the block's descriptor shows the new type: the pending record (vk_pend)
@ holds the saved values until a read-back finds them all in place (or 32 draws pass; v9.1: or another preset is
@ loaded, or the block changes; another block selected no longer ends it).
@ Every stage leaves a record in the trace ring (vk_tr, TRACE): see version_knob.py TRACE_DOC.
@ frame: sp+0 8 x 8 B saved records (bytes 0..4 the record, byte 7 1 = read), sp+64 the query (12 B), sp+76 out (12 B)
@ -> r0 6 while the last keep still needs what it saved (its entries, states 1..3; or its values: the type change did not
@ land yet), else 0. (keeps r1, r4-r11)
vk_held:
    push {r1, r4, r5, lr}
    adr r4, vk_pend
    ldrb r0, [r4]
    cbz r0, 1f
    ldrb r0, [r4, #2]
    cbnz r0, 1f                     @ the type showed at once, or the values were written
    ldr r0, [r4, #4]
    bl vk_pidof
    ldr r1, [r4, #8]
    cmp r0, r1
    bne 2f                          @ not landed
1:  adr r0, vk_ents
    ldrb r0, [r0]
    cbz r0, 3f
    cmp r0, #4                      @ v9.2: the re-check after the keep (state 4) never holds a step
    bne 2f
    movs r0, #0
    b 3f
2:  movs r0, #6
3:  pop {r1, r4, r5, pc}

@ Before a version change reads the block: a type that landed since the last one, before any draw, gets its values back
@ here (a late look), or this change would save the new type's defaults over them. (r0-r3, r12)
vk_catch:
    adr r0, vk_pend
    ldrb r1, [r0]
    cbz r1, 1f
    ldrb r1, [r0, #2]
    cbnz r1, 1f
    b.w vk_late
1:  bx lr

vk_keep:
    push {r4-r11, lr}
    sub sp, #92
    mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r7, r3
    mov r8, r12
    mov r0, r5                      @ v8, the guard; v9: only where the keep cannot keep the block's snapshot entries
    bl vk_snapped                   @ (vk_snapped's reasons), or while this block's last keep is still pending (6):
    cbnz r0, 1f
    bl vk_vok                       @ (step 2: 7 a version some snapshot's Model number lacks)
    cbnz r0, 1f                     @ the caller sees a refusal, as the stock's when the DSP is full (T 39 p=the
    bl vk_held                      @ reason: block, the first snapshot entry's slot, the target)
    cbz r0, 0f                      @ v9.3: any block's step, not only this block's (its save would drop the pending one);
                                    @ review 4: any pending keep, EXP / footswitch entries only too
1:  mov r2, r1
    lsls r0, r0, #8
    orr r0, r0, #0x39
    mov r1, r5
    adr r3, vk_tgt
    ldr r3, [r3]
    bl vk_tr
    adr r0, vk_busy                 @ v9.1: ours (the step draws the panel again)
    movs r1, #1
    strb r1, [r0, #1]
    mvn r10, #0
    b keep_ret
0:  adr r0, vk_lockb                @ no late restore while in here
    movs r1, #1
    strb r1, [r0]
    ldr r0, =PRESET_IDX             @ v9.1: the preset the keep belongs to (vk_late and vk_erun write nothing past a
    ldr r0, [r0]                    @ load of another one)
    adr r1, vk_kid
    str r0, [r1]
    movs r0, #1                     @ T 01: entered (block, target preset id, the selection word)
    mov r1, r5
    adr r2, vk_tgt
    ldr r2, [r2]
    ldr r3, =SEL_WORD
    ldr r3, [r3]
    bl vk_tr
    movs r9, #0
1:  bl keep_query                   @ r9 the parameter
    add r11, sp, r9, lsl #3
    movs r0, #0
    str r0, [r11]
    str r0, [r11, #4]
    mov r0, r4
    mov r1, r5
    add r2, sp, #64
    add r3, sp, #76
    ldr r12, =GET_PARAM
    blx r12
    mov r10, r0
    add r0, sp, #76                 @ T 02 i: read before (type, value, get's result)
    bl rec_tv
    mov r3, r10
    movs r0, #2
    orr r0, r0, r9, lsl #8
    bl vk_tr
    cmp r10, #0
    blt 2f
    add r0, sp, #76
    movs r2, #4
3:  ldrb r3, [r0, r2]
    strb r3, [r11, r2]
    subs r2, #1
    bpl 3b
    movs r2, #1
    strb r2, [r11, #7]
2:  add r9, #1
    cmp r9, #NPARAM
    blo 1b
    mov r0, r5                      @ v7: the block's controller entries (T 30 / 31 / 37)
    bl vk_esave
    mov r0, sp                      @ v9.3: a snapshot-controlled Model goes back to the playing snapshot's own number
    bl vk_smodel                    @ (its record), never the number memory's (which may be another snapshot's)
    cbnz r0, 4f
    adr r0, vk_busy                 @ the version step: the number memory's number instead of the number now
    ldrb r0, [r0]
    cbz r0, 4f
    ldrb r0, [sp, #7]
    cbz r0, 4f
    adr r0, vk_mem + 8
    mov r1, sp
    movs r2, #4
3:  ldrb r3, [r0, r2]
    strb r3, [r1, r2]
    subs r2, #1
    bpl 3b
4:  mov r0, r4
    mov r1, r5
    mov r2, r6
    mov r3, r7
    blx r8
    mov r10, r0
    mov r0, r5                      @ T 03: the assignment's result, the descriptor's preset id now
    bl vk_pidof
    mov r2, r0
    mov r1, r10
    movs r3, #0
    movs r0, #3
    bl vk_tr
    cmp r10, #0
    bge 6f
    movs r0, #5                     @ v7: the type change failed, the saved entries are dropped (T 37 5)
    bl vk_earm
    b keep_ret
6:  mov r7, r2                      @ the type changed (a step, a card): the notice ends
    bl vk_nclear
    mov r2, r7
    adr r0, vk_pend                 @ pending: block, target, the saved records; byte 2: the late restore may end
    movs r1, #0                     @ when all is in place (the new type showed at once; else only after it wrote);
    strb r1, [r0, #1]               @ byte 3 (v9.1): a number written was settled (vk_idx holds the settled one)
    strb r1, [r0, #3]
    adr r1, vk_tgt
    ldr r1, [r1]
    cmp r1, r2
    ite eq
    moveq r1, #1
    movne r1, #0
    strb r1, [r0, #2]
    str r5, [r0, #4]
    adr r1, vk_tgt
    ldr r1, [r1]
    str r1, [r0, #8]
    add r1, r0, #12
    movs r2, #60
    mov r12, sp
5:  ldr r3, [r12, r2]
    str r3, [r1, r2]
    subs r2, #4
    bpl 5b
    movs r1, #1
    strb r1, [r0]
    mov r0, r4                      @ now (T 14..17)
    mov r1, r5
    mov r2, sp
    movs r3, #0x10
    bl vk_restore
    adr r0, vk_pend                 @ the new type did not show yet: a number settled just now was the old type's, not one
    ldrb r1, [r0, #2]               @ the late restore may take as in place
    cbnz r1, keep_ret
    strb r1, [r0, #3]
keep_ret:
    adr r0, vk_lockb
    movs r1, #0
    strb r1, [r0]
    mov r0, r10
    add sp, #92
    pop {r4-r11, pc}

keep_query:                         @ the query {-2, r9, 0} at the caller's sp+64, its out (sp+76) cleared
    mvn r0, #1
    str r0, [sp, #64]
    str r9, [sp, #68]
    movs r0, #0
    str r0, [sp, #72]
    str r0, [sp, #76]
    str r0, [sp, #80]
    str r0, [sp, #84]
    bx lr

@ (r0 ctx, r1 block, r2 the saved records, r3 the trace code base: 0x10 now, 0x20 late) -> r0 how many parameters
@ were not in place (each written). Per parameter read (T b+4), if of its type and different: vk_set (T b+5: its
@ result, the saved value, the stage reached), read back (T b+6). A number written is settled (T b+7: the adjust's
@ result, the number after). The number as it is at the end goes to vk_idx.
@ frame: sp+0 the query (12 B), sp+12 out (12 B), sp+24 the number written, sp+28 the count, sp+32 the base
vk_restore:
    push {r4-r11, lr}
    sub sp, #36
    mov r4, r0
    mov r5, r1
    mov r6, r2
    str r3, [sp, #32]
    movs r0, #0
    str r0, [sp, #24]
    str r0, [sp, #28]
    movs r9, #0
1:  add r11, r6, r9, lsl #3
    ldrb r0, [r11, #7]
    cmp r0, #0
    beq 6f
    bl rq
    mov r0, r4
    mov r1, r5
    mov r2, sp
    add r3, sp, #12
    ldr r12, =GET_PARAM
    blx r12
    mov r7, r0
    add r0, sp, #12
    bl rec_tv
    mov r3, r7
    ldr r0, [sp, #32]
    adds r0, #4
    orr r0, r0, r9, lsl #8
    bl vk_tr
    cmp r7, #0
    blt 6f
    add r0, sp, #12
    ldrb r1, [r0]
    ldrb r3, [r11]
    cmp r1, r3
    bne 6f                          @ another type now: leave it
    cmp r9, #0                      @ v9.1: the Model, once a number written was settled (vk_pend byte 3): the number
    bne 10f                         @ the settle left (vk_idx) is in place (the IR/NAM filter moves a number the
    adr r1, vk_pend                 @ version cannot play; writing it again would never end)
    ldrb r1, [r1, #3]
    cbz r1, 10f
    adr r1, vk_idx
    movs r2, #4
11: ldrb r3, [r0, r2]
    ldrb r12, [r1, r2]
    cmp r3, r12
    bne 10f
    subs r2, #1
    bpl 11b
    b 6f
10: movs r2, #4
7:  ldrb r1, [r0, r2]
    ldrb r3, [r11, r2]
    cmp r1, r3
    bne 8f
    subs r2, #1
    bpl 7b
    b 6f                            @ in place
8:  ldr r0, [sp, #28]
    adds r0, #1
    str r0, [sp, #28]
    mov r0, r4
    mov r1, r5
    mov r2, sp
    mov r3, r11
    bl vk_set
    mov r7, r0
    mov r8, r1
    mov r0, r11
    bl rec_tv
    mov r1, r7
    mov r3, r8
    ldr r0, [sp, #32]
    adds r0, #5
    orr r0, r0, r9, lsl #8
    bl vk_tr
    bl rq
    mov r0, r4
    mov r1, r5
    mov r2, sp
    add r3, sp, #12
    ldr r12, =GET_PARAM
    blx r12
    mov r8, r0
    add r0, sp, #12
    bl rec_tv
    mov r3, r8
    ldr r0, [sp, #32]
    adds r0, #6
    orr r0, r0, r9, lsl #8
    bl vk_tr
    cmp r9, #0
    bne 6f
    cmp r7, #0
    blt 6f
    movs r0, #1                     @ v9.2: 1 the number written took (read back as saved), 2 it did not: settled
    movs r2, #4                     @ either way, but only a number that took makes the settle's number in place
12: ldrb r1, [r11, r2]
    add r3, sp, #12
    ldrb r3, [r3, r2]
    cmp r1, r3
    it ne
    movne r0, #2
    subs r2, #1
    bpl 12b
    str r0, [sp, #24]
6:  add r9, #1
    cmp r9, #NPARAM
    blo 1b
    movs r9, #0
    movs r7, #0
    ldr r0, [sp, #24]               @ the number written back: settled as a new block's is (the IR/NAM filter
    cbz r0, 9f                      @ moves a number the version cannot play to the first it can)
    bl rq
    sub sp, #8
    movs r0, #1
    str r0, [sp]
    mov r0, r4
    mov r1, r5
    add r2, sp, #8
    movs r3, #0
    ldr r12, =CORE_ADJUST
    blx r12
    add sp, #8
    mov r7, r0
    ldr r0, [sp, #24]               @ v9.2: only when the number written took (else written again next time)
    cmp r0, #1
    bne 9f
    adr r0, vk_pend                 @ v9.1: settled (vk_idx below: the number it left)
    movs r1, #1
    strb r1, [r0, #3]
9:  bl rq                           @ the number now -> vk_idx
    mov r0, r4
    mov r1, r5
    mov r2, sp
    add r3, sp, #12
    ldr r12, =GET_PARAM
    blx r12
    adr r0, vk_idx
    ldr r1, [sp, #12]
    str r1, [r0]
    ldr r1, [sp, #16]
    str r1, [r0, #4]
    ldr r0, [sp, #24]
    cbz r0, 2f
    add r0, sp, #12
    bl rec_tv
    mov r1, r7
    movs r3, #0
    ldr r0, [sp, #32]
    adds r0, #7
    bl vk_tr
2:  ldr r0, [sp, #28]
    add sp, #36
    pop {r4-r11, pc}

rq:                                 @ the query {-2, r9, 0} at the caller's sp+0, its out (sp+12) cleared
    mvn r0, #1
    str r0, [sp]
    str r9, [sp, #4]
    movs r0, #0
    str r0, [sp, #8]
    str r0, [sp, #12]
    str r0, [sp, #16]
    str r0, [sp, #20]
    bx lr

rec_tv:                             @ r0 a record {type, value} -> r1 the type, r2 the value (keeps r0, r3)
    push {r3}
    ldrb r1, [r0]
    ldrb r2, [r0, #4]
    ldrb r3, [r0, #3]
    orr r2, r3, r2, lsl #8
    ldrb r3, [r0, #2]
    orr r2, r3, r2, lsl #8
    ldrb r3, [r0, #1]
    orr r2, r3, r2, lsl #8
    pop {r3}
    bx lr

@ ---- the late restore: from knob 1's draw (vk_drawstate), whichever block is drawn; keeps r4-r12 --------------------
@ v9.1: it follows the keep's own block, not the selection (another block selected no longer ends it), and ends,
@ writing nothing, once the preset is not the keep's (PRESET_IDX: T 0A 2) or the block, its new type shown once,
@ is no longer of it (deleted, replaced, moved: T 0A 3). Out of looks with the new type there, the controller and
@ snapshot entries are still made again (vk_earm 0); without it they are dropped (T 37 3).
vk_late:
    push {r4-r8, lr}
    adr r6, vk_pend
    ldrb r0, [r6]
    cmp r0, #0
    beq 9f
    adr r0, vk_lockb
    ldrb r1, [r0]
    cmp r1, #0
    bne 9f
    movs r1, #1
    strb r1, [r0]
    ldr r7, [r6, #4]                @ the keep's block
    ldr r0, =PRESET_IDX
    ldr r0, [r0]
    adr r1, vk_kid
    ldr r1, [r1]
    cmp r0, r1
    beq 1f
    movs r1, #2                     @ another preset: ended, nothing written (T 0A 2)
    b 7f
1:  mov r0, r7                      @ the block's preset id now
    bl vk_pidof
    mov r8, r0
    ldrb r2, [r6, #1]
    adds r2, #1
    strb r2, [r6, #1]
    movs r0, #8                     @ T 08: a late look (the block's preset id, the look's number, the target)
    mov r1, r8
    ldr r3, [r6, #8]
    bl vk_tr
    ldr r0, [r6, #8]
    cmp r8, r0
    beq 4f
    ldrb r0, [r6, #2]               @ not of the new type: not yet, or (it showed before) no longer
    cmp r0, #0
    beq 5f
    movs r1, #3                     @ the block changed since: ended, nothing written (T 0A 3)
    b 7f
4:  ldr r3, =PRESET_OBJ
    blx r3
    mov r1, r7
    add r2, r6, #12
    movs r3, #0x20                  @ T 24..27
    bl vk_restore
    adr r2, vk_mem                  @ the memory's "left on" number is the number now, from the look that wrote it on: a step
    ldrb r1, [r2, #5]               @ back before the next look still finds the block's own number (not the new type's first)
    cbz r1, 2f
    ldr r1, [r2]
    cmp r1, r7
    bne 2f
    adr r1, vk_idx
    ldr r3, [r1]
    str r3, [r2, #16]
    ldr r3, [r1, #4]
    str r3, [r2, #20]
2:  cmp r0, #0
    beq 3f
    movs r0, #1                     @ it wrote: it may end once a look finds all in place
    strb r0, [r6, #2]
    b 5f
3:  ldrb r0, [r6, #2]
    cmp r0, #0
    beq 5f                          @ in place, but the new type's defaults may not have come yet
    movs r1, #0                     @ done (T 0A 0)
    b 7f
5:  ldrb r2, [r6, #1]
    cmp r2, #32
    blo 8f
    movs r1, #1                     @ too many looks (T 0A 1)
    ldr r0, [r6, #8]
    cmp r8, r0
    bne 7f
    movs r0, #0                     @ v9.1: the new type is there: the entries are made again all the same
    b 6f
7:  mov r0, r1
6:  push {r1}                       @ v7: the saved entries armed (0) or dropped
    bl vk_earm
    pop {r1}
    movs r0, #0
    strb r0, [r6]
    ldrb r2, [r6, #1]
    movs r3, #0
    movs r0, #0x0a
    bl vk_tr
8:  adr r0, vk_lockb
    movs r1, #0
    strb r1, [r0]
9:  pop {r4-r8, pc}

@ ---- v7: the stepped block's controller entries (EXP, footswitch), kept across a version step ----------------------
@ The stock type change drops a block's controller entries. The Floor's UI keeps every entry of the preset as a row
@ of a 64-row table (UI model + 0x14c, 0x48 B a row; filled on preset load, emptied of the block's rows by the step):
@ +0x10 the controller, +0x14 a word the entry carries (0 or 4), +0x18 {3, min} and +0x20 {3, max} (8 B each, the
@ store's record form), +0x28 the kind (0: a parameter of a block), +0x2c the block, +0x30 the reference word (-2),
@ +0x34 the parameter slot, +0x38 the reference byte, +0x3c the word that picks -2 / -3, +0x44 the row's mark (0x40
@ free), +0x46 0. vk_esave copies the stepped block's rows (vk_keep, before the type change); once the late restore
@ found all in place (vk_late, T 0A 0) the copy is armed, and knob 1's next draw (vk_erun, before vk_late) re-creates
@ each entry as the Controller Assign screen does: 0x280a8d68(model, controller, the word, block; [sp] -2, [sp+4]
@ slot, [sp+8] the byte, [sp+12] the +0x3c word) makes the row (min 0, max 1, the word as passed), then the saved
@ {min} {max} and the word go into the row and 0x280a8c10(model, row) sends it (the Min / Max handlers' own send).
@ Only controllers whose bit is set in vk_emask (the build: EXP 1 and EXP 2) are kept; snapshot (0x13) never (its
@ re-creation writes the value of the moment into every snapshot). vk_emask 0: the part is off. v7.1: footswitches
@ (controllers 6..17, bits 0x3ffc0) go the same way (0x280a8d68's own footswitch branch registers the switch). v7.2:
@ a footswitch's Type is the footswitch object's byte (0x281855bc + 0x28 + 0x20 (controller - 6)), not the row's
@ (cb_log set F: the Type knob calls 0x280be1c8 alone); a switch saved Momentary gets it back after its row's send.
@ Trace: T 30 saved (rows kept, block, rows left out); T 31 i left out (controller, slot, the word); T 37 gave up
@ (1 more than ENT_N (8) rows, 2 (v9.1) another preset or the block not of the target type, 3 the late restore ran out
@ of looks without the new type, 4 the block's rows still there after ENT_WAIT draws, 5 the type change failed, 6 a
@ snapshot entry without its row, 7 the block changed after its new type showed); T 36 a draw waited (draws so far, the row still there);
@ T 32 i re-created (controller | slot << 8, 0x280a8d68's result, the row or 0); T 34 i bounds sent (min value, max
@ value, the row); T 38 i a footswitch's type restored (controller, type, the byte read back); T 35 done (entries,
@ rows found).

.equ UI_MODEL, 0x280928ad           @ () -> the UI model (0x28180750 on 3.80)
.equ ASSIGN_CTL, 0x280a8d69         @ the Controller knob's assignment
.equ ROW_SEND, 0x280a8c11           @ (model, row): a row's entry sent
.equ FS_OBJ, 0x281855bc             @ the footswitch object (0x280928d4() on 3.80): switch i's type at + 0x28 + 0x20 i
.equ FS_TYPE, 0x280be1c9            @ (fs, switch, type): the Type knob's own call (lock, store, refresh, 0xc10e post)
.equ T_ROWS, 0x14c
.equ T_STRIDE, 0x48
.equ T_N, 64
.equ ENT_N, 8                       @ v7.3: 8, the Lite blocks' 8 parameters (v7.2 4, v7.1 5, v7 6: the 4 KB range)
.equ ENT_SIZE, 32                   @ +0 ctl, +1 the reference byte, +2 a footswitch's type, +4 the word, +8 {min},
                                    @ +16 {max}, +24 slot, +28 the +0x3c word
.equ ENT_WAIT, 16
.equ SFIX_WAIT, 4                   @ v9.2: draws an entry is waited for after the step's (state 3)
.equ SFIX_CHECK, 2                  @ v9.2: draws of the re-check after the keep (state 4)
.equ SNAP_CTL, 0x13                 @ the snapshot controller (entry 19)

@ r0 the block. Keeps r4-r12.
vk_esave:
    push {r4-r11, lr}
    adr r4, vk_ents
    movs r1, #0
    strb r1, [r4]                   @ state 0: none
    strb r1, [r4, #1]
    strb r1, [r4, #2]
    adr r2, vk_sact
    strb r1, [r2, #1]               @ v9: no snapshot entry saved yet
    adr r1, vk_emask
    ldr r11, [r1]
    ldrb r2, [r2, #-4]              @ (vk_skeep: the word before vk_sact)
    orrs r2, r2, r11
    beq 9f
    str r0, [r4, #4]                @ the block
    mov r5, r0
    ldr r3, =UI_MODEL
    blx r3
    add r6, r0, #T_ROWS
    movs r7, #0                     @ kept
    movs r8, #0                     @ left out
    movs r9, #0                     @ the row
    movs r10, #0                    @ 1: too many
1:  bl erow_of                      @ r6 a row of block r5 -> Z
    bne 5f
    ldrb r1, [r6, #0x10]
    cmp r1, #SNAP_CTL               @ v9: a snapshot entry, kept with vk_skeep (vk_snapped checked it can be)
    bne 0f
    adr r0, vk_skeep
    ldrb r0, [r0]
    cbnz r0, 4f
    b 3f
0:  cmp r1, #32
    bhs 3f
    lsr r0, r11, r1
    tst r0, #1
    bne 4f
3:  movs r0, #0x31                  @ T 31 i: left out (controller, slot, the word)
    orr r0, r0, r8, lsl #8
    ldr r2, [r6, #0x34]
    ldr r3, [r6, #0x14]
    bl vk_tr
    adds r8, #1
    b 5f
4:  cmp r7, #ENT_N
    blo 6f
    movs r10, #1
    b 5f
6:  bl ent_at                       @ r7 -> r0 the entry
    ldrb r1, [r6, #0x10]
    str r1, [r0]
    ldr r1, [r6, #0x14]
    str r1, [r0, #4]
    add r1, r6, #0x18
    add r2, r0, #8
    movs r3, #16
    bl ecopy
    ldr r1, [r6, #0x34]
    str r1, [r0, #24]
    ldr r1, [r6, #0x3c]
    str r1, [r0, #28]
    ldrb r1, [r6, #0x38]
    strb r1, [r0, #1]
    movs r2, #0                     @ v7.2: a footswitch's type (fs + 0x28 + 0x20 (controller - 6); 1 Momentary)
    ldrb r1, [r6, #0x10]
    subs r1, #6
    cmp r1, #12
    bhs 7f
    ldr r2, =FS_OBJ
    add r2, r2, r1, lsl #5
    ldrb r2, [r2, #0x28]
7:  strb r2, [r0, #2]
    ldrb r1, [r6, #0x10]
    cmp r1, #SNAP_CTL
    bne 8f
    bl vk_ssave                     @ v9: its type and the 8 snapshots' values
8:  adds r7, #1
5:  add r6, #T_STRIDE
    adds r9, #1
    cmp r9, #T_N
    blo 1b
    cmp r10, #0
    beq 2f
    movs r0, #0x37                  @ T 37: gave up, 1 more rows than ENT_N
    movs r1, #1
    mov r2, r7
    mov r3, r5
    bl vk_tr
    b 9f
2:  strb r7, [r4, #2]
    movs r0, #0x30                  @ T 30: saved (kept, block, left out)
    mov r1, r7
    mov r2, r5
    mov r3, r8
    bl vk_tr
    cmp r7, #0
    beq 9f
    movs r0, #1                     @ state 1: saved; waits for the late restore
    strb r0, [r4]
9:  pop {r4-r11, pc}

erow_of:                            @ r6 a row, r5 a block -> Z set when it is a used row of a block's parameter (r0)
    ldrb r0, [r6, #0x44]
    cmp r0, #0x40
    beq 1f
    ldrb r0, [r6, #0x28]
    cmp r0, #0
    bne 2f
    ldrb r0, [r6, #0x46]
    cmp r0, #0
    bne 2f
    ldr r0, [r6, #0x2c]
    cmp r0, r5
    bx lr
1:  cmp r0, #0                      @ 0x40: Z clear
2:  bx lr

ent_at:                             @ r7 an entry's number -> r0 its address (r1)
    movs r0, #ENT_SIZE
    mul r0, r0, r7
    adr r1, vk_ents + 8
    add r0, r0, r1
    bx lr

ecopy:                              @ r3 bytes from r1 to r2 (r1-r3; keeps r0)
    push {r4}
1:  subs r3, #1
    ldrb r4, [r1, r3]
    strb r4, [r2, r3]
    bne 1b
    pop {r4}
    bx lr

@ r0 how the late restore ended: 0 the new type there (all in place, or out of looks), 1 out of looks without it, 2
@ another preset, 3 the block changed; 5 the type change failed. (r0-r3)
vk_earm:
    push {r4, lr}
    adr r4, vk_ents
    ldrb r1, [r4]
    cmp r1, #1
    bne 9f
    cmp r0, #0
    bne 1f
    movs r0, #2                     @ state 2: armed; knob 1's next draw re-creates
    strb r0, [r4]
    movs r0, #0
    strb r0, [r4, #1]
    b 9f
1:  cmp r0, #1
    bne 2f
    movs r0, #3
    b 3f
2:  cmp r0, #3
    bne 3f
    movs r0, #7
3:  mov r1, r0                      @ T 37: gave up (2 another preset, 3 out of looks without the new type, 5 the type
                                    @ change failed, 7 the block changed after its new type showed)
    movs r0, #0
    strb r0, [r4]
    movs r0, #0x37
    ldrb r2, [r4, #2]
    ldr r3, [r4, #4]
    bl vk_tr
9:  pop {r4, pc}

@ From knob 1's draw (vk_drawstate), right after vk_late (v9.1: the same draw that armed it). Keeps r4-r12.
@ v9.1: it follows the keep's block, not the selection, and ends writing nothing (T 37 2) once the preset is not the
@ keep's (PRESET_IDX) or the block not of the target type. The snapshot values are written in this same draw
@ (vk_sfix, entries found by row); v9.2: an entry not in its records yet is waited for (state 3, at most SFIX_WAIT
@ draws, T 37 6 after), then SFIX_CHECK draws re-check (state 4, which holds no step).
@ frame: sp+0..15 the assignment's stack arguments, sp+16 its result, sp+20 snapshot entries
vk_erun:
    push {r4-r11, lr}
    sub sp, #28
    adr r4, vk_ents
    ldrb r0, [r4]
    cmp r0, #2
    blo 9f
    adr r1, vk_lockb
    ldrb r1, [r1]
    cmp r1, #0
    bne 9f
    ldr r5, [r4, #4]                @ the block
    cmp r0, #2
    bne 20f                         @ v9.2: 3 an entry waited for, 4 the re-check
    bl vk_same
    cbz r0, 1f
    movs r1, #2                     @ another preset, or the block not of the target type: nothing written
    b 8f
1:  ldr r3, =UI_MODEL
    blx r3
    mov r11, r0
    add r6, r11, #T_ROWS            @ the drop: none of the block's rows left
    movs r9, #0
2:  bl erow_of
    beq 3f
    add r6, #T_STRIDE
    adds r9, #1
    cmp r9, #T_N
    blo 2b
    b 4f
3:  ldrb r2, [r4, #1]               @ still there: wait (T 36), at most ENT_WAIT draws
    adds r2, #1
    strb r2, [r4, #1]
    movs r0, #0x36
    mov r1, r2
    mov r3, r6
    bl vk_tr
    cmp r2, #ENT_WAIT
    blo 9f
    movs r1, #4
    b 8f
4:  movs r7, #0                     @ each entry
    movs r10, #0                    @ rows found
    str r7, [sp, #20]               @ v9: snapshot entries
5:  bl ent_at
    mov r8, r0
    mvn r0, #1                      @ [sp] -2 (not read), [sp+4] slot, [sp+8] the byte, [sp+12] the +0x3c word
    str r0, [sp]
    ldr r0, [r8, #24]
    str r0, [sp, #4]
    ldrb r0, [r8, #1]
    str r0, [sp, #8]
    ldr r0, [r8, #28]
    str r0, [sp, #12]
    mov r0, r11
    ldrb r1, [r8]
    ldr r2, [r8, #4]
    mov r3, r5
    ldr r12, =ASSIGN_CTL
    blx r12
    str r0, [sp, #16]
    bl efind                        @ r8 the entry, r5 block, r11 model -> r6 its row or 0
    movs r0, #0x32                  @ T 32 i: re-created (controller | slot << 8, the result, the row)
    orr r0, r0, r7, lsl #8
    ldrb r1, [r8]
    ldr r2, [r8, #24]
    orr r1, r1, r2, lsl #8
    ldr r2, [sp, #16]
    mov r3, r6
    bl vk_tr
    ldrb r0, [r8]                   @ v9: a snapshot entry: the row as the re-create made it (no bounds, no send:
    cmp r0, #SNAP_CTL               @ press-and-turn sends none); its values go back below (vk_sfix)
    bne 0f
    ldr r0, [sp, #20]
    adds r0, #1
    str r0, [sp, #20]
    cmp r6, #0
    it ne
    addne r10, #1
    b 6f
0:  cmp r6, #0
    beq 6f
    adds r10, #1
    ldr r0, [r8, #4]                @ the word and both bounds into the row, then the row's send
    str r0, [r6, #0x14]
    add r1, r8, #8
    add r2, r6, #0x18
    movs r3, #16
    bl ecopy
    mov r0, r11
    mov r1, r6
    ldr r12, =ROW_SEND
    blx r12
    movs r0, #0x34                  @ T 34 i: bounds sent (min value, max value, the row)
    orr r0, r0, r7, lsl #8
    ldr r1, [r6, #0x1c]
    ldr r2, [r6, #0x24]
    mov r3, r6
    bl vk_tr
    ldrb r2, [r8, #2]               @ v7.2: a footswitch saved Momentary: its type back as the Type knob sets it,
    cbz r2, 6f                      @ 0x280be1c8(fs, controller - 6, type) (the re-created switch is Latching)
    ldrb r1, [r8]
    subs r1, #6
    ldr r0, =FS_OBJ
    ldr r12, =FS_TYPE
    blx r12
    movs r0, #0x38                  @ T 38 i: type restored (controller, the type, the switch's type byte now)
    orr r0, r0, r7, lsl #8
    ldrb r1, [r8]
    ldrb r2, [r8, #2]
    ldr r3, =FS_OBJ
    add r3, r3, r1, lsl #5
    ldrb r3, [r3, #0x28 - 6 * 0x20]
    bl vk_tr
6:  adds r7, #1
    ldrb r0, [r4, #2]
    cmp r7, r0
    blo 5b
    movs r0, #0                     @ done (T 35: entries, rows found)
    strb r0, [r4]
    movs r0, #0x35
    ldrb r1, [r4, #2]
    mov r2, r10
    movs r3, #0
    bl vk_tr
    ldr r0, [sp, #20]
    cmp r0, #0
    beq 9f
    movs r0, #0                     @ v9.2: the snapshot values, in this draw, found by row (vk_sfix: no record
    strb r0, [r4, #1]               @ done yet at draw 0)
    bl vk_sfix
    cbz r0, 11f
    movs r0, #3                     @ an entry not in its records yet (the re-create's fill): later draws, at most
    strb r0, [r4]                   @ SFIX_WAIT (state 3; a step on the block is refused meanwhile, T 39 6)
    b 9f
11: movs r0, #0x3d                  @ all in place: done (T 3D: draws, entries, block)
    ldrb r1, [r4, #1]
    adds r1, #1
    ldrb r2, [r4, #2]
    mov r3, r5
    bl vk_tr
    movs r0, #4                     @ then the re-check, SFIX_CHECK draws (state 4: holds no step)
    strb r0, [r4]
    movs r0, #0
    strb r0, [r4, #1]
    b 9f
20: bl vk_same                      @ v9.2: a later draw (state 3 or 4): the keep's preset and block still
    cbz r0, 21f
    movs r1, #2
    b 8f
21: ldr r3, =UI_MODEL
    blx r3
    mov r11, r0
    ldrb r2, [r4, #1]
    adds r2, #1
    strb r2, [r4, #1]
    ldrb r0, [r4]
    cmp r0, #4
    beq 24f
    movs r0, #0                     @ state 3: the entries waited for
    bl vk_sfix
    cmp r0, #0
    beq 11b
    ldrb r2, [r4, #1]
    cmp r2, #SFIX_WAIT
    blo 9f
    bl vk_sapp                      @ v9.3: a re-made row still without its entries gets them from the stock's own
    movs r0, #0                     @ append (all eight, the count), then the fill; never a row without entries
    bl vk_sfix
    cmp r0, #0
    beq 11b
    movs r1, #6                     @ still not: a snapshot entry without its row (nothing shows it as controlled)
    b 8f
24: movs r0, #1                     @ state 4: the re-check
    bl vk_sfix
    ldrb r2, [r4, #1]
    cmp r2, #SFIX_CHECK
    blo 9f
    movs r0, #0
    strb r0, [r4]
    b 9f
8:  movs r0, #0                     @ gave up (T 37: r1 the reason)
    strb r0, [r4]
    movs r0, #0x37
    ldrb r2, [r4, #2]
    mov r3, r5
    bl vk_tr
9:  add sp, #28
    pop {r4-r11, pc}

vk_same:                            @ r5 the keep's block -> r0 0 when the preset is the keep's (PRESET_IDX) and the
    push {lr}                       @ block of the target type (vk_pend + 8), else 1 (r0-r3)
    ldr r0, =PRESET_IDX
    ldr r0, [r0]
    adr r1, vk_kid
    ldr r1, [r1]
    cmp r0, r1
    bne 1f
    mov r0, r5
    bl vk_pidof
    adr r1, vk_pend
    ldr r1, [r1, #8]
    cmp r0, r1
    bne 1f
    movs r0, #0
    pop {pc}
1:  movs r0, #1
    pop {pc}

efind:                              @ r8 an entry, r5 its block, r11 the model -> r6 its row (used, the block's, the same
    push {r9, lr}                   @ slot, byte and +0x3c word) or 0 (r0-r3)
    add r6, r11, #T_ROWS
    movs r9, #0
1:  bl erow_of
    bne 2f
    ldr r0, [r6, #0x34]
    ldr r1, [r8, #24]
    cmp r0, r1
    bne 2f
    ldrb r0, [r6, #0x10]            @ v9: and the same controller
    ldrb r1, [r8]
    cmp r0, r1
    bne 2f
    ldrb r0, [r6, #0x38]
    ldrb r1, [r8, #1]
    cmp r0, r1
    bne 2f
    ldr r0, [r6, #0x3c]
    ldr r1, [r8, #28]
    cmp r0, r1
    beq 3f
2:  add r6, #T_STRIDE
    adds r9, #1
    cmp r9, #T_N
    blo 1b
    movs r6, #0
3:  pop {r9, pc}

@ ---- the trace ring (SDRAM, read with the peek): header {magic 'VKTR', count, 0, 0}, then TR_N records of 16 B ------
@ {code | parameter << 8 | count << 16, a, b, c}; record k at TRACE + 16 + 16 * (k mod TR_N). Keeps every register.
vk_tr:
    push {r0, r4, r5, r6, lr}
    ldr r4, =TRACE
    ldr r6, =TR_MAGIC
    ldr r5, [r4]
    cmp r5, r6
    beq 1f
    str r6, [r4]
    movs r5, #0
    str r5, [r4, #4]
    str r5, [r4, #8]
    str r5, [r4, #12]
1:  ldr r5, [r4, #4]
    adds r6, r5, #1
    str r6, [r4, #4]
    orr r0, r0, r5, lsl #16
    movs r6, #TR_N
    udiv lr, r5, r6
    mls r5, lr, r6, r5
    add r4, r4, #16
    add r4, r4, r5, lsl #4
    str r0, [r4]
    str r1, [r4, #4]
    str r2, [r4, #8]
    str r3, [r4, #12]
    uxtb r0, r0                     @ the unit, 2026-12-21: the keep's rows re-made inside a draw (T 35 the entries,
    cmp r0, #0x35                   @ T 3D the snapshot values, T 37 given up) after that draw drew the Model without
    beq 2f                          @ its brackets: the panel drawn again outside a draw (vk_busy + 2, vk_after)
    cmp r0, #0x3d
    beq 2f
    cmp r0, #0x37
    bne 3f
2:  adr r4, vk_busy
    movs r0, #1
    strb r0, [r4, #2]
3:  pop {r0, r4, r5, r6, pc}

@ (ctx, block, query, saved record {type, value}) -> r0 the store's result (< 0 on failure), r1 the stage reached (1 not
@ ready, 2 ctx not ok, 3 resolve failed, 5 the id lookup failed, 6 the store refused, 7 a Model number outside
@ MODEL_MIN..MODEL_MAX refused (nothing stored), 4 stored and announced).
@ v5: the store takes the stock's inner record {u8 type, 3 pad, u32 value at +4} (0x281439b4 makes it from the outer
@ {type, value at +1} that GET_PARAM / SET_VALUE use); v4 passed the outer one: the Floor stored 0.0 and Model 128.
@ v4: a knob turn's own store (0x2814ad70: the id lookup 0x2813d05c, then 0x28120ea4 into engine + 0x505c with the
@ new record), then its announcement (SET_VALUE, as 0x2814b134 does after it). v3 called only the announcement: on the
@ Floor it returned 0 and the value stayed (T 25 stage 4, T 26 unchanged).
@ T 09 p=index (engine, id, the lookup's result); T 0C p=index (the store's result, the announcement's, the value as
@ stored: the inner record's word at +4).
@ frame: [sp], [sp+4], [sp+8] the store's 5th..7th arguments, sp+0x10 resolved (8 B), sp+0x18 the id, sp+0x1c the
@ lookup's buffer (0x50 B), sp+0x6c the inner record (8 B)
vk_set:
    push {r4-r11, lr}
    sub sp, #0x6c + 8
    mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r7, r3
    ldr r3, =ENGINE
    blx r3
    mov r8, r0
    ldr r3, =READY
    blx r3
    movs r11, #1
    cmp r0, #0
    beq 9f
    mov r0, r4
    ldr r3, =CTX_OK
    blx r3
    movs r11, #2
    cmp r0, #0
    beq 9f
    mov r0, r8
    mov r1, r5
    ldr r2, [r6]
    add r3, sp, #0x10
    ldr r12, =RESOLVE
    blx r12
    movs r11, #3
    cmp r0, #0
    blt 1f
    mov r0, r4
    ldr r3, =CTX_LOCK
    blx r3
    mvn r0, #0
    str r0, [sp, #0x18]
    mov r0, r8
    add r1, sp, #0x10
    add r2, sp, #0x1c
    add r3, sp, #0x18
    ldr r12, =ID_OF
    blx r12
    mov r9, r0
    mov r3, r0                      @ T 09
    mov r1, r8
    ldr r2, [sp, #0x18]
    ldr r0, [r6, #4]
    lsls r0, r0, #8
    orr r0, r0, #9
    bl vk_tr
    movs r11, #5
    cmp r9, #0
    blt 2f
    mov r0, r7                      @ v5: the store's record is the stock's own form {u8 type, 3 pad, u32 value at +4},
    add r1, sp, #0x6c               @ made from the saved {type, value at +1} by the stock's own converter (0x2814ad70
    ldr r12, =REC_IN                @ does the same with the number now)
    blx r12
    movs r11, #7                    @ the guard: a Model number only in MODEL_MIN..MODEL_MAX
    movs r9, #0
    subs r9, #1
    movs r10, #0
    ldrb r0, [sp, #0x6c]
    cmp r0, #2
    bne 4f
    ldr r0, [r6, #4]
    cmp r0, #0
    bne 4f
    ldr r0, [sp, #0x70]
    subs r0, #MODEL_MIN
    cmp r0, #MODEL_MAX - MODEL_MIN
    bhi 3f
4:  ldrb r0, [r6, #8]               @ the store, as the turn's: (engine + 0x505c, id, 0, index; byte 8 == 0, &record, 1)
    cmp r0, #0
    ite eq
    moveq r0, #1
    movne r0, #0
    str r0, [sp]
    add r0, sp, #0x6c
    str r0, [sp, #4]
    movs r0, #1
    str r0, [sp, #8]
    add r0, r8, #0x5000
    add r0, r0, #0x5c
    ldr r1, [sp, #0x18]
    movs r2, #0
    ldr r3, [r6, #4]
    ldr r12, =STORE_SET
    blx r12
    mov r9, r0
    movs r11, #6
    movs r10, #0
    cmp r9, #0
    blt 3f
    mov r0, r8                      @ the announcement, as 0x2814b134's
    mov r1, r5
    mov r2, r6
    mov r3, r7
    ldr r12, =SET_VALUE
    blx r12
    mov r10, r0
    movs r11, #4
3:  ldr r3, [sp, #0x70]             @ T 0C: the value as stored (the record's word at +4)
    mov r1, r9
    mov r2, r10
    ldr r0, [r6, #4]
    lsls r0, r0, #8
    orr r0, r0, #0x0c
    bl vk_tr
2:  mov r0, r4
    ldr r3, =CTX_UNLOCK
    blx r3
    mov r0, r9
    b 1f
9:  mvn r0, #0
1:  mov r1, r11
    add sp, #0x6c + 8
    pop {r4-r11, pc}

vk_pidof:                           @ r0 a block -> r0 its preset id from its descriptor, 0 none (r0-r3)
    push {r4, lr}
    sub sp, #DESC + 4
    mov r4, r0
    movs r0, #0
    movs r1, #0
5:  str r0, [sp, r1]
    adds r1, #4
    cmp r1, #DESC
    bne 5b
    ldr r3, =PRESET_OBJ
    blx r3
    mov r1, r4
    mov r2, sp
    ldr r3, =BLOCK_DESC
    blx r3
    cmp r0, #0
    blt 6f
    ldr r0, [sp]
    lsrs r0, r0, #8
    ldrb r1, [sp, #4]
    orr r0, r0, r1, lsl #24
    b 7f
6:  movs r0, #0
7:  add sp, #DESC + 4
    pop {r4, pc}

@ ---- the browser's block-type cards ----------------------------------------------------------------------------------
vk_assign:                          @ al_assign's call for an entry not of its captures: (ctx, block, key, r3)
    push {r0-r4, lr}
    ldr r4, [sp, #24 + AL_LR]       @ al_assign's caller
    ldr r0, =AL_RET1
    cmp r4, r0
    beq 1f
    ldr r0, =AL_RET2
    cmp r4, r0
    beq 1f
    ldr r0, =AL_RET3
    cmp r4, r0
    beq 1f
    ldr.w r0, vk_ret4               @ Browsing's held pick (Blocks on Click, a delay) calls the stub from its own code
    cmp r4, r0
    bne as_old
1:  ldr r0, [sp, #8]                @ the key: (12, 2) and the index of a folder item
    ldrb r1, [r0, #0xc]
    cmp r1, #12
    bne as_old
    ldrb r1, [r0, #0xd]
    cmp r1, #2
    bne as_old
    ldr r2, [r0, #0x10]
    ldr r12, =FOLDER_PTR
    ldr r1, [r12]
    ldr r3, [r12, #CNT_OFF]
    cmp r2, r3
    bhs as_old
    add r2, r2, r2, lsl #1
    add r2, r1, r2, lsl #4
    ldr r2, [r2, #4]                @ its model word
    adr r1, vk_anc
    movs r3, #0
2:  ldr r0, [r1, r3, lsl #2]
    cmp r0, #0
    beq 3f
    ldr r0, [r0, #4]
    cmp r0, r2
    beq 4f
3:  adds r3, #1
    cmp r3, #3
    blo 2b
    b as_old                        @ not a Lite-family block type
4:  adr r0, vk_pids                 @ the target: the card's preset id
    ldrh r0, [r0, r3, lsl #1]
    adr r1, vk_tgt
    str r0, [r1]
    ldr r0, [sp, #4]                @ the block: of the Lite family
    bl vk_blockkind
    cmp r0, #2
    bne as_old
    bl vk_catch
    pop {r0-r3}
    adr r12, vk_old
    ldr r12, [r12]
    bl vk_keep
    pop {r4, pc}
as_old:
    pop {r0-r4, lr}
    adr r12, vk_old
    ldr r12, [r12]
    bx r12

@ ---- the selection and its state -------------------------------------------------------------------------------------
vk_selkind:                         @ -> r0 the selected block's kind (0 none, 1 Full / Pedal, 2 Lite family), r1 its
    push {r4, lr}                   @ place (r0-r3); a block's second model (path byte not 0) is none
    sub sp, #8
    movs r0, #0
    str r0, [sp]
    mov r0, sp
    ldr r3, =SEL_BLOCK
    blx r3
    ldrb r1, [sp]
    add sp, #8
    cmp r1, #0
    bne 1f
    pop {r4, lr}
    b vk_blockkind
1:  movs r0, #0
    pop {r4, pc}

vk_blockkind:                       @ r0 a block -> r0 its kind, r1 its place (r0-r3)
    push {r4, lr}
    sub sp, #DESC + 4
    mov r4, r0
    movs r0, #0
    movs r1, #0
5:  str r0, [sp, r1]
    adds r1, #4
    cmp r1, #DESC
    bne 5b
    ldr r3, =PRESET_OBJ
    blx r3
    mov r1, r4
    mov r2, sp
    ldr r3, =BLOCK_DESC
    blx r3
    cmp r0, #0
    blt 6f
    ldr r0, [sp]
    lsrs r0, r0, #8
    ldrb r1, [sp, #4]
    orr r0, r0, r1, lsl #24
    bl vk_kind
    b 7f
6:  movs r0, #0
7:  add sp, #DESC + 4
    pop {r4, pc}

vk_kind:                            @ r0 a preset id -> r0 0 / 1 Full or Pedal / 2 Lite family, r1 its place (r0-r3)
    adr r2, vk_pids
    movs r1, #0
1:  ldrh r3, [r2], #2
    cmp r3, #0
    beq 0f
    cmp r0, r3
    beq 2f
    adds r1, #1
    b 1b
2:  cmp r1, #3
    ite lo
    movlo r0, #2
    movhs r0, #1
    bx lr
0:  movs r0, #0
    bx lr

vk_now:                             @ -> r0 the Model lock's state for the selected block (r0-r3)
    push {lr}
    bl vk_lockon
    adr r2, vk_bound
    pop {lr}
vk_stnow:                           @ r2 a lock's record (vk_bound, vk_vb), r0 its setting -> r0 its state for the
    ldrb r1, [r2]                   @ selection now; none yet for this selection: Locked with the setting On (r0-r3)
    cbz r1, 1f
    ldr r3, =SEL_WORD
    ldr r1, [r3]
    push {r0}
    ldr r0, [r2, #4]
    cmp r0, r1
    bne 2f
    ldrb r1, [r3, #4]
    ldrb r0, [r2, #2]
    cmp r0, r1
    bne 2f
    pop {r0}
    ldrb r0, [r2, #1]
    bx lr
2:  pop {r0}
1:  cmp r0, #0
    ite ne
    movne r0, #S_LOCKED
    moveq r0, #S_AMP
    bx lr

vk_bind:                            @ r0 the Model lock's state, for the selection now (r0-r3)
    adr r2, vk_bound
vk_stbind:                          @ r2 a lock's record, r0 the state, for the selection now (r0-r3)
    strb r0, [r2, #1]
    ldr r3, =SEL_WORD
    ldr r1, [r3]
    str r1, [r2, #4]
    ldrb r1, [r3, #4]
    strb r1, [r2, #2]
    movs r1, #1
    strb r1, [r2]
    bx lr

vk_lockon:                          @ -> r0 the Model lock setting (0 / 1) (r0)
    push {r1, r12, lr}
    ldr r12, vk_on
    adr r1, vk_fld
    bl vk_field
    pop {r1, r12, pc}

vk_field:                           @ r12 a setting's pack word value address, r1 its field (lsb, mask, default - min,
    ldr r12, [r12]                  @ min, max, default) -> r0 its value, read with a plain load as ir_filter's
    lsrs r0, r12, #27               @ if_value; no pack magic or past max: the default (r0, r12)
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
2:  mov r0, r12
    bx lr

vk_code1:                           @ the code's end (version_knob.check_adr reads up to here)
    .ltorg
    .align 2
vk_on:      .word 0                 @ the lock setting's pack word value address (the build writes it)
vk_old:     .word 0                 @ the amp list's old assign target (the build writes it)
vk_anc:     .word 0, 0, 0           @ the folder's NAM A2 Lite / Lite 16 / Lite 14 items (the build writes them)
vk_bound:   .byte 0                 @ 1: vk_state is for the selection below
vk_state:   .byte 0
vk_path:    .byte 0
vk_padon:   .byte 0                 @ 1: the padlock belongs on the Model's label (a NAM block, Model locked; knob 1's draw
                                    @ and the press set it, a selection clears it): what the frame step reads
vk_selw:    .word 0
vk_fld:     .byte 0, 0, 0, 0, 0, 0  @ the field: lsb, mask, default - min, min, max, default (the build writes them)
            .align 1
vk_pids:    .hword 380, 516, 572, 383, 768, 0   @ A2 Lite, Lite 16, Lite 14 (the versions, in order), A2 Full, Pedal
    .align 2
vk_mem:     .word 0                     @ the number memory: the block, its path, 1 = set, pad, the number from before
            .byte 0, 0, 0, 0            @ the first step (8 B), the number the last step left it on (8 B)
            .space 16
vk_busy:    .byte 0, 0, 0, 0            @ 1: inside a version step
vk_lockb:   .byte 0, 0, 0, 0            @ 1: inside vk_keep or vk_late (no late restore)
vk_sb:      .word 0                     @ the Lite store's state block (the build writes it), 0 none: every version
vk_tgt:     .word 0                     @ the type change's target preset id
vk_idx:     .word 0, 0                  @ the number as vk_restore left it
vk_pend:    .byte 0, 0, 0, 0            @ the pending restore: 1 = pending, the late looks, pad; the block; the target;
            .word 0, 0                  @ the saved records (8 x 8 B)
            .space 64
vk_kid:     .word 0                     @ v9.1: the keep's preset (PRESET_IDX at vk_keep)
vk_pg:      .byte 0, 0, 0, 0            @ the page mark (vk_pgmark): the page + 1 (0 none), 1 = there before this step,
                                        @ draws, nocount (vk_after)
            .word 0, 0                  @ the block, the preset (PRESET_IDX)
            .byte 0, 0, 0, 0            @ the resets owed: code 0x0a, code 0x0f, pad
            .word 0                     @ the last step's time (TIMER)
            .word 0                     @ the one before it (a refused step puts it back)
            .hword 0, 0                 @ the steps from page 2, the resets seen under a mark (T 42; since the start)
            .byte 0, 0, 0, 0            @ 1: page 2's knobs stay on screen while P_NOSLOT counts (vk_shown), pad
            .word 0                     @ the block it is for
vk_nall:    .byte 0, 0, 0, 0            @ vk_step: the versions with a folder item; the notice's version + 1 (0 none)
vk_nlk:     .hword 0, 0, 0, 0           @ vk_svers: per version, whose Model number lacks it (bits 0..7 snapshots 1..8,
                                        @ L_EXP1, L_EXP2, L_FS); then L_UNREAD: a number not read yet
    .align 2
vk_ret4:    .word 0                     @ a fourth caller of al_assign (Browsing's held pick; the build writes it), 0 none
vk_emask:   .word (1 << 1) | (1 << 2)   @ v7: the controllers kept (bit c: controller c; 1 EXP 1, 2 EXP 2); 0 off
vk_ents:    .byte 0, 0, 0, 0            @ v7: state (0 none, 1 saved, 2 armed, v9.2: 3 an entry waited for, 4 the
                                        @ re-check), draws
            .word 0                     @ waited, entries, pad; the block
            .space ENT_N * ENT_SIZE
vk_skeep:   .byte 1, 0, 0, 0            @ v9: 1 the block's snapshot entries are kept across a step; 0 v8's guard
vk_sact:    .byte 0, 0, 0, 0            @ v9: the snapshot playing at the save; snapshot entries saved
vk_sdone:   .space ENT_N                @ v9.2: entry i's records done (bit k), the fill's (v9.2: these three here,
                                        @ in vk_keep's adr reach)

@ ---- v9: the stepped block's snapshot entries kept (after the data above: vk_sel's and vk_text's adr reach) ----------
@ The Floor keeps each snapshot's values in the UI's snapshot store: 8 records of REC_SIZE B from UI model + 0xd49a;
@ each record a COMPACT list from REC_ENT + REC_SIZE k (7 B entries), its length the byte SNAP_CNT (one for all eight):
@ {the controller-table row it belongs to, the value's type, u32 value (unaligned), a byte}; the snapshot playing is
@ the byte at SNAP_NOW. v9.2 (the second review of v9.1): an entry is found by its row byte among the first SNAP_CNT
@ (ent_find), never at the row's index. The stock (3.80.0 disassembly): 0x280d9c34 finds the row in the playing record
@ and writes it there, else appends it at index SNAP_CNT in all eight records with the value of the moment (the
@ re-create 0x280a8d68 calls it at once); 0x280da8d4 removes a row: the entries after it one down in all eight, the
@ count one less (the type change, recording F). A recall plays what the records hold (session 2).
@ v9: vk_snapped checks before the step that every snapshot entry of the block can be kept (else the guard refuses,
@ "SNAP" on the value text); vk_esave keeps the snapshot rows as v7 keeps an EXP row, and vk_ssave the 8 values of
@ each; after the re-create (vk_erun) vk_sfix writes the saved values into each record but the playing snapshot's,
@ at the row the re-create took.
@ v9.1 (the review of v9): the keep ends in the draw that ends the late restore, which on the Floor is the step's own
@ (floor3: the new type showed at once, T 03); vk_late, then vk_erun in that draw: the entries made again, the values
@ written at once (v9.2: by row; an entry the re-create did not append is waited for, never written in its place,
@ and nothing past an idle unit's draws is needed: the stock appends in the re-create's call). The playing snapshot is the one saved
@ (vk_sact), never the one playing at the write. Both follow the keep's block whatever is selected, and write nothing
@ once another preset is loaded (PRESET_IDX, kept in vk_kid) or the block is not of the target type (deleted,
@ replaced, moved). The late restore takes the Model number the IR/NAM filter settled on as in place (vk_pend byte 3,
@ vk_idx), so a filtered number no longer runs it out of looks; the snapshot records keep their own numbers. A step
@ refused by vk_keep draws the panel again.
@ Trace: T 39 p=reason a refusal (1 keep off, 2 more rows than ENT_N, 3 a record without its row's entry, 4 a Model
@ outside 1..128, 5 the snapshot byte, 6 a keep still pending (any block's: entries, or values
@ whose type did not land), 7 a version some snapshot's Model
@ number lacks (vk_vok, step 2)); T 3A i saved (slot, row, the playing
@ snapshot); T 3C i written or waiting in the step's draw (slot, the row or -1, written | waiting << 8 | playing << 16);
@ T 3E i the same in a later draw; T 3F i the re-check's writes; T 3D done (draws, entries, block); T 37 6 an entry
@ not in its records after SFIX_WAIT draws.
.equ REC_ENT, 0xd4e8                @ 0xd49a + 0x4e: record 0's entry 0 from the UI model
.equ REC_SIZE, 0x2d4
.equ SNAP_NOW, 0xeb63               @ 0xd49a + 8 REC_SIZE + 0x29: the snapshot playing (0-based)
.equ STORE_GET, 0x280928c5          @ v9.3: () -> the snapshot store (the re-create's r0 for 0x280d9c34)
.equ SNAP_PUT, 0x280d9c35           @ v9.3: (store, row, type | value << 8, value >> 24): the stock's find-or-append
.equ SNAP_CNT, 0xeb61               @ 0xd49a + 8 REC_SIZE + 0x27: the entries in each record's list (store + 0x16d5)
.equ NSNAP, 8

@ r0 a block -> r0 0 when a version step may go on (no snapshot entry, or each one keepable), else the reason (1 the
@ keep off (vk_skeep 0: v8's guard), 2 more rows to keep than ENT_N, 3 a record's entry not as its row, 4 a Model
@ (slot 0) outside MODEL_MIN..MODEL_MAX in a record, 5 the snapshot byte not 0..7); r1 the first snapshot entry's
@ slot, -1 none. Reads only. (r0-r3, r12)
vk_snapped:
    push {r4-r11, lr}
    mov r5, r0
    ldr r3, =UI_MODEL
    blx r3
    mov r11, r0
    add r6, r0, #T_ROWS
    movs r9, #0                     @ the row
    movs r7, #0                     @ rows the keep would keep
    movs r8, #0                     @ snapshot rows
    mvn r10, #0                     @ the first one's slot
    movs r4, #0                     @ the reason
1:  bl erow_of
    bne 5f
    ldrb r0, [r6, #0x10]
    cmp r0, #SNAP_CTL
    beq 2f
    cmp r0, #32
    bhs 5f
    adr r1, vk_emask
    ldr r1, [r1]
    lsr r1, r1, r0
    tst r1, #1
    beq 5f
    adds r7, #1
    b 5f
2:  adds r7, #1
    adds r8, #1
    cmp r8, #1
    bne 3f
    ldr r10, [r6, #0x34]
3:  cbnz r4, 5f
    bl vk_srow
    mov r4, r0
5:  add r6, #T_STRIDE
    adds r9, #1
    cmp r9, #T_N
    blo 1b
    movs r0, #0
    cmp r8, #0
    beq 9f
    movs r0, #1
    adr r1, vk_skeep
    ldrb r1, [r1]
    cbz r1, 9f
    movs r0, #2
    cmp r7, #ENT_N
    bhi 9f
    mov r0, r4
    cbnz r0, 9f
    movw r1, #SNAP_NOW
    ldrb r1, [r11, r1]
    cmp r1, #NSNAP
    it hs
    movhs r0, #5
9:  mov r1, r10
    pop {r4-r11, pc}

@ r6 a snapshot row, r9 its number, r11 the model -> r0 0 when every record has an entry for row j (ent_find) of
@ snapshot 1's type (1..5) and, for the Model (slot 0), each value MODEL_MIN..MODEL_MAX; else 3 / 4. (r0-r3)
vk_srow:
    push {r4, r5, lr}
    movs r1, #0
    bl ent_find
    cbz r0, 8f
    ldrb r4, [r0, #1]
    subs r1, r4, #1
    cmp r1, #5
    bhs 8f
    movs r5, #0
1:  mov r1, r5
    bl ent_find
    cbz r0, 8f
    ldrb r1, [r0, #1]
    cmp r1, r4
    bne 8f
    ldr r1, [r6, #0x34]
    cbnz r1, 2f
    bl rd_val
    subs r2, #MODEL_MIN
    cmp r2, #MODEL_MAX - MODEL_MIN + 1
    bhs 7f
2:  adds r5, #1
    cmp r5, #NSNAP
    blo 1b
    movs r0, #0
    pop {r4, r5, pc}
7:  movs r0, #4
    pop {r4, r5, pc}
8:  movs r0, #3
    pop {r4, r5, pc}

ent_find:                           @ r11 the model, r9 a row, r1 a snapshot -> r0 its record's entry whose row byte
    movw r0, #REC_ENT               @ is r9 among the list's first SNAP_CNT, else 0 (a count past T_N: 0) (r2, r3)
    add r0, r0, r11
    movw r2, #REC_SIZE
    mla r0, r2, r1, r0
    movw r2, #SNAP_CNT
    ldrb r2, [r11, r2]
    cmp r2, #T_N
    bhi 8f
1:  cbz r2, 8f
    ldrb r3, [r0]
    cmp r3, r9
    beq 9f
    adds r0, #7
    subs r2, #1
    b 1b
8:  movs r0, #0
9:  bx lr

rd_val:                             @ r0 an entry -> r2 its value (the u32 at +2, unaligned) (r3)
    ldrb r2, [r0, #5]
    ldrb r3, [r0, #4]
    orr r2, r3, r2, lsl #8
    ldrb r3, [r0, #3]
    orr r2, r3, r2, lsl #8
    ldrb r3, [r0, #2]
    orr r2, r3, r2, lsl #8
    bx lr

@ From vk_esave: r0 the entry (a snapshot row's), r6 its row, r7 its number, r9 the row's number. The type (entry +3)
@ and the 8 records' values (vk_svals + 32 r7); the playing snapshot (vk_sact). T 3A. Keeps r4-r12.
vk_ssave:
    push {r4, r5, r8, r11, lr}
    mov r4, r0
    ldr r3, =UI_MODEL
    blx r3
    mov r11, r0
    movs r1, #0
    bl ent_find                     @ (vk_snapped found every record's)
    cbz r0, 2f
    ldrb r2, [r0, #1]
2:  strb r2, [r4, #3]
    adr r5, vk_svals
    add r5, r5, r7, lsl #5
    movs r8, #0
1:  mov r1, r8
    bl ent_find
    movs r2, #0
    cbz r0, 3f
    bl rd_val
3:  str r2, [r5, r8, lsl #2]
    add r8, #1
    cmp r8, #NSNAP
    blo 1b
    adr r3, vk_sact
    movw r0, #SNAP_NOW
    ldrb r0, [r11, r0]
    strb r0, [r3]
    ldrb r1, [r3, #1]
    adds r1, #1
    strb r1, [r3, #1]
    mov r3, r0
    movs r0, #0x3a                  @ T 3A i: saved (slot, row, the playing snapshot)
    orr r0, r0, r7, lsl #8
    ldr r1, [r6, #0x34]
    mov r2, r9
    bl vk_tr
    pop {r4, r5, r8, r11, pc}

@ From vk_erun: r0 the mode (0 fill, 1 the re-check), r4 vk_ents, r5 the block, r11 the model -> r0 how many saved
@ snapshot entries have a record not done. v9.2: every record's entry is found by its row byte (ent_find) and only
@ an entry of the keep's own re-made row is ever written; nothing is appended, moved or counted (the re-create's
@ 0x280d9c34 appends, in all eight records at once). Fill: each record not done (vk_sdone + i, bit k) whose entry is
@ there gets the saved type and value and is done; the snapshot playing at the save (vk_sact): in the step's draw its
@ own saved value too when the re-create's differs (v9.3: the IR/NAM filter's number plays, the record keeps the
@ snapshot's), in a later draw as found; a record without the entry waits. A record done is never written again (an
@ edit after it stays). Re-check (v9.3): reads only; records not the saved value are counted (T 3F), never written.
@ T 3C (the step's draw) / 3E (a later draw) / 3F (the re-check) i per entry written, waiting or differing. Keeps
@ r4-r12.
@ frame: sp+0 not done, sp+4 written mask, sp+8 waiting mask, sp+12 the playing snapshot, sp+16 the mode
vk_sfix:
    push {r4-r11, lr}
    sub sp, #20
    str r0, [sp, #16]
    cbnz r0, 0f                     @ the fill in the step's draw (draws 0): no record done yet
    ldrb r1, [r4, #1]
    cbnz r1, 0f
    adr r1, vk_sdone
    str r0, [r1]
    str r0, [r1, #4]
0:  movs r0, #0
    str r0, [sp]
    adr r0, vk_sact
    ldrb r0, [r0]
    str r0, [sp, #12]
    movs r7, #0
1:  ldrb r0, [r4, #2]
    cmp r7, r0
    bhs 8f
    bl ent_at
    mov r8, r0
    ldrb r0, [r8]
    cmp r0, #SNAP_CTL
    bne 7f
    movs r0, #0
    str r0, [sp, #4]
    str r0, [sp, #8]
    bl efind
    mvn r9, #0
    cmp r6, #0
    bne 2f
    adr r0, vk_sdone                @ not re-made (yet): the records not done wait
    ldrb r6, [r0, r7]
    mvn r0, r6
    ldr r1, [sp, #16]
    cmp r1, #0
    it ne
    movne r0, #0
    and r0, r0, #0xff
    str r0, [sp, #8]
    b 14f
2:  sub r0, r6, r11
    sub r0, r0, #T_ROWS
    movs r1, #T_STRIDE
    udiv r9, r0, r1
    adr r0, vk_sdone
    ldrb r6, [r0, r7]               @ r6 the records done
    movs r10, #0
3:  lsr r0, r6, r10                 @ fill: the records not done; re-check: the records done
    and r0, r0, #1
    ldr r1, [sp, #16]
    cmp r0, r1
    bne 5f
    mov r1, r10
    bl ent_find                     @ r0 the record's entry for the row, or 0
    cbz r0, 9f
    ldr r1, [sp, #16]
    cbnz r1, 11f
    ldr r1, [sp, #12]
    cmp r10, r1
    bne 13f
    ldrb r1, [r4, #1]               @ v9.3: the playing one's in the step's draw: its own saved value too (the filter
    cbnz r1, 4f                     @ may play another number; the record keeps the snapshot's); later: as found
    bl sval
    bl rd_val
    cmp r1, r2
    beq 4f
13: ldrb r1, [r8, #3]               @ fill: the saved type and value
    strb r1, [r0, #1]
    b 12f
11: bl sval                         @ v9.3: the re-check only reads: a record not the saved value is counted (T 3F),
    bl rd_val                       @ never written (an edit can equal any value)
    cmp r1, r2
    beq 5f
    movs r0, #1
    lsl r0, r0, r10
    ldr r1, [sp, #4]
    orrs r1, r0
    str r1, [sp, #4]
    b 5f
12: bl sval                         @ the saved value, byte by byte (unaligned)
    adds r0, #2
    movs r3, #4
10: strb r1, [r0], #1
    lsrs r1, r1, #8
    subs r3, #1
    bne 10b
    movs r0, #1
    lsl r0, r0, r10
    ldr r1, [sp, #4]
    orrs r1, r0
    str r1, [sp, #4]
4:  movs r0, #1                     @ done
    lsl r0, r0, r10
    orr r6, r6, r0
    b 5f
9:  ldr r1, [sp, #16]               @ no entry yet: waits (the re-check: nothing)
    cbnz r1, 5f
    movs r0, #1
    lsl r0, r0, r10
    ldr r1, [sp, #8]
    orrs r1, r0
    str r1, [sp, #8]
5:  adds r10, #1
    cmp r10, #NSNAP
    blo 3b
14: adr r0, vk_sdone
    strb r6, [r0, r7]
    cmp r6, #0xff
    beq 6f
    ldr r0, [sp]
    adds r0, #1
    str r0, [sp]
6:  ldr r1, [sp, #4]
    ldr r2, [sp, #8]
    orrs r0, r1, r2
    beq 7f
    orr r3, r1, r2, lsl #8          @ T 3C / 3E / 3F i: written or waiting (slot, the row or -1, written | waiting << 8
    ldr r0, [sp, #12]               @ | playing << 16)
    orr r3, r3, r0, lsl #16
    ldr r0, [sp, #16]
    cbnz r0, 15f
    ldrb r0, [r4, #1]
    cmp r0, #0
    ite eq
    moveq r0, #0x3c
    movne r0, #0x3e
    b 16f
15: movs r0, #0x3f
16: orr r0, r0, r7, lsl #8
    ldr r1, [r8, #24]
    mov r2, r9
    bl vk_tr
7:  adds r7, #1
    b 1b
8:  ldr r0, [sp]
    add sp, #20
    pop {r4-r11, pc}

sval:                               @ r7 an entry's number, r10 a snapshot -> r1 its saved value (keeps r0, r2-r12)
    adr r1, vk_svals
    add r1, r1, r7, lsl #5
    ldr r1, [r1, r10, lsl #2]
    bx lr

@ v9.3 (review 3, finding 3): from vk_erun when SFIX_WAIT draws ran out (r4 vk_ents, r5 the block, r11 the model). Each
@ saved snapshot entry whose row was re-made but whose entry the playing snapshot's record (vk_sact) lacks: the stock's
@ own 0x280d9c34(0x280928c4(), row, {type, value}) as the re-create calls it (0x280a8f8c..98), with the playing
@ snapshot's saved value: it appends in all eight records and counts (or, found there, writes that record). T 3B i
@ (slot, row, its result). Keeps r4-r12.
vk_sapp:
    push {r4-r11, lr}
    adr r0, vk_sact
    ldrb r10, [r0]
    movs r7, #0
1:  ldrb r0, [r4, #2]
    cmp r7, r0
    bhs 9f
    bl ent_at
    mov r8, r0
    ldrb r0, [r8]
    cmp r0, #SNAP_CTL
    bne 5f
    bl efind
    cmp r6, #0
    beq 5f
    sub r0, r6, r11
    sub r0, r0, #T_ROWS
    movs r1, #T_STRIDE
    udiv r9, r0, r1
    mov r1, r10
    bl ent_find
    cmp r0, #0
    bne 5f
    movw r0, #SNAP_CNT              @ review 4 / 5: before each append, a full list (COUNT T_N or more: ent_find's
    ldrb r0, [r11, r0]              @ bound) takes none: the keep then gives up (T 37 6), the list as it is
    cmp r0, #T_N
    bhs 9f
    ldr r12, =STORE_GET
    blx r12
    bl sval
    ldrb r2, [r8, #3]               @ {type, value} as two words: type | value << 8, value >> 24
    orr r2, r2, r1, lsl #8
    lsrs r3, r1, #24
    mov r1, r9
    ldr r12, =SNAP_PUT
    blx r12
    mov r3, r0
    movs r0, #0x3b                  @ T 3B i: appended by the stock (slot, row, its result)
    orr r0, r0, r7, lsl #8
    ldr r1, [r8, #24]
    mov r2, r9
    bl vk_tr
5:  adds r7, #1
    b 1b
9:  pop {r4-r11, pc}

@ v9.3 (review 3, finding 1; review 4, finding 3): r0 vk_keep's saved records -> r0 1 when the Model (slot 0) has a
@ saved snapshot entry: the late restore then gives it the value that plays now (the record vk_keep read), never the
@ number memory's (another snapshot's maybe) nor the playing record's (with Snapshot Edits = Discard an unsaved Model
@ edit is not in it): a version change never changes what the playing snapshot plays; else 0. (r1-r3, r12)
vk_smodel:
    push {r4-r7, lr}
    adr r5, vk_ents
    ldrb r6, [r5, #2]
    ldrb r0, [r5]
    cmp r0, #1
    bne 8f
    adr r0, vk_sact
    ldrb r0, [r0, #1]
    cbz r0, 8f
    movs r7, #0
1:  cmp r7, r6
    bhs 8f
    bl ent_at
    ldrb r1, [r0]
    cmp r1, #SNAP_CTL
    bne 2f
    ldr r1, [r0, #24]
    cbnz r1, 2f
    movs r0, #1
    pop {r4-r7, pc}
2:  adds r7, #1
    b 1b
8:  movs r0, #0
    pop {r4-r7, pc}

@ ---- vk_needs: the versions a number lets through --------------------------------------------------------------------
@ r0 a capture number -> r0 the versions it lets through (bit 0 A2 Lite, 1 Lite 16, 2 Lite 14), read lock-free from the
@ store's name cache (vk_sb, the state block, written by the build): the entry's word (its capture's kind and class) and
@ its places mask (byte 63, bits 1..3), the same entry ir_filter's if_okn and nam_title read.
@ - every version: a number outside 1..NCAP; an entry read and EMPTY, with no version in places 1..4 (place 5, the
@   Full's, plays nothing yet; review 8: only a number with a capture that lacks the version refuses it); a unit whose
@   store region was never written (IDLE_BLANK: no amp anywhere); a build without the Lite store (vk_sb 0);
@ - none, and L_UNREAD in vk_nlk's fourth halfword (review 10: refused, "Amps not read yet"): the number is not read:
@   the store's boot init not run, its dirty bit set (a store mount or unmount sets all, a change its number's), its
@   entry without the tag (boot, a card error, the store not readable), or rewritten at each of four reads. Per number:
@   a block whose own numbers are read is judged while others are not. A card that cannot be read (IDLE FOREIGN, GIVEN_UP)
@   stays here: what it holds is not known.
@ The dirty bit first, then the word, the mask byte and the word again: nc_names clears the bit after the new entry is
@ in, so a bit clear here means this entry or a newer one. (r1; keeps r2-r12)
.equ L_UNREAD, 0x4000               @ (vk_nlk) a number of the block not read by the store yet
.equ T_EMPTY, 2                     @ nam_store.TITLE_STATE (bits 0..1 of the word)
vk_needs:
    push {r2-r5, lr}
    adr r5, vk_sb
    ldr r5, [r5]
    cmp r5, #0
    beq 7f
    subs r0, #1
    cmp r0, #NCAP
    bhs 7f
    ldr r2, [r5]
    ldr r3, =SB_MAGIC_V
    cmp r2, r3
    bne 8f
    ldrb r2, [r5, #SB_IDLE_ST]
    cmp r2, #IDLE_BLANK
    beq 7f
    lsrs r2, r0, #5
    add.w r2, r5, r2, lsl #2
    ldr r2, [r2, #SB_DIRTY]
    and r3, r0, #31
    lsrs r2, r3
    lsls r2, r2, #31
    bmi 8f
    dmb sy
    add.w r5, r5, #T_OFF
    add.w r5, r5, r0, lsl #T_SHIFT
    movs r4, #4
1:  ldr r2, [r5]
    dmb sy
    ldrb r3, [r5, #T_MASK]
    dmb sy
    ldr r1, [r5]
    cmp r1, r2
    beq 2f
    subs r4, #1
    bne 1b
    b 8f
2:  lsrs r1, r2, #24
    cmp r1, #T_TAG
    bne 8f
    ubfx r0, r3, #1, #3             @ places 1..3: A2 Lite, Lite 16, Lite 14
    lsls r1, r2, #31                @ state bit 0: a capture, named or without a name
    bpl 3f
    ubfx r1, r2, #2, #2
    cmp r1, #1                      @ kind 2 (a Lite)
    bne 9f
    ubfx r1, r2, #4, #2
    cmp r1, #3
    beq 9f
    movs r4, #1
    lsls r4, r1
    orrs r0, r4
    b 9f
3:  and r2, r2, #3
    cmp r2, #T_EMPTY
    bne 9f
    tst r3, #0x1e                   @ a version in places 1..4
    bne 9f
7:  movs r0, #7
    b 9f
8:  adr r1, vk_nlk
    movw r0, #L_UNREAD
    strh r0, [r1, #6]
    movs r0, #0
9:  pop {r2-r5, pc}

@ r0 the block's number now, r5 the block -> r0 the versions every Model number of the block has (2026-12-21, the
@ lead: a version some snapshot's amp lacks is not offered): the number now's, with snapshot control of the Model each
@ record's entry for that row, and (review 7) with the Model on EXP 1 / 2 or a footswitch the row's min and max
@ (vk_needs of each: an empty number refuses nothing, one not read yet everything). The snapshot playing counts with the number now; with the global
@ Snapshot Edits = Discard with its record too (reviews 8 and 9: leaving it drops the edit, a recall plays the record;
@ with Recall the edit is kept). An EXP pedal's or footswitch's row: its min and max only, not the numbers swept
@ between them; EXP 3 (controller 3) and MIDI are not looked at.
@ vk_nlk: who lacks each version, for the notice (vk_slack), then L_UNREAD when a number is not read. (r0-r3, r12)
.equ L_EXP1, 0x100
.equ L_EXP2, 0x200
.equ L_FS, 0x400
.equ L_DSP, 0x8000                  @ (the notice only: no DSP room)
@ Global setting 73, Snapshot Edits: 0 Recall, else Discard. The stock's GET_VALUE 0x28150828 reads id n <= 0x88 at
@ 0x284e80ac + 40 n + 0xc (0x2815088c); its record writer 0x280d9c34 asks for 0x49 and leaves the playing snapshot's
@ record alone unless the value is 0 (0x280d9c8c). One aligned word: read without its mutex.
.equ SNAP_EDITS, 0x284e8c20
.equ V_INT, 2                       @ a row's min / max of an int parameter (the Model's: {2, 1} and {2, 128})
vk_svers:
    push {r4-r11, lr}
    movs r2, #0
    adr r1, vk_nlk
    str r2, [r1]
    str r2, [r1, #4]
    bl vk_needs
    mov r4, r0
    adr r0, vk_sb                   @ (no store in the build: every version, no table read)
    ldr r0, [r0]
    cmp r0, #0
    beq 9f
    ldr r3, =UI_MODEL
    blx r3
    mov r11, r0
    add r6, r0, #T_ROWS
    movs r9, #0
1:  bl erow_of
    bne 5f
    ldr r0, [r6, #0x34]
    cmp r0, #0
    bne 5f                          @ not the Model
    ldrb r0, [r6, #0x10]
    cmp r0, #SNAP_CTL
    beq 2f
    movw r7, #L_EXP1                @ EXP 1, EXP 2, a footswitch: its min and max
    cmp r0, #1
    beq 6f
    movw r7, #L_EXP2
    cmp r0, #2
    beq 6f
    movw r7, #L_FS
    subs r0, #6
    cmp r0, #12
    bhs 5f
6:  add r8, r6, #0x18
    bl vk_smm
    add r8, r6, #0x20
    bl vk_smm
    b 5f
2:  movw r1, #SNAP_NOW              @ the one playing: the number now, and below with Discard its record too
    ldrb r2, [r11, r1]
    mov r8, r2                      @ r8: the record to pass over (Recall: the playing one's; Discard: none)
    ldr r1, =SNAP_EDITS
    ldr r1, [r1]
    cbz r1, 7f
    mov r8, #NSNAP
7:
    movs r1, #1
    lsls r1, r2
    uxtb r1, r1
    mov r0, r4
    bl vk_slk
    movs r7, #0
3:  cmp r7, r8
    beq 4f
    mov r1, r7
    bl ent_find
    cmp r0, #0
    beq 4f
    bl rd_val
    mov r0, r2
    bl vk_needs
    movs r1, #1
    lsls r1, r7
    bl vk_slk
4:  adds r7, #1
    cmp r7, #NSNAP
    blo 3b
5:  add r6, #T_STRIDE
    adds r9, #1
    cmp r9, #T_N
    blo 1b
    adr r1, vk_nlk                  @ the versions nobody lacks
    movs r2, #0
8:  ldrh r0, [r1, r2, lsl #1]
    cmp r0, #0
    beq 0f
    movs r0, #1
    lsls r0, r2
    bics r4, r0
0:  adds r2, #1
    cmp r2, #3
    blo 8b
9:  mov r0, r4
    pop {r4-r11, pc}

vk_smm:                             @ r8 a row's min or max {type, u32}, r7 its bit: marked in vk_nlk (r0-r3, r12)
    ldrb r0, [r8]
    cmp r0, #V_INT
    beq 1f
    bx lr
1:  push {r4, lr}
    ldr r0, [r8, #4]
    bl vk_needs
    mov r1, r7
    pop {r4, lr}
vk_slk:                             @ r0 a number's versions, r1 a bit: set in vk_nlk for each version it lacks (r0-r3)
    adr r2, vk_nlk
    movs r3, #3
1:  lsrs r0, r0, #1
    bcs 2f
    ldrh r12, [r2]
    orr r12, r12, r1
    strh r12, [r2]
2:  adds r2, #2
    subs r3, #1
    bne 1b
    bx lr

vk_slack:                           @ r0 a version -> r0 whose Model number lacks it, as vk_svers just found; L_UNREAD
    push {r2, lr}                   @ alone when a number of the block is not read yet (r1)
    adr r1, vk_nlk
    ldrh r2, [r1, #6]
    ldrh r0, [r1, r0, lsl #1]
    cbz r2, 1f
    mov r0, r2
1:  pop {r2, pc}

@ r4 ctx, r5 the block -> r0 7 (r1 0, the Model's slot) when the type change's target (vk_tgt) is a version not among
@ vk_svers' for the block's number now; else 0. The browser's cards meet it in vk_keep (the Version knob never steps
@ to such a version). (r0-r3, r12)
vk_vok:
    push {r4-r6, lr}
    sub sp, #24
    adr r0, vk_sb                   @ (no store in the build: nothing to refuse, nothing read)
    ldr r0, [r0]
    cmp r0, #0
    beq 8f
    movs r0, #0
    movs r1, #0
1:  str r0, [sp, r1]
    adds r1, #4
    cmp r1, #24
    blo 1b
    mvn r0, #1                      @ the query: parameter 0
    str r0, [sp]
    mov r0, r4
    mov r1, r5
    mov r2, sp
    add r3, sp, #12
    ldr r12, =GET_PARAM
    blx r12
    cmp r0, #0
    blt 8f
    ldr r0, [sp, #12]
    lsrs r0, r0, #8
    ldrb r1, [sp, #16]
    orr r0, r0, r1, lsl #24
    bl vk_svers
    adr r2, vk_tgt
    ldr r2, [r2]
    adr r3, vk_pids
    movs r1, #0
2:  ldrh r12, [r3, r1, lsl #1]
    cmp r12, r2
    beq 3f
    adds r1, #1
    cmp r1, #3
    blo 2b
    b 8f
3:  lsrs r0, r1
    lsls r0, r0, #31
    bmi 8f
    mov r0, r1                      @ the notice: who lacks it
    bl vk_notice
    movs r0, #7
    movs r1, #0
    b 9f
8:  movs r0, #0
9:  add sp, #24
    pop {r4-r6, pc}

@ ---- after a step (the unit, 2026-12-21) ----------------------------------------------------------------------------
@ B. The keep re-makes the block's rows inside a knob draw (vk_erun: T 35 / 3D in the step's own redraw), after that
@ draw drew the Model's value without its snapshot brackets: vk_tr marks vk_busy + 2 and the panel is drawn again at
@ the step's end. That redraw is not one of the keep's: vk_pg + 3 (nocount) makes vk_drawstate skip the late steps in
@ it (their draw-counted waits stay the keep's). (r0-r3, r12)
vk_after:
    push {r4, lr}
    adr r4, vk_busy
    ldrb r0, [r4, #2]
    cbz r0, 1f
    movs r0, #0
    strb r0, [r4, #2]
    adr r4, vk_pg
    movs r0, #1
    strb r0, [r4, #3]
    ldr r0, =PANEL
    movs r1, #1
    ldr r3, =REDRAW
    blx r3
    movs r0, #0
    strb r0, [r4, #3]
1:  pop {r4, pc}

@ A. The type change makes the engine post the panel a message of class 5, code 0x0a (and 0x0f), for the block; the
@ panel's handler (0x280aeda0, its case at 0x280af4b8, the class 5 table words at 0x280aefc0 / 0x280aefd4) sets
@ P_PAGE 0, P_NOSLOT 20 and rebuilds the panel (0x280adca8(panel, 0)): after the step returned (the queue), the
@ panel came back on page 1. vk_rst (both table words) runs the case as the stock does with the marked page in place of
@ 0, at EVERY reset a step of this block owes (review 7). Whether a reset arrives inside the type change or queued, and
@ which of the two codes a step posts, is not known, so: vk_pgmark (vk_step, before the type change) marks the page with
@ this block and preset and owes one reset of each code more; a refused step takes back only its own (vk_pgback); a
@ reset is a step's while its code is owed, or within PG_HOLD of the last step (a code posted twice). The page marked
@ follows the panel (vk_pgdraw: the user's page key). The mark ends when nothing is owed and PG_HOLD is over, PG_MAX
@ after the last step (a code that never comes: a later reset is the stock's), at a selection (vk_sel), another preset,
@ block, model or kind. T 41: each reset seen under a mark (code, page found, the mark's page | the draws << 8); T 42:
@ put back (the page now, the code, the steps | the resets seen << 16: the ring holds two steps' records, these count
@ them all, for the unit to compare).
.equ PG_HOLD, 50000                 @ 0.5 s (TIMER, 10 us)
.equ PG_MAX, 300000                 @ 3 s
.equ RST_CASE, 0x280af4b9           @ the stock case (its own block check first)
.equ RST_DONE, 0x280aeddd           @ the handler's return (r4 its result)
.equ RST_F1, 0x2808ee39             @ the case's calls, as it makes them
.equ RST_F2, 0x280cda91
.equ RST_F3, 0x2808ee45
.equ P_NOSLOT_N, 0x14
.equ TIMER, 0x28156c79              @ () -> the 10 us timer (a stock veneer; Look A's header reads it too)
.equ PG_WAS, 1                      @ vk_pg's bytes
.equ PG_DRAWN, 2
.equ PG_BLOCK, 4
.equ PG_PRESET, 8
.equ PG_OWED, 12
.equ PG_TIME, 16
.equ PG_OLDT, 20
.equ PG_STEPS, 24
.equ PG_SEEN, 26
.equ PG_SBLOCK, 32
vk_pgmark:                          @ r0 the block (its first model: vk_selkind's), before its type change: the mark,
    push {r4-r6, lr}                @ when the panel shows a block's parameters off its first page; an earlier step's
    adr r4, vk_pg                   @ still good keeps its owed resets (r0-r3, r12)
    mov r5, r0
    bl vk_pglive
    strb r0, [r4, #PG_WAS]
    cbnz r0, 1f
    strh r0, [r4, #PG_OWED]
    strb r0, [r4, #PG_DRAWN]
1:  movs r0, #0
    strb r0, [r4]
    ldr r2, =PANEL
    ldrb r3, [r2, #P_KIND]
    cbnz r3, 9f
    ldrb r3, [r2, #P_PAGE]
    cbz r3, 9f
    adds r3, #1
    strb r3, [r4]
    str r5, [r4, #PG_BLOCK]
    ldr r0, =PRESET_IDX
    ldr r0, [r0]
    str r0, [r4, #PG_PRESET]
    ldrb r0, [r4, #PG_OWED]
    adds r0, #1
    strb r0, [r4, #PG_OWED]
    ldrb r0, [r4, #(PG_OWED + 1)]
    adds r0, #1
    strb r0, [r4, #(PG_OWED + 1)]
    ldrh r0, [r4, #PG_STEPS]
    adds r0, #1
    strh r0, [r4, #PG_STEPS]
    ldr r0, [r4, #PG_TIME]          @ the time from now on, before the type change (its reset may come inside it)
    str r0, [r4, #PG_OLDT]
    ldr r3, =TIMER
    blx r3
    str r0, [r4, #PG_TIME]
9:  pop {r4-r6, pc}

vk_pglive:                          @ r4 vk_pg, r5 a block -> r0 1: a mark of this block and preset, not timed out
    push {r3, lr}                   @ (r1-r3, r12)
    ldrb r0, [r4]
    cbz r0, 1f
    ldr r0, [r4, #PG_BLOCK]
    cmp r0, r5
    bne 0f
    ldr r1, =PRESET_IDX
    ldr r1, [r1]
    ldr r0, [r4, #PG_PRESET]
    cmp r0, r1
    bne 0f
    bl vk_pgage
    ldr r1, =PG_MAX
    cmp r0, r1
    bhs 0f
    movs r0, #1
    pop {r3, pc}
0:  movs r0, #0
1:  pop {r3, pc}

vk_pgage:                           @ r4 vk_pg -> r0 the time since the last step (r1-r3, r12)
    push {r3, lr}
    ldr r3, =TIMER
    blx r3
    ldr r1, [r4, #PG_TIME]
    subs r0, r0, r1
    pop {r3, pc}

vk_pgdone:                          @ the step's type change went through: its resets are due from now (r0-r3, r12)
    push {r4, lr}
    adr r4, vk_pg
    ldr r3, =TIMER
    blx r3
    str r0, [r4, #PG_TIME]
    pop {r4, pc}

vk_pgback:                          @ the step was refused (no reset comes): what vk_pgmark added taken back; a mark of
    adr r1, vk_pg                   @ an earlier step stays (r0-r2)
    ldrb r0, [r1]
    cbz r0, 3f
    ldrh r0, [r1, #PG_STEPS]
    subs r0, #1
    strh r0, [r1, #PG_STEPS]
    ldrb r0, [r1, #PG_OWED]
    cbz r0, 1f
    subs r0, #1
    strb r0, [r1, #PG_OWED]
1:  ldrb r0, [r1, #(PG_OWED + 1)]
    cbz r0, 2f
    subs r0, #1
    strb r0, [r1, #(PG_OWED + 1)]
2:  ldr r0, [r1, #PG_OLDT]
    str r0, [r1, #PG_TIME]
    ldrb r0, [r1, #PG_WAS]
    cbnz r0, 3f
    strb r0, [r1]
3:  bx lr

vk_rst:                             @ the class 5 case: r5 the message, r6 the selected block, r7 the panel, the
    ldr r0, [r5, #8]                @ handler's frame (its path byte at sp + 0x1e); r4 is free (the handler's result)
    cmp r0, r6
    bne 7f
    adr r4, vk_pg
    ldrb r0, [sp, #0x1e]            @ the block's first model (as vk_selkind's)
    cmp r0, #0
    bne 8f
    ldrb r0, [r7, #P_KIND]
    cmp r0, #0
    bne 8f
    push {r5, r6}                   @ the mark's block and preset, in time
    mov r5, r6
    bl vk_pglive
    pop {r5, r6}
    cmp r0, #0
    beq 8f
    mov r0, r6
    bl vk_blockkind
    cmp r0, #2
    bne 8f
    movs r0, #0x41                  @ T 41: the reset seen (code, the page found, the mark's page | draws << 8)
    ldrb r2, [r4]
    subs r2, #1
    ldrb r3, [r4, #PG_DRAWN]
    orr r3, r2, r3, lsl #8
    ldrb r1, [r5, #5]
    ldrb r2, [r7, #P_PAGE]
    bl vk_tr
    ldrh r0, [r4, #PG_SEEN]
    adds r0, #1
    strh r0, [r4, #PG_SEEN]
    bl vk_pgage                     @ a step's: its code owed, or just after a step
    ldrb r3, [r5, #5]
    add r2, r4, #PG_OWED
    cmp r3, #0x0a
    it ne
    addne r2, #1
    ldrb r3, [r2]
    ldr r1, =PG_HOLD
    cmp r3, #0
    beq 1f
    subs r3, #1
    strb r3, [r2]
    b 2f
1:  cmp r0, r1
    bhs 9f                          @ not a step's: the stock's
2:  ldrb r2, [r4]                   @ the case, the marked page in place of 0
    subs r2, #1
    strb r2, [r7, #P_PAGE]
    cmp r0, r1
    blo 3f
    ldrh r3, [r4, #PG_OWED]         @ the last one owed: the mark ends
    cmp r3, #0
    bne 3f
    strb r3, [r4]
3:  str r6, [r4, #PG_SBLOCK]        @ page 2's knobs stay on screen while P_NOSLOT counts (vk_shown): only the version
    movs r3, #1                     @ changed (set before the count: a draw of another task between hides nothing)
    strb r3, [r4, #PG_SHOW]
    movs r3, #P_NOSLOT_N
    str.w r3, [r7, #0x9c]           @ P_NOSLOT
    ldr r3, =RST_F1
    blx r3
    movs r1, #0
    movs r0, #0
    ldr r3, =RST_F2
    blx r3
    ldr r3, =RST_F3
    blx r3
    movs r1, #0
    mov r0, r7
    ldr r3, =REDRAW
    blx r3
    movs r0, #0x42                  @ T 42: put back (the page now, the code, the steps | the resets seen << 16)
    ldrb r1, [r7, #P_PAGE]
    ldrb r2, [r5, #5]
    ldr r3, [r4, #PG_STEPS]
    bl vk_tr
    movs r4, #0
    ldr pc, =RST_DONE
8:  movs r0, #0                     @ not the mark's block, path, preset or kind, or timed out: the mark ends
    strb r0, [r4]
9:  movs r0, #0                     @ the stock's reset: its hide too
    strb r0, [r4, #PG_SHOW]
7:  ldr pc, =RST_CASE

vk_shown:                           @ from vk_slot, page 2 of a block's parameters: r0 P_NOSLOT (not 0) -> r0 1: it counts
    push {r4, lr}                   @ after a Version step's reset of the selected block: the knobs stay, no flash
    adr r4, vk_pg                   @ (Nick, 2026-12-23). The count and its redraw at the end are the stock's (the
    ldrb r0, [r4, #PG_SHOW]         @ keep's draws come as before). (r1-r3, r12)
    cbz r0, 1f
    sub sp, #8
    mov r0, sp
    ldr r3, =SEL_BLOCK
    blx r3
    add sp, #8
    ldr r1, [r4, #PG_SBLOCK]
    cmp r0, r1
    ite eq
    moveq r0, #1
    movne r0, #0
1:  pop {r4, pc}

vk_unshow:                          @ the knobs stay no more (r0, r1)
    adr r1, vk_pg
    movs r0, #0
    strb r0, [r1, #PG_SHOW]
    bx lr

vk_pgdraw:                          @ from vk_drawstate (knob 1's draws on a block's panel): the mark ends on another
    push {r4, r5, r6, lr}           @ preset or timed out, else follows the panel's page (r0-r3, r12)
    adr r4, vk_pg
    ldrb r0, [r4]
    cbz r0, 9f
    ldr r5, [r4, #PG_BLOCK]
    bl vk_pglive
    cbz r0, 8f
    ldr r0, =PANEL
    ldrb r0, [r0, #P_PAGE]
    adds r0, #1
    strb r0, [r4]
    ldrb r0, [r4, #PG_DRAWN]
    cmp r0, #255
    beq 9f
    adds r0, #1
    strb r0, [r4, #PG_DRAWN]
    b 9f
8:  strb r0, [r4]
9:  pop {r4, r5, r6, pc}

vk_code2:
    .ltorg
    .align 2
vk_svals:   .space ENT_N * NSNAP * 4    @ v9: entry i's 8 values (the records' words) at 32 i

@ ---- the padlock ------------------------------------------------------------------------------------------------------
@ The lock's mark: a closed padlock right of knob 1's "Model" label while the selected NAM block's Model is locked;
@ nothing while it is not (no open padlock: there is none in the source, and one on every NAM block would be noise).
@ The drawing (the glyph, its place, the label's signature, the wipe that finds it by its pixels) is savedadodo's, from
@ model_lock.s (savedadodo/hx-unbound-floor, branch savedadodo/nam-padlock, 9585c39); the lock is ours (vk_key).
@ vk_frame: the paint task's one call of the frame present, bl 0x28156870 at 0x28089f56, is a bl to it in the build
@ (savedadodo's hook, his PR 106; before: the trampoline's literal, taken at run time after Look A's boot). It goes on
@ to that trampoline (vk_pnext), whose literal Look A's dials and meters take at boot as ever. A RAM trial takes the
@ literal instead (that bl is not one aligned word) and writes what it found there into vk_pnext. Each finished
@ frame buffer gets each padlock when vk_padwant says so, else a padlock still in it is wiped. vk_padnow does the same
@ to both buffers at a press. Two marks: 0 the Model's (knob 1, first page, PAD1, vk_sig, vk_padon) and 1 the Version
@ knob's (step 2: knob 3, second page, PAD2, vk_sig2, vk_vb + 3); vk_padblit / vk_padhide take the place as an offset.
.equ SCREEN0, 0x281737d8            @ the screens list's first node: bit 0 = the home screen is the active one
.equ STATE60, 0x281852b4            @ the home screen's byte +0x60: 1 in the Action menu / move mode
.equ FB0, 0x285a3f50                @ the two frame buffers (800 x 480, 2 B a pixel)
.equ FB_SIZE, 0xbb800
.equ ROW, 1600                      @ bytes a frame row
.equ PAD_COLOUR, 0x7fff
.equ PRESENT, 0x28156871            @ the frame present's trampoline (ldr.w pc, [pc]), Thumb
.equ PAD1, ((446 * 800 + 103) * 2)  @ the Model's padlock: x 103, y 446 (9 x 10 cells of 2 x 2 pixels, x 103..120,
                                    @ y 446..465): its bottom on the "Model" label's baseline (the label x 33..96, y 444..465),
                                    @ 6 px clear of its last letter (two knobs, step 2; it was x 101, y 448: 2 px low, 4 px)
.equ PAD2, ((446 * 800 + 380) * 2)  @ the Version knob's: x 380, y 446, as the Model's beside knob 3's "Version" (x 292..373)

vk_padcode:
vk_frame:                           @ r0 the finished frame the paint task is about to show
    push {r0-r6, lr}
    mov r4, r0
    bl vk_padone
    pop {r0-r6, lr}
    ldr.w pc, vk_pnext              @ the frame present

vk_padnow:                          @ both frame buffers, now (r0-r3, r12)
    push {r4-r6, lr}
    ldr r4, =FB0
    bl vk_padone
    ldr r4, =(FB0 + FB_SIZE)
    bl vk_padone
    pop {r4-r6, pc}

vk_padone:                          @ r4 a frame: each padlock drawn in it or wiped (r0-r3, r5, r6, r12)
    push {lr}
    movs r0, #0                     @ the Model's
    bl vk_padwant
    movw r1, #(PAD1 & 0xffff)
    movt r1, #(PAD1 >> 16)
    bl vk_padput
    movs r0, #1                     @ the Version knob's
    bl vk_padwant
    movw r1, #(PAD2 & 0xffff)
    movt r1, #(PAD2 >> 16)
    bl vk_padput
    pop {pc}

vk_padput:                          @ r4 a frame, r1 the place, r0 1: the padlock drawn; 0: one there wiped
    cbz r0, 1f
    movs r2, #1
    b vk_padblit
1:  b vk_padhide

@ vk_padwant: r4 a frame, r0 the mark (0 Model, 1 Version) -> r0 1 when its padlock belongs in it: one of the two
@ buffers, its flag (vk_padon / vk_vb + 3: the selected block's knob locked), the home screen on top and not in the
@ Action menu / move mode, the knob panel shown on a block's page (first for the Model, second for the Version), the
@ knob's label in this frame. Nothing of the core is read here (the paint task). (r0-r3)
vk_padwant:
    push {r4, r5, lr}
    mov r5, r0
    ldr r0, =FB0
    cmp r4, r0
    beq 1f
    ldr r0, =(FB0 + FB_SIZE)
    cmp r4, r0
    bne 0f
1:  cbnz r5, 2f
    adr r1, vk_bound                @ vk_padon
    b 3f
2:  adr r1, vk_vb
3:  ldrb r1, [r1, #3]
    cbz r1, 0f
    ldr r1, =SCREEN0
    ldr r1, [r1]
    lsls r1, r1, #31
    bpl 0f
    ldr r1, =STATE60
    ldrb r1, [r1]
    cbnz r1, 0f
    ldr r1, =PANEL
    ldrb r0, [r1, #P_SHOWN]
    cbz r0, 0f
    ldrb r0, [r1, #P_KIND]
    cbnz r0, 0f
    ldrb r0, [r1, #P_PAGE]
    cmp r0, r5
    bne 0f
    mov r0, r5
    bl vk_label
    pop {r4, r5, pc}
0:  movs r0, #0
    pop {r4, r5, pc}

@ vk_label: r4 a frame, r0 the mark -> r0 1 when its knob's label ("Model", knob 1; "Version", knob 3) is drawn in it:
@ 8 of its pixels bright, 4 around them dark (the green field). (r1-r3)
vk_label:
    adr r1, vk_sig
    cbz r0, 0f
    adr r1, vk_sig2
0:  movs r2, #0
1:  ldr r3, [r1, r2, lsl #2]
    ldrh r3, [r4, r3]
    ubfx r3, r3, #5, #5
    cmp r2, #8
    bhs 2f
    cmp r3, #10
    blo 4f
    b 3f
2:  cmp r3, #4
    bhs 4f
3:  adds r2, #1
    cmp r2, #12
    bne 1b
    movs r0, #1
    bx lr
4:  movs r0, #0
    bx lr

@ vk_padhide: r4 a frame, r1 the place -> the padlock wiped (black) if the frame holds a whole one there exactly as drawn;
@ anything else there is left alone. (r0-r3, r5, r6, r12)
vk_padhide:
    push {r1, r7, lr}
    add r7, r4, r1
    movs r5, #0                     @ row
1:  adr r0, vk_pad
    ldrh r6, [r0, r5, lsl #1]
    movs r3, #0                     @ column
2:  rsb r0, r3, #8
    lsr r0, r6, r0
    ands r0, r0, #1
    it ne
    movwne r0, #PAD_COLOUR
    ldrh.w r2, [r7, r3, lsl #2]
    cmp r2, r0
    bne 3f
    adds r3, #1
    cmp r3, #9
    bne 2b
    add.w r7, r7, #(2 * ROW)
    adds r5, #1
    cmp r5, #10
    bne 1b
    ldr r1, [sp]
    movs r2, #0
    bl vk_padblit
3:  pop {r1, r7, pc}

@ vk_padblit: r4 a frame, r1 the place, r2 1 the padlock / 0 its rectangle black. (r0, r3, r5, r6, r12)
vk_padblit:
    push {r7, lr}
    add r7, r4, r1                  @ the cell row's first pixel
    movs r5, #0                     @ row
1:  adr r0, vk_pad
    ldrh r6, [r0, r5, lsl #1]
    movs r3, #0                     @ column
2:  movs r0, #0
    cbz r2, 3f
    rsb r12, r3, #8
    lsr r12, r6, r12
    tst r12, #1
    beq 3f
    movw r0, #PAD_COLOUR
3:  add r12, r7, r3, lsl #2
    strh r0, [r12]
    strh r0, [r12, #2]
    strh r0, [r12, #ROW]
    strh r0, [r12, #(ROW + 2)]
    adds r3, #1
    cmp r3, #9
    bne 2b
    add.w r7, r7, #(2 * ROW)
    adds r5, #1
    cmp r5, #10
    bne 1b
    pop {r7, pc}

vk_code3:                           @ the pad code's end (check_adr)
    .ltorg
    .align 2
vk_pnext:   .word PRESENT               @ where vk_frame goes on (a RAM trial writes the literal it took over)
vk_pad:     .hword 0x07c, 0x0c6, 0x082, 0x082, 0x1ff, 0x1ff, 0x1ef, 0x1ef, 0x1ff, 0x1ff   @ the padlock: 9 bits a row
                                        @ (bit 8 the left column), 10 rows (savedadodo's ml_pad)
    .align 2
vk_sig:     .word (447 * 800 + 33) * 2, (463 * 800 + 34) * 2, (447 * 800 + 48) * 2, (463 * 800 + 49) * 2
            .word (446 * 800 + 77) * 2, (455 * 800 + 78) * 2, (446 * 800 + 95) * 2, (462 * 800 + 96) * 2
            .word (446 * 800 + 40) * 2, (447 * 800 + 65) * 2, (446 * 800 + 86) * 2, (468 * 800 + 50) * 2
                                        @ the "Model" label's pixels in a frame ((y * 800 + x) * 2): 8 bright, 4 dark

@ ---- the Version knob (two knobs, step 2) -----------------------------------------------------------------------------
@ Knob 3 on the second page of a NAM A2 Lite / Lite 16 / Lite 14 block (the first model of its place: path 0). The
@ stock page draw hides that slot (8 parameters: page 2 holds Ch Vol and Polarity): its bl 0x280cde7c(slot, 0) at
@ 0x280ae0f4 goes to vk_slot, which shows and draws knob 3 there instead. The turn handler and the key listener give
@ an empty slot's turns and presses as any knob's (emulator: the turn step gets knob 2, the press arms P_ARM + 2):
@ vk_turn sends knob 3 to vk_vturn, the release table's word for code 14 is vk_key3. Its lock (vk_vb: bound, state,
@ path, padon, the selection word, as vk_bound) starts at every selection from Global Settings > Unbound "Version Knob
@ / Lock" (vk_on2, vk_fld2; default On: locked).
.equ VISIBLE, 0x280cde7d            @ (knob, on): a knob's widgets shown / hidden
.equ NAME_TEXT, 0x280cd805          @ (knob, text): a knob's label
.equ SLIDER_SET, 0x280cd8c5         @ (knob, float 0..1): its slider
.equ SLIDER_KIND, 0x280cd90d        @ (knob, 0): the stock draw's call for a parameter without a controller
.equ TEXT_COLOUR, 0x280cde4d        @ (knob, colour): its value text's colour
.equ STYLE_A, 0x280cd955            @ the page draw's four calls before each knob it draws: (knob, [sp + 0x60]),
.equ STYLE_B, 0x280cd96d            @ (knob, fp), (knob, 0x00ffffff), (knob, [sp + 0x5c])
.equ STYLE_C, 0x280cd88d
.equ STYLE_D, 0x280cd93d
.equ CAT_COLOURS, 0x280f827d        @ (category, out 44 B): the category's colours, the value text's at +0x1c
.equ P_NOSLOT, 0x9c                 @ the panel's word that makes the page draw hide every slot

vk_vcode:
vk_slot:                            @ the page draw's hide of slot r0 (r1 0); r5 the block's descriptor, fp the knob
    cmp r0, #2                      @ colour word, sp the page draw's frame
    bhi 9f
    push {r0-r7, lr}
    sub sp, #48
    ldr r6, =PANEL
    ldrb r0, [r6, #P_KIND]
    cmp r0, #0
    bne 8f
    ldrb r0, [r6, #P_PAGE]
    cmp r0, #1
    bne 8f
    ldr r0, [r6, #P_NOSLOT]         @ every slot hidden for its count: not after a Version step (vk_shown)
    cbnz r0, 0f
    ldr r0, [sp, #48]
    cmp r0, #2
    bne 8f
    b 1f
0:  bl vk_shown
    cmp r0, #0
    beq 8f
1:  bl vk_selkind
    cmp r0, #2
    bne 8f
    ldr r0, [sp, #48]               @ slots 1 and 2 (Ch Vol, Polarity; hidden only by P_NOSLOT): left as they are
    cmp r0, #2
    bne 7f
    mov r7, r1                      @ the version: 0 A2 Lite, 1 Lite 16, 2 Lite 14
    ldr r1, [sp, #(48 + 36 + 0x60)] @ the page draw's colours, as it sets them before each knob it draws
    movs r0, #2
    ldr r3, =STYLE_A
    blx r3
    mov r1, fp
    movs r0, #2
    ldr r3, =STYLE_B
    blx r3
    mvn r1, #0xff000000
    movs r0, #2
    ldr r3, =STYLE_C
    blx r3
    ldr r1, [sp, #(48 + 36 + 0x5c)]
    movs r0, #2
    ldr r3, =STYLE_D
    blx r3
    ldrb r0, [r5, #0xc]             @ then as the knob draw (0x280ad17c) draws a parameter without a controller: the
    mov r1, sp                      @ category's value text colour, the slider kind, shown, the text, the slider, the
    ldr r3, =CAT_COLOURS            @ label
    blx r3
    ldr r1, [sp, #0x1c]
    movs r0, #2
    ldr r3, =TEXT_COLOUR
    blx r3
    movs r1, #0
    movs r0, #2
    ldr r3, =SLIDER_KIND
    blx r3
    movs r1, #1
    movs r0, #2
    ldr r3, =VISIBLE
    blx r3
    adr r1, vk_vnames
    add r1, r1, r7, lsl #3
    movs r0, #2
    ldr r3, =VALUE_TEXT
    blx r3
    movs r1, #0                     @ the slider at the version's place: 0, 0.5, 1
    cmp r7, #0
    beq 1f
    mov r1, #0x3f000000
    cmp r7, #1
    beq 1f
    mov r1, #0x3f800000
1:  movs r0, #2
    ldr r3, =SLIDER_SET
    blx r3
    adr r1, vk_vlabel
    movs r0, #2
    ldr r3, =NAME_TEXT
    blx r3
    bl vk_vpadset
7:  add sp, #48
    pop {r0-r7, pc}
8:  add sp, #48
    pop {r0-r7, lr}
9:  ldr r3, =VISIBLE                @ not ours: hidden, as the stock
    bx r3

vk_vturn:                           @ vk_turn for knob 3: r0 the panel, r2 the delta, r3 1 for press-and-turn
    push {r0-r5, r12, lr}
    ldrb r4, [r0, #P_KIND]
    cbnz r4, 2f
    ldrb r4, [r0, #P_PAGE]
    cmp r4, #1
    bne 2f
    mov r4, r3
    mov r5, r2
    bl vk_selkind
    cmp r0, #2
    bne 2f
    cbnz r4, 1f                     @ press-and-turn: nothing
    ldr r0, =PANEL                  @ knob 3 pressed (armed), or turned since its press: nothing until its release
    ldrb r1, [r0, #(P_ARM + 2)]     @ (the stock's press-and-turn disarms at the third detent, and the detents after
    ldrb r0, [r0, #(P_TURNS + 2)]   @ it, the knob still down, come as plain turns; its count stays until the release)
    orrs r0, r1
    bne 1f
    bl vk_vnow
    cmp r0, #S_LOCKED
    beq 1f                          @ locked: nothing
    mov r0, r5
    bl vk_gate                      @ one twist, one step
    cbz r0, 1f
    bl vk_step                      @ the next version that way, through vk_keep
    bl vk_gated
1:  pop {r0-r5, r12, lr}
    bx lr
2:  pop {r0-r5, r12, lr}
    b.w turn_stock

@ One twist, one step (Nick on the unit, 2026-12-23: a twist ran from A2 Lite past Lite 16 to Lite 14). Every turn event
@ was a step. Now a step takes TG_COUNTS counts one way, as a whole-number knob's (Model) does; counts the other way, or
@ after TG_IDLE without a turn, start again. After a step (a refused one too) the turns are dropped until the knob has
@ rested TG_QUIET, and TG_MIN has passed since the step; a knob that keeps turning steps again after TG_LONG.
.equ TG_COUNTS, 4
.equ TG_QUIET, 25000                @ 0.25 s (TIMER, 10 us)
.equ TG_MIN, 30000                  @ 0.3 s
.equ TG_LONG, 100000                @ 1 s
.equ TG_IDLE, 150000                @ 1.5 s
vk_gate:                            @ r0 the delta of a turn event -> r0 the counts gathered (their sign the way), or 0:
    push {r4-r6, lr}                @ no step (r1-r3, r12)
    mov r5, r0
    adr r4, vk_tg
    ldr r3, =TIMER
    blx r3
    ldr r1, [r4]                    @ since the last turn
    str r0, [r4]
    subs r6, r0, r1
    ldrb r1, [r4, #12]
    cbz r1, 2f
    ldr r1, [r4, #4]                @ since the last step
    subs r0, r0, r1
    ldr r1, =TG_MIN
    cmp r0, r1
    blo 8f
    ldr r1, =TG_LONG
    cmp r0, r1
    bhs 1f
    ldr r1, =TG_QUIET
    cmp r6, r1
    blo 8f
1:  movs r1, #0
    strb r1, [r4, #12]
    str r1, [r4, #8]
2:  ldr r0, [r4, #8]
    ldr r1, =TG_IDLE
    cmp r6, r1
    bhs 3f
    eors r1, r0, r5                 @ the other way
    bpl 4f
3:  movs r0, #0
4:  adds r0, r0, r5
    str r0, [r4, #8]
    cmp r0, #TG_COUNTS
    bge 9f
    cmn r0, #TG_COUNTS
    ble 9f
8:  movs r0, #0
9:  pop {r4-r6, pc}

vk_gated:                           @ a step was made (or refused): the time after it, which its own work took too
    push {r4, lr}                   @ (r0-r3, r12)
    adr r4, vk_tg
    ldr r3, =TIMER
    blx r3
    str r0, [r4]
    str r0, [r4, #4]
    movs r0, #1
    strb r0, [r4, #12]
    pop {r4, pc}

vk_key3:                            @ the listener's release of code 14 (knob 3): r4 the event, r5 the panel
    push {r0-r5, r12, lr}
    ldrb r0, [r5, #P_SHOWN]
    cbz r0, 2f
    ldrb r0, [r5, #P_KIND]
    cbnz r0, 2f
    ldrb r0, [r5, #P_PAGE]
    cmp r0, #1
    bne 2f
    ldrb r0, [r5, #(P_ARM + 2)]
    cbz r0, 2f
    ldrb r0, [r5, #P_HELD]
    cbnz r0, 2f
    bl vk_selkind
    cmp r0, #2
    bne 2f
    movs r0, #0                     @ ours: knob 3 disarmed, as the stock does after a release
    strb r0, [r5, #(P_ARM + 2)]
    strb r0, [r5, #(P_TURNS + 2)]   @ (still armed = at most two detents: a press, as knob 1's)
    bl vk_vnow                      @ a short press: the Version lock toggles
    eor r0, r0, #(S_LOCKED ^ S_AMP)
    bl vk_vbind
    bl vk_vpadset
    bl vk_padnow
    mov r0, r5
    movs r1, #1
    ldr r3, =REDRAW
    blx r3
    pop {r0-r5, r12, lr}
    ldr pc, =KEY_DONE
2:  pop {r0-r5, r12, lr}
    ldr pc, =KEY_STOCK

vk_vpadset:                         @ vk_vb + 3 (the Version knob's padlock) from its lock now (r0-r3)
    push {lr}
    bl vk_vnow
    cmp r0, #S_LOCKED
    ite eq
    moveq r0, #1
    movne r0, #0
    adr r1, vk_vb
    strb r0, [r1, #3]
    pop {pc}

vk_vsel:                            @ a selection: the Version lock starts again from its setting (r3)
    adr r3, vk_vb
    push {r0}
    movs r0, #0
    strb r0, [r3]
    strb r0, [r3, #3]
    adr r3, vk_tg
    str r0, [r3, #8]                @ and no counts gathered (a step's own reselect too: vk_gated follows it)
    pop {r0}
    bx lr

vk_vnow:                            @ -> r0 the Version lock's state for the selected block (r0-r3)
    push {lr}
    bl vk_vlockon
    adr r2, vk_vb
    pop {lr}
    b vk_stnow

vk_vbind:                           @ r0 the Version lock's state, for the selection now (r0-r3)
    adr r2, vk_vb
    b vk_stbind

vk_vlockon:                         @ -> r0 the Version lock setting (0 / 1) (r0)
    push {r1, r12, lr}
    ldr r12, vk_on2
    adr r1, vk_fld2
    bl vk_field
    pop {r1, r12, pc}

vk_code4:                           @ the Version knob's code's end (check_adr)
    .ltorg
    .align 2
vk_on2:     .word 0                     @ the Version lock setting's pack word value address (the build writes it)
vk_vb:      .byte 0, 0, 0, 0            @ the Version lock: 1 = bound, the state, the path, 1 = its padlock wanted
            .word 0                     @ the selection word it is for
vk_fld2:    .byte 0, 0, 0, 0, 0, 0      @ its field: lsb, mask, default - min, min, max, default (the build writes them)
    .align 2
vk_tg:      .word 0, 0, 0               @ vk_gate: the last turn's time, the last step's, the counts gathered
            .byte 0, 0, 0, 0            @ 1 = a step made, its twist not over; pad
vk_vnames:  .asciz "A2 Lite"            @ the value text, 8 bytes each
            .asciz "Lite 16"
            .asciz "Lite 14"
vk_vlabel:  .asciz "Version"
    .align 2
vk_sig2:    .word (445 * 800 + 292) * 2, (464 * 800 + 299) * 2, (457 * 800 + 314) * 2, (464 * 800 + 315) * 2
            .word (455 * 800 + 323) * 2, (458 * 800 + 337) * 2, (444 * 800 + 344) * 2, (458 * 800 + 372) * 2
            .word (454 * 800 + 314) * 2, (457 * 800 + 354) * 2, (447 * 800 + 299) * 2, (468 * 800 + 328) * 2
                                        @ knob 3's "Version" label's pixels: 8 bright, 4 dark (a Floor frame's knob 1
                                        @ "Version", 12-20 floor4 b4, 268 px right)

@ ---- the notice (the lead, 2026-12-21; review 7) ---------------------------------------------------------------------
@ A Version turn refused shows why: "Snapshot 3 has no Lite 16" / "Snapshots 3-8 have no Lite 16" / "Snapshots 1, 3,
@ 5-8 have ..." (the knob: the nearest version that way some snapshot's amp lacks, the playing one's too, and none to step to; a
@ browser card: vk_vok's T 39 7), else "EXP 1 amp has no Lite 16" / "EXP 2 amp ..." / "Footswitch amp ..." (the min or
@ max amp of the Model's controller), or "Amps not read yet" (review 10: one of the block's numbers is not read by the
@ store yet, or cannot be: vk_needs), or "Not enough DSP for A2 Lite" (the stock refused the type change: DSP_FULL).
@ It is the stock's own message in the knob panel's title row (MSG_SHOW, as its "DSP Full!" and "Too many controller
@ assignments!" there): the stock hides the title's texts and icons, shows the message, and at its end (its ticker, or
@ MSG_END) shows them again as they are then, so nothing is drawn over a text and nothing is left. Here it stays 10 s, or
@ until the type changes (vk_keep), another block or preset is selected (vk_nsel), or knob 1 is drawn for another
@ block, preset or type (vk_ndraw). While it is up the stock's title setters skip show and hide, and its end shows the
@ badges as they were when it came, so vk_redraw ends it before a redraw for something else sets the title. Only a message that is still ours is ended (vk_nmine: its text). T 43: who lacks
@ it (vk_nlk's bits; L_UNREAD; L_DSP), the version.
.equ MSG_SHOW, 0x280cd195           @ (text, ms): the title row's message; saves two icons' state, so none may be up
.equ MSG_END, 0x280cd241            @ (): ends the one that is up, if any
.equ MSG_TICKS, 0x281b97dc          @ what is left of it, in 10 ms; 0 none (its ticker 0x280cc74c ends it at 1)
.equ MSG_TEXT, 0x281b8b2c           @ its text widget (+0 the text)
.equ NOTICE_MS, 10000

vk_ncode:
vk_ndsp:                            @ r0 the version, r5 the block: no DSP room for it (r0-r3, r12)
    push {r4-r8, lr}
    mov r8, r0
    movw r6, #L_DSP
    b 0f
vk_notice:                          @ r0 the version, r5 the block: who lacks it, as vk_svers just found (r0-r3, r12)
    push {r4-r8, lr}
    mov r8, r0
    bl vk_slack
    cmp r0, #0
    beq 9f
    mov r6, r0
0:  mov r1, r6
    mov r2, r8
    movs r3, #0
    movs r0, #0x43                  @ T 43: who lacks it, the version
    bl vk_tr
    ldr r3, =MSG_END                @ one that is up ends first (MSG_SHOW would save its hidden icons)
    blx r3
    adr r7, vk_nt
    adr r1, vk_nunr
    tst r6, #L_UNREAD
    beq 71f
    bl vk_ncat
    b 73f
71: adr r1, vk_nfull
    tst r6, #L_DSP
    bne 72f
    ands r0, r6, #0xff
    bne 10f
    adr r1, vk_nexp                 @ no snapshot: the controller
    tst r6, #(L_EXP1 | L_EXP2)
    bne 11f
    adr r1, vk_nfs
11: bl vk_ncat
    tst r6, #L_EXP1
    bne 12f
    tst r6, #L_EXP2
    beq 12f
    movs r0, #'2'                   @ "EXP 1 amp": its number
    strb r0, [r7, #-5]
12: movs r6, #1                     @ " has no "
    b 6f
10: mov r6, r0
    adr r1, vk_nsnap
    bl vk_ncat
    sub r0, r6, #1
    ands r0, r6
    beq 1f
    movs r0, #'s'
    strb r0, [r7], #1
1:  movs r4, #0                     @ the list: each snapshot, three or more in a row as "a-b", ", " between
2:  cmp r4, #8
    bhs 6f
    lsr r0, r6, r4
    tst r0, #1
    beq 5f
    ldrb r0, [r7, #-1]
    cmp r0, #'s'
    beq 3f
    cmp r0, #'t'
    beq 3f
    movs r0, #','
    strb r0, [r7], #1
3:  movs r0, #' '
    strb r0, [r7], #1
    adds r0, r4, #'1'
    strb r0, [r7], #1
    mov r3, r4                      @ the run's end
4:  adds r0, r3, #1
    cmp r0, #8
    bhs 41f
    lsr r1, r6, r0
    tst r1, #1
    beq 41f
    mov r3, r0
    b 4b
41: sub r0, r3, r4
    cmp r0, #2
    blo 5f
    movs r0, #'-'
    strb r0, [r7], #1
    adds r0, r3, #'1'
    strb r0, [r7], #1
    mov r4, r3
5:  adds r4, #1
    b 2b
6:  adr r1, vk_nhas
    sub r0, r6, #1
    ands r0, r6
    beq 72f
    adr r1, vk_nhave
72: bl vk_ncat
    adr r1, vk_vnames
    add r1, r1, r8, lsl #3
    bl vk_ncat
73: movs r0, #0
    strb r0, [r7]
    adr r4, vk_nst                  @ what it is for: the block (the caller's r5), its type, the preset
    str r5, [r4, #4]
    ldr r0, =PRESET_IDX
    ldr r0, [r0]
    str r0, [r4, #8]
    mov r0, r5
    bl vk_blockkind
    orr r0, r1, r0, lsl #4
    strb r0, [r4]
    adr r0, vk_nt
    movw r1, #NOTICE_MS
    ldr r3, =MSG_SHOW
    blx r3
9:  pop {r4-r8, pc}

vk_ncat:                            @ r7 the text's end, r1 a string: copied, r7 its new end (r0, r1)
    ldrb r0, [r1], #1
    cbz r0, 1f
    strb r0, [r7], #1
    b vk_ncat
1:  bx lr

vk_nmine:                           @ -> r0 1: the message up is the notice (its text) (r1-r3)
    ldr r0, =MSG_TICKS
    ldr r0, [r0]
    cbz r0, 3f
    ldr r1, =MSG_TEXT
    ldr r1, [r1]
    cbz r1, 2f
    adr r2, vk_nt
1:  ldrb r0, [r1], #1
    ldrb r3, [r2], #1
    cmp r0, r3
    bne 2f
    cmp r0, #0
    bne 1b
    movs r0, #1
    bx lr
2:  movs r0, #0
3:  bx lr

vk_nclear:                          @ the notice ends, the title back now: from a knob turn or a card (r0-r3, r12)
    push {r4, lr}
    bl vk_nmine
    cbz r0, 1f
    ldr r3, =MSG_END
    blx r3
1:  pop {r4, pc}

vk_nsel:                            @ r5 the block a selection store is for: another block's or preset's ends it: its
    push {r4, lr}                   @ ticks run out, so the stock's ticker ends it (a store may come from any task: no
    bl vk_nmine                     @ GUI call here) (r0-r3, r12)
    cbz r0, 9f
    adr r0, vk_nst
    ldr r1, [r0, #4]
    cmp r1, r5
    bne vk_ncut
    ldr r1, [r0, #8]
    ldr r0, =PRESET_IDX
    ldr r0, [r0]
    cmp r0, r1
    beq 9f
vk_ncut:
    ldr r0, =MSG_TICKS
    movs r1, #1
    str r1, [r0]
9:  pop {r4, pc}

vk_redraw:                          @ the panel's redraw (panel, full), its first instruction a b.w here: a notice of
    push {r0, r1, r4, lr}           @ another block, preset or type ends before the title's setters run
    bl vk_nmine
    cbz r0, 1f
    adr r4, vk_nst
    ldr r0, =SEL_WORD
    ldr r0, [r0]
    ldr r1, [r4, #4]
    cmp r0, r1
    bne 0f
    ldr r1, =PRESET_IDX
    ldr r1, [r1]
    ldr r2, [r4, #8]
    cmp r1, r2
    bne 0f
    ldr r1, =PANEL
    ldrb r1, [r1, #P_KIND]
    cbnz r1, 1f
    bl vk_blockkind
    orr r0, r1, r0, lsl #4
    ldrb r1, [r4]
    cmp r0, r1
    beq 1f
0:  ldr r3, =MSG_END
    blx r3
1:  ldr r4, =PANEL
    ldrb r0, [r4, #P_KIND]
    cbz r0, 3f
    bl vk_unshow                    @ another kind of panel (the Action menu) drawn over them: they stay no more, the full
    b 2f                            @ redraw back to the block's parameters wipes as the stock's
3:  ldr r1, [sp, #4]                @ a full redraw hides every widget first; while page 2's knobs stay (vk_shown: the
    cbz r1, 2f                      @ reset comes inside the type change, the step's own full redraw after it), not
    ldr r0, [r4, #P_NOSLOT]
    cbz r0, 2f
    ldrb r0, [r4, #P_PAGE]
    cmp r0, #1
    bne 2f
    bl vk_shown
    cbz r0, 2f
    bl vk_selkind
    cmp r0, #2
    bne 2f
    movs r0, #0
    str r0, [sp, #4]
2:  pop {r0, r1, r4, lr}
    push.w {r4-r11, lr}             @ (the instruction the b.w is on)
    ldr pc, =REDRAW_REST

vk_ndraw:                           @ r5 knob 1's descriptor, from its draw: another block selected, another preset, or
    push {r4, lr}                   @ on a block's panel another type (a NAM block no longer, another version) ends it
    bl vk_nmine                     @ (r0-r3, r12)
    cmp r0, #0
    beq 9b
    adr r4, vk_nst
    ldr r0, =SEL_WORD
    ldr r0, [r0]
    ldr r1, [r4, #4]
    cmp r0, r1
    bne vk_ncut
    ldr r0, =PRESET_IDX
    ldr r0, [r0]
    ldr r1, [r4, #8]
    cmp r0, r1
    bne vk_ncut
    ldr r0, =PANEL
    ldrb r0, [r0, #P_KIND]
    cmp r0, #0
    bne 9b
    ldr r0, [r5]                    @ the preset id: bytes 1..4
    lsrs r0, r0, #8
    ldrb r1, [r5, #4]
    orr r0, r0, r1, lsl #24
    bl vk_kind
    orr r0, r1, r0, lsl #4
    ldrb r1, [r4]
    cmp r0, r1
    bne vk_ncut
    pop {r4, pc}

vk_ncode_end:
    .ltorg
    .align 2
vk_nst:     .byte 0, 0, 0, 0            @ the notice: its block's type (kind << 4 | place)
            .word 0                     @ the block it is for
            .word 0                     @ the preset
vk_nsnap:   .asciz "Snapshot"
vk_nhas:    .asciz " has no "
vk_nhave:   .asciz " have no "
vk_nexp:    .asciz "EXP 1 amp"
vk_nfs:     .asciz "Footswitch amp"
vk_nunr:    .asciz "Amps not read yet"
vk_nfull:   .asciz "Not enough DSP for "
vk_nt:      .space 64                   @ the text (at most "Snapshots 1, 2, 4, 5, 7, 8 have no Lite 16", 42;
                                        @ the stock copies 64 B)
    .align 2
