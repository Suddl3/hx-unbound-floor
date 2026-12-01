@ settings.s: on-unit settings for features (settings.py declares them; docs/SETTINGS.md is the how-to).
@
@ Three trampolines (8 bytes each, ldr.w pc,[pc]) enter here:
@ - fs_limits over the limits function 0x2814ea2c (r0 = a 40-byte Global Settings record, ID at +4). The firmware calls
@   it for every record at boot and on "Restore Global Settings". For our IDs it writes the record as the stock code
@   writes an int setting - {type 2, u32} pairs at +8 value, +0x10 min, +0x18 max, +0x20 default, value = default - and
@   returns 0; on the boot after a firmware install it puts the value fs_keep carried over in instead (and notes it in
@   fs_flag). Other IDs go on to the stock code (its first two instructions replayed).
@ - fs_saved over 0x281514a4, the end of the settings' boot init, where it clears the main store's state (dirty bytes
@   included): after that clear, when a carried value went in, it marks the store for saving (the dirty bytes, as the
@   stock setter does), so the file has the value again before the next power-off or install.
@ - fs_keep over the Globals reset 0x280fa758, which an install's boot (boot state 0x100) runs to delete the Globals
@   files before the settings are loaded. It first reads Globals file 1 (the main store) with the stock reader into the
@   records (they are set up again right after), and keeps the value of each of our IDs when the file came from a build
@   that declared that ID too (the marker ID holds MAGIC << 20 and one bit per spare ID the build declared) and the value
@   is within our range. Then the reset runs as before. The footswitch "reset globals" boot also has state 0x100.
@ - fs_text over the value-text function 0x280941c0 (r0 ID, r1 -> {type, -, -, -, u32 value}, r2 out, r3 size): for our
@   IDs the choice's string or the number, clamped to the range, at most size - 1 characters and a NUL; returns 0.
@   Other IDs go to fs_next (the DSP meter's dm_text when the build has it) or to the stock code.
@
@ The Unbound category (Global Settings' 7th icon, a page per feature; only patched in when a feature has Unbound
@ settings). The stock grid code is patched in place for a 4 x 2 grid (settings.py); these hooks handle category 6:
@ - fs_hilite replaces the grid's highlight block: dim / lit image and grey / white label for the old and new category,
@   with category 6's widgets (fs_w7) outside the packed menu block; fs_init7 / fs_paint7 / fs_show7 create, paint and
@   invalidate them at the ends of the menu's init, paint and show handler;
@ - fs_slot (slot -> setting ID's default case), fs_turn / fs_press (knob turn / press switches), fs_repaint (the
@   changed-setting repaint switch) give category 6 the Unbound page table and pass 0..5 on to the stock cases;
@ - fs_title sets the knob panel's title: "Unbound: <feature>" for each Unbound page, else the stock title.
@ The 7-entry arrays the stock code reads through re-pointed literals (page counts, titles, icons) are here too.
@
@ Position independent. settings.py appends the table at fs_tab: u32 count, then per ID 24 bytes {u16 id, u8 pool bit,
@ u8 kind (0 choices, 1 number, 2 the marker), u16 offset of its first string, u16 0, i32 min, i32 max, i32 default,
@ u32 carried value (0xffffffff: none)}, then the strings (16 bytes per choice), then any page tables it moved.
.syntax unified
.thumb
.fpu fpv4-sp-d16                    @ (the replayed vpush {d8})

.equ LIMITS_REST, 0x2814ea37        @ the limits function after its first two instructions
.equ LIMITS_ERR, 0x2814f0f1         @ its out-of-range path (the bge.w the trampoline covers half of)
.equ KEEP_REST, 0x280fa761          @ the Globals reset after its first four instructions
.equ READ_FILE, 0x280fa8e9          @ the Globals file reader (n): file 1 is the main store
.equ TEXT_REST, 0x280941c9          @ the value-text function after its first two instructions
.equ BOOT_STATE, 0x282c574c         @ the boot's reset mode: 0x100 after an install (and the footswitch globals reset)
.equ INSTALL, 0x100
.equ RECORDS, 0x284e80ac            @ the main store's records (0x28 bytes each)
.equ MARKER_VALUE, 0x8f4            @ the marker ID 57's value: 57 * 0x28 + 0xc
.equ MAGIC, 0x5e7
.equ SAVED_REST, 0x281514ad         @ the settings' boot init after the store clear the trampoline covers
.equ BOOT_LO, 0x28151320            @ the settings' boot init: its limits calls return inside it
.equ BOOT_LEN, 0x41a
.equ E_SIZE, 24
.equ LOCK, 0x2808ee39               @ the GUI widget lock / unlock
.equ UNLOCK, 0x2808ee45
.equ SET_IMAGE, 0x2808e605          @ (image widget, picture index)
.equ SET_COLOUR, 0x2808e081         @ (label, rgb24)
.equ ERASE_IMAGE, 0x2808e4e1        @ (target, target, widget)
.equ ERASE_LABEL, 0x2808de51
.equ PAINT_IMAGE, 0x2808e56d
.equ PAINT_LABEL, 0x2808de85
.equ INVAL_IMAGE, 0x2808e4c5        @ (widget)
.equ INVAL_LABEL, 0x2808de25
.equ IMAGE_INIT, 0x2808e78d         @ (widget, its dirty object)
.equ IMAGE_POS, 0x2808e679          @ (widget, x, y)
.equ IMAGE_ANCHOR, 0x2808e6f5
.equ LABEL_INIT, 0x2808e201
.equ LABEL_POS, 0x2808e009
.equ LABEL_FONT, 0x2808e0b1
.equ LABEL_ANCHOR, 0x2808e141
.equ LABEL_BUFFER, 0x2808e199       @ (label, buffer, length)
.equ SET_TEXT, 0x2808df41           @ (label, text, length)
.equ SLOT_PAINT, 0x280c2da5         @ (knob panel, slot)
.equ SET_TITLE, 0x280cd275          @ (text): the knob panel's title
.equ STOCK_TITLES, 0x280c3ebc       @ u32[6]: the stock categories' title strings
.equ HILITE_DONE, 0x280c3f83        @ the grid's move after its highlight block
.equ REDRAW, 0x2808a061
.equ TURN_JOIN, 0x280c3b49          @ knob turn with r4 = the ID
.equ TURN_NONE, 0x280c3b35
.equ PRESS_JOIN, 0x280c375f         @ knob press with r5 = the ID
.equ PRESS_NONE, 0x280c3791
.equ REPAINT_DONE, 0x280c3231
.equ REPAINT_NONE, 0x280c3561
.equ TITLE_BACK, 0x280c2f5f
.equ COLOUR_DIM, 0x666666           @ an unselected category's label
.equ UB, 6                          @ the Unbound category
.equ W7_LABEL, 0x50                 @ fs_w7: image widget +0 (dirty +0x24), label +0x50 (dirty +0x80, buffer +0xa8)
.equ GRID_X, 490                    @ the Unbound cell (column 2, row 1 of the 4 x 2 grid)
.equ GRID_Y, 249
.equ LABEL_Y, 283
.equ DIM_ICON, 690

    .text
    .align 2
.thumb_func
fs_limits:                          @ r0 the record; lr the caller
    push {r4, r5, lr}
    ldr r3, [r0, #4]
    bl find
    cbz r1, lim_stock
    movs r2, #2                     @ an int
    strb r2, [r0, #8]
    strb r2, [r0, #0x10]
    strb r2, [r0, #0x18]
    strb r2, [r0, #0x20]
    ldr r2, [r1, #8]
    str r2, [r0, #0x14]
    ldr r2, [r1, #12]
    str r2, [r0, #0x1c]
    ldr r2, [r1, #16]
    str r2, [r0, #0x24]
    str r2, [r0, #0xc]
    ldr r2, [r1, #20]               @ a value fs_keep carried over
    adds r3, r2, #1
    beq lim_done
    ldr r3, [sp, #8]                @ only for the boot's own calls (not "Restore Global Settings")
    bic r3, r3, #1
    ldr r4, =BOOT_LO
    subs r3, r3, r4
    movw r4, #BOOT_LEN
    cmp r3, r4
    bhs lim_done
    str r2, [r0, #0xc]
    adr r3, fs_flag                 @ fs_saved marks the store for saving once the boot has cleared its state
    movs r4, #1
    strb r4, [r3]
lim_done:
    movs r0, #0
    pop {r4, r5, pc}
lim_stock:
    pop {r4, r5, lr}
    ldr r3, [r0, #4]                @ the two instructions the trampoline covers
    cmp.w r3, #0x17e
    bge lim_err
    ldr pc, =LIMITS_REST
lim_err:
    ldr pc, =LIMITS_ERR

find:                               @ r3 an ID -> r1 its entry, or 0; uses r2, r12
    adr.w r1, fs_tab
    ldr r2, [r1], #4
find_next:
    cbz r2, find_none
    ldrh r12, [r1]
    cmp r12, r3
    it eq
    bxeq lr
    adds r1, #E_SIZE
    subs r2, #1
    b find_next
find_none:
    movs r1, #0
    bx lr

.thumb_func
fs_keep:                            @ the Globals reset's start (no arguments)
    push {r3, r4, r5, r6, r7, lr}   @ (an even count: sp stays 8-byte aligned at the call)
    ldr r0, =BOOT_STATE
    ldr r0, [r0]
    cmp r0, #INSTALL
    bne keep_go
    movs r0, #1
    ldr r3, =READ_FILE
    blx r3                          @ the main store's file into the records, as the boot would load it
    cmp r0, #0
    blt keep_go
    ldr r4, =RECORDS                @ (a file the reader can't parse leaves the records zero from boot: no magic)
    ldr.w r5, [r4, #MARKER_VALUE]
    lsrs r6, r5, #20
    movw r7, #MAGIC
    cmp r6, r7
    bne keep_go                     @ not written by a build with this framework: nothing carried
    adr.w r1, fs_tab
    ldr r2, [r1], #4
keep_next:
    cbz r2, keep_go
    ldrb r3, [r1, #3]
    cmp r3, #2
    beq keep_skip                   @ (the marker itself)
    ldrb r3, [r1, #2]
    lsr.w r6, r5, r3
    tst.w r6, #1
    beq keep_skip                   @ the old build did not declare this ID
    ldrh r3, [r1]
    movs r6, #0x28
    mla r6, r3, r6, r4
    ldr r6, [r6, #0xc]
    ldr r3, [r1, #8]
    cmp r6, r3
    blt keep_skip
    ldr r3, [r1, #12]
    cmp r6, r3
    bgt keep_skip
    str r6, [r1, #20]
keep_skip:
    adds r1, #E_SIZE
    subs r2, #1
    b keep_next
keep_go:
    pop {r3, r4, r5, r6, r7, lr}
    push {r4, r5, r6, lr}           @ the four instructions the trampoline covers
    sub sp, #0x88
    movs r0, #0x14
    movs r2, #0xa0
    ldr pc, =KEEP_REST

.thumb_func
fs_saved:                           @ 0x281514a4: r3 = the main store's state, r2 = 0, r0 / r1 live
    str r2, [r3]                    @ the four instructions the trampoline covers (the stock clear, +0 .. +11)
    str r2, [r3, #4]
    str r2, [r3, #8]
    movs r4, #3
    adr r12, fs_flag
    ldrb.w r12, [r12]
    cmp.w r12, #0
    beq saved_go
    movs r2, #1                     @ a carried value went in: the dirty bytes, as the stock setter sets them
    strb r2, [r3, #5]
    strb r2, [r3, #10]
    movs r2, #0
saved_go:
    ldr pc, =SAVED_REST

.thumb_func
fs_text:                            @ r0 ID, r1 -> value, r2 out, r3 size
    push {r1, r2, r3, lr}
    mov r3, r0
    bl find
    cbnz r1, text_ours
    pop {r1, r2, r3, lr}
    ldr r12, fs_next
    cmp r12, #0
    it ne
    bxne r12                        @ the DSP meter's dm_text
    push.w {r4, r5, r6, r7, r8, r9, lr}  @ the two instructions the trampoline covers
    vpush {d8}
    ldr pc, =TEXT_REST
text_ours:                          @ the stack: 12 bytes of digits, r4-r6, then r1 (+24), r2 out (+28), r3 size (+32), lr
    push {r4, r5, r6}
    sub sp, #12
    ldr r0, [sp, #24]
    ldr r0, [r0, #4]                @ the value, clamped to min..max
    ldr r2, [r1, #8]
    cmp r0, r2
    it lt
    movlt r0, r2
    ldr r2, [r1, #12]
    cmp r0, r2
    it gt
    movgt r0, r2
    ldrb r2, [r1, #3]
    cbnz r2, text_number
    adr.w r12, fs_tab               @ a choice: strings + first string + 16 * value
    ldr r2, [r12], #4
    movs r3, #E_SIZE
    mla r12, r2, r3, r12
    ldrh r2, [r1, #4]
    add r12, r2
    add.w r12, r12, r0, lsl #4
    b text_copy
text_number:                        @ decimal, written backwards from sp + 11
    add r12, sp, #11
    movs r2, #0
    strb r2, [r12]
    movs r3, #10
text_digit:
    udiv r2, r0, r3
    mls r4, r2, r3, r0
    adds r4, #0x30
    strb r4, [r12, #-1]!
    movs r0, r2
    bne text_digit
text_copy:                          @ r12 the string: at most size - 1 characters, then a NUL
    ldr r2, [sp, #28]
    ldr r3, [sp, #32]
    subs r3, #1
    blt text_done
text_char:
    cbz r3, text_end
    ldrb r0, [r12], #1
    cbz r0, text_end
    strb r0, [r2], #1
    subs r3, #1
    b text_char
text_end:
    movs r0, #0
    strb r0, [r2]
text_done:
    movs r0, #0
    add sp, #12
    pop {r4, r5, r6}
    pop {r1, r2, r3, pc}

@ ---- the Unbound category ----------------------------------------------------------------------------------------

.thumb_func
fs_hilite:                          @ 0x280c3f2c: r4 the menu data, r6 the old category, r5 the new one
    ldr r3, =LOCK
    blx r3
    mov r0, r6
    movs r1, #0
    bl hl_one
    mov r0, r5
    movs r1, #1
    bl hl_one
    ldr r3, =UNLOCK
    blx r3
    ldr pc, =HILITE_DONE

hl_one:                             @ r0 a category, r1 1 lit / 0 dim (r7, r8 are free in the grid's move)
    push {r7, lr}
    mov r7, r0
    mov r8, r1
    cmp r7, #UB
    beq hl_own
    movs r2, #0x24
    mla r0, r7, r2, r4
    adds r0, #0xfc
    b hl_image
hl_own:
    adr.w r0, fs_w7
hl_image:
    adr.w r2, fs_dim7
    cmp.w r8, #0
    it ne
    addne r2, #28                   @ fs_lit7
    ldr.w r1, [r2, r7, lsl #2]
    ldr r3, =SET_IMAGE
    blx r3
    cmp r7, #UB
    beq hl_ownl
    movs r2, #0x30
    mla r0, r7, r2, r4
    add.w r0, r0, #0x2c4
    b hl_colour
hl_ownl:
    adr.w r0, fs_w7
    adds r0, #W7_LABEL
hl_colour:
    cmp.w r8, #0
    ite eq
    ldreq r1, =COLOUR_DIM
    mvnne r1, #0xff000000           @ white
    ldr r3, =SET_COLOUR
    blx r3
    pop {r7, pc}

.thumb_func
fs_init7:                           @ 0x280c4420, the menu's init end: r0-r2 the last label's set-text arguments
    pop.w {r4, r5, r6, r7, r8, r9, r10, r11, lr}   @ the replay
    push {r0, r1, r2, r4, r5, r6, r7, lr}
    bl fs_make7
    pop {r0, r1, r2, r4, r5, r6, r7, lr}
    ldr pc, =SET_TEXT               @ the replayed tail call

.thumb_func
fs_make7:                           @ the Unbound cell's widgets, as the stock init makes the others (callable on its own)
    push {r4, r5, r6, lr}
    adr.w r4, fs_w7
    movs r0, #0                     @ cleared first, as the stock init clears its block
    movs r1, #0
clear7:
    str r0, [r4, r1]
    adds r1, #4
    cmp r1, #0xc0
    bne clear7
    add r5, r4, #W7_LABEL
    mov r0, r4
    add r1, r4, #0x24
    ldr r3, =IMAGE_INIT
    blx r3
    mov r0, r4
    movw r1, #GRID_X
    movs r2, #GRID_Y
    ldr r3, =IMAGE_POS
    blx r3
    mov r0, r4
    movs r1, #4                     @ centred, as the stock icons
    ldr r3, =IMAGE_ANCHOR
    blx r3
    mov r0, r4
    movw r1, #DIM_ICON
    ldr r3, =SET_IMAGE
    blx r3
    mov r0, r5
    add r1, r5, #0x30
    ldr r3, =LABEL_INIT
    blx r3
    mov r0, r5
    movw r1, #GRID_X
    movw r2, #LABEL_Y
    ldr r3, =LABEL_POS
    blx r3
    mov r0, r5
    movs r1, #0                     @ the stock labels' font
    ldr r3, =LABEL_FONT
    blx r3
    mov r0, r5
    ldr r1, =COLOUR_DIM
    ldr r3, =SET_COLOUR
    blx r3
    mov r0, r5
    movs r1, #1                     @ top centre
    ldr r3, =LABEL_ANCHOR
    blx r3
    mov r0, r5
    add r1, r5, #0x58
    movs r2, #0
    ldr r3, =LABEL_BUFFER
    blx r3
    mov r0, r5
    adr.w r1, fs_ub_name
    movs r2, #7
    ldr r3, =SET_TEXT
    blx r3
    pop {r4, r5, r6, pc}

.thumb_func
fs_paint7:                          @ 0x280c4128, the menu's paint end: r4 its target (r5-sl free before the replay)
    adr.w r6, fs_w7
    add r7, r6, #W7_LABEL
    mov r0, r4
    mov r1, r4
    mov r2, r6
    ldr r3, =ERASE_IMAGE
    blx r3
    mov r0, r4
    mov r1, r4
    mov r2, r7
    ldr r3, =ERASE_LABEL
    blx r3
    mov r0, r4
    mov r1, r4
    mov r2, r6
    ldr r3, =PAINT_IMAGE
    blx r3
    mov r0, r4
    mov r1, r4
    mov r2, r7
    ldr r3, =PAINT_LABEL
    blx r3
    pop.w {r4, r5, r6, r7, r8, r9, r10, lr}        @ the replay
    ldr pc, =UNLOCK

.thumb_func
fs_show7:                           @ 0x280c41f0, the menu's show handler end (r1 = 1)
    adr.w r0, fs_w7
    ldr r3, =INVAL_IMAGE
    blx r3
    adr.w r0, fs_w7
    adds r0, #W7_LABEL
    ldr r3, =INVAL_LABEL
    blx r3
    movs r0, #1                     @ the replay: mov r0, r1; add sp, #8; pop.w {r4-r6, lr}; b.w redraw
    movs r1, #1
    add sp, #8
    pop.w {r4, r5, r6, lr}
    ldr pc, =REDRAW

.thumb_func
fs_slot:                            @ 0x280c2d54, slot -> ID for a category past the stock ones: r0 panel, r1 slot, r3 category
    cmp r3, #UB
    bne slot_none
    ldrb r3, [r0, #0xb]             @ the page
    ldr r2, fs_ub_n
    cmp r3, r2
    bhs slot_none
    add.w r3, r3, r3, lsl #1
    add.w r1, r1, r3, lsl #1        @ page * 6 + slot
    ldr r2, fs_ub_ids
    ldrh.w r0, [r2, r1, lsl #1]
    bx lr
slot_none:
    mov.w r0, #0x17e
    bx lr

.thumb_func
fs_turn:                            @ 0x280c3b1c, knob turn: r0 the event, r1 the panel, r2 the category, r3 the knob
    cmp r2, #UB
    beq turn_ub
    bhi turn_none
    adr.w r12, turn_cases
    ldr.w pc, [r12, r2, lsl #2]
turn_none:
    ldr pc, =TURN_NONE
turn_ub:
    mov r12, r0
    mov r0, r1
    mov r1, r3
    movs r3, #UB
    bl fs_slot
    mov r4, r0
    mov r0, r12
    ldr pc, =TURN_JOIN

.thumb_func
fs_press:                           @ 0x280c3740, knob press (reset to default): r0 = r4 the panel, r1 the slot, r3 the category
    cmp r3, #UB
    beq press_ub
    bhi press_none
    adr.w r12, press_cases
    ldr.w pc, [r12, r3, lsl #2]
press_none:
    ldr pc, =PRESS_NONE
press_ub:
    bl fs_slot
    mov r5, r0
    ldr pc, =PRESS_JOIN

.thumb_func
fs_repaint:                         @ 0x280c3200, a setting changed: r3 the category, r4 the panel, r5 the ID
    cmp r3, #UB
    beq rep_ub
    bhi rep_none
    adr.w r12, repaint_cases
    ldr.w pc, [r12, r3, lsl #2]
rep_none:
    ldr pc, =REPAINT_NONE
rep_ub:
    push {r6, lr}
    movs r6, #0
rep_slot:                           @ every slot showing the ID: repainted as the stock cases do
    mov r0, r4
    mov r1, r6
    movs r3, #UB
    bl fs_slot
    cmp r0, r5
    bne rep_next
    ldr r3, =LOCK
    blx r3
    mov r0, r4
    mov r1, r6
    ldr r3, =SLOT_PAINT
    blx r3
    ldr r3, =UNLOCK
    blx r3
rep_next:
    adds r6, #1
    cmp r6, #6
    bne rep_slot
    pop {r6, lr}
    ldr pc, =REPAINT_DONE

.thumb_func
fs_title:                           @ 0x280c2f54, the knob panel's title: r2 the category, r6 the panel
    cmp r2, #UB
    bne title_stock
    ldrb r3, [r6, #0xb]
    ldr r1, fs_ub_n
    cmp r3, r1
    it hs
    movhs r3, #0
    ldr r1, fs_ub_titles
    ldr.w r0, [r1, r3, lsl #2]
    b title_set
title_stock:
    ldr r3, =STOCK_TITLES
    ldr.w r0, [r3, r2, lsl #2]
title_set:
    ldr r3, =SET_TITLE
    blx r3
    ldr pc, =TITLE_BACK

    .ltorg
    .align 2
turn_cases:                         @ the stock switches' cases for categories 0..5 (their tbb tables)
    .word 0x280c3bb7, 0x280c3ba5, 0x280c3b93, 0x280c3b81, 0x280c3b6f, 0x280c3b39
press_cases:
    .word 0x280c3795, 0x280c37a7, 0x280c37b9, 0x280c37cb, 0x280c37dd, 0x280c374f
repaint_cases:
    .word 0x280c323d, 0x280c327d, 0x280c32eb, 0x280c328b, 0x280c32bb, 0x280c3211
fs_dim7:                            @ the grid pictures: dim, then lit (28 bytes on), by category
    .word 682, 694, 692, 688, 686, 684, 690
fs_lit7:
    .word 683, 695, 693, 689, 687, 685, 691
fs_icons7:                          @ the knob panel's pictures by category (literals re-pointed here)
    .word 381, 477, 447, 427, 418, 397, 435
fs_titles7:                         @ the build: the stock title pointers and fs_ub_name's address (literal re-pointed)
    .space 28
fs_counts7:                         @ the build: page counts by category (literals re-pointed)
    .space 28
fs_ub_n:                            @ the build: Unbound pages
    .word 0
fs_ub_ids:                          @ the build: address of their IDs (u16, 6 a page)
    .word 0
fs_ub_titles:                       @ the build: address of their titles (a pointer a page)
    .word 0
fs_ub_name:
    .asciz "Unbound"
    .align 3
fs_w7:                              @ the Unbound cell's image and label widgets
    .space 0xc0
    .align 2
fs_flag:                            @ 1 once a value carried over an install went in (this boot)
    .word 0
fs_next:                            @ where other IDs' value text goes (| 1), or 0: the stock code
    .word 0
fs_tab:                             @ the build appends the table here
