"""ARM-side checks of the FN image (build_floor2 --full): stage_main's output against what its own builders produce
(Table 1 / 2 rows, the browser lists, the guard window, the budget jump PRE, the hook, the IR-name title). Reads no
reference image."""
import os
import re
import struct
import sys


def fn6a_arm_checks(s3, s4, mlog):
    """The ARM checks of stage_main's output s4 under NAM_FN6A=1 (build_floor2 --full; before part R and the lock, which
    check themselves: fullnam_route.verify_e0 / fullnam_lock.verify_e0 in their apply_l6ia). They stand in for
    fn2_checks' ARM block (the guard keyed on HD2_AmpNAMLite, the main row's cost). No reference image is read. Asserts:
    - the three models by name (fn1_arm_facts.fn6a_symbols): symbols distinct, Full / engine not Lite's 0x1094; their
      Table 1 rows 380 / 383 / 517 at stage_full.FN6A_COSTS (3,250 / 100 / 7,500; the Full-only fallback's Lite 3,600), once each;
    - Table 2: Lite "NAM A2 Lite" and Full "NAM A2 Full" with counts n / n / n, the engine a one-character name with
      counts 1 / n / n;
    - browser lists: every list holding Lite holds Full right after it; the engine's item only in the NAM folder, last
      (Lite, Full, engine: the boot stub's count less one hides it, stage_full.hide_engine);
    - with fn1_arm_facts.FN_ALL_BLOCKS the six models: also NAM Pedal, NAM Lite 16 and NAM Lite 14 by name, their
      Table 1 rows 768 / 516 / 572 at stage_full.fn_all_rows' costs, their Table 2 names with counts n / n / n, and
      their items after Full's in every list holding Lite (before the engine's in the NAM folder), in no other list;
      PRE is then built with their symbols (fullnam_cost.pre_kind);
    - the guard window -> fullnam_guard.build(guard, Full, engine) (never Lite's symbol), the log's "FN6a guard" line;
    - the budget jump -> fullnam_cost.build_fn6a(PRE, HOOK, Full, engine, Lite), the log's "FN6a PRE" line (OWN);
      HOOK's bytes as arm_guards builds them;
    - FN's seg0 block (fullnam_route.fn6a_place): the guard and PRE at its places, at the start of the tables' hole
      (the log's cave hole line), the block inside the hole, the route block's place after PRE zeros (part R writes
      it), the log's "seg0 block" line;
    - ir_title for preset id 380 only (the log's IR-name line);
    - Entry 1 stock (= s3's).
    -> a dict for the image json (FN6A_ARM: symbols, ids, guard, PRE, OWN, the seg0 block)."""
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import patch_amp as pa
    import arm_guards as ag
    import fn1_arm_facts as F
    import fullnam_cost as C
    import fullnam_guard as G
    import fullnam_route as FR
    import stage_full as sf
    import stage_main as sm
    d3, d4 = pa.load_l6ia_from_any(s3)[0], pa.load_l6ia_from_any(s4)[0]
    assert pa.get_entry_swapped(d4, 1) == pa.get_entry_swapped(d3, 1), "Entry 1 changed"
    old, new = sm.Image(pa.get_entry_swapped(d3, 0)), sm.Image(pa.get_entry_swapped(d4, 0))
    syms = F.fn6a_symbols(s4)
    t1 = new.u32(sm.TAB1_BASE_PTRS[0])
    rows = [struct.unpack('<IHHI', new.rd(a, 12)) for a in range(t1, new.u32(sm.TAB1_END_PTR), 12)]
    import nam_cost
    want = dict(sf.FN6A_COSTS, lite=nam_cost.default("NAM_DSP_COST", os.environ))   # (this build's profile: 3,250, the Full-only fallback's 3,600)
    more = [(k, disp) for k, disp, _ in sf.FN_ALL_ROWS] if sf.fn_all_blocks() else []    # NAM Pedal, NAM Lite 16 / 14
    want.update((k, row[3]) for (k, _), row in zip(more, sf.fn_all_rows()))
    assert list(syms) == list(want) == list(sf.fn6a_keys()), (list(syms), list(want))
    pids = {}
    for k, s in syms.items():
        row = [r for r in rows if r[0] == s]
        assert len(row) == 1 and row[0][3] == want[k], (k, row)
        pids[k] = row[0][1]
    F.fn6a_check(syms, pids)
    tab2, n2 = new.u32(sm.TAB2_BASE_PTR), sm.pa._decode_thumb_movw(new.rd(sm.TAB2_CNT_INSN, 4))[1]
    t2 = {struct.unpack('<I', new.rd(tab2 + 44 * i, 4))[0]: new.rd(tab2 + 44 * i, 44) for i in range(n2)}
    for k, name in [("lite", b"NAM A2 Lite"), ("full", b"NAM A2 Full"), ("engine", sf.FN6A_ENGINE_DISPLAY.encode())] + \
            [(k, disp.encode()) for k, disp in more]:
        r = t2[syms[k]]
        c = struct.unpack_from('<3I', r, 24)
        assert r[4:20].rstrip(b"\0") == name, (k, r[4:20])
        assert c[1] == c[2] and c[0] == (1 if k == "engine" else c[1]), (k, c)
    folder = 0
    rest = [syms[k] for k, _ in more]                  # (after Full in every list, before the engine in the folder)
    for idx in range(pa.E0_BLIST_SLOTS):
        lp, lc = new.u32(sm.BLIST_PTR_TAB + 4 * idx), new.u32(sm.BLIST_CNT_TAB + 4 * idx)
        mis = [struct.unpack('<I', new.rd(lp + 48 * k + 4, 4))[0] for k in range(lc if lp else 0)]
        if syms["engine"] in mis:
            want_l = [syms["lite"], syms["full"]] + rest + [syms["engine"]]
            assert idx // 4 == sm.FOLDER[0] and mis[-len(want_l):] == want_l \
                and mis.count(syms["engine"]) == 1, (idx, mis[-len(want_l) - 1:])
            folder += 1
        elif syms["lite"] in mis:
            want_l = [syms["lite"], syms["full"]] + rest
            assert mis[-len(want_l):] == want_l, (idx, mis[-len(want_l) - 1:])
        else:
            assert not set(rest) & set(mis), (idx, "a NAM block's item in a list without the Lite's")
    assert folder == 1, "the engine's item is not in exactly one list (the NAM folder)"
    assert old.rd(G.PATCH_SITE, 8) == G.PATCH_STOCK
    win = new.rd(G.PATCH_SITE, 8)
    gva = struct.unpack('<I', win[4:])[0] & ~1
    assert win == G.patch_bytes(gva), win.hex()
    ga = G.build(gva, syms["full"], syms["engine"])
    gcode = ga.assemble()
    G.check(ga, gcode)
    assert new.rd(gva, len(gcode)) == gcode, "the guard's bytes differ from build(base, Full, engine)"
    assert struct.pack("<I", syms["lite"]) not in gcode[ga.labels["pool"] - gva:], "Lite's symbol in the guard"
    m = re.search(r"FN6a guard: (\d+) B at (0x[0-9a-f]+); Full / engine symbols (0x[0-9a-f]+) / (0x[0-9a-f]+);", mlog)
    assert m and (int(m[1]), int(m[2], 16), int(m[3], 16), int(m[4], 16)) == \
        (len(gcode), gva, syms["full"], syms["engine"]), m and m[0]
    tramp = new.rd(ag.TRAMP, 8)
    pva = struct.unpack_from('<I', tramp, 4)[0] & ~1
    assert tramp == C.tramp_bytes(pva) and old.rd(ag.TRAMP, 8)[:4] == bytes.fromhex("42f22830")
    kind = C.pre_kind(syms)                            # (the Lite kind's other blocks, with FN_ALL_BLOCKS)
    pa_ = C.build_fn6a(pva, ag.CAVE, syms["full"], syms["engine"], syms["lite"], **kind)
    pcode = pa_.assemble()
    C.check_fn6a(pa_, pcode, **kind)
    assert new.rd(pva, len(pcode)) == pcode, "PRE's bytes differ from fullnam_cost.build_fn6a()"
    m = re.search(r"FN6a PRE: (\d+) B at (0x[0-9a-f]+) \(OWN (0x[0-9a-f]+)\)", mlog)
    assert m and (int(m[1]), int(m[2], 16), int(m[3], 16)) == (len(pcode), pva, pa_.labels["own"]), m and m[0]
    hook = ag.build().assemble()
    assert new.rd(ag.CAVE, len(hook)) == hook, "HOOK"
    place = FR.fn6a_place(syms, pids["full"], pids["engine"])
    hole = [int(x, 16) for x in tables_hole(mlog)["hole"]]
    assert (gva, pva) == (place["guard"], place["pre"]) and place["guard"] == hole[0] and place["end"] <= hole[1], \
        f"guard {gva:#x} / PRE {pva:#x}: not FN's seg0 block {place} at the tables' hole {hole}"
    assert not any(new.rd(place["route"], place["end"] - place["route"])), "the route block's place is not zeros"
    m = re.search(r"IR-name title: caves (0x[0-9a-f]+) / (0x[0-9a-f]+) \((\d+) B\).* for preset ids \[(\d*)\]", mlog)
    lite = os.environ.get("NAM_STORE_LITE") == "1"       # (the store title module names every block: no id in ir_title)
    assert m and (m[4] == "" if lite else m[4] != "" and int(m[4]) == pids["lite"]), m and m[0]
    mb = re.search(r"seg0 block (0x[0-9a-f]+)\.\.(0x[0-9a-f]+) \((\d+) B: guard, PRE, route (0x[0-9a-f]+)\)", mlog)
    assert mb and [int(mb[k], 16) for k in (1, 2, 4)] == [place["guard"], place["end"], place["route"]], mb and mb[0]
    print(f"FN6a ARM checks: Lite {syms['lite']:#x} ({pids['lite']}), Full {syms['full']:#x} ({pids['full']}), engine "
          f"{syms['engine']:#x} ({pids['engine']})" + "".join(f", {disp} {syms[k]:#x} ({pids[k]})" for k, disp in more) +
          f"; Table 1 / 2 rows, lists (engine in the NAM folder only); guard "
          f"{len(gcode)} B at {gva:#x}; PRE {len(pcode)} B at {pva:#x} (OWN {pa_.labels['own']:#x}); seg0 block "
          f"{place['guard']:#x}..{place['end']:#x} (route {place['route']:#x}) in the tables' hole; ir_title {'[]' if lite else '[380]'}; "
          f"Entry 1 stock")
    return {"SYMS": {k: f"{v:#x}" for k, v in syms.items()}, "IDS": pids, "GUARD": f"{gva:#x}",
            "GUARD_BYTES": len(gcode), "PRE": f"{pva:#x}", "PRE_BYTES": len(pcode), "OWN": f"{pa_.labels['own']:#x}",
            "BLOCK": [f"{place['guard']:#x}", f"{place['end']:#x}"], "SUR": C.SUR, "LITES_WITH_FULL": C.LITES_WITH_FULL}


def tables_hole(mlog):
    """stage_main's log (NAM_TABLES_SDRAM=1, which NAM Full needs) -> the json's FN6C.TABLES: the tables' home in SDRAM
    and the cave hole of zeros they leave (stage_main.verify read the hole back)."""
    import stage_main as sm
    m = re.search(r"tables at Table 1 (0x[0-9a-f]+), .* \(SDRAM, the Entry 2 copy\); "
                  r"cave hole (0x[0-9a-f]+)\.\.(0x[0-9a-f]+) \((\d+) B\) free", mlog)
    assert m, "stage_main's log has no cave hole: NAM Full is built with NAM_TABLES_SDRAM=1"
    home, lo, hi = (int(m[k], 16) for k in (1, 2, 3))
    assert home == sm.TABLES_HOME and hi - lo == int(m[4]), m[0]
    return {"home": f"{home:#x}", "hole": [f"{lo:#x}", f"{hi:#x}"], "size": hi - lo}
