"""Unicorn (Cortex-M4) test of m4/bridge_port.bin (bridge_port.py, NAM_BRIDGE_PORT): bp_init with the firmware functions as
Python stubs at their Floor addresses. Checks the calls and their arguments, the server object, the service table copy,
the state word, and the ways it adds nothing: stock's init failed, too few task slots, a step failing. Stock's result
always comes back unchanged. The reply lock's wrapper alone (bp_r960 around a fake body) and its 12 patches.
(tests/test_bridge_port_firmware.py runs the stock code itself, with the Floor file.)
Needs unicorn. usage: python test_bridge_port.py"""
import os
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R10, UC_ARM_REG_R11)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bridge_port as bp  # noqa: E402

BASE = bp.BASE
OBJ, TABLE, BUF0, BUF6, STACK = BASE + 0x500, BASE + 0x400, BASE + 0x490, BASE + 0xa10, BASE + 0xc10
STUB = dict(EDIT_INIT=0x280e9080, SERVICES=0x280f7a5c, CTOR=0x2810b7f4, HEARTBEAT=0x2810bd10, OPTION=0x2810bca0,
            BIND=0x2810b8fc, LISTEN=0x2810b944, TASK_NEW=0x28156770, TASK_START=0x28156ac8, CALLER=0x20001000)
ADDR = {v: k for k, v in STUB.items()}
MGR = 0x29000000
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R10, UC_ARM_REG_R11)


def run(used_slots=0, results=None):
    """bp_init once. results: {stub name: r0 it returns}. Returns (r0, calls, machine)."""
    results = {**dict(EDIT_INIT=0, CTOR=0, BIND=0, LISTEN=0, TASK_NEW=0x20003000), **(results or {})}
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
        mu.mem_map(base, size)
    code = bp.load()[0]
    mu.mem_write(BASE, code + bytes(bp.REGION[1] - bp.REGION[0] - len(code)))
    mu.mem_write(OBJ, b"\xa5" * 0x50c)                     # junk: bp_init must zero it
    for a in STUB.values():
        mu.mem_write(a, b"\x70\x47")
    for i in range(bp.TASK_SLOTS):                         # the task table: used_slots used, spread out
        used = (i * 7) % bp.TASK_SLOTS < used_slots
        mu.mem_write(bp.TASKS + 0x30 * i + 0x14, struct.pack("<I", 0x10 | (1 if used else 0)))
    assert sum(struct.unpack("<I", mu.mem_read(bp.TASKS + 0x30 * i + 0x14, 4))[0] & 1
               for i in range(bp.TASK_SLOTS)) == used_slots
    mu.mem_write(bp.SERVICE_TABLE, b"".join(struct.pack("<5I", *e) for e in bp.SERVICES))
    calls = []

    def r(reg):
        return mu.reg_read(reg)

    def hook(uc, addr, size, _):
        name = ADDR.get(addr & ~1)
        if not name or name == "CALLER":
            return
        assert r(UC_ARM_REG_SP) % 8 == 0, f"stack is not 8-byte aligned at {name}"
        args = [r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        sp0 = struct.unpack("<I", mu.mem_read(r(UC_ARM_REG_SP), 4))[0]
        calls.append((name, args, sp0))
        ret = results.get(name, 0) if name != "SERVICES" else bp.SERVICE_TABLE
        mu.reg_write(UC_ARM_REG_R0, ret & 0xFFFFFFFF)
        for reg in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3):      # a callee may clobber r0-r3
            mu.reg_write(reg, 0xDEAD0000 | reg)
        mu.reg_write(UC_ARM_REG_PC, r(UC_ARM_REG_LR))

    mu.hook_add(UC_HOOK_CODE, hook)
    for i, reg in enumerate(SAVED):
        mu.reg_write(reg, 0x11110000 + i)
    mu.reg_write(UC_ARM_REG_R0, MGR)
    mu.reg_write(UC_ARM_REG_SP, 0x20080000)
    mu.reg_write(UC_ARM_REG_LR, STUB["CALLER"] | 1)
    mu.emu_start(BASE | 1, STUB["CALLER"], count=100000)
    for i, reg in enumerate(SAVED):
        assert r(reg) == 0x11110000 + i, f"bp_init did not keep {reg}"
    assert r(UC_ARM_REG_SP) == 0x20080000
    return r(UC_ARM_REG_R0), calls, mu


def u32(mu, a):
    return struct.unpack("<I", mu.mem_read(a, 4))[0]


