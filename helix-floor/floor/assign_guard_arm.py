"""Key Listen assignments guard, hook S (docs/KEY_LISTEN_ASSIGN.md, docs/KEY_LISTEN_TEST26.md, test build 26).

Only the block edit screen may turn Key Listen On. GK25 on the unit (2026-11-28): "Snapshots can change key listen":
a snapshot recall turns Listen On, because snapshot values and controller ranges are stored apart from the block
body (KEY_LISTEN_SAVE_GUARD.md), which hooks A..F zero.

Snapshot recall (snapshotModel.c 0x280db1ec, both of its sets), the Command Center (0x280a7950), the USB editor
(0x280f4b64) and pedal edit (0x280b92a8) set values through the public set call SET = 0x2813abdc(handle, block 0..39,
param*, value*). The block edit screen's knob does not (0x2814b134, GK23), so a clamp in SET leaves the knob alone.

S. SET's first 10 bytes (`push.w {r4-r9, lr}; mov r7, r0; sub sp, #0x14; mov r0, r1`: the site and trampoline of
   GK23's hook G) become `movw ip; movt ip; bx ip` -> CAVE_S (lr still the caller's). TRAMP runs those 10 bytes and
   continues at 0x2813abe6: the stock call.
   CAVE_S, before the stock call: if B's bytes 1..3 are zero, B <= the table's largest Listen index, the value's 4
   bytes are not all zero, the block copy COPY = 0x281384b0(handle, block, buf, 0x122) works, the item is a block
   (type 6) whose body has a row in the Listen-model table (FIND, listen_table_arm) and B is that row's Listen
   index: the call goes on with a local value Off (the caller's type byte, 4 zero bytes). Otherwise it goes on with
   the caller's value. A is not tested (hook H doesn't either; COPY rejects path input / output numbers).
   The caller's param and value bytes are never written. It can only ever turn Listen Off.
   HelixCore's lock is free here (SET and COPY each take it themselves; hook G called COPY at the same point).

Stack: S uses 0x140 bytes (8-byte aligned); r4..r7 restored; r1..r3, ip scratch as for any call.
"""
import excl_guard_arm as eg
import save_guard_arm as sg

SET, RESUME, COPY = eg.SET, eg.RESUME, eg.COPY
STOCK = eg.STOCK
ITEM, IP = 0x122, 12
FRAME = 0x12C                                                      # + 20 pushed = 0x140
OFF, BUF = 0x00, 0x08                                              # frame: Off value (8), item copy
assert BUF + ITEM <= FRAME and (FRAME + 20) % 8 == 0
EQ, NE, HI = 0x0, 0x1, 0x8


def _program(find, maxidx):
    assert 0 < maxidx < 256
    a = eg.Asm()
    # ---- CAVE_S: entered by bx ip from SET's start; r0..r3 = the caller's arguments, lr = the caller's return
    a.label("S")
    a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(FRAME))
    a.raw(sg.mov(4, 0)); a.raw(sg.mov(5, 1)); a.raw(sg.mov(6, 2)); a.raw(sg.mov(7, 3))
    a.raw(sg.ldrb(2, 6, 5)); a.raw(sg.ldrb(3, 6, 6)); a.raw(sg.orrs(2, 3))           # B < 256
    a.raw(sg.ldrb(3, 6, 7)); a.raw(sg.orrs(2, 3)); a.bcc(NE, "go")
    a.raw(sg.ldrb(2, 6, 4)); a.raw(sg.cmpi(2, maxidx)); a.bcc(HI, "go")            # B <= largest Listen index
    a.raw(sg.ldrb(2, 7, 1)); a.raw(sg.ldrb(3, 7, 2)); a.raw(sg.orrs(2, 3))           # value On?
    a.raw(sg.ldrb(3, 7, 3)); a.raw(sg.orrs(2, 3)); a.raw(sg.ldrb(3, 7, 4)); a.raw(sg.orrs(2, 3))
    a.bcc(EQ, "go")
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 5)); a.raw(eg.add_rd_sp(2, BUF)); a.raw(sg.movw(3, ITEM))
    a.ldr_lit(IP, "copy"); a.raw(sg.blx(IP))             # COPY(handle, block, buf, 0x122)
    a.raw(sg.cmpi(0, 0)); a.bcc(eg.LT, "go")
    a.raw(eg.add_rd_sp(2, BUF))
    a.raw(sg.ldrb(3, 2, 0)); a.raw(sg.cmpi(3, sg.BLOCK_TYPE)); a.bcc(NE, "go")
    a.raw(sg.addsi(2, 5))                                # r2 = the body
    a.ldr_lit(IP, "find"); a.raw(sg.blx(IP))             # r3 = row or 0
    a.raw(sg.cmpi(3, 0)); a.bcc(EQ, "go")
    a.raw(sg.ldrb(3, 3, 2)); a.raw(sg.ldrb(2, 6, 4)); a.raw(eg.cmp_reg(2, 3)); a.bcc(NE, "go")
    a.raw(eg.add_rd_sp(3, OFF)); a.raw(sg.ldrb(2, 7, 0)); a.raw(eg.strb(2, 3, 0))   # Off: same type, 4 zeros
    a.raw(sg.movs(2, 0))
    for k in range(1, 5):
        a.raw(eg.strb(2, 3, k))
    a.raw(sg.mov(7, 3))
    a.label("go")
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 5)); a.raw(sg.mov(2, 6)); a.raw(sg.mov(3, 7))
    a.bl("T")                                            # the stock set
    a.raw(eg.add_sp(FRAME)); a.raw(eg.pop_r4_r7_pc())
    # ---- TRAMP: SET's 10 stock bytes, then on into SET
    a.label("T")
    a.raw(STOCK[SET])
    a.ldr_lit(15, "resume")                              # ldr.w pc, =0x2813abe7
    a.word("copy", COPY | 1)
    a.word("find", find | 1)
    a.word("resume", RESUME | 1)
    return a


def build(find, maxidx):
    """-> (code, offset of CAVE_S) for a word-aligned base (position independent: FIND is an absolute literal)."""
    return _program(find, maxidx).assemble(0), 0


def site_patches(cave_s):
    return eg.site_patches(cave_s)


def apply(im, put, log, find, maxidx):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"assign guard site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, os_ = build(find, maxidx)
    va = put(code)
    assert va % 4 == 0 and _program(find, maxidx).assemble(va) == code
    for site, b in site_patches(va + os_).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen assignments guard (hook S): {len(code)} B at {va:#x}; site {SET:#x} (public set call: "
               f"Listen On -> Off; trampoline -> {RESUME:#x}); table FIND {find:#x}, max index {maxidx}")
    return va, os_, find, maxidx


def verify(im, va, os_, find, maxidx):
    code = build(find, maxidx)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + os_).items():
        assert im.rd(site, len(b)) == b
