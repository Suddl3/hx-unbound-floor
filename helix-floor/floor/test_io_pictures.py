"""Focus View's picture of the input or output chosen: our own drawings in the firmware (io_art.py, m4/io_art.c), drawn where
the picture module (m4/focus_emmc.s) has no stored picture to show. In an emulator. Needs unicorn; the test of what the
build writes needs the stock image too (HX_FLOOR_HXF)."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
pytest.importorskip("unicorn")
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_SP)
import browse  # noqa: E402
import focus_emmc  # noqa: E402
import io_art  # noqa: E402
import look_layout  # noqa: E402
import nam_shown_emu  # noqa: E402

BASE, FB, STORE, FIRST, SCENE_AT = focus_emmc.VA, 0x285A3F50, 0x400000, 0x40000C, 0x500000
SEL, MEMSET, OBJ, DESC, READ = 0x281043E8, 0x28155F34, 0x28114A1C, 0x28148CCC, 0x1000504C
INPUT_OF, OUTPUT_OF = 0x28139A24, 0x28139BB0
TITLE_STATE, TITLE_ICON, FADED = 0x28030000, 0x281B899C, browse.MARKS + 6
S, N, COUNT = 8, 833, 40
IN1, IN2, OUT, SPLIT, JOIN = 147, 148, 181, 256, 151
STORED = {IN1: 0, IN2: 0, OUT: 1, SPLIT: 2, JOIN: 3}            # this store's pictures: its Multi for every input and output
INPUTS = ["none", "multi", "guitar", "aux", "variax", "mags", "mic"] + ["return"] * 6 + ["spdif"] + ["usb"] * 3
OUTPUTS = ["none", "outs", "path", "path", "path", "jack", "xlr", "send", "send", "digital", "usb", "usb", "usb"]
GREY, DOWN, BOX = 0x6739, 3, 240                                # the ink, the shadow's offset, a drawing's side
SCENE = 0x7E8C                                                  # a bright scene's colour
OWN = 0x100                                                     # with a position: its half 1. Row B's own input and output are at
ENDS = [(0, IN1, INPUTS), (OWN | 10, SPLIT, INPUTS), (20, IN2, INPUTS), (OWN | 30, SPLIT, INPUTS),     # the split's and the
        (9, OUT, OUTPUTS), (OWN | 19, JOIN, OUTPUTS), (29, OUT, OUTPUTS), (OWN | 39, JOIN, OUTPUTS)]   # merge's, with their ids


def header(scene=False, magic=b"HXPC", size=S):
    h = bytearray(12 * 512)
    h[:24] = magic + struct.pack("<HH", 1, COUNT) + bytes(8) + struct.pack("<HHI", size, N, FIRST)
    for pid in range(N):
        struct.pack_into("<H", h, 24 + 2 * pid, STORED.get(pid, 0xFFFF))
        struct.pack_into("<H", h, 3072 + 2 * pid, STORED.get(pid, 0xFFFF))
    if scene:                                                   # one scene, all 480 rows, for every model
        h[2048:2066] = b"HXBG" + struct.pack("<HHIHHH", 1, 1000, SCENE_AT, 0, 320, 0)
    return bytes(h)


def mixed(ground, ink, alpha):
    """alpha 0..32 of the ink over the ground, as the module does it: each colour rounded down."""
    out = 0
    for shift in (0, 5, 10):
        g, i = ground >> shift & 31, ink >> shift & 31
        out |= (g + ((i - g) * alpha >> 5)) << shift
    return out


_FRAMES = {}


def frame(kind, ground=0, centre=196):
    """The whole screen with the drawing `kind`: its shadow first, then the ink."""
    key = kind, ground, centre
    if key not in _FRAMES:
        px = [ground] * (800 * 480)
        if kind:
            mask = io_art.mask(kind)
            for off, ink, full in ((DOWN, 0, 18), (0, GREY, 32)):
                at = (centre - BOX // 2 + off) * 800 + 400 - BOX // 2 + off
                for i, level in enumerate(mask):
                    if level:
                        p = at + i // BOX * 800 + i % BOX
                        px[p] = mixed(px[p], ink, level * full // 15)
        _FRAMES[key] = struct.pack("<384000H", *px)
    return _FRAMES[key]


class View:
    """fe_img on a block, with the store `hdr` (None: every read of the card fails)."""

    def __init__(self, hdr, code=None):
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
            uc.mem_map(b, s)
        uc.mem_write(BASE, code or focus_emmc.load())
        uc.mem_write(io_art.HOME, io_art.blob())
        nam_shown_emu.module(uc)
        self.hdr, self.pid, self.block, self.choice, self.fails, self.desc, self.asked = hdr, 0, 0, None, False, 0, []
        self.others, self.ground = {}, 0
        for a in (SEL, MEMSET, OBJ, DESC, READ, INPUT_OF, OUTPUT_OF):
            uc.mem_write(a, b"\x70\x47")
            uc.hook_add(UC_HOOK_CODE, self._stub, begin=a, end=a)
        self.title()

    def _stub(self, uc, at, *_):
        assert uc.reg_read(UC_ARM_REG_SP) % 8 == 0
        r0, r1, r2 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        answer = 0
        if at == SEL:
            answer = self.block & 0xFF
            if r0:
                uc.mem_write(r0, bytes([self.block >> 8]))      # (one byte: the rest stays as the caller had it)
        elif at == OBJ:
            answer = 0x20004000
        elif at == MEMSET:
            uc.mem_write(r0, bytes([r1 & 255]) * r2)
        elif at == DESC:
            assert (r0, r1) == (0x20004000, self.block & 0xFF)
            uc.mem_write(r2, struct.pack("<Bi", 0, self.pid) + bytes(0x2F))
            answer = self.desc
        elif at in (INPUT_OF, OUTPUT_OF):
            assert r0 == 0x20004000
            self.asked.append((at, r1))
            if self.fails:
                answer = 0xFFFFFED3
            else:
                uc.mem_write(r2, bytes([self.choice]))
        elif at == READ:
            if self.hdr is None:
                answer = 0xFFFFFFFD
            elif r1 == STORE:
                uc.mem_write(r0, self.hdr)
            elif r1 in self.others:
                uc.mem_write(r0, self.others[r1])
            elif r1 == SCENE_AT:
                uc.mem_write(r0, struct.pack("<H", SCENE) * (256 * r2))
            elif 0 <= r1 - FIRST < COUNT:
                uc.mem_write(r0, struct.pack("<H", 0x100 + r1 - FIRST) * (256 * r2))
        for r, v in ((UC_ARM_REG_R1, 0xDEAD0001), (UC_ARM_REG_R2, 0xDEAD0002)):
            uc.reg_write(r, v)
        uc.reg_write(UC_ARM_REG_R0, answer)

    def title(self, state=0, icon=0x1D2, faded=1):
        self.uc.mem_write(TITLE_STATE, struct.pack("<I", state))
        self.uc.mem_write(TITLE_ICON, struct.pack("<I", icon))
        self.uc.mem_write(FADED, bytes([faded]))

    def paint(self, block, pid, choice=None):
        """-> the frame."""
        uc = self.uc
        self.block, self.pid, self.choice = block, pid, choice
        self.asked.clear()
        uc.mem_write(FB, struct.pack("<H", self.ground) * 384000)
        for r, v in ((UC_ARM_REG_R4, FB), (UC_ARM_REG_SP, 0x20008000), (UC_ARM_REG_LR, 0x20000101)):
            uc.reg_write(r, v)
        uc.emu_start((BASE + focus_emmc.IMG) | 1, 0x20000100, count=3_000_000)
        assert (uc.reg_read(UC_ARM_REG_R4), uc.reg_read(UC_ARM_REG_SP)) == (FB, 0x20008000)
        return bytes(uc.mem_read(FB, 768000))

    def drawn(self, block, pid, choice=None, **k):
        """-> the drawing on show, exactly as `frame` has it; None: an empty screen; a number: a stored picture."""
        px = self.paint(block, pid, choice)
        if px == frame(None, **k):
            return None
        for kind in io_art.KINDS:
            if px == frame(kind, **k):
                return kind
        v = struct.unpack_from("<H", px, 2 * (196 * 800 + 400))[0] - 0x100
        assert 0 <= v < COUNT, "neither a drawing nor a stored picture"
        return v


# ---- what is drawn ----

@pytest.mark.parametrize("block, pid, kinds", ENDS)
def test_every_choice_has_its_drawing(block, pid, kinds):
    v = View(header())
    assert [v.drawn(block, pid, k) for k in range(len(kinds))] == kinds
    assert v.asked == [(OUTPUT_OF if kinds is OUTPUTS else INPUT_OF, block & 0xFF)]


@pytest.mark.parametrize("hdr", [None, header(magic=b"HXPX"), header(size=300)], ids=["card fails", "no store", "too big"])
def test_without_a_store_they_are_drawn_too(hdr):
    v = View(hdr)
    for _ in range(2):                                          # (the first paint reads the header, the next one knows)
        assert [v.drawn(b, pid, 2) for b, pid, _ in ENDS] == [kinds[2] for _, _, kinds in ENDS]
    assert v.drawn(3, 12) is None and v.drawn(19, JOIN) is None


def test_they_are_drawn_over_the_scene():
    v = View(header(scene=True))
    px, want = v.paint(0, IN1, 6), bytearray(frame("mic", SCENE))
    want[320 * 1600:] = bytes(160 * 1600)                       # the scene's rows end there, the drawing ends before
    assert px == bytes(want)


@pytest.mark.parametrize("own, first, theirs", [(OWN | 10, IN1, SPLIT), (OWN | 30, IN2, SPLIT), (OWN | 19, OUT, JOIN),
                                                (OWN | 39, OUT, JOIN)])
def test_row_b_s_own_ends_have_the_scene_of_row_a_s(own, first, theirs):
    """The split's or merge's scene is not theirs, nor theirs the split's."""
    for with_scene, want in ((first, (SCENE, 0)), (theirs, (0, SCENE))):
        hdr = bytearray(header(scene=True))
        hdr[2072:2072 + N] = b"\xff" * N
        hdr[2072 + with_scene] = 0
        v = View(bytes(hdr))
        assert tuple(struct.unpack("<H", v.paint(b, theirs, 1)[:2])[0] for b in (own, own & 0xFF)) == want


