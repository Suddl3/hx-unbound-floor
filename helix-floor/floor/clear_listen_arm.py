"""Clear Listen: an Action menu item that turns Key Listen Off in every block (key_listen_arm.py).

The block Action panel (ACTION on a selected block) has 2 pages of 6 slots for a normal processing block; items are
`page * 6 + slot`, stock items 0..7, page 2 slots 2..5 empty. Clear Listen is on page 2, slot 3
(item 8, slot index 2). It is drawn as text ("Clear / Listen"), the way stock draws Snapshot Bypass in slot 4:
the image store's index partition has no room for a new picture for it.

I. Draw, 0x280acb44 (view in r7, page at view + 0x61): every page ends at DRAW_SITE = 0x280accb4 (`movs r1, #0;
   mov r0, r1; bl 0x280cda90`, 8 bytes; nothing branches into them) -> `ldr.w pc, [pc]; .word CAVE_I`.
   CAVE_I: if page = 1 (only possible with 2 pages: the draw clamps it), show slot 2's text widget with Snapshot
   Bypass's calls and colours (0x280acef8..0x280acf70): show, colours, label "Clear\\nListen", ring 0, value "".
   Then the stock `0x280cda90(0, 0)` and on at 0x280accbc. Every redraw (page change, close) clears every widget
   first (0x280adca8 -> 0x280ccc68), so the label never shows on page 1 or outside the panel.

J. Press, 0x280afffc (item in r7, view in r5): PRESS_SITE = 0x280b040a (`cmp r7, #7; bhi.w 0x280b069c;
   tbh [pc, r7, lsl #1]`, 10 bytes; nothing branches into them) -> `movw ip; movt ip; bx ip` -> CAVE_J.
   CAVE_J: item 0..7 -> the stock item's code (the same target the tbh picks, from a copy of its table checked
   against stock; every target's first instruction ignores r0..r3 and flags); item > 8 -> 0x280b069c (stock
   error -30, stays in the panel). Item 8 = Clear Listen: for every block 0..39 (but each path's
   positions 10 and 19, the path ends) whose item copy
   (COPY = 0x281384b0(handle, n, buf, 0x122)) is a block (type 6) with a row in the Listen-model table (FIND):
   read Listen with the public getter GET = 0x2813aab8(handle, n, {A = -2, B = its Listen index, 0}, out) and, if
   it is On, set Off (its type byte, 4 zero bytes) with the public set SET = 0x2813abdc (hook S passes Off
   unchanged; hook H does nothing for Off). Then the message "Key Listen Off" (MSG = 0x280cd194(text, 1000), as
   User Default's "Model settings saved as user default!") and on at 0x280b0568 (page = 0; redraw; the panel
   closes), as User Default does. It can only ever turn Listen Off.
   The press runs in the UI task: only public calls, each takes HelixCore's lock itself (User Default's copy and the
   panel's own getter do the same here).

Stack: J uses 0x150 bytes (8-byte aligned); r4..r7 restored (r7 = the position counter). I uses no stack.
"""
import struct

import excl_guard_arm as eg
import key_words
import listen_table_arm as lt
import save_guard_arm as sg

# ---- draw (I)
DRAW_SITE, DRAW_RESUME, SLOTS_END = 0x280ACCB4, 0x280ACCBC, 0x280CDA90
SHOW, BG, EDGE, FG, LABEL_C, VALUE_C, LABEL, RING, VALUE = (0x280CDE7C, 0x280CD954, 0x280CD96C, 0x280CD93C,
                                                             0x280CDE4C, 0x280CD88C, 0x280CD804, 0x280CD8C4,
                                                             0x280CDE30)
