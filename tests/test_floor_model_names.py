"""Model Names (names_settings.py, model_names.py, m4/names.c): both sets of names in one image, and the setting.

Without firmware: the setting's place in every mix, its page only with NAM_NAMES, the prebuilt code's source, the pack's
form. With the stock Helix Floor 3.80.0 .hxf (not in the repo: point HX_FLOOR_HXF at it), on built images whose main
program runs in the emulator: the names of both sets in every list and in Table 2, all else untouched, the start-up, the
change while it runs, identify's word. NAMES_IMAGES: a folder with the mixes of BUILDS already built
(scripts/build_mixes_parallel.py's file names, or <mix>.hxf); else the test builds them."""
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FLOOR = ROOT / "helix-floor" / "floor"
NAMES = ROOT / "helix-floor" / "names" / "real_names.csv"
for p in (str(FLOOR), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)
import model_names as M  # noqa: E402
import names_settings  # noqa: E402
import settings as S  # noqa: E402

KEY = "names.models"
WORD = S.RECORDS + S.RECORD * 62 + S.VALUE
ON, OFF = S.PACK_WORD | 1 << 13, S.PACK_WORD
BUILDS = ("M", "MN", "MNL", "MNF")
WITH = BUILDS[1:]
LISTS, LENGTHS, TABLE2, COUNT2 = 0x28134220, 0x28134350, 0x280E027C, 0x280E01DC


# ---- without firmware ----
PAGES = """
import json
import dsp_meter, ir_filter, version_knob_settings, metro_settings, browse_settings, interface_settings, names_settings
import settings as S
feats = S.loaded_features(); entries = S.collect(feats)
print(json.dumps([S.unbound_pages(feats, entries),
                  [[e.place.key, e.place.word, e.place.lsb, e.place.width, e.place.vid] for e in entries if e.full]]))
"""


def pages(mix, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("NAM_") and k not in ("BROWSE", "METRONOME", "METRO_MIX")}
    r = subprocess.run([sys.executable, "-c", PAGES], env=dict(e, METRO_MIX=mix, **env), cwd=FLOOR, capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def test_one_place_in_every_mix_and_a_page_only_with_names():
    p = S.registry(KEY)
    assert (p.word, p.lsb, p.width, p.vid) == (62, 13, 1, 0xE8)
    assert not {0xE6, 0xE7} & {q.vid for q in S.REGISTRY if q.group == "names"}
    s, = names_settings.SETTINGS
    assert s.choices[s.default] == "Default" and s.choices[M.names_settings.REAL] == "Real"
    for mix, env in (("MF", {}), ("ML", {}), ("PMLCIV", {"NAM_IR_FILTER": "1"}), ("", {})):
        on = dict(METRONOME="1", BROWSE="1", **env, **({"NAM_DSP_METER": "1"} if "M" in mix else {}))
        without, have = pages(mix, **on)
        got, have2 = pages(mix, NAM_NAMES="names.csv", **on)
        assert KEY not in [h[0] for h in have] and have2 == have + [[KEY, 62, 13, 1, 0xE8]], mix
        assert got == without + [["Unbound: Model Names", [0xE8] + [S.EMPTY] * 5]], mix


def test_the_prebuilt_code_is_its_source():
    assert json.loads(Path(M.MANIFEST).read_text())["inputs"] == M.inputs(), "run model_names.py --prebuild"
    code, syms = M.load()
    assert len(code) <= M.PACK - M.HOME and M.RECORD.size == 60
    assert M.PACK + 60 * sum(1 for _ in csv.DictReader(NAMES.open(encoding="utf-8"))) <= M.HOME_END


# ---- on images ----
def stock():
    path = os.environ.get("HX_FLOOR_HXF")
    if not path:
        pytest.skip("HX_FLOOR_HXF is not set")
    return path


def image(path):
    import patch_amp as pa
    import stage_main
    return stage_main.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(str(path))[0], 0))


