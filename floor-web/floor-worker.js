// floor-worker.js - the HX Unbound Floor build (helix-floor/floor/build_floor2.py's stages) in the browser.
// Pyodide runs the repository's own Python on the user's stock Helix Floor 3.80.0 file, without the SHARC simulator check
// (minutes here), then compares the result's MD5 with the same mix built on a PC.
//
// In:  { stock: ArrayBuffer, options: { splash, pedal, meter, names, look, store, full, filter, live, key } }
// Out: { type: "progress", step, of, text } | { type: "log", text }
//      { type: "done", file, bytes: ArrayBuffer, md5, mix, reference, tested, live } | { type: "error", text }
//      live: the developer file (<file>.live.json, as build_floor2.py writes it) for helix-floor/floor/auto's live tools, or null
//      reference: "match" | "differs" | "none" (a mix the page does not ask for: not checked against a PC
//      build); tested: the mix has run on a Floor
"use strict";

var PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
var STOCK_MD5 = "805caa03e8a30fd6ff7892f32ed5a9f4";   // Helix_Floor_v3.80.0_0x7d01f5efb.hxf
var NAMES_CSV = "helix-floor/names/real_names.csv";
var SPLASH = "helix-floor/floor/splash/unbound_boot.png";

// A mix is a letter per toggle that is on: S boot screen, P NAM Pedal + NAM Lite 16 / 14, M meter and Focus View,
// N real-gear names, L the new screens (Look A, helix-floor/floor/stage_look.py; needs M), C the NAM capture store
// (helix-floor/floor/stage_store.py; without it the NAM blocks play captures from User IR slots), F NAM Full (not
// with P; it includes the store, so a NAM Full mix has no C), I the IR/NAM filter (helix-floor/floor/ir_filter.py), V live look, a preview (the bridge port 0x03F1 with its reply
// lock, bridge_port.py, and per-block looks, block_look.py; needs M), K the Sidechain blocks (helix-floor/floor/stage_sidechain.py; with the page's
// two builds only, KEY_MIXES).
// (P builds the extra NAM blocks together: the layer code is laid out for the pedal kernel.)
// REFERENCE holds the two the page asks for (index.html's optionsFor; helix-floor/scripts/builder_references.py REFERENCE_MIXES);
// any other mix reports reference "none" (not checked against a PC build).
var REFERENCE = {        // mix -> MD5 of its PC build (build_floor2.py <stock> --mix <mix>): builder_references.py writes it
  "SPMNLV": "1dc4f65afb10e45c0616ec24ceaf0c09",
  "SMNLFIV": "d56ac240889638563def255b384fe75f",
  "SPMNLVK": "72ee51dee34ed96af80614cf9be427bd",
  "SMNLFIVK": "d1d4ef40ff1d3801a4c12db5f1bce0d2",
};
var TESTED = {          // mix -> MD5 of the build that was run on a Helix Floor (the page's two only; none of the current builds yet)
};
// The fingerprint of what the builds read (SOURCES, FULL_SOURCES, NAMES_CSV, SPLASH, BASE_ENV, TOGGLE_ENV; build_floor2.py)
// when REFERENCE was made.
// tests/test_floor_web_build.py fails when they change: rebuild the table with helix-floor/scripts/builder_references.py
// <stock .hxf> (about 3 minutes).
var INPUTS_SHA256 = "c7831ef9f705e0586afea82eefbf35afd4b8604a335d5ac98906098eaafe1bc0";

