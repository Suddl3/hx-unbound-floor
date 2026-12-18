"""A NAM block takes the Amp background (2026-12-07, found live in the link-bridge session A test): HX Edit Unbound's Floor
look files every NAM block under Amp (its catalog's Amp > NAM; focus_view.py NAM_ENGINES), but the Floor tools resolved
the NAM blocks' preset ids through the stock catalog, where their spare Helix.sym slots have no category (380, 572, 768)
or the wrong one (516: HelixStomp_AppDSPFlowInput, "input"), so a NAM block kept the default scene while every Line 6 amp
took the Amp one. Covers bg_store.resolve, a send's header (floor_emmc_art.build) and a look (floor_look.look)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_capture_set import NAM_PID, setup, opened  # noqa: E402,F401  (setup, floor: the fixtures)
from test_floor_manifest import LO, floor, fl  # noqa: E402,F401

import bg_store  # noqa: E402

N = 833                                         # art_map's preset ids on HX Edit 3.80's Helix.sym
SCENES = ["studio", "stage", "desert_dusk"]     # slots 0, 1, 2
ASSIGN = {"scenes": SCENES, "default": "studio", "category": {"Amp": "stage", "Input": "desert_dusk"}}
LINE6_AMP, REVERB = 100, 200


def stock(n=N):
    """The stock catalog as bg_store.categories() reads it: a Line 6 amp, a reverb, and the NAM blocks' spare slots."""
    syms = [f"HD2_Model{k}" for k in range(n)]
    if n == N:
        syms[380], syms[516], syms[572], syms[768] = ("HelixPlugin_AppDSPFlow1Input", "HelixStomp_AppDSPFlowInput",
                                                      "HD2_MikeFiller1", "HD2_MikeFiller6")
    return {LINE6_AMP: "amp", REVERB: "reverb", 516: "input"}, syms


def test_every_nam_block_takes_the_amp_scene():
    cats, syms = stock()
    _, slots = bg_store.resolve(ASSIGN, N, cats, syms)
    assert slots[LINE6_AMP] == 1 and slots[REVERB] == 0
    for pid in (380, 516, 572, 768):            # NAM A2 Lite, Lite 16, Lite 14, Pedal
        assert slots[pid] == 1, f"NAM block {pid} has the default scene, not Amp's"


def test_nam_blocks_follow_the_default_without_an_amp_rule():
    cats, syms = stock()
    _, slots = bg_store.resolve(dict(ASSIGN, category={}), N, cats, syms)
    assert {slots[pid] for pid in (380, 516, 572, 768)} == {0}


def test_a_preset_rule_names_the_nam_symbol():
    cats, syms = stock()
    _, slots = bg_store.resolve(dict(ASSIGN, preset={"HD2_AmpNAMLite": "desert_dusk"}), N, cats, syms)
    assert slots[380] == 2 and slots[516] == 1, "a rule for one NAM block wins over Amp's for that block only"


def test_the_editors_own_nam_id():
    """store_input's nam_pid (the first of nam.preset_ids) counts as a NAM block too."""
    cats, syms = stock(10)
    _, slots = bg_store.resolve(ASSIGN, 10, cats, syms, bg_store.nam_ids(9))
    assert slots[9] == 1 and slots[8] == 0


def test_a_send_writes_the_amp_scene_for_nam(tmp_path, monkeypatch):
    """floor_emmc_art.build (a send's header): set A's slot byte of each NAM block is Amp's."""
    from PIL import Image
    import art_map
    scenes = tmp_path / "scenes"
    scenes.mkdir()
    for k, name in enumerate(SCENES):
        Image.new("RGB", (bg_store.W, bg_store.H), (k * 60, 0, 0)).save(scenes / f"{name}.png")
    monkeypatch.setattr(art_map, "build", lambda: {"symbols": [None] * N, "ids": {}, "pictures": []})
    monkeypatch.setattr(bg_store, "categories", stock)
    hdr, pics, _, bgs = fl.fea.build(16, str(scenes), ASSIGN, None, cutout=True, nam=([], {}))
    slots = hdr[fl.BG_SLOTS:fl.BG_SLOTS + N]
    assert len(bgs) == 3 and slots[LINE6_AMP] == 1 and slots[REVERB] == 0
    assert [slots[pid] for pid in (380, 516, 572, 768)] == [1] * 4


def test_a_look_writes_the_amp_scene_for_nam(setup):
    """floor_look.look: the Amp scene reaches the NAM block's slot byte on the eMMC and in Focus View's RAM copy."""
    floor, inp, path, *_ = setup
    fl.send(inp({}), path, False)
    opened(floor)
    look = inp({})
    look["assign"] = dict(look["assign"], scenes=["studio"], default=None, category={"Amp": "studio"})
    fl.look(look, path)
    hdr = floor.sectors(fl.fea.STORE, fl.fea.HDR_SECTORS)
    assert hdr[fl.BG_SLOTS + NAM_PID] == 0, "the NAM block (the editor's preset id) takes Amp's scene"
    assert hdr[fl.BG_SLOTS + NAM_PID - 1] == 0xFF, "a block of no kind keeps the default (none)"
    assert floor.mem[fl.HDR - LO + fl.BG_SLOTS + NAM_PID] == 0, "Focus View's RAM copy: shows at the next paint"
