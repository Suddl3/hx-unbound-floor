"""The on-unit switch between Line 6's model names and the names list's (Global Settings > Unbound "Model Names";
docs/NAMES_TOGGLE.md). In the builds with a names list and the captures store (names_settings.wanted).

stage_main.rename writes the list's names (NAM_NAMES) into the image, as in every build with a names list. This module
adds, in the unused DSP-program copy at the start of segment 2 (BASE), what puts Line 6's back: m4/names_switch.s and a
record for each field the list changed, with its stock name. The boot calls it once, at SITE: the settings are loaded and
no screen has read a name yet. With the setting on Helix it writes every field's stock bytes; on Real Gear (the default)
it writes nothing. So a change takes effect at the next start, no name is ever copied from a half-written table, and
nothing runs after the boot.

The identify reply (unbound_info.py) follows it: its "real" in `feat` becomes HELIX_WORD while Line 6's names are shown,
so an editor that knows only "real" is right too. The boot finds the word through the info module's ui_tabp, as NAM Full's
build puts the table in its place after stage_main (stage_full.fn6c_apply); check() looks at the finished image.

usage: python names_switch.py --assemble [--update-symbols] | --check
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import names_settings  # noqa: E402
import patch_amp as pa  # noqa: E402
import settings  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "m4", "names_switch.s")
BIN = os.path.join(HERE, "m4", "names_switch.bin")
SYMS = os.path.join(HERE, "m4", "names_switch.json")
wanted, ENABLED = names_settings.wanted, names_settings.ENABLED
SETTING = names_settings.SETTINGS[0]

BASE, END = 0x28038000, 0x28040000      # its room: right after the title row's cards, up to the NAM block
REGION_MD5 = "6674dcc20534070dd31fa212dc425a22"      # the stock bytes there (part of the DSP program copy), 3.80.0
SITE, SITE_CALLS = 0x2809329A, 0x2810F230             # app_init2's call after the settings' init, and what it calls
STOCK = (
    (0x28093292, "bef045f8", "app_init2's call of the settings' init (bl 0x28151320)"),
    (0x28093296, "041e", "its result kept in r4 (subs r4, r0, #0)"),
    (SITE_CALLS, "7047", "the call SITE makes (bx lr)"),
)
REAL_WORD, HELIX_WORD = "real", "helx"  # `feat`'s word for the names shown (the same length: written in place)
TAB2_ROW, TAB2_NAME, TAB2_LEN = 44, 4, 16             # Table 2's row, its short name
ITEM, ITEM_NAME, ITEM_LEN = 48, 14, 26                # a browser list's item, its name
SYMBOLS = ("nm_boot", "nm_word", "nm_mask", "nm_helix", "nm_state", "nm_tabp", "nm_off", "nm_count", "nm_tab")


def fields(im, tables):
    """[(name index, the name field's address, its size)] of every Table 2 row and browser item of the image.
    tables: stage_main's (TAB2_BASE_PTR, TAB2_CNT_INSN, BLIST_PTR_TAB, BLIST_CNT_TAB)."""
    base_ptr, cnt_insn, ptrs, cnts = tables
    t2 = im.u32(base_ptr)
    out = [(im.u32(t2 + TAB2_ROW * i), t2 + TAB2_ROW * i + TAB2_NAME, TAB2_LEN)
           for i in range(pa._decode_thumb_movw(im.rd(cnt_insn, 4))[1])]
    for k in range(pa.E0_BLIST_SLOTS):
        lp, lc = im.u32(ptrs + 4 * k), im.u32(cnts + 4 * k)
        out += [(im.u32(lp + ITEM * i + 4), lp + ITEM * i + ITEM_NAME, ITEM_LEN) for i in range(lc if lp else 0)]
    return out


def names(im, tables):
    """{(name index, field size): its bytes}: the names an image has (stage_main takes them before the rename). A model
    has one name in Table 2 and one in every list it is in."""
    out = {}
    for ni, va, n in fields(im, tables):
        raw = im.rd(va, n)
        assert out.setdefault((ni, n), raw) == raw, f"model {ni} has two names in the lists"
    return out


def helix_word():
    """The setting's pack word as {its value's address, the mask, the masked word with Helix set} (settings.py: the value
    is min + (field ^ (default - min)), so the default is stored as 0)."""
    p = settings.registry(SETTING.key)
    assert p.width == 1 and SETTING.min == names_settings.HELIX == 0 and SETTING.default == 1
    return (settings.RECORDS + settings.RECORD * p.word + settings.VALUE, 0xF8000000 | 1 << p.lsb,
            settings.PACK_WORD | 1 << p.lsb)


def build(im, tables, stock, info_va, info_table):
    """The module's bytes for an image whose names are the list's: a record for each field that differs from `stock`
    (names(), before the rename). info_va: the info module's address; info_table: its table's bytes (the FN6c table
    starts as the base table: the same blocks and feat, so "real" is at the same place in both)."""
    import unbound_info
    code, syms = load()
    assert syms["nm_tab"] == len(code), "m4/names_switch.s: the records at the end"
    records, text, at = [], b"", {}
    for ni, va, n in fields(im, tables):
        raw = stock.get((ni, n))                       # (None: a model of ours)
        if raw is None or raw == im.rd(va, n):
            continue
        s = raw.split(b"\0")[0]
        assert raw == s.ljust(n, b"\0"), f"the name at {va:#x} has bytes after its end"
        if s not in at:
            at[s], text = len(text), text + s + b"\0"
        records.append(struct.pack("<IHH", va, at[s], n))
    word = unbound_info.pack(REAL_WORD)
    assert info_table.count(word) == 1, "the identify table does not say which names the build has, once"
    c = bytearray(code)
    for sym, value in zip(("nm_word", "nm_mask", "nm_helix", "nm_tabp", "nm_off", "nm_count"),
                          (*helix_word(), info_va + unbound_info.load(fn6c=True)[1]["ui_tabp"],
                           info_table.index(word) + 1, len(records))):
        struct.pack_into("<I", c, syms[sym], value)
    c += b"".join(records) + text
    assert len(c) <= END - BASE, f"the names switch is {len(c)} bytes; its room has {END - BASE}"
    return bytes(c), len(records), len(text)


def apply(im, tables, stock, info_va, info_table):
    """Check the stock bytes, then write the module and the call at SITE. -> (the module's bytes, a log line)."""
    import bridge_port
    for va, want, what in STOCK:
        got = im.rd(va, len(want) // 2).hex()
        assert got == want, f"{va:#x} ({what}) is not stock: {got}"
    assert im.rd(SITE, 4) == bridge_port.bl(SITE, SITE_CALLS), f"{SITE:#x} is not the stock bl {SITE_CALLS:#x}"
    got = hashlib.md5(im.rd(BASE, END - BASE)).hexdigest()
    assert got == REGION_MD5, f"the names switch's room is not the stock DSP-program copy (another module?): {got}"
    code, count, text = build(im, tables, stock, info_va, info_table)
    im.wr(BASE, code)
    im.wr(SITE, bridge_port.bl(SITE, BASE + load()[1]["nm_boot"]))
    return code, (f"names switch: {len(code)} B at {BASE:#x} (room to {END:#x}): {count} name fields' stock names "
                  f"({text} B of text); {SITE:#x} -> bl {BASE:#x}")


def verify(im, code):
    import bridge_port
    assert im.rd(BASE, len(code)) == code, "names switch module"
    assert im.rd(SITE, 4) == bridge_port.bl(SITE, BASE + load()[1]["nm_boot"]), "names switch call site"


def image_has(im):
    """Whether a built Entry 0 (an Image) has the switch."""
    import bridge_port
    return im.rd(SITE, 4) == bridge_port.bl(SITE, BASE + load()[1]["nm_boot"])


def word_at(im):
    """Where the boot looks for the identify reply's word: in the table the image's info module serves."""
    syms = load()[1]
    return im.u32(im.u32(BASE + syms["nm_tabp"])) + im.u32(BASE + syms["nm_off"])


def check(path):
    """A finished build (NAM Full's comes after stage_main): with the switch, the boot finds the identify reply's word. ->
    a log line, or None without the switch."""
    import stage_main
    data, _ = pa.load_l6ia_from_any(str(path))
    im = stage_main.Image(pa.get_entry_swapped(data, 0))
    if not image_has(im):
        return None
    assert im.rd(word_at(im) - 1, 5) == b"\xa4" + REAL_WORD.encode(), "the names switch does not find the identify reply's word"
    return f"names switch: the identify reply's word for the names is at {word_at(im):#x}"


def read(im):
    """[(address, the bytes Helix puts there)] of an image with the switch."""
    syms = load()[1]
    n = im.u32(BASE + syms["nm_count"])
    recs = [struct.unpack("<IHH", im.rd(BASE + syms["nm_tab"] + 8 * i, 8)) for i in range(n)]
    text = BASE + syms["nm_tab"] + 8 * n
    return [(va, im.rd(text + off, size).split(b"\0")[0].ljust(size, b"\0")) for va, off, size in recs]


def assemble(*, check=False, update_symbols=False):
    """Assemble in temporary files (as unbound_info.assemble); --check compares with the committed binary and map."""
    import zig_env
    with tempfile.TemporaryDirectory() as d:
        source, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
        with open(SRC, "rb") as f, open(source, "wb") as g:
            g.write(f.read())
        zig = [sys.executable, "-m", "ziglang"]
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", source, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        with open(obj, "rb") as f:
            b = f.read()
        with open(binary, "rb") as f:
            code = f.read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:                                   # SHT_SYMTAB
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                if name in SYMBOLS:
                    syms[name] = val & ~1
    syms = dict(sorted(syms.items()))
    assert sorted(SYMBOLS) == list(syms) and syms["nm_tab"] == len(code), (syms, len(code))
    expected = json.load(open(SYMS)) if os.path.isfile(SYMS) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled names-switch symbols differ from the committed map; review before --update-symbols.")
    if check:
        with open(BIN, "rb") as f:
            if f.read() != code:
                raise ValueError("Assembled names-switch bytes differ from the committed binary.")
    else:
        with open(BIN, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(SYMS, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"{len(code)} bytes; {syms}")
    else:
        print(__doc__)
