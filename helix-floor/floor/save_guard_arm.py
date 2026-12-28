"""Key Listen save guard, main-program part (key_listen_arm.py).

Nothing the unit stores may hold a block's Key Listen On. The text below says it for one block, Hard Gate Mono (preset id 122, Listen = value 8),
as the code without a table does; the build passes `zero`, listen_table_arm's ZERO, which knows every Sidechain block. Two hooks, one check each:

A. Preset save. Every preset written (front panel, HX Edit, storage) packs HelixCore's copy of each block
   through the block-body packer 0x280fff68, which packs the knob values with `bl 0x280ff414`
   (r0 = writer, r1 = body + 0x0b). The 10 bytes at SITE_A (`add.w r1, r5, #0xb; mov r0, r4; bl 0x280ff414`)
   become `movw r1; movt r1; blx r1` -> CAVE_A, which redoes the two moves, zeroes value 8 in the copy when
   the body is Hard Gate Mono (preset id 122) with at least 9 values, and jumps on to 0x280ff414 (lr = the
   site's return, 0x280ffff8).
B. Model user default and Favorites. Both copy the block with 0x281384b0, which fills a 0x122-byte buffer
   (type byte, u32, body at +5) through `bl 0x2814019c` (r0 = r7, r1 = sp, r2 = r5). The 10 bytes at SITE_B
   (`mov r2, r5; mov r1, sp; mov r0, r7; bl 0x2814019c`) become `movw r3; movt r3; blx r3` -> CAVE_B, which
   redoes the moves, calls 0x2814019c, and zeroes value 8 in the buffer when it holds a processing block
   (type 6) of Hard Gate Mono with at least 9 values. r0 (the result) is kept.

Body layout (signalFlowPack): +1..+4 preset id (u32, unaligned), +0x0b n, value i at +0x0d + 5 i
(type byte 1 bool / 2 int / 3 float, then 4 bytes). Key Listen is slot 9 = value index 8 (index 0 = slot 1):
its 4 value bytes at body + 0x36. Zero is Off for every type. Only copies are changed, never the live preset.
The sites' stock bytes are checked; nothing branches into them (checked in the stock disassembly).
"""
import struct

PID, IDX, NMIN = 122, 8, 9                 # Hard Gate Mono's preset id; Key Listen's value index; values needed
VAL = 0x0D + 5 * IDX + 1                   # value bytes from the body start (0x36)
BLOCK_TYPE = 6                             # grid item type of a processing block (the packer's dispatch: 6 -> 0x280fff68)

SITE_A, RET_A, PACK_VALUES = 0x280FFFEE, 0x280FFFF8, 0x280FF414
SITE_B, RET_B, COPY_BLOCK = 0x28138500, 0x2813850A, 0x2814019C
STOCK = {SITE_A: bytes.fromhex("05f10b012046fff70efa"),     # add.w r1, r5, #0xb ; mov r0, r4 ; bl 0x280ff414
         SITE_B: bytes.fromhex("2a466946384607f049fe")}     # mov r2, r5 ; mov r1, sp ; mov r0, r7 ; bl 0x2814019c


# ---------------------------------------------------------------- Thumb encodings (checked by capstone in the test)
def _t32(a, b): return struct.pack("<HH", a, b)
def _t16(h): return struct.pack("<H", h)


def movw(rd, imm16, top=False):
    i, imm4, imm3, imm8 = (imm16 >> 11) & 1, imm16 >> 12, (imm16 >> 8) & 7, imm16 & 0xFF
    return _t32((0xF2C0 if top else 0xF240) | i << 10 | imm4, imm3 << 12 | rd << 8 | imm8)


