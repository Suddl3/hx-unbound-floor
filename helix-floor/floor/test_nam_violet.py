"""Emulator test of NAM_VIOLET (Look A's nam_note_violet variant: look_panel.c built with -DNAM_RAIL -DFULL_NOTE
-DNAM_VIOLET) on a built image, and of the NAM bar's cards following the highlighted tab (any NAM_AMP_LIST build).

  HX_FLOOR_NOTE=<NAM_VIOLET=1 build> HX_FLOOR_HXF=<stock 3.80 .hxf> HX_FLOOR_NAMRAIL=<the same build> python test_nam_violet.py

The home view (test_full_note's harness: the stock home paint stood in): the selected block's knob panel colours, and the
header module's block tiles drawn by its own lh_paint, then again by violet_tiles. The model list (test_nam_rail's
harness): the rail's NAM row, the rail's NAM sign (lp_picture over a stand-in for the stock picture paint), and the
bar's tabs. Needs your own images (nothing of them is shipped).
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import amp_list as al  # noqa: E402
import look_panel as lp  # noqa: E402
import test_full_note as TF  # noqa: E402
import test_nam_rail as TR  # noqa: E402

from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,  # noqa: E402
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

VIOLET, VIOLET_DIM = 0x7F66FF, 0x332966
TITLE_SIGN, TITLE_STATE, AMP_SIGN = 0x281B899C, 0x28030000, 0x175      # the title's picture widget, the title row's state
RED, RED_DIM, PINK, PINK_DIM = 0xFF0000, 0x660000, 0xF12F91, 0x8F4168


def c5(r, g, b):
    return r << 10 | g << 5 | b


VIOLET5, RED5 = c5(15, 12, 31), c5(31, 0, 0)
PICTURE_AT, STOCK_PICTURE = 56, 0x2808E574
VALUES, SLIDERS, TITLE_TEXTS, TOP_RECTS = 0x281B8FF0, 0x281B9200, 0x281B8ACC, 0x281B8914
TITLE_PICTURES, CATEGORY_ICONS = 0x281B899C, 0x28189164
LH, ICONS, SETTINGS = 0x1008CD00, 0x29A00000, 0x20098200
SET_TEXT, SET_SLIDER, SET_SLIDER_DIM, SET_SLIDER_MID, SET_RECT = 0x2808E080, 0x2808DD50, 0x2808DC90, 0x2808DCC0, 0x2808EA84
SET_VALUE, SET_TOP, SET_MARKER = 0x280CDE4C, 0x280CD420, 0x280CD438   # (value i, colour); (colour); (colour)
LDR_PC_PC = 0xF000F8DF
NAM_PIDS, AMP_PID = (380, 383, 516, 517, 572, 768), 100     # (100: a stock amp's preset id, any not NAM's)
AMP_IMAGE = 40                                              # the slots' frame picture (the store's colour table's index)


def list_variant():
    """the NAM variant of HX_FLOOR_NAMRAIL's far part (nam, nam_note or nam_note_violet)"""
    im = TR.entry0()
    w, q = [(w, q) for a, w, q in al.look_blob(im)[1] if a == lp.FAR_VA][0]
    return next((t for t in ("nam", "nam_note", "nam_note_violet", "nam_browse", "nam_note_browse", "nam_note_violet_browse") if os.path.exists(lp.variant_paths(t)[2])
                 and TR.variant_md5(im.b[q:q + 4 * w], t) == TR.places(t)[1]), "")


HOME = unittest.skipUnless(TF.BUILD, "HX_FLOOR_NOTE (a NAM_VIOLET=1 build) not set")
LIST = unittest.skipUnless(TR.STOCK_HXF and TR.BUILD, "HX_FLOOR_HXF and HX_FLOOR_NAMRAIL not set")


