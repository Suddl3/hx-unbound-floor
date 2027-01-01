"""Run exclusive Listen on the change notify (notify_guard_arm.py, hook H) in test_save_guard's Thumb interpreter:
from the patched start of NOTIFY 0x2813ba7c through the cave and the trampoline (NOTIFY's 10 stock bytes) to a stub
of the rest of NOTIFY at 0x2813ba86 (records the call, then runs NOTIFY's own epilogue: pop {r4-r8, pc}; its
`sub sp, #0xa8` / `add sp, #0xa8` pair cancels), with stubs of the resolvers 0x2813dfb8 / 0x2813e2e4, 0x2813e500,
0x2813e578, the item writer 0x2814019c, the getter 0x2813ee40 and the setter 0x2813f3f4 over made-up blocks 0..39
with a Listen state each.

Checks: the caller's notify always runs first and its result comes back; only when B = 8, the new value is On and
the block is a Hard Gate Mono with 9+ values: every OTHER such block whose Listen is On gets exactly one setter call
(same param reference, value Off = same type byte + 4 zero bytes) and one notify of it, in block order; blocks
already Off, non-gates and failed sets get no notify; the resolver follows core[0x5331]; the res handle flows
resolver -> 0x2813e578 -> item writer / getter / setter; nothing locks; the caller's param and value bytes are
untouched; r4..r11 and sp restored; every called stub gets an 8-byte-aligned stack."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notify_guard_arm as ng  # noqa: E402
import test_save_guard as t  # noqa: E402

NOTIFY, RESUME = 0x2813BA7C, 0x2813BA86            # pinned here, not taken from the module
GETTER, SETTER, COPY = 0x2813EE40, 0x2813F3F4, 0x2814019C
DFB8, E2E4, E500, E578 = 0x2813DFB8, 0x2813E2E4, 0x2813E500, 0x2813E578
STOCK = bytes.fromhex("2de9f041" "0546" "00f58040")
RET = 0x28100000
CORE = 0x284D0000
PARAM, VALUE = 0x20020000, 0x20020100
TAG = 0xB10C5AA5                                   # no zero byte: catches frame overlaps
TABLE = False        # build 25 (test_listen_table.py): hook H with the model table: Off has the block's own type


def item(typ, body):
    b = bytes([typ]) + b"\x11\x22\x33\x44" + body
    return (b + bytes(range(256)) * 2)[:0x122]


def gate():
    return item(6, t.gate(0))


def param(a=b"\x00\x01\x00\x00", b=8, flag=0):
    return a + struct.pack("<I", b) + bytes([flag])


def run(block, prm, val, blocks, listen, result=0, alt=0, fail_set=(), bad_resolve=(), idx_of=None):
    """blocks: n -> item; listen: n -> 5-byte value (current Listen). Returns (notifies after the first, sets).
    idx_of: n -> the Listen index the inner calls must use for block n (default 8, Hard Gate Mono)."""
    idx_of = idx_of or {}
    code, oh = ng.build()
    c = t.Cpu()
    c.load(t.CAVE, code)
    c.load(NOTIFY, ng.site_patches(t.CAVE + oh)[NOTIFY])
    c.load(PARAM, prm); c.load(VALUE, val)
    c.w8(CORE + 0x5331, alt)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[0], c.r[1], c.r[2], c.r[3] = CORE, block, PARAM, VALUE
    c.r[13], c.r[14] = t.SP0, RET | 1
    notes, sets, resolved = [], [], []
    state = dict(listen)

    def ret(cpu, r0):
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.r[0] = r0 & 0xFFFFFFFF
        cpu.go(cpu.r[14])

    def aligned(cpu):
        assert cpu.r[13] % 8 == 0, hex(cpu.r[13])

    def res_n(cpu, p):
        assert cpu.r32(p) == TAG and cpu.r8(p + 4) == 0xE5, "res not through 0x2813e578"
        return cpu.r8(p + 5)

    def resume(cpu):                                   # inside NOTIFY after its first 10 bytes
        assert cpu.r[5] == CORE and cpu.r[0] == CORE + 0x4000
        notes.append((cpu.r[1], t.snapshot(cpu, cpu.r[2], 9), t.snapshot(cpu, cpu.r[3], 5)))
        r0 = result if len(notes) == 1 else 0
        for k in range(0, 9):
            cpu.r[k] = 0x5A5A0000 + k
        cpu.r[12] = 0x5A5A000C
        cpu.r[0] = r0
        for k in (4, 5, 6, 7, 8):                      # NOTIFY's epilogue: pop {r4-r8, pc}
            cpu.r[k] = cpu.r32(cpu.r[13]); cpu.r[13] += 4
        pc = cpu.r32(cpu.r[13]); cpu.r[13] += 4
        cpu.go(pc)

    def resolver(which):
        def f(cpu):
            aligned(cpu)
            assert which == ("alt" if alt == 1 else "plain"), which
            n, p = cpu.r[0], cpu.r[1]
            resolved.append(n)
            if n > 39 or n in bad_resolve:
                return ret(cpu, -22)
            cpu.w32(p, TAG); cpu.w8(p + 4, 0xD0); cpu.w8(p + 5, n); cpu.w8(p + 6, 0); cpu.w8(p + 7, 0)
            ret(cpu, 0)
        return f

    def e500(cpu):
        n = cpu.r[0]
        cpu.r[0] = n // 20
        cpu.go(cpu.r[14])

    def e578(cpu):
        aligned(cpu)
        assert cpu.r[0] == CORE
        p = cpu.r[2]
        assert cpu.r32(p) == TAG and cpu.r8(p + 4) == 0xD0 and cpu.r[1] == cpu.r8(p + 5) // 20
        cpu.w8(p + 4, 0xE5)
        ret(cpu, p)

    def copy(cpu):
        aligned(cpu)
        assert cpu.r[0] == CORE
        n = res_n(cpu, cpu.r[1])
        buf = cpu.r[2]
        if n in blocks:
            cpu.load(buf, blocks[n]); return ret(cpu, 0)
        cpu.load(buf, bytes(0x122)); ret(cpu, -44)     # empty position

    def prm_ok(cpu, n):                                # A and flag as the caller's, B = that model's Listen
        p = t.snapshot(cpu, cpu.r[2], 9)
        assert p[:4] == prm[:4] and p[8] == prm[8] and p[4:8] == struct.pack("<I", idx_of.get(n, 8)), (n, p)
        assert TABLE or cpu.r[2] == PARAM

    def getter(cpu):
        aligned(cpu)
        assert cpu.r[0] == CORE
        n = res_n(cpu, cpu.r[1])
        prm_ok(cpu, n)
        cpu.load(cpu.r[3], state.get(n, b"\x02" + bytes(4)))
        ret(cpu, 0)

    def setter(cpu):
        aligned(cpu)
        assert cpu.r[0] == CORE
        n = res_n(cpu, cpu.r[1])
        prm_ok(cpu, n)
        v = t.snapshot(cpu, cpu.r[3], 5)
        sets.append((n, v))
        if n in fail_set:
            return ret(cpu, -5)
        state[n] = v
        ret(cpu, 0)

    c.stubs.update({RESUME: resume, DFB8: resolver("plain"), E2E4: resolver("alt"), E500: e500, E578: e578,
                    COPY: copy, GETTER: getter, SETTER: setter})
    c.run(NOTIFY, RET, limit=40000)
    assert c.r[0] == result & 0xFFFFFFFF, hex(c.r[0])
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    assert t.snapshot(c, PARAM, 9) == prm and t.snapshot(c, VALUE, 5) == val
    assert notes[0] == (block, prm, val)
    return notes[1:], sets, state


def main():
    assert (ng.NOTIFY, ng.RESUME, ng.GETTER, ng.SETTER, ng.COPY) == (NOTIFY, RESUME, GETTER, SETTER, COPY)
    assert (ng.RESOLVE, ng.RESOLVE_ALT, ng.PATH_OF, ng.RESOLVE2) == (DFB8, E2E4, E500, E578)
    assert ng.STOCK[NOTIFY] == STOCK
    ok = 0
    on_i, on_f, off = b"\x02\x01\x00\x00\x00", b"\x03\x00\x00\x80\x3f", b"\x02\x00\x00\x00\x00"
    other = item(6, t.body(t.HG_PID + 1, [1] * 9, [2] * 9))
    stock5 = item(6, t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0]))
    not6 = item(7, t.gate(1))
    gates = (0, 3, 7, 12, 25, 39)
    many = {n: gate() for n in gates}
    many.update({4: other, 6: stock5, 8: not6, 12: item(6, t.body(t.HG_PID, [1] * 12, [2] * 12))})
    listen_on = {n: on_i for n in gates}
    listen_on.update({4: on_i, 6: on_i, 8: on_i})      # non-gates "On" in their slot 8: never touched
    # nothing else: not Listen, Off, not a gate, not a block
    for prm, val, blk in [(param(b=7), on_i, 7), (param(b=0x108), on_i, 7), (param(b=9), on_i, 7),
                          (param(), off, 7), (param(), b"\x03" + bytes(4), 7),
                          (param(), on_i, 4), (param(), on_i, 6), (param(), on_i, 8), (param(), on_i, 30),
                          (param(), on_i, 0x2A), (param(), on_i, 0xFFFFFFFF)]:
        for res in (0, 0xFFFFFFFE):
            extra, sets, _ = run(blk, prm, val, many, listen_on, res)
            assert extra == [] and sets == [], (prm, val, blk, extra, sets)
            ok += 1
    # exclusive: every other gate with Listen On gets Off (set + notify); A / flag passed through, any A
    for prm in (param(), param(a=b"\x01\x00\x02\x00", flag=1), param(a=b"\xfe\xff\xff\xff"),
                param(a=b"\xfd\xff\xff\xff", flag=1)):
        for val in (on_i, on_f, b"\x02\x00\x00\x00\x01"):
            for blk, res, alt in ((7, 0, 0), (3, 1, 1), (39, 0xFFFFFFF0, 0), (0, 0, 1)):
                extra, sets, state = run(blk, prm, val, many, listen_on, res, alt)
                offv = (on_i if TABLE else val)[:1] + bytes(4)     # table: Off of the block's own type
                want = [n for n in gates if n != blk]
                assert sets == [(n, offv) for n in want], (blk, sets)
                assert extra == [(n, prm, offv) for n in want], (blk, extra)
                assert all(state[n] == offv for n in want) and state[blk] == listen_on[blk]
                assert all(state[n] == on_i for n in (4, 6, 8))
                ok += 1
    # gates already Off: no set, no notify; only the ones On
    mixed = {n: (on_i if n in (12, 39) else off) for n in gates}
    extra, sets, _ = run(3, param(), on_i, many, mixed)
    assert sets == [(12, off), (39, off)] and [e[0] for e in extra] == [12, 39], (sets, extra)
    ok += 1
    # a failed set: no notify for that block, the rest go on
    extra, sets, _ = run(3, param(), on_i, many, listen_on, fail_set=(12,))
    assert [s[0] for s in sets] == [0, 7, 12, 25, 39] and [e[0] for e in extra] == [0, 7, 25, 39]
    ok += 1
    # a block that doesn't resolve is skipped
    extra, sets, _ = run(3, param(), on_i, many, listen_on, bad_resolve=(25,))
    assert [e[0] for e in extra] == [0, 7, 12, 39]
    ok += 1
    # the only gate: nothing else
    extra, sets, _ = run(7, param(), on_i, {7: gate()}, {7: on_i})
    assert extra == [] and sets == []
    ok += 1
    print(f"exclusive listen (notify): {ok} cases PASS (site {NOTIFY:#x} wrapped, trampoline -> {RESUME:#x})")


if __name__ == "__main__":
    main()
