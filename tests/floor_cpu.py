"""The stand-in Floor's processor, for floor_check's module: it runs the very bytes that are in the stand-in's RAM (unicorn), when
a call or the command table leads into them. What the module calls of the firmware is played here: the reply 0x280ed960,
the sector read 0x1000504c, and for the request that asks for it (`command`) the sector write 0x10005194. Anything else that
is run fails the test.

The stock code the module looks at (its list of {address, bytes, CRC-32}) is no part of the repo: where it would be lie
zeros and four bytes that give the same CRC-32."""
import ctypes
import struct
import zlib

LO, SIZE = 0x28000000, 0x2000000
TABLE, CMD = 0x281C927C, 0x1D
ENTRY = TABLE + 20 * CMD
AT, MODULE_END = 0x29F0A000, 0x29F0A800
UNPACK, UNPACK_END = 0x29F0B000, 0x29F0B920              # (floor_unpack's code, the way into it, and its look at the fast place)
LIST, LIST_END = 0x29F02C00, 0x29F02D00                  # (floor_list's routine)
CHIP, CHIP_END = 0x10011870, 0x10020000                  # (the on-chip RAM our builds use; the fast place is in it)
STOCK, STOCK_N = 0x388, 4
REPLY, READ, WRITE, NO_PARAMS = 0x280ED960, 0x1000504C, 0x10005194, 0x280F77FC
STACK, RET, REQUEST, CONTEXT = 0x20008000, 0x20000100, 0x20001001, 0x20000200       # (the request lies unaligned)
BUF, LOOK_A = 0x29F20000, 0x29F60000


def same_crc(n, want):
    """n >= 4 bytes whose CRC-32 is want: zeros and four bytes (the CRC is linear in them)."""
    head = zlib.crc32(bytes(n - 4))
    base = zlib.crc32(bytes(4), head)
    rows = []
    for bit in range(32):
        rows.append((zlib.crc32(struct.pack("<I", 1 << bit), head) ^ base, 1 << bit))
    need, tail, used = want ^ base, 0, []
    for bit in range(31, -1, -1):
        k = next((i for i, (v, _) in enumerate(rows) if v >> bit & 1 and i not in used), None)
        assert k is not None
        used.append(k)
        v, m = rows[k]
        rows = [(a ^ v, b ^ m) if i != k and a >> bit & 1 else (a, b) for i, (a, b) in enumerate(rows)]
        if need >> bit & 1:
            need, tail = need ^ v, tail ^ m
    out = bytes(n - 4) + struct.pack("<I", tail)
    assert zlib.crc32(out) == want
    return out


