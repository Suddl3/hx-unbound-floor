"""New pictures on the Floor's screen without a restart: the last step of a send (floor_look.py).

The firmware reads the picture stores' headers and the scene table once a start and keeps, in the Focus module's own words, that it
has (m4/focus_emmc.s fe_state, fe_cached, fe_bgcached, fe_sbstate; fi_state for the chain icons, which it holds in RAM with
their pictures). With those words as they are after a start, the next paint reads all of it from the card again. The block
table's copy is written itself, as a look does: its module keeps its word elsewhere.

The words are written only where the module on the Floor is this repo's: the code that reads them is compared first, and any
other firmware is left alone. Everything is compared by the Floor's own check (floor_check.py): a few milliseconds, no peek
window, nothing read from the card. Without that check nothing is done, and the Floor needs its restart as before.
The NAM list (its names and tabs, m4/amp_list.s) is floor_list.py's.
"""
import struct
import zlib

import floor_emmc
import focus_emmc

CHECKED = 0x62C                         # m4/focus_emmc.bin up to here is the same in every build, and reads the words:
FE_STATE, FI_STATE = 0x9B4, 0x888       # fe_state (then fe_cached, fe_bgcached, fe_sbstate) and fi_state
IDS = FE_STATE + 16, 12                 # nam_ids, right behind them
WORDS = floor_emmc.RESULT + 0x30        # where the Floor puts copies of the words: the check's answers show them
MOST, PIECE = 10230, 512                # sectors of icons the firmware takes (MAXSEC); of one read here
STEP, WAIT = 0.1, 3.0                   # s between two looks at whether the Floor has read them, and for how long


class Unknown(Exception):
    """Not a Floor this may be done on."""


def holds(p, addr, data):
    """Whether the Floor's SDRAM has data at addr."""
    return p.checker.ask(addr, len(data))[0] == zlib.crc32(data)


def copy(p, addr, length, to):
    """The Floor copies length bytes of its on-chip RAM (which neither a window nor the check shows) to SDRAM."""
    code = bytearray(floor_emmc.copy_stub(floor_emmc.BUF, length))
    struct.pack_into("<3I", code, 24, to, addr, addr + length)
    p.write_bulk(floor_emmc.COPY, bytes(code))
    if not holds(p, floor_emmc.COPY, bytes(code)):
        raise Unknown("the copy stub did not arrive")
    p.call(floor_emmc.COPY)


def states(p):
    """(fe_state, fi_state): 0 not read, 1 read, 2 no store."""
    for k, at in enumerate((FE_STATE, FI_STATE)):
        copy(p, focus_emmc.VA + at, 4, WORDS + 4 * k)
    slots = p.checker.ask(WORDS, 0)[1]
    return struct.unpack_from("<2I", slots, WORDS - floor_emmc.SLOTS_AT)


def block_table(p, look, blt):
    """The block table's RAM copy made blt, where the firmware has one: no entry counts while they are written."""
    if holds(p, look.BLT, blt[:4]) and holds(p, look.BLT + 6, blt[6:8]) and not holds(p, look.BLT, blt):
        p.write(look.BLT + 4, bytes(2))
        p.write_bulk(look.BLT + 8, blt[8:])
        p.write(look.BLT + 4, blt[4:6])


def small_pictures(p, look, icons):
    """The icon store into its place in RAM, as the chain's first paint does (m4/focus_emmc.s fh_icons, with its limit): the
    title and the lists take their small pictures there, and with Focus View on the chain is not painted."""
    count, each = struct.unpack_from("<2H", icons, 12)
    first, = struct.unpack_from("<I", icons, 8)
    head = len(icons) // 512
    if count * each > MOST:
        raise Unknown("more icons than the firmware loads")
    parts = [(look.ICON_RAM + len(icons) + 512 * k, first + k, min(PIECE, count * each - k)) for k in range(0, count * each, PIECE)]
    for to, sector, n in [*parts, (look.ICON_RAM, look.fea.ICON_STORE, head)]:        # (the header last)
        code = bytearray(floor_emmc.stub(sector, n))
        struct.pack_into("<I", code, 24, to)
        p.write_bulk(floor_emmc.STUB, bytes(code))
        p.write(floor_emmc.RESULT, struct.pack("<I", floor_emmc.PENDING))
        if not holds(p, floor_emmc.STUB, bytes(code)):
            raise Unknown("the read stub did not arrive")
        p.call(floor_emmc.STUB)
        said, = struct.unpack_from("<i", p.checker.ask(WORDS, 0)[1], floor_emmc.RESULT - floor_emmc.SLOTS_AT)
        if said < 0 or said == floor_emmc.PENDING:
            raise Unknown(f"the icons were not read ({said})")


def show(p, look, tables):
    """After a finished send. look: the floor_look module; tables: {name: bytes} of the plan's tables, as they are on the
    card now. -> what Focus View's pictures and the chain icons do now, in a look event's words: "live", "next-open" (read
    when they are next drawn) or "restart"."""
    ours, va, buf = focus_emmc.load(), focus_emmc.VA, floor_emmc.BUF
    if getattr(p, "checker", None) is None:
        raise Unknown("the Floor's own check is not there")
    copy(p, va, len(ours), buf)
    ids, n = IDS
    if not holds(p, buf, ours[:CHECKED]) or not holds(p, buf + ids, ours[ids:ids + n]):
        raise Unknown("another firmware's Focus module")
    look.paint_stub(p)
    if not holds(p, look.PAINT_STUB, look.PAINT_CODE):
        raise Unknown("the paint stub did not arrive")
    if "block table" in tables:
        block_table(p, look, tables["block table"])
    p.patch_atomic(va + FE_STATE, struct.pack("<4I", 0, 0xFFFFFFFF, 0xFFFFFFFF, 0))
    p.patch_atomic(va + FI_STATE, bytes(4))
    look.paint(p, "layer")
    for _ in range(round(WAIT / STEP)):
        p.ctl.ed.idle(STEP)
        fe, fi = states(p)
        if fe or fi:                        # (one of the two is on the screen; on another page neither)
            break
    hdr, icons, rows = tables["header"], tables.get("icon header"), look.LOOK_A_ROWS_AT
    if fe == 1 and not fi and icons is not None:
        small_pictures(p, look, icons)
        look.paint(p, "layer")
    same = holds(p, look.HDR, hdr[:rows]) and holds(p, look.HDR + rows + 2, hdr[rows + 2:])     # (Look A changes the rows)
    return (kind(fe, same), "next-open" if icons is None else kind(fi, holds(p, look.ICON_RAM, icons)))


def kind(state, same):
    return "next-open" if state == 0 else "live" if state == 1 and same else "restart"