GREY, DARK, WHITE = 0x00B1B1B1, 0x004D4D4D, 0x00FFFFFF
PAGE_OFF = 0x61                                                    # view byte: Action panel page
SLOT = 2                                                           # page 2, third slot (owner: "slot 3")
TEXT = b"Clear\nListen"
# ---- press (J)
PRESS_SITE, JT, BAD, DONE = 0x280B040A, 0x280B0414, 0x280B069C, 0x280B0568
ITEMS = (0x280B075E, 0x280B0806, 0x280B06C4, 0x280B067C, 0x280B069C, 0x280B05E6, 0x280B0570, 0x280B04DC)
ITEM_CLEAR = 8
HANDLE, COPY, GET, SET, MSG = 0x28114A1C, 0x281384B0, 0x2813AAB8, 0x2813ABDC, 0x280CD194
MSG_TEXT, MSG_MS = f"{key_words.WORD} Listen Off".encode(), 1000
# param A = -2, as the panel's own getter (0x280ad9f4) for a normal block. Not -3: the getter (0x2813ee40) and the
# setter (0x2813f3f4) take A = -3 on a block as "its second model" (r2 = 1), which a one-model block such as a Hard
# Gate doesn't have, so the read fails (on a Floor: message shown, Listen stayed On).
A_BLOCK = 0xFFFFFFFE
BLOCKS, ITEM, BLOCK_TYPE = 40, 0x122, sg.BLOCK_TYPE
PER_PATH, SKIP_POS = 20, (10, 19)                                  # path ends: stock (0x280b051a, 0x2813aad2) special-cases them
STOCK = {DRAW_SITE: bytes.fromhex("0021" "0846" "20f0eafe"),      # movs r1,#0; mov r0,r1; bl 0x280cda90
         PRESS_SITE: bytes.fromhex("072f" "00f24681" "dfe817f0")}  # cmp r7,#7; bhi.w 0x280b069c; tbh [pc,r7,lsl#1]
IP = 12
FRAME = 0x13C                                                      # + 20 pushed = 0x150
PRM, OLD, BUF = 0x00, 0x0C, 0x14                                   # frame: param (9), value (5), item copy
assert BUF + ITEM <= FRAME and (FRAME + 20) % 8 == 0
EQ, NE, LT, HI = 0x0, 0x1, 0xB, 0x8


def _call(a, lit):
    a.ldr_lit(IP, lit); a.raw(sg.blx(IP))


def _words(a, name, data):
    """`data` + NUL as consecutive words, the first labelled `name` (word aligned: adr / literal targets)."""
    data += bytes(4 - len(data) % 4)
    for k in range(0, len(data), 4):
        a.word(name if k == 0 else f"{name}_{k}", struct.unpack("<I", data[k:k + 4])[0])


def _program_i():
    a = lt.Asm()
    a.label("I")
    a.raw(sg.mov(3, 7)); a.raw(sg.addsi(3, PAGE_OFF)); a.raw(sg.ldrb(3, 3, 0))
    a.raw(sg.cmpi(3, 1)); a.bcc(NE, "end")                                         # page 2 only
    for fn, arg in (("show", None), ("bg", "grey"), ("edge", "dark"), ("fg", "white"), ("label_c", "grey"),
                    ("value_c", "white"), ("label", "text"), ("ring", None), ("value", "empty")):
        a.raw(sg.movs(0, SLOT))
        if fn == "show":
            a.raw(sg.movs(1, 1))
        elif fn == "ring":
            a.raw(sg.movs(1, 0))                                                    # 0.0f
        elif arg in ("text", "empty"):
            a.adr(1, arg)
        else:
            a.ldr_lit(1, arg)
        _call(a, fn)
    a.label("end")
    a.raw(sg.movs(1, 0)); a.raw(sg.mov(0, 1)); _call(a, "slots_end")                # the stock 8 bytes
    a.ldr_lit(15, "resume")
    for name, va in (("show", SHOW), ("bg", BG), ("edge", EDGE), ("fg", FG), ("label_c", LABEL_C),
                     ("value_c", VALUE_C), ("label", LABEL), ("ring", RING), ("value", VALUE),
                     ("slots_end", SLOTS_END), ("resume", DRAW_RESUME)):
        a.word(name, va | 1)
    a.word("grey", GREY); a.word("dark", DARK); a.word("white", WHITE)
    _words(a, "text", TEXT)
    _words(a, "empty", b"")
    return a


