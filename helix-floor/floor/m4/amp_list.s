@ amp_list.s: the NAM amp list (env NAM_AMP_LIST=1, amp_list.py). Position independent; the build writes al_data.
@
@ The Amp > NAM folder (list (12, 2)) gets one entry per store number that holds a healthy capture, named
@ as the capture, then the block types as they are today. A number's capture is its name cache entry's (file n, or for a
@ number holding only versions its first OK version). The entry knows the number's versions (VERS_AT; the entry's places
@ mask, nam_store.TITLE_MASK): a Full (file n's; a Full stored as a version plays nowhere yet), its Lite versions, or without
@ those its Pedal version. Picking an entry inserts the first of them, the Full first, that the firmware takes there, and
@ sets the Model (parameter 0) to the entry's store number.
@ With the Auto marks (D_MGET, metro_preset.c; the build writes the words in one with the Version knob and its settings, 0
@ in another: everything below as above):
@   The list holds the numbers with a version no larger than Global Settings > Unbound "NAM List / Largest" (never less
@   than "Auto NAM / Largest" allows; Pedals always); VERS_AT then is every version of the number, its Pedal too. A
@   setting changed: written again at the next tick with the home view up and nothing waiting (al_again).
@   A pick for an empty place, a block of another kind or a NAM block on Auto takes the largest version Auto's setting
@   allows that the firmware takes, and the block is on Auto (mp_mark_set, for the type it became); none of those: the
@   largest the list's setting allows, fixed (mp_mark_clear). A NAM block that is not on Auto keeps its version where the
@   number has it; else the first the firmware takes of those the list's setting allows, a Pedal only with no Lite among
@   them, and it stays fixed (al_wants).
@   The availability pass asks for the same versions (al_fits).
@ The order: by group, then by store number. With the kind table (the icon store header's 128 bytes at 2176, one a
@ store number: 1 amp, 2 amp + cab, 3 pedal, 4 other, 0 not known; above 4 counts as 0): amps (1), amps with cab (2),
@ pedals (3: a NAM Pedal file with 0 too), then the rest (4, and 0). Without it (no store, a wrong magic, the NAM marker
@ 0, a failed read, or every byte 0): the Lite captures, then the Pedal captures, as before. Each entry of ours holds
@ its group at +0x27 (the name field's last byte, after the name's NUL: the names are 16 at most) with the table, 0
@ without: Look A's NAM tabs follow it.
@
@ al_init: the boot stub's last init word names it (it was afb_init / nc_init): it registers al_tick as a UI tick
@   listener (class 3, the UI scan task, about every 10 ms), then calls the init it replaced.
@ al_tick: until the list is written (al_state 0), after APP_STARTED, calls al_fill: 1 written or nothing to write,
@   2 the folder is not the build's (left alone), 0 not now (tries again next tick).
@ al_fill: only with the store's state block valid (FN6C), its name cache complete (TREADY 1), the home view shown and
@   the model list hidden, and the folder's words as the build left them (its pointer the build's array, its count
@   the visible block types), and the kind table read (al_kinds). Reads the name cache lock-free (word, name, word again: a change means not now), copies
@   the anchor item of the smallest of the number's versions into ITEMS (Lite 14, Lite 16, A2 Lite, Pedal, or A2
@   Full with no other: empty, damaged and unread numbers get none), writes the name cut to 16 characters at +0xe (the stock copies a model's
@   name for its rows with strncpy(17) and no NUL: a longer one runs into its stack; its own names are 16 at most), the
@   name cut to 25 into NAMES (26 B an entry, for Look A), and the store number at +0x29 with the tag at +0x2a /
@   +0x2b (the firmware writes only +0x28 and the word +0x2c). Then the visible block
@   types (copies of the build's own items), the pointer word, and the count word last. With no capture: nothing.
@   The build's own items (the boot scan's anchors) are never written.
@ al_kinds: once a boot, before the first fill: the icon store header's sectors 0..4 (KSECS) into KBUF with the
@   firmware's own eMMC read, under the card's mutex taken with a try (nam_afb's way: busy, not now; busy for KBOUND
@   ticks, about 5 s, no table). The header is read from the card, not from the picture module's RAM copy (0x29a00000),
@   which is filled at the first chain-icon paint, or never (Focus View on, no picture module): the list does not wait
@   for it. A kind changed later (a look) shows after the next restart.
@ al_assign: the assign stub's word (0x28148a88) names it. Called from one of the browser's three model choices
@   (the return addresses AL_RET1..3) with a key (+0xc category 12, +0xd sub 2, +0x10 index) on one of our tagged
@   entries: the stock assignment body with r3 = 0, for each of the entry's versions until one is taken (a refused one
@   leaves the block as it was), then the Model is set to the entry's number as a knob turn
@   (CORE_ADJUST, delta number - current, accel 0). Every other call goes to the stub's old target as it came.
@   A block that is on that version's block type already (its description's preset id): no assignment body,
@   only the Model set, as the Model knob does: its controller entries and snapshot rows are kept (the body drops them).
@   The folder's pointer may be a part of ITEMS while the list is open (Look A's NAM tabs show one kind's entries:
@   the pointer and the count that part's): al_assign and al_row take the index in the list as it is.
@ al_pic_r4 / al_pic_r3: Look A's far part calls stored_picture(id, &side) from its model grid (item in r4) and from
@   picture_of_name (item in r3). For one of our tagged entries, the capture table's picture of its number
@   (ICONS + 1920, u16 per number - 1, 0xffff none) when the icon store has one; else stored_picture as before.
@ al_row: Look A's row_name (0x29f9329c, its first word a branch here): the same for every row but ours; a row that
@   shows one of our entries (the view's column 1 or 2, its category and type the folder, the first shown + the row
@   its index, the row's string its name) gives the entry's 25-character name, a hash of that and its number, and
@   the picture of its number: so the grid draws the whole name, and two captures of one name their own pictures.
@ al_pname: Look A's preview (the joystick on the categories) takes an item's name at 0x29f91a78 (add.w r0, r4,
@   #0xe, now a bl here): our entry's 25-character name, any other item's own.
@ al_favname: a favorite's name when it is made (Add New, Replace): in place of these two calls of the block's name
@   (BLOCK_NAME: by its preset id, so the first entry's). A NAM block with a capture of the list at its Model: that
@   entry's 16-character name; every other block, and before the list is written: BLOCK_NAME, as it came.
@ The joystick wheel on a selected block (the home screen; Blocks on Default, Click or a delay): the stock finds the
@   block's place in the lists by its preset id, and the next / previous model's place from that model's id: with
@   several entries of one id both are the first one's. In place of its calls of the two (NEXT, PREV):
@ al_next / al_prev: the place the block is at (al_here: al_desc's answer, or what waits in Browsing), told to the
@   stock's search by al_search (in place of its two calls of SEARCH), then the stock; when it lands in the folder, the
@   result's index is the entry it means: the next / previous that fits, from outside the first / last that fits.
@ al_jassign: the wheel's assign (the stub 0x28148a8c), from the wheel or Browsing's own wheel load: an entry of ours as
@   in al_assign (with the stub's r3 = 1). After a block type of the folder: the block, that entry and the Model it
@   starts on are kept (D_PLACED ..): the same block type and Model is a capture's entry too, and al_desc then answers
@   the block type's, while that holds (another block, model, Model or stored preset: the capture; another assignment:
@   forgotten) and the model list is closed, so the wheel goes on from there. Every other call: the old target, as it came.
.syntax unified
.thumb

.equ SB, 0x29FC0000                 @ the store's state block (nam_store.SB)
.equ MAGIC, 0x43364E46              @ "FN6C"
.equ TREADY, 0x5C                   @ 1: the name cache holds every number
.equ TITLE, 0x29FF6000              @ the name cache: 64 B per number 1..128 (nam_store.TITLE)
.equ T_TAG, 0x4E
.equ T_MASK, 63                     @ an entry's places mask byte: bit k, version place k OK (nam_store.TITLE_MASK)
.equ HOME_VIEW, 0x2818C21C          @ 1 while the home view is shown
.equ MODELS_NODE, 0x28175358        @ the model list's layer node: bit 0 shown
.equ FOLDER_PTR, 0x281342E8         @ list (12, 2)'s pointer word (0x28134220 + 4 x 50)
.equ CNT_OFF, 0x130                 @ its count word, 0x28134418
.equ APP_STARTED, 0x28185321        @ byte: set after the boot preset load
.equ UI_ADD, 0x2808C1E5             @ ui_addListenerNamed(listener, name)
.equ BODY, 0x28148909               @ the assignment body (ctx, block, key, r3)
.equ GET_PARAM, 0x2813AAB9          @ (ctx, block, query, out): out byte 0 the type, bytes 1..4 the value
.equ BLOCK_DESC, 0x28148CCD         @ (ctx, block, out 52 B) -> < 0 none: out bytes 1..4 the model's preset id
.equ BLOCK_NAME, 0x28148DD1         @ (ctx, block, 1, out; [sp] room 0x11): the name of the block's model
.equ CORE_ADJUST, 0x2814B135        @ (ctx, block, query, delta; [sp] accel): a knob turn
.equ AL_RET1, 0x280CA499            @ the browser's three calls of the stub (their return addresses)
.equ AL_RET2, 0x280CAAB3
.equ AL_RET3, 0x280CAB8F
.equ PICTURES_AT, 0x284E8A68         @ pictures_settings.py AT: pack word 62's value, Block Pictures its bit 11
.equ PICTURES_OFF, 21               @ OFF_IS: the word's magic and the bit at Off
.equ ICONS, 0x29A00000              @ the block picture store ("HXPI")
.equ HXPI, 0x49505848
.equ ICON_STORE, 0x440000           @ its header on the card (floor_emmc_art.py icons)
.equ KSECS, 5                       @ the header's sectors 0..4: the magic, the NAM marker (1912), the kinds (2176..2303)
.equ NAM_MARK, 1912
.equ KIND_TAB, 2176
.equ KBUF, 0x29905000               @ 2560 B of free SDRAM between the manifest's buffer and Focus View's picture cache
.equ KBOUND, 500                    @ ticks the card may be busy before the list goes without the kinds
.equ VERS_AT, 0x26                  @ an entry's versions, by bit: 0 a Full (file n), 1..3 Lite class 0..2, 4 a Pedal
.equ KIND_AT, 0x27                  @ an entry's group (1..4) with the kind table, 0 without
.equ EMMC_READ, 0x1000504D          @ (buffer, sector, count) -> < 0 on error
.equ TRYLOCK, 0x28156C91            @ (mutex) -> 0 taken, -1 busy (as nam_afb.s)
.equ MUNLOCK, 0x281569F9
.equ CARD_MUTEX, 0x10080000         @ the card driver's mutex
.equ MAXN, 128                      @ store numbers
.equ MAXE, 133                      @ entries in the folder, at most: every number's capture, and the five block types
.equ ISIZE, 48
.equ ISPAN, 0x1900                  @ ITEMS' MAXE x ISIZE bytes, to the next value a cmp takes (no item starts in the last 16)
.equ TAG0, 0xA1                     @ an entry of ours: +0x2a, +0x2b
.equ TAG1, 0x5E
.equ ROOM, 25                       @ NAMES' room (26 bytes with the NUL), for Look A
.equ CUTMIN, 12                     @ a long name is cut at its last space at or after this
.equ SROOM, 16                      @ the item's name (+0xe): the most the stock's rows copy with their NUL
.equ SCUTMIN, 8
.equ KEYS_VIEW, 0x28188EB8          @ the model list's view: +0x43 column, +0x49 first shown, +0x4f/+0x51 cat/type a DSP
.equ MODELS, 0x28189FF4             @ its eight model rows' text widgets, 0x30 apart: +0 the string
.equ MODEL_TABLE, 0x28134220        @ the lists' pointers (19 x 4), their counts 0x130 on
.equ SEL_BLOCK, 0x281043E9          @ (&which): the selected block, its DSP in the low byte (as Look A and the stock)
.equ D_ITEMS, 0                     @ al_data's words
.equ D_ANCHOR, 4
.equ D_NTYPES, 8
.equ D_OLDINIT, 12
.equ D_OLDASSIGN, 16
.equ D_SPIC, 20
.equ D_ANC, 24                      @ 4 words: the anchors of Lite class 0, 1, 2 and of the Pedal
.equ D_STATE, 40
.equ D_COUNT, 44
.equ D_LSN, 48                      @ the listener (0x1c bytes)
.equ D_NAMES, 76                    @ NAMES (MAXE x 26 B), the build's
.equ D_NAMED, 80                    @ Look A's named[8] and pictured[8] (its row_name keeps them) and its
.equ D_PICTURED, 84                 @ picture_of_name(name): the build's, as its far part has them
.equ D_PON, 88
.equ D_KSTATE, 92                   @ 1: the kind table read (or given up)
.equ D_KBUSY, 96                    @ ticks the card was busy
.equ D_KMODE, 100                   @ 1: the table holds a kind (the groups by kind)
.equ D_KINDS, 104                   @ 128 B: the kinds, 0..4, by store number - 1
.equ D_RET4, 232                    @ the build's: a fourth caller's return address (Browsing's held pick), 0 none
.equ D_OLDDESC, 236                 @ the build's: the block description's old target (0x28148ccc's jump word, or al_desc_rest)
.equ TAGS, TAG0 | TAG1 << 8
.equ BR_LO, 0x28050000              @ Browsing's module (stage_browse BASE .. END): al_desc's callers to answer
.equ BR_HI, 0x28060000
.equ OPEN_RET, 0x280c9239           @ the model list's own call as it opens: answered while the stock's screens are up (Look A
.equ PAINT_HOOK, 0x2808e570         @ places its list itself): the stock picture paint's hook is the title row's (0x28030000..)
.equ TITLE_ROW, 0x28                @ until Look A has started, whose code is in local SRAM
.equ D_WDESC, 240                   @ the build's: the block's description as the wheel reads it (Browsing's, or the stock's)
.equ D_OLDJ, 244                    @ the build's: the old target of the stub 0x28148a8c
.equ D_HERE, 248                    @ while NEXT / PREV runs: the block's index in the folder + 1, 0 not in it
.equ D_PLACED, 252                  @ the block type the wheel placed last: its index + 1 (0 none), the block, its preset
.equ D_PBLOCK, 256                  @   id, the Model after the assignment, the stored preset
.equ D_PPID, 260
.equ D_PMODEL, 264
.equ D_PSTORED, 268
.equ SYM_TYPE, 0x11                 @ (a block's one model, in the pass's frame)
.equ PASS_CHECK, 0x2814b7ea | 1     @ the availability pass: the item's cost and the budget check
.equ D_ANCF, 272                    @ the build's: NAM A2 Full's anchor
.equ D_GIVE, 280                    @ while the assignment of a capture runs: its number, else 0
.equ D_FITS, 276                    @ al_fits: the entry the pass asks the Full for, else 0
.equ D_MCLR, 284                    @ the version knob's: mp_mark_clear (metro_preset.c), 0 none (a build without the marks)
.equ D_MGET, 288                    @ the build's: mp_mark and mp_mark_set, 0 none (then nothing of Auto here)
.equ D_MSET, 292
.equ D_ONA, 296                     @ the build's: "Auto NAM / Largest" and "NAM List / Largest": their pack word value
.equ D_ONL, 300                     @   addresses, and their fields (lsb, mask, default - min, min, max, default)
.equ D_FLDA, 304
.equ D_FLDL, 310
.equ D_KEY, 316                     @ al_key's answer as the list was written
.equ D_FLEFT, 320                   @ al_fits: the versions the pass still has to ask for
.equ BR_MARKS, 0x28050010           @ browse.h struct br_marks: the magic, then +5 model_faded, +6 wheel_faded
.equ BR_MAGIC, 0x31575242
.equ V_LITES, 7 << 1                @ VERS_AT's bits
.equ V_PEDAL, 1 << 4
.equ V_ALL, 0x1f
.equ DSP_FULL, 306                  @ the assignment's refusal for want of DSP room, negated
.equ P_AUTO, 1                      @ a pick's block after it (sp+101): on Auto, fixed; 0 without the marks
.equ P_FIXED, 2
.equ P_OFF, 3                       @   fixed, and it was on Auto (or no NAM block)
.equ EDITOR_NOTICE, 0x280ea059      @ version_knob.s vk_atell: a footswitch's look changed, told to the editor service alone
.equ SWITCH_CODE, 0xc10e
.equ STORED_WORD, 0x281EE64C        @ setlist * 128 + preset (focus_emmc.s)
.equ NEXT, 0x28149581               @ (ctx, block, out 52 B, half) -> < 0 none: the next model's description
.equ PREV, 0x28149E31
.equ SEARCH, 0x281272C1             @ (element, first, type out, category out; [sp] sub out, [sp+4] index out)
.equ WHEEL_RET, 0x28092269          @ the wheel's call of the stub 0x28148a8c (its return address)
.equ DESC_CONT, 0x28148CD5          @ the description after its first four instructions

    .text
    .align 2
@ (first those without an adr of al_data, or with a late one: it reaches 4095 bytes; test_auto_list.py checks each)
al_field:                           @ r12 a setting's pack word value address, r1 its field (lsb, mask, default - min, min,
    ldr r12, [r12]                  @ max, default) -> r0 its value, as version_knob.s vk_field (r0, r2, r12)
    lsrs r0, r12, #27
    cmp r0, #0xa
    bne 1f
    ldrb r0, [r1, #0]
    lsr r12, r12, r0
    ldrb r0, [r1, #1]
    and r0, r0, r12
    ldrb r2, [r1, #2]
    eors r0, r2
    ldrb r2, [r1, #3]
    add r0, r2
    ldrb r2, [r1, #4]
    cmp r0, r2
    bls 2f
1:  ldrb r0, [r1, #5]
2:  bx lr

al_bit:                             @ (an id, a table of five hwords in VERS_AT's order) -> r0 its bit, 0 none (r2, r3)
    movs r2, #0
1:  ldrh r3, [r1, r2, lsl #1]
    cmp r3, r0
    beq 2f
    adds r2, #1
    cmp r2, #5
    blo 1b
    movs r0, #0
    bx lr
2:  movs r0, #1
    lsls r0, r2
    bx lr

al_putname:                         @ (to, from, length): length bytes, then NULs to ROOM + 1
    movs r3, #0
1:  movs r12, #0
    cmp r3, r2
    it lo
    ldrblo r12, [r1, r3]
    strb r12, [r0, r3]
    adds r3, #1
    cmp r3, #(ROOM + 1)
    blo 1b
    bx lr

al_cutlen:                          @ (name, length, room, cutmin) -> the length cut_name keeps
    push {r4, r5, lr}
    cmp r1, r2
    bls 9f                          @ fits: as it is
    ldrb r4, [r0, r2]
    cmp r4, #0x20
    beq 2f                          @ a word ends at the room
    subs r5, r2, #1
1:  ldrb r4, [r0, r5]
    cmp r4, #0x20
    beq 3f
    subs r5, #1
    cmp r5, r3
    bhs 1b
2:  mov r1, r2
    b 4f
3:  mov r1, r5                      @ at the last space
4:  cmp r1, #1                      @ no spaces, dashes, ... at the end of a cut
    bls 9f
    subs r5, r1, #1
    ldrb r4, [r0, r5]
    adr.w r3, al_trim
5:  ldrb r12, [r3], #1
    cmp r12, #0
    beq 9f
    cmp r12, r4
    bne 5b
    mov r1, r5
    b 4b
9:  mov r0, r1
    pop {r4, r5, pc}

al_search:                          @ in place of NEXT's and PREV's calls of SEARCH: where the block is, in the folder
    push {r3, r4, r5, lr}
    sub sp, #8
    ldrd r4, r5, [sp, #24]          @ the caller's two on the stack
    strd r4, r5, [sp]
    ldr r12, =SEARCH
    blx r12
    ldr r1, [sp, #8]                @ (category out)
    ldrb r1, [r1]
    cmp r1, #12
    bne 1f
    ldrb r1, [r4]
    cmp r1, #2
    bne 1f
    adr.w r1, al_data
    ldr r1, [r1, #D_HERE]
    subs r1, #1
    bmi 1f
    str r1, [r5]
1:  add sp, #8
    pop {r3, r4, r5, pc}

al_init:                            @ () -> 0
    push {r4, lr}
    adr.w r4, al_data
    movs r0, #0
    str r0, [r4, #D_STATE]
    str r0, [r4, #D_KSTATE]
    str r0, [r4, #D_KBUSY]
    str r0, [r4, #D_KMODE]
    str r0, [r4, #D_HERE]
    str r0, [r4, #D_PLACED]
    add r1, r4, #D_LSN
    movs r2, #7
1:  str r0, [r1], #4
    subs r2, #1
    bne 1b
    add r0, r4, #D_LSN
    adr.w r1, al_tick
    orr r1, r1, #1
    str r1, [r0, #8]                @ the handler
    movs r1, #3
    strb r1, [r0, #0x10]            @ class 3: the UI tick
    adr.w r1, al_lname
    ldr r3, =UI_ADD
    blx r3
    ldr r3, [r4, #D_OLDINIT]        @ the init this word named before
    cbz r3, 2f
    blx r3
2:  movs r0, #0
    pop {r4, pc}

al_tick:                            @ (event, ctx)
    push {r4, lr}
    adr.w r4, al_data
    ldr r0, [r4, #D_STATE]
    cbnz r0, 2f
    ldr r0, =APP_STARTED
    ldrb r0, [r0]
    cbz r0, 1f
3:  bl al_fill
    str r0, [r4, #D_STATE]
1:  pop {r4, pc}
2:  cmp r0, #1                      @ written: again when a setting it was written by is another now
    bne 1b
    bl al_key
    ldr r1, [r4, #D_KEY]
    cmp r0, r1
    beq 1b
    bl al_again
    cmp r0, #0
    bne 3b
    pop {r4, pc}

@ al_again() -> r0 1: the folder is the build's again, as before the first fill; 0 not now, nothing changed. As
@ list_again.s: only with the home view up, the model list hidden, no step of the wheel under way, nothing waiting in
@ Browsing (a pick waits as its place in the list), the name cache complete, and the folder's words the whole list's.
al_again:
    push {r4, r5, r6, lr}
    adr.w r4, al_data
    mrs r5, primask
    cpsid i
    movs r6, #0
    ldr r0, =HOME_VIEW
    ldr r0, [r0]
    cmp r0, #1
    bne 9f
    ldr r0, =MODELS_NODE
    ldr r0, [r0]
    lsls r0, r0, #31
    bne 9f
    ldr r0, =SB
    ldr r0, [r0, #TREADY]
    cmp r0, #1
    bne 9f
    ldr r0, [r4, #D_HERE]
    cbnz r0, 9f
    ldr r0, =BR_MARKS
    ldr r1, [r0]
    ldr r2, =BR_MAGIC
    cmp r1, r2
    bne 1f                          @ no Browsing in this build
    ldrh.w r1, [r0, #5]
    cbnz r1, 9f
1:  ldr r12, =FOLDER_PTR
    ldr r0, [r12]
    ldr r1, [r12, #CNT_OFF]
    ldr r2, [r4, #D_ANCHOR]
    ldr r3, [r4, #D_NTYPES]
    cmp r0, r2
    bne 2f
    cmp r1, r3                      @ (no capture when it was written)
    beq 3f
    b 9f
2:  ldr r2, [r4, #D_ITEMS]
    cmp r0, r2
    bne 9f
    ldr r2, [r4, #D_COUNT]
    cmp r1, r2
    bne 9f
    str r3, [r12, #CNT_OFF]         @ the count first: every reader of the old pointer finds whole items
    dmb sy
    ldr r2, [r4, #D_ANCHOR]
    str r2, [r12]
3:  str r6, [r4, #D_COUNT]
    str r6, [r4, #D_PLACED]
    str r6, [r4, #D_STATE]
    movs r6, #1
9:  msr primask, r5
    mov r0, r6
    pop {r4, r5, r6, pc}

@ al_key() -> r0 what the two settings allow now: byte 0 Auto's versions, byte 1 the list's (VERS_AT's bits), bit 16 set; 0
@ without the marks (r0-r3, r12)
al_key:
    push {r4, lr}
    adr.w r3, al_data
    ldr r0, [r3, #D_MGET]
    cbz r0, 9f
    ldr r12, [r3, #D_ONA]
    add r1, r3, #D_FLDA
    bl al_field
    mov r4, r0                      @ 0 A2 Full .. 3 Lite 14
    ldr r12, [r3, #D_ONL]
    addw r1, r3, #D_FLDL
    bl al_field
    subs r0, #1                     @ 0 Same as Auto, 1 A2 Full .. 4 Lite 14
    it mi
    movmi r0, r4
    cmp r0, r4                      @ never less than Auto's
    it gt
    movgt r0, r4
    movs r2, #V_ALL
    lsl r1, r2, r0
    and r1, r1, #V_ALL
    lsls r2, r4
    and r0, r2, #V_ALL
    orr r0, r0, r1, lsl #8
    orr r0, r0, #0x10000
9:  pop {r4, pc}

@ al_wants(r0 a number's versions, r1 the block, r2 the version it is on by its bit, 0 no NAM block) -> r0 the versions a pick
@ tries, the largest first, r1 those after them (fixed), r2 the block after one of r0's (P_AUTO, P_FIXED; 0 without the
@ marks: r0 as it came) (r3, r12)
al_wants:
    push {r4, r5, r6, r7, lr}
    sub sp, #4
    mov r4, r0
    mov r5, r1
    mov r6, r2
    movs r7, #0
    adr.w r3, al_data
    ldr r3, [r3, #D_MGET]
    cbz r3, 8f
    cbz r6, 2f
    rbit r1, r6
    clz r1, r1
    adr.w r2, al_pids
    ldrh r1, [r2, r1, lsl #1]
    mov r0, r5
    blx r3
    cbnz r0, 2f
    movs r7, #P_FIXED               @ a NAM block on a version of its own: that one
    ands r0, r4, r6
    bne 7f
    bl al_key                       @ the number has it not: of those no larger than the list's largest as without the
    ubfx r0, r0, #8, #8             @ marks, a Pedal only with no Lite among them
    ands r4, r0
    tst r4, #V_LITES
    it ne
    bicne r4, r4, #V_PEDAL
    b 8f
2:  movs r7, #P_AUTO
    bl al_key
    ubfx r1, r0, #8, #8
    ands r0, r4                     @ (r4: bits 0..4)
    ands r1, r4
    bics r1, r0
    b 9f
8:  mov r0, r4
7:  movs r1, #0
9:  mov r2, r7
    add sp, #4
    pop {r4, r5, r6, r7, pc}

@ al_fill() -> r0: 0 not now, 1 written (or no capture: nothing written), 2 the folder is not the build's
al_fill:
    push {r4-r11, lr}
    sub sp, #84                     @ the name (64 B); sp+68 the pass: the group 1..4; sp+72 the entry's group; sp+76
                                    @ its versions; sp+80 what the settings allow (al_key)
    adr.w r8, al_data
    ldr r0, =SB
    ldr r1, [r0]
    ldr r2, =MAGIC
    cmp r1, r2
    bne f_not
    ldr r1, [r0, #TREADY]
    cmp r1, #1
    bne f_not
    ldr r0, =HOME_VIEW
    ldr r0, [r0]
    cmp r0, #1
    bne f_not
    ldr r0, =MODELS_NODE
    ldr r0, [r0]
    tst r0, #1
    bne f_not
    ldr r0, =FOLDER_PTR
    ldr r1, [r0]
    ldr r2, [r8, #D_ANCHOR]
    cmp r1, r2
    bne f_off
    ldr r1, [r0, #CNT_OFF]
    ldr r2, [r8, #D_NTYPES]
    cmp r1, r2
    bne f_off
    bl al_kinds
    cmp r0, #0
    beq f_not
    bl al_key
    str r0, [sp, #80]
    ldr r7, [r8, #D_ITEMS]
    movs r6, #0                     @ entries written
    movs r0, #1
    str r0, [sp, #68]
f_pass:
    movs r4, #1                     @ the store number
    ldr r5, =TITLE
f_loop:
    ldr r9, [r5]
    lsrs r0, r9, #24
    cmp r0, #T_TAG
    bne f_not                       @ not read yet (the cache is being refreshed): not now
    and r0, r9, #3
    cmp r0, #1
    beq f_ok
    cmp r0, #3
    bne f_next                      @ empty, damaged, ...
f_ok:
    ubfx r0, r9, #2, #2             @ kind - 1: 0 Full, 1 Lite, 2 Pedal
    ubfx r1, r9, #4, #2             @ the layer class: 0, 1 (16), 2 (14)
    ldrb r2, [r5, #T_MASK]          @ the places of its other versions: 1..3 a Lite of class place - 1, 4 a Pedal
    dmb sy
    ldr r3, [r5]                    @ the word again: unchanged, or not now
    cmp r3, r9
    bne f_not
    cbz r0, 8f
    cmp r0, #1
    beq 7f
    cmp r0, #2
    bne f_next                      @ another kind
    cmp r1, #0
    bne f_next
    movs r3, #V_PEDAL               @ file n's version: a Pedal
    b 9f
7:  cmp r1, #3                      @ a Lite: its class
    beq f_next
    movs r3, #(1 << 1)
    lsls r3, r1
    b 9f
8:  movs r3, #1                     @ a Full
9:  and r2, r2, #(V_LITES | V_PEDAL)
    orrs r2, r3                     @ with the number's other versions
    ldr r0, [sp, #80]
    cbz r0, 1f
    ubfx r1, r0, #8, #8
    ands r1, r2
    beq f_next                      @ larger than the list's largest, all of them
    ands r0, r2                     @ those a pick tries first (al_wants)
    it eq
    moveq r0, r1
    b 2f
1:  cmp r3, #V_PEDAL                @ without the settings: a Pedal at file n that alone, and a Lite hides a Pedal version
    it eq
    moveq r2, #V_PEDAL
    tst r2, #V_LITES
    it ne
    bicne r2, r2, #V_PEDAL
    mov r0, r2
2:  str r2, [sp, #76]
    tst r0, #V_LITES                @ the entry's block type: the smallest Lite of them, which fits wherever a larger does
    it ne                           @ (whether another fits: al_fits), else the Pedal, else the Full
    bicne r0, r0, #V_PEDAL
    clz r1, r0
    rsb r1, r1, #31
    add r3, r8, r1, lsl #2
    ldr r10, [r3, #(D_ANC - 4)]
    cmp r1, #0
    it eq
    ldreq r10, [r8, #D_ANCF]
    movs r3, #1                     @ its group without a kind: amps
    cmp r1, #4
    it eq
    moveq r3, #3                    @ pedals
2:  cmp r10, #0
    beq f_next
    ldr r0, [r8, #D_KMODE]
    cbz r0, 3f                      @ no kind table: by the file
    add r0, r8, #D_KINDS
    sub r1, r4, #1
    ldrb r0, [r0, r1]
    cbz r0, 4f
    mov r3, r0                      @ the number's kind
    b 3f
4:  cmp r3, #3                      @ not known: a NAM Pedal file stays a pedal, the rest other
    it ne
    movne r3, #4
3:  ldr r0, [sp, #68]
    cmp r3, r0
    bne f_next                      @ not this pass's group
    str r3, [sp, #72]
    ldr r0, [r8, #D_NTYPES]
    rsb r0, r0, #MAXE
    cmp r6, r0
    bhs f_full                      @ room for the block types after the entries
    add r11, r6, r6, lsl #1
    add r11, r7, r11, lsl #4        @ the entry
    movs r2, #0
3:  ldr r0, [r10, r2]
    str r0, [r11, r2]
    adds r2, #4
    cmp r2, #ISIZE
    blo 3b
    and r0, r9, #3
    cmp r0, #3
    beq f_noname
    add r1, r5, #4                  @ the name, to the stack (printable bytes; others '?')
    movs r2, #0
4:  ldrb r0, [r1, r2]
    cbz r0, 6f
    cmp r0, #0x20
    blo 5f
    cmp r0, #0x7F
    blo 7f
5:  movs r0, #0x3F
7:  strb r0, [sp, r2]
    adds r2, #1
    cmp r2, #58                     @ (nam_store.TITLE_NAME - 2: the entry's last byte is the places mask)
    blo 4b
6:  movs r0, #0
    strb r0, [sp, r2]
    dmb sy
    ldr r0, [r5]                    @ the word again: unchanged, or not now
    cmp r0, r9
    bne f_not
    cbnz r2, f_cut
f_noname:                           @ "Capture <n>"
    adr.w r1, al_cap
    movs r2, #0
1:  ldrb r0, [r1, r2]
    strb r0, [sp, r2]
    adds r2, #1
    cmp r2, #8
    blo 1b
    mov r0, r4
    cmp r0, #100
    blo 2f
    movs r1, #100
    udiv r3, r0, r1
    mls r0, r3, r1, r0
    adds r3, #0x30
    strb r3, [sp, r2]
    adds r2, #1
    b 3f
2:  cmp r0, #10
    blo 4f
3:  movs r1, #10
    udiv r3, r0, r1
    mls r0, r3, r1, r0
    adds r3, #0x30
    strb r3, [sp, r2]
    adds r2, #1
4:  adds r0, #0x30
    strb r0, [sp, r2]
    adds r2, #1
f_cut:                              @ r2 the name's length (on the stack)
    mov r9, r2
    mov r0, sp
    mov r1, r9
    movs r2, #ROOM
    movs r3, #CUTMIN
    bl al_cutlen                    @ the whole name, to NAMES[entry]
    mov r2, r0
    ldr r0, [r8, #D_NAMES]
    movs r1, #(ROOM + 1)
    mla r0, r6, r1, r0
    mov r1, sp
    bl al_putname
    mov r0, sp
    mov r1, r9
    movs r2, #SROOM
    movs r3, #SCUTMIN
    bl al_cutlen                    @ the item's
    mov r2, r0
    add r0, r11, #0xe
    mov r1, sp
    bl al_putname
    strb r4, [r11, #0x29]           @ the store number
    movs r0, #TAG0
    strb r0, [r11, #0x2a]
    movs r0, #TAG1
    strb r0, [r11, #0x2b]
    ldr r0, [sp, #76]
    strb r0, [r11, #VERS_AT]
    ldr r0, [r8, #D_KMODE]
    cbz r0, 1f
    ldr r0, [sp, #72]
1:  strb r0, [r11, #KIND_AT]        @ the group, with the kind table (after al_putname's NULs)
    adds r6, #1
f_next:
    adds r4, #1
    adds r5, #64
    cmp r4, #(MAXN + 1)
    blo f_loop
    ldr r0, [sp, #68]
    cmp r0, #4
    bhs f_full
    adds r0, #1
    str r0, [sp, #68]
    b f_pass
f_full:
    ldr r0, [sp, #80]
    str r0, [r8, #D_KEY]
    movs r0, #1
    cbz r6, f_ret                   @ no capture: the folder as it is
    ldr r10, [r8, #D_ANCHOR]        @ then the block types (the build's visible items, copied)
    ldr r9, [r8, #D_NTYPES]
    add r11, r6, r6, lsl #1
    add r11, r7, r11, lsl #4
    movs r0, #ISIZE
    mul r9, r9, r0
    movs r2, #0
1:  ldr r0, [r10, r2]
    str r0, [r11, r2]
    adds r2, #4
    cmp r2, r9
    blo 1b
    ldr r0, [r8, #D_NTYPES]
    add r6, r6, r0
    ldr r1, =FOLDER_PTR
    dmb sy
    str r7, [r1]                    @ the pointer, then the count (each reader of the old count finds whole items)
    dmb sy
    str r6, [r1, #CNT_OFF]
    dmb sy
    str r6, [r8, #D_COUNT]
    movs r0, #1
f_ret:
    add sp, #84
    pop {r4-r11, pc}
f_not:
    movs r0, #0
    b f_ret
f_off:
    movs r0, #2
    b f_ret

al_kinds:                           @ () -> 0 not now (the card busy), 1 the kind table read, or none
    push {r4, r5, r6, lr}
    adr.w r4, al_data
    ldr r0, [r4, #D_KSTATE]
    cbnz r0, k_done
    ldr r0, =CARD_MUTEX
    ldr r3, =TRYLOCK
    blx r3
    cbz r0, 1f
    ldr r0, [r4, #D_KBUSY]
    adds r0, #1
    str r0, [r4, #D_KBUSY]
    cmp r0, #KBOUND
    blo k_not                       @ the card is busy: next tick
    b k_set                         @ busy too long: no kinds
1:  ldr r0, =KBUF
    ldr r1, =ICON_STORE
    movs r2, #KSECS
    ldr r3, =EMMC_READ
    blx r3
    mov r5, r0
    ldr r0, =CARD_MUTEX
    ldr r3, =MUNLOCK
    blx r3
    cmp r5, #0
    blt k_set                       @ a failed read: no kinds
    ldr r6, =KBUF
    ldr r0, [r6]
    ldr r1, =HXPI
    cmp r0, r1
    bne k_set                       @ no icon store
    ldrh r0, [r6, #NAM_MARK]
    cbz r0, k_set                   @ no capture table
    add r6, r6, #KIND_TAB
    add r1, r4, #D_KINDS
    movs r2, #0
    movs r5, #0
2:  ldrb r0, [r6, r2]
    cmp r0, #4
    it hi
    movhi r0, #0                    @ junk: not known
    strb r0, [r1, r2]
    orr r5, r5, r0
    adds r2, #1
    cmp r2, #MAXN
    blo 2b
    cmp r5, #0
    it ne
    movne r5, #1
    str r5, [r4, #D_KMODE]          @ every byte 0: today's groups
k_set:
    movs r0, #1
    str r0, [r4, #D_KSTATE]
k_done:
    movs r0, #1
    pop {r4, r5, r6, pc}
k_not:
    movs r0, #0
    pop {r4, r5, r6, pc}

al_assign:                          @ (ctx, block, key, r3), lr the caller's
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #104                    @ [sp] accel; sp+8 the query (12 B); sp+20 get_param's out (12 B); sp+32 a block
                                    @ type's preset id; sp+40 the block's description (52 B), then a key; sp+96 the
                                    @ entry's versions still to try; sp+100 those after them, sp+101 the block after
                                    @ it (P_AUTO ..), sp+102 the version tried
                                    @ (the frame's size: version_knob.s AL_LR)
    mov r5, r0
    mov r6, r1
    mov r7, r2
    mov r8, r3
    adr.w r0, al_data
    movs r4, #0                     @ the entry's store number (0: not ours)
    str r4, [r0, #D_PLACED]
    str r4, [sp, #4]                @ ours: the body's r3 (no settle: the Model is set below)
    str r4, [sp, #92]               @ not the wheel
    str r4, [sp, #100]
    ldr r1, [r0, #D_OLDASSIGN]
    str r1, [sp, #36]               @ not ours: the stub's old target
    ldr r0, =AL_RET1
    cmp lr, r0
    beq 1f
    ldr r0, =AL_RET2
    cmp lr, r0
    beq 1f
    ldr r0, =AL_RET3
    cmp lr, r0
    beq 1f
    adr.w r0, al_data                @ a fourth: Browsing's held pick (Blocks on Click, a delay) calls the stub itself
    ldr r0, [r0, #D_RET4]
    cmp lr, r0
    bne a_go
1:
a_key:
    ldrb r0, [r7, #0xc]
    cmp r0, #12
    bne a_go
    ldrb r0, [r7, #0xd]
    cmp r0, #2
    bne a_go
    ldr r2, [r7, #0x10]             @ the index
    ldr r12, =FOLDER_PTR
    ldr r0, [r12]                   @ the list: ITEMS, or a part of it (a NAM tab), the index the list's own
    adr.w r1, al_data
    ldr r1, [r1, #D_ITEMS]
    subs r3, r0, r1
    cmp r3, #ISPAN
    bhs a_go
    ldr r3, [r12, #CNT_OFF]
    cmp r2, r3
    bhs a_go
    adds r3, r2, #1
    add r2, r2, r2, lsl #1
    add r2, r0, r2, lsl #4
    ldrb r0, [r2, #0x2a]
    cmp r0, #TAG0
    bne a_type
    ldrb r0, [r2, #0x2b]
    cmp r0, #TAG1
    bne a_type
    ldrb r4, [r2, #0x29]
    ldrb r0, [r2, #VERS_AT]
    ldr r1, =(TITLE - 64)           @ its versions; without the Full when file n is no longer one
    add r1, r1, r4, lsl #6
    ldr r1, [r1]
    lsrs r3, r1, #24
    cmp r3, #T_TAG
    bne 2f                          @ (being read again: as listed)
    and r1, r1, #0xd                @ state bit 0 a capture, kind 1
    cmp r1, #1
    beq 2f
    bics r3, r0, #1
    it ne
    movne r0, r3
2:  str r0, [sp, #96]
    movs r0, #0                     @ the block's description (its model's preset id: bytes 1..4)
    movs r1, #40
1:  str r0, [sp, r1]
    adds r1, #4
    cmp r1, #92
    blo 1b
    mov r0, r5
    mov r1, r6
    add r2, sp, #40
    ldr r12, =BLOCK_DESC
    blx r12
    mov.w r8, #0                    @ r8 the block's preset id, 0 none
    cmp r0, #0
    blt a_which
    ldr r0, [sp, #40]
    lsrs r0, r0, #8
    ldrb r1, [sp, #44]
    orr r8, r0, r1, lsl #24
    mov r0, r5                      @ the capture the block plays already, in any version: nothing (its version, knobs and
    mov r1, r6
    bl al_model
    cmp r0, #0
    blt a_which
    cmp r1, r4
    bne a_which
    mov r0, r8
    bl al_find                      @ assignments stay: another version is the Version knob's)
    cbz r0, a_which
    ldr r0, [sp, #92]
    cbnz r0, 3f                     @ (the wheel: also on a Lite version the number does not have)
    adr.w r1, al_pids
    ldr r2, [sp, #96]
2:  ldrh r3, [r1], #2
    cmp r3, r8                      @ (al_find: one of them)
    beq 2f
    lsrs r2, r2, #1
    b 2b
2:  lsls r2, r2, #31
    bpl a_which
3:
    movs r7, #0
    b a_ret
a_which:                            @ the versions to try, and what the block is after it
    mov r0, r8
    adr.w r1, al_pids
    bl al_bit
    mov r2, r0
    ldr r0, [sp, #96]
    mov r1, r6
    bl al_wants
    str r0, [sp, #96]
    strb.w r1, [sp, #100]
    strb.w r2, [sp, #101]
a_ver:                              @ the versions in turn, the Full first: the first the firmware takes (its own check, DSP_FULL:
    ldr r0, [sp, #96]               @ DSP room, the Full's rules); a refused one changes nothing
    cbnz r0, 3f
    ldrb.w r0, [sp, #100]           @ none of Auto's: those the list shows beside them, fixed
    movs r1, #0
    strb.w r1, [sp, #100]
    movs r1, #P_OFF
    strb.w r1, [sp, #101]
    cbnz r0, 3f
    movw r7, #DSP_FULL              @ none at all
    rsbs r7, r7, #0
    b a_ret
3:  rbit r1, r0
    clz r1, r1
    subs r2, r0, #1
    ands r2, r0
    str r2, [sp, #96]               @ those after it
    adr.w r3, al_pids
    ldrh r3, [r3, r1, lsl #1]
    strh.w r3, [sp, #102]
    ldrb.w r0, [sp, #101]
    cmp r3, r8
    bne 1f
    movs r7, #0                     @ the block is that block type already: the number only, as the Model knob
    cmp r0, #0                      @ (no re-assign: its controllers and snapshot rows stay)
    beq a_num
    b a_mark
1:  orrs r0, r2
    beq.w a_go                      @ the last, without the marks: the entry's own block type, by the browser's key
    movs r0, #0                     @ the key by the model, as the joystick makes it: {0, preset id, -1, 0 ..}
    str r0, [sp, #40]
    str r0, [sp, #44]
    str r0, [sp, #48]
    str r0, [sp, #52]
    str r0, [sp, #56]
    strb.w r3, [sp, #41]
    lsrs r3, r3, #8
    strb.w r3, [sp, #42]
    mvn r0, #0
    strb.w r0, [sp, #45]
    strb.w r0, [sp, #46]
    strb.w r0, [sp, #47]
    strb.w r0, [sp, #48]
    mov r0, r5
    mov r1, r6
    add r2, sp, #40
    ldr r3, [sp, #4]
    adr.w r12, al_data              @ the new block starts on this number (version_knob.s vk_defs)
    str r4, [r12, #D_GIVE]
    ldr r12, =BODY
    blx r12
    adr.w r12, al_data
    movs r1, #0
    str r1, [r12, #D_GIVE]
    cmn r0, #306                    @ DSP_FULL: the next
    beq a_ver
    mov r7, r0
    cmp r0, #0
    blt a_ret                       @ (not ready, busy: as the stock)
a_mark:                             @ on Auto as the version it is now, or not
    ldrb.w r2, [sp, #101]
    cmp r2, #P_AUTO
    bne 1f
    mov r0, r6
    ldrh.w r1, [sp, #102]
    adr.w r12, al_data              @ (r2: 1, on)
    ldr r12, [r12, #D_MSET]
    blx r12
    b a_num
1:  bl al_byhand
    ldrb.w r1, [sp, #101]           @ off Auto in the version it has: the core does not tell of that, so a program on USB is
    ldrh.w r2, [sp, #102]           @ told here (r0 1: the mark is gone)
    cmp r1, #P_OFF
    it eq
    cmpeq r2, r8
    bne a_num
    cmp r0, #1
    bne a_num
    adr.w r1, al_tnote
    movw r0, #SWITCH_CODE
    ldr r12, =EDITOR_NOTICE
    blx r12
    b a_num
a_type:                             @ a block type's entry (r2, its index + 1 in r3)
    ldr r0, [sp, #92]
    cbz r0, a_go
    add r3, r3, r0
    str r3, [sp, #92]               @ from the wheel (0x100): its index + 1 added, and
    ldrh r0, [r2, #0xc]
    str r0, [sp, #32]               @ its preset id
a_go:
    mov r0, r5
    mov r1, r6
    mov r2, r7
    cbz r4, 2f
    adr.w r12, al_data              @ (starts on the number, as above)
    str r4, [r12, #D_GIVE]
    ldr r3, [sp, #4]                @ ours: the body, as the stub calls it
    ldr r12, =BODY
    b 3f
2:  mov r3, r8                      @ not ours: the stub's old target, as it came
    ldr r12, [sp, #36]
3:  blx r12
    adr.w r12, al_data
    movs r1, #0
    str r1, [r12, #D_GIVE]
    mov r7, r0
    cmp r0, #0
    blt a_ret
    bl al_byhand
    cbnz r4, a_num
    ldr r8, [sp, #92]
    subs r8, r8, #0x100             @ the wheel placed a block type (its index + 1)
    ble a_ret
    mov r0, r5
    mov r1, r6
    bl al_model
    cmp r0, #0
    blt a_ret
    adr.w r12, al_data
    str r8, [r12, #D_PLACED]
    str r6, [r12, #D_PBLOCK]
    str r1, [r12, #D_PMODEL]
    ldr r0, [sp, #32]
    str r0, [r12, #D_PPID]
    ldr r0, =STORED_WORD
    ldr r0, [r0]
    str r0, [r12, #D_PSTORED]
    b a_ret
a_num:
    mvn r0, #1                      @ the query {-2: the block's model, 0: parameter 0, 0}
    str r0, [sp, #8]
    movs r0, #0
    str r0, [sp, #12]
    str r0, [sp, #16]
    str r0, [sp, #20]
    str r0, [sp, #24]
    mov r0, r5
    mov r1, r6
    add r2, sp, #8
    add r3, sp, #20
    ldr r12, =GET_PARAM
    blx r12
    cmp r0, #0
    blt a_ret
    ldr r1, [sp, #20]               @ the value: bytes 1..4
    lsrs r1, r1, #8
    ldrb r0, [sp, #24]
    orr r1, r1, r0, lsl #24
    subs r3, r4, r1                 @ the turn that lands on the number
    beq a_ret
    movs r0, #0
    str r0, [sp]                    @ accel 0: old + delta, clamped
    mvn r0, #1
    str r0, [sp, #8]
    movs r0, #0
    str r0, [sp, #12]
    str r0, [sp, #16]
    mov r0, r5
    mov r1, r6
    add r2, sp, #8
    ldr r12, =CORE_ADJUST
    blx r12
a_ret:
    mov r0, r7
    add sp, #104
    pop {r4, r5, r6, r7, r8, pc}

al_byhand:                          @ r6 a block that was given a type by a pick: not on Auto any more (r0-r3, r12)
    adr.w r12, al_data
    ldr r12, [r12, #D_MCLR]
    cmp r12, #0
    it eq
    bxeq lr
    mov r0, r6
    bx r12

al_jassign:                         @ (ctx, block, key, r3), lr the caller's: the stub 0x28148a8c's jump
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #104                    @ (al_assign's frame)
    mov r5, r0
    mov r6, r1
    mov r7, r2
    mov r8, r3
    adr.w r0, al_data
    movs r4, #0
    str r4, [r0, #D_PLACED]
    ldr r1, [r0, #D_OLDJ]
    str r1, [sp, #36]
    movs r1, #1
    str r1, [sp, #4]
    mov.w r1, #0x100
    str r1, [sp, #92]
    str r4, [sp, #100]
    ldr r0, =WHEEL_RET
    cmp lr, r0
    beq a_key
    ldr r0, =BR_LO                  @ Browsing's wheel load
    cmp lr, r0
    blo 1f
    ldr r0, =BR_HI
    cmp lr, r0
    blo a_key
1:  mov r0, r5                      @ any other: on as it came (r2, r3 are)
    mov r1, r6
    add sp, #104
    pop {r4, r5, r6, r7, r8, lr}
    adr.w r12, al_data
    ldr r12, [r12, #D_OLDJ]
    bx r12

al_stock_jassign:                   @ that stub's stock bytes, for a build without another hook there
    movs r3, #1
    ldr pc, =BODY

al_stock_assign:                    @ the stub's stock bytes, for a build without another hook there
    movs r3, #0
    ldr pc, =BODY

al_pic_r4:                          @ (id, &side), the item in r4: Look A's model grid
    mov r2, r4
    b al_pic
al_pic_r3:                          @ (id, &side), the item in r3: picture_of_name
    mov r2, r3
al_pic:
    push {r4, r5, r6, lr}
    adr.w r12, al_data
    ldr r3, [r12, #D_ITEMS]
    subs r3, r2, r3
    cmp r3, #ISPAN
    bhs p_stock
    ldrb r3, [r2, #0x2a]
    cmp r3, #TAG0
    bne p_stock
    ldrb r3, [r2, #0x2b]
    cmp r3, #TAG1
    bne p_stock
    ldrb r4, [r2, #0x29]
    subs r4, #1
    cmp r4, #MAXN
    bhs p_stock
    ldr r5, =PICTURES_AT            @ Block Pictures at Off: its type's drawing
    ldr r3, [r5]
    lsrs r6, r3, #27
    ubfx r3, r3, #11, #1
    orr r3, r3, r6, lsl #1
    cmp r3, #PICTURES_OFF
    beq p_stock
    ldr r5, =ICONS
    ldr r3, [r5]
    ldr r6, =HXPI
    cmp r3, r6
    bne p_stock
    ldrh r6, [r5, #4]               @ the side, 1..38
    subs r3, r6, #1
    cmp r3, #38
    bhs p_stock
    ldrh r3, [r5, #1912]            @ the NAM marker: 0, no capture table
    cbz r3, p_stock
    add r3, r5, #1920
    ldrh r3, [r3, r4, lsl #1]       @ the number's picture (0xffff: none)
    ldrh r12, [r5, #12]
    cmp r3, r12
    bhs p_stock
    str r6, [r1]
    ldrh r12, [r5, #14]
    mul r3, r3, r12
    add r0, r5, #5120
    add r0, r0, r3, lsl #9
    pop {r4, r5, r6, pc}
p_stock:
    pop {r4, r5, r6, lr}
    adr.w r12, al_data
    ldr r12, [r12, #D_SPIC]
    bx r12

al_rowitem:                         @ (row i, its string) -> the entry of ours row i shows, or 0
    push {r4, r5, r6, r7, lr}
    sub sp, #12
    mov r4, r0
    mov r5, r1
    ldr r6, =KEYS_VIEW
    ldrb r0, [r6, #0x43]            @ the column: 1 types, 2 models (the rows show the type's models)
    subs r0, #1
    cmp r0, #1
    bhi ri_no
    movs r0, #0
    str r0, [sp, #4]
    add r0, sp, #4
    ldr r3, =SEL_BLOCK
    blx r3
    ldrb r0, [sp, #4]               @ the DSP
    cmp r0, #1
    bhi ri_no
    add r0, r6
    ldrb r1, [r0, #0x4f]
    ldrb r2, [r0, #0x51]
    cmp r1, #18
    bhi ri_no
    cmp r2, #3
    bhi ri_no
    add r1, r2, r1, lsl #2
    ldr r2, =MODEL_TABLE
    ldr r3, [r2, r1, lsl #2]        @ the list: ITEMS, or a part of it (Look A's NAM tab shows one kind's entries)
    adr.w r12, al_data
    ldr r0, [r12, #D_ITEMS]
    subs r0, r3, r0
    cmp r0, #ISPAN
    bhs ri_no
    add r2, r2, #0x130
    ldr r2, [r2, r1, lsl #2]        @ its count
    ldrb r0, [r6, #0x49]
    add r0, r4                      @ the row's index
    cmp r0, r2
    bhs ri_no
    add r0, r0, r0, lsl #1
    add r7, r3, r0, lsl #4
    ldrb r0, [r7, #0x2a]
    cmp r0, #TAG0
    bne ri_no
    ldrb r0, [r7, #0x2b]
    cmp r0, #TAG1
    bne ri_no
    movs r2, #0                     @ the row shows the entry's name (else the view is not what it says)
1:  ldrb r0, [r5, r2]
    add r1, r7, r2
    ldrb r1, [r1, #0xe]
    cmp r0, r1
    bne ri_no
    cbz r0, 2f
    adds r2, #1
    cmp r2, #(ROOM + 1)
    blo 1b
2:  mov r0, r7
    b 3f
ri_no:
    movs r0, #0
3:  add sp, #12
    pop {r4, r5, r6, r7, pc}

al_row:                             @ (row i, &hash) -> its name, 0 none: Look A's row_name, which branches here
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #8
    mov r5, r0
    mov r6, r1
    add r0, r0, r0, lsl #1
    ldr r2, =MODELS
    add r2, r2, r0, lsl #4
    ldr r4, [r2]                    @ the row's string
    and r0, r4, #0xFE000000
    cmp r0, #0x28000000
    bne r_none
    mov r0, r5
    mov r1, r4
    bl al_rowitem
    mov r8, r0
    cmp r0, #0
    beq 1f
    adr.w r12, al_data              @ ours: its whole name
    ldr r1, [r12, #D_ITEMS]
    subs r0, r8, r1
    movs r1, #ISIZE
    udiv r0, r0, r1
    movs r1, #(ROOM + 1)
    ldr r2, [r12, #D_NAMES]
    mla r4, r0, r1, r2
1:  movw r7, #5381                  @ the hash, as row_name's
    movs r0, #0
2:  ldrb r1, [r4, r0]
    cbz r1, 3f
    add r7, r7, r7, lsl #5
    add r7, r1
    adds r0, #1
    cmp r0, #(ROOM + 1)
    bne 2b
3:  ldr r1, =PICTURES_AT            @ and Block Pictures: the picture kept with it is another one
    ldr r1, [r1]
    ubfx r1, r1, #11, #1
    add r7, r7, r1, lsl #20
    cmp r8, #0
    beq 4f
    ldrb r0, [r8, #0x29]            @ and ours: its number too
    add r7, r7, r7, lsl #5
    add r7, r0
    add r7, r7, #0x5E00
4:  adr.w r3, al_data
    ldr r0, [r3, #D_NAMED]
    ldr r1, [r0, r5, lsl #2]
    cmp r1, r7
    beq 6f
    str r7, [r0, r5, lsl #2]
    cmp r8, #0
    bne 5f
    mov r0, r4
    adr.w r3, al_data
    ldr r3, [r3, #D_PON]
    blx r3
    b 7f
5:  ldrh r0, [r8, #0xc]             @ ours: the picture of its number
    movs r1, #0
    str r1, [sp]
    mov r1, sp
    mov r2, r8
    bl al_pic
    ldr r1, [sp]
    cmp r1, #36
    it ne
    movne r0, #0
7:  adr.w r1, al_data
    ldr r1, [r1, #D_PICTURED]
    str r0, [r1, r5, lsl #2]
6:  str r7, [r6]
    mov r0, r4
    b 8f
r_none:
    movs r0, #0
8:  add sp, #8
    pop {r4, r5, r6, r7, r8, pc}

al_pname:                           @ r4 an item -> r0 its name for the preview; r1..r3, r12 kept
    push.w {r1, r2, r3, r12, lr}
    add r0, r4, #0xe
    adr.w r12, al_data
    ldr r1, [r12, #D_ITEMS]
    subs r2, r4, r1
    cmp r2, #ISPAN
    bhs 1f
    ldrb r3, [r4, #0x2a]
    cmp r3, #TAG0
    bne 1f
    ldrb r3, [r4, #0x2b]
    cmp r3, #TAG1
    bne 1f
    movs r1, #ISIZE
    udiv r2, r2, r1
    movs r1, #(ROOM + 1)
    ldr r3, [r12, #D_NAMES]
    mla r0, r2, r1, r3
1:  pop.w {r1, r2, r3, r12, pc}

al_fillnow:                         @ (arg) -> the result: al_fill once, if not written yet (the RAM trial's call)
    push {r4, lr}
    adr.w r4, al_data
    ldr r0, [r4, #D_STATE]
    cbnz r0, 1f
    bl al_fill
    str r0, [r4, #D_STATE]
1:  pop {r4, pc}

al_desc:                            @ (ctx, block, out), lr the caller's: the block description (0x28148ccc's jump word
    push {r0, r1}                   @ names it); every caller but Browsing's module and those below: the old target, lr as it came
    ldr r0, =BR_LO
    cmp lr, r0
    blo 1f
    ldr r0, =BR_HI
    cmp lr, r0
    blo 2f
1:  adr.w r0, al_here_ret           @ (and the wheel's own, al_here)
    adds r0, #1
    cmp lr, r0
    beq 2f
    ldr r0, =OPEN_RET
    cmp lr, r0
    bne 4f
    ldr r0, =PAINT_HOOK
    ldrb r0, [r0, #3]
    cmp r0, #TITLE_ROW
    beq 2f
4:  pop {r0, r1}
    adr.w r12, al_data
    ldr.w pc, [r12, #D_OLDDESC]
2:  pop {r0, r1}
    push.w {r4, r5, r6, r7, r8, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    adr.w r12, al_data
    ldr r12, [r12, #D_OLDDESC]
    blx r12
    mov r7, r0
    cmp r0, #0
    blt d_ret
    cmp r6, #0
    beq d_ret
    ldrb r0, [r6]                   @ one model (not a dual block), Amp > NAM's list
    cmp r0, #0
    bne d_ret
    ldrb r0, [r6, #0xc]
    cmp r0, #12
    bne d_ret
    ldrb r0, [r6, #0xd]
    cmp r0, #2
    bne d_ret
    ldrb r0, [r6, #1]               @ its preset id (bytes 1..2: the entries' +0xc)
    ldrb r1, [r6, #2]
    orr r8, r0, r1, lsl #8
    ldr r12, =FOLDER_PTR            @ the list ours (ITEMS or a part of it: a NAM tab)
    ldr r0, [r12]
    adr.w r1, al_data
    ldr r1, [r1, #D_ITEMS]
    subs r3, r0, r1
    cmp r3, #ISPAN
    bhs d_ret
    mov r0, r4
    mov r1, r5
    bl al_model                     @ r1 the block's Model
    cmp r0, #0
    blt d_ret
    adr.w r12, al_data
    ldr r2, [r12, #D_PLACED]        @ the block type the wheel placed there, while it holds
    cbz r2, 1f
    ldr r0, [r12, #D_PBLOCK]
    cmp r0, r5
    bne 1f
    ldr r0, [r12, #D_PPID]
    cmp r0, r8
    bne 1f
    ldr r0, [r12, #D_PMODEL]
    cmp r0, r1
    bne 1f
    ldr r0, [r12, #D_PSTORED]
    ldr r3, =STORED_WORD
    ldr r3, [r3]
    cmp r0, r3
    bne 1f
    ldr r0, =MODELS_NODE
    ldr r0, [r0]
    tst r0, #1
    bne 1f
    subs r2, #1
    str r2, [r6, #0x10]
    b d_ret
1:  mov r0, r8
    bl al_find                      @ the capture it plays; none: the plain block's entry, as Look A's list opens
    cbnz r0, 3f                     @ (nam_open)
    mov r0, r8
    bl al_plain
3:  ldr r12, =FOLDER_PTR            @ its place in the list; not in this one (another tab shows it): none of its places
    ldr r1, [r12]
    ldr r2, [r12, #CNT_OFF]
    subs r0, r0, r1
    movs r1, #ISIZE
    udiv r0, r0, r1                 @ (before the list, or no entry: far past its count)
    cmp r0, r2
    it hs
    movhs r0, #0xff
    str r0, [r6, #0x10]
d_ret:
    mov r0, r7
    pop.w {r4, r5, r6, r7, r8, pc}

al_model:                           @ (ctx, block) -> r0 < 0 none, r1 the block's Model (parameter 0)
    push {lr}
    sub sp, #28                     @ sp+0 the query {-2, 0, 0}, sp+12 get_param's out (12 B)
    mvn r2, #1
    str r2, [sp]
    movs r2, #0
    str r2, [sp, #4]
    str r2, [sp, #8]
    str r2, [sp, #12]
    str r2, [sp, #16]
    mov r2, sp
    add r3, sp, #12
    ldr r12, =GET_PARAM
    blx r12
    ldr r1, [sp, #13]               @ the value: bytes 1..4
    add sp, #28
    pop {pc}

al_find:                            @ (a block's preset id, its Model) -> the whole list's entry of the capture it plays
    push {r4, r5, lr}               @ there, 0 none (r1 kept). A number has one entry, whichever of its versions the
    bl al_vers                      @ block is on (a pick, the Version knob)
    mov r5, r0
    adr.w r12, al_data
    ldr r2, [r12, #D_ITEMS]
    ldr r3, [r12, #D_COUNT]         @ (0: the list is not written)
    movw r4, #TAGS
1:  subs r3, #1
    bmi 3f
    ldrh r12, [r2, #0x2a]
    cmp r12, r4
    bne 2f
    ldrb r12, [r2, #0x29]
    cmp r12, r1
    beq 4f
2:  adds r2, #ISIZE
    b 1b
4:  ldrb r12, [r2, #VERS_AT]
    tst r12, r5
    bne 5f
3:  movs r2, #0
5:  mov r0, r2
    pop {r4, r5, pc}

al_plain:                           @ (preset id) -> the whole list's entry of that block type, 0 none
    adr.w r12, al_data
    ldr r2, [r12, #D_ITEMS]
    ldr r3, [r12, #D_COUNT]
    movw r12, #TAGS
1:  subs r3, #1
    bmi 3f
    ldrh r1, [r2, #0xc]
    cmp r1, r0
    bne 2f
    ldrh r1, [r2, #0x2a]
    cmp r1, r12
    bne 4f
2:  adds r2, #ISIZE
    b 1b
3:  movs r2, #0
4:  mov r0, r2
    bx lr

al_favname:                         @ (ctx, block, 1, out; [sp] room): BLOCK_NAME's arguments
    push {r0, r1, r2, r3, r4, lr}
    sub sp, #56                     @ the block's description (52 B)
    movs r2, #0
    movs r3, #0
1:  str r2, [sp, r3]
    adds r3, #4
    cmp r3, #56
    blo 1b
    mov r2, sp
    ldr r12, =BLOCK_DESC
    blx r12
    cmp r0, #0
    blt 3f
    ldrb r0, [sp]                   @ one model, of Amp > NAM's list
    cbnz r0, 3f
    ldrh r0, [sp, #0xc]             @ (category 12, type 2)
    movw r1, #0x020C
    cmp r0, r1
    bne 3f
    ldrd r0, r1, [sp, #56]
    bl al_model
    cmp r0, #0
    blt 3f
    ldrh r0, [sp, #1]               @ its preset id
    bl al_find
    cbnz r0, 4f
    ldrh r0, [sp, #1]               @ no capture there: the block type's name (the stock takes the id's first entry, a
    bl al_plain                     @ capture)
    cbz r0, 3f
4:
    ldr r1, [sp, #68]
    movs r3, #0
    strb r3, [r1, #SROOM]
2:  add r2, r0, r3
    ldrb r2, [r2, #0xe]
    strb r2, [r1, r3]
    adds r3, #1
    cmp r3, #SROOM
    blo 2b
    add sp, #56
    pop {r0, r1, r2, r3, r4, lr}
    movs r0, #0
    bx lr
3:  add sp, #56
    pop {r0, r1, r2, r3, r4, lr}
    ldr pc, =BLOCK_NAME

al_next:                            @ (ctx, block, out, half): in place of the wheel's call of NEXT
    push {r3, r4, r5, r6, r7, r8, r9, lr}
    ldr r8, =NEXT
    movs r9, #1
    b 1f
al_prev:                            @ and of PREV
    push {r3, r4, r5, r6, r7, r8, r9, lr}
    ldr r8, =PREV
    mov r9, #-1
1:  mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r7, r3
    bl al_here
    adr.w r12, al_data
    str r0, [r12, #D_HERE]
    mov r0, r4
    mov r1, r5
    mov r2, r6
    mov r3, r7
    blx r8
    adr.w r12, al_data
    ldr r3, [r12, #D_HERE]          @ the index + 1 it began at, 0 outside
    movs r1, #0
    str r1, [r12, #D_HERE]
    cmp r0, #0
    blt 4f
    ldrb r1, [r6]
    cbnz r1, 4f
    ldrh r1, [r6, #0xc]
    movw r2, #0x020C
    cmp r1, r2
    bne 4f                          @ (not in the folder)
    ldr r2, =FOLDER_PTR
    ldr r1, [r2]
    ldr r12, [r12, #D_ITEMS]
    cmp r1, r12
    bne 4f                          @ not the whole list of ours
    ldr r2, [r2, #CNT_OFF]
    subs r3, #1
    bpl 2f
    cmp r9, #0                      @ from outside: the first, or the last
    it lt
    movlt r3, r2
2:  add r3, r9
    cmp r3, r2
    bhs 4f                          @ (none: as the stock has it)
    add r12, r3, r3, lsl #1
    add r12, r1, r12, lsl #4
    ldrb r7, [r12, #0x28]           @ it fits
    cmp r7, #0
    beq 2b
    ldrh r12, [r12, #0xc]           @ (the model the stock came to)
    ldrh r7, [r6, #1]
    cmp r7, r12
    bne 4f
    str r3, [r6, #0x10]
4:  pop {r3, r4, r5, r6, r7, r8, r9, pc}

al_here:                            @ r4 ctx, r5 the block, r7 half -> r0 its index in the folder + 1, 0 not in it
    push {r6, lr}
    sub sp, #56
    movs r0, #0
    movs r1, #0
1:  str r0, [sp, r1]
    adds r1, #4
    cmp r1, #56
    blo 1b
    cbnz r7, 2f
    adr.w r12, al_data
    ldr r0, =FOLDER_PTR
    ldr r1, [r0]
    ldr r2, [r12, #D_ITEMS]
    cmp r1, r2
    bne 2f
    ldr r6, [r0, #CNT_OFF]
    mov r0, r4
    mov r1, r5
    mov r2, sp
    ldr r12, [r12, #D_WDESC]
    blx r12                         @ (al_desc knows this return address)
al_here_ret:
    cmp r0, #0
    blt 2f
    ldrb r0, [sp]
    cbnz r0, 2f
    ldrh r0, [sp, #0xc]
    movw r1, #0x020C
    cmp r0, r1
    bne 2f
    ldr r0, [sp, #0x10]
    cmp r0, r6
    bhs 2f
    adds r0, #1
    b 3f
2:  movs r0, #0
3:  add sp, #56
    pop {r6, pc}

@ al_fits: in the availability pass, in place of its `strb.w r0, [sp, #0x37]` after the budget check (r0 its answer;
@ [sp, #0x38] the item; r7 the block, [sp, #0x60] its model: a type byte, then its symbol). An entry of ours fits where one
@ of the versions a pick there tries does (al_wants; without the marks its own block type's or a Full): those but its own
@ are asked for by the pass's check once more, each as its block type's item (on path 1 the Full takes less than any other
@ version, and it has rules of its own). The entry waits in D_FITS meanwhile, the versions left in D_FLEFT: every pass
@ runs under the core's lock.
al_fits:
    adr.w r12, al_data
    ldr r2, [r12, #D_FITS]
    cbz r2, 1f
    str r2, [sp, #0x38]             @ another version's answer: the entry again
    ldr r3, [r12, #D_FLEFT]
    cbz r0, 3f
    b 8f
1:  ldr r2, [sp, #0x38]
    ldrh r1, [r2, #0x2a]
    movw r3, #TAGS
    cmp r1, r3
    bne 9f
    push {r0, r2, r4, lr}
    ldrh r0, [r2, #0xc]
    adr.w r1, al_pids
    bl al_bit
    mov r4, r0                      @ r4 its own block type's version
    ldrb.w r0, [sp, #(16 + 0x60)]   @ the block's (its symbol, for the description would wait for the core's lock)
    cmp r0, #SYM_TYPE
    ite eq
    ldreq r0, [sp, #(16 + 0x64)]
    movne r0, #0
    adr.w r1, al_syms
    bl al_bit
    mov r2, r0
    mov r1, r7
    ldr r0, [sp, #4]
    ldrb r0, [r0, #VERS_AT]
    bl al_wants
    orr r3, r0, r1
    cbnz r2, 2f
    and r3, r3, #1                  @ without the marks
    orrs r3, r4
2:  and r1, r3, r4                  @ 0: no pick there takes its own
    bics r3, r4
    pop {r0, r2, r4, lr}
    cmp r1, #0
    it eq
    moveq r0, #0
    cbnz r0, 9f
    adr.w r12, al_data
3:  cbz r3, 8f                      @ r0 0, r2 the entry, r3 the versions left: the next, the largest first
    rbit r1, r3
    clz r1, r1
    push {r4}
    subs r4, r3, #1
    ands r3, r4
    pop {r4}
    add r1, r12, r1, lsl #2
    cmp r1, r12
    ite eq
    ldreq r1, [r12, #D_ANCF]
    ldrne r1, [r1, #(D_ANC - 4)]
    cmp r1, #0
    beq 3b
    str r2, [r12, #D_FITS]
    str r3, [r12, #D_FLEFT]
    str r1, [sp, #0x38]
    ldr pc, =PASS_CHECK
8:  movs r1, #0
    str r1, [r12, #D_FITS]
9:  strb.w r0, [sp, #0x37]
    bx lr

al_vers:                            @ (a preset id) -> the versions (VERS_AT's bits) a block of it plays: the three Lite
    adr.w r12, al_pids              @ blocks count as one, 0 another block (r0, r2, r3, r12)
    movs r2, #0
1:  ldrh r3, [r12, r2, lsl #1]
    cmp r3, r0
    beq 2f
    adds r2, #1
    cmp r2, #5
    blo 1b
    movs r0, #0
    bx lr
2:  movs r0, #1
    lsls r0, r2
    tst r0, #(7 << 1)
    it ne
    movne r0, #(7 << 1)
    bx lr

al_desc_rest:                       @ the old target where the entry had its stock bytes: those four instructions, on
    push {r4, r5, r6, r7, lr}
    mov r6, r0
    sub sp, #0x5c
    mov r0, r1
    ldr pc, =DESC_CONT

    .ltorg
    .align 2
al_lname:
    .asciz "nam_alist"
al_cap:
    .ascii "Capture "
al_trim:
    .asciz " -_,/("
    .align 2
al_tnote:                           @ its record: {3, the switch}; 0x40 bytes are copied
    .word 3, 0
al_pids:                            @ VERS_AT's bits' preset ids: NAM A2 Full, A2 Lite, Lite 16, Lite 14, Pedal
    .hword 383, 380, 516, 572, 768
    .align 2
al_syms:                            @ their symbols (amp_list.SYMBOL_PID)
    .hword 0x1097, 0x1094, 0x109D, 0x109F, 0x109B
    .align 2
al_data:                            @ the build writes D_ITEMS .. D_ANC + 12, D_NAMES .. D_PON, D_RET4 .. D_OLDJ, D_ANCF, D_MGET ..
    .space 48 + 0x1c + 16 + 12 + MAXN + 16 + 24 + 16 + 36    @ D_FLDL; the rest run time
al_end:
