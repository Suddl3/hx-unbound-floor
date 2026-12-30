"""stage_metro (METRONOME=1): the metronome's engine, bank and module in an MNLFI build.

The stage's own steps run here on a built MNLFI image (flag off) with a small stand-in for the M4 module wherever
metronome.py lacks build() or SITES (the stand-in's SITES are the five patch sites; its mc_init writes MARKER to mc_data). The images
are built beforehand (heavy: take build slots), into METRO_STAGE_OUT (default: a folder in TEMP):
  Helix_Floor_v3.80.0_UNBOUND_MNLFI.hxf        METRONOME=0 BROWSE=0 build_floor2.py HX_FLOOR_HXF --mix MNLFI -o <it>
  Helix_Floor_v3.80.0_UNBOUND_MNLFI_METRO.hxf  the same without METRONOME=0 (its .log beside it)
A test whose image is missing is skipped, naming it.

- check_mix refuses a build without --mix (any page mix is accepted);
- the stock bytes handed to the module are the image's at each site (the tx pointer's: its start-up literal), and the
  stage's source names no site and no stock value;
- segment 3 = Look A's audio hooks, then the click engine at m0_click.GAP's start;
- Look A's reset-copy blob gets one more part, the bank at metro_bank.BANK, and Look A's reset copy (its code as the
  image carries it, in the emulator) puts the bank and Look A's parts in place;
- entries 1..15 are unchanged; the flag-off MNLFI has none of the metronome's parts, the flag-on one has them all;
- the flag-on build's boot stub calls nc_init, afb_init, then the amp list's init, which goes on to mc_init, and returns;
- the shared base, on a flag-off `none` image (OFF_NONE, built as OFF with --mix none) with METRO_MIX "": the audio
  core's keep-alive and its three branches, then the engine; the module, its tail and its own boot stub in the
  tables' hole behind the settings, the boot site and the post pointed at them; the bank alone in a reset-copy blob, which the reset
  copy in the module's tail puts in place (in the emulator, from the reset code's call)."""
import functools
import json
import os
import re
import struct
import sys
import tempfile
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS  # noqa: E402

sys.path.insert(0, TOOLS)
import l6ia  # noqa: E402
import patch_amp as pa  # noqa: E402
import look_boot as lb  # noqa: E402
import m0_click  # noqa: E402
import metro_bank  # noqa: E402
import stage_main  # noqa: E402
import stage_metro  # noqa: E402

HXF = os.environ.get("HX_FLOOR_HXF")
OUT = os.environ.get("METRO_STAGE_OUT") or os.path.join(tempfile.gettempdir(), "metro_stage_builds")
OFF = os.path.join(OUT, "Helix_Floor_v3.80.0_UNBOUND_MNLFI.hxf")
ON = os.path.join(OUT, "Helix_Floor_v3.80.0_UNBOUND_MNLFI_METRO.hxf")
MARKER = 0x4F52544D


def standin():
    """A module with metronome's interface: SITES, ENABLED, build(at, stock) -> (code, {mc_init, mc_tick, mc_data})."""
    m = types.ModuleType("metronome")
    m.ENABLED = True
    m.SITES = ((0x280DD7C8, 8), (0x280B6238, 8), (0x28156A44, 4), (0x2808B66C, 4), (0x20009518, 4))

    def build(at, stock):
        assert at % 4 == 0 and sorted(stock) == sorted(a for a, _ in m.SITES)
        code = struct.pack("<4H2I", 0x4801, 0x4902, 0x6001, 0x4770, at + 20, MARKER)   # mc_init: *mc_data = MARKER
        code += struct.pack("<2HI", 0x4770, 0xBF00, 0)                                  # mc_tick: bx lr; mc_data
        return code + b"".join(stock[a] for a, _ in m.SITES), {"mc_init": at, "mc_tick": at + 16, "mc_data": at + 20}
    m.build = build
    m.size = lambda: len(build(0x10000000, {a: bytes(n) for a, n in m.SITES})[0])
    return m


@pytest.fixture(autouse=True)
def module(monkeypatch):
    """metronome as built when it has build(), else the stand-in."""
    try:
        import metronome
        ok = hasattr(metronome, "build") and hasattr(metronome, "SITES")
    except ImportError:
        ok = False
    if not ok:
        monkeypatch.setitem(sys.modules, "metronome", standin())
    monkeypatch.setenv("METRO_COMPILE", "1")           # (`placed` puts the module where no build does: no prebuilt one)


