"""The page's NAM Full image (SMNLFIV) on whole screens (look_interface_emu.py): with every setting off it draws what the stock
firmware draws, pixel for pixel, but the Global Settings grid (its Unbound card) and a stock drawing fault put right (test_the_list_after_a_splits); each setting, on, changes a screen and, off
again, leaves nothing behind. Look A is the picture it was before (LOOK_BEFORE_HXF).

  python -m pytest -n 6 test_interface.py       the environment is in look_interface_emu.py"""
import functools
import os

import pytest

pytest.importorskip("unicorn")
import look_interface_emu as L  # noqa: E402

L.have()
import browse_emu as be  # noqa: E402
import look_panel_live as pl  # noqa: E402
import settings as S  # noqa: E402
import title_row  # noqa: E402

# the screens the stock firmware has too (the others need NAM blocks)
STOCK_SCREENS = ("home", "focus", "models", "ends", "presets", "name entry")
GRID_ROWS = range(100, 300)             # Global Settings' cards: Unbound is one more, four a row


def same(name, now, want):
    if now != want:
        L.shot(name, now, want)
    assert L.difference(now, want) is None, name


@functools.lru_cache(None)
def frames(kind, screen, grid=1):
    return L.SCREENS[screen](L.rig(kind, grid))


@pytest.mark.parametrize("screen", STOCK_SCREENS)
def test_everything_off_is_the_stock(screen):
    got, want = frames("off", screen), frames("stock", screen)
    assert list(got) == list(want)
    for step in got:
        same(f"off - {screen} {step}", got[step], want[step])


# setting -> (its value on, a screen it changes); off is L.OFF's
ON = {"dsp_meter.blocks": (0, "home"), "dsp_meter.paths": (1, "home"), "pictures.blocks": (1, "home"),
      "pictures.focus_view": (1, "focus")}


def busy(v):
    """The DSP model the meters read with something in it: L.costs()'s, every block costs 12.5 %."""
    model, node = 0x29D00000, 0x29D20000
    for k in range(32):
        v.put(model + 0x54 * k + 0x14, k)
        v.mu.mem_write(node + 0x100 * k + 5, b"\1")
        v.put(node + 0x100 * k + 0x44, 1250)
    return v


@pytest.mark.parametrize("setting", ON)
def test_a_setting_on_and_off_again(setting):
    value, screen = ON[setting]
    stock, v = busy(L.rig("stock")), busy(L.rig("off"))
    try:
        want = L.SCREENS[screen](stock)
        for step, now in L.SCREENS[screen](v).items():
            same(f"off - {setting} {step}", now, want[step])
        v.setting(setting, value)
        on = L.SCREENS[screen](v)
        assert any(on[step] != want[step] for step in want), "on: it changes nothing here"
        L.SCREENS["presets"](v)
        v.setting(setting, L.OFF[setting])
        for step, now in L.SCREENS[screen](v).items():
            same(f"off again - {setting} {step}", now, want[step])
    finally:
        stock.costs()
        v.costs()


@functools.lru_cache(None)
def as_before(screen, grid):
    """Look A with the model names the image before has in its tables. A build with both sets (N) starts with Line 6's: against
    an image from before N, the real ones are written into this image's memory as Model Names at Real has them
    (test_names_screens.py)."""
    import model_names as M
    import metro_emu as me
    path = L.path_of("look")
    keep = me.base(path)
    both_sets = lambda memory: memory[0x28000000][M.HOME - 0x28000000:][:4] == M.MAGIC.to_bytes(4, "little")
    if both_sets(keep) == both_sets(me.base(L.path_of("before"))):
        return frames("look", screen, grid)
    assert both_sets(keep), "the image before has both sets of names, this one has not"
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


# (no "models" after "ends": test_the_list_after_a_splits)
WALK = ("presets", "home", "models", "presets", "name entry", "models", "focus", "ends", "home")


def test_nothing_is_left_behind():
    """Everything off, one screen after the other, each closed by going on to the next"""
    (a, b) = ([L.SCREENS[screen](v) for v in [L.rig(kind)] for screen in WALK] for kind in ("off", "stock"))
    for n, (got, want) in enumerate(zip(a, b)):
        for step in got:
            same(f"walk {n} {WALK[n]} {step}", got[step], want[step])


def test_the_list_after_a_splits():
    """The one place where everything off is not the stock's picture: a block's model list opened after a split's. The stock
    blacks out its second column (the split's divider was there); this image has the list as it opens at first, with every
    setting (browse_picker.c's br_pick_layout, test_browse_columns.py)."""
    first = frames("stock", "models")["open"]
    for kind in ("off", "stock"):
        v = L.rig(kind)
        L.SCREENS["ends"](v)
        got = L.SCREENS["models"](v)["open"]
        if kind == "off":
            same("after a split's list", got, first)
        else:
            assert L.difference(got, first) == (1538, 267, 28, 312, 119), "the stock's fault"


def test_the_amp_folder_at_default():
    """The captures by their names in the stock's own list, before the block types; none of Look A's drawing round it."""
    v = L.rig("default")
    L.folder(v)
    names = [t for t in dict.fromkeys(v.texts) if t in L.CAPTURES.values() or t.startswith("NAM ")]
    assert names[:len(L.CAPTURES)] == list(L.CAPTURES.values()) and len(names) > len(L.CAPTURES)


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
    """Everything off: every label and value of the stock's pages, and the picture but for the grid of cards; the pages more are
    Unbound's own."""
    got, want = (L.settings_pages(L.rig(kind)) for kind in ("off", "stock"))
    assert len(want) == 11 and not want.keys() - got.keys(), want.keys() - got.keys()
    for place, (texts, picture) in want.items():
        assert [t for t in got[place][0] if t != "Unbound"] == texts, place
        same("settings " + "".join(c for c in str(place) if c.isalnum() or c == " "),
             without_grid(got[place][1]), without_grid(picture))
    extra = {k[0] for k in got.keys() - want.keys()}
    assert len(extra) >= 9 and all(t.startswith("Unbound: ") for t in extra), extra


def without_grid(picture):
    at, to = GRID_ROWS.start * 1600, GRID_ROWS.stop * 1600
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
