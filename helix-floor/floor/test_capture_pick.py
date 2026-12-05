"""Emulator test of m4/capture_pick.bin (NAM_CAPTURE_PICK=1): the Floor picks a NAM capture's picture by itself, from the
capture slot's name, with the rules area auto/capture_rules.py writes; the editor's link wins while it was made for the
capture in the slot. Checked against capture_rules.pick / slot_picture (the same algorithm in Python) on hand-made and
generated names, then through m4/focus_emmc.bin with the two lookups patched (fe_img draws the picked picture; fe_hook's
lookup gives the picked icon).

The keywords here are made up. With HX_EDIT_UNBOUND set to an HX Edit Unbound checkout, the editor's own rules
(src/nam_capture_icons/icons.json) are checked too, and the firmware's pick against the editor's capture_icons.pick
wherever a keyword matches."""
import json
import os
import random
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R6,
                               UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_LR, UC_ARM_REG_SP)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
import capture_pick  # noqa: E402
import capture_rules as cr  # noqa: E402
import focus_emmc  # noqa: E402

CODE = open(capture_pick.BIN, "rb").read()
CP = capture_pick.VA
FE_VA = focus_emmc.VA
FE = capture_pick.patched(open(focus_emmc.BIN, "rb").read(), FE_VA)
IRNAME, IRSTEP = 0x2818F8C8, 112
HDR, TBL, PCACHE, TXT = 0x29900000, 0x29A00000, 0x29906000, 0x29906400
STORE, FB = 0x400000, 0x285A3F50
READ, MEMSET = 0x1000504C, 0x28155F34
STUBS = {0x281043E8: "sel", 0x28114A1C: "obj", 0x28148CCC: "desc", 0x2813AAB8: "param", READ: "read", MEMSET: "memset"}
LOOK_A = (0x29F60000, 0x29FA0000)
DONE = 0x20000100
MODEL_PIC = 0x77                                        # (no picture of the store: told apart from any pick)

RULES = {"icons": [
    {"id": "brit_head", "group": "amp", "keywords": ["zorbax", "kwint 50", "kw50", "1987", "super lead", "brit", "zx.2+"]},
    {"id": "black_combo", "group": "rig", "keywords": ["velvet verb", "velvet", "twinkle", "blackface"]},
    {"id": "closed_cab", "group": "cab", "keywords": ["4x12", "v30", "greenback", "cab"]},
    {"id": "green_pedal", "group": "pedal", "keywords": ["ts808", "tube shouter", "ts9", "808", "green"]},
    {"id": "ac_combo", "group": "rig", "keywords": ["vex30", "vex15", "vexo", "top boost"]},
    {"id": "big_head", "group": "amp", "keywords": ["rectangle", "recto", "mark iv", "5150", "hotrod"]},
    {"id": "fuzz_pedal", "group": "pedal", "keywords": ["fuzz", "big fluff", "fluff"]},
    {"id": "not_on_floor", "group": "amp", "keywords": ["phantom"]},
], "weak": ["green", "cab", "fuzz", "boost", "brit"],
    "generic": {"amp": ["gen_amp"], "other": ["gen_1", "gen_2", "gen_3"]}}
IDENTS = sorted(["brit_head", "black_combo", "closed_cab", "green_pedal", "ac_combo", "big_head", "fuzz_pedal",
                 "gen_1", "gen_2", "gen_3", "gen_amp"])
PIC0, ICON0 = 3, 40                                       # choice k: picture PIC0 + k, icon ICON0 + k
CHOICES = [(ident, PIC0 + k, ICON0 + k) for k, ident in enumerate(IDENTS)]
S, N, NAM_PID = 20, 10, 9                                 # Focus View pictures of 20 px; preset ids 0..9; 9 is the NAM block
SPP = (S * S * 2 + 511) // 512
NPIC = PIC0 + len(IDENTS)


def header(nam_tab):
    mp = [0xFFFF] * N
    mp[NAM_PID] = 0                                       # the NAM model's own picture: 0
    hdr = b"HXPC" + struct.pack("<HH", 1, NPIC) + bytes(8) + struct.pack("<HHI", S, N, STORE + 12) + struct.pack(f"<{N}H", *mp)
    hdr += bytes(1784 - len(hdr)) + struct.pack("<H", NAM_PID + 1) + bytes(6) + struct.pack("<128H", *nam_tab)
    return hdr + bytes(12 * 512 - len(hdr))


