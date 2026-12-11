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

EMULATOR = ["test_dsp_meter", "test_focus_emmc", "test_block_icons", "test_emmc_art", "test_clk_stop", "test_screen_mirror", "test_unbound_info", "test_floor_look",
            "test_ir_filter"]

HOST_SCRIPTS = [
    "test_arm_guards", "test_dsp_opt", "test_fe_pre", "test_ir_title", "test_live_bulk", "test_probe", "test_ram_art",
    "test_sharc_ramboot", "test_stage_splash", "test_stored_scenes",
]

# These files contain pytest tests rather than a script entry point. Run them in a child process so their imports use
# helix-floor/floor as the working directory, just like the standalone checks above.
PYTEST_MODULES = ["test_draft_names", "test_screen_mirror_host"]
SLOW_PYTEST_MODULES = ["test_nam_layers", "test_nam_pedal"]

# These checks need files which cannot be committed. The firmware tests below document the exact inputs and skip when
# they are unavailable; test_look_header is the sole non-firmware exception because it needs the proprietary font file.
FIRMWARE_SCRIPTS = {
    "test_io_meter": ("HX_FLOOR_HXF",),
    "test_ir_title_knob": ("HX_FLOOR_ENTRY0",),
    "test_look_boot": ("HX_FLOOR_HXF", "HX_FLOOR_BUILT_HXF"),
    "test_look_panel": ("HX_FLOOR_BUILT_HXF",),
    "test_look_panel_live": ("HX_FLOOR_BUILT_HXF",),
}
EXTERNAL_INPUTS = {
    "test_look_header": "needs LOOK_FONT pointing to Roboto-Bold.ttf",
}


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


@pytest.mark.parametrize("name", HOST_SCRIPTS)
def test_host_script(name):
    r = run(name + ".py")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


@pytest.mark.parametrize("name", PYTEST_MODULES)
def test_floor_pytest_module(name):
    r = run("-m", "pytest", "-q", name + ".py")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


@pytest.mark.slow
@pytest.mark.parametrize("name", SLOW_PYTEST_MODULES)
def test_floor_slow_pytest_module(name):
    r = run("-m", "pytest", "-q", name + ".py")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


@pytest.mark.firmware
@pytest.mark.parametrize("name,variables", FIRMWARE_SCRIPTS.items())
def test_firmware_script(name, variables):
    if not os.environ.get("HX_FLOOR_HXF"):
        pytest.skip("set HX_FLOOR_HXF to the owner's stock Floor firmware")
    missing = [variable for variable in variables if not os.environ.get(variable)]
    if missing:
        pytest.skip("set " + ", ".join(missing))
    r = run(name + ".py", *(os.environ[variable] for variable in variables))
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


def test_floor_scripts_are_classified():
    classified = set(EMULATOR) | {os.path.splitext(script)[0] for script in [
        "test_bg_store.py", "test_picture_store_doc.py", "test_store_input.py"
    ]} | set(HOST_SCRIPTS) | set(PYTEST_MODULES) | set(SLOW_PYTEST_MODULES) | set(FIRMWARE_SCRIPTS) | set(EXTERNAL_INPUTS)
    present = {
        os.path.splitext(name)[0]
        for name in os.listdir(FLOOR)
        if name.startswith("test_") and name.endswith(".py")
    }
    assert classified == present, f"unclassified: {sorted(present - classified)}; missing: {sorted(classified - present)}"


@pytest.mark.parametrize("module", ["dsp_meter.py", "focus_emmc.py", "unbound_info.py", "ir_filter.py"])
def test_committed_binary_matches_source(module):
    pytest.importorskip("ziglang")
    r = run(module, "--check")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


# The pedal + meter + Look A mixes leave little room after segment 1: Look A's header module is at 0x1008cd00. Before the
# identify query (2026-12) those mixes had 52 bytes free there; the query took 44 (48 with the names list). The editor
# info module (code and table) may not grow past this without measuring those mixes again (builder mixes PML..SPMNL).
INFO_MODULE_MAX = 404
LOOK_A_ENV = {"NAM_PAIR": "1", "NAM_SCREEN_MIRROR": "1", "NAM_CLK_STOP": "1", "NAM_PEDAL": "1", "NAM_LAYERS": "1",
              "NAM_DSP_METER": "1", "NAM_FOCUS_VIEW": "1", "NAM_EMMC_ART": "1", "NAM_NAMES": "/work/names.csv"}


def test_info_module_fits_before_look_a():
    sys.path.insert(0, FLOOR)
    import unbound_info
    blocks = [(380, 3250), (381, 3250), (382, 3250), (383, 3250)]
    got = len(unbound_info.build(0x10080000, blocks, None, LOOK_A_ENV))
    assert got <= INFO_MODULE_MAX, f"the info module is {got} bytes: measure the P+M+L builder mixes (Look A) again"
