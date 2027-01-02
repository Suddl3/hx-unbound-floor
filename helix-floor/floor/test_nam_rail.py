"""Emulator test of NAM as a row of Look A's category rail (look_panel.c built with -DNAM_RAIL: the far part of the
NAM_AMP_LIST builds, m4/look_a_nam.json), on a built image, with the stock's own code running: its view build
(0x280cc1bc), its key routine (0x280cb231) and its turn routine (0x280cb749) behind Look A's, its rail, type and model
fills, the amp list module's fill. Stubbed: the screen locks, the paint request, the selected block (DSP 0, a block
of path 1), the favorites' store (three), the path query of the list view's scroll arrows, the event post the
types' column makes, and the card's sector read and its mutex (the icon store header's kind table: TestKindTabs).

  HX_FLOOR_HXF=<stock 3.80 .hxf> HX_FLOOR_NAMRAIL=<NAM_AMP_LIST=1 --mix SMNLFIV build> python test_nam_rail.py

Needs your own images (nothing of them is shipped).
"""
import json
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import amp_list as al  # noqa: E402
import settings  # noqa: E402
import look_panel as lp  # noqa: E402
import nam_store as NS  # noqa: E402
FILTER_OFF = 1 << settings.registry("ir_filter.enabled").lsb     # pack word 58's filter bit set: the filter Off

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_XPSR  # noqa: E402

STOCK_HXF = os.environ.get("HX_FLOOR_HXF")
BUILD = os.environ.get("HX_FLOOR_NAMRAIL")
NEED = unittest.skipUnless(STOCK_HXF and BUILD, "HX_FLOOR_HXF (stock) and HX_FLOOR_NAMRAIL (the build) not set")
STACK, RET, EV, FRAME, OLD = 0x20080000, 0x20098000, 0x28700000, 0x285A3F50, 0x20098010
VIEW, CATS, TYPES, MODELS = 0x28188EB8, 0x281897CC, 0x28189C14, 0x28189FF4
CTOR, FILL_RAIL, FILL_TYPES, FILL_MODELS = 0x280CC1BC, 0x280C9490, 0x280C9658, 0x280C9798
KEYS_STOCK, TURN_STOCK, TURN_SLOT, KEYS_SLOT = 0x280CB231, 0x280CB749, 0x28188EC0, 0x28188EDC
TYPE_BITS, CAT_INFO = 0x284E6660, 0x280F87D4
MODEL_TABLE, MODEL_COUNTS = 0x28134220, 0x28134350
SEL, REPAINT = 0x281043E8, 0x2808A060
LOCKS = (0x2808EE38, 0x2808EE44, 0x2808EE28, 0x2808EE50, 0x28156C78)
BODY, GET_PARAM, ADJUST, UI_ADD = 0x28148908, 0x2813AAB8, 0x2814B134, 0x2808C1E4
EMMC_READ, TRYLOCK, MUNLOCK = 0x1000504C, 0x28156C90, 0x281569F8
TAB_NAMES = ("Amps", "Amp+Cab", "Pedals", "Other", "Blocks")    # nam_tab's values (look_panel.c nam_tab_names)
AMPS, AMPCAB, PEDALS_TAB, OTHER, BLOCKS = range(5)
UP, DOWN, LEFT, RIGHT = 8, 9, 10, 11
PRESS = 19                                                       # the joystick's press
RAIL = ["None", "Favorites", "Distortion", "Dynamics", "EQ", "Modulation", "Delay", "Reverb", "Pitch/Synth", "Filter",
        "Wah", "Amp+Cab", "Amp", "NAM", "Preamp", "Cab", "IR", "Volume/Pan", "Send/Return", "Looper"]
NAM_ROW = 13


def places(tag):
    """Look A's NAM variant (nam, or nam_note with NAM_FULL_NOTE too): its places and its far part's MD5"""
    with open(lp.variant_paths(tag)[2], encoding="utf-8") as fh:
        man = json.load(fh)
    return {k: int(v, 16) for k, v in man["places"].items()}, man["parts"]["far"]["md5"]


def variant_md5(far, tag):
    """the far part's MD5 as built (the note_locked word the build writes put back to 0)"""
    import hashlib
    pl = places(tag)[0]
    far = bytearray(far)
    if "note_locked" in pl:
        o = pl["note_locked"] - lp.FAR_VA
        far[o:o + 4] = bytes(4)
    return hashlib.md5(bytes(far)).hexdigest()


_E0 = {}


def entry0():
    if BUILD not in _E0:
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(BUILD)
        _E0[BUILD] = sm.Image(sm.pa.get_entry_swapped(data, 0))
    return _E0[BUILD]


def kind_header(kinds, marker=380):
    """the icon store header's first five sectors: "HXPI", the NAM marker, kinds {number: kind} at 2176"""
    h = bytearray(al.KSECS * 512)
    h[0:4] = b"HXPI"
    struct.pack_into("<HH", h, 4, 36, 1024)
    struct.pack_into("<H", h, al.NAM_MARK, marker)
    for n, k in kinds.items():
        h[al.KIND_TAB + n - 1] = k
    return bytes(h)


