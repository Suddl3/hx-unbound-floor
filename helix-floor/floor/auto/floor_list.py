"""The NAM list's names and tabs on the Floor without a restart (floor_look.py, after it wrote the capture slots' kinds).

The list's module (m4/amp_list.s) reads the kinds from the card once a start, then writes the list once. m4/list_again.s,
uploaded to RAM and called once, puts back the few words that say it has, and the module's own next tick (about 10 ms) does
both again: the kinds, the captures as the name cache has them now, the order, the tabs. Nothing is installed, and the
Floor's own code does all of the writing.

It is done only where the module on the Floor is this repo's: its code is compared first, by the Floor's own check
(floor_check.py), and any other firmware is left alone. The routine looks at the Floor once more itself, with interrupts
masked: the home view shown, the model list closed, the wheel between two steps, no model waiting for a press. When that
does not come within ASK seconds (Busy), it can be asked again later: the live look does (floor_look.py Live.watch_list).
When anything is not as expected, the list is left as it is and comes at the next start.
"""
import struct
import time

import amp_list
import floor_emmc
import floor_refresh
from floor_refresh import Unknown, copy, holds

AT = 0x29F02C00                         # free SDRAM: list_again.s, during a call (FIRMWARE_MAP list-again-stub)
SAID = floor_emmc.RESULT + 0x38         # its result, behind floor_refresh.WORDS' two: the check's answers show it
PENDING = floor_emmc.PENDING
DONE, FIRST, UNKNOWN, NOT_NOW = 1, 2, -1, -2            # what it says (m4/list_again.s)
CHIP = 0x10011870, 0x10020000           # the on-chip RAM our builds' modules are in: nothing else is read as one
STEP, ASK, WAIT = 0.1, 3.0, 3.0         # s between two tries; for how long it is asked again; how long the list may take
# m4/list_again.s assembled (tests/test_floor_list.py compares)
CODE = bytes.fromhex(
    "f0b52b4ceff3108572b60026a06ab8b3012839d121480068012838d120480068c00734d1d4f8f80088bb1e4801681e4a914203d14179"
    "8279114328d11b4f3868d7f830116268a368904202d1994208d01ae0d4f800c0604516d1d4f82cc0614512d1c7f83031bff35f8f3a60"
    "e662c4f8fc60e6652666bff35f8fa662012008e0e6652666022004e06ff0000001e06ff001000849086085f31088f0bd1cc218285853"
    "17281000052842525731e84213280000000000000000")


class Busy(Unknown):
    """The list is in use, or the home screen is not shown: nothing was done, and it can be asked again."""


def wanted(header):
    """The 128 kinds the Floor takes from the icon store header (its first sectors), or None: it takes none from this one."""
    if len(header) < amp_list.KSECS * 512 or header[:4] != b"HXPI" \
            or not struct.unpack_from("<H", header, amp_list.NAM_MARK)[0]:
        return None
    return bytes(b if b <= 4 else 0 for b in header[amp_list.KIND_TAB:amp_list.KIND_TAB + amp_list.MAXN])


def words(p, *at):
    """Words of the Floor's on-chip RAM (two at most)."""
    for k, addr in enumerate(at):
        copy(p, addr, 4, floor_refresh.WORDS + 4 * k)
    slots = p.checker.ask(floor_refresh.WORDS, 0)[1]
    return struct.unpack_from(f"<{len(at)}I", slots, floor_refresh.WORDS - floor_emmc.SLOTS_AT)


def find(p):
    """Where the list's data (al_data) is on this Floor. Unknown: the module there is not this repo's, or there is none."""
    code, syms = amp_list.load()
    amp_list.check_layout(code, syms)
    assign, = words(p, amp_list.ASSIGN_WORD)
    base = (assign & ~1) - syms["al_assign"]
    if not assign & 1 or base % 4 or not CHIP[0] <= base <= CHIP[1] - len(code):
        raise Unknown("no NAM list in this firmware")
    copy(p, base, syms["al_data"], floor_emmc.BUF)
    if not holds(p, floor_emmc.BUF, code[:syms["al_data"]]):
        raise Unknown("another firmware's NAM list")
    return base + syms["al_data"]


def kinds_are(p, data, kinds):
    copy(p, data + amp_list.D["KINDS"], amp_list.MAXN, floor_emmc.BUF)
    return holds(p, floor_emmc.BUF, kinds)


def ask(p, data, seconds=None):
    """The routine, called until the Floor is where the list may be written again. -> its result word."""
    code = CODE[:-8] + struct.pack("<2I", data, SAID)
    p.write_bulk(AT, code)
    if not holds(p, AT, code):
        raise Unknown("the routine did not arrive")
    end = time.monotonic() + (ASK if seconds is None else seconds)
    while True:
        p.write(SAID, struct.pack("<I", PENDING))
        p.call(AT)
        said, = struct.unpack_from("<i", p.checker.ask(SAID, 0)[1], SAID - floor_emmc.SLOTS_AT)
        if said != NOT_NOW or time.monotonic() >= end:
            return said
        p.ctl.ed.idle(STEP)


def again(p, header, seconds=None):
    """After the card's icon store header (its first sectors: header) was written. -> "same": the list has these kinds;
    "live": it was written with them just now; "next-open": it is when the home screen is shown next. Busy: not now (after
    seconds of asking, default ASK); Unknown: at the Floor's next start."""
    kinds = wanted(header)
    if kinds is None:
        return "same"
    if getattr(p, "checker", None) is None:
        raise Unknown("the Floor's own check is not there")
    data = find(p)
    state = data + amp_list.D["STATE"]
    if words(p, state) == (1,) and kinds_are(p, data, kinds):
        return "same"
    said = ask(p, data, seconds)
    if said == NOT_NOW:
        raise Busy("the NAM list is in use")
    if said not in (DONE, FIRST):
        raise Unknown("a NAM list as this does not know it" if said == UNKNOWN else "the routine did not run")
    end = time.monotonic() + WAIT
    while words(p, state) == (0,):
        if time.monotonic() >= end:
            return "next-open"
        p.ctl.ed.idle(STEP)
    if words(p, state) != (1,) or not kinds_are(p, data, kinds):
        raise Unknown("the NAM list did not take the kinds")
    return "live"
