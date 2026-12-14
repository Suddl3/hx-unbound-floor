"""On-unit settings for features (Global Settings entries), declared in Python and wired in by the build.

A feature that wants an option on the unit lists it in its module:

    SETTINGS = (settings.Setting(122, "dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1),)
    SETTINGS_TITLE = "DSP Meter"

and claims the ID on its own line in IDS below. The build finds every imported feature module's SETTINGS
(`loaded_features`, `collect`), puts each feature's settings on a page of its own in Global Settings > Unbound (a 7th
category; or a stock category's first empty slot), writes their labels, and adds m4/settings.s, which gives our IDs
their range and default (the limits function), their value strings (the value-text function), the Unbound category's
grid cell, pages and titles, and carries the values across a firmware install. The stock firmware does the rest: the knob
steps them, saves them with the other Global Settings, and "Restore Global Settings" resets them.

Feature M4 code reads a value as one word at value_addr(id) (the build writes that address into the feature's module).
docs/SETTINGS.md is the how-to. A build that declares no settings is unchanged (no module, no patch).
"""
import collections
import dataclasses
import json
import os
import struct
import subprocess
import sys
import tempfile

# Every main-store ID the repo uses, one line each: two branches claiming one ID conflict here on merge. An ID never
# changes meaning once a build has used it (a unit may hold its value), so a removed setting's line stays.
IDS = {
    57: "settings.marker",          # framework builds: which pool IDs the build declared (fixed value, on no page)
    58: "powercab_vol.cab1",        # Powercab 1 / Vol Source
    59: "powercab_vol.cab2",        # Powercab 2 / Vol Source
    60: "powercab_vol.max",         # Powercab / Max Volume
    61: "ir_filter.enabled",        # IR/NAM / Slot Filter
    74: "dsp_meter.blocks",         # DSP Meter / Blocks
    118: "look_a.model_list_view",  # Look A (stage_look.py): Model List / View, labelled and placed by Look A itself
    119: "look_a.name_entry",       # Look A: Name Entry / Keyboard, likewise
    122: "dsp_meter.paths",         # DSP Meter / Paths
}
# The spare main-store IDs (empty labels, no stock reader or writer, the stock setter's plain path), in a fixed order:
# bit i of the marker is POOL[i]. Never reorder; append only.
POOL = (57, 58, 59, 60, 61, 62, 63, 74, 118, 119, 120, 121, 122, 123, 124, 125, 129, 130, 131, 132)
MARKER_ID = 57
MAGIC = 0x5E7                       # the marker's top 12 bits (stock ID 57 holds 0..1023)
RESERVED_OWN_CODE = (118, 119)      # IDs that code outside the framework labels and places itself: Look A's two switches
# Preferences page 2's last two slots: Look A puts its switches there (and stays off if they hold anything else)
RESERVED_SLOTS = (0x280C3EA0, 0x280C3EA2)

RECORDS, RECORD, VALUE = 0x284E80AC, 0x28, 0xC      # the main store: 137 records of 0x28 bytes, the value at +0xc
CATEGORIES = ("Ins/Outs", "Preferences", "MIDI/Tempo", "Footswitches", "EXP Pedals", "Displays")
UNBOUND = "Unbound"                 # our own Global Settings category (the 7th icon): a page per feature
TITLE_MAX = 63                      # the knob panel's title takes 64 bytes with its NUL
TABLES = {"Ins/Outs": 0x280C3E2C, "Preferences": 0x280C3E8C, "MIDI/Tempo": 0x280C3E5C, "Footswitches": 0x280C3E20,
          "EXP Pedals": 0x280C3E14, "Displays": 0x280C3E08}    # u16 setting IDs, 6 per page
COUNTS = 0x280C3E74                 # u32 pages per category, in CATEGORIES order
EMPTY = 0x17E                       # an empty slot
PER_PAGE = 6
LABEL_PART, CHOICE_LEN, MAX_CHOICES, MAX_NUMBER = 12, 15, 16, 9999