class Floor:
    def __init__(self, caps, bits=0xF, nam_bits=0x7, kinds=None):
        import hashlib
        im = entry0()
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000), (0x50000000, 0x10000)):
            u.mem_map(b, s)
        for _, p, l, d, _ in im.segs:
            u.mem_write(d, bytes(im.b[p:p + l]))
            if d < 0x28156D20 < d + l:                   # a reset-copy blob past stock segment 2 (as test_full_note):
                u.mem_write(0x28156D20, bytes(d + l - 0x28156D20))  # the reset code zeroes it after the copy
        blob = al.look_blob(im)
        for a, w, q in blob[1]:                          # Look A's reset copy, the amp list's veneers with it
            u.mem_write(a, bytes(im.b[q:q + 4 * w]))
        if os.environ.get("NAMRAIL_FRESH") == "1":            # (while working on look_panel.c: the parts as just built)
            self.places, _ = places("nam")
            self.tag = "nam"
            for a, path in zip((lp.VA, lp.FAR_VA), lp.variant_paths("nam")[:2]):
                u.mem_write(a, open(path, "rb").read())
        else:
            far = [q for a, w, q in blob[1] if a == lp.FAR_VA][0]
            w = [w for a, w, q in blob[1] if a == lp.FAR_VA][0]
            got = hashlib.md5(im.b[far:far + 4 * w]).hexdigest()
            # (with NAM_FULL_NOTE the far part's note_locked word holds the lock's address: the nam_note part as built
            # but that word, which full_note.py writes)
            found = [t for t in ("nam", "nam_note", "nam_note_violet", "nam_browse", "nam_note_browse", "nam_note_violet_browse") if os.path.exists(lp.variant_paths(t)[2])
                     and variant_md5(im.b[far:far + 4 * w], t) == places(t)[1]]
            assert found, f"not a NAM far part ({got})"
            self.places, _ = places(found[0])
            self.tag = found[0]
        u.mem_write(RET, b"\x00\xbf\x00\xbf")
        self.syms = al.load()[1]
        self.base = self.u32(al.AL_VENEER + 4) - self.syms["al_pic_r4"] - 1
        if os.environ.get("NAMRAIL_FRESH") == "1":            # the module's places in Look A: the fresh part's
            d, pl = self.base + self.syms["al_data"], self.places
            self.w32(d + al.D["SPIC"], pl["card_picture"] | 1)
            u.mem_write(d + al.D["NAMED"], struct.pack("<3I", pl["named"], pl["pictured"], pl["picture_of_name"] | 1))
        u.mem_write(OLD, b"\x77\x20\x70\x47")                    # the stock's paint of the list: movs r0, #0x77; bx lr
        u.mem_write(self.u32(0x28137B00) + 8, b"\x02")           # the app's ready byte
        self.w32(al.FOLDER_CNT, 5)                               # the boot stub's hide_engine
        self.stubs = {a: self.zero for a in LOCKS + (REPAINT, 0x280B2DD8, 0x280929F8, 0x28125F98, 0x28109CE8,
                                                    0x28109A84)}
        self.stubs[SEL] = self.sel
        self.stubs[0x280B2114] = lambda: self.r0(0)              # favorites: none (their store is not run here)
        self.stubs[0x280B20F0] = lambda: self.r0(0)
        self.stubs[0x28124CC8] = lambda: self.r0(0xFFFFFFFF)     # the scroll arrows' path query: none
        self.repaints = 0
        self.stubs[REPAINT] = self.repaint
        self.settles = False                                     # True: picks holds the slot filter's settles (steps of 0) too
        self.picks, self.cur = [], 1                             # the block's assign body / its number's get and adjust
        self.stubs[BODY] = self.body
        self.stubs[GET_PARAM] = self.get
        self.stubs[ADJUST] = self.adjust
        self.stubs[UI_ADD] = self.zero
        self.card = (kinds if isinstance(kinds, bytes) else kind_header(kinds) if kinds is not None   # the icon store
                     else bytes(al.KSECS * 512))                                                      # header (or none)
        self.stubs[EMMC_READ] = self.read
        self.stubs[TRYLOCK] = self.zero
        self.stubs[MUNLOCK] = self.zero
        self.writes = None
        self.block_pid = None                                    # the block's model (its preset id) as the amp list
        u.hook_add(UC_HOOK_CODE, self.desc, begin=0x28148CCC, end=0x28148CCC)     # reads it; None: no description
        u.hook_add(UC_HOOK_CODE, self.hook)
        for dsp in (0, 1):
            for cat in range(19):
                self.w32(TYPE_BITS + 4 * (19 * dsp + cat), nam_bits if cat == 12 else bits)
        # pack word 58: the grid view on; IR / Slot Filter (bit 3, stored inverted) Off, as Global Setting 61's zero word
        # was before the settings packs (every assignment is followed by the filter's settle all the same: self.settles)
        self.w32(lp.PACK_AT, lp.word(grid=1) | FILTER_OFF)
        self.store(caps)
        self.w32(VIEW + 0x40, 0)
        self.call(CTOR, VIEW, count=50_000_000)
        self.w32(lp.VA + lp.OLD_MODELS_AT, OLD | 1)              # the stock's own paint of the list: not drawn here

    # machinery
    def hook(self, uc, addr, size, _):
        f = self.stubs.get(addr)
        if f:
            f()
            # (a call out of an IT block leaves its state set, and the emulator would skip instructions later)
            uc.reg_write(UC_ARM_REG_XPSR, uc.reg_read(UC_ARM_REG_XPSR) & ~0x0600FC00)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def watch_writes(self):
        """self.writes from here on: every write's (address, bytes). Only where a test asks: with this hook on, the emulator
        goes wrong after the stock's stores inside an IT block (its page rule near a long list's end, 0x280c932e)"""
        if self.writes is None:
            self.u.hook_add(UC_HOOK_MEM_WRITE, lambda uc, acc, a, n, v, _: self.writes is not None and self.writes.append((a, n)))
        self.writes = []

    def r0(self, v):
        self.u.reg_write(UC_ARM_REG_R0, v & 0xFFFFFFFF)

    def zero(self):
        self.r0(0)

    def regs(self, n):
        return [self.u.reg_read(r) for r in (UC_ARM_REG_R0, 67, 68, 69)[:n]]

    def body(self):
        """the stock's assign of a model to the block (its model id from the key) as the cursor moves onto a card"""
        r2 = self.regs(3)[2]
        pid = struct.unpack("<H", self.rd(r2 + 1, 2))[0]
        self.picks.append(("block", pid))
        if self.block_pid is not None:
            self.block_pid = pid
        self.r0(0)

    def desc(self, uc, addr, size, _):
        """the block's description (0x28148ccc) as the amp list's assign asks it: its model's preset id at bytes 1..4;
        any other caller: the stock's own"""
        lr = uc.reg_read(UC_ARM_REG_LR) & ~1
        start = self.base + self.syms["al_assign"]
        if not start <= lr < self.base + self.syms["al_stock_assign"]:
            return
        if self.block_pid is None:
            self.r0(0xFFFFFFFF)
        else:
            self.u.mem_write(self.regs(3)[2], bytes([1]) + struct.pack("<I", self.block_pid))
            self.r0(0)
        uc.reg_write(UC_ARM_REG_PC, lr | 1)

    def get(self):
        r3 = self.regs(4)[3]
        self.u.mem_write(r3, bytes([2]) + struct.pack("<I", self.cur))
        self.r0(0)

    def adjust(self):
        d = self.regs(4)[3]
        if d or self.settles:                                    # (al_assign itself never steps by 0)
            self.picks.append(("number", (d - (1 << 32) if d >> 31 else d) + self.cur))
        self.r0(0)

    def read(self):
        r0, r1, r2 = self.regs(3)
        assert (r1, r2) == (al.ICON_STORE, al.KSECS)
        self.u.mem_write(r0, self.card)
        self.r0(0)

    def tabs(self):
        """the tabs the bar shows (nam_parts' way: by kind all four, else those with entries), from the list as
        written"""
        lst = self.full_list()
        kind = bool(lst) and lst[0][0x2A:0x2C] == bytes(al.TAG) and 1 <= lst[0][al.KIND_AT] <= 4
        parts = []
        for it in lst:
            if it[0x2A:0x2C] != bytes(al.TAG):
                t = OTHER if kind else BLOCKS
            elif kind:
                t = it[al.KIND_AT] - 1
            else:
                t = PEDALS_TAB if struct.unpack_from("<H", it, 12)[0] == 768 else AMPS
            parts.append(t)
        return [TAB_NAMES[t] for t in (range(4) if kind else sorted(set(parts)))], parts

    def frame(self, path):
        """FB0 (the screen frame the paint draws into) as a png"""
        from PIL import Image
        px = self.rd(FRAME, 800 * 480 * 2)
        im = Image.new("RGB", (800, 480))
        im.putdata([((v >> 10 & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v & 31) * 255 // 31)
                    for v in struct.unpack("<%dH" % (800 * 480), px)])
        im.save(path)

    def repaint(self):
        self.repaints += 1
        self.r0(0)

    def sel(self):
        self.u.mem_write(self.u.reg_read(UC_ARM_REG_R0), b"\0")
        self.r0(0)

    def u32(self, a):
        return struct.unpack("<I", self.u.mem_read(a, 4))[0]

    def w32(self, a, v):
        self.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))

    def rd(self, a, n):
        return bytes(self.u.mem_read(a, n))

    def b(self, a):
        return self.rd(a, 1)[0]

    def call(self, fn, *args, count=80_000_000):
        u = self.u
        for r, v in zip((UC_ARM_REG_R0, 67, 68, 69), args):     # r0..r3
            u.reg_write(r, v & 0xFFFFFFFF)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, RET | 1)
        u.ctl_flush_tb()
        u.emu_start(fn | 1, RET, count=count)
        assert u.reg_read(UC_ARM_REG_PC) == RET, hex(u.reg_read(UC_ARM_REG_PC))
        assert u.reg_read(UC_ARM_REG_SP) == STACK
        return u.reg_read(UC_ARM_REG_R0)

    # the store and the list
    def store(self, caps):
        for n in range(1, NS.NCAP + 1):
            self.entry(n, NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["EMPTY"], "")
        kinds = {"lite": (2, 0, 0), "l16": (2, 1, 0), "l14": (2, 2, 0), "pedal": (3, 0, 0), "full": (1, 0, 0),
                 "full+lite": (1, 0, 0x02), "full+lite+pedal": (1, 0, 0x12)}    # (kind, class, the places of its versions)
        for n, (kind, name) in caps.items():
            k, cls, places_ = kinds[kind]
            self.entry(n, NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED"] | (k - 1) << 2 | cls << 4, name)
            self.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, bytes([places_]))
        self.w32(NS.SB, NS.FN6C_MAGIC)
        self.w32(NS.SB + NS.SB_OFF["TREADY"], 1)
        self.w32(0x2818C21C, 1)
        self.w32(0x28175358, 0)
        self.u.mem_write(0x28185321, b"\x01")                   # the app started
        place = settings.registry("version_knob.auto_max")      # "Auto NAM / Largest" A2 Full: the list shows every capture
        self.w32(settings.RECORDS + settings.RECORD * place.word + settings.VALUE, settings.PACK_WORD | 1 << place.lsb)
        if True:
            assert self.call(self.base + self.syms["al_fill"]) == 1
        self.w32(0x2818C21C, 0)
        self.w32(0x28175358, 1)                                  # the model list shown

    def entry(self, n, w, name):
        self.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", w) + name.encode()[:59].ljust(60, b"\0"))

    def nam_list(self):
        """Amp > NAM's list as the stock sees it (on NAM's models: the tab's part)"""
        e, n = self.u32(MODEL_TABLE + 4 * (4 * 12 + 2)), self.u32(MODEL_COUNTS + 4 * (4 * 12 + 2))
        return [self.rd(e + 48 * i, 48) for i in range(n)]

    def window(self):
        """(the tab's part's first entry in the whole list, its count), or None: the whole list"""
        if not self.u32(self.places["nam_win_e"]):
            return None
        return self.u32(self.places["nam_win_first"]), self.u32(MODEL_COUNTS + 4 * (4 * 12 + 2))

    def full_list(self):
        """the whole list (the amp list's items), whatever the folder's words show"""
        e = self.u32(self.places["nam_win_e"])
        if not e:
            return self.nam_list()
        return [self.rd(e + 48 * i, 48) for i in range(self.u32(self.places["nam_win_n"]))]

    def full_chosen(self):
        """the choice as an index of the whole list"""
        w = self.window()
        return self.u32(VIEW + 0x54) + (w[0] if w else 0)

    def numbers(self):
        """the store numbers (or the block types' preset ids, negative) the stock's list holds now"""
        return [it[0x29] if it[0x2A:0x2C] == bytes(al.TAG) else -struct.unpack_from("<H", it, 12)[0]
                for it in self.nam_list()]

    # the list as the stock and Look A leave it
    def open(self, col=0, cat=12, type_=0, top=None, chosen=0, mtop=0):
        """the view as the stock's show leaves it: a column, a category and type, its pages; then its fills and a paint"""
        v = VIEW
        self.u.mem_write(v + 0x43, bytes([col]))
        self.u.mem_write(v + 0x4F, bytes([cat, cat]))
        self.u.mem_write(v + 0x51, bytes([type_, type_]))
        top = max(0, min(cat - 4, 11)) if top is None else top
        self.u.mem_write(v + 0x47, bytes([top]))
        self.u.mem_write(v + 0x44, bytes([cat - top]))
        self.u.mem_write(v + 0x49, bytes([mtop]))
        self.w32(v + 0x54, chosen)
        self.call(FILL_RAIL, v)
        self.call(FILL_TYPES, v)
        self.call(FILL_MODELS, v)
        self.paint()

    def paint(self):
        """Look A's paint of the list (lp_models: its rail rows first), the frame not a screen one: nothing drawn"""
        assert self.call(lp.VA + lp.MODELS_AT, FRAME, 0, 0, 0, count=400_000_000) == 0x77

    def key(self, k, value=1):
        self.u.mem_write(EV, struct.pack("<4BI", 1, k, 0, 0, value))
        self.call(lp.VA + lp.KEYS_AT, EV, VIEW)
        self.paint()
        return self.state()

    def turn(self, d):
        self.u.mem_write(EV, struct.pack("<4Bi", 1, 7, 0, 0, d))
        self.call(self.places["lp_turn"], EV, VIEW)
        self.paint()
        return self.state()

    def state(self):
        return dict(col=self.b(VIEW + 0x43), cat=self.b(VIEW + 0x4F), type=self.b(VIEW + 0x51),
                    chosen=self.u32(VIEW + 0x54), mtop=self.b(VIEW + 0x49))

    def rail(self):
        """the eight rows: (text, bold, colour)"""
        out = []
        for i in range(8):
            w = CATS + 0x30 * i
            p = self.u32(w)
            out.append((self.rd(p, 26).split(b"\0")[0].decode(), self.b(w + 0x18) == 1, self.u32(w + 0x1C) & 0xFFFFFF))
        return out

    def chosen_row(self):
        rows = [t for t, bold, _ in self.rail() if bold]
        assert len(rows) == 1, self.rail()
        return rows[0]

    def bar(self):
        """the bar's texts as Look A's type buttons would draw them: via its own decision (see type_buttons)"""
        out = []
        for i in range(4):
            w = TYPES + 0x30 * i
            p = self.u32(w)
            out.append(self.rd(p, 20).split(b"\0")[0].decode() if self.b(w + 0x2A) == 1 and 0x28000000 <= p < 0x2A000000
                       else "")
        return out

    def nam_colour(self, fits=True):
        """the NAM row's colour: Amp's, or violet (NAM_VIOLET's nam_note_violet: 0x7f66ff, dim 0x332966)"""
        return (0x7F66FF if fits else 0x332966) if self.tag.startswith("nam_note_violet") else self.colour(12, fits)

    def colour(self, cat, fits=True):
        return self.u32(CAT_INFO + 0x2C * cat + (0x1C if fits else 0x20)) & 0xFFFFFF


CAPS = {1: ("lite", "Plexi Bright"), 2: ("pedal", "Klon"), 3: ("l16", "Deluxe"), 5: ("lite", "JCM800"),
        7: ("pedal", "TS808"), 8: ("l14", "AC30"), 9: ("lite", "Bassman"), 11: ("lite", "5150"),
        12: ("lite", "Dumble"), 13: ("lite", "Mark IV"), 14: ("lite", "Two Rock"), 15: ("lite", "Matchless"),
        20: ("pedal", "Fuzz Face"), 21: ("pedal", "Rat")}
