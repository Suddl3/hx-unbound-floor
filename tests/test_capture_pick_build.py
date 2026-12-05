"""NAM_CAPTURE_PICK=1 (helix-floor/floor/stage_main.py, capture_pick.py; docs/CAPTURE_PICK.md): the capture picker at the
top of local SRAM (0x10091000), the Focus View module's two lookups turned into calls to it, and Look A on top.

Builds stage_main from the stock Floor 3.80.0 file (not in the repo: point HX_FLOOR_HXF at Helix_Floor_v3.80.0_0x7d01f5efb.hxf),
the builder's MN mix with the flag off and on, and checks:
  - flag off: Entry 0 is main's (main's MD5): nothing changes for anyone who does not ask
  - flag on: only segment 1 differs; its old bytes only at the two call sites; then zeros, then the picker
  - Look A (stage_look.add) still fits: it takes the picker off, puts its parts in the gap, and the picker back on top
The picker's bytes and the two calls are byte for byte what helix-floor/floor/test_capture_pick.py runs in unicorn.
"""
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_tables_sdram import FLOOR, MIXES, NAMES, ROOT, run, staged  # noqa: E402,F401  (staged: the fixture)

sys.path.insert(0, str(FLOOR))
import capture_pick  # noqa: E402
import focus_emmc  # noqa: E402
import stage_main as sm  # noqa: E402

MN = MIXES["web_MN"][0]
# Entry 0 of the MN mix as origin/main c58291a builds it (2026-12-04). test_floor_tables_sdram.py's pinned MD5s predate
# later main changes; this one was taken from a build of main itself.
MAIN_MN = "9463de0d744c2a7c05765baa248eba4e"


@pytest.fixture(scope="module")
def mn(staged):
    """(Entry 0 flag off, flag on, the flag-on log, its live.json)."""
    import json
    import patch_amp as pa
    out = []
    for flag in ("0", "1"):
        dst = staged / f"cp_{flag}.l6ia"
        log = run(FLOOR / "stage_main.py", staged / "s2.l6ia", dst, env={"NAM_MAX_BLOCKS": "16", **MN, "NAM_CAPTURE_PICK": flag})
        live = json.loads(Path(str(dst) + ".live.json").read_text())
        out.append((pa.get_entry_swapped(pa.load_l6ia_from_any(str(dst))[0], sm.E_MAIN), log, live))
    return out[0][0], out[1][0], out[1][1], out[1][2], out[0][2]


@pytest.mark.firmware
def test_flag_off_is_main(mn):
    off, _, _, _, live_off = mn
    assert hashlib.md5(off).hexdigest() == MAIN_MN and "capture_pick" not in live_off


@pytest.mark.firmware
def test_flag_on_adds_the_picker_only(mn):
    off, on, log, live, _ = mn
    s_off, s_on = sm.segments(off), sm.segments(on)
    for k in (0, 2, 3):
        assert off[s_off[k][1]:s_off[k][1] + s_off[k][2]] == on[s_on[k][1]:s_on[k][1] + s_on[k][2]], f"segment {k}"
    base, n_off, n_on = s_off[1][3], s_off[1][2], s_on[1][2]
    a, b = off[s_off[1][1]:s_off[1][1] + n_off], on[s_on[1][1]:s_on[1][1] + n_on]
    code = capture_pick.load()
    assert base + n_on == capture_pick.VA + len(code) and b[capture_pick.VA - base:] == code
    gap = int(live["capture_pick"]["gap"], 16)
    assert gap == base + n_off and not any(b[n_off:capture_pick.VA - base]), "zeros from the old end to the picker"
    diffs = [i for i in range(n_off) if a[i] != b[i]]
    fe_off = focus_emmc.VA - base
    want = capture_pick.patches(a[fe_off:fe_off + len(focus_emmc.load())], focus_emmc.VA)
    sites = {fe_off + o + j for o, p in want.items() for j in range(len(p))}
    assert diffs and set(diffs) <= sites, [hex(base + i) for i in diffs if i not in sites]
    for o, p in want.items():
        assert b[fe_off + o:fe_off + o + len(p)] == p
    assert f"capture picker at {capture_pick.VA:#x}" in log and "read back:" in log


@pytest.mark.firmware
def test_look_a_keeps_the_picker(mn):
    import stage_look
    off, on, _, live, live_off = mn
    a, _ = stage_look.add(off, live_off)
    b, info = stage_look.add(on, live)
    s_a, s_b = sm.segments(a), sm.segments(b)
    base = s_a[1][3]
    seg_a, seg_b = a[s_a[1][1]:s_a[1][1] + s_a[1][2]], b[s_b[1][1]:s_b[1][1] + s_b[1][2]]
    code = capture_pick.load()
    assert base + len(seg_b) == capture_pick.VA + len(code) and seg_b[capture_pick.VA - base:] == code
    assert base + len(seg_a) <= capture_pick.VA and not any(seg_b[len(seg_a):capture_pick.VA - base])
    fe_off = focus_emmc.VA - base
    sites = {fe_off + o + j for o, p in capture_pick.patches(focus_emmc.load(), focus_emmc.VA).items() for j in range(len(p))}
    assert {i for i in range(len(seg_a)) if seg_a[i] != seg_b[i]} <= sites, "Look A's parts as without the picker"
    for k in (0, 2, 3):
        assert a[s_a[k][1]:s_a[k][1] + s_a[k][2]] == b[s_b[k][1]:s_b[k][1] + s_b[k][2]], f"segment {k}"



@pytest.mark.firmware
def test_look_a_reset_leaves_the_picker(mn):
    """Look A's reset (it copies its parts to high SDRAM, then zeroes .bss) runs up to its jump into segment 1; the picker
    and the Focus View module's calls to it are still there."""
    unicorn = pytest.importorskip("unicorn")
    import stage_look
    _, on, _, live, _ = mn
    new, _ = stage_look.add(on, live)
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB | unicorn.UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x2000000), (0xE000E000, 0x1000)):
        mu.mem_map(base, size)
    for _, p, n, d, _ in sm.segments(new):
        mu.mem_write(d, new[p:p + n])
    mu.emu_start(0x100000E5, 0x10088A30, count=50_000_000)
    code = capture_pick.load()
    assert bytes(mu.mem_read(capture_pick.VA, len(code))) == code
    for o, p in capture_pick.patches(focus_emmc.load(), focus_emmc.VA).items():
        assert bytes(mu.mem_read(focus_emmc.VA + o, len(p))) == p
    assert not any(mu.mem_read(0x28156D20, 0x1000))                  # (the reset ran: .bss zeroed)
