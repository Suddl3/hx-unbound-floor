"""amp_list: the NAM amp list run in unicorn on a built image, with m4/amp_list.bin and its patches as amp_list.apply_e0
writes them. Runs the stock boot scan (init and scan), the stock count / item getters, Look A's count call, the
stock reset pass, the boot stub, al_tick / al_fill over a made-up name cache, the assign stub with the IR filter's
if_assign behind it, and Look A's far part (picture_of_name, the model grid's picture call) over a made-up icon
store. Stand-ins: the assignment body, get_param and CORE_ADJUST (recorded), the store's nc_init and AFB's init,
ui_addListenerNamed (recorded), the card's sector read and its mutex's try and unlock (a made-up card: the icon store
header's kind table, TestKinds).

Needs two images (not in the repository), skipped without them:
  HX_FLOOR_HXF    the stock Helix_Floor_v3.80.0_0x7d01f5efb.hxf
  HX_FLOOR_BUILD  a --mix SMNLFIV image as the build hands it to amp_list.py (its input file: Look A with NAM in the
                  rail, no amp list yet); the test applies the amp list to it itself, and runs the same scenarios on it
                  as it is ("without the module"). Not one built with NAM_AMP_LIST=0: its Look A has no calls of the
                  module, and amp_list.py refuses it

    HX_FLOOR_HXF=... HX_FLOOR_BUILD=... python test_amp_list.py [--without]

--without runs every machine on the image as built, without the module (its patches, its code): the tests of what
the module does fail there (the run lists them), the ones of what must stay as it is pass.

Also the assembled bytes against the committed binary when zig is installed, and the name cut against NAME_CASES.
"""
import os
import re
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amp_list as al  # noqa: E402
import nam_store as NS  # noqa: E402
import settings  # noqa: E402
from unicorn import (Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_READ,  # noqa: E402
                     UC_HOOK_MEM_WRITE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

STOCK_HXF = os.environ.get("HX_FLOOR_HXF")
WITHOUT = "--without" in sys.argv       # every machine on the image without the module: the module's tests must fail
BUILD = os.environ.get("HX_FLOOR_BUILD")
NEED = unittest.skipUnless(STOCK_HXF and BUILD, "HX_FLOOR_HXF (stock) and HX_FLOOR_BUILD (SMNLFIV) not set")
BSS, BSS_END = 0x28156D20, 0x285A3210    # the stock's zeroed data in SDRAM, cleared by the reset code
STACK, BUF, RET = 0x20080000, 0x20090000, 0x20098000
CTX, BLOCK, KEY = 0x20060000, 0x0A, 0x20061000
MAP, MAP_N = 0x284E575C, 833
HOME_VIEW, MODELS_NODE, APP_STARTED = 0x2818C21C, 0x28175358, 0x28185321
BODY, GET_PARAM, ADJUST, UI_ADD = 0x28148908, 0x2813AAB8, 0x2814B134, 0x2808C1E4
JOYSTICK_RET = 0x28092649               # the joystick's call of the stub (0x28092644)
_FP = settings.registry("ir_filter.enabled")   # IR/NAM Slot Filter: pack word 58's bit (stored inverted: 0 = On)
FILTER = settings.RECORDS + settings.RECORD * _FP.word + settings.VALUE
# Look A's three functions that call the module through its veneers, by their first bytes (their places differ by variant)
LOOK_CALLS = {"entry_name": "41f60001c2f6fa1109684ff6df02cff2000291421cbf0e30",
              "entry_picture": "80b541f6000cc2f6fa1c8646", "row_name": "f0b581b00c4641f60001c2f6fa110a68"}
ICONS, SIDE, SECTORS = 0x29A00000, 36, 6
CARDS = {"lite": 0x28031000, "full": 0x28031A20, "l16": 0x28032440, "l14": 0x28032E60, "pedal": 0x28033880}
#       Look A's drawing of each NAM type (m4/look_panel.c nam_card: 36 x 36), for an entry without a picture of its own
EMMC_READ, TRYLOCK, MUNLOCK, CARD_MUTEX = 0x1000504C, 0x28156C90, 0x281569F8, 0x10080000
KEPT = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
        UC_ARM_REG_R11)
KINDS = {"lite": (2, 0), "l16": (2, 1), "l14": (2, 2), "pedal": (3, 0), "full": (1, 0)}
PID = {"lite": 380, "l16": 516, "l14": 572, "pedal": 768, "full": 383}
NAME_CASES = [                          # (the name cache's name, Look A's (NAMES, 25), the item's own (16))
    ("Plexi", "Plexi", "Plexi"),
    ("Exactly twenty-five chars", "Exactly twenty-five chars", "Exactly twenty-f"),   # no space from 8 on: the room
    ("Mesa Boogie Mark IV Lead Channel", "Mesa Boogie Mark IV Lead", "Mesa Boogie Mark"),  # the last space / at 16
    ("Friedman BE-100 Deluxe - Clean", "Friedman BE-100 Deluxe", "Friedman BE-100"),  # ... and the dash before it
    ("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123", "ABCDEFGHIJKLMNOPQRSTUVWXY", "ABCDEFGHIJKLMNOP"),    # no space: the room
    ("Short then averyveryverylongword", "Short then averyveryveryl", "Short then"),  # (25: the space before 12)
    ("Twenty-five then a space here", "Twenty-five then a space", "Twenty-five then"),  # a space right at the room
    ("FNDR BFDRI VB Clean Amp", "FNDR BFDRI VB Clean Amp", "FNDR BFDRI VB"),    # names a Floor showed cut wrong
    ("APP-SD1-Boost-III Amp", "APP-SD1-Boost-III Amp", "APP-SD1-Boost-II"),
    ("Bad\x01byte", "Bad?byte", "Bad?byte"),
]

_IMAGES = {}


def images(path=None):
    """{stock: Image, base: Entry 0 as built, amp: with the amp list, info, log} for BUILD (or path)"""
    path = path or BUILD
    if path not in _IMAGES:
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(STOCK_HXF)
        out = {"stock": sm.Image(sm.pa.get_entry_swapped(data, 0))}
        data, _ = sm.pa.load_l6ia_from_any(path)
        base = sm.pa.get_entry_swapped(data, 0)
        new, info, log = al.apply_e0(base)
        al.verify_e0(new, base, info)
        out.update(base=base, amp=new, info=info, log=log)
        _IMAGES[path] = out
    return _IMAGES[path]


def look(path=None):
    """{name: address} in Look A's far part of BUILD (or path): m4/look_a_nam*.json's places and LOOK_CALLS."""
    import hashlib
    import stage_main as sm
    im = sm.Image(images(path)["base"])
    (n, q), = [(n, q) for a, n, q in al.look_blob(im)[1] if a == al.FAR_AT]
    far = bytes(im.b[q:q + 4 * n])
    out = dict(al.nam_looks()[hashlib.md5(far).hexdigest()])
    for name, head in LOOK_CALLS.items():
        head = bytes.fromhex(head)
        assert far.count(head) == 1, name
        out[name] = al.FAR_AT + far.index(head)
    return out


def word(kind, cls=0, state="NAMED", gen=1):
    k, _ = KINDS[kind]
    return NS.TITLE_TAG << 24 | gen << 8 | NS.TITLE_STATE[state] | (k - 1) << 2 | cls << 4


cut = al.cut_name


