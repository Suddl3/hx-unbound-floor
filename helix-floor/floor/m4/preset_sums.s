@ preset_sums.s: what the Floor's stored presets are, by a 64-bit sum of each one's content, uploaded at run time
@ (auto/floor_presets.py). Reads the card, writes only to its own places in SDRAM.
@
@ Called through the poke command, r0 = group: GROUP presets, {length, saves, the sum's low and high word} of each at OUT, then the
@ run's own number (the last word here, host-filled; or READ's error, or TOO_LONG, below 0) at RESULTS + 4 * group.
@ A preset's file: STEP sectors apart from FIRST on, two copies COPY sectors apart. Its first 24 bytes: {length, saves, checksum of
@ those two} of either copy; the one with more saves is the preset. Its bytes begin at 24 in the first copy, at 12 in the second.
@ The sum: of the content's words (zeros after its end) times MUL, MUL^2, MUL^3 ... (32 bits of each), as 64 bits. It needs no
@ table: every access to SDRAM is slow. One other word always gives another sum.
.syntax unified
.thumb
.equ READ, 0x1000504d               @ (buffer, sector, count) -> below 0: an error
.equ RESULTS, 0x29f02700
.equ OUT, 0x29f20000
.equ DATA, 0x29f24000
.equ FIRST, 0x1edc6
.equ GROUP, 16
.equ LONGEST, 0x1f000
.equ TOO_LONG, -100
.equ MUL, 0x915f77f5

.text
start:
    push {r4-r11, lr}
    sub sp, #4
    mov r11, r0
    ldr r4, =OUT
    movs r1, #16 * GROUP
    mla r4, r0, r1, r4              @ r4: where this one's words go
    ldr r5, =FIRST
    add r5, r5, r0, lsl #13         @ r5: its file (GROUP * 0x200 a group)
    movs r6, #GROUP
each:
    ldr r0, =DATA
    mov r1, r5
    movs r2, #1
    ldr r10, =READ
    blx r10
    cmp r0, #0
    blt over
    ldr r0, =DATA
    ldr r7, [r0]                    @ r7: length, r8: saves, r9: where its bytes begin
    ldr r8, [r0, #4]
    mov r9, #24
    mov r1, r5
    ldr r2, [r0, #16]
    cmp r8, r2
    bhs 1f
    ldr r7, [r0, #12]
    mov r8, r2
    mov r9, #12
    add r1, r5, #0x100
1:  strd r7, r8, [r4]
    movs r3, #0
    strd r3, r3, [r4, #8]
    cbz r7, next
    cmp r7, #LONGEST
    bhi long
    add r2, r7, r9
    addw r2, r2, #511
    lsrs r2, r2, #9
    blx r10
    cmp r0, #0
    blt over
    ldr r0, =DATA
    add r0, r0, r9
    mov r1, r7
    bl sum
    strd r0, r1, [r4, #8]
next:
    adds r4, #16
    add r5, r5, #0x200
    subs r6, #1
    bne each
    ldr r0, run
over:
    ldr r1, =RESULTS
    str r0, [r1, r11, lsl #2]
    add sp, #4
    pop {r4-r11, pc}
long:
    mvn r0, #-TOO_LONG - 1
    b over

@ sum(r0 bytes from a word on, r1 how many) -> r0 low, r1 high. Writes 15 zeros after them.
.thumb_func
sum:
    push {r4-r7, r11, lr}
    adds r2, r0, r1
    movs r3, #0
    movs r4, #15
1:  strb r3, [r2], #1
    subs r4, #1
    bne 1b
    adds r1, #15
    lsrs r1, r1, #4
    ldr r2, =MUL
    mov r3, r2
    mov r12, #0
    mov r11, #0
2:  ldmia r0!, {r4-r7}
.irp word, r4, r5, r6, r7
    umlal r12, r11, \word, r2
    muls r2, r3, r2
.endr
    subs r1, #1
    bne 2b
    mov r0, r12
    mov r1, r11
    pop {r4-r7, r11, pc}
.ltorg
.balign 4
run: .word 0
