"""Unicorn (Cortex-M4) tests of AFB (m4/nam_afb.bin, nam_afb.py) and the lock's HOLD (fullnam_lock.build(hold=True)).

The module runs on its own bytes, with the REAL lock module (built here with HOLD at the FN6c lock's base) for
SCAN0 / CENS1 / GETM / SETM / MAP and H3's follow. Firmware functions are Python stubs at their addresses: the
try-lock / unlock (a mutex model: another task can hold a mutex; every mutex AFB takes must be released by the end of
its tick), emmc_read_blocks over a fake card holding the template at sector 0x101AD + 0xA4, the per-DSP cork,
dspCtl_msg11 as dspCtl_sendStream does it (the stream's read called for pieces of min(left, 0x200) bytes into a stack
buffer), param_read / setParam over a model of the core's Models (a setParam at path 1's NAM or at the engine delivers
the 0x1406 notice into the lock's follow at once, the strictest order), store_read_capture, the µs clock and
ui_addListenerNamed. The expected tables come from nam_full_raw (merge(), template(), the generator's tables).
test_joint_real_store runs AFB inside the store tests' own machine (test_store_emmc.Floor: the release image's code,
the store modules as nam_store.build places them, its fake card, card mutex and IR mutex A) with the REAL
store_read_capture; the lock suites with HOLD on run in the debug overlay.

The lock module is built at the release image's lock base with the addresses and ids its json records (LOCK), AFB runs
at the image's AFB place (its json's FN6C.ARM place), and test_lock_bytes_gated compares it with that image's Entry 0
(fn_release_image: HX_FN_IMAGE, or built from HX_FLOOR_HXF; without either every test skips). Needs unicorn, capstone
and the generator (nam_full_raw.py, here). The generator here is the release's (NAM_FULL_A2 is removed from this
process's environment): the built-in table is the blank one the image holds, and the stored captures are generated
ones (capture_raw, random_raw: seeded weights through the generator; the repository holds no capture). pytest crashes inside unicorn.mem_map at import on this machine, so run it directly:
    .venv\\Scripts\\python.exe test_afb.py              every test
    .venv\\Scripts\\python.exe test_afb.py NAME ...     the named tests
    .venv\\Scripts\\python.exe test_afb.py --mutate     the mutants (merge runs, cap, HOLD, GEN, M1, L3): each killed
    .venv\\Scripts\\python.exe test_afb.py --assemble-check   also re-assembles nam_afb.s (zig) against the .bin
"""
import collections
import os
import random
import struct
import sys
import traceback

import numpy as np
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_BLOCK
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_afb as A  # noqa: E402
import nam_store as NS  # noqa: E402
import fullnam_lock as L  # noqa: E402
import fullnam_route as FR  # noqa: E402
from test_store_emmc import fpu_on, Skip as TS_Skip  # noqa: E402  (the release image's skip is this file's too)

R = A._raw_module()                          # nam_full_raw
M32 = 0xFFFFFFFF
os.environ.pop("NAM_FULL_A2", None)          # the generator's built-in table: the release's blank one, as the image's

# ---- the FN6c image's lock module: built here at the release image's base, with the addresses and ids its json's LOCK
# records (lock_args(): base, wrap, pre, shadow, st_add, st_del, st_ins, st_rin; lock_ids())
LOCK_ARG_NAMES = ("base", "wrap", "pre", "shadow", "st_add", "st_del", "st_ins", "st_rin")
LOCK_SIZE = 0x684                            # without HOLD
HOLD_SIZE = 0x3C                             # HOLD and its test, WRAP2's and the rules' branch for the watch's notice

# ---- firmware addresses (nam_afb.s)
STUB = dict(TRYLOCK=0x28156C90, MUNLOCK=0x281569F8, EMMC_READ=0x1000504C, DSP_HOLD=0x1001068C, MSG11=0x1000E5A4,
            USEC=0x10009BCC, UI_ADD=0x2808C1E4, POST=0x2808F708, GET_PARAM=0x2813AAB8, SET_PARAM=0x2813ABDC,
            LOCK=0x2813E63C, UNLOCK=0x2813E654, READY=0x2813C454,
            FN_READ=0x20005000, CALLER=0x20001030, PIECE_RET=0x20001040, NOTICE_RET=0x20001050, FN_IDLE=0x20005010,
            FN_LITE=0x20005020, PRESET_OBJ=0x28114A1C, BLOCK_DESC=0x28148CCC)
ADDR = {v: k for k, v in STUB.items()}
APP_STARTED, CORE_PTR, BUSY = 0x28185321, 0x284E5758, 0x2818A325
CORE = FR.CORE
CORE_MUTEX = CORE + 8
CARD_MUTEX = 0x10080000
RC_DSP1, CTX1 = 0x28166654, 0x281611D0
RC0, CTX0 = 0x2815C1AC, 0x28156D28          # DSP 0's record (the Lite feed's cap, NAM_STORE_LITE) and its ctx
CTX_DSP = {CTX0: 0, CTX1: 1}
SB = A.SB
CAPBUF, TPLBUF, MRGBUF = A.CAPBUF, A.TPLBUF, A.MRGBUF
SP0 = 0x200F0000
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
         UC_ARM_REG_R10, UC_ARM_REG_R11)
POS1, POS_ENG = 1, 21                        # path 1's Full (DSP 0 record 0), the engine (DSP 1 record 0)
FULL, ENGINE = 383, 517
TBL_BYTES = 4 * A.TABLE_WORDS

_CACHE = {}
JOINT_SHARED = ("TRYLOCK", "MUNLOCK", "EMMC_READ", "USEC", "FN_READ", "FN_LITE")     # the Floor's own stubs in a joint run
RC_MUTEX = RC_DSP1 + 0x5014
HOLD_MAX = 300


Skip = TS_Skip                               # a resource the test needs is not here: main prints SKIP and the reason


def lock_args():
    """The release image's lock (fn_release_image.lock(), its json's LOCK): the LOCK_ARG_NAMES values; Skip without
    the image."""
    if "lock_args" not in _CACHE:
        import fn_release_image as RI
        try:
            k = RI.lock()
        except RI.Missing as ex:
            raise Skip(f"no release image: {ex}")
        _CACHE["lock_args"] = tuple(k[n] for n in LOCK_ARG_NAMES)
        _CACHE["lock_ids"] = dict(nam_pid=k["full_pid"], engine_pid=k["engine_pid"], own=k["own"])
    return _CACHE["lock_args"]


def afb_base():
    """AFB's place: the release image's json FN6C.ARM place["afb"] (fullnam_route.fn6a_place, in the tables' hole; the
    module is position independent, so this is where the image runs it); Skip without the image."""
    if "afb_base" not in _CACHE:
        import fn_release_image as RI
        try:
            _CACHE["afb_base"] = RI.arm()["place"]["afb"]
        except RI.Missing as ex:
            raise Skip(f"no release image: {ex}")
    return _CACHE["afb_base"]


def lock_ids():
    """The lock's ids from the same record: dict(nam_pid, engine_pid, own)."""
    lock_args()
    return _CACHE["lock_ids"]


def shadow():
    return lock_args()[3]


def tab():
    if "tab" not in _CACHE:
        _CACHE["tab"] = A.tables()
    return _CACHE["tab"]


def lock_module(hold=True, release=False):
    """The lock module (hold: NAM_AFB's HOLD word; release: the release profile's MAP and H1 forms)."""
    key = ("lock", hold, release)
    if key not in _CACHE:
        a = L.build(*lock_args(), **lock_ids(), hold=hold, **({"release": True} if release else {}))
        code = a.assemble()
        L.check(a, code)
        _CACHE[key] = (code + bytes((-len(code)) & 3), dict(a.labels))
    return _CACHE[key]


def lock_info(labels):
    return dict(scan0=labels["scan0"], cens1=labels["cens1"], getm=labels["getm"], setm=labels["setm"],
                map=labels["map"], hold=labels["hold"], shadow=shadow(), unlock=labels["unlock"], last=labels["last"])


def afb_module(t=None, selm=0, lite=False, code=None):
    """AFB's bytes as the build makes them (lite: the NAM_STORE_LITE variant; code: (code, symbols) of a mutant)."""
    return A.build(lock_info(lock_module()[1]), tab=t or tab(), **({"selm": selm} if selm else {}), lite=lite, code=code)


def with_selm(module, selm, lite=False):
    """A module's bytes with the build's C_SELM word set (the release profile's Model = slot)."""
    out = bytearray(module)
    struct.pack_into("<I", out, A.load(lite)[1]["afb_cfg"] + 4 * A.CFG.index("selm"), selm)
    return bytes(out)


def raw_of_table(t):
    vm = R.value_map()
    return struct.pack("<%dI" % R.RAW_WORDS, *([t[i] for i in vm.floats] + [t[i] for i in vm.ints]))


def capture_raw():
    """A stored capture's raw values: the generator's table for seeded weights of a capture's size (uniform in +-0.5),
    packed as the converter packs it (floats, then integers)."""
    if "capture" not in _CACHE:
        rng = random.Random(8)
        _CACHE["capture"] = raw_of_table(R._table([rng.uniform(-.5, .5) for _ in range(R.N_WEIGHTS)]))
    return _CACHE["capture"]


def floats(ws):
    return np.array(struct.unpack("<%df" % len(ws), struct.pack("<%dI" % len(ws), *ws)), np.float32)


def merged(raw, base=None):
    """The table AFB pushes for a capture: nam_full_raw's merge, its history filled with what it holds in silence (the same
    float32 steps as rest_fill's, so bit for bit; test_rest_values has them from a2_ref) and the sum renewed."""
    t = R.merge(R.template() if base is None else base, raw)
    bias, head, layers = tab()["rest"]
    u, h, slope = np.zeros(8, np.float32), np.zeros(8, np.float32), np.float32(0.01)

    def put(p, v):
        for k, x in enumerate(struct.unpack("<8I", struct.pack("<8f", *v))):
            if (x >> 23 & 0xFF) <= 142:
                t[p + k] = x

    def times(out, p, v):
        for i in range(8):
            out = out + floats(t[p + 8 * i:p + 8 * i + 8]) * v[i]
        return out
    with np.errstate(all="ignore"):
        for l, (taps, n, one, pat) in enumerate(layers):
            put(pat, u)
            z = floats(t[bias + 8 * l:bias + 8 * l + 8])
            for k in range(n):
                z = times(z, taps + 64 * k, u)
            z = np.where(z < 0, z * slope, z).astype(np.float32)
            h = h + z
            if one:
                u = times(u, one, z)
    put(head, h)
    t[2] = sum(t[3:]) & M32
    return t


def random_raw(seed):
    key = ("rnd", seed)
    if key not in _CACHE:
        rng = random.Random(seed)
        w0 = list(R.K1.builtin_weights())
        w = [x * (1 + .2 * rng.uniform(-1, 1)) + 1e-3 * rng.uniform(-1, 1) for x in w0]
        t = R._table(w)
        _CACHE[key] = raw_of_table(t)
        del w
    return _CACHE[key]


