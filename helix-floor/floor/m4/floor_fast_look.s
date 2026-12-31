@ floor_fast_look.s: copies 0x800 bytes from the address in its last word (host-filled) to STAGE, for floor_check.py's command,
@ which looks at SDRAM only. Uploaded to SDRAM at run time (auto/floor_unpack.py), nothing installed.
.syntax unified
.thumb
.text
.thumb_func
look:
    ldr r1, from
    ldr r2, stage
    mov r3, #0x200
1:  ldr r0, [r1], #4
    str r0, [r2], #4
    subs r3, #1
    bne 1b
    movs r0, #0
    bx lr
.balign 4
stage: .word 0x29f12000
from: .word 0
