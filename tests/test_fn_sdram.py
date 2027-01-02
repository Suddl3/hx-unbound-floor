"""FN's SDRAM block (nam_store.SB .. SB + FN_SPAN: the shared state block, the store, the RAM staging, AFB's capture /
template / merge buffers and the store's name cache) against every other user of the top of SDRAM, for both candidate ranges.

The block sits in nam_store.SDRAM_TOP, the last 256 KB of the chip; nam_store.SDRAM_FALLBACK (224 KB just below
0x29FE0000) is the range to switch to if the top 128 KB is not free on a unit (nam_store.SDRAM_USE: one constant).
Both must be disjoint from everything else. The other users are read from their own sources (the Focus View module's
.equ lines, the info manifest buffer, Look A's parts and graphic-EQ state, the eMMC tool's buffer and stub) and from
the firmware map's regions, so a new user that lands on either range fails here.

Not checked here: whether either range is free on a unit (the top 128 KB has no on-unit read; the Full store's own run covers it)."""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor/floor"
M4 = FLOOR / "m4"
sys.path[:0] = [str(FLOOR), str(ROOT / "helix-floor/scripts")]
import firmware_map as fm  # noqa: E402
import nam_afb  # noqa: E402
import nam_store  # noqa: E402

CHIP_END = 0x2A000000
RANGES = {"top": nam_store.SDRAM_TOP, "fallback": nam_store.SDRAM_FALLBACK}
FN_REGION_IDS = ("nam-store-sdram",)            # FN's own rows in the map (the top range's, its parts, the fallback's)
LITERAL = re.compile(r"\b0x29[0-9a-fA-F]{6}\b")


