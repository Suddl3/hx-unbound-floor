"""bg_store and stage_art pack whole pictures at a time: every byte is what the sums for each pixel give."""
import random
import struct
import sys
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helix-floor" / "floor"))
import bg_store  # noqa: E402
import stage_art  # noqa: E402


def word(r, g, b):
    return struct.pack("<H", r << 10 | g << 5 | b)


def noise(size, seed):
    return Image.frombytes("RGBA", size, random.Random(seed).randbytes(4 * size[0] * size[1]))


def pixels(img):
    return [img.getpixel((x, y)) for y in range(img.height) for x in range(img.width)]


@pytest.mark.parametrize("size", [(1, 1), (3, 5), (37, 41), (64, 64)])
@pytest.mark.parametrize("corner", [(0, 0), (1, 2), (7, 3)])
def test_a_background_is_dithered_by_its_place(size, corner):
    img, (x0, y0) = noise(size, 1).convert("RGB"), corner
    want = b""
    for i, rgb in enumerate(pixels(img)):
        y, x = divmod(i, img.width)
        step = bg_store.BAYER4[(y + y0) & 3][(x + x0) & 3] // 2
        want += word(*(min(31, min(255, v + step) // 8) for v in rgb))
    assert bg_store.rgb555(img, x0, y0) == want


@pytest.mark.parametrize("size", [1, 7, 48])
def test_a_cutout_marks_its_see_through_pixels(size):
    img = noise((60, 50), 2)
    small = pixels(img.resize((size, size), Image.LANCZOS))
    want = b"".join(struct.pack("<H", 0x8000) if a < 128 else word(r >> 3, g >> 3, b >> 3) for r, g, b, a in small)
    assert bg_store.cutout(img, size) == want


def test_a_cutout_changes_at_half_see_through():
    img = Image.new("RGBA", (2, 2))
    for at, alpha in (((0, 0), 127), ((1, 0), 128), ((0, 1), 0), ((1, 1), 255)):
        img.putpixel(at, (255, 255, 255, alpha))
    assert struct.unpack("<4H", bg_store.cutout(img, 2)) == (0x8000, 0x7FFF, 0x8000, 0x7FFF)


def test_an_icon_stands_on_black():
    img = noise((50, 60), 3)
    black = Image.new("RGBA", img.size, (0, 0, 0, 255))
    black.alpha_composite(img)
    small = pixels(black.convert("RGB").resize((36, 36), Image.LANCZOS))
    assert stage_art.rgb555(img, 36) == b"".join(word(r >> 3, g >> 3, b >> 3) for r, g, b in small)
