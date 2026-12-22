"""Unicorn (Cortex-M4) tests of the store title module (m4/nam_title.bin, NAM_STORE_TITLE) in the release image: from
ir_title's two sites through its caves and their exit literals (which the build points at the module) to where the
module leaves for the stock title code. The stock title builder and the stock knob draw are not run: each run stops at
the first address of stock code after the module (NAMED_JOIN, NON_IR, B_REDRAW, B_RET, ir_title's IR exits), except
that the empty-slot exit runs the stock copy of the stock empty-slot text into the title buffer (up to NON_IR). The two
calls the module makes like the stock IR branch (the context, the parameter read) are stubs that record their
arguments and give the Model value.

Checks: the Full (preset id 383) with Model 1..128 named -> the name in the title buffer at NAMED_JOIN, with r4 = r8 =
0 and sp as at the site; empty -> the stock empty-slot text (the image's own literal) at NON_IR; not read yet, present
without a name, Model 0 / 129 / huge, or the entry rewritten while it is read -> NON_IR with the buffer and r4
untouched (the model's own title); every other block exactly as ir_title sends it, without a parameter read; site B:
the Full's Model -> B_REDRAW (the title is redrawn), its other knobs and other blocks -> as before. The module never
writes outside its own stack scratch, the two frame slots the stock IR branch writes and the title buffer; never the
name cache; never runs the store's code or the card calls. The image: the module at its place, the two exit words,
the relay's form, 0x280941c0 (the trampoline form, or stock) untouched, the two calls through Thumb addresses.
Needs unicorn and the release image (test_store_emmc.segments: HX_FN_IMAGE, or HX_FLOOR_HXF to build it).
Mutation run (--mutants): each mutant of MUTANTS (m4/nam_title.s) must fail a test.
usage: python test_nam_title.py [-k name] [--mutants]   (run directly, not under pytest)"""
import os
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PC)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_store as NS  # noqa: E402
import nam_title as NT  # noqa: E402
import ir_title as IT  # noqa: E402
import ir_filter as IF  # noqa: E402
import test_store_emmc as T  # noqa: E402
from test_store_emmc import Skip  # noqa: E402

FRAME = 0x200E0000                      # the title builder's / knob draw's sp
BUF = 0x200D0000                        # the title buffer (r9)
DESC = 0x200C0000                       # the block's descriptor
SLOT = 0x5107                           # r5 at site A (what the IR branch passes to the parameter read)
CTXV = 0x2C7C0001                       # the context the context call returns
SENT4 = 0x55                            # r4 before the site
MODEL_TITLE = b"NAM A2 Full\0"          # what the title buffer holds before site A
STOPS = {"NAMED_JOIN": NT.NAMED_JOIN, "NON_IR": IT.NON_IR, "IR_NAME": IT.IR_NAME, "IR_PATH": IT.IR_PATH,
         "B_REDRAW": IT.B_REDRAW, "B_RET": IT.B_RET, "B_IR": IT.B_IR}
CARD = (0x1000504C, 0x10005194)
LOOKA_TRAMP = 0x280941C0                # #38's value-text trampoline (Look A's boot check reads its form)
TITLE_MOD = {}                          # the mutation run puts a mutant's code here: it is written at the module's place
LITE = {"on": False}                    # rig() builds the NAM_STORE_LITE image: the lite module, ir_title's caves without the Lite ids
LITE_PIDS = (383, 380, 516, 572, 768)   # the blocks the lite title serves (NT.FULL_PID, NT.LITE_PIDS)