def text(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


def equ(path, name):
    return int(re.search(rf"^\.equ {name}, (0x[0-9A-Fa-f]+|\d+)", text(path), re.M).group(1), 0)


def define(path, name):
    return int(re.search(rf"^#define {name}\s+(0x[0-9A-Fa-f]+|\d+)", text(path), re.M).group(1), 0)


def py_const(path, name):
    return int(re.search(rf"^{name} = (0x[0-9A-Fa-f]+|\d+)", text(path), re.M).group(1), 0)


def users_from_sources():
    """{name: (start, end)} of the SDRAM users of the top, each from the file that defines it."""
    fe, ui, look = M4 / "focus_emmc.s", M4 / "unbound_info.s", json.loads(text(M4 / "look_a.json"))
    u = {"focus HDR": (equ(fe, "HDR"), equ(fe, "HDR") + equ(fe, "HDR_SECS") * 512),
         "focus STB": (equ(fe, "STB"), equ(fe, "STB") + 1024),
         "focus CACHE": (equ(fe, "CACHE"), equ(fe, "CACHE") + 0x20000),
         "focus BGCACHE": (equ(fe, "BGCACHE"), equ(fe, "BGCACHE") + equ(fe, "BGMAX")),
         "focus icon TBL": (equ(fe, "TBL"), equ(fe, "TBL") + (equ(fe, "HDR_SEC") + equ(fe, "MAXSEC")) * 512),
         "info MFBUF": (equ(ui, "MFBUF"), equ(ui, "MFBUF") + equ(ui, "MFSIZE"))}
    boot = int(look["boot_va"], 16)
    u["Look A boot"] = (boot, boot + (M4 / "look_boot_1001fb34.bin").stat().st_size)
    for part in ("meter", "font", "far"):
        at = int(look["parts"][part]["at"], 16)
        u[f"Look A {part}"] = (at, at + (M4 / look["parts"][part]["file"]).stat().st_size)
    panel = M4 / "look_panel.c"
    geq = define(panel, "GEQ_STATE")
    u["Look A graphic EQ"] = (geq, geq + 2 * 4 * define(panel, "PLOT_N"))          # 2 frames, a word a column
    em = FLOOR / "auto/floor_emmc.py"
    buf, look_a, stub = (py_const(em, n) for n in ("BUF", "LOOK_A", "STUB"))
    u["floor_emmc buffer"] = (buf, look_a)                                          # (floor_emmc.MAX sectors, to Look A)
    u["floor_emmc stub"] = (stub, stub + 0x100)
    return u


def users_from_map():
    """{id: (start, end)}: every fixed arm region of the map from the top zone's start up, but the zone itself and FN's."""
    m = fm.load()
    low = int(next(r for r in m["regions"] if r["id"] == "sdram-top")["start"], 16)
    return {r["id"]: (int(r["start"], 16), int(r["end"], 16)) for r in m["regions"]
            if r["space"] == "arm" and r.get("kind") in ("fixed", "stock") and "start" in r
            and int(r["start"], 16) >= low and r["id"] != "sdram-top" and not r["id"].startswith(FN_REGION_IDS)}


def clashes(rng, users):
    lo, hi = rng
    return [f"{k} {a:#x}..{b:#x}" for k, (a, b) in sorted(users.items()) if a < hi and lo < b]


def test_users_were_found():
    """The lists the disjointness test runs over are not empty, and name every user the test is about."""
    src = users_from_sources()
    for k in ("focus HDR", "focus STB", "focus CACHE", "focus BGCACHE", "focus icon TBL", "info MFBUF", "Look A boot",
              "Look A meter", "Look A font", "Look A far", "Look A graphic EQ", "floor_emmc buffer", "floor_emmc stub"):
        assert k in src and src[k][0] < src[k][1], k
    mp = users_from_map()
    assert len(mp) >= 30 and {"focus-icon-tbl", "look-a-geq-state", "unbound-info-mfbuf", "live-bulk"} <= set(mp), len(mp)
    assert max(b for _, b in src.values()) == 0x29FA17E0, "the highest user below FN is Look A's graphic-EQ state"


def test_checker_sees_an_overlap():
    """clashes() bites: a range over Look A's boot module, or over the graphic-EQ state's last byte, is a clash."""
    src = users_from_sources()
    assert clashes((0x29F63000, 0x29F64000), src) == ["Look A boot 0x29f60000..0x29f63da0"]
    assert any("graphic EQ" in c for c in clashes((0x29FA17DF, 0x29FA1800), src))
    assert clashes((0x29FA17E0, 0x29FA1800), src) == []
    assert clashes((0x29F63000, 0x29F64000), users_from_map())


@pytest.mark.parametrize("which", sorted(RANGES))
def test_sdram_ranges_disjoint(which):
    """FN's candidate range is disjoint from every other user (sources and map), lies inside the chip, and holds FN's
    block (FN_SPAN: 224 KB; the fallback range holds it exactly)."""
    lo, hi = RANGES[which]
    assert hi <= CHIP_END and lo % 0x1000 == 0 and lo < hi
    assert lo + nam_store.FN_SPAN <= hi, (which, hex(lo + nam_store.FN_SPAN), hex(hi))
    assert clashes((lo, hi), users_from_sources()) == []
    # a picture send keeps packed blocks in the range the store does not use (auto/floor_unpack.py STAGES)
    lent = [] if (lo, hi) == nam_store.SDRAM_USE else ["floor-unpack-stage-2 0x29fa8000..0x29fb2000", "floor-unpack-stage-3 0x29fb2000..0x29fbc000"]
    assert clashes((lo, hi), users_from_map()) == lent


def test_ranges_are_the_two_candidates():
    """The top range ends at the chip; the fallback ends where Floors have written before (0x29FE0000); the build uses
    one of them, from SB."""
    assert nam_store.SDRAM_TOP == (0x29FC0000, CHIP_END)
    assert nam_store.SDRAM_FALLBACK == (0x29FA8000, 0x29FE0000)
    assert nam_store.SB == nam_store.SDRAM_USE[0] and nam_store.SDRAM_USE in RANGES.values()
    assert nam_store.FN_SPAN == 0x38000 and nam_store.TITLE == nam_store.SB + 0x36000


def test_one_source_for_the_base():
    """SB is one constant: nam_afb's addresses and every .equ of the three m4 sources derive from it (no SDRAM literal
    in the .s files, nam_afb.py or in nam_store.py but the candidate ranges), and the layout lies in SB .. SB + FN_SPAN."""
    ns, na = nam_store, nam_afb
    assert na.SB == ns.SB
    assert (ns.ST, ns.STAGING, ns.STAGING_END) == (ns.SB + 0x1000, ns.SB + 0x2000, ns.SB + 0xE000)
    assert (na.CAPBUF, na.TPLBUF, na.MRGBUF, na.REGION_END) == (ns.SB + 0xE000, ns.SB + 0x1A000, ns.SB + 0x28000,
                                                                 ns.TITLE)
    assert na.CAPBUF >= ns.STAGING_END and na.REGION_END == ns.TITLE == ns.SB + ns.FN_SPAN - ns.TITLE_LEN
    assert na.MRGBUF - na.TPLBUF >= 106 * 512 and na.REGION_END - na.MRGBUF >= na.TABLE_WORDS * 4
    eq = dict(ln[5:].replace(",", "").split()[:2] for ln in na.preamble(True).splitlines() if ln.startswith(".equ "))
    eq = {k: int(v, 16) for k, v in eq.items()}
    assert {k: eq[k] for k in ("SB", "CAPBUF", "TPLBUF", "MRGBUF", "LO", "HI")} == \
        {"SB": ns.SB, "CAPBUF": na.CAPBUF, "TPLBUF": na.TPLBUF, "MRGBUF": na.MRGBUF, "LO": ns.LO, "HI": ns.HI}
    # the Lite feed's (NAM_STORE_LITE): its read buffer in CAPBUF, the store's staging / session / name cache
    assert (eq["LBUF"], eq["STAGING"], eq["SESS_KIND"], eq["TITLE"]) == \
        (na.CAPBUF + 0x2000, ns.STAGING, ns.REGION["SESS"][0] + ns.SESS["S_KIND"], ns.TITLE)
    assert na.CAPBUF + 0x2000 + ns.LITE_PLEN <= na.TPLBUF
    assert sorted(k for k, v in eq.items() if ns.SB <= v < ns.SB + ns.FN_SPAN) == \
        ["CAPBUF", "LBUF", "MRGBUF", "SB", "SESS_KIND", "STAGING", "TITLE", "TPLBUF", "VT"]
    assert f".equ SB, {ns.SB:#x}" in ns.preamble().splitlines()
    for f in ("nam_afb.s", "nam_store_cmd.s", "nam_store_emmc.s", "nam_title.s"):
        assert not LITERAL.search(text(M4 / f)), f"{f} names an SDRAM address of its own"
    for f in ("nam_afb.py", "nam_title.py"):
        assert not LITERAL.search(text(FLOOR / f)), f"{f} names an SDRAM address"
    assert sorted(set(LITERAL.findall(text(FLOOR / "nam_store.py")))) == ["0x29FA8000", "0x29FC0000", "0x29FE0000"], \
        "nam_store.py names only the two candidate ranges"


# The three module sources with their SDRAM .equ lines (SB, CAPBUF, TPLBUF, MRGBUF: nam_store.py / nam_afb.py write them
# in front) dropped and the line ends made LF: sha256. The sources differ from the ones the previous SDRAM range was
# built with in those lines only (the pins were taken from those sources before the move); any other edit fails here
# and is re-pinned on purpose (the pins cover the store kinds' `.if LITE` blocks, NAM_STORE_LITE, the Lite feed's
# AFB's LITE blocks, op 0x4C, INFO 36 / 37, nam_store_cmd.s's comments naming FEAT_HOST, the feed host's nc_feat
# bit, and #76 part 3's version region: the 0x13 version ops, SUMMARY, INFO 39 / 40, store_read_version and the Lite
# feed's per-DSP version picks (VT), the refused plain BEGIN that keeps a version session, and the version store's fix-ups: the version LIST's own start
# limit, a card error failing the version LIST / SUMMARY, LDIRTY after a failed version DELETE and a repaired version file,
# the name cache reading the version places (the places mask in an entry's last byte: no new SDRAM), and AFB's rest_fill
# (a capture's history starts at what it holds in silence: the merge buffer only) and engine watch (eng_watch: its notice after
# the merge buffer's table, WATCH in the state block), and what the pool holds on a DSP without a Lite block and for one Lite type alone, its own version or nothing (fd_src); nam_store.py /
# nam_afb.py --check.)
SOURCE_SHA256 = {"nam_store_cmd.s": "606d800082c77babd9b0ab128631361bc635967a24d56ad538345ce6f4e1c95c",
                 "nam_store_emmc.s": "45f167721f910fcafbe2b333a5fc29642c335bd4c7f3a0bcf36d29911723eee3",
                 "nam_afb.s": "d201236f421692e5213aa7a4d7401ad51918de240a6fdcbae1117f8174d654c9"}
SDRAM_EQU = re.compile(r"\.equ (SB|CAPBUF|TPLBUF|MRGBUF),")


def source_digest(body):
    kept = [ln for ln in body.replace("\r\n", "\n").splitlines(True) if not SDRAM_EQU.match(ln)]
    return hashlib.sha256("".join(kept).encode("ascii")).hexdigest()


@pytest.mark.parametrize("name", sorted(SOURCE_SHA256))
def test_module_sources_differ_only_in_sb(name):
    assert source_digest((M4 / name).read_bytes().decode("ascii")) == SOURCE_SHA256[name]


def test_source_digest_bites():
    """The digest forgives the four SDRAM .equ lines and nothing else: one more byte, a changed ordinary .equ or a
    changed SB_ offset line is a different digest."""
    name = "nam_afb.s"
    body = (M4 / name).read_bytes().decode("ascii")
    assert source_digest(".equ SB, 0x1\r\n.equ CAPBUF, 5\r\n" + body) == SOURCE_SHA256[name]
    assert source_digest(body + "@ x\r\n") != SOURCE_SHA256[name]
    assert source_digest(body.replace(".equ SB_GEN, 0x4C", ".equ SB_GEN, 0x4D", 1)) != SOURCE_SHA256[name]
    assert source_digest(body.replace(".equ CAP_FULL, 0x400000", ".equ CAP_FULL, 0x400004", 1)) != SOURCE_SHA256[name]


# ---- what a switch of SDRAM_USE must also change: the map's rows and the committed binaries ----

def map_row_problems(rows, sb):
    """[text] for each of FN's in-use SDRAM rows of the map (nam-store-sdram and its parts) that does not sit at the layout
    from `sb` (nam_store / nam_afb: the state block, the store, the staging, AFB's three buffers), and for the fallback
    row if it is not the fallback range's block."""
    ns, na = nam_store, nam_afb
    want = {"nam-store-sdram": (sb, sb + ns.FN_SPAN), "nam-store-sdram-sb": (sb, sb + ns.SB_LEN),
            "nam-store-sdram-store": (sb + 0x1000, sb + 0x2000), "nam-store-sdram-staging": (sb + 0x2000, sb + 0xE000),
            "nam-store-sdram-afb-capture": (sb + 0xE000, sb + 0x1A000),
            "nam-store-sdram-afb-template": (sb + 0x1A000, sb + 0x28000),
            "nam-store-sdram-afb-merge": (sb + 0x28000, sb + ns.TITLE_OFF),
            "nam-store-sdram-title": (sb + ns.TITLE_OFF, sb + ns.FN_SPAN)}
    out = [f"{k}: no row" for k in want if k not in rows]
    out += [f"{k}: {rows[k]['start']}..{rows[k]['end']}, want {a:#x}..{b:#x}" for k, (a, b) in want.items()
            if k in rows and (int(rows[k]["start"], 16), int(rows[k]["end"], 16)) != (a, b)]
    fb = rows.get("nam-store-sdram-fallback")
    other = ns.SDRAM_FALLBACK[0] if sb == ns.SDRAM_TOP[0] else ns.SDRAM_TOP[0]
    if fb is None or (int(fb["start"], 16), int(fb["end"], 16)) != (other, other + ns.FN_SPAN):
        out.append(f"nam-store-sdram-fallback: {fb and (fb['start'], fb['end'])}, want the other range's {other:#x}..")
    assert (na.CAPBUF, na.TPLBUF, na.MRGBUF) == (ns.SB + 0xE000, ns.SB + 0x1A000, ns.SB + 0x28000)
    assert (ns.ST - ns.SB, ns.STAGING - ns.SB, ns.STAGING_END - ns.SB) == (0x1000, 0x2000, 0xE000)   # the rows' offsets above
    return out


def test_map_rows_start_at_sb():
    """The map's in-use SDRAM rows (FN's block and its parts) start at nam_store.SB and follow its layout, and the
    alternative row is the range SB is not in, so a switch of SDRAM_USE that leaves the map describing the other range
    fails here (and the docs, which are generated from it, name SB). The checker bites: it flags the other base."""
    rows = {r["id"]: r for r in fm.load()["regions"]}
    assert map_row_problems(rows, nam_store.SB) == []
    other = nam_store.SDRAM_FALLBACK[0] if nam_store.SB == nam_store.SDRAM_TOP[0] else nam_store.SDRAM_TOP[0]
    assert len(map_row_problems(rows, other)) >= 8
    md = text(ROOT / "helix-floor/docs/FIRMWARE_MAP.md")
    assert f"0x{nam_store.SB:08x}" in md and f"0x{nam_store.SB + nam_store.FN_SPAN:08x}" in md


# The committed binaries' words that name the top of SDRAM (aligned words from 0x29900000, the range the boot memory test
# left written and Look A's meter, pictures and graphic EQ use): all of them in FN's block, as many per module as the
# build has pool words (the three bins are reassembled with the one base: a bin left from the other range or from a
# base before a move has none or other ones, with or without zig).
POOL_FROM = 0x29900000
POOL_WORDS = {"nam_store_cmd.bin": 34, "nam_store_emmc.bin": 44, "nam_afb.bin": 4,
              "nam_title.bin": 1,                                    # of them holding SB: 4 / 3 / 1 / 0 (the title: TITLE)
              "nam_store_cmd_lite.bin": 38, "nam_store_emmc_lite.bin": 44,     # NAM_STORE_LITE's (+ SESS for S_KIND)
              "nam_afb_lite.bin": 19,           # (+ LBUF, STAGING, SESS_KIND, TITLE, VT and the version reads; three pools)
              "nam_afb_host.bin": 15, "nam_afb_host_debug.bin": 15,   # the feed host: SB, LBUF, CAPBUF, STAGING, SESS_KIND, TITLE, VT, the version reads
              "nam_title_lite.bin": 1}
SB_WORDS = {"nam_store_cmd.bin": 4, "nam_store_emmc.bin": 3, "nam_afb.bin": 1, "nam_title.bin": 0,
            "nam_store_cmd_lite.bin": 5, "nam_store_emmc_lite.bin": 3, "nam_afb_lite.bin": 1,
            "nam_afb_host.bin": 1, "nam_afb_host_debug.bin": 1,
            "nam_title_lite.bin": 0}


def sdram_words(data):
    return [w for w in struct.unpack("<%dI" % (len(data) // 4), data[:len(data) // 4 * 4]) if POOL_FROM <= w < CHIP_END]


@pytest.mark.parametrize("name", sorted(POOL_WORDS))
def test_committed_bins_name_the_block(name):
    words = sdram_words((M4 / name).read_bytes())
    lo, hi = nam_store.SB, nam_store.SB + nam_store.FN_SPAN
    assert all(lo <= w < hi for w in words), [hex(w) for w in words if not lo <= w < hi]
    assert (len(words), words.count(lo)) == (POOL_WORDS[name], SB_WORDS[name])


def test_pool_check_bites():
    """sdram_words sees a bin built for the other range, or for the base before the move."""
    data = (M4 / "nam_afb.bin").read_bytes()
    stale = bytearray(data)
    for k in range(0, len(stale) - 3, 4):
        w = struct.unpack_from("<I", stale, k)[0]
        if nam_store.SB <= w < nam_store.SB + nam_store.FN_SPAN:
            struct.pack_into("<I", stale, k, w - nam_store.SB + 0x29C00000)
    got = sdram_words(bytes(stale))
    assert len(got) == POOL_WORDS["nam_afb.bin"] and not all(nam_store.SB <= w < nam_store.SB + nam_store.FN_SPAN for w in got)