def need(*paths):
    if not HXF:
        pytest.skip("needs HX_FLOOR_HXF")
    for p in paths:
        if not os.path.exists(p):
            pytest.skip(f"build it first: {p} (the docstring)")


def entry0(path):
    data, _ = pa.load_l6ia_from_any(path)
    return data, pa.get_entry_swapped(data, 0)


def segs(e0):
    return {d: e0[q:q + n] for _, q, n, d, _ in stage_main.segments(e0)}


def placed(e0):
    """e0 with the module (stand-in or real) written at the end of segment 0, and its finfo (stage_full's keys)."""
    import metronome
    st = stage_metro.stock(e0)
    s = next(x for x in stage_main.segments(e0) if x[3] == 0x10000000)
    n = metronome.size()
    at = (s[3] + s[2] - n) & ~3
    code, syms = metronome.build(at, st)
    im = stage_main.Image(e0)
    im.wr(at, code)
    finfo = {"metro": dict(at=at, size=len(code), stock={f"{a:#x}": b.hex() for a, b in st.items()},
                           **{k: syms[k] for k in ("mc_init", "mc_tick", "mc_data")})}
    return bytes(im.b), finfo


@functools.lru_cache(None)
def staged():
    """(the flag-off Entry 0 with the module placed, finfo, apply_e0's Entry 0, its log, the bank)."""
    _, e0 = entry0(OFF)
    e0, finfo = placed(e0)
    bnk = metro_bank.build()
    new, log = stage_metro.apply_e0(e0, finfo, bnk)
    return e0, finfo, new, log, bnk


def blob(seg2):
    o = lb.BLOB_AT - 0x28000000
    magic, count = struct.unpack_from("<2I", seg2, o)
    q, parts = o + 8, []
    for _ in range(count):
        a, n = struct.unpack_from("<2I", seg2, q)
        parts.append((a, seg2[q + 8:q + 8 + 4 * n]))
        q += 8 + 4 * n
    assert magic == lb.MAGIC and q == len(seg2)
    return parts


def test_check_mix_refuses():
    with pytest.raises(SystemExit) as e:
        stage_metro.check_mix(None)
    assert "--mix" in str(e.value)
    for mix in ("MNLFI", "MNLI", "SPMLI", "MNFI", "", "SC"):           # any page mix: the shared base fills in
        stage_metro.check_mix(mix)


def test_stock_bytes_from_image():
    need()
    _, e0 = entry0(HXF)
    sg = segs(e0)
    st = stage_metro.stock(e0)
    import metronome
    assert sorted(st) == sorted(a for a, *_ in metronome.SITES)
    for at, b in st.items():
        if at == m0_click.TX_POINTER:                  # set at start-up from its literal
            lit = sg[0x20000000][stage_metro.TX_FROM - 0x20000000:][:4]
            assert b == lit == struct.pack("<I", m0_click.STOCK_TX)
        else:
            base = next(d for d in sg if d <= at < d + len(sg[d]))
            assert b == sg[base][at - base:at - base + len(b)]
    src = open(os.path.join(HERE, "stage_metro.py"), encoding="utf-8").read().lower()
    for at, b in st.items():
        words = struct.unpack(f"<{len(b) // 4}I", b)
        assert f"{at:#x}" not in src and b.hex() not in src and not any(f"{w:#x}" in src for w in words), f"{at:#x}"


def test_seg3_engine_after_look_a():
    need(OFF)
    e0, _, new, log, _ = staged()
    a, b = segs(e0)[0x20000000], segs(new)[0x20000000]
    code = m0_click.build_image()[0]
    idle = open(os.path.join(lb.M4, "m0_idle.bin"), "rb").read()
    assert a[lb.M0_AT - 0x20000000:] == idle and 0x20000000 + len(a) == m0_click.GAP[0]
    assert b == a + code and 0x20000000 + len(b) <= lb.M0_END
    assert f"m0_click {m0_click.GAP[0]:#x} ({len(code)} B" in log, log


def test_bank_part_in_look_blob():
    need(OFF)
    e0, _, new, log, bnk = staged()
    old, got = blob(segs(e0)[0x28000000]), blob(segs(new)[0x28000000])
    assert len(got) == len(old) + 1 and got[:-1] == old
    assert got[-1] == (metro_bank.BANK, bnk) and bnk == metro_bank.build()
    assert 0x28000000 + len(segs(new)[0x28000000]) < stage_metro.ZEROED_END
    for k in (0x10000000, 0x10088A30):
        assert segs(new)[k] == segs(e0)[k]


