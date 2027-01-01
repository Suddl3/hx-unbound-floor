"""NAM_KEY_NEW_IDS=1, NAM_KEY_NEW_DEFAULTS=1 (docs/SIDECHAIN.md): block numbers (preset ids) above stock's 832, so that a Sidechain block
needs no Legacy effect's number. Stock blocks, their presets and their DSP costs stay as they are.

Stock 3.80.0 knows the numbers 0..832; 833 (0x341) means "no block" (a cab slot left empty, for one). Two tables are indexed by them:
  MAP    0x284c8758  number -> the model's name index: filled with -1, then from Table 1 at start-up (0x28134d84)
  ITEMS  0x284e575c  number -> the model's menu item, 0 = none: .bss, filled from the menus at start-up (0x2813e6f4)
Both have 833 words, with other variables behind them. Here they move to HOME, in seg2's unused copy of Entry 2 (as the model tables,
NAM_TABLES_SDRAM=1), with 873 words: 0..MAX. ITEMS starts as zeros there, as in .bss.

The uses of a number that check it, `cmp.w rN, #832; bhi` (32 of them):
  LIMITS   22 get MAX for 832. 833 gets past them now, and finds item 0: each goes on where the bhi went (tests/test_floor_more_ids.py)
  DETOURS  3 (of 6, see below) read no item, or act before they do, so 833 has to stop there as in stock: code of ours, position independent
           A 0x28134f88 (number, out): the name index; 833 is an error
           B 0x281405ee: "has this block a model?", from the number alone
           C 0x2814798c: the block's kind; 833 is error -301
  SMALL    0x2814058c sees only numbers up to 255
  AMP_FILE 6 guard the file of the saved defaults of amps, preamps and cabs: stock
The other blocks' saved defaults are in a file of 833 records of 290 bytes, record = number, and its three functions check nothing.
Without NAM_KEY_NEW_DEFAULTS=1:
           D 0x28126f0c (number, out) read; W 0x28126f88 (number, record) write; K 0x28127180 (number) clear
           A number above 832: D answers "none saved" (the record a new file is full of) and W, K do nothing. The file never changes
With it the file gets the records up to MAX: _defaults(). It has the room: Line 6 keeps 800 KB for its two copies,
and the file code checks that limit itself. (Unprotected, a save above 832 stays in there as well. What goes wrong then: the records
skipped over read as junk until they are saved.)
No other table or file goes by the number (searched: every address the code names with room for 833 records, every file seek).
833 stays "no block" everywhere, so ours start at 834. Numbers fit: 16 bits in Table 1 and the menu items, 32 in a preset.
"""
import hashlib
import os
import struct

import excl_guard_arm as eg
import save_guard_arm as sg

ENABLED = os.environ.get("NAM_KEY_NEW_IDS") == "1"
DEFAULTS = os.environ.get("NAM_KEY_NEW_DEFAULTS") == "1"                              # saved defaults for them too (needs ENABLED)
ALL = os.environ.get("NAM_KEY_NEW_IDS_ALL") == "1"                                    # the other 30 blocks too (needs ENABLED)
STOCK_MAX, NONE, MAX = 832, 833, 872                  # (MAX: a Thumb-2 immediate; 834..870 are in use)
COUNT = MAX + 1
COUNT_WAS = 869                                        # the defaults' file as builds before 2027-01-01 made it (MAX 868)
# saved presets name them: fixed
IDS = {"HD2_CompressorLAStudioCompKeyMono": 834, "HD2_CompressorLAStudioCompKeyStereo": 835}
# NAM_KEY_NEW_IDS_ALL=1: the other blocks that took a Legacy effect's number, mono and stereo, 836..865
REST = ("CompressorDeluxeComp", "FilterMutantFilter", "FilterMysterFilter", "FilterAutoFilter", "CompressorAutoSwell", "GateHorizonGate",
        "CompressorRochesterComp", "CompressorKinkyComp", "CompressorRedSqueeze", "Compressor3BandComp", "CompressorOptoComp",
        "DelayDuckedDelay", "FlangerDynamixFlanger", "DelaySwellAdriatic", "DelaySwellVintageDigital")
