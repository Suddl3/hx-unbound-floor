@ focus_emmc.s: Focus View's picture from the eMMC picture store, built into the firmware (NAM_EMMC_ART=1, focus_emmc.py).
@ It sits after segment 1's bytes (local SRAM 0x1008ba38: that bank's tail held only the boot memory test's pattern at
@ run time), and the build writes a jump to fe_img over the DSP meter module's focus_img. fe_img is entered as focus_img
@ is (r4 the frame, from focus_fill in the paint task).
@ The store (auto/floor_emmc_art.py write) starts at sector STORE: sector 0 = "HXPC" + 12 bytes, then {u16 S, u16 preset
@ ids, u32 first picture sector, u16 map[preset id]} (0xffff none); each S x S RGB555 picture on whole sectors.
@ On the first call the store's 8 header sectors are read into HDR (free SDRAM); no store: nothing is drawn, ever (until
@ a restart). Then as emmc_art.s: the selected block's preset id (as focus_pid), its picture read into CACHE when it
@ changed (the firmware's own sector read, under the card's mutex) and copied into the frame centred at x 400, its
@ middle at y CENTRE_Y.
.syntax unified
.thumb
.text
.equ SEL_BLOCK, 0x281043e9
.equ MEMSET, 0x28155f35
.equ PRESET_OBJ, 0x28114a1d
.equ BLOCK_DESC, 0x28148ccd
.equ READ, 0x1000504d               @ (buffer, sector, count) -> < 0 on error
.equ STORE, 0x400000
.equ HDR, 0x29900000                @ free SDRAM (boot memory test pattern at run time)
.equ CACHE, 0x29910000              @ one picture, up to 256 x 256
.equ MAGIC, 0x43505848              @ "HXPC"
.equ ROW, 1600
.equ CENTRE_X, 400
.equ CENTRE_Y, 196
.equ BGCACHE, 0x29940000            @ one background, up to 0xc0000 B (to the icon store's RAM at TBL)
.equ BGMAX, 0xc0000
.equ HDR_SECS, 12                   @ header sectors read on the first call (4096 B held set A only)
.equ FNAM_PID, 1784                @ this store's header: u16 the NAM marker, a NAM preset id + 1 (0: no capture table); +1792 u16 picture[128] by Model
.equ FNAM_TAB, 1792
.equ SETB_MAP, 3072                 @ set B (theme pack): u16 map[preset id] here, u8 slot[preset id] at SETB_SLOT (ids <= 1000)
.equ SETB_SLOT, 5072
.equ IO_DRAW, 0x28035001            @ io_art.py HOME: (r0 the frame, r1 the centre's row) draws the input or output chosen
.equ IO_DESC, 0x28035005            @ ... HOME + 4: BLOCK_DESC with row B's own input and output told from the split and the merge
.equ BG_HDR, 2048                   @ in the header read at HDR: "HXBG", u16 count, u16 sectors a background, u32 first sector,
.equ MAGICBG, 0x47425848            @ u16 y0, u16 rows, then u8 slot[preset id] (0xff none); the PC side is bg_store.py
.equ STORED_SEC, 0x45fffe           @ the per-preset scene table, 2 sectors just before the backgrounds: "HXSB", +4 u16 N (at most
.equ MAGICSB, 0x42535848            @ 1016), +6 spare, +8 u8 scene[N] by stored preset (setlist * 128 + preset), 0xff none; read once
.equ STB, 0x29902000                @ ... into free SDRAM (the header's 6 KB at HDR end at 0x29901800)
.equ STORED_WORD, 0x281ee64c        @ the stored preset the firmware is on: setlist * 128 + preset (a 32-bit word at the head of its preset record)
.equ STB_MAX, 1016
.global fe_img, fe_hook


@ ---- block icons: the picture of each path block's model inside its frame (NAM_EMMC_ART=1) -------------------------
@ fe_hook replaces the DSP meter's Focus View lines at the end of its paint (dm_paint: r5 the home view, r4 the frame; the
@ build, or auto/floor_emmc_art.py live, writes `mov r0, r5; mov r1, r4; bl fe_hook` over them). Focus View on: focus_fill as
@ before. Off: for each of the 32 block image widgets (view + 0x64 + 0x4c0 path + 0x4c slot: visible, 48 x 48 = a block frame
@ image, index at +0) the model's small picture goes inside the stock frame, which stays as it is: the 38 x 38 inside is
@ blanked, the 36 x 36 picture drawn on it (not dimmed on the bypassed frames, found by the image index in the
@ store's bitmap). The block's preset id comes from the same lookup as the block title's (block id 10 (2 path + slot / 8) +
@ slot % 8 + 1). Icon store at ICON_STORE (auto/floor_emmc_art.py icons): sector 0: "HXPI", +4 u16 S, +6 u16 preset ids,
@ +8 u32 first picture sector, +12 u16 pictures, +14 u16 sectors a picture, +16 bitmap of the Off frame images (1024 bits),
@ +144 u16 map[preset id]; the pictures go to TBL + 0x1000 on first use. No store: nothing is drawn.
.equ ICON_STORE, 0x440000
.equ TBL, 0x29A00000
.equ MAGICI, 0x49505848             @ "HXPI"
.equ HDR_SEC, 10                    @ header sectors; the pictures follow it in RAM
.equ MAXSEC, 10230                  @ picture sectors that fit: 0x29a00000 + 10 sectors up to 0x29f00000 (live code)
.equ NAM_PID, 1912                  @ header: u16 the NAM marker, a NAM preset id (0: no capture table); +1920 u16 picture[128] by Model
.equ NAM_TAB, 1920
.equ NAM_N, 6                       @ nam_ids' count
.equ REQUEST, 0x2808a061             @ (1, 0): another paint of the home view
.equ SET_PICTURE, 0x2808e605        @ (picture widget, picture id): the stock setter, which always marks the widget to be painted again
.equ NAM_RGB, 0x3d9f                @ NAM's colour (title_row.py NAM_COLOUR), RGB555
.equ COLOURS, 2304                  @ header: u16 category colour[1024] by stock frame image index
.equ TR_SHOWS, 0x28030015           @ title_row.py HOME + 20: (preset id, Model - 1) -> nam_slot's answer, for a picture
.equ PICTURES_AT, 0x284e8a68         @ pictures_settings.py AT: pack word 62's value, Block Pictures its bit 11
.equ PICTURES_OFF, 21               @ OFF_IS: the word's magic and the bit at Off
.equ FOCUS_LSB, 12                  @ Focus View's setting, in the same word
.equ SHORT, 248                     @ Focus View's rows with Look A: y 52 .. 299
.equ LENT, 140                      @ from dm_cfg (floor_dsp_meter.s): Focus View's flag reads off for a paint
.equ PARAM_FN, 0x2813aab9           @ (ctx, block id, query, out): the block title's parameter reader

.thumb_func
fe_hook:                            @ r0 the home view, r1 the frame
    push {r4-r11, lr}
    sub sp, #0x6c                   @ 36 + 108: external calls stay 8-byte aligned; [sp] the block descriptor (0x34 B), [sp, #0x38] a pointer,
                                    @ [0x3c] the colour, [0x44] the NAM knob query (12 B), [0x50] its answer (12 B)
    mov r4, r1
    mov r5, r0
    adr.w r12, dm_cfg_p
    ldr r0, [r12]
    ldrb r0, [r0, #2]               @ Focus View (dm_cfg + 2)
    cbz r0, fh_icons
    bl fe_fill                      @ focus_fill (r4 the frame), marking the scene for fe_pre
    nop
    b fh_out
fh_icons:
    ldr r0, [r12, #8]               @ fi_state: 0 not loaded, 1 ready, 2 no store
    cmp r0, #1
    beq fh_go
    bhi fh_out
    ldr r6, =TBL
    mov r0, r6
    ldr r1, =ICON_STORE
    movs r2, #HDR_SEC
    ldr r3, =READ
    blx r3
    cmp r0, #0
    blt fh_fail
    ldr r0, [r6]
    ldr r1, =MAGICI
    cmp r0, r1
    bne fh_fail
    ldrh r8, [r6, #12]
    ldrh r0, [r6, #14]
    ldrh r1, [r6, #4]               @ the store's own numbers are checked before they size a read or a copy: S 1..44 (the
    subs r2, r1, #1                 @ frame's inside), the sectors a picture holds S x S pixels, and the pictures fit the RAM
    cmp r2, #43                     @ set aside (TBL up to the live code at 0x29f00000)
    bhi fh_fail
    mul r1, r1, r1
    lsls r1, r1, #1
    lsls r2, r0, #9
    cmp r1, r2
    bhi fh_fail
    mul r8, r0, r8                 @ sectors of pictures
    movw r1, #MAXSEC
    cmp r8, r1
    bhi fh_fail
    ldr r9, [r6, #8]                @ their first sector
    add.w r10, r6, #(HDR_SEC * 512)
fh_chunk:
    cmp r8, #0
    beq fh_loaded
    mov r11, r8
    cmp r11, #1024
    it hi
    movhi r11, #1024
    mov r0, r10
    mov r1, r9
    mov r2, r11
    ldr r3, =READ
    blx r3
    cmp r0, #0
    blt fh_fail
    add r10, r10, r11, lsl #9
    add r9, r11
    sub r8, r11
    b fh_chunk
fh_loaded:
    movs r0, #1
    b fh_state
fh_fail:
    movs r0, #2
fh_state:
    adr.w r12, dm_cfg_p
    str r0, [r12, #8]
    cmp r0, #1
    bne fh_out
fh_go:
    ldr r6, =TBL
    add r0, sp, #0x64
    ldr r3, =SEL_BLOCK
    blx r3
    str r0, [sp, #0x64]             @ the selected block's id from the model: the stock hides its own outline on a Home press
    movs r7, #0                     @ i: 16 path + slot
fh_loop:
    nop.w                           @ (what follows stays at its offset)
    lsrs r0, r7, #4
    mov.w r1, #0x4c0
    mul r0, r0, r1
    and r1, r7, #15
    movs r2, #0x4c
    mla r0, r1, r2, r0
    add r0, r5
    add.w r8, r0, #0x64             @ the slot's image widget
    ldrb.w r0, [r8, #0x1d]
    cmp r0, #0
    beq fh_next                     @ hidden
    ldr r0, [r8, #0x14]
    ldr r1, [r8, #0x18]
    cmp r0, #48
    bne fh_mvchk
    cmp r1, #48
    bne fh_next
    b fh_isblk
fh_mvchk:
    cmp r0, #52
    bne fh_next
    cmp r1, #68
    bne fh_next                     @ not a block frame (the splits, the inputs and outputs). 52 x 68: the move frame the stock draws for
fh_isblk:                           @ the block lifted with the Action button (the frame is its top 52 rows): the model's picture goes in too
    ldr r9, [r8]                    @ its image index
    cmp r9, #1024
    bhs fh_next
    lsrs r0, r7, #4
    lsls r0, r0, #1
    and r1, r7, #15
    add.w r0, r0, r1, lsr #3
    movs r2, #10
    mul r0, r0, r2
    and r1, r1, #7
    add r0, r1
    adds r0, #1
    mov r10, r0                     @ the block id
    str r0, [sp, #0x68]
    mov r0, sp
    movs r1, #0
    movs r2, #0x34
    ldr r3, =MEMSET
    blx r3
    ldr r3, =PRESET_OBJ
    blx r3
    mov r1, r10
    mov r2, sp
    ldr r3, =BLOCK_DESC
    blx r3
    cmp r0, #0
    blt fh_next                     @ no block
    ldr r0, [sp]
    lsrs r0, r0, #8
    ldrb r1, [sp, #4]
    orr r0, r0, r1, lsl #24         @ the preset id (-1: an empty block)
    ldrh r1, [r6, #6]
    cmp r0, r1
    bhs fh_next
    ldrh r2, [r6, #NAM_PID]         @ the icon store's NAM marker (0: no capture table)
    mov r1, r10
    bl nam_shown                    @ a NAM block: the icon of its Model's capture (lo), else the model's
    add.w r2, r6, #144
    ittt lo
    addlo.w r2, r6, #NAM_TAB
    movlo r0, r1
    movwlo r3, #NAM_RGB             @ r3 (0 from nam_slot): its outline's colour, or 0: the category's
    ldrh r10, [r2, r0, lsl #1]      @ its picture
fh_pic:
    bl fe_off                       @ Block Pictures at Off: no block has a picture
    beq.w fe_gone
    nop                             @ (what follows stays at its offset)
    ldrh r1, [r6, #12]
    cmp r10, r1
    bhs fe_gone                     @ no picture (0xffff), or a map entry past the stored ones
    lsrs r0, r9, #3
    add r0, r6
    ldrb r0, [r0, #16]
    and r1, r9, #7
    lsrs r0, r0, r1
    and r11, r0, #1                 @ 1: a bypassed frame
    bl fe_had                       @ this frame shows a picture (fe_pics); r1 = the colours; r3 kept
    ldrh r1, [r1, r9, lsl #1]       @ this frame image's category colour (RGB555, 0: none)
    cbz r3, fh_colour
    mov r1, r3
fh_colour:
    ubfx r0, r1, #10, #5
    lsls r0, r0, #20
    ubfx r2, r1, #5, #5
    orr r0, r0, r2, lsl #10
    and r2, r1, #31
    orr r0, r0, r2                  @ spread: 5-bit channels in 10-bit fields, for one multiply
    str r0, [sp, #0x3c]
    ldrh r9, [r6, #4]               @ S
    ldrh r1, [r6, #14]
    lsls r1, r1, #9
    mul r1, r10, r1
    add r1, r6
    add.w r10, r1, #(HDR_SEC * 512) @ the picture's pixels
    ldrb r3, [r8, #0x1c]            @ the widget's centre, as the meter's labels find it
    movs r2, #3
    udiv r1, r3, r2
    mls r0, r1, r2, r3
    ldr r2, [r8, #0x14]
    mul r0, r0, r2
    ldr r3, [r8, #0xc]
    sub.w r3, r3, r0, asr #1
    add.w r3, r3, r2, asr #1        @ centre x
    ldr r2, [r8, #0x18]
    mul r1, r1, r2
    ldr r0, [r8, #0x10]
    sub.w r0, r0, r1, asr #1
    add.w r0, r0, r2, asr #1        @ centre y
    cmp r2, #68                     @ the lifted block's move frame: 52 x 68 centred on the slot, its frame the top 52 rows
    it eq
    subeq r0, r0, #8
    sub.w r1, r3, r9, lsr #1
    subs r1, #1                     @ the blanked square's left
    sub.w r2, r0, r9, lsr #1
    subs r2, #1                     @ its top
    movw r12, #800
    mla r2, r2, r12, r1
    add.w r12, r4, r2, lsl #1       @ its first pixel
    str r12, [sp, #0x38]
    ldr r0, [r8, #0x18]
    cmp r0, #68
    bne fh_stdfr
    movs r1, #0                     @ the move frame: drawn as not selected, with no outline recolour and no second border (both are
    str r1, [sp, #0x40]             @ laid out for the 48 square frame); the stock white frame stays
    b fh_blank
fh_stdfr:
    lsrs r2, r9, #1
    rsb r2, r2, #23                @ the frame (48 square) starts this many pixels before the blanked square
    movw r0, #1602
    mul r2, r2, r0
    sub.w r0, r12, r2               @ the frame's first pixel
    ldr r1, [sp, #0x68]             @ the selected block = the model's selected id (not the stock outline: Home hides that one)
    ldr r2, [sp, #0x64]
    cmp r1, r2
    ite eq
    moveq r1, #1
    movne r1, #0
    str r1, [sp, #0x40]             @ 1: the selected block
    str r0, [sp, #0x60]
    cbz r1, fh_nosel
    bl fe_put
    nop.w                           @ (fe_put) where this slot's border is drawn (fe_old takes it away at the next paint)
fh_nosel:
    ldr r1, [sp, #0x3c]
    cbz r1, fh_noring               @ no category colour: the frame stays as it is
    bl fh_ring                      @ the frame's outline in the category colour
fh_noring:
    ldr r0, [sp, #0x60]
    ldr r1, [sp, #0x40]
    bl fh_outer                     @ the selected frame's second border, white, outside the first (black again when not selected)
fh_blank:
    ldr r0, [sp, #0x38]
    adds r2, r9, #2
    movs r1, #0
fh_er_row:
    mov r12, r0
    adds r3, r9, #2
fh_er_px:
    strh r1, [r12], #2
    subs r3, #1
    bne fh_er_px
    add.w r0, r0, #1600
    subs r2, #1
    bne fh_er_row
    ldr r0, [sp, #0x38]
    addw r0, r0, #1602             @ one row and one pixel in: the picture's first pixel
    ldr r1, [sp, #0x40]
    lsls r1, r1, #1
    orr r1, r1, r11                 @ selected * 2 + bypassed
    adr.w r8, dm_cfg_p
    add.w r8, r8, r1, lsl #3
    ldr lr, [r8, #0x10]             @ the state's dim_mask
    ldr r8, [r8, #0xc]              @ and dim_shift
    mov r2, r9
fh_ar_row:
    mov r12, r0
    mov r3, r9
fh_ar_px:
    ldrh r1, [r10], #2
    lsrs r11, r1, r8
    ands r11, r11, lr
    subs r1, r1, r11                @ v - ((v >> dim_shift) & dim_mask): shift 1 mask 0x3def = half, shift 2 mask 0x1ce7 = three quarters, mask 0 = full
    strh r1, [r12], #2
    subs r3, #1
    bne fh_ar_px
    add.w r0, r0, #1600
    subs r2, #1
    bne fh_ar_row
    b fh_next
fh_next:
    adds r7, #1
    cmp r7, #32
    bne fh_loop
fh_out:
    add sp, #0x6c
    pop {r4-r11, pc}

@ fh_ring: the outline of a 48 x 48 block frame (r0 its first pixel, r1 the category colour spread as above): the 4 pixel band
@ round the edge, where every grey pixel (the stock outline: a grey of 16 in 5 bits on a plain frame, 31 = white on the selected
@ one, 6 on the bypassed ones, in between at the edges) becomes the category colour: all of it on an enabled frame (selected or
@ not), 12/32 of it on a bypassed one (a category without a colour, 0, is left as it is).
fh_ring:
    push {r4-r9, lr}
    movw r4, #0x7c1f
    movt r4, #0x01f0                @ the fields' mask after the shift by 5
    movw r5, #0x4010
    movt r5, #0x0100                @ 16 in each field: rounding
    movs r6, #0
fr_row:
    mov r7, r0
    cmp r6, #4
    blo fr_full
    cmp r6, #44
    bhs fr_full
    movs r8, #4
    bl fr_run
    add.w r7, r7, #80
    movs r8, #4
    bl fr_run
    b fr_next
fr_full:
    movs r8, #48
    bl fr_run
fr_next:
    add.w r0, r0, #1600
    adds r6, #1
    cmp r6, #48
    bne fr_row
    pop {r4-r9, pc}
fr_run:                             @ r7 pixel, r8 count
    ldrh r2, [r7]
    and r3, r2, #31
    ubfx r9, r2, #5, #5
    cmp r3, r9
    bne fr_skip
    ubfx r9, r2, #10, #5
    cmp r3, r9
    bne fr_skip
    cmp r3, #0
    beq fr_skip
    cmp r11, #0
    bne fr_byp
    cmp r3, #16                     @ an enabled frame: the whole colour (the stock outline is a grey of 16, white 31 when selected)
    it hi
    movhi r3, #16
    lsls r3, r3, #1
    b fr_lin
fr_byp:
    cmp r3, #6                      @ a bypassed frame: 12/32 of the colour, selected or not
    it hi
    movhi r3, #6
    lsls r3, r3, #1                 @ doubled: 12/32
fr_lin:
    mul r2, r1, r3
    add r2, r5
    lsrs r2, r2, #5
    and r2, r2, r4
    lsrs r3, r2, #10
    and r3, r3, #0x7c00
    lsrs r9, r2, #5
    and r9, r9, #0x3e0
    orr r3, r3, r9
    and r9, r2, #31
    orr r3, r3, r9
    strh r3, [r7]
fr_skip:
    adds r7, #2
    subs r8, #1
    bne fr_run
    bx lr

@ fh_outer: the selected frame's second border (r0 the frame's first pixel, r1 = 1 selected): a 2 pixel white border one pixel outside the
@ 48 x 48 frame (a black gap between the two), rounded to follow its corners (outer radius 9 on the 54 x 54 box; the tables
@ fo_tab give, for the top 9 rows, the first column of the border and of its inner edge; the bottom 9 rows mirror them). Every call
@ first wipes the whole square ring (the stock paint does not clean outside a block's own image): black, except at the path
@ line's middle rows (frame rows 22..25), where the line's own pixel (the one just outside the ring) is put back.
fh_outer:
    push {r4-r9, lr}
    mov r3, r1
    movs r4, #0
    movw r1, #4806                  @ 3 rows and 3 columns before the frame
    subs r5, r0, r1
    movs r6, #0
fo_row:
    cmp r6, #3
    blo fo_full
    cmp r6, #51
    bhs fo_full
    subs r7, r6, #25                @ frame row 22 is row index 25
    cmp r7, #4
    bhs fo_side
    ldrh r2, [r5, #-2]
    strh r2, [r5]
    strh r2, [r5, #2]
    strh r2, [r5, #4]
    ldrh r2, [r5, #108]
    strh r2, [r5, #102]
    strh r2, [r5, #104]
    strh r2, [r5, #106]
    b fo_next
fo_side:
    strh r4, [r5]
    strh r4, [r5, #2]
    strh r4, [r5, #4]
    strh r4, [r5, #102]
    strh r4, [r5, #104]
    strh r4, [r5, #106]
    b fo_next
fo_full:
    mov r7, r5
    movs r2, #54
fo_px:
    strh r4, [r7], #2
    subs r2, #1
    bne fo_px
fo_next:
    add.w r5, r5, #1600
    adds r6, #1
    cmp r6, #54
    bne fo_row
    cmp r3, #0
    beq fo_done
    movw r4, #0x7fff                @ white
    movw r1, #0x5180
    movt r1, #1                     @ 54 rows of 1600 bytes
    subs r5, r5, r1                 @ back to row -3
    adr.w r8, fo_tab
    movw r12, #1600
    movs r6, #0
fo_dr:
    cmp r6, #9
    bhs fo_mid
    ldrb r7, [r8, r6]               @ the border's first column in this row
    adds r1, r8, #9
    ldrb r9, [r1, r6]               @ its inner edge's first column in this row (255: none yet)
    mul r1, r6, r12
    add r1, r5                      @ this row (top)
    rsb r2, r6, #53
    mul r2, r2, r12
    add r2, r5                      @ the mirrored row (bottom)
    cmp r6, #2
    bhs fo_cor
    lsls r7, r7, #1
    rsb r9, r7, #54                 @ the span between the two ends, in pixels (54 - 2 skip)
    add r0, r1, r7
    mov r3, r9
    bl fo_fill
    add r0, r2, r7
    mov r3, r9
    bl fo_fill
    b fo_dnext
fo_cor:
    subs r9, r9, r7                 @ the width of each end piece
    lsls r7, r7, #1
    add r0, r1, r7
    mov r3, r9
    bl fo_fill
    add r0, r2, r7
    mov r3, r9
    bl fo_fill
    rsb r7, r7, #108
    sub.w r7, r7, r9, lsl #1        @ the right piece's first byte
    add r0, r1, r7
    mov r3, r9
    bl fo_fill
    add r0, r2, r7
    mov r3, r9
    bl fo_fill
fo_dnext:
    adds r6, #1
    b fo_dr
fo_mid:
    movs r6, #9
fo_mr:
    mul r1, r6, r12
    add r1, r5
    strh r4, [r1]
    strh r4, [r1, #2]
    strh r4, [r1, #104]
    strh r4, [r1, #106]
    adds r6, #1
    cmp r6, #45
    bne fo_mr
fo_done:
    pop {r4-r9, pc}


@ nam_slot: r0 a block's preset id, r1 its block id, r2 the store's NAM marker (0: the store has no capture table) ->
@ r0 kept, r3 0, r1 its Model - 1 for a NAM block (any of nam_ids) when the marker is set, else -1; the flags of
@ `cmp r1, #128` (lo: a NAM block at Model 1..128). The Model is knob 0, read with the block title's reader (PARAM_FN)
@ as the title reads it: the store Model number in a build with the store, the User IR slot without. Keeps r4-r11.
.thumb_func
nam_slot:
    push {r4-r6, lr}
    sub sp, #0x20
    mov r4, r0
    mov r5, r1
    mov r1, #-1
    cbz r2, ns_out
    adr.w r2, nam_ids
    movs r3, #NAM_N
ns_id:
    ldrh r6, [r2], #2
    cmp r6, r4
    beq ns_read
    subs r3, #1
    bne ns_id
    b ns_out
ns_read:
    mvn r1, #1
    str r1, [sp]
    movs r1, #0
    str r1, [sp, #4]
    str r1, [sp, #8]
    str r1, [sp, #12]
    str r1, [sp, #16]
    str r1, [sp, #20]
    ldr r3, =PRESET_OBJ
    blx r3
    mov r1, r5
    mov r2, sp
    add r3, sp, #12
    ldr r12, =PARAM_FN
    blx r12
    ldrb r0, [sp, #16]
    ldr r1, [sp, #12]
    lsls r0, r0, #24
    orr r1, r0, r1, lsr #8
    subs r1, #1
ns_out:
    mov r0, r4
    add sp, #0x20
    movs r3, #0
    cmp r1, #128
    pop {r4-r6, pc}

.equ MEMSET_, 0
.ltorg
.org 0x540
.thumb_func
fe_img:                             @ r4 the frame
    push {r4-r11, lr}               @ r11: the selected block's id (for a NAM block's capture slot)
    sub sp, #0x44                   @ 36 + 68: external calls stay 8-byte aligned
    adr r12, fe_state
    ldr r0, [r12]
    cmp r0, #1
    beq fe_ready
    bhi fe_io                      @ 2: no store
    ldr r0, =HDR                    @ 0: the first call reads the store's header
    ldr r1, =STORE
    movs r2, #HDR_SECS
    ldr r3, =READ
    blx r3
    ldr r1, =HDR
    ldr r1, [r1]
    ldr r2, =MAGIC
    cmp r0, #0
    it ge
    cmpge r1, r2
    ite eq
    moveq r0, #1
    movne r0, #2
    adr r12, fe_state
    str r0, [r12]
    cmp r0, #1
    bne fe_io
fe_ready:
    add r0, sp, #0x38
    ldr r3, =SEL_BLOCK
    blx r3
    mov r5, r0
    mov r11, r0
    mov r0, sp
    movs r1, #0
    movs r2, #0x34
    ldr r3, =MEMSET
    blx r3
    ldr r3, =PRESET_OBJ
    blx r3
    mov r1, r5
    mov r2, sp
    ldr r3, =IO_DESC                @ (row B's own input and output are not the split and the merge there)
    blx r3
    cmp r0, #0
    blt fe_io
    ldr r0, [sp]
    lsrs r0, r0, #8
    ldrb r1, [sp, #4]
    orr r0, r0, r1, lsl #24         @ the preset id (-1: an empty block)
    ldr r5, =HDR + 16
    ldrh r1, [r5, #2]
    cmp r0, r1
    bhs fe_io
    mov r8, r0
    bl fe_bg                        @ the model's background first (r0 its preset id, r4 the frame); the picture goes over it
    mov r0, r8
    add r2, r5, #8                  @ the picture map of set A (the header's own)
    ldr r3, =HDR + BG_HDR + 16
    ldrh r3, [r3]                   @ the mode: 1 = set B (its own map at SETB_MAP), anything else (an old store: 0) = set A
    cmp r3, #1
    bne fe_seta
    ldr r2, =HDR + SETB_MAP
fe_seta:
    bl fe_pic                       @ r9 its picture
    ldrh.w r2, [r5, #FNAM_PID - 16] @ the store's NAM marker (0: no capture table)
    mov r1, r11
    bl nam_shown                    @ a NAM block: its Model's capture picture
    bhs fe_nonam
    add.w r2, r5, #FNAM_TAB - 16
    ldrh r1, [r2, r1, lsl #1]
    movw r2, #0xffff
    cmp r1, r2
    it ne
    movne r9, r1                    @ no picture for this capture: the model's own stays
    b fe_nonam
@ (fe_hook's helpers, in the room left here: fe_nonam and what follows stay at their offsets)
fe_old:                             @ r7 the slot, r4 the frame: wipe the border this slot has (fh_outer, not selected)
    push {r0-r3, lr}
    bl fe_get
    cbz r0, fo_none
    nop.w
    bl fh_outer
fo_none:
    pop {r0-r3, pc}
fo_fill:                            @ r0 pixel, r3 count
    strh r4, [r0], #2
    subs r3, #1
    bne fo_fill
    bx lr
fo_tab:
    .byte 6, 4, 3, 2, 1, 1, 0, 0, 0
    .byte 255, 255, 6, 5, 4, 3, 2, 2, 2
.org 0x62c                          @ fe_nonam's offset (block_look.py FE_PICK_SITE; look_layout.py)
fe_nonam:
    movw r1, #0xffff
    cmp r9, r1
    beq fe_io
    ldrh r6, [r5]                   @ r6 S
    cmp r6, #256
    bhi fe_io
    mul r10, r6, r6
    lsl r10, r10, #1
    add r10, r10, #511
    lsr r10, r10, #9                @ r10 sectors a picture
    adr r12, fe_cached
    ldr r3, [r12]
    cmp r3, r9
    beq fe_have
    mvn r3, #0
    str r3, [r12]                   @ invalid while reading
    ldr r1, [r5, #4]
    mla r1, r9, r10, r1             @ its sector
    ldr r0, =CACHE
    mov r2, r10
    ldr r3, =READ
    blx r3
    cmp r0, #0
    blt fe_io
    adr r12, fe_cached
    str r9, [r12]
fe_have:
    ldr r7, =CACHE
    movw r1, #CENTRE_X
    sub r1, r1, r6, lsr #1          @ left x
fe_centre:
    movs r2, #CENTRE_Y
    sub r2, r2, r6, lsr #1          @ top y
    movw r3, #800
    mla r1, r2, r3, r1
    add r8, r4, r1, lsl #1          @ r8 the first row in the frame
    mov r2, r6
fe_row:
    mov r3, r6
    mov r0, r8
fe_px:
    ldrh r1, [r7], #2
    tst r1, #0x8000                 @ bit 15 set: see-through, the background stays (hard edge; PICTURE_STORE.md)
    ite eq
    strheq r1, [r0], #2
    addne r0, r0, #2
    subs r3, #1
    bne fe_px
    movw r12, #ROW
    add r8, r12
    subs r2, #1
    bne fe_row
    b fe_out
fe_io:                              @ no stored picture for the block: the firmware's own drawing, if it is an input or output
    mov r0, r4
    ldrb.w r1, fe_centre            @ (the centre row as Look A's boot code leaves it)
    ldr r3, =IO_DRAW
    blx r3
fe_out:
    add sp, #0x44
    pop {r4-r11, pc}

@ fe_bg: r0 the preset id, r4 the frame: the background of the model's slot (sectors read into BGCACHE when the slot changes) is
@ copied into rows y0 .. y0 + rows of the frame. Everything the header says is checked first (magic, count, slot, rows, sectors).
@ No background section, slot 0xff or a failed read: nothing drawn (the plain black Focus View). Keeps r4-r10.
fe_bg:
    push {r5-r9, lr}                @ 6 words: external calls stay 8-byte aligned (fe_img's frame is)
    ldr r5, =HDR + BG_HDR
    ldr r1, [r5]
    ldr r2, =MAGICBG
    cmp r1, r2
    bne fb_out
    ldr r1, =HDR + 18               @ the header's preset id count
    ldrh r1, [r1]
    cmp r1, #1000                   @ the slot bytes must stay inside the header sectors
    bhi fb_out
    cmp r0, r1
    bhs fb_out
    add r1, r5, #24                 @ set A's slots (the section's own: after magic .. rows, mode, spare)
    ldrh r2, [r5, #16]              @ the mode
    cmp r2, #1
    bne fb_seta
    ldr r1, =HDR + SETB_SLOT
fb_seta:
    ldrb r6, [r1, r0]               @ r6 the slot (this model's)
    bl fe_stored                    @ this preset's own scene, 0xff none (clobbers r0-r3, r12)
    cmp r0, #0xff
    it ne
    movne r6, r0                    @ the preset's scene wins over the model's
    ldrh r1, [r5, #4]               @ the count
    cmp r1, #250
    bhi fb_out
    cmp r6, r1
    bhs fb_out                      @ 0xff: none
    bl fe_short                     @ r7 rows
    ldrh r8, [r5, #12]              @ r8 y0
    beq fb_out
    add r0, r7, r8
    cmp r0, #480
    bhi fb_out
    movw r0, #1600
    mul r9, r7, r0                  @ r9 bytes drawn
    ldr r1, =BGMAX
    cmp r9, r1
    bhi fb_out
    ldrh r0, [r5, #6]               @ sectors a background
    add r1, r9, #511
    lsrs r1, r1, #9
    cmp r0, r1
    blo fb_out
    cmp r0, #1024
    bhi fb_out
    adr.w r12, fe_bgcached
    ldr r1, [r12]
    cmp r1, r6
    beq fb_draw
    mvn r1, #0
    str r1, [r12]                   @ invalid while reading
    ldr r1, [r5, #8]
    mla r1, r6, r0, r1              @ its sector
    mov r2, r0
    ldr r0, =BGCACHE
    ldr r3, =READ
    blx r3
    cmp r0, #0
    blt fb_out
    adr.w r12, fe_bgcached
    str r6, [r12]
fb_draw:
    movw r0, #1600
    mul r0, r8, r0
    add r0, r4                      @ the frame's row y0
    ldr r1, =BGCACHE
    lsrs r2, r9, #2                 @ words
fb_copy:
    ldr r3, [r1], #4
    str r3, [r0], #4
    subs r2, #1
    bne fb_copy
fb_out:
    pop {r5-r9, pc}

@ fe_stored: -> r0 the scene of the stored preset the firmware is on (the table at STORED_SEC, read into STB on the first call), 0xff none:
@ no table, a wrong magic, an entry past N, or a read that failed. Clobbers r1-r3, r12.
.thumb_func
fe_stored:
    push {r4, lr}                   @ two words: the read below stays 8-byte aligned
    adr.w r12, fe_sbstate
    ldr r0, [r12]
    cmp r0, #1
    beq fs_have
    bhi fs_none                     @ 2: no table
    ldr r0, =STB                    @ 0: the first call reads it
    ldr r1, =STORED_SEC
    movs r2, #2
    ldr r3, =READ
    blx r3
    ldr r1, =STB
    ldr r1, [r1]
    ldr r2, =MAGICSB
    cmp r0, #0
    it ge
    cmpge r1, r2
    ite eq
    moveq r0, #1
    movne r0, #2
    adr.w r12, fe_sbstate
    str r0, [r12]
    cmp r0, #1
    bne fs_none
fs_have:
    ldr r2, =STB
    ldrh r3, [r2, #4]               @ N
    cmp r3, #STB_MAX
    bhi fs_none
    ldr r1, =STORED_WORD
    ldr r1, [r1]                    @ setlist * 128 + preset
    cmp r1, r3
    bhs fs_none
    add r2, r2, #8
    ldrb r0, [r2, r1]
    pop {r4, pc}
fs_none:
    movs r0, #0xff
    pop {r4, pc}
.ltorg

@ fe_rows: where each slot's (r7) white border is drawn, 0 none: a frame's first pixel, from the start of the frame buffer (r4). One
@ list for both frame buffers: a finished frame is copied into the other one.
fe_put:                             @ r0 the frame's first pixel (r1, r2 used)
    adr.w r2, fe_rows
    subs r1, r0, r4
    str.w r1, [r2, r7, lsl #2]
    bx lr
fe_get:                             @ -> r0 the frame's first pixel in this buffer or 0, r1 0; it is forgotten (r2 used)
    adr.w r2, fe_rows
    ldr.w r0, [r2, r7, lsl #2]
    movs r1, #0
    str.w r1, [r2, r7, lsl #2]
    cbz r0, fg_none
    add r0, r4
fg_none:
    bx lr

@ nam_shown: nam_slot for the pictures by number: hs (r1 -1) also when the number holds nothing the block plays, so an empty
@ number, or one with another type's capture, shows no picture. The title row's module decides (title_row.s tr_shows), as for
@ its own title icon and tile. (block_look.s goes by the Model itself: nam_slot.)
nam_shown:
    push {r3, lr}
    bl nam_slot
    pop.w {r2, lr}
    bhs ns_none
    ldr.w r12, =TR_SHOWS
    bx r12
ns_none:
    bx lr

.ltorg
.thumb_func
fe_fill:                            @ r4 the frame, r12 dm_cfg_p: mark the scene, then focus_fill draws it
    adr.w r2, fe_scene
    movs r3, #1
    str r3, [r2]
    ldr.w r3, [r12, #4]
    bx r3
.org 0x880                          @ (focus_emmc.py LIT: the code before the literals outgrew 0x800)
dm_cfg_p:
    .word 0                         @ the meter's dm_cfg (the build / the host fills it)
    .word 0                         @ the meter's focus_fill, Thumb bit set
    .word 0                         @ fi_state
    .word 0, 0                      @ dim (shift, mask) of the art, by state (poked live to tune): enabled: full
    .word 0, 0                      @ bypassed, not selected: full (the outline says bypassed)
    .word 0, 0                      @ on, selected: full
    .word 0, 0                      @ bypassed, selected: full
.balign 4
fe_fbs:
    .word 0, 0                      @ (spare)
fe_rows:
    .space 128                      @ 32 words
.thumb_func
fe_off:                             @ -> eq: Block Pictures is Off (r1, r2 used)
    ldr r1, =PICTURES_AT
    ldr r1, [r1]
    lsrs r2, r1, #27
    ubfx r1, r1, #11, #1
    orr r1, r1, r2, lsl #1
    cmp r1, #PICTURES_OFF
    bx lr
.thumb_func
fe_focus:                           @ fe_pre's start: -> r12 dm_cfg_p, r7 dm_cfg (r0-r3 used). Focus View's setting at Off: bit 2 of
    push {r4, lr}                   @ dm_cfg + 3 says so (dm_event leaves Home to the stock then), and an open one closes with this
    adr.w r12, dm_cfg_p             @ paint, which then draws the chain, and one more
    ldr r7, [r12]
    ldr r1, =PICTURES_AT
    ldr r1, [r1]
    lsrs r2, r1, #27
    ubfx r1, r1, #FOCUS_LSB, #1
    orr r1, r1, r2, lsl #1
    subs r1, #PICTURES_OFF
    clz r1, r1
    lsrs r1, r1, #5                 @ 1 at Off
    movs r4, #0
    cpsid i                         @ (the button task writes there too)
    ldrb r2, [r7, #3]
    bfi r2, r1, #2, #1
    strb r2, [r7, #3]
    cbz r1, ff_on
    ldrb r4, [r7, #2]
    movs r2, #0
    strb r2, [r7, #2]
    ldrb.w r3, [r7, #LENT]          @ (lent for this paint: not given back)
    strb.w r2, [r7, #LENT]
    orrs r4, r3
ff_on:
    cpsie i
    cbz r4, ff_out
    movs r0, #1
    movs r1, #0
    ldr r3, =REQUEST
    blx r3
    adr.w r12, dm_cfg_p
ff_out:
    pop {r4, pc}
.thumb_func
fe_short:                           @ r5 the background section -> r7 its rows, and compared with 0 (r1 used). With Look A on (its boot
    ldrh r7, [r5, #14]              @ code has filled fe_wipe) they end above its block panel
    adr.w r1, fe_wipe
    ldr r1, [r1]
    cbz r1, fs_all
    cmp r7, #SHORT
    it hi
    movhi r7, #SHORT
fs_all:
    cmp r7, #0
    bx lr
    .space 128 - (. - fe_off)       @ (spare: what follows stays at its offset)
fe_state:
    .word 0                         @ 0 header not read yet, 1 ready, 2 no store
fe_cached:
    .word 0xffffffff                @ the picture in the cache
fe_bgcached:
    .word 0xffffffff                @ the background (slot) in BGCACHE
fe_sbstate:
    .word 0                         @ the per-preset scene table: 0 not read, 1 ready, 2 none
.balign 4
nam_ids:                            @ the NAM blocks' preset ids: A2 Lite, A2 Full, Light 16, the Full's engine, Lighter 14, Pedal
    .hword 380, 383, 516, 517, 572, 768
.balign 4
fe_pics:
    .word 0                         @ the frames showing a picture, a bit a slot (fh_loop's r7)
.thumb_func
fe_had:                             @ r7 the slot: mark it in fe_pics; r1 = the store's colours (r0, r2 used)
    adr.w r2, fe_pics
    ldr r1, [r2]
    movs r0, #1
    lsls r0, r7
    orrs r1, r0
    str r1, [r2]
    add.w r1, r6, #COLOURS
    bx lr
.balign 4
fe_scene:
    .word 0                         @ 1: Focus View's scene is in the frames (fe_fill; both, as each finished one is copied into the other)

@ ---- fe_pre: Focus View's exit cleanup, in the paint task (the owner's double-Home bug, FINDINGS 2026-11-16) ------------------
@ A jump over dm_paint's `ldr.w r3, [pc, #0x400]; blx r3; str r0, [sp, #0x80]` (8 bytes: the stock paint of the home view, its result
@ kept) comes here, r4 the frame, r5 the view. With Focus View off and the scene in the frames (fe_scene, set by fe_fill whenever the
@ scene is drawn, whatever the flag did since), the paths' area (y 52 .. 339) of this frame is blanked, once: the finished frame is
@ copied into the other one, and the stock paint draws an item only while it is marked to be drawn, which the round trip does once,
@ so a second wipe would leave the paths empty. The mark goes only with the wipe: no press timing, burst or flag change mid-paint can
@ leave the scene behind, and nothing the home view draws can set it. view + 0x5f has the paint draw both paths. The stock
@ paint is then called as the replaced code did and the code goes on at fp_ret (the build: the instruction after the eight bytes,
@ `movs r6, #0`).
.equ FP_FROM, 52 * 1600
.equ FP_SIZE, 288 * 1600
.equ FP_STOCK_PAINT, 0x280d6be9
.org 0x9f0
fp_ret:
    .word 0                         @ (the build fills it: the module's address after the replaced instructions, Thumb bit set)
fe_wipe:
    .word 0                         @ (Look A's boot code: the bytes its shorter wipe clears, look_layout.py WIPE_WORD)
.org 0xa00
.thumb_func
fe_pre:
    push {r0-r3, r6-r8, r12}        @ eight words: the calls below stay 8-byte aligned
    bl fe_focus                     @ r7 dm_cfg
    nop.w
    ldrb r2, [r7, #2]               @ Focus View now
    cbnz r2, fp_done                @ on: the paint draws the scene itself
    adr.w r2, fe_scene
    ldr r1, [r2]
    cbz r1, fp_done                 @ no scene is in the frames
    movs r1, #0
    str r1, [r2]
.org 0xa22                          @ (Look A's boot code makes the wipe below shorter in place: look_layout.py WIPE_AT)
    ldr r0, =FP_FROM
    add r0, r4
    movs r1, #0
    ldr r2, =FP_SIZE
    ldr r3, =MEMSET
    blx r3
    movs r3, #1
    strb r3, [r5, #0x5f]            @ both paths are drawn (their items that are marked)
fp_done:
    movs r7, #0                     @ take away the white border each slot had in this frame buffer last time (a block gone, moved or not
fp_border:                          @ selected any more, a new preset), as the stock paint does not clean outside a block's own image. Before
    bl fe_old                       @ that paint: the rows may have moved, and what it draws now can stand where a border was
    adds r7, #1
    cmp r7, #32
    bne fp_border
    pop {r0-r3, r6-r8, r12}
    ldr r3, =FP_STOCK_PAINT
    blx r3
    str r0, [sp, #0x80]
    adr.w r12, fp_ret
    ldr r12, [r12]
    bx r12
fe_gone:                            @ r7 the slot, r8 its widget: no picture. One shown until now (the Model knob at another capture) is
    adr.w r2, fe_pics               @ still in the frame buffers with its ring, as the stock paints a frame again only when the frame's
    ldr r1, [r2]                    @ own state changes: ask it to, once, by setting the frame's own picture id again
    movs r0, #1
    lsls r0, r7
    tst r1, r0
    beq.w fh_next
    bics r1, r0
    str r1, [r2]
    mov r0, r8
    ldr r1, [r8]
    ldr r3, =SET_PICTURE
    blx r3
    movs r0, #1                     @ (this paint has drawn the frames already)
    movs r1, #0
    ldr r3, =REQUEST
    blx r3
    b.w fh_next
fe_pic:                             @ r0 a preset id, r2 the picture map -> r9 its picture. An input's (147, 148) or output's (181) is
    ldrh.w r9, [r2, r0, lsl #1]     @ not the map's one, the same for every choice, but the drawing of its choice (fe_io). r1 used
    sub.w r1, r0, #147
    cmp r1, #1
    bls fp_own
    cmp r1, #181 - 147
    bne fp_map
fp_own:
    movw r9, #0xffff
fp_map:
    bx lr
.ltorg
