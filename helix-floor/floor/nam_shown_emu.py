"""For the emulator tests of the capture pictures: the title row's module at its place (title_row.HOME; the picture module
calls its tr_shows) and the capture store's state as the firmware keeps it: the state block's magic, the name cache and
the version tables."""
import struct

import io_art
import nam_afb
import nam_store as NS
import title_row as TR

KIND = {"full": (1, 0), "lite": (2, 0), "l16": (2, 1), "l14": (2, 2), "pedal": (3, 0)}     # (kind, layer class)
# the capture a number must hold to be each NAM block's own (ir_filter.KTAB: a Lite block's own class only), by preset id
PLAYS = {380: ("lite",), 516: ("l16",), 572: ("l14",), 768: ("pedal",), 383: ("full",), 517: ("full",)}


def word(what, named=True):
    """A name cache entry's word: what the number holds: a KIND, "empty", or None (not read yet)."""
    if what is None:
        return 3 << 8
    if what == "empty":
        return NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["EMPTY"]
    kind, cls = KIND[what]
    return (NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED" if named else "NONAME"] |
            kind - 1 << NS.TITLE_KIND_SHIFT | cls << NS.TITLE_CLASS_SHIFT)


def store(uc, holds, versions=(), named=True, unscanned=()):
    """The store's state: {Model number: word()'s what}, every other number empty; versions: {number: places};
    unscanned: the numbers whose versions are not read yet."""
    uc.mem_write(nam_afb.VT + 0x180, sum(1 << n - 1 for n in unscanned).to_bytes(16, "little"))
    uc.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC))
    versions = dict(versions)
    for n in range(1, 129):
        uc.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", word(holds.get(n, "empty"), named)))
        uc.mem_write(nam_afb.VT + n - 1, bytes([sum(1 << k for k in versions.get(n, ()))]))


def module(uc):
    """The title row's module and the inputs' and outputs' pictures (io_art.py: the selected block's description comes from
    there), at 0x28030000.. (mapped by the caller); without store() the build has no capture store."""
    uc.mem_write(TR.HOME, TR.blob())
    uc.mem_write(io_art.HOME, io_art.load()[:io_art.ART - io_art.HOME])
