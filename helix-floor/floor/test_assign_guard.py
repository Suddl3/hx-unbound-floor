"""Test build 26: the assignments guard (assign_guard_arm.py, hook S) in test_save_guard's Thumb interpreter: from the
patched start of the public set call 0x2813abdc through the cave, the Listen-model table (listen_table_arm FIND),
the trampoline (SET's 10 stock bytes) to a stub of the rest of SET at 0x2813abe6 (records the call, then runs SET's
real epilogue), and a stub of the block copy 0x281384b0 over made-up blocks 0..39.

Checks: SET runs exactly once, with the caller's handle, block and param reference, and its result comes back.
The value it gets is the caller's, except when the caller sets a block's own Listen index (from the table) to a
non-zero value: then it is Off (the caller's type byte, 4 zero bytes). Off values, other parameters, other
models, blocks with too few values, empty block numbers and non-block items pass unchanged. The caller's param and
value bytes are never written; r4..r11 and sp come back; the copy runs on an 8-byte-aligned stack."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assign_guard_arm as ag  # noqa: E402
import listen_table_arm as lt  # noqa: E402
import test_save_guard as t  # noqa: E402

SET, RESUME, COPY = 0x2813ABDC, 0x2813ABE6, 0x281384B0   # pinned here, not taken from the module
STOCK = bytes.fromhex("2de9f0430746" "85b00846")
RET = 0x28100000
HANDLE = 0x284C9000
PARAM, VALUE = 0x20020000, 0x20020100
LT_VA = 0x10013000


def item(typ, body):
    b = bytes([typ]) + b"\x11\x22\x33\x44" + body
    return (b + bytes(range(256)) * 2)[:0x122]


def model_item(pid, n, listen_at=None, on=0, typ=6):
    vals = [1] * n
    if listen_at is not None and listen_at < n:
        vals[listen_at] = on
    return item(typ, t.body(pid, vals, [2] * n))


def param(b=8, a=b"\xfd\xff\xff\xff", flag=0):
    return a + struct.pack("<I", b) + bytes([flag])


def run(models, block, prm, val, blocks, result=0):
    tcode, of, _, _ = lt.build(models)
    maxidx = max(i for _, _, i in models)
    code, os_ = ag.build(LT_VA + of, maxidx)
    c = t.Cpu()
    c.load(LT_VA, tcode)
    c.load(t.CAVE, code)
    for s, b in ag.site_patches(t.CAVE + os_).items():
        c.load(s, b)
    c.load(PARAM, prm); c.load(VALUE, val)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[0], c.r[1], c.r[2], c.r[3] = HANDLE, block, PARAM, VALUE
    c.r[13], c.r[14] = t.SP0, RET | 1
    sets, copies = [], []

    def resume(cpu):                                   # inside SET after its prologue
        assert cpu.r[7] == HANDLE and cpu.r[0] == cpu.r[1], (hex(cpu.r[7]), cpu.r[0], cpu.r[1])
        sets.append((cpu.r[1], t.snapshot(cpu, cpu.r[2], 9), t.snapshot(cpu, cpu.r[3], 5)))
        for k in range(0, 10):
            cpu.r[k] = 0x5A5A0000 + k
        cpu.r[12] = 0x5A5A000C
        cpu.r[0] = result
        cpu.r[13] += 0x14                                 # SET's epilogue: add sp, #0x14; pop {r4-r9, pc}
        for k in (4, 5, 6, 7, 8, 9):
            cpu.r[k] = cpu.r32(cpu.r[13]); cpu.r[13] += 4
        pc = cpu.r32(cpu.r[13]); cpu.r[13] += 4
        cpu.go(pc)

    def copy(cpu):
        assert cpu.r[0] == HANDLE and cpu.r[3] == 0x122 and cpu.r[13] % 8 == 0
        n = cpu.r[1]
        copies.append(n)
        if n in blocks:
            cpu.load(cpu.r[2], blocks[n]); cpu.r[0] = 0
        else:
            cpu.r[0] = 0xFFFFFFD4                         # -44: no block there
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.go(cpu.r[14])
    c.stubs[RESUME] = resume
    c.stubs[COPY] = copy
    c.run(SET, RET, limit=20000)
    assert c.r[0] == result, hex(c.r[0])
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    assert t.snapshot(c, PARAM, 9) == prm and t.snapshot(c, VALUE, 5) == val
    assert len(sets) == 1 and sets[0][:2] == (block, prm), sets
    return sets[0][2], copies


def main():
    assert (ag.SET, ag.RESUME, ag.COPY) == (SET, RESUME, COPY) and ag.STOCK[SET] == STOCK
    ok = 0
    on_i, on_f, on_hi, off = (b"\x02\x01\x00\x00\x00", b"\x03\x00\x00\x80\x3f", b"\x02\x00\x00\x00\x01",
                              b"\x02\x00\x00\x00\x00")
    # 1. MODELS as built (Hard Gate Key, Listen = 8; NAM_KEY_STEREO: 518 / 8; NAM_KEY_NOISE: Noise Gate Key, Listen = 6;
    #    NAM_KEY_COMP: Deluxe Comp Key, Listen = 10; NAM_KEY_ENVF: Mutant / Mystery Filter Key 10, Autofilter Key 14;
    #    NAM_KEY_SWELL: Autoswell Key 9; NAM_KEY_HORIZON: Horizon Gate Key 7; NAM_KEY_ROCHESTER:
    #    Rochester Comp Key 11; NAM_KEY_KINKY: Kinky Comp Key 8; NAM_KEY_STUDIO: LA Studio
    #    Comp Key 9; NAM_KEY_SQUEEZE: Red Squeeze Key 6; NAM_KEY_3BAND: 3-Band Comp Key 15, Stereo 16; NAM_KEY_OPTO:
    #    Ampeg Opto Comp Key 7; NAM_KEY_TRANSIENT: Transient Shaper Key 9; NAM_KEY_DELAY: Ducked Delay Key 14, Stereo 15;
    #    NAM_KEY_FLANGER: Dynamix Flanger Key 16; NAM_KEY_SWELL_DELAY: Adriatic Swell Key 14, Stereo 16, Vintage Swell Key 14, Stereo 15)
    hg = lt.MODELS
    HG = hg[0][1]                                      # Hard Gate Key's preset id (382)
    listen = {"HardGate": 8, "NoiseGate": 6, "DeluxeComp": 10, "MutantFilter": 10, "MysterFilter": 10, "AutoFilter": 14,
              "AutoSwell": 9, "HorizonGate": 7, "RochesterComp": 11, "KinkyComp": 8,
              "LAStudioComp": 9, "RedSqueeze": 6, "3BandCompKeyMono": 15, "3BandCompKeyStereo": 16, "OptoComp": 7,
              "TransientShaper": 9, "DuckedDelayKeyMono": 14, "DuckedDelayKeyStereo": 15, "DynamixFlanger": 16,
              "SwellAdriaticKeyMono": 14, "SwellAdriaticKeyStereo": 16, "SwellVintageDigitalKeyMono": 14, "SwellVintageDigitalKeyStereo": 15}
    assert hg[0][1:] == (HG, 8) and all([i] == [v for k, v in listen.items() if k in n] for n, _, i in hg)
    OTHER = next(p for p in range(HG + 1, 0x10000) if p not in [r[1] for r in hg])   # a model not in the table
    blocks = {0: model_item(HG, 9, 8, 0), 3: model_item(HG, 9, 8, 1), 4: model_item(OTHER, 9),
              6: model_item(HG, 5), 8: model_item(HG, 9, 8, 1, typ=7), 12: model_item(HG, 12, 8, 1),
              13: model_item(HG, 8)}
    for blk in (0, 3, 12):
        for prm in (param(), param(a=b"\x00\x01\x00\x00", flag=1), param(a=b"\xfe\xff\xff\xff")):
            for val in (on_i, on_f, on_hi):
                got, copies = run(hg, blk, prm, val, blocks, result=blk)
                assert got == val[:1] + bytes(4) and copies == [blk], (blk, prm, val, got)
                ok += 1
            got, copies = run(hg, blk, prm, off, blocks)              # Off passes, no copy needed
            assert got == off and copies == [], copies
            ok += 1
    for blk, prm, val in [
        (3, param(b=7), on_i), (3, param(b=9), on_i), (3, param(b=0x108), on_i), (3, param(b=0x10008), on_i),
        (3, param(b=0x1000008), on_i), (4, param(), on_i), (6, param(), on_i), (8, param(), on_i),
        (13, param(), on_i), (30, param(), on_i), (39, param(), on_f),
    ]:
        got, _ = run(hg, blk, prm, val, blocks, result=0xFFFFFFFE)
        assert got == val, (blk, prm, got)
        ok += 1
    # 1b. the Sidechain/Key rows of a NAM_KEY_STEREO build: either model's Listen can't be set On; a third can
    sc2 = [("HD2_GateHardGateKeyMono", 382, 8), ("HD2_GateHardGateKeyStereo", 518, 8)]
    sb = {0: model_item(382, 9, 8, 1), 1: model_item(518, 9, 8, 1), 2: model_item(384, 9, 8, 1)}
    for blk, hit in ((0, True), (1, True), (2, False)):
        for val in (on_i, on_f):
            got, copies = run(sc2, blk, param(), val, sb, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, val, got)
            ok += 1
    # 1c. a NAM_KEY_NOISE build: Noise Gate Key's Listen (value 6) can't be set On; its other values, and Hard Gate
    #     Key's value 6 (Low Cut), can
    sc4 = sc2 + [("HD2_GateNoiseGateKeyMono", 381, 6), ("HD2_GateNoiseGateKeyStereo", 605, 6)]
    sd = {0: model_item(382, 9, 8, 1), 1: model_item(381, 7, 6, 1), 2: model_item(605, 7, 6, 1), 3: model_item(123, 7, 6, 1)}
    for blk, b, hit in ((0, 8, True), (0, 6, False), (1, 6, True), (1, 5, False), (2, 6, True), (2, 3, False), (3, 6, False)):
        for val in (on_i, on_f):
            got, _ = run(sc4, blk, param(b=b), val, sd, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1d. a NAM_KEY_COMP build: Deluxe Comp Key's Listen (value 10) can't be set On; its value 8 (Low Cut) can
    sc6 = sc4 + [("HD2_CompressorDeluxeCompKeyMono", 435, 10), ("HD2_CompressorDeluxeCompKeyStereo", 436, 10)]
    se = {0: model_item(435, 11, 10, 1), 1: model_item(436, 11, 10, 1), 2: model_item(119, 11, 10, 1), 3: model_item(382, 9, 8, 1)}
    for blk, b, hit in ((0, 10, True), (0, 8, False), (1, 10, True), (1, 6, False), (2, 10, False), (3, 8, True)):
        for val in (on_i, on_f):
            got, _ = run(sc6, blk, param(b=b), val, se, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1e. a NAM_KEY_ENVF build: Autofilter Key's Listen (value 14) and Mutant Filter Key's (10) can't be set On;
    #     Autofilter Key's value 10 (Level) can
    scf = sc6 + [("HD2_FilterMutantFilterKeyMono", 449, 10), ("HD2_FilterAutoFilterKeyMono", 451, 14),
                 ("HD2_FilterAutoFilterKeyStereo", 452, 14)]
    sf = {0: model_item(449, 11, 10, 1), 1: model_item(451, 15, 14, 1), 2: model_item(452, 15, 14, 1), 3: model_item(300, 15, 14, 1)}
    for blk, b, hit in ((0, 10, True), (0, 9, False), (1, 14, True), (1, 10, False), (2, 14, True), (2, 13, False), (3, 14, False)):
        for val in (on_i, on_f):
            got, _ = run(scf, blk, param(b=b), val, sf, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1f. a NAM_KEY_SWELL + NAM_KEY_HORIZON build: Autoswell Key's Listen (value 9) and Horizon Gate Key's (7) can't be
    #     set On; Autoswell Key's value 7 (Low Cut) can
    sch = scf + [("HD2_CompressorAutoSwellKeyMono", 415, 9), ("HD2_GateHorizonGateKeyMono", 430, 7),
                 ("HD2_GateHorizonGateKeyStereo", 433, 7)]
    sg = {0: model_item(415, 10, 9, 1), 1: model_item(430, 8, 7, 1), 2: model_item(433, 8, 7, 1), 3: model_item(597, 8, 7, 1)}
    for blk, b, hit in ((0, 9, True), (0, 7, False), (1, 7, True), (1, 6, False), (2, 7, True), (2, 5, False), (3, 7, False)):
        for val in (on_i, on_f):
            got, _ = run(sch, blk, param(b=b), val, sg, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1g. a NAM_KEY_ROCHESTER + NAM_KEY_KINKY build: Rochester Comp Key's Listen (value 11) and Kinky Comp Key's (8)
    #     can't be set On; Rochester Comp Key's value 8 (Key) can
    srk = sch + [("HD2_CompressorRochesterCompKeyMono", 420, 11), ("HD2_CompressorKinkyCompKeyMono", 418, 8),
                 ("HD2_CompressorKinkyCompKeyStereo", 419, 8)]
    sk = {0: model_item(420, 12, 11, 1), 1: model_item(418, 9, 8, 1), 2: model_item(419, 9, 8, 1), 3: model_item(557, 12, 11, 1)}
    for blk, b, hit in ((0, 11, True), (0, 8, False), (1, 8, True), (1, 7, False), (2, 8, True), (2, 5, False), (3, 11, False)):
        for val in (on_i, on_f):
            got, _ = run(srk, blk, param(b=b), val, sk, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1h. a NAM_KEY_STUDIO + NAM_KEY_SQUEEZE build: LA Studio Comp Key's Listen (value 9) and Red Squeeze Key's (6)
    sls = srk + [("HD2_CompressorLAStudioCompKeyStereo", 423, 9), ("HD2_CompressorRedSqueezeKeyMono", 424, 6)]
    sl = {0: model_item(423, 10, 9, 1), 1: model_item(424, 7, 6, 1), 2: model_item(121, 7, 6, 1)}
    for blk, b, hit in ((0, 9, True), (0, 6, False), (1, 6, True), (1, 5, False), (2, 6, False)):
        for val in (on_i, on_f):
            got, _ = run(sls, blk, param(b=b), val, sl, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1i. a NAM_KEY_3BAND build: Listen is value 15 on 3-Band Comp Key and 16 on the stereo one, whose 15 (High Cut) can be set
    sbs = sls + [("HD2_Compressor3BandCompKeyMono", 426, 15), ("HD2_Compressor3BandCompKeyStereo", 427, 16)]
    sb = {0: model_item(426, 16, 15, 1), 1: model_item(427, 17, 16, 1), 2: model_item(368, 17, 16, 1)}
    for blk, b, hit in ((0, 15, True), (0, 14, False), (1, 16, True), (1, 15, False), (2, 16, False)):
        for val in (on_i, on_f):
            got, _ = run(sbs, blk, param(b=b), val, sb, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1j. a NAM_KEY_OPTO + NAM_KEY_TRANSIENT + NAM_KEY_DELAY build. Ducked Delay Key's Listen has two values after it (tempo sync)
    sos = sbs + [("HD2_CompressorOptoCompKeyMono", 428, 7), ("HD2_CompressorTransientShaperKeyStereo", 587, 9),
                 ("HD2_DelayDuckedDelayKeyMono", 431, 14), ("HD2_DelayDuckedDelayKeyStereo", 434, 15)]
    so = {0: model_item(428, 8, 7, 1), 1: model_item(587, 10, 9, 1), 2: model_item(431, 17, 14, 1), 3: model_item(434, 18, 15, 1),
          4: model_item(77, 17, 14, 1)}
    for blk, b, hit in ((0, 7, True), (0, 6, False), (1, 9, True), (1, 8, False), (2, 14, True), (2, 15, False), (2, 16, False),
                        (3, 15, True), (3, 14, False), (3, 17, False), (4, 14, False)):
        for val in (on_i, on_f):
            got, _ = run(sos, blk, param(b=b), val, so, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1k. a NAM_KEY_FLANGER build: Listen is value 16 on Dynamix Flanger Key, its last shown one, with two after it (tempo sync)
    sfs = sos + [("HD2_FlangerDynamixFlangerKeyMono", 453, 16), ("HD2_FlangerDynamixFlangerKeyStereo", 454, 16)]
    sf = {0: model_item(453, 19, 16, 1), 1: model_item(454, 19, 16, 1), 2: model_item(304, 19, 16, 1)}
    for blk, b, hit in ((0, 16, True), (0, 15, False), (0, 17, False), (1, 16, True), (1, 18, False), (2, 16, False)):
        for val in (on_i, on_f):
            got, _ = run(sfs, blk, param(b=b), val, sf, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 1l. a NAM_KEY_SWELL_DELAY build: four Listen indexes, each with the two tempo sync values after it
    sds = sfs + [("HD2_DelaySwellAdriaticKeyMono", 455, 14), ("HD2_DelaySwellAdriaticKeyStereo", 456, 16),
                 ("HD2_DelaySwellVintageDigitalKeyMono", 457, 14), ("HD2_DelaySwellVintageDigitalKeyStereo", 458, 15)]
    sd = {0: model_item(455, 17, 14, 1), 1: model_item(456, 19, 16, 1), 2: model_item(457, 17, 14, 1), 3: model_item(458, 18, 15, 1),
          4: model_item(345, 17, 14, 1)}
    for blk, b, hit in ((0, 14, True), (0, 13, False), (0, 15, False), (1, 16, True), (1, 14, False), (1, 18, False), (2, 14, True),
                        (3, 15, True), (3, 14, False), (3, 16, False), (4, 14, False)):
        for val in (on_i, on_f):
            got, _ = run(sds, blk, param(b=b), val, sd, result=blk)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    # 2. several models: each block's own Listen index only
    many = [("a", 122, 8), ("b", 300, 12), ("c", 7, 3), ("d", 127, 8)]
    mb = {1: model_item(300, 13, 12, 1), 2: model_item(7, 4, 3, 1), 5: model_item(127, 9, 8, 1),
          9: model_item(300, 12), 10: model_item(122, 9, 8, 1)}
    for blk, b, hit in [(1, 12, True), (1, 8, False), (1, 3, False), (2, 3, True), (2, 8, False), (5, 8, True),
                        (5, 12, False), (9, 12, False), (10, 8, True), (10, 12, False), (10, 3, False)]:
        for val in (on_i, on_f):
            got, _ = run(many, blk, param(b=b), val, mb)
            assert got == (val[:1] + bytes(4) if hit else val), (blk, b, val, got)
            ok += 1
    got, copies = run(many, 1, param(b=13), on_i, mb)                 # above every Listen index: no copy
    assert got == on_i and copies == []
    ok += 1
    print(f"assignments guard: {ok} cases PASS (site {SET:#x} wrapped, trampoline -> {RESUME:#x}, copy {COPY:#x})")


if __name__ == "__main__":
    main()
