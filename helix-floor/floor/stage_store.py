#!/usr/bin/env python3
"""The captures store in a build without NAM Full (stage_main, NAM_STORE_CMD=1 without NAM_FULL=1; needs
NAM_TABLES_SDRAM=1). stage_main loads this module only then; NAM Full's store is stage_full's (after the lock).

It is the lite store, the same in every family (the Lite-only mixes and the mixes with NAM Pedal and the Lite 16 / 14
blocks): NAM_STORE_LITE=1 (nam_store's lite variants: every kind, the kinds marker in the 0x4f table), NAM_STORE_EMMC=1,
NAM_STORE_TITLE=1 (the lite title module) and NAM_LITE_POOL=1 (rule()). The rule: a build carries the store only if
every Lite kernel in it reads its capture from the Lite pool, so a store build without NAM_LITE_POOL stops, as NAM Full's
does (stage_full.fn6c_apply_e0); and stage_main stops NAM_LITE_POOL without the store. Only NAM_AFB needs NAM Full: the
Lite feed runs in the feed host instead (nam_afb's FULL 0 build, nam_afb.HOST_DOC), so nc_feat carries FEAT_HOST. The
store's debug ops (NAM_STORE_DEBUG) are the debug twin's (fn_profile; nam_store refuses them with NAM_RELEASE=1).
switches() is what stage_main checks when it is imported; rule() is checked where the store is placed (place()), so a
stage that only imports stage_main for its helpers in a NAM Full mix's own environment (Look A's) still runs.

The tables' hole (NAM_TABLES_SDRAM: the cave range the model tables leave, zeros) gets one allocator (fn_hole.Hole),
as NAM Full's (fullnam_route.fn_hole), from hole_start() to the IR title:
- from the top down, the rooms stage_main fills: the IR filter's (filter_room(): the lite filter's size, reserved
  whether or not the build has the filter, so nothing below depends on that switch), below it the editor info module's
  (info_room(blocks): the largest module of the build's NAM blocks), and below that, in a mix whose features declare
  on-unit settings, the settings module's (stage_main reserves it at its built size, with the Powercab volume module
  behind it, one room). So the info module, the IR filter, the settings module and the Powercab volume module are never
  put after segment 1 or in the reserve: segment 1 ends with the Focus View reader,
  the clock-stop wrappers and (NAM_PEDAL) the screen mirror, and Look A has their room;
- from the start up, back to back, each word aligned (place()): the 0x13 command module and the store core (nam_store's
  lite variants, built for the feed host), the feed host (host_part(): the boot hook's target and a class-3 listener
  that caps both DSPs' pools, runs store_idle (the idle mount, the name cache's reads, the arm's 20 s time limit with
  no editor) and feeds the Lite pool from the store, where NAM Full has AFB; the debug twin has the host's twin), the
  0x4f table in a slot of TABLE_SLOT bytes (the lite table's, as NAM Full's, so the slot's end does not depend on the
  table's feat list), and the lite title module (nam_title_lite).
The info module is unbound_info's FN6c variant (build_fn6c): ui_more = nc_register | 1 (0x13 on the librarian service,
registered after 0x4f), ui_tabp = the table, whose feat list ends with "store" and "store_emmc" (no "afb"; the debug
twin's also "store_debug") and which carries the `store` map with the kinds marker [1, 2, 3] (nam_store.store_table),
as NAM Full's. The boot hook: BOOT_SITE's 8 bytes jump to the host's afb_boot: nc_init, then afb_init (the listener).

The title: ir_title's caves are built with no preset id of their own, and their two exit words (caveA's NON_IR, caveB's
B_RET) name the title module's nt_title and nt_knob (title_words(), as stage_full.title_words): it names every NAM
block the store serves by its Model's store number. The IR / NAM slot filter (NAM_IR_FILTER) is ir_filter's lite
variant for the build's own NAM blocks, in the tables' order (filter_build(): [380], with NAM Pedal and the Lite
blocks [380, 768, 516, 572]), each stepping only the store numbers of its kind and classes.

The DSP meter keeps Look A's place (meter_pin): the cave's zeros up to its place in the layout (METER_AT, one of Look
A's prebuilt meter places), so that a smaller IR title cannot move it, and a build whose title grows past it stops.
The caves without a preset id are shorter than Look A's layout assumes, so the pin pads that difference; ANY growth of
the IR title or the mirror past the meter's place stops every build with the meter, with the message meter_pin gives.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arm_guards  # noqa: E402
import fn_hole  # noqa: E402
import ir_filter  # noqa: E402
import ir_title  # noqa: E402
import nam_afb  # noqa: E402
import nam_store  # noqa: E402
import nam_title  # noqa: E402
import unbound_info  # noqa: E402

# the 0x4f table's slot: the lite table's (the `store` map has the kinds marker; table_fn6c refuses more than
# unbound_info.MAX_TABLE_LITE), as stage_full.TABLE_SLOT_LITE
TABLE_SLOT = (unbound_info.MAX_TABLE_LITE + 3) & ~3
FULL_ONLY = ("NAM_AFB",)                          # the store's switch that needs NAM Full: AFB (here the feed host)
# what the store needs beside NAM_STORE_CMD (switches): the lite store, its core, its title, the Lite kernels on the pool
NEEDS = ("NAM_STORE_LITE", "NAM_STORE_EMMC", "NAM_STORE_TITLE", "NAM_LITE_POOL")
LOOK_A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "m4", "look_a.json")


def enabled(env=None):
    """NAM_STORE_CMD=1 without NAM_FULL=1."""
    env = os.environ if env is None else env
    return env.get("NAM_STORE_CMD") == "1" and env.get("NAM_FULL") != "1"


def switches(tables_sdram, env=None):
    """nam_store.switches and `title`, plus: the tables in SDRAM (the store lives in their hole) and no NAM Full-only
    switch."""
    env = os.environ if env is None else env
    assert tables_sdram, ("NAM_STORE_CMD=1 needs NAM_TABLES_SDRAM=1: the store's modules go into the cave hole the model "
                          "tables leave")
    on = [k for k in FULL_ONLY if env.get(k) == "1"]
    assert not on, f"{', '.join(on)}=1 needs NAM_FULL=1 (AFB is NAM Full's: a build without it has the feed host)"
    return dict(nam_store.switches(env), title=env.get("NAM_STORE_TITLE") == "1")


def rule(env=None):
    """The rule place() asserts: the store only as the lite store with its core and title, and only where every Lite
    kernel of the build reads the Lite pool (NEEDS)."""
    env = os.environ if env is None else env
    off = [k for k in NEEDS if env.get(k) != "1"]
    assert not off, (f"NAM_STORE_CMD=1 without NAM Full needs {', '.join(k + '=1' for k in off)}: a build carries the "
                     f"store only as the lite store (its core, its title) and only if every Lite kernel in it reads "
                     f"its capture from the Lite pool")


def hole_start():
    """The tables' hole's start: HOOK's end, word aligned (as fullnam_route.hole_start)."""
    return arm_guards.CAVE + ((len(arm_guards.build().assemble()) + 3) & ~3)


