"""Browsing settings (browse.py, BROWSE=1) in every --mix build, on a PC and in the browser.

  python stage_browse.py IN.l6ia OUT.l6ia    a build stage after stage_metro.py (the browser builder's, without NAM Full;
                                             build_floor2.py calls apply_l6ia)

It runs after stage_look and stage_metro and writes what browse.patches() gives into Entry 0: the module at browse.BASE
(compiled ahead of time: browse_prebuilt.py) and a branch (or a pointer) at each hook's site. Before anything is written:
- browse.BASE..browse.END still holds the stock DSP-program copy (PLACE_MD5): no other stage has put anything there;
- every site holds its stock bytes: a site another stage writes stops the build;
- no branch in segment 2 or in the module lands in the middle of the 4 bytes that are replaced (branch_targets; the code
  in the other segments and Look A's parts run too far away for one);
- with METRONOME=1, no site is one the metronome writes at run time (metronome.SITES).
The boot loader's checks run on the new Entry 0 (tools/hxf_ram.py app_segments) and entries 1..15 stay as they were.
Nothing is added that runs at start-up.

BROWSE_PARTS and BROWSE_PHASE (test only) leave parts out (browse.py): a left-out part's sites keep their stock bytes.
Tests: test_stage_browse.py, test_browse_boot.py."""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import browse  # noqa: E402

NEEDS = "BROWSE=1 is a builder mix's option: build with --mix (any page mix)"
PLACE_MD5 = "e27aade367c911143afeb5e8495c7328"     # the stock image's bytes at browse.BASE..browse.END


def check_mix(m):
    """Exit unless the build is a --mix build."""
    if m is None:
        sys.exit(NEEDS)


def branch_targets(base, seg):
    """Where segment 2 can branch to (arm_guards.branch_targets: data counts as code too), but for the metronome's sound
    bank: it lies behind the code, a part of the reset copy's blob (stage_metro.look_blob), and some samples read as
    branches. The blob says where; everything else in the segment counts."""
    import arm_guards
    import metro_bank
    import stage_metro
    out, start = set(), 0
    if base + len(seg) > stage_metro.BLOB_AT:
        at, parts = stage_metro.look_blob(seg, base)
        at += 8
        for addr, words in parts:
            at += 8                                      # (its address and its length)
            if addr == metro_bank.BANK:
                out |= arm_guards.branch_targets(base + start, seg[start:at])
                start = at + 4 * words
            at += 4 * words
    return out | arm_guards.branch_targets(base + start, seg[start:])


def apply_e0(e0, patches=None):
    """Entry 0 -> (the new Entry 0, the log line). patches: browse.patches() (address, stock bytes or None for the
    module's place, new bytes)."""
    import arm_guards
    import l6ia
    import stage_main
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import hxf_ram
    patches = browse.patches() if patches is None else patches
    im = stage_main.Image(e0)
    if hashlib.md5(im.rd(browse.BASE, browse.END - browse.BASE)).hexdigest() != PLACE_MD5:
        sys.exit(f"stage_browse: {browse.BASE:#x}..{browse.END:#x}, the browsing module's place, no longer holds the "
                 "stock bytes: something else in this build is there")
    runtime = []
    if os.environ.get("METRONOME") == "1":
        import stage_metro
        runtime = stage_metro.sites()
    segs = stage_main.segments(e0)
    _, off, size, base, _ = next(s for s in segs if s[3] <= browse.BASE < s[3] + s[2])
    targets = branch_targets(base, e0[off:off + size])
    targets |= arm_guards.branch_targets(browse.BASE, next(new for _, stock, new in patches if stock is None))
    for at, stock, new in patches:
        if stock is None:
            assert at == browse.BASE and len(new) <= browse.END - browse.BASE, (hex(at), len(new))
            continue
        assert len(new) == len(stock) == 4, hex(at)
        found = im.rd(at, 4)
        if found != stock:
            sys.exit(f"stage_browse: {at:#x} holds {found.hex()}, not the stock {stock.hex()}: another stage of this "
                     "build writes this site")
        if any(a < at + 4 and at < a + n for a, n in runtime):
            sys.exit(f"stage_browse: {at:#x} is a site the metronome writes at run time")
        if at + 2 in targets:
            sys.exit(f"stage_browse: a branch lands inside the hooked site {at:#x}")
    for at, _, new in patches:
        im.wr(at, new)
    out = l6ia.fix_internal_crcs(bytes(im.b))
    got, _ = hxf_ram.app_segments(out)                   # the boot loader's checks (exits naming the failed one)
    assert [(a, len(b)) for a, b in got] == [(d, n) for _, _, n, d, _ in segs]
    mod = next(n for _, s, n in patches if s is None)
    sites = [at for at, s, _ in patches if s is not None]
    log = (f"stage_browse: parts {','.join(browse.PARTS)}; module {browse.BASE:#x} ({len(mod)} B of "
           f"{browse.END - browse.BASE}); {len(sites)} sites: {' '.join(f'{a:#x}' for a in sites)}")
    return out, log


def apply_l6ia(src, dst):
    """apply_e0 on src's Entry 0, the archive rebuilt with entries 1..15 unchanged. -> the log line."""
    import l6ia
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(src)
    new, log = apply_e0(pa.get_entry_swapped(data, 0))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for i in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, i) == pa.get_entry_swapped(data, i), f"Entry {i} changed"
    open(dst, "wb").write(img)
    return log


def main(argv):
    if len(argv) != 2:
        sys.exit("usage: stage_browse.py IN.l6ia OUT.l6ia")
    print(apply_l6ia(*argv))


if __name__ == "__main__":
    main(sys.argv[1:])
