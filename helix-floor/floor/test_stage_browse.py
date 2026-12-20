"""stage_browse (BROWSE=1): browsing settings' module and hooks written into Entry 0.

The stage's own steps run here on the stock file's Entry 0 with made-up patches (no build and no compiler); it needs
the stock firmware (HX_FLOOR_HXF).

- the switch: every --mix build has browsing unless BROWSE=0, and a build without --mix refuses BROWSE=1;
- the module is the prebuilt one (browse_prebuilt.py), taken with no compiler; a part left out, an address or a define
  of a test's own is compiled;
- the module's place is the stock DSP-program copy, and every hook of browse.py names the stock bytes of its site;
- only the patches' bytes change, and entries 1..15 stay as they were;
- a site that no longer holds its stock bytes, a place that is in use and a site the metronome writes at run time each
  stop the build, naming the address, before anything is written.
- BROWSE_PARTS: every possible set of parts builds (zig) and links, a left-out part's sites stay stock, all parts are
  the module phase 3 names, and a list that can't be built stops with a message."""
import hashlib
import os
import struct
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS  # noqa: E402

sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import browse  # noqa: E402
import browse_settings  # noqa: E402
import build_floor2 as B  # noqa: E402  (main() is never called here)
import stage_browse  # noqa: E402
import stage_main  # noqa: E402
import stage_metro  # noqa: E402

HXF = os.environ.get("HX_FLOOR_HXF")
NEW = bytes.fromhex("11223344")


def need():
    if not HXF:
        pytest.skip("needs HX_FLOOR_HXF")


def stock():
    need()
    data, _ = pa.load_l6ia_from_any(HXF)
    return data, pa.get_entry_swapped(data, 0)


def made_up(e0, sites=3):
    """Patches in browse.patches()'s form: a 64 B module and the first `sites` real hooks with made-up new bytes."""
    hooks = browse.hooks(3)[:sites]
    return [(browse.BASE, None, bytes(range(64)))] + [(h[0], bytes.fromhex(h[2]), NEW) for h in hooks]


def changed(a, b):
    """The file offsets where a and b differ."""
    assert len(a) == len(b)
    return {i for k in range(0, len(a), 4096) if a[k:k + 4096] != b[k:k + 4096]
            for i in range(k, min(k + 4096, len(a))) if a[i] != b[i]}


@pytest.mark.parametrize("flag,args", [("1", []), ("1", ["-o", "x.hxf"])])
def test_build_refuses_the_flag_without_mix(flag, args, tmp_path):
    env = dict(os.environ, BROWSE=flag)
    env.pop("METRONOME", None)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), str(tmp_path / "none.hxf")] + args,
                       cwd=HERE, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode != 0 and stage_browse.NEEDS in r.stderr, r.stdout[-500:] + r.stderr[-1500:]


def test_the_stages_follow_the_switch():
    assert [browse_settings.wanted(env) for env in ({}, {"BROWSE": "0"}, {"BROWSE": "1"})] == [False, False, True]


@pytest.mark.parametrize("value, left_out", [(None, False), ("1", False), ("0", True)])
def test_every_mix_has_it_unless_told(value, left_out, tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("BROWSE", "METRONOME", "BROWSE_PARTS", "BROWSE_PHASE")}
    if value is not None:
        env["BROWSE"] = value
    assert B.mix_env("MI")["BROWSE"] == B.mix_env("")["BROWSE"] == "1"
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), str(tmp_path / "none.hxf"), "--mix", "MI"],
                       cwd=HERE, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode != 0 and "none.hxf" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]     # (no stock file)
    assert ("this mix without browsing settings" in r.stdout) == left_out, r.stdout[-800:]


def test_the_prebuilt_module_is_taken_without_a_compiler(monkeypatch):
    import browse_prebuilt
    import look_boot
    import look_panel
    monkeypatch.delenv("BROWSE_COMPILE", raising=False)
    monkeypatch.delenv("LOOK_COMPILE", raising=False)

    class Compiled(Exception):
        pass

    def compile_(*a, **k):
        raise Compiled
    monkeypatch.setattr(look_boot, "compile_", compile_)
    monkeypatch.setattr(look_panel, "compiled", compile_)
    assert browse.build(ALL) == browse_prebuilt.module()
    assert set(browse_prebuilt.looks()) == {"panel", "far"}
    for ask in (dict(parts="presets"), dict(parts=ALL, at=browse.BASE + 4), dict(parts=ALL, defs=("-DX",)),
                dict(parts=ALL, names=("br_tail",))):
        with pytest.raises(Compiled):
            browse.build(**ask)
    monkeypatch.setenv("BROWSE_COMPILE", "1")
    for work in (lambda: browse.build(ALL), browse_prebuilt.looks):
        with pytest.raises(Compiled):
            work()


