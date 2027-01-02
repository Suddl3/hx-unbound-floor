"""The Helix Floor's Cortex-M4 modules in an emulator (unicorn), and the committed .bin files against their sources.

Each helix-floor/floor/test_*.py below is a plain script that asserts and prints one OK line; this runs them so CI
catches a change to a module (or its test) that the Floor build would only find on a unit. Needs unicorn (and Pillow
for the background store); the --check of the committed binaries needs zig (pip install ziglang) and is skipped
without it.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

FLOOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helix-floor", "floor")

EMULATOR = ["test_dsp_meter", "test_focus_emmc", "test_block_look", "test_block_icons", "test_emmc_art", "test_clk_stop", "test_tuner_trails", "test_screen_mirror", "test_unbound_info", "test_floor_look",
            "test_ir_filter", "test_settings", "test_settings_m4", "test_settings_tab", "test_bridge_port",
            "test_powercab_vol"]

HOST_SCRIPTS = [
    "test_arm_guards", "test_dsp_opt", "test_fe_pre", "test_ir_title", "test_live_bulk", "test_probe", "test_ram_art",
    "test_sharc_ramboot", "test_stage_splash", "test_stored_scenes",
]

# These files contain pytest tests rather than a script entry point. Run them in a child process so their imports use
# helix-floor/floor as the working directory, just like the standalone checks above.
PYTEST_MODULES = ["test_drawn", "test_draft_names", "test_pre_pedal", "test_screen_mirror_host", "test_snapshot_store", "test_title_row", "test_io_pictures",
                  "test_dsp_meter_notice"]
SLOW_PYTEST_MODULES = ["test_nam_layers", "test_nam_pedal"]

# These checks need files which cannot be committed. The firmware tests below document the exact inputs and skip when
# they are unavailable; test_look_header is the sole non-firmware exception because it needs the proprietary font file.
FIRMWARE_SCRIPTS = {
    "test_io_meter": ("HX_FLOOR_HXF",),
    "test_ir_title_knob": ("HX_FLOOR_ENTRY0",),
    "test_look_panel": ("HX_FLOOR_BUILT_HXF",),
    "test_look_panel_live": ("HX_FLOOR_BUILT_HXF",),
}
PAGE_IMAGE_SCRIPTS = ["test_look_boot"]          # run on the page's image before and after Look A's stage (below)
EXTERNAL_INPUTS = {
    "test_look_header": "needs LOOK_FONT pointing to Roboto-Bold.ttf",
}

# The NAM store's and NAM Full's checks: each has its own runner (python <test>.py in helix-floor/floor) and is run by
# hand. Most need the owner's stock firmware (HX_FLOOR_HXF) and skip their tests without it; some take many minutes.
HAND_RUN_SCRIPTS = [
    "test_afb", "test_fn6c_main", "test_fn_all_blocks", "test_fn_f0l_layers", "test_fn_f0l_trim",
    "test_fn_meter", "test_fn_pair_layout", "test_fn_release", "test_fn_six_models", "test_fn_slot192", "test_fn_variant_flags",
    "test_lite_build", "test_lite_feed", "test_lite_pool_wiring", "test_nam_title", "test_store_cmd",
    "test_store_contract", "test_store_emmc", "test_store_foreign_lite", "test_store_lite", "test_store_off",
    "test_store_tick", "test_store_versions",
    "test_cache_cases",                         # (no tests of its own: the name cache entries the readers' tests share)
    # the NAM amp list's, Look A's NAM rail / tabs and NAM in violet: each needs a built image (HX_FLOOR_BUILD,
    # HX_FLOOR_NAMRAIL, HX_FLOOR_NOTE, HX_FLOOR_TRIAL, BROWSE_IMAGE_HXF; see each file's head) and skips without it
    "test_amp_list", "test_amp_list_live", "test_amp_list_picker", "test_amp_list_wheel", "test_full_note",
    "test_list_again_image",                    # (HX_FLOOR_HXF and a built image, HX_VK_IMAGE)
    "test_nam_rail", "test_nam_number", "test_nam_violet",
    # the Version knob's (HX_FLOOR_HXF; the image's and the trial's HX_VK_IMAGE / HX_VK_TRIAL) and cb_log's
    "test_version_knob", "test_version_knob_v7", "test_version_knob_guard", "test_version_knob_v9", "test_version_knob_live", "test_version_knob_knob3",
    "test_version_knob_image", "test_version_knob_refs", "test_version_knob_notice",
    "test_version_knob_double",                 # (its image part AMPLIST_BROWSE_HXF)
    "test_cb_log_live",
    # Auto's: the marks in the preset (METRO_IMAGE_HXF), their follower (METRO_IMAGE_HXF, AUTO_FOLLOW_IMAGES), the list and the
    # Model knob on Auto (AMPLIST_BROWSE_HXF for their image parts), the Version knob's Auto position
    "test_auto_marks", "test_auto_follow", "test_auto_list", "test_auto_knob", "test_auto_version",
    "test_version_knob_types",                  # (every type on the Version knob: AMPLIST_BROWSE_HXF)
]

# The metronome's checks: pytest modules, run by hand in helix-floor/floor (python -m pytest -n 16 ...).
# Those that need the stock firmware (HX_FLOOR_HXF), an MNLFI image without the metronome (METRO_IMAGE_HXF) or the built images
# (METRO_STAGE_OUT) skip without them, naming what is missing.
METRONOME_MODULES = [
    "test_click_sounds", "test_m0_click", "test_m0_click_ctl", "test_metro_bank", "test_metro_boot", "test_metro_core",
    "test_metro_fs", "test_metro_m4", "test_metro_m4_ctl", "test_metro_mode", "test_metro_preset",
    "test_stage_metro",
]


# Browsing settings' checks and their rigs: pytest modules, run by hand in helix-floor/floor. They need the
# stock firmware (HX_FLOOR_HXF); those for a built image take BROWSE_IMAGE_HXF (the rigs) or BROWSE_BOOT_HXF (a page
# image, test_browse_boot).
BROWSE_MODULES = ["test_browse_boot", "test_browse_chain", "test_browse_columns", "test_browse_copy", "test_browse_core", "test_browse_draw",
                  "test_browse_draw_chain", "test_favorite_edit", "test_home_focus", "test_path_note", "test_browse_lock", "test_browse_picker", "test_browse_presets",
                  "test_browse_stock", "test_browse_wheel", "test_nam_follow", "test_stage_browse",
                  "test_interface", "test_look_ask", "test_names_screens", "test_pictures_setting"]


def run(*args, timeout=300):
    return subprocess.run([sys.executable, *args], cwd=FLOOR, capture_output=True, text=True, timeout=timeout)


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
    r = run("-m", "pytest", "-q", name + ".py", timeout=600)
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


@pytest.mark.firmware
def test_look_boot(tmp_path):
    """test_look_boot.py BASE BUILT: the page's SMNLFIV image from before Look A (fn_release_image's checked()) and the same
    with Look A put in by the build's own stage: its plain parts, which the script knows (no NAM_*, BROWSE=0). On a copy of the
    sources: the script compiles the parts into m4/, which other workers read."""
    pytest.importorskip("unicorn")
    sys.path.insert(0, FLOOR)
    import fn_release_image as RI
    try:
        live = RI.page_live(RI.FULL)
    except RI.Missing as e:
        pytest.skip(str(e))
    base, built = tmp_path / "base.l6ia", tmp_path / "built.l6ia"
    shutil.copyfile(RI.checked(), base)
    (tmp_path / "base.l6ia.live.json").write_text(json.dumps(live))
    env = {k: v for k, v in os.environ.items() if not k.startswith(RI.SHELL) and k != "HX_LIVE_JSON"}
    env["BROWSE"] = "0"
    top = os.path.dirname(os.path.dirname(FLOOR))
    for folder in ("tools", os.path.join("helix-floor", "floor"), os.path.join("helix-floor", "names")):
        shutil.copytree(os.path.join(top, folder), tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for args in (("stage_look.py", "--l6ia", base, built, "--live", f"{base}.live.json"), ("test_look_boot.py", base, built)):
        r = subprocess.run([sys.executable, *map(str, args)], cwd=tmp_path / "helix-floor" / "floor", env=env, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert r.stdout.rstrip().endswith("PASS")


def test_floor_scripts_are_classified():
    classified = set(EMULATOR) | {os.path.splitext(script)[0] for script in [
        "test_bg_store.py", "test_picture_store_doc.py", "test_store_input.py"
    ]} | set(HOST_SCRIPTS) | set(PYTEST_MODULES) | set(SLOW_PYTEST_MODULES) | set(FIRMWARE_SCRIPTS) | set(PAGE_IMAGE_SCRIPTS) | set(EXTERNAL_INPUTS) | \
        set(HAND_RUN_SCRIPTS) | set(METRONOME_MODULES) | set(BROWSE_MODULES)
    present = {
        os.path.splitext(name)[0]
        for name in os.listdir(FLOOR)
        if name.startswith("test_") and name.endswith(".py")
    }
    assert classified == present, f"unclassified: {sorted(present - classified)}; missing: {sorted(classified - present)}"


@pytest.mark.parametrize("module", ["dsp_meter.py", "focus_emmc.py", "block_look.py", "unbound_info.py", "ir_filter.py",
                                    "nam_store.py", "nam_afb.py", "settings.py", "nam_title.py", "path_note.py",
                                    "powercab_vol.py", "io_art.py"])
def test_committed_binary_matches_source(module):
    pytest.importorskip("ziglang")
    r = run(module, "--check")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


# The storeless pedal + meter + Look A layout (NAM_TABLES_SDRAM=1 without the captures store, measured PMNL+tables and
# PMNLV+tables) puts the editor info module last after segment 1, right below Look A's header module at 0x1008cd00:
# 404 bytes leave 4 there, and with live look (V: "blk" in the reply's "feat", 4 bytes) 408 leave 0. The page's builds
# put the module elsewhere (NAM Full: the tables' hole; without it, live look on: the reserve); their room is held by the
# build's own asserts, test_floor_web_build.py's test_live_look_fits and the worker's REFERENCE.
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
