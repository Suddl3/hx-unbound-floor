"""Key Listen flow guard, main-program part (docs/KEY_LISTEN_TEST20.md, test build 20).

GK15..GK19 showed presets are not stored through the block packer (hook A) nor loaded through the body unpacker
(hook C). The trace (docs/KEY_LISTEN_TEST19.md): a front-panel save runs 0x28106af4 (msgpack) and then 0x28106c54,
whose presetSerializer (0x280fc398 / 0x280fc29c) writes HelixCore's flow buffers into the file as raw images
(0x16a9 bytes = 1 + 20 grid items of 0x122: type byte, u32 id, body at +5). Every flow buffer is filled by
HelixCore's 0x28137fd8, which calls the whole-flow writer 0x281401d8 from exactly one place.

D. The 10 bytes at SITE_D (`mov r2, r7; mov r1, r8; mov r0, r6; bl 0x281401d8`; r7 = the buffer, checked non-zero
   just before) become `movw r0; movt r0; blx r0` -> CAVE_D, which redoes the three moves, calls 0x281401d8, then
   walks the 20 items at buffer + 1 + k * 0x122 (the same walk as the stock packer 0x28101560) and runs
   save_guard_arm's check on each processing block (item type 6): Hard Gate Mono (preset id 122) with at least
   9 values gets value 8 (Key Listen) = 0. Returns to 0x2813801a with r0 = 0x281401d8's result; r4 restored;
   r1..r3, ip are scratch (the caller reads none of them before writing).

E. (test build 21, `load=True`, docs/KEY_LISTEN_TEST21.md) Preset load. Every stored flow image reaches HelixCore
   through 0x28137f30 (callers: 0x280fde28, the stored raw image `da 16 a9` or the older msgpack form unpacked into
   0x281dd46c; 0x280fe4e0 twice, a built image at 0x281dbdc0; all pass 0x16a9 bytes in RAM), which hands it to the
   whole-flow reader 0x28146c14 (then 0x2813b43c reads the same buffer). The 10 bytes at SITE_E (`mov r2, r7;
   mov r1, r8; mov r0, r6; bl 0x28146c14`; r7 = the image, checked non-zero just before) become `movw r0; movt r0;
   blx r0` -> CAVE_E, which runs D's walk on the image FIRST (Listen = 0 in the stored copy), then redoes the three
   moves and calls 0x28146c14. Returns to 0x28137f72 with its r0; r4 restored; r1..r3, ip scratch (at the site r3
   = 3, but 0x28146c14 writes r3 before reading it; the caller reads none of them before writing).

Only the filled copy (D) / the image being loaded (E) changes, never HelixCore's live blocks directly. The site's stock bytes are checked; nothing branches
into 0x28138012..0x28138019 (checked in the stock disassembly: the branches nearby go to 0x28138028, 0x2813802e,
0x28138046, 0x28138052).
"""
import struct

import save_guard_arm as sg

SITE_D, RET_D, FILL_FLOW = 0x28138010, 0x2813801A, 0x281401D8
STOCK = {SITE_D: bytes.fromhex("3a4641463046" "08f0dff8")}  # mov r2,r7; mov r1,r8; mov r0,r6; bl 0x281401d8
SITE_E, RET_E, LOAD_FLOW = 0x28137F68, 0x28137F72, 0x28146C14
STOCK_E = {SITE_E: bytes.fromhex("3a4641463046" "0ef051fe")}  # mov r2,r7; mov r1,r8; mov r0,r6; bl 0x28146c14
ITEMS, ITEM, FLOW = 20, 0x122, 0x16A9                          # 1 + 20 * 0x122 = 0x16a9
IP = 12
assert 1 + ITEMS * ITEM == FLOW


def addw(rd, rn, imm12):
    """addw rd, rn, #imm12 (T4)."""
    assert imm12 < 4096
    i, imm3, imm8 = imm12 >> 11, (imm12 >> 8) & 7, imm12 & 0xFF
    return struct.pack("<HH", 0xF200 | i << 10 | rn, imm3 << 12 | rd << 8 | imm8)


def add_reg(rdn, rm): return struct.pack("<H", 0x4400 | (rdn >> 3) << 7 | rm << 3 | (rdn & 7))   # add rdn, rm
def cmp_reg(rn, rm): assert rn < 8 and rm < 8; return struct.pack("<H", 0x4280 | rm << 3 | rn)  # cmp rn, rm


