"""NAM amp list on the Floor (env NAM_AMP_LIST=1; on in every --mix with NAM Full and Look A, build_floor2.nam_features).

After the store's name cache is ready, the Amp > NAM folder shows one entry per store number that holds a healthy
capture, with the capture's name, then the block types as they are today (NAM A2 Lite, NAM A2 Full, NAM
Pedal, NAM Lite 16, NAM Lite 14). The captures go by group, then by number. The groups come from the kind table, the
icon store header's 128 bytes at 2176 (KIND_TAB; one a store number: 0 not known, 1 amp, 2 amp + cab, 3 pedal, 4
other; above 4 counts as 0), read once from the card before the first fill (al_kinds, KBUF): amps, amps with cab,
pedals (a NAM Pedal file of kind 0 too), other (4 and 0). Without a table (no icon store, the NAM marker 0, a failed
read, the card busy for KBOUND ticks) or with every byte 0: the Lite captures, then the Pedal captures, as before.
Each entry of ours carries its group at +0x27 (KIND_AT, the name field's last byte; 0 without a table), which Look
A's NAM tabs read (Amps, Amp+Cab, Pedals, Other; without: Amps, Pedals, Blocks), and the versions its number holds at
+0x26 (VERS_AT). Picking an entry inserts the first of them that the firmware takes there, in the order A2 Full 383, A2
Lite 380, Lite 16 516, Lite 14 572, Pedal 768, and sets the Model to the entry's store number: a capture with a Full
plays as the Full where that fits (path 1, path 2 empty, Preset Spillover off), else as its next version. Picking
the capture a block plays already leaves the block as it is. The entry's own block type is the smallest of its versions;
where that does not fit, the availability pass asks once more for the Full (al_fits), so an entry is greyed only when none
fits. With no capture the folder
is as before.

With the Version knob and the Auto marks (--metro: the metronome's module, metro_preset.c) two settings of
version_knob_settings.py count here. "NAM List / Largest" (never below "Auto NAM / Largest"; Pedals always): a number with
larger versions only is not listed; a change of a setting writes the list again on the home screen. A pick for an empty
place, a block of another kind or a NAM block on Auto takes the largest version "Auto NAM / Largest" allows that fits and
puts the block on Auto; where none of those does, the largest the list's setting allows, fixed. A NAM block that is fixed
keeps its version where the number has it, else takes the largest the list's setting allows that fits (a Pedal only with
no Lite among them), and stays fixed. An entry is
greyed by the same rule for the selected block. Without them (--metro 0) nothing of this.
 Look A shows each entry's picture by its store number, or its type's drawing
(look_panel.c card_picture) when the store has none for it.

m4/amp_list.s (position independent, its bytes and symbols checked in like knob_lock's) holds the code. Patches:
- the boot stub's last init word (stage_full's: afb_init, or nc_init) -> al_init, which registers the UI tick
  listener that writes the list once, then calls that init;
- the assign stub's word 0x28148a88 (the IR filter's tramp; a stock stub gets the tramp) -> al_assign;
- the favorites' two calls of the block's name (FAVNAME_SITES) -> al_favname: a favorite made of a NAM block is named
  as its capture, by the block type's name with no capture at its Model; the footswitches' labels in Pedal Edit mode
  (LABEL_SITE) the same;
- the joystick wheel's calls (CALL_SITES: the next and the previous model, their search for the block's place) ->
  al_next, al_prev, al_search, and the assign stub it uses (0x28148a8c) -> al_jassign: the wheel steps through the
  captures one by one and sets each one's number. The block description (0x28148ccc) -> al_desc, which answers
  Browsing's calls, the wheel's and, on the stock's screens, the opening model list's with the capture at the block's Model, one the block plays (ir_filter.KTAB: an A2
  Lite also Lite 16 and Lite 14 captures, a Lite 16 also Lite 14 ones, whose entries have their own preset ids: for
  the wheel; Browsing is told the block type's entry then, as Look A's list opens);
- with Look A: a 32-byte SDRAM part AL_VENEER in Look A's reset copy (four `ldr.w pc` veneers), and in Look A's far
  part: the two calls of stored_picture (model grid, picture_of_name) -> al_pic_r4 / al_pic_r3; row_name's first
  word -> a branch to al_row (a row of ours: its 25-character name and its number's picture); the preview's
  `add.w r0, r4, #0xe` (an item's name) -> a call of al_pname (ours: the 25-character name).
The items carry the name cut to 16 (the stock copies a row's name with strncpy(17) and no NUL: a longer name runs
into the stack, "FNDR BFDRI VB Cle???Amp" on a Floor); NAMES (133 x 26 B) the name cut to 25, for Look A.
Every stock byte the module relies on is asserted first (STOCK); the module goes into the tables' hole's zeros, right
below the lowest module at its top; the list (ITEMS, 133 x 48 B) and NAMES go to fixed places in the NAM block
(BLOCK, segment 2's unused DSP-program copy below Browsing), zeroed by the build. (Before: all three in the hole, with
1 KB kept free for knob_lock.py's parked lock, which is in no branch.) A build without NAM_AMP_LIST=1 is byte for byte as before.

    python amp_list.py --assemble [--update-symbols]   write m4/amp_list.bin and m4/amp_list.json
    python amp_list.py --check                         verify them without changing them
    python amp_list.py --l6ia IN.l6ia OUT.l6ia [--metro ADDRESS]    the patch step on a built image
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SRC = os.path.join(HERE, "m4", "amp_list.s")
BIN = os.path.join(HERE, "m4", "amp_list.bin")
SYMS = os.path.join(HERE, "m4", "amp_list.json")
SYMBOLS = ("al_init", "al_tick", "al_fill", "al_kinds", "al_assign", "al_stock_assign", "al_pic_r4", "al_pic_r3", "al_pic",
           "al_cutlen", "al_putname", "al_rowitem", "al_row", "al_pname",
           "al_fillnow", "al_desc", "al_model", "al_find", "al_plain", "al_favname", "al_fits",
           "al_next", "al_prev", "al_here", "al_search", "al_jassign", "al_stock_jassign", "al_byhand", "al_desc_rest",
           "al_again", "al_key", "al_field", "al_bit", "al_wants", "al_lname", "al_cap", "al_trim", "al_pids", "al_syms", "al_data", "al_end")
CODE_SYMBOLS = 34                       # the first 34: code (Thumb, even offsets)
D = dict(ITEMS=0, ANCHOR=4, NTYPES=8, OLDINIT=12, OLDASSIGN=16, SPIC=20, ANC=24, STATE=40, COUNT=44, LSN=48, NAMES=76,
         NAMED=80, PICTURED=84, PON=88, KSTATE=92, KBUSY=96, KMODE=100, KINDS=104, RET4=232, OLDDESC=236,
         WDESC=240, OLDJ=244, HERE=248, PLACED=252, PBLOCK=256, PPID=260, PMODEL=264, PSTORED=268, ANCF=272, FITS=276, GIVE=280,
         MCLR=284, MGET=288, MSET=292, ONA=296, ONL=300, FLDA=304, FLDL=310, KEY=316, FLEFT=320)
# the kind table (m4/amp_list.s al_kinds): the icon store header's sectors 0..4 read into KBUF (free SDRAM between the
# editor info manifest's buffer, 0x29904000..0x29905000, and Focus View's picture cache at 0x29910000)
ICON_STORE, KSECS, NAM_MARK, KIND_TAB, KBUF, KBOUND, KIND_AT = 0x440000, 5, 1912, 2176, 0x29905000, 500, 0x27
# an entry's versions (+0x26), by bit: their preset ids in the order a pick tries them (m4/amp_list.s al_pids)
VERS_AT, VERS_PIDS = 0x26, (383, 380, 516, 572, 768)
GROUPS = ("Amps", "Amp+Cab", "Pedals", "Other")       # group 1..4 (Look A's tab names with the kind table)
TAG = (0xA1, 0x5E)                      # +0x2a, +0x2b of an entry of ours; +0x29 its store number
MAXN, ISIZE, ROOM = 128, 48, 25         # store numbers; ROOM: the names Look A draws (NAMES, 26 B each)
MAXE = MAXN + 5                         # entries: a capture at every number and the five block types (VISIBLE)
SROOM, SCUTMIN = 16, 8                  # the item's own name (+0xe): what the stock's rows hold (strncpy 17, no NUL)
# The NAM block: 64 KB of segment 2's unused DSP-program copy (FIRMWARE_MAP e2-copy) right below Browsing's module
# (browse.BASE). The image holds the stock copy there (BLOCK_MD5, checked before anything is written); the boot loader
# copies it into SDRAM with the rest of segment 2, and nothing writes it at run time (every 12-18 SDRAM dump). In it:
# ITEMS and NAMES (zeroed by the build, filled by al_fill), the version knob module (version_knob.HOME..HOME_END), and
# from BLOCK_FREE on auto_follow's module. Look A takes a list in 0x28000000..0x29000000 (look_panel.c's list checks).
BLOCK, BLOCK_END = 0x28040000, 0x28050000
BLOCK_MD5 = "ee30963209b65e4104e6b0e44bd87815"          # 3.80.0's bytes at BLOCK..BLOCK_END
ITEMS_AT = BLOCK                                        # MAXE x ISIZE = 6,384 B
NAMES_AT = ITEMS_AT + MAXE * ISIZE                      # MAXE x (ROOM + 1) = 3,458 B, to 0x28042672
CALLS_AT = 0x28042F80                                   # 8-byte jumps to the module, for the stock's calls of it (the
LISTS_END = 0x28043000                                  # module is out of their bl range); then the version knob's home
BLOCK_FREE = 0x28048000

FOLDER = (12, 2)
FOLDER_PTR = 0x28134220 + 4 * (4 * FOLDER[0] + FOLDER[1])      # 0x281342e8
FOLDER_CNT = 0x28134350 + 4 * (4 * FOLDER[0] + FOLDER[1])      # 0x28134418
ASSIGN_STUB, ASSIGN_WORD = 0x28148A84, 0x28148A88
# The block description (ctx, block, out): with Browsing's picker in the build, al_desc answers Browsing's module's calls
# of it and the stock's list's as it opens (its NAM entry the capture at the block's Model, as Look A's list opens on it), every other call as it came. Its
# entry is fullnam_lock's 8-byte jump already (G3) or the stock's first four instructions (al_desc_rest replays them).
DESC_SITE, DESC_WORD, DESC_STOCK = 0x28148CCC, 0x28148CD0, bytes.fromhex("f0b5064697b00846")
ASSIGN_STOCK = bytes.fromhex("0023fff73fbf00bf")              # movs r3, #0; b.w 0x28148908 (the body); nop
# The favorites' Add New and Replace ask for the block's name here, which they give the favorite: al_favname
# (and the footswitches' labels in Pedal Edit mode, a block a switch, LABEL_SITE)
BLOCK_NAME, LABEL_SITE, FAVNAME_SITES = 0x28148DD0, 0x280BC13C, (0x280B0EAE, 0x280B0F1A)
# The joystick wheel's step (0x28091f38): its calls of the next and the previous model, and the search for the block's
# place in both, by a preset id that the captures of one type share: al_next, al_prev, al_search
CALL_SITES = tuple((at, BLOCK_NAME, "al_favname") for at in FAVNAME_SITES) + (      # (the call, its stock target, ours)
    (0x28092252, 0x28149580, "al_next"), (0x280921DC, 0x28149E30, "al_prev"),
    (0x281491B6, 0x281272C0, "al_search"), (0x28149BB2, 0x281272C0, "al_search"),
    (LABEL_SITE, BLOCK_NAME, "al_favname"))
# The availability pass: its store of the budget check's answer for an item -> al_fits (and the code from PASS_CHECK to it)
PASS_CHECK, PASS_SITE = 0x2814B7EA, 0x2814B7FE
PASS_STOCK = bytes.fromhex("0e9b9bf80000d96a0f9bc91a049b1944e9f739fc8df83700")
# the assign stub the wheel (and the editor's set-model command) calls: al_jassign
JASSIGN_STUB, JASSIGN_STOCK = 0x28148A8C, bytes.fromhex("0123fff73bbf00bf")     # movs r3, #1; b.w 0x28148908; nop
TRAMP = bytes.fromhex("dff800f0")                              # ldr.w pc, [pc]
RETS = (0x280CA499, 0x280CAAB3, 0x280CAB8F)                    # the browser's three calls of the stub return here
# model symbol -> preset id, the NAM blocks (Table 1 is asserted to agree); the engine (517) is never an entry
SYMBOL_PID = {0x1094: 380, 0x1097: 383, 0x109B: 768, 0x109D: 516, 0x109F: 572, 0x1099: 517}
ANCHOR_PIDS = (380, 516, 572, 768)      # D_ANC: Lite class 0, 1 (16), 2 (14), Pedal
FULL_PID = 383                          # D_ANCF
VISIBLE = (380, 383, 768, 516, 572)     # the folder's block types as built (the engine hidden behind them)

# Look A's far part (m4/look_panel_far.bin at 0x29f90000, as stage_look adds it): its two calls of stored_picture
FAR_AT, FAR_MD5 = 0x29F90000, "8db6ed8f8b913fd55fe044f1604695e4"
SPIC = 0x29F93290                       # stored_picture(id, &side)
ROW_SITE, ROW_STOCK = 0x29F932F8, "f0b581b0"    # row_name: push {r4-r7, lr}; sub sp, #4 -> b.w the al_row veneer
PNAME_SITE, PNAME_STOCK = 0x29F91AC4, "04f10e00"    # model_grid's preview: add.w r0, r4, #0xe -> bl the al_pname veneer
# what m4/amp_list.s takes from the pinned far part's row_name: named (movw/movt r0, 0x10090f28), pictured (r1,
# 0x10090e88), its call of picture_of_name (0x29f93456) and the model rows (r2, 0x28189ff4)
LOOK_A_REFS = {0x29F93334: "40f62870c1f20900", 0x29F9334E: "40f68861c1f20901", 0x29F93302: "49f6f472",
               0x29F93308: "c2f61802"}
NAMED, PICTURED, PON, MODELS = 0x10090F28, 0x10090E88, 0x29F93456, 0x28189FF4
LOOK_PLAIN = dict(named=NAMED, pictured=PICTURED, picture_of_name=PON, stored_picture=SPIC)     # the pinned far part's
# the NAM_AMP_LIST builds' Look A (stage_look.NAM_MANIFEST, m4/look_a_nam.json): its far part calls the module through
# the veneers itself (no sites to patch); its places come from there
PIC_SITES = {0x29F9198E: ("a08913a9", "r4"),    # ldrh r0, [r4, #0xc]; add r1, sp, #0x4c; bl stored_picture (grid)
             0x29F934D4: ("988901a9", "r3")}    # ldrh r0, [r3, #0xc]; add r1, sp, #4; bl stored_picture (by name)
AL_VENEER = 0x29FA1800                  # 32 B in the free SDRAM after Look A's graphic-EQ state (FIRMWARE_MAP)
VENEER_TARGETS = ("al_pic_r4", "al_pic_r3", "al_row", "al_pname")    # 8 B each, in this order
VENEER_SIZE = 8 * len(VENEER_TARGETS)
LOOK_MAGIC = 0x3141414C

# The stock bytes the patches and the module rely on (firmware 3.80.0)
STOCK = {
    0x280CA480: bytes.fromhex("0aab7df07bfb051ec0f297804af0c6fa0aaa39467ef0f6fa"),   # key; bl key builder; ..; bl stub
    0x280CAA84: bytes.fromhex("224633467df078f80028c0f20e819df820300e2b9df80b3000f0af80002b40f0b58049f0b9ff"
                              "324639467df0e9ff"),
    0x280CAB68: bytes.fromhex("224633467df006f8002878db9df820300e2b7bd09df80b30bbb949f04bff324639467df07bff"),
    # the key builder (cat, sub, idx, key): the item by the getter, str.w r8 (idx), [r4, #0x10] at +0x42, strb r6
    # (cat), [r4, #0xc] and strb r7 (sub), [r4, #0xd] at +0x62
    0x28147B7C: bytes.fromhex("2de9f04182b006460f4690461c46eff7b1ff002800f0b780002c00f0b78001ab424639463046dff765f8"
                              "051e28db019b0df102015868edf78df9051e3adbbdf80230c4f810804ff0ff324ff0000863706271a271"
                              "e27122720b2e4fea13224fea136326736773"),
}
HEADS = {                               # the first bytes of the functions the module calls
    0x28148908: "2de9f043e1b01546",     # the assignment body
    0x2813AAB8: "2de9f041054682b0",     # get_param
    0x2814B134: "2de9f04788b005469df840a0",     # CORE_ADJUST: ldrb sl, [sp, #0x40] the accel
    0x2808C1E4: "10b582b004460846",     # ui_addListenerNamed
    0x28126DC4: "024b01eb800053f8",     # the count getter
    0x28126C70: "10b401eb80010b4c",     # the item getter
    0x1000504C: "2de9f04f4d4c87b0",     # the eMMC sector read
    0x28156C90: "5ff800f059920810",     # the mutex try (veneer of 0x10089258)
    0x281569F8: "5ff800f069910810",     # the mutex unlock (veneer of 0x10089168)
}


def assemble(*, check=False, update_symbols=False, source=None):
    """Assemble in temporary files (as knob_lock.assemble). source: .s text instead of the file -> (code, syms)."""
    with tempfile.TemporaryDirectory() as d:
        src, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
        with open(SRC, "rb") as f, open(src, "wb") as g:
            g.write(f.read() if source is None else source.encode("ascii"))
        zig = [sys.executable, "-m", "ziglang"]
        import zig_env
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", src, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        b = open(obj, "rb").read()
        code = open(binary, "rb").read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                name = b[st[4] + nm:].split(b"\0")[0].decode()
                if name in SYMBOLS:
                    syms[name] = val
    syms = dict(sorted(syms.items()))
    if source is not None:
        return code, syms
    expected = json.load(open(SYMS)) if os.path.isfile(SYMS) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled amp_list symbols differ from the committed map; review before --update-symbols.")
    if check:
        if open(BIN, "rb").read() != code:
            raise ValueError("Assembled amp_list bytes differ from the committed binary.")
    else:
        open(BIN, "wb").write(code)
        if syms != expected:
            json.dump(syms, open(SYMS, "w"), indent=1)
    return code, syms


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def cut_name(name, room=ROOM, cutmin=12):
    """The name an entry gets (the rule al_fill follows; room=SROOM, cutmin=SCUTMIN for the item's own): printable
    bytes (others '?'), at most 59; a longer one than room is cut at room, or at its last space from position cutmin
    on, then loses the spaces, dashes, underscores, commas, slashes and open brackets at its end."""
    s = "".join(c if 0x20 <= ord(c) < 0x7F else "?" for c in name[:59])
    if len(s) <= room:
        return s
    n = room
    if s[room] != " ":
        sp = [j for j in range(cutmin, room) if s[j] == " "]
        n = sp[-1] if sp else room
    while n > 1 and s[n - 1] in " -_,/(":
        n -= 1
    return s[:n]


def kind_table(header):
    """The kinds al_kinds takes from the icon store header's first KSECS sectors (bytes): [128 x 0..4], or None (no
    table: a wrong magic, the NAM marker 0, every byte 0 after junk is cleared)."""
    if len(header) < KSECS * 512 or header[:4] != b"HXPI" or not struct.unpack_from("<H", header, NAM_MARK)[0]:
        return None
    kinds = [b if b <= 4 else 0 for b in header[KIND_TAB:KIND_TAB + MAXN]]
    return kinds if any(kinds) else None


def group(kinds, number, pedal):
    """A capture's group (1 amps, 2 amps with cab, 3 pedals, 4 other) as al_fill finds it; without a table: 1 (a Lite
    file) or 3 (a Pedal file)."""
    k = kinds[number - 1] if kinds else 0
    return k if k else 3 if pedal else 4 if kinds else 1


def check_layout(code, syms):
    assert set(syms) == set(SYMBOLS), sorted(set(SYMBOLS) ^ set(syms))
    assert syms["al_data"] % 4 == 0 and syms["al_end"] == len(code) == syms["al_data"] + D["FLEFT"] + 4
    assert D["KINDS"] + MAXN == D["RET4"]
    assert MAXE == MAXN + len(VISIBLE) and MAXE * ISIZE <= 0x1900 < MAXE * ISIZE + ISIZE      # (al_*: ISPAN)
    assert not any(code[syms["al_data"]:]), "al_data is zeros in the binary"
    assert code[syms["al_lname"]:syms["al_lname"] + 10] == b"nam_alist\0"
    assert code[syms["al_cap"]:syms["al_cap"] + 8] == b"Capture "
    assert code[syms["al_trim"]:syms["al_trim"] + 7] == b" -_,/(\0"
    assert struct.unpack_from("<5H", code, syms["al_pids"]) == VERS_PIDS
    assert [SYMBOL_PID[s] for s in struct.unpack_from("<5H", code, syms["al_syms"])] == list(VERS_PIDS)
    for name in SYMBOLS[:CODE_SYMBOLS]:
        assert syms[name] % 2 == 0


def nam_looks():
    """The NAM_AMP_LIST builds' far parts: {MD5: places}, from m4/look_a_nam.json (and look_a_nam_note.json, with
    NAM_FULL_NOTE too)."""
    out = {}
    for tag in ("nam", "nam_note", "nam_note_violet", "nam_browse", "nam_note_browse", "nam_note_violet_browse"):
        path = os.path.join(HERE, "m4", f"look_a_{tag}.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                man = json.load(fh)
            out[man["parts"]["far"]["md5"]] = {k: int(v, 16) for k, v in man["places"].items()}
    return out


def with_data(code, syms, base, items, anchor, ntypes, oldinit, oldassign, spic, anc, names, look=None, ret4=0,
              olddesc=0, wdesc=0, oldj=0, ancf=0, marks=(0, 0, 0)):
    """The module's bytes with al_data's build words written. look: Look A's far part's places (LOOK_PLAIN, or a
    NAM_AMP_LIST far part's, look_a_nam.json). marks: mp_mark, mp_mark_set and mp_mark_clear (version_knob.marks_of); zeros:
    no Auto, and the two settings (auto_words) count for nothing."""
    check_layout(code, syms)
    look = look or LOOK_PLAIN
    c = bytearray(code)
    o = syms["al_data"]
    struct.pack_into("<6I", c, o, items, anchor, ntypes, oldinit, oldassign, spic)
    struct.pack_into("<4I", c, o + D["ANC"], *anc)
    struct.pack_into("<4I", c, o + D["NAMES"], names, look["named"], look["pictured"], look["picture_of_name"] | 1)
    struct.pack_into("<4I", c, o + D["RET4"], ret4, olddesc, wdesc, oldj)
    struct.pack_into("<I", c, o + D["ANCF"], ancf)
    if any(marks):
        struct.pack_into("<I", c, o + D["MCLR"], marks[2])
        struct.pack_into("<2I", c, o + D["MGET"], *marks[:2])
        struct.pack_into("<2I12B", c, o + D["ONA"], *auto_words())
    return bytes(c)


def auto_words():
    """D_ONA .. D_FLDL: "Auto NAM / Largest" and "NAM List / Largest" (version_knob_settings.py): their pack words' value
    addresses, then their fields, as version_knob.switch_words has them."""
    import settings
    import version_knob_settings as VS
    both = [next(s for s in VS.SETTINGS if s.key == key) for key in ("version_knob.auto_max", "version_knob.list_max")]
    places = [settings.registry(s.key) for s in both]
    return [settings.RECORDS + settings.RECORD * p.word + settings.VALUE for p in places] + \
        [b for s, p in zip(both, places) for b in (p.lsb, (1 << p.width) - 1, s.default - s.min, s.min, s.max, s.default)]


# Browsing's picker (browse.py, BROWSE=1) holds a pick (Blocks on Click, or a delay) and makes it later itself: its
# br_model_load calls the assign stub with a blx of its own, so al_assign (and the version knob's vk_assign) see that
# return address instead of one of RETS. The build writes it into al_data's D_RET4 (0: no Browsing, or no picker part).
# It comes from Browsing's module: its symbol PICK_RET_SYMBOL when the module exports one, else the one `blx r8` whose
# r8 holds the stub's address (movw/movt), found exactly once or the build stops.
PICK_RET_SYMBOL = "br_assign_ret"
WHEEL_DESC_SYMBOL = "br_wheel_desc_of"


def picker_return_in(code, at, syms=None):
    """Browsing's module (bytes at `at`, its symbols) -> (the return address of its call of the assign stub | 1, how
    it was found). Stops the build unless it is found exactly once."""
    if syms and PICK_RET_SYMBOL in syms:
        return syms[PICK_RET_SYMBOL] | 1, f"Browsing's symbol {PICK_RET_SYMBOL}"
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    md.skipdata = True
    alias = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    reg = lambda s: alias.get(s, s)
    target, regs, hits = ASSIGN_STUB | 1, {}, []         # regs: register -> (low half, high half or None) from movw/movt
    for i in md.disasm(code, at):
        m, ops = i.mnemonic, [reg(o) for o in i.op_str.replace(" ", "").split(",")]
        d = ops[0] if ops and ops[0] else None
        if m == "movw" and len(ops) == 2 and ops[1].startswith("#"):
            regs[d] = (int(ops[1][1:], 0), None)
        elif m == "movt" and len(ops) == 2 and ops[1].startswith("#") and regs.get(d, (0, 0))[1] is None and d in regs:
            regs[d] = (regs[d][0], int(ops[1][1:], 0))
        elif m == "mov" and len(ops) == 2 and ops[1] in regs:
            regs[d] = regs[ops[1]]
        elif m == "blx" and len(ops) == 1:
            v = regs.get(d)
            if v and v[1] is not None and (v[1] << 16 | v[0]) == target:
                hits.append(i.address + i.size)
            for r in ("r0", "r1", "r2", "r3", "r12"):       # what a call may change
                regs.pop(r, None)
        elif m in ("bl", "blx"):
            for r in ("r0", "r1", "r2", "r3", "r12"):
                regs.pop(r, None)
        elif m.startswith(("pop", "ldm")) and "pc" in i.op_str or m == "bx":
            regs.clear()                                    # a function's end
        elif m.startswith(("pop", "ldm")):
            for r in i.op_str.replace("{", "").replace("}", "").replace(" ", "").split(","):
                regs.pop(reg(r), None)
        elif d in regs and not m.startswith(("cmp", "cmn", "tst", "teq", "str", "push", "b", "it", "cb")):
            regs.pop(d)                                     # any other write
    if len(hits) != 1:
        raise SystemExit(f"amp list: Browsing's module calls the assign stub {ASSIGN_STUB:#x} through a register "
                         f"{len(hits)} times ({', '.join(hex(h) for h in hits)}), not once: its picker changed. Export "
                         f"{PICK_RET_SYMBOL} from m4/browse_picker.c (or fix this scan) before building with Browsing")
    return hits[0] | 1, "the blx (its register = the assign stub, movw/movt) in Browsing's module"


def picker_return(env=os.environ):
    """D_RET4 for the image being built -> (address | 1, or 0; how it was found)."""
    import browse_settings
    if not browse_settings.wanted(env):
        return 0, "no Browsing in this build"
    import browse
    if "picker" not in browse.PARTS:
        return 0, "Browsing without its picker part"
    code, syms = browse.build()
    try:
        import capstone  # noqa: F401
    except ImportError:                     # (the web builder: no capstone in Pyodide) the prebuilt module's, pinned
        md5 = hashlib.md5(code).hexdigest()
        if md5 in PICK_RET_PINNED and PICK_RET_SYMBOL not in (syms or {}):
            return PICK_RET_PINNED[md5], f"pinned for Browsing's module {md5} (PICK_RET_PINNED: no capstone here)"
        if PICK_RET_SYMBOL not in (syms or {}):
            raise SystemExit(f"amp list: Browsing's module {md5} is not in PICK_RET_PINNED and there is no capstone "
                             "here to find its picker's return: pin it (tests/test_floor_web_build.py)")
    return picker_return_in(code, browse.BASE, syms)


def wheel_desc(env=os.environ):
    """D_WDESC: the block's description as the wheel's step reads it: Browsing's (what waits, while a step runs on that),
    or the firmware's."""
    import browse_settings
    if browse_settings.wanted(env):
        import browse
        if "wheel" in browse.PARTS:
            return browse.build()[1][WHEEL_DESC_SYMBOL] | 1
    return DESC_SITE | 1


