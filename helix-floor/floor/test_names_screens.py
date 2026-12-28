"""Model Names on whole screens (look_interface_emu.py's rig on a mix with Look A, NAM Full and N): with Real every screen is
the one of an image whose tables hold the real names from the start, with Default the one of an image without the names'
module; a change while the unit runs shows at once in the block's title.

  python -m pytest -n 6 test_names_screens.py      HX_FLOOR_HXF: the stock file; BROWSE_IMAGE_HXF: the mix with Look A and
N, BROWSE_METER_HXF: any mix without Look A (look_interface_emu.have asks for it), each with its .json files beside it.
NAMES_OLD_REAL_HXF, NAMES_OLD_STOCK_HXF: the mix with and without N as built when N changed the names in the tables."""
import functools
import os
import struct

import pytest

pytest.importorskip("unicorn")
import look_interface_emu as L  # noqa: E402

L.have()
import browse_emu as be  # noqa: E402
import metro_emu as me  # noqa: E402
import model_names as M  # noqa: E402
import test_browse_draw_chain as dc  # noqa: E402

KEY = "names.models"
PATH = os.environ["BROWSE_IMAGE_HXF"]
STATE = M.HOME + M.HEAD_STATE
PANEL_REDRAW = 0x28185254 + 0x9C          # ticks until the knob panel draws itself anew (m4/names.c)
if me.base(PATH)[0x28000000][M.HOME - 0x28000000:][:4] != struct.pack("<I", M.MAGIC):
    pytest.skip("BROWSE_IMAGE_HXF has one set of names: no N", allow_module_level=True)


def written(memory, real):
    """The image's memory with the real names in the tables (the stock ones stay without `real`), by the pack."""
    memory = {b: bytearray(m) for b, m in memory.items()}

    def at(a):
        b = max(b for b in memory if b <= a)
        return memory[b], a - b

    def u32(a):
        return struct.unpack_from("<I", *at(a))[0]
    pack = {}
    for i in range(u32(M.HOME + M.HEAD_COUNT)):
        m, o = at(M.PACK + M.RECORD.size * i)
        r = M.RECORD.unpack_from(m, o)
        pack[r[0]] = r[1]
    import stage_main as sm
    m, o = at(sm.TAB2_CNT_INSN)
    tab, n = u32(sm.TAB2_BASE_PTR), sm.pa._decode_thumb_movw(bytes(m[o:o + 4]))[1]
    fields = [(tab + 44 * i, 0, 4, 16) for i in range(n)]
    for k in range(sm.pa.E0_BLIST_SLOTS):
        lst, n = u32(sm.BLIST_PTR_TAB + 4 * k), u32(sm.BLIST_CNT_TAB + 4 * k)
        fields += [(lst + 48 * i, 4, 14, 26) for i in range(n if lst else 0)]
    for row, index, name, size in fields if real else ():
        if u32(row + index) in pack:
            m, o = at(row + name)
            m[o:o + size] = pack[u32(row + index)].ljust(size, b"\0")
    return {b: bytes(m) for b, m in memory.items()}


def clear():
    """The rig's cache: the next rig is made from the image as it is now."""
    L.ready.cache_clear()


def boot(v):
    """App init's call of the settings' start (the rig has the settings): the names' module, as the image calls it."""
    v._at(M.SETTINGS_INIT, lambda u, *_: v._back(u))
    assert v.call(M.load()[1]["nm_boot"]) == 0


