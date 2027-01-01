#!/usr/bin/env python3
"""Build tag (helix-floor/docs/BUILD_TAG.md): show which test build is installed, text only.
Ported from helix-floor-nam-lite (passed on the unit there since GK5, 2026-11-22), without its GK18 probe case.

Entry 0 (Entry 1 stays stock), two strings rewritten in place within their stock bytes:
  boot screen     the grey label "Firmware" (0x28114f60, 12 bytes)   -> TAG
                  ("GK5" + the stock white "Version 3.80.0-7d01f5e")
  Global Settings "Firmware Version %01d.%02d.%01d%c" (0x280c422c, 37 bytes)
                  -> "TAG Firmware %01d.%02d.%01d%c" ("GK5 Firmware 3.80.0-7d01f5e")
The version numbers and the build hash "7d01f5e" (4 references, maybe what USB reports) are untouched.
Same printf conversions in the same order. Each string has one literal reference (checked), and no
word in the image points inside either string.

usage: stage_build_tag.py <in.l6ia> <out.l6ia> --tag TAG
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402

E_MAIN, E_COPY = 0, 1
BOOT = (0x28114f60, b"Firmware\0\0\0\0", 0x281155ec)
FMT_STOCK = b"Firmware Version %01d.%02d.%01d%c\0\0\0"
SETTINGS = (0x280c422c, FMT_STOCK, 0x280c443c)
HASH = (0x280c4250, b"7d01f5e\0")
MAX_TAG = 9                                   # the Global Settings format string: tag + 26 must stay under its 36 bytes


def words_equal(im, value):
    """Virtual addresses of every aligned word in the image equal to value."""
    out = []
    for _, p, ln, d, _ in im.segs:
        for o in range(0, ln - 3, 4):
            if struct.unpack_from('<I', im.b, p + o)[0] == value:
                out.append(d + o)
    return out


def words_inside(im, lo, hi):
    out = []
    for _, p, ln, d, _ in im.segs:
        for o in range(0, ln - 3, 4):
            v = struct.unpack_from('<I', im.b, p + o)[0]
            if lo < v < hi:
                out.append((d + o, v))
    return out


def check_tag(tag):
    assert 1 <= len(tag) <= MAX_TAG, f"tag must be 1..{MAX_TAG} characters"
    assert re.fullmatch(r"[A-Za-z0-9 ._+-]+", tag), "tag: letters, digits, space . _ + - only"


def apply(e0, tag):
    check_tag(tag)
    import stage_main as smain           # here, not at import: build_floor2 calls check_tag before its stages,
    im = smain.Image(e0)                 # and stage_main must not be loaded that early (it asserts so)
    for va, stock, ref in (BOOT, SETTINGS):
        assert im.rd(va, len(stock)) == stock, f"stock bytes at {va:#x}"
        assert words_equal(im, va) == [ref], f"references to {va:#x}: {words_equal(im, va)}"
        assert not words_inside(im, va, va + len(stock)), f"a pointer into {va:#x}"
    assert im.rd(HASH[0], len(HASH[1])) == HASH[1], "the build hash"
    boot = tag.encode('ascii')
    fmt = tag.encode('ascii') + b" Firmware %01d.%02d.%01d%c"
    for (va, stock, _), new in ((BOOT, boot), (SETTINGS, fmt)):
        assert len(new) < len(stock)
        im.wr(va, new + b"\0" * (len(stock) - len(new)))
    # what changed: only those bytes; the conversions as stock
    assert re.findall(rb"%0\dd|%c", fmt) == re.findall(rb"%0\dd|%c", FMT_STOCK)
    a, b = bytes(e0), bytes(im.b)
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    allowed = set()
    for va, stock, _ in (BOOT, SETTINGS):
        f = im.fo(va, len(stock))
        allowed |= set(range(f, f + len(stock)))
    assert len(a) == len(b) and set(diff) <= allowed, "bytes outside the two strings changed"
    return b, fmt


def main():
    args = [x for x in sys.argv[1:]]
    tag = args[args.index("--tag") + 1]
    src, dst = [x for i, x in enumerate(args) if not x.startswith("--") and (i == 0 or args[i - 1] != "--tag")]
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, E_MAIN)
    new0, fmt = apply(e0, tag)
    img, _, _ = l6ia.rebuild_archive(data, {E_MAIN: new0})
    assert pa.get_entry_swapped(img, E_COPY) == pa.get_entry_swapped(data, E_COPY), "Entry 1 changed"
    got = pa.get_entry_swapped(img, E_MAIN)            # (the rebuild refreshes header bytes 8..11, a checksum)
    assert len(got) == len(new0) and got[:8] == new0[:8] and got[12:] == new0[12:]
    for k in range(2, 16):
        try:
            assert pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k), f"Entry {k} changed"
        except IndexError:
            break
    open(dst, "wb").write(img)
    print(f"build tag: boot screen label 'Firmware' -> {tag!r}; Global Settings -> {fmt.decode()!r}")
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