def _walk(a, sfx="", zero=None):
    """Zero Listen in every matching Hard Gate of the image at r7 (20 items at r7 + 1 + k * 0x122). Uses r1..r4."""
    a.raw(sg.addw_imm(4, 7, 1))                    # r4 = first item (buffer + 1)
    a.raw(sg.movw(1, FLOW)); a.raw(add_reg(1, 7))  # r1 = buffer + 0x16a9 (end)
    a.label("loop" + sfx)
    a.raw(sg.ldrb(2, 4, 0)); a.raw(sg.cmpi(2, sg.BLOCK_TYPE)); a.bcc(sg.Asm.NE, "next" + sfx)
    if zero is None:
        sg._check(a, 4, 5, "next" + sfx)           # body at item + 5; uses r2, r3 only
    else:
        sg.zero_call(a, 4, 5, "lzero" + sfx)       # build 25: the model table (r0, r1, r4 kept)
    a.label("next" + sfx)
    a.raw(addw(4, 4, ITEM))
    a.raw(cmp_reg(4, 1)); a.bcc(sg.Asm.NE, "loop" + sfx)


def _program(load=False, zero=None):
    a = sg.Asm()
    # CAVE_D: entered by blx from SITE_D, lr = RET_D | 1; r6 / r7 / r8 as the caller holds them, r7 = buffer
    a.label("D")
    a.raw(sg.mov(2, 7)); a.raw(sg.mov(1, 8)); a.raw(sg.mov(0, 6))   # (the site's three moves)
    a.raw(sg.push_r4_lr())
    a.ldr_lit(IP, "fill")
    a.raw(sg.blx(IP))                              # 0x281401d8(r0, r1, r2) as stock; r0 = its result, kept
    _walk(a, zero=zero)
    a.raw(sg.pop_r4_pc())
    a.word("fill", FILL_FLOW | 1)
    if zero is not None:
        a.word("lzero", zero | 1)
    if load:
        # CAVE_E: entered by blx from SITE_E, lr = RET_E | 1; r6 / r7 / r8 as the caller holds them, r7 = image
        a.label("E")
        a.raw(sg.push_r4_lr())
        _walk(a, "E", zero)                        # the stored image, before HelixCore reads it
        a.raw(sg.mov(2, 7)); a.raw(sg.mov(1, 8)); a.raw(sg.mov(0, 6))   # (the site's three moves)
        a.ldr_lit(IP, "load")
        a.raw(sg.blx(IP))                          # 0x28146c14(r0, r1, r2) as stock; r0 = its result, kept
        a.raw(sg.pop_r4_pc())
        a.word("load", LOAD_FLOW | 1)
        if zero is not None:
            a.word("lzeroE", zero | 1)
    return a


def build(load=False, zero=None):
    """-> (code, offset of CAVE_D, offset of CAVE_E or None) for a word-aligned base."""
    a = _program(load, zero)
    code = a.assemble(0)
    return code, 0, (_label(a, "E") if load else None)


def _label(a, name):
    pc = 0
    for it in a.items:
        if it[0] == "label" and it[1] == name:
            return pc
        pc += a._size(it, pc)
    raise KeyError(name)


def _sw(t):
    return sg.movw(0, t & 0xFFFF) + sg.movt(0, t >> 16) + sg.blx(0)


def site_patches(cave_d, cave_e=None):
    p = {SITE_D: _sw(cave_d | 1)}
    if cave_e is not None:
        p[SITE_E] = _sw(cave_e | 1)
    return p


def apply(im, put, log, load=False, zero=None):
    """stage_main's hook: `im` is its Image, `put` its cave allocator (returns the word-aligned address)."""
    stock = {**STOCK, **(STOCK_E if load else {})}
    for va, want in stock.items():
        assert im.rd(va, len(want)) == want, f"flow guard site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, od, oe = build(load, zero)
    va = put(code)
    assert va % 4 == 0 and _program(load, zero).assemble(va) == code
    for site, b in site_patches(va + od, None if oe is None else va + oe).items():
        assert len(b) == len(stock[site])
        im.wr(site, b)
    log.append(f"Key Listen flow guard: {len(code)} B at {va:#x}; site {SITE_D:#x} "
               f"(whole-flow fill {FILL_FLOW:#x}: preset save images)"
               + (f"; site {SITE_E:#x} (whole-flow load {LOAD_FLOW:#x}: stored preset images)" if load else "")
               + (f"; model table ZERO {zero:#x}" if zero is not None else ""))
    return va, od, oe, zero


def verify(im, va, od, oe=None, zero=None):
    code = build(oe is not None, zero)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + od, None if oe is None else va + oe).items():
        assert im.rd(site, len(b)) == b
