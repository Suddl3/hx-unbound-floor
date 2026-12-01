"""settings: the registry's declarations, rules and page placement (plain Python, no emulator)."""
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings as S  # noqa: E402

DOC_IDS = dict(S.IDS)                # (the registry as committed: what docs/SETTINGS.md lists)
S.IDS.setdefault(118, "ir_filter.enabled")   # a sample On/Off switch for these tests (the IR/NAM filter's, in its PR)

PREFS = S.TABLES["Preferences"]
PADLOCK_MD5 = "da5e6b11feafc6acdc0db8387db9642d"           # the 35 x 38 lit padlock (approved 2026-12-01)
FILTER = S.Setting(118, "ir_filter.enabled", ("IR/NAM", "Slot Filter"), ("Off", "On"), default=1)
PREF_FILTER = S.Setting(118, "ir_filter.enabled", ("IR/NAM", "Slot Filter"), ("Off", "On"), default=1,
                        category="Preferences")


class FakeImage:
    """rd/wr over the stock page tables (as stage_main.Image offers them)."""

    STOCK = {   # category: its stock table (6 u16 per page; 0x17e empty), design §4.3
        "Displays": [25, 26, 102, 126, 0x17E, 0x17E],
        "EXP Pedals": [68, 69, 70, 66, 71, 72],
        "Footswitches": [17, 18, 19, 67, 20, 117],
        "Ins/Outs": [31, 8, 32, 150, 159, 153, 0, 1, 2, 3, 4, 5, 160, 161, 156, 158, 6, 164, 7] + [0x17E] * 5,
        "MIDI/Tempo": [9, 10, 13, 76, 14, 15, 11, 12, 77, 79, 135, 0x17E],
        "Preferences": [73, 65, 27, 103, 104, 128, 127, 136] + [0x17E] * 4,
    }

    def __init__(self):
        self.mem = {}
        for cat, ids in self.STOCK.items():
            self.wr(S.TABLES[cat], struct.pack("<%dH" % len(ids), *ids))
        self.wr(S.COUNTS, struct.pack("<6I", 4, 2, 2, 1, 1, 1))

    def rd(self, va, n):
        return bytes(self.mem.get(va + i, 0) for i in range(n))

    def wr(self, va, data):
        for i, x in enumerate(data):
            self.mem[va + i] = x


def module(enabled, *settings):
    return types.SimpleNamespace(ENABLED=enabled, SETTINGS=tuple(settings))


def raises(fn):
    try:
        fn()
    except (ValueError, AssertionError):
        return True
    return False


def dummies(n):
    ids = [i for i in S.POOL if i not in (S.MARKER_ID,) + S.RESERVED_OWN_CODE]
    return [S.Setting(ids[k], f"test.d{k}", ("Test", f"D{k}"), ("A", "B"), category="Preferences") for k in range(n)]


def test_value_addr():
    assert S.value_addr(118) == 0x284E9328
    assert S.value_addr(57) == 0x284E89A0


def test_marker():
    assert S.POOL.index(118) == 8
    assert S.mask([FILTER]) == 1 << 8
    assert S.marker([FILTER]) == 0x5E7 << 20 | 1 << 8


