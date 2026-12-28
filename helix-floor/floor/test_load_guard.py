"""Run the Key Listen load guard (load_guard_arm.py) in test_save_guard's Thumb interpreter: from the patched
site through the cave to a stub of the body unpacker 0x28100064, which fills a made-up body. Checks: only Hard
Gate Mono (preset id 122) with >= 9 values has value 8 zeroed, nothing else in memory changes, the stock call
state (r0..r3, lr, sp) reaches the unpacker, r0 comes back, callee-saved registers and sp are restored."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import load_guard_arm as lg  # noqa: E402
import test_save_guard as t  # noqa: E402

BODY = 0x2819A005            # item + 5 (items are 0x122 B, so bodies are not word aligned)
UNPACK = 0x28100064         # the block-body unpacker: pinned here, not taken from the module


def run_c(filled, result=0, mark=False):
    code, oc = lg.build(mark)
    c = t.Cpu()
    c.load(t.CAVE, code)
    for site, b in lg.site_patches(t.CAVE + oc).items():
        c.load(site, b)
    regs = {k: 0x3000 + 0x17 * k for k in range(4, 12)}
    regs[10] = BODY
    for k, v in regs.items():
        c.r[k] = v
    c.r[3], c.r[13], c.r[14] = BODY, t.SP0, 0xDEAD          # the stock `mov r3, sl` ran before the site
    c.load(BODY, bytes(len(filled)))                        # what the unpacker starts from
    seen = {}

    def unpack(cpu):
        seen.update(r=[cpu.r[k] for k in range(4)], sp=cpu.r[13], lr=cpu.r[14])
        cpu.load(cpu.r[3], filled)
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x6B6B0000 + k
        cpu.r[0] = result
        cpu.go(cpu.r[14])
    c.stubs[UNPACK] = unpack
    c.run(lg.SITE_C, lg.RET_C)
    assert seen["r"] == [regs[6], regs[7], regs[5], BODY], seen
    assert seen["sp"] == t.SP0 - 8 and seen["lr"] & 1
    assert c.r[0] == result and c.r[13] == t.SP0
    assert [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    return t.snapshot(c, BODY, len(filled))


KEY_AT = 0x26                # Key (value index 5): type byte at body + 0x0d + 5 * 5; pinned here


def expect_marked(before, after, zero):
    """Marker build: Key = int 1 (type 2, then 1, 0, 0, 0); Listen zeroed if `zero`; nothing else changes."""
    want = bytearray(before)
    want[KEY_AT:KEY_AT + 5] = bytes([2, 1, 0, 0, 0])
    if zero:
        want[0x36:0x3A] = bytes(4)
    assert after == bytes(want), (before.hex(), after.hex())


def main():
    ok = 0
    v8 = 0x36
    for b, zero in [(t.gate(1), True), (t.gate(1, 3), True), (t.body(t.HG_PID, [0] * 8 + [1.0]), True),
                    (t.body(t.HG_PID, [1] * 12, [2] * 12), True),
                    (t.gate(0), False), (t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0]), False),
                    (t.body(t.HG_PID + 1, [0] * 9 + [1]), False), (t.body(t.HG_PID | 0x100, [1] * 9, [2] * 9), False),
                    (t.body(t.HG_PID << 8, [1] * 9, [2] * 9), False)]:
        for res in (0, 1, 0xFFFFFFFF):
            after = run_c(b, res)
            if zero:
                t.expect_zeroed(b, after, v8)
            else:
                assert after == b
            ok += 1
    # marker (test build 17): Hard Gate Mono with >= 6 values gets Key = DI; >= 9 values also Listen Off
    for b, key, zero in [(t.gate(1), True, True), (t.gate(0), True, False), (t.gate(1, 3), True, True),
                         (t.body(t.HG_PID, [0] * 8 + [1.0]), True, True),
                         (t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0, 0], [3, 3, 3, 3, 3, 2]), True, False),
                         (t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0]), False, False),
                         (t.body(t.HG_PID + 1, [0] * 9 + [1]), False, False),
                         (t.body(t.HG_PID | 0x100, [1] * 9, [2] * 9), False, False),
                         (t.body(t.HG_PID << 8, [1] * 9, [2] * 9), False, False)]:
        for res in (0, 1, 0xFFFFFFFF):
            after = run_c(b, res, mark=True)
            if key:
                expect_marked(b, after, zero)
            else:
                assert after == b
            ok += 1
    print(f"load guard: {ok} cases PASS (site {lg.SITE_C:#x} -> body unpack {lg.UNPACK_BODY:#x})")


if __name__ == "__main__":
    main()
