#!/usr/bin/env python3
"""Personal build, 2 NAM blocks per DSP: Helix Floor 3.80.0 with NAM A2 Lite on test2c's layout
(DESIGN_2NAM.md). PC only, never shared.

Stages (as build_floor.py, with):
  1. stage_slots2  Entry 5: each DSP's 3rd big slot -> normal size; Entry 2: heaps a, b shrunk to match
  2. stage_model   NAM_KERNEL=nam_floor4: the instance sizes and SDRAM (0x5800) of the 2-slot kernel
  3. stage_kernel  NAM_KERNEL=nam_floor4: weights streamed on EP DMA channel 1 (KernelCheck first)
  4. stage_main    NAM_MAX_BLOCKS=16: no block cap (all 16 slots stay), max 2 big-slot blocks per DSP

usage: build_floor2.py <stock Helix_Floor_v3.80.0_0x7d01f5efb.hxf> [-o out.hxf]

--full = the FN6c image: NAM A2 Full beside NAM A2 Lite on path 1 (the Full on DSP 0's F0L state, route B), the Full's
tone knobs and Polarity, the flood ride-out, no host POKE (DSP 0) and the captures store (DSP 1's model_base, ARM 0x13,
the store core with the write gate, AFB). The kernel under FN6C_KERNEL_ENV (FN6C_KERNEL_NAMES on, FN6b's layout), then
the images step (fn6a_images, fn6c_images: image F from this build's staged Entry 2, image L, the chains, the Blob 0
append, each a clean stage; their Lite kernels in FN_LITE_LAYOUT, PAIR + NOSENT, but the Full-only fallback's, each family
with its own kernel switches, FN_IMAGE_L_FLAGS / FN_F0L_FLAGS), the models
step, stage_main under the profile's full_build_env (FN6C_ENV: the release's;
NAM_TABLES_SDRAM=1 in it: the model tables in SDRAM,
FN's modules beside the cave hole they leave; stage_full.check_mix), the ARM checks, part R, the lock with NAM_AFB in the
environment (HOLD), stage_full.fn6c_apply_l6ia (the ARM modules in the tables' hole, the boot hook, the FN6c info module)
and fn6c_checks (the image's own consistency: no reference image). Output Helix_Floor_v3.80.0_NAM_FN6C.hxf, stages in
build/FN6C; companions <out>.fn6c.json == <out>.fn2.json (VARIANT "FN6c") and "VARIANT": "FN6c" in <out>.live.json.
The release build reads the stock .hxf only: no earlier image and no capture (test_fn_release.py's
test_build_needs_only_stock). Its Full table is blank (nam_full_floor.builtin_weights: every weight 0.0): the Full is
silent until the store pushes a capture.

One process (any build): every stage, images step and check runs in this Python process, each that needs fresh module
state in its own module graph and environment (fn_run.stage: a clean stage), so the build runs where no process can be
started (the web builder's Pyodide). main() leaves the caller's environment, sys.stdout and sys.path as it found them.
Only --check starts processes (zig). Without capstone (Pyodide) the capstone self-checks (the ARM modules' disassembly
compares, test_arm_guards.py, test_ir_title.py) are skipped; the bytes do not depend on them.

--full's simulator check (image L's KernelCheck in the fn6a images step, about two minutes): skipped with --no-check or
with NAM_DIAG set in the caller's environment (as the web builder sets it, as for the Lite kernel's KernelCheck in
stage_kernel); a --mix build sets it (MIX_BASE_ENV).
--meter (a TEST image, never in the builder's REFERENCE; off, every build is unchanged): the cycles meter, each NAM
block plays meter frames instead of audio (no KernelCheck). Alone it is the meter kernel (nam_floor5m) in the personal
build; with --mix it is that mix's build with the meter kernel, or, in a mix with F or with --full, the cycles meter
(fn_meter.py) in NAM Full's Lite-kind code (image L and F0L 13 / 14: every item stays at the release's address, two
CALLs replace one instruction each and the stubs sit in spare words). A --mix meter image is named *_METER.hxf.
--check (--full): also reassemble the ARM modules' sources (nam_store.py / nam_afb.py / unbound_info.py --check, zig, in
child processes) and compare them with the committed m4 binaries the build uses.

NAM_STAGE_DIR (any build): the stage directory instead of the flag's build/<NAME> (regression rebuilds with -o into
scratch never touch build/FN6C).

FN6C_SWITCHES, the profile's variables (fn_profile.OWNED) and the strays FN6C_STRAYS (FN6A_PINS_CHILD, which turns
every FN6c switch off in nam_full2_floor, fn6c_images' test variables, NAM_FULL_RAW_DIR, which would point nam_afb's
run tables at another generator, and FN_IMAGE_L_SLOT, image L's slot size for the stages): every build removes them
from its environment before the first stage runs, but a --mix with C keeps the store's two, MIX_STORE
(NAM_STORE_CMD, NAM_STORE_EMMC: stage_store, the store without NAM Full) and then sets the store's profile
(store_mix_env, below); --full sets exactly its own: full_switches(), fn_profile.switches() and FN_IMAGE_L_SLOT
(image_l_slot()). A build without --mix and without --full whose environment has NAM_TABLES_SDRAM=1 and
NAM_STORE_CMD=1 (the builder's environment, given by the caller) keeps the store's variables as given, MIX_STORE and
STORE_CALLER (stage_store asserts they are a store build's); without those two it has no store. --fn6c is an unknown
flag: refused.
SRC_MD5 records that generator (FN6C_RAW: nam_full_raw.py and what its value map imports). Every build asserts
stage_kernel printed no "FN6c:" line, except --full, which asserts exactly one with exactly its DSP switches.

NAM_FULL_A2 (--full, debug and comparison builds only): the absolute path of an A2 8-channel Full .nam capture built in
as the Full's table instead of the blank one (nam_full_floor.a2_nam_path); the capture is not in the repository, and
every clean stage keeps the variable. Unset: the release's blank table.

NAM_FN_OVERLAY (--full): a local folder with the debug parts (fn_overlay.py), and the profile (fn_profile). Unset: the
release (NAM_RELEASE=1; no store debug op, nc_feat FEAT_EMMC | FEAT_AFB; ARM_WRITES answers), no reader and no
reference checks. Set: the debug twin (NAM_STORE_DEBUG=1, NAM_FN_TEST_MODELS=1); the kernel's reader runs come from
the folder and its fn6c_reference.py runs the reference checks after fn6c_checks. Both profiles: NAM_LITE_POOL=1,
NAM_STORE_LITE=1 (the Lite captures in the store: image L and F0L 13 / 14 read their capture from the Lite pool; the
images steps' clean stages keep the variable, images_stage_env, and say how they built, pool_arrived; fn6c_checks
finds the profile's n_chk words in Entry 5's Lite images). NAM_FN_FULL_ONLY=1: neither (the Full-only bytes, the fallback).
Both profiles keep the screen mirror and
the lock's UNLOCK word, 0 in the image (unlock_check).

Every --mix with C carries the lite store (stage_store) and is built with the profile's variables (store_mix_env,
set after the removal above): fn_profile.switches() (the release: NAM_RELEASE=1, NAM_STORE_LITE=1, NAM_LITE_POOL=1) and
NAM_STORE_TITLE=1, the same in every family. NAM_LITE_POOL=1: the kernel in Entry 2 reads the Lite captures from the
Lite pool (the A2 Lite; with P the Pedal and the Lite 16 / Lite 14 blocks too), and stage_kernel asserts that it differs
from the same build's IR-slot kernel in n_chk's two instructions only. With NAM_FN_OVERLAY set in the shell, a single
--mix with C is that mix's debug twin, selected as NAM Full's: NAM_STORE_DEBUG=1 (the store's debug ops, "store_debug"
in the 0x4f table) and no NAM_RELEASE; its default output name ends _DEBUG, and an -o name without _DEBUG is refused
(the twin never takes a release's file name). The folder is only the selector here (the
Lite kernel has no debug parts). --mix all / A,B,... and every mix with F are the page's builds: the overlay never
reaches them.

NAM_DSP_OPT=1 with --full (the Full-only mix): stage_dsp_opt runs on the s4 FN's checks read (its md5, printed after them, is
asserted first) and checks its output against that input in memory. --keep-preopt (the tests) also keeps the input beside
the output as <s4>.preopt (stage_dsp_opt.PREOPT); without it no second copy of s4 is made (the web builder's memory).

NAM_FN6B: --full sets it itself, and asserts fullnam_cost.LITES_WITH_FULL == 1 and exactly one "FN6b:" line from
stage_main (_lwf_pin). Every other build removes it from its environment before the first stage runs (and says so), so
none can build with LITES_WITH_FULL 1.

--mix <letters> = the web builder's build of that mix (floor-web/floor-worker.js; its REFERENCE MD5 is this file): one
letter per option, in the order SPMNLCFIV (S boot screen, P NAM Pedal and Lite blocks, M DSP meter and Focus View, N
real-gear names, L the new screens / Look A, C the NAM capture store (a preview), F NAM Full, I IR/NAM filter, V live
look: the second editor port and per-block looks; `none` = no option). The build's environment
is the worker's
(MIX_*: every NAM_*, LOOK_* and FN6* variable from the shell is removed but MIX_KEEP's): BASE_ENV, each option's
variables, the faster DSP code (NAM_DSP_OPT=1), the boot screen (NAM_SPLASH) with S. F builds the --full image in that
environment (NAM Full replaces four base settings, MIX_FULL_DROPS; the faster DSP code runs on its final image); L adds
Look A (stage_look.py, before packing, in the worker's environment). F builds NAM Full with every NAM block
(fn1_arm_facts.FN_ALL_BLOCKS: NAM Pedal, NAM Lite 16 and NAM Lite 14 beside NAM Full's own), so P with F is
refused: F already includes P's blocks, and C with F: NAM Full already has the store. Refused as the page refuses
them: P with F, C with F, L or V without M, and without the store L, P and I with N or V (needs_store: Look A does not
fit). Every mix has the model tables in SDRAM; C and F add the captures store (MIX_STORE; C: stage_store, F: NAM Full's).
A mix with neither has no store: its NAM blocks play captures from User IR slots, and its info module, IR filter and
settings module go in the seg0 cave or after segment 1 (the reserve above Look A's place for the settings module).
Every mix has the metronome (stage_metro.py) and browsing settings (stage_browse.py: presets, models and chain blocks can
load after a delay or on a press), both off until they are switched on at the Floor. METRONOME=0 or BROWSE=0 builds the
mix without that one, to compare with (the default name ends in _NOMETRO / _NOBROWSE); another build refuses them.
Every mix also has the Powercab volume (powercab_vol.py: linked Powercab cabs follow an EXP input), off until a cab's
source is set at the Floor. NAM_PC_VOLUME=0 builds the mix without it (the name ends in _NOPCVOL).
Every mix has a fault of the stock stereo 3-Band Comp fixed (stage_3band_fix.py: Lo X Freq reaches the left side too).
NAM_3BAND_FIX=0 builds the mix with the block as in stock (the name ends in _NO3BANDFIX).
Every mix has a fault of the stock stereo Horizon Drive fixed (stage_hdrive_fix.py: Gate Range reaches the left side too).
NAM_HDRIVE_FIX=0 builds the mix with the block as in stock (the name ends in _NOHDRIVEFIX).
K adds the Sidechain blocks (stage_sidechain.py, docs/SIDECHAIN.md): 38 blocks that listen to another input.
Every mix with NAM Full and the new screens (nam_features: F and L) also has the NAM features, NAM_FEATURES: the NAM
amp list (amp_list.py), "Used by NAM Full" (full_note.py), NAM in violet (Look A's violet parts) and the version knob
(version_knob.py). Any of them =0 in the shell builds such a mix without it and what needs it (nam_features_off), to
compare with; =1 on a mix without F and L is refused (NAM_FEATURES_NEED), and so is any of them =1 without --mix.
The web builder runs this same command for a NAM Full mix. Default output build/Helix_Floor_v3.80.0_UNBOUND_<mix>.hxf.
--mix all (every mix the page builds) or --mix A,B,...: each built as above in a clean stage, into the -o folder
(default build/mixes); prints the worker's REFERENCE table for them (all: the whole table, ready to paste).
"""
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS  # noqa: E402
import build_floor as bf  # noqa: E402
import fn_overlay  # noqa: E402
import fn_profile  # noqa: E402
import nam_cost  # noqa: E402

ROOT = bf.ROOT
FN2_ENV = {"NAM_FULL": "1", "NAM_DSP_COST": "4000", "NAM_DISPLAY": "NAM A2 Full"}   # the Full block on both paths
FN3_ENV = dict(FN2_ENV, NAM_DSP_COST="100", NAM_FULL_COST="1")   # the endpoint's real cost + PRE (fullnam_cost.py)
# The kernel module (NAM_KERNEL for stage_model / stage_kernel): the one switch point for the DSP 0 endpoint. The
# FN*_KERNEL_ENV chain selects that endpoint's text (fn2_ep), read when nam_full2_floor is imported.
FN3_KERNEL = "nam_full2_floor"
FN3_KERNEL_ENV = {"NAM_EP_KNOBS": "1"}   # fn2_ep: the knobs endpoint (EP0_TEXT_FN3)
FN4_KERNEL_ENV = {"NAM_EP_AUTOLAT": "1"}   # fn2_ep: the automatic-latency endpoint (EP0_TEXT_FN4), the knobs included
FN5_KERNEL_ENV = dict(FN4_KERNEL_ENV, NAM_EP_FIXB="1")   # fn2_ep: that endpoint + fix B (EP0_TEXT_FN5)
FN6A_KERNEL_ENV = dict(FN5_KERNEL_ENV, NAM_FN6A="1")     # nam_full2_floor: the island composition (fn6a_island)
# stage_main's / stage_full's settings: the endpoint's without the main row's cost / display, + NAM_FN6A, + the model
# tables in SDRAM (NAM Full needs them there: stage_full.check_mix)
FN6A_ENV = dict({k: v for k, v in FN3_ENV.items() if k not in ("NAM_DSP_COST", "NAM_DISPLAY")}, NAM_FN6A="1",
                NAM_TABLES_SDRAM="1")
FN6A_IDS = {"lite": 380, "full": 383, "engine": 517}
FN6B_KERNEL_ENV = dict(FN6A_KERNEL_ENV, NAM_FN6B="1")     # nam_full2_floor: fn6b_island.compose (route B)
FN6B_ENV = dict(FN6A_ENV, NAM_FN6B="1")                   # stage_main / fullnam_cost: LITES_WITH_FULL 1
FN6C_OUT = "Helix_Floor_v3.80.0_NAM_FN6C.hxf"            # --full: FN6c (tone knobs, flood ride-out, captures store)
FULL_FLAG = "--full"
# The switches (= stage_full.FN6C_SWITCHES, asserted in the checks) and the five the kernel reads
# (nam_full2_floor.FN6C_SWITCHES' names -> their variables; NAM_AFB is read by the kernel and by the ARM modules).
# NAM_STORE_DEBUG and NAM_STORE_LITE are the profile's (fn_profile): NAM_STORE_DEBUG in the debug twin only, NAM_STORE_LITE
# in both unless NAM_FN_FULL_ONLY=1 (the Full-only fallback) (full_switches)
FN6C_SWITCHES = ("NAM_FN6C", "NAM_NO_POKE", "NAM_TONE", "NAM_FLOOD_RIDE", "NAM_POLARITY", "NAM_AFB",
                 "NAM_STORE_CMD", "NAM_STORE_EMMC", "NAM_STORE_DEBUG", "NAM_STORE_TITLE", "NAM_STORE_LITE")
FN6C_DSP = {"no_poke": "NAM_NO_POKE", "tone": "NAM_TONE", "flood_ride": "NAM_FLOOD_RIDE", "polarity": "NAM_POLARITY",
            "afb": "NAM_AFB"}
FN6C_KERNEL_NAMES = ("NAM_FN6C",) + tuple(FN6C_DSP.values())
FN6C_STRAYS = ("FN6A_PINS_CHILD", "FN6C_IMAGES_CHILD", "FN6C_I_STAGE",   # never from the shell (see the docstring)
               "NAM_FULL_RAW_DIR",   # nam_afb's run tables: this folder's generator (nam_full_raw) only
               "FN_IMAGE_L_SLOT")    # fn6a_island.IMAGE_L_SLOT_ENV: --full sets it from its profile (image_l_slot)
FN6C_RAW = ("nam_full_raw.py", "a2_ref.py", "nam_full_floor.py",
            "fn1_layout.py")                     # nam_afb.tables()' generator (nam_full_raw) and what its value map imports
FN6C_BUILDS = {   # flag: (VARIANT, default output, stage dir)
    "--full": ("FN6c", FN6C_OUT, "FN6C"),
}


def full_switches(env=None):
    """The FN6c switches --full turns on in the profile env selects (fn_profile: os.environ by default): every one but
    those the profile owns, and of those the ones it sets (NAM_STORE_DEBUG in the debug twin only)."""
    prof = fn_profile.switches(env)
    return tuple(k for k in FN6C_SWITCHES if k not in fn_profile.OWNED or prof.get(k) == "1")


def full_build_env(env=None):
    """--full's stages / checks / lock environment in that profile: FN6B_ENV, the switches on and the profile's
    variables (FN6C_ENV: the release's; the kernel's part is FN6C_KERNEL_ENV)."""
    e = dict(FN6B_ENV)
    e.update({k: "1" for k in full_switches(env)})
    e.update(fn_profile.switches(env))
    return e


FN6C_KERNEL_ENV = dict(FN6B_KERNEL_ENV, **{k: "1" for k in FN6C_KERNEL_NAMES})   # --full's kernel (both profiles)
FN6C_ENV = full_build_env({})                                                      # the release's stages / checks / lock
# The Full-only mix (confirmed by the user): --full (NAM Full beside the Lite: NAM_TABLES_SDRAM, the FN switches, the editor info
# module in the tables' hole) with these ARM options and the faster DSP code (NAM_DSP_OPT: stage_dsp_opt on the final s4,
# as every web builder mix runs it) in the caller's environment, then stage_look.py (Look A: the meter lands at
# its prebuilt place, dm_cfg 0x1001FB34). The release: NAM_FN_OVERLAY unset; the debug twin: set, with the blank table
# (NAM_FULL_A2 unset). One definition for the builder, the image set and the tests; "{NAMES_CSV}" is the repo's
# names/real_names.csv (store_env).
STORE_MIX = {"NAM_SCREEN_MIRROR": "1", "NAM_DSP_METER": "1", "NAM_FOCUS_VIEW": "1", "NAM_EMMC_ART": "1",
           "NAM_NAMES": "{NAMES_CSV}", "NAM_CLK_STOP": "1", "NAM_TUNER_TRAILS": "1", "NAM_IR_FILTER": "1",
           "NAM_DSP_OPT": "1"}
NAMES_TOKEN = "{NAMES_CSV}"


def store_env(names_csv=None):
    """STORE_MIX with NAMES_TOKEN made names_csv (default: this tree's names/real_names.csv; an absolute path, / separated):
    the one place it is resolved (test_fn_release and the local image-set script ask here)."""
    names = names_csv or os.path.normpath(os.path.join(HERE, "..", "names", "real_names.csv"))
    return {k: v.replace(NAMES_TOKEN, names.replace("\\", "/")) for k, v in STORE_MIX.items()}


if __name__ == "__main__" and sys.argv[1:2] == ["--store-env"]:     # (the Full-only mix as json, for tools that do not import)
    import json
    print(json.dumps(store_env(sys.argv[2] if len(sys.argv) > 2 else None)))
    sys.exit(0)

# --mix: the web builder's mixes (floor-worker.js's BASE_ENV, TOGGLE_ENV and FULL_DROPS; tests/test_floor_web_build.py's
# test_full_mix_env holds them equal), the letters in mixOf's order. The options STORE_MIX also has (the screen mirror, the
# clock-stop fix, the tuner trails fix, the DSP meter and Focus View, the pictures, the names, the faster DSP code) take their values from it:
# STORE_MIX is the one definition: the Full-only mix is the page's MNLFI (test_full_mix_is_the_store_mix).
MIX_LETTERS = "SPMNLCFIVK"
_STORE_ENV = store_env()
# Every mix has the model tables in SDRAM. C (the NAM capture store, a preview) and F (NAM Full, which needs it) add the
# captures store in the hole they leave (NAM Full: after the lock, stage_full; C: stage_store, with the feed host in
# place of AFB), with the store's switches MIX_STORE; C also has store_mix_env's (mix_env). A mix with neither plays
# its captures from User IR slots.
MIX_STORE = ("NAM_STORE_CMD", "NAM_STORE_EMMC")
MIX_BASE_ENV = {"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16", "NAM_DIAG": "1", "NAM_PAIR": "1", "NAM_NOSENT": "1",
                "NAM_LB_B0": "2", "NAM_DSP_COST": "3250",
                **{k: _STORE_ENV[k] for k in ("NAM_SCREEN_MIRROR", "NAM_CLK_STOP", "NAM_TUNER_TRAILS")},
                "NAM_TABLES_SDRAM": "1",
                "METRONOME": "1",            # the metronome (stage_metro.py): in every mix, Off until it is switched on
                "BROWSE": "1",               # browsing settings (stage_browse.py): likewise, each at Default until changed
                "NAM_PC_VOLUME": "1",        # the Powercab volume (powercab_vol.py): likewise, Off until a cab's source is set
                "NAM_3BAND_FIX": "1",       # the stock stereo 3-Band Comp: Lo X Freq reaches the left side too (stage_3band_fix.py)
                "NAM_HDRIVE_FIX": "1"}       # the stock stereo Horizon Drive: Gate Range reaches the left side too (stage_hdrive_fix.py)
# K: the Sidechain blocks (docs/SIDECHAIN.md): Hard Gate with a sidechain, its filters, SC Listen and SC Listen Output, then the
# other blocks, mono and stereo, on block numbers of their own above stock's (834 to 865, more_ids.py), with saved defaults
KEY_BASE = ("NAM_SIDECHAIN", "NAM_KEY_FILTERS", "NAM_KEY_LISTEN", "NAM_KEY_LISTEN_OUT", "NAM_KEY_STEREO", "NAM_KEY_TITLE",
            "NAM_KEY_PAIRS", "NAM_KEY_CUT_OFF",  # (the 14-item Sidechain list; the two filters out of the way at Off)
            "NAM_KEY_SC_NAMES")                  # ("Sidechain" / "SC" on the screen: key_words.py)
KEY_MORE = ("NAM_KEY_NOISE", "NAM_KEY_COMP", "NAM_KEY_SWELL", "NAM_KEY_HORIZON", "NAM_KEY_ENVF", "NAM_KEY_ROCHESTER", "NAM_KEY_KINKY",
            "NAM_KEY_STUDIO", "NAM_KEY_SQUEEZE", "NAM_KEY_3BAND", "NAM_KEY_OPTO", "NAM_KEY_TRANSIENT", "NAM_KEY_DELAY",
            "NAM_KEY_FLANGER", "NAM_KEY_SWELL_DELAY")
KEY_IDS = ("NAM_KEY_NEW_IDS", "NAM_KEY_NEW_DEFAULTS", "NAM_KEY_NEW_IDS_ALL")
MIX_TOGGLE_ENV = {"P": {"NAM_PEDAL": "1", "NAM_LAYERS": "1"},
                  "K": {k: "1" for k in KEY_BASE + KEY_MORE + KEY_IDS + ("NAM_DB_PACK",)},     # (the model database packed: no room else)
                  "M": {k: _STORE_ENV[k] for k in ("NAM_DSP_METER", "NAM_FOCUS_VIEW", "NAM_EMMC_ART")},
                  "N": {"NAM_NAMES": _STORE_ENV["NAM_NAMES"]},
                  "I": {"NAM_IR_FILTER": _STORE_ENV["NAM_IR_FILTER"]},   # (F: --full's own environment)
                  "V": {"NAM_BRIDGE_PORT": "1", "NAM_BLOCK_LOOK": "1"}}  # live look: the bridge port, per-block looks
MIX_FULL_DROPS = ("NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_DSP_COST")   # NAM Full's kernel and models replace them
MIX_SPLASH = os.path.join(HERE, "splash", "unbound_boot.png")
MIX_SHELL = ("NAM_", "LOOK_", "FN6")         # what --mix removes from the shell (LOOK_COMPILE starts zig; FN6* leak)
# what --mix keeps from the shell: the stage folder, the NAM features' switches (NAM_FEATURES: =0 builds a mix without
# one, =1 is refused on a mix without them; nam_features_off), the version knob's controller mask and the Powercab
# volume's switch (in every mix; =0 builds it without)
MIX_KEEP = ("NAM_STAGE_DIR", "NAM_AMP_LIST", "NAM_FULL_NOTE", "NAM_VIOLET",    # (NAM_FULL_NOTE: full_note.py, the same kind)
            "NAM_VERSION_KNOB", "NAM_VERSION_KNOB_KEEP",                       # (version_knob.py: the same kind)
            "NAM_PATH_NOTE",                 # (path_note.py: "Used by NAM Full" on the stock's screens; =0 leaves it out)
            "NAM_PC_VOLUME",                                                   # (powercab_vol.py: =0, a mix without it)
            "NAM_3BAND_FIX",                                                  # (stage_3band_fix.py: =0, the block as in stock)
            "NAM_HDRIVE_FIX")                                                  # (stage_hdrive_fix.py: =0, the block as in stock)
# The NAM features: the NAM amp list (amp_list.py: NAM's captures in the model list, its own row in Look A's rail), "Used
# by NAM Full" on path 2 (full_note.py), NAM in violet (Look A's nam_note_violet parts) and the version knob
# (version_knob.py). On in every mix that can carry them, nam_features: NAM Full (F: the amp list takes over the boot
# stub stage_full writes and lists NAM Full's model folder; the note reads its engine lock) and the new screens (L: the
# note, the violet and the rail are Look A's parts). floor-worker.js has the same rule (NAM_FEATURES, namFeatures).
NAM_FEATURES = ("NAM_AMP_LIST", "NAM_FULL_NOTE", "NAM_VIOLET", "NAM_VERSION_KNOB")
NAM_FEATURE_LETTERS = "LF"
NAM_FEATURE_NEEDS = {"NAM_VIOLET": ("NAM_AMP_LIST", "NAM_FULL_NOTE"), "NAM_VERSION_KNOB": ("NAM_AMP_LIST",)}
NAM_FEATURES_NEED = ("{asked}: the NAM amp list, \"Used by NAM Full\", NAM in violet and the version knob are only in a "
                     "build with NAM Full (F) and the new screens (L), where they are always on; {where}. Leave {them} "
                     "unset, or build a mix with F and L.")


def nam_features(mix):
    """A mix that carries the NAM features (NAM_FEATURES): NAM Full and the new screens."""
    return set(NAM_FEATURE_LETTERS) <= set(mix or "")


def nam_features_off(env):
    """The NAM features a --mix build leaves out: each one set to anything but 1 in env, and what needs it."""
    off = {k for k in NAM_FEATURES if k in env and env[k] != "1"}
    while True:
        more = {k for k, need in NAM_FEATURE_NEEDS.items() if set(need) & off} - off
        if not more:
            return [k for k in NAM_FEATURES if k in off]
        off |= more


def needs_store(mix):
    """Look A, NAM Pedal and Lite blocks and the IR/NAM filter with real-gear names or live look: without the store
    (C or F) the info module ends 4 to 12 bytes past Look A's header (stage_look's size check); with it the info
    module, the filter and the settings module are in the tables' hole."""
    return set("PLI") <= set(mix) and bool(set("NV") & set(mix)) and not set("CF") & set(mix)


# K, the Sidechain blocks, goes with the page's two builds (floor-web/index.html optionsFor): built, checked and compared with those
KEY_MIXES = ("SPMNLV", "SMNLFIV")


def page_mixes():
    """Every mix the web builder can build, in its REFERENCE table's order."""
    s3 = ["", "S", "P", "M", "SP", "SM", "PM", "SPM"]
    mixes = s3 + [m + "N" for m in s3]
    mixes += [m + "L" for m in mixes if "M" in m]
    mixes += [m + "C" for m in mixes] + [m + "F" for m in mixes if "P" not in m]
    mixes += [m + "I" for m in mixes]
    return [m for m in mixes + [m + "V" for m in mixes if "M" in m] if not needs_store(m)] + [m + "K" for m in KEY_MIXES]


def mix_check(mix):
    """A mix's letters -> the mix in MIX_LETTERS order; refuses what the web builder refuses."""
    if set(mix) - set(MIX_LETTERS) or len(set(mix)) != len(mix):
        sys.exit(f"--mix {mix!r}: one letter per option, from {MIX_LETTERS} (or none)")
    mix = "".join(c for c in MIX_LETTERS if c in mix)
    if "F" in mix and "P" in mix:
        sys.exit("NAM Full already includes NAM Pedal and Lite blocks: switch NAM Pedal and Lite blocks off.")
    if "F" in mix and "C" in mix:
        sys.exit("NAM Full already includes the NAM store: leave out C.")
    if "L" in mix and "M" not in mix:
        sys.exit("The new screens need the DSP meter and Focus View: switch it on too.")
    if "V" in mix and "M" not in mix:
        sys.exit("Live look needs the DSP meter and Focus View: switch it on too.")
    if needs_store(mix):
        sys.exit(NEEDS_STORE)
    if "K" in mix and mix[:-1] not in KEY_MIXES:
        sys.exit(KEY_ONLY)
    return mix


NEEDS_STORE = ("The new screens, NAM Pedal and Lite blocks and the IR/NAM filter, with real-gear names or live look, do "
               "not fit in the firmware's free room together without the NAM store: with the store their modules move into "
               "the larger space the store build makes, so switch the NAM store on (or one of them off).")

KEY_ONLY = "The Sidechain blocks go with the page's two builds only: --mix " + " or ".join(m + "K" for m in KEY_MIXES) + "."


MIX_STORE_TITLE = "NAM_STORE_TITLE"
# the store's variables a build without --mix and without --full keeps from its caller, beside MIX_STORE (the docstring)
STORE_CALLER = ("NAM_STORE_LITE", MIX_STORE_TITLE, "NAM_LITE_POOL", "NAM_RELEASE", "NAM_STORE_DEBUG")


def store_mix_env(env=None):
    """What a mix with C has beside the store's two (MIX_STORE): the profile's variables (fn_profile.switches(env):
    the release, or with NAM_FN_OVERLAY in env the debug twin; both with the lite store and the Lite kernels on the
    pool) and the store's title. mix_env has the release's ({}); the build sets its own (os.environ's profile).
    stage_store.switches asserts the set."""
    return dict(fn_profile.switches(env), **{MIX_STORE_TITLE: "1"})


def mix_env(mix):
    """The environment of the web builder's build of a mix (the docstring's --mix)."""
    mix = mix_check(mix)
    env = {k: v for k, v in MIX_BASE_ENV.items() if "F" not in mix or k not in MIX_FULL_DROPS}
    if "C" in mix or "F" in mix:             # the captures store (C, or NAM Full's)
        env.update({k: "1" for k in MIX_STORE})
    for c in mix:
        env.update(MIX_TOGGLE_ENV.get(c, {}))
    if "S" in mix:
        env["NAM_SPLASH"] = MIX_SPLASH
    env["NAM_DSP_OPT"] = _STORE_ENV["NAM_DSP_OPT"]
    if "C" in mix:                           # the lite store (stage_store): the release profile and the store's title
        env.update(store_mix_env({}))
    if nam_features(mix):                    # the NAM features: always on where they fit
        env.update(dict.fromkeys(NAM_FEATURES, "1"))
    env["METRO_MIX"] = mix                  # (stage_metro: which parts Look A, the meter and NAM Full bring)
    return env


def mix_file(mix, meter=False):
    return f"Helix_Floor_v3.80.0_UNBOUND{'_' + mix if mix else ''}{'_METER' if meter else ''}.hxf"   # (the page's name)


def _mix_builds(stock, mixes, argv):
    """--mix all / A,B,...: each mix by --mix in a clean stage (fn_run.stage), into the -o folder; prints the REFERENCE
    table of the MD5s (not with --meter: those are test images, named *_METER.hxf, and no part of the REFERENCE)."""
    import time
    meter = "--meter" in argv
    import fn_run
    folder = os.path.abspath(argv[argv.index("-o") + 1]) if "-o" in argv else os.path.join(ROOT, "build", "mixes")
    os.makedirs(folder, exist_ok=True)
    env = dict({k: v for k, v in os.environ.items() if not k.startswith(MIX_SHELL)}, PYTHONUTF8="1",
               NAM_STAGE_DIR=os.path.join(folder, "stages"))
    rows = []
    for mix in mixes:
        out, t = os.path.join(folder, mix_file(mix, meter)), time.time()
        log = fn_run.stage([os.path.abspath(__file__), stock, "--mix", mix or "none", "-o", out] +
                           (["--meter"] if meter else []), env=env, cwd=HERE)
        with open(out + ".build.log", "w", encoding="utf-8") as f:
            f.write(log)
        md5 = hashlib.md5(open(out, "rb").read()).hexdigest()
        rows.append(f'  "{mix}": "{md5}",')
        print(f"{rows[-1]}   ({time.time() - t:.0f} s, {out})", flush=True)
    table = mixes == page_mixes() and not meter
    print("\nvar REFERENCE = {        // mix -> MD5 of its PC build: build_floor2.py <stock> --mix all prints this table"
          if table else "")
    print("\n".join(rows) + ("\n};" if table else ""))


class _Tee:
    """--full: the build's output to the caller's sys.stdout and to <out>.log (closed when main returns)."""

    def __init__(self, out, log):
        self.streams, self.log = (out, log), log

    def write(self, s):
        for f in self.streams:
            f.write(s)
            f.flush()

    def flush(self):
        for f in self.streams:
            f.flush()


