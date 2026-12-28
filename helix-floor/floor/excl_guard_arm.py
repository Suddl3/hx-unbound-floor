"""Thumb pieces the Key Listen guards share (key_listen_arm.py): save_guard_arm's assembler with `bl`, the stack's
instructions, and the public set call SET = 0x2813abdc(handle, block 0..39, param*, value*) with its first 10 bytes.

Snapshot recall (0x280db1ec), the Command Center (0x280a7950), the USB editor (0x280f4b64) and pedal edit (0x280b92a8) set values
through it: param* = 9 bytes (u32 A: -2 / -3 special; u32 B = parameter number; u8 flag), value* = 5 bytes (type byte + 4 value bytes,
zero = Off). COPY = 0x281384b0(handle, block, buf, 0x122) copies a block and fails for an empty or invalid number.
"""
import struct

import save_guard_arm as sg

SET, RESUME, COPY = 0x2813ABDC, 0x2813ABE6, 0x281384B0
STOCK = {SET: bytes.fromhex("2de9f043" "0746" "85b0" "0846")}  # push.w {r4-r9,lr}; mov r7,r0; sub sp,#0x14; mov r0,r1
IP = 12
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


def site_patches(cave_g):
    t = cave_g | 1
    return {SET: sg.movw(IP, t & 0xFFFF) + sg.movt(IP, t >> 16) + bx(IP)}