// Every build: the faster two-NAM kernel layout, the DSP rewrites, the editor's screen mirror, the stopped-clock fix,
// the model tables in SDRAM, the metronome (helix-floor/floor/stage_metro.py; Off until it is switched on in Global
// Settings > Unbound: Metronome), browsing settings (stage_browse.py; Default until changed in Global Settings >
// Unbound: Browsing) and the Powercab volume (powercab_vol.py; Off until a cab's source is set in Global Settings >
// Unbound: Powercab). The store (C) puts the captures store in the cave hole the tables leave
// (helix-floor/floor/stage_store.py) as the lite store's release (build_floor2.py store_mix_env: the Lite kinds, the
// store's title, the Lite kernels on the pool, the release profile), so the NAM A2 Lite, NAM Pedal and NAM Lite 16 / 14
// blocks play their captures from the store; without it they play them from User IR slots.
// (NAM Full: its own kernel and models replace the layout's, it has the store (build_floor2.py --mix's own) and --full
// sets its own profile: FULL_DROPS; build_floor2.py --mix adds the DSP rewrites.)
var BASE_ENV = {
  NAM_KERNEL: "nam_floor5", NAM_MAX_BLOCKS: "16", NAM_DIAG: "1",      // NAM_DIAG: no simulator check
  NAM_PAIR: "1", NAM_NOSENT: "1", NAM_LB_B0: "2", NAM_DSP_COST: "3250",
  NAM_SCREEN_MIRROR: "1", NAM_CLK_STOP: "1", NAM_TUNER_TRAILS: "1",
  NAM_TABLES_SDRAM: "1",
  METRONOME: "1",
  BROWSE: "1",
  NAM_PC_VOLUME: "1",
  NAM_3BAND_FIX: "1",      // a fault of the stock stereo 3-Band Comp, fixed (stage_3band_fix.py, docs/STOCK_3BAND.md)
  NAM_HDRIVE_FIX: "1",     // a fault of the stock stereo Horizon Drive, fixed (stage_hdrive_fix.py, docs/STOCK_HORIZON_DRIVE.md)
};
var TOGGLE_ENV = {
  pedal: { NAM_PEDAL: "1", NAM_LAYERS: "1" },        // NAM Pedal, NAM Lite 16 and NAM Lite 14
  meter: { NAM_DSP_METER: "1", NAM_FOCUS_VIEW: "1", NAM_EMMC_ART: "1" },
  names: { NAM_NAMES: "/work/names.csv" },
  store: { NAM_STORE_CMD: "1", NAM_STORE_EMMC: "1",  // the NAM capture store (NAM Full has it too)
           NAM_STORE_LITE: "1", NAM_STORE_TITLE: "1", NAM_LITE_POOL: "1", NAM_RELEASE: "1" },
  full: {},                                          // NAM Full (build_floor2.py --mix: its --full image)
  filter: { NAM_IR_FILTER: "1" },                    // IR/NAM filter: knob 1 of IR and NAM blocks keeps to slots of their kind
  live: { NAM_BRIDGE_PORT: "1", NAM_BLOCK_LOOK: "1" },  // live look: HX Edit Unbound's tools beside HX Edit, per-block looks
  key: { NAM_SIDECHAIN: "1", NAM_KEY_FILTERS: "1", NAM_KEY_LISTEN: "1", NAM_KEY_LISTEN_OUT: "1", NAM_KEY_STEREO: "1",  // the Sidechain blocks
         NAM_KEY_TITLE: "1", NAM_KEY_PAIRS: "1", NAM_KEY_CUT_OFF: "1", NAM_KEY_SC_NAMES: "1",       // (docs/SIDECHAIN.md)
         NAM_KEY_NOISE: "1", NAM_KEY_COMP: "1", NAM_KEY_SWELL: "1", NAM_KEY_HORIZON: "1", NAM_KEY_ENVF: "1", NAM_KEY_ROCHESTER: "1",
         NAM_KEY_KINKY: "1", NAM_KEY_STUDIO: "1", NAM_KEY_SQUEEZE: "1", NAM_KEY_3BAND: "1", NAM_KEY_OPTO: "1", NAM_KEY_TRANSIENT: "1",
         NAM_KEY_DELAY: "1", NAM_KEY_FLANGER: "1", NAM_KEY_SWELL_DELAY: "1",
         NAM_KEY_NEW_IDS: "1", NAM_KEY_NEW_DEFAULTS: "1", NAM_KEY_NEW_IDS_ALL: "1", NAM_DB_PACK: "1" },
};
var KEY_MIXES = ["SPMNLV", "SMNLFIV"];               // the mixes K goes with, the page's two (build_floor2.py KEY_MIXES)
var FULL_DROPS = ["NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_DSP_COST",            // (build_floor2.py MIX_FULL_DROPS)
                  "NAM_STORE_LITE", "NAM_STORE_TITLE", "NAM_LITE_POOL", "NAM_RELEASE"];  // (its store_mix_env: not with F)
// The NAM features, on in every mix that can carry them (build_floor2.py NAM_FEATURES, nam_features): the NAM amp list,
// "Used by NAM Full", NAM in violet and the version knob. They need NAM Full and the new screens (Look A).
var NAM_FEATURES = {
  NAM_AMP_LIST: "1", NAM_FULL_NOTE: "1", NAM_VIOLET: "1", NAM_VERSION_KNOB: "1",
};
function namFeatures(o) { return !!(o.full && o.look); }

