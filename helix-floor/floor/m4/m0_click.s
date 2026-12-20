@ The metronome's click engine on the audio core (m0_click.py builds it; DATA and STOCK_TX come from it).
@ The I2S interrupt calls click_tx in place of the stock tx word callback, with r0 = the USB audio context, once a slot
@ word (8 slots a frame). click_tx calls the stock callback with r0 kept and gets the word to send. While on, it adds
@ the click to USB 1/2 playback (slots 0/1, saturating) and sends its own copy; slot 0 keeps the frame marker (bit 0).
@ Off, and in slots 2..7, the stock word goes out as it is. One frame a slot 0: a new restart counter starts a beat now,
@ and a beat starts when the count reaches period (a new period counts from the last beat). Cortex-M0: no divide.
        .syntax unified
        .cpu cortex-m0
        .thumb
        .text

        .equ ON, 0              @ the control block, host-written
        .equ PERIOD, 4          @ frames a beat
        .equ ACCENT, 8          @ beats a bar; 0/1: no downbeat
        .equ LEVEL, 12          @ a right shift of the burst
        .equ RESTART, 16        @ a counter: a change restarts the beat and the bar
        .equ COUNT, 20          @ the state: frames since the beat started
        .equ BEAT, 24           @ the beat in the bar (0 = the downbeat), the next one's
        .equ TAB, 28            @ the sound playing: the address of its slot (SND_N or one of BEATS)
        .equ SLOT, 32           @ the next word's slot
        .equ OUT, 36            @ the word sent
        .equ SEEN, 40           @ the restart counter last seen
        .equ SMP, 44            @ this frame's click, for slot 1
        .equ SND_N, 48          @ the sound slots, each {address of its int16 mono 48 kHz samples (anywhere the core
        .equ BEATS, 56          @ reads), their count}: a beat's when there is no bar, then beat n's of the bar (n < 12)
        .equ NBEATS, 12

        .global click_tx
        .thumb_func
click_tx:
        push {r3, r4, r5, lr}       @ (r3: the stack stays 8-byte aligned)
        ldr r3, =STOCK_TX
        blx r3                  @ r0 (the context) as the interrupt gave it; -> r0 = the stock word's address
        ldr r4, =DATA
        ldr r1, [r0]
        ldr r2, [r4, #SLOT]
        lsls r3, r1, #31
        beq 1f
        movs r2, #0             @ the marker: slot 0
1:      adds r3, r2, #1
        movs r5, #7
        ands r3, r5
        str r3, [r4, #SLOT]
        ldr r3, [r4, #ON]
        cmp r3, #0
        beq 9f                  @ off: the stock word
        cmp r2, #1
        bhi 9f                  @ slots 2..7: the stock word
        beq 7f                  @ slot 1: this frame's click
        @ slot 0: a frame
        ldr r3, [r4, #RESTART]
        ldr r5, [r4, #SEEN]
        cmp r3, r5
        beq 2f
        str r3, [r4, #SEEN]
        movs r3, #0
        str r3, [r4, #COUNT]    @ a beat now, the bar's first
        str r3, [r4, #BEAT]
2:      ldr r5, [r4, #COUNT]
        ldr r3, [r4, #PERIOD]
        cmp r5, r3
        blo 3f
        movs r5, #0             @ the beat's frames are done (or the new period is shorter): a beat now
3:      adds r3, r5, #1
        str r3, [r4, #COUNT]
        cmp r5, #0
        bne 5f
        @ a beat starts: its slot in the bar when the bar has 2 or more (beats past the table: SND_N)
        ldr r0, [r4, #BEAT]
        ldr r3, [r4, #ACCENT]
        movs r2, r4
        adds r2, #SND_N
        cmp r3, #2
        blo 4f
        cmp r0, #NBEATS
        bhs 4f
        lsls r2, r0, #3
        adds r2, r4
        adds r2, #BEATS
4:      str r2, [r4, #TAB]
        adds r0, #1
        cmp r0, r3
        blo 41f
        movs r0, #0
41:     str r0, [r4, #BEAT]
5:      ldr r3, [r4, #TAB]      @ the click: the sound's sample at count, silence past its end
        ldr r2, [r3, #4]
        cmp r5, r2
        movs r2, #0             @ (C kept)
        bhs 6f
        ldr r3, [r3]
        lsls r5, #1
        ldrsh r2, [r3, r5]
        ldr r3, [r4, #LEVEL]
        asrs r2, r3
        lsls r2, #16
6:      str r2, [r4, #SMP]
7:      ldr r2, [r4, #SMP]
        adds r1, r2
        bvc 8f
        asrs r1, r1, #31        @ overflowed: the wrapped sign's opposite, full scale
        lsls r1, #8
        movs r3, #128
        lsls r3, #24
        eors r1, r3
8:      ldr r3, [r4, #SLOT]
        cmp r3, #1              @ (the next slot is 1: this is slot 0)
        bne 81f
        orrs r1, r3             @ the marker
81:     str r1, [r4, #OUT]
        movs r0, r4
        adds r0, #OUT
9:      pop {r3, r4, r5, pc}
        .pool
