"""Run the Key Listen save guard (save_guard_arm.py) in a small Thumb interpreter (capstone decode):
from the patched call sites through the caves to stubs of 0x280ff414 / 0x2814019c, against made-up block
bodies. Checks: only Hard Gate Mono (preset id 122) with >= 9 values has value 8 zeroed, nothing else in
memory changes, the stock calling state (r0, r1, r2, lr) reaches the callee, callee-saved registers and sp
come back, and hook B returns 0x2814019c's result to the stock return address."""
import os
import random
import struct
import sys

import capstone
from capstone import arm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_guard_arm as g  # noqa: E402

CAVE = 0x10012040          # any word-aligned cave address
BODY_A = 0x281DD500        # inside the flow scratch buffer
BUF_B = 0x2819838C         # the Favorites buffer
SP0 = 0x20010000
HG_PID = 122            # Hard Gate Mono (Table 1, name index 214): pinned here, not taken from the module


class Stop(Exception):
    pass


class Cpu:
    preload = []                                   # (base, bytes) loaded into every Cpu (build 25: the model table)

    def __init__(self):
        self.mem, self.r = {}, [0] * 16
        for base, b in self.preload:
            self.load(base, b)
        self.n = self.z = self.c = self.v = False
        self.md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        self.md.detail = True
        self.stubs = {}

    def load(self, base, b):
        for i, x in enumerate(b):
            self.mem[base + i] = x

    def r8(self, a): return self.mem.get(a, 0)
    def r32(self, a): return sum(self.r8(a + k) << 8 * k for k in range(4))
    def w8(self, a, v): self.mem[a] = v & 0xFF
    def w32(self, a, v): [self.w8(a + k, v >> 8 * k) for k in range(4)]

    def reg(self, cs):
        m = {arm.ARM_REG_R0 + i: i for i in range(13)}
        m.update({arm.ARM_REG_SB: 9, arm.ARM_REG_SL: 10, arm.ARM_REG_FP: 11, arm.ARM_REG_IP: 12,
                  arm.ARM_REG_SP: 13, arm.ARM_REG_LR: 14, arm.ARM_REG_PC: 15})
        return m[cs]

    def cond(self, cc):
        return {arm.ARM_CC_EQ: self.z, arm.ARM_CC_NE: not self.z, arm.ARM_CC_LO: not self.c,
                arm.ARM_CC_HS: self.c, arm.ARM_CC_AL: True, arm.ARM_CC_INVALID: True,
                arm.ARM_CC_LT: self.n != self.v, arm.ARM_CC_GE: self.n == self.v,   # LT / GE: build 23
                arm.ARM_CC_LS: (not self.c) or self.z, arm.ARM_CC_HI: self.c and not self.z}[cc]   # LS / HI: build 25

    def go(self, target):
        assert target & 1, f"branch to ARM state {target:#x}"
        self.r[15] = target & ~1

    def run(self, pc, stop, limit=500):
        self.r[15] = pc
        for _ in range(limit):
            pc = self.r[15]
            if pc in self.stubs:
                self.stubs[pc](self)
                continue
            if pc == stop:
                return
            ins = next(self.md.disasm(bytes(self.r8(pc + k) for k in range(4)), pc, 1))
            m, ops, r, nxt = ins.mnemonic, ins.operands, self.reg, pc + ins.size
            if m in ("movw", "movt"):
                d = r(ops[0].reg); imm = ops[1].imm & 0xFFFF
                self.r[d] = imm if m == "movw" else (self.r[d] & 0xFFFF) | imm << 16
            elif m == "blx":
                self.r[14] = nxt | 1; self.go(self.r[r(ops[0].reg)]); continue
            elif m == "bl":                           # (build 23)
                self.r[14] = nxt | 1; self.r[15] = ops[0].imm; continue
            elif m == "bx":                           # (build 23)
                self.go(self.r[r(ops[0].reg)]); continue
            elif m in ("sub", "add") and len(ops) == 2 and ops[0].reg == arm.ARM_REG_SP:   # sub / add sp, #imm
                self.r[13] = (self.r[13] + (-1 if m == "sub" else 1) * ops[1].imm) & 0xFFFFFFFF
            elif m == "add" and len(ops) == 3 and ops[1].reg == arm.ARM_REG_SP:            # add rd, sp, #imm
                self.r[r(ops[0].reg)] = (self.r[13] + ops[2].imm) & 0xFFFFFFFF
            elif m == "str":                          # str rt, [rn, #imm] (build 23)
                self.w32(self.r[r(ops[1].mem.base)] + ops[1].mem.disp, self.r[r(ops[0].reg)])
            elif m in ("ldr", "ldr.w") and ops[1].mem.base != arm.ARM_REG_PC:              # (build 23)
                self.r[r(ops[0].reg)] = self.r32(self.r[r(ops[1].mem.base)] + ops[1].mem.disp)
            elif m == "mov":
                self.r[r(ops[0].reg)] = self.r[r(ops[1].reg)]
            elif m in ("add.w", "addw"):
                self.r[r(ops[0].reg)] = (self.r[r(ops[1].reg)] + ops[2].imm) & 0xFFFFFFFF
            elif m == "add" and len(ops) == 2 and ops[1].type == arm.ARM_OP_REG:   # add rdn, rm (flow guard)
                self.r[r(ops[0].reg)] = (self.r[r(ops[0].reg)] + self.r[r(ops[1].reg)]) & 0xFFFFFFFF
            elif m in ("ldrb", "strb.w", "strb"):
                a = self.r[r(ops[1].mem.base)] + ops[1].mem.disp
                if m == "ldrb": self.r[r(ops[0].reg)] = self.r8(a)
                else: self.w8(a, self.r[r(ops[0].reg)])
            elif m in ("ldr", "ldr.w"):
                assert ops[1].mem.base == arm.ARM_REG_PC
                v = self.r32(((pc + 4) & ~3) + ops[1].mem.disp)
                if r(ops[0].reg) == 15:
                    self.go(v); continue
                self.r[r(ops[0].reg)] = v
            elif m == "cmp":
                a = self.r[r(ops[0].reg)]
                b = self.r[r(ops[1].reg)] if ops[1].type == arm.ARM_OP_REG else ops[1].imm
                res = (a - b) & 0xFFFFFFFF
                self.n, self.z, self.c = bool(res >> 31), res == 0, a >= b
                self.v = bool(((a ^ b) & (a ^ res)) >> 31)
            elif m == "orrs":
                res = self.r[r(ops[0].reg)] | self.r[r(ops[1].reg)]
                self.r[r(ops[0].reg)] = res; self.n, self.z = bool(res >> 31), res == 0
            elif m == "adds" and len(ops) == 2:       # adds rd, #imm (the probes, test build 18)
                res = (self.r[r(ops[0].reg)] + ops[1].imm) & 0xFFFFFFFF
                self.r[r(ops[0].reg)] = res; self.n, self.z = bool(res >> 31), res == 0
            elif m == "subs" and len(ops) == 2 and ops[1].type == arm.ARM_OP_IMM:   # subs rd, #imm (build 25)
                a, b = self.r[r(ops[0].reg)], ops[1].imm
                res = (a - b) & 0xFFFFFFFF
                self.r[r(ops[0].reg)] = res
                self.n, self.z, self.c = bool(res >> 31), res == 0, a >= b
                self.v = bool(((a ^ b) & (a ^ res)) >> 31)
            elif m in ("rsbs", "negs") and (len(ops) == 2 or ops[2].imm == 0):   # negs rd, rm (HGS1D's hex)
                res = (-self.r[r(ops[1].reg)]) & 0xFFFFFFFF
                self.r[r(ops[0].reg)] = res; self.n, self.z = bool(res >> 31), res == 0
            elif m == "lsrs" and ops[-1].type == arm.ARM_OP_REG:   # lsrs rdn, rm (HGS1D's hex)
                res = self.r[r(ops[0].reg)] >> (self.r[r(ops[-1].reg)] & 0xFF) if (self.r[r(ops[-1].reg)] & 0xFF) < 32 else 0
                self.r[r(ops[0].reg)] = res; self.n, self.z = bool(res >> 31), res == 0
            elif m == "ands" and ops[-1].type == arm.ARM_OP_REG:   # ands rdn, rm (HGS1D's hex)
                res = self.r[r(ops[0].reg)] & self.r[r(ops[-1].reg)]
                self.r[r(ops[0].reg)] = res; self.n, self.z = bool(res >> 31), res == 0
            elif m == "nop":                          # (HGT1: the title site's nop before its ldr.w pc)
                pass
            elif m == "adr":                          # adr rd, #imm (build 25: the model table)
                self.r[r(ops[0].reg)] = ((pc + 4) & ~3) + ops[1].imm
            elif m == "movs":
                self.r[r(ops[0].reg)] = ops[1].imm; self.n, self.z = False, ops[1].imm == 0
            elif m in ("blo", "bne", "beq", "b", "b.w", "blt", "bge", "bls", "bhi", "bhs"):
                if self.cond(ins.cc):
                    self.r[15] = ops[0].imm; continue
            elif m in ("push", "push.w"):
                for op in reversed(ops):
                    self.r[13] -= 4; self.w32(self.r[13], self.r[r(op.reg)])
            elif m in ("pop", "pop.w"):
                for op in ops:
                    v = self.r32(self.r[13]); self.r[13] += 4
                    if r(op.reg) == 15:
                        self.go(v); break
                    self.r[r(op.reg)] = v
                else:
                    self.r[15] = nxt
                continue
            else:
                raise AssertionError(f"{pc:#x}: {m} {ins.op_str} not modelled")
            self.r[15] = nxt
        raise AssertionError("no stop")