class Floor:
    def __init__(self, amp=True, path=None):
        import stage_main as sm
        I = images(path)
        e0 = I["amp"] if amp and not WITHOUT else I["base"]
        self.amp, self.info = amp, I["info"]
        self.base = I["info"]["base"]
        self.syms = I["info"]["syms"]
        im = sm.Image(e0)
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000), (0x50000000, 0x10000)):
            u.mem_map(b, s)
        for _, p, l, d, _ in im.segs:
            u.mem_write(d, bytes(im.b[p:p + l]))
        blob = al.look_blob(im)
        for a, w, q in blob[1]:                             # Look A's reset copy
            u.mem_write(a, bytes(im.b[q:q + 4 * w]))
        self.parts = {a for a, _, _ in blob[1]}
        u.mem_write(BSS, bytes(BSS_END - BSS))              # as the reset code does: Look A's stored parts lie in there
        u.mem_write(RET, b"\x00\xbf\x00\xbf")
        lit = self.u32(0x28137B00)
        u.mem_write(lit + 8, b"\x02")                       # the app's ready byte (0x28137af0)
        self.w32(al.FOLDER_CNT, self.info["ntypes"])        # the boot stub's hide_engine
        self.calls, self.stubs, self.writes = [], {}, []
        self.cur = 1                                         # get_param's value
        self.body_ret = 0
        self.card, self.busy, self.read_fails = {}, 0, False  # the card: {sector: 512 B} (else zeros); busy tries
        for a, f in ((BODY, self._body), (GET_PARAM, self._get), (ADJUST, self._adjust), (UI_ADD, self._uiadd),
                     (0x28109CE8, self._zero), (0x28109A84, self._zero), (EMMC_READ, self._read),
                     (TRYLOCK, self._trylock), (MUNLOCK, self._munlock)):
            self.stubs[a] = f
        u.hook_add(UC_HOOK_CODE, self._hook)
        u.hook_add(UC_HOOK_MEM_WRITE, lambda uc, acc, a, n, v, _: self.writes.append((a, n, v)))

    # memory
    def u32(self, a):
        return struct.unpack("<I", self.u.mem_read(a, 4))[0]

    def w32(self, a, v):
        self.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))

    def rd(self, a, n):
        return bytes(self.u.mem_read(a, n))

    # stand-ins
    def _hook(self, uc, addr, size, _):
        f = self.stubs.get(addr)
        if f:
            f()
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _regs(self, *rs):
        return tuple(self.u.reg_read(r) for r in rs)

    def _zero(self):
        self.u.reg_write(UC_ARM_REG_R0, 0)

    def _body(self):
        self.calls.append(("body",) + self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        self.u.reg_write(UC_ARM_REG_R0, self.body_ret & 0xFFFFFFFF)

    def _get(self):
        r0, r1, r2, r3 = self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        self.calls.append(("get", r0, r1, struct.unpack("<iIB", self.rd(r2, 9))))
        self.u.mem_write(r3, bytes([2]) + struct.pack("<I", self.cur))
        self.u.reg_write(UC_ARM_REG_R0, 0)

    def _adjust(self):
        r0, r1, r2, r3, sp = self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)
        d = r3 - (1 << 32) if r3 >> 31 else r3
        self.calls.append(("adjust", r0, r1, struct.unpack("<iIB", self.rd(r2, 9)), d, self.rd(sp, 1)[0], sp % 8))
        self.u.reg_write(UC_ARM_REG_R0, 0)

    def _read(self):
        r0, r1, r2 = self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)
        self.calls.append(("read", r0, r1, r2))
        if self.read_fails:
            self.u.reg_write(UC_ARM_REG_R0, 0xFFFFFFFB)
            return
        self.u.mem_write(r0, b"".join(self.card.get(r1 + k, bytes(512)) for k in range(r2)))
        self.u.reg_write(UC_ARM_REG_R0, 0)

    def _trylock(self):
        self.calls.append(("trylock", self._regs(UC_ARM_REG_R0)[0]))
        busy = self.busy > 0
        self.busy -= busy
        self.u.reg_write(UC_ARM_REG_R0, 0xFFFFFFFF if busy else 0)

    def _munlock(self):
        self.calls.append(("unlock", self._regs(UC_ARM_REG_R0)[0]))
        self.u.reg_write(UC_ARM_REG_R0, 0)

    def kinds(self, kinds=None, magic=b"HXPI", marker=380, raw=None):
        """The card's icon store header (sectors 0..4): {number: kind byte} at 2176 (raw: the 128 bytes as given)."""
        h = bytearray(al.KSECS * 512)
        h[0:4] = magic
        struct.pack_into("<HH", h, 4, SIDE, 1024)
        struct.pack_into("<H", h, al.NAM_MARK, marker)
        for k in range(128):
            struct.pack_into("<H", h, 1920 + 2 * k, 0xFFFF)
        tab = raw if raw is not None else bytes((kinds or {}).get(n, 0) for n in range(1, 129))
        h[al.KIND_TAB:al.KIND_TAB + 128] = tab
        for k in range(al.KSECS):
            self.card[al.ICON_STORE + k] = bytes(h[512 * k:512 * (k + 1)])
        return bytes(h)

    def _uiadd(self):
        r0, r1 = self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1)
        self.calls.append(("ui_add", r0, self.rd(r1, 16).split(b"\0")[0], self.u32(r0 + 8), self.rd(r0 + 0x10, 1)[0]))
        self.u.reg_write(UC_ARM_REG_R0, 0)

    def call(self, fn, *args, stack=(), lr=RET | 1, count=5_000_000, regs=None):
        u = self.u
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v & 0xFFFFFFFF)
        for r, v in (regs or {}).items():
            u.reg_write(r, v)
        sp = STACK - 4 * len(stack)
        for i, v in enumerate(stack):
            u.mem_write(sp + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
        kept = {r: 0x1000 + r for r in KEPT}
        for r, v in kept.items():
            if not regs or r not in regs:
                u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_LR, lr)
        u.emu_start(fn | 1, lr & ~1, count=count)
        assert u.reg_read(UC_ARM_REG_PC) == lr & ~1, hex(u.reg_read(UC_ARM_REG_PC))
        assert u.reg_read(UC_ARM_REG_SP) == sp, "the stack is as it came"
        for r, v in kept.items():
            if not regs or r not in regs:
                assert u.reg_read(r) == v, f"register {r} not kept"
        r = u.reg_read(UC_ARM_REG_R0)
        return r - (1 << 32) if r >> 31 else r

    # the module
    def sym(self, name):
        return self.base + self.syms[name]

    def data(self, k):
        return self.u32(self.sym("al_data") + al.D[k])

    def ready(self, home=1, models=0, magic=NS.FN6C_MAGIC, tready=1, started=1):
        self.w32(NS.SB, magic)
        self.w32(NS.SB + NS.SB_OFF["TREADY"], tready)
        self.w32(HOME_VIEW, home)
        self.w32(MODELS_NODE, models)
        self.u.mem_write(APP_STARTED, bytes([started]))

    def store(self, entries, empty_rest=True):
        """entries {n: (kind, cls, state, name)}; every other number EMPTY (or untouched)."""
        if empty_rest:
            for n in range(1, NS.NCAP + 1):
                self.entry(n, NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["EMPTY"], "")
        for n, (kind, cls, state, name) in entries.items():
            self.entry(n, word(kind, cls, state), name)

    def entry(self, n, w, name, mask=0):
        a = NS.TITLE + NS.TITLE_ENTRY * (n - 1)
        self.u.mem_write(a, struct.pack("<I", w) + name.encode("latin-1")[:59].ljust(59, b"\0") + bytes([mask]))

    def fill(self):
        return self.call(self.sym("al_fill"))

    def folder(self):
        return self.u32(al.FOLDER_PTR), self.u32(al.FOLDER_CNT)

    def long_name(self, k):
        """NAMES[k]: entry k's name as Look A draws it"""
        b = self.rd(self.info["names"] + (al.ROOM + 1) * k, al.ROOM + 1)
        assert b[-1] == 0 and not any(b[b.index(0):])
        return b.split(b"\0")[0].decode("latin-1")

    def items(self):
        p, n = self.folder()
        return [self.rd(p + al.ISIZE * k, al.ISIZE) for k in range(n)]

    def getter_items(self):
        n = self.call(0x28126DC4, 12, 2)
        out = []
        for k in range(n):
            assert self.call(0x28126C70, 12, 2, k, BUF) >= 0
            out.append(self.rd(self.u32(BUF), al.ISIZE))
        return out


def name_of(it):
    return it[0xE:0xE + 26].split(b"\0")[0].decode("latin-1")


def pid_of(it):
    return struct.unpack_from("<H", it, 0xC)[0]


