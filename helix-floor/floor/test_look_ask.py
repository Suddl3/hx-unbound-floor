"""The first-time question (m4/look_ask.h): which screens, Default or Look A? Whole screens and keys, on the rig of
look_interface_emu.py (its environment; LOOK_FRESH=1 while the image has an older boot code). The boot code's task runs here
from one of its waits to the next, with the firmware's own key, setting and paint code in between.

The box's letters are the real ones (its font is in the image); the stock's text on the screens behind it is drawn as boxes.
LOOK_ASK_SHOTS=folder: PNGs of the question."""
import copy
import functools
import os
import struct

import pytest

pytest.importorskip("unicorn")
import look_interface_emu as L  # noqa: E402

L.have()
import browse_emu as be  # noqa: E402
import look_boot as lb  # noqa: E402
import look_panel_live as pl  # noqa: E402
import metro_emu as me  # noqa: E402
import model_names as M  # noqa: E402
import settings as S  # noqa: E402
import test_browse_copy as copy_  # noqa: E402
import test_browse_draw_chain as dc  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_SP)

BOX = (84, 66, 716, 272)                                # x0, y0, x1, y1
KNOB_1, KNOB_6 = 12, 17
DEFAULT, LOOK_A = 0, 1
WAITING, ON, IS_DEFAULT, ASKING = 0, 2, 5, 6            # the boot code's status
WORD = lb.look_field()[0]
UNSET, CHOSEN = S.PACK_WORD, S.PACK_WORD | lb.asked_bit()
BY_HAND = CHOSEN | 1 << 8                               # Default chosen in the settings
PICTURES = 3 << 11                                      # Block Pictures and Focus View at Off
NAMES = 1 << 13                                         # Model Names at Real
STORED = {KNOB_1: BY_HAND | PICTURES, KNOB_6: CHOSEN | NAMES}
METER = S.RECORDS + S.RECORD * 58 + S.VALUE             # the DSP meter's word: bit 0 its blocks (1: On), bits 1 and 2 its paths
METERS = {KNOB_1: 0b010, KNOB_6: 0b001}                 # (0 meters, 1 Off, 3 numbers) after an answer on a new unit
SET_GLOBAL = 0x28150914                                 # (store, id, value, 1): the stock's setter
PAD, POST = 0x2808BDC4, 0x2808B668
SURE = 0x28180678
REPAINT = 0x2808A060
SAVE_TICK, SAVE = 0x2814F25C, 0x2814F14C                # the settings' store: its 10 ms tick, its writing
STORE_STATE, WRITE_STEPS, WRITE_FILE, WRITE_FILE_GATE = 0x284E80A0, (0x280FA738, 0x280FA750), 0x280FB38C, 0x284E9644