class Rig:
    def __init__(self):
        import fn_release_image as RI
        segs = T.segments()
        try:
            arm = RI.arm()
        except RI.Missing as e:
            raise Skip(f"no release image: {e}")
        self.place = arm["place"]
        assert "title" in self.place, "the release image has no store title module (NAM_STORE_TITLE)"
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for lo, size in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
            uc.mem_map(lo, size)
        for base, d in segs:
            uc.mem_write(base, d)
        self.tva = self.place["title"]
        code = TITLE_MOD.get("code")
        syms = TITLE_MOD.get("syms")
        self.lite = LITE["on"]
        img_lite = RI.lite()                            # the release image's form: the release profile's (lite), checked
        if self.lite != img_lite and code is None:
            code, syms = NT.load(self.lite)
        if code is not None:                            # a mutant / the other form's module: its bytes at the place, the two exits at its entries
            uc.mem_write(self.tva, code)
            ca = struct.unpack("<I", bytes(uc.mem_read(IT.SITE_A + 4, 4)))[0] & ~1
            if self.lite != img_lite:                   # ir_title's caves of the form under test (lite: without the Lite's
                caves, ca2, cb2 = IT.build(ca, [] if self.lite else [380])   # id, 380 reaches the title; Full store: with it)
                assert ca2 == ca
                uc.mem_write(ca, caves)
                uc.mem_write(IT.RELAY + 4, struct.pack("<I", cb2 | 1))
            ex, en = IT.exits(ca, [] if self.lite else [380]), NT.entries(self.tva, syms)
            uc.mem_write(ex["w_non_ir"], struct.pack("<I", en["nt_title"]))
            uc.mem_write(ex["w_b_ret"], struct.pack("<I", en["nt_knob"]))
        self.tlen = len(code if code is not None else NT.load(self.lite)[0])
        uc.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC))     # the store's boot init has run (nc_init)
        self.calls, self.writes, self.pcs, self.reads = [], [], set(), 0
        self.value = 1
        self.on_name_read = None
        uc.hook_add(UC_HOOK_CODE, self._ctx, begin=IT.CTX_FN, end=IT.CTX_FN)
        uc.hook_add(UC_HOOK_CODE, self._param, begin=IT.PARAM_FN, end=IT.PARAM_FN)
        for a in STOPS.values():
            uc.hook_add(UC_HOOK_CODE, self._stop, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, self._pc, begin=0x10000000, end=0x100FFFFF)
        uc.hook_add(UC_HOOK_CODE, self._pc, begin=0x28000000, end=0x29FFFFFF)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._write, begin=0x10000000, end=0x2A000000)
        uc.hook_add(UC_HOOK_MEM_READ, self._read, begin=NS.TITLE - 0x100, end=NS.TITLE + NS.TITLE_LEN + 0xFF)

    # --- hooks
    def r(self, reg):
        return self.uc.reg_read(reg)

    def _ret(self, v):
        self.uc.reg_write(UC_ARM_REG_R0, v)
        self.uc.reg_write(UC_ARM_REG_PC, self.r(UC_ARM_REG_LR))

    def _ctx(self, uc, addr, size, _):
        self.calls.append(("ctx",))
        self._ret(CTXV)

    def _param(self, uc, addr, size, _):
        r0, r1, r2, r3, sp = (self.r(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                                    UC_ARM_REG_SP))
        q = struct.unpack("<ii", bytes(uc.mem_read(r2, 8))) + (uc.mem_read(r2 + 8, 1)[0],)
        self.calls.append(("param", r0, r1, r2 - sp, r3 - sp, q))
        uc.mem_write(r3, bytes([2]) + struct.pack("<I", self.value & 0xFFFFFFFF))
        self._ret(0)

    def _stop(self, uc, addr, size, _):
        self.stop = addr
        uc.emu_stop()

    def _pc(self, uc, addr, size, _):
        self.pcs.add(addr)

    def _write(self, uc, access, addr, size, value, _):
        self.writes.append((addr, size))

    def _read(self, uc, access, addr, size, value, _):
        self.reads += 1
        if self.on_name_read and (addr - NS.TITLE) % NS.TITLE_ENTRY == 4:
            f, self.on_name_read = self.on_name_read, None
            f()

    # --- the cache
    def entry(self, n, word, name=b"", mask=0):
        """Number n's entry: the word, the name NUL-padded, and the places mask in the entry's last byte."""
        e = NS.TITLE + NS.TITLE_ENTRY * (n - 1)
        self.uc.mem_write(e, struct.pack("<I", word) + name.ljust(NS.TITLE_NAME - 1, b"\0")[:NS.TITLE_NAME - 1]
                          + bytes([mask]))

    # --- a run from a site
    def run(self, site, pid, cat=12, sub=0, knob=0):
        uc = self.uc
        uc.mem_write(DESC, bytes(16))
        uc.mem_write(DESC + 1, struct.pack("<I", pid))
        uc.mem_write(DESC + 12, bytes([cat, sub]))
        uc.mem_write(BUF, MODEL_TITLE.ljust(0x40, b"\xEE"))
        uc.mem_write(FRAME - 0x200, bytes([0xCC]) * 0x400)
        uc.mem_write(FRAME + 0xA4, struct.pack("<I", knob))
        for reg, v in ((UC_ARM_REG_R4, SENT4), (UC_ARM_REG_R5, DESC if site == "B" else SLOT),
                       (UC_ARM_REG_R6, DESC), (UC_ARM_REG_R8, 0x88888888), (UC_ARM_REG_R9, BUF),
                       (UC_ARM_REG_SP, FRAME), (UC_ARM_REG_LR, 0xFFFFFFFF)):
            uc.reg_write(reg, v)
        self.calls, self.writes, self.pcs, self.stop, self.reads = [], [], set(), None, 0
        start = IT.SITE_A if site == "A" else IT.SITE_B
        uc.emu_start(start | 1, 0xFFFFFFFE, count=200_000)
        assert self.stop is not None, f"no stop address reached: pc {self.r(UC_ARM_REG_PC):#x}"
        name = {v: k for k, v in STOPS.items()}[self.stop]
        return name

    def buf(self):
        return bytes(self.uc.mem_read(BUF, 0x40)).split(b"\0")[0]

    def check_bounds(self):
        """No write outside the module's stack scratch, the IR branch's two frame slots and the title buffer, none to the
        name cache; no store code, no card call."""
        sp = FRAME
        ok = [(sp - NS.TITLE_NAME - 0x40, sp), (sp + 0x18, sp + 0x1D), (sp + 0x38, sp + 0x41), (BUF, BUF + 0x40)]
        bad = [(hex(a), n) for a, n in self.writes if not any(lo <= a and a + n <= hi for lo, hi in ok)]
        assert not bad, f"writes outside the allowed places: {bad[:6]}"
        assert not [a for a, n in self.writes if NS.TITLE <= a < NS.TITLE + NS.TITLE_LEN], "a write to the name cache"
        tail = (self.place["cmd"], self.place["table"])
        assert not [a for a in self.pcs if tail[0] <= a < tail[1]], "the store's code ran on the draw path"
        assert not [a for a in self.pcs if any(c <= a < c + 0x100 for c in CARD)], "a card call on the draw path"


def word(state, gen=1):
    return NS.TITLE_TAG << 24 | gen << 8 | state


NAMED, EMPTY, NONAME = (NS.TITLE_STATE[k] for k in ("NAMED", "EMPTY", "NONAME"))


def rig():
    return Rig()


