"""The home screen's chain and Focus View (m4/floor_dsp_meter.s, m4/focus_emmc.s and, with Look A, m4/look_header.c and
m4/look_panel.c) in an emulator: test_browse_draw_chain.py's screen, a built image painted by the firmware's own code, with
the modules as they are in m4 now put over the image's.

  python -m pytest test_home_focus.py

HX_FLOOR_HXF: the stock file. BROWSE_METER_HXF: a build with the DSP meter and block pictures, without Look A.
BROWSE_IMAGE_HXF: a build with Look A. Each look is skipped without its file. BROWSE_SHOTS=folder writes PNGs."""
import functools
import os
import struct

import pytest

import block_look
import browse_emu as be
import dsp_meter
import focus_emmc
import look_header
import look_panel
import test_browse_draw_chain as dc
from test_browse_draw_chain import AMP, BLOCKS, DIST, FRAMES, HOME, LAYOUT, SIZE, changed, focus, pixels, shot

HOME_KEY, MENU_KEY, ACTION_KEY = 2, 1, 5
KNOB_LAYER, PANEL_MODE = 0x281737D8, 0x281852B4         # the home screen's knob panel: bit 0 shown; its mode
DSP_MODEL, MODEL, NODES, NODE = 0x284E5758, 0x29D00000, 0x29D10000, 0x29D20000     # a DSP model of our own, in free memory
CFG = 1712                                              # the meter module's settings bytes (+2 Focus View)
LOOKS = ("meter", "A")


class Home(dc.Screen):
    """The image with this folder's modules, blocks on the chain and the knob panel's own handler (the Action key's)."""

    def _replace(self):
        self.meter = self.get(dsp_meter.PAINT_LIT) & ~1
        self.overlay()
        super()._replace()
        self.costs({})

    def overlay(self):
        mu, at = self.mu, focus_emmc.VA
        code, syms = dsp_meter.load()
        assert syms["dm_cfg"] == CFG
        sites, fill = focus_emmc.patches(self.meter, code)
        ret = focus_emmc.pre_ret(self.meter, code)
        code = bytearray(code)
        for off, b in sites.items():
            code[off:off + len(b)] = b
        mu.mem_write(self.meter, bytes(code))
        site = block_look.FE_PICK_SITE[0]
        module = focus_emmc.load()
        call = bytes(mu.mem_read(at + site, 4))
        if call != block_look.FE_PICK_SITE[1]:          # per-block looks: its module stays where the build put it
            module = block_look.patched_focus(module, focus_emmc.decode_bl(at + site, call) - block_look.load()[1]["fe_pick"])
        mu.mem_write(at, focus_emmc.with_literals(module, self.meter + CFG, fill, ret))

    def costs(self, blocks):
        """The DSP model's blocks: {the chain's slot (16 x path + column): cost in hundredths of a per cent}."""
        self.put(DSP_MODEL, MODEL)
        self.put(MODEL + 0x5060, NODES)
        for k in range(32):
            self.put(MODEL + 0x54 * k + 0x14, k if k in blocks else 0xFFFFFFFF)
            self.put(NODES + 4 * k + 0x24, NODE + 0x100 * k)
            self.mu.mem_write(NODE + 0x100 * k + 5, b"\1")
            self.put(NODE + 0x100 * k + 0x44, blocks.get(k, 0))

    def flag(self):
        return self.byte(self.meter + CFG + 2)

    def tap(self, key):
        self.key(key, 1)
        self.key(key, 2)


@functools.lru_cache(None)
def rig(look):
    s = Home(look, False)
    s.chain(be.PICKER_LAYOUT, 1)
    s._core()
    node = s.get(s.get(be.MAIN_NODE))
    s.call(be.INSPECTOR_INIT, be.LAYER_MAIN)
    s.put(node + 8, s.get(be.INSPECTOR_SHOW))
    s.show(0, 0)
    s.show(0, 1)
    return s


@pytest.fixture(params=LOOKS)
def home(request):
    dc.have(request.param)
    s = rig(request.param)
    s.look = request.param
    dc.fresh(s)
    return s


def test_home_flips_focus_view_on_the_plain_home_screen(home):
    for want in (1, 0, 1, 0):
        home.tap(HOME_KEY)
        assert (home.flag(), home.byte(KNOB_LAYER) & 1, home.byte(PANEL_MODE)) == (want, 1, 0)


@pytest.mark.parametrize("on", (0, 1))
def test_home_from_the_menu_only_closes_it(home, on):
    focus(home, on)
    home.tap(MENU_KEY)
    assert home.byte(be.LAYER_INDEX) == 2 and home.get(HOME) == 1, "the Menu is a layer over the home view"
    home.tap(HOME_KEY)
    assert home.flag() == on


@pytest.mark.parametrize("on", (0, 1))
def test_home_from_the_action_menu_only_closes_it(home, on):
    focus(home, on)
    home.tap(ACTION_KEY)
    assert home.byte(PANEL_MODE) in (1, 2) and home.get(HOME) == 1, "the Action menu is a mode of the home screen's panel"
    home.tap(HOME_KEY)
    assert (home.flag(), home.byte(PANEL_MODE)) == (on, 0)


def test_home_under_another_layer_or_mode_does_not_flip(home):
    """The assign pages and the Tempo screen: another layer than the knob panel's, or its assign mode, over the home view."""
    for at, value in ((KNOB_LAYER, 0), (PANEL_MODE, 3)):
        was = home.byte(at)
        home.mu.mem_write(at, bytes([value]))
        home.post(1, HOME_KEY, 1)
        assert home.flag() == 0, hex(at)
        home.mu.mem_write(at, bytes([was]))
        home.notices.clear()
        home.home()


ONE_ROW = ((0, None, None, 0, 0), (0, None, None, 0, 0))


def settled(s, *grid, **kw):
    """The finished frame of a chain drawn on black."""
    s.grid(*grid, **kw)
    s.mu.mem_write(FRAMES, bytes(2 * SIZE))
    s.mu.mem_write(HOME + 0x5F, b"\1")
    s.refresh()
    return [s.render() for _ in range(3)][-1]


@pytest.mark.parametrize("start", (1, 3, 6, 8, 23, 26))
def test_a_chain_of_another_height_has_whole_frames(home, start):
    """A preset with one row a path, a block selected there, then one with split paths, and back: each as drawn on black."""
    row = {p + k: AMP for p in (0, 20) for k in range(1, 9)}
    split = {**row, **{p + 10 + k: DIST for p in (0, 20) for k in range(1, 9)}}
    grids = ((ONE_ROW, row, start), (((1, 0, 8, 0, 0),) * 2, split, 5), (ONE_ROW, row, 2), (LAYOUT, BLOCKS, start))
    want = [settled(home, *g) for g in grids]
    settled(home, *grids[-1])
    for n, g in enumerate(grids):
        home.grid(*g)
        for paint in range(3):
            now = home.render()
            bad = changed(now, want[n])
            if home.look == "A" and paint < 2 and len(bad) <= 8:
                continue                                # (Look A greys the path corners' last pixels a paint later)
            assert not bad, (n, paint, len(bad), sorted(bad)[:3])
