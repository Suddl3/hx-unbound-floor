"""The joystick wheel through the NAM captures (Amp > NAM) on the home screen, with Blocks on Default, Click and a delay, on a
built image with the amp list and Browsing: the wheel rig of test_browse_wheel.py on the image's own modules, the list
filled from a made-up name cache.

The captures of one block type share a preset id, by which the stock's wheel finds the block's place in the lists: every
capture counted as the first one of its type (on from there to the second, back out of the folder).

  HX_FLOOR_HXF=<stock 3.80 .hxf> BROWSE_IMAGE_HXF=<a BROWSE=1 NAM_AMP_LIST=1 build> python -m pytest test_amp_list_wheel.py
"""
import functools

import pytest

import nam_store as NS
import test_amp_list_picker as A
import test_browse_picker as P
import test_browse_wheel as W

LITE = 1 << 2
MORE = ((12, LITE, "Clean Lite"), (20, LITE | 2 << 4, "Tiny 14"), (31, LITE, "Dirty Lite"))
# the list: the Lite files by number, the pedals, the block types: (name, preset id, number or None)
ENTRIES = [("FNDR BFDRI", 516, 3), ("BRIT50 Plexi", 516, 10), ("Clean Lite", 380, 12), ("EVH 5150", 516, 15),
           ("Tiny 14", 572, 20), ("Dirty Lite", 380, 31), ("Klon", 768, 5), ("TS808", 768, 7)] + \
          [(None, pid, None) for pid in A.al.VISIBLE]
CAPTURES = 8
LITES = (380, 516, 572)
NAM = (12, 2)


class Wheel(W.Wheeling):
    """With the firmware's own parameter reads (a block's Model), which the wheel's rig answers with 0"""
    def _at(self, at, *args, **kw):
        if at != W.be.PARAM_READ:
            return super()._at(at, *args, **kw)


@functools.lru_cache(None)
def begun():
    r = A.started(pedals=2, rig=Wheel, more=MORE)
    g = A.Rig(r)
    assert g.names()[:CAPTURES] == [e[0] for e in ENTRIES[:CAPTURES]] and len(g.names()) == len(ENTRIES)
    return r


@pytest.fixture
def g():
    r = begun().back_to_start()
    for _, pid, n in ENTRIES[:CAPTURES]:                # the Lite numbers hold the other two versions too (places 1..3): the
        if pid in LITES:                                # Model knob takes every Lite block there
            r.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, b"\x0e")
    return A.Rig(r)


def now(g):
    """the block's (preset id, Model)"""
    out = P.SCRATCH + 0x300
    g.r.mu.mem_write(out, bytes(0x34))
    g.r.quiet(0x28148CCC, g.r.quiet(0x28114A1C), 1, out)
    b = g.r.read(out, 0x34)
    return tuple(b[0xC:0xE]), int.from_bytes(b[1:5], "little"), A.number(g)


# (a block type, an entry) for every Lite capture and the Lite blocks of the other two types: the entry carries its number's
# first version, the block plays another one
OTHERS = [(pid, at) for pid in LITES for at, e in enumerate(ENTRIES[:CAPTURES]) if e[1] in LITES and e[1] != pid]
assert len({(p, ENTRIES[at][1]) for p, at in OTHERS}) == 6


def on(g, at, mode, pid=None):
    """block 1 on entry `at` (a capture), as if picked, the home screen shown; pid: a block of this type, its Model turned
    to that capture"""
    pid = pid or ENTRIES[at][1]
    r = g.r
    r.set("now", 3000)
    r.assign(1, *NAM, next(i for i, e in enumerate(ENTRIES) if e[1] == pid))
    A.turn(g, ENTRIES[at][2] - A.number(g))
    r.flush()
    r.ready(1).set(mode, 3000).tick(2)
    assert now(g) == (NAM, pid, ENTRIES[at][2])
    r.calls.clear()


def turned(g, steps, mode):
    """steps of the wheel, then what loads what waits"""
    r = g.r
    r.turn(*[1 if steps > 0 else -1] * abs(steps))
    if mode == "click":
        r.tap()
    if mode != "now":
        r.tick(200)
    r.tick(3)


def is_on(g, at):
    where, pid, number = now(g)
    return where == NAM and pid == ENTRIES[at][1] and (ENTRIES[at][2] is None or number == ENTRIES[at][2])


