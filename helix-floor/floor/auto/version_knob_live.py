"""RAM trial of the version knob module (version_knob.s, as committed) on a Floor that runs a version knob image
(the v2 test image, or the v6 one: SMNLFIV + NAM_VIOLET + NAM_VERSION_KNOB, its module in the tables' hole; IMAGE_SYMS
names both, and the plan finds which from the image's own hook words). Nothing is installed:
A RESTART UNDOES ALL OF IT (the hook words come back from the image, the SDRAM copy is never run again). Dry run by
default: without --go it opens no connection and prints the reads it would make and the writes it would do.

  version_knob_live.py plan  IMAGE.hxf          (default) the plan for this image, no connection
  version_knob_live.py state IMAGE.hxf --go     the reads only: the hook words, the trial's range, the trace ring
  version_knob_live.py on    IMAGE.hxf --go [--emask MASK]   the reads, then the module (bulk) and the hook words,
                                                one at a time; MASK the v7 controllers kept (bit c: controller c;
                                                default a v7 image's own, else 0x6 = EXP 1 + EXP 2; 0x7fffe
                                                every one but the snapshots; 0 the v7 part off)
  version_knob_live.py off   IMAGE.hxf --go     the hook words as the image has them (the module's bytes stay)
  version_knob_live.py trace IMAGE.hxf --go     read the trace ring (0x29f04000, 1 KB) and decode it
  (any command) --sb SB                         vk_sb for the trial (nam_store.SB or 0) instead of the image's (the
                                                plan prints both)

IMAGE.hxf is the image on the unit (its .live.json beside it, or HX_LIVE_JSON). Its module is found from its own hook
words (the release table word is its vk_key | 1) and checked against V2_SYMS (the symbol map that image was built
with, commit e844ff8): every hook word, the module's size, its words.

Where it goes: the module at TBASE (0x28064000, 16 KB reserved to 0x28068000), in the unused copy of the DSP program in
SDRAM (FIRMWARE_MAP e2-copy): above amp_list_live's range (0x28060000..0x28063800), below the bridge port
(0x28078000), clear of the NAM tables (0x28001000..0x28010a68). Every Floor dump of 2026-12-18 (v1 G1, v2 P1..P3)
holds the image's own bytes in its first 4 KB (the rest is not checked against them): nothing writes those at run
time. floor_peek can read it back (the build's place,
local SRAM 0x1001...., it cannot). The trace ring stays where the module writes it (version_knob.TRACE, 0x29f04000,
1 KB; never written before the first trial: power-on noise; after one, its magic 'VKTR').

The trial module carries its own state (Locked / Amp / Version, the drawn mark, the number memory, the pending
restore); it is built with the image module's words (vk_on: the lock setting's pack word in the settings table,
vk_fld, vk_anc: the folder's five items (three in an older module), vk_old: the amp list's old assign target), each read from the image (the
lock's words as the image has them: the v6 image keeps it at pack word 58 bit 6, the v7 registry at 59 bit 11), and
vk_emask the image module's (a v7 image) or 0x6 (EXP 1 + EXP 2), unless --emask.

What it changes: six hook words, each an aligned word (patch_atomic): the release table word for code 12
(0x280b0170) and the second word of each of the five `ldr.w pc, [pc]` jumps the image put at 0x280ab060 (turn),
0x28105694 (selection store), 0x280ad368 / 0x280ad4c4 (value text) and 0x280ad3b4 (name). Order on: the selection
store, the three draw windows, the press, the turn last (until it moves, the image's own turn runs, and its door
needs its own draw's mark, which no longer comes: a turn steps nothing); off: the other way round. A module with
vk_logset (the v4 / v5 trials) adds a seventh: 0x28120ea4's push.w -> b.w vk_logset (T 30 / T 31 on every stock
store, a knob turned by hand included), first on, last off. The build's module (v6 on) has no log.

NOT trialled (stays the image's): the amp list's al_data old-assign word (0x1001dcf0, local SRAM, which floor_poke
cannot reach), so a block-type card from the browser still goes through the image's module (its v2 keep). Nothing else
differs between the v2 image and a later one (Entry 0: the module, that word and the six words; the single bytes at
0x280e9990 / 0x280ebc74 that differ between dumps are run-time data: every image has 0x3c / 0x3c there).

Two knobs, step 1 (a module without vk_name): the name word stays the image's (its module's late restore for the
cards runs there; with its press hook moved it never shows "Version"), so five hook words move, not six. The trial's
lock reads the image's lock word with this build's default (Off: unlocked), as a new image would. The padlock
(2026-12-22, savedadodo's way in his PR 106): the build turns the paint task's call of the frame present (0x28089f56)
into a bl vk_frame; that halfword pair is not one aligned word, so the trial takes the present trampoline's literal
0x28156874 instead (the run-time value, Look A's present as a rule), puts what it found into the trial module's
vk_pnext before the module goes in, and moves the literal last; `off` puts it back first. Look A's boot code must be
done with that literal (its check 8 wants local code there): the reads want its lb_status at 2 or more. A padlock drawn
at `off` stays on the screen until the panel is drawn again. Over an image that has the static hook both steps run, the
image's first: the trial's has the last word in every frame.

The Version rule (2026-12-22, over PR 107) reads the name cache's places mask. An image with an earlier store has no
mask, so over it (the installed SMNLFIV-keep) the trial runs with vk_sb 0: every version offered, no notice of a
missing version. The rule itself needs the new image; the emulator runs it.

Two knobs, step 2 (a module with vk_key3 / vk_slot): two more hook words, both aligned words the image has stock (a
step 1 or v9 image): the release table word for code 14 (0x280b0178, knob 3's release; stock 0x280b01a3) -> the
trial's vk_key3, and the page draw's bl 0x280cde7c at 0x280ae0f4 (an empty slot hidden) -> a bl to the trial's
vk_slot (the trial's range is in a bl's reach); review 8: the panel redraw's first instruction (0x280adca8, 4
bytes, aligned) -> a b.w to the trial's vk_redraw. On: after the value text words, before the presses; off: the other way
round. The Version lock reads pack word 62 bit 0 (this build's registry; an image without the setting has the word
without the field: the default, On: locked). The Version knob's padlock comes from the same vk_frame step.

Untestable this way: a block-type card from the browser with the new keep (above); the module at the build's place
(local SRAM) and the build's own checks there (the image's read-back covers them); a version step during the boot or
across a restart (the trial is gone then); the settings row (unchanged since v2: the trial reads the same lock word).

Reads first (floor_peek): the words as the image has them (clean) or as this trial writes them (on); an earlier
trial's (pointing into the trial's range, the v5 store log included) or half of each: `on` refuses, `off` puts back
this trial's and any earlier trial's (the store's word last), and leaves a word that is none of these. The trial
range as the image has it, or this trial's module left there or an earlier one's (LEFT: v3, v4, v5); the trace ring
never written or the ring's magic; the home view shown (0x2818c21c = 1), no knob pressed (the panel's armed bytes
0x281852d4..db) and no key held (0x281852e4).

A failed read-back stops at once: after the module's, no hook has moved (the bytes there are unused); after a hook
word's, the hooks before it point at the trial, the rest at the image (`off` puts them all back, or a restart).
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import version_knob as vk  # noqa: E402

TBASE, TEND = 0x28064000, 0x28068000            # the trial's module (e2-copy; amp_list_live uses 0x28060000..0x28063800;
#                                                 v7.3: 8 KB, the module is 4232 B; v9 5316 B; the notice makes it
#                                                 10,040 B, knob 1's "Model/Version" 12.5 KB: 16 KB; the copy is unclaimed to
#                                                 0x28078000)
HOME_VIEW = 0x2818C21C
V2_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 336, "vk_text7": 340, "vk_name": 460,
           "vk_on": 1996, "vk_old": 2000, "vk_anc": 2004, "vk_fld": 2024, "vk_buf": 2116}
V6_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 478,
           "vk_on": 2896, "vk_old": 2900, "vk_anc": 2904, "vk_fld": 2924, "vk_buf": 3112}
# v7.2, the build's module from the test build of 2026-12-19 on (the keep in the image, vk_emask its own)
V7_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 478,
           "vk_on": 3708, "vk_old": 3712, "vk_anc": 3716, "vk_fld": 3736, "vk_buf": 4060, "vk_emask": 3920}
# The image modules the trial runs over: (what, its symbol map). The v6 image (commit 8db891d, md5 a73c417e...) is the
# one on the Floor from 2026-12-18; the v7 image (v7.2 in the build) the contributors' test build.
# v7.3: its home in segment 2 (version_knob.HOME), 8 entries, vk_ret4 (Browsing's pick)
V73_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 478,
            "vk_on": 3716, "vk_old": 3720, "vk_anc": 3724, "vk_fld": 3744, "vk_buf": 4200, "vk_emask": 3932,
            "vk_ret4": 3928}
# v8: the guard (a version turn refused on a block with a snapshot entry, "SNAP " in the value text)
V8_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 486,
           "vk_on": 3832, "vk_old": 3836, "vk_anc": 3840, "vk_fld": 3860, "vk_buf": 4328, "vk_emask": 4060,
           "vk_ret4": 4056}
# v9: the snapshot keep (each snapshot's values written back into the UI's snapshot records after the re-create)
V9_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 494, "vk_on": 3940,
           "vk_old": 3944, "vk_anc": 3948, "vk_fld": 3968, "vk_buf": 5292, "vk_emask": 4164, "vk_ret4": 4160}
V91_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 494, "vk_on": 4088,
            "vk_old": 4092, "vk_anc": 4096, "vk_fld": 4116, "vk_buf": 5484, "vk_emask": 4320, "vk_ret4": 4316}
V92_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 494, "vk_on": 4184,
            "vk_old": 4188, "vk_anc": 4192, "vk_fld": 4212, "vk_buf": 5724, "vk_emask": 4416, "vk_ret4": 4412}
V93_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 494, "vk_on": 4200,
            "vk_old": 4204, "vk_anc": 4208, "vk_fld": 4228, "vk_buf": 5952, "vk_emask": 4432, "vk_ret4": 4428}
V94_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 494, "vk_on": 4192,
            "vk_old": 4196, "vk_anc": 4200, "vk_fld": 4220, "vk_buf": 5920, "vk_emask": 4424, "vk_ret4": 4420}
DELAY_SLOT = 0x28156AF4                 # Look A's boot code's delay word in the image (stage_look.DELAY_SLOT): lb_delay | 1
DELAY_STOCK = 0x1008971D                # stage_look.DELAY_STOCK: an image without Look A
PRESENT_STOCK = 0x100032F9              # the present trampoline's literal in every image (Look A changes it at run time)


def local_code(w):
    """A Thumb code pointer into local SRAM: the stock's frame present or Look A's."""
    return w & 1 == 1 and 0x10000000 <= w < 0x10100000


def look_status(word):
    """Look A's boot code's lb_status for an image whose delay word is `word` (m4/look_a.json's lb_delay | 1), or None:
    no Look A boot code this build knows."""
    man = json.load(open(os.path.join(os.path.dirname(HERE), "m4", "look_a.json")))
    for b in man["boot"].values():
        if word == int(b["symbols"]["lb_delay"], 16) | 1:
            return int(b["symbols"]["lb_status"], 16)
    return None


# two knobs, step 1: the Model lock and the padlock (no name hook, no text buffer: "size" is the module's length)
V10_SYMS = {"vk_key": 0, "vk_turn": 132, "vk_sel": 194, "vk_text8": 260, "vk_text7": 264, "vk_on": 3576, "vk_old": 3580, "vk_anc": 3584, "vk_fld": 3604, "vk_emask": 3748, "vk_ret4": 3744,
            "size": 5352}
# two knobs, step 2: the Version knob (knob 3 on page 2: vk_key3 on the release table, vk_slot on the page draw's bl)
V11_SYMS = {"vk_key": 0, "vk_turn": 128, "vk_sel": 196, "vk_text8": 294, "vk_text7": 298, "vk_on": 4032, "vk_old": 4036, "vk_anc": 4040, "vk_fld": 4060, "vk_emask": 4252, "vk_ret4": 4248, "vk_key3": 7522, "vk_slot": 7276, "vk_rst": 6278, "vk_redraw": 8260, "size": 8580}
V12_SYMS = {"vk_key": 0, "vk_turn": 128, "vk_sel": 196, "vk_text8": 294, "vk_text7": 298, "vk_on": 4032, "vk_old": 4036, "vk_anc": 4040, "vk_fld": 4060, "vk_emask": 4252, "vk_ret4": 4248, "vk_key3": 7538, "vk_slot": 7292, "vk_rst": 6294, "vk_redraw": 8292, "size": 8628}
V13_SYMS = {"vk_key": 0, "vk_turn": 120, "vk_sel": 188, "vk_text8": 286, "vk_text7": 290, "vk_on": 4024, "vk_old": 4028, "vk_anc": 4032, "vk_fld": 4052, "vk_emask": 4244, "vk_ret4": 4240, "vk_key3": 7530, "vk_slot": 7284, "vk_rst": 6286, "vk_redraw": 8276, "size": 8612}
V14_SYMS = {"vk_key": 0, "vk_turn": 120, "vk_sel": 188, "vk_text8": 290, "vk_text7": 294, "vk_on": 4028, "vk_old": 4032, "vk_anc": 4036, "vk_fld": 4056, "vk_emask": 4256, "vk_ret4": 4252, "vk_key3": 7732, "vk_slot": 7352, "vk_rst": 6298, "vk_redraw": 8512, "size": 8900}
V15_SYMS = {"vk_key": 0, "vk_turn": 120, "vk_sel": 188, "vk_text8": 290, "vk_text7": 294, "vk_on": 4112, "vk_old": 4116, "vk_anc": 4120, "vk_fld": 4140, "vk_emask": 4340, "vk_ret4": 4336, "vk_key3": 7816, "vk_slot": 7436, "vk_rst": 6382, "vk_redraw": 8596, "size": 8984}
V16_SYMS = {"vk_key": 0, "vk_turn": 130, "vk_sel": 198, "vk_text8": 300, "vk_text7": 304, "vk_on": 4144, "vk_old": 4148, "vk_anc": 4152, "vk_fld": 4180, "vk_emask": 4400, "vk_ret4": 4388, "vk_key3": 8458, "vk_slot": 8076, "vk_rst": 6522, "vk_redraw": 9296, "vk_adj": 9704, "vk_tick": 11536, "size": 12788}
IMAGE_SYMS = (("v2 (commit e844ff8)", V2_SYMS), ("v6 (commit 8db891d)", V6_SYMS), ("v7 (v7.2 in the build)", V7_SYMS),
              ("v7.3 (segment 2)", V73_SYMS), ("v8 (the snapshot guard)", V8_SYMS), ("v9 (the snapshot keep)", V9_SYMS),
              ("v9.1 (the keep in the step's draw)", V91_SYMS), ("v9.2 (entries found by row)", V92_SYMS),
              ("v9.3 (review 3)", V93_SYMS),
              ("v9.4 (review 4)", V94_SYMS),
              ("two knobs, step 1 (the Model lock)", V10_SYMS), ("two knobs over PR 107 (df86b62)", V11_SYMS),
              ("two knobs, step 2 (the Version knob)", V12_SYMS),
              ("two knobs, a press may slip two detents", V13_SYMS),
              ("two knobs, one twist one step", V14_SYMS),
              ("two knobs, a late type's values kept, number 128", V15_SYMS),
              ("two knobs, A2 Full on the Version knob", V16_SYMS))
V2_SIZE = V2_SYMS["vk_buf"] + 32                # 2148 B
# The tick's word is read when the knob panel is shown: a new one counts from the next show, and after `off` the panel still calls
# the trial's vk_tick until then. Leave Home and come back before other code goes into the trial's range.
# The hooks in the order `on` moves them (`off`: reversed): (what, the word's address, the symbol it names, its form:
# "tramp" the literal of an `ldr.w pc, [pc]` the image put there, "word" a table word, "bl" a bl, "bw" a b.w at that address)
HOOKS = (("selection store", vk.SEL_STORE + 4, "vk_sel", "tramp"), ("value text (r8)", vk.TEXT8 + 4, "vk_text8", "tramp"),
         ("value text (r7)", vk.TEXT7 + 4, "vk_text7", "tramp"), ("name", vk.NAME + 4, "vk_name", "tramp"),
         ("empty slot (page draw)", vk.SLOT_BL, "vk_slot", "bl"),
         ("panel redraw", vk.REDRAW, "vk_redraw", "bw"),
         ("press (release table, code 14)", vk.KEY_WORD3, "vk_key3", "word"),
         ("press (release table, code 12)", vk.KEY_WORD, "vk_key", "word"),
         ("page reset (class 5 code 0x0a)", vk.RST_WORDS[0], "vk_rst", "word"),
         ("page reset (class 5 code 0x0f)", vk.RST_WORDS[1], "vk_rst", "word"),
         ("the knob panel's tick", vk.TICK_WORD, "vk_tick", "word"),
         ("the turn's adjust (Auto)", vk.TURN_ADJ, "vk_adj", "bl"), ("turn", vk.TURN + 4, "vk_turn", "tramp"))
# a hook's word as the stock has it, for the hooks an older image's module has not (step 2's)
STOCK_WORDS = {vk.KEY_WORD3: struct.pack("<I", vk.KEY_STOCK), vk.SLOT_BL: vk.bl(vk.SLOT_BL, vk.VISIBLE),
               vk.REDRAW: vk.REDRAW_STOCK, vk.TURN_ADJ: vk.bl(vk.TURN_ADJ, vk.ADJUST),
               vk.TICK_WORD: struct.pack("<I", vk.TICK_STOCK | 1),
               **{w: struct.pack("<I", vk.RST_CASE | 1) for w in vk.RST_WORDS}}


def hook_word(form, a, target):
    """The word a hook of that form at `a` holds when it goes to `target`."""
    return vk.bl(a, target) if form == "bl" else vk.bw(a, target) if form == "bw" else struct.pack("<I", target | 1)
# v4: the stock store's first word (its push.w {r4-r9, lr}) -> b.w vk_logset, which logs T 30 / T 31 and runs it. It
# goes first on (a knob turned by hand logs from then on) and last off. Stock code in SDRAM (Entry 0): floor_poke
# writes it as it writes the turn's word.
STORE = 0x28120EA4
STORE_WORD = bytes.fromhex("2de9f043")
# A module an earlier trial left at TBASE that the reads accept (`on` writes it over): (what, its fixed part's length
# (to vk_bound), its size, sha256 of the fixed part as built with the v2 image's words)
LEFT = (("v3 (commit 099b1fa)", 2712, 2936, "5832455b7ac3aa05dcb54d1ce4850f9b1c0b397f7bc0f259f3e20c7965ce24b1"),
        ("v4 (commit 80294ab)", 2928, 3152, "2b4a85d1641aaea49fa7391a535f2e9ec92336269d6fe9a4f811425819aa4703"),
        ("v5 (commit 7a5696d)", 2976, 3200, "91d0257c4fbdf03cead35192be9874f9ac65c2c29baa0bd727bb311f55b83f3c"))
# Where the v4 / v5 trial modules had vk_logset: a store word that jumps to one of these is an earlier trial's log,
# which a module without one must never leave on (`on` would write other code under it): the reads refuse, `off` puts
# the push.w back after the other words.
OLD_LOGS = {"v4": 0x8CA, "v5": 0x8F6}


def bw(at, to):
    """The Thumb-2 b.w at `at` to `to`, as the word in memory."""
    off = to - (at + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24)
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = 1 - (i1 ^ s), 1 - (i2 ^ s)
    hw1 = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF)
    hw2 = 0x9000 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return struct.pack("<HH", hw1, hw2)


def never_written(b):
    """RAM nobody wrote since power-up: 0x55 / 0xaa (or zeros) with some bits flipped (amp_list_live's rule)."""
    ones = [bin(x).count("1") for x in range(256)]
    return any(sum(ones[x ^ p] for x in b) * 10 <= len(b) * 8 for p in (0x55, 0xAA, 0))


class Plan:
    """What the trial reads and writes for an image, worked out offline."""
    def __init__(self, hxf, sb=None):
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(hxf)
        self.hxf_md5 = hashlib.md5(open(hxf, "rb").read()).hexdigest()
        self.im = im = sm.Image(sm.pa.get_entry_swapped(data, 0))
        w = lambda a: struct.unpack("<I", im.rd(a, 4))[0]
        self.base = base = w(vk.KEY_WORD) - 1
        assert base % 4 == 0 and (0x10000000 <= base < 0x10020000 or vk.HOME <= base < vk.HOME_END), \
            f"no version knob module in this image ({base:#x})"
        assert not TBASE <= base < TEND, "the image's module is in the trial's range"
        import settings
        records = (settings.RECORDS, settings.RECORDS + settings.RECORD * 137)
        # the hook words (v6 and v7 share them) and the lock's pack word address at the map's vk_on
        found = [(n, m) for n, m in IMAGE_SYMS if m["vk_key"] == 0 and
                 all(im.rd(a, 4) == hook_word(f, a, base + m[sym]) for _, a, sym, f in HOOKS if sym in m) and
                 records[0] <= w(base + m["vk_on"]) < records[1]]
        assert len(found) == 1, "the image's hook words are none of IMAGE_SYMS' modules: " + \
            " ".join(f"{a:#x}={w(a):#x}" for _, a, _, _ in HOOKS)
        self.image_module, isyms = found[0]
        self.isyms = isyms
        for what, a, sym, form in HOOKS:
            if form == "tramp" and sym in isyms:
                assert im.rd(a - 4, 4) == bytes.fromhex("dff800f0"), f"{what}: no ldr.w pc, [pc] at {a - 4:#x}"
            if sym not in isyms and a in STOCK_WORDS:
                assert im.rd(a, 4) == STOCK_WORDS[a], f"{what}: {im.rd(a, 4).hex()} at {a:#x} is not stock"
        old = im.rd(base, isyms["size"] if "size" in isyms else isyms["vk_buf"] + 32)
        on_w, old_w = struct.unpack_from("<2I", old, isyms["vk_on"])
        anc = list(struct.unpack_from("<5I", old, isyms["vk_anc"])) if isyms is V16_SYMS else \
            list(struct.unpack_from("<3I", old, isyms["vk_anc"])) + [0, 0]  # (an older module: no A2 Full, no Pedal on the knob)
        # v7: the controllers kept as the image's module has them (a v7 image), else EXP 1 + EXP 2 (the v7 trials')
        mask = struct.unpack_from("<I", old, isyms["vk_emask"])[0] if "vk_emask" in isyms else 0x6
        # v7.3: Browsing's pick as the image's module has it (else 0: an image without one has no Browsing picker)
        ret4 = struct.unpack_from("<I", old, isyms["vk_ret4"])[0] if "vk_ret4" in isyms else 0
        # vk_sb: the image's own module's when it is this commit's (the build wrote it), else the Lite store's state
        # block when the image carries this commit's filter and so this store, whose name cache has the places mask the
        # rule reads (vk.store_sb_of), else 0 (the installed 9fda59e2: the rule off); --sb 0 turns it off
        import nam_store as NS
        mb = vk.module_base(im.rd)
        found_sb = struct.unpack("<I", im.rd(mb + vk.load()[1]["vk_sb"], 4))[0] if mb is not None else vk.store_sb_of(im.rd)
        assert sb in (None, 0, found_sb), f"--sb {sb:#x}: only 0, or what the image says ({found_sb:#x}): the rule needs " \
            f"its store's places mask ({NS.SB:#x} in an image that has it)"
        self.sb, self.sb_found = (found_sb if sb is None else sb), found_sb
        sb = self.sb
        marks = struct.unpack("<3I", im.rd(mb + vk.load()[1]["vk_mget"], 12)) if mb is not None else (0, 0, 0)
        code, syms = vk.build(anc, old_w, mask=mask, ret4=ret4, sb=sb, marks=marks)     # (Auto: as in the image)
        # the lock setting where the image's settings code keeps it: the v6 image's registry had it at pack word 58
        # bit 6 (vid 0xd1); the v7 registry moved it to word 59 bit 11 (vid 0xdc). The trial reads the image's word and
        # field, with this build's default (two knobs: Off), so the stored field reads as a new image would read it.
        fld = bytearray(old[isyms["vk_fld"]:isyms["vk_fld"] + 6])
        new = code[syms["vk_fld"]:syms["vk_fld"] + 6]
        self.lock_moved = struct.unpack_from("<I", code, syms["vk_on"])[0] != on_w or \
            (fld[0], fld[1], fld[3], fld[4]) != (new[0], new[1], new[3], new[4])
        self.default_moved = (fld[2], fld[5]) != (new[2], new[5])
        fld[2], fld[5] = new[2], new[5]
        c = bytearray(code)
        struct.pack_into("<I", c, syms["vk_on"], on_w)
        c[syms["vk_fld"]:syms["vk_fld"] + 6] = fld
        code = bytes(c)
        self.version_knob = "vk_slot" in syms           # step 2: the Version lock reads this build's word (pack word 62)
        # the padlock: the present trampoline's literal, once the image's Look A boot code is done with it
        self.padlock = "vk_frame" in syms
        self.look = look_status(w(DELAY_SLOT))
        if self.padlock:
            assert self.look is not None or w(DELAY_SLOT) == DELAY_STOCK, \
                f"the image's Look A boot code ({w(DELAY_SLOT):#x}) is not this build's: its lb_status may be elsewhere"
            assert im.rd(vk.PRESENT, 8) == vk.STOCK[vk.PRESENT] + struct.pack("<I", PRESENT_STOCK), \
                "the frame present trampoline is not the stock one in this image"
            self.frame_word = (TBASE + syms["vk_frame"]) | 1
        assert TBASE + len(code) <= TEND
        self.module, self.syms, self.anc, self.old = code, syms, anc, old_w
        self.fixed = syms["vk_bound"]                   # code and the build's words; from vk_bound on: its run-time state
        assert im.rd(STORE, 4) == STORE_WORD, f"the store at {STORE:#x}: {im.rd(STORE, 4).hex()}, not its push.w"
        log = "vk_logset" in syms                       # v4 / v5 had the store log; the build's module (v6 on) has not
        hooks = [h for h in HOOKS if h[2] in syms]      # two knobs: no vk_name, the image's name word stays
        self.v2 = [("stock store (log only)", STORE, STORE_WORD)] * log + \
            [(what, a, im.rd(a, 4)) for what, a, _, _ in hooks]
        self.v3 = ([("stock store (log only)", STORE, bw(STORE, TBASE + syms["vk_logset"]))] if log else []) + \
            [(what, a, hook_word(form, a, TBASE + syms[sym])) for what, a, sym, form in hooks]
        self.range = im.rd(TBASE, TEND - TBASE)
        self.hxf = hxf
        self.cb = None                                  # cb_log_live's plan: its modules may be left at TBASE

    def cb_plan(self):
        if self.cb is None:
            import cb_log_live
            self.cb = cb_log_live.Plan(self.hxf)
        return self.cb

    def with_emask(self, mask):
        """The module with vk_emask = mask (v7: the controllers kept)."""
        c = bytearray(self.module)
        struct.pack_into("<I", c, self.syms["vk_emask"], mask)
        self.module = bytes(c)

    def print(self):
        print(f"image md5 {self.hxf_md5}; its module ({self.image_module}) at {self.base:#x}; the trial's "
              f"{len(self.module)} B "
              f"at {TBASE:#x}; anchors {[hex(a) for a in self.anc]}, old assign {self.old:#x}")
        print("READS (floor_peek):")
        for (what, a, b), (_, _, n) in zip(self.v2, self.v3):
            print(f"  {a:#010x}  {what}: {b.hex()} (image) or {n.hex()} (trial)")
        print(f"  {TBASE:#010x} {TEND - TBASE} B  the trial's range: the image's bytes, this trial's module left, "
              f"or a cb_log module left (its words all off: cb_log_live's state clean)")
        print(f"  step 2: vk_sb {self.sb:#x} ("
              + ("the Version rule ON: versions from the Lite store's RAM" if self.sb else
                 "0: every version offered, the Version rule OFF") + f"; the image says {self.sb_found:#x})")
        print(f"  v7: vk_emask {struct.unpack_from('<I', self.module, self.syms['vk_emask'])[0]:#x} "
              f"(bit c: controller c kept across a version step)")
        if self.lock_moved:
            print("  the lock setting: the image's words (its registry's place, not this build's: v6 word 58 bit 6)")
        if self.default_moved:
            print("  the lock setting's default: this build's (Off: unlocked), not the image's (On)")
        if self.version_knob:
            p2 = struct.unpack_from("<I", self.module, self.syms["vk_on2"])[0]
            print(f"  the Version lock setting: this build's word {p2:#x} (pack word 62 bit 0; an image without it: the "
                  "default, On: locked)")
        if self.padlock:
            print(f"  {vk.PRESENT_LITERAL:#010x} the frame present literal: local code (stock {PRESENT_STOCK:#x} or Look "
                  "A's)" + (f"; Look A's boot done: {self.look:#x} = 2 or more" if self.look else "; no Look A"))
        print(f"  {vk.TRACE:#010x} {vk.TRACE_SIZE} B  the trace ring: never written, or its magic")
        print(f"  {HOME_VIEW:#x} = 1 (home view), {vk.PANEL + 0x80:#x}..+8 = 0 (no knob pressed), "
              f"{vk.PANEL + 0x90:#x} = 0 (no key held)")
        print("WRITES (floor_poke), each read back:")
        print(f"  {TBASE:#010x} module: {len(self.module)} B (bulk)")
        for what, a, b in self.v3:
            print(f"  {a:#010x} {what}: {b.hex()} (patch_atomic)")
        if self.padlock:
            print(f"  {vk.PRESENT_LITERAL:#010x} frame present literal (last): what it holds into the trial's vk_pnext (in "
                  f"the module written), then {self.frame_word:#x} (patch_atomic)")
        print("OFF: the words back, the other way round:")
        if self.padlock:
            print(f"  {vk.PRESENT_LITERAL:#010x} frame present literal: back to the trial's vk_pnext, first, if it "
                  "points at the trial")
        for what, a, b in reversed(self.v2):
            print(f"  {a:#010x} {what}: {b.hex()}")


def b_target(at, word):
    """The target of a Thumb-2 b.w (as the word in memory) at `at`, or None."""
    hw1, hw2 = struct.unpack("<HH", word)
    if hw1 & 0xF800 != 0xF000 or hw2 & 0xD000 != 0x9000:
        return None
    s, j1, j2 = (hw1 >> 10) & 1, (hw2 >> 13) & 1, (hw2 >> 11) & 1
    i1, i2 = 1 - (j1 ^ s), 1 - (j2 ^ s)
    off = (s << 24) | (i1 << 23) | (i2 << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
    return at + 4 + (off - (1 << 25) if s else off)


def earlier(a, word):
    """A hook word an earlier trial wrote (it points into the trial's range): v3 / v4 / v5 left on, say."""
    if a == STORE:
        t = b_target(a, word)
        return t is not None and TBASE <= t < TEND
    if a in (vk.SLOT_BL, vk.REDRAW):                # a bl / b.w there
        return into(word, a)
    w = struct.unpack("<I", word)[0]
    return w & 1 == 1 and TBASE <= w - 1 < TEND


def words(plan):
    """(what, address, the image's word, this trial's word or None) for every word the trials write: the plan's, and
    the store's first word when this module has no log (an earlier trial's may be on)."""
    out = [(what, a, b2, b3) for (what, a, b2), (_, _, b3) in zip(plan.v2, plan.v3)]
    if STORE not in [a for _, a, _ in plan.v2]:
        out = [("stock store (an earlier trial's log)", STORE, STORE_WORD, None)] + out
    return out


def state(plan, rd):
    """-> (what is on the unit, lines): "clean" (the image's words), "this" (this trial's), "partial" (some of each, or
    an earlier trial's), "other" (a word that is none of these)."""
    kind = []
    for _, a, b2, b3 in words(plan):
        g = rd(a, 4)
        kind.append("image" if g == b2 else "trial" if g == b3 else "earlier" if earlier(a, g) else "other")
    module = rd(TBASE, plan.fixed) == plan.module[:plan.fixed]
    this = ["trial" if b3 is not None else "image" for _, _, _, b3 in words(plan)]
    st = "other" if "other" in kind else "clean" if set(kind) == {"image"} else "this" if kind == this else "partial"
    lines = [f"hook words {kind}; this trial's module at {TBASE:#x}: {'yes' if module else 'no'}", f"state: {st}"]
    return st, lines

def left_by(plan, got):
    """-> which trial left a module in `got` (the range's bytes): this one, an earlier one (LEFT), a cb_log module
    (cb_log_live's own recognition: its sets and its LEFT), or None."""
    if got[:plan.fixed] == plan.module[:plan.fixed] and got[len(plan.module):] == plan.range[len(plan.module):]:
        return "this trial's module"
    for what, fixed, size, sha in LEFT:
        if hashlib.sha256(got[:fixed]).hexdigest() == sha and got[size:] == plan.range[size:]:
            return f"the {what} trial's module"
    import cb_log_live
    cb = cb_log_live.left_by(plan.cb_plan(), got)
    if cb:
        return "cb_log: " + cb.replace("this module", "cb_log_live's set A module")
    return None


REL_TABLE = (0x280b0148, 16)            # the knob panel key listener's release table (ldr pc, [pc, r3, lsl #2]): 16 words


def into(word, at=None):
    """Whether a word (bytes as in memory) points into the trial's range: a code pointer (any bit 0), or, at `at`, a
    bl / b.w there."""
    w = struct.unpack("<I", word)[0]
    if TBASE <= w & ~1 < TEND:
        return True
    if at is not None:
        t = b_target(at, word)
        if t is None:                               # a bl (hw2 bit 12 set too): b_target's form with the link bit
            hw1, hw2 = struct.unpack("<HH", word)
            t = b_target(at, struct.pack("<HH", hw1, hw2 & ~0x4000)) if hw2 & 0xD000 == 0xD000 else None
        return t is not None and TBASE <= t < TEND
    return False


def unhooked(plan, rd):
    """-> (ok, lines): nothing on the unit can run code in the trial's range, so any bytes there may be written over.
    The set checked: every hook site any version_knob trial moves (HOOKS: selection store, value text r8 / r7, name,
    empty slot bl, release table codes 14 and 12, turn; and the stock store's first word) reads the image's word; no
    word of the release table (REL_TABLE) and no hook site points into the range (as a word, or as a bl / b.w); the
    frame present literal does not point into it; and cb_log's words are clean (its callback words and store sites:
    cb_log_live.state)."""
    lines, ok = [], True
    sites = [(what, a) for what, a, _, _ in HOOKS] + [("stock store", STORE)]
    moved = [f"{what} {a:#x}" for what, a in sites if rd(a, 4) != plan.im.rd(a, 4)]
    ok &= not moved
    lines.append(f"{'ok ' if not moved else 'BAD'} hook sites: " + ("the image's words" if not moved else
                                                                     "moved: " + ", ".join(moved)))
    t0, n = REL_TABLE
    words_ = [(a, rd(a, 4)) for a in range(t0, t0 + 4 * n, 4)] + [(a, rd(a, 4)) for _, a in sites]
    bad = [f"{a:#x}" for a, g in words_ if into(g, a)]
    ok &= not bad
    lines.append(f"{'ok ' if not bad else 'BAD'} release table {t0:#x} ({n} words) and hook sites: " +
                 ("none points into the range" if not bad else "into the range: " + " ".join(bad)))
    pres = rd(vk.PRESENT_LITERAL, 4)
    good = not into(pres)
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} frame present literal {struct.unpack('<I', pres)[0]:#x}" +
                 ("" if good else ": into the range"))
    try:
        good, line = cb_clean(plan, rd)
    except Exception as e:                          # no cb_log plan for this image: its words unknown, refuse
        good, line = False, f"BAD cb_log words: unknown ({e})"
    ok &= good
    lines.append(line)
    return ok, lines


def cb_clean(plan, rd):
    """-> (ok, line): no cb_log word points into the range (its ten callback words and every set's store sites as the
    image has them), so writing over a cb_log module there is safe."""
    import cb_log_live
    st, _, lines = cb_log_live.state(plan.cb_plan(), rd)
    return st == "clean", f"{'ok ' if st == 'clean' else 'BAD'} cb_log words: {st}" + \
        ("" if st == "clean" else " (`cb_log_live.py off` first)")


def reads(plan, rd):
    """The checks before any write; rd(addr, n) -> bytes. -> (ok, lines)."""
    st, lines = state(plan, rd)
    ok = st == "clean"
    if st in ("this", "partial"):
        lines.append("the trial is on (or half): `off` first (or a restart)")
    got = rd(TBASE, TEND - TBASE)
    left = left_by(plan, got)
    good = got == plan.range or left is not None
    unk = []
    if not good:                                # bytes no tool here knows: fine to write over when nothing runs there
        good, unk = unhooked(plan, rd)
        left = "bytes not known here, nothing pointing in" if good else None
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} trial range {TBASE:#x}..{TEND:#x}" + (f" ({left}, left)" if left else ""))
    lines += ["  " + x for x in unk]
    if left and left.startswith("cb_log"):
        good, line = cb_clean(plan, rd)
        ok &= good
        lines.append(line)
    ring = rd(vk.TRACE, vk.TRACE_SIZE)
    good = never_written(ring) or ring[:4] == struct.pack("<I", vk.TR_MAGIC)
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} trace ring {vk.TRACE:#x}: " +
                 ("a ring" if ring[:4] == struct.pack("<I", vk.TR_MAGIC) else "never written" if good else "other bytes"))
    home = struct.unpack("<I", rd(HOME_VIEW, 4))[0]
    armed, held = rd(vk.PANEL + 0x80, 8), rd(vk.PANEL + 0x90, 1)[0]
    good = home == 1 and not any(armed) and not held
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} home view {home}, knobs pressed {armed.hex()}, key held {held}")
    if plan.padlock:
        pres = struct.unpack("<I", rd(vk.PRESENT_LITERAL, 4))[0]
        good = local_code(pres)
        ok &= good
        lines.append(f"{'ok ' if good else 'BAD'} frame present literal {pres:#x} (local code: stock or Look A's)" +
                     ("" if good else ": `off` first, or a restart"))
        if plan.look:
            st = struct.unpack("<I", rd(plan.look, 4))[0]
            good = st >= 2
            ok &= good
            lines.append(f"{'ok ' if good else 'BAD'} Look A's boot status {st:#x}" +
                         ("" if good else ": still reading that literal, wait"))
    return ok, lines


