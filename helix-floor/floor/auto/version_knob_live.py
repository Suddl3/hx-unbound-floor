"""RAM trial of the version knob module (version_knob.s, as committed) on a Floor that runs a version knob image
(the v2 test image, or the v6 one: SMNLFIV + NAM_VIOLET + NAM_VERSION_KNOB, its module in the tables' hole; IMAGE_SYMS
names both, and the plan finds which from the image's own hook words). Nothing is installed:
A RESTART UNDOES ALL OF IT (the hook words come back from the image, the SDRAM copy is never run again). Dry run by
default: without --go it opens no connection and prints the reads it would make and the writes it would do.

  version_knob_live.py plan  IMAGE.hxf          (default) the plan for this image, no connection
  version_knob_live.py state IMAGE.hxf --go     the reads only: the hook words, the trial's range, the trace ring
  version_knob_live.py on    IMAGE.hxf --go [--emask MASK]   the reads, then the module (bulk) and the hook words,
                                                one at a time; MASK the v7 controllers kept (bit c: controller c;
                                                default a v7 image's own, else 0x6 = EXP 1 + EXP 2; 0x3ffc6
                                                with the footswitches; 0 the v7 part off)
  version_knob_live.py off   IMAGE.hxf --go     the hook words as the image has them (the module's bytes stay)
  version_knob_live.py trace IMAGE.hxf --go     read the trace ring (0x29f04000, 1 KB) and decode it

IMAGE.hxf is the image on the unit (its .live.json beside it, or HX_LIVE_JSON). Its module is found from its own hook
words (the release table word is its vk_key | 1) and checked against V2_SYMS (the symbol map that image was built
with, commit e844ff8): every hook word, the module's size, its words.

Where it goes: the module at TBASE (0x28064000, 4 KB reserved to 0x28065000), in the unused copy of the DSP program in
SDRAM (FIRMWARE_MAP e2-copy): above amp_list_live's range (0x28060000..0x28063800), below the bridge port
(0x28078000), clear of the NAM tables (0x28001000..0x28010a68). Every Floor dump of 2026-12-18 (v1 G1, v2 P1..P3)
holds the image's own bytes there: nothing writes it at run time. floor_peek can read it back (the build's place,
local SRAM 0x1001...., it cannot). The trace ring stays where the module writes it (version_knob.TRACE, 0x29f04000,
1 KB; never written before the first trial: power-on noise; after one, its magic 'VKTR').

The trial module carries its own state (Locked / Amp / Version, the drawn mark, the number memory, the pending
restore); it is built with the image module's words (vk_on: the lock setting's pack word in the settings table,
vk_fld, vk_anc: the folder's three items, vk_old: the amp list's old assign target), each read from the image (the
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

TBASE, TEND = 0x28064000, 0x28066000            # the trial's module (e2-copy; amp_list_live uses 0x28060000..0x28063800;
#                                                 v7.3: 8 KB, the module is 4232 B)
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
# v7.4, the padlock (vk_frame, its own section; the LOCK placeholder and its text buffer gone): "end" its size
V74_SYMS = {"vk_key": 0, "vk_turn": 168, "vk_sel": 284, "vk_text8": 354, "vk_text7": 358, "vk_name": 416,
            "vk_on": 4004, "vk_old": 4008, "vk_anc": 4012, "vk_fld": 4032, "vk_emask": 4220, "vk_ret4": 4216,
            "vk_frame": 3508, "vk_pnext": 3768, "end": 4488}
IMAGE_SYMS = (("v2 (commit e844ff8)", V2_SYMS), ("v6 (commit 8db891d)", V6_SYMS), ("v7 (v7.2 in the build)", V7_SYMS),
              ("v7.3 (segment 2)", V73_SYMS), ("v7.4 (the padlock)", V74_SYMS))
V2_SIZE = V2_SYMS["vk_buf"] + 32                # 2148 B
# The hooks in the order `on` moves them (`off`: reversed): (what, the word's address, the symbol it names)
HOOKS = (("selection store", vk.SEL_STORE + 4, "vk_sel"), ("value text (r8)", vk.TEXT8 + 4, "vk_text8"),
         ("value text (r7)", vk.TEXT7 + 4, "vk_text7"), ("name", vk.NAME + 4, "vk_name"),
         ("press (release table, code 12)", vk.KEY_WORD, "vk_key"), ("turn", vk.TURN + 4, "vk_turn"))
# The padlock (v7.4): the build turns the paint task's call of the frame present (0x28089f56) into a bl vk_frame; that
# halfword pair cannot be written atomically, so the trial takes the present trampoline's literal instead (one aligned
# word, which Look A's boot set to its own present: the run-time value, not the image's), puts that value in the
# trial module's vk_pnext first, and puts it back from there on `off`. Last on, first off.
PRESENT_TRAMP, PRESENT_LIT = 0x28156870, 0x28156874
PRESENT_LDR = bytes.fromhex("5ff800f0")         # ldr.w pc, [pc, #-0]


def local_code(w):
    return 0x10000000 <= w < 0x10100000 and w & 1 == 1


def unpinned(plan, got):
    """The module's bytes `got` with vk_pnext as built (`on` writes the literal it took there): -> bytes."""
    if not plan.frame or len(got) < plan.syms["vk_pnext"] + 4:
        return got
    at = plan.syms["vk_pnext"]
    return got[:at] + plan.module[at:at + 4] + got[at + 4:]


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
    def __init__(self, hxf):
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(hxf)
        self.hxf_md5 = hashlib.md5(open(hxf, "rb").read()).hexdigest()
        self.im = im = sm.Image(sm.pa.get_entry_swapped(data, 0))
        w = lambda a: struct.unpack("<I", im.rd(a, 4))[0]
        self.base = base = w(vk.KEY_WORD) - 1
        assert base % 4 == 0 and (0x10000000 <= base < 0x10020000 or vk.HOME <= base < vk.HOME_END), \
            f"no version knob module in this image ({base:#x})"
        assert not TBASE <= base < TEND, "the image's module is in the trial's range"
        for what, a, _ in HOOKS:
            if a != vk.KEY_WORD:
                assert im.rd(a - 4, 4) == bytes.fromhex("dff800f0"), f"{what}: no ldr.w pc, [pc] at {a - 4:#x}"
        import settings
        records = (settings.RECORDS, settings.RECORDS + settings.RECORD * 137)
        # the hook words (v6 and v7 share them) and the lock's pack word address at the map's vk_on
        found = [(n, m) for n, m in IMAGE_SYMS if m["vk_key"] == 0 and
                 all(w(a) == (base + m[sym]) | 1 for _, a, sym in HOOKS) and
                 records[0] <= w(base + m["vk_on"]) < records[1]]
        assert len(found) == 1, "the image's hook words are none of IMAGE_SYMS' modules: " + \
            " ".join(f"{a:#x}={w(a):#x}" for _, a, _ in HOOKS)
        self.image_module, isyms = found[0]
        self.isyms = isyms
        old = im.rd(base, isyms["end"] if "end" in isyms else isyms["vk_buf"] + 32)
        on_w, old_w = struct.unpack_from("<2I", old, isyms["vk_on"])
        anc = list(struct.unpack_from("<3I", old, isyms["vk_anc"]))
        # v7: the controllers kept as the image's module has them (a v7 image), else EXP 1 + EXP 2 (the v7 trials')
        mask = struct.unpack_from("<I", old, isyms["vk_emask"])[0] if "vk_emask" in isyms else 0x6
        # v7.3: Browsing's pick as the image's module has it (else 0: an image without one has no Browsing picker)
        ret4 = struct.unpack_from("<I", old, isyms["vk_ret4"])[0] if "vk_ret4" in isyms else 0
        code, syms = vk.build(anc, old_w, mask=mask, ret4=ret4)
        # the lock setting where the image's settings code keeps it: the v6 image's registry had it at pack word 58
        # bit 6 (vid 0xd1); the v7 registry moved it to word 59 bit 11 (vid 0xdc). The trial reads the image's.
        fld = old[isyms["vk_fld"]:isyms["vk_fld"] + 6]
        self.lock_moved = struct.unpack_from("<I", code, syms["vk_on"])[0] != on_w or \
            code[syms["vk_fld"]:syms["vk_fld"] + 6] != fld
        c = bytearray(code)
        struct.pack_into("<I", c, syms["vk_on"], on_w)
        c[syms["vk_fld"]:syms["vk_fld"] + 6] = fld
        code = bytes(c)
        assert TBASE + len(code) <= TEND
        self.module, self.syms, self.anc, self.old = code, syms, anc, old_w
        self.fixed = syms["vk_bound"]                   # code and the build's words; from vk_bound on: its run-time state
        assert im.rd(STORE, 4) == STORE_WORD, f"the store at {STORE:#x}: {im.rd(STORE, 4).hex()}, not its push.w"
        log = "vk_logset" in syms                       # v4 / v5 had the store log; the build's module (v6 on) has not
        self.v2 = [("stock store (log only)", STORE, STORE_WORD)] * log + \
            [(what, a, struct.pack("<I", w(a))) for what, a, _ in HOOKS]
        self.v3 = ([("stock store (log only)", STORE, bw(STORE, TBASE + syms["vk_logset"]))] if log else []) + \
            [(what, a, struct.pack("<I", (TBASE + syms[sym]) | 1)) for what, a, sym in HOOKS]
        self.range = im.rd(TBASE, TEND - TBASE)
        self.frame = "vk_frame" in syms                 # v7.4: the padlock's hook (the present's literal)
        if self.frame:
            assert im.rd(PRESENT_TRAMP, 4) == PRESENT_LDR, f"no present trampoline at {PRESENT_TRAMP:#x}"
            self.frame_word = (TBASE + syms["vk_frame"]) | 1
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
        print(f"  v7: vk_emask {struct.unpack_from('<I', self.module, self.syms['vk_emask'])[0]:#x} "
              f"(bit c: controller c kept across a version step)")
        if self.lock_moved:
            print("  the lock setting: the image's words (its registry's place, not this build's: v6 word 58 bit 6)")
        print(f"  {vk.TRACE:#010x} {vk.TRACE_SIZE} B  the trace ring: never written, or its magic")
        print(f"  {HOME_VIEW:#x} = 1 (home view), {vk.PANEL + 0x80:#x}..+8 = 0 (no knob pressed), "
              f"{vk.PANEL + 0x90:#x} = 0 (no key held)")
        print("WRITES (floor_poke), each read back:")
        print(f"  {TBASE:#010x} module: {len(self.module)} B (bulk)")
        for what, a, b in self.v3:
            print(f"  {a:#010x} {what}: {b.hex()} (patch_atomic)")
        if self.frame:
            print(f"  {PRESENT_LIT:#010x} frame present literal (last): the value read (local SRAM code: Look A's "
                  f"present or the stock's) into vk_pnext, then {self.frame_word:#x} (patch_atomic)")
        print("OFF: the words back, the other way round:")
        if self.frame:
            print(f"  {PRESENT_LIT:#010x} frame present literal (first): the trial's vk_pnext")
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
    module = unpinned(plan, rd(TBASE, plan.fixed)) == plan.module[:plan.fixed]
    this = ["trial" if b3 is not None else "image" for _, _, _, b3 in words(plan)]
    if plan.frame:                                      # the present's literal: Look A's / the stock's, or the trial's
        g = struct.unpack("<I", rd(PRESENT_LIT, 4))[0]
        kind.append("image" if local_code(g) else "trial" if g == plan.frame_word else
                    "earlier" if g & 1 and TBASE <= g - 1 < TEND else "other")
        this.append("trial")
    st = "other" if "other" in kind else "clean" if set(kind) == {"image"} else "this" if kind == this else "partial"
    lines = [f"hook words {kind}; this trial's module at {TBASE:#x}: {'yes' if module else 'no'}", f"state: {st}"]
    return st, lines

