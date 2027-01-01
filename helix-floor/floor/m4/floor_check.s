@ floor_check.s: the PC asks for the CRC-32 of a range of SDRAM instead of reading the range back, uploaded at run time
@ (auto/floor_check.py), nothing installed. It writes to RAM only its own data (fc_run, fc_arm) or what the firmware's
@ sector read brings (fc_read), and to the card only for the request "HXFW": a piece of a picture send.
@
@ It answers editor command 0x1d, free in stock, through the command table (0x281c927c, 20 B a command: the dispatcher
@ 0x280ee2a8 calls the word at +4 (stream, context), then the one at +8; a zero at +4 is the stock error reply -45, and
@ so is this command after a restart). fc_arm fills the entry, and only when the stock code this uses is as expected
@ and the entry is free or already ours; the PC calls it once a window has shown the whole module as sent.
@
@ Request: a 32-byte string param (msgpack str or bin, 8 or 16), eight little-endian words:
@   "HXFC", nonce, address, length (0 .. 0x8000), the CRC-32 so far (0 to begin), the CRC-32 of this module, 0,
@   the CRC-32 of the seven words before
@ Reply: bin8, 216 bytes: "HXFC", nonce, the CRC-32 (zlib's, chained), the module's own CRC-32 as it is now, the 196
@   bytes at 0x29f02000 (floor_emmc.py's two stubs and result words), the CRC-32 of all that.
@ "HXFW" in the place of "HXFC", with a sector and a count (of 512 bytes) for the address and the length, the sum of the
@   piece (floor_unpack.s `sum`), and that of the unpacker with the way into it (floor_unpack.py) for the 0: the piece at BUF is written to the
@   card when both are right. In the reply's place for a CRC: 1 written; 2 the piece is not as sent, 3 the
@   unpacker is not (nothing is written); below 0 the firmware's write failed. The place on the card must be above every
@   partition and the captures (CARD_LO), the piece no longer than the buffer.
@ "HXFU" with one of the three stages for the address and the CRC-32 of the way into the unpacker (which looks at the rest,
@   floor_go.s) for the length: the packed block there is unpacked. 1 it is; 2 it is not a right one; 3 as above.
@ "HXFR" with a sector, a count and a place in BUF (in sectors): what a piece has in common with an earlier one comes from the
@   card, or for a sector below 512 from that place in BUF, before this one. 1 it did; below 0 the firmware's read failed.
@ Those two write to RAM only, inside BUF, and do not look at the CRC-32s "HXFW" looks at (the reply has 0 for the module's): "HXFW" does, and
@   writes nothing to the card unless the whole piece is right.
@ The three may come over the editor's second port while blocks arrive over the first, one at a time: a request's copy
@   and the reply have one place each.
@ Refused with a stock error reply: -201 not such a request, -202 the module is not the one the PC sent, -203 a range
@   outside SDRAM or longer than 0x8000.
@
@ It runs in the editor's task, with no lock held and no RTOS call; the longest range keeps that task about as long as
@ a few card sectors do, and the next request lets the others run.
.syntax unified
.thumb
.text

.equ LEN_MAX, 0x8000
.equ SDRAM, 0x28000000
.equ SDRAM_END, 0x2a000000
.equ SLOTS, 0x29f02000
.equ SLOT_WORDS, 49
.equ OUT_BYTES, 16 + 4 * SLOT_WORDS + 4
.equ STOCK_N, 4                    @ the entries of `stock`
.equ TABLE_AT, 0x400                @ in the module: the CRC table (256 words, host-filled) ends it at 0x800
.equ MODULE, 0x800                  @ the bytes the module's own CRC is of; the data after it is not
.equ UNPACKER, 0x29f0b000           @ floor_unpack.AT; it and floor_go.s after it
.equ UNPACKER_BYTES, 0x4f8           @ floor_unpack.CODE
.equ GO_UNPACK, UNPACKER + 0x800
.equ GO_BYTES, 0x40
.equ GO_SUM, UNPACKER + 0x804
.equ CARD_LO, 0x400000              @ floor_emmc.WRITE_LO
.equ CARD_HI, 0x760000
.equ COUNT_MAX, 512                 @ floor_emmc.MAX
.equ REQ, MODULE + 0x20             @ the request's copy
.equ OUT, MODULE + 0x44             @ the reply (its two msgpack bytes in front)

base:
.thumb_func
fc_run:                             @ r0 the editor's stream, r1 {buffer, length, offset of the params, u16 seq}
    push {r4-r8, lr}
    sub sp, #8
    mov r6, r0
    mov r7, r1
    str r1, [sp, #4]
    adr.w r8, base
    ldr r0, [r1]
    ldr r2, [r1, #4]
    ldr r3, [r1, #8]
    cmp r3, r2
    bhs bad
    subs r2, r2, r3                 @ the bytes from the param on
    add r0, r3
    ldrb r3, [r0], #1
    cmp r3, #0xda                   @ str16, bin16: two bytes of length; str8, bin8: one
    it ne
    cmpne r3, #0xc5
    bne 1f
    cmp r2, #35
    blo bad
    ldrb r3, [r0], #1
    cmp r3, #0
    bne bad
    b 2f
1:  cmp r3, #0xd9
    it ne
    cmpne r3, #0xc4
    bne bad
    cmp r2, #34
    blo bad
2:  ldrb r3, [r0], #1
    cmp r3, #32
    bne bad
    add r4, r8, #REQ
    movs r2, #0
1:  ldrb r3, [r0, r2]               @ (the request lies unaligned)
    strb r3, [r4, r2]
    adds r2, #1
    cmp r2, #32
    blo 1b
    mov r0, r4
    movs r1, #28
    movs r2, #0
    bl crc
    ldr r1, [r4, #28]
    cmp r0, r1
    bne bad
    ldr r0, [r4]
    ldr r1, magic
    cmp r0, r1
    it ne
    ldrne r1, magic_w
    cmp r0, r1
    beq 1f
    movs r5, #0
    ldr r1, magic_u
    cmp r0, r1
    beq unpack
    ldr r1, magic_r
    cmp r0, r1
    beq copy
    b bad
1:  mov r0, r8                      @ the module as it is now
    mov r1, #MODULE
    movs r2, #0
    bl crc
    ldr r1, [r4, #20]
    cmp r0, r1
    bne other
    mov r5, r0
    ldr r0, [r4]
    ldr r1, magic
    cmp r0, r1
    bne piece
    ldrd r0, r1, [r4, #8]
    cmp r0, #SDRAM
    blo range
    cmp r0, #SDRAM_END
    bhi range
    cmp r1, #LEN_MAX
    bhi range
    add r2, r0, r1
    cmp r2, #SDRAM_END
    bhi range
    ldr r2, [r4, #16]
    bl crc
    mov r2, r0
answer:                             @ the reply, r2 its result
    addw r3, r8, #OUT
    ldr r0, [r4]
    ldr r1, [r4, #4]
    stm r3!, {r0, r1, r2, r5}
    ldr r1, slots
    movs r2, #SLOT_WORDS
2:  ldr r0, [r1], #4
    str r0, [r3], #4
    subs r2, #1
    bne 2b
    mov r4, r3
    addw r0, r8, #OUT
    movs r1, #OUT_BYTES - 4
    bl crc                          @ (r2 is 0)
    str r0, [r4]
    addw r3, r8, #OUT - 2
    movw r0, #0xc4 | OUT_BYTES << 8
    strh r0, [r3]
    movs r0, #OUT_BYTES + 2
    str r0, [sp]                    @ 0x280ed960(stream, seq, 0, result, length)
    movs r2, #0
    ldrh r1, [r7, #0xc]
    mov r0, r6
    ldr r12, reply
    blx r12
    movs r0, #0
    b out
bad:
    mvn r0, #200
    b out
other:
    mvn r0, #201
    b out
range:
    mvn r0, #202
out:
    add sp, #8
    pop {r4-r8, pc}

unpack:                             @ "HXFU"
    ldr r0, [r4, #8]
    adr r1, stages
    movs r2, #3
1:  ldr r3, [r1], #4
    cmp r0, r3
    beq 2f
    subs r2, #1
    bne 1b
    b range
2:  ldr r0, go_at
    movs r1, #GO_BYTES
    movs r2, #0
    bl crc
    ldr r1, [r4, #12]
    movs r2, #3
    cmp r0, r1
    bne answer
    ldr r0, [r4, #8]
    ldr r3, go_unpack
    blx r3
    movs r2, #2
    cmp r0, #1
    it eq
    moveq r2, #1
    b answer

copy:                               @ "HXFR"
    ldrd r1, r2, [r4, #8]
    ldr r0, [r4, #16]
    subs r3, r2, #1
    cmp r3, #COUNT_MAX              @ (0 is none either)
    bhs range
    cmp r0, #COUNT_MAX
    bhs range
    add r3, r0, r2
    cmp r3, #COUNT_MAX
    bhi range
    ldr r3, buf
    cmp r1, #COUNT_MAX
    blo 2f
    cmp r1, #CARD_LO
    blo range
    cmp r1, #CARD_HI
    bhs range
    add r12, r1, r2
    cmp r12, #CARD_HI
    bhi range
    add r0, r3, r0, lsl #9
    ldr r3, read
    blx r3
done:                               @ (r0 what the firmware's transfer gave)
    movs r2, #1
    cmp r0, #0
    it lt
    movlt r2, r0
    b answer
2:  add r12, r1, r2                 @ from BUF: all of it before the place
    cmp r12, r0
    bhi range
    add r0, r3, r0, lsl #9
    add r1, r3, r1, lsl #9
    lsls r2, #5
3:  ldm r1!, {r3, r5, r7, r12}
    stm r0!, {r3, r5, r7, r12}
    subs r2, #1
    bne 3b
    movs r5, #0
    ldr r7, [sp, #4]
    b done

piece:                              @ "HXFW"
    ldr r0, unpacker
    movw r1, #UNPACKER_BYTES
    movs r2, #0
    bl crc
    mov r2, r0
    ldr r0, go_at
    movs r1, #GO_BYTES
    bl crc
    ldr r1, [r4, #24]
    movs r2, #3
    cmp r0, r1
    bne answer
    ldrd r1, r2, [r4, #8]
    cmp r1, #CARD_LO
    blo range
    cmp r1, #CARD_HI                @ (so that the sum below does not go round)
    bhs range
    subs r3, r2, #1
    cmp r3, #COUNT_MAX              @ (0 is none either)
    bhs range
    add r3, r1, r2
    cmp r3, #CARD_HI
    bhi range
    ldr r1, buf
    ldr r2, [r4, #12]
    lsls r2, #9
    ldr r3, go_sum
    blx r3
    ldr r1, [r4, #16]
    movs r2, #2
    cmp r0, r1
    bne answer
    ldr r0, buf
    ldrd r1, r2, [r4, #8]
    ldr r3, card_write
    blx r3
    b done

@ crc(r0 bytes, r1 how many, r2 the CRC so far) -> r0. Bytes to a word boundary, then words (one load of the data and
@ four of the table each), then the bytes left. Keeps r4 and up.
.thumb_func
crc:
    push {r4, lr}
    adr.w r4, base + TABLE_AT
    mvns r2, r2
1:  cbz r1, 4f
    tst r0, #3
    beq 2f
    bl one
    b 1b
2:  subs r1, #4
    blo 3f
    ldr r3, [r0], #4
    eors r2, r3
.rept 4
    uxtb r3, r2
    ldr r3, [r4, r3, lsl #2]
    eor r2, r3, r2, lsr #8
.endr
    b 2b
3:  adds r1, #4
    beq 4f
    bl one
    subs r1, #4                     @ (below 4 left: comes back here until none is)
    b 3b
4:  mvns r0, r2
    pop {r4, pc}
one:                                @ one byte
    ldrb r3, [r0], #1
    eors r3, r2
    uxtb r3, r3
    ldr r3, [r4, r3, lsl #2]
    eor r2, r3, r2, lsr #8
    subs r1, #1
    bx lr

@ fc_arm(): the verdict in its data's first word: 1 the command answers, -1 stock code is not as expected, -2 the
@ command is another's. The entry as it was goes after it.
.balign 4
.global fc_arm
.thumb_func
fc_arm:
    push {r4-r7, lr}
    sub sp, #4
    adr.w r7, base
    add r4, r7, #(stock - base)
    movs r5, #STOCK_N
1:  ldrd r0, r1, [r4], #8
    ldr r6, [r4], #4
    movs r2, #0
    bl crc
    cmp r0, r6
    bne no_stock
    subs r5, #1
    bne 1b
    ldr r4, entry
    ldm r4, {r0-r3}
    add r5, r7, #MODULE + 4
    stm r5, {r0-r3}
    ldr r5, no_params
    orr r6, r7, #1
    cbnz r3, in_use
    orrs r3, r1, r2
    beq 2f                          @ free
    cmp r1, r5
    bne in_use
    cmp r2, r6
    bne in_use
2:  movs r0, #0x1d
    strb r0, [r4]
    str r6, [r4, #8]
    str r5, [r4, #4]                @ (last: this is what makes the dispatcher take the command)
    movs r0, #1
    b verdict
no_stock:
    mvn r0, #0
    b verdict
in_use:
    mvn r0, #1
verdict:
    str r0, [r7, #MODULE]
    add sp, #4
    pop {r4-r7, pc}

@ fc_read(r0 = group): sectors from the card, 32 entries {buffer, sector, count} of the list at LIST from entry
@ 32 * group on, or up to one with count 0. The word RESULT (0 before the first group) counts the groups read; the
@ card's error stays in it, and nothing is read after that. The PC has the list and that word checked by fc_run.
.global fc_read
.thumb_func
fc_read:
    push {r4-r6, lr}
    ldr r6, result
    ldr r1, [r6]
    cmp r1, #0
    blt 3f
    add r0, r0, r0, lsl #1
    ldr r4, list
    add r4, r4, r0, lsl #7
    movs r5, #32
1:  ldm r4!, {r0-r2}
    cbz r2, 2f
    ldr r3, read
    blx r3
    cmp r0, #0
    blt 4f
    subs r5, #1
    bne 1b
2:  ldr r0, [r6]
    adds r0, #1
4:  str r0, [r6]
3:  pop {r4-r6, pc}

.balign 4
result:     .word SLOTS + 0x40
list:       .word 0x29f20000
read:       .word 0x1000504d
magic:      .ascii "HXFC"
magic_w:    .ascii "HXFW"
magic_u:    .ascii "HXFU"
magic_r:    .ascii "HXFR"
stages:     .word 0x29f12000, 0x29fa8000, 0x29fb2000
go_at:      .word GO_UNPACK
go_unpack:  .word GO_UNPACK | 1
unpacker:   .word UNPACKER
buf:        .word 0x29f20000
go_sum:     .word GO_SUM | 1
card_write: .word 0x10005195
slots:      .word SLOTS
reply:      .word 0x280ed961
no_params:  .word 0x280f77fd        @ the check of commands without parameters (movs r0, #0; bx lr)
entry:      .word 0x281c927c + 20 * 0x1d
stock:                              @ {address, bytes, CRC-32 (host-filled)} of the stock code used
    .word 0x280ed964, 0x15c, 0      @ the reply (without its first instruction, which the bridge port replaces)
    .word 0x280ee2a8, 0x2e4, 0      @ the dispatcher
    .word 0x280f77fc, 4, 0          @ the check of commands without parameters
    .word 0x1000504c, 0x30, 0       @ the sector read's beginning
