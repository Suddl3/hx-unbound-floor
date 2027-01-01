@ floor_go.s: the way into the code in the on-chip RAM (floor_unpack.s, as auto/floor_unpack.py puts it there).
@ It lies in SDRAM right after the same bytes. Before every run it compares the two, word by word: only code that is as
@ sent is run. Where they differ it runs nothing and gives 0: a block is not unpacked, and the PC's sum of a piece does not fit.
.syntax unified
.thumb
.text
.equ IMAGE, 0x29f0b000              @ floor_unpack.AT
.equ WORDS, 0x13e                    @ floor_unpack.CODE; its tables after it change with every block
.equ SUM, 0x4b8                     @ floor_unpack.SUM_AT

.thumb_func
go_unpack:                          @ (r0: unpack_at's)
    movs r3, #4
    b go
.balign 4
.thumb_func
go_sum:                             @ (r1, r2: sum's)
    mov r3, #SUM
go:
    push {r4-r8, lr}
    ldr r4, fast
    ldr r5, image
    adds r3, r4
    orr r12, r3, #1
    mov r6, #WORDS
1:  ldr r7, [r4], #4
    ldr r8, [r5], #4
    cmp r7, r8
    bne 2f
    subs r6, #1
    bne 1b
    pop {r4-r8, lr}
    bx r12
2:  movs r0, #0
    pop {r4-r8, pc}
.balign 4
image: .word IMAGE
fast: .word 0                       @ the place in on-chip RAM (host-filled)
