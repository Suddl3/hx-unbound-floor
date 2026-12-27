"""Browsing settings: the signal chain (m4/browse_chain.c with the core) on the home screen, in the emulator on the stock
file and, with BROWSE_IMAGE_HXF (a BROWSE=0 --mix MNLFI build), with Look A and the NAM engine lock: the module and its
hooks written into the image's memory as a build writes them, the firmware's own views, listeners and ticks (browse_emu).

With Chain at Default the walks are the stock's (test_browse_stock's, recorded without the feature); with Click the
highlight takes the same walks.
(-p no:faulthandler hides the "access violation" lines Windows shows while the emulator maps its memory.)"""
import json
import os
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
import test_browse_presets as presets  # noqa: E402
import test_browse_stock as stock  # noqa: E402
import unicorn.arm_const as ar  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_LR  # noqa: E402

UP, DOWN, LEFT, RIGHT, JOY, HOME_KEY, WHEEL = 8, 9, 10, 11, 19, 2, stock.KNOB_WHEEL
RENDER = 0x2808A060                                                 # (what asks for a redraw)
SPLIT_MERGE, OWN_BOTH = "a split and merge", "row B with its own input and output"
SET_INPUT, SELECT = 0x28139AC0, 0x281043EC
BYPASS_SPLIT, MOVE_BLOCK, MOVE_ROW = 0x2813A134, 0x280D23B0, 0x280D3428
MODE = 0x28185254 + 0x60                                            # the block inspector's mode (1, 2: move mode)
REFRESH = be.GRID + 0x20
NO_CORE = (0x100000000 - 0x2C)
HOME_PAINT, STOCK_PAINT, METER_CFG = 0x2809372C, 0x280D6BE9, 1712   # (the home view's paint; the meter's settings from it)
CHAIN_ON, CHAIN_ITEM, CHAIN_WAS, CHAIN_RGB = (browse.MARKS + k for k in (7, 12, 16, 20))


class Chain(presets.Browsing):
    """The rig with the module and the hooks of the presets and the chain."""

    def __init__(self, image):
        self.asked, self.redraws, self.shown_views = [], [], []
        super().__init__(image)
        self.asked.clear()
        self.redraws.clear()

    def _replace(self):
        super()._replace()
        self._at(RENDER, self._redraw)

    def _redraw(self, u, at, size, _):
        """The module's own (highlight on, its stop, the stop before) as it asks for a redraw."""
        if browse.BASE <= u.reg_read(UC_ARM_REG_LR) < browse.END:
            self.redraws.append((self.byte(CHAIN_ON), self.get(CHAIN_ITEM), self.get(CHAIN_WAS)))

    def _called(self, u, at, size, _):
        if at == SET_INPUT:                         # runs: it is asked whether path 2 is locked
            self.asked.append(tuple(u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)))
            return
        super()._called(u, at, size, _)

    def set(self, chain=None, back=None):
        if chain is not None:
            self.setting("browse.chain", {"now": 0, "click": 1}[chain] if isinstance(chain, str)
                         else B.DELAYS_MS.index(chain, 2))
        return super().set(None, back)

    def on(self, layout=SPLIT_MERGE, start=1, spillover=False):
        self.call(self.syms["br_drop"], 2, 0)                       # (what an earlier walk left waiting)
        self.chain(stock.CHAIN_LAYOUTS[layout], start, spillover)
        self.calls.clear()
        self.redraws.clear()
        self.shown_views.clear()
        return self

    def waiting(self):
        self.put(be.TEXT + 0x80, 0)
        return self.get(be.TEXT + 0x80) if self.call(self.syms["br_waiting"], 2, be.TEXT + 0x80) else None

    def highlight(self):
        """The faded stop, or None."""
        return self.get(CHAIN_ITEM) if self.byte(CHAIN_ON) else None

    def selected(self):
        position, half = self.state()["selected"]
        return position | half << 8

    def selects(self):
        out = [c[1] for c in self.calls if c[0] == "select_block"]
        self.calls.clear()
        return out

    def click(self):
        """The joystick pressed and let go."""
        self.press(JOY)

    def no_views(self):
        """The picker can't be shown here (the core holds no blocks): what is asked for is recorded."""
        self._at(be.REQUEST_VIEW, lambda u, a, s, _: (self.shown_views.append(u.reg_read(UC_ARM_REG_R0)), self._back(u)))
        self._at(be.REQUEST_LAYER, lambda u, a, s, _: self._back(u))

    def put_block(self, position, model=None):
        """Another task's write of a slot: a model, or empty."""
        path, n = divmod(position, 20)
        k = 16 * path + (n - 1 if n < 10 else n - 3)
        self.mu.mem_write(be.GRID + be.G_CATEGORY + k, bytes([12 if model else 0]))
        self.put(be.GRID + be.G_MODEL + 4 * position, model or be.NO_MODEL)


    def focus(self, on=None):
        """Focus View's switch, the meter module's third settings byte: written if given. -> as it is; None: this image
        has no meter module."""
        paint = self.get(HOME_PAINT)
        if paint == STOCK_PAINT:
            return None
        if on is not None:
            self.mu.mem_write((paint & ~1) + METER_CFG + 2, bytes([on]))
        return self.byte((paint & ~1) + METER_CFG + 2)