def test_named_slot_shows_its_name():
    g = rig()
    for n, name in ((1, b"Plexi 59"), (77, b"x"), (128, b"A" * (NS.TITLE_NAME - 1))):
        g.entry(n, word(NAMED, 5), name)
        g.value = n
        assert g.run("A", 383) == "NAMED_JOIN"
        assert g.buf() == name, (n, g.buf())
        assert (g.r(UC_ARM_REG_R4), g.r(UC_ARM_REG_R8), g.r(UC_ARM_REG_SP)) == (0, 0, FRAME)
        assert g.r(UC_ARM_REG_R9) == BUF
        assert g.calls == [("ctx",), ("param", CTXV, SLOT, 0x38, 0x18, (-2, 0, 0))], g.calls
        g.check_bounds()
    g.entry(60, word(NAMED, 2), b"B" * (NS.TITLE_NAME - 1), mask=0x42)  # (never written so: no NUL in the field)
    g.value = 60
    assert g.run("A", 383) == "NAMED_JOIN" and g.buf() == b"B" * (NS.TITLE_NAME - 1)
    g.check_bounds()


def test_empty_slot_shows_the_stock_empty_text():
    g = rig()
    lit = struct.unpack("<I", bytes(g.uc.mem_read(0x280ACB2C, 4)))[0]       # the stock empty branch's literal
    want = bytes(g.uc.mem_read(lit, 0x11)).split(b"\0")[0]
    assert want and want != MODEL_TITLE[:-1]
    g.entry(9, word(EMPTY, 3))
    g.value = 9
    assert g.run("A", 383) == "NON_IR"
    assert g.buf() == want and g.r(UC_ARM_REG_R4) == 0 and g.r(UC_ARM_REG_SP) == FRAME
    assert len(g.calls) == 2
    g.writes = [w for w in g.writes if not BUF <= w[0] < BUF + 0x40]
    g.check_bounds()


def test_stock_title_otherwise():
    """Not read yet (0, a word without the tag, gen only), present without a name, any other state, Model 0 / 129 /
    huge: the model's own title, the buffer and r4 untouched."""
    g = rig()
    cases = [(5, 0), (5, 0x00000100), (5, 0x4D000101), (5, word(NONAME)), (5, word(4 if LITE["on"] else 7)), (5, word(0))]   # (lite: 7 is NONAME of kind 2: the empty text for the Full)
    for n, w in cases:
        g.entry(n, w, b"never")
        g.value = n
        assert g.run("A", 383) == "NON_IR", (n, hex(w))
        assert g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4 and g.r(UC_ARM_REG_SP) == FRAME, hex(w)
        g.check_bounds()
    for n in range(0, NS.NCAP + 2):                                  # (and the words just outside the cache)
        g.entry(n, word(NAMED), b"slot")
    for v in (0, 129, 130, 0x100, 0xFFFFFFFF, 0x80000001):
        g.value = v
        assert g.run("A", 383) == "NON_IR", v
        assert g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4 and g.reads == 0, v
        g.check_bounds()


def test_full_in_another_category():
    """The Full's id in a block that is not an Amp block (category 12, as ir_title takes the Lite): the model's own
    title, no parameter read, nothing written, no cache read."""
    g = rig()
    g.entry(4, word(NAMED), b"slot")
    g.value = 4
    for cat, sub in ((11, 0), (13, 1), (0, 0), (0x8C, 0)):           # (15: the stock IR path, before caveA)
        assert g.run("A", 383, cat, sub) == "NON_IR", cat
        assert g.calls == [] and g.writes == [] and g.reads == 0 and g.buf() == MODEL_TITLE[:-1], cat
        assert g.r(UC_ARM_REG_R4) == SENT4 and g.r(UC_ARM_REG_SP) == FRAME
    assert g.run("A", 383, 12, 0) == "NAMED_JOIN" and g.buf() == b"slot"


def test_no_state_block():
    """The store's boot init never ran (the state block's MAGIC is not FN6C_MAGIC: zeros, a stale word): the model's
    own title, no parameter read, no cache read, whatever the cache holds."""
    g = rig()
    for n in range(1, NS.NCAP + 1):
        g.entry(n, word(NAMED), b"stale")
    g.value = 4
    for m in (0, NS.FN6C_MAGIC ^ 1, NS.FN6C_MAGIC >> 8, 0xFFFFFFFF):
        g.uc.mem_write(NS.SB, struct.pack("<I", m))
        assert g.run("A", 383) == "NON_IR", hex(m)
        assert g.calls == [] and g.writes == [] and g.reads == 0 and g.buf() == MODEL_TITLE[:-1], hex(m)
        assert g.r(UC_ARM_REG_R4) == SENT4 and g.r(UC_ARM_REG_SP) == FRAME
    g.uc.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC))
    assert g.run("A", 383) == "NAMED_JOIN" and g.buf() == b"stale"


def test_rewritten_while_read():
    """The store rewrites the entry between the module's two reads of its word: the model's own title, never a mix."""
    g = rig()
    g.entry(3, word(NAMED, 7), b"old name")
    g.value = 3

    def rewrite():
        g.uc.mem_write(NS.TITLE + 2 * NS.TITLE_ENTRY, struct.pack("<I", word(NAMED, 8)) + b"new")
    g.on_name_read = rewrite
    assert g.run("A", 383) == "NON_IR"
    assert g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4 and g.r(UC_ARM_REG_SP) == FRAME
    g.check_bounds()
    g.on_name_read = lambda: g.uc.mem_write(NS.TITLE + 2 * NS.TITLE_ENTRY, struct.pack("<I", 0))
    g.entry(3, word(NAMED, 7), b"old name")
    assert g.run("A", 383) == "NON_IR" and g.buf() == MODEL_TITLE[:-1]


