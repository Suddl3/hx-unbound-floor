"""Browsing settings: the block picker (m4/browse_picker.c with the core), in the emulator on the stock file and, with
BROWSE_IMAGE_HXF (a BROWSE=0 --mix MNLFI build), with Look A: the module and its hooks written into the image's memory as a
build writes them (test_browse_core.place; a BROWSE=1 image is also tested with its own), the firmware's own views,
listeners and ticks (browse_emu), and here its own model core too, on the file's model database: every load runs to the
DSP link's port, which takes the messages.

With every setting at Default the traces equal those of the same steps without the module.
(-p no:faulthandler hides the "access violation" lines Windows shows while the emulator maps its memory.)"""
import copy
import functools
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
if not os.environ.get("HX_FLOOR_HXF"):
    pytest.skip("needs HX_FLOOR_HXF", allow_module_level=True)
import browse  # noqa: E402
import browse_emu as be  # noqa: E402
import browse_settings as B  # noqa: E402
import test_browse_core as core  # noqa: E402
import test_browse_stock as stock  # noqa: E402
from unicorn import UC_HOOK_CODE, arm_const  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_PC, UC_ARM_REG_R3, UC_ARM_REG_SP)

UP, DOWN, LEFT, RIGHT, JOY_PRESS, ACTION = 8, 9, 10, 11, 19, 5
WHEEL = stock.KNOB_WHEEL
VIEW = be.BROWSER
CATEGORIES, TYPES, MODELS, SPLIT, INPUT, OUTPUT, FAVORITES, REPLACE = range(8)

# the model core's start: the model database and the graph library (entries 4 and 5) as streams, the DSP link, the core
DB_OPEN, LINK_INIT, ROOT_GRAPH, ROOT_CLASS = 0x28156B30, 0x28156A48, 0x281569C8, 0x28156D08
LIB_INIT, CORE_NEW, STORE_INIT, COSTS, LISTENERS = 0x28137B04, 0x28137BCC, 0x281474CC, 0x2814BB30, 0x28137EC0
DB_STREAM, LIB_STREAM, LINK = 0x282C5780, 0x282C57EC, 0x282C580C
LINK_CTX, LINK_CTX_SIZE, CACHE, CACHE_READY = 0x28156D28, 0xA4A8, 0x5484, 0x5010
PORT_INIT, PORT_OK = 0x10011818, (0x10011760, 0x10011750)
TASK_NEW, CARD_READ, CARD_WRITE, PARTITIONS = 0x10088CB4, 0x1000504C, 0x10005194, 0x2811619C
EVENT_POST = 0x280F7CF0                                                # (kind 1: a core notice, 0xa8 bytes)
STUB, ZERO, SENT, PORT_TABLE, SCRATCH = 0x29A02000, 0x29A02400, 0x29A02410, 0x29A02440, 0x29A01000
ASSIGN, DESC, ITEM_DESC, REFRESH, BLOCK_RECORD = 0x28148A84, 0x28148CCC, 0x28147B7C, 0x2814BABC, 0x281384B0
CLEAR, BYPASS, AVAILABLE, MOVE = 0x281392F4, 0x2813A894, 0x28147B34, 0x28138CD0
SNAPSHOT, SNAPSHOTS, SNAPSHOT_INIT = 0x280DB1EC, 0x2818DBDC, 0x280DC178 # (the snapshots, number): recall
PEDAL_CLEAR = (0x280A94B4, 0x280A9530)                                 # (the controllers, block): its pedals, its bypass by one
COMMAND_CENTER = 0x280EA0CC                                            # its part of a recall (not set up here)
INSPECTOR_MODE = 0x28185254 + 0x60                                     # 1: move mode
CAB_LINK = 0x88                                                        # the two cabs of a dual one change together
TYPE_COUNT, MODEL_COUNT = 0x28147848, 0x2814781C
PRESET_LOAD, PRESET_LOAD_BODY = 0x28104484, 0x28104488
PANEL_KEY, PANEL_KNOB, PANEL_KEY_REST, PANEL_KNOB_REST = 0x280AFFFC, 0x280AE6D8, 0x280B0000, 0x280AE6DC
USER_DEFAULTS = {0x28126F0C: UC_ARM_REG_R1, 0x28126FDC: UC_ARM_REG_R2}  # the player's own defaults for a model: into this
FAV_SIZE, FAV_RECORD, FAV_COUNT = 0x150, 0x2C, 0xA800
CORE_CALLS = tuple(a for a in be.CALLS if a not in (0x28104484, 0x280B224C))   # these run here
READS = (0x28138774, 0x28138680)                                       # (and these two only read a block's model)


@functools.lru_cache(None)
def module(phase):
    return browse.build(phase, names=("br_waiting", "br_block_context", "br_model_name", "br_drop", "br_waits"))


@functools.lru_cache(None)
def entries(path):
    data, _ = be.me.pa.load_l6ia_from_any(path)
    return functools.lru_cache(None)(lambda i: bytes(be.me.pa.get_entry_swapped(data, i)))