Placement = collections.namedtuple("Placement", "slots new_pages")


@dataclasses.dataclass(frozen=True)
class Setting:
    """One on-unit option. Its value is a choice index (choices) or a whole number lo..hi (no choices)."""
    id: int
    key: str                        # "<feature>.<name>", as on its IDS line
    label: tuple                    # (section, name): the two lines Global Settings shows
    choices: tuple = ()
    lo: int = 0
    hi: int = 0
    default: int = 0
    category: str = UNBOUND

    @property
    def min(self):
        return 0 if self.choices else self.lo

    @property
    def max(self):
        return len(self.choices) - 1 if self.choices else self.hi


def value_addr(sid):
    """The address of a setting's value (u32) in the main store: what feature M4 code reads."""
    return RECORDS + RECORD * sid + VALUE


def mask(settings):
    return sum(1 << POOL.index(s.id) for s in settings)


def marker(settings):
    """The value the marker ID holds in a build that declares `settings`."""
    return MAGIC << 20 | mask(settings)


def printable(text):
    return all(0x20 <= ord(c) < 0x7F for c in text)


def check(s):
    """Raise ValueError when a declaration breaks a rule."""
    def bad(why):
        raise ValueError(f"setting {s.id} {s.key!r}: {why}")
    if s.id not in POOL:
        bad("not a spare ID (settings.POOL)")
    if s.id == MARKER_ID or s.id in RESERVED_OWN_CODE:
        bad("reserved")
    if IDS.get(s.id) != s.key:
        bad(f"IDS names this ID {IDS.get(s.id)!r}")
    if len(s.label) != 2 or not all(0 < len(p) <= LABEL_PART and printable(p) for p in s.label):
        bad(f"label must be two parts of 1..{LABEL_PART} printable ASCII characters")
    if s.choices:
        if not 2 <= len(s.choices) <= MAX_CHOICES:
            bad(f"2..{MAX_CHOICES} choices")
        if not all(0 < len(c) <= CHOICE_LEN and printable(c) for c in s.choices):
            bad(f"choices are 1..{CHOICE_LEN} printable ASCII characters")
    elif not 0 <= s.lo < s.hi <= MAX_NUMBER:
        bad(f"a number needs 0 <= lo < hi <= {MAX_NUMBER}")
    if not s.min <= s.default <= s.max:
        bad("default out of range")
    if s.category not in CATEGORIES + (UNBOUND,):
        bad(f"category is {UNBOUND!r} or one of {CATEGORIES}")


def loaded_features():
    """Every loaded module beside this file that declares SETTINGS: the build imports every feature module, so a new
    feature is found by its declaration alone. Ordered by SETTINGS_ORDER (default 100), then the module name, so the
    pages (and the image's bytes) don't depend on import order. A SETTINGS that is not a tuple of Setting fails."""
    import sys
    here = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
    out = []
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if not f or not hasattr(m, "SETTINGS") or os.path.normcase(os.path.dirname(os.path.abspath(f))) != here:
            continue
        declared = m.SETTINGS
        if not (isinstance(declared, tuple) and all(isinstance(s, Setting) for s in declared)):
            raise ValueError(f"{m.__name__}.SETTINGS must be a tuple of settings.Setting, not {declared!r}")
        out.append(m)
    return sorted(out, key=lambda m: (getattr(m, "SETTINGS_ORDER", 100), m.__name__))


def feature_title(m):
    return getattr(m, "SETTINGS_TITLE", m.__name__)


def unbound_pages(modules):
    """[(title, [6 IDs])]: each enabled feature's Unbound settings on pages of their own, titled "Unbound: <title>"."""
    pages = []
    for m in modules:
        if not m.ENABLED:
            continue
        ids = [s.id for s in getattr(m, "SETTINGS", ()) if s.category == UNBOUND]
        title = f"{UNBOUND}: {feature_title(m)}"
        if ids and (len(title) > TITLE_MAX or not printable(title)):
            raise ValueError(f"{m.__name__}: page title {title!r} is not 1..{TITLE_MAX} printable ASCII characters")
        for k in range(0, len(ids), PER_PAGE):
            chunk = ids[k:k + PER_PAGE]
            pages.append((title, chunk + [EMPTY] * (PER_PAGE - len(chunk))))
    return pages


def collect(modules):
    """The SETTINGS of every module whose ENABLED is true, checked (also: no ID twice)."""
    out = []
    for m in modules:
        if m.ENABLED:
            for s in getattr(m, "SETTINGS", ()):
                check(s)
                out.append(s)
    ids = [s.id for s in out]
    if len(set(ids)) != len(ids):
        raise ValueError(f"an ID is declared twice: {ids}")
    return tuple(out)


def table(im, category):
    """The category's page table as a list of IDs (read from the image, so earlier patches show)."""
    pages, = struct.unpack("<I", im.rd(COUNTS + 4 * CATEGORIES.index(category), 4))
    n = PER_PAGE * pages
    return list(struct.unpack("<%dH" % n, im.rd(TABLES[category], 2 * n)))


class View:
    """An image (rd) with patches laid over it: where the settings go once the other features' patches are written."""
    def __init__(self, im, patches):
        self.im, self.patches = im, patches

    def rd(self, va, n):
        b = bytearray(self.im.rd(va, n))
        for pva, pb in self.patches.items():
            for i, x in enumerate(pb):
                if va <= pva + i < va + n:
                    b[pva + i - va] = x
        return bytes(b)


def place(im, settings):
    """Each setting on its category's first empty slot (not Look A's, RESERVED_SLOTS), in declaration order; the rest of
    a full category on new pages (not Preferences, which holds Look A's slots)."""
    slots, new_pages = [], {}
    taken = set()
    for s in settings:
        if s.category == UNBOUND:                   # (on the Unbound pages, unbound_pages)
            continue
        ids = table(im, s.category)
        free = [k for k, v in enumerate(ids) if v == EMPTY and (s.category, k) not in taken
                and TABLES[s.category] + 2 * k not in RESERVED_SLOTS]
        if free:
            taken.add((s.category, free[0]))
            slots.append((s, TABLES[s.category] + 2 * free[0]))
        elif any(TABLES[s.category] <= r < TABLES[s.category] + 2 * len(ids) for r in RESERVED_SLOTS):
            raise ValueError(f"setting {s.id} {s.key!r}: {s.category} is full, and its page table can't move (Look A "
                             "writes its switches into it); use the Unbound category")
        else:
            new_pages.setdefault(s.category, []).append(s)
    return Placement(slots, new_pages)


# ---- the Unbound category's icon --------------------------------------------------------------------------------------
# An open padlock, drawn here (no image file): grey line art on black like the stock Global Settings icons, written over
# the stock "Info" pictures, which no stock screen shows, at their sizes, so the picture store keeps its size and items.
ICON_GRID = (690, 691, 35, 38)      # grid picture dim, lit, width, height (Setup_Info, Setup_InfoSel)
ICON_PANEL = (435, 28, 29)          # the knob panel's picture (Icon_Info)
ICON_RECORD = 48                    # a picture index record: +8 its pixel item, +20 width, +24 height
DIM_LEVEL = 12                      # the stock dim pictures' brightest level (of 31)
SUB = 4                             # 4 x 4 samples a pixel
_STROKE, _FINE = 1.1, 0.9           # half stroke widths in the 44-unit design square


