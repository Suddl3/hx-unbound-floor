#!/usr/bin/env python3
"""Key Listen, DSP part (NAM_KEY_LISTEN=1, step 3 of docs/SIDECHAIN.md): hear a Sidechain/Key block's key on the
headphones. Ported from helix-floor-nam-lite GK14..GK30 (stage_key_listen.py; passed on the unit 2026-12-01 with
every guard), with one change: ListenRead takes DSP0's feed straight from DSP1's link frame (channels 2 / 3) instead
of two DSP1 receive members, so Key Listen needs no DSP1 members and does not depend on Headphones Monitor
(nam-lite docs/GATE_KEY_PORT_PLAN.md, step 0 point 2).

The listen feed is stereo bus 11 (no stock graph uses it): left = the key (summed over listening blocks), right =
the "listening" flag (1.0 per listening block).

Entry 2 (DSP code), two primitives under two ids no graph and no model blob uses (0x838, 0x105), in the code of 0x105
(ISA 0x8ea2d..0x8ea4e) and in 0x8cd0d..0x8cd3a, a square root and a fast sine of the C library that nothing calls
(scripts/dsp_dead_code.py; the same place on the Floor, LT and Rack). Up to 2026-12-27 the second was 0x449's code, which the
Legacy filters V Tron and Voice Box run, so they left the unit. 0x104's code from 0x8ea4e stays stock: Entry 6 uses
0x104, and GK32 overwrote it and did not boot. Up to 2026-12-25 ListenWrite was 0x20f, which no graph names, but the ten
wahs' model blobs swap it in as their filter (a tree row's word 1): every build with Key Listen had broken wahs.
  ListenWrite 0x838  adds the key buffer into bus 11 left and 1.0 into bus 11 right
  ListenRead  0x105  the stock stereo read of its bus (the headphone bus 10), then: key = bus 11 + DSP0's feed (link
                     channels 2 / 3 in this DSP's frame, DM(0xc74d3) + 32 / + 48), flag the same; where the flag
                     is >= 0.5, both channels = the key; bus 11 zeroed (its only reader on DSP1)
  registry rows 0x2000e8 / 0x200598 take the stock stereo write / read rows' functions (state = bus number);
Entry 5, Blob 0 (stage_sidechain.py):
  Hard Gate Key  ListenWrite of buffer 1 (the key after the key filters) before the output member, enabled by
                 root port 0 (the composite's first root port, header word 0 = 1, as nam-lite GK3's Peek)
  DSP0           member 85 (stereo read of bus 1 -> link channels 2 / 3, which DSP1 never receives): bus 11
  DSP1           the headphone bus 10 read (197, or 238 with Headphones Monitor): stock stereo read -> ListenRead
                 (the --graphs pass, after Headphones Monitor's stage, which checks the stock headphone group)
The model blob: an int input on slot 9 (Key Listen) writing root port 0. Entry 4: KeyListen (slot 9, Off / On,
"Key Listen" / "Listen"). Entry 0: DSP cost + 10 (GK30: 170 -> 180).
"""
import os
import random
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import key_words  # noqa: E402
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, os.path.join(TOOLS, "sharc"))
import sasm  # noqa: E402
import ssim  # noqa: E402

ENABLED = os.environ.get("NAM_KEY_LISTEN") == "1"
# ---- Entry 2
REG = 0x200000
LW_ID, LR_ID = 0x838, 0x105
LW_REC, LR_REC = 0x2000e8, 0x200598
AREA_W, AREA_R = (0x8ea2d, 0x8ea4e), (0x8cd0d, 0x8cd3a)              # 0x105's code (33 instructions), the unused sine (45)
AREA_CRC = {AREA_W: 0xc510254c, AREA_R: 0x9e6203de}                  # stock
KEEP = {(0x8ea06, 0x8ea2d): 0x6022be32, (0x8ea4e, 0x8ea66): 0xbf7a3595}   # 0x20f's code (the wahs), 0x104's: stays stock
WAH_REC, WAH_ROW = 0x200590, [0x20f, 0x61636e, 0x0, 0x0, 0x616253, 0x8ea06, 0x9, 0x6]
STOCK_RECS = {LW_REC: [0x838, 0x60d1bc, 0x0, 0x0, 0x60d0f6, 0x8d0dd, 0x8, 0x4],
              WAH_REC: WAH_ROW,
              LR_REC: [0x105, 0x616497, 0x0, 0x0, 0x6163cc, 0x8ea2d, 0x4, 0x3],
              0x200318: [0x261a, 0x610f68, 0x0, 0x0, 0x610f4f, 0x8d953, 0x1, 0x0],   # stereo read
              0x2003e0: [0x25e8, 0x611b94, 0x0, 0x0, 0x611b7b, 0x8dc37, 0x1, 0x0]}   # stereo write
