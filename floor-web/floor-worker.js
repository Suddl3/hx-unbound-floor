// floor-worker.js - the HX Unbound Floor build (helix-floor/floor/build_floor2.py's stages) in the browser.
// Pyodide runs the repository's own Python on the user's stock Helix Floor 3.80.0 file, without the SHARC simulator check
// (minutes here), then compares the result's MD5 with the same mix built on a PC.
//
// In:  { stock: ArrayBuffer, options: { splash, pedal, meter, names, look, full, filter, live } }
// Out: { type: "progress", step, of, text } | { type: "log", text }
//      { type: "done", file, bytes: ArrayBuffer, md5, mix, reference, tested, live } | { type: "error", text }
//      live: the developer file (<file>.live.json, as build_floor2.py writes it) for helix-floor/floor/auto's live tools, or null
//      reference: "match" | "differs" | "none" (no PC build recorded for this mix); tested: the mix has run on a Floor
"use strict";

var PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
var STOCK_MD5 = "805caa03e8a30fd6ff7892f32ed5a9f4";   // Helix_Floor_v3.80.0_0x7d01f5efb.hxf
var NAMES_CSV = "helix-floor/names/real_names.csv";
var SPLASH = "helix-floor/floor/splash/unbound_boot.png";

// A mix is a letter per toggle that is on: S boot screen, P NAM Pedal + NAM Lite 16 / 14, M meter and Focus View,
// N real-gear names, L the new screens (Look A, helix-floor/floor/stage_look.py; needs M), F NAM Full (not with P),
// I the IR/NAM filter (helix-floor/floor/ir_filter.py), V live look, a preview (the bridge port 0x03F1 with its reply
// lock, bridge_port.py, and per-block looks, block_look.py; needs M).
// (P builds the extra NAM blocks together: the layer code is laid out for the pedal kernel.)
var REFERENCE = {        // mix -> MD5 of its PC build (build_floor2.py <stock> --mix <mix>): builder_references.py writes it
  "": "a28a1df52546d09be50d4ba0d1ee74eb",
  "S": "0c20e825c932cf000e470057c445b005",
  "P": "1ed579133c35481bad1a6dce982fd92b",
  "M": "b17cef5bf1f32048aa0fa52335889b25",
  "SP": "14c85417657a9f552369fd0f1df815a0",
  "SM": "205cbab71831cdeee5e59406129a7efb",
  "PM": "92ab901faf0e2bc372fbd4d86c370d6e",
  "SPM": "ab316068e04d1e6febb3d61d4eeea86f",
  "N": "7e29975c2c0c681e6c81e761e670da3a",
  "SN": "3a705311b8d82dfb4270a17c1e5a2d2c",
  "PN": "b24e7b02cdfec0622081d850daa204aa",
  "MN": "3aecd0eed64f2f37fc07238441caa951",
  "SPN": "0763e4d6429fac1bb74765c1cd99e652",
  "SMN": "183b6111172f71d92bbab47c98711721",
  "PMN": "73f3f8822a7d9e312075edd87276111d",
  "SPMN": "1674d60df5c52586982d476458e499a5",
  "ML": "29f381c5316aab001083799293d16614",
  "SML": "715b654cddd8904b0415aef1ec3aed2f",
  "PML": "c57b4cc81d94766a1ae227bcd174030d",
  "SPML": "978287904f54b87e079ca0e883b35bcb",
  "MNL": "7ef083f0d2bc4899a6f5b459309072f9",
  "SMNL": "859e70ab18ef1e1b5b614488c780bc24",
  "PMNL": "5a63dcf4a6cc762f360ea06b803ccedf",
  "SPMNL": "0522b5bc512cfc2b1f30792a8c3aee96",
  "F": "ea42e35a6a176ec29329bfd604012ffb",
  "SF": "a957e4ab93d0625de7bcb251958361b0",
  "MF": "0044abb19b3b4e32dec9d18caa003772",
  "SMF": "5431c06a88dd289631c4f0189a1c265f",
  "NF": "9e932edfa88fd433907e4c5910bcbe22",
  "SNF": "8e8e09665df0245a66aa6c53b49ab79e",
  "MNF": "009e257ea5b207cd17f7e1cc7f15a40f",
  "SMNF": "475850c24c4a2ce469cc29940f534abe",
  "MLF": "b52658557c3b9ae5ac93e96591e694e2",
  "SMLF": "d728aaa56a8493b86f2f9952a322abf4",
  "MNLF": "02ae8729861468c36594c0dd0a7f83ed",
  "SMNLF": "43b66da9af8132514774fc02b4e0342d",
  "I": "f7f422a5df523bf4dcd77d1318da60df",
  "SI": "a14e05869086099f92308f7d3f1d3ae7",
  "PI": "81aca87e1eb934a24f3365f1a4f15e70",
  "MI": "a09bc50c988585486371b9408f43f2db",
  "SPI": "71d5a5365e9c46896e364a6c666be1ed",
  "SMI": "b6612c8c836e3775d12ff1f1b46143b9",
  "PMI": "85ded441fd1a9ef480cf6e787b60eea5",
  "SPMI": "ea979487ea0585ca541347123e14bc55",
  "NI": "d0127f932405b402985c7c0832b654ab",
  "SNI": "db384cefd1e6503a6ea2aacd151ef5d3",
  "PNI": "20189f5f759f62b14b6cc7d00007ca34",
  "MNI": "7d79a4860c7d99f3169f4faa2b8810d1",
  "SPNI": "fa4d924d6d794afbd8f42673de5b1339",
  "SMNI": "a767b666fd83bb6cff7f68fc8a24fab1",
  "PMNI": "e4ea939ae72966936478185530e3e463",
  "SPMNI": "bda9f35f50388685061d81a20584882e",
  "MLI": "14c1be2a598f5ceb46fe1ca6d1e7cbca",
  "SMLI": "56ad4343354b2d6314c00502f02b87c2",
  "PMLI": "66c416df4dd377b2d8b5a7a9991424fc",
  "SPMLI": "53bcc207c04348810351fbf383faf0cc",
  "MNLI": "68c3b6c4e723f91de47487e8e7ed58e8",
  "SMNLI": "783a028f4b1eb39cb659cff69fed379e",
  "PMNLI": "3d25bb5fe38c4255f003a6f3cac5f098",
  "SPMNLI": "c9ae96dd535d588fa03c5d9cec979e03",
  "FI": "d6ff57b5f75a39b04fb01757b40c1c9a",
  "SFI": "b0d9d22f6a0a496a42b70dfc8a564f59",
  "MFI": "1eb286a8b7743630b8195242fa88fa88",
  "SMFI": "f59968300c3b8c0df54ee27cb6df86ed",
  "NFI": "d6d88fbfd102e5a4167988d45dff4e5a",
  "SNFI": "fde030b23adce5138ee3bb1019732068",
  "MNFI": "34839f3376a9fe62547aef415205f378",
  "SMNFI": "d1ad10d7372b1ebc0a7fcb35a32e8559",
  "MLFI": "12198a676ffdcecd7bd31a1d11aba6cd",
  "SMLFI": "6d4e2528a57a67afc62004b4ad389693",
  "MNLFI": "3b888eeb32a247019a9d4f7a67e0049f",
  "SMNLFI": "b7b559a82cbfc3dc1e6f6eb618cd7630",
  "MV": "8b981cef4fd44f68afb6113f4ccb98f2",
  "SMV": "37d68b6edebb9232b9de9355b1f5d559",
  "PMV": "b25c670743f6971272a06007715d037f",
  "SPMV": "66a8e9b394eb9f31066dbf4d4afed790",
  "MNV": "16ba4422c0fae249c450c8791fcde8a3",
  "SMNV": "5ba70f591986c6efa138e0d57aca412a",
  "PMNV": "481ec63dc5abf5ddf55e265e0b2f99eb",
  "SPMNV": "213222572e5c17b7f9b9d329ac78fcda",
  "MLV": "eb99ad063af4beffd7bb50c38bd46f38",
  "SMLV": "63e298dbd093fafc2b7646e59c2028be",
  "PMLV": "dae91970959cb9c97956f9ae948f0731",
  "SPMLV": "33ffc18dd1e2ae8661a311df44ad62b7",
  "MNLV": "b52a83d25cd511b0426c4272279eecce",
  "SMNLV": "044d743258bd772a631983d839fda756",
  "PMNLV": "bb6c9b20a0e5870c942f29ded85b789e",
  "SPMNLV": "f05df53fffbe6cba23fb0cac04d2e9e9",
  "MFV": "3bcf9a1c5b2cc1f647efacaba9a5aef7",
  "SMFV": "c8811de827dd82b7d44e24a6d2246102",
  "MNFV": "73cb43e943be620c13497ed297758f85",
  "SMNFV": "107403eb1f81b555086139aba49ce649",
  "MLFV": "ccc1115b276854651b37971657bd0f7b",
  "SMLFV": "b41a96ca745dc85bdef401687504a241",
  "MNLFV": "badd81dbc4b3e8e0279e8d6a23f6186d",
  "SMNLFV": "d5e38c9a71d585e1f68d9aecd6d55905",
  "MIV": "967b50b94af436b889efd6e8a7e493ba",
  "SMIV": "8455eb6c0c0092d4f9d73f8da1748635",
  "PMIV": "86c216172c1b8675578cba8e87bd8d7d",
  "SPMIV": "47fa6c300c292c7dc0246307b6f2588c",
  "MNIV": "0ec861ef7309b4f95e7fbc23fb2c76bb",
  "SMNIV": "6ed561a6bd437ff420737e335d3bbfae",
  "PMNIV": "ada30be0a7d724a757795b81245d1abe",
  "SPMNIV": "53e1677ccfa6970b4dc080980eecddea",
  "MLIV": "83544c7cbb233b0a2fcfd0c46031886b",
  "SMLIV": "9ae79332d8d5facc1f1de317017a8170",
  "PMLIV": "87217730c655da666fceeb400af317df",
  "SPMLIV": "d47e28c74aab6d192349b0c9ce254359",
  "MNLIV": "4b04456edff81172cc2b2687513a2ab4",
  "SMNLIV": "523d4cb10a48cc07b94209f0011aa504",
  "PMNLIV": "1ea3bf76a4d4b0379e0eb69590cc2c1a",
  "SPMNLIV": "8af384c44a51c5b92b0ea58a43490895",
  "MFIV": "c228387109d69eeadfa0bd2fc6591d18",
  "SMFIV": "c9ef50178acdb49acc5c1a628795f2e4",
  "MNFIV": "c8d3adcea92ea35d24690c3d149fc889",
  "SMNFIV": "73d540b8a74d15bdda89a2f6e7a504f8",
  "MLFIV": "68a48d43359c84bec602248b594fa38e",
  "SMLFIV": "869c3c3405f858082c3adf6c681f7fb1",
  "MNLFIV": "efb33e320590c5e6becf513fe38deaa7",
  "SMNLFIV": "6f2f83bfd022fb9a5181d6e5c51f7610",
};
var TESTED = {          // mix -> MD5 of the build that was run on a Helix Floor (none at present)
};
// The fingerprint of what the builds read (SOURCES, FULL_SOURCES, NAMES_CSV, SPLASH, BASE_ENV, TOGGLE_ENV; build_floor2.py)
// when REFERENCE was made.
// tests/test_floor_web_build.py fails when they change: rebuild the table with helix-floor/scripts/builder_references.py.
var INPUTS_SHA256 = "4b0a3f269ca936c3d0351727b30d7f4aef3120f15a8a0edb458ddcfa12889cbb";