def body(pid, vals, types=None):
    """A block body as HelixCore fills it: key-24 bytes (flag, pid, cab), kind, enabled, n, n, values."""
    types = types or [3] * len(vals)
    b = bytearray([0]) + struct.pack("<Ii", pid, -1) + bytes([1, 1, len(vals), len(vals)])
    for t, v in zip(types, vals):
        b += bytes([t]) + (struct.pack("<f", v) if t == 3 else struct.pack("<I", int(v)))
    return bytes(b) + bytes(random.Random(pid * 31 + len(vals)).getrandbits(8) for _ in range(0x60))


def gate(listen, typ=2):
    return body(HG_PID, [-50, -60, 0.01, 0.01, 0, 1, 20, 20000, listen], [3, 3, 3, 3, 3, 2, 3, 3, typ])


def cpu_with_sites(mark=False):
    code, oa, ob = g.build(mark=mark) if mark else g.build()
    c = Cpu()
    c.load(CAVE, code)
    for site, b in g.site_patches(CAVE + oa, CAVE + ob).items():
        c.load(site, b)
        c.load(site + len(b), b"\x00\xbf" * 4)
    return c


def snapshot(c, base, n):
    return bytes(c.r8(base + k) for k in range(n))


def run_a(b, mark=False):
    """Hook A from SITE_A: r4 = writer, r5 = body; the stub at 0x280ff414 checks what it gets."""
    c = cpu_with_sites(mark)
    c.load(BODY_A, b)
    regs = {k: 0x1000 + 0x11 * k for k in range(4, 12)}
    for k, v in regs.items(): c.r[k] = v
    c.r[4], c.r[5], c.r[13], c.r[14] = 0xAB0, BODY_A, SP0, 0xDEAD
    seen = {}

    def pack_values(cpu):
        seen.update(r0=cpu.r[0], r1=cpu.r[1], lr=cpu.r[14], sp=cpu.r[13],
                    saved=[cpu.r[k] for k in range(4, 12)])
        cpu.go(cpu.r[14])
    c.stubs[g.PACK_VALUES] = pack_values
    c.run(g.SITE_A, g.RET_A)
    assert seen["r0"] == 0xAB0 and seen["r1"] == BODY_A + 0x0B and seen["lr"] == g.RET_A | 1 and seen["sp"] == SP0
    assert seen["saved"] == [0xAB0, BODY_A] + [regs[k] for k in range(6, 12)]
    assert c.r[13] == SP0
    return snapshot(c, BODY_A, len(b))


