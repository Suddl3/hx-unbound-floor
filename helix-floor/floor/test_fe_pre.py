"""Emulator test of fe_pre in m4/focus_emmc.bin (Focus View's exit cleanup in the paint task): with Focus View off and its scene
drawn in the frame (marked by fe_hook when it has it drawn) the paths' area is blanked and the view's full-repaint flag set before the stock paint; otherwise nothing but the
stock paint; the stock paint's result is kept at [sp, #0x80] and the code goes on at fp_ret."""
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                               UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)
import focus_emmc

BASE, FB, VIEW, DMCFG, RET = focus_emmc.VA, 0x285A3F50, 0x20004000, 0x1001FEDC, 0x1001FA35
STOCK, MEMSET, FINISH = 0x280D6BE8, 0x28155F34, 0x1001FA34
CODE = focus_emmc.with_literals(focus_emmc.load(), DMCFG, 0x1001FC46, RET)
ROW = 1600
FB1, FILL = FB + 480 * ROW, 0x1001FC46


def machine():
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
        mu.mem_map(b, s)
    mu.mem_write(BASE, CODE)
    return mu


def fill(mu, fb):
    """fe_hook with Focus View on: focus_fill (r4 the frame) draws the scene."""
    calls = []
    mu.mem_write(DMCFG, bytes([1, 1, 1, 0]))
    mu.mem_write(FILL, b"\x70\x47")
    mu.mem_write(FINISH, b"\x70\x47")
    h = mu.hook_add(UC_HOOK_CODE, lambda m, a, n, _: calls.append((m.reg_read(UC_ARM_REG_R4), m.reg_read(UC_ARM_REG_SP) % 8)),
                    begin=FILL, end=FILL + 1)
    for r, v in ((UC_ARM_REG_SP, 0x20008000), (UC_ARM_REG_LR, FINISH | 1), (UC_ARM_REG_R0, VIEW), (UC_ARM_REG_R1, fb)):
        mu.reg_write(r, v)
    mu.emu_start(BASE | 1, FINISH, count=2000)
    mu.hook_del(h)
    assert mu.reg_read(UC_ARM_REG_PC) == FINISH and mu.reg_read(UC_ARM_REG_SP) == 0x20008000 and calls == [(fb, 0)], calls


def run(focus, lit_pixels, stale_flag=0, mu=None, fb=FB):
    mu, FB = mu or machine(), fb
    mu.mem_write(DMCFG, bytes([1, 1, focus, 0]))
    mu.mem_write(FB, b"\x55" * (480 * ROW))                                   # a frame full of something
    clean = bytearray(480 * ROW)                                              # black everywhere but where asked
    for (x, y) in lit_pixels:
        clean[y * ROW + 2 * x:y * ROW + 2 * x + 2] = b"\x34\x12"
    mu.mem_write(FB, bytes(clean))
    mu.mem_write(VIEW + 0x5F, bytes([stale_flag]))
    mu.mem_write(STOCK, b"\x70\x47")
    mu.mem_write(MEMSET, b"\x70\x47")
    mu.mem_write(FINISH, b"\x70\x47")
    log = []

    def hook(mu_, addr, size, _):
        sp = mu_.reg_read(UC_ARM_REG_SP)
        if addr == STOCK:
            assert sp % 8 == 0, "the stock paint must be called 8-byte aligned"
            log.append(("stock", mu_.reg_read(UC_ARM_REG_R0), mu_.reg_read(UC_ARM_REG_R1), mu_.mem_read(VIEW + 0x5F, 1)[0]))
            mu_.reg_write(UC_ARM_REG_R0, 0x77)                                # the stock paint's result
        elif addr == MEMSET:
            assert sp % 8 == 0, "memset must be called 8-byte aligned"
            log.append(("memset", mu_.reg_read(UC_ARM_REG_R0), mu_.reg_read(UC_ARM_REG_R1), mu_.reg_read(UC_ARM_REG_R2)))

    hooks = [mu.hook_add(UC_HOOK_CODE, hook, begin=a, end=a + 1) for a in (STOCK, MEMSET)]
    sp = 0x20008000
    mu.reg_write(UC_ARM_REG_SP, sp)
    mu.reg_write(UC_ARM_REG_R4, FB)
    mu.reg_write(UC_ARM_REG_R5, VIEW)
    mu.reg_write(UC_ARM_REG_R0, FB)
    mu.reg_write(UC_ARM_REG_R1, VIEW)
    mu.reg_write(UC_ARM_REG_R6, 0x1234)
    mu.reg_write(UC_ARM_REG_R7, 0x5678)
    mu.reg_write(UC_ARM_REG_R12, 0x9ABC)
    mu.emu_start((BASE + focus_emmc.PRE) | 1, FINISH, count=2000)
    for h in hooks:
        mu.hook_del(h)
    assert mu.reg_read(UC_ARM_REG_PC) == FINISH, "fe_pre must end at fp_ret (the build's return address)"
    log.append(("ret", mu.reg_read(UC_ARM_REG_R6)))
    kept = struct.unpack("<I", mu.mem_read(sp + 0x80, 4))[0]
    return log, kept, mu.mem_read(VIEW + 0x5F, 1)[0], mu.reg_read(UC_ARM_REG_R6)