@functools.lru_cache(None)
def frames(how, screen, grid=1, lock=None):
    """how: "real" / "default" (chosen before the start), "to real" / "to default" (while it runs), "static real" /
    "static default" (the names in the tables, no module running), "old real" / "old default" (an older build). lock: Model Knob Lock, None: its default."""
    old = {"old real": "NAMES_OLD_REAL_HXF", "old default": "NAMES_OLD_STOCK_HXF"}.get(how)
    if old:
        if not os.environ.get(old):
            pytest.skip(f"set {old}")
        L.IMAGES["before"] = old
        clear()
        return L.SCREENS[screen](L.rig("before", grid))
    keep = me.base(PATH)
    try:
        if how == "static real":
            me._BASE[PATH] = written(keep, True)
        clear()
        first, setting = {"real": (1, 1), "default": (0, 0), "to real": (0, 1), "to default": (1, 0)}.get(how, (None, None))
        v = L.rig("look", grid)
        if lock is not None:
            v.setting("version_knob.lock", lock)
        if first is not None:
            v.setting(KEY, first)
            boot(v)
            assert v.get(STATE) == first
            if setting != first:
                v.setting(KEY, setting)
                v.tick()
            else:                                   # (the first screen was drawn before the names' start, on this rig)
                v.show(0, 0)
                v.show(0, 1)
            assert v.get(STATE) == setting
        return L.SCREENS[screen](v)
    finally:
        me._BASE[PATH] = keep


SCREENS = [s for s in L.SCREENS if s not in ("settings", "name entry")]


@pytest.mark.parametrize("name", ["real", "default"])
@pytest.mark.parametrize("way", ["", "to "])
@pytest.mark.parametrize("screen", SCREENS)
def test_screens(name, way, screen):
    got, want = frames(way + name, screen), frames("static " + name, screen)
    assert list(got) == list(want)
    for step in got:
        if got[step] != want[step]:
            L.shot(f"names - {way}{name} {screen} {step}", got[step], want[step])
        assert L.difference(got[step], want[step]) is None, step


@pytest.mark.parametrize("name", ["real", "default"])
@pytest.mark.parametrize("screen", SCREENS)
def test_the_same_as_the_older_builds(name, screen):
    got, want = frames(name, screen, lock=0), frames("old " + name, screen)    # (their Model knob starts unlocked)
    for step in want:
        if got[step] != want[step]:
            L.shot(f"names - older {name} {screen} {step}", got[step], want[step])
        assert L.difference(got[step], want[step]) is None, step


def test_the_comparison_sees_the_names():
    for screen in ("models", "home", "favorites"):
        assert any(frames("static real", screen)[k] != p for k, p in frames("static default", screen).items()), screen


def test_the_blocks_title_follows_at_once():
    """The home screen stays; the panel's own refresh draws the new title within a few ticks."""
    clear()
    v = L.rig("look")
    v.setting(KEY, 0)
    boot(v)
    v.grid(dc.LAYOUT, dc.BLOCKS, 2)
    v.show(0, 0)
    v.show(0, 1)
    default = v.done()
    v.setting(KEY, 1)
    v.tick(3)
    real = v.done()
    assert v.get(STATE) == 1 and real != default
    v.show(0, 0)
    v.show(0, 1)
    assert L.difference(v.done(), real) is None, "nothing left for a later refresh to change"
    v.setting(KEY, 0)
    v.tick(3)
    assert L.difference(v.done(), default) is None


def started(real=0):
    clear()
    v = L.rig("look")
    v.setting(KEY, real)
    boot(v)
    v.grid(dc.LAYOUT, dc.BLOCKS, 2)
    v.show(0, 0)
    v.show(0, 1)
    v.done()
    return v


@functools.lru_cache(None)
def always(real, where):
    """The home screen or the model list of a rig that had this set from its start; the list opened a second time, as in the
    test it is for (its rail of categories is drawn a little differently then, whatever the names)."""
    v = started(real)
    if where == "models":
        v.picker(1, (2, 0, 1))
        v.done()
        v.tick(3)
        v.done()
        v.press(L.HOME_KEY)
        v.done()
        v.tick(2)
        v.picker(1, (2, 0, 1))
    return v.done()


@pytest.mark.parametrize("real", [1, 0], ids=["to real", "to default"])
def test_changed_on_its_page(real):
    """Global Settings open, the setting turned, back home: the home screen has the new title."""
    v = started(1 - real)
    v.go(L.SETTINGS_VIEW, L.SETTINGS_LAYER)
    v.done()
    v.setting(KEY, real)
    v.tick()
    assert v.get(STATE) == real, "at once, in Global Settings"
    v.go(0, 1)
    assert L.difference(v.done(), always(real, "home")) is None


