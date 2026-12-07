@ bridge_port.s: a second editor port, 0x03F1, for HX Edit Unbound's link bridge (env NAM_BRIDGE_PORT=1, bridge_port.py,
@ helix-floor/docs/BRIDGE_PORT.md). Off by default.
@
@ Stock serves the editor on one stream port, 0x03ED, and a stream port takes one stream: a second host's SYN is ignored
@ while HX Edit holds it (measured on a Floor 2026-12-06). The editor server is instance-based (appEditServer.c builds
@ one object at 0x281bb7d0 and hands it to the generic bandstation server task), so this module builds a second object
@ the same way, bound to 0xF1 instead of 0xED, with its own task. Commands from either port go through the same
@ command handler and its one request queue, and each reply goes back to the port it came from.
@
@ bp_init replaces the boot's call of the editor server's init (bl 0x280e9080 at 0x28115982): it runs stock's init
@ first and returns its result unchanged, then adds the second server. It adds nothing (and says why in BP_STATE)
@ if stock's init failed, or if fewer than MIN_FREE of the RTOS's 40 task slots are free (a full table hangs the
@ unit: cpsid i; bkpt in the task creator 0x10088cb4).
@
@ The bridge's server differs from the editor's in three ways:
@  - its own copy of the service table, where the two services the editor port's entries allow (0 and 6, mask 0xed)
@    get their own receive buffers: stock's table holds one static buffer per service, which the editor's session
@    task fills, and two sessions must not share one;
@  - server +0x1e8 = MASK: the session rejects a service whose table mask shares a bit with it (stock leaves the word
@    0, so the editor port takes any service). 0x12 refuses masks 0xef (services 1, 2, 3, 5: the librarian's)
@    and 0xf0 (service 4, notifications), and lets 0xed (services 0 and 6, the editor's) through;
@  - it is not counted in the editor's "started" flag (0x281b9fcc).
@
@ Everything lives in the unused copy of the DSP program at the start of segment 2 (FINDINGS.md, "Where the relocated
@ tables go"; NAM_TABLES_SDRAM keeps to 0x28001000..0x2800ea68), loaded with the image: the code and its literal pool
@ at BASE, then the data, which the build leaves as zeros.
.syntax unified
.thumb

.equ BASE, 0x28078000
.equ BP_TABLE, BASE + 0x400         @ the service table copy: 7 entries of 20 bytes {handler, open, buffer, size, mask}
.equ BP_BUF0, BASE + 0x490          @ service 0's buffer (8 bytes in stock's table)
.equ BP_STATE, BASE + 0x498         @ 0 not run; 1 up; 2 stock's init failed; 3 too few task slots; 0x81..0x84 a step
                                    @ failed (ctor, bind, listen, task), with its result at BP_STATE + 4;
                                    @ BP_STATE + 8: the free task slots bp_init saw (before taking one)
.equ BP_OBJ, BASE + 0x500           @ the server object (0x50c bytes, as stock's 0x281bb7d0)
.equ BP_BUF6, BASE + 0xa10          @ service 6's buffer (0x200 bytes)
.equ BP_STACK, BASE + 0xc10         @ the task's stack (0x1800 bytes, as the editor's), to BASE + 0x2410
.equ OBJ_SIZE, 0x50c
.equ SVC_BYTES, 140
.equ STACK_SIZE, 0x1800
.equ PORT, 0xf1                     @ 0x0300 | PORT = 0x03F1 (stock binds 0xed, 0xef and 0xf0)
.equ MASK, 0x12
.equ MIN_FREE, 2                    @ ours and one spare
.equ TASKS, 0x10086280              @ the RTOS task table: 40 slots of 0x30 bytes, used when bit 0 of +0x14 is set
.equ TASK_SLOTS, 40

.equ EDIT_INIT, 0x280e9081          @ (manager) -> < 0 on error: the editor server's init, as the boot calls it
.equ SERVICES, 0x280f7a5d           @ () -> the service table
.equ SELECT, 0x280e9015             @ the server's select-service callback (server +0x4f4)
.equ CLOSED, 0x280e8ff5             @ the after-close callback (server +0x4f8; bx lr)
.equ CTOR, 0x2810b7f5               @ (port, manager, buffer, size, [sp] 0x100): MsgStreamPort's constructor
.equ HEARTBEAT, 0x2810bd11          @ (port, timeout, interval)
.equ OPTION, 0x2810bca1             @ (port, 1)
.equ BIND, 0x2810b8fd               @ (port, low byte, 0) -> < 0 on error
.equ LISTEN, 0x2810b945             @ (port) -> < 0 on error
.equ TASK_ENTRY, 0x280e9e11         @ the generic server task: accept, session, close, again
.equ PRIO, 0x19
.equ TASK_NEW, 0x28156771           @ (entry, prio, stack, size, [sp] argument) -> handle, -1 on error
.equ TASK_START, 0x28156ac9         @ (handle)

.global bp_init
bp_init:                            @ r0 = the message port manager (the boot's bl 0x280e9080 comes here)
    push {r4, r5, r6, r7, lr}
    sub sp, #12
    mov r4, r0
    ldr r3, =EDIT_INIT
    blx r3
    mov r7, r0                      @ stock's result, returned unchanged
    ldr r6, =BP_STATE
    movs r1, #2
    cmp r0, #0
    blt bp_out

    ldr r0, =TASKS                  @ count the free task slots
    movs r2, #0
    movs r3, #TASK_SLOTS
bp_count:
    ldr r1, [r0, #0x14]
    lsls r1, r1, #31
    it eq
    addeq r2, r2, #1
    adds r0, #0x30
    subs r3, #1
    bne bp_count
    str r2, [r6, #8]                @ the free slots seen (for a read-only check on the unit)
    movs r1, #3
    cmp r2, #MIN_FREE
    blo bp_out

    ldr r5, =BP_OBJ                 @ a zeroed object, as stock's (in .bss)
    movs r0, #0
    movw r2, #OBJ_SIZE
bp_zero:
    subs r2, #4
    str r0, [r5, r2]
    bne bp_zero

    ldr r3, =SERVICES               @ the service table, with our buffers
    blx r3
    ldr r1, =BP_TABLE
    movs r2, #SVC_BYTES
bp_copy:
    subs r2, #4
    ldr r3, [r0, r2]
    str r3, [r1, r2]
    bne bp_copy
    ldr r3, =BP_BUF0
    str r3, [r1, #8]
    ldr r3, =BP_BUF6
    str r3, [r1, #6 * 20 + 8]

    ldr r3, =SELECT                 @ the server, as 0x280e9080 fills the editor's
    str.w r3, [r5, #0x4f4]
    ldr r3, =CLOSED
    str.w r3, [r5, #0x4f8]
    str.w r1, [r5, #0x4fc]
    movs r3, #MASK
    str.w r3, [r5, #0x1e8]

    mov.w r3, #0x100                @ the stream port, as the editor's
    str r3, [sp]
    add.w r0, r5, #8
    mov r1, r4
    add.w r2, r5, #0x1f4
    mov.w r3, #0x200
    ldr r12, =CTOR
    blx r12
    movs r1, #0x81
    cmp r0, #0
    blt bp_fail
    add.w r0, r5, #8
    mov.w r1, #0xfa0
    mov.w r2, #0x3e8
    ldr r3, =HEARTBEAT
    blx r3
    add.w r0, r5, #8
    movs r1, #1
    ldr r3, =OPTION
    blx r3
    add.w r0, r5, #8
    movs r1, #PORT
    movs r2, #0
    ldr r3, =BIND
    blx r3
    movs r1, #0x82
    cmp r0, #0
    blt bp_fail
    add.w r0, r5, #8
    ldr r3, =LISTEN
    blx r3
    movs r1, #0x83
    cmp r0, #0
    blt bp_fail

    str r5, [sp]                    @ the task, as the editor's
    ldr r0, =TASK_ENTRY
    movs r1, #PRIO
    ldr r2, =BP_STACK
    mov.w r3, #STACK_SIZE
    ldr r12, =TASK_NEW
    blx r12
    movs r1, #0x84
    adds r3, r0, #1
    beq bp_fail
    ldr r3, =TASK_START
    blx r3
    movs r1, #1
    b bp_out
bp_fail:
    str r0, [r6, #4]
bp_out:
    str r1, [r6]
    mov r0, r7
    add sp, #12
    pop {r4, r5, r6, r7, pc}

.ltorg
.global bp_end
bp_end:
