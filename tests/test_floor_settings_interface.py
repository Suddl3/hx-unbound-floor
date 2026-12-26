"""The interface setting (interface_settings.py): the page "Unbound: Interface (restart to apply)".

Without firmware: the page by mix, and every other page the same with and without it. With the stock Helix Floor 3.80.0
.hxf (not in the repo: point HX_FLOOR_HXF at it), on built images whose main program runs in the emulator
(tests/test_floor_settings_packs.Fw): the page only with Look A, the setting through the stock functions, and
its value kept between builds. What the boot code makes of it: floor/test_look_boot.py."""
import concurrent.futures as cf
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_settings_packs import FLOOR, Fw, LIMITS_GET, SCRATCH, V  # noqa: E402
import interface_settings as I  # noqa: E402  (floor/, by test_floor_settings_packs)
import settings as S  # noqa: E402

KEY = "interface.look"
PAGE = ("Unbound: Interface (restart to apply)", [0xE4])
LOOK_A = ("Unbound: Look A", [0xCF, 0xD0])              # behind it: Look A's own settings (look_settings.py)
PICTURES = ("Unbound: Pictures", [0xE6, 0xE7])          # (pictures_settings.py)
POWERCAB = ("Unbound: Powercab", [0xE9, 0xEA, 0xEB])  # the last (powercab_vol.py)
PAGES_OF = """
import json
import dsp_meter, ir_filter, version_knob_settings, metro_settings, browse_settings, interface_settings, pictures_settings, settings as S
feats = S.loaded_features()
entries = S.collect(feats)
print(json.dumps([S.unbound_pages(feats, entries), [e.place.key for e in entries if e.full], S.has_module()]))
"""


def pages(mix, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("NAM_") and k not in ("BROWSE", "METRONOME", "METRO_MIX")}
    e.update(env)
    if mix is not None:
        e["METRO_MIX"] = mix
    r = subprocess.run([sys.executable, "-c", PAGES_OF], env=e, cwd=FLOOR, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def test_the_page_is_only_with_look_a():
    """A process per build: the switches are read at import. None: a build without --mix, which can get Look A later."""
    on = dict(NAM_DSP_METER="1", METRONOME="1", BROWSE="1", NAM_EMMC_ART="1")
    whole = lambda *p: [[title, vids + [S.EMPTY] * (S.PER_PAGE - len(vids))] for title, vids in p]
    without, keys, _ = pages("MNF", **on)
    assert not {PAGE[0], LOOK_A[0]} & {t for t, _ in without} and KEY not in keys and without[-1:] == whole(PICTURES)
    for mix in ("MNLF", "ML", None):
        got, have, _ = pages(mix, **on)
        assert got == without[:-1] + whole(PAGE, LOOK_A, PICTURES), mix
        assert have == keys[:-2] + [KEY, "interface.asked"] + keys[-2:], mix
    assert pages(None) == [[], [], False], "no feature of its own: no module"


BUILDS = {"look": "ML", "plain": "M"}


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    tmps = {key: tmp_path_factory.mktemp("look") for key in BUILDS}

    def build(key):
        env = dict(os.environ, NAM_STAGE_DIR=str(tmps[key] / "stage"), METRO_BANK="small")
        out = tmps[key] / "out.hxf"
        r = subprocess.run([sys.executable, str(FLOOR / "build_floor2.py"), stock, "--mix", BUILDS[key], "-o", str(out)],
                           env=env, cwd=FLOOR, capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        return out
    with cf.ThreadPoolExecutor(2) as pool:
        return dict(zip(BUILDS, pool.map(build, BUILDS)))


def table(f):
    return S.read_blob(lambda va, n: bytes(f.u.mem_read(va, n)))


@pytest.mark.firmware
def test_built_images(images):
    f, plain = Fw(images["look"]), Fw(images["plain"])
    t, other = table(f), table(plain)
    assert t["pages"][-4:] == [PAGE, LOOK_A, PICTURES, POWERCAB], t["pages"]
    assert other["pages"][-2:] == [PICTURES, POWERCAB] and t["pages"][:-4] == other["pages"][:-2], "the other pages unmoved"
    assert other["groups"][-2:] == ["pictures", "powercab_vol"]
    assert t["groups"] == other["groups"][:-2] + ["interface", "pictures", "powercab_vol"], t["groups"]
    f.boot()
    v, s = V[KEY], I.SETTINGS[0]
    assert f.rec(62) == S.PACK_WORD and f.get(v) == I.LOOK_A
    page = t["pages"].index(PAGE)
    assert f.repaint(6, page, 62) == [0] and f.repaint(6, page, 58) == []
    assert f.label(v) == "\n".join(s.label) and [f.text(v, n) for n in (0, 1)] == ["Default", "Look A"]
    f.u.mem_write(SCRATCH + 0x400, bytes(0x28))
    assert f.call(LIMITS_GET, v, SCRATCH + 0x400) == 0
    w = struct.unpack("<10I", f.u.mem_read(SCRATCH + 0x400, 0x28))
    assert (w[1], w[3], w[5], w[7], w[9]) == (v, 1, 0, 1, 1), w
    assert f.step(v, -4) == 1 and f.get(v) == I.DEFAULT and f.rec(62) == S.PACK_WORD | 1 << 8
    assert f.step(v, 4) == 1 and f.rec(62) == S.PACK_WORD, "only its own bits"
    for word in (0, 0xFFFFFFFF, 0x3FF, S.PACK_WORD | 2 << 8, S.PACK_WORD | 3 << 8):
        f.set(62, word)                             # never set, unreadable, or a look this build does not know
        assert f.get(v) == I.LOOK_A, hex(word)


@pytest.mark.firmware
def test_values_kept_over_a_build_without_look_a(images):
    """Default, chosen in the first-time question, through an install of the build without the page and back."""
    word = S.PACK_WORD | 1 << 8 | 1 << 10
    f, plain = Fw(images["look"]), Fw(images["plain"])
    f.boot()
    file = {i: f.rec(i) for i in S.WORD_IDS}
    file[62] = word
    plain.boot(file, install=True)
    assert plain.rec(62) == word
    f.boot({i: plain.rec(i) for i in S.WORD_IDS}, install=True)
    assert f.rec(62) == word and f.get(V[KEY]) == I.DEFAULT and f.get(V["interface.asked"]) == 1


def test_no_page_title_overruns_the_knob_panels_buffer():
    """The stock's set-title routine (0x280cd274) copies 64 bytes: every feature's page title has to fit with its NUL, and
    a longer one stops the build."""
    import importlib
    names = ("dsp_meter", "ir_filter", "version_knob_settings", "metro_settings", "browse_settings", "interface_settings",
             "look_settings", "pictures_settings")
    for name in names:
        title = f"{S.UNBOUND}: {S.feature_title(importlib.import_module(name))}"
        assert len(title) <= S.TITLE_MAX == 63, title
    look = next(x for x in I.SETTINGS if x.key == KEY)

    class Long:
        SETTINGS_TITLE = "x" * (S.TITLE_MAX - len(S.UNBOUND) - 2)
        SETTINGS, ENABLED, __name__ = (look,), True, "long"

    entries = S.collect([Long])
    assert len(S.unbound_pages([Long], entries)[0][0]) == S.TITLE_MAX
    Long.SETTINGS_TITLE += "x"
    with pytest.raises(ValueError):
        S.unbound_pages([Long], entries)
