"""Browsing settings: the joystick's wheel on the home screen (m4/browse_wheel.c with the core and the picker), in the emulator
on the stock file and, with BROWSE_IMAGE_HXF (a BROWSE=0 --mix MNLFI build), with Look A (test_browse_core.place; a BROWSE=1
image is also tested with its own module and hooks).

At Default the traces are WHEEL_GOLDEN (test_browse_stock.py), recorded without the module. Everything else runs on the firmware's
own model core (test_browse_picker's rig), and what n held steps and a press load is compared with n steps of a rig without the
module.
(-p no:faulthandler hides the "access violation" lines Windows shows while the emulator maps its memory.)"""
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
import test_browse_core as core  # noqa: E402
import test_browse_picker as tp  # noqa: E402
import test_browse_stock as stock  # noqa: E402
from unicorn import UC_HOOK_CODE, arm_const  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1  # noqa: E402

IMAGES = core.images(2)
WHEEL, JOY, LEFT, RIGHT = 7, 19, 10, 11
CATEGORY, NAME = 0x281B8ACC, 0x281B8AFC                                 # the title's two texts: +0 text, +0x1c colour, +0x2a shown
PICTURE, FADED, WHITE = 0x281B899C, 0x999999, 0xFFFFFF
WHEEL_FADED = browse.MARKS + 6
LABEL_TEXT = 0x2808DF40                                                 # (label, text, room)
AMP, COMP, CABS, AMP_CAB = (2, 0, 0), (3, 0, 2), (14, 1, 2), (11, 0, 0)


def hook(rig, phase):
    """The module of `phase` (None: the plain firmware) in the rig's memory."""
    return core.place(rig, phase, *(tp.module(phase) if phase else ()))


# ---- Default ----
@pytest.mark.parametrize("path", stock.images())
@pytest.mark.parametrize("phase", [2, 3])
@pytest.mark.parametrize("name", stock.WHEEL_SCENARIOS)
def test_as_now_is_the_golden_trace(path, phase, name, monkeypatch):
    class Hooked(be.Rig):
        def _replace(self):
            hook(self, phase)
            super()._replace()
    monkeypatch.setattr(be, "Rig", Hooked)
    assert stock.run_wheel(path, name)[1] == stock.WHEEL_GOLDEN[name]


# ---- what is assigned to a block (switches, controllers) when the favorites are left for the models ----
UNASSIGN = {0x280BD660: "switch", 0x280A94B4: "controller", 0x280A9530: "bypass"}


def watch_unassign(rig):
    """The three clearing calls, noted among the others (name, the block, the way back) and left to run."""
    for at, name in UNASSIGN.items():
        rig._at(at, lambda u, a, s, _, name=name: rig.calls.append(
            ("unassign " + name, (u.reg_read(UC_ARM_REG_R1),), u.reg_read(UC_ARM_REG_LR) & ~1)))


@pytest.mark.parametrize("path", stock.images())
@pytest.mark.parametrize("phase", [2, 3])
def test_as_now_into_the_favorites_and_out_clears_as_stock(path, phase):
    class Hooked(be.Rig):
        def _replace(self):
            hook(self, phase)
            super()._replace()
    class Plain(be.Rig):
        def _replace(self):
            hook(self, None)
            super()._replace()
    traces = []
    for kind in (Hooked, Plain):
        rig = kind(path)
        watch_unassign(rig)
        rig.favorites(stock.FAVS)
        rig.home_wheel(model=(2, 0, 0))
        steps = []
        for turn in (-1, 1, 1):                                         # the last favorite, the first model, the next
            rig.calls.clear()
            rig.knob(WHEEL, turn)
            steps.append((list(rig.calls), rig.block(), rig.state()["favorite"]))
        traces.append(steps)
    assert traces[0] == traces[1]
    cleared = [[c[0] for c in calls if c[0].startswith("unassign")] for calls, _, _ in traces[0]]
    assert cleared == [[], ["unassign switch", "unassign controller", "unassign bypass"], []]
    assert [s[1][1] for s in traces[0]][1:] == [(2, 0, 0), (2, 0, 1)]


