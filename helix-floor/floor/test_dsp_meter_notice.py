"""The home view's handler, stock and as the DSP meter's build patches it (title_row.notice_patch), run in unicorn on the stock
firmware's own code with setting notices: a write of the meter's settings word asks for a paint of the view, every other
ID does what the stock does. Needs HX_FLOOR_HXF (the stock .hxf) and unicorn."""
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
pytest.importorskip("unicorn")
from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP)  # noqa: E402
import dsp_meter  # noqa: E402
import metro_emu  # noqa: E402
import settings  # noqa: E402
import title_row  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("HX_FLOOR_HXF"), reason="HX_FLOOR_HXF (the stock .hxf) not set")
HANDLER, END, REQUEST = 0x280d6064, 0x280d6be0, 0x2808a060
VIEW, EVENT, RET, STACK = 0x2818c21c, 0x20001000, 0x20002000, 0x20008000
WORD = settings.registry("dsp_meter.blocks").word


def notice(ident, patched=True, kind=0x19):
    """The handler's calls [(address, r0, r1)] outside itself for a notice {class 9, kind, ident}, and its answer."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x20000000, 0x10000)
    uc.mem_map(0x28000000, 0x2000000)
    uc.mem_map(0x10000000, 0x100000)
    for va, b in metro_emu.segments(metro_emu.STOCK):
        if 0x28000000 <= va < 0x2a000000:
            uc.mem_write(va, b)
    if patched:
        uc.mem_write(title_row.HOME, title_row.blob())
        changes = dsp_meter.patches(0x1001f484, dsp_meter.load()[1], focus=False)
        uc.mem_write(title_row.NOTICE_SITE, changes[title_row.NOTICE_SITE])
    uc.mem_write(EVENT, struct.pack("<I2BHI", 0, 9, kind, 0, ident) + bytes(0x40))
    calls = []

    def hook(u, pc, size, _):
        if pc == RET:
            u.emu_stop()
        elif not (HANDLER <= pc < END or title_row.HOME <= pc < title_row.HOME_END):
            calls.append((pc, u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
            u.reg_write(UC_ARM_REG_R0, 0)               # every callee: 0
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_R0, VIEW)
    uc.reg_write(UC_ARM_REG_R1, EVENT)
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, RET | 1)
    uc.emu_start(HANDLER | 1, 0, count=3000)
    assert uc.reg_read(UC_ARM_REG_PC) == RET and uc.reg_read(UC_ARM_REG_SP) == STACK
    return calls, uc.reg_read(UC_ARM_REG_R0), bytes(uc.mem_read(VIEW, 0x2200))


def test_the_settings_word_asks_for_a_paint():
    asks = [c for c in notice(WORD)[0] if c[0] == REQUEST]
    assert asks == [(REQUEST, 1, 0)]
    assert not [c for c in notice(WORD, patched=False)[0] if c[0] == REQUEST]      # the stock: nothing


def test_the_pictures_word_draws_the_view_anew():
    """Block Pictures and Focus View: both layers' request, then the stock's own answer to setting 0x80."""
    word = settings.registry("pictures.blocks").word
    assert settings.registry("pictures.focus_view").word == word
    calls, _, view = notice(word)
    want, _, stock = notice(0x80, patched=False)
    both = [c[0] for c in calls if c[0] != 0x2808A0AC]
    assert len(calls) == len(both) + 1 and both == [c[0] for c in want] and 0x280D5EF4 in both and view == stock
    assert not [c for c in notice(word, patched=False)[0] if c[0] == REQUEST]      # the stock: nothing


def test_both_settings_are_in_that_word():
    assert {settings.registry(s.key).word for s in dsp_meter.SETTINGS} == {WORD}


@pytest.mark.parametrize("ident", [0, 0x3b, 0x49, 0x80, 0xcb, 0xcc, 0x13a])
def test_other_settings_as_the_stock(ident):
    assert notice(ident) == notice(ident, patched=False)


@pytest.mark.parametrize("kind", [0x18, 0x1a])
def test_other_notices_as_the_stock(kind):
    assert notice(WORD, kind=kind) == notice(WORD, patched=False, kind=kind)
