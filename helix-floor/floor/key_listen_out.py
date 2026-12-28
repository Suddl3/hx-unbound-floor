#!/usr/bin/env python3
"""Key Listen Output routing, DSP and model-database part (NAM_KEY_LISTEN_OUT=1, step 4 of docs/SIDECHAIN.md; needs
NAM_KEY_LISTEN). Ported from helix-floor-nam-lite stage_listen_route.py (GK32I..GK33; GK33 passed on the unit
2026-12-06), with ListenOut taking DSP0's feed straight from DSP1's link frame (nam-lite GATE_KEY_PORT_PLAN.md, step 0
point 2: four instructions more, checked there against GK33's code fed by the stock receive).

The Global Setting "Key Listen Output" (key_listen_settings.py; the DSP's values: 1 Phones, 2 Phones + 1/4",
3 Phones + XLR, 4 Phones + Digital) also puts Listen on that output. The phones always play it, as with Key Listen
alone; the other outputs only when Key Listen Output names them.

Entry 2 (stage_sidechain's first pass, in key_listen's range 0x8ea06..0x8ea4e; 0x104's code after it stays stock):
  ListenWrite (0x838)  unchanged (key_listen's), same address.
  ListenOut (0x105)    process: the stock stereo read of its bus (state word 0), then:
      bus 10 (the phones): where bus 11's flag is >= 0.5, both channels = bus 11's key; then bus 11 = DSP0's key / flag
        (link channels 2 / 3 in this DSP's frame, DM(0xc74d3) + 32 / + 48) for the next block (DSP1's gates add theirs
        on top first).
      bus 2 (1/4"), 3 (XLR), 4 / 5 (Digital): the same replacement, only when Key Listen Output (the word LOUT_A) is
        2, 3, 4 respectively (bus 5 counts as 4); bus 11 only read. Otherwise the stock read alone.
    Every modifier register it uses is set first (other primitives leave M1 / M2 / M12 / M6 / M14 changed: GK32H).
  ListenOut control (pid R4, value at R8, state R12): pid 2 -> LOUT_A (a float value is made int); then on to the stock
    control (0x610f4f: it sets pid 1 only and ignores pid 2).
  LOUT_A = word 0 of mono bus 11 (0xe70c2): no graph uses mono bus 11 (checked), nothing refers to it.
  Registry row 0x200598 (0x105): the stock read's init, our control, ListenOut, 1 DM word (2 did not boot: GK32G).
stage_sidechain.py --graphs (last, after Headphones Monitor), besides key_listen's DSP0 85 and the headphone read:
  Blob 0, DSP1: the stock stereo reads of buses 2, 3, 4, 5 (members 123, 145, 167, 182, with or without Headphones
    Monitor; found by their bus) -> ListenOut, the type only (DSP1's memory unchanged).
  Blob 2 (HD2_AppDSP1): slot 55 `keyListenOutput`, an int input writing pid 2 of those four members; default 1
    (Phones). Init records: slot 55 = 1, pid 2 of the four = 1.
  Entry 4: HD2_AppDSP1 parameter `keyListenOutput`, slot 55, int 1..4, default 1.
  Entry 0: hook W's string-index placeholder (listen_store_arm.py) = keyListenOutput's string index.
"""
import os
import random
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import key_listen as kl  # noqa: E402
import listen_store_arm as ls  # noqa: E402
import model_blob as mb  # noqa: E402
import graph_lib as gl  # noqa: E402
from key_listen import sasm, ssim  # noqa: E402