# ---- on the firmware's own core ----
class Wheeling(tp.Picking):
    def _replace(self):
        super()._replace()
        self.texts = {}
        self._at(LABEL_TEXT, self._text)
        # the knobs' values and the meters, which the panel asks of the DSP
        for at, answer in ((be.ENDPOINT_PARAM, self._no_endpoint_param), (be.PARAM_READ, self._no_param),
                           (be.METERS_OF, self._no_meters), (be.METER_OF, self._no_meter)):
            self._at(at, lambda u, a, s, _, answer=answer: self._back(u, answer(u) or 0))

    def _text(self, u, at, size, _):
        """A label's text as it is set (the screen's own set-up, which gives each label room for one, doesn't run here)."""
        self.texts[u.reg_read(UC_ARM_REG_R0)] = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1), 0x40)).split(b"\0")[0].decode("latin1")

    def ready(self, block=1, half=0):
        """Home, the block selected, the knob panel run by its own handler."""
        self.home()
        self.external_select(block, half)
        node = self.get(self.get(be.MAIN_NODE))
        self.call(be.INSPECTOR_INIT, be.LAYER_MAIN)
        self.put(node + 8, self.get(be.INSPECTOR_SHOW))
        self.show(0, 0)
        self.show(0, 1)
        self.calls.clear()
        return self

    def turn(self, *steps):
        for s in steps:
            self.knob(WHEEL, s)
        return self

    def tap(self, turned=0):
        """The joystick pressed and let go (turned while it was held)."""
        self.key(JOY, 1)
        if turned:
            self.knob(WHEEL, turned)
        self.key(JOY, 2)
        return self

    def text(self, label):
        return self.texts.get(label) if self.byte(label + 0x2A) else None

    def title(self):
        """(category, name, the name's colour)"""
        return self.text(CATEGORY), self.text(NAME), self.get(NAME + 0x1C)

    def selected(self):
        return self.get(be.SEL_POS), self.byte(be.SEL_ROW)

    def favorite_of(self, block):
        self.quiet(be.FAVORITE_OF, 0, block, tp.SCRATCH + 0x340)
        return self.get(tp.SCRATCH + 0x340)

    def value(self, at, where, size=1):
        self.put(tp.SCRATCH + 0x340, 0)
        self.quiet(at, 0, where, tp.SCRATCH + 0x340)
        return int.from_bytes(self.read(tp.SCRATCH + 0x340, size), "little")

    def made(self):
        """The loads since the last look: the calls but `no favorite`, which the firmware makes whenever it looks."""
        out = [c for c in self.calls if not (c[0] == "helixCore_setBlockFavorite" and c[1][2] == 0xFFFFFFFF)]
        self.calls.clear()
        return [c[0] for c in out]

    def holds(self, block):
        """All the wheel can change, as it stands."""
        path = block // 20
        return (self.desc(block) if block % 10 not in (0, 9) else None, self.favorite_of(block), self.selected(),
                self.value(be.SPLIT_GET, path, 4), self.value(be.INPUT_GET, 20 * path), self.value(be.OUTPUT_GET, 20 * path + 9))


@pytest.fixture(params=IMAGES)
def rig(request):
    return Wheeling(request.param)


def split(rig):
    """A block moved to row B, as the editor does: path 1 gets a split."""
    rig.assign(2, *COMP)
    rig.assign(3, *AMP)
    assert not rig.quiet(0x28138CD0, 0, 3, 13) >> 31
    rig.flush()


ASSIGN, SELECT = "core_assignModelFromEditor", "select_block"
# name: (block, half, its model or None, favorites, the one it comes from, the steps before the press)
STEPS = {
    "a model, up": (1, 0, AMP, (), None, [1] * 4),
    "a model, down": (1, 0, (2, 0, 6), (), None, [-1] * 4),
    "to and fro": (1, 0, (2, 0, 6), (), None, [1, 1, -1, -1, -1, 1, -1]),
    "over a type's end": (1, 0, (2, 0, 43), (), None, [1] * 3),
    "back over a type's end": (1, 0, (2, 1, 1), (), None, [-1] * 3),
    "an empty block": (2, 0, None, (), None, [1] * 3),
    "past the first model": (1, 0, (2, 0, 1), (), None, [-1] * 3),
    "out of None": (1, 0, (2, 0, 1), (), None, [-1] * 3 + [1] * 3),
    "dual cab, first half": (1, 0, CABS, (), None, [1] * 3),
    "dual cab, first half, down": (1, 0, (14, 1, 5), (), None, [-1] * 3),
    "dual cab, out of it": (1, 0, (14, 1, 1), (), None, [-1] * 3),
    "dual cab, second half": (1, 1, CABS, (), None, [1] * 3),
    "dual cab, second half, down": (1, 1, (14, 1, 9), (), None, [-1] * 2),
    "amp and cab, the amp": (1, 0, (11, 0, 3), (), None, [1] * 2),
    "amp and cab, the cab": (1, 1, (11, 0, 3), (), None, [1] * 2),
    "a favorite's block": (1, 0, None, (COMP, (14, 1, 3), (11, 0, 3)), 0, [1] * 2),
    "a favorite's block, down": (1, 0, None, (COMP, (14, 1, 3), (11, 0, 3)), 2, [-1]),
    "from the favorites into the models": (1, 0, None, (COMP, AMP), 0, [1] * 4),
    "from the models into the favorites": (1, 0, (2, 0, 1), (COMP, AMP), None, [-1] * 3),
    "from the first favorite to None": (1, 0, None, (COMP, AMP), 0, [-1]),
    "an empty block, with favorites": (2, 0, None, (COMP, AMP), None, [1] * 2),
    "input": (0, 0, None, (), None, [1] * 2),
    "input, down": (0, 0, None, (), None, [1] * 3 + [-1]),
    "input of path 2": (20, 0, None, (), None, [1] * 2),
    "output": (9, 0, None, (), None, [1] * 2),
    "output, down": (9, 0, None, (), None, [1] * 3 + [-1]),
    "split type": (10, 0, None, (), None, [1] * 2),
    "split type, down": (10, 0, None, (), None, [1] * 3 + [-1]),
}


def set_up(rig, name):
    block, half, model, favorites, of, steps = STEPS[name]
    for f in favorites:
        rig.favorite(*f)
    if name.startswith("split"):
        split(rig)
    if model:
        rig.assign(block, *model)
    if of is not None:                                                  # the block is loaded from it, as the wheel does
        rig.quiet(0x28147DC8, 0, block, be.NO_FAVORITES + tp.FAV_SIZE * of + tp.FAV_RECORD)
        rig.quiet(0x28138C80, 0, block, of)
        rig.flush()
    rig.ready(block, half)
    return block, steps


