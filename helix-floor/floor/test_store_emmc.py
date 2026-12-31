"""Unicorn (Cortex-M4) tests of the FN6c store core (m4/nam_store_emmc.bin, with m4/nam_store_cmd.bin in front of it):
the module's bytes run over the release image's real rJFS, sdStream, CRC, memcpy and memset code (Entry 0 segments of
the release image this tree builds from the stock .hxf: fn_release_image), with only the card (emmc_read_blocks /
emmc_write_blocks: a fake card), the pool sector, the loggers, the mutexes, micros and the reply writers as Python
stubs. Any store to the eMMC controller's registers (0x40004000..) fails a test. The repair block (0x28111e80,
entries 0x28111e74 / 0x28111fc0) is counted.

This file also holds the harness test_store_cmd.py uses (Floor). Needs unicorn, msgpack and the release image
(HX_FN_IMAGE, or HX_FLOOR_HXF to build it; without them every test skips).
HX_STORE_LITE=1 runs every Floor on the NAM_STORE_LITE variant (m4/nam_store_*_lite.bin): the Full behaviour of this
file and test_store_cmd.py must hold there too (test_store_lite.py tests the kinds themselves). The release profile's
NAM_RELEASE is dropped there (the build refuses it with NAM_STORE_LITE); an env that sets NAM_STORE_LITE keeps its own.
usage: python test_store_emmc.py [-k name]     (run directly: pytest's import of unicorn crashes in this environment)"""
import os
import random
import struct
import sys
import time
import zlib

import msgpack
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
import nam_store as NS  # noqa: E402

CMD_VA, EMMC_VA = NS.SB + NS.FN_SPAN, NS.SB + NS.FN_SPAN + 0x2000   # just past FN's SDRAM block (any 4-aligned SDRAM)
RET = 0x0FFF0000
STACK = 0x200F0000
STREAM, CTX, REQ = 0x20010000, 0x20011000, 0x20012000
BRIDGE = (0x20013000, 0x20014000, 0x20015000)  # a second editor port's stream, ctx and request (the bridge port, 0x03F1)
REPAIR = (0x28111E80, 0x28111E74, 0x28111FC0)
RJFS_SIZE = 0x281128B8
ENV_ALL = {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_STORE_DEBUG": "1", "NAM_AFB": "1"}
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
         UC_ARM_REG_R11)
M = NS.COPY_BYTES
_SEGS = None
MOD = {}                    # the mutation runs put a mutant's (code, syms) here: every Floor then runs it
LITE_ALL = os.environ.get("HX_STORE_LITE") == "1"     # every Floor on the NAM_STORE_LITE variant
FAST = {"on": False}        # the mutation runs: fewer iterations in the long tests


def segments():
    """Entry 0's segments [(address, bytes)] of the release image (fn_release_image: HX_FN_IMAGE, or built from
    HX_FLOOR_HXF; Skip without either)."""
    global _SEGS
    if _SEGS is None:
        import fn_release_image as RI
        try:
            _SEGS = RI.segments()
        except RI.Missing as e:
            raise Skip(f"no release image: {e}")
    return _SEGS


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


class Crash(Exception):
    pass


class Skip(Exception):
    """A resource the test needs is not here (run() prints SKIP and the reason; it is not a failure)."""