S_READ, S_WRITE = 0x8d953, 0x8dc37
S_CRC = {S_READ: 0x9a01565d, S_WRITE: 0xdbc714b9}                    # 24 instructions each, stock
ST_READ, ST_WRITE = 0x261a, 0x25e8
SBUS, SBUS_N, SBUS_W = 0xe70d2, 12, 32                               # stereo buses: base, count, words each
SBUS_N_AT = 0xe3f4e                                                  # the stereo bus count word
LBUS, HBUS = 11, 10                                                  # the listen bus, the headphone bus
LBUS_A = SBUS + SBUS_W * LBUS
FRAME_PTR = 0xc74d3                                                  # DM word: this DSP's link frame (16 words a channel)
LINK_L, LINK_R = 2, 3                                                # DSP0's member 85 sends bus 11 there
RECV = 0x8da35                                                       # the stock link receive (0x232b)
MODE1_SAVE = 0xe3d33                                                 # the stock read's MODE1 save word
SRC = f"""
.section pm {AREA_W[0]:#x}
LW:     B12 = {LBUS_A:#x};     // ListenWrite: bus 11 left += key, right += 1.0 (I1 = the key buffer)
        L12 = 0;
        M12 = 1;
        L1 = 0;
        M1 = 1;
        R2 = 1.0;
        LCNTR = 16, DO lw1 UNTIL LCE;
        R0 = DM(I1, M1);
        R1 = PM(0, I12);
        F1 = F0 + F1;
lw1:    PM(I12, M12) = R1;
        LCNTR = 16, DO lw2 UNTIL LCE;
        R1 = PM(0, I12);
        F1 = F1 + F2;
lw2:    PM(I12, M12) = R1;
        RTS (LR);
.section pm {AREA_R[0]:#x}
LR:     CALL {S_READ:#x};      // ListenRead: the stock read of bus 10 -> I2 (32 words: left 16, right 16)
        I2 = B2;
        L2 = 0;
        M2 = 1;
        B3 = B2;
        L3 = 0;
        M3 = 1;
        B12 = {LBUS_A:#x};
        L12 = 0;
        M12 = 1;
        R5 = DM({FRAME_PTR:#x});   // DSP0's feed: link channels 2 (key) and 3 (flag) in this DSP's frame
        R3 = {16 * LINK_L};
        R5 = R5 + R3;
        I1 = R5;
        L1 = 0;
        M1 = 1;
        MODIFY(I3, 16);         // I3 = the right half
        R2 = 0;
        R15 = 0.5;
        LCNTR = 16, DO lr1 UNTIL LCE;
        R0 = PM(0, I12);        // key: bus 11 (this DSP's blocks) + DSP0's
        R5 = DM(0, I1);
        F0 = F0 + F5;
        R1 = PM(16, I12);       // flag: the same
        R5 = DM(16, I1);
        F1 = F1 + F5;
        MODIFY(I1, M1);
        PM(16, I12) = R2;       // bus 11 zeroed as it is read
        PM(I12, M12) = R2;
        R3 = DM(0, I2);
        R4 = DM(0, I3);
        COMP(F1, F15);
        IF GE R3 = PASS R0;
        COMP(F1, F15);
        IF GE R4 = PASS R0;
        DM(I2, M2) = R3;
lr1:    DM(I3, M3) = R4;
        RTS (LR);
"""
# ---- Entry 5
DSP0, DSP1 = 0x600000, 0x600001
LINK_SEND, LINK_RECV = 0x232a, 0x232b
D0_RD = 85                                  # DSP0: stereo read of bus 1 -> link 2 / 3 (86 / 87)
HP_NEXT = (0x80, 0x80, 0x2aab, 0x2aab)      # DSP1: the headphone read feeds the phones gains / outputs
PORT = 0                                    # Hard Gate Key's root port that enables ListenWrite
# ---- the model blob, Entry 4, Entry 0
SLOT, NAME = 9, "KeyListen"
LABELS = ("Off", "On")
DISPLAY, SHORT = f"{key_words.WORD} Listen", "Listen"
COST_ADD = 10                               # GK30: 170 -> 180


def pm_crc(pm, a, n):
    return zlib.crc32(b"".join(pm[a + k].to_bytes(6, 'little') for k in range(n))) & 0xffffffff