def words(b):
    return list(struct.unpack("<%dI" % (len(b) // 4), b))


def gmap(m):
    return {4: 4, 7: 4, 5: 5}.get(m, 3)


def gmap_release(m):
    """The release lock's MAP: every Model of path 1 plays the engine on 4 (link play); the Model picks the slot."""
    return 4


class Rig:
    """One machine: the lock module, AFB, the stubs and the models of the core, the card, DSP 1 and the store."""

    def __init__(self, module=None, lock=None, entries=None, cap=A.CAP_FULL, template=None, sync_notice=True,
                 floor=None, release=False, idle_stub=False, lite=False, cap0=A.CAP_FULL, entries0=None, syms=None):
        """floor: a JointFloor (the store's harness machine, its modules booted): AFB runs in it with the REAL
        store_read_capture; the card, the card mutex and IR mutex A are the Floor's.
        release: the release profile (C_SELM 1: AFB writes SEL from path 1's Model; the lock's release MAP / H1);
        False: the debug twin's (C_SELM 0, the FN6c lock). idle_stub (no floor): SB_FN_IDLE points at a stub that logs
        ("idle", allow_flush, tick, stage) and answers self.idle_ret(allow_flush) (0 by default); without it the
        plain rig's state block has SB_FN_IDLE 0 (no store_idle: AFB skips the call).
        lite: AFB's NAM_STORE_LITE variant (the Lite feed); the plain rig's SB_FN_LITE then points at a stub
        (self.lite_store: n -> (payload, kind | layer << 8) or an error code). cap0 / entries0: DSP 0's record
        (every rig has it; only the lite variant reads it). syms: the module's symbols (a mutant's)."""
        self.floor = floor
        self.floor_tick_us = 10000                          # (0: the test moves the Floor's clock itself)
        self.release = release
        self.lite = lite
        if release:
            lock = lock or lock_module(release=True)
            module = with_selm(module, 1, lite) if module else afb_module(selm=1, lite=lite)
        if floor is None:
            self.mu = mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
            fpu_on(mu)
            for base, size in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
                mu.mem_map(base, size)
        else:
            self.mu = mu = floor.uc
            floor.rig = self
        own = [a for k, a in STUB.items() if floor is None or k not in JOINT_SHARED]
        self.lock_code, self.ll = lock or lock_module()
        mu.mem_write(lock_args()[0], self.lock_code)
        self.module = module or afb_module(lite=lite)
        self.syms = syms or A.load(lite)[1]
        mu.mem_write(afb_base(), self.module)
        for a in own:
            mu.mem_write(a, b"\x70\x47")
        self.hold_addr = self.ll["hold"]
        # the core: Full on path 1 (DSP 0 record 0), the engine on DSP 1 record 0; Models
        mu.mem_write(CORE_PTR, struct.pack("<I", CORE))
        mu.mem_write(CORE + FR.STATE_OFF, b"\x02")
        mu.mem_write(BUSY, b"\x00")
        mu.mem_write(FR.SPILL, b"\x00")
        for b in range(32):
            self.set_record(b, -1)
        self.set_record(0, FULL)
        self.set_record(16, ENGINE)
        self.models = {POS1: 4, POS_ENG: 4}
        mu.mem_write(shadow(), struct.pack("<I", FR.SHADOW_TAG << 16 | POS1))
        # DSP 1's resource-cache record (A2-like: 851 entries up to 0x2874AF)
        mu.mem_write(RC_DSP1, struct.pack("<III", CTX1, cap, 0x400))
        self.set_entries(entries if entries is not None else self.a2_entries())
        mu.mem_write(RC_DSP1 + 0x5010, b"\x01")
        # DSP 0's resource-cache record (smaller: 300 entries up to 0x0E1000)
        mu.mem_write(RC0, struct.pack("<III", CTX0, cap0, 0x400))
        self.set_entries(entries0 if entries0 is not None else [(k * 0xC00, 0xC00) for k in range(300)], rec=RC0)
        mu.mem_write(RC0 + 0x5010, b"\x01")
        # the store's state block (as its init leaves it), SEL none (joint: the store's nc_init wrote it)
        if floor is None:
            mu.mem_write(SB, bytes(A.SB_SIZE))
            mu.mem_write(SB, struct.pack("<II", 0x43364E46, 1))
            self.sb_w(0x24, STUB["FN_READ"] | 1)
            if idle_stub:
                self.sb_w(NS.SB_OFF["FN_IDLE"], STUB["FN_IDLE"] | 1)
            if lite:
                self.sb_w(NS.SB_OFF["FN_LITE"], STUB["FN_LITE"] | 1)
        self.idle_ret = lambda allow: 0
        # the card: the template at 0x101AD + 0xA4
        self.template = list(template or tab()["builtin"])
        img = bytes(A.TPL_OFF) + struct.pack("<%dI" % len(self.template), *self.template)
        img += bytes(-len(img) % 512)
        self.card = {A.TPL_SECTOR + k: img[512 * k:512 * k + 512] for k in range(len(img) // 512)}
        if floor is not None:
            floor.card.update(self.card)
            self.card = floor.card
        # state of the models
        self.log, self.calls, self.mutex, self.busy = [], collections.Counter(), collections.Counter(), set()
        self.taken = collections.Counter()
        self.pblocks = {}                # the preset's blocks for the feed's type read: block id -> preset id
        self.preset = 0                 # PRESET_OBJ's answer (0 on the unit, 2026-12-18 probe: a handle, not a pointer)
        self.store, self.store_busy, self.emmc_fail, self.msg_result, self.setp_fail = {}, 0, 0, [], 0
        self.pushes, self.reserve, self.clock, self.ntick = [], None, 0, 0
        self.pool = ({}, {})                  # per DSP: cache offset -> word, every push that returned >= 0
        self.lite_store, self.lite_busy = {}, 0
        self.sync_notice, self.in_follow, self.saved, self.stream = sync_notice, False, None, None
        self.posts, self.post_lands = [], False         # the engine watch's notices (tick, record); True: H1 answers at once
        self.on_piece = None                  # a test's action in the middle of a push (after the first piece)
        self.lsn = None
        self.ticking = False
        for a in own:
            mu.hook_add(UC_HOOK_CODE, self.hook, begin=a, end=a)
        mu.hook_add(UC_HOOK_MEM_WRITE, self.hold_write, begin=self.hold_addr, end=self.hold_addr + 3)
        mu.hook_add(UC_HOOK_MEM_WRITE, self.cap_write, begin=RC_DSP1 + 4, end=RC_DSP1 + 7)
        mu.hook_add(UC_HOOK_MEM_WRITE, self.cap0_write, begin=RC0 + 4, end=RC0 + 7)
        self.blocks = 0
        mu.hook_add(UC_HOOK_BLOCK, self.block, begin=afb_base(), end=afb_base() + len(self.module))

    # ---- memory helpers
    def r(self, reg):
        return self.mu.reg_read(reg)

    def u32(self, a):
        return struct.unpack("<I", bytes(self.mu.mem_read(a, 4)))[0]

    def w32(self, a, v):
        self.mu.mem_write(a, struct.pack("<I", v & M32))

    def sb(self, off):
        return self.u32(SB + off)

    def sb_w(self, off, v):
        self.w32(SB + off, v)

    def set_record(self, b, pid):
        self.mu.mem_write(FR.REC0 + b * FR.REC_SIZE + FR.REC_PID, struct.pack("<i", pid))

    @staticmethod
    def a2_entries():
        out, off = [], 0
        for k in range(851):
            size = 0xC00 if k < 850 else 0x2874AF - off
            out.append((off, size))
            off += size
        return out

    def set_entries(self, ents, rec=RC_DSP1):
        for k, (o, s) in enumerate(ents):
            self.mu.mem_write(rec + 0xC + 16 * k, struct.pack("<4I", k + 2, k + 2, o, s))
        self.w32(rec + 0x500C, len(ents))

    def hold(self):
        return self.u32(self.hold_addr)

    def cap(self):
        return self.u32(RC_DSP1 + 4)

    def mrg(self):
        return words(bytes(self.mu.mem_read(MRGBUF, TBL_BYTES)))

    # ---- hooks
    def block(self, uc, addr, size, _):
        self.blocks += 1

    def hold_write(self, uc, access, addr, size, value, _):
        pc = self.r(UC_ARM_REG_PC)
        who = "lock" if lock_args()[0] <= pc < lock_args()[0] + len(self.lock_code) else "afb"
        self.log.append(("hold", value, who, self.ntick))

    def cap_write(self, uc, access, addr, size, value, _):
        held = self.mutex[RC_MUTEX] > 0 if self.floor is None else None
        self.log.append(("capw", value, self.ntick, held))

    def cap0_write(self, uc, access, addr, size, value, _):
        self.log.append(("capw0", value, self.ntick, self.mutex[RC0 + 0x5014] > 0))

    def ret(self, val=None):
        if val is not None:
            self.mu.reg_write(UC_ARM_REG_R0, val & M32)
        self.mu.reg_write(UC_ARM_REG_PC, self.r(UC_ARM_REG_LR))

    def hook(self, uc, addr, size, _):
        name = ADDR.get(addr)
        if not name:
            return
        a0, a1, a2, a3 = (self.r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        if name == "CALLER":
            uc.emu_stop()
            return
        if name not in ("PIECE_RET", "NOTICE_RET"):
            self.calls[("H3 " if self.in_follow else "") + name] += 1     # AFB's own calls vs the lock's H3
            if not self.in_follow:
                assert self.r(UC_ARM_REG_SP) % 8 == 0, f"stack not 8-byte aligned at {name}"
        if name == "TRYLOCK":
            self.trylock(a0)
        elif name == "MUNLOCK":
            self.munlock(a0)
        elif name in ("LOCK", "UNLOCK"):
            raise AssertionError("a blocking core lock")
        elif name == "READY":
            self.ret(1)
        elif name == "PRESET_OBJ":
            self.ret(self.preset)
        elif name == "BLOCK_DESC":
            assert self.mutex[CORE_MUTEX] > 0, "a block descriptor read without the core mutex"
            assert a0 == self.preset, hex(a0)
            pid = self.pblocks.get(a1, -1)   # an empty slot: 0 with the id -1 (the unit, 2026-12-18 probe)
            uc.mem_write(a2, struct.pack("<IB", (pid & 0xFFFFFF) << 8, (pid >> 24) & 0xFF))
            self.ret(0)
        elif name == "EMMC_READ":
            assert self.mutex[CARD_MUTEX] > 0, "card read without the card mutex"
            self.log.append(("emmc", a1, a2, self.ntick))
            if self.emmc_fail:
                self.emmc_fail -= 1
                self.ret(-5)
                return
            for k in range(a2):
                uc.mem_write(a0 + 512 * k, self.card.get(a1 + k, bytes(512)))
            self.ret(0)
        elif name == "USEC":
            self.clock += 1000
            self.ret(self.clock)
        elif name == "UI_ADD":
            name_b = bytes(uc.mem_read(a1, 12)).split(b"\0")[0]
            self.lsn = (a0, name_b, self.u32(a0 + 8), bytes(uc.mem_read(a0 + 0x10, 1))[0])
            self.ret(0)
        elif name == "POST":                            # the event queue copies the record in the call
            self.posts.append((self.ntick, bytes(uc.mem_read(a0, 0xA8))))
            self.log.append(("post", self.ntick, self.st()))
            if self.post_lands:
                self.set_record(16, ENGINE)
            for x in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3):
                uc.reg_write(x, 0xDEADBEEF)
            self.ret(0)
        elif name == "DSP_HOLD":
            assert a0 == CTX1 or (self.lite and a0 == CTX0), hex(a0)
            self.log.append(("cork", a1, self.ntick) if a0 == CTX1 else ("cork0", a1, self.ntick))
            self.ret(0)
        elif name == "MSG11":
            self.msg11(a0, a1, a2, a3)
        elif name == "PIECE_RET":
            self.piece_done(a0)
        elif name == "GET_PARAM":
            if not self.in_follow:
                assert self.mutex[CORE_MUTEX] > 0, "param_read without the core mutex"
                self.log.append(("afbgetm", self.ntick, a1))
            m = self.models.get(a1)
            if m is None:
                self.ret(-3)
                return
            uc.mem_write(a3, bytes([2, m, 0, 0, 0, 0, 0, 0]))
            self.ret(0)
        elif name == "SET_PARAM":
            if not self.in_follow:
                assert self.mutex[CORE_MUTEX] > 0, "setParam without the core mutex"
            v = bytes(uc.mem_read(a3, 2))
            assert v[0] == 2, v
            who = "lock" if self.in_follow else "afb"
            self.log.append(("set", a1, v[1], who, self.ntick))
            if self.setp_fail and who == "afb":
                self.setp_fail -= 1
                self.ret(-0x133)
                return
            self.models[a1] = v[1]
            if self.sync_notice and not self.in_follow and a1 in (POS1, POS_ENG):
                self.enter_follow(a1, LR=self.r(UC_ARM_REG_LR), result=0)
                return
            self.ret(0)
        elif name == "NOTICE_RET":
            lr, result, r6 = self.saved
            self.in_follow, self.saved = False, None
            uc.reg_write(UC_ARM_REG_R6, r6)
            uc.reg_write(UC_ARM_REG_R0, result)
            uc.reg_write(UC_ARM_REG_PC, lr)
        elif name == "FN_READ":
            self.log.append(("store_read", a0, self.ntick))
            assert a1 == CAPBUF and a2 == A.RAW_BYTES, (hex(a1), a2)
            if self.store_busy:
                self.store_busy -= 1
                self.ret(-64)
                return
            v = self.store.get(a0, -60)
            if isinstance(v, int):
                self.ret(v)
                return
            uc.mem_write(a1, v)
            self.ret(len(v))
        elif name == "FN_LITE":
            self.log.append(("lite_read", a0, self.ntick))
            assert a1 == A.LBUF, hex(a1)
            if self.lite_busy:
                self.lite_busy -= 1
                self.ret(-64)
                return
            v = self.lite_store.get(a0, -60)
            if isinstance(v, int):
                self.ret(v)
                return
            data, kind = v
            uc.mem_write(a1, data)
            self.mu.reg_write(UC_ARM_REG_R1, kind)
            self.ret(len(data))
        elif name == "FN_IDLE":
            v = self.idle_ret(a0)
            self.log.append(("idle", a0, self.ntick, self.st(), v))
            self.ret(v)
        else:
            raise AssertionError(f"unexpected stub {name}")

    def trylock(self, a0):
        if a0 in self.busy:
            self.ret(-1)
        else:
            self.mutex[a0] += 1
            self.taken[a0] += 1
            self.ret(0)

    def munlock(self, a0):
        assert self.mutex[a0] > 0, f"unlock of {a0:#x} not held"
        self.mutex[a0] -= 1
        self.ret(0)

    def enter_follow(self, pos, LR, result):
        """The lock's 0x1406 rule (H3) for a Model notice at pos, entered now (continuation: back to LR)."""
        self.saved = (LR, result, self.r(UC_ARM_REG_R6))
        self.in_follow = True
        self.mu.reg_write(UC_ARM_REG_R6, pos)
        self.mu.reg_write(UC_ARM_REG_LR, STUB["NOTICE_RET"] | 1)
        self.mu.reg_write(UC_ARM_REG_PC, self.ll["follow"] | 1)

    def msg11(self, client, hdr, stream, nbytes):
        sp = self.r(UC_ARM_REG_SP)
        token = struct.unpack("<i", bytes(self.mu.mem_read(sp, 4)))[0]
        h = struct.unpack("<3I", bytes(self.mu.mem_read(hdr, 12)))
        dsp = CTX_DSP.get(client - 0x10)
        self.log.append(("msg", h, token, nbytes, self.ntick) if dsp == 1 else ("msg0", h, token, nbytes, self.ntick))
        assert client == CTX1 + 0x10 or (self.lite and client == CTX0 + 0x10), hex(client)
        assert self.mutex[CORE_MUTEX] > 0, "the push without the core mutex (stock uploads under dsp_model_lock)"
        vt = self.u32(stream)
        read = self.u32(vt)
        self.stream = dict(obj=stream, read=read, left=nbytes, total=nbytes, out=bytearray(), pieces=[], hdr=h,
                           lr=self.r(UC_ARM_REG_LR), sp=sp, token=token, dsp=dsp)
        self.mu.reg_write(UC_ARM_REG_SP, sp - 0x220)        # the piece buffer on the stack, as sendStream's
        self.next_piece()

    def next_piece(self):
        s = self.stream
        n = min(s["left"], 0x200)
        s["n"] = n
        buf = s["sp"] - 0x200
        s["buf"] = buf
        self.mu.reg_write(UC_ARM_REG_R0, s["obj"])
        self.mu.reg_write(UC_ARM_REG_R1, buf)
        self.mu.reg_write(UC_ARM_REG_R2, n)
        self.mu.reg_write(UC_ARM_REG_LR, STUB["PIECE_RET"] | 1)
        self.mu.reg_write(UC_ARM_REG_PC, s["read"])

    def piece_done(self, got):
        s = self.stream
        result = None
        if got != s["n"]:
            result = -41                                   # sendStream: a short read
        else:
            s["out"] += bytes(self.mu.mem_read(s["buf"], got))
            s["pieces"].append(got)
            s["left"] -= got
            if len(s["pieces"]) == 1 and self.on_piece:
                self.on_piece(self)
            if s["left"]:
                self.next_piece()
                return
            result = self.msg_result.pop(0) if self.msg_result else 0
            h = s["hdr"]
            if result >= 0 and h[1] + h[2] <= 0x400000 and 4 * h[2] == s["total"]:
                w = words(bytes(s["out"]))
                if s["dsp"] == 1 and h[1] == A.RESERVE_OFFSET:
                    self.reserve = w                           # DSP 1 keeps the payload at DM 0xEE64FC + offset
                for j, v in enumerate(w):
                    self.pool[s["dsp"]][h[1] + j] = v
        self.pushes.append(dict(hdr=s["hdr"], pieces=s["pieces"], data=bytes(s["out"]), token=s["token"],
                                result=result, tick=self.ntick, dsp=s["dsp"],
                                rcheld=self.mutex[(RC0 if s["dsp"] == 0 else RC_DSP1) + 0x5014] > 0))
        self.mu.reg_write(UC_ARM_REG_SP, s["sp"])
        self.mu.reg_write(UC_ARM_REG_R0, result & M32)
        self.mu.reg_write(UC_ARM_REG_PC, s["lr"])
        self.stream = None

    # ---- calls
    def call(self, va, *args, r6=None):
        for i, a in enumerate(args):
            self.mu.reg_write([UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3][i], a)
        for reg in SAVED:
            self.mu.reg_write(reg, 0xA5A5A5A5)
        if r6 is not None:
            self.mu.reg_write(UC_ARM_REG_R6, r6)
        self.mu.reg_write(UC_ARM_REG_SP, SP0)
        self.mu.reg_write(UC_ARM_REG_LR, STUB["CALLER"] | 1)
        self.mu.emu_start(va | 1, 0, count=20_000_000)
        assert self.r(UC_ARM_REG_PC) & ~1 == STUB["CALLER"], hex(self.r(UC_ARM_REG_PC))
        assert self.r(UC_ARM_REG_SP) == SP0, "stack not balanced"
        if r6 is None:
            assert all(self.r(reg) == 0xA5A5A5A5 for reg in SAVED), "callee-saved register clobbered"
        return self.r(UC_ARM_REG_R0)

    def init(self):
        r = self.call(afb_base() + self.syms["afb_init"])
        assert r == 0
        return r

    def tick(self):
        self.ntick += 1
        self.clock += 10000                                 # (us: the UI tick)
        if self.floor is not None:
            self.floor.us += self.floor_tick_us
        self.log.append(("tick", self.ntick))
        before = collections.Counter(self.calls)
        self.blocks = 0
        self.ticking = True
        try:
            self.call(afb_base() + self.syms["afb_tick"], 3, 0)
        finally:
            self.ticking = False
        assert not +self.mutex, f"a mutex left held after tick {self.ntick}: {dict(+self.mutex)}"
        if self.floor is not None:
            assert self.floor.card_held == 0 and self.floor.ir_held == 0, "the card mutex / IR mutex A left held"
        self.last_calls = self.calls - before
        return self.last_calls

    def follow(self, pos):
        """A Model notice at pos delivered to the lock's H3 (as WRAP2's rules would, between ticks)."""
        self.in_follow = True
        try:
            self.call(self.ll["follow"], r6=pos)
        finally:
            self.in_follow = False

    def st(self):
        return self.u32(afb_base() + self.syms["afb_data"])

    def d(self, off):
        return self.u32(afb_base() + self.syms["afb_data"] + off)

    def run(self, n):
        for _ in range(n):
            self.tick()

    def run_until(self, pred, limit=400):
        for _ in range(limit):
            if pred(self):
                return True
            self.tick()
        return pred(self)

    def settled(self):
        return self.st() == 4 and self.sb(0x28) == 1 and self.u32(afb_base() + self.syms["afb_data"] + 0x0C) != M32

    def want_done(self):
        return self.u32(afb_base() + self.syms["afb_data"] + 0x0C)

    def events(self, *kinds):
        return [e for e in self.log if e[0] in kinds]


def started(rig=None, sel=None, store=None, run=True, **kw):
    """A rig after afb_init, the app started, SEL set; run until the first cycle is served."""
    rig = rig or Rig(**kw)
    rig.init()
    if store:
        rig.store.update(store)
    if sel is not None:
        rig.sb_w(0x0C, sel)
    rig.mu.mem_write(APP_STARTED, b"\x01")
    if run:
        assert rig.run_until(lambda r: r.settled() and r.want_done() == expected_want(r)), \
            f"not settled: stage {rig.st()}, state {rig.sb(0x28)}, reason {rig.sb(0x2C):#x}"
    return rig


BLANK_HAVE = 0x100                          # HAVE of a push of the image's blank table (WANT 0)


def expected_want(rig):
    """WANT: 0 the blank table (no state block, SEL 0 or out of range), 1..128 the stored number, 0xFF the staging."""
    if rig.sb(0x00) != 0x43364E46:
        return 0
    if rig.sb(0x10) == 1:
        return 0xFF
    s = rig.sb(0x0C)
    return s if NS.LO <= s <= NS.HI else 0


def have_of(want):
    return BLANK_HAVE if want == 0 else want


# ================================================================================================= tests
def test_init_registers_listener():
    rig = Rig()
    rig.init()
    lsn, name, handler, cls = rig.lsn
    assert name == b"nam_afb" and cls == 3, rig.lsn
    assert handler == (afb_base() + rig.syms["afb_tick"]) | 1
    assert lsn == afb_base() + rig.syms["afb_data"] + 0x50
    assert rig.st() == 0 and rig.hold() == 0
    for off in (0x28, 0x2C, 0x30, 0x34, 0x38, 0x3C, 0x40, 0x44):
        assert rig.sb(off) == 0, hex(off)


def test_boot_path():
    """Nothing before app-started: no stub call, no write to the cache record, the card or HOLD."""
    rig = Rig()
    rig.init()
    rig.log.clear()
    rig.calls.clear()
    for _ in range(50):
        c = rig.tick()
        assert not c, c
    assert rig.st() == 0 and rig.cap() == A.CAP_FULL and not rig.events("capw", "hold", "emmc")
    rig.mu.mem_write(APP_STARTED, b"\x01")
    rig.tick()                                          # the cap, in the first tick after app-started
    assert rig.cap() == A.RESERVE_OFFSET and rig.sb(0x30) == A.RESERVE_OFFSET
    n = 0
    while rig.st() == 2:                                # the template: 16 sectors a tick
        rig.tick()
        n += 1
    emmc = rig.events("emmc")
    assert [e[2] for e in emmc] == [16] * 6 + [10] and n == 7, emmc
    assert [e[1] for e in emmc] == [A.TPL_SECTOR + 16 * k for k in range(7)]
    rig.tick()                                          # the check
    assert rig.sb(0x28) == 1 and rig.sb(0x34) == 1 and rig.st() == 4
    assert rig.run_until(lambda r: r.want_done() == 0)
    assert rig.reserve == rig.template and rig.sb(0x38) == BLANK_HAVE and len(rig.pushes) == 1


def test_merge_capture():
    raw = capture_raw()
    rig = started(sel=1, store={1: raw})                # number 1: a stored capture (not the blank table)
    want = merged(raw)
    assert rig.reserve == want, "the pushed table != nam_full_raw.merge(template, the capture)"
    assert rig.reserve == merged(raw, tab()["builtin"])
    assert rig.sb(0x38) == 1 and rig.sb(0x2C) == 0 and rig.want_done() == 1
    assert rig.events("store_read")[-1][1] == 1


def test_rest_values():
    """The table's history is the capture's resting state: a2_ref's model, run on silence from it, does not move; and from an
    all-zero history (the converter's own patterns) it does, which was the pop of a model change."""
    import a2_ref
    rng = random.Random(11)
    w = [rng.gauss(0, .16) for _ in range(R.N_WEIGHTS)]
    raw = raw_of_table(R._table(w))
    rig = started(sel=1, store={1: raw})
    got, model = rig.reserve, a2_ref.A2(w, 8, np.float64)
    assert rig.sb(0x38) == 1 and rig.sb(0x2C) == 0 and got[2] == sum(got[3:]) & M32
    _, head, layers = tab()["rest"]
    offset, hist = np.zeros(8), []                  # a ring holds its input less the 1x1 biases before it
    for l, (_, _, _, pat) in enumerate(layers):
        hist.append(np.tile(floats(got[pat:pat + 8]) + offset, (model.lookback(l), 1)))
        offset = offset + model.l1x1_b[l]
    still, _ = model.run(np.zeros(40), (hist, np.tile(floats(got[head:head + 8]), (15, 1))))
    moving, _ = model.run(np.zeros(400))
    scale = np.abs(moving).max()
    assert np.ptp(still) < 1e-4 * scale and np.ptp(moving) > 1e-1 * scale, (np.ptp(still), np.ptp(moving), scale)
    came = R.merge(R.template(), raw)
    changed = {p for p in range(3, len(got)) if got[p] != came[p]}
    assert changed <= {p + k for p in [head] + [x[3] for x in layers] for k in range(8)}, "only the patterns change"


def test_rest_values_too_large():
    """A capture whose resting values run away: those words stay as they came, nothing not finite is pushed."""
    rng = random.Random(12)
    raw = raw_of_table(R._table([rng.uniform(-3, 3) for _ in range(R.N_WEIGHTS)]))
    rig = started(sel=1, store={1: raw})
    came, (_, head, layers) = R.merge(R.template(), raw), tab()["rest"]
    kept = 0
    for p in [head] + [x[3] for x in layers]:
        for q in range(p, p + 8):
            assert rig.reserve[q] == came[q] or abs(floats([rig.reserve[q]])[0]) < 65536
            kept += rig.reserve[q] == came[q]
    assert kept > 8 and rig.reserve == merged(raw)


def test_merge_random():
    for seed in (1, 2, 3):
        raw = random_raw(seed)
        rig = started(sel=20 + seed, store={20 + seed: raw})
        assert rig.reserve == merged(raw), seed
        assert rig.sb(0x38) == 20 + seed and rig.sb(0x2C) == 0


def _bad(raw, change):
    w = words(raw)
    change(w)
    return struct.pack("<%dI" % len(w), *w)


def test_resum_and_rolling_checks():
    """W[2] (kept from the host), the 30 rolling sums, S_WSUM_REF: a mismatch pushes the built-in."""
    raw = capture_raw()
    nf = R.N_FLOATS
    t = tab()
    vm = R.value_map()
    ints = vm.ints                                      # [2, 30 references, S_WSUM_REF] in table order
    ref0 = ints.index(t["roll"][0][2])
    roll0_raw = vm.floats.index(t["roll"][0][0])        # the raw index of rolling run 0's first word

    def w2_only(w):
        w[nf] = (w[nf] + 1) & M32

    def float_and_w2(w):                                # a weight changed, W[2] re-summed: the rolling check
        w[roll0_raw] = (w[roll0_raw] + 1) & M32
        w[nf] = (w[nf] + 1) & M32

    def ref_and_w2(w):                                  # a reference changed, W[2] re-summed
        w[nf + ref0] = (w[nf + ref0] + 1) & M32
        w[nf] = (w[nf] + 1) & M32

    def wsum_and_w2(w):
        w[nf + 31] = (w[nf + 31] + 1) & M32
        w[nf] = (w[nf] + 1) & M32

    for change, reason in ((w2_only, 0x202), (float_and_w2, 0x203), (ref_and_w2, 0x203), (wsum_and_w2, 0x204)):
        rig = started(sel=9, store={9: _bad(raw, change)})
        assert rig.sb(0x2C) == reason, (change.__name__, hex(rig.sb(0x2C)))
        assert rig.reserve == rig.template and rig.sb(0x38) == BLANK_HAVE, change.__name__
    rig = started(sel=9, store={9: raw[:-4]})           # a short payload from the store
    assert rig.sb(0x2C) == 0x201 and rig.reserve == rig.template


def test_stream_pieces():
    rig = started(sel=8, store={8: capture_raw()})
    p = rig.pushes[-1]
    assert p["pieces"] == [0x200] * 105 + [0xDC], p["pieces"][-3:]
    assert p["hdr"] == (A.KEY, A.RESERVE_OFFSET, A.TABLE_WORDS) and p["token"] == -2
    assert p["hdr"][1] + p["hdr"][2] <= 0x400000 and A.RESERVE_OFFSET + A.TABLE_WORDS <= 0x3FCB00 + A.RESERVE_WORDS
    ev = [e for e in rig.log if e[0] in ("cork", "msg")]
    assert [e[:2] for e in ev[-3:]] == [("cork", 1), ("msg", p["hdr"]), ("cork", 0)], ev[-3:]


def test_cap_refusal():
    ents = Rig.a2_entries()
    o, s = ents[-1]
    for end, capped in ((0x3FCB00, True), (0x3FCB01, False)):
        e = ents[:-1] + [(o, end - o)]
        rig = Rig(entries=e)
        rig.init()
        rig.mu.mem_write(APP_STARTED, b"\x01")
        rig.run(200)
        if capped:
            assert rig.cap() == A.RESERVE_OFFSET and rig.sb(0x28) == 1, hex(end)
        else:
            assert rig.cap() == A.CAP_FULL and rig.sb(0x28) == 2 and rig.sb(0x2C) == 2 and not rig.pushes
            assert not rig.events("capw") and rig.st() == 12
    # an entry past the record's count is not looked at; a count above the room is refused
    rig = Rig(entries=ents)
    rig.w32(RC_DSP1 + 0x500C, 0x401)
    started(rig, run=False).run(20)
    assert rig.sb(0x28) == 2 and rig.sb(0x2C) == 2 and rig.cap() == A.CAP_FULL
    # the capacity word: anything but 0x400000 (0: wait) is refused
    rig = Rig(cap=0x3FFFFF)
    started(rig, run=False).run(20)
    assert rig.sb(0x28) == 2 and rig.sb(0x2C) == 1 and rig.cap() == 0x3FFFFF
    rig = Rig(cap=0)
    started(rig, run=False).run(20)
    assert rig.sb(0x28) == 0 and rig.st() == 1 and not rig.pushes
    rig.w32(RC_DSP1 + 4, A.CAP_FULL)
    assert rig.run_until(lambda r: r.settled())
    # an entry appended between the check and the cap: restored, off
    rig = Rig(entries=ents)
    started(rig, run=False)
    late = [True]

    def appended(uc, access, addr, size, value, _):
        if value == A.RESERVE_OFFSET and late[0]:
            late[0] = False
            rig.set_entries(ents + [(0x2874AF, 0x3FCB00 - 0x2874AF + 1)])
    rig.mu.hook_add(UC_HOOK_MEM_WRITE, appended, begin=RC_DSP1 + 4, end=RC_DSP1 + 7)
    rig.run(5)
    assert rig.cap() == A.CAP_FULL and rig.sb(0x28) == 2 and rig.sb(0x2C) == 2


def _order(rig, since):
    return [e for e in rig.log[since:] if e[0] in ("tick", "hold", "set", "cork", "msg")]


def test_order_hold_standby_tick_push_map():
    rig = started()                                     # the boot cycle (built-in) served, engine on 4
    since = len(rig.log)
    rig.sb_w(0x0C, 8)
    rig.store[8] = capture_raw()
    assert rig.run_until(lambda r: r.want_done() == 8)
    ev = [e for e in _order(rig, since) if e[0] != "tick" or True]
    seq = []
    for e in ev:
        if e[0] == "hold" and e[2] == "afb":
            seq.append(("HOLD", e[1], e[3]))
        elif e[0] == "set" and e[3] == "afb" and e[1] == POS_ENG:
            seq.append(("SETM", e[2], e[4]))
        elif e[0] == "msg":
            seq.append(("PUSH", e[4]))
        elif e[0] == "set" and e[3] == "lock":
            seq.append(("H3", e[1], e[2], e[4]))
    kinds = [s[:2] if s[0] != "PUSH" else ("PUSH",) for s in seq]
    assert kinds == [("PUSH",), ("HOLD", 1), ("SETM", 3), ("HOLD", 0), ("SETM", 4)], seq
    t_push, t_hold, t_set3, t_clear, t_map = seq[0][1], seq[1][2], seq[2][2], seq[3][2], seq[4][2]
    assert t_hold == t_set3 == t_push + 1, seq                     # the table is sent while the engine still plays
    assert t_clear == t_map == t_set3 + 1, seq                     # one tick of standby: it starts again from the table
    assert rig.models[POS_ENG] == 4 and rig.hold() == 0 and rig.sb(0x38) == 8
    assert rig.events("cork")[-2:] == [("cork", 1, t_push), ("cork", 0, t_push)]


def test_no_push_on_model6():
    rig = started()
    n = len(rig.pushes)
    for m in (6, 4, 6, 4, 6):                           # reads: path 1 4 -> 6 -> 4 ... (H3 maps the engine)
        rig.models[POS1] = m
        rig.follow(POS1)
        assert rig.models[POS_ENG] == gmap(m)
        rig.run(30)
        assert len(rig.pushes) == n, "a push without a WANT change"
    assert rig.models[POS1] == 6 and rig.models[POS_ENG] == 3
    rig.sb_w(0x0C, 8)                                   # a SELECT while path 1 sits on 6: one push, engine stays 3
    rig.store[8] = capture_raw()
    assert rig.run_until(lambda r: r.want_done() == 8)
    assert len(rig.pushes) == n + 1 and rig.models[POS_ENG] == 3 and rig.hold() == 0
    rig.run(50)
    assert len(rig.pushes) == n + 1


def test_no_engine_no_push():
    rig = Rig()
    rig.set_record(16, -1)                              # DSP 1 holds no engine (no Full preset)
    started(rig, run=False)
    rig.run(100)
    assert rig.sb(0x28) == 1 and not rig.pushes and rig.calls["SET_PARAM"] == 0
    assert rig.taken[CORE_MUTEX] == 0                   # no core probe without the engine (static census only)
    rig.set_record(16, ENGINE)                          # the Full preset loads
    assert rig.run_until(lambda r: r.want_done() == 0)
    assert len(rig.pushes) == 1 and rig.models[POS_ENG] == 4
    # a user's engine (adopted, or on a Model H3 never sets): never pushed / bounced
    rig = Rig()
    rig.mu.mem_write(shadow(), struct.pack("<I", FR.SHADOW_TAG << 16 | 0x0100 | POS1))
    started(rig, run=False).run(150)
    assert not rig.pushes and not [e for e in rig.events("set") if e[3] == "afb"]
    rig = Rig()
    rig.models[POS_ENG] = 6
    started(rig, run=False).run(150)
    assert not rig.pushes and not [e for e in rig.events("set") if e[3] == "afb"]


def test_fallbacks():
    for code in (-60, -61, -62, -63, -65):              # empty, damaged, needs-fix, foreign, not mounted
        rig = started(sel=8, store={8: code})
        assert rig.reserve == rig.template and rig.sb(0x38) == BLANK_HAVE and rig.sb(0x2C) == 0x100 - code, code
        assert rig.want_done() == 8
        n = len(rig.pushes)
        rig.run(30)
        assert len(rig.pushes) == n and len(rig.events("store_read")) == 1, "the card read again"
    rig = Rig()                                         # no store state block (NAM_AFB without the store): blank
    rig.mu.mem_write(SB, bytes(16))
    rig.sb_w(0x0C, 8)
    started(rig)
    assert rig.reserve == rig.template and not rig.events("store_read")
    rig = Rig()                                         # the 0xAAAAAAAA residue: no MAGIC, nothing trusted
    rig.mu.mem_write(SB, b"\xaa" * 0x100)
    started(rig)
    assert rig.reserve == rig.template and not rig.events("store_read") and rig.sb(0x38) == BLANK_HAVE
    rig = Rig()                                         # FN_READ 0
    rig.sb_w(0x24, 0)
    started(rig, sel=8)
    assert rig.reserve == rig.template and rig.sb(0x2C) == 0x300
    rig = Rig()                                         # staging: SEL_STAGED with / without STAGED_LEN
    rig.sb_w(0x10, 1)
    started(rig, store={0xFF: random_raw(5)})
    assert rig.reserve == rig.template and rig.sb(0x2C) == 0x301 and rig.sb(0x38) == BLANK_HAVE
    rig.sb_w(0x0C, 9)                                   # SEL_STAGED wins over SEL: nothing new (still 0xff)
    rig.run(20)
    assert rig.want_done() == 0xFF and len(rig.pushes) == 1
    rig.sb_w(0x10, 0)                                   # back to SEL (9: empty, the blank table)
    assert rig.run_until(lambda r: r.want_done() == 9)
    rig.sb_w(0x14, A.RAW_BYTES)                         # PUT / COMMIT filled the staging; SELECT_STAGED
    rig.sb_w(0x10, 1)
    assert rig.run_until(lambda r: r.want_done() == 0xFF)
    assert rig.reserve == merged(random_raw(5)) and rig.sb(0x38) == 0xFF
    assert rig.events("store_read")[-1][1] == 0xFF


def test_template_bad_off():
    base = tab()["builtin"]

    def bad(i, v):
        t = list(base)
        t[i] = v
        return t
    cases = ((bad(0, 0x31), 4), (bad(1, 13493), 5), (bad(100, (base[100] + 1) & M32), 6),
             (bad(2, (base[2] + 1) & M32), 6))
    t = list(base)                                      # the sum kept, the hash differs: two words swapped
    t[100], t[101] = t[101], t[100]
    assert t != base and (sum(t[3:]) & M32) == t[2]
    cases += ((t, 7),)
    for tpl, reason in cases:
        rig = Rig(template=tpl)
        started(rig, run=False).run(60)
        assert rig.sb(0x28) == 2 and rig.sb(0x2C) == reason and rig.sb(0x34) == 0, (reason, hex(rig.sb(0x2C)))
        assert not rig.pushes and rig.calls["SET_PARAM"] == 0 and rig.hold() == 0
    rig = Rig()                                         # the card read fails 3 times: off
    rig.emmc_fail = 3
    started(rig, run=False).run(20)
    assert rig.sb(0x28) == 2 and rig.sb(0x2C) == 3 and not rig.pushes
    rig = Rig()                                         # twice: read again, on
    rig.emmc_fail = 2
    started(rig)
    assert rig.reserve == rig.template


def test_trylock_busy_next_tick():
    rig = Rig()                                         # the card busy: the template waits, no read
    rig.busy.add(CARD_MUTEX)
    started(rig, run=False).run(10)
    assert rig.st() == 2 and not rig.events("emmc")
    rig.busy.clear()
    assert rig.run_until(lambda r: r.settled())
    rig = started()                                     # IR mutex A busy inside store_read_capture: -64, next tick
    rig.store[8] = capture_raw()
    rig.store_busy = 3
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.want_done() == 8)
    reads = rig.events("store_read")
    assert len(reads) == 4 and len({e[2] for e in reads}) == 4, reads      # one call a tick
    assert rig.reserve == merged(capture_raw())
    rig.busy.add(CORE_MUTEX)                            # the core busy: no probe, no HOLD, no setParam
    rig.sb_w(0x0C, 9)
    rig.store[9] = random_raw(1)
    n = len(rig.events("set"))
    rig.run(30)
    assert rig.want_done() == 8 and len(rig.events("set")) == n and rig.hold() == 0
    rig.busy.clear()
    assert rig.run_until(lambda r: r.want_done() == 9)
    # core busy in the middle of a cycle (HOLD set): MAP waits, HOLD stays until it can finish
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.st() == 10)
    rig.busy.add(CORE_MUTEX)
    rig.run(10)
    assert rig.st() == 10 and rig.hold() == 1 and rig.models[POS_ENG] == 3
    rig.busy.clear()
    assert rig.run_until(lambda r: r.want_done() == 8)
    assert rig.hold() == 0 and rig.models[POS_ENG] == 4
    # the core busy at the push (a preset load holds it): the push waits, the engine plays on
    rig.sb_w(0x0C, 9)
    assert rig.run_until(lambda r: r.st() == 7)
    rig.busy.add(CORE_MUTEX)
    n = len(rig.pushes)
    rig.run(10)
    assert rig.st() == 7 and len(rig.pushes) == n and rig.hold() == 0 and rig.models[POS_ENG] == 4
    rig.busy.clear()
    assert rig.run_until(lambda r: r.want_done() == 9)
    assert rig.hold() == 0 and rig.models[POS_ENG] == 4 and len(rig.pushes) == n + 1
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.want_done() == 8)
    # the core state not ready / busy byte set: the same as busy
    rig.mu.mem_write(BUSY, b"\x01")
    rig.sb_w(0x0C, 9)
    rig.run(20)
    assert rig.want_done() == 8
    rig.mu.mem_write(BUSY, b"\x00")
    assert rig.run_until(lambda r: r.want_done() == 9)


def test_cache_reset_repush():
    rig = started(sel=8, store={8: capture_raw()})
    n = len(rig.pushes)
    rig.reserve = None
    rig.w32(RC_DSP1 + 4, 0)                                 # the bring-up reset: count 0, capacity 0 for a moment
    rig.set_entries([])
    rig.mu.mem_write(RC_DSP1 + 0x5010, b"\x00")
    rig.run(5)
    assert rig.sb(0x38) == 0 and len(rig.pushes) == n
    rig.w32(RC_DSP1 + 4, A.CAP_FULL)                        # the DSP's reply
    rig.mu.mem_write(RC_DSP1 + 0x5010, b"\x01")
    rig.tick()
    assert rig.cap() == A.RESERVE_OFFSET
    assert rig.run_until(lambda r: r.want_done() == 8)
    assert len(rig.pushes) == n + 1 and rig.reserve == merged(capture_raw()) and rig.sb(0x38) == 8
    # a reset in the middle of a cycle (HOLD set, engine on standby): HOLD cleared, the cycle restarts
    rig.sb_w(0x0C, 9)
    rig.store[9] = random_raw(2)
    assert rig.run_until(lambda r: r.st() == 10)        # MAP
    assert rig.hold() == 1
    rig.w32(RC_DSP1 + 4, A.CAP_FULL)
    rig.tick()
    assert rig.hold() == 0 and rig.st() == 4 and rig.cap() == A.RESERVE_OFFSET
    assert rig.run_until(lambda r: r.want_done() == 9)
    assert rig.reserve == merged(random_raw(2)) and rig.models[POS_ENG] == 4


def test_bounded_per_tick():
    """Every tick of a full scenario: at most one stage's calls (one card read, one store read, one push, ...)."""
    rig = Rig()
    rig.init()
    rig.store[8] = capture_raw()
    rig.store_busy = 1
    rig.mu.mem_write(APP_STARTED, b"\x01")
    worst = collections.Counter()
    blocks = []
    for step in range(300):
        if step == 40:
            rig.sb_w(0x0C, 8)
        if step == 80:
            rig.models[POS1] = 6
            rig.follow(POS1)
        if step == 120:
            rig.sb_w(0x0C, 9)
            rig.store[9] = -61
        c = rig.tick()
        blocks.append(rig.blocks)
        for k, v in c.items():
            worst[k] = max(worst[k], v)
        assert c["MSG11"] + c["EMMC_READ"] + c["FN_READ"] <= 1, (step, c)
        assert c["SET_PARAM"] <= 1 and c["GET_PARAM"] <= 3 and c["TRYLOCK"] <= 1, (step, c)
    assert rig.want_done() == 9 and rig.models[POS_ENG] == 3
    assert worst["MSG11"] == 1 and worst["EMMC_READ"] == 1 and worst["FN_READ"] == 1, worst
    _CACHE["bounds"] = (dict(worst), max(blocks))


def test_push_during_preset_load():
    """Review Focus 4: a Model / preset change between HOLD and MAP ends with HAVE == WANT, the engine on
    map(path 1's Model), HOLD 0."""
    def check(rig, want):
        assert rig.run_until(lambda r: r.st() == 4 and r.want_done() == expected_want(r))
        assert rig.sb(0x38) == have_of(want) and want == expected_want(rig), (rig.sb(0x38), want)
        assert rig.models[POS_ENG] == gmap(rig.models[POS1]), (rig.models, gmap(rig.models[POS1]))
        assert rig.hold() == 0 and rig.reserve == (merged(rig.store[want]) if want != 0
                                                   else rig.template)

    # (a) path 1 4 -> 6 between HOLD and MAP (a preset load / a read): H3 under HOLD keeps 3; MAP reads 6 -> 3
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.st() == 10)
    rig.models[POS1] = 6
    rig.follow(POS1)
    assert rig.models[POS_ENG] == 3
    check(rig, 8)
    # (b) a preset load replaces the engine during the push: the new engine comes up on 4 (FN4's insert) and no H3
    # notice reaches it; HOLD stands it by, one tick, then map: INIT from the whole table
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)

    def new_engine(r):
        r.models[POS_ENG] = 4
    rig.on_piece = new_engine
    assert rig.run_until(lambda r: r.st() == 8)
    rig.on_piece = None
    since = len(rig.log)
    check(rig, 8)
    sets = [(e[2], e[4]) for e in rig.log[since:] if e[0] == "set" and e[3] == "afb"]
    assert [m for m, _ in sets] == [3, 4] and sets[1][1] > sets[0][1], sets
    # (b') the same with H3 delivering the insert's notice: no HOLD yet, so it maps the engine; HOLD stands it by
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)

    def new_engine_h3(r):
        r.models[POS_ENG] = 4
        r.pending = POS_ENG
    rig.on_piece = new_engine_h3
    rig.pending = None
    assert rig.run_until(lambda r: r.st() == 8)
    rig.on_piece = None
    rig.follow(rig.pending)
    assert rig.models[POS_ENG] == gmap(rig.models[POS1]) and rig.hold() == 0
    check(rig, 8)
    # (c) SEL changes between the merge and the push: the cycle ends with 8, the next brings 9
    rig = started()
    rig.store.update({8: capture_raw(), 9: random_raw(3)})
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.st() == 7)
    rig.sb_w(0x0C, 9)
    check(rig, 9)
    assert [p["tick"] for p in rig.pushes][-2] < [p["tick"] for p in rig.pushes][-1]
    # (d) the engine deleted during the push (the preset has no Full now): HOLD cleared, WANT served (the table is
    # whole); the next Full preset's engine INITs from it with no further push
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)

    def gone(r):
        r.set_record(16, -1)
        r.set_record(0, -1)
    rig.on_piece = gone
    assert rig.run_until(lambda r: r.st() == 4 and r.want_done() == 8)
    rig.on_piece = None
    n = len(rig.pushes)
    assert rig.hold() == 0 and rig.sb(0x38) == 8
    rig.set_record(16, ENGINE)
    rig.set_record(0, FULL)
    rig.models.update({POS1: 4, POS_ENG: 4})
    rig.run(30)
    assert len(rig.pushes) == n
    # (e) path 1 6 -> 4 during the push (H3 notice under HOLD: engine stays 3); MAP brings it to 4
    rig = started()
    rig.models[POS1] = 6
    rig.follow(POS1)
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)

    def to4(r):
        r.models[POS1] = 4
        r.pending = POS1
    rig.pending = None
    rig.on_piece = to4
    assert rig.run_until(lambda r: r.st() == 10)
    rig.on_piece = None
    rig.follow(rig.pending)
    assert rig.models[POS_ENG] == 3
    check(rig, 8)
    assert rig.models[POS_ENG] == 4