class Floor:
    """One Floor: the release image's Entry 0 bytes, the two store modules at CMD_VA / EMMC_VA, a fake card (CARD:
    sector -> 512 bytes; sectors never written read as zeros) and the stubs. cmd / emmc: (code, syms) for mutants."""

    def __init__(self, env=None, cmd=None, emmc=None, card=None):
        self.env = dict(ENV_ALL if env is None else env)
        if LITE_ALL and "NAM_STORE_LITE" not in self.env:    # (a test that names the variant keeps it: test_store_lite)
            self.env.pop("NAM_RELEASE", None)     # (no store byte reads NAM_RELEASE)
            self.env["NAM_STORE_LITE"] = "1"
        self.lite = NS.switches(self.env)["lite"]
        mod = MOD if MOD.get("lite", False) == self.lite else {}     # a mutant runs on its own variant only
        self.cmd = cmd or mod.get("cmd") or NS.load("cmd", self.lite)
        self.emmc_mod = emmc or mod.get("emmc") or NS.load("emmc", self.lite)
        cbytes, ebytes = NS.build(CMD_VA, EMMC_VA, self.env, cmd=self.cmd, emmc=self.emmc_mod)
        self.csym, self.esym = self.cmd[1], self.emmc_mod[1]
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        fpu_on(uc)
        for lo, size in ((0x0FFF0000, 0x10000), (0x10000000, 0x100000), (0x20000000, 0x100000),
                         (0x28000000, 0x2000000), (0x40000000, 0x100000)):
            uc.mem_map(lo, size)
        for base, d in segments():
            uc.mem_write(base, d)
        NS.check_stock(self)
        # nothing in the shared region is zero at boot 
        uc.mem_write(NS.SB, bytes([0xA5]) * 0x40000)
        uc.mem_write(CMD_VA, cbytes)
        if ebytes:
            uc.mem_write(EMMC_VA, ebytes)
        self.card = {} if card is None else dict(card)
        self.writes = []            # (sector, lr, data)
        self.write_calls = 0        # calls of emmc_write_blocks
        self.errlog = []            # the firmware's error / log calls: (code, line, caller)
        self.reads = 0
        self.read_secs = []         # the first sector of every emmc_read_blocks call
        self.repairs = 0
        self.periph = []
        self.replies = []
        self.reply_streams = []     # the stream each reply went to (STREAM, or the bridge port's)
        self.registered = []
        self.us = 200_000_000
        self.ir_busy = False
        self.ir_held = 0
        self.card_busy = False      # the card mutex (0x10080000) owned by another task
        self.card_held = 0
        self.crash_after = None     # sector writes that land before the card "loses power"
        self.write_fail = False     # True, or a predicate (sector, count) -> fail this call
        self.read_fail = False      # true, or a predicate (sector, count) -> fail this call
        self.corrupt_write = None   # (sector, byte offset): flip that byte when the sector is written
        self.pool = [0x29F00000 + 0x200 * i for i in range(10)]
        self._pool_all = list(self.pool)
        stubs = {0x1000504C: self._read, 0x10005194: self._write, 0x10004A5C: self._alloc, 0x10004A68: self._ispool,
                 0x10004A88: self._free, 0x28109A84: self._err, 0x28109CE8: self._err, 0x100117B0: self._err,
                 0x10011758: self._err, 0x281567E0: self._lock, 0x281569F8: self._unlock, 0x28156C90: self._try,
                 0x28156CC8: self._zero, 0x10009BCC: self._micros, 0x280EE19C: self._register,
                 0x280ED960: self._reply_ok, 0x280EDAC0: self._reply_err}
        for a, fn in stubs.items():
            uc.hook_add(UC_HOOK_CODE, self._stub(fn), begin=a, end=a)
        for a in REPAIR:
            uc.hook_add(UC_HOOK_CODE, self._repair, begin=a, end=a)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._periph, begin=0x40000000, end=0x400FFFFF)

    # --- memory (check_stock reads through rd)
    def rd(self, va, n):
        return bytes(self.uc.mem_read(va, n))

    def wr(self, va, data):
        self.uc.mem_write(va, bytes(data))

    def word(self, va):
        return struct.unpack("<I", self.rd(va, 4))[0]

    def sb(self, name):
        return self.word(NS.SB + NS.SB_OFF[name])

    def set_sb(self, name, v):
        self.wr(NS.SB + NS.SB_OFF[name], struct.pack("<I", v & 0xFFFFFFFF))

    def sess(self, name):
        return self.word(NS.REGION["SESS"][0] + NS.SESS[name])

    # --- stubs
    def r(self, reg):
        return self.uc.reg_read(reg)

    def _ret(self, v=None):
        if v is not None:
            self.uc.reg_write(UC_ARM_REG_R0, v & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_PC, self.r(UC_ARM_REG_LR))

    def _stub(self, fn):
        def hook(uc, addr, size, _):
            assert self.r(UC_ARM_REG_SP) % 8 == 0, f"stack not 8-byte aligned at {addr:#x}"
            fn()
        return hook

    def _repair(self, uc, addr, size, _):
        self.repairs += 1

    def _periph(self, uc, access, addr, size, value, _):
        self.periph.append(addr)

    def _read(self):
        buf, sec, cnt = (self.r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        self.reads += 1
        self.read_secs.append(sec)
        assert not self.card_busy or self.card_held, "emmc_read_blocks would wait on the card mutex"
        if self.read_fail(sec, cnt) if callable(self.read_fail) else self.read_fail:
            return self._ret(-5)
        for k in range(cnt):
            self.uc.mem_write(buf + 0x200 * k, self.card.get(sec + k, bytes(512)))
        self._ret(0)

    def _write(self):
        buf, sec, cnt = (self.r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        self.write_calls += 1
        if self.write_fail is True or (callable(self.write_fail) and self.write_fail(sec, cnt)):
            return self._ret(-5)
        for k in range(cnt):
            if self.crash_after is not None and len(self.writes) >= self.crash_after:
                self.crashed = True
                self.uc.emu_stop()
                return
            data = bytearray(self.uc.mem_read(buf + 0x200 * k, 512))
            if self.corrupt_write and self.corrupt_write[0] == sec + k:
                data[self.corrupt_write[1]] ^= 0x01
            self.card[sec + k] = bytes(data)
            self.writes.append((sec + k, self.r(UC_ARM_REG_LR) & ~1, bytes(data)))
        self._ret(0)

    def _alloc(self):
        self._ret(self.pool.pop(0) if self.pool else 0)

    def _ispool(self):
        self._ret(1 if self.r(UC_ARM_REG_R0) in self._pool_all else 0)

    def _free(self):
        self.pool.append(self.r(UC_ARM_REG_R0))
        self._ret(0)

    def _err(self):
        self.errlog.append((s32(self.r(UC_ARM_REG_R0)), self.r(UC_ARM_REG_R2), self.r(UC_ARM_REG_LR) & ~1))
        self._ret(self.r(UC_ARM_REG_R0))

    def _zero(self):
        self._ret(0)

    def _lock(self):
        if self.r(UC_ARM_REG_R0) == NS.IR_MUTEX_A:
            assert self.ir_held == 0, "IR mutex A taken twice"
            self.ir_held += 1
        self._ret(0)

    def _unlock(self):
        if self.r(UC_ARM_REG_R0) == NS.IR_MUTEX_A:
            assert self.ir_held == 1, "IR mutex A released while not held"
            self.ir_held -= 1
        if self.r(UC_ARM_REG_R0) == NS.CARD_MUTEX:
            assert self.card_held == 1, "card mutex released while not held"
            self.card_held -= 1
        self._ret(0)

    def _try(self):
        if self.r(UC_ARM_REG_R0) == NS.IR_MUTEX_A:
            if self.ir_busy or self.ir_held:
                return self._ret(-1)
            self.ir_held += 1
        if self.r(UC_ARM_REG_R0) == NS.CARD_MUTEX:
            assert self.card_held == 0, "card mutex taken twice"
            if self.card_busy:
                return self._ret(-1)
            self.card_held += 1
        self._ret(0)

    def _micros(self):
        self._ret(self.us)

    def _register(self):
        r0, r1 = self.r(UC_ARM_REG_R0), self.r(UC_ARM_REG_R1)
        self.registered.append((r0, struct.unpack("<3I", self.rd(r1, 12))))
        self._ret(0)

    def _reply_ok(self):
        stream, seq, status, payload = (self.r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        n = self.word(self.r(UC_ARM_REG_SP))
        assert stream in (STREAM, BRIDGE[0])
        self.reply_streams.append(stream)
        self.replies.append(("ok", seq, status, self.rd(payload, n)))
        self._ret(0)

    def _reply_err(self):
        stream, seq, err = (self.r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        assert stream in (STREAM, BRIDGE[0])
        self.reply_streams.append(stream)
        self.replies.append(("err", seq, s32(err)))
        self._ret(0)

    # --- calls
    def call(self, fn, *args, count=400_000_000):
        uc = self.uc
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        sp = STACK - 0x40
        for i, a in enumerate(args[:4]):
            uc.reg_write(regs[i], a & 0xFFFFFFFF)
        for i, a in enumerate(args[4:]):
            uc.mem_write(sp + 4 * i, struct.pack("<I", a & 0xFFFFFFFF))
        for i, reg in enumerate(SAVED):
            uc.reg_write(reg, 0x5A5A0000 + i)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, RET | 1)
        self.crashed = False
        uc.emu_start(fn | 1, RET, count=count)
        if self.crashed:
            raise Crash()
        assert uc.reg_read(UC_ARM_REG_PC) == RET, f"did not return: pc {uc.reg_read(UC_ARM_REG_PC):#x}"
        assert uc.reg_read(UC_ARM_REG_SP) == sp, "stack not balanced"
        for i, reg in enumerate(SAVED):
            assert uc.reg_read(reg) == 0x5A5A0000 + i, f"callee-saved register r{4 + i} changed"
        assert self.ir_held == 0, "IR mutex A still held"
        assert self.card_held == 0, "card mutex still held"
        assert not self.periph, f"store to eMMC controller registers: {self.periph[:4]}"
        return s32(uc.reg_read(UC_ARM_REG_R0))

    def call2(self, fn, *args):
        r0 = self.call(fn, *args)
        return r0, s32(self.uc.reg_read(UC_ARM_REG_R1))

    def cmd_fn(self, name):
        return CMD_VA + self.csym[name]

    def core(self, entry, *args):
        return self.call(EMMC_VA + 4 * NS.ce_names(self.lite).index(entry), *args)

    def core2(self, entry, *args):
        return self.call2(EMMC_VA + 4 * NS.ce_names(self.lite).index(entry), *args)

    def w(self, name, *args):
        return self.call(EMMC_VA + self.esym[name], *args)

    def boot(self):
        self.call(self.cmd_fn("nc_init"))
        self.call(self.cmd_fn("nc_register"))

    def read_capture(self, idx, dst=0x20040000, mx=NS.PLEN):
        fn = self.sb("FN_READ")
        r = self.call(fn, idx, dst, mx)
        return r, (self.rd(dst, r) if r > 0 else None)

    def idle(self, allow_flush=0):
        """One call of store_idle through SB_FN_IDLE, as AFB's tick makes it (0 at IDLE's head, 1 at its idle exits and
        in OFF)."""
        return self.call(self.sb("FN_IDLE"), allow_flush)

    def arm(self, on=True):
        return self.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 1 if on else 0})

    # --- one 0x13 request through the module's validator and sync handler, as the dispatcher runs them
    def validate(self, params, seq=0x1234, prefix=b"\x93\x13\x00\x00\x01\x02", port=(STREAM, CTX, REQ)):
        """nc_valid alone on one port's request (the dispatcher's first step) -> its result."""
        stream, ctx, reqa = port
        req = prefix + params
        self.wr(reqa, req)
        self.wr(ctx, bytes(0x170))
        self.wr(ctx, struct.pack("<III", reqa, len(req), len(prefix)))
        self.wr(ctx + 0xC, struct.pack("<HB", seq, NS.CMD))
        return self.call(self.cmd_fn("nc_valid"), stream, ctx)

    def raw_request(self, params, seq=0x1234, prefix=b"\x93\x13\x00\x00\x01\x02", port=(STREAM, CTX, REQ)):
        stream, ctx, _ = port
        before = len(self.replies)
        v = self.validate(params, seq, prefix, port)
        if v < 0:
            assert self.word(NS.REGION["VARS"][0] + NS.VARS["TOKEN"]) == 0, "token left set after a refusal"
            r = self.call(self.cmd_fn("nc_sync"), stream, ctx)        # the dispatcher would not; it must do nothing
            assert r == 0 and len(self.replies) == before
            return ("err", v)
        assert self.word(NS.REGION["VARS"][0] + NS.VARS["TOKEN"]) == ctx
        r = self.call(self.cmd_fn("nc_sync"), stream, ctx)
        assert r == 0, f"sync returned {r}"
        assert len(self.replies) == before + 1, "not exactly one reply"
        assert self.reply_streams[-1] == stream, "the reply went to another port"
        assert self.word(NS.REGION["VARS"][0] + NS.VARS["TOKEN"]) == 0
        rep = self.replies[-1]
        assert rep[1] == seq
        if rep[0] == "err":
            return ("err", rep[2])
        assert rep[2] == 0 and len(rep[3]) > 0, "an ok reply must carry a result"
        return ("ok", msgpack.unpackb(rep[3], strict_map_key=False, raw=False))

    def op(self, params, **kw):
        return self.raw_request(msgpack.packb(params, use_bin_type=True), **kw)


# --- card images ----------------------------------------------------------------------------------------------------
def rec(kind, ln=0, seq=0):
    if kind == "V":
        return struct.pack("<III", ln, seq, zlib.crc32(struct.pack("<II", ln, seq)))
    if kind == "Z":
        return bytes(12)
    return struct.pack("<III", 0x1234, 0x5678, 0xDEADBEEF)


def fpu_on(uc):
    """The Cortex-M4's floating-point unit, on as the firmware has it (the capture's resting values: nam_afb.s rest_fill)."""
    from unicorn.arm_const import UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC
    uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | 0xF << 20)
    uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)


