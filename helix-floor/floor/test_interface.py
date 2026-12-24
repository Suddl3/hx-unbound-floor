"""Interface = Default and Look A on whole screens (look_interface_emu.py): Default is the picture of the same mix without Look A, but for
what is listed here (OTHER); Look A is the picture it was before (LOOK_BEFORE_HXF).

  python -m pytest -n 6 test_interface.py       the environment is in look_interface_emu.py"""
import functools
import os
import struct

import pytest

pytest.importorskip("unicorn")
import look_interface_emu as L  # noqa: E402

L.have()
import browse_emu as be  # noqa: E402
import look_panel_live as pl  # noqa: E402
import settings as S  # noqa: E402
import title_row  # noqa: E402

# screens where Default is not the mix without Look A: why
OTHER = {"folder": "the amp list is in builds with Look A only: the captures of the store before the block types"}
UNBOUND_ONLY = {"Unbound: NAM Knobs": "the Version knob, and so its lock's page, is in builds with Look A only",
                "Unbound: Interface (restart to apply)": "the setting itself",
                "Unbound: Look A": "only used by Look A, and there when it is switched on again"}
MARKER_ROW = range(350, 352)            # Unbound has more pages for these, so its page marker has another width and place


def same(name, now, want):
    if now != want:
        L.shot(name, now, want)
    assert L.difference(now, want) is None, name


@functools.lru_cache(None)
def frames(kind, screen, grid=1):
    return L.SCREENS[screen](L.rig(kind, grid))


@pytest.mark.parametrize("screen", [s for s in L.SCREENS if s not in OTHER])
def test_default_is_the_mix_without_look_a(screen):
    got, want = frames("default", screen), frames("plain", screen)
    assert list(got) == list(want)
    for step in got:
        same(f"default - {screen} {step}", got[step], want[step])


@functools.lru_cache(None)
def as_before(screen, grid):
    """Look A with the model names the image before had in its tables: in a build with both sets (N) the real ones, written
    into this image's memory as Model Names at Real has them (test_names_screens.py)."""
    import model_names as M
    import metro_emu as me
    path = L.path_of("look")
    keep = me.base(path)
    if keep[0x28000000][M.HOME - 0x28000000:][:4] != M.MAGIC.to_bytes(4, "little"):
        return frames("look", screen, grid)
    import test_names_screens as N
    try:
        me._BASE[path] = N.written(keep, True)
        L.ready.cache_clear()
        return L.SCREENS[screen](L.rig("look", grid))
    finally:
        me._BASE[path] = keep
        L.ready.cache_clear()


@pytest.mark.parametrize("grid", [1, 0], ids=["grid", "list"])
@pytest.mark.parametrize("screen", L.SCREENS)
def test_look_a_is_as_before(screen, grid):
    if not os.environ.get("LOOK_BEFORE_HXF"):
        pytest.skip("LOOK_BEFORE_HXF: the mix with Look A as built before")
    if not grid and screen not in ("models", "ends", "folder", "favorites"):
        pytest.skip("the model list's own setting")
    got, want = as_before(screen, grid), frames("before", screen, grid)
    for step in want:
        same(f"look - {screen} {step}", got[step], want[step])


def test_the_two_are_not_the_same():
    """(the comparison sees Look A)"""
    for screen in ("home", "models", "presets", "settings", "name entry"):
        assert all(p != frames("default", screen)[step] for step, p in frames("look", screen).items()), screen


WALK = ("presets", "home", "settings", "home", "models", "presets", "name entry", "settings", "focus", "home")


def test_nothing_is_left_behind():
    """Default, one screen after the other, each closed by going on to the next"""
    (a, b) = ([L.SCREENS[screen](v) for v in [L.rig(kind)] for screen in WALK] for kind in ("default", "plain"))
    for n, (got, want) in enumerate(zip(a, b)):
        for step in got:
            same(f"walk {n} {WALK[n]} {step}", got[step], want[step])