// What the build reads, relative to the repository root (the page sits in floor-web/).
var SOURCES = [
  "helix-floor/floor/upstream.py",
  "helix-floor/floor/arm_guards.py",
  "helix-floor/floor/ir_title.py",
  "helix-floor/floor/title_row.py",                    // the title row of a NAM block: every build
  "helix-floor/floor/m4/title_row.bin",
  "helix-floor/floor/m4/title_row.json",
  "helix-floor/floor/m4/title_art.bin",
  "helix-floor/floor/nam_title_art.py",
  "helix-floor/floor/screen_mirror.py",
  "helix-floor/floor/dsp_meter.py",
  "helix-floor/floor/focus_emmc.py",
  "helix-floor/floor/io_art.py",
  "helix-floor/floor/block_look.py",
  "helix-floor/floor/bridge_port.py",
  "helix-floor/floor/clk_stop.py",
  "helix-floor/floor/tuner_trails.py",
  "helix-floor/floor/ir_filter.py",
  "helix-floor/floor/settings.py",
  "helix-floor/floor/look_settings.py",
  "helix-floor/floor/interface_settings.py",
  "helix-floor/floor/pictures_settings.py",
  "helix-floor/floor/names_settings.py",
  "helix-floor/floor/model_names.py",                  // both sets of model names (the mixes with N)
  "helix-floor/floor/m4/names.bin",
  "helix-floor/floor/m4/names.json",
  "helix-floor/floor/version_knob_settings.py",
  "helix-floor/floor/metro_settings.py",
  "helix-floor/floor/stage_metro.py",                // the metronome (every build)
  "helix-floor/floor/metronome.py",
  "helix-floor/floor/metro_prebuilt.py",
  "helix-floor/floor/metro_bank.py",
  "helix-floor/floor/m0_click.py",
  "helix-floor/floor/powercab_vol.py",               // the Powercab volume (every build)
  "helix-floor/floor/browse_settings.py",
  "helix-floor/floor/stage_browse.py",               // browsing settings (every build)
  "helix-floor/floor/browse.py",
  "helix-floor/floor/browse_prebuilt.py",
  "helix-floor/floor/fullnam_guard.py",              // (its small assembler makes the metronome's boot stub)
  "helix-floor/floor/fn1_arm_facts.py",
  "helix-floor/floor/fn1_layout.py",
  "helix-floor/floor/partition_guard.py",
  "helix-floor/floor/spec555.py",
  "helix-floor/floor/unbound_info.py",
  "helix-floor/floor/floor_hxf.py",
  "helix-floor/floor/nam_floor.py",
  "helix-floor/floor/nam_floor2.py",
  "helix-floor/floor/nam_floor3.py",
  "helix-floor/floor/nam_floor5.py",
  "helix-floor/floor/nam_pedal.py",
  "helix-floor/floor/nam_cost.py",
  "helix-floor/floor/stage_slots.py",
  "helix-floor/floor/stage_slots2.py",
  "helix-floor/floor/stage_model.py",
  "helix-floor/floor/stage_kernel.py",
  "helix-floor/floor/stage_3band_fix.py",            // the stock stereo 3-Band Comp (every build)
  "helix-floor/floor/stage_hdrive_fix.py",           // the stock stereo Horizon Drive (every build)
  "helix-floor/floor/stage_main.py",
  "helix-floor/floor/stage_sidechain.py",                   // the Sidechain blocks (K; stage_main imports it in every build)
  "helix-floor/floor/db_pack.py",
  "helix-floor/floor/graph_lib.py",
  "helix-floor/floor/model_blob.py",
  "helix-floor/floor/input_tap.py",
  "helix-floor/floor/key_tap.py",
  "helix-floor/floor/key_words.py",
  "helix-floor/floor/more_ids.py",
  "helix-floor/floor/key_listen.py",
  "helix-floor/floor/key_listen_out.py",
  "helix-floor/floor/key_listen_settings.py",
  "helix-floor/floor/key_listen_arm.py",
  "helix-floor/floor/listen_table_arm.py",
  "helix-floor/floor/save_guard_arm.py",
  "helix-floor/floor/load_guard_arm.py",
  "helix-floor/floor/flow_guard_arm.py",
  "helix-floor/floor/clip_guard_arm.py",
  "helix-floor/floor/excl_guard_arm.py",
  "helix-floor/floor/notify_guard_arm.py",
  "helix-floor/floor/assign_guard_arm.py",
  "helix-floor/floor/clear_listen_arm.py",
  "helix-floor/floor/listen_warn_arm.py",
  "helix-floor/floor/listen_store_arm.py",
  "helix-floor/floor/key_title_arm.py",
  "helix-floor/floor/stage_dsp_opt.py",
  "helix-floor/floor/dsp_opt_port.py",
  "helix-floor/floor/dsp_opt_floor.json",
  "helix-floor/floor/stage_splash.py",
  "helix-floor/floor/build_floor.py",
  "helix-floor/floor/fn_run.py",
  "helix-floor/floor/build_staged.py",
  "helix-floor/floor/build_test2b.py",
  "helix-floor/floor/build_test2c.py",
  "helix-floor/floor/m4/floor_dsp_meter.bin",
  "helix-floor/floor/m4/floor_dsp_meter.json",
  "helix-floor/floor/m4/floor_mirror.bin",
  "helix-floor/floor/m4/floor_mirror.json",
  "helix-floor/floor/m4/focus_emmc.bin",
  "helix-floor/floor/m4/io_art.bin",
  "helix-floor/floor/m4/block_look.bin",
  "helix-floor/floor/m4/block_look.json",
  "helix-floor/floor/m4/bridge_port.bin",
  "helix-floor/floor/m4/bridge_port.json",
  "helix-floor/floor/m4/ir_filter.bin",
  "helix-floor/floor/m4/ir_filter.json",
  "helix-floor/floor/m4/ir_filter_lite.bin",         // (NAM_STORE_LITE's variant: every store build)
  "helix-floor/floor/m4/ir_filter_lite.json",
  "helix-floor/floor/m4/ir_filter.s",                // (ir_filter.check_store_constants: the store equates the filter reads)
  "helix-floor/floor/m4/settings.bin",
  "helix-floor/floor/m4/settings.json",
  "helix-floor/floor/m4/powercab_vol.bin",
  "helix-floor/floor/m4/powercab_vol.json",
  "helix-floor/floor/m4/unbound_info.bin",
  "helix-floor/floor/m4/unbound_info.json",
  "helix-floor/floor/stage_store.py",          // the captures store without NAM Full (stage_main loads it)
  "helix-floor/floor/nam_store.py",
  "helix-floor/floor/fn_hole.py",
  "helix-floor/floor/nam_afb.py",                    // the feed host (nam_afb.build_host)
  "helix-floor/floor/nam_title.py",                  // the store's title
  "helix-floor/floor/m4/nam_store_cmd.bin",
  "helix-floor/floor/m4/nam_store_cmd.json",
  "helix-floor/floor/m4/nam_store_emmc.bin",
  "helix-floor/floor/m4/nam_store_emmc.json",
  "helix-floor/floor/m4/nam_store_cmd_lite.bin",     // (NAM_STORE_LITE's variants: every store build)
  "helix-floor/floor/m4/nam_store_cmd_lite.json",
  "helix-floor/floor/m4/nam_store_emmc_lite.bin",
  "helix-floor/floor/m4/nam_store_emmc_lite.json",
  "helix-floor/floor/m4/nam_title_lite.bin",
  "helix-floor/floor/m4/nam_title_lite.json",
  "helix-floor/floor/m4/nam_afb_host.bin",
  "helix-floor/floor/m4/nam_afb_host.json",
  "helix-floor/floor/m4/nam_afb_host_debug.bin",     // (its debug twin: a PC --mix build only; nam_afb lists both)
  "helix-floor/floor/m4/nam_afb_host_debug.json",
  "helix-floor/floor/m4/nam_afb.s",                  // (nam_afb.sb_check reads its SB_* equates at build time)
  "helix-floor/floor/m4/unbound_info_fn6c.bin",
  "helix-floor/floor/m4/unbound_info_fn6c.json",
  "helix-floor/floor/m4/unbound_info_set.bin",
  "helix-floor/floor/m4/unbound_info_set.json",
  "helix-floor/floor/m4/unbound_info_fn6c_set.bin",
  "helix-floor/floor/m4/unbound_info_fn6c_set.json",
  "helix-floor/floor/stage_look.py",            // Look A: its parts compiled ahead of time (m4/look_a.json lists them)
  "helix-floor/floor/look_layout.py",
  "helix-floor/floor/m4/look_a.json",
  "helix-floor/floor/m4/look_header.bin",
  "helix-floor/floor/m4/look_font.bin",
  "helix-floor/floor/m4/look_panel.bin",
  "helix-floor/floor/m4/look_panel_far.bin",
  "helix-floor/floor/m4/io_meter.bin",
  "helix-floor/floor/m4/look_reset.bin",
  "helix-floor/floor/m4/m0_idle.bin",
  "helix-floor/floor/m4/look_boot_1001fb34.bin",
  "helix-floor/floor/m4/look_boot_1001fedc.bin",
  "helix-floor/floor/m4/metronome.json",         // the metronome's code, compiled ahead of time (m4/metronome.json lists it)
  "helix-floor/floor/m4/m0_click.bin",
  "helix-floor/floor/m4/metronome_100119a4_look.bin",
  "helix-floor/floor/m4/metronome_100119a4_1001fd7f.bin",
  "helix-floor/floor/m4/metronome_100119a4_1001f9d7.bin",
  "helix-floor/floor/m4/metronome_100119a4_10014bd1.bin",
  "helix-floor/floor/m4/metronome_10016000_look.bin",
  "helix-floor/floor/m4/metronome_10016000_1001fd7f.bin",
  "helix-floor/floor/m4/metronome_10016000_1001f9d7.bin",
  "helix-floor/floor/m4/metronome_10016000_1001922d.bin",
  "helix-floor/floor/m4/metronome_10018000_look.bin",
  "helix-floor/floor/m4/metronome_10018000_1001f9d7.bin",
  "helix-floor/floor/m4/metronome_10018000_1001b22d.bin",
  "helix-floor/floor/m4/browse.json",            // browsing settings' code, compiled ahead of time (m4/browse.json lists it)
  "helix-floor/floor/m4/browse.bin",
  "helix-floor/floor/m4/look_panel_browse.bin",
  "helix-floor/floor/m4/look_panel_far_browse.bin",
  "helix-floor/floor/sounds/metronome/agogo_beat1.wav",
  "helix-floor/floor/sounds/metronome/agogo_normal.wav",
  "helix-floor/floor/sounds/metronome/claves_beat1.wav",
  "helix-floor/floor/sounds/metronome/claves_normal.wav",
  "helix-floor/floor/sounds/metronome/count_eight.wav",
  "helix-floor/floor/sounds/metronome/count_eleven.wav",
  "helix-floor/floor/sounds/metronome/count_five.wav",
  "helix-floor/floor/sounds/metronome/count_four.wav",
  "helix-floor/floor/sounds/metronome/count_nine.wav",
  "helix-floor/floor/sounds/metronome/count_one.wav",
  "helix-floor/floor/sounds/metronome/count_seven.wav",
  "helix-floor/floor/sounds/metronome/count_six.wav",
  "helix-floor/floor/sounds/metronome/count_ten.wav",
  "helix-floor/floor/sounds/metronome/count_three.wav",
  "helix-floor/floor/sounds/metronome/count_twelve.wav",
  "helix-floor/floor/sounds/metronome/count_two.wav",
  "helix-floor/floor/sounds/metronome/cowbell_beat1.wav",
  "helix-floor/floor/sounds/metronome/cowbell_normal.wav",
  "helix-floor/floor/sounds/metronome/stick_beat1.wav",
  "helix-floor/floor/sounds/metronome/stick_normal.wav",
  "helix-floor/floor/sounds/metronome/woodblock_beat1.wav",
  "helix-floor/floor/sounds/metronome/woodblock_normal.wav",
  "tools/hxf.py",
  "tools/hxf_ram.py",                                // (stage_metro: the boot loader's checks)
  "tools/l6ia.py",
  "tools/l6ia_verify.py",
  "tools/patch_amp.py",
  "tools/kit_patch_amp.py",
  "tools/sharc/entry4_blob.py",
  "tools/sharc/nam_lite.py",
  "tools/sharc/nam_multi.py",
  "tools/sharc/nam_multi_kernel.asm",
  "tools/sharc/nam_pack.py",
  "tools/sharc/sasm.py",
  "tools/sharc/ssim.py",
];
// NAM Full's build (build_floor2.py --mix ...F): fetched by the first NAM Full build only, not at page load
var FULL_SOURCES = [
  "helix-floor/floor/stage_full.py",                 // (stage_main loads it with NAM_FULL=1)
  "helix-floor/floor/a2_ref.py",
  "helix-floor/floor/build_floor2.py",
  "helix-floor/floor/full_classes.py",                // (with the Sidechain blocks)
  "helix-floor/floor/fn2_checks.py",
  "helix-floor/floor/fn2_ep.py",
  "helix-floor/floor/fn2_layout.py",
  "helix-floor/floor/fn6_island.py",
  "helix-floor/floor/fn6_relink.py",
  "helix-floor/floor/fn6a_images.py",
  "helix-floor/floor/fn6a_island.py",
  "helix-floor/floor/fn6b_f0l.py",
  "helix-floor/floor/fn6b_images.py",
  "helix-floor/floor/fn6b_island.py",
  "helix-floor/floor/fn6c_checks.py",
  "helix-floor/floor/fn6c_images.py",
  "helix-floor/floor/fn6c_tone.py",
  "helix-floor/floor/fn_arm_checks.py",
  "helix-floor/floor/fn_irq.py",
  "helix-floor/floor/fn_link_hook.py",
  "helix-floor/floor/fn_overlay.py",
  "helix-floor/floor/fn_profile.py",
  "helix-floor/floor/fullnam_cost.py",
  "helix-floor/floor/fullnam_lock.py",
  "helix-floor/floor/fullnam_route.py",
  "helix-floor/floor/nam_full2_floor.py",
  "helix-floor/floor/nam_full_floor.py",
  "helix-floor/floor/nam_full_raw.py",
  "helix-floor/floor/nam_full_simd.py",
  "helix-floor/floor/stallmap.py",
  "helix-floor/floor/t2_layout.py",
  "helix-floor/floor/fn_chip_pre.py",                 // (fn6a_images reads its text)
  "helix-floor/floor/fn_meter.py",                    // (fn6_relink / fn6b_f0l import it only for --meter with NAM Full, a PC test image)
  "helix-floor/floor/auto/floor_emmc.py",            // (fn6c_checks reads its store constants from its text)
  "helix-floor/floor/m4/nam_afb.bin",
  "helix-floor/floor/m4/nam_afb.json",
  "helix-floor/floor/m4/nam_afb_lite.bin",
  "helix-floor/floor/m4/nam_afb_lite.json",
  "helix-floor/floor/m4/nam_title.bin",
  "helix-floor/floor/m4/nam_title.json",
  "helix-floor/floor/amp_list.py",                   // the NAM features (NAM_FEATURES: every mix with NAM Full and Look A)
  "helix-floor/floor/full_note.py",
  "helix-floor/floor/path_note.py",                  // ("Used by NAM Full" on the stock's screens)
  "helix-floor/floor/m4/path_note.bin",
  "helix-floor/floor/version_knob.py",
  "helix-floor/floor/m4/amp_list.bin",
  "helix-floor/floor/m4/amp_list.json",
  "helix-floor/floor/m4/version_knob.bin",
  "helix-floor/floor/m4/version_knob.json",
  "helix-floor/floor/m4/look_a_nam.json",            // (Look A's variants: amp_list and full_note read every manifest)
  "helix-floor/floor/m4/look_a_nam_browse.json",
  "helix-floor/floor/m4/look_a_note.json",
  "helix-floor/floor/m4/look_a_note_browse.json",
  "helix-floor/floor/m4/look_a_nam_note.json",
  "helix-floor/floor/m4/look_a_nam_note_browse.json",
  "helix-floor/floor/m4/look_a_nam_note_violet.json",
  "helix-floor/floor/m4/look_a_nam_note_violet_browse.json",
  "helix-floor/floor/m4/look_panel_nam_note_violet_browse.bin",      // (the page's: all four, with browsing settings)
  "helix-floor/floor/m4/look_panel_far_nam_note_violet_browse.bin",
];

