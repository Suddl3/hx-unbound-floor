"""Test build 27: Clear Listen (clear_listen_arm.py, hooks I and J) in test_save_guard's Thumb interpreter, from the
patched stock sites through the cave, the Listen-model table (listen_table_arm FIND) and stubs of every stock call.

I (draw, from 0x280accb4): page 1 (the second page) draws slot 2 as text with Snapshot Bypass's calls, in order,
label "Clear\\nListen", then the stock 0x280cda90(0, 0) and on at 0x280accbc; any other page only the stock call.
J (press, from 0x280b040a): items 0..7 reach the stock tbh's targets, items 9.. the stock error path, both with every
register but r0..r3 / ip unchanged. Item 8: for each block 0..39 that is a block (type 6) with a row in the table,
the getter is asked for its own Listen index (A = -2, as the stock panel; -3 = a second model,
which failed on the unit in GK27; flag 0); each path's positions 10 and 19 (path ends) are never read; only an On value is set, to Off of the same type,
through the public set. Then the message, once, and on at 0x280b0568 with r4..r11 and sp as they came."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import key_words  # noqa: E402
import clear_listen_arm as cl  # noqa: E402
import listen_table_arm as lt  # noqa: E402
import test_save_guard as t  # noqa: E402

LT_VA = 0x10013000
HANDLE_V = 0x284C9000
VIEW = 0x20030000
# pinned here, not taken from the module
DRAW, DRAW_RESUME, PRESS, DONE, BAD = 0x280ACCB4, 0x280ACCBC, 0x280B040A, 0x280B0568, 0x280B069C
ITEMS = (0x280B075E, 0x280B0806, 0x280B06C4, 0x280B067C, 0x280B069C, 0x280B05E6, 0x280B0570, 0x280B04DC)
W = {0x280CDE7C: "show", 0x280CD954: "bg", 0x280CD96C: "edge", 0x280CD93C: "fg", 0x280CDE4C: "label_c",
     0x280CD88C: "value_c", 0x280CD804: "label", 0x280CD8C4: "ring", 0x280CDE30: "value", 0x280CDA90: "end"}
A_NORMAL = 0xFFFFFFFE                                          # -2 (stock panel 0x280ad9f4), pinned here
PATH_ENDS = (10, 19, 30, 39)
STOCK_SLOT4 = ["show", "bg", "edge", "fg", "label_c", "value_c", "label", "ring", "value"]   # 0x280acef8..0x280acf70


def cstr(c, a):
    s = bytearray()
    while c.r8(a):
        s.append(c.r8(a)); a += 1
    return bytes(s)


def setup(models, diag=False):
    tcode, of, _, _ = lt.build(models)
    find = LT_VA + of
    code, oi, oj = cl.build(find, diag)
    c = t.Cpu()
    c.load(LT_VA, tcode)
    c.load(t.CAVE, code)
    for s, b in cl.site_patches(t.CAVE + oi, t.CAVE + oj).items():
        c.load(s, b)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    for k, v in regs.items():
        c.r[k] = v
    c.r[13], c.r[14] = t.SP0, 0xDEAD
    return c, regs


def run_draw(page):
    c, regs = setup(lt.MODELS)
    regs[7] = VIEW; c.r[7] = VIEW
    c.w8(VIEW + 0x61, page)
    calls = []

    def stub(name):
        def f(cpu):
            assert cpu.r[13] == t.SP0
            arg = cpu.r[1]
            if name in ("label", "value"):
                arg = cstr(cpu, arg)
            calls.append((name, cpu.r[0], arg))
            for k in (0, 1, 2, 3, 12):
                cpu.r[k] = 0x6E6E0000 + k
            cpu.go(cpu.r[14])
        return f
    for va, name in W.items():
        c.stubs[va] = stub(name)
    c.run(DRAW, DRAW_RESUME, limit=2000)
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    return calls


def run_press(item, models=None, blocks=None, live=None, get_fail=(), diag=False, set_ret=0, set_keeps=False):
    """blocks: n -> item bytes (COPY); live: (n, B) -> 5-byte value (GET). diag: the NAM_CL_DIAG build (HGS1D);
    set_ret: SET's result; set_keeps: SET leaves the value as it was (a refused set)."""
    c, regs = setup(lt.MODELS if models is None else models, diag)
    regs[7] = item; c.r[7] = item
    blocks, live = blocks or {}, dict(live or {})
    log = {"copy": [], "get": [], "set": [], "msg": [], "handle": 0}

    def ret(cpu, r0):
        for k in (1, 2, 3, 12):
            cpu.r[k] = 0x7C7C0000 + k
        cpu.r[0] = r0
        cpu.go(cpu.r[14])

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
        assert t.snapshot(cpu, cpu.r[3], 5) == bytes(5)
        if (n, b) in get_fail:
            ret(cpu, 0xFFFFFFE2); return
        cpu.load(cpu.r[3], live.get((n, b), b"\x02" + bytes(4))); ret(cpu, 0)

    def set_(cpu):
        assert cpu.r[0] == HANDLE_V and cpu.r[13] % 8 == 0
        n, p, v = cpu.r[1], t.snapshot(cpu, cpu.r[2], 9), t.snapshot(cpu, cpu.r[3], 5)
        a, b, flag = struct.unpack("<IIB", p)
        assert a == A_NORMAL and flag == 0
        log["set"].append((n, b, v))
        if not set_keeps:
            live[(n, b)] = v
        ret(cpu, set_ret)

    def msg(cpu):
        assert cpu.r[13] % 8 == 0
        log["msg"].append((cstr(cpu, cpu.r[0]), cpu.r[1])); ret(cpu, 0)
    c.stubs.update({0x28114A1C: handle, 0x281384B0: copy, 0x2813AAB8: get, 0x2813ABDC: set_, 0x280CD194: msg})
    stops = set(ITEMS) | {DONE, BAD}
    hit = []

    def stop(va):
        def f(cpu):
            hit.append(va); cpu.r[15] = 0xFFFFFFF0
        return f
    for va in stops:
        c.stubs[va] = stop(va)
    c.run(PRESS, 0xFFFFFFF0, limit=40000)
    assert len(hit) == 1, hit
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)], \
        ([hex(c.r[k]) for k in range(4, 12)], hex(c.r[13]))
    return hit[0], log, live


