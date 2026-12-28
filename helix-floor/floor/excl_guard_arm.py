"""Exclusive Key Listen, main-program part (docs/KEY_LISTEN_EXCLUSIVE.md, docs/KEY_LISTEN_TEST23.md, test build 23).

Turning Key Listen On in one Hard Gate Mono turns it Off in every other one, through HelixCore's own set call, so
the screen and the DSP follow.

Every parameter set from the front panel (knob code 0x280a7950), snapshot recall (0x280db1ec), the USB editor
(0x280f4b64) and pedal edit (0x280b92a8) goes through the public set call SET = 0x2813abdc(handle, block 0..39,
param*, value*): param* = 9 bytes (u32 A: -2 / -3 special; u32 B = parameter number; u8 flag), value* = 5 bytes
(type byte + 4 value bytes, zero = Off).

G. SET's first 10 bytes (`push.w {r4-r9, lr}; mov r7, r0; sub sp, #0x14; mov r0, r1`; nothing branches into them,
   all seven references call the start) become `movw ip; movt ip; bx ip` -> CAVE_G (lr still the caller's).
   TRAMP (in the cave) runs those 10 bytes and continues at 0x2813abe6: the stock call, unchanged.
   CAVE_G: r0 = TRAMP(args). If r0 >= 0, A is not -2 / -3 (low byte fe / fd with top byte ff: skipped), B = 8
   (Key Listen), the value is non-zero, and the block is a Hard Gate Mono with 9+ values: for every other block
   number 0..39 that is one too, TRAMP(handle, n, the same param*, value Off: the same type byte, 4 zero bytes).
   Returns the first r0. A block is tested with hook B's block copy COPY = 0x281384b0(handle, n, buf, 0x122)
   (fails for an empty / invalid number) and save_guard_arm's layout: item type 6, preset id 122, 9+ values.
   The inner sets go to TRAMP, not through G again. HelixCore's lock is free here (the stock call has returned).

Stack: G uses 0x150 bytes (8-byte aligned); r4..r7 restored; r1..r3, ip scratch as for any call.
"""
import struct

import save_guard_arm as sg

SET, RESUME, COPY = 0x2813ABDC, 0x2813ABE6, 0x281384B0
STOCK = {SET: bytes.fromhex("2de9f043" "0746" "85b0" "0846")}  # push.w {r4-r9,lr}; mov r7,r0; sub sp,#0x14; mov r0,r1
LISTEN_B = sg.IDX                                                  # Key Listen's parameter number (= value index 8)
BLOCKS = 40                                                        # block numbers 0..39 (0x2813dfb8 rejects more)
ITEM = 0x122
IP = 12
FRAME = 0x13C                                                      # + 20 pushed = 0x150
OFF, RES, CNT, BUF = 0x00, 0x08, 0x0C, 0x10                        # frame slots: Off value, result, n, item copy
assert BUF + ITEM <= FRAME and (FRAME + 20) % 8 == 0
LT, EQ = 0xB, 0x0


def _t16(h): return struct.pack("<H", h)
def push_r4_r7_lr(): return _t16(0xB5F0)
def pop_r4_r7_pc(): return _t16(0xBDF0)
def push_r3_lr(): return _t16(0xB508)
def pop_r3_pc(): return _t16(0xBD08)
def sub_sp(imm): assert imm % 4 == 0 and imm < 512; return _t16(0xB080 | imm >> 2)
def add_sp(imm): assert imm % 4 == 0 and imm < 512; return _t16(0xB000 | imm >> 2)
def str_sp(rt, imm): assert imm % 4 == 0 and imm < 1024; return _t16(0x9000 | rt << 8 | imm >> 2)
def ldr_sp(rt, imm): assert imm % 4 == 0 and imm < 1024; return _t16(0x9800 | rt << 8 | imm >> 2)
def add_rd_sp(rd, imm): assert imm % 4 == 0 and imm < 1024; return _t16(0xA800 | rd << 8 | imm >> 2)
def strb(rt, rn, off): assert off < 32; return _t16(0x7000 | off << 6 | rn << 3 | rt)
def cmp_reg(rn, rm): assert rn < 8 and rm < 8; return _t16(0x4280 | rm << 3 | rn)
def bx(rm): return _t16(0x4700 | rm << 3)


