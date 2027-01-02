"""settings: the registry, the declarations' rules and the page placement (plain Python, no emulator)."""
import contextlib
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dsp_meter  # noqa: E402
import ir_filter  # noqa: E402
import settings as S  # noqa: E402

PREFS = S.TABLES["Preferences"]
PADLOCK_MD5 = "da5e6b11feafc6acdc0db8387db9642d"           # the 35 x 38 lit padlock (approved 2026-12-01)
FILTER = ir_filter.SETTINGS[0]                              # the IR/NAM filter's On/Off switch, on Unbound
# the registry's lines as builds have used them (append only: a unit may hold their values)
LINES = [("dsp_meter.blocks", 58, 0, 1, 0xCC, 0, 74), ("dsp_meter.paths", 58, 1, 2, 0xCD, 1, 122),
         ("ir_filter.enabled", 58, 3, 1, 0xCE, 0, 61),
         ("look_a.model_list_view", 58, 4, 1, 0xCF, 0, 118),
         ("look_a.name_entry", 58, 5, 1, 0xD0, 1, 119),
         ("metronome.on", 58, 6, 2, 0xD1, 0, 0), ("metronome.switch", 58, 8, 4, 0xD2, 1, 0),
         ("metronome.hold_time", 58, 12, 3, 0xD3, 2, 0), ("metronome.sound", 58, 15, 4, 0xD4, 3, 0),
         ("metronome.level", 58, 19, 3, 0xD5, 4, 0), ("metronome.beats", 58, 22, 4, 0xD6, 5, 0),
         ("metronome.accent", 58, 26, 1, 0xD7, 6, 0), ("metronome.tap_light", 59, 0, 4, 0xD8, 7, 0),
         ("metronome.tuner", 59, 4, 1, 0xD9, 8, 0), ("metronome.click_to", 59, 5, 2, 0xDA, 9, 0),
         ("metronome.dest_saved", 59, 7, 4, 0xDB, None, 0), ("version_knob.lock", 59, 11, 1, 0xDC, 0, 0),
         ("browse.presets", 59, 12, 4, 0xDD, 0, 0), ("browse.blocks", 59, 16, 4, 0xDE, 1, 0),
         ("browse.chain", 59, 20, 4, 0xDF, 2, 0), ("browse.back", 59, 24, 3, 0xE0, 3, 0),
         ("version_knob.version_lock", 62, 0, 1, 0xE1, 1, 0), ("interface.look", 62, 8, 2, 0xE4, 0, 0),
         ("interface.asked", 62, 10, 1, 0xE5, None, 0), ("pictures.blocks", 62, 11, 1, 0xE6, 0, 0),
         ("pictures.focus_view", 62, 12, 1, 0xE7, 1, 0),
         ("names.models", 62, 13, 1, 0xE8, 0, 0),
         ("powercab_vol.cab1", 62, 14, 2, 0xE9, 0, 0), ("powercab_vol.cab2", 62, 16, 2, 0xEA, 1, 0),
         ("powercab_vol.max", 62, 18, 4, 0xEB, 2, 0), ("metronome.start_open", 62, 22, 1, 0xEC, 10, 0),
         ("metronome.per_preset", 62, 23, 2, 0xED, 11, 0), ("version_knob.auto_max", 62, 25, 2, 0xEF, 2, 0),
         ("version_knob.list_max", 63, 0, 3, 0xF0, 3, 0),
         ("version_knob.place", 63, 3, 1, 0xF1, 4, 0), ("version_knob.types", 63, 4, 1, 0xF2, 5, 0)]
NEXT = (63, 5, 0xF3)                                        # the next free bit and vid (62 bits 1..7, 0xE2, 0xE3 and 0xEE are kept)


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
    return types.SimpleNamespace(ENABLED=enabled, SETTINGS=tuple(settings), __name__="a_module")


def raises(fn):
    try:
        fn()
    except (ValueError, AssertionError):
        return True
    return False


