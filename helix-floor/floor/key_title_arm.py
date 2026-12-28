"""HGT1 (NAM_KEY_TITLE=1, docs/HGT_TEST1.md): the Sidechain/Key models' names as the owner asked on 2026-12-16
(HGS_TEST1.md): the picker (block menu) reads "Hard Gate" / "Hard Gate Stereo", as the stock picker plus Stereo;
the block title in the parameter section reads "Hard Gate Key" for both; the stereo model gets the stock stereo
icon right of the title. Entry 4's names, Table 2's short names and the preset ids stay as they are.

With both sets of model names (model_names.py) each block has a title for each set, and the code asks which is in place.

Picker: stage_sidechain.e0_rows writes Model.picker, 16 characters at most (list_name), into the folder items (item + 14) instead of Model.display.
The title code (0x280abe2c; r6 = the block's descriptor for the whole function, set once at its start: +1 preset
id (word), +12 category, +13 subcategory) reads that same field for its name (0x28148dd0 -> 0x28126cac), so:

T. TITLE_SITE 0x280ac1b4: the `bl 0x280cd30c` (title 2's text) of `mov r0, sb; bl 0x280cd30c; bl 0x280cd34c`
   (0x280ac676 / 67c / 6b0 / 7a2 branch to the mov, nothing to the bl) -> `bl CAVE_T`. CAVE_T: r0 = sb already (the
   name the title code read) or, for a Sidechain/Key preset id, its title ("Hard Gate Key"; NAM_KEY_NOISE: also
   "Noise Gate Key"; 64 bytes, NUL padded: 0x280cd30c copies up to 0x40); then on to 0x280cd30c, which returns to the
   title code. The two place calls after it (from 0x280ac1b8) are the title row's (title_row.py), which leaves a block
   that is not a NAM one as it is.
C. ICON_SITE 0x280ac1f0: `ldr r2, [pc, #0x160] ('Ster'); ldr r3, [sp, #0x64]; cmp r3, r2; beq.w 0x280ac52e`
   (10 bytes, word aligned; nothing branches into them) -> `ldr.w pc, [pc]; .word CAVE_C; nop`. Stock picks the
   stereo icon by the block's folder name ([sp+0x64]: "Stereo", then 0x280ac52e checks "eo" and category != 15);
   Hard Gate Key Stereo's folder is Sidechain/Key. CAVE_C: the stereo preset id -> 0x280ac54e (the stock stereo
   icon: picture 0x200 / 0x201, then the function's end); any other block -> the stock 4 instructions: r2 = 'Ster',
   r3 = [sp+0x64], then 0x280ac52e if equal, else 0x280ac1fa (which compares r3 with the next name).

Registers: T changes r0, r2, r3 and ip (with more than MAX_COMPARES blocks r1 too), which the stock call there loses too. C changes r1..r3 and the flags; on the stock paths
it leaves r2 and r3 as stock does (r1 was lost to the call before the site; r0, that call's result, is kept). No
stack. Both caves are position independent (stage_main.key_modules: seg2's Entry 2 copy, in reach of the bl).
"""
import struct

import excl_guard_arm as eg
import listen_table_arm as lt
import save_guard_arm as sg

TITLE_SITE, SET_TEXT = 0x280AC1B4, 0x280CD30C
ICON_SITE, ICON_LIT, STER_PATH, NOT_STER, STEREO_ICON = 0x280AC1F0, 0x280AC354, 0x280AC52E, 0x280AC1FA, 0x280AC54E
STOCK = {TITLE_SITE - 2: bytes.fromhex("4846" "21f0aaf8"),              # mov r0, sb; bl 0x280cd30c
         ICON_SITE: bytes.fromhex("584a" "199b" "9342" "00f09a81"),     # ldr r2, [pc, #0x160]; ldr r3, [sp, #0x64]; cmp r3, r2; beq.w 0x280ac52e
         ICON_LIT: b"Ster"}
STER = struct.unpack("<I", b"Ster")[0]
TEXT, TEXT_LEN = "Hard Gate Key", 64                                 # (titles: (preset id, title) pairs; a bare id = TEXT)
SB, IP, PC = 9, 12, 15
NAME_SP = 0x64                                                        # the folder name's first word
EQ = 0x0


def ldrw_pid(rt):
    """ldr.w rt, [r6, #1]: the block's preset id (as ir_title)."""
    return struct.pack("<HH", 0xF8D6, rt << 12 | 1)


