@ capture_pick.s: the Floor picks a NAM capture's picture by itself, from the capture slot's name (NAM_CAPTURE_PICK=1,
@ capture_pick.py; the design is docs/CAPTURE_PICK.md).
@
@ Two sites in m4/focus_emmc.s call it, where a NAM block's capture slot is looked up in a slot table:
@ - cp_img: fe_img (Focus View). r0 the capture slot - 1 (0..127, checked), r9 the model's picture: r9 becomes the capture's
@   picture when there is one (a link, or a pick), else it stays.
@ - cp_icon: fe_hook (the chain icons). r0 the capture slot - 1, r6 the icon store's RAM copy (TBL): r10 becomes the capture's
@   icon, 0xffff none (fh_pic checks it against the icon count).
@ Both may change r0-r3 and r12, as the slot table lookups they replace did.
@
@ cp_pick: the slot's link (the slot table's entry, written by the editor's look) wins when it was made for the capture in the
@ slot now: its guard (u32 at the rules area + 512 + 4 x slot) is 0 (a link made without a name) or the hash of the slot's
@ name. Otherwise the slot's name picks: the rules area's keyword rows (the editor's rules, compiled by auto/capture_rules.py),
@ else a generic picture by the name's hash. The pick is kept per slot with the name's hash (PCACHE), so a paint only hashes
@ the name (at most 63 bytes) unless the slot's capture changed.
@ The name is the User IR table's (the NAM captures are User IRs): slot s at IRNAME + 112 (s - 1), NUL-terminated, the one
@ the block title shows (0x2809b92c returns IRNAME - 8 + 112 i; the title copies at most 63 bytes). Read as it is, without the
@ table's lock: a name torn by an import in the same moment gives one wrong pick, kept until the name's hash changes again.
@
@ The rules area (auto/capture_rules.py; docs/PICTURE_STORE.md "Capture rules"): CR_SECS sectors at CR_SEC, read once into
@ CRB at the first call and checked (magic, format, sizes); no area or a bad one: the links only, as before.
@   +0 "HXCR", +4 u16 format 1, +6 u16 sectors in use, +8 u16 P choices, +10 u16 G generic choices
@   +512 u32 guard[128] by capture slot
@   +1024 {u16 picture, u16 icon}[P] by choice, then u16 generic[G] (choices), then the rows:
@   row: +0 u8 size (even, 0 = the end), +1 u8 the keyword's length L, +2 u8 flags (1: the keyword ends in a digit, so a digit
@        may not follow; else a letter may not follow. 2: a cab cue: a match marks the name as a cab's and picks nothing),
@        +3 i8 score, +4 i8 score with a cab cue, +5 0, +6 u16 choice, +8 the keyword (lowercase; '#' = any digit)
@ The name is read twice, as the editor's capture_icons._words does: lowercase, every run of characters other than a-z 0-9 . +
@ one space, a space before and after, and in the first text a space before an uppercase letter that follows a lowercase one.
@ A row matches where its keyword starts after a character that is not a-z 0-9 and its tail rule holds, in either text.
@ Rows are read in order: the cue rows first, then the keywords; the highest score wins, the first of equal ones.
@ Position independent (its own words by adr, the firmware's by absolute address).
.syntax unified
.thumb
.text
.equ IRNAME, 0x2818f8c8             @ the User IR table's first name (slot 1)
.equ IRSTEP, 112                    @ the table's step
.equ NAME_MAX, 63
.equ READ, 0x1000504d               @ (buffer, sector, count) -> < 0 on error (the card's mutex taken inside)
.equ MEMSET, 0x28155f35
.equ HDR, 0x29900000                @ m4/focus_emmc.s: the picture store header's RAM copy (+6 u16 pictures, +1792 u16 slot table)
.equ FNAM_TAB, 1792
.equ NAM_TAB, 1920                  @ the icon store header's slot table (fe_hook's r6)
.equ CR_SEC, 0x45ffb0               @ the rules area: 64 sectors just below the manifest (0x45fff0)
.equ CR_SECS, 64
.equ CRB, 0x29908000                @ its RAM copy: free SDRAM up to focus_emmc.s CACHE (0x29910000)
.equ MAGICCR, 0x52435848            @ "HXCR"
.equ GUARDS, 512
.equ CHOICES, 1024
.equ PCACHE, 0x29906000             @ the picks: {u32 the name's hash, u32 the choice} by capture slot (1 KB)
.equ TXT, 0x29906400                @ the name's two texts (128 B each)
.equ TXT2, 0x29906480
.equ FNV_BASIS, 0x811c9dc5
.equ FNV_PRIME, 0x01000193
.global cp_img, cp_icon

.thumb_func
cp_img:                             @ (offset 0: capture_pick.py IMG)
    push {r4, lr}
    ldr r1, =HDR + FNAM_TAB
    ldrh r1, [r1, r0, lsl #1]       @ the slot's link
    movs r2, #0                     @ the picture column
    bl cp_pick
    ldr r1, =HDR + 6
    ldrh r1, [r1]                   @ the pictures in the store
    cmp r0, r1
    it lo
    movlo r9, r0                    @ none (0xffff), or past the store: the model's own stays
    pop {r4, pc}

.org 0x20
.thumb_func
cp_icon:                            @ (offset 0x20: capture_pick.py ICON)
    push {r4, lr}
    add.w r1, r6, #NAM_TAB
    ldrh r1, [r1, r0, lsl #1]
    movs r2, #2                     @ the icon column
    bl cp_pick
    mov r10, r0
    pop {r4, pc}

@ cp_pick: r0 the capture slot - 1, r1 its link (0xffff none), r2 the column (0 picture, 2 icon) -> r0 the picture, 0xffff none
cp_pick:
    push {r4-r10, lr}               @ eight words: the firmware's calls stay 8-byte aligned
    mov r4, r0
    mov r5, r1
    mov r6, r2
    bl cr_load
    movs r8, r0
    beq cp_out                      @ no rules on the Floor: the link, as before
    ldr r9, =IRNAME
    movs r0, #IRSTEP
    mla r9, r4, r0, r9              @ the slot's name
    mov r0, r9
    bl cp_hash
    mov r7, r0                      @ its hash, 0: no name
    add.w r1, r8, #GUARDS
    ldr r1, [r1, r4, lsl #2]        @ the link's guard
    movw r0, #0xffff
    cmp r5, r0
    beq cp_auto
    cbz r1, cp_out                  @ a link made without a name: it wins, whatever the slot holds
    cmp r1, r7
    beq cp_out                      @ the link was made for the capture in the slot now
cp_auto:
    mov r5, r0                      @ 0xffff
    cbz r7, cp_out                  @ no capture name: none
    ldr r10, =PCACHE
    add.w r10, r10, r4, lsl #3
    ldr r0, [r10]
    cmp r0, r7
    beq cp_have                     @ picked before, for the same name
    mov r0, r9
    mov r1, r8
    mov r2, r7
    bl cp_match
    strd r7, r0, [r10]
    b cp_k
cp_have:
    ldr r0, [r10, #4]
cp_k:
    ldrh r1, [r8, #8]               @ P
    cmp r0, r1
    bhs cp_out                      @ none
    add.w r1, r8, #CHOICES
    add.w r1, r1, r0, lsl #2
    ldrh r5, [r1, r6]
cp_out:
    mov r0, r5
    pop {r4-r10, pc}

@ cp_hash: r0 a name -> r0 its FNV-1a (its bytes to the NUL, at most NAME_MAX; 1 when that is 0), 0 for an empty name
cp_hash:
    ldrb r1, [r0]
    cbz r1, ch_none
    add.w r3, r0, #NAME_MAX
    ldr r1, =FNV_BASIS
    ldr r2, =FNV_PRIME
ch_loop:
    ldrb r12, [r0], #1
    cmp r12, #0
    beq ch_end
    eor r1, r1, r12
    mul r1, r1, r2
    cmp r0, r3
    bne ch_loop
ch_end:
    cmp r1, #0
    it eq
    moveq r1, #1
    mov r0, r1
    bx lr
ch_none:
    movs r0, #0
    bx lr

@ cr_load: -> r0 CRB, 0 when there are no rules. The area is read at the first call and checked; a failed read or a bad area
@ stays "none" until a restart (as the stores' headers do).
cr_load:
    push {r4, lr}
    adr.w r12, cr_state
    ldr r0, [r12]
    cmp r0, #1
    beq cl_yes
    bhi cl_no                       @ 2: none
    ldr r0, =CRB                    @ 0: the first call reads it
    ldr r1, =CR_SEC
    movs r2, #CR_SECS
    ldr r3, =READ
    blx r3
    ldr r4, =CRB
    cmp r0, #0
    blt cl_bad
    ldr r1, [r4]
    ldr r2, =MAGICCR
    cmp r1, r2
    bne cl_bad
    ldrh r1, [r4, #4]
    cmp r1, #1                      @ format
    bne cl_bad
    ldrh r1, [r4, #6]
    cmp r1, #CR_SECS                @ sectors in use
    bhi cl_bad
    ldrh r1, [r4, #8]
    cmp r1, #1024                   @ P: the choices end by +5120
    bhi cl_bad
    ldrh r1, [r4, #10]
    cmp r1, #256                    @ G
    bhi cl_bad
    ldr r0, =PCACHE                 @ no picks yet (a name's hash is never 0)
    movs r1, #0
    mov.w r2, #1024
    ldr r3, =MEMSET
    blx r3
    movs r0, #1
    b cl_set
cl_bad:
    movs r0, #2
cl_set:
    adr.w r12, cr_state
    str r0, [r12]
    cmp r0, #1
    bne cl_no
cl_yes:
    ldr r0, =CRB
    pop {r4, pc}
cl_no:
    movs r0, #0
    pop {r4, pc}

@ cp_match: r0 the name, r1 the rules (CRB), r2 the name's hash -> r0 the choice, 0xffff none
cp_match:
    push {r4-r11, lr}
    sub sp, #12                     @ [sp] a cab cue seen, [sp, #4] the area's end
    mov r10, r1
    mov r11, r2
    mov r9, r0
    ldr r1, =TXT
    movs r2, #1
    bl cp_norm                      @ the camel-split text
    mov r7, r0                      @ r7 its trailing space
    mov r0, r9
    ldr r1, =TXT2
    movs r2, #0
    bl cp_norm                      @ the plain one
    mov r8, r0
    ldrh r0, [r10, #8]              @ P
    ldrh r1, [r10, #10]             @ G
    add.w r9, r10, #CHOICES
    add.w r9, r9, r0, lsl #2        @ r9 the generic choices
    add.w r4, r9, r1, lsl #1        @ r4 the first row
    mvn r5, #255                    @ r5 the best score so far: below any row's (-256)
    movw r6, #0xffff                @ r6 its choice
    movs r0, #0
    str r0, [sp]
    ldrh r0, [r10, #6]
    add.w r0, r10, r0, lsl #9
    str r0, [sp, #4]
cm_row:
    ldrb r3, [r4]                   @ the row's size, 0: the end
    cmp r3, #0
    beq cm_done
    add r0, r4, r3
    ldr r1, [sp, #4]
    cmp r0, r1
    bhi cm_done                     @ past the area
    ldrb r3, [r4, #1]               @ L
    adds r0, r3, #8
    ldrb r1, [r4]
    cmp r0, r1
    bhi cm_done                     @ a row shorter than its keyword: a bad area
    cbz r3, cm_next
    ldrb r12, [r4, #2]
    and r12, r12, #1                @ the tail rule
    ldr r0, =TXT
    mov r1, r7
    add.w r2, r4, #8
    bl cp_find
    cbnz r0, cm_hit
    ldr r0, =TXT2
    mov r1, r8
    bl cp_find
    cbz r0, cm_next
cm_hit:
    ldrb r0, [r4, #2]
    tst r0, #2
    beq cm_score
    movs r0, #1
    str r0, [sp]                    @ a cab cue
    b cm_next
cm_score:
    ldr r0, [sp]
    cmp r0, #0
    ite eq
    ldrsbeq.w r0, [r4, #3]
    ldrsbne.w r0, [r4, #4]
    cmp r0, r5
    ble cm_next                     @ not above the best: the first of equal scores stays
    mov r5, r0
    ldrh r6, [r4, #6]
cm_next:
    ldrb r3, [r4]
    add r4, r3
    b cm_row
cm_done:
    movw r0, #0xffff
    cmp r6, r0
    bne cm_out
    ldrh r1, [r10, #10]             @ no keyword: a generic choice, by the name's hash
    cbz r1, cm_out
    udiv r2, r11, r1
    mls r2, r2, r1, r11
    ldrh r6, [r9, r2, lsl #1]
cm_out:
    mov r0, r6
    add sp, #12
    pop {r4-r11, pc}

@ cp_find: r0 a text (its leading space), r1 its trailing space, r2 a keyword, r3 its length, r12 1: it ends in a digit
@ -> r0 1 found, 0 not. Keeps r1-r3, r12.
cp_find:
    push {r4-r7}
    adds r0, #1
cf_pos:
    adds r4, r0, r3                 @ the character after the keyword here
    cmp r4, r1
    bhi cf_no
    ldrb r5, [r0, #-1]              @ the one before must not be a-z 0-9
    sub r6, r5, #'a'
    cmp r6, #25
    bls cf_next
    sub r6, r5, #'0'
    cmp r6, #9
    bls cf_next
    movs r6, #0
cf_ch:
    ldrb r5, [r2, r6]
    ldrb r7, [r0, r6]
    cmp r5, #'#'
    bne cf_lit
    subs r7, #'0'                   @ '#': any digit
    cmp r7, #9
    bhi cf_next
    b cf_ok
cf_lit:
    cmp r5, r7
    bne cf_next
cf_ok:
    adds r6, #1
    cmp r6, r3
    bne cf_ch
    ldrb r5, [r4]
    sub r6, r5, #'0'
    cmp r6, #9
    bls cf_dig
    sub r6, r5, #'a'
    cmp r6, #25
    bhi cf_yes
    cmp r12, #0                     @ a letter after: only a keyword that ends in a digit
    beq cf_next
    b cf_yes
cf_dig:
    cmp r12, #0                     @ a digit after: only a keyword that ends in a letter (or '.', '+', '#')
    bne cf_next
cf_yes:
    movs r0, #1
    pop {r4-r7}
    bx lr
cf_next:
    adds r0, #1
    b cf_pos
cf_no:
    movs r0, #0
    pop {r4-r7}
    bx lr

@ cp_norm: r0 the name, r1 where its text goes, r2 1: split camel case -> r0 the text's trailing space
cp_norm:
    push {r4-r6, lr}
    add.w r6, r0, #NAME_MAX
    movs r3, #' '
    strb r3, [r1], #1
    movs r5, #0                     @ the name's last character was a lowercase letter
cn_loop:
    cmp r0, r6
    beq cn_end
    ldrb r3, [r0], #1
    cbz r3, cn_end
    sub r4, r3, #'A'
    cmp r4, #25
    bhi cn_low
    ands r4, r5, r2                 @ an uppercase letter after a lowercase one, camel split: a space first
    it ne
    blne cn_space
    adds r3, #32
    movs r5, #0
    b cn_put
cn_low:
    sub r4, r3, #'a'
    cmp r4, #25
    ite ls
    movls r5, #1
    movhi r5, #0
    bls cn_put
    sub r4, r3, #'0'
    cmp r4, #9
    bls cn_put
    cmp r3, #'.'
    beq cn_put
    cmp r3, #'+'
    beq cn_put
    bl cn_space                     @ any other character: a space (one for a run)
    b cn_loop
cn_put:
    strb r3, [r1], #1
    b cn_loop
cn_end:
    bl cn_space
    subs r0, r1, #1
    pop {r4-r6, pc}
cn_space:                           @ a space at r1, unless the text already ends in one
    ldrb r4, [r1, #-1]
    cmp r4, #' '
    beq cs_ret
    movs r4, #' '
    strb r4, [r1], #1
cs_ret:
    bx lr

.ltorg
.balign 4
cr_state:
    .word 0                         @ the rules area: 0 not read yet, 1 ready, 2 none
