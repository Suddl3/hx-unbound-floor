#!/usr/bin/env python3
"""NAM Full's part of build stage E (the main program). stage_main.py loads this module, by importlib, only when
NAM_FULL=1; a build without it never reads this file or the modules it imports.

What it adds to stage_main (the caller passes what it owns; nothing here imports stage_main at import time):
- the settings: NAM_DISPLAY (another display name for the NAM model), NAM_FULL_COST, NAM_FN6A, NAM_FN6B (configure);
- NAM_FN6A=1: three NAM models. The main row is NAM A2 Lite (HD2_AmpNAMLite, the first free id 380, 3,250 (3,600 in the Full-only fallback), "NAM A2 Lite":
  NAM_DSP_COST / NAM_DISPLAY must be unset or those values); the extras are NAM A2 Full (383, 100) and the engine (517,
  7,500 in Table 1: PRE adds nothing for it, a one-character name, Table 2 counts 1 / n / n: one knob shown, Model; its
  browser item in the NAM folder only, last, and not listed once the boot stub has run: hide_engine). ir_title names
  380 only and the screen mirror goes after segment 1 (as with any extra model). stage_model must have added
  HD2_AmpNAMA2Full and HD2_AmpNAMEngine; with fn1_arm_facts.fn_all_blocks() also NAM Pedal (768), NAM Lite 16 (516) and
  NAM Lite 14 (572) after the engine in the tables (before it in the NAM folder), as stage_main's rows of those blocks
  (fn_all_rows), and only NAM_555 is refused; PRE then takes the three as the Lite kind (fullnam_cost.pre_kind on the
  six symbols) and the info module's room holds six blocks (fn6a_blocks);
- the tables' hole's rooms at its end (fullnam_route.fn_hole): the IR filter (put_filter), below it the editor info
  module (info_place / put_info), which stage_main puts there instead of after segment 1, and below that, in a mix
  whose features declare on-unit settings, the settings module (settings_place) with the Powercab volume module's bytes
  behind it, in the same room;
- the cave items (cave_items): the record-reset guard (fullnam_guard.py; the allocator call in insertBlock,
  0x28118924, 8 bytes, jumps to it) and, with NAM_FULL_COST=1, the budget pre-hook PRE (fullnam_cost.py; the stock budget
  check 0x28135070 jumps to PRE, and PRE to HOOK), after every other cave item. With NAM_FN6A=1 the guard resets Full
  and the engine on DSP 1 (fullnam_guard.GUARD_DOC_FN6A), PRE is fullnam_cost.build_fn6a, and both go into FN's seg0
  block at the start of the tables' hole (fullnam_route.fn6a_place: the guard, PRE, then the route block that
  fullnam_route.apply_e0_fn6a writes), over the hole's zeros: the cave does not grow for them;
- NAM_FN6B=1 (with NAM_FN6A=1): one NAM A2 Lite beside NAM A2 Full on DSP 0, PRE's two Lite-count compares at
  fullnam_cost.LITES_WITH_FULL = 1 (fullnam_cost reads NAM_FN6B at import, so every PRE rebuild in the process agrees);
  nothing else changes (the route and the lock key on Full 383 and the engine 517);
- the ARM modules (below): the step after the lock, in the tables' hole after it.

Names (FULLNAMn / FNn name a component of the Full build, in the order the pieces were added; they are not images):
FULLNAM1 = the base Full kernel (nam_full_floor), its layout (fn1_layout) and the record-reset ARM guard
(fullnam_guard); FULLNAM2 = the round trip DSP 0 -> DSP 1 -> DSP 0 (nam_full2_floor, fn2_layout, the base endpoint EP0
of fn2_ep); FULLNAM3 = the budget pre-hook PRE (fullnam_cost) and the knobs endpoint (NAM_EP_KNOBS); FULLNAM4 = part R,
the automatic routing (fullnam_route), PRE's rule G and the automatic-latency endpoint (NAM_EP_AUTOLAT); FULLNAM5 = the
engine lock (fullnam_lock), the stereo routing and the endpoint's fix B (NAM_EP_FIXB). FN6a = the swap between Lite
and Full (the island, the unhook, the chains: fn6a_*; NAM_FN6A); FN6b = Lite beside Full (fn6b_*; NAM_FN6B); FN6c = the
release set: the DSP switches (NAM_NO_POKE, NAM_TONE, NAM_FLOOD_RIDE, NAM_POLARITY, NAM_AFB) and the ARM modules
(fn6c_*; build_floor2.py --full).

The mix (check_mix): NAM Full needs NAM_TABLES_SDRAM=1 (the model tables in SDRAM, a hole of zeros in the cave; FN's
seg0 block uses that hole). With NAM_DSP_METER=1 meter_pad puts the meter at its place in Look A's prebuilt layout,
METER_AT, after the IR title (the title stays at the hole's end).

The hooks, in the order stage_main calls them: configure, check_mix, check_settings, meter_pad, cave_items,
patch_sites, log_lines, hole_rooms (stage_main.verify), verify.
"""
import os
import struct
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import arm_guards  # noqa: E402
import unbound_info  # noqa: E402
import fullnam_guard  # noqa: E402
import fullnam_cost  # noqa: E402
import nam_cost  # noqa: E402
import model_names  # noqa: E402

E_MAIN = 0
CAVE = arm_guards.CAVE
FULL_COST = os.environ.get("NAM_FULL_COST") == "1"
FN6A = os.environ.get("NAM_FN6A") == "1"
FN6B = FN6A and os.environ.get("NAM_FN6B") == "1"
FN6A_ENGINE_DISPLAY = "-"
# NAM_FN6A's Table 1 costs (configure). The Lite's is nam_cost's default for the build: 3250 in the release and debug
# profiles (the Lite kernels image L measures, 2026-12-16), 3600 in the Full-only fallback (no Lite pool; its bytes stay).
FN6A_COSTS = {"lite": nam_cost.default("NAM_DSP_COST", os.environ), "full": 100, "engine": 7500}


def _fn6a_blocks():
    import fn1_arm_facts as F
    return tuple((F.FN6A_PIDS[k], FN6A_COSTS[k]) for k in ("lite", "full", "engine"))


FN6A_BLOCKS = _fn6a_blocks()       # (preset id, DSP cost) of the three, in the info module's order
# fn1_arm_facts.FN_ALL_BLOCKS (NAM Full with every NAM block): the rows configure adds after Full and the engine, as
# stage_main's NAM Pedal / NAM Lite n rows: (fn1_arm_facts.FN_ALL_NAMES key, display name, the cost's variable)
FN_ALL_ROWS = (("pedal", "NAM Pedal", "NAM_PEDAL_COST"), ("l16", "NAM Lite 16", "NAM_LITE16_COST"),
               ("l14", "NAM Lite 14", "NAM_LITE14_COST"))


def fn_all_blocks():
    """fn1_arm_facts.fn_all_blocks(), now (the one switch: stage_model adds the six models by it; FN_ALL_BLOCKS in
    a NAM Full build, NAM_FULL=1, of a lite profile, never in the fallback profile without the lite store)."""
    import fn1_arm_facts as F
    return F.fn_all_blocks()


def fn_all_rows():
    """FN_ALL_BLOCKS' three extra rows (internal name, display name, preset id, DSP cost), the costs as stage_main
    reads them (nam_cost.DEFAULTS, the variable overriding; configure refuses a NAM Full build whose costs are not
    the defaults)."""
    import fn1_arm_facts as F
    import nam_cost
    return [(F.FN_ALL_NAMES[k], disp, F.FN_ALL_PIDS[k], int(os.environ.get(var, nam_cost.DEFAULTS[var])))
            for k, disp, var in FN_ALL_ROWS]


def fn6a_blocks(every=None):
    """(preset id, DSP cost) of NAM Full's blocks in the info module's order (stage_main's: the main row, then the
    extras as configure gives them): FN6A_BLOCKS, with FN_ALL_BLOCKS then fn_all_rows' three. every: None, the switch
    in force (fn_all_blocks()); else whether the blocks are the six (a reader of an image: fullnam_route.image_every)."""
    every = fn_all_blocks() if every is None else every
    return FN6A_BLOCKS + (tuple((pid, cost) for _, _, pid, cost in fn_all_rows()) if every else ())


def check_hole_read_back(im, hole):
    """stage_main.verify: what a reader takes from the built image (fullnam_route.image_every, image_hole_end,
    image_fn_hole: its Table 1's rows, the tables' span) is what this build laid out from the switch in force."""
    import fullnam_route
    assert fullnam_route.image_every(im) == fn_all_blocks(), "the image's Table 1 does not hold the blocks of the switch in force"
    assert fullnam_route.image_hole_end(im) == hole[1], \
        f"the hole's end read back from the image ({fullnam_route.image_hole_end(im):#x}) is not the build's ({hole[1]:#x})"
    assert fullnam_route.info_room(fullnam_route.image_every(im)) == fullnam_route.info_room(), "the info module's room"


def fn6a_keys():
    """The FN models' keys in stage_main's order (the main row, then the extras): lite, full, engine, with
    FN_ALL_BLOCKS then pedal, l16, l14."""
    return ("lite", "full", "engine") + (tuple(k for k, _, _ in FN_ALL_ROWS) if fn_all_blocks() else ())
# Look A's prebuilt boot code for the meter's dm_cfg 0x1001FB34 (m4/look_a.json boot["0x1001fb34"]): the DSP meter
# module at 0x1001F484 (dm_cfg = the module + 0x6B0, dsp_meter.load())
METER_AT = 0x1001F484
# The tables' hole's end with NAM Full's three models (the cave span of Table 1, Table 2 and the browser lists, which
# are in SDRAM). Each more model makes that span 200 B longer; six would put the IR title 256 B past METER_AT. The
# hole does not need the room, so with FN_ALL_BLOCKS it ends here whatever the tables span (hole_end): the title, the
# meter and the rooms at the hole's end stay at the three-model places.
HOLE_END = 0x1001F2E4


def hole_end(span_end, every=None):
    """The tables' hole's end from the end of the tables' cave span: the span's end, or with every NAM block HOLE_END
    (the span is longer by the three more models' rows; the cave is cut there). One rule for stage_main.sdram_tables,
    which lays the cave out (every None: the switch in force, fn_all_blocks()), and fullnam_route.image_hole_end, which
    reads it back from an image (every: what the image's Table 1 holds, fullnam_route.image_every; stage_main.verify
    asserts the two agree on the image it built)."""
    if not (fn_all_blocks() if every is None else every):
        return span_end
    assert HOLE_END <= span_end and HOLE_END % 4 == 0, f"the tables' span ends {span_end:#x}, before {HOLE_END:#x}"
    return HOLE_END


def Image(e0):
    """stage_main.Image, read when first used (stage_main imports this module, not the other way round)."""
    import stage_main
    return stage_main.Image(e0)


# ---- the hooks stage_main calls -------------------------------------------------------------------------------------

def configure(pedal, layers, e555, dsp_cost, display, name, extras):
    """The module-level settings: -> (display name, extras) for stage_main. NAM_DISPLAY replaces the display name (the
    NAM model's internal name and symbol stay). NAM_FN6A=1 asserts its settings and replaces the extras with Full and the
    engine: (internal name, display name, preset id, DSP cost, folder only, Table 2 display count); with
    fn1_arm_facts.FN_ALL_BLOCKS, then NAM Pedal, NAM Lite 16 and NAM Lite 14 (fn_all_rows, whatever NAM_PEDAL / NAM_LAYERS
    say: stage_model adds the six models either way; a row stage_main passes in must be the same) and only NAM_555 is
    refused. Their costs are nam_cost.DEFAULTS' (the main row's is nam_cost.default's: 3,250, the Full-only fallback's 3,600): NAM_PEDAL_COST / NAM_LITE16_COST /
    NAM_LITE14_COST naming another value is refused."""
    display = os.environ.get("NAM_DISPLAY", display)
    if FN6A:
        import fn1_arm_facts as F
        assert FULL_COST, "NAM_FN6A=1 needs NAM_FULL=1 and NAM_FULL_COST=1"
        every = fn_all_blocks()
        if every:
            assert not e555, "NAM_FN6A excludes NAM_555"
            rows = fn_all_rows()
            assert all(tuple(x) in rows for x in extras), f"the extras {extras} are not NAM Full's {rows}"
            want = {disp: nam_cost.DEFAULTS[var] for _k, disp, var in FN_ALL_ROWS}
            assert {r[1]: r[3] for r in rows} == want, \
                f"NAM_FN6A: the NAM Pedal / NAM Lite 16 / NAM Lite 14 rows cost {want} (nam_cost.DEFAULTS; unset " \
                f"NAM_PEDAL_COST / NAM_LITE16_COST / NAM_LITE14_COST), not {[(r[1], r[3]) for r in rows]}"
        else:
            assert not (pedal or layers or e555), "NAM_FN6A excludes NAM_PEDAL, NAM_LAYERS and NAM_555"
        assert dsp_cost == FN6A_COSTS["lite"] and display == "NAM A2 Lite" and name == F.FN6A_LITE_NAME, \
            f"NAM_FN6A: the main row is NAM A2 Lite at {FN6A_COSTS['lite']:,} (unset NAM_DSP_COST / NAM_DISPLAY)"
        extras = [(F.FN6A_FULL_NAME, "NAM A2 Full", F.FN6A_PIDS["full"], FN6A_COSTS["full"], False, None),
                  (F.FN6A_ENGINE_NAME, FN6A_ENGINE_DISPLAY, F.FN6A_PIDS["engine"], FN6A_COSTS["engine"], True, 1)] + \
            (rows if every else [])
    return display, extras


def check_mix(tables_sdram):
    """stage_main's mix with NAM Full (at its import): tables_sdram = NAM_TABLES_SDRAM=1."""
    assert tables_sdram, ("NAM_FULL=1 needs NAM_TABLES_SDRAM=1: NAM Full's build puts the model tables in SDRAM and "
                          "uses the cave hole they leave (set NAM_TABLES_SDRAM=1; build_floor2.py --full sets it)")


def meter_pad(at, meter):
    """The cave's zeros from `at` (the end of the IR title) to METER_AT, so that the DSP meter module, the next cave
    item, starts at Look A's prebuilt place: b"" without the meter (meter False)."""
    if not meter:
        return b""
    assert at % 4 == 0 and at <= METER_AT, f"the cave is at {at:#x}, past the meter's place {METER_AT:#x}"
    return bytes(METER_AT - at)


def check_settings():
    """main()'s checks of the settings that need no image: NAM_FN6B needs NAM_FN6A, and the FN6c switches' Needs column
    (the FN6c ARM step itself is fn6c_apply_l6ia, after the lock)."""
    assert os.environ.get("NAM_FN6B") != "1" or FN6A, "NAM_FN6B=1 needs NAM_FN6A=1 and its settings"
    fn6c_switches()


def into_hole(cave, va, code):
    """Write `code` over the cave's zeros at va (word aligned, inside the cave's bytes so far), in place."""
    o = va - CAVE
    assert va % 4 == 0 and 0 <= o and o + len(code) <= len(cave) and not any(cave[o:o + len(code)]), (
        f"{va:#x}..{va + len(code):#x} is not zeros in the cave")
    cave[o:o + len(code)] = code


def put_filter(cave, hole, code):
    """NAM_IR_FILTER=1 beside NAM Full: the filter module into the tables' hole's last bytes (fullnam_route.filter_place),
    over its zeros, past FN's tail, in place; it is never put after segment 1. cave: the cave's bytes so far; hole:
    stage_main's (start, end, ...). -> its address."""
    import fullnam_route
    assert hole, "NAM Full has no tables' hole"
    va = fullnam_route.filter_place(hole[1])
    assert len(code) <= fullnam_route.filter_room() and va >= hole[0], f"the IR filter ({len(code)} B) does not fit the hole"
    into_hole(cave, va, code)
    return va


def info_place(hole):
    """The editor info module's place beside NAM Full (fullnam_route.info_place: its room in the tables' hole, below the
    IR filter's). hole: stage_main's (start, end, ...)."""
    import fullnam_route
    assert hole, "NAM Full has no tables' hole"
    return fullnam_route.info_place(hole[1])


def put_info(cave, hole, code):
    """The editor info module (unbound_info.build at info_place, command 0x4f) beside NAM Full: into its room in the
    tables' hole, over the zeros, in place; never after segment 1 (Look A's header follows segment 1). cave: the cave's
    bytes so far; hole: stage_main's (start, end, ...). -> its address."""
    import fullnam_route
    va = info_place(hole)
    assert len(code) <= fullnam_route.info_room() and va >= hole[0], f"the info module ({len(code)} B) does not fit its room"
    into_hole(cave, va, code)
    return va


def settings_place(fx, size):
    """The settings module's place beside NAM Full (settings.py; size: its built size, with the Powercab volume module's
    when the build has it, which stage_main puts right behind the settings module): the allocator's room for it in
    the tables' hole (fx.hole, fn_hole.Hole), reserved from the top, right below the info module's room
    (fullnam_route.fn_hole's "settings"): stage_main places it before FN's tail exists, and FN's tail, taken from the
    bottom up, stays below it (fullnam_route.image_fn_hole replays the room from the image). None without NAM_FN6A
    (#38's own placement: the cave, after segment 1, the reserve)."""
    if not (fx and fx.hole):
        return None
    return fx.hole.reserve("settings", (size + 3) & ~3)


def put_settings(cave, fx, va, code):
    """The settings module (settings.build at settings_place's address) into its room in the tables' hole, over the
    zeros, in place: no segment grows."""
    assert va == fx.hole.at("settings") and len(code) <= dict((n, b - a) for n, a, b in fx.hole.used())["settings"], \
        f"the settings module ({len(code)} B at {va:#x}) is not in its room in the tables' hole"
    into_hole(cave, va, code)
    return va


def cave_items(cave, put, new_ni, extras, pids, hole=None):
    """The guard and PRE. cave: the cave's bytes so far (grown in place), put(data): the cave's appender (-> the
    address); new_ni: the NAM model's symbol in this image; extras / pids: stage_main's; hole: stage_main's tables'
    hole (start, end, ...; NAM_TABLES_SDRAM). Without NAM_FN6A they are the cave's last items, after every other one.
    With NAM_FN6A they go into FN's seg0 block at the hole's start (fullnam_route.fn6a_place), written over the hole's
    zeros; the route block's place after PRE stays zeros (fullnam_route.apply_e0_fn6a writes it), and the whole block
    lies inside the hole. -> the state patch_sites / log_lines / verify take."""
    fx = SimpleNamespace(guard=None, pre=None, pasm=None, fn6a=None, hole=None, new_ni=new_ni, pids=pids)

    if FN6A:                                           # the three symbols (Full / engine, never Lite's), the placement
        import fn1_arm_facts
        import fullnam_route
        keys = fn6a_keys()                             # (with FN_ALL_BLOCKS also the Pedal and the Lite n blocks)
        assert len(pids) == len(keys) == 1 + len(extras), f"FN6a: {len(pids)} ids, {len(extras)} extras for {keys}"
        syms = dict(zip(keys, [new_ni] + [x[0] for x in extras]))
        fn1_arm_facts.fn6a_check(syms, dict(zip(keys, pids)))
        lwf = 1 if FN6B else 0                         # FN6b: one Lite beside Full on DSP 0 (PRE_DOC_FN6A)
        assert lwf == fullnam_cost.LITES_WITH_FULL, \
            f"fullnam_cost.LITES_WITH_FULL {fullnam_cost.LITES_WITH_FULL}, want {lwf}: NAM_FN6B must be set at its import"
        assert hole, "FN6a: no tables' hole (NAM_TABLES_SDRAM)"
        fx.hole = fullnam_route.fn_hole(hole[1])       # (the allocator: stage_main.verify reads its rooms)
        place = fullnam_route.fn6a_place(syms, pids[1], pids[2], hole=fx.hole)
        assert place["guard"] == hole[0] and place["end"] <= hole[1], \
            f"FN6a: FN's seg0 block {place} is not inside the tables' hole {(hex(hole[0]), hex(hole[1]))}"
        fx.fn6a = (syms, place, lwf)
    gva = fx.fn6a[1]["guard"] if fx.fn6a else CAVE + len(cave)
    # (new_ni: the NAM model's symbol in this image; FN6a: Full's and the engine's, never Lite's)
    ga = fullnam_guard.build(gva, fx.fn6a[0]["full"], fx.fn6a[0]["engine"]) if fx.fn6a else fullnam_guard.build(gva, new_ni)
    gcode = ga.assemble()
    fullnam_guard.check(ga, gcode)
    if fx.fn6a:
        into_hole(cave, gva, gcode)
    else:
        gput = put(gcode)                              # (the write is outside the assert: it runs under python -O)
        assert gput == gva
    fx.guard = (gva, gcode)
    if FULL_COST:                                      # NAM_FULL_COST=1: PRE after the guard (fullnam_cost.py)
        if fx.fn6a:                                    # FN6a's PRE (PRE_DOC_FN6A)
            s, place, lwf = fx.fn6a
            pva = place["pre"]
            assert pva == gva + ((len(gcode) + 3) & ~3)
            kind = fullnam_cost.pre_kind(s)            # (the Lite kind's other blocks, with FN_ALL_BLOCKS)
            pasm = fullnam_cost.build_fn6a(pva, CAVE, s["full"], s["engine"], s["lite"], lwf, **kind)
            pcode = pasm.assemble()
            fullnam_cost.check_fn6a(pasm, pcode, lwf, **kind)
            assert place["route"] == pva + ((len(pcode) + 3) & ~3)
            into_hole(cave, pva, pcode)
        else:
            pva = CAVE + len(cave)
            pasm = fullnam_cost.build(pva, CAVE, new_ni)
            pcode = pasm.assemble()
            fullnam_cost.check(pasm, pcode)
            pput = put(pcode)                          # (the write is outside the assert: it runs under python -O)
            assert pput == pva
        fx.pre, fx.pasm = (pva, pcode), pasm
    return fx


def patch_sites(im, fx):
    """The stock sites that jump into the cave items (stage_main has written the stock budget check's jump to HOOK):
    the budget check -> PRE, and the allocator call -> the guard."""
    if fx.pre:
        im.wr(arm_guards.TRAMP, fullnam_cost.tramp_bytes(fx.pre[0]))
    site = im.rd(fullnam_guard.PATCH_SITE, 8)
    assert site == fullnam_guard.PATCH_STOCK, f"{fullnam_guard.PATCH_SITE:#x} is not the stock allocator call: {site.hex()}"
    im.wr(fullnam_guard.PATCH_SITE, fullnam_guard.patch_bytes(fx.guard[0]))


def log_lines(fx, mtail):
    """The build log's lines for the cave items (fn2_checks / fn_arm_checks / build_floor2 read some back). mtail: the
    screen mirror's module is after segment 1."""
    log = []
    fg, pre, pids, new_ni = fx.guard, fx.pre, fx.pids, fx.new_ni
    if not fx.fn6a:
        log.append(f"FULLNAM1 guard: {len(fg[1])} B at {fg[0]:#x}; NAM symbol {new_ni:#x}; "
                   f"{fullnam_guard.PATCH_SITE:#x} -> ldr.w pc, [pc] ; .word {fg[0] | 1:#x} (back at {fullnam_guard.RET:#x})")
    else:
        s, pl_, lwf_ = fx.fn6a
        log.append(f"FN6a: Lite {s['lite']:#x} (id {pids[0]}), Full {s['full']:#x} (id {pids[1]}), engine "
                   f"{s['engine']:#x} (id {pids[2]}); seg0 block {pl_['guard']:#x}..{pl_['end']:#x} "
                   f"({pl_['end'] - pl_['guard']} B: guard, PRE, route {pl_['route']:#x}) at the tables' hole's start; "
                   f"screen mirror {'after segment 1' if mtail else 'in the cave'}")
        log.append(f"FN6a guard: {len(fg[1])} B at {fg[0]:#x}; Full / engine symbols {s['full']:#x} / {s['engine']:#x}; "
                   f"{fullnam_guard.PATCH_SITE:#x} -> ldr.w pc, [pc] ; .word {fg[0] | 1:#x}")
        log.append(f"FN6a PRE: {len(pre[1])} B at {pre[0]:#x} (OWN {fx.pasm.labels['own']:#x}); 0x28135070 -> ldr.w pc, "
                   f"[pc] ; .word {pre[0] | 1:#x} (PRE -> HOOK {CAVE | 1:#x}); the route block follows (part R)")
        if FN6B:
            log.append(f"FN6b: LITES_WITH_FULL {lwf_} (one NAM A2 Lite beside NAM A2 Full on DSP 0): PRE's two "
                       f"Lite-count compares cmp r0, #{lwf_}; every other byte as FN6a's")
        more = [k for k in s if k not in ("lite", "full", "engine")]
        if more:                                       # fn1_arm_facts.FN_ALL_BLOCKS: the Lite kind's other blocks
            beside = fullnam_cost.pre_kind(s)["layers_beside_full"]
            log.append("FN6a Lite kind: " + ", ".join(f"{k} {s[k]:#x} (id {pids[list(s).index(k)]})" for k in more) +
                       "; PRE takes each as a Lite; beside a Full on DSP 0: the NAM A2 Lite" +
                       (" or one NAM Lite n" if beside else " only") + " (the NAM Pedal never)")
    if pre and not fx.fn6a:
        log.append(f"FULLNAM3 budget pre-hook: PRE {len(pre[1])} B at {pre[0]:#x}; NAM symbol {new_ni:#x}; surcharge "
                   f"{fullnam_cost.SUR} on DSP 1; 0x28135070 -> ldr.w pc, [pc] ; .word {pre[0] | 1:#x} (PRE -> HOOK "
                   f"{CAVE | 1:#x})")
    return log


def hole_rooms(fx):
    """[(name, start, end)] in address order: the rooms the tables' hole's allocator handed out (fx.hole,
    fn_hole.Hole.used: with NAM_FN6A the guard, PRE and the route block's place from the hole's start, the settings
    module's, the editor info module's and the IR filter's rooms at its end; [] without NAM_FN6A, whose cave items are
    not in the hole). The only
    bytes stage_main.verify allows inside the hole (NAM_TABLES_SDRAM) besides zeros."""
    return fx.hole.used() if fx.hole else []


def verify(im, fx):
    """Read the cave items and their jumps back from an Image."""
    fg, pre = fx.guard, fx.pre
    assert im.rd(fg[0], len(fg[1])) == fg[1], "FULLNAM1 guard"
    assert im.rd(fullnam_guard.PATCH_SITE, 8) == fullnam_guard.patch_bytes(fg[0]), "FULLNAM1 guard window"
    if pre:
        assert im.rd(pre[0], len(pre[1])) == pre[1], "FULLNAM3 pre-hook"
        assert im.rd(arm_guards.TRAMP, 8) == fullnam_cost.tramp_bytes(pre[0]), "FULLNAM3 pre-hook's jump"


# ---- the ARM modules: a step after the lock ---------------------------------------------------------------------------
FN6C_DOC = """\
FN6c's ARM side is a step AFTER the lock (build_floor2 --full: stage_main, part R, the lock with NAM_AFB in the
environment, then fn6c_apply_l6ia on s4). stage_main's own output does not depend on these switches.
- the FN6c ARM tail, in the tables' hole from the lock's end (the lock and its HOLD word are fullnam_lock's), at the
  places fullnam_route.fn6a_place gives for the parts' sizes, each word aligned, written over the hole's zeros (no
  segment changes length): the 0x13 command module and the store core (nam_store, NAM_STORE_CMD / NAM_STORE_EMMC),
  AFB (nam_afb, NAM_AFB; writable local SRAM: its data words and listener live in it), the boot stub, the FN6c 0x4f
  table in its slot of TABLE_SLOT bytes (the most the table builder writes: the tail ends at the same place whatever
  the table's feat list, in the release and in the debug twin). Up to the hole's end less the IR filter's, the info
  module's and the settings module's rooms (fullnam_route.image_hole, filter_place, info_place, settings_place).
- the boot hook: 0x2811431c's join after `bl app_init2` (0x28114362; `mov r4, r0` at 0x28114366) is 0x28114368
  (mov r0, r4; add.w sp, sp, #0x208; pop {r4, pc}; word aligned; also the join of the three error paths, r4 < 0).
  Its 8 bytes become ldr.w pc, [pc, #0]; .word STUB | 1. The stub: r4 < 0 -> the stock code only; else the engine's
  hiding (hide_engine: the NAM folder's count word less one), nc_init (NAM_STORE_CMD), then AFB's init (NAM_AFB), then
  the three displaced instructions. 0x28114362 itself holds no
  8-byte jump: not word aligned, and 0x28114368 is a branch target.
- the store title module (nam_title, NAM_STORE_TITLE): fn_hole takes its place right after the table's slot (the
  hole's next free word); ir_title's caves (stage_main, the seg0 cave) send every block they do not take through two
  exit literals, caveA's NON_IR and caveB's B_RET (ir_title.exits): those two words become nt_title | 1 and
  nt_knob | 1 (title_words). The Full's inspector title then shows its Model's store slot name, as a User IR block's
  shows the IR name; every other block goes on as before. The relay at 0x28135078 keeps its form.
- the Full's knob filter (the title with NAM_IR_FILTER=1: stage_main put the IR / NAM slot filter, the Lite's id only,
  in the hole's last bytes): its two build-written words, if_pedal's word (if_full = the Full's id) and if_sb
  (nam_store.SB), are written (filter_full_words): the Full's Model knob then steps only through the store numbers whose
  name cache entry holds a capture, and a new Full block settles on the first. The filter's code and its six sites are
  unchanged; without the title, or without the filter (the knob window 0x2814ae30 stock), nothing is written.
- the info module (0x4f, in its room in the tables' hole below the IR filter's: fullnam_route.info_place) is replaced
  in place by its FN6c variant (unbound_info.build_fn6c, padded to the room): ui_more = nc_register | 1 (NAM_STORE_CMD;
  ui_regall calls it after 0x4f's registration: 0x13 on the librarian service), ui_tabp = the FN6c table
  (FN6C_FEATURES, the `store` map) in the tail.
  The trampoline at 0x280ee594 and ui_impl (the mirror's fm_regall) are unchanged.
All FN6c ARM switches off (NAM_AFB, NAM_STORE_CMD): nothing changes.
"""
FN6C_NEEDS = {"NAM_FN6C": "NAM_FN6B", "NAM_NO_POKE": "NAM_FN6C", "NAM_TONE": "NAM_NO_POKE",
              "NAM_FLOOD_RIDE": "NAM_FN6C", "NAM_POLARITY": "NAM_FLOOD_RIDE", "NAM_AFB": "NAM_FN6C",
              "NAM_STORE_CMD": "NAM_FN6C", "NAM_STORE_EMMC": "NAM_STORE_CMD", "NAM_STORE_DEBUG": "NAM_STORE_CMD",
              "NAM_STORE_TITLE": "NAM_STORE_EMMC", "NAM_STORE_LITE": "NAM_STORE_TITLE"}
FN6C_SWITCHES = tuple(FN6C_NEEDS)
TABLE_SLOT = (unbound_info.MAX_TABLE + 3) & ~3   # the FN6c 0x4f table's slot: table_fn6c refuses more than MAX_TABLE
TABLE_SLOT_LITE = (unbound_info.MAX_TABLE_LITE + 3) & ~3     # NAM_STORE_LITE's: the table with the store map's kinds marker
                                                             # (MAX_TABLE_LITE: 256 B, 48 B more than TABLE_SLOT)


def table_slot(lite=False):
    """The 0x4f table's slot: TABLE_SLOT (208 B), or TABLE_SLOT_LITE (256 B) with NAM_STORE_LITE; the title module right after
    the slot, and so every module placed after it, moves with it."""
    return TABLE_SLOT_LITE if lite else TABLE_SLOT
BOOT_CALL, BOOT_CALL_STOCK = 0x28114362, bytes.fromhex("7ff72bf80446")    # bl app_init2 (0x280933bc); mov r4, r0
BOOT_SITE, BOOT_STOCK = 0x28114368, bytes.fromhex("20460df5027d10bd")     # mov r0, r4; add.w sp, sp, #0x208; pop {r4, pc}
BOOT_FUNC, BOOT_FUNC_STOCK = 0x2811431C, bytes.fromhex("10b5adf5027d")     # push {r4, lr}; sub.w sp, sp, #0x208
APP_INIT2 = 0x280933BC
# The engine's hiding. The core's start-up scan (0x2813e6f4, from the core init 0x28137b04 that 0x2811431c calls before
# app_init2) reads every browser list up to its count and maps each item's preset id to the item (0x284e575c); the
# set-model path takes a block's type from that map (0x2813e408: a preset id with no item there gets type 0), so the
# route block's insert {0, 517, -1}, the lock's heal, an editor's set-model and a saved engine's preset load need the
# engine's item there. stage_main puts that item last in the NAM folder, inside the image's count; the boot stub then
# writes the folder's count word less one (it runs after the scan), and the browser and Look A, which read the count
# when they draw, list every NAM block but the engine. The item stays where the map points.
PID_ITEM_MAP, FOLDER_SCAN = 0x284E575C, 0x2813E6F4


def hide_engine(im, engine):
    """The engine's hiding in an Entry 0 (stage_main's output): [the NAM folder's count word, the count less one].
    Asserts the engine's item (model symbol `engine`) is in one list only, the NAM folder, and last there."""
    import stage_main as sm
    hits = []
    for idx in range(pa.E0_BLIST_SLOTS):
        lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
        mis = [im.u32(lp + 48 * k + 4) for k in range(lc if lp else 0)]
        if engine in mis:
            hits.append((idx, lc, mis))
    assert len(hits) == 1 and hits[0][0] // 4 == sm.FOLDER[0], f"the engine's item is not in the NAM folder only: {hits}"
    idx, lc, mis = hits[0]
    assert mis.index(engine) == lc - 1 > 0, f"the engine's item is not the NAM folder's last: {mis}"
    return [sm.BLIST_CNT_TAB + 4 * idx, lc - 1]
FULL_TABLE_BASE = 0x297FDE              # Full's table in DSP 1's DDR2 (tables_base, unchanged by FN6c)
FULL_TABLE_WORDS, FULL_TABLE_MAGIC, FULL_TABLE_COUNT = 13495, 0x464E4D31, 13492


def fn6c_switches(env=None):
    """{switch: on} for FN6C_SWITCHES; asserts the Needs column (FN6C_NEEDS) and NAM_STORE_DEBUG not in a release."""
    env = os.environ if env is None else env
    on = {k: env.get(k) == "1" for k in FN6C_SWITCHES}
    for k, need in FN6C_NEEDS.items():
        assert not on[k] or env.get(need) == "1", f"{k}=1 needs {need}=1"
    assert not (on["NAM_STORE_DEBUG"] and env.get("NAM_RELEASE") == "1"), "NAM_STORE_DEBUG is refused in a release build"
    return on