@functools.lru_cache(None)
def stock_steps(path, name):
    plain = Wheeling(path, plain=True)
    block, steps = set_up(plain, name)
    before = plain.holds(block)
    plain.turn(*steps)
    plain.tick(5)
    made = [c[0] for c in plain.calls]
    assert made and plain.holds(block) != before, "the steps change nothing"
    return plain.holds(block), plain.title()


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("mode", ["click", 500])
@pytest.mark.parametrize("name", STEPS)
def test_held_steps_load_what_as_many_stock_steps_do(path, mode, name):
    rig = Wheeling(path)
    block, steps = set_up(rig, name)
    rig.set(mode, 0)
    before = rig.holds(block)
    for s in steps:
        rig.turn(s)
        rig.tick(3)
    assert rig.made() == [] and rig.holds(block) == before, "held steps changed the block"
    assert rig.waiting() is not None and rig.byte(WHEEL_FADED) == 1
    held, (want, title) = rig.title(), stock_steps(path, name)
    if want[0] != []:                                                   # (None is written out)
        assert (held[0], held[1]) == title[:2]
    assert held[2] == FADED
    rig.tap()
    assert rig.view() == 0, "the press opened the picker"
    assert rig.holds(block) == want and rig.made()
    rig.tick(5)
    assert rig.waiting() is None and rig.byte(WHEEL_FADED) == 0 and rig.title() == title


def test_the_delay_loads_once(rig):
    rig.assign(1, *COMP)
    rig.set(500, 0).ready().turn(1)
    rig.tick(49)
    rig.turn(1)
    rig.tick(49)
    assert rig.made() == [] and rig.desc(1) == [COMP]
    rig.tick()
    assert rig.made() == [ASSIGN, SELECT] and rig.desc(1) == [(3, 0, 4)]
    rig.tick(200)
    assert rig.made() == [] and rig.title()[2] == WHITE


def test_click_waits_for_the_press(rig):
    rig.assign(1, *COMP)
    rig.set("click", 0).ready().turn(1)
    rig.tick(700)
    assert rig.made() == [] and rig.waiting() is not None
    rig.tap()
    assert rig.made() == [ASSIGN, SELECT] and rig.desc(1) == [(3, 0, 3)]
    rig.tap()                                                           # nothing waits: the picker opens, as always
    assert rig.view() == 1 and rig.made() == []


def test_goes_back(rig):
    rig.assign(1, *COMP)
    rig.ready()
    title = rig.title()
    rig.set("click", 3000).turn(1, 1)
    assert rig.title() != title
    rig.tick(301)
    assert rig.made() == [] and rig.waiting() is None and rig.title() == title and rig.desc(1) == [COMP]
    rig.turn(1)                                                         # from the loaded model again
    rig.tap()
    assert rig.desc(1) == [(3, 0, 3)]


@pytest.mark.parametrize("mode", ["click", 500])
def test_back_on_the_loaded_model(rig, mode):
    rig.assign(1, *COMP)
    rig.ready()
    title = rig.title()
    rig.set(mode, 0).turn(1, 1, -1, -1)
    assert rig.waiting() is None and rig.byte(WHEEL_FADED) == 0 and rig.title() == title
    rig.tick(80)
    assert rig.made() == []
    rig.tap()
    assert rig.view() == 1 and rig.made() == []


def test_a_pause_never_empties_a_block(rig):
    rig.assign(1, 2, 0, 0)
    rig.ready()
    title = rig.title()
    rig.set(500, 0).turn(-1)
    assert rig.waiting() == 0 and rig.title()[1:] == ("None", FADED)
    rig.turn(-1)                                                        # nothing is past None
    assert rig.waiting() == 0
    rig.tick(60)
    assert rig.made() == [] and rig.waiting() is None and rig.desc(1) == [(2, 0, 0)] and rig.title() == title
    rig.turn(-1).tap()
    assert rig.made() == ["helixCore_clearBlock"] and rig.desc(1) == [] and rig.view() == 0


def test_a_model_that_does_not_fit_any_more_is_dropped(rig):
    rig.assign(1, *COMP)
    rig.ready()
    title = rig.title()
    rig.set("click", 0).turn(1)
    rig.nothing_fits = True
    rig.tap()
    assert rig.made() == [] and rig.desc(1) == [COMP] and rig.title() == title and rig.waiting() is None


@pytest.mark.parametrize("before,held", [(4, 0), (4, 3), (4, 4), (4, 7), (1, 0), (1, 1), (1, 5), (0, 2), (-2, 1)])
def test_press_round_the_end_of_the_delay(rig, before, held):
    """The joystick pressed up to 4 ticks before or 2 after the end of half a second, and held for 0 to 7. Pressed while the
    model waited, it loads once and opens nothing, whether the release or the delay comes first; pressed later, it opens the
    picker."""
    rig.assign(1, *COMP)
    rig.set(500, 0).ready().turn(1)
    rig.tick(50 - before)
    waited = rig.waiting() is not None
    rig.key(JOY, 1)
    rig.tick(held)
    rig.key(JOY, 2)
    assert rig.made() == [ASSIGN, SELECT] and rig.desc(1) == [(3, 0, 3)]
    assert waited == (before > 0) and rig.view() == (0 if waited else 1)


def test_press_held_until_it_goes_back(rig):
    rig.assign(1, *COMP)
    rig.set("click", 3000).ready().turn(1)
    rig.tick(298)
    rig.key(JOY, 1)
    rig.tick(5)
    rig.key(JOY, 2)
    assert rig.made() == [] and rig.view() == 0 and rig.waiting() is None
    rig.tap()                                                           # the next press is one of its own
    assert rig.view() == 1