def gen_bump(rig, sel=None):
    """The store's side of SELECT / SELECT_STAGED / PUSH_FLIPPED / a COMMIT, REPLACE or DELETE touching SEL: GEN + 1."""
    if sel is not None:
        rig.sb_w(0x0C, sel)
    rig.sb_w(0x4C, rig.sb(0x4C) + 1)


def test_flip_req():
    """B3: a flipped push (one structure word) stays until GEN moves; the host's next SELECT brings the good push."""
    for sel, store in ((None, {}), (8, {8: capture_raw()})):
        rig = started(sel=sel, store=store)
        good = list(rig.reserve)
        src = rig.sb(0x38)
        n = len(rig.pushes)
        rig.sb_w(0x18, 1)                               # PUSH_FLIPPED: FLIP_REQ and GEN + 1
        gen_bump(rig)
        assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.st() == 4)
        fp = tab()["flip_pos"]
        want = list(good)
        want[fp] ^= 1
        assert words(rig.pushes[-1]["data"]) == want and rig.reserve == want
        assert rig.sb(0x18) == 0 and rig.sb(0x38) == src, (rig.sb(0x18), rig.sb(0x38), src)   # HAVE: the source
        assert words(bytes(rig.mu.mem_read(TPLBUF + A.TPL_OFF, TBL_BYTES))) == rig.template  # template pristine
        assert fp >= 3 and fp not in set(R.value_map().floats) | set(R.value_map().ints)
        rig.run(60)
        assert len(rig.pushes) == n + 1 and rig.reserve == want, "the flipped table must stay until GEN moves"
        gen_bump(rig, sel)                              # the host's next SELECT (the same index): the good push
        assert rig.run_until(lambda r: len(r.pushes) == n + 2 and r.st() == 4)
        assert rig.reserve == good and rig.sb(0x38) == src and rig.models[POS_ENG] == 4 and rig.hold() == 0
        rig.run(40)
        assert len(rig.pushes) == n + 2


