"""Metronome mode, live: its words read, and MK's marker tuned, on a metronome image (the module is in the image:
metronome.py; it installs itself from the Metronome setting). The module's addresses come from the status block
(auto/metro_m4_ctl.py). HX Edit closed (or its link bridge).

  metro_mode_ctl.py status               mm_data's words, the post and send literals and fsPerformView's first bytes
  metro_mode_ctl.py set NAME VALUE       one data word, one store (a marker change re-sends MK's strip at the next
                                         tick; a power cycle puts the image's values back):
                                         mark_off / mark_on TEXT  MK's marker (up to 8 ASCII chars; "" = none;
                                                                  two words, two stores)
                                         mark_geo 0xFFAAYYXX      its line 1: font, align, y, x (align 0: x is
                                                                  where 4 chars start; the text keeps that
                                                                  right edge, x + 4 * mark_cw)
                                         mark_cw N                the font's char width in px (default 6)"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import metro_m4_ctl  # noqa: E402
import metro_mode as M  # noqa: E402

SETTABLE = ("mark_off", "mark_on", "mark_geo", "mark_cw")


def u32(b):
    return struct.unpack("<I", b)[0]


def data_at(pk):
    st = metro_m4_ctl.status_block(pk)
    if not st:
        raise SystemExit("refused: no status block (not a metronome image, or before APP_STARTED)")
    return st["mm_data"]


def data(pk, at):
    return dict(zip(M.DATA, struct.unpack(f"<{len(M.DATA)}I", pk.read(at, 4 * len(M.DATA)))))


def set_word(p, pk, at, name, value):
    if name not in SETTABLE:
        raise SystemExit(f"refused: {name} is not one of {SETTABLE}")
    if u32(pk.read(at, 4)) != M.MAGIC:
        raise SystemExit("refused: mm_data does not hold the mode's magic")
    if name in ("mark_off", "mark_on"):
        b = value.encode("ascii")
        if len(b) > 8 or any(c < 0x20 or c > 0x7e for c in b):
            raise SystemExit("refused: up to 8 printable ASCII chars")
        words = struct.unpack("<2I", b.ljust(8, b"\0"))
        for n, w in ((name + "2", words[1]), (name, words[0])):        # (the packet reads up to the first NUL)
            p.write(at + M.OFF[n], struct.pack("<I", w))
            assert u32(pk.read(at + M.OFF[n], 4)) == w
        out = f"{name} = {value!r}"
    else:
        w = int(value, 0) & 0xFFFFFFFF
        p.write(at + M.OFF[name], struct.pack("<I", w))
        assert u32(pk.read(at + M.OFF[name], 4)) == w
        out = f"{name} = {w:#010x}"
    p.write(at + M.OFF["shown_on"], struct.pack("<I", 2))              # no longer what is shown: re-send
    return out


def status(pk, at):
    return (f"{data(pk, at)} literal {u32(pk.read(M.POST_LIT, 4)):#x} fsp {pk.read(M.FSP_AT, 8).hex()} "
            f"send literal {u32(pk.read(M.SEND_LIT, 4)):#x}")


def main():
    a = sys.argv[1:]
    if not (a == ["status"] or len(a) == 3 and a[0] == "set"):
        sys.exit(__doc__)
    import floor_poke
    import floor_peek
    with floor_poke.Poke() as p:
        pk = floor_peek.Peek(p.ctl)
        at = data_at(pk)
        if a[0] == "set":
            print(set_word(p, pk, at, a[1], a[2]))
        print(status(pk, at))


if __name__ == "__main__":
    main()