# the list: Lite captures by number (10), then Pedal (4), then the five block types
LITES, PEDALS = [1, 3, 5, 8, 9, 11, 12, 13, 14, 15], [2, 7, 20, 21]


@NEED
class TestRail(unittest.TestCase):
    def test_list_order(self):
        """The amp list writes the Lite captures, then the Pedal ones, then the block types: the tabs' parts (no kind
        table on the card: Amps, Pedals, Blocks)"""
        f = Floor(CAPS)
        got = [it[0x29] if it[0x2A:0x2C] == bytes(al.TAG) else struct.unpack_from("<H", it, 12)[0] for it in f.nam_list()]
        self.assertEqual(got, LITES + PEDALS + [380, 383, 768, 516, 572])
        self.assertEqual(f.tabs()[0], ["Amps", "Pedals", "Blocks"])

    def test_rows_on_amp_and_on_nam(self):
        f = Floor(CAPS)
        f.open(0, 12, 0, top=5)
        self.assertEqual([t for t, _, _ in f.rail()], RAIL[5:13])
        self.assertEqual(f.chosen_row(), "Amp")
        f.open(0, 12, 2, top=7)
        self.assertEqual([t for t, _, _ in f.rail()], RAIL[7:15])
        self.assertEqual(f.chosen_row(), "NAM")
        nam = f.rail()[NAM_ROW - 7]
        self.assertEqual(nam, ("NAM", True, f.nam_colour()), "NAM: Amp's colour (or violet)")
        f.open(0, 13, 0, top=7)                                     # Preamp: one row lower than the stock has it
        self.assertEqual([t for t, _, _ in f.rail()], RAIL[7:15])
        self.assertEqual(f.chosen_row(), "Preamp")

    def test_joystick_through_the_whole_rail(self):
        """Down from None to Looper and back up, one row a press, over the page turns: every row once, NAM after Amp"""
        f = Floor(CAPS)
        f.open(0, 0, 0, top=0)
        seen = [f.chosen_row()]
        for _ in range(25):
            f.key(DOWN)
            if f.chosen_row() != seen[-1]:
                seen.append(f.chosen_row())
            rows = [t for t, _, _ in f.rail()]
            k = RAIL.index(rows[0])
            self.assertEqual(rows, RAIL[k:k + 8], "the rail: eight rows in order")
            self.assertIn(f.chosen_row(), rows)
        self.assertEqual(seen, [r for r in RAIL if r != "Favorites"], "(no favorites here: the stock steps over it)")
        self.assertEqual(f.state()["col"], 0)
        back = [f.chosen_row()]
        for _ in range(25):
            f.key(UP)
            if f.chosen_row() != back[-1]:
                back.append(f.chosen_row())
            rows = [t for t, _, _ in f.rail()]
            k = RAIL.index(rows[0])
            self.assertEqual(rows, RAIL[k:k + 8])
        self.assertEqual(back, [r for r in RAIL if r != "Favorites"][::-1])

    def test_stock_state_on_each_row(self):
        """What the stock sees: Amp is (12, 0), NAM (12, 2), Preamp 13; nothing else of the view is ours"""
        f = Floor(CAPS)
        f.open(0, 11, 0, top=4)
        f.key(DOWN)
        self.assertEqual((f.state()["cat"], f.state()["type"]), (12, 0))
        f.key(DOWN)
        self.assertEqual((f.state()["cat"], f.state()["type"]), (12, 2))
        self.assertEqual(f.state()["col"], 0)
        f.key(DOWN)
        self.assertEqual((f.state()["cat"], f.state()["type"]), (13, 0))
        f.key(UP)
        self.assertEqual((f.state()["cat"], f.state()["type"]), (12, 2), "up from Preamp: NAM")
        f.key(UP)
        self.assertEqual((f.state()["cat"], f.state()["type"]), (12, 0), "up from NAM: Amp")

    def test_turn_both_ways_fast(self):
        """The joystick's turn steps the rail like up and down, a step an event, fast turns (big steps) too"""
        f = Floor(CAPS)
        f.open(0, 10, 0, top=3)
        seen = [f.chosen_row()]
        for d in (1, 3, 2, 5, 1):
            f.turn(d)
            seen.append(f.chosen_row())
        self.assertEqual(seen, ["Wah", "Amp+Cab", "Amp", "NAM", "Preamp", "Cab"])
        for d in (-4, -1, -2, -9):
            f.turn(d)
            seen.append(f.chosen_row())
        self.assertEqual(seen[6:], ["Preamp", "NAM", "Amp", "Amp+Cab"])

    def test_right_into_the_models_and_back(self):
        """Right from NAM: NAM's models (the first card chosen); left from the first column: the NAM row, not Amp"""
        f = Floor(CAPS)
        f.open(0, 12, 2, top=7)
        s = f.key(RIGHT)
        self.assertEqual((s["col"], s["cat"], s["type"]), (2, 12, 2))
        s = f.key(LEFT)
        self.assertEqual((s["col"], s["cat"], s["type"]), (0, 12, 2))
        self.assertEqual(f.chosen_row(), "NAM")
        f.open(0, 12, 0, top=7)
        s = f.key(RIGHT)
        self.assertEqual((s["col"], s["type"]), (2, 0), "from Amp: the Guitar amps")
        s = f.key(LEFT)
        self.assertEqual(f.chosen_row(), "Amp")

    def test_press_on_the_nam_row(self):
        """The joystick's press (key 19) on a row goes into its bar, as the stock's press does on every row: on NAM,
        NAM's tabs (not Amp's Guitar and Bass, issue 97); a press in NAM's bar goes into the highlighted tab's models,
        as down does; up and left lead back to the NAM row"""
        f = Floor(CAPS)
        f.open(0, 12, 2, top=7)
        s = f.key(PRESS)
        self.assertEqual((s["col"], s["cat"], s["type"]), (1, 12, 2), "the press on NAM: NAM's bar")
        self.assertEqual(f.chosen_row(), "NAM")
        self.assertEqual(f.u32(f.places["nam_tab"]), AMPS, "on the default tab")
        self.assertEqual(f.window(), None, "the bar: the whole list")
        f.picks.clear()
        f.cur = 99                                                  # (the block's number before: another)
        s = f.key(PRESS)
        self.assertEqual((s["col"], s["cat"], s["type"], s["chosen"]), (2, 12, 2, 0), "a press in the bar: the models")
        self.assertEqual(f.numbers(), LITES, "Amps' part")
        self.assertEqual(f.picks, [("block", 380), ("number", LITES[0])], "the first Lite capture, as down picks it")
        s = f.key(UP)
        self.assertEqual((s["col"], s["type"], f.u32(f.places["nam_tab"])), (1, 2, AMPS))
        f.key(RIGHT)
        s = f.key(PRESS)
        self.assertEqual((s["col"], f.numbers()), (2, PEDALS), "a press on Pedals: Pedals' part")
        f.key(UP)
        f.key(LEFT)
        s = f.key(LEFT)
        self.assertEqual((s["col"], s["cat"], s["type"]), (0, 12, 2), "back on the NAM row")
        self.assertEqual(f.chosen_row(), "NAM")
        self.assertEqual(f.window(), None)
        f.open(0, 12, 0, top=7)                                     # Amp: the stock's press, as before
        s = f.key(PRESS)
        self.assertEqual((s["col"], s["cat"], s["type"]), (1, 12, 0), "the press on Amp: Amp's bar")
        self.assertEqual(f.chosen_row(), "Amp")
        s = f.key(PRESS)
        self.assertEqual((s["col"], s["type"]), (2, 0), "and on into the Guitar amps")

    def test_press_on_nam_with_the_blocks_capture(self):
        """The list opened on a NAM block (a Pedal capture): the press on the NAM row opens the bar on the block's tab,
        as right opens that tab's models"""
        f = Floor(CAPS)
        f.stubs[0x28114A1C] = lambda: f.r0(0x28700000)              # (as test_open_on_the_blocks_own_capture)
        f.cur = PEDALS[1]
        f.open(0, 12, 2, top=7, chosen=len(LITES))                  # the stock's choice: the first Pedal capture
        f.call(f.places["nam_open"])
        self.assertEqual(f.u32(f.places["nam_tab"]), PEDALS_TAB)
        s = f.key(PRESS)
        self.assertEqual((s["col"], s["type"], f.u32(f.places["nam_tab"])), (1, 2, PEDALS_TAB))

    def test_tabs(self):
        """Up from the first line: the bar, on the tab shown; left / right along the tabs; down: the tab's own part of
        the list, its first entry chosen (and picked); left of the first tab: the NAM row"""
        f = Floor(CAPS)
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        self.assertEqual(f.numbers(), LITES, "into NAM's models: Amps (the Lite captures) alone")
        s = f.key(UP)
        self.assertEqual(s["col"], 1)
        self.assertEqual(f.window(), None, "the bar: the whole list")
        self.assertEqual(f.u32(f.places["nam_tab"]), 0, "on Amps")
        f.key(RIGHT)
        self.assertEqual(f.u32(f.places["nam_tab"]), PEDALS_TAB)
        f.picks.clear()
        s = f.key(DOWN)
        self.assertEqual((s["col"], s["chosen"], s["mtop"]), (2, 0, 0), "Pedals: the first Pedal capture")
        self.assertEqual(f.numbers(), PEDALS)
        self.assertEqual(f.window(), (len(LITES), len(PEDALS)))
        self.assertEqual(f.picks, [("block", 768), ("number", PEDALS[0])])
        s = f.key(UP)                                               # one line: up is the bar
        self.assertEqual((s["col"], f.u32(f.places["nam_tab"])), (1, PEDALS_TAB))
        f.key(RIGHT)
        f.key(RIGHT)                                                # no tab right of Blocks: stays
        self.assertEqual(f.u32(f.places["nam_tab"]), BLOCKS)
        s = f.key(DOWN)
        self.assertEqual((s["chosen"], f.numbers()), (0, [-380, -383, -768, -516, -572]), "Blocks: the block types")
        f.key(UP)
        f.key(LEFT)
        f.key(LEFT)
        self.assertEqual(f.u32(f.places["nam_tab"]), 0)
        s = f.key(LEFT)
        self.assertEqual((s["col"], s["cat"], s["type"]), (0, 12, 2), "left of the first tab: the NAM row")
        self.assertEqual(f.chosen_row(), "NAM")
        self.assertEqual(f.window(), None)

    def test_picks_from_each_tab(self):
        """The cursor on a card gives the block the stock's own assign: a Lite capture the A2 Lite / Lite 16 / 14
        block and its number, a Pedal capture the Pedal block and its number, a block type that block alone"""
        f = Floor(CAPS)
        f.open(0, 12, 2, top=7)
        f.cur = 99                                                  # the block's number before: not one of these
        f.picks.clear()
        f.key(RIGHT)
        self.assertEqual(f.picks, [("block", 380), ("number", 1)], "into NAM: its first card, capture 1")
        lite_pid = {1: 380, 3: 516, 5: 380, 8: 572, 9: 380, 11: 380, 12: 380, 13: 380, 14: 380, 15: 380}
        for i in range(1, 4):
            f.picks.clear()
            f.key(RIGHT)
            self.assertEqual(f.state()["chosen"], i)
            self.assertEqual(f.picks, [("block", lite_pid[LITES[i]]), ("number", LITES[i])])
        f.key(UP)                                                   # the bar, then Pedals, down
        f.key(RIGHT)
        f.picks.clear()
        f.key(DOWN)
        self.assertEqual(f.picks, [("block", 768), ("number", PEDALS[0])])
        f.key(UP)
        f.key(RIGHT)
        f.picks.clear()
        f.key(DOWN)
        self.assertEqual(f.picks, [("block", 380)], "Blocks: the A2 Lite block, no number set")
        for key, pid in ((RIGHT, 383), (RIGHT, 768), (RIGHT, 516), (RIGHT, None), (DOWN, 572), (DOWN, None),
                         (LEFT, None)):
            f.picks.clear()
            f.key(key)
            self.assertEqual(f.picks, [("block", pid)] if pid else [], (key, f.state()))
        self.assertEqual(f.state()["col"], 0, "left of the second line's first card: the rail, as from any first card")
        self.assertEqual(f.window(), None)

    def test_the_filter_settles_only_block_type_picks(self):
        """The IR/NAM slot filter, whatever its switch says: a capture card is the block and its number alone (al_assign
        runs the body itself: no settle); a block-type card goes on to the filter's if_assign, whose settle is a knob
        step of 0 after the body (recorded here as the number unchanged, 99: the rig stubs the knob path, so if_step's
        keep-or-first-of-the-kind is test_ir_filter's), never a move of the number by the list"""
        f = Floor(CAPS)
        f.settles = True
        f.open(0, 12, 2, top=7)
        f.cur = 99
        f.picks.clear()
        f.key(RIGHT)
        self.assertEqual(f.picks, [("block", 380), ("number", 1)], "a capture card: no settle")
        for _ in range(3):
            f.key(RIGHT)
        f.key(UP)
        f.key(RIGHT)
        f.picks.clear()
        f.key(DOWN)
        self.assertEqual(f.picks, [("block", 768), ("number", PEDALS[0])], "a Pedal capture card: no settle")
        f.key(UP)
        f.key(RIGHT)
        f.picks.clear()
        f.key(DOWN)
        self.assertEqual(f.picks, [("block", 380), ("number", 99)], "Blocks: the A2 Lite block, then the settle's step 0")
        f.picks.clear()
        f.key(RIGHT)
        self.assertEqual(f.picks, [("block", 383), ("number", 99)], "the Full block, then the settle's step 0")

    def test_cancel_leaves_nothing(self):
        """Up and down the rail across NAM and into the bar picks nothing; leaving (the view hidden) writes nothing
        of ours in the view and nothing else"""
        f = Floor(CAPS)
        f.open(0, 11, 0, top=6)
        f.picks.clear()
        for k in (DOWN, DOWN, DOWN, UP, UP, UP):
            f.key(k)
        f.turn(2)
        f.turn(-2)
        self.assertEqual(f.picks, [])

    def test_amp_bar_has_no_nam(self):
        """On Amp the types are Guitar and Bass: right of Bass is nothing, the turn does not go there either"""
        f = Floor(CAPS)
        f.open(1, 12, 0, top=7)
        s = f.key(RIGHT)
        self.assertEqual(s["type"], 1)
        s = f.key(RIGHT)
        self.assertEqual((s["col"], s["type"]), (1, 1), "nothing right of Bass")
        s = f.turn(1)
        self.assertEqual((s["col"], s["type"]), (1, 1))
        s = f.turn(-1)
        self.assertEqual(s["type"], 0)
        self.assertEqual(f.chosen_row(), "Amp")

    def test_more_than_eight_in_a_tab_and_pages(self):
        """Ten Lite captures (Amps): down past the second line pages the models (the stock's last page of the ten:
        first shown 2); down from the last line stays in the tab; the rail does not move"""
        f = Floor(CAPS)
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        rail = f.rail()
        for want, top in ((4, 2), (8, 2), (8, 2)):         # (the page showing the last four: the last)
            s = f.key(DOWN)
            self.assertEqual((s["chosen"], s["mtop"]), (want, top))
        self.assertEqual(f.numbers(), LITES)
        self.assertEqual(f.rail(), rail)

    def test_no_room_for_nam(self):
        """No room for a NAM block on the DSP: the NAM row grey and stepped over; no room for Guitar / Bass amps
        but for NAM: Amp grey, down onto NAM"""
        f = Floor(CAPS, nam_bits=0x3)
        f.open(0, 11, 0, top=7)
        f.key(DOWN)
        self.assertEqual(f.chosen_row(), "Amp")
        nam = [r for r in f.rail() if r[0] == "NAM"][0]
        self.assertEqual(nam[2], f.nam_colour(False), "NAM grey")
        f.key(DOWN)
        self.assertEqual(f.chosen_row(), "Preamp")
        f.key(UP)
        self.assertEqual(f.chosen_row(), "Amp")
        f = Floor(CAPS, nam_bits=0x4)
        f.open(0, 11, 0, top=7)
        amp = [r for r in f.rail() if r[0] == "Amp"][0]
        self.assertEqual(amp[2], f.colour(12, False), "Amp grey")
        f.key(DOWN)
        self.assertEqual((f.chosen_row(), f.state()["type"]), ("NAM", 2))
        f.key(UP)
        self.assertEqual(f.chosen_row(), "Amp+Cab", "Amp has no room: up from NAM steps over it")

    def test_empty_store(self):
        """No captures: NAM lists the five block types, one tab (Blocks)"""
        f = Floor({})
        self.assertEqual([struct.unpack_from("<H", it, 12)[0] for it in f.full_list()], [380, 383, 768, 516, 572])
        f.open(2, 12, 2, top=7)
        s = f.key(UP)
        self.assertEqual(s["col"], 1)
        self.assertEqual(f.u32(f.places["nam_tab"]), BLOCKS)
        self.assertEqual(f.tabs()[0], ["Blocks"])
        f.key(RIGHT)
        f.key(LEFT)
        self.assertEqual(f.u32(f.places["nam_tab"]), BLOCKS)

    def test_rail_writes_only_its_widgets(self):
        """nam_rail (each paint) writes the rail's widgets (and their surfaces' marks) and its own words, nothing the
        stock keeps in the view, nothing of a preset; a second paint writes nothing"""
        f = Floor(CAPS)
        f.open(0, 13, 0, top=7)
        f.u.mem_write(VIEW + 0x47, bytes([6]))                      # the stock's page turned
        f.watch_writes()
        f.call(f.places["nam_rail"])
        view_words = [a for a, n in f.writes if VIEW <= a < VIEW + 0x5C]
        self.assertEqual(view_words, [], [hex(a) for a in view_words])
        assert f.writes, "the rows were rewritten"
        f.watch_writes()
        f.call(f.places["nam_rail"])
        ours = range(f.places["nam_tab"] - 0x40, f.places["nam_top"] + 0x40)       # its own words (the same values)
        self.assertEqual([a for a, n in f.writes if not STACK - 0x1000 <= a < STACK and a not in ours], [],
                         "a second paint: nothing")
        f.writes = None

    def test_page_turn_marks_every_changed_row(self):
        """Paging the rail both ways (from Looper up to None and back): each row that shows another category, colour
        or mark is set anew (its picture, text and colour setters), so the stock draws it again; no row keeps an old
        one"""
        f = Floor(CAPS)
        f.open(0, 18, 0, top=11)
        calls = []
        for at, kind in ((0x2808E390, "text"), (0x2808E3C4, "colour"), (0x2808E8AC, "picture")):
            f.u.hook_add(UC_HOOK_CODE, lambda uc, a, n, k: calls.append((k, uc.reg_read(67))), kind, at, at)
        turned = 0
        for key in [UP] * 19 + [DOWN] * 19:
            before = f.rail()
            calls.clear()
            f.key(key)
            after = f.rail()
            k = RAIL.index(after[0][0])
            self.assertEqual([t for t, _, _ in after], RAIL[k:k + 8])
            for i in range(8):
                if before[i] != after[i]:
                    for kind in ("text", "colour", "picture"):
                        self.assertIn((kind, i), calls, (key, i, before[i], after[i]))
            turned += before[0][0] != after[0][0]
        self.assertGreaterEqual(turned, 20, "the rail paged")

    def test_open_on_a_nam_block_and_a_guitar_amp(self):
        """The stock opens the list on the block's category and type: on a NAM block the NAM row is the marked one, on
        a Guitar amp Amp"""
        f = Floor(CAPS)
        f.open(2, 12, 2, top=8, chosen=len(LITES))
        self.assertEqual(f.chosen_row(), "NAM")
        f.open(2, 12, 0, top=8)
        self.assertEqual(f.chosen_row(), "Amp")
        f.open(2, 12, 1, top=8)
        self.assertEqual(f.chosen_row(), "Amp")

    def test_tab_change_asks_for_a_paint(self):
        """Left / right (and the joystick's turn) along NAM's tabs press no stock key: the bar's highlight is ours, so
        the module asks for the paint itself (the stock keys' REPAINT(1, 0)); none when nothing changed"""
        f = Floor(CAPS)
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        f.key(UP)
        self.assertEqual((f.state()["col"], f.u32(f.places["nam_tab"])), (1, 0))
        P, B = PEDALS_TAB, BLOCKS                                   # (Amps, Pedals, Blocks: 0, 2, 4)
        for move, want_tab, want_paints in (((f.key, RIGHT), P, 1), ((f.key, RIGHT), B, 1), ((f.key, RIGHT), B, 0),
                                            ((f.turn, -1), P, 1), ((f.turn, 1), B, 1), ((f.turn, 1), B, 0),
                                            ((f.key, LEFT), P, 1)):
            f.repaints = 0
            move[0](move[1])
            self.assertEqual(f.u32(f.places["nam_tab"]), want_tab, move)
            self.assertEqual(f.repaints, want_paints, (move, want_tab))

    def test_last_page_never_past_the_stocks_limit(self):
        """N = 31 entries (24 Lite, 2 Pedal captures, the five block types). In Amps (24) paging down never leaves the
        first shown past the tab's last page (24 - 8); Blocks (5) is one page, the Full on it, and a block-model notice
        the list did not cause (the engine the Full's pick adds) leaves it"""
        caps = {n: ("lite", f"Cap {n:02d}") for n in range(1, 25)}
        caps.update({30: ("pedal", "Ped 30"), 31: ("pedal", "Ped 31")})
        f = Floor(caps)
        self.assertEqual(len(f.full_list()), 31)
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        self.assertEqual(f.window(), (0, 24))
        for _ in range(9):
            s = f.key(DOWN)
            self.assertLessEqual(s["mtop"], 16, s)
            self.assertLessEqual(s["mtop"], s["chosen"])
            self.assertLess(s["chosen"], s["mtop"] + 8)
        self.assertEqual((s["chosen"], s["mtop"]), (20, 16), "the last line: down stays")
        while f.state()["col"] == 2 and f.state()["chosen"] >= 4:
            f.key(UP)
        f.key(UP)
        f.key(RIGHT)
        f.key(RIGHT)
        s = f.key(DOWN)
        self.assertEqual((s["chosen"], s["mtop"], f.window()), (0, 0, (26, 5)), "Blocks: NAM A2 Lite")
        s = f.key(RIGHT)
        self.assertEqual((s["chosen"], f.picks[-1]), (1, ("block", 383)), "on the Full")
        self.assertEqual(self.notice(f, 1)["mtop"], 0, "the stock's own placing leaves the page")

    def test_stock_places_its_page_on_a_notice(self):
        """(The whole list, as the list view has it.) What the stock does at the Full's pick: the list's own pick marks its notice (+0x4a), the engine's add is a
        second one it did not cause, and for that the stock places its page again (first shown: chosen - 4, or N - 8
        past N - 4) and fills the rows from there"""
        caps = {n: ("lite", f"Cap {n:02d}") for n in range(1, 25)}
        caps.update({30: ("pedal", "Ped 30"), 31: ("pedal", "Ped 31")})
        f = Floor(caps)
        f.w32(lp.PACK_AT, lp.word(grid=0) | FILTER_OFF)                                     # (the whole list: the list view, no tabs)
        for mtop, chosen, want in ((24, 27, 23), (20, 27, 23), (23, 27, 23), (24, 26, 22)):
            f.open(2, 12, 2, top=7, chosen=chosen, mtop=mtop)
            self.assertEqual(self.notice(f, chosen)["mtop"], want, (mtop, chosen))
            row0 = f.rd(f.u32(MODELS), 26).split(b"\0")[0]
            self.assertEqual(row0, f.nam_list()[want][14:40].split(b"\0")[0], "the rows filled from there")
            f.open(2, 12, 2, top=7, chosen=chosen, mtop=mtop)
            self.assertEqual(self.notice(f, chosen, own=True)["mtop"], mtop, "its own pick's notice: nothing")

    def test_other_lists_page_as_before(self):
        """Amp > Guitar (not NAM): down from the second line turns the page by four as before, also past N - 8"""
        f = Floor(CAPS)
        n = f.u32(MODEL_COUNTS + 4 * (4 * 12 + 0))
        top = n - 9
        f.open(2, 12, 0, top=7, chosen=top + 4, mtop=top)
        s = f.key(DOWN)
        self.assertEqual((s["chosen"], s["mtop"]), (n - 1, top + 4), (n, s))
        self.assertGreater(s["mtop"], n - 8, "(past the stock's limit: as it was)")

    @staticmethod
    def notice(f, chosen, own=False):
        """a block-model notice (5, 0x0a) to the list's handler (0x280c9d78), the selected block on NAM's entry
        `chosen`; own: as after the list's own pick (+0x4a set)"""
        def info():
            out = f.regs(3)[2]
            f.u.mem_write(out + 0xC, bytes([12, 2]))
            f.w32(out + 0x10, chosen)
            f.r0(0)
        f.stubs[0x28148CCC] = info                           # the selected block's place in the lists
        f.stubs[0x28104C9C] = f.zero                         # not a message of the other kind
        f.stubs[0x280B2A38] = lambda: f.r0(0xFFFF)           # not among the favorites
        f.stubs[0x28114A1C] = lambda: f.r0(0x28700000)
        f.u.mem_write(EV + 0x100, bytes(4) + bytes([5, 0x0A]) + bytes(10))
        f.u.mem_write(VIEW + 0x4A, b"\1" if own else b"\0")
        f.call(0x280C9D78, VIEW, EV + 0x100)
        f.paint()
        for a in (0x28148CCC, 0x28104C9C, 0x280B2A38, 0x28114A1C):
            del f.stubs[a]
        return f.state()

    def test_list_view_is_the_stocks(self):
        """With the grid off (the list view) the rail is the stock's: no NAM row, Amp > NAM as before"""
        f = Floor(CAPS)
        f.w32(lp.PACK_AT, lp.word(grid=0) | FILTER_OFF)
        f.open(0, 12, 2, top=7)
        self.assertNotIn("NAM", [t for t, _, _ in f.rail()])
        f.key(DOWN)
        self.assertEqual((f.state()["cat"], f.state()["type"]), (13, 0))


