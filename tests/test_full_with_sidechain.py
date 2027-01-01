"""NAM Full in one build with the Sidechain blocks (the mix letters F and K): helix-floor/floor/full_classes.py.
The build itself runs full_classes.check on every such image."""
import os
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOOR = os.path.join(ROOT, "helix-floor", "floor")
if FLOOR not in sys.path:
    sys.path.insert(0, FLOOR)


def test_class_words():
    """The kernel's two instructions as the assembler makes them, and class words only from the class table's place."""
    import full_classes as fc
    import fn1_layout as L
    a = fc.pair(L.CLASS_TABLE)
    assert a.hex() == "497329000c0f" "977829000d0f"
    assert (L.class_word(L.FX_HARNESS_MONO), L.class_word(L.NULL_MODEL_MONO)) == (0x297349, 0x297897)
    b = fc.pair(L.BLOB0_DM + 0x853A3)
    assert [int.from_bytes(b[k:k + 4], "little") - (L.BLOB0_DM + 0x853A3) for k in (0, 6)] == [7 * 7, 7 * 0xC9]
    assert fc.find(b"xx" + a + b"y" + a, a) == [2, 15]


def e5(ctab, rows, own, tail=()):
    """A small Entry 5: Blob 0 = a 0x7A612-word graph, NAM Full's words, what a feature appends."""
    b = [0] * 0x7A612
    b[0xF], b[0x10] = len(rows), ctab
    b += [x for r in rows for x in r] + list(own) + list(tail)
    head = [0, 0, 1, 6, 8, 8 + len(b)]
    return struct.pack("<%dI" % (8 + len(b)), *head, len(b), 8, *b)


def test_class_table_moved():
    import full_classes as fc
    rows = [[k, 1, 2, 3, 4, 5, 6] for k in range(8)]
    own = [9, 8, 7, 6]
    pre = e5(0x7A612, rows, own)
    end = 0x7A612 + 56 + 4
    more = [x for r in rows for x in r] + [1] * 7
    assert fc.class_table_moved(pre, e5(end, rows, own, more)) == (0x7A612, end)
    for bad in (e5(end, rows, [9, 8, 7, 5], more),       # one of NAM Full's words changed
                e5(0x7A612, [[7] * 7] + rows[1:], own),  # a class's row changed
                e5(0x7A612 + 56, rows, own, more)):      # the table inside NAM Full's words
        with pytest.raises(AssertionError):
            fc.class_table_moved(pre, bad)


class Rom:
    def __init__(self, mem):
        self.mem = mem

    def rd(self, va, n):
        for a, b in self.mem.items():
            if a <= va and va + 1 <= a + len(b):
                return (b[va - a:] + bytes(n))[:n]
        return bytes(n)


def test_route_block_accepts_the_listen_guard_only():
    """The public set call: stock, or the Sidechain blocks' guard with its trampoline whole; anything else is refused."""
    import assign_guard_arm as gs
    import fullnam_route as FR
    at = 0x10012340
    code, off = gs.build(0x10010000, 9)
    site = gs.site_patches(at + off)[gs.SET]
    stock = {va: bytes.fromhex(h) for va, h in FR.FN_STOCK.items()}
    FR.check_entries(Rom(stock))
    FR.check_entries(Rom({**stock, gs.SET: site, at: code}))
    assert FR.listen_guard(Rom({gs.SET: site, at: code})) == at
    for bad in ({gs.SET: b"\x00\xbf\x00\xbf\x00\xbf\x00\xbf\x00\xbf"}, {gs.SET: site, at: bytes(len(code))},
                {gs.SET: site, at: code.replace(gs.STOCK[gs.SET], bytes(10))}):
        with pytest.raises(AssertionError):
            FR.check_entries(Rom({**stock, **bad}))
    other = next(va for va in stock if va != gs.SET)
    with pytest.raises(AssertionError):
        FR.check_entries(Rom({**stock, other: site, at: code}))