def test_gen_repush():
    """GEN moved with WANT unchanged (a REPLACE of the selected index, a SELECT of the same index): one push; no
    re-push without a GEN change; a GEN change during a cycle: one more cycle after it."""
    rig = started(sel=8, store={8: capture_raw()})
    n = len(rig.pushes)
    rig.store[8] = random_raw(4)                        # the file under SEL changed, GEN not (yet): nothing
    rig.run(60)
    assert len(rig.pushes) == n and rig.reserve == merged(capture_raw())
    gen_bump(rig)                                       # the REPLACE's GEN
    assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.st() == 4)
    assert rig.reserve == merged(random_raw(4)) and rig.sb(0x38) == 8 and rig.want_done() == 8
    rig.run(60)
    assert len(rig.pushes) == n + 1, "a re-push without a GEN change"
    # GEN moves while a cycle runs (after its READ): this cycle ends, one more follows with the new capture
    rig.store[8] = random_raw(6)
    gen_bump(rig)
    assert rig.run_until(lambda r: r.st() == 7)         # PUSH stage of the cycle for random_raw(6)
    rig.store[8] = capture_raw()
    gen_bump(rig)
    assert rig.run_until(lambda r: len(r.pushes) == n + 3 and r.st() == 4)
    assert rig.reserve == merged(capture_raw()) and rig.hold() == 0 and rig.models[POS_ENG] == 4
    rig.run(60)
    assert len(rig.pushes) == n + 3
    # a SELECT that changes WANT and GEN together: one push
    rig.store[9] = random_raw(1)
    gen_bump(rig, 9)
    assert rig.run_until(lambda r: r.want_done() == 9 and r.st() == 4)
    rig.run(40)
    assert len(rig.pushes) == n + 4
    # GEN means nothing without the store's MAGIC
    rig = Rig()
    rig.mu.mem_write(SB, bytes(16))
    started(rig)
    n = len(rig.pushes)
    rig.sb_w(0x4C, 5)
    rig.run(60)
    assert len(rig.pushes) == n
    # the cache reset still re-pushes with GEN unchanged
    rig = started(sel=8, store={8: capture_raw()})
    n = len(rig.pushes)
    rig.w32(RC_DSP1 + 4, A.CAP_FULL)
    assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.st() == 4)


def test_retries_then_off():
    rig = started()
    rig.msg_result = [-4, -25, -41]                     # three send failures, then success
    rig.sb_w(0x0C, 8)
    rig.store[8] = capture_raw()
    assert rig.run_until(lambda r: r.want_done() == 8)
    assert rig.sb(0x28) == 1 and rig.sb(0x44) == 3 and rig.sb(0x38) == 8 and rig.hold() == 0
    rig.msg_result = [-4] * 4
    rig.sb_w(0x0C, 9)
    rig.store[9] = random_raw(1)
    rig.run(120)
    assert rig.sb(0x28) == 2 and rig.sb(0x2C) == 8 and rig.sb(0x44) == 7 and rig.hold() == 0 and rig.st() == 12
    assert rig.sb(0x38) == 0 and rig.models[POS_ENG] == 4 and rig.d(0x80) == 0, "the engine not restored at off"
    n = len(rig.pushes)
    rig.run(30)
    assert len(rig.pushes) == n
    rig = started()                                     # setParam refused at the standby: a failure, retried
    rig.setp_fail = 1
    rig.sb_w(0x0C, 8)
    rig.store[8] = capture_raw()
    assert rig.run_until(lambda r: r.want_done() == 8)
    assert rig.sb(0x44) == 1 and rig.sb(0x28) == 1 and rig.models[POS_ENG] == 4


def test_h3_hold():
    """The lock's H3: T = map(path 1's Model), T = 3 while HOLD is set (A4)."""
    rig = Rig()
    for hold, p1, eng, want in ((0, 4, 3, 4), (1, 4, 4, 3), (1, 4, 3, 3), (0, 6, 4, 3), (1, 5, 5, 3), (0, 5, 3, 5),
                                (1, 7, 4, 3), (0, 7, 3, 4)):
        rig.w32(rig.hold_addr, hold)
        rig.models.update({POS1: p1, POS_ENG: eng})
        rig.follow(POS1)
        assert rig.models[POS_ENG] == want, (hold, p1, eng, rig.models[POS_ENG])
        rig.models.update({POS1: p1, POS_ENG: eng})
        rig.follow(POS_ENG)
        assert rig.models[POS_ENG] == want, (hold, p1, eng, "engine notice")
    rig.w32(rig.hold_addr, 1)                           # a user's engine (6) is never rewritten, HOLD or not
    rig.models.update({POS1: 4, POS_ENG: 6})
    rig.follow(POS1)
    assert rig.models[POS_ENG] == 6