// Every build: the faster two-NAM kernel layout, the DSP rewrites, the editor's screen mirror, the stopped-clock fix, the
// Powercab volume (off until a cab's source is set on the Floor), the model tables in SDRAM and the captures store in the cave hole they leave (helix-floor/floor/stage_store.py; NAM
// Full: build_floor2.py --mix's own store). Without NAM Full the store is the lite store's release (build_floor2.py
// store_mix_env: the Lite kinds, the store's title, the Lite kernels on the pool, the release profile), so the NAM A2
// Lite, NAM Pedal and NAM Lite 16 / 14 blocks play their captures from the store.
// (NAM Full: its own kernel and models replace the layout's, and --full sets its own profile: FULL_DROPS; build_floor2.py
// --mix adds the DSP rewrites.)
var BASE_ENV = {
  NAM_KERNEL: "nam_floor5", NAM_MAX_BLOCKS: "16", NAM_DIAG: "1",      // NAM_DIAG: no simulator check
  NAM_PAIR: "1", NAM_NOSENT: "1", NAM_LB_B0: "2", NAM_DSP_COST: "3250",
  NAM_SCREEN_MIRROR: "1", NAM_CLK_STOP: "1", NAM_PC_VOLUME: "1",
  NAM_TABLES_SDRAM: "1", NAM_STORE_CMD: "1", NAM_STORE_EMMC: "1",
  NAM_STORE_LITE: "1", NAM_STORE_TITLE: "1", NAM_LITE_POOL: "1", NAM_RELEASE: "1",
};
var TOGGLE_ENV = {
  pedal: { NAM_PEDAL: "1", NAM_LAYERS: "1" },        // NAM Pedal, NAM Lite 16 and NAM Lite 14
  meter: { NAM_DSP_METER: "1", NAM_FOCUS_VIEW: "1", NAM_EMMC_ART: "1" },
  names: { NAM_NAMES: "/work/names.csv" },
  full: {},                                          // NAM Full (build_floor2.py --mix: its --full image)
  filter: { NAM_IR_FILTER: "1" },                    // IR/NAM filter: knob 1 of IR and NAM blocks keeps to slots of their kind
  live: { NAM_BRIDGE_PORT: "1", NAM_BLOCK_LOOK: "1" },  // live look: HX Edit Unbound's tools beside HX Edit, per-block looks
};
var FULL_DROPS = ["NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_DSP_COST",            // (build_floor2.py MIX_FULL_DROPS)
                  "NAM_STORE_LITE", "NAM_STORE_TITLE", "NAM_LITE_POOL", "NAM_RELEASE"];  // (its store_mix_env: not with F)

