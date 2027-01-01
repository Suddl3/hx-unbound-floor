"""Run the Key Listen flow guard (flow_guard_arm.py, hook D) in test_save_guard's Thumb interpreter: from the patched
site through the cave to a stub of the whole-flow writer 0x281401d8, which fills a made-up 0x16a9-byte flow buffer
(1 + 20 items of 0x122). Checks: in every item of type 6 that is Hard Gate Mono (preset id 122) with >= 9 values,
value 8 is zeroed; nothing else in memory changes (other items, the byte before, bytes after the buffer); the stock
call state (r0..r2, lr) reaches the writer; r0 comes back; r4..r11 and sp are restored."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow_guard_arm as fg  # noqa: E402
import test_save_guard as t  # noqa: E402

BUF = 0x281DD46C            # the flow buffer (0x16a9 bytes: not a multiple of 4, items unaligned)
FILL = 0x281401D8           # the whole-flow writer: pinned here, not taken from the module
LOAD = 0x28146C14           # the whole-flow reader (hook E): pinned too
N, SIZE, LEN = 20, 0x122, 0x16A9
V8 = 0x36                   # Key Listen's value bytes in a body


def item(typ, body):
    b = bytes([typ]) + b"\xff\xff\xff\xff" + body
    return (b + bytes(SIZE))[:SIZE]


def flow(items, seed):
    """Byte 0 (a header byte) then 20 items; empty slots are random-looking, never type 6 gates."""
    rnd = random.Random(seed)
    out = bytearray([rnd.getrandbits(8)])
    for k in range(N):
        out += items[k] if k < len(items) and items[k] is not None else bytes([rnd.choice([0, 1, 2, 3, 7, 8])]) + \
            bytes(rnd.getrandbits(8) for _ in range(SIZE - 1))
    assert len(out) == LEN
    return bytes(out)


def run_d(filled, result=0, load=False):
    code, od, oe = fg.build(load)
    c = t.Cpu()
    c.load(t.CAVE, code)
    for site, b in fg.site_patches(t.CAVE + od, None if oe is None else t.CAVE + oe).items():
        c.load(site, b)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    regs[7] = BUF
    for k, v in regs.items():
        c.r[k] = v
    c.r[13], c.r[14] = t.SP0, 0xDEAD
    guard = bytes(range(16))
    c.load(BUF - 16, guard); c.load(BUF + LEN, guard)          # bytes around the buffer must stay
    seen = {}

    def fill(cpu):
        seen.update(r=[cpu.r[k] for k in range(3)], lr=cpu.r[14], sp=cpu.r[13])
        cpu.load(cpu.r[2], filled)
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.r[0] = result
        cpu.go(cpu.r[14])
    c.stubs[FILL] = fill
    c.run(fg.SITE_D, fg.RET_D, limit=2000)
    assert seen["r"] == [regs[6], regs[8], BUF], seen
    assert seen["sp"] == t.SP0 - 8 and seen["lr"] & 1
    assert c.r[0] == result and c.r[13] == t.SP0
    assert [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    assert t.snapshot(c, BUF - 16, 16) == guard and t.snapshot(c, BUF + LEN, 16) == guard
    return t.snapshot(c, BUF, LEN)


def run_e(image, result=0):
    """Hook E: the stored image is already in the buffer; the load reader 0x28146c14 must see it with Listen Off."""
    code, od, oe = fg.build(True)
    assert code[:len(fg.build()[0])] == fg.build()[0]          # hook D unchanged by E
    c = t.Cpu()
    c.load(t.CAVE, code)
    for site, b in fg.site_patches(t.CAVE + od, t.CAVE + oe).items():
        c.load(site, b)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    regs[7] = BUF
    for k, v in regs.items():
        c.r[k] = v
    c.r[3] = 3                                                  # the stock state at the site
    c.r[13], c.r[14] = t.SP0, 0xDEAD
    guard = bytes(range(16))
    c.load(BUF - 16, guard); c.load(BUF, image); c.load(BUF + LEN, guard)
    seen = {}

    def reader(cpu):
        seen.update(r=[cpu.r[k] for k in range(3)], lr=cpu.r[14], sp=cpu.r[13], img=t.snapshot(cpu, BUF, LEN))
        seen["n"] = seen.get("n", 0) + 1
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.r[0] = result
        cpu.go(cpu.r[14])
    c.stubs[LOAD] = reader
    c.run(fg.SITE_E, fg.RET_E, limit=2000)
    assert seen["n"] == 1 and seen["r"] == [regs[6], regs[8], BUF], seen
    assert seen["sp"] == t.SP0 - 8 and seen["lr"] & 1
    assert c.r[0] == result and c.r[13] == t.SP0
    assert [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    assert t.snapshot(c, BUF - 16, 16) == guard and t.snapshot(c, BUF + LEN, 16) == guard
    assert t.snapshot(c, BUF, LEN) == seen["img"]               # nothing changes the image after the reader
    return seen["img"]


def expect(before, after, zeroed_slots):
    want = bytearray(before)
    for k in zeroed_slots:
        at = 1 + k * SIZE + 5 + V8
        want[at:at + 4] = bytes(4)
    assert after == bytes(want), [hex(i) for i in range(LEN) if after[i] != want[i]][:8]


def main():
    ok = 0
    on, on_f, off = item(6, t.gate(1)), item(6, t.gate(1, 3)), item(6, t.gate(0))
    stock5 = item(6, t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0]))
    other = item(6, t.body(t.HG_PID + 1, [1] * 9, [2] * 9))
    wide = item(6, t.body(t.HG_PID | 0x100, [1] * 9, [2] * 9))
    not6 = [item(x, t.gate(1)) for x in (0, 5, 7, 8)]
    cases = [
        ([on], [0]), ([None] * 19 + [on], [19]), ([on_f] + [None] * 9 + [on], [0, 10]),
        ([on] * 20, list(range(20))), ([off, stock5, other, wide], []), (not6, []),
        ([on, off, on_f, stock5, on, other, None, on], [0, 2, 4, 7]), ([], []),
        ([item(6, t.body(t.HG_PID, [1] * 12, [2] * 12))], [0]),
    ]
    for items, zero in cases:
        for seed, res in ((1, 0), (2, 1), (3, 0xFFFFFFF0)):
            b = flow(items, seed * 97 + len(items))
            after = run_d(b, res)
            expect(b, after, zero)
            expect(b, run_d(b, res, load=True), zero)           # D the same with E built in
            expect(b, run_e(b, res), zero)
            ok += 1
    assert fg.STOCK_E[fg.SITE_E][-4:] == bytes.fromhex("0ef051fe") and fg.RET_E == fg.SITE_E + 10
    print(f"flow guard: {ok} cases PASS, hooks D and E (site {fg.SITE_D:#x} -> whole-flow fill {fg.FILL_FLOW:#x}, "
          f"{N} items of {SIZE:#x})")


if __name__ == "__main__":
    main()