def scan(a, on_found):
    """The block scan (frame: PRM / OLD / BUF on sp; r4 = handle, r5 = n, r6 = Listen index, r7 = position):
    for every block 0..39 but the path ends that is a block with a table row and whose Listen reads On, emit
    on_found(a) (r1 = &its value); then on to the next block. Labels: loop, next, same. Needs the literals
    handle, copy, find, get."""
    _call(a, "handle"); a.raw(sg.mov(4, 0))
    a.raw(sg.movs(5, 0))                                 # n
    a.raw(sg.movs(7, 0))                                 # n's position in its path (n % 20)
    a.label("loop")
    for p in SKIP_POS:
        a.raw(sg.cmpi(7, p)); a.bcc(EQ, "next")
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 5)); a.raw(eg.add_rd_sp(2, BUF)); a.raw(sg.movw(3, ITEM))
    _call(a, "copy"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "next")
    a.raw(eg.add_rd_sp(2, BUF)); a.raw(sg.ldrb(3, 2, 0)); a.raw(sg.cmpi(3, BLOCK_TYPE)); a.bcc(NE, "next")
    a.raw(sg.addsi(2, 5))                                # r2 = the body
    _call(a, "find"); a.raw(sg.cmpi(3, 0)); a.bcc(EQ, "next")
    a.raw(sg.ldrb(6, 3, 2))                              # r6 = its Listen index
    a.raw(eg.add_rd_sp(1, PRM))
    a.raw(sg.movs(2, A_BLOCK & 0xFF)); a.raw(eg.strb(2, 1, 0)); a.raw(sg.movs(2, 0xFF))
    for k in (1, 2, 3):
        a.raw(eg.strb(2, 1, k))
    a.raw(eg.strb(6, 1, 4)); a.raw(sg.movs(2, 0))
    for k in (5, 6, 7, 8):
        a.raw(eg.strb(2, 1, k))
    a.raw(eg.add_rd_sp(3, OLD))
    for k in range(5):
        a.raw(eg.strb(2, 3, k))                          # out = 0 (a failed read leaves Off)
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 5)); a.raw(eg.add_rd_sp(2, PRM))
    _call(a, "get"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "next")
    a.raw(eg.add_rd_sp(1, OLD))
    a.raw(sg.ldrb(2, 1, 1)); a.raw(sg.ldrb(3, 1, 2)); a.raw(sg.orrs(2, 3))
    a.raw(sg.ldrb(3, 1, 3)); a.raw(sg.orrs(2, 3)); a.raw(sg.ldrb(3, 1, 4)); a.raw(sg.orrs(2, 3))
    a.bcc(EQ, "next")                                    # already Off
    on_found(a)                                          # r1 = &value (On); r4 handle, r5 n
    a.label("next")
    a.raw(sg.addsi(7, 1)); a.raw(sg.cmpi(7, PER_PATH)); a.bcc(NE, "same")
    a.raw(sg.movs(7, 0))
    a.label("same")
    a.raw(sg.addsi(5, 1)); a.raw(sg.cmpi(5, BLOCKS)); a.bcc(NE, "loop")


def _set_off(a):
    a.raw(sg.movs(2, 0))
    for k in range(1, 5):
        a.raw(eg.strb(2, 1, k))                          # Off: its own type byte, 4 zeros
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 5)); a.raw(eg.add_rd_sp(2, PRM)); a.raw(eg.add_rd_sp(3, OLD))
    _call(a, "set")                                      # result ignored


def _program_j(find):
    a = lt.Asm()
    a.label("J")
    a.raw(sg.cmpi(7, ITEM_CLEAR)); a.bcc(EQ, "clear"); a.bcc(HI, "bad")
    a.adr(3, "jt")
    for _ in range(4):
        a.raw(lt.add_reg(3, 7))                                                      # r3 = jt + 4 * item
    a.raw(sg._t16(0x6800 | 3 << 3 | 3))                                             # ldr r3, [r3]
    a.raw(eg.bx(3))
    a.label("bad")
    a.ldr_lit(15, "bad_w")
    a.label("clear")
    a.ldr_lit(14, "done")                                # pop {..., pc} below continues at 0x280b0568
    a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(FRAME))
    scan(a, _set_off)
    a.adr(0, "msg"); a.raw(sg.movw(1, MSG_MS)); _call(a, "msg_fn")
    a.raw(eg.add_sp(FRAME)); a.raw(eg.pop_r4_r7_pc())    # -> 0x280b0568: page = 0, redraw, the panel closes
    for k, t in enumerate(ITEMS):
        a.word("jt" if k == 0 else f"jt{k}", t | 1)
    for name, va in (("bad_w", BAD), ("done", DONE), ("handle", HANDLE), ("copy", COPY), ("find", find),
                     ("get", GET), ("set", SET), ("msg_fn", MSG)):
        a.word(name, va | 1)
    _words(a, "msg", MSG_TEXT)
    return a


