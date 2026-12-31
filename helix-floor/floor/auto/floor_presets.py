"""What the Floor's stored presets are now, without reading them over the link: length, count of saves and a sum of the bytes of
each. Reads only.

The preset store is one file a place, 1024 of them. A file's number is setlist x 128 + the number command 0x01 gives with the preset's
name: not the place, once a setlist was reordered. The file's own checksum covers its length and count of saves only, so two presets
can have the same; the Floor works out a 64-bit sum of the content here (m4/preset_sums.s; total() is the same here). A preset whose three numbers are as they
were is as it was, and only the others have to be read (command 0x04, one by one).

One peek window brings all of them, and another reader's sectors with them (floor_look.py status --presets). Needs a firmware with
the poke command (HX Unbound), as floor_emmc.py.

  python auto/floor_presets.py OUT.json        {"presets": [null (an empty place) or [length, saves, sum], ... 1024]}
"""
import json
import os
import random
import struct
import sys
import time

import floor_emmc
import floor_peek

COUNT, GROUP = 1024, 16                 # places, and how many the Floor does in one call
AT = 0x29F02500                         # preset_sums.s, during a call
RESULTS = 0x29F02700                    # a word a call: this run's number, or below 0 an error; anything else: it did not run
OUT = floor_emmc.BUF                    # {length, saves, the sum's low and high word} of each
FREE = 0x29F44000                       # the presets are read to below here, one after another: a reader who shares the window goes behind
MUL = 0x915F77F5
WINDOW = 0x29F00000
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "m4", "preset_sums.bin"), "rb") as f:
    CODE = f.read()
assert len(CODE) % 4 == 0 and AT + len(CODE) <= RESULTS


def sums(p):
    """[None or (length, saves, sum)] by the file's number. SystemExit when the Floor did not do it."""
    code = work_out(p)
    peek = floor_peek.Peek(p.ctl)
    try:
        w = peek.window(WINDOW)
    finally:
        peek.close()
    return taken(code, {at: w[at - WINDOW:][:length] for at, length in places(code).items()})


def work_out(p):
    """The Floor works them out. The code as it was sent, with this run's number, for taken()."""
    put = p.write_bulk if getattr(p, "bulk", False) else p.write
    code = CODE[:-4] + struct.pack("<I", random.randrange(1, 1 << 31))      # (no earlier run's results are taken for this one's)
    put(AT, code)
    for group in range(COUNT // GROUP):
        p.call(AT, group)
    return code


def places(code):
    """{address: length} of what taken() needs of the window at WINDOW."""
    return {AT: len(code), RESULTS: 4 * (COUNT // GROUP), OUT: 16 * COUNT}


def taken(code, seen):
    """sums()'s answer. seen: {address: the bytes there} of places()."""
    if seen[AT] != code:
        raise SystemExit("the code did not arrive (a build without the poke?): nothing read")
    run, = struct.unpack("<I", code[-4:])
    for group, (said,) in enumerate(struct.iter_unpack("<i", seen[RESULTS])):
        if said != run:
            raise SystemExit(f"group {group} of the presets: " + (f"error {said}" if -1000 <= said < 0 else "the code did not run"))
    return [one if one[0] else None for one in struct.iter_unpack("<IIQ", seen[OUT])]


def save(path, got):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"presets": got}, f)


def total(data):
    """The sum of these bytes, as m4/preset_sums.s has it."""
    out, factor = 0, 1
    for (word,) in struct.iter_unpack("<I", data + bytes(-len(data) % 4)):
        factor = factor * MUL & 0xFFFFFFFF
        out += word * factor
    return out & 0xFFFFFFFFFFFFFFFF


def main():
    import floor_poke
    start, p = time.time(), floor_poke.Poke()
    try:
        got = sums(p)
    finally:
        p.close()
    save(sys.argv[1], got)
    print(f"{sum(one is not None for one in got)} presets of {COUNT} places, {time.time() - start:.1f} s")


if __name__ == "__main__":
    main()