def test_check_mix():
    with pytest.raises(SystemExit) as e:
        stage_browse.check_mix(None)
    assert "--mix" in str(e.value)
    for mix in ("", "MNLFI", "SPMNLCIV", "F"):
        stage_browse.check_mix(mix)


def test_the_place_and_every_site_are_stock():
    _, e0 = stock()
    im = stage_main.Image(e0)
    assert hashlib.md5(im.rd(browse.BASE, browse.END - browse.BASE)).hexdigest() == stage_browse.PLACE_MD5
    for site, _, want, sym, _ in browse.hooks(3):
        assert im.rd(site, 4).hex() == want, (hex(site), sym)


def test_writes_the_patches_and_nothing_else():
    _, e0 = stock()
    patches = made_up(e0, len(browse.hooks(3)))
    new, log = stage_browse.apply_e0(e0, patches)
    im = stage_main.Image(e0)
    allowed = set(range(8, 12))                        # Entry 0's header CRC
    for at, _, b in patches:
        allowed |= set(range(im.fo(at, len(b)), im.fo(at, len(b)) + len(b)))
        assert stage_main.Image(new).rd(at, len(b)) == b, hex(at)
    assert changed(e0, new) <= allowed, sorted(map(hex, changed(e0, new) - allowed))[:8]
    assert f"{browse.BASE:#x}" in log and f"{len(patches) - 1} sites" in log


def test_refuses_a_changed_site():
    _, e0 = stock()
    patches = made_up(e0)
    im = stage_main.Image(e0)
    at = patches[-1][0]
    im.wr(at, b"\xde\xad\xbe\xef")
    with pytest.raises(SystemExit) as e:
        stage_browse.apply_e0(bytes(im.b), patches)
    assert f"{at:#x}" in str(e.value) and "deadbeef" in str(e.value) and patches[-1][1].hex() in str(e.value)


@pytest.mark.parametrize("off", [0, 0x8000, 0xFFFF])
def test_refuses_a_used_place(off):
    _, e0 = stock()
    im = stage_main.Image(e0)
    im.wr(browse.BASE + off, bytes([im.rd(browse.BASE + off, 1)[0] ^ 1]))
    with pytest.raises(SystemExit) as e:
        stage_browse.apply_e0(bytes(im.b), made_up(e0))
    assert f"{browse.BASE:#x}" in str(e.value)


def test_refuses_a_site_the_metronome_writes_at_run_time(monkeypatch):
    _, e0 = stock()
    at, n = stage_metro.sites()[0]
    patches = made_up(e0) + [(at, stage_main.Image(e0).rd(at, 4), NEW)]
    monkeypatch.delenv("METRONOME", raising=False)
    stage_browse.apply_e0(e0, patches)                     # without the metronome nobody else writes it
    monkeypatch.setenv("METRONOME", "1")
    with pytest.raises(SystemExit) as e:
        stage_browse.apply_e0(e0, patches)
    assert f"{at:#x}" in str(e.value) and "metronome" in str(e.value)
    stage_browse.apply_e0(e0, made_up(e0, len(browse.hooks(3))))     # and no real hook is one of them