def test_look_a_has_them_higher():
    """Look A's boot code writes its own centre row into the picture module."""
    code = bytearray(focus_emmc.load())
    at = code.index(look_layout.PICTURE_OLD)
    code[at] = 177
    v = View(None, bytes(code))
    assert v.drawn(0, IN1, 5, centre=177) == "mags" and v.drawn(9, OUT, 6, centre=177) == "xlr"


@pytest.mark.parametrize("block, pid, kinds", ENDS)
def test_a_choice_that_cannot_be_read_draws_nothing(block, pid, kinds):
    v = View(header())
    assert [v.drawn(block, pid, k) for k in (len(kinds), 31, 255)] == [None] * 3
    v.fails = True
    assert v.drawn(block, pid, 2) is None


def test_a_block_that_cannot_be_read_draws_nothing():
    v = View(header())
    v.desc = 0xFFFFFED3
    assert v.drawn(0, IN1, 2) is None and v.drawn(0, -1) is None and v.asked == []


def test_other_blocks_keep_the_store_s_pictures():
    v = View(header())
    v.title(0x1D2 << 16 | 2 << 8 | 8 | 16)
    assert [v.drawn(b, pid) for b, pid in ((10, SPLIT), (30, SPLIT), (19, JOIN), (39, JOIN), (3, 12), (OWN | 3, 12))] == \
        [2, 2, 3, 3, None, None] and v.asked == []


