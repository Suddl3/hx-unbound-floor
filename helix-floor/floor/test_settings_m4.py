"""settings: m4/settings.s run in unicorn (Thumb) with the firmware's side stubbed.

fs_limits (over the limits function 0x2814ea2c): IDs 57..60 (the markers and the pack words) get an int record with their
default (and, on the boot after an install, the word carried over), other IDs go on to the stock code as if untouched.
fs_keep (over the Globals reset 0x280fa758): on an install's boot (state 0x100) it reads Globals file 1 first and carries
the pack words over, with the values older builds stored as plain IDs where the rules allow. The vid hooks (GET_VALUE,
limits_get, setting_class, long label, step, reset) and fs_text (over the value-text function 0x280941c0) serve a vid
from its field of a pack word; other IDs go to the stock code (fs_text: or the function in fs_next) with the covered
instructions replayed. Also the build's patches."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ir_filter  # noqa: E402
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
DM_TEXT = 0x20009000                  # a stand-in for the function in fs_next
BOOT_LR, RESET_LR = 0x2815139E | 1, 0x28150F14 | 1     # limits called from the boot's first loop / the reset loop
STATE = 0x282C574C
LIMITS_BODY, LIMITS_ERR, KEEP_REST, READ_FILE, TEXT_REST = 0x2814EA36, 0x2814F0F0, 0x280FA760, 0x280FA8E8, 0x280941C8
SAVED_REST = 0x281514AC                 # appGlobalParams after its store clear (fs_saved goes back here)
STORE = 0x284E80A0                      # the main store's state: dirty bytes at +5 and +10
DONE = 0x20000F00                     # a return address that stops the run (mapped, never executed)
# where the vid hooks go back into the stock code
GV_LO, GV_REST, GV_LIT = 0x2815083C, 0x28150830, 0x281508F8
LG_LO, LG_REST, CLS_LO, CLS_REST = 0x28150C36, 0x28150BF0, 0x28150BCC, 0x28150BB4
LAB_REST, STEP_REST, RESET_REST = 0x28094028, 0x28150CB8, 0x28150938
# the stock functions they call
CTX, SET_STEP, SETTER, MEMCPY, CTX_VALUE = 0x28125F98, 0x28122A48, 0x28150914, 0x281564A4, 0x2000A000

FILTER = ir_filter.SETTINGS[0]                                  # On / Off, default On: ID 61 before the packs
NUMBER = S.Setting("ir_filter.number", ("Test", "Number"), lo=0, hi=120, default=42)
RANGE = S.Setting("ir_filter.range", ("Test", "Range"), lo=10, hi=30, default=20)       # min not 0, in word 59
E_FILTER = S.Entry(FILTER, S.registry(FILTER.key), True)
E_NUMBER = S.Entry(NUMBER, S.Place(NUMBER.key, "ir_filter", 58, 8, 7, 0xD1, 1), True)
E_RANGE = S.Entry(RANGE, S.Place(RANGE.key, "ir_filter", 59, 0, 5, 0xD2, 2), True)
F, N, R = E_FILTER.place.vid, E_NUMBER.place.vid, E_RANGE.place.vid
PACK = S.PACK_WORD
OFF = PACK | 1 << 3                                             # word 58 with the filter Off
M57 = S.MAGIC << 20
OLD57 = M57 | 1 << S.POOL.index(61)                             # an older build's marker: it declared ID 61
GROUPS = 1 << S.GROUPS.index("ir_filter")


def rec(sid):
    return S.RECORDS + S.RECORD * sid


class Machine:
    def __init__(self, entries=(E_FILTER,), text_next=0):
        code, self.syms = S.build(entries, text_next)
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((BASE, 0x2000), (0x20000000, 0x10000), (0x2814E000, 0x2000), (0x280FA000, 0x1000),
                           (0x28094000, 0x1000), (0x284E8000, 0x2000), (0x282C5000, 0x1000), (0x28150000, 0x2000),
                           (0x28122000, 0x1000), (0x28125000, 0x1000), (0x28156000, 0x1000)):
            u.mem_map(base, size)
        u.mem_write(BASE, code)
        u.mem_write(GV_LIT, struct.pack("<I", 0x12345678))
        u.reg_write(UC_ARM_REG_C1_C0_2, u.reg_read(UC_ARM_REG_C1_C0_2) | 0xF << 20)   # the FPU on (the replayed vpush)
        u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.hits, self.sets, self.steps = [], [], []
        self.file = None              # {id: value} Globals file 1 holds, or None (read fails)
        for at in (LIMITS_BODY, LIMITS_ERR, KEEP_REST, TEXT_REST, DM_TEXT, SAVED_REST, GV_LO, GV_REST, LG_LO, LG_REST,
                   CLS_LO, CLS_REST, LAB_REST, STEP_REST, RESET_REST):
            u.hook_add(UC_HOOK_CODE, self._stop, begin=at, end=at + 1)
        for at, fn in ((READ_FILE, self._read_file), (CTX, self._ctx), (SET_STEP, self._set_step),
                       (SETTER, self._setter), (MEMCPY, self._memcpy)):
            u.hook_add(UC_HOOK_CODE, fn, begin=at, end=at + 1)

    def _stop(self, u, addr, size, _):
        regs = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        self.hits.append((addr, regs, u.reg_read(UC_ARM_REG_SP), u.reg_read(UC_ARM_REG_LR), u.reg_read(UC_ARM_REG_CPSR)))
        u.emu_stop()

    def _ret(self, u, r0):
        assert u.reg_read(UC_ARM_REG_SP) % 8 == 0, "AAPCS: sp 8-byte aligned at the call"
        u.reg_write(UC_ARM_REG_R0, r0 & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _read_file(self, u, addr, size, _):
        assert u.reg_read(UC_ARM_REG_R0) == 1, "globals_readFile(1)"
        if self.file is None:
            return self._ret(u, -2)
        for sid, v in self.file.items():
            u.mem_write(rec(sid) + 8, bytes([2]))
            u.mem_write(rec(sid) + 0xC, struct.pack("<I", v & 0xFFFFFFFF))
        self._ret(u, 0)

    def _ctx(self, u, addr, size, _):
        self._ret(u, CTX_VALUE)

    def _set_step(self, u, addr, size, _):
        """The stock step on a record (4 a detent): {2, value + delta / 4, clamped} into the caller's out."""
        ctx, record, now, delta = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        out, cls, flag = struct.unpack("<3I", u.mem_read(u.reg_read(UC_ARM_REG_SP), 12))
        words = struct.unpack("<10I", u.mem_read(record, 0x28))
        value = self.u32(now + 4)
        delta -= (1 << 32) if delta & 0x80000000 else 0
        self.steps.append((ctx, words[1:], value, delta, cls, flag))
        u.mem_write(out, struct.pack("<II", 2, max(words[5], min(words[7], value + delta // 4))))
        self._ret(u, 0)

    def _setter(self, u, addr, size, _):
        ctx, sid, at, source = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        kind, value = struct.unpack("<II", u.mem_read(at, 8))
        self.sets.append((ctx, sid, kind & 0xFF, value, source))
        u.mem_write(rec(sid) + 0xC, struct.pack("<I", value))
        self._ret(u, 0)

    def _memcpy(self, u, addr, size, _):
        out, src, n = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        u.mem_write(out, bytes(u.mem_read(src, n)))
        self._ret(u, out)

    def call(self, sym, args=(), lr=DONE | 1):
        u = self.u
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v & 0xFFFFFFFF)
        for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9):
            u.reg_write(r, 0x44440000 + r)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, lr)
        self.hits, self.sets, self.steps = [], [], []
        u.emu_start((BASE + self.syms[sym]) | 1, lr & ~1, count=20000)
        return u.reg_read(UC_ARM_REG_R0)

    def u32(self, va):
        return struct.unpack("<I", self.u.mem_read(va, 4))[0]

    def word(self, sid, value=None):
        if value is not None:
            self.u.mem_write(rec(sid) + 0xC, struct.pack("<I", value))
        return self.u32(rec(sid) + 0xC)

    def get(self, vid):
        """The vid through the GET_VALUE hook."""
        self.u.mem_write(OUT, b"\xee" * 8)
        assert self.call("fs_gv", (vid, OUT)) == 0 and not self.hits
        assert self.u.mem_read(OUT, 1)[0] == 2
        return self.u32(OUT + 4)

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
        self.u.mem_write(S.RECORDS, bytes(S.RECORD * 137))     # the stock deletion: the store starts empty

    def booted(self, sid, lr=BOOT_LR):
        """The value the boot's limits call gives ID sid."""
        assert self.limits(sid, lr=lr) == 0 and not self.hits
        return self.record()[1][0]

    def text(self, sid, value, size=32, fill=0xAA):
        self.u.mem_write(OUT, bytes([fill]) * 40)
        self.u.mem_write(VAL, struct.pack("<II", 2, value & 0xFFFFFFFF))
        r = self.call("fs_text", (sid, VAL, OUT, size))
        return r, bytes(self.u.mem_read(OUT, 40))


def cstr(b):
    return b.split(b"\0")[0].decode()


def test_limits_ours():
    m = Machine()
    for sid, default in ((57, M57), (58, PACK), (59, PACK), (60, S.MAGIC2 << 19 | GROUPS)):
        assert m.limits(sid) == 0 and not m.hits
        assert m.record() == ([2, 2, 2, 2], [default, 0, 0x7FFFFFFF, default]), sid
        assert m.dirty() == (0, 0)


def test_limits_other():
    m = Machine()
    for sid in (73, 56, 61, F):                         # (61: the filter's old ID is stock's again; F: a vid)
        m.limits(sid)
        (at, regs, sp, lr, cpsr), = m.hits
        assert at == LIMITS_BODY and regs[0] == REC and regs[3] == sid and sp == STACK and lr == DONE | 1
        assert cpsr >> 31 == ((sid - 0x17E) >> 31) & 1 and (cpsr >> 28) & 1 == 0      # flags as after cmp r3, #0x17e
    m.limits(0x17E)
    assert m.hits[0][0] == LIMITS_ERR


def test_vid_record():
    """limits_get on a vid: the record a plain int setting has, with the declared range and default."""
    m = Machine((E_FILTER, E_NUMBER, E_RANGE))
    for vid, want in ((F, (1, 0, 1, 1)), (N, (42, 0, 120, 42)), (R, (20, 10, 30, 20))):
        m.u.mem_write(REC, b"\xee" * 0x28)
        assert m.call("fs_lg", (vid, REC)) == 0 and not m.hits
        value, lo, hi, default = want
        assert struct.unpack("<10I", m.u.mem_read(REC, 0x28)) == (0, vid, 2, value, 2, lo, 2, hi, 2, default)
        m.u.mem_write(OUT, b"\xee")
        assert m.call("fs_cls", (vid, OUT)) == 0 and not m.hits and m.u.mem_read(OUT, 1)[0] == 0


def test_get_value_reads_the_field():
    m = Machine((E_FILTER, E_NUMBER, E_RANGE))
    for word in (0, PACK):                              # no magic (an empty store) and all defaults
        m.word(58, word)
        m.word(59, word)
        assert [m.get(v) for v in (F, N, R)] == [1, 42, 20], hex(word)
    m.word(58, PACK | 1 << 3 | (100 ^ 42) << 8)
    m.word(59, PACK | (25 - 10) ^ (20 - 10))
    assert [m.get(v) for v in (F, N, R)] == [0, 100, 25], "(value - min) ^ (default - min)"
    m.word(58, 0x12345678)                              # a word without the magic
    assert m.get(F) == 1 and m.get(N) == 42
    m.word(58, PACK | (121 ^ 42) << 8)                  # past max
    m.word(59, PACK | 31 ^ 10)
    assert m.get(N) == 42 and m.get(R) == 20


def test_step_and_reset():
    """The knob's step and reset on a vid: only its field of the pack word, through the stock setter on the word's ID."""
    m = Machine((E_FILTER, E_NUMBER, E_RANGE))
    m.word(58, OFF)
    assert m.call("fs_step", (N, 8, 1)) == 1 and not m.hits
    assert m.steps == [(CTX_VALUE, (N, 2, 42, 2, 0, 2, 120, 2, 42), 42, 8, 0, 1)]
    assert m.sets == [(CTX_VALUE, 58, 2, OFF | (44 ^ 42) << 8, 1)] and m.get(N) == 44 and m.get(F) == 0
    assert m.call("fs_step", (F, -4, 1)) == 0 and m.sets == [], "at the bottom: no write"
    m.word(59, 0x12345678)
    assert m.call("fs_step", (R, 4, 1)) == 1 and m.sets == [(CTX_VALUE, 59, 2, PACK | (11 ^ 10), 1)], "a bad word starts again"
    m.call("fs_reset", (0x20000123, N, 5))
    assert m.sets == [(0x20000123, 58, 2, OFF, 5)] and m.get(N) == 42 and m.get(F) == 0 and not m.hits


def test_label():
    m = Machine()
    m.u.mem_write(OUT, bytes(32))
    assert m.call("fs_lab", (F, OUT, 27)) == 0 and not m.hits
    assert cstr(bytes(m.u.mem_read(OUT, 32))) == "IR/NAM\nSlot Filter"


def test_vid_hooks_pass_other_ids_on():
    """Another ID goes back into each stock function with the covered instructions replayed."""
    m = Machine()

    def hit(sym, args, at):
        m.call(sym, args)
        (got, regs, sp, lr, _), = m.hits
        assert got == at and lr == DONE | 1 and not m.sets, (sym, hex(got))
        return regs, sp

    regs, sp = hit("fs_gv", (73, OUT), GV_LO)
    assert regs[:2] == [73, OUT] and sp == STACK
    regs, sp = hit("fs_gv", (0x17E, OUT), GV_REST)
    assert regs[:2] == [0x17E, 0x12345678] and sp == STACK
    for sid, at in ((73, LG_LO), (0xFA, LG_REST)):
        regs, sp = hit("fs_lg", (sid, OUT), at)
        assert regs[:2] == [sid, OUT] and sp == STACK - 8 and m.u.reg_read(UC_ARM_REG_R4) == OUT
    regs, sp = hit("fs_cls", (73, OUT), CLS_LO)
    assert regs[:2] == [73, OUT] and sp == STACK
    regs, sp = hit("fs_cls", (0x100, OUT), CLS_REST)
    assert regs[:2] == [0x100 - 0xFA, OUT] and sp == STACK
    regs, sp = hit("fs_lab", (0xC0, OUT, 27), LAB_REST)
    assert regs == [0xC0, OUT, 27, 2] and sp == STACK - 16 and m.u.reg_read(UC_ARM_REG_R5) == OUT
    regs, sp = hit("fs_step", (73, 4, 1), STEP_REST)
    assert regs[:3] == [73, 4, 1] and sp == STACK - 24 - 0x58 and m.u.reg_read(UC_ARM_REG_R6) == 4
    regs, sp = hit("fs_reset", (0x20000123, 73, 5), RESET_REST)
    assert regs == [0x20000123, 73, 5, 5] and sp == STACK - 16


def test_keep_rescues():
    m = Machine()
    m.keep(0x100, {57: OLD57, 61: 0})
    assert m.booted(58) == OFF, "the old plain value, in the filter's field"
    assert m.booted(57) == M57 and m.booted(59) == PACK and m.booted(60) == S.MAGIC2 << 19 | GROUPS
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
    m.keep(0x100, {57: OLD57, 61: 0})
    m.booted(58)
    assert boot_clear(m) == (1, 1), "a carried word marks the store for saving after the boot's clear"
    m = Machine()
    m.booted(58)
    assert boot_clear(m) == (0, 0), "nothing carried: the clear stays stock"


def test_keep_rules():
    for state, file, want, saved in (
            (0x110, {57: OLD57, 61: 0}, PACK, False),                               # not an install
            (0x100, {57: 0x5E6 << 20 | 1 << 4, 61: 0}, PACK, True),                  # wrong magic
            (0x100, {57: M57, 61: 0}, PACK, True),                                   # the old build lacked the filter
            (0x100, {57: OLD57, 61: 5}, PACK, True),                                 # out of range
            (0x100, {57: OLD57, 61: 0, 58: 0x12345678}, OFF, True),                  # a bad word: as none
            (0x100, {58: OFF | 1 << 26}, OFF | 1 << 26, True),                       # a word is carried as it is
            (0x100, {58: PACK, 57: OLD57, 61: 0}, PACK, True),                       # a word with the magic: never copied into
            (0x100, {58: PACK, 60: S.MAGIC2 << 19 | GROUPS, 57: OLD57, 61: 0}, PACK, True),     # ... with marker 2 or not
            (0x100, {58: 7, 60: S.MAGIC2 << 19 | GROUPS, 57: OLD57, 61: 0}, OFF, True)):        # its word bad: copied
        m = Machine()
        m.keep(state, file)
        assert m.booted(58) == want, (hex(state), file)
        assert boot_clear(m) == ((1, 1) if saved else (0, 0)), (hex(state), file)


def test_keep_groups():
    """Marker 2 keeps the old file's groups and adds the build's own."""
    m = Machine()
    m.keep(0x100, {60: S.MAGIC2 << 19 | 1})
    assert m.booted(60) == S.MAGIC2 << 19 | GROUPS | 1
    m = Machine()
    m.keep(0x100, {60: 0x5E6 << 19 | 1})
    assert m.booted(60) == S.MAGIC2 << 19 | GROUPS


def test_keep_read_fails():
    m = Machine()
    m.keep(0x100, None)
    assert m.booted(58) == PACK and boot_clear(m) == (0, 0)


def test_limits_capture_only_from_boot_sites():
    m = Machine()
    m.keep(0x100, {57: OLD57, 61: 0})
    assert m.booted(58, lr=RESET_LR) == PACK and boot_clear(m) == (0, 0)
    assert m.booted(58, lr=0x28151704 + 4 | 1) == OFF          # the boot's last retry loop is a boot site too


def test_text_ours():
    m = Machine((E_FILTER, E_NUMBER, E_RANGE))
    assert m.text(F, 0) == (0, m.text(F, 0)[1]) and cstr(m.text(F, 0)[1]) == "Off"
    assert cstr(m.text(F, 1)[1]) == "On"
    assert cstr(m.text(N, 42)[1]) == "42" and cstr(m.text(N, 0)[1]) == "0" and cstr(m.text(N, 120)[1]) == "120"
    assert cstr(m.text(R, 17)[1]) == "17"
    assert not m.hits


def test_text_out_of_range():
    m = Machine((E_FILTER, E_NUMBER, E_RANGE))
    assert cstr(m.text(F, 7)[1]) == "On"
    assert cstr(m.text(F, -1)[1]) == "Off"
    assert cstr(m.text(N, 5000)[1]) == "120"
    assert cstr(m.text(R, 3)[1]) == "10"


def test_text_small_buffers():
    m = Machine()
    r, out = m.text(F, 0, size=1)
    assert r == 0 and out[0] == 0 and out[1] == 0xAA
    r, out = m.text(F, 0, size=0)
    assert r == 0 and out[0] == 0xAA
    r, out = m.text(F, 0, size=3)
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


def test_build_layout():
    pref = S.Setting("ir_filter.pref", ("A", "B"), ("Off", "On"), category="Preferences")
    e_pref = S.Entry(pref, S.Place(pref.key, "ir_filter", 58, 20, 1, 0xD3, ("Preferences", 0x280C3E9C)), True)
    entries = (E_FILTER, e_pref)
    ub = [("Unbound: IR/NAM Filter", [F] + [S.EMPTY] * 5)]
    code, syms = S.build(entries, 0, ub, BASE)
    placement = S.Placement([(e_pref, 0x280C3E9C)])
    p = S.patches(BASE, syms, entries, placement)
    hooks = {0x2814EA2C: "fs_limits", 0x280FA758: "fs_keep", 0x280941C0: "fs_text", 0x281514A4: "fs_saved",
             0x28150828: "fs_gv", 0x28150BE8: "fs_lg", 0x28150BAC: "fs_cls", 0x28094020: "fs_lab",
             0x28150CB0: "fs_step", 0x28150930: "fs_reset"}
    assert set(p) == (set(hooks) | {0x280C3E9C} | set(S.TAB_HOOKS) | set(S.TAB_CODE) | set(S.TAB_LITERALS)
                      | {S.GRID_X, S.GRID_ICON_Y, S.GRID_LABEL_Y}), "no label patches: the vids' labels are a hook's"
    for va, sym in {**hooks, **S.TAB_HOOKS}.items():
        assert p[va] == bytes.fromhex("5ff800f0") + struct.pack("<I", (BASE + syms[sym]) | 1), sym
    assert p[0x280C3E9C] == struct.pack("<H", 0xD3)
    assert S.patches(BASE, syms, (), S.Placement([])) == {}
    try:
        S.patches(BASE, S.build(entries)[1], entries, placement)
        raise RuntimeError("settings without an Unbound page: the repaint of a pack word would be missing")
    except AssertionError:
        pass


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
print("settings module: OK")
