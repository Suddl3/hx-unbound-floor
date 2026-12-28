"""Key Listen Output routing, the main-program part (NAM_KEY_LISTEN_OUT=1, docs/SIDECHAIN.md step 4). Ported from
helix-floor-nam-lite listen_store_arm.py (GK32K + GK32L hook B; GK33 passed on the unit 2026-12-06) with two changes:
the setting is a field of a settings pack word (key_listen_settings.py: every change writes the WORD through the store
write; its value 0..3 reads on its VID and goes to the DSP as 1..4), and the constants and the label helper of nam-lite's
hook R (listen_route_arm.py, never installed here) are in this file.

nam-lite GK32I's hook R walked HD2_AppDSP1's parameters from the UI tick every ~0.5 s and froze the first-boot preset
rebuild (GK32J, the same build without it, passed 2026-12-04). Stock touches the models only from the settings store
write and the I/O sync, never from the tick. So hook W rides on the store write itself.

W. The settings store write WRITE = 0x2814f448(ctx, id, value, flag) (14 direct callers, no pointer to it; boot's
   settings load and every Global Settings change go through it). Its first 10 bytes (`push.w {r4-fp, lr};
   mov r5, r1; sub sp, #0x34; mov r8, r0`) become `movw ip; movt ip; bx ip` -> CAVE_W (lr still the caller's).
   CAVE_W: the stock write first, through TRAMP (those 10 bytes, then on at 0x2814f452), with the caller's r0..r3;
   its r0 is what CAVE_W returns. Then only if id == WORD and the write returned >= 0: v = the setting through the
   get on VID, + 1 (outside 1..4 -> 1); under the settings lock (the stock write has released it by then): HD2_AppDSP1, its parameter named keyListenOutput, its value, and the
   send {2, v} when it differs or can't be read. A model or parameter not there: nothing.
   So the value is sent when the owner changes Key Listen Output, and when boot's settings load writes it (if
   DSP1's model exists by then; otherwise the DSP keeps the map's init 1 = Phones: the safe direction).

B. (GK32L, boot=True; always built here) GK32K reset to Phones after a power-cycle: the boot settings load fills the
   setting without the store write, and the DSP word starts at the map's init 1. INIT = 0x28151320 (the settings init, called once from the boot
   sequence at 0x28093292; it loads every stored setting and writes the I/O ones to the models through the store
   write, so the models exist when it returns). Its first 8 bytes (`push.w {r4-r8,sb,lr}; sub sp,#0xc; movs r4,#0`)
   become `ldr.w pc, [pc, #0]; .word CAVE_B|1`. CAVE_B: the stock init through TB (those 8 bytes, then on at
   0x28151328); if it returned >= 0, the same steps as W, but the value is sent whatever the parameter holds (no
   compare: the parameter may already hold it while the DSP word doesn't). Its r0 is returned.

Stack: W uses 0x48 bytes (8-byte aligned, so the stock write runs on an aligned stack; it reads no stack
arguments); r4..r7 restored.
"""
import struct

import clear_listen_arm as cl
import excl_guard_arm as eg
import key_listen_settings as kls
import listen_table_arm as lt
import save_guard_arm as sg