@NEED
class TestImage(unittest.TestCase):
    def test_stock_bytes(self):
        al.check_stock(images()["stock"])

    def test_constants_match_the_store_and_look_a(self):
        with open(al.SRC, encoding="ascii") as fh:
            text = fh.read()
        eq = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"^\.equ (\w+), (0x[0-9A-Fa-f]+|\d+)", text, re.M)}
        self.assertEqual(eq["SB"], NS.SB)
        self.assertEqual(eq["TITLE"], NS.TITLE)
        self.assertEqual(eq["TREADY"], NS.SB_OFF["TREADY"])
        self.assertEqual(eq["MAGIC"], NS.FN6C_MAGIC)
        self.assertEqual(eq["T_TAG"], NS.TITLE_TAG)
        self.assertEqual(eq["T_MASK"], NS.TITLE_MASK)
        self.assertEqual((eq["FOLDER_PTR"], eq["FOLDER_PTR"] + eq["CNT_OFF"]), (al.FOLDER_PTR, al.FOLDER_CNT))
        self.assertEqual((eq["TAG0"], eq["TAG1"], eq["MAXN"], eq["MAXE"], eq["ISIZE"], eq["ROOM"]),
                         al.TAG + (al.MAXN, al.MAXE, al.ISIZE, al.ROOM))
        self.assertEqual([eq["AL_RET1"], eq["AL_RET2"], eq["AL_RET3"]], list(al.RETS))
        self.assertEqual(NS.TITLE_KIND_SHIFT, 2)
        self.assertEqual(NS.TITLE_CLASS_SHIFT, 4)
        self.assertTrue(0x29F90000 <= look()["card_picture"] < 0x29FA0000)      # the image's far part is a NAM one

    def test_layout(self):
        info = images()["info"]
        self.assertTrue(info["far"])
        self.assertEqual((info["items"], info["names"]), (al.ITEMS_AT, al.NAMES_AT), "in the NAM block")
        self.assertTrue(al.BLOCK <= al.ITEMS_AT and al.NAMES_AT + al.MAXE * (al.ROOM + 1) <= al.LISTS_END)
        self.assertTrue(0x28000000 <= al.BLOCK and al.BLOCK_END <= 0x29000000, "where Look A takes a list")
        self.assertTrue(0x10000000 <= info["base"] and info["base"] + info["size"] < 0x10100000)
        amp = __import__("stage_main").Image(images()["amp"])
        self.assertFalse(any(amp.rd(al.ITEMS_AT, al.NAMES_AT + al.MAXE * (al.ROOM + 1) - al.ITEMS_AT)), "zeros")
        self.assertEqual(info["ntypes"], 5)

    def test_block_must_be_stock(self):
        import stage_main as sm
        im = sm.Image(bytes(images()["base"]))
        im.wr(al.BLOCK_END - 4, b"\1\2\3\4")
        with self.assertRaises(SystemExit):
            al.place(im, 100)

    def test_without_switch_nothing(self):
        """The build step runs only with NAM_AMP_LIST=1 (build_floor2's hook), and the image applied is verify_e0's."""
        with open(os.path.join(al.HERE, "build_floor2.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('if os.environ.get("NAM_AMP_LIST") == "1":', src)
        self.assertIn('"NAM_AMP_LIST"', src[src.index("MIX_KEEP ="):src.index("MIX_KEEP =") + 200])


@NEED
class TestBootScan(unittest.TestCase):
    def scan(self, amp):
        f = Floor(amp)
        self.assertEqual(f.call(0x28134D84), 0)
        for k in range(MAP_N):
            f.w32(MAP + 4 * k, 0)
        r = f.call(0x2813E6F4)
        return r, [f.u32(MAP + 4 * k) for k in range(MAP_N)], f

    def test_same_map_with_and_without(self):
        r0, m0, _ = self.scan(False)
        r1, m1, f = self.scan(True)
        self.assertEqual((r0, r1), (0, 0))
        self.assertEqual(m0, m1, "the boot scan fills the same map, every model")
        anchors = {p: a for p, a in zip(al.ANCHOR_PIDS, f.info["anchors"])}
        folder = f.info["folder"]
        for pid in (380, 383, 516, 572, 768):
            self.assertTrue(folder <= m1[pid] < folder + 6 * al.ISIZE, pid)
        for pid, a in anchors.items():
            self.assertEqual(f.rd(m1[pid] + 4, 4), f.rd(a + 4, 4))
        self.assertGreater(sum(1 for v in m1 if v), 800)

    def test_anchor_never_written(self):
        f = Floor()
        f.ready()
        f.store({n: ("lite", 0, "NAMED", f"Cap {n}") for n in range(1, 129)})
        before = f.rd(f.info["folder"], 6 * al.ISIZE)
        f.writes.clear()
        self.assertEqual(f.fill(), 1)
        self.assertEqual(f.rd(f.info["folder"], 6 * al.ISIZE), before)
        lo, hi = f.info["folder"], f.info["folder"] + 6 * al.ISIZE
        self.assertFalse([a for a, n, _ in f.writes if lo <= a < hi])


@NEED
class TestFill(unittest.TestCase):
    def setUp(self):
        self.f = Floor()
        self.f.ready()

    def test_empty_store_folder_as_today(self):
        f = self.f
        f.store({})
        before = (f.folder(), [bytes(i) for i in f.items()])
        f.writes.clear()
        self.assertEqual(f.fill(), 1)
        self.assertEqual((f.folder(), [bytes(i) for i in f.items()]), before)
        self.assertEqual([pid_of(i) for i in f.getter_items()], list(al.VISIBLE))
        self.assertFalse([a for a, n, _ in f.writes if a < 0x20000000 or a >= 0x20100000]
                         and [a for a, n, _ in f.writes if a in (al.FOLDER_PTR, al.FOLDER_CNT)])

    def check(self, entries, want):
        """want: [(number, pid, name)] -> the folder holds them, then the block types."""
        f = self.f
        if entries is not None:                         # (None: the caller stored them)
            f.store(entries)
        self.assertEqual(f.fill(), 1)
        its = f.getter_items()
        self.assertEqual(its, f.items())
        self.assertEqual(f.call(0x2814781C, 12, 2), len(want) + 5)
        got = [(it[0x29], pid_of(it), name_of(it)) for it in its[:len(want)]]
        self.assertEqual(got, want)
        for it in its[:len(want)]:
            self.assertEqual(tuple(it[0x2A:0x2C]), al.TAG)
            sym = struct.unpack_from("<I", it, 4)[0]
            self.assertEqual(al.SYMBOL_PID[sym], pid_of(it))
            self.assertEqual(struct.unpack_from("<i", it, 8)[0], -1)
        self.assertEqual([pid_of(i) for i in its[len(want):]], list(al.VISIBLE))
        self.assertTrue(all(i[0x29:0x2C] == b"\0\0\0" for i in its[len(want):]))
        self.assertLessEqual(len(its), al.MAXE)
        return its

    def test_one(self):
        self.check({7: ("lite", 0, "NAMED", "Plexi Lead")}, [(7, 380, "Plexi Lead")])

    def test_thirty(self):
        e = {n: ("lite", 0, "NAMED", f"Capture name {n:03d}") for n in range(1, 61, 2)}
        self.check(e, [(n, 380, f"Capture name {n:03d}") for n in range(1, 61, 2)])

    def test_a_capture_at_every_number(self):
        """All 128 are listed, the pedals after the amps too, then the block types; the last one is picked like the first"""
        e = {n: ("pedal" if n % 3 == 0 else "lite", 0, "NAMED", f"P{n}") for n in range(1, 129)}
        order = [n for n in e if n % 3] + [n for n in e if n % 3 == 0]
        its = self.check(e, [(n, 768 if n % 3 == 0 else 380, f"P{n}") for n in order])
        self.assertEqual(len(its), 133)
        f = self.f
        self.assertEqual([f.long_name(k) for k in (0, 127)], ["P1", "P126"])
        for idx in (0, 122, 123, 127):
            _, calls = TestAssign.run_assign(None, f, al.RETS[0], idx=idx, cur=200)
            self.assertEqual(calls[-1][:5], ("adjust", CTX, BLOCK, (-2, 0, 0), order[idx] - 200), idx)

    def test_mixed_kinds_damaged_and_empty(self):
        e = {1: ("lite", 0, "NAMED", "A2"), 2: ("l16", 1, "NAMED", "Sixteen"), 3: ("l14", 2, "NAMED", "Fourteen"),
             4: ("pedal", 0, "NAMED", "Pedal"), 5: ("full", 0, "NAMED", "Full one"), 6: ("lite", 3, "NAMED", "Class 3"),
             7: ("pedal", 1, "NAMED", "Pedal 16"), 8: ("lite", 0, "EMPTY", "damaged"), 9: ("lite", 1, "NONAME", ""),
             128: ("l14", 2, "NAMED", "Last")}
        self.check(e, [(1, 380, "A2"), (2, 516, "Sixteen"), (3, 572, "Fourteen"), (5, 383, "Full one"), (9, 516, "Capture 9"),
                       (128, 572, "Last"), (4, 768, "Pedal")])     # the Lite captures, then the Pedal ones (NAM's tabs)

    def real(self):
        """The cache as the store writes it for test_cache_cases.CASES."""
        import test_cache_cases as NC
        for n, e in NC.entries().items():
            self.f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), e)
        return NC

    def test_numbers_with_versions(self):
        """On the entries the store writes: every number with a capture the Floor plays is listed once, as the smallest of its
        versions, and knows all of them; a Full stored as a version (place 5) plays
        nothing yet: not one of them, and no entry of its own."""
        NC = self.real()
        F, L, S, X, P = 1, 2, 4, 8, 16                       # A2 Full, A2 Lite, Lite 16, Lite 14, Pedal
        want = {1: (383, F), 2: (572, L | X), 3: (516, S | L), 4: (572, X), 21: (380, L), 22: (516, S), 23: (572, X),
                26: (572, L | S | X), 27: (516, F | S), 29: (383, F), 30: (572, S | X),
                5: (768, P), 24: (768, P), 28: (768, F | P), 31: (768, P)}
        its = self.check(None, [(n, pid, NC.name(n).decode()) for n, (pid, _) in want.items()])
        self.assertEqual({i[0x29]: i[al.VERS_AT] for i in its if i[0x29]}, {n: v for n, (_, v) in want.items()})
        self.assertTrue(all(i[al.VERS_AT] == 0 for i in its if not i[0x29]))

    def test_a_full_rewritten_before_its_mask(self):
        """The entry rewritten between its word and its mask: the list is not written now; the next fill lists it."""
        NC = self.real()
        f, a, done = self.f, NS.TITLE + NS.TITLE_ENTRY * 26, []

        def swap(u, access, addr, size, value, _):
            if not done:
                done.append(addr)
                u.mem_write(a, NC.entry(27, gen=2))
        h = f.u.hook_add(UC_HOOK_MEM_READ, swap, begin=a + NS.TITLE_MASK, end=a + NS.TITLE_MASK)
        try:
            self.assertEqual(f.fill(), 0)
        finally:
            f.u.hook_del(h)
        self.assertTrue(done)
        self.assertEqual(f.fill(), 1)

    def test_names_cut_and_equal(self):
        e = {10 + k: ("lite", 0, "NAMED", n) for k, (n, _, _) in enumerate(NAME_CASES)}
        e[30] = e[31] = ("lite", 0, "NAMED", "Same name")
        e.update({100: ("lite", 0, "NONAME", ""), 5: ("lite", 0, "NONAME", "")})
        want = [(5, 380, "Capture 5")] + [(10 + k, 380, w) for k, (_, _, w) in enumerate(NAME_CASES)] + \
            [(30, 380, "Same name"), (31, 380, "Same name"), (100, 380, "Capture 100")]
        self.check(e, want)
        longs = ["Capture 5"] + [w for _, w, _ in NAME_CASES] + ["Same name", "Same name", "Capture 100"]
        self.assertEqual([self.f.long_name(k) for k in range(len(longs))], longs)
        for n, w, w16 in NAME_CASES:
            self.assertEqual(cut(n), w, n)
            self.assertEqual(cut(n, al.SROOM, al.SCUTMIN), w16, n)
            self.assertLessEqual(len(w16), 16)

    def test_not_now(self):
        f = self.f
        f.store({3: ("lite", 0, "NAMED", "X")})
        before = f.folder()
        for kw in (dict(magic=0), dict(tready=0), dict(home=0), dict(models=1)):
            f.ready(**kw)
            self.assertEqual(f.fill(), 0, kw)
            self.assertEqual(f.folder(), before)
        f.ready()
        f.entry(50, 0x00000100, "")                          # not read yet (a refresh): not now
        self.assertEqual(f.fill(), 0)
        self.assertEqual(f.folder(), before)

    def test_word_changes_while_read(self):
        f = self.f
        f.store({3: ("lite", 0, "NAMED", "Changing")})
        a = NS.TITLE + NS.TITLE_ENTRY * 2
        hit = []

        def changer(uc, acc, addr, n, v, _):
            if not hit:
                hit.append(addr)
                uc.mem_write(a, struct.pack("<I", word("lite", 0, gen=2)))
        from unicorn import UC_HOOK_MEM_READ
        h = f.u.hook_add(UC_HOOK_MEM_READ, changer, begin=a + 4, end=a + 5)
        before = f.folder()
        self.assertEqual(f.fill(), 0)
        self.assertEqual(f.folder(), before)
        f.u.hook_del(h)
        self.assertEqual(f.fill(), 1)
        self.assertEqual(f.items()[0][0x29], 3)

    def test_folder_not_the_builds(self):
        f = self.f
        f.store({3: ("lite", 0, "NAMED", "X")})
        f.w32(al.FOLDER_CNT, 6)
        self.assertEqual(f.fill(), 2)
        self.assertEqual(f.folder()[1], 6)

    def test_write_order(self):
        f = self.f
        f.store({n: ("lite", n % 3, "NAMED", f"N{n}") for n in range(1, 40)})
        f.writes.clear()
        self.assertEqual(f.fill(), 1)
        items, data, names = f.info["items"], f.sym("al_data"), f.info["names"]
        seq = [(a, n) for a, n, _ in f.writes if not 0x20000000 <= a < 0x20100000]
        kinds = []
        for a, n in seq:
            if items <= a < items + al.MAXE * al.ISIZE:
                kinds.append("item")
            elif a == al.FOLDER_PTR:
                kinds.append("ptr")
            elif a == al.FOLDER_CNT:
                kinds.append("count")
            elif names <= a < names + al.MAXE * (al.ROOM + 1):
                kinds.append("name")
            elif data <= a < data + al.D["LSN"]:
                kinds.append("data")
            elif data + al.D["KSTATE"] <= a < data + al.D["KINDS"] + al.MAXN:
                kinds.append("kinds")                           # (al_kinds, before any entry)
            elif a == data + al.D["KEY"]:
                kinds.append("settings")                        # (what the entries were chosen by)
            else:
                self.fail(f"a write at {a:#x}")
        self.assertNotIn("kinds", kinds[kinds.index("item"):])
        self.assertEqual(kinds[-3:], ["ptr", "count", "data"])
        self.assertNotIn("ptr", kinds[:-3])
        self.assertNotIn("count", kinds[:-3])

    def test_tick_once(self):
        f = self.f
        f.store({2: ("lite", 0, "NAMED", "Tick")})
        f.u.mem_write(APP_STARTED, b"\0")
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual(f.data("STATE"), 0)
        f.ready(models=1)
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual((f.data("STATE"), f.folder()[1]), (0, 5))
        f.ready()
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual((f.data("STATE"), f.folder()[1], f.data("COUNT")), (1, 6, 6))
        f.store({2: ("lite", 0, "NAMED", "Tick"), 3: ("lite", 0, "NAMED", "Later")})
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual(f.folder()[1], 6, "written once: a store change waits for a restart")

    def test_number_kept_by_the_reset_pass(self):
        """The stock reset pass (0x2814bb30) writes +0x28 and the cost word +0x2c of every item: our +0x29..+0x2b
        stay."""
        f = self.f
        f.store({n: ("lite", 0, "NAMED", f"R{n}") for n in (4, 9, 77)})
        self.assertEqual(f.fill(), 1)
        p = f.folder()[0]
        for k in range(3):
            f.u.mem_write(p + al.ISIZE * k + 0x28, b"\0")
            f.w32(p + al.ISIZE * k + 0x2C, 0x12345678)
        f.writes.clear()
        f.call(0x2814BB30)
        its = f.items()
        self.assertEqual([it[0x29] for it in its[:3]], [4, 9, 77])
        self.assertTrue(all(tuple(it[0x2A:0x2C]) == al.TAG for it in its[:3]))
        self.assertTrue(all(it[0x28] == 1 for it in its[:3]), "the pass reached our entries")
        mine = [(a, n) for a, n, _ in f.writes if p <= a < p + 3 * al.ISIZE]
        self.assertTrue(mine)
        for a, n in mine:
            o = (a - p) % al.ISIZE
            self.assertTrue(o == 0x28 or (o == 0x2C and n == 4), (hex(o), n))

    def test_pass_writes_by_reading(self):
        """The availability pass (0x2814b604) and the reset pass store only byte +0x28 and the word +0x2c: no store
        with offset 0x29..0x2b in them (capstone), and 0x28134fb4 stores one word at its second argument."""
        try:
            import capstone
        except ImportError:
            self.skipTest("capstone")
        im = images()["stock"]
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        md.detail = True
        offs = []
        for lo, hi in ((0x2814B604, 0x2814BB30), (0x2814BB30, 0x2814BC10)):
            for i in md.disasm(im.rd(lo, hi - lo), lo):
                if i.mnemonic.startswith("str"):
                    for op in i.operands:
                        if op.type == capstone.arm.ARM_OP_MEM:
                            offs.append(op.mem.disp)
        self.assertIn(0x28, offs)
        self.assertFalse([o for o in offs if o in (0x29, 0x2A, 0x2B)])


