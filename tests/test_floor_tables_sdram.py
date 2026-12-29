"""NAM_TABLES_SDRAM=1 (helix-floor/floor/stage_main.py, sdram_tables): the NAM model tables (Table 1, Table 2 and the
browser lists that hold the new items) go into seg2's unused copy of stock Entry 2 in SDRAM instead of the seg0 cave,
and the cave keeps their bytes as zeros.

The first test needs no firmware. The rest build stage_main from the stock Floor 3.80.0 file (not in the repo: point
HX_FLOOR_HXF at Helix_Floor_v3.80.0_0x7d01f5efb.hxf), with the flag off and on, and check:
  - flag off: Entry 0 is the one main built before the flag existed (pinned MD5s)
  - flag on: same length; only the image CRC, the cave hole, the tables' new home and the 10 pointer words differ;
    the pointers, the moved bytes and the zeros are where they should be
  - the firmware's own table code (run in unicorn from the built image) answers the same on both images: the boot-time
    reverse map and sort of Table 1, the DSP cost getter and the Table 2 reader for every model, every browser list
  - Look A applies to the flag-on image, and its reset copy leaves the tables alone
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
sys.path.insert(0, str(FLOOR))
import stage_main as sm  # noqa: E402

TOOLS = ROOT / "tools"
NAMES = ROOT / "helix-floor" / "names" / "real_names.csv"
HOME = sm.TABLES_HOME
# the builds: stage_main's environment (beside build_floor2's NAM_MAX_BLOCKS=16) and Entry 0's MD5 with the flag
# off, as main builds it. Pinned when NAM_TABLES_SDRAM came (#46, before it the same image); re-pinned after #47, whose
# identify query with the manifest key (m4/unbound_info.bin, 276 -> 308 bytes, in every build by default) changed
# Entry 0. With NAM_UNBOUND_INFO=0 the flag-off image is byte for byte the one of #46. "web_MN" names the builder's
# kernel settings (NAM_PAIR=1, NAM_NOSENT=1, NAM_LB_B0=2, as floor-worker.js sets them): the cost guard refuses 3250
# without NAM_PAIR=1. The two meter mixes were re-pinned for the settings framework (settings.py): the DSP meter's
# settings now live on Global Settings > Unbound, so every build with the meter has the framework's module and patches.
# The filter mix was re-pinned for #39's switch and NAM Full's knob branch; both meter mixes for the settings packs (their
# builds have the settings module and the info module's _set variant; m4/ir_filter.bin is 892 B).
# the stock Entry 2 copy's MD5 without the title row's 4 KB at 0x28030000 (title_row.HOME..HOME_END)
E2_COPY_BUT_TITLE_ROW_MD5 = "d692e31e4cc99623199deabf1e23a50a"
MIXES = {
    "plain": ({}, "c48b39951eabe6567c8b4102a5aa252c"),
    "mirror_meter_filter_names": ({"NAM_SCREEN_MIRROR": "1", "NAM_DSP_METER": "1", "NAM_IR_FILTER": "1",
                                   "NAM_NAMES": str(NAMES)}, "4c99d73ceeb12e58fc4ef15a3a0831c5"),
    "web_MN": ({"NAM_PAIR": "1", "NAM_NOSENT": "1", "NAM_LB_B0": "2", "NAM_SCREEN_MIRROR": "1", "NAM_CLK_STOP": "1",
                "NAM_DSP_COST": "3250", "NAM_DSP_METER": "1",
                "NAM_FOCUS_VIEW": "1", "NAM_EMMC_ART": "1", "NAM_NAMES": str(NAMES)}, "a6e8f6fe3111602c9efafa7f82d699e6"),
}
# the default mixes' table addresses with the flag on: Table 1 (824 rows of 12 B), Table 2 (824 rows of 44 B), the
# browser lists (11,0) and (11,2) (95 items of 48 B) and the new folder (12,2) (1 item)
POINTERS = {**{p: HOME for p in sm.TAB1_BASE_PTRS}, sm.TAB1_END_PTR: HOME + 12 * 824, sm.TAB2_BASE_PTR: 0x280036A0,
            sm.BLIST_PTR_TAB + 4 * 44: 0x2800C440, sm.BLIST_PTR_TAB + 4 * 46: 0x2800D610,
            sm.BLIST_PTR_TAB + 4 * 50: 0x2800E7E0}


def fake_e0(copy):
    """A minimal Entry 0: seg0 at its stock place and size, seg2 at 0x28000000 holding `copy`."""
    segs = [(sm.SEG0[0], bytes(sm.SEG0[1])), (sm.E2_COPY[0], copy)]
    body, off = b"", 0x34
    for dst, data in segs:
        off += 12 + len(data)
        body += struct.pack("<3I", len(data), dst, off) + data
    head = struct.pack("<5I", 0x230B0C5E, 0x34 + len(body), 0, 2, len(segs))
    return head + bytes(0x34 - len(head)) + body


def test_sdram_tables_layout(monkeypatch):
    """The move keeps the cave's layout (4-byte steps), leaves zeros, and refuses a seg2 head that is not the copy."""
    copy = bytes((i * 7 + (i >> 9)) & 0xFF for i in range(sm.E2_COPY[1] - sm.E2_COPY[0]))
    monkeypatch.setattr(sm, "E2_COPY_MD5", hashlib.md5(copy).hexdigest())
    im = sm.Image(fake_e0(copy))
    hook, t1, t2, lst = b"H" * 12, b"\x01" * 24, b"\x02" * 88, b"\x03" * 48
    cave = bytearray(hook + t1 + t2 + lst)
    a1, a2, la = sm.CAVE + 12, sm.CAVE + 36, [(44, 1, sm.CAVE + 124)]
    n1, n2, nl, hole = sm.sdram_tables(im, cave, a1, a2, la)
    assert (n1, n2, nl) == (HOME, HOME + 24, [(44, 1, HOME + 112)])
    assert hole[:2] == (sm.CAVE + 12, sm.CAVE + 172)
    assert cave == bytearray(hook + bytes(160))
    assert im.rd(HOME, 160) == t1 + t2 + lst
    built = im.rd(sm.E2_COPY[0], len(copy))
    assert hashlib.md5(built).hexdigest() == hole[2]
    assert built[:HOME - sm.E2_COPY[0]] == copy[:HOME - sm.E2_COPY[0]]
    assert built[HOME - sm.E2_COPY[0] + 160:] == copy[HOME - sm.E2_COPY[0] + 160:]
    bad = bytearray(copy)
    bad[0x7B000] ^= 1
    with pytest.raises(AssertionError, match="unused copy of Entry 2"):
        sm.sdram_tables(sm.Image(fake_e0(bytes(bad))), bytearray(hook + t1), sm.CAVE + 12, sm.CAVE + 12, [])