class Picking(be.Rig):
    """The rig with the model core running (so the rig's own model of it stays off) and, unless plain, the module in its place
    and the hooks written. keep() and back_to_start() spare a test the start."""
    plain, phase = False, 2

    def __init__(self, image, plain=False):
        self.plain, self.core_notices, self.nothing_fits = plain, [], False
        self.pedals_cleared, self.switches = [], False                  # switches: the footswitches are set up
        super().__init__(image)
        self.recording = False
        self._start_core()
        self.flush()
        self.call(be.HOME_REFRESH, be.HOME, count=40_000_000)
        self.flush()
        self.calls.clear()
        self.recording = True

    def _at(self, at, hook):
        if at != be.BLOCK_IS_DUAL:                                      # (the core knows)
            super()._at(at, hook)

    def _replace(self):
        if self.plain:
            core.place(self, None)
        else:
            phase = browse.PHASE if isinstance(self.path, core.Own) else self.phase
            self.syms = core.place(self, phase, *module(phase))
        super()._replace()
        self._at(be.me.NOTIFY, lambda u, a, s, _: self._back(u))        # (a setting's notice to the core)
        self._at(EVENT_POST, self._event)
        self._at(PRESET_LOAD_BODY, self._load_body)
        self._at(AVAILABLE, self._asked)
        self._at(COMMAND_CENTER, lambda u, a, s, _: self._back(u))

        def cleared(u, a, s, _):                                        # noted alone: the controllers are not set up here
            self.pedals_cleared.append(u.reg_read(UC_ARM_REG_R1))
            self._back(u)
        for at in PEDAL_CLEAR:
            self._at(at, cleared)

        def defaults(u, a, s, _):                                       # none saved (the file is not there)
            u.mem_write(u.reg_read(USER_DEFAULTS[a]), b"\x08\xff\xff\xff\xff" + bytes(0x122 - 5))
            self._back(u)
        for at in USER_DEFAULTS:
            self._at(at, defaults)

    def ask(self, at, *args, count=400_000_000):
        for reg, v in zip((UC_ARM_REG_R2, UC_ARM_REG_R3), args[2:]):
            self.mu.reg_write(reg, v)
        return self.call(at, *args[:2], count=count)

    def _start_core(self):
        mu, entry = self.mu, entries(self.path)
        streams = self.streams = []

        def stream(u, a, s, _):
            k, op = (a - STUB) // 0x10, (a - STUB) % 0x10 // 2
            st, r1, r2 = streams[k], u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2)
            if op == 0:
                got = st[0][st[1]:st[1] + r2]
                u.mem_write(r1, got)
                st[1] += r2
                u.reg_write(UC_ARM_REG_R0, len(got))
            elif op == 2:
                assert r2 == 0, r2
                st[1] = r1
                u.reg_write(UC_ARM_REG_R0, 0)
            else:
                raise AssertionError(f"stream operation {op}")
        mu.mem_write(STUB, b"\x70\x47" * 0x80)
        mu.hook_add(UC_HOOK_CODE, stream, begin=STUB, end=STUB + 0x1F)
        for obj, i in ((DB_STREAM, 4), (LIB_STREAM, 5)):
            k = len(streams)
            for j in range(8):
                self.put(STUB + 0x200 + 0x40 * k + 4 * j, STUB + 0x10 * k + 2 * j | 1)
            self.put(obj, STUB + 0x200 + 0x40 * k)
            streams.append([entry(i), 0])
        for at in PORT_OK + (CARD_WRITE,):
            self._at(at, lambda u, a, s, _: self._back(u))
        self._at(TASK_NEW, lambda u, a, s, _: self._back(u, 1))
        mu.mem_write(ZERO, b"\x00\x20\x70\x47")                         # return 0
        mu.mem_write(SENT, b"\x10\x46\x70\x47")                         # the link port takes everything: return the length
        for j in range(16):
            self.put(PORT_TABLE + 4 * j, (SENT if j == 1 else ZERO) | 1)

        def port(u, a, s, _):
            self.put(u.reg_read(UC_ARM_REG_R0), PORT_TABLE)
            self._back(u)
        self._at(PORT_INIT, port)
        parts = []
        for i in range(16):
            number, _, record = struct.unpack("<3I", mu.mem_read(PARTITIONS + 12 * i, 12))
            parts.append((number,) + struct.unpack("<3I", mu.mem_read(record, 12))[1:])

        def card(u, a, s, _):
            to, sector, n = (u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            got = b""
            for i, first, size in parts:
                if first <= sector < first + size:
                    got = entry(i)[(sector - first) * 512:(sector - first + n) * 512]
            u.mem_write(to, got + bytes(512 * n - len(got)))
            self._back(u)
        self._at(CARD_READ, card)

        def ok(at, *args):
            got = self.ask(at, *args)
            assert not got >> 31, (hex(at), hex(got))
        ok(DB_OPEN, DB_STREAM)
        ok(LINK_INIT, LIB_STREAM, 0, LINK)
        for i in (0, 1):
            client = LINK_CTX + LINK_CTX_SIZE * i + 0x10
            self.put(client + 4, client + 12)                           # (the client on its port)
            cache = LINK_CTX + LINK_CTX_SIZE * i + CACHE
            self.put(cache + 4, 0)
            self.put(cache + 8, 0x400)
            mu.mem_write(cache + CACHE_READY, b"\x01")
        for i in (0, 1):
            ok(ROOT_GRAPH, i)
        for i in (0, 1):
            ok(ROOT_CLASS, i, i)
        mu.mem_write(SCRATCH, bytes(0x400))
        ok(LIB_INIT, SCRATCH, SCRATCH + 0x100)
        ok(CORE_NEW, 0, SCRATCH + 0x200)
        ok(STORE_INIT, 0)
        ok(COSTS)
        for j in range(15):
            self.put(SCRATCH + 4 * j, 0x2808F709)                       # the app's own listener
        ok(LISTENERS, 0, SCRATCH, 0)
        self.call(SNAPSHOT_INIT, SNAPSHOTS, count=3_000_000)
        self.core_notices.clear()

    def _asked(self, u, at, size, _):
        """Does a model fit? The firmware's own answer, or no to all (the block's DSP is full)."""
        if self.nothing_fits:
            u.mem_write(struct.unpack("<I", u.mem_read(u.reg_read(UC_ARM_REG_SP), 4))[0], b"\0")
            self._back(u)

    def _load_body(self, u, at, size, _):
        """A preset load past the hook at its start: its effect, then out (its first two instructions undone)."""
        self._loaded(*self.pair)
        sp = u.reg_read(UC_ARM_REG_SP) + 0x1C
        u.reg_write(UC_ARM_REG_SP, sp + 20)
        u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp + 16, 4))[0] | 1)

    def external_preset(self, setlist, preset):
        """A load from elsewhere through the firmware's entry point, as a footswitch or MIDI makes it."""
        was, self.recording = self.recording, False
        self.call(PRESET_LOAD, setlist, preset)
        self.recording = was
        self.flush()

    def _event(self, u, at, size, _):
        if u.reg_read(UC_ARM_REG_R0) == 1:
            self.core_notices.append(bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1), 0xA8)))
        self._back(u)

    def _called(self, u, at, size, _):
        if at == PRESET_LOAD:
            self.pair = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
            return
        if at not in CORE_CALLS and not (at == RESTORE and self.switches):
            return super()._called(u, at, size, _)
        name, spec = be.CALLS[at]                                       # (from here on it runs)
        args = [u.reg_read(r) for _, r in zip(spec, (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))]
        if self.recording and at not in READS:
            self.calls.append((name, tuple(args), u.reg_read(UC_ARM_REG_LR) & ~1))

    def flush(self):
        for _ in range(20):
            if not self.core_notices:
                break
            self.mu.mem_write(be.NOTICE_BUF, self.core_notices.pop(0))
            self.call(be.FAN_OUT, be.NOTICE_BUF, count=40_000_000)
        assert not self.core_notices
        super().flush()

    def tick(self, n=1):
        """The other tasks (and Look A's frame) only where one left them something to do, and after the last."""
        for i in range(n):
            self.post(3, 0)
            if i == n - 1 or self.core_notices or self.notices or self.get(be.NAV_MASK):
                self.flush()

    # ---- the same start for every test ----
    def keep(self):
        self.start = [(b, bytes(self.mu.mem_read(b, s))) for b, s in be.me.REGIONS]
        self.start_regs = self.mu.context_save()
        self.start_state = copy.deepcopy({k: v for k, v in vars(self).items() if k not in ("mu", "syms", "start", "start_regs")})
        return self

    def back_to_start(self):
        """Memory, registers and the rig's own state as keep() found them (a test that adds hooks takes a rig of its own)."""
        for base, was in self.start:
            now = self.mu.mem_read(base, len(was))
            for at in range(0, len(was), CHUNK):
                if now[at:at + CHUNK] != was[at:at + CHUNK]:
                    self.mu.mem_write(base + at, was[at:at + CHUNK])
        self.mu.context_restore(self.start_regs)
        self.mu.ctl_flush_tb()
        kept = {k: v for k, v in vars(self).items() if k in ("mu", "syms", "start", "start_regs", "start_state")}
        streams = self.streams
        vars(self).clear()
        vars(self).update(copy.deepcopy(kept["start_state"]), **kept)
        for mine, was in zip(streams, self.streams):                    # (the stream hook holds this list)
            mine[:] = was
        self.streams = streams
        return self

    # ---- the joystick: the same steps in both looks ----
    def to(self, column):
        """To a column by the keys. Look A's grid: the types lie over the models, right of the categories are the models."""
        for _ in range(20):
            at = self.cursor()[0]
            if at == column:
                return self
            if not self.look_a:
                self.press(LEFT if at > column else RIGHT)
            elif at == TYPES:
                self.press(DOWN if column == MODELS else LEFT)
            else:
                self.press({CATEGORIES: RIGHT, MODELS: UP, FAVORITES: LEFT}[at])
        raise AssertionError((column, self.cursor()))

    def step(self, n=1):
        """n steps in the column, by the keys where one of them is a step of one, else by the wheel."""
        for _ in range(abs(n)):
            column = self.cursor()[0]
            keys = (DOWN, UP)
            if self.look_a and column not in (CATEGORIES, REPLACE):
                place = self.get(VIEW + 0x54 + (4 * self.half if column == MODELS else 0)) - self.byte(VIEW + 0x49)
                edge = column not in (TYPES, MODELS, FAVORITES) or column != TYPES and (place & 3) == (3 if n > 0 else 0)
                keys = (None, None) if edge else (RIGHT, LEFT)
            if keys[n < 0] is None:
                self.knob(WHEEL, 1 if n > 0 else -1)
            else:
                self.press(keys[n < 0])
        return self

    # ---- the chain and the block ----
    def quiet(self, at, *args):
        was, self.recording = self.recording, False
        got = self.ask(at, *args)
        self.recording = was
        return got

    def desc(self, block):
        """[(category, type, n)] of the block's model, two for a dual block; [] when it is empty."""
        assert self.quiet(DESC, 0, block, SCRATCH + 0x300) == 0
        d = self.read(SCRATCH + 0x300, 0x34)
        half = [(d[at], d[at + 1], struct.unpack_from("<I", d, at + 4)[0]) for at in (12, 32)]
        return [] if not half[0][0] else half[:1 + (d[0] != 0)]

    def assign(self, block, cat, kind, n):
        """A model put in a block from elsewhere (the editor), as one of the firmware's own loads."""
        assert not self.quiet(ITEM_DESC, cat, kind, n, SCRATCH + 0x300) >> 31
        self.quiet(REFRESH, 0, block)
        assert not self.quiet(ASSIGN, 0, block, SCRATCH + 0x300) >> 31, (cat, kind, n)
        self.flush()

    def favorite(self, cat, kind, n, at=18):
        """One more favorite: the model as the core holds it in a block (an empty one, emptied again)."""
        self.assign(at, cat, kind, n)
        i = self.get(be.NO_FAVORITES + FAV_COUNT)
        record = be.NO_FAVORITES + FAV_SIZE * i + FAV_RECORD
        self.quiet(BLOCK_RECORD, 0, at, record, 0x122)
        self.put(be.NO_FAVORITES + FAV_COUNT, i + 1)
        self.quiet(0x281392F4, 0, at)
        self.flush()
        return i

    def move(self, block, to):
        """A block moved from elsewhere; down to row B it makes the path's split."""
        assert not self.quiet(MOVE, 0, block, to) >> 31
        self.flush()

    def split(self, path=1):
        """Two blocks, the second moved down: the path has a split and a row B."""
        first = 20 * path - 19
        self.assign(first, *PLAIN)
        self.assign(first + 1, 4, 0, 1)
        self.move(first + 1, first + 11)
        return self

    def open(self, block, half=0):
        """The picker on a block (or the second half of a dual one)."""
        self.half = half
        self.home()
        self.external_select(block, half)
        self.press(JOY_PRESS)
        assert self.view() == 1 and self.byte(VIEW + 0x40), self.state()
        return self

    def cursor(self):
        """(column, what is highlighted in it)"""
        b = self.read(VIEW, 0x5C)
        column = b[0x43]
        at = (b[0x4F] if column in (CATEGORIES, INPUT, OUTPUT, REPLACE) else (b[0x4F], b[0x51]) if column == TYPES else
              (b[0x4F], b[0x51], b[0x54]) if column == MODELS else b[0x54])
        return column, at

    def set(self, blocks=None, back=None):
        if blocks is not None:
            self.setting("browse.blocks", {"now": 0, "click": 1}.get(blocks) if blocks in ("now", "click")
                         else B.DELAYS_MS.index(blocks, 2))
        if back is not None:
            self.setting("browse.back", B.BACK_MS.index(back))
        return self

    def waiting(self):
        self.put(SCRATCH + 0x380, 0)
        return self.get(SCRATCH + 0x380) if self.call(self.syms["br_waiting"], 1, SCRATCH + 0x380) else None

    def marks(self):
        """(faded, the loaded one's row)"""
        return self.byte(browse.MARKS + 5), struct.unpack("<h", self.read(browse.MARKS + 10, 2))[0]

    def loads(self):
        """What was called since. (After any change of a block the app notes that it is no favorite: not a load.)"""
        out = [c[:2] for c in self.calls if (c[0], c[1][2:]) != ("helixCore_setBlockFavorite", (0xFFFFFFFF,))]
        self.calls.clear()
        return out


