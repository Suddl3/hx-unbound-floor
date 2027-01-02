"""Two knobs, step 2, the notice (the lead, 2026-12-21; review 7): a Version turn refused says why, in the title row of
the knob panel, for 10 s or until the type changes or another block or preset is selected: "Snapshot 3 has no Lite 16",
"Snapshots 3-8 have no Lite 16", "EXP 1 amp has no Lite 16", "Footswitch amp has no Lite 16", "Not enough DSP for A2
Lite". It is the stock's own message there (0x280cd194, as its "DSP Full!"), so these tests run the stock's code for it
over the 3.80.0 image (HX_FLOOR_HXF): its widgets' setup, the title's setters, show, ticker, end and the panel's paint;
only the text's drawing and measuring, the RTOS and the timer list are stand-ins. The snapshot records are
test_version_knob_v9's, the store its store().

HX_VK_NOTICE_PNG=<file.png> writes three pictures (file-before.png, file-shown.png, file-after.png): a Floor frame
(HX_VK_NOTICE_FRAME; floor6 n4, the unit's page 2 of an A2 Lite block, 2026-12-21) with its title row as the stock's
paint draws it in the emulator, a long capture name in it; the places, texts, colours and the emptied rows are the
stock's, the letters' shapes (Bahnschrift) and the message's icon (a plain circle) stand-ins."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_knob as vk  # noqa: E402
import settings  # noqa: E402
import snapshot_store as ss  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_v7 as v7  # noqa: E402
import test_version_knob_v9 as v9  # noqa: E402
from test_version_knob import kinds, FB0, PANEL, PRESET_IDX, MSG_TICKS, MSG_TEXT  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,  # noqa: E402
                               UC_ARM_REG_PC, UC_ARM_REG_LR)

SHOW, END, TICK = 0x280CD194, 0x280CD240, 0x280CC74C
INIT, PAINT = 0x280CE260, 0x280CC764                         # the panel's widgets set up; their paint (frame, frame)
CATEGORY, NAME, PLACE, NAME_ON, CATEGORY_ON, ICON_ON, BADGE_ON = \
    0x280CD274, 0x280CD30C, 0x280CD34C, 0x280CD2E8, 0x280CD250, 0x280CCD54, 0x280CCE18
ICON, BADGE, MSG_ICON = 0x281B899C, 0x281B89C0, 0x281B8A08  # picture widgets: +0x1d shown
MEASURE, DRAW_TEXT = 0x2808C4D0, 0x2808C760
QUIET = (0x281567E0, 0x281569F8, 0x28156B00, 0x28156958, 0x28156758, 0x28156980,    # the RTOS (locks, critical parts),
         0x2808C1A4, 0x280929F8)                             # the timer list, the panel's wake-up
LONG = "REVV GENERATOR 120 (RED) MKIII  REVV120 RED -...THM 3"   # as the stock cut it on the Floor (12-17 a03)
FRAME = os.environ.get("HX_VK_NOTICE_FRAME",
                       r"E:\Dev\HelixNam\firmware-tests\two-knobs-20261221\floor6\n4-try-up-again.png")
LITE16 = {9: 0b111, 10: 0b111, 11: 0b101, 12: 0b011}     # 11 lacks Lite 16, 12 lacks Lite 14
EXP1, EXP2, FS, EXP3, CTL = 0x100, 0x200, 0x400, 0x800, 0x1000
UNREAD = "Amps not read yet"
SNAP_EDITS = settings.RECORDS + settings.RECORD * 73 + settings.VALUE     # Snapshot Edits: 0 Recall, 1 Discard


def cstr(f, at):
    return bytes(f.u.mem_read(at, 64)).split(b"\0")[0].decode() if at else ""


def title(f, name=LONG):
    """The stock's own title row set up in f, its message code running, `name` as the block's name."""
    u, f.real_msg, f.drawn = f.u, True, []
    for a in QUIET:
        u.mem_write(a, bytes.fromhex("00207047"))

    def back(r0):
        u.reg_write(UC_ARM_REG_R0, r0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def measure(*_):
        u.mem_write(u.reg_read(UC_ARM_REG_R0), struct.pack("<2I", f.width(cstr(f, u.reg_read(UC_ARM_REG_R1))), 24))
        back(1)

    def draw(*_):
        s, x = cstr(f, u.reg_read(UC_ARM_REG_R1)), u.reg_read(UC_ARM_REG_R3)
        y, _, colour, _ = struct.unpack("<4I", u.mem_read(u.reg_read(UC_ARM_REG_SP), 16))
        if s:
            f.drawn.append((s, x, y, colour))
        back(f.width(s))
    f.width = lambda s: 9 * len(s)
    u.hook_add(UC_HOOK_CODE, measure, begin=MEASURE, end=MEASURE)
    u.hook_add(UC_HOOK_CODE, draw, begin=DRAW_TEXT, end=DRAW_TEXT)
    f.call(INIT)
    for at, s in ((CATEGORY, "Amp"), (NAME, name)):
        u.mem_write(0x20005800, s.encode() + b"\0")
        f.call(at, 0x20005800)
        f.call({CATEGORY: CATEGORY_ON, NAME: NAME_ON}[at], 1)
    f.call(PLACE)
    f.call(ICON_ON, 1)
    return f


def painted(f):
    """The panel's paint: the title row's texts drawn now (nothing when nothing changed)."""
    f.drawn = []
    f.call(PAINT, FB0, FB0, count=20_000_000)
    return [d[0] for d in f.drawn]


def tick(f, n):
    """n runs of the stock's 10 ms ticker."""
    for _ in range(n):
        f.call(TICK)


def live_target(f):
    """Where the redraw's first instruction goes (its b.w)."""
    h1, h2 = struct.unpack("<HH", f.u.mem_read(vk.REDRAW, 4))
    assert h1 & 0xF800 == 0xF000 and h2 & 0xD000 == 0x9000, (hex(h1), hex(h2))
    s, j1, j2 = h1 >> 10 & 1, h2 >> 13 & 1, h2 >> 11 & 1
    off = s << 24 | (1 ^ j1 ^ s) << 23 | (1 ^ j2 ^ s) << 22 | (h1 & 0x3FF) << 12 | (h2 & 0x7FF) << 1
    return vk.REDRAW + 4 + off - (s << 25)