def test_collect_rules():
    assert S.collect([module(True, FILTER)]) == (FILTER,)
    assert S.collect([module(False, FILTER)]) == ()
    bad = [
        S.Setting(56, "ir_filter.enabled", ("A", "B"), ("Off", "On")),               # not in the pool
        S.Setting(74, "ir_filter.enabled", ("A", "B"), ("Off", "On")),               # another feature's ID
        S.Setting(57, "settings.marker", ("A", "B"), ("Off", "On")),                 # the marker
        S.Setting(118, "other.key", ("A", "B"), ("Off", "On")),                      # IDS names another key
        S.Setting(118, "ir_filter.enabled", ("A" * 13, "B"), ("Off", "On")),         # label part too long
        S.Setting(118, "ir_filter.enabled", ("A", "B" * 13), ("Off", "On")),
        S.Setting(118, "ir_filter.enabled", ("A", "B"), ("Off",)),                   # one choice
        S.Setting(118, "ir_filter.enabled", ("A", "B"), tuple("abcdefghijklmnopq")),  # 17 choices
        S.Setting(118, "ir_filter.enabled", ("A", "B"), ("x" * 16, "On")),           # choice too long
        S.Setting(118, "ir_filter.enabled", ("A", "B"), ("Off", "On"), default=2),   # default out of range
        S.Setting(118, "ir_filter.enabled", ("A", "B"), ("Off", "On"), category="Nope"),
        S.Setting(118, "ir_filter.enabled", ("A", "B"), lo=5, hi=4),                 # empty number range
        S.Setting(118, "ir_filter.enabled", ("A", "B"), lo=0, hi=10000),             # number too big
        S.Setting(118, "ir_filter.enabled", ("A\nC", "B"), ("Off", "On")),          # a control character in a label
        S.Setting(118, "ir_filter.enabled", ("A", "B"), ("O\0f", "On")),            # ... in a choice
    ]
    for b in bad:
        assert raises(lambda: S.collect([module(True, b)])), b
    assert raises(lambda: S.collect([module(True, FILTER), module(True, FILTER)]))   # duplicate ID
    num = S.Setting(118, "ir_filter.enabled", ("A", "B"), lo=0, hi=120, default=42)
    assert S.collect([module(True, num)]) == (num,) and (num.min, num.max) == (0, 120)
    assert (FILTER.min, FILTER.max) == (0, 1)


def test_place_existing_slot():
    im = FakeImage()
    p = S.place(im, [PREF_FILTER])
    assert p.slots == [(PREF_FILTER, PREFS + 16)] and p.new_pages == {}
    im.wr(PREFS + 16, struct.pack("<2H", 74, 122))     # two settings already there
    p = S.place(im, [PREF_FILTER])
    assert p.slots == [(PREF_FILTER, PREFS + 20)]
    assert S.place(im, [FILTER]) == S.Placement([], {}), "Unbound settings are not placed in stock tables"


def test_place_new_page():
    im = FakeImage()
    im.wr(PREFS + 16, struct.pack("<4H", 74, 122, 1, 2))   # every Preferences slot taken
    d = dummies(7)
    p = S.place(im, d)
    assert p.slots == [] and p.new_pages == {"Preferences": d}
    p = S.place(FakeImage(), d)                            # 4 free slots, then a new page for the other 3
    assert [s for s, _ in p.slots] == d[:4] and p.new_pages == {"Preferences": d[4:]}


def test_default_category_is_unbound():
    assert FILTER.category == S.UNBOUND == "Unbound"
    assert S.collect([module(True, FILTER)]) == (FILTER,)


def feature(name, settings, title=None, enabled=True):
    """A made-up feature module, loaded as the build loads one (its file in the floor folder)."""
    m = types.ModuleType(name)
    m.__file__ = os.path.join(os.path.dirname(os.path.abspath(S.__file__)), name + ".py")
    m.ENABLED, m.SETTINGS = enabled, tuple(settings)
    if title:
        m.SETTINGS_TITLE = title
    return m


def test_loaded_features_need_no_list():
    """A new feature module is found by its declaration alone (no edit in stage_main)."""
    ids = [i for i in S.POOL if i not in S.IDS]
    s = S.Setting(ids[0], "made_up.flag", ("Made Up", "Flag"), ("Off", "On"))
    S.IDS[s.id] = s.key
    m = feature("made_up_feature", [s], "Made Up")
    sys.modules[m.__name__] = m
    try:
        assert m in S.loaded_features()
        assert s in S.collect(S.loaded_features())
        assert S.unbound_pages([m]) == [("Unbound: Made Up", [s.id] + [S.EMPTY] * 5)]
        other = types.ModuleType("not_a_feature")
        other.__file__ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "x.py")
        other.ENABLED, other.SETTINGS = True, (s,)
        sys.modules["not_a_feature"] = other
        assert other not in S.loaded_features(), "only modules beside settings.py are features"
    finally:
        del S.IDS[s.id]
        sys.modules.pop(m.__name__, None)
        sys.modules.pop("not_a_feature", None)