MODES = ["now", "click", 1000]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("at", range(CAPTURES))
def test_a_step_goes_to_the_next_entry(g, at, mode):
    on(g, at, mode)
    turned(g, 1, mode)
    assert is_on(g, at + 1), now(g)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("at", range(1, CAPTURES))
def test_a_step_back_goes_to_the_one_before(g, at, mode):
    on(g, at, mode)
    turned(g, -1, mode)
    assert is_on(g, at - 1), now(g)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("step", [1, -1], ids=["on", "back"])
@pytest.mark.parametrize("pid, at", OTHERS)
def test_a_block_on_a_capture_of_another_type(g, pid, at, step, mode):
    """A Lite block on another version than its number's entry: the three count as one, the wheel goes on from there"""
    on(g, at, mode, pid)
    turned(g, step, mode)
    assert is_on(g, at + step) if at + step >= 0 else now(g)[0] == (12, 1), now(g)


@pytest.mark.parametrize("mode", ["click", 1000])
@pytest.mark.parametrize("pid, at", OTHERS)
def test_to_and_fro_on_a_capture_of_another_type(g, pid, at, mode):
    """On and back before the load: the block plays that capture already, nothing is loaded and it keeps its type"""
    on(g, at, mode, pid)
    g.r.turn(1, -1)
    if mode == "click":
        g.r.tap()
    g.r.tick(200)
    g.r.tick(3)
    made = g.r.made()
    assert now(g) == (NAM, pid, ENTRIES[at][2]) and g.r.waiting() is None and g.r.title()[1] == ENTRIES[at][0]
    assert not {"block_assignModel", "helixCore_setBlockModel"} & set(made), made


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("pid, at", OTHERS)
def test_back_after_a_load_is_a_load(g, pid, at, mode):
    """Each step loaded (always so on Default): the way back loads the capture's own entry"""
    on(g, at, mode, pid)
    turned(g, 1, mode)
    assert is_on(g, at + 1), now(g)
    turned(g, -1, mode)
    assert is_on(g, at), now(g)


def test_a_block_on_a_capture_it_cannot_play(g):
    """A Lite 14 block at the number of what is now a Pedal capture plays nothing: its block type's entry counts"""
    on(g, 4, "now")
    g.r.mu.mem_write(g.u32(A.FOLDER) + 48 * 4 + 0xC, (768).to_bytes(2, "little"))
    turned(g, -1, "now")
    assert is_on(g, len(ENTRIES) - 2)


@pytest.mark.parametrize("mode", MODES)
def test_the_whole_folder_and_back(g, mode):
    """One load a step, the block types after the captures, out at the end and in again from there"""
    on(g, 0, mode)
    for at in range(1, len(ENTRIES)):
        turned(g, 1, mode)
        assert is_on(g, at), (at, now(g))
        assert at >= CAPTURES or g.r.title()[1] == ENTRIES[at][0], (at, g.r.title())
    turned(g, 1, mode)
    assert now(g)[0] != NAM
    for at in reversed(range(len(ENTRIES))):
        turned(g, -1, mode)
        assert is_on(g, at), (at, now(g))
    turned(g, -1, mode)
    assert now(g)[0] == (12, 1)
    turned(g, 1, mode)
    assert is_on(g, 0)


@pytest.mark.parametrize("steps", [3, -3])
def test_several_steps_before_the_load(g, steps):
    """What waits is the entry: its name in the title, the block as it was, then the one it says"""
    on(g, 3, "click")
    for k in range(1, 4):
        g.r.turn(steps // 3)
        assert g.r.title()[1] == ENTRIES[3 + steps // 3 * k][0]
        assert is_on(g, 3)
    g.r.tap().tick(3)
    assert is_on(g, 3 + steps) and g.r.waiting() is None


def test_to_and_fro_ends_on_the_loaded_one(g):
    on(g, 3, "click")
    g.r.turn(1, 1, -1, -1).tick(2)
    g.r.calls.clear()
    g.r.tap().tick(3)
    assert is_on(g, 3) and "core_assignModelFromEditor" not in g.r.made()


def test_the_model_knob_after_a_block_type(g):
    """A block type the wheel placed counts as that entry only while it keeps the Model it started on"""
    on(g, CAPTURES - 1, "now")
    turned(g, 1, "now")
    assert is_on(g, CAPTURES)                           # the A2 Lite block type
    A.turn(g, 31 - A.number(g))                           # its Model on capture 31
    g.r.flush()
    g.r.tick(2)
    turned(g, 1, "now")
    assert is_on(g, 6)                                  # the entry after "Dirty Lite"
