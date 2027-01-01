#!/usr/bin/env python3
"""The fast memory a build leaves free, for the live tools' code of a picture send (auto/floor_unpack.py): the Floor runs code
from the on-chip RAM 3 to 6 times as fast as from SDRAM. Nothing of it is in the image. The tools know the place by the
code on both sides of it: [the place, [the address of SIDE bytes that end where the run starts, their CRC-32], [the address of
the SIDE bytes after the run, their CRC-32]] in floor_unpack.PLACES. A Floor that holds other code there has another build on it:
its place is not known then, and a send does without.

The tables' hole (fullnam_route.hole_start() .. image_hole_end) holds modules from its start up and from its end down, and
zeros between: the longest run of zeros in it. The place is the run's top SIZE bytes, right below a module's first byte, so
that zeros a module below ends with (its data) are not in it: at least MARGIN bytes of the run stay below the place. Zeros in
the image are not yet free on the Floor: a build's place goes into PLACES when nothing uses it at run time.

  fast_room.py IMAGE.hxf [...]     each image's place, as floor_unpack.PLACES has it
"""
import os
import re
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SIZE, MARGIN, ALIGN, SIDE = 0x800, 0x400, 0x10, 0x100


def find(data, start, end):
    """data: the bytes from the address start on, the hole's (up to end) and SIDE more. -> [place, [address, CRC-32], [address, CRC-32]], or None."""
    run = max(re.finditer(rb"\0+", data[:end - start]), key=lambda m: len(m[0]), default=None)
    if run is None:
        return None
    at = (start + run.end() - SIZE) & -ALIGN
    low, high = (start + run.start() & -4) - start - SIDE, run.end()        # (read by words)
    if at - MARGIN < start + run.start() or low < 0 or high + SIDE > len(data):
        return None
    return [at, *([start + k, zlib.crc32(data[k:k + SIDE])] for k in (low, high))]


def place(e0):
    """Entry 0 of a finished image -> find()'s, or None: no hole, or too little left of it."""
    sys.path[:0] = [p for p in (HERE,) if p not in sys.path]
    import fullnam_route as fr
    import stage_main as sm
    im = sm.Image(e0)
    try:
        start, end = fr.hole_start(), fr.image_hole_end(im)
    except AssertionError:
        return None
    return find(im.rd(start, end + SIDE - start), start, end)


def of(path):
    """place() of an .hxf or .l6ia file."""
    sys.path[:0] = [p for p in (HERE,) if p not in sys.path]
    import stage_main as sm
    data, _ = sm.pa.load_l6ia_from_any(path)
    return place(sm.pa.get_entry_swapped(data, sm.E_MAIN))


def main():
    for path in sys.argv[1:] or sys.exit(__doc__):
        at = of(path)
        print(f"{path}: " + ("none" if at is None else "[{:#x}, [{:#x}, {:#010x}], [{:#x}, {:#010x}]]".format(at[0], *at[1], *at[2])))


if __name__ == "__main__":
    main()