def with_parts(e0, parts):
    """Entry 0 with a reset-copy blob of parts (address, bytes) behind segment 2, as stage_look and stage_metro add it."""
    segs = stage_main.segments(e0)
    out = bytearray(e0[:0x34])
    for _, off, size, base, _ in segs:
        d = e0[off:off + size]
        if base == 0x28000000:
            assert base + size == stage_metro.BLOB_AT
            d += struct.pack("<2I", stage_metro.MAGIC, len(parts))
            for at, b in parts:
                d += struct.pack("<2I", at, len(b) // 4) + b
        out += struct.pack("<3I", len(d), base, len(out) + 12 + len(d)) + d
    struct.pack_into("<I", out, 4, len(out))
    return l6ia.fix_internal_crcs(bytes(out))


def branch(at, to):
    """A 4-byte b.w at `at`."""
    import arm_guards
    off = to - at - 4
    s, i1, i2 = off < 0, off >> 23 & 1, off >> 22 & 1
    b = struct.pack("<2H", 0xF000 | s << 10 | off >> 12 & 0x3FF,
                    0x9000 | (1 - (i1 ^ s)) << 13 | (1 - (i2 ^ s)) << 11 | off >> 1 & 0x7FF)
    assert to in arm_guards.branch_targets(at, b)
    return b


PART, OTHER = stage_metro.BLOB_AT + 8 + 8, 0x29F80000           # where the first part is stored; an address of Look A's


@pytest.mark.parametrize("where", ["stock code", "added to the segment", "another part", "a part before the bank",
                                   "a part behind the bank"])
def test_refuses_a_branch_into_a_site(where):
    _, e0 = stock()
    patches = made_up(e0, len(browse.hooks(3)))
    site, bank = patches[-1][0], (stage_metro.metro_bank.BANK, bytes(64))
    pad = bytes(60)
    if where in ("stock code", "added to the segment"):
        im = stage_main.Image(e0)
        at = 0x28090000 if where == "stock code" else 0x28001000              # (stage_main puts the NAM tables there)
        im.wr(at, branch(at, site + 2))
        bad = bytes(im.b)
    elif where == "another part":
        bad = with_parts(e0, [(OTHER, branch(PART, site + 2) + pad)])
    elif where == "a part before the bank":
        bad = with_parts(e0, [(OTHER, pad + branch(PART + 60, site + 2)), bank])
    else:
        bad = with_parts(e0, [bank, (OTHER, branch(PART + 64 + 8, site + 2) + pad)])
    with pytest.raises(SystemExit) as e:
        stage_browse.apply_e0(bad, patches)
    assert "branch" in str(e.value) and f"{site:#x}" in str(e.value)


@pytest.mark.parametrize("off", [0, 60])
def test_refuses_a_module_that_branches_into_a_site(off):
    """The module is written after the scan of the segment, so it is looked at for itself."""
    _, e0 = stock()
    patches = made_up(e0, len(browse.hooks(3)))
    site = patches[-1][0]
    mod = bytearray(64)
    mod[off:off + 4] = branch(browse.BASE + off, site + 2)
    with pytest.raises(SystemExit) as e:
        stage_browse.apply_e0(e0, [(browse.BASE, None, bytes(mod))] + patches[1:])
    assert "branch" in str(e.value) and f"{site:#x}" in str(e.value)
    mod[off:off + 4] = branch(browse.BASE + off, site + 4)                    # back behind the site: what a hook does
    stage_browse.apply_e0(e0, [(browse.BASE, None, bytes(mod))] + patches[1:])


def test_the_sound_bank_is_not_taken_for_code():
    """The metronome's sounds lie behind segment 2's code; without Look A two samples read as a branch into a site."""
    import arm_guards
    _, e0 = stock()
    patches = made_up(e0, len(browse.hooks(3)))
    bank = stage_metro.bank()
    inside = {at + 2 for at, s, _ in patches if s is not None}
    assert inside & arm_guards.branch_targets(PART, bank)                     # (else this test shows nothing)
    stage_browse.apply_e0(with_parts(e0, [(stage_metro.metro_bank.BANK, bank)]), patches)
    with pytest.raises(SystemExit):                                           # the same bytes as anything else's
        stage_browse.apply_e0(with_parts(e0, [(stage_metro.metro_bank.BANK + 4, bank)]), patches)


def test_the_other_entries_stay(tmp_path, monkeypatch):
    data, e0 = stock()
    patches = made_up(e0)
    monkeypatch.setattr(browse, "patches", lambda phase=None: patches)
    out = str(tmp_path / "out.l6ia")
    stage_browse.apply_l6ia(HXF, out)
    img, _ = pa.load_l6ia_from_any(out)
    assert pa.get_entry_swapped(img, 0) == stage_browse.apply_e0(e0, patches)[0] != e0
    n = len(l6ia.parse(data))
    assert n == len(l6ia.parse(img)) == 16
    for i in range(1, n):
        assert pa.get_entry_swapped(img, i) == pa.get_entry_swapped(data, i), i


SETS = ("presets", "presets,chain", "presets,picker", "presets,picker,chain", "presets,picker,wheel",
        "presets,picker,wheel,chain")
ALL = SETS[-1]


def tuples():
    """(the part, the row) of every hook the tuples name."""
    for part, table in (("presets", browse.CORE_HOOKS + browse.PRESET_HOOKS), ("picker", browse.PICKER_HOOKS),
                        ("wheel", browse.WHEEL_HOOKS), ("chain", browse.CHAIN_HOOKS + browse.CHAIN_DRAW_HOOKS)):
        for h in table:
            yield part, h
    for h in browse.DRAW_HOOKS:
        yield {1: "presets", 2: "picker", 3: "chain"}[h[4]], h


@pytest.mark.parametrize("parts", SETS)
def test_a_set_of_parts_builds_and_leaves_the_others_stock(parts):
    names = tuple(parts.split(","))
    hooks = browse.hooks(parts)
    want = {h[0] for part, h in tuples() if part in names}
    assert {h[0] for h in hooks} == want and len(hooks) == len(want)
    patches = browse.patches(parts)             # it links: every hook's symbol is there, nothing missing is called
    word = struct.unpack_from("<I", patches[0][2], 4)[0]
    out = sum(bit for bit, name in ((1, "picker"), (2, "wheel"), (4, "chain")) if name not in names)
    assert word == 3 | out << 8, hex(word)
    _, e0 = stock()
    im = stage_main.Image(stage_browse.apply_e0(e0, patches)[0])
    for _, h in tuples():
        if h[0] not in want:
            assert im.rd(h[0], 4).hex() == h[2], (hex(h[0]), h[3])


def test_a_part_left_out_takes_no_room():
    size = {parts: len(browse.build(parts)[0]) for parts in ("presets", "presets,chain", "presets,picker", ALL)}
    assert size["presets"] < size["presets,chain"] < size[ALL]
    assert size["presets"] < size["presets,picker"] < size[ALL]


def test_all_parts_are_phase_3_and_the_other_phases_are_sets():
    for phase, parts in ((1, "presets"), (2, "presets,picker,wheel"), (3, ALL)):
        assert browse.parts_of(phase) == browse.parts_of(parts) == tuple(parts.split(","))
        assert browse.hooks(phase) == browse.hooks(parts)
    assert browse.build(3)[0] == browse.build(ALL)[0]


def test_presets_and_chain_have_no_picker_or_wheel_hook():
    hooks = browse.hooks("presets,chain")
    other = {h[0] for h in browse.PICKER_HOOKS + browse.WHEEL_HOOKS} | {h[0] for h in browse.DRAW_HOOKS if h[4] == 2}
    assert not other & {h[0] for h in hooks}
    syms = [h[3] for h in hooks]
    assert "br_draw_presets" in syms and "br_chain_press" in syms and "br_draw_picker" not in syms


@pytest.mark.parametrize("site", [0x280D5222, 0x28104484])
def test_a_site_named_twice_stops(monkeypatch, site):
    monkeypatch.setattr(browse, "WHEEL_HOOKS", ((site, "bl", "00000000", "br_x", 2),))
    with pytest.raises(AssertionError, match="hooked twice"):
        browse.hooks(ALL)


@pytest.mark.parametrize("env,parts", [
    ({}, ALL), ({"BROWSE_PARTS": ""}, ALL), ({"BROWSE_PHASE": "1"}, "presets"),
    ({"BROWSE_PHASE": "2"}, "presets,picker,wheel"), ({"BROWSE_PHASE": "3"}, ALL),
    ({"BROWSE_PARTS": "chain, presets"}, "presets,chain"), ({"BROWSE_PARTS": "chain"}, "presets,chain"),
    ({"BROWSE_PARTS": "wheel,picker"}, "presets,picker,wheel")])
def test_the_environment_s_parts(env, parts):
    assert browse.env_parts(env) == tuple(parts.split(","))


@pytest.mark.parametrize("env,says", [
    ({"BROWSE_PARTS": "presets,blocks"}, "blocks"), ({"BROWSE_PARTS": "presets,wheel"}, "picker"),
    ({"BROWSE_PARTS": "presets", "BROWSE_PHASE": "1"}, "both"), ({"BROWSE_PHASE": "4"}, "BROWSE_PHASE")])
def test_a_list_that_cannot_be_built_stops(env, says):
    with pytest.raises(SystemExit) as e:
        browse.env_parts(env)
    assert says in str(e.value), e.value


def test_the_build_stops_on_such_a_list_before_anything_is_built(tmp_path):
    env = dict(os.environ, BROWSE="1", BROWSE_PARTS="wheel")
    env.pop("BROWSE_PHASE", None)
    env.pop("METRONOME", None)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), str(tmp_path / "none.hxf"), "--mix",
                        "MNLFI"], cwd=HERE, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode != 0 and "the wheel needs the picker" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]


def test_the_log_names_the_parts(monkeypatch):
    _, e0 = stock()
    monkeypatch.setattr(browse, "PARTS", ("presets", "chain"))
    _, log = stage_browse.apply_e0(e0, made_up(e0))
    assert log.startswith("stage_browse: parts presets,chain; module ")
