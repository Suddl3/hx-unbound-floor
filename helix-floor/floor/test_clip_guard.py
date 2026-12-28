"""Run the Key Listen clipboard guard (clip_guard_arm.py, hook F) in test_save_guard's Thumb interpreter: from each
patched site through the cave to a stub of HelixCore's unlock 0x2813e654, with a made-up 0x122-byte clipboard item at
core + 0x50ec. Checks: in a processing item (type 6) that is Hard Gate Mono (preset id 122) with >= 9 values, value 8
is zeroed before the unlock; nothing else in or around the clipboard changes; the unlock gets r0 = the handle (r4);
r0 = the writer's result afterwards, r5 too (as stock); r4, r6..r11 and sp restored; lr back to the site + 10."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_guard_arm as cg  # noqa: E402
import test_save_guard as t  # noqa: E402

SITES = (0x28139514, 0x281395AE)   # pinned here, not taken from the module
UNLOCK = 0x2813E654
CORE = 0x30000000
CLIP = CORE + 0x50EC
SIZE, V8 = 0x122, 0x36


def item(typ, body):
    b = bytes([typ]) + b"\x11\x22\x33\x44" + body
    return (b + bytes(range(256)) * 2)[:SIZE]


def run_f(site, clip, result):
    code, of = cg.build()
    c = t.Cpu()
    c.load(t.CAVE, code)
    for s, b in cg.site_patches(t.CAVE + of).items():
        c.load(s, b)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    regs[6] = CORE
    for k, v in regs.items():
        c.r[k] = v
    c.r[0] = result
    c.r[13], c.r[14] = t.SP0, 0xDEAD
    guard = bytes(range(16))
    c.load(CLIP - 16, guard); c.load(CLIP, clip); c.load(CLIP + SIZE, guard)
    seen = {}

    def unlock(cpu):
        seen["n"] = seen.get("n", 0) + 1
        seen.update(r0=cpu.r[0], img=t.snapshot(cpu, CLIP, SIZE))
        for k in (0, 1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.go(cpu.r[14])
    c.stubs[UNLOCK] = unlock
    c.run(site, site + 10, limit=500)
    assert seen["n"] == 1 and seen["r0"] == regs[4], seen
    assert c.r[0] == result and c.r[5] == result and c.r[13] == t.SP0
    assert [c.r[k] for k in (4, 6, 7, 8, 9, 10, 11)] == [regs[k] for k in (4, 6, 7, 8, 9, 10, 11)]
    assert t.snapshot(c, CLIP - 16, 16) == guard and t.snapshot(c, CLIP + SIZE, 16) == guard
    assert t.snapshot(c, CLIP, SIZE) == seen["img"]          # zeroed before the unlock, nothing after
    return seen["img"]


def main():
    assert tuple(sorted(cg.STOCK)) == SITES and cg.UNLOCK == UNLOCK and cg.CLIP == CLIP - CORE
    ok = 0
    on, on_f, off = item(6, t.gate(1)), item(6, t.gate(1, 3)), item(6, t.gate(0))
    cases = [
        (on, True), (on_f, True), (off, True),
        (item(6, t.body(t.HG_PID, [1] * 12, [2] * 12)), True),
        (item(6, t.body(t.HG_PID, [-50, -60, 0.01, 0.01, 0])), False),   # stock 5-value gate
        (item(6, t.body(t.HG_PID + 1, [1] * 9, [2] * 9)), False),
        (item(6, t.body(t.HG_PID | 0x100, [1] * 9, [2] * 9)), False),
    ] + [(item(x, t.gate(1)), False) for x in (0, 5, 7, 8)]
    for site in SITES:
        for clip, zero in cases:
            for res in (0, 1, 0xFFFFFFD4):
                after = run_f(site, clip, res)
                want = bytearray(clip)
                if zero:
                    want[5 + V8:5 + V8 + 4] = bytes(4)
                assert after == bytes(want), [hex(i) for i in range(SIZE) if after[i] != want[i]][:8]
                ok += 1
    print(f"clip guard: {ok} cases PASS (sites {', '.join(hex(s) for s in SITES)}, clipboard core + {CLIP - CORE:#x})")


if __name__ == "__main__":
    main()
