"""settings: m4/settings.s run in unicorn (Thumb) with the firmware's side stubbed.

fs_limits (over the limits function 0x2814ea2c): our IDs get their declared type, range and default (and, on the boot
after an install, the value carried over), other IDs go on to the stock code as if untouched. fs_keep (over the Globals
reset 0x280fa758): on an install's boot (state 0x100) it reads Globals file 1 first and keeps the values the rules allow.
fs_text (over the value-text function 0x280941c0): our strings and numbers, bounded by the caller's size; other IDs go on
to the DSP meter's dm_text or the stock code. Also the build's table and patches."""
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings as S  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR,
                               UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC)

BASE = 0x1001F000
STACK = 0x20008000
REC = 0x20001000                      # a loose record for fs_limits
OUT, VAL = 0x20002000, 0x20003000     # value text: out buffer, value struct
DM_TEXT = 0x20009000                  # a fake dm_text
BOOT_LR, RESET_LR = 0x2815139E | 1, 0x28150F14 | 1     # limits called from the boot's first loop / the reset loop
STATE = 0x282C574C
LIMITS_BODY, LIMITS_ERR, KEEP_REST, READ_FILE, TEXT_REST = 0x2814EA36, 0x2814F0F0, 0x280FA760, 0x280FA8E8, 0x280941C8
SAVED_REST = 0x281514AC                 # appGlobalParams after its store clear (fs_saved goes back here)
STORE = 0x284E80A0                      # the main store's state: dirty bytes at +5 and +10
DONE = 0x20000F00                     # a return address that stops the run (mapped, never executed)
FILTER = S.Setting(118, "ir_filter.enabled", ("IR/NAM", "Slot Filter"), ("Off", "On"), default=1)
NUMBER = S.Setting(119, "test.number", ("Test", "Number"), lo=0, hi=120, default=42)
S.IDS.setdefault(119, "test.number")


def rec(sid):
    return S.RECORDS + S.RECORD * sid


class Machine:
    def __init__(self, settings=(FILTER,), text_next=0):
        self.settings = tuple(settings)
        code, self.syms = S.build(self.settings, text_next)
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((BASE, 0x2000), (0x20000000, 0x10000), (0x2814E000, 0x2000), (0x280FA000, 0x1000),
                           (0x28094000, 0x1000), (0x284E8000, 0x2000), (0x282C5000, 0x1000), (0x28150000, 0x2000)):
            u.mem_map(base, size)
        u.mem_write(BASE, code)
        u.reg_write(UC_ARM_REG_C1_C0_2, u.reg_read(UC_ARM_REG_C1_C0_2) | 0xF << 20)   # the FPU on (the replayed vpush)
        u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.hits = []
        self.file = None              # {id: value} Globals file 1 holds, or None (read fails)
        for at in (LIMITS_BODY, LIMITS_ERR, KEEP_REST, TEXT_REST, DM_TEXT, SAVED_REST):
            u.hook_add(UC_HOOK_CODE, self._stop, begin=at, end=at + 1)
        u.hook_add(UC_HOOK_CODE, self._read_file, begin=READ_FILE, end=READ_FILE + 1)

    def _stop(self, u, addr, size, _):
        regs = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        self.hits.append((addr, regs, u.reg_read(UC_ARM_REG_SP), u.reg_read(UC_ARM_REG_LR), u.reg_read(UC_ARM_REG_CPSR)))
        u.emu_stop()

    def _read_file(self, u, addr, size, _):
        assert u.reg_read(UC_ARM_REG_R0) == 1, "globals_readFile(1)"
        assert u.reg_read(UC_ARM_REG_SP) % 8 == 0, "AAPCS: sp 8-byte aligned at the call"
        if self.file is None:
            u.reg_write(UC_ARM_REG_R0, 0xFFFFFFFE)
        else:
            for sid, v in self.file.items():
                u.mem_write(rec(sid) + 8, bytes([2]))
                u.mem_write(rec(sid) + 0xC, struct.pack("<I", v & 0xFFFFFFFF))
            u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def call(self, sym, args=(), lr=DONE | 1):
        u = self.u
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9):
            u.reg_write(r, 0x44440000 + r)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, lr)
        self.hits = []
        u.emu_start((BASE + self.syms[sym]) | 1, lr & ~1, count=20000)
        return u.reg_read(UC_ARM_REG_R0)

    def u32(self, va):
        return struct.unpack("<I", self.u.mem_read(va, 4))[0]

    def limits(self, sid, at=REC, lr=DONE | 1):
        self.u.mem_write(at, struct.pack("<II", 0, sid) + b"\xee" * 0x20)
        return self.call("fs_limits", (at,), lr)

    def record(self, at=REC):
        r = bytes(self.u.mem_read(at, 0x28))
        return [r[o] for o in (8, 0x10, 0x18, 0x20)], [struct.unpack_from("<i", r, o)[0] for o in (0xC, 0x14, 0x1C, 0x24)]

    def dirty(self):
        return bytes(self.u.mem_read(0x284E80A5, 1))[0], bytes(self.u.mem_read(0x284E80AA, 1))[0]

    def keep(self, state, file):
        self.u.mem_write(STATE, struct.pack("<I", state))
        self.file = file
        self.call("fs_keep", (), lr=DONE | 1)
        assert self.hits and self.hits[0][0] == KEEP_REST, "the stock deletion runs after fs_keep"
        sp = self.hits[0][2]
        assert sp == STACK - 16 - 0x88, "the replayed prologue's push {r4-r6, lr} and sub sp, #0x88"
        assert self.hits[0][1][0] == 0x14 and self.hits[0][1][2] == 0xA0

    def text(self, sid, value, size=32, fill=0xAA):
        self.u.mem_write(OUT, bytes([fill]) * 40)
        self.u.mem_write(VAL, struct.pack("<II", 2, value & 0xFFFFFFFF))
        r = self.call("fs_text", (sid, VAL, OUT, size))
        return r, bytes(self.u.mem_read(OUT, 40))


