@ live_bulk.s: a bulk write for the live poke, uploaded at run time (auto/floor_poke.py bulk), nothing installed.
@ It replaces command 0x50's params check (NO_PARAMS) in the editor's command table (0x281c927c + 20 x 0x50 + 8):
@ the check gets the raw request, r1 = {buffer, end, offset of the params}. A byte string param (bin8/16, str8/16)
@ is copied to the poke pointer (the mirror's fm_ptr, whose address set_check finds), which steps on.
@ In a request with seq 1 the string starts with a head of two words: the address the rest goes to (the pointer is set to it),
@ and the code to call once it is copied (0: none), in the same task as a request's own handler.
@ Any other param (nil) does nothing; the check returns 0 like NO_PARAMS, and the command runs as before.
@ set_check / unset_check write the table's check pointer in one store (byte pokes would leave it half written).
.syntax unified
.thumb
.text
.equ INPUT, 104                   @ (m4/floor_mirror.json: fm_input, fm_peekset, fm_cmd, fm_ptr)
.equ PEEKSET, 306
.equ CMD, 382
.equ PTR, 996
.global bulk, set_check, unset_check

.thumb_func
bulk:                               @ r0 ?, r1 the parse context
b_start:
    push {r4, lr}
    ldr r2, [r1]
    ldr r3, [r1, #8]
    ldrh r4, [r1, #12]              @ the seq
    add r2, r3
    ldrb r3, [r2], #1               @ the param's msgpack type
    cmp r3, #0xc4
    beq b_len8
    cmp r3, #0xd9
    beq b_len8
    cmp r3, #0xc5
    beq b_len16
    cmp r3, #0xda
    bne b_done
b_len16:
    ldrb r3, [r2], #1
    ldrb r0, [r2], #1
    orr r3, r0, r3, lsl #8          @ big-endian length
    b b_copy
b_len8:
    ldrb r3, [r2], #1
b_copy:
    ldr r0, bulk_ptr
    ldr r1, [r0]
    cmp r4, #1
    mov r4, #0
    bne b_loop
    subs r3, #8
    bmi b_done
    adr r1, head                    @ (byte by byte: the string lies unaligned)
1:  ldrb r12, [r2], #1
    strb r12, [r1, r4]
    adds r4, #1
    cmp r4, #8
    bne 1b
    ldrd r1, r4, [r1]
b_loop:                             @ (words first: a byte takes as long as a word)
    subs r3, #8
    blo 2f
    ldr r12, [r2], #4
    str r12, [r1], #4
    ldr r12, [r2], #4
    str r12, [r1], #4
    b b_loop
2:  adds r3, #8
b_last:
    subs r3, #1
    bmi b_end
    ldrb r12, [r2], #1
    strb r12, [r1], #1
    b b_last
b_end:
    str r1, [r0]
    cbz r4, b_done
    blx r4
b_done:
    movs r0, #0
    pop {r4, pc}

.thumb_func
set_check:                          @ finds the poke pointer from the command table: the mirror's handlers of 0x50, 0x51, 0x52
    ldr r0, entry                   @ lie as far from each other as in m4/floor_mirror.json, and the pointer from them.
    ldr r1, [r0, #4]                @ Another firmware: nothing is set, and a bulk write does nothing
    ldr r2, [r0, #24]
    subs r2, r1, r2
    cmp r2, #PEEKSET - INPUT
    bne 1f
    ldr r2, [r0, #44]
    subs r2, r2, r1
    cmp r2, #CMD - PEEKSET
    bne 1f
    addw r1, r1, #PTR - PEEKSET - 1
    adr r2, bulk_ptr
    str r1, [r2]
    adr r1, b_start
    orr r1, #1
    str r1, [r0, #8]
1:  bx lr

.thumb_func
unset_check:
    ldr r0, check_slot
    ldr r1, no_params
    str r1, [r0]
    bx lr

.balign 4
head:
    .word 0, 0                      @ (a seq 1 string's)
bulk_ptr:
    .word 0                         @ the mirror's fm_ptr (set_check fills it)
entry:
    .word 0x281c98bc                @ command 0x50's place in the table: {command, handler, check, 0, 0}
check_slot:
    .word 0x281c98c4                @ command 0x50's check pointer
no_params:
    .word 0x280f77fd