def snapfloor(models, places, now=0, rows=None, **kw):
    f = v9.floor([v9.SNAP_MODEL] + list(rows or []), {0: list(models)}, now=now, **kw)
    v9.store(f, places)
    return title(f)


def ctl(which, lo, hi, block=5, slot=0, t=2):
    """A controller row (v7.FloorE's), its min / max int records as the Floor's Model rows have them."""
    return which, lo, hi, block, slot, t


def ctlfloor(rows, places, now=9, pid=380):
    f = v7.FloorE(rows=[(c, 0x100 + k, b, s, lo, hi) for k, (c, lo, hi, b, s, t) in enumerate(rows)])
    for k, (c, lo, hi, b, s, t) in enumerate(rows):
        for o in (0x18, 0x20):
            f.u.mem_write(v7.ROWS + 0x48 * k + o, bytes([t]))
    f.panel()
    f.select(5, 0, pid)
    f.params[5][0] = (2, now)
    f.draw(0, pid)
    v9.store(f, places)
    return title(f)


def up(f):
    """The message up now: its text, or None."""
    return cstr(f, f.word(MSG_TEXT)) if f.word(MSG_TICKS) else None


def refused(f, *want):
    """T 43's (mask, version)."""
    return [(x[3], x[4]) for x in v9.codes(f, 0x43)]


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestText(unittest.TestCase):
    def test_one_snapshot(self):
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16)
        calls = f.step(1)
        self.assertNotIn("change", kinds(calls))
        self.assertEqual([c for c in calls if c[0] == "msgshow"], [("msgshow", "Snapshot 3 has no Lite 16", 10000)])
        self.assertEqual(refused(f), [(0b100, 1)], "the nearest that way")
        self.assertEqual(up(f), "Snapshot 3 has no Lite 16")

    def test_ranges_and_lists(self):
        self.assertEqual(snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {9: 7, 11: 0b101}).step(1)[-1][0], "redraw")
        for models, want in (([9, 9, 11, 11, 11, 11, 11, 11], "Snapshots 3-8 have no Lite 16"),
                             ([11, 9, 11, 9, 11, 11, 11, 9], "Snapshots 1, 3, 5-7 have no Lite 16"),
                             ([11, 11, 9, 9, 9, 9, 9, 9], "Snapshots 1, 2 have no Lite 16"),
                             ([11, 11, 9, 11, 11, 9, 11, 11], "Snapshots 1, 2, 4, 5, 7, 8 have no Lite 16")):
            f = snapfloor(models, {9: 0b011, 11: 0b001}, now=models.index(9))
            self.assertNotIn("change", kinds(f.step(1)))
            self.assertEqual(up(f), want)
        self.assertEqual(len(want), 42, "the longest (vk_nt holds 47)")

    def test_a_version_every_amp_has_is_stepped_to(self):
        f = snapfloor([9, 9, 11, 11, 11, 11, 11, 11], {9: 0b111, 11: 0b101})
        f.step(1)
        self.assertEqual((f.blocks[5], refused(f), up(f)), (572, [], None), "Lite 14, over Lite 16")

    def test_the_amp_now_lacking_it_is_no_notice(self):
        """A block without a per-snapshot Model: nobody to name."""
        f = tvk.Floor()
        f.panel()
        f.select(5, 0, 380)
        f.draw(0, 380)
        v9.store(f, {9: 0b001})
        f.step(1)
        self.assertEqual((f.blocks[5], refused(f)), (380, []))
        v9.store(f, {9: 0b101})
        f.card(1, change=False)                             # no snapshot rows: the amp's own lack, T 39 7 only
        self.assertEqual(([x[2] for x in v9.codes(f, 0x39)], refused(f)), ([7], []))

    def test_the_snapshot_playing_is_named(self):
        """The unit, 2026-12-22: snapshot 3 playing an amp with A2 only: the knob stopped without a word."""
        P = {9: 0b111, 11: 0b001}
        for models, now, want, mask in (([9, 9, 11, 9, 9, 9, 9, 9], 2, "Snapshot 3 has no Lite 16", 0b100),
                                        ([9, 9, 11, 9, 9, 9, 11, 9], 2, "Snapshots 3, 7 have no Lite 16", 0b1000100),
                                        ([11] * 8, 0, "Snapshots 1-8 have no Lite 16", 0xFF)):
            f = snapfloor(models, P, now=now)
            self.assertNotIn("change", kinds(f.step(1)))
            self.assertEqual((f.blocks[5], refused(f), up(f)), (380, [(mask, 1)], want))

    def test_the_end_stops_are_silent(self):
        for pid, d in ((380, -1), (572, 1)):
            f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {9: 0b111, 11: 0b010}, now=2)
            f.select(5, 0, pid)
            f.step(d)
            self.assertEqual((f.blocks[5], refused(f), up(f)), (pid, [], None))
        f = snapfloor([11] * 8, {11: 0b001}, versions=(380,))       # no other version in the folder
        f.step(1)
        self.assertEqual((refused(f), up(f)), ([], None))

    def test_the_nearest_with_somebody_to_name(self):
        """The amp now (no per-snapshot Model) lacks Lite 16, the EXP pedal's maximum Lite 14."""
        f = ctlfloor([ctl(1, 12, 12)], {9: 0b101, 12: 0b011})
        f.step(1)
        self.assertEqual((refused(f), up(f)), ([(EXP1, 2)], "EXP 1 amp has no Lite 14"))

    def test_every_other_kept_controller_is_named(self):
        for c, bit, who in ((3, EXP3, "EXP 3 amp"), (4, CTL, "Controller amp"), (5, CTL, "Controller amp"),
                            (18, CTL, "Controller amp"), (6, FS, "Footswitch amp"), (17, FS, "Footswitch amp")):
            with self.subTest(c):
                f = ctlfloor([ctl(c, 12, 12)], {9: 0b101, 12: 0b011})
                f.step(1)
                self.assertEqual((refused(f), up(f)), ([(bit, 2)], f"{who} has no Lite 14"))

    def test_a_version_not_in_the_folder_is_not_named(self):
        f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {9: 0b111, 11: 0b001}, versions=(380, 572))
        f.step(1)
        self.assertEqual((refused(f), up(f)), ([(0b100, 2)], "Snapshot 3 has no Lite 14"), "never Lite 16")

    def test_a_card_refused(self):
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 9], LITE16)
        f.card(1, change=False)                             # Lite 16
        self.assertEqual([x[2] for x in v9.codes(f, 0x39)], [7])
        self.assertEqual(up(f), "Snapshot 3 has no Lite 16")

    def test_only_the_models_snapshot_row_counts(self):
        """A snapshot row of another knob (slot 3) whose values are numbers without Lite 16."""
        f = v9.floor([v9.SNAP_MODEL, (0x13, v9.SNAP_MODEL[1], 5, 3)], {0: [9] * 8, 1: [11] * 8}, now=0)
        f.params[5][0] = (2, 9)
        v9.store(f, {9: 0b111, 11: 0b101})
        f.step(1)
        self.assertEqual((f.blocks[5], refused(f)), (516, []))

    def test_the_snapshot_playing_counts_with_its_live_number(self):
        """Reviews 7 to 9: the playing snapshot counts with the number now (an edit not saved); with Snapshot Edits =
        Discard with its record too (a recall plays it), with Recall not. The other snapshots' records always."""
        for edits in (0, 1, 2, 0x100):                      # 0 Recall; the stock keeps an edit for 0 only
            for do in (lambda f: f.step(1), lambda f: f.card(1)):
                for now in (0, 2, 7):
                    models = [9] * 8
                    models[now] = 11                        # the playing one plays 9 now, its record says 11
                    f = snapfloor(models, {9: 0b111, 11: 0b001}, now=now)
                    f.params[5][0] = (2, 9)
                    f.u.mem_write(SNAP_EDITS, struct.pack("<I", edits))
                    do(f)
                    if edits:
                        self.assertEqual((f.blocks[5], refused(f)[0][0], up(f)),
                                         (380, 1 << now, f"Snapshot {now + 1} has no Lite 16"), edits)
                    else:
                        self.assertEqual((f.blocks[5], refused(f), up(f)), (516, [], None), now)
            f = snapfloor([9, 9, 9, 9, 9, 9, 11, 9], {9: 0b111, 11: 0b101}, now=2)
            f.params[5][0] = (2, 11)                        # it plays 11 now; its record has Lite 16
            f.u.mem_write(SNAP_EDITS, struct.pack("<I", edits))
            f.card(1, change=False)
            self.assertEqual(up(f), "Snapshots 3, 7 have no Lite 16", edits)
            f = snapfloor([9, 9, 11, 9, 9, 9, 11, 9], {9: 0b111, 11: 0b101}, now=2)
            f.params[5][0] = (2, 9)                         # the names follow: 3's record only with Discard
            f.u.mem_write(SNAP_EDITS, struct.pack("<I", edits))
            f.card(1, change=False)
            self.assertEqual(up(f), "Snapshots 3, 7 have no Lite 16" if edits else "Snapshot 7 has no Lite 16", edits)

    def test_snapshot_edits_in_the_stock(self):
        """The setting the module reads, by the stock's own code: GET_VALUE(73) gives the word at SNAP_EDITS, and the
        record writer 0x280d9c34 puts an edit into the playing snapshot's record for 0 (Recall) only."""
        for edits in (0, 1, 2):
            f = tvk.Floor(hooked=False)
            for a in QUIET:
                f.u.mem_write(a, bytes.fromhex("00207047"))
            f.real.add(0x28150828)
            f.u.mem_write(SNAP_EDITS - 4, struct.pack("<2I", 2, edits))      # the type, the value
            f.call(0x28150828, 73, 0x20005800)
            self.assertEqual(bytes(f.u.mem_read(0x20005800, 1)) + bytes(f.u.mem_read(0x20005804, 4)),
                             struct.pack("<BI", 2, edits))
            store, now = ss.COUNT - 0x16D5, 2
            f.u.mem_write(ss.SNAP_NOW, bytes([now]))
            f.u.mem_write(ss.COUNT, b"\x01")
            for k in range(8):
                f.u.mem_write(ss.entry_addr(k, 0), struct.pack("<BBIB", 4, 2, 11, 0))
            ends = []

            def stop(u, a, *_):                             # the write done / passed over: what follows is not run
                ends.append(a)
                u.emu_stop()
            f.u.hook_add(UC_HOOK_CODE, stop, begin=0x280D9CB2, end=0x280D9CB2)
            f.u.hook_add(UC_HOOK_CODE, stop, begin=0x280D9F90, end=0x280D9F90)
            for reg, v in ((UC_ARM_REG_R0, store), (UC_ARM_REG_R1, 4), (UC_ARM_REG_R2, 2 | 9 << 8), (UC_ARM_REG_R3, 0),
                           (UC_ARM_REG_SP, tvk.STACK)):
                f.u.reg_write(reg, v)
            f.u.emu_start(0x280D9C34 | 1, tvk.RET, count=100_000)
            self.assertEqual(ends, [0x280D9F90 if edits else 0x280D9CB2])
            got = [struct.unpack("<I", f.u.mem_read(ss.value_addr(k, 0), 4))[0] for k in range(8)]
            self.assertEqual(got, [11] * 8 if edits else [11, 11, 9, 11, 11, 11, 11, 11], edits)

    def test_the_controllers_amps(self):
        """Review 7 G1: the min and max amps of the Model on EXP 1 / 2 or a footswitch."""
        P = {9: 0b111, 10: 0b111, 11: 0b001}
        for which, bit, name in ((1, EXP1, "EXP 1"), (2, EXP2, "EXP 2"), (3, EXP3, "EXP 3"), (4, CTL, "Controller"),
                                 (5, CTL, "Controller"), (6, FS, "Footswitch"), (17, FS, "Footswitch"), (18, CTL, "Controller")):
            for lo, hi in ((11, 10), (10, 11), (11, 11)):
                f = ctlfloor([ctl(which, lo, hi)], P)
                self.assertNotIn("change", kinds(f.step(1)), (which, lo, hi))
                self.assertEqual((refused(f), up(f)), ([(bit, 1)], f"{name} amp has no Lite 16"))
                f = ctlfloor([ctl(which, lo, hi)], P)
                f.card(2, change=False)
                self.assertEqual(([x[2] for x in v9.codes(f, 0x39)], up(f)), ([7], f"{name} amp has no Lite 14"))
            f = ctlfloor([ctl(which, 9, 10)], P)
            f.step(1)
            self.assertEqual((f.blocks[5], refused(f)), (516, []), "both have it")
        for row in (ctl(1, 11, 11, block=6), ctl(1, 11, 11, slot=3), ctl(1, 11, 11, t=3)):
            f = ctlfloor([row], P)
            f.step(1)
            self.assertEqual((f.blocks[5], refused(f)), (516, []), row)
        f = ctlfloor([ctl(1, 9, 11), ctl(2, 11, 9), ctl(8, 11, 11)], P)
        f.step(1)
        self.assertEqual((refused(f), up(f)), ([(EXP1 | EXP2 | FS, 1)], "EXP 1 amp has no Lite 16"))
        f = ctlfloor([ctl(2, 9, 11), ctl(8, 11, 11)], P)
        f.step(1)
        self.assertEqual(up(f), "EXP 2 amp has no Lite 16")

    def test_an_empty_number_refuses_nothing(self):
        """Review 8: a number with no capture at all is not a lack: in a snapshot, as a controller's min or max (a fresh
        assignment spans 1..128, 128 empty as a rule), or playing."""
        for rows in ([ctl(1, 1, 128)], [ctl(2, 128, 1)], [ctl(8, 1, 128)], [ctl(1, 0, 129)]):
            f = ctlfloor(rows, {9: 0b111})
            f.step(1)
            self.assertEqual((f.blocks[5], refused(f)), (516, []), rows)
        f = ctlfloor([ctl(1, 1, 128)], {9: 0b111, 1: 0b001})
        f.step(1)
        self.assertEqual((f.blocks[5], up(f)), (380, "EXP 1 amp has no Lite 16"), "1 holds one without it")
        f = snapfloor([9, 50, 11, 60, 9, 9, 9, 9], {9: 0b111, 11: 0b111})
        f.step(1)
        self.assertEqual((f.blocks[5], refused(f)), (516, []))
        f = snapfloor([50, 9, 11, 9, 9, 9, 9, 9], {9: 0b111, 11: 0b001})    # playing an empty one
        f.step(1)
        self.assertEqual(up(f), "Snapshot 3 has no Lite 16")
        f = snapfloor([50, 9, 9, 9, 9, 9, 9, 9], {9: 0b111})
        f.step(1)
        self.assertEqual(f.blocks[5], 516)

    def test_what_counts_as_empty(self):
        """The name cache's entry (nam_store_cmd's nc_names): the word EMPTY and no version in places 1..4 of its mask
        byte. A number not read (no tag, its dirty bit) lets nothing through (review 10). A tagged entry is judged by
        what it says, whatever nam_afb's own tables hold."""
        import nam_afb as NA
        import nam_store as NS
        T, S = NS.TITLE_TAG << 24, NS.TITLE_STATE
        f = ctlfloor([], {9: 0b111, 11: 0b001})

        def needs(n, word=T | S["EMPTY"], places=0, dirty=0):
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", word))
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, bytes([places]))
            f.u.mem_write(NS.SB + NS.SB_OFF["DIRTY"], (dirty << n - 1).to_bytes(16, "little"))
            return f.call(f.base + f.syms["vk_needs"], n)
        LITE = T | S["NAMED"] | 1 << NS.TITLE_KIND_SHIFT
        for n in (1, 32, 33, 128):
            self.assertEqual(needs(n), 63, "empty")
            self.assertEqual(needs(n, places=1 << 5), 63, "a Full place alone: nothing plays it yet")
            self.assertEqual(needs(n, places=1 << 4), 0b10000, "a Pedal place")
            self.assertEqual(needs(n, places=1 << 2), 0b010, "a Lite 16 place")
            self.assertEqual(needs(n, LITE | NS.TITLE_VER | 1 << 4, 1 << 2), 0b010, "a version-only number: its Lite 16")
            self.assertEqual(needs(n, LITE | NS.TITLE_VER | 1 << 4, 1 << 2 | 1 << 3), 0b110, "its Lite 16 and Lite 14")
            self.assertEqual(needs(n, T | S["NAMED"] | 2 << 2 | NS.TITLE_VER, 1 << 4), 0b10000, "a Pedal version only")
            self.assertEqual(needs(n, T | S["NAMED"]), 0b1000, "a Full in file n")
            self.assertEqual(needs(n, T | S["NAMED"], 1 << 1), 0b1001, "a Full in file n, an A2 Lite version")
            self.assertEqual(needs(n, T | S["NAMED"] | 2 << 2), 0b10000, "a Pedal in file n")
            self.assertEqual(needs(n, T | S["NONAME"] | 3 << 4 | 1 << 2), 0, "a Lite of no known class")
            self.assertEqual(needs(n, 0), 0, "not read yet")
            self.assertEqual(needs(n, S["EMPTY"]), 0, "no tag: not read")
            self.assertEqual(needs(n, LITE, dirty=1), 0, "changed, not read again yet")
            self.assertEqual(needs(n, LITE, dirty=(1 << 128) - 1 >> n - 1 ^ 1), 0b001, "later numbers' bits only")
            f.u.mem_write(NA.VT, bytes([0xFF]) * 0x200)     # nam_afb's VMASK and VSCAN: not read
            self.assertEqual(needs(n), 63)
            self.assertEqual(needs(n, LITE), 0b001)
            f.u.mem_write(NA.VT, bytes(0x200))
        self.assertEqual([f.call(f.base + f.syms["vk_needs"], n) for n in (0, 129)], [63, 63])

    def test_an_entry_rewritten_while_read(self):
        """The word changes between its two reads (nc_names writes the word cleared, the entry, the new word): read
        again; changing every time: not read after four tries, never a loop."""
        import nam_store as NS
        T, S = NS.TITLE_TAG << 24, NS.TITLE_STATE
        lite = T | S["NAMED"] | 1 << NS.TITLE_KIND_SHIFT
        e = NS.TITLE + NS.TITLE_ENTRY * (9 - 1)
        for changes, want in ((0, 0b001), (1, 0b100), (3, 0b100), (99, 0)):
            f = ctlfloor([], {})
            f.u.mem_write(e, struct.pack("<I", lite))
            f.u.mem_write(e + NS.TITLE_MASK, b"\0")
            n = [0]

            def rewrite(u, *_):                             # at the mask's read, before it
                n[0] += 1
                if n[0] <= changes:
                    u.mem_write(e, struct.pack("<I", T | n[0] << 8 | S["EMPTY"]))
                    u.mem_write(e + NS.TITLE_MASK, bytes([1 << 3]))
            h = f.u.hook_add(UC_HOOK_MEM_READ, rewrite, begin=e + NS.TITLE_MASK, end=e + NS.TITLE_MASK)
            self.assertEqual(f.call(f.base + f.syms["vk_needs"], 9), want, changes)
            f.u.hook_del(h)
            self.assertEqual(n[0], min(changes + 1, 4))

    def test_version_only_and_dirty_numbers(self):
        """PR 107's numbers in the rule: the playing amp and the snapshots' hold versions only (file n empty): the
        version they hold is offered, one they lack refused with its notice; a rewritten number is not read until the
        store has read it again (its old entry does not count), then judged by the new one."""
        import nam_store as NS
        f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {})
        T, S, L = NS.TITLE_TAG << 24, NS.TITLE_STATE, 1 << NS.TITLE_KIND_SHIFT

        def entry(n, mask, gen=1):
            c = [k for k in (1, 2, 3) if mask >> k & 1][0] - 1
            at = NS.TITLE + NS.TITLE_ENTRY * (n - 1)
            f.u.mem_write(at, struct.pack("<I", T | gen << 8 | S["NAMED"] | L | c << NS.TITLE_CLASS_SHIFT | NS.TITLE_VER))
            f.u.mem_write(at + NS.TITLE_MASK, bytes([mask]))
        entry(9, 0b1110)
        entry(11, 0b1010)                                   # A2 Lite and Lite 14
        f.card(1, change=False)
        self.assertEqual((f.blocks[5], up(f)), (380, "Snapshot 3 has no Lite 16"))
        f.u.mem_write(NS.SB + NS.SB_OFF["DIRTY"], struct.pack("<I", 1 << 10))   # 11 written: its bit, not read yet
        f.card(1, change=False)
        self.assertEqual((f.blocks[5], up(f)), (380, UNREAD))
        f.step(1)
        self.assertEqual((f.blocks[5], up(f)), (380, UNREAD))
        entry(11, 0b1110, gen=2)
        f.u.mem_write(NS.SB + NS.SB_OFF["DIRTY"], bytes(4))
        f.step(1)
        self.assertEqual(f.blocks[5], 516)

    def unread(self, f, how, n):
        """Number n not read, one of the store's ways -> what puts it back."""
        import nam_store as NS
        u, off = f.u, NS.SB_OFF
        at, new = {"boot": (NS.SB, bytes(4)),                               # the store's init not run
                   "mount": (NS.SB + off["DIRTY"], b"\xff" * 16),
                   "dirty": (NS.SB + off["DIRTY"], (1 << n - 1).to_bytes(16, "little")),
                   "tag": (NS.TITLE + NS.TITLE_ENTRY * (n - 1), bytes((0, 1, 0, 0)))}[how]
        old = bytes(u.mem_read(at, len(new)))
        u.mem_write(at, new)
        return lambda: u.mem_write(at, old)

    def test_amps_not_read_yet(self):
        """Review 10, fail closed: a snapshot's, the playing amp's or a controller end's number not read: no turn and no
        card steps the block, each says so; read, the next turn steps and the notice is gone."""
        import nam_store as NS
        every = {n: 0b111 for n in (9, 11)}
        blocks = {"snapshot 3": (lambda: snapfloor([9, 9, 11, 9, 9, 9, 9, 9], every), 11),
                  "playing, snapshots": (lambda: snapfloor([11] + [9] * 7, every), 11),
                  "playing, no control": (lambda: ctlfloor([], every), 9),
                  "EXP 1 end": (lambda: ctlfloor([ctl(1, 9, 11)], every), 11),
                  "EXP 2 end": (lambda: ctlfloor([ctl(2, 11, 9)], every), 11),
                  "footswitch end": (lambda: ctlfloor([ctl(6, 9, 11)], every), 11)}
        for who, (make, n) in blocks.items():
            for how in ("boot", "mount", "dirty", "tag"):
                f = make()
                read = self.unread(f, how, n)
                f.step(1)
                self.assertEqual((f.blocks[5], up(f), refused(f)), (380, UNREAD, [(0x4000, 1)]), (who, how))
                f.call(END)
                f.card(2, change=False)
                self.assertEqual((f.blocks[5], up(f)), (380, UNREAD), (who, how))
                self.assertEqual([x[2] for x in v9.codes(f, 0x39)], [7])
                read()
                f.step(1)
                self.assertEqual((f.blocks[5], up(f)), (516, None), (who, how))

    def test_read_again_and_lacking_one(self):
        """The notice after a not-read one names who lacks the version (the mark is each check's own)."""
        f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {9: 0b111, 11: 0b001})
        read = self.unread(f, "dirty", 11)
        f.step(1)
        self.assertEqual(up(f), UNREAD)
        read()
        f.step(1)
        self.assertEqual((f.blocks[5], up(f)), (380, "Snapshot 3 has no Lite 16"))

    def test_other_numbers_not_read_do_not_matter(self):
        f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {9: 0b111, 11: 0b111})
        import nam_store as NS
        f.u.mem_write(NS.SB + NS.SB_OFF["DIRTY"], ((1 << 128) - 1 & ~(1 << 8 | 1 << 10)).to_bytes(16, "little"))
        f.u.mem_write(NS.SB + NS.SB_OFF["TREADY"], bytes(4))
        f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * 9, bytes(4))
        f.step(1)
        self.assertEqual((f.blocks[5], up(f)), (516, None))

    def test_an_empty_block(self):
        """Numbers read and EMPTY refuse nothing; the end of the versions says nothing, read or not."""
        f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {})
        for want in (516, 572):
            f.step(1)
            self.assertEqual((f.blocks[5], up(f)), (want, None))
            v9.settle(f, want)
        f = ctlfloor([], {})
        self.unread(f, "tag", 9)
        f.step(-1)
        self.assertEqual((f.blocks[5], up(f)), (380, None), "the first version already")

    def test_the_store_absent_for_good(self):
        """A region never written (IDLE BLANK: no store on this unit) holds no amp: every step goes on. A card or a
        region the store cannot read (FOREIGN, GIVEN_UP) or has not tried (PENDING): refused, and said."""
        import nam_store as NS
        for st in ("BLANK", "FOREIGN", "GIVEN_UP", "PENDING"):
            for tries in (0, 6):
                f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {})
                f.u.mem_write(NS.TITLE, bytes(NS.TITLE_LEN))        # nothing was ever read
                f.u.mem_write(NS.SB + NS.SB_OFF["TREADY"], bytes(4))
                f.u.mem_write(NS.SB + NS.SB_OFF["IDLE_ST"], struct.pack("<I", tries << 8 | NS.IDLE[st]))
                f.step(1)
                self.assertEqual((f.blocks[5], up(f)), (516, None) if st == "BLANK" else (380, UNREAD), st)

    def test_snapshots_before_controllers(self):
        f = snapfloor([9, 9, 11, 9, 9, 9, 9, 9], {9: 0b001 | 2, 11: 0b001}, rows=[(1, 0x55, 5, 0, 11, 11)])
        f.u.mem_write(v7.ROWS + 0x48 + 0x18, b"\2")
        f.step(1)
        self.assertEqual((refused(f), up(f)), ([(EXP1 | 0b100, 1)], "Snapshot 3 has no Lite 16"))

    def test_the_paths_dsp_is_full(self):
        """Review 7 G2: the stock refuses the type change (-306): said; another refusal of the stock's is not."""
        for pid, d, name in ((516, -1, "A2 Lite"), (572, -1, "Lite 16")):
            f = title(tvk.Floor())
            f.panel(page=1)
            f.select(5, 0, pid)
            f.store(5, 0)
            f.refuse = True
            f.step(d)
            self.assertEqual((f.blocks[5], refused(f), up(f)), (pid, [(0x8000, VERS[name])], f"Not enough DSP for {name}"))
            self.assertEqual(f.byte(f.base + f.syms["vk_busy"]), 0)
            f = title(tvk.Floor())
            f.panel(page=1)
            f.select(5, 0, pid)
            f.refuse, f.refuse_rc = True, -0x2B
            f.step(d)
            self.assertEqual((refused(f), up(f)), ([], None))