IMAGES = stock.images()
METER = os.environ.get("BROWSE_METER_HXF")                          # a build with the meter and Focus View, without Look A
BUILT = [pytest.param(p.values[0], id=p.id, marks=p.marks) for p in IMAGES if p.id == "built"]


def canonical(item):
    return item if (item & 0xFF) % 20 in (10, 19) else item & 0xFF


def walked(text):
    """The stops of a recorded walk."""
    out = []
    for p in text.split():
        position, _, half = p.partition("/")
        out.append(canonical(int(position) | int(half or 0) << 8))
    return out


@pytest.fixture(params=IMAGES)
def rig(request):
    return Chain(request.param)


# ---- Default ----

@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("name", stock.CHAINS)
def test_as_now_equals_stock(path, name, monkeypatch):
    monkeypatch.setattr(be, "Rig", Chain)                           # (the walks' own rig)
    assert stock.run_chain(path, name) == stock.CHAIN_GOLDEN[name]


def test_as_now_marks_nothing(rig):
    rig.on()
    for k in (RIGHT, DOWN, LEFT, UP):
        rig.press(k)
    rig.tick(300)
    assert rig.waiting() is None and not rig.redraws and not rig.asked
    rig.no_views()
    rig.click()
    assert rig.shown_views == [1]


# ---- the highlight moves as the selection does ----

@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("name", [c for c in stock.CHAINS if c != "wheel"])
def test_highlight_walks_as_the_selection(path, name):
    rig = Chain(path).set("click", 0)
    layout, spill = (SPLIT_MERGE, True) if name == "spillover" else (name, False)
    for what, (text, _) in stock.CHAIN_GOLDEN[name].items():
        key = {"right": RIGHT, "left": LEFT, "down": DOWN, "up": UP}[what.split()[0]]
        start, half = stock.start_of(what)
        rig.on(layout, start, spill)
        if half:
            rig.external_select(start, half)
            rig.calls.clear()
        start = rig.selected()                                      # (a stop the layout doesn't have: left at once)
        seen = []
        for _ in walked(text):
            rig.press(key)
            seen.append(rig.highlight() if rig.highlight() is not None else canonical(rig.selected()))
            assert (rig.highlight() is None) == (rig.waiting() is None) == (seen[-1] == canonical(start)), (what, seen)
        assert seen == walked(text), what
        assert rig.selects() == [] and rig.selected() == start


def test_both_halves_are_stops(rig):
    """Path 1's row B with its own input and output: the input (10, half 1) and the split (10, half 0) are two stops."""
    rig.set("click", 0).on(OWN_BOTH, 0)
    rig.press(DOWN)
    assert rig.highlight() == 10 | 256
    rig.click()
    assert rig.selects() == [(10, 1)] and rig.selected() == 10 | 256
    rig.press(RIGHT)
    assert rig.highlight() == 10                                    # the other half waits: not the selected stop
    rig.click()
    assert rig.selects() == [(10, 0)] and rig.selected() == 10 and rig.highlight() is None


def test_wheel(rig):
    rig.set("click", 0)
    for (setting, held), moves in {(0, True): 1, (0, False): 0, (1, False): 1, (1, True): 0}.items():
        rig.setting(0x68, setting)
        rig.on()
        if held:
            rig.key(JOY, 1)
        seen = []
        for delta in (1, 1, 1, -1, 5):
            rig.knob(WHEEL, delta)
            seen.append(rig.highlight() or 1)
        want = stock.CHAIN_GOLDEN["wheel"][f"104 = {setting}, {'held' if held else 'not held'}"][0]
        assert seen == want and (len(set(want)) > 1) == bool(moves)
        if held:
            rig.key(JOY, 2)                                         # turned while held: letting go is no press
        assert rig.selects() == [] and rig.selected() == 1 and rig.view() == 0


def test_dual_block_is_one_stop(rig):
    """Cab B of a dual block selected: the block is one stop, and back on it nothing waits and B stays selected."""
    rig.set("click", 0).on()
    rig.external_select(3, 1)
    rig.press(RIGHT)
    assert rig.highlight() == 4
    rig.press(LEFT)
    assert rig.waiting() is None and rig.highlight() is None and rig.selected() == 3 | 256 and not rig.selects()


# the dual blocks of the layout "dual blocks": a dual cab (3: an amp with cab), what is right and left of it, up and down
DUALS = {1: (10, 0, 21, 11), 3: (4, 2, 23, 13)}