class Home(TF.Floor):
    """the home view with the header's own lh_paint between lp_home and the stock paint (stood in), two blocks in path
    1's row: slots 3 and 5, the store's colour for their frame picture Amp's red"""

    def __init__(self):
        super().__init__()
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(TF.BUILD)
        self.tag = self.tag_of(sm.Image(sm.pa.get_entry_swapped(data, 0)))
        self.w32(lp.VA + 148, LH | 1)                           # as look_boot.c wires it: lp_home -> the header's
        self.w32(LH + 4, TF.OLDP | 1)                           # lh_paint (its entry) -> the stock paint (stood in)
        self.w32(LH + 76, SETTINGS)                             # the meter's settings: Focus View off
        self.w32(lp.VA + lp.SETTINGS_BYTES_AT, SETTINGS)
        self.w32(LH + 72, 1)                                    # tiles on
        self.dirty = []                                         # the screen lock, unlock and dirty mark: stubbed
        for at in (0x2808EE38, 0x2808EE44, 0x2808EE28):
            self.u.hook_add(UC_HOOK_CODE, self.screen_stub, begin=at, end=at)
        icons = bytearray(5120)
        icons[0:4] = b"HXPI"
        struct.pack_into("<HHHHH", icons, 4, 36, 1024, 0, 0, 0)
        struct.pack_into("<H", icons, 12, 1)
        for pid in range(1024):
            struct.pack_into("<H", icons, 144 + 2 * pid, 0xFFFF)
        for pid in NAM_PIDS + (AMP_PID,):
            struct.pack_into("<H", icons, 144 + 2 * pid, 0)     # a picture each
        struct.pack_into("<H", icons, 1912, 380)
        struct.pack_into("<H", icons, 2304 + 2 * AMP_IMAGE, RED5)
        struct.pack_into("<H", icons, 2304 + 2 * (AMP_IMAGE + 1), RED5)
        icons[16 + (AMP_IMAGE + 1) // 8] |= 1 << ((AMP_IMAGE + 1) & 7)     # image AMP_IMAGE + 1: the bypassed frame
        self.u.mem_write(ICONS, bytes(icons))
        self.images = {3: AMP_IMAGE, 5: AMP_IMAGE}

    def screen_stub(self, uc, a, s, _):
        if a == 0x2808EE28:
            self.dirty.append(uc.reg_read(UC_ARM_REG_R0))
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def slots(self):
        if self.images is None:                                 # test_full_note's slots (its note's row)
            return super().slots()
        for k in range(32):
            w = TF.HOME_VIEW + 0x64 + 0x4C0 * (k >> 4) + 0x4C * (k & 15)
            on = k in self.images
            self.u.mem_write(w + 0x1D, bytes([1 if on else 0]))
            if on:
                self.w32(w, self.images[k])
                self.w32(w + 0xC, 103 + 85 * k + 24)
                self.w32(w + 0x10, TF.P1_Y + 24)
                self.w32(w + 0x14, 48)
                self.w32(w + 0x18, 48)
                self.u.mem_write(w + 0x1C, b"\x04")

    def paint(self):
        """one home paint as the render loop calls it: (frame, view), into the buffer it is on, then the swap"""
        self.slots()
        u, n = self.u, self.u32(TF.PAINT_FRAME) & 1
        u.reg_write(UC_ARM_REG_R0, TF.FB0 + TF.FB_SIZE * n)
        u.reg_write(UC_ARM_REG_R1, TF.HOME_VIEW)
        u.reg_write(UC_ARM_REG_SP, TF.STACK)
        u.reg_write(UC_ARM_REG_LR, TF.RET | 1)
        u.ctl_flush_tb()
        u.emu_start(self.places["lp_home"] | 1, TF.RET, count=40_000_000)
        assert u.reg_read(UC_ARM_REG_PC) == TF.RET and u.reg_read(UC_ARM_REG_SP) == TF.STACK
        self.w32(TF.PAINT_FRAME, n ^ 1)
        return n

    def blocks(self, nam_at, amp_at):
        """a NAM A2 Full and a stock amp in path 1's slots (block ids slot + 1)"""
        self.pids = {nam_at + 1: 383, amp_at + 1: AMP_PID}

    def stock_colours(self, full, dim):
        """the panel's colours as the stock's setters leave them for the selected block's category"""
        for i in range(6):
            self.w32(VALUES + 0x30 * i + 0x1C, 0xFF000000 | full)
            self.w32(SLIDERS + 0x5C * i + 0x1C, 0xFF000000 | full)
            self.w32(SLIDERS + 0x5C * i + 0xC, 0xFF000000 | dim)
            self.w32(SLIDERS + 0x5C * i + 0x10, 0xFF000000 | dim)
        for i in range(3):
            self.w32(TITLE_TEXTS + 0x30 * i + 0x1C, 0xFF000000 | (PINK if full == RED else full))
        self.w32(TOP_RECTS, 0xFF000000 | dim)
        self.w32(TOP_RECTS + 0x1C, 0xFF000000 | full)

    def panel_colours(self):
        return ([self.u32(VALUES + 0x30 * i + 0x1C) & 0xFFFFFF for i in range(6)],
                [self.u32(SLIDERS + 0x5C * i + 0x1C) & 0xFFFFFF for i in range(6)],
                [self.u32(SLIDERS + 0x5C * i + 0xC) & 0xFFFFFF for i in range(6)],
                [self.u32(TITLE_TEXTS + 0x30 * i + 0x1C) & 0xFFFFFF for i in range(3)],
                self.u32(TOP_RECTS) & 0xFFFFFF, self.u32(TOP_RECTS + 0x1C) & 0xFFFFFF)

    def call(self, fn, *args):
        """stock code fn(args) as its callers run it"""
        u = self.u
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
            u.reg_write(r, v & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_SP, TF.STACK)
        u.reg_write(UC_ARM_REG_LR, TF.RET | 1)
        u.ctl_flush_tb()
        u.emu_start(fn | 1, TF.RET, count=1_000_000)
        assert u.reg_read(UC_ARM_REG_PC) == TF.RET and u.reg_read(UC_ARM_REG_SP) == TF.STACK

    def stock_sets(self, full, dim, title):
        """the panel's colours set as the stock sets them on a block change: through its own setters (the knobs' value
        texts by the knob routine's 0x280cde4c, the top line and the page marker by the panel build's 0x280cd420 and
        0x280cd438)"""
        for i in range(6):
            self.call(SET_VALUE, i, 0xFF000000 | full)
            self.call(SET_SLIDER, SLIDERS + 0x5C * i, 0xFF000000 | full)
            self.call(SET_SLIDER_DIM, SLIDERS + 0x5C * i, 0xFF000000 | dim)
            self.call(SET_SLIDER_MID, SLIDERS + 0x5C * i, 0xFF000000 | dim)
        for i in range(3):
            self.call(SET_TEXT, TITLE_TEXTS + 0x30 * i, 0xFF000000 | title)
        self.call(SET_TOP, 0xFF000000 | dim)
        self.call(SET_MARKER, 0xFF000000 | full)

    def tile(self, n, k):
        """slot k's tile in buffer n: (underline middle pixel, ring pixel above the frame, dot's middle pixel)"""
        f = self.frame(n)
        x, y = 103 + 85 * k, TF.P1_Y
        return f[(y + 44) * 800 + x + 20], f[(y - 2) * 800 + x + 24], f[(y + 6) * 800 + x + 6]


@HOME
class TestHomeViolet(unittest.TestCase):
    def test_variant(self):
        self.assertIn(Home().tag, ("nam_note_violet", "nam_note_violet_browse"), "HX_FLOOR_NOTE is not a NAM_VIOLET=1 build")

    def test_panel_on_a_nam_and_an_amp(self):
        f = Home()
        f.blocks(3, 5)
        f.selected = 4                                          # (path 1's slot 3)
        f.stock_colours(RED, RED_DIM)
        f.paint()
        self.assertEqual(f.panel_colours(), ([VIOLET] * 6, [VIOLET] * 6, [VIOLET_DIM] * 6, [VIOLET] * 3, VIOLET_DIM,
                                             VIOLET), "a NAM block: violet")
        f.selected = 6                                          # the Amp
        f.stock_colours(RED, RED_DIM)
        f.paint()
        self.assertEqual(f.panel_colours(), ([RED] * 6, [RED] * 6, [RED_DIM] * 6, [PINK] * 3, RED_DIM, RED),
                         "a stock Amp: as the stock set it")
        for full, dim in ((0x00FF00, 0x006600), (0xF12F91, 0x8F4168)):      # other categories (IR's own pink too)
            f.stock_colours(full, dim)
            f.paint()
            self.assertEqual(f.panel_colours()[1], [full] * 6)

    def test_stock_setters(self):
        """the stock's own setters, once the first paint hooked them: a NAM block's words violet from the setting on, a
        stock Amp's (and a NAM's other colours, and a widget outside the panel) as set; the same block's model NAM, then
        a stock amp, then NAM again"""
        f = Home()
        f.blocks(3, 5)
        f.selected = 6
        f.paint()
        for at in (SET_TEXT, SET_SLIDER, SET_SLIDER_DIM, SET_SLIDER_MID, SET_RECT):
            self.assertEqual(f.u32(at), LDR_PC_PC, hex(at))
            self.assertEqual(f.u32(at + 4), f.places["violet_" + {SET_TEXT: "text", SET_SLIDER: "slider",
                             SET_SLIDER_DIM: "slider_dim", SET_SLIDER_MID: "slider_mid", SET_RECT: "rect"}[at]] | 1)
        violet = ([VIOLET] * 6, [VIOLET] * 6, [VIOLET_DIM] * 6, [VIOLET] * 3, VIOLET_DIM, VIOLET)
        amp = ([RED] * 6, [RED] * 6, [RED_DIM] * 6, [PINK] * 3, RED_DIM, RED)
        f.stock_sets(RED, RED_DIM, PINK)
        self.assertEqual(f.panel_colours(), amp, "a stock Amp selected")
        f.selected = 4
        f.dirty.clear()
        f.stock_sets(RED, RED_DIM, PINK)
        self.assertEqual(f.panel_colours(), violet, "a NAM block selected")
        f.selected = 6
        f.stock_sets(RED, RED_DIM, PINK)
        self.assertEqual(f.panel_colours(), amp, "back to the stock Amp")
        f.selected = 4
        f.stock_sets(0x00FF00, 0x006600, 0x00FF00)
        self.assertEqual(f.panel_colours()[1], [0x00FF00] * 6, "a colour not Amp's or IR's: as set")
        for pid, want in ((383, violet), (AMP_PID, amp), (516, violet)):     # block 4's model changed in the list
            f.pids[4] = pid
            f.stock_sets(RED, RED_DIM, PINK)
            self.assertEqual(f.panel_colours(), want, pid)
        f.call(SET_TEXT, 0x281897CC, 0xFFFF0000)                         # the rail's first category text
        self.assertEqual(f.u32(0x281897CC + 0x1C) & 0xFFFFFF, RED, "outside the panel: as set")
        hooked = [f.u32(a) for a in (SET_TEXT, SET_RECT)]
        f.paint()
        self.assertEqual([f.u32(a) for a in (SET_TEXT, SET_RECT)], hooked, "hooked once")

    def test_tiles(self):
        f = Home()
        f.blocks(3, 5)
        f.selected = 4
        n = f.paint()
        nam, amp = f.tile(n, 3), f.tile(n, 5)
        self.assertEqual(nam[0], VIOLET5, "the NAM's underline")
        self.assertEqual(nam[1], VIOLET5, "the selected NAM's ring")
        self.assertEqual(nam[2], VIOLET5, "the NAM's dot")
        self.assertEqual((amp[0], amp[2]), (RED5, RED5), "the Amp's underline and dot")
        self.assertNotIn(amp[1], (VIOLET5, RED5), "no ring on the Amp")
        f.selected = 6
        n = f.paint()
        nam, amp = f.tile(n, 3), f.tile(n, 5)
        self.assertEqual((nam[0], nam[2]), (VIOLET5, VIOLET5))
        self.assertNotIn(nam[1], (VIOLET5, RED5), "no ring on the NAM")
        self.assertEqual(amp, (RED5, RED5, RED5), "the selected Amp: red")
        f.images[3] = AMP_IMAGE + 1                             # the NAM bypassed: grey, as every bypassed block
        n = f.paint()
        self.assertNotIn(f.tile(n, 3)[0], (VIOLET5, RED5))
        f.selected = 4
        n = f.paint()
        self.assertEqual(f.tile(n, 3)[1], VIOLET5, "the selected bypassed NAM's ring keeps the colour: violet")
        self.assertNotIn(f.tile(n, 3)[0], (VIOLET5, RED5))

    def test_tiles_in_focus_view(self):
        """Focus View on: an empty slot selected shows the chain, violet as with it off; a block has the scene, and no
        tile on it, also when Home turned Focus View on in the middle of the paint"""
        f = Home()
        f.blocks(3, 5)
        f.pids[2] = 0xFFFFFFFF                                  # slot 1: empty
        f.selected = 2
        want = f.tile(f.paint(), 3), f.tile(f.paint(), 5)
        self.assertEqual((want[0][0], want[1][0]), (VIOLET5, RED5))
        blank = lambda: f.u.mem_write(TF.FB0, bytes(2 * TF.FB_SIZE))  # noqa: E731
        blank()
        f.u.mem_write(SETTINGS + 2, b"\1")
        n = f.paint()
        self.assertEqual((f.tile(n, 3), f.tile(n, 5)), want, "the chain behind an empty slot")
        self.assertEqual(f.u.mem_read(SETTINGS + 2, 1), b"\1", "Focus View stays on")
        f.selected = 4
        blank()
        n = f.paint()
        self.assertEqual((f.tile(n, 3), f.tile(n, 5)), ((0, 0, 0), (0, 0, 0)), "a block selected: the scene")
        blank()
        f.u.mem_write(SETTINGS + 2, b"\0")
        f.u.hook_add(UC_HOOK_CODE, lambda u, *_: u.mem_write(SETTINGS + 2, b"\1"), begin=TF.OLDP, end=TF.OLDP)
        n = f.paint()
        self.assertEqual((f.tile(n, 3), f.tile(n, 5)), ((0, 0, 0), (0, 0, 0)), "Home pressed in the paint: the scene")

    def test_tiles_steady(self):
        """the stock drawing the row afresh each paint (its full paint: the paths' area blanked): the same pixels each
        time, the dot as the header draws it over black but violet, the Amp's red"""
        f = Home()
        f.blocks(3, 5)
        f.selected = 4
        frames = []
        for _ in range(4):
            self.assertEqual(f.u.mem_read(TF.FULL, 1), b"\x00")
            f.redraw()
            frames.append(f.frame(f.paint()))
        self.assertEqual(frames[2:], frames[:2])
        x, y = 103 + 85 * 3, TF.P1_Y
        dot = [frames[0][(y + 4) * 800 + x + 4 + i] for i in range(6)]          # its top row: weights 0 9 15 15 9 0
        cover = lambda n: c5((15 * n + 8) >> 4, (12 * n + 8) >> 4, (31 * n + 8) >> 4)  # noqa: E731
        self.assertEqual(dot[1:5], [cover(9), cover(15), cover(15), cover(9)])

    def test_note_violet(self):
        f = Home()
        f.images = None
        f.full_preset()
        f.paint()
        f.paint()
        ink = c5(15 * 3 // 4, 12 * 3 // 4, 31 * 3 // 4)
        self.assertTrue(any(v == ink for v in f.frame(0)[60 * 800:340 * 800]), "Used by NAM Full in violet")


class List(TR.Floor):
    """test_nam_rail's model list, with a stand-in for the stock's picture paint (a red sign: full, half and white)"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.sign, self.signs = RED5, True                     # (signs False: the stand-in draws nothing)
        self.u.hook_add(UC_HOOK_CODE, self.picture, begin=STOCK_PICTURE, end=STOCK_PICTURE)

    def picture(self, uc, a, size, _):
        """in place of the stock picture paint, which stock_picture enters past its push {r4-r6, lr} and sub sp, #0x18:
        a 24 x 24 sign, then back to lp_picture as the stock's pop would"""
        canvas, w = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R2)
        x, y = self.u32(w + 0xC) - 12, self.u32(w + 0x10) - 12
        half = (self.sign >> 10 & 31) // 2 << 10 | (self.sign >> 5 & 31) // 2 << 5 | (self.sign & 31) // 2
        for j in range(24 if self.signs else 0):
            self.u.mem_write(canvas + ((y + j) * 800 + x) * 2,
                             struct.pack("<24H", *([self.sign] * 12 + [half] * 6 + [0x7FFF] * 6)))
        sp = uc.reg_read(UC_ARM_REG_SP) + 0x18
        r4, r5, r6, lr = struct.unpack("<4I", self.rd(sp, 16))
        for r, v in ((UC_ARM_REG_R4, r4), (UC_ARM_REG_R5, r5), (UC_ARM_REG_R6, r6)):
            uc.reg_write(r, v)
        uc.reg_write(UC_ARM_REG_SP, sp + 16)
        uc.reg_write(UC_ARM_REG_PC, lr)

    def draw_sign(self, row):
        """lp_picture on rail row `row`'s sign (24 x 24 at (8, 58 + 33 row)): its full, half and white pixels after"""
        w = CATEGORY_ICONS + 0x24 * row
        x, y = 8, 58 + 33 * row
        self.w32(w + 0xC, x + 12)
        self.w32(w + 0x10, y + 12)
        self.w32(w + 0x14, 24)
        self.w32(w + 0x18, 24)
        self.u.mem_write(w + 0x1C, b"\x04\x01")
        self.call(lp.VA + PICTURE_AT, TR.FRAME, 0, w)
        return [struct.unpack("<H", self.rd(TR.FRAME + ((y + 5) * 800 + x + i) * 2, 2))[0] for i in (0, 14, 20)]

    def draw_title(self, pid, waits, state):
        """lp_picture on the title's sign (28 x 28 at (8, 303)) with block model pid selected: its full pixel after"""
        w = TITLE_SIGN

        def desc():                                             # the block's description, for any caller
            self.u.mem_write(self.regs(3)[2], b"\0" + struct.pack("<I", pid))
            self.r0(0)
        self.stubs[0x28148CCC] = desc
        self.u.mem_write(TR.MARKS + 6, bytes([waits]))
        self.w32(TITLE_STATE, state and AMP_SIGN << 16 | state)
        self.w32(w, AMP_SIGN)
        self.w32(w + 0xC, 20)
        self.w32(w + 0x10, 315)
        self.w32(w + 0x14, 24)
        self.w32(w + 0x18, 24)
        self.u.mem_write(w + 0x1C, b"\x04\x01")
        self.call(lp.VA + PICTURE_AT, TR.FRAME, 0, w)
        return struct.unpack("<H", self.rd(TR.FRAME + ((303 + 5) * 800 + 8) * 2, 2))[0]

    def cards(self, skip=()):
        """the grid's eight cards as drawn (their insides), but those in skip"""
        out = []
        for i in range(8):
            x, y = 198 + 150 * (i & 3), 58 + 138 * (i >> 2)
            out.append(None if i in skip else
                       b"".join(self.rd(TR.FRAME + ((y + j) * 800 + x + 6) * 2, 2 * 134) for j in range(6, 128)))
        return out


@LIST
class TestListViolet(unittest.TestCase):
    def test_rail_rows(self):
        f = List(TR.CAPS)
        f.open(0, 12, 2, top=7)
        rows = {t: c for t, _, c in f.rail()}
        if "NAM" not in rows:
            self.skipTest("no NAM row shown")
        self.assertEqual(rows["NAM"], VIOLET if "violet" in list_variant() else f.colour(12))
        self.assertEqual((rows["Amp"], rows["Amp+Cab"], rows["Preamp"]), (f.colour(12), f.colour(11), f.colour(14)))

    def test_signs(self):
        f = List(TR.CAPS)
        f.open(0, 12, 2, top=7)
        rows = [t for t, _, _ in f.rail()]
        if "violet" not in list_variant():
            self.skipTest("not a NAM_VIOLET build")
        nam, amp = rows.index("NAM"), rows.index("Amp")
        full, half, white = f.draw_sign(nam)
        self.assertEqual((full, half, white), (VIOLET5, c5(7, 6, 15), 0x7FFF), "NAM's sign: violet, its shade too")
        self.assertEqual(f.draw_sign(amp), [RED5, c5(15, 0, 0), 0x7FFF], "Amp's sign: as drawn")
        f.sign = c5(29, 3, 4)                                   # the signs' own red, as a Floor shows it (0xef1821)
        self.assertEqual(f.draw_sign(nam), [VIOLET5, c5(7, 5, 14), 0x7FFF],      # (its half, 14 1 2, is within pure
                         "NAM's sign in the signs' red: violet")                    # red's family, so tinted from it)
        self.assertEqual(f.draw_sign(amp), [c5(29, 3, 4), c5(14, 1, 2), 0x7FFF], "Amp's: as drawn")

    def test_title_sign(self):
        """the title's sign: a NAM block's violet; while a model waits (Browsing) that one's: a stock amp's red on a NAM
        block, a NAM model's violet on a stock amp"""
        f = List(TR.CAPS)
        f.open(0, 12, 2, top=7)
        if "violet" not in list_variant() or f.u32(TR.MARKS) != 0x31575242:
            self.skipTest("not a NAM_VIOLET build with Browsing")
        self.assertEqual(f.draw_title(380, 0, 0), VIOLET5)
        self.assertEqual(f.draw_title(12, 0, 0), RED5)
        self.assertEqual(f.draw_title(380, 1, 0), RED5, "a stock amp waits on a NAM block")
        self.assertEqual(f.draw_title(12, 1, 4), VIOLET5, "a NAM model waits on a stock amp")
        self.assertEqual(f.draw_title(380, 1, 4), VIOLET5)


@LIST
class TestBarCards(unittest.TestCase):
    """In NAM's bar the cards show the highlighted tab's own first cards (its part of the list), as down shows them:
    nothing chosen, picked or moved; down goes to the tab's first card; an empty tab shows no card, only a line"""

    def test_cards_follow_the_tab(self):
        caps = {n: ("lite", f"Cap {n:02d}") for n in range(1, 21)}
        caps.update({30: ("pedal", "Ped 30"), 31: ("pedal", "Ped 31")})
        kinds = {n: 1 if n <= 10 else 2 for n in range(1, 21)}         # 10 amps, 10 amp + cab, 2 pedals, the blocks
        f = List(caps, kinds=kinds)
        self.assertEqual(f.tabs()[0], ["Amps", "Amp+Cab", "Pedals", "Other"])
        counts = [10, 10, 2, 5]
        f.open(0, 12, 2, top=7)
        f.key(TR.RIGHT)
        seen = []
        for t in range(4):
            while f.state()["col"] != 1:                        # up into the bar, to its first tab by the turn
                f.key(TR.UP)                                    # (which stays in the bar), then right to tab t
            for _ in range(3):
                f.turn(-1)
            for _ in range(t):
                f.key(TR.RIGHT)
            self.assertEqual((f.state()["col"], f.u32(f.places["nam_tab"])), (1, t))
            before = f.state()
            f.picks.clear()
            f.paint()
            bar = f.cards()
            self.assertEqual(f.picks, [], "nothing picked")
            self.assertEqual(f.state(), before, "the stock's choice and page unchanged")
            blank = [i for i, c in enumerate(bar) if not any(c)]
            self.assertEqual(blank, list(range(min(counts[t], 8), 8)), f"tab {t}: its own cards, the rest blank")
            s = f.key(TR.DOWN)
            self.assertEqual((s["col"], s["chosen"], s["mtop"]), (2, 0, 0), t)
            self.assertEqual(f.cards((0,)), [None if i == 0 else c for i, c in enumerate(bar)],
                             f"tab {t}: the bar showed what down shows")
            seen.append(bar)
        self.assertEqual(len({tuple(c) for c in seen}), 4, "four tabs, four sets of cards")
        while f.state()["col"] != 1:
            f.key(TR.UP)
        for t in (2, 1, 0):                                     # back left tab by tab
            f.key(TR.LEFT)
            f.paint()
            self.assertEqual(f.cards(), seen[t], t)
        s = f.key(TR.LEFT)
        self.assertEqual(s["col"], 0, "left of the first tab: the rail")
        s = f.key(TR.RIGHT)                                     # and into the models again
        self.assertEqual(s["col"], 2)

    def test_rail_preview_is_the_tab_right_opens(self):
        """NAM only highlighted in the rail: the cards and the lit tab are those going right opens (the default tab
        here, Amp+Cab), not the whole list; also after the bar was left on another tab"""
        caps = {n: ("lite", f"Cap {n:02d}") for n in range(1, 21)}
        caps.update({30: ("pedal", "Ped 30"), 31: ("pedal", "Ped 31")})
        kinds = {n: 1 if n <= 10 else 2 for n in range(1, 21)}         # 10 amps first: the whole list starts with them
        f = List(caps, kinds=kinds)
        f.open(0, 12, 2, top=7)
        f.paint()
        rail, strip = f.cards(), self.strip(f)
        s = f.key(TR.RIGHT)
        self.assertEqual((s["col"], s["chosen"], f.u32(f.places["nam_tab"])), (2, 0, TR.AMPCAB))
        self.assertEqual(f.cards((0,)), [None if i == 0 else c for i, c in enumerate(rail)],
                         "the rail showed Amp+Cab's cards, as right shows them")
        self.assertEqual(self.strip(f), strip, "the rail lit Amp+Cab's tab, as right lights it")
        f.key(TR.UP)                                            # to the bar, Pedals, then left tab by tab to the rail
        f.key(TR.RIGHT)
        self.assertEqual((f.state()["col"], f.u32(f.places["nam_tab"])), (1, TR.PEDALS_TAB))
        for _ in range(3):
            s = f.key(TR.LEFT)
        self.assertEqual(s["col"], 0)
        f.paint()
        self.assertEqual((f.cards(), self.strip(f)), (rail, strip), "back on the rail: what right opens again")
        s = f.key(TR.RIGHT)
        self.assertEqual((s["col"], f.u32(f.places["nam_tab"])), (2, TR.AMPCAB))

    @staticmethod
    def strip(f):
        """the tab strip above the cards as drawn"""
        return b"".join(f.rd(TR.FRAME + (y * 800 + 198) * 2, 2 * 600) for y in range(11, 44))

    def test_empty_tab(self):
        """A tab with no capture: no card, the line "No captures of this kind" where they would be"""
        f = List({1: ("lite", "A"), 4: ("lite", "B")}, kinds={1: 1, 4: 1})
        f.open(0, 12, 2, top=7)
        f.key(TR.RIGHT)                                         # into NAM: the default tab, empty: its bar
        self.assertEqual((f.state()["col"], f.u32(f.places["nam_tab"])), (1, TR.AMPCAB))
        f.paint()
        grounds = [struct.unpack("<%dH" % (len(c) // 2), c).count(c5(2, 3, 4)) for c in f.cards()]
        self.assertEqual(grounds, [0] * 8, "no card (no card's ground)")
        line = f.rd(TR.FRAME + 180 * 1600, 20 * 1600)
        self.assertTrue(any(line), "the line is drawn")

    def test_up_from_the_first_line(self):
        """up from a card on the first line: the bar on its tab, the same page still shown"""
        f = List(TR.CAPS, kinds=TR.KINDS)
        f.open(0, 12, 2, top=7)
        f.key(TR.RIGHT)
        f.key(TR.RIGHT)
        f.paint()
        before = f.cards((1,))                                  # (the chosen card: highlighted)
        s = f.key(TR.UP)
        self.assertEqual((s["col"], s["type"], f.u32(f.places["nam_tab"])), (1, 2, TR.AMPCAB))   # (the default tab)
        f.paint()
        self.assertEqual(f.cards((1,)), before)


if __name__ == "__main__":
    unittest.main()