# focus on: just the stock paint
log, kept, flag, r6 = run(1, [(300, 180)])
assert [l[0] for l in log] == ["stock", "ret"], log
assert kept == 0x77 and flag == 0 and r6 == 0x1234, (kept, flag, r6)
# focus off, no scene drawn in this frame: just the stock paint, whatever is lit (a block on path 1B's third place crosses row 180
# at x 249 .. 251: once a probe of this cleanup, which blanked the paths)
for lit in ([], [(x, 180) for x in range(800)]):
    log, kept, flag, r6 = run(0, lit)
    assert [l[0] for l in log] == ["stock", "ret"] and flag == 0 and kept == 0x77 and r6 == 0x1234, log
# The render loop copies every finished frame into the other buffer (DMA, 0x281729cc / 0x28172cec), so a scene drawn in either is in
# both: with focus off the next paint, into whichever buffer, blanks the paths' area and sets the flag before the stock paint, and no
# later paint blanks again (the stock draws a widget once and the copy carries it over: a second wipe would leave the chain blank)
for fb, other in ((FB, FB1), (FB1, FB)):
    for paints in (1, 2, 3, 4):
        for first in (fb, other):
            mu = machine()
            for k in range(paints):
                fill(mu, (fb, other)[k & 1])
            log, kept, flag, r6 = run(1, [], mu=mu, fb=first)
            assert [l[0] for l in log] == ["stock", "ret"], ("cleaned with Focus View on", log)
            log, kept, flag, r6 = run(0, [], mu=mu, fb=first)
            assert [l[0] for l in log] == ["memset", "stock", "ret"], ("the scene is left", paints, log)
            assert log[0][1:] == (first + 52 * ROW, 0, 288 * ROW), log[0]
            assert log[1][3] == 1, "the full-repaint flag must be set before the stock paint"
            assert kept == 0x77 and r6 == 0x1234, (kept, r6)
            for later in (first ^ FB ^ FB1, first) * 2:
                log, kept, flag, r6 = run(0, [], mu=mu, fb=later)
                assert [l[0] for l in log] == ["stock", "ret"], ("a clean chain blanked", paints, hex(later), log)
# Focus View off and on again before a paint has run (nothing wiped yet), and on again after the wipe: the next exit wipes, once
for again in (0, 1):
    mu = machine()
    fill(mu, FB)
    if again:
        assert run(0, [], mu=mu, fb=FB1)[0][0][0] == "memset"
    fill(mu, FB1 if again else FB)
    assert [[l[0] for l in run(0, [], mu=mu, fb=f)[0]] for f in (FB, FB1, FB)] == [["memset", "stock", "ret"]] + [["stock", "ret"]] * 2
# the shorter wipe Look A's boot code puts in place (248 rows): the same
import sys
sys.path.insert(0, "auto")
import look_panel_live as pl
mu = machine()
assert mu.mem_read(pl.WIPE_AT, 4) == pl.WIPE_OLD and mu.mem_read(pl.WIPE_WORD, 4) == bytes(4)
mu.mem_write(pl.WIPE_WORD, pl.WIPE_SIZE)
mu.mem_write(pl.WIPE_AT, pl.WIPE_NEW)
mu.ctl_flush_tb()
for _ in range(2):
    fill(mu, FB)
    logs = [run(0, [], mu=mu, fb=f)[0] for f in (FB1, FB, FB1)]
    assert logs[0][0] == ("memset", FB1 + 52 * ROW, 0, 248 * ROW), logs[0]
    assert [[l[0] for l in g] for g in logs] == [["memset", "stock", "ret"]] + [["stock", "ret"]] * 2, logs
# Home pressed again and again, the flag changed at any point of a paint: a scene never outlives the next paint with focus off
import random
rnd = random.Random(1)
mu, scene = machine(), False
for k in range(400):
    fb = (FB, FB1)[k & 1]
    before, after = rnd.randrange(2), rnd.randrange(2)       # the flag as fe_pre reads it, and as fe_hook does
    log, *_ = run(before, [], mu=mu, fb=fb)
    wiped = log[0][0] == "memset"
    assert wiped == (scene and not before), (k, before, scene, log)
    scene = scene and not wiped
    if after:
        fill(mu, fb)
        scene = True
print("fe_pre: without a scene untouched, whatever is lit; a scene blanked once for both buffers, flag before the stock paint; bursts: OK")
