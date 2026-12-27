@ powercab_vol.s: linked Powercab cabs' master volume follows a chosen source over L6 Link (powercab_vol.py).
@
@ pv_cb takes the place of the L6 Link app callback (r0 -> event {u32 code, unit record, object}, r1 the driver
@ state). The stock callback always runs first with the same arguments and its result is handed back. On a unit
@ message (event 1, the link task: 0x400 bytes of stack, so the frames stay small and the message buffer is in the
@ module's data) it reads the current rx message, and when that is exactly a Powercab's master volume report
@     F0 00 01 0C 23 <sub> 72 <addr> 01 09 v0..v4 F7   (16 bytes by the rx header's length; the buffer behind it
@                                                        holds tails of older messages)
@ from a Powercab at chain position addr 1..4 in the driver's table, it records the cab's volume k = round(v * 255) in
@ pv_known. The Floor is in charge: a cab on a source always plays the source's level. So when the cab is linked
@ (present at the last topology event, pv_pres: the link finds a cab about 2 s before the topology event lists it), its
@ source is not Off and the source has a level, the level goes back to that cab, once the cab has been quiet: the
@ report (re)starts the cab's quiet time (pv_due, pending bit in pv_aset), and pv_answer sends the answer at the
@ pv_quiet-th scan tick after the cab's last report (pv_send: the source's level at that tick, capped at pv_vmax, and
@ left out when the cab's known volume, its last report, is already that). So a knob turned back and forth gets one
@ write when it stops, not one per report: a burst of writes to a cab can drop it off the link. A report never goes
@ to another cab. A cab reports when its knob turns and, at every link change, as a pair (0, then its knob), which
@ also ends in one answer after the quiet time; it never echoes a remote write.
@ On a topology event (0, the timer task, after the stock callback has rebuilt the unit records; the rx message is
@ not read) positions with no present Powercab forget their volume and pending answer, positions that were not present
@ at the previous topology event (pv_pres) have joined, and each Powercab that joined gets its source's level at once,
@ if the source has one (pv_send: left out when it is known to be there). Cabs that stayed linked are not sent
@ anything at the event.
@ A source's level is its value in pv_grp (bit s of pv_gset): the scaled k of its last move that passed the gates. A
@ source has no level until its first move that passes the gates, so nothing is sent after power-on until then.
@ k covers all of 0..255, so whether pv_known[i] / pv_grp[s] hold a value is bit i of pv_kset / bit s of pv_gset
@ (0xff in an entry without its bit only marks it unknown for a reader).
@
@ A cab's source is its Vol Source setting (0 Off, 1..3 EXP 1..3), read on every use from its field of a settings pack
@ word (pv_ids: which word and bit; 0: no setting, Off), or from pv_over when pv_cfg bit 0 is set (anything else there:
@ Off). A pack word (settings.py) has 0b01010 in its top 5 bits, else every field reads as its default; a field holds
@ value XOR default, so 0 is the default. pv_cfg bit 1 turns
@ the whole feature off (the stock callback still runs). While it is off a topology event runs no topology pass
@ either, so after turning it back on pv_pres / pv_known may be stale until the next topology event.
@
@ Sources: pv_init registers two input listeners (records pv_lexp, class 6: EXP pedal 0..2 = source 1..3; pv_ltick,
@ class 3: the tick the scan task posts at the end of each pass, before it sleeps 10 ms; the dispatcher never drops
@ class 3, and calls the listeners with its listener mutex held) with ui_addListener, once (pv_reg); pv_fini removes
@ them. pv_cb calls pv_init on a topology event after the stock callback and before the topology pass, while no lock
@ is held: registering takes the listener mutex, and the firmware takes the listener mutex before the store mutex. (To
@ undo a live hook, put the stock callback back first, then pv_fini, or the next topology event registers the
@ listeners again.)
@ A listener runs in the task that posted the event. Its EXP event {u8 class, u8 code = pedal, 2 unused, float value at
@ +4} moves a source only when it passes, in order: posted by the input scan task (the task whose entry is the scan
@ task's; MIDI CC 1-3 posted as pedals come from other tasks and never take the store mutex here), the app ready, a
@ cab uses that source, the jack plugged (EXP 2 / 3; EXP 1 is the onboard treadle), the pedal's calibrated travel
@ (max raw - min raw, signed) at least the pedal's own pv_cal (a pedal turned away by the jack or travel test also
@ forgets its snapshot), and the pedal's learned range settled: its min raw and max raw as at its previous event that
@ got this far (pv_snap, valid bit p of pv_sset); a range that has only gained a little (below) counts as settled. While
@ the range still grows (a first sweep after power-on or
@ re-plug: the value is scaled against a range that is not yet the pedal's whole travel, so it reads near the top
@ while the pedal moves towards the loud end) the event only takes the new range as the snapshot, drops what the
@ pedal holds and counts as gated; so the first event after power-on or after pv_fini is never sent.
@ A settled range can still be a part of the travel (a pedal pushed half way after power-on and left there), and then
@ half way reads as the loud end. So a pedal must also have been picked up in its range (pv_learn): an event whose k is
@ no louder than its source's level, or than pv_low (the quiet end) when that is louder or there is no level, picks
@ the pedal up and records the range's span (pv_base, max - min; 0 not picked up); a louder one passes only while the
@ span is at most 1/16 more than that, else it is turned away like one of a growing range. So after power-on, a re-plug
@ or a clearly wider range a small move cannot jump the cabs up: they follow again from the quiet end or from the level
@ they have, and the few counts a used pedal still gains do not mute it. (What the loud end is stays unknown until the
@ pedal has been there: moved between the quiet end and half way only, half way is Max Volume.)
@ A source counts from its first event that passes. An event turned away by the scan task or app ready test counts as gated; one that
@ passed those two and is for a source no cab uses forgets that source's value (pv_gset bit cleared under the store
@ mutex, so a cab set to it later does not get a value its knob box no longer shows) and counts nothing; one that is
@ not a pedal (code 3 or more) does nothing; one turned away by the jack, travel, range or pick-up test counts as gated.
@ A move sets the source's value k and sends it to every present Powercab with that source. k is scaled by Max
@ Volume (the field in pv_maxid, read at every event; index 0..9 = 10 % .. 100 %, anything else or no setting
@ 100 %): v clamped to at most 1.0, then k = floor(v * (25.5 * (index + 1)) + 0.5) in single precision, clamped to
@ 0..255, so k never exceeds Max Volume (index 9: round(v * 255), the rule a cab's report uses; a half rounds up).
@ The source's level is the scaled k; pv_vmax caps what is sent, after the scaling (the level itself is kept). A
@ report's own value is never scaled: it is the cab's known volume as it is.
@ An event that passed its gates becomes the pedal's held k (pv_hold, bit p of pv_hset). EXP 2 / 3 are held until they
@ rest, because while a plug is being pulled the jack still reads connected and the averaged reading can post up to 1.0
@ until a raw sample reaches the unplug level (that pass clears the connected byte before it posts): their tick count
@ starts again at 0 unless the pedal already held a k within 1 of it. EXP 1 (the onboard treadle, no plug to pull) is
@ held only so that a moving treadle does not send a write per scan pass (a burst of writes to a cab can drop it off
@ the link): its count runs on from the first held k, and the latest k goes.
@ pv_tick (scan task posts only, like the EXP listener) adds a tick to every held pedal; at the pedal's pv_holdn ticks
@ (the build writes powercab_vol.EXP1_TICKS and HOLD_TICKS) it reads the jack, travel, range and pick-up tests again and
@ moves the source with the held k (scaled at its post), or drops it (counted as gated); a held value whose source no cab
@ uses any more by then is dropped and the source's value forgotten. With 3 ticks held values go out at the tick two
@ scan passes after their post; an EXP 2 / 3 pedal kept on the move is sent once it rests, a moving treadle once every
@ 5 ticks. Then pv_tick sends the answers that are due (pv_answer). It
@ counts its ticks in pv_now (8 bits; an answer is due once pv_now - pv_due, as a signed byte, is not negative, so
@ pv_quiet is at most 127). With nothing held or pending pv_tick returns at once and the clock stands still; with the
@ feature off it drops what is held and pending, and pv_fini drops both, the snapshots and every source's level.
@
@ pv_send(addr, sub, k) caps k at pv_vmax and, unless the cab's known volume is already k, writes it: the message
@     F0 00 01 0C 23 <sub> 73 <addr> 01 09 v0..v4 F7   (v = k / 255 as a float, its bits split 4+7+7+7+7 from the top)
@ goes through the link's sender with the store mutex held (the mutex is recursive; every update of the module's
@ shared state happens under it too, except pv_reg, which only pv_init / pv_fini touch, the gated count, which
@ is updated with exclusive access, pv_hold / pv_hset / pv_snap / pv_sset / pv_base, which only the scan task touches, one
@ listener at a time, and pv_fini, pv_now, which only the scan task writes (a report reads it), and pv_aset's clear
@ while the feature is off). Sends come from two tasks: the timer task (joins) and the scan task (source moves and
@ answers, with the listener mutex held around the listener: the stock lock order, listener then store); the link
@ task only arms answers.
@ pv_cnt counts reports, source events, sends, sends left out because the cab was already there, and gated source
@ events (a held value dropped at its tick counts as gated; a source event is counted when it moves its source).
@ Position independent: the build places it anywhere in RAM and writes pv_ids, pv_maxid, pv_cal, pv_holdn and pv_quiet
@ (the assembled defaults: no Max Volume setting (100 %), 350 per pedal, 5 ticks for EXP 1 and 3 for EXP 2 / 3, 20
@ ticks).
.syntax unified
.thumb
.fpu fpv4-sp-d16