@pytest.mark.parametrize("block, pid, kinds", ENDS)
def test_a_preview_shows_the_previewed_choice(block, pid, kinds):
    v, bit = View(header()), 16 if kinds is OUTPUTS else 8
    for k in range(len(kinds)):
        v.title(0x1B2 << 16 | k << 8 | bit, icon=0x1B2)
        assert v.drawn(block, pid, 1) == kinds[k]
    assert v.asked == []
    v.title(0x1B2 << 16 | len(kinds) << 8 | bit, icon=0x1B2)
    assert v.drawn(block, pid, 1) is None


@pytest.mark.parametrize("state, icon, faded", [(0x1B2 << 16 | 2 << 8 | 8, 0x1D2, 1), (0x1B2 << 16 | 2 << 8 | 8, 0x1B2, 0),
                                                (0x1B2 << 16 | 2 << 8 | 16, 0x1B2, 1), (0x1B2 << 16 | 2 << 8 | 4, 0x1B2, 1)],
                         ids=["another icon since", "nothing waits", "an output's", "a NAM model's"])
def test_a_preview_that_is_over_shows_the_loaded_choice(state, icon, faded):
    v = View(header())
    v.title(state, icon, faded)
    assert v.drawn(0, IN1, 3) == "aux"


def test_a_blocks_own_picture_still_wins():
    import block_look
    at = 0x1001E000
    v = View(header(), block_look.patched_focus(focus_emmc.load(), at))
    v.uc.mem_write(at, block_look.build(at))
    v.others = {block_look.BL_SEC: block_look.table({block_look.key(5, IN1): block_look.value(picture=30)})}
    v.uc.mem_write(0x281EE64C, struct.pack("<I", 5))
    assert v.drawn(0, IN1, 2) == 30
    v.uc.mem_write(0x281EE64C, struct.pack("<I", 6))
    assert v.drawn(0, IN1, 2) == "guitar"


@pytest.mark.parametrize("own, first, theirs, kind", [(OWN | 10, IN1, SPLIT, "guitar"), (OWN | 30, IN2, SPLIT, "guitar"),
                                                      (OWN | 19, OUT, JOIN, "path"), (OWN | 39, OUT, JOIN, "path")])