var DRIVER = [
  "import contextlib, hashlib, io, os, runpy, sys",
  "os.chdir('/repo')",
  "sys.modules['capstone'] = None          # (listing only; not in Pyodide)",
  "def setenv(pairs):",
  "    for k in [k for k in os.environ if k.startswith(('NAM_', 'METRO', 'BROWSE'))]:",
  "        del os.environ[k]",
  "    os.environ.update(pairs)",
  "    # the stages' modules read these when first imported: forget them, so each build sees its own toggles",
  "    for n, m in list(sys.modules.items()):",
  "        if str(getattr(m, '__file__', '') or '').startswith('/repo/'):",
  "            del sys.modules[n]",
  "def run(argv):",
  "    out = io.StringIO()",
  "    sys.argv = list(argv)",
  "    try:",
  "        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):",
  "            runpy.run_path(argv[0], run_name='__main__')",
  "    except SystemExit as e:",
  "        if e.code not in (None, 0):",
  "            raise RuntimeError(out.getvalue() + str(e.code))",
  "    return out.getvalue()",
  "def md5(path):",
  "    return hashlib.md5(open(path, 'rb').read()).hexdigest()",
].join("\n");

var py = null, fullLoaded = false;                   // fullLoaded: FULL_SOURCES fetched (by the first NAM Full build)

function post(m, t) { self.postMessage(m, t || []); }

async function put(rel) {
  var r = await fetch("../" + rel);
  if (!r.ok) throw new Error("Could not load " + rel + " (" + r.status + ")");
  var data = new Uint8Array(await r.arrayBuffer());
  py.FS.mkdirTree("/repo/" + rel.split("/").slice(0, -1).join("/"));
  py.FS.writeFile("/repo/" + rel, data);
}

async function boot() {
  importScripts(PYODIDE + "pyodide.js");
  var p = await loadPyodide({ indexURL: PYODIDE });
  await p.loadPackage(["numpy", "pillow"]);
  py = p;
  try {
    for (var i = 0; i < SOURCES.length; i++) await put(SOURCES[i]);
    await put(SPLASH);
  } catch (e) { py = null; throw e; }
  py.runPython(DRIVER);
}

function mixOf(o) {
  return (o.splash ? "S" : "") + (o.pedal ? "P" : "") + (o.meter ? "M" : "") + (o.names ? "N" : "") + (o.look ? "L" : "") +
    (o.store ? "C" : "") + (o.full ? "F" : "") + (o.filter ? "I" : "") + (o.live ? "V" : "") + (o.key ? "K" : "");
}

// The build's environment (build_floor2.py --mix sets the same: MIX_BASE_ENV, MIX_STORE, MIX_TOGGLE_ENV, MIX_FULL_DROPS)
function envOf(o) {
  var env = Object.assign({}, BASE_ENV);
  Object.keys(TOGGLE_ENV).forEach(function (k) { if (o[k]) Object.assign(env, TOGGLE_ENV[k]); });
  if (o.full) {                                      // NAM Full has the store, with --full's own profile
    Object.assign(env, TOGGLE_ENV.store);
    FULL_DROPS.forEach(function (k) { delete env[k]; });
  }
  if (namFeatures(o)) Object.assign(env, NAM_FEATURES);
  env.METRO_MIX = mixOf(o);                          // (stage_metro.py: which parts Look A, the meter and NAM Full bring)
  return env;
}