.equ STOCK_CB, 0x280c59a1           @ the stock app callback
.equ SEND, 0x1000777d               @ the link's sender (bytes, length)
.equ LOCK, 0x281567e1               @ mutex lock / unlock veneers (r0 = &mutex)
.equ UNLOCK, 0x281569f9
.equ MUTEX, 0x284e8098              @ the main store's mutex
.equ UNITS, 0x28082558              @ the link driver's unit records (driver state 0x28082540 + 0x18), 0x18 bytes each
.equ U_COUNT, 0x60                  @ the record count, from the first record (driver state + 0x78)
.equ U_ADDR, 0x10                   @ a record: chain position 1..4
.equ U_PRODUCT, 0x11                @ product (0x23 a Powercab)
.equ U_SUB, 0x12                    @ subtype
.equ U_PRESENT, 0x14                @ present
.equ RX, 0x280825c4                 @ the current rx message
.equ RX_LEN, 0x2808260c             @ its length (halfword; rx header + 8)
.equ VALUE0, 0x284e80b8             @ the store word of setting ID 0; ID n at + 0x28 * n
.equ SETTING, 0x28
.equ PACK, 0xa                      @ a pack word's top 5 bits (settings.PACK)
.equ SRC_MASK, 3                    @ a Vol Source field: 2 bits, default 0
.equ MAX_MASK, 15                   @ the Max Volume field: 4 bits, default MAX_STEPS - 1
.equ PRODUCT, 0x23
.equ ADD_LISTENER, 0x2808c1a5       @ ui_addListener(record)
.equ REMOVE_LISTENER, 0x2808c249    @ its removal (record)
.equ READY, 0x281802bc              @ the app-ready byte
.equ PEDALS, 0x28175a14             @ EXP calibration records, one per pedal 0..2
.equ PEDAL, 0x14
.equ P_MIN, 0                       @ lowest raw reading seen
.equ P_MAX, 4                       @ highest raw reading seen
.equ P_PLUGGED, 0x12                @ the jack's connected byte
.equ CUR_TASK, 0x10086274           @ the running task's index
.equ TASKS, 0x10086280              @ task records, 0x30 each, TASK_SLOTS of them
.equ TASK, 0x30
.equ TASK_SLOTS, 40
.equ T_ENTRY, 0x20
.equ SCAN_ENTRY, 0x2808b8c1         @ the input scan task's entry
.equ L_HANDLER, 8                   @ a listener record: list links, handler(ev, ctx), ctx, class, name
.equ PEDALS_N, 3
.equ POSITIONS, 4
.equ SOURCES, 4                     @ source codes 0..3
.equ CFG_OVER, 1                    @ pv_cfg: sources from pv_over
.equ CFG_OFF, 2                     @ pv_cfg: the feature off
.equ F255, 0x437f0000               @ 255.0
.equ F25_5, 0x41cc0000              @ 25.5: k per 10 % of Max Volume
.equ MAX_STEPS, 10                  @ Max Volume: index 0..9 = 1..10 tenths

    .text
    .align 2