IMAGES = core.images(2)
PLAIN, SECOND = (3, 0, 2), (14, 1, 2)                                   # a compressor, a dual cab
NAM = (12, 2, 0)                                                        # only in a build with it


CHUNK = 0x4000


@functools.lru_cache(None)
def started(path, own, plain):                      # (own apart: core.Own equals the path it is)
    return Picking(core.Own(path) if own else path, plain=plain).keep()


def picking(path, plain=False):
    return started(str(path), isinstance(path, core.Own), plain).back_to_start()


@pytest.fixture(params=IMAGES)
def rig(request):
    return picking(request.param)


def names(calls):
    return [c[0] for c in calls]


LOAD = ["block_assignModel", "helixCore_setBlockModel"]                 # (the first makes the second)
FAVORITE_LOAD = ["core_setBlockAtPosition", "helixCore_setBlockFavorite", "favorites_restoreAssigns"]


# ---- Default: the same steps with and without the module ----
K, W = "key", "wheel"
AS_NOW = {
    "empty block: categories, types, models": (None, 1, 0, [(K, k) for k in (DOWN, RIGHT, RIGHT, DOWN, DOWN, UP, LEFT, DOWN, RIGHT,
                                                DOWN, LEFT, LEFT, DOWN, RIGHT, RIGHT)] + [(W, 1), (W, 1), (W, -1), (K, JOY_PRESS)]),
    "a model: steps, press, again": (PLAIN, 1, 0, [(K, DOWN), (W, 2), (K, JOY_PRESS), (K, JOY_PRESS), (K, UP), (K, LEFT),
                                                   (K, RIGHT), (K, JOY_PRESS)]),
    "None": (PLAIN, 1, 0, [(K, LEFT), (K, LEFT), (K, UP), (K, UP), (K, JOY_PRESS)]),
    "dual cab, first half": (SECOND, 1, 0, [(K, DOWN), (K, DOWN), (K, UP), (K, JOY_PRESS)]),
    "dual cab, second half": (SECOND, 1, 1, [(K, DOWN), (K, DOWN), (K, LEFT), (K, RIGHT), (K, UP), (K, JOY_PRESS)]),
    "favorites": (PLAIN, 1, 0, [(K, LEFT), (K, LEFT), (K, UP), (K, UP), (K, RIGHT), (K, DOWN), (K, DOWN), (W, -1), (K, LEFT),
                                (K, RIGHT), (K, JOY_PRESS)]),
    "input": (None, 0, 0, [(K, DOWN), (K, DOWN), (W, 1), (K, UP), (K, JOY_PRESS)]),
    "output": (None, 9, 0, [(K, DOWN), (K, DOWN), (W, 1), (K, UP), (K, JOY_PRESS)]),
    "split": (None, 10, 0, [(K, DOWN), (K, DOWN), (W, 1), (W, 1), (K, UP), (W, -1), (K, JOY_PRESS)]),
    "path 2's input": (None, 20, 0, [(K, DOWN), (W, 1), (W, 1), (K, UP), (W, -1), (K, JOY_PRESS)]),
    "path 2's output": (None, 29, 0, [(K, DOWN), (W, 1), (W, 1), (K, UP), (W, -1), (K, JOY_PRESS)]),
    "a NAM Full model": (NAM, 1, 0, [(K, DOWN), (K, DOWN), (K, UP), (K, RIGHT), (K, DOWN), (K, RIGHT), (W, 1), (W, 1), (W, -1),
                                     (K, LEFT), (K, JOY_PRESS)]),
}


def picked(rig, name):
    """What each step did: the loads, the cursor, the model, the view and the own-notice flags."""
    model, block, half, steps = AS_NOW[name]
    if name == "favorites":
        rig.favorite(3, 0, 1)
        rig.favorite(14, 1, 3)
        rig.favorite(11, 0, 3)
    if name == "split":
        rig.split()
    if model:
        rig.assign(block, *model)
    rig.open(block, half=half)
    out = []
    for kind, v in [(None, 0)] + steps:
        if kind == K:
            rig.press(v)
        elif kind == W:
            rig.knob(WHEEL, v)
        rig.tick(3)
        calls = [(c[0], [v for v in c[1] if not 0x29000000 <= v < 0x2A000000], c[2]) for c in rig.calls]    # (no pointers)
        rig.calls.clear()
        out.append((calls, rig.cursor(), rig.desc(block) if block % 10 else None, rig.view(), rig.byte(VIEW + 0x4A),
                    rig.byte(VIEW + 0x41)))
    return out


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("name", list(AS_NOW))
def test_as_now_equals_stock(path, name):
    if name == "a NAM Full model" and not picking(path).look_a:
        pytest.skip("no such type in the stock file")
    ours = picking(path).set("now", 3000)                               # (Goes Back does nothing here)
    got, want = picked(ours, name), picked(picking(path, plain=True), name)
    assert got == want
    assert any(step[0] for step in want), "the steps load nothing"
    assert ours.waiting() is None and ours.marks()[0] == 0


# ---- models ----
def browsed(rig, mode, back=0):
    """A compressor in block 1, its list open and the highlight one further."""
    rig.set(mode, back)
    rig.assign(1, *PLAIN)
    rig.open(1).step()
    assert rig.loads() == [] and rig.cursor() == (MODELS, (3, 0, 3)) and rig.desc(1) == [PLAIN]
    assert rig.marks() == (1, 2) and rig.waiting() is not None
    return rig


def test_press_loads_and_stays_second_press_closes(rig):
    browsed(rig, "click").tick(400)
    assert rig.loads() == []
    rig.press(JOY_PRESS)
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 3)] and rig.view() == 1
    assert rig.waiting() is None and rig.marks() == (0, 3)
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0 and rig.desc(1) == [(3, 0, 3)]


def test_click_pick_calls_the_assign_stub_from_the_amp_lists_fourth_place(rig):
    """Blocks on Click: the held pick reaches the assign stub (0x28148a84) from Browsing's own call, not from one of the
    stock browser's three. Its return address is the one the amp list and the version knob take as a fourth browser
    call (amp_list.picker_return: D_RET4 / vk_ret4, test_amp_list's TestAssign runs al_assign with it)."""
    import amp_list
    lrs = []
    h = rig.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: lrs.append(u.reg_read(UC_ARM_REG_LR)), begin=ASSIGN, end=ASSIGN)
    try:
        browsed(rig, "click").tick(400)
        lrs.clear()
        rig.press(JOY_PRESS)
    finally:
        rig.mu.hook_del(h)
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 3)]
    here = bytes(rig.mu.mem_read(browse.BASE, browse.END - browse.BASE))     # the module this rig runs (a test's own
    want, how = amp_list.picker_return_in(here, browse.BASE)                 # compile or the prebuilt), as the build scans
    assert [hex(x) for x in lrs] == [hex(want)], how
    assert want not in amp_list.RETS


def test_delay_counts_from_the_last_move(rig):
    browsed(rig, 500).tick(49)
    rig.knob(WHEEL, 1)
    rig.tick(49)
    assert rig.loads() == [] and rig.desc(1) == [PLAIN]
    rig.tick()
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 4)] and rig.marks() == (0, 4) and rig.view() == 1
    rig.tick(120)
    assert rig.loads() == []


def test_press_before_the_delay_ends(rig):
    browsed(rig, 2000).tick(20)
    rig.press(JOY_PRESS)
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 3)] and rig.view() == 1
    rig.tick(250)
    assert rig.loads() == []


@pytest.mark.parametrize("mode", ["click", 500])
def test_back_on_the_loaded_model(rig, mode):
    browsed(rig, mode)
    rig.step(-1)
    assert rig.waiting() is None and rig.marks() == (0, 2)
    rig.tick(80)
    assert rig.loads() == []
    rig.press(JOY_PRESS)                                                # nothing waits: it closes
    assert rig.loads() == [] and rig.view() == 0


@pytest.mark.parametrize("mode", ["click", 500])
def test_open_category_and_pause_loads_nothing(rig, mode):
    rig.set(mode, 3000)
    rig.assign(1, *PLAIN)
    rig.open(1).to(CATEGORIES).step().to(MODELS)
    at = rig.cursor()
    assert at[0] == MODELS and at[1][0] == 4 and rig.waiting() is not None and rig.marks() == (1, -1)
    rig.tick(400)                                                       # (and it does not go back either)
    assert rig.loads() == [] and rig.cursor() == at and rig.desc(1) == [PLAIN]
    rig.press(JOY_PRESS)
    assert names(rig.loads()) == LOAD and rig.desc(1) == [at[1]] and rig.view() == 1


