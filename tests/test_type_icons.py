"""The NAM blocks' preset ids (floor_emmc_art.NAM_PIDS) in the stores the tools write: no picture in the picture store's maps
(set A and set B) or the icon store's, so every NAM block shows the picture of its capture from the one capture table
(and the stock frame without one), never HX Edit's I/O sprites. A capture slot with no picture holds 0xffff in both
tables. The editor file's nam.type_pictures is ignored. (The firmware's reading: helix-floor/floor/test_block_icons.py.)
No Floor, no HX Edit: the catalog is a small stand-in."""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FLOOR = ROOT / "helix-floor/floor"
sys.path[:0] = [str(FLOOR / "auto"), str(FLOOR)]
PIL = pytest.importorskip("PIL")
pytest.importorskip("msgpack")                  # (floor_emmc_art -> floor_manifest)
from PIL import Image  # noqa: E402

import floor_emmc_art as fea  # noqa: E402
import store_input  # noqa: E402

N = 833
NAM = (380, 383, 516, 517, 572, 768)
COLOURS = {"icons_io.png": (40, 200, 240), "icons_amp.png": (200, 120, 40)}


@pytest.fixture
def catalog(monkeypatch, tmp_path):
    """HX Edit's catalog, small: picture 0 an I/O sprite (which it gives 383, 516 and 517), picture 1 an amp (preset 3)."""
    import art_map
    monkeypatch.setattr(art_map, "build", lambda res=None: {"symbols": ["x"] * N, "pictures": list(COLOURS),
                                                            "ids": {383: 0, 516: 0, 517: 0, 3: 1}, "missing": [], "kinds": {}})
    monkeypatch.setattr(art_map, "open_picture", lambda rel, res=None: Image.new("RGB", (64, 64), COLOURS[rel]))
    monkeypatch.setattr(fea, "STORE_INPUT", None)
    cap = tmp_path / "capture.png"
    Image.new("RGB", (64, 64), (250, 250, 250)).save(cap)
    return tmp_path, str(cap)


def test_the_one_list():
    assert fea.NAM_PIDS == NAM


def test_picture_store_has_no_picture_at_the_nam_ids(catalog):
    _, cap = catalog
    hdr, pics, spp, _ = fea.build(8, nam=([cap], {1: 0}))
    mp = struct.unpack_from(f"<{N}H", hdr, 24)
    assert [mp[pid] for pid in NAM] == [0xFFFF] * 6 and mp[3] == 1, "no I/O arrows; the other models as HX Edit's"
    assert struct.unpack_from("<H", hdr, 6)[0] == 3 == len(pics), "HX Edit's 2 pictures + the capture picture"
    assert struct.unpack_from("<H", hdr, 1784)[0] == 381, "the NAM marker: the first of nam.preset_ids (380) + 1"
    tab = struct.unpack_from("<128H", hdr, 1792)
    assert tab[0] == 2 and set(tab[1:]) == {0xFFFF}


def test_both_sets_as_a_send_writes_them(catalog, monkeypatch):
    """floor_look.py send: scenes, cutout, a theme pack (set B): no picture at the NAM ids in either map."""
    import bg_store
    tmp, cap = catalog
    monkeypatch.setattr(bg_store, "categories", lambda: ({}, [None] * N))
    Image.new("RGB", (800, 480), (10, 20, 30)).save(tmp / "studio.png")
    assign = {"scenes": ["studio"], "default": "studio", "category": {}, "preset": {}, "stored": {}}
    hdr, pics, spp, bgs = fea.build(16, str(tmp), assign, dict(assign), cutout=True, nam=([cap], {1: 0}))
    for at in (24, bg_store.SETB_MAP):
        mp = struct.unpack_from(f"<{N}H", hdr, at)
        assert [mp[pid] for pid in NAM] == [0xFFFF] * 6 and mp[3] != 0xFFFF, at


def test_icon_store_has_no_picture_at_the_nam_ids(catalog):
    """The icon map holds ICON_NAM_NONE (0xfffe: no picture, past every count; Look A reads 0xffff as a block the picture
    module does not draw). A capture slot with no icon of its own holds 0xffff (no picture filled in from the map)."""
    _, cap = catalog
    ihdr, _, _ = fea.icons_build(4, nam=([cap], {3: 0}))
    imp = struct.unpack_from(f"<{N}H", ihdr, 144)
    assert [imp[pid] for pid in NAM] == [fea.ICON_NAM_NONE] * 6 == [0xFFFE] * 6 and imp[3] == 1, "Look A: drawn by the module"
    assert struct.unpack_from("<H", ihdr, 1912)[0] == 380
    tab = struct.unpack_from("<128H", ihdr, 1920)
    assert tab[2] == 2 and tab.count(0xFFFF) == 127


def test_type_pictures_are_ignored(catalog):
    """An older editor's nam.type_pictures: accepted whatever it holds, and the stores are as without it."""
    tmp, cap = catalog
    mine = tmp / "mine.png"
    Image.new("RGB", (64, 64), (10, 250, 10)).save(mine)
    want = fea.build(8, nam=([cap], {1: 0})), fea.icons_build(4, nam=([cap], {1: 0}))
    for tp in ({"383": str(mine), "768": None}, {"x": 5}, [1]):
        fea.STORE_INPUT = store_input.normalize({"format": 1, "nam": {"preset_ids": [380], "type_pictures": tp}})
        assert "type_pictures" not in fea.STORE_INPUT
        assert (fea.build(8, nam=([cap], {1: 0})), fea.icons_build(4, nam=([cap], {1: 0}))) == want
    assert store_input.CONTRACT == 10


def test_icon_store_kinds(catalog):
    """nam.kinds: the icon header's bytes 2176..2303, one a capture slot (left out: 0); none given: 0s, as before"""
    _, cap = catalog
    ihdr, _, _ = fea.icons_build(4, nam=([cap], {3: 0}), kinds={3: 1, 7: 2, 128: 4})
    assert ihdr[2176 + 2] == 1 and ihdr[2176 + 6] == 2 and ihdr[2176 + 127] == 4 and sum(ihdr[2176:2304]) == 7
    plain, _, _ = fea.icons_build(4, nam=([cap], {3: 0}))
    assert not any(plain[2176:2304]) and plain[:2176] == ihdr[:2176] and plain[2304:] == ihdr[2304:]
    fea.STORE_INPUT = store_input.normalize({"format": 1, "nam": {"preset_ids": [380], "kinds": {"3": 3}}})
    try:
        assert fea.icons_build(4, nam=([cap], {3: 0}))[0][2176 + 2] == 3, "the editor's file's kinds"
    finally:
        fea.STORE_INPUT = None


def test_clear_nam_map():
    blob = struct.pack("<4H", 1, 2, 3, 4) + struct.pack(f"<{N}H", *range(N))
    out = fea.clear_nam_map(blob, 8, N)
    mp = struct.unpack_from(f"<{N}H", out, 8)
    assert out[:8] == blob[:8] and all(mp[k] == (0xFFFF if k in NAM else k) for k in range(N))
    short = fea.clear_nam_map(blob, 8, 500)
    smp = struct.unpack_from(f"<{N}H", short, 8)
    assert [smp[k] for k in NAM] == [0xFFFF, 0xFFFF, 516, 517, 572, 768], "only the ids below the header's count"
    assert fea.clear_nam_map(out, 8, N) == out, "idempotent"