# ... and the five on stock's free or hidden numbers 381, 605, 518, 586, 587, moved on 2027-01-01: HXtra bass has blocks of its own there
# (https://github.com/Suddl3/hx-unbound/pull/14). Hard Gate's mono one stays on 382, which it doesn't use
FIVE = {"HD2_GateNoiseGateKeyMono": 866, "HD2_GateNoiseGateKeyStereo": 867, "HD2_GateHardGateKeyStereo": 868,
        "HD2_CompressorTransientShaperKeyMono": 869, "HD2_CompressorTransientShaperKeyStereo": 870}
if ALL:
    IDS.update({f"HD2_{n}Key{w}": 836 + 2 * k + s for k, n in enumerate(REST) for s, w in enumerate(("Mono", "Stereo"))})
    IDS.update(FIVE)
OLD_MAP, OLD_ITEMS = 0x284C8758, 0x284E575C
HOME, HOME_END = 0x28011000, 0x28013000                # after the model tables' region (docs/firmware_map.json)
MAP, ITEMS = HOME, HOME + 0x1000
MAP_PTRS = (0x28134DB4, 0x28134FAC)
ITEMS_PTRS = (0x2813E4F8, 0x2813E7A8, 0x2813E7C0, 0x2813E7FC, 0x2813F740, 0x28143FA4, 0x2814547C, 0x28145838, 0x28145B08)
MAP_SIZE = 0x28134D8A                                  # movw r2, #833 * 4: how much of MAP start-up fills with -1
LIMITS = {0x2813E432: 3, 0x2813E488: 3, 0x2813E758: 3, 0x2813E7C4: 0, 0x2813F5A4: 3, 0x2813F682: 3, 0x28143C5A: 2, 0x28143C84: 3,
          0x28143CE2: 3, 0x28143D42: 3, 0x28143DE6: 1, 0x28143E04: 3, 0x28143E3E: 3, 0x28143E90: 1, 0x28143F2C: 3, 0x28145290: 3,
          0x281453BC: 3, 0x281456CE: 2, 0x281457EE: 3, 0x28145962: 2, 0x28145988: 3, 0x28145AE4: 2}       # address: register
SMALL = {0x2814058C: 3}
AMP_FILE = {0x28126FDC: 0, 0x28126FE6: 1, 0x281270D0: 0, 0x281270D6: 1, 0x2812720A: 4, 0x2812721A: 5}
DETOURS = {0x28134F88: bytes.fromhex("b0f5507f" "0346" "05d8"),                    # A: cmp.w r0, #832; mov r3, r0; bhi 0x28134f9c
           0x281405EE: bytes.fromhex("b3f5507f" "94bf" "0123" "0023"),             # B: cmp.w r3, #832; ite ls; movls r3, #1; movhi r3, #0
           0x2814798C: bytes.fromhex("b5f5507f" "31d8" "2046"),                    # C: cmp.w r5, #832; bhi 0x281479f6; mov r0, r4
           0x28126F0C: bytes.fromhex("70b5" "4ff49172" "0c46"),                    # D: push {r4-r6, lr}; mov.w r2, #290; mov r4, r1
           0x28126F88: bytes.fromhex("70b5" "124e" "0546" "4ff49173"),             # W: push {r4-r6, lr}; ldr r6, =FILE; mov r5, r0; mov.w r3, #290
           0x28127180: bytes.fromhex("38b5" "184b" "184d" "4ff49172")}             # K: push {r3-r5, lr}; ldr r3, =BLANK; ldr r5, =FILE; mov.w r2, #290
FILE, BLANK = 0x283C8500, 0x283C862C                   # the file's object; the record buffer K makes its blank record in
# With DEFAULTS, instead of D, W, K: at the seek of the writer (W2) and of the clearing (K2), the file is open for writing
SEEKS = {0x28126FA6: bytes.fromhex("2946" "0022" "0b48" "ebf71efa"),                  # W2: mov r1, r5; movs r2, #0; ldr r0, =OUT; bl seek
         0x281271B6: bytes.fromhex("2146" "0022" "0c48" "ebf716f9")}                  # K2: mov r1, r4; movs r2, #0; ldr r0, =OUT; bl seek