@pytest.mark.parametrize("chain", ["click", 2000])
@pytest.mark.parametrize("half", [0, 1])
@pytest.mark.parametrize("position", DUALS)
def test_from_a_dual_block(rig, position, half, chain):
    """Either half selected: the highlight leaves the block, comes back on it (nothing waits, the half stays), and a
    press or the delay selects where it is."""
    rig.set(chain, 0)
    for key, back, item in zip((RIGHT, LEFT, UP, DOWN), (LEFT, RIGHT, DOWN, UP), DUALS[position]):
        rig.on("dual blocks", position)
        rig.external_select(position, half)
        rig.calls.clear()
        rig.press(key)
        assert rig.highlight() == item == rig.waiting()
        rig.press(back)
        assert rig.highlight() is None and rig.waiting() is None and rig.selected() == position | half << 8
        rig.press(key)
        assert rig.selects() == []
        rig.click() if chain == "click" else rig.tick(200)
        assert rig.selects() == [(item, 0)] and rig.selected() == item and rig.highlight() is None


@pytest.mark.parametrize("chain", ["click", 2000])
@pytest.mark.parametrize("position", DUALS)
def test_onto_a_dual_block(rig, position, chain):
    """From each side it is one stop, and its first half is selected, as by the firmware's own moves."""
    rig.set(chain, 0)
    for key, start in zip((LEFT, RIGHT, DOWN, UP), DUALS[position]):
        rig.on("dual blocks", start)
        rig.press(key)
        assert rig.highlight() == position and rig.byte(CHAIN_RGB + 3) == 1
        rig.click() if chain == "click" else rig.tick(200)
        assert rig.selects() == [(position, 0)] and rig.selected() == position


def test_press_on_a_dual_block_opens_the_picker(rig):
    """With nothing waiting, on either half."""
    for half in (0, 1):
        rig.set("click", 0).on("dual blocks", 1)
        rig.external_select(1, half)
        rig.press(JOY)
        assert rig.view() == 1 and rig.selected() == 1 | half << 8
        rig.home()


@pytest.mark.parametrize("half", [0, 1])
@pytest.mark.parametrize("position", DUALS)
def test_one_halfs_model_from_elsewhere_stays(rig, position, half):
    """Another model in one half, of the selected block or of the one highlighted: the highlight stays."""
    model = (14, 0, 2) if half or position == 1 else (12, 0, 2)
    for start, key in ((position, RIGHT), (DUALS[position][0], LEFT)):
        for side in (0, 1):                                         # (the half that is selected)
            rig.set(2000, 0).on("dual blocks", start)
            if start == position:
                rig.external_select(start, side)
            selected = rig.selected()
            rig.press(key)
            item = rig.highlight()
            was = rig.blocks[position]
            rig.external_model(position, model, half)
            assert rig.blocks[position] != was and rig.blocks[position][0] == 1
            rig.calls.clear()
            assert item is not None and stays(rig, item) and rig.selected() == selected
            rig.tick(200)
            assert rig.selects() == [(item, 0)]


def test_a_dual_block_made_a_plain_one_stays(rig):
    rig.set("click", 0).on("dual blocks", 1)
    rig.press(RIGHT)
    item = rig.highlight()
    rig.external_model(1, (2, 0, 0))
    assert rig.block(1)[0] == 0 and stays(rig, item)
    rig.external_model(1, None)                                     # emptied: another layout
    assert dropped(rig, 10)


def test_a_stop_that_is_gone_is_left_at_once(rig):
    """The firmware's own select of another stop, when the selected one is gone, is never held."""
    rig.set("click", 0).on("row A only", 10)                        # (a split, where there is none)
    assert rig.selected() == 1 and rig.waiting() is None


def test_assign_pages(rig):
    """Bypass Assign and Controller Assign (the inspector's mode 3) are the home screen too."""
    rig.set("click", 0).on()
    rig.mu.mem_write(MODE, b"\x03")
    rig.press(RIGHT)
    item = rig.highlight()
    rig.tick(50)
    assert item is not None and rig.highlight() == item
    rig.click()
    assert rig.selects() == [(item, 0)] and rig.byte(MODE) == 3     # the press is used up: the page stays


# ---- delay, click, Goes Back ----

def test_delay_selects_once_after_the_last_move(rig):
    rig.set(2000).on()
    rig.press(RIGHT)
    first = rig.highlight()
    rig.tick(199)
    rig.press(RIGHT)
    second = rig.highlight()
    assert first != second and rig.redraws[-1] == (1, second, first)
    rig.tick(199)
    assert rig.selects() == [] and rig.selected() == 1 and rig.highlight() == second
    rig.mu.mem_write(REFRESH, b"\0")
    rig.tick()
    assert rig.selects() == [(second, 0)] and rig.selected() == second
    assert rig.highlight() is None and rig.waiting() is None
    assert rig.redraws[-1] == (0, second, second)
    assert 13 <= rig.byte(REFRESH) <= 15                            # the model list is read for it, as after a stock move
    rig.tick(400)
    assert rig.selects() == []