ENABLED = os.environ.get("NAM_KEY_LISTEN_OUT") == "1"
APP = "HD2_AppDSP1"
# ---- Entry 2
LO_ID, LO_REC = kl.LR_ID, kl.LR_REC                           # 0x105, row 0x200598
STOCK_INIT, STOCK_CTRL = kl.STOCK_RECS[0x200318][1], kl.STOCK_RECS[0x200318][4]   # the stock stereo read's (VISA)
PID = 2
MBUS, MBUS_W = 0xE7012, 16                                     # mono buses: base, words each (12, then the stereo ones)
LOUT_A = MBUS + MBUS_W * 11                                    # word 0 of mono bus 11: Key Listen Output, written by LC
assert LOUT_A + MBUS_W == kl.SBUS
MONO_W, MONO_R = 0x25e6, 0x2618                                # the stock mono bus write / read
BUS_OUT = {2: 2, 3: 3, 4: 4, 5: 4}                             # output bus -> the Listen Output value that selects it
PHONES_BUS, LBUS = kl.HBUS, kl.LBUS
LW_SRC = kl.SRC.split("LR:")[0]                                # key_listen's ListenWrite, as built
SRC = LW_SRC.rsplit(".section", 1)[0] + f"""
LC:     R2 = {PID};             // control (pid R4, the value at R8, the state R12), a C function
        COMP(R4, R2);
        IF NE JUMP {STOCK_CTRL:#x};
        I4 = R8;
        R2 = DM(0, I4);
        R1 = 0x3F000000;        // a float (>= 0.5) is made int
        COMPU(R2, R1);
        IF LT JUMP lc1;
        R2 = FIX F2;
lc1:    DM({LOUT_A:#x}) = R2;   // Key Listen Output: one word for all the reads
        JUMP {STOCK_CTRL:#x};   // it ignores pid 2 and returns
.section pm {kl.AREA_R[0]:#x}
LO:     R4 = DM(0, I0);         // ListenOut: R4 = this read's bus
        CALL {kl.S_READ:#x};    // the stock read of the bus -> I2 (32 words: left 16, right 16), the bus zeroed
        R5 = DM({LOUT_A:#x});   // R5 = Key Listen Output (the one word LC writes)
        I2 = B2;                // left at DM(0, I2), right at DM(16, I2)
        L2 = 0;
        M2 = 1;                 // every modifier set here: other primitives leave M registers changed
        B12 = {kl.LBUS_A:#x};   // bus 11: key 16, flag 16
        L12 = 0;
        M12 = 1;
        R15 = 0.5;
        R3 = {PHONES_BUS};
        R2 = R4 - R3;           // R2 = 0: the phones (kept for after the loop)
        IF EQ JUMP lrep;
        R3 = 5;                 // Digital R (bus 5) counts as Digital (4)
        COMP(R4, R3);
        R3 = 4;
        IF EQ R4 = PASS R3;
        COMP(R5, R4);           // selected: Listen Output == this output's value (only 1/4", XLR, Digital run this)
        IF NE JUMP ldone;
lrep:   LCNTR = 16, DO ls1 UNTIL LCE;
        R1 = PM(16, I12);       // flag
        R0 = PM(I12, M12);      // key
        R7 = DM(0, I2);
        R6 = DM(16, I2);
        COMP(F1, F15);
        IF GE R7 = PASS R0;
        COMP(F1, F15);
        IF GE R6 = PASS R0;
        DM(16, I2) = R6;
ls1:    DM(I2, M2) = R7;
        R2 = PASS R2;           // the phones only: bus 11 = DSP0's feed (link channels 2 / 3: key 16, flag 16)
        IF NE JUMP ldone;
        R5 = DM({kl.FRAME_PTR:#x});   // DSP0's feed: link channels 2 (key) and 3 (flag) in this DSP's frame
        R3 = {16 * kl.LINK_L};
        R5 = R5 + R3;
        I1 = R5;
        L1 = 0;
        M1 = 1;
        I12 = B12;
        LCNTR = 32, DO lp1 UNTIL LCE;
        R5 = DM(I1, M1);
lp1:    PM(I12, M12) = R5;
ldone:  RTS (LR);
"""
# ---- Entry 5, blob 2, Entry 4
OUT_BUSES = (2, 3, 4, 5)
SLOT, NAME, STATE = 55, "keyListenOutput", "keyListenOutputState"
MIN, MAX, DEFAULT = 1, 4, 1
N_APP = 57                                                     # HD2_AppDSP1's parameters, stock (and with Headphones Monitor)
TYPE_INT = 2
TMPL_IN_SLOT = 44                                              # phonesSelect's int input (node template)
INT_INPUT_OP, WRITE_OP = 11, 1


# ---------------------------------------------------------------- Entry 2
def assemble():
    """-> ({address: instruction}, symbols): ListenWrite as key_listen's, then ListenOut's control; ListenOut."""
    code, syms = kl.place(SRC, "key_listen_out.asm")
    code0, syms0 = kl.assemble()
    lo, hi = kl.AREA_W
    assert syms["LW"] == syms0["LW"] and all(code[a] == x for a, x in code0.items() if lo <= a < hi), "ListenWrite changed"
    return code, syms


def rows(syms):
    row_lw = kl.rows(kl.assemble()[1])[kl.LW_REC]
    return {kl.LW_REC: row_lw,
            LO_REC: [LO_ID, STOCK_INIT, 0, 0, syms["LC"], syms["LO"], 1, 0]}   # stock init, 1 DM word (GK32G)


def e2_blocks(pm, dm, pack_l48, pack_l32):
    """The loader blocks that put the Listen code (ListenWrite, ListenOut, its control) and the two rows in."""
    kl.check_stock_e2(pm, dm)
    code, syms = assemble()
    ldr = kl.pack(code, pack_l48)
    for a, rec in rows(syms).items():
        ldr += pack_l32(a, rec)
    return ldr, code, rows(syms)


