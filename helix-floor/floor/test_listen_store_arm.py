"""Key Listen Output routing from the settings store write (listen_store_arm.py, hooks W and B; nam-lite test builds
32K / 32L, here with the setting in a pack word), in test_save_guard's Thumb interpreter with stubs of every stock call.

W(ctx, id, value, flag): the stock write first, once, through the trampoline: its 10 stock bytes run in the
interpreter (r5 = id, r8 = ctx, sp 0x34 lower; the stub checks them and the caller's r2 / r3) and it resumes at
0x2814f452 (stubbed); its r0 comes back. Only for id 132 (the pack word) and a write >= 0: the settings get for vid
0xBD (no lock held); then, under the settings lock (taken once, released once): HD2_AppDSP1 by selector 1, its parameters
enumerated until the name index is STRID, the current value read, and {2, v} sent (v = the setting's value 0..3 + 1, 1
outside) only when it differs or can't be read. r4..r11 and sp come back; every call on an 8-byte-aligned stack."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import listen_store_arm as ls  # noqa: E402
import test_save_guard as t  # noqa: E402

# pinned here, not taken from the module
WRITE, RESUME = 0x2814F448, 0x2814F452
GET, LOCK, UNLOCK, MUTEX = 0x28150828, 0x281567E0, 0x281569F8, 0x284E8098
MODEL, COUNT, ENUM, PGET, PSET = 0x28116710, 0x2811672C, 0x28116734, 0x281167D0, 0x281167BC
WORD, VID = 132, 0xBD
STRID = 4258
MODEL_V, CTX, VAL, FLAG, WRET = 0x284D1230, 0x281B97CC, 0x20020040, 1, 0


INIT, INIT_RESUME = 0x28151320, 0x28151328


def run(id_=WORD, wret=WRET, get=(0, 2, 1), model=MODEL_V, params=None, cur=(0, 2, 1), enum_fail_at=None, strid=STRID,
        boot=False, entry="W"):
    code, o_w, o_s = ls.build(strid, boot)
    o_e = ls.offsets(strid, boot)[entry]
    c = t.Cpu()
    c.load(t.CAVE, code)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[0], c.r[1], c.r[2], c.r[3] = CTX, id_, VAL, FLAG
    c.r[13], c.r[14] = t.SP0, 0xDEADBEEF
    params = [(100 + k, 0x900 + k) for k in range(40)] + [(STRID, 0xABCD)] if params is None else params
    log = {"w": [], "get": [], "lock": [], "seq": [], "pset": [], "init": []}
    held = [0]

    def ret(cpu, r0):
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.r[0] = r0
        cpu.go(cpu.r[14])

    def resume(cpu):
        # the trampoline ran push.w {r4-fp, lr}; mov r5, r1; sub sp, #0x34; mov r8, r0
        assert not held[0]
        assert cpu.r[5] == id_ and cpu.r[1] == id_ and cpu.r[8] == CTX and cpu.r[0] == CTX
        assert cpu.r[2] == VAL and cpu.r[3] == FLAG
        sp = cpu.r[13]
        assert (sp + 0x34 + 36) % 8 == 0, "stock write entered on an unaligned stack"
        saved = [cpu.r32(sp + 0x34 + 4 * k) for k in range(9)]           # r4..r11, lr
        log["w"].append(id_)
        # epilogue: add sp, #0x34; pop {r4-fp, pc}
        for k, v in zip(range(4, 12), saved[:8]):
            cpu.r[k] = v
        cpu.r[13] = sp + 0x34 + 36
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x6B6B0000 + k
        cpu.r[0] = wret & 0xFFFFFFFF
        cpu.go(saved[8])

    def init_resume(cpu):
        # the trampoline ran push.w {r4-r8, sb, lr}; sub sp, #0xc; movs r4, #0
        assert not held[0] and entry == "B"
        assert cpu.r[4] == 0
        sp = cpu.r[13]
        assert (sp + 0xC + 28) % 8 == 0, "boot settings init entered on an unaligned stack"
        saved = [cpu.r32(sp + 0xC + 4 * k) for k in range(7)]            # r4..r8, sb, lr
        log["init"].append(1)
        for k, v in zip(range(4, 10), saved[:6]):
            cpu.r[k] = v
        cpu.r[13] = sp + 0xC + 28
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x5A5A0000 + k
        cpu.r[0] = wret & 0xFFFFFFFF
        cpu.go(saved[6])

    def get_(cpu):
        assert cpu.r[13] % 8 == 0 and not held[0], "settings get under the lock"
        log["get"].append(cpu.r[0])
        rc, ty, v = get
        if rc >= 0:
            cpu.w8(cpu.r[1], ty); cpu.w32(cpu.r[1] + 4, v)
        ret(cpu, rc & 0xFFFFFFFF)

    def lock(cpu):
        assert cpu.r[13] % 8 == 0 and cpu.r[0] == MUTEX and not held[0]
        held[0] = 1; log["lock"].append("L"); ret(cpu, 0)

    def unlock(cpu):
        assert cpu.r[13] % 8 == 0 and cpu.r[0] == MUTEX and held[0]
        held[0] = 0; log["lock"].append("U"); ret(cpu, 0)

    def model_(cpu):
        assert held[0] and cpu.r[13] % 8 == 0 and cpu.r[1] == 1
        log["seq"].append("model"); ret(cpu, model)

    def count_(cpu):
        assert held[0] and cpu.r[1] == model
        log["seq"].append("count"); ret(cpu, len(params))

    def enum_(cpu):
        assert held[0] and cpu.r[13] % 8 == 0 and cpu.r[1] == model
        i = cpu.r[3]
        log["seq"].append(("enum", i))
        if enum_fail_at is not None and i == enum_fail_at:
            return ret(cpu, 0xFFFFFFFE)
        assert 0 <= i < len(params)
        name, h = params[i]
        info = cpu.r[2]
        for k in range(32):
            cpu.w8(info + k, 0xC5)
        cpu.w32(info + 8, name); cpu.w32(info + 0x10, h)
        ret(cpu, 0)

    def pget(cpu):
        assert held[0] and cpu.r[13] % 8 == 0 and cpu.r[1] == model
        log["seq"].append(("pget", cpu.r[2]))
        rc, ty, v = cur
        if rc >= 0:
            cpu.w8(cpu.r[3], ty); cpu.w32(cpu.r[3] + 4, v)
        ret(cpu, rc & 0xFFFFFFFF)

    def pset(cpu):
        assert held[0] and cpu.r[13] % 8 == 0 and cpu.r[1] == model
        log["pset"].append((cpu.r[2], cpu.r8(cpu.r[3]), cpu.r32(cpu.r[3] + 4)))
        ret(cpu, 0)

    for va, fn in ((RESUME, resume), (INIT_RESUME, init_resume), (GET, get_), (LOCK, lock), (UNLOCK, unlock), (MODEL, model_), (COUNT, count_),
                   (ENUM, enum_), (PGET, pget), (PSET, pset)):
        c.stubs[va] = fn
    if entry == "B":
        c.r[0], c.r[1], c.r[2], c.r[3] = 0, 0x11, 0x22, 0x33      # the init takes no arguments
    c.run(t.CAVE + o_e, 0xDEADBEEF & ~1, limit=20000)
    assert [c.r[k] for k in range(4, 12)] == list(regs.values()), "r4..r11 not restored"
    assert c.r[13] == t.SP0 and c.r[0] == wret & 0xFFFFFFFF
    assert (log["w"], log["init"]) == (([id_], []) if entry == "W" else ([], [1]))
    assert not held[0], "the lock is still held"
    return c, log


def main():
    ok = 0
    for boot in (False, True):
        ok += w_cases(boot)
    ok += b_cases()
    ok += sites()
    print(f"Key Listen Output routing (hooks W and B): {ok} cases PASS (store write {WRITE:#x} first, its r0 "
          f"returned; only pack word {WORD} after a write >= 0 -> HD2_AppDSP1 keyListenOutput under the settings lock, only when "
          f"it differs; boot settings init {INIT:#x} first, then vid {VID:#x} sent once whatever the parameter holds; 1 for "
          f"values outside 0..3)")


def b_cases():
    ok = 0
    n = 41
    seq = ["model", "count"] + [("enum", i) for i in range(n)]
    for v in (1, 2, 3, 4):                                   # sent always, also when the parameter already holds it
        for c in (1, v, 4):
            _, log = run(boot=True, entry="B", get=(0, 2, v - 1), cur=(0, 2, c))
            assert log["get"] == [VID] and log["lock"] == ["L", "U"] and log["seq"] == seq, log["seq"]
            assert log["pset"] == [(0xABCD, 2, v)], log["pset"]
            ok += 1
    for wr in (0, 1, 0x7FFFFFFF):                            # the init's return value comes back
        _, log = run(boot=True, entry="B", wret=wr, get=(0, 2, 2))
        assert log["pset"] == [(0xABCD, 2, 3)]
        ok += 1
    for wr in (-1, -22, -0x80000000):                        # a failed init: nothing more
        _, log = run(boot=True, entry="B", wret=wr)
        assert log["get"] == [] and log["lock"] == [] and log["pset"] == []
        ok += 1
    for v in (4, 5, 0xFFFFFFFF, 0x80000000):                 # outside 0..3: Phones
        _, log = run(boot=True, entry="B", get=(0, 2, v))
        assert log["pset"] == [(0xABCD, 2, 1)]
        ok += 1
    _, log = run(boot=True, entry="B", get=(-3, 0, 0))       # failed get: no lock
    assert log["lock"] == [] and log["pset"] == []
    ok += 1
    _, log = run(boot=True, entry="B", model=0)              # no model yet: lock / unlock only
    assert log["lock"] == ["L", "U"] and log["seq"] == ["model"] and log["pset"] == []
    ok += 1
    _, log = run(boot=True, entry="B", params=[(100 + k, k) for k in range(30)])
    assert log["pset"] == [] and log["lock"] == ["L", "U"]
    ok += 1
    _, log = run(boot=True, entry="B", strid=ls.STRID_MAGIC)
    assert log["pset"] == [] and log["lock"] == ["L", "U"]
    ok += 1
    _, log = run(boot=True, entry="B", params=[])
    assert log["seq"] == ["model", "count"] and log["pset"] == []
    ok += 1
    _, log = run(boot=True, entry="B", enum_fail_at=3)
    assert log["seq"][-1] == ("enum", 3) and log["pset"] == [] and log["lock"] == ["L", "U"]
    ok += 1
    return ok


def w_cases(boot):
    def run_(**k):
        return run(boot=boot, **k)
    ok = 0
    n = 41
    # other settings: the stock write only
    for i in (0, 1, 58, 59, 120, 131, 133, 0x96, 0x9E, 0xBD, 0x17D, WORD + 256, 0x10000 + WORD):   # (58 / 59: other pack words)
        _, log = run_(id_=i)
        assert log["get"] == [] and log["lock"] == [] and log["pset"] == [], (i, log)
        ok += 1
    # the pack word: the stored value reaches the parameter
    for v in (1, 2, 3, 4):
        _, log = run_(get=(0, 2, v - 1), cur=(0, 2, 1 if v != 1 else 3))
        assert log["get"] == [VID] and log["lock"] == ["L", "U"]
        assert log["seq"] == ["model", "count"] + [("enum", i) for i in range(n)] + [("pget", 0xABCD)], log["seq"]
        assert log["pset"] == [(0xABCD, 2, v)], log["pset"]
        ok += 1
    # the stock write's return value comes back
    for wr in (0, 1, 0x7FFFFFFF):
        _, log = run_(wret=wr, get=(0, 2, 1))
        assert log["pset"] == [(0xABCD, 2, 2)]
        ok += 1
    # a failed stock write: nothing more
    for wr in (-1, -22, -0x80000000):
        _, log = run_(wret=wr)
        assert log["get"] == [] and log["lock"] == [] and log["pset"] == []
        ok += 1
    # the same value: nothing sent
    _, log = run_(get=(0, 2, 2), cur=(0, 2, 3))
    assert log["pset"] == [] and log["lock"] == ["L", "U"]
    ok += 1
    # outside 0..3: Phones
    for v in (4, 5, 0xFFFFFFFF, 0x80000000, 7):
        _, log = run_(get=(0, 2, v), cur=(0, 2, 3))
        assert log["pset"] == [(0xABCD, 2, 1)], (v, log["pset"])
        ok += 1
    # the current value can't be read: sent anyway
    _, log = run_(get=(0, 2, 3), cur=(-5, 0, 0))
    assert log["pset"] == [(0xABCD, 2, 4)]
    ok += 1
    # a failed settings get: no lock, nothing sent
    _, log = run_(get=(-3, 0, 0))
    assert log["lock"] == [] and log["seq"] == [] and log["pset"] == []
    ok += 1
    # no model: lock / unlock only
    _, log = run_(model=0)
    assert log["lock"] == ["L", "U"] and log["seq"] == ["model"] and log["pset"] == []
    ok += 1
    # the parameter isn't there, or the placeholder: nothing sent
    _, log = run_(params=[(100 + k, k) for k in range(30)])
    assert log["pset"] == [] and log["seq"][-1] == ("enum", 29) and log["lock"] == ["L", "U"]
    ok += 1
    _, log = run_(strid=ls.STRID_MAGIC)
    assert log["pset"] == [] and log["lock"] == ["L", "U"]
    ok += 1
    _, log = run_(params=[])
    assert log["seq"] == ["model", "count"] and log["pset"] == []
    ok += 1
    _, log = run_(enum_fail_at=3)
    assert log["seq"][-1] == ("enum", 3) and log["pset"] == [] and log["lock"] == ["L", "U"]
    ok += 1
    _, log = run_(get=(0, 2, 1), params=[(5, 1), (STRID, 0x77), (STRID, 0x88)])
    assert log["pset"] == [(0x77, 2, 2)]
    ok += 1
    return ok


def sites():
    ok = 0
    # site patch, its decoder, trampoline bytes and pinned constants
    code, o_w, o_s = ls.build(STRID)
    cave = t.CAVE + o_w
    patch = ls.site_patches(cave)
    assert list(patch) == [WRITE] and len(patch[WRITE]) == 10

    class Im:
        def rd(self, va, n):
            assert va == WRITE
            return patch[WRITE][:n]
    assert ls.cave_from_site(Im()) == cave
    assert ls.STOCK == {WRITE: bytes.fromhex("2de9f04f0d468db08046")}
    assert struct.unpack_from("<I", code, o_s)[0] == STRID
    assert (ls.WRITE, ls.RESUME, ls.GET, ls.LOCK, ls.UNLOCK, ls.MUTEX, ls.MODEL, ls.COUNT, ls.ENUM, ls.PGET, ls.PSET,
            ls.VID, ls.WORD) == (WRITE, RESUME, GET, LOCK, UNLOCK, MUTEX, MODEL, COUNT, ENUM, PGET, PSET, VID, WORD)
    ok += 1
    # hook B's site: ldr.w pc, [pc, #0] + the cave address; has_boot tells it from stock
    code, o_w, _ = ls.build(STRID, True)
    cb = t.CAVE + ls.offsets(STRID, True)["B"]
    pb = ls.site_patches(t.CAVE + o_w, cb)
    assert sorted(pb) == [WRITE, INIT] and pb[INIT] == bytes.fromhex("dff800f0") + struct.pack("<I", cb | 1)
    assert ls.STOCK_B == {INIT: bytes.fromhex("2de9f04383b00024")} and (ls.INIT, ls.INIT_RESUME) == (INIT, INIT_RESUME)

    class Im2:
        def __init__(self, b): self.b = b
        def rd(self, va, n):
            assert va == INIT
            return self.b[:n]
    assert ls.has_boot(Im2(pb[INIT])) and not ls.has_boot(Im2(ls.STOCK_B[INIT]))
    ok += 1
    return ok


if __name__ == "__main__":
    main()