@NEED
class TestBoot(unittest.TestCase):
    def run_stub(self, amp):
        import stage_full
        f = Floor(amp)
        stub, inits, hide, pool = al.boot_stub(__import__("stage_main").Image(images()["amp" if amp else "base"]))
        for name, w in inits:                                # the store's nc_init, AFB's init: recorded
            if (w & ~1) != f.sym("al_init"):
                f.stubs[w & ~1] = (lambda name=name: (f.calls.append((name,)), f._zero()))
        for _, w in [("old", f.info["oldinit"])]:
            f.stubs[w & ~1] = (lambda: (f.calls.append(("oldinit",)), f._zero()))
        f.w32(al.FOLDER_CNT, 6)
        frame = [0] * (0x208 // 4) + [0x44, RET | 1]
        sp0 = STACK - 4 * len(frame)
        for i, v in enumerate(frame):
            f.w32(sp0 + i * 4, v)
        u = f.u
        u.reg_write(UC_ARM_REG_R4, 0)
        u.reg_write(UC_ARM_REG_SP, sp0)
        u.emu_start(stage_full.BOOT_SITE | 1, RET, count=100000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), RET)
        return f

    def test_boot_registers_and_chains(self):
        f = self.run_stub(True)
        names = [c[0] for c in f.calls]
        self.assertEqual(names[-2:], ["ui_add", "oldinit"])
        ui = [c for c in f.calls if c[0] == "ui_add"][0]
        self.assertEqual(ui[1:], (f.sym("al_data") + al.D["LSN"], b"nam_alist", f.sym("al_tick") | 1, 3))
        self.assertEqual(f.folder()[1], 5, "hide_engine as before")
        self.assertEqual(f.data("STATE"), 0)

    def test_boot_without_module(self):
        f = self.run_stub(False)
        self.assertNotIn("ui_add", [c[0] for c in f.calls])
        self.assertEqual(f.folder()[1], 5)