def check_e2(pm, dm):
    """The code and rows as built, the stock code beside it, the stock stereo code stock, and the simulator.
    -> (instructions, the most a call)."""
    code, syms = assemble()
    assert all(pm.get(a) == x for a, x in code.items()), "the Listen code is not as built"
    for a, rec in rows(syms).items():
        assert [dm.get(a + k) for k in range(8)] == rec, f"registry row {a:#x} is not as built"
    kl.check_kept(pm, dm)
    for a, crc in kl.S_CRC.items():
        assert kl.pm_crc(pm, a, 24) == crc, f"the stock stereo bus code at {a:#x} changed (DSP_OPT?)"
    return len(code), simulate(pm, dm, syms)[1]


f2b = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]
b2f = lambda b: struct.unpack('<f', struct.pack('<I', b))[0]
f32 = lambda x: b2f(f2b(x))


def _sim(pm, mem):
    s = ssim.Sim()
    s.pm.update(pm)
    s.dm.update(mem)
    for k in range(16):
        s.set(0x20 + k, 7)                                       # dirty M0..M15 (other primitives change them, GK32H)
    for k in (1, 2, 3, 12):
        s.set(0x30 + k, 7)                                       # dirty L1, L2, L3, L12
    s.set(0x16, 0x9000)
    s.set(0x17, 0x9000)
    return s


