"""A NAM block's pictures follow its Model knob (title_row's tr_param, focus_emmc's fe_gone), in the whole firmware: a built image
with the meter and without Look A (BROWSE_METER_HXF), the stock's own notice fan-out, home view handler, chain paint and
render task. The tests change the Model as the core would, deliver the core's notice, and run the render task only while the
firmware itself has asked for a paint."""
import os
import struct

import pytest

import test_browse_draw_chain as chain
from test_browse_draw_chain import (FRAMES, HOME, HOME as VIEW, LAYER_REQUEST, REQUESTS, UC_ARM_REG_R2, UC_ARM_REG_R3, WIDE, be, changed,
                                    focus, pixels)

NAM_LITE, POS = (12, 2, 0), 1                            # the model list's NAM A2 Lite; path 1's first place
ICONS, MARKER, TABLE = 0x29A00000, 1912, 1920            # the picture store in RAM, its NAM marker and table by Model
WITH, WITHOUT = 4, 1                                     # a Model with a capture picture, one without


class Unit(chain.Screen):
    def __init__(self):
        super().__init__("meter", False)
        self.model_knob = WITHOUT
        self._at(be.PARAM_READ, self._model_param)
        self._at(chain.BLOCK_DESC, self._real_desc)      # the block's own preset id (Screen's has none of NAM's)

    def _model_param(self, u, *_):
        u.mem_write(u.reg_read(UC_ARM_REG_R3), struct.pack("<I", self.model_knob << 8) + bytes(1))
        self._back(u)

    def _real_desc(self, u, *_):
        self._block_desc(u)
        self._back(u, 0)

    def notice(self, value, pos=POS, param=0, sub=0x14):
        """The Model is now this value: the core's parameter notice to the app, as a knob, the editor or a snapshot sends it."""
        self.model_knob = value
        self.mu.mem_write(be.NOTICE_BUF, struct.pack("<I2BH4I", 0, 6, sub, 0, pos, 0, param, 0) + bytes(16))
        self.call(be.FAN_OUT, be.NOTICE_BUF, count=40_000_000)

    def wanted(self):
        return self.mu.mem_read(REQUESTS, 1)[0]

    def idle(self):
        """The render task until nothing asks for the home view any more -> the paints it took, the frame."""
        n, frame = 0, bytes(self.mu.mem_read(FRAMES, chain.SIZE))
        while self.wanted():
            self.mu.mem_write(LAYER_REQUEST, b"\0")
            frame = self.render()
            n += 1
            assert n < 6, "the paints ask for paints without end"
        return n, frame

    def tile(self, frame):
        x, y = self.centre(POS)
        px = pixels(frame)
        return [px[(y + dy) * WIDE + x - 18:(y + dy) * WIDE + x + 18] for dy in range(-18, 18)]


@pytest.fixture(scope="module")
def built():
    chain.have("meter")
    return Unit()


@pytest.fixture
def unit(built):
    u = built
    focus(u, 0)
    u.home()
    u.home_wheel(POS, NAM_LITE)
    u.model_knob = WITHOUT
    u.refresh()
    u.render()
    u.mu.mem_write(ICONS + MARKER, struct.pack("<H", 380))
    u.mu.mem_write(ICONS + TABLE, struct.pack("<128H", *[0 if k == WITH - 1 else 0xFFFF for k in range(128)]))
    u.refresh()
    for _ in range(3):
        u.render()
    u.idle()
    assert not u.wanted()
    u.drawing = u.tile(u.render())
    return u


def test_the_tile_follows_the_knob_both_ways(unit):
    for _ in range(2):
        unit.notice(WITH)
        n, frame = unit.idle()
        assert n == 1 and unit.tile(frame) != unit.drawing, (n, "the capture's picture is not on the tile")
        unit.notice(WITHOUT)
        n, frame = unit.idle()
        assert 1 <= n <= 2 and unit.tile(frame) == unit.drawing, (n, "the last capture's picture is left on the tile")


def test_idle_after_a_change(unit):
    for value in (WITH, WITHOUT):
        unit.notice(value)
        unit.idle()
        for _ in range(3):                               # paints for other reasons (the panel, a meter) ask for nothing more
            unit.render()
            assert not unit.wanted()


def test_a_fast_turn_does_not_queue_paints(unit):
    for k in range(40):
        unit.notice(WITH if k & 1 else WITHOUT)
    n, frame = unit.idle()
    assert n == 1 and unit.tile(frame) != unit.drawing, n


def test_focus_view_asks_too(unit):
    focus(unit, 1)
    unit.notice(WITH)
    assert unit.wanted()
    unit.render()
    assert not unit.wanted()
    focus(unit, 0)


@pytest.mark.parametrize("view,layer", [(1, 0), (1, 1), (2, 0), (3, 0), (4, 0), (5, 0), (6, 1), (7, 0), (0, 0), (0, 2), (0, 3)])
def test_nothing_asked_under_another_screen(unit, view, layer):
    unit.show(view, layer)
    unit.mu.mem_write(REQUESTS, b"\0")
    for value in (WITH, WITHOUT, WITH):
        unit.notice(value)
        assert not unit.wanted()
    unit.show(0, 1)                                      # back: the stock asks itself, and the tile is right
    n, frame = unit.idle()
    assert n and unit.tile(frame) != unit.drawing


def test_other_parameters_and_blocks_ask_for_nothing(unit):
    unit.notice(WITHOUT, param=1)
    assert not unit.wanted()
    unit.notice(WITHOUT, pos=2)                          # an empty place
    assert not unit.wanted()