def place(src, name):
    """Assembled: {address: instruction}, symbols; one section in each of the two areas, and it fits."""
    secs, syms = sasm.assemble(src, name)
    assert [s.kind for s in secs] == ["pm"] * 2 and [s.addr for s in secs] == [AREA_W[0], AREA_R[0]]
    for s, (lo, hi) in zip(secs, (AREA_W, AREA_R)):
        assert lo + len(s.words) <= hi, f"the Listen code does not fit: {len(s.words)} of {hi - lo}"
    return {s.addr + k: int(x) for s in secs for k, x in enumerate(s.words)}, syms


def assemble():
    """-> ({address: instruction}, symbols)."""
    return place(SRC, "key_listen.asm")


def rows(syms):
    return {LW_REC: [LW_ID] + STOCK_RECS[0x2003e0][1:5] + [syms["LW"]] + STOCK_RECS[0x2003e0][6:],
            LR_REC: [LR_ID] + STOCK_RECS[0x200318][1:5] + [syms["LR"]] + STOCK_RECS[0x200318][6:]}


def pack(code, pack_l48):
    """Loader blocks of {address: instruction}, one per run."""
    out, at = [], sorted(code)
    starts = [a for a in at if a - 1 not in code]
    for a in starts:
        n = next(k for k in range(1, len(code) + 1) if a + k not in code)
        out += pack_l48(a, [code[a + k] for k in range(n)])
    return out


def check_kept(pm, dm):
    """The code next to ours that stock still runs: 0x20f's (the wahs' filter) with its row, and 0x104's."""
    for (lo, hi), crc in KEEP.items():
        assert pm_crc(pm, lo, hi - lo) == crc, f"the stock code at {lo:#x}..{hi:#x} changed"
    assert [dm.get(WAH_REC + k) for k in range(8)] == WAH_ROW, "0x20f's row (the wahs' filter) is not stock"