def simulate(pm, dm, syms):
    """nam-lite GK33's ListenOut cases on the built Entry 2, with DSP0's feed in the link frame: each output read with
    every Listen Output value, flags on all / part / none / at the 0.5 edge; the phones' read and its hand-over of the
    feed; two blocks in a row with ListenWrite; the control up to its jump to the stock one. M0..M15, L1..L12 dirty and
    I1 garbage on entry. Also: the stock link receive of channels 2 / 3 reads the same frame words.
    -> (cases, the most instructions a call)."""
    lo, lc, lw = syms["LO"], syms["LC"], syms["LW"]
    SB, W = kl.SBUS, kl.SBUS_W
    bus = lambda n: SB + W * n
    lb = bus(LBUS)
    state, out, key, frame = 0x10000, 0x10200, 0x10100, 0x10800
    feed = frame + 16 * kl.LINK_L                                # channels 2 (key) and 3 (flag)
    allowed_common = {kl.MODE1_SAVE}
    rd = lambda m, a, n=16: [b2f(m.get(a + k, 0)) for k in range(n)]
    n_ins = set()
    rnd = random.Random(33)
    base = dict(dm)
    for k in range(W * kl.SBUS_N):
        base[k + SB] = 0
    base[kl.FRAME_PTR] = frame
    for k in range(64 * 16):
        base[frame + k] = f2b(rnd.uniform(-1, 1))
    # the stock receive reads the same words: channel 2 / 3 of the frame
    for ch in (kl.LINK_L, kl.LINK_R):
        s = ssim.Sim()
        s.pm.update(pm)
        s.dm.update(base)
        for k, v in ((5, 0), (6, 1), (7, 0xffffffff), (13, 0), (14, 1), (15, 0xffffffff)):
            s.set(0x20 + k, v)
        s.dm[0x11000] = ch
        s.set(0x40, 0x11000); s.set(0x41, 0x7777); s.set(0x42, 0x11100)
        s.set(0x16, 0x9000); s.set(0x17, 0x9000)
        s.call(kl.RECV, limit=2000)
        assert [s.dm[0x11100 + k] for k in range(16)] == [base[frame + 16 * ch + k] for k in range(16)], \
            f"the stock receive of channel {ch} does not read frame + {16 * ch}"

    def run_lo(mem, b, mode):
        mem = dict(mem)
        mem[state], mem[LOUT_A] = b, mode
        s = _sim(pm, mem)
        s.set(0x40, state)
        s.set(0x41, 0x10f00 + rnd.randrange(0x40))               # I1 garbage: ListenOut must not use its input
        s.set(0x42, out)
        ws, wr0 = [], s.wr
        s.wr = lambda a, v: (ws.append(a & 0xffffffff), wr0(a, v))[1]
        n = s.call(lo, limit=10000)
        n_ins.add(n)
        return s.dm, set(ws)

    keyv = [((k * 7) % 19 - 9) / 11.0 for k in range(16)]
    mix = [((k * 13) % 17 - 8) / 9.0 for k in range(32)]
    dsp0 = [((k * 5) % 11 - 5) / 7.0 for k in range(16)]
    flags = {"none": [0.0] * 16, "all": [1.0] * 16, "part": [1.0 if 4 <= k < 10 else 0.0 for k in range(16)],
             "two": [2.0] * 16, "half": [0.5 if k % 2 else 0.49 for k in range(16)]}
    modes = [0, 1, 2, 3, 4, 5, 6, 10, 0xffffffff, f2b(2.0)]
    cases = 0
    frame_words = lambda m: [m[frame + k] for k in range(64 * 16)]
    # the output reads
    for b in OUT_BUSES:
        for mode in modes:
            for fname, fl in flags.items():
                mem = dict(base)
                for k, x in enumerate(mix):
                    mem[bus(b) + k] = f2b(x)
                for k in range(16):
                    mem[lb + k], mem[lb + 16 + k] = f2b(keyv[k]), f2b(fl[k])
                lb_before, fr_before = rd(mem, lb, 32), frame_words(mem)
                mix_r = rd(mem, bus(b), 32)
                m2, ws = run_lo(mem, b, mode)
                got = rd(m2, out, 32)
                sel = mode == BUS_OUT[b]
                want = [(f32(keyv[k % 16]) if sel and fl[k % 16] >= 0.5 else mix_r[k]) for k in range(32)]
                assert got == want, f"bus {b} mode {mode:#x} flags {fname}\n{got}\n{want}"
                assert rd(m2, bus(b), 32) == [0.0] * 32, f"bus {b}: not zeroed"
                assert rd(m2, lb, 32) == lb_before and frame_words(m2) == fr_before, f"bus {b}: bus 11 / frame changed"
                assert ws <= set(range(bus(b), bus(b) + 32)) | set(range(out, out + 32)) | allowed_common, \
                    f"bus {b} mode {mode}: wrote elsewhere"
                cases += 1
    # the phones: replacement from bus 11 whatever the mode, then bus 11 = the feed from the frame
    for mode in modes:
        for fname, fl in flags.items():
            for ffl in ("none", "all", "part", "half"):
                mem = dict(base)
                for k, x in enumerate(mix):
                    mem[bus(PHONES_BUS) + k] = f2b(x)
                for k in range(16):
                    mem[lb + k], mem[lb + 16 + k] = f2b(keyv[k]), f2b(fl[k])
                    mem[feed + k], mem[feed + 16 + k] = f2b(dsp0[k]), f2b(flags[ffl][k])
                mix_r = rd(mem, bus(PHONES_BUS), 32)
                feed_before, fr_before = rd(mem, feed, 32), frame_words(mem)
                m2, ws = run_lo(mem, PHONES_BUS, mode)
                got = rd(m2, out, 32)
                want = [(f32(keyv[k % 16]) if fl[k % 16] >= 0.5 else mix_r[k]) for k in range(32)]
                assert got == want, f"phones mode {mode} flags {fname}"
                assert rd(m2, bus(PHONES_BUS), 32) == [0.0] * 32
                assert rd(m2, lb, 32) == feed_before and frame_words(m2) == fr_before, "phones: bus 11 hand-over"
                assert ws <= set(range(bus(PHONES_BUS), bus(PHONES_BUS) + 32)) | set(range(lb, lb + 32)) | \
                    set(range(out, out + 32)) | allowed_common, "phones: wrote elsewhere"
                cases += 1
    # two blocks: DSP0's feed (block 1) + a DSP1 gate's key (block 2) reach 1/4" (mode 2) and the phones
    mem = dict(base)
    for k in range(16):
        mem[feed + k], mem[feed + 16 + k] = f2b(dsp0[k]), f2b(1.0)
    mem, _ = run_lo(mem, PHONES_BUS, 2)                          # block 1: no listen on DSP1 yet
    for k in range(16):
        mem[feed + k], mem[feed + 16 + k] = 0, 0                 # block 2: DSP0 stopped
        mem[key + k] = f2b(keyv[k])
    s = _sim(pm, mem)
    s.set(0x40, state); s.set(0x41, key); s.set(0x42, 0x10f00)
    n_ins.add(s.call(lw, limit=10000))                           # block 2: a DSP1 gate listening
    mem = s.dm
    both = [f32(f32(dsp0[k]) + f32(keyv[k])) for k in range(16)]
    for k, x in enumerate(mix):
        mem[bus(2) + k] = f2b(x)
    m2, _ = run_lo(mem, 2, 2)
    assert rd(m2, out, 32) == both + both, "two blocks: 1/4\""
    for k, x in enumerate(mix):
        m2[bus(PHONES_BUS) + k] = f2b(x)
    m3, _ = run_lo(m2, PHONES_BUS, 2)
    assert rd(m3, out, 32) == both + both, "two blocks: phones"
    assert rd(m3, lb, 32) == [0.0] * 32, "two blocks: bus 11 = the (silent) feed"
    cases += 1
    # control: pid 2 -> the Listen Output word (int or float made int), then the stock control with R4 / R8 / R12
    data = 0x10300
    for pid, val, want in ((2, 3, 3), (2, f2b(4.0), 4), (2, f2b(1.0), 1), (2, 0, 0), (1, 7, None), (3, 9, None)):
        mem = dict(base)
        mem[0x10400] = data                                      # the state: word 0 -> its words
        mem[data], mem[LOUT_A] = 0x55, 0x66
        mem[0x10500] = val
        hit = []
        s = _sim(pm, mem)
        s.hle[STOCK_CTRL] = lambda sim: (hit.append((sim.R(4), sim.R(8), sim.R(12))), False)[1]
        s.setR(4, pid); s.setR(8, 0x10500); s.setR(12, 0x10400)
        ws, wr0 = [], s.wr
        s.wr = lambda a, v: (ws.append(a & 0xffffffff), wr0(a, v))[1]
        s.call(lc, limit=200)
        assert hit == [(pid, 0x10500, 0x10400)], hit
        assert s.dm[data] == 0x55 and s.dm[LOUT_A] == (0x66 if want is None else want), (pid, val, s.dm[LOUT_A])
        assert set(ws) <= ({LOUT_A} if want is not None else set()), ws
        cases += 1
    return cases, max(n_ins)


