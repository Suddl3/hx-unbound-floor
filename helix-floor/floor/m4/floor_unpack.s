@ floor_unpack.s: a packed block of a picture send, unpacked in SDRAM; and the sum of a piece. Uploaded at run time
@ (auto/floor_unpack.py), nothing installed; run in the editor's task, with no lock held and no call of the firmware. It runs
@ where it is put: at AT, or in the on-chip RAM a build leaves free (fast_room.py), where code runs 3 to 6 times as fast.
@
@ The block lies at STAGE, or for unpack_at where r0 says (one of floor_check.s's stages): {"HXFZ", bytes packed (0 .. ROOM),
@ address, bytes unpacked}, then raw deflate data (RFC 1951).
@ Whatever the block says, it reads only ROOM + 16 bytes from there on (and, for a match, what it has unpacked itself) and
@ writes only from the address on, inside BUF .. BUF_END, and its own tables. r0 on return: 1 all of it unpacked, 0 not
@ (what is there then is not the data: the PC compares the sum of the unpacked bytes before they go to the card).
.syntax unified
.thumb
.text

.equ STAGE, 0x29f12000
.equ STAGE_END, 0x29f1c000
.equ ROOM, STAGE_END - STAGE - 16
.equ BUF, 0x29f20000
.equ BUF_END, 0x29f60000
.equ LENS, 0x29f0ba00               @ the code lengths of a block's codes, 320 bytes
.equ TABLES, 0x4f8                  @ from base on, right after the code: the codes of the length and byte symbols ...
.equ DISTS, TABLES + CODES + 576    @ ... and of the distances: CODES bytes each, then the symbols in the codes' order
.equ CODES, 68                      @ by length 0 .. 16: {u16 the first 15-bit value that is a longer code's, s16 what makes a
                                    @ code the index of its symbol}. 0: the offset of the shortest length's; 16: no such code, symbol 0xffff

@ r0 the next packed byte, r1 their end; r2 the next unpacked byte, r3 their end, r6 their start; r4 the bits read and not
@ used yet (the next one lowest), r5 how many; r8 the stack at the start, + 1 in the last block; r11 base
.macro more                         @ at least 16 bits, or all that are left
    cmp r5, #16
    bhs 9f
    subs r7, r1, r0
    beq 9f
    cmp r7, #1
    beq 8f
    ldrh r7, [r0], #2
    lsls r7, r5
    orrs r4, r7
    adds r5, #16
    b 9f
8:  ldrb r7, [r0], #1
    lsls r7, r5
    orrs r4, r7
    adds r5, #8
9:
.endm
.macro used n                       @ n bits are used (more than there were: the data ended)
    lsrs r4, #\n
    subs r5, #\n
    bmi bad
