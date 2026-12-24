"""Block Pictures (pictures_settings.py) on whole screens (look_interface_emu.py), with Look A, at Default and in the mix
without Look A. Off is the picture of the same screen, at On, with a store that holds no picture of any model or capture:
every block has the frame and icon it has then, and NAM's blocks their types' drawings.

  python -m pytest -n 6 test_pictures_setting.py       the environment is in look_interface_emu.py"""
import functools
import re
import struct
from unittest import mock

import pytest

pytest.importorskip("unicorn")
import look_interface_emu as L  # noqa: E402

L.have()
import focus_emmc  # noqa: E402
import pictures_settings as P  # noqa: E402
import settings as S  # noqa: E402
import title_row  # noqa: E402

KEY, OFF, ON = "pictures.blocks", P.OFF, P.ON
STORE = 0x29A00000
MAP, NAM_MARKER, TABLE = STORE + 144, STORE + 1912, STORE + 1920
KINDS = ["look", "default", "plain"]
NONE, NAM_NONE = 0xFFFF, 0xFFFE         # the map's words: no picture, a NAM block type (floor_emmc_art.py)


def same(name, now, want):
    if now != want:
        L.shot(name, now, want)
    assert L.difference(now, want) is None, name


def store(v, photos):
    """Every model and capture has a picture, or none has."""
    n = v.get(STORE + 4) >> 16
    words = [0 if photos else NONE] * n
    for pid in title_row.WORDS:
        words[pid] = NAM_NONE
    words[title_row.ENGINE_PID] = NAM_NONE
    v.mu.mem_write(MAP, struct.pack(f"<{n}H", *words))
    v.mu.mem_write(NAM_MARKER, struct.pack("<H", title_row.AMP_IDS[0]))
    v.mu.mem_write(TABLE, struct.pack("<128H", *[0 if photos else NONE] * 128))


def steady(v):
    """The frame when more paints change nothing: Look A's dot on a block gets fuller with each paint of the same icon."""
    out = v.done()
    for _ in range(12):
        was, out = out, v.done()
        if out == was:
            return out
    raise AssertionError("never the same twice")


def no_dots(v, picture):
    """The frame without Look A's dots on the blocks (steady())."""
    out = bytearray(picture)
    for block in L.NAM_BLOCKS if v.kind == "look" else ():
        x, y = v.centre(block)
        for row in range(y - 20, y - 14):
            out[2 * (row * 800 + x - 20):2 * (row * 800 + x - 14)] = bytes(12)
    return bytes(out)


def started(kind, photos, value, grid=1):
    v = L.rig(kind, grid)
    store(v, photos)
    v.setting(KEY, value)
    return v


def nam(v):
    """NAM blocks and others: selected, bypassed, on two paths."""
    out = {}
    for name, start, off in (("lite", 1, ()), ("pedal", 3, ()), ("lite 16", 5, ()), ("full", 21, ()), ("stock amp", 8, ()),
                             ("off", 2, (1, 3, 8, 21)), ("off selected", 1, (1, 3)), ("stock off selected", 8, (8,))):
        L.chain(v, L.ONE_ROW, L.NAM_BLOCKS, start, L.NAM, off)
        out[name] = v.done()
    L.chain(v, L.dc.LAYOUT, {**L.NAM_BLOCKS, 14: L.dc.DELAY, 31: L.dc.MOD}, 14, L.NAM)
    out["two rows"] = v.done()
    return out


KEYS = L.keys


def folder(v):
    """Amp > NAM: the block types, then the captures' tab beside them, its first and its second."""
    steps = ("bar", L.UP), ("captures", L.LEFT), ("first", L.DOWN), ("second", L.RIGHT)
    with mock.patch.object(L, "keys", lambda v, *_: KEYS(v, *steps)):
        return L.folder(v)


SCREENS = {"home": L.home, "nam": nam, "panels": L.panels, "models": L.models, "folder": folder, "favorites": L.favorites,
           "focus": L.focus}
LISTS = ("models", "folder", "favorites")


@functools.lru_cache(None)
def frames(kind, screen, photos, value, grid=1):
    return SCREENS[screen](started(kind, photos, value, grid))


@pytest.mark.parametrize("grid", [1, 0], ids=["grid", "list"])
@pytest.mark.parametrize("screen", SCREENS)
@pytest.mark.parametrize("kind", KINDS)
def test_off_is_a_store_without_pictures(kind, screen, grid):
    if not grid and (kind != "look" or screen not in LISTS):
        pytest.skip("Look A's model list's own setting")
    got, want = frames(kind, screen, 1, OFF, grid), frames(kind, screen, 0, ON, grid)
    for step in want:
        same(f"pictures off - {kind} {screen} {step}", got[step], want[step])


@pytest.mark.parametrize("kind, screen", [(k, s) for k in KINDS for s in SCREENS if k == "look" or s not in LISTS])
def test_on_has_pictures(kind, screen):
    """(the comparison sees them)"""
    on, off = frames(kind, screen, 1, ON), frames(kind, screen, 1, OFF)
    assert any(on[step] != off[step] for step in on)


