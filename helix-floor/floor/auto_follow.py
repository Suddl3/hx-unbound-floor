"""The Auto marks go with their blocks (m4/auto_follow.c): what the Floor itself moves, swaps, copies, pastes, clears or
replaces takes its mark along, in the builds with the metronome (metro_preset.c keeps the marks) and the Version knob.

  python auto_follow.py --l6ia IN.l6ia OUT.l6ia METRO_AT   a build stage after stage_metro.py (build_floor2.py calls
                                                           apply_l6ia); METRO_AT: the metronome module's address
  python auto_follow.py --assemble | --check               compile m4/auto_follow.c again into m4/ (needs zig), or compare

The module has a place of its own, HOME, behind the version knob's in the NAM block of segment 2's unused DSP-program copy
(amp_list.BLOCK_FREE). The metronome's module has no room for it, and its bytes stay the same this way in the mixes without
the Version knob. Patches (STOCK has what each held):
  0x28093b4c               the function the app gives the core for its notices -> af_notice
  0x281396cc               the paste's own call of the notice -> af_paste
  0x28139510, 0x281395aa   the two copies' call of the record's reader -> af_copy
  0x28138dea               the move's call of the work itself -> af_move (one that fails after it took the block out)

OURS: a word, 0 in every build: the Version knob and the list set the new mark after their own version change. With a block's
number + 1 there the notice leaves that block's mark alone. ours_of(read) finds it in an image; 0 in one without the module."""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

M4 = os.path.join(HERE, "m4")
SRC, BIN, SYMS = (os.path.join(M4, "auto_follow" + e) for e in (".c", ".bin", ".json"))
HOME, HOME_END = 0x28048000, 0x28048800
HOME_MD5 = "affedc8a575f45544069321b460f556c"           # 3.80.0's bytes at HOME..HOME_END (the DSP-program copy)
OURS, MP = HOME, HOME + 4                               # the module's first two words (struct words)
NAMES = ("af", "af_notice", "af_paste", "af_copy", "af_move")
NOTICE, PASTE, COPY_HALF, COPY, MOVE = 0x28093B4C, 0x281396CC, 0x28139510, 0x281395AA, 0x28138DEA
STOCK = {NOTICE: "09f70828", PASTE: "02f054f8", COPY_HALF: "06f06cfa", COPY: "06f01ffa", MOVE: "0cf08ffe"}
CALLS = {PASTE: "af_paste", COPY_HALF: "af_copy", COPY: "af_copy", MOVE: "af_move"}


def compile_():
    import look_boot as lb
    import metronome
    return lb.compile_(SRC, metronome._flags() + ["-Wl,-e,entry"], HOME, NAMES)


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def check_layout(code, syms):
    assert set(syms) == set(NAMES) and syms["af"] == HOME and code[:16] == bytes(16)
    assert len(code) <= HOME_END - HOME, f"auto_follow: {len(code)} B, room {HOME_END - HOME}"


def patches(metro, code=None, syms=None):
    """{address: bytes}: the module and its sites. metro: the metronome's symbols (metronome.build)."""
    import metronome
    from version_knob import bl
    if code is None:
        code, syms = load()
    check_layout(code, syms)
    o = metronome.PRESET_OFF
    assert (o["sec"], o["value"], o["busy"]) == (0, 24, 28) and metro["mp_data"] % 4 == 0 and "mp_mark_set" in metro
    mod = bytearray(code)
    struct.pack_into("<I", mod, MP - HOME, metro["mp_data"])
    return {HOME: bytes(mod), NOTICE: struct.pack("<I", syms["af_notice"] | 1),
            **{at: bl(at, syms[n]) for at, n in CALLS.items()}}


def ours_of(rd):
    """OURS in an image with this module (rd(address, n) -> bytes), else 0."""
    code, syms = load()
    return OURS if rd(NOTICE, 4) == struct.pack("<I", syms["af_notice"] | 1) and rd(HOME + 16, len(code) - 16) == code[16:] else 0


def apply_e0(e0, metro_at):
    """Entry 0 -> (the new Entry 0, the log line)."""
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import hxf_ram
    import l6ia
    import metronome
    import stage_main
    import version_knob
    from stage_browse import branch_targets
    im = stage_main.Image(e0)
    if hashlib.md5(im.rd(HOME, HOME_END - HOME)).hexdigest() != HOME_MD5:
        sys.exit(f"auto_follow: {HOME:#x}..{HOME_END:#x}, the module's place, no longer holds the stock bytes: something "
                 "else in this build is there")
    for at, was in STOCK.items():
        if im.rd(at, 4) != bytes.fromhex(was):
            sys.exit(f"auto_follow: {at:#x} holds {im.rd(at, 4).hex()}, not the stock {was}: another stage writes this site")
    if im.rd(version_knob.KEY_WORD, 4) == version_knob.STOCK[version_knob.KEY_WORD][:4]:
        sys.exit("auto_follow: no Version knob in this image")
    metro = metronome.build(metro_at, {})[1]
    for at, _, hook in metronome.preset_hooks(metro):
        assert im.rd(at, 8) == hook, f"auto_follow: {at:#x} does not go to a metronome module at {metro_at:#x}"
    segs = stage_main.segments(e0)
    _, off, size, base, _ = next(s for s in segs if s[3] <= HOME < s[3] + s[2])
    targets = branch_targets(base, e0[off:off + size])
    for at in CALLS:
        if at + 2 in targets:
            sys.exit(f"auto_follow: a branch lands inside {at:#x}")
    new = patches(metro)
    for at, b in new.items():
        im.wr(at, b)
    out = l6ia.fix_internal_crcs(bytes(im.b))
    got, _ = hxf_ram.app_segments(out)                   # the boot loader's checks (exits naming the failed one)
    assert [(a, len(b)) for a, b in got] == [(d, n) for _, _, n, d, _ in segs]
    return out, (f"auto_follow: module {HOME:#x} ({len(new[HOME])} B of {HOME_END - HOME}); the core's notices {NOTICE:#x} -> "
                 f"af_notice; " + ", ".join(f"{a:#x} -> {n}" for a, n in CALLS.items()) +
                 f"; marks at {metro['mp_data']:#x}")


def apply_l6ia(src, dst, metro_at):
    """apply_e0 on src's Entry 0, the archive rebuilt with the other entries unchanged. -> the log line."""
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import l6ia
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(src)
    new, log = apply_e0(pa.get_entry_swapped(data, 0), metro_at)
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for i in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, i) == pa.get_entry_swapped(data, i), f"Entry {i} changed"
    open(dst, "wb").write(img)
    return log


def main(argv):
    if argv in (["--assemble"], ["--check"]):
        code, syms = compile_()
        check_layout(code, syms)
        if argv == ["--check"]:
            assert (code, syms) == load(), "m4/auto_follow.bin / .json are not what m4/auto_follow.c compiles to"
        else:
            open(BIN, "wb").write(code)
            with open(SYMS, "w", newline="\n") as f:
                json.dump(syms, f, indent=1)
        print(f"{len(code)} bytes; " + ", ".join(f"{k} {v:#x}" for k, v in syms.items()))
    elif len(argv) == 4 and argv[0] == "--l6ia":
        print(apply_l6ia(argv[1], argv[2], int(argv[3], 0)))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