// What the build reads, relative to the repository root (the page sits in floor-web/).
var SOURCES = [
  "helix-floor/floor/upstream.py",
  "helix-floor/floor/arm_guards.py",
  "helix-floor/floor/ir_title.py",
  "helix-floor/floor/screen_mirror.py",
  "helix-floor/floor/dsp_meter.py",
  "helix-floor/floor/focus_emmc.py",
  "helix-floor/floor/block_look.py",
  "helix-floor/floor/bridge_port.py",
  "helix-floor/floor/clk_stop.py",
  "helix-floor/floor/ir_filter.py",
  "helix-floor/floor/settings.py",
  "helix-floor/floor/powercab_vol.py",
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
  "helix-floor/floor/stage_main.py",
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
  "helix-floor/floor/m4/block_look.bin",
  "helix-floor/floor/m4/block_look.json",
  "helix-floor/floor/m4/bridge_port.bin",
  "helix-floor/floor/m4/bridge_port.json",
  "helix-floor/floor/m4/ir_filter.bin",
  "helix-floor/floor/m4/ir_filter.json",
  "helix-floor/floor/m4/ir_filter_lite.bin",         // (NAM_STORE_LITE's variant: every build)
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
  "helix-floor/floor/m4/nam_store_cmd_lite.bin",     // (NAM_STORE_LITE's variants: every build)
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
  "tools/hxf.py",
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
  "helix-floor/floor/fn1_arm_facts.py",
  "helix-floor/floor/fn1_layout.py",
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
  "helix-floor/floor/fullnam_guard.py",
  "helix-floor/floor/fullnam_lock.py",
  "helix-floor/floor/fullnam_route.py",
  "helix-floor/floor/nam_full2_floor.py",
  "helix-floor/floor/nam_full_floor.py",
  "helix-floor/floor/nam_full_raw.py",
  "helix-floor/floor/nam_full_simd.py",
  "helix-floor/floor/stallmap.py",
  "helix-floor/floor/t2_layout.py",
  "helix-floor/floor/fn_chip_pre.py",                 // (fn6a_images reads its text)
  "helix-floor/floor/auto/floor_emmc.py",            // (fn6c_checks reads its store constants from its text)
  "helix-floor/floor/m4/nam_afb.bin",
  "helix-floor/floor/m4/nam_afb.json",
  "helix-floor/floor/m4/nam_afb_lite.bin",
  "helix-floor/floor/m4/nam_afb_lite.json",
  "helix-floor/floor/m4/nam_title.bin",
  "helix-floor/floor/m4/nam_title.json",
];