def filter_room():
    """The IR filter's room: the lite filter's size, word aligned (as fullnam_route.filter_room with NAM_STORE_LITE)."""
    return (len(ir_filter.load(lite=True)[0]) + 3) & ~3


def filter_build(pids):
    """The build's IR / NAM slot filter: ir_filter's lite variant for the build's NAM blocks (pids: their preset ids
    in the tables' order, each in ir_filter.KTAB) and the store's state block. -> (code, syms)."""
    return ir_filter.build([], 0, sb=nam_store.SB, ktab=list(pids))


def info_room(blocks):
    """The editor info module's room for these NAM blocks [(preset id, DSP cost)]: the largest module that can be
    built for them (the base module with every feature flag of unbound_info.FEATURES on, or the FN6c variant's code),
    word aligned."""
    every = {flag: "1" for _, flag in unbound_info.FEATURES}
    base = len(unbound_info.build(0x1000, blocks, 0x1001, every))
    return (max(base, unbound_info.load(fn6c=True)[1]["ui_table"]) + 3) & ~3


def new_hole(end, blocks):
    """The allocator for the hole [hole_start(), end) with the IR filter's and the info module's rooms reserved from the
    top (the settings module's is stage_main's, settings_room)."""
    h = fn_hole.Hole(hole_start(), end)
    h.reserve("filter", filter_room())
    h.reserve("info", info_room(blocks))
    return h


def settings_room(h, size):
    """The settings module's room (its built size, with the Powercab volume module's behind it when the build has it),
    right below the info module's."""
    return h.reserve("settings", (size + 3) & ~3)


