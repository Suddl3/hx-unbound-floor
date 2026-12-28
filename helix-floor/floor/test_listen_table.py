"""Test build 25: the Listen-model table (listen_table_arm.py) and every guard in table mode, in test_save_guard's
Thumb interpreter.

1. FIND / ZERO on their own, with made-up tables of several models (ids below and above 255, indexes small and
   large): only a body whose preset id matches a row (u32, high half zero) and that has more values than the row's
   index gets that index's 4 value bytes zeroed; nothing else in memory changes; r0, r1, r4..r12, sp come back.
2. Every guard test of builds 15..24 (save A / B, load C, flow D / E, clip F, notify H) again, with each hook
   calling the table built from MODELS (Hard Gate Mono only): the same cases must give the same results.
3. Hook H with several models: Listen On in a block of one model turns Off every other Listen block of any model,
   each through its own Listen index and with Off of its own type; a change of a parameter that is Listen in
   another model but not in this one does nothing.
4. MODELS agrees with save_guard_arm (preset id 122, Listen = value 8, 9 values) and with stage_key_listen's slot.
"""
import functools
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import listen_table_arm as lt  # noqa: E402
import test_save_guard as t  # noqa: E402

LT_VA = 0x10013000          # where the table piece sits in the tests (clear of t.CAVE's hooks)
BODY = 0x20030000


def table_cpu(models):
    code, of, oz, _ = lt.build(models)
    c = t.Cpu()
    c.load(LT_VA, code)
    return c, LT_VA + of, LT_VA + oz


