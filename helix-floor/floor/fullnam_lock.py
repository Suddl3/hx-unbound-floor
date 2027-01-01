#!/usr/bin/env python3
"""The engine lock. The NAM engine that the routing adds on
path 2 is kept out of the Floor's reach and drawn as an empty slot.
Built like fullnam_route.py (GuardAsm, a capstone self-check of every instruction), on top of the routed Entry 0.

What it adds to the routed Entry 0 (fullnam_route.apply_e0's output; seg0 stays byte for byte):
- one module after segment 1's bytes (local SRAM 0x1008bb6c.., the "seg1 tail", the routing's last module ends there):
  the gates G1N / G1Q (selection), G3 (blank filter), G2 (moves), G4 / G5 (path 2's input / output), PRE2 (rule E,
  in front of FN4's PRE), WRAP2 (in front of FN4's WRAP: H1 heal, H3 Model follow, H4, the MEM2A sweep, R0 grid
  refresh), the census helpers, two run-time words (UNLOCK, LAST);
- 8-byte jumps `ldr.w pc, [pc]; .word X | 1` at 0x281043ec, 0x28104464, 0x28148ccc, 0x28138cd0, 0x28139ac0,
  0x28139c4c;
- the word of FN4's fan-out jump (0x28090170: WRAP -> WRAP2) and of the budget check's jump (0x28135074: PRE -> PRE2).
seg1 grows; every later segment moves in the file (not in memory); the image CRC is recomputed.
FN6a (apply_e0(.., fn6a=symbols), LOCK_DOC_FN6A) writes the module in place instead: in the tables' hole, right after
FN's seg0 block (fullnam_route.fn6a_place), over the hole's zeros; no segment changes length.
LOCK_DOC (below) is the behaviour.

usage: fullnam_lock.py [in.l6ia out.l6ia]   (no arguments: prints FN6a's lock listing at its --full address, on FN's
                                             seg0 block there: fullnam_route.fn6a_place)"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arm_guards as ag  # noqa: E402
import fullnam_cost as C  # noqa: E402
import fullnam_guard as G  # noqa: E402
import fullnam_route as FR  # noqa: E402

# ---- stock facts (firmware 3.80.0, the routed Entry 0)
BASE = 0x1008BB6C                       # the routed segment 1 ends here (0x10088a30 + 0x313c): the module's address
SEG1 = (0x10088A30, 0x313C)             # the routed segment 1 (stock 0x3008 + the info module)
TAIL_END = 0x10092000                   # local SRAM bank 2's end (canary 0x1008bc40..0x10092000: 0 words changed)
SEL_NOTIFY, SEL_QUIET = 0x281043EC, 0x28104464      # the selection setters (99 / 4 call sites)
SEL_NOTIFY_STOCK = bytes.fromhex("2de9f04186b00646")  # push.w {r4-r8, lr}; sub sp, #0x18; mov r6, r0
SEL_QUIET_STOCK = bytes.fromhex("022928bf002101f0")   # cmp r1, #2; it hs; movhs r1, #0; (b.w 0x28105694, 1st half)
SEL_STORE = 0x28105694                  # the store (the quiet setter's b.w target)
SEL_WORD, SEL_BASE_LIT = 0x281F2030, 0x281056B8     # the selection word (0x281f1f58 + 0xd8); the store's literal
INFO = 0x28148CCC                       # block info (h, pos, info): the grid's source
INFO_STOCK = bytes.fromhex("f0b5064697b00846")       # push {r4-r7, lr}; mov r6, r0; sub sp, #0x5c; mov r0, r1
INFO_SITES = (0x280D1D9E, 0x280D20FE)   # its calls in the path rebuild 0x280d1d38 and the per-position update
MOVE = 0x28138CD0                       # move (h, from, to): Floor move mode 0x280d3428, editor 0x280f39f0
MOVE_STOCK = bytes.fromhex("2de9f043b3b00023")       # push.w {r4-r9, lr}; sub sp, #0xcc; movs r3, #0
MOVE_NOP = -0x23                        # 0x28141df4's "nothing moved" (0x28138d68: cmn.w r0, #0x23)
ENDS = 0x28139AC0                       # path ends (h, pos, value): editor 0x2A handler 0x280f2974 et al.
ENDS_STOCK = bytes.fromhex("2de9f04782b00e46")       # push.w {r4-r10, lr}; sub sp, #8; mov r6, r1
ENDS_EDITOR_CALL = 0x280F29BC           # the editor 0x2A handler's bl 0x28139ac0 (lr 0x280f29c1)
OUTS = 0x28139C4C                       # setPathOutput (h, pos 9 / 19 / 29 / 39, value): the same prologue as ENDS
OUTS_STOCK = ENDS_STOCK
POS_OUT2A = 29                          # path 2A's output (the engine's path end)
POS_IN2A = FR.POS_IN2A                  # path 2A's input (20)
IN_COUNT = 17                           # setPathInput takes 0..16 (17 and up: -3, nothing stored)
ENDS_REFUSE = -0x12D                    # the stock answer for "not a path end" (0x28139b00)
GRID, VIEW = 0x2818C104, 0x2818C21C     # the home grid model and the home view
GRID_FREEZE = 0x113                     # grid byte: path rebuilds skipped while set (0x280d1f08)
F_REBUILD, F_PATHVIEW, F_REDRAW = 0x280D1D38, 0x280D38A0, 0x2808A060   # rebuild(grid, path); view(view, path); (1, 0)
VIEW_FLAG = 0x2818F58C                  # [0x280928c4() + 0x19b0]: the view callback's guard (0x280d66c6)
VIEW_SEQ = 0x280D66EE                   # the view callback's path 2 refresh: bl 0x280d38a0 (0x280d66ee), bl 0x2808a060
BUSY, SPILL, CORE = FR.BUSY, FR.SPILL, FR.CORE
STATE_OFF = FR.STATE_OFF
PID0 = FR.REC0 + FR.REC_PID             # block 0's preset id (DSP 0: blocks 0..15, DSP 1: 16..31)
PID16 = FR.REC0 + 16 * FR.REC_SIZE + FR.REC_PID
NAM_PID = FR.NAM_PID
TRAMP_WORD = ag.TRAMP + 4               # the word of the budget check's jump (FN3 / FN4: PRE | 1)
FAN_WORD = FR.SITE + 4                  # the word of FN4's fan-out jump (WRAP | 1)
PRESET_RET = FR.PRESET_RET
AVAIL_RET, MOVE_RET, C1_RET = ag.AVAIL_RET, ag.MOVE_RET, ag.C1_RET
CODE_APPLIED, CODE_DSP_CLEARED, CODE_CLEARED, CODE_PARAM = 0x0402, 0x0301, 0x0E05, 0x1406
POS_ENGINE, POS_OUT1A, OUT_2A = FR.POS_ENGINE, FR.POS_OUT1A, FR.OUT_2A
FN = dict(FR.FN, rebuild=F_REBUILD, pathview=F_PATHVIEW, redraw=F_REDRAW)
FN_STOCK = {**FR.FN_STOCK, F_REBUILD: "2de9f04f", F_PATHVIEW: "2de9f04f"}
LAST_UNKNOWN = 0xFF
CODE_HEAL = 0x4E46                      # AFB's own notice (LOCK_DOC_AFB): no stock code; its low byte is no stock kind

LOCK_DOC = """\
FULLNAM5 engine lock (fullnam_lock.py). "Locked" = DSP 0 holds a NAM block AND DSP 1 holds a
NAM block (preset id 380 in the core's static block records), Preset Spillover off and the UNLOCK word 0. Every
check reads only static words (no lock, no call, no pointer followed), so each runs from the first call after
power-on. Every gate goes straight to the stock code when its fast test fails, before anything else is read.
  G1N  the notifying selection setter 0x281043ec(pos, row): pos 20..39 (path 2) while locked: the selection stays
       and 0 is returned (no 0x1303 posted); if the current selection is itself on path 2 (stale), path 1's NAM
       position is selected instead (row 0). pos < 20: stock, nothing read. Loads and power-on call it too.
  G1Q  the quiet setter 0x28104464: pos 20..39 while locked: 0, nothing stored.
  G3   block info 0x28148ccc(h, pos, info), only for its two grid callers (the path rebuild, return 0x280d1da3, and
       the per-position update, return 0x280d2103): stock runs; if it returned 0, pos is 20..39, the block is NAM
       (id A 380) and locked, the info becomes the stock cleared slot (id A 0x2f2, category / subcategory 0). The
       home view hides the engine, the amp key (3) skips it, the footswitch block picker drops it. Every other
       caller (inspector, assigns, ...) sees the engine as before.
  G2   move 0x28138cd0(h, from, to): from or to 20..39 while locked: -0x23 (stock's "nothing moved"), nothing lost.
  G4   setPathInput 0x28139ac0(h, pos, value), every caller but the route block (lr in it: stock, nothing read):
       pos 20..39 (path 2: 2A's input 20, 2B's 30) with a value other than None while locked: -0x12d (the stock
       "not a path end"). None passes. A write of 2A's input that passes with a value 0..16 runs the stock setter
       and comes back: when the setter took it (r0 >= 0) MEM2A is voided (the stock code or the user replaced the
       value our add remembered; the new-preset routine's None among them); a write the setter refuses (core busy
       -0x133, ..) keeps it. Callers:
       the editor's 0x2A handler, the Floor's joystick wheel, in / out browser and move mode (on the selection, so
       only with a stale path 2 cursor), the new-preset routine (after its core clear: not locked).
  G5   setPathOutput 0x28139c4c(h, pos, value): pos 29 (path 2A's output) while locked: -0x12d, any value, any
       caller (the route block only ever writes 9). 9 / 19 / 39: stock, nothing read. Row B's output 39 is left
       to the stock code (HX Edit's split / merge writes it; with 2B's input held off None it carries nothing).
  E    PRE2 in front of FN4's PRE (the word at 0x28135074): on DSP 1, an availability-pass candidate (the browser)
       or a canPlace C1 candidate (assign, live paste, favourite, editor insert) is refused (0) while locked.
       The add's commit C2 (preset load, move, paste commit) is never refused. Own adds pass by construction:
       FN4's insert and H1 add the engine only while DSP 1 holds no block, i.e. while not locked.
  WRAP2 in front of FN4's WRAP (the word at 0x28090170). From the preset-event path (lr 0x28090f23): a tail jump
       to WRAP, nothing else. Otherwise WRAP runs (the stock fan-out and FN4's reconcile, unchanged), then:
       0x0402 / 0x0301: LAST := unknown (one static store), nothing else.
       other codes whose low byte is not 5, and 0x1406 of a parameter index other than 0 (Model): nothing.
       fast path (FULLNAM4's behaviour outside locked presets): DSP 0 holds no NAM now (static record reads), FN4's
       SHADOW before WRAP held no NAM position (0xff), MEM2A holds no memory and LAST is not "locked": nothing (no
       ready check, no lock, no redraw). Before SHADOW's first refresh after power-on (0, not 0xff) the first
       notices take the slow path (one ready / lock / unlock, one redraw), then FULLNAM4's behaviour.
       core not ready (0x2813c454): nothing.
       Rules (not while unlocked or Spillover on), under dsp_model_lock(0), core state 2 and busy byte 0 read
       after the lock, one attempt each:
       H1  heal: 0x0E05 at a DSP 1 position with old id 380, DSP 0 holds NAM and DSP 1 holds no block: FN4's
           insert (setBlockModel(0, 21, NAM); path 1 Model 1 -> 4; the engine's Model by H3's map; the routing by
           the route block's ST_INS: SHADOW's adopted bits cleared, a new engine of ours, then ST_ADD;
           fullnam_route.ROUTE_DOC_STEREO). FN4's own clearBlock of the engine runs only once DSP 0 has no NAM, so
           its 0x0E05 never heals
           (unless NAM is back on path 1 by then: then the engine is wanted). A refused insert posts no 0x0E05.
       H3  Model follow: 0x1406 with parameter index 0 (Model) at path 1's NAM position (A) or at the engine (B),
           DSP 1 holding exactly one block, NAM: target T = map(path 1's Model): 6 -> 3, 4 -> 4, 5 -> 5, 7 -> 4,
           anything else -> 3. Only our engine follows: E (the engine's Model, after the notice) reads 3, 4 or 5
           and FN4's SHADOW marks no adopted engine (bits 8..15 = 0); then E != T: setParam(engine, T). A user's
           engine (0, 1, 2, 6, 7, ..., or adopted) is never rewritten (FN4's B1 / ADOPT). Our own setParam posts
           E = T: no second call.
       H4  standby engine: FN4's delete / replace trigger at a DSP 0 position (0x0E05 with old id 380, or 0x0A05 /
           0x2F05) at the position FN4's SHADOW held before WRAP ran, SHADOW not marking an adopted engine (bits
           8..15 = 0; tag 0xA55A, i.e. refreshed since power-on); then DSP 0 holds no NAM and DSP 1 exactly one block,
           NAM, on Model 3 (H3's standby; FN4 keeps a Model 3 engine as a user's): clearBlock on it, then the
           route block's ST_DEL (path 2A's input back, path 1A Path 2A -> Multi; ROUTE_DOC_STEREO). An adopted
           engine gets its old Model back from the route block's delete (FN5: whatever its Model reads) and stays;
           Models 0, 1, 2, 6, 7 (a user's engine, never set by H3) stay; a FULLNAM1-style preset (no NAM on path 1)
           never reaches the rule. Its clearBlock's 0x0E05 does not heal (DSP 0 has no NAM).
       M   MEM2A sweep, block notices only (after the rules; not gated by UNLOCK): MEM2A (the route block's memory
           of 2A's input before our add) belongs to our engine. MEM2A tagged and DSP 0 or DSP 1 holding no NAM:
           under dsp_model_lock(0), core state 2 and busy byte 0, the census read again: Spillover off -> the route
           block's ST_RIN (2A's input back if it still reads None and the memory is this preset's, MEM2A := 0);
           Spillover on -> MEM2A := 0 only (no routing call under Spillover; 2A's input stays None). Untagged:
           nothing read but MEM2A.
       R0  block notices only (after the rules, outside the lock): s := locked; if s != LAST: LAST := s; if the
           grid's freeze byte (+0x113) is 0: 0x280d1d38(grid, 1) (path 2's grid rebuilt, through G3); if
           [0x2818f58c] and the busy byte are 0: 0x280d38a0(view, 1) and 0x2808a060(1, 0) (what the stock view
           callback does for a path 2 block change). The selection is never moved here: a cursor left on path 2
           when the lock comes on stays until the next setter request, which G1N puts on path 1's NAM (the model
           list steps at the selection word, so moving it under an open list would retarget the list).
UNLOCK (dev escape hatch): a word in the module, 0 at boot. Non-zero = every lock behaviour above is off (G1..G5,
E, H1, H3, H4; R0 then shows the engine again on the next block notice). The MEM2A sweep and G4's voiding stay on
(route bookkeeping). Set with the screen mirror's poke (auto/floor_poke.py write <UNLOCK address> 01; the address is
in <out>.fn6c.json under LOCK.unlock); a power cycle locks again.
"""


# ---------------------------------------------------------------------------------------------------- the assembler
REGS = {**{f"r{k}": k for k in range(13)}, "sb": 9, "sl": 10, "fp": 11, "ip": 12, "sp": 13, "lr": 14, "pc": 15}
NAMES = {9: "sb", 10: "sl", 11: "fp", 12: "ip", 13: "sp", 14: "lr", 15: "pc"}


def _r(s):
    return REGS[s.strip()]


def _n(s):
    return int(s.strip().lstrip("#"), 0)


def _low(*rs):
    assert all(0 <= r < 8 for r in rs), rs
    return True


def _rlist(s):
    out = 0
    for part in s.split(","):
        out |= 1 << _r(part)
    return out


def enc(text):
    """The halfwords of one Thumb instruction written as capstone prints it (only the forms this module uses)."""
    t = text.strip()
    m = re.fullmatch(r"(movs|cmp|adds|subs) (r\d), (#\w+)", t)
    if m:
        op, rd, imm = m[1], _r(m[2]), _n(m[3])
        assert _low(rd) and 0 <= imm < 256, t
        return [{"movs": 0x2000, "cmp": 0x2800, "adds": 0x3000, "subs": 0x3800}[op] | rd << 8 | imm]
    m = re.fullmatch(r"(adds|subs) (r\d), (r\d), (#\w+)", t)
    if m:
        rd, rn, imm = _r(m[2]), _r(m[3]), _n(m[4])
        assert _low(rd, rn) and 0 <= imm < 8, t
        return [(0x1C00 if m[1] == "adds" else 0x1E00) | imm << 6 | rn << 3 | rd]
    m = re.fullmatch(r"(adds|subs) (r\d), (r\d), (r\d)", t)
    if m:
        rd, rn, rm = _r(m[2]), _r(m[3]), _r(m[4])
        assert _low(rd, rn, rm), t
        return [(0x1800 if m[1] == "adds" else 0x1A00) | rm << 6 | rn << 3 | rd]
    m = re.fullmatch(r"(lsls|lsrs) (r\d), (r\d), (#\w+)", t)
    if m:
        rd, rm, imm = _r(m[2]), _r(m[3]), _n(m[4])
        assert _low(rd, rm) and 0 < imm < 32, t
        return [(0x0000 if m[1] == "lsls" else 0x0800) | imm << 6 | rm << 3 | rd]
    m = re.fullmatch(r"(orrs|ands|mvns) (r\d), (r\d)", t)
    if m:
        rd, rm = _r(m[2]), _r(m[3])
        assert _low(rd, rm), t
        return [{"orrs": 0x4300, "ands": 0x4000, "mvns": 0x43C0}[m[1]] | rm << 3 | rd]
    m = re.fullmatch(r"uxtb (r\d), (r\d)", t)
    if m:
        rd, rm = _r(m[1]), _r(m[2])
        assert _low(rd, rm), t
        return [0xB2C0 | rm << 3 | rd]
    m = re.fullmatch(r"mov (\w+), (\w+)", t)
    if m:
        rd, rm = _r(m[1]), _r(m[2])
        assert rd != 15 and rm != 15 and rd != 13, t
        return [0x4600 | (rd >> 3) << 7 | rm << 3 | (rd & 7)]
    m = re.fullmatch(r"cmp (\w+), (\w+)", t)
    if m:
        rn, rm = _r(m[1]), _r(m[2])
        if rn < 8 and rm < 8:
            return [0x4280 | rm << 3 | rn]
        return [0x4500 | (rn >> 3) << 7 | rm << 3 | (rn & 7)]
    m = re.fullmatch(r"(ldr|str|ldrb|strb|ldrh|strh) (r\d), \[(\w+)(?:, (#\w+))?\]", t)
    if m:
        op, rt, rn, off = m[1], _r(m[2]), _r(m[3]), _n(m[4]) if m[4] else 0
        assert m[4] is None or off != 0, t
        if rn == 13:
            assert op in ("ldr", "str") and _low(rt) and off % 4 == 0 and off < 1024, t
            return [(0x9800 if op == "ldr" else 0x9000) | rt << 8 | off // 4]
        assert _low(rt, rn), t
        scale = {"ldr": 4, "str": 4, "ldrb": 1, "strb": 1, "ldrh": 2, "strh": 2}[op]
        assert off % scale == 0 and off // scale < 32, t
        base = {"ldr": 0x6800, "str": 0x6000, "ldrb": 0x7800, "strb": 0x7000, "ldrh": 0x8800, "strh": 0x8000}[op]
        return [base | (off // scale) << 6 | rn << 3 | rt]
    m = re.fullmatch(r"(ldrb|strb)\.w (r\d+), \[(\w+), (#\w+)\]", t)
    if m:
        rt, rn, off = _r(m[2]), _r(m[3]), _n(m[4])
        assert 0 <= off < 4096 and rt < 13 and rn < 13, t
        return [(0xF890 if m[1] == "ldrb" else 0xF880) | rn, rt << 12 | off]
    m = re.fullmatch(r"add (r\d), sp, (#\w+)", t)
    if m:
        rd, off = _r(m[1]), _n(m[2])
        assert _low(rd) and off % 4 == 0 and off < 1024, t
        return [0xA800 | rd << 8 | off // 4]
    m = re.fullmatch(r"(add|sub) sp, (#\w+)", t)
    if m:
        off = _n(m[2])
        assert off % 4 == 0 and off < 512, t
        return [(0xB000 if m[1] == "add" else 0xB080) | off // 4]
    m = re.fullmatch(r"(push|pop) \{(.*)\}", t)
    if m:
        lst = _rlist(m[2])
        extra = 1 << (14 if m[1] == "push" else 15)
        assert lst & ~(0xFF | extra) == 0, t
        return [(0xB400 if m[1] == "push" else 0xBC00) | (0x100 if lst & extra else 0) | (lst & 0xFF)]
    m = re.fullmatch(r"(push|pop)\.w \{(.*)\}", t)
    if m:
        return [0xE92D if m[1] == "push" else 0xE8BD, _rlist(m[2])]
    m = re.fullmatch(r"(blx|bx) (\w+)", t)
    if m:
        return [(0x4780 if m[1] == "blx" else 0x4700) | _r(m[2]) << 3]
    m = re.fullmatch(r"(ldm|stm) (r\d)!, \{(.*)\}", t)
    if m:
        rn, lst = _r(m[2]), _rlist(m[3])
        assert _low(rn) and lst < 0x100 and not lst >> rn & 1, t
        return [(0xC800 if m[1] == "ldm" else 0xC000) | rn << 8 | lst]
    if t == "nop":
        return [0xBF00]
    raise AssertionError(f"no encoding for {t!r}")


def _bl(src, dst, link=True):
    """Thumb-2 BL (link) or B.W (T4) at src to dst."""
    off = dst - (src + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24), (hex(src), hex(dst))
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = (1 - i1) ^ s, (1 - i2) ^ s
    return struct.pack("<HH", 0xF000 | s << 10 | (off >> 12) & 0x3FF,
                       (0xD000 if link else 0x9000) | j1 << 13 | j2 << 11 | (off >> 1) & 0x7FF)


class LockAsm(FR.RouteAsm):
    """RouteAsm plus: `t(text)` (an instruction from its capstone text, encode()), `bla` / `bwa` (bl / b.w to an
    absolute address), `cbz` / `cbnz` (to a label)."""

    def t(self, text):
        self.items.append(("raw", tuple(enc(text)), text.strip()))

    def bla(self, target):
        self.items.append(("bla", target))

    def bwa(self, target):
        self.items.append(("bwa", target))

    def cbz(self, reg, label, nz=False):
        self.items.append(("cbz", reg, label, nz))

    def size(self, it, pc):
        if it[0] in ("bla", "bwa"):
            return 4
        if it[0] == "cbz":
            return 2
        return super().size(it, pc)

    def assemble(self):
        orig = self.items
        self.items = [("raw", (0, 0), "") if it[0] in ("bla", "bwa") else ("raw", (0,), "") if it[0] == "cbz" else it
                      for it in orig]
        try:
            out = bytearray(super().assemble())
        finally:
            self.items = orig
        pc = self.base
        for it in orig:
            o = pc - self.base
            if it[0] in ("bla", "bwa"):
                out[o:o + 4] = _bl(pc, it[1], it[0] == "bla")
            elif it[0] == "cbz":
                off = self.labels[it[2]] - (pc + 4)
                assert 0 <= off <= 126 and off % 2 == 0, it
                out[o:o + 2] = struct.pack("<H", 0xB100 | it[3] << 11 | (off >> 6) << 9 | ((off >> 1) & 0x1F) << 3
                                           | REGS[it[1]])
            pc += self.size(it, pc)
        return bytes(out)


def listing(a):
    """[(address, capstone's text)] of every instruction (fullnam_route.listing plus bla / bwa / cbz)."""
    out, pc = [], a.base
    for it in a.items:
        if it[0] in ("bla", "bwa"):
            out.append((pc, f"{'bl' if it[0] == 'bla' else 'b.w'} {G.hx(it[1])}"))
        elif it[0] == "cbz":
            out.append((pc, f"{'cbnz' if it[3] else 'cbz'} {it[1]}, {G.hx(a.labels[it[2]])}"))
        else:
            sub = FR.RouteAsm(pc)
            sub.items, sub.labels = [it], a.labels
            out += FR.listing(sub)
        pc += a.size(it, pc)
    return out


def check(a, code):
    """The code up to the pool disassembles (capstone) to listing(a), nothing left over; the pool's words. Without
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
        assert got == want, next(((hex(g[0]), g[1], w[1]) for g, w in zip(got, want) if g != w), (len(got), len(want)))
    used = sum(a.size(it, 0) for it in a.items if it[0] not in ("label", "word", "align"))
    assert used <= end and end - used <= 2, (used, end)
    for _, name, value in (it for it in a.items if it[0] == "word"):
        assert struct.unpack_from("<I", code, a.labels[name] - a.base)[0] == value, name


# ---------------------------------------------------------------------------------------------------- the module
def build(base, wrap, pre, shadow, st_add, st_del, st_ins, st_rin, nam_pid=NAM_PID, engine_pid=None, own=None,
          hold=False, release=False):
    """The lock module at `base` (word aligned). wrap: FN4's WRAP; pre: FN4's PRE (both in seg0, bl / b.w reach);
    shadow: FN4's SHADOW word (read only, by WRAP2 before it calls WRAP); st_add / st_del: the stereo route block's
    routing subroutines (fullnam_route.build(stereo=True)), called by H1 / H4.
    FN6a (LOCK_DOC_FN6A): nam_pid = NAM A2 Full's id (383: SCAN0, H4's 0x0E05), engine_pid = the engine's (517: CENS1,
    G3's blank, H1's 0x0E05 and its insert descriptor), own = PRE's OWN word (set around H1's setBlockModel).
    engine_pid None: FULLNAM5's module byte for byte.
    hold (NAM_AFB, LOCK_DOC_AFB): the HOLD word (last in the pool), H3's HOLD test and WRAP2's and the rules' branch
    for the watch's notice (CODE_HEAL). False: the module without them, byte for byte.
    release (LOCK_DOC_RELEASE; needs hold): MAP's first instruction and H1's default-Model branch as unconditional
    branches (two halfwords; same length and labels). False: the FN6c module, byte for byte.
    -> LockAsm (labels: g1n, g1q, g3, g2, g4, pre2, wrap2, locked, scan0, cens1, unlock, last, pool, ...; hold)."""
    fn6a = engine_pid is not None
    assert not release or (hold and fn6a), "the release form is FN6a's with HOLD (NAM_AFB)"
    eng = engine_pid if fn6a else nam_pid                 # the id path 2's engine carries
    assert base % 4 == 0 and wrap % 2 == 0 and pre % 2 == 0 and shadow % 4 == 0 and 0 < nam_pid < 1 << 16
    assert not fn6a or (0 < engine_pid < 1 << 16 and engine_pid != nam_pid and own and own % 4 == 0)
    assert st_add % 2 == 0 and st_del % 2 == 0 and st_ins % 2 == 0 and st_rin % 2 == 0
    ours = min(st_add, st_del, st_ins, st_rin)            # the route block's routing subroutines .. its SHADOW word
    assert ours < shadow and shadow - ours < 0x400
    a = LockAsm(base)
    t = a.t
    nlab = [0]

    def lab(tag):
        nlab[0] += 1
        return f"{tag}{nlab[0]}"

    def call(name):
        a.litw(12, f"f_{name}")
        t("blx ip")

    inv = dict(eq="ne", ne="eq", hs="lo", lo="hs", mi="pl", pl="mi", hi="ls", ls="hi")

    def far(cond, target):
        n = lab("far")
        a.b(inv[cond], n)
        a.b("al", target)
        a.label(n)

    def path2(reg, scratch, out_label):
        """b out_label unless 20 <= reg < 40 (scratch clobbered, flags set)."""
        if scratch != reg:
            t(f"mov {scratch}, {reg}")
        t(f"subs {scratch}, #0x14")
        t(f"cmp {scratch}, #0x14")
        a.b("hs", out_label)

    def stock_thunk(stock_bytes, texts, cont):
        hws = struct.unpack("<4H", stock_bytes)
        k = 0
        for text in texts:
            n = len(enc(text))
            assert tuple(enc(text)) == hws[k:k + n], (text, hws)
            a.i(text, *hws[k:k + n])
            k += n
        assert k == 4, texts
        a.ldrpc(cont)

    def gate_locked(skip):
        """r0-r2 and lr kept; ip = path 1's NAM position when locked, else 0 -> b skip (r3 = ip)."""
        t("push {r0, r1, r2, lr}")
        a.bt("locked")
        t("mov ip, r0")
        t("pop {r0, r1, r2, r3}")
        t("mov lr, r3")
        t("mov r3, ip")
        a.cbz("r3", skip)

    # ---- G1N: the notifying selection setter 0x281043ec(pos, row)
    a.label("g1n")
    path2("r0", "r3", "n_stock")                       # pos < 20 (or >= 40): stock, nothing read
    gate_locked("n_stock")
    a.litw(2, "k_sel")
    t("ldr r2, [r2]")                                  # the current selection
    path2("r2", "r2", "n_refuse")                      # on path 1: refused, the cursor stays
    t("mov r0, r3")                                    # stale (on path 2): path 1's NAM position, row 0
    t("movs r1, #0")
    a.label("n_stock")
    stock_thunk(SEL_NOTIFY_STOCK, ["push.w {r4, r5, r6, r7, r8, lr}", "sub sp, #0x18", "mov r6, r0"], "k_n_cont")
    a.label("n_refuse")
    t("movs r0, #0")
    t("bx lr")
    # ---- G1Q: the quiet setter 0x28104464(pos, row)
    a.label("g1q")
    path2("r0", "r3", "q_stock")
    gate_locked("q_stock")
    t("movs r0, #0")
    t("bx lr")
    a.label("q_stock")
    hws = struct.unpack("<3H", SEL_QUIET_STOCK[:6])
    a.i("cmp r1, #2", hws[0])
    a.i("it hs", hws[1])
    a.i("movhs r1, #0", hws[2])
    a.ldrpc("k_store")                                 # (stock's b.w 0x28105694)
    # ---- G3: block info 0x28148ccc(h, pos, info) for the two grid callers only
    a.label("g3")
    a.litw(3, "k_info_ra")
    t("cmp lr, r3")
    a.b("eq", "g3_ours")
    a.litw(3, "k_info_rb")
    t("cmp lr, r3")
    a.b("eq", "g3_ours")
    a.label("g3_stock")
    stock_thunk(INFO_STOCK, ["push {r4, r5, r6, r7, lr}", "mov r6, r0", "sub sp, #0x5c", "mov r0, r1"], "k_info_cont")
    a.label("g3_ours")
    t("push {r1, r2, r4, lr}")
    a.bt("g3_stock")                                   # stock, back here
    t("pop {r1, r2}")
    a.cbz("r0", "g3_r0", nz=True)                      # not 0: as stock
    t("subs r1, #0x14")
    t("cmp r1, #0x14")
    a.b("hs", "g3_r0")                                 # not path 2
    t("ldrb r3, [r2, #1]")                             # id A (unaligned, bytes +1..+4) = the NAM preset id
    t(f"cmp r3, {G.hx(eng & 0xFF)}")                   # (FN6a: the engine's id; a Lite or a Full is never blanked)
    a.b("ne", "g3_r0")
    t("ldrb r3, [r2, #2]")
    t(f"cmp r3, {G.hx(eng >> 8)}")
    a.b("ne", "g3_r0")
    t("ldrb r3, [r2, #3]")
    t("ldrb r4, [r2, #4]")
    t("orrs r3, r4")
    a.b("ne", "g3_r0")
    a.bt("locked")                                     # (r1, r2 kept)
    a.cbz("r0", "g3_0")
    t("movs r3, #0xf2")                                # id A := 0x2f2 (the stock empty slot), category 0, sub 0
    t("strb r3, [r2, #1]")
    t("movs r3, #2")
    t("strb r3, [r2, #2]")
    t("movs r3, #0")
    t("strb r3, [r2, #3]")
    t("strb r3, [r2, #4]")
    t("strb r3, [r2, #0xc]")
    t("strb r3, [r2, #0xd]")
    a.label("g3_0")
    t("movs r0, #0")
    a.label("g3_r0")
    t("pop {r4, pc}")
    # ---- G2: move 0x28138cd0(h, from, to)
    a.label("g2")
    t("mov r3, r1")
    t("subs r3, #0x14")
    t("cmp r3, #0x14")
    a.b("lo", "g2_chk")                                # from on path 2
    path2("r2", "r3", "g2_stock")                      # to on path 2, else stock
    a.label("g2_chk")
    gate_locked("g2_stock")
    t(f"movs r0, {G.hx(~MOVE_NOP)}")
    t("mvns r0, r0")                                   # -0x23: nothing moved
    t("bx lr")
    a.label("g2_stock")
    stock_thunk(MOVE_STOCK, ["push.w {r4, r5, r6, r7, r8, sb, lr}", "sub sp, #0xcc", "movs r3, #0"], "k_move_cont")
    # ---- G4: setPathInput 0x28139ac0(h, pos, value), every caller but the route block
    a.label("g4")
    path2("r1", "r3", "g4_stock")                      # pos < 20 (or >= 40): stock, nothing read
    a.litw(12, "k_ours")
    t("cmp lr, ip")
    a.b("lo", "g4_chk")
    a.litw(12, "k_ours_end")
    t("cmp lr, ip")
    a.b("lo", "g4_stock")                              # the route block's ST_ADD / ST_RIN: stock
    a.label("g4_chk")
    a.cbz("r2", "g4_ok")                               # None: passes
    gate_locked("g4_ok")
    a.litw(0, "k_ends_no")                             # a live source on path 2 beside the engine: refused
    t("bx lr")
    a.label("g4_ok")
    t(f"cmp r1, {G.hx(POS_IN2A)}")
    a.b("ne", "g4_stock")
    t(f"cmp r2, {G.hx(IN_COUNT)}")
    a.b("hs", "g4_stock")                              # (stock refuses it: -3, nothing stored)
    t("push {r4, lr}")
    a.bt("g4_stock")                                   # the stock setter, back here (r0 its answer)
    t("cmp r0, #0")
    a.b("mi", "g4_kept")                               # refused (core busy -0x133, ..): nothing stored, memory kept
    a.litw(3, "k_mem2a")
    t("movs r2, #0")
    t("str r2, [r3]")                                  # MEM2A := 0: 2A's input written by someone else
    a.label("g4_kept")
    t("pop {r4, pc}")
    a.label("g4_stock")
    stock_thunk(ENDS_STOCK, ["push.w {r4, r5, r6, r7, r8, sb, sl, lr}", "sub sp, #8", "mov r6, r1"], "k_ends_cont")
    # ---- G5: setPathOutput 0x28139c4c(h, pos, value): path 2A's output
    a.label("g5")
    t(f"cmp r1, {G.hx(POS_OUT2A)}")
    a.b("ne", "g5_stock")                              # 9 / 19 / 39: stock, nothing read
    gate_locked("g5_stock")
    a.litw(0, "k_ends_no")
    t("bx lr")
    a.label("g5_stock")
    stock_thunk(OUTS_STOCK, ["push.w {r4, r5, r6, r7, r8, sb, sl, lr}", "sub sp, #8", "mov r6, r1"], "k_outs_cont")
    # ---- PRE2 (rule E): the budget check's jump -> here -> FN4's PRE; r0 = the DSP index, lr = the caller
    a.label("pre2")
    t("cmp r0, #1")
    a.b("ne", "e_pre")                                 # DSP 0: PRE, nothing read
    t("push {r0, r1, r2, r3, r4, lr}")
    t("mov r4, lr")
    a.litw(3, "k_avail_ret")
    t("cmp r4, r3")
    a.b("eq", "e_cand")                                # the browser's availability pass
    a.litw(3, "k_move_ret")
    t("cmp r4, r3")
    a.b("ne", "e_pass")
    t("ldr r3, [sp, #0x34]")                           # the move check's caller (its frame +28, ours 24)
    a.litw(2, "k_c1_ret")
    t("cmp r3, r2")
    a.b("ne", "e_pass")                                # C2 (load, move, commit): never refused
    a.label("e_cand")
    a.bt("locked")
    t("cmp r0, #0")
    a.b("ne", "e_no")
    a.label("e_pass")
    t("pop.w {r0, r1, r2, r3, r4, lr}")
    a.label("e_pre")
    a.ldrpc("k_pre")
    a.label("e_no")
    t("pop.w {r0, r1, r2, r3, r4, lr}")
    t("movs r0, #0")
    t("bx lr")
    # ---- LOCKED -> r0 = path 1's NAM position (1..18) when locked, else 0; r1, r2, ip kept; r3 clobbered
    a.label("locked")
    t("push {r1, r2, r4, lr}")
    t("movs r0, #0")
    a.litw(3, "unlock")
    a.cbz("r3", "l_ret", nz=True)                      # unlocked: 0
    a.litw(3, "k_spill")
    t("ldrb r3, [r3]")
    a.cbz("r3", "l_ret", nz=True)                      # Spillover on: 0
    a.bt("cens1")
    t("lsls r3, r0, #0x1b")                            # NAM blocks on DSP 1 (r0's bits 0..4)
    a.b("eq", "l_zero")
    a.bt("scan0")
    a.b("al", "l_ret")
    a.label("l_zero")
    t("movs r0, #0")
    a.label("l_ret")
    t("pop {r1, r2, r4, pc}")
    # ---- SCAN0 -> r0 = DSP 0's first NAM block's position (b < 8 ? b + 1 : b + 3), else 0; r1-r3 clobbered
    a.label("scan0")
    a.litw(1, "k_pid0")
    a.litw(2, "k_pid")
    t("movs r0, #0")
    a.label("s_loop")
    t("ldr r3, [r1]")
    t("cmp r3, r2")
    a.b("eq", "s_hit")
    t(f"adds r1, {G.hx(FR.REC_SIZE)}")
    t("adds r0, #1")
    t("cmp r0, #0x10")
    a.b("ne", "s_loop")
    t("movs r0, #0")
    t("bx lr")
    a.label("s_hit")
    t("cmp r0, #8")
    a.b("lo", "s_lo")
    t("adds r0, #2")
    a.label("s_lo")
    t("adds r0, #1")
    t("bx lr")
    # ---- CENS1 -> r0 = NAM blocks + 0x20 x other blocks on DSP 1 (16..31), r1 = the last NAM block's position;
    # r2, r3 clobbered
    a.label("cens1")                                   # (FN6a: engine blocks; a Lite or a Full on DSP 1 is other)
    t("push {r4, r5, lr}")
    a.litw(2, "k_pid16")
    a.litw(5, "k_eng" if fn6a else "k_pid")
    t("movs r0, #0")
    t("movs r1, #0")
    t("movs r4, #0")
    a.label("c_loop")
    t("ldr r3, [r2]")
    t("adds r3, #1")
    a.b("eq", "c_next")                                # -1: empty
    t("subs r3, #1")
    t("cmp r3, r5")
    a.b("ne", "c_other")
    t("adds r0, #1")
    t("mov r1, r4")
    a.b("al", "c_next")
    a.label("c_other")
    t("adds r0, #0x20")
    a.label("c_next")
    t(f"adds r2, {G.hx(FR.REC_SIZE)}")
    t("adds r4, #1")
    t("cmp r4, #0x10")
    a.b("ne", "c_loop")
    t("cmp r1, #8")
    a.b("lo", "c_lo")
    t("adds r1, #2")
    a.label("c_lo")
    t("adds r1, #0x15")                                # 20 + (k < 8 ? k + 1 : k + 3)
    t("pop {r4, r5, pc}")
    # ---- MAP: r0 = path 1's Model -> r0 = the engine's (6 -> 3, 4 -> 4, 5 -> 5, 7 -> 4, else 3); release
    # (LOCK_DOC_RELEASE): every Model -> 4, by its first instruction `b m_4` (same length, the rest unreached)
    a.label("map")
    if release:
        a.b("al", "m_4")
    else:
        t("cmp r0, #4")
    a.b("eq", "m_4")
    t("cmp r0, #5")
    a.b("eq", "m_ret")
    t("cmp r0, #7")
    a.b("eq", "m_4")
    t("movs r0, #3")
    t("bx lr")
    a.label("m_4")
    t("movs r0, #4")
    a.label("m_ret")
    t("bx lr")
    # ---- GETM: r1 = a position -> r0 = its Model ({int, 0..255}), else -1. Frame 8 + 0x20: query, value at +0x10
    a.label("getm")
    t("push {r4, lr}")
    t("sub sp, #0x20")
    a.bt("query")
    t("movs r0, #0")
    t("mov r2, sp")
    t("add r3, sp, #0x10")
    call("get_param")                                  # getParam(0, pos, {-2, 0, 0}, out)
    t("cmp r0, #0")
    a.b("ne", "gm_bad")
    t("add r3, sp, #0x10")
    t("ldrb r0, [r3]")
    t("cmp r0, #2")
    a.b("ne", "gm_bad")                                # not an int
    t("ldrb r0, [r3, #2]")
    t("ldrb r1, [r3, #3]")
    t("orrs r0, r1")
    t("ldrb r1, [r3, #4]")
    t("orrs r0, r1")
    a.b("ne", "gm_bad")                                # > 255
    t("ldrb r0, [r3, #1]")
    a.b("al", "gm_ret")
    a.label("gm_bad")
    t("movs r0, #0")
    t("mvns r0, r0")
    a.label("gm_ret")
    t("add sp, #0x20")
    t("pop {r4, pc}")
    # ---- SETM: r1 = a position, r2 = a Model (0..255): setParam(0, pos, {-2, 0, 0}, {int, Model})
    a.label("setm")
    t("push {r4, lr}")
    t("sub sp, #0x20")
    a.bt("query")
    t("str r0, [sp, #0x14]")                           # (r0 = 0: the value's bytes 4..7)
    t("lsls r2, r2, #8")
    t("adds r2, #2")
    t("str r2, [sp, #0x10]")                           # {2 (int), Model, 0, 0}
    t("movs r0, #0")
    t("mov r2, sp")
    t("add r3, sp, #0x10")
    call("set_param")
    t("add sp, #0x20")
    t("pop {r4, pc}")
    # ---- QUERY (a leaf for GETM / SETM, their sp): [sp] := {-2, 0, 0} (12 bytes); r0 = 0 after; r1-r3 kept
    a.label("query")
    t("movs r0, #1")
    t("mvns r0, r0")
    t("str r0, [sp]")
    t("movs r0, #0")
    t("str r0, [sp, #4]")
    t("str r0, [sp, #8]")
    t("bx lr")
    # ---- WRAP2: the fan-out's jump -> here (r0 = the notice record, lr = the bus's return)
    a.label("wrap2")
    a.litw(12, "k_pret")
    t("cmp lr, ip")
    a.b("ne", "w_go")
    a.bwa(wrap)                                        # the preset-event path: FN4's WRAP, lr untouched
    a.label("w_go")
    t("push {r4, r5, r6, r7, lr}")
    t("sub sp, #0xc")
    t("ldrh r5, [r0, #4]")                             # r5 = the code (read before stock runs)
    t("ldr r6, [r0, #8]")                              # r6 = the position
    t("ldr r7, [r0, #0x10]")                           # r7 = old preset id (0x0E05) / parameter index (0x1406)
    if hold:                                           # NAM_AFB: AFB's notice, a Full without its engine
        a.litw(3, "k_heal")
        t("cmp r5, r3")
        a.b("ne", "w_stock")
        t("movs r0, #0")
        t("str r0, [sp]")                              # the bus gets 0; the stock fan-out and WRAP never see it
        a.litw(3, "last")
        a.cbz("r3", "w_heal")
        a.b("al", "w_ret")                             # no block edit since the last load, or locked: nothing
        a.label("w_heal")
        call("ready")
        a.cbz("r0", "w_ret")
        a.bt("rules")
        a.label("w_ret")
        t("ldr r0, [sp]")
        t("add sp, #0xc")
        t("pop {r4, r5, r6, r7, pc}")
        a.label("w_stock")
    a.litw(4, "k_shadow")
    t("ldr r4, [r4]")                                  # r4 = FN4's SHADOW before WRAP refreshes it (H4)
    a.bla(wrap)                                        # FN4's WRAP: the stock fan-out, then FN4's reconcile
    t("str r0, [sp]")
    a.litw(3, "k_0402")
    t("cmp r5, r3")
    a.b("eq", "w_inval")
    a.litw(3, "k_0301")
    t("cmp r5, r3")
    a.b("eq", "w_inval")
    a.litw(3, "k_1406")
    t("cmp r5, r3")
    a.b("ne", "w_blk")
    a.cbz("r7", "w_fast")
    a.b("al", "w_done")                                # 0x1406 of another parameter than the Model: nothing
    a.label("w_blk")
    t("uxtb r3, r5")
    t("cmp r3, #5")
    a.b("ne", "w_done")                                # not a block notice, not a parameter: nothing
    # fast path: no NAM on DSP 0 now, none before this notice (SHADOW's position 0xff) and R0 has not
    # drawn "locked": no rule can apply and nothing to redraw -> FULLNAM4's behaviour, static reads only
    a.label("w_fast")
    a.bt("scan0")
    a.cbz("r0", "w_nn")                                # no NAM on DSP 0: maybe the fast path
    a.b("al", "w_rdy")
    a.label("w_nn")
    t("uxtb r3, r4")
    t("cmp r3, #0xff")
    a.b("ne", "w_rdy")
    a.litw(2, "k_mem2a")
    t("ldr r1, [r2]")
    t("lsrs r1, r1, #0x10")
    a.litw(2, "k_tag")
    t("cmp r1, r2")
    a.b("eq", "w_rdy")                                 # a memory to sweep
    a.litw(2, "k_last")
    t("ldr r1, [r2]")
    t("cmp r1, #1")
    a.b("ne", "w_done")
    a.label("w_rdy")
    t("movs r0, #0")
    call("ready")
    t("cmp r0, #0")
    a.b("eq", "w_done")                                # core not ready: nothing
    a.bt("rules")
    t("uxtb r3, r5")
    t("cmp r3, #5")
    a.b("ne", "w_done")                                # M / R0: block notices only
    a.bt("sweep")
    a.bt("locked")
    a.cbz("r0", "w_s")
    t("movs r0, #1")
    a.label("w_s")
    a.litw(2, "k_last")
    t("ldr r1, [r2]")
    t("cmp r0, r1")
    a.b("eq", "w_done")                                # no lock change
    t("str r0, [r2]")                                  # LAST := locked
    a.litw(0, "k_grid")
    t(f"ldrb.w r3, [r0, {G.hx(GRID_FREEZE)}]")
    a.cbz("r3", "w_view", nz=True)                     # grid frozen: no rebuild (as stock)
    t("movs r1, #1")
    call("rebuild")                                    # path 2's grid, through G3
    a.label("w_view")
    a.litw(3, "k_vflag")
    t("ldrb r3, [r3]")
    a.cbz("r3", "w_done", nz=True)
    a.litw(3, "k_busy")
    t("ldrb r3, [r3]")
    a.cbz("r3", "w_done", nz=True)
    a.litw(0, "k_view")
    t("movs r1, #1")
    call("pathview")                                   # the view callback's path 2 refresh
    t("movs r0, #1")
    t("movs r1, #0")
    call("redraw")
    a.b("al", "w_done")
    a.label("w_inval")
    a.litw(2, "k_last")
    t(f"movs r3, {G.hx(LAST_UNKNOWN)}")
    t("str r3, [r2]")                                  # LAST := unknown (a preset load / DSP clear)
    a.label("w_done")
    t("ldr r0, [sp]")
    t("add sp, #0xc")
    t("pop {r4, r5, r6, r7, pc}")
    # ---- RULES (WRAP2's r5 code, r6 position, r7 word, r4 = SHADOW before WRAP, at [sp] after the push):
    # H1 / H3 / H4 under the core lock
    a.label("rules")
    t("push {r4, lr}")
    a.litw(3, "unlock")
    t("cmp r3, #0")
    a.b("ne", "r_ret")
    a.litw(3, "k_spill")
    t("ldrb r3, [r3]")
    t("cmp r3, #0")
    a.b("ne", "r_ret")
    if hold:
        a.litw(3, "k_heal")
        t("cmp r5, r3")
        a.b("eq", "r_heal")                            # AFB's notice: H1
    a.litw(3, "k_1406")
    t("cmp r5, r3")
    a.b("eq", "r_param")
    t("mov r3, r6")
    t("subs r3, #0x14")
    t("cmp r3, #0x14")
    a.b("lo", "r_path2")                               # a DSP 1 position: H1
    t("cmp r6, #0x14")
    a.b("hs", "r_ret")                                 # (>= 40: nothing)
    # H4 candidate: path 1's NAM gone at the position FN4's SHADOW held (FN4's delete / replace trigger)
    a.litw(3, "k_0e05")
    t("cmp r5, r3")
    a.b("ne", "r_h4_ac")
    a.litw(3, "k_pid")
    t("cmp r7, r3")
    a.b("ne", "r_ret")                                 # 0x0E05 of another block
    a.b("al", "r_h4_sh")
    a.label("r_h4_ac")
    a.litw(3, "k_0a05")
    t("cmp r5, r3")
    a.b("eq", "r_h4_sh")
    a.litw(3, "k_2f05")
    t("cmp r5, r3")
    a.b("ne", "r_ret")
    a.label("r_h4_sh")
    t("ldr r3, [sp]")                                  # SHADOW before WRAP
    t("lsrs r2, r3, #0x10")
    a.litw(1, "k_tag")
    t("cmp r2, r1")
    a.b("ne", "r_ret")                                 # never refreshed since power-on: nothing (as FN4)
    t("uxtb r2, r3")
    t("cmp r2, r6")
    a.b("ne", "r_ret")                                 # not where path 1's NAM was
    t("lsrs r2, r3, #8")
    t("uxtb r2, r2")
    a.cbz("r2", "r_h4")
    a.b("al", "r_ret")                                 # an adopted engine: FN4 restores its old Model, kept
    a.label("r_h4")
    t("movs r4, #2")                                   # r4 = 2: the standby engine
    a.b("al", "r_lock")
    a.label("r_path2")
    a.litw(3, "k_0e05")
    t("cmp r5, r3")
    a.b("ne", "r_ret")                                 # H1 only on 0x0E05
    a.litw(3, "k_eng" if fn6a else "k_pid")            # (FN6a: the engine's id)
    t("cmp r7, r3")
    a.b("ne", "r_ret")                                 # ... of a NAM block
    a.label("r_heal")
    t("movs r4, #1")                                   # r4 = 1: heal
    a.b("al", "r_lock")
    a.label("r_param")
    t("cmp r7, #0")
    a.b("ne", "r_ret")                                 # not the Model
    t("movs r4, #0")                                   # r4 = 0: follow
    a.label("r_lock")
    t("movs r0, #0")
    call("lock")                                       # the core lock before any core record is read
    a.litw(3, "k_core")
    t(f"ldrb r3, [r3, {G.hx(STATE_OFF)}]")
    t("cmp r3, #2")
    a.b("ne", "r_unlock")                              # core busy: give up
    a.litw(3, "k_busy")
    t("ldrb r3, [r3]")
    a.cbz("r3", "r_unlock", nz=True)
    a.cbz("r4", "r_follow")
    t("cmp r4, #1")
    a.b("ne", "r_stby")
    a.bt("heal")
    a.b("al", "r_unlock")
    a.label("r_stby")
    a.bt("stby")
    a.b("al", "r_unlock")
    a.label("r_follow")
    a.bt("follow")
    a.label("r_unlock")
    t("movs r0, #0")
    call("unlock")
    a.label("r_ret")
    t("pop {r4, pc}")
    # ---- M: the MEM2A sweep (block notices): a memory while DSP 0 or DSP 1 holds no NAM -> ST_RIN (Spillover: void)
    a.label("sweep")
    t("push {r4, lr}")
    t("movs r4, #0")                                   # r4 = 1 once the core lock is held
    a.label("sw_chk")
    a.litw(2, "k_mem2a")
    t("ldr r1, [r2]")
    t("lsrs r1, r1, #0x10")
    a.litw(3, "k_tag")
    t("cmp r1, r3")
    a.b("ne", "sw_out")                                 # no memory: nothing
    a.bt("scan0")
    a.cbz("r0", "sw_gone")
    a.bt("cens1")
    t("lsls r3, r0, #0x1b")
    a.b("ne", "sw_out")                                 # NAM on both DSPs: our engine's memory, kept
    a.label("sw_gone")
    a.cbz("r4", "sw_lock")
    a.litw(3, "k_spill")
    t("ldrb r3, [r3]")
    a.cbz("r3", "sw_rin")
    a.litw(2, "k_mem2a")
    t("movs r3, #0")
    t("str r3, [r2]")                                  # Spillover on: MEM2A := 0, no routing call
    a.b("al", "sw_out")
    a.label("sw_rin")
    call("st_rin")                                     # 2A's input back if it reads None; MEM2A := 0
    a.b("al", "sw_out")
    a.label("sw_lock")
    t("movs r0, #0")
    call("lock")
    t("movs r4, #1")
    a.litw(3, "k_core")
    t(f"ldrb r3, [r3, {G.hx(STATE_OFF)}]")
    t("cmp r3, #2")
    a.b("ne", "sw_out")                                 # core busy: give up (the next block notice tries again)
    a.litw(3, "k_busy")
    t("ldrb r3, [r3]")
    t("cmp r3, #0")
    a.b("eq", "sw_chk")                                # read again under the lock
    a.label("sw_out")
    a.cbz("r4", "sw_ret")
    t("movs r0, #0")
    call("unlock")
    a.label("sw_ret")
    t("pop {r4, pc}")
    # ---- H4: path 1's NAM gone, DSP 0 without NAM, DSP 1 = one NAM block on Model 3 (H3's standby) -> clearBlock on
    # it; ST_DEL (FN4's delete with the stereo routing, for the Model FN4 keeps as a user's standby)
    a.label("stby")
    t("push {r4, lr}")
    t("sub sp, #0x10")
    a.bt("scan0")
    a.cbz("r0", "sb_ret", nz=True)                     # NAM on DSP 0 (again): nothing
    a.bt("cens1")
    t("cmp r0, #1")
    a.b("ne", "sb_ret")                                # DSP 1: not exactly one block, NAM
    t("mov r4, r1")                                    # r4 = the engine's position
    a.bt("getm")
    t("cmp r0, #3")
    a.b("ne", "sb_ret")                                # not on 3 (4 / 5: FN4 has removed it; 2, 1, 6, 7: the user's)
    t("movs r0, #0")
    t("mov r1, r4")
    call("clear")
    a.cbz("r0", "sb_out")
    a.b("al", "sb_ret")
    a.label("sb_out")
    call("st_del")                                     # 2A's input back, 1A Path 2A -> Multi (as FN5's delete)
    a.label("sb_ret")
    t("add sp, #0x10")
    t("pop {r4, pc}")
    # ---- H1 heal: DSP 0 holds NAM, DSP 1 holds no block -> FN4's insert (engine Model by MAP)
    a.label("heal")
    t("push {r4, lr}")
    t("sub sp, #0x10")
    a.bt("scan0")
    a.cbz("r0", "h_ret")
    t("mov r4, r0")                                    # r4 = path 1's NAM position
    a.bt("cens1")
    t("cmp r0, #0")
    a.b("ne", "h_ret")                                 # DSP 1 not empty: nothing
    a.litw(3, "k_desc_a")
    t("ldm r3!, {r0, r1, r2}")
    t("mov r3, sp")
    t("stm r3!, {r0, r1, r2}")
    if fn6a:                                           # FN6a: PRE's OWN := 1 (our engine add)
        a.litw(3, "k_own")
        t("movs r0, #1")
        t("str r0, [r3]")
    t("movs r0, #0")
    t(f"movs r1, {G.hx(POS_ENGINE)}")
    t("mov r2, sp")
    call("set_model")                                  # setBlockModel(0, 21, {0, NAM, -1})
    if fn6a:                                           # OWN := 0 whatever the answer
        a.litw(3, "k_own")
        t("movs r1, #0")
        t("str r1, [r3]")
    t("cmp r0, #0")
    a.b("ne", "h_ret")                                 # refused / busy: give up (no notice, no loop)
    t("mov r1, r4")
    a.bt("getm")
    t("cmp r0, #1")
    a.b("al" if release else "ne", "h_eng")            # release (LOCK_DOC_RELEASE): path 1's Model is kept
    t("mov r1, r4")
    t("movs r2, #4")
    a.bt("setm")                                       # path 1: the default 1 -> 4 (as FN4's insert)
    a.label("h_eng")
    t("mov r1, r4")
    a.bt("getm")
    a.bt("map")
    t("mov r2, r0")
    t(f"movs r1, {G.hx(POS_ENGINE)}")
    a.bt("setm")                                       # the engine: path 1's Model mapped
    call("st_ins")                                     # not adopted; the routing as FN5's insert (ST_ADD)
    a.label("h_ret")
    t("add sp, #0x10")
    t("pop {r4, pc}")
    # ---- H3 follow: r6 = the notice's position
    a.label("follow")
    t("push {r4, r5, r6, r7, lr}")
    t("sub sp, #4")
    a.bt("scan0")
    a.cbz("r0", "f_ret")
    t("mov r4, r0")                                    # r4 = path 1's NAM position
    a.bt("cens1")
    t("cmp r0, #1")
    a.b("ne", "f_ret")                                 # DSP 1: exactly one block, NAM
    t("mov r5, r1")                                    # r5 = the engine's position
    t("cmp r6, r4")
    a.b("eq", "f_go")                                  # (A) path 1's Model
    t("cmp r6, r5")
    a.b("ne", "f_ret")                                 # (B) the engine's Model
    a.label("f_go")
    t("mov r1, r4")
    a.bt("getm")
    a.bt("map")
    if hold:                                           # NAM_AFB: while AFB's HOLD word is set, T = 3 (standby)
        a.litw(1, "hold")
        a.cbz("r1", "f_t")
        t("movs r0, #3")
        a.label("f_t")
    t("mov r7, r0")                                    # r7 = T
    t("mov r1, r5")
    a.bt("getm")                                       # r0 = E
    t("mov r1, r0")
    t("subs r1, #3")
    t("cmp r1, #2")
    a.b("hi", "f_ret")                                 # E not 3 / 4 / 5: a user's engine (0, 1, 2, 6, 7, ..): never
    a.litw(1, "k_shadow")
    t("ldr r1, [r1]")
    t("lsrs r1, r1, #8")
    t("uxtb r1, r1")
    a.cbz("r1", "f_ours")
    a.b("al", "f_ret")                                 # adopted (SHADOW bits 8..15): the user's, FN4 restores it
    a.label("f_ours")
    t("cmp r0, r7")
    a.b("eq", "f_ret")
    a.label("f_set")
    t("mov r1, r5")
    t("mov r2, r7")
    a.bt("setm")
    a.label("f_ret")
    t("add sp, #4")
    t("pop {r4, r5, r6, r7, pc}")
    if sum(a.size(it, 0) for it in a.items) % 4:
        t("nop")
    a.align4()
    a.label("pool")
    desc = FR._words(bytes([0]) + struct.pack("<Ii", eng, -1))              # setBlockModel's 9 bytes
    for k, w in enumerate(desc):
        a.word(f"k_desc{k}", w)
    lits = [("k_n_cont", (SEL_NOTIFY + 8) | 1), ("k_store", SEL_STORE | 1), ("k_sel", SEL_WORD),
            ("k_info_ra", (INFO_SITES[0] + 4) | 1), ("k_info_rb", (INFO_SITES[1] + 4) | 1),
            ("k_info_cont", (INFO + 8) | 1), ("k_move_cont", (MOVE + 8) | 1), ("k_ours", ours),
            ("k_ours_end", shadow), ("k_mem2a", shadow + 4), ("k_outs_cont", (OUTS + 8) | 1),
            ("k_ends_no", ENDS_REFUSE & 0xFFFFFFFF), ("k_ends_cont", (ENDS + 8) | 1), ("k_avail_ret", AVAIL_RET),
            ("k_move_ret", MOVE_RET), ("k_c1_ret", C1_RET), ("k_pre", pre | 1), ("k_spill", SPILL),
            ("k_pid0", PID0), ("k_pid16", PID16), ("k_pid", nam_pid), ("k_pret", PRESET_RET),
            ("k_0402", CODE_APPLIED), ("k_0301", CODE_DSP_CLEARED), ("k_1406", CODE_PARAM), ("k_0e05", CODE_CLEARED),
            ("k_0a05", FR.CODES["changed"]), ("k_2f05", FR.CODES["add"]), ("k_shadow", shadow), ("k_tag", FR.SHADOW_TAG),
            ("k_grid", GRID), ("k_view", VIEW), ("k_vflag", VIEW_FLAG), ("k_busy", BUSY), ("k_core", CORE)]
    for name, v in lits:
        a.word(name, v)
    for k in ("ready", "lock", "unlock", "set_model", "clear", "get_param", "set_param", "rebuild",
              "pathview", "redraw"):
        a.word(f"f_{k}", FN[k] | 1)
    a.word("f_st_add", st_add | 1)
    a.word("f_st_del", st_del | 1)
    a.word("f_st_ins", st_ins | 1)
    a.word("f_st_rin", st_rin | 1)
    if fn6a:
        a.word("k_eng", engine_pid)
        a.word("k_own", own)
    if hold:
        a.word("k_heal", CODE_HEAL)
    a.word("k_desc_a", 0)                                # (patched below: the address of k_desc0)
    a.word("k_last", 0)                                  # (patched below: the address of LAST)
    a.word("unlock", 0)                                  # run-time: the dev unlock word (0 at boot = locked)
    a.word("last", LAST_UNKNOWN)                         # run-time: the lock state R0 last drew (0xff = unknown)
    if hold:
        a.word("hold", 0)                                # run-time: AFB's HOLD (0 at boot; LOCK_DOC_AFB)
    a.assemble()                                         # (labels)
    for i, it in enumerate(a.items):
        if it[0] == "word" and it[1] == "k_desc_a":
            a.items[i] = ("word", "k_desc_a", a.labels["k_desc0"])
        if it[0] == "word" and it[1] == "k_last":
            a.items[i] = ("word", "k_last", a.labels["last"])
    return a


def patch_bytes(target):
    """An 8-byte jump at a word-aligned site: ldr.w pc, [pc]; .word target | 1."""
    return struct.pack("<HHI", 0xF8DF, 0xF000, target | 1)


SITES = ((SEL_NOTIFY, SEL_NOTIFY_STOCK, "g1n"), (SEL_QUIET, SEL_QUIET_STOCK, "g1q"), (INFO, INFO_STOCK, "g3"),
         (MOVE, MOVE_STOCK, "g2"), (ENDS, ENDS_STOCK, "g4"), (OUTS, OUTS_STOCK, "g5"))


branch_targets = ag.branch_targets            # (arm_guards': the base builds' boot-site scan uses it too)


def check_input(im, sym, fn6a=None, release=False):
    """Asserts every stock / FN4 fact the module relies on in this Entry 0 (FN4's route block in its FULLNAM5 stereo
    form) -> (wrap, pre, route base, shadow, st_add, st_del, st_ins, st_rin).
    fn6a = {lite, full, engine} symbols (sym None): FN6a's PRE / route block (fullnam_route.apply_e0_fn6a) instead,
    and segment 1 only from FN4's start (its end is the module's base: layout C moves more into it). FN6a callers
    use check_input_fn6a (it adds the base, the ids and OWN). release: the route block's release form
    (fullnam_route.ROUTE_DOC_RELEASE)."""
    import focus_emmc
    site = im.rd(FR.SITE, 8)
    assert site[:4] == bytes.fromhex("dff800f0"), f"{FR.SITE:#x} is not FN4's jump: {site.hex()}"
    wrap = struct.unpack_from("<I", site, 4)[0] & ~1
    tramp = im.rd(ag.TRAMP, 8)
    pre = struct.unpack_from("<I", tramp, 4)[0] & ~1
    assert tramp == C.tramp_bytes(pre), f"{ag.TRAMP:#x} is not a jump: {tramp.hex()}"
    if fn6a:
        assert sym is None
        pids = FR.fn6a_pids(im, fn6a)
        pa_ = C.build_fn6a(pre, ag.CAVE, fn6a["full"], fn6a["engine"], fn6a["lite"], **C.pre_kind(fn6a))
        g = pa_.assemble()
        assert im.rd(pre, len(g)) == g, "the budget check does not jump to FN6a's PRE"
        own = pa_.labels["own"]
        r0 = FR.build(0x1000, pids["full"], True, pids["engine"], own)
    else:
        r0 = FR.build(0x1000)
    r0.assemble()
    route = wrap - (r0.labels["wrap"] - 0x1000)
    ra = (FR.build(route, pids["full"], True, pids["engine"], own, release=release) if fn6a else
          FR.build(route, stereo=True))
    rcode = ra.assemble()
    shadow = ra.labels["shadow"]
    _, _, l0, d0, _ = im.segs[0]
    assert d0 <= route and route + len(rcode) <= d0 + l0, "segment 0 does not hold the stereo route block (FN4's?)"
    assert im.rd(route, len(rcode)) == rcode, "the fan-out does not jump to FN4's route block (stereo form)"
    if not fn6a:
        g = C.build(pre, ag.CAVE, sym, grey=True).assemble()
        assert im.rd(pre, len(g)) == g, "the budget check does not jump to FN4's PRE (rule G)"
    _, _, l1, d1, _ = im.segs[1]
    if fn6a:                                           # LK10: segment 1 as built (the base is in the tables' hole)
        assert d1 == SEG1[0] and l1 >= 0x3008 and (d1 + l1) % 4 == 0, \
            f"segment 1 is {d1:#x} + {l1:#x}, not stock's 0x3008 B or more"
    else:
        assert (d1, l1) == SEG1 and d1 + l1 == BASE, f"segment 1 is {d1:#x} + {l1:#x}, not the routed one's"
    for va, want, _ in SITES:
        assert im.rd(va, 8) == want, f"{va:#x} is not stock: {im.rd(va, 8).hex()}"
    hw1, hw2 = struct.unpack("<HH", im.rd(SEL_QUIET + 6, 4))
    assert im.rd(SEL_QUIET + 6, 4) == bytes.fromhex("01f013b9"), "the quiet setter's b.w"
    i1 = 1 - (((hw2 >> 13) & 1) ^ ((hw1 >> 10) & 1))
    i2 = 1 - (((hw2 >> 11) & 1) ^ ((hw1 >> 10) & 1))
    off = ((hw1 >> 10) & 1) << 24 | i1 << 23 | i2 << 22 | (hw1 & 0x3FF) << 12 | (hw2 & 0x7FF) << 1
    off -= (1 << 25) if (hw1 >> 10) & 1 else 0
    assert SEL_QUIET + 6 + 4 + off == SEL_STORE, "the quiet setter does not go on to the store"
    assert im.u32(SEL_BASE_LIT) == SEL_WORD - 0xD8 and im.rd(SEL_STORE + 0x10, 4) == bytes.fromhex("c3f8d850"), \
        "the selection word is not 0x281f1f58 + 0xd8"
    for s in INFO_SITES:
        assert focus_emmc.decode_bl(s, im.rd(s, 4)) == INFO, f"{s:#x} is not a call of {INFO:#x}"
    assert focus_emmc.decode_bl(ENDS_EDITOR_CALL, im.rd(ENDS_EDITOR_CALL, 4)) == ENDS
    assert im.rd(0x28138D68, 4) == bytes.fromhex("10f1230f"), "move's 'nothing moved' compare"
    assert im.rd(0x28139B00, 4) == bytes.fromhex("6ff49674"), "path ends' -0x12d"
    assert im.rd(0x280D1F08, 4) == bytes.fromhex("95f81361"), "the grid's freeze byte test"
    assert focus_emmc.decode_bl(VIEW_SEQ, im.rd(VIEW_SEQ, 4)) == F_PATHVIEW
    assert focus_emmc.decode_bl(VIEW_SEQ + 8, im.rd(VIEW_SEQ + 8, 4)) == F_REDRAW
    assert im.rd(VIEW_SEQ + 4, 4) == bytes.fromhex("00210120"), "movs r1, #0; movs r0, #1"
    assert im.rd(0x280928C4, 2) == bytes.fromhex("0048") and im.u32(0x280928C8) + 0x19B0 == VIEW_FLAG
    assert im.rd(0x280D66C2, 8) == bytes.fromhex("00f5805090f8b039"), "the view callback's flag at +0x19b0"
    assert im.rd(0x28093018, 2) == bytes.fromhex("014b") and im.u32(0x28093020) == BUSY
    for va, want in FN_STOCK.items():
        if want:
            assert im.rd(va, 4).hex() == want, f"{va:#x} is not the stock entry: {im.rd(va, 4).hex()}"
    if not fn6a:
        assert FR.nam_pid_of(im, sym) == NAM_PID
    # no branch anywhere in seg2 into the bytes a site's jump replaces (+2..+7)
    _, p2, l2, d2, _ = im.segs[2]
    tg = branch_targets(d2, bytes(im.b[p2:p2 + l2]))
    for va, _, _ in SITES:
        hit = [hex(x) for x in tg if va < x < va + 8]
        assert not hit, f"a branch lands inside the window at {va:#x}: {hit}"
    assert ra.labels["mem2a"] == shadow + 4 and ra.labels["mem2id"] == shadow + 8
    return wrap, pre, route, shadow, ra.labels["st_add"], ra.labels["st_del"], ra.labels["st_ins"], ra.labels["st_rin"]


LOCK_DOC_FN6A = """\
FN6a (build(.., nam_pid=383, engine_pid=517, own=PRE's OWN); apply_e0(e0, fn6a=symbols); build_floor2 --full):
LOCK_DOC's module with two ids. NAM A2 Full (383) is the path 1 endpoint: SCAN0 (LOCKED, G1N, WRAP2's fast path,
H1 / H3 / H4, the sweep) and H4's 0x0E05 old id. The engine (517) is path 2's: CENS1 (LOCKED, H3, H4, the sweep),
G3's blank, H1's 0x0E05 old id and H1's insert {0, 517, -1}. NAM A2 Lite (380) is neither: never locked, followed,
healed, blanked or cleared. H1 sets PRE's OWN word (fullnam_cost.PRE_DOC_FN6A) around its setBlockModel as the route
block's insert does. The module goes into the tables' hole (NAM_TABLES_SDRAM), right after FN's seg0 block
(fullnam_route.fn6a_place's "lock"), written over the hole's zeros: seg0 keeps its length and segment 1 its bytes, not
at BASE (0x1008bb6c).
"""


LOCK_DOC_RELEASE = """\
The release profile (NAM_RELEASE=1 with NAM_AFB=1; apply_e0 reads it at call time with fullnam_route.release_profile;
build(.., hold=True, release=True)): path 1's Full Model is the store slot AFB plays (nam_afb.py, C_SELM), and the
engine always plays it on Model 4 (link play). Two halfwords differ from the FN6c module, each a conditional branch
made unconditional (16-bit both; same length, labels and pool): MAP's first instruction is `b m_4` (every Model -> 4:
H1's insert, H3's follow and AFB's MAP all put the engine on 4), and H1's `bne h_eng` is `b h_eng` (the heal's insert
keeps path 1's Model, as the route block's release insert does). The debug twin (NAM_FN_OVERLAY) keeps FN6c's module.
apply_e0's info (the build json's LOCK) gains "release": true in the release only.
"""


LOCK_DOC_AFB = """\
NAM_AFB=1 (build(.., hold=True); apply_e0 reads the switch from the environment): one run-time word HOLD, the last
word of the pool, 0 at boot. H3: after T = map(path 1's Model), T := 3 while HOLD is non-zero, so every Model notice
(at path 1's NAM position or at the engine) drives our engine to standby while AFB pushes a table into DSP 1's cache
reserve (nam_afb.py). Nothing else reads HOLD: H1's insert still sets map(path 1's Model), G1..G5, E, H4, M and R0
are unchanged. AFB writes HOLD (1 before its standby setParam, 0 before its MAP setParam). apply_e0's info gains
hold (HOLD's address) and getm / setm / map / follow (the entries AFB calls, with scan0 / cens1). With NAM_AFB off
the module is the one above, byte for byte.
WRAP2 also takes AFB's own notice, code 0x4E46 (CODE_HEAL; nam_afb.py: a Full on path 1 without its engine, its block
notice lost in a full event queue): neither WRAP nor the stock fan-out runs. With LAST 0 (a block edit since the last
load, and not locked) and the core ready, the rules' own gates (UNLOCK, Spillover, then under the core lock state 2 and
busy 0) lead to H1, which reads both DSPs again: a second notice finds the engine and does nothing. The bus gets 0.
"""


def check_input_fn6a(im, syms, release=False):
    """FN6a: check_input(im, None, syms) -> (base, pids, own, (wrap, pre, route, shadow, st_add, st_del, st_ins,
    st_rin)); base = the lock's place in the tables' hole, right after FN's seg0 block (fullnam_route.fn6a_place, whose
    route block is the one check_input found)."""
    t = check_input(im, None, syms, release)
    pids = FR.fn6a_pids(im, syms)
    own = C.build_fn6a(t[1], ag.CAVE, syms["full"], syms["engine"], syms["lite"], **C.pre_kind(syms)).labels["own"]
    place = FR.fn6a_place(syms, pids["full"], pids["engine"])
    lo, _hi = FR.image_hole(im)
    assert (place["guard"], place["pre"], place["route"]) == (lo, t[1], t[2]), \
        f"FN's seg0 block is not at fullnam_route.fn6a_place's places {place} (PRE {t[1]:#x}, route {t[2]:#x})"
    return place["lock"], pids, own, t


def apply_e0(e0, sym, fn6a=None):
    """The routed Entry 0 (swapped) -> (Entry 0 with the lock, info dict, log lines). sym: the NAM symbol.
    fn6a = {lite, full, engine} symbols (sym None): FN6a's routed Entry 0 (LOCK_DOC_FN6A)."""
    import stage_main as sm
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
    import l6ia
    im = sm.Image(e0)
    if fn6a:
        BASE, pids, own, (wrap, pre, route, shadow, st_add, st_del, st_ins, st_rin) = check_input_fn6a(
            im, fn6a, FR.release_profile())
        ids = dict(nam_pid=pids["full"], engine_pid=pids["engine"], own=own)
    else:
        BASE = globals()["BASE"]
        wrap, pre, route, shadow, st_add, st_del, st_ins, st_rin = check_input(im, sym)
        ids = {}
    hold = os.environ.get("NAM_AFB") == "1"            # LOCK_DOC_AFB
    if hold:
        ids["hold"] = True
    release = bool(fn6a) and FR.release_profile()       # LOCK_DOC_RELEASE (NAM_RELEASE with NAM_AFB)
    if release:
        ids["release"] = True
    a = build(BASE, wrap, pre, shadow, st_add, st_del, st_ins, st_rin, **ids)
    code = a.assemble()
    check(a, code)
    code += bytes((-len(code)) & 3)
    end = BASE + len(code)
    if fn6a:                                           # in the tables' hole, over its zeros: no segment changes length
        lo, top = FR.image_hole(im)
        assert lo <= BASE and end <= top and not any(im.rd(BASE, len(code))), \
            f"the lock's place {BASE:#x}..{end:#x} is not zeros inside the tables' hole {lo:#x}..{top:#x}"
        nim = im
        nim.wr(BASE, code)
    else:
        top = TAIL_END
        assert end <= TAIL_END, f"the lock module ends at {end:#x}, past {TAIL_END:#x}"
        # splice: the module after segment 1's bytes; later segments move in the file only
        out = bytearray(e0)
        h1, p1, l1, d1, n1 = im.segs[1]
        out = out[:n1] + code + out[n1:]
        delta = len(code)
        struct.pack_into("<3I", out, h1, l1 + delta, d1, n1 + delta)
        for h, p, l, d, n in im.segs[2:]:
            struct.pack_into("<3I", out, h + delta, l, d, n + delta)
        struct.pack_into("<I", out, 4, len(out))
        nim = sm.Image(bytes(out))
    patches = {va: patch_bytes(a.labels[lab]) for va, _, lab in SITES}
    for va, b in patches.items():
        nim.wr(va, b)
    nim.wr(FAN_WORD, struct.pack("<I", a.labels["wrap2"] | 1))
    nim.wr(TRAMP_WORD, struct.pack("<I", a.labels["pre2"] | 1))
    new = l6ia.fix_internal_crcs(bytes(nim.b))
    info = dict(base=BASE, end=end, size=len(code), code=a.labels["pool"] - BASE, wrap=wrap, pre=pre, route=route,
                shadow=shadow, st_add=st_add, st_del=st_del, st_ins=st_ins, st_rin=st_rin, mem2a=shadow + 4, mem2id=shadow + 8,
                sym=sym, **{k: a.labels[k] for k in ("g1n", "g1q", "g3", "g2", "g4", "g5", "pre2", "wrap2", "sweep",
                                                     "locked", "unlock", "last")})
    if fn6a:
        info.update(fn6a=True, full_pid=ids["nam_pid"], engine_pid=ids["engine_pid"], own=ids["own"],
                    sym=fn6a["full"], syms=dict(fn6a), scan0=a.labels["scan0"], cens1=a.labels["cens1"])
    if hold:                                           # (keys only with the switch on: NAM_AFB off = FN6b's json)
        info.update({k: a.labels[k] for k in ("hold", "scan0", "cens1", "getm", "setm", "map", "follow")})
    if release:                                        # (the key only in the release: the twin's json stays FN6c's)
        info["release"] = True
    room = "the tables' hole" if fn6a else "the seg1 tail"
    log = [f"{'FN6a' if fn6a else 'FULLNAM5'} lock: module {len(code)} B at {BASE:#x}..{end:#x} (code {info['code']} B; {top - end} B of "
           f"{room} left); G1N {info['g1n']:#x}, G1Q {info['g1q']:#x}, G3 {info['g3']:#x}, G2 {info['g2']:#x}, "
           f"G4 {info['g4']:#x}, G5 {info['g5']:#x}, PRE2 {info['pre2']:#x}, WRAP2 {info['wrap2']:#x}; UNLOCK word {info['unlock']:#x}, "
           f"LAST {info['last']:#x}; sites " + ", ".join(f"{va:#x}" for va, _, _ in SITES) +
           f"; {FAN_WORD:#x} -> WRAP2 (was WRAP {wrap:#x}), {TRAMP_WORD:#x} -> PRE2 (was PRE {pre:#x})"]
    if hold:
        log[0] += f"; NAM_AFB: HOLD word {info['hold']:#x} (H3's T = 3 while set)"
    if release:
        log[0] += "; release: MAP -> 4 for every Model, H1 keeps path 1's Model (LOCK_DOC_RELEASE)"
    if fn6a:
        log[0] += (f"; base = right after FN's seg0 block in the tables' hole (fullnam_route.fn6a_place); "
                   f"Full {ids['nam_pid']} (SCAN0, H4), engine {ids['engine_pid']} (CENS1, G3, H1), OWN {ids['own']:#x}")
    return new, info, log


def verify_e0(new, base, info):
    """The locked Entry 0 against the routed one (base): seg0 and seg3 identical; seg1 = base's + the module as built; seg2 identical
    except the six sites and the two words. FN6a: the module in seg0 instead, at fullnam_route.fn6a_place's "lock" in
    the tables' hole, where the routed one has zeros; seg0 the same length and identical outside the module, seg1
    identical."""
    import stage_main as sm
    a, b = sm.Image(base), sm.Image(new)
    assert len(a.segs) == len(b.segs) == 4
    ids = dict(nam_pid=info["full_pid"], engine_pid=info["engine_pid"], own=info["own"]) if info.get("fn6a") else {}
    if "hold" in info:
        ids["hold"] = True
    if info.get("release"):
        ids["release"] = True
    if info.get("fn6a"):
        assert info["base"] == FR.fn6a_place(info["syms"], info["full_pid"], info["engine_pid"])["lock"], \
            "the FN6a module is not at fullnam_route.fn6a_place's lock place"
    mod = build(info["base"], info["wrap"], info["pre"], info["shadow"], info["st_add"], info["st_del"],
                info["st_ins"], info["st_rin"], **ids).assemble()
    mod += bytes((-len(mod)) & 3)
    changed = {va: patch_bytes(info[lab]) for va, _, lab in SITES}
    changed[FAN_WORD] = struct.pack("<I", info["wrap2"] | 1)
    changed[TRAMP_WORD] = struct.pack("<I", info["pre2"] | 1)
    for k, (x, y) in enumerate(zip(a.segs, b.segs)):
        assert x[3] == y[3], f"segment {k} moved in memory"
        xb, yb = bytes(a.b[x[1]:x[1] + x[2]]), bytes(b.b[y[1]:y[1] + y[2]])
        if k == 1 and not info.get("fn6a"):
            assert yb == xb + mod, "segment 1 is not the routed one's + the lock module"
            continue
        if k == 0 and info.get("fn6a"):
            o = info["base"] - x[3]
            assert len(yb) == len(xb) and yb[o:o + len(mod)] == mod and not any(xb[o:o + len(mod)]), \
                "seg0's lock place: not the module as built over the routed one's zeros"
            assert yb[:o] == xb[:o] and yb[o + len(mod):] == xb[o + len(mod):], "seg0 differs outside the lock module"
            continue
        if k != 2:
            assert xb == yb, f"segment {k} differs"
            continue
        yy = bytearray(yb)
        for va, bts in changed.items():
            o = va - x[3]
            assert yb[o:o + len(bts)] == bts, f"{va:#x} not as built"
            yy[o:o + len(bts)] = xb[o:o + len(bts)]
        assert bytes(yy) == xb, "segment 2 differs outside the sites"
    if info.get("fn6a"):
        return (f"lock read back: seg0 = the routed one's + {len(mod)} B at {info['base']:#x} (the tables' hole), "
                f"{len(changed)} seg2 sites as built, segment 1 / seg3 identical")
    return (f"lock read back: segment 1 = the routed one's + {len(mod)} B, {len(changed)} seg2 sites as built, seg0 / seg3 "
            f"identical")


def apply_l6ia(src, dst, sym=None, fn6a=False):
    """An L6IA with the routed Entry 0 -> the same with the lock (only Entry 0 changes). -> (info, log).
    fn6a=True: FN6a (LOCK_DOC_FN6A); the symbols by name (fn1_arm_facts.fn6a_symbols(src)), sym must be None."""
    import stage_main as sm
    pa, l6ia = sm.pa, sm.l6ia
    import fn1_arm_facts as F
    syms = None
    if fn6a:
        assert sym is None, "FN6a takes its symbols by name"
        syms = F.fn6a_symbols(src)
    elif sym is None:
        sym = F.nam_symbol(src)
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new, info, log = apply_e0(e0, sym, syms)
    log.append(verify_e0(new, e0, info))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for k in range(1, len(l6ia.parse(data))):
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
    import stage_main as sm
    _syms, pids, place, own = FR.demo_place()
    r = FR.build(place["route"], pids["full"], True, pids["engine"], own)
    r.assemble()
    base = place["lock"]                               # right after FN's seg0 block in the tables' hole
    a = build(base, r.labels["wrap"], place["pre"], r.labels["shadow"], r.labels["st_add"], r.labels["st_del"],
              r.labels["st_ins"], r.labels["st_rin"], nam_pid=pids["full"], engine_pid=pids["engine"], own=own,
              hold=True)                               # (--full sets NAM_AFB: HOLD)
    code = a.assemble()
    check(a, code)
    print(f"FN6a lock module at {base:#x} (the --full build's place: right after FN's seg0 block in the tables' hole): "
          f"{len(code)} bytes (code {a.labels['pool'] - base}); PRE {place['pre']:#x}, WRAP {r.labels['wrap']:#x}, "
          f"SHADOW {r.labels['shadow']:#x}")
    for addr, text in listing(a):
        print(f"{addr:#x}: {text}")


if __name__ == "__main__":
    main()