# Browsing's prebuilt module (browse_prebuilt.py, at browse.BASE) -> picker_return_in's answer for it, for a build without
# capstone (the web builder's Pyodide). tests/test_floor_web_build.py test_amp_list_picker_pin holds it equal to the scan.
PICK_RET_PINNED = {"6d26c273d44f566ccc4a1cc4232ce165": 0x28050EDB}


def veneers(base, syms):
    return b"".join(TRAMP + struct.pack("<I", (base + syms[t]) | 1) for t in VENEER_TARGETS)


def veneer(name):
    return AL_VENEER + 8 * VENEER_TARGETS.index(name)


def b_w(at, to):
    """Thumb-2 b.w at `at` to `to`."""
    w = bl(at, to)
    return w[:2] + struct.pack("<H", struct.unpack_from("<H", w, 2)[0] & ~0x4000)


def far_patches(base, syms):
    """{site: (the pinned far part's bytes there, the new bytes)}: Look A's sites the amp list rewrites."""
    out = {}
    for site, (head, reg) in PIC_SITES.items():
        out[site + 4] = (bl(site + 4, SPIC), bl(site + 4, veneer("al_pic_" + reg)))
    out[ROW_SITE] = (bytes.fromhex(ROW_STOCK), b_w(ROW_SITE, veneer("al_row")))
    out[PNAME_SITE] = (bytes.fromhex(PNAME_STOCK), bl(PNAME_SITE, veneer("al_pname")))
    return out