def test_unbound_pages():
    ids = [i for i in S.POOL if i not in (S.MARKER_ID,)]
    d = [S.Setting(ids[k], f"t.d{k}", ("T", f"D{k}"), ("A", "B")) for k in range(7)]
    one = feature("f_one", d[:1], "One")
    six = feature("f_six", d[:6])
    seven = feature("f_seven", d, "Seven")
    off = feature("f_off", d[:1], "Off", enabled=False)
    pref = feature("f_pref", [PREF_FILTER], "Pref")
    assert S.unbound_pages([one]) == [("Unbound: One", [d[0].id] + [S.EMPTY] * 5)]
    assert S.unbound_pages([six]) == [("Unbound: f_six", [s.id for s in d[:6]])]
    assert S.unbound_pages([seven, off, pref]) == [("Unbound: Seven", [s.id for s in d[:6]]),
                                                   ("Unbound: Seven", [d[6].id] + [S.EMPTY] * 5)]
    assert raises(lambda: S.unbound_pages([feature("f_long", d[:1], "x" * 55)])), "titles fit the 64-byte title"


def rgb555(data):
    return [struct.unpack_from("<H", data, i)[0] for i in range(0, len(data), 2)]


def test_padlock_pixels():
    """The Unbound icon: drawn by the build (no image file), greyscale RGB555 on black, the stock Info set's sizes, the dim
    one at the stock dim / lit ratio, the same bytes on every platform (pure Python, no resampling library)."""
    for w, h in ((35, 38), (28, 29)):
        lit = S.padlock(w, h, lit=True)
        dim = S.padlock(w, h, lit=False)
        assert len(lit) == len(dim) == w * h * 2
        for px in rgb555(lit) + rgb555(dim):
            assert (px >> 10) & 31 == (px >> 5) & 31 == px & 31, "greyscale"
        assert max(p & 31 for p in rgb555(lit)) == 31 and max(p & 31 for p in rgb555(dim)) == 12
        assert rgb555(lit)[0] == 0 and rgb555(lit)[-1] == 0, "black background"
        assert sum(1 for p in rgb555(lit) if p) > w * h // 8, "something is drawn"
        assert lit == S.padlock(w, h, lit=True), "deterministic"
    import hashlib
    assert hashlib.md5(S.padlock(35, 38, lit=True)).hexdigest() == PADLOCK_MD5, "the icon's bytes changed"


def fake_store(sizes):
    """A picture index (Entry 8) and pixel store (Entry 9) with records for the given {image: (w, h)}."""
    n = max(sizes) + 1
    rtable = 0x40
    e8 = bytearray(rtable + S.ICON_RECORD * n)
    struct.pack_into("<I", e8, 0x14, rtable)
    items, pix = [], b""
    for img in range(n):
        w, h = sizes.get(img, (1, 1))
        struct.pack_into("<I", e8, rtable + S.ICON_RECORD * img + 8, img)
        struct.pack_into("<2I", e8, rtable + S.ICON_RECORD * img + 20, w, h)
        items.append((w * h * 2, 0x18 + len(pix)))
        pix += bytes([img & 0xFF]) * (w * h * 2)
    table = 0x18 + len(pix)
    e9 = struct.pack("<6I", 0x2A5F3B5E, 1, n, table, 0x18, 0) + pix + b"".join(struct.pack("<2I", *i) for i in items)
    return bytes(e8), bytes(e9)


def test_icon_patch_in_place():
    sizes = {690: (35, 38), 691: (35, 38), 435: (28, 29)}
    e8, e9 = fake_store(sizes)
    new = S.icon_patch(e8, e9)
    assert len(new) == len(e9) and new[:24] == e9[:24], "same size, same header (item count)"
    changed = [i for i in range(len(e9)) if new[i] != e9[i]]
    spans = [(0x18 + sum(sizes.get(k, (1, 1))[0] * sizes.get(k, (1, 1))[1] * 2 for k in range(img)),
              sizes[img][0] * sizes[img][1] * 2) for img in (435, 690, 691)]
    assert all(any(a <= i < a + n for a, n in spans) for i in changed), "only the three Info pictures change"
    a, n = spans[1]
    assert new[a:a + n] == S.padlock(35, 38, lit=False) and new[spans[2][0]:spans[2][0] + n] == S.padlock(35, 38, True)
    assert raises(lambda: S.icon_patch(*fake_store({690: (36, 38), 691: (35, 38), 435: (28, 29)}))), "size checked"


