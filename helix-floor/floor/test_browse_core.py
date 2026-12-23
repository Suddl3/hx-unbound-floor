"""Browsing settings: the shared core (m4/browse_core.c) in the emulator (cortex-m4), on the stock main program's memory,
with sources whose functions are Python: what waits, when it loads, when it is dropped. The ticks go through the firmware's
own event post to the listener the core registers itself."""
import hashlib
import os
import pickle
import struct
import sys
import tempfile
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
if not os.environ.get("HX_FLOOR_HXF"):
    pytest.skip("needs HX_FLOOR_HXF", allow_module_level=True)
import browse  # noqa: E402
import browse_settings as B  # noqa: E402
import look_boot as lb  # noqa: E402
import metro_emu as me  # noqa: E402
import settings as S  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP)  # noqa: E402

PRESETS, BLOCKS, CHAIN = range(3)
AS_NOW, CLICK, DELAY = range(3)
API = ("br_mode", "br_move", "br_arrive", "br_press", "br_drop", "br_waiting", "br_count_preset_load", "br_loading")
PANEL_LOCK = 0x28177ADC                                     # not 0: the event post drops keys and knobs
LOAD = 0x28104484                                           # the firmware's preset load
FUNCS = ("loaded", "context", "shown", "pause_ok", "load", "home")
_BUILT = {}


def build(names=API):
    """The module with `names` among its symbols, compiled once for all test workers (a file in TEMP keyed by the sources;
    the others wait for it)."""
    if names in _BUILT:
        return _BUILT[names]
    h = hashlib.sha256(repr((names, browse.PHASE)).encode())
    for f in ["browse.py", "settings.py"] + sorted("m4/" + n for n in os.listdir(lb.M4) if n.startswith("browse")):
        h.update(open(os.path.join(HERE, f), "rb").read())
    h.update(repr(browse._defs()).encode())
    cache = os.path.join(tempfile.gettempdir(), f"browse_module_{h.hexdigest()[:16]}.pkl")
    lock, t0 = cache + ".lock", time.time()
    while not os.path.exists(cache):
        assert time.time() - t0 < 300, f"no module after 5 min ({lock} held?)"
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
        except (FileExistsError, PermissionError):
            time.sleep(0.2)
            continue
        try:
            if not os.path.exists(cache):
                with open(cache + ".tmp", "wb") as out:
                    pickle.dump(browse.build(names=names), out)
                os.replace(cache + ".tmp", cache)
        finally:
            os.remove(lock)
    with open(cache, "rb") as f:
        _BUILT[names] = pickle.load(f)
    return _BUILT[names]


# ---- an image that already carries the module (BROWSE=1), for the tests that write it into a rig's memory ----
class Own(str):
    """An image's path where the test is to run the image's own module and hooks (every part it was built with)."""


def carries(read):
    """Is there a module in the memory read(address, n) reads? Its first word, or any hook's site not stock."""
    return (read(browse.BASE, 4) == struct.pack("<I", browse.MAGIC)
            or any(read(site, 4).hex() != was for site, _, was, _, _ in browse.hooks(browse.PHASE)))


def images(phase):
    """stock.images(), and where the built image's own module has other parts than `phase`, that image once more as Own."""
    import test_browse_stock as stock
    out = stock.images()
    if stock.BUILT and os.path.exists(stock.BUILT) and browse.parts_of(phase) != browse.PHASE:
        memory = me.base(stock.BUILT)

        def read(at, n):
            base = max(b for b in memory if b <= at)
            return memory[base][at - base:at - base + n]
        if carries(read):
            out.append(pytest.param(Own(stock.BUILT), id="built-own"))
    return out


def _writes(phase, syms):
    """[(site, stock bytes, the hook's bytes)] for the hooks of `phase`."""
    return [(site, bytes.fromhex(was), struct.pack("<I", syms[sym] | 1) if form == "word"
             else browse.branch(site, syms[sym], form == "bl")) for site, form, was, sym, _ in browse.hooks(phase)]