@pytest.mark.parametrize("kind", KINDS)
def test_nam_blocks_keep_their_types_drawing(kind):
    """The selected Lite's, the Pedal's, a Lite 16's and the Full's tiles hold NAM's colour, and not the same drawing."""
    v = started(kind, 1, OFF)
    L.chain(v, L.ONE_ROW, L.NAM_BLOCKS, 2, L.NAM)
    p = L.dc.pixels(v.done())
    r, g, b = (title_row.NAM_COLOUR >> s & 0xFF for s in (16, 8, 0))
    violet, seen = r * 29 // 232 << 10 | g * 29 // 232 << 5 | b * 29 // 232, set()
    for block in L.NAM:
        x, y = v.centre(block)
        art = tuple(p[(y - 15 + j) * 800 + x - 15 + i] == violet for j in range(26) for i in range(30))
        assert sum(art) > 40, block
        seen.add(art)
    assert len(seen) == len(L.NAM)


@pytest.mark.parametrize("kind", KINDS)
def test_on_off_on_leaves_nothing_behind(kind):
    for start, off in ((1, ()), (8, ()), (2, (1, 3, 8)), (1, (1, 8))):
        want = {}
        for value in (OFF, ON):
            v = started(kind, 1, value)
            L.chain(v, L.ONE_ROW, L.NAM_BLOCKS, start, L.NAM, off)
            want[value] = steady(v)
        assert want[ON] != want[OFF]
        for n, value in enumerate((OFF, ON, OFF, ON)):
            v.setting(KEY, value)
            same(f"pictures flip {n} - {kind} {start} {off}", steady(v), want[value])


@pytest.mark.parametrize("kind", KINDS)
def test_a_change_on_the_home_screen_shows_at_once(kind):
    v = started(kind, 1, ON)
    L.chain(v, L.ONE_ROW, L.NAM_BLOCKS, 1, L.NAM)
    v.done()
    v.settle()
    for value in (OFF, ON):
        v.setting(KEY, value)
        v.mu.mem_write(L.be.NOTICE_BUF, struct.pack("<I2BHI", 0, 9, 0x19, 0, P.PLACE.word) + bytes(16))
        v.call(L.be.FAN_OUT, L.be.NOTICE_BUF, count=40_000_000)
        assert any(v.asked()), "no paint was asked for"
        got = v.settle()
        same(f"pictures at once - {kind} {value}", no_dots(v, got), no_dots(v, v.done()))


@pytest.mark.parametrize("grid", [1, 0], ids=["grid", "list"])
def test_the_lists_after_a_change(grid):
    """The same list opened again: a row's picture is kept with its name."""
    def opened(screen, first, *then):
        v = started("look", 1, first, grid)
        out = SCREENS[screen](v)
        for value in then:
            v.press(L.HOME_KEY)
            v.done()
            v.setting(KEY, value)
            with mock.patch.object(L, "captures", lambda v: None):      # (the store's names are read)
                out = SCREENS[screen](v)
        return out

    for screen in LISTS:
        for value in (OFF, ON):
            got, want = opened(screen, ON, OFF, value), opened(screen, value, value, value)
            for step in want:
                same(f"pictures lists - {screen} {step} {value} {grid}", got[step], want[step])


@pytest.mark.parametrize("word", [0, 0xFFFFFFFF, 0x0800, S.PACK_WORD])
def test_a_word_that_was_never_set_is_on(word):
    v = started("look", 1, ON)
    L.chain(v, L.ONE_ROW, L.NAM_BLOCKS, 1, L.NAM)
    want = v.done()
    v.put(P.AT, word)
    same("pictures word", v.done(), want)


def test_focus_view_does_not_read_it():
    """Its picture code (fe_img to fe_hook's literals) does not call the check."""
    text = open(focus_emmc.SRC, encoding="utf-8").read()
    assert text.count("bl fe_off") == 1 and text.index("bl fe_off") < text.index("\nfe_img:")


def test_the_sources_have_its_numbers():
    read = lambda name: open(focus_emmc.HERE + "/m4/" + name, encoding="utf-8").read()
    for name in ("focus_emmc.s", "amp_list.s", "look_panel.c"):
        at = re.search(r"PICTURES_AT,? (0x[0-9a-fA-F]+)", read(name))
        assert int(at.group(1), 16) == P.AT, name
    for name in ("focus_emmc.s", "amp_list.s"):
        assert int(re.search(r"PICTURES_OFF, (\d+)", read(name)).group(1)) == P.OFF_IS and f"#{P.LSB}, #1" in read(name)
    off = S.PACK_WORD | (P.OFF ^ P.ON) << P.LSB
    assert f"{0xF8000000 | 1 << P.LSB:#x}u) == {off:#x}u" in read("look_panel.c")
