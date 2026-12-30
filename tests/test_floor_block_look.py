"""Per-block looks (helix-floor/floor/block_look.py, m4/block_look.s) in a whole built main program.

Builds stage_main from the stock Floor 3.80.0 file (HX_FLOOR_HXF, not in the repo) with SPMNLV's settings
(build_floor2.mix_env: the module goes in the seg0 cave, as in both of the page's images) with NAM_BLOCK_LOOK=0 and with it
on, and:
  - on: only segment 1's length, the module's bytes, the Focus module's two sites and the identify reply's "blk" in "feat"
    differ; where the settings module comes right after the info module, it and the pointers into it also move by the 4
    bytes "blk" adds
  - Focus View run from the built image's own bytes (helix-floor/floor/test_block_look.py's harness): with no block
    table on the card it draws, reads and asks exactly what the NAM_BLOCK_LOOK=0 image does; with one it follows it
"""
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
sys.path.insert(0, str(FLOOR))
import block_look  # noqa: E402
import focus_emmc  # noqa: E402
import stage_main as sm  # noqa: E402
import unbound_info  # noqa: E402

pytestmark = pytest.mark.firmware                           # every test here builds from the stock file
SETTINGS_AT = re.compile(r"^settings module (?:appended after segment 1|in the tables' hole) at (0x[0-9a-f]+) \((\d+) B", re.M)

TOOLS = ROOT / "tools"
MODEL_KEYS = ("NAM_KERNEL", "NAM_MAX_BLOCKS", "NAM_DIAG", "NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_PEDAL", "NAM_LAYERS", "NAM_DSP_COST")


def page_env():
    """SPMNLV's stage_main settings, without the tuner trails wrapper (it stands behind the module and would move with it)."""
    import build_floor2 as b
    return {k: v for k, v in b.mix_env("SPMNLV").items()
            if k != "NAM_TUNER_TRAILS" and (k.startswith("NAM_") or k in ("METRONOME", "BROWSE", "METRO_MIX"))}


