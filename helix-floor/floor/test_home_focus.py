"""The home screen's chain and Focus View (m4/floor_dsp_meter.s, m4/focus_emmc.s and, with Look A, m4/look_header.c and
m4/look_panel.c) in an emulator: test_browse_draw_chain.py's screen, a built image painted by the firmware's own code, with
the modules as they are in m4 now put over the image's.

  python -m pytest test_home_focus.py

HX_FLOOR_HXF: the stock file. BROWSE_METER_HXF: a build with the DSP meter and block pictures, without Look A.
BROWSE_IMAGE_HXF: a build with Look A. Each look is skipped without its file. BROWSE_SHOTS=folder writes PNGs."""
import functools
import json
import os
import re
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

import block_look
import browse_emu as be
import dsp_meter
import focus_emmc
import io_art
import look_header
import look_panel
import path_note
import test_browse_draw_chain as dc
from test_browse_draw_chain import AMP, BLOCKS, DIST, FRAMES, HOME, LAYOUT, SIZE, changed, focus, pixels, shot

HOME_KEY, MENU_KEY, ACTION_KEY = 2, 1, 5
KNOB_LAYER, PANEL_MODE = 0x281737D8, 0x281852B4         # the home screen's knob panel: bit 0 shown; its mode
DSP_MODEL, MODEL, NODES, NODE = 0x284E5758, 0x29D00000, 0x29D10000, 0x29D20000     # a DSP model of our own, in free memory
CFG = 1712                                              # the meter module's settings bytes (+2 Focus View)
DOWN, SELECT, ASK = 9, 0x281043EC, 0x2808A060            # the selection setter; the render task's request (view, layer)
LOOKS = ("meter", "A")
LOOK_A = "nam_note_violet_browse"                       # the image's Look A parts (a full mix: look_panel.VARIANTS)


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
        mu.mem_write(io_art.HOME, io_art.blob())       # (it calls this one)
        call = bytes(mu.mem_read(at + site, 4))
        if call != block_look.FE_PICK_SITE[1]:          # per-block looks: its module stays where the build put it
            module = block_look.patched_focus(module, focus_emmc.decode_bl(at + site, call) - block_look.load()[1]["fe_pick"])
        mu.mem_write(at, focus_emmc.with_literals(module, self.meter + CFG, fill, ret))
        if self.get(be.DELAY_SLOT) == be.DELAY_STOCK:
            return
        near, far, manifest = look_panel.variant_paths(LOOK_A)
        word = int(json.load(open(manifest))["places"]["note_locked"], 16) - look_panel.FAR_VA
        far = bytearray(open(far, "rb").read())
        far[word:word + 4] = struct.pack("<I", json.load(open(self.path + ".fn6c.json"))["LOCK"]["locked"] | 1)
        for at, part in ((look_header.VA, open(look_header.BIN, "rb").read()), (look_panel.VA, open(near, "rb").read()),
                         (look_panel.FAR_VA, bytes(far))):
            mu.mem_write(at, part)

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


def say(s, value):
    """Focus View's setting written as by an editor, its notice, and the frames it asks for; -> the last."""
    s.setting("pictures.focus_view", value)
    s.mu.mem_write(be.NOTICE_BUF, struct.pack("<I2BHI", 0, 9, 0x19, 0, 62) + bytes(16))
    s.call(be.FAN_OUT, be.NOTICE_BUF, count=80_000_000)
    return finished(s)


def finished(s, most=4):
    """The frames that are asked for; -> the finished one."""
    out = None
    for _ in range(most):
        if out and not s.byte(dc.REQUESTS):
            break
        s.mu.mem_write(dc.REQUESTS, b"\0")
        out = s.render()
    return out


@pytest.fixture
def switched(home):
    yield home
    home.setting("pictures.focus_view", 1)
    home.render()