def slot_img(a, b, data0=b"", data1=b""):
    img = bytearray(NS.SLOT_BYTES)
    img[0:12], img[12:24] = a, b
    img[0x18:0x18 + len(data0)] = data0
    img[0x18 + M:0x18 + M + len(data1)] = data1
    return img


def put_slot(card, f, img):
    base = NS.BASE_SEC + f * NS.SPF
    for k in range(NS.SPF):
        s = bytes(img[k * 512:(k + 1) * 512])
        if any(s):
            card[base + k] = s
        else:
            card.pop(base + k, None)


def payload(seed, bad_float=False):
    rnd = random.Random(seed)
    fl = struct.pack(f"<{NS.NFLOAT}f", *(rnd.uniform(-4, 4) for _ in range(NS.NFLOAT)))
    if bad_float:
        fl = fl[:400] + struct.pack("<I", 0x7FC00000) + fl[404:]
    return fl + struct.pack("<32i", *(rnd.randrange(-1000, 1000) for _ in range(32)))


def header(f, data, cid, name, layout=NS.LAYOUT, vmap=NS.VMAP):
    h = bytearray(128)
    struct.pack_into("<IHBBHH", h, 0, NS.NAMC, NS.STORE_FMT, NS.KIND_FULL, 0, f + NS.LO - 1, 0)
    struct.pack_into("<IIII", h, 0x0C, layout, vmap, len(data), zlib.crc32(data))
    h[0x20:0x30] = cid
    h[0x30:0x30 + len(name)] = name
    struct.pack_into("<I", h, 0x7C, zlib.crc32(bytes(h[:0x7C])))
    return bytes(h)


def cid_of(seed):
    return bytes(random.Random(seed * 7 + 1).randrange(256) for _ in range(16))


def store_card(files=(), copy=0, seq=1):
    """A valid store: the descriptor and files {f: (seed or bytes, cid, name)} with clean records."""
    card = {}
    put_slot(card, 0, slot_img(rec("V", 32, 1), rec("Z"), NS.DESC))
    for f in files:
        d = payload(f)
        body = header(f, d, cid_of(f), f"capture {f}".encode()) + d
        if copy == 0:
            put_slot(card, f, slot_img(rec("V", len(body), seq), rec("Z"), body))
        else:
            put_slot(card, f, slot_img(rec("V", 0, seq), rec("V", len(body), seq + 1), b"", body))
    return card


def snapshot(card):
    return dict(card)


def changed(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k, bytes(512)) != b.get(k, bytes(512)))


def slot_of(sec):
    return (sec - NS.BASE_SEC) // NS.SPF


# --- tests ----------------------------------------------------------------------------------------------------------
def test_stock_bytes_and_layout():
    fl = Floor()
    rd = [w for a, w, _ in NS.STOCK if a == 0x1000504C][0]
    wr = [w for a, w, _ in NS.STOCK if a == 0x10005194][0]
    assert rd != wr, "check_stock cannot tell emmc_read_blocks from emmc_write_blocks"
    for a, want, what in NS.STOCK:                          # each entry matches its own address only
        for b, _, other in NS.STOCK:
            if b != a:
                assert not NS.stock_matches(fl.rd(b, NS.stock_len(want)), want), (what, other)
    assert fl.esym["ce_table"] == 0
    nf = len(NS.ce_names(fl.lite))
    for k in range(nf):
        hw = struct.unpack_from("<HH", fl.emmc_mod[0], 4 * k)
        assert hw[0] & 0xF800 == 0xF000 and hw[1] & 0xD000 == 0x9000, f"table entry {k} is not b.w"
    assert fl.emmc_mod[0][4 * nf:] != b""


def test_init_no_card_access():
    fl = Floor(card=store_card([1, 2]))
    fl.boot()
    assert fl.reads == 0 and fl.writes == []
    assert fl.sb("MAGIC") == NS.FN6C_MAGIC and fl.sb("VERSION") == 1
    assert fl.sb("FN_READ") == (CMD_VA + fl.csym["store_read_capture"]) | 1
    assert fl.sb("FN_IDLE") == (CMD_VA + fl.csym["store_idle"]) | 1
    if fl.lite:
        assert fl.sb("FN_LITE") == (CMD_VA + fl.csym["store_read_lite"]) | 1
    for off in range(0x08, 0x100, 4):
        if off not in (NS.SB_OFF["FN_READ"], NS.SB_OFF["FN_IDLE"]) + ((NS.SB_OFF["FN_LITE"], NS.SB_OFF["FN_VREAD"])
                                                                       if fl.lite else ()):
            assert fl.word(NS.SB + off) == 0, f"state word {off:#x} not zero"
    assert fl.registered == [(NS.CMD, ((CMD_VA + fl.csym["nc_valid"]) | 1, (CMD_VA + fl.csym["nc_sync"]) | 1, 0))]
    fs = fl.rd(NS.REGION["FS"][0], 0x24)
    w = struct.unpack("<9I", fs)
    assert w[1] == NS.SPF and w[2] == NS.BASE_SEC and w[4] == M and w[5] == NS.REGION["CACHE"][0] and w[6] == 2


def test_mount_blank_locked_and_armed():
    fl = Floor()
    fl.boot()
    assert fl.core("MOUNT") == 0 and fl.writes == []
    fl.set_sb("WGATE", 1)
    assert fl.core("MOUNT") == 2
    assert fl.writes and all(slot_of(s) == 0 for s, _, _ in fl.writes), "format touched more than the descriptor"
    assert fl.repairs == 0
    # the descriptor rJFS wrote reads back raw, and the stock size call agrees (no repair)
    fl.set_sb("MOUNT", 0)
    fl.set_sb("WGATE", 0)
    assert fl.core("MOUNT") == 1
    assert fl.call(RJFS_SIZE, NS.REGION["FS"][0], 0) == 32 and fl.repairs == 0


def test_mount_foreign_never_formats():
    for junk in ({NS.BASE_SEC + 5 * NS.SPF: b"\x01" + bytes(511)},
                 {NS.BASE_SEC: struct.pack("<III", 32, 1, 0) + bytes(500)},
                 {NS.BASE_SEC: struct.pack("<III", 32, 1, 0) + bytes(500),
                  NS.BASE_SEC + 9 * NS.SPF: bytes(24) + b"\x01" * 488},
                 {NS.BASE_SEC + (NS.NF - 1) * NS.SPF: bytes(511) + b"\x80"}):
        fl = Floor(card=junk)
        fl.boot()
        fl.set_sb("WGATE", 1)
        assert fl.core("MOUNT") == 0 and fl.writes == [] and fl.repairs == 0