def on(plan, rd, poke):
    """The writes, each read back; stops at the first that does not read back. -> lines."""
    out = []
    module = bytearray(plan.module)
    if plan.padlock:                                            # where vk_frame goes on: the literal as it is now
        cur = rd(vk.PRESENT_LITERAL, 4)
        if not local_code(struct.unpack("<I", cur)[0]):
            return [f"STOP: the frame present literal holds {cur.hex()}, not local code; nothing written"]
        module[plan.syms["vk_pnext"]:plan.syms["vk_pnext"] + 4] = cur
    poke.write_bulk(TBASE, bytes(module))                       # (a module left: its state written fresh)
    got = rd(TBASE, len(module))
    if got != module:
        return out + [f"STOP: the module at {TBASE:#x} does not read back; no hook moved"]
    out.append(f"module at {TBASE:#x} ({len(plan.module)} B), read back")
    for what, a, b in plan.v3:
        poke.patch_atomic(a, b)
        if rd(a, 4) != b:
            return out + [f"STOP: {what} at {a:#x} reads {rd(a, 4).hex()}; the hooks above point at the trial: `off`"]
        out.append(f"hook {what} at {a:#x} -> {b.hex()}, read back")
    if plan.padlock:
        b = struct.pack("<I", plan.frame_word)
        poke.patch_atomic(vk.PRESENT_LITERAL, b)
        if rd(vk.PRESENT_LITERAL, 4) != b:
            return out + [f"STOP: the frame present literal reads {rd(vk.PRESENT_LITERAL, 4).hex()}: `off`"]
        out.append(f"hook frame present literal (the padlock) at {vk.PRESENT_LITERAL:#x} -> {b.hex()}, read back")
    return out


