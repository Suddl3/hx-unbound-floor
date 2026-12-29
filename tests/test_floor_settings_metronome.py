"""The metronome's settings on the pack words (metro_settings.py, METRONOME=1), on built images whose main program runs in
the emulator with the stock code around our hooks (tests/test_floor_settings_packs.Fw). Two builds with the metronome,
MI (DSP meter and IR filter) and I (the filter alone), and MI without it; from the stock Helix Floor 3.80.0 .hxf (not in
the repo: point HX_FLOOR_HXF at it).

- every setting at its default after a boot, its label, range and choices through the stock functions, the knob changing
  only its field;
- an install over the file an older build leaves (plain values on every ID of the pool): the metronome at its defaults,
  the settings older builds shipped carried over;
- a switch saved by a build whose default was FS5 is the same switch here, but for FS5 itself (never told from unset): FS11;
- a build without the metronome in between keeps its values; both builds have each setting in the same place;
- the fullest build without the store, whose settings module is elsewhere, works the same;
- the editor's table: eleven settings on two pages, the hidden record not shown."""
import concurrent.futures as cf
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_settings_packs import CTX, FLOOR, Fw, LIMITS_GET, RESET, SCRATCH, V  # noqa: E402
import settings as S  # noqa: E402  (floor/, by test_floor_settings_packs)
import metro_settings as M  # noqa: E402

pytestmark = pytest.mark.firmware
SHOWN = [s for s in M.SETTINGS if not s.hidden]
SAVED = "metronome.dest_saved"
FULLEST = "SPMNIV+"                     # (a build's key: its mix, + with the metronome)
GROUPS = S.MAGIC2 << 19 | 0b111 | 1 << S.GROUPS.index("pictures")
WITH = GROUPS | 1 << S.GROUPS.index("metronome")


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    """{key: the image}: the PC builder's --mix, the metronome on where the key has a +."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")

    keys = ("MI+", "I+", "MI", FULLEST)
    tmps = {key: tmp_path_factory.mktemp("metro") for key in keys}

    def build(key):
        tmp = tmps[key]
        env = dict(os.environ, NAM_STAGE_DIR=str(tmp / "stage"), METRO_BANK="small", METRONOME="1" if key[-1] == "+" else "0",
                   BROWSE="0", NAM_PC_VOLUME="0")        # (their pages: test_floor_settings_browse.py, _powercab.py)
        out = tmp / "out.hxf"
        r = subprocess.run([sys.executable, str(FLOOR / "build_floor2.py"), stock, "--mix", key.strip("+"), "-o", str(out)],
                           env=env, cwd=FLOOR, capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        return out
    with cf.ThreadPoolExecutor(4) as pool:
        return dict(zip(keys, pool.map(build, keys)))


def fw(images, key):
    return Fw(images[key])


def values(f):
    return {s.key: f.get(V[s.key]) for s in M.SETTINGS}


DEFAULTS = {s.key: s.default for s in M.SETTINGS}


def test_the_fullest_build_without_the_store(images):
    """Every screen module, the live look and the metronome: the cave is full and the block looks take the last room after
    segment 1, so the settings module is in the tables' hole behind the metronome; it works there as elsewhere."""
    import json
    live = json.loads(images[FULLEST].with_name("out.hxf.live.json").read_text())
    room = {k: int(v, 16) for k, v in live["metro_room"].items()}
    assert int(live["settings"], 16) == room["at"] + (room["size"] + 3 & ~3)
    f = fw(images, FULLEST)
    f.boot(install=True)
    assert values(f) == DEFAULTS and f.step(V["metronome.on"], 4) == 1 and f.get(V["metronome.on"]) == 1
    assert f.label(V["metronome.on"]) == "Metronome\nOn/Off" and f.repaint(6, 2, 58) == list(range(6))


