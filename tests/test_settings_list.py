"""helix-floor/docs/settings_list.json, the list of the Floor's Global Settings (docs/GLOBAL_SETTINGS.md shows it).

Without firmware: every setting is there once with how it is known, our IDs are the ones settings.py claims, and the
document's tables say what the list says. With the stock Floor 3.80.0 file (HX_FLOOR_HXF, marker `firmware`): labels,
types, ranges, defaults, value words and menu places are what the stock code gives.
"""
import copy
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "helix-floor" / "scripts"))
import settings_list as sl  # noqa: E402


@pytest.fixture(scope="module")
def m():
    return sl.load()


def test_list(m):
    assert sl.problems(m) == []


def test_document_shows_the_list(m):
    assert sl.doc_problems(m) == []


def test_a_changed_list_is_noticed(m):
    other = copy.deepcopy(m)
    row = next(r for r in other["settings"] if r["id"] == 58)
    row["ours"]["key"] = "something.else"
    del other["settings"][0]
    bad = sl.problems(other)
    assert any("ID 58" in b for b in bad) and any("not in the list: [0]" in b for b in bad)
    assert sl.doc_problems(other)


def test_freed_ids_are_not_ours(m):
    """61, 74, 118, 119 and 122 held settings before the pack words: the list marks them freed (with the setting's
    key), never ours again and never spare."""
    other = copy.deepcopy(m)
    row = next(r for r in other["settings"] if r["id"] == 61)
    assert row["freed"] == "ir_filter.enabled" and "ours" not in row and not row.get("spare")
    row["ours"] = {"key": "ir_filter.enabled", "label": "IR/NAM Slot Filter"}
    other["settings"][[r["id"] for r in other["settings"]].index(74)]["freed"] = "dsp_meter.paths"
    bad = sl.problems(other)
    assert any(b.startswith("ID 61: settings were stored here") for b in bad)
    assert any(b.startswith("ID 74: settings were stored here") for b in bad)


@pytest.mark.firmware
def test_stock_file(m):
    hxf = os.environ.get("HX_FLOOR_HXF")
    if not hxf:
        pytest.skip("HX_FLOOR_HXF is not set")
    assert sl.stock_problems(m, hxf) == []