def left_by(plan, got):
    """-> which trial left a module in `got` (the range's bytes): this one, an earlier one (LEFT), a cb_log module
    (cb_log_live's own recognition: its sets and its LEFT), or None."""
    if unpinned(plan, got)[:plan.fixed] == plan.module[:plan.fixed] and \
            got[len(plan.module):] == plan.range[len(plan.module):]:
        return "this trial's module"
    for what, fixed, size, sha in LEFT:
        if hashlib.sha256(got[:fixed]).hexdigest() == sha and got[size:] == plan.range[size:]:
            return f"the {what} trial's module"
    import cb_log_live
    cb = cb_log_live.left_by(plan.cb_plan(), got)
    if cb:
        return "cb_log: " + cb.replace("this module", "cb_log_live's set A module")
    return None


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
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} trial range {TBASE:#x}..{TEND:#x}" + (f" ({left}, left)" if left else ""))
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
    return ok, lines


def on(plan, rd, poke):
    """The writes, each read back; stops at the first that does not read back. -> lines."""
    out = []
    module = plan.module
    if plan.frame:                                              # where vk_frame goes on: the literal as it is now
        cur = rd(PRESENT_LIT, 4)
        if not local_code(struct.unpack("<I", cur)[0]):
            return [f"STOP: the frame present literal holds {cur.hex()}, not local SRAM code; nothing written"]
        m = bytearray(module)
        m[plan.syms["vk_pnext"]:plan.syms["vk_pnext"] + 4] = cur
        module = bytes(m)
    poke.write_bulk(TBASE, module)                              # (a module left: its state written fresh)
    got = rd(TBASE, len(module))
    if got != module:
        return out + [f"STOP: the module at {TBASE:#x} does not read back; no hook moved"]
    out.append(f"module at {TBASE:#x} ({len(plan.module)} B), read back")
    for what, a, b in plan.v3:
        poke.patch_atomic(a, b)
        if rd(a, 4) != b:
            return out + [f"STOP: {what} at {a:#x} reads {rd(a, 4).hex()}; the hooks above point at the trial: `off`"]
        out.append(f"hook {what} at {a:#x} -> {b.hex()}, read back")
    if plan.frame:
        b = struct.pack("<I", plan.frame_word)
        poke.patch_atomic(PRESENT_LIT, b)
        if rd(PRESENT_LIT, 4) != b:
            return out + [f"STOP: the frame present literal reads {rd(PRESENT_LIT, 4).hex()}: `off`"]
        out.append(f"hook frame present (the padlock) at {PRESENT_LIT:#x} -> {b.hex()}, read back")
    return out


def off(plan, rd, poke):
    """The words back as the image has them: this trial's and any an earlier trial left (they point into the trial's
    range), the store's first word last; a word that is none of these is left. -> lines."""
    st, lines = state(plan, rd)
    if st == "clean":
        return lines + ["the image's words already: nothing written"]
    out = lines
    if plan.frame:                                      # the padlock's literal first: back to what the trial took over
        g = struct.unpack("<I", rd(PRESENT_LIT, 4))[0]
        if g & 1 and TBASE <= g - 1 < TEND:
            nxt = rd(TBASE + plan.syms["vk_pnext"], 4)
            if not local_code(struct.unpack("<I", nxt)[0]):
                return out + [f"STOP: the trial's vk_pnext holds {nxt.hex()}, not local SRAM code: restart the unit"]
            poke.patch_atomic(PRESENT_LIT, nxt)
            if rd(PRESENT_LIT, 4) != nxt:
                return out + [f"STOP: the frame present literal reads {rd(PRESENT_LIT, 4).hex()}: restart the unit"]
            out.append(f"back: frame present literal at {PRESENT_LIT:#x} -> {nxt.hex()}")
    ws = words(plan)                                    # the store's word first in the list: last back
    for w in reversed(ws):
        out += _back(rd, poke, *w)
        if out and out[-1].startswith("STOP"):
            return out
    return out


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
    if len(a) == 1:
        a = ["plan"] + a
    if len(a) != 2 or a[0] not in ("plan", "state", "on", "off", "trace"):
        sys.exit(__doc__)
    cmd, hxf = a
    plan = Plan(hxf)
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
