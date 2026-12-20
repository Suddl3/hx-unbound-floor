"""Browsing settings: the firmware holds the panel back (a transfer to the editor, an update) while something waits in the
block picker or on the chain, in the emulator on the stock file and, with BROWSE_IMAGE_HXF, with Look A. Keys and knobs are
dropped then but ticks run: the highlight goes back to what is loaded, and nothing loads then or later. The same for presets
is in test_browse_presets.py, for the core alone in test_browse_core.py.
(-p no:faulthandler hides the "access violation" lines Windows shows while the emulator maps its memory.)"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
if not os.environ.get("HX_FLOOR_HXF"):
    pytest.skip("needs HX_FLOOR_HXF", allow_module_level=True)
import test_browse_core as core  # noqa: E402
import test_browse_stock as stock  # noqa: E402

picker = pytest.importorskip("test_browse_picker")
chain = pytest.importorskip("test_browse_chain")
DOWN, RIGHT = 9, 11
BLOCK = 1


def locked(rig, on):
    rig.mu.mem_write(core.PANEL_LOCK, bytes([on]))


@pytest.mark.parametrize("path", picker.IMAGES)
@pytest.mark.parametrize("mode", ["click", 500])
def test_picker(path, mode):
    rig = picker.Picking(path)
    rig.assign(BLOCK, *picker.PLAIN)
    rig.set(mode)
    rig.open(BLOCK)
    at, model = rig.cursor(), rig.desc(BLOCK)
    rig.loads()
    rig.press(DOWN)
    assert rig.waiting() is not None and rig.cursor() != at
    rig.tick(49 if mode == 500 else 1)                              # (the next tick would load)
    locked(rig, 1)
    rig.tick()
    assert rig.waiting() is None and rig.cursor() == at and rig.marks()[0] == 0
    rig.tick(60)
    locked(rig, 0)
    rig.tick(60)
    assert rig.loads() == [] and rig.desc(BLOCK) == model


@pytest.mark.parametrize("path", stock.images())
@pytest.mark.parametrize("mode", ["click", 500])
def test_chain(path, mode):
    rig = chain.Chain(path)
    rig.set(mode).on()
    was = rig.selected()
    rig.press(RIGHT)
    assert rig.waiting() is not None and rig.highlight() is not None
    rig.tick(49 if mode == 500 else 1)
    locked(rig, 1)
    rig.tick()
    assert rig.waiting() is None and rig.highlight() is None and rig.redraws[-1][0] == 0
    rig.tick(60)
    locked(rig, 0)
    rig.tick(60)
    assert rig.selects() == [] and rig.selected() == was