def test_defaults_labels_ranges(images):
    for key in ("MI+", "I+"):
        f = fw(images, key)
        f.boot()
        groups = WITH if key == "MI+" else WITH & ~(1 | 1 << S.GROUPS.index("pictures"))      # (I+: no meter, no store)
        assert [f.rec(i) for i in range(57, 61)] == [S.MAGIC << 20, S.PACK_WORD, S.PACK_WORD, groups]
        assert values(f) == DEFAULTS and f.get(V["metronome.on"]) == 0, "Off"
        for s in M.SETTINGS:
            v = V[s.key]
            assert f.label(v) == "\n".join(s.label), s.key
            f.u.mem_write(SCRATCH + 0x400, bytes(0x28))
            assert f.call(LIMITS_GET, v, SCRATCH + 0x400) == 0
            w = struct.unpack("<10I", f.u.mem_read(SCRATCH + 0x400, 0x28))
            assert (w[1], w[3], w[5], w[7], w[9]) == (v, s.default, s.min, s.max, s.default), (s.key, w)
            if not s.hidden:
                assert [f.text(v, k) for k in range(len(s.choices))] == list(s.choices), s.key


def test_knob_changes_only_its_field(images):
    f = fw(images, "MI+")
    f.boot()
    assert f.step(V["dsp_meter.paths"], 4) == 1 and f.step(V["ir_filter.enabled"], -4) == 1
    want = dict(DEFAULTS)
    for s in SHOWN:                                             # up to the last value, then one more: no change
        p = S.registry(s.key)
        before = {w: f.rec(w) for w in S.PACK_WORDS}
        while f.get(V[s.key]) < s.max:
            assert f.step(V[s.key], 4) == 1 and f.posted() == [p.word], s.key
        assert f.step(V[s.key], 4) == 0 and f.posted() == []
        want[s.key] = s.max
        assert values(f) == want, s.key
        mask = (1 << p.width) - 1 << p.lsb
        assert all((f.rec(w) ^ before[w]) & ~(mask if w == p.word else 0) == 0 for w in S.PACK_WORDS), s.key
    assert f.get(V["dsp_meter.paths"]) == 2 and f.get(V["ir_filter.enabled"]) == 0
    f.call(RESET, CTX, V["metronome.level"], 1)
    assert f.get(V["metronome.level"]) == DEFAULTS["metronome.level"]


def test_unbound_pages_repaint(images):
    f = fw(images, "MI+")
    f.boot()
    assert f.repaint(6, 2, 58) == list(range(6)) and f.repaint(6, 2, 59) == []      # after the meter's and the filter's
    assert f.repaint(6, 3, 58) == [0] and f.repaint(6, 3, 59) == [1, 2, 3]
    assert f.repaint(6, 3, 62) == [4, 5]


def old_file():
    """The file of an older build with the metronome, meter, filter and Look A: marker 57 with every ID's bit, the
    values stored plainly, 58..60 as the stock code leaves them."""
    ids = [i for i in S.POOL if i not in (57, 58, 59, 60)]
    plain = {62: 2, 63: 9, 120: 3, 121: 0, 123: 10, 124: 0, 125: 4, 129: 1, 130: 2, 131: 4, 132: 1 | 3 << 2}
    return {57: S.MAGIC << 20 | sum(1 << S.POOL.index(i) for i in ids), 58: 1023, 59: 0, 60: 1023,
            61: 0, 74: 0, 122: 2, 118: 0, 119: 0, **plain}


# What a build with FS5 as its default keeps in the switch's field for each choice (read from such a build), and the switch here
SAVED_SWITCH = {"FS1": (4, "FS1"), "FS2": (5, "FS2"), "FS3": (6, "FS3"), "FS4": (7, "FS4"), "FS5": (0, "Default (FS11)"),
                "FS7": (1, "FS7"), "FS8": (2, "FS8"), "FS9": (3, "FS9"), "FS10": (12, "FS10"), "FS11": (13, "FS11")}