def place(rig, phase, code=None, syms=None):
    """The module of `phase` (None: the plain firmware) and its hooks in rig's memory, before anything runs; code, syms:
    its build. -> syms.
    An image that carries a module must carry these sources' of browse.PHASE, whole and with every hook. It stays where
    `phase` is that one; else every site gets its stock bytes back first."""
    if carries(rig.read):
        own, own_syms = build(())
        assert rig.read(browse.BASE, len(own)) == own, \
            f"{browse.BASE:#x}: the image's module is not these sources' (BROWSE_PHASE?)"
        sites = _writes(browse.PHASE, own_syms)
        for site, _, hook in sites:
            assert rig.read(site, 4) == hook, f"{site:#x} holds {rig.read(site, 4).hex()}, not the hook"
        if phase is not None and browse.parts_of(phase) == browse.PHASE:
            assert code == own, "the names asked for changed the module's bytes"
            return syms
        for site, was, _ in sites:
            rig.mu.mem_write(site, was)
    if phase is None:
        return None
    rig.mu.mem_write(browse.BASE, code)
    for site, was, hook in _writes(phase, syms):
        assert rig.read(site, 4) == was, f"{site:#x} holds {rig.read(site, 4).hex()}"
        rig.mu.mem_write(site, hook)
    return syms


class Source:
    """A screen: `at` is what is loaded; the record of the core's calls is in core.calls."""

    def __init__(self, core, k, place, back=1, pause=True, preset=0):
        self.core, self.k, self.place = core, k, place
        self.at, self.ctx, self.up, self.can_load, self.none = 100 * (k + 1), 7, 1, 1, None
        self.on_load = self.on_home = None
        self.addr = me.SCRATCH + 0x800 + 0x20 * k
        stub = me.SCRATCH + 0x1000 + 0x100 * k
        ptr = [stub + 0x10 * n | 1 for n in range(6)]
        if not pause:
            ptr[3] = 0
        core.mu.mem_write(stub, b"\x70\x47" * 0x30)
        core.mu.mem_write(self.addr, struct.pack("<BBH6IB", place, back, 0, *ptr, preset))
        core.sources[stub] = self

    def counts(self):
        """load() runs the preset-load count itself, as the firmware's preset load does through its hook."""
        self.core.mu.mem_write(me.SCRATCH + 0x1000 + 0x100 * self.k + 0x40, struct.pack(
            "<6HI", 0xB508, 0x4B02, 0x4798, 0x2001, 0xBD08, 0xBF00, self.core.syms["br_count_preset_load"] | 1))

    def run(self, name, item):
        c = self.core
        if name == "loaded":
            return self.at
        if name == "context":
            return self.ctx
        if name == "shown":
            return self.up
        if name == "pause_ok":
            return int(item != self.none)
        c.calls.append((name, self.k) + ((item,) if name == "load" else ()))
        if name == "load":
            c.loading_seen.append(c.get_loading())
            if self.on_load:
                self.on_load()
            if self.can_load:
                self.at = item
            return self.can_load
        if self.on_home:
            self.on_home()
        return 0

    def move(self, item):
        return self.core.call("br_move", self.addr, item)

    def arrive(self, item):
        return self.core.call("br_arrive", self.addr, item)

    def press(self):
        return self.core.call("br_press", self.addr)