@ Field offsets from pv_ids (checked against the labels at the end)
.equ O_KNOWN, 0x08
.equ O_GRP, 0x0c
.equ O_DUE, 0x10
.equ O_HOLDN, 0x14
.equ O_KSET, 0x18
.equ O_GSET, 0x19
.equ O_PRES, 0x1a
.equ O_HSET, 0x1b
.equ O_SSET, 0x1c
.equ O_ASET, 0x1d
.equ O_NOW, 0x1e
.equ O_CFG, 0x1f
.equ O_CNT, 0x20
.equ O_MAXID, 0x34
.equ O_CAL, 0x36
.equ O_VMAX, 0x3c
.equ O_REG, 0x3d
.equ O_LOW, 0x3e
.equ O_QUIET, 0x3f
.equ O_OVER, 0x40
.equ O_SNAP, 0x44
.equ O_BASE, 0x5c
.equ O_HOLD, 0x68
.equ O_LEXP, 0x70
.equ O_LTICK, 0x8c
.equ O_MSG, 0xa8
.equ C_REPORTS, O_CNT
.equ C_MOVES, O_CNT + 4
.equ C_SENDS, O_CNT + 8
.equ C_DEDUP, O_CNT + 12
.equ C_GATED, O_CNT + 16

@ The code first, then its literals, then the module's data: a 16-bit adr or literal load reaches forward only.