def test_lock_bytes_gated():
    """NAM_AFB off: the lock module is the plain one (0x684 B); on: HOLD is the pool's last word, the code from WRAP2 on
    moved by the watch's notice and H3's test. The HOLD-on module built here is the one in the release image's Entry 0
    at its json's LOCK base, and its labels are the json's."""
    off, ll0 = lock_module(hold=False)
    on, ll1 = lock_module(hold=True)
    assert len(off) == LOCK_SIZE and len(on) == LOCK_SIZE + HOLD_SIZE
    assert ll1["hold"] == lock_args()[0] + len(on) - 4 and "hold" not in ll0
    for k in ("g1n", "g1q", "g3", "g2", "g4", "g5", "pre2", "wrap2", "locked", "scan0", "cens1", "getm", "setm",
              "map"):
        assert ll0[k] == ll1[k], k
    assert ll0["sweep"] < ll1["sweep"] and ll0["follow"] < ll1["follow"]
    # apply_e0's switch: NAM_AFB read from the environment at call time
    saved = os.environ.get("NAM_AFB")
    try:
        os.environ.pop("NAM_AFB", None)
        import inspect
        assert "os.environ.get(\"NAM_AFB\") == \"1\"" in inspect.getsource(L.apply_e0)
    finally:
        if saved is not None:
            os.environ["NAM_AFB"] = saved
    import fn_release_image as RI
    import stage_main as sm
    im = sm.Image(RI.entry0())
    k = RI.lock()
    assert k.get("release") is True, "the release image's lock is not the release form (LOCK_DOC_RELEASE)"
    rel_on, ll2 = lock_module(hold=True, release=True)  # (same length and labels as the FN6c form)
    assert len(rel_on) == len(on) and ll2 == ll1
    assert im.rd(lock_args()[0], len(on)) == rel_on, "NAM_AFB on: not the image's lock module"
    assert k["end"] == lock_args()[0] + len(on) and all(k[n] == ll1[n] for n in ("hold", "scan0", "cens1", "getm",
                                                                                     "setm", "map", "follow")), \
        "the lock's labels differ from the image's json"
    A.check_stock(im)                                   # (and every firmware fact AFB relies on)


def test_template_from_image():
    """build(template=the image's table): the hash comes from those words; a table of another layout is refused."""
    t = tab()
    assert A.check_template(t["builtin"], t) == t["hash"]
    lock = lock_info(lock_module()[1])
    assert A.build(lock, tab=t, template=t["builtin"]) == afb_module()
    other = list(t["builtin"])
    fp = t["flip_pos"]                                  # a structure word changed, W[2] kept consistent
    other[fp] = (other[fp] + 1) & M32
    other[2] = (other[2] + 1) & M32
    try:
        A.check_template(other, t)
        raise RuntimeError("a template of another layout was accepted")
    except AssertionError as ex:
        assert "layout" in str(ex), ex


def test_unlock_word_not_hold():
    """HOLD is its own word: UNLOCK / LAST keep their roles (the pool order up to LAST is FN6b's)."""
    on, ll1 = lock_module(hold=True)
    assert ll1["unlock"] + 4 == ll1["last"] and ll1["last"] + 4 == ll1["hold"]
    assert struct.unpack_from("<I", on, ll1["hold"] - lock_args()[0])[0] == 0


def test_late_entry_off():
    """After the cap, every entry stock adds (or moves to the end) must end at or below 0x3FCB00; else AFB off
    (reason 10), no further push; the check runs under the record's mutex (busy: next tick, no push meanwhile)."""
    ents = Rig.a2_entries()
    end = 0x2874AF
    rig = started(sel=8, store={8: capture_raw(), 9: random_raw(1)})
    n = len(rig.pushes)
    rig.set_entries(ents + [(end, 0x3FCB00 - end)])            # a new entry ending exactly at 0x3FCB00: fine
    rig.run(5)
    assert rig.sb(0x28) == 1 and rig.d(0x74) == 852 and rig.d(0x78) == 0x3FCB00
    rig.sb_w(0x0C, 9)
    assert rig.run_until(lambda r: r.want_done() == 9 and r.st() == 4) and len(rig.pushes) == n + 1
    for case in ("append", "replace_last", "compaction"):
        rig = started(sel=8, store={8: capture_raw(), 9: random_raw(1)})
        n = len(rig.pushes)
        if case == "append":
            bad = ents + [(0x3FC000, 0x1000)]
        elif case == "replace_last":                            # count unchanged, the last entry new
            bad = ents[:-1] + [(ents[-1][0], 0x3FCB01 - ents[-1][0])]
        else:                                                   # count down by one, a moved entry ends too high
            bad = ents[:400] + [(0x3FCA00, 0x200)] + ents[402:]
        rig.set_entries(bad)
        rig.sb_w(0x0C, 9)
        rig.run(40)
        assert rig.st() == 12 and rig.sb(0x28) == 2 and rig.sb(0x2C) == 10, (case, rig.st(), hex(rig.sb(0x2C)))
        assert len(rig.pushes) == n and rig.hold() == 0 and rig.want_done() == 8, case
        assert rig.cap() == A.RESERVE_OFFSET, case                # the capacity stays (fail closed: no push)
    # the record's mutex busy (a load allocating): nothing checked, nothing pushed; then checked: off
    rig = started(sel=8, store={8: capture_raw(), 9: random_raw(1)})
    n = len(rig.pushes)
    rig.busy.add(RC_MUTEX)
    rig.set_entries(ents + [(0x3FC000, 0x1000)])
    rig.sb_w(0x0C, 9)
    rig.run(30)
    assert rig.st() == 4 and len(rig.pushes) == n and rig.sb(0x28) == 1 and not rig.events("store_read")[1:]
    rig.busy.clear()
    rig.run(3)
    assert rig.st() == 12 and rig.sb(0x2C) == 10 and len(rig.pushes) == n
    # in the middle of a cycle (HOLD set, engine on standby): off, HOLD 0, the engine restored to map(path 1)
    rig = started(sel=8, store={8: capture_raw(), 9: random_raw(1)})
    n = len(rig.pushes)
    rig.sb_w(0x0C, 9)
    assert rig.run_until(lambda r: r.st() == 10)
    assert rig.hold() == 1 and rig.models[POS_ENG] == 3
    rig.set_entries(ents + [(0x3FC000, 0x1000)])
    rig.tick()
    assert rig.st() == 12 and rig.hold() == 0 and rig.sb(0x2C) == 10
    rig.run(3)
    assert rig.models[POS_ENG] == 4 and rig.d(0x80) == 0 and len(rig.pushes) == n + 1


def test_cap_under_record_mutex():
    """The cap (check, write, re-check) runs under DSP 1's cache-record mutex (RC_DSP1 + 0x5014, the one
    dspResCache_lookup takes and the uploads hold) by try-lock; busy: the cap waits a tick."""
    rig = Rig()
    rig.busy.add(RC_MUTEX)
    started(rig, run=False).run(10)
    assert rig.cap() == A.CAP_FULL and rig.st() == 1 and not rig.events("capw") and rig.taken[RC_MUTEX] == 0
    rig.busy.clear()
    rig.tick()
    assert rig.cap() == A.RESERVE_OFFSET and rig.st() == 2
    assert [e[3] for e in rig.events("capw")] == [True], rig.events("capw")
    assert rig.d(0x74) == 851 and rig.d(0x78) == 0x2874AF
    assert rig.run_until(lambda r: r.settled())


def test_hold_budget():
    """HOLD set more than 300 ticks (about 3 s): the cycle is given up (reason 9, a failure counted), HOLD
    cleared, the engine restored to map(path 1's Model) as soon as the core is free; then the cycle is retried."""
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.st() == 10)                # MAP, HOLD set, engine on standby
    rig.busy.add(CORE_MUTEX)                                    # a preset load that never ends
    t_hold = [e for e in rig.events("hold") if e[1] == 1][-1][3]
    assert rig.run_until(lambda r: r.hold() == 0, limit=HOLD_MAX + 5)
    t_clear = [e for e in rig.events("hold") if e[1] == 0][-1][3]
    assert t_clear - t_hold == HOLD_MAX + 1, (t_hold, t_clear)
    assert rig.sb(0x2C) == 9 and rig.sb(0x44) == 1 and rig.sb(0x28) == 1 and rig.sb(0x38) == 0
    assert rig.models[POS_ENG] == 3 and rig.d(0x80) > 0           # the restore waits for the core
    rig.run(20)
    assert rig.models[POS_ENG] == 3 and rig.hold() == 0
    rig.busy.clear()
    rig.tick()
    assert rig.models[POS_ENG] == 4 and rig.d(0x80) == 0          # restored, in that tick
    assert rig.run_until(lambda r: r.want_done() == 8 and r.st() == 4)
    assert rig.reserve == merged(capture_raw()) and rig.models[POS_ENG] == 4 and rig.hold() == 0
    # MAP stuck (path 1's Model unreadable): the budget too; the restore gives up after its own bound; 4 in a row: off
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.st() == 10)
    del rig.models[POS1]
    assert rig.run_until(lambda r: r.st() == 12, limit=4 * (2 * HOLD_MAX + 20))
    assert rig.sb(0x2C) == 8 and rig.sb(0x44) == 4 and rig.hold() == 0
    assert rig.run_until(lambda r: r.d(0x80) == 0, limit=HOLD_MAX + 5)
    rig.run(10)
    assert rig.d(0x80) == 0 and rig.hold() == 0
    # a normal cycle holds HOLD a few ticks only (no budget hit): see the order test; budget not reached there
    rig = started()
    rig.store[8] = capture_raw()
    rig.sb_w(0x0C, 8)
    assert rig.run_until(lambda r: r.want_done() == 8)
    ev = [e for e in rig.events("hold") if e[2] == "afb"]
    assert ev[-1][3] - ev[-2][3] <= 4 and rig.sb(0x44) == 0


# ---- the joint run: AFB with the REAL store module (m4/nam_store_cmd.bin + nam_store_emmc.bin, nam_store.build) in
# the store tests' own machine (test_store_emmc.Floor: the release image's rJFS / CRC / memcpy code, its fake card, its
# card-mutex and IR-mutex-A model); AFB's other firmware calls are this file's stubs.
def joint_floor(card=None, env=None):
    import test_store_emmc as TS

    class JointFloor(TS.Floor):
        rig = None

        def _try(self):
            a0 = self.r(UC_ARM_REG_R0)
            if self.rig is None or a0 in (TS.NS.IR_MUTEX_A, TS.NS.CARD_MUTEX):
                if self.rig is not None and self.rig.ticking:
                    self.rig.calls["TRYLOCK"] += 1
                return super()._try()
            self.rig.calls["TRYLOCK"] += 1
            self.rig.trylock(a0)

        def _unlock(self):
            a0 = self.r(UC_ARM_REG_R0)
            if self.rig is None or a0 in (TS.NS.IR_MUTEX_A, TS.NS.CARD_MUTEX):
                return super()._unlock()
            self.rig.munlock(a0)

        def _read(self):
            if self.rig is not None and self.rig.ticking:
                sec, cnt = self.r(UC_ARM_REG_R1), self.r(UC_ARM_REG_R2)
                assert self.card_held, "an AFB-tick card read without the card mutex"
                self.rig.log.append(("emmc", sec, cnt, self.rig.ntick))
                self.rig.calls["EMMC_READ"] += 1
            return super()._read()

    fl = JointFloor(card=card, env=env)
    fl.boot()
    return fl, TS


def joint_upload(fl, idx, raw, token=41, replace=False):
    """One write as the client sends it: the arm (one arm covers one write: the COMMIT locks the gate again), BEGIN,
    the PUTs, COMMIT."""
    import zlib
    import nam_store as NS
    assert fl.arm() == ("ok", {14: 1})
    p = {1: 2, 2: token, 5: 1, 6: len(raw), 7: zlib.crc32(raw), 8: b"afb", 9: bytes(range(idx, idx + 16)),
         10: NS.LAYOUT, 14: NS.VMAP, 11: idx}
    if replace:
        p[13] = 1
    r = fl.op(p)
    assert r[0] == "ok", r
    for off in range(0, len(raw), NS.PUT_MAX):
        r = fl.op({1: 3, 2: token, 3: off, 4: raw[off:off + NS.PUT_MAX]})
        assert r[0] == "ok", r
    c = {1: 4, 2: token}
    if replace:
        c[13] = 1
    r = fl.op(c)
    assert r[0] == "ok", r
    assert fl.sb("WGATE") == 0, "the COMMIT did not lock the gate"
    return r


def test_joint_real_store():
    """A capture COMMITed into the real store (armed), SELECTed, read by AFB through the real
    store_read_capture, merged and pushed == nam_full_raw.merge; GEN after a REPLACE; -64 (card mutex or IR mutex A
    busy) = the same stage next tick; and the boot-locked store's read path (a power cycle: the gate locked,
    MOUNT 1)."""
    cap, rnd = capture_raw(), random_raw(2)
    fl, TS = joint_floor(card=TS_store_card())
    joint_upload(fl, 8, cap)
    joint_upload(fl, 9, rnd)
    rig = Rig(floor=fl)
    rig.init()
    rig.mu.mem_write(APP_STARTED, b"\x01")
    assert rig.run_until(lambda r: r.settled() and r.want_done() == 0)
    assert rig.reserve == rig.template
    assert fl.op({1: 9, 11: 8})[0] == "ok" and fl.sb("SEL") == 8
    assert rig.run_until(lambda r: r.want_done() == 8 and r.st() == 4)
    assert rig.reserve == merged(cap) and rig.sb(0x38) == 8 and rig.sb(0x2C) == 0
    n = len(rig.pushes)
    # REPLACE at the selected index: GEN moves, WANT does not: one push of the new capture
    joint_upload(fl, 8, rnd, replace=True)
    # ... while the card mutex is taken by another task: -64, the READ stage again next tick, no card read
    fl.card_busy = True
    reads = fl.reads
    assert rig.run_until(lambda r: r.st() == 5)
    rig.run(15)
    assert rig.st() == 5 and fl.reads == reads and len(rig.pushes) == n
    fl.card_busy = False
    fl.ir_busy = True                                           # IR mutex A busy: the same
    rig.run(10)
    assert rig.st() == 5 and fl.reads == reads and len(rig.pushes) == n
    fl.ir_busy = False
    assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.st() == 4)
    assert rig.reserve == merged(rnd) and rig.sb(0x38) == 8
    rig.run(30)
    assert len(rig.pushes) == n + 1
    # an empty number: the store's -60, the blank table pushed
    assert fl.op({1: 9, 11: 20})[0] == "ok"
    assert rig.run_until(lambda r: r.want_done() == 20 and r.st() == 4)
    assert rig.reserve == rig.template and rig.sb(0x2C) == 0x100 + 60
    # a power cycle: the store boots locked (WGATE 0, MOUNT 1: read only); SELECT 9; AFB reads it
    card = dict(fl.card)
    fl2, _ = joint_floor(card=card)
    assert fl2.sb("WGATE") == 0
    assert fl2.op({1: 9, 11: 9})[0] == "ok" and fl2.sb("SEL") == 9
    assert fl2.sb("MOUNT") == 1, fl2.sb("MOUNT")
    rig2 = Rig(floor=fl2)
    rig2.init()
    rig2.mu.mem_write(APP_STARTED, b"\x01")
    assert rig2.run_until(lambda r: r.settled() and r.want_done() == 9)
    assert rig2.reserve == merged(rnd) and rig2.sb(0x38) == 9 and rig2.sb(0x2C) == 0
    assert not fl2.writes, "a card write while locked"


def TS_store_card():
    import test_store_emmc as TS
    return TS.store_card()





def test_want_encoding():
    """WANT / HAVE (store format 2): SEL 0 -> WANT 0, the blank table, HAVE 0x100, no store read; 1 and 128 -> that
    number's capture, HAVE = the number; 129 and 0xFF (as SEL) -> out of range: WANT 0, blank; SEL_STAGED -> 0xFF."""
    raw1, raw128 = random_raw(11), random_raw(12)
    for sel, want in ((0, 0), (1, 1), (NS.HI, NS.HI), (NS.HI + 1, 0), (0xFF, 0), (0x100, 0)):
        rig = started(sel=sel, store={1: raw1, NS.HI: raw128, NS.HI + 1: raw1, 0xFF: raw1})
        assert expected_want(rig) == want and rig.want_done() == want, (sel, rig.want_done())
        assert rig.sb(0x38) == have_of(want) and rig.sb(0x2C) == 0, (sel, hex(rig.sb(0x38)), hex(rig.sb(0x2C)))
        if want:
            assert rig.reserve == merged(raw1 if want == 1 else raw128), sel
            assert [e[1] for e in rig.events("store_read")] == [want], sel
        else:
            assert rig.reserve == rig.template and not rig.events("store_read"), sel
    rig = Rig()
    rig.sb_w(0x10, 1)
    rig.sb_w(0x14, A.RAW_BYTES)
    started(rig, sel=1, store={0xFF: raw128, 1: raw1})
    assert rig.want_done() == 0xFF and rig.sb(0x38) == 0xFF and rig.reserve == merged(raw128)
    rig = started(sel=1, store={1: raw1})                   # number 1 -> 0: the blank table, HAVE 0x100
    rig.sb_w(0x0C, 0)
    assert rig.run_until(lambda r: r.want_done() == 0 and r.st() == 4)
    assert rig.reserve == rig.template and rig.sb(0x38) == BLANK_HAVE and len(rig.events("store_read")) == 1


