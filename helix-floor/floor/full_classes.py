#!/usr/bin/env python3
"""NAM Full beside the Sidechain blocks and Headphones Monitor (build_floor2.py, mixes with F and K or H).

NAM Full's kernel checks that the block records it borrows are empty: it compares their class words with two addresses in the graph
library's class table (fn1_layout.CLASS_TABLE + 7 x class), written into the code as numbers. stage_sidechain appends composites to Blob 0,
and the class table moves to Blob 0's end with them. Left alone, the check would never pass and Full would stay silent.

Headphones Monitor adds members to DSP 1's graph (0x600001), which moves the block records' render entries: fn1_layout.H4_MOVED places NAM
Full's buffers for that, and records() compares fn1_layout with the finished image's graph.

NAM Full's own checks (fn2_checks, fn6c_checks, stage_model.fn6a_model_checks) compare the DSP program and the graphs with the kernel's build,
so they run without the two features' DSP side:
    park(s4, pre, kept)   s4 with Entries 2 and 5 from `pre` (the image right before stage_sidechain); s4 as it was goes to `kept`
    unpark(s4, pre, kept) Entries 2 and 5 back from `kept`, and the two numbers set to the class table's new place

The third number is the ARM's: NAM Full's loader (nam_afb) reads the built-in Full table from the memory card by sector and byte, where Entry 5
holds it (nam_afb.TPL_SECTOR). The two features make the parts of Entry 5 before Blob 0 longer, and the table moves with Blob 0. Left alone, the
loader finds no table, switches itself off (reason 4) and Full stays silent (NFU3, 2026-12-27). On the finished image:
    place_table(s4)       the loader's sector, byte and sector count set to the table's place
A stored capture brings the sum of the whole table with it, addresses included, as the released builds have them. The addresses Headphones
Monitor moves would change that sum, and the loader refuses the capture (reason 0x202: NFU4, 2026-12-27). nam_full_floor.model_table keeps the
sum with an unused word of the table; check_table compares it in the finished image.
Both check what they do: nothing but Entries 2 and 5 is swapped, nobody changed them in between, stage_sidechain moved none of NAM Full's
words, and only the two numbers' bytes change, each found once per copy of the kernel (Entry 2, and image F in Blob 0)."""
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import graph_lib as gl  # noqa: E402
import fn1_layout as L  # noqa: E402
import nam_afb as AF  # noqa: E402