def groups(titles):
    """[(title, [preset ids])] in the order the titles first come."""
    out = {}
    for x in titles:
        pid, text = (x, TEXT) if isinstance(x, int) else x[:2]
        out.setdefault(text, []).append(pid)
    assert all(0 < len(s) <= 25 for s in out) and len({p for ps in out.values() for p in ps}) == len(titles), titles
    return list(out.items())


def second(titles):
    """{preset id: its title with the second set of names}, or None: titles of (preset id, title, second title), in a build with
    both sets (model_names.py), whose code then goes by the set in place (NAMES_SET)."""
    n = sum(not isinstance(x, int) and len(x) == 3 for x in titles)
    assert n in (0, len(titles)) and all(0 < len(x[2]) <= 25 for x in titles[:n]), titles
    return {x[0]: x[2] for x in titles} if n else None


def ldr(rt, rn, off): assert off % 4 == 0 and off < 128; return sg._t16(0x6800 | off << 4 | rn << 3 | rt)      # ldr rt, [rn, #off]


# Up to 26 blocks (TBA1): a compare per preset id, as passed on the unit. More: their texts and branches are out of reach
# (1020 and 256 bytes), so the id is searched in a table of rows (preset id, the way from the row to its title).
# With both sets of names it is always the table, its rows with a second way, to the title of the second set.
MAX_COMPARES, ROW = 26, 8
NAMES_SET = 0x2802000C                                                # model_names.py's head: 1 while the second set is in place


def _find_title(a, grp, row=ROW):
    """r3 = the preset id -> r0 = its title, or the stock name (sb). Flags and r1, r2 lost."""
    n = sum(len(pids) for _, pids in grp)
    a.adr(1, "row0_0")
    a.raw(sg.movs(2, n))
    a.label("t_loop")
    a.raw(ldr(0, 1, 0)); a.raw(eg.cmp_reg(0, 3)); a.bcc(EQ, "t_found")
    a.raw(sg.addsi(1, row)); a.raw(lt.subsi(2, 1)); a.bcc(sg.Asm.NE, "t_loop")
    a.raw(sg.mov(0, SB)); a.bcc(EQ, "t_call")                            # (r2 = 0, and mov keeps the flags)
    a.label("t_found")
    a.raw(ldr(0, 1, 4))
    if row > ROW:
        a.ldr_lit(2, "names_set"); a.raw(ldr(2, 2, 0)); a.raw(sg.cmpi(2, 0)); a.bcc(EQ, "t_way")
        a.raw(ldr(0, 1, 8))
        a.label("t_way")
    a.raw(lt.add_reg(0, 1))


def _program(titles, icon_pids):
    a = lt.Asm()
    a.label("T")
    a.raw(ldrw_pid(3))
    grp = groups(titles)
    two = second(titles)
    table = len(titles) > MAX_COMPARES or two is not None
    row = ROW + 4 * (two is not None)
    if table:
        _find_title(a, grp, row)
        a.label("t_call")
    elif len(grp) == 1:
        for p in grp[0][1]:
            a.raw(sg.movw(2, p)); a.raw(eg.cmp_reg(3, 2)); a.bcc(EQ, "t_ours")
        a.ldr_lit(PC, "set_text")                                        # the stock name (r0), the stock return (lr)
        a.label("t_ours")
        a.adr(0, "text0_0")
    else:
        for j, (_, pids) in enumerate(grp):
            a.adr(0, f"text{j}_0")
            for p in pids:
                a.raw(sg.movw(2, p)); a.raw(eg.cmp_reg(3, 2)); a.bcc(EQ, "t_set")
        a.raw(sg.mov(0, SB))                                             # the stock name again
        a.label("t_set")
    a.ldr_lit(PC, "set_text")
    if icon_pids:
        a.label("C")
        a.raw(ldrw_pid(2))
        for p in icon_pids:
            a.raw(sg.movw(1, p)); a.raw(eg.cmp_reg(2, 1)); a.bcc(EQ, "c_icon")
        a.ldr_lit(2, "ster"); a.raw(eg.ldr_sp(3, NAME_SP)); a.raw(eg.cmp_reg(3, 2)); a.bcc(EQ, "c_ster")
        a.ldr_lit(PC, "not_ster")
        a.label("c_ster")
        a.ldr_lit(PC, "ster_path")
        a.label("c_icon")
        a.ldr_lit(PC, "stereo_icon")
    a.word("set_text", SET_TEXT | 1)
    if two is not None:
        a.word("names_set", NAMES_SET)
    if icon_pids:
        for name, va in (("not_ster", NOT_STER), ("ster_path", STER_PATH), ("stereo_icon", STEREO_ICON)):
            a.word(name, va | 1)
        a.word("ster", STER)
    if table:                                                            # (the texts follow the rows: words, no gaps)
        rows = [(p, j) for j, (_, pids) in enumerate(grp) for p in pids]
        texts = list(dict.fromkeys([s for s, _ in grp] + list((two or {}).values())))
        for k, (p, j) in enumerate(rows):
            a.word(f"row{k}_0", p)
            a.word(f"row{k}_1", row * (len(rows) - k) + TEXT_LEN * j)
            if two:
                a.word(f"row{k}_2", row * (len(rows) - k) + TEXT_LEN * texts.index(two[p]))
        grp = [(s, None) for s in texts]
    for j, (s, _) in enumerate(grp):
        text = s.encode("latin1").ljust(TEXT_LEN, b"\0")
        for k in range(0, TEXT_LEN, 4):
            a.word(f"text{j}_{k}", struct.unpack("<I", text[k:k + 4])[0])
    return a


