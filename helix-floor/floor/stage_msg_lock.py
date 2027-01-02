#!/usr/bin/env python3
"""stage_msg_lock.py in.l6ia out.l6ia | --check image: one message at a time to each DSP.

A message to a DSP is several writes to the link (the header, the body, a stream in pieces of 512 bytes), and nothing in the stock firmware
keeps another task's message out from between them. The DSP then takes the second message for a part of the first. The NAM store makes that
likely: after every start it sends each stored capture to both DSPs, 8 KB in one message. A setting changed in those seconds can leave a path
silent until the next start (docs/DSP_MESSAGE_LOCK.md).

The fix: every sender goes through one table of functions. The table's copy here has a front for each function that sends: it takes the DSP's
lock (a stock mutex), calls the stock function and gives the lock back. Two entries stay stock's: the one that waits for a message from the
DSP (a lock there would stop every sender) and the link's hold switch (no message). AFB and the feed host call message 0x11's function by its
address; they get its front too.

The code, the table and the two locks are in the unused copy of the DSP program in segment 2. Each place must hold the stock bytes, or the
stage refuses it. It runs last, on the finished image."""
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

# the table of a DSP client's functions: its address is in one place, the client's constructor's literal
TABLE, LITERAL, N = 0x1000F1C8, 0x1000F164, 28
TABLE_SHA = "1991ac344893100b"
RECEIVE, HOLD, MSG11 = 0x38, 0x54, 0x5C                  # offsets: wait for a message; the hold switch; a stream (the captures)
CLIENT_1 = 0x281611D0 + 0x10                             # DSP 1's client (its context + 0x10); the other one is DSP 0's
LOCK, UNLOCK = 0x100891E8, 0x1008929C                    # stock's mutex {owner, count}: zeros are a free one; the same task may take it again
STOCK = ((LOCK, "f8b50746fff7f0fff0b9"), (UNLOCK, "70b50446fff78aff"), (0x1000F154, "034a81600023c0e90023"))
# the place: 512 bytes of the unused copy of the DSP program (segment 2), in no other feature's range
CODE, ROOM = 0x2807B000, 0x200
ROOM_SHA = "0710dc3102084eb5"


def h(*halfwords):
    return struct.pack(f"<{len(halfwords)}H", *halfwords)


def front(at, common, off):
    """movw ip, #off; b common"""
    d = (common - (at + 4 + 4)) // 2
    assert 0 <= off < 0x100 and -1024 <= d < 1024
    return h(0xF240, 0x0C00 | off, 0xE000 | d & 0x7FF)


def common():
    """ip: the function's place in the stock table. The caller's stack may hold two arguments more. 24 bytes more stack than stock's."""
    lit = 0x38                                           # where the literals start

    def ldr(rt, at, k):
        off = lit + 4 * k - ((at + 4) & ~3)
        return 0x4800 | rt << 8 | off // 4

    code = h(
        0xB57F,                                          # 00 push {r0-r6, lr}
        ldr(4, 0x02, 0),                                 # 02 ldr r4, =TABLE
        0xF854, 0x400C,                                  # 04 ldr.w r4, [r4, ip]       the stock function
        ldr(5, 0x08, 1),                                 # 08 ldr r5, =locks           DSP 0's
        ldr(1, 0x0A, 2),                                 # 0a ldr r1, =CLIENT_1
        0x4288,                                          # 0c cmp r0, r1
        0xD100,                                          # 0e bne 12
        0x3508,                                          # 10 adds r5, #8              DSP 1's
        0x4628,                                          # 12 mov r0, r5
        ldr(6, 0x14, 3),                                 # 14 ldr r6, =LOCK
        0x47B0,                                          # 16 blx r6
        0x4606,                                          # 18 mov r6, r0               0: taken
        0xBC0F,                                          # 1a pop {r0-r3}
        0xE9DD, 0xCE04,                                  # 1c ldrd ip, lr, [sp, #16]   the two words on the caller's stack
        0xE96D, 0xCE02,                                  # 20 strd ip, lr, [sp, #-8]!
        0x47A0,                                          # 24 blx r4
        0xB002,                                          # 26 add sp, #8
        0x4604,                                          # 28 mov r4, r0
        0xB916,                                          # 2a cbnz r6, 32              (not taken: nothing to give back)
        0x4628,                                          # 2c mov r0, r5
        ldr(3, 0x2E, 4),                                 # 2e ldr r3, =UNLOCK
        0x4798,                                          # 30 blx r3
        0x4620,                                          # 32 mov r0, r4
        0xBD70,                                          # 34 pop {r4-r6, pc}
        0xBF00)
    assert len(code) == lit
    return code


LITERALS = 5