def test_turned_while_held_is_no_press(rig):
    rig.assign(1, *COMP)
    rig.set("click", 0).ready().turn(1)
    rig.tap(turned=1)                                                   # (then the wheel moves the chain's cursor)
    assert ASSIGN not in rig.made() and rig.desc(1) == [COMP] and rig.view() == 0


def test_the_wheel_while_held_with_joystick_encoder(rig):
    rig.assign(1, *COMP)
    rig.set("click", 0).ready()
    rig.setting(0x68, 1)
    rig.tap(turned=1)                                                   # the model waits, and that release loads nothing
    assert rig.made() == [] and rig.waiting() is not None and rig.title()[2] == FADED
    rig.tap()
    assert rig.made() == [ASSIGN, SELECT] and rig.desc(1) == [(3, 0, 3)]


def elsewhere(what):
    return {"a model": lambda r: r.assign(1, *AMP), "the same model again": lambda r: r.assign(1, 3, 0, 9),
            "the block emptied": lambda r: (r.quiet(0x281392F4, 0, 1), r.flush()),
            "another block added": lambda r: r.assign(4, *AMP), "the selection": lambda r: r.external_select(2, 0),
            "a preset": lambda r: r.external_preset(0, 7), "Default": lambda r: r.set("now"),
            "the preset list": lambda r: r.key(18, 1)}[what]


@pytest.mark.parametrize("what", ["a model", "the same model again", "the block emptied", "another block added", "the selection",
                                  "a preset", "Default", "the preset list"])
def test_a_change_from_elsewhere_drops_it(rig, what):
    rig.assign(1, *COMP)
    rig.set(500, 0).ready().turn(1)
    elsewhere(what)(rig)
    after = rig.desc(1)
    rig.calls.clear()
    rig.tick(2)
    assert rig.waiting() is None and rig.byte(WHEEL_FADED) == 0
    if rig.view() == 0:
        assert rig.title()[2] != FADED
    rig.tick(80)
    assert rig.made() == [] and rig.desc(1) == after


@pytest.mark.parametrize("of", [None, 1])
def test_a_load_clears_the_assignments_of_a_favorite_only(rig, of):
    """A model waits, reached through the favorites: what is assigned to the block goes only if it holds a favorite now."""
    rig.favorite(*COMP)
    rig.favorite(*AMP_CAB)
    if of is None:
        rig.assign(1, *AMP)
    else:
        rig.quiet(0x28147DC8, 0, 1, be.NO_FAVORITES + tp.FAV_SIZE * of + tp.FAV_RECORD)
        rig.quiet(0x28138C80, 0, 1, of)
        rig.flush()
    watch_unassign(rig)
    rig.set("click", 0).ready().turn(*([-1, 1, 1] if of is None else [1, 1]))
    assert rig.made() == [] and rig.waiting() is not None
    rig.tap()
    assert rig.made() == ([] if of is None else ["unassign " + n for n in UNASSIGN.values()]) + [ASSIGN, SELECT]
    assert rig.desc(1) == [(2, 0, 1)]


def test_bypass_and_knobs_leave_it(rig):
    rig.assign(1, *COMP)
    rig.set("click", 0).ready().turn(1)
    title = rig.title()
    rig.quiet(tp.BYPASS, 0, 1, 1)
    rig.flush()
    rig.tick(5)
    rig.knob(1, 3)
    rig.tick(5)
    assert rig.waiting() is not None and rig.title() == title and rig.desc(1) == [COMP]


def test_the_dimmed_title_is_whole_again_after_the_load(rig):
    """All of the title's texts and pictures after n held steps and the load are those the firmware shows after n of its own."""
    plain = Wheeling(rig.path, plain=True)
    shown = []
    for r in (rig, plain):
        r.assign(1, *CABS)
        r.ready()
        if r is rig:
            r.set("click", 0)
        r.turn(*[-1] * 4)
        if r is rig:
            assert r.title()[2] == FADED
            r.tap()
        r.tick(3)
        shown.append(([bytes(r.read(PICTURE + 0x24 * i, 0x24)) for i in range(3)], r.title(), r.get(CATEGORY + 0x1C)))
    assert shown[0] == shown[1]


def test_the_waiting_title_is_no_nam_title(rig):
    """The waiting title takes the title row's state off (title_row.py: a NAM block's title, read by its picture paint
    and by Look A): the category's picture it shows is the amp's, a NAM block's too, and stays the stock's."""
    import title_row
    rig.assign(1, *AMP)
    rig.ready()
    rig.set("click", 0)
    rig.put(title_row.HOME, 0x1A5 << 16 | 1)
    rig.turn(1)
    assert rig.title()[2] == FADED
    assert rig.get(title_row.HOME) == 0


NAM_IDS, NAM_DIM, RED_DIM = (380, 383, 516, 517, 572, 768), 0x493B99, 0x990000      # NAM's and the amps' colour, at 60 %


