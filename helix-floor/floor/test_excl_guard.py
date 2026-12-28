"""Run exclusive Listen (excl_guard_arm.py, hook G) in test_save_guard's Thumb interpreter: from the patched start of
the public set call 0x2813abdc through the cave, the trampoline (SET's 10 stock bytes) to a stub of the rest of SET
at 0x2813abe6 (records the call, then runs SET's real epilogue: add sp, #0x14; pop {r4-r9, pc}), and a stub of hook
B's block copy 0x281384b0 over made-up blocks 0..39.

Checks: the caller's set always runs first and its result comes back; only when it succeeded with A not -2 / -3,
B = 8, a non-zero value, on a Hard Gate Mono with 9+ values, every OTHER such block gets one set with the same
param reference and the value Off (same type byte, 4 zero bytes), in block order; nothing else is set; the caller's
param and value bytes are untouched; r4..r11 and sp restored; the copy gets (handle, n, buf, 0x122) on an
8-byte-aligned stack."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import excl_guard_arm as eg  # noqa: E402
import test_save_guard as t  # noqa: E402

SET, RESUME, COPY = 0x2813ABDC, 0x2813ABE6, 0x281384B0   # pinned here, not taken from the module
RET = 0x28100000
HANDLE = 0x284C9000
PARAM, VALUE = 0x20020000, 0x20020100
STOCK = bytes.fromhex("2de9f0430746" "85b00846")


def item(typ, body):
    b = bytes([typ]) + b"\x11\x22\x33\x44" + body
    return (b + bytes(range(256)) * 2)[:0x122]


def gate(listen=0):
    return item(6, t.gate(listen))


def param(a=b"\x00\x01\x00\x00", b=8, flag=0):
    return a + struct.pack("<I", b) + bytes([flag])


def run(block, prm, val, blocks, result=0):
    code, og = eg.build()
    c = t.Cpu()
    c.load(t.CAVE, code)
    for s, b in eg.site_patches(t.CAVE + og).items():
        c.load(s, b)
    c.load(SET, eg.site_patches(t.CAVE + og)[SET])
    c.load(PARAM, prm); c.load(VALUE, val)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[0], c.r[1], c.r[2], c.r[3] = HANDLE, block, PARAM, VALUE
    c.r[13], c.r[14] = t.SP0, RET | 1
    sets, copies = [], []

    def resume(cpu):                                   # inside SET after its prologue
        assert cpu.r[7] == HANDLE and cpu.r[0] == cpu.r[1], (hex(cpu.r[7]), cpu.r[0], cpu.r[1])
        sets.append((cpu.r[1], t.snapshot(cpu, cpu.r[2], 9), t.snapshot(cpu, cpu.r[3], 5)))
        res = result if len(sets) == 1 else 0
        for k in range(0, 10):
            cpu.r[k] = 0x5A5A0000 + k                     # SET is free to use r0..r9 (restored by its pop)
        cpu.r[12] = 0x5A5A000C
        cpu.r[0] = res
        cpu.r[13] += 0x14                                 # SET's epilogue: add sp, #0x14; pop {r4-r9, pc}
        for k in (4, 5, 6, 7, 8, 9):
            cpu.r[k] = cpu.r32(cpu.r[13]); cpu.r[13] += 4
        pc = cpu.r32(cpu.r[13]); cpu.r[13] += 4
        cpu.go(pc)

    def copy(cpu):
        assert cpu.r[0] == HANDLE and cpu.r[3] == 0x122 and cpu.r[13] % 8 == 0
        n = cpu.r[1]
        copies.append(n)
        if n in blocks:
            cpu.load(cpu.r[2], blocks[n]); cpu.r[0] = 0
        else:
            cpu.r[0] = 0xFFFFFFD4                         # -44: no block there
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.go(cpu.r[14])
    c.stubs[RESUME] = resume
    c.stubs[COPY] = copy
    c.run(SET, RET, limit=20000)
    assert c.r[0] == result, hex(c.r[0])
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    assert t.snapshot(c, PARAM, 9) == prm and t.snapshot(c, VALUE, 5) == val
    assert sets[0] == (block, prm, val)
    return sets[1:], copies


def main():
    assert (eg.SET, eg.RESUME, eg.COPY) == (SET, RESUME, COPY) and eg.STOCK[SET] == STOCK
    ok = 0
    on_i, on_f, off = b"\x02\x01\x00\x00\x00", b"\x03\x00\x00\x80\x3f", b"\x02\x00\x00\x00\x00"
    other = item(6, t.body(t.HG_PID + 1, [1] * 9, [2] * 9))
    stock5 = item(6, t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0]))
    not6 = item(7, t.gate(1))
    many = {0: gate(), 3: gate(1), 4: other, 6: stock5, 7: gate(1), 8: not6, 25: gate(), 39: gate(1),
            12: item(6, t.body(t.HG_PID, [1] * 12, [2] * 12))}
    # no extra sets: not Listen, special A, Off, failed, not a gate
    for prm, val, res, blk in [
        (param(b=7), on_i, 0, 7), (param(b=0x108), on_i, 0, 7), (param(a=b"\xfe\xff\xff\xff"), on_i, 0, 7),
        (param(a=b"\xfd\xff\xff\xff"), on_i, 0, 7), (param(), off, 0, 7), (param(), on_i, 0xFFFFFFFE, 7),
        (param(), on_i, 0, 4), (param(), on_i, 0, 6), (param(), on_i, 0, 8), (param(), on_i, 0, 30),
    ]:
        extra, copies = run(blk, prm, val, many, res)
        assert extra == [] and len(copies) <= 1, (prm, val, extra, copies)
        ok += 1
    # exclusive: every other Hard Gate Mono with 9+ values gets Listen Off, same param reference
    for prm in (param(), param(a=b"\x01\x00\x02\x00", flag=1), param(a=b"\x00\x00\xff\xff")):
        for val in (on_i, on_f, b"\x02\x00\x00\x00\x01"):
            for blk, res in ((7, 0), (3, 1), (39, 0)):
                extra, copies = run(blk, prm, val, many, res)
                want = [(n, prm, val[:1] + bytes(4)) for n in (0, 3, 7, 12, 25, 39) if n != blk]
                assert extra == want, (blk, extra)
                assert copies == [blk] + [n for n in range(40) if n != blk]
                ok += 1
    extra, _ = run(7, param(), on_i, {7: gate(1)})                     # the only gate: nothing else
    assert extra == []
    ok += 1
    print(f"exclusive listen: {ok} cases PASS (site {SET:#x} wrapped, trampoline -> {RESUME:#x}, copy {COPY:#x})")


if __name__ == "__main__":
    main()