def test_no_state_block_is_blank():
    """A wrong SB_MAGIC (the store's state block not there, or a warm reset's residue) with SEL 1 and a capture at 1:
    WANT 0, the blank table pushed, HAVE 0x100; number 1 is never read."""
    for magic in (b"\x00" * 4, b"\xaa" * 4, struct.pack("<I", 0x43364E46 ^ 1)):
        rig = Rig()
        rig.mu.mem_write(SB, magic)
        rig.sb_w(0x0C, 1)
        started(rig, store={1: capture_raw()})
        assert rig.want_done() == 0 and rig.sb(0x38) == BLANK_HAVE and rig.reserve == rig.template, magic
        assert not rig.events("store_read") and len(rig.pushes) == 1, magic


# ================================================================================ the release profile: Model = slot
# The release AFB (C_SELM 1) reads path 1's Full Model every MODEL_POLL IDLE ticks under the core mutex (try-lock) and
# writes SEL := the Model if 1..128, else 0; the debug twin's (C_SELM 0) never writes SEL. The release lock's MAP puts
# the engine on 4 for every Model. AFB's IDLE calls the store's store_idle (SB_FN_IDLE): FN_IDLE(0) first (1: nothing
# else this tick), FN_IDLE(1) at every IDLE return that starts no cycle, and FN_IDLE(1) every tick in OFF.
REL_ENV = dict({"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_AFB": "1"}, NAM_RELEASE="1")
ST_IDLE, ST_OFF = 4, 12


def rel_started(model, store=None, rig=None, **kw):
    """A release rig (Rig(release=True)) with path 1's Model set, after afb_init and app-started, run until that
    Model's slot (0 outside 1..128) is served."""
    rig = rig or Rig(release=True, **kw)
    rig.models[POS1] = model
    rig.init()
    if store:
        rig.store.update(store)
    rig.mu.mem_write(APP_STARTED, b"\x01")
    want = model if NS.LO <= model <= NS.HI else 0
    assert rig.run_until(lambda r: r.st() == ST_IDLE and r.want_done() == want), \
        f"not served: stage {rig.st()}, DONE {rig.want_done():#x}, SEL {rig.sb(0x0C)}, reason {rig.sb(0x2C):#x}"
    return rig


def set_model(rig, m):
    """path 1's Model changed by the user: the core's value, then the 0x1406 notice into the lock's H3."""
    rig.models[POS1] = m
    rig.follow(POS1)


def path1_reads(rig, since=0):
    """The ticks in which AFB itself (not H3) read path 1's Model."""
    return [e[1] for e in rig.log[since:] if e[0] == "afbgetm" and e[2] == POS1]


def test_release_model_selects_slot():
    """Release: Model 3 -> SEL 3, the first and only push is slot 3 (no blank table first), HAVE 3, the engine on 4;
    Model 3 -> 7: one new push, HAVE 7, DONE 7; Models 0 / 129 / 255 -> SEL 0, the blank table, HAVE 0x100; an empty
    slot -> the blank table, HAVE 0x100, REASON 0x13C; path 1 keeps its Model throughout (AFB never sets it)."""
    raw3, raw7 = capture_raw(), random_raw(7)
    rig = rel_started(3, {3: raw3, 7: raw7})
    assert rig.sb(0x0C) == 3 and len(rig.pushes) == 1 and rig.sb(0x38) == 3 and rig.sb(0x2C) == 0
    assert rig.reserve == merged(raw3) and rig.models[POS_ENG] == 4 and rig.models[POS1] == 3
    assert [e[1] for e in rig.events("store_read")] == [3]
    set_model(rig, 7)
    assert rig.models[POS_ENG] == 4, "the release MAP: the engine stays on 4 for every Model"
    assert rig.run_until(lambda r: r.want_done() == 7 and r.st() == ST_IDLE)
    assert len(rig.pushes) == 2 and rig.sb(0x38) == 7 and rig.sb(0x0C) == 7 and rig.d(0x0C) == 7
    assert rig.reserve == merged(raw7) and rig.models[POS1] == 7 and rig.models[POS_ENG] == 4
    n = len(rig.pushes)
    for m in (0, 129, 255):
        set_model(rig, 7)
        assert rig.run_until(lambda r: r.want_done() == 7 and r.st() == ST_IDLE)
        n = len(rig.pushes)
        set_model(rig, m)
        assert rig.run_until(lambda r: r.want_done() == 0 and r.st() == ST_IDLE), m
        assert rig.sb(0x0C) == 0 and rig.sb(0x38) == BLANK_HAVE and rig.reserve == rig.template, m
        assert len(rig.pushes) == n + 1 and rig.models[POS1] == m and rig.models[POS_ENG] == 4, m
    set_model(rig, 9)                                   # an empty slot: the store's -60, the blank table, silent
    assert rig.run_until(lambda r: r.want_done() == 9 and r.st() == ST_IDLE)
    assert rig.sb(0x38) == BLANK_HAVE and rig.sb(0x2C) == 0x13C and rig.reserve == rig.template
    n = len(rig.pushes)
    rig.run(40)
    assert len(rig.pushes) == n, "a push without a Model change"


def test_release_model_poll():
    """The poll: once every MODEL_POLL IDLE ticks, one GETM under the core mutex, and nothing else that tick; the core
    busy -> no GETM, SEL unchanged (the poll stays due); no Full on path 1 -> SEL unchanged; a GETM refused (-1) -> SEL
    unchanged; the debug twin (C_SELM 0) never reads the Model and never writes SEL."""
    rig = rel_started(3, {3: capture_raw()})
    since, sets = len(rig.log), len(rig.events("set"))
    rig.run(50)
    polled = path1_reads(rig, since)
    assert len(polled) == 10 and len(set(polled)) == 10, polled
    assert all(b - a == A.MODEL_POLL for a, b in zip(polled, polled[1:])), polled
    assert len(rig.events("set")) == sets and len(rig.pushes) == 1
    for t in polled:                                    # a poll tick takes the core and does nothing else
        assert not [e for e in rig.log if e[0] == "afbgetm" and e[1] == t and e[2] != POS1], t
    rig.busy.add(CORE_MUTEX)                            # the core busy: no GETM, SEL stays 3
    rig.models[POS1] = 7
    n = len(path1_reads(rig))
    rig.run(30)
    assert len(path1_reads(rig)) == n and rig.sb(0x0C) == 3 and len(rig.pushes) == 1
    rig.busy.clear()
    rig.tick()                                          # the poll was kept due: the very next tick reads it
    assert rig.sb(0x0C) == 7 and len(path1_reads(rig)) == n + 1
    assert rig.run_until(lambda r: r.want_done() == 7 and r.st() == ST_IDLE)
    rig.set_record(0, -1)                               # no Full on path 1: SEL unchanged, no GETM at all
    rig.models[POS1] = 9
    n = len(rig.events("afbgetm"))
    rig.run(30)
    assert rig.sb(0x0C) == 7 and len(rig.events("afbgetm")) == n
    rig.set_record(0, FULL)
    del rig.models[POS1]                                # GETM refused (-1): SEL unchanged
    rig.run(30)
    assert rig.sb(0x0C) == 7 and rig.want_done() == 7
    rig.models[POS1] = 9
    assert rig.run_until(lambda r: r.sb(0x0C) == 9, limit=A.MODEL_POLL + 1)
    rig = started()                                     # the debug twin: SEL is op 9's only
    rig.models[POS1] = 9
    since = len(rig.log)
    rig.run(50)
    assert rig.sb(0x0C) == 0 and not path1_reads(rig, since) and rig.want_done() == 0


def test_release_full_appears_later():
    """No Full at boot, then a Full preset on Model 5: exactly one push, of slot 5 (never the blank table first)."""
    rig = Rig(release=True)
    rig.set_record(0, -1)
    rig.set_record(16, -1)
    rig.models[POS1] = 5
    rig.store[5] = capture_raw()
    started(rig, run=False).run(80)
    assert rig.st() == ST_IDLE and not rig.pushes and rig.sb(0x0C) == 0
    rig.set_record(0, FULL)
    rig.set_record(16, ENGINE)
    assert rig.run_until(lambda r: r.want_done() == 5 and r.st() == ST_IDLE)
    assert len(rig.pushes) == 1 and rig.sb(0x38) == 5 and rig.reserve == merged(capture_raw())


def _idle_by_tick(rig, since):
    out = collections.defaultdict(list)
    for e in rig.log[since:]:
        if e[0] == "idle":
            out[e[2]].append(e[1])
    return out


def test_idle_called_at_every_exit():
    """store_idle through SB_FN_IDLE: never before IDLE (BOOT / CAP / TPL / TCHK) and never in READ .. MAP; in IDLE
    FN_IDLE(0) first, and FN_IDLE(1) at every return that starts no cycle (served, the probe wait, no Full, DSP 1 not
    exactly the engine, the core busy, the Model poll); a tick that starts a cycle makes only the first call; FN_IDLE(0)
    answering 1 ends the tick (no census, no lock); OFF: FN_IDLE(1) every tick. Both profiles."""
    for release in (False, True):
        rig = Rig(release=release, idle_stub=True)
        rig.init()
        rig.run(20)
        assert not rig.events("idle"), "FN_IDLE before app-started"
        rig.mu.mem_write(APP_STARTED, b"\x01")
        assert rig.run_until(lambda r: r.st() == ST_IDLE)
        assert not rig.events("idle"), "FN_IDLE in CAP / TPL / TCHK"
        assert rig.run_until(lambda r: r.want_done() != M32 and r.st() == ST_IDLE)
        assert {e[3] for e in rig.events("idle")} == {ST_IDLE}, "FN_IDLE outside IDLE"

        def check(n, label, cycle=False):
            since = len(rig.log)
            for _ in range(n):
                before = rig.st()
                rig.tick()
                calls = _idle_by_tick(rig, since).get(rig.ntick, [])
                if before != ST_IDLE:
                    assert calls == [], (label, before, calls)
                elif rig.st() == ST_IDLE:
                    assert calls == [0, 1], (release, label, rig.ntick, calls)
                else:
                    assert cycle and calls == [0], (release, label, rig.ntick, calls)
        check(30, "served")
        rig.busy.add(CORE_MUTEX)                        # a cycle wanted, the core busy
        rig.store[8] = capture_raw()
        if release:
            rig.models[POS1] = 8
        else:
            rig.sb_w(0x0C, 8)
        check(20, "core busy")
        rig.busy.clear()
        check(30, "cycle", cycle=True)
        assert rig.want_done() == 8
        rig.set_record(17, 260)                         # DSP 1: the engine and another block (CENS1 != 1)
        gen_bump(rig)
        check(20, "CENS1")
        rig.set_record(17, -1)
        rig.set_record(0, -1)                           # no Full on path 1 (SCAN0 0)
        gen_bump(rig)
        check(20, "SCAN0")
        rig.set_record(0, FULL)
        rig.mu.mem_write(shadow(), struct.pack("<I", FR.SHADOW_TAG << 16 | 0x0100 | POS1))   # a user's engine
        check(80, "probe wait")
        rig.mu.mem_write(shadow(), struct.pack("<I", FR.SHADOW_TAG << 16 | POS1))
        check(80, "cycle again", cycle=True)
        assert rig.st() == ST_IDLE
        # FN_IDLE(0) answers 1 (the store reading the card, or its boot mount pending): this tick does nothing else
        rig.idle_ret = lambda allow: 1 if allow == 0 else 0
        gen_bump(rig)
        since, calls = len(rig.log), collections.Counter(rig.calls)
        n = len(rig.pushes)
        for _ in range(30):
            c = rig.tick()
            assert _idle_by_tick(rig, since)[rig.ntick] == [0] and set(c) == {"FN_IDLE"}, c
        assert rig.st() == ST_IDLE and len(rig.pushes) == n
        rig.idle_ret = lambda allow: 0
        assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.st() == ST_IDLE)
        # no state block / no entry: no call
        for magic, ptr in ((b"\x00" * 4, STUB["FN_IDLE"] | 1), (struct.pack("<I", 0x43364E46), 0)):
            rig.mu.mem_write(SB, magic)
            rig.sb_w(NS.SB_OFF["FN_IDLE"], ptr)
            since = len(rig.log)
            rig.run(20)
            assert not _idle_by_tick(rig, since), (magic, ptr)
        # OFF (a bad template): FN_IDLE(1) every tick, from the first OFF tick on
        tpl = list(tab()["builtin"])
        tpl[0] = 0x31
        rig = Rig(release=release, idle_stub=True, template=tpl)
        started(rig, run=False)
        assert rig.run_until(lambda r: r.st() == ST_OFF)
        since = len(rig.log)
        rig.run(20)
        by = _idle_by_tick(rig, since)
        assert all(by[t] == [1] for t in range(rig.ntick - 19, rig.ntick + 1)), dict(by)
        assert not rig.pushes


def test_bounded_per_tick_release():
    """The release profile (the Model poll, FN_IDLE through the stub): every tick at most one stage's calls, one core
    try-lock, at most two FN_IDLE calls."""
    rig = Rig(release=True, idle_stub=True)
    rig.models[POS1] = 0
    rig.init()
    rig.store[8] = capture_raw()
    rig.store_busy = 1
    rig.mu.mem_write(APP_STARTED, b"\x01")
    for step in range(300):
        if step == 40:
            set_model(rig, 8)
        if step == 80:
            set_model(rig, 6)
        if step == 120:
            rig.store[9] = -61
            set_model(rig, 9)
        c = rig.tick()
        assert c["MSG11"] + c["EMMC_READ"] + c["FN_READ"] <= 1, (step, c)
        assert c["SET_PARAM"] <= 1 and c["GET_PARAM"] <= 3 and c["TRYLOCK"] <= 1 and c["FN_IDLE"] <= 2, (step, c)
    assert rig.want_done() == 9 and rig.models[POS_ENG] == 4 and rig.sb(0x38) == BLANK_HAVE


def test_lock_map_profiles():
    """The lock's MAP: the debug twin's FN6c table (6 -> 3, 4 -> 4, 5 -> 5, 7 -> 4, else 3); the release's 4 for every
    Model 0..255. Both modules have the same length and labels and differ only inside MAP and at H1's one branch
    (path 1's default Model: debug 1 -> 4, release kept)."""
    dbg, ld = lock_module()
    rel, lr = lock_module(release=True)
    assert len(dbg) == len(rel) and ld == lr
    for rig, want in ((Rig(), gmap), (Rig(release=True), gmap_release)):
        for m in range(256):
            assert rig.call(rig.ll["map"], m) == want(m), (m, want)
    base = lock_args()[0]
    lo, hi = ld["map"] - base, ld["getm"] - base
    diff = sorted({(i - i % 2) for i in range(len(dbg)) if dbg[i] != rel[i]})
    inside = [i for i in diff if lo <= i < hi]
    outside = [i for i in diff if not lo <= i < hi]
    assert inside == [lo] and len(outside) == 1, ([hex(base + i) for i in diff])
    hr = struct.unpack_from("<H", rel, lo)[0]           # MAP's first instruction: b m_4 (16-bit), the rest kept
    assert hr >> 11 == 0x1C and base + lo + 4 + 2 * (((hr & 0x7FF) ^ 0x400) - 0x400) == ld["m_4"], hex(hr)
    o = outside[0]
    hd, hr = struct.unpack_from("<H", dbg, o)[0], struct.unpack_from("<H", rel, o)[0]
    tgt_d = base + o + 4 + 2 * (((hd & 0xFF) ^ 0x80) - 0x80)
    tgt_r = base + o + 4 + 2 * (((hr & 0x7FF) ^ 0x400) - 0x400)
    assert hd >> 8 == 0xD1 and hr >> 11 == 0x1C and tgt_d == tgt_r == ld["h_eng"], (hex(hd), hex(hr))