def feature(name, settings, title=None, enabled=True):
    """A made-up feature module, loaded as the build loads one (its file in the floor folder)."""
    m = types.ModuleType(name)
    m.__file__ = os.path.join(os.path.dirname(os.path.abspath(S.__file__)), name + ".py")
    m.ENABLED, m.SETTINGS = enabled, tuple(settings)
    if title:
        m.SETTINGS_TITLE = title
    return m


def setting(key, choices=("A", "B"), category=S.UNBOUND, **kw):
    return S.Setting(key, ("T", key.split(".")[1][:12]), choices, category=category, **kw)


@contextlib.contextmanager
def registered(*modules, slots=None):
    """The made-up features' lines added as their author would add them: each feature a group (named as its module),
    each setting on the next free bits and vid; its slot is `slots[key]`, else its number in the module."""
    saved = S.REGISTRY, S.GROUPS, S.GROUP_MODULES
    places = list(S.REGISTRY)
    for m in modules:
        for k, s in enumerate(m.SETTINGS):
            width = S.bits(s.max - s.min)
            word, lsb, vid = S.next_place(width, places)
            places.append(S.Place(s.key, m.__name__, word, lsb, width, vid, (slots or {}).get(s.key, k)))
        sys.modules[m.__name__] = m
    S.REGISTRY = tuple(places)
    S.GROUPS = S.GROUPS + tuple(m.__name__ for m in modules)
    S.GROUP_MODULES = {**S.GROUP_MODULES, **{m.__name__: m.__name__ for m in modules}}
    try:
        S.check_registry(S.REGISTRY)
        yield
    finally:
        S.REGISTRY, S.GROUPS, S.GROUP_MODULES = saved
        for m in modules:
            sys.modules.pop(m.__name__, None)


def full(entries):
    return [e.place.key for e in entries if e.full]


