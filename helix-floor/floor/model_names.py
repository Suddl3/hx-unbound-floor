#!/usr/bin/env python3
"""Both sets of model names in one image: Line 6's and those of the real gear, chosen by the setting names.models
(names_settings.py). In builds with NAM_NAMES (the builder's letter N), whose value is the list of the real names
(names/real_names.csv: a model's internal name and its real one, 16 characters at most).

The tables of the image keep Line 6's names. The build puts one module into segment 2's unused DSP-program copy at HOME: the
code (m4/names.c, compiled ahead of time into m4/names.bin: a build needs no compiler), and at PACK a record for each model
with a real name, ordered by its name index:

    +0 u16 name index, +2 16 bytes real name, +18 16 bytes Table 2's name, +34 26 bytes the browser items' name

The two last are read from the stock image as it is built (they are not the same for every model). Every item of a model, in all the
lists that have it, holds the same name, which records() checks.

App init's one call of the settings' start (SITE) goes to nm_boot, so the names are in place before any view is made; a
listener for the UI's tick puts a changed setting into effect at once (m4/names.c). The identify reply's `feat`
(unbound_info.py) has "line" in these builds, which the module makes "real" while the real names are in place: the same
length, so a reply that is on its way stays whole.

    python model_names.py --prebuild    compile m4/names.c into m4/names.bin and m4/names.json (needs zig)
    python model_names.py --check       compile it again and compare (writes nothing)
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import names_settings  # noqa: E402
import settings  # noqa: E402

M4 = os.path.join(HERE, "m4")
SRC, BIN, MANIFEST = (os.path.join(M4, "names" + x) for x in (".c", ".bin", ".json"))
HOME, PACK, HOME_END = 0x28020000, 0x28020400, 0x28029000       # segment 2's unused DSP-program copy (FIRMWARE_MAP e2-copy)
HOME_MD5 = "05ed3a6b1094fcf792c943ec6fcc31f8"                                              # 3.80.0's bytes at HOME..HOME_END
MAGIC = 0x314D414E                                              # "NAM1"
HEAD_COUNT, HEAD_FEAT, HEAD_STATE = 4, 8, 12                    # m4/names.c nm_head
RECORD = struct.Struct("<H16s16s26s")
SITE, SETTINGS_INIT = 0x28093292, 0x28151320                    # app init's call of the settings' start, and that
FEAT_DEFAULT, FEAT_REAL = "line", "real"                        # `feat` in the identify reply
SYMBOLS = ("nm_head", "nm_boot", "nm_apply")
LD = """ENTRY(nm_boot)
SECTIONS {
  . = %#x;
  .text : { KEEP(*(.head)) *(.text*) *(.rodata*) *(.data*) *(.bss*) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
}
"""


def flags():
    p = settings.registry("names.models")
    return ["-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
            "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall", "-Werror", "-Wl,-e,nm_boot", "-fno-lto",
            f"-DNM_MAGIC={MAGIC:#x}u", f"-DNM_PACK={PACK:#x}u", f"-DNM_LSB={p.lsb}", f"-DPACK={settings.PACK}",
            f"-DPACK_LSB={settings.PACK_LSB}",
            f"-DNM_WORD={settings.RECORDS + settings.RECORD * p.word + settings.VALUE:#x}u"]


def compiled():
    """m4/names.c compiled now (zig) -> (its bytes at HOME, {symbol: address})."""
    import look_boot
    return look_boot.compile_(SRC, flags(), HOME, SYMBOLS, ld=LD)


def inputs():
    with open(SRC, "rb") as f:
        src = f.read().replace(b"\r\n", b"\n")
    return {"source": hashlib.md5(src).hexdigest(), "command": hashlib.md5(json.dumps([flags(), LD]).encode()).hexdigest()}


def load():
    """The prebuilt module -> (its bytes, {symbol: address})."""
    with open(BIN, "rb") as f:
        code = f.read()
    with open(MANIFEST, encoding="utf-8") as f:
        man = json.load(f)
    assert hashlib.md5(code).hexdigest() == man["md5"], "m4/names.bin is not the one m4/names.json lists"
    return code, {k: int(v, 16) for k, v in man["symbols"].items()}


def field(name, size):
    b = name if isinstance(name, bytes) else name.encode("ascii")
    assert len(b) <= size and b"\0" not in b, name
    return b.ljust(size, b"\0")


def records(im, names):
    """[(name index, real, Table 2's name, the items' name)], the fields as they are in the tables, for {name index: real
    name}; im: Entry 0 with the stock's tables. Every model with a real name has a row and an item."""
    import stage_main as sm
    tab2, n2 = im.u32(sm.TAB2_BASE_PTR), sm.pa._decode_thumb_movw(im.rd(sm.TAB2_CNT_INSN, 4))[1]
    rows, items = {}, {}
    for i in range(n2):
        ni = im.u32(tab2 + 44 * i)
        assert ni not in rows, f"Table 2 has model {ni} twice"
        rows[ni] = im.rd(tab2 + 44 * i + 4, 16)
    for idx in range(sm.pa.E0_BLIST_SLOTS):
        lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
        for k in range(lc if lp else 0):
            items.setdefault(im.u32(lp + 48 * k + 4), set()).add(im.rd(lp + 48 * k + 14, 26))
    out = []
    for ni, real in sorted(names.items()):
        assert 0 < len(real) <= 16 and real.isascii() and real.isprintable(), real
        assert ni in rows and len(items.get(ni, ())) == 1, f"model {ni}: no row, no item, or items of different names"
        item, = items[ni]
        assert item[25] == 0
        out.append((ni, field(real, 16), rows[ni], item))
    return out


def pack(recs):
    return b"".join(RECORD.pack(*r) for r in recs)


def branch(to):
    """`bl to` at SITE."""
    import title_row
    return title_row.bl(SITE, to)


def install(im, recs):
    """The module and its pack at HOME (checked to hold the stock's bytes first), and SITE's call. -> a log line."""
    code, syms = load()
    data = pack(recs)
    assert len(code) <= PACK - HOME and PACK + len(data) <= HOME_END, (len(code), len(data))
    assert syms["nm_head"] == HOME and struct.unpack_from("<4I", code) == (MAGIC, 0, 0, 0)
    if hashlib.md5(im.rd(HOME, HOME_END - HOME)).hexdigest() != HOME_MD5:
        raise SystemExit(f"model names: {HOME:#x}..{HOME_END:#x} no longer holds the stock bytes: something else in this "
                         "build is there")
    assert im.rd(SITE, 4) == branch(SETTINGS_INIT), f"{SITE:#x} is not the stock call: {im.rd(SITE, 4).hex()}"
    head = bytearray(code)
    struct.pack_into("<I", head, HEAD_COUNT, len(recs))
    im.wr(HOME, bytes(head) + bytes(PACK - HOME - len(head)) + data + bytes(HOME_END - PACK - len(data)))
    im.wr(SITE, branch(syms["nm_boot"]))
    return (f"model names: both sets of {len(recs)} models, {len(code)} B of code at {HOME:#x}, the names to "
            f"{PACK + len(data):#x} ({HOME_END - PACK - len(data)} B free); {SITE:#x} -> nm_boot")


def there(im):
    """The module is in this Entry 0."""
    return im.rd(HOME, 4) == struct.pack("<I", MAGIC)


def point_feat(im, table_va, table):
    """Tell the module where the identify reply's table (at table_va, its bytes `table`) says which set it is. Nothing in a
    build without the module. A later step that puts the table elsewhere calls it again."""
    if not there(im):
        return
    import unbound_info
    word = unbound_info.pack(FEAT_DEFAULT)
    assert table.count(word) == 1, "the identify reply's table does not say which names the build has"
    im.wr(HOME + HEAD_FEAT, struct.pack("<I", table_va + table.index(word) + 1))


if __name__ == "__main__":
    if sys.argv[1:] == ["--prebuild"]:
        code_, syms_ = compiled()
        with open(BIN, "wb") as f_:
            f_.write(code_)
        with open(MANIFEST, "w", newline="\n") as f_:
            json.dump({"md5": hashlib.md5(code_).hexdigest(), "symbols": {k: hex(v) for k, v in syms_.items()},
                       "inputs": inputs()}, f_, indent=1)
            f_.write("\n")
        print(f"m4/names.bin: {len(code_)} bytes")
    elif sys.argv[1:] == ["--check"]:
        sys.exit("m4/names.bin differs from a fresh compile" if compiled() != load() else None)
    else:
        sys.exit("usage: model_names.py --prebuild | --check")