def test_the_own_notice_flag_is_set_by_a_load_alone(rig):
    """The load's own notice takes it: the list stays as it is, and the next change from elsewhere is followed."""
    browsed(rig, "click")
    at, flush = rig.cursor(), rig.flush
    assert rig.byte(VIEW + 0x4A) == 0
    rig.flush = lambda: None
    rig.key(JOY_PRESS, 1)
    assert rig.byte(VIEW + 0x4A) == 1
    rig.flush = flush
    rig.flush()
    assert rig.byte(VIEW + 0x4A) == 0 and rig.cursor() == at and rig.desc(1) == [at[1]]
    rig.assign(1, 4, 0, 1)
    assert rig.cursor() == (MODELS, (4, 0, 1))


def test_category_again_after_another(rig):
    """Held in another category, then back in the block's own: on its model, nothing waits, nothing loads."""
    browsed(rig, "click")
    rig.to(CATEGORIES).step().to(MODELS).to(CATEGORIES).step(-1).to(MODELS)
    assert rig.cursor() == (MODELS, PLAIN) and rig.waiting() is None and rig.marks() == (0, 2)
    assert rig.loads() == [] and rig.desc(1) == [PLAIN]


# ---- leave, None ----
@pytest.mark.parametrize("mode", ["click", 500])
def test_leave_without_press_keeps_the_block(rig, mode):
    browsed(rig, mode)
    rig.home()
    rig.tick(80)
    assert rig.loads() == [] and rig.desc(1) == [PLAIN] and rig.waiting() is None and rig.marks()[0] == 0
    rig.open(1)
    assert rig.cursor() == (MODELS, PLAIN) and rig.marks() == (0, 2)


@pytest.mark.parametrize("mode", ["click", 500])
def test_none_by_press_clears_and_closes(rig, mode):
    rig.set(mode, 3000)
    rig.assign(1, *PLAIN)
    rig.open(1).to(CATEGORIES).step(-2)
    assert rig.cursor() == (CATEGORIES, 0)
    rig.tick(400)
    assert rig.loads() == [] and rig.desc(1) == [PLAIN] and rig.view() == 1
    rig.press(JOY_PRESS)
    assert names(rig.loads()) == ["helixCore_clearBlock"] and rig.desc(1) == [] and rig.view() == 0


# ---- dual cab ----
@pytest.mark.parametrize("half", [0, 1])
@pytest.mark.parametrize("mode", ["click", 500])
def test_dual_cab_loads_one_half(rig, half, mode):
    rig.set(mode)
    rig.assign(1, *SECOND)
    rig.open(1, half=half).step()
    assert rig.loads() == [] and rig.desc(1) == [SECOND, SECOND] and rig.marks() == (1, 2)
    rig.tick(80)
    if mode == "click":
        assert rig.loads() == []
        rig.press(JOY_PRESS)
    want = [SECOND, SECOND]
    want[half] = (14, 1, 3)
    assert names(rig.loads())[-1] == "helixCore_setBlockModel" and rig.desc(1) == want
    assert rig.marks() == (0, 3) and rig.view() == 1 and rig.waiting() is None


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("linked", [0, 1])
@pytest.mark.parametrize("half", [0, 1])
def test_as_now_and_click_end_in_the_same_dual_cab(path, half, linked):
    """linked: the firmware's setting to change both cabs with the first one."""
    got = []
    for mode in ("now", "click"):
        r = picking(path).set(mode)
        r.setting(CAB_LINK, linked)
        r.assign(1, *SECOND)
        r.open(1, half=half).step(2)
        if mode == "click":
            r.press(JOY_PRESS)
        r.quiet(BLOCK_RECORD, 0, 1, SCRATCH + 0x200, 0x122)
        got.append((r.desc(1), r.read(SCRATCH + 0x200, 0x122)))
    assert got[0] == got[1]
    cabs = [SECOND, SECOND]
    cabs[half] = (14, 1, 4)
    assert got[1][0] == ([(14, 1, 4)] * 2 if linked and not half else cabs)


# ---- what drops a waiting model ----
def gone(rig, *at):
    """Nothing waits, nothing was loaded by it and nothing follows; the highlight is at `at`."""
    rig.loads()
    rig.tick()
    assert rig.waiting() is None and rig.marks()[0] == 0
    if at:
        assert rig.cursor() == at
    rig.tick(80)
    assert rig.loads() == []


@pytest.mark.parametrize("to", [(0, 0), (0, 7)])
def test_preset_from_elsewhere_drops(rig, to):
    """Also the same preset again."""
    browsed(rig, 500)
    rig.external_preset(*to)
    gone(rig)
    assert rig.desc(1) == [PLAIN]


def test_selection_from_elsewhere_drops(rig):
    rig.assign(2, 4, 0, 1)
    browsed(rig, 500)
    rig.external_select(2)                                              # (the firmware closes the picker)
    gone(rig)
    assert rig.view() == 0
    assert rig.desc(1) == [PLAIN] and rig.desc(2) == [(4, 0, 1)]


@pytest.mark.parametrize("quiet", [False, True])
def test_model_from_elsewhere_drops(rig, quiet):
    """quiet: a change that sends no notice: the last check before loading finds it (rule 7)."""
    browsed(rig, 500)
    rig.tick(20)
    was = rig.flush
    if quiet:
        rig.flush = rig.core_notices.clear
    rig.assign(1, 4, 0, 1)
    rig.flush = was
    gone(rig, MODELS, (4, 0, 1))
    assert rig.desc(1) == [(4, 0, 1)]


def test_block_deleted_while_waiting(rig):
    browsed(rig, 500)
    rig.quiet(CLEAR, 0, 1)
    rig.flush()
    gone(rig)
    assert rig.desc(1) == [] and rig.cursor()[0] == CATEGORIES


def test_another_block_added_drops(rig):
    browsed(rig, 500)
    rig.assign(3, 4, 0, 1)
    gone(rig, MODELS, PLAIN)
    assert rig.desc(1) == [PLAIN]


@pytest.mark.parametrize("block,to", [(2, 3), (2, 12), (1, 4)])
def test_block_moved_while_waiting(rig, block, to):
    """Another block, also down to row B, and the one the model waits for."""
    rig.assign(2, 4, 0, 1)
    browsed(rig, 500)
    was = rig.desc(block)
    rig.move(block, to)
    gone(rig)
    assert rig.desc(to) == was and rig.desc(block) == [] and (block == 1 or rig.desc(1) == [PLAIN])


def test_left_for_move_mode(rig):
    """Move mode starts on the home screen alone. Leaving the picker for it is what drops the wait; the block then moves with
    the model it had."""
    browsed(rig, 500)
    rig.home()
    gone(rig)
    rig.mu.mem_write(INSPECTOR_MODE, b"\x01")
    rig.press(RIGHT)
    gone(rig)
    assert rig.desc(1) == [] and rig.desc(2) == [PLAIN]


@pytest.mark.parametrize("how", ["the preset knob's press", "the preset list", "a footswitch view"])
def test_another_view_over_the_picker_drops(rig, how):
    browsed(rig, 500)
    if how == "the preset knob's press":
        rig.press(18)
    else:
        rig.show(4 if how == "the preset list" else 2, 1)
    assert rig.view() not in (0, 1)
    gone(rig)
    assert rig.desc(1) == [PLAIN]
    rig.open(1)
    assert rig.cursor() == (MODELS, PLAIN) and rig.marks() == (0, 2) and rig.waiting() is None


def test_snapshot_keeps_it_waiting(rig):
    """The firmware's own recall. The grid is made anew after it: the words of its empty places change, the chain does not."""
    browsed(rig, 500)
    rig.tick(20)
    assert rig.quiet(SNAPSHOT, SNAPSHOTS, 1) == 0
    rig.flush()
    assert rig.byte(SNAPSHOTS + 0x16D7) == 1
    rig.tick(29)
    assert rig.loads() == [] and rig.waiting() is not None and rig.marks() == (1, 2)
    rig.tick()
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 3)]


def test_bypass_keeps_it_waiting(rig):
    browsed(rig, 500)
    rig.tick(20)
    rig.quiet(BYPASS, 0, 1, 1)
    rig.flush()
    rig.tick(29)
    assert rig.loads() == [] and rig.waiting() is not None and rig.marks() == (1, 2)
    rig.tick()
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 3)]


@pytest.mark.parametrize("mode", ["click", 500])
def test_model_that_no_longer_fits(rig, mode):
    browsed(rig, mode)
    rig.nothing_fits = True
    if mode == "click":
        rig.press(JOY_PRESS)
        assert rig.view() == 1
    else:
        rig.tick(50)
    assert rig.loads() == [] and rig.waiting() is None and rig.marks() == (0, 2) and rig.cursor() == (MODELS, PLAIN)
    assert rig.desc(1) == [PLAIN] and rig.byte(VIEW + 0x4A) == 0


# ---- favorites ----
def to_favorites(rig):
    return rig.to(CATEGORIES).step(-2).to(FAVORITES)


