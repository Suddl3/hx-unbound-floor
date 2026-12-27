"""Browsing settings at boot, on a page build itself: its own bytes, with nothing put in by the test.

- The image holds browse.py's module at browse.BASE and every hook's new bytes at its site, and the settings module
  has the "Unbound: Browsing" page (without it every setting would read as Default).
- The image's reset code leaves the module's place and the sites as they are.
- In an image with the metronome the boot stub (test_metro_boot.py's way) runs without one instruction of the module: nothing
  of the feature runs at start-up.

The image is built beforehand (heavy: take a build slot), with its build log beside it (<image>.log, or <image>.build.log):
  build_floor2.py HX_FLOOR_HXF --mix MNLFI -o <it>
BROWSE_BOOT_HXF names it (any mix; default: the name above in METRO_STAGE_OUT). The module it is compared with is
browse.build's, with the log's parts. A test whose image is missing is skipped, naming it."""
import functools
import os
import re
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402

sys.path.insert(0, TOOLS)
import patch_amp as pa  # noqa: E402
import browse  # noqa: E402
import settings as S  # noqa: E402
import stage_main  # noqa: E402

OUT = os.environ.get("METRO_STAGE_OUT") or os.path.join(tempfile.gettempdir(), "metro_stage_builds")
IMAGE = os.environ.get("BROWSE_BOOT_HXF") or os.path.join(OUT, "Helix_Floor_v3.80.0_UNBOUND_MNLFI_METRO_BROWSE.hxf")
PAGE = ("Unbound: Browsing", [S.vid("browse." + k) for k in ("presets", "blocks", "chain", "back")])


def log_path():
    return next((p for p in (IMAGE + ".log", IMAGE + ".build.log") if os.path.exists(p)), IMAGE + ".log")


def need():
    if not os.environ.get("HX_FLOOR_HXF"):
        pytest.skip("needs HX_FLOOR_HXF")
    for p in (IMAGE, log_path()):
        if not os.path.exists(p):
            pytest.skip(f"build it first: {p} (the docstring)")


@functools.lru_cache(None)
def built():
    """(the build's parts, its log, browse.patches() of those)."""
    log = open(log_path(), encoding="utf-8").read()
    parts = re.search(r"^stage_browse: parts ([a-z,]+);", log, re.M).group(1)
    return parts, log, browse.patches(parts)


@functools.lru_cache(None)
def image():
    data, _ = pa.load_l6ia_from_any(IMAGE)
    return stage_main.Image(pa.get_entry_swapped(data, 0))


def test_the_image_holds_the_module_and_its_hooks():
    need()
    parts, _, patches = built()
    im = image()
    assert len(patches) == len(browse.hooks(parts)) + 1
    for at, _, new in patches:
        assert im.rd(at, len(new)) == new, hex(at)


def test_the_browsing_page_is_in():
    need()
    im = image()
    assert S.image_has_module(im)
    t = S.read_blob(im.rd)
    assert t["pages"].count(PAGE) == 1 and [p[0] for p in t["pages"]].count(PAGE[0]) == 1
    group = {e["vid"]: e["group"] for e in t["entries"]}
    pages = list(dict.fromkeys(group[vids[0]] for _, vids in t["pages"]))
    assert pages == [g for g in S.page_order() if g in pages], "the pages in their groups' order"
    assert "browse" in t["groups"] and "browse" in pages


def test_the_reset_code_leaves_it():
    need()
    import metro_emu as E
    mem = E.base(IMAGE)
    for at, _, new in built()[2]:
        base = next(b for b, n in E.REGIONS if b <= at < b + n)
        assert mem[base][at - base:at - base + len(new)] == new, hex(at)


def test_boot_runs_none_of_it(monkeypatch):
    need()
    log = built()[1]
    if not re.search(r"^stage_metro: ", log, re.M):
        pytest.skip("no metronome in this image, so no boot stub of ours to run")
    import metro_emu as E
    import test_metro_boot as mb
    monkeypatch.setattr(mb, "ON", IMAGE)
    mb.boot_info.cache_clear()
    ran, real = [], mb.floor

    def floor():
        e, f = real()
        f.mu.hook_add(E.UC_HOOK_CODE, lambda u, a, s, _: ran.append(a), begin=browse.BASE, end=browse.END - 1)
        return e, f
    monkeypatch.setattr(mb, "floor", floor)
    try:
        _, f = mb.booted()
    finally:
        mb.boot_info.cache_clear()
    assert not ran, [hex(a) for a in ran[:8]]
    for at, _, new in built()[2]:
        assert f.read(at, len(new)) == new, hex(at)