# ---------------------------------------------------------------- Entry 2
def check_stock_e2(pm, dm):
    for (lo, hi), crc in AREA_CRC.items():
        assert pm_crc(pm, lo, hi - lo) == crc, f"the code at {lo:#x}..{hi:#x} is not stock"
    check_kept(pm, dm)
    for a, crc in S_CRC.items():
        assert pm_crc(pm, a, 24) == crc, f"the stock stereo bus code at {a:#x} is not stock"
    for a, rec in STOCK_RECS.items():
        assert [dm.get(a + k) for k in range(8)] == rec, f"registry row at {a:#x} is not stock"
    regs = {REG + 8 * k: [dm.get(REG + 8 * k + j, 0) for j in range(8)] for k in range(2256 // 8)}
    inside = {r[0] for r in regs.values() if any(lo <= r[5] < hi for lo, hi in AREA_CRC)}
    assert inside == {LR_ID}, f"rows that run the code we replace: {[hex(x) for x in inside]}"
    ids = [r[0] for r in regs.values()]
    assert ids.count(LW_ID) == 1 and ids.count(LR_ID) == 1
    assert dm.get(SBUS_N_AT) == SBUS_N, "the stereo bus count is not 12"


def e2_blocks(pm, dm, pack_l48, pack_l32):
    """The loader blocks that put the Listen code and its two rows in (after check_stock_e2)."""
    check_stock_e2(pm, dm)
    code, syms = assemble()
    ldr = pack(code, pack_l48)
    for a, rec in rows(syms).items():
        ldr += pack_l32(a, rec)
    return ldr, code, rows(syms)


def check_e2(pm, dm):
    """The Listen code and rows as built, the stock code beside it, and the simulator. -> (instructions, most a call)."""
    code, syms = assemble()
    assert all(pm.get(a) == x for a, x in code.items()), "the Listen code is not as built"
    for a, rec in rows(syms).items():
        assert [dm.get(a + k) for k in range(8)] == rec, f"registry row {a:#x} is not as built"
    check_kept(pm, dm)
    for a, crc in S_CRC.items():
        assert pm_crc(pm, a, 24) == crc, f"the stock stereo bus code at {a:#x} changed (DSP_OPT?)"
    return len(code), simulate(pm, dm, syms)


def simulate(pm, dm, syms):
    """Both primitives on the built Entry 2: blocks writing, then the headphone read with the flag off, on, on for
    part of the samples, with and without DSP0's feed in the frame (I1 garbage: ListenRead must not use it);
    L and M registers dirty on entry (the executor and other primitives leave them changed, GK32H). Also: the stock
    link receive of channels 2 / 3 on the same memory gives exactly the words ListenRead reads from the frame.
    Returns the most instructions a call."""
    lw, lr = syms["LW"], syms["LR"]
    f2b = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]
    b2f = lambda b: struct.unpack('<f', struct.pack('<I', b))[0]
    hb, lb = SBUS + SBUS_W * HBUS, LBUS_A
    state, key, out, frame = 0x10000, 0x10100, 0x10200, 0x10800
    mem = dict(dm)
    mem[state] = HBUS
    mem[FRAME_PTR] = frame
    for k in range(SBUS_W * SBUS_N):
        mem[SBUS + k] = 0
    rnd = random.Random(30)
    for k in range(64 * 16):
        mem[frame + k] = f2b(rnd.uniform(-1, 1))

    def sim(entry, mem, b0, b1, b2, limit=10000, dirty=True):
        s = ssim.Sim()
        s.pm.update(pm)
        s.dm.update(mem)
        for k, v in ((5, 0), (6, 1), (7, 0xffffffff), (13, 0), (14, 1), (15, 0xffffffff)):
            s.set(0x20 + k, v)
        for k in (1, 2, 3, 12) if dirty else ():
            s.set(0x30 + k, 7)                                       # dirty L1, L2, L3, L12
            s.set(0x20 + k, 3)                                       # dirty M1, M2, M3, M12
        s.set(0x16, 0x9000)
        s.set(0x17, 0x9000)
        s.set(0x40, b0)
        s.set(0x41, b1)
        s.set(0x42, b2)
        ws, wr0 = [], s.wr
        s.wr = lambda a, v: (ws.append(a & 0xffffffff), wr0(a, v))[1]
        n = s.call(entry, limit=limit)
        return s.dm, set(ws), n

    rd = lambda m, a, n=16: [b2f(m.get(a + k, 0)) for k in range(n)]
    n_ins = set()
    # the stock receive reads the same words: channel 2 / 3 of the frame
    for ch in (LINK_L, LINK_R):
        m = dict(mem)
        m[0x11000] = ch
        got, _, _ = sim(RECV, m, 0x11000, 0x7777, 0x11100, limit=2000, dirty=False)
        assert [got[0x11100 + k] for k in range(16)] == [mem[frame + 16 * ch + k] for k in range(16)], \
            f"the stock receive of channel {ch} does not read frame + {16 * ch}"
    keys = [[((g * 29 + k * 7) % 19 - 9) / 11.0 for k in range(16)] for g in range(2)]
    mix = [((k * 13) % 17 - 8) / 9.0 for k in range(32)]
    dsp0 = [((k * 5) % 11 - 5) / 7.0 for k in range(16)]
    cases = {"off": (0, None), "one": (1, None), "two": (2, None), "part": (1, "part"),
             "dsp0": (0, "all"), "dsp0+one": (1, "all"), "dsp0 part": (0, "part")}
    for case, (writers, fmode) in cases.items():
        for k, x in enumerate(mix):
            mem[hb + k] = f2b(x)
        mix_r = rd(mem, hb, 32)
        for g in range(writers):
            for k, x in enumerate(keys[g]):
                mem[key + k] = f2b(x)
            mem, ws, n = sim(lw, mem, 0x10f00, key, 0x10f80)
            n_ins.add(n)
            assert ws <= set(range(lb, lb + SBUS_W)), f"{case}: ListenWrite wrote elsewhere"
        assert rd(mem, lb) == [b2f(f2b(sum(b2f(f2b(keys[g][k])) for g in range(writers)))) for k in range(16)], \
            f"{case}: bus 11 left"
        assert rd(mem, lb + 16) == [float(writers)] * 16, f"{case}: bus 11 right (flag)"
        if case == "part":                                           # flag only on samples 4..9
            for k in range(16):
                mem[lb + 16 + k] = f2b(1.0 if 4 <= k < 10 else 0.0)
        feed = frame + 16 * LINK_L
        for k in range(16):                                          # "part": flags around the 0.5 edge
            fl = 1.0 if fmode == "all" else (0.0, 0.3, 0.49, 0.5, 1.0, 2.0)[k % 6] if fmode == "part" else 0.0
            mem[feed + k] = f2b(dsp0[k] if fmode else 0.0)
            mem[feed + 16 + k] = f2b(fl)
        f32 = lambda x: b2f(f2b(x))
        kk = [f32(a + b) for a, b in zip(rd(mem, lb), rd(mem, feed))]
        flag = [f32(a + b) for a, b in zip(rd(mem, lb + 16), rd(mem, feed + 16))]
        frame_before = [mem[frame + k] for k in range(64 * 16)]
        mem, ws, n = sim(lr, mem, state, 0x7777, out)
        n_ins.add(n)
        got = rd(mem, out, 32)
        want = [kk[k % 16] if flag[k % 16] >= 0.5 else mix_r[k] for k in range(32)]
        assert got == want, f"{case}: the headphone read\n{got}\n{want}"
        assert rd(mem, hb, 32) == [0.0] * 32 and rd(mem, lb, 32) == [0.0] * 32, f"{case}: a bus was not zeroed"
        assert [mem[frame + k] for k in range(64 * 16)] == frame_before, f"{case}: ListenRead changed the frame"
        assert ws <= set(range(hb, hb + 32)) | set(range(lb, lb + 32)) | set(range(out, out + 32)) | {MODE1_SAVE}, \
            f"{case}: ListenRead wrote elsewhere: {sorted(hex(a) for a in ws - set(range(out, out + 32)))[:8]}"
    return max(n_ins)


# ---------------------------------------------------------------- Blob 0: the system graphs (--graphs)
def hp_read(b0, table, init_list):
    """DSP1's headphone bus read: the one stereo read of bus 10, feeding the phones gains and outputs."""
    d1 = table(b0, DSP1)
    hits = [k for k, r in enumerate(d1) if r[4] == 0 and r[6] in (ST_READ, LR_ID) and init_list(b0, r) == [1, HBUS]]
    assert len(hits) == 1, f"DSP1's bus 10 reads: {hits}"
    k = hits[0]
    assert tuple(d1[k + 1 + j][6] for j in range(4)) == HP_NEXT, "the bus 10 read does not feed the phones"
    return k


def apply_graphs(b0, table, header, init_list):
    """DSP0 member 85 reads bus 11; DSP1's headphone read becomes ListenRead. -> (new Blob 0, DSP1 member)."""
    nb = list(b0)
    add = []
    d0 = table(b0, DSP0)
    r85 = d0[D0_RD]
    assert r85[6] == ST_READ and r85[4] == 0 and init_list(b0, r85) == [1, 1], "DSP0 member 85 is not the bus 1 read"
    assert [(d0[k][6], init_list(b0, d0[k])) for k in (86, 87)] == [(LINK_SEND, [1, LINK_L]), (LINK_SEND, [1, LINK_R])]
    _, h0 = header(b0, DSP0)
    nb[h0[3] + 20 * D0_RD + 12] = len(nb) + len(add)            # a new init list (stock lists may be shared)
    add += [1, LBUS]
    k = hp_read(b0, table, init_list)
    d1 = table(b0, DSP1)
    assert d1[k][6] == ST_READ and d1[k][7] == 0 and d1[k][9] == 2, "the headphone read is not the stock stereo read"
    _, h1 = header(b0, DSP1)
    nb[h1[3] + 20 * k + 6] = LR_ID
    nb += add
    return nb, k


def check_graphs(b0, nb, table, header, init_list, members_of_id):
    """b0 = before the pass, nb = after: only the two system members changed (and an init list appended)."""
    assert len(nb) == len(b0) + 2 and nb[len(b0):] == [1, LBUS]
    d0o, d0n = table(b0, DSP0), table(nb, DSP0)
    assert [k for k in range(len(d0n)) if d0n[k] != d0o[k]] == [D0_RD] and init_list(nb, d0n[D0_RD]) == [1, LBUS]
    d1o, d1n = table(b0, DSP1), table(nb, DSP1)
    k = hp_read(nb, table, init_list)
    assert [j for j in range(len(d1n)) if d1n[j] != d1o[j]] == [k] and d1n[k][6] == LR_ID
    assert d1n[k][:6] + d1n[k][7:] == d1o[k][:6] + d1o[k][7:]
    assert header(nb, DSP0)[1] == header(b0, DSP0)[1] and header(nb, DSP1)[1] == header(b0, DSP1)[1]
    assert members_of_id(nb, LR_ID) == [(DSP1, k)]
    return k


# ---------------------------------------------------------------- Entry 4
def param(slot=SLOT):
    """The KeyListen parameter for stage_sidechain.apply_e4 (an int list, as Key), on the model's Listen slot."""
    meta = [("displayName", 7, DISPLAY), ("displayNameShort", 7, SHORT), ("displayType", 7, "list")] + \
        [(str(k), 7, s) for k, s in enumerate(LABELS)]
    return {'name': NAME, 'type': 2, 'raw': [0, 0, 0, 2, slot, 0, len(LABELS) - 1, 0], 'meta': meta,
            'state': NAME + 'State'}