def _padlock_distance(x, y):
    """How far (design units, 44 x 44) the point is outside the padlock's strokes (<= 0: on a stroke)."""
    import math
    cx, cy, bx, by, r = 22.0, 31.0, 14.0, 11.0, 4.0              # the body: a rounded rectangle 8..36 x 20..42
    qx, qy = abs(x - cx) - (bx - r), abs(y - cy) - (by - r)
    body = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
    d = abs(body) - _STROKE
    if y <= 12.0:                                                 # the shackle: a half circle over the body ...
        d = min(d, abs(math.hypot(x - 21.0, y - 12.0) - 9.0) - _STROKE)
    for (ax, ay, ex, ey, half) in ((12.0, 12.0, 12.0, 20.0, _STROKE),      # ... down into it on the left,
                                   (30.0, 12.0, 30.0, 15.0, _STROKE),      # open on the right
                                   (22.0, 33.0, 22.0, 37.0, _FINE)):       # the keyhole's slot
        t = max(0.0, min(1.0, ((x - ax) * (ex - ax) + (y - ay) * (ey - ay)) / ((ex - ax) ** 2 + (ey - ay) ** 2)))
        d = min(d, math.hypot(x - ax - t * (ex - ax), y - ay - t * (ey - ay)) - half)
    return min(d, abs(math.hypot(x - 22.0, y - 30.0) - 3.0) - _FINE)       # the keyhole