def test_mount_file0_cases():
    """Files 1..NF-1 blank and file 0 empty (Z/G) or a partial descriptor (a V of <= 32 bytes that are the descriptor's
    first bytes, also beside a G): formatted when armed, never while locked. Anything else in file 0 (G/Z, G/G, a V
    with other content or longer than 32), or a non-zero first sector in files 1..NF-1: never mounted, never written."""
    D = NS.DESC

    def card0(a, b, data0=b"", data1=b""):
        c = {}
        put_slot(c, 0, slot_img(a, b, data0, data1))
        return c

    blank = {"Z/G": card0(rec("Z"), rec("G")),
             "V/Z partial 8": card0(rec("V", 8, 1), rec("Z"), D[:8]),
             "Z/V partial 31": card0(rec("Z"), rec("V", 31, 1), b"", D[:31]),
             "V/Z length 0": card0(rec("V", 0, 1), rec("Z")),
             "V/G partial 8": card0(rec("V", 8, 1), rec("G"), D[:8]),
             "G/V partial 20": card0(rec("G"), rec("V", 20, 3), b"", D[:20])}
    for name, card in blank.items():
        fl = Floor(card=card)
        fl.boot()
        assert fl.core("MOUNT") == 0 and fl.writes == [], name
        fl.set_sb("WGATE", 1)
        assert fl.core("MOUNT") == 2, name
        assert {slot_of(x) for x, _, _ in fl.writes} == {0} and fl.repairs == 0, name
        assert fl.call(RJFS_SIZE, NS.REGION["FS"][0], 0) == 32 and fl.repairs == 0, name
    late = dict(blank["Z/G"])
    late[NS.BASE_SEC + (NS.NF - 1) * NS.SPF] = b"\x00" * 500 + b"\x09" * 12
    other = dict(blank["Z/G"])
    other[NS.BASE_SEC + 7 * NS.SPF + 3] = b"\x01" * 512        # not a first sector: still blank
    wrong = bytearray(D[:8])
    wrong[5] ^= 1
    foreign = {"G/Z": card0(rec("G"), rec("Z")),
               "G/G": card0(rec("G"), rec("G")),
               "V/Z other 32": card0(rec("V", 32, 1), rec("Z"), b"NAMS" + bytes(28)),
               "V/Z other 8": card0(rec("V", 8, 1), rec("Z"), bytes(wrong)),
               "V/G other 8": card0(rec("V", 8, 1), rec("G"), bytes(wrong)),
               "V/Z 33": card0(rec("V", 33, 1), rec("Z"), D + b"\x00"),
               "V/Z 0x200": card0(rec("V", 0x200, 1), rec("Z"), D + b"\x55" * 0x1E0),
               "Z/G + the last file": late}
    meta = NS.REGION["META"][0]
    for name, card in foreign.items():
        fl = Floor(card=card)
        fl.boot()
        fl.wr(meta, b"\xC3" * 0x80)                         # what follows HDR: a long V must not be read into it
        assert fl.core("MOUNT") == 0, name
        fl.set_sb("WGATE", 1)
        assert fl.core("MOUNT") == 0 and fl.writes == [] and fl.repairs == 0, name
        assert fl.rd(meta, 0x80) == b"\xC3" * 0x80, name
    fl = Floor(card=other)
    fl.boot()
    fl.set_sb("WGATE", 1)
    assert fl.core("MOUNT") == 2


def test_mount_valid_locked_ro_armed_rw():
    fl = Floor(card=store_card([1, 5]))
    fl.boot()
    assert fl.core("MOUNT") == 1 and fl.writes == []
    fl.set_sb("WGATE", 1)
    assert fl.core("RESCAN") == 2 and fl.writes == [] and fl.repairs == 0


CELLS = [(a, b) for a in "VZG" for b in "VZG"]
EXPECT_STATE = {("V", "V"): NS.ST_OK, ("V", "Z"): NS.ST_OK, ("Z", "V"): NS.ST_OK, ("Z", "Z"): NS.ST_EMPTY,
                ("Z", "G"): NS.ST_EMPTY, ("V", "G"): NS.ST_FIX, ("G", "V"): NS.ST_FIX, ("G", "Z"): NS.ST_FIX,
                ("G", "G"): NS.ST_DAMAGED}


def cell_card(a, b, f=3, seqs=(5, 6)):
    """File f with copy 0 and copy 1 both holding a good file (different contents) and records (a, b)."""
    card = store_card([f - 1, f + 1])
    d0, d1 = payload(100), payload(101)
    b0 = header(f, d0, cid_of(100), b"copy zero") + d0
    b1 = header(f, d1, cid_of(101), b"copy one") + d1
    ra = rec("V", len(b0), seqs[0]) if a == "V" else rec(a)
    rb = rec("V", len(b1), seqs[1]) if b == "V" else rec(b)
    put_slot(card, f, slot_img(ra, rb, b0, b1))
    return card, d0, d1


def test_cells_classify_read_no_repair():
    """Every V/Z/G cell: the raw state, the bytes store_read_capture serves (the copy stock rJFS serves, when it serves
    one without a repair), nothing written while locked, and the stock size call agrees on the clean cells."""
    for a, b in CELLS:
        for seqs in ((5, 6), (6, 5), (5, 5), (0x10000005, 6)):
            card, d0, d1 = cell_card(a, b, seqs=seqs)
            fl = Floor(card=card)
            fl.boot()
            assert fl.core("MOUNT") == 1
            st = fl.core("CLASSIFY", 3, 1)
            assert st == EXPECT_STATE[(a, b)], (a, b, st)
            r, data = fl.read_capture(3 + NS.LO - 1)
            if st == NS.ST_OK:
                b_wins = b == "V" and (a != "V" or (seqs[0] & 0x0FFFFFFF) < (seqs[1] & 0x0FFFFFFF))
                if a == "Z" and b == "V":
                    b_wins = 0 < (seqs[1] & 0x0FFFFFFF)       # a Z record's seq is 0 here
                assert r == NS.PLEN and data == (d1 if b_wins else d0), (a, b, seqs)
            else:
                want = {NS.ST_EMPTY: -60, NS.ST_FIX: -62, NS.ST_DAMAGED: -61}[st]
                assert r == want, (a, b, r)
            if st == NS.ST_FIX and (a, b) != ("G", "Z"):      # LIST shows the good copy's header
                fl.core("CLASSIFY", 3, 1)
                hdr_cid = fl.rd(NS.REGION["HDR"][0] + 0x20, 16)
                assert hdr_cid == cid_of(100 if a == "V" else 101), (a, b)
            assert fl.writes == [] and fl.repairs == 0
            if (a, b) not in (("V", "G"), ("G", "V"), ("G", "Z"), ("G", "G")):
                size = fl.call(RJFS_SIZE, NS.REGION["FS"][0], 3)
                exp = NS.FLEN if st == NS.ST_OK else 0
                assert size == exp and fl.repairs == 0 and fl.writes == [], (a, b, seqs, size)


def test_cells_fix_when_armed():
    """Armed: V/G, G/V, G/Z get the one-sector record fix, after which the stock check needs no repair and serves the
    same copy; G/G and the clean cells are left alone. Locked: nothing."""
    for a, b in CELLS:
        card, d0, d1 = cell_card(a, b)
        fl = Floor(card=card)
        fl.boot()
        assert fl.core("MOUNT") == 1
        before = snapshot(fl.card)
        fl.set_sb("WGATE", 1)
        assert fl.core("RESCAN") == 2
        ch = changed(before, fl.card)
        if (a, b) in (("V", "G"), ("G", "V"), ("G", "Z")):
            assert ch == [NS.BASE_SEC + 3 * NS.SPF], (a, b, ch)
            sec = fl.card[NS.BASE_SEC + 3 * NS.SPF]
            assert sec[24:] == before[NS.BASE_SEC + 3 * NS.SPF][24:]
            st = fl.core("CLASSIFY", 3, 1)
            if (a, b) == ("G", "Z"):
                assert st == NS.ST_EMPTY
            else:
                assert st == NS.ST_OK
                r, data = fl.read_capture(3 + NS.LO - 1)
                assert data == (d0 if a == "V" else d1)
            size = fl.call(RJFS_SIZE, NS.REGION["FS"][0], 3)
            assert size == (0 if (a, b) == ("G", "Z") else NS.FLEN) and fl.repairs == 0
        else:
            assert ch == [], (a, b, ch)
        assert fl.repairs == 0