def with_favorites(rig, mode, back=0):
    """Three favorites and a compressor in block 1, the list just opened."""
    rig.set(mode, back)
    for model in ((3, 0, 1), SECOND, (11, 0, 3)):
        rig.favorite(*model)
    rig.assign(1, *PLAIN)
    to_favorites(rig.open(1))
    assert rig.cursor() == (FAVORITES, 0) and rig.waiting() == 0 and rig.marks() == (1, -1) and rig.loads() == []
    return rig


def test_favorites_press(rig):
    with_favorites(rig, "click")
    rig.step()
    rig.tick(400)
    assert rig.loads() == [] and rig.desc(1) == [PLAIN] and rig.byte(VIEW + 0x41) == 0
    rig.press(JOY_PRESS)
    assert names(rig.loads()) == FAVORITE_LOAD and rig.desc(1) == [SECOND, SECOND] and rig.view() == 1
    assert rig.marks() == (0, 1) and rig.waiting() is None and rig.cursor() == (FAVORITES, 1) and rig.byte(VIEW + 0x41) == 0
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0


def test_favorites_delay(rig):
    with_favorites(rig, 500).tick(120)                                  # (arriving starts nothing)
    assert rig.loads() == []
    rig.step().step(-1)
    rig.tick(49)
    assert rig.loads() == []
    rig.tick()
    assert names(rig.loads()) == FAVORITE_LOAD and rig.desc(1) == [(3, 0, 1)] and rig.marks() == (0, 0)


def test_favorite_with_the_same_model_is_not_the_loaded_one(rig):
    rig.favorite(*PLAIN)
    rig.set("click")
    rig.assign(1, *PLAIN)
    to_favorites(rig.open(1))
    assert rig.waiting() == 0 and rig.marks() == (1, -1)
    rig.press(JOY_PRESS)
    assert names(rig.loads()) == FAVORITE_LOAD and rig.view() == 1


def test_favorites_again_on_the_loaded_one(rig):
    """The block came from favorite 1, also after a bypass; held on another, out and in again: on it, nothing waits."""
    with_favorites(rig, "click")
    rig.step()
    rig.press(JOY_PRESS)
    rig.loads()
    rig.quiet(BYPASS, 0, 1, 1)
    rig.flush()
    rig.step().to(CATEGORIES).to(FAVORITES)
    assert rig.cursor() == (FAVORITES, 1) and rig.waiting() is None and rig.marks() == (0, 1) and rig.loads() == []
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0


def test_models_after_favorites(rig):
    """Held in Favorites, then back in the block's own list: on its model."""
    with_favorites(rig, "click")
    rig.step().to(CATEGORIES).step(2).to(MODELS)
    assert rig.cursor() == (MODELS, PLAIN) and rig.waiting() is None and rig.loads() == [] and rig.desc(1) == [PLAIN]


def test_favorite_changed_while_waiting(rig):
    """The editor moves another favorite to the highlighted place: it is not what was looked at."""
    with_favorites(rig, 500).step()
    at = be.NO_FAVORITES + FAV_SIZE
    rig.mu.mem_write(at, rig.read(at + FAV_SIZE, FAV_SIZE))
    gone(rig, MODELS, PLAIN)
    assert rig.desc(1) == [PLAIN]


@pytest.mark.parametrize("at,rest,codes", [(PANEL_KEY, PANEL_KEY_REST, {0: (ACTION,), 5: range(12, 18)}),
                                           (PANEL_KNOB, PANEL_KNOB_REST, {5: range(6)})])
@pytest.mark.parametrize("path", IMAGES)
def test_action_on_waiting_favorite_does_nothing(path, at, rest, codes):
    """The inspector's routines reached with ACTION, and with the favorite editing's keys and knobs."""
    rig = Picking(path)
    through, panel = [], SCRATCH + 0x200
    rig.mu.ctl_flush_tb()
    rig._at(rest, lambda u, a, s, _: (through.append(1), u.reg_write(UC_ARM_REG_SP, u.reg_read(UC_ARM_REG_SP)
                                      + (36 if at == PANEL_KEY else 24)), u.reg_write(UC_ARM_REG_PC, be.me.RET | 1)))

    def reach(mode, code):
        through.clear()
        rig.mu.mem_write(panel + 0x60, bytes([mode]))
        rig.mu.mem_write(SCRATCH + 0x100, bytes([1, code, 0, 0, 1, 0, 0, 0]))
        rig.call(at, SCRATCH + 0x100, panel)
        return bool(through)
    with_favorites(rig, "click")
    rig.step()
    assert not any(reach(m, c) for m, cs in codes.items() for c in cs)
    assert reach(0, 7) or at == PANEL_KNOB                              # any other key goes on
    rig.press(JOY_PRESS)
    assert all(reach(m, c) for m, cs in codes.items() for c in cs)


# ---- a block's assignments (footswitch, pedal) ----
SWITCHES, SWITCHES_INIT, SWITCH_ASSIGN = 0x281855BC, 0x280BF594, 0x280BF734     # (the footswitches, switch, block, 1)
RESTORE = 0x280B224C                                                    # a favorite's own assignments, with its load
FAV_SWITCH = 0x12                                                       # in a favorite: the switch it was saved with, or none


def assigned(rig, came_from_favorite=False):
    """A compressor in block 1 (as favorite 0, or only the same model), on a footswitch; two favorites without one."""
    rig.call(SWITCHES_INIT, SWITCHES, count=3_000_000)
    rig.switches = True
    for model in (PLAIN, (3, 0, 5)):
        i = rig.favorite(*model)
        rig.mu.mem_write(be.NO_FAVORITES + FAV_SIZE * i + FAV_SWITCH, b"\xff")
    rig.assign(1, *PLAIN)
    if came_from_favorite:
        rig.quiet(0x28138C80, 0, 1, 0)                                  # (the block's mark)
        rig.flush()
    assert tables(rig)[0] is None
    assert not rig.quiet(SWITCH_ASSIGN, SWITCHES, 3, 1, 1) >> 31
    rig.flush()
    rig.calls.clear()
    rig.pedals_cleared.clear()
    assert tables(rig) == ((1, 1), [])
    return tables(rig)


def tables(rig):
    """What footswitch 3 has (1: a block's bypass, the block) or None, and the blocks whose pedals were cleared. (The switch's
    label follows the block's model.)"""
    head = SWITCHES + 0x20 * 4
    node = rig.get(head)
    return None if node in (0, head) else (rig.byte(node + 9), rig.get(node + 0xC)), list(rig.pedals_cleared)


@pytest.mark.parametrize("came_from_favorite", [False, True])
@pytest.mark.parametrize("how", ["press", 500])
def test_assignments_stay_when_the_favorites_were_only_looked_at(rig, how, came_from_favorite):
    """Into the Favorites, on to another one, back to a model, loaded: no favorite was loaded, so nothing of one is taken over."""
    was = assigned(rig, came_from_favorite)
    rig.set("click" if how == "press" else how)
    rig.open(1).to(CATEGORIES)
    rig.step(1 - rig.cursor()[1]).to(FAVORITES).step().step(-1).to(CATEGORIES)
    assert rig.loads() == [] and tables(rig) == was
    rig.step(2).to(MODELS).step()
    assert rig.cursor() == (MODELS, (3, 0, 3)) and rig.loads() == [] and tables(rig) == was
    rig.press(JOY_PRESS) if how == "press" else rig.tick(50)
    assert names(rig.loads()) == LOAD and rig.desc(1) == [(3, 0, 3)] and tables(rig) == was


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("came_from_favorite", [False, True])
def test_assignments_as_now_equal_stock(path, came_from_favorite):
    """There a favorite loads as it is reached, which clears both; a step in the models alone clears nothing."""
    out = []
    for plain in (False, True):
        rig = picking(path, plain)
        was = assigned(rig, came_from_favorite)
        rig.open(1)
        if not came_from_favorite:                                      # (else it opens in the Favorites)
            rig.step()
        stepped = tables(rig)
        rig.to(CATEGORIES)
        rig.step(1 - rig.cursor()[1]).to(FAVORITES).step()
        favorite = tables(rig)
        rig.to(CATEGORIES).step(2).to(MODELS).step()
        out.append((stepped, favorite, tables(rig), rig.read(SWITCHES + 0x20, 0x1860), rig.desc(1),
                    list(zip(names(rig.calls), [c[2] for c in rig.calls]))))
        assert stepped == was and favorite[0] is None and set(favorite[1]) == {1}
    assert out[0] == out[1]


# ---- split, input, output ----
ENDS = {"split": (10, SPLIT, "helixCore_setSplitType"), "input": (0, INPUT, "helixCore_setPathInput"),
        "output": (9, OUTPUT, "helixCore_setPathOutput"), "split 2": (30, SPLIT, "helixCore_setSplitType"),
        "input 2": (20, INPUT, "helixCore_setPathInput"), "output 2": (29, OUTPUT, "helixCore_setPathOutput")}
SET_SPLIT = 0x28139F94


def ends(rig):
    """The two paths' split types, inputs and outputs, as the core has them."""
    out = []
    for at, where in ((be.SPLIT_GET, (0, 1)), (be.INPUT_GET, (0, 20)), (be.OUTPUT_GET, (9, 29))):
        for pos in where:
            rig.put(SCRATCH + 0x300, 0)
            assert not rig.quiet(at, 0, pos, SCRATCH + 0x300) >> 31
            out.append(rig.get(SCRATCH + 0x300))
    return out