def cstr(b):
    return b.split(b"\0")[0].decode()


def test_limits_ours():
    m = Machine()
    assert m.limits(118) == 0 and not m.hits
    assert m.record() == ([2, 2, 2, 2], [1, 0, 1, 1])
    assert m.dirty() == (0, 0)


def test_limits_marker():
    m = Machine()
    assert m.limits(57) == 0
    v = S.marker([FILTER])
    assert m.record() == ([2, 2, 2, 2], [v, v, v, v])


def test_limits_other():
    m = Machine()
    m.limits(73)
    (at, regs, sp, lr, cpsr), = m.hits
    assert at == LIMITS_BODY and regs[0] == REC and regs[3] == 73 and sp == STACK and lr == DONE | 1
    assert cpsr >> 31 == ((73 - 0x17E) >> 31) & 1 and (cpsr >> 28) & 1 == 0      # flags as after cmp r3, #0x17e
    m.limits(0x17E)
    assert m.hits[0][0] == LIMITS_ERR


def test_keep_rescues():
    m = Machine()
    m.keep(0x100, {57: S.marker([FILTER]), 118: 0})
    assert m.limits(118, lr=BOOT_LR) == 0
    assert m.record() == ([2, 2, 2, 2], [0, 0, 1, 1])
    assert m.dirty() == (0, 0), 'the dirty bytes are set after the boot clears them (fs_saved), not here'


def boot_clear(m):
    """appGlobalParams' end: r3 = the store state, r2 = 0, the stores fs_saved replays (it is entered by a trampoline at
    0x281514a4); returns the dirty bytes after."""
    u = m.u
    u.mem_write(STORE, b"\x11" * 12)
    regs = {UC_ARM_REG_R0: 0x284E9628, UC_ARM_REG_R1: 0x12345, UC_ARM_REG_R2: 0, UC_ARM_REG_R3: STORE}
    for r, v in regs.items():
        u.reg_write(r, v)
    u.reg_write(UC_ARM_REG_SP, STACK)
    m.hits = []
    u.emu_start((BASE + m.syms["fs_saved"]) | 1, DONE, count=200)
    (at, r, sp, lr, _), = m.hits
    assert at == SAVED_REST and r == [0x284E9628, 0x12345, 0, STORE] and sp == STACK
    assert u.reg_read(UC_ARM_REG_R4) == 3, "the replayed movs r4, #3"
    st = bytes(u.mem_read(STORE, 12))
    assert st[:5] == bytes(5) and st[6:10] == bytes(4) and st[11] == 0, st.hex()     # the stock clear of +0..+11
    return st[5], st[10]


def test_carried_value_survives_the_boot_clear():
    m = Machine()
    m.keep(0x100, {57: S.marker([FILTER]), 118: 0})
    m.limits(118, lr=BOOT_LR)
    assert boot_clear(m) == (1, 1), "a carried value marks the store for saving after the boot's clear"
    m = Machine()
    m.limits(118, lr=BOOT_LR)
    assert boot_clear(m) == (0, 0), "nothing carried: the clear stays stock"


def test_keep_rules():
    for state, file in ((0x110, {57: S.marker([FILTER]), 118: 0}),           # not an install
                        (0x100, {57: 0x5E6 << 20 | 1 << 8, 118: 0}),           # wrong magic
                        (0x100, {57: S.marker([]), 118: 0}),                   # the old build lacked the filter
                        (0x100, {57: S.marker([FILTER]), 118: 5})):            # out of range
        m = Machine()
        m.keep(state, file)
        m.limits(118, lr=BOOT_LR)
        assert m.record()[1][0] == 1 and m.dirty() == (0, 0), (hex(state), file)
        assert boot_clear(m) == (0, 0), (hex(state), file)


def test_keep_read_fails():
    m = Machine()
    m.keep(0x100, None)
    m.limits(118, lr=BOOT_LR)
    assert m.record()[1][0] == 1 and m.dirty() == (0, 0)


def test_limits_capture_only_from_boot_sites():
    m = Machine()
    m.keep(0x100, {57: S.marker([FILTER]), 118: 0})
    m.limits(118, lr=RESET_LR)
    assert m.record()[1][0] == 1 and m.dirty() == (0, 0)
    m.limits(118, lr=0x28151704 + 4 | 1)          # the boot's last retry loop is a boot site too
    assert m.record()[1][0] == 0