def test_other_blocks_as_before():
    """Every block but the Full goes where ir_title sends it, with no parameter read and nothing written."""
    g = rig()
    for n in range(1, NS.NCAP + 1):
        g.entry(n, word(NAMED), b"slot")
    for site, pid, cat, sub, knob, want in (
            ("A", 380, 12, 0, 0, "IR_NAME"), ("A", 77, 12, 0, 0, "NON_IR"), ("A", 5, 15, 0, 0, "IR_PATH"),
            ("A", 380, 11, 0, 0, "NON_IR"), ("A", 384, 12, 0, 0, "NON_IR"), ("A", 382, 12, 0, 0, "NON_IR"),
            ("A", 383 + (1 << 16), 12, 0, 0, "NON_IR"),
            ("B", 5, 15, 0, 0, "B_IR"), ("B", 380, 12, 0, 0, "B_IR"), ("B", 77, 12, 0, 0, "B_RET"),
            ("B", 380, 11, 0, 0, "B_RET"), ("B", 384, 12, 0, 0, "B_RET")):
        got = g.run(site, pid, cat, sub, knob)
        assert got == want, (site, pid, cat, got)
        assert g.calls == [] and g.buf() == MODEL_TITLE[:-1], (site, pid)
        if want in ("NON_IR", "B_RET"):
            assert g.writes == [] and g.reads == 0, (site, pid, g.writes[:4])


def test_full_model_redraws_the_title():
    """Site B for the Full: its Model (index 0) -> B_REDRAW (as the IR block's knob 0); its other knobs -> B_RET. The
    id decides, whatever the category and subcategory ir_title's caveB hands on (nt_knob has no category guard: a
    redraw of a title that nt_title then leaves as the model's own changes nothing)."""
    g = rig()
    for knob, want in ((0, "B_REDRAW"), (1, "B_RET"), (6, "B_RET"), (0x100, "B_RET")):
        for cat, sub in ((12, 0), (12, 1), (11, 0), (4, 1)):
            assert g.run("B", 383, cat, sub, knob) == want, (knob, cat, sub)
            assert g.calls == [] and g.writes == [] and g.r(UC_ARM_REG_SP) == FRAME


def test_image_words():
    """In the image: the module at its place (nam_title's bytes), caveA's NON_IR exit -> nt_title, caveB's B_RET exit
    -> nt_knob (ir_title.exits on the caves the two sites name), nothing else of the caves changed; the joins stock. The
    image's own form (the lite release: nam_title_lite, the caves without the Lite's id 380)."""
    import fn_release_image as RI
    import stage_main as sm
    g = rig()
    im = sm.Image(RI.entry0())
    lite = RI.lite()                            # (the release profile's form, checked: fn_release_image.lite)
    ids = [] if lite else [380]
    code, syms = NT.load(lite)
    assert im.rd(g.tva, len(code)) == code
    ca, cb = im.u32(IT.SITE_A + 4) & ~1, im.u32(IT.RELAY + 4) & ~1
    ex = IT.exits(ca, ids)
    tcode = IT.build(ca, ids)[0]
    assert cb == IT.build(ca, ids)[2]
    have = bytearray(im.rd(ca, len(tcode)))
    want = NT.entries(g.tva, syms)
    assert struct.unpack_from("<I", have, ex["w_non_ir"] - ca)[0] == want["nt_title"]
    assert struct.unpack_from("<I", have, ex["w_b_ret"] - ca)[0] == want["nt_knob"]
    for k in ("w_non_ir", "w_b_ret"):
        o = ex[k] - ca
        have[o:o + 4] = tcode[o:o + 4]
    assert bytes(have) == tcode, "ir_title's caves differ beyond the two exit words"
    assert im.rd(IT.RELAY, 4) == bytes.fromhex("dff800f0"), "the relay's form"
    NT.check_stock(im)
    # Look A's boot check reads the form of the trampoline at LOOKA_TRAMP (the settings module's, 5ff800f0) or, without
    # the settings module, the stock bytes there: the title writes neither near it
    for va in list(ex.values()) + [g.tva]:
        assert not LOOKA_TRAMP - 4 < va < LOOKA_TRAMP + 8
    have = im.rd(LOOKA_TRAMP, 8)
    stock = os.environ.get("HX_FLOOR_HXF")
    if have[:4] != bytes.fromhex("5ff800f0"):
        assert stock, "0x280941c0 is not the trampoline form and there is no stock image to compare (HX_FLOOR_HXF)"
        from upstream import TOOLS
        sys.path.insert(0, TOOLS)
        import patch_amp as pa
        assert have == sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(stock)[0], 0)).rd(LOOKA_TRAMP, 8)
    # the two calls the module makes go through Thumb addresses (blx with bit 0 clear would switch to ARM state)
    words = struct.unpack("<%dI" % (len(code) // 4), code[:len(code) // 4 * 4])
    assert IT.CTX_FN | 1 in words and IT.PARAM_FN | 1 in words and IT.CTX_FN not in words and IT.PARAM_FN not in words


def lite_state(kind, cls=0, state=NAMED):
    """A state byte as the lite store writes it: state | (kind - 1) << 2 | class << 4."""
    return state | (kind - 1) << NS.TITLE_KIND_SHIFT | cls << NS.TITLE_CLASS_SHIFT


def plays(pid, kind, cls):
    """Does the block of preset id pid play a capture of this kind and class (ir_filter.KTAB's table: the knob steps onto
    exactly these)? Class 3 is never in a mask."""
    k, mask = IF.KTAB[pid]
    return kind == k and cls < 3 and bool(mask >> cls & 1)


KC = tuple((kind, cls) for kind, cls in ((1, 0), (2, 0), (2, 1), (2, 2), (3, 0), (1, 1), (3, 2), (2, 3)))   # (kind, class), incl. odd ones


def test_lite_pids_show_the_store_name():
    """NAM_STORE_LITE: every block the store serves (the Full, A2 Lite 380, Lite 16 516, Lite 14 572, Pedal 768) shows
    the name of its Model's number when the capture there is of its kind and class (what its knob steps onto); a
    capture of another kind or class (a wrong-kind number) shows the stock empty-slot text, as an empty
    number does, and the block's own title never."""
    LITE["on"] = True
    try:
        g = rig()
        assert g.lite
        lit = struct.unpack("<I", bytes(g.uc.mem_read(0x280ACB2C, 4)))[0]
        empty = bytes(g.uc.mem_read(lit, 0x11)).split(b"\0")[0]
        n, named, shown_empty = 0, 0, 0
        for pid in LITE_PIDS:
            for kind, cls in KC:
                for st in (NAMED, NONAME):
                    n += 1
                    nm = b"cap %d k%d c%d" % (pid, kind, cls)
                    g.entry(1 + n % NS.NCAP, word(lite_state(kind, cls, st), 5), nm)
                    g.value = 1 + n % NS.NCAP
                    got = g.run("A", pid)
                    if not plays(pid, kind, cls):
                        assert got == "NON_IR" and g.buf() == empty and g.r(UC_ARM_REG_R4) == 0, (pid, kind, cls, st, got, g.buf())
                        shown_empty += 1
                    elif st == NAMED:
                        assert got == "NAMED_JOIN" and g.buf() == nm, (pid, kind, cls, g.buf())
                        assert (g.r(UC_ARM_REG_R4), g.r(UC_ARM_REG_R8), g.r(UC_ARM_REG_SP)) == (0, 0, FRAME)
                        assert g.calls == [("ctx",), ("param", CTXV, SLOT, 0x38, 0x18, (-2, 0, 0))], g.calls
                        named += 1
                    else:                                     # without a name (a right-kind capture): the model's own title
                        assert got == "NON_IR" and g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4, (pid, kind, cls, got)
                    assert g.r(UC_ARM_REG_SP) == FRAME
                    g.writes = [w for w in g.writes if not BUF <= w[0] < BUF + 0x40]
                    g.check_bounds()
        want = sum(plays(p, k, c) for p in LITE_PIDS for k, c in KC)
        assert named == want and 0 < want < len(LITE_PIDS) * len(KC) and shown_empty == 2 * (len(LITE_PIDS) * len(KC) - want), (named, shown_empty, want)
    finally:
        LITE["on"] = False


def test_lite_version_places_show_the_name():
    """On the entries the store writes (test_cache_cases): a Lite or Pedal block shows the number's name exactly when the
    number holds its own class, at file n or as a version (what its knob stops on); the Full only a Full at file n. Every
    other number shows the empty-slot text; one not read yet the block's own title, whatever mask is left in its entry."""
    import test_cache_cases as NC
    LITE["on"] = True
    place = {380: 1, 516: 2, 572: 3, 768: 4}
    try:
        g = rig()
        lit = struct.unpack("<I", bytes(g.uc.mem_read(0x280ACB2C, 4)))[0]
        empty = bytes(g.uc.mem_read(lit, 0x11)).split(b"\0")[0]
        named = 0

        def put(n, e):
            g.uc.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), e)
        for n, e in NC.entries().items():
            put(n, e)
        for pid in LITE_PIDS:
            for n in (*NC.CASES, 10):
                g.value = n
                got = g.run("A", pid)
                has = NC.CASES.get(n, (None,))[0] == (1, 0) if pid == 383 else place[pid] in NC.holds(n)
                if has:
                    assert got == "NAMED_JOIN" and g.buf() == NC.name(n), (pid, n, got, g.buf())
                    named += 1
                else:
                    assert got == "NON_IR" and g.buf() == empty and g.r(UC_ARM_REG_R4) == 0, (pid, n, got, g.buf())
                assert g.r(UC_ARM_REG_SP) == FRAME
                g.writes = [w for w in g.writes if not BUF <= w[0] < BUF + 0x40]
                g.check_bounds()
            put(26, NC.unread(NC.entry(26)))
            g.value = 26
            assert g.run("A", pid) == "NON_IR" and g.buf() == MODEL_TITLE[:-1], pid
            put(26, NC.entry(26))
        assert named == 4 + 5 + 5 + 5 + 6, named
    finally:
        LITE["on"] = False


