"""A favorite's editing (ACTION on the block picker's Favorites: Clear, Clear All, Reorder, Rename), in the emulator on the stock
file and, with BROWSE_IMAGE_HXF (a BROWSE=0 --mix MNLFI build), with Look A: the keys and knobs as on the unit, through the
inspector's own listeners.

The stock keeps the buttons after Clear Favorite has moved the list to the block's model, and they take that model's place in its
list for a favorite's: another Clear took away a favorite nobody chose. The module (m4/browse_picker.c bp_edit_over) ends the
editing there, and no key or knob acts between the Clear and the list's leaving (bp_favorite_other). While the list is on a
favorite the block came from every step is the stock's."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
if not os.environ.get("HX_FLOOR_HXF"):
    pytest.skip("needs HX_FLOOR_HXF", allow_module_level=True)
import browse_emu as be  # noqa: E402
import look_panel as lp  # noqa: E402
import test_browse_picker as tp  # noqa: E402
import test_browse_wheel as tw  # noqa: E402

CLEAR, CLEAR_ALL, RENAME, REORDER = 12, 13, 15, 2       # footswitch keys; the third knob
EDITING = 5                                             # the inspector's mode
BUTTONS = 0x281B8E28                                    # its button pictures, 0x24 apart, +0x1d shown
DIALOG_KEY, DIALOG = 0x280D8594, 0x28180674             # `are you sure`: its keys (12 no, 17 yes); its layer is not set up here
MODELS = ((3, 0, 1), (14, 1, 2), (5, 0, 1), (11, 0, 3))
NAMS = ((3, 0, 1), (12, 2, 1), (12, 2, 0), (5, 0, 1))
MODEL_COUNTS = 0x28134350
ASSERTED = 0x28109CE8                                   # the log (the favorites' file is not there)


class Editing(tw.Wheeling):
    def _replace(self):
        super()._replace()
        self._at(ASSERTED, lambda u, a, s, _: self._back(u))

    listed = False                                      # Look A's model list as a list, with the stock's keys

    def to(self, column):
        while self.listed and self.cursor()[0] != column:
            self.press(tp.LEFT if self.cursor()[0] > column else tp.RIGHT)
        return super().to(column)

    def step(self, n=1):
        if not self.listed:
            return super().step(n)
        for _ in range(abs(n)):
            self.press(tp.DOWN if n > 0 else tp.UP)
        return self

    def raw(self, key):
        """A tap before any other task has run."""
        self.post(1, key, 1)
        self.post(1, key, 2)

    def begin(self, mode="now", models=MODELS, at=2, listed=False):
        """The block loaded from favorite `at`, the list on it, ACTION."""
        if listed:
            if not self.look_a:
                pytest.skip("the stock look has the one list")
            self.listed = True
            self.put(lp.PACK_AT, self.get(lp.PACK_AT) | (lp.word(grid=0) ^ lp.word(grid=1)))
        self.set(mode)
        self.ready(1)
        for m in models:
            self.favorite(*m)
        self.assign(1, *tp.PLAIN)
        self.open(1).to(tp.CATEGORIES).step(-2).to(tp.FAVORITES).step(at)
        if mode != "now":
            self.press(tp.JOY_PRESS)
        assert self.cursor() == (tp.FAVORITES, at) and tp.favorite_of(self) == at and self.editing() == (0, [0] * 4)
        self.press(tp.ACTION)
        assert self.editing() == (EDITING, [1] * 4)
        return self

    def tweak(self):
        """The block's first parameter turned from elsewhere: it is not as the favorite has it any more."""
        self.mu.mem_write(tp.SCRATCH + 0x500, struct.pack("<3i", -2, 0, 0))
        was = self.first()
        self.quiet(be.PARAM_ADJUST, 0, 1, tp.SCRATCH + 0x500, -3)
        self.flush()
        assert self.first() != was

    def first(self):
        self.quiet(tp.BLOCK_RECORD, 0, 1, tp.SCRATCH + 0x540, 0x122)
        return self.read(tp.SCRATCH + 0x540 + 18, 5)

    def editing(self):
        return self.byte(tp.INSPECTOR_MODE), [self.byte(BUTTONS + 0x24 * i + 0x1D) for i in range(4)]

    def answer(self, key):
        for kind in (1, 2):
            self.mu.mem_write(tp.SCRATCH + 0x100, struct.pack("<BBHi", 1, key, 0, kind))
            self.call(DIALOG_KEY, tp.SCRATCH + 0x100, DIALOG, count=40_000_000)
        self.flush()

    def all(self):
        return (self.view(), self.byte(be.LAYER_INDEX), self.cursor(), self.editing(), tp.stored(self), tp.favorite_of(self),
                self.desc(1))