def test_press_early_selects_and_is_used_up(rig):
    rig.no_views()
    rig.set(2000).on()
    rig.press(RIGHT)
    item = rig.highlight()
    rig.click()
    assert rig.selects() == [(item, 0)] and rig.selected() == item and rig.shown_views == []
    rig.tick(300)
    assert rig.selects() == []
    rig.click()
    assert rig.shown_views == [1] and rig.selects() == []           # the second press opens the picker


@pytest.mark.parametrize("down", range(46, 53))
def test_press_round_the_end_of_the_delay(rig, down):
    """Half a second: the joystick pressed and let go a few ticks before, at and after its end. Pressed while the stop
    waited, the press only selects it, whether the release or the delay comes first; pressed after that, it opens the
    picker."""
    rig.no_views()
    rig.set(500, 0)
    for held in range(8):
        rig.on()
        rig.press(RIGHT)
        item = rig.highlight()
        rig.tick(down)
        waited = rig.highlight() is not None
        assert waited == (down < 50)
        rig.key(JOY, 1)
        rig.tick(held)
        rig.key(JOY, 3)
        rig.key(JOY, 2)
        assert rig.selects() == [(item, 0)] and rig.selected() == item, held
        assert rig.shown_views == ([] if waited else [1]), held
        rig.tick(60)
        rig.shown_views.clear()
        rig.click()                                                 # the next press is one of its own
        assert rig.shown_views == [1] and rig.selects() == [], held


def test_press_held_until_the_highlight_goes_back(rig):
    """Likewise where Goes Back ends the wait: the press was for a stop that waited, and opens nothing."""
    rig.no_views()
    rig.set("click", 3000).on()
    rig.press(RIGHT)
    rig.tick(298)
    rig.key(JOY, 1)
    rig.tick(4)
    assert rig.highlight() is None
    rig.key(JOY, 2)
    assert rig.selects() == [] and rig.shown_views == []
    rig.click()
    assert rig.shown_views == [1]


def test_press_held_over_another_view(rig):
    """A release that never came to the home screen: the next press is one of its own."""
    rig.no_views()
    rig.set(500, 0).on()
    rig.press(RIGHT)
    rig.key(JOY, 1)
    rig.tick(60)
    rig.click()
    assert rig.shown_views == [1]


def test_click_waits_and_goes_back(rig):
    rig.set("click", 3000).on()
    rig.press(RIGHT)
    rig.tick(299)
    assert rig.highlight() is not None
    rig.press(RIGHT)                                                # each move starts the time anew
    item = rig.highlight()
    rig.tick(299)
    assert rig.highlight() == item
    rig.tick()
    assert rig.highlight() is None and rig.waiting() is None and rig.selects() == [] and rig.selected() == 1
    assert rig.redraws[-1] == (0, item, item)


def test_goes_back_never(rig):
    rig.set("click", 0).on()
    rig.press(RIGHT)
    rig.tick(2000)
    assert rig.highlight() is not None and rig.selects() == []


def test_back_on_the_selected_block(rig):
    rig.no_views()
    rig.set(1000).on("row A only")
    rig.press(RIGHT)
    rig.press(LEFT)
    assert rig.waiting() is None and rig.redraws[-1] == (0, 2, 2)
    rig.tick(300)
    rig.click()
    assert rig.selects() == [] and rig.shown_views == [1]


@pytest.mark.parametrize("start", [19, 10])
def test_press_with_the_merge_or_split_selected(rig, start):
    """With the merge selected the firmware's press does nothing: a waiting stop is selected all the same."""
    rig.no_views()
    rig.set("click", 0).on(SPLIT_MERGE, start)
    rig.press(LEFT)
    item = rig.highlight()
    rig.click()
    assert rig.selects() == [(item, 0)] and rig.shown_views == []


def test_row_b_under_spillover(rig):
    rig.set("click", 0).on(SPLIT_MERGE, 1, True)
    rig.press(DOWN)
    assert rig.highlight() == 11
    rig.click()
    assert rig.selected() == 11


# ---- what drops the highlight, and what doesn't ----

def waits(rig, layout=SPLIT_MERGE, chain=2000):
    rig.set(chain, 0).on(layout)
    rig.press(RIGHT)
    assert rig.highlight() is not None
    return rig.highlight()


def dropped(rig, ticks=1):
    rig.tick(ticks)
    gone = rig.highlight() is None and rig.waiting() is None
    rig.calls.clear()
    rig.tick(300)
    return gone and rig.selects() == []


@pytest.mark.parametrize("preset", [0, 7])
def test_preset_loaded_from_elsewhere(rig, preset):
    """(0: the same preset again)"""
    was = rig.loaded()
    waits(rig)
    rig.external_preset(was[0], was[1] if not preset else preset)
    assert dropped(rig)


def test_selected_from_elsewhere(rig):
    item = waits(rig)
    rig.external_select(4)
    assert dropped(rig) and rig.selected() == 4
    waits(rig)
    rig.external_select(item)                                       # the very stop that waited
    assert dropped(rig) and rig.selected() == item