class Asking(L.Screen):
    """A unit nobody has chosen a look on, up to where its boot code starts to count."""

    def _boot_look_a(self):
        self.hooks = []
        self.made, self.slept, self.running, self.context, self.passed = [], [], False, None, []
        self._at(be.TASK_CREATE, self.create)
        self._at(be.TASK_START, lambda u, a, s, _: self._back(u))
        self._at(be.DELAY, self.delay)
        self.look_a = False

    def create(self, u, a, s, _):
        self.made.append([u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R2, UC_ARM_REG_R3)])
        self._back(u, 1)

    def delay(self, u, a, s, _):
        if self.running:
            self.slept.append(u.reg_read(UC_ARM_REG_R0))
            u.emu_stop()
        else:
            self._back(u)

    def count(self, n=be.SETTLE_TICKS + 5):
        """The foot switch task's loop until the boot code has done its part there."""
        boot = self.get(be.DELAY_SLOT) & ~1
        for _ in range(n):
            self.call(boot, 100, ret=be.FOOT_LOOP)
            if self.status() != WAITING:
                break
        return self

    def status(self):
        return self.get(self.at("lb_status"))

    def at(self, name):
        return symbols()[name]

    def drawn(self):
        return self.get(self.at("lb_drawn"))

    def task(self):
        """The boot code's task, from where it waits to its next wait; then the frames it asked for."""
        mu = self.mu
        if self.context is None:
            entry, stack, size = self.made[0]
            for r in me.SAVED:
                mu.reg_write(r, 0)
            mu.reg_write(UC_ARM_REG_SP, stack + size)
            start = entry | 1
        else:
            mu.context_restore(self.context)
            start = mu.reg_read(UC_ARM_REG_LR) | 1
        self.running, n = True, len(self.slept)
        mu.emu_start(start, me.RET, count=400_000_000)
        self.running = False
        assert len(self.slept) == n + 1, hex(mu.reg_read(UC_ARM_REG_PC))
        self.context = mu.context_save()
        self.flush()
        return self

    def turns(self, n=3):
        for _ in range(n):
            self.task()
            self.settle()
        return self

    def ask(self):
        self.count()
        assert self.status() == ASKING and len(self.made) == 1
        self.turns()
        assert self.drawn() == 1
        return self

    def finish(self):
        """Until the task has nothing more to do but wait."""
        for _ in range(40):
            self.turns(1)
            if self.status() in (ON, IS_DEFAULT) or self.status() > 0x100:
                break
        self.turns(2)
        self.look_a = self.present = self.status() == ON
        self.flush()
        self.settle()
        return self

    def listen(self):
        """Notes every event that gets past the question."""
        self.passed = []
        self.hook(self.get(pl.POST_LITERAL) & ~1, self.heard)

    def hook(self, at, what):
        """For this test only (unit() takes it away)."""
        self.hook_range(at, at, what)

    def hook_range(self, at, to, what):
        self.hooks.append(self.mu.hook_add(UC_HOOK_CODE, what, begin=at, end=to))
        self.mu.ctl_flush_tb()

    def heard(self, u, *_):
        event = u.reg_read(UC_ARM_REG_R0)
        self.passed.append(struct.unpack("<BBxxi", u.mem_read(event, 8)))

    def word(self, value=None):
        if value is not None:
            self.put(WORD, value)
        return self.get(WORD)


@functools.lru_cache(None)
def symbols():
    near = L.fresh_parts(L.path_of("look"))             # (compiled for the image's layout)
    boot = next(d for a, d in near if a == lb.VA)
    code = L.rig("default").read(lb.VA, 64)
    assert code == boot[:64], "the image's boot code is not this folder's: LOOK_FRESH=1"
    return L.FRESH_SYMBOLS


@functools.lru_cache(None)
def ready():
    v = Asking("look")
    v._core()
    v.costs()
    v.grid(L.ONE_ROW, L.FILLED, 1)
    v.put(v.get(v.get(be.MAIN_NODE)) + 8, v.get(be.INSPECTOR_SHOW))
    v.show(0, 0)
    v.show(0, 1)
    v.mu.mem_write(dc.FRAMES, bytes(2 * dc.SIZE))
    v.mu.mem_write(dc.HOME + 0x5F, b"\1")
    v.done()
    v.word(UNSET)
    return v, {(b, k): v.read(b + k, n) for b, k, n in copy_.PARTS}, {n: copy.deepcopy(getattr(v, n)) for n in copy_.STATE}


def unit(word=UNSET, meters=0):
    """meters: the DSP meter's bits of its word (0: a new unit's, the blocks Off and the paths' meters on)."""
    v, memory, state = ready()
    for h in v.hooks:
        v.mu.hook_del(h)
    v.hooks.clear()
    v.recording = True
    for (b, k), was in memory.items():
        if v.read(b + k, len(was)) != was:
            v.mu.mem_write(b + k, was)
    v.mu.ctl_flush_tb()
    for name, value in state.items():
        setattr(v, name, copy.deepcopy(value))
    v.notices.clear()
    v.calls.clear()
    v.ids, v.full, v.number, v.texts = {}, 0, 1, []
    v.made, v.slept, v.running, v.context, v.passed, v.look_a, v.present = [], [], False, None, [], False, False
    v.word(word)
    v.put(METER, v.get(METER) & ~7 | meters)
    v.sets = []
    v.hook(SET_GLOBAL, lambda u, *_: v.sets.append(u.reg_read(UC_ARM_REG_R1)))
    return v


def frames(v):
    return [v.read(dc.FRAMES + dc.SIZE * n, dc.SIZE) for n in (0, 1)]


def outside(picture):
    x0, y0, x1, y1 = BOX
    out = bytearray(picture)
    for y in range(y0, y1):
        out[(y * 800 + x0) * 2:(y * 800 + x1) * 2] = bytes(2 * (x1 - x0))
    return bytes(out)


def same(name, now, want):
    if now != want:
        L.shot(name, now, want)
    assert L.difference(now, want) is None, name


