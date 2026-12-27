"""metro_m4 (the metronome's tempo follower and tap hook, part 1 of the M4 module) in the emulator (cortex-m4) on the
real main program: the stock 3.80 (HX_FLOOR_HXF) and, when METRO_IMAGE_HXF names it, a Look A + NAM Full image, with
the module (metronome.build, the image's own bytes at the sites) in the tables' hole. Crash and hang guards only:
- metro_tick runs the real tempo getter 0x2813aefc (as the TAP strip does): the period follows the core's preset or
  global BPM by its source flag, is written only on a change, never for a failed read (the core not ready), a bad
  tag or a BPM out of range; In Tuner Mute;
- the tap hook (mc_init's trampoline) on the real tapTempo_onTap: every path (external clock, first tap, 8-tap average
  that sets the tempo) makes the same writes from stock code, returns the same r0 and sp, keeps r4..r11, and adds
  one to ctl.restart while following."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,  # noqa: E402
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)
from upstream import TOOLS  # noqa: E402

sys.path.insert(0, TOOLS)
import metro_emu as E  # noqa: E402
import metro_m4 as M  # noqa: E402

IMAGES = [p for p in (os.environ.get("HX_FLOOR_HXF"), os.environ.get("METRO_IMAGE_HXF")) if p]
CTL = E.CTL
RET, SP = 0x29B00000, 0x29E00000
LISTS = 0x2808C244                              # ui_addListenerNamed's literal: the listener lists (8 B a class)
GV_TABLE, EXT_FLAG = 0x284E80AC, 0x2818A32C
CORE_PTR, CORE, CORE_STATE = 0x284E5758, 0x284E03C0, 0x284C9460     # the core object and the app state (+8 == 2)
TIMER = 0x40085008                              # the microsecond counter the tap routine reads
APP_STARTED, TUNER_NODE = 0x28185321, 0x28175340
BSS, BSS_END = 0x28156D20, 0x285A3210            # the stock's zeroed data in SDRAM, cleared by the reset code
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
         UC_ARM_REG_R11)


class Floor:
    def __init__(self, image, hooked=True, core=True):
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000), (0x40000000, 0x100000)):
            mu.mem_map(b, s)
        for dst, seg in E.segments(image):
            mu.mem_write(dst, seg)
        mu.mem_write(BSS, bytes(BSS_END - BSS))             # as the reset code does: Look A's stored parts lie in there
        self.code, self.syms = E.module(image)
        self.stock_tap = E.image_stock(image)[M.HOOK_AT]
        self.data_at = self.syms["metro_data"]
        mu.mem_write(E.AT, self.code)
        self.lists = self.get(LISTS)
        for c in range(7):                                  # the boot's empty lists: a sentinel pointing at itself
            h = self.lists + 8 * c
            self.put(h, h)
            self.put(h + 4, h)
        self.mu.mem_write(APP_STARTED, b"\x01")
        self.setting(14, 1, 1)                              # for the tap routine
        self.put(CORE_PTR, CORE if core else 0)             # (the tap tests: no core, so its sends stop short of
                                                            # the RTOS queues the emulator has no boot state for)
        self.mu.mem_write(CORE_STATE + 8, b"\x02")
        self.mu.mem_write(CORE + 0x10, b"\x02")
        self.tempo(0, 3, 120.0)
        self.tempo(1, 3, 120.0)
        self.source(0)
        mu.mem_write(CTL, bytes(20))
        self.writes = []
        self.pcs = set()

        def on_write(u, access, addr, size, value, _):           # stock's writes: not the stack, the blob or ctl
            if not (SP - 0x4000 <= addr < SP or E.AT <= addr < E.AT + len(self.code) or CTL <= addr < CTL + 20):
                self.writes.append((addr, size, value & ((1 << 8 * size) - 1)))
        mu.hook_add(UC_HOOK_MEM_WRITE, on_write)
        mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: self.pcs.add(a))
        self.call(self.syms["mc_init"])                     # the boot stub's call: the listener, both trampolines
        assert self.read(M.HOOK_AT, 8) == M.hook(self.syms)
        if not hooked:
            mu.mem_write(M.HOOK_AT, self.stock_tap)

    def put(self, addr, value):
        self.mu.mem_write(addr, struct.pack("<I", value & 0xFFFFFFFF))

    def get(self, addr):
        return struct.unpack("<I", self.mu.mem_read(addr, 4))[0]

    def read(self, addr, n):
        return bytes(self.mu.mem_read(addr, n))

    def setting(self, sid, tag, value):
        rec = GV_TABLE + 40 * sid
        self.mu.mem_write(rec + 8, bytes([tag]))
        self.mu.mem_write(rec + 12, struct.pack("<f" if isinstance(value, float) else "<I", value))

    def tempo(self, glob, tag, bpm):                         # the core's packed {u8 tag; f32} BPMs
        self.mu.mem_write(CORE + (0x1269 if glob else 0x126E), bytes([tag]) + struct.pack("<f", bpm))

    def source(self, glob):
        self.mu.mem_write(CORE + 0x1268, bytes([glob]))

    def data(self):
        return dict(zip(M.DATA, struct.unpack(f"<{len(M.DATA)}I", self.read(self.data_at, 4 * len(M.DATA)))))

    def ctl(self, name):
        return self.get(CTL + M.CTL_OFFS[name])

    def call(self, at, r0=0, r1=0):
        mu = self.mu
        for k, r in enumerate(SAVED):
            mu.reg_write(r, 0x1000 + k)
        mu.reg_write(UC_ARM_REG_R0, r0)
        mu.reg_write(UC_ARM_REG_R1, r1)
        mu.reg_write(UC_ARM_REG_SP, SP)
        mu.reg_write(UC_ARM_REG_LR, RET | 1)
        self.writes.clear()
        self.pcs.clear()
        mu.emu_start(at | 1, RET, count=200000)
        assert mu.reg_read(UC_ARM_REG_PC) == RET
        assert mu.reg_read(UC_ARM_REG_SP) == SP
        assert [mu.reg_read(r) for r in SAVED] == [0x1000 + k for k in range(len(SAVED))]
        return mu.reg_read(UC_ARM_REG_R0)

    def init(self, follow=1, mute=0):
        """metro_core's words: follow, In Tuner Mute, the last period cleared."""
        self.put(self.data_at + M.OFF["follow"], follow)
        self.put(self.data_at + M.OFF["mute"], mute)
        self.put(self.data_at + M.OFF["last"], 0)

    def tick(self):
        assert self.call(self.syms["metro_tick"]) == 0


