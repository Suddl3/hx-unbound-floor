@ list_again.s: the NAM list (amp_list.s) written again while the Floor runs, uploaded at run time (auto/floor_list.py),
@ nothing installed. It puts back what the list's module and the folder had before the module's first tick (al_init's
@ words, the build's folder); the module's own next tick then reads the kinds from the card and writes the list, as after
@ a start. This writes those words only, and none of them unless every check holds:
@   the list written (al_state 1), the home view shown, the model list hidden, the wheel not in the middle of a step
@   (D_HERE), no model waiting for a press or the delay (Browsing's marks: a pick waits as its place in the list), and
@   the folder's words the whole list's (or, with no capture then, the build's).
@ Interrupts are masked meanwhile (about a microsecond): nothing finds half of it. Until the tick (about 10 ms) the folder
@ shows the block types alone, as between a start and the list's first writing.
@ The PC calls it only after the module's code compared equal to this repo's (its data's words are where amp_list.D says).
@ () the result word: 1 done; 2 the list is not written yet (its kinds will be read); -1 not a list this knows; -2 not now.
.syntax unified
.thumb
.text

.equ HOME_VIEW, 0x2818C21C          @ amp_list.s has these six
.equ MODELS_NODE, 0x28175358
.equ FOLDER_PTR, 0x281342E8
.equ CNT_OFF, 0x130
.equ D_ITEMS, 0
.equ D_ANCHOR, 4
.equ D_NTYPES, 8
.equ D_STATE, 40
.equ D_COUNT, 44
.equ D_KSTATE, 92
.equ D_KBUSY, 96
.equ D_HERE, 248
.equ D_PLACED, 252
.equ MARKS, 0x28050010              @ browse.h struct br_marks: the magic, then +5 model_faded, +6 wheel_faded
.equ BR_MAGIC, 0x31575242

la_run:
    push {r4-r7, lr}
    ldr r4, la_data
    mrs r5, primask
    cpsid i
    movs r6, #0
    ldr r0, [r4, #D_STATE]
    cbz r0, la_first
    cmp r0, #1
    bne la_unknown
    ldr r0, =HOME_VIEW
    ldr r0, [r0]
    cmp r0, #1
    bne la_not_now
    ldr r0, =MODELS_NODE
    ldr r0, [r0]
    lsls r0, r0, #31
    bne la_not_now
    ldr r0, [r4, #D_HERE]
    cbnz r0, la_not_now
    ldr r0, =MARKS
    ldr r1, [r0]
    ldr r2, =BR_MAGIC
    cmp r1, r2
    bne 1f                          @ no Browsing in this build
    ldrb r1, [r0, #5]               @ model_faded, wheel_faded
    ldrb r2, [r0, #6]
    orrs r1, r1, r2
    bne la_not_now
1:  ldr r7, =FOLDER_PTR
    ldr r0, [r7]
    ldr r1, [r7, #CNT_OFF]
    ldr r2, [r4, #D_ANCHOR]
    ldr r3, [r4, #D_NTYPES]
    cmp r0, r2
    bne 2f
    cmp r1, r3
    beq 3f                          @ no capture when it was written
    b la_unknown
2:  ldr r12, [r4, #D_ITEMS]
    cmp r0, r12
    bne la_unknown
    ldr r12, [r4, #D_COUNT]
    cmp r1, r12
    bne la_unknown
3:  str r3, [r7, #CNT_OFF]          @ the count first: every reader of the old pointer finds whole items
    dmb sy
    str r2, [r7]
    str r6, [r4, #D_COUNT]
    str r6, [r4, #D_PLACED]
    str r6, [r4, #D_KSTATE]
    str r6, [r4, #D_KBUSY]
    dmb sy
    str r6, [r4, #D_STATE]
    movs r0, #1
    b la_out
la_first:
    str r6, [r4, #D_KSTATE]
    str r6, [r4, #D_KBUSY]
    movs r0, #2
    b la_out
la_unknown:
    mvn r0, #0
    b la_out
la_not_now:
    mvn r0, #1
la_out:
    ldr r1, la_result
    str r0, [r1]
    msr primask, r5
    pop {r4-r7, pc}
    .align 2
    .pool
    .align 2
la_data:    .word 0                 @ the PC's: al_data's address on this Floor
la_result:  .word 0                 @ the PC's: where the result goes
