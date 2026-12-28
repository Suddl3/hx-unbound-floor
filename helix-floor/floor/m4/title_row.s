@ title_row.s: a NAM block's title row (title_row.py writes the .equ lines in front and the tables after: ids, words, drawings).
@
@ tr_entry: the title builder's window (title_row.SITE) jumps here with its registers: r6 = the block's descriptor
@ (+1 its preset id, a word; +12 its category), r9 = the name buffer (title 2's text, up to 63 characters), sp = its
@ frame. The two stock calls the window held are made first. Then, for an Amp-category block whose id is in tr_ids,
@ and while no long message holds the title (MSG_FLAG: the stock setters ignore every call then; under a timed message,
@ MSG_WORD, only the icons' do: title 1 is hidden, and shown again at its end as it is then, so the texts are set):
@ - title icon A = the Amp icon (AMP_ICON), title 1's colour = NAM's (tr_colour);
@ - the widest amp word: title 1 set to each of the NAMP amp words in turn and measured (SIZE: title 1's own font);
@ - title 1 = the block's word;
@ - title 2 at (title 1's x + the widest + GAP, title 1's y) for an amp type; the Pedal: + its own word's width, as the
@   stock (whose own place call takes x 50 while title 1 is hidden);
@ - while title 2's x + width > RIGHT: the name loses one character of its middle, "..." before its last 5 characters
@   as the stock shortens it, title 2 set again.
@ tr_state is written first (see the head). Back to BACK with r4-r11 and sp as they were. Calls go through a register (the stock code is out of BL range),
@ to the Thumb address (+ 1).
@ The module's head, at fixed offsets (Look A names them): HOME + 0 tr_state, HOME + 4 a branch to tr_picture; HOME + 20
@ a branch to tr_shows, which the picture module calls (focus_emmc.s nam_shown).
@ tr_state: written by the window: bit 0 = the title is a NAM block's, bit 1 = the Pedal's, bits 16..31 = the picture
@ id icon A then held (the Amp icon, which the window sets).
@ The title picture (Look A's thumbnail) is the capture's only while both still hold: any other title (a stock
@ block, a menu) clears it or changes icon A. Browsing's waiting title sets it itself: 0, or for a NAM model bit 2 in
@ place of bit 0 (the icon is drawn alike, a capture's picture never), bit 1 and the picture id as here; for an input bit 3,
@ for an output bit 4, with its number in bits 8..12 and the picture id (focus_emmc.s fe_io: Focus View's picture of it).
tr_state:
    .word 0
tr_picture_v:
    b.w tr_picture
tr_after_v:
    b.w tr_after
tr_card_v:
    b.w tr_card
tr_colour:
    .word NAM_COLOUR                    @ NAM's colour, 0xRRGGBB: the word, the title icon, the tiles, Look A's cards
tr_shows_v:
    b.w tr_shows

tr_entry:
    push {r4-r8, lr}
    sub sp, #16                         @ [sp] x / width, [sp, #4] y / height, [sp, #8] the name's width
    ldr r3, =PLACE1 + 1
    blx r3
    ldr r3, =PLACE_HALF + 1
    blx r3
    ldr r3, =MSG_FLAG                   @ a long message holds the title: nothing changes, tr_state neither
    ldrb r3, [r3]
    cmp r3, #0
    bne tr_out
    adr.w r5, tr_state
    movs r3, #0
    str r3, [r5]                        @ not a NAM title (yet)
    ldr r0, [r6, #1]
    cmp r0, #OUTPUT_PID
    beq tr_output
    ldrb r3, [r6, #12]
    cmp r3, #CAT_AMP
    bne tr_out
    adr r1, tr_ids
    movs r4, #0
1:  ldrh r2, [r1, r4, lsl #1]
    cmp r2, r0
    beq 2f
    adds r4, #1
    cmp r4, #NWORDS
    blo 1b
    b tr_out
2:  ldr r0, =AMP_ICON                   @ a NAM title: the Amp icon (the paint recolours it) and NAM's colour
    ldr r3, =ICON_SET + 1
    blx r3
    ldr r0, tr_colour
    ldr r3, =COLOUR1 + 1
    blx r3
    ldr r3, =ICON_A                     @ the state, with the picture id icon A holds now
    ldrh r3, [r3]
    ldr r0, =MSG_WORD                   @ under a timed message the icon was not set: a NAM title only if it is the Amp's
    ldr r0, [r0]
    cbz r0, 1f
    movw r0, #AMP_ICON
    cmp r3, r0
    bne 0f
1:
    lsls r3, r3, #16
    adds r3, #1
    cmp r4, #NAMP
    it hs
    addhs r3, #2                        @ the Pedal
    str r3, [r5]
0:  movs r5, #0                         @ r5 = the widest amp word
    movs r7, #0
3:  mov r0, r7
    bl tr_word
    ldr r3, =SET1 + 1
    blx r3
    mov r0, sp
    ldr r1, =TITLE1
    ldr r3, =SIZE + 1
    blx r3
    ldr r0, [sp]
    cmp r0, r5
    it hi
    movhi r5, r0
    adds r7, #1
    cmp r7, #NAMP
    blo 3b
    mov r0, r4                          @ title 1: the block's word
    bl tr_word
    ldr r3, =SET1 + 1
    blx r3
    cmp r4, #NAMP
    blo 4f
    mov r0, sp                          @ the Pedal: after its own word
    ldr r1, =TITLE1
    ldr r3, =SIZE + 1
    blx r3
    ldr r5, [sp]
4:  mov r0, sp                          @ title 2 at the column
    ldr r1, =TITLE1
    ldr r3, =POS + 1
    blx r3
    ldr r1, [sp]
    add r1, r5
    adds r1, #GAP
    ldr r2, [sp, #4]
    ldr r0, =TITLE2
    ldr r3, =MOVE + 1
    blx r3
    mov r0, sp
    ldr r1, =TITLE2
    ldr r3, =POS + 1
    blx r3
    ldr r7, [sp]                        @ r7 = title 2's x
6:  add r0, sp, #8
    ldr r1, =TITLE2
    ldr r3, =SIZE + 1
    blx r3
    ldr r0, [sp, #8]
    add r0, r7
    movw r1, #RIGHT
    cmp r0, r1
    ble tr_out
    mov r0, r9                          @ r1 = the name's length
    movs r1, #0
7:  ldrb r2, [r0, r1]
    cbz r2, 8f
    adds r1, #1
    b 7b
8:  cmp r1, #12
    blo tr_out
    add r3, r0, r1                      @ as the stock's own shortening: "..." before the last 5 characters, one character
    movs r2, #'.'                       @ fewer (a name it has shortened already loses the one before its dots)
    strb r2, [r3, #-9]
    strb r2, [r3, #-8]
    strb r2, [r3, #-7]
    ldr r2, [r3, #-5]
    str r2, [r3, #-6]
    ldrb r2, [r3, #-1]
    strb r2, [r3, #-2]
    movs r2, #0
    strb r2, [r3, #-1]
    ldr r3, =SET2 + 1
    blx r3
    b 6b
tr_out:
    add sp, #16
    pop {r4-r8, lr}
    ldr.w pc, tr_back

@ tr_output: an output's title icon by which output it is (its own block's id in the builder's r5): the stock has it on row B only,
@ and Multi's on the paths' own. None: the cross, as an input's.
tr_output:
    ldr r5, [sp, #20]                   @ (r5 as it came: tr_entry's push)
    ldr r3, =PRESET_OBJ + 1
    blx r3
    mov r1, r5
    mov r2, sp
    ldr r3, =OUTPUT_OF + 1
    blx r3
    cmp r0, #0
    blt tr_out
    ldrb.w r1, [sp]
    cmp r1, #NOUTPUTS
    bhs tr_out
    ldr r2, =OUTPUT_ICONS
    ldr.w r0, [r2, r1, lsl #2]
    cmp r1, #0
    it eq
    moveq.w r0, #ICON_NONE
    ldr r3, =ICON_SET + 1
    blx r3
    b tr_out

@ tr_param: in place of a call in the home view's handler, a parameter notice (r4: +5 its kind, 0x14 a block's parameter, +8 the
@ block's place, +16 the parameter; r0 the view, r1 1): the stock's EDITED(view, 1), and the handler asks for a paint of the
@ view when this returns 1. EDITED does so only when the preset becomes edited: a NAM block's Model (parameter 0) does too, as the
@ tile's and Focus View's pictures are the capture's. Not with another screen in the view's place (HOME_VIEW + 0) or over the
@ title and knob panel (PANEL + 0): the stock paints the home view again on the way back.
tr_param:
    push {r4, lr}
    bl tr_edit                          @ r1 the Model's block's place in tr_ids (-1: no Model's notice)
    cbnz r0, 9f
    ldr r2, =HOME_VIEW
    ldr r2, [r2]
    cmp r2, #1
    bne 8f
    ldr r2, =PANEL
    ldrb r2, [r2]
    cmp r2, #1
    bne 8f
    cmp r1, #NWORDS
    bhs 8f
    movs r0, #1
9:  pop {r4, pc}
8:  movs r0, #0
    pop {r4, pc}

@ tr_edit: r4 = a notice, r0 = the home view, r1 = 1 -> r0 = the stock's EDITED(r0, r1), r1 = tp_type's place of the block whose
@ Model it names, else -1. In place of the app's own call of EDITED (FAN_SITE: another view than home is on show), and
@ tr_param's. The Model of NAM Full's hidden block on path 2 (ENGINE_PID), which only the build itself sets (a preset with
@ another capture loads, for one), is no edit of the preset's: EDITED is not called and r0 = 0. Only while the engine lock
@ hides that block (fullnam_lock.py's LOCKED: Preset Spillover off, a NAM Full on path 1; its developer UNLOCK word, 0 at boot,
@ is not looked at here); else its Model can be turned.
tr_edit:
    push {r4-r6, lr}
    mov r5, r0
    mov r6, r1
    ldrh r1, [r4, #4]
    movw r0, #0x1406                    @ class 6 (a parameter), kind 0x14 (a block's)
    cmp r1, r0
    bne 8f
    ldr r1, [r4, #16]
    cbnz r1, 8f
    ldr r0, [r4, #8]
    bl tp_type
    mov r4, r0
    cmp r0, #0
    blt 7f                              @ no block
    movw r2, #ENGINE_PID
    cmp r1, r2
    bne 7f
    ldr r1, =SPILL
    ldrb r1, [r1]
    cbnz r1, 7f
    ldr r1, =PATH1_PID
    movw r3, #FULL_PID
    movs r2, #16
2:  ldr r0, [r1], #REC_SIZE
    cmp r0, r3
    beq 6f
    subs r2, #1
    bne 2b
    b 7f
6:  movs r0, #0
    b 9f
8:  mov r4, #-1
7:  mov r0, r5
    mov r1, r6
    ldr r3, =EDITED + 1
    blx r3
9:  mov r1, r4
    pop {r4-r6, pc}

@ tp_type: r0 = a block id -> r0 = its place in tr_ids (NWORDS or more: not a NAM block, or none), r1 = its preset id
tp_type:
    push {r4, lr}
    sub sp, #56                         @ the block's description, 13 words
    mov r4, r0
    movs r0, #0
    mov r1, sp
    movs r2, #13
1:  str r0, [r1], #4
    subs r2, #1
    bne 1b
    ldr r3, =PRESET_OBJ + 1
    blx r3
    mov r1, r4
    mov r2, sp
    ldr r3, =BLOCK_DESC + 1
    blx r3
    asrs r0, r0, #31                    @ (< 0, no block: -1)
    bne 9f
    ldr r1, [sp, #1]                    @ its preset id
    adr.w r3, tr_ids
2:  ldrh r2, [r3, r0, lsl #1]
    cmp r2, r1
    beq 9f
    adds r0, #1
    cmp r0, #NWORDS
    blo 2b
9:  add sp, #56
    pop {r4, pc}

@ tr_shows (HOME + 20): r0 = a NAM block's preset id, r1 = its Model - 1 -> r1 kept when the capture table's picture for
@ that number is this block's, else -1; r0 kept, r3 0, the flags of `cmp r1, #128` (lo: the table's picture; r2, r12 used).
@ The table goes by number alone, so in a build with the capture store (its state block's magic) the number must hold
@ what the block plays: by the store's name cache a capture of the block's kind and layer class (tr_plays, the title's
@ own rule), or, in the version tables, a version in one of the block's places. An entry or versions not read yet, and a build
@ without the store (there the number is an IR slot; the build then writes a tr_magic that matches nothing): kept.
tr_shows:
    push {r4-r6, lr}
    cmp r1, #128
    bhs 9f
    ldr r2, =STORE_SB
    ldr r3, [r2]
    ldr.w r4, tr_magic
    cmp r3, r4
    bne 9f
    adr.w r3, tr_ids
    movs r4, #0
1:  ldrh r5, [r3], #2
    cmp r5, r0
    beq 2f
    adds r4, #1
    cmp r4, #NPLAYS
    blo 1b
    b 9f
2:  ldrh r5, [r3, #2 * NPLAYS - 2]      @ tr_plays: bits 0..1 kind - 1, 2..4 the layer classes, 8.. the version places
    add.w r3, r2, #T_OFF
    add.w r3, r3, r1, lsl #T_SHIFT
    ldr r3, [r3]                        @ the number's word in the name cache
    lsrs r4, r3, #24
    cmp r4, #T_TAG
    bne 9f                              @ not read yet
    lsls r4, r3, #31
    bpl 3f                              @ no capture that plays
    eor.w r4, r5, r3, lsr #T_KSHIFT
    lsls r4, r4, #30
    bne 3f                              @ another kind
    ubfx r4, r3, #T_CSHIFT, #2
    adds r4, #2
    lsr.w r4, r5, r4
    lsls r4, r4, #31
    bmi 9f                              @ the kind and the class: the block plays it
3:  lsrs r5, r5, #8                     @ the block's version places, bit k: place k (a Full: none)
    beq 4f
    add.w r3, r2, #V_OFF
    lsrs r4, r1, #3
    adds r4, #V_SCAN
    ldrb r4, [r3, r4]                   @ the number's versions not read yet (its scan bit, cleared after they are written)
    and r6, r1, #7
    lsrs r4, r6
    lsls r4, r4, #31
    bmi 9f
    ldrb r3, [r3, r1]
    tst r3, r5
    bne 9f
4:  mvn r1, #0
9:  movs r3, #0
    cmp r1, #128
    pop {r4-r6, pc}

@ tr_notice: the home view's handler comes here with a setting notice of an ID it does not answer (r3 the ID; the DSP
@ meter's build points the branch at NOTICE_SITE here): the meter's settings word and Block Pictures' go to the handler's own
@ request for a paint of the view, any other ID to the handler's end, as in the stock.
tr_notice:
    cmp r3, #METER_WORD
    beq.w tr_n_paint
    cmp r3, #PICTURES_WORD
    bne.w tr_n_end
    ldr r3, =REDRAW                 @ the block panel's title has the block's picture too: both layers
    blx r3
    b.w tr_n_whole                  @ and every item of the home view, as nothing else brings them back when Focus View closes
    .equ tr_n_paint, tr_state + NOTICE_PAINT
    .equ tr_n_whole, tr_state + NOTICE_WHOLE
    .equ tr_n_end, tr_state + NOTICE_END

@ tr_word: r0 = k -> r0 = the k-th word of tr_words (r1, r2 used)
tr_word:
    adr r1, tr_words
1:  cbz r0, 3f
2:  ldrb r2, [r1], #1
    cmp r2, #0
    bne 2b
    subs r0, #1
    b 1b
3:  mov r0, r1
    bx lr

@ tr_picture (AAPCS; Look A calls it at HOME + 4): r0 = int *side -> r0 = the selected block's title picture, 16-bit
@ RGB555 rows, side x side: its capture's picture in the icon store (ICONS, as the chain tile finds it: the Model, knob
@ 0, read as the tiles' nam_slot reads it, then the store's NAM table at +1920, entry Model - 1, 0xffff none), else 0
@ (the stock icon stays). The store counts when it starts "HXPI" with a side of 1..38 and a NAM marker, and the picture
@ when it is of a capture the block plays (tr_shows).
tr_picture:
    push {r4, lr}
    sub sp, #8
    mov r4, r0
    mov r0, sp
    ldr r3, =SEL_BLOCK + 1
    blx r3
    str r0, [sp]
    bl tp_type
    ldr r0, [sp]
    bl tp_of
    cbz r0, 1f
    str r1, [r4]
1:  add sp, #8
    pop {r4, pc}

@ tp_of: r0 = a block id, r1 = its preset id -> r0 = its capture's picture (0: none, or Block Pictures at Off), r1 = its side
tp_of:
    push {r4-r6, lr}
    sub sp, #0x20
    mov r6, r0
    mov r4, r1
    ldr r5, =PICTURES_AT                @ pictures_settings.py
    ldr r0, [r5]
    lsrs r1, r0, #27
    ubfx r0, r0, #PICTURES_LSB, #1
    orr r0, r0, r1, lsl #1
    cmp r0, #PICTURES_OFF
    beq tp_none
    ldr r5, =ICONS
    ldr r0, [r5]
    ldr r1, =ICONS_MAGIC
    cmp r0, r1
    bne tp_none
    ldrh r0, [r5, #4]
    subs r0, #1
    cmp r0, #37
    bhi tp_none
    ldrh.w r0, [r5, #1912]
    cmp r0, #0
    beq tp_none
    mvn r1, #1                          @ the query {-2, 0, ...}, the value back at sp + 12
    str r1, [sp]
    movs r1, #0
    str r1, [sp, #4]
    str r1, [sp, #8]
    str r1, [sp, #12]
    str r1, [sp, #16]
    str r1, [sp, #20]
    ldr r3, =PRESET_OBJ + 1
    blx r3
    mov r1, r6
    mov r2, sp
    add r3, sp, #12
    ldr r12, =PARAM_FN + 1
    blx r12
    ldrb r0, [sp, #16]
    ldr r1, [sp, #12]
    lsls r0, r0, #24
    orr r1, r0, r1, lsr #8
    subs r1, #1                       @ Model - 1
    mov r0, r4
    bl tr_shows
    bhs tp_none
    add.w r0, r5, #1920
    ldrh r0, [r0, r1, lsl #1]           @ its picture
    ldrh r1, [r5, #12]
    cmp r0, r1
    bhs tp_none
    ldrh r1, [r5, #14]
    mul r0, r0, r1
    add.w r0, r5, r0, lsl #9
    add.w r0, r0, #5120
    ldrh r1, [r5, #4]
    b tp_out
tp_none:
    movs r0, #0
tp_out:
    add sp, #0x20
    pop {r4-r6, pc}

@ tr_after (AAPCS; HOME + 8): r0 = the canvas, r1 = a picture widget the stock paint has just drawn (the paint hook here,
@ or Look A's own picture hook, calls it). Title icon A, the 32 block frames (HOME_VIEW + 0x64 + 0x4c0 path +
@ 0x4c slot, as the home view paints them), the Favorites list's eight icons; three compares leave for any other widget.
tr_after:
    ldr r2, =ICON_A
    cmp r1, r2
    beq ta_title
    ldr r2, =HOME_VIEW + 0x64
    subs r2, r1, r2
    cmp r2, #FRAMES_LEN
    blo ta_tile
    ldr r2, =FAV_ICONS
    subs r2, r1, r2
    cmp r2, #8 * 0x24
    blo ta_fav
    bx lr

@ ta_title: a NAM block's title icon, while tr_state still says so (bit 0 or 2, and icon A's picture id), shown, on a frame
@ buffer: the Amp icon the stock drew, in NAM's colour (a pixel at half the icon's brightest or more: NAM's colour, the
@ rest black); the Pedal's: its own drawing (tr_art PEDAL_TITLE from its pixel (1, 1), pixel for pixel) in NAM's
@ colour on black. A favorite's Pedal: the chain tile's drawing, which fills the list's 38 x 38 icon.
@ ta_fav (r0 canvas, r1 widget, r2 its offset from the first icon): the icon of a favorite made of a NAM block, in the
@ stock's Favorites list (the stock shows these widgets for that list only): the same. The Amp icon only: a greyed favorite keeps its grey.
ta_fav:
    push {r4-r11, lr}
    sub sp, #12
    mov r4, r0
    mov r5, r1
    ldrh r0, [r5]
    movw r1, #AMP_ICON
    cmp r0, r1
    bne ta_out
    movs r0, #0x24
    udiv r7, r2, r0                     @ the row
    ldr r6, =FAV_COUNT + 1
    addw r3, r6, #FAV_STORE - FAV_COUNT
    blx r3
    mov r8, r0
    blx r6
    cmp r0, #7                          @ up to seven: the list starts at the first, else at the view's first row
    itt hi
    ldrhi r3, =FAV_FIRST
    ldrbhi r3, [r3]
    it hi
    addhi r7, r3
    cmp r7, r0
    bhs ta_out
    sub sp, #0x38                       @ (13 words, and the stack 8-byte aligned)
    mov r0, r8
    mov r1, r7
    mov r2, sp
    adds r6, #FAV_DESC - FAV_COUNT
    blx r6
    mov r0, sp
    bl tc_type
    add sp, #0x38
    cmp r0, #NAMP                       @ the Pedal is the last
    bhi ta_out
    ite eq
    moveq r6, #2
    movne r6, #0
    b ta_shown
ta_title:
    push {r4-r11, lr}
    sub sp, #12
    mov r4, r0
    mov r5, r1
    adr.w r3, tr_state
    ldr r6, [r3]
    tst r6, #5
    beq ta_out
    ldrh r0, [r5]
    cmp r0, r6, lsr #16
    bne ta_out
ta_shown:
    ldrb r0, [r5, #0x1d]
    cmp r0, #1
    bne ta_out
    mov r0, r4
    bl tc_fb
    cmp r0, #0
    beq ta_out
    ldr r7, [r5, #0x14]                 @ r7 w, r8 h: 1..37, a favorite's 1..38 (a drawing is 38 x 38)
    ldr r8, [r5, #0x18]
    tst r6, #5
    ite ne
    movne r1, #37
    moveq r1, #38
    subs r0, r7, #1
    cmp r0, r1
    bhs ta_out
    subs r0, r8, #1
    cmp r0, r1
    bhs ta_out
    ldrb r0, [r5, #0x1c]                @ the anchor: the rect's place, as the stock places it
    cmp r0, #8
    bhi ta_out
    movs r1, #3
    udiv r2, r0, r1
    mls r1, r2, r1, r0
    ldr r9, [r5, #0xc]
    mul r1, r1, r7
    sub.w r9, r9, r1, asr #1            @ r9 left
    ldr r10, [r5, #0x10]
    mul r2, r2, r8
    sub.w r10, r10, r2, asr #1          @ r10 top
    cmp r9, #0
    blt ta_out
    cmp r10, #0
    blt ta_out
    add r0, r9, r7
    cmp r0, #800
    bgt ta_out
    add r0, r10, r8
    cmp r0, #480
    bgt ta_out
    movw r0, #800
    mla r0, r10, r0, r9
    add.w r4, r4, r0, lsl #1            @ r4 the rect's first pixel
    movs r0, #29
    bl tc_colour
    mov r11, r0
    tst r6, #2
    bne ta_pedal
    mov r0, r4
    mov r1, r7
    mov r2, r8
    bl tc_max
    cmp r0, #0
    beq ta_out
    mov r9, r0                          @ the icon's brightest
    movs r10, #0
1:  movs r6, #0
2:  ldrh r0, [r4, r6, lsl #1]
    bl tc_ch
    lsls r0, r0, #1
    cmp r0, r9
    ite hs
    movhs r0, r11
    movlo r0, #0
    strh r0, [r4, r6, lsl #1]
    adds r6, #1
    cmp r6, r7
    blo 2b
    add.w r4, r4, #1600
    adds r10, #1
    cmp r10, r8
    blo 1b
    b ta_out
ta_pedal:
    ands r9, r6, #5                     @ r9 = 1: the title's drawing, from its pixel (1, 1); 0: a favorite's, the tile's
    it ne
    movne r9, #1
    movs r10, #0                        @ y
1:  movs r6, #0                         @ x
2:  add r2, r10, r9
    add r1, r6, r9
    add r0, r9, #(PEDAL_TITLE - 1)
    bl tm_bit
    cmp r0, #0
    ite ne
    movne r0, r11
    moveq r0, #0
    strh r0, [r4, r6, lsl #1]
    adds r6, #1
    cmp r6, r7
    blo 2b
    add.w r4, r4, #1600
    adds r10, #1
    cmp r10, r8
    blo 1b
ta_out:
    add sp, #12
    pop {r4-r11, pc}

@ ta_tile (r0 canvas, r1 widget, r2 its offset from the first frame): a NAM block's frame, shown, on a frame buffer, its
@ capture without a picture (fe_hook draws a picture over the frame itself): the frame's 38 x 38 inside (fe_hook's
@ square) becomes the type's drawing (tr_art: the amp box with its word, the pedal with NAM) in NAM's colour, scaled
@ full or, bypassed (the frame's picture one of the Amp row's bypassed three, AMP_OFF), at the stock tiles' dimming
@ (11 / 29), on black.
ta_tile:
    push {r4-r11, lr}
    sub sp, #4
    mov r4, r0
    mov r5, r1
    movs r3, #0x4c
    udiv r6, r2, r3
    mls r3, r6, r3, r2
    cmp r3, #0
    bne tt_out
    ldrb r0, [r5, #0x1d]
    cmp r0, #1
    bne tt_out
    mov r0, r4
    bl tc_fb
    cmp r0, #0
    beq tt_out
    lsrs r0, r6, #3                     @ the block id: 10 (2 path + slot / 8) + slot % 8 + 1
    movs r1, #10
    mul r0, r0, r1
    and r1, r6, #7
    add r0, r1
    adds r6, r0, #1
    mov r0, r6
    bl tp_type                          @ r1 its preset id
    mov r7, r0                          @ r7 = the type (its drawing)
    cmp r0, #NWORDS
    bhs tt_out
    mov r0, r6
    bl tp_of
    cmp r0, #0
    bne tt_out
    ldrb r0, [r5, #0x1c]                @ the centre, as fe_hook finds it
    cmp r0, #8
    bhi tt_out
    movs r1, #3
    udiv r2, r0, r1
    mls r1, r2, r1, r0
    ldr r3, [r5, #0x14]
    mul r1, r1, r3
    ldr r8, [r5, #0xc]
    sub.w r8, r8, r1, asr #1
    add.w r8, r8, r3, asr #1
    ldr r3, [r5, #0x18]
    mul r2, r2, r3
    ldr r9, [r5, #0x10]
    sub.w r9, r9, r2, asr #1
    add.w r9, r9, r3, asr #1
    cmp r3, #68                         @ the lifted block's move frame: its frame the top 52 rows
    it eq
    subeq r9, #8
    subs r8, #19
    subs r9, #19
    cmp r8, #0
    blt tt_out
    cmp r9, #0
    blt tt_out
    movw r0, #800 - 38
    cmp r8, r0
    bgt tt_out
    movw r0, #480 - 38
    cmp r9, r0
    bgt tt_out
    movw r0, #800
    mla r0, r9, r0, r8
    add.w r4, r4, r0, lsl #1            @ r4 the square's first pixel
    mov r0, r4                          @ nothing painted there: left alone
    movs r1, #38
    movs r2, #38
    bl tc_max
    cmp r0, #0
    beq tt_out
    ldr r0, [r5, #4]                    @ the frame's picture, one of the stock's six for the Amp category: on, or
    movw r2, #:lower16:AMP_OFF          @ (AMP_OFF: entries 3..5) its bypassed plain / selected / other-row variant:
    movt r2, #:upper16:AMP_OFF          @ then the stock tiles' dimming, 11 / 29 (Delay 255 -> 99)
    movs r1, #29
    ldr r3, [r2]
    cmp r0, r3
    beq 7f
    ldr r3, [r2, #4]
    cmp r0, r3
    beq 7f
    ldr r3, [r2, #8]
    cmp r0, r3
    bne 6f
7:  movs r1, #11
6:  mov r0, r1
    bl tc_colour
    mov r11, r0
    movs r9, #0
4:  movs r8, #0
5:  mov r0, r7
    mov r1, r8
    mov r2, r9
    bl tm_bit
    cmp r0, #0
    ite ne
    movne r0, r11
    moveq r0, #0
    strh r0, [r4, r8, lsl #1]
    adds r8, #1
    cmp r8, #ART_SIDE
    blo 5b
    add.w r4, r4, #1600
    adds r9, #1
    cmp r9, #ART_SIDE
    blo 4b
tt_out:
    add sp, #4
    pop {r4-r11, pc}

@ tr_card (AAPCS; HOME + 12): r0 = a type (tr_ids' order), r1 = 36 x 36 RGB555 out: its drawing's middle 36 x 36 in
@ NAM's colour, 0 elsewhere (Look A's model list cards)
tr_card:
    push {r4-r8, lr}
    mov r4, r0
    mov r5, r1
    movs r0, #29
    bl tc_colour
    mov r8, r0
    movs r7, #1
1:  movs r6, #1
2:  mov r0, r4
    mov r1, r6
    mov r2, r7
    bl tm_bit
    cmp r0, #0
    ite ne
    movne r0, r8
    moveq r0, #0
    strh r0, [r5], #2
    adds r6, #1
    cmp r6, #37
    blo 2b
    adds r7, #1
    cmp r7, #37
    blo 1b
    pop {r4-r8, pc}

@ tm_bit: r0 drawing, r1 x, r2 y -> r0 its pixel (0 / 1); r3 used
tm_bit:
    movs r3, #ART_SIDE
    mla r0, r0, r3, r2
    movs r3, #ART_ROW
    mul r0, r0, r3
    add.w r0, r0, r1, lsr #3
    adr.w r3, tr_art
    ldrb r0, [r3, r0]
    and r1, r1, #7
    rsb r1, r1, #7
    lsrs r0, r0, r1
    and r0, r0, #1
    bx lr

@ tc_type: r0 = a block's description -> r0 = the place of its preset id in tr_ids (the Pedal's: NAMP), NWORDS for any
@ other block; r1-r3 used
tc_type:
    ldr r1, [r0]
    ldrb r2, [r0, #4]
    lsrs r1, r1, #8
    orr r1, r1, r2, lsl #24
    adr.w r3, tr_ids
    movs r0, #0
1:  ldrh r2, [r3], #2
    cmp r2, r1
    beq 2f
    adds r0, #1
    cmp r0, #NWORDS
    blo 1b
2:  bx lr

@ tc_colour: r0 = a strength 0..29 (29 full) -> r0 = NAM's colour (tr_colour, 0xRRGGBB) at it, RGB555; r1-r3, r12 used
tc_colour:
    ldr r1, tr_colour
    mov r12, #232                       @ 8 * 29: an 8-bit channel times the strength, to 5 bits
    ubfx r2, r1, #16, #8
    mul r2, r2, r0
    udiv r2, r2, r12
    ubfx r3, r1, #8, #8
    mul r3, r3, r0
    udiv r3, r3, r12
    uxtb r1, r1
    mul r1, r1, r0
    udiv r1, r1, r12
    lsls r0, r2, #10
    orr r0, r0, r3, lsl #5
    orr r0, r0, r1
    bx lr

@ tc_ch: r0 = an RGB555 pixel -> r0 = its brightest channel (0..31); r1 used
tc_ch:
    ubfx r1, r0, #10, #5
    push {r2}
    ubfx r2, r0, #5, #5
    and r0, r0, #31
    cmp r1, r0
    it hi
    movhi r0, r1
    cmp r2, r0
    it hi
    movhi r0, r2
    pop {r2}
    bx lr

@ tc_max: r0 = a rect's first pixel (rows 800 apart), r1 = w, r2 = h -> r0 = its brightest channel
tc_max:
    push {r4-r7, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    movs r7, #0
1:  movs r3, #0
2:  ldrh r0, [r4, r3, lsl #1]
    bl tc_ch
    cmp r0, r7
    it hi
    movhi r7, r0
    adds r3, #1
    cmp r3, r5
    blo 2b
    add.w r4, r4, #1600
    subs r6, #1
    bne 1b
    mov r0, r7
    pop {r4-r7, pc}

@ tc_fb: r0 = a canvas -> r0 = 1 on a frame buffer, else 0; r1 used
tc_fb:
    ldr r1, =FB0
    cmp r0, r1
    beq 1f
    ldr r1, =FB1
    cmp r0, r1
    beq 1f
    movs r0, #0
    bx lr
1:  movs r0, #1
    bx lr

@ tr_draw: the stock picture paint (canvas r0, clip r1, widget r2) jumps here in a build without Look A: the stock paint
@ (its first 8 bytes replayed by tr_stock), then tr_after.
tr_draw:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r2
    bl tr_stock
    mov r0, r4
    mov r1, r5
    pop {r4, r5, r6, lr}
    b tr_after

@ tr_stock: the stock paint's first 8 bytes (push {r4, r5, r6, lr}; mov r4, r2; sub sp, #0x18; mov r5, r0), then on in it
tr_stock:
    push {r4, r5, r6, lr}
    mov r4, r2
    sub sp, #0x18
    mov r5, r0
    ldr.w pc, tr_cont

.align 2
tr_back:
    .word BACK | 1
tr_cont:
    .word STOCK_CONT | 1
.ltorg