def test_home_with_the_setting_off_is_the_stocks(switched):
    """Never Focus View, and no key of the module's own; with the setting On again it is there."""
    s, seen = switched, []
    say(s, 0)
    s.tap(HOME_KEY)
    was = [s.render() for _ in range(3)][-1]
    hook = s.mu.hook_add(UC_HOOK_CODE, lambda uc, *a: seen.append(bytes(uc.mem_read(uc.reg_read(UC_ARM_REG_R0), 8))),
                         begin=dsp_meter.POST + 8, end=dsp_meter.POST + 8)
    s.mu.ctl_flush_tb()
    try:
        for _ in range(3):
            s.tap(HOME_KEY)
            now = [s.render() for _ in range(3)][-1]
            assert s.flag() == 0 and len(changed(now, was)) == 0
    finally:
        s.mu.hook_del(hook)
        s.mu.ctl_flush_tb()
    assert len(seen) == 6, "only the presses and releases themselves"
    say(s, 1)
    s.tap(HOME_KEY)
    assert s.flag() == 1


@pytest.mark.parametrize("where", ["a block", "an empty block", "the Action menu"])
def test_the_setting_goes_off_while_it_is_open(switched, where):
    """It closes with the next paint: the frame is as if it had never been open."""
    s, block = switched, 3 if where == "an empty block" else 2

    def at(on):
        if s.byte(PANEL_MODE):
            s.tap(HOME_KEY)
        s.setting("pictures.focus_view", 1)
        s.mu.mem_write(s.meter + CFG + 2, b"\0")
        s.grid(LAYOUT, BLOCKS, block)
        s.mu.mem_write(FRAMES, bytes(2 * SIZE))
        s.mu.mem_write(HOME + 0x5F, b"\1")
        s.refresh()
        settle = [s.render() for _ in range(3)][-1]
        if on:
            s.tap(HOME_KEY)
            assert s.flag() == 1
            settle = [s.render() for _ in range(3)][-1]
        if where == "the Action menu":
            s.tap(ACTION_KEY)
            settle = [s.render() for _ in range(3)][-1]
        return settle
    want, opened = chain_of(at(0)), at(1)
    if where == "a block":
        assert chain_of(opened) != want
    got = say(s, 0)
    assert s.flag() == 0 and s.byte(s.meter + CFG + 140) == 0
    late = 8 if s.look == "A" else 0            # (the path corners' last pixels, a paint later)
    assert sum(a != b for a, b in zip(chain_of(got), want)) <= late
    assert chain_of([s.render() for _ in range(3)][-1]) == want
    if where == "the Action menu":
        s.tap(HOME_KEY)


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


def chain_of(picture):
    """The paths' area."""
    return pixels(picture)[62 * dc.WIDE:300 * dc.WIDE]


def paints(s, n=3):
    return [chain_of(s.render()) for _ in range(n)]


def test_focus_view_on_an_empty_slot_shows_the_chain(home):
    """And the picture again on the next block."""
    home.grid(LAYOUT, BLOCKS, 3)
    empty = paints(home)[-1]
    home.grid(LAYOUT, BLOCKS, 2)
    focus(home, 1)
    home.refresh()
    scene = paints(home)[-1]
    assert not any(scene), "(no picture store here: the scene is black)"
    for _ in range(2):
        home.select(3)
        assert [p == empty for p in paints(home)] == [home.look != "A", home.look != "A", True]
        assert home.flag() == 1
        home.select(2)
        assert paints(home) == [scene] * 3


def test_action_in_focus_view_shows_the_chain(home):
    """While its menu is open, as with Focus View off, and the scene again after Home: each with the one paint the key asks
    for. (Look A smooths the 8 corner pixels of the split's curves a paint later, with Focus View off too.)"""
    asked = []
    hook = home.mu.hook_add(UC_HOOK_CODE, lambda uc, *a: asked.append(uc.reg_read(UC_ARM_REG_R0)), begin=ASK, end=ASK + 1)
    home.mu.ctl_flush_tb()

    def after(key, mode):
        asked.clear()
        home.tap(key)
        assert home.byte(PANEL_MODE) in mode and asked.count(1) == 1
        return paints(home)

    def walk(on):
        home.grid(LAYOUT, BLOCKS, 2)
        focus(home, on)
        home.refresh()
        out = [paints(home)[-1], after(ACTION_KEY, (1, 2))]
        assert home.flag() == on
        return out + [after(HOME_KEY, (0,))]
    try:
        off, on = walk(0), walk(1)
    finally:
        home.mu.hook_del(hook)
        home.mu.ctl_flush_tb()
    late = 8 if home.look == "A" else 0
    assert off[0] == off[2][-1] != off[1][-1] == on[1][-1]
    assert sum(a != b for a, b in zip(on[1][0], off[1][-1])) <= late
    assert not any(on[0]) and not any(any(p) for p in on[2])