def test_lite_mask_of_a_rewritten_entry():
    """The entry rewritten between its word and its mask: the mask is not that word's, so neither the name nor the empty
    text is shown but the block's own title (the next draw reads it whole)."""
    import test_cache_cases as NC
    LITE["on"] = True
    try:
        g = rig()
        a = NS.TITLE + NS.TITLE_ENTRY * 26
        g.uc.mem_write(a, NC.entry(27))                       # a Full with a Lite 16 and a Pedal version
        g.value = 27
        done = []

        def swap(uc, access, addr, size, value, _):
            if not done:
                done.append(addr)
                uc.mem_write(a, NC.entry(22, gen=2))
        h = g.uc.hook_add(UC_HOOK_MEM_READ, swap, begin=a + NS.TITLE_MASK, end=a + NS.TITLE_MASK)
        try:
            assert g.run("A", 516) == "NON_IR" and g.buf() == MODEL_TITLE[:-1], g.buf()
        finally:
            g.uc.hook_del(h)
        assert done and g.run("A", 516) == "NAMED_JOIN" and g.buf() == NC.name(22)
    finally:
        LITE["on"] = False


def test_lite_block_on_a_full_number_in_an_all_full_store():
    """A Lite or Pedal block added to a store that holds only Fulls settles on a Full number (the filter finds none of its
    kind and stays): the title is the stock empty-slot text for the 380 / 516 / 572 / 768 blocks, the Full's name for the
    Full."""
    LITE["on"] = True
    try:
        g = rig()
        lit = struct.unpack("<I", bytes(g.uc.mem_read(0x280ACB2C, 4)))[0]
        empty = bytes(g.uc.mem_read(lit, 0x11)).split(b"\0")[0]
        for n in range(1, 9):
            g.entry(n, word(lite_state(1, 0), 4), b"Full %d" % n)
        for pid in LITE_PIDS:
            g.value = 3
            got = g.run("A", pid)
            if pid == 383:
                assert got == "NAMED_JOIN" and g.buf() == b"Full 3", (got, g.buf())
            else:
                assert got == "NON_IR" and g.buf() == empty and g.r(UC_ARM_REG_R4) == 0, (pid, got, g.buf())
    finally:
        LITE["on"] = False