def machine(area=None, nam_tab=None):
    """-> (pick(slot, name, link, column) via cp_img / cp_icon, fe(slot) via fe_img, icon_site(slot, link), st)."""
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for b, s in ((0x10000000, 0x100000), (0x28000000, 0x2000000), (0x20000000, 0x10000)):
        mu.mem_map(b, s)
    mu.mem_write(CP, CODE)
    mu.mem_write(FE_VA, FE)
    for a in STUBS:
        mu.mem_write(a, b"\x70\x47")
    mu.mem_write(DONE, b"\x70\x47")
    mu.mem_write(0x29900000, b"\xaa" * 0x20000)          # free SDRAM holds the boot's test pattern, not zeros
    nam_tab = nam_tab or [0xFFFF] * 128
    emmc = {}
    hdr = header(nam_tab)
    for j in range(12):
        emmc[STORE + j] = hdr[512 * j:512 * (j + 1)]
    for k in range(NPIC):                                 # picture k: row r is bytes [k + 1, 0x40 + r]
        pic = b"".join(bytes([k + 1, 0x40 + r]) * S for r in range(S))
        pic += bytes(SPP * 512 - len(pic))
        for j in range(SPP):
            emmc[STORE + 12 + k * SPP + j] = pic[512 * j:512 * (j + 1)]
    if area is not None:
        for j in range(len(area) // 512):
            emmc[cr.SECTOR + j] = area[512 * j:512 * (j + 1)]
    st = {"reads": [], "slot": 0, "pid": NAM_PID, "mu": mu, "emmc": emmc}

    def hook(mu, addr, size, _):
        name = STUBS[addr]
        assert mu.reg_read(UC_ARM_REG_SP) % 8 == 0, name   # the firmware's calls are made 8-byte aligned
        if name == "read":
            buf, sec, cnt = (mu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            st["reads"].append((sec, cnt))
            mu.mem_write(buf, b"".join(emmc.get(sec + j, bytes(512)) for j in range(cnt)))
            mu.reg_write(UC_ARM_REG_R0, 0)
        elif name == "memset":
            d, v, n = (mu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            mu.mem_write(d, bytes([v & 0xFF]) * n)
        elif name == "sel":
            mu.reg_write(UC_ARM_REG_R0, 7)
        elif name == "obj":
            mu.reg_write(UC_ARM_REG_R0, 0x20004000)
        elif name == "desc":
            pid = st["pid"]
            mu.mem_write(mu.reg_read(UC_ARM_REG_R2), struct.pack("<I", (pid << 8) & 0xFFFFFFFF) + bytes([pid >> 24]))
            mu.reg_write(UC_ARM_REG_R0, 0)
        elif name == "param":
            mu.mem_write(mu.reg_read(UC_ARM_REG_R3), struct.pack("<I", st["slot"] << 8) + bytes(8))
    for a in STUBS:
        mu.hook_add(UC_HOOK_CODE, hook, begin=a, end=a)

    # (no memory write hook: unicorn 2 then mis-runs a conditional store in an IT block, fe_img's `strheq` and the
    # instruction after it. Look A's RAM and the texts are compared before and after instead.)
    mu.mem_write(LOOK_A[0], b"Z" * (LOOK_A[1] - LOOK_A[0]))

    def look_a_kept():
        return bytes(mu.mem_read(LOOK_A[0], LOOK_A[1] - LOOK_A[0])) == b"Z" * (LOOK_A[1] - LOOK_A[0])

    def matched(run):
        """run() and whether it rebuilt the name's texts (that is, matched the name against the rows)."""
        mu.mem_write(TXT, b"\xee" * 256)
        out = run()
        return out, bytes(mu.mem_read(TXT, 256)) != b"\xee" * 256
    st.update(look_a_kept=look_a_kept, matched=matched)

    def name_in(slot, name):
        raw = name if isinstance(name, bytes) else name.encode("utf-8")
        mu.mem_write(IRNAME + IRSTEP * (slot - 1), raw + b"\0")

    def pick(slot, name, link=0xFFFF, column=0):
        name_in(slot, name)
        if column == 0:
            mu.mem_write(HDR + 1792 + 2 * (slot - 1), struct.pack("<H", link))
            mu.mem_write(HDR + 6, struct.pack("<H", NPIC))
            mu.reg_write(UC_ARM_REG_R9, MODEL_PIC)
        else:
            mu.mem_write(TBL + 1920 + 2 * (slot - 1), struct.pack("<H", link))
            mu.reg_write(UC_ARM_REG_R6, TBL)
            mu.reg_write(UC_ARM_REG_R10, 0x1234)
        for r in (UC_ARM_REG_R4, ):
            mu.reg_write(r, 0x5A5A5A5A)
        mu.reg_write(UC_ARM_REG_R0, slot - 1)
        mu.reg_write(UC_ARM_REG_SP, 0x20008000)
        mu.reg_write(UC_ARM_REG_LR, DONE | 1)
        mu.emu_start((CP + (capture_pick.IMG if column == 0 else capture_pick.ICON)) | 1, DONE)
        assert mu.reg_read(UC_ARM_REG_R4) == 0x5A5A5A5A and mu.reg_read(UC_ARM_REG_SP) == 0x20008000
        if column == 0:
            got = mu.reg_read(UC_ARM_REG_R9)
            return 0xFFFF if got == MODEL_PIC else got
        return mu.reg_read(UC_ARM_REG_R10)

    def fe(slot, name):
        """fe_img (Focus View) with the NAM block selected on capture slot `slot` named `name`: the frame."""
        name_in(slot, name)
        st["slot"] = slot
        mu.mem_write(FB, bytes(800 * 480 * 2))
        mu.reg_write(UC_ARM_REG_R4, FB)
        mu.reg_write(UC_ARM_REG_SP, 0x20008000)
        mu.reg_write(UC_ARM_REG_LR, DONE | 1)
        mu.emu_start((FE_VA + focus_emmc.IMG) | 1, DONE)
        return bytes(mu.mem_read(FB, 800 * 480 * 2))

    def icon_site(slot, name, link=0xFFFF):
        """fe_hook's patched lookup, run from the site to its `b fh_pic`: r10."""
        name_in(slot, name)
        _, site = capture_pick.sites(open(focus_emmc.BIN, "rb").read())
        mu.mem_write(TBL + 1920 + 2 * (slot - 1), struct.pack("<H", link))
        mu.reg_write(UC_ARM_REG_R0, slot - 1)
        mu.reg_write(UC_ARM_REG_R6, TBL)
        mu.reg_write(UC_ARM_REG_SP, 0x20008000)
        mu.emu_start((FE_VA + site) | 1, FE_VA + site + 8)
        return mu.reg_read(UC_ARM_REG_R10)
    return pick, fe, icon_site, st


def drawn(fb, k):
    top = 196 - S // 2
    return all(fb[((top + r) * 800 + 400 - S // 2) * 2:][:2 * S] == bytes([k + 1, 0x40 + r]) * S for r in range(S))


def names(keywords, n, seed=7):
    """Hand-made names, then generated ones: keywords in any case, camel case, glued to digits and letters, between
    separators, with noise words; every byte value now and then."""
    out = ["Zorbax 50 Crunch", "ZORBAX", "zorbaxx", "xzorbax", "Kwint_50 lead", "kwint 500", "KW50", "kw500", "kw50a",
           "VelvetVerb clean", "velvet verb", "Velvet-Verb", "MyVelvetVerb", "Twinkle 4x12 V30", "4x12 IR", "4x12a",
           "4x123 cab", "Greenback cab IR", "cabinet sim", "TS808 into recto", "ts-808", "808", "1808", "ts9DX",
           "Vex30 Top Boost", "vex30.2", "Mark IV lead", "markiv", "Hotrod 5150", "Big Fluff", "fuzzface", "phantom",
           "", "x", "...", "Rectangle+", "zx.2+", "ZX.2+ boosted", "brit", "Brit cab", "BRITcab", "super  lead",
           "Super_Lead_1987", "SuperLead", "superlead", "a" * 63, "Zorbax" + "x" * 70, "émile zorbax", "Ünicode 808",
           "green green green", "IR", "irs", "IRS 4x12", "speaker", "impulse fuzz", "TSc808", "tweedish", "hello world"]
    rnd = random.Random(seed)
    seps = [" ", "_", "-", ".", "+", "", "  ", "/", "(", ")", "#", "~"]
    noise = ["clean", "crunch", "Lead", "edge", "dimed", "SM57", "r121", "v2", "Final", "x", "2", "pt", "Cab", "IR", "4x12"]
    for _ in range(n):
        parts = [rnd.choice(keywords + noise) for _ in range(rnd.randint(1, 4))]
        name = ""
        for p in parts:
            p = rnd.choice([p, p.upper(), p.title(), p.replace(" ", ""), p.title().replace(" ", "")])
            name += p + rnd.choice(seps)
        if rnd.random() < 0.1:
            name = bytes(rnd.randrange(1, 256) for _ in range(rnd.randint(1, 70)))
        out.append(name)
    return out


def check(pick, area, cases, columns=(0, 1)):
    a = cr.parse(area)
    bad = []
    for k, name in enumerate(cases):
        slot = 1 + k % 128
        for column in columns:
            want = cr.slot_picture(a, slot, name, 0xFFFF, column)
            got = pick(slot, name, 0xFFFF, column)
            if got != want:
                bad.append((name, column, got, want))
    assert not bad, bad[:10]


def main():
    area = cr.build([RULES], CHOICES, {})
    a = cr.parse(area)
    kws = [kw for icon in RULES["icons"] for kw in icon["keywords"]]
    # the Python mirror's picks for the hand-made cases (the algorithm as designed)
    want = {"Zorbax 50 Crunch": "brit_head", "zorbaxx": None, "Kwint_50 lead": "brit_head", "kwint 500": None,
            "kw500": None, "kw50a": "brit_head", "VelvetVerb clean": "black_combo", "Velvet-Verb": "black_combo",
            "MyVelvetVerb": "black_combo", "Twinkle 4x12 V30": "closed_cab", "4x12 IR": "closed_cab",
            "Greenback cab IR": "closed_cab", "TS808 into recto": "green_pedal", "ts-808": "green_pedal", "1808": None,
            "ts9DX": "green_pedal", "Vex30 Top Boost": "ac_combo", "Mark IV lead": "big_head", "Hotrod 5150": "big_head",
            "Big Fluff": "fuzz_pedal", "fuzzface": None, "zx.2+": "brit_head", "Super_Lead_1987": "brit_head",
            "SuperLead": "brit_head", "superlead": None, "Brit cab": "closed_cab", "green green green": "green_pedal"}
    for name, ident in want.items():
        k = cr.pick(a, name)
        got = IDENTS[k] if k is not None else None
        if ident is None:
            assert got is None or got.startswith("gen_"), (name, got)
        else:
            assert got == ident, (name, got, ident)
    assert cr.pick(a, "") is None and cr.pick(a, "phantom") in [IDENTS.index(g) for g in ("gen_1", "gen_2", "gen_3")]
    print("capture_rules: picks of the made-up rules as designed (keywords, tails, camel case, weak words, cab cue): OK")

    pick, fe, icon_site, st = machine(area)
    cases = names(kws, 1500)
    check(pick, area, cases)
    assert st["reads"] == [(cr.SECTOR, cr.SECTORS)], st["reads"][:3]             # the area is read once
    assert st["look_a_kept"](), "a write into Look A's RAM"
    print(f"capture_pick: the firmware picks as capture_rules.slot_picture on {len(cases)} names, both columns: OK")

    # the cache: the same name again is not matched again (its texts are not rebuilt); a new name in the slot is
    m = st["matched"]
    assert m(lambda: pick(5, "Zorbax lead")) == (PIC0 + IDENTS.index("brit_head"), True)
    assert m(lambda: pick(5, "Zorbax lead")) == (PIC0 + IDENTS.index("brit_head"), False)
    assert m(lambda: pick(5, "Zorbax lead", column=1)) == (ICON0 + IDENTS.index("brit_head"), False)
    assert m(lambda: pick(5, "Velvet Verb")) == (PIC0 + IDENTS.index("black_combo"), True)
    print("capture_pick: a slot's pick is kept until its name changes: OK")

    # links and guards: a link made without a name (guard 0) always wins; one made for a name wins while that name is in
    # the slot, and the slot's own name picks otherwise; an empty slot with a stale link shows nothing
    guards = {3: cr.name_hash("Zorbax lead"), 4: cr.name_hash("Velvet Verb")}
    area_g = cr.build([RULES], CHOICES, guards)
    pick, fe, icon_site, st = machine(area_g)
    zx, vv = PIC0 + IDENTS.index("brit_head"), PIC0 + IDENTS.index("black_combo")
    assert pick(2, "Velvet Verb", link=1) == 1                                   # guard 0: the link
    assert pick(3, "Zorbax lead", link=1) == 1                                   # the capture it was made for
    assert pick(3, "Velvet Verb", link=1) == vv                                  # another capture in the slot: its own pick
    assert pick(3, "", link=1) == 0xFFFF                                         # an empty slot: none
    assert pick(4, "Velvet Verb", link=2, column=1) == 2 and pick(4, "Zorbax", link=2, column=1) == zx - PIC0 + ICON0
    assert pick(9, "", link=0xFFFF) == 0xFFFF                                    # no link, no name: the model's own
    assert pick(9, "Zorbax", link=NPIC + 5) == 0xFFFF                            # a link past the store: the model's own
    for slot, name, link in ((2, "x", 1), (3, "Zorbax lead", 1), (3, "Velvet Verb", 1), (3, "", 1), (4, "Zorbax", 2)):
        assert pick(slot, name, link) == cr.slot_picture(cr.parse(area_g), slot, name, link, 0)
    print("capture_pick: links win for their own capture (guards), the name picks otherwise: OK")

    # no rules area, or one the firmware does not trust: the links only, as before (and it is not read again)
    bad = bytearray(area)
    for patch in ((0, b"HXCX"), (4, struct.pack("<H", 2)), (6, struct.pack("<H", 65)), (8, struct.pack("<H", 1025)),
                  (10, struct.pack("<H", 257))):
        b = bytearray(area)
        b[patch[0]:patch[0] + len(patch[1])] = patch[1]
        for ar in (None, bytes(b)):
            pick, fe, icon_site, st = machine(ar)
            assert pick(1, "Zorbax", link=2) == 2 and pick(1, "Zorbax") == 0xFFFF and pick(1, "Zorbax", column=1) == 0xFFFF
            assert st["reads"] == [(cr.SECTOR, cr.SECTORS)]
            assert cr.parse(ar) is None and cr.slot_picture(ar, 1, "Zorbax", 2) == 2
    # rows that run past the area or are shorter than their keyword end the rows; the rest still picks
    b = bytearray(area)
    first = cr.CHOICES + 4 * a["P"] + 2 * a["G"]
    b[first + 1] = 200                                                          # the first cue row claims a 200-byte keyword
    pick, fe, icon_site, st = machine(bytes(b))
    for name in ("Zorbax", "IR", "x"):
        assert pick(1, name) == cr.slot_picture(bytes(b), 1, name, 0xFFFF)
    print("capture_pick: no area, a bad header or bad rows: links only, as before: OK")

    # through Focus View: m4/focus_emmc.bin with its lookups patched to call the module
    pick, fe, icon_site, st = machine(area, nam_tab=[0xFFFF] * 2 + [1] + [0xFFFF] * 125)
    assert drawn(fe(1, "Hotrod clean"), PIC0 + IDENTS.index("big_head"))       # no link: the name's pick
    assert drawn(fe(3, "Hotrod clean"), 1)                                      # slot 3's link (guard 0): picture 1
    assert drawn(fe(2, ""), 0)                                                  # an empty slot: the NAM model's own picture
    assert drawn(fe(1, "Velvet"), PIC0 + IDENTS.index("black_combo"))           # the slot's capture changed: the next paint
    assert icon_site(1, "Hotrod") == ICON0 + IDENTS.index("big_head") and icon_site(1, "Hotrod", link=9) == 9
    assert icon_site(1, "") == 0xFFFF
    assert st["look_a_kept"]()
    print("capture_pick: through focus_emmc's patched fe_img and fe_hook lookups: OK")

    # the patches change only the two lookups; everything Look A finds in the module stays where it was
    fe0 = open(focus_emmc.BIN, "rb").read()
    diff = [k for k in range(len(fe0)) if fe0[k] != FE[k]]
    img, icon = capture_pick.sites(fe0)
    assert diff and all(img <= k < img + 16 or icon <= k < icon + 8 for k in diff) and len(FE) == len(fe0)

    editor = os.environ.get("HX_EDIT_UNBOUND")
    if editor and os.path.isfile(os.path.join(editor, "src", "nam_capture_icons", "icons.json")):
        sys.path.insert(0, os.path.join(editor, "src"))
        import capture_icons
        rules = json.load(open(os.path.join(editor, "src", "nam_capture_icons", "icons.json"), encoding="utf-8"))
        ids = sorted({i["id"] for i in rules["icons"]} | set(rules["generic"]["other"]))
        earea = cr.build([rules], [(i, k % NPIC, k) for k, i in enumerate(ids)], {})     # (pictures in the stand-in store)
        ea = cr.parse(earea)
        ekws = [kw for i in rules["icons"] for kw in i["keywords"]]
        cases = [c for c in names(ekws, 3000, seed=11) if isinstance(c, str) and c.isascii()]
        differ = []
        for name in cases:
            compiled = capture_icons.rules()[0]
            texts = (capture_icons._words(name), capture_icons._words(name, camel=False))
            if not any(p.search(t) for _, _, _, p, _ in compiled for t in texts):
                continue                                                          # no keyword: generic, by another hash
            k = cr.pick(ea, name)
            if ids[k] != capture_icons.pick(name):
                differ.append((name, ids[k], capture_icons.pick(name)))
        assert not differ, differ[:10]
        pick, fe, icon_site, st = machine(earea)
        check(pick, earea, cases[:800], columns=(0,))
        print(f"capture_pick: the editor's rules ({len(ea['rows'])} rows): the editor's picks on {len(cases)} names; firmware = mirror: OK")


if __name__ == "__main__":
    main()