def test_a_waiting_nam_model_is_violet(rig):
    """The word in NAM's colour as dim as the others, and the title row told to draw the icon in it (bit 2: no picture of
    the loaded capture; bit 1: the Pedal's outline). A stock amp waiting is red, also on a NAM block."""
    import title_row
    rig.assign(1, 12, 0, 1)
    rig.ready()
    rig.set("click", 0)

    ids = {}

    def assign(u, *_):                                                  # a step's load, which the module notes: the model's id
        desc = u.reg_read(arm_const.UC_ARM_REG_R2)
        n = rig.get(desc + 16)
        if n in ids:
            u.mem_write(desc + 1, struct.pack("<I", ids[n]))
    hook_ = rig.mu.hook_add(UC_HOOK_CODE, assign, begin=0x28092264, end=0x28092264)
    rig.mu.ctl_flush_tb()                                                 # (the load has run: its translation knows no hook)
    red = lambda: (rig.title()[2], rig.get(CATEGORY + 0x1C) & 0xFFFFFF, rig.get(title_row.HOME))
    for pid in NAM_IDS:
        for step in (1, -1):                                            # to the amp with the NAM id; to a stock one
            ids[2] = pid
            for block in (2, 1):                                        # (a step on from the made-up id would find no list)
                rig.external_select(block, 0)
                rig.tick(3)
            assert rig.waiting() is None
            rig.put(title_row.HOME, 0x175 << 16 | 1)                    # a NAM block's title before it
            rig.turn(step)
            if step < 0:
                assert red() == (FADED, RED_DIM, 0), pid
                continue
            assert rig.title()[2] == FADED and rig.get(CATEGORY + 0x1C) & 0xFFFFFF == NAM_DIM, pid
            icon = rig.get(PICTURE) & 0xFFFF
            assert rig.get(title_row.HOME) == icon << 16 | 4 | 2 * (pid == title_row.PEDAL_PID), pid
    rig.mu.hook_del(hook_)


# ---- with the chain ----
@pytest.mark.parametrize("path", stock.images())
def test_the_newest_of_wheel_and_chain_wins(path):
    class Both(Wheeling):
        phase = 3
    rig = Both(path)
    for b in (1, 2, 3):
        rig.assign(b, *COMP)
    rig.set("click", 0)
    rig.setting("browse.chain", 1)
    rig.ready(2)
    rig.press(RIGHT)
    assert rig.byte(browse.MARKS + 7) == 1 and rig.selected()[0] == 2
    rig.turn(1)                                                         # the highlight goes back, the block's model waits
    assert rig.byte(browse.MARKS + 7) == 0 and rig.waiting() is not None
    rig.press(RIGHT)                                                    # and the other way round
    assert rig.waiting() is None and rig.byte(WHEEL_FADED) == 0 and rig.title()[2] == WHITE
    assert rig.byte(browse.MARKS + 7) == 1 and rig.made() == []
    rig.turn(1).tap()                                                   # the press is the wheel's
    assert rig.made() == [ASSIGN, SELECT] and rig.desc(2) == [(3, 0, 3)] and rig.selected()[0] == 2 and rig.view() == 0
    rig.set("now")
    rig.press(RIGHT)
    rig.turn(1)                                                         # Default: the highlight goes back all the same
    assert rig.byte(browse.MARKS + 7) == 0 and rig.desc(2) == [(3, 0, 4)] and rig.selected()[0] == 2


# ---- the page buttons ----
def test_the_two_page_buttons_step_at_once(rig):
    """Their step (0x280925e8, +1: to the next type's first model) starts from the loaded model and loads, whatever waits;
    that then drops."""
    rig.assign(1, *COMP)
    rig.set("click", 0).ready().turn(1, 1, 1)
    assert rig.title()[2] == FADED
    rig.calls.clear()
    rig.call(0x280925E8, 1, count=400_000_000)
    rig.flush()
    rig.tick(3)
    assert rig.made() == tp.LOAD + [SELECT] and rig.desc(1) == [(3, 1, 0)]
    assert rig.waiting() is None and rig.byte(WHEEL_FADED) == 0 and rig.title()[2] == WHITE


# ---- the stack of a load from the tick ----
@pytest.mark.parametrize("what", ["a model", "a dual cab", "a favorite", "an input", "None goes back"])
def test_the_tick_uses_less_stack_than_the_preset_load(rig, what):
    """As the picker's test of this name: the stack below the event post filled with 0xff, and read after the tick."""
    block, half = (0 if what == "an input" else 1), 0
    if what == "a favorite":
        rig.favorite(*COMP)
        rig.favorite(*AMP_CAB)
    rig.assign(1, *{"a dual cab": CABS, "a model": COMP}.get(what, AMP))
    rig.set(500, 0).ready(block, half)
    rig.turn(-1 if what in ("a favorite", "None goes back") else 1)     # (the last favorite is before the first model)
    rig.calls.clear()
    rig.tick(49)
    top = be.me.SP
    rig.mu.mem_write(top - tp.CALL_STACK, b"\xff" * tp.CALL_STACK)
    rig.post(3, 0)
    left = rig.read(top - tp.CALL_STACK, tp.CALL_STACK)
    used = tp.CALL_STACK - next(i for i, b in enumerate(left) if b != 0xFF)
    print(what, used)
    assert rig.made() == {"a favorite": ["core_setBlockAtPosition", "helixCore_setBlockFavorite", SELECT],
                          "an input": ["helixCore_setPathInput"], "None goes back": []}.get(what, [ASSIGN, SELECT])
    assert rig.waiting() is None
    assert 300 < used + tp.PORT_WRITE <= tp.PRESET_LOAD_DEPTH, used


# ---- keys that are not the player's ----
HOME_KEY = 2
METER = os.environ.get("BROWSE_METER_HXF")                              # a build with the meter and Focus View, without Look A
METER_IMAGES = IMAGES + [pytest.param(METER, id="meter", marks=[] if METER and os.path.exists(METER) else
                                      [pytest.mark.skip(reason="set BROWSE_METER_HXF")])]


def focus(rig, on=None):
    """Focus View's switch (written if given); None: this image has none."""
    paint = rig.get(0x2809372C)
    if paint == 0x280D6BE9:
        return None
    at = (paint & ~1) + 1712 + 2
    if on is not None:
        rig.mu.mem_write(at, bytes([on]))
    return rig.byte(at)