def call(c, entry, body):
    regs = {k: 0x3000 + 0x17 * k for k in (0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[2], c.r[13], c.r[14] = body, t.SP0, 0xBEEF | 1
    c.run(entry, 0xBEEE, limit=400)
    assert c.r[13] == t.SP0 and all(c.r[k] == v for k, v in regs.items()), "registers not kept"
    return c


def body(pid, n, seed=0):
    rnd = random.Random(pid * 7 + n * 13 + seed)
    vals = [rnd.choice([1, 2, 0x3F800000]) for _ in range(n)]
    return t.body(pid, vals, [rnd.choice([1, 2, 3]) for _ in range(n)])


# The guard tests copied from nam-lite (test_save_guard ... test_notify_guard) check Hard Gate Mono (preset id 122,
# Listen = value 8) bodies: run in table mode, the hooks get that one-row table. The as-built table (lt.MODELS, the
# Sidechain/Key models) is checked by consistent() and the assignments / Clear Listen / warning tests.
GK30_MODELS = [("HD2_GateHardGateMono", 122, 8)]


def unit():
    ok = 0
    models = [("a", 122, 8), ("b", 300, 12), ("c", 7, 3), ("d", 0x1234, 20), ("e", 0x7A00, 1)]
    for m in (models, [models[0]], list(reversed(models))):
        for pid in (122, 300, 7, 0x1234, 0x7A00, 0, 123, 0x17A, 0x10000 + 122, 0x7A, 299, 0x10000 * 300):
            for n in range(0, 24):
                b = body(pid, n)
                row = {p: i for _, p, i in m}.get(pid)
                hit = row is not None and n > row
                c, find, zero = table_cpu(m)
                c.load(BODY, b)
                call(c, find, BODY)
                assert c.r[2] == BODY
                if hit:
                    r3 = c.r[3]
                    assert c.r8(r3) == pid & 0xFF and c.r8(r3 + 1) == pid >> 8 and c.r8(r3 + 2) == row
                    assert c.r8(r3 + 3) == lt.body_off(row)
                else:
                    assert c.r[3] == 0, (pid, n, hex(c.r[3]))
                assert t.snapshot(c, BODY, len(b)) == b
                c, find, zero = table_cpu(m)
                c.load(BODY, b)
                call(c, zero, BODY)
                after = t.snapshot(c, BODY, len(b))
                if hit:
                    t.expect_zeroed(b, after, lt.body_off(row))
                else:
                    assert after == b, (pid, n)
                ok += 2
    return ok


def guards_in_table_mode():
    """Every earlier guard test with each hook calling the table (MODELS)."""
    import clip_guard_arm, flow_guard_arm, load_guard_arm, notify_guard_arm, save_guard_arm
    import test_clip_guard, test_flow_guard, test_load_guard, test_notify_guard
    code, of, oz, _ = lt.build(GK30_MODELS)        # the earlier tests' gate: Hard Gate Mono (pid 122, Listen 8)
    find, zero = LT_VA + of, LT_VA + oz
    saved = {m: m.build for m in (save_guard_arm, load_guard_arm, flow_guard_arm, clip_guard_arm, notify_guard_arm)}
    t.Cpu.preload = [(LT_VA, code)]
    try:
        for m in (save_guard_arm, load_guard_arm, flow_guard_arm, clip_guard_arm):
            m.build = functools.partial(saved[m], zero=zero)
            assert m.build()[0] != saved[m]()[0]                 # really the table mode
        notify_guard_arm.build = functools.partial(saved[notify_guard_arm], find=find, maxidx=8)
        test_notify_guard.TABLE = True
        for test in (t, test_load_guard, test_flow_guard, test_clip_guard, test_notify_guard):
            test.main()
    finally:
        for m, b in saved.items():
            m.build = b
        t.Cpu.preload = []
        test_notify_guard.TABLE = False


def notify_models():
    """Hook H with three models in the table."""
    import notify_guard_arm as ng
    import test_notify_guard as tn
    models = [("gate", 122, 8), ("comp", 300, 12), ("small", 7, 3)]
    code, of, oz, _ = lt.build(models)
    saved = ng.build
    t.Cpu.preload = [(LT_VA, code)]
    ng.build = functools.partial(saved, find=LT_VA + of, maxidx=12)
    tn.TABLE = True
    ok = 0
    try:
        def item(pid, idx, extra=0):
            return tn.item(6, t.body(pid, [1] * (idx + 1 + extra), [2] * (idx + 1 + extra)))
        blocks = {0: item(122, 8), 5: item(300, 12), 9: item(7, 3, 2), 21: item(122, 8, 3), 30: item(300, 12),
                  33: item(301, 12), 34: item(300, 11)}             # 33: not in the table; 34: too few values
        idx_of = {0: 8, 5: 12, 9: 3, 21: 8, 30: 12, 33: 12, 34: 11}
        on_i, on_f = b"\x02\x01\x00\x00\x00", b"\x03\x00\x00\x80\x3f"
        listen = {n: on_i for n in blocks}
        listen[9] = on_f                                         # a float-typed Listen: Off keeps type 3
        listeners = (0, 5, 9, 21, 30)
        for blk in listeners:
            idx = idx_of[blk]
            prm = tn.param(b=idx)
            extra, sets, state = tn.run(blk, prm, on_i, blocks, listen, idx_of=idx_of)
            want = [n for n in listeners if n != blk]
            assert [s[0] for s in sets] == want and [e[0] for e in extra] == want, (blk, sets, extra)
            for n, v in sets:
                assert v == listen[n][:1] + bytes(4), (n, v)
            for n, p, v in extra:
                assert p[4:8] == struct.pack("<I", idx_of[n]) and p[:4] == prm[:4] and v == listen[n][:1] + bytes(4)
            assert state[33] == on_i and state[34] == on_i               # never touched
            ok += 1
        # a parameter that is Listen elsewhere but not in this block's model: nothing
        for blk, b in ((5, 8), (0, 12), (9, 8), (0, 3), (33, 12), (34, 11), (0, 13)):
            extra, sets, _ = tn.run(blk, tn.param(b=b), on_i, blocks, listen, idx_of=idx_of)
            assert extra == [] and sets == [], (blk, b)
            ok += 1
    finally:
        ng.build = saved
        t.Cpu.preload = []
        tn.TABLE = False
    return ok


def sidechain_models():
    """Hook H with the Sidechain/Key rows as NAM_KEY_STEREO builds them: Hard Gate Key (382) and Hard Gate Key Stereo
    (518), both Listen = value 8. Listen On on either turns every other block of either model Off; Listen on a
    block of neither (the stock Hard Gate, 122; Hard Gate Stereo, 127) or an old body (8 values) is left alone."""
    import notify_guard_arm as ng
    import test_notify_guard as tn
    models = [("HD2_GateHardGateKeyMono", 382, 8), ("HD2_GateHardGateKeyStereo", 518, 8)]
    code, of, oz, _ = lt.build(models)
    saved = ng.build
    t.Cpu.preload = [(LT_VA, code)]
    ng.build = functools.partial(saved, find=LT_VA + of, maxidx=8)
    tn.TABLE = True
    ok = 0
    try:
        def item(pid, n=9):
            return tn.item(6, t.body(pid, [1] * n, [2] * n))
        blocks = {0: item(382), 3: item(518), 7: item(382), 12: item(518), 20: item(122), 21: item(127), 22: item(518, 8)}
        idx_of = {n: 8 for n in blocks}
        on_i = b"\x02\x01\x00\x00\x00"
        listen = {n: on_i for n in blocks}
        keyed = (0, 3, 7, 12)
        for blk in keyed:
            extra, sets, state = tn.run(blk, tn.param(b=8), on_i, blocks, listen, idx_of=idx_of)
            want = [n for n in keyed if n != blk]
            assert [s[0] for s in sets] == want and [e[0] for e in extra] == want, (blk, sets, extra)
            assert all(v == on_i[:1] + bytes(4) for _, v in sets)
            assert state[20] == state[21] == state[22] == on_i                # the stock gates, the old body
            ok += 1
        for blk in (20, 21, 22):                                              # not a Listen: nothing
            extra, sets, _ = tn.run(blk, tn.param(b=8), on_i, blocks, listen, idx_of=idx_of)
            assert extra == [] and sets == [], blk
            ok += 1
        for pid in (382, 518):                                                # ZERO: both models' bodies saved Off
            c, find, zero = table_cpu(models)
            b = body(pid, 9)
            c.load(BODY, b)
            call(c, zero, BODY)
            t.expect_zeroed(b, t.snapshot(c, BODY, len(b)), lt.body_off(8))
            ok += 1
    finally:
        ng.build = saved
        t.Cpu.preload = []
        tn.TABLE = False
    return ok


def consistent():
    import save_guard_arm as sg
    assert GK30_MODELS == [("HD2_GateHardGateMono", sg.PID, sg.IDX)] and sg.NMIN == sg.IDX + 1
    assert lt.body_off(sg.IDX) == sg.VAL
    import key_listen as kl                                                    # Listen = slot 9 = value index 8
    import stage_sidechain as sc
    assert lt.MODELS == [(x.model.name, x.model.pid, x.listen_index) for x in sc.LAYS] and kl.NAME == "KeyListen"


def main():
    ok = unit()
    guards_in_table_mode()
    ok += notify_models()
    ok += sidechain_models()
    consistent()
    print(f"listen table: {ok} table / multi-model cases PASS; guard tests A..F, H PASS in table mode "
          f"(models: {', '.join(f'{n} {p}/{i}' for n, p, i in lt.MODELS)})")


if __name__ == "__main__":
    main()
