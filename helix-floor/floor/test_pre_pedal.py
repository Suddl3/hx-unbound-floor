"""PRE, the check NAM Full's builds put in front of the budget check (fullnam_cost.build_fn6a), in unicorn: a NAM A2 Full may
take the place of a NAM Pedal in the model list (the availability pass) and when it is loaded (C1); beside a Pedal in
another position it stays refused."""
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
pytest.importorskip("unicorn")
import fn1_arm_facts as F  # noqa: E402
import fullnam_cost as C  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_FP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,  # noqa: E402
                               UC_ARM_REG_R6, UC_ARM_REG_R8, UC_ARM_REG_SP)
import arm_guards as ag  # noqa: E402

PRE, HOOK = 0x10015000, 0x10012000
SYMS = dict(lite=0x1094, full=0x1095, engine=0x1096, pedal=0x1097, l16=0x1098, l14=0x1099)
DSP0, ITEM, STACK = 0x28400000, 0x20001000, 0x20008000
COUNT, REC, USED, TYPE, AMP = 0xAC4, 0x9F4, 0x24, 0x28, 0x11     # a DSP's record count; a record: its size, in use, type


def refused(path1, new, replaced, how):
    """Would DSP 0 with the blocks of path1 (their kinds) take `new` in place of path1[replaced] (None: an empty slot)?"""
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x1000000)):
        mu.mem_map(base, size)
    code = C.build_fn6a(PRE, HOOK, SYMS["full"], SYMS["engine"], SYMS["lite"], 1,
                        **C.pre_kind(SYMS)).assemble()
    mu.mem_write(PRE, bytes(code))
    for n in range(2):
        mu.mem_write(DSP0 + n * ag.DSP_STRUCT, bytes([n]))
        mu.mem_write(DSP0 + n * ag.DSP_STRUCT + COUNT, bytes([F.N_FX]))
    recs = []
    for k, name in enumerate(path1):
        at = DSP0 + C.REC0_OFF + REC * k
        mu.mem_write(at + USED, b"\1")
        mu.mem_write(at + TYPE, bytes([AMP]))
        mu.mem_write(at + C.REC_SYM_OFF, struct.pack("<I", SYMS[name]))
        recs.append(at)
    mu.mem_write(ITEM, bytes([AMP]))
    mu.mem_write(ITEM + F.FULL_SYMBOL_OFF, struct.pack("<I", SYMS[new]))
    sp = STACK
    regs = {UC_ARM_REG_R0: 0, UC_ARM_REG_R1: 1000, UC_ARM_REG_SP: sp}
    if how == "list":
        mu.mem_write(sp + C.AV_ITEM, struct.pack("<I", ITEM))
        if replaced is not None:
            mu.mem_write(sp + C.AV_REPL, struct.pack("<2I", AMP, SYMS[path1[replaced]]))
        regs.update({UC_ARM_REG_LR: ag.AVAIL_RET, UC_ARM_REG_FP: DSP0})
    else:
        mu.mem_write(sp + C.MV_RET, struct.pack("<I", ag.C1_RET))
        mu.mem_write(sp + C.MV_R8, struct.pack("<I", ITEM))
        mu.mem_write(sp + C.MV_C1_REC, struct.pack("<I", 0 if replaced is None else recs[replaced]))
        regs.update({UC_ARM_REG_LR: ag.MOVE_RET, UC_ARM_REG_R6: DSP0})
    for r, v in regs.items():
        mu.reg_write(r, v)
    stops = []
    mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: a in (HOOK, regs[UC_ARM_REG_LR] & ~1) and (stops.append(a), u.emu_stop()))
    mu.emu_start(PRE | 1, 0, count=5000)
    assert stops, hex(mu.reg_read(UC_ARM_REG_PC))
    if stops[0] != HOOK:
        assert mu.reg_read(UC_ARM_REG_R0) == 0
    return stops[0] != HOOK


@pytest.mark.parametrize("how", ["list", "load"])
def test_full_in_place_of_a_pedal(how):
    assert not refused(["pedal"], "full", 0, how)
    assert not refused(["lite", "pedal"], "full", 1, how)        # one Lite may stand beside the Full
    assert refused(["pedal"], "full", None, how)                 # a Pedal that stays: refused
    assert refused(["lite", "pedal"], "full", 0, how)
    assert refused(["pedal", "pedal"], "full", 0, how)
    assert refused(["full"], "pedal", None, how) and not refused(["full"], "pedal", 0, how)
    for lite in ("lite", "l16", "l14"):
        assert not refused([lite], "full", 0, how)