def test_view_left(rig):
    waits(rig)
    rig.show(4, 5)
    assert dropped(rig)
    rig.home()
    assert rig.highlight() is None and rig.selected() == 1


AWAY = {"Save": lambda r: r.press(0), "tuner": lambda r: r.tuner()}


@pytest.mark.parametrize("chain", [500, "click"])
@pytest.mark.parametrize("ticks", [0, 1, 100])
@pytest.mark.parametrize("where", AWAY)
def test_save_and_tuner(rig, where, ticks, chain):
    """Left for the Save screen (its key) or the tuner while a stop waits, for no time at all or longer: nothing is
    selected there or back at home, and the next move starts from the selected block."""
    item = waits(rig, chain=chain)
    AWAY[where](rig)
    assert rig.view() == {"Save": 5, "tuner": 6}[where] and rig.byte(be.HOME) == 0
    rig.tick(ticks)
    assert (rig.waiting() is None) == bool(ticks) and rig.selects() == []
    rig.home()
    if ticks:
        assert rig.highlight() is None
        rig.press(RIGHT)
    assert rig.highlight() == item == rig.waiting() and rig.selected() == 1 and rig.selects() == []


def test_other_half_of_a_dual_block_from_elsewhere(rig):
    waits(rig)
    rig.external_select(1, 1)
    assert dropped(rig) and rig.selected() == 1 | 256


LAYOUT_CHANGES = {
    "a block added": lambda r: r.put_block(6, 5),
    "a block removed": lambda r: r.put_block(3),
    "a block moved": lambda r: (r.put_block(3), r.put_block(4, 1)),
    "two blocks change places": lambda r: (r.put_block(1, 8), r.put_block(3, 7)),
    "the split moved": lambda r: r.mu.mem_write(be.GRID + be.G_SPLIT, b"\x02"),
    "row B gets an input of its own": lambda r: r.mu.mem_write(be.GRID + be.G_OWN_IN, b"\x01"),
}


@pytest.mark.parametrize("what", LAYOUT_CHANGES)
def test_layout_changed_from_elsewhere(rig, what):
    rig.set(2000, 0).on()
    rig.put_block(1, 7)
    rig.put_block(3, 8)
    rig.press(RIGHT)
    assert rig.highlight() is not None
    LAYOUT_CHANGES[what](rig)
    assert dropped(rig, 10) and rig.selected() == 1


def test_no_select_while_the_layout_changes(rig):
    """The delay ends, or the press comes, before the change has stood long enough to drop the wait."""
    waits(rig)
    rig.tick(198)
    rig.put_block(3)
    rig.tick(2)
    assert rig.highlight() is None and rig.selects() == [] and rig.selected() == 1
    waits(rig)
    rig.put_block(6, 5)
    rig.tick()
    rig.click()
    assert rig.highlight() is None and rig.selects() == [] and rig.selected() == 1


def stays(rig, item, ticks=20):
    rig.tick(ticks)
    return rig.highlight() == item == rig.waiting() and rig.selects() == []


def test_other_model_from_elsewhere_stays(rig):
    item = waits(rig)
    for model in (5, 6):
        rig.put_block(1, model)
        assert stays(rig, item)
        rig.put_block(3, model)
        assert stays(rig, item)


def test_bypass_and_a_rebuilt_grid_stay(rig):
    item = waits(rig)
    rig.mu.mem_write(be.GRID + be.G_BYPASS, b"\1\0\1")
    assert stays(rig, item)
    grid = rig.read(be.GRID + 0x21, 0x118 - 0x21)                   # the grid caught while another task rebuilds it
    rig.put_block(1), rig.put_block(3)
    rig.mu.mem_write(be.GRID + be.G_SPLIT, b"\0\0\x08\x08\0\0\0\0\0\0")
    rig.tick(2)
    rig.mu.mem_write(be.GRID + 0x21, grid)
    assert stays(rig, item)


def test_move_mode_starts(rig):
    waits(rig)
    rig.mu.mem_write(MODE, b"\x01")
    assert dropped(rig)


def test_setting_changed_while_waiting(rig):
    item = waits(rig, chain=5000)
    rig.set(1000)                                                   # a shorter time starts anew
    rig.tick(99)
    assert rig.highlight() == item
    rig.tick(2)
    assert rig.selected() == item
    waits(rig)
    rig.set("now")
    assert dropped(rig) and rig.selected() == 1
    rig.press(RIGHT)
    assert len(rig.selects()) == 1


# ---- what stays on the selected block ----

def test_bypass_acts_on_the_selected_stop(rig):
    """The split of path 1 selected, path 2 highlighted: BYPASS is path 1's split's."""
    seen = []
    rig._at(BYPASS_SPLIT, lambda u, a, s, _: (seen.append(u.reg_read(UC_ARM_REG_R1)), rig._back(u)))
    rig.set("click", 0).on("both paths split", 10)
    while (rig.highlight() or 0) < 20:
        rig.press(DOWN)
    rig.press(4)
    assert seen == [0] and rig.selected() == 10 and rig.highlight() >= 20