def state(mu):
    return u32(mu, bp.STATE), u32(mu, bp.STATE + 4)


def test_up():
    rv, calls, mu = run(used_slots=33)
    assert rv == 0
    names = [c[0] for c in calls]
    assert names == ["EDIT_INIT", "SERVICES", "CTOR", "HEARTBEAT", "OPTION", "BIND", "LISTEN", "TASK_NEW", "TASK_START"]
    a = {c[0]: c for c in calls}
    assert a["EDIT_INIT"][1][0] == MGR
    assert a["CTOR"][1] == [OBJ + 8, MGR, OBJ + 0x1f4, 0x200] and a["CTOR"][2] == 0x100
    assert a["HEARTBEAT"][1][:3] == [OBJ + 8, 0xfa0, 0x3e8]
    assert a["OPTION"][1][:2] == [OBJ + 8, 1]
    assert a["BIND"][1][:3] == [OBJ + 8, 0xf1, 0]
    assert a["LISTEN"][1][0] == OBJ + 8
    assert a["TASK_NEW"][1] == [0x280e9e11, 0x19, STACK, 0x1800] and a["TASK_NEW"][2] == OBJ
    assert a["TASK_START"][1][0] == 0x20003000
    assert state(mu) == (1, 0) and u32(mu, bp.STATE + 8) == bp.TASK_SLOTS - 33
    obj = bytes(mu.mem_read(OBJ, 0x50c))
    want = bytearray(0x50c)
    struct.pack_into("<3I", want, 0x4f4, 0x280e9015, 0x280e8ff5, TABLE)
    struct.pack_into("<I", want, 0x1e8, bp.MASK)
    assert obj == bytes(want), "the server object is not stock's layout (zeros, callbacks, table, mask)"
    table = [struct.unpack("<5I", mu.mem_read(TABLE + 20 * i, 20)) for i in range(7)]
    want = [list(e) for e in bp.SERVICES]
    want[0][2], want[6][2] = BUF0, BUF6
    assert table == [tuple(e) for e in want]
    assert BUF0 + 8 <= bp.STATE and BUF6 + 0x200 <= STACK and STACK + 0x1800 <= bp.REGION[1]
    assert OBJ + 0x50c <= BUF6 and TABLE + 140 <= BUF0 and BASE + len(bp.load()[0]) <= TABLE
    print("up: calls, arguments, object, table, state 1")


def test_stock_failed():
    rv, calls, mu = run(results={"EDIT_INIT": -5})
    assert rv == 0xFFFFFFFB and [c[0] for c in calls] == ["EDIT_INIT"] and state(mu)[0] == 2
    print("stock's init failed: nothing added, its result returned")


def test_task_slots():
    rv, calls, mu = run(used_slots=bp.TASK_SLOTS - 1)
    assert rv == 0 and [c[0] for c in calls] == ["EDIT_INIT"] and state(mu)[0] == 3 and u32(mu, bp.STATE + 8) == 1
    rv, calls, mu = run(used_slots=bp.TASK_SLOTS)
    assert rv == 0 and [c[0] for c in calls] == ["EDIT_INIT"] and state(mu)[0] == 3
    rv, calls, mu = run(used_slots=bp.TASK_SLOTS - 2)
    assert rv == 0 and calls[-1][0] == "TASK_START" and state(mu)[0] == 1
    print("task slots: 1 or 0 free adds nothing; 2 free adds the port")


def test_steps_fail():
    for stub, code, last in (("CTOR", 0x81, "CTOR"), ("BIND", 0x82, "BIND"), ("LISTEN", 0x83, "LISTEN"),
                             ("TASK_NEW", 0x84, "TASK_NEW")):
        rv, calls, mu = run(results={stub: -1, "EDIT_INIT": 7})
        assert rv == 7 and calls[-1][0] == last and state(mu) == (code, 0xFFFFFFFF), (stub, state(mu))
    print("a failing step stops there, records it, and returns stock's result")


def test_call_site():
    """The 4-byte patch at the boot's call reaches the module (bl range) and decodes back."""
    raw = bp.bl(bp.SITE, BASE)
    assert bp.bl_target(bp.SITE, raw) == BASE
    assert bp.bl_target(bp.SITE, bytes.fromhex("d3f77dfb")) == 0x280e9080
    assert bp.bl(bp.SITE, 0x280e9080) == bytes.fromhex("d3f77dfb")
    print(f"call site: {bp.SITE:#x} bl {BASE:#x} = {raw.hex()}")