E_DSP, E_GL = 2, 5
CLASSES = (L.FX_HARNESS_MONO, L.NULL_MODEL_MONO)       # in the kernel's order: R12 (the harness), R13 (the model)
COPIES = {E_DSP: 1, E_GL: 1}                           # the kernel in the DSP program, image F in Blob 0
DSP1, SLOT = 0x600001, 0x600006                        # DSP 1's path graph; its 16 block slots' class
FULL_TABLE = 0x297FDE                                  # the built-in Full table in DSP 1's memory (stage_full.FULL_TABLE_BASE), so in Blob 0
PART5 = range(0x9110, 0x9110 + 0xF7F000 // 512)        # Entry 5's sectors on the memory card (fn6c_images.PART5_SECTOR)
TABLE_FIXED = 0x5BFB3633                               # the sum of the table's words that no capture brings, in every released build
STOCK_LEN = 0x7A612                                    # Blob 0 up to here is stage_slots2's / stage_model's graph


def e2_payload(data):
    e = l6ia.parse(data)[E_DSP]
    return data[e["payload_off"]: e["payload_off"] + e["payload_len"]]


def _load(p):
    return pa.load_l6ia_from_any(p)[0]


def _write(path, data, e2, e5):
    """`data` with these two entries in `path`; every other entry the same."""
    img, _, _ = l6ia.rebuild_archive(data, {E_DSP: l6ia.swap32(e2), E_GL: e5})
    assert e2_payload(img) == e2 and pa.get_entry_swapped(img, E_GL) == e5
    for j in range(len(l6ia.parse(data))):
        if j not in (E_DSP, E_GL):
            assert pa.get_entry_swapped(img, j) == pa.get_entry_swapped(data, j), f"Entry {j} changed"
    open(path, "wb").write(img)


def class_offset(e5):
    """Blob 0's class table, as an offset in Blob 0 (its word 0x10)."""
    w = gl.e2_words(e5)
    return w[w[4] + 0x10]


def pair(class_table):
    """The kernel's two instructions `R12 = class word; R13 = class word;` for a class table at this DM address, as 12 bytes."""
    a, b = (class_table + 7 * (c - 0x600000) for c in CLASSES)
    return b"".join((op << 32 | v).to_bytes(6, "little") for op, v in ((0x0F0C, a), (0x0F0D, b)))


def find(raw, pat):
    out, k = [], raw.find(pat)
    while k >= 0:
        out.append(k)
        k = raw.find(pat, k + 1)
    return out


def park(s4, pre, kept):
    shutil.copyfile(s4, kept)
    p = _load(pre)
    _write(s4, _load(kept), e2_payload(p), pa.get_entry_swapped(p, E_GL))


def class_table_moved(e5_pre, e5):
    """The two features changed Blob 0 only behind NAM Full's words, in the header and in the class table: every word of NAM Full's part
    (behind the stock graph) is where it was, and of the classes only DSP 1's graph has another row (Headphones Monitor's members).
    -> the class table's (old, new) offset."""
    w0, w1 = gl.e2_words(e5_pre), gl.e2_words(e5)
    a, b = gl.blob(w0, 0), gl.blob(w1, 0)
    old, new = a[0x10], b[0x10]
    assert old == L.CLASS_TABLE - L.BLOB0_DM, f"the class table was at {old:#x} before the Sidechain blocks"
    n = 7 * a[0xF]
    assert STOCK_LEN == old and b[old + n: len(a)] == a[old + n:], "NAM Full's words in Blob 0 moved"
    assert new >= len(a) or new == old, f"the new class table at {new:#x} lies inside the old Blob 0"
    rows = [0x600000 + k for k in range(a[0xF]) if b[new + 7 * k: new + 7 * k + 7] != a[old + 7 * k: old + 7 * k + 7]]
    assert set(rows) <= {DSP1}, f"the rows of classes {[hex(c) for c in rows]} changed"
    assert new + 7 * b[0xF] <= len(b)
    return old, new


def unpark(s4, pre, kept):
    """-> a log line."""
    d, k, p = _load(s4), _load(kept), _load(pre)
    assert e2_payload(d) == e2_payload(p) and pa.get_entry_swapped(d, E_GL) == pa.get_entry_swapped(p, E_GL), \
        "Entry 2 or 5 changed while the Sidechain blocks' were parked"
    new = {E_DSP: e2_payload(k), E_GL: pa.get_entry_swapped(k, E_GL)}
    old_off, new_off = class_table_moved(pa.get_entry_swapped(p, E_GL), new[E_GL])
    a, b = pair(L.BLOB0_DM + old_off), pair(L.BLOB0_DM + new_off)
    at = {}
    for e, raw in new.items():
        hits = find(raw, a)
        assert len(hits) == COPIES[e] and (a == b or not find(raw, b)), f"Entry {e}: the class words at {[hex(x) for x in hits]}"
        out = raw.replace(a, b)
        assert len(out) == len(raw) and find(out, b) == hits
        new[e], at[e] = out, hits
    _write(s4, d, new[E_DSP], new[E_GL])
    check(s4, finished=False)                          # (later steps move the Full table once more: place_table, on the finished image)
    return (f"full_classes: the class table moved {old_off:#x} -> {new_off:#x} (DM {L.BLOB0_DM + new_off:#x}); NAM Full's two class words "
            f"set in Entry 2 at {at[E_DSP][0]:#x} and in image F, Entry 5 at {at[E_GL][0]:#x}")


def records(e5):
    """DSP 1's block records as its graph lays them out (fn1_layout's rule) == fn1_layout.REC, and its H4 cursor == the H4 tail's start."""
    w = gl.e2_words(e5)
    t = gl.table(gl.blob(w, 0), DSP1)
    dm = pm = obj = comp = 0
    got = []
    for m in t:
        if m[4] == 0 and m[6] == SLOT:
            h0, h1, h4, h3 = 0x96BA4 + dm, 0xE4466 + pm, 0xB2000 + 8 * (len(t) + obj), 0x9BB60 + 16 * (1 + comp)
            got.append({"h0": (h0, h0 + m[13]), "h1": (h1, h1 + m[14]), "h4": (h4, h4 + 8 * m[17]), "h3": (h3, h3 + 128)})
        dm, pm, obj, comp = dm + m[13], pm + m[14], obj + m[17], comp + m[16]
    assert len(got) == 16
    for n, r in enumerate(got):
        assert r == L.REC[n], f"fx.{n}: the graph lays it at {r}, fn1_layout has {L.REC[n]}"
    end = 0xB2000 + 8 * (len(t) + obj)
    assert end == L.H4_TAIL[0], f"DSP 1's H4 cursor {end:#x}, fn1_layout's tail starts at {L.H4_TAIL[0]:#x}"
    return len(t), end


def table_place(e5):
    """The built-in Full table in Entry 5 -> the loader's four words for it (nam_afb.CFG tpl_*): its first sector on the card, the byte in it,
    how many sectors to read, the table's hash. The table lies where stage_slots2 put it in Blob 0, and once in the whole entry."""
    w = gl.e2_words(e5)
    k = w[w[3] + 1] + FULL_TABLE - L.BLOB0_DM
    t = list(w[k: k + AF.TABLE_WORDS])
    assert FULL_TABLE + AF.TABLE_WORDS <= L.BLOB0_DM + w[w[3]] and t[:2] == [AF.MAGIC, AF.TABLE_COUNT], "no Full table in Blob 0"
    assert find(e5, struct.pack("<2I", AF.MAGIC, AF.TABLE_COUNT)) == [4 * k], "the Full table is in Entry 5 more than once"
    at, off = divmod(4 * k, 512)
    n = -(-(off + 4 * AF.TABLE_WORDS) // 512)
    assert 512 * n <= AF.MRGBUF - AF.TPLBUF, f"{n} sectors do not fit the loader's buffer"
    return PART5.start + at, off, n, AF.tpl_hash(t)


def table_fixed(e5):
    """The sum of the built-in Full table's words that a stored capture does not bring (nam_afb's run table), the sum word itself aside."""
    at = find(e5, struct.pack("<2I", AF.MAGIC, AF.TABLE_COUNT))[0]
    t = list(struct.unpack_from(f"<{AF.TABLE_WORDS}I", e5, at))
    for p, n in AF.tables()["runs"]:
        t[p: p + n] = [0] * n
    return sum(t[3:]) & 0xFFFFFFFF


def loader_words(e0, h):
    """The loader's (offset in Entry 0, sector, byte, sector count) for the table with the hash h."""
    hits = []
    for k in find(e0, struct.pack("<I", h)):
        sector, off, n = struct.unpack_from("<3I", e0, k - 12)
        if k % 4 == 0 and sector in PART5 and off < 512 and n in (106, 107):
            hits.append(k - 12)
    assert len(hits) == 1, f"the loader's words for the Full table: {len(hits)} places in Entry 0"
    return (hits[0], *struct.unpack_from("<3I", e0, hits[0]))


def place_table(s4):
    """The loader's words := the table's place in this image's Entry 5; nothing else of the image changes. -> a log line."""
    d = _load(s4)
    want = table_place(pa.get_entry_swapped(d, E_GL))
    e0 = pa.get_entry_swapped(d, 0)
    k, *had = loader_words(e0, want[3])
    if tuple(had) == want[:3]:
        return f"full_classes: the Full table is at sector {want[0]:#x} + {want[1]:#x}, where the loader reads it"
    new = l6ia.fix_internal_crcs(e0[:k] + struct.pack("<3I", *want[:3]) + e0[k + 12:])
    img = bytes(l6ia.rebuild_archive(d, {0: new})[0])
    assert len(img) == len(d) and pa.get_entry_swapped(img, 0) == new
    assert all(pa.get_entry_swapped(img, j) == pa.get_entry_swapped(d, j) for j in range(1, len(l6ia.parse(d))))
    open(s4, "wb").write(img)
    return (f"full_classes: the Full table moved on the card, sector {had[0]:#x} + {had[1]:#x} -> {want[0]:#x} + {want[1]:#x}; the loader's "
            f"words set (Entry 0 at {k:#x})")


def check_table(d):
    """The finished image: the loader reads the built-in Full table where Entry 5 has it."""
    want = table_place(pa.get_entry_swapped(d, E_GL))
    k, *had = loader_words(pa.get_entry_swapped(d, 0), want[3])
    assert tuple(had) == want[:3], (f"NAM Full's loader reads the Full table at sector {had[0]:#x} + {had[1]:#x} ({had[2]} sectors), Entry 5 "
                                    f"has it at {want[0]:#x} + {want[1]:#x}: Full would stay silent")
    fixed = table_fixed(pa.get_entry_swapped(d, E_GL))
    assert fixed == TABLE_FIXED, (f"the Full table's own words add up to {fixed:#x}, the released builds' to {TABLE_FIXED:#x}: the loader would "
                                  "refuse every stored capture (reason 0x202)")
    return f"the loader reads the Full table at sector {want[0]:#x} + {want[1]:#x}, its sum fits the stored captures"


def check(path, finished=True):
    """Each copy of the kernel holds the class words of this image's class table, and no copy others'; in the finished image the loader reads
    the built-in table where it is."""
    d = _load(path)
    e5 = pa.get_entry_swapped(d, E_GL)
    off = class_offset(e5)
    for e, raw in ((E_DSP, e2_payload(d)), (E_GL, e5)):
        assert len(find(raw, pair(L.BLOB0_DM + off))) == COPIES[e], f"Entry {e}: NAM Full's class words do not fit this image's class table"
        assert off == L.CLASS_TABLE - L.BLOB0_DM or not find(raw, pair(L.CLASS_TABLE)), f"Entry {e}: a copy with the old class words"
    n, end = records(e5)
    table = check_table(d) if finished else "the Full table's place not set yet"
    return (f"full_classes check: NAM Full's class words = the class table at {off:#x} (Entry 2 and image F); DSP 1's graph of {n} members "
            f"lays the 16 block records where fn1_layout has them, H4 cursor {end:#x}; {table} PASS")


if __name__ == "__main__":
    assert sys.argv[1:2] == ["--check"], __doc__
    print(check(sys.argv[2]))
