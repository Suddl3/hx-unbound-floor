"""The Powercab volume's settings (powercab_vol.py; in every --mix and web build): the page "Unbound: Powercab".

With the stock Helix Floor 3.80.0 .hxf (not in the repo: point HX_FLOOR_HXF at it), on built images whose main program runs in
the emulator (tests/test_floor_settings_packs.Fw): the page is in every image but a NAM_PC_VOLUME=0 one, the three settings
work through the stock functions, the module reads the same bits the settings module writes, and the values are kept
between builds with and without the feature. (The module itself: helix-floor/floor/test_powercab_vol.py.)"""
import concurrent.futures as cf
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_floor_settings_packs as packs  # noqa: E402
from test_floor_settings_packs import CTX, FLOOR, LIMITS_GET, RESET, SCRATCH, V  # noqa: E402
import powercab_vol as P  # noqa: E402  (floor/, by test_floor_settings_packs)
import settings as S  # noqa: E402

PAGE = ("Unbound: Powercab", [0xE9, 0xEA, 0xEB])
WORD = 62
BUILDS = {"all": ("MI", "1", "1", ""), "without": ("MI", "1", "1", "0"), "alone": ("", "0", "0", "1")}
# (mix, METRONOME, BROWSE, NAM_PC_VOLUME: "0" = without, else in); alone: no other feature has a page


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    """{key: the image}: the PC builder's --mix with the switches of BUILDS."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    tmps = {key: tmp_path_factory.mktemp("powercab") for key in BUILDS}

    def build(key):
        mix, metronome, browse, powercab = BUILDS[key]
        env = dict(os.environ, NAM_STAGE_DIR=str(tmps[key] / "stage"), METRO_BANK="small", METRONOME=metronome, BROWSE=browse,
                   NAM_PC_VOLUME=powercab)
        out = tmps[key] / "out.hxf"
        r = subprocess.run([sys.executable, str(FLOOR / "build_floor2.py"), stock, "--mix", mix or "none", "-o", str(out)],
                           env=env, cwd=FLOOR, capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        return out
    with cf.ThreadPoolExecutor(3) as pool:
        return dict(zip(BUILDS, pool.map(build, BUILDS)))


class Fw(packs.Fw):
    def field(self, p):
        """A registry line's value, read from its pack word (the build may have no such setting)."""
        s = S.declared()[p.key]
        return ((self.rec(p.word) >> p.lsb & (1 << p.width) - 1) ^ (s.default - s.min)) + s.min


def values(f):
    return [f.get(V[s.key]) for s in P.SETTINGS]


def table(f):
    return S.read_blob(lambda va, n: bytes(f.u.mem_read(va, n)))


def test_page(images):
    for key, (_, _, _, powercab) in BUILDS.items():
        t = table(Fw(images[key]))
        if powercab == "0":
            assert "powercab_vol" not in t["groups"] and not {e["vid"] for e in t["entries"]} & set(PAGE[1]), key
        else:
            assert t["pages"][-1] == PAGE and t["groups"][-1] == "powercab_vol", key
    assert t["pages"] == [PAGE] and t["groups"] == ["look_a", "powercab_vol"], "alone"


@pytest.mark.parametrize("key", ["all", "alone"])
def test_on_the_unit(images, key):
    """Defaults (Off, Off, 100 %), labels, ranges and choices through the stock functions; the knob changes only its field,
    and that field, where the built Powercab module looks for it, is value XOR default."""
    f = Fw(images[key])
    f.boot()
    assert f.rec(WORD) == S.PACK_WORD and values(f) == [0, 0, 9]
    live = json.loads(images[key].with_name("out.hxf.live.json").read_text())
    at, syms = int(live["pcvol"], 16), P.load()[1]
    where = list(struct.unpack("<4H", f.u.mem_read(at + syms["pv_ids"], 8)))
    where += struct.unpack("<H", f.u.mem_read(at + syms["pv_maxid"], 2))
    assert where == [WORD | 14 << 8, WORD | 16 << 8, 0, 0, WORD | 18 << 8]
    for s, w in zip(P.SETTINGS, (where[0], where[1], where[4])):
        v, p = V[s.key], S.registry(s.key)
        assert (w & 0xFF, w >> 8) == (p.word, p.lsb), s.key
        assert f.label(v) == "\n".join(s.label), s.key
        f.u.mem_write(SCRATCH + 0x400, bytes(0x28))
        assert f.call(LIMITS_GET, v, SCRATCH + 0x400) == 0
        lim = struct.unpack("<10I", f.u.mem_read(SCRATCH + 0x400, 0x28))
        assert (lim[1], lim[3], lim[5], lim[7], lim[9]) == (v, s.default, 0, s.max, s.default), (s.key, lim)
        assert [f.text(v, k) for k in range(len(s.choices))] == list(s.choices), s.key
        mask, others = (1 << p.width) - 1, {i: f.rec(i) for i in S.PACK_WORDS}
        for way in (-4, 4):
            for _ in range(s.max):
                f.step(v, way)
                assert f.rec(WORD) >> 27 == S.PACK and (f.rec(WORD) >> p.lsb & mask) ^ s.default == f.get(v), s.key
            assert f.get(v) == (0 if way < 0 else s.max), s.key
        assert all((f.rec(i) ^ others[i]) & ~(mask << p.lsb if i == WORD else 0) == 0 for i in S.PACK_WORDS), s.key
        f.call(RESET, CTX, v, 1)
        assert f.get(v) == s.default, s.key
    assert f.rec(WORD) == S.PACK_WORD


def test_values_kept_through_builds(images):
    """With it -> without it -> with it, an install each time: the build without it leaves its bits."""
    f, without = Fw(images["all"]), Fw(images["without"])
    f.boot(install=True)
    for key, d, n in (("powercab_vol.cab1", 4, 2), ("powercab_vol.cab2", 4, 3), ("powercab_vol.max", -4, 6)):
        for _ in range(n):
            assert f.step(V[key], d) == 1, key
    assert values(f) == [2, 3, 3]
    without.boot(f.file_now(), install=True)
    assert without.rec(WORD) == f.rec(WORD)
    f.boot(without.file_now(), install=True)
    assert values(f) == [2, 3, 3]


def test_plain_values_on_the_words_are_defaults(images):
    """A file with small plain values on 58, 59 and 60 (no pack word's magic, the marker naming them): an install over it
    starts the three settings, and the metronome's and Browsing's on those words, at their defaults; the plain values of the
    meter, the filter and Look A's switches are copied as always."""
    f = Fw(images["all"])
    plain = {58: 2, 59: 3, 60: 4, 61: 0, 74: 0, 122: 2, 118: 0, 119: 1}
    marker = S.MAGIC << 20 | sum(1 << S.POOL.index(i) for i in (58, 59, 60, 61, 74, 122))
    f.boot({57: marker, **plain}, install=True)
    assert values(f) == [0, 0, 9] and f.rec(WORD) == S.PACK_WORD and f.rec(59) == S.PACK_WORD
    for p in S.REGISTRY:
        if p.legacy and p.group != "version_knob":
            assert f.field(p) == plain[p.legacy], p.key