def test_small_bank(monkeypatch):
    monkeypatch.setenv("METRO_BANK", "small")
    b = stage_metro.bank()
    magic, n = struct.unpack_from("<2I", b, 0)
    names = [b[16 + 128 * i:28 + 128 * i].rstrip(b"\0") for i in range(n)]
    full = metro_bank.build()
    want = [full[16 + 128 * i:28 + 128 * i].rstrip(b"\0") for i in range(struct.unpack_from("<I", full, 4)[0])]
    assert magic == metro_bank.MAGIC and names == want and len(b) < len(full) // 10   # OFF keeps its index
    click = b[16:16 + 128]
    for i, nm in enumerate(names):                                   # every entry but OFF plays CLICK's samples
        if nm not in (b"CLICK", b"OFF"):
            assert b[16 + 128 * i + 12:16 + 128 * (i + 1)] == click[12:], nm


def test_reset_copy_places_bank():
    need(OFF)
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
    from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC
    _, _, new, _, bnk = staged()
    sg = segs(new)
    man = json.load(open(os.path.join(lb.M4, "look_a.json")))["reset"]
    reset_at = int(man["at"], 16)
    code = open(os.path.join(lb.M4, man["file"]), "rb").read()
    assert sg[0x10088A30][reset_at - 0x10088A30:][:len(code)] == code      # Look A's reset copy, as the image has it
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x28000000, 0x800000), (0x29800000, 0x800000)):
        mu.mem_map(base, size)
    for d, b in sg.items():
        if d != 0x20000000:
            mu.mem_write(d, bytes(b))
    mu.reg_write(UC_ARM_REG_SP, 0x100FF000)
    zero = lb.ZERO & ~1
    mu.emu_start(reset_at | 1, zero, count=10_000_000)
    assert mu.reg_read(UC_ARM_REG_PC) == zero
    assert bytes(mu.mem_read(metro_bank.BANK, len(bnk))) == bnk
    for a, words in blob(sg[0x28000000]):
        assert bytes(mu.mem_read(a, len(words))) == words, f"{a:#x}"


def test_entries_unchanged_but_0(tmp_path):
    need(OFF)
    e0, finfo, new, _, _ = staged()
    data, _ = pa.load_l6ia_from_any(OFF)
    src, _, _ = l6ia.rebuild_archive(data, {0: e0})
    s, d = tmp_path / "in.l6ia", tmp_path / "out.l6ia"
    s.write_bytes(src)
    stage_metro.apply_l6ia(str(s), str(d), finfo)
    out = d.read_bytes()
    assert pa.get_entry_swapped(out, 0) == new
    for i in range(1, len(l6ia.parse(src))):
        assert pa.get_entry_swapped(out, i) == pa.get_entry_swapped(src, i), i


def test_placed_module_checked():
    need(OFF)
    e0, finfo, _, _, _ = staged()
    m = finfo["metro"]
    im = stage_main.Image(e0)
    at = m["at"] + m["size"] // 2
    im.wr(at, bytes([im.rd(at, 1)[0] ^ 0xFF]))                       # one byte of the placed module changed
    with pytest.raises(AssertionError, match="placed metronome module"):
        stage_metro.apply_e0(bytes(im.b), finfo, b"\0" * 16)


def test_the_preset_hooks_are_in_the_image():
    need(OFF)
    import metronome
    e0, finfo, new, _, _ = staged()
    a, b, m = stage_main.Image(e0), stage_main.Image(new), finfo["metro"]
    for at, want, _ in metronome.PRESET_SITES:
        assert a.rd(at, 8).hex() == want and b.rd(at, 4) == bytes.fromhex("dff800f0")
        assert b.u32(at + 4) & 1 and m["at"] <= b.u32(at + 4) - 1 < m["at"] + m["size"]


@pytest.mark.parametrize("k", range(6))
def test_a_preset_place_that_is_not_stocks_is_refused(k):
    need(OFF)
    import metronome
    e0, finfo, _, _, _ = staged()
    im = stage_main.Image(e0)
    im.wr(metronome.PRESET_SITES[k][0] + 6, b"\x00\xbf")
    with pytest.raises(AssertionError, match="is not as expected"):
        stage_metro.apply_e0(bytes(im.b), finfo, b"\0" * 16)


