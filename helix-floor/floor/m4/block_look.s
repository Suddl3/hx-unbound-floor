@ block_look.s: per-block looks for Focus View (NAM_EMMC_ART=1, block_look.py; docs/PICTURE_STORE.md "The block table").
@ "In stored preset P, the block with model M shows background B and picture X": the block table at BL_SEC on the card,
@ read once (the first Focus View paint) into BLT, free SDRAM right after the scene table's copy (STB). The Focus module
@ (focus_emmc.s) does not grow: the build rewrites two of its instructions in place,
@   fe_bg's `bl fe_stored` -> `bl fe_choose` (the background: block > preset > model),
@   fe_img's `movw r1, #0xffff` at fe_nonam -> `bl fe_pick` (the picture: the block's, else as before),
@ and this module goes in the seg0 cave (or after segment 1 when the cave is full: stage_main.py).
@ Table: "HXBL", +4 u16 count (at most BL_MAX), +6 u16 format 1, +8 count x {u32 key, u32 value}.
@   key = stored preset (setlist * 128 + preset, STORED_WORD) << 16 | who; who = the model's preset id, or 0x8000 | capture
@   number (its Model, 1..128) for a NAM block (any NAM preset id: focus_emmc's nam_slot, when the picture store's header
@   has its NAM marker at FNAM_PID). 0xffffffff: an empty entry.
@   value byte 0 the background (0xff no say: the preset's, then the model's; 0xfe the model's own slot, even over the
@   preset's), byte 1 spare, bytes 2-3 the picture (0xffff no say).
@ No table on the card (or a failed read, or a wrong magic): an empty table is put in BLT, so the tools can fill it live;
@ with no entries nothing is looked up and Focus View draws exactly as before.
.syntax unified
.thumb
.text
.equ READ, 0x1000504d               @ (buffer, sector, count) -> < 0 on error
.equ PRESET_OBJ, 0x28114a1d
.equ PARAM_FN, 0x2813aab9           @ (ctx, block id, query, out): the block title's parameter reader
.equ STORED_WORD, 0x281ee64c        @ setlist * 128 + preset (focus_emmc.s)
.equ HDR, 0x29900000                @ the picture store header's copy (focus_emmc.s)
.equ FNAM_PID, 1784                 @ header: u16 the NAM marker, a NAM preset id + 1 (0: no capture table)
.equ BLT, 0x29902400                @ the block table's copy: 3072 bytes, after STB (0x29902000, 1 KB)
.equ BL_SEC, 0x45fff8               @ 6 sectors, between the manifest (0x45fff0) and the scene table (0x45fffe)
.equ BL_SECS, 6
.equ MAGICBL, 0x4c425848            @ "HXBL"
.equ BL_MAX, 383
.equ STORED_MAX, 1016
.global fe_choose, fe_pick

bl_stored:
    .word 0                         @ fe_stored's address in the Focus module, Thumb bit set (the build fills it)
bl_namslot:
    .word 0                         @ nam_slot's address in the Focus module, Thumb bit set (the build fills it)
bl_state:
    .word 0                         @ 0: the table not read yet, 1: read (or an empty one put there)

@ fe_choose (fe_bg's `bl fe_stored`): r0 the model's preset id, r11 the selected block's id -> r0 the background that wins
@ over the model's slot, 0xff none. Keeps r4-r11 (clobbers r1-r3, r12), as fe_stored.
.thumb_func
fe_choose:
    push {r4, lr}
    mov r4, r0
    bl fe_look
    adds r1, r0, #1
    beq fc_stored                   @ no entry
    uxtb r0, r0
    cmp r0, #0xff
    beq fc_stored                   @ no say on the background
    cmp r0, #0xfe
    it eq
    moveq r0, #0xff                 @ the model's own slot, over the preset's scene
    pop {r4, pc}
fc_stored:
    mov r0, r4
    pop {r4, lr}
    adr r12, bl_stored
    ldr r12, [r12]
    bx r12                          @ the preset's scene, as before (fe_stored returns to fe_bg)

@ fe_pick (fe_img's `movw r1, #0xffff` at fe_nonam): r8 the model's preset id, r9 its picture, r11 the selected block's id
@ -> r9 the block entry's picture when it has one, r1 0xffff (the replaced instruction). Keeps r4-r11 but r9.
@ Only a picture the store has: its index below the header's picture count (HDR+6, auto/floor_emmc_art.py build); a
@ larger one would read other sectors of the store, or past the card's end. 0xffff (no say; -1, no entry, gives it too)
@ is never below the count.
.thumb_func
fe_pick:
    push {r4, lr}
    mov r0, r8
    bl fe_look
    lsrs r0, r0, #16
    ldr r1, =HDR
    ldrh r1, [r1, #6]               @ the store's picture count
    cmp r0, r1
    it lo
    movlo r9, r0
    movw r1, #0xffff
    pop {r4, pc}

@ fe_look: r0 the model's preset id, r11 the selected block's id -> r0 the block's entry value, -1 none. A NAM block
@ (focus_emmc's nam_slot: a NAM preset id, the store's NAM marker set) is looked up by its Model number first, then by
@ its model. Keeps r4-r11.
fe_look:
    push {r4-r6, lr}
    mov r4, r0
    bl bl_load
    ldr r5, =BLT
    ldrh r0, [r5, #4]
    cbz r0, fl_none                 @ no entries: nothing to look up (and no query)
    ldr r2, =HDR + FNAM_PID
    ldrh r2, [r2]                   @ the store's NAM marker
    mov r0, r4
    mov r1, r11
    ldr r3, bl_namslot
    blx r3                          @ r1 its Model - 1 when it is a NAM block (lo)
    bhs fl_model
    adds r0, r1, #1
    orr r0, r0, #0x8000
    bl fe_block
    adds r1, r0, #1
    bne fl_out
fl_model:
    mov r0, r4
    bl fe_block
    b fl_out
fl_none:
    mov r0, #-1
fl_out:
    pop {r4-r6, pc}

@ fe_block: r0 who -> r0 the value of the entry {STORED_WORD << 16 | who}, -1 none (a table that is not format 1, holds
@ more than BL_MAX entries, or a stored preset past STORED_MAX: none). Clobbers r1-r3.
fe_block:
    ldr r1, =BLT
    ldr r2, [r1]
    ldr r3, =MAGICBL
    cmp r2, r3
    bne fk_none
    ldr r2, [r1, #4]
    lsrs r3, r2, #16
    cmp r3, #1
    bne fk_none                     @ another format
    uxth r2, r2
    movw r3, #BL_MAX
    cmp r2, r3
    bhi fk_none
    ldr r3, =STORED_WORD
    ldr r3, [r3]
    cmp r3, #STORED_MAX
    bhs fk_none
    orr r0, r0, r3, lsl #16
    adds r1, #8
fk_scan:
    cbz r2, fk_none
    ldr r3, [r1], #8
    cmp r3, r0
    beq fk_hit
    subs r2, #1
    b fk_scan
fk_hit:
    ldr r0, [r1, #-4]
    bx lr
fk_none:
    mov r0, #-1
    bx lr

@ bl_load: the first call reads the table into BLT; anything but a format-1 "HXBL" (or a failed read) leaves an empty table
@ there instead. Read once a boot, as the scene table. Clobbers r0-r3, r12.
bl_load:
    adr r12, bl_state
    ldr r0, [r12]
    cbz r0, bll_read
    bx lr
bll_read:
    push {r4, lr}
    movs r0, #1
    str r0, [r12]
    ldr r4, =BLT
    mov r0, r4
    ldr r1, =BL_SEC
    movs r2, #BL_SECS
    ldr r3, =READ
    blx r3
    ldr r1, [r4]
    ldr r2, =MAGICBL
    cmp r0, #0
    it ge
    cmpge r1, r2
    beq bll_done
    mov r0, #0x10000                @ format 1, no entries
    str r0, [r4, #4]
    str r2, [r4]
bll_done:
    pop {r4, pc}
.ltorg
