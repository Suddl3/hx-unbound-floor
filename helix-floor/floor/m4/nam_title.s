@ nam_title.s: the NAM Full block's inspector title shows the name of the captures store slot its Model selects, as the
@ stock title shows a User IR block's IR name (NAM_STORE_TITLE; nam_title.py writes the .equ lines in front).
@
@ Stock, for a User IR block (category 15, single): the inspector title builder (editInsp_buildTitle) reads the block's
@ IR index (knob 0) and copies the slot's IR name into the title buffer (r9), then shortens it with "..." while it does
@ not fit (from NAMED_JOIN on); an unused slot copies the stock empty-slot text instead (EMPTY_JOIN). The knob itself
@ shows the number. ir_title's caves send every other block on: caveA (site A) through its NON_IR exit literal,
@ caveB (site B, a knob was drawn) through its B_RET exit literal. The build points those two literals here; for any
@ block but the Full (preset id FULL_PID) both go on exactly as before. (The lite build, .if LITE: the caves take no preset
@ id and every block goes through here, the table entries (if_ktab, ir_filter's) being served: see the LITE paragraph.)
@
@ The names come from the store's name cache (SB + T_OFF: NCAP entries of T_ENTRY bytes, entry n - 1 for number n):
@ word 0 = 0x4E << 24 | gen << 8 | state (T_NAMED 1, T_EMPTY 2, T_NONAME 3; anything else: not read yet), then the
@ sanitised name, NUL-terminated. The store's command module writes it under IR mutex A (the entry's word cleared
@ first, its gen kept, the new word last); this reads it lock-free: the word, the name, the word again, and only an
@ unchanged word counts. No card access and no store call on this path.

@ NAM_STORE_LITE (LITE 1, m4/nam_title_lite.bin): the Lite blocks (A2 Lite 380, Lite 16 516, Lite 14 572, Pedal 768) take the
@ title as the Full does: ir_title's caves are built without their ids then (they reach NON_IR / B_RET), every id in
@ nt_pids is served, and the entry's state is its low two bits (the state byte also carries the kind and the layer
@ class: nam_store.TITLE_KIND_SHIFT / TITLE_CLASS_SHIFT). The title shows the name of the number the Model selects only
@ when that capture is of the block's kind and class (nt_km: the same {kind, class mask} as ir_filter's if_ktab), or when
@ the entry's places mask (nam_store.TITLE_MASK) holds a version of the block's own (as ir_filter's if_okn: a Lite block's
@ class c is place c + 1, a Pedal's place 4); a number of another kind or class with no such version (a Full block on a
@ Lite number, a Lite 14 on a Lite 16 number, a new Lite block that found no Lite and stayed on a Full number) shows the
@ stock empty-slot text, as an empty number does: the block plays nothing.
@
@ nt_title: site A (caveA's NON_IR exit). r6 = the block's descriptor (+1 its preset id, a word; +12 its category),
@ r5 = what the stock IR branch passes to PARAM_FN, r9 = the title buffer, sp = the title builder's frame. Only the
@ Full shown as an Amp block (category CAT_AMP, the one ir_title's caves take for the Lite), and only once the store's
@ boot init has written the state block (SB_MAGIC_V at TITLE - T_OFF, as AFB's want checks it); else NON_IR. The Model (knob 0)
@ read as the stock IR branch reads the IR index (q = {-2, 0} at sp + 0x38, the subcategory byte 0 at sp + 0x40,
@ CTX_FN, PARAM_FN(ctx, r5, q, sp + 0x18): the value is the word at sp + 0x19). Model 1..128 and its entry:
@ - named: the name into the title buffer, then NAMED_JOIN with r4 = 0 (the subcategory) and r8 = 0 (the stock name
@   lookup's result), as the stock IR branch reaches it;
@ - empty: EMPTY_JOIN with r4 = 0 (the stock empty-slot text, then the stock title code); the lite build: also a capture
@   (named or without a name) of another kind / class than the block's;
@ - anything else (not read yet, present without a name, rewritten while read, another Model value): NON_IR, the
@   model's own title, the buffer untouched.
nt_title:
    ldrb r3, [r6, #12]
    cmp r3, #CAT_AMP
    bne nt_stock
    ldr.w r3, [r6, #1]
.if LITE
    adr r2, nt_pids                 @ NAM_STORE_LITE: every block the store serves (Full, A2 Lite, Lite 16 / 14, Pedal)
nt_pl:
    ldr r12, [r2], #4
    cmp r12, #0
    beq nt_stock
    cmp r3, r12
    bne nt_pl
.else
    movw r2, #FULL_PID
    cmp r3, r2
    bne nt_stock
.endif
    ldr r1, =TITLE
    sub.w r1, r1, #T_OFF            @ the state block
    ldr r2, [r1]
    ldr r3, =SB_MAGIC_V
    cmp r2, r3
    bne nt_stock                    @ the store's init never ran: the cache is not this boot's
    mvn r2, #1
    movs r3, #0
    strd r2, r3, [sp, #0x38]
    strb.w r3, [sp, #0x40]
    ldr r3, =(CTX_FN | 1)
    blx r3
    ldr r12, =(PARAM_FN | 1)
    add r3, sp, #0x18
    mov r1, r5
    add r2, sp, #0x38
    blx r12
    ldrb.w r0, [sp, #0x1c]
    ldr r3, [sp, #0x18]
    lsls r0, r0, #24
    orr.w r0, r0, r3, lsr #8        @ the Model value
    subs r0, #1
    cmp r0, #(NCAP - 1)
    bhi nt_stock
    ldr r1, =TITLE
    add.w r0, r1, r0, lsl #T_SHIFT  @ its entry
    ldr r2, [r0]                    @ the word, first read
    lsrs r3, r2, #24
    cmp r3, #T_TAG
    bne nt_stock
.if LITE
    and r3, r2, #3                  @ the state byte's low bits: the kind and class above them are not the state
    cmp r3, #(T_EMPTY)
    beq nt_empty
    tst r3, #1
    beq nt_stock                    @ state 0 / another value: the model's own title
    ldr.w r1, [r6, #1]              @ a capture (named or without a name): of this block's kind and class? (lr is dead
    adr r12, nt_pids                @ since the call above, as in nt_stock's paths after it)
nt_kf:
    ldr r3, [r12], #4
    cmp r3, #0
    beq nt_stock                    @ (cbz no longer reaches it)
    cmp r3, r1
    bne nt_kf
    ldr r1, [r12, #KM_OFF]          @ the block's {kind - 1, class mask << 2} (nt_km - nt_pids - 4)
    ubfx r3, r2, #T_KSHIFT, #2
    and r12, r1, #3
    cmp r3, r12
    bne nt_ver                      @ another kind: a version of its own, or as an empty number
    ubfx r3, r2, #T_CSHIFT, #2
    adds r3, #2
    lsr.w r3, r1, r3                @ the class bit (class 3 reaches the mask's bit 3: never set)
    lsls r3, r3, #31
    bmi nt_kok
nt_ver:                             @ not of its kind and class: the number's places mask holds a version the block
    ldrb r3, [r0, #T_MASK]          @ plays (ir_filter's if_okn rule: a Lite block's class c is place c + 1, a Pedal's
    dmb sy                          @ place 4, a Full none yet) -> the number's name; else as an empty number
    ldr.w lr, [r0]
    cmp lr, r2
    bne nt_stock                    @ rewritten meanwhile: the mask is not that word's
    cmp r12, #2
    beq 1f
    cmp r12, #1
    bne nt_empty
    lsrs r3, r3, #1
    and.w r3, r3, r1, lsr #2
    cmp r3, #0
    beq nt_empty
    b nt_kok
1:  tst r3, #(1 << 4)
    beq nt_empty
nt_kok:
    and r3, r2, #3                  @ NAMED / NONAME again
.else
    uxtb r3, r2
.endif
    cmp r3, #T_EMPTY
    beq nt_empty
    cmp r3, #T_NAMED
    bne nt_stock
    sub sp, #(T_NAME + 4)           @ the name, copied below the frame first (sp stays 8-byte aligned)
    movs r1, #0
1:  adds r3, r0, r1
    ldrb r3, [r3, #4]
    strb r3, [sp, r1]
    cbz r3, 2f
    adds r1, #1
    cmp r1, #(T_NAME - 1)
    blo 1b
    movs r3, #0
    strb r3, [sp, r1]
2:  dmb sy
    ldr r3, [r0]                    @ the word, second read
    cmp r3, r2
    bne 3f
    movs r1, #0
4:  ldrb r3, [sp, r1]
    strb.w r3, [r9, r1]
    adds r1, #1
    cmp r3, #0
    bne 4b
    add sp, #(T_NAME + 4)
    movs r4, #0
    mov.w r8, #0
    ldr.w pc, nt_w_named
3:  add sp, #(T_NAME + 4)
nt_stock:
    ldr.w pc, nt_w_non_ir
nt_empty:
    movs r4, #0
    ldr.w pc, nt_w_empty

@ nt_knob: site B (caveB's B_RET exit), a knob value was drawn. r5 = the block's descriptor, [sp + 0xa4] = the drawn
@ parameter's index. The Full's Model (index 0) redraws the title (B_REDRAW, as the stock IR block's knob 0 does);
@ everything else returns (B_RET). The lite build (.if LITE): index 0 of any served block (the table's pids), in any
@ category, redraws (the Amp+Cab's index 0 too: one extra redraw, nt_title keeps that block's stock title).
nt_knob:
    ldr.w r3, [r5, #1]
.if LITE
    adr r2, nt_pids
nt_kl:
    ldr r12, [r2], #4
    cmp r12, #0
    beq 1f
    cmp r3, r12
    bne nt_kl
.else
    movw r2, #FULL_PID
    cmp r3, r2
    bne 1f
.endif
    ldr r3, [sp, #0xa4]
    cbnz r3, 1f
    ldr.w pc, nt_w_redraw
1:  ldr.w pc, nt_w_ret

.ltorg
.balign 4
.if LITE
nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, PID_PEDAL, 0     @ the preset ids the title serves (a word each)
nt_km:        .word KM_FULL, KM_A2, KM_L16, KM_L14, KM_PEDAL             @ each one's {kind - 1 | class mask << 2} (ir_filter.KTAB)
.endif
nt_w_named:   .word NAMED_JOIN | 1          @ the exits' targets (Thumb)
nt_w_non_ir:  .word NON_IR | 1
nt_w_empty:   .word EMPTY_JOIN | 1
nt_w_redraw:  .word B_REDRAW | 1
nt_w_ret:     .word B_RET | 1
