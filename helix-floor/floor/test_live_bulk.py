"""Emulator test of m4/live_bulk.bin (the live poke's bulk write, uploaded at run time by auto/floor_poke.py)."""
import os
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR, UC_ARM_REG_SP

HERE = os.path.dirname(os.path.abspath(__file__))
SET, UNSET, PTR = 132, 172, 188                 # set_check, unset_check, bulk_ptr in the blob
code = bytearray(open(os.path.join(HERE, "m4", "live_bulk.bin"), "rb").read())
FM_PTR, BASE, TBL, NO_PARAMS = 0x1008c97c, 0x29f00d00, 0x281c98c4, 0x280f77fd
assert struct.unpack_from("<3I", code, PTR + 4) == (TBL - 8, TBL, NO_PARAMS)
mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
    mu.mem_map(b, s)
mu.mem_write(BASE, bytes(code))
RET = 0x20000100
mu.mem_write(RET, b"\x70\x47")


def call(addr, r1=0):
    mu.reg_write(UC_ARM_REG_R1, r1)
    mu.reg_write(UC_ARM_REG_LR, RET | 1)
    mu.reg_write(UC_ARM_REG_SP, 0x20008000)
    mu.emu_start(addr | 1, RET)
    return mu.reg_read(UC_ARM_REG_R0)


def word(a):
    return struct.unpack("<I", mu.mem_read(a, 4))[0]


def check(param, seq=0):
    req = b"\x83\x66\x00\x64\x50\x65" + param
    mu.mem_write(0x20001000, req)
    mu.mem_write(0x20000200, struct.pack("<3IH", 0x20001000, len(req), 6, seq))
    assert call(BASE, 0x20000200) == 0


HANDLERS = (0x1008c6cb, 0x1008c601, 0x1008c717)      # of 0x50, 0x51, 0x52: the mirror's, at 0x1008c598


def table(handlers):
    for k, handler in enumerate(handlers):
        mu.mem_write(TBL - 8 + 20 * k, struct.pack("<5I", 0x50 + k, handler, NO_PARAMS, 0, 0))


for other in ((0, 0, 0), *(tuple(h + 2 * (i == k) for i, h in enumerate(HANDLERS)) for k in range(3))):
    table(other)                               # another firmware: nothing is set
    call(BASE + SET)
    assert (word(TBL), word(BASE + PTR)) == (NO_PARAMS, 0)
table(HANDLERS)
call(BASE + SET)
assert (word(TBL), word(BASE + PTR)) == (BASE | 1, FM_PTR)
dst = 0x29f10000
mu.mem_write(FM_PTR, struct.pack("<I", dst))
for n, hdr in ((300, lambda n: b"\xda" + struct.pack(">H", n)), (200, lambda n: b"\xc4" + bytes([n])),
               (4000, lambda n: b"\xc5" + struct.pack(">H", n)), (40, lambda n: b"\xd9" + bytes([n]))):
    payload = os.urandom(n)
    check(hdr(n) + payload)
    assert bytes(mu.mem_read(dst, n)) == payload
    dst += n
    assert word(FM_PTR) == dst
# seq 1: a head of the address and of the code to call after the copy
CALLED = 0x29f18000                            # push {lr}; ldr r0, [pc, #8]; ldr r1, [r0]; adds r1, #1; str r1, [r0]; pop {pc}; .word COUNT
mu.mem_write(CALLED, struct.pack("<6HI", 0xB500, 0x4802, 0x6801, 0x3101, 0x6001, 0xBD00, CALLED + 64))
for n, fn, hdr in ((24, 0, 0xd9), (247, CALLED | 1, 0xd9), (471, 0, 0xda), (471, CALLED | 1, 0xda), (0, CALLED | 1, 0xd9)):
    dst, payload, was = 0x29f12345 + n, os.urandom(n), word(CALLED + 64)
    mu.mem_write(dst - 4, bytes(n + 8))
    body = struct.pack("<2I", dst, fn) + payload
    check((b"\xda" + struct.pack(">H", n + 8) if hdr == 0xda else bytes([hdr, n + 8])) + body, 1)
    assert bytes(mu.mem_read(dst - 4, n + 8)) == bytes(4) + payload + bytes(4)
    assert word(FM_PTR) == dst + n and word(CALLED + 64) - was == bool(fn)
for n in range(8):                             # too short for a head: nothing
    check(bytes([0xd9, n]) + bytes(n), 1)
    assert word(FM_PTR) == dst
check(b"\xc0", 1)
check(b"\xc0")                                 # nil: nothing written
assert word(FM_PTR) == dst
call(BASE + UNSET)
assert word(TBL) == NO_PARAMS
print("live_bulk: str8/16, bin8/16, nil, set/unset check: OK")