@NEED
class TestAssign(unittest.TestCase):
    def run_assign(self, f, ret, cat=12, sub=2, idx=0, cur=1, filt=1):
        f.w32(FILTER, settings.PACK_WORD | (filt ^ 1) << _FP.lsb)     # (the other fields, the grid view's too: defaults)
        f.u.mem_write(KEY, bytes(0x20))
        f.u.mem_write(KEY + 0xC, bytes([cat, sub]))
        f.w32(KEY + 0x10, idx)
        f.calls.clear()
        f.cur = cur
        r = f.call(al.ASSIGN_STUB, CTX, BLOCK, KEY, 0x33, lr=ret)
        return r, list(f.calls)

    def filled(self, amp=True):
        f = Floor(amp)
        f.ready()
        f.store({5: ("lite", 0, "NAMED", "Five"), 9: ("l16", 1, "NAMED", "Nine"), 12: ("pedal", 0, "NAMED", "Twelve")})
        if amp:
            self.assertEqual(f.fill(), 1)
        return f

    def test_entry_sets_the_number_insert_and_replace(self):
        for filt in (1, 0):
            for ret in al.RETS:
                for idx, n in ((0, 5), (1, 9), (2, 12)):
                    f = self.filled()
                    r, calls = self.run_assign(f, ret, idx=idx, cur=1, filt=filt)
                    self.assertEqual(r, 0)
                    self.assertEqual(calls, [("body", CTX, BLOCK, KEY, 0), ("get", CTX, BLOCK, (-2, 0, 0)),
                                             ("adjust", CTX, BLOCK, (-2, 0, 0), n - 1, 0, 0)], (filt, hex(ret), idx))

    def test_browsing_pick_is_a_fourth_browser_call(self):
        """Blocks on Click or a delay (Browsing holds the pick and calls the stub from its own code, test_browse_picker's
        test_click_pick_calls_the_assign_stub_from_the_amp_lists_fourth_place): with D_RET4 its return address counts
        as one of the browser's; with D_RET4 0 (no Browsing) it is any other caller's."""
        ret4 = 0x28050EC3
        f = self.filled()
        r, calls = self.run_assign(f, ret4, idx=0)
        self.assertNotIn("get", [c[0] for c in calls], "D_RET4 0: not the browser")
        for idx, n in ((0, 5), (1, 9), (2, 12)):
            f = self.filled()
            f.w32(f.sym("al_data") + al.D["RET4"], ret4)
            r, calls = self.run_assign(f, ret4, idx=idx, cur=1)
            self.assertEqual(r, 0)
            self.assertEqual(calls, [("body", CTX, BLOCK, KEY, 0), ("get", CTX, BLOCK, (-2, 0, 0)),
                                     ("adjust", CTX, BLOCK, (-2, 0, 0), n - 1, 0, 0)], idx)
            r, calls = self.run_assign(f, al.RETS[1], idx=idx, cur=1)
            self.assertIn("adjust", [c[0] for c in calls], "the stock browser's calls as before")

    def test_already_on_the_number_and_failed_assign(self):
        f = self.filled()
        r, calls = self.run_assign(f, al.RETS[0], idx=1, cur=9)
        self.assertEqual([c[0] for c in calls], ["body", "get"])
        f.body_ret = -5
        r, calls = self.run_assign(f, al.RETS[0], idx=1)
        self.assertEqual((r, [c[0] for c in calls]), (-5, ["body"]))

    def stock_like(self, amp, **kw):
        f = self.filled(amp)
        return self.run_assign(f, **kw)

    def test_other_ways_unchanged(self):
        """The block types (after the entries), other folders, the joystick, a list that is not ours: the stub's old
        target (the IR filter's if_assign: body, then its settle) exactly as without the module."""
        cases = [dict(ret=al.RETS[0], idx=3), dict(ret=al.RETS[1], idx=7), dict(ret=al.RETS[0], cat=12, sub=0, idx=0),
                 dict(ret=al.RETS[2], cat=11, sub=2, idx=1), dict(ret=JOYSTICK_RET, idx=0), dict(ret=al.RETS[0], idx=50)]
        for kw in cases:
            for filt in (1, 0):
                with_m = self.stock_like(True, filt=filt, **kw)
                without = self.stock_like(False, filt=filt, **kw)
                self.assertEqual(with_m, without, kw)
                self.assertNotIn("get", [c[0] for c in with_m[1]])
        f = Floor()
        g = Floor(False)
        for a, n in ((0x28147DC8, 8), (0x28147E94, 8), (0x281272C0, 16), (0x28149174, 16)):
            self.assertEqual(f.rd(a, n), g.rd(a, n), hex(a))

    def run_jassign(self, f, ret, idx=0, cur=1, filt=1, cat=12):
        f.w32(FILTER, settings.PACK_WORD | (filt ^ 1) << _FP.lsb)
        f.u.mem_write(KEY, bytes(0x20))
        f.u.mem_write(KEY + 0xC, bytes([cat, 2]))
        f.w32(KEY + 0x10, idx)
        f.calls.clear()
        f.cur = cur
        r = f.call(al.JASSIGN_STUB, CTX, BLOCK, KEY, 0x33, lr=ret)
        return r, list(f.calls)

    def test_the_wheels_assign_sets_the_number(self):
        """The stub 0x28148a8c from the wheel, and from Browsing's wheel load: an entry's Model after the body (r3 = 1)"""
        for ret in (0x28092269, 0x28050EC3):
            for idx, n in ((0, 5), (1, 9), (2, 12)):
                r, calls = self.run_jassign(self.filled(), ret, idx=idx, cur=1)
                self.assertEqual((r, calls), (0, [("body", CTX, BLOCK, KEY, 1), ("get", CTX, BLOCK, (-2, 0, 0)),
                                                  ("adjust", CTX, BLOCK, (-2, 0, 0), n - 1, 0, 0)]), (hex(ret), idx))

    def test_the_wheel_back_on_the_capture_the_block_plays(self):
        """A Lite block at a Lite entry's number is on it, whichever versions the two are: the wheel's assign does nothing. A
        Pedal or a Full there, an A2 Lite at the Pedal's number, or another number: the body. The list's pick of the entry: the body"""
        def block(f, pid):
            f.stubs[0x28148CCC] = lambda: (f.u.mem_write(f.u.reg_read(UC_ARM_REG_R2), bytes(1) + struct.pack("<I", pid)),
                                           f._zero())
            return f
        for ret in (0x28092269, 0x28050EC3):
            for pid, idx, cur, nothing in ((380, 1, 9, True), (380, 1, 5, False), (572, 1, 9, True), (768, 1, 9, False),
                                           (383, 1, 9, False), (380, 2, 12, False), (516, 0, 5, True)):
                r, calls = self.run_jassign(block(self.filled(), pid), ret, idx=idx, cur=cur)
                self.assertEqual(r, 0)
                self.assertEqual("body" not in [c[0] for c in calls], nothing, (hex(ret), pid, idx, cur))
                self.assertFalse(nothing and "adjust" in [c[0] for c in calls])
        r, calls = self.run_assign(block(self.filled(), 380), al.RETS[0], idx=1, cur=9)
        self.assertIn("body", [c[0] for c in calls])

    def test_the_wheels_other_assigns_unchanged(self):
        """Another caller (the editor's set-model command), another folder, a block type (whose Model is only read, to
        know the place by)"""
        for filt in (1, 0):
            for kw in (dict(ret=0x280F25AF), dict(ret=0x28092269, cat=11), dict(ret=0x28092269, idx=3),
                       dict(ret=0x28092269, idx=60)):
                with_m, without = (self.run_jassign(self.filled(amp), filt=filt, **kw) for amp in (True, False))
                calls = [c for c in with_m[1] if c[0] != "get"]
                self.assertEqual((with_m[0], calls), without, kw)
                self.assertEqual(len(with_m[1]) - len(calls), kw.get("idx") == 3, kw)

    # numbers with several versions, as the store writes them (test_cache_cases): 27 a Full with a Lite 16 (and a Pedal,
    # which a Lite hides), 28 a Full with a Pedal, 26 the three Lites, 1 only a Full, 4 only a Lite 14
    def versions(self, refused=(), on=0, model=0):
        """The filled list; the block on preset id `on` (0: empty) at Model `model`; the body refuses the ids `refused`.
        -> (the machine, [each id the body was asked for])"""
        import test_cache_cases as NC
        f, asked = Floor(), []
        f.ready()
        for n, e in NC.entries().items():
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), e)
        self.assertEqual(f.fill(), 1)

        def desc():
            if on:
                f.u.mem_write(f.u.reg_read(UC_ARM_REG_R2), bytes(1) + struct.pack("<I", on))
            f.u.reg_write(UC_ARM_REG_R0, 0 if on else 0xFFFFFFFF)

        def body():
            _, _, key, _ = f._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
            k = f.rd(key, 0x20)
            if k[0xC:0xE] == bytes([12, 2]):                 # the browser's own key: the folder's item
                pid = pid_of(f.items()[struct.unpack_from("<I", k, 0x10)[0]])
            else:                                            # by the model, as the joystick's
                self.assertEqual((k[0], k[3:5], k[5:9], k[9:0x14]), (0, bytes(2), b"\xff" * 4, bytes(11)))
                pid = struct.unpack_from("<H", k, 1)[0]
            asked.append(pid)
            f.body_ret = -306 if pid in refused else 0
            f._body()
        f.stubs[0x28148CCC], f.stubs[BODY] = desc, body
        f.at = {i[0x29]: k for k, i in enumerate(f.items()) if i[0x29]}
        f.cur = model
        return f, asked

    def pick(self, n, run=None, ret=None, model=0, **kw):
        f, asked = self.versions(model=model, **kw)
        r, calls = (run or self.run_assign)(f, ret or al.RETS[0], idx=f.at[n], cur=model)
        turns = [c[4] for c in calls if c[0] == "adjust"]
        return r, asked, turns

    def test_a_pick_takes_the_full_where_it_fits_else_the_next_version(self):
        for run, ret in ((self.run_assign, al.RETS[0]), (self.run_jassign, 0x28092269), (self.run_jassign, 0x28050EC3)):
            for n, refused, want in (
                    (27, (), [383]), (27, (383,), [383, 516]), (28, (), [383]), (28, (383,), [383, 768]),
                    (26, (), [380]), (26, (380,), [380, 516]), (26, (380, 516), [380, 516, 572]), (1, (), [383]), (4, (), [572])):
                for on in (0, 100):
                    r, asked, turns = self.pick(n, run, ret, refused=refused, on=on, model=9)
                    self.assertEqual((r, asked, turns), (0, want, [n - 9]), (n, refused, on))

    def test_a_pick_nothing_fits(self):
        for n, asked in ((27, [383, 516]), (1, [383]), (26, [380, 516, 572])):
            r, got, turns = self.pick(n, refused=(383, 380, 516, 572, 768), on=100, model=9)
            self.assertEqual((r, got, turns), (-306, asked, []), n)

    def test_a_pick_on_a_nam_block(self):
        """The block on the version to load already: the number only (its assignments stay). The capture it plays already, in
        any version the number has: nothing (another version is the Version knob's, and the list opens on that entry)."""
        for on, model, refused, want in ((383, 5, (), ([], [22])), (383, 27, (), ([], [])), (516, 27, (), ([], [])),
                                         (380, 27, (), ([383], [])), (768, 27, (), ([383], [])), (516, 3, (383,), ([383], [24]))):
            r, asked, turns = self.pick(27, on=on, model=model, refused=refused)
            self.assertEqual((r, (asked, turns)), (0, want), (on, model, refused))

    def test_another_error_is_no_reason_for_a_smaller_version(self):
        """Not ready (-0x2c) or busy (-0x133): the pick fails as the stock's does, no Lite in place of a Full that fits."""
        f, asked = self.versions(model=9)
        body = f.stubs[BODY]
        for err in (-0x2C, -0x133):
            def fails():
                body()
                f.u.reg_write(UC_ARM_REG_R0, err & 0xFFFFFFFF)
            f.stubs[BODY] = fails
            asked.clear()
            r, calls = self.run_assign(f, al.RETS[0], idx=f.at[27], cur=9)
            self.assertEqual((r, asked, [c for c in calls if c[0] == "adjust"]), (err, [383], []))

    def test_a_full_gone_since_the_list_was_written(self):
        """File 27 is empty or a Lite now, the list not written again: no Full block on it; not read yet: as listed."""
        for w, want in ((word("full", state="EMPTY"), [516]), (word("lite", 1), [516]), (0, [383]), (word("full", state="NONAME"), [383])):
            f, asked = self.versions(model=9)
            f.w32(NS.TITLE + NS.TITLE_ENTRY * 26, w)
            r, _ = self.run_assign(f, al.RETS[0], idx=f.at[27], cur=9)
            self.assertEqual((r, asked), (0, want), hex(w))

    def test_an_entry_fits_where_any_of_its_versions_does(self):
        """The stock's availability pass from the item's cost on, its budget check a stand-in that says which symbols fit."""
        from unicorn.arm_const import (UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R8, UC_ARM_REG_R11)
        f, _ = self.versions()
        items, dsp, total, own = f.folder()[0], 0x20006000, 5000, 700
        sym = {p: s for s, p in al.SYMBOL_PID.items()}
        full = f.data("ANCF")
        f.w32(full + 0x2C, 100)
        f.u.mem_write(dsp, b"\0")
        for n, other, fits, want in (
                (27, 516, (516,), 1), (27, 516, (383,), 1), (27, 516, (), 0), (27, 516, (383, 516), 1), (1, 383, (383,), 1),
                (1, 383, (), 0), (28, 768, (383,), 1), (28, 768, (768,), 1), (26, 572, (383,), 0), (26, 572, (572,), 1),
                (4, 572, (383,), 0), (None, 380, (383,), 0), (None, 383, (383,), 1)):
            k = f.at[n] if n else next(i for i, e in enumerate(f.items()) if not e[0x29] and pid_of(e) == other)
            item, asked = items + al.ISIZE * k, []
            f.w32(item + 0x2C, 2800)

            def check():
                r0, r1, lr, sp = f._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR, UC_ARM_REG_SP)
                self.assertEqual((r0, lr, sp % 8), (0, al.PASS_SITE | 1, 0), "the budget hook knows the pass by its return")
                it = f.u32(sp + 0x38)
                asked.append(it)
                self.assertEqual(r1, total - own + f.u32(it + 0x2C))
                f.u.reg_write(UC_ARM_REG_R0, int(f.u32(it + 4) in [sym[p] for p in fits]))
            f.stubs[0x28135070] = check
            stack = [0] * 0x2C
            stack[0x38 // 4], stack[0x3C // 4], stack[0x10 // 4], stack[0x34 // 4] = item, own, total, 0x01223344
            f.call(al.PASS_CHECK, stack=stack, lr=al.PASS_SITE + 4 | 1, regs={
                UC_ARM_REG_R5: k, UC_ARM_REG_R6: 0, UC_ARM_REG_R8: 0x11, UC_ARM_REG_R11: dsp})
            sp = STACK - 4 * len(stack)
            self.assertEqual((f.u32(sp + 0x38), f._regs(UC_ARM_REG_R0)[0], f.u32(sp + 0x34)),
                             (item, want, want << 24 | 0x223344), (n, other, fits))
            self.assertEqual(f.data("FITS"), 0, "nothing waits after the item")
            self.assertEqual(asked, [item] if want and other in fits or not n or n in (1, 26, 4)
                             else [item, full], (n, other, fits))

    def test_the_wheel_back_on_a_capture_in_any_version(self):
        """The wheel back on the entry the block plays leaves it on its version (no jump from a Lite to the Full)."""
        for n, on, nothing in ((27, 516, True), (27, 383, True), (27, 380, True), (27, 768, False), (1, 383, True), (1, 380, False), (28, 383, True), (28, 768, True),
                               (26, 383, False)):
            r, asked, turns = self.pick(n, self.run_jassign, 0x28092269, on=on, model=n)
            self.assertEqual((r, not asked and not turns), (0, nothing), (n, on))

    def test_the_entry_a_block_is_on(self):
        """al_find: a Full block at a number with a Full is on its entry, whatever block type that carries."""
        f, _ = self.versions()
        items = f.folder()[0]
        for pid, n, there in ((383, 27, 1), (516, 27, 1), (380, 27, 1), (768, 27, 0), (383, 28, 1), (768, 28, 1), (380, 28, 0),
                              (383, 1, 1), (380, 1, 0), (383, 26, 0), (572, 26, 1), (383, 25, 0), (100, 1, 0), (517, 1, 0)):
            want = items + al.ISIZE * f.at[n] if there else 0
            self.assertEqual(f.call(f.sym("al_find"), pid, n), want, (pid, n))

    def test_without_module_no_number(self):
        f = self.filled(False)
        r, calls = self.run_assign(f, al.RETS[0], idx=0)
        self.assertNotIn(("adjust", CTX, BLOCK, (-2, 0, 0), 4, 0, 0), calls)
        self.assertEqual([pid_of(i) for i in f.items()], list(al.VISIBLE))

    def test_filter_on_lands_on_the_number(self):
        """With the slot filter on, the turn al_assign makes (delta number - current, accel 0) goes through the
        filter's step: the lite store's scan starts at the new value and keeps it when the number holds a capture
        the block takes (test_ir_filter's machine, the NAM_STORE_LITE variant)."""
        import test_ir_filter as tif
        for pid, kind, cls in ((380, 2, 0), (516, 2, 1), (572, 2, 2), (768, 3, 0)):
            for cur, n in ((1, 40), (100, 7), (2, 128)):
                m = tif.FullMachine(lite=True)
                m.store([])
                m.kword(n, kind, cls)
                m.kword(cur, kind, cls)
                self.assertEqual(m.step(12, 0, old=cur, new=n, delta=n - cur, pid=pid), n, (pid, cur, n))


@NEED
class TestPictures(unittest.TestCase):
    def icons(self, f, table):
        h = bytearray(5120)
        struct.pack_into("<IHH", h, 0, 0x49505848, SIDE, 1024)
        struct.pack_into("<HH", h, 12, 20, SECTORS)
        for k in range(700):
            struct.pack_into("<H", h, 144 + 2 * k, 0xFFFF)
        struct.pack_into("<H", h, 1912, 380)
        for k in range(128):
            struct.pack_into("<H", h, 1920 + 2 * k, table.get(k + 1, 0xFFFF))
        f.u.mem_write(ICONS, bytes(h))

    def setup(self, amp):
        f = Floor(amp)
        f.ready()
        f.store({3: ("lite", 0, "NAMED", "Pic Three"), 5: ("lite", 0, "NAMED", "Pic Five"),
                 8: ("pedal", 0, "NAMED", "Same"), 11: ("pedal", 0, "NAMED", "Same")})
        if amp:
            self.assertEqual(f.fill(), 1)
        self.icons(f, {3: 7, 8: 2, 11: 4})
        return f

    def by_name(self, f, name):
        f.u.mem_write(BUF, name.encode() + b"\0")
        return f.call(look()["picture_of_name"], BUF) & 0xFFFFFFFF

    def grid(self, f, item):
        f.w32(BUF, 0)
        return f.call(look()["entry_picture"], item, BUF) & 0xFFFFFFFF, f.u32(BUF)

    def at(self, p):
        return ICONS + 5120 + p * SECTORS * 512

    def test_by_number(self):
        f = self.setup(True)
        self.assertEqual(self.by_name(f, "Pic Three"), self.at(7))
        self.assertEqual(self.by_name(f, "Pic Five"), CARDS["lite"], "no picture for the number: its type's drawing")
        self.assertEqual(self.by_name(f, "Same"), self.at(2), "equal names: the first one's (a known limit)")
        p = f.folder()[0]
        self.assertEqual(self.grid(f, p), (self.at(7), SIDE))
        self.assertEqual(self.grid(f, p + al.ISIZE), (CARDS["lite"], SIDE))
        self.assertEqual(self.grid(f, p + 3 * al.ISIZE), (self.at(4), SIDE), "the grid: by the item, exact")
        self.assertEqual(self.grid(f, p + 4 * al.ISIZE), (CARDS["lite"], SIDE), "a block type: its drawing")

    def test_stock_look_without_pictures(self):
        f = self.setup(True)
        f.u.mem_write(ICONS, bytes(16))
        self.assertEqual(self.by_name(f, "Pic Three"), CARDS["lite"])
        self.assertEqual(self.grid(f, f.folder()[0]), (CARDS["lite"], SIDE))

    def test_without_module(self):
        f = self.setup(False)
        self.assertEqual(self.by_name(f, "Pic Three"), 0)
        self.assertEqual(self.grid(f, f.folder()[0]), (CARDS["lite"], SIDE), "a block type: its drawing")


VIEW, ROWS, ROW_TEXT = 0x28188EB8, 0x28189FF4, 0x28189F04        # the model list's view, its rows' widgets and texts
CTOR, FILL_ROWS, SEL = 0x280CC1BC, 0x280C9798, 0x281043E8        # the stock's view build, model rows' fill, SEL_BLOCK
LOCKS = (0x2808EE38, 0x2808EE44, 0x2808EE28, 0x2808EE50, 0x28156C78)     # the screen lock, unlock, ... (stubbed)


@NEED
class TestRows(unittest.TestCase):
    """The stock's own row painter (the view's build 0x280cc1bc, then its model rows' fill 0x280c9798) over the list,
    then Look A's row_name (the grid's and the list's names and pictures) and the preview's name site."""
    CAPS = {2: ("lite", 0, "NAMED", "FNDR BFDRI VB Clean Amp"), 4: ("lite", 1, "NAMED", "APP-SD1-Boost-III Amp"),
            6: ("pedal", 0, "NAMED", "Tube Screamer Gain Boost"), 9: ("lite", 2, "NAMED", "Same Name Capture"),
            12: ("lite", 0, "NAMED", "Same Name Capture"), 20: ("lite", 0, "NAMED", "Plexi")}

    def floor(self, amp=True, caps=None, col=2, cat=12, type_=2, top=0):
        f = Floor(amp)
        f.ready()
        f.store(self.CAPS if caps is None else caps)
        if amp:
            self.assertEqual(f.fill(), 1)
        for a in LOCKS:
            f.stubs[a] = f._zero
        f.stubs[SEL] = lambda: (f.u.mem_write(f.u.reg_read(UC_ARM_REG_R0), b"\0"), f.u.reg_write(UC_ARM_REG_R0, 0))
        f.call(CTOR, VIEW, count=20_000_000)
        self.view(f, col, cat, type_, top)
        TestPictures.icons(None, f, {2: 5, 6: 9, 9: 1, 12: 3, 20: 11})
        return f

    def view(self, f, col, cat, type_, top):
        f.u.mem_write(VIEW + 0x43, bytes([col]))
        f.u.mem_write(VIEW + 0x49, bytes([top]))
        f.u.mem_write(VIEW + 0x4F, bytes([cat, cat]))
        f.u.mem_write(VIEW + 0x51, bytes([type_, type_]))
        f.call(FILL_ROWS, VIEW, count=20_000_000)

    def rows(self, f):
        return [f.rd(ROW_TEXT + 26 * i, 26) for i in range(8)]

    def row_name(self, f, i):
        f.w32(BUF, 0xDEADBEEF)
        r = f.call(look()["row_name"], i, BUF) & 0xFFFFFFFF
        s = f.rd(r, 26).split(b"\0")[0].decode("latin-1") if r else None
        return s, f.u32(BUF), f.u32(look()["pictured"] + 4 * i)

    def at(self, p):
        return ICONS + 5120 + p * SECTORS * 512

    def test_the_stock_rows_are_whole_names(self):
        """The stock's rows end at the item's name: 16 at most, with its NUL (no stack bytes, no 'Amp' after it)."""
        rows = self.rows(self.floor())
        want = ["FNDR BFDRI VB", "APP-SD1-Boost-II", "Same Name", "Same Name", "Plexi", "Tube Screamer",
                "NAM A2 Lite", "NAM A2 Full"]
        self.assertEqual([r.split(b"\0")[0].decode() for r in rows], want)
        for r in rows:
            self.assertFalse(any(r[r.index(0):]), r)

    def test_the_stock_bug_with_a_long_name(self):
        """What a Floor showed: a name of 17 or more in an item runs into the stack (strncpy(17), no NUL) and the
        type's label: the reason the items carry 16."""
        f = self.floor()
        p = f.folder()[0]
        f.u.mem_write(p + 0xE, b"FNDR BFDRI VB Clean Amp".ljust(26, b"\0"))
        self.view(f, 2, 12, 2, 0)
        r = self.rows(f)[0]
        self.assertEqual(r[:17], b"FNDR BFDRI VB Cle")
        self.assertNotEqual(r[17], 0)
        self.assertIn(b"Amp", r[17:])

    def test_row_name_whole_names_and_pictures_by_number(self):
        f = self.floor()
        got = [self.row_name(f, i) for i in range(8)]
        names = [g[0] for g in got]
        self.assertEqual(names[:6], ["FNDR BFDRI VB Clean Amp", "APP-SD1-Boost-III Amp", "Same Name Capture",
                                     "Same Name Capture", "Plexi", "Tube Screamer Gain Boost"])
        self.assertEqual(names[6:], ["NAM A2 Lite", "NAM A2 Full"])
        self.assertEqual([g[2] for g in got[:6]], [self.at(5), CARDS["l16"], self.at(1), self.at(3), self.at(11),
                                                self.at(9)])
        self.assertEqual([g[2] for g in got[6:]], [CARDS["lite"], CARDS["full"]], "the block types: their drawings")
        self.assertNotEqual(got[2][1], got[3][1], "two captures of one name: their own hash and picture")
        for i, g in enumerate(got):
            self.assertEqual(f.u32(look()["named"] + 4 * i), g[1])

    def test_scrolled(self):
        f = self.floor(top=3)
        self.assertEqual([self.row_name(f, i)[0] for i in range(3)],
                         ["Same Name Capture", "Plexi", "Tube Screamer Gain Boost"])
        self.assertEqual(self.row_name(f, 0)[2], self.at(3))

    def test_row_name_as_before_elsewhere(self):
        """Other categories, the favourites' column, the categories' column, the 128 entry: row_name as built."""
        for col, cat, type_ in ((2, 12, 0), (2, 11, 0), (1, 12, 0), (6, 12, 2), (0, 12, 2)):
            a, b = self.floor(True, col=col, cat=cat, type_=type_), self.floor(False, col=col, cat=cat, type_=type_)
            ra, rb = self.rows(a), self.rows(b)
            if (cat, type_) != (12, 2):
                self.assertEqual(ra, rb, (col, cat, type_))
                self.assertEqual([self.row_name(a, i) for i in range(8)], [self.row_name(b, i) for i in range(8)])
            else:                                       # the rows are ours, the column is not: by the row's string
                got = [self.row_name(a, i) for i in range(2)]
                self.assertEqual([g[0] for g in got], ["FNDR BFDRI VB", "APP-SD1-Boost-II"], col)

    def test_row_that_does_not_match_its_item(self):
        """A row whose string is not the item's (the view moved under it): by the string, as before."""
        f = self.floor()
        f.u.mem_write(VIEW + 0x49, b"\x01")              # the view says one further, the rows are not refilled
        s, _, pic = self.row_name(f, 0)
        self.assertEqual(s, "FNDR BFDRI VB")
        self.assertEqual(pic, self.at(5), "picture_of_name's own way (by the 16-character name, then the number)")

    def test_preview_name(self):
        f = self.floor()
        p, n = f.folder()
        u = f.u
        name = al.veneer("al_pname")                    # Look A's entry_name counts on r1..r3 kept
        for k, want in ((0, "FNDR BFDRI VB Clean Amp"), (3, "Same Name Capture"), (n - 1, "NAM Lite 14")):
            u.reg_write(UC_ARM_REG_R4, p + al.ISIZE * k)
            for r, v in ((UC_ARM_REG_R1, 0x1111), (UC_ARM_REG_R2, 0x2222), (UC_ARM_REG_R3, 0x3333)):
                u.reg_write(r, v)
            u.reg_write(UC_ARM_REG_SP, STACK - 0x100)
            u.reg_write(UC_ARM_REG_LR, RET | 1)
            u.emu_start(name | 1, RET, count=500)
            self.assertEqual(u.reg_read(UC_ARM_REG_PC), RET)
            r0 = u.reg_read(UC_ARM_REG_R0)
            self.assertEqual(f.rd(r0, 26).split(b"\0")[0].decode(), want)
            self.assertEqual([u.reg_read(r) for r in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)],
                             [0x1111, 0x2222, 0x3333])
            self.assertEqual(u.reg_read(UC_ARM_REG_SP), STACK - 0x100)
            r0 = f.call(look()["entry_name"], p + al.ISIZE * k) & 0xFFFFFFFF
            self.assertEqual(f.rd(r0, 26).split(b"\0")[0].decode(), want)


