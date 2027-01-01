#!/usr/bin/env python3
"""Part R, the automatic routing. Built like
fullnam_cost.py / fullnam_guard.py (their GuardAsm, a capstone self-check of every instruction).

What it adds to an Entry 0 that already holds FULLNAM3's PRE as the last item of the seg0 cave (stage_main.py with
NAM_FULL=1 NAM_FULL_COST=1, i.e. the Entry 0 stage_full builds):
- PRE is rebuilt in place with rule G (fullnam_cost.build(..., grey=True), fullnam_cost.PRE_DOC_G): same address, so
  the jump at 0x28135070 and HOOK are unchanged;
- after it, word aligned, the route block: THUNK (the fan-out's first 4 instructions, then a jump back into stock at
  0x28090174), WRAP (calls THUNK, then the reconcile), the reconcile, SCAN, PREP, the literal pool and SHADOW, the
  one run-time word;
- the 8 bytes at the notice fan-out 0x2809016c (app_coreNoticeFanout, task 30) become `ldr.w pc, [pc]; .word WRAP|1`.
seg0 grows; every later segment moves in the file (not in memory); the image CRC is recomputed.
FN6a (apply_e0_fn6a, ROUTE_DOC_FN6A) keeps PRE as it is and writes the route block in place, in FN's seg0 block
(fn6a_place) in the tables' hole.
ROUTE_DOC (below) is the behaviour.

usage: fullnam_route.py [in.l6ia out.l6ia]   (no arguments: prints FN6a's route block listing at its --full address,
                                              fn6a_place)"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arm_guards as ag  # noqa: E402
import fn_hole as FH  # noqa: E402
import fullnam_cost as C  # noqa: E402
import fullnam_guard as G  # noqa: E402

# ---- stock facts (FN3 Entry 0, firmware 3.80.0)
SITE = 0x2809016C                       # app_coreNoticeFanout(record r0): 8 bytes, word aligned, no branch into +2..+7
SITE_STOCK = bytes.fromhex("f0b5044695b00020")   # push {r4-r7, lr}; mov r4, r0; sub sp, #0x54; movs r0, #0
CONT = 0x28090174                       # the stock fan-out's 5th instruction (bl 0x281043e8)
CONT_STOCK = bytes.fromhex("74f038f9")
PRESET_RET = 0x28090F23                 # lr of the subscriber's bl for wrapped preset events (bus type 0)
CORE = 0x284E03C0                       # HelixCore (static: the init 0x2813c4.. stores it into [0x284e5758])
CORE_LIT, FLOW_LIT = 0x2813C53C, 0x2813C544     # the init's literals of CORE and FLOW0 (checked against the image)
FLOW0 = 0x284C97C8                      # appDsp flow = DSP 0's struct ([CORE + 0x505c])
OUT1A = FLOW0 + 0x2CD                   # path 1A's output (setPathOutput's store; 0 None, 1 Multi, 2 Path 2A, ...)
SPILL = 0x2818F624                      # Preset Spillover (byte; 0x28091eac)
BUSY = 0x2818A325                       # the app's busy byte
REC0, REC_SIZE, REC_PID = CORE + 0x14, 0x54, 0x10      # the core's 32 block records; preset id A (-1: empty)
STATE_OFF = 0x10                        # core state byte (2 = ready)
POS_ENGINE, POS_OUT1A = 21, 9           # path 2A column 0 (block 16); path 1A's output position
OUT_MULTI, OUT_2A = 1, 2
MODELS_STANDBY = (1, 3, 6)              # path 2 standby values an insert adopts (2 FULLNAM1 play, 5 loop test: not)
MODEL_LINK = 4                          # NAM Model 4 (link play); path 2 also links on 5 (loop test): the delete takes 4..5
CODES = dict(add=0x2F05, changed=0x0A05, cleared=0x0E05, applied=0x0402, dsp_cleared=0x0301)
FN = dict(ready=0x2813C454, lock=0x2813E63C, unlock=0x2813E654, set_model=0x281388C8, clear=0x281392F4,
          set_out=0x28139C4C, set_param=0x2813ABDC, get_param=0x2813AAB8)
# FULLNAM5 only (build(stereo=True)): path 2A's input (setPathInput 0x28139ac0(0, 20, v): 0 None, 1 Multi, 2 Guitar,
# .. 16 USB 7/8, names at 0x28082e00 + v * 0x40; it stores DSP 1's struct +0x2d; the stock new-preset / Clear All
# 0x280fe314 sets it to 0 None at 0x280fe3ac with Spillover off) and the getter-free byte read
IN2A = FLOW0 + 0xB424 + 0x2D            # path 2A's input (DSP 1's struct = FLOW0 + 0xb424; 0x28141758's store)
# the stored preset index (setlist x 128 + preset), word 0 of the preset object 0x281ee64c: 0x28103874(index, name,
# obj) zeroes the object and stores the index (0x28103888) before the loader 0x280fe4e0(obj) runs (bl 0x28106d9a ->
# 0x28106db2, 0x28106e12 -> 0x28106e2a); seg2's only literal of it is 0x28106e44, read only there
PRESET_IDX = 0x281EE64C
POS_IN2A, IN_NONE = 20, 0
FN_ST = dict(set_in=0x28139AC0)
FN_STOCK = {0x2813C454: "48b9064b", 0x2813E63C: "20b9044b", 0x2813E654: "20b9044b", 0x281388C8: "f0b599b0",
            0x281392F4: "2de9f04f", 0x28139C4C: "2de9f047", 0x2813ABDC: "2de9f043", 0x2813AAB8: "2de9f041"}
NAM_PID = 380                           # the NAM row's preset id (FN3 log "preset ids [380]"; read from Table 1)
SHADOW_TAG = 0xA55A
# the wrapper's frame: push {r4-r7, lr} (20) + sub sp, #0x2c (44) = 64, 8-byte aligned
F_RET, F_BEFORE, F_Q, F_BUF, F_OUT, F_SIZE = 0, 4, 8, 0x14, 0x20, 0x2C

ROUTE_DOC = """\
FULLNAM4 part R, automatic routing (fullnam_route.py; the reconcile runs in task 30 after every core notice).
Where: the stock notice fan-out 0x2809016c jumps to WRAP. WRAP reads the record's code (+4, u16), position (+8) and
old preset id (+0x10), runs the stock fan-out unchanged (THUNK), then the reconcile, and returns stock's r0.
The reconcile, in order (nothing else, ever):
  - called from the subscriber's preset-event path (lr 0x28090f23): nothing.
  - 0x0402 (DSP applied: preset load) / 0x0301 (DSP cleared): SHADOW := 0xA55A0000 | DSP 0's NAM position (0xff: none),
    from 16 word reads of the core's static records; no lock, no other store, no call (and no pointer followed: safe
    from the first notice after power-on).
  - any other code whose low byte is not 5 (meters, parameters, routing, everything else): nothing.
  - core not ready (0x2813c454(0) == 0: it reads the core pointer [0x284e5758] and answers 0 while that is 0): nothing.
  - a block notice (category 5): the core lock dsp_model_lock(0) FIRST (no core record read before it; a lower-priority
    editing task finishes its edit), then before := the old SHADOW's position (none when SHADOW was never refreshed
    since power-on: then an insert can happen, a delete / replace cannot), now := DSP 0's NAM position, SHADOW := now
    (its bits 8..15, an adopted engine's old Model, kept);
    then only if the code is 0x0A05 / 0x2F05 / 0x0E05 at a DSP 0 position (< 20), Preset Spillover is off, the core
    state is 2 and the busy byte is 0:
      INSERT  a NAM block stands at that position (0x0A05 / 0x2F05, now = the position; before is not asked: a notice
              still waiting from an earlier edit can have made it the position already) and path 2 (DSP 1, blocks
              16..31) is empty: setBlockModel(0, 21, {0, 380, -1}) (NAM A2 Full at path 2A); only when
              it returns 0: setParam Model = 4 on the engine, Model = 4 on the path 1 block only when it reads the
              default 1, and setPathOutput(0, 9, 2) (path 1A -> Path 2A). A refusal (-0x132 does not fit, -0x133
              busy) gives up for this notice; the next one at the position tries again.
      ADOPT   the same, but before = none and path 2 holds exactly one block, a NAM block (an engine left on standby after a read, or
              placed by hand): its Model 1 / 3 / 6 (standby on path 2) -> 4, the old Model kept in SHADOW bits 8..15;
              4 -> as it is; then path 1's Model 1 -> 4 and path 1A -> Path 2A as an insert. Its Model 2 (FULLNAM1
              play), 5 (loop test), 7 or anything else: nothing.
      DELETE / REPLACE  the NAM block at the position the SHADOW held is gone (0x0E05 with old preset id 380, or
              0x0A05 / 0x2F05 there with no NAM block left on DSP 0), DSP 1 holds exactly one block, a NAM block, and
              that block is a link engine (its Model reads 4 link play or 5 loop test; any other Model, e.g. 2 =
              FULLNAM1 play or 3 standby, is the user's block and is kept): an adopted engine (SHADOW bits 8..15 hold
              its old Model) goes back to that Model and stays, else clearBlock on it (wherever the user moved it);
              then, only when path 1A's output still reads Path 2A, back to Multi (any other output is kept).
              A preset load (0x0402 / 0x0301) forgets the old Model: a saved adopted engine is an engine on 4.
    then dsp_model_unlock(0). Our own calls' notices are queued behind the current one (never nested) and arrive as
    ordinary notices (DSP 1 positions, 0x1406, 0x1808): they only refresh SHADOW.
