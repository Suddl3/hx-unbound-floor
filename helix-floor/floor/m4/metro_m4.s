@ Metronome, M4 side, part 1 of the module (metronome.py): follows the Floor's tempo and TAP for the audio core's click
@ engine (m0_click).
@
@ metro_data: ctl (the engine's control block, a data word), follow (the tick and the tap hook act), mute (In Tuner
@   Mute), last (the last period written, 0: none), writes, taps, muted, saved, bpm, ticks, bad, tap_call (the call
@   tapTempo_onTap makes at +4, Thumb; metro_core's mc_init decodes it from the image's own bytes). metro_core writes
@   follow, mute and last, sets saved while muted (engine_on), and clears muted and saved when it removes the follower;
@   otherwise the tick writes muted and saved.
@ metro_tick() (called by metro_core's tick, after APP_STARTED), while following:
@   - the tempo the core runs at, read as the TAP strip's tempo notification reads it (0x280b3e58):
@     0x2813aefc(current_preset(), out) -> 0 and {u8 tag 3; f32 BPM} (the core's global or preset BPM by its own
@     source flag, under its lock);
@   - period = round(2,880,000 / BPM) frames (48 kHz x 60), integer only (BPM x 1024 from the float's bits, udiv),
@     written as one word to ctl + C_PERIOD only when it differs from the last one written; a failed read, a tag other
@     than 3 or a BPM outside 20..300 (or NaN, inf) writes nothing;
@   - In Tuner Mute: the tuner open (TUNER_NODE bit 0) saves ctl + C_ON and writes 0; closed again (or Mute cleared, or
@     follow cleared) puts the saved value back.
@ metro_tap: the tap hook. tapTempo_onTap's first 8 bytes are `ldr.w pc, [pc]` + &metro_tap (written once at boot by
@   mc_init): it adds one to ctl + C_RESTART (the click restarts the beat and the bar) when following, then runs the
@   two instructions it replaced (TAP_H0, TAP_H1: the image's own halfwords, given by the build), the call at +4 as an
@   absolute call to tap_call, and rejoins at TAP_BACK with r0..r3 as stock's. Not following: the same, nothing counted.
@ Built by metronome.py with C_* (the engine's offsets), CTL, TAP_H0, TAP_H1 and TAP_BACK. Tests: test_metro_m4.py.
.syntax unified
.thumb
.text

.equ CUR_PRESET, 0x28114a1d         @ current_preset()
.equ CORE_BPM, 0x2813aefd           @ (current_preset(), out5 {u8 tag 3; f32}) -> 0: the tempo the core runs at
.equ BPM_LO, 20 * 1024
.equ BPM_HI, 300 * 1024
.equ FRAMES_1024, 2880000 * 1024    @ fits 32 bits: 2,949,120,000
.equ TUNER_NODE, 0x28175340         @ tuner layer node: bit 0 while the tuner is shown

.equ D_CTL, 0
.equ D_FOLLOW, 4
.equ D_MUTE, 8
.equ D_LAST, 12                     @ the last period written (0: none)
.equ D_WRITES, 16
.equ D_TAPS, 20
.equ D_MUTED, 24
.equ D_SAVED, 28
.equ D_BPM, 32                      @ the last BPM read (f32 bits)
.equ D_TICKS, 36
.equ D_BAD, 40
.equ D_TAP_CALL, 44

.global metro_tick
.thumb_func
metro_tick:                         @ () -> 0
    push {r4, r5, r6, r7, lr}
    sub sp, #12                     @ the tempo's out (5 B at sp+3); keeps sp 8-aligned
    ldr r4, =metro_data
    ldr r5, [r4, #D_CTL]
    ldr r0, [r4, #D_TICKS]
    adds r0, #1
    str r0, [r4, #D_TICKS]
    ldr r6, [r4, #D_FOLLOW]
    movs r0, #0                     @ r0: muted now
    cbz r6, k_mute                  @ not following: never muted
    ldr r1, [r4, #D_MUTE]
    cbz r1, k_mute
    ldr r1, =TUNER_NODE
    ldr r1, [r1]
    and r0, r1, #1
k_mute:
    ldr r1, [r4, #D_MUTED]
    cmp r0, r1
    beq k_tempo
    str r0, [r4, #D_MUTED]
    cbz r0, k_unmute
    ldr r1, [r5, #C_ON]
    str r1, [r4, #D_SAVED]
    movs r1, #0
    str r1, [r5, #C_ON]
    b k_tempo
k_unmute:
    ldr r1, [r4, #D_SAVED]
    str r1, [r5, #C_ON]
k_tempo:
    cbz r6, k_ret
    ldr r3, =CUR_PRESET
    blx r3
    add r1, sp, #3                  @ out: tag at sp+3, the f32 at sp+4 (aligned)
    ldr r3, =CORE_BPM
    blx r3
    cmp r0, #0
    bne k_bad
    ldrb r0, [sp, #3]
    cmp r0, #3
    bne k_bad
    ldr r0, [sp, #4]
    str r0, [r4, #D_BPM]
    lsrs r1, r0, #23                @ sign and exponent
    subs r1, #131                   @ e - 4: 0..4 for 16..511 (a sign, NaN, inf, 0 or a denormal: out)
    cmp r1, #4
    bhi k_bad
    ubfx r2, r0, #0, #23
    orr r2, r2, #0x800000           @ the mantissa, 1.23
    rsb r1, r1, #9                  @ 13 - e
    lsrs r2, r2, r1                 @ BPM x 1024
    ldr r1, =BPM_LO
    cmp r2, r1
    blo k_bad
    ldr r1, =BPM_HI
    cmp r2, r1
    bhi k_bad
    ldr r0, =FRAMES_1024
    add r0, r0, r2, lsr #1
    udiv r0, r0, r2                 @ round(2,880,000 / BPM)
    ldr r1, [r4, #D_LAST]
    cmp r0, r1
    beq k_ret
    str r0, [r5, #C_PERIOD]         @ one word
    str r0, [r4, #D_LAST]
    ldr r0, [r4, #D_WRITES]
    adds r0, #1
    str r0, [r4, #D_WRITES]
    b k_ret
k_bad:
    ldr r0, [r4, #D_BAD]
    adds r0, #1
    str r0, [r4, #D_BAD]
k_ret:
    movs r0, #0
    add sp, #12
    pop {r4, r5, r6, r7, pc}

.global metro_tap
.thumb_func
metro_tap:                          @ entered by ldr.w pc from tapTempo_onTap: stock's registers, lr = its caller
    push {r0, r1, r2, r3}
    ldr r0, =metro_data
    ldr r1, [r0, #D_FOLLOW]
    cbz r1, p_stock
    ldr r1, [r0, #D_TAPS]
    adds r1, #1
    str r1, [r0, #D_TAPS]
    ldr r0, [r0, #D_CTL]
    ldr r1, [r0, #C_RESTART]
    adds r1, #1
    str r1, [r0, #C_RESTART]        @ one word: the click restarts the beat and the bar
p_stock:
    pop {r0, r1, r2, r3}
    .hword TAP_H0                   @ the image's first two instructions (position independent; test_metro_m4.py)
    .hword TAP_H1
    ldr.w ip, p_call
    ldr.w ip, [ip]                  @ metro_data's tap_call: the image's call at +4, as an absolute call
    blx ip
    ldr.w pc, p_back                @ r0 = the call's result, as at TAP_BACK
.balign 4
p_call:
    .word metro_data + D_TAP_CALL
p_back:
    .word TAP_BACK

.pool
.balign 4
.global metro_data
metro_data:
    .word CTL, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0   @ ctl, follow, mute, last, writes, taps, muted, saved, bpm, ticks, bad,
                                                @ tap_call