class Core:
    def __init__(self):
        self.code, self.syms = build()
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        base = me.base(me.STOCK)
        for b, s in me.REGIONS:
            mu.mem_map(b, s)
            mu.mem_write(b, base[b])
        mu.mem_write(browse.BASE, self.code)
        self.lists = self.get(me.LISTS)
        self.empty_lists()
        self.sources, self.calls, self.loading_seen = {}, [], []
        self.word = S.PACK_WORD
        self.put_word(self.word)
        mu.hook_add(UC_HOOK_CODE, self._stub, begin=me.SCRATCH + 0x1000, end=me.SCRATCH + 0x1FFF)
        self.s = [Source(self, 0, PRESETS), Source(self, 1, BLOCKS), Source(self, 2, CHAIN)]

    def empty_lists(self):
        for c in range(7):
            self.put(self.lists + 8 * c, self.lists + 8 * c)
            self.put(self.lists + 8 * c + 4, self.lists + 8 * c)

    def _stub(self, u, a, size, _):
        if a & 0xF:
            return
        src = self.sources[a & ~0xFF]
        u.reg_write(UC_ARM_REG_R0, src.run(FUNCS[(a & 0xFF) // 0x10], u.reg_read(UC_ARM_REG_R0)) & 0xFFFFFFFF)

    def put(self, a, v):
        self.mu.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))

    def get(self, a):
        return struct.unpack("<I", self.mu.mem_read(a, 4))[0]

    def get_loading(self):
        """br_loading's answer while a source's function runs (a function of the module, run on a copy of the memory)."""
        c = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        c.mem_map(browse.BASE, 0x10000)
        c.mem_write(browse.BASE, bytes(self.mu.mem_read(browse.BASE, len(self.code))))
        c.mem_map(me.SP - 0x10000, 0x10000)
        c.reg_write(UC_ARM_REG_SP, me.SP)
        c.mem_map(me.RET, 0x1000)
        c.reg_write(UC_ARM_REG_LR, me.RET | 1)
        c.emu_start(self.syms["br_loading"] | 1, me.RET, count=100)
        return c.reg_read(UC_ARM_REG_R0)

    def put_word(self, w):
        rec = S.RECORDS + S.RECORD * S.registry("browse.presets").word
        self.mu.mem_write(rec + 8, b"\x02")
        self.put(rec + S.VALUE, w)

    def set(self, **kw):
        """Settings by name; a delay in ms, "click", "now"; back in ms."""
        for name, v in kw.items():
            p = S.registry("browse." + name)
            if name == "back":
                v = B.BACK_MS.index(v)
            elif v in ("now", "click"):
                v = ("now", "click").index(v)
            else:
                v = B.DELAYS_MS.index(v, 2)
            self.word = self.word & ~(((1 << p.width) - 1) << p.lsb) | v << p.lsb
        self.put_word(self.word)

    def call(self, name, r0=0, r1=0):
        at = self.syms[name] if isinstance(name, str) else name
        mu = self.mu
        mu.reg_write(UC_ARM_REG_R0, r0)
        mu.reg_write(UC_ARM_REG_R1, r1 & 0xFFFFFFFF)
        mu.reg_write(UC_ARM_REG_SP, me.SP)
        mu.reg_write(UC_ARM_REG_LR, me.RET | 1)
        mu.emu_start(at | 1, me.RET, count=1_000_000)
        assert mu.reg_read(UC_ARM_REG_PC) == me.RET and mu.reg_read(UC_ARM_REG_SP) == me.SP
        return mu.reg_read(UC_ARM_REG_R0)

    def tick(self, n=1, us=10_000):
        """n ticks, `us` microseconds apart (10 ms; longer when what the tick's listeners do takes long)."""
        for _ in range(n):
            self.put(me.TIMER, self.get(me.TIMER) + us & 0xFFFFFFFF)
            self.mu.mem_write(me.EV, struct.pack("<BBHi", 3, 0, 0, 0))
            self.call(me.POST, me.EV)

    def listeners(self):
        """The class-3 listeners' functions, in the order they run."""
        head = self.lists + 8 * 3
        out, n = [], self.get(head)
        while n != head:
            out.append(self.get(n + 8))
            n = self.get(n)
            assert len(out) < 20
        return out

    def waiting(self, place):
        self.put(me.SCRATCH + 0x700, 0xDEAD)
        got = self.call("br_waiting", place, me.SCRATCH + 0x700)
        return self.get(me.SCRATCH + 0x700) if got else None

    def count(self):
        self.call("br_count_preset_load")

    def marks(self):
        return struct.unpack("<I4B2h2I4B", self.mu.mem_read(browse.MARKS, 24))

    def take(self):
        out, self.calls[:] = list(self.calls), []
        return out


class PresetSource(Source):
    """A source of presets: the core jumps into the firmware's preset load, which is counted by its hook and recorded here
    as ("preset", item) instead of run; load() only answers whether the item is loaded."""

    def __init__(self, core, k=3):
        super().__init__(core, k, PRESETS, preset=1)
        self.back_at = []
        core.mu.mem_write(LOAD, browse.branch(LOAD, core.syms["br_at_load"], False))
        core.mu.hook_add(UC_HOOK_CODE, self._body, begin=LOAD + 4, end=LOAD + 4)

    def _body(self, u, a, size, _):
        item = u.reg_read(UC_ARM_REG_R0) << 8 | u.reg_read(UC_ARM_REG_R1)
        self.core.calls.append(("preset", item))
        if self.can_load:
            self.at = item
        sp = u.reg_read(UC_ARM_REG_SP) + 5 * 4 + 0x1C
        back = struct.unpack("<I", u.mem_read(sp - 4, 4))[0]
        self.back_at.append((me.SP - sp, back))
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_PC, back | 1)

    def run(self, name, item):
        if name != "load":
            return super().run(name, item)
        self.core.calls.append(("load", self.k, item))
        return int(self.at == item)


@pytest.fixture
def core():
    return Core()


def test_as_now_returns_0(core):
    core.set(back=3000)
    for s in core.s:
        assert core.call("br_mode", s.place) == AS_NOW
        assert s.move(s.at + 1) == 0 and s.arrive(s.at + 1) == 0 and s.press() == 0
        assert core.waiting(s.place) is None
    assert core.listeners() == [] and core.calls == []


