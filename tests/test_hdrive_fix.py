"""The stock stereo Horizon Drive's fix (helix-floor/floor/stage_hdrive_fix.py, helix-floor/docs/STOCK_HORIZON_DRIVE.md)."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "helix-floor" / "floor"), str(ROOT / "tools")]


@pytest.fixture(scope="module")
def blob():
    path = os.environ.get("HX_FLOOR_HXF")
    if not path:
        pytest.skip("HX_FLOOR_HXF is not set")
    import patch_amp as pa
    import stage_hdrive_fix as fx
    w, _, at, n = fx.place(pa.load_l6ia_from_any(path)[0])
    return w[at:at + n]


def knob_map(b):
    """A model blob's knob map (word 6: where, word 7: how long) -> (writers of 10 words, links of 4 (from, to, _, input), knobs of 4)."""
    pm = b[b[6]: b[6] + b[7]]
    rows = lambda at, size, count: [pm[pm[at] + size * k: pm[at] + size * (k + 1)] for k in range(pm[count])]
    return pm, rows(0, 10, 18), rows(4, 4, 20), rows(6, 4, 21)


def gates(b):
    """{path of a gate: the inputs of the part that picks its curve (type 43), as {input: from}}"""
    pm, writers, links, _ = knob_map(b)
    out = {}
    for k in [k for k, w in enumerate(writers) if w[3] == 43]:
        (to,) = [e[1] for e in links if e[0] == k]
        ref = pm[writers[to][0]]
        out[b[ref + 1]] = {e[3]: e[0] for e in links if e[1] == k}
    return out


@pytest.mark.firmware
def test_gate_range_reaches_both_gates(blob):
    """Stock: the right side's gate (30) has the knob on input 0 and a curve on 1 and 2, the left one's (60) has no input 0. Fixed: both."""
    import stage_hdrive_fix as fx
    old, new = gates(blob), gates(fx.fix(blob))
    assert sorted(old[30]) == [0, 1, 2] and sorted(old[60]) == [1, 2]
    assert new == {30: old[30], 60: {0: old[30][0], **old[60]}}


@pytest.mark.firmware
def test_the_one_link_is_all_that_changes(blob):
    """Writers, knobs and every other link stay, and so does everything outside the map, at its new place."""
    import stage_hdrive_fix as fx
    new, more = fx.fix(blob), len(fx.LINK)
    (_, w0, e0, k0), (_, w1, e1, k1) = knob_map(blob), knob_map(new)
    assert w1 == w0 and k1 == k0 and [e for e in e1 if e != list(fx.LINK)] == e0 and len(e1) == len(e0) + 1
    assert len(new) == len(blob) + more and new[13:blob[6]] == blob[13:blob[6]]
    pins, init = blob[10], blob[4]                       # after the map: the starting values, then the list of offsets to them and the map
    assert new[pins + more: init + more] == blob[pins: init] and new[blob[8] + more:] == blob[blob[8]:]
    assert init + 2 * blob[5] == blob[8]
    for k in range(init, blob[8], 2):
        was, now = blob[k + 1], new[k + 1 + more]
        assert now == was + (more if was >= fx.AT else 0) and new[now] == blob[was], k
    with pytest.raises(AssertionError):
        fx.fix(new)