WRITE, RESUME = 0x2814F448, 0x2814F452
STOCK = {WRITE: bytes.fromhex("2de9f04f" "0d46" "8db0" "8046")}   # push.w {r4-fp,lr}; mov r5,r1; sub sp,#0x34; mov r8,r0
# GK32L, hook B: the boot settings init (one caller, bl at 0x28093292; no pointer to it, no branch into its first 8 bytes)
INIT, INIT_RESUME = 0x28151320, 0x28151328
STOCK_B = {INIT: bytes.fromhex("2de9f043" "83b0" "0024")}          # push.w {r4-r8,sb,lr}; sub sp,#0xc; movs r4,#0
# (nam-lite listen_route_arm.py's constants: the stock calls hook W makes, each checked stock by apply)
GET, LOCK, UNLOCK, MUTEX = 0x28150828, 0x281567E0, 0x281569F8, 0x284E8098
MODEL, COUNT, ENUM, PGET, PSET = 0x28116710, 0x2811672C, 0x28116734, 0x281167D0, 0x281167BC
VID, WORD = kls.VID, kls.WORD   # Key Listen Output: read on its virtual ID (settings.py's fs_gv), written as its pack word
assert VID < 256 and WORD < 256
SEL, TYPE_INT = 1, 2            # HD2_AppDSP1 = the model of selector 1; an int value record
MIN, MAX = 1, 4
STRID_MAGIC = 0x4B4C4F55        # placeholder for keyListenOutput's string index, replaced by stage_sidechain.py --graphs
LR_STOCK = {GET: bytes.fromhex("b0f5bf7f"),                         # cmp.w r0, #0x17e (settings.apply hooks it later)
            MODEL: bytes.fromhex("0846" "40f091b9"),                # mov r0,r1; b.w 0x28156a38
            COUNT: bytes.fromhex("0846" "40f087b8"),                # mov r0,r1; b.w 0x28156840
            ENUM: bytes.fromhex("0846" "1146" "1a46" "40f029b9"),   # mov r0,r1; mov r1,r2; mov r2,r3; b.w 0x28156990
            PGET: bytes.fromhex("0846" "1146" "1a46" "40f017b9"),   # ... b.w 0x28156a08
            PSET: bytes.fromhex("0846" "1146" "1a46" "40f0edb9"),   # ... b.w 0x28156ba0
            LOCK: bytes.fromhex("5ff800f0"), UNLOCK: bytes.fromhex("5ff800f0")}   # ldr.w pc, [pc] (veneers)
IP = 12
FRAME = 0x34                                                     # + 20 pushed = 0x48
REC, CUR, INFO, RET = 0x00, 0x08, 0x10, 0x30
assert INFO + 32 <= RET and RET + 4 <= FRAME and (FRAME + 20) % 8 == 0
EQ, NE, LO, LT, GE, LS = 0x0, 0x1, 0x3, 0xB, 0xA, 0x9


def _labels(a):
    """{label or literal name: offset} of an Asm program (nam-lite listen_route_arm._labels)."""
    labels, pc = {}, 0
    for it in a.items:
        if it[0] == "label": labels[it[1]] = pc
        if it[0] == "word": labels[it[1]] = pc + (-pc) % 4
        pc += a._size(it, pc)
    return labels