async function build(stock, options) {
  if (options.full && options.pedal) throw new Error("NAM Full already includes NAM Pedal and Lite blocks: switch NAM Pedal and Lite blocks off.");
  if (options.look && !options.meter) throw new Error("The new screens need the DSP meter and Focus View: switch it on too.");
  if (options.live && !options.meter) throw new Error("Live look needs the DSP meter and Focus View: switch it on too.");
  if (options.look && options.pedal && options.filter && (options.names || options.live) && !options.store && !options.full)
    throw new Error("The new screens, NAM Pedal and Lite blocks and the IR/NAM filter, with real-gear names or live look, do not fit in the firmware's free room together without the NAM store: with the store their modules move into the larger space the store build makes, so switch the NAM store on (or one of them off).");
  if (options.full) options = Object.assign({}, options, { store: false });   // NAM Full already includes the NAM store (no C)
  var mix = mixOf(options), n = 0;
  if (options.key && KEY_MIXES.indexOf(mix.slice(0, -1)) < 0) throw new Error("The Sidechain blocks go with the page's two builds only: " + KEY_MIXES.join("K or ") + "K.");
  var total = options.full ? 2 : 12 + (options.splash ? 1 : 0) + (options.look ? 1 : 0) + (options.key ? 2 : 0);
  function step(text) { post({ type: "progress", step: ++n, of: total, text: text }); }
  step("Loading Python and the build tools (first time: about a minute)");
  if (!py) await boot();
  if (options.full && !fullLoaded) {
    for (var i = 0; i < FULL_SOURCES.length; i++) await put(FULL_SOURCES[i]);
    fullLoaded = true;
  }
  var run = py.globals.get("run"), md5 = py.globals.get("md5");
  var env = envOf(options);
  if (options.full) env.NAM_STAGE_DIR = "/work/fn";  // (build_floor2.py's stage files)
  py.globals.get("setenv")(py.toPy(new Map(Object.entries(env))));
  py.FS.mkdirTree("/work");
  py.FS.writeFile("/work/stock.hxf", new Uint8Array(stock));
  if (options.names) {
    await put(NAMES_CSV);
    py.FS.writeFile("/work/names.csv", py.FS.readFile("/repo/" + NAMES_CSV));
  }
  var got = md5("/work/stock.hxf");
  if (got !== STOCK_MD5) {
    throw new Error("This is not Line 6's Helix Floor 3.80.0 file (" + got + "). You need " +
      "Helix_Floor_v3.80.0_0x7d01f5efb.hxf, unchanged.");
  }
  var F = "helix-floor/floor/", cur = "/work/s0.l6ia", k = 0;
  function stage(text, argv) {                       // argv(in, out)
    step(text);
    var next = "/work/s" + (++k) + ".l6ia";
    post({ type: "log", text: run(py.toPy(argv(cur, next))) });
    try { py.FS.unlink(cur); } catch (e) { /* (memory) */ }
    cur = next;
  }
  var live = null;                                   // the live tools' addresses for this image (stage_main writes it)
  if (options.full) {
    // NAM Full: build_floor2.py's own sequence, the command its REFERENCE MD5 comes from on a PC (its clean stages, the
    // NAM Full steps, the boot screen, the new screens, the packing), in one step
    step("Building the firmware with NAM Full (several minutes; the browser may look stuck)");
    py.FS.mkdirTree("/work/fn");
    try {
      post({ type: "log", text: run(py.toPy([F + "build_floor2.py", "/work/stock.hxf", "--mix", mix, "-o", "/work/fn/out.hxf"])) });
      live = JSON.parse(py.FS.readFile("/work/fn/out.hxf.live.json", { encoding: "utf8" }));
      py.FS.rename("/work/fn/out.hxf", "/work/out.hxf");
    } finally {
      py.runPython("import shutil; shutil.rmtree('/work/fn', ignore_errors=True)");   // (memory: its stage files)
    }
  } else {
    step("Unpacking your stock file");
    run(py.toPy(["tools/hxf.py", "unpack", "/work/stock.hxf", cur]));
    stage("Making room in the DSP memory", function (a, b) { return [F + "stage_slots2.py", a, b]; });
    stage("Adding the NAM model", function (a, b) { return [F + "stage_model.py", a, b]; });
    stage("Assembling the NAM kernel", function (a, b) { return [F + "stage_kernel.py", a, b]; });
    stage("Fixing the stereo 3-Band Comp", function (a, b) { return [F + "stage_3band_fix.py", a, b]; });
    stage("Fixing the stereo Horizon Drive", function (a, b) { return [F + "stage_hdrive_fix.py", a, b]; });
    if (options.key) stage("Adding the Sidechain blocks", function (a, b) { return [F + "stage_sidechain.py", a, b]; });
    stage("Patching the main program", function (a, b) { return [F + "stage_main.py", a, b]; });
    try {
      var liveText = py.FS.readFile(cur + ".live.json", { encoding: "utf8" });
      live = JSON.parse(liveText); py.FS.unlink(cur + ".live.json");
      py.FS.writeFile("/work/live.json", liveText);  // (stage_look reads the meter's addresses from it)
    } catch (e) { }
    var v = run(py.toPy(["tools/l6ia_verify.py", cur]));
    if (v.indexOf("ALL OK") < 0) throw new Error("The firmware check failed:\n" + v);
    stage("Adding the faster DSP code", function (a, b) { return [F + "stage_dsp_opt.py", a, b, F + "dsp_opt_floor.json"]; });
    if (options.splash) stage("Adding the boot screen", function (a, b) { return [F + "stage_splash.py", a, b, SPLASH]; });
    if (options.look) {
      if (!live) throw new Error("The build left no addresses for the new screens (no .live.json).");
      stage("Adding the new screens", function (a, b) { return [F + "stage_look.py", "--l6ia", a, b, "--live", "/work/live.json"]; });
    }
    if (!live) throw new Error("The build left no addresses for the metronome (no .live.json).");
    stage("Adding the metronome", function (a, b) { return [F + "stage_metro.py", a, b, "--live", "/work/live.json"]; });
    stage("Adding browsing settings", function (a, b) { return [F + "stage_browse.py", a, b]; });
    if (options.key) {
      stage("Adding SC Listen", function (a, b) { return [F + "stage_sidechain.py", "--graphs", a, b]; });
      post({ type: "log", text: run(py.toPy([F + "stage_sidechain.py", "--check", cur])) });
    }
    step("Packing the firmware file (checks every partition's size)");
    post({ type: "log", text: run(py.toPy([F + "floor_hxf.py", "pack", cur, "/work/out.hxf", "--donor", "/work/stock.hxf"])) });
  }
  var out = md5("/work/out.hxf");
  if (live) live.hxf_md5 = out;                      // as build_floor2.py writes <out.hxf>.live.json
  var bytes = py.FS.readFile("/work/out.hxf");
  ["/work/out.hxf", cur, "/work/stock.hxf", "/work/live.json"].forEach(function (p) { try { py.FS.unlink(p); } catch (e) { } });
  var buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  var ref = REFERENCE[mix];
  post({ type: "done", file: "Helix_Floor_v3.80.0_UNBOUND" + (mix ? "_" + mix : "") + ".hxf", bytes: buf, md5: out, mix: mix,
         live: live ? JSON.stringify(live, null, 1) : null,
         reference: !ref ? "none" : ref === out ? "match" : "differs", tested: TESTED[mix] === out }, [buf]);
}

self.onmessage = function (ev) {
  build(ev.data.stock, ev.data.options).catch(function (err) { post({ type: "error", text: String(err && err.message || err) }); });
};