def into(cave, va, code):
    """Write `code` over the cave's zeros at va (word aligned, inside the cave's bytes so far), in place."""
    o = va - arm_guards.CAVE
    assert va % 4 == 0 and 0 <= o and o + len(code) <= len(cave) and not any(cave[o:o + len(code)]), (
        f"{va:#x}..{va + len(code):#x} is not zeros in the cave")
    cave[o:o + len(code)] = code


def host_part(h, ns, debug=False):
    """The feed host in the hole, right after the store's modules (ns: nam_store.entries; debug: the host's twin, the
    debug twin's) -> (address, bytes, its entries: nam_afb.entries_host). The one place that chooses the module at the
    boot hook; its site and stock facts are nam_afb's (BOOT_SITE, boot_tramp, check_host_stock)."""
    va = h.take("host", len(nam_afb.load(host=True, debug=debug)[0]))
    return va, nam_afb.build_host(ns["nc_init"], debug=debug), nam_afb.entries_host(va, debug)


def place(h, blocks, feat, env=None):
    """The store's modules from the hole's start, back to back (h: new_hole's, nothing taken yet); blocks / feat: the
    base 0x4f table's (unbound_info.unpack_table). -> dict(parts=[(name, address, bytes)], entries, table, table_va,
    feat, title={nt_title, nt_knob})."""
    env = os.environ if env is None else env
    rule(env)
    s = nam_store.switches(env)
    lite = s["lite"]
    host = nam_store.feed_host(env)
    assert s["cmd"] and lite and s["emmc"] and host, "place: the lite store with its core, fed by the feed host (rule())"
    assert h.next_free() == h.start == hole_start(), "place: the store's modules start a fresh hole"
    traw = unbound_info.table_fn6c(blocks, feat, nam_store.store_table(lite), env)
    assert len(traw) <= TABLE_SLOT
    cva = h.take("cmd", len(nam_store.load("cmd", lite)[0]))
    eva = h.take("emmc", len(nam_store.load("emmc", lite)[0]))
    ccode, ecode = nam_store.build(cva, eva, env, host=host)
    ns = nam_store.entries(cva, eva, lite=lite)
    kva, kcode, ke = host_part(h, ns, s["debug"])
    tva = h.take("table", TABLE_SLOT)
    ncode = nam_title.load(lite)[0]
    nva = h.take("title", len(ncode))
    parts = [("cmd", cva, ccode), ("emmc", eva, ecode), ("host", kva, kcode), ("table", tva, traw),
             ("title", nva, ncode)]
    return dict(parts=parts, entries=dict(ns, **{"host_" + k: v for k, v in ke.items()}),
                table=traw, table_va=tva, feat=nam_store.features(env, host=host),
                title=nam_title.entries(nva, lite=lite))


def title_words(base, tcode, st):
    """ir_title's caves at base (tcode: ir_title.build(base, []), no preset id of their own) with their two exit words
    naming the title module: caveA's NON_IR -> nt_title | 1, caveB's B_RET -> nt_knob | 1 (as stage_full.title_words).
    -> the caves' bytes; st["title_words"] = {address: (the word before, the word now)}."""
    ex, out, words = ir_title.exits(base, []), bytearray(tcode), {}
    for key, was, now in (("w_non_ir", ir_title.NON_IR | 1, st["title"]["nt_title"]),
                          ("w_b_ret", ir_title.B_RET | 1, st["title"]["nt_knob"])):
        o = ex[key] - base
        assert o % 4 == 0 and 0 <= o <= len(out) - 4 and struct.unpack_from("<I", out, o)[0] == was, \
            f"ir_title's exit word {key} at {ex[key]:#x} is not {was:#x}: the caves are not ir_title.build(.., [])"
        struct.pack_into("<I", out, o, now)
        words[ex[key]] = (was, now)
    st["title_words"] = words
    return bytes(out)


def info_module(va, room, impl, st):
    """The FN6c info module at va (its room): ui_impl = impl (the mirror's fm_regall | 1, or None: its own stock
    registrations), ui_more = nc_register | 1, ui_tabp = the table."""
    if impl is None:
        impl = (va + unbound_info.load(fn6c=True)[1]["ui_stock"]) | 1
    return unbound_info.build_fn6c(va, room, impl, st["entries"]["nc_register"], st["table_va"], st["table"])


