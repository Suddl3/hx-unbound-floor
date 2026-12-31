"""Refuse a build in which a block has another number of values than before.

A preset stores each block's values as a list. If a block has more of them than the installed firmware gives it, the Floor
drops every block of that preset, on both paths, keeps only the inputs and outputs, and shows no message. Measured on a
unit, 2026-12-31: builds of early December had given the stock Hard Gate 9 values instead of 5; presets saved on them came
up empty on every later build, and whole again once the gate was cut to 5. The stored preset stays whole until it is saved
over. The other way round (fewer values than the block has now) was not measured, and is refused too: the next preset
saved with it is lost as soon as its owner goes back to stock or to an older build.

Rule: a stock block keeps stock's number of values; one of ours keeps the number in OURS. A new layout gets a new preset
id, and a new line in OURS. Never change a line there once a build with it is out.

The numbers: Entry 0's Table 1 (preset id -> name index) and Table 2 (name index -> values shown, all, all). How many are
shown may change: presets hold all of them.

Runs inside floor_hxf.pack, against the stock file the build is made from, so no route to an .hxf skips it.

  value_guard.py STOCK.hxf BUILD.hxf|.l6ia ...
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import patch_amp as pa  # noqa: E402
import stage_main  # noqa: E402

OURS = {                                 # preset id: (the block, its number of values)
    380: ("NAM A2 Lite", 8),
    383: ("NAM A2 Full", 8),
    516: ("NAM Lite 16", 8),
    517: ("NAM A2 Full's engine", 8),
    572: ("NAM Lite 14", 8),
    768: ("NAM Pedal", 8),
}


def counts(e0):
    """{preset id: (name index, the block's short name, its number of values)} of a build's Entry 0."""
    im = stage_main.Image(e0)
    n1, n2 = (pa._decode_thumb_movw(im.rd(a, 4))[1] for a in (stage_main.TAB1_CNT_INSN, stage_main.TAB2_CNT_INSN))
    t1 = im.rd(im.u32(stage_main.TAB1_BASE_PTRS[0]), 12 * n1)
    t2 = im.rd(im.u32(stage_main.TAB2_BASE_PTR), 44 * n2)
    rows = {struct.unpack_from("<I", t2, 44 * i)[0]: t2[44 * i: 44 * i + 44] for i in range(n2)}
    out = {}
    for i in range(n1):
        ni, pid = struct.unpack_from("<IH", t1, 12 * i)
        assert pid not in out, f"preset id {pid} is in Table 1 twice"
        out[pid] = (ni, rows[ni][4:20].split(b"\0")[0].decode("latin1"), struct.unpack_from("<I", rows[ni], 32)[0])
    return out


def problems(now, stock, ours=None):
    """What is wrong with the counts `now`, against stock's."""
    ours = OURS if ours is None else ours
    bad = []
    for pid, (ni, name, n) in sorted(now.items()):
        if pid in stock and stock[pid][0] == ni:          # a stock block (its shown name may be another one)
            if n != stock[pid][2]:
                bad.append(f"{name} (preset id {pid}) has {n} values, in stock {stock[pid][2]}")
        elif pid not in ours:
            was = f", stock's {stock[pid][1]}," if pid in stock else ""
            bad.append(f"{name} (preset id {pid}{was} {n} values) is not in value_guard.OURS")
        elif n != ours[pid][1]:
            bad.append(f"{name} (preset id {pid}) has {n} values, {ours[pid][1]} in earlier builds")
    return bad


def check_data(data, stock_data):
    """(problems, log lines) for an L6IA image and the stock one (bytes)."""
    now, stock = (counts(pa.get_entry_swapped(d, 0)) for d in (data, stock_data))
    mine = sum(1 for pid, (ni, _, _) in now.items() if pid not in stock or stock[pid][0] != ni)
    bad = problems(now, stock)
    return bad, [f"  value guard: {len(now) - mine} stock blocks and {mine} of ours, " +
                 (f"{len(bad)} with a wrong number of values" if bad else "each with its number of values")]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    ref, wrong = pa.load_l6ia_from_any(sys.argv[1])[0], 0
    for path in sys.argv[2:]:
        bad, lines = check_data(pa.load_l6ia_from_any(path)[0], ref)
        print(os.path.basename(path), *lines, *("    " + b for b in bad), sep="\n")
        wrong += bool(bad)
    sys.exit(1 if wrong else 0)