def test_the_doc_gives_the_next_free_place():
    """docs/SETTINGS.md's example line and its "Next setting" are next_place's answer."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "SETTINGS.md"), encoding="utf-8") as f:
        doc = f.read()
    word, lsb, vid = S.next_place(2)
    assert f'Place("my_feature.mode", "my_feature", {word}, {lsb}, 2, 0x{vid:X}, 0)' in doc
    assert f"{word} comes next, from bit {lsb}, with vid 0x{vid:X}" in doc


def test_registry_lines():
    """The committed lines: their storage, vid and slot never move; each value has its own bits of a pack word."""
    assert [(p.key, p.word, p.lsb, p.width, p.vid, p.slot, p.legacy) for p in S.REGISTRY] == LINES
    assert S.PACK_WORDS == (58, 59, 62, 63, 120, 121, 123, 124, 125, 129, 130, 131, 132)
    assert S.MARKER_ID == 57 and S.MARKER2_ID == 60 and sorted(S.WORD_IDS) == sorted((57, 60) + S.PACK_WORDS)
    S.check_registry()
    assert [S.vid(k) for k, *_ in LINES] == [*range(0xCC, 0xE2), *range(0xE4, 0xEE), 0xEF, 0xF0, 0xF1, 0xF2]
    assert [p.key for p in S.REGISTRY if p.word == 59 and p.lsb <= 11 < p.lsb + p.width] == ["version_knob.lock"]
    assert S.next_place(1, S.REGISTRY[:16]) == (59, 11, 0xDD), "and so is vid 0xDC: never given out"
    assert S.next_place(1) == NEXT, "a new setting: the next free bits and vid"
    assert S.next_place(22, S.REGISTRY[:5]) == (59, 0, 0xD1), "the next word when it does not fit"
    assert S.STORAGE_ORDER == (58, 59, 62, 63, 120, 121, 123, 124, 125, 129, 130, 131, 132, 61, 74, 122, 118, 119)
    assert S.next_place(2) == NEXT, "past words 59 and 62: the next ID in the storage order (63 taken up to bit 2)"
    full_up = S.REGISTRY + tuple(S.Place(f"x.{w}", "x", w, 0, 27, 0x180 + w, None) for w in S.PACK_WORDS[2:])
    assert raises(lambda: S.next_place(1, full_up)), "every pack word full: the shipped IDs are not taken"
    no129 = tuple(p for p in full_up if p.word not in (129, 130))
    assert S.next_place(1, no129) == (130, 0, NEXT[2]), "HX Edit's restore writes over 129: passed over"
    assert raises(lambda: S.check_registry(S.REGISTRY + (S.Place("look_a.x", "look_a", 129, 0, 1, NEXT[2], None),)))


def test_interface():
    """The interface (interface_settings.py): Look A unless set to Default, on a page of its own, after Browsing, only in a
    build that can carry Look A; room for two more looks in its field."""
    import interface_settings as I
    assert S.GROUPS[-4] == "interface" and "interface" not in S.ALWAYS
    s, asked = I.SETTINGS
    S.check(s)
    S.check(asked)
    assert (asked.key, asked.default, asked.hidden) == ("interface.asked", 0, True), "not asked yet, and on no page"
    assert (s.key, s.choices, s.default, s.category) == ("interface.look", ("Default", "Look A"), 1, S.UNBOUND)
    S.check(S.Setting(s.key, s.label, ("Default", "Look A", "B", "C"), default=1))
    meter = {"NAM_DSP_METER": "1"}
    for mix, want in (("ML", True), ("SMNLFIV", True), ("M", False), ("SMNFIV", False), ("", False)):
        assert I.wanted({"METRO_MIX": mix, **meter}) == want, mix
    assert I.wanted(meter) and not I.wanted({}), "without --mix: a build with the meter can get Look A"
    m = types.SimpleNamespace(ENABLED=True, SETTINGS=I.SETTINGS, SETTINGS_TITLE=I.SETTINGS_TITLE, __name__=I.__name__)
    entries = S.collect([m, module(True, FILTER)])
    assert S.unbound_pages([m, module(True, FILTER)], entries)[-1] == ("Unbound: Interface (restart to apply)", [0xE4] + [S.EMPTY] * 5)
    assert "interface.look" not in full(S.collect([module(True, FILTER)]))


def test_pictures():
    """Block Pictures and Focus View (pictures_settings.py): On unless set to Off, on a page of their own, in every build with the
    picture store."""
    import pictures_settings as P
    assert S.GROUPS[-3] == "pictures" and "pictures" not in S.ALWAYS
    for s, key in zip(P.SETTINGS, ("pictures.blocks", "pictures.focus_view"), strict=True):
        S.check(s)
        assert (s.key, s.choices[P.OFF], s.choices[P.ON], s.default, s.category) == (key, "Off", "On", P.ON, S.UNBOUND)
    assert P.wanted({"NAM_EMMC_ART": "1"}) and not P.wanted({})
    assert P.AT == 0x284E8A68 and P.OFF_IS == (S.PACK_WORD | 1 << P.LSB) >> 27 << 1 | 1
    m = types.SimpleNamespace(ENABLED=True, SETTINGS=P.SETTINGS, SETTINGS_TITLE=P.SETTINGS_TITLE, __name__=P.__name__)
    entries = S.collect([m, module(True, FILTER)])
    assert S.unbound_pages([m, module(True, FILTER)], entries)[-1] == ("Unbound: Pictures", [0xE6, 0xE7] + [S.EMPTY] * 4)


def test_marker():
    """Marker 57 is the magic alone; marker 2 (ID 60) has one bit per group the build sets up."""
    e = S.collect([module(True, FILTER)])
    assert S.groups_mask(e) == 0b110, "the filter and Look A (in every build with settings)"
    want = {57: 0x5E7 << 20, 60: 0x5E8 << 19 | 0b110}
    assert struct.unpack("<30I", S.words(e)) == tuple(x for i in S.WORD_IDS for x in (want.get(i, S.PACK_WORD), S.NONE))
    assert S.PACK_WORD == 0x50000000


def test_collect_rules():
    got = S.collect([module(True, FILTER)])
    assert full(got) == ["ir_filter.enabled", "look_a.model_list_view", "look_a.name_entry"]
    assert [e.place.key for e in got if not e.full] == ["dsp_meter.blocks", "dsp_meter.paths"], "old values only"
    assert got[0] == S.Entry(FILTER, S.registry(FILTER.key), True)
    assert S.collect([module(False, FILTER)]) == ()
    place = S.Place("ir_filter.enabled", "ir_filter", 58, 3, 1, 0xCE, 0)
    bad = [
        S.Setting("ir_filter.enabled", ("A" * 13, "B"), ("Off", "On")),             # label part too long
        S.Setting("ir_filter.enabled", ("A", "B" * 13), ("Off", "On")),
        S.Setting("ir_filter.enabled", ("A", "B"), ("Off",)),                       # one choice
        S.Setting("ir_filter.enabled", ("A", "B"), tuple("abcdefghijklmnopq")),     # 17 choices
        S.Setting("ir_filter.enabled", ("A", "B"), ("x" * 16, "On")),               # choice too long
        S.Setting("ir_filter.enabled", ("A", "B"), ("Off", "On"), default=2),       # default out of range
        S.Setting("ir_filter.enabled", ("A", "B"), ("Off", "On"), category="Nope"),
        S.Setting("ir_filter.enabled", ("A", "B"), lo=5, hi=4),                     # empty number range
        S.Setting("ir_filter.enabled", ("A", "B"), lo=0, hi=10000),                 # number too big
        S.Setting("ir_filter.enabled", ("A\nC", "B"), ("Off", "On")),               # a control character in a label
        S.Setting("ir_filter.enabled", ("A", "B"), ("O\0f", "On")),                 # ... in a choice
        S.Setting("ir_filter.enabled", ("A", "B"), ("a", "b", "c")),                # more than its field holds
        S.Setting("ir_filter.enabled", ("A", "B"), ("Off", "On"), category="Preferences"),     # its line is Unbound
    ]
    wide = S.Place("ir_filter.enabled", "ir_filter", 58, 8, 14, 0xCE, 0)            # (so only the rule named fails)
    for k, b in enumerate(bad):
        assert raises(lambda: S.check(b, place if k >= len(bad) - 2 else wide)), b
    assert raises(lambda: S.check(FILTER, S.Place("ir_filter.enabled", "ir_filter", 58, 3, 1, 0xCE, ("Preferences", PREFS))))
    assert raises(lambda: S.collect([module(True, bad[0])])), "not its group module's declaration"
    assert raises(lambda: S.registry("other.key")), "no registry line"
    assert full(S.collect([module(True, FILTER), module(True, FILTER)])) == full(got), "one line, one entry"
    num = S.Setting("t_num.n", ("A", "B"), lo=0, hi=120, default=42)
    m = feature("t_num", [num])
    with registered(m):
        e = next(e for e in S.collect([m]) if e.place.key == num.key)
        assert e.setting == num and e.place.width == 7 and (num.min, num.max) == (0, 120)
    for b in (S.Setting("t_bad.x", ("A" * 13, "B"), ("Off", "On")), S.Setting("t_bad.x", ("A", "B"), ("Off",))):
        m = feature("t_bad", [b])
        with registered(m):
            assert raises(lambda: S.collect([m])), "a bad declaration fails the build"
    assert (FILTER.min, FILTER.max) == (0, 1)


def test_registry_rules():
    """The registry's own rules: only pack words, fields inside them and apart, one vid, key and slot each."""
    base = S.Place("ir_filter.x", "ir_filter", 62, NEXT[1], 2, NEXT[2], 1)
    S.check_registry(S.REGISTRY + (base,))
    for why, change in (("not a pack word", dict(word=56)), ("the marker", dict(word=57)),
                        ("the second marker", dict(word=60)), ("no spare ID", dict(word=64)),
                        ("a shipped ID", dict(word=74)), ("Look A's shipped ID", dict(word=118)),
                        ("past bit 26", dict(lsb=26)), ("no bits", dict(width=0)), ("overlaps", dict(word=59, lsb=10)),
                        ("a taken vid", dict(vid=0xCC)), ("not a vid", dict(vid=73)),
                        ("listed twice", dict(key="ir_filter.enabled")), ("unknown group", dict(group="nope", key="nope.x")),
                        ("not in its group", dict(key="dsp_meter.x")), ("a taken slot", dict(slot=0)),
                        ("no older build used it", dict(legacy=73))):
        bad = S.dataclasses.replace(base, **change)
        assert raises(lambda: S.check_registry(S.REGISTRY + (bad,))), why


