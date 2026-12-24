"""Browsing settings on the screen as the firmware shows it: it paints only when a frame is asked for, and copies each finished
frame whole into the next one. Whatever a paint leaves out stays as the last frame had it, so after the last paint asked for, the
screen must be what painting all of it anew, from black, gives for the same state.

  python -m pytest -n 4 test_browse_copy.py     needs HX_FLOOR_HXF (the stock look), BROWSE_IMAGE_HXF (a build with Look A and
                                                without browsing settings: the module is put into it) and zig

Text is drawn as boxes, the blocks' pictures are made up (test_browse_draw.py, test_browse_draw_chain.py)."""
import copy
import functools
import os
import struct

import pytest

pytest.importorskip("unicorn")
import browse
import browse_emu as be
import look_panel as lp
import metro_emu as me
import test_browse_draw as draw
import test_browse_draw_chain as dc
import test_look_panel as tp
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R5,
                               UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_SP)

# the widgets' erase and paint routines -> where a widget (r2) has its redraw area, whose +0x24 says "draw it"
WIDGETS = {0x2808DE50: 0x2C, 0x2808DE84: 0x2C, 0x2808EA08: 0x18, 0x2808EA38: 0x18, 0x2808E4E0: 0x20, 0x2808E56C: 0x20}
# The grid's refill has asked the core for a path's split and join (two words on its stack). The core is not here and nothing
# fills them: they are what an empty preset has, none, and not what an earlier call left there.
JOINTS_READ = 0x280D1E1C
CLEAR = 0x2808A0E0
PANEL_WIDGETS = 0x280CE260                              # puts the lower panel's widgets in their places (app init's call)
LOAD, LOAD_BODY = 0x28104484, 0x28104488                # every preset load; past the hook that counts them
# Look A draws the corners of the chain's paths and of the lower panel over what is there, so these get a shade darker with every
# paint, with browsing settings or without (test_the_dots_are_look_as_own)
PATH_DOTS = {(65, 122), (65, 145), (225, 115), (226, 92), (573, 92), (574, 115), (735, 122), (735, 145)}
PANEL_DOTS = {(x, y) for x in (60, 61, 739, 740) for y in (300, 301)}
LOOKS = ("stock", "list", "grid")                       # grid, list: Look A, its model list as a grid or as a list


def image(look, feature):
    """The memory of the firmware with the module, its hooks and (Look A) the screen module with the highlights in place."""
    path = draw.needs("HX_FLOOR_HXF" if look == "stock" else "BROWSE_IMAGE_HXF")
    if not feature:
        return path
    name = path + " with browsing settings, for the copy"
    if name not in me._BASE:
        memory = {b: bytearray(v) for b, v in me.base(path).items()}
        patches = browse.patches()
        if look != "stock":
            code, far = draw.panel()
            patches += [(lp.VA, tp.CODE, code), (lp.FAR_VA, tp.FAR, far)]
        for at, stock, new in patches:
            b = max(b for b in memory if b <= at)
            assert stock is None or bytes(memory[b][at - b:at - b + 4]) == stock[:4], hex(at)
            memory[b][at - b:at - b + len(new)] = new
        me._BASE[name] = {b: bytes(v) for b, v in memory.items()}
    return name