def nam_models(path):
    """What Amp > NAM has in this image: nothing in the stock's."""
    return [(12, 2, n) for n in range(Editing(path).get(MODEL_COUNTS + 4 * (4 * 12 + 2)))]


@pytest.fixture(params=tw.IMAGES)
def path(request):
    return request.param


FAST = {"clear": lambda r: r.raw(CLEAR), "rename": lambda r: r.raw(RENAME), "clear all": lambda r: r.raw(CLEAR_ALL),
        "reorder up": lambda r: r.post(2, REORDER, -1), "reorder down": lambda r: r.post(2, REORDER, 1)}


@pytest.mark.parametrize("listed", [False, True], ids=["grid", "list"])
@pytest.mark.parametrize("mode", ["now", "click"])
@pytest.mark.parametrize("models", [MODELS, NAMS], ids=["stock models", "nam"])
@pytest.mark.parametrize("do", FAST)
def test_right_after_clear_nothing_acts_on_the_next_favorite(path, listed, mode, models, do):
    """The second key before the other tasks have moved the list to the block's model."""
    if models is NAMS and (12, 2, 1) not in nam_models(path):
        pytest.skip("this image has no NAM blocks")
    rig = Editing(path).begin(mode, models, listed=listed)
    a, b, _, d = tp.stored(rig)
    rig.raw(CLEAR)
    assert rig.cursor() == (tp.FAVORITES, 2) and len(tp.stored(rig)) == 3, "not between the two any more"
    FAST[do](rig)
    assert tp.stored(rig) == [a, b, d]
    rig.flush()
    assert tp.stored(rig) == [a, b, d] and (rig.view(), rig.byte(be.LAYER_INDEX)) == (1, 1)
    assert rig.cursor()[0] == tp.MODELS and rig.desc(1) == [models[2]] and rig.editing() == (0, [0] * 4)


@pytest.mark.parametrize("listed", [False, True], ids=["grid", "list"])
@pytest.mark.parametrize("models", [MODELS, NAMS], ids=["stock models", "nam"])
def test_several_cleared_one_after_another(path, listed, models):
    """Back to Favorites and ACTION between them, as it has to be done in the stock."""
    if models is NAMS and (12, 2, 1) not in nam_models(path):
        pytest.skip("this image has no NAM blocks")
    rig = Editing(path).begin(models=models, listed=listed)
    for left in (3, 2, 1, 0):
        rig.press(CLEAR)
        assert len(tp.stored(rig)) == left and rig.cursor()[0] == tp.MODELS and rig.editing() == (0, [0] * 4)
        if left:
            rig.to(tp.CATEGORIES)
            while rig.cursor() != (tp.CATEGORIES, 1):
                rig.step(-1)
            rig.to(tp.FAVORITES).press(tp.ACTION)
            assert rig.editing() == (EDITING, [1] * 4)