def test_meter_declares_its_settings():
    """The DSP meter's two settings on the framework, with the values its M4 code reads (unchanged)."""
    import dsp_meter
    assert dsp_meter.SETTINGS == (
        S.Setting(74, "dsp_meter.blocks", ("DSP Meter", "Blocks"), ("On", "Off"), default=1),     # 0 = On (dm_cfg)
        S.Setting(122, "dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1))
    assert dsp_meter.SETTINGS_TITLE == "DSP Meter"
    m = types.SimpleNamespace(ENABLED=True, SETTINGS=dsp_meter.SETTINGS, SETTINGS_TITLE="DSP Meter", __name__="dsp_meter")
    assert S.collect([m]) == dsp_meter.SETTINGS
    assert S.unbound_pages([m]) == [("Unbound: DSP Meter", [74, 122] + [S.EMPTY] * 4)]
    p = dsp_meter.patches(0x1001F000, dsp_meter.load()[1])
    assert dsp_meter.TEXT_FN not in p and not any(0x28097C58 <= va < 0x2809A000 or 0x280C3E08 <= va < 0x280C3EA4
                                                  for va in p), "labels, slots and value text are the framework's"


def test_malformed_settings_fail_the_build():
    """A feature module whose SETTINGS is not a tuple of Setting is an error, not silently left out."""
    for bad in (((74, b"x", 0),), [S.Setting(119, "t.x", ("A", "B"), ("A", "B"))]):
        m = feature("clash", [])
        m.SETTINGS = bad
        sys.modules[m.__name__] = m
        try:
            assert raises(lambda: S.loaded_features()), bad
        finally:
            sys.modules.pop(m.__name__, None)


def test_feature_order_is_stable():
    """Pages follow SETTINGS_ORDER (default 100), then the module name, not import order."""
    ids = [i for i in S.POOL if i not in S.IDS]
    a = feature("zeta_feature", [S.Setting(ids[0], "z.a", ("Z", "A"), ("A", "B"))], "Zeta")
    b = feature("alpha_feature", [S.Setting(ids[1], "a.b", ("A", "B"), ("A", "B"))], "Alpha")
    c = feature("mid_feature", [S.Setting(ids[2], "m.c", ("M", "C"), ("A", "B"))], "Mid")
    c.SETTINGS_ORDER = 10
    for s in a.SETTINGS + b.SETTINGS + c.SETTINGS:
        S.IDS[s.id] = s.key
    for m in (a, b, c):                                            # imported in this order
        sys.modules[m.__name__] = m
    try:
        got = [m.__name__ for m in S.loaded_features() if m in (a, b, c)]
        assert got == ["mid_feature", "alpha_feature", "zeta_feature"], got
    finally:
        for m in (a, b, c):
            sys.modules.pop(m.__name__, None)
            for s in m.SETTINGS:
                S.IDS.pop(s.id, None)


def test_tab_sites():
    assert all(va % 4 == 0 for va in S.TAB_HOOKS), "8-byte trampolines need word-aligned sites"
    assert S.TAB_CODE[S.GRID_MAP] == (bytes.fromhex("0001020304050000"), bytes.fromhex("00010203040506ff")), \
        "the grid map and its two pad bytes, checked as one"
    assert S.GRID_MAP + 6 not in S.TAB_CODE


def test_doc_matches_registry():
    """docs/SETTINGS.md lists every claimed ID with its key, and the free IDs, as settings.py has them."""
    doc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "SETTINGS.md"), encoding="utf-8").read()
    for sid, key in DOC_IDS.items():
        assert f"| {sid} | `{key}` |" in doc, (sid, key)
    free = ", ".join(str(i) for i in S.POOL if i not in DOC_IDS)
    assert f"Free IDs: {free}." in doc, free


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
print("settings registry: OK")