class Screen(dc.Screen):
    text = draw.Screen.text

    def __init__(self, look, feature=True):
        self.look, self.feature, self.store, self.all = look, feature, dc.icons(), False
        self.placed = False
        be.Rig.__init__(self, image(look, feature))
        self.present = False
        if look != "stock":
            self.put(lp.PACK_AT, lp.word(grid=int(look == "grid")))
            self.call(be.PRESENT, dc.FRAMES, count=400_000_000)     # it puts the model list's rows where this layout has them
        self.frames, self.still = 0, b""

    def _replace(self):
        super()._replace()
        self._at(draw.MEASURE, lambda u, *_: self.measure(u))
        self._at(draw.DRAW_TEXT, lambda u, *_: self.letters(u))
        self._at(CLEAR, self.clear)
        self._at(LOAD_BODY, self._load_body)
        self._at(JOINTS_READ, lambda u, *_: u.mem_write(u.reg_read(UC_ARM_REG_SP) + 0x14, bytes(8)))
        for at, area in WIDGETS.items():
            self._at(at, lambda u, a, s, _, area=area: self.force(u, area))

    def home_wheel(self, *args, **kw):
        assert not self.placed, "once a rig: it adds the panel's listeners"
        self.call(PANEL_WIDGETS, count=40_000_000)
        self.placed = True
        super().home_wheel(*args, **kw)

    def _called(self, u, at, size, _):
        """A preset load goes on into the hook at its start, which counts it; _load_body then ends it."""
        if at != LOAD or not self.feature:
            return super()._called(u, at, size, _)
        self.pair = (u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1))
        if self.recording:
            self.calls.append(("preset_load", self.pair, u.reg_read(UC_ARM_REG_LR) & ~1))

    def _load_body(self, u, *_):
        """(its first two instructions undone: seven registers pushed, 0x1c bytes of room)"""
        self._loaded(*self.pair)
        sp = u.reg_read(UC_ARM_REG_SP) + 0x1C
        u.reg_write(UC_ARM_REG_SP, sp + 20)
        u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp + 16, 4))[0] | 1)

    def external_preset(self, setlist, preset):
        """A load from elsewhere through the firmware's entry point, as a footswitch or MIDI makes it."""
        was, self.recording = self.recording, False
        self.call(LOAD, setlist, preset)
        self.recording = was
        self.flush()

    def clear(self, u, *_):
        """The next frame made black (the firmware's is a DMA), as a view does before it is drawn whole."""
        u.mem_write(dc.FRAMES + dc.SIZE * self.get(dc.FRAME_NOW), bytes(dc.SIZE))
        self._back(u)

    def force(self, u, area):
        if self.all:
            node = self.get(u.reg_read(UC_ARM_REG_R2) + area)
            if node:
                u.mem_write(node + 0x24, b"\1")

    def measure(self, u):
        out, s, font = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3))
        u.mem_write(out, struct.pack("<2I", *draw.Screen.size(self.text(s), font & 0xFF)))
        self._back(u, 1)

    def letters(self, u):
        """A box a character in the text's colour; what it says is in the boxes too, so that another text is another picture."""
        fb, s, x = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3))
        y, font, colour, anchor = struct.unpack("<4I", u.mem_read(u.reg_read(UC_ARM_REG_SP), 16))
        t = self.text(s)
        w, h = draw.Screen.size(t, font & 0xFF)
        anchor &= 0xFF
        x, y = x - (0, w >> 1, w)[anchor % 3], y - (0, h >> 1, h)[anchor // 3]
        ink = (colour >> 19 & 31) << 10 | (colour >> 11 & 31) << 5 | colour >> 3 & 31
        n = w // max(len(t), 1)
        for j in range(3, h - 3) if 0 <= x and x + w <= 800 and 0 <= y and y + h <= 480 else ():
            at = fb + 2 * ((y + j) * 800 + x)               # (what is not ink stays as it is)
            row = list(struct.unpack(f"<{w}H", u.mem_read(at, 2 * w)))
            for i in range(w):
                if i % n >= 2 and not (j in (8, 9) and t[i // n] >> (i % n - 2) & 1):
                    row[i] = ink
            u.mem_write(at, struct.pack(f"<{w}H", *row))
        self._back(u, w)

    # ---- the render task ----
    def asked(self):
        return self.byte(dc.REQUESTS), self.byte(dc.LAYER_REQUEST)

    def render(self, view=None):
        """Once round, for what is asked for; the finished frame is copied into the next one, all of it."""
        mu, now = self.mu, self.get(dc.FRAME_NOW)
        if self.get(self.get(self.get(be.MAIN_NODE)) + 8) != self.get(be.INSPECTOR_SHOW):
            mu.mem_write(dc.LAYER_REQUEST, b"\0")          # only home_wheel() sets the lower panel up
        for reg, v in ((UC_ARM_REG_R5, dc.REQUEST_LOCK), (UC_ARM_REG_R6, dc.FRAME_LOCK), (UC_ARM_REG_R7, dc.FRAME_NOW),
                       (UC_ARM_REG_R8, dc.REQUESTS), (UC_ARM_REG_R9, dc.LAYER_REQUEST), (UC_ARM_REG_SP, me.SP - 0x800),
                       (UC_ARM_REG_R3, 0)):
            mu.reg_write(reg, v)
        mu.emu_start(dc.RENDER | 1, dc.RENDER_END, count=400_000_000)
        assert mu.reg_read(UC_ARM_REG_PC) == dc.RENDER_END, hex(mu.reg_read(UC_ARM_REG_PC))
        frame = dc.FRAMES + dc.SIZE * now
        if self.look_a:
            self.call(be.PRESENT, frame, count=400_000_000)
        self.put(dc.FRAME_NOW, now ^ 1)
        done = bytes(mu.mem_read(frame, dc.SIZE))
        mu.mem_write(dc.FRAMES + dc.SIZE * (now ^ 1), done)
        self.frames += 1
        return done

    def settle(self):
        """The frames the firmware asks for, until it asks for no more; -> the screen."""
        for _ in range(8):
            if not any(self.asked()):
                return bytes(self.mu.mem_read(dc.FRAMES, dc.SIZE))
            self.render()
        raise AssertionError("asks for a frame after every frame")

    def opened(self):
        """A view was just opened: -> the screen. What its paint does not draw (the preset list's lines, which the view draws as
        it is shown) is noted for fresh(). The home screen starts painted whole: the rig sets its chain without the firmware."""
        out, self.still = self.settle(), b""
        if self.view() == 0:
            out = self.fresh()
            self.mu.mem_write(dc.FRAMES, 2 * out)
        if self.view() == 4:
            self.still = b"".join(out[k:k + 2] if out[k:k + 2] != p[k:k + 2] else b"\0\0"
                                  for p in (self.fresh(),) for k in range(0, dc.SIZE, 2))
            assert sum(v != 0 for v in struct.unpack("<384000H", self.still)) < 1200
        return out

    def fresh(self):
        """The same state painted whole, from black; nothing of it stays."""
        keep = [(b, bytes(self.mu.mem_read(b, s))) for b, s in me.REGIONS if b in (0x10000000, 0x20000000, 0x28000000)]
        for n in range(2):
            self.mu.mem_write(dc.FRAMES + dc.SIZE * n, self.still or bytes(dc.SIZE))
        self.all = True
        column = self.byte(be.BROWSER + 0x43)
        # the block picker's paint draws the columns left of the joystick only while it is in the first
        for c in (0, column, column) if self.view() == 1 and column not in (3, 4, 5) else (column, column):
            self.mu.mem_write(be.BROWSER + 0x43, bytes([c]))
            if self.view() == 0:
                self.mu.mem_write(be.HOME + 0x5F, b"\1")
            self.mu.mem_write(dc.REQUESTS, b"\1")
            self.mu.mem_write(dc.LAYER_REQUEST, b"\1")
            out = self.render()
        self.all = False
        for b, v in keep:
            self.mu.mem_write(b, v)
        return out

    def boxes(self):
        """Where the block picker has its highlight: the rows or cards of the joystick's column, in Look A each with its border.
        Without a card's corners: there Look A leaves dots of a chosen card's edge, with browsing settings or without. And without
        the last column's left sides: the firmware's own list of names lies under the grid, and this test's letters reach there."""
        column, grid = self.byte(be.BROWSER + 0x43), self.look == "grid"
        if column < 2:
            return []
        if grid and column in (3, 4, 5):
            return [(200, 58, 590, 280)]
        if grid:
            return [b for i in range(8) for x, y in [(198 + 150 * (i & 3), 58 + 138 * (i >> 2))]
                    for b in [(x + 9, y + 9, 128, 116)] + self.border(x, y, 146, 134) if b[0] != 648]
        left = column in (4, 5)
        x, w = (4, 240) if left else (472, 324)
        rows = [(x + 9 + (40 if self.look == "stock" else 0), 22 + 39 * i, w - 60, 36) for i in range(8)]
        return rows if self.look == "stock" else rows + [b for i in range(8) for b in self.border(x, 22 + 39 * i, w, 36)]

    @staticmethod
    def border(x, y, w, h):
        return [(x + 9, y, w - 18, 2), (x + 9, y + h - 2, w - 18, 2), (x, y + 9, 2, h - 18), (x + w - 2, y + 9, 2, h - 18)]

    def seen(self, picture):
        """The part of a screen the tests compare."""
        if self.view() == 0 and self.look_a:
            out = bytearray(picture)
            for x, y in PATH_DOTS | PANEL_DOTS:
                out[2 * (y * 800 + x):2 * (y * 800 + x) + 2] = b"\0\0"
            return bytes(out)
        if self.view() != 1:
            return picture
        return b"".join(b"".join(draw.cut(picture, b)) for b in self.boxes())


# ---- every way a wait ends without a load ----
UP, DOWN, LEFT, RIGHT, HOME_KEY, PRESET_KNOB, WHEEL = 8, 9, 10, 11, 2, 6, 7
LOCKED = 0x28177ADC                                     # the input is locked (the editor transfers data)
MODE_WORD = be.LAYER_MAIN + 0x60                        # the lower panel's: 1 move mode
AS_NOW, CLICK, SECOND, NEVER, BACK_3S = 0, 1, 4, 0, 1


PARTS = [(b, k, 0x10000) for b, n in me.REGIONS if b in (0x10000000, 0x20000000, 0x28000000) for k in range(0, n, 0x10000)]
STATE = ("blocks", "favorite_marks", "sources", "splits", "unavailable")


@functools.lru_cache(None)
def opened(look, place):
    """A screen of this place, nothing waiting; -> (the rig, its memory where it isn't the image's, its model of the core)."""
    v = Screen(look)
    if place in ("knob", "chain"):
        v.grid(dc.LAYOUT, dc.BLOCKS, 1, off=dc.OFF)
    elif place == "list":
        v.preset_list(0, 0)
    elif place == "picker":
        v.picker(model=(2, 0, 1))
    else:
        v.home_wheel(model=(2, 0, 1))
    v.opened()
    image = me.base(v.path)
    memory = {}
    for b, k, n in PARTS:
        now = v.read(b + k, n)
        if now != image[b][k:k + n]:
            memory[b, k] = now
    return v, memory, {name: copy.deepcopy(getattr(v, name)) for name in STATE}


def started(look, place, mode=CLICK, back=NEVER, waits=True):
    """A thing waits in this place, and its frames are drawn. waits False: the screen as it is before the move."""
    v, memory, state = opened(look, place)
    image = me.base(v.path)
    for b, k, n in PARTS:
        want = memory.get((b, k)) or image[b][k:k + n]
        if v.read(b + k, n) != want:
            v.mu.mem_write(b + k, want)
    v.mu.ctl_flush_tb()
    for name, value in state.items():
        setattr(v, name, copy.deepcopy(value))
    v.notices.clear()
    for key, value in (("presets", mode), ("blocks", mode), ("chain", mode), ("back", back)):
        v.setting("browse." + key, value)
    v.calls.clear()
    v.frames = 0
    if not waits:
        return v
    {"knob": lambda: v.knob(PRESET_KNOB, 1), "list": lambda: v.press(DOWN), "picker": lambda: v.press(DOWN),
     "chain": lambda: v.press(RIGHT), "wheel": lambda: v.knob(WHEEL, 1)}[place]()
    assert faded(v) == {"knob": (0, 0, 0, 0), "list": (1, 0, 0, 0), "picker": (0, 1, 0, 0), "chain": (0, 0, 0, 1),
                        "wheel": (0, 0, 1, 0)}[place]
    v.settle()
    return v


def faded(v):
    return tuple(v.mu.mem_read(browse.MARKS + 4, 4))


def same(a, b):
    """Two screens are one, or where they differ."""
    if a != b:
        off = [k for k, (p, q) in enumerate(zip(*(struct.unpack(f"<{len(x) // 2}H", x) for x in (a, b)))) if p != q]
        draw.shot("shown", a), draw.shot("whole", b)
        raise AssertionError((len(off), "x", min(k % 800 for k in off), max(k % 800 for k in off), "y", off[0] // 800, off[-1] // 800))


def whole(v, now):
    same(v.seen(now), v.seen(v.fresh())) if v.view() != 1 else same_boxes(v, now)


def same_boxes(v, now):
    if v.seen(now) != v.seen(v.fresh()):
        same(now, v.fresh())


def loads(v):
    """What was loaded. (The firmware itself notes on every change that a block came from no favorite: not a load.)"""
    return [c[:2] for c in v.calls if not (c[0] == "helixCore_setBlockFavorite" and c[1][2] == 0xFFFFFFFF)
            and not c[0].startswith("helixCore_get")]


def cursors(v):
    """Where each highlight is, and what is loaded there."""
    s = v.state()
    return {"knob": (s["home_pending"], s["loaded"][1]), "list": ((s["list_setlist"], s["list_preset"]), s["loaded"])}


def dropped(v, ticks=3):
    """The wait has ended by itself: nothing loaded, nothing faded, and the frames asked for are the whole of it."""
    v.tick(ticks)
    now = v.settle()
    assert loads(v) == []
    assert faded(v) == (0, 0, 0, 0)
    whole(v, now)
    return now


ENDS = {
    "goes back": lambda v: v.tick(301),
    "locked": lambda v: v.mu.mem_write(LOCKED, b"\1"),
    "as now": lambda v: [v.setting("browse." + k, AS_NOW) for k in ("presets", "blocks", "chain")],
    "preset": lambda v: v.external_preset(0, 0),
    "block": lambda v: v.external_model(1, (2, 0, 4)),
    "selected": lambda v: v.external_select(2, 0),
    "move mode": lambda v: v.mu.mem_write(MODE_WORD, b"\1"),
}
PLACES = {"knob": ("goes back", "locked", "as now", "preset"), "list": ("goes back", "locked", "as now", "preset"),
          "picker": ("goes back", "locked", "as now", "block"), "chain": ("goes back", "locked", "as now", "preset", "selected"),
          "wheel": ("goes back", "locked", "as now", "block", "selected")}


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize("place,end", [(p, e) for p, ends in PLACES.items() for e in ends])
def test_a_wait_that_ends_leaves_the_screen_whole(look, place, end):
    back = BACK_3S if end == "goes back" else NEVER
    v = started(look, place, back=back, waits=False)        # the same with nothing waiting: the picture it must come to
    v.mu.mem_write(dc.REQUESTS, b"\1")                       # (after a frame, as the other has had one for its move)
    v.settle()
    ENDS[end](v)
    v.tick(3)
    want = v.seen(v.settle())
    v = started(look, place, back=back)
    v.frames = 0
    ENDS[end](v)
    same(v.seen(dropped(v)), want)
    assert v.frames >= 1
    for at, loaded in cursors(v).values():
        assert at == loaded or v.view() != {"knob": 0, "list": 4}[place if place in ("knob", "list") else "knob"]


@pytest.mark.parametrize("look,place", [("list", "list"), ("list", "picker"), ("grid", "picker")])
@pytest.mark.parametrize("moves", [1, 2, 3])
def test_no_frame_keeps_a_dash_once_the_settings_are_at_their_defaults(look, place, moves):
    """A card waited, its dashes are in both frames. The settings go back to their defaults: it is a plain card in both, at the
    first frame shown and after every one that follows."""
    v = started(look, place)
    for _ in range(moves - 1):
        v.press(DOWN)
        v.settle()
    if place == "list":
        cards = [draw.box("A", i) for i in range(8)]
    elif look == "grid":
        cards = [(198 + 150 * (i & 3), 58 + 138 * (i >> 2), 146, 134) for i in range(8)]
    else:
        cards = [(472, 22 + 39 * i, 324, 36) for i in range(8)]

    def kinds():
        return [draw.looks(v.read(dc.FRAMES + dc.SIZE * n, dc.SIZE), cards) for n in range(2)]

    def borders():
        """The colours the dashes' places have, in both frames."""
        out = set()
        for n in range(2):
            fb = struct.unpack("<384000H", v.read(dc.FRAMES + dc.SIZE * n, dc.SIZE))
            out |= {fb[(y + j) * 800 + x + i] for x, y, w, h in cards for i, j in draw.outline(w, h)[0]}
        return out
    assert [k.count("waiting") for k in kinds()] == [1, 1]
    x, y, w, h = cards[kinds()[0].index("waiting")]
    dash = struct.unpack("<H", v.read(dc.FRAMES + 2 * ((y + h // 2) * 800 + x), 2))[0]
    assert dash in borders()
    ENDS["as now"](v)
    v.tick(3)
    assert faded(v) == (0, 0, 0, 0)
    v.settle()
    for _ in range(5):                                      # the two frames take turns
        assert [(k.count("waiting"), k.count("loaded")) for k in kinds()] == [(0, 1), (0, 1)] and dash not in borders()
        v.mu.mem_write(dc.REQUESTS, b"\1")
        v.render()
    v.press(DOWN)                                           # and the next move is as without the feature
    v.settle()
    assert [k.count("waiting") for k in kinds()] == [0, 0] and dash not in borders()


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize("mode,back", [(CLICK, NEVER), (SECOND, NEVER), (CLICK, BACK_3S)])
@pytest.mark.parametrize("other", [False, True], ids=["loaded", "other"])
def test_left_to_the_setlists_puts_the_highlight_back(look, mode, back, other):
    """The setlist stays where the player has it; its presets are drawn as when it is reached over the setlists' column."""
    def to_setlists(v):
        while v.state()["list_column"]:
            v.press(LEFT)
    v = started(look, "list", mode, back)
    to_setlists(v)
    reached = dropped(v)
    if other:
        v.press(DOWN)
        reached = v.settle()
        v.press(RIGHT)
        v.press(DOWN)
        assert faded(v)[0] == 1
        v.settle()
        to_setlists(v)
        v.settle()
    same(dropped(v), reached)
    s = v.state()
    assert (s["list_setlist"], s["list_preset"], s["list_column"], s["loaded"]) == (int(other), 0, 0, (0, 0))
    v.tick(500)
    assert v.settle() == reached and loads(v) == []
    v.press(RIGHT)                                          # it opens as before, and the next move waits as before
    s = v.state()
    assert (s["list_setlist"], s["list_preset"], s["list_column"]) == (int(other), 0, 1)
    v.press(DOWN)
    assert faded(v)[0] == 1 and loads(v) == []
    whole(v, v.settle())


@pytest.mark.parametrize("look", LOOKS)
def test_left_and_straight_right_again(look):
    v = started(look, "list")
    v.press(LEFT)
    assert v.state()["list_column"] == 0
    v.press(RIGHT)
    s = v.state()
    assert (s["list_setlist"], s["list_preset"], s["list_column"]) == (0, 0, 1)
    dropped(v)


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize("place", ["knob", "list", "picker", "chain", "wheel"])
def test_a_screen_that_is_left_is_not_drawn_and_comes_back_whole(look, place):
    v = started(look, place)
    v.tuner() if place != "list" else v.home()
    v.settle()
    before = v.frames
    v.tick(3)
    v.settle()
    assert v.frames == before and faded(v) == (0, 0, 0, 0)
    if place == "list":
        v.preset_list(0, 0)
    else:
        v.home()
        assert v.state()["home_pending"] == 0
    whole(v, v.settle())
    assert loads(v) == []


@pytest.mark.parametrize("look", ["list", "grid"])
def test_focus_view_drops_the_chains_highlight(look):
    v = started(look, "chain")
    dc.focus(v, 1)
    try:
        v.mu.mem_write(dc.REQUESTS, b"\1")                  # (Home's own frame comes before the tick)
        v.settle()
        dropped(v)
    finally:
        dc.focus(v, 0)


@pytest.mark.parametrize("look", LOOKS)
def test_the_dots_are_look_as_own(look):
    """Without browsing settings: the wheel's move and back, the block changed from elsewhere, the screen left and shown again."""
    v = Screen(look, False)
    v.home_wheel(model=(2, 0, 1))
    v.opened()
    off = set()
    for step in (lambda: v.mu.mem_write(dc.REQUESTS, b"\1"), lambda: (v.knob(WHEEL, 1), v.knob(WHEEL, -1)),
                 lambda: v.external_model(1, (2, 0, 4)), lambda: (v.tuner(), v.settle(), v.home())):
        step()
        v.tick(3)
        off |= set(dc.changed(v.settle(), v.fresh()))
    assert off == (PATH_DOTS | PANEL_DOTS if look != "stock" else set())
