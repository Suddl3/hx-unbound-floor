"""The metronome (METRONOME=1) in every --mix build, on a PC and in the browser.

  python stage_metro.py IN.l6ia OUT.l6ia --live LIVE.json   a build stage after stage_look.py (the browser builder's,
                                                            without NAM Full; build_floor2.py calls apply_l6ia)

Look A (L) brings three things the metronome uses; a build without it gets the same three from here (the shared base:
Look A's own prebuilt parts and sites, put in once, whichever of the two is on):
- the audio core's keep-alive (m4/m0_idle.s at M0_AT and its three branches, stage_look's M0_* sites): the
  click engine (m0_click.build_image()) is appended to segment 3 right after it, at m0_click.GAP's start;
- the power-on copy: the sound bank (metro_bank.py) is one more part {BANK, words, the bank} of Look A's reset-copy
  blob at the end of segment 2 (BLOB_AT); without Look A the blob holds the bank alone, the reset copy is
  Look A's prebuilt look_reset.bin (position independent) in the module's tail, and the reset code's call at
  stage_look.RESET_CALL goes by it;
- the event-post point (metronome.SITE["post"], the literal of a trampoline over the post's first 8 bytes): with Look A the module goes in front of the image's word, and of Look A's run-time target lp_post once Look A has started;
  without it, behind the image's own word: the DSP meter's trampoline (M), or (no M) a trampoline the build writes
  at the post (dsp_meter.POST) to a replay of its first 8 bytes in the module's tail (THUNK).
The M4 module (metronome.py) and its tail sit in the tables' hole: with NAM Full (F) a part "metro" of the FN6c tail
(stage_full.fn6c_apply_e0 asks m4_size() and m4(at, stock); its boot stub calls mc_init last); without it in the room
stage_main reserves ("metro_room" in its live.json: the store's next free word, or the hole's start), with a boot stub
of its own after the tail (boot_stub: the store's nc_init and the feed host's afb_init first, as the host's afb_boot
does, then mc_init, then the boot site's displaced code) and the boot site 0x28114368 pointed at it.

apply_l6ia runs after stage_look and writes everything except the F builds' module (stage_full's); it checks the
module against the final image, runs the boot loader's checks on the new Entry 0 (tools/hxf_ram.py app_segments) and
keeps entries 1..15 as they were.

The preset hooks (metronome.PRESET_SITES) are written here. The module's patch sites (metronome.SITES) are written only by
the module, at run time. Their stock bytes are read
from the image being built and handed to the module (`stock`), which keeps them in its data: a site in the image
gives its own bytes; the audio core's tx pointer, set at start-up, gives the start-up literal it is set from
(TX_FROM; the I2S driver's init stores it there); the post literal in a build without M gives the THUNK's address.

The module and the click engine are compiled ahead of time (metro_prebuilt.py), so a build needs no compiler.

The build's mix reaches the stages as METRO_MIX (build_floor2.mix_env and the web builder's worker set it; unset: an L+F build).
check_mix refuses the flag without --mix. METRO_BANK=small (test only): the bank with CLICK and OFF only (the
fallback image). Tests: test_stage_metro.py, test_metro_boot.py."""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import m0_click  # noqa: E402
import metro_bank  # noqa: E402

M4 = os.path.join(HERE, "m4")
LOOK = json.load(open(os.path.join(HERE, "m4", "look_a.json")))   # Look A's prebuilt parts, and its places:
BLOB_AT, MAGIC = int(LOOK["blob_at"], 16), int(LOOK["magic"], 16)              # (look_boot's, which needs zig's modules)
M0_AT, M0_END = int(LOOK["m0"]["at"], 16), int(LOOK["m0"]["end"], 16)
assert M0_END == m0_click.GAP[1], hex(M0_END)
NEEDS = "METRONOME=1 is a builder mix's option: build with --mix (any page mix)"
TX_FROM = 0x200009BC            # the audio core's start-up literal its I2S driver init stores in the tx pointer
RUNTIME = {m0_click.TX_POINTER: TX_FROM}                 # a site set at run time -> where its stock word comes from
ZEROED_END = 0x285A3210         # the end of what the reset code zeroes from BLOB_AT
SMALL = ("CLICK", "OFF")        # METRO_BANK=small
POST = 0x2808B668               # the UI event post (as dsp_meter.POST, whose STOCK has its first 8 bytes: push {r3-r7, lr};
POST_A, POST_B = 0x28175A08, 0x281759D0  # mov r5, r0; ldr r0, =POST_A; ldr r6, =POST_B): their two literals
POST_LIT = POST + 4             # the literal a trampoline there jumps by (metronome.SITE["post"])
SEG2_END, SEG3_END = 0x28156D20, 0x200066C4                       # a build's segments 2 and 3 without Look A
STUB_INITS = 3                  # the boot stub's most calls (the store's nc_init and afb_init, mc_init)


def mix():
    """The build's mix letters (METRO_MIX; unset: an L+F build such as MNLFI)."""
    return os.environ.get("METRO_MIX", "MNLFI")


def has(c):
    return c in mix()


def check_mix(m):
    """Exit unless the build is a --mix build."""
    if m is None:
        sys.exit(NEEDS)


def sites():
    """[(address, length)] of metronome.SITES: a sequence of (address, length, ...) or a mapping {address: length or
    (length, ...)}."""
    import metronome
    s = metronome.SITES
    items = s.items() if hasattr(s, "items") else ((x[0], x[1:]) for x in s)
    out = []
    for at, v in items:
        n = v if isinstance(v, int) else v[0]
        assert n in (4, 8) and at % 4 == 0, f"metronome.SITES: {at:#x} ({n} B)"
        out.append((at, n))
    return out


def _u32(b):
    return struct.unpack("<I", b)[0]


def look_parts():
    """Look A's prebuilt reset copy and audio hooks (m4/look_a.json, checked against their MD5s) -> (reset bytes,
    m0 bytes, {pre, idle, boot})."""
    import hashlib

    def load(e):
        data = open(os.path.join(M4, e["file"]), "rb").read()
        assert hashlib.md5(data).hexdigest() == e["md5"], f"m4/{e['file']} is not the one m4/look_a.json lists"
        return data
    assert BLOB_AT == SEG2_END
    return load(LOOK["reset"]), load(LOOK["m0"]), {k: int(v, 16) for k, v in LOOK["m0"]["symbols"].items()}


def thunk(at):
    """The event post's first 8 bytes replayed at `at`, then on at POST + 8 (POST's trampoline's target without M)."""
    import fullnam_guard
    a = fullnam_guard.GuardAsm(at)
    a.i("push {r3, r4, r5, r6, r7, lr}", 0xB5F8)
    a.i("mov r5, r0", 0x4605)
    a.litw(0, "post_a")
    a.litw(6, "post_b")
    a.litw(12, "post_body")
    a.i("bx ip", 0x4760)
    a.i("nop", 0xBF00)                                 # (code ends 2 bytes short of a word: a nop, never run, before the pool)
    a.align4()
    a.label("pool")
    a.word("post_a", POST_A)
    a.word("post_b", POST_B)
    a.word("post_body", (POST + 8) | 1)
    code = a.assemble()
    fullnam_guard.check(a, code)
    return code


def _module_size():
    import metronome
    return metronome.size()


def tail(at):
    """The shared base's part of the module's tail at `at` (word aligned): without Look A its reset copy, without M
    the post's THUNK. -> (bytes, {"reset": address, "thunk": address} of those present)."""
    out, where = b"", {}
    if not has("L"):
        where["reset"] = at
        out += look_parts()[0]
        out += bytes(-len(out) % 4)
    if not has("M"):
        where["thunk"] = at + len(out)
        out += thunk(at + len(out))
    return out, where


