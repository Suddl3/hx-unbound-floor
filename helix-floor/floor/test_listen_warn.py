"""Test build 30: the Key Listen warning (listen_warn_arm.py, hook K) in test_save_guard's Thumb interpreter, from the
class-3 tick's entry through the cave, the Listen-model table (listen_table_arm FIND) and stubs of every stock call.

K(event, ctx): the stock tick 0x280cc74c runs first, once, with the caller's r0 / r1. Then a pass counter in the
cave: below PERIOD nothing else happens. At PERIOD, while a message is showing (0x281b97dc != 0) nothing either
(the next pass tries again); else the counter restarts and the blocks are scanned with the getter only (A = -2,
path ends 10 / 19 / 30 / 39 never read). The first block with Listen On shows "Key Listen On" for 1000 ms, once,
and the scan stops. Nothing is ever set. r4..r11 and sp come back; every call on an 8-byte-aligned stack."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import key_words  # noqa: E402
import listen_table_arm as lt  # noqa: E402
import listen_warn_arm as lw  # noqa: E402
import test_clear_listen as tc  # noqa: E402
import test_save_guard as t  # noqa: E402

LT_VA = 0x10013000
HANDLE_V = 0x284C9000
# pinned here, not taken from the module
TICK, MSG_CNT, LIT = 0x280CC74C, 0x281B97DC, 0x280CE554
PERIOD = 500
A_NORMAL = 0xFFFFFFFE
PATH_ENDS = (10, 19, 30, 39)
EVENT, CTX = 0x20020000, 0x281B97CC


def run(state, msg_cnt=0, blocks=None, live=None, models=None):
    tcode, of, _, _ = lt.build(lt.MODELS if models is None else models)
    find = LT_VA + of
    code, ok_, os_ = lw.build(find)
    c = t.Cpu()
    c.load(LT_VA, tcode)
    c.load(t.CAVE, code)
    c.w32(t.CAVE + os_, state)
    c.w32(MSG_CNT, msg_cnt)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[0], c.r[1] = EVENT, CTX
    c.r[13], c.r[14] = t.SP0, 0xDEADBEEF
    blocks, live = blocks or {}, dict(live or {})
    log = {"tick": [], "handle": 0, "copy": [], "get": [], "set": [], "msg": []}

    def ret(cpu, r0):
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.r[0] = r0
        cpu.go(cpu.r[14])

    def tick(cpu):
        assert cpu.r[13] % 8 == 0
        log["tick"].append((cpu.r[0], cpu.r[1])); ret(cpu, 0x5A5A)

    def handle(cpu):
        assert cpu.r[13] % 8 == 0
        log["handle"] += 1; ret(cpu, HANDLE_V)

    def copy(cpu):
        assert cpu.r[0] == HANDLE_V and cpu.r[3] == 0x122 and cpu.r[13] % 8 == 0
        n = cpu.r[1]; log["copy"].append(n)
        if n in blocks:
            cpu.load(cpu.r[2], blocks[n]); ret(cpu, 0)
        else:
            ret(cpu, 0xFFFFFFD4)

    def get(cpu):
        assert cpu.r[0] == HANDLE_V and cpu.r[13] % 8 == 0
        n, p = cpu.r[1], t.snapshot(cpu, cpu.r[2], 9)
        a, b, flag = struct.unpack("<IIB", p)
        assert a == A_NORMAL and flag == 0, p
        log["get"].append((n, b))
        cpu.load(cpu.r[3], live.get((n, b), b"\x02" + bytes(4))); ret(cpu, 0)

    def set_(cpu):
        log["set"].append(cpu.r[1]); ret(cpu, 0)

    def msg(cpu):
        assert cpu.r[13] % 8 == 0
        log["msg"].append((tc.cstr(cpu, cpu.r[0]), cpu.r[1])); ret(cpu, 0)
    c.stubs.update({TICK: tick, 0x28114A1C: handle, 0x281384B0: copy, 0x2813AAB8: get, 0x2813ABDC: set_,
                    0x280CD194: msg})
    c.run(t.CAVE + ok_, 0xDEADBEEE, limit=40000)
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)], \
        ([hex(c.r[k]) for k in range(4, 12)], hex(c.r[13]))
    assert log["tick"] == [(EVENT, CTX)], log["tick"]          # stock tick: once, the caller's arguments
    assert log["set"] == []                                    # never sets
    return log, c.r32(t.CAVE + os_)


def main():
    ok = 0
    on_i, on_f, off = b"\x02\x01\x00\x00\x00", b"\x03\x00\x00\x80\x3f", b"\x02\x00\x00\x00\x00"
    mi = tc.model_item
    HG = lt.MODELS[0][1]                                       # the as-built table: Hard Gate Key (382)
    # ---- passes below the period: nothing but the stock tick
    for s in (0, 1, 200, PERIOD - 2):
        log, st = run(s, blocks={3: mi(HG, 9)}, live={(3, 8): on_i})
        assert st == s + 1 and log["handle"] == 0 and log["msg"] == []
        ok += 1
    # ---- the period, Listen On in block 12 (and 25 after it): one message, the scan stops at 12, counter 0
    OTHER = next(p for p in range(HG + 1, 0x10000) if p not in [r[1] for r in lt.MODELS])   # a model not in the table
    blocks = {0: mi(HG, 9), 3: mi(OTHER, 9), 8: mi(HG, 9, typ=7), 12: mi(HG, 12), 25: mi(HG, 9)}
    blocks.update({n: mi(HG, 9) for n in PATH_ENDS})
    live = {(0, 8): off, (3, 8): on_i, (8, 8): on_i, (12, 8): on_f, (25, 8): on_i}
    live.update({(n, 8): on_i for n in PATH_ENDS})
    log, st = run(PERIOD - 1, blocks=blocks, live=live)
    assert st == 0 and log["handle"] == 1 and log["msg"] == [(b"SC Listen On" if key_words.ENABLED else b"Key Listen On", 1000)], log
    assert log["copy"] == [n for n in range(13) if n != 10] and log["get"] == [(0, 8), (12, 8)], log
    ok += 1
    # ---- Listen On only in a path end and in non-Listen blocks: no message, every block looked at
    b2 = {n: blocks[n] for n in (0, 3, 8, *PATH_ENDS)}
    log, st = run(PERIOD - 1, blocks=b2, live=live)
    assert st == 0 and log["msg"] == [] and log["copy"] == [n for n in range(40) if n not in PATH_ENDS]
    assert log["get"] == [(0, 8)]
    ok += 1
    # ---- nothing listening; empty preset
    log, st = run(PERIOD - 1, blocks={0: mi(HG, 9)}, live={(0, 8): off})
    assert st == 0 and log["msg"] == [] and log["get"] == [(0, 8)]
    log, st = run(PERIOD - 1)
    assert st == 0 and log["msg"] == [] and log["get"] == []
    ok += 2
    # ---- a message is showing at the period: no scan, the next pass tries again
    for s in (PERIOD - 1, PERIOD, PERIOD + 70):
        log, st = run(s, msg_cnt=37, blocks=blocks, live=live)
        assert st == s + 1 and log["handle"] == 0 and log["msg"] == []
        ok += 1
    log, st = run(PERIOD + 5, blocks=blocks, live=live)             # the message gone: now
    assert st == 0 and len(log["msg"]) == 1
    ok += 1
    # ---- several models: each block's own index
    many = [("a", 122, 8), ("b", 300, 12), ("c", 7, 3)]
    log, st = run(PERIOD - 1, models=many, blocks={1: mi(300, 13), 2: mi(7, 4)},
                  live={(1, 12): off, (2, 3): on_f})
    assert log["get"] == [(1, 12), (2, 3)] and len(log["msg"]) == 1
    ok += 1
    # ---- the Sidechain/Key rows of a NAM_KEY_STEREO build: Listen On in the stereo model warns too
    sc2 = [("HD2_GateHardGateKeyMono", 382, 8), ("HD2_GateHardGateKeyStereo", 518, 8)]
    log, st = run(PERIOD - 1, models=sc2, blocks={1: mi(384, 9), 2: mi(382, 9), 5: mi(518, 9)},
                  live={(1, 8): on_i, (2, 8): off, (5, 8): on_i})
    assert log["get"] == [(2, 8), (5, 8)] and log["msg"] == [(b"SC Listen On" if key_words.ENABLED else b"Key Listen On", 1000)], log
    ok += 1
    assert (lw.LIT, lw.TICK, lw.MSG_CNT, lw.PERIOD) == (LIT, TICK, MSG_CNT, PERIOD)
    ok += 1
    print(f"Key Listen warning: {ok} cases PASS (tick literal {LIT:#x} -> hook K; stock tick first; every {PERIOD} "
          f"passes, not over another message; \"Key Listen On\" 1000 ms if any Listen is On; sets nothing)")


if __name__ == "__main__":
    main()