# kinds: 1 amp, 2 amp + cab, 3 pedal, 4 other, 0 not known; >4 junk (as 0)
KIND_CAPS = {1: ("lite", 0, "NAMED", "Plexi", 1), 2: ("lite", 0, "NAMED", "Deluxe with cab", 2),
             3: ("l16", 1, "NAMED", "Klon as A2 Lite", 3), 4: ("pedal", 0, "NAMED", "TS808 pedal file", 0),
             5: ("lite", 0, "NAMED", "Leslie", 4), 6: ("lite", 0, "NAMED", "Unknown", 0), 7: ("l14", 2, "NAMED", "Junk", 9),
             8: ("pedal", 0, "NAMED", "Pedal file, amp", 1), 9: ("lite", 0, "NONAME", "", 1),
             10: ("full", 0, "NAMED", "A Full", 1), 11: ("pedal", 0, "NAMED", "Fuzz", 3)}
KIND_ORDER = [1, 8, 9, 10, 2, 3, 4, 11, 5, 6, 7]        # by group, then number
KIND_GROUP = {1: 1, 8: 1, 9: 1, 10: 1, 2: 2, 3: 3, 4: 3, 11: 3, 5: 4, 6: 4, 7: 4}


@NEED
class TestKinds(unittest.TestCase):
    """The icon store header's kind table (2176..2303, read from the card once by al_kinds): the captures by group,
    then by number, each entry's group at +0x27; no table: the Lite captures, then the Pedal ones, +0x27 0."""

    def floor(self, caps=None, **card):
        f = Floor()
        f.ready()
        caps = KIND_CAPS if caps is None else caps
        f.store({n: c[:4] for n, c in caps.items()})
        if card.get("none") is None:
            f.kinds({n: c[4] for n, c in caps.items()}, **{k: v for k, v in card.items() if k != "none"})
        return f

    def listed(self, f):
        return [(it[0x29], it[al.KIND_AT]) for it in f.getter_items() if tuple(it[0x2A:0x2C]) == al.TAG]

    def test_four_groups(self):
        f = self.floor()
        f.calls.clear()
        self.assertEqual(f.fill(), 1)
        self.assertEqual(self.listed(f), [(n, KIND_GROUP[n]) for n in KIND_ORDER])
        its = f.getter_items()
        self.assertEqual([pid_of(i) for i in its[len(KIND_ORDER):]], list(al.VISIBLE), "then the block types")
        self.assertTrue(all(i[al.KIND_AT] == 0 for i in its[len(KIND_ORDER):]))
        pid = {n: pid_of(i) for n, i in ((i[0x29], i) for i in its[:len(KIND_ORDER)])}
        self.assertEqual((pid[3], pid[4], pid[8], pid[7], pid[10]), (516, 768, 768, 572, 383), "each by its file's block")
        self.assertEqual([self.f_name(i) for i in its[:3]], ["Plexi", "Pedal file, amp", "Capture 9"])
        self.assertEqual([f.long_name(k) for k in range(3)], ["Plexi", "Pedal file, amp", "Capture 9"])
        self.assertEqual([c for c in f.calls if c[0] in ("trylock", "read", "unlock")],
                         [("trylock", CARD_MUTEX), ("read", al.KBUF, al.ICON_STORE, al.KSECS), ("unlock", CARD_MUTEX)])
        self.assertEqual((f.data("KSTATE"), f.data("KMODE")), (1, 1))
        kinds = al.kind_table(f.kinds({n: c[4] for n, c in KIND_CAPS.items()}))
        model = sorted(KIND_GROUP, key=lambda n: (al.group(kinds, n, KIND_CAPS[n][0] == "pedal"), n))
        self.assertEqual(model, KIND_ORDER, "amp_list.group: the same rule")

    @staticmethod
    def f_name(it):
        return name_of(it)

    def test_empty_groups_and_only_one(self):
        caps = {3: ("lite", 0, "NAMED", "A", 1), 9: ("lite", 0, "NAMED", "B", 4), 2: ("pedal", 0, "NAMED", "C", 0)}
        f = self.floor(caps)
        self.assertEqual(f.fill(), 1)
        self.assertEqual(self.listed(f), [(3, 1), (2, 3), (9, 4)])
        f = self.floor({5: ("pedal", 0, "NAMED", "Only a pedal", 0)})
        self.assertEqual(f.fill(), 1)
        self.assertEqual(self.listed(f), [(5, 0)], "every kind 0: no table, as before")
        self.assertEqual(f.data("KMODE"), 0)

    def test_no_table_as_before(self):
        """No store, a wrong magic, the NAM marker 0, every byte 0 or junk, a failed read: the order of before"""
        before = [1, 2, 3, 5, 6, 7, 9, 10, 4, 8, 11]                # the Full and Lite captures by number, then the Pedals
        cases = [dict(none=True), dict(magic=b"HXPC"), dict(marker=0), dict(raw=bytes(128)),
                 dict(raw=bytes([5, 9, 0xFF, 200] * 32)), dict(read_fails=True)]
        for kw in cases:
            fails = kw.pop("read_fails", False)
            f = self.floor(**kw)
            f.read_fails = fails
            self.assertEqual(f.fill(), 1, kw)
            got = [(i[0x29], i[al.KIND_AT]) for i in f.getter_items()[:len(before)]]
            self.assertEqual(got, [(n, 0) for n in before], kw)
            self.assertEqual((f.data("KSTATE"), f.data("KMODE")), (1, 0), kw)

    def test_read_once(self):
        f = self.floor()
        self.assertEqual(f.fill(), 1)
        f.calls.clear()
        f.w32(f.sym("al_data") + al.D["STATE"], 0)
        f.kinds(raw=bytes(128))                                  # (a later change: read at the next boot)
        f.w32(al.FOLDER_PTR, f.info["folder"])
        f.w32(al.FOLDER_CNT, 5)
        self.assertEqual(f.fill(), 1)
        self.assertNotIn("read", [c[0] for c in f.calls])
        self.assertEqual(self.listed(f), [(n, KIND_GROUP[n]) for n in KIND_ORDER])

    def test_busy_card_waits_then_reads(self):
        f = self.floor()
        before = f.folder()
        f.busy = 3
        for _ in range(3):
            self.assertEqual(f.fill(), 0, "the card busy: not now")
            self.assertEqual(f.folder(), before)
        self.assertNotIn("read", [c[0] for c in f.calls])
        self.assertEqual(f.fill(), 1)
        self.assertEqual(self.listed(f), [(n, KIND_GROUP[n]) for n in KIND_ORDER])

    def test_busy_card_bounded(self):
        """Busy for KBOUND tries: the list goes without the kinds (never unwritten)"""
        f = self.floor()
        f.busy = 10 ** 6
        f.w32(f.sym("al_data") + al.D["KBUSY"], al.KBOUND - 2)
        self.assertEqual(f.fill(), 0)
        self.assertEqual(f.fill(), 1)
        self.assertEqual(f.data("KMODE"), 0)
        self.assertNotIn("read", [c[0] for c in f.calls])
        self.assertEqual([i[al.KIND_AT] for i in f.getter_items()], [0] * len(f.getter_items()))

    def test_tick_writes_the_list(self):
        """Through al_tick (the UI tick), as at boot: busy once, then written"""
        f = self.floor()
        f.busy = 1
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual(f.data("STATE"), 0)
        f.call(f.sym("al_tick"), 0, 0)
        self.assertEqual(f.data("STATE"), 1)
        self.assertEqual(self.listed(f), [(n, KIND_GROUP[n]) for n in KIND_ORDER])

    def test_pick_from_each_group(self):
        """The assign of each entry sets the Model to its own number, in the new order"""
        f = self.floor()
        self.assertEqual(f.fill(), 1)
        for idx, n in enumerate(KIND_ORDER):
            r, calls = TestAssign.run_assign(None, f, al.RETS[0], idx=idx, cur=200)
            self.assertEqual(r, 0)
            self.assertEqual(calls[-1][:5], ("adjust", CTX, BLOCK, (-2, 0, 0), n - 200), (idx, n))

    def test_pictures_by_number_in_the_new_order(self):
        """A capture with no picture (0xffff) and one with: each entry's own, whatever its place"""
        f = self.floor()
        self.assertEqual(f.fill(), 1)
        TestPictures.icons(None, f, {4: 7, 2: 3})
        p = f.folder()[0]
        at = {n: k for k, n in enumerate(KIND_ORDER)}
        grid = TestPictures.grid
        self.assertEqual(grid(self, f, p + al.ISIZE * at[4]), (ICONS + 5120 + 7 * SECTORS * 512, SIDE))
        self.assertEqual(grid(self, f, p + al.ISIZE * at[2]), (ICONS + 5120 + 3 * SECTORS * 512, SIDE))
        self.assertEqual(grid(self, f, p + al.ISIZE * at[1]), (CARDS["lite"], SIDE), "no picture: its type's drawing")