# ---------------------------------------------------------------- Entry 5, Blob 0 (--graphs)
def out_reads(b0):
    """{bus: DSP1 member} of the stereo reads of buses 2..5 (stock, or ListenOut after the pass): one each."""
    d1 = gl.table(b0, kl.DSP1)
    found = {}
    for k, r in enumerate(d1):
        if r[4] == 0 and r[6] in (kl.ST_READ, LO_ID) and gl.init_list(b0, r)[:1] == [1] and \
                gl.init_list(b0, r)[1:] and gl.init_list(b0, r)[1] in OUT_BUSES and len(gl.init_list(b0, r)) == 2:
            found.setdefault(gl.init_list(b0, r)[1], []).append(k)
    assert sorted(found) == list(OUT_BUSES) and all(len(v) == 1 for v in found.values()), f"DSP1's output reads: {found}"
    return {b: v[0] for b, v in found.items()}


def apply_out_reads(b0):
    """The four output reads' type -> ListenOut (after key_listen.apply_graphs). -> (new Blob 0, {bus: member})."""
    nb = list(b0)
    d1 = gl.table(b0, kl.DSP1)
    _, h1 = gl.header(b0, kl.DSP1)
    sw = out_reads(b0)
    for b, m in sw.items():
        r = d1[m]
        assert r[6] == kl.ST_READ and gl.init_list(b0, r) == [1, b] and r[13:16] == [1, 0, 0] and \
            gl.io(b0, r, 7) == [], f"DSP1 member {m} is not the stock read of bus {b}"
        nb[h1[3] + 20 * m + 6] = LO_ID                          # the type only: still 1 DM word (2 did not boot)
    return nb, sw


def check_out_reads(b0, nb, sw, hp):
    """b0 = after key_listen's graphs, nb = after this: only the four type words differ; 0x105 only at the five reads;
    mono bus 11 (LOUT_A) used by no graph."""
    _, h1 = gl.header(b0, kl.DSP1)
    diff = [k for k in range(len(b0)) if b0[k] != nb[k]]
    assert len(nb) == len(b0) and diff == sorted(h1[3] + 20 * m + 6 for m in sw.values()), "Blob 0 changed elsewhere"
    assert gl.header(nb, kl.DSP1)[1] == gl.header(b0, kl.DSP1)[1]
    assert sorted(gl.users_of(nb, (LO_ID,))) == sorted([(kl.DSP1, m) for m in sw.values()] + [(kl.DSP1, hp)])
    d1n = gl.table(nb, kl.DSP1)
    for b, m in sw.items():
        r = d1n[m]
        assert r[6] == LO_ID and gl.init_list(nb, r) == [1, b] and r[13:16] == [1, 0, 0] and gl.io(nb, r, 7) == []
    check_mono_bus(nb)


def check_mono_bus(b0):
    users = []
    for c in range(0x600000, 0x600000 + b0[0xf]):
        try:
            tt = gl.table(b0, c)
        except Exception:
            continue
        for k, r in enumerate(tt):
            if r[4] == 0 and r[6] in (MONO_W, MONO_R) and gl.init_list(b0, r)[1:] == [11]:
                users.append((c, k))
    assert not users, f"mono bus 11 (Key Listen Output's word) is used: {users}"