@pytest.mark.parametrize("block, first, then", [(0, "guitar", "usb"), (20, "none", "mic"), (9, "outs", "xlr"), (29, "path", "digital")])
def test_an_input_s_or_output_s_drawing_is_whole_at_every_paint(home, monkeypatch, block, first, then):
    """No picture store here: on black. The drawing is mixed with what is under it, so each paint must start from an empty
    scene, in both frame buffers: the same picture at every paint, and nothing left of the one before."""
    from test_io_pictures import frame
    kinds = io_art.OUTPUTS if block % 10 == 9 else io_art.INPUTS
    monkeypatch.setattr(home, "ends", {block: 181 if block % 10 == 9 else 147 + block // 20}, raising=False)
    monkeypatch.setattr(home, "chosen", 1, raising=False)
    centre = 177 if home.look == "A" else 196
    want = {k: chain_of(frame(k, 0, centre)) for k in (first, then)}
    home.grid(LAYOUT, BLOCKS, block)
    focus(home, 1)
    home.refresh()
    for kind in (first, then, first):
        home.chosen = kinds.index(kind)
        assert [p == want[kind] for p in paints(home, 4)] == [True] * 4, kind


IO_PICTURES, SET_PICTURE = 0x280D794C, 0x2808E604
ENDS = {0: 0x9E4, 9: 0xB14, 20: 0xA7C, 29: 0xBAC, 30 | 256: 0xAC8, 39 | 256: 0xBF8}     # LAYOUT's inputs and outputs: their pictures


def test_look_a_outlines_only_the_selected_input_or_output(home):
    """Whatever the stock's picture: its lit ones are for the selection and, on an output, for signal."""
    if home.look != "A":
        pytest.skip("Look A only")
    ink, edge = look_colours("INK"), look_colours("EDGE")
    for chosen in (2, 3, 10, 19, *ENDS):
        home.select(chosen & 255, chosen >> 8)
        for lit in range(6):
            for at in ENDS.values():
                now = home.get(HOME + at)
                table = struct.unpack("<180I", home.mu.mem_read(IO_PICTURES, 720))
                home.call(SET_PICTURE, HOME + at, table[table.index(now) // 6 * 6 + lit])
            home.render()
            p = pixels(home.render())
            for end, at in ENDS.items():
                x, y = 28 if end % 256 % 10 == 0 else 772, home.get(HOME + at + 16)
                assert p[(y - 24) * dc.WIDE + x] == (ink if end == chosen else edge), (chosen, lit, end)


def look_colours(name):
    r, g, b = map(int, re.search(rf"#define {name} C555\((\d+), (\d+), (\d+)\)", open(look_header.SRC).read()).groups())
    return r >> 3 << 10 | g >> 3 << 5 | b >> 3


@pytest.mark.parametrize("layout, rows", [(LAYOUT, 2), (ONE_ROW, 1)])
def test_a_blocks_dsp_number_stands_clear_of_the_chain(home, layout, rows):
    """Every number is whole, on black pixels of the picture without numbers, whichever block is chosen, and goes without
    a trace. (The settings are not read here: dm_cfg's own bytes, its first.)"""
    grey = 0x6318
    read = bytes(home.mu.mem_read(home.meter + 0x24, 2))                # the setting's store
    kept = bytes(home.mu.mem_read(home.meter + CFG, 1))
    home.mu.mem_write(home.meter + 0x24, b"\x00\xbf")
    home.mu.ctl_flush_tb()
    try:
        for chosen in (1, 5, 8, 14, 21, 38):
            seen = {}
            for on in (0, 1, 0):
                home.mu.mem_write(home.meter + CFG, bytes([on]))
                home.grid(layout, BLOCKS, chosen)
                home.costs({k: 8800 for k in range(32)})                # "88": the most pixels
                home.render()
                seen.setdefault(on, []).append(pixels(home.render())[62 * dc.WIDE:340 * dc.WIDE])
            before, after = seen[0]
            assert before == after
            drawn = [k for k, (a, b) in enumerate(zip(before, seen[1][0])) if a != b]
            shown = [b for b in BLOCKS if rows == 2 or (b - 1) % 20 < 10]
            assert len(drawn) == len(shown) * 2 * 13 * 4, (chosen, len(drawn))
            assert all(before[k] == 0 and seen[1][0][k] == grey for k in drawn), chosen
    finally:
        home.mu.mem_write(home.meter + 0x24, read)
        home.mu.mem_write(home.meter + CFG, kept)
        home.mu.ctl_flush_tb()
        home.costs({})


def test_dsp_numbers_are_under_the_icons_before_any_split(home):
    """A one-row preset right after start-up: the hidden second rows have still the places the view began with, as the stock
    moves them with the first split."""
    read = bytes(home.mu.mem_read(home.meter + 0x24, 2))
    kept = bytes(home.mu.mem_read(home.meter + CFG, 1))
    second = [HOME + 0x64 + 0x4C * k + 0x10 for k in (*range(8, 16), *range(24, 32))]
    places = [home.get(at) for at in second]
    home.mu.mem_write(home.meter + 0x24, b"\x00\xbf")
    home.mu.ctl_flush_tb()
    try:
        home.grid(ONE_ROW, BLOCKS, 1)
        home.costs({k: 8800 for k in range(32)})
        seen = {}
        for on, start in ((0, 0), (1, 0), (1, 1)):
            for k, at in enumerate(second):
                home.put(at, (162 if k < 8 else 306) if start else places[k])
            home.mu.mem_write(home.meter + CFG, bytes([on]))
            home.render()
            seen[on, start] = pixels(home.render())
        assert seen[1, 1] == seen[1, 0] != seen[0, 0]
        rows = {k // dc.WIDE for k, (a, b) in enumerate(zip(seen[0, 0], seen[1, 1])) if a != b}
        icon = [home.get(HOME + 0x64 + 0x4C * k + 0x10) + 24 for k in (0, 16)]        # the first rows' icons end here
        assert rows == {y + 6 + j for y in icon for j in range(10)}, "6 px under them"
    finally:
        for at, y in zip(second, places):
            home.put(at, y)
        home.mu.mem_write(home.meter + 0x24, read)
        home.mu.mem_write(home.meter + CFG, kept)
        home.mu.ctl_flush_tb()
        home.costs({})


def started_a():
    """Look A as after a start: no split yet."""
    dc.have("A")
    s = Home("A", False)
    s.chain(be.PICKER_LAYOUT, 1)
    s._core()
    return s


SPLITS = [(split, merge) for split in (0, 2, 5) for merge in range(split + 1, 9)]


@pytest.mark.parametrize("first", ("one row", "split"))
def test_split_paths_are_drawn_as_with_the_stocks_own_lines(first):
    """Path 1, path 2 or both split, at every merge column: the paths' whole area, paint by paint, is that of a home view
    whose path 2 lines began where the stock's rows are mapped to (y 272, 31 high: over the panel's line). The stock sets
    their heights at a start only, so what they are then shows in every split after it."""
    s, want = started_a(), started_a()
    for k in (1, 3):                                                    # the two lower ones: rect y, h; its area twice
        w = HOME + 0x10A4 + 0x44 * k
        for at, v in ((8, 272), (0x10, 31), (0x20, 31), (0x28, 272), (0x30, 31), (0x38, 272)):
            want.put(w + at, v)
    grids = [(((0, None, None, 0, 0) if n == 2 else (1, *at, 0, 0), (0, None, None, 0, 0) if n == 1 else (1, *at, 0, 0)))
             for at in SPLITS[::-1] for n in (2, 3, 1)]
    if first == "one row":
        grids.insert(0, ONE_ROW)
    for layout in grids:
        for r in (s, want):
            r.grid(layout, BLOCKS, 1)
        for paint in range(2):
            a, b = chain_of(s.render()), chain_of(want.render())
            bad = [(k % dc.WIDE, 62 + k // dc.WIDE) for k, (p, q) in enumerate(zip(a, b)) if p != q]
            assert not bad, (layout, paint, len(bad), bad[:6])


def test_the_chain_leaves_the_panels_line_whole():
    """Look A's line over the parameters (y 300, 301), which nothing draws again with the chain: a preset loaded before any
    split, the first split and presets after it. Their paints clear path 2's hidden lines, at the places the view began with."""
    s = started_a()
    one, line = {1: AMP, 21: AMP}, struct.pack("<H", 0x2529) * (2 * dc.WIDE)
    grids = ((ONE_ROW, one, 1), (ONE_ROW, {}, 1), (ONE_ROW, one, 2), (LAYOUT, BLOCKS, 2), (ONE_ROW, {}, 1), (LAYOUT, BLOCKS, 21))
    for f in (0, 1):
        s.mu.mem_write(FRAMES + SIZE * f + 2 * dc.WIDE * 300, line)
    for n, g in enumerate(grids):
        s.grid(*g)
        for paint in range(2):
            now = s.render()[2 * dc.WIDE * 300:][:len(line)]
            holes = sorted({k // 2 % dc.WIDE for k in range(0, len(line), 2) if now[k:k + 2] != line[k:k + 2]})
            assert not holes, (n, paint, len(holes), holes[:8])


def test_the_dashed_line_goes_when_a_move_to_path_2_is_refused(home):
    """Action on an empty block, then joystick down: with a NAM Full on path 1 the selection setter does nothing for path 2.
    A paint has to be asked for (the menu's line goes with it), and once."""
    mu = home.mu
    home.grid(ONE_ROW, {1: AMP, 21: AMP}, 3)
    home.render()
    want = chain_of(home.render())
    asked = []

    def refuse(uc, at, size, _):
        if 20 <= uc.reg_read(UC_ARM_REG_R0) < 40:
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    hooks = [mu.hook_add(UC_HOOK_CODE, refuse, begin=SELECT, end=SELECT + 1),
             mu.hook_add(UC_HOOK_CODE, lambda uc, *a: asked.append(uc.reg_read(UC_ARM_REG_R0)), begin=ASK, end=ASK + 1)]
    mu.ctl_flush_tb()
    try:
        home.tap(ACTION_KEY)
        assert home.byte(PANEL_MODE) == 1 and chain_of(home.render()) != want
        asked.clear()
        home.tap(DOWN)
        assert home.byte(PANEL_MODE) == 0
        assert asked.count(1) == 1
        assert chain_of(home.render()) == want
        asked.clear()
        home.tap(DOWN)
        assert 1 not in asked
    finally:
        for h in hooks:
            mu.hook_del(h)
        mu.ctl_flush_tb()
        home.select(3)


# (position, + 256: row B's own, whose description is the split's or the merge's) -> the preset id, the drawing of its choice
DESCRIBED = {0: (147, "multi"), 20: (148, "multi"), 9: (181, "outs"), 29: (181, "outs"), 10: (257, None), 19: (151, None),
             10 | 256: (257, "multi"), 30 | 256: (257, "multi"), 19 | 256: (151, "outs"), 39 | 256: (151, "outs")}


@pytest.mark.parametrize("described", [True, False])
@pytest.mark.parametrize("chosen", list(DESCRIBED))
def test_focus_view_on_an_input_output_split_or_merge(home, chosen, described):
    """With its description the drawing of an input's or output's choice (Multi here), none of ours for the split and the merge.
    Without one, the whole chain as with Focus View off."""
    pid, kind = DESCRIBED[chosen]
    home.ends = {chosen & 255: pid} if described else {}

    def at(on):
        home.grid(LAYOUT, BLOCKS, 2)
        focus(home, on)
        home.refresh()
        paints(home)
        home.select(chosen & 255, chosen >> 8)
        return paints(home)[-1]
    try:
        off, on = at(0), at(1)
    finally:
        home.ends = {}
    assert any(off)
    if not described:
        assert on == off, sum(a != b for a, b in zip(on, off))
    else:
        from test_io_pictures import frame
        assert on == chain_of(frame(kind, 0, 177 if home.look == "A" else 196)), "(no picture store here: on black)"


@pytest.mark.parametrize("presses", (0, 1, 2))
def test_home_pressed_while_focus_view_paints_the_chain(home, monkeypatch, presses):
    """The paint of an empty slot has Focus View's flag off meanwhile: a press then counts as one with it on."""
    home.grid(LAYOUT, BLOCKS, 3)
    focus(home, 1)
    home.refresh()
    paints(home)
    at, seen = home.meter + path_note.body_at(), []

    def press(uc, *_):
        if not seen:
            seen.append(home.flag())
            kept = uc.context_save()
            with monkeypatch.context() as m:
                m.setattr(be.me, "SP", be.me.SP - 0x8000)               # the button task has its own stack
                for _ in range(presses):
                    home.post(1, HOME_KEY, 1)
                    home.post(1, HOME_KEY, 2)
            uc.context_restore(kept)
    hook = home.mu.hook_add(UC_HOOK_CODE, press, begin=at, end=at + 1)
    home.mu.ctl_flush_tb()
    try:
        home.refresh()
        home.render()
    finally:
        home.mu.hook_del(hook)
        home.mu.ctl_flush_tb()
    assert seen == [0]
    assert home.flag() == 1 - presses % 2
    home.refresh()
    paints(home)
    assert home.flag() == 1 - presses % 2


SELECTED = 0x281043E8                                   # the selected block's id: a paint asks it for Focus View's picture


@pytest.mark.parametrize("presses", (1, 2))
def test_home_pressed_just_before_focus_view_paints_the_chain(home, monkeypatch, presses):
    """A press while the paint of an empty slot looks which block is selected (its flag read, not lent yet) is not undone
    after it: at each of those looks."""
    own = [(home.meter, home.meter + CFG), (look_panel.FAR_VA, look_panel.FAR_VA + 0x10000)]
    looks = []

    def paint(nth):
        home.grid(LAYOUT, BLOCKS, 3)
        focus(home, 1)
        home.refresh()
        paints(home)
        looks.clear()

        def look(uc, *_):
            if not home.flag() or not any(a <= uc.reg_read(UC_ARM_REG_LR) < b for a, b in own):
                return
            looks.append(uc.reg_read(UC_ARM_REG_LR))
            if len(looks) - 1 != nth:
                return
            kept = uc.context_save()
            with monkeypatch.context() as m:
                m.setattr(be.me, "SP", be.me.SP - 0x8000)               # the button task has its own stack
                for _ in range(presses):
                    home.post(1, HOME_KEY, 1)
                    home.post(1, HOME_KEY, 2)
            uc.context_restore(kept)
        hook = home.mu.hook_add(UC_HOOK_CODE, look, begin=SELECTED, end=SELECTED + 1)
        home.mu.ctl_flush_tb()
        try:
            home.refresh()
            home.render()
        finally:
            home.mu.hook_del(hook)
            home.mu.ctl_flush_tb()
        return len(looks)
    count = paint(None)
    assert count and home.flag() == 1
    for nth in range(count):
        assert paint(nth) > nth
        assert home.flag() == 1 - presses % 2, nth
        home.refresh()
        paints(home)
        assert home.flag() == 1 - presses % 2, nth


TITLE_ICON, NOTICE_ICON = 0x281B899C, 0x281B8A08        # the title's icon and a notice's, in one place (+0x1d shown)
NOTICE, NOTICE_END, PANEL_INIT, PANEL_DRAW, PANEL_LAYER = 0x280CD194, 0x280CD240, 0x280CE260, 0x280ADCA8, 0x28185254


def test_a_notices_icon_stays_when_the_knobs_are_drawn_again(home):
    """The warning triangle in the title's place, whatever Look A had there; the block's own picture after the notice."""
    if home.look != "A":
        pytest.skip("Look A's title pictures")
    x, y, side = 8, 303, 38                             # m4/look_panel.c THUMB_X, THUMB_Y

    def icon():
        px = pixels(home.render(layer=1))
        return [px[800 * j + x:800 * j + x + side] for j in range(y, y + side)]

    def draw_panel():
        home.call(PANEL_DRAW, PANEL_LAYER, 1, count=100_000_000)
        return icon()
    home.grid(LAYOUT, BLOCKS, 2)
    home.call(PANEL_INIT, count=100_000_000)
    before = draw_panel()
    home.mu.mem_write(0x29D00C00, b"Snapshots 1-8 have no Lite 16\0")
    home.call(NOTICE, 0x29D00C00, 10000)
    try:
        shown = icon()
        assert home.byte(NOTICE_ICON + 0x1D) == 1 != home.byte(TITLE_ICON + 0x1D)
        assert any(map(any, shown)) and shown != before
        for _ in range(2):                              # (the other frame buffer's first paint, and one after it)
            assert icon() == shown
        assert draw_panel() == shown == icon()
    finally:
        home.call(NOTICE_END)
    assert icon() == before
