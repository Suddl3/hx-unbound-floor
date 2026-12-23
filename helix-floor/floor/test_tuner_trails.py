"""Unicorn (Cortex-M4) test of tuner_trails.py: the jump at 0x281474e0 and the wrapper, for both DSPs, the tuner's
caller and another one, every routing the rule looks at, Trails on (1, 2) and off (0), the DSP manager present and
null, a return address without the Thumb bit. The skip path must return 0 with the stack and r4/r5 as they were; every other path must reach 0x281474e8 having done what the replaced 8 bytes do. With HX_FLOOR_HXF set, the site's
stock bytes, the tuner's call of it and where the tuner keeps Trails are checked in Line 6's image too.
usage: python test_tuner_trails.py"""
import os
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tuner_trails as t  # noqa: E402

WRAP = 0x1008C600                       # any word-aligned place: the wrapper is position independent
TABLE, MGR, SP0 = 0x284C97C8, 0x284E0000, 0x20010000
OTHER_CALLER = 0x28091875               # lr after another caller's bl (0x28091870)


def run(dsp, lr, out_a, out_b, in_a, in_b, wrap=WRAP, until=None, trails=1, mgr=MGR):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((t.SITE & ~0xFFFF, 0x10000), (TABLE & ~0xFFFF, 0x40000), (wrap & ~0xFFFF, 0x10000),
                       (0x20000000, 0x20000)):
        mu.mem_map(base, size)
    mu.mem_write(t.SITE, t.site_patch(wrap) + bytes(8))
    mu.mem_write(wrap, t.CODE)
    mu.mem_write(t.DSPMGR, struct.pack("<I", mgr))
    mu.mem_write(MGR + 0x505C, struct.pack("<I", TABLE))
    for off, v in ((t.OUT_A, out_a), (t.OUT_B, out_b), (t.STRIDE + t.IN_A, in_a), (t.STRIDE + t.IN_B, in_b)):
        mu.mem_write(TABLE + off, bytes([v]))
    for r, v in ((UC_ARM_REG_R0, 0xC0FFEE), (UC_ARM_REG_R1, dsp), (UC_ARM_REG_R2, 1), (UC_ARM_REG_R4, 0x44),
                 (UC_ARM_REG_R5, 0x55), (UC_ARM_REG_SP, SP0), (UC_ARM_REG_LR, lr)):
        mu.reg_write(r, v)
    mu.mem_write(SP0 + 0xC, struct.pack("<I", trails))     # the tuner's [sp,#0xc]: Global Setting 133 (Trails)
    mu.emu_start(t.SITE | 1, until if until is not None else t.SITE + 8, count=80)
    return mu


def check_case(dsp, lr, out_a, out_b, in_a, in_b, trails=1, mgr=MGR):
    skip = (dsp == 1 and lr == t.TUNER_RET and trails != 0 and mgr != 0 and (out_a in t.TO_PATH2 or out_b in t.TO_PATH2)
            and in_a == 0 and in_b == 0)
    mu = run(dsp, lr, out_a, out_b, in_a, in_b, until=(lr & ~1) if skip else t.SITE + 8, trails=trails, mgr=mgr)
    pc = mu.reg_read(UC_ARM_REG_PC)
    where = (dsp, hex(lr), out_a, out_b, in_a, in_b, trails, hex(mgr), hex(pc))
    if skip:
        assert pc == lr & ~1 and mu.reg_read(UC_ARM_REG_R0) == 0, where
        assert (mu.reg_read(UC_ARM_REG_R4), mu.reg_read(UC_ARM_REG_R5), mu.reg_read(UC_ARM_REG_SP)) == (0x44, 0x55, SP0), where
    else:
        assert pc == t.SITE + 8, where
        assert mu.reg_read(UC_ARM_REG_R4) == 0xC0FFEE and mu.reg_read(UC_ARM_REG_R7) == dsp, where
        assert mu.reg_read(UC_ARM_REG_R2) == 1 and mu.reg_read(UC_ARM_REG_R5) == 0x55, where
        assert mu.reg_read(UC_ARM_REG_SP) == SP0 - 20 - 12, where           # push {r4-r7,lr}; sub sp,#12
        saved = struct.unpack("<5I", mu.mem_read(SP0 - 20, 20))
        assert saved == (0x44, 0x55, 0, 0, lr), where                     # r4, r5 the caller's; lr last
    return skip


