"""The block picker's columns after another kind of list was open. The firmware makes the screen black each time it shows the
picker, writes the columns, and then its paint blacks out where the dividers and arrows stood before: over the types' names after
a split's list, over a split's name after a list with its arrow in the third row. With browse_picker.c's br_pick_layout those
places are forgotten when the screen is made black: however the picker was used before, a list is the picture it is when it is
the first one opened.

  python -m pytest -n 8 test_browse_columns.py      needs what test_browse_copy.py needs (its screen is used)"""
import copy
import functools

import pytest

pytest.importorskip("unicorn")
import browse_emu as be  # noqa: E402
import test_browse_copy as copy_  # noqa: E402

VIEW, SHOW_SLOT = be.BROWSER, 0x28175360                # the picker's view; its show / hide routine's pointer
REPLACE = 0x280C934C                                    # sets the view up for the favorites: (view, row, to replace one)
HOME_KEY, UP, DOWN, LEFT, RIGHT = 2, 8, 9, 10, 11
CLICK, SECOND = 1, 4                                    # Browsing's Blocks: loads on a press; after a delay. 0: as the stock
PLACES = {"amp": (1, (11, 0, 0)), "third type": (1, (11, 2, 0)), "delay": (3, (6, 1, 2)), "empty": (2, None),
          "split": (10, (2, 0, 0)), "input": (0, (2, 0, 0)), "output": (9, (2, 0, 0)), "favorite": (1, (2, 0, 1))}
FAVORITES = [(2, 0, 1), (11, 0, 3)]
LISTS = ("amp", "third type", "delay", "empty", "split", "input", "output", "favorite")
LOOKS = copy_.LOOKS


@functools.lru_cache(None)
def ready(look, use):
    """A rig on the home screen before any list this file asks about; -> (it, its memory, its model of the core). use: the tests'
    or the pictures' they are compared with."""
    v = copy_.Screen(look)
    v._core()
    v.favorites(FAVORITES)
    if look != "stock":                                     # Look A gets its pictures and rows ready with the first lists shown
        for place in ("third type", "delay", "favorite", "amp", "amp"):
            list_of(v, place)
            leave(v)
    return v, {(b, k): v.read(b + k, n) for b, k, n in copy_.PARTS}, {n: copy.deepcopy(getattr(v, n)) for n in copy_.STATE}


def rig(look, blocks=0, use="test"):
    v, memory, state = ready(look, use)
    for (b, k), was in memory.items():
        if v.read(b + k, len(was)) != was:
            v.mu.mem_write(b + k, was)
    v.mu.ctl_flush_tb()
    for name, value in state.items():
        setattr(v, name, copy.deepcopy(value))
    v.notices.clear()
    v.calls.clear()
    v.setting("browse.blocks", blocks)
    return v


def list_of(v, place):
    pos, model = PLACES[place]
    v.picker(pos, model, favorite=0 if place == "favorite" else None)
    return v.settle()


def leave(v):
    v.press(HOME_KEY)
    assert v.view() == 0
    v.settle()


@functools.lru_cache(None)
def first(look, place, blocks=0):
    """The screen when this list is the first one opened (Look A: with no split's, input's or output's before it)."""
    return list_of(rig(look, blocks, "picture"), place)


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize("blocks", [0, CLICK, SECOND], ids=["idle", "click", "delay"])
@pytest.mark.parametrize("before", LISTS)
def test_a_list_is_the_same_after_any_other(look, blocks, before):
    v = rig(look, blocks)
    for place in LISTS:
        list_of(v, before)
        leave(v)
        for _ in range(2):                                  # and when it is opened again
            copy_.same(list_of(v, place), first(look, place, blocks))
            leave(v)


@pytest.mark.parametrize("look", LOOKS)
def test_opened_again_and_again(look):
    v = rig(look)
    list_of(v, "split")
    leave(v)
    for place in ("amp", "amp", "amp", "third type", "split", "split", "third type", "input", "amp"):
        copy_.same(list_of(v, place), first(look, place))
        leave(v)