def splits(rig, what):
    """The split that is looked at, a Y; for path 2's, path 1 has one too, a Crossover."""
    if what == "split 2":
        rig.split(1)
        assert not rig.quiet(SET_SPLIT, 0, 0, 0x102) >> 31
        rig.flush()
    if what.startswith("split"):
        rig.split(1 + ENDS[what][0] // 20)


@pytest.mark.parametrize("what", list(ENDS))
@pytest.mark.parametrize("mode", ["click", 500])
def test_split_input_output(rig, what, mode):
    block, column, setter = ENDS[what]
    rig.set(mode)
    splits(rig, what)
    rig.open(block)
    start, was = rig.cursor(), ends(rig)
    assert start[0] == column and rig.marks() == (0, start[1]) and rig.waiting() is None
    rig.step()
    rig.knob(WHEEL, 1)
    at = rig.cursor()
    assert ends(rig) == was
    assert at[1] > start[1] and rig.loads() == [] and rig.marks() == (1, start[1]) and rig.waiting() == at[1]
    rig.tick(50)
    if mode == "click":
        assert rig.loads() == []
        rig.press(JOY_PRESS)
    assert names(rig.loads()) == [setter] and rig.marks() == (0, at[1]) and rig.view() == 1 and rig.cursor() == at
    own = 2 * (column - SPLIT) + block // 20
    assert [i for i, (a, b) in enumerate(zip(was, ends(rig))) if a != b] == [own], "another path's, or none"
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0


@pytest.mark.parametrize("what", ["input", "output", "input 2", "output 2"])
def test_the_end_of_the_list(rig, what):
    """Past the last one that can be chosen the highlight stays, as a press there must load what it shows."""
    block, column, setter = ENDS[what]
    rig.set("click")
    rig.open(block)
    rig.step(20)
    at = rig.cursor()
    rig.press(JOY_PRESS)
    assert [(c[0], c[1][2]) for c in rig.loads()] == [(setter, at[1])] and rig.cursor() == at and rig.marks() == (0, at[1])


SET_INPUT, SET_OUTPUT = 0x28139AC0, 0x28139C4C


def choices(rig, n):
    """The next n stops of the list, each one loaded by a press."""
    out = []
    for _ in range(n):
        rig.step()
        assert rig.loads() == []
        rig.press(JOY_PRESS)
        at = rig.cursor()[1]
        assert [(c[0], c[1][2]) for c in rig.loads()] == [("helixCore_setPathOutput", at)] and rig.marks() == (0, at)
        out.append(at)
    return out


@pytest.mark.parametrize("path_2,want", [("one row", [2, 5, 6]), ("row B with its own input", [2, 3, 4, 5]),
                                         ("not there", [5, 6])])
def test_outputs_into_path_2(rig, path_2, want):
    """2: path 2, 3: its row B, 4: both. Not there: Preset Spillover is on."""
    if path_2 == "row B with its own input":
        rig.split(2)
        rig.quiet(SET_INPUT, 0, 30, 1)
        rig.flush()
        assert rig.byte(be.GRID + be.G_OWN_IN + 1) == 1
    rig.set("click")
    if path_2 == "not there":
        rig.setting(0x80, 1)
        rig.mu.mem_write(be.SPILLOVER_MIRROR, b"\x01")
    rig.open(9)
    assert rig.cursor() == (OUTPUT, 1)
    assert choices(rig, len(want)) == want and ends(rig)[4] == want[-1]


@pytest.mark.parametrize("block,column,setter,getter", [(10, INPUT, SET_INPUT, be.INPUT_GET),
                                                        (19, OUTPUT, SET_OUTPUT, be.OUTPUT_GET)])
def test_row_bs_own_input_and_output(rig, block, column, setter, getter):
    rig.split()
    rig.quiet(setter, 0, block, 1)
    rig.flush()
    was = ends(rig)
    rig.set("click").open(block, 1)
    assert rig.cursor() == (column, 1) and rig.marks() == (0, 1) and rig.waiting() is None
    rig.step()
    assert rig.loads() == [] and rig.waiting() == rig.cursor()[1]
    rig.press(JOY_PRESS)
    at = rig.cursor()[1]
    assert [c[1] for c in rig.loads()] == [(0, block, at)] and ends(rig) == was
    rig.mu.mem_write(SCRATCH + 0x300, bytes(4))
    rig.quiet(getter, 0, block, SCRATCH + 0x300)
    assert rig.get(SCRATCH + 0x300) == at != 1


# ---- the names ----
def name_of(rig, item, room=17):
    at = SCRATCH + 0x200
    rig.mu.mem_write(at, b"\xee" * 0x60)
    rig.ask(rig.syms["br_model_name"], item, at, room)
    got = rig.read(at, 0x60)
    assert got[room:] == b"\xee" * (0x60 - room), "past the room"
    assert not room or b"\0" in got[:room], "no end"
    return got[:room].split(b"\0")[0]


def item(cat, kind, n, half=0):
    return 0x40000000 | half << 24 | cat << 16 | kind << 8 | n


def test_names(rig):
    """The names are those the picker's own list shows; every model has one, whole in 17 characters."""
    rig.assign(1, *PLAIN)
    rig.open(1)
    labels = rig.get(VIEW + 0x13FC + 0x20)
    shown = [rig.read(rig.get(labels + 0x30 * i), 32).split(b"\0")[0] for i in range(8)]
    assert [name_of(rig, item(3, 0, n)) for n in range(8)] == shown and len(set(shown)) == 8
    for cat in range(2, 19):
        for kind in range(rig.ask(TYPE_COUNT, cat)):
            for n in range(rig.ask(MODEL_COUNT, cat, kind)):
                name = name_of(rig, item(cat, kind, n))
                assert name and name == name_of(rig, item(cat, kind, n), 0x20), (cat, kind, n)
    assert name_of(rig, item(*PLAIN, half=1)) == shown[2] and name_of(rig, item(*PLAIN), 5) == shown[2][:4]
    assert name_of(rig, item(*PLAIN), 0) == name_of(rig, 0) == name_of(rig, item(3, 0, 200)) == b""


# ---- the marks, drawn ----
def test_the_waiting_model_drawn():
    """The stock look, through the picker's own paint. (Look A's cards need a build with the feature: test_browse_draw.)"""
    import test_browse_draw as td
    rig = Picking(os.environ["HX_FLOOR_HXF"]).set("click", 3000)
    hand = object.__new__(td.Screen)                                    # its letters: boxes in the text's colour and style
    hand.mu = rig.mu
    rig._at(td.MEASURE, hand.measure)
    rig._at(td.DRAW_TEXT, hand.draw)
    for at in td.PICTURE_DRAWS:
        rig._at(at, lambda u, a, s, _: rig._back(u))
    rig.mu.ctl_flush_tb()

    def picture():
        rig.mu.mem_write(td.FB0, bytes(768000))
        for i in range(8):                                              # every row of the models asked for
            rig.mu.mem_write(VIEW + 0x12BC + 0x28 * i + 0x24, b"\1")
        rig.call(td.PICKER_PAINT, td.FB0, VIEW, count=100_000_000)
        whole = rig.read(td.FB0, 768000)
        return [b"".join(td.cut(whole, (480, 22 + 39 * i, 310, 36))) for i in range(8)]
    rig.assign(1, *PLAIN)
    rig.open(1)
    loaded = picture()
    rig.step()
    waiting = picture()
    rig.tick(300)
    back = picture()
    rig.step()
    rig.press(JOY_PRESS)
    after = picture()
    inks = [{p[k:k + 2] for k in range(0, len(p), 2)} - {b"\0\0"} for p in waiting]
    td.shot("picker_own_marks", rig.read(td.FB0, 768000))
    assert [i for i in range(8) if waiting[i] != loaded[i]] == [3] and back == loaded
    assert inks == [{struct.pack("<H", 19 * 0x421 if i == 3 else 0x7FFF)} for i in range(8)]
    assert [i for i in range(8) if after[i] != loaded[i]] == [2, 3] and after[3] != waiting[3]


# ---- Goes Back ----
@pytest.mark.parametrize("mode", ["click", 500])
def test_goes_back(rig, mode):
    browsed(rig, mode, 3000)
    if mode == 500:                                                     # (the delay loads first)
        rig.tick(50)
        assert names(rig.loads()) == LOAD
        rig.tick(320)
        assert rig.cursor() == (MODELS, (3, 0, 3)) and rig.loads() == []
        return
    rig.tick(299)
    assert rig.cursor() == (MODELS, (3, 0, 3))
    rig.tick()
    assert rig.cursor() == (MODELS, PLAIN) and rig.waiting() is None and rig.marks() == (0, 2) and rig.loads() == []


def test_goes_back_from_another_category(rig):
    rig.set("click", 3000)
    rig.assign(1, *PLAIN)
    rig.open(1).to(CATEGORIES).step().to(MODELS).step()
    rig.tick(299)
    assert rig.cursor()[1][0] == 4
    rig.tick()
    assert rig.cursor() == (MODELS, PLAIN) and rig.read(VIEW + 0x4B, 1) == b"\x03" and rig.loads() == []
    rig.step()                                                          # from the loaded one again
    assert rig.cursor() == (MODELS, (3, 0, 3))


def test_goes_back_to_none_of_an_empty_block(rig):
    rig.set("click", 3000)
    rig.open(1).step().to(MODELS).step()
    rig.tick(300)
    assert rig.cursor() == (CATEGORIES, 0) and rig.waiting() is None and rig.loads() == [] and rig.desc(1) == []


def test_goes_back_out_of_favorites(rig):
    with_favorites(rig, "click", 3000)
    rig.tick(400)
    assert rig.cursor() == (FAVORITES, 0)                               # (arriving is not a move)
    rig.step()
    rig.tick(300)
    assert rig.cursor() == (MODELS, PLAIN) and rig.waiting() is None and rig.loads() == []


def test_goes_back_to_the_loaded_favorite(rig):
    with_favorites(rig, "click", 3000)
    rig.step()
    rig.press(JOY_PRESS)
    rig.loads()
    rig.step()
    rig.tick(300)
    assert rig.cursor() == (FAVORITES, 1) and rig.marks() == (0, 1) and rig.loads() == []


@pytest.mark.parametrize("what", list(ENDS))
def test_goes_back_in_split_input_output(rig, what):
    block, column, _ = ENDS[what]
    rig.set("click", 3000)
    splits(rig, what)
    rig.open(block)
    start = rig.cursor()
    assert start == (column, 0 if column == SPLIT else start[1])
    rig.step()
    rig.tick(300)
    assert rig.cursor() == start and rig.marks() == (0, start[1]) and rig.waiting() is None and rig.loads() == []


# ---- the stack of a load from the tick ----
PRESET_LOAD_DEPTH, PORT_WRITE, CALL_STACK = 3852, 216, 0x1800


@pytest.mark.parametrize("model", [PLAIN, SECOND, (11, 0, 1), NAM])
def test_a_load_from_the_tick_uses_less_stack_than_the_preset_load(rig, model):
    """The stack below the event post filled with 0xff as the firmware fills a task's, and read after the load. The limit is
    the depth the firmware's own preset load can reach from the same tick (counted from its code); the link port's write,
    which does not run here, is added."""
    if model == NAM and not rig.look_a:
        pytest.skip("no such type in the stock file")
    rig.set(500)
    rig.assign(1, *model)
    rig.open(1).step()
    rig.tick(49)
    top = be.me.SP
    rig.mu.mem_write(top - CALL_STACK, b"\xff" * CALL_STACK)
    rig.post(3, 0)
    used = CALL_STACK - next(i for i, b in enumerate(rig.read(top - CALL_STACK, CALL_STACK)) if b != 0xFF)
    assert names(rig.loads()) == LOAD
    assert 1000 < used + PORT_WRITE <= PRESET_LOAD_DEPTH, used


# ---- the highlight is never left on something else with nothing waiting ----
PANEL, NAV_SHOW = 0x28185254, 0x280CBD3A                                # the inspector; the view shown again opens its column


def favorite_of(rig, block=1):
    """The favorite the block is marked with, or None."""
    rig.put(SCRATCH + 0x3A0, 0xFFFFFFFF)
    rig.quiet(0x28138868, 0, block, SCRATCH + 0x3A0)
    n = rig.get(SCRATCH + 0x3A0)
    return None if n >= 0x80000000 else n


def stored(rig):
    return [rig.read(be.NO_FAVORITES + FAV_SIZE * i + FAV_RECORD + 5, 0x122 - 5) for i in range(rig.get(be.NO_FAVORITES + FAV_COUNT))]


def move_favorite(rig, by):
    """The favorite editing's Move knob, one detent, in the inspector itself."""
    rig.mu.mem_write(PANEL + 0x60, b"\x05")
    rig.mu.mem_write(SCRATCH + 0x100, struct.pack("<BBHi", 2, 2, 0, by))
    rig.call(PANEL_KNOB, SCRATCH + 0x100, PANEL, count=40_000_000)
    rig.mu.mem_write(PANEL + 0x60, b"\x00")


def looper_first(rig):
    """The first favorite a looper, and there is one in another block: it opens on what can't be loaded."""
    rig.set("click")
    rig.favorite(18, 0, 0)
    rig.favorite(3, 0, 1)
    rig.assign(3, 18, 0, 0)
    rig.assign(1, *PLAIN)
    to_favorites(rig.open(1))


def none_fits(rig):
    with_favorites(rig, "click")
    rig.step().to(CATEGORIES)
    rig.put(VIEW + 0x54, 40)                                            # (where a long list of models was left)
    rig.nothing_fits = True
    rig.press(RIGHT)


def changed(rig):
    """The editor has put another favorite where the waiting one was; no tick has looked yet."""
    with_favorites(rig, "click").step()
    at = be.NO_FAVORITES + FAV_SIZE
    rig.mu.mem_write(at, rig.read(at + FAV_SIZE, FAV_SIZE))


@pytest.mark.parametrize("how,at", [(looper_first, 0), (none_fits, 0), (changed, 1)])
def test_a_favorite_that_is_not_loaded_is_not_edited(rig, how, at):
    how(rig)
    assert rig.cursor() == (FAVORITES, at) and rig.waiting() == at and rig.marks() == (1, -1) and rig.loads() == []
    was = stored(rig)
    for by in (1, -1):
        move_favorite(rig, by)
    assert stored(rig) == was and favorite_of(rig) is None and rig.desc(1) == [PLAIN]
    rig.press(JOY_PRESS)                                                # it can't be loaded, or is another one now: back
    assert rig.loads() == [] and rig.view() == 1 and rig.cursor() == (MODELS, PLAIN)
    gone(rig, MODELS, PLAIN)


def test_a_favorite_is_not_edited_whatever_the_core_says(rig):
    """The highlight itself is asked, not only the wait."""
    with_favorites(rig, "click")
    rig.call(rig.syms["br_drop"], 1, 0)
    assert rig.waiting() is None and rig.cursor() == (FAVORITES, 0)
    was = stored(rig)
    move_favorite(rig, 1)
    assert stored(rig) == was and favorite_of(rig) is None


def test_the_loaded_favorite_is_moved_detent_by_detent(rig):
    with_favorites(rig, "click")
    rig.press(JOY_PRESS)
    assert favorite_of(rig) == 0 and rig.waiting() is None
    a, b, c = stored(rig)
    move_favorite(rig, 1)
    assert stored(rig) == [b, a, c] and favorite_of(rig) == 1 and rig.cursor() == (FAVORITES, 1)
    move_favorite(rig, 1)
    assert stored(rig) == [b, c, a] and favorite_of(rig) == 2 and rig.cursor() == (FAVORITES, 2)
    rig.flush()
    rig.tick()
    assert rig.waiting() is None and rig.marks()[0] == 0 and rig.cursor() == (FAVORITES, 2)


def test_action_at_home_after_the_favorites(rig):
    """The picker's column stays what it was when it is left: that holds back no ACTION on the home screen."""
    with_favorites(rig, "click")
    rig.home()
    rig.tick()
    assert rig.byte(VIEW + 0x43) == FAVORITES
    through = []
    rig.mu.ctl_flush_tb()
    hook = rig.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: through.append(1), begin=PANEL_KEY_REST, end=PANEL_KEY_REST)
    rig.mu.mem_write(PANEL + 0x60, b"\x00")
    rig.mu.mem_write(SCRATCH + 0x100, struct.pack("<BBHi", 1, ACTION, 0, 1))
    rig.call(PANEL_KEY, SCRATCH + 0x100, PANEL, count=40_000_000)
    rig.mu.hook_del(hook)
    assert through