def module():
    """-> (the bytes for CODE, the new table's entries, the address of the locks)"""
    size = len(common()) + 4 * LITERALS
    fronts = [4 * k for k in range(N) if 4 * k not in (RECEIVE, HOLD)]
    table = (CODE + size + 6 * len(fronts) + 3) & ~3
    locks = table + 4 * N
    code = common() + struct.pack("<5I", TABLE, locks, CLIENT_1, LOCK | 1, UNLOCK | 1)
    entry = {}
    for off in fronts:
        at = CODE + len(code)
        entry[off] = at | 1
        code += front(at, CODE, off)
    code += bytes(table - CODE - len(code))
    return code, entry, table, locks


def table_bytes(im):
    stock = im.rd(TABLE, 4 * N)
    assert sha(stock) == TABLE_SHA, f"{TABLE:#x}, the DSP client's table, is not stock's"
    _, entry, _, _ = module()
    return b"".join(struct.pack("<I", entry[o]) if o in entry else stock[o:o + 4] for o in range(0, 4 * N, 4))


def sha(b):
    return hashlib.sha256(b).hexdigest()[:16]


def by_address(im):
    """Where our own code names message 0x11's function (AFB, the feed host): every word with its address but the stock table's."""
    want, out = struct.pack("<I", struct.unpack("<I", im.rd(TABLE + MSG11, 4))[0]), []
    for _, at, n, dst, _ in stage_main.segments(im.b):
        seg = bytes(im.b[at:at + n])
        k = seg.find(want)
        while k >= 0:
            if dst + k != TABLE + MSG11:
                assert k % 4 == 0, f"{dst + k:#x}: message 0x11's address, but not in a word of its own"
                out.append(dst + k)
            k = seg.find(want, k + 1)
    return out


def places(im):
    """-> [(address, new bytes)] for an image that the stage has not changed yet"""
    for at, want in STOCK:
        assert im.rd(at, len(want) // 2).hex() == want, f"{at:#x} is not stock's"
    assert sha(im.rd(CODE, ROOM)) == ROOM_SHA, f"{CODE:#x}..{CODE + ROOM:#x}, the place of the message lock, is not free"
    assert im.rd(LITERAL, 4) == struct.pack("<I", TABLE), f"{LITERAL:#x} no longer names the stock table"
    code, entry, table, locks = module()
    body = code + table_bytes(im) + bytes(16)
    assert table + 4 * N == locks and locks + 16 == CODE + len(body) <= CODE + ROOM
    return ([(CODE, body), (LITERAL, struct.pack("<I", table))]
            + [(at, struct.pack("<I", entry[MSG11])) for at in by_address(im)])


def apply(e0):
    """-> (Entry 0 with the lock in and its checksums right, [the addresses of the feeders' words])"""
    im = stage_main.Image(e0)
    todo = places(im)
    for at, new in todo:
        im.wr(at, new)
    out = l6ia.fix_internal_crcs(bytes(im.b))
    assert len(out) == len(e0)
    return out, [at for at, _ in todo[2:]]


def check(e0):
    im = stage_main.Image(e0)
    code, _, table, _ = module()
    assert im.rd(CODE, len(code)) == code and im.rd(table, 4 * N + 16) == table_bytes(im) + bytes(16), "the message lock's code is not in"
    assert im.rd(LITERAL, 4) == struct.pack("<I", table), "the DSP clients still get the stock table"
    assert not by_address(im), "a sender still calls message 0x11's function by its address"


def apply_l6ia(src, dst):
    """src -> dst with only Entry 0 changed. -> the log line"""
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new, at = apply(e0)
    assert at or os.environ.get("NAM_STORE_CMD") != "1", "a build with the store, but nothing in it calls message 0x11's function"
    img = bytes(l6ia.rebuild_archive(data, {0: new})[0])
    n = len(l6ia.parse(data))
    assert len(img) == len(data) and pa.get_entry_swapped(img, 0) == new
    assert all(pa.get_entry_swapped(img, j) == pa.get_entry_swapped(data, j) for j in range(1, n)), "another entry changed"
    check(pa.get_entry_swapped(img, 0))
    with open(dst, "wb") as f:
        f.write(img)
    return (f"message lock: one message at a time to each DSP; the captures' feed goes through it at "
            f"{', '.join(hex(a) for a in at) or 'no place (no store in this build)'}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--check" in sys.argv:
        check(pa.get_entry_swapped(pa.load_l6ia_from_any(args[0])[0], 0))
        print(f"message lock check: {os.path.basename(args[0])}: in")
        return
    if len(args) != 2:
        sys.exit(__doc__)
    print(f"{apply_l6ia(*args)}\nwrote {args[1]}")


if __name__ == "__main__":
    main()