# the same captures with kinds (1 amp, 2 amp + cab, 3 pedal, 4 other, 0 not known; 9 junk): 2 is a Pedal file of kind
# 0 (a pedal), 3 a pedal stored as Lite 16, 8 no picture (none in any test here), 13 junk
KINDS = {1: 1, 2: 0, 3: 3, 5: 2, 7: 3, 8: 4, 9: 1, 11: 2, 12: 1, 13: 9, 14: 0, 15: 1, 20: 3, 21: 3}
K_AMPS, K_CAB, K_PEDALS, K_OTHER = [1, 9, 12, 15], [5, 11], [2, 3, 7, 20, 21], [8, 13, 14]


@NEED
class TestKindTabs(unittest.TestCase):
    """The kind table on the card: Amps, Amp+Cab, Pedals, Other (the captures of other / unknown kind, then the block
    types), the four always shown; each tab's models its own part of the list"""

    def test_order_and_tabs(self):
        f = Floor(CAPS, kinds=KINDS)
        lst = f.full_list()
        got = [it[0x29] if it[0x2A:0x2C] == bytes(al.TAG) else struct.unpack_from("<H", it, 12)[0] for it in lst]
        self.assertEqual(got, K_AMPS + K_CAB + K_PEDALS + K_OTHER + [380, 383, 768, 516, 572])
        self.assertEqual(f.tabs()[0], ["Amps", "Amp+Cab", "Pedals", "Other"])
        pid = {it[0x29]: struct.unpack_from("<H", it, 12)[0] for it in lst if it[0x2A:0x2C] == bytes(al.TAG)}
        self.assertEqual((pid[3], pid[2]), (516, 768), "a pedal stored as Lite 16 and a Pedal file of kind 0: Pedals")

    @staticmethod
    def to_tab(f, k):
        """from the models up into the bar (on the card's tab), to the first tab by the turn (which stays in the bar),
        then k tabs right"""
        while f.state()["col"] == 2 and f.state()["chosen"] >= 4:
            f.key(UP)
        f.key(UP)
        for _ in range(4):
            f.turn(-1)
        for _ in range(k):
            f.key(RIGHT)
        return f.u32(f.places["nam_tab"])

    def walk(self, f):
        """into NAM's models, then for each tab: up into the bar, along to it, down: [(tab, chosen, the list shown)]"""
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        out, prev = [], None
        for k in range(6):
            t = self.to_tab(f, k)
            if t == prev:                                           # no tab further right
                break
            prev = t
            s = f.key(DOWN)
            out.append((t, s["chosen"] if s["col"] == 2 else None, f.numbers() if s["col"] == 2 else None))
        return out

    def test_tabs_show_their_own(self):
        f = Floor(CAPS, kinds=KINDS)
        blocks = [-380, -383, -768, -516, -572]
        self.assertEqual(self.walk(f), [(AMPS, 0, K_AMPS), (AMPCAB, 0, K_CAB), (PEDALS_TAB, 0, K_PEDALS),
                                        (OTHER, 0, K_OTHER + blocks)])
        self.to_tab(f, 3)
        f.key(LEFT)
        f.key(LEFT)
        f.key(LEFT)
        self.assertEqual(f.u32(f.places["nam_tab"]), AMPS)
        s = f.key(LEFT)
        self.assertEqual((s["col"], s["cat"], s["type"]), (0, 12, 2), "left of the first tab: the NAM row")

    def test_empty_tab(self):
        """No Amp+Cab capture: the tab is there, shows no cards, and down from it does nothing (no key, no pick); only
        amps: Amp+Cab and Pedals empty, Other the block types"""
        kinds = {n: (1 if k == 2 else k) for n, k in KINDS.items()}
        f = Floor(CAPS, kinds=kinds)
        self.assertEqual(f.tabs()[0], ["Amps", "Amp+Cab", "Pedals", "Other"])
        walk = self.walk(f)
        self.assertEqual([(t, c) for t, c, _ in walk], [(AMPS, 0), (AMPCAB, None), (PEDALS_TAB, 0), (OTHER, 0)])
        self.to_tab(f, 1)
        f.picks.clear()
        before = f.state()
        s = f.key(DOWN)
        self.assertEqual((s, f.picks, f.window()), (before, [], None), "down from an empty tab: nothing")
        caps = {1: ("lite", "A"), 4: ("lite", "B")}
        f = Floor(caps, kinds={1: 1, 4: 1})
        walk = self.walk(f)
        self.assertEqual([(t, c, l) for t, c, l in walk],
                         [(AMPS, 0, [1, 4]), (AMPCAB, None, None), (PEDALS_TAB, None, None),
                          (OTHER, 0, [-380, -383, -768, -516, -572])])

    def test_up_from_a_card_lands_on_its_tab(self):
        """Up from the list's first line: the bar on the card's own tab (one capture of each kind on that line)"""
        caps, kinds = {1: ("lite", "Amp"), 3: ("l16", "Cab"), 5: ("lite", "Pedal"), 8: ("l14", "Other")}, {1: 1, 3: 2, 5: 3, 8: 4}
        for i, want in enumerate((AMPS, AMPCAB, PEDALS_TAB, OTHER)):
            f = Floor(caps, kinds=kinds)
            f.open(2, 12, 2, top=7, chosen=i, mtop=0)
            f.key(UP)
            self.assertEqual((f.state()["col"], f.u32(f.places["nam_tab"])), (1, want))

    def test_down_into_a_tab_picks_once(self):
        """Right from the NAM row onto an empty default tab (Amp+Cab) leaves the joystick in the bar with nothing picked
        from NAM yet; down into Amps then picks the tab's first once: the stock's way in picks it itself (a type other
        than the last it picked from), so no second step onto it"""
        f = Floor({1: ("lite", "A"), 4: ("lite", "B")}, kinds={1: 1, 4: 1})
        f.open(0, 12, 2, top=7)
        s = f.key(RIGHT)
        self.assertEqual((s["col"], f.u32(f.places["nam_tab"])), (1, AMPCAB))
        f.key(LEFT)
        f.picks.clear()
        f.cur = 99
        s = f.key(DOWN)
        self.assertEqual((s["col"], s["chosen"], f.numbers()), (2, 0, [1, 4]))
        self.assertEqual(f.picks, [("block", 380), ("number", 1)], "one pick")
        f.key(UP)                                                   # the bar again: the stock picked from NAM last,
        f.key(RIGHT)                                                # so down from Other is the step onto its first
        f.key(RIGHT)
        f.key(RIGHT)
        self.assertEqual(f.u32(f.places["nam_tab"]), OTHER)
        f.picks.clear()
        s = f.key(DOWN)
        self.assertEqual((s["col"], s["chosen"], f.numbers()[0]), (2, 0, -380))
        self.assertEqual(f.picks, [("block", 380)], "one pick: the plain A2 Lite")

    def test_picks_from_each_tab(self):
        """The first card of each tab gives its block and its own number; every card of a tab, stepped through by the
        joystick, its own number, and none of another tab's"""
        f = Floor(CAPS, kinds=KINDS)
        pid = {1: 380, 5: 380, 2: 768, 8: 572, 9: 380, 11: 380, 12: 380, 13: 380, 14: 380, 15: 380, 3: 516, 7: 768,
               20: 768, 21: 768}
        f.open(0, 12, 2, top=7)
        f.cur = 99
        f.key(RIGHT)
        for k, members in ((1, K_CAB), (2, K_PEDALS), (3, K_OTHER), (0, K_AMPS)):
            self.to_tab(f, k)
            f.picks.clear()
            f.key(DOWN)
            self.assertEqual(f.picks, [("block", pid[members[0]]), ("number", members[0])], members[0])
            seen, cnt = [members[0]], f.window()[1]
            for _ in range(cnt + 2):                                # the joystick's turn along the tab, past its end
                f.picks.clear()
                f.turn(1)
                seen += [v for k_, v in f.picks if k_ == "number"]
                self.assertEqual(f.state()["col"], 2)
            self.assertEqual(f.state()["chosen"], cnt - 1, "at its end: no further")
            self.assertEqual(sorted(set(seen)), sorted(members), k)

    def test_full_pick_on_the_last_page(self):
        """N = 31 by kind (24 amps, 2 pedals, then the five block types in Other): Other is the block types alone, one
        page, and the Full's pick keeps it"""
        caps = {n: ("lite", f"Cap {n:02d}") for n in range(1, 25)}
        caps.update({30: ("pedal", "Ped 30"), 31: ("pedal", "Ped 31")})
        f = Floor(caps, kinds={n: 1 for n in range(1, 25)})
        n = len(f.full_list())
        self.assertEqual(n, 31)
        self.assertEqual(f.tabs()[0], ["Amps", "Amp+Cab", "Pedals", "Other"])
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        f.key(UP)
        f.key(RIGHT)
        f.key(RIGHT)
        f.key(RIGHT)
        self.assertEqual(f.u32(f.places["nam_tab"]), OTHER)
        s = f.key(DOWN)
        self.assertEqual((s["chosen"], s["mtop"], f.window()), (0, 0, (26, 5)), "Other: NAM A2 Lite")
        f.picks.clear()
        s = f.key(RIGHT)
        self.assertEqual((s["chosen"], f.picks[-1]), (1, ("block", 383)), "on the Full")
        self.assertEqual(TestRail.notice(f, 1)["mtop"], 0, "the stock's own placing leaves the page")

    def test_open_on_the_blocks_own_capture(self):
        """The list shown on a NAM block (lp_ml -> nam_open): the stock chose the first entry with the block's preset id;
        ours is the capture at the block's Model, of that block type, on its page (nam_page's rule), nothing picked. A
        Model with no capture stored: the plain block's entry. Not a capture chosen: as the stock left"""
        for kinds in (KINDS, None):
            f = Floor(CAPS, kinds=kinds)
            lst = f.full_list()
            n = len(lst)
            pid = [struct.unpack_from("<H", it, 12)[0] for it in lst]
            ours = [it[0x2A:0x2C] == bytes(al.TAG) for it in lst]
            refresh = []
            f.stubs[0x28114A1C] = lambda: f.r0(0x28700000)
            f.stubs[0x280C9ACC] = lambda: (refresh.append(1), f.r0(0))
            models = [(lst[i][0x29], i) for i in range(n) if ours[i]] + [(99, None), (128, None)]
            for model, want in models:
                for stock in sorted({pid.index(p) for p in set(pid)}):
                    if not ours[stock] or (want is not None and pid[want] != pid[stock]):
                        continue
                    f.call(f.places["nam_closed"])          # (the list closed before it shows again)
                    f.open(2, 12, 2, top=7, chosen=stock, mtop=0)
                    f.cur, f.picks[:], refresh[:] = model, [], []
                    f.call(f.places["nam_open"])
                    s = f.state()
                    to = want if want is not None else next(i for i in range(n) if pid[i] == pid[stock] and not ours[i])
                    self.assertEqual(f.full_chosen(), to, (kinds is None, model, stock))
                    self.assertEqual(lst[to][0x29] if ours[to] else None, model if want is not None else None)
                    first, cnt = f.window()
                    self.assertEqual(f.u32(f.places["nam_tab"]), f.tabs()[1][to], "the tab of the block's entry")
                    i = to - first
                    page = 0 if cnt <= 8 else (cnt - 8 if i >= cnt - 8 and (i & ~3) > cnt - 12 else min(i & ~3, cnt - 8))
                    self.assertEqual(s["mtop"], page, (model, to, n))
                    self.assertEqual(f.picks, [], "nothing picked: the block keeps its model")
                    self.assertEqual(len(refresh), 1)
            f.call(f.places["nam_closed"])
            self.assertEqual(pid[n - 1], 572)
            for to in (0, next(i for i in range(n) if ours[i] and pid[i] not in (380, 516, 572))):
                # a Lite 14 block (the Version knob's): the capture at its Model, listed as its first version; a Model of
                # another type's: the plain block, as the stock chose
                f.call(f.places["nam_closed"])
                f.open(2, 12, 2, top=7, chosen=n - 1, mtop=0)
                f.cur = lst[to][0x29]
                f.call(f.places["nam_open"])
                self.assertEqual(f.full_chosen(), to if pid[to] in (380, 516, 572) else n - 1)

    def test_a_fulls_engine_leaves_the_mark_on_the_capture(self):
        """A Full's pick adds its engine on path 2, and the list gets a block-model notice: the stock looks for the block's
        preset id in the folder as it is then (a tab's part) and marks its first entry, or with none there leaves the list on
        None. Ours: the mark on the capture the block plays, in its tab, in the grid and in the list view"""
        few = {1: ("lite", "Cap 01"), 2: ("full", "Cap 02"), 3: ("full", "Cap 03"), 4: ("lite", "Cap 04"),
                5: ("pedal", "Cap 05"), 8: ("full+lite+pedal", "Cap 08"), 9: ("full+lite", "Cap 09")}
        # (a tab of 14: past the eight shown, and on its last page)
        many = {n: ("full+lite" if n % 3 else "full", f"Cap {n:02d}") for n in range(11, 25)}
        for grid, number, pid in [(g, n, 383) for g in (1, 0) for n in (2, 3, 9, 8, 15, 17, 23)] + [
                (1, 9, 380), (1, 8, 380), (1, 17, 516), (1, 5, 768), (1, 1, 380)]:     # the last five: the engine went
            with self.subTest(grid=grid, number=number, pid=pid):
                caps = many if number > 10 else few
                tab = PEDALS_TAB if number in (5, 8) else AMPCAB
                f = Floor(caps, kinds={n: 3 if n in (5, 8) else 2 for n in caps})
                f.w32(0x2808E570, lp.VA + lp.HOOKS["picture"][1] | 1)      # (Look A's own paint hook, as its start puts it)
                f.w32(lp.PACK_AT, lp.word(grid=grid) | FILTER_OFF)
                lst = f.full_list()
                to = next(i for i, it in enumerate(lst) if it[0x29] == number and it[0x2A:0x2C] == bytes(al.TAG))

                def info():
                    out = f.regs(3)[2]
                    pids = [struct.unpack_from("<H", it, 12)[0] for it in f.nam_list()]
                    f.u.mem_write(out, bytes(1) + struct.pack("<I", pid) + bytes(7))
                    f.u.mem_write(out + 0xC, bytes([12, 2, 0, 0]) if pid in pids else bytes(4))
                    f.w32(out + 0x10, pids.index(pid) if pid in pids else 0)
                    f.r0(0)
                f.stubs.update({f.u32(f.base + f.syms["al_data"] + al.D["OLDDESC"]) & ~1: info, 0x28104C9C: f.zero, 0x280B2A38: lambda: f.r0(0xFFFF),
                                0x28114A1C: lambda: f.r0(0x28700000)})
                f.open(2, 12, 2, top=7, chosen=[struct.unpack_from("<H", it, 12)[0] for it in lst].index(pid), mtop=0)
                f.w32(lp.VA + lp.ML_ON_AT, 1)
                f.cur = number
                f.call(f.places["nam_open"])
                self.assertEqual(f.full_chosen(), to, "the list opened on it")
                f.paint()
                top = f.state()["mtop"]
                self.assertEqual(f.u32(VIEW + 0x38), 0x280C9D79, "the view's word lp_notice takes, as the stock fills it")
                f.picks.clear()
                f.u.mem_write(EV + 0x100, bytes(4) + bytes([5, 0x0A]) + bytes(10))
                for _ in range(2):                              # (a second notice: the same)
                    f.u.mem_write(VIEW + 0x4A, bytes(1))
                    f.call(f.places["lp_notice"], VIEW, EV + 0x100)
                    f.paint()
                    s = f.state()
                    self.assertEqual((s["cat"], s["type"], f.full_chosen(), s["mtop"]), (12, 2, to, top))
                    if grid:
                        self.assertEqual(f.u32(f.places["nam_tab"]), tab, number)
                self.assertEqual(f.picks, [], "nothing picked")

    def test_the_list_view_opens_on_the_blocks_own_capture(self):
        """The grid off: the same choice in the whole list, no part of it, from the row the stock's own rule (0x280c921c) shows
        first; a stock amp, or a plain block's entry: as the stock left"""
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        f.w32(lp.PACK_AT, lp.word(grid=0) | FILTER_OFF)
        refresh = []
        f.stubs[0x28114A1C] = lambda: f.r0(0x28700000)
        f.stubs[0x280C9ACC] = lambda: (refresh.append(1), f.r0(0))
        lst = f.full_list()
        n, pid = len(lst), [struct.unpack_from("<H", it, 12)[0] for it in lst]
        for column in (0, 2):
            for to, it in enumerate(lst):
                stock = pid.index(pid[to])
                ours = it[0x2A:0x2C] == bytes(al.TAG)
                if not ours:
                    stock = to
                f.call(f.places["nam_closed"])
                f.open(column, 12, 2, top=7, chosen=stock, mtop=5)
                f.cur, f.picks[:], refresh[:] = it[0x29] if ours else 0, [], []
                f.call(f.places["nam_open"])
                s = f.state()
                first = 0 if to <= 3 else n - 8 if to > n - 4 else to - 4
                self.assertEqual((s["chosen"], s["mtop"]), (to, 5 if to == stock else first), (column, to))
                self.assertEqual((f.window(), f.picks, len(refresh)), (None, [], int(to != stock)), (column, to))
        f.open(2, 12, 0, top=7, chosen=1, mtop=0)
        f.call(f.places["nam_open"])
        self.assertEqual((f.state()["chosen"], f.window()), (1, None), "Guitar: untouched")

    def test_junk_and_zero_tables(self):
        """Junk bytes (above 4) count as 0; every byte 0 or junk, or no "HXPI", or the marker 0: the tabs of before"""
        for card in (kind_header({n: 7 for n in CAPS}), kind_header({}), kind_header(KINDS, marker=0),
                     b"HXPC" + kind_header(KINDS)[4:]):
            f = Floor(CAPS, kinds=card)
            self.assertEqual(f.tabs()[0], ["Amps", "Pedals", "Blocks"])
            got = [it[0x29] for it in f.full_list() if it[0x2A:0x2C] == bytes(al.TAG)]
            self.assertEqual(got, LITES + PEDALS)
        f = Floor(CAPS, kinds={1: 7, 9: 1})
        self.assertEqual(f.tabs()[0], ["Amps", "Amp+Cab", "Pedals", "Other"],
                         "one real kind: by kind; the Pedal files (0) in Pedals, the rest (junk, 0) in Other")
        self.assertEqual(f.tabs()[1][:2], [AMPS, PEDALS_TAB])