def off(plan, rd, poke):
    """The words back as the image has them: this trial's and any an earlier trial left (they point into the trial's
    range), the store's first word last; a word that is none of these is left. -> lines."""
    st, lines = state(plan, rd)
    out = lines + unhook_present(plan, rd, poke)
    if st == "clean":
        return out + ["the image's words already: nothing written"]
    ws = words(plan)                                    # the store's word first in the list: last back
    for w in reversed(ws):
        out += _back(rd, poke, *w)
        if out and out[-1].startswith("STOP"):
            return out
    return out


def unhook_present(plan, rd, poke):
    """The frame present literal back to what the trial found (its vk_pnext) when it points into the trial's range."""
    g = struct.unpack("<I", rd(vk.PRESENT_LITERAL, 4))[0]
    if not (g & 1 and TBASE <= g - 1 < TEND):
        return []
    if not plan.padlock or g != plan.frame_word:
        return [f"left: the frame present literal {g:#x} points into the trial's range but not at this module's "
                "vk_frame: restart the unit"]
    old = rd(TBASE + plan.syms["vk_pnext"], 4)
    o = struct.unpack("<I", old)[0]
    if not local_code(o):
        return [f"left: the trial's vk_pnext {o:#x} is not local code: restart the unit"]
    poke.patch_atomic(vk.PRESENT_LITERAL, old)
    if rd(vk.PRESENT_LITERAL, 4) != old:
        return ["STOP: the frame present literal does not read back: restart the unit"]
    return [f"back: the frame present literal -> {o:#x}"]