# ---------------------------------------------------------------- blob 2 (HD2_AppDSP1)
def apply_blob2(words, sw):
    """Slot SLOT: an int input (phonesSelect's node as the template) writing pid 2 of each output read; the node, C,
    D and E tables and the member table rewritten at the map's end (Headphones Monitor's appended node / edge tables
    are dropped first, so the map grows by what it gains; in a stock blob the old tables stay as unused words, as
    Headphones Monitor leaves its old ones). -> (words, input node, {member: writer node})."""
    x = mb.Blob.load(words)
    assert mb.semantic(mb.Blob.load(x.dump())) == mb.semantic(x), "blob 2 does not survive a re-layout"
    pm = x.pm
    a, d, e = pm[0], pm[6], pm[8]
    nA, nC, nD, nE = pm[18], pm[20], pm[21], pm[22]
    ct = [list(pm[pm[4] + 4 * k: pm[4] + 4 * k + 4]) for k in range(nC)]
    dt = [list(pm[d + 4 * k: d + 4 * k + 4]) for k in range(nD)]
    et = [list(pm[e + 4 * k: e + 4 * k + 4]) for k in range(nE)]
    nodes = [list(pm[a + 10 * k: a + 10 * k + 10]) for k in range(nA)]
    assert gl.pmap_sizes(pm) == pm[12:18], "the map's size words do not follow its tables"
    assert SLOT not in [r[2] for r in dt], f"slot {SLOT} is taken"
    (tin,) = [r[0] for r in dt if r[2] == TMPL_IN_SLOT]
    assert nodes[tin][3] == INT_INPUT_OP, "phonesSelect's input is not an int input"
    tw = [k for k, nd in enumerate(nodes) if nd[3] == WRITE_OP and nd[0] in x.map_refs and pm[nd[0] + 2] == 1
          and len(x.value(pm[nd[0]])) == 1 and x.value(pm[nd[0]])[0] != 0]
    assert tw, "no member-parameter writer"
    tmpl_w = nodes[tw[0]]
    assert all(nodes[k][3:] == tmpl_w[3:] for k in tw), "member writers differ in shape"
    old_mt = pm[pm[10]: pm[10] + 8 * pm[23]]
    for k in x.map_refs:
        assert not (pm[10] <= k < pm[10] + 8 * pm[23]), "a ref inside the member table"
    if pm[0] + 10 * nA == pm[4] and pm[4] + 4 * nC == len(pm):   # Headphones Monitor's layout: its tables at the end
        assert all(k < pm[0] for k in x.map_refs) and all(nd[0] < pm[0] for nd in nodes), "data after the tables"
        assert all(t < pm[0] for t in (pm[2], pm[6], pm[8], pm[10])), "another table after the nodes"
        del pm[pm[0]:]
    i = len(nodes)
    nodes.append([nodes[tin][0], 0, i] + list(nodes[tin][3:]))
    dt.append([i, len(et), SLOT, 0])
    et.append([i, len(et), len(et), 0])
    ws = {}
    for m in sw.values():
        data = len(pm)
        pm += [x.array([m + 1]), PID, 1]                       # {path: member m, pid 2, a member parameter}
        x.map_refs.append(data)
        x.reloc_order.append(("m", data))
        wi = len(nodes)
        nodes.append([data, 0, wi] + list(tmpl_w[3:]))
        ct.append([i, wi, 0, 0])
        ws[m] = wi
    ct.sort(key=lambda r: r[0])                                # stock order: by source node (stable)
    pm[0] = len(pm)
    pm += [w for nd in nodes for w in nd]
    pm[4] = len(pm)
    pm += [w for r in ct for w in r]
    pm[6] = len(pm)
    pm += [w for r in dt for w in r]
    pm[8] = len(pm)
    pm += [w for r in et for w in r]
    pm[10] = len(pm)
    pm += old_mt                                               # the member table moves, as is, after E
    pm[18], pm[20], pm[21], pm[22] = len(nodes), len(ct), len(dt), len(et)
    pm[12:18] = gl.pmap_sizes(pm)
    root = x.array([0])
    x.reloc_order.append(("p", len(x.pins)))
    x.pins.append([root, SLOT, x.value_array([DEFAULT]), 1])
    for m in sw.values():
        x.reloc_order.append(("p", len(x.pins)))
        x.pins.append([x.array([m + 1]), PID, x.value_array([DEFAULT]), 1])
    return x.dump(), i, ws


def evaluate(words, value):
    """{member: the value its pid 2 writer gets} for slot SLOT = value (int input -> write, op 1 passes it on)."""
    x = mb.Blob.load(words)
    pm = x.pm
    nodes, edges = gl.map_tables(pm)
    dts = [pm[pm[6] + 4 * k: pm[6] + 4 * k + 4] for k in range(pm[21])]
    (inp,) = [r[0] for r in dts if r[2] == SLOT]
    assert nodes[inp][3] == INT_INPUT_OP
    out = {}
    for f, t, _, k in edges:
        if f == inp:
            nd = nodes[t]
            assert nd[3] == WRITE_OP and k == 0 and [ff for ff, tt, _, _ in edges if tt == t] == [inp]
            path, pid, kind = x.value(pm[nd[0]]), pm[nd[0] + 1], pm[nd[0] + 2]
            assert len(path) == 1 and pid == PID and kind == 1
            out[path[0] - 1] = value
    return out