# a Floor's own store (numbers 9..30, their kinds as its header has them): 2 amps, 11 amp + cab (two pages), 7 pedals,
# one of other and one of unknown kind (Other, with the five block types)
UNIT_KINDS = dict(zip(range(9, 31), (2, 2, 3, 3, 3, 3, 2, 2, 3, 2, 2, 2, 2, 2, 1, 4, 3, 3, 2, 0, 2, 1)))
UNIT_CAPS = {n: ("pedal" if k == 3 else "lite", f"Cap {n:02d}") for n, k in UNIT_KINDS.items()}
U_AMPS = [n for n, k in UNIT_KINDS.items() if k == 1]
U_CAB = [n for n, k in UNIT_KINDS.items() if k == 2]
U_PEDALS = [n for n, k in UNIT_KINDS.items() if k == 3]
U_OTHER = [n for n, k in UNIT_KINDS.items() if k in (0, 4)]
U_BLOCKS = [-380, -383, -768, -516, -572]


@NEED
class TestUnitKinds(unittest.TestCase):
    """The tabs filter, on a unit's own kinds: each tab its own cards, its own pages, its own edges"""

    def test_cards_per_tab(self):
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        self.assertEqual((len(U_AMPS), len(U_CAB), len(U_PEDALS), len(U_OTHER)), (2, 11, 7, 2))
        self.assertEqual(TestKindTabs().walk(f), [(AMPS, 0, U_AMPS), (AMPCAB, 0, U_CAB), (PEDALS_TAB, 0, U_PEDALS),
                                                  (OTHER, 0, U_OTHER + U_BLOCKS)])

    def test_default_tab_on_a_new_place(self):
        """Into NAM's models from the rail with no NAM block's list opened (a new place, another block): Amp+Cab, its
        first card (picked)"""
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        f.open(0, 12, 2, top=7)
        f.picks.clear()
        s = f.key(RIGHT)
        self.assertEqual((s["col"], s["chosen"], s["mtop"], f.u32(f.places["nam_tab"])), (2, 0, 0, AMPCAB))
        self.assertEqual(f.numbers(), U_CAB)
        self.assertEqual(f.picks[-1], ("number", U_CAB[0]))
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)                     # the list shown on a Guitar amp: the same
        f.open(2, 12, 0, top=7)
        f.call(f.places["nam_open"])
        self.assertEqual(f.u32(f.places["nam_tab"]), AMPCAB)
        f.open(0, 12, 2, top=7)
        s = f.key(RIGHT)
        self.assertEqual((s["chosen"], f.numbers()), (0, U_CAB))

    def test_open_on_the_blocks_capture(self):
        """The list shown on a NAM block: the tab of its capture, the capture chosen on its page (Amp+Cab's tenth: the
        second page); a capture of unknown kind: Other"""
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        f.stubs[0x28114A1C] = lambda: f.r0(0x28700000)
        f.stubs[0x280C9ACC] = f.zero
        for number, tab in ((U_CAB[9], AMPCAB), (U_AMPS[1], AMPS), (28, OTHER), (U_PEDALS[3], PEDALS_TAB)):
            lst = f.full_list()
            pid = [struct.unpack_from("<H", it, 12)[0] for it in lst]
            at = next(i for i, it in enumerate(lst) if it[0x29] == number and it[0x2A:0x2C] == bytes(al.TAG))
            f.call(f.places["nam_closed"])                      # (the list closed before it shows again)
            f.open(2, 12, 2, top=7, chosen=pid.index(pid[at]), mtop=0)     # (the stock's choice: the first of the pid)
            f.cur = number
            f.call(f.places["nam_open"])
            s = f.state()
            self.assertEqual((f.u32(f.places["nam_tab"]), f.full_chosen()), (tab, at), number)
            self.assertEqual(f.numbers()[s["chosen"]], number)
            self.assertLessEqual(s["mtop"], s["chosen"])
            self.assertLess(s["chosen"], s["mtop"] + 8)
            f.call(f.places["nam_closed"])
        self.assertEqual(f.window(), None, "closed: the whole list")

    def test_pages_and_edges(self):
        """Amp+Cab (11): down pages to the tab's last page (first shown 3: nam_page's rule), never past it, the turn reaches its last
        card and no further; Amps (2): right of the second and down stay, nothing picked"""
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        self.assertEqual(f.window(), (len(U_AMPS), 11), "the folder's count: the tab's")
        for want in ((4, 3), (8, 3), (8, 3)):              # (the page showing the last four: the tab's last)
            s = f.key(DOWN)
            self.assertEqual((s["chosen"], s["mtop"]), want)
        for _ in range(5):
            s = f.turn(1)
        self.assertEqual((s["col"], s["chosen"], s["mtop"]), (2, 10, 3), "the turn: to the last, no further")
        self.assertEqual(f.numbers()[s["chosen"]], U_CAB[-1])
        while f.state()["col"] == 2 and f.state()["chosen"] >= 4:
            f.key(UP)
        f.key(UP)
        f.key(LEFT)
        s = f.key(DOWN)
        self.assertEqual((s["col"], s["chosen"], f.numbers()), (2, 0, U_AMPS))
        f.key(RIGHT)
        for key in (RIGHT, DOWN):
            f.picks.clear()
            s = f.key(key)
            self.assertEqual((s["col"], s["chosen"], f.picks), (2, 1, []), key)
        f.picks.clear()
        s = f.turn(1)
        self.assertEqual((s["chosen"], f.picks), (1, []))

    def test_same_type_card_keeps_the_block(self):
        """Walking from card to card of captures of the block's own type: only the Model changes (as the Model knob):
        no assignment body, which drops the block's controller entries and snapshot rows; onto another block type
        (a Pedal capture on an A2 Lite block) the body as before, then along that type the number only again"""
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        f.block_pid = 380                                           # an A2 Lite block (its Model another capture)
        f.cur = 99
        f.open(0, 12, 2, top=7)
        f.picks.clear()
        f.key(RIGHT)                                                # Amp+Cab's first: an A2 Lite capture
        f.key(RIGHT)
        f.key(RIGHT)
        self.assertEqual(f.picks, [("number", U_CAB[0]), ("number", U_CAB[1]), ("number", U_CAB[2])],
                         "same type: the number only, no re-assign")
        f.key(UP)
        f.key(RIGHT)                                                # Pedals: the NAM Pedal type
        f.picks.clear()
        f.key(DOWN)
        f.key(RIGHT)
        self.assertEqual(f.picks, [("block", 768), ("number", U_PEDALS[0]), ("number", U_PEDALS[1])])
        f.key(UP)
        f.key(RIGHT)                                                # Other: two captures, then the block types
        f.picks.clear()
        f.key(DOWN)
        f.key(RIGHT)
        f.key(RIGHT)
        self.assertEqual(f.picks, [("block", 380), ("number", U_OTHER[0]), ("number", U_OTHER[1]), ("block", 380)],
                         "a capture of another type: the body; a block type card: the stock's own assign")

    def test_list_view_whole_list(self):
        """The list view (grid off): the stock's whole list, no part"""
        f = Floor(UNIT_CAPS, kinds=UNIT_KINDS)
        f.w32(lp.PACK_AT, lp.word(grid=0) | FILTER_OFF)
        f.open(2, 12, 2, top=7, chosen=3)
        self.assertEqual((f.window(), len(f.nam_list())), (None, 27))
        s = f.key(DOWN)
        self.assertEqual((f.window(), s["col"]), (None, 2))