OUT = FILE + 0xD0                                      # the handle for writing; its word 0x30: the file's length
RECORD, STOCK_COUNT = 0x122, 833
FILL = 0x28126B44                                      # movw r4, #833: how many blank records a new (or reset) file gets
SEEK, WRITE, MEMSET = 0x281123EC, 0x28112498, 0x28155F34
EQ, HI, LO, HS, NE = 0x0, 0x8, 0x3, 0x2, 0x1


def sites():
    """{address: stock bytes} of the detours of this build."""
    return {**{va: b for va, b in DETOURS.items() if va not in (0x28126F0C, 0x28126F88, 0x28127180)}, **SEEKS} if DEFAULTS else DETOURS


def pid(name, old):
    """The preset id of a model: old, or its own new one with the flag."""
    return IDS.get(name, old) if ENABLED else old


def new_ids():
    return set(IDS.values()) if ENABLED else set()


def cmp_w(rn, imm):
    """cmp.w rn, #imm (an 8-bit value shifted left by 2)."""
    v = imm >> 2
    assert imm == v << 2 and 128 <= v < 256 and rn < 15, imm
    rot = 30                                           # the value rotated right by 30 = shifted left by 2; its top bit is implied
    imm12 = rot << 7 | v & 0x7F
    return struct.pack("<HH", 0xF1B0 | (imm12 >> 11) << 10 | rn, (imm12 >> 8 & 7) << 12 | 0xF00 | imm12 & 0xFF)


def cmp_imm(rn, imm): assert rn < 8 and imm < 256; return struct.pack("<H", 0x2800 | rn << 8 | imm)


def code():
    """-> (bytes, {site: offset}). Position independent, word aligned. Each leaves the registers the code after it reads as stock."""
    a, PC = eg.Asm(), 15
    a.label("A")                                       # r0 the number, r1 out; r2, r3 free
    a.raw(sg.mov(3, 0))
    a.raw(cmp_w(0, MAX)); a.bcc(HI, "a_bad")
    a.raw(sg.movw(2, NONE)); a.raw(eg.cmp_reg(0, 2)); a.bcc(EQ, "a_bad")
    a.ldr_lit(PC, "a_ok_va")
    a.label("a_bad"); a.ldr_lit(PC, "a_bad_va")
    a.label("B")                                       # r3 the number -> 1 / 0 and flags for the stock `bls` (r2: free)
    a.raw(sg.movw(2, NONE)); a.raw(eg.cmp_reg(3, 2)); a.bcc(EQ, "b_none")
    a.raw(cmp_w(3, MAX)); a.bcc(HI, "b_none")
    a.raw(sg.movs(3, 1)); a.raw(cmp_imm(3, 1))         # equal: "ls"
    a.ldr_lit(PC, "b_va")
    a.label("b_none")
    a.raw(sg.movs(3, 0)); a.raw(cmp_imm(2, 0))         # 833 against 0: "hi"
    a.ldr_lit(PC, "b_va")
    a.label("C")                                       # r5 the number; r3: free
    a.raw(cmp_w(5, MAX)); a.bcc(HI, "c_bad")
    a.raw(sg.movw(3, NONE)); a.raw(eg.cmp_reg(5, 3)); a.bcc(EQ, "c_bad")
    a.raw(sg.mov(0, 4)); a.ldr_lit(PC, "c_ok_va")
    a.label("c_bad"); a.ldr_lit(PC, "c_bad_va")
    if DEFAULTS:
        _defaults(a)
        return _done(a, "ABCWK")
    push, size2, size3 = bytes.fromhex("70b5"), bytes.fromhex("4ff49172"), bytes.fromhex("4ff49173")
    a.label("D")                                       # r0 the number, r1 out
    a.raw(push); a.raw(size2); a.raw(sg.mov(4, 1))
    a.raw(cmp_w(0, STOCK_MAX)); a.bcc(HI, "d_none")
    a.ldr_lit(PC, "d_va")
    a.label("d_none"); a.ldr_lit(PC, "d_none_va")      # the amps' reader's own "none": the same frame, r4 = out
    a.label("W")                                       # r0 the number, r1 the record
    a.raw(cmp_w(0, STOCK_MAX)); a.bcc(HI, "no")
    a.raw(push); a.ldr_lit(6, "file"); a.raw(sg.mov(5, 0)); a.raw(size3)
    a.ldr_lit(PC, "w_va")
    a.label("K")                                       # r0 the number
    a.raw(cmp_w(0, STOCK_MAX)); a.bcc(HI, "no")
    a.raw(bytes.fromhex("38b5")); a.ldr_lit(3, "blank"); a.ldr_lit(5, "file"); a.raw(size2)
    a.ldr_lit(PC, "k_va")
    a.label("no"); a.raw(bytes.fromhex("7047"))        # bx lr
    return _done(a, "ABCDWK")