def movt(rd, imm16): return movw(rd, imm16, top=True)
def blx(rm): return _t16(0x4780 | rm << 3)
def mov(rd, rm): return _t16(0x4600 | (rd >> 3) << 7 | rm << 3 | (rd & 7))
def ldrb(rt, rn, off): assert off < 32; return _t16(0x7800 | off << 6 | rn << 3 | rt)
def strbw(rt, rn, off): assert off < 4096; return _t32(0xF880 | rn, rt << 12 | off)
def cmpi(rn, imm): assert imm < 256; return _t16(0x2800 | rn << 8 | imm)
def movs(rd, imm): return _t16(0x2000 | rd << 8 | imm)
def orrs(rd, rm): return _t16(0x4300 | rm << 3 | rd)
def addw_imm(rd, rn, imm): assert imm < 256; return _t32(0xF100 | rn, rd << 8 | imm)   # add.w rd, rn, #imm
def addsi(rd, imm): assert imm < 256; return _t16(0x3000 | rd << 8 | imm)              # adds rd, #imm
def push_r4_lr(): return _t16(0xB510)
def pop_r4_pc(): return _t16(0xBD10)


class Asm:
    """Straight-line code, short conditional branches to labels, and pc-relative literal loads.
    `base` must be word aligned (stage_main's cave allocator keeps every piece word aligned)."""
    LO, NE = 3, 1

    def __init__(self):
        self.items = []

    def raw(self, b): self.items.append(("raw", b))
    def label(self, n): self.items.append(("label", n))
    def bcc(self, cc, n): self.items.append(("bcc", cc, n))
    def ldr_lit(self, rt, n): self.items.append(("ldr", rt, n))      # ldr rt, [pc, #] (16-bit; rt >= 8 -> ldr.w)
    def word(self, n, v): self.items.append(("word", n, v))

    def _size(self, it, pc):
        k = it[0]
        if k == "label": return 0
        if k == "raw": return len(it[1])
        if k == "bcc": return 2
        if k == "ldr": return 4 if it[1] >= 8 else 2
        if k == "word": return (-pc) % 4 + 4

    def assemble(self, base=0):
        assert base % 4 == 0
        labels, pc = {}, base
        for it in self.items:
            if it[0] == "label": labels[it[1]] = pc
            if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
            pc += self._size(it, pc)
        out, pc = bytearray(), base
        for it in self.items:
            k = it[0]
            if k == "raw":
                out += it[1]
            elif k == "bcc":
                off = labels[it[2]] - (pc + 4)
                assert -256 <= off < 256 and off % 2 == 0      # (backward: the flow guard's loop)
                out += _t16(0xD000 | it[1] << 8 | (off >> 1) & 0xFF)
            elif k == "ldr":
                off = labels[it[2]] - ((pc + 4) & ~3)
                assert 0 <= off and off % 4 == 0
                out += _t32(0xF8DF, it[1] << 12 | off) if it[1] >= 8 else _t16(0x4800 | it[1] << 8 | off >> 2)
            elif k == "word":
                out += bytes((-pc) % 4) + struct.pack("<I", it[2])
            pc = base + len(out)
        return bytes(out)


def _check(a, reg, off, done):
    """Zero value IDX of the body at register `reg` + `off` when it is Hard Gate Mono with >= NMIN values,
    else branch to `done`. Uses r2, r3 only."""
    a.raw(ldrb(2, reg, off + 0x0B))
    a.raw(cmpi(2, NMIN)); a.bcc(Asm.LO, done)
    a.raw(ldrb(2, reg, off + 1)); a.raw(cmpi(2, PID)); a.bcc(Asm.NE, done)
    a.raw(ldrb(2, reg, off + 2)); a.raw(ldrb(3, reg, off + 3)); a.raw(orrs(2, 3))
    a.raw(ldrb(3, reg, off + 4)); a.raw(orrs(2, 3)); a.bcc(Asm.NE, done)
    a.raw(movs(2, 0))
    for k in range(4):
        a.raw(strbw(2, reg, off + VAL + k))


def ldr_lr_sp(imm): return _t32(0xF8DD, 0xE000 | imm)    # ldr.w lr, [sp, #imm]
def push_r2_lr(): return _t16(0xB504)
def add_sp8(): return _t16(0xB002)                         # add sp, #8