def shown_again(v):
    """The view shown over itself, as the firmware does when its column changes while it is open."""
    v._call(v.get(SHOW_SLOT) & ~1, 0, 1, VIEW)
    v.flush()
    return v.settle()


@functools.lru_cache(None)
def again(look, place, blocks):
    """-> (the screen of this list shown over itself, the view's cursors and column)"""
    v = rig(look, blocks, "picture")
    list_of(v, place)
    return shown_again(v), bytes(v.mu.mem_read(VIEW + 0x41, 0x1F))


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize("blocks", [0, CLICK], ids=["idle", "click"])
@pytest.mark.parametrize("before", LISTS)
def test_another_layout_while_the_picker_stays_open(look, blocks, before):
    """(When the selection moves to another block the firmware closes the picker first: the test below.)"""
    for place in LISTS:
        v = rig(look, blocks)
        list_of(v, before)
        pos, model = PLACES[place]
        v.favorite_marks[pos] = 0 if place == "favorite" else -1
        v.blocks[pos] = bytes(v.model(*model)) if model else be.NO_BLOCK
        want, cursors = again(look, place, blocks)
        v.put(be.SEL_POS, pos)
        v.mu.mem_write(VIEW + 0x41, cursors)
        v._refresh(v.mu)
        copy_.same(shown_again(v), want)


@pytest.mark.parametrize("look", LOOKS)
def test_a_selection_from_elsewhere(look):
    v = rig(look)
    for a, b in (("split", "amp"), ("amp", "split"), ("third type", "split"), ("input", "amp"), ("split", "output")):
        list_of(v, a)
        v.external_select(PLACES[b][0], 0)
        v.settle()
        assert v.view() == 0
        copy_.same(list_of(v, b), first(look, b))
        leave(v)


@pytest.mark.parametrize("look", LOOKS)
def test_the_keys_in_the_list_after_a_split(look):
    """Through the columns with the arrows, against the same without a split before."""
    seen = []
    for before in (None, "split"):
        v = rig(look)
        if before:
            list_of(v, before)
            leave(v)
        out = [list_of(v, "third type")]
        for key in (LEFT, UP, UP, RIGHT, LEFT, LEFT, UP, RIGHT):
            v.press(key)
            out.append(v.settle())
        seen.append(out)
    for a, b in zip(*seen):
        copy_.same(a, b)


def strip(p, x):
    """What is lit from x to Look A's cards, by row and column."""
    return [(k, y) for y in range(345) for k in range(x, 472) if p[1600 * y + 2 * k:1600 * y + 2 * k + 2] != bytes(2)]


def replace_list(v):
    """The favorites once more, to choose the one a new favorite takes the place of (the view's column 7)."""
    v._call(REPLACE, VIEW, 0, 1)
    v.call(be.REQUEST_VIEW, 1)
    v.flush()
    assert v.byte(VIEW + 0x43) == 7
    return v.settle()


@pytest.mark.parametrize("place,x,names", [("split", 336, 350), ("favorite", 292, 298), ("replace", 292, 298)],
                         ids=["split", "favorite", "replace"])
def test_the_names_are_only_in_look_as_cards(place, x, names):
    """Look A's list has the names in its cards. The firmware writes a split's and the favorites' further left when it shows
    them: nothing of those stays, with the keys, in the other columns or when the list is opened again."""
    show = replace_list if place == "replace" else lambda v: list_of(v, place)
    assert strip(show(rig("stock")), x)[0][0] >= names    # the firmware's own are there
    v = rig("list")
    for _ in range(2):
        assert not strip(show(v), x)
        for key in (DOWN, UP) + ((LEFT, RIGHT) if place == "favorite" else ()):
            v.press(key)
            assert not strip(v.settle(), x), key
        leave(v)