def posted(rig):
    """The joystick presses that reach the home screen's key routine, as a list that grows."""
    seen = []
    rig._at(0x280D5214, lambda u, *_: seen.append(1) if bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 8))
            == bytes([1, JOY, 0, 0, 1, 0, 0, 0]) else None)
    return seen


@pytest.mark.parametrize("path", METER_IMAGES)
@pytest.mark.parametrize("phase,mode", [(2, "click"), (2, 500), (3, "click")])
@pytest.mark.parametrize("was_on", [0, 1, None], ids=["0", "1", "set to Off"])
@pytest.mark.parametrize("held", [False, True], ids=["waits before", "waits while held"])
@pytest.mark.parametrize("what", ["a model", "None"])
def test_home_loads_nothing(path, phase, mode, was_on, held, what):
    """Home (Focus View, where the image has it) puts the loaded model back. The meter module posts a joystick press and Home
    of its own as Home is let go: that is no press on a model that waits, also on one reached while Home was held.
    None: Focus View's setting is Off, and Home is as in an image without it."""
    class Wheel(Wheeling):
        pass
    Wheel.phase = phase
    rig, step = Wheel(path), -1 if what == "None" else 1
    rig.assign(1, 2, 0, 0)
    rig.ready()
    meter = focus(rig, was_on) is not None
    if was_on is None:
        if not meter:
            pytest.skip("no Focus View")
        note = (rig.get(0x2809372C) & ~1) + 1712 + 3                    # (its paint's note of the setting)
        rig.mu.mem_write(note, bytes([rig.byte(note) | 4]))
        meter = False
    if was_on and not meter:
        pytest.skip("no Focus View")
    title, joystick = rig.title(), posted(rig)
    rig.set(mode, 0)
    if held:
        rig.key(HOME_KEY, 1)
    rig.turn(step)
    assert rig.waiting() is not None and rig.title()[2] == FADED
    if not held:
        rig.key(HOME_KEY, 1)
    assert not meter or focus(rig) == 1 - was_on
    assert joystick == []
    rig.key(HOME_KEY, 2)
    assert len(joystick) == meter, "the module's own press"
    assert rig.made() == [] and rig.desc(1) == [(2, 0, 0)] and rig.view() == 0
    if meter or not held:
        assert rig.waiting() is None and rig.byte(WHEEL_FADED) == 0 and rig.title() == title
        rig.tick(80)
        assert rig.made() == [] and rig.desc(1) == [(2, 0, 0)]
        rig.turn(step)
    rig.tap()                                                           # the player's own press loads, as ever
    assert rig.desc(1) == ([] if what == "None" else [(2, 0, 1)]) and rig.view() == 0
    assert was_on is not None or focus(rig) == 0


# ---- an input or an output that waits, for Focus View's picture (m4/focus_emmc.s fe_io) ----
TITLE_STATE, HOME_PAINT = 0x28030000, 0x2808A060
BACK = tp.B.BACK_MS[1]                                                 # Goes Back, ms


def previewed(rig):
    """(input 8 / output 16, its number) as the picture module takes it; None: the loaded one."""
    state = rig.get(TITLE_STATE)
    waits = state & 24 and state >> 16 == rig.get(PICTURE) & 0xFFFF and rig.byte(WHEEL_FADED)
    return (state & 24, state >> 8 & 31) if waits else None


def home_paints(rig):
    """The paints of the home view (Focus View's scene) asked for, as a list that grows."""
    seen = []
    rig._at(HOME_PAINT, lambda u, *_: seen.append(1) if u.reg_read(UC_ARM_REG_R0) & 0xFF else None)
    return seen


