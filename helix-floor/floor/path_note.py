#!/usr/bin/env python3
"""NAM_PATH_NOTE (on in every mix it can be in, 0 leaves it out): "Used by NAM Full" on path 2's line of the stock's home
screen while the engine lock holds, for builds with NAM Full and the DSP meter. A build with Look A has it too, for when the
interface is set to Default; once Look A has started it draws nothing (Look A's own: full_note.py).

The module m4/path_note.s goes in the tables' hole, below the modules at its top and the amp list's (place: zeros, checked). The meter's paint of
the chain or the scene (sh_body in m4/floor_dsp_meter.s, where Focus View's flag says which) starts with a push: a branch to
the module takes its place, and the module does it and goes on there. The home view's paint literal
stays the meter's: browsing settings find its settings by it (m4/browse_meter.c). It asks the lock's LOCKED routine (fullnam_lock.py's LOCK.locked: read only) and draws with the stock's text.

  python path_note.py --l6ia IN.l6ia OUT.l6ia LOCKED_HEX
  python path_note.py --assemble | --check
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SRC, BIN = (os.path.join(HERE, "m4", "path_note" + x) for x in (".s", ".bin"))
DRAW_TEXT = (0x2808C760, bytes.fromhex("82b02de9f04f"))   # the stock's text: sub sp, #8; push.w {r4-r11, lr}

PUSH = bytes.fromhex("2de9f04f")
PAINT_HOOK = 0x2808E570     # the target of the stock picture paint's hook: the title row's, or Look A's once it has started


def assemble(check=False):
    """Assemble m4/path_note.s with zig's clang, as focus_emmc.py does its own."""
    import subprocess
    import tempfile
    import zig_env
    with tempfile.TemporaryDirectory() as d:
        obj, binary = os.path.join(d, "m.o"), os.path.join(d, "m.bin")
        env = zig_env.zig_env(os.path.join(d, "lc"))
        zig = [sys.executable, "-m", "ziglang"]
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", SRC, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        code = open(binary, "rb").read()
    if check:
        if load() != code:
            raise ValueError("Assembled path_note bytes differ from the committed binary.")
    else:
        open(BIN, "wb").write(code)
    return code


def load():
    return open(BIN, "rb").read()


def body_at():
    """sh_body's offset in the meter's module: its only push.w {r4-r11, lr}."""
    import dsp_meter
    code = dsp_meter.load()[0]
    assert code.count(PUSH) == 1, "path note: not one push.w {r4-r11, lr} in the meter"
    return code.index(PUSH)


def linked(at, meter, locked):
    """{address: bytes}: the module at `at` for the meter and LOCKED at these addresses, and the branch to it."""
    import browse
    import dsp_meter
    body = meter + body_at()
    module = load()
    assert len(module) % 4 == 0 and module[-12:] == bytes(12)
    module = module[:-12] + struct.pack("<3I", body + 4 | 1, locked | 1, meter + dsp_meter.load()[1]["dm_cfg"] + 2)
    return {at: module, body: browse.branch(body, at, False)}


def place(im, size):
    """The module's address: right below the amp list's module where the build has it, else as amp_list.place has it."""
    import amp_list as al
    import fullnam_route as FR
    code, syms = al.load()
    top, lo = (im.u32(al.ASSIGN_WORD) & ~1) - syms["al_assign"], FR.hole_start()
    if not (lo < top and top + len(code) <= FR.image_hole_end(im) and im.rd(top, syms["al_data"]) == code[:syms["al_data"]]):
        return al.place(im, size)[0]
    at = (top - size) & ~7
    assert lo <= at - 256 and not any(im.rd(at - 256, top - at + 256)), f"path note: {at - 256:#x}..{top:#x} is not free"
    return at


def apply_e0(e0, locked):
    """Entry 0 of a finished build -> (Entry 0 with the note, linked()'s bytes)."""
    import dsp_meter
    import stage_main as sm
    import title_row
    im = sm.Image(e0)
    assert im.u32(PAINT_HOOK) == title_row.HOME + title_row.load()[1]["tr_draw"] | 1 and title_row.HOME >> 24 == 0x28, \
        "path note: the stock picture paint is not the title row's hook, by which it knows the stock's screens"
    assert 0x10000000 <= locked < 0x10100000, f"path note: LOCKED {locked:#x} is not in local SRAM"
    meter = im.u32(dsp_meter.PAINT_LIT) & ~1
    at = body_at()
    assert im.rd(meter, 4) == dsp_meter.load()[0][:4] and im.rd(meter + at, 4) == PUSH, f"path note: the home view's paint {meter:#x} is not the DSP meter's"
    assert im.rd(DRAW_TEXT[0], len(DRAW_TEXT[1])) == DRAW_TEXT[1], "path note: the stock's text routine is not where it was"
    parts = linked(place(im, len(load())), meter, locked)
    for va, b in parts.items():
        im.wr(va, b)
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import l6ia
    return l6ia.fix_internal_crcs(bytes(im.b)), parts


def apply_l6ia(src, dst, locked):
    import stage_main as sm
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    pa, l6ia = sm.pa, sm.l6ia
    data, _ = pa.load_l6ia_from_any(src)
    old = pa.get_entry_swapped(data, 0)
    new, parts = apply_e0(old, locked)
    changes(sm.Image(old), sm.Image(new), parts)
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for k in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k), f"path note: Entry {k} changed"
    with open(dst, "wb") as fh:
        fh.write(img)
    return "path note: " + ", ".join(f"{len(b)} bytes at {va:#x}" for va, b in sorted(parts.items()))


def changes(old, new, parts):
    """Only linked()'s bytes differ in the segments."""
    for (_, p, length, d, _), (_, q, _, _, _) in zip(old.segs, new.segs):
        was = bytearray(old.b[p:p + length])
        for va, b in parts.items():
            if d <= va < d + length:
                was[va - d:va - d + len(b)] = b
        assert was == new.b[q:q + length], f"path note: more than its own bytes changed in the segment at {d:#x}"


def main(argv):
    if "--assemble" in argv or "--check" in argv:
        print(len(assemble(check="--check" in argv)), "bytes")
        return
    if len(argv) != 4 or argv[0] != "--l6ia":
        raise SystemExit(__doc__)
    print(apply_l6ia(argv[1], argv[2], int(argv[3], 16)))


if __name__ == "__main__":
    main(sys.argv[1:])