.endm
.macro decode table                 @ r7 the next symbol of the table's codes (changes r9, r12, lr)
    more
    add lr, r11, #\table
    ldr r12, [lr]
    rbit r7, r4                     @ (a code's first bit is its highest)
    lsrs r7, #17
    add lr, r12
7:  ldrh r12, [lr], #4
    cmp r7, r12
    bhs 7b
    ldrsh r9, [lr, #-2]
    sub lr, r11
    sub lr, #\table + 4
    lsr lr, #2                      @ its length
    rsb r12, lr, #15
    lsrs r7, r12
    add r7, r9
    lsr r4, lr
    subs r5, lr                     @ (below 0: more than there were. No more is read from then on, and it is seen at `symbol`)
    add lr, r11, #\table + CODES
    ldrh r7, [lr, r7, lsl #1]
.endm

base:
.thumb_func
unpack:
    ldr.w r0, stage                 @ (4 bytes: floor_go.s starts at unpack_at)
unpack_at:
    push {r3-r11, lr}
    mov r8, sp
    adr.w r11, base
    mov r7, r0
    ldr r0, [r7], #4
    ldr r1, magic
    cmp r0, r1
    bne bad
    ldm r7!, {r1, r2, r3}
    movw r0, #ROOM
    cmp r1, r0
    bhi bad
    ldr r0, buf
    cmp r2, r0
    blo bad
    ldr r0, buf_end
    subs r0, r2
    blo bad
    cmp r3, r0
    bhi bad
    mov r0, r7
    add r1, r0
    mov r6, r2
    add r3, r2
    movs r4, #0
    movs r5, #0

block:
    bl refill
    and r12, r4, #1
    orr r8, r12
    ubfx r12, r4, #1, #2
    used 3
    cmp r12, #1
    blo stored
    beq fixed
    cmp r12, #2
    bne bad
    b own

byte:
    cmp r2, r3
    bhs bad
    strb r7, [r2], #1
symbol:
    decode TABLES
    bmi bad
    cmp r7, #256
    blo byte
    beq ended
    subw r7, r7, #257
    cmp r7, #28
    bhi bad
    ite eq
    moveq r7, #255                  @ (the one that does not follow the rule: 258)
    movne r12, #2
    beq 1f
    bl value
1:  add r10, r7, #3                 @ the length
    bl distance
    cmp r7, #30
    bhs bad
    movs r12, #1
    bl value
    add r9, r7, #1                  @ the distance
    sub r12, r2, r6
    cmp r9, r12
    bhi bad
    sub r12, r3, r2
    cmp r10, r12
    bhi bad
    sub r12, r2, r9                 @ from there
    cmp r9, #2
    beq pairs
    cmp r9, #4
    blo 4f
3:  subs r10, #4
    blo 1f
    ldr r7, [r12], #4
    str r7, [r2], #4
    b 3b
pairs:                              @ one pixel again and again
    ldrh r7, [r12]
    orr r7, r7, r7, lsl #16
3:  subs r10, #4
    blo 1f
    str r7, [r2], #4
    b 3b
1:  add r10, #4
    sub r12, r2, r9
4:  cmp r10, #0
    beq symbol
    ldrb r7, [r12], #1
    strb r7, [r2], #1
    sub r10, #1
    b 4b

ended:
    lsls r12, r8, #31
    beq block
    cmp r2, r3
    bne bad
    movs r0, #1
    pop {r3-r11, pc}
bad:                                @ (from anywhere)
    bic r8, r8, #1
    mov sp, r8
    movs r0, #0
    pop {r3-r11, pc}

stored:                             @ from the next whole byte on: the count, its complement (not looked at), the bytes
    lsrs r5, #3
    subs r0, r5
    movs r4, #0
    movs r5, #0
    subs r7, r1, r0
    cmp r7, #4
    blo bad
    ldrh r7, [r0], #2
    adds r0, #2
    subs r9, r1, r0
    cmp r7, r9
    bhi bad
    subs r9, r3, r2
    cmp r7, r9
    bhi bad
1:  cmp r7, #0
    beq ended
    ldrb r12, [r0], #1
    strb r12, [r2], #1
    subs r7, #1
    b 1b

fixed:                              @ the lengths of the fixed codes
    ldr r12, lens
    movs r7, #0
1:  movs r9, #8
    cmp r7, #144
    it hs
    movhs r9, #9
    cmp r7, #256
    it hs
    movhs r9, #7
    cmp r7, #280
    it hs
    movhs r9, #8
    cmp r7, #288
    it hs
    movhs r9, #5
    strb r9, [r12, r7]
    adds r7, #1
    cmp r7, #320
    blo 1b
    mov r9, #288
    movs r10, #32
codes:                              @ r9 lengths of length and byte codes at LENS, then r10 of distances
    push {r0-r3}
    ldr r0, lens
    mov r1, r9
    add r2, r11, #TABLES
    bl build
    ldr r0, lens
    add r0, r9
    mov r1, r10
    add r2, r11, #DISTS
    bl build
    pop {r0-r3}
    b symbol

.thumb_func
distance:                           @ r7 the next symbol of the distances' codes
    push {lr}
    decode DISTS
    pop {pc}
.thumb_func
value:                              @ r7 what the symbol r7 stands for, less 3 (r12 = 2: a length) or 1 (r12 = 1: a distance)
    lsr r9, r7, r12
    cmp r9, #2
    it lo
    bxlo lr
    push {lr}
    mov lr, #1
    lsl lr, r12
    sub r12, lr, #1
    and r7, r12
    orr r7, lr
    sub r9, #1                      @ extra bits
    lsl r12, r7, r9
    bl refill
    movs r7, #1
    lsls r7, r9
    subs r7, #1
    ands r7, r4
    orr r7, r12
    lsr r4, r9
    subs r5, r9
    pop {pc}
.thumb_func
refill:
    more
    bx lr

own:                                @ the block's own codes: their lengths come packed, by a code of their own
    bl refill
    push {r1-r3, r6}
    ubfx r10, r4, #5, #5
    add r10, #1
    ubfx r6, r4, #0, #5
    add r6, r10
    addw r6, r6, #257               @ all of them
    ubfx r9, r4, #10, #4
    add r9, #4
    used 14
    ldr r2, lens
    movs r3, #0
    strd r3, r3, [r2]
    strd r3, r3, [r2, #8]
    str r3, [r2, #16]
1:  bl refill
    and r7, r4, #7
    used 3
    adr.w r12, order
    ldrb r12, [r12, r3]
    strb r7, [r2, r12]
    adds r3, #1
    cmp r3, r9
    blo 1b
    push {r0, r1}
    mov r0, r2
    movs r1, #19
    add r2, r11, #DISTS
    bl build
    pop {r0, r1}
    ldr r2, lens
    movs r3, #0
2:  bl distance
    cmp r7, #16
    bhs 3f
    strb r7, [r2, r3]
    adds r3, #1
    b 6f
3:  mov r9, r7
    bl refill
    movs r7, #0
    cmp r9, #17
    blo 4f
    bhi 5f
    mov r12, r7                     @ 17: 3 to 10 times 0
    and r7, r4, #7
    adds r7, #3
    used 3
    b 10f
4:  subs r7, r3, #1                 @ 16: the last one 3 to 6 times more
    bmi bad
    ldrb r12, [r2, r7]
    and r7, r4, #3
    adds r7, #3
    used 2
    b 10f
5:  mov r12, r7                     @ 18: 11 to 138 times 0
    ubfx r7, r4, #0, #7
    adds r7, #11
    used 7
10: add r9, r3, r7
    cmp r9, r6
    bhi bad
11: strb r12, [r2, r3]
    adds r3, #1
    subs r7, #1
    bne 11b
6:  cmp r3, r6
    blo 2b
    sub r9, r6, r10
    pop {r1-r3, r6}
    b codes

.thumb_func
build:                              @ r0 the lengths (0 .. 15), r1 how many, r2 the codes' table (changes r0 to r3)
    push {r4-r7, r9, lr}
    sub sp, #36
    movs r3, #0
    movs r4, #0
1:  str r3, [sp, r4]
    adds r4, #4
    cmp r4, #32
    bne 1b
    movs r4, #0
2:  ldrb r5, [r0, r4]               @ how many of each length
    ldrh r6, [sp, r5, lsl #1]
    adds r6, #1
    strh r6, [sp, r5, lsl #1]
    adds r4, #1
    cmp r4, r1
    blo 2b
    movs r3, #0                     @ the next code
    movs r4, #0                     @ its symbol's index
    movs r5, #1                     @ the length
    str r4, [r2]
3:  lsls r3, #1
    ldrh r6, [sp, r5, lsl #1]
    cbz r6, 4f
    ldr r7, [r2]
    cbnz r7, 4f
    lsls r7, r5, #2
    str r7, [r2]                    @ the shortest
4:  strh r4, [sp, r5, lsl #1]
    subs r7, r4, r3
    add r9, r2, r5, lsl #2
    strh r7, [r9, #2]
    adds r4, r6
    adds r3, r6
    rsb r7, r5, #15
    lsl r7, r3, r7
    cmp r7, #0x8000
    bhi bad                         @ more codes than there can be
    strh r7, [r9]
    adds r5, #1
    cmp r5, #16
    bne 3b
    mvn r7, #0x10000                @ (its symbol: the 0xffff here)
    str r7, [r2, #64]
    ldr r7, [r2]
    cbnz r7, 5f
    movs r7, #64                    @ (no code at all: none is found)
    str r7, [r2]
5:  adds r2, #CODES
    movs r4, #0
6:  ldrb r5, [r0, r4]
    cbz r5, 7f
    ldrh r6, [sp, r5, lsl #1]
    strh r4, [r2, r6, lsl #1]
    adds r6, #1
    strh r6, [sp, r5, lsl #1]
7:  adds r4, #1
    cmp r4, r1
    blo 6b
    add sp, #36
    pop {r4-r7, r9, pc}

.balign 4
stage:      .word STAGE
magic:      .ascii "HXFZ"
buf:        .word BUF
buf_end:    .word BUF_END
lens:       .word LENS
order:      .byte 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0

@ sum: r0 = the sum of the r2 bytes (a multiple of 16) at r1, for floor_check.s's write of a piece: every word times the next
@ of STEP, STEP^2, STEP^3 ..., all of that added up in 64 bits, both halves ^.
.equ STEP, 0x915f77f5
@ (at SUM_AT)
.thumb_func
sum:
    push {r4-r9, lr}
    movs r0, #0
    movs r3, #0
    ldr r9, step
    mov r8, r9
1:  subs r2, #16
    blo 2f
    ldm r1!, {r4-r7}                @ (SDRAM: four words at a time take about half as long as one by one)
.irp word, r4, r5, r6, r7
    umlal r3, r0, \word, r8
    mul r8, r8, r9
.endr
    b 1b
2:  eors r0, r3
    pop {r4-r9, pc}
.balign 4
step:       .word STEP
