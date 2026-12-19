"""fn_hole.Hole, the allocator NAM Full's modules are placed by in the tables' hole (fullnam_route.fn_hole): take from the
start up, reserve from the top down, alignment, overlap and double placement refused, next_free / top / used / at."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "helix-floor/floor"))
import fn_hole  # noqa: E402


def test_take_back_to_back_and_aligned():
    h = fn_hole.Hole(0x1000, 0x1100)
    assert h.take("a", 6) == 0x1000
    assert h.next_free() == 0x1008                      # word aligned after a 6-byte module
    assert h.take("b", 4) == 0x1008
    assert h.take("c", 1, align=16) == 0x1010
    assert h.next_free() == 0x1014
    assert h.used() == [("a", 0x1000, 0x1006), ("b", 0x1008, 0x100C), ("c", 0x1010, 0x1011)]
    assert h.at("b") == 0x1008


def test_reserve_from_the_top_and_take_below_it():
    h = fn_hole.Hole(0x1000, 0x1100)
    assert h.reserve("filter", 0x40) == 0x10C0 and h.top() == 0x10C0
    assert h.reserve("info", 0x22) == 0x109C and h.top() == 0x109C     # (rounded down to a word)
    assert h.take("x", 0x9C) == 0x1000 and h.next_free() == 0x109C
    with pytest.raises(AssertionError, match="does not fit"):
        h.take("y", 1)
    assert [n for n, _, _ in h.used()] == ["x", "info", "filter"]      # address order


def test_overlap_refused_both_ways():
    h = fn_hole.Hole(0x1000, 0x1020)
    h.take("a", 0x18)
    with pytest.raises(AssertionError, match="overlaps"):
        h.reserve("b", 0x10)
    h2 = fn_hole.Hole(0x1000, 0x1020)
    h2.reserve("top", 0x18)
    with pytest.raises(AssertionError, match="does not fit"):
        h2.take("a", 0x10)


def test_double_placement_refused():
    h = fn_hole.Hole(0x1000, 0x1100)
    h.take("a", 4)
    with pytest.raises(AssertionError, match="placed twice"):
        h.take("a", 4)
    with pytest.raises(AssertionError, match="placed twice"):
        h.reserve("a", 4)


def test_no_end():
    h = fn_hole.Hole(0x1000)
    assert h.top() is None and h.take("a", 0x100000) == 0x1000 and h.next_free() == 0x101000
    with pytest.raises(AssertionError, match="no top"):
        h.reserve("b", 4)
    with pytest.raises(AssertionError):
        fn_hole.Hole(0x1002)                            # the start must be word aligned
    with pytest.raises(AssertionError):
        fn_hole.Hole(0x1000, 0xFFC)                     # and the end not below it


def test_the_metronome_keeps_its_place_when_a_part_before_it_grows():
    """Its module is compiled for its address: on a 4 KB boundary, the same one for sizes that end below it."""
    places = set()
    for size in (0x800, 0x828, 0xC00):
        h = fn_hole.Hole(0x10011000)
        h.take("afb", size)
        places.add(h.take("metro", 0x2000))
        assert h.take("stub", 44) == 0x10014000
    assert places == {0x10012000}