class Asm(sg.Asm):
    """save_guard_arm's assembler plus `bl` to a label in the same piece (position independent)."""
    def bl(self, n): self.items.append(("bl", n))

    def _size(self, it, pc):
        return 4 if it[0] == "bl" else super()._size(it, pc)

    def assemble(self, base=0):
        labels, pc = {}, base
        for it in self.items:
            if it[0] == "label": labels[it[1]] = pc
            if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
            pc += self._size(it, pc)
        items, pc = [], base
        for it in self.items:                                   # bl -> raw bytes, then the base assembler
            if it[0] == "bl":
                off = labels[it[1]] - (pc + 4)
                assert -(1 << 22) <= off < (1 << 22) and off % 2 == 0
                s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
                j1, j2 = (~(i1 ^ s)) & 1, (~(i2 ^ s)) & 1
                items.append(("raw", struct.pack("<HH", 0xF000 | s << 10 | (off >> 12) & 0x3FF,
                                                 0xD000 | j1 << 13 | j2 << 11 | (off >> 1) & 0x7FF)))
            else:
                items.append(it)
            pc += self._size(it, pc)
        a = sg.Asm(); a.items = items
        return a.assemble(base)


def _program():
    a = Asm()
    # ---- CAVE_G: entered by bx ip from SET's start; r0..r3 = the caller's arguments, lr = the caller's return
    a.label("G")
    a.raw(push_r4_r7_lr()); a.raw(sub_sp(FRAME))
    a.raw(sg.mov(4, 0)); a.raw(sg.mov(5, 1)); a.raw(sg.mov(6, 2)); a.raw(sg.mov(7, 3))
    a.bl("T")                                            # the stock set, unchanged
    a.raw(str_sp(0, RES))
    a.raw(sg.cmpi(0, 0)); a.bcc(LT, "done")              # failed
    a.raw(sg.ldrb(2, 6, 3)); a.raw(sg.cmpi(2, 0xFF)); a.bcc(sg.Asm.NE, "a_ok")
    a.raw(sg.ldrb(2, 6, 0)); a.raw(sg.cmpi(2, 0xFE)); a.bcc(EQ, "done")   # A = -2: path input / output
    a.raw(sg.cmpi(2, 0xFD)); a.bcc(EQ, "done")                            # A = -3
    a.label("a_ok")
    a.raw(sg.ldrb(2, 6, 4)); a.raw(sg.cmpi(2, LISTEN_B)); a.bcc(sg.Asm.NE, "done")   # B = 8
    a.raw(sg.ldrb(2, 6, 5)); a.raw(sg.ldrb(3, 6, 6)); a.raw(sg.orrs(2, 3))
    a.raw(sg.ldrb(3, 6, 7)); a.raw(sg.orrs(2, 3)); a.bcc(sg.Asm.NE, "done")
    a.raw(sg.ldrb(2, 7, 1)); a.raw(sg.ldrb(3, 7, 2)); a.raw(sg.orrs(2, 3))         # value On?
    a.raw(sg.ldrb(3, 7, 3)); a.raw(sg.orrs(2, 3)); a.raw(sg.ldrb(3, 7, 4)); a.raw(sg.orrs(2, 3))
    a.bcc(EQ, "done")
    a.raw(sg.mov(1, 5)); a.bl("gate"); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, "done")      # this block a Hard Gate?
    a.raw(add_rd_sp(1, OFF)); a.raw(sg.ldrb(2, 7, 0)); a.raw(strb(2, 1, 0))          # Off: same type, 4 zeros
    a.raw(sg.movs(2, 0))
    for k in range(1, 5):
        a.raw(strb(2, 1, k))
    a.raw(str_sp(2, CNT))                                # n = 0
    a.label("loop")
    a.raw(ldr_sp(1, CNT)); a.raw(cmp_reg(1, 5)); a.bcc(EQ, "next")
    a.bl("gate"); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, "next")
    a.raw(sg.mov(0, 4)); a.raw(ldr_sp(1, CNT)); a.raw(sg.mov(2, 6)); a.raw(add_rd_sp(3, OFF))
    a.bl("T")                                            # Listen Off there (result ignored)
    a.label("next")
    a.raw(ldr_sp(1, CNT)); a.raw(sg.addsi(1, 1)); a.raw(str_sp(1, CNT))
    a.raw(sg.cmpi(1, BLOCKS)); a.bcc(sg.Asm.NE, "loop")
    a.label("done")
    a.raw(ldr_sp(0, RES)); a.raw(add_sp(FRAME)); a.raw(pop_r4_r7_pc())
    # ---- gate(r1 = block number) -> r0 = 1 if it is a Hard Gate Mono with 9+ values; r4 = handle; G's item buffer
    a.label("gate")
    a.raw(push_r3_lr())                                  # 8 bytes: buffer = sp + 8 + BUF, stack stays 8-aligned
    a.raw(sg.mov(0, 4)); a.raw(add_rd_sp(2, 8 + BUF)); a.raw(sg.movw(3, ITEM))
    a.ldr_lit(IP, "copy"); a.raw(sg.blx(IP))             # COPY(handle, n, buf, 0x122); hook B zeroes its Listen
    a.raw(sg.cmpi(0, 0)); a.bcc(LT, "no")
    a.raw(add_rd_sp(2, 8 + BUF))
    a.raw(sg.ldrb(3, 2, 0)); a.raw(sg.cmpi(3, sg.BLOCK_TYPE)); a.bcc(sg.Asm.NE, "no")
    a.raw(sg.ldrb(3, 2, 5 + 0x0B)); a.raw(sg.cmpi(3, sg.NMIN)); a.bcc(sg.Asm.LO, "no")
    a.raw(sg.ldrb(3, 2, 5 + 1)); a.raw(sg.cmpi(3, sg.PID)); a.bcc(sg.Asm.NE, "no")
    a.raw(sg.ldrb(3, 2, 5 + 2)); a.raw(sg.ldrb(0, 2, 5 + 3)); a.raw(sg.orrs(3, 0))
    a.raw(sg.ldrb(0, 2, 5 + 4)); a.raw(sg.orrs(3, 0)); a.bcc(sg.Asm.NE, "no")
    a.raw(sg.movs(0, 1)); a.raw(pop_r3_pc())
    a.label("no")
    a.raw(sg.movs(0, 0)); a.raw(pop_r3_pc())
    # ---- TRAMP: SET's 10 stock bytes, then on into SET
    a.label("T")
    a.raw(STOCK[SET])
    a.ldr_lit(15, "resume")                              # ldr.w pc, =0x2813abe7
    a.word("copy", COPY | 1)
    a.word("resume", RESUME | 1)
    return a


def build():
    """-> (code, offset of CAVE_G) for a word-aligned base (the code is position independent)."""
    return _program().assemble(0), 0


def site_patches(cave_g):
    t = cave_g | 1
    return {SET: sg.movw(IP, t & 0xFFFF) + sg.movt(IP, t >> 16) + bx(IP)}


def apply(im, put, log):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"exclusive listen site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, og = build()
    va = put(code)
    assert va % 4 == 0 and _program().assemble(va) == code       # position independent
    for site, b in site_patches(va + og).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen exclusive: {len(code)} B at {va:#x}; site {SET:#x} (public set call, wrapped; "
               f"trampoline -> {RESUME:#x})")
    return va, og


def verify(im, va, og):
    code = build()[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + og).items():
        assert im.rd(site, len(b)) == b