def test_fix_refuses_gv_with_seq_zero():
    card, d0, d1 = cell_card("G", "V", seqs=(5, 0x10000000))
    fl = Floor(card=card)
    fl.boot()
    fl.set_sb("WGATE", 1)
    assert fl.core("RESCAN") == 2
    assert fl.writes == [] and fl.core("CLASSIFY", 3, 0) == NS.ST_FIX


def test_descriptor_needs_fix():
    card = store_card([1])
    put_slot(card, 0, slot_img(rec("V", 32, 1), rec("G"), NS.DESC))
    fl = Floor(card=card)
    fl.boot()
    assert fl.core("MOUNT") == 1 and fl.writes == []
    fl.set_sb("WGATE", 1)
    assert fl.core("RESCAN") == 2
    assert [s for s, _, _ in fl.writes] == [NS.BASE_SEC]
    assert fl.call(RJFS_SIZE, NS.REGION["FS"][0], 0) == 32 and fl.repairs == 0


def test_wrappers_gate_and_bounds():
    """Every write wrapper refuses while locked (-68) without touching the card, whatever the arguments."""
    fl = Floor(card=store_card([1, 2]))
    fl.boot()
    fl.core("MOUNT")
    for wv in (0, 2, 0xFFFFFFFF, 0x57524954, 0xA5A5A5A5):
        fl.set_sb("WGATE", wv)
        for f in (0, 1, 2, 3, NS.NF - 1, NS.NF, 200):
            assert fl.w("w_raw", f) in (-68, -3)
            assert fl.w("w_open", f) in (-68, -3)
            assert fl.w("w_delete", f) in (-68, -3)
        assert fl.w("w_open0") == -68
        assert fl.w("w_write", NS.STAGING, 100) == -68
        assert fl.w("w_close") == -68 and fl.w("w_abort") == -68
        for e, args in (("CSTART", (3, 0)), ("CSTART", (1, 1)), ("DELETE", (1, 0)), ("DELETE", (1, 1)),
                        ("TORN", (3, 100)), ("CRAFT", (1, 8)), ("CRAFT", (3, 0))):
            assert fl.core(e, *args) == -68, (e, args)
    assert fl.writes == [] and fl.repairs == 0
    fl.set_sb("WGATE", 1)
    assert fl.w("w_raw", NS.NF) == -3 and fl.w("w_open", 0) == -3 and fl.w("w_delete", NS.NF) == -3
    assert fl.w("w_delete", 0) == -3
    assert fl.writes == []


def test_wrappers_refuse_repair_files():
    """Armed: w_open and w_delete never hand a needs-fix or damaged file to rJFS; each refusal is counted."""
    for a, b in (("V", "G"), ("G", "V"), ("G", "Z"), ("G", "G")):
        card, _, _ = cell_card(a, b)
        fl = Floor(card=card)
        fl.boot()
        fl.set_sb("WGATE", 1)
        fl.set_sb("MOUNT", 2)
        n0 = fl.sb("REPAIRS")
        assert fl.w("w_open", 3) == -62 and fl.w("w_delete", 3) == -62
        assert fl.sb("REPAIRS") == n0 + 2
        assert fl.writes == [] and fl.repairs == 0


def test_read_capture_never_writes_or_blocks():
    for a, b in CELLS:
        for wgate in (0, 1):
            card, _, _ = cell_card(a, b)
            fl = Floor(card=card)
            fl.boot()
            fl.set_sb("WGATE", wgate)
            fl.set_sb("MOUNT", 1)
            for idx in (0, 1, 2, 3, 4, NS.HI, NS.HI + 1, 0xFE, 0xFF, -1):
                fl.read_capture(idx)
            fl.ir_busy = True
            assert fl.read_capture(3)[0] == -64
            fl.ir_busy = False
            assert fl.writes == [] and fl.repairs == 0
    fl = Floor(card=store_card([1]))
    fl.boot()
    fl.core("MOUNT")
    fl.card_busy = True                                     # another task is inside a card operation
    n = fl.reads
    assert fl.read_capture(1)[0] == -64 and fl.reads == n, "the tick must not wait on the card mutex"
    assert fl.read_capture(0xFF)[0] == -60                  # the staging needs no card
    fl.card_busy = False
    assert fl.read_capture(1)[0] == NS.PLEN
    fl = Floor(card=store_card([1]))
    fl.boot()
    assert fl.read_capture(1)[0] == -65                  # not mounted yet
    fl.core("MOUNT")
    assert fl.read_capture(1)[0] == NS.PLEN and fl.read_capture(2)[0] == -60
    assert fl.read_capture(0)[0] == -60 and fl.read_capture(NS.HI + 1)[0] == -60
    assert fl.read_capture(1, mx=NS.PLEN - 1)[0] == -61
    assert fl.read_capture(0xFF)[0] == -60               # no staging
    # another layout / value map: -63
    card = store_card([1])
    d = payload(9)
    put_slot(card, 2, slot_img(rec("V", NS.FLEN, 1), rec("Z"), header(2, d, cid_of(9), b"x", layout=1) + d))
    put_slot(card, 3, slot_img(rec("V", NS.FLEN, 1), rec("Z"), header(3, d, cid_of(8), b"x", vmap=1) + d))
    bad = bytearray(header(4, d, cid_of(7), b"x") + d)
    bad[300] ^= 1
    put_slot(card, 4, slot_img(rec("V", NS.FLEN, 1), rec("Z"), bytes(bad)))
    fl = Floor(card=card)
    fl.boot()
    fl.core("MOUNT")
    assert fl.read_capture(2)[0] == -63 and fl.read_capture(3)[0] == -63 and fl.read_capture(4)[0] == -61
    fl.read_fail = True
    assert fl.read_capture(1)[0] == -61
    assert fl.writes == []


def _commit(fl, f, seed, replace=0, cid=None, name=b"n"):
    d = payload(seed)
    fl.wr(NS.STAGING, d)
    meta = header(f, d, cid or cid_of(seed), name)
    fl.wr(NS.REGION["META"][0], meta)
    S = NS.REGION["SESS"][0]
    fl.wr(S + NS.SESS["S_TOTAL"], struct.pack("<I", NS.PLEN))
    fl.wr(S + NS.SESS["S_CRC"], struct.pack("<I", zlib.crc32(d)))
    r = fl.core("CSTART", f, replace)
    if r < 0:
        return r
    while True:
        r = fl.core("STEP", 0xFFFF)
        if r <= 0:
            return r


def test_core_commit_replace_delete():
    fl = Floor(card=store_card([1, 2]))
    fl.boot()
    fl.set_sb("WGATE", 1)
    assert fl.core("MOUNT") == 2
    before = snapshot(fl.card)
    assert _commit(fl, 3, 33) == 0
    assert {slot_of(s) for s in changed(before, fl.card)} == {3}
    assert fl.read_capture(3) == (NS.PLEN, payload(33))
    assert _commit(fl, 3, 34) == -67                    # occupied
    before = snapshot(fl.card)
    assert _commit(fl, 3, 35, replace=1) == 0
    assert {slot_of(s) for s in changed(before, fl.card)} == {3}
    assert fl.read_capture(3) == (NS.PLEN, payload(35))
    assert fl.core("DELETE", 3, 1) == -3                # not damaged
    assert fl.core("DELETE", 3, 0) == 0 and fl.core("CLASSIFY", 3, 0) == NS.ST_EMPTY
    assert fl.core("DELETE", 3, 0) == -46
    assert fl.repairs == 0
    # REPLACE over a damaged file: zeroed raw, then written
    card, _, _ = cell_card("G", "G")
    fl = Floor(card=card)
    fl.boot()
    fl.set_sb("WGATE", 1)
    fl.core("MOUNT")
    assert _commit(fl, 3, 36) == -67
    assert _commit(fl, 3, 36, replace=1) == 0 and fl.read_capture(3) == (NS.PLEN, payload(36))
    # DELETE flag 13 on a damaged file only
    card, _, _ = cell_card("G", "G")
    fl = Floor(card=card)
    fl.boot()
    fl.set_sb("WGATE", 1)
    fl.core("MOUNT")
    assert fl.core("DELETE", 3, 0) == -3
    assert fl.core("DELETE", 3, 1) == 0 and fl.core("CLASSIFY", 3, 0) == NS.ST_EMPTY
    assert [s for s, _, _ in fl.writes] == [NS.BASE_SEC + 3 * NS.SPF] and fl.repairs == 0