def test_move_mode_is_the_firmwares(rig):
    """The joystick moves the lifted block at once: the selected one's path, nothing waits."""
    seen = []
    for at in (MOVE_BLOCK, MOVE_ROW):
        rig._at(at, lambda u, a, s, _: (seen.append((a, u.reg_read(UC_ARM_REG_R1))), rig._back(u)))
    # (the core holds no blocks here: the two checks for an empty slot say it is one)
    for at in (0x28148528, 0x28148548):
        rig._at(at, lambda u, a, s, _: rig._back(u))
    rig._at(0x280D1AE4, lambda u, a, s, _: rig._back(u, 1))
    rig.set("click", 0).on(SPLIT_MERGE, 21)
    rig.mu.mem_write(MODE, b"\x01")
    for k in (RIGHT, LEFT, DOWN, UP):
        rig.key(k)
    assert seen == [(MOVE_BLOCK, 1), (MOVE_BLOCK, 1), (MOVE_ROW, 1), (MOVE_ROW, 0xFFFFFFFF)]
    assert rig.waiting() is None and rig.selects() == []


# ---- Focus View ----

FOCUS = BUILT + [pytest.param(METER, id="meter", marks=[] if METER and os.path.exists(METER) else
                              [pytest.mark.skip(reason="set BROWSE_METER_HXF")])]


@pytest.mark.parametrize("path", FOCUS)
@pytest.mark.parametrize("chain", ["click", 2000])
def test_focus_view_is_as_now(path, chain):
    rig = Chain(path).set(chain, 0)
    for name in ("right", "down from 1", "up from 10"):
        key = {"right": RIGHT, "down": DOWN, "up": UP}[name.split()[0]]
        rig.focus(0)
        rig.on(SPLIT_MERGE, stock.start_of(name)[0])
        rig.focus(1)
        seen = []
        for _ in range(5):
            rig.press(key)
            seen.append(canonical(rig.selected()))
            assert rig.waiting() is None and rig.highlight() is None
        assert seen == walked(stock.CHAIN_GOLDEN[SPLIT_MERGE][name][0])[:5] and rig.redraws == []
        assert len(rig.selects()) == 5
        rig.tick(300)
        assert rig.selects() == []
    rig.focus(0)
    was = rig.selected()
    rig.press(RIGHT)
    assert rig.highlight() is not None and rig.selected() == was and rig.selects() == []


@pytest.mark.parametrize("path", FOCUS)
def test_focus_view_wheel(path):
    rig = Chain(path).set("click", 0)
    rig.setting(0x68, 1)
    rig.on()
    rig.focus(1)
    rig.knob(WHEEL, 1)
    assert len(rig.selects()) == 1 and rig.selected() != 1 and rig.waiting() is None


@pytest.mark.parametrize("path", FOCUS)
def test_focus_view_comes_up_while_a_stop_waits(path):
    """The Home key as on the unit: the wait is dropped, by the tick, by a press or by a move, whichever is first."""
    rig = Chain(path)
    rig.no_views()
    for what in ("tick", "press", "move"):
        rig.focus(0)
        item = waits(rig)
        rig.key(HOME_KEY, 1)
        assert rig.focus() == 1
        if what == "tick":
            rig.tick()
            assert rig.waiting() is None and rig.highlight() is None and rig.selected() == 1, what
        elif what == "press":
            rig.click()
            assert rig.shown_views == [1] and rig.selected() == 1, what     # (the press opens the picker)
        else:
            rig.press(RIGHT)
            assert rig.selects() == [(item, 0)], what               # from the selected block, not from the highlight
        assert rig.waiting() is None and rig.highlight() is None, what
        rig.calls.clear()
        rig.tick(300)
        assert rig.selects() == [], what


@pytest.mark.parametrize("path", FOCUS)
def test_the_home_keys_own_press_selects_nothing(path):
    """The meter module posts a joystick press and Home as the Home key is let go, so that the screen is drawn anew: a
    stop that waits by then stays where it is, and the firmware gets that press."""
    rig = Chain(path)
    rig.no_views()
    rig.set("click", 0).on()
    rig.focus(1)
    rig.key(HOME_KEY, 1)
    assert rig.focus() == 0
    rig.press(RIGHT)
    item = rig.highlight()
    assert item is not None
    rig.key(HOME_KEY, 2)
    assert rig.selects() == [] and rig.selected() == 1 and rig.shown_views[:1] == [1] and rig.highlight() == item