def test_lite_empty_and_unnamed_and_unread():
    """With kind / class bits in the state byte: EMPTY shows the stock empty-slot text (of any kind and class), NONAME (of
    the block's kind) / state 0 / another state / another tag / a rewrite while read the model's own title (as for the
    Full)."""
    LITE["on"] = True
    try:
        g = rig()
        lit = struct.unpack("<I", bytes(g.uc.mem_read(0x280ACB2C, 4)))[0]
        want = bytes(g.uc.mem_read(lit, 0x11)).split(b"\0")[0]
        for pid in LITE_PIDS:
            for kind, cls in ((1, 0), (2, 1), (3, 0)):
                g.entry(9, word(lite_state(kind, cls, EMPTY), 3))
                g.value = 9
                assert g.run("A", pid) == "NON_IR", (pid, kind, cls)
                assert g.buf() == want and g.r(UC_ARM_REG_R4) == 0 and g.r(UC_ARM_REG_SP) == FRAME
                g.writes = [w for w in g.writes if not BUF <= w[0] < BUF + 0x40]
                g.check_bounds()
                g.entry(5, word(lite_state(kind, cls, NONAME)), b"never")                 # without a name: of the block's kind, its
                g.value = 5                                                                # own title; of another kind, the empty text
                if plays(pid, kind, cls):
                    assert g.run("A", pid) == "NON_IR" and g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4, (pid, kind, cls)
                else:
                    assert g.run("A", pid) == "NON_IR" and g.buf() == want and g.r(UC_ARM_REG_R4) == 0, (pid, kind, cls)
                g.check_bounds()
                for w in (word(lite_state(kind, cls, 0)), word(lite_state(kind, cls, 0) | 4 << 4),
                          0x4D000000 | lite_state(kind, cls), 0x00000100 | lite_state(kind, cls), 0):
                    g.entry(5, w, b"never")
                    g.value = 5
                    assert g.run("A", pid) == "NON_IR", (pid, hex(w))
                    assert g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4 and g.r(UC_ARM_REG_SP) == FRAME, hex(w)
                    g.check_bounds()
        g.entry(3, word(lite_state(2, 1), 7), b"old name")                       # rewritten while read
        g.value = 3

        def rewrite():
            g.uc.mem_write(NS.TITLE + 2 * NS.TITLE_ENTRY, struct.pack("<I", word(lite_state(2, 1), 8)) + b"new")
        g.on_name_read = rewrite
        assert g.run("A", 516) == "NON_IR"
        assert g.buf() == MODEL_TITLE[:-1] and g.r(UC_ARM_REG_R4) == SENT4
    finally:
        LITE["on"] = False


def test_lite_other_blocks_as_before_and_the_ids_leave_ir_title():
    """The lite image: ids not served and categories but Amp as before; 380 no longer takes ir_title's IR-name path (site
    A -> the store's name, site B -> a redraw of the Model knob only), IR blocks still do."""
    LITE["on"] = True
    try:
        g = rig()
        for n in range(1, NS.NCAP + 1):
            g.entry(n, word(lite_state(2, 0)), b"slot")
        for site, pid, cat, sub, knob, want in (
                ("A", 380, 12, 0, 0, "NAMED_JOIN"), ("A", 517, 12, 0, 0, "NON_IR"), ("A", 77, 12, 0, 0, "NON_IR"),
                ("A", 5, 15, 0, 0, "IR_PATH"), ("A", 380, 11, 0, 0, "NON_IR"), ("A", 516, 11, 0, 0, "NON_IR"),
                ("A", 384, 12, 0, 0, "NON_IR"), ("A", 381, 12, 0, 0, "NON_IR"), ("A", 573, 12, 0, 0, "NON_IR"),
                ("A", 768 + (1 << 16), 12, 0, 0, "NON_IR"), ("A", 380 + (1 << 8), 12, 0, 0, "NON_IR"),
                ("B", 5, 15, 0, 0, "B_IR"), ("B", 380, 12, 0, 0, "B_REDRAW"), ("B", 380, 12, 0, 1, "B_RET"), ("B", 380, 11, 0, 0, "B_REDRAW"),
                ("B", 768, 12, 0, 0, "B_REDRAW"), ("B", 572, 11, 0, 6, "B_RET"), ("B", 77, 12, 0, 0, "B_RET"),
                ("B", 517, 12, 0, 0, "B_RET"), ("B", 515, 12, 0, 0, "B_RET")):
            got = g.run(site, pid, cat, sub, knob)
            assert got == want, (site, pid, cat, got)
            if want in ("NON_IR", "B_RET"):
                assert g.calls == [] and g.writes == [] and g.reads == 0 and g.buf() == MODEL_TITLE[:-1], (site, pid)
    finally:
        LITE["on"] = False