def _ldr_blocks(e2):
    """Entry 2 (raw payload) -> (words, [(tag, count, address, payload)] up to FINAL_INIT included): stage_kernel's walk."""
    import struct
    w = struct.unpack('<%dI' % (len(e2) // 4), e2)
    NW = {5: lambda c: ((c + 1) & ~1) * 3 // 2, 4: lambda c: c, 3: lambda c: (c + 1) // 2,
          6: lambda c: c * 2, 0: lambda c: 384, 10: lambda c: c, 9: lambda c: c}
    out, i = [], 384
    while i + 3 <= len(w):
        tag, cnt, addr = w[i:i + 3]
        n = NW.get(tag, lambda c: 0)(cnt)
        out.append((tag, cnt, addr, tuple(w[i + 3:i + 3 + n])))
        i += 3 + n
        if tag == 0:
            return w, out
    raise AssertionError("Entry 2: no FINAL_INIT")

def _lwf_pin(want, mlog):
    """LITES_WITH_FULL as this image needs it (1 for --full), in this process's fullnam_cost (the ARM checks', part R's and
    the lock's PRE rebuilds) and in stage_main's child (its "FN6b:" log line)."""
    import fullnam_cost
    assert fullnam_cost.LITES_WITH_FULL == want, f"fullnam_cost.LITES_WITH_FULL {fullnam_cost.LITES_WITH_FULL}, want {want}"
    lines = [x for x in mlog.splitlines() if x.startswith("FN6b:")]
    assert (lines == []) if want == 0 else (len(lines) == 1 and lines[0].startswith(f"FN6b: LITES_WITH_FULL {want} ")), \
        f"stage_main's FN6b line {lines}, want LITES_WITH_FULL {want}"


STAGE_KEEP = ("NAM_FULL_A2", "NAM_FN_OVERLAY", "NAM_LITE_POOL")   # what the images steps' clean stages keep
# The FN images' Lite kernels (image L plain / insured, F0L 13 / 14): nam_floor5's PAIR + NOSENT layout (fn6_relink.PIN,
# fn6b_f0l's REP / persistent-size pins), in the release and debug profiles; the Full-only fallback (fn_profile.full_only) keeps
# the default layout, the Full-only's bytes (fn_lite_layout). Only the images steps' clean stages and fn6a_images.clean_env carry
# it; the build's own environment (the Full kernel, nam_cost, unbound_info) does not.
FN_LITE_LAYOUT = {"NAM_PAIR": "1", "NAM_NOSENT": "1"}
assert not {"NAM_LB_B0", "NAM_DSP_COST"} & (set(FN_LITE_LAYOUT) | set(STAGE_KEEP)), \
    "the images stages set their own Lite layout: never NAM_LB_B0 / NAM_DSP_COST (the mixes' Lite kernel)"


def fn_lite_layout(env=None):
    """The Lite layout variables of this build's profile (env: os.environ by default): FN_LITE_LAYOUT, none for the
    Full-only fallback (NAM_FN_FULL_ONLY=1: its images stages as the Full-only built them)."""
    return {} if fn_profile.full_only(env) else dict(FN_LITE_LAYOUT)


# Each Lite family's kernel switches, on top of the profile's Lite layout: image L (plain in the FN6a images step,
# insured in the FN6c images step) and F0L 13 / 14 (the FN6c images step). nam_floor5 reads them at import, so each
# family builds in a module graph of its own: image L plain in the FN6a images step's stage, F0L in the FN6c images
# step's, image L insured in a stage nested in that one (fn6c_images.image_l_insured, with image L's switches from the
# command line). Each stage's pickle says how its kernels were built (kernel_flags; flags_arrived).
#
# Image L (the Lite-kind blocks on a DSP with no Full) has the NAM Pedal model and the layer skip (NAM Lite 16 / 14).
# F0L 13 / 14 (the Lite beside a Full on DSP 0) has the layer skip and no pedal code (NAM_LAYERS without NAM_PEDAL), so
# one NAM Lite 16 / Lite 14 may stand beside the Full there (PRE lets it in: fullnam_cost.PRE_LAYERS_BESIDE_FULL). The
# ARM side refuses the pedal model beside a Full when the block is added; a preset load does not pass that check, and
# the island then runs the pedal block in F0L as a Lite (fn6a_island's note N5: silent on a pedal capture, a NAM A2
# Lite on an amp capture, which can overrun DSP 0). The switches go to the images stages only: this build's own
# environment never gets them (_main refuses NAM_LAYERS without NAM_PEDAL there, the Lite-only builds' kernel). The
# Full kernel's own build never has the pedal (fn6a_island.check_no_pedal). The slot size of image L follows its
# switches: image_l_slot().
KERNEL_FLAGS = ("NAM_PEDAL", "NAM_LAYERS")    # the switches a family may set: fn6a_images.kernel_flags echoes them
FN_IMAGE_L_FLAGS = {"NAM_PEDAL": "1", "NAM_LAYERS": "1"}
FN_F0L_FLAGS = {"NAM_LAYERS": "1"}
assert set(FN_IMAGE_L_FLAGS) | set(FN_F0L_FLAGS) <= set(KERNEL_FLAGS), "a family switch the echo does not know"
assert not set(KERNEL_FLAGS) & (set(FN_LITE_LAYOUT) | set(STAGE_KEEP))
# (main()'s two refusals for the caller's environment, for the families: the pedal's code fits the PAIR layout only
#  (fn6_relink.PIN: image L's pins for it are the PAIR ones); image L's layer code is laid out for the pedal kernel)
assert "NAM_PEDAL" not in set(FN_IMAGE_L_FLAGS) | set(FN_F0L_FLAGS) or \
    (FN_LITE_LAYOUT.get("NAM_PAIR"), FN_LITE_LAYOUT.get("NAM_NOSENT")) == ("1", "1"), "the pedal needs the PAIR layout"
assert FN_IMAGE_L_FLAGS.get("NAM_LAYERS") != "1" or FN_IMAGE_L_FLAGS.get("NAM_PEDAL") == "1", \
    "image L: NAM_LAYERS without NAM_PEDAL is not laid out (fn6_relink.PIN, fn6a_images.ins_patches)"
assert FN_F0L_FLAGS.get("NAM_PEDAL") != "1", \
    "F0L never has the pedal's code (its room; the ARM side refuses the block beside a Full when it is added)"
FAMILIES = ("image_l", "f0l")


def fn_kernel_flags(family, env=None):
    """A Lite family's kernel switches ("image_l": FN_IMAGE_L_FLAGS, "f0l": FN_F0L_FLAGS) in this build's profile (env:
    os.environ by default): none for the Full-only fallback (NAM_FN_FULL_ONLY=1: its images stages as the Full-only built them)."""
    assert family in FAMILIES, family
    return {} if fn_profile.full_only(env) else dict(FN_IMAGE_L_FLAGS if family == "image_l" else FN_F0L_FLAGS)


def flags_arg(flags):
    """A switch dict on fn6c_images' command line (fn6c_images.parse_flags): "NAME=value,..." or "none"."""
    return ",".join(f"{k}={v}" for k, v in sorted(flags.items())) or "none"


def images_stage_env(drop=("NAM_",), family=None):
    """The images steps' clean-stage environment: this one without the variables that start with `drop`, but the
    STAGE_KEEP ones (the A2 capture, the overlay and the profile's NAM_LITE_POOL: the Lite kernels those stages build,
    image L and F0L 13 / 14, read the pool in the debug twin; fn_profile), then the profile's Lite layout
    (fn_lite_layout: FN_LITE_LAYOUT, nothing for the Full-only fallback; whatever this environment holds) and, for a
    family, its kernel switches (fn_kernel_flags)."""
    env = {k: v for k, v in os.environ.items() if k in STAGE_KEEP or not k.startswith(drop)}
    env.update(fn_lite_layout())
    if family is not None:
        env.update(fn_kernel_flags(family))
    if os.environ.get(FN_METER_ENV) == "1":            # --meter (main() sets it, and only with F): the Lite kernels
        env[FN_METER_ENV] = "1"
    return env


def kernel_flags_want(flags):
    """fn6a_images.kernel_flags' dict for a Lite kernel built under the switch dict `flags`: the process's PEDAL /
    LAYERS, the names each adds to the kernel (PED_TAG, S_LEND; nam_floor5.names) and the slot size (192 words with
    either, 190 without; fn6a_images.SLOT_END)."""
    pedal, layers = flags.get("NAM_PEDAL") == "1", flags.get("NAM_LAYERS") == "1"
    return dict(PEDAL=pedal, LAYERS=layers, PED_TAG=pedal, S_LEND=layers, SLOT=192 if pedal or layers else 190)


def image_l_slot(env=None):
    """The slot size of the image L this build stages, in the profile (env: os.environ by default): what image L's
    switches give (kernel_flags_want(fn_kernel_flags("image_l"))["SLOT"]: 192 words, 190 in the Full-only fallback). It
    selects Blob 0's row (fn6a_island.IMAGE_L_SLOT); --full hands it to every stage in fn6a_island.IMAGE_L_SLOT_ENV.
    fn6a_island's two literals are asserted against the switch constant here."""
    import fn6a_island as FI
    rows = {"release": kernel_flags_want(FN_IMAGE_L_FLAGS)["SLOT"], "full_only": kernel_flags_want({})["SLOT"]}
    assert rows == FI.IMAGE_L_SLOTS, f"fn6a_island.IMAGE_L_SLOTS {FI.IMAGE_L_SLOTS} != FN_IMAGE_L_FLAGS' {rows}"
    slot = kernel_flags_want(fn_kernel_flags("image_l", env))["SLOT"]
    assert slot == rows["full_only" if fn_profile.full_only(env) else "release"]
    return slot


def flags_arrived(res, families, step, env=None):
    """An images step's pickle says each Lite kernel's switches as its stage built it (kernel_flags {name:
    fn6a_images.kernel_flags}): exactly the kernels of `families` ({name: family}), each with its family's switches
    in the profile (kernel_flags_want(fn_kernel_flags(family, env))). -> the dict."""
    got = res.get("kernel_flags") or {}
    assert sorted(got) == sorted(families), f"{step}: the pickle's kernels {sorted(got)}, want {sorted(families)}"
    for n, fam in families.items():
        want = kernel_flags_want(fn_kernel_flags(fam, env))
        assert got[n] == want, f"{step}: {n} built with switches {got[n]}, {fam}'s ({fn_profile.name(env)}) are {want}"
    return got


def lite_layout_want(env=None):
    """fn6a_images.lite_layout's dict for a Lite kernel built in the profile's layout (fn_lite_layout(env))."""
    lay = fn_lite_layout(env)
    pair, nosent = lay.get("NAM_PAIR") == "1", lay.get("NAM_NOSENT") == "1"
    return dict(PAIR=pair, NOSENT=nosent, T_P=pair, WCH1=pair, WADDR=not pair, DONEM=nosent)


def layout_arrived(res, names, step, env=None):
    """An images step's pickle says how its stage built each Lite kernel (lite_layout {name: fn6a_images.lite_layout}):
    exactly `names`, each in the profile's layout (lite_layout_want(env): the stage's PAIR / NOSENT and what the build
    shows). -> the dict."""
    got, want = res.get("lite_layout") or {}, lite_layout_want(env)
    assert sorted(got) == sorted(names), f"{step}: the pickle's Lite kernels {sorted(got)}, want {sorted(names)}"
    for n in names:
        assert got[n] == want, f"{step}: {n} built in layout {got[n]}, the profile's ({fn_profile.name(env)}) is {want}"
    return got


FN_METER_ENV = "NAM_FN_METER"                   # --meter with F: the cycles meter in image L / F0L (fn_meter.py)


def meter_arrived(res, names, on, step):
    """An images step's pickle says, per Lite kernel, whether its stage built it with the cycles meter (fn_meter
    {name: the meter's placement or None}): exactly `names`, all metered with --meter (on), none without. -> the dict."""
    got = res.get("fn_meter") or {}
    assert sorted(got) == sorted(names), f"{step}: the pickle's meter kernels {sorted(got)}, want {sorted(names)}"
    bad = [n for n in names if (got[n] is not None) != on]
    assert not bad, f"{step}: {bad} built {'without' if on else 'with'} the cycles meter (--meter {'on' if on else 'off'})"
    return got


def pool_arrived(res, want, step):
    """An images step's pickle says nam_floor.LITE_POOL as its stage built the Lite kernels: it must be the profile's
    (want). -> want."""
    got = res.get("lite_pool")
    assert got is want, f"{step}: built the Lite kernels with NAM_LITE_POOL {got}, the profile's is {want}"
    return want


def _fn6a_images_step(s3, b, check=True):
    """B3 / B4 (fn6a_images.fn6a_append_cli) as a clean stage: no FULLNAM module, no NAM_* variable but STAGE_KEEP's,
    the profile's Lite layout (fn_lite_layout), image L's kernel switches (fn_kernel_flags) and NAM_MAX_BLOCKS
    (importing nam_full_floor breaks the Lite relink in a module graph). s3 gets the Blob 0 append in place. check
    False: without
    image L's KernelCheck (the simulator) and tag scan. Returns the result dict (the pickle) and sets FN6A_LITE_TABLES
    for the build's later stages (the kernel's kinds without a stage of their own)."""
    import pickle
    import fn_run
    env = images_stage_env(("NAM_",), "image_l")
    env["NAM_MAX_BLOCKS"] = "16"
    res_p, s3a = os.path.join(b, "fn6a_images.pkl"), s3 + ".fn6a"
    args = ["--fn6a-append", s3, s3a, res_p] + ([] if check else ["--no-check"])
    print(f"$ fn6a_images.py {' '.join(args)}   (clean stage)")
    print(fn_run.stage([os.path.join(HERE, "fn6a_images.py"), *args], env=env, cwd=HERE).rstrip())
    os.replace(s3a, s3)
    with open(res_p, "rb") as f:
        res = pickle.load(f)
    pl = res["plan"]
    os.environ["FN6A_LITE_TABLES"] = f"{pl['full_end']:#x}:{pl['lite_end']:#x}"
    kc = res.get("kernel_check")
    assert (kc is not None) == check, f"image L's KernelCheck: {kc}, check {check}"
    assert kc is None or kc[0], f"image L's KernelCheck failed: {kc}"
    pool_arrived(res, os.environ.get("NAM_LITE_POOL") == "1", "the FN6a images step (image L)")
    layout_arrived(res, ("L",), "the FN6a images step (image L)")
    flags_arrived(res, {"L": "image_l"}, "the FN6a images step (image L)")
    meter_arrived(res, ("L",), os.environ.get(FN_METER_ENV) == "1", "the FN6a images step (image L)")
    return res


def _fn6a_models_step(s2):
    """The models in Entry 4 (HD2_AmpNAMA2Full, HD2_AmpNAMEngine beside HD2_AmpNAMLite): stage_model ran with NAM_FN6A=1
    (the shared composite, the member-init tags), so s2 must hold both names. Returns the step's name for the json."""
    sys.path.insert(0, TOOLS)
    import patch_amp as pa
    import fn1_arm_facts as F
    names = {m["name"] for m in pa.parse_entry3_full(pa.get_entry_swapped(pa.load_l6ia_from_any(s2)[0], 4))["models"]}
    have = {F.FN6A_FULL_NAME, F.FN6A_ENGINE_NAME} & names
    assert len(have) == 2, f"stage_model's Entry 4 has {sorted(have)}: both the Full and the engine are needed"
    return "stage_model (NAM_FN6A=1)"


def fn6c_dsp(on):
    """The FN6c DSP switch dict {no_poke, tone, flood_ride, polarity, afb: bool} of a set of switch names."""
    return {n: e in on for n, e in FN6C_DSP.items()}


def _fn6c_images_step(s3, b, on):
    """FN6c images (fn6c_images.fn6c_append_cli) as a clean stage, in place of _fn6b_images_step: no FN6B_* / FN6C_*
    variable and no NAM_* but STAGE_KEEP's, fn_lite_layout's, F0L's kernel switches and NAM_MAX_BLOCKS (the DSP
    switches and image L's kernel switches go on the command line: image L insured builds in a stage nested in this
    one, fn6c_images.image_l_insured), no FULLNAM module. s3 (FN6a's images step done, image F
    from FN6c's Entry 2) gets FN6c's Blob 0 in place. Returns the result dict (the pickle: fn6b_images' keys + fn6c)."""
    import pickle
    import fn_run
    sw = fn6c_dsp(on)
    arg = ",".join(n for n, v in sw.items() if v) or "none"
    env = images_stage_env(("NAM_", "FN6B_", "FN6C_"), "f0l")
    env["NAM_MAX_BLOCKS"] = "16"
    lf = flags_arg(fn_kernel_flags("image_l"))
    res_p, s3c = os.path.join(b, "fn6c_images.pkl"), s3 + ".fn6c"
    print(f"$ fn6c_images.py --fn6c-append {s3} {s3c} {res_p} --switches {arg} --image-l-flags {lf}   (clean stage)")
    print(fn_run.stage([os.path.join(HERE, "fn6c_images.py"), "--fn6c-append", s3, s3c, res_p, "--switches", arg,
                        "--image-l-flags", lf], env=env, cwd=HERE).rstrip())
    os.replace(s3c, s3)
    with open(res_p, "rb") as f:
        res = pickle.load(f)
    assert res["hv_overlay"] is False and not res["hv"]["patched"], "fn6c_images ran with the HV overlay"
    assert res["fn6c"]["switches"] == sw, f"fn6c_images built switches {res['fn6c']['switches']}, not {sw}"
    pool_arrived(res, os.environ.get("NAM_LITE_POOL") == "1", "the FN6c images step (F0L 13 / 14)")
    layout_arrived(res, ("L_insured", "F0L13", "F0L14"), "the FN6c images step (image L insured, F0L 13 / 14)")
    flags_arrived(res, {"L_insured": "image_l", "F0L13": "f0l", "F0L14": "f0l"},
                  "the FN6c images step (image L insured, F0L 13 / 14)")
    meter_arrived(res, ("L_insured", "F0L13", "F0L14"), os.environ.get(FN_METER_ENV) == "1",
                  "the FN6c images step (image L insured, F0L 13 / 14)")
    return res


def _fn6c_kline(klog, on):
    """stage_kernel's "FN6c:" line: none outside the FN6c builds (on None); under them exactly one, with exactly the
    DSP switches on (a leaked FN6A_PINS_CHILD would switch them off silently)."""
    lines = [x for x in klog.splitlines() if x.startswith("FN6c:")]
    if on is None:
        assert not lines, f"stage_kernel printed an FN6c line in a build without --full: {lines}"
        return None
    assert len(lines) == 1, f"stage_kernel's FN6c line: {lines}"
    head = lines[0][len("FN6c: "):].split(";")[0]
    assert head.startswith("switches "), lines[0]
    got = {x.strip() for x in head[len("switches "):].split(",")} - {"none"}
    want = {e for e in FN6C_DSP.values() if e in on}
    assert got == want, f"stage_kernel built the DSP switches {sorted(got)}, want {sorted(want)}"
    return lines[0]


def release_decode_check(finfo, kline):
    """Model = slot (AFB's C_SELM in the ARM step's info, the release) needs EP0's release decode in the kernel
    (fn6c_tone.REL_NEW, stage_kernel's FN6c line): without it path 1's Full plays only on Models 4 and 7. Both come from
    the profile (fn_profile); a build with one and not the other stops. -> C_SELM (0 / 1)."""
    selm = (finfo or {}).get("afb", {}).get("selm", 0)
    decode = kline.rsplit(";", 1)[-1].strip()
    assert decode in ("EP0 release decode on", "EP0 release decode off"), f"stage_kernel's FN6c line: {kline[-60:]}"
    assert bool(selm) == (decode == "EP0 release decode on"), \
        f"AFB's C_SELM is {selm}, but the kernel's {decode}: Model = slot and the EP0 decode go together"
    return selm


def unlock_check(s4, linfo):
    """The lock's FN5 UNLOCK word (the dev switch a poke sets at run time; fullnam_lock) is in the image in both
    profiles, and 0 there (locked at every boot). -> its address."""
    import stage_full
    va = linfo.get("unlock")
    assert isinstance(va, int), "the lock has no UNLOCK word"
    w = stage_full.Image(stage_full.pa.get_entry_swapped(stage_full.pa.load_l6ia_from_any(s4)[0], 0)).rd(va, 4)
    assert w == bytes(4), f"the lock's UNLOCK word at {va:#x} is {w.hex()}, not 0"
    return va


def fn6c_src_md5():
    """The sources an FN6c image is made from (FN6b's list + FN6c's modules, binaries and checks)."""
    here = os.path.dirname(os.path.abspath(__file__))
    names = ("fn6c_tone.py", "fn6c_images.py", "fn6c_checks.py", "fn_profile.py", "nam_store.py", "nam_afb.py",
             "unbound_info.py", "partition_guard.py", "m4/nam_store_cmd.bin", "m4/nam_store_cmd.json",
             "m4/nam_store_emmc.bin", "m4/nam_store_emmc.json", "m4/nam_afb.bin", "m4/nam_afb.json", "m4/unbound_info.bin",
             "m4/unbound_info.json", "m4/unbound_info_fn6c.bin", "m4/unbound_info_fn6c.json", "m4/unbound_info_set.bin",
             "m4/unbound_info_set.json", "m4/unbound_info_fn6c_set.bin", "m4/unbound_info_fn6c_set.json") + FN6C_RAW
    if os.environ.get("NAM_STORE_LITE") == "1":          # (the lite build's modules: the key set of the Full-only json is as it was)
        names += tuple(f"m4/{m}_lite.{x}" for m in ("nam_store_cmd", "nam_store_emmc", "nam_afb", "ir_filter", "nam_title")
                       for x in ("bin", "json"))
    return dict(fn6b_src_md5(), **{n: hashlib.md5(open(os.path.join(here, n), "rb").read()).hexdigest() for n in names})


def lite_pool_json(res_c, g2):
    """FN6C.LITE_POOL: where the Lite kernels read their captures (the profile's NAM_LITE_POOL: the pool, or the IR slots
    with NAM_FN_FULL_ONLY, as fn6c_checks found them in Entry 5), the pool's geometry (the same DM addresses on both
    DSPs), n_chk's sites per Lite image and each kernel's stream symbols (fn6c_images.lite_kernel_facts)."""
    import nam_floor as nf
    h = lambda v: f"{v:#x}"                 # noqa: E731
    lp = g2["summary"]["images"]["lite_pool"]
    flag, top = (nf.FLOOR_POOL_FLAG, nf.FLOOR_POOL_TOP) if lp["pool"] else (nf.FLOOR_IR_FLAG, nf.FLOOR_IR_TOP)
    return dict(pool=lp["pool"], flag=h(flag), top=h(top), slots=128, slot_words=0x800,
                rule="number n (1..128): flag at flag + n - 1; its 2,048 words top-down from top + (n - 1) * 0x800 "
                     "(word k of the store's WAV-order payload at top + (n - 1) * 0x800 - k)",
                pool_area=[h(nf.FLOOR_POOL_FLAG), h(nf.FLOOR_POOL_FLAG + nf.POOL_WORDS)], cache_base=h(nf.CACHE_BASE),
                pool_cap=h(nf.POOL_CAP), sites=lp["images"],
                kernels={k: {s: h(v) for s, v in d.items()} for k, d in res_c["lite_kernels"].items()},
                stream="an instance's model stream: DM(G_SDR) + W_OFF (SDRAM)")


def fn6c_json(fj, variant, on, res_c, linfo, finfo, g2, tables):
    """<out>.fn6c.json == <out>.fn2.json: fn6b_json's dict (the FN6b keys and their meanings) with VARIANT "FN6c",
    SRC_MD5 for FN6c, and the FN6C dict: the switches, the profile (fn_profile: debug or release, and the variables it
    set), ep_tone, EQ_TAB, the tone state layout, Polarity, the flood (FLOOD_HOLD 0 under the ride-out), POKE, the
    kernel's differing words, the store geometry and its reserved range, DSP 1's cache reserve, the template sector, the
    ARM step's info (A5's finfo), the lock (UNLOCK / LAST / HOLD), the images step's summary, G2's and TABLES (fn_arm_checks.tables_hole: the
    tables' home in SDRAM and the cave hole they leave)."""
    import json
    import fn2_layout as L
    import fn6c_tone as TN
    import fn6c_checks as G
    h = lambda v: f"{v:#x}"                 # noqa: E731
    sw = fn6c_dsp(on)
    d = g2["diff"]
    st, rs = G.store_geometry_facts(), G.reserve_facts()
    fc = dict(
        variant=variant, switches={k: int(k in on) for k in FN6C_SWITCHES}, env=[k for k in FN6C_SWITCHES if k in on],
        profile=dict(name=fn_profile.name(), set=fn_profile.switches()), dsp=sw,
        EP_TONE=dict(pm=h(TN.TONE_PM), end=h(TN.TONE_PM + TN.TONE_N), instructions=TN.TONE_N,
                     kcode2_pad=TN.KCODE2_PAD, fn_dma_abort=h(TN.FN_DMA_ABORT_PM),
                     entry="the tail jumps from ep_gout's two RTS") if sw["tone"] else None,
        EQ_TAB=dict(addr=h(TN.EQ_TAB), words=TN.EQ_TAB_WORDS, equals="nam_lite.eq_table()", checked=True),
        TONE_STATE=dict(base=f"I0 + {TN.TS}", i0_offset=TN.TS, words=TN.TS_WORDS,
                        last=f"I0 + {TN.TS + TN.TS_WORDS - 1}",
                        fields={k: {"from": TN.TS + a, "to": TN.TS + b, "words": b - a}
                                for k, (a, b) in TN.TONE_STATE.items()},
                        pids={"bass..presence": list(range(TN.P_BAND0, TN.P_BAND0 + 4)), "polarity": TN.P_POLARITY},
                        flat_ringout_blocks=TN.CD_N, dsp="0 (the Full's record I0; DSP 1 never runs ep_tone)")
        if sw["tone"] else None,
        POLARITY=dict(pid=TN.P_POLARITY, instructions=TN.POL_N, where="ep_knob after F0 = F0 * F1",
                      flip="smoothed (ramps through zero)") if sw["polarity"] else None,
        FLOOD=dict(FLOOD_HOLD=0 if sw["flood_ride"] else L.FLOOD_HOLD, FLOOD_MAX=L.FLOOD_MAX,
                   ride_out=sw["flood_ride"],
                   meaning="E_FLOOD counts; no hold, no silence" if sw["flood_ride"] else "FN6b's hold"),
        POKE=dict(removed=sw["no_poke"], dispatch_pm=h(TN.DISPATCH_PM),
                  status_words="S_PK_ST / S_PK_N stay readable and read 0" if sw["no_poke"] else "FN6b's"),
        KERNEL=dict(diff_nw=len(d["nw"]), diff_pm={k: len(v) for k, v in d["pm"].items() if v},
                    model_sites=[h(a) for a in d["model_sites"]], model_base=d["model_base"] and h(d["model_base"]),
                    tables_base=h(d["tables_base"]), ep0_room=g2["lay"].get("ep0_room"),
                    kcode2_pad=g2["lay"].get("kcode2_pad"), kline=g2["kline"]),
        STORE=dict(st, in_image=bool("NAM_STORE_CMD" in on), emmc=bool("NAM_STORE_EMMC" in on),
                   debug_ops=bool("NAM_STORE_DEBUG" in on), title=bool("NAM_STORE_TITLE" in on)),
        RESERVE=dict(rs, in_use=sw["afb"]),
        TEMPLATE=dict(res_c["fn6c"]["template"], sector_plan=[h(G.TEMPLATE[0]), h(G.TEMPLATE[1])]),
        ARM=finfo,
        LOCK={k: (h(linfo[k]) if isinstance(linfo.get(k), int) else linfo.get(k))
              for k in ("base", "end", "size", "unlock", "last", "hold")},
        IMAGES=json.loads(json.dumps(res_c["fn6c"], default=str)),
        G2=g2["summary"], TABLES=tables, LITE_POOL=lite_pool_json(res_c, g2))
    fb = dict(fj["FN6B"], G2={"see": "FN6C.G2"})
    return dict(fj, VARIANT=variant, FN6B=fb, FN6C=fc, SRC_MD5=fn6c_src_md5())


def fn6b_src_md5():
    """The sources the FN6b layer of the image is made from: md5 of each, in the json."""
    here = os.path.dirname(os.path.abspath(__file__))
    return {n: hashlib.md5(open(os.path.join(here, n), "rb").read()).hexdigest()
            for n in ("fn6b_island.py", "fn6b_f0l.py", "fn6b_images.py", "fn6a_island.py",
                      "fn6a_images.py", "nam_full2_floor.py", "stage_model.py", "stage_kernel.py", "stage_main.py", "stage_full.py",
                      "fullnam_cost.py", "fullnam_route.py", "fn_hole.py", "fullnam_lock.py", "fn2_checks.py", "fn_arm_checks.py",
                      "build_floor2.py")}


def fn6b_json(fn1j, res_a, res_b, rinfo, linfo, arm, g2, models):
    """The json's base dict (fn6c_json adds the FN6c part): the keys fn2_checks writes (with their meanings); VARIANT "FN6b"; ROUTE / LOCK /
    IDS / FN6A_ARM in FN6a's shape (the ARM suites read them); FN6A = FN6a's island dict shape with FN6b's values (no
    NSIL / UI0 / PL: absent, not renamed; BZ in NSIL's word); FN6B = fn6b_island.json_fields(kinds) + the F0L facts
    (kinds, variants: I0, chunk, FSENT, adopt / tables / grow sources; the tail layout; the decoded chains; Blob 0;
    the HV sites; the switch-dependent read words) + G2's summary. K_F0L13 is fn6b_island.K_F0L13_B1 (checked in G2)."""
    import fn2_layout as L
    import fn6b_island as BI
    h = lambda v: f"{v:#x}"                 # noqa: E731
    pl, isl = res_a["plan"], g2["island"]
    import fn1_arm_facts as FA
    names = FA.fn6a_names()                 # the FN models of the switch in force: three, or six (FN_ALL_BLOCKS)
    ids = {k: FA.FN_ALL_PIDS[k] for k in names}
    assert {k: ids[k] for k in FN6A_IDS} == FN6A_IDS == FA.FN6A_PIDS and list(ids)[:3] == list(FN6A_IDS)
    assert {k: int(v) for k, v in arm["IDS"].items()} == ids, arm["IDS"]
    kinds = g2["kinds"]
    k_f, k_l = kinds.k_f, kinds.k_l
    assert (k_f, k_l) == (pl["K_F"], pl["K_L"])
    data = {n: h(a) for n, a in BI.DADDR.items()}
    fn6 = dict(
        build="FN6b", DEBUG=False, EP0_N=isl["ep0_n"],
        UNHOOK={"pm": h(isl["unhook_pm"]), "instructions": isl["n_uh"],
                "symbols": {k: h(v) for k, v in isl["uh_syms"].items()}},
        ISLAND={"pm": h(BI.isl_pm()), "patch_pm": h(L.PATCH_PM), "instructions": isl["n_isl"],
                "room": BI.code_room(), "hv_used": 0, "span": [h(BI.SPAN[0]), h(BI.SPAN[1])],
                "data_base": h(BI.SPAN[1] - BI.D), "DATA": data, "DATA_SPAN": {n: data[n] for n in BI.DATA},
                "DATA_H4": {n: data[n] for n in BI.H4_DATA},
                "symbols": {k: h(v) for k, v in isl["isl_syms"].items()}},
        K_F=h(k_f), K_L=h(k_l), K_F0L=h(kinds.k_f0l14), SW=BI.SW, SENT=h(BI.SENT), SENT_F=h(k_f), SENT_L=h(k_l),
        SENT_INVALID=BI.SW, QMASK=BI.QMASK,
        TAGS={"P_LIM": BI.P_LIM, "FULL_TAG": h(BI.FULL_TAG), "LIM_TAG": h(BI.LIM_TAG), "MODEL_WORD": 7},
        DRAIN={"Q_SNAP": h(BI.Q_SNAP), "Q_CNT": h(BI.Q_CNT), "Q_SVI": h(BI.Q_SVI), "Q_SVL": h(BI.Q_SVL)},
        N_QUIET=BI.N_QUIET, M_QUIET=BI.M_QUIET, POLL_MAX=BI.POLL_MAX,
        CHAINS={"NT": pl["nt"], "NT_MAX": BI.NT_MAX, "CHAIN_SLOT": pl["chain_slot"], "SCR": h(pl["scr"]),
                "F": h(k_f), "L": h(k_l), "F0L": h(kinds.k_f0l14), "full_end": h(pl["full_end"]),
                "lite_tables": [h(pl["full_end"]), h(pl["lite_end"])], "blob0_end": h(res_b["end"]),
                "append_words": res_b["append_words"], "headroom": res_b["headroom"],
                "runs": {k: [[nm_, h(d), n, h(sr)] for nm_, d, n, sr in rr] for k, rr in res_b["runs"].items()}},
        IMAGE_L={"variant": res_a["variant"], "l6save": res_a["lite_info"]["l6save"] and h(res_a["lite_info"]["l6save"]),
                 "slots": [h(x) for x in res_a["lite_slot"]], "slot_words": res_a["lite_slot_size"],
                 "slots_span": [h(x) for x in res_a["slots"]]},
        ids={**{k: {"pid": ids[k], "sym": arm.get("SYMS", {}).get(k), "name": names[k]} for k in names},
             "models_step": models})
    f0l = g2["f0l"]
    fb = dict(BI.json_fields(kinds, n_persist=res_b["tail"]["PERSIST"][1] - res_b["tail"]["PERSIST"][0]),
              LITES_WITH_FULL=1,
              KINDS={"K_F": h(k_f), "K_L": h(k_l), "K_F0L13": h(kinds.k_f0l13), "K_F0L14": h(kinds.k_f0l14),
                     "k_f0l13_from": g2["k_f0l13_from"], "K_F0L13_AND_QMASK": h(kinds.k_f0l13 & BI.QMASK)},
              F0L={"F0L_DISP": h(res_b["f0l_disp"]),
                   "VARIANTS": {str(x): {"kind": h(res_b["kinds"][f"k_f0l{x}"]), "I0": h(res_b["records"][x][0]),
                                         "chunk": [h(res_b["records"][x][1]), h(res_b["records"][x][2])],
                                         "FSENT": h(res_b["fsent"][x]),
                                         "FSENT_offset": res_b["fsent"][x] - res_b["records"][x][1],
                                         "adopt_src": h(res_b["adopt_src"][x]), "adopt_words": len(res_b["adopt"][x]),
                                         "tables_base": h(res_b["tables_base"][x]),
                                         "tables_words": len(res_b["tables"][x]),
                                         "grow_src": h(res_b["grow_src"][x]),
                                         "symbols": f0l["syms"][x]} for x in (13, 14)},
                   "TAIL": {k: (h(v) if isinstance(v, int) else [h(y) for y in v]) for k, v in res_b["tail"].items()},
                   "L6SAVE": h(res_b["l6save"]), "LITE_REP": f0l["rep"],
                   **BI.f0l_json(res_b.get("f0l_items"), res_b.get("rep_dropped"))},
              GROW={c: [[nm_, h(d), n, h(sr)] for nm_, d, n, sr in res_b["runs"][c]] for c in ("G13", "G14")},
              BLOB0={"fn6a_end": h(res_b["fn6a_end"]), "end": h(res_b["end"]), "fn6b_words": res_b["fn6b_words"],
                     "append_words": res_b["append_words"], "headroom": res_b["headroom"],
                     "cap_end": h(res_b["cap_end"]), "length_words": res_b["blob0_len"],
                     "items": [[n, h(a), k] for n, a, k in sorted(res_b["items"], key=lambda t: t[1])]},
              HV={"sites": {str(k): h(v) for k, v in g2["hv_sites"].items()}, "nop": h(BI.nop_word())},
              READS={"MODE": data["MODE"], "GROWK": data["GROWK"], "SENT": h(BI.SENT), "SEEN": data["SEEN"],
                     "BZ": data["BZ"], "FSEEN": h(res_b["tail"]["FSEEN"]), "I0_L": h(res_b["tail"]["I0_L"]),
                     "C_L": h(res_b["tail"]["C_L"]),
                     "FSENT": {str(x): h(res_b["fsent"][x]) for x in (13, 14)}},
              G2=g2["summary"])
    no_write = [[h(BI.SPAN[0]), h(BI.SPAN[1]), "island (PATCH area: code, span data GROWK / MODE / TCB0)"],
                [h(BI.Q_SNAP), h(BI.Q_SVL + 1), "DSP 0 drain words E_BASE+43..46"],
                [h(BI.H4D_RANGE[0]), h(BI.H4D_RANGE[1]), "island H4 data " + ", ".join(BI.H4_DATA)],
                [h(BI.SENT), h(BI.SENT + 1), "the sentinel SENT"],
                [h(BI.TAIL[0]), h(BI.TAIL[1]), "DSP 0 F0L tail (Lite persistent, census, adopt TCB)"]] + \
        [[h(res_b["records"][x][1]), h(res_b["records"][x][2]), f"F0L Lite chunk fx.{x}"] for x in (13, 14)]
    hx = lambda d: {k: (v.hex() if isinstance(v, (bytes, bytearray)) else v) for k, v in d.items()}   # noqa: E731
    return dict(fn1j, VARIANT="FN6b", KERNEL=FN3_KERNEL, EP0_VARIANT="FN5 (fix B)", EP0_INSTRUCTIONS=isl["ep0_n"],
                EP0_N=isl["ep0_n"], PATCH_NW_END=h(L.PATCH_NW_END), HOST_NO_WRITE=no_write, FN6A=fn6, FN6B=fb,
                ROUTE=hx(rinfo), LOCK=hx(dict(linfo)), PRE_BYTES=rinfo.get("pre_len"), IDS=dict(ids),
                FN6A_ARM=arm, SRC_MD5=fn6b_src_md5())



def main():
    """The build (_main), leaving this process's environment, sys.stdout and sys.path as it found them (it runs in the
    caller's process: the web builder's, the tests')."""
    env0, out0, path0 = dict(os.environ), sys.stdout, list(sys.path)
    try:
        _main()
    finally:
        if isinstance(sys.stdout, _Tee):
            sys.stdout.log.close()
        sys.stdout = out0
        os.environ.clear()
        os.environ.update(env0)
        sys.path[:] = path0


def key_flags():
    """The Sidechain blocks' switches, checked: (NAM_SIDECHAIN, NAM_KEY_LISTEN, NAM_KEY_LISTEN_OUT)."""
    on = {k: os.environ.get("NAM_" + k) == "1" for k in ("SIDECHAIN", "KEY_FILTERS", "KEY_LISTEN", "KEY_LISTEN_OUT",
                                                         "KEY_STEREO", "KEY_TITLE", "KEY_NOISE", "KEY_COMP", "KEY_PAIRS",
                                                         "KEY_SWELL", "KEY_HORIZON", "KEY_ENVF", "KEY_ROCHESTER",
                                                         "KEY_KINKY", "KEY_STUDIO", "KEY_SQUEEZE", "KEY_3BAND", "KEY_CUT_OFF",
                                                         "KEY_OPTO", "KEY_TRANSIENT", "KEY_DELAY", "KEY_FLANGER", "KEY_SWELL_DELAY",
                                                         "DB_PACK", "KEY_NEW_IDS", "KEY_NEW_DEFAULTS")}
    for k, needs in (("KEY_FILTERS", "SIDECHAIN"), ("KEY_STEREO", "SIDECHAIN"), ("KEY_TITLE", "SIDECHAIN"),
                     ("KEY_NOISE", "SIDECHAIN"), ("KEY_COMP", "SIDECHAIN"), ("KEY_PAIRS", "KEY_LISTEN"),
                     ("KEY_SWELL", "KEY_PAIRS"), ("KEY_HORIZON", "KEY_PAIRS"), ("KEY_ENVF", "KEY_PAIRS"),
                     ("KEY_ROCHESTER", "KEY_PAIRS"), ("KEY_KINKY", "KEY_PAIRS"), ("KEY_STUDIO", "KEY_PAIRS"),
                     ("KEY_SQUEEZE", "KEY_PAIRS"), ("KEY_3BAND", "KEY_PAIRS"), ("KEY_CUT_OFF", "KEY_PAIRS"),
                     ("KEY_OPTO", "KEY_PAIRS"), ("KEY_TRANSIENT", "KEY_PAIRS"), ("KEY_DELAY", "KEY_PAIRS"),
                     ("KEY_FLANGER", "KEY_PAIRS"), ("KEY_SWELL_DELAY", "KEY_PAIRS"), ("DB_PACK", "SIDECHAIN"), ("KEY_NEW_IDS", "KEY_STUDIO"), ("KEY_NEW_DEFAULTS", "KEY_NEW_IDS"),
                     ("KEY_LISTEN", "KEY_FILTERS"), ("KEY_LISTEN_OUT", "KEY_LISTEN")):
        assert not on[k] or on[needs], f"NAM_{k}=1 needs NAM_{needs}=1"
    return on["SIDECHAIN"], on["KEY_LISTEN"], on["KEY_LISTEN_OUT"]


def _have_capstone():
    """capstone importable (not in the web builder's Pyodide): the capstone self-checks run only then."""
    try:
        import capstone  # noqa: F401
    except ImportError:
        return False
    return True


def _main():
    argv = sys.argv[1:]
    if not argv:
        sys.exit(__doc__)
    if "--fn6c" in argv:
        sys.exit("build_floor2.py: unknown flag --fn6c")
    stock = os.path.abspath(argv[0])
    mix = None                               # --mix: the web builder's mix (the docstring)
    if "--mix" in argv:
        val = argv[argv.index("--mix") + 1]
        if val == "all" or "," in val:
            return _mix_builds(stock, page_mixes() if val == "all" else
                               [mix_check("" if m == "none" else m) for m in val.split(",")], argv)
        assert not set(argv) & {FULL_FLAG, "--fn6c", "--diag", "--probe", "--profile", "--profile2", "--cal",
                                "--ch1", "--e555", "--check"}, "--mix is the web builder's build: no other build flag"
        mix = mix_check("" if val == "none" else val)
        if "--meter" in argv and "-o" in argv and "METER" not in os.path.basename(argv[argv.index("-o") + 1]):
            sys.exit("build_floor2: --mix with --meter is a test image: name its output *_METER.hxf")
        # (a mix with C: NAM_FN_OVERLAY stays, the debug twin's selector, as --full's; with F the page's build)
        twin = "C" in mix and fn_profile.debug() and fn_overlay.path()
        if twin and "-o" in argv and "_DEBUG" not in os.path.basename(argv[argv.index("-o") + 1]):
            sys.exit(f"build_floor2: --mix {mix or 'none'} with {fn_overlay.ENV} set is the store's debug twin, not "
                     f"the release: name its output *_DEBUG.hxf, or unset {fn_overlay.ENV} for the release")
        shell = sorted(k for k in os.environ if k.startswith(MIX_SHELL) and k not in MIX_KEEP
                       and not (twin and k == fn_overlay.ENV))
        for k in shell:
            del os.environ[k]
        no_metro, no_browse, no_pcvol, no_fix3, no_fixh = (os.environ.get(k) == "0" for k in (
            "METRONOME", "BROWSE", "NAM_PC_VOLUME", "NAM_3BAND_FIX", "NAM_HDRIVE_FIX"))
        nam_asked = [k for k in NAM_FEATURES if os.environ.get(k) == "1"]
        if nam_asked and not nam_features(mix):
            sys.exit(NAM_FEATURES_NEED.format(asked=", ".join(k + "=1" for k in nam_asked),
                                              where=f"--mix {mix or 'none'} has no " +
                                              " and no ".join(c for c in NAM_FEATURE_LETTERS if c not in mix),
                                              them="it" if len(nam_asked) == 1 else "them"))
        nam_off = nam_features_off(os.environ) if nam_features(mix) else []
        os.environ.update(mix_env(mix))
        if nam_off:                          # NAM_AMP_LIST=0 (or another): the mix without it, to compare with
            os.environ.update(dict.fromkeys(nam_off, "0"))
            print(f"build_floor2: {', '.join(k + '=0' for k in nam_off)}: this mix without "
                  f"{'that NAM feature' if len(nam_off) == 1 else 'those NAM features'} (not a page build)")
        if no_metro:                         # METRONOME=0: the mix without the metronome, to compare with (not a page build)
            os.environ["METRONOME"] = "0"
            print("build_floor2: METRONOME=0: this mix without the metronome")
        if no_browse:                        # BROWSE=0: likewise without browsing settings
            os.environ["BROWSE"] = "0"
            print("build_floor2: BROWSE=0: this mix without browsing settings")
        if no_pcvol:                         # NAM_PC_VOLUME=0: likewise without the Powercab volume
            os.environ["NAM_PC_VOLUME"] = "0"
            print("build_floor2: NAM_PC_VOLUME=0: this mix without the Powercab volume")
        if no_fix3:                          # NAM_3BAND_FIX=0: the stereo 3-Band Comp as in stock
            os.environ["NAM_3BAND_FIX"] = "0"
            print("build_floor2: NAM_3BAND_FIX=0: this mix with the stock stereo 3-Band Comp")
        if no_fixh:                          # NAM_HDRIVE_FIX=0: the stereo Horizon Drive as in stock
            os.environ["NAM_HDRIVE_FIX"] = "0"
            print("build_floor2: NAM_HDRIVE_FIX=0: this mix with the stock stereo Horizon Drive")
        print(f"build_floor2: --mix {mix or 'none'} (the web builder's environment)" +
              (f"; removed from the shell's: {', '.join(shell)}" if shell else ""))
    elif any(os.environ.get(k) == "1" for k in NAM_FEATURES):
        sys.exit(NAM_FEATURES_NEED.format(asked=", ".join(k + "=1" for k in NAM_FEATURES if os.environ.get(k) == "1"),
                                          where="this build has no --mix", them="them"))
    if os.environ.get("METRONOME") == "1":   # the metronome (stage_metro.py) needs --mix: a build without it is refused
        import stage_metro
        stage_metro.check_mix(mix)
    if os.environ.get("BROWSE") == "1":      # browsing settings (stage_browse.py): likewise (a BROWSE_PARTS / BROWSE_PHASE
        import stage_browse                  # the module can't be built with stops here too)
        stage_browse.check_mix(mix)
    # before the long stages: a cost below what the block measures (issue #21); a NAM Full build (--full, a mix with F)
    # is checked as the stages will see it (full_build_env: the Lite pool, so nam_cost's "full" layout)
    nam_cost.check(dict(os.environ, **full_build_env()) if FULL_FLAG in argv or "F" in (mix or "") else None)
    if os.environ.get("NAM_PEDAL") == "1" and not (os.environ.get("NAM_PAIR") == "1" and os.environ.get("NAM_NOSENT") == "1"):
        sys.exit("NAM_PEDAL=1 needs the PAIR kernel layout: set NAM_PAIR=1 and NAM_NOSENT=1 too (without them the pedal's code does not fit)")
    if os.environ.get("NAM_LAYERS") == "1" and os.environ.get("NAM_PEDAL") != "1":
        sys.exit("NAM_LAYERS=1 needs NAM_PEDAL=1 too: the layer code is laid out for the pedal kernel (its saves and spare words); "
                 "a layers build without the pedal is not written or tested yet (only F0L's, in the FN6c images "
                 "stage: FN_F0L_FLAGS)")
    assert hashlib.md5(open(stock, "rb").read()).hexdigest() == bf.STOCK_MD5, "not the stock Floor 3.80.0 file"
    fn6c = FULL_FLAG in argv or "F" in (mix or "")   # the FN6c image: NAM A2 Full beside Lite, tone knobs, captures store
    assert not (fn6c and any(a in argv for a in ("--diag", "--probe", "--profile", "--profile2", "--cal",
                                                  "--ch1", "--e555"))), "--full is its own image"
    fn_meter = "--meter" in argv and fn6c    # with NAM Full: the cycles meter in image L / F0L (fn_meter.py)
    if os.environ.pop(FN_METER_ENV, None) is not None:
        print(f"build_floor2: {FN_METER_ENV} removed from this build's environment (--meter sets it)")
    if fn_meter:
        os.environ[FN_METER_ENV] = "1"       # (images_stage_env hands it to the images stages only)
    sim = "--no-check" not in argv and not os.environ.get("NAM_DIAG") and not fn_meter   # --full: image L's
    #                                          KernelCheck (the docstring; never on a meter image: its output is the meter)
    modules = "--check" in argv              # --full: the ARM modules reassembled (zig) == the committed binaries
    # (fullnam_cost reads NAM_FN6B at import and the stages get this environment: nothing may have imported it yet.
    #  Every image but --full is built with NAM_FN6B unset, so a NAM_FN6B=1 left in the shell cannot make an LWF 1
    #  Entry 0 / the FN6b kernel)
    assert not {"fullnam_cost", "stage_main", "stage_full"} & set(sys.modules), "fullnam_cost imported too early"
    fn6b_leak = None if fn6c else os.environ.pop("NAM_FN6B", None)
    # (the FN6c switches, the profile's variables and the strays: out of every build's environment; --full sets its
    #  own below: the profile NAM_FN_OVERLAY selects, fn_profile)
    # (the store's switches MIX_STORE: they stay in the environment only in a --mix with C, for stage_store, which
    #  gets the store's profile below (mix_env's release values go without a word first); a build without --mix
    #  keeps them, and STORE_CALLER, as its caller gave them when it has NAM_TABLES_SDRAM=1 and NAM_STORE_CMD=1 (the
    #  builder's environment), else it loses them like every other FN6c switch; with --full the build sets its own, so
    #  in a --mix they go without a word)
    caller = mix is None and not fn6c and os.environ.get("NAM_TABLES_SDRAM") == "1" and \
        os.environ.get("NAM_STORE_CMD") == "1"
    keep = {k: os.environ[k] for k in MIX_STORE + (STORE_CALLER if caller else ()) if k in os.environ} \
        if (mix is not None or caller) and not fn6c else {}
    if mix is not None:                      # (a mix's own: with F all of them go, with C the profile's, set below)
        for k in MIX_STORE if fn6c else store_mix_env({}):
            os.environ.pop(k, None)
    fn6c_leak = {k: os.environ.pop(k) for k in FN6C_SWITCHES + fn_profile.OWNED + FN6C_STRAYS
                 if k in os.environ and k not in keep}
    prof = fn_profile.switches() if fn6c else {}
    if fn6c:                                 # image L's slot size, for every stage (they do not see the profile)
        import fn6a_island
        os.environ[fn6a_island.IMAGE_L_SLOT_ENV] = str(image_l_slot())
        assert fn6a_island.IMAGE_L_SLOT == image_l_slot(), \
            f"fn6a_island was imported with IMAGE_L_SLOT {fn6a_island.IMAGE_L_SLOT}, the profile's is {image_l_slot()}"
    fn6c_on = full_switches() if fn6c else ()
    store_lite = False                                                      # NAM_STORE_LITE seen (the FN6c stage drops it)
    full_env = full_build_env() if fn6c else {}                             # --full's stages / checks / lock
    kenv = dict(FN6B_KERNEL_ENV, **{k: "1" for k in fn6c_on if k in FN6C_KERNEL_NAMES})   # and its kernel
    full_env = dict(full_env, **kenv) if fn6c else {}
    if fn6c:
        os.environ.setdefault("NAM_SCREEN_MIRROR", "1")      # (the image name says mirror)
    if "C" in (mix or ""):                   # a builder mix with the store (C): the lite store, its Lite kernels read
        os.environ.update(store_mix_env())   # the Lite pool (stage_kernel: pool_entry2_check; stage_store.switches)
        assert os.environ["NAM_LITE_POOL"] == fn_profile.LITE["NAM_LITE_POOL"] == "1"
    out = os.path.abspath(argv[argv.index("-o") + 1]) if "-o" in argv else \
        os.path.join(ROOT, "build", (mix_file(mix) if fn6c or not fn_profile.debug() else
                                     mix_file(mix)[:-4] + "_DEBUG.hxf") if mix is not None else FN6C_OUT if fn6c else
                     "Helix_Floor_v3.80.0_NAM2_PERSONAL.hxf")
    if "--meter" in argv and "-o" not in argv and (mix is not None or fn6c):
        out = out[:-4] + "_METER.hxf"          # (the personal build's NAM2_PERSONAL is renamed below)
    if mix is not None and os.environ.get("METRONOME") == "0" and "-o" not in argv:
        out = out[:-4] + "_NOMETRO.hxf"
    if mix is not None and os.environ.get("BROWSE") == "0" and "-o" not in argv:
        out = out[:-4] + "_NOBROWSE.hxf"
    if mix is not None and os.environ.get("NAM_PC_VOLUME") == "0" and "-o" not in argv:
        out = out[:-4] + "_NOPCVOL.hxf"
    if mix is not None and os.environ.get("NAM_3BAND_FIX") == "0" and "-o" not in argv:
        out = out[:-4] + "_NO3BANDFIX.hxf"
    if mix is not None and os.environ.get("NAM_HDRIVE_FIX") == "0" and "-o" not in argv:
        out = out[:-4] + "_NOHDRIVEFIX.hxf"
    b = os.path.join(ROOT, "build", FN6C_BUILDS[FULL_FLAG][2]) if fn6c else os.path.join(ROOT, "build")
    if fn6c:
        sys.stdout = _Tee(sys.stdout, open(out + ".log", "w", encoding="utf-8"))
        os.environ.update(full_env)
    if fn6b_leak is not None:
        print(f"build_floor2: NAM_FN6B={fn6b_leak} removed from this build's environment (--full only)")
    for k, v in fn6c_leak.items():
        print(f"build_floor2: {k}={v} removed from this build's environment (FN6c: the build sets its own switches; "
              f"nam_afb reads this folder's generator)")
    if "C" in (mix or ""):
        print(f"build_floor2: --mix {mix}: the lite store, profile {fn_profile.name()} "
              f"({', '.join(f'{k}={v}' for k, v in store_mix_env().items())})")
    if fn6c:
        print(f"build_floor2: --full = VARIANT {FN6C_BUILDS[FULL_FLAG][0]}, profile "
              f"{'debug' if fn_profile.debug() else 'release'} ({', '.join(f'{k}={v}' for k, v in prof.items())}), "
              f"switches {', '.join(fn6c_on)}")
    if "--e555" in argv:                     # EXPERIMENT: ID 555 hybrid; everything stays in build/EXPERIMENT-555
        os.environ["NAM_555"] = "1"
        b = os.path.join(ROOT, "build", "EXPERIMENT-555")
        v = next((a.split("=", 1)[1] for a in argv if a.startswith("--variant=")), "hybrid")   # stage_main.V555
        os.environ["NAM_555_VARIANT"] = v
        if "-o" not in argv:
            out = os.path.join(b, "Helix_Floor_v3.80.0_NAM555_EXP.hxf" if v == "hybrid" else
                               f"Helix_Floor_v3.80.0_NAM555_{v.upper()}_EXP.hxf")
        assert os.path.dirname(out) == b, "an --e555 build must write into build/EXPERIMENT-555"
    if os.environ.get("NAM_STAGE_DIR"):     # (the stages elsewhere, e.g. scratch for the regression rebuilds)
        b = os.path.abspath(os.environ["NAM_STAGE_DIR"])
    os.makedirs(b, exist_ok=True)
    s0, s1, s2, s3, s4 = (os.path.join(b, f"floor2_{n}.l6ia") for n in ("stock", "s1", "s2", "s3", "s4"))
    bf.run(os.path.join(TOOLS, "hxf.py"), "unpack", stock, s0)
    diag = "--diag" in argv                  # the beep-code test image (nam_floor5d)
    meter = "--meter" in argv and not fn6c   # the cycles meter test image (nam_floor5m; with F: fn_meter, above)
    probe = "--probe" in argv                # the tap-list DMA probe image (nam_floor5t)
    profile = "--profile" in argv            # the where-does-the-time-go image (nam_floor5p)
    profile2 = "--profile2" in argv          # the compute split by section (nam_floor5q)
    cal = "--cal" in argv                    # the DMA / core contention calibration image (nam_floor5c)
    ch1 = "--ch1" in argv                    # weights on EP DMA channel 1 (exp_ch1_nomask: nam_floor4, no LRPTL)
    if diag or meter or probe or profile or profile2 or cal or fn6c:
        os.environ["NAM_DIAG"] = "1"         # (no KernelCheck: the output is a code / the meter)
        out = out.replace("NAM2_PERSONAL", "NAM2_DIAG" if diag else "NAM2_CAL" if cal else "NAM2_PROBE" if probe else "NAM2_PROFILE" if profile else "NAM2_PROFILE2" if profile2 else "NAM2_METER")
        out = out.replace("NAM2_CH1", "NAM2_CH1_METER") if meter and "METER" not in out else out
    os.environ["NAM_KERNEL"], os.environ["NAM_MAX_BLOCKS"] = \
        (FN3_KERNEL if fn6c else "nam_floor5d" if diag else "nam_floor5c" if cal else "nam_floor5t" if probe else "nam_floor5p" if profile else "nam_floor5q" if profile2 else "exp_ch1_meter" if (meter and ch1) else "nam_floor5m" if meter
         else "exp_ch1_nomask" if ch1 else "nam_floor5"), "16"
    os.environ["NAM_MAX_STEADY"] = "60000"           # (bit-exact still checked; speed judged on the unit)
    bf.run(os.path.join(HERE, "stage_slots2.py"), s0, s1)
    bf.run(os.path.join(HERE, "stage_model.py"), s1, s2)
    key, listen, lout = key_flags()
    if mix is not None:                      # (the browser keeps each stage file in memory: s1 is not read again)
        os.remove(s1)
    klog = bf.run(os.path.join(HERE, "stage_kernel.py"), s2, s3)
    fn6c_kline = _fn6c_kline(klog, fn6c_on if fn6c else None)   # (FN6c: exactly its DSP switches; else no FN6c line)
    if fn6c:
        print(f"build_floor2: FN6c s3 (stage_kernel) md5 {hashlib.md5(open(s3, 'rb').read()).hexdigest()}")
        fn6a_res = _fn6a_images_step(s3, b, sim)   # B3 / B4 on the staged Entry 2 (clean stage), then FN6c I1..I4
        fn6b_res = _fn6c_images_step(s3, b, fn6c_on)   # in place of FN6b's step (clean stage): image F's segment
        fn6a_models = _fn6a_models_step(s2)
    fix3 = os.environ.get("NAM_3BAND_FIX") == "1"    # the stock stereo 3-Band Comp (stage_3band_fix.py, docs/STOCK_3BAND.md)
    if fix3:
        bf.run(os.path.join(HERE, "stage_3band_fix.py"), s3, s3 + ".fix3")
        os.replace(s3 + ".fix3", s3)
    fixh = os.environ.get("NAM_HDRIVE_FIX") == "1"   # the stock stereo Horizon Drive (stage_hdrive_fix.py, docs/STOCK_HORIZON_DRIVE.md)
    if fixh:
        bf.run(os.path.join(HERE, "stage_hdrive_fix.py"), s3, s3 + ".fixh")
        os.replace(s3 + ".fixh", s3)
    s3pre = s3 + ".pre" if fn6c and key else None    # (full_classes.py: the image NAM Full's DSP checks compare with)
    if s3pre:
        shutil.copyfile(s3, s3pre)
    if key:                                  # the Sidechain blocks: DSP code, graphs, model blobs, model database
        bf.run(os.path.join(HERE, "stage_sidechain.py"), s3, s3 + ".sc")
        os.replace(s3 + ".sc", s3)
    mlog = bf.run(os.path.join(HERE, "stage_main.py"), s3, s4)
    del os.environ["NAM_KERNEL"], os.environ["NAM_MAX_BLOCKS"]
    if fn6c:
        for k in full_env:
            del os.environ[k]
    if fn6c:
        ref = fn_overlay.load("fn6c_reference") if fn_overlay.debug() else None   # the debug build's reference checks
        os.environ.update(full_env)          # FN6C_ENV + its kernel env, before any FULLNAM / ARM import
        os.environ["NAM_MAX_BLOCKS"] = "16"  # (NAM_AFB in it: the lock below builds HOLD; stage_full's Needs hold)
        assert "fullnam_cost" not in sys.modules, "fullnam_cost imported before NAM_FN6B=1 was set"
        import fn6b_island                   # its pins() FIRST (FN6A_PINS_CHILD turns the FN6c switches off in that
        fn6b_island.pins()                   # stage: FN6a's kernel for the pins)
        import fullnam_cost
        assert fullnam_cost.LITES_WITH_FULL == 1, "fullnam_cost: LITES_WITH_FULL is not 1 under NAM_FN6B=1"
        import fn_arm_checks
        import fn2_checks
        import fn6c_checks
        import stage_full
        fn6c_checks.check_switch_names(FN6C_SWITCHES, FN6C_DSP)   # (= stage_full's / nam_full2_floor's; Needs asserted)
        assert stage_full.fn6c_switches() == {k: k in fn6c_on for k in FN6C_SWITCHES}, "this process's FN6c switches"
        assert {k: os.environ.get(k) for k in fn_profile.OWNED} == {k: prof.get(k) for k in fn_profile.OWNED}, \
            "this process's profile variables are not the profile's"
        arm = fn_arm_checks.fn6a_arm_checks(s3, s4, mlog)    # (stage_main's output does not depend on the FN6c switches)
        if s3pre:                            # the Sidechain blocks' Entries 2 / 5 aside until NAM Full's checks are done
            import full_classes
            full_classes.park(s4, s3pre, s4 + ".sc")
        tables = fn_arm_checks.tables_hole(mlog)
        assert arm.get("LITES_WITH_FULL") == 1, arm.get("LITES_WITH_FULL")
        _lwf_pin(1, mlog)
        fn1j = fn2_checks.fn2_checks(s2, s3pre or s3, s4, klog, mlog, _ldr_blocks, kernel=FN3_KERNEL, arm=False,
                                     blob0_extra=fn6b_res["append_words"])
        s4m, s4l = s4 + ".stage_main", s4 + ".locked"
        shutil.copyfile(s4, s4m)             # stage_main's output (fn6c_checks: Entry 2 / 5 unchanged after the stages)
        import fullnam_route
        import fullnam_lock
        rinfo, rlog = fullnam_route.apply_l6ia(s4, s4, fn6a=True)
        for line in rlog:
            print(line)
        linfo, llog = fullnam_lock.apply_l6ia(s4, s4, fn6a=True)   # (NAM_AFB=1 in this env: the lock with HOLD)
        for line in llog:
            print(line)
        shutil.copyfile(s4, s4l)             # the locked image before FN6c's ARM step (its Entry 0 checks)
        finfo, flog = stage_full.fn6c_apply_l6ia(s4, s4, linfo)      # A5: the tail, the boot hook, the info module
        for line in flog:
            print(line)
        print(f"FN6c lock: the UNLOCK word at {unlock_check(s4, linfo):#x} is 0 (C6 0b: kept in both profiles)")
        import json
        import stage_model                   # D1's model check on the final image (env-independent)
        models_chk = stage_model.fn6a_model_checks(s3pre or s4)      # (with the Sidechain blocks: before their models)
        print(f"FN6c models (D1 fn6a_model_checks): {models_chk}")
        g2 = fn6c_checks.fn6c_checks(s4, fn6b_res, linfo, finfo, fn6c_on, s2=s2, s3=s3pre or s3, s4m=s4m, s4l=s4l, klog=klog,
                                     kline=fn6c_kline, variant=FN6C_BUILDS[FULL_FLAG][0], modules=modules,
                                     pool=prof.get("NAM_LITE_POOL") == "1")   # (Entry 5's Lite images: the profile's)
        release_decode_check(finfo, fn6c_kline)
        if ref:                              # the debug build's reference checks (fn6c_reference.py)
            ref.check(dict(s4=s4, s4m=s4m, s4l=s4l, res_a=fn6a_res, res_b=fn6b_res, linfo=linfo, finfo=finfo,
                           on=fn6c_on, g2=g2))
        os.remove(s4m)
        os.remove(s4l)
        fn1j = fn6b_json(fn1j, fn6a_res, fn6b_res, rinfo, linfo, arm, g2, fn6a_models)
        fn1j["MODELS"] = json.loads(json.dumps(models_chk, default=lambda v: v.hex() if isinstance(v, (bytes, bytearray))
                                               else hex(v) if isinstance(v, int) else str(v)))
        if ref:
            ref.check_fn6b_json(fn1j, fn6a_res, fn6b_res, g2)      # (FN6b's keys and meanings, before VARIANT changes)
        fn1j = fn6c_json(fn1j, FN6C_BUILDS[FULL_FLAG][0], fn6c_on, fn6b_res, linfo, finfo, g2, tables)
        fn1j = json.loads(json.dumps(fn1j))  # (the dict as it will be read back)
        fn6c_checks.check_json(fn1j, fn6b_res, linfo, finfo, g2)
        if ref:
            ref.check_json(fn1j, g2)
        store_lite = store_lite or os.environ.get("NAM_STORE_LITE") == "1"   # (the version knob's vk_sb, below)
        for k in list(full_env) + ["NAM_MAX_BLOCKS"]:
            del os.environ[k]
        if s3pre:                            # their DSP side back, NAM Full's class words to the moved table
            print(full_classes.unpark(s4, s3pre, s4 + ".sc"))
            os.remove(s4 + ".sc")
            os.remove(s3pre)
        checked = hashlib.md5(open(s4, "rb").read()).hexdigest()    # the s4 every check above read
        print(f"build_floor2: FN6c checked s4 md5 {checked}")
    os.environ.pop("NAM_DIAG", None)
    v = bf.run(os.path.join(TOOLS, "l6ia_verify.py"), s4)
    assert "ALL OK" in v
    bf.slots(s4)
    if _have_capstone():
        bf.run(os.path.join(HERE, "test_arm_guards.py"))      # (the 13-cap rule set; 16 differs by the constant)
        bf.run(os.path.join(HERE, "test_ir_title.py"))
        if os.environ.get("NAM_KEY_TITLE") == "1":            # the title / icon hooks in the Thumb interpreter
            bf.run(os.path.join(HERE, "test_key_title.py"))
        if listen:                                            # SC Listen's guards (key_listen_arm.TESTS)
            import key_listen_arm
            for t in key_listen_arm.TESTS + (key_listen_arm.TESTS_OUT if lout else ()):
                bf.run(os.path.join(HERE, t))
    else:
        print("build_floor2: test_arm_guards.py / test_ir_title.py skipped (no capstone here: their Thumb interpreter "
              "decodes with it)")
    art = os.environ.get("NAM_ART")          # a folder of PNGs: personal pictures added to the image store (stage_art.py)
    if art:
        bf.run(os.path.join(HERE, "stage_art.py"), s4, s4 + ".art", art, os.environ.get("NAM_ART_SIZE", "128"))
        os.replace(s4 + ".art", s4)
        os.replace(s4 + ".art.art.json", out + ".art.json")
    if os.environ.get("NAM_DSP_OPT") == "1":     # nocaseguy's DSP rewrites at the Floor's addresses (dsp_opt_port.py, DSP_OPT.md)
        extra = []
        for name, flag in (("NAM_DSP_OPT_ONLY", "--only"), ("NAM_DSP_OPT_WITHOUT", "--without")):
            if os.environ.get(name):
                extra += [flag, os.environ[name]]
        if fn6c:                             # the rewrites go on the s4 FN's checks read
            assert art or hashlib.md5(open(s4, "rb").read()).hexdigest() == checked, "s4 changed after FN's checks"
            if "--keep-preopt" in argv:      # kept for the tests (stage_dsp_opt.PREOPT); the stage reads s4 itself
                shutil.copyfile(s4, s4 + ".preopt")
        bf.run(os.path.join(HERE, "stage_dsp_opt.py"), s4, s4 + ".opt", os.path.join(HERE, "dsp_opt_floor.json"), *extra)
        os.replace(s4 + ".opt", s4)
    splash = os.environ.get("NAM_SPLASH")    # a PNG, 800 x 350: our picture on the boot screen (stage_splash.py)
    if splash:
        bf.run(os.path.join(HERE, "stage_splash.py"), s4, s4 + ".splash", splash)
        os.replace(s4 + ".splash", s4)
    if os.environ.get("NAM_VIOLET") == "1":     # NAM in violet: Look A's nam_note_violet parts (stage_look.variant_tag)
        assert "L" in (mix or "") and os.environ.get("NAM_AMP_LIST") == "1" and os.environ.get("NAM_FULL_NOTE") == "1", \
            "NAM_VIOLET=1 needs Look A (L), NAM_AMP_LIST=1 and NAM_FULL_NOTE=1"
    if "L" in (mix or ""):                   # Look A, as the web builder adds it: before packing, in its environment
        env_now = dict(os.environ)
        os.environ.update(mix_env(mix), BROWSE=env_now["BROWSE"],        # (BROWSE=0: without its looks too;
                          NAM_PC_VOLUME=env_now["NAM_PC_VOLUME"],
                          **{k: env_now[k] for k in NAM_FEATURES if k in env_now})   # NAM_VIOLET=0: its parts)
        bf.run(os.path.join(HERE, "stage_look.py"), "--l6ia", s4, s4 + ".look", "--live", s4 + ".live.json")
        os.environ.clear()
        os.environ.update(env_now)
        os.replace(s4 + ".look", s4)
    if os.environ.get("NAM_AMP_LIST") == "1":   # the NAM amp list (amp_list.py): the store's captures in Amp > NAM; last,
        bf.run(os.path.join(HERE, "amp_list.py"), "--l6ia", s4, s4 + ".al")   # into the tables' hole's zeros (and
        os.replace(s4 + ".al", s4)                                           # Look A's reset copy, with Look A)
        v = bf.run(os.path.join(TOOLS, "l6ia_verify.py"), s4)
        assert "ALL OK" in v
        bf.slots(s4)
    if os.environ.get("NAM_FULL_NOTE") == "1":  # "Used by NAM Full" on path 2 (full_note.py): NAM Full and Look A only
        locked = (locals().get("linfo") or {}).get("locked")
        assert locked and "L" in (mix or ""), "NAM_FULL_NOTE=1 needs NAM Full (the engine lock) and Look A (L)"
        bf.run(os.path.join(HERE, "full_note.py"), "--l6ia", s4, s4 + ".fnote", f"{locked:#x}")
        os.replace(s4 + ".fnote", s4)
        v = bf.run(os.path.join(TOOLS, "l6ia_verify.py"), s4)
        assert "ALL OK" in v
        bf.slots(s4)
    if mix is not None and fn6c and os.environ.get("NAM_DSP_METER") == "1" and \
            os.environ.get("NAM_PATH_NOTE") != "0":     # the same note on the stock's screens (path_note.py; Look A up: none)
        bf.run(os.path.join(HERE, "path_note.py"), "--l6ia", s4, s4 + ".pnote", f"{linfo['locked']:#x}")
        os.replace(s4 + ".pnote", s4)
        v = bf.run(os.path.join(TOOLS, "l6ia_verify.py"), s4)
        assert "ALL OK" in v
        bf.slots(s4)
    if os.environ.get("NAM_VERSION_KNOB") == "1":   # knob 1 of a NAM block: Model, press lock (version_knob.py):
        assert os.environ.get("NAM_AMP_LIST") == "1", "NAM_VERSION_KNOB=1 needs NAM_AMP_LIST=1"   # below its NAMES
        import nam_store
        store_lite = store_lite or os.environ.get("NAM_STORE_LITE") == "1"   # vk_sb: the Lite store's state block
        bf.run(os.path.join(HERE, "version_knob.py"), "--l6ia", s4, s4 + ".vk", "--sb",
               f"{nam_store.SB if store_lite else 0:#x}")
        os.replace(s4 + ".vk", s4)
        v = bf.run(os.path.join(TOOLS, "l6ia_verify.py"), s4)
        assert "ALL OK" in v
        bf.slots(s4)
    if os.environ.get("METRONOME") == "1":   # the metronome after Look A (stage_metro.py): NAM Full placed its module;
        import stage_metro                   # without it, the room stage_main reserved (s4's live.json)
        print(stage_metro.apply_l6ia(s4, s4, finfo if fn6c else None))
    if os.environ.get("BROWSE") == "1":      # browsing settings (stage_browse.py), after the stages whose bytes its
        import stage_browse                  # sites must still not have touched
        print(stage_browse.apply_l6ia(s4, s4))
    if listen:                               # SC Listen's system graphs (DSP0 85, DSP1's headphone read)
        bf.run(os.path.join(HERE, "stage_sidechain.py"), "--graphs", s4, s4 + ".graphs")
        os.replace(s4 + ".graphs", s4)
        assert "ALL OK" in bf.run(os.path.join(TOOLS, "l6ia_verify.py"), s4)
    if key:                                  # InputTap and the Sidechain models as built, on the finished image
        bf.run(os.path.join(HERE, "stage_sidechain.py"), "--check", s4)
    if s3pre:                                # NAM Full's addresses against the finished image's graph; the loader's place of the
        print(full_classes.place_table(s4))  # Full table on the memory card, which moves with the blocks' part of Entry 5
        print(full_classes.check(s4))
    # (the partition guard runs inside floor_hxf.pack below and prints its table into this log)
    rep = bf.report(s0, s4)
    print(rep)
    open(os.path.join(b, "CHANGES_NAM2.txt" if os.environ.get("NAM_555_VARIANT", "hybrid") == "hybrid" else
                      f"CHANGES_NAM555_{os.environ['NAM_555_VARIANT'].upper()}.txt"), "w").write(rep + "\n")
    bf.run(os.path.join(HERE, "floor_hxf.py"), "pack", s4, out, "--donor", stock)
    if os.path.exists(s4 + ".live.json"):            # the live tools' addresses for this exact image, beside the .hxf
        import json
        live = json.load(open(s4 + ".live.json"))
        live["hxf_md5"] = hashlib.md5(open(out, 'rb').read()).hexdigest()
        if fn6c:
            live["VARIANT"] = FN6C_BUILDS[FULL_FLAG][0]  # (a string: the live tools check every number)
        json.dump(live, open(out + ".live.json", "w"), indent=1)
        os.remove(s4 + ".live.json")
        print(f"wrote {out}.live.json (copy it to auto/live.json, or point HX_LIVE_JSON at it, to use the live tools)")
    if fn6c:
        import json
        fj = dict(fn1j, hxf_md5=hashlib.md5(open(out, 'rb').read()).hexdigest())
        json.dump(fj, open(out + ".fn6c.json", "w"), indent=1)
        print(f"wrote {out}.fn6c.json: {fj}")
        json.dump(fj, open(out + ".fn2.json", "w"), indent=1)      # (the host readers look for <image>.fn2.json)
        print(f"wrote {out}.fn2.json (the same)")
    for f in [f for f in (s1, s2, s3) if os.path.exists(f)]:
        os.remove(f)
    print(f"\nDone: {out}\nPersonal build. MD5 {hashlib.md5(open(out, 'rb').read()).hexdigest()}")


if __name__ == "__main__":
    main()