@pytest.fixture(scope="module")
def names():
    """{name index: real name}"""
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock())
    import stage_main
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, stage_main.E_DB))
    return {pa.find_model(db, r["internal"])["words"][2]: r["real_name"]
            for r in csv.DictReader(NAMES.open(encoding="utf-8"))}


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    given = os.environ.get("NAMES_IMAGES")
    if given:
        found = {}
        for mix in BUILDS:
            hit = [p for p in Path(given).glob("*.hxf") if p.stem == mix or p.stem.endswith("_" + mix)]
            assert hit, f"no image of {mix} in {given}"
            found[mix] = hit[0]
        stock()
        return found
    source, tmp = stock(), tmp_path_factory.mktemp("names")

    def build(mix):
        out = tmp / f"{mix}.hxf"
        r = subprocess.run([sys.executable, str(FLOOR / "build_floor2.py"), source, "--mix", mix, "-o", str(out)], cwd=FLOOR,
                           env=dict(os.environ, NAM_STAGE_DIR=str(tmp / mix)), capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        return out
    with cf.ThreadPoolExecutor(2) as pool:
        return dict(zip(BUILDS, pool.map(build, BUILDS)))


class Unit:
    """A built image's main program, with what the module calls recorded."""
    def __init__(self, path):
        from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
        from unicorn import arm_const as a
        self.a, im = a, image(path)
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for base, size in ((0x10000000, 0x100000), (0x28000000, 0x1000000), (0x20000000, 0x100000)):
            u.mem_map(base, size)
        self.segs = [(dst, length) for _, _, length, dst, _ in im.segs]
        for _, p, length, dst, _ in im.segs:
            u.mem_write(dst, bytes(im.b[p:p + length]))
        self.calls, self.locked, self.result, self.word = [], 0, 0, None
        self.written = []
        for at in (M.SETTINGS_INIT, 0x2808C1E4, 0x28156C90, 0x28156980):
            u.hook_add(UC_HOOK_CODE, self._stub, begin=at, end=at + 1)
        u.hook_add(UC_HOOK_MEM_WRITE, lambda u, t, at, n, v, _: self.written.append(at), begin=0x10000000, end=0x28FEFFFF)

    def _stub(self, u, at, size, _):
        a = self.a
        self.calls.append(at)
        r = 0
        if at == M.SETTINGS_INIT:
            r = self.result
            if self.word is not None:
                self.put(WORD, self.word)
        elif at == 0x2808C1E4:
            self.listener = u.reg_read(a.UC_ARM_REG_R0)
        elif at == 0x28156C90:
            assert u.reg_read(a.UC_ARM_REG_R0) == 0x2817590C
            r = self.locked
        u.reg_write(a.UC_ARM_REG_R0, r & 0xFFFFFFFF)
        u.reg_write(a.UC_ARM_REG_PC, u.reg_read(a.UC_ARM_REG_LR) | 1)

    def run(self, at, *args):
        a, u = self.a, self.u
        for r, v in zip((a.UC_ARM_REG_R0, a.UC_ARM_REG_R1), args):
            u.reg_write(r, v)
        u.reg_write(a.UC_ARM_REG_SP, 0x28FF8000)
        u.reg_write(a.UC_ARM_REG_LR, 0x28FF0001)
        u.emu_start(at | 1, 0x28FF0000, count=5_000_000)
        assert u.reg_read(a.UC_ARM_REG_PC) == 0x28FF0000 and u.reg_read(a.UC_ARM_REG_PRIMASK) == 0
        return u.reg_read(a.UC_ARM_REG_R0)

    def rd(self, at, n):
        return bytes(self.u.mem_read(at, n))

    def get(self, at):
        return struct.unpack("<I", self.rd(at, 4))[0]

    def put(self, at, v):
        self.u.mem_write(at, struct.pack("<I", v))

    def boot(self, word=None):
        """App init's call, as it is in the image."""
        self.word = word
        site = self.rd(M.SITE, 4)
        assert site == M.branch(M.load()[1]["nm_boot"])
        return self.run(M.load()[1]["nm_boot"], 0x12345678)

    def tick(self, word=None):
        if word is not None:
            self.put(WORD, word)
        self.calls.clear()
        self.run(self.get(self.listener + 8) & ~1)
        return self.get(M.HOME + M.HEAD_STATE)

    def all(self):
        return {dst: self.rd(dst, n) for dst, n in self.segs}


def live(rd):
    """The names as the firmware finds them: ({(row, name index): (address, name)}, the items' likewise)."""
    import patch_amp as pa
    u32 = lambda at: struct.unpack("<I", rd(at, 4))[0]
    tab, n = u32(TABLE2), pa._decode_thumb_movw(rd(COUNT2, 4))[1]
    rows = {(i, u32(tab + 44 * i)): (tab + 44 * i + 4, rd(tab + 44 * i + 4, 16)) for i in range(n)}
    items = {}
    for k in range(19 * 4):
        at, n = u32(LISTS + 4 * k), u32(LENGTHS + 4 * k)
        for i in range(n if at else 0):
            items[k, i, u32(at + 48 * i + 4)] = (at + 48 * i + 14, rd(at + 48 * i + 14, 26))
    return rows, items


def feat(unit):
    at = unit.get(M.HOME + M.HEAD_FEAT)
    return unit.rd(at, 4).decode()


@pytest.fixture(scope="module")
def originals():
    im = image(stock())
    rows, items = live(im.rd)
    by_row, by_item = {ni: n for (_, ni), (_, n) in rows.items()}, {}
    for (_, _, ni), (_, n) in items.items():
        by_item.setdefault(ni, set()).add(n)
    return by_row, by_item


@pytest.mark.firmware
@pytest.mark.parametrize("mix", WITH)
def test_both_sets_everywhere_and_nothing_else(images, names, originals, mix):
    unit = Unit(images[mix])
    before = unit.all()
    rows, items = live(unit.rd)
    assert {ni for _, ni in rows} >= set(names) and {k[2] for k in items} >= set(names)
    ours = 0
    for (_, ni), (_, name) in rows.items():
        if ni in originals[0]:
            assert name == originals[0][ni], ni
        else:
            ours += 1
    assert ours, "NAM's own rows are there"
    for (_, _, ni), (_, name) in items.items():
        assert ni not in names or {name} == originals[1][ni]
    unit.run(M.load()[1]["nm_apply"], 1)
    rows2, items2 = live(unit.rd)
    assert rows2.keys() == rows.keys() and items2.keys() == items.keys()
    fields = set()
    for was, now, size in ((rows, rows2, 16), (items, items2, 26)):
        for key, (at, name) in now.items():
            real = names.get(key[-1])
            assert name == (was[key][1] if real is None else real.encode().ljust(size, b"\0")), key
            if real is not None:
                fields.update(range(at, at + size))
    at = unit.get(M.HOME + M.HEAD_FEAT)
    fields.update(range(at, at + 4), range(M.HOME + M.HEAD_STATE, M.HOME + M.HEAD_STATE + 4))
    assert set(unit.written) - set(range(0x28FF0000, 0x28FF8000)) <= fields, "a write outside the names"
    after = unit.all()
    for base in before:
        for i, (x, y) in enumerate(zip(before[base], after[base])):
            assert x == y or base + i in fields, hex(base + i)
    unit.run(M.load()[1]["nm_apply"], 0)
    assert unit.all() == before, "Default again: the bytes of the image"


@pytest.mark.firmware
@pytest.mark.parametrize("mix", WITH)
def test_start_up(images, names, mix):
    ni = min(names)
    for word, state in ((ON, 1), (OFF, 0), (0, 0), (0xFFFFFFFF, 0), (1 << 13, 0), (0x48000000 | 1 << 13, 0)):
        unit = Unit(images[mix])
        default = live(unit.rd)
        assert unit.boot(word) == 0 and unit.calls == [M.SETTINGS_INIT, 0x2808C1E4], hex(word)
        assert unit.get(M.HOME + M.HEAD_STATE) == state and feat(unit) == ("line", "real")[state], hex(word)
        got = next(n for (_, i), (_, n) in live(unit.rd)[0].items() if i == ni)
        assert (live(unit.rd) == default) == (not state) and (got == names[ni].encode().ljust(16, b"\0")) == bool(state)
        assert unit.rd(unit.listener + 0x10, 1) == b"\3" and unit.get(unit.listener + 8) & 1
    unit = Unit(images[mix])                    # the settings could not start: the stock's own result, nothing done
    unit.result = -1
    assert unit.boot(ON) == 0xFFFFFFFF and unit.calls == [M.SETTINGS_INIT] and unit.get(M.HOME + M.HEAD_STATE) == 0


@pytest.mark.firmware
def test_a_change_while_it_runs(images):
    unit = Unit(images["MNL"])
    model_list, home, layer, panel = 0x28175358, 0x2818C21C, 0x28185240, 0x28185254
    unit.boot(OFF)
    default = live(unit.rd)

    def at(shown=0, on_home=1, on_layer=1):
        unit.put(model_list, shown)
        unit.put(home, on_home)
        unit.u.mem_write(layer, bytes([on_layer]))
    at()
    assert unit.tick() == 0 and unit.calls == [], "nothing to do: no lock"
    for screen in (dict(shown=1), dict(on_layer=2)):
        at(**screen)
        assert unit.tick(ON) == 0 and unit.calls == [] and live(unit.rd) == default, screen
    at()
    unit.locked = 1
    assert unit.tick() == 0 and unit.calls == [0x28156C90] and live(unit.rd) == default, "a frame is being drawn"
    unit.locked = 0
    unit.put(panel, 1)
    unit.put(panel + 0x9C, 0)
    assert unit.tick() == 1 and unit.calls == [0x28156C90, 0x28156980] and live(unit.rd) != default
    assert unit.get(panel + 0x9C) == 1 and feat(unit) == "real", "the block's panel draws itself anew"
    unit.put(panel + 0x9C, 7)                   # a count of its own is left alone
    at(on_home=0, on_layer=5)                   # Global Settings: the knob
    assert unit.tick(OFF) == 0 and live(unit.rd) == default and unit.get(panel + 0x9C) == 7 and feat(unit) == "line"
    unit.put(panel, 0)
    unit.put(panel + 0x9C, 0)
    assert unit.tick(ON) == 1 and unit.get(panel + 0x9C) == 0, "no panel on show"
    assert unit.tick(0) == 0 and live(unit.rd) == default, "a word without its mark is Default"


@pytest.mark.firmware
@pytest.mark.parametrize("mix", BUILDS)
def test_identify_and_the_settings_table(images, mix):
    unit = Unit(images[mix])
    table = S.read_blob(unit.rd)
    page = ("Unbound: Model Names", [0xE8])
    assert (page in [(t, list(v)) for t, v in table["pages"]]) == ("N" in mix)
    if "N" in mix:
        assert [p for p in table["pages"] if p[0] != "Unbound: Powercab"][-1] == page and unit.get(M.HOME) == M.MAGIC
        at = unit.get(M.HOME + M.HEAD_FEAT)
        assert unit.rd(at - 1, 5) == b"\xa4line"
        import unbound_info
        head = unit.u.mem_read(at - 200, 200)
        assert b"\xa4feat" in head and unbound_info.pack("real") not in bytes(head)
    else:
        im = image(stock())
        assert unit.rd(M.HOME, M.HOME_END - M.HOME) == im.rd(M.HOME, M.HOME_END - M.HOME) and unit.rd(M.SITE, 4) == im.rd(M.SITE, 4)
        assert hashlib.md5(im.rd(M.HOME, M.HOME_END - M.HOME)).hexdigest() == M.HOME_MD5


@pytest.mark.firmware
def test_no_name_is_another_models_in_the_other_set(images):
    """Look A keeps the picture it found for a row's name (m4/look_panel.c, named / pictured): the first item with that name. A
    name in both sets must lead to the same model, or a picture kept over a change would be wrong. The pictures themselves:
    floor/test_names_screens.py."""
    unit, sets = Unit(images["MNL"]), []
    for real in (0, 1):
        unit.run(M.load()[1]["nm_apply"], real)
        first = {}
        for (_, _, ni), (_, name) in live(unit.rd)[1].items():
            first.setdefault(name, ni)
        sets.append(first)
    assert sets[0].keys() & sets[1].keys() and sets[0].keys() != sets[1].keys()
    assert not [n for n in sets[0].keys() & sets[1].keys() if sets[0][n] != sets[1][n]]
