#!/usr/bin/env python3
"""stage_usb_fix.py in.l6ia out.l6ia | --check image: two faults of Line 6's in the audio core's USB code, fixed.

Both show only while an editor session is open (docs/STOCK_USB.md).

The stall (USB stops for about 5 s): the USB interrupt reports a control request again when another USB interrupt comes before the control
task has read it. The task answers twice, and waits for ever for the second answer to be fetched. Fix: a request counts only while the
controller still holds it (ENDPTSETUPSTAT bit 0). In the place of the request reader and of the two checks for "one more request".

The click (USB playback): the I2S interrupt has only one word's time (2.6 us) before the hardware sends a word of its own, and the USB
interrupt keeps it out for longer. Fix: two words more in the queue (7.8 us), and the USB interrupt lets it through between two packets.
44 bytes in an empty stretch, four calls to them.

Every byte that changes is in Entry 0's audio core segment, whose size stays. Each place must hold the stock bytes, or the stage refuses it.
It runs last, on the finished image: the metronome appends to the same segment."""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS                               # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia                                              # noqa: E402
import patch_amp as pa                                   # noqa: E402
import stage_main                                        # noqa: E402
from arm_guards import Asm, ldr_imm, lsls, movs          # noqa: E402

M0 = 0x20000000                                          # the audio core's program: a segment of Entry 0 (USB, I2S)
USB, SETUPSTAT = 0x40006140, 0x6C                        # USB0 USBCMD; + 0x6C = ENDPTSETUPSTAT


def h(*halfwords):
    return struct.pack(f"<{len(halfwords)}H", *halfwords)