@pytest.fixture(params=IMAGES or [None], ids=lambda p: os.path.basename(p) if p else "none")
def image(request):
    if not request.param:
        pytest.skip("set HX_FLOOR_HXF to the stock 3.80 .hxf")
    return request.param


def test_hook_bytes(image):
    f = Floor(image)
    h = M.hook(f.syms)
    assert h[:4] == bytes.fromhex("dff800f0") and struct.unpack("<I", h[4:])[0] == f.syms["metro_tap"] | 1
    assert M.HOOK_AT % 4 == 0 and f.data()["ctl"] == CTL and f.data()["follow"] == 0


@pytest.mark.parametrize("glob", [0, 1])
def test_tick_follows_the_core_tempo(image, glob):
    f = Floor(image)
    f.init()
    f.source(glob)
    f.tempo(1 - glob, 3, 200.0)                              # the other one: must not be used
    f.tempo(glob, 3, 97.3)
    f.tick()
    assert f.ctl("period") == M.period(97.3) == 29599
    assert f.data()["writes"] == 1 and f.data()["bpm"] == struct.unpack("<I", struct.pack("<f", 97.3))[0]
    for _ in range(3):
        f.tick()
    assert f.data()["writes"] == 1                           # only on a change
    for bpm in (120.0, 40.0, 240.0, 20.0, 300.0, 133.33):
        f.tempo(glob, 3, bpm)
        f.tick()
        assert f.ctl("period") == M.period(bpm), bpm
    assert f.data()["bad"] == 0


@pytest.mark.parametrize("tag, bpm", [(1, 120.0), (3, 19.9), (3, 300.5), (3, 400.0), (3, float("nan")), (3, float("inf")),
                                      (3, 0.0), (3, -120.0), (3, 1e-40)])