def picture(name, frame):
    if os.environ.get("LOOK_ASK_SHOTS"):
        from PIL import Image
        out = Image.new("RGB", (800, 480))
        out.putdata([tuple((p >> s & 31) * 255 // 31 for s in (10, 5, 0)) for p in dc.pixels(frame)])
        out.save(os.path.join(os.environ["LOOK_ASK_SHOTS"], f"ask_{name}.png"))


WALK = ("home", "presets", "home", "settings", "focus", "models", "home")


def walk(v):
    return [(n, screen, step, p) for n, screen in enumerate(WALK) for step, p in L.SCREENS[screen](v).items()]


@functools.lru_cache(None)
def chosen_before(kind):
    """The unit where this look had been chosen: its screen once it is on, some code and pointers, and a walk of screens."""
    key = KNOB_1 if kind == "default" else KNOB_6
    v = unit(STORED[key], METERS[key]).count()
    if kind == "look":
        v.finish()
        assert v.status() == ON
    start = v.done()
    return start, [v.read(at, n) for at, n in L.CODE], v.read(v.get(pl.NODE_AT), 24), walk(v)


def as_never_asked(v, kind, code=True):
    """v is as a unit where this look had been chosen before, there and on every screen after it."""
    start, places, node, screens = BEFORE[kind]
    same(f"answered - {kind}", v.done(), start)
    for (at, n), want in zip(L.CODE, places) if code else ():      # (some modules' own data is in there too)
        now = v.read(at, n)
        other = [at + k for k in range(0, n, 4) if now[k:k + 4] != want[k:k + 4]]
        assert set(other) <= {dc.FRAME_NOW}, [hex(a) for a in other][:8]        # (which of the two frames is next)
    assert v.read(v.get(pl.NODE_AT), 24) == node
    for (n, screen, step, want), (*_, got) in zip(screens, walk(v)):
        same(f"after the question - {kind} {n} {screen} {step}", got, want)


BEFORE = {}


@pytest.fixture(autouse=True, scope="module")
def before():
    """(first: there is one rig, and a unit in use is put back by the next one)"""
    BEFORE.update({kind: chosen_before(kind) for kind in ("default", "look")})


def clean(v):
    assert v.get(PAD) == 0 and v.read(POST, 4) == L.rig("default").read(POST, 4), "the event post is not as it was"
    assert not v.drawn()


def test_unset_asks_over_the_home_screen():
    v = unit()
    v.count(be.SETTLE_TICKS - 10)
    assert v.status() == WAITING and not v.made
    v.ask()
    a, b = frames(v)
    want = L.rig("default").done()
    assert a == b, "the two frames"
    same("the question", outside(a), outside(want))
    assert L.difference(a, want)[1:] == (BOX[0], BOX[1], BOX[2] - 1, BOX[3] - 1)
    picture("home", a)
    v.turns(30)
    assert v.word() == UNSET and frames(v) == [a, a] and v.status() == ASKING, "it waits, and stores nothing"
    assert set(v.slept) == {50000}, "and sleeps between two looks"


@pytest.mark.parametrize("key, kind", [(KNOB_1, "default"), (KNOB_6, "look")])
def test_an_answer_is_stored_and_starts_the_look(key, kind):
    v = unit().ask()
    v.press(key)
    assert v.word() == UNSET, "the key's task stores nothing itself"
    v.finish()
    assert v.word() == STORED[key]
    assert v.status() == (ON if kind == "look" else IS_DEFAULT)
    clean(v)
    assert frames(v)[0] == frames(v)[1]
    if kind == "default":
        same("answered", frames(v)[0], without(L.rig("default")).done())
        assert v.get(be.DELAY_SLOT) == be.DELAY_STOCK
    as_never_asked(v, kind)


@pytest.mark.parametrize("word, status", [(STORED[KNOB_1], IS_DEFAULT), (STORED[KNOB_6], 1)])
def test_never_again(word, status):
    v = unit(word).count()
    assert v.status() == status and len(v.made) == (status == 1)
    assert v.get(PAD) == 0 and not v.drawn() and v.word() == word


@pytest.mark.parametrize("word", [0, 0xFFFFFFFF, 1 << 10 | 1 << 8])
def test_a_word_that_cannot_be_read_asks(word):
    v = unit(word).ask()
    v.press(KNOB_1)
    v.finish()
    assert v.word() == STORED[KNOB_1]


def test_the_other_fields_of_the_word_are_kept():
    others = 0x7FFFFFF & ~(3 << 8 | NAMES | lb.asked_bit())
    v = unit(UNSET | others).ask()
    v.press(KNOB_1)
    v.finish()
    assert v.word() == STORED[KNOB_1] | others


def without(v):
    """What the answer Default leaves off, off by its settings."""
    for key, value in (("pictures.blocks", 0), ("pictures.focus_view", 0), ("dsp_meter.blocks", 1), ("dsp_meter.paths", 0)):
        v.setting(key, value)
    return v


OTHERS = 0x7FFFFF8                                      # every other bit of the meter's word (the metronome's among them)


@pytest.mark.parametrize("others", [0, OTHERS])
@pytest.mark.parametrize("key, was, want", [
    (KNOB_1, 0b000, 0b010), (KNOB_1, 0b001, 0b010), (KNOB_1, 0b110, 0b010), (KNOB_1, 0b010, 0b010),
    (KNOB_6, 0b000, 0b001), (KNOB_6, 0b010, 0b111), (KNOB_6, 0b110, 0b111), (KNOB_6, 0b001, 0b001), (KNOB_6, 0b011, 0b111)])
def test_an_answer_brings_its_set(key, was, want, others):
    """Default: the four Off. Look A: those that are Off go On, the paths as numbers; meters stay meters."""
    v = unit(UNSET | PICTURES * (key == KNOB_6))
    v.put(METER, S.PACK_WORD | others | was)
    v.ask()
    v.press(key)
    assert not v.sets
    v.finish()
    assert v.get(METER) == S.PACK_WORD | others | want and v.word() == STORED[key]
    assert v.sets == [58] * (was != want) + [62], "the word with the answer last, and none for nothing"


@pytest.mark.parametrize("word", [0, 0xFFFFFFFF])
@pytest.mark.parametrize("key", [KNOB_1, KNOB_6])
def test_a_meter_word_that_cannot_be_read(key, word):
    v = unit()
    v.put(METER, word)
    v.ask()
    v.press(key)
    v.finish()
    assert v.get(METER) == S.PACK_WORD | METERS[key]


@pytest.mark.parametrize("first, then", [(KNOB_1, KNOB_1), (KNOB_1, KNOB_6), (KNOB_6, KNOB_1), (KNOB_6, KNOB_6)])
def test_without_power_between_the_two_writes(first, then):
    """The meter's word is stored, the answer is not: it asks again, and the next answer brings its whole set."""
    v = unit(UNSET, METERS[first]).ask()
    v.press(then)
    v.finish()
    want = 0b111 if (first, then) == (KNOB_1, KNOB_6) else METERS[then]       # (the paths were Off: numbers)
    assert (v.get(METER) & 7, v.word()) == (want, STORED[then])


@pytest.mark.parametrize("word, meters", [
    (BY_HAND, 0b001), (BY_HAND | NAMES, 0b001), (CHOSEN | PICTURES, 0b010), (STORED[KNOB_1], 0b111), (CHOSEN, 0b010), (BY_HAND | 1 << 11, 0)])
def test_after_an_answer_nothing_is_written_at_a_start(word, meters):
    """Another look by the setting or an editor, or a change of one of the four: they stay as they are."""
    v = unit(word, meters).count()
    if v.status() == 1:
        v.finish()
    assert not v.sets and v.word() == word and v.get(METER) & 7 == meters


def test_default_after_the_answer_has_no_pictures_and_no_meters():
    """At once, with NAM blocks on the chain whose captures have pictures: NAM's own drawings, and no DSP meter."""
    import test_pictures_setting as P
    v = unit(meters=0b001)
    P.store(v, 1)
    L.chain(v, L.ONE_ROW, L.NAM_BLOCKS, 1, L.NAM)
    v.ask()
    v.press(KNOB_1)
    v.finish()
    got = v.done()
    v.press(L.HOME_KEY)
    assert v.done() == got, "Home opens nothing"
    want = L.rig("default")
    P.store(want, 0)
    want.setting("dsp_meter.blocks", 1)
    want.setting("dsp_meter.paths", 0)
    L.chain(want, L.ONE_ROW, L.NAM_BLOCKS, 1, L.NAM)
    same("default without", got, want.done())


def test_default_by_hand_before_it_could_ask():
    v = unit(UNSET | 1 << 8).count()
    assert v.status() == ASKING                         # (its task stores that a look has been chosen)
    v.finish()
    assert v.status() == IS_DEFAULT and v.word() == BY_HAND and v.get(be.DELAY_SLOT) == be.DELAY_STOCK
    assert v.sets == [62] and v.get(METER) & 7 == 0, "the pictures and the meters as they were"
    clean(v)
    same("by hand", v.done(), L.rig("default").done())


@pytest.mark.parametrize("word, stored, status", [
    (UNSET | 1 << 8, BY_HAND, IS_DEFAULT),              # the knob in Global Settings, or an editor
    (CHOSEN, CHOSEN, ON), (STORED[KNOB_1], STORED[KNOB_1], IS_DEFAULT)])        # a backup restored
def test_changed_by_hand_while_it_asks(word, stored, status):
    v = unit().ask()
    v.word(word)
    v.finish()
    assert v.status() == status and v.word() == stored and 58 not in v.sets
    clean(v)


def test_on_its_page_in_global_settings():
    """The knob on the page: the box is away, the choice counts, and the screens go on."""
    v = unit().ask()
    v.go(L.SETTINGS_VIEW, L.SETTINGS_LAYER)
    v.turns()
    assert not v.get(v.at("lb_status")) == IS_DEFAULT
    v.setting(L.SETTING, DEFAULT)
    v.finish()
    assert v.status() == IS_DEFAULT and v.word() == BY_HAND and 58 not in v.sets
    clean(v)
    v.go(0, 1)
    without(v)
    as_never_asked(v, "default", code=False)


@pytest.mark.parametrize("what, at, value, status", [
    ("the free word taken", PAD, 0x10001, ON), ("no font", lb.lh.FONT_VA, 0, 0x106),
    ("the event post not as built", POST, 0xBF00BF00, 0x10F),
    ("another home paint", None, 0x1001F2DF, 0x103)])
def test_anything_missing_is_look_a_without_a_question(what, at, value, status):
    v = unit()
    v.put(at or v.get(pl.NODE_AT) + 4, value)
    v.count()
    if at == POST:                                      # (no event can be posted in this rig then)
        v.flush = lambda: None
    try:
        for _ in range(12):
            v.task()
            assert not v.drawn()
            if v.status() != ASKING and v.status() != 1:
                break
    finally:
        v.__dict__.pop("flush", None)
    assert v.status() == status and v.word() == UNSET


def test_only_its_two_keys_are_held_back():
    v = unit().ask()
    v.recording = False
    v.listen()
    events = [(1, code, value) for code in range(64) for value in (1, 3, 2) if code not in (KNOB_1, KNOB_6)]
    events += [(2, code, 1) for code in range(7)] + [(3, 0, 0), (4, 0, 1), (5, 1, 6), (6, 0, 64), (6, 1, 3)]
    target = v.get(pl.POST_LITERAL)
    v.put(pl.POST_LITERAL, be.BUS + 0x101)              # the stock does not act here: which events reach it?
    v.mu.mem_write(be.BUS + 0x100, b"\x70\x47")
    v.listen()
    for e in events:
        v.post(*e)
    assert v.passed == events
    v.passed.clear()
    for e in ((1, KNOB_1, 1), (1, KNOB_1, 5), (1, KNOB_1, 2)):
        v.post(*e)
    assert not v.passed and v.get(v.at("lb_drawn"))
    v.post(1, KNOB_6, 1)                                # answered already: the stock's again
    v.post(1, KNOB_6, 2)
    assert v.passed == [(1, KNOB_6, 1), (1, KNOB_6, 2)]
    v.put(pl.POST_LITERAL, target)
    v.finish()
    assert v.word() == STORED[KNOB_1], "a long press is an answer too"
    clean(v)


def test_a_press_from_before_keeps_its_release():
    """Knob 1 held down as the box comes up: its release is the stock's, and no answer."""
    v = unit()
    v.recording = False
    v.count()
    v.post(1, KNOB_1, 1)
    v.turns()
    assert v.drawn()
    v.listen()
    v.post(1, KNOB_1, 2)
    assert v.passed == [(1, KNOB_1, 2)]
    v.turns()
    assert v.word() == UNSET and v.drawn()


def test_a_press_it_held_back_keeps_its_release_back():
    """Another screen comes between the two: no answer, and the stock never sees a release without its press."""
    v = unit().ask()
    v.recording = False
    v.listen()
    v.post(1, KNOB_6, 1)
    v.go(6, 1)
    v.turns()
    assert not v.drawn() or v.view() == 6
    v.passed.clear()
    v.post(1, KNOB_6, 2)
    assert (1, KNOB_6, 2) not in v.passed
    v.turns()
    assert v.word() == UNSET and v.status() == ASKING


def paint(v, between=lambda: None):
    """One paint of the home view through the box's; between: what other tasks do in the middle of the stock's paint.
    -> how many instructions of the box's own it took."""
    mu, now, count = v.mu, v.get(dc.FRAME_NOW), [0]
    stock = lb.hl.HOME_PAINT
    assert v.get(v.get(pl.NODE_AT) + 4) & ~1 == v.at("ask_paint")
    v.hook_range(lb.VA, lb.VA + lb.LIMIT, lambda *_: count.__setitem__(0, count[0] + 1))
    for r in me.SAVED:
        mu.reg_write(r, 0)
    mu.reg_write(UC_ARM_REG_R0, dc.FRAMES + dc.SIZE * now)
    mu.reg_write(UC_ARM_REG_R1, be.HOME)
    mu.reg_write(UC_ARM_REG_SP, me.SP - 0x1000)
    mu.reg_write(UC_ARM_REG_LR, me.RET | 1)
    mu.emu_start(v.at("ask_paint") | 1, stock & ~1, count=20_000_000)
    assert mu.reg_read(UC_ARM_REG_PC) == stock & ~1
    context, before = mu.context_save(), count[0]
    between()
    mu.context_restore(context)
    count[0] = before
    mu.emu_start(stock | 1, me.RET, count=400_000_000)
    assert mu.reg_read(UC_ARM_REG_PC) == me.RET
    mu.mem_write(dc.FRAMES + dc.SIZE * (now ^ 1), v.read(dc.FRAMES + dc.SIZE * now, dc.SIZE))
    return count[0]


@pytest.mark.parametrize("key", [KNOB_1, KNOB_6])
def test_an_answer_in_the_middle_of_a_paint(key):
    """The key's task runs in front of the render task, while the stock has its own pixels back for its paint."""
    v = unit().ask()
    v.recording = False
    v.listen()
    paint(v, lambda: (v.post(1, key, 1), v.post(1, key, 2), v.post(1, key, 3)))
    assert not v.passed, "the stock got a part of the press"
    v.finish()
    assert v.word() == STORED[key]


def test_a_paint_under_the_box_is_cheap():
    """The box is drawn when it comes up; after that its pixels and those under it only change places."""
    v = unit().ask()
    was = frames(v)
    assert paint(v) < 300_000
    assert frames(v) == was


@pytest.mark.parametrize("answer, held", [(KNOB_1, KNOB_6), (KNOB_6, KNOB_1)])
def test_the_other_knob_held_long_after_the_answer(answer, held):
    v = unit().ask()
    v.recording = False
    v.post(1, held, 1)
    v.post(1, held, 5)
    v.press(answer)
    v.finish()
    assert v.word() == STORED[answer] and v.status() == (ON if answer == KNOB_6 else IS_DEFAULT), "the look does not wait"
    for _ in range(150):
        v.task()
    v.listen()
    v.post(1, held, 2)
    v.post(1, held, 3)
    assert not v.passed, "a release without its press"
    v.post(1, 3, 1)
    assert v.passed == [(1, 3, 1)]
    v.turns(3)
    assert v.get(PAD) == 0 and v.read(POST, 4) == L.rig("default").read(POST, 4), "then the post is as it was"


def test_no_paint_is_asked_for_on_another_screen():
    v = unit().ask()
    asked_for = []
    v.go(6, 1)
    v.turns()
    v.hook(REPAINT, lambda *_: asked_for.append(1))
    for _ in range(20):
        v.task()
    assert not asked_for
    v.go(0, 1)
    v.turns()
    assert v.drawn()
    asked_for.clear()
    for _ in range(20):
        v.task()
    assert not asked_for, "nor while the box is there"


def test_look_a_after_other_screens():
    v = unit().ask()
    for away in (tuner, settings, presets):
        away(v)
        v.turns()
        v.go(0, 1)
        v.turns()
        assert v.drawn(), away.__name__
    focus(v)
    v.turns()
    focus(v)
    v.turns()
    v.press(KNOB_6)
    v.finish()
    assert v.status() == ON and v.word() == STORED[KNOB_6]
    clean(v)
    for (n, screen, step, want), (*_, got) in zip(BEFORE["look"][3], walk(v)):
        if n:                                           # (the first home screen has what the other screens left)
            same(f"look after others {n} {screen} {step}", got, want)


@pytest.mark.parametrize("when", ["on before", "on during", "off during"])
def test_the_real_metronome_with_the_question_up(when, monkeypatch):
    """Its own install and removal find the post's literal as they expect it, whatever comes first."""
    monkeypatch.setenv("METRO_BOOT_HXF", L.path_of("look"))
    import test_metro_boot as B
    if B.ON != L.path_of("look"):
        pytest.skip("METRO_BOOT_HXF is another image")
    monkeypatch.setattr(B, "UP", False)
    symbols()
    f = B.floor()[1]
    f.init()
    f.tick(3)
    f.mu.mem_write(lb.VA, next(d for a, d in L.fresh_parts(L.path_of("look")) if a == lb.VA))
    literal, stock = f.get(pl.POST_LITERAL), f.get(POST)

    def switch(on):
        f.set("on", on)
        f.tick(12)
    if when != "on during":
        switch(1)
    f.put(PAD, L.FRESH_SYMBOLS["ask_post"] | 1)         # as ask() does
    f.put(POST, 0xF000F8DF | PAD - pl.POST_LITERAL << 16)
    f.mu.ctl_flush_tb()
    switch(when != "off during")
    assert f.get(pl.POST_LITERAL) == (literal if when == "off during" else f.syms["mm_filter"] | 1)
    assert f.post(1, 3, 1) == [(1, 3, 1)], "events come through both"
    f.put(POST, stock)
    f.put(PAD, 0)
    f.mu.ctl_flush_tb()
    f.tick(3)
    s = f.status()
    assert (s["mask"], s["refused"], s["chained"]) == (0 if when == "off during" else 0x7F, 0, 0)
    assert f.post(1, 3, 1) == [(1, 3, 1)]


def tuner(v):
    v.go(6, 1)


def focus(v):
    v.press(L.HOME_KEY)


def action(v):
    v.press(L.ACTION_KEY)


def presets(v):
    v.press(18)


def settings(v):
    v.go(L.SETTINGS_VIEW, L.SETTINGS_LAYER)


@pytest.mark.parametrize("away, back", [(tuner, lambda v: v.go(0, 1)), (focus, focus), (action, focus),
                                        (settings, lambda v: v.go(0, 1)), (presets, focus)],
                         ids=["tuner", "focus view", "action menu", "global settings", "preset list"])
def test_away_on_every_other_screen(away, back):
    v, plain = unit().ask(), L.rig("default")
    asked = frames(v)[0]
    away(v)
    away(plain)
    v.turns()
    same(f"away {away.__name__}", v.done(), plain.done())
    v.recording = False
    v.listen()
    v.post(3, 0)
    assert v.get(v.at("lb_status")) == ASKING and v.passed == [(3, 0, 0)]
    v.flush()
    back(v)
    back(plain)
    v.turns()
    now = v.done()
    assert v.drawn(), "back with the home screen"
    same(f"back from {away.__name__}", outside(now), outside(plain.done()))
    same(f"the box after {away.__name__}", now, asked)
    v.press(KNOB_1)
    v.finish()
    same(f"answered after {away.__name__}", v.done(), without(plain).done())


def test_the_stocks_own_question_comes_first():
    v = unit().ask()
    v.mu.mem_write(SURE, b"\1")
    v.turns()
    assert not v.drawn()
    v.recording = False
    v.listen()
    v.post(1, KNOB_6, 1)
    assert v.passed == [(1, KNOB_6, 1)]
    v.mu.mem_write(SURE, b"\0")
    v.turns()
    assert v.drawn()


def test_another_preset_under_it():
    """A preset loaded by a foot switch or MIDI, another chain and another selection: the box stays, the stock paints under it."""
    v, plain = unit().ask(), L.rig("default")
    for r in (v, plain):
        r.external_preset(1, 5)
        r.grid(dc.LAYOUT, dc.BLOCKS, 14)
        r.done()
        r.external_select(2)
        r.done()
    v.turns()
    assert v.drawn() and frames(v)[0] == frames(v)[1]
    same("under it", outside(frames(v)[0]), outside(plain.done()))
    picture("two_rows", frames(v)[0])
    v.press(KNOB_1)
    v.finish()
    same("the new preset", v.done(), without(plain).done())


def test_the_posts_next_target_changes_under_it():
    """The metronome puts its own target in the post's literal, or takes it back, while the question is up: it stays."""
    v = unit().ask()
    v.recording = False
    mine = be.BUS + 0x101
    v.mu.mem_write(mine - 1, b"\x70\x47")
    was = v.get(pl.POST_LITERAL)
    v.put(pl.POST_LITERAL, mine)
    v.listen()
    v.post(1, KNOB_1, 1)
    v.post(1, 3, 1)
    assert v.passed == [(1, 3, 1)]
    v.post(1, KNOB_1, 2)
    v.turns(12)
    assert v.get(pl.POST_LITERAL) == mine and v.get(PAD) == 0
    v.put(pl.POST_LITERAL, was)
    assert v.status() == IS_DEFAULT


def test_the_answer_goes_to_the_card():
    """The stock's own saving: the setter marks the store, its tick (300 of them) asks for the writing, which writes the
    records; before that the answer is in memory only."""
    v = unit().ask()
    v.mu.mem_write(STORE_STATE, bytes(12))
    v.press(KNOB_1)
    v.finish()
    state = v.read(STORE_STATE, 12)
    assert state[5] and state[10], "not marked for saving"
    asked_for, files = [], []
    v.hook(0x28092FAC, lambda u, *_: (asked_for.append(1), v._back(u)))
    ticks = 0
    while not asked_for and ticks < 1000:
        v.call(SAVE_TICK)
        ticks += 1
    assert ticks <= 300
    for at in WRITE_STEPS:
        v.hook(at, lambda u, *_: v._back(u))
    v.mu.mem_write(WRITE_FILE_GATE, b"\0")
    v.hook(WRITE_FILE, lambda u, *_: (files.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1),
                                                  struct.unpack("<I", u.mem_read(WORD, 4))[0])), v._back(u)))
    v.call(SAVE)
    assert files and set(files) == {(S.RECORDS, 0x89, STORED[KNOB_1])}
    assert not any(v.read(STORE_STATE + 5, 1)), "saved once"