def test_place_existing_slot():
    im = FakeImage()
    pref = setting("t_pref.a", category="Preferences")
    m = feature("t_pref", [pref])
    with registered(m, slots={pref.key: ("Preferences", PREFS + 16)}):
        entries = S.collect([m, module(True, FILTER)])
        mine = next(e for e in entries if e.place.key == pref.key)
        assert S.place(im, entries).slots == [(mine, PREFS + 16)], "Unbound and boot-placed ones are not placed"
    assert S.place(im, S.collect([module(True, FILTER)])) == S.Placement([])


def test_look_a_page():
    """Look A's settings: by their vids in every build, on their page behind the interface's only in one with Look A."""
    import interface_settings as I
    import look_settings as A
    import pictures_settings as P
    feature = lambda m: types.SimpleNamespace(ENABLED=True, SETTINGS=m.SETTINGS, SETTINGS_TITLE=m.SETTINGS_TITLE, __name__=m.__name__)
    mods, was = [feature(P), feature(I), module(True, FILTER)], A.ENABLED
    try:
        for A.ENABLED in (True, False):
            entries = S.collect(mods)
            pages = S.unbound_pages(mods, entries)
            want = ["Unbound: Interface (restart to apply)"] + ["Unbound: Look A"] * A.ENABLED + ["Unbound: Pictures"]
            assert [t for t, _ in pages][-len(want):] == want and ("Unbound: Look A" in [t for t, _ in pages]) == A.ENABLED
            assert not A.ENABLED or pages[-2][1] == [0xCF, 0xD0] + [S.EMPTY] * 4
            assert {"look_a.model_list_view", "look_a.name_entry"} <= set(full(entries))
            table = S.table_bytes(entries, None, 0, pages)
            shown = {struct.unpack_from("<H", table, S.HEAD + S.E_SIZE * k)[0] for k in range(table[2])
                     if table[S.HEAD + S.E_SIZE * k + 5] & S.F_SHOWN}
            assert ({0xCF, 0xD0} <= shown) == A.ENABLED == bool({0xCF, 0xD0} & shown) and {0xE4, 0xE6, 0xE7} <= shown
    finally:
        A.ENABLED = was
    assert S.groups_mask(entries) >> S.GROUPS.index("look_a") & 1, "marker 2's bit stays where it was"
    assert S.GROUPS.index("look_a") == 2