def _labels(a, base=0):
    labels, pc = {}, base
    for it in a.items:
        if it[0] == "label": labels[it[1]] = pc
        if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
        pc += a._size(it, pc)
    return labels


def build(titles, icon_pids=()):
    """-> (code, offset of CAVE_T, offset of CAVE_C or None) for a word-aligned base (position independent)."""
    assert titles and set(icon_pids) <= {p for _, ps in groups(titles) for p in ps}
    a = _program(titles, icon_pids)
    lab = _labels(a)
    return a.assemble(0), lab["T"], lab.get("C")


def bl(at, to):
    """bl `to` at `at` (Thumb-2, +-16 MB)."""
    off = (to & ~1) - (at + 4)
    assert -(1 << 24) <= off < 1 << 24 and not off & 1, f"{to:#x} is out of reach of {at:#x}"
    s, i1, i2 = off >> 24 & 1, off >> 23 & 1, off >> 22 & 1
    return struct.pack("<HH", 0xF000 | s << 10 | off >> 12 & 0x3FF,
                       0xD000 | (1 - (i1 ^ s)) << 13 | (1 - (i2 ^ s)) << 11 | off >> 1 & 0x7FF)


def site_patches(cave_t, cave_c=None):
    # (ICON_SITE: 10 bytes, as the stock instructions it replaces)
    p = {TITLE_SITE: bl(TITLE_SITE, cave_t)}
    if cave_c is not None:
        assert ICON_SITE % 4 == 0, "a literal-jump site must be word aligned"
        p[ICON_SITE] = struct.pack("<HHIH", 0xF8DF, 0xF000, cave_c | 1, 0xBF00)      # ldr.w pc, [pc]; .word; nop
    return p


def apply(im, put, log, titles, icon_pids=()):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"title site {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    code, ot, oc = build(titles, icon_pids)
    va = put(code)
    assert va % 4 == 0 and _program(titles, icon_pids).assemble(va) == code          # position independent
    patches = site_patches(va + ot, None if oc is None else va + oc)
    for site, b in patches.items():
        assert len(b) == (4 if site == TITLE_SITE else len(STOCK[site]))
        im.wr(site, b)
    log.append(f"Key title (hooks T + C): {len(code)} B at {va:#x}; title {TITLE_SITE:#x} -> {va + ot:#x} "
               f"({', '.join(f'{s!r} for preset ids {ps}' for s, ps in groups(titles))})" +
               (f", with the second set of names {', '.join(f'{s!r} for {p}' for p, s in second(titles).items() if s != dict(x[:2] for x in titles)[p])}"
                if second(titles) else "") +
               (f", stereo icon {ICON_SITE:#x} -> {va + oc:#x} (preset ids {list(icon_pids)} -> {STEREO_ICON:#x})"
                if oc is not None else ""))
    return va, ot, oc, tuple(titles), tuple(icon_pids)


def verify(im, va, ot, oc, titles, icon_pids):
    code = build(titles, icon_pids)[0]
    assert im.rd(va, len(code)) == code, "key title code"
    for site, b in site_patches(va + ot, None if oc is None else va + oc).items():
        assert im.rd(site, len(b)) == b, f"key title site {site:#x}"
