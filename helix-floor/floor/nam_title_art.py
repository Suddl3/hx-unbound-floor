#!/usr/bin/env python3
"""The NAM drawings (title_row.py puts them in every build): 1-bit masks, SIDE x SIDE, drawn here (no stock art).

    0..3  an amp box (handle, feet) with the type's word inside: Lite, Full, L16, L14 (title_row.AMP_IDS order)
    4     a stompbox (two knobs, a footswitch) with "NAM" across it
    5     the Pedal's title icon: a small stompbox without the word (_pedal_title)

The chain tile draws a mask over its 38 x 38 inside; a Look A model card takes the middle 36 x 36; the title draws
its own from pixel (1, 1), and a Pedal's icon in the Favorites list is the chain tile's. A mask is SIDE rows of ROW bytes, the leftmost pixel in a byte's top bit; MASKS of
them make m4/title_art.bin, which the build reads (the words need the font, so the file is made ahead of time):

    python nam_title_art.py --prebuild       write m4/title_art.bin (needs Roboto-Bold.ttf, LOOK_FONT)
    python nam_title_art.py OUT.png          a preview of the file, 8 times the size
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "m4", "title_art.bin")
SIDE, ROW = 38, 5
WORDS = ("Lite", "Full", "L16", "L14")
MASKS = len(WORDS) + 2
PEDAL_NAM, PEDAL = len(WORDS), len(WORDS) + 1
TEXT_PX = 12


def _font(px):
    from PIL import ImageFont                    # (the font look_header.font_path names: LOOK_FONT, else the user's Roboto Bold)
    path = os.environ.get("LOOK_FONT") or os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts",
                                                       "Roboto-Bold.ttf")
    return ImageFont.truetype(path, px)


def _word(d, text, cx, cy, px):
    f = _font(px)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text((cx - (r - l) / 2 - l, cy - (b - t) / 2 - t), text, font=f, fill=255)


def _amp(word):
    from PIL import Image, ImageDraw
    im = Image.new("L", (SIDE, SIDE))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((13, 5, 24, 10), radius=2, outline=255, width=2)          # the handle
    d.rectangle((2, 9, 35, 31), outline=255, width=2)                            # the box
    d.rectangle((5, 32, 9, 34), fill=255)                                        # the feet
    d.rectangle((28, 32, 32, 34), fill=255)
    _word(d, word, 18.5, 20.5, TEXT_PX)
    return im


def _pedal(nam):
    from PIL import Image, ImageDraw
    im = Image.new("L", (SIDE, SIDE))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 1, 31, 36), radius=3, outline=255, width=2)          # the body
    for cx in (13, 24):                                                          # the knobs
        d.ellipse((cx - 3, 5, cx + 3, 11), outline=255, width=1)
    d.ellipse((14, 25, 23, 34), outline=255, width=2)                            # the footswitch
    if nam:
        _word(d, "NAM", 18.5, 18, 10)
    return im


def _pedal_title():
    """The Pedal's title icon at its own size (the title icon's rect is 30 x 23, its pixel (x, y) is (x + 1, y + 1) here):
    16 x 20, its top at the top of the letters beside it and its right edge near them (Nick, 2026-12-23)."""
    from PIL import Image, ImageDraw
    im = Image.new("L", (SIDE, SIDE))
    d = ImageDraw.Draw(im)
    x, y = 14, 4
    d.rectangle((x, y, x + 15, y + 19), outline=255, width=2)                    # the body, its corners off
    for c in ((x, y), (x + 15, y), (x, y + 19), (x + 15, y + 19)):
        d.point(c, fill=0)
    for kx in (x + 4, x + 9):                                                    # the knobs
        d.rectangle((kx, y + 4, kx + 2, y + 6), fill=255)
    d.rectangle((x + 6, y + 12, x + 9, y + 15), fill=255)                        # the footswitch
    d.rectangle((x + 5, y + 13, x + 10, y + 14), fill=255)
    return im


def draw():
    """-> MASKS masks, each a list of SIDE rows of SIDE 0/1 values."""
    ims = [_amp(w) for w in WORDS] + [_pedal(True), _pedal_title()]
    return [[[1 if im.getpixel((x, y)) >= 128 else 0 for x in range(SIDE)] for y in range(SIDE)] for im in ims]


def pack(masks):
    out = bytearray()
    for m in masks:
        for row in m:
            v = 0
            for x in range(ROW * 8):
                v = v << 1 | (row[x] if x < SIDE else 0)
            out += v.to_bytes(ROW, "big")
    return bytes(out)


def load():
    """m4/title_art.bin -> MASKS masks (rows of 0/1)."""
    b = open(BIN, "rb").read()
    assert len(b) == MASKS * SIDE * ROW, f"{BIN}: {len(b)} B"
    return [[[b[(k * SIDE + y) * ROW + x // 8] >> (7 - x % 8) & 1 for x in range(SIDE)] for y in range(SIDE)]
            for k in range(MASKS)]


def preview(path, masks, scale=8):
    from PIL import Image
    im = Image.new("RGB", ((SIDE + 2) * len(masks) * scale, (SIDE + 2) * scale))
    for k, m in enumerate(masks):
        for y in range(SIDE):
            for x in range(SIDE):
                if m[y][x]:
                    x0, y0 = ((SIDE + 2) * k + 1 + x) * scale, (1 + y) * scale
                    im.paste((239, 24, 33), (x0, y0, x0 + scale, y0 + scale))
    im.save(path)


if __name__ == "__main__":
    if sys.argv[1:] == ["--prebuild"]:
        open(BIN, "wb").write(pack(draw()))
        print(f"wrote {BIN}")
    elif len(sys.argv) == 2:
        preview(sys.argv[1], load())
    else:
        print(__doc__)