def test_route_insert_release_branch():
    """The route block's insert (and ADOPT, which joins it at k_p1): the debug twin's first `bne k_route` after path
    1's getParam becomes `b k_route` in the release (16-bit both): same length, that one halfword differs, so a new
    Full keeps the user's Model (path 1's default 1 = slot 1)."""
    import fn_release_image as RI
    try:
        r = RI.info()["ROUTE"]
    except RI.Missing as ex:
        raise Skip(f"no release image: {ex}")
    num = lambda v: int(v, 16) if isinstance(v, str) else v     # noqa: E731
    args = (num(r["route"]), num(r["pid"]), True, num(r["engine_pid"]), num(r["own"]))
    ad, ar = FR.build(*args), FR.build(*args, release=True)
    cd, cr = ad.assemble(), ar.assemble()
    FR.check(ad, cd)
    FR.check(ar, cr)
    assert len(cd) == len(cr) and ad.labels == ar.labels
    diff = sorted({(i - i % 2) for i in range(len(cd)) if cd[i] != cr[i]})
    assert len(diff) == 1, [hex(args[0] + i) for i in diff]
    o = diff[0]
    hd, hr = struct.unpack_from("<H", cd, o)[0], struct.unpack_from("<H", cr, o)[0]
    tgt_d = args[0] + o + 4 + 2 * (((hd & 0xFF) ^ 0x80) - 0x80)
    tgt_r = args[0] + o + 4 + 2 * (((hr & 0x7FF) ^ 0x400) - 0x400)
    assert hd >> 8 == 0xD1 and hr >> 11 == 0x1C and tgt_d == tgt_r == ad.labels["k_route"], (hex(hd), hex(hr))
    k_p1 = ad.labels["k_p1"] - args[0]
    firsts = [i for i in range(k_p1, len(cd) - 1, 2) if struct.unpack_from("<H", cd, i)[0] >> 8 == 0xD1 and
              args[0] + i + 4 + 2 * (((struct.unpack_from("<H", cd, i)[0] & 0xFF) ^ 0x80) - 0x80) == ad.labels["k_route"]]
    assert firsts and firsts[0] == o, "not the first bne k_route after k_p1"


# ---- the joint release runs: AFB with the REAL store, booted with no host session (the store mounted by AFB's tick)
def standalone_card():
    """A store card with captures at numbers 1, 5 and 128, written through the real store (arm, BEGIN, PUTs, COMMIT),
    then taken out of that Floor (the next Floor is a power cycle). -> (card, {number: raw})."""
    if "standalone" not in _CACHE:
        caps = {1: random_raw(21), 5: capture_raw(), NS.HI: random_raw(22)}
        fl, _ = joint_floor(card=TS_store_card(), env=REL_ENV)
        for n, raw in caps.items():
            joint_upload(fl, n, raw)
        _CACHE["standalone"] = (dict(fl.card), caps)
    return _CACHE["standalone"]


def file0_reads(rig):
    return [e for e in rig.events("emmc") if e[1] == NS.BASE_SEC]


def boot_standalone(model=5, release=True, ir_busy_ticks=0):
    """A power-on with the store card, no host request at all: a fresh Floor (nc_init), AFB to IDLE with path 1 on
    `model`. ir_busy_ticks: IR mutex A held by another task for that many IDLE ticks. -> (fl, rig, caps)."""
    card, caps = standalone_card()
    fl, _ = joint_floor(card=card, env=REL_ENV if release else None)
    rig = Rig(floor=fl, release=release)
    rig.models[POS1] = model
    rig.init()
    rig.mu.mem_write(APP_STARTED, b"\x01")
    assert rig.run_until(lambda r: r.st() == ST_IDLE)
    if ir_busy_ticks:
        fl.ir_busy = True
        rig.run(ir_busy_ticks)
        fl.ir_busy = False
    return fl, rig, caps


def test_boot_standalone_plays_slot():
    """Power-on with a populated store and no host session: the first IDLE tick mounts it read-only (3 reads of file
    0's first sector, nothing else that tick); the first and only push is slot 5 (Model 5), HAVE 5, REASON 0; Model
    128 -> its capture; Model 2 (empty) -> the blank table, REASON 0x13C; no card write, the gate locked, no reply."""
    fl, rig, caps = boot_standalone(5)
    first = rig.ntick + 1
    assert rig.run_until(lambda r: r.want_done() == 5 and r.st() == ST_IDLE)
    f0 = file0_reads(rig)
    assert len(f0) == 3 and {e[3] for e in f0} == {first}, f0
    assert [e for e in rig.events("emmc") if e[3] == first] == f0, "the mount tick read something else"
    assert fl.sb("MOUNT") == 1 and fl.sb("IDLE_ST") & 0xFF == NS.IDLE["MOUNTED"] and fl.sb("SEL") == 5
    assert len(rig.pushes) == 1 and rig.sb(0x38) == 5 and rig.sb(0x2C) == 0
    assert rig.reserve == merged(caps[5]) and rig.models[POS_ENG] == 4
    for m, have, reason, raw in ((NS.HI, NS.HI, 0, caps[NS.HI]), (2, BLANK_HAVE, 0x13C, None), (1, 1, 0, caps[1]),
                                 (5, 5, 0, caps[5])):
        n = len(rig.pushes)
        set_model(rig, m)
        assert rig.run_until(lambda r: r.want_done() == m and r.st() == ST_IDLE), m
        assert len(rig.pushes) == n + 1 and rig.sb(0x38) == have, (m, hex(rig.sb(0x38)))
        assert not reason or rig.sb(0x2C) == reason, (m, hex(rig.sb(0x2C)))     # (REASON: the last refusal)
        assert rig.reserve == (merged(raw) if raw else rig.template), m
    rig.run(50)
    assert len(rig.pushes) == 5 and len(file0_reads(rig)) == 3, "a remount or a push without a change"
    assert not fl.writes and fl.sb("WGATE") == 0 and not fl.replies


def test_boot_mount_gate():
    """The boot mount's gate: IR mutex A busy at the first IDLE ticks -> no cycle while store_idle answers 1 (at most
    IDLE_GATE busy tries), then one push of slot 5 once the mount lands; busy past the gate -> AFB goes on (the first push
    is the blank table, the store not mounted: REASON 0x141), and the mount's GEN bump then pushes slot 5. The debug
    twin: the same mount (no Model poll), SEL stays 0."""
    fl, rig, caps = boot_standalone(5, ir_busy_ticks=60)
    assert not rig.pushes and rig.st() == ST_IDLE and fl.sb("MOUNT") == 0
    assert rig.run_until(lambda r: r.want_done() == 5 and r.st() == ST_IDLE)
    assert len(rig.pushes) == 1 and rig.sb(0x38) == 5 and rig.reserve == merged(caps[5])
    fl, rig, caps = boot_standalone(5, ir_busy_ticks=NS.IDLE_GATE + 40)
    assert fl.sb("MOUNT") == 0
    assert rig.run_until(lambda r: len(r.pushes) == 2 and r.st() == ST_IDLE, limit=600)
    assert rig.pushes[0]["data"] == struct.pack("<%dI" % A.TABLE_WORDS, *rig.template)
    assert rig.sb(0x38) == 5 and rig.want_done() == 5 and fl.sb("MOUNT") == 1
    assert rig.reserve == merged(caps[5])
    rig.run(50)
    assert len(rig.pushes) == 2 and not fl.writes
    fl, rig, caps = boot_standalone(5, release=False)
    assert rig.run_until(lambda r: r.want_done() == 0 and r.st() == ST_IDLE)
    assert fl.sb("MOUNT") == 1 and fl.sb("SEL") == 0 and len(rig.pushes) == 1 and len(file0_reads(rig)) == 3


def test_commit_replays_playing_slot():
    """One Floor, no reboot: playing slot 5 (booted standalone); a host REPLACE at 5 -> GEN + 1 -> exactly one more push,
    of the new capture (it switches at once); DELETE 5 -> one push of the blank table (REASON 0x13C); a COMMIT at 6 ->
    no push; Model 6 -> the new capture; the store never unmounted."""
    fl, rig, caps = boot_standalone(5)
    assert rig.run_until(lambda r: r.want_done() == 5 and r.st() == ST_IDLE)
    new, six = random_raw(23), random_raw(24)
    n, gen = len(rig.pushes), fl.sb("GEN")
    joint_upload(fl, 5, new, replace=True)
    assert fl.sb("GEN") == gen + 1
    assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.st() == ST_IDLE)
    assert rig.reserve == merged(new) and rig.sb(0x38) == 5 and rig.sb(0x2C) == 0
    rig.run(40)
    assert len(rig.pushes) == n + 1
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 9: bytes(range(5, 21))})[0] == "ok"
    assert rig.run_until(lambda r: len(r.pushes) == n + 2 and r.st() == ST_IDLE)
    assert rig.reserve == rig.template and rig.sb(0x38) == BLANK_HAVE and rig.sb(0x2C) == 0x13C
    joint_upload(fl, 6, six)
    rig.run(60)
    assert len(rig.pushes) == n + 2, "a COMMIT at another number pushed"
    set_model(rig, 6)
    assert rig.run_until(lambda r: r.want_done() == 6 and r.st() == ST_IDLE)
    assert len(rig.pushes) == n + 3 and rig.reserve == merged(six) and rig.sb(0x38) == 6
    assert fl.sb("MOUNT") != 0 and len(file0_reads(rig)) == 3


def _relock_run(fl, rig, label):
    """Arm the store (one host request), then only AFB ticks, 50 ms apart: the gate stays open until ARM_TTL_US since
    the arm and is locked by the tick at that time; no tick writes the card."""
    assert fl.arm() == ("ok", {14: 1}) and fl.sb("WGATE") == 1
    t0, rig.floor_tick_us = fl.us, 0
    writes = len(fl.writes)
    while fl.us + 50_000 < t0 + NS.ARM_TTL_US:
        fl.us += 50_000
        rig.tick()
        assert fl.sb("WGATE") == 1, (label, fl.us - t0)
    fl.us = t0 + NS.ARM_TTL_US - 1
    rig.tick()
    assert fl.sb("WGATE") == 1, (label, "locked before 20 s")
    fl.us = t0 + NS.ARM_TTL_US
    rig.tick()
    assert fl.sb("WGATE") == 0, (label, "not locked at 20 s")
    assert len(fl.writes) == writes and fl.sb("MOUNT") == 1, label


def test_relock_20s_no_host():
    """armed, no requests, no Full on path 1 -> relock at 20 s: AFB's idle tick runs the store's 20 s time limit with
    no host (USB gone after an arm). Also with the Full on path 1 and served, in the debug twin, and with AFB OFF."""
    for release in (True, False):
        fl, rig, _ = boot_standalone(5, release=release)
        assert rig.run_until(lambda r: r.want_done() == (5 if release else 0) and r.st() == ST_IDLE)
        _relock_run(fl, rig, ("served", release))
        rig.set_record(0, -1)                           # no Full on path 1 (and no engine): a preset without it
        rig.set_record(16, -1)
        rig.run(10)
        _relock_run(fl, rig, ("no Full", release))
        assert rig.st() == ST_IDLE
    card, _ = standalone_card()                         # AFB OFF (a bad template): the OFF tick runs it too
    fl, _ = joint_floor(card=card, env=REL_ENV)
    tpl = list(tab()["builtin"])
    tpl[0] = 0x31
    rig = Rig(floor=fl, release=True, template=tpl)
    rig.init()
    rig.mu.mem_write(APP_STARTED, b"\x01")
    assert rig.run_until(lambda r: r.st() == ST_OFF)
    rig.run(5)
    assert fl.sb("MOUNT") == 1, "OFF: the idle mount still runs"
    _relock_run(fl, rig, "OFF")