def test_core_readback_and_write_failure():
    fl = Floor(card=store_card([1]))
    fl.boot()
    fl.set_sb("WGATE", 1)
    fl.core("MOUNT")
    fl.corrupt_write = (NS.BASE_SEC + 2 * NS.SPF + 0x90, 7)     # a fresh file goes to copy 1
    assert _commit(fl, 2, 40) == -66
    assert fl.core("CLASSIFY", 2, 0) == NS.ST_EMPTY and fl.sess("C_PHASE") == 3
    fl.corrupt_write = None
    fl.write_fail = True
    assert _commit(fl, 2, 41) == -65
    fl.write_fail = False
    assert fl.core("CLASSIFY", 2, 0) in (NS.ST_EMPTY, NS.ST_OK)
    assert fl.repairs == 0


def test_crash_after_every_sector_write():
    """A COMMIT (and a REPLACE, a DELETE, a stale-record fix) loses power after k sector writes, for every k; the next
    boot (armed) mounts read-write; no sector outside the target's slot ever changed, the neighbours read back, the
    target is empty, old or new (never damaged), and stock rJFS needs no repair on it."""
    base_card = store_card([2, 4])
    probe = Floor(card=base_card)
    probe.boot()
    probe.set_sb("WGATE", 1)
    probe.core("MOUNT")
    probe.writes.clear()
    assert _commit(probe, 3, 50) == 0
    n_commit = len(probe.writes)
    after_commit = snapshot(probe.card)
    probe.writes.clear()
    assert _commit(probe, 3, 51, replace=1) == 0
    n_replace = len(probe.writes)
    after_replace = snapshot(probe.card)
    probe.writes.clear()
    assert probe.core("DELETE", 3, 0) == 0
    n_delete = len(probe.writes)
    runs = 0
    for label, card0, n, act, olds in (
            ("commit", base_card, n_commit, lambda fl: _commit(fl, 3, 50), (None, 50)),
            ("replace", after_commit, n_replace, lambda fl: _commit(fl, 3, 51, replace=1), (50, 51, None)),
            ("delete", after_replace, n_delete, lambda fl: fl.core("DELETE", 3, 0), (51, None))):
        for k in range(0, n, 7 if FAST["on"] else 1):
            fl = Floor(card=card0)
            fl.boot()
            fl.set_sb("WGATE", 1)
            assert fl.core("MOUNT") == 2
            fl.writes.clear()
            fl.crash_after = k
            try:
                act(fl)
                raise AssertionError(f"{label}: no crash after {k} of {n}")
            except Crash:
                pass
            assert all(slot_of(s) == 3 for s, _, _ in fl.writes), label
            g = Floor(card=fl.card)                      # the next boot
            g.boot()
            g.set_sb("WGATE", 1)
            assert g.core("MOUNT") == 2, (label, k)
            assert {slot_of(s) for s in changed(card0, g.card)} <= {3}, (label, k)
            for idx, seed in ((2, 2), (4, 4)):
                assert g.read_capture(idx) == (NS.PLEN, payload(seed)), (label, k)
            st = g.core("CLASSIFY", 3, 0)
            assert st in (NS.ST_OK, NS.ST_EMPTY), (label, k, st)
            r, data = g.read_capture(3)
            got = None if r == -60 else next((s for s in olds if s is not None and data == payload(s)), "other")
            assert got in olds, (label, k, r)
            g.call(RJFS_SIZE, NS.REGION["FS"][0], 3)
            assert g.repairs == 0 and fl.repairs == 0
            runs += 1
    # the stale-record fix: one sector; a crash before it leaves the file as it was
    card, _, _ = cell_card("V", "G")
    fl = Floor(card=card)
    fl.boot()
    fl.set_sb("WGATE", 1)
    fl.crash_after = 0
    try:
        fl.core("MOUNT")
        raise AssertionError("no crash")
    except Crash:
        pass
    assert fl.card == card
    print(f"    crash points: commit {n_commit}, replace {n_replace}, delete {n_delete}; {runs} runs")


def test_crash_during_first_format():
    """The first armed mount of a blank range (the format) loses power after each of its sector writes; the next
    boot never formats while locked, and armed it mounts read-write, writes only file 0's slot, and takes an upload."""
    probe = Floor()
    probe.boot()
    probe.set_sb("WGATE", 1)
    assert probe.core("MOUNT") == 2
    n = len(probe.writes)
    assert n > 0
    for k in range(n):
        fl = Floor()
        fl.boot()
        fl.set_sb("WGATE", 1)
        fl.crash_after = k
        try:
            fl.core("MOUNT")
            raise AssertionError(f"no crash after {k} of {n}")
        except Crash:
            pass
        assert all(slot_of(x) == 0 for x, _, _ in fl.writes)
        g = Floor(card=fl.card)
        g.boot()
        assert g.core("MOUNT") in (0, 1) and g.writes == [], k
        g.set_sb("WGATE", 1)
        assert g.core("MOUNT") == 2, k
        assert {slot_of(x) for x in changed({}, g.card)} <= {0}, k
        assert _commit(g, 1, 77) == 0 and g.read_capture(1) == (NS.PLEN, payload(77)), k
        assert g.repairs == 0 and fl.repairs == 0
    print(f"    format crash points: {n}")