ICONS, TR_CARDS, MARKS = 0x29A00000, 0x28031000, 0x28050010
FAVORITES_AT = 0x28710000                                        # (the favorites' store here: names 0x150 apart, + 1)
GRID_CELL = lambda i: (198 + 150 * (i & 3), 58 + 138 * (i >> 2))      # a card of the grid (look_panel.c cell)
DRAWINGS = (380, 383, 516, 572, 768)                             # the type drawings' order (title_row.py)


@NEED
class TestCardPictures(unittest.TestCase):
    """A capture's card: its own picture when the store has one, else its type's drawing (the amp box with the type's word, the
    Pedal's stompbox), in the grid, its preview, the list view and the favorites"""
    MINE = (1, 7)                                                # CAPS with a picture of their own: a Lite, a Pedal

    def floor(self, mine=MINE, store=True, grid=True):
        f = Floor(CAPS, kinds=KINDS)
        if not grid:
            f.w32(lp.PACK_AT, lp.word(grid=0) | FILTER_OFF)
        h = bytearray(5120 + 3 * 512 * len(self.MINE) * 2)
        if store:
            struct.pack_into("<4sHHIHH", h, 0, b"HXPI", 36, 1024, 0, len(self.MINE), 6)
            h[144:1912] = b"\xff" * (1912 - 144)
            struct.pack_into("<H", h, 1912, 380)
            struct.pack_into("<128H", h, 1920, *[self.MINE.index(n) if n in mine else 0xFFFF for n in range(1, 129)])
            for k in range(len(self.MINE)):
                h[5120 + 3072 * k:5120 + 3072 * k + 2592] = struct.pack("<H", 0x1234 + k) * 1296
        f.u.mem_write(ICONS, bytes(h))
        return f

    def wanted(self, f, item, mine=MINE):
        """the picture an entry's card should have"""
        n, pid = item[0x29], struct.unpack_from("<H", item, 12)[0]
        if item[0x2A:0x2C] == bytes(al.TAG) and n in mine:
            return struct.pack("<H", 0x1234 + self.MINE.index(n)) * 1296
        art = f.rd(TR_CARDS + 2592 * DRAWINGS.index(pid), 2592)
        assert any(art)
        return art

    def shown(self, f, i, picture):
        """the grid's card i has this picture (every second pixel is the picture's own)"""
        x, y = GRID_CELL(i)
        for j in range(36):
            row = struct.unpack("<72H", f.rd(FRAME + 2 * (800 * (y + 8 + 2 * j) + x + 37), 144))[::2]
            want = struct.unpack_from("<36H", picture, 72 * j)
            if [w or g for w, g in zip(want, [f.ground] * 36)] != list(row):
                return False
        return True

    def cards(self, f, mine=MINE, items=None):
        """the cards on show are right -> their entries"""
        items = items or f.nam_list()[f.state()["mtop"]:][:8]
        for i, item in enumerate(items):
            x, y = GRID_CELL(i)
            f.ground = struct.unpack("<H", f.rd(FRAME + 2 * (800 * (y + 8) + x + 30), 2))[0]
            self.assertTrue(self.shown(f, i, self.wanted(f, item, mine)), (i, item[14:30]))
        return {(item[0x29], struct.unpack_from("<H", item, 12)[0]) for item in items}

    def test_grid(self):
        """every tab, with the store's pictures and with no store at all"""
        for mine, store in ((self.MINE, True), ((), False)):
            f, seen = self.floor(store=store), set()
            f.open(0, 12, 2, top=7)
            f.key(RIGHT)
            for k in range(4):
                TestKindTabs.to_tab(f, k)
                f.key(DOWN)
                seen |= self.cards(f, mine)
            self.assertEqual({pid for _, pid in seen}, set(DRAWINGS))
            self.assertTrue({n for n, _ in seen} >= {1, 2, 3, 7, 8}, seen)

    def test_list_view_drawings_are_whole(self):
        """The list view's rows hold 32 of a picture's 36 rows: a type's drawing loses none of its lines, the Pedal's its plain
        rows only (the grid's keeps all 36)"""
        f = self.floor(store=False, grid=False)
        items, seen = [], set()
        f.open(2, 12, 2, top=7, chosen=3)
        for _ in range(4):
            items = f.nam_list()[f.state()["mtop"]:][:8]
            for i, item in enumerate(items):
                pid = struct.unpack_from("<H", item, 12)[0]
                art = f.rd(TR_CARDS + 2592 * DRAWINGS.index(pid), 2592)
                rows = [struct.unpack_from("<36H", art, 72 * j) for j in range(36)]
                if pid == 768:
                    self.assertTrue(rows[3] == rows[2] and rows[12] == rows[11] and rows[21] == rows[22] == rows[20])
                    rows = [r for j, r in enumerate(rows) if j not in (3, 12, 21, 22)]
                else:
                    self.assertFalse(any(map(any, rows[:2] + rows[34:])))
                    rows = rows[2:34]
                at = FRAME + 2 * ((24 + 39 * i) * 800 + 484)
                got = [struct.unpack("<36H", f.rd(at + 1600 * j, 72)) for j in range(32)]
                ground = struct.unpack("<H", f.rd(at - 2, 2))[0]
                self.assertEqual([[bool(v) for v in r] for r in rows], [[v != ground for v in r] for r in got],
                                 (i, pid, item[14:30]))
                seen.add(pid)
            for _ in range(8):
                f.key(DOWN)
        self.assertEqual(seen, set(DRAWINGS))

    def test_preview(self):
        """in the bar, before the models are entered: each tab's first cards"""
        f, seen = self.floor(), set()
        f.open(0, 12, 2, top=7)
        f.key(RIGHT)
        for k in range(4):
            TestKindTabs.to_tab(f, k)
            self.assertEqual(f.state()["col"], 1)
            tab = (K_AMPS, K_CAB, K_PEDALS, K_OTHER)[k]
            items = [it for it in f.full_list() if (it[0x29] in tab if it[0x2A:0x2C] == bytes(al.TAG) else k == 3)]
            seen |= self.cards(f, items=items)
        self.assertEqual({pid for _, pid in seen}, set(DRAWINGS))

    def test_list_view(self):
        f = self.floor(grid=False)
        for top in (0, 8, 11):
            f.open(2, 12, 2, top=7, chosen=top, mtop=top)
            for i, item in enumerate(f.nam_list()[top:top + 8]):
                at = f.u32(f.places["pictured"] + 4 * i)
                self.assertTrue(at, (top + i, item[14:30]))
                self.assertEqual(f.rd(at, 2592), self.wanted(f, item), (top + i, item[14:30]))

    def test_list_view_pictures_go_with_their_rows(self):
        """out of the models with the joystick, the stock's own keys and fills: a row it hides keeps no picture; back in,
        they are there again. The stock's amps and NAM"""
        for type_ in (0, 2):
            f = self.floor(grid=False)
            f.u.mem_write(ICONS + 144, bytes(1912 - 144))               # a picture for every stock model
            f.open(1, 12, type_, top=7)
            f.key(RIGHT)
            self.assertEqual(f.state()["col"], 2)
            lit = lambda: [any(any(f.rd(FRAME + 2 * ((24 + 39 * i + j) * 800 + 484), 72)) for j in range(32)) for i in range(8)]
            self.assertEqual(lit(), [True] * 8, type_)
            for k in (LEFT, LEFT):
                f.key(k)
                self.assertFalse(any(f.b(MODELS + 0x30 * i + 0x2A) for i in range(8)), (type_, f.state()))
                self.assertFalse(any(lit()), (type_, f.state(), lit()))
            f.key(RIGHT)
            f.key(RIGHT)
            self.assertEqual(lit(), [True] * 8, type_)

    def test_list_view_rows_in_nams_colour(self):
        """the chosen row: violet in Amp > NAM, Amp's red for the stock's amps; the category's own card stays red. (The waiting
        row's dashes: test_browse_draw.py)"""
        def look(f, x, y, w):
            """a card's ground, and the colours its top edge has"""
            row = struct.unpack(f"<{w}H", f.rd(FRAME + 2 * (800 * y + x), 2 * w))
            return struct.unpack("<H", f.rd(FRAME + 2 * (800 * (y + 18) + x + w - 12), 2))[0], set(row[16:-16])
        c5 = lambda r, g, b: r << 10 | g << 5 | b
        cards = {0: (c5(6, 1, 2), c5(31, 0, 0) ^ 1), 2: (c5(3, 3, 7), c5(15, 12, 31) ^ 1)}
        card = c5(2, 3, 4)
        for type_, (ground, edge) in cards.items():
            f = self.floor(grid=False)
            f.open(2, 12, type_, top=7, chosen=2)
            self.assertEqual(look(f, 472, 22 + 39 * 2, 324), (ground, {edge}), type_)
            self.assertEqual(look(f, 472, 22 + 39 * 3, 324)[0], card, type_)
            at = next(i for i in range(8) if f.b(0x281897CC + 0x30 * i + 0x18) == 1)
            self.assertEqual(look(f, 4, 22 + 39 * at, 240), (cards[0][0], {cards[0][1]}), "the category")

    def favorites(self, f, names):
        """the favorites: [(its name, the entry's place in Amp > NAM)]"""
        for i, (name, at) in enumerate(names):
            f.u.mem_write(FAVORITES_AT + 0x150 * i + 1, name + b"\0")
            f.w32(FAVORITES_AT - 0x100 + 4 * i, at)
            f.w32(MODELS + 0x30 * i, FAVORITES_AT + 0x150 * i + 1)
            f.u.mem_write(MODELS + 0x30 * i + 0x2A, b"\1")
        # the stock's three calls as code, not hooks (a hook that sets the pc can leave the emulator inside an IT block)
        for at, code in ((0x280B20F0, struct.pack("<2H", 0x2000 | len(names), 0x4770)),            # movs r0, #n; bx lr
                         (0x280B2DD8, struct.pack("<2HI", 0x4800, 0x4770, FAVORITES_AT)),          # ldr r0, =; bx lr
                         # (favorites, row, out): out + 16 the entry's place, + 12 its category and type (12, 2)
                         (0x280B21D0, struct.pack("<10HI", 0x4B04, 0xF853, 0x3021, 0x6113, 0xF240, 0x230C, 0x8193, 0x2000,
                                                  0x4770, 0xBF00, FAVORITES_AT - 0x100))):
            f.stubs.pop(at, None)
            f.u.mem_write(at, code)

    def test_favorites(self):
        """a favorite of a capture: the picture of the Model saved in it, else its type's drawing, whatever it is called (the row's
        name and picture as both views take them; the painted cards are not checked: the emulator loses its IT state in the
        card's edge)"""
        for grid in (True, False):
            f = self.floor(grid=grid)
            f.open(2, 12, 2, top=7)
            items = f.full_list()
            at = {it[0x29]: k for k, it in enumerate(items) if it[0x2A:0x2C] == bytes(al.TAG)}
            name = lambda n: items[at[n]][14:30].split(b"\0")[0]
            fav = [(name(1), at[1]), (name(5), at[5]), (b"My lead", at[5]), (b"My drive", at[2]), (name(20), at[20]),
                   (name(1), at[2]), (name(5), at[1])]          # another capture's name
            f.open(0, 12, 2, top=7)                               # out of the models: the list whole again
            f.paint = lambda: None
            f.open(6, 1, 0, top=0)
            self.favorites(f, fav)
            for i, (_, k) in enumerate(fav):                      # the saved block: its first parameter, a whole number
                f.u.mem_write(FAVORITES_AT + 0x150 * i + 0x2C + 18, struct.pack("<BI", 2, items[k][0x29]))
            for i, (label, k) in enumerate(fav):
                f.call(f.base + f.syms["al_row"], i, EV)
                got = f.call(f.places["row_picture"], i, f.u32(EV), int(grid))
                self.assertTrue(got, label)
                self.assertEqual(f.rd(got, 2592), self.wanted(f, items[k]), label)


if __name__ == "__main__":
    unittest.main()