# ---- with the stock Floor file ----

def run(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT,
                       env={**clean, "PYTHONUTF8": "1", **(env or {})})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


@pytest.fixture(scope="module")
def staged(tmp_path_factory):
    """The stock file through stage_slots2 and stage_model: stage_main's input."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    d = tmp_path_factory.mktemp("tables_sdram")
    run(TOOLS / "hxf.py", "unpack", stock, d / "s0.l6ia")
    run(FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
    run(FLOOR / "stage_model.py", d / "s1.l6ia", d / "s2.l6ia", env={"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16"})
    return d


@pytest.fixture(scope="module")
def builds(staged):
    """mix -> (Entry 0 with the flag off, with it on, the flag-on build's log and live.json)."""
    import patch_amp as pa
    out = {}

    def build(mix):
        if mix not in out:
            env = MIXES[mix][0]
            e0 = []
            for flag in ("0", "1"):
                dst = staged / f"{mix}_{flag}.l6ia"
                log = run(FLOOR / "stage_main.py", staged / "s2.l6ia", dst,
                          env={"NAM_MAX_BLOCKS": "16", **env, "NAM_TABLES_SDRAM": flag})
                e0.append(pa.get_entry_swapped(pa.load_l6ia_from_any(str(dst))[0], sm.E_MAIN))
            live = dst.with_name(dst.name + ".live.json")
            out[mix] = (e0[0], e0[1], log, json.loads(live.read_text()) if live.exists() else {})
        return out[mix]
    return build


def va_of(e0, off):
    for _, p, n, d, _ in sm.segments(e0):
        if p <= off < p + n:
            return d + off - p
    return None


def hole_of(log):
    line = next(x for x in log.splitlines() if x.startswith("tables at "))
    lo, hi = line.split("cave hole ")[1].split(" ")[0].split("..")
    return int(lo, 16), int(hi, 16)



@pytest.mark.firmware
@pytest.mark.parametrize("mix", MIXES)
def test_flag_off_is_main(builds, mix):
    off, _, _, _ = builds(mix)
    assert hashlib.md5(off).hexdigest() == MIXES[mix][1]


@pytest.mark.firmware
@pytest.mark.parametrize("mix", MIXES)
def test_flag_on_differs_only_where_it_should(builds, mix):
    off, on, log, _ = builds(mix)
    assert len(on) == len(off) and [s[2:4] for s in sm.segments(on)] == [s[2:4] for s in sm.segments(off)]
    lo, hi = hole_of(log)
    n = hi - lo
    words = set(POINTERS)
    places = set()
    for i in range(len(off)):
        if off[i] != on[i]:
            va = va_of(off, i)
            places.add("crc" if 8 <= i < 12 else "hole" if va is not None and lo <= va < hi else
                       "home" if va is not None and HOME <= va < HOME + n else
                       "pointer" if va is not None and (va & ~3) in words else f"{i:#x}")
    assert places <= {"crc", "hole", "home", "pointer"}, places
    im_off, im_on = sm.Image(off), sm.Image(on)
    for p, want in POINTERS.items():
        assert im_on.u32(p) == want, hex(p)
        assert im_off.u32(p) - lo == want - HOME, hex(p)            # the same layout, moved
    assert im_on.rd(HOME, n) == im_off.rd(lo, n)                      # the tables' bytes, as the cave held them
    assert not any(im_on.rd(lo, n))                                   # the hole: zeros
    import title_row                                                  # flag off: the copy untouched but for the
    off_copy = im_off.rd(sm.E2_COPY[0], sm.E2_COPY[1] - sm.E2_COPY[0])   # title row (every build, title_row.py)
    tr = title_row.HOME - sm.E2_COPY[0]
    n_tr = title_row.HOME_END - title_row.HOME
    assert off_copy[tr:tr + n_tr] == title_row.blob(store=False)
    if "NAM_NAMES" in MIXES[mix][0]:                                  # and both sets of model names (model_names.py)
        import model_names
        mn, n_mn = model_names.HOME - sm.E2_COPY[0], model_names.HOME_END - model_names.HOME
        assert off_copy[mn:mn + 4] == struct.pack("<I", model_names.MAGIC)
        stock = sm.Image(builds("plain")[0]).rd(model_names.HOME, n_mn)
        assert hashlib.md5(stock).hexdigest() == model_names.HOME_MD5
        off_copy = off_copy[:mn] + stock + off_copy[mn + n_mn:]
    import io_art
    io, n_io = io_art.HOME - sm.E2_COPY[0], io_art.END - io_art.HOME
    if "NAM_EMMC_ART" in MIXES[mix][0]:                               # and Focus View's input and output pictures
        assert off_copy[io:io + n_io] == io_art.blob()
        stock = sm.Image(builds("plain")[0]).rd(io_art.HOME, n_io)
        off_copy = off_copy[:io] + stock + off_copy[io + n_io:]
    assert hashlib.md5(off_copy[io:io + n_io]).hexdigest() == io_art.HOME_MD5
    assert hashlib.md5(off_copy[:tr] + off_copy[tr + n_tr:]).hexdigest() == E2_COPY_BUT_TITLE_ROW_MD5
    copy = im_on.rd(sm.E2_COPY[0], sm.E2_COPY[1] - sm.E2_COPY[0])
    at = HOME - sm.E2_COPY[0]
    assert copy[:at] + im_off.rd(HOME, n) + copy[at + n:] == im_off.rd(sm.E2_COPY[0], len(copy))
    assert "(SDRAM, the Entry 2 copy)" in log and "read back:" in log


def emulate(e0):
    """The firmware's table code on this image -> (Table 1 after the boot sort, reverse map, cost getter, Table 2 reader,
    browser lists). The readers' addresses: helix-floor/docs/FINDINGS.md, "Where the relocated tables go"."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR
    import patch_amp as pa
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x2000000)):
        mu.mem_map(base, size)
    for _, p, n, d, _ in sm.segments(e0):
        mu.mem_write(d, e0[p:p + n])
    ret, out = 0x20008000, 0x20009000
    mu.mem_write(ret, b"\x00\xbf\x00\xbf")
    u32 = lambda va: struct.unpack("<I", bytes(mu.mem_read(va, 4)))[0]  # noqa: E731

    def call(fn, *args):
        for reg, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1), args):
            mu.reg_write(reg, v)
        mu.reg_write(UC_ARM_REG_SP, 0x2000F000)
        mu.reg_write(UC_ARM_REG_LR, ret | 1)
        mu.emu_start(fn | 1, ret, count=50_000_000)
        return mu.reg_read(UC_ARM_REG_R0)
    call(0x28134D84)                                  # main's init: the reverse map (preset id -> row) and Table 1's sort
    n1 = pa._decode_thumb_movw(bytes(mu.mem_read(sm.TAB1_CNT_INSN, 4)))[1]
    rows = [struct.unpack("<IHHI", bytes(mu.mem_read(u32(sm.TAB1_BASE_PTRS[0]) + 12 * i, 12))) for i in range(n1)]
    rev = bytes(mu.mem_read(0x284C8758, 833 * 4))
    cost, t2 = {}, {}
    for ni in (r[0] for r in rows):
        mu.mem_write(out, bytes(64))
        rc = call(0x28134E30, ni, out)                # the DSP cost getter (binary search on Table 1)
        cost[ni] = (rc, u32(out))
        mu.mem_write(out, bytes(64))
        call(0x280E01D4, ni, out)                     # Table 2's row reader
        t2[ni] = bytes(mu.mem_read(out, 64))
    lists = [bytes(mu.mem_read(u32(sm.BLIST_PTR_TAB + 4 * i), 48 * u32(sm.BLIST_CNT_TAB + 4 * i)))
             if u32(sm.BLIST_PTR_TAB + 4 * i) and u32(sm.BLIST_CNT_TAB + 4 * i) else b"" for i in range(76)]
    return rows, rev, cost, t2, lists


@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["plain", "mirror_meter_filter_names"])
def test_firmware_reads_the_same_tables(builds, mix):
    pytest.importorskip("unicorn")
    off, on, _, _ = builds(mix)
    a, b = emulate(off), emulate(on)
    for name, x, y in zip(("Table 1 after the boot sort", "reverse map", "cost getter", "Table 2 reader",
                           "browser lists"), a, b):
        assert x == y, name
    rows, _, cost, t2, lists = b
    assert len(rows) == 824 and all(cost[r[0]] == (0, r[3]) for r in rows)    # found, with its row's DSP cost
    assert sum(1 for x in lists if x) >= 40


@pytest.mark.firmware
def test_look_a_on_the_flag_on_image(builds):
    """Look A (stage_look.add) recognises the flag-on build's layout, and its reset (which copies its parts to high
    SDRAM, then zeroes .bss) leaves the tables' home as built."""
    unicorn = pytest.importorskip("unicorn")
    import stage_look
    _, on, log, live = builds("web_MN")
    lo, hi = hole_of(log)
    new, _ = stage_look.add(on, live)
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x2000000), (0xE000E000, 0x1000)):
        mu.mem_map(base, size)
    for _, p, n, d, _ in sm.segments(new):
        mu.mem_write(d, new[p:p + n])
    tables = sm.Image(on).rd(HOME, hi - lo)
    mu.emu_start(0x100000E5, 0x10088A30, count=50_000_000)           # reset, up to its jump into segment 1
    assert bytes(mu.mem_read(HOME, hi - lo)) == tables
    assert not any(mu.mem_read(0x28156D20, 0x1000))                  # (the reset ran: .bss zeroed)