class Cpu:
    def __init__(self, state):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_PROT_ALL
        from unicorn import arm_const as a
        self.state, self.a, self.reply = state, a, None
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.ram = (ctypes.c_char * SIZE).from_buffer(state.mem)        # (the stand-in's RAM itself, no copy)
        mu.mem_map_ptr(LO, SIZE, UC_PROT_ALL, ctypes.addressof(self.ram))
        mu.mem_map(0x10000000, 0x100000)
        mu.mem_map(0x20000000, 0x10000)
        mu.hook_add(UC_HOOK_CODE, self.outside, begin=0, end=CHIP - 1)
        mu.hook_add(UC_HOOK_CODE, self.outside, begin=CHIP_END, end=LIST - 1)
        mu.hook_add(UC_HOOK_CODE, self.outside, begin=LIST_END, end=AT - 1)
        mu.hook_add(UC_HOOK_CODE, self.outside, begin=MODULE_END, end=UNPACK - 1)
        mu.hook_add(UC_HOOK_CODE, self.outside, begin=UNPACK_END, end=0xFFFFFFFF)
        self.stock, self.reads, self.asked = False, [], b""
        self.more = {}                                                  # {address: what a call there does (r0, r1, r2) -> r0, or None: as below}

    def _stock(self):
        """The stock code the uploaded module names, as far as its CRC-32 goes (state.firmware False: another firmware's)."""
        self.stock = True
        if not getattr(self.state, "firmware", True):
            return
        for k in range(STOCK_N):
            addr, n, crc = struct.unpack_from("<3I", self.state.mem, AT - LO + STOCK + 12 * k)
            assert 4 <= n <= 0x400 and (LO <= addr < AT or 0x10000000 <= addr < 0x10011870), hex(addr)
            self.mu.mem_write(addr, same_crc(n, crc))

    def outside(self, mu, pc, size, _):
        a = self.a
        r0, r1, r2, r3, sp = (mu.reg_read(r) for r in (a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3,
                                                     a.UC_ARM_REG_SP))
        if pc == RET:
            return
        assert sp % 8 == 0, "a call with the stack not 8-byte aligned"
        ret = self.more[pc](r0, r1, r2) if pc in self.more else None
        if ret is not None:
            pass
        elif pc == REPLY:
            assert self.reply is None, "two replies to a request"
            n = struct.unpack("<I", mu.mem_read(sp, 4))[0]
            self.reply = (r0, r1, r2, bytes(mu.mem_read(r3, n)))
            ret = 0
        elif pc == READ:
            assert BUF <= r0 and r2 and r0 + 512 * r2 <= LOOK_A, "a transfer over Look A"
            self.reads.append(r1)
            ret = getattr(self.state, "fail", {}).get(r1, 512 * r2)
            if ret >= 0:
                mu.mem_write(r0, self.state.sectors(r1, r2))
        elif pc == WRITE and self.asked == b"HXFW":
            assert BUF <= r0 and r2 and r0 + 512 * r2 <= LOOK_A and 0x400000 <= r1 and r1 + r2 <= 0x760000, "a write beside its place"
            ret = getattr(self.state, "fail", {}).get(r1, 512 * r2)
            if ret >= 0:
                self.state.put(r1, bytes(mu.mem_read(r0, 512 * r2)))
                self.state.writes.append((r1, r2))
        else:
            self.wrong = f"code run at {pc:#x}"
            mu.emu_stop()
            return
        mu.reg_write(a.UC_ARM_REG_R0, ret & 0xFFFFFFFF)
        for reg in (a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3, a.UC_ARM_REG_R12):
            mu.reg_write(reg, 0xDEADBEEF)                               # (a call keeps none of these)
        mu.reg_write(a.UC_ARM_REG_PC, mu.reg_read(a.UC_ARM_REG_LR))

    def run(self, addr, r0=0, r1=0):
        a, mu = self.a, self.mu
        if not self.stock:
            self._stock()
        keep = [a.UC_ARM_REG_R4, a.UC_ARM_REG_R5, a.UC_ARM_REG_R6, a.UC_ARM_REG_R7, a.UC_ARM_REG_R8]
        for k, reg in enumerate(keep):
            mu.reg_write(reg, 0x11111111 * (k + 1))
        for reg, v in ((a.UC_ARM_REG_R0, r0), (a.UC_ARM_REG_R1, r1), (a.UC_ARM_REG_SP, STACK), (a.UC_ARM_REG_LR, RET | 1)):
            mu.reg_write(reg, v)
        self.wrong = None
        mu.ctl_remove_cache(AT, MODULE_END)                             # (the modules may have been uploaded again)
        mu.ctl_remove_cache(UNPACK, UNPACK_END)
        mu.ctl_remove_cache(LIST, LIST_END)
        mu.ctl_remove_cache(CHIP, CHIP_END)
        mu.emu_start(addr | 1, RET, count=20_000_000)
        assert self.wrong is None, self.wrong
        assert mu.reg_read(a.UC_ARM_REG_PC) == RET and mu.reg_read(a.UC_ARM_REG_SP) == STACK
        assert [mu.reg_read(r) for r in keep] == [0x11111111 * (k + 1) for k in range(5)], "a register is not kept"
        r = mu.reg_read(a.UC_ARM_REG_R0)
        return r - (1 << 32) if r >> 31 else r

    def command(self, rid, params):
        """What the dispatcher 0x280ee2a8 does with command 0x1d -> (status, result) of the reply."""
        w4, w8 = struct.unpack_from("<2I", self.state.mem, ENTRY - LO + 4)
        if not w4:
            return 255, {0x6F: -45}
        assert w4 == NO_PARAMS | 1 and w8 == AT | 1, "another's command"
        import msgpack
        body = b"\x83\x66" + msgpack.packb(rid) + b"\x64\x1d\x65" + params
        self.mu.mem_write(REQUEST, body)
        self.mu.mem_write(CONTEXT, struct.pack("<3I2H", REQUEST, len(body), len(body) - len(params), rid, CMD))
        self.reply, self.asked = None, bytes(params[-32:-28])
        r = self.run(w8, 0x20000040, CONTEXT)
        self.asked = b""
        if r < 0:
            assert self.reply is None
            return 255, {0x6F: r}
        stream, seq, status, raw = self.reply
        assert (stream, seq, r) == (0x20000040, rid, 0)
        return status, msgpack.unpackb(raw)


def of(state):
    cpu = getattr(state, "cpu", None)
    if cpu is None or cpu.ram is None:
        cpu = state.cpu = Cpu(state)
    return cpu