def _defaults(a):
    """The file with a record for each number up to MAX. Line 6's file area has room for 1,412 (two copies of 409,564 bytes). A file from
    before has 833, or fewer if an older firmware made it (812 on one Floor). So the first save or clear of any number first writes
    blank records ("none saved") from the file's end up to MAX, in the same open file: the file changes as a whole or not at all, as with any
    save. NUM2 began at 833 whatever the length: 812..832 became zeros, and a record that begins with 0 is "one is saved" (stock leaves such
    a gap too when a number far behind the end is saved). It begins at 833 at the latest: stock lets a file grow by a record of junk when its
    last one is saved. A file of an earlier build of ours (COUNT_WAS records) keeps them all: there the blank ones begin behind its last. Reading
    needs nothing: behind the end of the file is "none saved"."""
    PC = 15
    a.label("W"); a.raw(sg.mov(1, 5)); a.ldr_lit(2, "W_va"); a.raw(bytes.fromhex("01e0"))                # b over the next two
    a.label("K"); a.raw(sg.mov(1, 4)); a.ldr_lit(2, "K_va")
    # r1 the record's place in the file, r2 where to go on
    a.ldr_lit(3, "end833"); a.raw(eg.cmp_reg(1, 3)); a.bcc(EQ, "refuse")              # 833 is no block
    a.ldr_lit(0, "end"); a.raw(eg.cmp_reg(1, 0)); a.bcc(HS, "refuse")
    a.raw(bytes.fromhex("76b5"))                       # push {r1, r2, r4, r5, r6, lr}
    a.ldr_lit(4, "out"); a.raw(bytes.fromhex("256b")); a.raw(eg.cmp_reg(5, 0)); a.bcc(HS, "long")        # ldr r5, [r4, #0x30]: the length
    a.ldr_lit(6, "end_was"); a.raw(eg.cmp_reg(5, 6)); a.bcc(LO, "older"); a.raw(sg.mov(3, 6)); a.label("older")
    a.raw(eg.cmp_reg(5, 3)); a.bcc(LO, "short"); a.raw(sg.mov(5, 3)); a.label("short")                   # r5 where the blank ones begin
    a.ldr_lit(6, "blank"); a.raw(sg.mov(0, 6)); a.raw(sg.movs(1, 0)); a.raw(sg.movw(2, RECORD)); a.ldr_lit(3, "memset"); a.raw(sg.blx(3))
    a.raw(sg.movs(0, 8)); a.raw(eg.strb(0, 6, 0)); a.raw(sg.movs(0, 0xFF))
    for i in range(1, 5):
        a.raw(eg.strb(0, 6, i))
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 5)); a.raw(sg.movs(2, 0)); a.ldr_lit(3, "seek_va"); a.raw(sg.blx(3))
    a.label("more")
    a.raw(sg.mov(0, 4)); a.raw(sg.mov(1, 6)); a.raw(sg.movw(2, RECORD)); a.ldr_lit(3, "write"); a.raw(sg.blx(3))
    a.raw(sg.movw(0, RECORD)); a.raw(bytes.fromhex("2d18"))                           # adds r5, r5, r0
    a.ldr_lit(0, "end"); a.raw(eg.cmp_reg(5, 0)); a.bcc(LO, "more")
    a.label("long"); a.raw(bytes.fromhex("bde87640"))  # pop.w {r1, r2, r4, r5, r6, lr}
    a.raw(bytes.fromhex("9646"))                       # mov lr, r2
    a.raw(sg.movs(2, 0)); a.ldr_lit(0, "out"); a.ldr_lit(PC, "seek_va")
    a.label("refuse"); a.raw(bytes.fromhex("0c32" "1047"))                            # adds r2, #12; bx r2: to the close
    for name, v in (("W_va", 0x28126FB0 | 1), ("K_va", 0x281271C0 | 1), ("end833", RECORD * STOCK_COUNT), ("end", RECORD * COUNT),
                    ("end_was", RECORD * COUNT_WAS), ("out", OUT), ("memset", MEMSET | 1), ("seek_va", SEEK | 1), ("write", WRITE | 1)):
        a.word(name, v)