def verify_blob2(old_words, new_words, i_in, ws):
    old, new = mb.Blob.load(old_words), mb.Blob.load(new_words)
    assert new.dump() == new_words, "the new blob 2 does not round-trip"
    assert not mb.stock_rules(new), f"blob 2 breaks the stock array rules: {mb.stock_rules(new)}"
    so, sn = mb.semantic(old), mb.semantic(new)
    assert sn[0:3] == so[0:3] and sn[7] == so[7], "header, tree or sub list changed"
    want_pins = [((0,), SLOT, (DEFAULT,), 1)] + [((m + 1,), PID, (DEFAULT,), 1) for m in ws]
    assert sn[5][:len(so[5])] == so[5] and sn[5][len(so[5]):] == want_pins, "init records"
    po, pn = old.pm, new.pm
    n_o, e_o = gl.map_tables(po)
    n_n, e_n = gl.map_tables(pn)
    assert len(n_n) == len(n_o) + 1 + len(ws)
    dat = lambda x, nd: [("ref", tuple(x.value(x.pm[nd[0]])))] + x.pm[nd[0] + 1: nd[0] + 3] \
        if nd[0] in x.map_refs else x.pm[nd[0]: nd[0] + 4]
    assert [dat(old, nd) for nd in n_o] == [dat(new, nd) for nd in n_n[:len(n_o)]], "old nodes' data"
    assert [nd[1:] for nd in n_o] == [nd[1:] for nd in n_n[:len(n_o)]], "old nodes"
    assert sorted(map(tuple, e_n)) == sorted(map(tuple, e_o + [[i_in, w, 0, 0] for w in ws.values()])), "edges"
    dto = [po[po[6] + 4 * k: po[6] + 4 * k + 4] for k in range(po[21])]
    dtn = [pn[pn[6] + 4 * k: pn[6] + 4 * k + 4] for k in range(pn[21])]
    assert dtn[:len(dto)] == dto and dtn[-1][0] == i_in and dtn[-1][2] == SLOT
    assert pn[23] == po[23] and pn[pn[10]: pn[10] + 8 * pn[23]] == po[po[10]: po[10] + 8 * po[23]], "member table"
    assert pn[10] == pn[8] + 4 * pn[22] and len(pn) == pn[10] + 8 * pn[23], "member table not at the map's end"
    assert gl.pmap_sizes(pn) == pn[12:18]
    for v in range(0, 6):
        assert evaluate(new_words, v) == {m: v for m in ws}, f"value {v}"


def check_blob2(words, sw):
    """On a finished image: slot SLOT writes pid 2 of exactly the four output reads, and the init records hold 1."""
    x = mb.Blob.load(words)
    assert not mb.stock_rules(x)
    for v in (1, 4):
        assert evaluate(words, v) == {m: v for m in sw.values()}, f"blob 2: value {v}"
    sn = mb.semantic(x)
    pins = sn[5]
    assert ((0,), SLOT, (DEFAULT,), 1) in pins and all(((m + 1,), PID, (DEFAULT,), 1) in pins for m in sw.values())


# ---------------------------------------------------------------- Entry 4
STR_ROOM = sum(12 + len(s) + 1 for s in (NAME, STATE))     # what apply_e4 adds to the string section (stage_sidechain
#                                                            leaves this room when it adds its models)


def apply_e4(e4, pa):
    """HD2_AppDSP1 + `keyListenOutput` (slot SLOT, int MIN..MAX, default DEFAULT; phonesSelect's state / param records
    as the template). The two strings go at the string section's end, in the room before the next table (the build
    stops if there is none). -> (Entry 4, the name's string index)."""
    e = bytearray(e4)
    h = list(struct.unpack_from('<10I', e, 0))
    db = pa.parse_entry3_full(bytes(e))
    m = pa.find_model(db, APP)
    w = list(m['words'])
    n = w[6]
    assert w[6] == w[7] == len(m['params']) == N_APP, f"{APP} has {len(m['params'])} parameters"
    assert SLOT not in [p['slot'] for p in m['params']]
    idx = {}
    for k, s in enumerate(db['strings']):
        idx.setdefault(s, k)
    assert NAME not in idx and STATE not in idx, "the strings exist already"
    so = h[3]
    nstr, slen = struct.unpack_from('<2I', e, so)
    assert nstr == len(db['strings'])
    recs = bytes(e[so + 8: so + 8 + 12 * nstr])
    data = bytes(e[so + 8 + 12 * nstr: so + slen])
    assert slen == h[5] and zlib.crc32(bytes(e[so: so + slen])) & 0xffffffff == h[4], "string section header"
    for s in (NAME, STATE):
        raw = s.encode('latin1')
        recs += struct.pack('<3I', len(data), zlib.crc32(raw) & 0xffffffff, len(raw))
        data += raw + b'\x00'
        idx[s] = nstr
        nstr += 1
    section = struct.pack('<2I', nstr, 8 + len(recs) + len(data)) + recs + data
    nxt = min(x for x in (h[6], h[8]) + tuple(mm['words'][k] for mm in db['models'] for k in (1, 10, 11)) if x > so)
    assert so + len(section) <= nxt, f"the strings do not fit before the next table ({so + len(section):#x} > {nxt:#x})"
    e[so: so + len(section)] = section
    h[5] = len(section)
    h[4] = zlib.crc32(section) & 0xffffffff
    base = (len(e) + 3) & ~3
    e += bytes(base - len(e))
    st = [struct.unpack_from('<5I', e, w[10] + 20 * k) for k in range(n)]
    ps = [struct.unpack_from('<5I3i', e, w[11] + 32 * k) for k in range(n)]
    assert [s[4] for s in st] == list(range(n))
    tmpl_s = [s for s, p in zip(st, ps) if p[4] == TMPL_IN_SLOT][0]          # phonesSelect's: an int
    tmpl_p = [p for p in ps if p[4] == TMPL_IN_SLOT][0]
    no_meta = [p for p in ps if p[0] == 0][0][1]                # the shared empty meta pointer
    assert tmpl_s[3] == TYPE_INT and tmpl_p[3] == TYPE_INT
    tail = bytearray()
    w[10] = base
    tail += bytes(e[m['words'][10]: m['words'][10] + 20 * n]) + struct.pack('<5I', tmpl_s[0], tmpl_s[1], idx[STATE],
                                                                           TYPE_INT, n)
    w[11] = base + len(tail)
    tail += bytes(e[m['words'][11]: m['words'][11] + 32 * n]) + \
        struct.pack('<5I3i', 0, no_meta, idx[NAME], TYPE_INT, SLOT, MIN, MAX, DEFAULT)
    w[6], w[7] = n + 1, n + 1
    e += tail
    struct.pack_into('<14I', e, m['off'], *w)
    h[2] = len(e)
    struct.pack_into('<10I', e, 0, *h)
    return bytes(e), idx[NAME]