class TestAssembled(unittest.TestCase):
    def test_binary(self):
        try:
            import ziglang  # noqa: F401
        except ImportError:
            self.skipTest("zig not installed")
        al.assemble(check=True)

    def test_layout(self):
        al.check_layout(*al.load())


class TestPickerReturn(unittest.TestCase):
    """D_RET4 from Browsing's module: its symbol when it has one, else the one blx r8 (r8 = the assign stub); a module
    with none or two stops the build."""
    def module(self):
        import browse
        code, syms = browse.build()
        return bytearray(code), syms, browse.BASE

    def test_found_once_in_the_prebuilt_module(self):
        code, syms, base = self.module()
        ret, how = al.picker_return_in(bytes(code), base, syms)
        self.assertEqual(ret & 1, 1)
        self.assertNotIn(ret, al.RETS)
        self.assertTrue(base <= ret < base + len(code))
        self.assertEqual(code[ret - 3 - base:ret - 1 - base], bytes.fromhex("c047"), "blx r8 right before it")

    def test_symbol_wins(self):
        code, syms, base = self.module()
        self.assertEqual(al.picker_return_in(bytes(code), base, dict(syms, br_assign_ret=base + 0x40)),
                         (base + 0x41, f"Browsing's symbol {al.PICK_RET_SYMBOL}"))

    def test_not_once_stops_the_build(self):
        code, syms, base = self.module()
        ret, _ = al.picker_return_in(bytes(code), base, syms)
        none = bytearray(code)
        none[ret - 3 - base:ret - 1 - base] = bytes.fromhex("00bf")           # the blx r8 a nop: none found
        with self.assertRaises(SystemExit):
            al.picker_return_in(bytes(none), base, syms)
        two = bytearray(code)
        two[ret - 1 - base:ret + 1 - base] = bytes.fromhex("c047")             # a second blx r8 right after: two
        with self.assertRaises(SystemExit):
            al.picker_return_in(bytes(two), base, syms)

    def test_no_browsing_no_word(self):
        self.assertEqual(al.picker_return({})[0], 0)


if __name__ == "__main__":
    unittest.main(argv=[a for a in sys.argv if a != "--without"])