def run_b(item, result=0x0, typ=6, mark=False):
    """Hook B from SITE_B: r5 = buffer, r7 = context; the stub of 0x2814019c fills the buffer."""
    c = cpu_with_sites(mark)
    regs = {k: 0x2000 + 0x13 * k for k in range(4, 12)}
    regs[5], regs[7] = BUF_B, 0xC7C
    for k, v in regs.items(): c.r[k] = v
    c.r[13], c.r[14] = SP0, 0xDEAD
    filled = bytes([typ]) + b"\xff\xff\xff\xff" + item
    seen = {}

    def copy_block(cpu):
        seen.update(r0=cpu.r[0], r1=cpu.r[1], r2=cpu.r[2])
        cpu.load(cpu.r[2], filled)
        for k in (1, 2, 3, 12): cpu.r[k] = 0x5A5A0000 + k
        cpu.r[0] = result
        cpu.go(cpu.r[14])
    c.stubs[g.COPY_BLOCK] = copy_block
    c.run(g.SITE_B, g.RET_B)
    assert seen == dict(r0=0xC7C, r1=SP0, r2=BUF_B), seen
    assert c.r[0] == result and c.r[13] == SP0
    assert [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    return filled, snapshot(c, BUF_B, len(filled))


def expect_zeroed(before, after, at):
    diff = [i for i in range(len(before)) if before[i] != after[i]]
    assert all(at <= i < at + 4 for i in diff), [hex(i) for i in diff]
    assert after[at:at + 4] == bytes(4)


def main():
    ok = 0
    v8 = 0x36                                      # value 8's bytes in the body
    # A: preset pack
    for b, zero in [(gate(1), True), (gate(1, 3), True), (body(HG_PID, [0] * 8 + [1.0]), True),
                    (gate(0), False), (body(HG_PID, [-50, -60, 0.01, 0.01, 0]), False),
                    (body(HG_PID + 1, [0] * 9 + [1]), False), (body(HG_PID | 0x100, [0] * 9), False),
                    (body(HG_PID << 8, [0] * 9), False), (body(HG_PID, [1] * 12, [2] * 12), True)]:
        after = run_a(b)
        if zero:
            expect_zeroed(b, after, v8)
        else:
            assert after == b
        ok += 1
    # B: block copy (user default, Favorites)
    for item, typ, zero in [(gate(1), 6, True), (gate(1, 3), 6, True), (gate(0), 6, False),
                            (gate(1), 5, False), (gate(1), 0, False),
                            (body(HG_PID, [-50, -60, 0.01, 0.01, 0]), 6, False),
                            (body(HG_PID + 2, [1] * 9, [2] * 9), 6, False)]:
        for res in (0, 0x122, 0xFFFFFFD4):
            before, after = run_b(item, res, typ)
            if zero:
                expect_zeroed(before, after, 5 + v8)
            else:
                assert after == before
            ok += 1
    # marker (test build 19): hook A also sets Key (value 5) = DI in Hard Gate Mono bodies with >= 6 values;
    # hook B unchanged
    key_at = 0x26                                  # Key's type byte: pinned here, not taken from the module
    for b, key, zero in [(gate(1), True, True), (gate(0), True, False), (gate(1, 3), True, True),
                         (body(HG_PID, [0] * 8 + [1.0]), True, True),
                         (body(HG_PID, [-50, -60, 0.01, 0.01, 0, 0], [3, 3, 3, 3, 3, 2]), True, False),
                         (body(HG_PID, [-50, -60, 0.01, 0.01, 0]), False, False),
                         (body(HG_PID + 1, [0] * 9 + [1]), False, False),
                         (body(HG_PID | 0x100, [1] * 9, [2] * 9), False, False),
                         (body(HG_PID << 8, [1] * 9, [2] * 9), False, False)]:
        after = run_a(b, mark=True)
        want = bytearray(b)
        if key:
            want[key_at:key_at + 5] = bytes([2, 1, 0, 0, 0])
        if zero:
            want[v8:v8 + 4] = bytes(4)
        assert after == bytes(want), (b.hex(), after.hex())
        ok += 1
    for item, typ, zero in [(gate(1), 6, True), (gate(0), 6, False), (gate(1), 5, False)]:
        before, after = run_b(item, 0x122, typ, mark=True)
        if zero:
            expect_zeroed(before, after, 5 + v8)
        else:
            assert after == before
        ok += 1
    print(f"save guard: {ok} cases PASS (A: preset pack, B: block copy; sites {g.SITE_A:#x}, {g.SITE_B:#x})")


if __name__ == "__main__":
    main()