def padlock(w, h, lit=True):
    """The icon as RGB555 pixels (w x h, rows top-down, little-endian), lit (level 31) or dim (level 12). Plain Python
    arithmetic only, so every platform (the web builder's too) makes the same bytes."""
    scale = min(w, h) / 44.0
    ox, oy = (w / scale - 44.0) / 2.0, (h / scale - 44.0) / 2.0
    out = bytearray()
    for py in range(h):
        for px in range(w):
            n = sum(1 for i in range(SUB) for j in range(SUB)
                    if _padlock_distance((px + (i + 0.5) / SUB) / scale - ox, (py + (j + 0.5) / SUB) / scale - oy) <= 0)
            v = (n * 31 + SUB * SUB // 2) // (SUB * SUB)
            if not lit:
                v = (v * DIM_LEVEL + 15) // 31
            out += struct.pack("<H", v << 10 | v << 5 | v)
    return bytes(out)


def icon_patch(e8, e9):
    """Entry 9 (the pixel store) with the padlock written over the stock Info pictures, in place: the same length and
    items. Each picture's size is checked against the index (Entry 8) first."""
    rtable, = struct.unpack_from("<I", e8, 0x14)
    table, = struct.unpack_from("<I", e9, 12)
    out = bytearray(e9)
    for img, w, h, lit in ((ICON_GRID[0], ICON_GRID[2], ICON_GRID[3], False), (ICON_GRID[1], ICON_GRID[2], ICON_GRID[3], True),
                           (ICON_PANEL[0], ICON_PANEL[1], ICON_PANEL[2], True)):
        item, = struct.unpack_from("<I", e8, rtable + ICON_RECORD * img + 8)
        size = struct.unpack_from("<2I", e8, rtable + ICON_RECORD * img + 20)
        assert size == (w, h), f"picture {img} is {size}, not the stock Info picture's {(w, h)}"
        ln, off = struct.unpack_from("<2I", e9, table + 8 * item)
        assert ln == w * h * 2, f"picture {img}'s pixels are {ln} bytes, not {w * h * 2}"
        out[off:off + ln] = padlock(w, h, lit)
    return bytes(out)


# ---- the M4 module (m4/settings.s) and the patches ------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "m4", "settings.s")
BIN = os.path.join(HERE, "m4", "settings.bin")
SYMS = os.path.join(HERE, "m4", "settings.json")

LIMITS, RESET, TEXT = 0x2814EA2C, 0x280FA758, 0x280941C0     # trampoline sites (8 bytes each)
SAVED = 0x281514A4                  # the settings' boot init, where it clears the main store's state
LABELS_LONG, LABELS_SHORT, LABEL = 0x28097C58, 0x28098ACC, 27  # labels "Section\nName", IDs 0..0x88
E_SIZE, CHOICE = 24, 16
KIND_CHOICES, KIND_NUMBER, KIND_MARKER = 0, 1, 2
NONE = 0xFFFFFFFF
# Every literal word that holds a category's page table (an appended page re-points them all) - firmware 3.80.0
PAGE_LITERALS = {
    "Displays": (0x280C2D5C, 0x280C381C, 0x280C3D04),
    "EXP Pedals": (0x280C2D70, 0x280C3830, 0x280C3D08),
    "Footswitches": (0x280C2D6C, 0x280C382C, 0x280C3D0C),
    "Ins/Outs": (0x280C2D60, 0x280C3538, 0x280C3820, 0x280C3D18),
    "MIDI/Tempo": (0x280C2D68, 0x280C3540, 0x280C3828, 0x280C3D10),
    "Preferences": (0x280C2D64, 0x280C353C, 0x280C3824, 0x280C3D14),
}
# The stock bytes the trampolines replace, and the ones the module relies on (firmware 3.80.0)
STOCK = {
    LIMITS: bytes.fromhex("4368b3f5bf7f80f2"),      # ldr r3, [r0, #4] ; cmp.w r3, #0x17e ; (bge.w 0x2814f0f0)
    0x2814EA34: bytes.fromhex("5d83"),              # the bge.w's second half (left in place, never reached)
    RESET: bytes.fromhex("70b5a2b01420a022"),       # push {r4-r6, lr} ; sub sp, #0x88 ; movs r0, #0x14 ; movs r2, #0xa0
    TEXT: bytes.fromhex("2de9f0432ded028b"),        # push.w {r4-r9, lr} ; vpush {d8}
    SAVED: bytes.fromhex("1a605a609a600324"),       # str r2, [r3] ; str r2, [r3, #4] ; str r2, [r3, #8] ; movs r4, #3
    0x280FA8E8: bytes.fromhex("30b5"),              # the Globals file reader: push {r4, r5, lr}
}


SYMBOLS = ("fs_limits", "fs_keep", "fs_text", "fs_saved", "fs_flag", "fs_next", "fs_tab", "fs_hilite", "fs_init7",
           "fs_paint7", "fs_show7", "fs_slot", "fs_turn", "fs_press", "fs_repaint", "fs_title", "fs_dim7", "fs_lit7",
           "fs_icons7", "fs_titles7", "fs_counts7", "fs_ub_n", "fs_ub_ids", "fs_ub_titles", "fs_ub_name", "fs_w7",
           "fs_make7")
W7_LABEL, W7_SIZE = 0x50, 0xC0      # fs_w7: the Unbound cell's image widget at +0, its label at +0x50
STOCK_TITLE_PTRS = (0x280C3DBC, 0x280C3DC8, 0x280C3DD4, 0x280C3DE0, 0x280C3DF0, 0x280C3DFC)   # u32[6] at 0x280c3ebc
STOCK_COUNTS = (4, 2, 2, 1, 1, 1)   # u32[6] at COUNTS

# The Unbound category: the grid becomes 4 x 2 (the stock code patched in place) and these hooks handle category 6.
# Sites, stock bytes and join points: see m4/settings.s (each window is free of branch targets).
TAB_HOOKS = {0x280C3F2C: "fs_hilite", 0x280C4128: "fs_paint7", 0x280C41F0: "fs_show7", 0x280C4420: "fs_init7",
             0x280C2D54: "fs_slot", 0x280C3B1C: "fs_turn", 0x280C3740: "fs_press", 0x280C3200: "fs_repaint",
             0x280C2F54: "fs_title"}
GRID_MAP = 0x280C4450               # u8 per cell (row * 4 + column): the category, 0xff no cell (stock: 3 x 2, 6 = none)
GRID_X, GRID_ICON_Y, GRID_LABEL_Y = 0x28083618, 0x28083630, 0x28083648       # u32[6] each, by category
GRID = ((130, 124, 158), (310, 124, 158), (490, 124, 158), (670, 124, 158), (130, 249, 283), (310, 249, 283))


def _lsl2(rd, rm):
    """lsl.w rd, rm, #2 (T2), little-endian halfwords: x 4 where the stock code has x 3 (add.w rd, rm, rm, lsl #1)."""
    return struct.pack("<2H", 0xEA4F, rd << 8 | 2 << 6 | rm)


TAB_CODE = {                        # in place, same size: {address: (stock bytes, ours)}
    0x280C3EE0: (bytes.fromhex("09eb4903"), _lsl2(3, 9)),       # row x 3 -> x 4 (the grid's rows: 4 cells)
    0x280C3F1A: (bytes.fromhex("03eb4303"), _lsl2(3, 3)),
    0x280C3FB4: (bytes.fromhex("09eb4909"), _lsl2(9, 9)),
    0x280C3FD2: (bytes.fromhex("09eb4909"), _lsl2(9, 9)),
    0x280C3FEA: (bytes.fromhex("03eb4303"), _lsl2(3, 3)),
    0x280C401E: (bytes.fromhex("03eb4303"), _lsl2(3, 3)),
    0x280C3EFA: (bytes.fromhex("4fea490a"), _lsl2(10, 9)),      # sl = row x 2 ... (then + row: dropped below)
    0x280C3F94: (bytes.fromhex("ca44"), bytes.fromhex("00bf")),  # add sl, sb -> nop
    0x280C4002: (bytes.fromhex("ca44"), bytes.fromhex("00bf")),
    0x280C3F14: (bytes.fromhex("012a"), bytes.fromhex("022a")),  # right: from columns 0..2 (cmp r2, #2)
    0x280C3F9E: (bytes.fromhex("062b"), bytes.fromhex("ff2b")),  # "no cell": 0xff, not 6 (6 is Unbound now)
    0x280C3FBE: (bytes.fromhex("062a"), bytes.fromhex("ff2a")),
    0x280C3FDC: (bytes.fromhex("062a"), bytes.fromhex("ff2a")),
    0x280C400C: (bytes.fromhex("062b"), bytes.fromhex("ff2b")),
    GRID_MAP: (bytes.fromhex("0001020304050000"), bytes.fromhex("00010203040506ff")),   # (+ the stock map's 2 pad bytes)
}
TAB_LITERALS = {0x280C301C: ("fs_counts7", COUNTS), 0x280C3B00: ("fs_counts7", COUNTS),
                0x280C31EC: ("fs_titles7", 0x280C3EBC),
                0x280C302C: ("fs_icons7", 0x280C3EA4), 0x280C31F4: ("fs_icons7", 0x280C3EA4)}
TAB_STOCK = {                       # the trampolines' windows
    0x280C3F2C: bytes.fromhex("caf784ff424b06eb"), 0x280C4128: bytes.fromhex("bde8f047caf78abe"),
    0x280C41F0: bytes.fromhex("084602b0bde87040"), 0x280C4420: bytes.fromhex("bde8f04fc9f78cbd"),
    0x280C2D54: bytes.fromhex("4ff4bf70704700bf"), 0x280C3B1C: bytes.fromhex("052a09d8dfe802f0"),
    0x280C3740: bytes.fromhex("052b25d8dfe803f0"), 0x280C3200: bytes.fromhex("052b00f2ad81dfe8"),
    0x280C2F54: bytes.fromhex("334b53f822000af0"),
    0x28083618: struct.pack("<6I", 199, 400, 601, 199, 400, 601),
    0x28083630: struct.pack("<6I", 124, 124, 124, 249, 249, 249),
    0x28083648: struct.pack("<6I", 158, 158, 158, 283, 283, 283),
    0x280C3EBC: struct.pack("<6I", *STOCK_TITLE_PTRS),
}


def assemble(*, check=False, update_symbols=False):
    """Assemble in temporary files; validate the symbol layout before publishing (as unbound_info.assemble)."""
    with tempfile.TemporaryDirectory() as d:
        source, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
        with open(SRC, "rb") as f, open(source, "wb") as g:
            g.write(f.read())
        zig = [sys.executable, "-m", "ziglang"]
        import zig_env
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", source, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        with open(obj, "rb") as f:
            b = f.read()
        with open(binary, "rb") as f:
            code = f.read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:                                   # SHT_SYMTAB
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                if name in SYMBOLS:
                    syms[name] = val & ~1
    syms = dict(sorted(syms.items()))
    expected = json.load(open(SYMS)) if os.path.isfile(SYMS) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled settings symbols differ from the committed map; review before --update-symbols.")
    if check:
        with open(BIN, "rb") as f:
            if f.read() != code:
                raise ValueError("Assembled settings bytes differ from the committed binary.")
    else:
        with open(BIN, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(SYMS, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def page_tables(current, placement):
    """{category: its IDs with the new pages} for each category placement puts new pages in; `current` gives each such
    category's IDs as they are now (table(im, category))."""
    out = {}
    for cat, new in placement.new_pages.items():
        ids = list(current[cat])
        for s, slot in placement.slots:             # the category's free slots it fills first, in the moved table too
            k = (slot - TABLES[cat]) // 2
            if 0 <= k < len(ids) and s.category == cat:
                ids[k] = s.id
        ids += [s.id for s in new]
        out[cat] = ids + [EMPTY] * (-len(ids) % PER_PAGE)
    return out


def build(settings, text_next=0, pages=None, ub=None, base=0, counts=STOCK_COUNTS):
    """The module's bytes for `settings` and its symbols, plus "page:<category>" (offset) and "pages:<category>" (page
    count) for each moved page table. ub: unbound_pages(...); with pages there the Unbound data goes in at `base` (the
    module's address: its titles are pointers), counts the stock categories' page counts."""
    code, syms = load()
    syms = dict(syms)
    assert syms["fs_tab"] == len(code), "the table goes at the module's end"
    c = bytearray(code)
    struct.pack_into("<I", c, syms["fs_next"], (text_next | 1) if text_next else 0)
    entries, strings = [], b""
    for s in settings:
        kind = KIND_CHOICES if s.choices else KIND_NUMBER
        entries.append(struct.pack("<HBBHHiiiI", s.id, POOL.index(s.id), kind, len(strings), 0, s.min, s.max,
                                   s.default, NONE))
        for ch in s.choices:
            strings += ch.encode().ljust(CHOICE, b"\0")
    m = marker(settings)
    entries.append(struct.pack("<HBBHHiiiI", MARKER_ID, POOL.index(MARKER_ID), KIND_MARKER, 0, 0, m, m, m, NONE))
    c += struct.pack("<I", len(entries)) + b"".join(entries) + strings
    for cat, ids in (pages or {}).items():
        c += bytes(-len(c) % 4)
        syms["page:" + cat] = len(c)
        syms["pages:" + cat] = len(ids) // PER_PAGE
        c += struct.pack("<%dH" % len(ids), *ids)
    c += bytes(-len(c) % 4)
    syms["ub_pages"] = len(ub or ())
    if ub:
        ids = [i for _, page in ub for i in page]
        syms["ub_ids"] = len(c)
        c += struct.pack("<%dH" % len(ids), *ids)
        c += bytes(-len(c) % 4)
        texts = {}
        for title, _ in ub:
            if title not in texts:
                texts[title] = len(c)
                c += title.encode() + b"\0"
        c += bytes(-len(c) % 4)
        syms["ub_titles"] = len(c)
        c += b"".join(struct.pack("<I", base + texts[t]) for t, _ in ub)
        struct.pack_into("<3I", c, syms["fs_ub_n"], len(ub), base + syms["ub_ids"], base + syms["ub_titles"])
        struct.pack_into("<7I", c, syms["fs_titles7"], *STOCK_TITLE_PTRS, base + syms["fs_ub_name"])
        struct.pack_into("<7I", c, syms["fs_counts7"], *counts, len(ub))
    return bytes(c), syms


def tramp(target):
    """ldr.w pc, [pc, #-0] ; .word target | 1 (at a word-aligned site): the form Look A's boot check expects at the
    value-text function, whose target word it then takes over (m4/look_boot.c)"""
    return bytes.fromhex("5ff800f0") + struct.pack("<I", target | 1)


def label_bytes(s):
    return f"{s.label[0]}\n{s.label[1]}".encode().ljust(LABEL, b"\0")


def patches(base, syms, settings, placement):
    """{address: bytes} of every change outside the module; {} without settings."""
    if not settings:
        return {}
    out = {LIMITS: tramp(base + syms["fs_limits"]), RESET: tramp(base + syms["fs_keep"]),
           TEXT: tramp(base + syms["fs_text"]), SAVED: tramp(base + syms["fs_saved"])}
    for s in settings:
        out[LABELS_LONG + LABEL * s.id] = label_bytes(s)
        out[LABELS_SHORT + LABEL * s.id] = label_bytes(s)
    for s, slot in placement.slots:
        out[slot] = struct.pack("<H", s.id)
    for cat in placement.new_pages:
        for lit in PAGE_LITERALS[cat]:
            out[lit] = struct.pack("<I", base + syms["page:" + cat])
        out[COUNTS + 4 * CATEGORIES.index(cat)] = struct.pack("<I", syms["pages:" + cat])
    if syms.get("ub_pages"):                        # the Unbound category
        for va, sym in TAB_HOOKS.items():
            assert va % 4 == 0, f"{va:#x}: an 8-byte trampoline needs a word-aligned site"
            out[va] = tramp(base + syms[sym])
        for va, (_, ours) in TAB_CODE.items():
            out[va] = ours
        for va, (sym, _) in TAB_LITERALS.items():
            out[va] = struct.pack("<I", base + syms[sym])
        out[GRID_X] = struct.pack("<6I", *(g[0] for g in GRID))
        out[GRID_ICON_Y] = struct.pack("<6I", *(g[1] for g in GRID))
        out[GRID_LABEL_Y] = struct.pack("<6I", *(g[2] for g in GRID))
    return out


def apply(im, base, syms, settings, placement):
    """Check the stock bytes and write every patch into an Image (stage_main.Image); returns a log line."""
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"settings: {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    for s in settings:
        for t in (LABELS_LONG, LABELS_SHORT):
            assert im.rd(t + LABEL * s.id, LABEL) == bytes(LABEL), f"settings: ID {s.id}'s label is not empty"
    for cat in placement.new_pages:
        for lit in PAGE_LITERALS[cat]:
            assert im.u32(lit) == TABLES[cat], f"settings: {lit:#x} does not hold the {cat} table"
    for s, slot in placement.slots:
        assert struct.unpack("<H", im.rd(slot, 2))[0] == EMPTY, f"settings: slot {slot:#x} is not empty"
    if syms.get("ub_pages"):
        for va, want in TAB_STOCK.items():
            assert im.rd(va, len(want)) == want, f"settings (Unbound): {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
        for va, (want, _) in TAB_CODE.items():
            if want is not None:
                assert im.rd(va, len(want)) == want, f"settings (Unbound): {va:#x} is not stock"
        for va, (_, want) in TAB_LITERALS.items():
            assert im.u32(va) == want, f"settings (Unbound): literal {va:#x} is not {want:#x}"
    for va, b in patches(base, syms, settings, placement).items():
        im.wr(va, b)
    parts = [f"{s.id} {s.key} at {slot:#x}" for s, slot in placement.slots]
    parts += [f"{cat} +{len(v)} on new pages" for cat, v in placement.new_pages.items()]
    if syms.get("ub_pages"):
        parts.append(f"Global Settings > Unbound: {syms['ub_pages']} page(s), "
                     + ", ".join(f"{s.id} {s.key}" for s in settings if s.category == UNBOUND))
    return (f"settings: module {base:#x}; limits {LIMITS:#x} -> fs_limits, Globals reset {RESET:#x} -> fs_keep, value "
            f"text {TEXT:#x} -> fs_text, boot store clear {SAVED:#x} -> fs_saved; " + "; ".join(parts)
            + f"; marker {marker(settings):#x}")


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"{len(code)} bytes; {syms}")
    else:
        sys.exit(__doc__)
