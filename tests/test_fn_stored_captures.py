"""NAM Full: a capture stored on a unit by an earlier release plays with this one too.

The store holds a capture's values and, with them, the sum of the whole table they were made for (nam_full_raw's integer words). The
Floor merges the values into this build's table and checks that sum (m4/nam_afb.s verify_merge): if a structure word changes, the sum
has to stay, or every stored capture is replaced by the silent built-in one."""
import os
import random
import sys

FLOOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helix-floor", "floor")
sys.path.insert(0, FLOOR)
import fn1_layout as L  # noqa: E402
import nam_full_floor as K1  # noqa: E402
import nam_full_raw as R  # noqa: E402
import nam_store  # noqa: E402

M32 = 0xFFFFFFFF
RELEASED_SUM = 0x5BFB3633                          # the built-in table's sum in the first releases
MOVED = L.LIMIT - L.LIMIT_V1


def deadlines(table):
    return [i for i, (sel, off) in R._walk(table).items() if sel == K1.SEL_ABS and K1.W_DL <= off <= K1.W_DL + L.NL]


def released(table):
    """The same table as the first releases have it."""
    t = list(table)
    for i in deadlines(t):
        t[i] = (t[i] - MOVED) & M32
    t[R.SUM_WORD] = 0
    return t


def test_the_built_in_table_keeps_its_sum_and_its_id():
    t = R._table()
    assert len(deadlines(t)) == 24
    assert t[2] == sum(t[3:]) & M32 == RELEASED_SUM
    assert R.layout_id(t) == nam_store.LAYOUT
    old = released(t)
    assert sum(old[3:]) & M32 == RELEASED_SUM


def test_a_stored_capture_fits_this_table():
    r = random.Random(3)
    w = [r.uniform(-1, 1) for _ in range(R.N_WEIGHTS)]
    t, vm = R._table(w), R.value_map()
    old = released(t)
    assert sum(old[3:]) & M32 == old[2]                                 # what an earlier release stored ..
    values = [old[i] for i in vm.floats] + [old[i] for i in vm.ints]
    merged = R.merge(R.template(), values)
    assert merged == t and sum(merged[3:]) & M32 == merged[2]           # .. in this release's table


def test_the_word_that_evens_out_the_sum_holds_no_item():
    t = R._table()
    lo, hi = t[R.SUM_WORD - 1], t[R.SUM_WORD]
    assert lo == K1.RNG_NONE[0] > K1.KEY_MASK and hi == -24 * MOVED & M32
