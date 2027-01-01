"""helix-floor/floor/value_guard.py: a build in which a block has another number of values than before is refused.

Without firmware: the tables read from a small made-up Entry 0, the rule, and that packing runs the guard. With the stock
file (HX_FLOOR_HXF, marker `firmware`): the Hard Gate given 9 values, as the builds of early December 2026 did, gets no .hxf."""
import os
import struct
import sys
import zlib
from pathlib import Path

import pytest

FLOOR = Path(__file__).resolve().parent.parent / "helix-floor" / "floor"
if str(FLOOR) not in sys.path:
    sys.path.insert(0, str(FLOOR))
import floor_hxf  # noqa: E402
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import stage_main as sm  # noqa: E402
import value_guard as vg  # noqa: E402

GATE = 122


def made_up(blocks):
    """An Entry 0 with nothing but the two tables: [(preset id, name index, short name, shown, all)]."""
    t1, t2 = 0x20000000, 0x20100000
    rows1 = b"".join(struct.pack("<IHHI", ni, pid, 0, 0) for pid, ni, *_ in blocks)
    rows2 = b"".join(struct.pack("<I16sI3I8x", ni, name.encode(), 0, shown, n, n) for _, ni, name, shown, n in blocks)
    parts = [(t1, rows1), (t2, rows2), (sm.TAB1_BASE_PTRS[0], struct.pack("<I", t1)), (sm.TAB1_CNT_INSN, pa._encode_thumb_movw(2, len(blocks))),
             (sm.TAB2_BASE_PTR, struct.pack("<I", t2)), (sm.TAB2_CNT_INSN, pa._encode_thumb_movw(2, len(blocks)))]
    out, off = b"", 0x34
    for dst, data in parts:
        off += 12 + len(data)
        out += struct.pack("<3I", len(data), dst, off) + data
    return struct.pack("<5I", 0x230B0C5E, off, 0, 0, len(parts)).ljust(0x34, b"\0") + out


STOCK = [(GATE, 7, "Hard Gate", 5, 5), (75, 8, "Adriatic Delay", 9, 11), (586, 9, "Transient Shaper", 6, 6)]
STOCK_COUNTS = vg.counts(made_up(STOCK))


def wrong(blocks, ours=None):
    return vg.problems(vg.counts(made_up(blocks)), STOCK_COUNTS, ours)


def test_counts_are_read_from_the_two_tables():
    assert STOCK_COUNTS == {GATE: (7, "Hard Gate", 5), 75: (8, "Adriatic Delay", 11), 586: (9, "Transient Shaper", 6)}


def test_stock_blocks_keep_their_number():
    assert wrong(STOCK) == []
    for n in (4, 6, 8, 9):
        (msg,) = wrong([(GATE, 7, "Hard Gate", n, n)] + STOCK[1:])
        assert "Hard Gate (preset id 122)" in msg and f"{n} values, in stock 5" in msg


def test_names_and_shown_values_may_change():
    assert wrong([(GATE, 7, "Another name", 3, 5)] + STOCK[1:]) == []


def test_our_blocks_are_listed_and_keep_their_number():
    ours = {380: ("NAM A2 Lite", 8)}
    assert wrong(STOCK + [(380, 900, "NAM A2 Lite", 8, 8)], ours) == []
    assert "8 in earlier builds" in wrong(STOCK + [(380, 900, "NAM A2 Lite", 9, 9)], ours)[0]
    assert "not in value_guard.OURS" in wrong(STOCK + [(381, 901, "New", 7, 7)], ours)[0]


def test_a_block_on_a_stock_id_is_one_of_ours():
    """A block of ours on a stock block's preset id counts as ours, whatever stock's block had there."""
    taken = STOCK[:2] + [(586, 902, "Transient SC", 10, 10)]
    assert "stock's Transient Shaper" in wrong(taken, {})[0]
    assert wrong(taken, {586: ("Transient SC", 10)}) == []


def hxf_file(payload):
    def chunk(cid, data):
        return cid + struct.pack(">I", len(data)) + data + b"\0" * (len(data) & 1)
    body = b"L6FF" + chunk(b"HEAD", bytes(36)) + chunk(b"dinf", struct.pack(">4I", 0, 0, 0, len(payload)))
    body += chunk(b"data", zlib.compress(payload))
    return b"FORM" + struct.pack(">I", len(body)) + body


def test_packing_runs_the_guard(monkeypatch):
    """floor_hxf.pack hands over the image and the donor's own, and writes nothing when the guard finds something."""
    import partition_guard
    seen = []
    monkeypatch.setattr(partition_guard, "check_data", lambda data: ([], []))
    monkeypatch.setattr(vg, "check_data", lambda *a: seen.append(a) or (["Hard Gate (preset id 122) has 9 values, in stock 5"], []))
    with pytest.raises(SystemExit, match="VALUE GUARD: Hard Gate .* no .hxf written"):
        floor_hxf.pack(b"L6IA build", hxf_file(b"L6IA stock"))
    assert seen == [(b"L6IA build", b"L6IA stock")]
    monkeypatch.setattr(vg, "check_data", lambda *a: ([], []))
    assert floor_hxf.pack(b"L6IA build", hxf_file(b"L6IA stock"))[:4] == b"FORM"


@pytest.mark.firmware
def test_a_hard_gate_with_nine_values_gets_no_file():
    path = os.environ.get("HX_FLOOR_HXF")
    if not path:
        pytest.skip("HX_FLOOR_HXF is not set")
    raw = open(path, "rb").read()
    stock = bytes(pa.load_l6ia_from_any(path)[0])
    assert vg.check_data(stock, stock)[0] == []
    e0 = pa.get_entry_swapped(stock, 0)
    now = vg.counts(e0)
    assert len(now) == 823 and now[GATE][1:] == ("Hard Gate", 5)
    im = sm.Image(e0)
    t2 = im.u32(sm.TAB2_BASE_PTR)
    (row,) = [t2 + 44 * i for i in range(823) if im.u32(t2 + 44 * i) == now[GATE][0]]
    im.wr(row + 24, struct.pack("<3I", 9, 9, 9))
    build = bytes(l6ia.rebuild_archive(stock, {0: l6ia.fix_internal_crcs(bytes(im.b))})[0])
    with pytest.raises(SystemExit, match=r"VALUE GUARD: Hard Gate \(preset id 122\) has 9 values, in stock 5"):
        floor_hxf.pack(build, raw)