Never on preset load (only 0x0402 / 0x0301 refresh the shadow), never with Spillover on, never a second attempt.
A FULLNAM1-style preset (NAM on DSP 1 only, Model 2) is left alone, also when a path 1 block's model list is
scrolled across NAM (the delete's link-Model test); on a standby Model (1 / 3 / 6) the scroll adopts it and puts it
back on its Model (the path 1A output then ends on Multi). PRE rule G (fullnam_cost.PRE_DOC_G)
greys a NAM item for path 1 while path 2 holds any other block, so the insert normally finds path 2 empty; PRE rule S
greys NAM on both paths while Preset Spillover is on.
"""

ROUTE_DOC_STEREO = """\
FULLNAM5 stereo routing (fullnam_route.build(stereo=True); ROUTE_DOC is the routing without it).
Path 1A's output never goes to Path 2A: the engine takes path 1's NAM audio over the link, so path 1 stays stereo on
Multi and path 2A's input is set to None (no dry). Path 2A's input: setPathInput 0x28139ac0(0, 20, v), v 0 None,
1 Multi, 2 Guitar .. 16 USB 7/8 (17 and up: -3); the byte DSP 1 struct + 0x2d; stock new-preset default 0 None
(0x280fe314 at 0x280fe3ac, Spillover off).
  INSERT / ADOPT (where ROUTE_DOC routes 1A -> Path 2A): ST_ADD. 1A reads Path 2A (a preset made on FULLNAM4) -> Multi;
          any other output (Multi, Path 2B, Path 2A+B, 1/4", XLR, ..) kept. 2A's input reads None: nothing (no call,
          MEM2A as it is: a re-add never overwrites a memory with None); else MEM2A := 0xA55A0000 | 2A's input (a
          stale memory replaced), MEM2ID := the stored preset index (PRESET_IDX) and 2A's input -> None.
  DELETE / REPLACE (where ROUTE_DOC puts 1A Path 2A back to Multi): ST_DEL = ST_RIN, then 1A Path 2A -> Multi as
          ROUTE_DOC (any other output kept).
  ST_RIN (the input half; also fullnam_lock's MEM2A sweep): MEM2A used up; when it held a value other than None,
          the stored preset index still equals MEM2ID (the memory is this preset's: a load stores the next preset's
          index before it loads, so a notice handled after it, or a lost 0x0402, finds another index: no call) and
          2A's input still reads None, 2A's input goes back to it (a value set by hand since is kept); without a
          memory 2A's input keeps what it reads (None, the stock default, unless changed by hand).
  0x0402 (preset load): MEM2A := 0 with SHADOW. 0x0301 (DSP cleared): SHADOW only; MEM2A stays for fullnam_lock's
          sweep (the Action panel's Clear All Blocks keeps the user's routing; the new-preset routine's own
          setPathInput(0, 20, None) voids MEM2A through fullnam_lock's G4). Never any routing call on load.
MEM2A belongs to our engine: fullnam_lock's sweep (block notices) runs ST_RIN once DSP 0 or DSP 1 holds no NAM (the
engine kept as the user's by FN4's B1, deleted with H1 giving up, Clear All Blocks), and G4 voids it when a stock
caller writes 2A's input.
Adopted engines (FULLNAM5): the delete gives an adopted engine (SHADOW bits 8..15) its old Model back
whatever its Model reads (ROUTE_DOC: only on 4 / 5), then ST_DEL; a non-adopted engine is ours only on 4 / 5 as
ROUTE_DOC. The INSERT (and fullnam_lock's H1 through ST_INS) clears SHADOW bits 8..15 (ST_NEW): a new engine is
never adopted, so a stale old Model from an engine deleted by hand never lands on ours.
Our setPathInput posts 0x1707 (position 20), set_out 0x1808: neither is a block notice, nothing reacts to them.
fullnam_lock's H1 heal and H4 call ST_ADD / ST_DEL (the same rules); its G4 / G5 let the route block's calls through.
"""


ROUTE_DOC_FN6A = """\
FN6a (build(.., engine_pid=517, own=PRE's OWN); apply_e0(.., fn6a=symbols); build_floor2 --full): ROUTE_DOC_STEREO's
block with two ids. DSP 0's SCAN and the 0x0E05 delete trigger key on NAM A2 Full (383); DSP 1's census and the
insert's descriptor {0, 517, -1} on the engine; NAM A2 Lite (380) is neither: a Lite on path 1 never inserts an
engine, a Lite on path 2 is "another block" (never adopted, never deleted, blocks the insert). The insert sets
PRE's OWN word (fullnam_cost.PRE_DOC_FN6A) to 1 before its setBlockModel and back to 0 after it, whatever the
answer, so PRE lets exactly that engine add through C1. PRE is FN6a's own (built by stage_full, kept as it is here:
no rule-G rebuild). FN's seg0 block (fn6a_place: the guard, PRE, then the route block) lies at the start of the tables'
hole (NAM_TABLES_SDRAM: stage_main leaves the cave's tables range as zeros); stage_full writes the guard and PRE there,
apply_e0_fn6a writes the route block right after PRE over the hole's zeros: seg0's length and every other segment's
bytes stay. The lock (fullnam_lock) and the FN6c ARM tail (stage_full.fn6c_apply_e0) follow the block in the hole, at
the places fn6a_place gives for their sizes.
"""

ROUTE_DOC_RELEASE = """\
The release profile (NAM_RELEASE=1 with NAM_AFB=1, read by apply_e0_fn6a at call time; build(.., release=True)): Full's
Model on path 1 is the store slot AFB plays (nam_afb.py, C_SELM), so the insert (and ADOPT, which joins it) never sets
path 1's Model: the first `bne k_route` after path 1's getParam is `b k_route` (16-bit both), and a new Full keeps the
Model it has (a new block's default 1 = slot 1). The engine still goes to Model 4. Same length and labels as the FN6c
block; the debug twin (NAM_FN_OVERLAY) keeps FN6c's insert (path 1's default 1 -> 4). apply_e0_fn6a's info (the build
json's ROUTE) gains "release": true in the release only.
"""


def fn6a_size(full_pid, engine_pid):
    """The FN6a route block's size in bytes (base independent for a word-aligned base)."""
    return len(build(0x1000, full_pid, True, engine_pid, 0x1000).assemble())


def hole_start():
    """The tables' hole's start: HOOK's end (arm_guards.CAVE + HOOK's size, word aligned; the tables start there,
    whatever their size)."""
    return ag.CAVE + ((len(ag.build().assemble()) + 3) & ~3)


def lite_filter(lite=None):
    """Whether the tables' hole holds the NAM_STORE_LITE filter (its room is 24 B larger): lite, or when None the
    environment's NAM_STORE_LITE (at call time, as the release profile is read). Every other path: the Full store room."""
    return os.environ.get("NAM_STORE_LITE") == "1" if lite is None else bool(lite)


def fn_hole(end=None, settings=0, lite=None, every=None):
    """The tables' hole [hole_start(), end) as the allocator (fn_hole.Hole) every FN placement replays: its last
    filter_room() bytes reserved for the IR filter (filter_place), the info_room() bytes below them for the editor info
    module (info_place), the rest for FN's modules from the start up (fn6a_place). Both reservations hold whether or not
    the build has the module, so FN's modules never depend on those switches and the two addresses are the same in every
    mix. settings: the settings module's room (settings.py, a mix whose features declare on-unit settings; with the
    Powercab volume module behind the settings module, in the same room), reserved
    below the info module's (stage_full.settings_place; 0: none); a built image's is settings_room(im), image_fn_hole.
    end: the hole's end (stage_main's `hole`, image_hole_end); None: no end and no reservation (a placement without an
    image: the listing demos). every: info_room's (None: the switch in force; a reader of an image gives the image's,
    image_every, as image_fn_hole does)."""
    h = FH.Hole(hole_start(), end)
    if end is not None:
        h.reserve("filter", filter_room(lite))
        h.reserve("info", info_room(every))
        if settings:
            h.reserve("settings", settings)
    return h


def settings_room(im, hole_end, lite=None):
    """The settings module's room in the tables' hole of a built Entry 0 (an Image; hole_end: image_hole_end): from the
    module's address, which the trampoline at settings.LIMITS names, up to the info module's room; 0 when the image has
    no settings module in the hole (none, or #38's own placement: the cave, after segment 1, the reserve)."""
    import settings
    tr = im.rd(settings.LIMITS, 8)
    if tr[:4] != settings.tramp(0)[:4]:
        return 0
    base = (struct.unpack_from("<I", tr, 4)[0] & ~1) - settings.load()[1]["fs_limits"]
    top = fn_hole(hole_end, lite=lite, every=image_every(im)).top()
    return top - base if hole_start() <= base < top else 0


def image_fn_hole(im, lite=None):
    """fn_hole of a built Entry 0 (NAM_TABLES_SDRAM=1), with its settings module's room when it has one there. lite: as
    fn_hole's (None: the environment's NAM_STORE_LITE). The hole's end and the info module's room are the image's own
    (image_hole_end, image_every), whatever this process's switch: .at("info") / .at("filter") are the image's places."""
    import settings
    with settings.assume(settings.image_has_module(im)):     # (the filter's and the info module's rooms: the image's)
        end = image_hole_end(im)
        return fn_hole(end, settings_room(im, end, lite), lite, image_every(im))


def fn6a_place(syms, full_pid, engine_pid, tail=(), hole=None):
    """FN's modules in the tables' hole, back to back, each word aligned, from the hole's start (fn_hole: hole, a fresh
    fn_hole(..); None: fn_hole() without an end). First FN's seg0 block: the guard (fullnam_guard.build), PRE
    (fullnam_cost.build_fn6a) and the route block, their sizes from the builders (each is base independent for a
    word-aligned base). Then, from the block's end, the lock (fullnam_lock.apply_e0 builds it there) and the modules
    after it: tail = [(name, size)] in their order, from the lock on (stage_full.fn6c_apply_e0: the lock, the 0x13
    command module, the store core, AFB, the boot stub, the FN6c 0x4f table; each size base independent too). syms:
    {lite, full, engine} symbols (and, with them, the Lite kind's other blocks': fullnam_cost.pre_kind sizes PRE by
    them); the ids: Full's and the engine's.
    -> dict(guard, pre, route, end (the block's end), lock (= end), each tail name, tail_end)."""
    r4 = FH.r4
    gsz = r4(len(G.build(0x1000, syms["full"], syms["engine"]).assemble()))
    psz = r4(len(C.build_fn6a(0x1000, ag.CAVE, syms["full"], syms["engine"], syms["lite"], **C.pre_kind(syms)).assemble()))
    rsz = r4(fn6a_size(full_pid, engine_pid))
    h = fn_hole() if hole is None else hole
    assert h.start == hole_start() and h.next_free() == h.start, "fn6a_place: FN's modules start a fresh hole"
    out = dict(guard=h.take("guard", gsz), pre=h.take("pre", psz), route=h.take("route", rsz))
    out["end"] = out["lock"] = h.next_free()
    for name, size in tail:
        assert name not in out or name == "lock", f"fn6a_place: {name} placed twice"
        va = h.take(name, size)
        assert name != "lock" or va == out["lock"], "fn6a_place: the lock is not the tail's first module"
        out[name] = va
    out["tail_end"] = h.next_free()
    return out


def filter_room(lite=None):
    """The bytes at the tables' hole's end that FN's modules leave for the IR / NAM slot filter (ir_filter.py, NAM_IR_FILTER=1;
    the Lite's id only beside NAM Full), word aligned: the filter's size, kept free whether or not the build has it, so
    FN's modules never depend on that switch. lite (NAM_STORE_LITE; None: the environment's): the lite variant's size
    (ir_filter_lite.bin, 24 B more: the info room and everything below it moves down by that)."""
    import ir_filter
    return ir_filter.room(lite_filter(lite))


def filter_place(hole_end, lite=None):
    """The IR filter's place under NAM Full: the tables' hole's last filter_room() bytes (fn_hole's "filter"), past FN's
    tail (the filter must not follow segment 1: Look A's header follows it). hole_end: the hole's end (stage_main's
    `hole`)."""
    return fn_hole(hole_end, lite=lite).at("filter")


def info_room(every=None):
    """The editor info module's room under NAM Full (unbound_info, command 0x4f): the largest base module stage_main can
    build beside NAM Full (unbound_info.build with FN's blocks, stage_full.fn6a_blocks(): three, or six with
    fn1_arm_facts.FN_ALL_BLOCKS, and every feature flag of unbound_info.FEATURES on), word aligned. The FN6c variant
    that replaces it is padded to the room, so what the room holds beyond the FN6c code is the variant's headroom.
    every: None, the switch in force; a reader of an image gives the image's (image_every)."""
    import unbound_info
    import stage_full
    flags = {flag: "1" for _, flag in unbound_info.FEATURES}
    room = (len(unbound_info.build(0x1000, stage_full.fn6a_blocks(every), 0x1001, flags)) + 3) & ~3
    assert unbound_info.load(fn6c=True)[1]["ui_table"] <= room, "the FN6c info module's code does not fit the room"
    return room


def info_place(hole_end, lite=None, every=None):
    """The editor info module's place under NAM Full: the info_room() bytes below the IR filter's room at the tables'
    hole's end (fn_hole's "info"), never after segment 1 (Look A's header follows it). stage_main builds the module
    there, stage_full.fn6c_apply_e0 replaces it in place by its FN6c variant. hole_end: the hole's end (stage_main's
    `hole`). every: fn_hole's (a reader of an image: image_every, or image_fn_hole(im).at("info"))."""
    return fn_hole(hole_end, lite=lite, every=every).at("info")


def image_every(im):
    """Whether a built Entry 0 (an Image) is NAM Full with every NAM block, from the image itself: its Table 1 holds
    the NAM A2 Full's row and the rows of the NAM Pedal, NAM Lite 16 and NAM Lite 14 (fn1_arm_facts.FN_ALL_PIDS; all
    three or none beside a Full). The readers of an image (image_hole_end, image_fn_hole, settings_room) take the
    hole's end and the info module's room from this, never from this process's switch."""
    import stage_main as sm
    import fn1_arm_facts as F
    t1 = im.u32(sm.TAB1_BASE_PTRS[0])
    pids = {struct.unpack('<IHHI', im.rd(a, 12))[1] for a in range(t1, im.u32(sm.TAB1_END_PTR), 12)}
    more = {F.FN_ALL_PIDS[k] for k in F.FN_ALL_NAMES}
    if F.FN6A_PIDS["full"] not in pids:
        return False
    assert not more & pids or more <= pids, f"Table 1 holds some of the NAM blocks' rows beside NAM Full: {sorted(more & pids)}"
    return more <= pids


def image_hole_end(im):
    """The tables' hole's end in an Entry 0 that stage_main built with NAM_TABLES_SDRAM=1 (stage_main.sdram_tables, an
    Image): the tables sit at TABLES_HOME in their cave layout (Table 1, Table 2, the relocated browser lists, back to
    back), and the hole runs from hole_start() for as many bytes as they span (stage_full.hole_end: with every NAM
    block, to the three-model end; image_every reads that from the image's Table 1)."""
    import stage_main as sm
    pa, home = sm.pa, sm.TABLES_HOME
    a1 = im.u32(sm.TAB1_BASE_PTRS[0])
    assert a1 == home, f"Table 1 at {a1:#x}, not at {home:#x}: no tables' hole (NAM_TABLES_SDRAM)"
    a2, c2 = im.u32(sm.TAB2_BASE_PTR), pa._decode_thumb_movw(im.rd(sm.TAB2_CNT_INSN, 4))[1]
    ends = [im.u32(sm.TAB1_END_PTR), a2 + 44 * c2]
    for idx in range(pa.E0_BLIST_SLOTS):
        lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
        if home <= lp < sm.E2_COPY[1]:
            ends.append(lp + 48 * lc)
    import stage_full
    return stage_full.hole_end(hole_start() + max(ends) - home, image_every(im))


def image_hole(im):
    """The room for FN's modules in an Entry 0 that stage_main built with NAM_TABLES_SDRAM=1: fn_hole(image_hole_end(im))
    from its start to its reservations (the info module's room, info_place, and the IR filter's at the end,
    filter_place; the settings module's below them when the image has one there, settings_room). -> (start, end)."""
    h = image_fn_hole(im)
    return h.start, h.top()


def demo_place():
    """The listing demos' inputs (main() of fullnam_guard, fullnam_cost, this module, fullnam_lock): the --full build's
    symbols and ids (fn1_arm_facts.FN6A_SYMBOLS / FN6A_PIDS) and FN's seg0 block at fn6a_place. -> (syms, pids, place,
    PRE's OWN word); PRE with one Lite beside Full (--full sets NAM_FN6B)."""
    import fn1_arm_facts as F
    syms, pids = dict(F.FN6A_SYMBOLS), dict(F.FN6A_PIDS)
    place = fn6a_place(syms, pids["full"], pids["engine"])
    own = C.build_fn6a(place["pre"], ag.CAVE, syms["full"], syms["engine"], syms["lite"], 1).labels["own"]
    return syms, pids, place, own


class RouteAsm(G.GuardAsm):
    """GuardAsm plus `bt(label)`: a bl to a label of the same block, listed with its text."""

    def bt(self, target):
        self.items.append(("bl", target))


def listing(a):
    """fullnam_guard.listing, plus the bl items."""
    out, pc = [], a.base
    for it in a.items:
        if it[0] == "bl":
            out.append((pc, f"bl {G.hx(a.labels[it[1]])}"))
            pc += 4
            continue
        sub = G.GuardAsm(pc)
        sub.items, sub.labels = [it], a.labels
        out += G.listing(sub)
        pc += a.size(it, pc)
    return out


def check(a, code):
    """fullnam_guard.check with bl items: the code up to the pool disassembles to listing(a); the pool's words. Without
    capstone (the web builder's Pyodide) all but the disassembly compare: the bytes do not depend on it."""
    try:
        import capstone
    except ImportError:                    # (no capstone: the web builder's Pyodide)
        capstone = None
    end = a.labels["pool"] - a.base
    if capstone is not None:
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        got = [(i.address, f"{i.mnemonic} {i.op_str}".strip()) for i in md.disasm(code[:end], a.base)]
        want = listing(a)
        assert got == want, next(((g, w) for g, w in zip(got, want) if g != w), (len(got), len(want)))
    used = sum(a.size(it, 0) for it in a.items if it[0] in ("raw", "bcc", "lit", "litw", "ldrpc", "adr", "bl"))
    assert used <= end and end - used <= 2, (used, end)
    for _, name, value in (it for it in a.items if it[0] == "word"):
        assert struct.unpack_from("<I", code, a.labels[name] - a.base)[0] == value, name


def _words(b):
    b = b + bytes((-len(b)) & 3)
    return struct.unpack("<%dI" % (len(b) // 4), b)


def build(base, nam_pid=NAM_PID, stereo=False, engine_pid=None, own=None, release=False):
    """The route block at `base` (word aligned). -> RouteAsm (labels: thunk, wrap, scan, prep, pool, shadow).
    stereo=True (ROUTE_DOC_STEREO): the insert / delete routing by ST_ADD / ST_DEL (path 2A's input
    None and back, path 1A never to Path 2A), the memory word MEM2A after SHADOW. stereo=False is FULLNAM4's block,
    byte for byte.
    FN6a (ROUTE_DOC_FN6A; stereo only): nam_pid = NAM A2 Full's id (383: DSP 0's SCAN, the 0x0E05 delete trigger),
    engine_pid = the engine's (517: DSP 1's census, the insert's descriptor), own = the address of PRE's OWN word
    (fullnam_cost.build_fn6a), set around the insert's setBlockModel. engine_pid None: FN5's block byte for byte.
    release (ROUTE_DOC_RELEASE; FN6a only): the insert keeps path 1's Model (one branch unconditional; same length and
    labels). False: the FN6c block, byte for byte."""
    fn6a = engine_pid is not None
    assert not release or fn6a, "the release form is FN6a's"
    assert base % 4 == 0 and 0 < nam_pid < 1 << 16
    assert not fn6a or (stereo and 0 < engine_pid < 1 << 16 and engine_pid != nam_pid and own and own % 4 == 0),         "FN6a: the stereo block, two ids, PRE's OWN word"
    a = RouteAsm(base)
    sp_ld = lambda rt, off: (f"ldr r{rt}, [sp, {G.hx(off)}]" if off else f"ldr r{rt}, [sp]", ag.ldr_sp(rt, off))
    sp_add = lambda rd, off: (f"add r{rd}, sp, {G.hx(off)}", ag.add_sp(rd, off))

    def call(name):
        a.litw(12, name)
        a.i("blx ip", 0x47E0)

    inv = dict(eq="ne", ne="eq", hs="lo", lo="hs", mi="pl", pl="mi", hi="ls", ls="hi")
    nfar = [0]

    def far(cond, target):
        """b<cond> target out of a 16-bit conditional's reach: b<!cond> over a `b target`."""
        nfar[0] += 1
        a.b(inv[cond], f"far{nfar[0]}")
        a.b("al", target)
        a.label(f"far{nfar[0]}")

    def engine_model(fail):
        """ip = DSP 1's one NAM block (16..31) -> r5 = its position; prep; r0 = its Model ({int, 0..255}), else
        to `fail` (getParam refused, not an int, > 255)."""
        nfar[0] += 1
        a.i("mov r1, ip", ag.mov(1, 12))
        a.i("subs r1, #0x10", ag.subsi(1, 16))
        a.i("cmp r1, #8", ag.cmpi(1, 8))
        a.b("lo", f"k_e{nfar[0]}")
        a.i("adds r1, #2", ag.addsi(1, 2))
        a.label(f"k_e{nfar[0]}")
        a.i("adds r1, #0x15", ag.addsi(1, 21))                       # 20 + (b < 8 ? b + 1 : b + 3)
        a.i("mov r5, r1", ag.mov(5, 1))
        a.bt("prep")
        a.i("movs r0, #0", ag.movs(0, 0))
        a.i("mov r1, r5", ag.mov(1, 5))
        a.i(*sp_add(2, F_Q))
        a.i(*sp_add(3, F_OUT))
        call("f_get_param")
        a.i("cmp r0, #0", ag.cmpi(0, 0))
        a.b("ne", fail)
        a.i(*sp_add(3, F_OUT))
        a.i("ldrb r0, [r3]", ag.ldrb_imm(0, 3, 0))
        a.i("cmp r0, #2", ag.cmpi(0, 2))
        a.b("ne", fail)                                              # not an int
        a.i("ldrb r0, [r3, #2]", ag.ldrb_imm(0, 3, 2))
        a.i("ldrb r1, [r3, #3]", ag.ldrb_imm(1, 3, 3))
        a.i("orrs r0, r1", 0x4300 | 1 << 3 | 0)
        a.i("ldrb r1, [r3, #4]", ag.ldrb_imm(1, 3, 4))
        a.i("orrs r0, r1", 0x4300 | 1 << 3 | 0)
        a.i("cmp r0, #0", ag.cmpi(0, 0))
        a.b("ne", fail)
        a.i("ldrb r0, [r3, #1]", ag.ldrb_imm(0, 3, 1))

    # ---- THUNK: the 4 stock instructions the patch replaced, then back into the stock fan-out
    a.label("thunk")
    a.i("push {r4, r5, r6, r7, lr}", 0xB5F0)
    a.i("mov r4, r0", 0x4604)
    a.i("sub sp, #0x54", 0xB095)
    a.i("movs r0, #0", 0x2000)
    a.ldrpc("k_cont")
    # ---- WRAP (the patch jumps here; r0 = the notice record, lr = the bus's return)
    a.label("wrap")
    a.i("push {r4, r5, r6, r7, lr}", ag.PUSH_R4_R7_LR)
    a.i(f"sub sp, {G.hx(F_SIZE)}", 0xB080 | F_SIZE // 4)
    a.i("ldrh r5, [r0, #4]", 0x8800 | (4 // 2) << 6 | 0 << 3 | 5)     # r5 = the code (read before stock runs)
    a.i("ldr r6, [r0, #8]", ag.ldr_imm(6, 0, 8))                     # r6 = the position
    a.i("ldr r7, [r0, #0x10]", ag.ldr_imm(7, 0, 0x10))               # r7 = the old preset id (0x0E05)
    a.i("mov r4, lr", ag.mov(4, ag.LR))                              # r4 = the caller
    a.bt("thunk")                                                    # the stock fan-out, r0-r3 / ip as it got them
    a.i("str r0, [sp]", 0x9000)                                      # stock's return value, given back at the end
    # ---- the early outs: no lock, no core call; at most one store (SHADOW, on 0x0402 / 0x0301)
    a.lit(3, "k_pret")
    a.i("cmp r4, r3", ag.cmpr(4, 3))
    far("eq", "done")                                                # the preset-event path: nothing
    a.lit(3, "k_0402")
    a.i("cmp r5, r3", ag.cmpr(5, 3))
    far("eq", "refresh")
    a.lit(3, "k_0301")
    a.i("cmp r5, r3", ag.cmpr(5, 3))
    far("eq", "refresh")
    a.i("uxtb r3, r5", 0xB2C0 | 5 << 3 | 3)
    a.i("cmp r3, #5", ag.cmpi(3, 5))
    far("ne", "done")                                                # not a block notice: nothing
    a.i("movs r0, #0", ag.movs(0, 0))
    call("f_ready")
    a.i("cmp r0, #0", ag.cmpi(0, 0))
    far("eq", "done")                                                # core not ready: nothing
    # ---- a block notice: the core lock before any core record is read
    a.i("movs r0, #0", ag.movs(0, 0))
    call("f_lock")
    a.bt("scan")
    a.i("mov r4, r0", ag.mov(4, 0))                                  # r4 = now (DSP 0's NAM position or 0xff)
    a.adr(2, "shadow")
    a.i("ldr r1, [r2]", ag.ldr_imm(1, 2, 0))                         # r1 = the shadow as it was
    a.i("lsrs r3, r1, #8", 0x0800 | 8 << 6 | 1 << 3 | 3)
    a.i("uxtb r3, r3", 0xB2C0 | 3 << 3 | 3)
    a.i("lsls r3, r3, #8", 0x0000 | 8 << 6 | 3 << 3 | 3)             # the adopted engine's old Model, kept
    a.i("orrs r3, r0", 0x4300 | 0 << 3 | 3)
    a.lit(0, "k_tag")
    a.i("orrs r3, r0", 0x4300 | 0 << 3 | 3)
    a.i("str r3, [r2]", 0x6000 | 2 << 3 | 3)                         # SHADOW := tag | old Model << 8 | now
    a.i("lsrs r3, r1, #0x10", 0x0800 | 16 << 6 | 1 << 3 | 3)
    a.lit(2, "k_tag16")
    a.i("cmp r3, r2", ag.cmpr(3, 2))
    a.b("eq", "k_valid")
    a.i("movs r1, #0xff", ag.movs(1, 0xFF))                          # never refreshed since boot: before := none
    a.label("k_valid")                                               # (an insert can happen; a delete / replace cannot)
    a.i("uxtb r1, r1", 0xB2C0 | 1 << 3 | 1)
    a.i(f"str r1, [sp, #{F_BEFORE}]", 0x9000 | 1 << 8 | F_BEFORE // 4)   # before
    a.i("cmp r6, #0x14", ag.cmpi(6, 20))
    a.b("hs", "out1")                                                # not a DSP 0 position (ours: 21..)
    a.lit(3, "k_0a05")
    a.i("cmp r5, r3", ag.cmpr(5, 3))
    a.b("eq", "k_ae")
    a.lit(3, "k_2f05")
    a.i("cmp r5, r3", ag.cmpr(5, 3))
    a.b("eq", "k_ae")
    a.lit(3, "k_0e05")
    a.i("cmp r5, r3", ag.cmpr(5, 3))
    a.b("ne", "out1")                                                # moves 0x0D05 / 0x2705 and the rest: refresh only
    a.lit(3, "k_pid")                                                # 0x0E05: r7 := 1 if the cleared block was NAM, else 0
    a.i("movs r2, #0", ag.movs(2, 0))
    a.i("cmp r7, r3", ag.cmpr(7, 3))
    a.b("ne", "k_e")
    a.i("movs r2, #1", ag.movs(2, 1))
    a.label("k_e")
    a.i("mov r7, r2", ag.mov(7, 2))
    a.b("al", "k_go")
    a.label("k_ae")
    a.i("movs r7, #2", ag.movs(7, 2))                                # 0x0A05 / 0x2F05: r7 := 2
    a.label("k_go")
    a.lit(3, "k_spill")
    a.i("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
    a.i("cmp r3, #0", ag.cmpi(3, 0))
    a.b("ne", "out1")                                                # Spillover on: nothing at all (R6)
    a.lit(3, "k_core")
    a.i(f"ldrb r3, [r3, {G.hx(STATE_OFF)}]", ag.ldrb_imm(3, 3, STATE_OFF))
    a.i("cmp r3, #2", ag.cmpi(3, 2))
    a.b("ne", "out1")                                                # core busy: give up for this edit
    a.lit(3, "k_busy")
    a.i("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
    a.i("cmp r3, #0", ag.cmpi(3, 0))
    a.b("ne", "out1")
    # DSP 1's census: r0 = NAM blocks + 0x20 x other blocks (1 = exactly one block, NAM), ip = the last NAM block
    # (FN6a: the engine's id; a Lite or a Full on DSP 1 is another block)
    a.lit(3, "k_eng" if fn6a else "k_pid")
    a.i("mov lr, r3", ag.mov(14, 3))
    a.lit(1, "k_pid16")
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("movs r2, #0x10", ag.movs(2, 16))
    a.label("d_loop")
    a.i("ldr r3, [r1]", ag.ldr_imm(3, 1, 0))
    a.i("adds r3, #1", ag.addsi(3, 1))
    a.b("eq", "d_next")                                              # -1: empty
    a.i("subs r3, #1", ag.subsi(3, 1))
    a.i("cmp r3, lr", 0x4500 | 14 << 3 | 3)
    a.b("ne", "d_other")
    a.i("adds r0, #1", ag.addsi(0, 1))
    a.i("mov ip, r2", ag.mov(12, 2))
    a.b("al", "d_next")
    a.label("d_other")
    a.i("adds r0, #0x20", ag.addsi(0, 0x20))
    a.label("d_next")
    a.i(f"adds r1, {G.hx(REC_SIZE)}", ag.addsi(1, REC_SIZE))
    a.i("adds r2, #1", ag.addsi(2, 1))
    a.i("cmp r2, #0x20", ag.cmpi(2, 32))
    a.b("ne", "d_loop")
    a.i(*sp_ld(1, F_BEFORE))                                         # r1 = before
    a.i("cmp r4, #0xff", ag.cmpi(4, 0xFF))
    a.b("eq", "k_del")
    # INSERT: a 0x0A05 / 0x2F05 at the position where the NAM block now is, path 2 empty; whatever before is: a notice
    # still waiting from an earlier edit finds this block in the records already and makes it before
    a.i("cmp r7, #2", ag.cmpi(7, 2))
    a.b("ne", "out1")
    a.i("cmp r6, r4", ag.cmpr(6, 4))
    a.b("ne", "out1")
    a.i("cmp r0, #0", ag.cmpi(0, 0))
    a.b("ne", "k_adopt")                                             # path 2 not empty: see ADOPT
    a.adr(3, "k_desc")
    a.i("ldm r3!, {r0, r1, r2}", 0xC800 | 3 << 8 | 0b111)
    a.i(*sp_add(3, F_BUF))
    a.i("stm r3!, {r0, r1, r2}", 0xC000 | 3 << 8 | 0b111)
    if fn6a:                                                         # FN6a: PRE's OWN := 1 (our engine add)
        a.lit(3, "k_own")
        a.i("movs r0, #1", ag.movs(0, 1))
        a.i("str r0, [r3]", 0x6000 | 3 << 3 | 0)
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i(f"movs r1, {G.hx(POS_ENGINE)}", ag.movs(1, POS_ENGINE))
    a.i(*sp_add(2, F_BUF))
    call("f_set_model")                                              # setBlockModel(0, 21, {0, NAM, -1})
    if fn6a:                                                         # OWN := 0 whatever the answer
        a.lit(3, "k_own")
        a.i("movs r1, #0", ag.movs(1, 0))
        a.i("str r1, [r3]", 0x6000 | 3 << 3 | 1)
    a.i("cmp r0, #0", ag.cmpi(0, 0))
    a.b("ne", "out1")                                                # refused (-0x132) / busy (-0x133): give up
    if stereo:
        a.bt("st_new")                                               # FULLNAM5: a new engine is ours, not adopted
    a.bt("prep")
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i(f"movs r1, {G.hx(POS_ENGINE)}", ag.movs(1, POS_ENGINE))
    a.i(*sp_add(2, F_Q))
    a.i(*sp_add(3, F_BUF))
    call("f_set_param")                                              # the engine: Model 4
    a.label("k_p1")
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("mov r1, r4", ag.mov(1, 4))
    a.i(*sp_add(2, F_Q))
    a.i(*sp_add(3, F_OUT))
    call("f_get_param")                                              # path 1's Model
    a.i("cmp r0, #0", ag.cmpi(0, 0))
    a.b("al" if release else "ne", "k_route")                        # release: path 1's Model stays (the slot)
    a.i(*sp_add(3, F_OUT))
    a.i("ldrb r0, [r3]", ag.ldrb_imm(0, 3, 0))
    a.i("cmp r0, #2", ag.cmpi(0, 2))
    a.b("ne", "k_route")                                             # not an int
    a.i("ldrb r0, [r3, #1]", ag.ldrb_imm(0, 3, 1))
    a.i("cmp r0, #1", ag.cmpi(0, 1))
    a.b("ne", "k_route")
    a.i("ldrb r0, [r3, #2]", ag.ldrb_imm(0, 3, 2))
    a.i("ldrb r1, [r3, #3]", ag.ldrb_imm(1, 3, 3))
    a.i("orrs r0, r1", 0x4300 | 1 << 3 | 0)
    a.i("ldrb r1, [r3, #4]", ag.ldrb_imm(1, 3, 4))
    a.i("orrs r0, r1", 0x4300 | 1 << 3 | 0)
    a.i("cmp r0, #0", ag.cmpi(0, 0))
    a.b("ne", "k_route")                                             # not the default 1: the user's / paste's Model stays
    a.bt("prep")
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("mov r1, r4", ag.mov(1, 4))
    a.i(*sp_add(2, F_Q))
    a.i(*sp_add(3, F_BUF))
    call("f_set_param")                                              # path 1: Model 4
    a.label("k_route")
    if stereo:
        a.bt("st_add")                                               # FULLNAM5: path 2A's input -> None (ST_ADD)
    else:
        a.i("movs r0, #0", ag.movs(0, 0))
        a.i(f"movs r1, #{POS_OUT1A}", ag.movs(1, POS_OUT1A))
        a.i(f"movs r2, #{OUT_2A}", ag.movs(2, OUT_2A))
        call("f_set_out")                                            # path 1A -> Path 2A
    a.label("out1")
    a.b("al", "out")
    # ADOPT: path 2 holds exactly one block, a NAM block (an engine left on standby, a hand-built one): its Model
    # 1 / 3 / 6 (standby on path 2) -> 4, the old Model kept in SHADOW bits 8..15 for the delete; already 4 -> as is;
    # 2 (FULLNAM1 play), 5 (loop test), 7 and anything else: nothing. Then path 1 and the routing as an insert.
    # Only with before none: else the engine is ours, on 3 while a capture is changed.
    a.label("k_adopt")
    a.i("cmp r1, #0xff", ag.cmpi(1, 0xFF))
    a.b("ne", "out1")
    a.i("cmp r0, #1", ag.cmpi(0, 1))
    a.b("ne", "out1")                                                # path 2 holds another block: nothing
    engine_model("out1")
    a.i(f"cmp r0, #{MODEL_LINK}", ag.cmpi(0, MODEL_LINK))
    a.b("eq", "k_p1")
    for k, m in enumerate(MODELS_STANDBY):
        a.i(f"cmp r0, #{m}", ag.cmpi(0, m))
        a.b("eq" if k < len(MODELS_STANDBY) - 1 else "ne", "k_std" if k < len(MODELS_STANDBY) - 1 else "out1")
    a.label("k_std")
    a.adr(2, "shadow")
    a.i("ldr r1, [r2]", ag.ldr_imm(1, 2, 0))
    a.i("lsrs r1, r1, #0x10", 0x0800 | 16 << 6 | 1 << 3 | 1)
    a.i("lsls r1, r1, #0x10", 0x0000 | 16 << 6 | 1 << 3 | 1)
    a.i("orrs r1, r4", 0x4300 | 4 << 3 | 1)
    a.i("lsls r0, r0, #8", 0x0000 | 8 << 6 | 0 << 3 | 0)
    a.i("orrs r1, r0", 0x4300 | 0 << 3 | 1)
    a.i("str r1, [r2]", 0x6000 | 2 << 3 | 1)                         # SHADOW := tag | old Model << 8 | now
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("mov r1, r5", ag.mov(1, 5))
    a.i(*sp_add(2, F_Q))
    a.i(*sp_add(3, F_BUF))
    call("f_set_param")                                              # the engine: Model 4
    a.b("al", "k_p1")
    # DELETE / REPLACE: no NAM block on DSP 0 now; the shadow's position; DSP 1 = exactly one block, NAM, on a link
    # Model (4 / 5): adopted (SHADOW holds its old Model) -> back to that Model, else clearBlock; then the routing
    a.label("k_del")
    a.i("cmp r1, #0xff", ag.cmpi(1, 0xFF))
    a.b("eq", "out")
    a.i("cmp r6, r1", ag.cmpr(6, 1))
    a.b("ne", "out")
    a.i("cmp r7, #0", ag.cmpi(7, 0))
    a.b("eq", "out")                                                 # 0x0E05 of a block that was not NAM
    a.i("cmp r0, #1", ag.cmpi(0, 1))
    a.b("ne", "out")
    # only a link engine: its Model must read {int, 4 or 5} (path 2's link play / loop test, fn2_layout MODEL KNOB);
    # any other Model (2 FULLNAM1 play, 3 standby, 7 or anything else: standby on path 2) is the user's block: kept
    engine_model("out")
    if stereo:
        # FULLNAM5: an adopted engine (SHADOW bits 8..15) goes back to its old Model whatever its Model reads now
        # otherwise only a link engine (4 / 5) is ours
        a.i("mov r3, r0", ag.mov(3, 0))
        a.adr(2, "shadow")
        a.i("ldr r1, [r2]", ag.ldr_imm(1, 2, 0))
        a.i("lsrs r0, r1, #8", 0x0800 | 8 << 6 | 1 << 3 | 0)
        a.i("uxtb r0, r0", 0xB2C0 | 0 << 3 | 0)
        a.i("cmp r0, #0", ag.cmpi(0, 0))
        a.b("ne", "k_rest")                                          # adopted: its old Model back
        a.i(f"subs r3, #{MODEL_LINK}", ag.subsi(3, MODEL_LINK))
        a.i("cmp r3, #1", ag.cmpi(3, 1))
        a.b("hi", "out")                                             # not 4 / 5: the user's, left alone
        a.b("al", "k_clr")
        a.label("k_rest")
    else:
        a.i(f"subs r0, #{MODEL_LINK}", ag.subsi(0, MODEL_LINK))
        a.i("cmp r0, #1", ag.cmpi(0, 1))
        a.b("hi", "out")                                             # not 4 / 5: left alone
        a.adr(2, "shadow")
        a.i("ldr r1, [r2]", ag.ldr_imm(1, 2, 0))
        a.i("lsrs r0, r1, #8", 0x0800 | 8 << 6 | 1 << 3 | 0)
        a.i("uxtb r0, r0", 0xB2C0 | 0 << 3 | 0)
        a.i("cmp r0, #0", ag.cmpi(0, 0))
        a.b("eq", "k_clr")
    a.i("lsrs r1, r1, #0x10", 0x0800 | 16 << 6 | 1 << 3 | 1)
    a.i("lsls r1, r1, #0x10", 0x0000 | 16 << 6 | 1 << 3 | 1)
    a.i("adds r1, #0xff", ag.addsi(1, 0xFF))
    a.i("str r1, [r2]", 0x6000 | 2 << 3 | 1)                         # SHADOW := tag | none (old Model used up)
    a.i(*sp_add(3, F_BUF))
    a.i("strb r0, [r3, #1]", 0x7000 | 1 << 6 | 3 << 3 | 0)           # the value {int, the old Model}
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("mov r1, r5", ag.mov(1, 5))
    a.i(*sp_add(2, F_Q))
    call("f_set_param")                                              # the adopted engine: back to its old Model
    a.b("al", "k_back")
    a.label("k_clr")
    a.i("movs r0, #0", ag.movs(0, 0))
    a.i("mov r1, r5", ag.mov(1, 5))
    call("f_clear")
    a.label("k_back")
    if stereo:
        a.bt("st_del")                                               # FULLNAM5: 2A's input back, 1A Path 2A -> Multi
    else:
        a.lit(3, "k_out1a")
        a.i("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
        a.i("cmp r3, #2", ag.cmpi(3, OUT_2A))
        a.b("ne", "out")
        a.i("movs r0, #0", ag.movs(0, 0))
        a.i(f"movs r1, #{POS_OUT1A}", ag.movs(1, POS_OUT1A))
        a.i(f"movs r2, #{OUT_MULTI}", ag.movs(2, OUT_MULTI))
        call("f_set_out")                                            # back to Multi
    a.label("out")
    a.i("movs r0, #0", ag.movs(0, 0))
    call("f_unlock")
    a.label("done")
    a.i("ldr r0, [sp]", ag.ldr_sp(0, 0))
    a.i(f"add sp, {G.hx(F_SIZE)}", 0xB000 | F_SIZE // 4)
    a.i("pop {r4, r5, r6, r7, pc}", ag.POP_R4_R7_PC)
    # 0x0402 / 0x0301: the shadow from the records, no lock
    a.label("refresh")
    a.bt("scan")
    a.lit(3, "k_tag")
    a.i("orrs r3, r0", 0x4300 | 0 << 3 | 3)
    a.adr(2, "shadow")
    a.i("str r3, [r2]", 0x6000 | 2 << 3 | 3)
    if stereo:
        a.lit(3, "k_0402")
        a.i("cmp r5, r3", ag.cmpr(5, 3))
        a.b("ne", "done")                                            # 0x0301: MEM2A kept (fullnam_lock's sweep)
        a.i("movs r3, #0", ag.movs(3, 0))
        a.i("str r3, [r2, #4]", 0x6000 | 1 << 6 | 2 << 3 | 3)        # MEM2A := 0 (a preset load: no memory)
    a.b("al", "done")
    # ---- SCAN -> r0 = DSP 0's NAM position (block b 0..15 -> b < 8 ? b + 1 : b + 3), or 0xff; r1-r3 clobbered
    a.label("scan")
    a.lit(1, "k_pid0")
    a.i("movs r0, #0", ag.movs(0, 0))
    a.lit(2, "k_pid")
    a.label("s_loop")
    a.i("ldr r3, [r1]", ag.ldr_imm(3, 1, 0))
    a.i("cmp r3, r2", ag.cmpr(3, 2))
    a.b("eq", "s_hit")
    a.i(f"adds r1, {G.hx(REC_SIZE)}", ag.addsi(1, REC_SIZE))
    a.i("adds r0, #1", ag.addsi(0, 1))
    a.i("cmp r0, #0x10", ag.cmpi(0, 16))
    a.b("ne", "s_loop")
    a.i("movs r0, #0xff", ag.movs(0, 0xFF))
    a.i("bx lr", ag.BX_LR)
    a.label("s_hit")
    a.i("cmp r0, #8", ag.cmpi(0, 8))
    a.b("lo", "s_lo")
    a.i("adds r0, #2", ag.addsi(0, 2))
    a.label("s_lo")
    a.i("adds r0, #1", ag.addsi(0, 1))
    a.i("bx lr", ag.BX_LR)
    # ---- PREP: the query {-2, 0, 0} and the value {int, 4} into the caller's frame (a leaf: sp is the caller's)
    a.label("prep")
    a.adr(3, "k_query")
    a.i("ldm r3!, {r0, r1, r2}", 0xC800 | 3 << 8 | 0b111)
    a.i(*sp_add(3, F_Q))
    a.i("stm r3!, {r0, r1, r2}", 0xC000 | 3 << 8 | 0b111)
    a.adr(3, "k_val")
    a.i("ldm r3!, {r0, r1}", 0xC800 | 3 << 8 | 0b11)
    a.i(*sp_add(3, F_BUF))
    a.i("stm r3!, {r0, r1}", 0xC000 | 3 << 8 | 0b11)
    a.i("bx lr", ag.BX_LR)
    if stereo:
        _stereo(a, call)
    if sum(a.size(it, 0) for it in a.items) % 4:
        a.i("nop", 0xBF00)
    a.align4()
    a.label("pool")
    desc = _words(bytes([0]) + struct.pack("<Ii", engine_pid if fn6a else nam_pid, -1))   # setBlockModel's 9 bytes
    query = _words(struct.pack("<iiB", -2, 0, 0))                                # {model A, parameter 0 (Model), 0}
    val = _words(bytes([2]) + struct.pack("<I", MODEL_LINK))                     # {int, 4}
    for tag, ws in (("k_desc", desc), ("k_query", query), ("k_val", val)):
        for k, w in enumerate(ws):
            a.word(tag if k == 0 else f"{tag}{k}", w)
    for name, v in (("k_cont", CONT | 1), ("k_pret", PRESET_RET), ("k_0402", CODES["applied"]),
                    ("k_0301", CODES["dsp_cleared"]), ("k_0a05", CODES["changed"]), ("k_2f05", CODES["add"]),
                    ("k_0e05", CODES["cleared"]), ("k_tag", SHADOW_TAG << 16), ("k_tag16", SHADOW_TAG),
                    ("k_pid", nam_pid), ("k_pid0", REC0 + REC_PID), ("k_pid16", REC0 + 16 * REC_SIZE + REC_PID),
                    ("k_spill", SPILL), ("k_core", CORE), ("k_busy", BUSY), ("k_out1a", OUT1A),
                    *((f"f_{k}", v | 1) for k, v in FN.items())):
        a.word(name, v)
    if stereo:
        a.word("k_in2a", IN2A)
        a.word("k_pidx", PRESET_IDX)
        for k, v in FN_ST.items():
            a.word(f"f_{k}", v | 1)
    if fn6a:
        a.word("k_eng", engine_pid)
        a.word("k_own", own)
    a.word("shadow", 0)                                  # the one run-time word (0 = invalid until the first notice)
    if stereo:
        a.word("mem2a", 0)                               # FULLNAM5's second: 0xA55A0000 | 2A's input before our add
        a.word("mem2id", 0)                              # FULLNAM5's third: the stored preset index at that add
    return a


def _stereo(a, call):
    """ST_ADD / ST_DEL / ST_RIN (FULLNAM5): subroutines (push {r4, lr}; r0-r3, ip clobbered). Called by the insert /
    adopt (k_route) and the delete (k_back) inside the core lock, and by fullnam_lock's H1 heal / H4 / MEM2A sweep
    with the lock held."""
    t = a.i
    # ST_NEW (leaf): SHADOW bits 8..15 := 0 (a new engine of ours: no adopted old Model); r1-r3
    a.label("st_new")
    a.adr(2, "shadow")
    t("ldr r1, [r2]", ag.ldr_imm(1, 2, 0))
    t("movs r3, #0xff", ag.movs(3, 0xFF))
    t("lsls r3, r3, #8", 0x0000 | 8 << 6 | 3 << 3 | 3)
    t("bics r1, r3", 0x4380 | 3 << 3 | 1)
    t("str r1, [r2]", 0x6000 | 2 << 3 | 1)
    t("bx lr", ag.BX_LR)
    # ST_INS (fullnam_lock's H1 re-insert): ST_NEW, then ST_ADD
    a.label("st_ins")
    t("push {r4, lr}", 0xB510)
    a.bt("st_new")
    a.bt("st_add")
    t("pop {r4, pc}", 0xBD10)
    # ST_ADD: 1A Path 2A (a preset made on FULLNAM4) -> Multi, any other output kept; 2A's input reads None: nothing
    # (MEM2A as it is); else MEM2A := tag | 2A's input and 2A's input -> None
    a.label("st_add")
    t("push {r4, lr}", 0xB510)
    a.lit(3, "k_out1a")
    t("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
    t("cmp r3, #2", ag.cmpi(3, OUT_2A))
    a.b("ne", "sa_in")
    t("movs r0, #0", ag.movs(0, 0))
    t(f"movs r1, #{POS_OUT1A}", ag.movs(1, POS_OUT1A))
    t(f"movs r2, #{OUT_MULTI}", ag.movs(2, OUT_MULTI))
    call("f_set_out")                                                # path 1A: Path 2A -> Multi
    a.label("sa_in")
    a.lit(3, "k_in2a")
    t("ldrb r4, [r3]", ag.ldrb_imm(4, 3, 0))                         # r4 = 2A's input now
    t("cmp r4, #0", ag.cmpi(4, IN_NONE))
    a.b("eq", "sa_ret")                                              # None: no call, MEM2A kept
    a.adr(2, "mem2a")
    a.lit(1, "k_tag")
    t("orrs r1, r4", 0x4300 | 4 << 3 | 1)
    t("str r1, [r2]", 0x6000 | 2 << 3 | 1)                           # MEM2A := tag | input
    a.lit(1, "k_pidx")
    t("ldr r1, [r1]", ag.ldr_imm(1, 1, 0))
    t("str r1, [r2, #4]", 0x6000 | 1 << 6 | 2 << 3 | 1)              # MEM2ID := this preset's stored index
    t("movs r0, #0", ag.movs(0, 0))
    t(f"movs r1, {G.hx(POS_IN2A)}", ag.movs(1, POS_IN2A))
    t("movs r2, #0", ag.movs(2, IN_NONE))
    call("f_set_in")                                                 # path 2A's input -> None
    a.label("sa_ret")
    t("pop {r4, pc}", 0xBD10)
    # ST_DEL: ST_RIN, then 1A Path 2A -> Multi (any other output kept)
    a.label("st_del")
    t("push {r4, lr}", 0xB510)
    a.bt("st_rin")
    a.lit(3, "k_out1a")
    t("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
    t("cmp r3, #2", ag.cmpi(3, OUT_2A))
    a.b("ne", "sd_ret")
    t("movs r0, #0", ag.movs(0, 0))
    t(f"movs r1, #{POS_OUT1A}", ag.movs(1, POS_OUT1A))
    t(f"movs r2, #{OUT_MULTI}", ag.movs(2, OUT_MULTI))
    call("f_set_out")                                                # path 1A: Path 2A -> Multi
    a.label("sd_ret")
    t("pop {r4, pc}", 0xBD10)
    # ST_RIN: MEM2A used up; it held a value (not None) and 2A's input still reads None (ours) -> back to that value;
    # no memory: the stock default None (0x280fe3ac) stays (also fullnam_lock's MEM2A sweep)
    a.label("st_rin")
    t("push {r4, lr}", 0xB510)
    a.adr(2, "mem2a")
    t("ldr r1, [r2]", ag.ldr_imm(1, 2, 0))
    t("movs r0, #0", ag.movs(0, 0))
    t("str r0, [r2]", 0x6000 | 2 << 3 | 0)                           # MEM2A := 0
    t("lsrs r0, r1, #0x10", 0x0800 | 16 << 6 | 1 << 3 | 0)
    a.lit(3, "k_tag16")
    t("cmp r0, r3", ag.cmpr(0, 3))
    a.b("ne", "sd_out")                                              # no memory of this preset
    t("uxtb r2, r1", 0xB2C0 | 1 << 3 | 2)
    t("cmp r2, #0", ag.cmpi(2, IN_NONE))
    a.b("eq", "sd_out")                                              # it was None
    a.lit(3, "k_pidx")
    t("ldr r3, [r3]", ag.ldr_imm(3, 3, 0))
    a.adr(0, "mem2id")
    t("ldr r0, [r0]", ag.ldr_imm(0, 0, 0))
    t("cmp r0, r3", ag.cmpr(0, 3))
    a.b("ne", "sd_out")                                              # another preset's memory: used up, no call
    a.lit(3, "k_in2a")
    t("ldrb r3, [r3]", ag.ldrb_imm(3, 3, 0))
    t("cmp r3, #0", ag.cmpi(3, IN_NONE))
    a.b("ne", "sd_out")                                              # changed by hand since: kept
    t("movs r0, #0", ag.movs(0, 0))
    t(f"movs r1, {G.hx(POS_IN2A)}", ag.movs(1, POS_IN2A))
    call("f_set_in")                                                 # path 2A's input: back to the remembered value
    a.label("sd_out")
    t("pop {r4, pc}", 0xBD10)


def patch_bytes(wrap):
    """The 8 bytes for SITE: ldr.w pc, [pc] (reads the word right after it: the site is word aligned); .word WRAP | 1."""
    assert SITE % 4 == 0 and wrap % 2 == 0
    return struct.pack("<HHI", 0xF8DF, 0xF000, wrap | 1)


def nam_pid_of(im, sym):
    """Table 1's preset id for the NAM symbol (the row stage_main added)."""
    import stage_main as sm
    t1 = im.u32(sm.TAB1_BASE_PTRS[0])
    rows = [struct.unpack('<IHHI', im.rd(a, 12)) for a in range(t1, im.u32(sm.TAB1_END_PTR), 12)]
    (row,) = [r for r in rows if r[0] == sym]
    return row[1]


def fn6a_pids(im, syms):
    """{lite, full, engine[, pedal, l16, l14]} symbols -> their Table 1 preset ids in this Entry 0 (sm.Image),
    B1-checked (FN6A_PIDS, or FN_ALL_PIDS for the six)."""
    import fn1_arm_facts as F
    pids = {k: nam_pid_of(im, s) for k, s in syms.items()}
    F.fn6a_check(syms, pids)
    return pids


def release_profile(env=None):
    """ROUTE_DOC_RELEASE: the release profile's route and lock forms (NAM_RELEASE=1 with NAM_AFB=1 in env, os.environ by
    default, read at call time as the lock's HOLD switch is)."""
    env = os.environ if env is None else env
    return env.get("NAM_RELEASE") == "1" and env.get("NAM_AFB") == "1"


def listen_guard(im):
    """The public set call's entry as the Sidechain blocks leave it (assign_guard_arm, hook S): movw / movt / bx ip into a guard, whose
    trampoline has the call's 10 stock bytes and goes on right behind them. The guard only ever turns SC Listen Off, in a block that has it,
    and hands every other call on unchanged: ours set a NAM block's Model. -> the guard's address, None if the entry is not that."""
    import assign_guard_arm as gs
    va = FN["set_param"]
    assert va == gs.SET
    b = im.rd(va, 10)
    w = struct.unpack("<5H", b)

    def imm(hi, lo):
        return (hi & 0xF) << 12 | (hi >> 10 & 1) << 11 | (lo >> 12 & 7) << 8 | lo & 0xFF
    if w[0] & 0xFBF0 != 0xF240 or w[2] & 0xFBF0 != 0xF2C0 or (w[1] >> 8 & 15, w[3] >> 8 & 15) != (12, 12) or w[4] != 0x4760:
        return None
    at = imm(w[2], w[3]) << 16 | imm(w[0], w[1])
    if not at & 1:
        return None
    code = im.rd(at & ~1, 0x140)
    t = code.find(gs.STOCK[gs.SET])
    ok = t > 0 and struct.pack("<I", gs.RESUME | 1) in code[t:] and struct.pack("<I", gs.COPY | 1) in code
    return at & ~1 if ok else None


def check_entries(im, stock=None):
    """The stock functions the route block (stock: the lock) calls start as stock; the public set call may carry the Sidechain blocks' guard."""
    for va, want in (stock or FN_STOCK).items():
        got = im.rd(va, 4).hex()
        assert got == want or (va == FN["set_param"] and listen_guard(im)), f"{va:#x} is not the stock entry: {got}"


def apply_e0_fn6a(e0, syms, release=None):
    """FN6a: Entry 0 (swapped) with FN6a's guard and PRE at FN's seg0 block in the tables' hole (stage_full
    NAM_FN6A=1, fn6a_place) -> (Entry 0 with the FN6a route block right after PRE, written over the hole's zeros in
    place, info dict, log lines). syms: {lite, full, engine} symbols (fn1_arm_facts.fn6a_symbols, by name). PRE is
    checked byte for byte against fullnam_cost.build_fn6a and kept; no segment changes length. release: the release
    form (ROUTE_DOC_RELEASE); None: release_profile() of this process's environment."""
    release = release_profile() if release is None else bool(release)
    import stage_main as sm
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
    import l6ia
    im = sm.Image(e0)
    pids = fn6a_pids(im, syms)
    tramp = im.rd(ag.TRAMP, 8)
    pva = struct.unpack_from("<I", tramp, 4)[0] & ~1
    assert tramp == C.tramp_bytes(pva), f"0x28135070 does not jump to a PRE: {tramp.hex()}"
    kind = C.pre_kind(syms)
    pa_ = C.build_fn6a(pva, ag.CAVE, syms["full"], syms["engine"], syms["lite"], **kind)
    pc = pa_.assemble()
    C.check_fn6a(pa_, pc, **kind)
    assert im.rd(pva, len(pc)) == pc, "the bytes at PRE's address are not FN6a's PRE for these symbols"
    place = fn6a_place(syms, pids["full"], pids["engine"])
    _, _, l0, d0, _ = im.segs[0]
    assert (d0, sm.CAVE) == (0x10000000, ag.CAVE) and pva == place["pre"] and d0 <= place["guard"] and \
        place["end"] <= d0 + l0, f"PRE at {pva:#x}, not at FN's seg0 block in seg0 {place}"
    assert not any(im.rd(place["route"], place["end"] - place["route"])), \
        f"the route block's place {place['route']:#x}..{place['end']:#x} is not zeros (the tables' hole)"
    assert im.rd(SITE, 8) == SITE_STOCK and im.rd(CONT, 4) == CONT_STOCK, f"{SITE:#x} is not the stock fan-out"
    assert im.u32(CORE_LIT) == CORE and im.u32(FLOW_LIT) == FLOW0, "HelixCore / flow are not where the spec says"
    check_entries(im)
    assert im.rd(FN_ST["set_in"], 4).hex() == "2de9f047", "setPathInput is not the stock entry"
    assert im.rd(0x28139B3E, 4) == bytes.fromhex("07f00bfe") and im.rd(0x28141784, 2) == bytes.fromhex("6b68"), \
        "setPathInput's store call"
    assert im.rd(0x280FE3AC, 4) == bytes.fromhex("86f00102"), "the new-preset path 2 input default (eor r2, r6, #1)"
    own = pa_.labels["own"]
    rbase = place["route"]
    assert rbase == pva + ((len(pc) + 3) & ~3)
    ar = build(rbase, pids["full"], True, pids["engine"], own, release=release)
    cr = ar.assemble()
    check(ar, cr)
    assert ar.labels["mem2a"] == ar.labels["shadow"] + 4 and ar.labels["mem2id"] == ar.labels["mem2a"] + 4
    new_end = rbase + ((len(cr) + 3) & ~3)
    assert new_end == place["end"], (hex(new_end), place)
    im.wr(rbase, cr)                                   # over the hole's zeros: seg0 keeps its length
    wrap = ar.labels["wrap"]
    im.wr(SITE, patch_bytes(wrap))
    out = l6ia.fix_internal_crcs(bytes(im.b))
    info = dict(pre=pva, pre_len=len(pc), route=rbase, route_len=len(cr), end=new_end, wrap=wrap,
                thunk=ar.labels["thunk"], shadow=ar.labels["shadow"], patch=patch_bytes(wrap), pid=pids["full"],
                sym=syms["full"], stereo=True, mem2a=ar.labels["mem2a"], mem2id=ar.labels["mem2id"],
                st_add=ar.labels["st_add"], st_del=ar.labels["st_del"], st_ins=ar.labels["st_ins"],
                st_rin=ar.labels["st_rin"], fn6a=True, own=own, engine_pid=pids["engine"], engine_sym=syms["engine"],
                lite_pid=pids["lite"], lite_sym=syms["lite"])
    if release:                                        # (the key only in the release: the twin's json stays FN6c's)
        info["release"] = True
    log = [f"FN6a part R (stereo routing, Full {pids['full']} / engine {pids['engine']}): FN6a PRE {len(pc)} B at "
           f"{pva:#x} (OWN {own:#x}) kept; route block {len(cr)} B at {rbase:#x} (wrap {wrap:#x}, thunk "
           f"{ar.labels['thunk']:#x}, shadow {ar.labels['shadow']:#x}); FN's seg0 block {place['guard']:#x}..{new_end:#x} "
           f"in the tables' hole (seg0 {d0:#x}..{d0 + l0:#x} as it was); {SITE:#x} -> {patch_bytes(wrap).hex()}; "
           f"symbols Lite {syms['lite']:#x} ({pids['lite']}), Full {syms['full']:#x}, engine {syms['engine']:#x}"]
    if release:
        log[0] += "; release: the insert keeps path 1's Model (ROUTE_DOC_RELEASE)"
    return bytes(out), info, log


def apply_e0(e0, sym, stereo=False):
    """Entry 0 (swapped) with FULLNAM3's PRE last in the seg0 cave -> (Entry 0 with part R, info dict, log lines).
    sym: the NAM model's symbol in this image (fn1_arm_facts.nam_symbol; PRE's literal). Asserts every stock fact
    it relies on in this image, and that the input is exactly what stage_main gives with NAM_FULL=1 NAM_FULL_COST=1."""
    import stage_main as sm
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
    import l6ia
    im = sm.Image(e0)
    tramp = im.rd(ag.TRAMP, 8)
    pva = struct.unpack_from("<I", tramp, 4)[0] & ~1
    assert tramp == C.tramp_bytes(pva), f"0x28135070 does not jump to a PRE: {tramp.hex()}"
    a3 = C.build(pva, ag.CAVE, sym)
    c3 = a3.assemble()
    assert im.rd(pva, len(c3)) == c3, "the bytes at PRE's address are not FULLNAM3's PRE for this symbol"
    h0, p0, l0, d0, n0 = im.segs[0]
    assert (d0, sm.CAVE) == (0x10000000, ag.CAVE) and pva + ((len(c3) + 3) & ~3) == d0 + l0, \
        "PRE is not the last item of the seg0 cave"
    assert im.rd(SITE, 8) == SITE_STOCK and im.rd(CONT, 4) == CONT_STOCK, f"{SITE:#x} is not the stock fan-out"
    assert im.u32(CORE_LIT) == CORE and im.u32(FLOW_LIT) == FLOW0, "HelixCore / flow are not where the spec says"
    check_entries(im)
    if stereo:
        assert im.rd(FN_ST["set_in"], 4).hex() == "2de9f047", "setPathInput is not the stock entry"
        assert im.rd(0x28139B3E, 4) == bytes.fromhex("07f00bfe") and im.rd(0x28141784, 2) == bytes.fromhex("6b68"), \
            "setPathInput's store call"
        assert im.rd(0x280FE3AC, 4) == bytes.fromhex("86f00102"), "the new-preset path 2 input default (eor r2, r6, #1)"
    pid = nam_pid_of(im, sym)
    assert pid == NAM_PID, f"NAM preset id {pid}, the spec says {NAM_PID}"
    ag_ = C.build(pva, ag.CAVE, sym, grey=True)
    cg = ag_.assemble()
    C.check(ag_, cg)
    rbase = pva + ((len(cg) + 3) & ~3)
    ar = build(rbase, pid, stereo)
    cr = ar.assemble()
    check(ar, cr)
    if stereo:
        assert ar.labels["mem2a"] == ar.labels["shadow"] + 4, "refresh's str [shadow + 4]"
        assert ar.labels["mem2id"] == ar.labels["mem2a"] + 4, "ST_ADD's str [mem2a + 4]"
    tail = cg + bytes((-len(cg)) & 3) + cr + bytes((-len(cr)) & 3)
    new_end = pva + len(tail)
    assert new_end <= sm.CAVE_END, f"part R ends at {new_end:#x}, past the cave's end {sm.CAVE_END:#x}"
    # splice: seg0 = its bytes up to PRE + PRE(G) + the route block; later segments move in the file only
    b = bytes(im.b)
    seg0 = b[p0:p0 + (pva - d0)] + tail
    delta = len(seg0) - l0
    out = bytearray(b[:p0]) + seg0 + b[p0 + l0:]
    struct.pack_into('<3I', out, h0, len(seg0), d0, n0 + delta)
    for h, p, l, d, n in im.segs[1:]:
        struct.pack_into('<3I', out, h + delta, l, d, n + delta)
    struct.pack_into('<I', out, 4, len(out))
    nim = sm.Image(bytes(out))
    wrap = ar.labels["wrap"]
    nim.wr(SITE, patch_bytes(wrap))
    out = l6ia.fix_internal_crcs(bytes(nim.b))
    info = dict(pre=pva, pre_len=len(cg), route=rbase, route_len=len(cr), end=new_end, wrap=wrap,
                thunk=ar.labels["thunk"], shadow=ar.labels["shadow"], patch=patch_bytes(wrap), pid=pid, sym=sym)
    if stereo:
        info.update(stereo=True, mem2a=ar.labels["mem2a"], mem2id=ar.labels["mem2id"], st_add=ar.labels["st_add"],
                    st_del=ar.labels["st_del"],
                    st_ins=ar.labels["st_ins"], st_rin=ar.labels["st_rin"])
    log = [f"FULLNAM4 part R{' (FULLNAM5 stereo routing)' if stereo else ''}: PRE with rule G {len(cg)} B at "
           f"{pva:#x} (was {len(c3)} B); route block {len(cr)} B at "
           f"{rbase:#x} (wrap {wrap:#x}, thunk {ar.labels['thunk']:#x}, shadow {ar.labels['shadow']:#x}); seg0 cave "
           f"ends {new_end:#x} ({sm.CAVE_END - new_end} B left); {SITE:#x} -> {patch_bytes(wrap).hex()} "
           f"(was {SITE_STOCK.hex()}); NAM symbol {sym:#x}, preset id {pid}"]
    return bytes(out), info, log


def verify_e0(new, base, info):
    """The routed Entry 0 against the Entry 0 it was made from: every segment identical except seg0's tail from PRE's
    address on (PRE with rule G + the route block, as built; FN6a: only the route block's place in the tables' hole,
    zeros before, seg0's length kept) and the 8 bytes at SITE; the header's lengths / CRC."""
    import stage_main as sm
    a, b = sm.Image(base), sm.Image(new)
    assert len(a.segs) == len(b.segs)
    for k, (x, y) in enumerate(zip(a.segs, b.segs)):
        assert x[3] == y[3], f"segment {k} moved in memory"
        xb, yb = bytes(a.b[x[1]:x[1] + x[2]]), bytes(b.b[y[1]:y[1] + y[2]])
        if k == 0 and info.get("fn6a"):                # FN6a: seg0 = the input's with the route block over zeros
            cut, n = info["route"] - x[3], info["end"] - info["route"]
            assert x[2] == y[2] and yb[:cut] == xb[:cut] and yb[cut + n:] == xb[cut + n:], \
                "seg0 changed outside the route block's place"
            r = build(info["route"], info["pid"], True, info["engine_pid"], info["own"],
                      release=info.get("release", False)).assemble()
            assert not any(xb[cut:cut + n]) and yb[cut:cut + n] == r + bytes(n - len(r)), "the route block not as built"
        elif k == 0:
            cut = info["pre"] - x[3]
            assert yb[:cut] == xb[:cut] and y[2] == info["end"] - x[3], "seg0 changed before PRE"
            g = C.build(info["pre"], ag.CAVE, info["sym"], grey=True).assemble()
            r = build(info["route"], info["pid"], info.get("stereo", False)).assemble()
            assert yb[cut:cut + len(g)] == g and yb[info["route"] - x[3]:][:len(r)] == r, "seg0 tail not as built"
        elif x[3] <= SITE < x[3] + x[2]:
            o = SITE - x[3]
            assert xb[o:o + 8] == SITE_STOCK and yb[o:o + 8] == info["patch"]
            assert xb[:o] == yb[:o] and xb[o + 8:] == yb[o + 8:], f"segment {k} differs outside {SITE:#x}"
        else:
            assert xb == yb, f"segment {k} differs"
    assert b.rd(ag.TRAMP, 8) == C.tramp_bytes(info["pre"]) == a.rd(ag.TRAMP, 8), "the jump to PRE changed"
    return (f"part R read back: seg0 {info['pre']:#x}..{info['end']:#x} as built, {SITE:#x} = "
            f"{info['patch'].hex()}, every other segment byte identical")


def apply_l6ia(src, dst, sym=None, stereo=False, fn6a=False):
    """An L6IA (stage_main's output s4) -> the same with part R in Entry 0 (Entry 1 stays stock). sym: the NAM symbol
    (default: fn1_arm_facts.nam_symbol(src)). -> (info, log lines).
    fn6a=True (FN6a, stage_main NAM_FN6A=1): the three symbols by name (fn1_arm_facts.fn6a_symbols(src)), apply_e0_fn6a;
    sym must be None (no default symbol on FN6a: inventory B1) and stereo is implied."""
    import stage_main as sm
    pa, l6ia = sm.pa, sm.l6ia
    import fn1_arm_facts as F
    if fn6a:
        assert sym is None, "FN6a takes its symbols by name"
        syms = F.fn6a_symbols(src)
    elif sym is None:
        sym = F.nam_symbol(src)
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    e1 = pa.get_entry_swapped(data, 1)
    new, info, log = apply_e0_fn6a(e0, syms) if fn6a else apply_e0(e0, sym, stereo)
    log.append(verify_e0(new, e0, info))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new and pa.get_entry_swapped(img, 1) == e1, "Entry 0 / 1 read back"
    for k in range(2, len(l6ia.parse(data))):
        a, b = pa.get_entry_swapped(img, k), pa.get_entry_swapped(data, k)
        assert a == b, f"Entry {k} changed: " + l6ia.diff_detail(
            a, b, pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k))
    open(dst, "wb").write(img)
    return info, log


def main():
    if len(sys.argv) == 3:
        info, log = apply_l6ia(sys.argv[1], sys.argv[2])
        print("\n".join(log))
        return
    _syms, pids, place, own = demo_place()
    base = place["route"]                              # FN's seg0 block (fn6a_place): right after PRE
    a = build(base, pids["full"], True, pids["engine"], own)
    code = a.assemble()
    check(a, code)
    print(f"FN6a route block at {base:#x}: {len(code)} bytes (code {a.labels['pool'] - base}); wrap {a.labels['wrap']:#x}, "
          f"Full {pids['full']}, engine {pids['engine']}, PRE's OWN {own:#x}")
    for addr, text in listing(a):
        print(f"{addr:#x}: {text}")
    print(f"patch at {SITE:#x}: {patch_bytes(a.labels['wrap']).hex()}")


if __name__ == "__main__":
    main()