def bl(at, to):
    """Thumb-2 bl at `at` to `to`."""
    off = to - (at + 4)
    assert -(1 << 24) <= off < (1 << 24) and off % 2 == 0, hex(off)
    s = (off >> 24) & 1
    i1, i2 = (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = (1 - i1) ^ s, (1 - i2) ^ s
    imm10, imm11 = (off >> 12) & 0x3FF, (off >> 1) & 0x7FF
    return struct.pack("<2H", 0xF000 | s << 10 | imm10, 0xD000 | j1 << 13 | j2 << 11 | imm11)


def check_stock(im):
    for va, want in STOCK.items():
        assert im.rd(va, len(want)) == want, f"amp list: {va:#x} is not stock: {im.rd(va, len(want)).hex()}"
    for va, h in HEADS.items():
        assert im.rd(va, len(h) // 2).hex() == h, f"amp list: the function at {va:#x} is not stock"
    for at, ret in zip((0x280CA494, 0x280CAAAE, 0x280CAB8A), RETS):
        assert im.rd(at, 4) == bl(at, ASSIGN_STUB) and ret == at + 5


def table1(im):
    import stage_main as sm
    t1 = im.u32(sm.TAB1_BASE_PTRS[0])
    n1 = sm.pa._decode_thumb_movw(im.rd(sm.TAB1_CNT_INSN, 4))[1]
    out = {}
    for i in range(n1):
        ni, pid, _, _ = struct.unpack("<IHHI", im.rd(t1 + 12 * i, 12))
        out[ni] = pid
    return out


def folder(im):
    """The NAM folder as built: (array, count, [(item address, symbol, pid)]); every item a known NAM model."""
    arr, n = im.u32(FOLDER_PTR), im.u32(FOLDER_CNT)
    t1 = table1(im)
    out = []
    for k in range(n):
        it = im.rd(arr + ISIZE * k, ISIZE)
        bt, sym, ci = struct.unpack_from("<IIi", it)
        pid, = struct.unpack_from("<H", it, 0xC)
        assert sym in SYMBOL_PID and t1.get(sym) == SYMBOL_PID[sym] == pid and ci == -1, \
            f"amp list: folder item {k} is not a NAM model ({sym:#x}, {pid})"
        assert it[0x29:0x2C] == b"\0\0\0", f"amp list: folder item {k} has bytes at +0x29..+0x2b"
        out.append((arr + ISIZE * k, sym, pid))
    return arr, n, out


def boot_stub(im):
    """The boot stub stage_full wrote: (its address, [(name, word)], hide (word, count), the pool address of the last
    init word), checked by making it again."""
    import stage_full
    tr = im.rd(stage_full.BOOT_SITE, 8)
    assert tr[:4] == TRAMP, "amp list: no boot stub (the list needs the store: C or F)"
    stub = struct.unpack_from("<I", tr, 4)[0] & ~1
    for n in (3, 2, 1):                         # 3: the metronome's init after the store's and AFB's (PR 86)
        a, code = stage_full._boot_stub(stub, [(f"i{k}", 1) for k in range(n)], (FOLDER_CNT, 5))
        pool = a.labels["pool"] - stub
        words = struct.unpack("<%dI" % (n + 1), im.rd(stub + pool, 4 * (n + 1)))
        inits = [(f"i{k}", words[1 + k]) for k in range(n)]
        for c in range(1, 256):
            try:
                _, code2 = stage_full._boot_stub(stub, inits, (words[0], c))
            except AssertionError:              # (another n's words: fullnam_guard's self-check refuses c >= 10's
                break                           # `movs #10` text; the stub's own n matches below that)
            if im.rd(stub, len(code2)) == code2:
                return stub, inits, (words[0], c), stub + pool + 4 * n
    raise AssertionError("amp list: the boot stub is not stage_full's")


def place(im, size):
    """(module address, ITEMS address, top, NAMES address): the module in the tables' hole right below the lowest
    module at its top, all zeros, and 256 zero bytes below it; ITEMS and NAMES in the NAM block (BLOCK), which must
    still hold the stock bytes."""
    import hashlib
    import fullnam_route as FR
    import settings
    import unbound_info
    import ir_filter
    lo, hi = FR.hole_start(), FR.image_hole_end(im)
    tops = [hi]
    tr = im.rd(settings.LIMITS, 8)
    if tr[:4] == settings.tramp(0)[:4]:
        tops.append((struct.unpack_from("<I", tr, 4)[0] & ~1) - settings.load()[1]["fs_limits"])
    tr = im.rd(unbound_info.REGALL, 8)
    if tr[:4] == unbound_info.tramp(0)[:4]:
        tops.append((struct.unpack_from("<I", tr, 4)[0] & ~1) - unbound_info.load()[1]["ui_regall"])
    w = im.u32(ir_filter.VENEER_WORD)
    if w != struct.unpack("<I", ir_filter.STOCK[ir_filter.VENEER][4:])[0]:
        tops.append((w & ~1) - ir_filter.load()[1]["if_send"])
    top = min(t for t in tops if lo < t <= hi)
    base = (top - size) & ~7
    assert lo <= base - 256, "amp list: no room in the tables' hole"
    assert not any(im.rd(base - 256, top - (base - 256))), f"amp list: {base - 256:#x}..{top:#x} is not zeros"
    assert NAMES_AT + MAXE * (ROOM + 1) <= CALLS_AT and CALLS_AT + 8 * (len(CALL_SITES) + 1) <= LISTS_END <= BLOCK_FREE <= BLOCK_END
    if hashlib.md5(im.rd(BLOCK, BLOCK_END - BLOCK)).hexdigest() != BLOCK_MD5:
        raise SystemExit(f"amp list: {BLOCK:#x}..{BLOCK_END:#x}, the NAM block, no longer holds the stock bytes: "
                         "something else in this build is there")
    return base, ITEMS_AT, top, NAMES_AT


def look_blob(im):
    """Look A's reset-copy blob at the end of segment 2: (file offset of its header, [(addr, words, data offset)])."""
    import stage_look
    _, p2, l2, d2, _ = im.segs[2]
    at = stage_look.SEG23[0][0] + stage_look.SEG23[0][1]
    if d2 + l2 <= at:
        return None
    o = p2 + at - d2
    magic, n = struct.unpack_from("<2I", im.b, o)
    if magic != LOOK_MAGIC:
        return None
    parts, q = [], o + 8
    for _ in range(n):
        a, w = struct.unpack_from("<2I", im.b, q)
        parts.append((a, w, q + 8))
        q += 8 + 4 * w
    assert q == p2 + l2, "amp list: Look A's blob does not end segment 2"
    return o, parts


def rebuild(e0, segdata):
    """Entry 0 from its header and new segment bytes (as stage_look.add)."""
    import stage_main as sm
    out = bytearray(e0[:0x34])
    for (_, _, _, base, _), data in zip(sm.segments(e0), segdata):
        out += struct.pack("<3I", len(data), base, len(out) + 12 + len(data)) + data
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


def apply_e0(e0, code=None, syms=None, metro=0):
    """Entry 0 -> (Entry 0 with the amp list, info, log). metro: the metronome's module in it, whose Auto marks the picks
    set and the two NAM settings go with (version_knob.marks_of); 0: a build without the Version knob or the marks."""
    import stage_main as sm
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import l6ia
    if code is None:
        code, syms = load()
    check_layout(code, syms)
    im = sm.Image(e0)
    check_stock(im)
    arr, n, items_in = folder(im)
    pids = [p for _, _, p in items_in]
    stub, inits, hide, pool_word = boot_stub(im)
    assert hide[0] == FOLDER_CNT and pids[:hide[1]] == list(VISIBLE) and pids[hide[1]:] == [517], \
        f"amp list: the NAM folder is not the build's ({pids}, shown {hide[1]})"
    anc = [next(a for a, _, p in items_in if p == want) for want in ANCHOR_PIDS]
    ancf = next(a for a, _, p in items_in if p == FULL_PID)
    base, items, top, names = place(im, len(code))
    w = im.rd(ASSIGN_STUB, 8)
    if w[:4] == TRAMP:
        oldassign = struct.unpack_from("<I", w, 4)[0]
        assign_patch = {ASSIGN_WORD: struct.pack("<I", (base + syms["al_assign"]) | 1)}
    else:
        assert w == ASSIGN_STOCK, f"amp list: the assign stub {w.hex()}"
        oldassign = (base + syms["al_stock_assign"]) | 1
        assign_patch = {ASSIGN_STUB: TRAMP + struct.pack("<I", (base + syms["al_assign"]) | 1)}
    blob = look_blob(im)
    far, look = None, LOOK_PLAIN
    if blob:
        far = [(a, wn, q) for a, wn, q in blob[1] if a == FAR_AT]
        assert len(far) == 1 and all(a != AL_VENEER for a, _, _ in blob[1])
        a, wn, q = far[0]
        got, nam = hashlib.md5(im.b[q:q + 4 * wn]).hexdigest(), nam_looks()
        assert got == FAR_MD5 or got in nam, "amp list: Look A's far part is neither the pinned one nor a NAM one"
        if got == FAR_MD5:
            for at, h in LOOK_A_REFS.items():
                assert im.b[q + at - FAR_AT:q + at - FAR_AT + len(h) // 2].hex() == h, f"Look A at {at:#x}"
            assert im.b[q + 0x29F9334A - FAR_AT:q + 0x29F9334E - FAR_AT] == bl(0x29F9334A, PON)
        else:
            look = nam[got]
        far = far[0]
    spic = (look.get("card_picture") or look["stored_picture"]) | 1 if far else 0      # a capture without a picture: its type's drawing
    ret4, ret4_from = picker_return()
    w = im.rd(DESC_SITE, 8)                      # the block description, for Browsing's calls and the wheel's (al_here)
    if w[:4] == TRAMP:
        olddesc = struct.unpack_from("<I", w, 4)[0]
        desc_patch = {DESC_WORD: struct.pack("<I", (base + syms["al_desc"]) | 1)}
    else:
        assert w == DESC_STOCK, f"amp list: the block description's entry {w.hex()}"
        olddesc = (base + syms["al_desc_rest"]) | 1
        desc_patch = {DESC_SITE: TRAMP + struct.pack("<I", (base + syms["al_desc"]) | 1)}
    w = im.rd(JASSIGN_STUB, 8)
    if w[:4] == TRAMP:
        oldj = struct.unpack_from("<I", w, 4)[0]
        assign_patch[JASSIGN_STUB + 4] = struct.pack("<I", (base + syms["al_jassign"]) | 1)
    else:
        assert w == JASSIGN_STOCK, f"amp list: the wheel's assign stub {w.hex()}"
        oldj = (base + syms["al_stock_jassign"]) | 1
        assign_patch[JASSIGN_STUB] = TRAMP + struct.pack("<I", (base + syms["al_jassign"]) | 1)
    wdesc = wheel_desc()
    calls = {}
    for k, (at, stock, to) in enumerate(CALL_SITES):
        assert im.rd(at, 4) == bl(at, stock), f"amp list: {at:#x} is not the stock's call of {stock:#x}"
        jump = CALLS_AT + 8 * k
        calls[at], calls[jump] = bl(at, jump), TRAMP + struct.pack("<I", (base + syms[to]) | 1)
    assert im.rd(PASS_CHECK, len(PASS_STOCK)) == PASS_STOCK, f"amp list: {PASS_CHECK:#x}, the availability pass, is not stock"
    jump = CALLS_AT + 8 * len(CALL_SITES)
    calls[PASS_SITE], calls[jump] = bl(PASS_SITE, jump), TRAMP + struct.pack("<I", (base + syms["al_fits"]) | 1)
    marks = (0, 0, 0)
    if metro:
        import version_knob
        marks = version_knob.marks_of(e0, metro)
    mod = with_data(code, syms, base, items, arr, hide[1], inits[-1][1], oldassign, spic, anc, names, look, ret4,
                    olddesc, wdesc, oldj, ancf, marks)
    patches = {base: mod, pool_word: struct.pack("<I", (base + syms["al_init"]) | 1), **assign_patch, **desc_patch, **calls,
               items: bytes(MAXE * ISIZE), names: bytes(MAXE * (ROOM + 1))}      # (the lists start as zeros)
    for va, b in patches.items():
        im.wr(va, b)
    log = [f"NAM amp list: module {len(code)} B at {base:#x}, ITEMS {MAXE} x {ISIZE} B at {items:#x}..{items + MAXE * ISIZE:#x}, "
           f"NAMES {MAXE} x {ROOM + 1} B at {names:#x} "
           f"in the NAM block ({BLOCK:#x}..{BLOCK_END:#x}), the module in the tables' hole below {top:#x}; "
           f"boot init word {pool_word:#x}: "
           f"{inits[-1][1]:#x} -> al_init; assign {ASSIGN_STUB:#x} -> al_assign (then {oldassign:#x}); "
           f"anchors {', '.join(f'{p}@{a:#x}' for p, a in zip(ANCHOR_PIDS, anc))}; folder {arr:#x}, {hide[1]} types; "
           f"a fourth caller of the stub: {ret4:#x} ({ret4_from}); "
           f"the block description {DESC_SITE:#x} -> al_desc for Browsing's calls and the wheel's (then {olddesc:#x}); "
           f"the wheel reads the block at {wdesc:#x}, its assign {JASSIGN_STUB:#x} -> al_jassign (then {oldj:#x}); "
           f"the stock's calls {', '.join(f'{a:#x} -> {t}' for a, _, t in CALL_SITES)} by jumps at {CALLS_AT:#x}; "
           f"the Auto marks {marks[0]:#x} / {marks[1]:#x} / {marks[2]:#x} (0: no Auto, no largest version)"]
    segdata = [bytearray(im.b[p:p + l]) for _, p, l, _, _ in im.segs]
    if far:
        a, wn, q = far
        _, p2, _, d2, _ = im.segs[2]
        sites = far_patches(base, syms) if look is LOOK_PLAIN else {}      # the NAM far part calls the veneers itself
        for site, (head, _) in PIC_SITES.items() if sites else ():
            o = q + site - FAR_AT
            assert im.b[o:o + 4].hex() == head, f"Look A at {site:#x}"
        for site, (was, new) in sites.items():
            o = q + site - FAR_AT
            assert im.b[o:o + 4] == was, f"Look A at {site:#x}"
            segdata[2][o - p2:o + 4 - p2] = new
        ho = blob[0] - p2
        nparts, = struct.unpack_from("<I", segdata[2], ho + 4)
        struct.pack_into("<I", segdata[2], ho + 4, nparts + 1)
        segdata[2] += struct.pack("<2I", AL_VENEER, VENEER_SIZE // 4) + veneers(base, syms)
        assert d2 + len(segdata[2]) < 0x285A3210
        log.append(f"NAM amp list: Look A's names and pictures by entry: veneers at {AL_VENEER:#x} (a 5th reset-copy "
                   f"part, {VENEER_SIZE} B), " + (f"Look A at {', '.join(hex(s) for s in sites)} -> them" if sites else
                                                   "Look A's NAM far part calls them (NAM in the rail)"))
    else:
        log.append("NAM amp list: no Look A in this image: the entries show no picture of their own")
    out = l6ia.fix_internal_crcs(rebuild(bytes(im.b), segdata))
    info = dict(base=base, items=items, names=names, syms=syms, pool_word=pool_word, assign=assign_patch, far=bool(far),
                nam_rail=look is not LOOK_PLAIN,
                anchors=anc, folder=arr, ntypes=hide[1], oldinit=inits[-1][1], oldassign=oldassign, size=len(code), ret4=ret4,
                desc=desc_patch, olddesc=olddesc, calls=calls, marks=marks)
    return out, info, log


def verify_e0(new, old, info):
    """The read back: every changed byte is the module, one of its patches, or Look A's blob (its count, the far
    part's two calls, the appended part); segments 0, 1 and 3 keep their lengths."""
    import stage_main as sm
    a, b = sm.Image(new), sm.Image(old)
    allowed = [(info["base"], info["size"]), (info["pool_word"], 4), (info["items"], MAXE * ISIZE),
               (info["names"], MAXE * (ROOM + 1))] + [(va, len(p)) for va, p in info["assign"].items()] \
        + [(va, len(p)) for va, p in {**info.get("desc", {}), **info.get("calls", {})}.items()]
    if info["far"]:
        blob = look_blob(b)
        _, p2, _, d2, _ = b.segs[2]
        q = [q for at, _, q in blob[1] if at == FAR_AT][0]
        if not info.get("nam_rail"):
            allowed += [(d2 + q - p2 + s - FAR_AT, 4) for s in far_patches(info["base"], info["syms"])]  # (seg 2's copy)
        allowed.append((d2 + blob[0] - p2 + 4, 4))                              # the blob's part count
    assert [s[2] for k, s in enumerate(a.segs) if k != 2] == [s[2] for k, s in enumerate(b.segs) if k != 2]
    assert a.segs[2][2] == b.segs[2][2] + (8 + VENEER_SIZE if info["far"] else 0)
    changed = 0
    for (_, p, l, d, _), (_, q, _, _, _) in zip(b.segs, a.segs):
        for i in range(l):
            if a.b[q + i] != b.b[p + i]:
                va = d + i
                assert any(lo <= va < lo + n for lo, n in allowed), f"amp list: {va:#x} changed"
                changed += 1
    if info["far"]:
        blob = look_blob(a)
        part = [q for at, w, q in blob[1] if at == AL_VENEER and w == VENEER_SIZE // 4]
        assert len(part) == 1 and a.b[part[0]:part[0] + VENEER_SIZE] == veneers(info["base"], info["syms"])
    return f"amp list read back: {changed} bytes changed in Entry 0's segments, all in the module and its patches"


def apply_l6ia(src, dst, metro=0):
    import stage_main as sm
    pa, l6ia = sm.pa, sm.l6ia
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new, info, log = apply_e0(e0, metro=metro)
    log.append(verify_e0(new, e0, info))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for k in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k), f"amp list: Entry {k} changed"
    open(dst, "wb").write(img)
    return log


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"{len(code)} bytes; {syms}")
    elif sys.argv[1:2] == ["--l6ia"] and len(sys.argv) in (4, 6) and sys.argv[4:5] in ([], ["--metro"]):
        print("\n".join(apply_l6ia(sys.argv[2], sys.argv[3], *(int(v, 0) for v in sys.argv[5:]))))
    else:
        sys.exit(__doc__)
