@ "Used by NAM Full" on path 2's line, on the home screen of a build with NAM Full and the DSP meter. Once Look A
@ has started nothing is drawn: it paints through here too and has its own (look_panel.c, FULL_NOTE). While the engine lock holds (fullnam_lock.py: a NAM Full on path 1, its engine on
@ path 2's DSP) path 2 is shown empty and cannot be entered; this says why. path_note.py puts the module in the tables' hole,
@ fills in the three words at its end and leads the meter's paint (sh_body, m4/floor_dsp_meter.s) through here; it goes on as before.
@
@ The note stands on the line of path 2's only row, which it breaks (the line is seen on both sides), 12 px over and under it:
@ clear of path 1's second row and its numbers. It is taken away before every paint, if it is still there as it was drawn,
@ and drawn again after it: a finished frame is copied into the other one, so one word serves both. Nothing is drawn on
@ Focus View's scene, nor with path 2 on two rows (it holds something then). One drawn before Look A
@ started is taken away at its first paint. Where Focus View shows the chain (an empty
@ block, the Action menu) its flag reads off during sh_body, so the note is there too.
.syntax unified
.cpu cortex-m4
.thumb
.text
.equ SLOTS2, 0x64 + 0x4c0           @ in the home view: path 2's 16 slot pictures of 0x4c bytes, +0x10 their centre y
.equ ROW, 8 * 0x4c                  @ to the second row's
.equ DRAW_TEXT, 0x2808c761          @ (frame, text, length, x, y, font, colour, anchor, keyed): the stock's
.equ W, 800
.equ WIDE, 168                      @ the text is 155
.equ HIGH, 24                       @ the font's glyphs are 23 high
.equ LEFT, 400 - WIDE / 2           @ the row's middle
.equ FONT, 0                        @ the stock's small one
.equ VIOLET, 0x7f66ff               @ NAM's
.equ CENTRE, 4
.equ PAINT_HOOK, 0x2808e570         @ where the stock picture paint's hook goes: the title row (0x28030000..), or Look A
.equ TITLE_ROW, 0x28                @ (local SRAM) once it has started

pn_paint:                           @ r0 the frame, r1 the home view, as the stock's paint -> its result
    push {r4-r8, lr}
    mov r4, r0
    mov r5, r1
    bl pn_undo
    mov r0, r4
    mov r1, r5
    bl pn_go
    mov r8, r0
    ldr r0, =PAINT_HOOK
    ldrb r0, [r0, #3]
    cmp r0, #TITLE_ROW
    bne pn_out
    ldr r0, pn_focus                @ Focus View's flag
    ldrb r0, [r0]
    cbnz r0, pn_out
    ldr r3, pn_locked               @ -> path 1's NAM Full while locked, else 0
    blx r3
    cbz r0, pn_out
    addw r0, r5, #(SLOTS2 + 0x10)
    ldr r6, [r0]                    @ the row's line
    ldr r1, [r0, #ROW]
    subs r1, r1, r6
    cmp r1, #40                     @ the second row is 72 px on, or half of that if there is none
    bge pn_out
    sub.w r0, r6, #200              @ (laid out)
    cmp r0, #120
    bhs pn_out
    adr r7, pn_drawn
    str r6, [r7]
    bl pn_box
    movs r2, #HIGH
pn_row:
    movs r3, #WIDE
    movs r1, #0
pn_px:
    strh r1, [r0], #2
    subs r3, #1
    bne pn_px
    add.w r0, r0, #((W - WIDE) * 2)
    subs r2, #1
    bne pn_row
    sub sp, #24
    str r6, [sp]
    movs r0, #FONT
    str r0, [sp, #4]
    ldr r0, =VIOLET
    str r0, [sp, #8]
    movs r0, #CENTRE
    str r0, [sp, #12]
    movs r0, #0
    str r0, [sp, #16]
    mov r0, r4
    adr r1, pn_text
    movs r2, #16
    mov.w r3, #400
    ldr r7, =DRAW_TEXT
    blx r7
    add sp, #24
pn_out:
    mov r0, r8
    pop {r4-r8, pc}

pn_go:                              @ sh_body's first instruction, which the branch to here replaced, and on
    push.w {r4-r11, lr}
    ldr.w pc, pn_next

pn_box:                             @ r4 the frame, r6 the row -> r0 the note's first pixel (r1 used)
    sub.w r0, r6, #(HIGH / 2)
    mov.w r1, #(W * 2)
    mla r0, r0, r1, r4
    add.w r0, r0, #(LEFT * 2)
    bx lr

pn_undo:                            @ the line back in the place of the note, if the note is there: black at the line's both ends
    push {r6, lr}                   @ inside it, and the same colour outside
    adr r0, pn_drawn
    ldr r6, [r0]
    cbz r6, pu_out
    movs r1, #0
    str r1, [r0]
    bl pn_box
    movw r2, #(HIGH / 2 * W * 2)    @ the line's row
    add r2, r0
    ldrh r1, [r2]
    ldrh.w r3, [r2, #((WIDE - 1) * 2)]
    orrs r1, r3
    bne pu_out
    ldrh r1, [r2, #-2]
    ldrh.w r3, [r2, #(WIDE * 2)]
    cmp r1, r3
    bne pu_out
    cbz r1, pu_out
    movs r2, #HIGH
pu_row:
    ldrh r1, [r0, #-2]              @ a row's colour is what is at both its sides, or black
    ldrh.w r3, [r0, #(WIDE * 2)]
    cmp r1, r3
    it ne
    movne r1, #0
    movs r3, #WIDE
pu_px:
    strh r1, [r0], #2
    subs r3, #1
    bne pu_px
    add.w r0, r0, #((W - WIDE) * 2)
    subs r2, #1
    bne pu_row
pu_out:
    pop {r6, pc}

.balign 4
pn_text:
    .asciz "Used by NAM Full"
.balign 4
.ltorg
pn_drawn:
    .word 0                         @ the row of the note in the frame, 0 none
pn_next:                            @ filled in by path_note.py, the module's last three words
    .word 0                         @ the meter's paint, past sh_body's first instruction
pn_locked:
    .word 0                         @ the lock's LOCKED
pn_focus:
    .word 0                         @ the meter's Focus View byte