@pytest.mark.parametrize("mode", ["now", "click"])
def test_after_clear_nothing_acts_on_a_favorite(path, mode):
    rig = Editing(path).begin(mode)
    a, b, _, d = tp.stored(rig)
    rig.press(CLEAR)
    assert tp.stored(rig) == [a, b, d] and rig.cursor()[0] == tp.MODELS and rig.desc(1) == [MODELS[2]]
    assert rig.editing() == (0, [0] * 4), "the buttons stay"
    for do in (lambda: rig.press(CLEAR), lambda: rig.knob(REORDER, -1), lambda: rig.knob(REORDER, 1),
               lambda: rig.press(RENAME), lambda: rig.press(CLEAR_ALL)):
        do()
        assert tp.stored(rig) == [a, b, d] and tp.favorite_of(rig) is None and rig.view() == 1
        assert rig.byte(be.LAYER_INDEX) == 1 and rig.editing()[0] == 0


@pytest.mark.parametrize("do", ["clear", "clear all", "rename", "knob"])
def test_editing_left_on_another_list_ends_at_the_first_key_or_knob(path, do):
    """However the list got out of Favorites, and with nothing showing the inspector again."""
    rig = Editing(path).begin()
    was = tp.stored(rig)
    rig.mu.mem_write(tp.VIEW + 0x43, bytes([tp.MODELS]))
    rig.put(tp.VIEW + 0x54, 1)
    {"clear": lambda: rig.press(CLEAR), "clear all": lambda: rig.press(CLEAR_ALL), "rename": lambda: rig.press(RENAME),
     "knob": lambda: rig.knob(REORDER, 1)}[do]()
    assert tp.stored(rig) == was and (rig.view(), rig.byte(be.LAYER_INDEX)) == (1, 1) and rig.editing() == (0, [0] * 4)


def test_another_model_from_the_editor_ends_it(path):
    rig = Editing(path).begin()
    rig.assign(1, *tp.PLAIN)
    assert rig.cursor()[0] == tp.MODELS and rig.editing() == (0, [0] * 4) and len(tp.stored(rig)) == 4


STEPS = {
    "changed knobs, then moved": (MODELS, 2, [lambda r: r.press(tp.ACTION), lambda r: r.tweak(), lambda r: r.press(tp.ACTION),
                                              lambda r: r.knob(REORDER, -1), lambda r: r.tick(3), lambda r: r.tweak(),
                                              lambda r: r.knob(REORDER, 1), lambda r: r.knob(REORDER, 1)]),
    "cancelled": (MODELS, 2, [lambda r: r.press(tp.ACTION), lambda r: r.press(tp.ACTION)]),
    "the same model twice": (MODELS[:1] + MODELS[2:3] * 2, 2, [lambda r: r.press(CLEAR), lambda r: r.press(tp.ACTION)]),
    "the same model twice, both": (MODELS[:1] + MODELS[2:3] * 2, 2, [lambda r: r.press(CLEAR)]),
    "the last one": (MODELS[:1], 0, [lambda r: r.press(CLEAR)]),
    "clear all, no": (MODELS, 2, [lambda r: r.press(CLEAR_ALL), lambda r: r.answer(12), lambda r: r.press(tp.ACTION)]),
    "clear all, yes": (MODELS, 2, [lambda r: r.press(CLEAR_ALL), lambda r: r.answer(17)]),
    "reorder": (MODELS, 2, [lambda r: r.knob(REORDER, -1), lambda r: r.knob(REORDER, 1), lambda r: r.knob(REORDER, 1)]),
    "rename and back": (MODELS, 2, [lambda r: r.press(RENAME), lambda r: r.show(1, 1), lambda r: r.press(tp.ACTION)]),
}


@pytest.mark.parametrize("name", STEPS)
def test_on_favorites_it_is_the_stocks(path, name):
    models, at, steps = STEPS[name]
    traces = []
    for plain in (True, False):
        rig = Editing(path, plain=plain).begin(models=models, at=at)
        trace = []
        for step in steps:
            step(rig)
            trace.append(rig.all())
        traces.append(trace)
    assert traces[0] == traces[1]
    left = {"the same model twice": 2, "the same model twice, both": 2, "the last one": 0, "clear all, yes": 0}
    assert len(traces[1][-1][4]) == left.get(name, len(models))
    if not traces[1][-1][4]:
        assert traces[1][-1][3] == (0, [0] * 4)
