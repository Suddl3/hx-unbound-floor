"""Key Listen load guard, main-program part (docs/KEY_LISTEN_TEST16.md, test build 16).

GK15's preset-save hook (save_guard_arm.py, hook A) did not stop a preset being stored with Key Listen On
(owner, 2026-11-24: still On after a power cycle; the cause is not found). This hook makes the stored value
irrelevant: every block that is unpacked (a preset loaded from storage or from HX Edit, anything else that
unpacks a signal flow) has Hard Gate Mono's Key Listen set to Off once its body is read.

C. The grid-entry unpacker 0x28101080 sends a processing block (item type 6, tbb table 0x2810114c -> 0x2810121e)
   to the block-body unpacker: `mov r3, sl; mov r2, r5; mov r1, r7; mov r0, r6; bl 0x28100064` with sl = item + 5
   (the body). The 10 bytes at SITE_C (`mov r2, r5; mov r1, r7; mov r0, r6; bl 0x28100064`; the `mov r3, sl`
   before them is kept) become `movw r0; movt r0; blx r0` -> CAVE_C, which redoes the three moves, calls
   0x28100064, then runs save_guard_arm's check on the body (preset id 122, at least 9 values: zero value 8) and
   returns to 0x2810122a. The body is complete by then (every key unpacked), whatever order the keys came in.
   r0 (the unpacker's result) is kept, though the stock caller doesn't read it.

The site's stock bytes are checked; nothing branches into 0x28101220..0x28101229 (checked in the stock
disassembly; the case starts at 0x2810121e).

Marker (test build 17, docs/KEY_LISTEN_TEST17.md, `mark=True`): diagnostic only. GK16 did not stop presets
saved with Listen On from loading On. With the marker, hook C also sets Key (slot 6 = value index 5, int:
0 Self, 1 DI, shown "Guitar") to DI in every Hard Gate Mono body with at least 6 values, before the Listen
check. Key showing DI after a load proves hook C ran on that block with a matching preset id.
"""
import save_guard_arm as sg

SITE_C, RET_C, UNPACK_BODY = 0x28101220, 0x2810122A, 0x28100064
STOCK = {SITE_C: bytes.fromhex("2a46394630 46fef71dff".replace(" ", ""))}  # mov r2,r5; mov r1,r7; mov r0,r6; bl 0x28100064
IP = 12
KEY_IDX, KEY_NMIN, KEY_DI, INT_T, KEY_T = sg.KEY_IDX, sg.KEY_NMIN, sg.KEY_DI, sg.INT_T, sg.KEY_T   # (moved to sg)


def _mark(a, reg, done):
    """Set Key to DI in a Hard Gate Mono body at `reg` (save_guard_arm.mark_key)."""
    sg.mark_key(a, reg, 0, done)


def _program(mark=False, probe=False, zero=None):
    a = sg.Asm()
    # CAVE_C: entered by blx from SITE_C, lr = RET_C | 1; r3 = sl = body, r5 / r6 / r7 as the caller holds them
    a.label("C")
    a.raw(sg.mov(2, 5)); a.raw(sg.mov(1, 7)); a.raw(sg.mov(0, 6))   # (the site's three moves)
    a.raw(sg.push_r4_lr())
    a.raw(sg.mov(4, 3))                            # r4 = body (callee-saved across the call)
    a.ldr_lit(IP, "unpack")
    a.raw(sg.blx(IP))                              # 0x28100064(r0, r1, r2, r3) as stock; r0 = its result, kept
    if probe:                                      # test build 18 only (save_guard_arm's probes)
        a.ldr_lit(3, "probeC")
        sg._probe(a, 4, 0, sg.P_C, "c", "C", True, "pC")
    if mark:
        _mark(a, 4, "markdone")                    # test build 17 only
        a.label("markdone")
    if zero is None:
        sg._check(a, 4, 0, "doneC")                # uses r2, r3 only
    else:
        sg.zero_call(a, 4, 0)                      # build 25: the model table (r0 kept)
    a.label("doneC")
    a.raw(sg.pop_r4_pc())
    a.word("unpack", UNPACK_BODY | 1)
    if zero is not None:
        a.word("lzero", zero | 1)
    if probe:
        a.word("probeC", sg.PROBE_VA)
    return a


def build(mark=False, probe=False, zero=None):
    """-> (code, offset of CAVE_C) for a word-aligned base."""
    a = _program(mark, probe, zero)
    code = a.assemble(0)
    return code, 0


def site_patches(cave_c):
    t = cave_c | 1
    return {SITE_C: sg.movw(0, t & 0xFFFF) + sg.movt(0, t >> 16) + sg.blx(0)}


def apply(im, put, log, mark=False, probe=False, zero=None):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"load guard site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, oc = build(mark, probe, zero)
    va = put(code)
    assert va % 4 == 0 and _program(mark, probe, zero).assemble(va) == code
    for site, b in site_patches(va + oc).items():
        assert len(b) == len(STOCK[site])
        im.wr(site, b)
    log.append(f"Key Listen load guard: {len(code)} B at {va:#x}; site {SITE_C:#x} (block body unpack)"
               + ("; MARKER: Key -> DI on every Hard Gate Mono load" if mark else "")
               + (f"; PROBE -> {sg.PROBE_VA:#x}" if probe else "")
               + (f"; model table ZERO {zero:#x}" if zero is not None else ""))
    return va, oc, mark, probe, zero


def verify(im, va, oc, mark, probe=False, zero=None):
    code = build(mark, probe, zero)[0]
    assert im.rd(va, len(code)) == code
    for site, b in site_patches(va + oc).items():
        assert im.rd(site, len(b)) == b
