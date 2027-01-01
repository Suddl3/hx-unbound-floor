"""Key Listen load guard, main-program part (key_listen_arm.py).

It makes a stored value irrelevant (a preset from an editor or a backup may hold any): every block that is unpacked (a preset loaded from storage or from HX Edit, anything else that
unpacks a signal flow) has Hard Gate Mono's Key Listen set to Off once its body is read.

C. The grid-entry unpacker 0x28101080 sends a processing block (item type 6, tbb table 0x2810114c -> 0x2810121e)
   to the block-body unpacker: `mov r3, sl; mov r2, r5; mov r1, r7; mov r0, r6; bl 0x28100064` with sl = item + 5
   (the body). The 10 bytes at SITE_C (`mov r2, r5; mov r1, r7; mov r0, r6; bl 0x28100064`; the `mov r3, sl`
   before them is kept) become `movw r0; movt r0; blx r0` -> CAVE_C, which redoes the three moves, calls
   0x28100064, then runs save_guard_arm's check on the body (preset id 122, at least 9 values: zero value 8) and
   returns to 0x2810122a. The body is complete by then (every key unpacked), whatever order the keys came in.
   r0 (the unpacker's result) is kept, though the stock caller doesn't read it.

The site's stock bytes are checked; nothing branches into 0x28101220..0x28101229 (checked in the stock
disassembly; the case starts at 0x2810121e).
"""
import save_guard_arm as sg

SITE_C, RET_C, UNPACK_BODY = 0x28101220, 0x2810122A, 0x28100064
STOCK = {SITE_C: bytes.fromhex("2a46394630 46fef71dff".replace(" ", ""))}  # mov r2,r5; mov r1,r7; mov r0,r6; bl 0x28100064
IP = 12


def _program(zero=None):
    a = sg.Asm()
    # CAVE_C: entered by blx from SITE_C, lr = RET_C | 1; r3 = sl = body, r5 / r6 / r7 as the caller holds them
    a.label("C")
    a.raw(sg.mov(2, 5)); a.raw(sg.mov(1, 7)); a.raw(sg.mov(0, 6))   # (the site's three moves)
    a.raw(sg.push_r4_lr())
    a.raw(sg.mov(4, 3))                            # r4 = body (callee-saved across the call)
    a.ldr_lit(IP, "unpack")
    a.raw(sg.blx(IP))                              # 0x28100064(r0, r1, r2, r3) as stock; r0 = its result, kept
    if zero is None:
        sg._check(a, 4, 0, "doneC")                # uses r2, r3 only
    else:
        sg.zero_call(a, 4, 0)                      # the model table (r0 kept)
    a.label("doneC")
    a.raw(sg.pop_r4_pc())
    a.word("unpack", UNPACK_BODY | 1)
    if zero is not None:
        a.word("lzero", zero | 1)
    return a


def build(zero=None):
    """-> (code, offset of CAVE_C) for a word-aligned base."""
    a = _program(zero)
    code = a.assemble(0)
    return code, 0


def site_patches(cave_c):
    t = cave_c | 1
    return {SITE_C: sg.movw(0, t & 0xFFFF) + sg.movt(0, t >> 16) + sg.blx(0)}


def apply(im, put, log, zero=None):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"load guard site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, oc = build(zero)
    va = put(code)
    assert va % 4 == 0 and _program(zero).assemble(va) == code
    for site, b in site_patches(va + oc).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen load guard: {len(code)} B at {va:#x}; site {SITE_C:#x} (block body unpack)"
               + (f"; model table ZERO {zero:#x}" if zero is not None else ""))
    return va, oc, zero


def verify(im, va, oc, zero=None):
    code = build(zero)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + oc).items():
        assert im.rd(site, len(b)) == b