def _back(rd, poke, what, a, b2, b3):
    g = rd(a, 4)
    if g == b2:
        return []
    if g == b3 or earlier(a, g):
        poke.patch_atomic(a, b2)
        if rd(a, 4) != b2:
            return [f"STOP: {what} at {a:#x} reads {rd(a, 4).hex()}: restart the unit"]
        return [f"back: {what} at {a:#x}" + ("" if g == b3 else " (an earlier trial's)")]
    return [f"left: {what} at {a:#x} holds {g.hex()} (neither the image's nor a trial's)"]

def trace(rd):
    lines = [vk.TRACE_DOC]
    for k, code, i, a, b, c in vk.decode_trace(rd(vk.TRACE, vk.TRACE_SIZE)):
        lines.append(f"{k:5d} T{code:02x} p{i}  {a:#010x} {b:#010x} {c:#010x}")
    return lines


def main():
    a = sys.argv[1:]
    go = "--go" in a
    a = [x for x in a if x != "--go"]
    emask = None
    if "--emask" in a:
        i = a.index("--emask")
        emask = int(a[i + 1], 0)
        assert 0 <= emask < 1 << 32 and not emask & (1 << 0x13), "snapshot (0x13) is never kept"
        del a[i:i + 2]
    sb = None
    if "--sb" in a:
        i = a.index("--sb")
        sb = int(a[i + 1], 0)
        del a[i:i + 2]
    if len(a) == 1:
        a = ["plan"] + a
    if len(a) != 2 or a[0] not in ("plan", "state", "on", "off", "trace"):
        sys.exit(__doc__)
    cmd, hxf = a
    plan = Plan(hxf, sb=sb)
    if emask is not None:
        plan.with_emask(emask)
    plan.print()
    if cmd == "plan" or not go:
        print(f"\ndry run: nothing connected, nothing written (`{cmd}` needs --go)")
        return
    os.environ.setdefault("HX_LIVE_JSON", hxf + ".live.json")      # floor_poke reads it when it is imported
    import floor_poke
    import floor_peek
    live = json.load(open(os.environ.get("HX_LIVE_JSON") or hxf + ".live.json"))
    assert live.get("hxf_md5") == plan.hxf_md5, "the live.json is not this image's"
    with floor_poke.Poke() as poke:
        pk = floor_peek.Peek(poke.ctl)
        try:
            if cmd == "trace":
                print("\n".join(trace(pk.read)))
                return
            ok, lines = reads(plan, pk.read)
            print("\n".join(lines))
            if cmd == "state":
                return
            if cmd == "on":
                if not ok:
                    sys.exit("the unit is not as the image: nothing written")
                poke.enable_bulk()
                print("\n".join(on(plan, pk.read, poke)))
            else:
                print("\n".join(off(plan, pk.read, poke)))
        finally:
            pk.close()


if __name__ == "__main__":
    main()