def test_tick_bad_values_write_nothing(image, tag, bpm):
    f = Floor(image)
    f.init()
    f.put(CTL + 4, 0x1234)
    f.tempo(0, tag, bpm)
    f.tick()
    assert f.ctl("period") == 0x1234 and f.data()["bad"] == 1 and f.data()["writes"] == 0


@pytest.mark.parametrize("where, value", [(CORE + 0x10, 3), (CORE + 0x10, 0), (CORE_STATE + 8, 1)])
def test_tick_core_not_ready_writes_nothing(image, where, value):
    f = Floor(image)
    f.init()
    f.put(CTL + 4, 0x1234)
    f.mu.mem_write(where, bytes([value]))
    f.tick()
    assert f.ctl("period") == 0x1234 and f.data()["bad"] == 1


def test_tick_guards(image):
    f = Floor(image)
    f.put(CTL + 4, 0x1234)
    f.init(0)                                                # not following
    f.tick()
    assert f.ctl("period") == 0x1234 and f.data()["ticks"] == 1
    f.init()
    f.tick()
    assert f.ctl("period") == 24000


def test_in_tuner_mute(image):
    f = Floor(image)
    f.init(1, 1)
    f.put(CTL, 1)
    f.tick()
    assert f.ctl("on") == 1
    f.put(TUNER_NODE, f.get(TUNER_NODE) | 1)
    f.tick()
    assert f.ctl("on") == 0 and f.data()["muted"] == 1
    f.tick()
    assert f.ctl("on") == 0
    f.put(TUNER_NODE, f.get(TUNER_NODE) & ~1)
    f.tick()
    assert f.ctl("on") == 1 and f.data()["muted"] == 0
    f.put(TUNER_NODE, 1)
    f.tick()
    f.init(0, 1)                                             # not following while muted: the click's on comes back
    f.tick()
    assert f.ctl("on") == 1 and f.data()["muted"] == 0
    f.init(1, 0)                                             # Keep: the tuner changes nothing
    f.tick()
    assert f.ctl("on") == 1


def taps(f, times):
    out = []
    for t in times:
        f.put(TIMER, t)
        r0 = f.call(M.HOOK_AT)
        ran = {a for a in f.pcs if not (E.AT <= a < E.AT + len(f.code) or M.HOOK_AT <= a < M.HOOK_AT + 8)}
        out.append((r0, list(f.writes), ran))
    return out


@pytest.mark.parametrize("path", ["external", "first", "average"])
def test_tap_hook_keeps_stock(image, path):
    times = {"external": [5_000_000], "first": [5_000_000], "average": [5_000_000 + 500_000 * k for k in range(10)]}[path]
    runs = []
    for hooked in (False, True):
        f = Floor(image, hooked, core=False)
        f.init()                                             # both initialised: only the hook differs
        if path == "external":
            f.mu.mem_write(EXT_FLAG, b"\x01")
        runs.append((taps(f, times), f))
    (stock, fs), (ours, fh) = runs
    assert ours == stock                                     # the same writes from stock code, the same r0
    assert fh.ctl("restart") == len(times) and fh.data()["taps"] == len(times)
    if path == "average":
        assert 0x28150914 in stock[-1][2]                    # the tempo was set (setting 16, Tempo Select 1)
    if path == "external":
        assert 0x281481D0 in stock[0][2] and 0x28150914 not in stock[0][2]   # only the tap event
    fh.mu.mem_write(M.HOOK_AT, fh.stock_tap)                 # then all of stock's SDRAM and the AHB SRAM but ctl agree
    fh.put(CTL + 16, 0)
    for lo, n in ((0x28000000, 0x1900000), (0x20000000, 0x10000), (0x40000000, 0x100000)):
        assert fs.read(lo, n) == fh.read(lo, n), hex(lo)


def test_tap_hook_paused_counts_nothing(image):
    """Not following (Metronome Off): the trampoline is inert, the same writes and r0 as stock's."""
    runs = []
    for hooked in (False, True):
        f = Floor(image, hooked, core=False)
        f.init(0)
        runs.append(taps(f, [5_000_000]))
    assert runs[0] == runs[1] and f.ctl("restart") == 0 and f.data()["taps"] == 0