def test_modes(core):
    core.set(presets="click", blocks=500, chain=5000)
    assert [core.call("br_mode", p) for p in range(3)] == [CLICK, DELAY, DELAY]


@pytest.mark.parametrize("ms", B.DELAYS_MS[2:])
def test_delay_loads_once_after_last_move(core, ms):
    core.set(presets=ms, back=3000)
    s = core.s[0]
    assert s.move(101) == 1
    core.tick(ms // 10 - 1)
    assert core.calls == [] and core.waiting(PRESETS) == 101
    assert s.move(102) == 1                                 # one tick before the end: the delay starts again
    core.tick(ms // 10 - 1)
    assert core.calls == []
    core.tick()
    assert core.take() == [("load", 0, 102)] and core.loading_seen == [1] and core.call("br_loading") == 0
    core.tick(2 * ms // 10)
    assert core.calls == [] and core.waiting(PRESETS) is None


@pytest.mark.parametrize("start", [0x10000000, 0xFFFFFFFF - 300_000], ids=["", "the counter starts again"])
@pytest.mark.parametrize("us", [10_000, 12_500, 25_000])
def test_delay_is_the_time_set_however_long_a_tick_takes(core, us, start):
    core.put(me.TIMER, start)
    core.set(presets=1000, chain=1000, blocks="click", back=3000)
    for s, ms in ((core.s[0], 1000), (core.s[2], 1000), (core.s[1], 3000)):     # Goes Back's time too
        assert s.move(101) == 1
        core.tick(ms * 1000 // us - 1, us)
        assert core.calls == []
        core.tick(1, us)
        assert len(core.take()) == 1 and core.waiting(s.place) is None


@pytest.mark.parametrize("mode", ["click", 2000])
def test_press_early_loads_and_is_used_up(core, mode):
    core.set(presets=mode)
    s = core.s[0]
    s.move(105)
    core.tick(10)
    assert s.press() == 1 and core.take() == [("load", 0, 105)]
    assert s.press() == 0                                   # nothing waits any more: the firmware's own press
    core.tick(600)
    assert core.calls == []


def test_press_with_nothing_waiting_is_stock(core):
    core.set(presets="click", blocks="click", chain="click")
    assert [s.press() for s in core.s] == [0, 0, 0]
    core.s[0].move(101)
    assert core.s[1].press() == 0 and core.s[2].press() == 0 and core.waiting(PRESETS) == 101
    other = Source(core, 3, PRESETS)                        # another screen of the same place: not its wait
    assert other.press() == 0 and core.calls == []


@pytest.mark.parametrize("mode", ["click", 500])
def test_back_on_loaded_is_not_waiting(core, mode):
    core.set(presets=mode, back=3000)
    s = core.s[0]
    assert s.move(101) == 1 and s.move(100) == 1
    assert core.waiting(PRESETS) is None and s.press() == 0
    core.tick(400)
    assert core.calls == []
    assert s.arrive(100) == 1 and core.waiting(PRESETS) is None


@pytest.mark.parametrize("mode", ["click", 500])
def test_arrive_has_no_clock_but_a_press_loads(core, mode):
    core.set(blocks=mode, back=3000)
    s = core.s[1]
    s.none = 300
    assert s.arrive(300) == 1
    core.tick(700)
    assert core.calls == [] and core.waiting(BLOCKS) == 300
    assert s.press() == 1 and core.take() == [("load", 1, 300)]
    s.arrive(301)
    s.move(302)                                             # the first move starts the clock
    core.tick(700)
    assert core.take() == ([("home", 1)] if mode == "click" else [("load", 1, 302)])


@pytest.mark.parametrize("ms", B.BACK_MS[1:])
def test_goes_back_never_loads(core, ms):
    core.set(presets="click", back=ms)
    s = core.s[0]
    s.move(101)
    core.tick(ms // 10 - 1)
    s.move(102)
    core.tick(ms // 10 - 1)
    assert core.calls == [] and core.waiting(PRESETS) == 102
    core.tick()
    assert core.take() == [("home", 0)] and core.waiting(PRESETS) is None
    core.tick(ms // 10 + 5)
    assert core.calls == []


def test_goes_back_off_or_not_for_this_source(core):
    core.set(presets="click", chain="click")
    core.s[0].move(101)
    core.tick(2100)
    assert core.calls == [] and core.waiting(PRESETS) == 101
    core.set(back=3000)
    s = Source(core, 3, CHAIN, back=0)
    s.move(1)
    core.tick(400)
    assert ("home", 3) not in core.calls and core.waiting(CHAIN) == 1


@pytest.mark.parametrize("last", [False, True])
@pytest.mark.parametrize("how", ["delay", "click", "arrive"])
@pytest.mark.parametrize("place", [PRESETS, BLOCKS, CHAIN])
def test_panel_lock_drops_every_place(core, place, how, last):
    """Also in the tick that would load; nothing loads then or after the lock."""
    mode = 500 if how == "delay" else "click"
    core.set(presets=mode, blocks=mode, chain=mode, back=0)
    s = core.s[place]
    (s.arrive if how == "arrive" else s.move)(555)
    core.tick(49 if last else 1)
    core.mu.mem_write(PANEL_LOCK, b"\x01")
    core.tick()
    assert core.take() == [("home", place)] and core.waiting(place) is None
    core.tick(60)
    core.mu.mem_write(PANEL_LOCK, b"\x00")
    core.tick(60)
    assert core.calls == []


def test_panel_lock_drops_all_at_once_and_a_press(core):
    core.set(presets="click", blocks=500)
    s = PresetSource(core)
    s.move(0x105)
    s.press()
    core.s[1].move(201)
    core.mu.mem_write(PANEL_LOCK, b"\x01")
    core.tick()
    assert core.take() == [("home", 3), ("home", 1)]
    core.tick(60)
    assert core.calls == []


def test_panel_lock_with_a_load_just_made(core):
    """Set between the load and what follows it: that still comes, and it draws as a notice of the load does."""
    core.set(presets="click")
    s = PresetSource(core)
    s.move(0x105)
    s.press()
    core.tick()
    core.mu.mem_write(PANEL_LOCK, b"\x01")
    core.tick()
    assert core.take() == [("preset", 0x105), ("load", 3, 0x105)] and core.call("br_loading") == 0


def test_not_shown_drops_and_the_source_puts_its_screen_right(core):
    """home() is asked for once, also where the screen or its column is gone: the source knows what is up."""
    core.set(presets=500)
    s = core.s[0]
    s.move(101)
    s.up = 0
    core.tick()
    assert core.waiting(PRESETS) is None
    s.up = 1
    core.tick(100)
    assert core.calls == [("home", 0)] and s.press() == 0


def test_preset_count_drops_all_places(core):
    """Also the same preset again: nothing else changes."""
    core.set(presets=2000, blocks=2000, chain=2000)
    core.s[0].move(101)
    core.s[1].move(201)
    core.count()
    core.tick()
    assert core.take() == [("home", 0), ("home", 1)]
    core.s[2].move(301)
    core.count()
    core.tick()
    assert core.take() == [("home", 2)] and [core.waiting(p) for p in range(3)] == [None] * 3
    core.tick(300)
    assert core.calls == []


@pytest.mark.parametrize("site,pushed", [(0x28104484, 5 * 4 + 0x1C), (0x28104584, 4 * 4)])
def test_both_ways_a_preset_comes_in_drop_all_places(core, site, pushed):
    """The preset load, and the editor's write of the whole edit buffer, which leaves the loaded pair as it is: both
    are counted by the hook at their start, and nothing else has to change for every place to drop."""
    hook = next(h for h in browse.hooks(1) if h[0] == site)
    assert core.mu.mem_read(site, 4).hex() == hook[2]
    core.mu.mem_write(site, browse.branch(site, core.syms[hook[3]], hook[1] == "bl"))
    ran = []

    def body(u, a, size, _):                                # past the hook: its arguments, then out
        ran.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
        sp = u.reg_read(UC_ARM_REG_SP) + pushed
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp - 4, 4))[0] | 1)
    core.mu.hook_add(UC_HOOK_CODE, body, begin=site + 4, end=site + 4)
    core.set(presets=500, blocks=500, chain=500)
    for other in (1, 2):                                    # (the model and the chain never wait together)
        core.s[0].move(101)
        core.s[other].move(555)
        core.call(site, 0x12, 0x34)
        core.tick()
        assert core.take() == [("home", 0), ("home", other)]
        assert [core.waiting(p) for p in range(3)] == [None] * 3
    core.tick(100)
    assert core.calls == [] and ran == [(0x12, 0x34)] * 2


def test_external_load_in_the_last_tick(core):
    core.set(presets=500)
    s = core.s[0]
    s.move(101)
    core.tick(49)
    core.count()
    core.tick()
    assert core.take() == [("home", 0)]
    s.move(101)
    core.count()
    assert s.press() == 1 and core.take() == [("home", 0)]          # a press in the same moment: used up, loads nothing


def test_own_preset_load_drops_the_other_places(core):
    core.set(presets=500, blocks=5000)
    core.s[0].counts()
    core.s[1].move(201)
    core.s[0].move(101)
    core.tick(50)
    core.tick()
    assert core.take() == [("load", 0, 101), ("home", 1)]
    core.s[0].move(102)
    core.tick(50)
    assert core.take() == [("load", 0, 102)]                # its own count doesn't stand in the next wait's way


@pytest.mark.parametrize("what", ["at", "ctx"])
def test_silent_change_drops_at_expiry(core, what):
    """What was loaded, or the context, changed without any notice: dropped on the next tick, at a press and at a move."""
    core.set(blocks=500)
    s = core.s[1]
    s.move(201)
    setattr(s, what, 999)
    core.tick()
    assert core.take() == [("home", 1)]
    s.move(202)
    setattr(s, what, 998)
    assert s.press() == 1 and core.take() == [("home", 1)]
    s.move(203)
    setattr(s, what, 997)
    assert s.move(204) == 1 and core.take() == [("home", 1)] and core.waiting(BLOCKS) is None
    core.tick(100)
    assert core.calls == []


def test_pause_never_loads_none(core):
    core.set(blocks=500)
    s = core.s[1]
    s.none = 0
    s.move(0)
    core.tick(50)
    assert core.take() == [("home", 1)] and core.waiting(BLOCKS) is None
    s.move(0)
    assert s.press() == 1 and core.take() == [("load", 1, 0)]
    q = Source(core, 3, BLOCKS, pause=False)                # no pause_ok: everything loads
    q.move(0)
    core.tick(50)
    assert core.take() == [("load", 3, 0)]


@pytest.mark.parametrize("how,during", [(h, d) for h in ("the delay", "a press") for d in ("shown", "loaded", "context", "pause_ok")
                                        if (h, d) != ("a press", "pause_ok")])      # (a press doesn't ask)
@pytest.mark.parametrize("place", range(3))
def test_a_wait_dropped_while_it_is_looked_at(core, place, during, how):
    """A source's functions may wait for a lock of the firmware's. If the wait is gone when they return, there is nothing to
    load and nothing to put back; the place then works as before."""
    core.set(**{("presets", "blocks", "chain")[place]: 500})
    s = PresetSource(core) if place == PRESETS else core.s[place]
    wait = build(API + ("br_waits",))[1]["br_waits"] + 32 * place
    s.move(201)
    assert core.get(wait) == s.addr and core.get(wait + 4) == 201
    core.tick(49)
    ran, asked = s.run, []

    def run(name, item):
        got = ran(name, item)
        if name == during:
            asked.append(name)
            core.put(wait, 0)                               # (another task's br_drop)
        return got
    s.run = run
    if how == "a press":
        assert s.press() == 1
    core.tick(1)
    assert asked and core.take() == [] and core.waiting(place) is None and core.call("br_loading") == 0
    s.run = ran
    s.move(202)
    core.tick(50)
    assert [c for c in core.take() if c[0] != "home"] == [("preset", 202) if place == PRESETS else ("load", place, 202)]


def test_load_not_possible(core):
    core.set(blocks=500)
    s = core.s[1]
    s.can_load = 0
    s.move(201)
    assert s.press() == 1 and core.take() == [("load", 1, 201), ("home", 1)] and core.waiting(BLOCKS) is None
    s.move(201)
    core.tick(50)
    assert core.take() == [("load", 1, 201), ("home", 1)]


def test_setting_changed_while_waiting(core):
    s = core.s[0]
    core.set(presets=5000, back=3000)
    s.move(101)
    core.tick(10)
    core.set(presets="now")
    core.tick()
    assert core.take() == [("home", 0)] and core.waiting(PRESETS) is None
    core.set(presets=5000)
    s.move(101)
    core.set(presets="now")
    assert s.move(102) == 0 and core.calls == [] and core.waiting(PRESETS) is None      # the firmware goes on from here
    core.set(presets=5000)
    s.move(101)
    core.set(presets="now")
    assert s.press() == 1 and core.take() == [("home", 0)]
    core.set(presets=5000)                                  # a shorter delay: it starts again with the new time
    s.move(101)
    core.tick(400)
    core.set(presets=500)
    core.tick()                                             # (the tick that sees it)
    core.tick(50)
    assert core.take() == [("load", 0, 101)]
    s.move(102)                                             # delay -> click: Goes Back's time, no load
    core.set(presets="click")
    core.tick()
    core.tick(299)
    assert core.calls == []
    core.tick()
    assert core.take() == [("home", 0)]
    s.move(102)                                             # click -> delay
    core.set(presets=1000)
    core.tick()
    core.tick(100)
    assert core.take() == [("load", 0, 102)]
    core.set(presets="click")
    s.arrive(103)                                           # still no clock after an arrival
    core.set(presets=500)
    core.tick(700)
    assert core.calls == [] and core.waiting(PRESETS) == 103


def test_joystick_newest_wins(core):
    """The chain and the model on the joystick: a move in one puts the other's highlight back, whatever the settings; a
    preset waits on."""
    core.set(presets="click", blocks="click", chain="click")
    core.s[0].move(101)
    core.s[2].move(301)
    core.s[1].move(201)
    assert core.take() == [("home", 2)] and core.waiting(CHAIN) is None and core.waiting(BLOCKS) == 201
    core.s[2].move(302)
    assert core.take() == [("home", 1)] and core.waiting(BLOCKS) is None and core.waiting(PRESETS) == 101
    core.set(blocks="now")
    assert core.s[1].move(201) == 0 and core.take() == [("home", 2)]


# ---- presets: loaded by the tick, as the last thing it does ----
def test_preset_by_the_clock(core):
    """The load is entered from the event post itself, with the whole item, and returns to it; what follows comes with
    the next tick."""
    core.set(presets=500)
    s = PresetSource(core)
    s.move(0x2A7F)
    core.tick(49)
    assert core.calls == []
    core.tick()
    assert core.take() == [("preset", 0x2A7F)] and core.waiting(PRESETS) is None
    assert s.back_at == [(24, 0x2808B68D)]                  # the post's own six words, and its listener loop
    assert core.call("br_loading") == 1
    core.tick()
    assert core.take() == [("load", 3, 0x2A7F)] and core.call("br_loading") == 0
    core.tick(200)
    assert core.calls == []


def test_preset_press_waits_for_the_tick(core):
    """Whatever the clock and a pause's rules say; a second press before the tick is used up too."""
    core.set(presets="click", back=3000)
    s = PresetSource(core)
    s.none = 0x105
    s.move(0x105)
    core.tick(299)
    assert s.press() == 1 and s.press() == 1 and core.calls == [] and core.waiting(PRESETS) == 0x105
    core.tick()
    assert core.take() == [("preset", 0x105)]
    assert s.press() == 0 and core.take() == [("load", 3, 0x105)]       # after the load: the firmware's own press
    core.tick(400)
    assert core.calls == []


def test_preset_press_then_a_load_from_elsewhere(core):
    core.set(presets="click")
    s = PresetSource(core)
    s.move(0x105)
    assert s.press() == 1
    core.count()
    core.tick(3)
    assert core.take() == [("home", 3)]


def test_preset_press_then_a_move(core):
    """The newest wins: the press was for the item before, so the new one waits for its own."""
    core.set(presets="click")
    s = PresetSource(core)
    for then in (s.move, s.arrive):
        s.move(0x105)
        s.press()
        assert then(0x106) == 1
        core.tick(3)
        assert core.calls == [] and core.waiting(PRESETS) == 0x106
    s.press()
    core.call("br_drop", PRESETS, 0)
    s.move(0x107)
    core.tick(3)
    assert core.calls == [] and core.waiting(PRESETS) == 0x107


def test_preset_press_then_the_screen_goes(core):
    core.set(presets="click")
    s = PresetSource(core)
    s.move(0x105)
    s.press()
    s.up = 0
    core.tick(3)
    assert core.calls == [("home", 3)] and core.waiting(PRESETS) is None


@pytest.mark.parametrize("call", ["tick", "move", "arrive", "press", "drop"])
@pytest.mark.parametrize("ok", [1, 0])
def test_preset_follow_up_at_the_next_call(core, call, ok):
    """Once, before the call does its own work; a load that failed puts the highlight back, and the call is used up."""
    core.set(presets=500)
    s = PresetSource(core)
    s.can_load = ok
    s.move(0x105)
    s.press()
    core.tick()
    assert core.take() == [("preset", 0x105)]
    got = {"tick": core.tick, "move": lambda: s.move(0x106), "arrive": lambda: s.arrive(0x106), "press": s.press,
           "drop": lambda: core.call("br_drop", PRESETS, 1)}[call]()
    assert core.take() == [("load", 3, 0x105)] + ([] if ok else [("home", 3)])
    assert core.waiting(PRESETS) == (0x106 if ok and call in ("move", "arrive") else None)
    if call in ("move", "arrive", "press"):
        assert got == (0 if ok and call == "press" else 1)
    core.tick()
    assert core.calls == [] and core.call("br_loading") == 0


def test_preset_follow_up_waits_for_its_own_place(core):
    """A call for another place leaves it to the tick. The tick that loads handles no other place; the next one drops them."""
    core.set(presets=500, blocks=500, chain=500)
    s = PresetSource(core)
    s.move(0x105)
    core.s[1].move(201)
    core.tick(50)
    assert core.take() == [("preset", 0x105)] and core.waiting(BLOCKS) == 201
    core.call("br_drop", BLOCKS, 0)
    core.s[2].move(301)
    assert core.calls == [] and core.call("br_loading") == 1
    core.tick()
    assert core.take() == [("load", 3, 0x105)] and core.waiting(CHAIN) == 301
    s.move(0x106)
    core.s[2].move(302)
    s.press()
    core.tick()
    assert core.take() == [("preset", 0x106)]
    core.tick()
    assert core.take() == [("load", 3, 0x106), ("home", 2)]


def test_preset_follow_up_when_the_screen_is_gone_or_after_a_restart(core):
    core.set(presets=500)
    s = PresetSource(core)
    for gone in (True, False):
        s.move(0x105)
        s.press()
        core.tick()
        assert core.take() == [("preset", 0x105)]
        if gone:
            s.up = 0
        else:
            core.empty_lists()
            s.move(0x107)
        core.tick()
        assert core.calls == [] and core.call("br_loading") == 0
        s.up, s.at = 1, 0x400


def test_drop(core):
    core.set(presets="click")
    core.call("br_drop", PRESETS, 1)
    assert core.calls == []
    core.s[0].move(101)
    core.call("br_drop", PRESETS, 0)
    assert core.calls == [] and core.waiting(PRESETS) is None
    core.s[0].move(101)
    core.call("br_drop", PRESETS, 1)
    assert core.take() == [("home", 0)]


def test_source_calls_back_into_the_core(core):
    """home() and load() run with nothing waiting any more, so a notice that drops the place again does nothing."""
    core.set(presets=500)
    s = core.s[0]
    seen = []

    def look():
        seen.append(core.mu.mem_read(browse.MARKS + 4, 1)[0])
    s.on_load = s.on_home = look
    core.s[0].move(101)
    core.mu.mem_write(browse.MARKS + 4, b"\x01")            # (as the preset source marks it)
    core.tick(50)
    core.s[0].move(102)
    core.mu.mem_write(browse.MARKS + 4, b"\x01")
    core.call("br_drop", PRESETS, 1)
    assert seen == [0, 0] and core.take() == [("load", 0, 101), ("home", 0)]


def test_two_screens_of_one_place(core):
    core.set(presets="click")
    a, b = core.s[0], Source(core, 3, PRESETS)
    b.at = a.at
    a.move(101)
    a.up = 0
    assert b.move(102) == 1 and core.calls == [] and core.waiting(PRESETS) == 102
    assert a.press() == 0 and b.press() == 1 and core.take() == [("load", 3, 102)]


def test_listener_registered_once_and_again_after_restart(core):
    core.set(presets=500, blocks=500)
    s = core.s[0]
    s.move(101)
    assert len(core.listeners()) == 1
    s.move(102)
    core.s[1].arrive(201)
    assert len(core.listeners()) == 1
    core.mu.mem_write(browse.MARKS + 4, b"\x01")
    core.empty_lists()                                      # a restart that kept the module's memory
    assert core.waiting(PRESETS) is None and s.press() == 0 and core.calls == []
    assert core.marks()[1] == 0
    assert s.move(103) == 1 and len(core.listeners()) == 1
    core.tick(50)
    assert core.take() == [("load", 0, 103)]
    core.tick(100)
    assert core.calls == [] and core.waiting(BLOCKS) is None


def test_bad_setting_word_is_as_now(core):
    core.set(presets="click")
    assert core.call("br_mode", PRESETS) == CLICK
    core.put_word(core.word & 0x07FFFFFF)                   # not a pack word
    assert core.call("br_mode", PRESETS) == AS_NOW
    p = S.registry("browse.presets")
    for v in range(len(B.DELAYS_MS), 1 << p.width):         # past the last choice
        core.put_word(S.PACK_WORD | v << p.lsb)
        assert core.call("br_mode", PRESETS) == AS_NOW, v
        assert core.s[0].move(101) == 0


def test_marks_at_their_place(core):
    assert core.marks() == (browse.MAGIC, 0, 0, 0, 0, -1, -1, 0, 0xFFFFFFFF, 0, 0, 0, 0)