def test_lite_image_words():
    """In the lite image the module's bytes are nam_title_lite's, the caves ir_title.build(.., []) with the two exit words
    pointing at it, the relay at the new caveB."""
    LITE["on"] = True
    try:
        g = rig()
        uc = g.uc
        code, syms = NT.load(True)
        assert bytes(uc.mem_read(g.tva, len(code))) == code
        ca = struct.unpack("<I", bytes(uc.mem_read(IT.SITE_A + 4, 4)))[0] & ~1
        tcode, ca2, cb2 = IT.build(ca, [])
        assert ca2 == ca and struct.unpack("<I", bytes(uc.mem_read(IT.RELAY + 4, 4)))[0] == cb2 | 1
        have = bytearray(uc.mem_read(ca, len(tcode)))
        ex, en = IT.exits(ca, []), NT.entries(g.tva, syms)
        for k, v in (("w_non_ir", en["nt_title"]), ("w_b_ret", en["nt_knob"])):
            assert struct.unpack_from("<I", have, ex[k] - ca)[0] == v
            have[ex[k] - ca:ex[k] - ca + 4] = tcode[ex[k] - ca:ex[k] - ca + 4]
        assert bytes(have) == tcode
        words = struct.unpack("<%dI" % (len(code) // 4), code[:len(code) // 4 * 4])
        assert IT.CTX_FN | 1 in words and IT.PARAM_FN | 1 in words and IT.CTX_FN not in words and IT.PARAM_FN not in words
        pids = struct.unpack_from("<6I", code, syms.get("nt_pids", 0)) if "nt_pids" in syms else None
        assert pids is None or pids == LITE_PIDS + (0,)
        # the lite module is the Full store module plus the id table: the Full store module's tests all hold on it (below)
        assert len(code) % 4 == 0
    finally:
        LITE["on"] = False


def _on_lite(test):
    """The Full store module's own test run again on the lite image (the Full's behaviour is unchanged by the switch)."""
    def run():
        LITE["on"] = True
        try:
            test()
        finally:
            LITE["on"] = False
    run.__name__ = test.__name__ + "_on_lite"
    return run


MUTANTS = [  # (old, new, what) in m4/nam_title.s
    ("    movw r2, #FULL_PID\n    cmp r3, r2\n    bne nt_stock", "    movw r2, #(FULL_PID - 3)\n    cmp r3, r2\n    bne nt_stock",
     "another id taken for the Full"),
    ("    cmp r0, #(NCAP - 1)\n    bhi nt_stock", "    cmp r0, #NCAP\n    bhi nt_stock", "Model 129 read"),
    ("    cmp r3, #T_TAG\n    bne nt_stock", "    cmp r3, #T_TAG\n    nop", "a word without the tag read"),
    ("    cmp r3, #T_EMPTY\n    beq nt_empty", "    cmp r3, #T_EMPTY\n    nop", "empty shown as the model"),
    ("    cmp r3, #T_NAMED\n    bne nt_stock", "    cmp r3, #T_NAMED\n    nop", "another state shown as a name"),
    ("    cmp r3, r2\n    bne 3f", "    cmp r3, r2\n    nop", "the second read not compared"),
    ("    cmp r1, #(T_NAME - 1)\n    blo 1b", "    cmp r1, #T_NAME\n    blo 1b", "the copy one byte longer"),
    ("    movs r4, #0\n    mov.w r8, #0", "    nop\n    mov.w r8, #0", "r4 not the subcategory at the name join"),
    ("    mov.w r8, #0\n", "    nop.w\n", "r8 not the lookup's result at the name join"),
    ("nt_empty:\n    movs r4, #0", "nt_empty:\n    nop", "r4 not the subcategory at the empty join"),
    ("    strb.w r3, [sp, #0x40]", "    nop.w", "the parameter read's subcategory byte not written"),
    ("    cmp r3, #CAT_AMP\n    bne nt_stock", "    cmp r3, #CAT_AMP\n    nop", "the Full shown in another category named"),
    ("    cmp r2, r3\n    bne nt_stock                    @ the store's init never ran: the cache is not this boot's", "    cmp r2, r3\n    nop",
     "the cache read before the store's init"),
    ("    sub.w r1, r1, #T_OFF", "    sub.w r1, r1, #(T_OFF + 0x1000)", "the MAGIC read at the wrong word"),
    ("    ldr r3, [sp, #0xa4]\n    cbnz r3, 1f", "    ldr r3, [sp, #0xa4]\n    nop", "every Full knob redraws the title"),
    ("    movw r2, #FULL_PID\n    cmp r3, r2\n    bne 1f", "    movw r2, #FULL_PID\n    cmp r3, r2\n    nop",
     "site B: every block's knob 0 redraws the title"),
]


LITE_MUTANTS = [  # (old, new, what) in m4/nam_title.s's LITE blocks (assembled with LITE 1, the lite tests)
    ("    beq nt_stock\n    cmp r3, r12\n    bne nt_pl", "    nop\n    cmp r3, r12\n    bne nt_pl", "the id list not ended"),
    ("    cmp r3, r12\n    bne nt_pl", "    cmp r3, r12\n    nop", "every id taken at site A"),
    ("    adr r2, nt_pids                 @ NAM_STORE_LITE", "    adr r2, (nt_pids + 4)           @ NAM_STORE_LITE", "the Full not in the list at site A"),
    ("    adr r2, nt_pids\nnt_kl:", "    adr r2, (nt_pids + 4)\nnt_kl:", "the Full not in the list at site B"),
    ("    beq 1f\n    cmp r3, r12\n    bne nt_kl", "    nop\n    cmp r3, r12\n    bne nt_kl", "site B: the list not ended"),
    ("    cmp r3, r12\n    bne nt_kl", "    cmp r3, r12\n    nop", "site B: every block's knob 0 redraws the title"),
    ("    and r3, r2, #3                  @ the state byte", "    uxtb r3, r2                     @ the state byte", "the whole state byte compared"),
    ("    and r3, r2, #3                  @ the state byte", "    and r3, r2, #7                  @ the state byte", "the kind's low bit compared"),
    ("    and r3, r2, #3                  @ the state byte", "    and r3, r2, #1                  @ the state byte", "one state bit compared"),
    ("    and r3, r2, #3                  @ NAMED / NONAME again", "    uxtb r3, r2                     @ NAMED / NONAME again", "the whole state byte compared after the kind check"),
    ("    bne nt_ver                      @ another kind", "    nop                             @", "the kind not compared"),
    ("    bmi nt_kok\n", "    b nt_kok\n", "the class not compared"),
    ("    ldrb r3, [r0, #T_MASK]", "    movs r3, #0", "the places mask not read"),
    ("    ldrb r3, [r0, #T_MASK]", "    ldrb r3, [r0, #(T_MASK - 1)]", "the places mask misplaced"),
    ("    cmp lr, r2\n    bne nt_stock", "    cmp lr, r2\n    nop", "the word not read again after the mask"),
    ("1:  tst r3, #(1 << 4)", "1:  tst r3, #(1 << 5)", "a Pedal takes the Full's place"),
    ("    lsrs r3, r3, #1\n    and.w", "    nop\n    and.w", "a Lite block's places off by one"),
    ("    and.w r3, r3, r1, lsr #2", "    and r3, r3, #7", "a Lite block takes every Lite place"),
    ("    cmp r12, #1\n    bne nt_empty", "    cmp r12, #1\n    nop", "a Full takes a Lite place"),
    ("    cmp r3, #0\n    beq nt_empty\n    b nt_kok", "    cmp r3, #0\n    nop\n    b nt_kok", "no version: named anyway"),
    ("    ubfx r3, r2, #T_KSHIFT, #2", "    ubfx r3, r2, #T_CSHIFT, #2", "the kind read from the class bits"),
    ("    ubfx r3, r2, #T_CSHIFT, #2", "    ubfx r3, r2, #T_KSHIFT, #2", "the class read from the kind bits"),
    ("    ldr r1, [r12, #KM_OFF]", "    ldr r1, [r12, #(KM_OFF + 4)]", "the next id's kind word"),
    ("    adds r3, #2\n", "    nop\n", "the class mask not shifted out of the kind word"),
    ("    tst r3, #1\n    beq nt_stock", "    tst r3, #1\n    nop", "state 0 taken as a capture"),
    ("    cmp r3, #(T_EMPTY)\n    beq nt_empty\n    tst r3, #1\n    beq nt_stock", "    tst r3, #1\n    beq nt_stock", "an empty number taken for another state"),
    ("nt_km:        .word KM_FULL, KM_A2,", "nt_km:        .word KM_A2, KM_A2,", "the Full's kind word is the A2 Lite's"),
    ("nt_km:        .word KM_FULL, KM_A2, KM_L16, KM_L14, KM_PEDAL", "nt_km:        .word KM_FULL, KM_A2, KM_L14, KM_L16, KM_PEDAL", "the Lite 16 and 14 kind words swapped"),
    ("nt_km:        .word KM_FULL, KM_A2, KM_L16, KM_L14, KM_PEDAL", "nt_km:        .word KM_FULL, KM_A2, KM_L16, KM_L14, KM_A2", "the Pedal's kind word is the A2 Lite's"),
    ("nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, PID_PEDAL, 0", "nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, 0, PID_PEDAL",
     "the Pedal behind the list's end"),
    ("nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, PID_PEDAL, 0", "nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14 + 1, PID_PEDAL, 0",
     "another id for the Lite 14"),
    ("nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, PID_PEDAL, 0", "nt_pids:      .word FULL_PID, PID_L16, PID_L16, PID_L14, PID_PEDAL, 0",
     "the A2 Lite not in the list"),
    ("nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, PID_PEDAL, 0", "nt_pids:      .word FULL_PID, PID_A2, PID_A2, PID_L14, PID_PEDAL, 0",
     "the Lite 16 not in the list"),
    ("nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L14, PID_PEDAL, 0", "nt_pids:      .word FULL_PID, PID_A2, PID_L16, PID_L16, PID_PEDAL, 0",
     "the Lite 14 not in the list"),
]


def run_mutants(lite=False):
    src = open(NT.SRC, encoding="ascii").read()
    killed, survived = [], []
    for old, new, what in (LITE_MUTANTS if lite else MUTANTS):
        assert src.count(old) == 1, (what, src.count(old))
        code, syms = NT.assemble(source=src.replace(old, new), lite=lite)
        TITLE_MOD.update(code=code, syms=syms)
        LITE["on"] = lite
        by = None
        for t in (LITE_TESTS if lite else FULL_TESTS):
            try:
                t()
            except Skip:
                TITLE_MOD.clear()
                raise
            except Exception as e:                          # noqa: BLE001
                by = f"{t.__name__} ({type(e).__name__})"
                break
        (killed if by else survived).append((what, by))
        print(f"    {'killed' if by else 'SURVIVED'}: {what}" + (f" by {by}" if by else ""))
    TITLE_MOD.clear()
    LITE["on"] = False
    return killed, survived


def test_mutants():
    killed, survived = run_mutants()
    print(f"    {len(killed)} of {len(MUTANTS)} mutants killed")
    killed2, survived2 = run_mutants(lite=True)
    print(f"    {len(killed2)} of {len(LITE_MUTANTS)} lite mutants killed")
    assert not survived and not survived2, (survived, survived2)


FULL_TESTS = [v for k, v in list(globals().items()) if k.startswith("test_") and k != "test_mutants" and "lite" not in k]
# the Full store module's tests again on the lite image (not the ones that name the Full store's caves: ids 380 on the IR-name path, the image words)
LITE_TESTS = [v for k, v in list(globals().items()) if k.startswith("test_") and "lite" in k and k != "test_mutants"] + \
    [_on_lite(t) for t in FULL_TESTS if t.__name__ not in ("test_other_blocks_as_before", "test_image_words")]
TESTS = FULL_TESTS + LITE_TESTS

if __name__ == "__main__":
    sys.exit(1 if T.run(TESTS + ([test_mutants] if "--mutants" in sys.argv else []), sys.argv) else 0)