def zero_call(a, body_reg, off, lit="lzero"):
    """`zero` = listen_table_arm's ZERO: r2 = body (reg + off); blx ZERO. Clobbers r2, r3, lr."""
    a.raw(addw_imm(2, body_reg, off) if off else mov(2, body_reg))
    a.ldr_lit(3, lit)
    a.raw(blx(3))


def _program(zero=None):
    a = Asm()
    # CAVE_A: entered by blx from SITE_A, lr = RET_A | 1; r4 = writer, r5 = body
    a.label("A")
    a.raw(addw_imm(1, 5, 0x0B))                    # (the site's add.w r1, r5, #0xb)
    a.raw(mov(0, 4))                               # (the site's mov r0, r4)
    if zero is None:
        _check(a, 5, 0, "goA")
    else:                                          # the model table (r0, r1 kept; lr saved around the call)
        a.raw(push_r2_lr())
        zero_call(a, 5, 0)
        a.raw(ldr_lr_sp(4)); a.raw(add_sp8())
    a.label("goA")
    a.ldr_lit(15, "packv")                         # -> 0x280ff414 with r0, r1 and lr as the stock bl left them
    a.word("packv", PACK_VALUES | 1)
    if zero is not None:
        a.word("lzero", zero | 1)
    # CAVE_B: entered by blx from SITE_B, lr = RET_B | 1; r5 = buffer, r7 = context
    a.label("B")
    a.raw(mov(2, 5)); a.raw(mov(1, 13)); a.raw(mov(0, 7))   # (the site's three moves; sp before our push)
    a.raw(push_r4_lr())
    a.raw(mov(4, 2))
    a.ldr_lit(3, "copyb")
    a.raw(blx(3))                                  # r0 = 0x2814019c's result, kept to the end
    a.raw(ldrb(2, 4, 0)); a.raw(cmpi(2, BLOCK_TYPE)); a.bcc(Asm.NE, "doneB")
    if zero is None:
        _check(a, 4, 5, "doneB")                   # body at buffer + 5
    else:
        zero_call(a, 4, 5, "lzeroB")               # the model table (r0 kept)
    a.label("doneB")
    a.raw(pop_r4_pc())
    a.word("copyb", COPY_BLOCK | 1)
    if zero is not None:
        a.word("lzeroB", zero | 1)
    return a


def build(zero=None):
    """-> (code, offset of CAVE_A, offset of CAVE_B) for a word-aligned base. `zero`: listen_table_arm's ZERO,
    else the Hard Gate Mono check inline."""
    a = _program(zero)
    code = a.assemble(0)
    labels, pc = {}, 0
    for it in a.items:
        if it[0] == "label": labels[it[1]] = pc
        pc += a._size(it, pc)
    return code, labels["A"], labels["B"]


def site_patches(cave_a, cave_b):
    """The two 10-byte site rewrites (absolute cave addresses, Thumb bit set)."""
    def far(rd, target):
        t = target | 1
        return movw(rd, t & 0xFFFF) + movt(rd, t >> 16) + blx(rd)
    return {SITE_A: far(1, cave_a), SITE_B: far(3, cave_b)}


def apply(im, put, log, zero=None):
    """stage_main's hook: `im` is its Image, `put` its cave allocator (returns the word-aligned address)."""
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"save guard site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, oa, ob = build(zero)
    va = put(code)
    assert va % 4 == 0
    assert _program(zero).assemble(va) == code
    for site, b in site_patches(va + oa, va + ob).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen save guard: {len(code)} B at {va:#x} (A {va + oa:#x}, B {va + ob:#x}); "
               f"sites {SITE_A:#x} (preset pack), {SITE_B:#x} (block copy: user default, Favorites)"
               + (f"; model table ZERO {zero:#x}" if zero is not None else ""))
    return va, oa, ob, zero


def verify(im, va, oa, ob, zero=None):
    code = build(zero)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + oa, va + ob).items():
        assert im.rd(site, len(b)) == b