def test_text_ours():
    m = Machine((FILTER, NUMBER))
    assert m.text(118, 0) == (0, m.text(118, 0)[1]) and cstr(m.text(118, 0)[1]) == "Off"
    assert cstr(m.text(118, 1)[1]) == "On"
    assert cstr(m.text(119, 42)[1]) == "42" and cstr(m.text(119, 0)[1]) == "0" and cstr(m.text(119, 120)[1]) == "120"
    assert not m.hits


def test_text_out_of_range():
    m = Machine((FILTER, NUMBER))
    assert cstr(m.text(118, 7)[1]) == "On"
    assert cstr(m.text(118, -1)[1]) == "Off"
    assert cstr(m.text(119, 5000)[1]) == "120"


def test_text_small_buffers():
    m = Machine()
    r, out = m.text(118, 0, size=1)
    assert r == 0 and out[0] == 0 and out[1] == 0xAA
    r, out = m.text(118, 0, size=0)
    assert r == 0 and out[0] == 0xAA
    r, out = m.text(118, 0, size=3)
    assert out[:4] == b"Of\0\xaa"


def test_text_chains_meter():
    m = Machine(text_next=DM_TEXT)
    m.text(74, 1)
    (at, regs, sp, lr, _), = m.hits
    assert at == DM_TEXT and regs == [74, VAL, OUT, 32] and sp == STACK and lr == DONE | 1
    m = Machine()
    m.text(73, 1)
    (at, regs, sp, lr, _), = m.hits
    assert at == TEXT_REST and regs == [73, VAL, OUT, 32] and sp == STACK - 28 - 8   # push.w {r4-r9, lr}; vpush {d8}


def test_new_page_patches():
    ids = [i for i in S.POOL if i not in (S.MARKER_ID,) + S.RESERVED_OWN_CODE]
    d = [S.Setting(ids[k], f"test.d{k}", ("Test", f"D{k}"), ("A", "B"), category="Preferences") for k in range(7)]
    for s in d:
        S.IDS.setdefault(s.id, s.key)
    prefs = [73, 65, 27, 103, 104, 128, 127, 136, 74, 122, 1, 2]       # every Preferences slot taken
    placement = S.Placement([], {"Preferences": d})
    pages = S.page_tables({"Preferences": prefs}, placement)
    assert pages == {"Preferences": prefs + [s.id for s in d] + [S.EMPTY] * 5}
    code, syms = S.build(d, 0, pages)
    off = syms["page:Preferences"]
    assert code[off:off + 48] == struct.pack("<24H", *pages["Preferences"])
    p = S.patches(BASE, syms, d, placement)
    for lit in S.PAGE_LITERALS["Preferences"]:
        assert p[lit] == struct.pack("<I", BASE + off)
    assert p[S.COUNTS + 4] == struct.pack("<I", 4)


def test_new_page_keeps_slot_settings():
    """A category that overflows: the settings put in its free slots are in the moved table too (the unit reads only that)."""
    ids = [i for i in S.POOL if i not in (S.MARKER_ID,) + S.RESERVED_OWN_CODE]
    d = [S.Setting(ids[k], f"test.d{k}", ("Test", f"D{k}"), ("A", "B"), category="Preferences") for k in range(7)]
    for s in d:
        S.IDS.setdefault(s.id, s.key)
    prefs = [73, 65, 27, 103, 104, 128, 127, 136] + [S.EMPTY] * 4
    pref = S.TABLES["Preferences"]
    placement = S.Placement([(d[k], pref + 16 + 2 * k) for k in range(4)], {"Preferences": d[4:]})
    pages = S.page_tables({"Preferences": prefs}, placement)
    assert pages["Preferences"] == prefs[:8] + [s.id for s in d] + [S.EMPTY] * 3    # 15 IDs: 3 pages


def test_build_layout():
    code, syms = S.build((FILTER,))
    placement = S.Placement([(FILTER, 0x280C3E9C)], {})
    p = S.patches(BASE, syms, (FILTER,), placement)
    assert set(p) == {0x2814EA2C, 0x280FA758, 0x280941C0, 0x281514A4, 0x28097C58 + 27 * 118, 0x28098ACC + 27 * 118,
                      0x280C3E9C}
    assert p[0x281514A4] == bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["fs_saved"]) | 1)
    assert p[0x2814EA2C] == bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["fs_limits"]) | 1)
    assert p[0x280FA758] == bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["fs_keep"]) | 1)
    assert p[0x280941C0] == bytes.fromhex("dff800f0") + struct.pack("<I", (BASE + syms["fs_text"]) | 1)
    assert p[0x28097C58 + 27 * 118] == b"IR/NAM\nSlot Filter".ljust(27, b"\0")
    assert p[0x280C3E9C] == struct.pack("<H", 118)
    assert S.patches(BASE, syms, (), S.Placement([], {})) == {}


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
print("settings module: OK")