def test_stock_slots():
    """Nothing is placed on a slot in use or outside the table."""
    pref = setting("t_pref.a", category="Preferences")
    def entry(at):
        return S.Entry(pref, S.Place(pref.key, "look_a", *NEXT[:2], 1, NEXT[2], ("Preferences", at)), True)

    for at, why in ((PREFS + 24, "past it"), (PREFS + 17, "not a slot")):
        assert raises(lambda: S.place(FakeImage(), (entry(at),))), why
    im = FakeImage()                                                        # a slot in use stops the build (apply)
    for va, stock in S.STOCK.items():
        im.wr(va, stock)
    try:
        S.apply(im, 0x1001F000, {}, (), S.place(im, (entry(PREFS + 14),)))
        raise RuntimeError("a slot in use was written")
    except AssertionError as e:
        assert "is not empty" in str(e), e
    for key in ("look_a.model_list_view", "look_a.name_entry"):            # Look A's lines can't be declared again
        other = S.Setting(key, ("A", "B"), ("Off", "On"))
        assert raises(lambda: S.collect([module(True, other)]))


def test_default_category_is_unbound():
    assert FILTER.category == S.UNBOUND == "Unbound"
    assert "ir_filter.enabled" in full(S.collect([module(True, FILTER)]))


def test_loaded_features_need_no_list():
    """A new feature module is found by its declaration and registry line alone (no edit in stage_main)."""
    s = setting("made_up_feature.flag", ("Off", "On"))
    m = feature("made_up_feature", [s], "Made Up")
    with registered(m):
        assert m in S.loaded_features()
        entries = S.collect(S.loaded_features())
        assert S.Entry(s, S.registry(s.key), True) in entries
        assert S.unbound_pages([m], entries) == [("Unbound: Made Up", [S.vid(s.key)] + [S.EMPTY] * 5)]
        other = types.ModuleType("not_a_feature")
        other.__file__ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "x.py")
        other.ENABLED, other.SETTINGS = True, (s,)
        sys.modules["not_a_feature"] = other
        try:
            assert other not in S.loaded_features(), "only modules beside settings.py are features"
        finally:
            sys.modules.pop("not_a_feature", None)


