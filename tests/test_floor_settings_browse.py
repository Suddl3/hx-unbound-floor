"""Browsing's settings (browse_settings.py; in every --mix and web build): the page "Unbound: Browsing".

Without firmware: the registry lines, the declarations, and the pages with the switch on and off beside the metronome's.
With the stock Helix Floor 3.80.0 .hxf (not in the repo: point HX_FLOOR_HXF at it), on built images
whose main program runs in the emulator (tests/test_floor_settings_packs.Fw): the page is in every image but a BROWSE=0
one, the four settings work through the stock functions, and their values are kept between builds with and without
the feature."""
import concurrent.futures as cf
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_settings_packs import CTX, FLOOR, Fw, GET_VALUE, LIMITS_GET, RESET, SCRATCH, V  # noqa: E402
import browse_settings as B  # noqa: E402  (floor/, by test_floor_settings_packs)
import settings as S  # noqa: E402

PLACES = [("browse.presets", 59, 12, 4, 0xDD, 0), ("browse.blocks", 59, 16, 4, 0xDE, 1),
          ("browse.chain", 59, 20, 4, 0xDF, 2), ("browse.back", 59, 24, 3, 0xE0, 3)]
KEYS = [p[0] for p in PLACES]
MINE_LINES = [p for p in S.REGISTRY if p.group == "browse"]
MINE = 0x7FFF << 12                                     # their bits of word 59: 12..26
KEPT = S.Place("look_a.version", "look_a", 59, 11, 1, 0xDC, None)     # bit 11 and this vid: the version knob's (PR 87)
LOADS = ("Default", "Click", "0.5 s", "1 s", "1.5 s", "2 s", "3 s", "5 s")
TITLE = "Unbound: Browsing"
PAGE = (TITLE, [0xDD, 0xDE, 0xDF, 0xE0])


def test_registry_lines():
    """Their places, by value: what next_place gives after the lines before them and the kept one; a new group, the last one."""
    first = [p.key for p in S.REGISTRY].index(KEYS[0])                 # (the Version knob's line, step 2, after them)
    assert [(p.key, p.word, p.lsb, p.width, p.vid, p.slot) for p in S.REGISTRY[first:first + 4]] == PLACES
    before = S.REGISTRY[:first]                                         # (the version knob's line, PR 87, is in it)
    for key, word, lsb, width, vid, _ in PLACES:
        assert S.next_place(width, before) == (word, lsb, vid), key
        before += (S.registry(key),)
    assert all(p.group == "browse" and not p.legacy for p in S.REGISTRY[first:first + 4])
    assert S.GROUPS[S.GROUPS.index("metronome") + 1] == "browse" and S.GROUP_MODULES["browse"] == "browse_settings"
    S.check_registry()
    assert [(p.word, p.lsb, p.width, p.vid) for p in (S.registry("version_knob.lock"), KEPT)] == [(59, 11, 1, 0xDC)] * 2           # bit 11 and vid 0xDC: the version knob's


def test_declarations():
    """A stored value is its place in the list: never reorder, add new choices at the end."""
    assert B.SETTINGS == (
        S.Setting("browse.presets", ("Presets", "Load"), LOADS),
        S.Setting("browse.blocks", ("Blocks", "Load"), LOADS),
        S.Setting("browse.chain", ("Chain", "Select"), LOADS),
        S.Setting("browse.back", ("Highlight", "Goes Back"), ("Never", "3 s", "5 s", "10 s", "20 s")))
    assert B.SETTINGS_TITLE == "Browsing"
    assert B.DELAYS_MS == (0, 0, 500, 1000, 1500, 2000, 3000, 5000) and B.BACK_MS == (0, 3000, 5000, 10000, 20000)
    assert len(B.DELAYS_MS) == len(LOADS) and len(B.BACK_MS) == len(B.SETTINGS[3].choices)
    for s in B.SETTINGS:
        S.check(s)


PAGES_OF = """
import json
import dsp_meter, ir_filter, metro_settings, browse_settings, settings as S
feats = S.loaded_features()
entries = S.collect(feats)
print(json.dumps([S.unbound_pages(feats, entries), S.has_module()]))
"""