def paint(rig, meanwhile, at=STOCK_PAINT & ~1):
    """A frame of the render task, its two hooks included; meanwhile() runs at `at`, by default as the home screen's
    stock paint starts, as the input task would: on its own stack, before the paint goes on. Nothing is drawn."""
    mu, done = rig.mu, []

    def here(u, pc, size, _):
        if not done:
            done.append(1)
            u.emu_stop()
        elif pc == STOCK_PAINT & ~1:
            rig._back(u)
    hook = mu.hook_add(be.UC_HOOK_CODE, here, begin=at, end=at)
    rest = mu.hook_add(be.UC_HOOK_CODE, lambda u, *_: rig._back(u), begin=STOCK_PAINT & ~1, end=STOCK_PAINT & ~1) \
        if at != STOCK_PAINT & ~1 else None
    mu.ctl_flush_tb()
    for word, v in ((0x28175304, 0x00000001), (0x281752F0, 0)):     # the view is asked for, the layer not
        mu.mem_write(word, bytes([v]))
    for reg, v in ((ar.UC_ARM_REG_R5, 0x281752F4), (ar.UC_ARM_REG_R6, 0x2817590C), (ar.UC_ARM_REG_R7, 0x28173654),
                   (ar.UC_ARM_REG_R8, 0x28175304), (ar.UC_ARM_REG_R9, 0x281752F0), (ar.UC_ARM_REG_SP, be.me.SP - 0x4000),
                   (ar.UC_ARM_REG_R3, 0)):
        mu.reg_write(reg, v)
    mu.emu_start(0x28089ECE | 1, 0x28089F38, count=200_000_000)
    assert done and mu.reg_read(ar.UC_ARM_REG_PC) == at, hex(mu.reg_read(ar.UC_ARM_REG_PC))
    kept = mu.context_save()
    out = meanwhile()
    mu.context_restore(kept)
    mu.emu_start(at | 1, 0x28089F38, count=200_000_000)
    assert mu.reg_read(ar.UC_ARM_REG_PC) == 0x28089F38 and mu.reg_read(ar.UC_ARM_REG_SP) == be.me.SP - 0x4000
    for h in (hook, rest):
        if h:
            mu.hook_del(h)
    mu.ctl_flush_tb()
    return out


def empty_selected(path, chain="click"):
    """The empty stop 4 selected (the core set up: Look A asks it whether the selected block is empty)."""
    rig = Chain(path).set(chain, 0)
    rig._core()
    return rig.on(SPLIT_MERGE, 4)


@pytest.mark.parametrize("path", FOCUS)
def test_a_move_in_the_middle_of_look_as_paint(path):
    """With an empty block selected Focus View's switch is off while the home screen is painted: a move that
    comes then is as now all the same."""
    rig = empty_selected(path)
    rig.focus(1)

    def move():
        assert rig.focus() == 0                                     # the paint's
        rig.press(RIGHT)
        return rig.selects(), rig.waiting(), rig.highlight()
    assert paint(rig, move) == ([(5, 0)], None, None)
    assert rig.focus() == 1


@pytest.mark.parametrize("path", FOCUS)
def test_two_moves_in_the_middle_of_look_as_paint(path):
    """The first selects a block that isn't empty; the switch is still off for the paint."""
    rig = empty_selected(path)
    rig.focus(1)
    assert paint(rig, lambda: (rig.press(LEFT), rig.press(LEFT), rig.selects(), rig.waiting())[2:]) == ([(3, 0), (2, 0)], None)


@pytest.mark.parametrize("path", FOCUS)
def test_a_move_in_look_as_paint_with_home_still_held(path):
    """Home has just switched Focus View on and isn't let go yet."""
    rig = empty_selected(path)
    rig.key(HOME_KEY, 1)
    assert rig.focus() == 1
    assert paint(rig, lambda: (rig.press(RIGHT), rig.selects(), rig.waiting())[1:]) == ([(5, 0)], None)


@pytest.mark.parametrize("path", FOCUS)
def test_a_press_of_home_in_the_middle_of_look_as_paint(path):
    """It switches Focus View off, though the switch reads off for the paint: the next move waits."""
    rig = empty_selected(path)
    rig.focus(1)

    def home():
        rig.key(HOME_KEY, 1)
        rig.press(RIGHT)
        return rig.focus(), rig.selects(), rig.waiting()
    focus, selects, waiting = paint(rig, home)
    assert (focus, selects) == (0, []) and waiting is not None
    assert rig.focus() == 0


@pytest.mark.parametrize("path", FOCUS)
@pytest.mark.parametrize("start", [1, 4])
def test_focus_view_left_is_seen_at_once(path, start):
    """Home pressed in a frame that began with Focus View on, before the home screen's paint: the first move waits."""
    rig = empty_selected(path)
    rig.external_select(start)
    rig.calls.clear()
    rig.focus(1)

    def leave():
        rig.key(HOME_KEY, 1)
        assert rig.focus() == 0
        rig.press(RIGHT)
        return rig.selects(), rig.waiting()
    selects, waiting = paint(rig, leave, 0x28089EE4)
    assert selects == [] and waiting is not None