def test_flag_off_has_none_of_the_metronome_and_on_has_all():
    need(OFF, ON, ON + ".log")
    import metronome
    line = next(x for x in open(ON + ".log", encoding="utf-8") if x.startswith("stage_metro: "))
    at = int(re.search(r"; m4 (0x[0-9a-f]+) \(", line).group(1), 16)
    e0, e1 = entry0(OFF)[1], entry0(ON)[1]
    off, on = stage_main.Image(e0), stage_main.Image(e1)
    mcode, syms = stage_metro.m4(at, stage_metro.stock(e1, at))
    engine, bnk = m0_click.build_image()[0], metro_bank.build()
    assert on.rd(at, len(mcode)) == mcode and mcode[:64] not in e0
    assert engine in segs(e1)[0x20000000] and engine not in segs(e0)[0x20000000]
    assert bnk in segs(e1)[0x28000000] and bnk[:4096] not in segs(e0)[0x28000000]
    for a, want, new in metronome.preset_hooks(syms):
        assert (off.rd(a, 8), on.rd(a, 8)) == (want, new), hex(a)


def test_fn6c_stub_calls_mc_init():
    need(ON, ON + ".log")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
    log = open(ON + ".log", encoding="utf-8").read()
    tail = next(x for x in log.splitlines() if x.startswith("FN6c ARM: tail"))
    names = re.findall(r"(\w+) 0x[0-9a-f]+ \(\d+ B\)", tail.split(": ", 2)[2])
    assert names.index("afb") < names.index("metro") < names.index("stub"), names
    assert any(x.startswith("stage_metro: ") for x in log.splitlines())
    hook = next(x for x in log.splitlines() if x.startswith("FN6c boot hook"))
    stub = int(re.search(r"\.word (0x[0-9a-f]+)", hook).group(1), 16) & ~1
    inits = dict((k, int(v, 16)) for k, v in re.findall(r"(\w+_init) (0x[0-9a-f]+)", hook))
    assert list(inits) == ["nc_init", "afb_init", "mc_init"], hook
    data, e0 = entry0(ON)
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
        mu.mem_map(b, s)
    for d, seg in segs(e0).items():
        mu.mem_write(d, bytes(seg))
    called = []

    def stubbed(name):
        def f(u, addr, size, _):
            called.append(name)
            u.reg_write(UC_ARM_REG_R0, 0)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        return f
    for name in ("nc_init", "afb_init"):
        a = inits[name] & ~1
        mu.hook_add(UC_HOOK_CODE, stubbed(name), begin=a, end=a)
    mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: called.append("mc_init"), begin=inits["mc_init"] & ~1,
                end=inits["mc_init"] & ~1)
    mu.hook_add(UC_HOOK_CODE, stubbed("ui_add"), begin=0x2808C1E4, end=0x2808C1E4)     # (a listener's registration)
    sp, ret = 0x2000F000, 0x29B00000
    mu.mem_write(sp + 0x208, struct.pack("<2I", 0x4444, ret | 1))   # the boot function's frame: r4, pc
    mu.reg_write(UC_ARM_REG_SP, sp)
    mu.reg_write(UC_ARM_REG_R4, 0)                                  # app_init2's result: success
    mu.emu_start(stub | 1, ret, count=200000)
    # the amp list's init has the last word in the stub: it registers its listener and calls the init it took over
    assert mu.reg_read(UC_ARM_REG_PC) == ret
    assert called == ["nc_init", "afb_init", "ui_add", "mc_init", "ui_add"], called
    import metronome
    if isinstance(metronome, types.ModuleType) and getattr(metronome, "__file__", None) is None:   # the stand-in
        mc_data = int(re.search(r"mc_init (0x[0-9a-f]+)", hook).group(1), 16) - 1 + 20
        assert struct.unpack("<I", mu.mem_read(mc_data, 4))[0] == MARKER
    import partition_guard
    bad, _ = partition_guard.check_data(data)
    assert not bad, bad


# ---- the shared base: a build without Look A, the DSP meter, NAM Full or the store (the flag-off `none` mix) ----
OFF_NONE = os.path.join(OUT, "Helix_Floor_v3.80.0_UNBOUND.hxf")