def test_the_stack_has_room():
    v = unit().count()
    _, stack, size = v.made[0]
    v.mu.mem_write(stack, b"\xa5" * size)
    v.turns()
    v.press(KNOB_6)
    v.finish()
    assert v.status() == ON
    used = size - next(i for i, b in enumerate(v.read(stack, size)) if b != 0xA5)
    assert used < size // 2, used


@pytest.mark.parametrize("key", [KNOB_1, KNOB_6])
def test_the_answer_sets_the_model_names(key):
    """Look A: Real. Default: Default, whatever the names were."""
    for was in (0, NAMES):
        v = unit(UNSET | was).ask()
        v.press(key)
        v.finish()
        assert v.word() & NAMES == (NAMES if key == KNOB_6 else 0), was


def named():
    """A unit of its own (the names are written into the image's tables, which the shared rig does not put back), with the
    names' module started as app init starts it. -> (the unit, the names in Table 2 as they are now)"""
    if me.base(L.path_of("look"))[0x28000000][M.HOME - 0x28000000:][:4] != struct.pack("<I", M.MAGIC):
        pytest.skip("BROWSE_IMAGE_HXF has one set of names: no N")
    v = ready.__wrapped__()[0]
    v.sets = []
    v._at(M.SETTINGS_INIT, lambda u, *_: v._back(u))
    assert v.call(M.load()[1]["nm_boot"]) == 0
    import stage_main as sm
    table = v.get(sm.TAB2_BASE_PTR)
    return v, lambda: v.read(table, 44 * 800)


def test_the_live_names_follow_the_answer_and_not_the_interface():
    v, names = named()
    default = names()
    v.ask()
    v.press(KNOB_6)
    v.finish()
    v.tick(3)
    assert v.get(M.HOME + M.HEAD_STATE) == 1 and names() != default
    real = names()
    v.setting(L.SETTING, DEFAULT)                       # changed later, by the knob or an editor
    v.tick(3)
    assert v.word() & NAMES and names() == real


def test_the_live_names_stay_with_default():
    v, names = named()
    default = names()
    v.ask()
    v.press(KNOB_1)
    v.finish()
    v.tick(3)
    assert v.get(M.HOME + M.HEAD_STATE) == 0 and names() == default
