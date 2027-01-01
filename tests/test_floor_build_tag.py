"""--tag (helix-floor/docs/BUILD_TAG.md): stage_build_tag rewrites Entry 0's two version strings, the boot screen's
grey "Firmware" label and Global Settings' "Firmware Version %01d.%02d.%01d%c", so the unit shows which build is
installed.

The tag-rule tests need no firmware. The rest use the stock Floor 3.80.0 file (not in the repo: point HX_FLOOR_HXF at
Helix_Floor_v3.80.0_0x7d01f5efb.hxf) and check that only the two strings change, with the stage's own checks.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
TOOLS = ROOT / "tools"
sys.path.insert(0, str(FLOOR))
sys.path.insert(0, str(TOOLS))
import stage_build_tag as bt  # noqa: E402
import stage_main as sm  # noqa: E402


@pytest.mark.parametrize("tag", ["GK33", "PM1", "HU2.b", "A", "123456789", "X+Y_Z-1"])
def test_tag_ok(tag):
    bt.check_tag(tag)


@pytest.mark.parametrize("tag", ["", "1234567890", "GK/3", "Ä", "a\0b"])
def test_tag_refused(tag):
    with pytest.raises(AssertionError):
        bt.check_tag(tag)


@pytest.fixture(scope="module")
def stock_e0(tmp_path_factory):
    hxf = os.environ.get("HX_FLOOR_HXF")
    if not hxf or not Path(hxf).is_file():
        pytest.skip("HX_FLOOR_HXF not set")
    import patch_amp as pa
    l6 = tmp_path_factory.mktemp("tag") / "stock.l6ia"
    subprocess.run([sys.executable, str(TOOLS / "hxf.py"), "unpack", hxf, str(l6)], check=True, capture_output=True)
    data, _ = pa.load_l6ia_from_any(str(l6))
    return pa.get_entry_swapped(data, bt.E_MAIN)


def test_stock_strings_rewritten(stock_e0):
    new, fmt = bt.apply(stock_e0, "GK33")        # (apply checks: stock bytes, one reference each, nothing else changed)
    assert fmt == b"GK33 Firmware %01d.%02d.%01d%c"
    im = sm.Image(new)
    boot_va, boot_stock, _ = bt.BOOT
    set_va, set_stock, _ = bt.SETTINGS
    assert im.rd(boot_va, len(boot_stock)) == b"GK33".ljust(len(boot_stock), b"\0")
    assert im.rd(set_va, len(set_stock)) == fmt.ljust(len(set_stock), b"\0")
    assert im.rd(*bt.HASH[:1], len(bt.HASH[1])) == bt.HASH[1]       # the build hash stays
    diff = sum(1 for a, b in zip(stock_e0, new) if a != b)
    assert 0 < diff <= len(boot_stock) + len(set_stock)


def test_twice_refused(stock_e0):
    new, _ = bt.apply(stock_e0, "GK33")
    with pytest.raises(AssertionError):          # the strings are no longer stock
        bt.apply(new, "GK34")