@functools.lru_cache(None)
def _staged_base():
    _, e0 = entry0(OFF_NONE)
    import powercab_vol
    live = json.load(open(OFF_NONE + ".live.json", encoding="utf-8"))      # the hole's first modules: settings, Powercab volume
    end = int(live["pcvol"], 16) + len(powercab_vol.build()[0])
    room = {"at": (end + 3) & ~3, "size": stage_metro.room_size()}
    new, log = stage_metro.apply_e0(e0, {"room": room})
    return e0, room, new, log


def staged_base(monkeypatch):
    """(the flag-off `none` Entry 0, the room, apply_e0's Entry 0, its log) with METRO_MIX "" (no L, M, F or C)."""
    need(OFF_NONE, OFF_NONE + ".live.json")
    monkeypatch.setenv("METRO_MIX", "")
    return _staged_base()


def test_base_keep_alive_and_engine(monkeypatch):
    import stage_look as sl
    e0, _, new, log = staged_base(monkeypatch)
    a, b = segs(e0)[0x20000000], segs(new)[0x20000000]
    _, idle, isyms = stage_metro.look_parts()
    code = m0_click.build_image()[0]
    assert 0x20000000 + len(a) == stage_metro.SEG3_END
    swapped = {s + j for s in (sl.M0_START_CALL, sl.M0_STOP_LITERAL, sl.M0_END_AT) for j in range(4)}
    assert all(a[i] == b[i] for i in range(len(a)) if 0x20000000 + i not in swapped)
    assert b[len(a):] == bytes(lb.M0_AT - stage_metro.SEG3_END) + idle + code
    im = stage_main.Image(new)
    assert im.rd(sl.M0_START_CALL, 4) == sl.bl(sl.M0_START_CALL, isyms["pre"])
    assert im.u32(sl.M0_STOP_LITERAL) == isyms["idle"] | 1
    assert im.rd(sl.M0_END_AT, 4) == sl.bl(sl.M0_END_AT, isyms["boot"])
    assert "shared base from here" in log, log


def test_base_module_boot_and_post(monkeypatch):
    import dsp_meter
    import nam_afb
    e0, room, new, log = staged_base(monkeypatch)
    im = stage_main.Image(new)
    st = stage_metro.stock(e0, room["at"])
    mcode, syms = stage_metro.m4(room["at"], st)
    stub = room["at"] + len(mcode)
    whole = mcode + stage_metro.boot_stub(stub, [("mc_init", syms["mc_init"] | 1)])
    assert im.rd(room["at"], len(whole)) == whole and len(whole) <= room["size"]
    assert im.rd(nam_afb.BOOT_SITE, 8) == nam_afb.boot_tramp(stub)
    assert im.rd(stage_metro.POST, 8) == dsp_meter.tramp(syms["thunk"])
    assert st[stage_metro.POST_LIT] == struct.pack("<I", syms["thunk"] | 1) == im.rd(stage_metro.POST_LIT, 4)
    assert f"boot stub {stub:#x} (mc_init {syms['mc_init'] | 1:#x}" in log, log


def test_base_reset_copy_places_bank(monkeypatch):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
    from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC
    import stage_look as sl
    e0, room, new, _ = staged_base(monkeypatch)
    sg = segs(new)
    bnk = metro_bank.build()
    assert sg[0x28000000][stage_metro.SEG2_END - 0x28000000:] == \
        struct.pack("<4I", lb.MAGIC, 1, metro_bank.BANK, len(bnk) // 4) + bnk
    reset = stage_metro.m4(room["at"], stage_metro.stock(e0, room["at"]))[1]["reset"]
    assert stage_main.Image(new).rd(sl.RESET_CALL[0], 4) == sl.bl(sl.RESET_CALL[0], reset)
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x28000000, 0x800000), (0x29800000, 0x800000)):
        mu.mem_map(base, size)
    for d, b in sg.items():
        if d != 0x20000000:
            mu.mem_write(d, bytes(b))
    mu.reg_write(UC_ARM_REG_SP, 0x100FF000)
    zero = lb.ZERO & ~1
    mu.emu_start(sl.RESET_CALL[0] | 1, zero, count=10_000_000)        # the reset code's call, by the reset copy
    assert mu.reg_read(UC_ARM_REG_PC) == zero
    assert bytes(mu.mem_read(metro_bank.BANK, len(bnk))) == bnk
