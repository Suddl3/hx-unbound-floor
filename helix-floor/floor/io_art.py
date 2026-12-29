"""Focus View's pictures of the inputs and outputs: our own line drawings, built into the firmware (every build with Focus
View's pictures, NAM_EMMC_ART=1). They need no picture store.

The drawings are made here, from lines and arcs, and nowhere else: `mask` draws one, `pack` packs it, and
m4/io_art.bin holds the module as the build writes it to HOME: the code (m4/io_art.c, at most ART - HOME bytes), then at
ART a byte for each choice (inputs 0..16, outputs 0..12: its drawing), two zeros, a word for each drawing (its offset from
ART) and the packed drawings.

After a change to a drawing: python io_art.py --art    (draws and packs them again; the code stays; needs no compiler)
After a change to m4/io_art.c: python io_art.py --build    (compiles it with zig's clang too: pip install ziglang)
--check: both again, compared with the committed file. --sheet out.png: a look at all of them (needs Pillow).

The place: segment 2's unused copy of the DSP program (FIRMWARE_MAP e2-copy), behind Look A's model cards. The picture module
(m4/focus_emmc.s, fe_io) calls the first instruction with r0 the frame and r1 the centre's row, and the second one (HOME + 4)
in place of the stock's description call: row B's own input and output then read as an input and an output, not as the split
and the merge whose positions they share. Tests: test_io_pictures.py.
"""
import hashlib
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BIN, SRC = os.path.join(HERE, "m4", "io_art.bin"), os.path.join(HERE, "m4", "io_art.c")
HOME, ART, END = 0x28035000, 0x28035400, 0x28040000
HOME_MD5 = "a97cc5046584efb4139ce35b852d2c50"      # 3.80.0's bytes at HOME..END (the DSP-program copy)

SIDE = 240                                      # a drawing's side in pixels; it is drawn on 100 units, 0 in the middle
WIDTH = 4.6                                     # the lines' width in those units
KINDS = ("none", "multi", "guitar", "aux", "variax", "mags", "mic", "return", "spdif", "usb", "outs", "path", "jack", "xlr",
         "send", "digital")
# the choices in the stock's order (its names: 0x28082e00 inputs, 0x28083240 outputs)
INPUTS = ("none", "multi", "guitar", "aux", "variax", "mags", "mic", "return", "return", "return", "return", "return",
          "return", "spdif", "usb", "usb", "usb")
OUTPUTS = ("none", "outs", "path", "path", "path", "jack", "xlr", "send", "send", "digital", "usb", "usb", "usb")


# ---- the drawings ----

def _bezier(p0, p1, p2, p3, n=40):
    return [tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
                  for a, b, c, d in zip(p0, p1, p2, p3)) for t in (i / n for i in range(n + 1))]


def _arc(cx, cy, r, a0, a1, n=60):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


class _Sheet:
    """A SIDE x SIDE sheet of ink, 0.0 .. 1.0 a pixel."""

    def __init__(self):
        self.px = [0.0] * (SIDE * SIDE)
        self.u = SIDE / 100

    def line(self, pts, w=WIDTH, ink=True):
        """Through the points, w wide with round ends and joints; ink False: takes away what is there."""
        q = [((x + 50) * self.u - 0.5, (y + 50) * self.u - 0.5) for x, y in pts]
        r = w * self.u / 2
        cover = {}
        for (x0, y0), (x1, y1) in zip(q, q[1:] or q):
            dx, dy = x1 - x0, y1 - y0
            n = dx * dx + dy * dy
            for y in range(max(0, int(min(y0, y1) - r - 1)), min(SIDE, int(max(y0, y1) + r + 3))):
                for x in range(max(0, int(min(x0, x1) - r - 1)), min(SIDE, int(max(x0, x1) + r + 3))):
                    t = min(1.0, max(0.0, ((x - x0) * dx + (y - y0) * dy) / n)) if n else 0.0
                    c = r + 0.5 - math.hypot(x - x0 - t * dx, y - y0 - t * dy)
                    if c > cover.get((x, y), 0.0):
                        cover[x, y] = min(1.0, c)
        for (x, y), c in cover.items():
            i = y * SIDE + x
            self.px[i] = max(self.px[i], c) if ink else min(self.px[i], 1.0 - c)

    def dot(self, x, y, r):
        self.line([(x, y)], 2 * r)

    def ring(self, x, y, r, w=WIDTH):
        self.line(_arc(x, y, r, 0, 360, 120), w)

    def box(self, x0, y0, x1, y1, r):
        q = []
        for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            q += _arc(cx, cy, r, a, a + 90, 16)
        self.line(q + q[:1])

    def head(self, x, y, dx, dy, r=11):
        """An arrow's head with its point at x, y."""
        a = math.atan2(dy, dx)
        side = [(x + r * math.cos(a + math.radians(t)), y + r * math.sin(a + math.radians(t))) for t in (140, -140)]
        self.line([side[0], (x, y), side[1]])

    def clear(self, pts):
        """Takes away what is inside the closed line through the points."""
        q = [((x + 50) * self.u - 0.5, (y + 50) * self.u - 0.5) for x, y in pts]
        for y in range(SIDE):
            cuts = sorted(x0 + (y - y0) * (x1 - x0) / (y1 - y0) for (x0, y0), (x1, y1) in zip(q, q[1:] + q[:1])
                          if (y0 <= y) != (y1 <= y))
            for a, b in zip(cuts[::2], cuts[1::2]):
                for x in range(max(0, math.ceil(a)), min(SIDE, math.floor(b) + 1)):
                    self.px[y * SIDE + x] = 0.0


def _guitar(dx, dy, scale):
    """An acoustic guitar's lines, turned to the right: the body first (closed), then neck, head, sound hole and bridge."""
    c, s = math.cos(math.radians(40)), math.sin(math.radians(40))
    half = _bezier((4, -10), (17, -13), (18, 0), (12.5, 6)) + _bezier((12.5, 6), (24, 13), (22, 36), (0, 36))
    lines = (half + [(-x, y) for x, y in reversed(half)], [(-4, -10), (-4, -34)], [(4, -10), (4, -34)],
             [(-4, -34), (-6.5, -45), (6.5, -45), (4, -34)], _arc(0, 7, 5, 0, 360, 40), [(-6.5, 24), (6.5, 24)])
    return [[(dx + scale * (x * c - y * s), dy + scale * (x * s + y * c)) for x, y in q] for q in lines]