@pytest.mark.parametrize("path", FOCUS)
def test_home_pressed_and_let_go_within_one_frame(path):
    """The one case that is seen late: until that frame ends a move is as now, after it the next one waits."""
    rig = empty_selected(path)
    rig.no_views()
    rig.focus(1)

    def leave():
        rig.key(HOME_KEY, 1)
        rig.key(HOME_KEY, 2)
        assert rig.focus() == 0
        rig.press(RIGHT)
        return rig.selects(), rig.waiting()
    assert paint(rig, leave, 0x28089EE4) == ([(5, 0)], None)
    rig.press(RIGHT)
    assert rig.selects() == [] and rig.highlight() == 19


@pytest.mark.parametrize("path", FOCUS)
def test_a_frame_leaves_nothing_behind(path):
    """Focus View on as a frame begins, off after it: the next move waits. Likewise off from the start."""
    rig = empty_selected(path)
    for on in (1, 0):
        rig.on(SPLIT_MERGE, 4)
        rig.focus(on)
        paint(rig, lambda: None)
        rig.focus(0)
        rig.press(RIGHT)
        assert rig.highlight() == 5 and rig.selects() == []


def test_an_image_without_focus_view(rig):
    """The stock's paint is no meter module: nothing after it is taken for its switch."""
    at = (rig.get(HOME_PAINT) & ~1) + METER_CFG + 2
    if rig.focus() is None:
        rig.mu.mem_write(at, b"\x01")
    else:
        assert rig.focus() == 0                                     # off as the unit starts
    assert waits(rig) == rig.waiting()


# ---- the NAM engine lock ----

def lock(rig, on=True):
    """What the lock goes by in a built image: the core's records hold NAM on both paths."""
    import fullnam_lock as FL
    with open(os.environ["BROWSE_IMAGE_HXF"] + ".fn6c.json") as f:
        info = json.load(f)["LOCK"]
    rig.put(FL.PID0, info["full_pid"] if on else 0xFFFFFFFF)
    rig.put(FL.PID16, info["engine_pid"] if on else 0xFFFFFFFF)


def test_without_the_lock_path_2_is_free(rig):
    rig.set("click", 0).on(SPLIT_MERGE, 11)
    rig.press(DOWN)
    assert rig.highlight() == 21
    assert rig.asked == [(1, 20, 0x40)]                             # asked, and answered that it is no core
    assert rig.call(SET_INPUT, 1, 20) == NO_CORE


@pytest.mark.parametrize("path", BUILT)
def test_locked_path_2_takes_no_highlight(path):
    rig = Chain(path).set("now").on(SPLIT_MERGE, 11)
    lock(rig)
    rig.press(DOWN)
    assert rig.selected() == 11                                     # Default: the lock refuses the selection
    rig.set("click", 0).on(SPLIT_MERGE, 1)
    rig.press(DOWN)
    assert rig.highlight() == 11
    rig.press(DOWN)
    assert rig.highlight() == 11 and rig.selected() == 1
    rig.click()
    assert rig.selected() == 11
    rig.press(UP)
    assert rig.highlight() == 1
    rig.press(UP)
    assert rig.highlight() == 1                                     # up from the top row would be path 2's
    lock(rig, False)
    rig.press(UP)
    assert rig.highlight() >= 20


@pytest.mark.parametrize("path", BUILT)
def test_locked_while_path_2_waits(path):
    rig = Chain(path).set("click", 0).on(SPLIT_MERGE, 11)
    rig.press(DOWN)
    assert rig.highlight() == 21
    lock(rig)
    rig.click()
    assert rig.selected() == 11 and rig.highlight() is None and rig.waiting() is None


@pytest.mark.parametrize("path", BUILT)
def test_locked_with_path_2_selected(path):
    """A selection left on path 2: the next move goes to the lock, which puts it on path 1's NAM."""
    out = []
    for chain in ("now", "click"):
        rig = Chain(path).set(chain, 0).on(SPLIT_MERGE, 21)
        lock(rig)
        rig.press(RIGHT)
        out.append((rig.selected(), rig.waiting()))
    assert out[0] == out[1] and out[0][0] < 20 and out[0][1] is None


# ---- the hooks ----

def test_hooks_are_the_cursors_own_calls():
    """Every select call and read of the selection in the two routines, and none elsewhere."""
    rig = be.me.base(os.environ["HX_FLOOR_HXF"])
    start, data = next((k, v) for k, v in rig.items() if k <= 0x280D285C < k + len(v))
    calls = {at: data[at - start:at - start + 4].hex() for at in range(0x280D285C, 0x280D3428, 2)
             if data[at - start:at - start + 4] in (browse.branch(at, SELECT, True), browse.branch(at, 0x281043E8, True))}
    hooks = {h[0]: h[2] for h in browse.CHAIN_HOOKS}
    assert {at: h for at, h in hooks.items() if 0x280D285C <= at < 0x280D3428} == calls
    assert set(hooks) - set(calls) == {0x280D5222, 0x280D5C6E, 0x280D5300}