@pytest.mark.parametrize("real", [1, 0], ids=["to real", "to default"])
def test_changed_from_the_editor_while_the_model_list_is_open(real):
    """The open list stays as it is; the names change once it is closed, and it opens with the new ones and right pictures."""
    v = started(1 - real)
    v.picker(1, (2, 0, 1))
    open_ = v.done()
    v.setting(KEY, real)
    v.tick(3)
    assert v.get(STATE) == 1 - real and L.difference(v.done(), open_) is None
    v.press(L.HOME_KEY)
    v.done()
    v.tick(2)
    assert v.view() == 0 and v.get(STATE) == real
    v.picker(1, (2, 0, 1))
    now = v.done()
    assert now != open_ and L.difference(now, always(real, "models")) is None


def test_the_captures_in_the_amp_list_stay():
    """The amp list's own items (the captures and block types, made while the unit runs) are not written."""
    v = started()
    L.captures(v)
    n = v.get(L.al.FOLDER_PTR + 0x130)
    at = v.get(L.al.FOLDER_PTR)
    was = v.read(at, 48 * n)
    assert n > len(L.CAPTURES) and b"EVH 5150" in was
    for real in (1, 0):
        v.setting(KEY, real)
        v.tick()
        assert v.get(STATE) == real and v.read(at, 48 * n) == was


def assign_page(v, change):
    """The home screen's panel as an assign page (its mode and title set here, as in look_interface_emu.panels)."""
    title = L.ASSIGN_TITLES[0]
    v.mu.mem_write(L.PANEL_MODE, b"\3")
    v.mu.mem_write(title + 0x2A, b"\1")
    v.refresh()
    v.done()
    change()
    v.tick(3)
    on_it = v.done()
    v.mu.mem_write(title + 0x2A, b"\0")
    v.mu.mem_write(L.PANEL_MODE, b"\0")
    v.refresh()
    return on_it, v.done()


def another_layer(v, change):
    """Another layer than the block's knobs over the home view (Pedal Edit, the assign pages and the Tempo screen on the
    unit): the names wait."""
    v.mu.mem_write(be.LAYER_INDEX, b"\0")
    open_, state = v.done(), v.get(STATE)
    change()
    v.tick(3)
    assert v.get(STATE) == state and L.difference(v.done(), open_) is None, "nothing changes under it"
    v.mu.mem_write(be.LAYER_INDEX, b"\1")
    v.tick(2)
    v.show(0, 0)
    v.show(0, 1)
    return None, v.done()


def browsing_picker(v, change):
    """Browsing's picker, loading at a click, with a row previewed and not taken."""
    v.setting("browse.blocks", 1)
    v.picker(1, (2, 0, 1))
    v.press(L.DOWN)
    open_, state = v.done(), v.get(STATE)
    change()
    v.tick(3)
    assert v.get(STATE) == state and L.difference(v.done(), open_) is None, "the open list stays as it is"
    v.press(L.HOME_KEY)
    v.done()
    v.tick(2)
    assert v.view() == 0
    v.picker(1, (2, 0, 1))
    return None, v.done()


@pytest.mark.parametrize("real", [1, 0], ids=["to real", "to default"])
@pytest.mark.parametrize("where", [assign_page, another_layer, browsing_picker], ids=lambda f: f.__name__)
def test_changed_with_it_open(where, real):
    """The names change while it is open or right after it is left; then, and on it where it takes them at once, the screen
    is the one of a unit that had this set from its start."""
    w = started(real)
    # (the names' change asks the stock for the panel anew: asked for here too, so the two are drawn alike)
    want = where(w, lambda: where is assign_page and w.put(PANEL_REDRAW, 1))
    v = started(1 - real)
    got = where(v, lambda: v.setting(KEY, real))
    assert v.get(STATE) == real
    for name, g, w in zip(("on it", "after it"), got, want):
        if w is not None:
            if g != w:
                L.shot(f"names - {where.__name__} {name} to {real}", g, w)
            assert L.difference(g, w) is None, name