@pytest.mark.parametrize("block, bit", [(0, 8), (20, 8), (9, 16), (29, 16)])
@pytest.mark.parametrize("ends", ["home", "goes back", "press", "delay", "long message"])
def test_the_picture_follows_what_waits_and_goes_back(rig, block, bit, ends):
    """Each step tells the picture module which one waits and asks for the scene's paint; as it ends, the loaded one again."""
    rig.set(500 if ends == "delay" else "click", BACK if ends == "goes back" else 0).ready(block)
    paints, get = home_paints(rig), be.INPUT_GET if bit == 8 else be.OUTPUT_GET
    was, names = rig.value(get, block), 0x28082E00 if bit == 8 else 0x28083240
    assert previewed(rig) is None
    for _ in range(2):
        paints.clear()
        rig.turn(1)
        kind, n = previewed(rig)
        name = rig.read(names + 0x40 * n, 0x40).split(b"\0")[0].decode("latin1")
        assert kind == bit and n != was and name.startswith(rig.title()[1]) and paints, (n, name)
        assert rig.value(get, block) == was
    paints.clear()
    if ends in ("press", "delay"):
        rig.tap() if ends == "press" else rig.tick(60)
        assert rig.value(get, block) == n
    elif ends == "goes back":
        rig.tick(BACK // 10 + 10)
        assert rig.value(get, block) == was
    else:
        if ends == "long message":
            rig.mu.mem_write(0x281B8913, b"\x01")
        rig.key(HOME_KEY, 1)
        rig.key(HOME_KEY, 2)
        assert rig.value(get, block) == was
    assert rig.waiting() is None and previewed(rig) is None and paints


def test_a_waiting_model_asks_for_no_scene(rig):
    rig.assign(1, *AMP)
    rig.set("click", 0).ready()
    paints = home_paints(rig)
    rig.turn(1)
    assert rig.waiting() is not None and previewed(rig) is None and not paints


@pytest.mark.parametrize("path", METER_IMAGES)
def test_home_while_the_joystick_is_held(path):
    """The joystick pressed on a waiting model, Home tapped before it is let go: nothing loads, nothing opens."""
    rig = Wheeling(path)
    rig.assign(1, *COMP)
    rig.set("click", 0).ready().turn(1)
    rig.key(JOY, 1)
    rig.key(HOME_KEY, 1)
    rig.key(HOME_KEY, 2)
    rig.key(JOY, 2)
    assert rig.made() == [] and rig.desc(1) == [COMP] and rig.waiting() is None and rig.view() == 0
    rig.tap()                                                           # the next press is one of its own
    assert rig.view() == 1 and rig.made() == []


def test_a_pause_never_silences_a_path(rig):
    """None as path 2's input (path 1's input and the outputs have none on the wheel): only a press loads it."""
    rig.ready(20)
    rig.turn(1, 1)
    was = rig.value(be.INPUT_GET, 20)
    title = rig.title()
    rig.calls.clear()
    assert was == 2
    rig.set(500, 0).turn(-1, -1)
    assert rig.waiting() is not None and rig.title()[1:] == ("None", FADED)
    rig.tick(60)
    assert rig.made() == [] and rig.waiting() is None and rig.value(be.INPUT_GET, 20) == was and rig.title() == title
    rig.turn(-1)                                                        # another source loads after the pause
    rig.tick(60)
    assert rig.made() == ["helixCore_setPathInput"] and rig.value(be.INPUT_GET, 20) == 1
    rig.turn(-1).tap()
    assert rig.made() == ["helixCore_setPathInput"] and rig.value(be.INPUT_GET, 20) == 0 and rig.view() == 0


@pytest.mark.parametrize("block", [0, 9, 29])
def test_the_wheel_has_no_none_at_the_other_ends(rig, block):
    rig.ready(block)
    get = be.INPUT_GET if block == 0 else be.OUTPUT_GET
    was = rig.value(get, block)
    rig.set("click", 0).turn(*[-1] * 4)
    assert was == 1 and rig.waiting() is None and rig.made() == [] and rig.value(get, block) == 1


# name: (block, half, its values from one end of the list to the one before it, the way past that end)
SPLITS = (0x101, 0x100, 0x102, 0x233)
ENDS = {
    "path 1's input, below Multi": (0, 0, (1, 2), -1),
    "path 1's input, past USB 7/8": (0, 0, (16, 15), 1),
    "path 2's input, below None": (20, 0, (0, 1), -1),
    "path 2's input, past USB 7/8": (20, 0, (16, 15), 1),
    "row B's input, below Multi": (10, 1, (1, 2), -1),
    "row B's input, past USB 7/8": (10, 1, (16, 15), 1),
    "path 2 row B's input, below None": (30, 1, (0, 1), -1),
    "path 2 row B's input, past USB 7/8": (30, 1, (16, 15), 1),
    "path 1's output, below Multi": (9, 0, (1, 2), -1),
    "path 1's output, past USB 5/6": (9, 0, (12, 11), 1),
    "path 2's output, below Multi": (29, 0, (1, 5), -1),
    "path 2's output, past USB 5/6": (29, 0, (12, 11), 1),
    "row B's output, below Multi": (19, 1, (1, 2), -1),
    "row B's output, past USB 5/6": (19, 1, (12, 11), 1),
    "path 2 row B's output, below Multi": (39, 1, (1, 5), -1),
    "path 2 row B's output, past USB 5/6": (39, 1, (12, 11), 1),
    "split, below Y": (10, 0, SPLITS[:2], -1),
    "split, past Dynamic": (10, 0, SPLITS[:1:-1], 1),
}


def end_of(rig, name, waits, favorites):
    """The rig at an end of the block's list: the last one loaded, or (waits) held one step after the one before it."""
    block, half, (last, before), way = ENDS[name]
    for f in favorites:
        rig.favorite(*f)
    first = 20 * (block // 20)
    if half or block == 10:                                             # (path 2's too: blocks of its own, one to row B)
        rig.assign(first + 2, *COMP)
        rig.assign(first + 3, *AMP)
        assert not rig.quiet(0x28138CD0, 0, first + 3, first + 13) >> 31
    if block == 10 and not half:
        put, at, get, size = 0x28139F94, 0, be.SPLIT_GET, 4
    else:
        put, get = (0x28139AC0, be.INPUT_GET) if block % 10 == 0 else (0x28139C4C, be.OUTPUT_GET)
        at, size = block, 1
        if half:                                                        # a split type on either side, for the step to find
            rig.quiet(0x28139F94, 0, block // 20, 0x100)
    start = before if waits else last
    assert not rig.quiet(put, 0, at, start) >> 31
    rig.flush()
    rig.ready(block, half)
    value = lambda: rig.value(get, at, size)
    assert value() == start
    rig.set("click", 0)
    if waits:
        rig.turn(way)
        assert rig.waiting() & 0xFFFF == last
    return block, last, way, value


@pytest.mark.parametrize("favorites", [(), (COMP, AMP)], ids=["", "favorites"])
@pytest.mark.parametrize("waits", [False, True], ids=["loaded", "waits"])
@pytest.mark.parametrize("name", ENDS)
def test_nothing_is_past_the_end_of_the_list(rig, name, waits, favorites):
    """The firmware's step goes on into the split types, the favorites and the models past an input's last, and below None to
    numbers there are none of; the core refuses what an input can't take. What waited goes on waiting, and a press loads that."""
    block, last, way, value = end_of(rig, name, waits, favorites)
    look = lambda: (rig.waiting(), rig.title(), previewed(rig), rig.holds(block))
    was = look()
    rig.calls.clear()
    for _ in range(3):
        rig.turn(way)
        assert look() == was and rig.made() == []
    if waits:
        rest = rig.value(be.SPLIT_GET, block // 20, 4), rig.selected()
        rig.tap()
        assert value() == last and rig.view() == 0 and rig.waiting() is None
        assert block == 10 or (rig.value(be.SPLIT_GET, block // 20, 4), rig.selected()) == rest


@pytest.mark.parametrize("name", [n for n in ENDS if "split" not in n])
@pytest.mark.parametrize("ends", ["home", "goes back"])
def test_the_picture_is_back_after_a_wait_past_the_end(rig, name, ends):
    block, last, way, value = end_of(rig, name, True, (COMP, AMP))
    if ends == "goes back":
        rig.set("click", BACK)
    was = value()
    rig.turn(way)
    paints = home_paints(rig)
    if ends == "home":
        rig.key(HOME_KEY, 1)
        rig.key(HOME_KEY, 2)
    else:
        rig.tick(BACK // 10 + 10)
    assert value() == was and rig.waiting() is None and previewed(rig) is None and rig.title()[2] == WHITE and paints


@pytest.mark.parametrize("block, get", [(10, be.INPUT_GET), (19, be.OUTPUT_GET)])
def test_nothing_is_below_none_of_row_b(rig, block, get):
    """Row B before it has an input or an output of its own: its number is 0, and the step asks for the one below."""
    split(rig)
    rig.ready(block, 1)
    was = rig.title(), rig.holds(block)
    assert rig.value(get, block) == 0
    rig.set("click", 0)
    rig.turn(-1, -1, -1)
    assert rig.waiting() is None and rig.made() == [] and (rig.title(), rig.holds(block)) == was


@pytest.mark.parametrize("turn", [1, -1])
def test_the_merge_takes_no_turn(rig, turn):
    split(rig)
    rig.ready(19, 0)
    was = rig.title(), rig.holds(19)
    rig.set("click", 0).turn(*[turn] * 3)
    assert rig.waiting() is None and (rig.title(), rig.holds(19)) == was and rig.made() == []


@pytest.mark.parametrize("mode", ["click", 500])
def test_a_favorite_changed_while_it_waits_is_dropped(rig, mode):
    """The editor moves another favorite to the waiting one's place, their count the same: it is not what was looked at."""
    for f in (COMP, AMP_CAB, (14, 1, 3)):
        rig.favorite(*f)
    rig.assign(1, *AMP)
    rig.ready()
    title = rig.title()
    rig.set(mode, 0).turn(-1, -1)
    assert rig.waiting() is not None and rig.title()[2] == FADED
    rig.tick(3)
    assert rig.waiting() is not None
    at = be.NO_FAVORITES + tp.FAV_SIZE
    was = rig.read(at, tp.FAV_SIZE)
    rig.mu.mem_write(at, rig.read(at + tp.FAV_SIZE, tp.FAV_SIZE))
    rig.mu.mem_write(at + tp.FAV_SIZE, was)
    if mode == "click":
        rig.tap()                                                       # (before a tick has seen it)
    else:
        rig.tick()
    assert rig.made() == [] and rig.waiting() is None and rig.byte(WHEEL_FADED) == 0 and rig.title() == title
    rig.tick(80)
    assert rig.made() == [] and rig.desc(1) == [AMP] and rig.view() == 0
    rig.turn(-1, -1).tap()                                              # the new one at that place
    assert rig.desc(1) == [(14, 1, 3)] * 2 and rig.favorite_of(1) == 1


TITLE, TITLE_REST, FAVORITE_MARK = 0x280ABE2C, 0x280ABE30, 0x28138C80   # the title's routine, past its push (9 registers)


@pytest.mark.parametrize("path", stock.images())
@pytest.mark.parametrize("phase", [2, 3])
@pytest.mark.parametrize("name", ["a block", "a favorite's block", "input"])
def test_as_now_the_title_takes_no_stack_of_ours(path, phase, name, monkeypatch):
    """While nothing waits the title's hook goes straight to the firmware's routine, with every register and the stack as they
    came: what runs under the title (the favorite's mark is the deepest of its calls) is as deep as without the module."""
    def depths(part):
        marks, titles = [], []

        class Watched(be.Rig):
            def _replace(self):
                hook(self, part)
                super()._replace()
                regs = [getattr(arm_const, f"UC_ARM_REG_R{k}") for k in range(12)] + [UC_ARM_REG_LR]
                now = lambda u: (u.reg_read(arm_const.UC_ARM_REG_SP), [u.reg_read(r) for r in regs])
                self._at(FAVORITE_MARK, lambda u, a, s, _: marks.append(be.me.SP - u.reg_read(arm_const.UC_ARM_REG_SP)))
                self._at(TITLE, lambda u, a, s, _: titles.append([now(u)]))
                self._at(TITLE_REST, lambda u, a, s, _: titles[-1].append(now(u)))
        monkeypatch.setattr(be, "Rig", Watched)
        stock.run_wheel(path, name)
        return marks, titles
    Rig = be.Rig
    want = depths(None)[0]
    monkeypatch.setattr(be, "Rig", Rig)
    got, titles = depths(phase)
    assert got == want and (want or name == "input")
    assert titles and all(rest == (sp - 36, regs) for (sp, regs), rest in titles)