def verify_e4(old, new, name_idx, pa):
    a, b = pa.parse_entry3_full(old), pa.parse_entry3_full(new)
    assert len(a['models']) == len(b['models'])
    for ma, mbm in zip(a['models'], b['models']):
        if ma['name'] != APP:
            assert repr(ma['params']) == repr(mbm['params']) and ma['meta'] == mbm['meta'], ma['name']
            continue
        nooff = lambda ps: repr([{k: v for k, v in p.items() if k != 'off'} for p in ps])
        assert nooff(mbm['params'][:-1]) == nooff(ma['params'])
        p = mbm['params'][-1]
        assert p['name'] == NAME and p['slot'] == SLOT and p['type'] == TYPE_INT and p['meta'] == {}
        raw = struct.unpack_from('<5I3i', new, p['off'])
        assert raw[2] == name_idx and raw[5:] == (MIN, MAX, DEFAULT), raw
    assert b['strings'][:len(a['strings'])] == a['strings'] and b['strings'][name_idx] == NAME
    assert b['strings'][len(a['strings']):] == [NAME, STATE]


def check_e4(e4, pa):
    """On a finished image: HD2_AppDSP1's last parameter is keyListenOutput. -> its string index."""
    db = pa.parse_entry3_full(e4)
    m = pa.find_model(db, APP)
    p = m['params'][-1]
    assert len(m['params']) == N_APP + 1 and p['name'] == NAME and p['slot'] == SLOT and p['type'] == TYPE_INT
    raw = struct.unpack_from('<5I3i', e4, p['off'])
    assert raw[5:] == (MIN, MAX, DEFAULT) and db['strings'][raw[2]] == NAME
    return raw[2]


# ---------------------------------------------------------------- Entry 0: hook W's string index
def apply_e0(e0, name_idx, smain):
    """Hook W's (and B's) string-index placeholder = keyListenOutput's string index. -> (Entry 0, its address)."""
    im = smain.Image(e0)
    boot = ls.has_boot(im)
    assert boot, "hook B is not in (stage_main builds W and B together)"
    o = ls.offsets(boot=boot)
    va = ls.cave_from_site(im) - o["W"]
    ls.verify(im, va, o["W"])                                  # hook W with the placeholder, as stage_main built it
    magic = struct.pack("<I", ls.STRID_MAGIC)
    assert bytes(im.b).count(magic) == 1, "the placeholder is not unique"
    im.wr(va + o["strid"], struct.pack("<I", name_idx))
    assert ls.verify(im, va, o["W"], name_idx)
    new = bytes(im.b)
    diff = [i for i in range(len(e0)) if e0[i] != new[i]]
    assert 1 <= len(diff) <= 4 and diff[-1] - diff[0] < 4, f"Entry 0 changed at {len(diff)} bytes"
    return new, va + o["strid"]


def check_e0(im, name_idx):
    """On a finished image: hooks W and B with the real string index."""
    o = ls.offsets(boot=True)
    va = ls.cave_from_site(im) - o["W"]
    assert ls.verify(im, va, o["W"], name_idx), "hook B is missing"
    return va