def _done(a, names):
    for name, va in (("a_ok_va", 0x28134F90), ("a_bad_va", 0x28134F9C), ("b_va", 0x281405F8), ("c_ok_va", 0x28147994),
                     ("c_bad_va", 0x281479F6), ("d_va", 0x28126F14), ("d_none_va", 0x281270A2), ("w_va", 0x28126F92),
                     ("k_va", 0x2812718A))[:5 if DEFAULTS else None]:
        a.word(name, va | 1)
    if not DEFAULTS:
        a.word("file", FILE)
    a.word("blank", BLANK)
    labels, pc = {}, 0
    for it in a.items:
        if it[0] == "label":
            labels[it[1]] = pc
        pc += a._size(it, pc)
    return a.assemble(0), {site: labels[n] for n, site in zip(names, sites(), strict=True)}


def patches(at):
    """{address: (stock bytes, new bytes)} with code() at `at`."""
    out = {va: (cmp_w(rn, STOCK_MAX), cmp_w(rn, MAX)) for va, rn in LIMITS.items()}
    out[MAP_SIZE] = sg.movw(2, 4 * NONE), sg.movw(2, 4 * COUNT)
    out.update({va: (struct.pack("<I", OLD_MAP), struct.pack("<I", MAP)) for va in MAP_PTRS})
    out.update({va: (struct.pack("<I", OLD_ITEMS), struct.pack("<I", ITEMS)) for va in ITEMS_PTRS})
    for site, off in code()[1].items():                # ldr.w pc, [pc, #0] reads the word at Align(its address + 4, 4)
        nop = b"\x00\xbf" * (site % 4 == 2)
        new = nop + struct.pack("<HHI", 0xF8DF, 0xF000, at + off | 1)
        was = sites()[site]
        out[site] = was, new + b"\x00\xbf" * ((len(was) - len(new)) // 2)
        assert len(out[site][0]) == len(out[site][1])
    if DEFAULTS:
        out[FILL] = sg.movw(4, STOCK_COUNT), sg.movw(4, COUNT)
    return out


def apply(im, place, log, tables_end, copy):
    """copy: seg2's copy of Entry 2, (start, end). -> (the code's address, that copy's MD5 as built)."""
    assert tables_end <= HOME and MAP + 4 * COUNT <= ITEMS and ITEMS + 4 * COUNT <= HOME_END <= copy[1]
    blob, _ = code()
    at = place(blob)
    assert at % 4 == 0
    for va, rn in {**SMALL, **AMP_FILE}.items():
        assert im.rd(va, 4) == cmp_w(rn, STOCK_MAX), f"{va:#x} is not stock's check"
    for va, (was, new) in patches(at).items():
        assert im.rd(va, len(was)) == was, f"{va:#x} is not stock: {im.rd(va, len(was)).hex()}"
        im.wr(va, new)
    im.wr(MAP, b"\xff" * (4 * COUNT))
    im.wr(ITEMS, bytes(4 * COUNT))
    log.append(f"block numbers up to {MAX} (NAM_KEY_NEW_IDS): {', '.join(f'{p} {n}' for n, p in IDS.items())}; tables of {COUNT} words at "
               f"{MAP:#x} and {ITEMS:#x}, {len(LIMITS)} checks, {len(sites())} detours ({len(blob)} B at {at:#x}); {NONE} stays 'no block'"
               + (f"; saved defaults up to {MAX} (NAM_KEY_NEW_DEFAULTS)" if DEFAULTS else ""))
    return at, hashlib.md5(im.rd(copy[0], copy[1] - copy[0])).hexdigest()


def verify(im, at):
    assert im.rd(at, len(code()[0])) == code()[0], "the number checks' code"
    for va, (_, new) in patches(at).items():
        assert im.rd(va, len(new)) == new, f"{va:#x}"
    assert im.rd(MAP, 4 * COUNT) == b"\xff" * (4 * COUNT) and not any(im.rd(ITEMS, 4 * COUNT))