def test_the_amp_folder_at_default():
    """The captures by their names in the stock's own list, before the block types; none of Look A's drawing round it."""
    v = L.rig("default")
    got = L.folder(v)
    names = [t for t in dict.fromkeys(v.texts) if t in L.CAPTURES.values() or t.startswith("NAM ")]
    assert names[:len(L.CAPTURES)] == list(L.CAPTURES.values()) and len(names) > len(L.CAPTURES)
    want = L.folder(L.rig("plain"))
    other = [(k % 800, k // 800) for k, (p, q) in enumerate(zip(L.dc.pixels(got["open"]), L.dc.pixels(want["open"]))) if p != q]
    assert other and all(x > 460 or y > 352 for x, y in other), "more than the third column and the name under the list"


@functools.lru_cache(None)
def picking():
    """test_amp_list_picker.py's rig (four Lite 16 captures) at Default"""
    import test_amp_list_picker as A

    class Default(A.P.Picking):
        def _boot_look_a(self):
            if L.fresh():
                L.rig("default")                        # (the layout the boot code is compiled for)
                for at, data in L.fresh_parts(L.path_of("default")):
                    self.mu.mem_write(at, data)
                self.mu.ctl_flush_tb()
            L.boot_default(self, super()._boot_look_a)
    return A, A.started(rig=Default)


@pytest.mark.parametrize("mode", ["now", "click", 1000])
@pytest.mark.parametrize("row, number", enumerate((3, 10, 12, 15)))
def test_the_folder_opens_on_the_blocks_capture(row, number, mode):
    """The stock's list too, whatever Browsing does (now: its Default, each step loads)."""
    A, r = picking()
    g, P = A.Rig(r.back_to_start()), A.P
    r.set("now", 3000)
    r.assign(1, 12, 2, 0)
    r.open(1).tick(3)
    for _ in range(8):
        r.press(P.UP)
    r.press(P.DOWN)
    r.press(P.UP)
    for _ in range(row):
        r.press(P.DOWN)
    r.tick(3)
    assert A.number(g) == number
    r.press(P.JOY_PRESS)
    r.tick(3)
    r.set(mode, 3000)
    r.open(1).tick(3)
    assert r.cursor() == (P.MODELS, (12, 2, row)) and A.number(g) == number


def test_global_settings_page_by_page():
    """Every label and value, and the picture; Unbound has the pages of UNBOUND_ONLY more."""
    got, want = (L.settings_pages(L.rig(kind)) for kind in ("default", "plain"))
    assert len(want) > 15
    extra = {k[0] for k in got.keys() - want.keys()}
    assert not want.keys() - got.keys() and extra <= set(UNBOUND_ONLY)
    assert "Unbound: Interface (restart to apply)" in extra or not L.switchable() or L.fresh(), "no page for the setting"
    for place, (texts, picture) in want.items():
        assert got[place][0] == texts, place
        now = got[place][1]
        if place[0].startswith("Unbound: "):
            now, picture = without_marker(now), without_marker(picture)
        same("settings " + "".join(c for c in str(place) if c.isalnum() or c == " "), now, picture)
    own = {k[0] for k, (t, _) in got.items() if "Model List\nView" in t or "Name Entry\nKeyboard" in t}
    assert own <= {"Unbound: Look A"}, "Look A's own settings"


def without_marker(picture):
    at, to = MARKER_ROW.start * 1600, MARKER_ROW.stop * 1600
    return picture[:at] + bytes(to - at) + picture[to:]


def test_no_pointer_of_look_a_is_in_place():
    """Default: what the boot code takes over is the image's own, the system's delay the stock's, also after every screen."""
    v = L.rig("default")
    for screen in ("presets", "settings", "models", "name entry"):
        L.SCREENS[screen](v)
    assert v.get(be.DELAY_SLOT) == be.DELAY_STOCK
    for slot, stock, _, _, _ in pl.PAINTS:
        assert v.get(slot) == stock, hex(slot)
    assert v.get(pl.PKEYS_SLOT) == pl.PKEYS_STOCK
    for name, (at, _) in L.lp.HOOKS.items():
        if at != title_row.STOCK_PAINT:                 # (the title row's: in every mix)
            assert v.read(at, 8) == bytes.fromhex(pl.STOCK[name]), name


@pytest.mark.parametrize("kind", ["look", "default"])
def test_preferences_page_2_is_the_stocks(kind):
    at, n = S.TABLES["Preferences"], 2 * 2 * S.PER_PAGE
    assert L.rig(kind).read(at, n) == me_stock(at, n)


def me_stock(at, n):
    import metro_emu
    return next(b[at - va:at - va + n] for va, b in metro_emu.segments(metro_emu.STOCK) if va <= at < va + len(b))


def test_the_boot_code_changes_only_the_delay():
    if not L.switchable():
        pytest.skip("the boot code does not know the setting yet")
    assert L.rig("default").after_boot == [be.DELAY_SLOT]
