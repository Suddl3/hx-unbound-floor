"""Key Listen clipboard guard, main-program part (docs/KEY_LISTEN_TEST22.md, test build 22).

GK21 on the unit: a block copied with Listen On is pasted with Listen On. Trace (stock 3.80.0): HelixCore keeps one
block clipboard, a 0x122-byte grid item (type byte, u32 id, body at +5) at core + 0x50ec. Only two API calls fill
it, both with the item writer 0x2813f9ec (the one the flow buffers and hook B's copy use): 0x281394ac and
0x28139548 (front-panel handler 0x280afffc; 0x28139548 also from the remote handler 0x280f32fc, command 0x53). Every
paste (0x281395e0, 0x281396fc, 0x28139800 -> 0x281411f4) reads the clipboard; 0x281398dc clears it and 0x28139944
copies it out. Nothing else writes core + 0x50ec.

F. Right after the fill, both writers run the same 10 bytes with the same registers: `mov r5, r0; mov r0, r4;
   bl 0x2813e654 (unlock); mov r0, r5` (r0 = the writer's result, r4 = the handle, r6 = core). At both sites
   (SITES_F) they become `movw ip; movt ip; blx ip` -> CAVE_F: r5 = r0; if the clipboard item is a processing block
   (type 6), save_guard_arm's check: Hard Gate Mono (preset id 122) with 9+ values gets value 8 (Key Listen) = 0;
   then the unlock and r0 = r5 as stock. Returns to the site + 10 (`add sp; pop`). r4 restored; r1..r3, ip scratch
   (the caller pops right after). The clipboard is changed while HelixCore is still locked, as the fill was.

Only the clipboard changes: the block you copied from keeps Listen On; anything pasted from the clipboard is Off.
"""
import save_guard_arm as sg

SITES_F = (0x28139514, 0x281395AE)
UNLOCK = 0x2813E654
CLIP = 0x50EC                                     # core + 0x5080 + 0x6c
STOCK = {0x28139514: bytes.fromhex("05462046" "05f09cf8" "2846"),   # mov r5,r0; mov r0,r4; bl 0x2813e654; mov r0,r5
         0x281395AE: bytes.fromhex("05462046" "05f04ff8" "2846")}
IP = 12


def add_reg(rdn, rm): return sg._t16(0x4400 | (rdn >> 3) << 7 | rm << 3 | (rdn & 7))   # add rdn, rm


def _program(zero=None):
    a = sg.Asm()
    # CAVE_F: entered by blx ip from a site, lr = site + 10 | 1; r0 = the writer's result, r4 = handle, r6 = core
    a.label("F")
    a.raw(sg.push_r4_lr())
    a.raw(sg.mov(5, 0))                            # (stock: mov r5, r0)
    a.raw(sg.movw(1, CLIP)); a.raw(add_reg(1, 6))  # r1 = the clipboard item
    a.raw(sg.ldrb(2, 1, 0)); a.raw(sg.cmpi(2, sg.BLOCK_TYPE)); a.bcc(sg.Asm.NE, "done")
    if zero is None:
        sg._check(a, 1, 5, "done")                 # body at item + 5; uses r2, r3 only
    else:
        sg.zero_call(a, 1, 5)                      # build 25: the model table
    a.label("done")
    a.raw(sg.mov(0, 4))                            # (stock: mov r0, r4; bl 0x2813e654)
    a.ldr_lit(IP, "unlock")
    a.raw(sg.blx(IP))
    a.raw(sg.mov(0, 5))                            # (stock: mov r0, r5)
    a.raw(sg.pop_r4_pc())
    a.word("unlock", UNLOCK | 1)
    if zero is not None:
        a.word("lzero", zero | 1)
    return a


def build(zero=None):
    """-> (code, offset of CAVE_F) for a word-aligned base."""
    return _program(zero).assemble(0), 0


def site_patches(cave_f):
    t = cave_f | 1
    b = sg.movw(IP, t & 0xFFFF) + sg.movt(IP, t >> 16) + sg.blx(IP)
    return {s: b for s in SITES_F}


def apply(im, put, log, zero=None):
    """stage_main's hook: `im` is its Image, `put` its cave allocator (returns the word-aligned address)."""
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"clip guard site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, of = build(zero)
    va = put(code)
    assert va % 4 == 0 and _program(zero).assemble(va) == code
    for site, b in site_patches(va + of).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen clip guard: {len(code)} B at {va:#x}; sites "
               + ", ".join(f"{s:#x}" for s in SITES_F) + f" (block clipboard core + {CLIP:#x}: copy / paste)"
               + (f"; model table ZERO {zero:#x}" if zero is not None else ""))
    return va, of, zero


def verify(im, va, of, zero=None):
    code = build(zero)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + of).items():
        assert im.rd(site, len(b)) == b
