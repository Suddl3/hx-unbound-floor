"""The Helix Floor's Cortex-M4 modules in an emulator (unicorn), and the committed .bin files against their sources.

Each helix-floor/floor/test_*.py below is a plain script that asserts and prints one OK line; this runs them so CI
catches a change to a module (or its test) that the Floor build would only find on a unit. Needs unicorn (and Pillow
for the background store); the --check of the committed binaries needs zig (pip install ziglang) and is skipped
without it.
"""
import os
import subprocess
import sys

import pytest

FLOOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helix-floor", "floor")

EMULATOR = ["test_dsp_meter", "test_focus_emmc", "test_block_look", "test_block_icons", "test_emmc_art", "test_clk_stop", "test_screen_mirror", "test_unbound_info", "test_floor_look",
            "test_ir_filter", "test_settings", "test_settings_m4", "test_settings_tab", "test_bridge_port",
            "test_powercab_vol"]


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=FLOOR, capture_output=True, text=True, timeout=300)


@pytest.mark.parametrize("name", EMULATOR)
def test_emulator_script(name):
    pytest.importorskip("unicorn")
    r = run(name + ".py")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


@pytest.mark.parametrize("script", ["test_bg_store.py", "test_picture_store_doc.py", "test_store_input.py"])
def test_background_store(script):
    pytest.importorskip("PIL")
    r = run(script)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


@pytest.mark.parametrize("module", ["dsp_meter.py", "focus_emmc.py", "block_look.py", "unbound_info.py", "ir_filter.py",
                                    "nam_store.py", "nam_afb.py", "settings.py", "nam_title.py", "powercab_vol.py"])
def test_committed_binary_matches_source(module):
    pytest.importorskip("ziglang")
    r = run(module, "--check")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


# The storeless pedal + meter + Look A layout (NAM_TABLES_SDRAM=1 without the captures store, measured PMNL+tables and
# PMNLV+tables) puts the editor info module last after segment 1, right below Look A's header module at 0x1008cd00:
# 404 bytes leave 4 there, and with live look (V: "blk" in the reply's "feat", 4 bytes) 408 leave 0. The builder's
# mixes carry the store, which puts the module in the tables' hole; their room is held by the build's own asserts,
# test_floor_web_build.py's test_live_look_fits_with_the_store and the worker's REFERENCE.
INFO_MODULE_MAX = 404
INFO_MODULE_MAX_LIVE = 408
LOOK_A_ENV = {"NAM_PAIR": "1", "NAM_SCREEN_MIRROR": "1", "NAM_CLK_STOP": "1", "NAM_PEDAL": "1", "NAM_LAYERS": "1",
              "NAM_DSP_METER": "1", "NAM_FOCUS_VIEW": "1", "NAM_EMMC_ART": "1", "NAM_NAMES": "/work/names.csv"}


@pytest.mark.parametrize("live", [False, True])
def test_info_module_fits_before_look_a(live):
    sys.path.insert(0, FLOOR)
    import unbound_info
    blocks = [(380, 3250), (381, 3250), (382, 3250), (383, 3250)]
    env = dict(LOOK_A_ENV, NAM_BLOCK_LOOK="1") if live else LOOK_A_ENV
    most = INFO_MODULE_MAX_LIVE if live else INFO_MODULE_MAX
    got = len(unbound_info.build(0x10080000, blocks, None, env))
    assert got <= most, f"the info module is {got} bytes: measure PMNL+tables and PMNLV+tables (Look A) again"
