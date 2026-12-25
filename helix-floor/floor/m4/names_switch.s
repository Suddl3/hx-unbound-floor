@ The model names' switch (names_switch.py; docs/NAMES_TOGGLE.md): Line 6's names back into the main program's tables, at
@ boot, when the setting names.shown says Helix. The image has the names list's (Real Gear, the default): then it writes
@ nothing.
@
@ nm_boot stands in the boot's own order (app_init2, 0x2809329a: the settings are loaded, the app's screens are not built
@ yet), in place of a call of 0x2810f230 (bx lr in this firmware), so no task has read or copied a name. It runs once a
@ boot; nothing runs later. In: nothing. Keeps r4..r11 (r4 is live there); r0..r3 and r12 as a call's.
@
@ The build (names_switch.py) fills nm_word..nm_count in and puts nm_count records {u32 the field's address, u16 its
@ name's offset in the strings, u16 the field's size} at nm_tab, then the strings (each NUL ended). A field gets its
@ string and zeros up to its size (a string as long as the field: no NUL), so it is byte for byte the stock one.
@
@ The identify reply's table (unbound_info.s, found through its word ui_tabp) says "real" while the list's names are
@ shown: with Helix the word becomes "helx" in place, only when "real" is where the build says (nm_off).
@
@ Assemble: python names_switch.py --assemble (writes names_switch.bin and .json)

.syntax unified
.cpu cortex-m4
.thumb
.text

.equ NM_REST, 0x2810f231                @ the call it stands in for (bx lr)
.equ W_REAL, 0x6c616572                 @ "real"
.equ W_HELIX, 0x786c6568                @ "helx"

.global nm_boot
.thumb_func
nm_boot:
    push {r4, r5, r6, lr}
    ldr r0, nm_word
    ldr r0, [r0]
    ldr r1, nm_mask
    ands r0, r1
    ldr r1, nm_helix
    movs r3, #1                         @ nm_state: Real Gear (the default, and any word that is not a pack word)
    cmp r0, r1
    bne 9f
    adr.w r4, nm_tab
    ldr r5, nm_count
    add.w r6, r4, r5, lsl #3            @ the strings
1:  ldr r0, [r4], #4                    @ a field
    ldrh r1, [r4], #2
    ldrh r2, [r4], #2
    add r1, r6
2:  ldrb r3, [r1]
    strb r3, [r0], #1
    cbz r3, 3f                          @ (its NUL: it stays there, zeros to the end)
    adds r1, #1
3:  subs r2, #1
    bne 2b
    subs r5, #1
    bne 1b
    ldr r0, nm_tabp                     @ the identify table, as the info module reads it
    ldr r0, [r0]
    ldr r1, nm_off
    add r0, r1
    ldr r1, [r0]
    ldr r2, =W_REAL
    cmp r1, r2
    itt eq
    ldreq r2, =W_HELIX
    streq r2, [r0]
    movs r3, #2                         @ nm_state: Helix
9:  adr.w r0, nm_state
    str r3, [r0]
    pop {r4, r5, r6, lr}
    ldr pc, =NM_REST
    .pool

.balign 4
nm_word:  .word 0                       @ the setting's pack word (its record's value)
nm_mask:  .word 0                       @ the pack word's magic and the setting's bit
nm_helix: .word 0                       @ ... as they are with Helix set
nm_state: .word 0                       @ 0 not run yet, 1 Real Gear shown, 2 Helix shown (to look at; no code reads it)
nm_tabp:  .word 0                       @ the info module's word ui_tabp
nm_off:   .word 0                       @ "real" in its table
nm_count: .word 0                       @ the records at nm_tab
nm_tab:
