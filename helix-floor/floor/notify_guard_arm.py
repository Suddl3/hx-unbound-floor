"""Exclusive Key Listen on HelixCore's change notify (docs/KEY_LISTEN_EXCLUSIVE.md, docs/KEY_LISTEN_TEST24.md,
test build 24; replaces hook G of build 23, which sat on a call the block edit screen never uses).

Every parameter change that really changed a value, from any path (the block edit screen 0x2814b134 / 0x2814aca8 /
0x2814a3dc, the public set call 0x2813abdc -> 0x28137944, the queued / controller loop 0x2813f74c), ends with
NOTIFY = 0x2813ba7c(core, block 0..39, param*, new value*): param* = 9 bytes (u32 A; u32 B = parameter number,
0-based; u8 flag), value* = 5 bytes (type byte + 4 value bytes, zero = Off). HelixCore's lock is held as the caller
holds it, so nothing here locks.

H. NOTIFY's first 10 bytes (`push.w {r4-r8, lr}; mov r5, r0; add.w r0, r0, #0x4000`; nothing branches into them,
   all callers call the start) become `movw ip; movt ip; bx ip` -> CAVE_H (lr still the caller's).
   TRAMP (in the cave) runs those 10 bytes and continues at 0x2813ba86: the stock notify, unchanged.
   CAVE_H: r0 = TRAMP(args) (the UI learns about this change first). If B = 8 (Key Listen), the new value is non-zero
   and the block is a Hard Gate Mono with 9+ values: for every other block number 0..39 that is one too and whose
   Listen (GETTER) is non-zero: SETTER(core, &res, param*, Off) and, if that succeeded, TRAMP(core, n, param*, Off)
   (Off = the same type byte, 4 zero bytes), so the screen and the DSP follow. Returns the first r0.
   A block number is resolved as 0x28137944 does (0x2813e2e4 if core[0x5331] = 1, else 0x2813dfb8; then
   0x2813e578(core, n / 20, &res)) and tested with the lock-free item writer COPY = 0x2814019c(core, &res, buf)
   (0x122 bytes) and save_guard_arm's layout: item type 6, preset id 122, 9+ values.
   It can only ever turn Listen Off. The inner notifies go to TRAMP, not through H again.

Stack: H uses 0x160 bytes (8-byte aligned); r4..r7 restored; r1..r3, ip scratch as for any call.
"""
import excl_guard_arm as eg
import save_guard_arm as sg

NOTIFY, RESUME = 0x2813BA7C, 0x2813BA86
GETTER, SETTER, COPY = 0x2813EE40, 0x2813F3F4, 0x2814019C
RESOLVE_ALT, RESOLVE, PATH_OF, RESOLVE2 = 0x2813E2E4, 0x2813DFB8, 0x2813E500, 0x2813E578
ALT_FLAG = 0x5331                                                  # core byte: 1 -> RESOLVE_ALT (as 0x28137944)
STOCK = {NOTIFY: bytes.fromhex("2de9f041" "0546" "00f58040")}      # push.w {r4-r8,lr}; mov r5,r0; add.w r0,r0,#0x4000
LISTEN_B = sg.IDX                                                  # 8: Key Listen (value index 8, 0-based B)
BLOCKS = 40
ITEM = 0x122                                                       # the item writer fills this many (no size argument)
IP = 12
FRAME = 0x14C                                                      # + 20 pushed = 0x160
OFF, OLD, RESV, RES, CNT, NT, BUF = 0x00, 0x08, 0x10, 0x18, 0x1C, 0x20, 0x24   # frame slots
assert BUF + ITEM <= FRAME and (FRAME + 20) % 8 == 0
LT, EQ, NE, LO = 0xB, 0x0, sg.Asm.NE, sg.Asm.LO
G8 = 8                                                             # gate()'s push: frame slots are 8 further up
# build 25 (`find` = listen_table_arm's FIND): a local param reference per block (B = that model's Listen index)
FRAME_T, PRM = 0x154, 0x148                                        # + 20 pushed = 0x168
assert BUF + ITEM <= PRM and PRM + 9 <= FRAME_T and (FRAME_T + 20) % 8 == 0
HI = 0x8


def add_reg(rdn, rm): return sg._t16(0x4400 | (rdn >> 3) << 7 | rm << 3 | (rdn & 7))   # add rdn, rm


def _call(a, lit):
    a.ldr_lit(IP, lit); a.raw(sg.blx(IP))


def _nonzero4(a, base_reg, off):
    """flags Z = (bytes off+1..off+4 at base_reg are all zero); clobbers r2, r3."""
    a.raw(sg.ldrb(2, base_reg, off + 1)); a.raw(sg.ldrb(3, base_reg, off + 2)); a.raw(sg.orrs(2, 3))
    a.raw(sg.ldrb(3, base_reg, off + 3)); a.raw(sg.orrs(2, 3)); a.raw(sg.ldrb(3, base_reg, off + 4)); a.raw(sg.orrs(2, 3))


def _program(find=None, maxidx=LISTEN_B):
    if find is not None:
        return _program_table(find, maxidx)
    a = eg.Asm()
    # ---- CAVE_H: entered by bx ip from NOTIFY's start; r0..r3 = the caller's arguments, lr = the caller's return
    a.label("H")
    a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(FRAME))
    a.raw(sg.mov(4, 0)); a.raw(sg.mov(5, 1)); a.raw(sg.mov(6, 2)); a.raw(sg.mov(7, 3))
    a.bl("T")                                            # the stock notify, unchanged
    a.raw(eg.str_sp(0, RES))
    a.raw(sg.ldrb(2, 6, 4)); a.raw(sg.cmpi(2, LISTEN_B)); a.bcc(NE, "done")         # B = 8
    a.raw(sg.ldrb(2, 6, 5)); a.raw(sg.ldrb(3, 6, 6)); a.raw(sg.orrs(2, 3))
    a.raw(sg.ldrb(3, 6, 7)); a.raw(sg.orrs(2, 3)); a.bcc(NE, "done")
    _nonzero4(a, 7, 0); a.bcc(EQ, "done")                # the new value is On
    a.raw(sg.mov(1, 5)); a.bl("gate"); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, "done")      # this block a Hard Gate?
    a.raw(eg.add_rd_sp(1, OFF)); a.raw(sg.ldrb(2, 7, 0)); a.raw(eg.strb(2, 1, 0))   # Off: same type, 4 zeros
    a.raw(sg.movs(2, 0))
    for k in range(1, 5):
        a.raw(eg.strb(2, 1, k))
    a.raw(eg.str_sp(2, CNT))                             # n = 0
    a.label("loop")
    a.raw(eg.ldr_sp(1, CNT)); a.raw(eg.cmp_reg(1, 5)); a.bcc(EQ, "next")
    a.bl("gate"); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, "next")                           # leaves res at RESV
    a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(1, RESV)); a.raw(sg.mov(2, 6)); a.raw(eg.add_rd_sp(3, OLD))
    _call(a, "getter"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "next")
    a.raw(eg.add_rd_sp(1, OLD)); _nonzero4(a, 1, 0); a.bcc(EQ, "next")             # already Off
    a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(1, RESV)); a.raw(sg.mov(2, 6)); a.raw(eg.add_rd_sp(3, OFF))
    _call(a, "setter"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "next")
    a.raw(sg.mov(0, 4)); a.raw(eg.ldr_sp(1, CNT)); a.raw(sg.mov(2, 6)); a.raw(eg.add_rd_sp(3, OFF))
    a.bl("T")                                            # tell the UI (result ignored)
    a.label("next")
    a.raw(eg.ldr_sp(1, CNT)); a.raw(sg.addsi(1, 1)); a.raw(eg.str_sp(1, CNT))
    a.raw(sg.cmpi(1, BLOCKS)); a.bcc(NE, "loop")
    a.label("done")
    a.raw(eg.ldr_sp(0, RES)); a.raw(eg.add_sp(FRAME)); a.raw(eg.pop_r4_r7_pc())
    # ---- gate(r1 = block number) -> r0 = 1 if a Hard Gate Mono with 9+ values; res at RESV; r4 = core
    a.label("gate")
    a.raw(eg.push_r3_lr())                               # 8 bytes: stack stays 8-aligned
    a.raw(eg.str_sp(1, G8 + NT))
    a.raw(sg.movw(3, ALT_FLAG)); a.raw(add_reg(3, 4)); a.raw(sg.ldrb(3, 3, 0))
    a.raw(sg.mov(0, 1)); a.raw(eg.add_rd_sp(1, G8 + RESV))
    a.ldr_lit(IP, "resolve"); a.raw(sg.cmpi(3, 1)); a.bcc(NE, "plain")
    a.ldr_lit(IP, "resolve_alt")
    a.label("plain")
    a.raw(sg.blx(IP))                                    # resolver(n, &res)
    a.raw(sg.cmpi(0, 0)); a.bcc(LT, "no")
    a.raw(eg.ldr_sp(0, G8 + NT)); _call(a, "path_of")    # n / 20
    a.raw(sg.mov(1, 0)); a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(2, G8 + RESV)); _call(a, "resolve2")
    a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(1, G8 + RESV)); a.raw(eg.add_rd_sp(2, G8 + BUF))
    _call(a, "copy"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "no")
    a.raw(eg.add_rd_sp(2, G8 + BUF))
    a.raw(sg.ldrb(3, 2, 0)); a.raw(sg.cmpi(3, sg.BLOCK_TYPE)); a.bcc(NE, "no")
    a.raw(sg.ldrb(3, 2, 5 + 0x0B)); a.raw(sg.cmpi(3, sg.NMIN)); a.bcc(LO, "no")
    a.raw(sg.ldrb(3, 2, 5 + 1)); a.raw(sg.cmpi(3, sg.PID)); a.bcc(NE, "no")
    a.raw(sg.ldrb(3, 2, 5 + 2)); a.raw(sg.ldrb(0, 2, 5 + 3)); a.raw(sg.orrs(3, 0))
    a.raw(sg.ldrb(0, 2, 5 + 4)); a.raw(sg.orrs(3, 0)); a.bcc(NE, "no")
    a.raw(sg.movs(0, 1)); a.raw(eg.pop_r3_pc())
    a.label("no")
    a.raw(sg.movs(0, 0)); a.raw(eg.pop_r3_pc())
    # ---- TRAMP: NOTIFY's 10 stock bytes, then on into NOTIFY
    a.label("T")
    a.raw(STOCK[NOTIFY])
    a.ldr_lit(15, "resume")                              # ldr.w pc, =0x2813ba87
    for name, va in (("getter", GETTER), ("setter", SETTER), ("copy", COPY), ("resolve_alt", RESOLVE_ALT),
                     ("resolve", RESOLVE), ("path_of", PATH_OF), ("resolve2", RESOLVE2), ("resume", RESUME)):
        a.word(name, va | 1)
    return a


def _program_table(find, maxidx):
    """Build 25: as _program, with the Listen-model table: a block is a Listen block when FIND matches its body;
    the change must set that model's Listen index; each other block is set through a local copy of the caller's
    param reference with B = its own model's index, value Off of the type its Listen has now."""
    a = eg.Asm()
    a.label("H")
    a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(FRAME_T))
    a.raw(sg.mov(4, 0)); a.raw(sg.mov(5, 1)); a.raw(sg.mov(6, 2)); a.raw(sg.mov(7, 3))
    a.bl("T")                                            # the stock notify, unchanged
    a.raw(eg.str_sp(0, RES))
    a.raw(sg.ldrb(2, 6, 5)); a.raw(sg.ldrb(3, 6, 6)); a.raw(sg.orrs(2, 3))
    a.raw(sg.ldrb(3, 6, 7)); a.raw(sg.orrs(2, 3)); a.bcc(NE, "done")               # B < 256
    a.raw(sg.ldrb(2, 6, 4)); a.raw(sg.cmpi(2, maxidx)); a.bcc(HI, "done")          # B <= the largest Listen index
    _nonzero4(a, 7, 0); a.bcc(EQ, "done")                # the new value is On
    a.raw(sg.mov(1, 5)); a.bl("gate"); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, "done")      # a Listen model?
    a.raw(_subs1(0)); a.raw(sg.ldrb(2, 6, 4)); a.raw(eg.cmp_reg(2, 0)); a.bcc(NE, "done")   # B = its Listen
    a.raw(eg.add_rd_sp(1, PRM))
    for k in range(9):                                   # local param reference = the caller's
        a.raw(sg.ldrb(2, 6, k)); a.raw(eg.strb(2, 1, k))
    a.raw(eg.add_rd_sp(1, OFF)); a.raw(sg.movs(2, 0))
    for k in range(1, 5):
        a.raw(eg.strb(2, 1, k))
    a.raw(eg.str_sp(2, CNT))                             # n = 0
    a.label("loop")
    a.raw(eg.ldr_sp(1, CNT)); a.raw(eg.cmp_reg(1, 5)); a.bcc(EQ, "next")
    a.bl("gate"); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, "next")                           # leaves res at RESV
    a.raw(_subs1(0)); a.raw(eg.add_rd_sp(1, PRM)); a.raw(eg.strb(0, 1, 4))          # B = this model's Listen
    a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(1, RESV)); a.raw(eg.add_rd_sp(2, PRM)); a.raw(eg.add_rd_sp(3, OLD))
    _call(a, "getter"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "next")
    a.raw(eg.add_rd_sp(1, OLD)); _nonzero4(a, 1, 0); a.bcc(EQ, "next")             # already Off
    a.raw(eg.add_rd_sp(1, OLD)); a.raw(sg.ldrb(2, 1, 0))
    a.raw(eg.add_rd_sp(1, OFF)); a.raw(eg.strb(2, 1, 0))                            # Off: its own type, 4 zeros
    a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(1, RESV)); a.raw(eg.add_rd_sp(2, PRM)); a.raw(eg.add_rd_sp(3, OFF))
    _call(a, "setter"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "next")
    a.raw(sg.mov(0, 4)); a.raw(eg.ldr_sp(1, CNT)); a.raw(eg.add_rd_sp(2, PRM)); a.raw(eg.add_rd_sp(3, OFF))
    a.bl("T")                                            # tell the UI (result ignored)
    a.label("next")
    a.raw(eg.ldr_sp(1, CNT)); a.raw(sg.addsi(1, 1)); a.raw(eg.str_sp(1, CNT))
    a.raw(sg.cmpi(1, BLOCKS)); a.bcc(NE, "loop")
    a.label("done")
    a.raw(eg.ldr_sp(0, RES)); a.raw(eg.add_sp(FRAME_T)); a.raw(eg.pop_r4_r7_pc())
    # ---- gate(r1 = block number) -> r0 = its Listen index + 1, or 0; res at RESV; r4 = core
    a.label("gate")
    a.raw(eg.push_r3_lr())
    a.raw(eg.str_sp(1, G8 + NT))
    a.raw(sg.movw(3, ALT_FLAG)); a.raw(add_reg(3, 4)); a.raw(sg.ldrb(3, 3, 0))
    a.raw(sg.mov(0, 1)); a.raw(eg.add_rd_sp(1, G8 + RESV))
    a.ldr_lit(IP, "resolve"); a.raw(sg.cmpi(3, 1)); a.bcc(NE, "plain")
    a.ldr_lit(IP, "resolve_alt")
    a.label("plain")
    a.raw(sg.blx(IP))                                    # resolver(n, &res)
    a.raw(sg.cmpi(0, 0)); a.bcc(LT, "no")
    a.raw(eg.ldr_sp(0, G8 + NT)); _call(a, "path_of")    # n / 20
    a.raw(sg.mov(1, 0)); a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(2, G8 + RESV)); _call(a, "resolve2")
    a.raw(sg.mov(0, 4)); a.raw(eg.add_rd_sp(1, G8 + RESV)); a.raw(eg.add_rd_sp(2, G8 + BUF))
    _call(a, "copy"); a.raw(sg.cmpi(0, 0)); a.bcc(LT, "no")
    a.raw(eg.add_rd_sp(2, G8 + BUF))
    a.raw(sg.ldrb(3, 2, 0)); a.raw(sg.cmpi(3, sg.BLOCK_TYPE)); a.bcc(NE, "no")
    a.raw(sg.addsi(2, 5))                                # r2 = the body
    _call(a, "find"); a.raw(sg.cmpi(3, 0)); a.bcc(EQ, "no")   # (FIND keeps r0, r1; the result is r3)
    a.raw(sg.ldrb(0, 3, 2)); a.raw(sg.addsi(0, 1)); a.raw(eg.pop_r3_pc())
    a.label("no")
    a.raw(sg.movs(0, 0)); a.raw(eg.pop_r3_pc())
    # ---- TRAMP: NOTIFY's 10 stock bytes, then on into NOTIFY
    a.label("T")
    a.raw(STOCK[NOTIFY])
    a.ldr_lit(15, "resume")                              # ldr.w pc, =0x2813ba87
    for name, va in (("getter", GETTER), ("setter", SETTER), ("copy", COPY), ("resolve_alt", RESOLVE_ALT),
                     ("resolve", RESOLVE), ("path_of", PATH_OF), ("resolve2", RESOLVE2), ("resume", RESUME),
                     ("find", find)):
        a.word(name, va | 1)
    return a


def _subs1(rd): return sg._t16(0x3800 | rd << 8 | 1)                # subs rd, #1


def build(find=None, maxidx=LISTEN_B):
    """-> (code, offset of CAVE_H) for a word-aligned base (the code is position independent). `find`:
    listen_table_arm's FIND (build 25) and the table's largest Listen index; else Hard Gate Mono only."""
    return _program(find, maxidx).assemble(0), 0


def site_patches(cave_h):
    t = cave_h | 1
    return {NOTIFY: sg.movw(IP, t & 0xFFFF) + sg.movt(IP, t >> 16) + eg.bx(IP)}


def apply(im, put, log, find=None, maxidx=LISTEN_B):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"notify site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, oh = build(find, maxidx)
    va = put(code)
    assert va % 4 == 0 and _program(find, maxidx).assemble(va) == code       # position independent
    for site, b in site_patches(va + oh).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen exclusive (notify): {len(code)} B at {va:#x}; site {NOTIFY:#x} (change notify, wrapped; "
               f"trampoline -> {RESUME:#x})" + (f"; model table FIND {find:#x}" if find is not None else ""))
    return va, oh, find, maxidx


def verify(im, va, oh, find=None, maxidx=LISTEN_B):
    code = build(find, maxidx)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + oh).items():
        assert im.rd(site, len(b)) == b
