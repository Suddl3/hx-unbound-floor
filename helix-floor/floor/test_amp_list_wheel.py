"""The joystick wheel through the NAM captures (Amp > NAM) on the home screen, with Blocks on Default, Click and a delay, on a
built image with the amp list and Browsing: the wheel rig of test_browse_wheel.py on the image's own modules, the list
filled from a made-up name cache.

The captures of one block type share a preset id, by which the stock's wheel finds the block's place in the lists: every
capture counted as the first one of its type (on from there to the second, back out of the folder).

  HX_FLOOR_HXF=<stock 3.80 .hxf> BROWSE_IMAGE_HXF=<a BROWSE=1 NAM_AMP_LIST=1 build> python -m pytest test_amp_list_wheel.py
"""
import functools

import pytest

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
    return A.Rig(begun().back_to_start())


def now(g):
    """the block's (preset id, Model)"""
    out = P.SCRATCH + 0x300
    g.r.mu.mem_write(out, bytes(0x34))
    g.r.quiet(0x28148CCC, g.r.quiet(0x28114A1C), 1, out)
    b = g.r.read(out, 0x34)
    return tuple(b[0xC:0xE]), int.from_bytes(b[1:5], "little"), A.number(g)


def on(g, at, mode):
    """block 1 on entry `at` (a capture), as if picked, the home screen shown"""
    r = g.r
    r.set("now", 3000)
    r.assign(1, *NAM, next(i for i, e in enumerate(ENTRIES) if e[1] == ENTRIES[at][1]))
    turn(g, ENTRIES[at][2] - A.number(g))
    r.flush()
    r.ready(1).set(mode, 3000).tick(2)
    assert now(g) == (NAM, ENTRIES[at][1], ENTRIES[at][2])
    r.calls.clear()


def turn(g, by):
    """the Model knob, by so many"""
    r, code, query = g.r, P.SCRATCH + 0x380, P.SCRATCH + 0x340
    r.mu.mem_write(query, (0xFFFFFFFE).to_bytes(4, "little") + bytes(20))
    # push {r4, lr}; sub sp, #8; movs r4, #0; str r4, [sp]; ldr r4, [pc, #4]; blx r4; add sp, #8; pop {r4, pc}
    r.mu.mem_write(code, bytes.fromhex("10b5 82b0 0024 0094 014c a047 02b0 10bd") + (0x2814B135).to_bytes(4, "little"))
    r.quiet(code, r.quiet(0x28114A1C), 1, query, by & 0xFFFFFFFF)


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
    turn(g, 31 - A.number(g))                           # its Model on capture 31
    g.r.flush()
    g.r.tick(2)
    turned(g, 1, "now")
    assert is_on(g, 6)                                  # the entry after "Dirty Lite"