# ---- None as an input: a pause never silences a path ----
@pytest.mark.parametrize("mode", ["click", 500])
def test_no_input_needs_a_press(rig, mode):
    rig.quiet(SET_INPUT, 0, 20, 1)
    rig.flush()
    rig.set(mode).open(20)
    assert rig.cursor() == (INPUT, 1)
    rig.knob(WHEEL, -1)
    assert rig.cursor() == (INPUT, 0) and rig.waiting() == 0 and rig.marks() == (1, 1)
    rig.tick(50)
    assert ends(rig)[3] == 1 and rig.loads() == []
    if mode == 500:                                                     # the pause is over: back on the loaded one
        assert rig.cursor() == (INPUT, 1) and rig.waiting() is None and rig.marks() == (0, 1)
        rig.knob(WHEEL, -1)
    rig.press(JOY_PRESS)
    assert ends(rig)[3] == 0 and [c[1] for c in rig.loads()] == [(0, 20, 0)] and rig.view() == 1 and rig.marks() == (0, 0)
    rig.knob(WHEEL, 1)
    rig.tick(50)
    if mode == "click":
        rig.press(JOY_PRESS)
    assert ends(rig)[3] == 1                                            # any other loads by a pause


@pytest.mark.parametrize("what", ["input", "output", "output 2"])
def test_none_is_not_reached_where_a_path_must_have_one(rig, what):
    block, column, _ = ENDS[what]
    rig.set(500).open(block)
    rig.step(-20)
    assert rig.cursor()[0] == column and rig.cursor()[1] > 0
    rig.tick(60)
    assert 0 not in (ends(rig)[2], *ends(rig)[4:])


# ---- path 2's split ----
@pytest.mark.parametrize("mode", ["click", 500])
def test_path_2s_split_opens_on_its_own_type(rig, mode):
    """The firmware opens it on path 1's."""
    splits(rig, "split 2")
    rig.set(mode).open(30)
    assert ends(rig)[:2] == [0x102, 0x101]
    assert rig.cursor() == (SPLIT, 0) and rig.marks() == (0, 0) and rig.waiting() is None
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0
    rig.open(10)
    assert rig.cursor() == (SPLIT, 2) and rig.marks() == (0, 2)