def m4_size():
    """The module's length with its tail (the same at every address and for any stock bytes)."""
    return _module_size() + len(tail(0x10000000)[0])


def thunk_at(at):
    """Where the THUNK is in the module at `at` (a build without M)."""
    return tail(at + _module_size())[1]["thunk"]


def stock(e0, at=None):
    """{site: its stock bytes} as the Entry 0 e0 has them (RUNTIME's site: its start-up literal; the post literal
    without M: the THUNK's address in the module at `at`)."""
    import stage_main
    im = stage_main.Image(e0)
    out = {}
    for a, n in sites():
        if a in RUNTIME:
            assert n == 4
            w = im.u32(RUNTIME[a])
            lo = 0x20000000
            assert w & 1 and lo <= w & ~1 < lo + im.segs[3][2], f"{RUNTIME[a]:#x}: {w:#x} is no audio core code"
            assert a != m0_click.TX_POINTER or w == m0_click.STOCK_TX, \
                f"the tx callback {w:#x} is not the one the click engine calls ({m0_click.STOCK_TX:#x})"
            out[a] = struct.pack("<I", w)
        elif a == POST_LIT and not has("M"):
            assert at is not None, "a build without M: the post's stock word is the THUNK's address (give `at`)"
            out[a] = struct.pack("<I", thunk_at(at) | 1)
        else:
            out[a] = im.rd(a, n)
    return out


def m4(at, stock):
    """(code, {mc_init, mc_tick, mc_data, ...}): the M4 module at `at` with the image's stock bytes, and its tail."""
    import metronome
    target = None if has("L") else _u32(stock[POST_LIT])
    code, syms = metronome.build(at, stock) if target is None else metronome.build(at, stock, target)
    t, where = tail(at + len(code))
    return code + t, dict(syms, **where)


def boot_stub(at, inits):
    """The boot stub at `at` (a build without NAM Full): inits [(name, address | 1)] called in order unless the boot
    step failed (r4 < 0), then the boot site's three displaced instructions (stage_full._boot_stub without NAM Full's
    hidden-engine word). -> bytes."""
    import fullnam_guard
    import nam_afb
    a = fullnam_guard.GuardAsm(at)
    a.i("cmp r4, #0", 0x2C00)
    a.b("mi", "stock")
    for name, _ in inits:
        a.litw(3, name)
        a.i("blx r3", 0x4798)
    a.label("stock")
    a.i("mov r0, r4", 0x4620)
    a.i("add.w sp, sp, #0x208", 0xF50D, 0x7D02)
    a.i("pop {r4, pc}", 0xBD10)
    if len(inits) % 2:                                 # (code ends 2 bytes short of a word: a nop, never run, before the pool)
        a.i("nop", 0xBF00)
    a.align4()
    a.label("pool")
    for name, va in inits:
        a.word(name, va)
    code = a.assemble()
    fullnam_guard.check(a, code)
    o = a.labels["stock"] - at
    assert code[o:o + len(nam_afb.BOOT_STOCK)] == nam_afb.BOOT_STOCK, "the stub's tail is not the displaced code"
    return code


def room_size():
    """The room a build without NAM Full reserves: the module, its tail and the boot stub (its largest)."""
    return m4_size() + len(boot_stub(0x10000000, [(f"i{k}", 1) for k in range(STUB_INITS)]))


def bank():
    """The sound bank's bytes (at metro_bank.BANK); METRO_BANK=small: every entry in its place (so OFF keeps its
    index), but only CLICK's and OFF's samples: the other entries play CLICK's (stored once)."""
    if os.environ.get("METRO_BANK") == "small":
        es = metro_bank.sounds()
        click = next(e for e in es if e[0] == "CLICK")
        return metro_bank.pack([e if e[0] in SMALL else (e[0],) + tuple(click[1:]) for e in es])[0]
    return metro_bank.build()


