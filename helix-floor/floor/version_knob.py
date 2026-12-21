"""Version knob on the Floor (env NAM_VERSION_KNOB=1, off by default; needs NAM_AMP_LIST=1): knob 1 of a NAM block, on
the first page where it is the Model, as Lock / Amp / Version (layout C of the design note).

- Amp: the stock Model knob (turn, press-and-turn, hold).
- Version (NAM A2 Lite, NAM Lite 16, NAM Lite 14 only): a turn changes the block's type to the next version (A2 Lite ->
  Lite 16 -> Lite 14, stopping at the ends), keeping the capture number and the other knob values (vk_keep: the stock
  type change of the joystick, 0x28148a8c, with the 8 parameters read before and written back after). The label reads
  "Version", the value text the version's name, Look A's dial the version's place. Press-and-turn is refused.
- Locked: a turn and a press-and-turn change nothing; a padlock shows right of the "Model" label (vk_frame, drawn
  into each frame before it is shown), the value text stays the stock's.
A short press cycles the state: Global Settings > Unbound "Model Knob / Lock" On (default) Locked -> Amp -> Version ->
Locked (NAM A2 Full / NAM Pedal: Locked <-> Amp); Off Amp <-> Version (Full / Pedal: the stock press). Hold stays stock.
Every block selection (a preset load's too) starts again in Locked (On) or Amp (Off). The block-type cards NAM A2 Lite /
Lite 16 / Lite 14 picked from the browser on a block of that family keep the number and values the same way.

Kept by a version change (v7.3; the stock type change drops them, vk_esave / vk_erun make them again): the block's
EXP 1 / EXP 2 and footswitch controller entries, at most 8 (KEEP_ALL, narrowed by env NAM_VERSION_KNOB_KEEP), with
their Min / Max and a footswitch's Momentary type. NOT kept: snapshot controller entries, a footswitch's own label and
colour (it comes back with the defaults), each snapshot's own value of a parameter on a footswitch, and every entry of
a block with more than 8.

m4/version_knob.s (position independent; bytes and symbols checked in) holds the code. Patches:
- the word 0x280b0170 of the knob panel key listener's release table (code 12, knob 1; stock 0x280b01a3) -> vk_key;
- the first 8 bytes of the knob turn step 0x280ab060 -> vk_turn (it replays them);
- the first 8 bytes of the selection store 0x28105694 -> vk_sel (it replays them and the bl they cut);
- the 8-byte windows 0x280ad368 / 0x280ad4c4 (value text) -> vk_text8 / vk_text7, 0x280ad3b4 (name) -> vk_name;
- the amp list's al_data old-assign word -> vk_assign (which goes on to the old target for everything not its own).
Each checked against its stock bytes; no branch lands inside a window. The code goes in last (apply_l6ia, after the amp
list and the full note) at HOME in segment 2's unused DSP-program copy (v7.3; before: the tables' hole, below the amp
list's NAMES). A build without NAM_VERSION_KNOB=1 is byte for byte as before.

    python version_knob.py --assemble [--update-symbols]   write m4/version_knob.bin and m4/version_knob.json
    python version_knob.py --check                         verify them without changing them
    python version_knob.py --l6ia IN.l6ia OUT.l6ia         the patch step on a built image
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import settings  # noqa: E402
import version_knob_settings  # noqa: E402

SRC = os.path.join(HERE, "m4", "version_knob.s")
BIN = os.path.join(HERE, "m4", "version_knob.bin")
SYMS = os.path.join(HERE, "m4", "version_knob.json")
ENABLED = version_knob_settings.ENABLED
LOCK = version_knob_settings.SETTINGS[0]     # Global Settings > Unbound "Model Knob / Lock" (declared apart)
SYMBOLS = ("vk_key", "vk_turn", "vk_sel", "vk_text8", "vk_text7", "vk_name", "vk_assign", "vk_keep", "vk_step",
           "vk_versions", "vk_set", "vk_on", "vk_old", "vk_anc", "vk_bound", "vk_state", "vk_path", "vk_selw", "vk_fld",
           "vk_pids", "vk_vlabel", "vk_vnames", "vk_drawn", "vk_mem", "vk_busy", "vk_shown",
           "vk_late", "vk_restore", "vk_tr", "vk_pend", "vk_tgt", "vk_idx", "vk_lockb", "vk_esave", "vk_earm",
           "vk_erun", "vk_emask", "vk_ents", "vk_ret4", "vk_frame", "vk_pnext")
# Where the module goes (v7.3): a fixed home in the NAM block of segment 2's unused DSP-program copy (amp_list.BLOCK,
# 0x28040000..0x28050000, right below Browsing), above the amp list's ITEMS and NAMES. Segment 2 is part of Entry 0: the
# boot loader copies it from the image into SDRAM as it does Browsing's module, the NAM tables (0x28001000) and the
# bridge port (0x28078000); every 12-18 SDRAM dump (version-knob-20261218 floor-v1 F1..G1b, floor-v2 P1..P3) still holds
# the image's bytes in 0x28011000..0x28050000, so nothing writes there at run time. 20 KB are kept for the module (4.2 KB
# today); the build checks they still hold the stock copy (HOME_MD5) before writing, as stage_browse does for its own.
HOME, HOME_END = 0x28043000, 0x28048000
HOME_MD5 = "89a0340eff6e240332c90165e5182811"           # 3.80.0's bytes at HOME..HOME_END (the DSP-program copy)
PIDS = (380, 516, 572, 383, 768)        # A2 Lite, Lite 16, Lite 14 (the versions, in order), A2 Full, Pedal
VERSIONS = PIDS[:3]
VNAMES = (b"A2 Lite", b"Lite 16", b"Lite 14")
VLABEL = b"Version"
NPARAM = 8

KEY_TABLE, KEY_CODE = 0x280B0148, 12
KEY_WORD = KEY_TABLE + 4 * (KEY_CODE - 2)               # 0x280b0170
KEY_STOCK, KEY_DONE = 0x280B01A3, 0x280B0021
TURN, SEL_STORE = 0x280AB060, 0x28105694
TEXT8, TEXT7, TEXT_RET = 0x280AD368, 0x280AD4C4, 0x280AD370
NAME, NAME_RET = 0x280AD3B4, 0x280AD37C
SEL_WORD = 0x281F2030
PANEL = 0x28185254
# The padlock (version_knob.s, its own section): the paint task's one call of the frame present's trampoline
# (0x28156870, whose literal Look A takes at boot) becomes a bl to vk_frame, which goes on to the trampoline.
PRESENT_CALL, PRESENT = 0x28089F56, 0x28156870

# The trace ring (version_knob.s vk_tr): sdram-top between trace_send's log (ends 0x29f03610) and floor_sharc's
# control block (0x29f05000), which every v1 dump shows untouched (power-on noise, the same in each). Read it with the
# peek tool: 0x29f04000, 0x400 bytes.
TRACE, TR_N, TR_MAGIC = 0x29F04000, 63, 0x52544B56
TRACE_SIZE = 16 + 16 * TR_N
TRACE_DOC = """Header {'VKTR', count, 0, 0}; record k (k = 0, 1, ...) at 0x29f04010 + 16 * (k mod 63): {code | param << 8 |
k << 16, a, b, c}. Codes: 01 vk_keep entered (block, target preset id, selection word); 02 i read before (type,
value, get's result); 03 the type change returned (result, the descriptor's preset id right after); then the restore
now (base 0x10) and late (base 0x20): b+4 i read (type, value, result), b+5 i set (result, the saved value, stage:
1 not ready, 2 ctx not ok, 3 resolve failed, 4 set called), b+6 i read back (type, value, result), b+7 the number
settled (the adjust's result, the number after); 08 a late look from knob 1's draw (preset id drawn, looks so far,
the target); 0A the pending restore ended (0 all in place, 1 32 looks, 2 another block selected); 0B a selection
store (block, path, pending). v7, the controller entries: 30 saved (rows kept, block, rows left out); 31 i left
out (controller, slot, the word); 36 a draw waited for the step's drop (draws, the row still there); 32 i re-created
(controller | slot << 8, the assignment's result, the row or 0); 34 i bounds sent (min, max as float bits, the row);
38 i a footswitch's Momentary type restored (controller, the type, the switch's type byte read back); 35 done (entries, rows found); 37 gave up (1 more than 4 rows, 2 another block selected, 3 the late restore ran out
of looks, 4 the block's rows still there after 16 draws, 5 the type change failed; then the entries, the block)."""


def decode_trace(b):
    """The ring's bytes (TRACE_SIZE from TRACE) -> [(k, code, param, a, b, c)] oldest first; [] without the magic."""
    magic, count = struct.unpack_from("<2I", b, 0)
    if magic != TR_MAGIC:
        return []
    out = []
    for k in range(max(0, count - TR_N), count):
        w0, a, b_, c = struct.unpack_from("<4I", b, 16 + 16 * (k % TR_N))
        out.append((k, w0 & 0xFF, (w0 >> 8) & 0xFF, a, b_, c))
    return out

STOCK = {
    KEY_WORD: struct.pack("<6I", *([KEY_STOCK] * 6)),
    0x280B0136: bytes.fromhex("6278931e0f2b3ff670af01a151f823f0"),
    0x280B01A2: bytes.fromhex("a2f10c0b05eb0b0292f88010"),
    0x280B0020: bytes.fromhex("67b0bde8f08f"),
    0x280B0B00: bytes.fromhex("002182f8801063782b4483f87c10"),
    TURN: bytes.fromhex("2de9f04304469db0"),                         # push.w {r4-r9, lr}; mov r4, r0; sub sp, #0x74
    0x280AE8FE: bytes.fromhex("3a462846fcf7adfb"),                   # the plain turn (r3 0)
    0x280AE8CA: bytes.fromhex("6178284601233a46"),                   # press-and-turn (r3 1)
    SEL_STORE: bytes.fromhex("38b50c4605460ff0bff941f01bff"),
    0x281056A2: bytes.fromhex("054bc3f8d85083f8dc40"),
    0x281056B8: struct.pack("<I", SEL_WORD - 0xD8),
    TEXT8: bytes.fromhex("4146204620f060fd"),                        # mov r1, r8; mov r0, r4; bl 0x280cde30
    0x280AD370: bytes.fromhex("2c992046"),                           # ldr r1, [sp, #0xb0]; mov r0, r4 (the slider)
    TEXT7: bytes.fromhex("3946204620f0b2fc"),                        # mov r1, r7; mov r0, r4; bl 0x280cde30
    0x280AD4CC: bytes.fromhex("50e7"),                               # b 0x280ad370
    0x280AD3B2: bytes.fromhex("5146204620f025fadfe7"),               # mov r1, sl; mov r0, r4; bl 0x280cd804; b 0x280ad37c
    0x280AD17C: bytes.fromhex("2de9f04fb5b01d468246"),
    0x280CDE30: bytes.fromhex("052800d97047"),
    0x280ADCA8: bytes.fromhex("2de9f04f0446a9b00029"),
    0x28148A8C: bytes.fromhex("0123"),                               # the joystick's stub: movs r3, #1 (or the filter's jump)
    PRESENT_CALL: bytes.fromhex("ccf08bfc"),                         # bl 0x28156870 (the frame present)
    PRESENT: bytes.fromhex("5ff800f0"),                              # its trampoline: ldr.w pc, [pc, #-0]
}
STOCK_OR_JUMP = {0x28148A8C}            # a stub another module may have turned into its jump (ldr.w pc, [pc])


def assemble(*, check=False, update_symbols=False, source=None):
    """Assemble in temporary files; validate the symbol map before publishing (as knob_lock / ir_filter). source: the .s
    text to assemble instead of the file (the tests' mutants): (code, syms), nothing written or compared."""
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
        raise ValueError("Assembled version_knob symbols differ from the committed map; review before --update-symbols.")
    if check:
        if open(BIN, "rb").read() != code:
            raise ValueError("Assembled version_knob bytes differ from the committed binary.")
    else:
        open(BIN, "wb").write(code)
        if syms != expected:
            with open(SYMS, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def check_layout(code, syms):
    assert set(syms) == set(SYMBOLS), sorted(set(SYMBOLS) ^ set(syms))
    for k in ("vk_on", "vk_old", "vk_anc", "vk_selw"):
        assert syms[k] % 4 == 0, k
    assert syms["vk_old"] == syms["vk_on"] + 4 and syms["vk_anc"] == syms["vk_old"] + 4
    assert syms["vk_bound"] == syms["vk_anc"] + 12 and syms["vk_state"] == syms["vk_bound"] + 1
    assert syms["vk_path"] == syms["vk_bound"] + 2 and syms["vk_selw"] == syms["vk_bound"] + 4
    assert syms["vk_fld"] == syms["vk_selw"] + 4
    assert struct.unpack_from("<6H", code, syms["vk_pids"]) == PIDS + (0,), "vk_pids is not PIDS"
    assert code[syms["vk_vlabel"]:syms["vk_vlabel"] + len(VLABEL) + 1] == VLABEL + b"\0"
    for i, n in enumerate(VNAMES):
        assert code[syms["vk_vnames"] + 8 * i:syms["vk_vnames"] + 8 * i + 8] == n + b"\0"
    assert struct.unpack_from("<I", code, syms["vk_pnext"])[0] == PRESENT | 1, "vk_pnext is not the present's trampoline"


def switch_words(c, syms):
    """The lock setting's words: its pack word's value address and its field (settings.py), as ir_filter's."""
    s, p = LOCK, settings.registry(LOCK.key)
    struct.pack_into("<I", c, syms["vk_on"], settings.RECORDS + settings.RECORD * p.word + settings.VALUE)
    struct.pack_into("<6B", c, syms["vk_fld"], p.lsb, (1 << p.width) - 1, s.default - s.min, s.min, s.max, s.default)


# The controller entries a version step keeps (vk_emask, bit c: controller c): EXP 1 and EXP 2 (bits 1, 2) and the
# twelve footswitches (controllers 6..17, bits 0x3ffc0). Env NAM_VERSION_KNOB_KEEP (a number, 0x.. or decimal) narrows
# it for a build: only bits of KEEP_ALL, 0 the part off. Never the snapshot controller (0x13).
KEEP_ALL = 0x3FFC6
KEEP_ENV = "NAM_VERSION_KNOB_KEEP"


def keep_mask(env=None):
    v = (os.environ if env is None else env).get(KEEP_ENV, "")
    mask = int(v, 0) if v.strip() else KEEP_ALL
    assert mask & ~KEEP_ALL == 0, f"version knob: {KEEP_ENV}={v}: only bits of {KEEP_ALL:#x} (EXP 1/2, footswitches)"
    return mask


def build(anc, old, code=None, syms=None, mask=None, ret4=0):
    """The module's bytes with its words written: anc the folder's NAM A2 Lite / Lite 16 / Lite 14 items (0: none), old
    the amp list's old assign target, mask vk_emask (None: keep_mask()), ret4 vk_ret4 (the amp list's D_RET4: Browsing's
    call of the assign stub, 0 none). -> (code, syms)."""
    if code is None:
        code, syms = load()
    check_layout(code, syms)
    assert len(anc) == 3 and old & 1
    c = bytearray(code)
    switch_words(c, syms)
    struct.pack_into("<I", c, syms["vk_emask"], keep_mask() if mask is None else mask)
    struct.pack_into("<I", c, syms["vk_ret4"], ret4)
    struct.pack_into("<I", c, syms["vk_old"], old)
    struct.pack_into("<3I", c, syms["vk_anc"], *anc)
    return bytes(c), syms


def tramp(target):
    return bytes.fromhex("dff800f0") + struct.pack("<I", target | 1)


def bl(at, to):
    """The Thumb-2 bl at `at` to `to` (Thumb), as its bytes."""
    off = to - (at + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24)
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    j1, j2 = 1 - (i1 ^ s), 1 - (i2 ^ s)
    return struct.pack("<HH", 0xF000 | (s << 10) | ((off >> 12) & 0x3FF), 0xD000 | (j1 << 13) | (j2 << 11) |
                       ((off >> 1) & 0x7FF))


def site_patches(base, syms):
    """{address: bytes} of the code patches (the al_data word is apart: amp_words), the module at `base`."""
    assert base % 4 == 0
    return {
        KEY_WORD: struct.pack("<I", (base + syms["vk_key"]) | 1),
        TURN: tramp(base + syms["vk_turn"]),
        SEL_STORE: tramp(base + syms["vk_sel"]),
        TEXT8: tramp(base + syms["vk_text8"]),
        TEXT7: tramp(base + syms["vk_text7"]),
        NAME: tramp(base + syms["vk_name"]),
    }


def frame_patch(base, syms):
    """{address: bytes} of the padlock's patch: the paint task's call of the frame present -> bl vk_frame. A bl reaches
    +-16 MB: the module at its home (segment 2), not in local SRAM."""
    return {PRESENT_CALL: bl(PRESENT_CALL, base + syms["vk_frame"])}


WINDOWS = ((TURN, 8), (SEL_STORE, 10), (TEXT8, 8), (TEXT7, 8), (NAME, 8), (PRESENT_CALL, 4))


def branch_targets(rd, lo=0x28000000, hi=0x28156D20):
    """Every Thumb branch / bl / cbz target in Entry 0's segment 2 (rd(va, n) reads it)."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    md.skipdata = True
    out = set()
    for i in md.disasm(rd(lo, hi - lo), lo):
        if i.mnemonic.startswith(("b", "cb")) and i.op_str.startswith("#"):
            out.add(int(i.op_str[1:], 16))
    return out


def check_windows(rd):
    """Assert no branch lands inside a window (its first byte excepted) and no Thumb word names one. Needs capstone."""
    targets = branch_targets(rd)
    words = set(struct.unpack("<%dI" % (0x156D20 // 4), rd(0x28000000, 0x156D20)))
    for va, n in WINDOWS:
        inside = {t for t in targets if va < t < va + n} | {w & ~1 for w in words if va < (w & ~1) < va + n and w & 1}
        assert not inside, f"version knob: a branch or table goes into the window {va:#x}: {sorted(map(hex, inside))}"
    return True


def amp_list_of(im):
    """The amp list in a built image: (its base, its syms, al_data's address, NAMES address)."""
    import amp_list as AL
    code, syms = AL.load()
    tr = im.rd(AL.ASSIGN_STUB, 8)
    assert tr[:4] == AL.TRAMP, "version knob: no amp list in this image (NAM_AMP_LIST=1 first)"
    base = (im.u32(AL.ASSIGN_WORD) & ~1) - syms["al_assign"]
    assert im.rd(base, syms["al_data"]) == code[:syms["al_data"]], "version knob: the amp list's code is not as built"
    names = im.u32(base + syms["al_data"] + AL.D["NAMES"])       # (the build's word: AL.NAMES_AT)
    return base, syms, base + syms["al_data"], names


def place(im, size):
    """The module's address: HOME, once HOME..HOME_END is checked to hold the stock DSP-program copy. -> address."""
    import hashlib
    assert size <= HOME_END - HOME, f"version knob: {size} B, room {HOME_END - HOME}"
    if hashlib.md5(im.rd(HOME, HOME_END - HOME)).hexdigest() != HOME_MD5:
        raise SystemExit(f"version knob: {HOME:#x}..{HOME_END:#x}, the module's home, no longer holds the stock bytes: "
                         "something else in this build is there")
    return HOME


def check_params(e4):
    """Entry 4 (the model database): NAM A2 Lite, NAM Lite 16 and NAM Lite 14 have the same 8 parameters in the same
    order (vk_keep writes parameter i back as parameter i). -> their names."""
    import stage_main as sm
    info = sm.pa.parse_entry3_full(e4)
    names = {}
    for m in ("HD2_AmpNAMLite", "HD2_AmpNAMLite16", "HD2_AmpNAMLite14"):
        mod = sm.pa.find_model(info, m)
        names[m] = [(p["name"], p["type"]) for p in mod["params"]]
    first = names["HD2_AmpNAMLite"]
    assert len(first) == NPARAM and all(v == first for v in names.values()), f"version knob: the parameters differ {names}"
    for m in names:                                     # the Model (Index, an int stored as its float's bits): 1..128,
        p0 = sm.pa.find_model(info, m)["params"][0]     # vk_set's guard (MODEL_MIN..MODEL_MAX, 128 left out) inside it
        lo, hi = (struct.unpack("<I", struct.pack("<f", p0[k]))[0] for k in ("min", "max"))
        assert (p0["name"], p0["type"], lo, hi) == ("Index", 2, 1, 128), f"version knob: {m}'s Model range {lo}..{hi}"
    return [n for n, _ in first]


def apply_e0(e0, e4=None):
    """Entry 0 -> (Entry 0 with the version knob, info, log)."""
    import stage_main as sm
    import amp_list as AL
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import l6ia
    im = sm.Image(e0)
    for va, want in STOCK.items():
        got = im.rd(va, len(want))
        if va in STOCK_OR_JUMP and got != want:
            assert im.rd(va, 4) == AL.TRAMP, f"version knob: {va:#x} is neither stock nor a jump: {got.hex()}"
            continue
        assert got == want, f"version knob: {va:#x} is not stock: {got.hex()}"
    try:
        import capstone  # noqa: F401
        check_windows(im.rd)
    except ImportError:
        pass
    al_base, al_syms, al_data, names = amp_list_of(im)
    anc = struct.unpack("<4I", im.rd(al_data + AL.D["ANC"], 16))
    arr, _, items_in = AL.folder(im)
    by = {a: p for a, _, p in items_in}
    assert [by[a] for a in anc] == list(AL.ANCHOR_PIDS), "version knob: the amp list's anchors are not the folder's"
    old_word = al_data + AL.D["OLDASSIGN"]
    old = im.u32(old_word)
    ret4 = im.u32(al_data + AL.D["RET4"])
    code, syms = load()
    base = place(im, len(code))
    mod, syms = build(anc[:3], old, code, syms, ret4=ret4)
    patches = {base: mod, **site_patches(base, syms), **frame_patch(base, syms), old_word: struct.pack("<I", (base + syms["vk_assign"]) | 1)}
    for va, b in patches.items():
        im.wr(va, b)
    log = [f"Version knob: module {len(code)} B at {base:#x} (segment 2's DSP-program copy, {HOME:#x}..{HOME_END:#x}; "
           f"Browsing's pick {ret4:#x}); release table "
           f"{KEY_WORD:#x} -> vk_key, turn {TURN:#x}, selection store {SEL_STORE:#x}, value text {TEXT8:#x} / {TEXT7:#x}, "
           f"name {NAME:#x}, frame present call {PRESENT_CALL:#x} (the padlock); al_data old assign {old_word:#x}: {old:#x} -> vk_assign; lock setting "
           f"{LOCK.key} (vid {settings.vid(LOCK.key):#x}); entries kept across a version step: controllers "
           f"{struct.unpack_from('<I', mod, syms['vk_emask'])[0]:#x} ({KEEP_ENV})"]
    if e4 is not None:
        log.append(f"Version knob: NAM A2 Lite / Lite 16 / Lite 14 parameters {check_params(e4)}")
    out = l6ia.fix_internal_crcs(bytes(im.b))
    return out, dict(base=base, patches=patches, anc=anc[:3], old=old, ret4=ret4), log


def verify_e0(new, old, info):
    """Every changed byte of Entry 0 is the module or one of its patches; the layout as before."""
    import stage_main as sm
    a, b = sm.Image(new), sm.Image(old)
    for va, p in info["patches"].items():
        assert a.rd(va, len(p)) == p, f"version knob: the patch at {va:#x}"
    assert len(new) == len(old) and a.segs == b.segs, "version knob: Entry 0's layout changed"
    changed = 0
    for _, p, n, d, _ in a.segs:
        for i in range(n):
            if a.b[p + i] != b.b[p + i]:
                va = d + i
                assert any(pva <= va < pva + len(pb) for pva, pb in info["patches"].items()), f"version knob: {va:#x}"
                changed += 1
    return f"version knob read back: {changed} bytes changed in Entry 0's segments, all in the module and its patches"


def apply_l6ia(src, dst):
    """A built L6IA (with the amp list) -> the same with the version knob (only Entry 0 changes, as the amp list's
    step). -> log lines."""
    import stage_main as sm
    pa, l6ia = sm.pa, sm.l6ia
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new, info, log = apply_e0(e0, pa.get_entry_swapped(data, sm.E_DB))
    log.append(verify_e0(new, e0, info))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for k in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k), f"version knob: Entry {k} changed"
    open(dst, "wb").write(img)
    return log


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"{len(code)} bytes; {syms}")
    elif sys.argv[1:2] == ["--l6ia"] and len(sys.argv) == 4:
        print("\n".join(apply_l6ia(sys.argv[2], sys.argv[3])))
    else:
        sys.exit(__doc__)
