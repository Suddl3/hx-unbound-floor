@ addr_probe.s: where the screen mirror keeps the live poke's pointer (fm_ptr), found on the unit with no developer file
@ (auto/floor_addresses.py). Uploaded at run time and called once by the poke; nothing is installed or changed.
@
@ The poke calls code at its pointer (m4/floor_mirror.s fp_call: blx to pointer | 1), so while this runs the pointer word
@ holds this code's own address, and lr returns into the mirror's fm_peekset. The code copies the local SRAM around lr
@ (SPAN bytes each way, clamped to the bank lr is in: 0x10000000..0x10020000 or 0x10080000..0x10092000, so nothing
@ outside RAM is read) to the address in out_at: {lr, lo, hi}, then the words lo..hi. The host reads that back with one
@ peek window and looks for the one word that equals this code's address: that word is fm_ptr. It works on every build
@ with the poke, whatever the mirror module's version or place.
.syntax unified
.thumb
.text
.global probe

.equ SPAN, 2048

.thumb_func
probe:
    push {r4, lr}
    mov r1, lr
    bic r1, r1, #3                  @ lr, word aligned
    ldr r3, =0x10020000
    cmp r1, r3
    bhs p_bank2
    ldr r4, =0x10000000             @ r4 the bank's start, r3 its end
    b p_clamp
p_bank2:
    ldr r4, =0x10080000
    ldr r3, =0x10092000
p_clamp:
    sub.w r0, r1, #SPAN
    cmp r0, r4
    it hs
    movhs r4, r0                    @ lo = max(lr - SPAN, the bank's start)
    add.w r0, r1, #SPAN
    cmp r0, r3
    it lo
    movlo r3, r0                    @ hi = min(lr + SPAN, the bank's end)
    ldr r2, out_at
    mov r0, lr
    str r0, [r2]
    str r4, [r2, #4]
    str r3, [r2, #8]
    adds r2, #12
p_copy:
    cmp r4, r3
    bhs p_done
    ldr r0, [r4], #4
    str r0, [r2], #4
    b p_copy
p_done:
    pop {r4, pc}

.balign 4
out_at:                             @ where the copy goes (the host writes it)
    .word 0
.ltorg