def test_unbound_pages():
    """A page per feature, in GROUPS order, each setting on its registry slot (6 a page), empty where none."""
    d = [setting(f"f_seven.d{k}") for k in range(7)]
    one = feature("f_one", [setting("f_one.a")], "One")
    gap = feature("f_gap", [setting("f_gap.a"), setting("f_gap.b")])
    seven = feature("f_seven", d, "Seven")
    off = feature("f_off", [setting("f_off.a")], "Off", enabled=False)
    pref = feature("f_pref", [setting("f_pref.a", category="Preferences")], "Pref")
    mods = (one, gap, seven, off, pref)
    slots = {"f_gap.a": 2, "f_gap.b": 9, "f_pref.a": ("Preferences", PREFS + 16)}
    with registered(*mods, slots=slots):
        v = S.vid
        entries = S.collect(list(mods))
        got = S.unbound_pages([pref, seven, off, gap, one], entries)          # (the modules' order does not matter)
        e = S.EMPTY
        assert got == [("Unbound: One", [v("f_one.a")] + [e] * 5),
                       ("Unbound: f_gap", [e, e, v("f_gap.a"), e, e, e]),
                       ("Unbound: f_gap", [e, e, e, v("f_gap.b"), e, e]),
                       ("Unbound: Seven", [v(s.key) for s in d[:6]]),
                       ("Unbound: Seven", [v(d[6].key)] + [e] * 5)], got
    long = feature("f_long", [setting("f_long.a")], "x" * 55)
    with registered(long):
        assert raises(lambda: S.unbound_pages([long], S.collect([long]))), "titles fit the 64-byte title"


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
    assert dsp_meter.SETTINGS == (
        S.Setting("dsp_meter.blocks", ("DSP Meter", "Blocks"), ("On", "Off"), default=1),     # 0 = On (dm_cfg)
        S.Setting("dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1))
    assert dsp_meter.SETTINGS_TITLE == "DSP Meter"
    m = types.SimpleNamespace(ENABLED=True, SETTINGS=dsp_meter.SETTINGS, SETTINGS_TITLE="DSP Meter", __name__="dsp_meter")
    entries = S.collect([m])
    assert [e.setting for e in entries if e.full and e.place.group == "dsp_meter"] == list(dsp_meter.SETTINGS)
    assert S.unbound_pages([m], entries) == [("Unbound: DSP Meter", [0xCC, 0xCD] + [S.EMPTY] * 4)]
    p = dsp_meter.patches(0x1001F000, dsp_meter.load()[1])
    assert 0x280941C0 not in p and not any(0x28097C58 <= va < 0x2809A000 or 0x280C3E08 <= va < 0x280C3EA4
                                                  for va in p), "labels, slots and value text are the framework's"


def test_hidden_setting_on_no_page():
    """A hidden setting (no slot on its registry line) is stored, checked and in the table like any other, under its vid,
    but on no Unbound page and no stock slot, and not marked shown."""
    vis = setting("f_hidden.vis")
    hid = S.Setting("f_hidden.saved", ("H", "Saved"), lo=0, hi=15, hidden=True)
    pref = setting("f_hidden.pref", category="Preferences", hidden=True)
    m = feature("f_hidden", [vis, hid, pref], "Hidden")
    with registered(m, slots={hid.key: None, pref.key: None}):
        entries = S.collect([m])
        assert {vis.key, hid.key, pref.key} <= set(full(entries))
        ub = S.unbound_pages([m], entries)
        assert ub == [("Unbound: Hidden", [S.vid(vis.key)] + [S.EMPTY] * 5)]
        pl = S.place(FakeImage(), entries)
        assert pl.slots == []
        t = S.table_bytes(entries, pl, 0, ub)
        rows = {r[0]: r for r in (struct.unpack_from("<HBBBBHHHHBB", t, S.HEAD + S.E_SIZE * k) for k in range(t[1]))}
        row = rows[S.vid(hid.key)]
        assert row[4] == S.F_NUMBER and row[5] != S.NO_STRINGS and row[6:9] == (0, 15, 0), "its range, its label, not shown"
        assert rows[S.vid(vis.key)][4] & S.F_SHOWN and not rows[S.vid(pref.key)][4] & S.F_SHOWN
    only = feature("f_only", [S.Setting("f_only.x", ("H", "X"), lo=0, hi=3, hidden=True)], "Only")
    with registered(only, slots={"f_only.x": None}):
        assert S.unbound_pages([only], S.collect([only])) == [], "only hidden settings: no page"
    with registered(m, slots={hid.key: 1, pref.key: None}):
        assert raises(lambda: S.collect([m])), "a hidden setting with a slot"
    with registered(m, slots={vis.key: None, hid.key: None, pref.key: None}):
        assert raises(lambda: S.collect([m])), "no slot, but not hidden"


def test_malformed_settings_fail_the_build():
    """A feature module whose SETTINGS is not a tuple of Setting is an error, not silently left out."""
    for bad in (((74, b"x", 0),), [S.Setting("t.x", ("A", "B"), ("A", "B"))]):
        m = feature("clash", [])
        m.SETTINGS = bad
        sys.modules[m.__name__] = m
        try:
            assert raises(lambda: S.loaded_features()), bad
        finally:
            sys.modules.pop(m.__name__, None)


def test_feature_order_is_stable():
    """Features are found in SETTINGS_ORDER (default 100), then module name order, not import order."""
    a = feature("zeta_feature", [setting("zeta_feature.a")], "Zeta")
    b = feature("alpha_feature", [setting("alpha_feature.b")], "Alpha")
    c = feature("mid_feature", [setting("mid_feature.c")], "Mid")
    c.SETTINGS_ORDER = 10
    for m in (a, b, c):                                            # imported in this order
        sys.modules[m.__name__] = m
    try:
        got = [m.__name__ for m in S.loaded_features() if m in (a, b, c)]
        assert got == ["mid_feature", "alpha_feature", "zeta_feature"], got
    finally:
        for m in (a, b, c):
            sys.modules.pop(m.__name__, None)


def test_tab_sites():
    assert all(va % 4 == 0 for va in S.TAB_HOOKS), "8-byte trampolines need word-aligned sites"
    assert S.TAB_CODE[S.GRID_MAP] == (bytes.fromhex("0001020304050000"), bytes.fromhex("00010203040506ff")), \
        "the grid map and its two pad bytes, checked as one"
    assert S.GRID_MAP + 6 not in S.TAB_CODE


def test_doc_matches_registry():
    """docs/SETTINGS.md has a table row for every registry line: its key, vid and field, as settings.py has them."""
    doc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "SETTINGS.md"), encoding="utf-8").read()
    for p in S.REGISTRY:
        row = f"| `{p.key}` | 0x{p.vid:02X} | {p.word} | {p.lsb} | {p.width} |"
        assert row in doc, row


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
print("settings registry: OK")