def test_bounded_per_tick_joint():
    """The joint release run (boot mount, Model changes, a host REPLACE of the playing slot, an armed gate relocked by
    the ticks): every tick at most one card stage (the template, the mount, a capture read or a push), at most 3
    single-sector reads in a mount tick (all of file 0), at most 3 try-locks, and no card write from any tick."""
    card, caps = standalone_card()
    fl, _ = joint_floor(card=card, env=REL_ENV)
    rig = Rig(floor=fl, release=True)
    rig.models[POS1] = 5
    rig.init()
    rig.mu.mem_write(APP_STARTED, b"\x01")
    lo_slot, hi_slot = NS.BASE_SEC + NS.SPF, NS.BASE_SEC + (NS.NF + 1) * NS.SPF
    tpl_end = A.TPL_SECTOR + -(-(A.TPL_OFF + 4 * A.TABLE_WORDS) // 512)
    worst = collections.Counter()
    for step in range(700):
        if step == 150:
            set_model(rig, NS.HI)
        if step == 250:
            joint_upload(fl, NS.HI, random_raw(25), replace=True)
        if step == 350:
            assert fl.arm()[0] == "ok"
        if step == 400:
            set_model(rig, 2)
        if step > 350:
            fl.us += 100_000
        w = len(fl.writes)
        since = len(rig.log)
        c = rig.tick()
        assert len(fl.writes) == w, (step, "a card write from a tick")
        reads = [e for e in rig.log[since:] if e[0] == "emmc"]
        kinds = set()
        for e in reads:
            kinds.add("tpl" if A.TPL_SECTOR <= e[1] < tpl_end else "mount" if e[1] == NS.BASE_SEC else "capture"
                      if lo_slot <= e[1] < hi_slot else "other")
        if c["MSG11"]:
            kinds.add("push")
        assert len(kinds) <= 1 and "other" not in kinds, (step, kinds, reads)
        if "mount" in kinds:
            assert len(reads) <= 3 and all(e[2] == 1 for e in reads), (step, reads)
        assert c["TRYLOCK"] <= 3, (step, c)
        for k, v in c.items():
            worst[k] = max(worst[k], v)
    assert fl.sb("WGATE") == 0 and rig.want_done() == 2 and rig.sb(0x2C) == 0x13C
    _CACHE["bounds_joint"] = dict(worst)


# ---- the engine watch (eng_watch)
def watched(lite=False, last=0, idle_stub=False, **kw):
    """A served rig (WANT == DONE, nothing asked) whose engine is gone while its Full stands; LAST as given."""
    rig = started(Rig(release=True, lite=lite, idle_stub=idle_stub, **kw))
    rig.run(3)
    rig.w32(rig.ll["last"], last)
    rig.set_record(16, -1)
    assert not rig.posts and rig.sb(WATCH) == 0
    return rig


WATCH = NS.SB_OFF["WATCH"]


def post_ticks(rig, since):
    return [t - since for t, _ in rig.posts]


def test_watch_posts():
    """30 ticks without the engine: one notice, the record as the lock reads it; then every 100 ticks, 5 in all, then
    given up; nothing more while nothing changes."""
    for lite in (False, True):
        rig = watched(lite)
        t0 = rig.ntick
        rig.run(700)
        assert post_ticks(rig, t0) == [30, 130, 230, 330, 430], (lite, post_ticks(rig, t0))
        for _, rec in rig.posts:
            assert rec == struct.pack("<IHHI", 0, L.CODE_HEAL, 0, POS1) + bytes(0xA8 - 12)
        assert rig.sb(WATCH) == 5 | 1 << 24, hex(rig.sb(WATCH))
        assert all(e[2] == 4 for e in rig.events("post"))
        rig.set_record(0, -1)                               # the Full gone and back: a new case
        rig.run(2)
        rig.set_record(0, FULL)
        rig.run(40)
        assert len(rig.posts) == 6
        rig.set_record(0, -1)                               # ... moved: another
        rig.set_record(3, FULL)
        t0 = rig.ntick
        rig.run(40)
        assert len(rig.posts) == 7 and struct.unpack_from("<I", rig.posts[-1][1], 8)[0] == 4 and rig.posts[-1][0] - t0 == 31


def test_watch_stops_when_the_engine_comes():
    """The notice answered: counted, no second one, and the Full's table is served as ever."""
    for lite in (False, True):
        rig = watched(lite)
        rig.post_lands = True
        rig.run(300)
        assert len(rig.posts) == 1 and rig.sb(WATCH) == 1 | 1 << 16, hex(rig.sb(WATCH))
        rig.set_record(16, -1)                              # lost again: another case, counted alone
        rig.run(300)
        assert len(rig.posts) == 2 and rig.sb(WATCH) == 2 | 2 << 16, hex(rig.sb(WATCH))
        rig.post_lands = False
        rig.set_record(16, -1)                              # ... or a load brought it: not the watch's
        rig.run(40)
        assert len(rig.posts) == 3
        rig.w32(rig.ll["last"], 0xFF)
        rig.set_record(16, ENGINE)
        rig.run(3)
        assert rig.sb(WATCH) == 3 | 2 << 16, hex(rig.sb(WATCH))
        n = len(rig.pushes)
        gen_bump(rig)
        assert rig.run_until(lambda r: len(r.pushes) == n + 1 and r.settled()), "no push after the watch"


NO_POST = dict(
    loaded=lambda r: r.w32(r.ll["last"], 0xFF), locked=lambda r: r.w32(r.ll["last"], 1), unlocked=lambda r: r.w32(r.ll["unlock"], 1),
    spillover=lambda r: r.mu.mem_write(FR.SPILL, b"\x01"), state=lambda r: r.mu.mem_write(CORE + FR.STATE_OFF, b"\x01"),
    busy=lambda r: r.mu.mem_write(BUSY, b"\x01"), no_core=lambda r: r.w32(CORE_PTR, 0), no_full=lambda r: r.set_record(0, -1),
    own_block=lambda r: r.set_record(20, 100), engine=lambda r: r.set_record(16, ENGINE),
    two=lambda r: (r.set_record(16, ENGINE), r.set_record(20, 100)))


def test_watch_never_posts():
    """Each condition alone keeps it silent; a stored Full without an engine (LAST 0xff after a load) above all."""
    for lite in (False, True):
        for why, change in NO_POST.items():
            rig = watched(lite)
            change(rig)
            rig.run(150)
            assert not rig.posts and rig.sb(WATCH) == 0, (lite, why, rig.posts[:1])


def test_watch_in_a_row():
    """A failed condition at tick 29 starts the 30 again. A busy blip keeps the case (its posts, their distance); a load
    or an engine starts a new one."""
    back = dict(unlocked=lambda r: r.w32(r.ll["unlock"], 0), spillover=lambda r: r.mu.mem_write(FR.SPILL, b"\0"),
                state=lambda r: r.mu.mem_write(CORE + FR.STATE_OFF, b"\x02"), busy=lambda r: r.mu.mem_write(BUSY, b"\0"),
                no_core=lambda r: r.w32(CORE_PTR, CORE), loaded=lambda r: r.w32(r.ll["last"], 0),
                own_block=lambda r: r.set_record(20, -1))
    for lite in (False, True):
        for why, undo in back.items():
            rig = watched(lite)
            rig.run(29)
            NO_POST[why](rig)
            rig.tick()
            undo(rig)
            t0 = rig.ntick
            rig.run(29)
            assert not rig.posts, (lite, why)
            rig.tick()
            assert post_ticks(rig, t0) == [30], (lite, why)
        rig = watched(lite)
        t0 = rig.ntick
        for _ in range(12):                                 # busy again and again: still 5 posts at most, 100 apart
            rig.run(60)
            NO_POST["busy"](rig)
            rig.tick()
            back["busy"](rig)
        rig.run(200)
        ts = post_ticks(rig, t0)
        assert len(ts) == 5 and all(b - a >= 100 for a, b in zip(ts, ts[1:])) and rig.sb(WATCH) >> 24 == 1, ts
        NO_POST["loaded"](rig)
        rig.tick()
        back["loaded"](rig)
        rig.run(40)
        assert len(rig.posts) == 6


def test_watch_only_in_idle():
    """No notice while a cycle runs or with AFB off; the watch leaves store_idle's calls as they are."""
    rig = started(Rig(release=True))
    rig.w32(rig.ll["last"], 0)
    gen_bump(rig)
    assert rig.run_until(lambda r: r.st() == 7), "no push stage"
    rig.set_record(16, -1)
    for st in (5, 6, 7, 8, 10, 12):
        rig.w32(afb_base() + rig.syms["afb_data"], st)
        before = [rig.d(o) for o in range(WD, WD + 16, 4)]
        rig.call(rig.lsn[2] & ~1, 3, 0)
        assert not rig.posts and [rig.d(o) for o in range(WD, WD + 16, 4)] == before, st
    for lite in (False, True):
        rig = watched(lite, idle_stub=True)
        t0, n = rig.ntick, len(rig.log)
        rig.run(60)
        calls = _idle_by_tick(rig, n)
        assert len(rig.posts) == 1 and all(calls[t] == [0, 1] for t in range(t0 + 1, t0 + 61)), calls


WD = 0x88                                    # the watch's words in the Full-alone variant (D_WTICK)


def test_watch_beside_the_lite_feed():
    """Lites waiting for both pools: the same sends in the same ticks and the same pools with the watch at work as with
    LAST 0xff (the watch silent)."""
    out = []
    for last in (0xFF, 0):
        rig = watched(lite=True, last=last)
        rng = random.Random(3)
        for n in range(1, 9):
            rig.lite_store[n] = (bytes(rng.randrange(256) for _ in range(NS.LITE_PLEN)), 2)
        rig.sb_w(NS.SB_OFF["TREADY"], 1)
        for i in range(8):
            rig.mu.mem_write(NS.TITLE + 64 * i, struct.pack("<I", NS.TITLE_TAG << 24 | 1 << 8 | 1 | 1 << 2))
        for o in range(4):
            rig.sb_w(NS.SB_OFF["LDIRTY"] + 4 * o, M32)
        t0, n0 = rig.ntick, len(rig.pushes)
        rig.run(600)
        out.append(([(p["tick"] - t0, p["dsp"], p["hdr"], p["data"]) for p in rig.pushes[n0:]], rig.pool, len(rig.posts),
                    rig.sb(NS.SB_OFF["LCNT"])))
    assert out[0][2] == 0 and out[1][2] == 5 and len(out[0][0]) >= 8 * 2, (out[0][2], out[1][2], len(out[0][0]))
    assert out[0][0] == out[1][0] and out[0][1] == out[1][1] and out[0][3] == out[1][3]


def test_watch_info_word():
    """INFO 37's 7th word (nam_store.build with NAM_AFB): two bytes of the lite command module, no other, and none in a
    build without NAM_AFB."""
    env = {k: "1" for k in ("NAM_STORE_CMD", "NAM_STORE_EMMC", "NAM_STORE_LITE")}
    plain, full = (NS.build(0x10020000, 0x10030000, e)[0] for e in (env, dict(env, NAM_AFB="1")))
    feat = NS.load("cmd", True)[1]["nc_feat"]
    diff = [(a, b) for i, (a, b) in enumerate(zip(plain, full)) if a != b and not feat <= i < feat + 4]
    assert len(plain) == len(full) and sorted(diff) == [(0, WATCH), (0x96, 0x97)], diff


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


# ================================================================================================= mutants
def _patch_insn(code, start, end, pred, repl, nth=0):
    """Replace the (nth + 1)-th instruction in [start, end) for which pred(mnemonic, op_str) holds by repl(size)."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    for i in md.disasm(bytes(code[start:end]), start):
        if pred(i.mnemonic, i.op_str) and not (nth := nth - 1) + 1:
            out = bytearray(code)
            out[i.address:i.address + i.size] = repl(i.size)
            return bytes(out)
    raise AssertionError("mutant site not found")


def _nth(mn, k):
    """The k-th (1-based) instruction whose mnemonic starts with mn."""
    seen = []

    def pred(m, op):
        if m.startswith(mn):
            seen.append(1)
            return len(seen) == k
        return False
    return pred


def _after(m1, op1, mn, after_blx=False):
    """The first instruction starting with mn after the first (blx, then) m1 op1."""
    st = {"blx": not after_blx, "hit": False}

    def pred(m, op):
        if not st["blx"]:
            st["blx"] = m == "blx"
            return False
        if not st["hit"]:
            st["hit"] = m == m1 and op == op1
            return False
        return m.startswith(mn)
    return pred


def _nop(size):
    return b"\x00\xbf" * (size // 2)


def AFB_END():
    return A.load()[1]["afb_sread"]


def _sym_range(name):
    syms = A.load()[1]
    s = syms[name]
    nxt = min(v for v in syms.values() if v > s)
    return s, nxt


def mutants():
    """[(name, module bytes or None, lock or None, the tests that must fail)]"""
    out = []
    t = dict(tab())
    runs = list(t["runs"])
    runs[0] = (runs[0][0] + 1, runs[0][1])             # the merge run table off by one (position)
    out.append(("runs: first run's position + 1", A.build(lock_info(lock_module()[1]), tab=dict(t, runs=runs)), None,
                [test_merge_capture, test_merge_random]))
    runs = list(t["runs"])
    runs[40] = (runs[40][0], runs[40][1] - 1)          # ... a length - 1 (the next run's raw index shifts)
    runs[41] = (runs[41][0], runs[41][1] + 1)
    out.append(("runs: a length off by one", A.build(lock_info(lock_module()[1]), tab=dict(t, runs=runs)), None,
                [test_merge_capture, test_merge_random]))
    base = afb_module()
    s, e = _sym_range("entries_ok")
    seen = []

    def size_cmp(m, op):                                 # the second bhi after "cmp r2, r1": offset + size > cap
        if m.startswith("bhi"):
            seen.append(1)
            return len(seen) == 4
        return False
    out.append(("cap: entry end compare removed", _patch_insn(base, s, e, size_cmp, _nop), None, [test_cap_refusal]))
    s, e = _sym_range("cap_check")
    hits = []

    def full_cmp(m, op):                                 # cmp r5, r0 (== 0x400000); bne cc_offv
        if m == "cmp" and op == "r5, r0":
            hits.append(1)
            return False
        return bool(hits) and m.startswith("bne")
    out.append(("cap: 0x400000 compare removed", _patch_insn(base, s, e, full_cmp, _nop), None, [test_cap_refusal]))
    s, e = _sym_range("st_hold")
    out.append(("AFB: HOLD := 1 removed", _patch_insn(base, s, e, lambda m, op: m == "str" and op == "r0, [r1]", _nop),
                None, [test_order_hold_standby_tick_push_map, test_push_during_preset_load]))
    s, e = _sym_range("m_final")
    out.append(("AFB: HOLD := 0 removed", _patch_insn(base, s, e, lambda m, op: m == "str" and op == "r0, [r1]", _nop),
                None, [test_order_hold_standby_tick_push_map, test_push_during_preset_load]))
    s, e = _sym_range("st_idle")
    dg = []

    def gen_cmp(m, op):                                  # the bne after "ldr r2, [r11, #D_DGEN]; cmp r5, r2"
        if m == "cmp" and op == "r5, r2":
            dg.append(1)
            return False
        return bool(dg) and m.startswith("bne")
    out.append(("AFB: the GEN compare removed", _patch_insn(base, s, e, gen_cmp, _nop), None,
                [test_gen_repush, test_flip_req]))
    s, e = _sym_range("m_final")

    def dgen_store(m, op):                               # str r0, [r11, #0x70] (D_DGEN) in m_done
        return m.startswith("str") and op == "r0, [fp, #0x70]"
    out.append(("AFB: GEN served not recorded", _patch_insn(base, s, AFB_END(), dgen_store, _nop), None,
                [test_gen_repush, test_flip_req]))
    s, e = _sym_range("ent_watch")
    out.append(("M1: the late entry's end compare removed", _patch_insn(base, s, e, _nth("bhi", 4), _nop), None,
                [test_late_entry_off]))
    out.append(("M1: the count-change test removed", _patch_insn(base, s, e, _nth("bne", 1), _nop),
                None, [test_late_entry_off]))
    s, e = _sym_range("cap_check")
    out.append(("M1: the cap without the record's mutex (busy ignored)", _patch_insn(
        base, s, e, _after("cmp", "r0, #0", "bne", after_blx=True), _nop), None, [test_cap_under_record_mutex]))
    s, e = _sym_range("t_cap")
    out.append(("L3: the HOLD budget's fail_cycle removed", _patch_insn(base, s, e, lambda m, op: m == "bl", _nop),
                None, [test_hold_budget]))
    s, e = _sym_range("restore")
    out.append(("L3: the restore's setParam removed", _patch_insn(base, s, AFB_END(), _nth("blx", 4), _nop), None,
                [test_hold_budget, test_late_entry_off]))
    code, ll = lock_module(hold=True)
    f = ll["follow"] - lock_args()[0]
    mut = _patch_insn(code, f, f + 0x80, lambda m, op: m == "movs" and op == "r0, #3", _nop)
    out.append(("lock: H3's HOLD test removed", None, (mut, ll), [test_h3_hold, test_push_during_preset_load]))
    # ---- the release profile's Model = slot and the store's idle calls
    s, e = _sym_range("st_idle")
    out.append(("IDLE: FN_IDLE(0)'s 1 ignored (no gate)", _patch_insn(base, s, e, _after("cmp", "r0, #1", "beq"), _nop),
                None, [test_idle_called_at_every_exit, test_boot_mount_gate, test_boot_standalone_plays_slot]))
    out.append(("IDLE: C_SELM ignored (the debug twin polls)", _patch_insn(base, s, e, lambda m, op: m == "cbz", _nop),
                None, [test_release_model_poll]))
    out.append(("IDLE: the poll tick goes on", _patch_insn(base, s, e, _after("cmp", "r0, #0", "bne"), _nop),
                None, [test_release_model_poll, test_bounded_per_tick_release]))
    s, e = _sym_range("t_ret")
    out.append(("IDLE / OFF: the exit's FN_IDLE(1) removed", _patch_insn(base, s, e, lambda m, op: m == "bl", _nop),
                None, [test_idle_called_at_every_exit, test_relock_20s_no_host]))
    s, e = _sym_range("afb_tick")
    out.append(("OFF: no store_idle", _patch_insn(base, s, e, _after("cmp", "r0, #0xc", "beq"), _nop),
                None, [test_idle_called_at_every_exit, test_relock_20s_no_host]))
    s, e = _sym_range("idle_call")
    out.append(("FN_IDLE: called without the state block's MAGIC", _patch_insn(base, s, e, _nth("bne", 1), _nop),
                None, [test_idle_called_at_every_exit]))
    out.append(("FN_IDLE: called through a 0 entry", _patch_insn(base, s, e, lambda m, op: m == "cbz", _nop),
                None, [test_idle_called_at_every_exit]))
    s, e = _sym_range("model_poll")
    out.append(("poll: SEL not written", _patch_insn(base, s, e, lambda m, op: m.startswith("str") and op == "r4, [sl, #0xc]",
                                                     _nop), None, [test_release_model_selects_slot]))
    out.append(("poll: no 1..128 range (Model 129 -> SEL 129)", _patch_insn(
        base, s, e, lambda m, op: m == "cmp" and op == "r0, #0x7f", lambda n: b"\xff\x28"), None,
        [test_release_model_selects_slot]))
    out.append(("poll: every tick (MODEL_POLL not reloaded)", _patch_insn(
        base, s, e, lambda m, op: m.startswith("str") and op == "r0, [fp, #0x84]", _nop, nth=1), None, [test_release_model_poll]))
    out.append(("poll: GETM with the core busy", _patch_insn(base, s, e, _after("cmp", "r0, #0", "bne"), _nop), None,
                [test_release_model_poll]))
    out.append(("poll: a refused GETM taken as Model -1 (SEL 0)", _patch_insn(base, s, e, lambda m, op: m == "blt", _nop),
                None, [test_release_model_poll]))
    out.append(("poll: GETM with no Full on path 1", _patch_insn(base, s, e, _nth("beq", 1), _nop), None,
                [test_release_model_poll]))
    code, ll = lock_module(hold=True, release=True)
    m = ll["map"] - lock_args()[0]
    mut = bytearray(code)
    off = (ll["m_ret"] - (ll["map"] + 4)) // 2         # MAP's `b m_4` -> `b m_ret` (r0 unchanged: Model = engine)
    mut[m:m + 2] = struct.pack("<H", 0xE000 | (off & 0x7FF))
    out.append(("lock (release): MAP -> the Model itself", None, (bytes(mut), ll),
                [test_lock_map_profiles, test_release_model_selects_slot]))
    return out


def run_mutants():
    import test_store_emmc as TS
    TS.segments()                                       # a skipped test is no kill: refuse (Skip) without the image
    orig_init = Rig.__init__
    killed, survived = [], []
    for name, module, lock, tests in mutants():
        def patched(self, module_=module, lock_=lock, **kw):
            kw.setdefault("module", module_)
            kw.setdefault("lock", lock_)
            orig_init(self, **kw)
        Rig.__init__ = patched
        res = []
        for t in tests:
            try:
                t()
                res.append((t.__name__, "passed"))
            except TS_Skip:
                Rig.__init__ = orig_init
                raise                                   # not a kill: the run is not valid
            except Exception as ex:                    # noqa: BLE001  (a kill: any failure of the suite)
                res.append((t.__name__, f"FAILED ({type(ex).__name__})"))
        Rig.__init__ = orig_init
        ok = any(r[1] != "passed" for r in res)
        (killed if ok else survived).append(name)
        print(f"mutant {'KILLED  ' if ok else 'SURVIVED'} {name}: " + ", ".join(f"{a} {b}" for a, b in res))
    print(f"mutants: {len(killed)} killed, {len(survived)} survived")
    return not survived


def main(argv):
    if "--assemble-check" in argv:
        A.assemble(check=True)
        print("nam_afb.s assembles to the committed .bin / .json")
    if "--mutate" in argv:
        try:
            ok = run_mutants()
        except Skip as ex:
            print(f"SKIP --mutate: not run, a resource is missing: {ex}")
            sys.exit(0)
        sys.exit(0 if ok else 1)
    names = [a for a in argv if not a.startswith("--")]
    tests = [t for t in TESTS if not names or t.__name__ in names]
    failed = skipped = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except TS_Skip as ex:
            skipped += 1
            print(f"SKIP {t.__name__}: {ex}")
        except Exception:                               # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    if "bounds" in _CACHE:
        w, b = _CACHE["bounds"]
        print(f"per-tick worst calls: {w}; most AFB basic blocks in one tick: {b}")
    print(f"{len(tests) - failed - skipped} passed, {failed} failed" + (f", {skipped} skipped" if skipped else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
