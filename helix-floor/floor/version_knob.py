"""Version knob on the Floor (env NAM_VERSION_KNOB=1, off by default; needs NAM_AMP_LIST=1): two knobs, Model on the
first page and Version alone on the second (layout A): the Model knob's lock (step 1), the Version knob (step 2) and the
version keep.

- Model: knob 1 on the first page of a NAM block (NAM A2 Lite, Lite 16, Lite 14, A2 Full, Pedal) is the stock Model knob
  (a turn, press-and-turn: the stock per-snapshot assign, "[9]"; hold). A short press (a release with no turn since the
  press) toggles its lock in place of the stock reset. Locked: a turn and a press-and-turn change nothing, and a closed
  padlock is drawn right of the "Model" label (x 103, y 446: its bottom on the label's baseline, 6 px after its last
  letter; the value keeps reading "9" / "[9]"); unlocked: nothing.
- The padlock: savedadodo's drawing (model_lock.s, savedadodo/hx-unbound-floor 9585c39: the glyph, its place, the
  label's pixel check, the wipe), in its own part at the module's end (vk_padblit / vk_padhide take the place, for step
  2's Version knob). vk_frame goes in front of the frame present (the trampoline 0x28156870's literal 0x28156874, Look
  A's lp_present behind it) at run time, from knob 1's draw or the press, once Look A's boot code is done with that
  literal (its lb_status, vk_lbs). Drawn only on the home screen (not the Action menu / move mode, not a menu, not the
  tuner), on a NAM block's first page, where the "Model" label is in the frame.
- The lock is RAM only: every block selection (a preset load's too) starts again from Global Settings > Unbound "Model
  Knob / Lock" (Off, the default: unlocked; On: locked). No setting, no preset or snapshot holds the lock itself.
- Version (step 2): knob 3 on the second page of a NAM A2 Lite / Lite 16 / Lite 14 block (after Ch Vol and Polarity),
  a slot the stock leaves empty and hidden: vk_slot (the page draw's bl at 0x280ae0f4) draws it, "Version" with the
  version's name ("A2 Lite", "Lite 16", "Lite 14") and the slider at 0 / 0.5 / 1. A turn steps the block to the next
  version that way (vk_step: the number memory, the ends, then vk_keep); a short press toggles its own lock; a
  press-and-turn does nothing; locked, a turn does nothing and a closed padlock is drawn right of its label (x 380,
  y 446). Its lock is RAM only and starts at every selection from Global Settings > Unbound "Version Knob / Lock"
  (On, the default: locked). Nothing is drawn on an A2 Full or Pedal block (the slot stays stock: hidden).
- The browser's block-type cards NAM A2 Lite / Lite 16 / Lite 14 picked on a block of that family go the same way
  (vk_assign -> vk_keep: the stock type change, 0x28148a8c's, with the 8 parameters read before and written back after).

Kept by a version change (v7.3; the stock type change drops them, vk_esave / vk_erun make them again): the block's
EXP 1 / EXP 2 and footswitch controller entries, at most 8 (KEEP_ALL, narrowed by env NAM_VERSION_KNOB_KEEP), with
their Min / Max and a footswitch's Momentary type. NOT kept: a footswitch's own label and colour (it comes back with
the defaults), each snapshot's own value of a parameter on a footswitch, and every entry of a block with more than 8.
Snapshot controller entries (v9, the keep): a block with one (a snapshot-controlled Model, "[9]", or Input, Bass ..)
keeps every snapshot's value across a version change. Before the type change vk_snapped checks that each such entry
can be kept (the keep on, vk_skeep; at most 8 rows to keep; every snapshot record has an entry for its row, of one
type; a Model 1..127 in each); vk_esave saves the row as v7 saves an EXP row and vk_ssave the 8 records' values; after
the late restore the row is re-created as press-and-turn makes it (0x280a8d68 with 0x13, at the first free row: looked
up, never assumed; the stock appends its entry to every record's list) and vk_sfix writes the saved values into every
record but the playing snapshot's. v9.2: the records are compact lists (snapshot_store.py: the stock's append / remove
from the disassembly); every entry is found by its row byte among the list's COUNT, only the keep's own re-made rows'
entries are written, nothing is appended or moved; an entry not there yet is waited for (4 draws), then (v9.3)
completed by the stock's own find-or-append 0x280d9c34; 2 draws re-check, reading only. v9.3: a snapshot-controlled
Model goes back to the playing snapshot's own number (its record), not the number memory's, and the playing
snapshot's record keeps its own number when the IR/NAM filter plays another; any block's step is refused while a keep
is pending. Session 2 showed a recall plays what the records hold.
Where the keep cannot (v8's guard, kept): a NAM A2 Lite / Lite 16 / Lite 14 block-type card from the browser (vk_keep)
is refused as the stock refuses a change when the DSP is full (T 39, its reason). Design and Floor readings:
KEEP-DESIGN.md in the owner's firmware-tests/snapshot-keep-20261220.

m4/version_knob.s (position independent; bytes and symbols checked in) holds the code. Patches:
- the word 0x280b0170 of the knob panel key listener's release table (code 12, knob 1; stock 0x280b01a3) -> vk_key;
  its word 0x280b0178 (code 14, knob 3) -> vk_key3;
- the bl 0x280cde7c at 0x280ae0f4 (the page draw hides an empty slot) -> bl vk_slot;
- the first instruction of the panel's redraw 0x280adca8 (4 bytes) -> b.w vk_redraw (it ends a notice of another block,
  preset or type before the title is set, and replays it);
- the first 8 bytes of the knob turn step 0x280ab060 -> vk_turn (it replays them);
- the first 8 bytes of the selection store 0x28105694 -> vk_sel (it replays them and the bl they cut);
- the 8-byte windows 0x280ad368 / 0x280ad4c4 (value text) -> vk_text8 / vk_text7 (the name window 0x280ad3b4 is stock
  again: step 1 never renames knob 1);
- the amp list's al_data old-assign word -> vk_assign (which goes on to the old target for everything not its own);
- at run time (vk_padhook), not in the image: the frame present literal 0x28156874 -> vk_frame.
Each checked against its stock bytes; no branch lands inside a window. The code goes in last (apply_l6ia, after the amp
list and the full note) at HOME in segment 2's unused DSP-program copy (v7.3; before: the tables' hole, below the amp
list's NAMES). A build without NAM_VERSION_KNOB=1 is byte for byte as before.

    python version_knob.py --assemble [--update-symbols]   write m4/version_knob.bin and m4/version_knob.json
    python version_knob.py --check                         verify them without changing them
    python version_knob.py --l6ia IN.l6ia OUT.l6ia [--sb SB] the patch step on a built image (SB: vk_sb, the build's;
                                                           else read from the image: store_sb_of)
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import settings  # noqa: E402
import version_knob_settings  # noqa: E402

SRC = os.path.join(HERE, "m4", "version_knob.s")
BIN = os.path.join(HERE, "m4", "version_knob.bin")
SYMS = os.path.join(HERE, "m4", "version_knob.json")
ENABLED = version_knob_settings.ENABLED
LOCK = version_knob_settings.SETTINGS[0]     # Global Settings > Unbound "Model Knob / Lock" (declared apart)
VLOCK = version_knob_settings.SETTINGS[1]    # Global Settings > Unbound "Version Knob / Lock" (step 2)
SYMBOLS = ("vk_key", "vk_turn", "vk_sel", "vk_text8", "vk_text7", "vk_assign", "vk_keep", "vk_step",
           "vk_versions", "vk_set", "vk_on", "vk_old", "vk_anc", "vk_bound", "vk_state", "vk_path", "vk_padon", "vk_selw",
           "vk_fld", "vk_pids", "vk_sb", "vk_mem", "vk_busy", "vk_late", "vk_restore", "vk_tr", "vk_pend", "vk_tgt",
           "vk_idx", "vk_lockb", "vk_esave", "vk_earm",
           "vk_erun", "vk_emask", "vk_ents", "vk_ret4", "vk_snapped", "vk_skeep", "vk_sact",
           "vk_svals", "vk_ssave", "vk_sfix", "vk_kid", "vk_same",
           "vk_frame", "vk_padhook", "vk_padnow", "vk_padblit", "vk_padhide", "vk_label", "vk_opres", "vk_lbs", "vk_pad",
           "vk_sig", "vk_slot", "vk_vturn", "vk_key3", "vk_vb", "vk_on2", "vk_fld2", "vk_vnames", "vk_vlabel",
           "vk_sig2", "vk_rst", "vk_pg", "vk_pgmark", "vk_after",
           "vk_notice", "vk_ndsp", "vk_nst", "vk_nt", "vk_nclear", "vk_nsel", "vk_slack", "vk_nall", "vk_nlk",
           "vk_needs", "vk_redraw")
# Where the module goes (v7.3): a fixed home in the NAM block of segment 2's unused DSP-program copy (amp_list.BLOCK,
# 0x28040000..0x28050000, right below Browsing), above the amp list's ITEMS and NAMES. Segment 2 is part of Entry 0: the
# boot loader copies it from the image into SDRAM as it does Browsing's module, the NAM tables (0x28001000) and the
# bridge port (0x28078000); every 12-18 SDRAM dump (version-knob-20261218 floor-v1 F1..G1b, floor-v2 P1..P3) still holds
# the image's bytes in 0x28011000..0x28050000, so nothing writes there at run time. 20 KB are kept for the module (4.2 KB
# today); the build checks they still hold the stock copy (HOME_MD5) before writing, as stage_browse does for its own.
HOME, HOME_END = 0x28043000, 0x28048000
HOME_MD5 = "89a0340eff6e240332c90165e5182811"           # 3.80.0's bytes at HOME..HOME_END (the DSP-program copy)
PIDS = (380, 516, 572, 383, 768)        # A2 Lite, Lite 16, Lite 14 (the versions, in order), A2 Full, Pedal
VERSIONS = PIDS[:3]
PAD = (0x07C, 0x0C6, 0x082, 0x082, 0x1FF, 0x1FF, 0x1EF, 0x1EF, 0x1FF, 0x1FF)   # the padlock, 9 bits a row (savedadodo's)
PAD_X, PAD_Y = 103, 446                 # its place: 9 x 10 cells of 2 x 2 pixels right of the "Model" label
PAD2_X = 380                            # the Version knob's (knob 3): right of its "Version" label (x 292..373), y 446
PRESENT_LITERAL = 0x28156874            # the frame present trampoline's literal (vk_padhook)
# the "Model" label's pixels ((x, y): 8 bright, then 4 dark), savedadodo's ml_sig
SIG = ((33, 447), (34, 463), (48, 447), (49, 463), (77, 446), (78, 455), (95, 446), (96, 462),
       (40, 446), (65, 447), (86, 446), (50, 468))
# knob 3's "Version" label: a Floor frame's knob 1 "Version" (firmware-tests snapshot-keep-20261220 floor4 b4), 268 px
# right (the knob pitch is 134); 8 bright, then 4 dark. In 1517 Floor frames it matched only "Version" labels.
SIG2 = tuple((x + 268, y) for x, y in ((24, 445), (31, 464), (46, 457), (47, 464), (55, 455), (69, 458), (76, 444),
                                       (104, 458), (46, 454), (86, 457), (31, 447), (60, 468)))


def lb_status():
    """Look A's boot code's lb_status (m4/look_a.json, the same for every layout): vk_padhook waits for it to reach 2."""
    man = json.load(open(os.path.join(HERE, "m4", "look_a.json")))
    got = {int(b["symbols"]["lb_status"], 16) for b in man["boot"].values()}
    assert len(got) == 1, f"lb_status differs between layouts: {sorted(map(hex, got))}"
    return got.pop()


DELAY_SLOT = 0x28156AF4                 # stage_look.DELAY_SLOT: Look A's boot code's delay word (lb_delay | 1) in an image


def lbs_of(rd):
    """vk_lbs for an image (rd(va, n) -> bytes): Look A's lb_status when the image carries Look A's boot code (its delay
    word at DELAY_SLOT is one of look_a.json's lb_delay | 1), else 0: the padlock's step then waits for nothing (review
    4: in a build without Look A, 0x29F60F58 is nobody's RAM)."""
    man = json.load(open(os.path.join(HERE, "m4", "look_a.json")))
    word = struct.unpack("<I", rd(DELAY_SLOT, 4))[0]
    for b in man["boot"].values():
        if word == int(b["symbols"]["lb_delay"], 16) | 1:
            return int(b["symbols"]["lb_status"], 16)
    return 0
NPARAM = 8

KEY_TABLE, KEY_CODE = 0x280B0148, 12
KEY_WORD = KEY_TABLE + 4 * (KEY_CODE - 2)               # 0x280b0170
KEY_WORD3 = KEY_TABLE + 4 * (14 - 2)                    # 0x280b0178: code 14, knob 3 (step 2's Version knob)
KEY_STOCK, KEY_DONE = 0x280B01A3, 0x280B0021
REDRAW, REDRAW_STOCK = 0x280ADCA8, bytes.fromhex("2de9f04f")    # the panel's redraw: its push.w {r4-r11, lr}
SLOT_BL, VISIBLE = 0x280AE0F4, 0x280CDE7C               # the page draw's bl VISIBLE(slot, 0) of an empty slot
TURN, SEL_STORE = 0x280AB060, 0x28105694
TEXT8, TEXT7, TEXT_RET = 0x280AD368, 0x280AD4C4, 0x280AD370
NAME, NAME_RET = 0x280AD3B4, 0x280AD37C
SEL_WORD = 0x281F2030
PANEL = 0x28185254
# the panel's message handler (0x280aeda0): class 5's table (codes 0x0a.., ldr.w pc, [r2, r3, lsl #2] at 0x280aefba);
# codes 0x0a and 0x0f (the type change's messages for a block) go to the case at 0x280af4b8 (P_PAGE 0, P_NOSLOT 20, the
# rebuild): both words -> vk_rst (the unit, 2026-12-21: a Version step from page 2 came back on page 1)
RST_TABLE = 0x280AEFC0
RST_WORDS = (RST_TABLE + 4 * (0x0A - 0x0A), RST_TABLE + 4 * (0x0F - 0x0A))
RST_CASE = 0x280AF4B8

# The trace ring (version_knob.s vk_tr): sdram-top between trace_send's log (ends 0x29f03610) and floor_sharc's
# control block (0x29f05000), which every v1 dump shows untouched (power-on noise, the same in each). Read it with the
# peek tool: 0x29f04000, 0x400 bytes.
TRACE, TR_N, TR_MAGIC = 0x29F04000, 63, 0x52544B56
TRACE_SIZE = 16 + 16 * TR_N
TRACE_DOC = """Header {'VKTR', count, 0, 0}; record k (k = 0, 1, ...) at 0x29f04010 + 16 * (k mod 63): {code | param << 8 |
k << 16, a, b, c}. Codes: 01 vk_keep entered (block, target preset id, selection word); 02 i read before (type,
value, get's result); 03 the type change returned (result, the descriptor's preset id right after); then the restore
now (base 0x10) and late (base 0x20): b+4 i read (type, value, result), b+5 i set (result, the saved value, stage:
1 not ready, 2 ctx not ok, 3 resolve failed, 4 set called), b+6 i read back (type, value, result), b+7 the number
settled (the adjust's result, the number after); 08 a late look from knob 1's draw (preset id drawn, looks so far,
the target); 0A the pending restore ended (0 all in place, 1 32 looks, v9.1: 2 another preset loaded, 3 the block
changed after its new type showed; nothing written); 0B a selection
store (block, path, pending). v7, the controller entries: 30 saved (rows kept, block, rows left out); 31 i left
out (controller, slot, the word); 36 a draw waited for the step's drop (draws, the row still there); 32 i re-created
(controller | slot << 8, the assignment's result, the row or 0); 34 i bounds sent (min, max as float bits, the row);
38 i a footswitch's Momentary type restored (controller, the type, the switch's type byte read back); 35 done
(entries, rows found); 39 p=reason refused (block, the first snapshot entry's slot, the target; v9 reasons: 1 the
keep off, 2 more than 8 rows, 3 a snapshot record without an entry for its row (v9.2: found by row among the list's
COUNT), 4 a Model outside 1..127, 5 the snapshot byte, 6 a keep still pending (states 1..3; any block's, any
entries: v9.3, v9.4), 7 (step 2) a
version some snapshot's Model number lacks (vk_vok: a browser card)); 3A i a
snapshot entry saved (slot, row, the playing snapshot); v9.2: 3C i snapshot values written or waited for in the
step's draw (slot, the row or -1, written | waiting << 8 | playing << 16), 3E i the same in a later draw (an entry
appended late), 3B i v9.3: the stock's 0x280d9c34 called for a re-made row still without its entry after 4 draws
(slot, row, result), 3F i the re-check (reads only) found records not the saved value (the mask); 3D the
snapshot values all in place (draws
including the step's, entries, block); 37 gave up (1 more than 8 rows, 2 another preset or the block not of the
target type, 3 the late restore ran out of looks without the new type, 4 the block's rows still there after 16
draws, 5 the type change failed, 6 a snapshot entry not in its records after 4 draws, 7 the block changed after its
new type showed; then the entries, the block). Two knobs, step 2 (2026-12-21): 41 a page reset seen under a mark (the
message's code, the page found, the mark's page | its draws << 8); 42 the page put back (the page now, the code, all
steps | all resets seen << 16, since the module started); 43
the notice (who lacks the version: bits 0..7 snapshots 1..8, 0x100 / 0x200 EXP 1 / 2, 0x400 a footswitch, 0x8000 no
DSP room; the version)."""


def decode_trace(b):
    """The ring's bytes (TRACE_SIZE from TRACE) -> [(k, code, param, a, b, c)] oldest first; [] without the magic."""
    magic, count = struct.unpack_from("<2I", b, 0)
    if magic != TR_MAGIC:
        return []
    out = []
    for k in range(max(0, count - TR_N), count):
        w0, a, b_, c = struct.unpack_from("<4I", b, 16 + 16 * (k % TR_N))
        out.append((k, w0 & 0xFF, (w0 >> 8) & 0xFF, a, b_, c))
    return out

STOCK = {
    KEY_WORD: struct.pack("<6I", *([KEY_STOCK] * 6)),
    0x280B0136: bytes.fromhex("6278931e0f2b3ff670af01a151f823f0"),
    0x280B01A2: bytes.fromhex("a2f10c0b05eb0b0292f88010"),
    0x280B0020: bytes.fromhex("67b0bde8f08f"),
    0x280B0B00: bytes.fromhex("002182f8801063782b4483f87c10"),
    TURN: bytes.fromhex("2de9f04304469db0"),                         # push.w {r4-r9, lr}; mov r4, r0; sub sp, #0x74
    0x280AE8FE: bytes.fromhex("3a462846fcf7adfb"),                   # the plain turn (r3 0)
    0x280AE8CA: bytes.fromhex("6178284601233a46"),                   # press-and-turn (r3 1)
    SEL_STORE: bytes.fromhex("38b50c4605460ff0bff941f01bff"),
    0x281056A2: bytes.fromhex("054bc3f8d85083f8dc40"),
    0x281056B8: struct.pack("<I", SEL_WORD - 0xD8),
    TEXT8: bytes.fromhex("4146204620f060fd"),                        # mov r1, r8; mov r0, r4; bl 0x280cde30
    0x280AD370: bytes.fromhex("2c992046"),                           # ldr r1, [sp, #0xb0]; mov r0, r4 (the slider)
    TEXT7: bytes.fromhex("3946204620f0b2fc"),                        # mov r1, r7; mov r0, r4; bl 0x280cde30
    0x280AD4CC: bytes.fromhex("50e7"),                               # b 0x280ad370
    0x280AD3B2: bytes.fromhex("5146204620f025fadfe7"),               # mov r1, sl; mov r0, r4; bl 0x280cd804; b 0x280ad37c
    0x280AD17C: bytes.fromhex("2de9f04fb5b01d468246"),
    0x280AE0F0: bytes.fromhex("d0d050461ff0c2fee7e7"),             # ...; mov r0, sl; bl 0x280cde7c; b 0x280ae0ca
    0x280AE054: bytes.fromhex("94f8629009eb4909"),                 # the loop's start: ldrb.w sb, [r4, #0x62]; ...
    0x280CDE7C: bytes.fromhex("052800d97047"),
    0x280CDE30: bytes.fromhex("052800d97047"),
    0x280ADCA8: bytes.fromhex("2de9f04f0446a9b00029"),
    0x28148A8C: bytes.fromhex("0123"),
    # the reset (vk_rst): class 5's dispatch, its table's two words, the case as vk_rst repeats it, the handler's head
    # and return, and the three calls the case makes
    0x280AEFA6: bytes.fromhex("3b78002b3ff416af6b790a3b1d2b3ff611af01a252f823f000bf"),
    RST_WORDS[0]: struct.pack("<I", RST_CASE | 1),
    RST_WORDS[1]: struct.pack("<I", RST_CASE | 1),
    RST_CASE: bytes.fromhex("ab68b3427ff48dac0024142387f86240c7f89c30dff7b4fc214620461ef0dcfadff7b4fc21463846fef7e2fb7ae4"),
    0x280AEDA0: bytes.fromhex("2de9f04f2ded028ba5b007460df11e00"),
    0x280AEDDC: bytes.fromhex("204625b0bdec028bbde8f08f"),
    0x2808EE38: bytes.fromhex("0148c7f0d1bc00bf"),
    0x280CDA90: bytes.fromhex("062800d97047"),
    # the notice: the title row's message (show, end, restore, its ticker), the 10 us timer's veneer, the DSP refusal's
    # literal (-306) and its use
    0x280CD194: bytes.fromhex("2de9f843234f244a244bdff89c80244e00250c4697f841101170814697f865201a7038462946c8f80050"),
    0x280CD1F2: bytes.fromhex("06f160000121c0f7daff494606f160004022c0f79cfefff7ccfc01212846bcf726ff084ba3fb0434e408013"
                              "4c8f80040bde8f883"),
    0x280CD240: bytes.fromhex("024b1b6803b97047fff738badc971b28"),
    0x280CC6BC: bytes.fromhex("194b1a4810b5012100241c60c1f772fd17480121c1f76efd16482146c1f76afd15480121c2f730f814482146"
                              "c2f72cf8134b1b7853b9134b1b787bb9"),
    0x280CC724: bytes.fromhex("dc971b28cc8a1b28fc8a1b282c8b1b28"),
    0x280CC74C: bytes.fromhex("044a13681bb1013b02d0136070477047fff7aebfdc971b28"),
    0x28156C78: bytes.fromhex("5ff800f0e18d0810"),
    0x2813EE38: struct.pack("<i", -306),
    0x2808EE44: bytes.fromhex("0148c7f0d7bd00bf"),                               # the joystick's stub: movs r3, #1 (or the filter's jump)
}
STOCK_OR_JUMP = {0x28148A8C}            # a stub another module may have turned into its jump (ldr.w pc, [pc])


def assemble(*, check=False, update_symbols=False, source=None):
    """Assemble in temporary files; validate the symbol map before publishing (as knob_lock / ir_filter). source: the .s
    text to assemble instead of the file (the tests' mutants): (code, syms), nothing written or compared."""
    with tempfile.TemporaryDirectory() as d:
        src, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
        with open(SRC, "rb") as f, open(src, "wb") as g:
            g.write(f.read() if source is None else source.encode("ascii"))
        zig = [sys.executable, "-m", "ziglang"]
        import zig_env
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", src, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        b = open(obj, "rb").read()
        code = open(binary, "rb").read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms, labels = {}, {}
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                labels[name] = val
                if name in SYMBOLS:
                    syms[name] = val
    syms = dict(sorted(syms.items()))
    check_adr(code, labels, open(SRC, "rb").read().decode("ascii") if source is None else source)
    if source is not None:
        return code, syms
    expected = json.load(open(SYMS)) if os.path.isfile(SYMS) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled version_knob symbols differ from the committed map; review before --update-symbols.")
    if check:
        if open(BIN, "rb").read() != code:
            raise ValueError("Assembled version_knob bytes differ from the committed binary.")
    else:
        open(BIN, "wb").write(code)
        if syms != expected:
            with open(SYMS, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def check_adr(code, labels, text):
    """v9: every `adr rN, label[ + k]` lands on its label. The assembler (zig cc 0.17.1) encodes an adr whose label is
    more than 4095 B away without a word (the v9 draft's vk_text wrote its text over vk_keep's code): checked here, in
    source order against the pc-relative adds / subs of the binary."""
    import re
    import capstone
    if "vk_code1" not in labels:                            # a source from before v9 (no code-end marks): not checked
        return
    want = []
    for line in text.splitlines():
        m = re.match(r"\s*(?:\d+:)?\s*adr(?:\.w)?\s+\w+,\s*([A-Za-z_]\w*)\s*(?:\+\s*(\d+))?\s*$", line.split("@")[0])
        if m:
            want.append(labels[m.group(1)] + int(m.group(2) or 0))
    from capstone import arm_const as ac
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    md.detail = True
    got = []
    spans = [(0, labels["vk_code1"]), (labels["vk_snapped"], labels["vk_code2"])]
    if "vk_padcode" in labels:                              # the padlock's part
        spans.append((labels["vk_padcode"], labels["vk_code3"]))
    if "vk_vcode" in labels:                                # the Version knob's part (step 2), last in the module
        spans.append((labels["vk_vcode"], labels["vk_code4"]))
    if "vk_ncode" in labels:                                # the notice
        spans.append((labels["vk_ncode"], labels["vk_ncode_end"]))
    for lo, hi in spans:                                    # the code (its pools and the data between not decoded)
        for i in md.disasm(code[lo:hi], lo):
            ops = i.operands
            if i.mnemonic.startswith("adr"):
                got.append(((i.address + 4) & ~3) + ops[-1].imm)
            elif i.mnemonic in ("addw", "subw") and len(ops) == 3 and ops[1].type == ac.ARM_OP_REG and \
                    ops[1].reg == ac.ARM_REG_PC:
                base = (i.address + 4) & ~3
                got.append(base - ops[2].imm if i.mnemonic == "subw" else base + ops[2].imm)
    off = re.search(r"\.equ BUF_OFF, (\d+)", text)
    if off:                                                 # vk_text's vk_buf: vk_ents + BUF_OFF (beyond adr's reach)
        assert labels["vk_buf"] - labels["vk_ents"] == int(off.group(1)), \
            f"BUF_OFF: set it to {labels['vk_buf'] - labels['vk_ents']} (vk_buf - vk_ents)"
    assert len(got) == len(want), f"adr: {len(got)} in the binary, {len(want)} in the source"
    bad = [(hex(g), hex(w)) for g, w in zip(got, want) if g != w]
    assert not bad, f"adr out of reach (got, meant): {bad}"


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def check_layout(code, syms):
    assert set(syms) == set(SYMBOLS), sorted(set(SYMBOLS) ^ set(syms))
    for k in ("vk_on", "vk_old", "vk_anc", "vk_selw"):
        assert syms[k] % 4 == 0, k
    assert syms["vk_old"] == syms["vk_on"] + 4 and syms["vk_anc"] == syms["vk_old"] + 4
    assert syms["vk_bound"] == syms["vk_anc"] + 12 and syms["vk_state"] == syms["vk_bound"] + 1
    assert syms["vk_path"] == syms["vk_bound"] + 2 and syms["vk_selw"] == syms["vk_bound"] + 4
    assert syms["vk_fld"] == syms["vk_selw"] + 4
    assert struct.unpack_from("<6H", code, syms["vk_pids"]) == PIDS + (0,), "vk_pids is not PIDS"
    assert syms["vk_padon"] == syms["vk_bound"] + 3
    assert struct.unpack_from("<10H", code, syms["vk_pad"]) == PAD, "vk_pad is not PAD"
    assert struct.unpack_from("<12I", code, syms["vk_sig"]) == tuple((y * 800 + x) * 2 for x, y in SIG), "vk_sig"
    assert syms["vk_lbs"] == syms["vk_opres"] + 4 and syms["vk_opres"] % 4 == 0
    assert syms["vk_on2"] % 4 == 0 and syms["vk_vb"] == syms["vk_on2"] + 4 and syms["vk_fld2"] == syms["vk_vb"] + 8
    assert struct.unpack_from("<12I", code, syms["vk_sig2"]) == tuple((y * 800 + x) * 2 for x, y in SIG2), "vk_sig2"
    assert [code[syms["vk_vnames"] + 8 * i:][:8].split(b"\0")[0] for i in range(3)] == [b"A2 Lite", b"Lite 16", b"Lite 14"]


def switch_words(c, syms):
    """The lock settings' words: each one's pack word value address and field (settings.py), as ir_filter's."""
    for s, on, fld in ((LOCK, "vk_on", "vk_fld"), (VLOCK, "vk_on2", "vk_fld2")):
        p = settings.registry(s.key)
        struct.pack_into("<I", c, syms[on], settings.RECORDS + settings.RECORD * p.word + settings.VALUE)
        struct.pack_into("<6B", c, syms[fld], p.lsb, (1 << p.width) - 1, s.default - s.min, s.min, s.max, s.default)


# The controller entries a version step keeps (vk_emask, bit c: controller c): EXP 1 and EXP 2 (bits 1, 2) and the
# twelve footswitches (controllers 6..17, bits 0x3ffc0). Env NAM_VERSION_KNOB_KEEP (a number, 0x.. or decimal) narrows
# it for a build: only bits of KEEP_ALL, 0 the part off. Never the snapshot controller (0x13).
KEEP_ALL = 0x3FFC6
KEEP_ENV = "NAM_VERSION_KNOB_KEEP"


def keep_mask(env=None):
    v = (os.environ if env is None else env).get(KEEP_ENV, "")
    mask = int(v, 0) if v.strip() else KEEP_ALL
    assert mask & ~KEEP_ALL == 0, f"version knob: {KEEP_ENV}={v}: only bits of {KEEP_ALL:#x} (EXP 1/2, footswitches)"
    return mask


def build(anc, old, code=None, syms=None, mask=None, ret4=0, sb=0, lbs=None):
    """The module's bytes with its words written: anc the folder's NAM A2 Lite / Lite 16 / Lite 14 items (0: none), old
    the amp list's old assign target, mask vk_emask (None: keep_mask()), ret4 vk_ret4 (the amp list's D_RET4: Browsing's
    call of the assign stub, 0 none), sb vk_sb (store_sb_of(the image's rd): the Lite store's
    state block; 0 none), lbs vk_lbs (None: Look A's lb_status; apply_e0 passes lbs_of(the image's rd)). -> (code, syms)."""
    if code is None:
        code, syms = load()
    check_layout(code, syms)
    assert len(anc) == 3 and old & 1
    c = bytearray(code)
    switch_words(c, syms)
    struct.pack_into("<I", c, syms["vk_emask"], keep_mask() if mask is None else mask)
    struct.pack_into("<I", c, syms["vk_ret4"], ret4)
    struct.pack_into("<I", c, syms["vk_old"], old)
    struct.pack_into("<3I", c, syms["vk_anc"], *anc)
    struct.pack_into("<I", c, syms["vk_lbs"], lb_status() if lbs is None else lbs)
    struct.pack_into("<I", c, syms["vk_sb"], sb)
    return bytes(c), syms


def module_base(rd):
    """-> the base of this commit's module in an image (rd(va, n) -> bytes), from the release table's word for code 12
    (vk_key) and the module's code up to its data (vk_on); None when the image has none or another version."""
    code, syms = load()
    word = struct.unpack("<I", rd(KEY_WORD, 4))[0]
    base = (word & ~1) - syms["vk_key"]
    try:
        same = rd(base, syms["vk_on"]) == code[:syms["vk_on"]]
    except Exception:
        return None
    return base if same else None


# The lite IR / NAM filter's earlier builds an installed image may carry: (md5 of its code up to if_on, if_step, if_on,
# if_sb). 389b74a (804 B, before the 2026-12-21 version rule; the Floor's installed SMNLFIV-keep 9fda59e2 has it).
LITE_FILTERS_BEFORE = (("eeadc131852b84fd5b43410c91320271", 102, 628, 672),)


def store_sb_of(rd):
    """vk_sb for an image (rd(va, n) -> bytes): the Lite store's state block when the image carries ir_filter's lite
    variant, this commit's or an earlier one (LITE_FILTERS_BEFORE): its step veneer 0x2814ae30 jumps to the module's
    if_step, the module's code is the filter's, its if_sb nam_store.SB; else 0 (every version offered). Read from the
    image itself, not from the environment: build_floor2 drops NAM_STORE_LITE before this stage runs, and the live
    tool patches an image."""
    import hashlib
    import ir_filter as IFL
    import nam_store as NS
    if rd(IFL.WINDOW, 4) != bytes.fromhex("dff800f0"):
        return 0
    target = struct.unpack("<I", rd(IFL.WINDOW + 4, 4))[0] & ~1
    code, syms = IFL.load(lite=True)
    known = ((hashlib.md5(code[:syms["if_on"]]).hexdigest(), syms["if_step"], syms["if_on"], syms["if_sb"]),)
    for md5, step, on, sb in known + LITE_FILTERS_BEFORE:
        try:
            if hashlib.md5(rd(target - step, on)).hexdigest() != md5:
                continue
        except Exception:
            continue
        word = struct.unpack("<I", rd(target - step + sb, 4))[0]
        return word if word == NS.SB else 0
    return 0


def tramp(target):
    return bytes.fromhex("dff800f0") + struct.pack("<I", target | 1)


def bl(at, target):
    """The Thumb-2 bl at `at` to `target`."""
    off = (target & ~1) - (at + 4)
    assert -(1 << 24) <= off < (1 << 24) and off % 2 == 0, f"bl {at:#x} -> {target:#x} out of reach"
    s = (off >> 24) & 1
    i1, i2 = (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = (1 - i1) ^ s, (1 - i2) ^ s
    h1 = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF)
    h2 = 0xD000 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return struct.pack("<HH", h1, h2)


def bw(at, target):
    """The Thumb-2 b.w at `at` to `target`: the bl's, its link bit clear and bit 12 as a b.w has it."""
    h1, h2 = struct.unpack("<HH", bl(at, target))
    return struct.pack("<HH", h1, h2 & ~0x4000)


def site_patches(base, syms):
    """{address: bytes} of the code patches (the al_data word is apart: amp_words), the module at `base`."""
    assert base % 4 == 0
    return {
        KEY_WORD: struct.pack("<I", (base + syms["vk_key"]) | 1),
        KEY_WORD3: struct.pack("<I", (base + syms["vk_key3"]) | 1),
        SLOT_BL: bl(SLOT_BL, base + syms["vk_slot"]),
        REDRAW: bw(REDRAW, base + syms["vk_redraw"]),
        TURN: tramp(base + syms["vk_turn"]),
        SEL_STORE: tramp(base + syms["vk_sel"]),
        TEXT8: tramp(base + syms["vk_text8"]),
        TEXT7: tramp(base + syms["vk_text7"]),
        **{w: struct.pack("<I", (base + syms["vk_rst"]) | 1) for w in RST_WORDS},
    }


WINDOWS = ((TURN, 8), (SEL_STORE, 10), (TEXT8, 8), (TEXT7, 8), (SLOT_BL, 4), (REDRAW, 4))


def branch_targets(rd, lo=0x28000000, hi=0x28156D20):
    """Every Thumb branch / bl / cbz target in Entry 0's segment 2 (rd(va, n) reads it)."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    md.skipdata = True
    out = set()
    for i in md.disasm(rd(lo, hi - lo), lo):
        if i.mnemonic.startswith(("b", "cb")) and i.op_str.startswith("#"):
            out.add(int(i.op_str[1:], 16))
    return out


def check_windows(rd):
    """Assert no branch lands inside a window (its first byte excepted) and no Thumb word names one. Needs capstone."""
    targets = branch_targets(rd)
    words = set(struct.unpack("<%dI" % (0x156D20 // 4), rd(0x28000000, 0x156D20)))
    for va, n in WINDOWS:
        inside = {t for t in targets if va < t < va + n} | {w & ~1 for w in words if va < (w & ~1) < va + n and w & 1}
        assert not inside, f"version knob: a branch or table goes into the window {va:#x}: {sorted(map(hex, inside))}"
    return True


def amp_list_of(im):
    """The amp list in a built image: (its base, its syms, al_data's address, NAMES address)."""
    import amp_list as AL
    code, syms = AL.load()
    tr = im.rd(AL.ASSIGN_STUB, 8)
    assert tr[:4] == AL.TRAMP, "version knob: no amp list in this image (NAM_AMP_LIST=1 first)"
    base = (im.u32(AL.ASSIGN_WORD) & ~1) - syms["al_assign"]
    assert im.rd(base, syms["al_data"]) == code[:syms["al_data"]], "version knob: the amp list's code is not as built"
    names = im.u32(base + syms["al_data"] + AL.D["NAMES"])       # (the build's word: AL.NAMES_AT)
    return base, syms, base + syms["al_data"], names


def place(im, size):
    """The module's address: HOME, once HOME..HOME_END is checked to hold the stock DSP-program copy. -> address."""
    import hashlib
    assert size <= HOME_END - HOME, f"version knob: {size} B, room {HOME_END - HOME}"
    if hashlib.md5(im.rd(HOME, HOME_END - HOME)).hexdigest() != HOME_MD5:
        raise SystemExit(f"version knob: {HOME:#x}..{HOME_END:#x}, the module's home, no longer holds the stock bytes: "
                         "something else in this build is there")
    return HOME


def check_params(e4):
    """Entry 4 (the model database): NAM A2 Lite, NAM Lite 16 and NAM Lite 14 have the same 8 parameters in the same
    order (vk_keep writes parameter i back as parameter i). -> their names."""
    import stage_main as sm
    info = sm.pa.parse_entry3_full(e4)
    names = {}
    for m in ("HD2_AmpNAMLite", "HD2_AmpNAMLite16", "HD2_AmpNAMLite14"):
        mod = sm.pa.find_model(info, m)
        names[m] = [(p["name"], p["type"]) for p in mod["params"]]
    first = names["HD2_AmpNAMLite"]
    assert len(first) == NPARAM and all(v == first for v in names.values()), f"version knob: the parameters differ {names}"
    for m in names:                                     # the Model (Index, an int stored as its float's bits): 1..128,
        p0 = sm.pa.find_model(info, m)["params"][0]     # vk_set's guard (MODEL_MIN..MODEL_MAX, 128 left out) inside it
        lo, hi = (struct.unpack("<I", struct.pack("<f", p0[k]))[0] for k in ("min", "max"))
        assert (p0["name"], p0["type"], lo, hi) == ("Index", 2, 1, 128), f"version knob: {m}'s Model range {lo}..{hi}"
    return [n for n, _ in first]


def apply_e0(e0, e4=None, sb=None):
    """Entry 0 -> (Entry 0 with the version knob, info, log)."""
    import stage_main as sm
    import amp_list as AL
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import l6ia
    im = sm.Image(e0)
    for va, want in STOCK.items():
        got = im.rd(va, len(want))
        if va in STOCK_OR_JUMP and got != want:
            assert im.rd(va, 4) == AL.TRAMP, f"version knob: {va:#x} is neither stock nor a jump: {got.hex()}"
            continue
        assert got == want, f"version knob: {va:#x} is not stock: {got.hex()}"
    try:
        import capstone  # noqa: F401
        check_windows(im.rd)
    except ImportError:
        pass
    al_base, al_syms, al_data, names = amp_list_of(im)
    anc = struct.unpack("<4I", im.rd(al_data + AL.D["ANC"], 16))
    arr, _, items_in = AL.folder(im)
    by = {a: p for a, _, p in items_in}
    assert [by[a] for a in anc] == list(AL.ANCHOR_PIDS), "version knob: the amp list's anchors are not the folder's"
    old_word = al_data + AL.D["OLDASSIGN"]
    old = im.u32(old_word)
    ret4 = im.u32(al_data + AL.D["RET4"])
    code, syms = load()
    base = place(im, len(code))
    mod, syms = build(anc[:3], old, code, syms, ret4=ret4, sb=store_sb_of(im.rd) if sb is None else sb,
                      lbs=lbs_of(im.rd))
    patches = {base: mod, **site_patches(base, syms), old_word: struct.pack("<I", (base + syms["vk_assign"]) | 1)}
    for va, b in patches.items():
        im.wr(va, b)
    log = [f"Version knob: module {len(code)} B at {base:#x} (segment 2's DSP-program copy, {HOME:#x}..{HOME_END:#x}; "
           f"Browsing's pick {ret4:#x}); release table "
           f"{KEY_WORD:#x} -> vk_key, {KEY_WORD3:#x} -> vk_key3, turn {TURN:#x}, selection store {SEL_STORE:#x}, value "
           f"text {TEXT8:#x} / {TEXT7:#x}, the page draw's empty slot {SLOT_BL:#x} -> bl vk_slot, the redraw {REDRAW:#x} -> b.w vk_redraw"
           f"; al_data old assign {old_word:#x}: {old:#x} -> vk_assign; lock settings "
           f"{LOCK.key} (vid {settings.vid(LOCK.key):#x}), {VLOCK.key} (vid {settings.vid(VLOCK.key):#x}); entries kept "
           f"across a version step: controllers "
           f"{struct.unpack_from('<I', mod, syms['vk_emask'])[0]:#x} ({KEEP_ENV}); vk_sb "
           f"{struct.unpack_from('<I', mod, syms['vk_sb'])[0]:#x} (the Lite store's state block, 0 none)"]
    if e4 is not None:
        log.append(f"Version knob: NAM A2 Lite / Lite 16 / Lite 14 parameters {check_params(e4)}")
    out = l6ia.fix_internal_crcs(bytes(im.b))
    return out, dict(base=base, patches=patches, anc=anc[:3], old=old, ret4=ret4), log


def verify_e0(new, old, info):
    """Every changed byte of Entry 0 is the module or one of its patches; the layout as before."""
    import stage_main as sm
    a, b = sm.Image(new), sm.Image(old)
    for va, p in info["patches"].items():
        assert a.rd(va, len(p)) == p, f"version knob: the patch at {va:#x}"
    assert len(new) == len(old) and a.segs == b.segs, "version knob: Entry 0's layout changed"
    changed = 0
    for _, p, n, d, _ in a.segs:
        for i in range(n):
            if a.b[p + i] != b.b[p + i]:
                va = d + i
                assert any(pva <= va < pva + len(pb) for pva, pb in info["patches"].items()), f"version knob: {va:#x}"
                changed += 1
    return f"version knob read back: {changed} bytes changed in Entry 0's segments, all in the module and its patches"


def apply_l6ia(src, dst, sb=None):
    """A built L6IA (with the amp list) -> the same with the version knob (only Entry 0 changes, as the amp list's
    step). -> log lines."""
    import stage_main as sm
    pa, l6ia = sm.pa, sm.l6ia
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new, info, log = apply_e0(e0, pa.get_entry_swapped(data, sm.E_DB), sb=sb)
    log.append(verify_e0(new, e0, info))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for k in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k), f"version knob: Entry {k} changed"
    open(dst, "wb").write(img)
    return log


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"{len(code)} bytes; {syms}")
    elif sys.argv[1:2] == ["--l6ia"] and len(sys.argv) in (4, 6) and sys.argv[4:5] in ([], ["--sb"]):
        print("\n".join(apply_l6ia(sys.argv[2], sys.argv[3], int(sys.argv[5], 0) if len(sys.argv) == 6 else None)))
    else:
        sys.exit(__doc__)