@pytest.mark.parametrize("install", [True, False], ids=["update", "start"])
def test_a_switch_saved_with_the_old_default(images, install):
    p, v = S.registry("metronome.switch"), V["metronome.switch"]
    assert (p.word, p.lsb, p.width) == (58, 8, 4)
    f = fw(images, "MI+")
    for old, (bits, now) in SAVED_SWITCH.items():
        f.boot({57: S.MAGIC << 20, 58: S.PACK_WORD | bits << 8, 59: S.PACK_WORD, 60: WITH}, install=install)
        got = f.get(v)
        assert f.text(v, got) == now, old
        assert f"FS{M.SWITCH_KS[got] + 1}" == ("FS11" if old == "FS5" else old)


def test_install_over_an_older_metronome_build(images):
    f = fw(images, "MI+")
    f.boot(old_file(), install=True)
    assert values(f) == DEFAULTS, "never read from the plain IDs: the metronome starts Off, at its defaults"
    assert [f.get(V[k]) for k in ("dsp_meter.blocks", "dsp_meter.paths", "ir_filter.enabled", "look_a.model_list_view",
                                  "look_a.name_entry")] == [0, 2, 0, 0, 0], "the shipped ones carried over"
    assert f.rec(57) == S.MAGIC << 20 and f.rec(60) == WITH


def test_values_kept_through_builds(images):
    """The metronome build -> the filter alone with it -> a build without it -> back, an install each time."""
    a, b, off = fw(images, "MI+"), fw(images, "I+"), fw(images, "MI")
    a.boot(install=True)
    for key, d in (("metronome.on", 4), ("metronome.switch", 8), ("metronome.beats", 12), ("metronome.accent", -4),
                   ("metronome.tap_light", -4), ("metronome.click_to", 8), ("dsp_meter.paths", 4)):
        assert a.step(V[key], d) == 1, key
    want, file = values(a), a.file_now()
    assert want != DEFAULTS
    b.boot(file, install=True)
    assert values(b) == want
    off.boot(b.file_now(), install=True)
    assert (off.rec(58), off.rec(59)) == (file[58], file[59]), "a build without the metronome leaves its bits"
    assert off.step(V["dsp_meter.blocks"], -4) == 1 and off.step(V["ir_filter.enabled"], -4) == 1
    a.boot(off.file_now(), install=True)
    assert values(a) == want and a.get(V["dsp_meter.paths"]) == 2 and a.get(V["dsp_meter.blocks"]) == 0
    a.restore()
    assert values(a) == DEFAULTS and (a.rec(58), a.rec(59)) == (S.PACK_WORD, S.PACK_WORD)


def table(images, key):
    f = fw(images, key)
    return S.read_blob(lambda va, n: bytes(f.u.mem_read(va, n)))


def test_the_editors_table(images):
    on, only, off = (table(images, k) for k in ("MI+", "I+", "MI"))
    assert on["groups"] == ["dsp_meter", "ir_filter", "look_a", "metronome", "pictures"] and "metronome" not in off["groups"]
    v = [V[s.key] for s in SHOWN]
    pages = [("Unbound: Metronome", v[:6]), ("Unbound: Metronome", v[6:])]
    assert on["pages"][-3:-1] == pages == only["pages"][-2:] and not any("Metronome" in t for t, _ in off["pages"])
    e, e2 = ({x["vid"]: x for x in t["entries"]} for t in (on, only))
    for s in M.SETTINGS:
        x, p = e[V[s.key]], S.registry(s.key)
        assert x == e2[V[s.key]], f"{s.key}: not the same in both builds"
        assert (x["word"], x["lsb"], x["width"], x["min"], x["max"], x["default"], x["legacy"], x["group"]) == \
            (p.word, p.lsb, p.width, s.min, s.max, s.default, 0, "metronome")
        assert x["label"] == "\n".join(s.label) and x["shown"] == (s.key != SAVED)
        assert x["choices"] == ([] if s.hidden else list(s.choices)), s.key
    assert not set(V[s.key] for s in M.SETTINGS) & {x["vid"] for x in off["entries"]}