def model_item(pid, n, typ=6):
    b = bytes([typ]) + b"\x11\x22\x33\x44" + t.body(pid, [1] * n, [2] * n)
    return (b + bytes(range(256)) * 2)[:0x122]


def main():
    ok = 0
    # ---- I: draw
    assert run_draw(0) == [("end", 0, 0)]
    calls = run_draw(1)
    assert [n for n, _, _ in calls] == STOCK_SLOT4 + ["end"], calls
    assert all(s == 2 for n, s, _ in calls[:-1]) and calls[-1] == ("end", 0, 0)
    d = {n: a for n, _, a in calls}
    assert d["show"] == 1 and d["label"] == b"Clear\nListen" and d["value"] == b"" and d["ring"] == 0
    assert (d["bg"], d["edge"], d["fg"], d["label_c"], d["value_c"]) == (0xB1B1B1, 0x4D4D4D, 0xFFFFFF, 0xB1B1B1,
                                                                          0xFFFFFF)
    for page in (2, 3, 0xFF):
        assert run_draw(page) == [("end", 0, 0)]
    ok += 6
    # ---- J: stock items and the error path
    for item in range(8):
        hit, log, _ = run_press(item)
        assert hit == ITEMS[item] and log["handle"] == 0, (item, hex(hit))
        ok += 1
    for item in (9, 10, 11, 12, 0xFF):
        hit, log, _ = run_press(item)
        assert hit == BAD and log["handle"] == 0
        ok += 1
    # ---- J: Clear Listen, the as-built table (Hard Gate Key, preset id 382)
    HG = lt.MODELS[0][1]
    OTHER = next(p for p in range(HG + 1, 0x10000) if p not in [r[1] for r in lt.MODELS])   # a model not in the table
    on_i, on_f, off = b"\x02\x01\x00\x00\x00", b"\x03\x00\x00\x80\x3f", b"\x02\x00\x00\x00\x00"
    blocks = {0: model_item(HG, 9), 3: model_item(HG, 9), 4: model_item(OTHER, 9), 6: model_item(HG, 5),
              8: model_item(HG, 9, typ=7), 12: model_item(HG, 12), 38: model_item(HG, 9)}
    blocks.update({n: model_item(HG, 9) for n in PATH_ENDS})   # never read, even if they looked like gates
    live = {(0, 8): off, (3, 8): on_i, (12, 8): on_f, (38, 8): on_i, (4, 8): on_i, (6, 8): on_i, (8, 8): on_i}
    live.update({(n, 8): on_i for n in PATH_ENDS})
    hit, log, after = run_press(8, blocks=blocks, live=live)
    assert hit == DONE and log["handle"] == 1 and log["copy"] == [n for n in range(40) if n not in PATH_ENDS], log["copy"]
    assert log["get"] == [(0, 8), (3, 8), (12, 8), (38, 8)], log["get"]
    assert log["set"] == [(3, 8, off), (12, 8, b"\x03" + bytes(4)), (38, 8, off)], log["set"]
    assert log["msg"] == [(b"SC Listen Off" if key_words.ENABLED else b"Key Listen Off", 1000)]
    assert after[(4, 8)] == on_i and after[(6, 8)] == on_i and after[(8, 8)] == on_i     # not Listen blocks
    assert all(after[(n, 8)] == on_i for n in PATH_ENDS)
    ok += 1
    hit, log, _ = run_press(8)                                  # empty preset: nothing set, message still shown
    assert hit == DONE and log["get"] == [] and log["set"] == [] and len(log["msg"]) == 1
    ok += 1
    hit, log, _ = run_press(8, blocks=blocks, live=live, get_fail={(3, 8)})   # a failed read: left alone
    assert hit == DONE and [s[0] for s in log["set"]] == [12, 38]
    ok += 1
    # ---- J: several models: each block's own index
    many = [("a", 122, 8), ("b", 300, 12), ("c", 7, 3), ("d", 127, 8)]
    mb = {1: model_item(300, 13), 2: model_item(7, 4), 5: model_item(127, 9), 9: model_item(300, 12),
          11: model_item(122, 9)}
    ml = {(1, 12): on_i, (2, 3): on_f, (5, 8): off, (11, 8): on_i, (9, 12): on_i}
    hit, log, _ = run_press(8, models=many, blocks=mb, live=ml)
    assert hit == DONE and log["get"] == [(1, 12), (2, 3), (5, 8), (11, 8)], log["get"]
    assert [(n, b) for n, b, _ in log["set"]] == [(1, 12), (2, 3), (11, 8)], log["set"]
    ok += 1
    # ---- J: the Sidechain/Key rows of a NAM_KEY_STEREO build: both models cleared, a third left alone
    sc2 = [("HD2_GateHardGateKeyMono", 382, 8), ("HD2_GateHardGateKeyStereo", 518, 8)]
    hit, log, _ = run_press(8, models=sc2, blocks={0: model_item(382, 9), 1: model_item(518, 9), 2: model_item(384, 9)},
                            live={(0, 8): on_i, (1, 8): on_f, (2, 8): on_i})
    assert hit == DONE and log["get"] == [(0, 8), (1, 8)], log["get"]
    assert log["set"] == [(0, 8, off), (1, 8, b"\x03" + bytes(4))], log["set"]
    ok += 1
    # ---- NAM_CL_DIAG (HGS1D): the same scan and sets; each set block read back; the message shows the results
    def diag(blocks, live, **kw):
        hit, log, after = run_press(8, models=sc2, blocks=blocks, live=live, diag=True, **kw)
        assert hit == DONE and len(log["msg"]) == 1 and log["msg"][0][1] == cl.DIAG_MS
        return log, after, log["msg"][0][0]
    one = {3: model_item(382, 9)}
    log, after, m = diag(one, {(3, 8): on_i})
    assert m == b"CL f1 s0 g0 v0" and log["get"] == [(3, 8), (3, 8)] and log["set"] == [(3, 8, off)], (m, log)
    assert after[(3, 8)] == off
    log, after, m = diag(one, {(3, 8): on_i}, set_ret=0xFFFFFFD4, set_keeps=True)   # refused (-44): still On
    assert m == b"CL f1 s-2c g0 v1" and after[(3, 8)] == on_i, m
    log, after, m = diag(one, {(3, 8): on_f}, set_ret=0xFFFFFECD, set_keeps=True)   # -307, a float On
    assert m == b"CL f1 s-133 g0 vbf", m
    log, after, m = diag(one, {(3, 8): on_i}, set_ret=0x12345678)
    assert m == b"CL f1 s12345678 g0 v0", m
    log, after, m = diag(one, {(3, 8): on_i}, set_ret=0x80000000, set_keeps=True)
    assert m == b"CL f1 s-80000000 g0 v1", m
    log, after, m = diag({}, {})                                                  # nothing found
    assert m == b"CL f0 s0 g0 v0" and log["set"] == [], m
    log, after, m = diag({0: model_item(382, 9), 1: model_item(518, 9), 25: model_item(518, 9), 26: model_item(382, 9)},
                         {(0, 8): on_i, (1, 8): off, (25, 8): on_f, (26, 8): on_i})
    assert m == b"CL f3 s0 g0 v0" and [x[0] for x in log["set"]] == [0, 25, 26] and len(log["get"]) == 7, (m, log)
    blocks17 = {n: model_item(382, 9) for n in range(40) if n not in PATH_ENDS}
    log, after, m = diag(blocks17, {(n, 8): on_i for n in blocks17}, set_ret=0xFFFFFFD4, set_keeps=True)
    assert m == b"CL f24 s-2c g0 v1" and len(log["set"]) == 36, m                 # 36 blocks: 0x24
    ok += 8
    # ---- build 29: every panel 2 pages (pinned here; apply_all_panels checks the stock bytes in the image)
    assert (cl.ONE_PAGE, cl.ONE_PAGE_STOCK, cl.ONE_PAGE_NEW) == (0x280ACBDC, bytes.fromhex("012000210246"),
                                                                bytes.fromhex("022001210246"))
    ok += 1
    print(f"Clear Listen: {ok} cases PASS (draw {DRAW:#x} -> page 2 slot 3 text; press {PRESS:#x}: items 0..7 "
          f"stock, 8 = Clear Listen, 9.. error)")


if __name__ == "__main__":
    main()