def str_imm(rt, rn, off):
    return 0x6000 | (off // 4) << 6 | rn << 3 | rt


# the stall: the request reader (rewritten in its place), its only caller, the two "one more request?" checks, the end of the task's turn
READ, READ_LEN, READ_SHA, READ_CALL = 0x2000137C, 100, "decf7f5561cf24c9", 0x20001A82
CHECKS, CHECK_WAS, TASK_END = (0x200019BA, 0x200019EC), h(0x782B, 0x2B00), 0x200019E2       # (ldrb r3, [r5]; cmp r3, #0)
# the click: the new code and the empty stretch it is in; a finished packet from / to the computer; "any more work?"; the first frame mark
CODE, ROOM = 0x20000140, (0x20000128, 0x20000400)
DONE, AGAIN, MARK = (0x20001696, 0x20001700), 0x200015B4, 0x20004716


def reader():
    """-> (the bytes for the reader's place, the address of `pending`)."""
    a = Asm(READ)
    a.h(0xB530)                                          # push {r4, r5, lr}
    a.lit(4, "usb")
    a.h(ldr_imm(3, 4, SETUPSTAT))
    a.h(lsls(5, 3, 31))                                  # a request waiting on endpoint 0?
    a.b("eq", "none")
    a.h(str_imm(3, 4, SETUPSTAT))                        # from here on as stock: clear it, wait until it is clear
    a.label("clear")
    a.h(ldr_imm(3, 4, SETUPSTAT))
    a.h(0x2B00)                                          # cmp r3, #0
    a.b("ne", "clear")
    a.h(movs(1, 0xA6))
    a.h(lsls(1, 1, 1))
    a.h(0x5840)                                          # ldr r0, [r0, r1]: the queue heads (+0x14C); endpoint 0's
    a.h(movs(5, 0x80))
    a.h(lsls(5, 5, 6))                                   # the "tripwire" bit (0x2000): goes off when a new request comes
    a.label("copy")
    a.h(ldr_imm(3, 4, 0))
    a.h(0x432B)                                          # orrs r3, r5
    a.h(str_imm(3, 4, 0))
    a.h(ldr_imm(3, 0, 0x28))
    a.h(str_imm(3, 2, 0))
    a.h(ldr_imm(3, 0, 0x2C))
    a.h(str_imm(3, 2, 4))
    a.h(ldr_imm(3, 4, 0))
    a.h(0x422B)                                          # tst r3, r5
    a.b("eq", "copy")
    a.h(0x43AB)                                          # bics r3, r5
    a.h(str_imm(3, 4, 0))
    a.h(0xBD30)                                          # pop {r4, r5, pc}
    a.label("none")                                      # nothing to read: answer nothing
    a.h(0xBC30)                                          # pop {r4, r5}
    a.h(0xB001)                                          # add sp, #4 (the return address)
    a.lit(3, "end")
    a.h(0x4718)                                          # bx r3: the task's end ("one more?", wait for the next event)
    a.label("pending")                                   # r3 (and Z): one more request; r0 (the interrupt state) stays
    a.h(0x782B)                                          # ldrb r3, [r5]: the flag
    a.h(0x2B00)                                          # cmp r3, #0
    a.b("eq", "out")
    a.lit(1, "usb")
    a.h(ldr_imm(1, 1, SETUPSTAT))
    a.h(movs(3, 1))
    a.h(0x400B)                                          # ands r3, r1
    a.h(0x702B)                                          # strb r3, [r5]: a second report of a request already read is dropped
    a.label("out")
    a.h(0x4770)                                          # bx lr
    a.align4()
    a.word("usb", USB)
    a.word("end", TASK_END | 1)
    out = a.assemble()
    assert len(out) <= READ_LEN, len(out)
    return bytes(out) + h(0x46C0) * ((READ_LEN - len(out)) // 2), a.labels["pending"]           # (nop: mov r8, r8)


def bl(at, to):
    off = to - (at + 4)
    s, i1, i2 = off >> 24 & 1, off >> 23 & 1, off >> 22 & 1
    return h(0xF000 | s << 10 | off >> 12 & 0x3FF, 0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | off >> 1 & 0x7FF)


def stall_places():
    """-> [(address, new bytes, the stock bytes, or the sha256 they start with)]"""
    body, pending = reader()
    return [(READ, body, READ_SHA)] + [(at, bl(at, pending), CHECK_WAS) for at in CHECKS]


LET_IN = h(0xB662, 0xF3BF, 0x8F6F, 0xB672)               # cpsie i; isb; cpsid i: whatever waits with a higher priority runs
WORDS = 3                                                # empty words at the first frame mark; the queue ends up 2 longer
DONE_STUB = h(0x005B, 0x50D1) + LET_IN + h(0x4770)       # lsls r3, r3, #1; str r1, [r2, r3] (stock's); let in; bx lr
AGAIN_STUB = LET_IN + h(0x22A2, 0x23A4, 0x4770)          # let in; movs r2, #0xa2; movs r3, #0xa4 (stock's); bx lr
MARK_STUB = (h(0x2000, 0x1F3B) + h(0x6018) * WORDS       # movs r0, #0; subs r3, r7, #4 (I2S TXFIFO); str r0, [r3] ...
             + h(0x6162, 0x68E3, 0x4770))                # str r2, [r4, #0x14]; ldr r3, [r4, #0xc] (stock's); bx lr


def click_places():
    again = CODE + len(DONE_STUB)
    mark = again + len(AGAIN_STUB)
    code = DONE_STUB + AGAIN_STUB + MARK_STUB
    assert ROOM[0] <= CODE and CODE + len(code) <= ROOM[1]
    return ([(CODE, code, bytes(len(code)))] + [(at, bl(at, CODE), h(0x005B, 0x50D1)) for at in DONE]
            + [(AGAIN, bl(AGAIN, again), h(0x22A2, 0x23A4)), (MARK, bl(MARK, mark), h(0x68E3, 0x6162))])


def is_stock(now, was):
    return hashlib.sha256(now).hexdigest().startswith(was) if isinstance(was, str) else now == was


def apply(e0, stall=True, click=True):
    """Entry 0 with the fixes in and its checksums right. (One of them alone: for the tests.)"""
    im = stage_main.Image(e0)
    for at, new, was in (stall_places() if stall else []) + (click_places() if click else []):
        assert is_stock(im.rd(at, len(new)), was), f"{at:#x} (audio core) is not stock's"
        im.wr(at, new)
    out = l6ia.fix_internal_crcs(bytes(im.b))
    assert len(out) == len(e0)
    return out


def check(e0):
    im = stage_main.Image(e0)
    for at, new, _ in stall_places() + click_places():
        assert im.rd(at, len(new)) == new, f"{at:#x} (audio core) is not the fixed one"


def apply_l6ia(src, dst):
    """src -> dst with only Entry 0 changed. -> the log line"""
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new = apply(e0)
    img = bytes(l6ia.rebuild_archive(data, {0: new})[0])
    n = len(l6ia.parse(data))
    assert len(img) == len(data) and pa.get_entry_swapped(img, 0) == new
    assert all(pa.get_entry_swapped(img, j) == pa.get_entry_swapped(data, j) for j in range(1, n)), "another entry changed"
    check(pa.get_entry_swapped(img, 0))
    with open(dst, "wb") as f:
        f.write(img)
    return f"USB fixes (the stall and the click with an editor connected): {sum(a != b for a, b in zip(e0, new))} bytes of the audio core"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--check" in sys.argv:
        check(pa.get_entry_swapped(pa.load_l6ia_from_any(args[0])[0], 0))
        print(f"USB fix check: {os.path.basename(args[0])}: the stall fix and the click fix are in")
        return
    if len(args) != 2:
        sys.exit(__doc__)
    print(f"{apply_l6ia(*args)}\nwrote {args[1]}")


if __name__ == "__main__":
    main()
