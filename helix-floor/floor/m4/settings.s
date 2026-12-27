@ settings.s: on-unit settings for features (settings.py declares them; docs/SETTINGS.md is the how-to).
@
@ Storage. Every setting is a field of a pack word: the main-store values of the IDs in fs_ids but 57 and 60 (bit 31 0, bits 30..27 the
@ magic 0xA, 27 data bits). A field holds (value - min) XOR (default - min), so a word of zeros under the magic is every
@ setting at its default. A word without the magic, or a field whose value falls outside min..max, reads as the
@ default. ID 60 is the second marker (bits 30..19 MAGIC2, bits 18..0 one per feature group: the groups whose fields
@ some build has set up) and ID 57 the first one (MAGIC << 20; older builds put one bit per plain ID they declared
@ below it). Each setting is shown and stepped as a virtual ID (vid, settings.py's REGISTRY): an ID no stock record has.
@
@ The table at fs_tab (settings.py writes it; docs/SETTINGS.md gives its format, which HX Edit Unbound reads too: the
@ module's start, fs_desc, names it): a 16-byte head {u8 format, u8 entries, u8 entries the hooks look up (the first
@ ones; the others only carry an old value at an install), u8 Unbound pages, u32 the groups this build declares, u32
@ fs_tab's address, u16 the strings' offset, u16 the pages' offset}, then 16 bytes an entry {u16 vid, u8 word ID,
@ u8 lsb, u8 width, u8 flags (bit 0 a number, bits 1..5 the old ID's bit in an older build's marker 57, bit 6 copy the
@ old ID's value without that bit, bit 7 shown on a page), u16 offset of its strings (the label "Section\nName", then
@ the choices, each NUL ended; 0xffff none), u16 min, u16 max, u16 default, u8 the ID it was stored at before the packs
@ (0: none), u8 its group}, then the strings, then the Unbound pages (6 u16 vids a page, a title pointer a page, the
@ titles).
@
@ Trampolines (8 bytes each, ldr.w pc, [pc]) enter here; each passes any other ID on to the stock code, replaying
@ the instructions it covers:
@ - fs_limits over the limits function 0x2814ea2c (r0 = a 40-byte record, ID at +4), which the boot and "Restore
@   Global Settings" call for every record: the IDs of fs_ids become int records 0..0x7fffffff whose default is their word's
@   default (fs_words); on the boot after a firmware install the word fs_keep carried over goes in instead (fs_flag).
@ - fs_saved over 0x281514a4, the end of the settings' boot init, where it clears the main store's state: after that
@   clear, when a carried word went in, it marks the store for saving (the dirty bytes, as the stock setter does).
@ - fs_keep over the Globals reset 0x280fa758, which an install's boot (boot state 0x100; also the footswitch "reset
@   globals" boot) runs to delete the Globals files: it first reads Globals file 1 into the records and carries the
@   pack words over: a word with the magic as it is (the fields of features this build lacks included), else the
@   defaults. A field whose group the old marker 2 lacks (or whose word was bad) takes the value of the ID it was
@   stored at before the packs, when the old file's marker 57 says that build declared it and the value is in range.
@   Marker 2 keeps the old groups and adds the build's own and those copied.
@ - fs_text over the value-text function 0x280941c0 (r0 ID, r1 -> {type, -, -, -, u32 value}, r2 out, r3 size): for a
@   vid the choice's string or the number, clamped to the range; other IDs go to fs_next (another
@   module's value text, 0 in every build) or to the stock code.
@ - for a vid, in place of the stock by-ID functions: fs_gv (GET_VALUE 0x28150828: {2, value}), fs_lg (limits_get
@   0x28150be8: the 40-byte record a plain int setting has), fs_cls (setting_class 0x28150bac: class 0), fs_lab (long
@   label 0x28094020), fs_step (0x28150cb0: the knob's step, the stock step routine 0x28122a48 on that record, then the
@   new word through the stock setter on the word's ID) and fs_reset (0x28150930: the default, likewise). The setter
@   posts the word's ID, and fs_repaint repaints every slot on the page showing a vid of that word.
@ Feature code reads a setting with GET_VALUE on its vid (settings.vid).
@
@ The Unbound category (Global Settings' 7th icon, a page per feature; only patched in when a feature has Unbound
@ settings). The stock grid code is patched in place for a 4 x 2 grid (settings.py); these hooks handle category 6:
@ - fs_hilite replaces the grid's highlight block: dim / lit image and grey / white label for the old and new category,
@   with category 6's widgets (fs_w7) outside the packed menu block; fs_init7 / fs_paint7 / fs_show7 create, paint and
@   invalidate them at the ends of the menu's init, paint and show handler. fs_show7 first places them in column 2,
@   row 1 as the menu's own widgets there are placed (category 2's x, category 4's y): the stock grid's cell, or the
@   4 x 2 cards of Look A (stage_look.py), which moves the six stock widgets as the view shows;
@ - fs_slot (slot -> setting ID's default case), fs_turn / fs_press (knob turn / press switches), fs_repaint (the
@   changed-setting repaint switch) give category 6 the Unbound page table and pass 0..5 on to the stock cases;
@ - fs_title sets the knob panel's title: "Unbound: <feature>" for each Unbound page, else the stock title.
@ The 7-entry arrays the stock code reads through re-pointed literals (page counts, titles, icons) are here too.
@
@ Position independent.
.syntax unified
.thumb
.fpu fpv4-sp-d16                    @ (the replayed vpush {d8})

.equ LIMITS_REST, 0x2814ea37        @ the limits function after its first two instructions
.equ LIMITS_ERR, 0x2814f0f1         @ its out-of-range path (the bge.w the trampoline covers half of)
.equ KEEP_REST, 0x280fa761          @ the Globals reset after its first four instructions
.equ READ_FILE, 0x280fa8e9          @ the Globals file reader (n): file 1 is the main store
.equ TEXT_REST, 0x280941c9          @ the value-text function after its first two instructions
.equ GV_LO, 0x2815083d              @ GET_VALUE: its main-store path (the blo the trampoline covers)
.equ GV_LIT, 0x281508f8             @ the literal its covered ldr r1, [pc, #0xc8] loads
.equ GV_REST, 0x28150831
.equ LG_LO, 0x28150c37              @ limits_get: its path for IDs <= 0xcb, and the rest
.equ LG_REST, 0x28150bf1
.equ CLS_LO, 0x28150bcd             @ setting_class: likewise
.equ CLS_REST, 0x28150bb5
.equ LAB_REST, 0x28094029           @ the long label after its first three instructions
.equ STEP_REST, 0x28150cb9          @ the step after its first three instructions
.equ RESET_REST, 0x28150939         @ the reset to default after its first four instructions
.equ CTX, 0x28125f99                @ () -> the settings context
.equ SET_STEP, 0x28122a49           @ (ctx, &record, &now, delta, &out, class, flag): the knob's step on a record
.equ SETTER, 0x28150915             @ (ctx, ID, &{type, u32}, source): the stock setter (posts the ID when it changes)
.equ MEMCPY, 0x281564a5             @ (out, in, n)
.equ SLOT_ID, 0x280c2cd9            @ (knob panel, slot) -> the slot's setting ID (fs_slot for Unbound)
.equ BOOT_STATE, 0x282c574c         @ the boot's reset mode: 0x100 after an install (and the footswitch globals reset)
.equ INSTALL, 0x100
.equ RECORDS, 0x284e80ac            @ the main store's records (0x28 bytes each, the value at +0xc)
.equ MAGIC, 0x5e7                   @ marker 57's top 12 bits
.equ MAGIC2, 0x5e8                  @ marker 2's (ID 60) top 12 bits
.equ PACK, 0xa                      @ a pack word's bits 31..27
.equ PACK_WORD, 0x50000000          @ a pack word with every field at its default
.equ SAVED_REST, 0x281514ad         @ the settings' boot init after the store clear the trampoline covers
.equ BOOT_LO, 0x28151320            @ the settings' boot init: its limits calls return inside it
.equ BOOT_LEN, 0x41a
.equ E_SIZE, 16
.equ IDS, 15                       @ how many IDs fs_ids has (with its padding 16 bytes, then fs_words)
.equ HEAD, 16                       @ the table's head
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
.equ GRID_X, 490                    @ the Unbound cell (column 2, row 1 of the 4 x 2 grid) as the init makes it
.equ GRID_Y, 249
.equ LABEL_Y, 283
.equ MENU, 0x2818884c               @ the menu's widgets: pictures +0xfc (0x24 apart: +0xc x, +0x10 y), labels +0x2c4
.equ PICTURES, 0xfc                 @ (0x30 apart: +8 x, +0xc y), by category
.equ LABELS, 0x2c4
.equ DIM_ICON, 690

    .text
    .align 2
fs_desc:                            @ the build: "SETS", then the editor's settings blob ("set" and its bin head, then
    .word 0x53544553                @ fs_tab to the module's end): its offset in the module and its length. HX Edit
    .word 0, 0                      @ Unbound's identify query (unbound_info.s) finds it by fs_limits' trampoline
.thumb_func
fs_limits:                          @ r0 the record; lr the caller
    push {r4, r5, lr}
    ldr r3, [r0, #4]
    bl word_of                      @ {default, carried} of a marker or a pack word
    cbz r1, lim_stock
    movs r2, #2                     @ an int
    strb r2, [r0, #8]
    strb r2, [r0, #0x10]
    strb r2, [r0, #0x18]
    strb r2, [r0, #0x20]
    movs r2, #0
    str r2, [r0, #0x14]
    mvn r2, #0x80000000
    str r2, [r0, #0x1c]
    ldr r2, [r1]
    str r2, [r0, #0x24]
    str r2, [r0, #0xc]
    ldr r2, [r1, #4]                @ a word fs_keep carried over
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
    adr.w r3, fs_flag                 @ fs_saved marks the store for saving once the boot has cleared its state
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

word_of:                            @ r3 an ID -> r1 its {default, carried} in fs_words, or 0; uses r2, r12
    adr.w r1, fs_ids
    movs r2, #IDS - 1
word_next:
    ldrb.w r12, [r1, r2]
    cmp r12, r3
    beq word_found
    subs r2, #1
    bpl word_next
    movs r1, #0
    bx lr
word_found:
    add.w r1, r1, r2, lsl #3
    adds r1, #16
    bx lr

find:                               @ r3 a vid -> r1 its entry, or 0; uses r2, r12
    adr.w r1, fs_tab
    ldrb r2, [r1, #2]
    adds r1, #HEAD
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

word_at:                            @ r1 an entry -> r12 the address of its pack word's value; uses r2
    ldrb r12, [r1, #2]
    movs r2, #0x28
    mul r12, r12, r2
    ldr r2, =RECORDS + 0xc
    add r12, r2
    bx lr

fget:                               @ r1 an entry -> r0 its value (the default when the word or the field is bad); uses r2, r3, r12
    push {lr}
    bl word_at
    ldr r0, [r12]
    pop {lr}
    ldrh r12, [r1, #12]             @ the default
    lsrs r2, r0, #27
    cmp r2, #PACK
    bne fget_default
    ldrb r2, [r1, #3]
    lsrs r0, r2
    ldrb r2, [r1, #4]
    movs r3, #1
    lsls r3, r2
    subs r3, #1
    ands r0, r3                     @ the field
    ldrh r2, [r1, #8]
    sub r3, r12, r2
    eors r0, r3
    add r0, r2                      @ (field ^ (default - min)) + min
    ldrh r2, [r1, #10]
    cmp r0, r2
    it ls
    bxls lr
fget_default:
    mov r0, r12
    bx lr

fput:                               @ r0 a value in range, r1 its entry, r12 a pack word -> r0 the word with it; uses r2, r3
    ldrh r2, [r1, #8]
    subs r0, r0, r2
    ldrh r3, [r1, #12]
    subs r3, r3, r2
    eors r0, r3                     @ (value - min) ^ (default - min)
    ldrb r2, [r1, #4]
    movs r3, #1
    lsls r3, r2
    subs r3, #1
    ands r0, r3
    ldrb r2, [r1, #3]
    lsls r0, r2
    lsls r3, r2                     @ the field's bits
    bic.w r12, r12, r3
    orr.w r0, r0, r12
    bx lr

fnew:                               @ r0 a value in range, r1 its entry -> r0 its word as stored now with it (a word
    push {r0, lr}                   @ without the magic starts again at the defaults); uses r2, r3, r12
    bl word_at
    ldr r12, [r12]
    lsr.w r2, r12, #27
    cmp r2, #PACK
    it ne
    movne r12, #PACK_WORD
    pop {r0, lr}
    b fput

str_of:                             @ r1 an entry -> r0 its first string (the label); uses r2
    adr.w r0, fs_tab
    ldrh r2, [r0, #12]              @ the strings' offset
    add r0, r2
    ldrh r2, [r1, #6]
    add r0, r2
    bx lr

.thumb_func
fs_gv:                              @ 0x28150828 GET_VALUE: r0 ID, r1 out {type, u32}
    push {r0, r1, r2, r3, lr}
    mov r3, r0
    bl find
    cbz r1, gv_stock
    bl fget
    ldr r1, [sp, #4]
    movs r2, #2
    strb r2, [r1]
    str r0, [r1, #4]
    movs r0, #0
    add sp, #8
    pop {r2, r3, pc}
gv_stock:
    pop {r0, r1, r2, r3, lr}
    cmp.w r0, #0x17e                @ the 8 bytes the trampoline covers: cmp.w ; blo ; ldr r1, [pc, #0xc8]
    it lo
    ldrlo pc, =GV_LO
    ldr r1, =GV_LIT
    ldr r1, [r1]
    ldr pc, =GV_REST

.thumb_func
fs_lg:                              @ 0x28150be8 limits_get: r0 ID, r1 out (a 40-byte record)
    push {r4, r5, r6, lr}
    mov r4, r1
    mov r3, r0
    bl find
    cbz r1, lg_stock
    mov r5, r1
    bl fget
    movs r2, #0
    str r2, [r4]
    ldrh r2, [r5]
    str r2, [r4, #4]                @ the vid
    movs r2, #2
    str r2, [r4, #8]                @ {2, value}, {2, min}, {2, max}, {2, default}
    str r0, [r4, #12]
    str r2, [r4, #16]
    ldrh r3, [r5, #8]
    str r3, [r4, #20]
    str r2, [r4, #24]
    ldrh r3, [r5, #10]
    str r3, [r4, #28]
    str r2, [r4, #32]
    ldrh r3, [r5, #12]
    str r3, [r4, #36]
    movs r0, #0
    pop {r4, r5, r6, pc}
lg_stock:
    mov r1, r4
    pop {r4, r5, r6, lr}
    push {r4, lr}                   @ the 8 bytes the trampoline covers, ending on their compare
    mov r4, r1
    cmp r0, #0xcb
    it ls
    ldrls pc, =LG_LO
    ldr pc, =LG_REST

.thumb_func
fs_cls:                             @ 0x28150bac setting_class: r0 ID, r1 out (u8)
    push {r1, r2, r3, lr}
    mov r3, r0
    bl find
    cbz r1, cls_stock
    ldr r1, [sp]
    movs r0, #0
    strb r0, [r1]
    pop {r1, r2, r3, pc}
cls_stock:
    pop {r1, r2, r3, lr}
    cmp r0, #0xcb                   @ the 8 bytes the trampoline covers, ending on their last compare
    it ls
    ldrls pc, =CLS_LO
    subs r0, #0xfa
    cmp r0, #0x83
    ldr pc, =CLS_REST

.thumb_func
fs_lab:                             @ 0x28094020 long label: r0 ID, r1 out, r2 size
    push {r1, r2, r3, lr}
    mov r3, r0
    bl find
    cbz r1, lab_stock
    bl str_of
    mov r1, r0
    ldr r0, [sp]
    ldr r2, [sp, #4]
    ldr r3, =MEMCPY                 @ as the stock code copies a label
    blx r3
    movs r0, #0
    pop {r1, r2, r3, pc}
lab_stock:
    pop {r1, r2, r3, lr}
    push {r4, r5, r6, lr}           @ the 8 bytes the trampoline covers
    sub.w r3, r0, #0xbe
    mov r5, r1
    ldr pc, =LAB_REST

.thumb_func
fs_step:                            @ 0x28150cb0: r0 ID, r1 delta, r2 flag -> 1 when the value changed
    push {r4, r5, r6, r7, lr}
    sub sp, #0x4c                   @ [sp] the step's stack arguments, +0x10 the record, +0x38 now, +0x40 out
    mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r3, r0
    bl find
    cbz r1, step_stock
    mov r7, r1
    mov r0, r4
    add r1, sp, #0x10
    bl fs_lg
    movs r0, #2
    str r0, [sp, #0x38]
    ldr r0, [sp, #0x1c]             @ the record's value
    str r0, [sp, #0x3c]
    add r0, sp, #0x40
    str r0, [sp]
    movs r0, #0
    str r0, [sp, #4]                @ class 0
    str r6, [sp, #8]
    str r0, [sp, #0x40]
    str r0, [sp, #0x44]
    ldr r3, =CTX
    blx r3
    add r1, sp, #0x10
    add r2, sp, #0x38
    mov r3, r5
    ldr r12, =SET_STEP
    blx r12
    cmp r0, #0
    blt step_same
    ldrb r0, [sp, #0x40]
    cmp r0, #2
    bne step_same
    ldr r0, [sp, #0x44]
    ldr r1, [sp, #0x3c]
    cmp r0, r1
    beq step_same
    mov r1, r7
    bl fnew
    str r0, [sp, #0x44]             @ out: {2, the new word}
    ldr r3, =CTX
    blx r3
    ldrb r1, [r7, #2]
    add r2, sp, #0x40
    movs r3, #1
    ldr r12, =SETTER
    blx r12
    movs r0, #1
    b step_done
step_same:
    movs r0, #0
step_done:
    add sp, #0x4c
    pop {r4, r5, r6, r7, pc}
step_stock:
    mov r0, r4
    mov r1, r5
    mov r2, r6
    add sp, #0x4c
    pop {r4, r5, r6, r7, lr}
    push.w {r4, r5, r6, r7, r8, lr}   @ the 8 bytes the trampoline covers
    sub sp, #0x58
    mov r6, r1
    ldr pc, =STEP_REST

.thumb_func
fs_reset:                           @ 0x28150930: r0 ctx, r1 ID, r2 flag (the setter's source): the default
    push {r0, r1, r2, r4, r5, lr}
    mov r3, r1
    bl find
    cbz r1, reset_stock
    mov r4, r1
    ldrh r0, [r1, #12]
    bl fnew
    sub sp, #8
    movs r2, #2
    str r2, [sp]
    str r0, [sp, #4]
    ldr r0, [sp, #8]                @ ctx
    ldrb r1, [r4, #2]
    ldr r3, [sp, #16]               @ the flag
    mov r2, sp
    ldr r12, =SETTER
    blx r12
    add sp, #20
    pop {r4, r5, pc}
reset_stock:
    pop {r0, r1, r2, r4, r5, lr}
    push {r4, lr}                   @ the 8 bytes the trampoline covers, ending on their compare
    sub sp, #8
    mov r3, r2
    cmp r1, #0x88
    ldr pc, =RESET_REST

.thumb_func
fs_keep:                            @ the Globals reset's start (no arguments)
    push {r3, r4, r5, r6, r7, r8, r9, lr}
    ldr r0, =BOOT_STATE
    ldr r0, [r0]
    cmp r0, #INSTALL
    bne keep_go
    movs r0, #1
    ldr r3, =READ_FILE
    blx r3                          @ the main store's file into the records, as the boot would load it
    cmp r0, #0
    blt keep_go
    ldr r4, =RECORDS + 0xc          @ (a file the reader can't parse leaves the records zero from boot: no magic)
    adr.w r5, fs_words + 12         @ 58's carried word, then the next ID's (8 bytes on; 60, marker 2, is set below)
    adr.w r3, fs_ids
    movs r6, #1
keep_word:                          @ a word with the magic is carried as it is, else the defaults
    ldrb r1, [r3, r6]
    movs r0, #0x28
    mla r0, r1, r0, r4
    ldr r0, [r0]
    lsrs r1, r0, #27
    cmp r1, #PACK
    it ne
    movne r0, #PACK_WORD
    str r0, [r5], #8
    adds r6, #1
    cmp r6, #IDS
    bne keep_word
    ldr r0, [r4, #60 * 0x28]        @ the old marker 2: its groups, or none
    lsrs r1, r0, #19
    movw r2, #MAGIC2
    cmp r1, r2
    ite eq
    ubfxeq r9, r0, #0, #19
    movne r9, #0
    ldr r8, [r4, #57 * 0x28]        @ the old marker 57
    adr.w r1, fs_tab
    ldrb r7, [r1, #1]
    adds r1, #HEAD
keep_next:                          @ r1 the entry, r7 how many left, r9 the groups
    cbz r7, keep_marker
    ldrb r6, [r1, #14]              @ the ID it was stored at before the packs
    cbz r6, keep_skip
    ldrb r0, [r1, #2]               @ copied only into a word the file had without the magic: one with it was written
    movs r2, #0x28                  @ by a pack build (an install, the knob), so it is the value
    mla r0, r0, r2, r4
    ldr r0, [r0]
    lsrs r0, r0, #27
    cmp r0, #PACK
    beq keep_skip
    lsr.w r0, r8, #20
    movw r2, #MAGIC
    cmp r0, r2
    bne keep_skip                   @ not a file of a framework build
    ldrb r0, [r1, #5]
    tst r0, #0x40
    bne keep_any
    ubfx r0, r0, #1, #5
    lsr.w r0, r8, r0
    lsls r0, r0, #31
    beq keep_skip                   @ that build did not declare the old ID
keep_any:
    movs r0, #0x28
    mla r0, r6, r0, r4
    ldr r0, [r0]                    @ the old value
    ldrh r2, [r1, #8]
    cmp r0, r2
    blt keep_skip
    ldrh r2, [r1, #10]
    cmp r0, r2
    bgt keep_skip
    ldrb r2, [r1, #2]
    subs r2, #57
    adr.w r12, fs_words + 4
    add.w r5, r12, r2, lsl #3       @ the word's carried value
    ldr r12, [r5]
    bl fput
    str r0, [r5]
    ldrb r3, [r1, #15]
    movs r0, #1
    lsls r0, r3
    orr.w r9, r9, r0                @ its group is set up now
keep_skip:
    adds r1, #E_SIZE
    subs r7, #1
    b keep_next
keep_marker:
    adr.w r1, fs_tab
    ldr r0, [r1, #4]                @ the build's groups
    orr.w r0, r0, r9
    movw r2, #MAGIC2
    orr.w r0, r0, r2, lsl #19
    adr.w r1, fs_words + 28
    str r0, [r1]                    @ marker 2's carried value
keep_go:
    pop {r3, r4, r5, r6, r7, r8, r9, lr}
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
    adr.w r12, fs_flag
    ldrb.w r12, [r12]
    cmp.w r12, #0
    beq saved_go
    movs r2, #1                     @ a carried word went in: the dirty bytes, as the stock setter sets them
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
    bxne r12                        @ another module's value text
    push.w {r4, r5, r6, r7, r8, r9, lr}  @ the two instructions the trampoline covers
    vpush {d8}
    ldr pc, =TEXT_REST
text_ours:                          @ the stack: 12 bytes of digits, r4-r6, then r1 (+24), r2 out (+28), r3 size (+32), lr
    push {r4, r5, r6}
    sub sp, #12
    ldr r0, [sp, #24]
    ldr r0, [r0, #4]                @ the value, clamped to min..max
    ldrh r2, [r1, #8]
    cmp r0, r2
    it lt
    movlt r0, r2
    ldrh r2, [r1, #10]
    cmp r0, r2
    it gt
    movgt r0, r2
    ldrb r2, [r1, #5]
    lsls r2, r2, #31
    bne text_number
    mov r4, r0                      @ a choice: past the label and r4 choices
    bl str_of
    mov r12, r0
text_skip:
    ldrb r2, [r12], #1
    cmp r2, #0
    bne text_skip
    subs r4, #1
    bpl text_skip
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

    .ltorg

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
fs_show7:                           @ 0x280c41f0, the menu's show handler end (r1 = 1; r4-r6 the replay pops)
    ldr r4, =MENU                   @ placed as its neighbours are: column 2 (category 2), row 1 (category 4), so
    adr.w r5, fs_w7                 @ wherever the stock grid or a screen design (Look A) has put them
    ldr.w r1, [r4, #PICTURES + 2 * 0x24 + 0xc]
    ldr.w r2, [r4, #PICTURES + 4 * 0x24 + 0x10]
    ldr r0, [r5, #0xc]
    ldr r3, [r5, #0x10]
    cmp r0, r1
    it eq
    cmpeq r3, r2
    beq show_label
    mov r0, r5
    ldr r3, =IMAGE_POS
    blx r3
show_label:
    adds r5, #W7_LABEL
    ldr.w r1, [r4, #LABELS + 2 * 0x30 + 8]
    ldr.w r2, [r4, #LABELS + 4 * 0x30 + 0xc]
    ldr r0, [r5, #8]
    ldr r3, [r5, #0xc]
    cmp r0, r1
    it eq
    cmpeq r3, r2
    beq show_inval
    mov r0, r5
    ldr r3, =LABEL_POS
    blx r3
show_inval:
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
    push {r0, r1, r2, r3, lr}
    mov r3, r5
    bl word_of
    cmp r1, #0
    pop.w {r0, r1, r2, r3, lr}
    bne rep_pack                    @ (a marker: no slot shows a vid of it)
    cmp r3, #UB
    beq rep_ub
    bhi rep_none
    adr.w r12, repaint_cases
    ldr.w pc, [r12, r3, lsl #2]
rep_none:
    ldr pc, =REPAINT_NONE
rep_pack:                           @ a pack word: every slot on the page showing one of its vids, in any category
    push {r6, lr}
    movs r6, #0
rep_pack_slot:
    mov r0, r4
    mov r1, r6
    ldr r3, =SLOT_ID
    blx r3
    mov r3, r0
    bl find
    cbz r1, rep_pack_next
    ldrb r0, [r1, #2]
    cmp r0, r5
    bne rep_pack_next
    ldr r3, =LOCK
    blx r3
    mov r0, r4
    mov r1, r6
    ldr r3, =SLOT_PAINT
    blx r3
    ldr r3, =UNLOCK
    blx r3
rep_pack_next:
    adds r6, #1
    cmp r6, #6
    bne rep_pack_slot
    pop {r6, lr}
    ldr pc, =REPAINT_DONE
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
fs_ids:                             @ marker 57, the first two pack words, marker 2, then the other pack words in the
    .byte 57, 58, 59, 60, 62, 63, 120, 121, 123, 124, 125, 129, 130, 131, 132    @ storage order (settings.WORD_IDS)
    .align 2
fs_words:                           @ the build: by fs_ids, {default, carried over an install (0xffffffff: none)}
    .space 8 * IDS
fs_set:                             @ the build: (pad), "set" and the bin 16 head of the blob (msgpack), right before
    .space 8                        @ the table
fs_tab:                             @ the build appends the table here