def test_nothing_shared_on_the_dsps():
    """Link channels, the listen bus and the added DSP code: none of them is NAM Full's."""
    import fn2_layout as L
    import key_listen as kl
    full = {L.CH_AUDIO, L.CH_ECHO, L.CH_MARK, L.CH_MIRROR}
    assert full == {44, 45, 46, 47} and {kl.LINK_L, kl.LINK_R} == {2, 3}
    bus = (kl.LBUS_A, kl.LBUS_A + kl.SBUS_W)
    code = [tuple(0x92000 + (p - 0x8C000) * 3 // 2 for p in area) for area in (kl.AREA_W, kl.AREA_R, (0x8D0A5, 0x8D0CB), (0x8D3C1, 0x8D3D6))]
    for lo, hi in [bus, *code]:
        assert all(hi <= a or b <= lo for a, b in L.L1.REGIONS.values()), (hex(lo), hex(hi))
        assert all(hi <= r[h][0] or r[h][1] <= lo for r in L.L1.REC.values() for h in ("h0", "h1", "h4", "h3"))


def image_with_table(front, words=(0x101AD, 0xA4, 106), tail=()):
    """(Entry 0, Entry 5) of a small image: `front` words before Blob 0, the built-in Full table in Blob 0, the loader's words for it."""
    import full_classes as fc
    import fn1_layout as L
    import nam_afb as A
    t = list(A.tables()["builtin"])
    b = [0] * (fc.FULL_TABLE - L.BLOB0_DM) + t + list(tail)
    e5 = struct.pack("<%dI" % (6 + front + len(b)), 0, 0, 0, 4, len(b), 6 + front, *bytes(front), *b)
    return bytes(400) + struct.pack("<4I", *words, A.tpl_hash(t)) + bytes(64), e5


def test_full_table_place():
    """The loader's words follow the table: sector, byte and sector count from Entry 5's own layout; one table and one set of words only."""
    import full_classes as fc
    import nam_afb as A
    for front in (0, 1, 127, 4211):
        e0, e5 = image_with_table(front)
        sector, off, n, h = fc.table_place(e5)
        at = (sector - 0x9110) * 512 + off
        assert e5[at: at + 8] == struct.pack("<2I", A.MAGIC, A.TABLE_COUNT) and off < 512
        assert (n - 1) * 512 < off + 4 * A.TABLE_WORDS <= n * 512
        assert fc.loader_words(e0, h) == (400, 0x101AD, 0xA4, 106)
    with pytest.raises(AssertionError, match="more than once"):
        fc.table_place(image_with_table(0, tail=[A.MAGIC, A.TABLE_COUNT])[1])
    e0, e5 = image_with_table(0)
    with pytest.raises(AssertionError, match="2 places"):
        fc.loader_words(e0 + e0, fc.table_place(e5)[3])


@pytest.fixture
def release_image():
    """NAM Full's loader takes its lock from the page's image (floor/fn_release_image.py): a skip without the stock .hxf (HX_FLOOR_HXF)."""
    import fn_release_image as RI
    try:
        RI.path()
    except RI.Missing as e:
        pytest.skip(str(e))


@pytest.mark.firmware
def test_loader_finds_the_moved_table(release_image):
    """NAM Full's loader in the emulator, the table on the card where such a build's Entry 5 has it: with the old words it switches itself off
    (reason 4), with the image's own it loads the table and sends it to the DSP."""
    pytest.importorskip("unicorn")
    import nam_afb as A
    import test_afb as T
    sector, off = 0x101CE, 0x70
    for words, good in (((A.TPL_SECTOR, A.TPL_OFF), False), ((sector, off), True)):
        rig = T.Rig(module=A.build(T.lock_info(T.lock_module()[1]), *words, tab=T.tab()))
        img = bytes(off) + struct.pack("<%dI" % len(rig.template), *rig.template)
        img += bytes(-len(img) % 512)
        old = {A.TPL_SECTOR + k: bytes(512) for k in range(sector - A.TPL_SECTOR)}
        rig.card = {**old, **{sector + k: img[512 * k: 512 * k + 512] for k in range(len(img) // 512)}}
        T.started(rig, run=good)
        if good:
            assert rig.sb(0x28) == A.STATE_ON and rig.reserve == rig.template
        else:
            rig.run(60)
            assert (rig.sb(0x28), rig.sb(0x2C)) == (A.STATE_OFF, 4) and not rig.pushes