@pytest.mark.parametrize("browse", [None, "", "0", "1"])
@pytest.mark.parametrize("metronome", ["", "1"])
def test_pages_by_switch(browse, metronome):
    """A process per combination: the switches are read at import."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NAM_") and k not in ("BROWSE", "METRONOME")}
    env.update(METRONOME=metronome)
    if browse is not None:
        env["BROWSE"] = browse
    r = subprocess.run([sys.executable, "-c", PAGES_OF], env=env, cwd=FLOOR, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    pages, has = json.loads(r.stdout)
    titles = ["Unbound: Metronome"] * 2 * (metronome == "1") + [TITLE] * (browse == "1")
    assert [t for t, _ in pages] == titles and has == bool(titles)
    if browse == "1":
        assert pages[-1] == [TITLE, PAGE[1] + [S.EMPTY] * 2], "one page, in the design's order"


def test_every_build_can_import_the_groups():
    """The build finds a feature by its imported module (stage_main imports each), and settings.py imports every group's
    module by name, so the web builder must fetch each one."""
    main = (FLOOR / "stage_main.py").read_text(encoding="utf-8")
    worker = (FLOOR.parents[1] / "floor-web/floor-worker.js").read_text(encoding="utf-8")
    sources = worker.split("var SOURCES = [")[1].split("];")[0]
    for g, module in S.GROUP_MODULES.items():
        assert f'"helix-floor/floor/{module}.py"' in sources, f"floor-worker.js SOURCES: {module}.py"
        if g not in S.ALWAYS:
            assert re.search(rf"^import {module}\b", main, re.M), f"stage_main.py does not import {module}"


# ---- built images ------------------------------------------------------------------------------------------------------

BUILDS = {"plain": ("MI", "0", "0"), "metro": ("MI", "1", "0"), "browse": ("MI", "0", ""), "both": ("MI", "1", "1"),
          "alone": ("", "0", "1")}         # (mix, METRONOME, BROWSE: "0" = without, else in); alone: no other feature has a page


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    """{key: the image}: the PC builder's --mix with the switches of BUILDS."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    tmps = {key: tmp_path_factory.mktemp("browse") for key in BUILDS}

    def build(key):
        mix, metronome, browse = BUILDS[key]
        tmp = tmps[key]
        env = dict(os.environ, NAM_STAGE_DIR=str(tmp / "stage"), METRO_BANK="small", METRONOME=metronome, BROWSE=browse,
                   NAM_PC_VOLUME="0")                    # (the Powercab page: test_floor_settings_powercab.py)
        out = tmp / "out.hxf"
        r = subprocess.run([sys.executable, str(FLOOR / "build_floor2.py"), stock, "--mix", mix, "-o", str(out)],
                           env=env, cwd=FLOOR, capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        return out
    with cf.ThreadPoolExecutor(4) as pool:
        return dict(zip(BUILDS, pool.map(build, BUILDS)))


def fw(images, key):
    return Fw(images[key])


def values(f):
    return [f.get(V[k]) for k in KEYS]


def table(images, key):
    f = fw(images, key)
    return S.read_blob(lambda va, n: bytes(f.u.mem_read(va, n)))


@pytest.mark.firmware
def test_the_page_is_in_browse_builds_only(images):
    t = {key: table(images, key) for key in BUILDS}
    for key, (_, _, browse) in BUILDS.items():
        vids = {e["vid"] for e in t[key]["entries"]}
        if browse != "0":                                       # ("": not set, so in)
            last = -1 if key == "alone" else -2                 # (Pictures behind it, but alone)
            assert t[key]["pages"][last] == PAGE and t[key]["groups"][last] == "browse", key
        else:
            assert not vids & set(PAGE[1]) and "browse" not in t[key]["groups"], key
            assert not any(title == TITLE for title, _ in t[key]["pages"]), key
    assert t["alone"]["pages"] == [PAGE] and t["alone"]["groups"] == ["look_a", "browse"]
    for key in ("browse", "both", "alone"):
        e = {x["vid"]: x for x in t[key]["entries"]}
        for s in B.SETTINGS:
            x, p = e[V[s.key]], S.registry(s.key)
            assert (x["word"], x["lsb"], x["width"], x["min"], x["max"], x["default"], x["legacy"], x["group"]) == \
                (p.word, p.lsb, p.width, 0, s.max, 0, 0, "browse"), (key, s.key)
            assert x["label"] == "\n".join(s.label) and x["choices"] == list(s.choices) and x["shown"], (key, s.key)


@pytest.mark.firmware
@pytest.mark.parametrize("key, page", [("browse", 2), ("both", 4), ("alone", 0)])
def test_on_the_unit(images, key, page):
    """Defaults, labels, ranges and words through the stock functions; the knob changes only its field."""
    f = fw(images, key)
    f.boot()
    assert f.rec(60) == S.MAGIC2 << 19 | sum(1 << S.GROUPS.index(g) for g in table(images, key)["groups"])
    assert f.rec(59) == S.PACK_WORD and values(f) == [0, 0, 0, 0]
    assert f.repaint(6, page, 59) == [0, 1, 2, 3] and f.repaint(6, page, 58) == []
    for s in B.SETTINGS:
        v, p = V[s.key], S.registry(s.key)
        assert f.label(v) == "\n".join(s.label), s.key
        f.u.mem_write(SCRATCH + 0x400, bytes(0x28))
        assert f.call(LIMITS_GET, v, SCRATCH + 0x400) == 0
        w = struct.unpack("<10I", f.u.mem_read(SCRATCH + 0x400, 0x28))
        assert (w[1], w[3], w[5], w[7], w[9]) == (v, 0, 0, s.max, 0), (s.key, w)
        assert [f.text(v, k) for k in range(len(s.choices))] == list(s.choices), s.key
        others = {w: f.rec(w) for w in S.PACK_WORDS}
        while f.get(v) < s.max:
            assert f.step(v, 4) == 1 and f.posted() == [59], s.key
        assert f.step(v, 4) == 0 and f.posted() == []
        mask = (1 << p.width) - 1 << p.lsb
        assert all((f.rec(w) ^ others[w]) & ~(mask if w == 59 else 0) == 0 for w in S.PACK_WORDS), s.key
    assert values(f) == [s.max for s in B.SETTINGS]
    f.call(RESET, CTX, V["browse.chain"], 1)
    assert f.get(V["browse.chain"]) == 0
    f.restore()
    assert values(f) == [0, 0, 0, 0] and f.rec(59) == S.PACK_WORD


@pytest.mark.firmware
def test_a_write_leaves_every_other_bit(images):
    """Each step of each setting, up and down, and its reset: the word's mark (bits 27..31), the metronome's bits 0..10
    and bit 11 stay as they were, and so do the other three settings. (One case: every test process builds its images.)"""
    for key in ("browse", "both", "alone"):
        f = fw(images, key)
        f.boot()
        file = f.file_now()

        def moved(write, p):
            was = f.rec(59)
            write()
            assert (f.rec(59) ^ was) & ~((1 << p.width) - 1 << p.lsb) == 0, (key, p.key, hex(was), hex(f.rec(59)))
        for others in (0, 1 << 11, 0x7FF, 0xFFF, 0x2A5 | 1 << 11, 0x55A):
            f.boot({**file, 59: S.PACK_WORD | others})
            assert f.rec(59) == S.PACK_WORD | others and values(f) == [0, 0, 0, 0]
            for s in B.SETTINGS:
                v, p = V[s.key], S.registry(s.key)
                for way in (4, -4, 4):
                    for _ in range(s.max):
                        moved(lambda: f.step(v, way), p)
                    assert f.get(v) == (s.max if way > 0 else 0)
            for s in B.SETTINGS[::-1]:
                moved(lambda: f.call(RESET, CTX, V[s.key], 1), S.registry(s.key))
                assert f.get(V[s.key]) == 0
            assert f.rec(59) == S.PACK_WORD | others


@pytest.mark.firmware
def test_values_kept_through_builds(images):
    """Both features -> the metronome alone -> neither -> Browsing alone -> both, an install each time: each build leaves
    the bits of the feature it lacks, on word 59, which the two share."""
    both, metro, plain, browse = (fw(images, k) for k in ("both", "metro", "plain", "browse"))
    both.boot(install=True)
    for key, steps in (("browse.presets", 1), ("browse.blocks", 7), ("browse.chain", 3), ("browse.back", 2),
                       ("metronome.tuner", 1), ("metronome.click_to", 2)):
        for _ in range(steps):
            assert both.step(V[key], 4) == 1, key
    want = values(both)
    assert want == [1, 7, 3, 2]
    mine = both.rec(59) & MINE

    metro.boot(both.file_now(), install=True)
    metro.u.mem_write(SCRATCH, bytes(8))
    assert metro.call(GET_VALUE, V["browse.presets"], SCRATCH) < 0, "not in this build: no setting"
    assert metro.get(V["metronome.tuner"]) == 1 and metro.get(V["metronome.click_to"]) == 2
    for key in ("metronome.tap_light", "metronome.tuner", "metronome.click_to"):
        assert metro.step(V[key], -4) == 1, key
    assert metro.rec(59) & MINE == mine, "a metronome knob leaves bits 12..26"

    plain.boot(metro.file_now(), install=True)
    assert plain.rec(59) == metro.rec(59) and plain.rec(58) == metro.rec(58)

    browse.boot(plain.file_now(), install=True)
    assert values(browse) == want
    theirs = browse.rec(59) & ~MINE, browse.rec(58)
    assert browse.step(V["browse.presets"], 4) == 1 and browse.step(V["browse.back"], -4) == 1
    assert (browse.rec(59) & ~MINE, browse.rec(58)) == theirs, "a Browsing knob leaves the metronome's bits"

    both.boot(browse.file_now(), install=True)
    assert values(both) == [2, 7, 3, 1]
    assert (both.get(V["metronome.tuner"]), both.get(V["metronome.click_to"])) == (0, 1)