def test_a_split_s_own_picture_is_not_row_b_s_input_s(own, first, theirs, kind):
    """And the other way round; the same for the merge and row B's output."""
    import block_look
    at = 0x1001E000
    for who, want in ((theirs, (kind, 30)), (first, (30, STORED[theirs]))):
        v = View(header(), block_look.patched_focus(focus_emmc.load(), at))
        v.uc.mem_write(at, block_look.build(at))
        v.others = {block_look.BL_SEC: block_look.table({block_look.key(5, who): block_look.value(picture=30)})}
        v.uc.mem_write(0x281EE64C, struct.pack("<I", 5))
        assert (v.drawn(own, theirs, 2), v.drawn(own & 0xFF, theirs, 2)) == want


# ---- the drawings and their bytes ----

def test_the_committed_bytes_are_the_script_s():
    """The code is not compiled here (that is `io_art.py --check`); the drawings are drawn again."""
    code, art = io_art.split(io_art.load())
    assert art == io_art.packed() and len(code) <= io_art.ART - io_art.HOME
    assert len(io_art.load()) <= io_art.END - io_art.HOME


def test_each_drawing_unpacks_to_itself_and_stays_in_its_box():
    masks = [io_art.mask(k) for k in io_art.KINDS]
    assert len(set(masks)) == len(io_art.KINDS) == 16
    assert set(INPUTS + OUTPUTS) == set(io_art.KINDS)
    for m in masks:
        assert io_art.unpack(io_art.pack(m)) == m and set(m) <= set(range(16)) and {0, 15} < set(m)
        edge = m[:BOX] + m[-BOX:] + m[::BOX] + m[BOX - 1::BOX]
        assert not any(edge)


# ---- the module's place ----

def test_it_writes_nothing_outside_the_drawing_and_never_its_own_place():
    v, seen = View(None), []
    v.paint(0, IN1, 1)
    v.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, at, size, value, _: seen.append(at))
    for block, pid, kinds in ENDS:
        for k in range(len(kinds)):
            v.paint(block, pid, k)
    top, left = 196 - BOX // 2, 400 - BOX // 2
    for at in set(seen):
        if FB <= at < FB + 768000:
            y, x = divmod((at - FB) // 2, 800)
            assert top <= y < top + BOX + DOWN and left <= x < left + BOX + DOWN
        else:
            assert 0x20007000 <= at < 0x20008000, hex(at)       # its stack


@pytest.mark.parametrize("there, runs", [(True, True), (False, False)], ids=["with the drawings", "an older firmware"])
def test_the_live_tools_ask_for_it_first(monkeypatch, there, runs):
    """bg-live and icons-live load today's picture module into a running Floor: it calls the drawings' module, so a firmware
    without that is refused before anything is written."""
    sys.path.insert(0, os.path.join(HERE, "auto"))
    import floor_emmc_art as fea
    import title_row
    held = {title_row.HOME: title_row.blob(), io_art.HOME: io_art.blob() if there else b"\x11" * 4096}

    class Peek:
        def __init__(self, ctl):
            pass

        def read(self, at, n):
            home = next(h for h, b in held.items() if h <= at < h + len(b))
            return held[home][at - home:at - home + n]
    monkeypatch.setattr(fea.floor_peek, "Peek", Peek)
    link = type("Link", (), {"ctl": None})()
    if runs:
        fea._need_modules(link)
    else:
        with pytest.raises(SystemExit, match="input and output pictures than these"):
            fea._need_modules(link)


def stock_segments():
    if not os.environ.get("HX_FLOOR_HXF"):
        pytest.skip("needs HX_FLOOR_HXF")
    import test_look_panel
    return {d: bytes(b) for d, b in test_look_panel.segments(os.environ["HX_FLOOR_HXF"])}


class Image:
    def __init__(self, segs):
        self.b = {d: bytearray(b) for d, b in segs.items()}

    def _at(self, va, n):
        d = next(d for d, b in self.b.items() if d <= va and va + n <= d + len(b))
        return self.b[d], va - d

    def rd(self, va, n):
        b, i = self._at(va, n)
        return bytes(b[i:i + n])

    def wr(self, va, data):
        b, i = self._at(va, len(data))
        b[i:i + len(data)] = data


def test_the_build_puts_it_on_the_stock_copy_only():
    im = Image(stock_segments())
    before = {d: bytes(b) for d, b in im.b.items()}
    assert "input and output" in io_art.install(im)
    assert im.rd(io_art.HOME, io_art.END - io_art.HOME) == io_art.blob()
    assert (io_art.HOME, io_art.END) == (0x28035000, 0x28040000)
    a, b = io_art.HOME - 0x28000000, io_art.END - 0x28000000
    now = bytes(im.b[0x28000000])
    assert now[:a] + now[b:] == before[0x28000000][:a] + before[0x28000000][b:]
    with pytest.raises(SystemExit, match="something else"):
        io_art.install(im)


if __name__ == "__main__":
    sys.exit(pytest.main(["-q", os.path.abspath(__file__)]))