def write(cave, st):
    """The store's modules into the hole's zeros, in place (no segment changes length)."""
    for _, va, b in st["parts"]:
        into(cave, va, b)


def patch_boot(im, st):
    """The boot hook: BOOT_SITE -> the host's afb_boot (the stock facts checked first: the store's, the host's with the
    boot site, and the title's firmware, and that no branch in segment 2 lands inside the 8 bytes: only BOOT_SITE
    itself is entered)."""
    nam_store.check_stock(im)
    nam_afb.check_host_stock(im)
    nam_title.check_stock(im)
    _, p2, l2, d2, _ = im.segs[2]
    hit = [hex(x) for x in arm_guards.branch_targets(d2, bytes(im.b[p2:p2 + l2]))
           if nam_afb.BOOT_SITE < x < nam_afb.BOOT_SITE + 8]
    assert not hit, f"a branch lands inside the boot site {nam_afb.BOOT_SITE:#x}: {hit}"
    im.wr(nam_afb.BOOT_SITE, nam_afb.boot_tramp(st["entries"]["host_boot"]))


def verify(im, st):
    for name, va, b in st["parts"]:
        assert im.rd(va, len(b)) == b, f"the store's {name} module"
    assert im.rd(nam_afb.BOOT_SITE, 8) == nam_afb.boot_tramp(st["entries"]["host_boot"]), "the store's boot hook"
    assert im.rd(nam_afb.BOOT_CALL, len(nam_afb.BOOT_CALL_STOCK)) == nam_afb.BOOT_CALL_STOCK
    assert len(st["title_words"]) == 2, "the title's exit words were not written (title_words)"
    for va, (_, w) in st["title_words"].items():
        assert im.u32(va) == w, f"ir_title's exit word at {va:#x} does not name the store's title module"


# The DSP meter's place in each layout, as Look A's prebuilt boot code has it (its dm_cfg = the meter + 0x6B0): with
# NAM_PEDAL (the screen mirror after segment 1) right after the IR title, else after the title and the mirror
METER_AT = {True: 0x1001F484, False: 0x1001F82C}


def meter_places():
    """Look A's prebuilt meter places (m4/look_a.json's boot codes, one per dm_cfg), in address order."""
    import dsp_meter
    off = dsp_meter.load()[1]["dm_cfg"]
    return sorted(int(k, 16) - off for k in json.load(open(LOOK_A))["boot"])


def meter_pin(at, meter, pedal):
    """The cave's zeros from `at` (the end of the modules before the meter) to the meter's place in this layout,
    METER_AT[pedal] (b"" without the meter). A build whose modules before the meter end past it stops: the meter must
    not move (Look A's prebuilt parts name its address)."""
    if not meter:
        return b""
    to = METER_AT[bool(pedal)]
    assert to in meter_places(), f"{to:#x} is not one of Look A's meter places"
    assert at % 4 == 0, f"the modules before the DSP meter end at {at:#x}, not word aligned"
    assert at <= to, (f"the modules before the DSP meter end at {at:#x}, {at - to} B past its place {to:#x}: the IR title "
                      f"or the mirror grew. The meter's place leaves 12 B of padding without NAM Pedal and 48 B with "
                      f"it, and the meter cannot move (Look A's prebuilt boot code names {to:#x}), so every build with "
                      f"the DSP meter stops until they shrink or Look A is rebuilt for a new place")
    return bytes(to - at)


def log_lines(h, st):
    lines = [f"store (no NAM Full): " + ", ".join(f"{n} {va:#x} ({len(b)} B)" for n, va, b in st["parts"]) +
             f" from the tables' hole's start; {h.free()} B of the hole free below its rooms ("
             + ", ".join(f"{n} {a:#x}..{b:#x}" for n, a, b in h.used() if n in ("settings", "info", "filter")) + ")",
             f"store boot hook: {nam_afb.BOOT_SITE:#x} -> ldr.w pc, [pc] ; .word {st['entries']['host_boot']:#x} "
             f"(nc_init {st['entries']['nc_init']:#x}, then the feed host's listener); nc_feat {st['feat']}",
             f"store 0x4f table ({len(st['table'])} B, slot {TABLE_SLOT}) {st['table'].hex()}",
             "store title: ir_title's exits " + ", ".join(f"{va:#x} {o:#x} -> {w:#x}"
                                                          for va, (o, w) in st.get("title_words", {}).items())]
    return lines