def build(find):
    """-> (code, offset of CAVE_I, offset of CAVE_J) for a word-aligned base (position independent)."""
    ci = _program_i().assemble(0)
    ci += bytes((-len(ci)) % 4)
    return ci + _program_j(find).assemble(0), 0, len(ci)


def site_patches(cave_i, cave_j):
    j = cave_j | 1
    return {DRAW_SITE: bytes.fromhex("dff800f0") + struct.pack("<I", cave_i | 1),   # ldr.w pc, [pc] ; .word
            PRESS_SITE: sg.movw(IP, j & 0xFFFF) + sg.movt(IP, j >> 16) + eg.bx(IP)}


def stock_items(im):
    """The 8 targets of the stock tbh at PRESS_SITE + 6."""
    return tuple(JT + 2 * struct.unpack("<H", im.rd(JT + 2 * k, 2))[0] for k in range(8))


def apply(im, put, log, find):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"Clear Listen site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    assert stock_items(im) == ITEMS, [hex(t) for t in stock_items(im)]
    code, oi, oj = build(find)
    va = put(code)
    assert va % 4 == 0 and DRAW_SITE % 4 == 0
    ci = _program_i().assemble(va)
    assert ci == code[:len(ci)]
    assert _program_j(find).assemble(va + oj) == code[oj:]                 # position independent
    for site, b in site_patches(va + oi, va + oj).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Clear Listen (hooks I + J): {len(code)} B at {va:#x}; draw {DRAW_SITE:#x} -> {va + oi:#x} "
               f"(page 2 slot {SLOT + 1}: text), press {PRESS_SITE:#x} -> {va + oj:#x} (item {ITEM_CLEAR}); "
               f"table FIND {find:#x}")
    return va, oi, oj, find


def verify(im, va, oi, oj, find):
    code = build(find)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + oi, va + oj).items():
        assert im.rd(site, len(b)) == b


# ---- Clear Listen on every Action panel
# The draw gives an empty position, path Input / Output and split / merge 1 page (0x280acbdc: `movs r0, #1;
# movs r1, #0; mov r2, r0` = page count 1, clamp the page to 0) and a processing block 2 (0x280ace9c: `movs r0, #2;
# movs r1, #1; mov r2, r0; b 0x280acbe2`). Both continue at 0x280acbe2. Patched, the 1-page entry is the 2-page one,
# byte for byte, so every panel has page 2 and hook I draws Clear Listen there. Stock already draws page 2's items
# for those positions greyed (Factory Default 0x132, User Default 0x159: the empty / I/O / split / merge / path-end
# tests at 0x280accd6 and 0x280acc8a), and their presses refuse them the same way (0x280b0570, 0x280b04dc -> the
# error path, the panel stays open). Branches into 0x280acbdc..0x280acbe1: only to 0x280acbdc (4, checked offline).
ONE_PAGE, TWO_PAGE, TWO_PAGE_B = 0x280ACBDC, 0x280ACE9C, 0x280ACEA2
ONE_PAGE_STOCK = bytes.fromhex("0120" "0021" "0246")             # movs r0,#1; movs r1,#0; mov r2,r0
ONE_PAGE_NEW = bytes.fromhex("0220" "0121" "0246")               # movs r0,#2; movs r1,#1; mov r2,r0


def apply_all_panels(im, log):
    got = im.rd(ONE_PAGE, 6)
    assert got == ONE_PAGE_STOCK, f"1-page entry {ONE_PAGE:#x} is not stock: {got.hex()}"
    assert im.rd(TWO_PAGE, 6) == ONE_PAGE_NEW, "the 2-page entry is not what the patch copies"
    assert im.rd(TWO_PAGE_B, 2) == bytes.fromhex("9ee6"), "the 2-page entry doesn't continue at 0x280acbe2"
    im.wr(ONE_PAGE, ONE_PAGE_NEW)
    log.append(f"Clear Listen on every panel: {ONE_PAGE:#x} 1 page -> 2 (as {TWO_PAGE:#x})")


def verify_all_panels(im):
    assert im.rd(ONE_PAGE, 6) == ONE_PAGE_NEW