var DRIVER = [
  "import contextlib, hashlib, io, os, runpy, sys",
  "os.chdir('/repo')",
  "sys.modules['capstone'] = None          # (listing only; not in Pyodide)",
  "def setenv(pairs):",
  "    for k in [k for k in os.environ if k.startswith('NAM_')]:",
  "        del os.environ[k]",
  "    os.environ.update(pairs)",
  "    # the stages' modules read NAM_* when first imported: forget them, so each build sees its own toggles",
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
    (o.full ? "F" : "") + (o.filter ? "I" : "") + (o.live ? "V" : "");
}

// The build's environment (build_floor2.py --mix sets the same: MIX_BASE_ENV, MIX_TOGGLE_ENV, MIX_FULL_DROPS)
function envOf(o) {
  var env = Object.assign({}, BASE_ENV);
  if (o.full) FULL_DROPS.forEach(function (k) { delete env[k]; });
  Object.keys(TOGGLE_ENV).forEach(function (k) { if (o[k]) Object.assign(env, TOGGLE_ENV[k]); });
  return env;
}

async function build(stock, options) {
  if (options.full && options.pedal) throw new Error("NAM Full already includes NAM Pedal and Lite blocks: switch NAM Pedal and Lite blocks off.");
  if (options.look && !options.meter) throw new Error("The new screens need the DSP meter and Focus View: switch it on too.");
  if (options.live && !options.meter) throw new Error("Live look needs the DSP meter and Focus View: switch it on too.");
  var mix = mixOf(options), n = 0;
  var total = options.full ? 2 : 8 + (options.splash ? 1 : 0) + (options.look ? 1 : 0);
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