def _steps(a, p, compare):
    """nam-lite hook R's steps 1..3 (labels prefixed p): ID -> HD2_AppDSP1 keyListenOutput under the settings lock. Ends
    at p+"out" (the caller's epilogue follows). compare: read the parameter and send only when it differs (hook W);
    else send whenever the parameter is there (hook B, boot)."""
    # 1. the setting, as stored
    a.raw(sg.movs(0, VID)); a.raw(eg.add_rd_sp(1, REC)); cl._call(a, "get")
    a.raw(sg.cmpi(0, 0)); a.bcc(LT, p + "out")
    a.raw(eg.ldr_sp(4, REC + 4))
    a.raw(sg.cmpi(4, MAX - MIN)); a.bcc(LS, p + "have")
    a.raw(sg.movs(4, 0))
    a.label(p + "have")
    a.raw(sg.addsi(4, MIN))
    # 2. the parameter, under the settings lock
    a.ldr_lit(0, "mutex"); cl._call(a, "lock")
    a.raw(sg.movs(0, 0)); a.raw(sg.movs(1, SEL)); cl._call(a, "model")
    a.raw(sg.mov(5, 0)); a.raw(sg.cmpi(0, 0)); a.bcc(EQ, p + "unlock")
    a.raw(sg.movs(0, 0)); a.raw(sg.mov(1, 5)); cl._call(a, "count")
    a.raw(sg.mov(6, 0)); a.raw(sg.movs(7, 0))
    a.label(p + "next")
    a.raw(eg.cmp_reg(7, 6)); a.bcc(GE, p + "unlock")
    a.raw(sg.movs(0, 0)); a.raw(sg.mov(1, 5)); a.raw(eg.add_rd_sp(2, INFO)); a.raw(sg.mov(3, 7))
    cl._call(a, "enum")
    a.raw(sg.addsi(7, 1)); a.raw(sg.cmpi(0, 0)); a.bcc(LT, p + "unlock")
    a.raw(eg.ldr_sp(0, INFO + 8)); a.ldr_lit(1, "strid"); a.raw(eg.cmp_reg(0, 1)); a.bcc(NE, p + "next")
    # 3. its value: send only when it differs (hook W) / always (hook B)
    if compare:
        a.raw(sg.movs(0, 0)); a.raw(sg.mov(1, 5)); a.raw(eg.ldr_sp(2, INFO + 0x10)); a.raw(eg.add_rd_sp(3, CUR))
        cl._call(a, "pget")
        a.raw(sg.cmpi(0, 0)); a.bcc(LT, p + "send")
        a.raw(eg.ldr_sp(0, CUR + 4)); a.raw(eg.cmp_reg(0, 4)); a.bcc(EQ, p + "unlock")
    a.label(p + "send")
    a.raw(sg.movs(0, TYPE_INT)); a.raw(eg.add_rd_sp(3, REC)); a.raw(eg.strb(0, 3, 0)); a.raw(eg.str_sp(4, REC + 4))
    a.raw(sg.movs(0, 0)); a.raw(sg.mov(1, 5)); a.raw(eg.ldr_sp(2, INFO + 0x10))
    cl._call(a, "pset")
    a.label(p + "unlock")
    a.ldr_lit(0, "mutex"); cl._call(a, "unlock_fn")
    a.label(p + "out")


def _program(strid, boot=False):
    a = lt.Asm()
    # ---- CAVE_W: entered by bx ip from WRITE's start; r0..r3 = the caller's arguments, lr = the caller's return
    a.label("W")
    a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(FRAME))
    a.raw(sg.mov(4, 1))                                  # the setting's ID
    a.bl("T")                                            # the stock write, r0..r3 as given
    a.raw(eg.str_sp(0, RET))
    a.raw(sg.cmpi(0, 0)); a.bcc(LT, "out")
    a.raw(sg.cmpi(4, WORD)); a.bcc(NE, "out")
    _steps(a, "", True)
    a.raw(eg.ldr_sp(0, RET))
    a.raw(eg.add_sp(FRAME)); a.raw(eg.pop_r4_r7_pc())
    # ---- TRAMP: WRITE's 10 stock bytes, then on into WRITE
    a.label("T")
    a.raw(STOCK[WRITE])
    a.ldr_lit(15, "resume")                              # ldr.w pc, =0x2814f453
    if boot:
        # ---- CAVE_B (GK32L): entered by ldr.w pc from INIT's start (the boot settings init, one caller); the
        # stock init first, then the setting is sent once, whatever the parameter holds
        a.label("B")
        a.raw(eg.push_r4_r7_lr()); a.raw(eg.sub_sp(FRAME))
        a.bl("TB")
        a.raw(eg.str_sp(0, RET))
        a.raw(sg.cmpi(0, 0)); a.bcc(LT, "b_out")
        _steps(a, "b_", False)
        a.raw(eg.ldr_sp(0, RET))
        a.raw(eg.add_sp(FRAME)); a.raw(eg.pop_r4_r7_pc())
        a.label("TB")
        a.raw(STOCK_B[INIT])
        a.ldr_lit(15, "resume_b")                        # ldr.w pc, =0x28151329
    names = (("get", GET), ("lock", LOCK), ("unlock_fn", UNLOCK), ("model", MODEL), ("count", COUNT),
             ("enum", ENUM), ("pget", PGET), ("pset", PSET), ("resume", RESUME))
    for name, va in names + ((("resume_b", INIT_RESUME),) if boot else ()):
        a.word(name, va | 1)
    a.word("mutex", MUTEX)
    a.word("strid", strid)
    return a