def _draw(kind):
    s = _Sheet()
    if kind == "none":
        s.line([(-26, -26), (26, 26)])
        s.line([(26, -26), (-26, 26)])
    elif kind == "guitar":
        for q in _guitar(4, -1, 1):
            s.line(q)
    elif kind == "multi":                       # two of them, with a gap round the front one
        for q in _guitar(15, -5, 0.86):
            s.line(q)
        front = _guitar(-7, 5, 0.86)
        s.clear(front[0])
        for q in [front[0] + front[0][:1]] + front[1:4]:
            s.line(q, WIDTH + 8, ink=False)
        for q in front:
            s.line(q)
    elif kind == "aux":                         # a plug and its cable
        s.box(-12, -12, 16, 12, 5)
        s.line([(16, -6), (31, -6), (31, 6), (16, 6)])
        s.line([(31, 0), (41, 0)])
        s.line(_bezier((-12, 0), (-28, 0), (-26, 20), (-42, 20)))
    elif kind in ("variax", "mags"):            # a V, under a pickup for the magnetic ones
        y = 8 if kind == "mags" else 0
        s.line([(-30, y - 20), (-20, y - 20), (0, y + 16), (20, y - 20), (30, y - 20), (0, y + 31), (-30, y - 20)])
        if kind == "mags":
            s.box(-31, -35, 31, -21, 7)
            for i in range(6):
                s.dot(8 * i - 20, -28, 2.2)
    elif kind == "mic":
        s.box(-12, -40, 12, 8, 12)
        s.line(_arc(0, -4, 24, 0, 180))
        s.line([(0, 20), (0, 36)])
        s.line([(-15, 36), (15, 36)])
        s.line([(-12, -16), (12, -16)], 3.4)
    elif kind in ("return", "send"):            # an arrow into a box, or out of it
        s.box(-38, 4, 38, 34, 8)
        s.line([(0, -40), (0, 18)], WIDTH + 9, ink=False)
        if kind == "return":
            s.line([(0, -38), (0, 18)])
            s.head(0, 19, 0, 1)
        else:
            s.line([(0, 18), (0, -36)])
            s.head(0, -38, 0, -1)
    elif kind == "spdif":                       # a coax jack
        s.ring(0, 0, 33)
        s.ring(0, 0, 20, 3.4)
        s.dot(0, 0, 7)
    elif kind == "usb":
        s.line([(0, 34), (0, -28)])
        s.line([(-7, -28), (0, -40), (7, -28), (-7, -28)])
        s.dot(0, 34, 6.5)
        s.line([(0, 22), (-20, 8), (-20, -6)])
        s.dot(-20, -9, 5.5)
        s.line([(0, 10), (20, -3), (20, -14)])
        s.box(15.5, -24, 24.5, -15, 1)
    elif kind == "outs":
        s.line([(-34, 0), (32, 0)])
        s.head(34, 0, 1, 0, 16)
    elif kind == "path":
        s.line(_bezier((-28, -28), (2, -28), (14, -22), (14, 4)) + [(14, 28)])
        s.head(14, 30, 0, 1, 15)
    elif kind == "jack":
        s.line([(0, -36), (31, -18), (31, 18), (0, 36), (-31, 18), (-31, -18), (0, -36)])
        s.ring(0, 0, 17)
    elif kind == "xlr":
        s.ring(0, 0, 35)
        for x, y in ((-14, -6), (14, -6), (0, 16)):
            s.ring(x, y, 4.6, 3.4)
        s.line([(-6, -35), (-6, -29), (6, -29), (6, -35)], 3.4)
    elif kind == "digital":                     # a square wave on a screen
        s.box(-38, -27, 38, 27, 8)
        s.line([(-27, 10), (-18, 10), (-18, -10), (-6, -10), (-6, 10), (6, 10), (6, -10), (18, -10), (18, 10), (27, 10)], 3.8)
    else:
        raise ValueError(kind)
    return s


_masks = {}


def mask(kind):
    """The drawing: SIDE x SIDE bytes, 0 nothing .. 15 all ink."""
    if kind not in _masks:
        _masks[kind] = bytes(int(v * 15 + 0.5) for v in _draw(kind).px)
    return _masks[kind]


# ---- packed ----

def _row(r):
    """1..0x7f: that many pixels without ink; 0x80 + n: n + 1 full ones; 0xc0 + n: n + 1 others, two in a byte after it (the
    first one's level in the low half); 0: the row's end."""
    out, x = bytearray(), 0
    while any(r[x:]):
        e = x + 1
        if r[x] in (0, 15):
            most = 127 if r[x] == 0 else 64
            while e < SIDE and r[e] == r[x] and e - x < most:
                e += 1
            out.append(e - x if r[x] == 0 else 0x7F + e - x)
        else:
            while e < SIDE and 0 < r[e] < 15 and e - x < 64:
                e += 1
            level = r[x:e] + bytes((e - x) % 2)
            out.append(0xBF + e - x)
            out += bytes(a | b << 4 for a, b in zip(level[::2], level[1::2]))
        x = e
    return bytes(out) + b"\0"


def pack(m):
    """A mask's rows, equal ones once: how many (1..255), the row (_row). 0 ends."""
    rows, out, i = [_row(m[y * SIDE:(y + 1) * SIDE]) for y in range(SIDE)], bytearray(), 0
    while i < SIDE:
        k = i + 1
        while k < SIDE and rows[k] == rows[i]:
            k += 1
        out += bytes([k - i]) + rows[i]
        i = k
    return bytes(out) + b"\0"