def fn6c_template(data):
    """The image's own Full table (13,495 words) from an L6IA's Entry 5 (Blob 0 at FULL_TABLE_BASE, as the A6 read
    of sector 0x101AD + 0xA4 holds it on the unit), checked for magic and count. nam_afb.build checks the rest."""
    import fn1_layout
    e5 = pa.get_entry_swapped(data, 5)
    w = struct.unpack("<%dI" % (len(e5) // 4), e5)
    ln, off = w[w[3]], w[w[3] + 1]
    k = off + FULL_TABLE_BASE - fn1_layout.BLOB0_DM
    t = list(w[k:k + FULL_TABLE_WORDS])
    assert FULL_TABLE_BASE + FULL_TABLE_WORDS <= fn1_layout.BLOB0_DM + ln, "Blob 0 ends inside the Full table"
    assert len(t) == FULL_TABLE_WORDS and t[0] == FULL_TABLE_MAGIC and t[1] == FULL_TABLE_COUNT, "not the Full table"
    return t


def _info_module(im):
    """The 0x4f module the trampoline at unbound_info.REGALL enters (ui_regall is its first byte), checked against
    the base binary -> (address, size, ui_impl, table bytes)."""
    tr = im.rd(unbound_info.REGALL, 8)
    assert tr[:4] in (bytes.fromhex("5ff800f0"), bytes.fromhex("dff800f0")), f"no trampoline at {unbound_info.REGALL:#x}"
    code, syms = unbound_info.load()
    va = (struct.unpack_from("<I", tr, 4)[0] & ~1) - syms["ui_regall"]
    assert tr == unbound_info.tramp(va + syms["ui_regall"]), "the info trampoline"
    impl, ln = struct.unpack("<II", im.rd(va + syms["ui_impl"], 8))
    have = bytearray(im.rd(va, syms["ui_table"]))
    have[syms["ui_impl"]:syms["ui_impl"] + 8] = code[syms["ui_impl"]:syms["ui_impl"] + 8]
    assert bytes(have) == code, "the info module is not unbound_info.bin"
    size = syms["ui_table"] + ((ln + 3) & ~3)
    raw = im.rd(va + syms["ui_table"], ln)
    assert im.rd(va + syms["ui_table"] + ln, size - syms["ui_table"] - ln) == bytes(size - syms["ui_table"] - ln)
    return va, size, impl, raw


def _boot_stub(base, inits, hide):
    """The boot stub at base: hide = hide_engine's [word, count] (stored first), inits [(name, address | 1)] in call
    order. -> (GuardAsm, code)."""
    word, count = hide
    assert 0 < count < 256, count
    a = fullnam_guard.GuardAsm(base)
    a.i("cmp r4, #0", 0x2C00)                          # a failed boot step (r4 < 0): the stock code only
    a.b("mi", "stock")                                 # (cmp with 0 clears V: mi == lt)
    a.litw(3, "k_hide")                                # the NAM folder's count word := the count less the engine
    a.i(f"movs r2, #{count}", 0x2200 | count)
    a.i("str r2, [r3]", 0x601A)
    for name, _ in inits:
        a.litw(3, name)
        a.i("blx r3", 0x4798)
    a.label("stock")
    a.i("mov r0, r4", 0x4620)                          # the three displaced instructions, as at BOOT_SITE
    a.i("add.w sp, sp, #0x208", 0xF50D, 0x7D02)
    a.i("pop {r4, pc}", 0xBD10)
    if len(inits) % 2:                                 # (code ends 2 bytes short of a word: a nop, never run, before the pool)
        a.i("nop", 0xBF00)
    a.align4()
    a.label("pool")
    a.word("k_hide", word)
    for name, va in inits:
        a.word(name, va)
    code = a.assemble()
    fullnam_guard.check(a, code)
    o = a.labels["stock"] - base
    assert code[o:o + len(BOOT_STOCK)] == BOOT_STOCK, "the stub's tail is not the displaced code"
    return a, code


def boot_tramp(stub):
    """ldr.w pc, [pc, #0]; .word stub | 1 (BOOT_SITE is word aligned: the literal is BOOT_SITE + 4)."""
    assert BOOT_SITE % 4 == 0
    return bytes.fromhex("dff800f0") + struct.pack("<I", stub | 1)


def fn6c_check_boot_site(im):
    """The boot site and its function are stock, and no branch lands inside the 8 bytes (only at BOOT_SITE)."""
    import fullnam_lock
    assert im.rd(BOOT_FUNC, len(BOOT_FUNC_STOCK)) == BOOT_FUNC_STOCK, "0x2811431c is not stock"
    assert im.rd(BOOT_CALL, len(BOOT_CALL_STOCK)) == BOOT_CALL_STOCK, f"{BOOT_CALL:#x} is not bl app_init2; mov r4, r0"
    assert im.rd(BOOT_SITE, 8) == BOOT_STOCK, f"{BOOT_SITE:#x} is not stock: {im.rd(BOOT_SITE, 8).hex()}"
    _, p2, l2, d2, _ = im.segs[2]
    hit = [hex(x) for x in fullnam_lock.branch_targets(d2, bytes(im.b[p2:p2 + l2])) if BOOT_SITE < x < BOOT_SITE + 8]
    assert not hit, f"a branch lands inside the boot site: {hit}"


def fn6c_apply_e0(e0, linfo, template=None, env=None):
    """_fn6c_apply_e0 with the settings module's presence (the info module's variant, the filter's room) taken from the
    image itself (settings.image_has_module), whatever this process's switches."""
    import settings
    with settings.assume(settings.image_has_module(Image(e0))):
        return _fn6c_apply_e0(e0, linfo, template, env)


def _fn6c_apply_e0(e0, linfo, template=None, env=None):
    """The locked Entry 0 (fullnam_lock.apply_e0's output) -> (Entry 0 with FN6c's ARM side, info,
    log). linfo: the lock's info (FN6a's: syms, the ids; with NAM_AFB its hold / scan0 / cens1 / getm / setm / map, and
    shadow). template: the image's Full table (fn6c_template; needed with NAM_AFB). env: the switches (os.environ by
    default; NAM_RELEASE=1 builds AFB with C_SELM 1, nam_afb.py: the release's Model = slot). FN6C_DOC. Every FN6c ARM
    switch off: e0 itself."""
    import nam_store
    import nam_afb
    import nam_title
    import fullnam_route
    env = os.environ if env is None else env
    sw = fn6c_switches(env)
    afb, cmd, emmc, title = sw["NAM_AFB"], sw["NAM_STORE_CMD"], sw["NAM_STORE_EMMC"], sw["NAM_STORE_TITLE"]
    # NAM_STORE_LITE (nam_store / nam_afb's lite variants, the kinds marker; both profiles, fn_profile.LITE): the store takes
    # Lites only where the Lite kernels read the pool the feed fills (NAM_LITE_POOL, fn_profile.LITE) and AFB runs the
    # feed: fail closed otherwise (a release with NAM_STORE_LITE and without NAM_LITE_POOL included).
    lite = cmd and nam_store.switches(env)["lite"]
    assert not lite or (afb and env.get("NAM_LITE_POOL") == "1"), \
        "NAM_STORE_LITE needs NAM_AFB (the Lite feed) and NAM_LITE_POOL (the Lite kernels read the pool)"
    assert not lite or (emmc and title), \
        "NAM_STORE_LITE needs NAM_STORE_EMMC and NAM_STORE_TITLE (the lite title module names the Lite blocks, the lite filter steps them)"
    # and the other side: the Lite kernels read the pool only where the lite store's feed fills it (else every Lite block is
    # silent; fn_profile.LITE sets the two together)
    assert lite or env.get("NAM_LITE_POOL") != "1", \
        "NAM_LITE_POOL needs NAM_STORE_LITE (with NAM_STORE_CMD, NAM_AFB): the Lite kernels would read a pool no feed fills"
    slot = table_slot(lite)
    assert afb == ("hold" in linfo), "NAM_AFB and the lock's HOLD go together (the lock was built with the other setting)"
    if not (afb or cmd):
        return e0, {}, ["FN6c ARM: NAM_AFB and NAM_STORE_CMD off: Entry 0 unchanged"]
    im = Image(e0)
    assert len(im.segs) == 4
    hole = fullnam_route.image_fn_hole(im, lite)      # (with the settings module's room when it is in the hole)
    ui_va, ui_size, ui_impl, ui_raw = _info_module(im)
    assert ui_va == hole.at("info") and ui_size <= fullnam_route.info_room(), \
        f"the info module {ui_va:#x} ({ui_size} B) is not in its room in the tables' hole {hole.at('info'):#x}"
    ui_size = fullnam_route.info_room()                # (its FN6c variant fills the room: the rest is its headroom)
    fn6c_check_boot_site(im)
    # the parts' sizes (each base independent), then their places: fullnam_route.fn6a_place on the image's hole (fn_hole)
    blocks, feat = unbound_info.unpack_table(ui_raw)
    traw = unbound_info.table_fn6c(blocks, feat, nam_store.store_table(lite) if cmd else None, env)
    if afb:
        lock = {k: linfo[k] for k in ("scan0", "cens1", "getm", "setm", "map", "hold", "shadow", "unlock", "last")}
        assert template is not None, "NAM_AFB needs the image's Full table (fn6c_template)"
        selm = 1 if env.get("NAM_RELEASE") == "1" else 0     # C_SELM: the release's Model = slot (nam_afb.py)
        acode = nam_afb.build(lock, template=template, selm=selm, lite=lite)
    metro = env.get("METRONOME") == "1"              # the metronome's M4 module (stage_metro.py), its init last
    if metro:
        import stage_metro
    names = (["nc_init"] if cmd else []) + (["afb_init"] if afb else []) + (["mc_init"] if metro else [])
    hide = hide_engine(im, linfo["syms"]["engine"])
    sizes = ([("cmd", len(nam_store.load("cmd", lite)[0]))] if cmd else []) + \
        ([("emmc", len(nam_store.load("emmc", lite)[0]))] if cmd and emmc else []) + ([("afb", len(acode))] if afb else []) + \
        ([("metro", stage_metro.m4_size())] if metro else []) + \
        [("stub", len(_boot_stub(0x1000, [(n, 1) for n in names], hide)[1])), ("table", len(traw))]
    assert len(traw) <= slot, f"the FN6c 0x4f table is {len(traw)} B, its slot {slot}"
    slots = [(n, slot if n == "table" else s) for n, s in sizes]     # (the table: its slot, not its length)
    p = fullnam_route.fn6a_place(linfo["syms"], linfo["full_pid"], linfo["engine_pid"], [("lock", linfo["size"])] + slots,
                                 hole)
    if title:                                          # (after the table's slot: the hole's next free word)
        tcode = nam_title.load(lite)[0]
        tva = hole.take("title", len(tcode))
    lo, hi = hole.start, hole.top()
    pos = hole.next_free()
    assert p["guard"] == lo and p["lock"] == linfo["base"] and p[sizes[0][0]] == linfo["end"] and pos <= hi, \
        f"the FN6c ARM tail {linfo['end']:#x}..{pos:#x}: not after the lock ({linfo['base']:#x}) inside the tables' hole " \
        f"{lo:#x}..{hi:#x} (below the rooms reserved from the top: {hi - pos} B free between)"
    assert not any(im.rd(linfo["end"], pos - linfo["end"])), \
        f"the FN6c ARM tail's place {linfo['end']:#x}..{pos:#x} is not zeros (the tables' hole)"
    place = {n: p[n] for n, _ in sizes}
    parts = []
    if cmd:
        ccode, ecode = nam_store.build(place["cmd"], place.get("emmc"), env)
        parts += [("cmd", place["cmd"], ccode)] + ([("emmc", place["emmc"], ecode)] if emmc else [])
        ns = nam_store.entries(place["cmd"], place.get("emmc"), lite=lite)
    if afb:
        parts.append(("afb", place["afb"], acode))
        ae = nam_afb.entries(place["afb"], lite)
    if metro:                                          # (its stock bytes: this image's, stage_metro.stock)
        mstock = stage_metro.stock(bytes(im.b), place["metro"])
        mcode, msyms = stage_metro.m4(place["metro"], mstock)
        parts.append(("metro", place["metro"], mcode))
    inits = ([("nc_init", ns["nc_init"])] if cmd else []) + ([("afb_init", ae["init"])] if afb else []) + \
        ([("mc_init", msyms["mc_init"] | 1)] if metro else [])
    sa, scode = _boot_stub(place["stub"], inits, hide)
    parts += [("stub", place["stub"], scode), ("table", place["table"], traw)]
    assert [(n, len(b)) for n, _, b in parts] == sizes, "a part's size is not the one placed"
    for _, va, b in parts:                             # over the hole's zeros, in place: no segment changes length
        assert va % 4 == 0
        im.wr(va, b)
    if title:
        place["title"] = tva
        im.wr(tva, tcode)
        tw = title_words(im, tva, lite)
        for va, (_, w) in tw.items():
            im.wr(va, struct.pack("<I", w))
        fw = filter_full_words(im, linfo["full_pid"], lite)
        for va, (_, w) in fw.items():
            im.wr(va, struct.pack("<I", w))
    more = ns["nc_register"] if cmd else 0
    umod = unbound_info.build_fn6c(ui_va, ui_size, ui_impl, more, place["table"], traw)
    im.wr(ui_va, umod)
    model_names.point_feat(im, place["table"], traw)   # (with both sets of names: which one the reply names)
    im.wr(BOOT_SITE, boot_tramp(place["stub"]))
    # every module's stock facts on the built Entry 0
    if cmd:
        nam_store.check_stock(im)
    if afb:
        nam_afb.check_stock(im)
    if title:
        nam_title.check_stock(im)
    unbound_info.check_stock_after_mirror(im)
    assert im.rd(BOOT_CALL, len(BOOT_CALL_STOCK)) == BOOT_CALL_STOCK
    new = l6ia.fix_internal_crcs(bytes(im.b))
    usyms = unbound_info.load(fn6c=True)[1]
    info = dict(switches={k: int(v) for k, v in sw.items()}, tail=linfo["end"], end=pos, used=pos - linfo["end"],
                left=hi - pos, place=dict(place), sizes=dict({n: len(b) for n, _, b in parts}, **({"title": len(tcode)} if title else {})),
                boot_site=BOOT_SITE, boot_tramp=boot_tramp(place["stub"]).hex(), inits=[n for n, _ in inits], hide=hide,
                info_module=ui_va, info_size=ui_size, ui_impl=ui_impl, ui_more_word=ui_va + usyms["ui_more"],
                ui_more=more, ui_tabp_word=ui_va + usyms["ui_tabp"], table=traw.hex(), table_len=len(traw),
                table_slot=slot)
    if lite:                                           # (the key only in a lite build: the Full store json is as it was)
        info["lite"] = 1
    if cmd:
        info["store"] = dict(ns, feat=nam_store.features(env))
    if afb:
        info["afb"] = dict(ae, size=len(acode), tpl_hash=nam_afb.check_template(template))
        if selm:                                       # (the key only in the release)
            info["afb"]["selm"] = 1
    if metro:                                          # (the key only in a flag-on build)
        info["metro"] = dict(at=place["metro"], size=len(mcode), stock={f"{a:#x}": b.hex() for a, b in mstock.items()},
                             **{k: msyms[k] for k in ("mc_init", "mc_tick", "mc_data")})
    if title:
        info["title"] = dict(nam_title.entries(tva, lite=lite), words={f"{va:#x}": list(v) for va, v in tw.items()})
        if fw:
            info["filter_full"] = {f"{va:#x}": list(v) for va, v in fw.items()}
    log = [f"FN6c ARM: tail {linfo['end']:#x}..{pos:#x} in the tables' hole ({pos - linfo['end']} B used, {hi - pos} B "
           f"of the hole left): " + ", ".join(f"{n} {va:#x} ({len(b)} B)" for n, va, b in parts),
           f"FN6c boot hook: {BOOT_SITE:#x} -> ldr.w pc, [pc] ; .word {place['stub'] | 1:#x} (after bl app_init2 at "
           f"{BOOT_CALL:#x}; r4 >= 0: the NAM folder's count {hide[0]:#x} := {hide[1]} (the engine hidden), " +
           ", ".join(f"{n} {v:#x}" for n, v in inits) + "; then the stock epilogue)",
           f"FN6c info module: {ui_va:#x} ({ui_size} B, FN6c variant, in place in its room in the tables' hole): ui_more "
           f"{more:#x}, "
           f"ui_tabp {place['table']:#x}; 0x4f table ({len(traw)} B) {traw.hex()}"]
    if title:
        log.append(f"FN6c store title: {tva:#x} ({len(tcode)} B); ir_title's exits " +
                   ", ".join(f"{va:#x} {o:#x} -> {w:#x}" for va, (o, w) in tw.items()))
        log.append("FN6c Full knob filter: " + (", ".join(f"{va:#x} {o:#x} -> {w:#x}" for va, (o, w) in fw.items())
                                                if fw else "no IR / NAM slot filter in this build"))
    return new, info, log


def fn6c_verify_e0(new, base, info):
    """The FN6c Entry 0 against the locked one it was built from: no segment moves or changes length; seg0 = base's
    with the FN6c ARM tail [tail, end) in the tables' hole over base's zeros (the stub and the table as built) and the
    info module replaced in place (padded to its room in the hole: fullnam_route.info_place); seg1 identical; seg2
    identical except BOOT_SITE's 8 bytes and, with both sets of model names, model_names.point_feat's word; seg3 identical.
    -> a log line."""
    a, b = Image(base), Image(new)
    lite = bool(info and info.get("lite"))
    if not info:
        assert new == base, "FN6c ARM off, but Entry 0 changed"
        return "FN6c ARM off: Entry 0 identical"
    assert len(a.segs) == len(b.segs) == 4
    for k, (x, y) in enumerate(zip(a.segs, b.segs)):
        assert x[3] == y[3] and x[2] == y[2], f"segment {k} moved or changed length"
        xb, yb = bytes(a.b[x[1]:x[1] + x[2]]), bytes(b.b[y[1]:y[1] + y[2]])
        if k == 0:
            o, e = info["tail"] - x[3], info["end"] - x[3]
            u, n = info["info_module"] - x[3], info["info_size"]
            assert e <= u, "the info module is not after the FN6c ARM tail in the tables' hole"
            if "title" in info:                        # ir_title's two exit literals (title_words), outside the tail
                xb = bytearray(xb)
                tw = title_words(a, info["place"]["title"], lite)
                assert {f"{va:#x}": list(v) for va, v in tw.items()} == info["title"]["words"], "the title's words"
                for va, (old, w) in tw.items():
                    j = va - x[3]
                    assert not o <= j < e and struct.unpack_from("<I", xb, j)[0] == old
                    assert struct.unpack_from("<I", yb, j)[0] == w, f"{va:#x}: not the title's exit"
                    struct.pack_into("<I", xb, j, w)
                fw = filter_full_words(a, None, lite)
                assert {f"{va:#x}": list(v) for va, v in fw.items()} == info.get("filter_full", {}), "the filter's words"
                for va, (old, w) in fw.items():
                    j = va - x[3]
                    assert not o <= j < e and struct.unpack_from("<I", xb, j)[0] == old
                    assert struct.unpack_from("<I", yb, j)[0] == w, f"{va:#x}: not the Full's filter word"
                    struct.pack_into("<I", xb, j, w)
                xb = bytes(xb)
            assert yb[:o] == xb[:o] and yb[e:u] == xb[e:u] and yb[u + n:] == xb[u + n:], \
                "seg0 differs outside the FN6c ARM tail and the info module (and the title's and the Full filter's words)"
            assert not any(xb[o:e]), "the FN6c ARM tail's place was not zeros in the locked Entry 0"
            assert yb[u:u + n] == unbound_info.build_fn6c(info["info_module"], n, info["ui_impl"], info["ui_more"],
                                                          info["place"]["table"], bytes.fromhex(info["table"])), \
                "the FN6c info module"
            pl, traw = info["place"], bytes.fromhex(info["table"])
            assert b.rd(pl["table"], len(traw)) == traw, "the FN6c 0x4f table"
            init_of = {"nc_init": lambda: info["store"]["nc_init"], "afb_init": lambda: info["afb"]["init"],
                       "mc_init": lambda: info["metro"]["mc_init"] | 1}
            inits = [(nm, init_of[nm]()) for nm in info["inits"]]
            if "metro" in info:                        # the metronome (stage_metro.py): its module as built
                import stage_metro
                mc = stage_metro.m4(info["metro"]["at"], stage_metro.stock(new, info["metro"]["at"]))[0]
                assert b.rd(info["metro"]["at"], len(mc)) == mc, "the metronome module"
            import stage_main as sm
            word, count = info["hide"]
            lp = b.u32(sm.BLIST_PTR_TAB + word - sm.BLIST_CNT_TAB)
            # (a consistency check on the written bytes: the item past the hidden count gives back the same word and
            # count; that it is the engine's is fn6c_apply_e0's call with the engine's own symbol)
            assert hide_engine(b, b.u32(lp + 48 * count + 4)) == info["hide"], "the engine's hiding"
            scode = _boot_stub(pl["stub"], inits, info["hide"])[1]
            assert b.rd(pl["stub"], len(scode)) == scode, "the boot stub"
            if "title" in info:
                import nam_title
                tcode = nam_title.load(lite)[0]
                assert info["sizes"]["title"] == len(tcode) and b.rd(pl["title"], len(tcode)) == tcode, "the title"
            continue
        if k == 2:
            o = BOOT_SITE - x[3]
            want = Image(base)                         # (both sets of model names: where the identify table says which)
            model_names.point_feat(want, info["place"]["table"], bytes.fromhex(info["table"]))
            want.wr(BOOT_SITE, bytes.fromhex(info["boot_tramp"]))
            assert yb == bytes(want.b[x[1]:x[1] + x[2]]), "segment 2 differs outside the boot site"
            assert xb[o:o + 8] == BOOT_STOCK
            continue
        assert xb == yb, f"segment {k} differs"
    return (f"FN6c read back: seg0 = the locked one + the {info['end'] - info['tail']} B tail in the tables' hole "
            f"({info['tail']:#x}..{info['end']:#x}) and the info module {info['info_module']:#x} ({info['info_size']} B) "
            f"replaced; seg1 identical; seg2: only {BOOT_SITE:#x} (8 B) and the names' pointer; seg3 identical; no segment changes length")


def filter_ktab():
    """The lite filter's blocks: the preset ids of NAM Full's models that step knob 1 by their kind, in fn6a_keys()' order
    without the engine (it has no slots). The three-model build: the NAM A2 Lite and the Full, [380, 383]; with
    fn_all_blocks() also the NAM Pedal and the NAM Lite n blocks, [380, 383, 768, 516, 572]. Each id's kind and class
    mask are ir_filter.KTAB's; at most ir_filter.MAX_KTAB ids."""
    import fn1_arm_facts
    import ir_filter as IFL
    ids = [fn1_arm_facts.FN_ALL_PIDS[k] for k in fn6a_keys() if k != "engine"]
    assert set(ids) <= set(IFL.KTAB) and len(ids) <= IFL.MAX_KTAB, f"the lite filter's ids {ids} (ir_filter.KTAB)"
    if fn1_arm_facts.fn_all_blocks():
        filter_covers_every_block(ids)
    return ids


FILTER_EVERY_BLOCK = (768, 516, 572)             # the NAM Pedal, the NAM Lite 16, the NAM Lite 14 (fn1_arm_facts.FN_ALL_PIDS)


def filter_covers_every_block(ids):
    """The release rule of a build with every NAM block (fn1_arm_facts.fn_all_blocks()): the lite filter's blocks (ids:
    filter_ktab()'s) hold the NAM Pedal (768) and both layer models (the NAM Lite 16, 516, and the NAM Lite 14, 572).
    With the filter On, knob 1 of each of them then steps over the captures of its own kind only: a NAM Pedal never
    lands on an amp capture. Asserts it; the message names the rule."""
    missing = [p for p in FILTER_EVERY_BLOCK if p not in ids]
    assert not missing, (f"release rule: with every NAM block the lite filter covers the NAM Pedal (768) and both layer "
                         f"models (516, 572), so a NAM Pedal's knob never lands on an amp capture; its blocks {list(ids)} "
                         f"lack {missing}")


def lite_filter_build():
    """The NAM_STORE_LITE build's IR / NAM slot filter: ir_filter's lite variant for filter_ktab()'s blocks and the store's
    state block, all written by stage_main (the Full store filter's two Full words come with the FN6c step). -> (code, syms).
    Its size does not depend on the blocks (if_ktab is a fixed table of MAX_KTAB + 1 entries)."""
    import ir_filter as IFL
    import nam_store as NS
    return IFL.build([], 0, sb=NS.SB, ktab=filter_ktab())


def filter_full_words(im, full_pid=None, lite=False):
    """The IR / NAM slot filter stage_main put in the image (NAM_IR_FILTER=1: the knob window 0x2814ae30 jumps to its
    if_step; its bytes must be ir_filter.build([the Lite's id]) there, its six sites as ir_filter.site_patches) ->
    {address: (the word now, the word with the Full's branch on)} for its two build-written words: if_pedal's word
    (if_full = the Full's id, fn1_arm_facts.FN6A_PIDS; full_pid, when given, must equal it) and if_sb (nam_store.SB).
    No filter in the image (the window stock): {}. lite (NAM_STORE_LITE): the image holds lite_filter_build() as stage_main
    made it, with nothing left for the FN6c step to write: {} too."""
    import ir_filter as IFL
    import nam_store as NS
    import fn1_arm_facts
    if im.rd(IFL.WINDOW, 8) == IFL.STOCK[IFL.WINDOW]:
        return {}
    ids = fn1_arm_facts.FN6A_PIDS
    assert full_pid is None or full_pid == ids["full"], f"the lock's Full id {full_pid} is not {ids['full']}"
    if lite:
        code, syms = lite_filter_build()
        assert im.rd(IFL.WINDOW, 4) == bytes.fromhex("dff800f0"), "the knob window is neither stock nor the filter's jump"
        base = (im.u32(IFL.WINDOW + 4) & ~1) - syms["if_step"]
        assert im.rd(base, len(code)) == code, f"the IR filter at {base:#x} is not the lite variant stage_main builds"
        assert all(im.rd(va, len(b)) == b for va, b in IFL.site_patches(base, syms).items()), "the IR filter's sites"
        return {}
    code, syms = IFL.build([ids["lite"]], 0)
    assert im.rd(IFL.WINDOW, 4) == bytes.fromhex("dff800f0"), "the knob window is neither stock nor the filter's jump"
    base = (im.u32(IFL.WINDOW + 4) & ~1) - syms["if_step"]
    assert im.rd(base, len(code)) == code, f"the IR filter at {base:#x} is not ir_filter.build([the Lite's id])"
    assert all(im.rd(va, len(b)) == b for va, b in IFL.site_patches(base, syms).items()), "the IR filter's sites"
    full = IFL.build([ids["lite"]], 0, full_pid=ids["full"], sb=NS.SB)[0]
    return {base + k: (struct.unpack_from("<I", code, k)[0], struct.unpack_from("<I", full, k)[0])
            for k in (syms["if_pedal"], syms["if_sb"])}


def title_words(im, tva, lite=False):
    """The store title module at tva: {address: (the word now, the word with the title)} for ir_title's two exit
    literals (caveA's NON_IR, caveB's B_RET; ir_title.exits on the caves site A and the relay name, which must be
    ir_title.build with the Lite's id: the Full store build's; lite (NAM_STORE_LITE): with no id, the title module names every
    block) -> nt_title | 1, nt_knob | 1 (nam_title.entries)."""
    import ir_title
    import nam_title
    import fn1_arm_facts
    ca, cb = im.u32(ir_title.SITE_A + 4) & ~1, im.u32(ir_title.RELAY + 4) & ~1
    pids = [] if lite else [fn1_arm_facts.FN6A_PIDS["lite"]]
    code, ca2, cb2 = ir_title.build(ca, pids)
    assert (ca2, cb2) == (ca, cb) and im.rd(ca, len(code)) == code, \
        f"ir_title's caves are not ir_title.build(.., {pids}) at the sites' targets"
    assert im.rd(ir_title.RELAY, 4) == bytes.fromhex("dff800f0"), "the relay's form"
    ex, en = ir_title.exits(ca, pids), nam_title.entries(tva, lite=lite)
    return {ex["w_non_ir"]: (ir_title.NON_IR | 1, en["nt_title"]), ex["w_b_ret"]: (ir_title.B_RET | 1, en["nt_knob"])}


def fn6c_apply_l6ia(src, dst, linfo, env=None):
    """An L6IA after part R and the lock -> the same with FN6c's ARM side (only Entry 0 changes). -> (info, log).
    The Full table for AFB is this image's own (fn6c_template on src's Entry 5)."""
    data, _ = pa.load_l6ia_from_any(src)
    env = os.environ if env is None else env
    e0 = pa.get_entry_swapped(data, E_MAIN)
    template = fn6c_template(data) if fn6c_switches(env)["NAM_AFB"] else None
    new, info, log = fn6c_apply_e0(e0, linfo, template, env)
    log.append(fn6c_verify_e0(new, e0, info))
    if new == e0:
        if src != dst:
            open(dst, "wb").write(data)
        return info, log
    img, _, _ = l6ia.rebuild_archive(data, {E_MAIN: new})
    assert pa.get_entry_swapped(img, E_MAIN) == new
    for k in range(1, len(l6ia.parse(data))):
        a, b = pa.get_entry_swapped(img, k), pa.get_entry_swapped(data, k)
        assert a == b, f"Entry {k} changed: " + l6ia.diff_detail(
            a, b, pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k))
    open(dst, "wb").write(img)
    return info, log


def entry0_diff(a, b):
    """[(segment, first address, end address)] of the byte runs that differ between two Entry 0s with the same
    segments in memory (a segment's extra length counts as one run), plus the header words that differ."""
    x, y = Image(a), Image(b)
    assert [s[3] for s in x.segs] == [s[3] for s in y.segs], "segments at other addresses"
    runs = []
    for k, (s, t) in enumerate(zip(x.segs, y.segs)):
        xb, yb = bytes(x.b[s[1]:s[1] + s[2]]), bytes(y.b[t[1]:t[1] + t[2]])
        n, i = min(len(xb), len(yb)), 0
        while i < n:
            if xb[i] != yb[i]:
                j = i
                while j < n and xb[j] != yb[j]:
                    j += 1
                runs.append((k, s[3] + i, s[3] + j))
                i = j
            else:
                i += 1
        if len(xb) != len(yb):
            runs.append((k, s[3] + n, s[3] + max(len(xb), len(yb))))
    return runs