VERS = {"A2 Lite": 0, "Lite 16": 1, "Lite 14": 2}


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestTitleRow(unittest.TestCase):
    """The stock's message in the title row: nothing drawn over the title, nothing left."""
    def shown(self, **kw):
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16, **kw)
        f.step(1)
        self.assertEqual(up(f), "Snapshot 3 has no Lite 16")
        return f

    def test_the_title_gives_way_and_comes_back(self):
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16)
        self.assertEqual(painted(f), ["Amp", LONG])
        before = list(f.drawn)
        self.assertEqual(painted(f), [], "painted once")
        f.step(1)
        self.assertEqual(painted(f), ["Snapshot 3 has no Lite 16"], "the message alone")
        self.assertEqual((f.byte(ICON + 0x1D), f.byte(MSG_ICON + 0x1D)), (0, 1))
        self.assertEqual(painted(f), [], "review 7 LOW d: nothing a frame")
        tick(f, 1000)
        self.assertEqual((up(f), painted(f)), ("Snapshot 3 has no Lite 16", []), "10 s")
        tick(f, 1)
        self.assertEqual((up(f), painted(f)), (None, ["Amp", LONG]))
        self.assertEqual(f.drawn, before, "the title as before: texts, places, colours")
        self.assertEqual((f.byte(ICON + 0x1D), f.byte(MSG_ICON + 0x1D)), (1, 0))

    def test_the_frame_step_draws_none_of_it(self):
        f = self.shown()
        f.u.mem_write(tvk.SCREEN0, struct.pack("<I", 1))
        f.u.mem_write(f.base + f.syms["vk_pnext"], struct.pack("<I", tvk.RET | 1))
        row = 304 * 1600
        was = bytes(range(251)) * 200
        f.u.mem_write(FB0 + row, was)
        f.call(f.base + f.syms["vk_frame"], FB0)
        self.assertEqual(bytes(f.u.mem_read(FB0 + row, len(was))), was)

    def test_a_second_notice_keeps_the_icons(self):
        """MSG_SHOW saves the two badges' state: with one up already it would save them hidden."""
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16)
        f.call(BADGE_ON, 1)
        f.step(1)
        self.assertEqual(f.byte(BADGE + 0x1D), 0)
        self.assertEqual([k for k in kinds(f.step(1)) if k.startswith("msg")], ["msgend", "msgshow"])
        tick(f, 1001)
        self.assertEqual((up(f), f.byte(BADGE + 0x1D)), (None, 1))

    def test_a_type_change_ends_it(self):
        for how in ("step", "card"):
            f = self.shown()
            v9.store(f, {n: 0b111 for n in (9, 10, 11, 12)})
            if how == "step":
                f.step(1)
            else:
                f.card(1)
            self.assertEqual((f.blocks[5], up(f)), (516, None), how)
            self.assertEqual(painted(f), ["Amp", LONG])

    def test_another_block_or_preset_ends_it(self):
        f = self.shown()
        f.store(5, 0)
        self.assertEqual(f.word(MSG_TICKS), 1001, "the same block stored again")
        f.store(6, 0)
        self.assertEqual(f.word(MSG_TICKS), 1, "another block: the ticker's next run ends it")
        tick(f, 1)
        self.assertEqual((up(f), painted(f)), (None, ["Amp", LONG]))
        f.store(7, 0)
        self.assertEqual(f.word(MSG_TICKS), 0, "none up (its text still the last): nothing to end")
        f = self.shown()
        f.u.mem_write(PRESET_IDX, struct.pack("<I", f.word(PRESET_IDX) + 1))
        f.store(5, 0)
        self.assertEqual(f.word(MSG_TICKS), 1, "the same block of another preset")

    def test_knob_1_drawn_for_something_else_ends_it(self):
        def ticks(change, pid=380, kind=0):
            f = self.shown()
            change(f)
            f.draw(0, pid, kind=kind)
            return f.word(MSG_TICKS)
        self.assertEqual(ticks(lambda f: None), 1001, "the same block, preset and type")
        self.assertEqual(ticks(lambda f: None, pid=tvk.AMP), 1, "a NAM block no longer")
        self.assertEqual(ticks(lambda f: None, pid=516), 1, "another version (HX Edit)")
        self.assertEqual(ticks(lambda f: None, pid=383), 1, "a Full")
        self.assertEqual(ticks(lambda f: None, pid=tvk.AMP, kind=1), 1001, "another panel kind: no block's type there")
        self.assertEqual(ticks(lambda f: f.u.mem_write(vk.SEL_WORD, struct.pack("<I", 6))), 1, "another block")
        self.assertEqual(ticks(lambda f: f.u.mem_write(PRESET_IDX, struct.pack("<I", 77))), 1, "another preset")

    def redraw(self, f, kind=0):
        """The panel's redraw up to its second instruction, by the image's own first one -> (saved words, r0, r1)."""
        got = []
        u = f.u
        f.u.mem_write(PANEL + 0x60, bytes([kind]))

        def rest(*_):
            sp = u.reg_read(UC_ARM_REG_SP)
            got.append((struct.unpack("<9I", u.mem_read(sp, 36)), u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
            for k, reg in enumerate(tvk.KEPT):
                assert u.reg_read(reg) == 0x1111 * (k + 1)
            u.reg_write(UC_ARM_REG_SP, sp + 36)
            u.reg_write(UC_ARM_REG_PC, got[0][0][8])
        h = u.hook_add(UC_HOOK_CODE, rest, begin=vk.REDRAW + 4, end=vk.REDRAW + 4)
        self.assertEqual(live_target(f), f.base + f.syms["vk_redraw"])
        f.call(f.base + f.syms["vk_redraw"], PANEL, 1)
        u.hook_del(h)
        self.assertEqual(got, [(tuple(0x1111 * (k + 1) for k in range(8)) + (tvk.RET | 1,), PANEL, 1)])

    def test_the_redraw_ends_it_before_the_title(self):
        """Review 8 LOW 2: the title's setters skip show / hide under a message and its end shows the old badges."""
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16)
        f.call(BADGE_ON, 1)                                 # the old block has a badge
        f.step(1)
        self.redraw(f)
        self.assertEqual(f.word(MSG_TICKS), 1001, "the same block's redraw keeps it")
        f.blocks[6] = tvk.AMP
        f.store(6, 0)
        self.redraw(f)                                      # before the ticker's next run
        self.assertEqual(up(f), None)
        f.call(BADGE_ON, 0)                                 # the redraw's own: the new block has none
        tick(f, 3)
        self.assertEqual(f.byte(BADGE + 0x1D), 0, "none on the new block")
        self.assertEqual(painted(f), ["Amp", LONG])

    def test_the_patched_entry_as_stock(self):
        """Review 9: 0x280adca8 itself runs (no stand-in) with full = 0 and 1, no message, one kept and one ended: at
        either side of its test of r1 the registers and the stack are the stock's. (r2, r3 and r12 the stock sets
        before it reads them.)"""
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, *tvk.KEPT, UC_ARM_REG_SP)

        def run(f, full, stock):
            f.real.add(vk.REDRAW)
            if stock:
                f.u.mem_write(vk.REDRAW, vk.REDRAW_STOCK)
            f.u.ctl_remove_cache(vk.REDRAW, vk.REDRAW + 4)
            ends = []

            def stop(u, a, *_):
                ends.append(a)
                u.emu_stop()
            hooks = [f.u.hook_add(UC_HOOK_CODE, stop, begin=a, end=a) for a in (0x280ADCB6, 0x280ADE84)]
            f.u.mem_write(tvk.STACK - 0x200, bytes(0x200))
            for k, r in enumerate(tvk.KEPT):
                f.u.reg_write(r, 0x1111 * (k + 1))
            for r, v in ((UC_ARM_REG_R0, PANEL), (UC_ARM_REG_R1, full), (UC_ARM_REG_SP, tvk.STACK), (UC_ARM_REG_LR, tvk.RET | 1)):
                f.u.reg_write(r, v)
            f.u.emu_start(vk.REDRAW | 1, tvk.RET, count=1_000_000)
            for h in hooks:
                f.u.hook_del(h)
            sp = f.u.reg_read(UC_ARM_REG_SP)
            return ends, [f.u.reg_read(r) for r in regs], bytes(f.u.mem_read(sp + 0xA4, tvk.STACK - sp - 0xA4))
        for full in (0, 1):
            for what in ("none", "kept", "ended"):
                f = snapfloor([9, 9, 9, 9, 9, 9, 9, 9], LITE16) if what == "none" else self.shown()
                self.assertEqual(live_target(f), f.base + f.syms["vk_redraw"])
                if what == "ended":
                    f.blocks[6] = 380
                    f.u.mem_write(vk.SEL_WORD, struct.pack("<I", 6))
                mine = run(f, full, False)
                self.assertEqual(up(f) is not None, what == "kept")
                self.assertEqual(mine[0], [0x280ADE84 if full else 0x280ADCB6])
                self.assertEqual(mine[1][:2] + [len(mine[2])], [PANEL, full, 36])
                self.assertEqual(mine, run(f, full, True), (full, what))

    def test_what_the_redraw_ends(self):
        def left(change, kind=0):
            f = self.shown()
            change(f)
            self.redraw(f, kind)
            return up(f) is not None
        self.assertTrue(left(lambda f: None))
        self.assertFalse(left(lambda f: (f.blocks.update({6: 380}), f.u.mem_write(vk.SEL_WORD, struct.pack("<I", 6)))), "another block")
        self.assertFalse(left(lambda f: f.u.mem_write(PRESET_IDX, struct.pack("<I", 77))), "another preset")
        self.assertFalse(left(lambda f: f.blocks.update({5: 516})), "another version")
        self.assertFalse(left(lambda f: f.blocks.update({5: tvk.AMP})), "no NAM block")
        self.assertTrue(left(lambda f: f.blocks.update({5: tvk.AMP}), kind=1), "another panel kind: no block's title")

        def stock(f):
            f.u.mem_write(0x20005800, b"DSP Full!\0")
            f.call(SHOW, 0x20005800, 2000)
            f.u.mem_write(vk.SEL_WORD, struct.pack("<I", 6))
        self.assertTrue(left(stock), "a message of the stock's")

    def test_the_text_buffer_holds_the_stocks_copy(self):
        code, syms = vk.load()
        self.assertLessEqual(syms["vk_nt"] + 64, len(code), "MSG_SHOW copies 64 B")

    def test_a_message_of_the_stocks_is_left(self):
        f = self.shown()
        f.u.mem_write(0x20005800, b"Snapshot 3 has no Lite 1\0")   # (as ours but for its end)
        f.call(SHOW, 0x20005800, 2000)
        f.store(6, 0)
        f.draw(0, tvk.AMP)
        self.assertEqual(f.word(MSG_TICKS), 201)
        f.select(5, 0, 380)
        v9.store(f, {n: 0b111 for n in (9, 10, 11, 12)})
        f.step(1)
        self.assertEqual((f.blocks[5], up(f)), (516, "Snapshot 3 has no Lite 1"))

    def test_the_stack_is_8_aligned_at_its_calls(self):
        seen = []
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16)
        for a in (SHOW, END):
            f.u.hook_add(UC_HOOK_CODE, lambda u, a, s, _: seen.append((a, u.reg_read(UC_ARM_REG_SP) % 8)), begin=a, end=a)
        f.step(1)
        f.card(1, change=False)
        self.assertEqual((set(seen), up(f)), ({(SHOW, 0), (END, 0)}, "Snapshot 3 has no Lite 16"))

    def test_the_name_of_a_version_only_number(self):
        """PR 107's title: nam_title (the lite build's code, at the title builder's site) reads the same cache entries
        as the rule. A number that holds versions only has its amp's name in the row, the notice takes its place, a
        title built again under the notice (its Model turned to another such number) shows when the notice ends."""
        import nam_store as NS
        import test_nam_title as TT
        self.addCleanup(TT.LITE.update, on=TT.LITE["on"])
        TT.LITE["on"] = True
        try:
            g = TT.rig()
        except TT.Skip as e:
            self.skipTest(str(e))
        lite = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED"] | 1 << NS.TITLE_KIND_SHIFT | NS.TITLE_VER
        f = v9.floor([v9.SNAP_MODEL], {0: [100, 101, 100, 101, 100, 100, 100, 100]}, now=0)
        v9.store(f, {})
        for n, mask, name in ((100, 0b0010, b"5150 LEAD"), (101, 0b1110, b"PLEXI 59")):     # A2 Lite only; all three
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", lite) + name.ljust(NS.TITLE_NAME - 1, b"\0"))
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, bytes([mask]))

        def built(n, pid):
            """What the title builder makes of the block on number n, over this machine's cache."""
            g.uc.mem_write(NS.TITLE, bytes(f.u.mem_read(NS.TITLE, NS.TITLE_LEN)))
            g.value = n
            return g.run("A", pid), g.buf().decode()
        self.assertEqual(built(100, 380), ("NAMED_JOIN", "5150 LEAD"))
        self.assertEqual(built(101, 516), ("NAMED_JOIN", "PLEXI 59"))
        self.assertNotEqual(built(100, 516)[0], "NAMED_JOIN", "no Lite 16 there")
        title(f, built(100, 380)[1])
        self.assertEqual(painted(f), ["Amp", "5150 LEAD"])
        f.step(1)
        self.assertEqual((f.blocks[5], up(f)), (380, "Snapshots 1, 3, 5-8 have no Lite 16"))
        self.assertEqual(painted(f), ["Snapshots 1, 3, 5-8 have no Lite 16"])
        tick(f, 1001)
        self.assertEqual((up(f), painted(f)), (None, ["Amp", "5150 LEAD"]), "the amp's name back")
        f.step(1)
        painted(f)
        f.u.mem_write(0x20005800, built(101, 380)[1].encode() + b"\0")     # the title's setters under the notice
        f.call(NAME, 0x20005800)
        f.call(NAME_ON, 1)
        f.call(PLACE)
        self.assertEqual(painted(f), [], "nothing of it over the notice")
        tick(f, 1001)
        self.assertEqual((up(f), painted(f)), (None, ["Amp", "PLEXI 59"]))

    @unittest.skipUnless(os.environ.get("HX_VK_NOTICE_PNG"), "HX_VK_NOTICE_PNG: where to write the pictures")
    def test_pictures(self):
        from PIL import Image, ImageDraw, ImageFont
        font = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 29)
        font.set_variation_by_name(b"Light SemiCondensed")
        bold = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 29)
        bold.set_variation_by_name(b"SemiBold SemiCondensed")
        im = Image.open(FRAME).convert("RGB").resize((800, 480))
        icon = im.crop((0, 303, 46, 333))
        f = snapfloor([9, 10, 11, 9, 9, 9, 9, 12], LITE16)
        f.width = lambda s: round((bold if s == "Amp" else font).getlength(s))
        for at, s in ((CATEGORY, "Amp"), (NAME, LONG)):      # (measured again)
            f.u.mem_write(0x20005800, s.encode() + b"\0")
            f.call(at, 0x20005800)
        f.call(PLACE)
        base, _ = os.path.splitext(os.environ["HX_VK_NOTICE_PNG"])
        out = {}

        def picture(what):
            painted(f)
            im = Image.open(FRAME).convert("RGB").resize((800, 480))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 303, 799, 336), fill=0)          # the frame's own title row (nothing else is in it)
            if f.byte(ICON + 0x1D):
                im.paste(icon, (0, 303))
            if f.byte(MSG_ICON + 0x1D):
                d.ellipse((15, 307, 35, 327), outline="white", width=2)
            for s, x, y, colour in f.drawn:                  # (the panel's y 350, its line, is the frame's 300)
                amp = s == "Amp"
                d.text((x, y - 50 + 16), s, font=bold if amp else font, anchor="ls",
                       fill=(127, 100, 255) if amp else (colour >> 16 & 255, colour >> 8 & 255, colour & 255))
            im.save(f"{base}-{what}.png")
            out[what] = im.tobytes()
        picture("before")
        f.step(1)
        picture("shown")
        tick(f, 1001)
        picture("after")
        self.assertEqual(out["after"], out["before"])
        self.assertNotEqual(out["shown"], out["before"])


if __name__ == "__main__":
    unittest.main()