def stock_checks():
    hxf = os.environ.get("HX_FLOOR_HXF")
    if not hxf:
        return "stock image not checked (HX_FLOOR_HXF unset)"
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
    import patch_amp as pa
    b = pa.get_entry_swapped(pa.load_l6ia_from_any(hxf)[0], 0)
    segs, off = [], 0x34
    for _ in range(struct.unpack_from("<I", b, 16)[0]):
        slen, dst, nxt = struct.unpack_from("<3I", b, off)
        segs.append((dst, bytes(b[off + 12:off + 12 + slen])))
        off = nxt

    def rd(va, n):
        return next(s[va - d:va - d + n] for d, s in segs if d <= va and va + n <= d + len(s))
    assert rd(t.SITE, 8) == t.STOCK
    # the tuner's bl at TUNER_RET - 5 targets SITE
    h1, h2 = struct.unpack("<HH", rd(t.TUNER_RET - 5, 4))
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    imm = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    imm -= (1 << 25) if s else 0
    assert (h1 & 0xF800) == 0xF000 and (h2 & 0xD000) == 0xD000 and t.TUNER_RET - 1 + imm == t.SITE
    # the per-DSP state as the routine itself reaches it: r6 = 0x2813c554() = *DSPMGR (its literal at 0x2813c560), then
    # add.w r3,r6,#0x5000; ldr r1,[r3,#0x5c]; movw r3,#0xb424 (the stride)
    assert struct.unpack("<I", rd(0x2813C560, 4))[0] == t.DSPMGR
    assert rd(0x2814752E, 4) == bytes.fromhex("06f5a043") and rd(0x28147534, 2) == bytes.fromhex("d96d")
    assert rd(0x28147538, 4) == bytes.fromhex("4bf22443")
    # Trails: the tuner reads setting 0x85 (133) into [sp,#8] (add r1,sp,#8; movs r0,#0x85; bl at 0x280dfd30), its value
    # word [sp,#0xc], and tests it right after the call to SITE (ldr r3,[sp,#0xc]; cmp r3,#0; beq: the Trails-off mute)
    assert rd(0x280DFD2C, 4) == bytes.fromhex("02a98520") and rd(t.TUNER_RET - 1, 4) == bytes.fromhex("039b002b")
    return "stock site, tuner call, Trails word and state table checked"


def main():
    skips = cases = 0
    for dsp in (0, 1):
        for lr in (t.TUNER_RET, OTHER_CALLER):
            for out_a, out_b in ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (1, 3), (1, 4), (9, 2), (0, 1),
                                 (0, 5), (1, 2), (5, 4)):
                for in_a, in_b in ((0, 0), (14, 0), (0, 14), (1, 1)):
                    for trails in (1, 0, 2):
                        skips += check_case(dsp, lr, out_a, out_b, in_a, in_b, trails)
                        cases += 1
    assert skips == 2 * 8                   # dsp 1, tuner, Trails 1 or 2, 8 feeding routings with no path 2 input
    for case in ((1, t.TUNER_RET & ~1, 2, 0, 0, 0), (1, t.TUNER_RET, 2, 0, 0, 0, 1, 0), (1, t.TUNER_RET, 0, 4, 0, 0, 0)):
        assert not check_case(*case)        # no Thumb bit in lr; a null DSP manager; Trails off: stock
        cases += 1
    mu = run(1, t.TUNER_RET, 2, 0, 0, 0, wrap=0x1001F000, until=t.TUNER_RET & ~1)   # another base: position independent
    assert mu.reg_read(UC_ARM_REG_PC) == t.TUNER_RET & ~1 and mu.reg_read(UC_ARM_REG_R0) == 0
    assert t.site_patch(WRAP) == struct.pack("<HHI", 0xF8DF, 0xF000, WRAP | 1)
    print("tuner_trails OK:", cases, "cases,", skips, "skip;", stock_checks())


if __name__ == "__main__":
    main()