def test_torn_and_craft():
    fl = Floor(card=store_card([1]))
    fl.boot()
    fl.set_sb("WGATE", 1)
    fl.core("MOUNT")
    d = payload(60)
    fl.wr(NS.STAGING, d)
    fl.wr(NS.REGION["META"][0], header(3, d, cid_of(60), b"t"))
    before = snapshot(fl.card)
    assert fl.core("TORN", 3, 4000) == 0
    assert {slot_of(s) for s in changed(before, fl.card)} <= {3}
    assert fl.core("CLASSIFY", 3, 0) == NS.ST_EMPTY and fl.repairs == 0
    assert fl.core("TORN", 1, 10) == -67 and fl.core("TORN", 3, NS.FLEN + 1) == -3
    for cell in range(9):
        a, b = "VZG"[cell // 3], "VZG"[cell % 3]
        card = store_card([1])
        g = Floor(card=card)
        g.boot()
        g.set_sb("WGATE", 1)
        g.core("MOUNT")
        assert g.core("CRAFT", 1, cell) == 0
        sec = g.card[NS.BASE_SEC + NS.SPF]
        ka = _kind(sec[0:12])
        kb = _kind(sec[12:24])
        assert (ka, kb) == (a, b), (cell, ka, kb)
        assert [s for s, _, _ in g.writes] == [NS.BASE_SEC + NS.SPF]
        assert g.core("CRAFT", 1, 9) == -3 and g.core("CRAFT", 0, 1) == -3 and g.core("CRAFT", NS.NF, 1) == -3
        assert g.repairs == 0


def _kind(r):
    ln, seq, c = struct.unpack("<III", r)
    if zlib.crc32(r[:8]) == c:
        return "V"
    return "Z" if ln == 0 and c == 0 else "G"


def test_free_and_find_cid():
    fl = Floor(card=store_card([1, 2, 5]))
    fl.boot()
    fl.core("MOUNT")
    n, lo = fl.core2("FREE")
    assert (n, lo) == (NS.NCAP - 3, 3) == (125, 3)
    fl.wr(0x20030000, cid_of(5))
    assert fl.core("FINDCID", 0x20030000, 0) == 5 and fl.core("FINDCID", 0x20030000, 5) == 0
    fl.wr(0x20030000, bytes(16))
    assert fl.core("FINDCID", 0x20030000, 0) == 0
    assert fl.writes == []



def test_geometry_descriptor_and_layout():
    """The format-2 store: 129 files (file 0 the descriptor, files 1..128 = user numbers 1..128), its descriptor bytes,
    and the store's 4 KB laid out for 258 rJFS lock bytes (every region at least as aligned as before, none
    overlapping, all inside the 4 KB; VARS has the arm time word ARMT)."""
    assert (NS.NF, NS.LO, NS.HI, NS.NCAP, NS.END_SEC, NS.STORE_FMT, NS.LOCKS_N) == (129, 1, 128, 128, 0x3C8100, 2, 258)
    assert NS.DESC == bytes.fromhex("4e414d53" "0200" "0000" "81000000" "00010000" "00003c00" "0100" "8000" "00000000"
                                    "340c1d6d")
    st = NS.SB + 0x1000
    assert {k: (a - st, n) for k, (a, n) in NS.REGION.items()} == {
        "CACHE": (0x000, 0x800), "SECT": (0x800, 0x200), "FS": (0xA00, 0x7C), "LOCKS": (0xA80, 0x108),
        "HANDLE": (0xB88, 0x58), "VARS": (0xBE0, 0x20), "HDR": (0xC00, 0x80), "META": (0xC80, 0x80),
        "SESS": (0xD00, 0x80), "REPLY": (0xD80, 0x200)}
    assert max(a + n for a, n in NS.REGION.values()) == st + 0xF80 and NS.LOCKS_N <= NS.REGION["LOCKS"][1]
    assert NS.VARS["ARMT"] == 0x1C
    fl = Floor(card=store_card([1, NS.NCAP]))
    fl.boot()
    assert fl.rd(NS.REGION["LOCKS"][0], NS.REGION["LOCKS"][1]) == bytes(NS.REGION["LOCKS"][1])
    assert fl.core("MOUNT") == 1 and fl.read_capture(NS.HI) == (NS.PLEN, payload(NS.NCAP))


def test_last_number_through_rjfs():
    """Stock rJFS past FN6c's 64 files: a COMMIT, a REPLACE, a read-back and a DELETE at file 128 (and at 65, the
    first file FN6c's store did not have), each touching only its own slot; stock rJFS's size call agrees with no
    repair; a new store's every number is free."""
    fl = Floor()
    fl.boot()
    fl.set_sb("WGATE", 1)
    assert fl.core("MOUNT") == 2
    assert fl.core2("FREE") == (NS.NCAP, 1)
    for f, seeds in ((NS.NF - 1, (80, 81)), (65, (82, 83))):
        before = snapshot(fl.card)
        assert _commit(fl, f, seeds[0]) == 0
        assert {slot_of(s) for s in changed(before, fl.card)} == {f}, f
        assert fl.read_capture(f + NS.LO - 1) == (NS.PLEN, payload(seeds[0]))
        assert fl.call(RJFS_SIZE, NS.REGION["FS"][0], f) == NS.FLEN and fl.repairs == 0
        before = snapshot(fl.card)
        assert _commit(fl, f, seeds[1], replace=1) == 0
        assert {slot_of(s) for s in changed(before, fl.card)} == {f}, f
        assert fl.read_capture(f + NS.LO - 1) == (NS.PLEN, payload(seeds[1]))
    assert fl.core2("FREE") == (NS.NCAP - 2, 1)
    g = Floor(card=fl.card)                                 # the next boot, locked: both still there
    g.boot()
    assert g.core("MOUNT") == 1 and g.read_capture(NS.HI) == (NS.PLEN, payload(81)) and g.writes == []
    assert fl.core("DELETE", NS.NF - 1, 0) == 0 and fl.core("CLASSIFY", NS.NF - 1, 0) == NS.ST_EMPTY
    assert fl.read_capture(NS.HI)[0] == -60 and fl.read_capture(65) == (NS.PLEN, payload(83))
    assert all(NS.BASE_SEC <= s < NS.END_SEC for s, _, _ in fl.writes) and fl.repairs == 0



def test_reserved_range_follows_the_store():
    """The store's sectors and the version region after them (0x3C0000..0x3F0200, end exclusive) are reserved in the
    same three places: nam_store,
    partition_guard (no partition may touch them) and the device tool auto/floor_emmc.py (never written there; read
    from its text, as fn6c_checks does), below its WRITE_LO."""
    import fn6c_checks
    import partition_guard
    fe, wlo = fn6c_checks.floor_emmc_constants()
    assert fe == tuple(partition_guard.STORE_RESERVED) == (NS.BASE_SEC, NS.VEND_SEC) == (0x3C0000, 0x3F0200)
    assert NS.VBASE_SEC == NS.END_SEC and NS.VEND_SEC <= wlo


# --- FN6c's store (format 1) and CLEAR_OLD -------------------------------------------------------------------------
FN6C_DESC = bytes.fromhex("4e414d5301000000410000000001000000003c0008004700000000000170a878")   # as FN6c wrote it
OLD_SECS = [NS.BASE_SEC + f * NS.SPF for f in range(NS.OLD_NF - 1, -1, -1)]    # the clear's writes, in order


def fmt1_card(nfiles=59, file0=None):
    """An FN6c store as an FN6c unit holds it: FN6c's fmt-1 descriptor (65 files, numbers 8..71) and nfiles captures
    written by FN6c (header fmt 1, idx f + 7). file0: file 0's slot image instead (V/Z with the descriptor)."""
    card = {}
    put_slot(card, 0, file0 if file0 is not None else slot_img(rec("V", 32, 1), rec("Z"), FN6C_DESC))
    for f in range(1, nfiles + 1):
        d = payload(f)
        h = bytearray(header(f, d, cid_of(f), f"capture {f}".encode()))
        struct.pack_into("<HBBH", h, 4, 1, 1, 0, f + 7)
        struct.pack_into("<I", h, 0x7C, zlib.crc32(bytes(h[:0x7C])))
        body = bytes(h) + d
        put_slot(card, f, slot_img(rec("V", len(body), 1), rec("Z"), body))
    return card


def old_file0_cases():
    """file 0 images CLEAR_OLD accepts: FN6c's descriptor in a V record beside Z, beside G (needs-fix), in copy 1 (G/V)."""
    return {"V/Z": slot_img(rec("V", 32, 1), rec("Z"), FN6C_DESC),
            "V/G": slot_img(rec("V", 32, 1), rec("G"), FN6C_DESC),
            "G/V": slot_img(rec("G"), rec("V", 32, 2), b"", FN6C_DESC)}


def not_old_file0_cases():
    """file 0 images CLEAR_OLD refuses (-3): ours, empty, damaged, G/Z, a shorter or longer V record of the old
    descriptor's bytes, and the old descriptor with any one byte changed."""
    out = {"fmt 2": slot_img(rec("V", 32, 1), rec("Z"), NS.DESC), "empty": None, "G/G": slot_img(rec("G"), rec("G")),
           "G/Z": slot_img(rec("G"), rec("Z"), FN6C_DESC), "V 31": slot_img(rec("V", 31, 1), rec("Z"), FN6C_DESC),
           "V 33": slot_img(rec("V", 33, 1), rec("Z"), FN6C_DESC + b"\x00"),
           "V/V other": slot_img(rec("V", 32, 1), rec("V", 32, 2), FN6C_DESC, NS.DESC),
           "foreign": slot_img(rec("V", 32, 1), rec("Z"), bytes(range(32)))}
    for k in (range(32) if not FAST["on"] else (0, 8, 12, 16, 31)):
        d = bytearray(FN6C_DESC)
        d[k] ^= 0x01
        out[f"byte {k}"] = slot_img(rec("V", 32, 1), rec("Z"), bytes(d))
    return out


def card_with_file0(card, img):
    card = dict(card)
    if img is None:
        put_slot(card, 0, bytearray(NS.SLOT_BYTES))
    else:
        put_slot(card, 0, img)
    return card


def test_old_descriptor():
    """nam_store's OLD_DESC is FN6c's descriptor byte for byte; its file count (65) is CLEAR_OLD's, and its base and
    file size are this store's (file f of the old store is file f here); CLEAR_MAGIC is not the arm's word."""
    assert NS.OLD_DESC == FN6C_DESC and len(FN6C_DESC) == 32
    assert FN6C_DESC[-4:] == struct.pack("<I", zlib.crc32(FN6C_DESC[:28]))
    assert FN6C_DESC[4:28] == struct.pack("<HHIIIHHI", 1, 0, 65, 0x100, 0x3C0000, 8, 71, 0) and FN6C_DESC != NS.DESC
    assert NS.OLD_NF == 65 and (NS.SPF, NS.BASE_SEC) == (0x100, 0x3C0000) and NS.OLD_NF <= NS.NF
    assert NS.CLEAR_MAGIC == 0x434C524F != NS.ARM_MAGIC
    assert NS.CE[-1] == "CLEAR_OLD"


def test_clear_old_core():
    """CE_CLEAR_OLD on an FN6c store (armed, file 0 V/Z, V/G or G/V with the old descriptor): 65 writes, 512 zero bytes
    over the first sector of files 64, 63, .., 1, then file 0 last, every one through w_raw; nothing else changes (the
    captures' other sectors stay; files 65..128 untouched); then an armed mount finds a blank range, formats (fmt 2)
    and every number 1..128 is free; no repair."""
    for name, img in old_file0_cases().items():
        card = fmt1_card(file0=img)
        fl = Floor(card=card)
        fl.boot()
        fl.set_sb("WGATE", 1)
        assert fl.core("MOUNT") == 0 and fl.writes == [], name            # not ours: never mounted
        r = fl.core("CLEAR_OLD")
        assert r == NS.OLD_NF == 65, (name, r)
        assert [s for s, _, _ in fl.writes] == OLD_SECS, name
        assert all(d == bytes(512) for _, _, d in fl.writes) and fl.write_calls == 65, name
        lrs = {lr - EMMC_VA for _, lr, _ in fl.writes}                    # every write from w_raw's one call
        assert len(lrs) == 1 and 0 < min(lrs) - fl.esym["w_raw"] < 0x30, (name, lrs)
        assert set(changed(card, fl.card)) == {s for s in OLD_SECS if any(card.get(s, b""))}, name   # (60..64: zero already)
        assert all(fl.card[s] == card[s] for s in card if s not in OLD_SECS), name
        fl.writes.clear()
        assert fl.core("MOUNT") == 2, name                                # a blank range: formatted, read-write
        assert {slot_of(s) for s, _, _ in fl.writes} == {0}, name
        assert fl.core2("FREE") == (128, 1), name
        assert fl.repairs == 0, name


def test_clear_old_core_refusals():
    """CE_CLEAR_OLD refuses with no card write: locked (WGATE 0 or junk) -68 on an FN6c store, before any card read;
    armed, -3 for every
    file 0 that is not exactly FN6c's descriptor in a V record (not_old_file0_cases), FN6c's captures beside it."""
    for gate in (0, 2, 0xFFFFFFFF, NS.ARM_MAGIC):
        fl = Floor(card=fmt1_card())
        fl.boot()
        fl.set_sb("WGATE", gate)
        r0 = fl.reads
        assert fl.core("CLEAR_OLD") == -68 and fl.write_calls == 0 and fl.reads == r0, gate     # not even a read
    base = fmt1_card()
    for name, img in not_old_file0_cases().items():
        card = card_with_file0(base, img)
        fl = Floor(card=card)
        fl.boot()
        fl.set_sb("WGATE", 1)
        assert fl.core("CLEAR_OLD") == -3, name
        assert fl.write_calls == 0 and fl.card == card and fl.repairs == 0, name
    fl = Floor(card=card_with_file0({}, None))                       # a blank range
    fl.boot()
    fl.set_sb("WGATE", 1)
    assert fl.core("CLEAR_OLD") == -3 and fl.write_calls == 0
    fl = Floor(card=fmt1_card())                                     # a card read error on file 0: -65, no write
    fl.boot()
    fl.set_sb("WGATE", 1)
    fl.read_fail = True
    assert fl.core("CLEAR_OLD") == -65 and fl.write_calls == 0


def test_crash_during_clear_old():
    """CLEAR_OLD loses power after k of its 65 sector writes, for every k (file 0 is the last, so it is still FN6c's):
    the next boot never mounts it, locked or armed; CLEAR_OLD is accepted again and clears it whole; the armed mount
    then formats fmt 2 with every number free. Only the old files' first sectors ever change."""
    card = fmt1_card()
    runs = 0
    for k in range(0, 65, 9 if FAST["on"] else 1):
        fl = Floor(card=card)
        fl.boot()
        fl.set_sb("WGATE", 1)
        fl.crash_after = k
        try:
            fl.core("CLEAR_OLD")
            raise AssertionError(f"no crash after {k} of 65")
        except Crash:
            pass
        assert [s for s, _, _ in fl.writes] == OLD_SECS[:k], k
        g = Floor(card=fl.card)                                      # the next boot
        g.boot()
        assert g.core("MOUNT") == 0 and g.writes == [], k
        g.set_sb("WGATE", 1)
        assert g.core("MOUNT") == 0 and g.writes == [], k            # armed: still FN6c's descriptor, not ours
        assert g.core("CLEAR_OLD") == 65 and [s for s, _, _ in g.writes] == OLD_SECS, k
        assert g.core("MOUNT") == 2 and g.core2("FREE") == (128, 1), k
        assert all(s in OLD_SECS or slot_of(s) == 0 for s in changed(card, g.card)), k   # (the format: file 0)
        assert g.repairs == 0 and fl.repairs == 0
        runs += 1
    print(f"    clear crash points: {runs}")


def test_clear_old_write_failure():
    """A failed write during CLEAR_OLD (the n-th of its writes) answers -65 and stops there: no later write, file 0
    still FN6c's descriptor; the next CLEAR_OLD clears the store whole."""
    card = fmt1_card()
    for n in ((1, 2, 33, 64, 65) if not FAST["on"] else (1, 65)):
        fl = Floor(card=card)
        fl.boot()
        fl.set_sb("WGATE", 1)
        fl.write_fail = lambda sec, cnt, n=n: fl.write_calls == n
        assert fl.core("CLEAR_OLD") == -65, n
        assert fl.write_calls == n and [s for s, _, _ in fl.writes] == OLD_SECS[:n - 1], n
        assert fl.card[NS.BASE_SEC] == card[NS.BASE_SEC], n            # file 0 untouched
        fl.write_fail = False
        fl.writes.clear()
        assert fl.core("CLEAR_OLD") == 65 and [s for s, _, _ in fl.writes] == OLD_SECS, n
        assert fl.core("MOUNT") == 2, n


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


def run(tests, argv):
    sel = argv[argv.index("-k") + 1] if "-k" in argv else None
    passed = failed = skipped = 0
    for t in tests:
        if sel and sel not in t.__name__:
            continue
        t0 = time.time()
        try:
            t()
            passed += 1
            print(f"PASS {t.__name__} ({time.time() - t0:.1f} s)")
        except Skip as e:
            skipped += 1
            print(f"SKIP {t.__name__}: {e}")
        except Exception as e:                              # noqa: BLE001
            failed += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL {t.__name__}: {type(e).__name__}: {e}")
    print(f"{passed} passed, {failed} failed" + (f", {skipped} skipped" if skipped else ""))
    return failed


if __name__ == "__main__":
    sys.exit(1 if run(TESTS, sys.argv) else 0)