def offsets(strid=STRID_MAGIC, boot=False):
    return _labels(_program(strid, boot))


def build(strid=STRID_MAGIC, boot=False):
    """-> (code, offset of CAVE_W, offset of the STRID word) for a word-aligned base (position independent)."""
    a = _program(strid, boot)
    o = _labels(a)
    return a.assemble(0), o["W"], o["strid"]


def site_patches(cave_w, cave_b=None):
    t = cave_w | 1
    p = {WRITE: sg.movw(IP, t & 0xFFFF) + sg.movt(IP, t >> 16) + eg.bx(IP)}
    if cave_b is not None:                                # ldr.w pc, [pc, #0] at INIT (literal at INIT + 4)
        assert INIT % 4 == 0
        p[INIT] = bytes.fromhex("dff800f0") + struct.pack("<I", cave_b | 1)
    return p


def has_boot(im):
    """Hook B present at INIT (else INIT is stock)."""
    b = im.rd(INIT, 8)
    if b == STOCK_B[INIT]:
        return False
    assert b[:4] == bytes.fromhex("dff800f0"), f"boot settings init {INIT:#x} is neither stock nor hook B's: {b.hex()}"
    return True


def apply(im, put, log, boot=False):
    want = {**STOCK, **LR_STOCK, **(STOCK_B if boot else {})}
    for va, w in want.items():
        assert im.rd(va, len(w)) == w, f"Listen store-write / boot site or call {va:#x} is not stock: {im.rd(va, len(w)).hex()}"
    code, o_w, o_s = build(boot=boot)
    va = put(code)
    assert va % 4 == 0 and _program(STRID_MAGIC, boot).assemble(va) == code       # position independent
    assert struct.unpack_from("<I", code, o_s)[0] == STRID_MAGIC
    o = offsets(boot=boot)
    for site, b in site_patches(va + o_w, va + o["B"] if boot else None).items():
        assert len(b) == len((STOCK if site == WRITE else STOCK_B)[site])
        im.wr(site, b)
    log.append(f"Key Listen Output routing (hook W{' + B' if boot else ''}): {len(code)} B at {va:#x}; store write "
               f"{WRITE:#x} -> {va + o_w:#x} (trampoline -> {RESUME:#x}); pack word {WORD} written -> HD2_AppDSP1 keyListenOutput"
               + (f"; boot settings init {INIT:#x} -> {va + o['B']:#x} (trampoline -> {INIT_RESUME:#x}), then vid {VID:#x} "
                  f"sent once" if boot else "") + f"; string index placeholder at {va + o_s:#x}")
    return va, o_w


def verify(im, va, o_w, strid=None):
    """strid None: the placeholder (stage_main); else the patched index (stage_sidechain --graphs). Hook B by INIT."""
    boot = has_boot(im)
    code = build(STRID_MAGIC if strid is None else strid, boot)[0]
    assert im.rd(va, len(code)) == code
    o = offsets(boot=boot)
    assert o["W"] == o_w
    for site, b in site_patches(va + o_w, va + o["B"] if boot else None).items():
        assert im.rd(site, len(b)) == b
    return boot


def _imm16(b4):
    hw1, hw2 = struct.unpack("<2H", b4)
    return (hw1 & 0xF) << 12 | ((hw1 >> 10) & 1) << 11 | ((hw2 >> 12) & 7) << 8 | (hw2 & 0xFF)


def cave_from_site(im):
    """CAVE_W from the patched site (stage_sidechain --graphs: finds hook W as stage_main built it)."""
    b = im.rd(WRITE, 10)
    cave_w = (_imm16(b[4:8]) << 16 | _imm16(b[0:4])) & ~1
    assert site_patches(cave_w)[WRITE] == b, f"store write {WRITE:#x} is not hook W's: {b.hex()}"
    return cave_w