def run(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "METRO", "BROWSE"))}
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT,
                       env={**clean, "PYTHONUTF8": "1", **(env or {})})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    """(Entry 0 with NAM_BLOCK_LOOK=0, Entry 0 with it on, the on build's log, the off build's log, the stock Entry 0)."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    import patch_amp as pa
    d = tmp_path_factory.mktemp("block_look")
    run(TOOLS / "hxf.py", "unpack", stock, d / "s0.l6ia")
    run(FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
    stock0 = pa.get_entry_swapped(pa.load_l6ia_from_any(str(d / "s0.l6ia"))[0], sm.E_MAIN)
    env = page_env()
    s2 = d / "s2.l6ia"
    run(FLOOR / "stage_model.py", d / "s1.l6ia", s2, env={k: v for k, v in env.items() if k in MODEL_KEYS})
    e0, logs = [], []
    for flag in ("0", "1"):
        dst = d / f"look_{flag}.l6ia"
        logs.append(run(FLOOR / "stage_main.py", s2, dst, env={**env, "NAM_BLOCK_LOOK": flag}))
        e0.append(pa.get_entry_swapped(pa.load_l6ia_from_any(str(dst))[0], sm.E_MAIN))
    return e0[0], e0[1], logs[1], logs[0], stock0


def block_at(log):
    line = next(x for x in log.splitlines() if x.startswith("block looks: "))
    return int(line.split(" at ")[1].split(" ")[0], 16)


def segs(e0):
    return [(d, e0[p:p + n]) for _, p, n, d, _ in sm.segments(e0)]


def without_blk(va, y, at):
    """A segment of the image with block looks, with the identify reply's "blk" taken out of its "feat" array (one
    fixstr of 4 bytes, the array's count one less, the info module's ui_len 4 less) and 4 zero bytes put back at the
    table's end, so what follows keeps its offset -> (bytes, the block-look module's address in them)."""
    i = y.find(b"\xa3blk")
    if i < 0:
        return y, at
    f = y.rfind(b"\xa4feat", 0, i)
    assert f >= 0 and 0x91 <= y[f + 5] <= 0x9f and i - (f + 6) < 64, "blk is not in the identify reply's feat"
    _, syms = unbound_info.load()
    head = y.rfind(b"\xa3fmt", 0, f) - 1                       # the table's map head: the module starts ui_table before it
    ln = head - syms["ui_table"] + syms["ui_len"]
    assert head >= 0 and 0 < struct.unpack_from("<I", y, ln)[0] <= unbound_info.MAX_TABLE, "ui_len is not where it should be"
    y = bytearray(y)
    end = head + struct.unpack_from("<I", y, ln)[0]           # the table's end: the info module's end
    assert not va + i < at < va + end, "the block-look module is inside the identify table"
    struct.pack_into("<I", y, ln, struct.unpack_from("<I", y, ln)[0] - 4)
    y = bytes(y[:f + 5]) + bytes([y[f + 5] - 1]) + bytes(y[f + 6:i]) + bytes(y[i + 4:end]) + bytes(4) + bytes(y[end:])
    return y, at


def settings_at(log):
    """The settings module's (address, length) by a build's log, None where the log gives no place (in the cave)."""
    m = SETTINGS_AT.search(log)
    return (int(m[1], 16), int(m[2])) if m else None


def without_move(va, x, y, stock, s0, s1, n):
    """A segment of the image with block looks (y, against x without them), with the settings module's move from s0 to
    s1 (n bytes long, right after the info module) taken out: the zeros in front of it removed, and every word of x
    that points into the module put back in y, where it must point the same distance further. One that did not move
    fails, unless the stock segment holds that word there (data that only looks like such a pointer). Any other
    difference stays."""
    by = s1 - s0
    if va <= s0 < va + len(x):
        i = s0 - va
        assert y[i:i + by] == bytes(by), "something other than zeros in front of the settings module"
        y = y[:i] + y[i + by:]
    y = bytearray(y)
    for o in range(0, min(len(x), len(y)) - 3, 4):
        p = struct.unpack_from("<I", x, o)[0]
        if not s0 <= p < s0 + n:
            continue
        q = struct.unpack_from("<I", y, o)[0]
        if q == p + by:
            struct.pack_into("<I", y, o, p)
        else:
            assert q == p and stock[o:o + 4] == x[o:o + 4], f"{va + o:#x} holds {p:#x}, {q:#x} with block looks"
    return bytes(y)


def test_on_differs_only_where_it_should(builds):
    off, on, log, off_log, stock = builds
    old, new = settings_at(off_log), settings_at(log)
    moved = old != new
    if moved:                                                 # by the 4 bytes of "blk", nothing else about it
        assert old and new == (old[0] + 4, old[1]), (old, new)
    at = block_at(log)
    assert "seg0 cave" in log and at < focus_emmc.VA
    a, b, stock = segs(off), segs(on), dict(segs(stock))
    assert [x[0] for x in a] == [x[0] for x in b]
    module = block_look.build(at)
    sites = {focus_emmc.VA + o: v for o, v in block_look.patches(at).items()}
    assert sum(y.count(b"\xa3blk") for _, y in b) == 1 and not any(b"\xa3blk" in x for _, x in a)
    for (va, x), (_, y) in zip(a, b):
        y, mod_at = without_blk(va, y, at)                    # the identify reply's "feat" gains "blk": taken out again
        if moved:
            y = without_move(va, x, y, stock.get(va, b""), old[0], new[0], old[1])
        n = min(len(x), len(y))
        for i in (i for i in range(n) if x[i] != y[i]):
            v = va + i
            assert mod_at <= v < mod_at + len(module) or any(s <= v < s + 4 for s in sites), hex(v)
        more = y[len(x):]                                     # grown: segment 0 by the module at its end, segment 1 by the
        if va <= at < va + len(y):                            # "blk" of the info module there
            assert mod_at >= va + len(x) and y[mod_at - va:] == module and not any(y[len(x):mod_at - va])
        else:
            assert more in (b"", bytes(4)), hex(va)
    im = sm.Image(on)
    assert im.rd(at, len(module)) == module
    for s, v in sites.items():
        assert im.rd(s, 4) == v


def test_focus_view_from_the_built_image(builds):
    pytest.importorskip("unicorn")
    import test_block_look as tb
    off, on, *_ = builds
    key, value = block_look.key, block_look.value
    stored = tb.stored_table({4: 2})
    for blocks in (None, bytes(3072), b"\xff" * 3072):        # no table on the card: as the image before
        old, sto = tb.machine(image=segs(off), stored=stored)
        new, stn = tb.machine(image=segs(on), blocks=blocks, stored=stored)
        for pid, slot, preset in ((5, 0, 0), (tb.NAM_PID, 3, 0), (7, 0, 4), (tb.NAM_PID, 3, 4), (5, 0, 1)):
            assert old(pid, slot, preset) == new(pid, slot, preset), (pid, slot, preset)
            assert sto["reads"] == stn["reads"] and sto["asked"] == stn["asked"]
        assert len(stn["blreads"]) == 1
    t = block_look.table({key(4, 5): value(3), key(4, 0x8000 | 3): value(0xFE, 2), key(0, 7): value(0xFF, 3)})
    run_, st = tb.machine(image=segs(on), blocks=t, stored=stored)
    assert tb.bg_of(run_(5, 0, 4)) == 3                       # the block's scene over the preset's (2)
    for pid in tb.NAM_IDS:
        fb = run_(pid, 3, 4)
        assert tb.bg_of(fb) == 0 and tb.pic_of(fb) == 2, pid  # each NAM block, Model 3: the model's own scene, picture 2
    fb = run_(7, 0, 0)
    assert tb.pic_of(fb) == 3                                 # picture only
    assert struct.unpack_from("<4s", bytes(st["mu"].mem_read(block_look.BLT, 4)))[0] == b"HXBL"
