"""Key Listen warning: while any block's Key Listen is On, the stock message "Key Listen On" shows for a second,
every few seconds (docs/KEY_LISTEN_TEST30.md, test build 30; owner 2026-11-29: instead of graphics, a recurring
text warning in the same place and style as "Key Listen Off").

The UI's input-poll loop (0x2808b8c0, the task that also dispatches switch presses, so the Action panel's hook J
runs here too) sends a class-3 event every pass and then sleeps 10 ms (0x28156af0(10000)). The message box's
countdown is a class-3 handler: boot init 0x280ce260 puts 0x280cc74d (one literal, 0x280ce554, loaded once at
0x280ce266) at +8 of the handler object 0x281b97c0 and registers it (0x2808c1a4, list 3). It counts the message's
ticks down (MSG_CNT = 0x281b97dc = ms / 10 + 1, set by MSG 0x280cd194) and hides the box at zero.

K. The literal 0x280ce554 = CAVE_K | 1. CAVE_K(event, ctx): first the stock tick (unchanged), then count passes in
   STATE (a word in the cave: local SRAM, seg0). Every PERIOD passes (~5 s), when no message is showing
   (MSG_CNT = 0, so it never covers or cuts another message; otherwise it tries again next pass): STATE = 0 and
   clear_listen_arm.scan() in check-only mode (the same public calls and Listen-model table as Clear Listen; it
   sets nothing). On the first block with Listen On: MSG("Key Listen On", 1000), as Clear Listen's message.
   It only ever reads Listen and shows a message.

Stack: K uses 0x150 bytes (as hook J); r4..r7 restored.
"""
import struct

import clear_listen_arm as cl
import excl_guard_arm as eg
import key_words
import listen_table_arm as lt
import save_guard_arm as sg

LIT, LIT_LOAD, TICK = 0x280CE554, 0x280CE266, 0x280CC74C
MSG_CNT = 0x281B97DC
STOCK = {LIT: struct.pack("<I", TICK | 1)}
PERIOD = 500                                                     # poll passes (>= 10 ms each): ~5 s
TEXT, MS = f"{key_words.WORD} Listen On".encode(), cl.MSG_MS
LO, NE = 0x3, 0x1


class Asm(lt.Asm):
    """listen_table_arm's assembler plus `b label` (16-bit, +-2 KB)."""
    def b(self, n): self.items.append(("b", n))

    def _size(self, it, pc):
        return 2 if it[0] == "b" else super()._size(it, pc)

    def assemble(self, base=0):
        labels, pc = {}, base
        for it in self.items:
            if it[0] == "label": labels[it[1]] = pc
            if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
            pc += self._size(it, pc)
        items, pc = [], base
        for it in self.items:
            if it[0] == "b":
                off = labels[it[1]] - (pc + 4)
                assert -2048 <= off < 2048 and off % 2 == 0
                it = ("raw", sg._t16(0xE000 | (off >> 1) & 0x7FF))
            items.append(it)
            pc += self._size(it, pc)
        a = lt.Asm()
        a.items = items
        return a.assemble(base)


def ldr0(rt, rn): return sg._t16(0x6800 | rn << 3 | rt)          # ldr rt, [rn]
def str0(rt, rn): return sg._t16(0x6000 | rn << 3 | rt)          # str rt, [rn]


def _program(find):
    a = Asm()
    a.label("K")
    a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(cl.FRAME))
    cl._call(a, "tick")                                   # the stock countdown, r0 / r1 as given
    a.adr(3, "state"); a.raw(ldr0(0, 3)); a.raw(sg.addsi(0, 1)); a.raw(str0(0, 3))
    a.raw(sg.movw(1, PERIOD)); a.raw(eg.cmp_reg(0, 1)); a.bcc(LO, "out")
    a.ldr_lit(1, "msg_cnt"); a.raw(ldr0(1, 1)); a.raw(sg.cmpi(1, 0)); a.bcc(NE, "out")   # a message is showing
    a.raw(sg.movs(0, 0)); a.raw(str0(0, 3))
    cl.scan(a, lambda a: a.b("found"))
    a.label("out")
    a.raw(eg.add_sp(cl.FRAME)); a.raw(eg.pop_r4_r7_pc())
    a.label("found")
    a.adr(0, "text"); a.raw(sg.movw(1, MS)); cl._call(a, "msg_fn")
    a.b("out")
    for name, va in (("tick", TICK), ("handle", cl.HANDLE), ("copy", cl.COPY), ("find", find), ("get", cl.GET),
                     ("msg_fn", cl.MSG)):
        a.word(name, va | 1)
    a.word("msg_cnt", MSG_CNT)
    a.word("state", 0)
    cl._words(a, "text", TEXT)
    return a


def build(find):
    """-> (code, offset of CAVE_K, offset of STATE) for a word-aligned base (position independent)."""
    a = _program(find)
    code = a.assemble(0)
    return code, 0, state_offset(find)


def state_offset(find):
    a = _program(find)
    labels, pc = {}, 0
    for it in a.items:
        if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
        pc += a._size(it, pc)
    return labels["state"]


def site_patches(cave_k):
    return {LIT: struct.pack("<I", cave_k | 1)}


def apply(im, put, log, find):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"Listen warning literal {va:#x} is not stock: {im.rd(va, 4).hex()}"
    assert im.rd(LIT_LOAD, 2) == bytes.fromhex("bb4b"), "0x280ce266 is not `ldr r3, [pc, #0x2ec]`"
    code, ok_, os_ = build(find)
    va = put(code)
    assert va % 4 == 0 and _program(find).assemble(va) == code                # position independent
    assert struct.unpack_from("<I", code, os_)[0] == 0
    for site, b in site_patches(va + ok_).items():
        im.wr(site, b)
    log.append(f"Key Listen warning (hook K): {len(code)} B at {va:#x}; class-3 tick literal {LIT:#x} -> "
               f"{va + ok_:#x} (stock {TICK:#x} first), every {PERIOD} passes, state {va + os_:#x}; FIND {find:#x}")
    return va, ok_, find


def verify(im, va, ok_, find):
    code = build(find)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + ok_).items():
        assert im.rd(site, len(b)) == b