def unpack(b):
    out, i = bytearray(), 0
    while b[i]:
        n, i, row = b[i], i + 1, bytearray()
        while b[i]:
            t, i = b[i], i + 1
            if t < 0x80:
                row += bytes(t)
            elif t < 0xC0:
                row += b"\x0f" * (t - 0x7F)
            else:
                t -= 0xBF
                level = [v for x in b[i:i + (t + 1) // 2] for v in (x & 15, x >> 4)]
                row += bytes(level[:t])
                i += (t + 1) // 2
        i += 1
        out += (row + bytes(SIDE - len(row))) * n
    return bytes(out)


def packed():
    """Everything from ART on."""
    head = bytes(KINDS.index(k) for k in INPUTS + OUTPUTS) + bytes(2)
    body, at = b"", []
    for k in KINDS:
        at.append(len(head) + 4 * len(KINDS) + len(body))
        body += pack(mask(k))
    return head + struct.pack(f"<{len(at)}I", *at) + body


# ---- the module ----

def load():
    return open(BIN, "rb").read()


def split(module):
    """-> (the code with the zeros behind it, the drawings)."""
    return module[:ART - HOME], module[ART - HOME:]


def blob():
    """HOME..END as the build writes it."""
    b = load()
    assert len(b) <= END - HOME, f"the inputs' and outputs' drawings: {len(b)} B, room {END - HOME}"
    return b + bytes(END - HOME - len(b))


def install(im):
    """Writes the module, once HOME..END is checked to hold the stock DSP-program copy. -> a log line."""
    if hashlib.md5(im.rd(HOME, END - HOME)).hexdigest() != HOME_MD5:
        raise SystemExit(f"input and output pictures: {HOME:#x}..{END:#x} no longer holds the stock bytes: something else in "
                         "this build is there")
    im.wr(HOME, blob())
    return f"input and output pictures: {len(load())} B at {HOME:#x} ({len(KINDS)} drawings; focus_emmc's fe_io calls it)"


LD = """ENTRY(io_draw)
SECTIONS {
  . = %#x;
  .text : { KEEP(*(.head)) *(.text*) *(.rodata*) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
}
"""


def compiled():
    import browse
    import look_boot
    import title_row
    code, syms = look_boot.compile_(SRC, [
        "-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall", "-Werror", "-Wl,-e,io_draw", "-fno-lto",
        f"-DART={ART:#x}u", f"-DSIDE={SIDE}", f"-DINPUTS={len(INPUTS)}", f"-DOUTPUTS={len(OUTPUTS)}",
        f"-DTR_STATE={title_row.HOME:#x}u", f"-DWHEEL_FADED={browse.MARKS + 6:#x}u"], HOME, ("io_draw", "io_desc"), ld=LD)
    assert (syms["io_draw"] & ~1, syms["io_desc"] & ~1) == (HOME, HOME + 4) and len(code) <= ART - HOME, (syms, len(code))
    return code + bytes(ART - HOME - len(code))


def sheet(path):
    from PIL import Image
    im = Image.new("RGB", (8 * SIDE, 2 * SIDE), (40, 48, 64))
    for i, k in enumerate(KINDS):
        im.paste((206, 206, 206), (i % 8 * SIDE, i // 8 * SIDE), Image.frombytes("L", (SIDE, SIDE), bytes(17 * v for v in mask(k))))
    im.save(path)


if __name__ == "__main__":
    arg = sys.argv[1:]
    if arg[:1] == ["--sheet"] and len(arg) == 2:
        sheet(arg[1])
    elif arg in (["--art"], ["--build"], ["--check"]):
        new = (split(load())[0] if arg == ["--art"] else compiled()) + packed()
        if arg == ["--check"]:
            sys.exit(None if new == load() else "m4/io_art.bin is not what io_art.py and m4/io_art.c make: --build")
        with open(BIN, "wb") as f:
            f.write(new)
        print(f"m4/io_art.bin: {len(new)} B (room {END - HOME}), code {len(new[:ART - HOME].rstrip(bytes(1)))} B (room {ART - HOME})")
    else:
        print(__doc__)