def test_path_2s_split_as_now_opens_as_the_firmware_does(rig):
    splits(rig, "split 2")
    rig.set("now").open(30)
    assert rig.cursor() == (SPLIT, 2) and rig.waiting() is None and rig.marks()[0] == 0


# ---- tasks ----
LISTENER_LOCK, LOCK, UNLOCK = 0x28175A08, 0x28156758, 0x28156980


@pytest.mark.parametrize("path", IMAGES)
def test_waits_change_only_under_the_listener_lock(path):
    """The editor puts a favorite in the block: the firmware asks for the view again, and the navigation task opens its column.
    The player steps before that. The tick runs on another task, so every change of a wait is made under the event post's lock."""
    from unicorn import UC_HOOK_MEM_WRITE
    rig = Picking(path)
    waits = rig.syms["br_waits"]
    rig.set("click")
    n = [rig.favorite(*m) for m in (PLAIN, (3, 0, 1))][0]
    rig.assign(1, *PLAIN)
    rig.open(1)
    depth, bare, entered = [0], [], []
    rig.mu.ctl_flush_tb()

    def lock(by):
        def hook(u, a, s, _):
            if u.reg_read(UC_ARM_REG_R0) == LISTENER_LOCK:
                depth[0] += by
        return hook
    rig.mu.hook_add(UC_HOOK_CODE, lock(1), begin=LOCK, end=LOCK)
    rig.mu.hook_add(UC_HOOK_CODE, lock(-1), begin=UNLOCK, end=UNLOCK)
    rig.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: entered.append(depth[0]), begin=NAV_SHOW, end=NAV_SHOW)
    rig.mu.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, a, s, v, _: depth[0] or bare.append(hex(u.reg_read(UC_ARM_REG_PC))),
                    begin=waits, end=waits + 3 * 28 - 1)
    rig.quiet(0x28147DC8, 0, 1, be.NO_FAVORITES + FAV_SIZE * n + FAV_RECORD)
    rig.quiet(0x28138C80, 0, 1, n)                                      # (marked as that favorite, with its notice)
    for notice in list(rig.core_notices):
        rig.mu.mem_write(be.NOTICE_BUF, notice)
        rig.call(be.FAN_OUT, be.NOTICE_BUF, count=40_000_000)
    rig.core_notices.clear()
    assert rig.cursor() == (FAVORITES, n) and rig.byte(VIEW + 0x42) and rig.get(be.NAV_MASK)
    rig.post(2, WHEEL, 1)
    assert rig.waiting() == n + 1 and rig.get(waits + 28) and rig.get(waits + 28 + 4) == n + 1     # (the watched place)
    rig.flush()
    assert entered == [0], "the navigation did not open the column, or held the lock already"
    assert depth == [0] and bare == []
    assert rig.waiting() is None and rig.cursor() == (FAVORITES, n) and rig.marks() == (0, n) and rig.loads() == []


# ---- between a load and its notice ----
@pytest.mark.parametrize("what", ["model", "favorite", "split", "input", "output"])
@pytest.mark.parametrize("mode", ["click", 500])
def test_before_the_loads_own_notice(rig, what, mode):
    """The load is done and drawn at once; its notice comes later, on another task, and changes nothing."""
    if what == "model":
        browsed(rig, mode)
    elif what == "favorite":
        with_favorites(rig, mode).step()
    else:
        rig.set(mode)
        splits(rig, what)
        rig.open(ENDS[what][0]).step()
    at = rig.cursor()
    rig.loads()
    if mode == 500:
        rig.tick(49)
        assert rig.loads() == []
        rig.post(3, 0)
    else:
        rig.post(1, JOY_PRESS, 1)
    assert len(rig.core_notices) > 0 and rig.loads() != []
    seen = rig.cursor(), rig.waiting(), rig.marks()
    assert seen == (at, None, (0, at[1][2] if what == "model" else at[1]))
    rig.post(3, 0)                                                      # a tick before the notice
    assert (rig.cursor(), rig.waiting(), rig.marks()) == seen
    rig.flush()
    rig.tick(100)
    assert (rig.cursor(), rig.waiting(), rig.marks()) == seen and rig.loads() == [] and rig.view() == 1


# ---- keys that are not the player's ----
HOME_KEY = 2
METER = os.environ.get("BROWSE_METER_HXF")                              # a build with the meter and Focus View, without Look A
WITH_METER = [pytest.param(p, id=i, marks=[] if p and os.path.exists(p) else [pytest.mark.skip(reason=f"set {v}")])
              for p, i, v in ((os.environ.get("BROWSE_IMAGE_HXF"), "built", "BROWSE_IMAGE_HXF"), (METER, "meter", "BROWSE_METER_HXF"))]


@pytest.mark.parametrize("path", WITH_METER)
@pytest.mark.parametrize("mode", ["click", 500])
@pytest.mark.parametrize("what", ["a model", "a favorite", "None as the input", pytest.param("None in the categories", marks=pytest.mark.xfail(
    strict=True, reason="the meter module's own fault, without browsing too: its press there empties the block"))])
def test_home_let_go_in_the_picker_loads_nothing(path, mode, what):
    """Home pressed on the home screen and let go in the picker: the meter module then posts a joystick press and Home of its
    own, which is no press on what waits. Ticks come before the screen changes."""
    rig = picking(path)
    block = 20 if what == "None as the input" else 1
    rig.set(mode, 0)
    if what == "a favorite":
        for model in ((3, 0, 1), SECOND):
            rig.favorite(*model)
    rig.assign(1, *PLAIN)
    rig.quiet(SET_INPUT, 0, 20, 1)
    rig.flush()
    rig.home()
    rig.external_select(block)
    rig.half = 0
    was = rig.desc(1), ends(rig)
    seen = []                                                           # joystick presses that reach the picker's key routine
    rig.mu.ctl_flush_tb()
    hook = rig.mu.hook_add(UC_HOOK_CODE, lambda u, *_: seen.append(1) if bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 8))
                           == struct.pack("<BBHi", 1, JOY_PRESS, 0, 1) else None, begin=0x280CB230, end=0x280CB230)
    try:
        rig.key(HOME_KEY, 1)
        rig.press(JOY_PRESS)
        assert rig.view() == 1 and rig.byte(VIEW + 0x40)
        if what == "a model":
            rig.step()
        elif what == "a favorite":
            to_favorites(rig).step()
        elif what == "None as the input":
            rig.knob(WHEEL, -1)
            assert rig.cursor() == (INPUT, 0)
        else:
            rig.to(CATEGORIES).step(-3)
            assert rig.cursor() == (CATEGORIES, 0)
        assert (rig.waiting() is None) == (what == "None in the categories")
        rig.loads()
        seen.clear()
        rig.post(1, HOME_KEY, 2)
        assert seen == [1], "the module's own press"
        for _ in range(3):
            rig.post(3, 0)
        assert rig.loads() == []
        rig.flush()
    finally:
        rig.mu.hook_del(hook)
    assert rig.view() == 0
    rig.tick(80)
    assert rig.loads() == [] and (rig.desc(1), ends(rig)) == was
    assert rig.waiting() is None and rig.marks()[0] == 0
    rig.open(block)                                                     # and the picker opens on the loaded thing
    assert rig.waiting() is None and rig.marks()[0] == 0 and rig.cursor() == ((INPUT, 1) if block == 20 else (MODELS, PLAIN))


SHOW, SHOW_REST, EVENT_LOCK = 0x280CBA0C, 0x280CBA10, 0x2808C268        # the view's routine, past its push (9 registers)


@pytest.mark.parametrize("path", stock.images())
@pytest.mark.parametrize("phase", [2, 3])
@pytest.mark.parametrize("name", ["press closes", "split type", "favorites, out and in"])
def test_as_now_the_view_is_shown_as_in_the_firmware(path, phase, name, monkeypatch):
    """While Blocks is Default and nothing waits the hook on the view shown or hidden goes straight to the firmware's routine, with
    every register and the stack as they came, takes no lock and writes nothing."""
    shown, locks, marks = [], [], []

    class Watched(be.Rig):
        def _replace(self):
            core.place(self, phase, *module(phase))
            super()._replace()
            regs = [getattr(arm_const, f"UC_ARM_REG_R{k}") for k in range(12)] + [UC_ARM_REG_LR]
            now = lambda u: (u.reg_read(UC_ARM_REG_SP), [u.reg_read(r) for r in regs])
            self._at(SHOW, lambda u, a, s, _: (shown.append([now(u)]), marks.append(bytes(u.mem_read(browse.MARKS, 32)))))
            self._at(SHOW_REST, lambda u, a, s, _: shown[-1].append(now(u)))
            self._at(EVENT_LOCK, lambda u, a, s, _: locks.append(u.reg_read(UC_ARM_REG_LR)))
    monkeypatch.setattr(be, "Rig", Watched)
    stock.run_picker(path, name)
    assert len(shown) >= 1 and all(rest == (sp - 36, regs) for (sp, regs), rest in shown)
    assert not [at for at in locks if browse.BASE <= at < browse.END] and len(set(marks)) == 1