def wrapped(service, a, stack_arg):
    """bp_r960 (the reply lock's wrapper of the stock reply 0x280ed960) with a fake body at 0x280ed964 that returns
    r0 (the port) + r1 + its first stack argument and clobbers r4..r7, and the RTOS lock / unlock as stubs.
    Returns (r0, the stub calls, the lock's take count)."""
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
        mu.mem_map(base, size)
    code, syms = bp.load()
    mu.mem_write(BASE, code + bytes(bp.REGION[1] - bp.REGION[0] - len(code)))
    # adds r0, r1; ldr r1, [sp, #36] (the first stack argument, after the push.w of 9 words); adds r0, r1;
    # movs r4..r7, #0; pop.w {r4-r11, pc}
    mu.mem_write(0x280ed964, bytes.fromhex("4018" "0999" "4018" "0024" "0025" "0026" "0027" "bde8f08f"))
    stubs = {0x281567e0: "lock", 0x281569f8: "unlock", 0x281569a8: "current", STUB["CALLER"]: "CALLER"}
    for va in stubs:
        mu.mem_write(va, b"\x70\x47")
    calls = []

    def hook(uc, addr, size, _):
        name = stubs.get(addr & ~1)
        if not name or name == "CALLER":
            return
        assert mu.reg_read(UC_ARM_REG_SP) % 8 == 0, f"stack is not 8-byte aligned at {name}"
        calls.append((name, mu.reg_read(UC_ARM_REG_R0)))
        mu.reg_write(UC_ARM_REG_R0, 0)
        for reg in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3):
            mu.reg_write(reg, 0xDEAD0000 | reg)
        mu.reg_write(UC_ARM_REG_PC, mu.reg_read(UC_ARM_REG_LR))

    mu.hook_add(UC_HOOK_CODE, hook)
    port = 0x20010000
    mu.mem_write(port + 0x500, struct.pack("<H", service))
    for i, reg in enumerate(SAVED):
        mu.reg_write(reg, 0x11110000 + i)
    sp = 0x20080000 - 8
    mu.mem_write(sp, struct.pack("<2I", stack_arg, 0x5a5a5a5a))
    for reg, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), (port, a, 0, 0)):
        mu.reg_write(reg, v)
    mu.reg_write(UC_ARM_REG_SP, sp)
    mu.reg_write(UC_ARM_REG_LR, STUB["CALLER"] | 1)
    mu.emu_start((BASE + syms["bp_r960"]) | 1, STUB["CALLER"], count=10000)
    for i, reg in enumerate(SAVED):
        assert mu.reg_read(reg) == 0x11110000 + i, f"the wrapper did not keep {reg}"
    assert mu.reg_read(UC_ARM_REG_SP) == sp
    return mu.reg_read(UC_ARM_REG_R0), calls, u32(mu, bp.STATE + 12)


def test_reply_wrapper():
    """Service 6: the lock around the stock function, which gets its registers and stack argument and whose result
    comes back; other services: straight through. Callee-saved registers and the stack survive either way."""
    lock = BASE + 0x4b0
    rv, calls, taken = wrapped(6, 0x100, 0x3)
    assert rv == 0x20010000 + 0x100 + 3, hex(rv)
    assert calls == [("lock", lock), ("unlock", lock)] and taken == 1
    rv, calls, taken = wrapped(2, 0x100, 0x3)
    assert rv == 0x20010000 + 0x100 + 3 and calls == [] and taken == 0
    print("reply wrapper: service 6 under the lock (arguments, stack argument, result kept), others straight through")


def test_reply_lock_sites():
    """The reply lock's patches: b.w / bl / a vtable word that decode back to the module's entries."""
    syms = bp.load()[1]
    ps = bp.patches(syms)
    assert len(ps) == 12 and len({va for va, _, _ in ps}) == 12
    for va, target, raw in ps:
        assert len(raw) == 4
        if va == bp.VT_FLUSH:
            assert struct.unpack("<I", raw)[0] == target | 1
        elif va in bp.UNLOCK_SITES:
            assert bp.bl_target(va, raw) == target
        else:
            hi, lo = struct.unpack("<HH", raw)
            assert lo & 0xD000 == 0x9000 and bp.bl_target(va, struct.pack("<HH", hi, lo | 0x4000)) == target
    print(f"reply lock: {len(ps)} sites decode to the module")


if __name__ == "__main__":
    test_up()
    test_stock_failed()
    test_task_slots()
    test_steps_fail()
    test_call_site()
    test_reply_wrapper()
    test_reply_lock_sites()
    print("OK bridge_port")