pv_cb:                              @ r0 -> event {u32 code, unit record, object}, r1 the driver state
    push {r4, lr}
    ldr r4, [r0]                    @ the event code (u32), read before the stock callback runs
    ldr r12, =STOCK_CB
    blx r12
    cmp r4, #1
    bhi cb_out
    mov r4, r0                      @ the stock result, handed back
    beq cb_message
    adr r0, pv_ids                  @ event 0 (the timer task; the rx message is not this event's)
    ldrb r0, [r0, #O_CFG]
    lsls r0, r0, #30                @ CFG_OFF to the sign
    bmi cb_result
    bl pv_init                      @ the listeners, once, while no lock is held
    bl pv_topo
    b cb_result
cb_message:
    bl pv_report
cb_result:
    mov r0, r4
cb_out:
    pop {r4, pc}

@ pv_topo: event 0, after the stock callback has rebuilt the unit records. Positions with no present Powercab now
@ forget their volume; positions that were not present at the previous topology event have joined. Then each
@ Powercab that joined gets its source's level, if the source has one (pv_send leaves it out when it is already
@ there); the others are not sent anything.
pv_topo:
    push {r3, r4, r5, r6, r7, lr}   @ (r3: the stack stays 8-byte aligned)
    bl pv_lock
    ldr r4, =UNITS
    ldr r0, [r4, #U_COUNT]
    cmp r0, #POSITIONS
    it hi
    movhi r0, #POSITIONS
    movs r1, #0x18
    mla r6, r0, r1, r4              @ the end of the records
    movs r5, #0                     @ the positions present now
tp_each:
    cmp r4, r6
    beq tp_seen
    mov r0, r4
    bl pv_cab
    cmp r0, #POSITIONS
    bhs tp_next
    movs r1, #1
    lsls r1, r0
    orrs r5, r1
tp_next:
    adds r4, #0x18
    b tp_each
tp_seen:
    adr r6, pv_ids
    ldrb r0, [r6, #O_PRES]
    strb r5, [r6, #O_PRES]
    bic r7, r5, r0                  @ present now, not before: joined
    ldrb r1, [r6, #O_ASET]
    ands r1, r5
    strb r1, [r6, #O_ASET]          @ a cab that left has no answer pending
    ldrb r1, [r6, #O_KSET]
    ands r1, r5
    strb r1, [r6, #O_KSET]
    movs r4, #0
    movs r2, #0xff
    mov r3, r5
tp_forget:                          @ (r3: the positions present now, one bit out per position)
    lsrs r3, r3, #1
    itt cc
    addcc r1, r6, r4
    strbcc r2, [r1, #O_KNOWN]
    adds r4, #1
    cmp r4, #POSITIONS
    bne tp_forget
    ldr r4, =UNITS
    ldr r5, [r4, #U_COUNT]
    cmp r5, #POSITIONS
    it hi
    movhi r5, #POSITIONS
tp_join:
    cbz r5, tp_done
    mov r0, r4
    bl pv_cab
    cmp r0, #POSITIONS
    bhs tp_join_next
    lsr r1, r7, r0
    lsls r1, #31
    beq tp_join_next                @ linked before this event: left alone
    bl pv_src
    cbz r0, tp_join_next            @ Off
    bl pv_level
    cmp r0, #0
    blt tp_join_next                @ the source has no level
    mov r2, r0
    ldrb r0, [r4, #U_ADDR]
    ldrb r1, [r4, #U_SUB]
    bl pv_send
tp_join_next:
    adds r4, #0x18
    subs r5, #1
    b tp_join
tp_done:
    bl pv_unlock
    pop {r3, r4, r5, r6, r7, pc}

@ Event 1: the rx message, when it is a Powercab's master volume report, updates its cab's known volume and, when the
@ cab is linked and on a source with a level, (re)starts its quiet time: its answer is due pv_quiet ticks from now
@ (pv_answer sends it).
pv_report:
    push {r4, r5, r6, lr}
    adr r5, pv_ids
    ldrb r0, [r5, #O_CFG]
    lsls r0, r0, #30                @ CFG_OFF to the sign
    bmi rp_out
    ldr r6, =RX
    ldrh r0, [r6, #RX_LEN - RX]
    cmp r0, #16
    bne rp_out
    ldr r0, [r6]
    ldr r1, =0x0c0100f0             @ F0 00 01 0C
    cmp r0, r1
    bne rp_out
    ldr r0, [r6, #4]
    bic r0, r0, #0xff00ff00
    ldr r1, =0x00720023             @ 23 <sub> 72 <addr>
    cmp r0, r1
    bne rp_out
    ldrh r0, [r6, #8]
    movw r1, #0x0901                @ class 01, index 09: master volume
    cmp r0, r1
    bne rp_out
    ldrb r0, [r6, #15]
    cmp r0, #0xf7
    bne rp_out
    ldrb r0, [r6, #10]              @ v0: the float's top 4 bits
    cmp r0, #0x10
    bhs rp_out
    movs r2, #11
rp_bits:                            @ v1..v4: 7 bits each
    ldrb r1, [r6, r2]
    cmp r1, #0x80
    bhs rp_out
    orr r0, r1, r0, lsl #7
    adds r2, #1
    cmp r2, #15
    bne rp_bits
    ldrb r4, [r6, #7]               @ the reporting cab's address
    subs r4, #1                     @ its position
    cmp r4, #POSITIONS
    bhs rp_out
    bl pv_round
    mov r6, r0                      @ k
    mov r0, r4
    bl pv_unit                      @ it must be a present Powercab in the driver's table
    cbz r0, rp_out
    bl pv_lock
    ldr r0, [r5, #C_REPORTS]
    adds r0, #1
    str r0, [r5, #C_REPORTS]
    mov r0, r4
    mov r1, r6
    bl pv_know
    ldrb r0, [r5, #O_PRES]          @ not linked yet (no topology event has listed it): recorded only
    lsrs r0, r4
    lsls r0, #31
    beq rp_unlock
    mov r0, r4
    bl pv_src                       @ the reporting cab's source
    cbz r0, rp_unlock               @ Off: recorded only
    bl pv_level
    cmp r0, #0
    blt rp_unlock                   @ the source has no level
    ldrb r0, [r5, #O_NOW]           @ the answer (to this cab only) is due pv_quiet ticks from now
    ldrb r1, [r5, #O_QUIET]
    add r0, r1
    adds r1, r5, r4
    strb r0, [r1, #O_DUE]
    ldrb r0, [r5, #O_ASET]
    movs r1, #1
    lsls r1, r4
    orrs r0, r1
    strb r0, [r5, #O_ASET]
rp_unlock:
    bl pv_unlock
rp_out:
    pop {r4, r5, r6, pc}

@ pv_exp(r0 event, r1 ctx): the EXP listener (class 6, code = pedal 0..2 = source 1..3).
pv_exp:
    push {r4, r5, r6, lr}
    mov r4, r0
    adr r6, pv_ids
    ldrb r0, [r6, #O_CFG]
    lsls r0, r0, #30                @ CFG_OFF to the sign
    bmi ex_out
    bl pv_scan
    cbz r0, ex_gated
    ldr r0, =READY
    ldrb r0, [r0]
    cbz r0, ex_gated
    ldrb r5, [r4, #1]               @ the pedal
    cmp r5, #PEDALS_N
    bhs ex_out
    adds r0, r5, #1
    bl pv_used
    cbz r0, ex_unused
    mov r0, r5
    bl pv_pedal
    cbz r0, ex_gated
    bl pv_max
    mov r1, r0
    ldr r0, [r4, #4]
    bl pv_scale
    mov r4, r0                      @ k, scaled by Max Volume
    mov r1, r0
    mov r0, r5
    bl pv_learn
    cbz r0, ex_growing
    mov r1, r4
    add r2, r6, r5, lsl #1          @ held until pv_tick lets it go: the pedal's pv_hold entry, from O_HOLD
    ldrb r3, [r6, #O_HSET]
    lsr r0, r3, r5
    lsls r0, #31
    beq ex_restart                  @ nothing held: count from 0
    cbz r5, ex_keep                 @ EXP 1: the count goes on, the latest k goes when it is due
    ldrb r0, [r2, #O_HOLD]          @ EXP 2 / 3: until it is steady
    subs r0, r1, r0
    adds r0, #1
    cmp r0, #2
    bls ex_keep                     @ within 1 of the held k: the count goes on
ex_restart:
    movs r0, #0
    strb r0, [r2, #O_HOLD + 1]
ex_keep:
    strb r1, [r2, #O_HOLD]
    movs r0, #1
    lsls r0, r5
    orrs r3, r0
    strb r3, [r6, #O_HSET]
    b ex_out
ex_growing:                         @ the range still grows, or the pedal is not picked up: what it holds is dropped
    movs r0, #1
    lsls r0, r5
    ldrb r1, [r6, #O_HSET]
    bics r1, r0
    strb r1, [r6, #O_HSET]
ex_gated:
    bl pv_gated
ex_out:
    pop {r4, r5, r6, pc}
ex_unused:                          @ no cab on this source: its value is forgotten
    adds r0, r5, #1
    pop {r4, r5, r6, lr}
    b pv_forget

@ pv_tick(r0 event, r1 ctx): the tick listener (class 3, once per scan pass). Moves or drops held values,
@ then sends the answers that are due (pv_answer).
pv_tick:
    adr r0, pv_ids
    ldrb r1, [r0, #O_HSET]
    ldrb r2, [r0, #O_ASET]
    orrs r1, r2
    cbnz r1, tk_work
    bx lr                           @ nothing held or pending (most passes): return at once
tk_work:
    push {r3, r4, r5, lr}           @ (r3: the stack stays 8-byte aligned)
    bl pv_scan
    cmp r0, #0
    beq tk_out                      @ not the scan task's tick
    adr r5, pv_ids
    ldrb r1, [r5, #O_NOW]           @ the answers' clock (only the scan task's ticks write it)
    adds r1, #1
    strb r1, [r5, #O_NOW]
    ldrb r1, [r5, #O_CFG]
    lsls r1, r1, #30                @ CFG_OFF to the sign
    bmi tk_off
    movs r4, #0                     @ pedals 0..2
tk_each:
    ldrb r0, [r5, #O_HSET]
    lsr r1, r0, r4
    lsls r1, #31
    beq tk_next
    add r2, r5, r4, lsl #1
    ldrb r1, [r2, #O_HOLD + 1]
    adds r1, #1
    strb r1, [r2, #O_HOLD + 1]
    adds r3, r5, r4
    ldrb r3, [r3, #O_HOLDN]
    cmp r1, r3
    blo tk_next
    movs r1, #1                     @ due: no longer held, whatever the gates say
    lsls r1, r4
    bics r0, r1
    strb r0, [r5, #O_HSET]
    mov r0, r4
    bl pv_pedal                     @ the jack and travel again: a plug pulled meanwhile drops the value
    cbz r0, tk_gated
    add r2, r5, r4, lsl #1
    ldrb r1, [r2, #O_HOLD]
    mov r0, r4
    bl pv_learn                     @ and the range: one that grew meanwhile drops it too
    cbz r0, tk_gated
    adds r0, r4, #1
    bl pv_used                      @ and a cab still on its source: else dropped and the source's value forgotten
    cbz r0, tk_unused
    add r2, r5, r4, lsl #1
    ldrb r1, [r2, #O_HOLD]
    adds r0, r4, #1
    bl pv_move
    b tk_next
tk_unused:
    adds r0, r4, #1
    bl pv_forget
    b tk_next
tk_gated:
    bl pv_gated
tk_next:
    adds r4, #1
    cmp r4, #PEDALS_N
    bne tk_each
    bl pv_answer                    @ after the held values: a cab its source has just been sent to is left out
tk_out:
    pop {r3, r4, r5, pc}
tk_off:                             @ the feature off: drop what is held and what is pending (no lock: while it is
    movs r1, #0                     @ off no report sets a bit again, and one that raced this clear goes next tick)
    strb r1, [r5, #O_HSET]
    strb r1, [r5, #O_ASET]
    pop {r3, r4, r5, pc}

@ pv_answer: the trailing answers, from the scan task's tick. A position whose answer is due (pv_now has reached its
@ pv_due; a report since has moved it on) is no longer pending, and when it is still a present Powercab in the
@ driver's table (only a cab listed by a topology event arms an answer, and the topology pass drops the answers of
@ positions it no longer lists) on a source with a level, it gets the level (pv_send: capped at pv_vmax, left out when
@ its known volume is already that). The first look takes no lock; once an answer looks due
@ the store mutex is taken (a report arms an answer under it) and every position is looked at again under it.
pv_answer:
    push {r3, r4, r5, r6, r7, lr}
    movs r5, #0                     @ 0: the look without the lock; 1: the store mutex held
an_pass:
    adr r6, pv_ids
    movs r4, #0
an_each:
    ldrb r0, [r6, #O_ASET]
    lsrs r0, r4
    lsls r0, #31
    beq an_next                     @ nothing pending
    adds r1, r6, r4
    ldrb r1, [r1, #O_DUE]
    ldrb r0, [r6, #O_NOW]
    subs r0, r0, r1
    lsls r0, #24                    @ pv_now - pv_due as a signed byte: negative is not yet due
    bmi an_next
    cbz r5, an_lock
    ldrb r0, [r6, #O_ASET]          @ due: no longer pending, whatever the tests below say
    movs r1, #1
    lsls r1, r4
    bics r0, r1
    strb r0, [r6, #O_ASET]
    mov r0, r4
    bl pv_unit
    cbz r0, an_next                 @ no present Powercab at that position now
    mov r7, r0
    mov r0, r4
    bl pv_src
    cbz r0, an_next                 @ Off
    bl pv_level
    cmp r0, #0
    blt an_next                     @ the source has no level
    mov r2, r0
    ldrb r0, [r7, #U_ADDR]
    ldrb r1, [r7, #U_SUB]
    bl pv_send
an_next:
    adds r4, #1
    cmp r4, #POSITIONS
    bne an_each
    cbz r5, an_out
    bl pv_unlock
an_out:
    pop {r3, r4, r5, r6, r7, pc}
an_lock:
    bl pv_lock
    movs r5, #1
    b an_pass

@ pv_move(r0 source 1..3, r1 k): a source event that passed its gates. Under the store mutex, k becomes the source's
@ level and goes (pv_send) to every present Powercab in the driver's table whose source it is.
pv_move:
    push {r3, r4, r5, r6, r7, lr}
    mov r5, r0
    mov r6, r1                      @ k
    bl pv_lock
    adr r3, pv_ids
    ldr r0, [r3, #C_MOVES]
    adds r0, #1
    str r0, [r3, #C_MOVES]
    adds r0, r3, r5
    strb r6, [r0, #O_GRP]
    ldrb r0, [r3, #O_GSET]
    movs r1, #1
    lsls r1, r5
    orrs r0, r1
    strb r0, [r3, #O_GSET]
    ldr r4, =UNITS
    ldr r7, [r4, #U_COUNT]
    cmp r7, #POSITIONS
    it hi
    movhi r7, #POSITIONS
mv_each:
    cbz r7, mv_done
    mov r0, r4
    bl pv_cab
    cmp r0, #POSITIONS
    bhs mv_next
    bl pv_src
    cmp r0, r5
    bne mv_next
    ldrb r0, [r4, #U_ADDR]
    ldrb r1, [r4, #U_SUB]
    mov r2, r6
    bl pv_send
mv_next:
    adds r4, #0x18
    subs r7, #1
    b mv_each
mv_done:
    bl pv_unlock
    pop {r3, r4, r5, r6, r7, pc}

@ pv_forget(r0 source 1..3): the source moved while no cab uses it, so its value (pv_grp / pv_gset) is forgotten,
@ under the store mutex; a source without a value returns at once, without the mutex.
pv_forget:
    adr r2, pv_ids
    ldrb r1, [r2, #O_GSET]
    lsrs r1, r0
    lsls r1, #31
    bne fg_set
    bx lr
fg_set:
    push {r4, lr}
    mov r4, r0
    bl pv_lock
    adr r2, pv_ids
    ldrb r0, [r2, #O_GSET]
    movs r1, #1
    lsls r1, r4
    bics r0, r1
    strb r0, [r2, #O_GSET]
    adds r1, r2, r4
    movs r0, #0xff
    strb r0, [r1, #O_GRP]
    bl pv_unlock
    pop {r4, pc}

@ pv_used(r0 source 1..3) -> r0 non-zero when some chain position has that source.
pv_used:
    push {r4, r5, r6, lr}
    mov r5, r0
    movs r4, #0
us_each:
    mov r0, r4
    bl pv_src
    cmp r0, r5
    beq us_yes
    adds r4, #1
    cmp r4, #POSITIONS
    bne us_each
    movs r0, #0
    pop {r4, r5, r6, pc}
us_yes:
    movs r0, #1
    pop {r4, r5, r6, pc}

@ pv_cab(r0 a driver unit record) -> r0 its position index 0..3 when it is a present Powercab at chain position 1..4,
@ else 4 or more. Uses r1.
pv_cab:
    ldrb r1, [r0, #U_PRESENT]
    cbz r1, cab_no
    ldrb r1, [r0, #U_PRODUCT]
    cmp r1, #PRODUCT
    bne cab_no
    ldrb r0, [r0, #U_ADDR]
    subs r0, #1                     @ address 0: 0xffffffff
    bx lr
cab_no:
    movs r0, #POSITIONS
    bx lr

@ pv_unit(r0 position index 0..3) -> r0 the driver's unit record of the present Powercab at that position, or 0
@ when there is none. Uses r1.
pv_unit:
    push {r4, r5, r6, lr}
    mov r6, r0
    ldr r4, =UNITS
    ldr r5, [r4, #U_COUNT]
    cmp r5, #POSITIONS
    it hi
    movhi r5, #POSITIONS
un_each:
    cbz r5, un_none
    mov r0, r4
    bl pv_cab
    cmp r0, r6
    beq un_found
    adds r4, #0x18
    subs r5, #1
    b un_each
un_found:
    mov r0, r4
    pop {r4, r5, r6, pc}
un_none:
    movs r0, #0
    pop {r4, r5, r6, pc}

@ pv_pedal(r0 pedal 0..2) -> r0 non-zero when its jack is plugged (EXP 2 / 3; EXP 1, the onboard treadle, has none)
@ and its calibrated travel (max raw - min raw, signed: a jack's seeds, max below min, never pass) is at least its
@ own pv_cal. When either fails the pedal's range snapshot is forgotten (bit p of pv_sset). Uses r1-r3, r12.
pv_pedal:
    mov r12, r0
    ldr r1, =PEDALS
    movs r2, #PEDAL
    mla r1, r0, r2, r1
    adr r3, pv_ids
    add r3, r3, r0, lsl #1          @ the pedal's span, from O_CAL
    cbz r0, pd_travel
    ldrb r0, [r1, #P_PLUGGED]
    cbz r0, pd_fail
pd_travel:
    ldr r0, [r1, #P_MAX]
    ldr r2, [r1, #P_MIN]
    subs r0, r0, r2
    ldrh r2, [r3, #O_CAL]
    cmp r0, r2
    blt pd_fail
    movs r0, #1
    bx lr
pd_fail:
    adr r2, pv_ids
    ldrb r0, [r2, #O_SSET]
    movs r1, #1
    lsl r1, r1, r12
    bics r0, r1
    strb r0, [r2, #O_SSET]
    movs r0, #0
    bx lr

@ pv_learn(r0 pedal 0..2, r1 k) -> r0 non-zero when k may move the pedal's source: the pedal is picked up and its span is
@ at most 1/16 more than the one it was picked up in (whether the range has just grown or not: the last few counts of a
@ fast push still count), or the learned range (calibration min raw, max raw) is the one in the pedal's snapshot
@ (pv_snap, valid bit p of pv_sset) and k picks the pedal up. Otherwise r0 = 0. A range that differs (it grew, or no snapshot yet) becomes the snapshot; with no snapshot yet, or
@ when the span is smaller than the snapshot's (a new calibration), the pedal is not picked up any more (pv_base 0).
@ A k at most the source's level (none: pv_low; never less than pv_low) picks the pedal up, on a growing range too (a
@ range growing at the quiet end; that k itself does not count): pv_base takes the span.
@ (The level is read without the store mutex: only this task writes it, and pv_fini.) Uses r1-r3, r12.
pv_learn:
    push {r4, r5, r6, lr}
    mov r5, r1                      @ k
    mov r6, r0
    ldr r1, =PEDALS
    movs r2, #PEDAL
    mla r1, r0, r2, r1
    ldr r2, [r1, #P_MIN]
    ldr r3, [r1, #P_MAX]
    adr r4, pv_ids
    add r1, r4, r6, lsl #3          @ the pedal's snapshot, from O_SNAP
    ldrb r0, [r4, #O_SSET]
    lsrs r0, r6
    lsls r0, #31
    beq ln_new
    ldr r0, [r1, #O_SNAP]
    cmp r0, r2
    bne ln_moved
    ldr r0, [r1, #O_SNAP + 4]
    cmp r0, r3
    bne ln_moved
    subs r3, r2                     @ the span
    movs r4, #1                     @ settled
    b ln_pick
ln_moved:
    ldr r12, [r1, #O_SNAP]
    ldr r0, [r1, #O_SNAP + 4]
    sub r0, r0, r12                 @ the snapshot's span
    sub r12, r3, r2
    cmp r12, r0
    bge ln_take                     @ it grew: pv_base stands
ln_new:
    add r12, r4, r6, lsl #2
    movs r0, #0
    str r0, [r12, #O_BASE]          @ not picked up
ln_take:
    str r2, [r1, #O_SNAP]
    str r3, [r1, #O_SNAP + 4]
    subs r3, r2                     @ the span
    ldrb r1, [r4, #O_SSET]
    movs r2, #1
    lsls r2, r6
    orrs r1, r2
    strb r1, [r4, #O_SSET]
    movs r4, #0                     @ not settled
ln_pick:
    mov r2, r3
    adds r0, r6, #1
    bl pv_level                     @ (r2 stays)
    adr r1, pv_ids
    ldrb r3, [r1, #O_LOW]
    cmp r0, r3
    it lt
    movlt r0, r3                    @ no level, or one below the quiet end
    add r1, r1, r6, lsl #2          @ the pedal's pv_base, from O_BASE
    ldr r3, [r1, #O_BASE]
    add r3, r3, r3, lsr #4
    cmp r2, r3
    ite ls
    movls r3, #1                    @ picked up in this range, or in one not much smaller
    movhi r3, #0
    cmp r5, r0
    bhi ln_out
    str r2, [r1, #O_BASE]           @ no jump up from here: picked up,
    orrs r3, r4                     @ and k counts when the range is settled
ln_out:
    mov r0, r3
    pop {r4, r5, r6, pc}

@ pv_gated: one more gated source event. Counted with an exclusive load / store, not the store mutex, because the
@ event may come from a task (MIDI) that must not take it here. Uses r0-r2.
pv_gated:
    adr r1, pv_ids
gt_retry:
    ldrex r0, [r1, #C_GATED]
    adds r0, #1
    strex r2, r0, [r1, #C_GATED]
    cmp r2, #0
    bne gt_retry
    bx lr

@ pv_scan -> r0 non-zero when the running task is the input scan task (found by its entry, not its slot). Uses r1, r2.
pv_scan:
    ldr r1, =CUR_TASK
    ldr r0, [r1]
    cmp r0, #TASK_SLOTS
    bhs sc_no
    movs r2, #TASK
    muls r0, r2
    add r0, r1
    ldr r0, [r0, #TASKS - CUR_TASK + T_ENTRY]
    ldr r1, =SCAN_ENTRY
    cmp r0, r1
    bne sc_no
    movs r0, #1
    bx lr
sc_no:
    movs r0, #0
    bx lr

@ pv_init: registers the two listeners unless they are (pv_reg). Never with the store mutex held.
pv_init:
    push {r4, lr}
    adr r4, pv_ids
    ldrb r0, [r4, #O_REG]
    cbnz r0, in_out
    adr.w r1, pv_exp
    adds r1, #1                     @ (Thumb)
    adr r0, pv_lexp
    str r1, [r0, #L_HANDLER]
    ldr r3, =ADD_LISTENER
    blx r3
    adr.w r1, pv_tick
    adds r1, #1
    adr r0, pv_ltick
    str r1, [r0, #L_HANDLER]
    ldr r3, =ADD_LISTENER
    blx r3
    movs r0, #1
    strb r0, [r4, #O_REG]
in_out:
    pop {r4, pc}

@ pv_fini: removes the two listeners if they are registered, drops any held value (it would go out at a
@ tick after the next registration), forgets the range snapshots and, under the store mutex, every pending answer and
@ every source's level (so none is sent again after the feature comes back on). Never with the store mutex held.
pv_fini:
    push {r4, lr}
    adr r4, pv_ids
    ldrb r0, [r4, #O_REG]
    cbz r0, fi_out
    adr r0, pv_lexp
    ldr r3, =REMOVE_LISTENER
    blx r3
    adr r0, pv_ltick
    ldr r3, =REMOVE_LISTENER
    blx r3
    movs r0, #0
    strb r0, [r4, #O_REG]
fi_out:
    movs r0, #0
    strb r0, [r4, #O_HSET]          @ nothing held any more
    strb r0, [r4, #O_SSET]          @ and no range seen: the next event of each pedal only takes its snapshot
    bl pv_lock
    movs r0, #0
    strb r0, [r4, #O_ASET]          @ no answer pending
    strb r0, [r4, #O_GSET]          @ no source has a level
    subs r0, #1
    str r0, [r4, #O_GRP]            @ every entry 0xff
    bl pv_unlock
    pop {r4, pc}

@ pv_send(r0 address 1..4, r1 subtype, r2 k): k capped at pv_vmax; sent unless the cab is known to be at it.
pv_send:
    push {r3, r4, r5, r6, r7, lr}
    subs r4, r0, #1
    cmp r4, #POSITIONS
    bhs sd_out
    mov r5, r1
    mov r6, r2
    adr r7, pv_ids
    bl pv_lock
    ldrb r0, [r7, #O_VMAX]
    cmp r6, r0
    it hi
    movhi r6, r0
    ldrb r0, [r7, #O_KSET]
    lsrs r0, r4
    lsls r0, #31
    beq sd_go                       @ volume not known: send
    adds r1, r7, r4
    ldrb r0, [r1, #O_KNOWN]
    cmp r0, r6
    bne sd_go
    ldr r0, [r7, #C_DEDUP]          @ already there: nothing sent
    adds r0, #1
    str r0, [r7, #C_DEDUP]
    b sd_unlock
sd_go:
    mov r0, r4
    mov r1, r6
    bl pv_know
    ldr r0, [r7, #C_SENDS]
    adds r0, #1
    str r0, [r7, #C_SENDS]
    vmov s0, r6                     @ k / 255 as a float
    vcvt.f32.u32 s0, s0
    ldr r0, =F255
    vmov s1, r0
    vdiv.f32 s0, s0, s1
    vmov r0, s0
    add r1, r7, #O_MSG
    ldr r2, =0x0c0100f0             @ F0 00 01 0C
    str r2, [r1]
    movs r2, #PRODUCT
    strb r2, [r1, #4]
    strb r5, [r1, #5]
    movs r2, #0x73                  @ a write
    strb r2, [r1, #6]
    adds r2, r4, #1
    strb r2, [r1, #7]
    movw r2, #0x0901                @ class 01, index 09
    strh r2, [r1, #8]
    movs r3, #14
sd_bits:                            @ the float's bits 7 at a time from the bottom into v4..v1, its top 4 bits into v0
    and r2, r0, #0x7f
    strb r2, [r1, r3]
    lsrs r0, r0, #7
    subs r3, #1
    cmp r3, #10
    bhs sd_bits
    movs r2, #0xf7
    strb r2, [r1, #15]
    mov r0, r1
    movs r1, #16
    ldr r3, =SEND
    blx r3
sd_unlock:
    bl pv_unlock
sd_out:
    pop {r3, r4, r5, r6, r7, pc}

@ pv_know(r0 position index 0..3, r1 k): the position's volume is k. Uses r2, r3.
pv_know:
    adr r2, pv_ids
    adds r3, r2, r0
    strb r1, [r3, #O_KNOWN]
    ldrb r3, [r2, #O_KSET]
    movs r1, #1
    lsls r1, r0
    orrs r3, r1
    strb r3, [r2, #O_KSET]
    bx lr

@ pv_level(r0 source 1..3), the store mutex held -> r0 the source's level k 0..255 (pv_grp[s] when bit s of pv_gset
@ is set), or -1 when it has none. Uses r1, r3.
pv_level:
    adr r3, pv_ids
    ldrb r1, [r3, #O_GSET]
    lsrs r1, r0
    lsls r1, #31
    beq lv_none
    adds r3, r0
    ldrb r0, [r3, #O_GRP]
    bx lr
lv_none:
    mvns r0, r1                     @ (r1 is 0 here)
    bx lr

@ pv_field(r0 a pv_ids / pv_maxid entry: the pack word's ID | lsb << 8, 0 none) -> r0 the pack word shifted down to the
@ field (the bits above it still there), or 0, the default, when there is no setting or the word is not a pack word.
@ Uses r1, r2.
pv_field:
    uxtb r1, r0
    cbz r1, fl_default
    movs r2, #SETTING
    muls r1, r2
    ldr r2, =VALUE0
    ldr r1, [r2, r1]
    lsrs r2, r1, #27
    cmp r2, #PACK
    bne fl_default
    lsrs r0, r0, #8
    lsr r0, r1, r0
    bx lr
fl_default:
    movs r0, #0
    bx lr

@ pv_src(r0 position index 0..3) -> r0 its source 0..3 (out of range: 0, Off). Uses r1, r2.
pv_src:
    adr r1, pv_ids
    ldrb r2, [r1, #O_CFG]
    lsls r2, r2, #31                @ CFG_OVER
    beq src_setting
    add r1, r0
    ldrb r0, [r1, #O_OVER]
    b src_range
src_setting:
    ldrh r0, [r1, r0, lsl #1]       @ the setting's field (pv_ids is the data's first field)
    push {r3, lr}                   @ (r3: the stack stays 8-byte aligned)
    bl pv_field
    and r0, r0, #SRC_MASK           @ (every value of the field is a source)
    pop {r3, pc}
src_range:
    cmp r0, #SOURCES
    it hs
    movhs r0, #0
    bx lr

@ pv_round(r0 float bits) -> r0 k = round(v * 255), 0..255 (negative and NaN: 0): a cab's report, never scaled.
@ pv_scale(r0 float bits, r1 tenths 1..10) -> r0 k = floor(min(v, 1.0) * (25.5 * tenths) + 0.5) (the factor exact,
@ the product and the sum rounded to nearest in single precision), 0..255 (negative and NaN: 0). Uses s0-s2.
pv_round:
    movs r1, #MAX_STEPS
pv_scale:
    vmov s0, r0
    vmov.f32 s2, #1.0
    vcmp.f32 s0, s2
    vmrs APSR_nzcv, fpscr
    it gt                           @ NaN is unordered: not greater, stays NaN (0 below)
    vmovgt.f32 s0, s2               @ past full travel: full travel
    vmov s1, r1
    vcvt.f32.u32 s1, s1
    ldr r0, =F25_5
    vmov s2, r0
    vmul.f32 s1, s1, s2
    vmul.f32 s0, s0, s1
    vmov.f32 s1, #0.5
    vadd.f32 s0, s0, s1
    vcvt.u32.f32 s0, s0             @ toward zero, saturating
    vmov r0, s0
    cmp r0, #255
    it hi
    movhi r0, #255
    bx lr

@ pv_max -> r0 Max Volume in tenths, 1..10: the value of the setting in pv_maxid plus 1; no setting, or a value out
@ of 0..9, is 10 (100 %). Uses r1, r2.
pv_max:
    push {r3, lr}
    adr r1, pv_ids
    ldrh r0, [r1, #O_MAXID]
    bl pv_field
    and r0, r0, #MAX_MASK
    eor r0, r0, #MAX_STEPS - 1      @ stored XOR the default
    adds r0, #1
    cmp r0, #MAX_STEPS
    it hi
    movhi r0, #MAX_STEPS
    pop {r3, pc}

@ pv_lock / pv_unlock: the store mutex (recursive), through the stock veneers (r0 = &mutex). Uses r0-r3, r12 as the
@ stock routines do.
pv_lock:
    ldr r3, =LOCK
    b lk_call
pv_unlock:
    ldr r3, =UNLOCK
lk_call:
    ldr r0, =MUTEX
    bx r3

    .ltorg
    .align 2

@ The module's data (the build writes pv_ids, pv_maxid, pv_cal, pv_holdn and pv_quiet; the rest starts as here). The
@ byte fields the code uses most sit below offset 32, where a byte load or store has a 16-bit encoding.
pv_ids:
    .hword 0, 0, 0, 0               @ the Vol Source field per chain position 1..4: pack word ID | lsb << 8 (0: none, Off)
pv_known:
    .byte 0xff, 0xff, 0xff, 0xff    @ each position's volume k as last reported or sent (0xff unknown)
pv_grp:
    .byte 0xff, 0xff, 0xff, 0xff    @ each source's level k (0xff none yet; entry 0, Off, unused)
pv_due:
    .byte 0, 0, 0, 0                @ per position: the pv_now at which its answer is due (valid with its pv_aset bit)
pv_holdn:
    .byte 5, 3, 3, 0                @ per pedal 0..2: ticks a value is held before it moves its source (the build writes it)
pv_kset:
    .byte 0                         @ bit i: pv_known[i] holds a volume
pv_gset:
    .byte 0                         @ bit s: pv_grp[s] holds a level
pv_pres:
    .byte 0                         @ bit i: a Powercab was present at position i at the last topology event
pv_hset:
    .byte 0                         @ bit p: pedal p holds a value in pv_hold
pv_sset:
    .byte 0                         @ bit p: pv_snap holds pedal p's range
pv_aset:
    .byte 0                         @ bit i: position i has an answer pending
pv_now:
    .byte 0                         @ the answers' clock: scan ticks counted while anything is pending or held
pv_cfg:
    .byte 0                         @ bit 0: sources from pv_over; bit 1: off
pv_cnt:
    .word 0, 0, 0, 0, 0             @ reports, source events, sends, de-duplicated, gated
pv_maxid:
    .hword 0                        @ the Max Volume field, likewise (0: none, 100 %)
pv_cal:
    .hword 350, 350, 350            @ per pedal 0..2: raw EXP travel (max - min) before it counts (the build writes it)
pv_vmax:
    .byte 255                       @ the highest k sent
pv_reg:
    .byte 0                         @ 1 while the listeners are registered
pv_low:
    .byte 20                        @ the loudest k that still picks a pedal up when its source has no level (8 %)
pv_quiet:
    .byte 20                        @ quiet ticks before a cab's answer goes out (the build writes it)
pv_over:
    .byte 0, 0, 0, 0                @ the source per chain position when pv_cfg bit 0 is set
pv_snap:
    .word 0, 0, 0, 0, 0, 0          @ per pedal 0..2: min raw, max raw at its previous event past the travel test
pv_base:
    .word 0, 0, 0                   @ per pedal 0..2: the span (max - min raw) it was last picked up in (0: not)
pv_hold:
    .byte 0, 0, 0, 0, 0, 0          @ per pedal 0..2: the held k, then the ticks it has been held
    .hword 0
pv_lexp:                            @ the EXP listener's record
    .space 8                        @ list links (the list's own)
    .word 0                         @ handler, written by pv_init
    .word 0                         @ ctx
    .byte 6                         @ class 6: EXP pedals
    .space 11                       @ name (ui_addListener writes 8 bytes)
pv_ltick:                           @ the tick listener's record
    .space 8
    .word 0
    .word 0
    .byte 3                         @ class 3: the scan pass's tick
    .space 11
pv_msg:
    .space 16                       @ the message being sent

.if (pv_cnt - pv_ids) != O_CNT || (pv_cal - pv_ids) != O_CAL
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_cfg - pv_ids) != O_CFG || (pv_vmax - pv_ids) != O_VMAX
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_over - pv_ids) != O_OVER || (pv_known - pv_ids) != O_KNOWN
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_grp - pv_ids) != O_GRP || (pv_msg - pv_ids) != O_MSG
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_kset - pv_ids) != O_KSET || (pv_gset - pv_ids) != O_GSET || (pv_pres - pv_ids) != O_PRES
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_reg - pv_ids) != O_REG || (pv_lexp - pv_ids) != O_LEXP
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_hset - pv_ids) != O_HSET || (pv_ltick - pv_ids) != O_LTICK || (pv_hold - pv_ids) != O_HOLD
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_base - pv_ids) != O_BASE || (pv_low - pv_ids) != O_LOW
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_holdn - pv_ids) != O_HOLDN || (pv_snap - pv_ids) != O_SNAP || (pv_sset - pv_ids) != O_SSET
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_maxid - pv_ids) != O_MAXID
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_due - pv_ids) != O_DUE || (pv_aset - pv_ids) != O_ASET
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_now - pv_ids) != O_NOW || (pv_quiet - pv_ids) != O_QUIET
.error "the data layout moved: update the O_ offsets"
.endif
.if (pv_ltick - pv_lexp) != 0x1c || ((pv_lexp - pv_ids) & 3) != 0 || ((pv_grp - pv_ids) & 3) != 0
.error "listener records: 0x1c bytes each, word aligned; pv_grp word aligned (pv_fini clears it as a word)"
.endif