def look_blob(seg2, base):
    """Look A's reset-copy blob at the end of segment 2 -> (its offset in seg2, [(address, words)])."""
    o = BLOB_AT - base
    magic, count = struct.unpack_from("<2I", seg2, o)
    assert magic == MAGIC and 0 < count < 16, f"segment 2 does not end with Look A's blob ({magic:#x}, {count})"
    q, parts = o + 8, []
    for _ in range(count):
        a, n = struct.unpack_from("<2I", seg2, q)
        parts.append((a, n))
        q += 8 + 4 * n
    assert q == len(seg2), f"Look A's blob ends at {base + q:#x}, segment 2 at {base + len(seg2):#x}"
    return o, parts


def _no_branch_into(seg2, base2, *sites, n=8):
    import arm_guards
    hit = [hex(x) for x in arm_guards.branch_targets(base2, bytes(seg2)) for site in sites if site < x < site + n]
    assert not hit, f"a branch lands inside {', '.join(hex(s) for s in sites)}: {hit}"


def apply_e0(e0, finfo, bnk=None):
    """Entry 0 after stage_look -> (the new Entry 0, the log line). finfo: stage_full's FN6c info (its "metro"), or
    without NAM Full {"room": stage_main's metro_room}."""
    import l6ia
    import nam_afb
    import stage_look as sl
    import stage_main
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import hxf_ram
    bnk = bank() if bnk is None else bnk
    look, meter, full = has("L"), has("M"), "metro" in finfo
    assert full == has("F"), f"the mix {mix()} and the stage's info disagree on NAM Full"
    segs = stage_main.segments(e0)
    bases = [d for _, _, _, d, _ in segs]
    seg = [bytearray(e0[q:q + n]) for _, q, n, _, _ in segs]
    s0, k2, k = bases.index(0x10000000), bases.index(0x28000000), bases.index(0x20000000)

    def where(addr, n):
        for j, b in enumerate(bases):
            if b <= addr and addr + n <= b + len(seg[j]):
                return seg[j], addr - b
        raise AssertionError(f"{addr:#x} not in a segment")

    def swap(addr, want, new):
        d, o = where(addr, len(want))
        assert bytes(d[o:o + len(want)]) == want, f"{addr:#x} is not as expected: {bytes(d[o:o + len(want)]).hex()}"
        d[o:o + len(new)] = new

    # the module (and its tail): NAM Full's, placed by stage_full; else into the room stage_main reserved
    st0 = stock(e0, finfo["metro"]["at"] if full else finfo["room"]["at"])
    if full:
        m = finfo["metro"]
        assert {f"{a:#x}": b.hex() for a, b in st0.items()} == m["stock"], \
            "a site's stock bytes changed after stage_full placed the module"
        mcode, msyms = m4(m["at"], st0)
        mo = m["at"] - bases[s0]
        assert len(mcode) == m["size"] and bytes(seg[s0][mo:mo + len(mcode)]) == mcode, \
            "the placed metronome module is not m4(at, stock) of this image"
        mat, boot = m["at"], f"mc_init {m['mc_init']:#x} (NAM Full's boot stub)"
    else:
        r = finfo["room"]
        mat = r["at"]
        mcode, msyms = m4(mat, st0)
        sat = mat + len(mcode)
        store = "afb_boot" in r
        inits = ([("nc_init", r["nc_init"]), ("afb_init", r["afb_init"])] if store else []) + \
            [("mc_init", msyms["mc_init"] | 1)]
        scode = boot_stub(sat, inits)
        whole = mcode + scode
        assert len(whole) <= r["size"], f"the module and its boot stub: {len(whole)} B, room {r['size']}"
        mo = mat - bases[s0]
        assert mat % 4 == 0 and not any(seg[s0][mo:mo + r["size"]]), f"the metronome's room {mat:#x} is not zeros"
        seg[s0][mo:mo + len(whole)] = whole
        bsite = nam_afb.boot_tramp(r["afb_boot"]) if store else nam_afb.BOOT_STOCK
        if not store:
            _no_branch_into(seg[k2], bases[k2], nam_afb.BOOT_SITE)
        swap(nam_afb.BOOT_SITE, bsite, nam_afb.boot_tramp(sat))
        boot = (f"boot stub {sat:#x} (" + ", ".join(f"{n} {v:#x}" for n, v in inits) + "; boot site "
                f"{nam_afb.BOOT_SITE:#x} -> it" + (f", was afb_boot {r['afb_boot']:#x})" if store else ")"))
    # the preset hooks (m4/metro_preset.c), from the first instruction on: stock loads the current preset at power-on
    # before the boot stub runs. swap refuses a place that is not stock's any more.
    import metronome
    _no_branch_into(seg[k2], bases[k2], *(a for a, *_ in metronome.PRESET_SITES))
    for a, want, new in metronome.preset_hooks(msyms):
        swap(a, want, new)
    # the event post: without M, the build's trampoline to the THUNK
    if not meter:
        th = msyms["thunk"]
        lits = []
        for a in (POST + 8 + 0x44, POST + 8 + 0x48):   # ldr r0 / ldr r6's literals (pc = POST + 8, imm 0x11 / 0x12 words)
            d, o = where(a, 4)
            lits.append(_u32(bytes(d[o:o + 4])))
        assert lits == [POST_A, POST_B], f"the event post's literals are not POST_A / POST_B: {[hex(x) for x in lits]}"
        _no_branch_into(seg[k2], bases[k2], POST)
        import dsp_meter
        assert dsp_meter.POST == POST
        swap(POST, bytes.fromhex(dict((a, h) for a, h, _ in dsp_meter.STOCK)[POST]), dsp_meter.tramp(th))
        post = f"post {POST:#x} -> thunk {th:#x}"
    else:
        post = f"post: behind {'Look A' if look else 'the image'}'s target"
    # segment 3: the keep-alive (without Look A), then the click engine
    code, _, syms = m0_click.build_image()
    reset, idle, isyms = look_parts()
    o = M0_AT - bases[k]
    if look:
        assert bytes(seg[k][o:o + len(idle)]) == idle, "segment 3 does not hold Look A's audio hooks"
    else:
        assert bases[k] + len(seg[k]) == SEG3_END <= M0_AT, f"segment 3 ends at {bases[k] + len(seg[k]):#x}"
        seg[k] += bytes(M0_AT - SEG3_END) + idle
        swap(sl.M0_START_CALL, sl.bl(sl.M0_START_CALL, sl.M0_START_STOCK), sl.bl(sl.M0_START_CALL, isyms["pre"]))
        swap(sl.M0_STOP_LITERAL, struct.pack("<I", sl.M0_STOP_STOCK), struct.pack("<I", isyms["idle"] | 1))
        swap(sl.M0_END_AT, sl.M0_END_STOCK, sl.bl(sl.M0_END_AT, isyms["boot"]))
    at = m0_click.GAP[0]
    assert bases[k] + len(seg[k]) == at, f"segment 3 ends at {bases[k] + len(seg[k]):#x}, not {at:#x}"
    assert at + len(code) <= M0_END, f"m0_click: {len(code)} B past {M0_END:#x}"
    seg[k] += code
    # segment 2: the bank, one more part of Look A's reset copy (without Look A: the blob's only part, and the reset
    # code's call goes by the reset copy in the module's tail)
    b0, b1 = metro_bank.BANK, metro_bank.BANK + len(bnk)
    assert len(bnk) % 4 == 0 and b1 <= metronome.STATUS, f"the bank: {len(bnk)} B, into the status block"
    if look:
        bo, parts = look_blob(seg[k2], bases[k2])
        assert all(a + 4 * n <= b0 or b1 <= a for a, n in parts), "the bank overlaps one of Look A's parts"
        seg[k2] += struct.pack("<2I", b0, len(bnk) // 4) + bnk
        struct.pack_into("<I", seg[k2], bo + 4, len(parts) + 1)
        nparts = len(parts) + 1
        rline = "Look A's reset copy"
    else:
        assert bases[k2] + len(seg[k2]) == SEG2_END == BLOB_AT, f"segment 2 ends at {bases[k2] + len(seg[k2]):#x}"
        seg[k2] += struct.pack("<4I", MAGIC, 1, b0, len(bnk) // 4) + bnk
        ra = msyms["reset"]
        swap(sl.RESET_CALL[0], sl.bl(*sl.RESET_CALL), sl.bl(sl.RESET_CALL[0], ra))
        nparts = 1
        rline = f"the reset copy at {ra:#x} (the reset code's call {sl.RESET_CALL[0]:#x} -> it)"
    end = bases[k2] + len(seg[k2])
    assert end < ZEROED_END, f"the reset-copy blob with the bank ends at {end:#x}, past the zeroed range ({ZEROED_END:#x})"
    out = bytearray(e0[:0x34])
    for base, d in zip(bases, seg):
        out += struct.pack("<3I", len(d), base, len(out) + 12 + len(d)) + d
    struct.pack_into("<I", out, 4, len(out))
    new = l6ia.fix_internal_crcs(bytes(out))
    fin = stage_main.Image(new)                          # the module in the final image: the one for its stock bytes
    assert fin.rd(mat, len(mcode)) == mcode and stock(new, mat) == st0, "the metronome module in the new Entry 0"
    got, _ = hxf_ram.app_segments(new)                   # the boot loader's checks (exits naming the failed one)
    assert [(a, len(b)) for a, b in got] == [(base, len(d)) for base, d in zip(bases, seg)]
    log = (f"stage_metro: mix {mix()}; shared base from {'Look A' if look else 'here'}; m0_click {at:#x} ({len(code)} B, "
           f"to {M0_END:#x}: {M0_END - at - len(code)} B left; click_tx {syms['click_tx']:#x}, ctl {syms['ctl']:#x}); "
           f"bank {b0:#x} ({len(bnk)} B) in {rline} ({nparts} parts, to {end:#x}, segment 2 {len(seg[k2]):#x} B); "
           f"m4 {mat:#x} ({len(mcode)} B): mc_init {msyms['mc_init']:#x}; {boot}; {post}; "
           f"Entry 0 {len(new):#x} of {hxf_ram.APP_MAX:#x}")
    return new, log


def room(live):
    """stage_main's metro_room (its live.json) -> {at, size, and in a store build nc_init, afb_init, afb_boot}."""
    return {k: int(v, 16) for k, v in live["metro_room"].items()}


def apply_l6ia(src, dst, finfo=None):
    """After stage_look: apply_e0 on src's Entry 0, the archive rebuilt with entries 1..15 unchanged. finfo: NAM
    Full's (stage_full); None: stage_main's room from src's live.json. -> the log line."""
    import l6ia
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import patch_amp as pa
    if finfo is None:
        finfo = {"room": room(json.load(open(src + ".live.json")))}
    data, _ = pa.load_l6ia_from_any(src)
    new, log = apply_e0(pa.get_entry_swapped(data, 0), finfo)
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for i in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, i) == pa.get_entry_swapped(data, i), f"Entry {i} changed"
    open(dst, "wb").write(img)
    return log


def main(argv):
    if len(argv) != 4 or argv[2] != "--live":
        sys.exit("usage: stage_metro.py IN.l6ia OUT.l6ia --live LIVE.json")
    print(apply_l6ia(argv[0], argv[1], {"room": room(json.load(open(argv[3])))}))


if __name__ == "__main__":
    main(sys.argv[1:])
