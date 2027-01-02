"""The Lite feed (NAM_STORE_LITE: AFB's lite variant, m4/nam_afb_lite.bin) on
Unicorn, in test_afb's rig grown with DSP 0's resource-cache record and a pool model (every 0x11 that returned >= 0,
per DSP: cache offset -> word), and in the store tests' machine (test_store_emmc.Floor, the lite store modules) with the
REAL store_read_lite, LDIRTY, name cache and op 0x4C.

  - boot order: CAP DSP 1, CAP DSP 0 (both at POOL_CAP), CLEAR DSP 0, CLEAR DSP 1, then the template; numbers only once
    TREADY is 1, ascending; every Lite into both DSPs' pools (DSP 0 then 1: data reversed into DSP order, flag on; no
    flag off after a CLEAR); one card read or one 0x11 a tick;
  - LDIRTY drives it (GEN is not the feed's); a REPLACE while playing goes flag off -> data -> flag on per DSP, the data
    never written under flag 1; a DELETE / a Full / an empty number: flag off only; numbers that need nothing pass in one
    tick; entries not read yet wait;
  - a Full cycle preempts the feed between steps, and the feed reads its number again (CAPBUF);
  - a cache reset on one DSP: that DSP alone is capped, cleared and re-mirrored;
  - DSP 0's refusals (capacity value, an entry above POOL_CAP at the cap or later, the mutex busy, 4 failed sends) turn
    the feed off for DSP 0 only; AFB stays on; a failed send never sets LMIR;
  - the DSP 1 split: a DSP 1 entry between POOL_CAP and 0x3FCB00 at the cap: DSP 1 capped at 0x3FCB00, AFB on, DSP 1's
    feed off; AFB off stops DSP 1's feed only (DSP 0 capped, cleared, fed in OFF); a DSP whose feed goes off drops its
    mirrored flags unless a stock entry covers the flag table; a DSP whose record is not usable stalls nothing;
  - the POOL request (LREQ / LRES): the staging pushed, the flag off, the cap states; refused without a Lite staged;
  - the joint machine: COMMIT / REPLACE / DELETE through the real store; op 0x4C with no card write; INFO 36 / 37.
Needs what test_afb needs (the release image: HX_FN_IMAGE or HX_FLOOR_HXF). usage:
    python test_lite_feed.py [NAME ...]      the tests
    python test_lite_feed.py --mutants [i ...]   the targeted mutants of the feed's code (each must be killed)
    python test_lite_feed.py --cmd-mutants       op 0x4C / INFO 36 / 37's mutants in the store's lite cmd module
    python test_lite_feed.py --host-mutants [i ...]   the feed host's mutants (test_host_* and test_store_tick)
    python test_lite_feed.py --version-mutants [i ...]   the per-DSP rule's mutants (test_joint_versions_*)"""
import os
import random
import struct
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_afb as TA  # noqa: E402
from test_afb import Rig, APP_STARTED, RC0, RC_DSP1, Skip, expected_want  # noqa: E402
import nam_afb as A  # noqa: E402
import nam_store as NS  # noqa: E402

M32 = 0xFFFFFFFF
OFF = NS.SB_OFF
NAMED, EMPTY = NS.TITLE_STATE["NAMED"], NS.TITLE_STATE["EMPTY"]
LITE_ST, PEDAL_ST, FULL_ST = NAMED | 1 << 2, NAMED | 2 << 2, NAMED
UNITS = ("msg", "msg0", "lite_read", "emmc")
MUT = {}                                    # a mutant's (code, symbols) for every lite Rig (run_mutants)
HOSTMODE = {}                               # {"on": True}: lrig() makes rigs of the feed host (test_host_shared)


def lrig(**kw):
    if HOSTMODE.get("on"):
        return hrig(**kw)
    if MUT:
        kw.setdefault("module", TA.afb_module(lite=True, code=MUT["code"]))
        kw.setdefault("syms", MUT["code"][1])
    return Rig(lite=True, **kw)


def ldsp(r):
    return r.sb(OFF["LDSP"])


def ready(r):
    """Both DSPs capped and cleared (DSP 1's cap is AFB's, D_CAPPED: LDSP byte 1 is 4; the feed host's is its own: 5)."""
    return ldsp(r) & 7 == 5 and (ldsp(r) >> 8) & 7 == (5 if getattr(r, "host", False) else 4)


def set_name(r, n, state):
    r.w32(NS.TITLE + (n - 1) * NS.TITLE_ENTRY, NS.TITLE_TAG << 24 | 1 << 8 | state)


def unread(r, n):
    r.w32(NS.TITLE + (n - 1) * NS.TITLE_ENTRY, 1 << 8)


def bits(r, name):
    out = set()
    for w in range(4):
        v = r.sb(OFF[name] + 4 * w)
        out |= {32 * w + b + 1 for b in range(32) if v >> b & 1}
    return out


def set_bits(r, name, ns):
    for w in range(4):
        r.sb_w(OFF[name] + 4 * w, sum(1 << (n - 1 - 32 * w) for n in ns if 32 * w < n <= 32 * w + 32))


def dirty(r, ns):
    set_bits(r, "LDIRTY", bits(r, "LDIRTY") | set(ns))


def pay(seed):
    rnd = random.Random(seed)
    return struct.pack("<2048I", *(rnd.getrandbits(32) for _ in range(2048)))


def put_lite(r, n, seed, kind=0x0002, st=LITE_ST):
    d = pay(seed)
    r.lite_store[n] = (d, kind)
    set_name(r, n, st)
    return d


def dsp_words(d):
    return list(struct.unpack("<2048I", d))[::-1]


def slot(r, d, n):
    return [r.pool[d].get(A.POOL_DATA + (n - 1) * A.SLOT_WORDS + j) for j in range(2048)]


def flag(r, d, n):
    return r.pool[d].get(A.POOL_CAP + n - 1)


def feed_pushes(r, since=0):
    """The feed's sends since push index `since`: (dsp, kind, n) with kind clear / off / on / data."""
    out = []
    for p in r.pushes[since:]:
        o, w = p["hdr"][1], p["hdr"][2]
        if p["dsp"] == 1 and o == A.RESERVE_OFFSET:
            continue
        if o == A.POOL_CAP and w == 128:
            out.append((p["dsp"], "clear", 0))
        elif A.POOL_CAP <= o < A.POOL_CAP + 128 and w == 1:
            out.append((p["dsp"], "on" if struct.unpack("<I", p["data"])[0] == 1 else "off", o - A.POOL_CAP + 1))
        elif A.POOL_CAP <= o and o + w <= A.POOL_CAP + 128 and w > 1:
            out.append((p["dsp"], "zero", o - A.POOL_CAP))          # an off pass's run of the table
        elif w == 1 and o >= A.POOL_DATA and (o - A.POOL_DATA) % A.SLOT_WORDS == A.SLOT_WORDS - 1:
            out.append((p["dsp"], "top", (o - A.POOL_DATA) // A.SLOT_WORDS + 1))
        elif w == 2048 and (o - A.POOL_DATA) % A.SLOT_WORDS == 0:
            out.append((p["dsp"], "data", (o - A.POOL_DATA) // A.SLOT_WORDS + 1))
        else:
            raise AssertionError(f"a send outside the pool's layout: {p['hdr']}")
    return out


def full_pushes(r):
    return [p for p in r.pushes if p["dsp"] == 1 and p["hdr"][1] == A.RESERVE_OFFSET]


def tick_checked(r, n=1):
    """n ticks, each with at most one unit: one 0x11 (msg / msg0), or the card (one call's reads: a template chunk,
    store_idle's, store_read_lite's; lite_read in the plain rig)."""
    for _ in range(n):
        before = r.floor.reads if r.floor is not None else 0
        r.tick()
        k = r.ntick
        units = [e for e in r.log if e[0] in UNITS and e[-1] == k]
        sends = [e for e in units if e[0] in ("msg", "msg0")]
        card = len(sends) < len(units) or (r.floor is not None and r.floor.reads > before)   # (the joint store's reads)
        assert len(sends) + card <= 1, f"tick {k}: {units}, card {card}"


def run_checked(r, pred, limit=600):
    for _ in range(limit):
        if pred(r):
            return True
        tick_checked(r)
    return pred(r)


def booted(tready=True, **kw):
    """A lite rig after init and app start, AFB settled (the blank table pushed), both DSPs capped and cleared."""
    r = lrig(**kw)
    r.init()
    r.mu.mem_write(APP_STARTED, b"\x01")
    assert run_checked(r, lambda r: (getattr(r, "host", False) or r.settled() and r.want_done() == expected_want(r))
                       and ready(r)), (r.st(), hex(ldsp(r)), hex(r.sb(0x2C)))
    if tready:
        r.sb_w(OFF["TREADY"], 1)
    return r


def mirrored(r, ns):
    return {n for n in ns if n in bits(r, "LMIR0") and n in bits(r, "LMIR1")}


def settle_feed(r, limit=600):
    """Ticks until the feed has nothing left (no step, no request, no stale number a ready DSP holds, LDIRTY empty)."""
    def idle(r):
        rd = (ldsp(r) & 7 == 5, (ldsp(r) >> 8) & 7 == (5 if getattr(r, "host", False) else 4))
        return (r.sb(OFF["LSTEP"]) & 0x700) == 0 and r.sb(OFF["LREQ"]) >> 31 == 0 and not bits(r, "LDIRTY") and \
            not any(n for d in (0, 1) if rd[d] for n in bits(r, f"LSTALE{d}")
                    if r.lite_store.get(n) is not None or n in bits(r, f"LMIR{d}") or r.floor is not None)
    assert run_checked(r, idle, limit), (hex(r.sb(OFF["LSTEP"])), sorted(bits(r, "LSTALE0"))[:8])


# ------------------------------------------------------------------------------------------------------------ tests
def test_constants():
    """The pool's geometry is nam_floor's (the kernels'), the records are nam_store's, the variant mechanism's bins."""
    import nam_floor as nf
    assert (A.POOL_CAP, A.POOL_WORDS, A.POOL_DATA) == (nf.POOL_CAP, nf.POOL_WORDS, nf.POOL_CAP + 128) == \
        (0x3BCA80, 0x40080, 0x3BCB00)
    assert nf.CACHE_BASE + A.POOL_CAP == nf.FLOOR_POOL_FLAG and nf.CACHE_BASE + A.POOL_DATA + 0x7FF == nf.FLOOR_POOL_TOP
    assert NS.RC_DSP == (RC0, RC_DSP1) and A.RC_DSP0 == RC0
    assert A.load()[0] != A.load(True)[0]
    assert A.LBUF + NS.LITE_PLEN <= A.TPLBUF and A.CAPBUF + NS.LITE_PLEN <= A.LBUF


def adr_targets(code, end):
    """Every pc-relative address the module forms (adr / addw rd, pc, #imm) before `end`: [(at, target)]."""
    out = []
    for at in range(0, end - 3, 2):
        h1, h2 = struct.unpack_from("<HH", code, at)
        if h1 & 0xFBFF == 0xF20F and not h2 & 0x8000:          # addw rd, pc, #imm12 (adr.w, add form)
            imm = (h1 >> 10 & 1) << 11 | (h2 >> 12 & 7) << 8 | h2 & 0xFF
            out.append((at, ((at + 4) & ~3) + imm))
    return out


def test_adr_reach():
    """clang encodes an adr.w past +-4 KB modulo 4 KB without a word: every adr.w of both variants must name one of the
    module's labels (afb_data, the tick, the name, the stream reads) — the lite module's feed code comes first for it."""
    for lite in (False, True):
        code, syms = A.load(lite)
        names = {syms[k] for k in ("afb_data", "afb_tick", "afb_name", "afb_sread")} | \
            ({syms["afb_fread"], syms["fd_sread"]} if lite else set())
        got = adr_targets(code, syms["afb_name"])
        assert got and all(t in names for _, t in got), [(hex(a), hex(t)) for a, t in got if t not in names]


def test_boot_order():
    """APP_STARTED -> CAP DSP 1 -> CAP DSP 0 (both at POOL_CAP, under their mutexes) -> CLEAR DSP 0 -> CLEAR DSP 1 ->
    the template's reads; no number before TREADY; then the Lites ascending, each read once, into DSP 0 then DSP 1:
    data (the payload reversed), flag on; no flag off after the CLEAR; one unit a tick."""
    r = lrig()
    r.init()
    lites = {3: put_lite(r, 3, 3), 9: put_lite(r, 9, 9, kind=0x1002), 40: put_lite(r, 40, 40, kind=0x0003,
                                                                                   st=PEDAL_ST)}
    set_name(r, 5, FULL_ST)
    set_name(r, 6, EMPTY)
    dirty(r, range(1, 129))                                   # the mount's nc_moved: every number
    r.mu.mem_write(APP_STARTED, b"\x01")
    assert run_checked(r, lambda r: r.settled() and ready(r))
    ev = [e for e in r.log if e[0] in ("capw", "capw0", "msg", "msg0", "emmc")]
    assert ev[0] == ("capw", A.POOL_CAP, ev[0][2], True) and ev[1][:2] == ("capw0", A.POOL_CAP) and ev[1][3], ev[:2]
    assert [e[0] for e in ev[2:4]] == ["msg0", "msg"] and all(e[1] == (A.KEY, A.POOL_CAP, 128) for e in ev[2:4])
    assert ev[4][0] == "emmc", ev[4]
    assert r.cap() == A.POOL_CAP and r.u32(RC0 + 4) == A.POOL_CAP
    assert feed_pushes(r) == [(0, "clear", 0), (1, "clear", 0)]
    assert all(r.pool[d].get(A.POOL_CAP + k) == 0 for d in (0, 1) for k in range(128))
    assert bits(r, "LSTALE0") == bits(r, "LSTALE1") == set(range(1, 129))
    n0 = len(r.pushes)
    tick_checked(r, 20)                                       # TREADY 0: nothing of the numbers
    assert len(r.pushes) == n0 and not r.events("lite_read")     # (LDIRTY folded into the stale sets meanwhile)
    assert not bits(r, "LDIRTY") and bits(r, "LSTALE0") == bits(r, "LSTALE1") == set(range(1, 129))
    r.sb_w(OFF["TREADY"], 1)
    settle_feed(r)
    seq = feed_pushes(r, n0)
    want = [x for n in sorted(lites) for x in ((0, "data", n), (0, "on", n), (1, "data", n), (1, "on", n))]
    assert seq == want, seq
    assert [e[1] for e in r.events("lite_read")] == sorted(lites)
    for n, d in lites.items():
        for dsp in (0, 1):
            assert slot(r, dsp, n) == dsp_words(d) and flag(r, dsp, n) == 1, (n, dsp)
    unread_ns = set(range(1, 129)) - set(lites) - {5, 6}                # (their name cache entries never read: wait)
    assert mirrored(r, range(1, 129)) == set(lites) and bits(r, "LSTALE0") == bits(r, "LSTALE1") == unread_ns
    assert r.sb(OFF["LCNT"]) == 2 + 4 * len(lites) and r.sb(OFF["LFAIL"]) == 0
    assert len(full_pushes(r)) == 1 and r.sb(NS.SB_OFF["GEN"]) == 0


def test_one_tick_passes_numbers_without_work():
    """128 stale numbers, one Lite at 128: the first numbers tick reads 128 (nothing else costs a tick); a number whose
    name cache entry is not read yet waits (its stale bits stay)."""
    r = booted(tready=False)
    put_lite(r, 128, 1)
    for n in range(1, 128):
        set_name(r, n, EMPTY if n % 2 else FULL_ST)
    unread(r, 64)
    r.sb_w(OFF["TREADY"], 1)
    tick_checked(r)
    assert [e[1] for e in r.events("lite_read")] == [128] and r.events("lite_read")[0][2] == r.ntick
    assert 64 in bits(r, "LSTALE0") and 64 in bits(r, "LSTALE1")
    assert bits(r, "LSTALE0") == {64, 128}
    settle_feed(r)
    assert bits(r, "LSTALE0") == bits(r, "LSTALE1") == {64}
    set_name(r, 64, EMPTY)
    tick_checked(r, 3)
    assert not bits(r, "LSTALE0") and not bits(r, "LSTALE1")


def test_bounded_per_tick_with_store_idle():
    """store_idle(1) reading the card (it answers 1): no feed that tick; else the feed's one unit."""
    r = booted(idle_stub=True)
    for n in (2, 4):
        put_lite(r, n, n)
    dirty(r, (2, 4))
    calls = {"k": 0}

    def ret(allow):                                         # every other store_idle(1) reads the card
        if allow != 1:
            return 0
        calls["k"] += 1
        return calls["k"] % 2
    r.idle_ret = ret
    for _ in range(40):
        tick_checked(r)
        k = r.ntick
        idle_read = [e for e in r.log if e[0] == "idle" and e[2] == k and e[1] == 1 and e[4] == 1]
        feed = [e for e in r.log if e[0] in ("msg0", "msg", "lite_read") and e[-1] == k]
        assert not (idle_read and feed), (k, idle_read, feed)
    assert [e for e in r.log if e[0] == "idle" and e[1] == 1 and e[4] == 1]
    settle_feed(r)
    assert mirrored(r, (2, 4)) == {2, 4}


def test_replace_while_playing():
    """A mirrored Lite REPLACEd (LDIRTY): read, then per DSP flag off -> data -> flag on, one send a tick; the data never
    lands while the slot's flag is 1 (the block plays its own copy, then silence, then the new capture)."""
    r = booted()
    put_lite(r, 7, 1)
    dirty(r, (7,))
    settle_feed(r)
    n0 = len(r.pushes)
    new = put_lite(r, 7, 2)
    dirty(r, (7,))
    settle_feed(r)
    seq = feed_pushes(r, n0)
    assert seq == [(0, "off", 7), (0, "data", 7), (0, "on", 7), (1, "off", 7), (1, "data", 7), (1, "on", 7)], seq
    ticks = [p["tick"] for p in r.pushes[n0:]]
    assert len(set(ticks)) == 6
    fl = {0: 1, 1: 1}
    for p in r.pushes[n0:]:
        kind = feed_pushes(r, r.pushes.index(p))[0]
        if kind[1] == "data":
            assert fl[kind[0]] == 0, "data written under flag 1"
        else:
            fl[kind[0]] = 1 if kind[1] == "on" else 0
    for d in (0, 1):
        assert slot(r, d, 7) == dsp_words(new) and flag(r, d, 7) == 1
    assert len(r.events("lite_read")) == 2


def test_delete_and_kinds():
    """A DELETE (EMPTY) or a Full at a mirrored number: flag off on each DSP, no read, LMIR cleared; a Pedal and a Lite 16
    are fed like a Lite."""
    r = booted()
    put_lite(r, 2, 2)
    put_lite(r, 3, 3, kind=0x0003, st=PEDAL_ST)
    put_lite(r, 4, 4, kind=0x1002, st=LITE_ST | 1 << 4)
    put_lite(r, 50, 50, st=NAMED | 3 << 2)                  # kind bits 3: no kind the feed knows: never read
    dirty(r, (2, 3, 4, 50))
    settle_feed(r)
    assert mirrored(r, (2, 3, 4, 50)) == {2, 3, 4} and 50 not in [e[1] for e in r.events("lite_read")]
    reads, n0 = len(r.events("lite_read")), len(r.pushes)
    del r.lite_store[2]
    set_name(r, 2, EMPTY)
    del r.lite_store[3]
    set_name(r, 3, FULL_ST)
    dirty(r, (2, 3))
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "off", 2), (1, "off", 2), (0, "off", 3), (1, "off", 3)]
    assert len(r.events("lite_read")) == reads and mirrored(r, (2, 3, 4)) == {4}
    assert not ({2, 3} & (bits(r, "LMIR0") | bits(r, "LMIR1")))
    assert all(flag(r, d, n) == 0 for d in (0, 1) for n in (2, 3))


def test_read_refused_flags_off():
    """store_read_lite refusing a number the name cache calls a Lite (-61, a race): LFAIL + 1 and the DSPs' flags off
    (fail closed), never data."""
    r = booted()
    put_lite(r, 5, 5)
    dirty(r, (5,))
    settle_feed(r)
    n0 = len(r.pushes)
    r.lite_store[5] = -61
    dirty(r, (5,))
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "off", 5), (1, "off", 5)] and r.sb(OFF["LFAIL"]) == 1
    r.lite_busy = 3                                         # -64: the same step next tick, no failure counted
    r.lite_store[5] = (pay(6), 2)
    dirty(r, (5,))
    settle_feed(r)
    assert r.sb(OFF["LFAIL"]) == 1 and mirrored(r, (5,)) == {5} and slot(r, 1, 5) == dsp_words(pay(6))


def test_full_cycle_preempts_and_reads_again():
    """A Full cycle (SEL changed) between the Lite's read and its data: the cycle runs with no feed send, then the feed
    reads the number again (the cycle's READ took CAPBUF) and pushes the Lite, never the Full's buffer."""
    r = booted()
    d = put_lite(r, 11, 11)
    dirty(r, (11,))
    assert run_checked(r, lambda r: r.events("lite_read"))
    r.store[20] = TA.capture_raw()
    r.sb_w(0x0C, 20)
    k0 = r.ntick
    assert run_checked(r, lambda r: r.want_done() == 20 and r.st() == 4)
    k1 = r.ntick
    assert not [e for e in r.log if e[0] in ("msg0", "lite_read") or (e[0] == "msg" and e[1][1] != A.RESERVE_OFFSET)
                if e[0] in ("msg", "msg0", "lite_read") and k0 < e[-1] <= k1]
    settle_feed(r)
    assert len(r.events("lite_read")) == 2
    for dsp in (0, 1):
        assert slot(r, dsp, 11) == dsp_words(d)
    assert r.reserve == TA.merged(TA.capture_raw())


def test_cache_reset_one_dsp():
    """DSP 1's cache reset: AFB re-caps it (POOL_CAP) and re-pushes the Full, the feed clears and re-mirrors DSP 1 only;
    DSP 0's reset: the feed alone, DSP 0 only, no Full push."""
    r = booted()
    ls = {n: put_lite(r, n, n) for n in (1, 30)}
    dirty(r, ls)
    settle_feed(r)
    n0, f0 = len(r.pushes), len(full_pushes(r))
    r.w32(RC_DSP1 + 4, A.CAP_FULL)
    assert run_checked(r, lambda r: r.cap() == A.POOL_CAP and ready(r))
    settle_feed(r)
    assert feed_pushes(r, n0) == [(1, "clear", 0), (1, "data", 1), (1, "on", 1), (1, "data", 30), (1, "on", 30)]
    assert run_checked(r, lambda r: len(full_pushes(r)) == f0 + 1 and r.st() == 4)
    n1, f1 = len(r.pushes), len(full_pushes(r))
    r.w32(RC0 + 4, A.CAP_FULL)
    assert run_checked(r, lambda r: r.u32(RC0 + 4) == A.POOL_CAP and ready(r))
    settle_feed(r)
    assert feed_pushes(r, n1) == [(0, "clear", 0), (0, "data", 1), (0, "on", 1), (0, "data", 30), (0, "on", 30)]
    assert len(full_pushes(r)) == f1 and r.sb(0x28) == 1
    assert mirrored(r, (1, 30)) == {1, 30}


def test_cache_reset_mid_step():
    """DSP d's cache reset (its pool lost) after the step's data and before its flag on: CLEAR puts the step's sub-step
    back to 0, so d gets the data again before the flag on. Checked every tick: a flag 1 only over the right data."""
    for dsp in (0, 1):
        r = booted()
        d = put_lite(r, 9, 9)
        dirty(r, (9,))
        n0 = len(r.pushes)
        assert run_checked(r, lambda r: (dsp, "data", 9) in feed_pushes(r, n0))
        assert (r.sb(OFF["LSTEP"]) >> 12) & 3 == 2 and (r.sb(OFF["LSTEP"]) >> 11) & 1 == dsp
        r.w32((RC0 if dsp == 0 else RC_DSP1) + 4, A.CAP_FULL)
        r.pool[dsp].clear()

        def torn(r):
            for e in (0, 1):
                assert flag(r, e, 9) != 1 or slot(r, e, 9) == dsp_words(d), (dsp, e, feed_pushes(r, n0))
            return False
        run_checked(r, lambda r: torn(r) or (r.sb(OFF["LSTEP"]) & 0x700 == 0 and ready(r)
                                             and flag(r, 0, 9) == 1 and flag(r, 1, 9) == 1))
        settle_feed(r)
        torn(r)
        seq = feed_pushes(r, n0)
        k = seq.index((dsp, "clear", 0))
        assert seq[k + 1:].count((dsp, "data", 9)) == 1, (dsp, seq)
        assert seq.index((dsp, "data", 9), k) < seq.index((dsp, "on", 9), k), (dsp, seq)
        for e in (0, 1):
            assert flag(r, e, 9) == 1 and slot(r, e, 9) == dsp_words(d), (dsp, e, seq)
        assert mirrored(r, (9,)) == {9}


def test_fold_under_ir_mutex_a():
    """The fold takes IR mutex A (try-lock): held elsewhere, LDIRTY stays as it is and nothing is folded or sent; once
    free, the fold runs and the new capture is fed."""
    r = booted()
    put_lite(r, 8, 8)
    dirty(r, (8,))
    settle_feed(r)
    d = put_lite(r, 8, 80)
    r.busy.add(NS.IR_MUTEX_A)
    dirty(r, (8,))
    n0 = len(r.pushes)
    tick_checked(r, 30)
    assert bits(r, "LDIRTY") == {8} and 8 not in bits(r, "LSTALE0") | bits(r, "LSTALE1")
    assert feed_pushes(r, n0) == []
    r.busy.discard(NS.IR_MUTEX_A)
    settle_feed(r)
    assert not bits(r, "LDIRTY")
    for e in (0, 1):
        assert slot(r, e, 8) == dsp_words(d) and flag(r, e, 8) == 1


def test_clear_only_in_tpl_tchk_idle():
    """DSP 0's cache reset during a Full cycle: re-capped at once, but its CLEAR waits for TPL / TCHK / IDLE (no feed
    0x11 inside the cycle), then DSP 0 is cleared and fed again."""
    r = booted()
    d = put_lite(r, 3, 3)
    dirty(r, (3,))
    settle_feed(r)
    r.store[20] = TA.capture_raw()
    r.sb_w(0x0C, 20)
    assert run_checked(r, lambda r: r.st() == 5)                     # READ
    r.w32(RC0 + 4, A.CAP_FULL)
    r.pool[0].clear()
    n0, seen = len(r.pushes), []
    for _ in range(600):
        s, k = r.st(), len(r.pushes)
        tick_checked(r)
        seen.append(s)
        for p in feed_pushes(r, k):
            assert s in (2, 3, 4), (s, p)
        if r.want_done() == 20 and r.st() == 4 and r.u32(RC0 + 4) == A.POOL_CAP and ready(r):
            break
    assert [s for s in seen if s not in (2, 3, 4)], seen[:20]          # the reset was seen inside the cycle
    settle_feed(r)
    assert (0, "clear", 0) in feed_pushes(r, n0)
    assert flag(r, 0, 3) == 1 and slot(r, 0, 3) == dsp_words(d)


def test_dsp0_refusals_feed_off_dsp0_only():
    """DSP 0: a capacity word not 0x400000 (reason 1), an entry above POOL_CAP at the cap (2) or later (3): DSP 0's feed
    off, nothing sent to it, its capacity unchanged; AFB on and DSP 1 fed. 0 = wait; its mutex busy: no stall."""
    for case in ("value", "foreign", "entry", "late"):
        kw = dict(cap0=0x300000) if case == "value" else dict(cap0=A.POOL_CAP) if case == "foreign" else \
            dict(entries0=[(0, 0x1000), (A.POOL_CAP - 0x10, 0x11)]) if case == "entry" else {}
        r = lrig(**kw)
        r.init()
        put_lite(r, 8, 8)
        r.mu.mem_write(APP_STARTED, b"\x01")
        if case == "late":
            assert run_checked(r, lambda r: ready(r) and r.settled())
            r.set_entries([(k * 0xC00, 0xC00) for k in range(300)] + [(A.POOL_CAP - 4, 8)], rec=RC0)
        assert run_checked(r, lambda r: ldsp(r) & 3 == 2 and handled(r, 0) and r.settled() and (ldsp(r) >> 8) & 7 == 4,
                           900), (case, hex(ldsp(r)))
        assert ldsp(r) >> 4 & 15 == {"value": 1, "foreign": 1, "entry": 2, "late": 3}[case]
        assert r.u32(RC0 + 4) == {"value": 0x300000, "foreign": A.POOL_CAP, "entry": A.CAP_FULL, "late": A.POOL_CAP}[case]
        r.sb_w(OFF["TREADY"], 1)
        dirty(r, (8,))
        n0 = len(r.pushes)
        tick_checked(r, 30)
        assert feed_pushes(r, n0) == [(1, "data", 8), (1, "on", 8)], (case, feed_pushes(r, n0))
        assert r.sb(0x28) == 1 and r.cap() == A.POOL_CAP
    r = lrig(cap0=0)                                           # 0: wait; then the mutex busy: AFB goes on
    r.init()
    r.mu.mem_write(APP_STARTED, b"\x01")
    r.busy.add(RC0 + 0x5014)
    assert run_checked(r, lambda r: r.settled() and (ldsp(r) >> 8) & 7 == 4)
    r.w32(RC0 + 4, A.CAP_FULL)
    tick_checked(r, 10)
    assert ldsp(r) & 3 == 0 and r.u32(RC0 + 4) == A.CAP_FULL
    r.busy.discard(RC0 + 0x5014)
    assert run_checked(r, lambda r: ready(r))
    assert [e for e in r.log if e[0] == "capw0"][-1][3] is True


def dsp1b(r):
    return ldsp(r) >> 8 & 0xFF


def started(**kw):
    r = lrig(**kw)
    r.init()
    r.mu.mem_write(APP_STARTED, b"\x01")
    return r


def test_dsp1_entry_above_pool_feed_only():
    """Item-8 split. A DSP 1 entry ending between POOL_CAP and 0x3FCB00 at the cap: DSP 1 capped at 0x3FCB00 (the Full store's
    cap), AFB on and the Full pushed, DSP 1's feed off (reason 2), DSP 0 fed. Later entries are bound by 0x3FCB00 (Full store:
    one above it: AFB off, reason 10); a reset re-caps at 0x3FCB00. An entry above 0x3FCB00 at the cap: AFB off
    (reason 2) as the Full store, DSP 1's feed off, DSP 0 still capped, cleared and fed."""
    ents = TA.Rig.a2_entries()
    mid = ents + [(0x2874AF, A.POOL_CAP - 0x2874AF + 1)]
    r = started(entries=mid)
    assert run_checked(r, lambda r: r.settled() and r.want_done() == expected_want(r) and ldsp(r) & 7 == 5), \
        (r.st(), r.sb(0x28), r.sb(0x2C), hex(ldsp(r)))
    assert r.cap() == A.RESERVE_OFFSET and dsp1b(r) & 0xF3 == 0x22
    assert full_pushes(r)[0]["hdr"] == (A.KEY, A.RESERVE_OFFSET, A.TABLE_WORDS)
    assert run_checked(r, lambda r: handled(r, 1), 900)          # the off pass: the table under stock, every top zeroed
    assert [p for p in feed_pushes(r) if p[0] == 1] == [(1, "zero", 1)] + [(1, "top", n) for n in range(1, 129)]
    assert not ldsp(r) >> 24 & 1
    r.sb_w(OFF["TREADY"], 1)
    d = put_lite(r, 4, 4)
    dirty(r, (4,))
    n0 = len(r.pushes)
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "data", 4), (0, "on", 4)] and slot(r, 0, 4) == dsp_words(d)
    r.set_entries(mid + [(A.POOL_CAP + 1, 0x100)])          # between the two: The Full store's bound, fine
    tick_checked(r, 20)
    assert r.sb(0x28) == 1 and r.cap() == A.RESERVE_OFFSET
    r.set_entries(ents)                                     # a reset, every entry low now: 0x3FCB00 again
    for busy in (False, True):                              # (busy: the re-cap a tick after the reset is seen)
        if busy:
            r.busy.add(RC_DSP1 + 0x5014)
        r.w32(RC_DSP1 + 4, A.CAP_FULL)
        tick_checked(r, 3)
        r.busy.discard(RC_DSP1 + 0x5014)
        assert run_checked(r, lambda r: r.cap() != A.CAP_FULL and r.settled())
        tick_checked(r, 10)
        assert r.cap() == A.RESERVE_OFFSET and r.sb(0x28) == 1 and dsp1b(r) & 0xF3 == 0x22, (busy, hex(r.cap()))
    r.set_entries(ents + [(0x2874AF, A.RESERVE_OFFSET - 0x2874AF + 1)])
    assert run_checked(r, lambda r: r.sb(0x28) == 2) and r.sb(0x2C) == 10
    assert dsp1b(r) & 0xF3 == 0x22                          # the first reason kept
    r = started(entries=ents + [(0x2874AF, A.RESERVE_OFFSET - 0x2874AF + 1)])
    assert run_checked(r, lambda r: r.sb(0x28) == 2 and ldsp(r) & 7 == 5 and handled(r, 1), 900), (r.sb(0x28), hex(ldsp(r)))
    assert r.sb(0x2C) == 2 and r.cap() == A.CAP_FULL and dsp1b(r) & 3 == 2 and not full_pushes(r)
    r.sb_w(OFF["TREADY"], 1)
    put_lite(r, 4, 4)
    dirty(r, (4,))
    n0 = len(r.pushes)
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "data", 4), (0, "on", 4)]


def test_afb_off_keeps_dsp0_feed():
    """AFB off does not stop DSP 0's feed. At boot (DSP 1's capacity word not 0x400000: AFB reason 1): DSP 0 capped,
    cleared and fed, DSP 1's feed off (reason 1); in OFF a DSP 0 reset is re-capped, cleared and re-fed. Later (a DSP 1
    entry above POOL_CAP: AFB reason 10): DSP 1's feed off (reason 3), DSP 0 fed."""
    r = started(cap=0x300000)
    assert run_checked(r, lambda r: r.sb(0x28) == 2 and ldsp(r) & 7 == 5 and handled(r, 1), 900), (r.sb(0x28), hex(ldsp(r)))
    assert r.sb(0x2C) == 1 and dsp1b(r) & 0xF3 == 0x12 and r.u32(RC0 + 4) == A.POOL_CAP
    r.sb_w(OFF["TREADY"], 1)
    d = put_lite(r, 4, 4)
    dirty(r, (4,))
    n0 = len(r.pushes)
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "data", 4), (0, "on", 4)]
    n1 = len(r.pushes)
    r.w32(RC0 + 4, A.CAP_FULL)
    r.pool[0].clear()
    assert run_checked(r, lambda r: r.u32(RC0 + 4) == A.POOL_CAP and ldsp(r) & 7 == 5)
    settle_feed(r)
    assert feed_pushes(r, n1) == [(0, "clear", 0), (0, "data", 4), (0, "on", 4)] and slot(r, 0, 4) == dsp_words(d)
    r = booted()
    put_lite(r, 4, 4)
    dirty(r, (4,))
    settle_feed(r)
    r.set_entries(TA.Rig.a2_entries() + [(0x2874AF, A.POOL_CAP - 0x2874AF + 1)])
    assert run_checked(r, lambda r: r.sb(0x28) == 2 and dsp1b(r) & 8) and r.sb(0x2C) == 10
    assert dsp1b(r) & 0xFB == 0x3A, hex(ldsp(r))
    put_lite(r, 5, 5)
    dirty(r, (5,))
    n0 = len(r.pushes)
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "data", 5), (0, "on", 5)]


def top(s):
    """Slot s's top word (the payload's word 0, 0.5, in DSP order): what the kernel's n_chk reads first."""
    return A.POOL_DATA + s * A.SLOT_WORDS + A.SLOT_WORDS - 1


def covered(ents, lo, n=1):
    return any(o < lo + n and o + z > lo for o, z in ents)


def handled(r, d):
    return ldsp(r) >> 8 * d & 8


def invalidated(r, d, ents):
    """DSP d's guards: every flag-table word and every slot top zero or under a stock entry: nothing left there passes
    n_chk."""
    bad = [s for s in range(128) if r.pool[d].get(top(s), 0) and not covered(ents, top(s))]
    bad += [A.POOL_CAP + i for i in range(128) if r.pool[d].get(A.POOL_CAP + i, 0) and not covered(ents, A.POOL_CAP + i)]
    return not bad


def seed(r, d, n, s_):
    """A warm boot's leftover: Lite n's slot and flag 1 in DSP d's pool."""
    for j, w in enumerate(dsp_words(pay(s_))):
        r.pool[d][A.POOL_DATA + (n - 1) * A.SLOT_WORDS + j] = w
    r.pool[d][A.POOL_CAP + n - 1] = 1


def test_feed_off_drops_flags():
    """A DSP whose feed goes off after 4 failed sends: the flag table zeroed and every slot top (LMIR emptied, bit 3
    + 8 d handled); the other DSP keeps its copy and gets the REPLACE."""
    r = booted()
    put_lite(r, 6, 6)
    dirty(r, (6,))
    settle_feed(r)
    d = put_lite(r, 6, 60)
    dirty(r, (6,))
    r.msg_result = [-5] * 4
    n0 = len(r.pushes)
    assert run_checked(r, lambda r: handled(r, 0), 900)
    settle_feed(r)
    seq = [p for p in feed_pushes(r, n0) if p[0] == 0]
    assert seq == [(0, "off", 6)] * 4 + [(0, "clear", 0)] + [(0, "top", n) for n in range(1, 129)], seq[:6]
    assert flag(r, 0, 6) == 0 and not bits(r, "LMIR0") and invalidated(r, 0, [])
    assert ldsp(r) & 0xFB == 0x4A and not ldsp(r) >> 16 & 1, hex(ldsp(r))
    assert flag(r, 1, 6) == 1 and slot(r, 1, 6) == dsp_words(d)


def test_off_invalidates_every_slot():
    """S1: whenever a DSP's feed goes off, every run of its flag table and every slot top that
    no stock entry covers are zeroed, each send under the record's mutex held from the coverage scan;
    a warm boot's leftover and a slot partly under stock both fail n_chk then. DSP 1 feed-only at boot, DSP 0 refused at
    boot (reason 2), DSP 0 late (3), DSP 1 late (AFB reason 10); the other DSP's pool untouched."""
    ents1 = TA.Rig.a2_entries()
    low0 = [(k * 0xC00, 0xC00) for k in range(300)]
    cases = (("dsp1 feed-only", 1, dict(entries=ents1 + [(0x2874AF, A.POOL_CAP - 0x2874AF + 1)]), None),
             ("dsp0 refused", 0, dict(entries0=low0 + [(A.POOL_CAP - 0x10, 0x11)]), None),
             ("dsp0 late", 0, {}, low0 + [(A.POOL_CAP - 4, 4 + 128 + 0x400)]),
             ("dsp0 inside the table", 0, {}, low0 + [(A.POOL_CAP + 0x40, 0x10)]),
             ("dsp1 late", 1, {}, ents1 + [(0x2874AF, A.POOL_DATA + 0x900 - 0x2874AF)]))
    for name, e, kw, late in cases:
        r = lrig(**kw)
        r.init()
        if late is None:
            seed(r, e, 3, 333)
        r.mu.mem_write(APP_STARTED, b"\x01")
        assert run_checked(r, lambda r: ldsp(r) >> 8 * (1 - e) & 7 == (5 if e else 4) or ready(r)), (name, hex(ldsp(r)))
        r.sb_w(OFF["TREADY"], 1)
        put_lite(r, 3, 3)
        put_lite(r, 5, 5)
        dirty(r, (3, 5))
        if late is not None:
            settle_feed(r)
            assert mirrored(r, (3, 5)) == {3, 5}
            r.set_entries(late, rec=RC0 if e == 0 else RC_DSP1)
        n0 = len(r.pushes)
        assert run_checked(r, lambda r: handled(r, e), 900), (name, hex(ldsp(r)))
        ents = late if late is not None else kw.get("entries0" if e == 0 else "entries")
        assert invalidated(r, e, ents), name
        sends = [p for p in r.pushes[n0:] if p["dsp"] == e and not (e == 1 and p["hdr"][1] == A.RESERVE_OFFSET)]
        assert sends and all(p["rcheld"] for p in sends), name
        assert not [p["hdr"] for p in sends if covered(ents, p["hdr"][1], p["hdr"][2])], name   # never over stock
        assert {k for d_, k, _ in feed_pushes(r, n0) if d_ == e} <= {"clear", "zero", "off", "top"}, name
        assert slot(r, e, 3)[-1] in (0, None) or covered(ents, top(2)), name
        o = 1 - e
        if late is not None:
            assert flag(r, o, 3) == 1 and flag(r, o, 5) == 1 and slot(r, o, 5) == dsp_words(pay(5)), name
        assert not ldsp(r) >> (16 + 8 * e) & 1 and not bits(r, f"LMIR{e}"), name
        if late is None:
            assert flag(r, e, 3) in (0, None) or covered(ents, A.POOL_CAP + 2), name   # the warm boot's flag


def test_drop_retry_bounded():
    """A send of the off pass that fails is retried, MAX_TRIES in a row, before 'flags left' (bit 16 + 8 d) ends the
    pass; 3 failures then a success: the pass goes on. The DSP's first off reason is kept (3 failed step sends before
    the off, then 4 failed drop sends)."""
    low0 = [(k * 0xC00, 0xC00) for k in range(300)]
    for fails, left in (([-5] * 3, False), ([-5] * 4, True), ([-5, -5, -5, 0, -5], False)):
        r = booted()
        put_lite(r, 7, 7)
        dirty(r, (7,))
        settle_feed(r)
        r.set_entries(low0 + [(A.POOL_CAP + 0x1000, 0x10)], rec=RC0)
        r.msg_result = list(fails)
        assert run_checked(r, lambda r: handled(r, 0), 900)
        assert bool(ldsp(r) >> 16 & 1) == left and ldsp(r) >> 4 & 15 == 3, (fails, hex(ldsp(r)))
        assert (flag(r, 0, 7) == 1) == left and (bits(r, "LMIR0") == ({7} if left else set())), fails
        if not left:
            assert invalidated(r, 0, low0)
    r = booted()
    put_lite(r, 7, 7)
    dirty(r, (7,))
    settle_feed(r)
    put_lite(r, 7, 70)
    dirty(r, (7,))
    r.msg_result = [-5] * 3
    assert run_checked(r, lambda r: r.sb(OFF["LFAIL"]) == 3)
    r.set_entries(low0 + [(A.POOL_CAP + 0x1000, 0x10)], rec=RC0)
    r.msg_result = [-5] * 4
    assert run_checked(r, lambda r: handled(r, 0))
    assert ldsp(r) & 0xFB == 0x3A and ldsp(r) >> 16 & 1 and bits(r, "LMIR0") == {7} and r.sb(OFF["LFAIL"]) == 7, \
        hex(ldsp(r))


def test_off_pass_rearmed_on_reset():
    """S2: an off pass that gave up (MAX_TRIES failed sends, bit 16 + 8 d) is not retried
    tick after tick (no send to that DSP, the other DSP fed), but a cache reset seen on that DSP re-arms it once: with
    a stock entry now ending inside a mirrored slot's body, that slot's top and flag are zeroed (S1 case 2).
    DSP 1 (the reset seen by AFB, re-capped at 0x3FCB00) and DSP 0 (its capacity word rewritten while off)."""
    low0 = [(k * 0xC00, 0xC00) for k in range(300)]
    for e in (1, 0):
        r = booted()
        put_lite(r, 7, 7)
        dirty(r, (7,))
        settle_feed(r)
        assert mirrored(r, (7,)) == {7}
        put_lite(r, 4, 4)
        dirty(r, (4,))
        r.msg_result = ([0, 0] if e else []) + [-5] * 8
        assert run_checked(r, lambda r: handled(r, e), 900), (e, hex(ldsp(r)))
        assert ldsp(r) >> (16 + 8 * e) & 1 and flag(r, e, 7) == 1, (e, hex(ldsp(r)))
        n0 = len(r.pushes)
        put_lite(r, 9, 9)
        dirty(r, (9,))
        tick_checked(r, 60)                                 # given up: no retry, the other DSP fed
        assert not [p for p in feed_pushes(r, n0) if p[0] == e] and 9 in bits(r, f"LMIR{1 - e}"), e
        rec = RC_DSP1 if e else RC0
        base = TA.Rig.a2_entries() if e else low0
        end = base[-1][0] + base[-1][1]
        ents = base + [(end, A.POOL_DATA + 6 * A.SLOT_WORDS + 0x400 - end)]   # ends inside slot 7's body
        r.set_entries(ents, rec=rec)
        r.w32(rec + 4, A.CAP_FULL)
        tick_checked(r, 2)
        assert not handled(r, e), (e, hex(ldsp(r)))           # re-armed
        assert run_checked(r, lambda r: handled(r, e), 900), (e, hex(ldsp(r)))
        assert not covered(ents, top(6)) and invalidated(r, e, ents), (e, hex(ldsp(r)))
        assert r.pool[e].get(top(6), 0) == 0 and not ldsp(r) >> (16 + 8 * e) & 1, (e, hex(ldsp(r)))
        if e:
            assert r.cap() == A.RESERVE_OFFSET and r.sb(0x28) == 1
        else:
            assert r.u32(RC0 + 4) == A.CAP_FULL and ldsp(r) & 3 == 2


def test_off_pass_rearmed_on_reset_afb_off():
    """S3: AFB off with DSP 1's word left capped (reason 8: a DSP 1 outage while a Full is
    wanted, four push cycles failed; reason 10: a later entry), DSP 1's off pass given up on failed sends. A cache
    reset in OFF (the word rewritten) re-arms it once (D_C1CAP): the slot whose body stock now covers loses its top
    word and flag. No retry between resets."""
    for how in ("push", "late"):
        r = booted()
        put_lite(r, 7, 7)
        dirty(r, (7,))
        settle_feed(r)
        assert mirrored(r, (7,)) == {7}
        ents = TA.Rig.a2_entries()
        if how == "push":
            r.msg_result = [-4] * 8                       # 4 push cycles, then the pass's 4 sends
            r.store[20] = TA.capture_raw()
            r.sb_w(0x0C, 20)
            reason = 8
        else:
            r.msg_result = [-5] * 4
            r.set_entries(ents + [(0x2874AF, A.POOL_CAP - 0x2874AF + 1)])
            reason = 10
        assert run_checked(r, lambda r: r.sb(0x28) == 2 and handled(r, 1), 1500), (how, hex(ldsp(r)))
        assert r.sb(0x2C) == reason and ldsp(r) >> 24 & 1 and flag(r, 1, 7) == 1, (how, r.sb(0x2C), hex(ldsp(r)))
        assert r.cap() != A.CAP_FULL, how                  # the word stays capped in OFF
        n0 = len(r.pushes)
        tick_checked(r, 60)
        assert not [p for p in feed_pushes(r, n0) if p[0] == 1], how       # given up: no retry
        end = ents[-1][0] + ents[-1][1]
        e2 = ents + [(end, A.POOL_DATA + 6 * A.SLOT_WORDS + 0x400 - end)]   # ends inside slot 7's body
        r.set_entries(e2)
        r.w32(RC_DSP1 + 4, A.CAP_FULL)                         # a reset in OFF
        tick_checked(r, 2)
        assert not handled(r, 1), (how, hex(ldsp(r)))      # re-armed
        assert run_checked(r, lambda r: handled(r, 1), 900), (how, hex(ldsp(r)))
        assert not covered(e2, top(6)) and invalidated(r, 1, e2), (how, hex(ldsp(r)))
        assert r.pool[1].get(top(6), 0) == 0 and not ldsp(r) >> 24 & 1 and r.sb(0x28) == 2, (how, hex(ldsp(r)))
        n0 = len(r.pushes)
        tick_checked(r, 30)
        assert not [p for p in feed_pushes(r, n0) if p[0] == 1], how       # once per reset


def test_off_pass_rearmed_on_valid_edge():
    """Sweep: a reset that leaves the capacity word as it was (DSP 0 refused at boot, reason 2: the word
    stays 0x400000) is seen by the record's valid byte falling and coming back (fd_recbits, LDSP bit 17 + 8 d): a
    given-up pass re-armed once; the slot whose body stock now covers loses its top word."""
    low0 = [(k * 0xC00, 0xC00) for k in range(300)]
    r = lrig(entries0=low0 + [(A.POOL_CAP - 0x10, 0x11)])
    r.init()
    seed(r, 0, 3, 333)
    r.msg_result = [0, 0] + [-5] * 4                      # DSP 1's CLEAR, AFB's push, then DSP 0's pass fails 4 times
    r.mu.mem_write(APP_STARTED, b"\x01")
    assert run_checked(r, lambda r: handled(r, 0), 900), hex(ldsp(r))
    assert ldsp(r) & 0x10000 and ldsp(r) & 0xF3 == 0x22 and r.pool[0].get(top(2), 0), hex(ldsp(r))
    r.mu.mem_write(RC0 + 0x5010, b"\x00")                # the reset: the record not valid first
    tick_checked(r, 3)
    assert ldsp(r) & 0x20000 and handled(r, 0), hex(ldsp(r))   # not usable: nothing re-armed yet
    end = low0[-1][0] + low0[-1][1]
    e2 = low0 + [(end, A.POOL_DATA + 2 * A.SLOT_WORDS + 0x400 - end)]    # ends inside slot 3's body
    r.set_entries(e2, rec=RC0)
    r.mu.mem_write(RC0 + 0x5010, b"\x01")
    assert r.u32(RC0 + 4) == A.CAP_FULL
    tick_checked(r, 2)
    assert not handled(r, 0), hex(ldsp(r))                  # re-armed
    assert run_checked(r, lambda r: handled(r, 0), 900), hex(ldsp(r))
    assert not covered(e2, top(2)) and invalidated(r, 0, e2) and r.pool[0].get(top(2), 0) == 0, hex(ldsp(r))
    assert not ldsp(r) & 0x30000, hex(ldsp(r))


def test_recap_after_reset_feed_off():
    """M2: DSP 1 capped at POOL_CAP whose feed went off (4 failed sends): a cache reset re-caps it at 0x3FCB00, whether
    the re-cap runs in the tick the reset is seen or a later one (the mutex busy)."""
    for busy in (False, True):
        r = booted()
        put_lite(r, 4, 4)
        dirty(r, (4,))
        r.msg_result = [0, 0, -5, -5, -5, -5]
        assert run_checked(r, lambda r: handled(r, 1), 900)
        assert dsp1b(r) & 0xF3 == 0x42 and r.cap() == A.POOL_CAP, hex(ldsp(r))
        assert not ldsp(r) >> 24 & 1                        # the pass finished clean
        if busy:
            r.busy.add(RC_DSP1 + 0x5014)
        n0 = len(r.pushes)
        r.w32(RC_DSP1 + 4, A.CAP_FULL)
        tick_checked(r, 3)
        r.busy.discard(RC_DSP1 + 0x5014)
        assert run_checked(r, lambda r: r.cap() != A.CAP_FULL and r.settled())
        assert r.cap() == A.RESERVE_OFFSET and r.sb(0x28) == 1, (busy, hex(r.cap()))
        tick_checked(r, 20)
        assert not [p for p in feed_pushes(r, n0) if p[0] == 1] and handled(r, 1)   # a clean pass is not re-run


def test_unusable_record_no_stall():
    """A DSP whose record is not usable (valid byte 0, or no ctx) is not ready: the other DSP gets every number, no
    card read is repeated for it; once usable again it gets them."""
    for e, how in ((0, "valid"), (1, "valid"), (0, "ctx")):
        r = booted()
        rec = RC0 if e == 0 else RC_DSP1
        ctx = r.u32(rec)
        if how == "valid":
            r.mu.mem_write(rec + 0x5010, b"\x00")
        else:
            r.w32(rec, 0)
        ds = {n: put_lite(r, n, n) for n in (5, 6)}
        dirty(r, (5, 6))
        n0 = len(r.pushes)
        assert run_checked(r, lambda r: {5, 6} <= bits(r, f"LMIR{1 - e}")), (e, how, feed_pushes(r, n0))
        tick_checked(r, 30)
        assert not [p for p in feed_pushes(r, n0) if p[0] == e] and len(r.events("lite_read")) == 2, (e, how)
        assert ldsp(r) >> (17 + 8 * e) & 1 and not ldsp(r) >> (17 + 8 * (1 - e)) & 1, (e, how, hex(ldsp(r)))
        if how == "valid":
            r.mu.mem_write(rec + 0x5010, b"\x01")
        else:
            r.w32(rec, ctx)
        settle_feed(r)
        for n in (5, 6):
            assert flag(r, e, n) == 1 and slot(r, e, n) == dsp_words(ds[n]), (e, how, n)
        assert not ldsp(r) >> 17 & 1 and not ldsp(r) >> 25 & 1


def test_release_no_full_feeds():
    """A release (C_SELM 1): a due Model poll that reads nothing (no Full on path 1) does not take the tick, so a preset
    with only Lite blocks gets its store Lites on both DSPs; with a Full on path 1 the poll's read ticks stay
    store_idle(1) only (no feed send in them)."""
    r = booted(release=True)
    r.set_record(0, -1)                                     # the Full gone from path 1
    d = put_lite(r, 3, 3)
    dirty(r, (3,))
    settle_feed(r, 400)
    assert mirrored(r, (3,)) == {3} and slot(r, 1, 3) == dsp_words(d), (hex(r.sb(OFF["LSTEP"])), feed_pushes(r))
    r = booted(release=True)
    since = len(r.log)
    put_lite(r, 5, 5)
    dirty(r, (5,))
    settle_feed(r, 400)
    assert mirrored(r, (5,)) == {5}
    polls = {e[1] for e in r.log[since:] if e[0] == "afbgetm" and e[2] == TA.POS1}
    assert polls and not [e for e in r.log[since:] if e[0] in ("msg", "msg0") and e[-1] in polls]


def test_failed_sends():
    """Sends to DSP 0 failing: LFAIL counts, the step retries; the 4th in a row turns DSP 0's feed off (reason 4); LMIR
    is set only after a flag on that returned >= 0; DSP 1 still fed."""
    r = booted()
    put_lite(r, 6, 6)
    dirty(r, (6,))
    r.msg_result = [-5, -5, -5, -5]
    settle_feed(r)
    assert r.sb(OFF["LFAIL"]) == 4 and ldsp(r) & 3 == 2 and ldsp(r) >> 4 & 15 == 4
    assert 6 not in bits(r, "LMIR0") and 6 in bits(r, "LMIR1") and flag(r, 0, 6) == 0
    r = booted()                                            # 3 failures, a success, 3 failures: never 4 in a row
    put_lite(r, 6, 6)
    dirty(r, (6,))
    r.msg_result = [-5, -5, -5, 0, -5, -5, -5]
    settle_feed(r)
    assert r.sb(OFF["LFAIL"]) == 6 and ldsp(r) & 3 == 1 and mirrored(r, (6,)) == {6}
    r = booted()
    put_lite(r, 6, 6)
    dirty(r, (6,))
    assert run_checked(r, lambda r: feed_pushes(r)[-1:] == [(0, "data", 6)])
    r.msg_result = [-5]                                       # the flag on fails once: retried, LMIR only after it
    tick_checked(r)
    assert 6 not in bits(r, "LMIR0") and r.sb(OFF["LFAIL"]) == 1
    settle_feed(r)
    assert mirrored(r, (6,)) == {6} and ldsp(r) & 3 == 1


def test_inert_without_store_read_lite():
    """No SB_FN_LITE (or no store state block): no DSP 0 cap, no CLEAR, no send of the feed; DSP 1's cap POOL_CAP."""
    for clear in ("FN_LITE", "MAGIC"):
        r = lrig()
        r.init()
        r.sb_w(OFF[clear], 0)
        put_lite(r, 3, 3)
        dirty(r, (3,))
        r.sb_w(OFF["TREADY"], 1)
        r.mu.mem_write(APP_STARTED, b"\x01")
        assert run_checked(r, lambda r: r.settled())
        tick_checked(r, 30)
        assert r.cap() == A.POOL_CAP and r.u32(RC0 + 4) == A.CAP_FULL and not r.events("capw0")
        assert feed_pushes(r) == [] and not r.events("lite_read") and ldsp(r) == 0


def stage(r, d, kind=2, staged=None):
    r.mu.mem_write(NS.STAGING, d)
    r.sb_w(OFF["STAGED"], len(d) if staged is None else staged)
    r.w32(NS.REGION["SESS"][0] + NS.SESS["S_KIND"], kind)


def request(r, n, mask, action):
    r.sb_w(OFF["LREQ"], n | mask << 8 | action << 12 | 1 << 31)


def done(r):
    return r.sb(OFF["LREQ"]) >> 31 == 0 and r.sb(OFF["LRES"]) >> 31 == 1


def test_pool_request():
    """LREQ: action 0 the staging (a complete Lite / Pedal) reversed into each asked DSP's slot: flag off, data, flag on;
    action 1 the flag off; action 2 the cap states only; no Lite staged: refused (2); IR mutex A busy: COPY waits; LRES
    per DSP: cap state, result, pushes; LREQ's bit 31 cleared at the end."""
    r = booted()
    d = pay(77)
    stage(r, d)
    r.busy.add(NS.IR_MUTEX_A)
    request(r, 12, 3, 0)
    tick_checked(r, 5)
    assert not done(r) and feed_pushes(r)[-1][1] == "clear"
    r.busy.discard(NS.IR_MUTEX_A)
    n0 = len(r.pushes)
    assert run_checked(r, done)
    assert feed_pushes(r, n0) == [(0, "off", 12), (0, "data", 12), (0, "on", 12), (1, "off", 12), (1, "data", 12),
                                  (1, "on", 12)]
    assert r.sb(OFF["LRES"]) == 1 << 31 | 0x35 << 8 | 0x35 and r.sb(OFF["LSTEP"]) == 0
    assert slot(r, 0, 12) == slot(r, 1, 12) == dsp_words(d) and mirrored(r, (12,)) == {12}
    request(r, 14, 3, 1)                                    # a send failing: that DSP's result 3, the other's done
    r.msg_result = [-5]
    assert run_checked(r, done)
    assert r.sb(OFF["LRES"]) == 1 << 31 | 0x15 << 8 | 0x0D, hex(r.sb(OFF["LRES"]))
    n0 = len(r.pushes)
    request(r, 12, 1, 1)
    assert run_checked(r, done)
    assert feed_pushes(r, n0) == [(0, "off", 12)] and r.sb(OFF["LRES"]) == 1 << 31 | 0x15
    assert 12 not in bits(r, "LMIR0") and 12 in bits(r, "LMIR1")
    n0 = len(r.pushes)
    request(r, 1, 3, 2)
    tick_checked(r)
    assert done(r) and r.sb(OFF["LRES"]) == 1 << 31 | 0x05 << 8 | 0x05 and len(r.pushes) == n0
    for staged, kind in ((0, 2), (8192, 1), (48428, 1)):
        stage(r, d, kind=kind, staged=staged)
        request(r, 12, 2, 0)
        assert run_checked(r, done)
        assert len(r.pushes) == n0 and r.sb(OFF["LRES"]) == 1 << 31 | 0x09 << 8
    stage(r, d, kind=3)
    r.busy.add(RC0 + 0x5014)
    r.w32(RC0 + 4, A.CAP_FULL)                                # DSP 0 not ready (its reset, the re-cap held off)
    request(r, 13, 3, 0)
    assert run_checked(r, done)
    assert r.sb(OFF["LRES"]) == 1 << 31 | 0x35 << 8 | 0x08, hex(r.sb(OFF["LRES"]))
    assert slot(r, 1, 13) == dsp_words(d) and 13 not in bits(r, "LMIR0")
    r.busy.discard(RC0 + 0x5014)
    assert run_checked(r, ready)


def test_request_waits_for_step():
    """A request while a number's step runs waits for its end (the step is never interleaved)."""
    r = booted()
    put_lite(r, 9, 9)
    dirty(r, (9,))
    assert run_checked(r, lambda r: r.events("lite_read"))
    stage(r, pay(3))
    request(r, 10, 3, 0)
    n0 = len(r.pushes)
    assert run_checked(r, done)
    assert [x[2] for x in feed_pushes(r, n0)] == [9] * 4 + [10] * 6


def test_full_unchanged_by_lite_variant():
    """The Full's pushes with the lite variant equal the Full store's (SEL 0, then a stored capture, a flip, GEN), DSP 1's cap
    aside."""
    out = []
    for lite in (False, True):
        r = Rig(lite=lite) if not lite else lrig()
        r.init()
        r.mu.mem_write(APP_STARTED, b"\x01")
        assert r.run_until(lambda r: r.settled())
        r.store[33] = TA.random_raw(3)
        r.sb_w(0x0C, 33)
        assert r.run_until(lambda r: r.want_done() == 33 and r.st() == 4)
        r.sb_w(0x18, 1)
        r.sb_w(0x4C, 1)
        assert r.run_until(lambda r: r.sb(0x18) == 0 and r.st() == 4)
        out.append([(p["hdr"], p["data"], p["token"]) for p in full_pushes(r)])
        assert r.cap() == (A.POOL_CAP if lite else A.RESERVE_OFFSET)
    assert out[0] == out[1] and len(out[0]) == 3


# ------------------------------------------------------------------------------------------------ the joint machine
def joint(card=None, env=None, arm_first=False):
    """The feed over the real store modules, run until settled with every name read (arm_first: the host arms the gate
    before the boot's first tick, so nothing of the version region is read yet: the names come from file n alone)."""
    import test_store_emmc as TS
    import test_store_cmd as TC
    env = env or dict(TC.DEBUG_ENV, NAM_STORE_LITE="1")
    fl, _ = TA.joint_floor(card=card if card is not None else TS.store_card(), env=env)
    assert fl.lite
    end = TA.afb_base() + len(A.load(True)[0])
    assert end <= TS.CMD_VA or TA.afb_base() >= TS.EMMC_VA + 0x2000, "AFB overlaps the store modules"
    r = lrig(floor=fl)
    r.init()
    r.mu.mem_write(APP_STARTED, b"\x01")
    if arm_first:
        assert fl.arm() == ("ok", {14: 1})
        assert run_checked(r, lambda r: r.settled() and ready(r)), (r.st(), hex(ldsp(r)))
        return fl, r
    assert run_checked(r, lambda r: r.settled() and ready(r) and r.sb(OFF["TREADY"]) == 1), \
        (r.st(), hex(ldsp(r)), r.sb(OFF["TREADY"]))
    return fl, r


def test_joint_commit_replace_delete():
    """Through the real store: a Lite COMMITted at 5 (LDIRTY, the name cache) is fed with the real store_read_lite into
    both pools; a REPLACE: flag off / data / flag on per DSP; a DELETE: flags off. SEL = 5: GEN moves with the Lite's
    COMMIT (gen_if_sel), so AFB reads 5 once more (-61, a Lite: the blank table pushed): expected, harmless."""
    import test_store_lite as TL
    fl, r = joint()
    assert fl.op({1: 9, 11: 5})[0] == "ok"
    assert run_checked(r, lambda r: r.want_done() == 5 and r.st() == 4)
    f0, g0 = len(full_pushes(r)), fl.sb("GEN")
    d = TL.lpay(1)
    assert TL.lupload(fl, d, idx=5, cid=TL.lite_cid(1))[0] == "ok"
    assert fl.sb("GEN") == g0 + 1 and 5 in bits(r, "LDIRTY")
    settle_feed(r)
    assert mirrored(r, (5,)) == {5} and slot(r, 0, 5) == slot(r, 1, 5) == dsp_words(d)
    assert len(full_pushes(r)) == f0 + 1 and r.sb(0x2C) == 0x100 + 61
    n0 = len(r.pushes)
    d2 = TL.lpay(2)
    assert TL.lupload(fl, d2, idx=5, cid=TL.lite_cid(1), replace=True)[0] == "ok"
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "off", 5), (0, "data", 5), (0, "on", 5), (1, "off", 5), (1, "data", 5),
                                  (1, "on", 5)]
    assert slot(r, 1, 5) == dsp_words(d2)
    n0 = len(r.pushes)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 9: TL.lite_cid(1)})[0] == "ok"
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "off", 5), (1, "off", 5)] and not mirrored(r, (5,))


def test_joint_pool_op_no_card_write():
    """op 0x4C on the real store: BEGIN kind 2 + PUTs (no COMMIT), armed, POOL {11 n, 15 3, 3 0}: both pools hold the
    staging reversed, LRES done; not one card write from before the arm. Its refusals: -68 locked, -32 pending, -62 no
    Lite staged, -46 / -3 ranges; the Full store modules (release, debug) and the lite release (no debug): -3."""
    import test_store_lite as TL
    import test_store_cmd as TC
    fl, r = joint()
    w0 = len(fl.writes)
    d = TL.lpay(9)
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 2}) == ("err", -68)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 0}) == ("err", -62)
    p = {1: 2, 2: 9, 5: 2, 6: len(d), 7: TL.zlib.crc32(d), 8: b"L", 9: TL.lite_cid(1), 11: -1}
    assert fl.op(p)[0] == "ok" and fl.op({1: 3, 2: 9, 3: 0, 4: d[:NS.PUT_MAX]})[0] == "ok"
    assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 0x4C, 11: 9, 15: 3, 3: 0}) == ("err", -62)    # kind 2, incomplete
    assert fl.op({1: 5})[0] == "ok"                          # ABORT that staging
    assert TL.lupload(fl, d, commit=False)[0] == "ok" and fl.sb("STAGED") == 8192
    for bad, code in (({11: 0}, -46), ({11: 129}, -46), ({15: 0}, -3), ({15: 4}, -3), ({3: 3}, -3)):
        assert fl.op({**{1: 0x4C, 11: 9, 15: 3, 3: 0}, **bad}) == ("err", code), bad
    assert fl.arm() == ("ok", {14: 1})                        # (the -62 locked the gate again)
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 0}) == ("ok", {11: 9, 15: 3})
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 1}) == ("err", -32)
    assert run_checked(r, done)
    assert r.sb(OFF["LRES"]) == 1 << 31 | 0x35 << 8 | 0x35
    assert slot(r, 0, 9) == slot(r, 1, 9) == dsp_words(d) and flag(r, 0, 9) == flag(r, 1, 9) == 1
    assert len(fl.writes) == w0, fl.writes[w0:][:3]
    info = fl.op({1: 0})[1]
    assert info[36] == [A.POOL_CAP, A.POOL_CAP, 300 * 0xC00, 0x2874AF], info[36]
    assert info[37] == [r.sb(OFF[k]) for k in ("LCNT", "LFAIL", "LDSP", "LSTEP", "LREQ", "LRES", "WATCH")] and info[37][2] == 0x405
    assert len(info) == 35, sorted(info)                    # (39 / 40: the version region, #76 part 3)
    saved = fl.rd(RC0 + 4, 4), fl.rd(RC_DSP1 + 0x14, 8)           # INFO 36 reads the records now: DSP 0's own word, and
    fl.wr(RC0 + 4, struct.pack("<I", 0x123456))             # the highest end, not the last entry's
    fl.wr(RC_DSP1 + 0x14, struct.pack("<II", 0x300000, 0x1000))
    assert fl.op({1: 0})[1][36] == [0x123456, A.POOL_CAP, 300 * 0xC00, 0x301000]
    fl.wr(RC0 + 4, saved[0])
    fl.wr(RC_DSP1 + 0x14, saved[1])
    for env in (TC.RELEASE_ENV, TC.DEBUG_ENV):                # the Full store modules (release, debug): no pool op
        f2 = TC.booted(armed=True, env=env)
        assert f2.op({1: 0x4C, 11: 9, 15: 3, 3: 2}) == ("err", -3), env
        assert 36 not in f2.op({1: 0})[1] or env.get("NAM_STORE_LITE")
    f2 = TC.booted(armed=True, env=TC.LITE_RELEASE_ENV)       # the lite release: the lite module, no pool op
    assert f2.op({1: 0x4C, 11: 9, 15: 3, 3: 2}) == ("err", -3) and 36 in f2.op({1: 0})[1]


# ---------------------------------------------------------------------------------------------------- the feed host
# m4/nam_afb_host.bin (nam_afb.s assembled FULL 0, LITE 1: a store build without NAM Full; nam_afb.HOST_DOC) and its
# debug twin m4/nam_afb_host_debug.bin (HDBG), in the same rig: no lock call, no template, no Full push, no capture read.
NC_INIT = 0x20000101                        # build_host's word (afb_boot alone calls it: test_store_tick)
LOW0 = [(k * 0xC00, 0xC00) for k in range(300)]
AFB_WORDS = ("AFB_STATE", "AFB_REASON", "CAP", "TEMPLATE_OK", "HAVE", "PUSH_US", "PUSHES", "PUSH_FAILS")
VT_OFF = {"MASK": 0, "PMIR0": 0x80, "PMIR1": 0x100, "SCAN": 0x180, "TYPES": 0x190, "LSRC": 0x194, "TPOLL": 0x198}
LITE_IDS = {"A2": 380, "L16": 516, "L14": 572, "PEDAL": 768}


def vt(r, name, n=None):
    a = A.VT + VT_OFF[name]
    if n is None:
        return struct.unpack("<I", bytes(r.mu.mem_read(a, 4)))[0]
    return r.mu.mem_read(a + n - 1, 1)[0]


def block_id(path, k):
    """The preset's block id of path p's slot k (as the block icons and the DSP meter: 10 (2 p + k / 8) + k % 8 + 1)."""
    return 10 * (2 * path + k // 8) + k % 8 + 1


def put_blocks(r, dsp0=(), dsp1=()):
    """The preset's NAM blocks on each DSP's path (names of LITE_IDS), and a type read due."""
    r.pblocks = {block_id(p, k): LITE_IDS[name] for p, names in ((0, dsp0), (1, dsp1)) for k, name in enumerate(names)}


def test_joint_versions_per_dsp():
    """#76 part 3, the per-DSP rule through the real store (store_read_version): number 3 holds an A2 Lite (file n) and
    the Lite 16, Lite 14 and Pedal versions. One Lite type on a DSP: its pool gets, for every number, that very type's net
    or nothing, also beside a Pedal; several Lite types: the heaviest net they all play (the lightest type sets the limit);
    a Pedal alone: place 4; no NAM block: file n. A version DELETE rescans its number (LDIRTY) and the DSP's pool gives the
    number up. Every block descriptor read holds the core mutex (the rig asserts it); the
    core mutex busy: no type read. A number without versions (5, a Lite 16 file) is never sent again."""
    import test_store_lite as TL
    import test_store_versions as TV
    fl, r = joint()
    assert vt(r, "SCAN") == 0xFFFFFFFF
    settle_feed(r)
    assert vt(r, "SCAN") == 0, "the blank region: every mask read as 0 at once"
    a2 = TL.lpay(1)
    assert TL.lupload(fl, a2, idx=3, cid=TL.lite_cid(1))[0] == "ok"
    l16f = TL.lpay(5, TL.K2, 16)
    assert TL.lupload(fl, l16f, layer=16, idx=5, cid=TL.lite_cid(5), token=11)[0] == "ok"
    ver = {}
    for (kind, layer), place in TV.PLACE.items():
        if place in (2, 3, 4):
            assert TV.vupload(fl, 3, TV.AMP_A, kind, layer, seed=place)[0] == "ok", place
            ver[place] = TV.vdata(kind, layer, place)
    settle_feed(r)
    assert vt(r, "MASK", 3) == 0b11100 and vt(r, "MASK", 5) == 0
    assert slot(r, 0, 3) == slot(r, 1, 3) == dsp_words(a2), "no NAM block: file n on both DSPs"
    assert slot(r, 0, 5) == slot(r, 1, 5) == dsp_words(l16f)

    def expect(dsp0, dsp1, src0, src1):
        put_blocks(r, dsp0, dsp1)
        n0 = len(r.pushes)
        settle_feed(r)
        for _ in range(12):                                 # (a type read's ticks: then nothing more to feed)
            tick_checked(r)
        settle_feed(r)
        for d, src in ((0, src0), (1, src1)):
            want = a2 if src == 1 else ver[src - 1]
            assert vt(r, f"PMIR{d}", 3) == src and slot(r, d, 3) == dsp_words(want) and flag(r, d, 3) == 1, \
                (dsp0, dsp1, d, vt(r, f"PMIR{d}", 3), src)
        for d, types in ((0, dsp0), (1, dsp1)):             # (number 5: a Lite 16 alone)
            lites = set(types) - {"PEDAL"}
            assert flag(r, d, 5) == int(lites in (set(), {"L16"}) or len(lites) > 1), (types, d)
        return [p for p in feed_pushes(r, n0) if p[2] == 3]

    t0 = r.taken[TA.CORE_MUTEX]
    assert expect(("L16",), (), 3, 1) == [(0, "off", 3), (0, "data", 3), (0, "on", 3)]
    assert r.taken[TA.CORE_MUTEX] > t0 and vt(r, "TYPES") == 1 << 31 | 2
    expect(("L16",), ("L14",), 3, 4)
    expect(("A2", "L14"), ("PEDAL",), 4, 5)                 # the lightest type sets the limit; a Pedal alone: place 4
    expect(("A2",), ("A2", "L16"), 1, 3)                    # an A2 Lite alone plays file n (23 layers, the heaviest)
    expect(("PEDAL", "L16"), (), 3, 1)                      # a Pedal beside a Lite: the Lite's; no NAM block: file n
    expect(("L16",), ("PEDAL",), 3, 5)
    pushes = expect(("L16",), ("PEDAL",), 3, 5)
    assert pushes == [], "the same types: nothing sent"
    # a version deleted: its number rescanned, and nothing in its place
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 3, 17: 2, 9: TV.vcid(TL.K2, 16, 2)})[0] == "ok"
    settle_feed(r)
    assert vt(r, "MASK", 3) == 0b11000 and vt(r, "PMIR0", 3) == 0 and flag(r, 0, 3) == 0
    assert vt(r, "PMIR1", 3) == 5
    # the core mutex busy: no type read (TYPES kept), the feed goes on
    r.busy.add(TA.CORE_MUTEX)
    put_blocks(r, (), ())
    for _ in range(30):
        tick_checked(r)
    assert vt(r, "TYPES") == 1 << 31 | 2 | 8 << 8 and vt(r, "PMIR0", 3) == 0
    r.busy.discard(TA.CORE_MUTEX)
    expect((), (), 1, 1)                                    # no NAM block again: file n everywhere


def test_joint_versions_ready_before_the_block():
    """A number with versions only, an A2 Lite's among them: an A2 Lite put on an empty path, or in a Pedal's place, finds
    its net in the pool, so nothing is read or sent and it plays at once. A lighter block still gets its own version."""
    import test_store_lite as TL
    import test_store_versions as TV
    fl, r = joint()
    settle_feed(r)
    for n, kinds in ((8, ((TL.K2, 0), (TL.K2, 14))), (9, ((TL.K2, 0), (TL.K3, 0)))):
        for kind, layer in kinds:
            assert TV.vupload(fl, n, TV.AMP_A, kind, layer, seed=n)[0] == "ok", (n, kind, layer)

    def then(dsp0, n_src):
        put_blocks(r, dsp0)
        n0 = len(r.pushes)
        settle_feed(r)
        for _ in range(12):
            tick_checked(r)
        settle_feed(r)
        assert {n: vt(r, "PMIR0", n) for n in n_src} == n_src, dsp0
        return [p for p in feed_pushes(r, n0) if p[0] == 0]

    then((), {8: 2, 9: 2})
    assert then(("A2",), {8: 2, 9: 2}) == []
    assert then((), {8: 2, 9: 2}) == []
    assert {p[2] for p in then(("PEDAL",), {8: 2, 9: 5})} == {9}
    assert {p[2] for p in then(("A2",), {8: 2, 9: 2})} == {9}
    assert {p[2] for p in then(("L14",), {8: 4, 9: 0})} == {8, 9}


def test_joint_versions_pedal_file():
    """A number whose own file is a Pedal and that has an A2 Lite's version too: a Pedal block alone plays file n, an A2
    Lite its version, and with no block the A2 Lite's is ready."""
    import test_store_lite as TL
    import test_store_versions as TV
    fl, r = joint()
    settle_feed(r)
    pedal = TL.lpay(4, TL.K3)
    assert TL.lupload(fl, pedal, kind=TL.K3, idx=6, cid=TL.lite_cid(4))[0] == "ok"
    assert TV.vupload(fl, 6, TV.AMP_A, TL.K2, 0, seed=6)[0] == "ok"
    for blocks, src in (((), 2), (("PEDAL",), 1), (("A2",), 2), (("PEDAL",), 1)):
        put_blocks(r, blocks)
        for _ in range(3):
            settle_feed(r)
            for _ in range(12):
                tick_checked(r)
        settle_feed(r)
        assert (vt(r, "PMIR0", 6), slot(r, 0, 6) == dsp_words(pedal)) == (src, src == 1), blocks


def test_joint_versions_without_region():
    """A store whose version region is blank: the first scan's -65 sets every mask to 0 in one tick; file n, an A2 Lite, goes
    to the DSP of the A2 Lite block and to no Lite 14 block's."""
    import test_store_lite as TL
    fl, r = joint()
    run_checked(r, lambda r: vt(r, "SCAN") == 0, 20)
    assert vt(r, "SCAN") == 0 and all(vt(r, "MASK", n) == 0 for n in range(1, 129))
    d = TL.lpay(1)
    assert TL.lupload(fl, d, idx=3, cid=TL.lite_cid(1))[0] == "ok"
    put_blocks(r, ("A2",), ("L14",))
    settle_feed(r)
    for _ in range(12):
        tick_checked(r)
    settle_feed(r)
    assert slot(r, 0, 3) == dsp_words(d) and (flag(r, 0, 3), flag(r, 1, 3)) == (1, 0)
    assert (vt(r, "PMIR0", 3), vt(r, "PMIR1", 3)) == (1, 0)


def test_joint_versions_scan_late():
    """The host arms the gate before the boot's version scan, and the name pass, have read anything (the region not
    mounted: each mask read -64, the names from file n alone): the feed goes on with masks 0 (nothing for a Lite 16 block); once the gate locks, the scan
    reads the masks, and a number whose mask changed is stale again: DSP 0 (a Lite 16 block) moves to the Lite 16
    version. (Without an early arm, the boot's name pass mounts the region read-only first.)"""
    import test_store_lite as TL
    import test_store_versions as TV
    fl0, r0 = joint()
    a2 = TL.lpay(1)
    assert TL.lupload(fl0, a2, idx=3, cid=TL.lite_cid(1))[0] == "ok"
    assert TV.vupload(fl0, 3, TV.AMP_A, TL.K2, 16, seed=2)[0] == "ok"
    fl, r = joint(card=fl0.card, arm_first=True)
    put_blocks(r, ("L16",), ())
    settle_feed(r)
    for _ in range(12):
        tick_checked(r)
    assert vt(r, "SCAN") != 0 and vt(r, "MASK", 3) == 0
    assert (vt(r, "PMIR0", 3), flag(r, 0, 3)) == (0, 0) and slot(r, 1, 3) == dsp_words(a2) and vt(r, "PMIR1", 3) == 1
    assert fl.arm(False)[0] == "ok"
    assert run_checked(r, lambda r: vt(r, "SCAN") == 0, 300)
    settle_feed(r)
    assert vt(r, "MASK", 3) == 0b100
    assert vt(r, "PMIR0", 3) == 3 and slot(r, 0, 3) == dsp_words(TV.vdata(TL.K2, 16, 2)) and vt(r, "PMIR1", 3) == 1


def test_joint_versions_only():
    """Numbers that hold only versions, through the real store: their name cache entry is a version's (nc_names), marked
    nam_store.TITLE_VER, and file n is empty, so the feed must never pick file n for them: a Lite block's
    own version, else nothing. Without a Lite block there the heaviest Lite version is ready for the block
    to come (it starts without the card's read), a Pedal's where there is no other. A capture then stored at file n takes the mark off (file n first at a
    tie), and its DELETE brings it back."""
    import test_store_lite as TL
    import test_store_versions as TV
    fl, r = joint()
    settle_feed(r)
    ver = {}
    for n, (kind, layer) in {7: (TL.K2, 16), 8: (TL.K2, 0), 9: (TL.K2, 14), 10: (TL.K3, 0)}.items():
        assert TV.vupload(fl, n, TV.AMP_A, kind, layer, seed=n)[0] == "ok", n
        ver[n] = (TV.PLACE[(kind, layer)] + 1, dsp_words(TV.vdata(kind, layer, n)))

    def expect(dsp0, dsp1, plays0, plays1, files=()):
        put_blocks(r, dsp0, dsp1)
        settle_feed(r)
        for _ in range(12):
            tick_checked(r)
        settle_feed(r)
        for d, plays in ((0, plays0), (1, plays1)):
            for n in ver:
                src = vt(r, f"PMIR{d}", n)
                if n in files:
                    assert src == 1 and flag(r, d, n) == 1 and slot(r, d, n) == files[n], (dsp0, dsp1, d, n, src)
                elif n in plays:
                    assert src == ver[n][0] and flag(r, d, n) == 1 and slot(r, d, n) == ver[n][1], (dsp0, dsp1, d, n, src)
                else:
                    assert src == 0 and flag(r, d, n) != 1, (dsp0, dsp1, d, n, src, flag(r, d, n))

    expect((), (), (7, 8, 9, 10), (7, 8, 9, 10))
    expect(("L16",), ("A2",), (7,), (8,))
    expect(("L14",), ("PEDAL",), (9,), (7, 8, 9, 10))
    expect(("L14",), (), (9,), (7, 8, 9, 10))
    expect(("A2", "L14"), ("PEDAL", "L16"), (9,), (7, 10))  # (a Pedal beside a Lite: what either has)
    a2 = TL.lpay(3)
    assert TL.lupload(fl, a2, idx=8, cid=TL.lite_cid(3))[0] == "ok"
    expect(("A2",), ("A2",), (), (), files={8: dsp_words(a2)})
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 8, 9: TL.lite_cid(3)})[0] == "ok"
    expect(("L16",), ("A2",), (7,), (8,))


def test_joint_versions_own_type():
    """fd_src over every mix of block types on a DSP and everything a number can hold: with one Lite type there the pool holds
    that type's net or nothing, so no block plays another type's; what has it, file n or a place, is fed."""
    r = lrig()
    src = TA.afb_base() + (MUT.get("code") or A.load(True))[1]["fd_src"]
    entry = lambda c: NS.TITLE_TAG << 24 | 1 << 8 | (NS.TITLE_STATE["EMPTY"] if c is None else NS.TITLE_STATE["NAMED"] | (
        0 if c == "FULL" else 2 << 2 if c == 3 else 1 << 2 | c << 4))
    for types in range(16):
        lites = [c for c in range(3) if types >> c & 1]
        r.mu.mem_write(A.VT + VT_OFF["TYPES"], struct.pack("<I", 1 << 31 | types))
        for file in (None, "FULL", 0, 1, 2, 3):
            r.mu.mem_write(NS.TITLE + 8 * NS.TITLE_ENTRY, struct.pack("<I", entry(file)))
            for mask in range(16):
                r.mu.mem_write(A.VT + 8, bytes([mask << 1]))
                got = r.call(src, 9, 0)
                net = None if got == 0 else file if got == 1 else got - 2
                has = {c for c in range(4) if mask >> c & 1} | ({file} if file in range(4) else set())
                assert net is None or net in has, (types, file, mask, got)
                if len(lites) == 1:
                    c, pedal = lites[0], bool(types & 8)
                    assert net in ((c, 3, None) if pedal else (c, None)), (types, file, mask, got)
                    if c in has and (file != 3 or not pedal):
                        assert net == c, (types, file, mask, got)
                    if pedal and 3 in has and (c not in has or file == 3):
                        assert net == 3, (types, file, mask, got)
                    continue
                own = file in range(4)
                if lites and types & 8:                     # several beside a Pedal: file n
                    want = int(own)
                elif not lites and types & 8 and 3 in has:
                    want = 5 if mask & 8 else 1
                else:                                       # several: the heaviest they all play; none: the heaviest there is
                    k = next((k for k in range(max(lites, default=0), 3) if k in has), None)
                    want = (1 if file == k else k + 2) if k is not None else 1 if own else 5 if mask & 8 and not lites else 0
                assert got == want, (types, file, mask, got)


def test_joint_versions_type_steps():
    """The type of the block on a number changed, step by step, with every other type on other numbers: at each tick the pool
    holds for it a net of the old type, of the new one, or nothing, and in the end the new type's or nothing."""
    import test_store_lite as TL
    import test_store_versions as TV
    fl, r = joint()
    settle_feed(r)
    nets = {"A2": (TL.K2, 0), "L16": (TL.K2, 16), "L14": (TL.K2, 14), "PEDAL": (TL.K3, 0)}
    for n, name in ((7, "L16"), (8, "A2"), (9, "L14"), (10, "PEDAL")):
        assert TV.vupload(fl, n, TV.AMP_A, *nets[name], seed=n)[0] == "ok", n
    src = {k: TV.PLACE[v] + 1 for k, v in nets.items()}
    has = {7: "L16", 8: "A2", 9: "L14", 10: "PEDAL"}
    order = ("A2", "L16", "L14", "PEDAL", "L14", "L16", "A2")
    put_blocks(r, ("A2",))
    for _ in range(40):
        tick_checked(r)
    settle_feed(r)
    for was, name in zip(order, order[1:]):
        put_blocks(r, (name,))
        for _ in range(60):
            tick_checked(r)
            for n in has:
                assert vt(r, "PMIR0", n) in (0, src[has[n]]), (was, name, n)
                if flag(r, 0, n) == 1:
                    assert slot(r, 0, n) == dsp_words(TV.vdata(*nets[has[n]], n)), (was, name, n)
        settle_feed(r)
        for n, k in has.items():
            # (a Pedal block alone: the pool is ready for a Lite's, which a Pedal does not play)
            assert flag(r, 0, n) == int(k == name or name == "PEDAL"), (was, name, n)


HOST_CALLS = {"TRYLOCK", "MUNLOCK", "DSP_HOLD", "MSG11", "UI_ADD", "FN_IDLE", "FN_LITE", "EMMC_READ", "PRESET_OBJ",
              "BLOCK_DESC"}


def hrig(debug=None, **kw):
    """A rig of the feed host (debug: its twin), or of a host mutant's two variants (MUT["host"]: run_host_mutants)."""
    debug = HOSTMODE.get("debug", False) if debug is None else debug
    code = MUT["host"][debug] if MUT.get("host") else A.load(host=True, debug=debug)
    r = Rig(lite=True, module=A.build_host(NC_INIT, debug=debug, code=code), syms=code[1], **kw)
    r.host, r.debug = True, debug
    return r


def hstarted(**kw):
    r = hrig(**kw)
    r.init()
    r.mu.mem_write(APP_STARTED, b"\x01")
    return r


def hbooted(tready=True, **kw):
    """A host rig after init and app start, both DSPs capped and cleared."""
    r = hstarted(**kw)
    assert run_checked(r, ready), hex(ldsp(r))
    if tready:
        r.sb_w(OFF["TREADY"], 1)
    return r


def rcd(d):
    return RC_DSP1 if d else RC0


def hb(r, d):
    """LDSP's byte of DSP d (INFO 37 word 3): bits 0..1 cap, 2 cleared, 3 off pass done, 4..7 the off reason."""
    return ldsp(r) >> 8 * d & 0xFF


def stock(d):
    return TA.Rig.a2_entries() if d else list(LOW0)


def rkw(d, **kw):
    """The Rig keywords of DSP d's record: ents (its stock entries), cap (its capacity word)."""
    return {{"ents": "entries" if d else "entries0", "cap": "cap" if d else "cap0"}[k]: v for k, v in kw.items()}


def sends_to(r, d, since=0):
    return [p for p in feed_pushes(r, since) if p[0] == d]


def no_full(r):
    """Nothing of AFB's ran: no HOLD write, no capture read, no Model read or write, no template read, no send at or
    above 0x3FCB00, AFB's state words 0; store_idle only ever with allow_flush 1."""
    bad = r.events("hold", "store_read", "afbgetm", "set") + ([] if r.floor is not None else r.events("emmc"))
    assert not bad, bad[:3]
    assert set(r.calls) <= HOST_CALLS, set(r.calls) - HOST_CALLS
    assert all(r.sb(OFF[k]) == 0 for k in AFB_WORDS), [hex(r.sb(OFF[k])) for k in AFB_WORDS]
    assert all(e[1] == 1 for e in r.events("idle")), "store_idle(0)"
    assert not [p["hdr"] for p in r.pushes if p["hdr"][1] + p["hdr"][2] > A.RESERVE_OFFSET], "a send into the reserve"


def test_host_module():
    """The host's two bins: the entries (afb_boot, afb_init, afb_tick), the build word afb_ncinit right before the
    module's words, nothing of the Full's (no stage, no cap_check, no run table, no 0x3FCB00 anywhere), every adr.w on
    one of its labels, well under the lite variant's size; build_host writes the one word; its path loads no Full
    source; the boot site's jump."""
    lite = A.load(True)[0]
    full_only = ("cap_check", "go_off", "lost", "restore", "want", "model_poll", "abandon", "fail_cycle", "copy_tpl",
                 "scatter", "verify_merge", "engine_ours", "adopted", "ent_mark", "ent_watch", "afb_cfg", "afb_tables",
                 "fd_cap0", "t_off", "t_cap", "t_tab")
    for debug in (False, True):
        code, syms = A.load(host=True, debug=debug)
        assert len(code) == syms["afb_end"] == syms["afb_data"] + A.HOST_D_SIZE and len(code) % 4 == 0
        assert syms["afb_data"] == syms["afb_ncinit"] + 4 and not any(code[syms["afb_ncinit"]:])
        assert len(code) <= 4400 and len(code) < len(lite) - 2000, len(code)
        assert {"afb_boot", "afb_init", "afb_tick", "fd_cap", "fd_clear", "fd_feed", "idle_call"} <= set(syms)
        assert not [k for k in syms if k.startswith(("st_", "m_")) or k in full_only]
        hits = [hex(at) for at in range(0, len(code) - 3, 2)
                if struct.unpack_from("<I", code, at)[0] == A.RESERVE_OFFSET]
        assert not hits and struct.pack("<I", A.POOL_CAP) in code, hits
        names = {syms[k] for k in ("afb_data", "afb_tick", "afb_name", "afb_sread", "afb_fread", "fd_sread")}
        got = adr_targets(code, syms["afb_name"])
        assert got and all(t in names for _, t in got), [(hex(a), hex(t)) for a, t in got if t not in names]
        mod = A.build_host(NC_INIT, debug=debug)
        assert len(mod) == len(code) and struct.unpack_from("<I", mod, syms["afb_ncinit"])[0] == NC_INIT
        assert mod[:syms["afb_ncinit"]] == code[:syms["afb_ncinit"]] and not any(mod[syms["afb_data"]:])
        e = A.entries_host(0x10010000, debug)
        assert e == dict(boot=(0x10010000 + syms["afb_boot"]) | 1, init=(0x10010000 + syms["afb_init"]) | 1,
                         tick=(0x10010000 + syms["afb_tick"]) | 1, data=0x10010000 + syms["afb_data"],
                         end=0x10010000 + len(code))
        for bad in (lambda: A.build_host(NC_INIT & ~1, debug=debug), lambda: A.entries_host(0x10010002, debug)):
            try:
                bad()
            except AssertionError:
                pass
            else:
                raise AssertionError("a bad build_host / entries_host argument was taken")
    rel, twin = A.load(host=True)[0], A.load(host=True, debug=True)[0]
    assert rel != twin and 0 < len(twin) - len(rel) <= 16
    assert A.boot_tramp(0x10010001) == A.boot_tramp(0x10010000) == bytes.fromhex("dff800f0") + struct.pack("<I", 0x10010001)
    import subprocess
    prog = ("import sys, nam_afb as A; A.build_host(0x1001); A.build_host(0x1001, debug=True); A.entries_host(0x1000); "
            "A.preamble(host=True); bad = sorted(m for m in sys.modules if m.startswith(('nam_full', 'fn1_', "
            "'stage_full', 'fullnam', 'fn6'))); assert not bad, bad")
    p = subprocess.run([sys.executable, "-c", prog], cwd=HERE, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-600:]


def test_host_assembles():
    """The two host bins and their symbol maps are what nam_afb.s assembles to now (no undefined symbol: assemble
    checks it), as `nam_afb.py --check` does for all four variants."""
    for debug in (False, True):
        code, syms = A.assemble(check=True, host=True, debug=debug)
        assert (code, syms) == A.load(host=True, debug=debug)


def test_host_boot_order():
    """init: the listener (class 3, afb_tick) and nothing else. Before APP_STARTED: nothing at all. Then one unit a
    tick: CAP DSP 0, CAP DSP 1 (each 0x400000 -> POOL_CAP under its record's mutex), CLEAR DSP 0, CLEAR DSP 1, then
    store_idle(1) on every tick and the feed: no number before TREADY; then the Lites ascending, each read once, into
    DSP 0 then DSP 1 (data reversed, flag on). Nothing of AFB's runs. The twin counts the flag-on sends per DSP."""
    for debug in (False, True):
        r = hrig(debug=debug, idle_stub=True)
        base = TA.afb_base() + r.syms["afb_data"]
        r.mu.mem_write(base, b"\xa5" * A.HOST_D_SIZE)             # (a warm boot's leftover in the module's words)
        r.init()
        assert r.lsn == (base + 0x20, b"nam_afb", (TA.afb_base() + r.syms["afb_tick"]) | 1, 3), r.lsn
        words = bytearray(A.HOST_D_SIZE)                          # init: every word zero but the listener's two
        struct.pack_into("<I", words, 0x20 + 8, r.lsn[2])
        words[0x20 + 0x10] = 3
        assert bytes(r.mu.mem_read(base, A.HOST_D_SIZE)) == bytes(words)
        lites = {3: put_lite(r, 3, 3), 9: put_lite(r, 9, 9, kind=0x1002, st=LITE_ST | 1 << 4),
                 40: put_lite(r, 40, 40, kind=0x0003, st=PEDAL_ST)}
        set_name(r, 5, FULL_ST)
        set_name(r, 6, EMPTY)
        dirty(r, range(1, 129))
        tick_checked(r, 10)
        assert [e for e in r.log if e[0] != "tick"] == [] and ldsp(r) == 0 and bits(r, "LDIRTY") == set(range(1, 129))
        r.mu.mem_write(APP_STARTED, b"\x01")
        assert run_checked(r, ready)
        ev = [e for e in r.log if e[0] in ("capw", "capw0", "msg", "msg0", "idle", "lite_read")]
        assert ev[0][:2] == ("capw0", A.POOL_CAP) and ev[0][3] is True, ev[:4]
        assert ev[1][:2] == ("capw", A.POOL_CAP) and ev[1][3] is True and ev[1][2] == ev[0][2] + 1, ev[:4]
        assert [e[0] for e in ev[2:4]] == ["msg0", "msg"] and all(e[1] == (A.KEY, A.POOL_CAP, 128) for e in ev[2:4])
        assert [e[-1] for e in ev[2:4]] == [ev[1][2] + 1, ev[1][2] + 2], ev[:4]
        assert r.cap() == A.POOL_CAP == r.u32(RC0 + 4) and ldsp(r) == 0x505
        assert feed_pushes(r) == [(0, "clear", 0), (1, "clear", 0)]
        assert bits(r, "LSTALE0") == bits(r, "LSTALE1") == set(range(1, 129))
        n0 = len(r.pushes)
        tick_checked(r, 20)                                       # TREADY 0: nothing of the numbers
        assert len(r.pushes) == n0 and not r.events("lite_read") and not bits(r, "LDIRTY")
        r.sb_w(OFF["TREADY"], 1)
        settle_feed(r)
        want = [x for n in sorted(lites) for x in ((0, "data", n), (0, "on", n), (1, "data", n), (1, "on", n))]
        assert feed_pushes(r, n0) == want, feed_pushes(r, n0)
        assert [e[1] for e in r.events("lite_read")] == sorted(lites)
        for n, d in lites.items():
            for dsp in (0, 1):
                assert slot(r, dsp, n) == dsp_words(d) and flag(r, dsp, n) == 1, (n, dsp)
        assert mirrored(r, range(1, 129)) == set(lites)
        sends, k = 2 + 4 * len(lites), len(lites)
        assert r.sb(OFF["LCNT"]) == (sends | k << 16 | k << 24 if debug else sends) and r.sb(OFF["LFAIL"]) == 0
        idle = r.events("idle")                                   # store_idle(1): every tick from the one after the CLEARs
        assert [e[2] for e in idle] == list(range(ev[3][-1] + 1, r.ntick + 1)) and all(e[1] == 1 for e in idle)
        no_full(r)


def test_host_cap_waits():
    """A DSP whose capacity word is 0 (bring-up), whose record is not valid yet or whose record mutex is busy waits
    (LDSP byte d 0, its word untouched) and holds nothing up: the other DSP is capped, cleared and fed. Then it is capped
    under its mutex, cleared and fed."""
    for d in (0, 1):
        for how in ("zero", "valid", "busy"):
            r = hrig(**(rkw(d, cap=0) if how == "zero" else {}))
            r.init()
            if how == "valid":
                r.mu.mem_write(rcd(d) + 0x5010, b"\x00")
            if how == "busy":
                r.busy.add(rcd(d) + 0x5014)
            put_lite(r, 8, 8)
            dirty(r, (8,))
            r.sb_w(OFF["TREADY"], 1)
            r.mu.mem_write(APP_STARTED, b"\x01")
            o = 1 - d
            assert run_checked(r, lambda r: 8 in bits(r, f"LMIR{o}")), (d, how, hex(ldsp(r)))
            tick_checked(r, 10)
            assert hb(r, d) == 0 and hb(r, o) == 5 and not sends_to(r, d), (d, how, hex(ldsp(r)))
            assert r.u32(rcd(d) + 4) == (0 if how == "zero" else A.CAP_FULL), (d, how)
            if how == "zero":
                r.w32(rcd(d) + 4, A.CAP_FULL)
            elif how == "valid":
                r.mu.mem_write(rcd(d) + 0x5010, b"\x01")
            else:
                r.busy.discard(rcd(d) + 0x5014)
            assert run_checked(r, ready), (d, how, hex(ldsp(r)))
            settle_feed(r)
            assert sends_to(r, d) == [(d, "clear", 0), (d, "data", 8), (d, "on", 8)], (d, how, sends_to(r, d))
            capw = [e for e in r.log if e[0] == ("capw" if d else "capw0")]
            assert len(capw) == 1 and capw[0][1] == A.POOL_CAP and capw[0][3] is True, (d, how, capw)
            no_full(r)


def test_host_refusals():
    """Either DSP alike (DSP 1 has DSP 0's rule: no AFB cap, no 0x3FCB00): its capacity word not 0x400000 (reason 1;
    a POOL_CAP the feed did not write too), an entry ending above POOL_CAP at the cap (2) or later (3): that DSP's feed
    off with its reason in LDSP's byte d, its capacity word as it was, no Lite data and no flag on sent to it, nothing
    sent over a stock entry, its pool invalidated (a warm boot's leftover fails n_chk); the other DSP capped, cleared
    and fed."""
    for d in (0, 1):
        o = 1 - d
        for case in ("value", "foreign", "entry", "late"):
            st = stock(d)
            end = st[-1][0] + st[-1][1]
            ents = st + [(end, A.POOL_CAP + 1 - end)] if case == "entry" else st
            kw = rkw(d, cap=0x300000) if case == "value" else rkw(d, cap=A.POOL_CAP) if case == "foreign" else \
                rkw(d, ents=ents) if case == "entry" else {}
            r = hrig(**kw)
            r.mu.mem_write(TA.afb_base() + r.syms["afb_data"], b"\xa5" * A.HOST_D_SIZE)
            r.init()
            if case != "late":
                seed(r, d, 3, 333)
            put_lite(r, 8, 8)
            r.mu.mem_write(APP_STARTED, b"\x01")
            since = 0
            if case == "late":
                assert run_checked(r, ready)
                since = len(r.pushes)                             # (the CLEAR came before the entry)
                ents = st + [(A.POOL_CAP - 4, 8)]
                r.set_entries(ents, rec=rcd(d))
            assert run_checked(r, lambda r: hb(r, d) & 3 == 2 and handled(r, d) and hb(r, o) == 5, 900), \
                (d, case, hex(ldsp(r)))
            assert hb(r, d) >> 4 == {"value": 1, "foreign": 1, "entry": 2, "late": 3}[case], (d, case, hex(ldsp(r)))
            assert r.u32(rcd(d) + 4) == {"value": 0x300000, "foreign": A.POOL_CAP, "entry": A.CAP_FULL,
                                         "late": A.POOL_CAP}[case], (d, case)
            assert len([e for e in r.log if e[0] == ("capw" if d else "capw0")]) == (1 if case == "late" else 0)
            r.sb_w(OFF["TREADY"], 1)
            dirty(r, (8,))
            n0 = len(r.pushes)
            tick_checked(r, 30)
            assert feed_pushes(r, n0) == [(o, "data", 8), (o, "on", 8)], (d, case, feed_pushes(r, n0))
            mine = [p for p in r.pushes if p["dsp"] == d]
            late = [p for p in r.pushes[since:] if p["dsp"] == d]
            assert not [p["hdr"] for p in late if covered(ents, p["hdr"][1], p["hdr"][2])], (d, case)
            assert {k for _, k, _ in sends_to(r, d)} <= {"clear", "zero", "top"} and not [1 for p in mine if any(p["data"])]
            assert invalidated(r, d, ents) and not bits(r, f"LMIR{d}") and ldsp(r) >> 16 == 0, (d, case, hex(ldsp(r)))
            tick_checked(r, 20)                                    # (off is for good: more ticks change nothing)
            assert hb(r, d) & 3 == 2 and len([p for p in r.pushes if p["dsp"] == d]) == len(mine), (d, case)
            no_full(r)


def test_host_dsp1_entry_above_pool():
    """A DSP 1 stock entry that already ends above POOL_CAP when the host comes to cap it (the case AFB capped at
    0x3FCB00, or went off for): DSP 1's feed off, reason 2 (LDSP byte 1 0x2A once its off pass is done), its capacity
    word still 0x400000 (never POOL_CAP, never 0x3FCB00), no Lite data and no flag on to DSP 1, not one word sent over
    the entry: only the flag-table runs and slot tops the entry does not cover are zeroed, under DSP 1's record mutex;
    an entry over the whole pool: nothing at all is sent to DSP 1. DSP 0 is capped, cleared and fed."""
    a2 = TA.Rig.a2_entries()
    for end, n_sent in ((A.POOL_CAP + 1, 129), (A.POOL_DATA + 0x900, 127), (A.RESERVE_OFFSET, 0),
                        (A.RESERVE_OFFSET + 1, 0), (A.CAP_FULL, 0)):
        ents = a2 + [(0x2874AF, end - 0x2874AF)]
        r = hstarted(entries=ents)
        d4 = put_lite(r, 4, 4)
        dirty(r, (4,))
        r.sb_w(OFF["TREADY"], 1)
        assert run_checked(r, lambda r: hb(r, 1) == 0x2A and 4 in bits(r, "LMIR0"), 900), (hex(end), hex(ldsp(r)))
        tick_checked(r, 30)
        assert ldsp(r) == 0x2A05 and r.cap() == A.CAP_FULL and not r.events("capw"), (hex(end), hex(ldsp(r)))
        mine = [p for p in r.pushes if p["dsp"] == 1]
        assert len(mine) == n_sent and all(p["rcheld"] for p in mine), (hex(end), len(mine))
        assert not [p["hdr"] for p in mine if covered(ents, p["hdr"][1], p["hdr"][2])], hex(end)
        assert {k for _, k, _ in sends_to(r, 1)} <= {"zero", "top"} and all(not any(p["data"]) for p in mine), hex(end)
        assert not bits(r, "LMIR1") and invalidated(r, 1, ents) and 4 in bits(r, "LSTALE1"), hex(end)
        assert sends_to(r, 0) == [(0, "clear", 0), (0, "data", 4), (0, "on", 4)] and slot(r, 0, 4) == dsp_words(d4)
        assert r.u32(RC0 + 4) == A.POOL_CAP
        no_full(r)


def test_host_cache_reset_one_dsp():
    """A cache reset of DSP d (its capacity word rewritten, its pool gone): the host caps d again, clears it and
    mirrors every Lite again, d alone; nothing is sent to the other DSP."""
    for d in (0, 1):
        r = hbooted()
        ls = {n: put_lite(r, n, n) for n in (1, 30)}
        dirty(r, ls)
        settle_feed(r)
        n0 = len(r.pushes)
        r.w32(rcd(d) + 4, A.CAP_FULL)
        r.pool[d].clear()
        assert run_checked(r, lambda r: r.u32(rcd(d) + 4) == A.POOL_CAP and ready(r)), (d, hex(ldsp(r)))
        settle_feed(r)
        assert feed_pushes(r, n0) == [(d, "clear", 0), (d, "data", 1), (d, "on", 1), (d, "data", 30), (d, "on", 30)], d
        assert mirrored(r, (1, 30)) == {1, 30} and all(slot(r, d, n) == dsp_words(ls[n]) for n in ls), d
        no_full(r)


def test_host_off_pass_rearmed_on_reset():
    """Either DSP: 4 failed sends turn its feed off (reason 4) and 4 more end its off pass (bit 16 + 8 d: flags left).
    No retry between resets (the other DSP is fed). A cache reset seen on it (its capacity word rewritten while off:
    fd_cap's word as last seen, DSP 1's as DSP 0's) re-arms the pass once against the new stock layout: a slot whose
    body stock now covers loses its top word and flag; the DSP stays off, its word as stock wrote it."""
    for e in (1, 0):
        r = hbooted()
        put_lite(r, 7, 7)
        dirty(r, (7,))
        settle_feed(r)
        assert mirrored(r, (7,)) == {7}
        put_lite(r, 4, 4)
        dirty(r, (4,))
        r.msg_result = ([0, 0] if e else []) + [-5] * 8
        assert run_checked(r, lambda r: handled(r, e), 900), (e, hex(ldsp(r)))
        assert ldsp(r) >> (16 + 8 * e) & 1 and flag(r, e, 7) == 1 and hb(r, e) & 0xF3 == 0x42, (e, hex(ldsp(r)))
        n0 = len(r.pushes)
        put_lite(r, 9, 9)
        dirty(r, (9,))
        tick_checked(r, 60)                                       # given up: no retry, the other DSP fed
        assert not sends_to(r, e, n0) and 9 in bits(r, f"LMIR{1 - e}"), e
        base = stock(e)
        end = base[-1][0] + base[-1][1]
        ents = base + [(end, A.POOL_DATA + 6 * A.SLOT_WORDS + 0x400 - end)]   # ends inside slot 7's body
        r.set_entries(ents, rec=rcd(e))
        r.w32(rcd(e) + 4, A.CAP_FULL)
        tick_checked(r, 2)
        assert not handled(r, e), (e, hex(ldsp(r)))                # re-armed
        assert run_checked(r, lambda r: handled(r, e), 900), (e, hex(ldsp(r)))
        assert not covered(ents, top(6)) and invalidated(r, e, ents), (e, hex(ldsp(r)))
        assert r.pool[e].get(top(6), 0) == 0 and not ldsp(r) >> (16 + 8 * e) & 1, (e, hex(ldsp(r)))
        assert r.u32(rcd(e) + 4) == A.CAP_FULL and hb(r, e) & 0xF3 == 0x42, (e, hex(ldsp(r)))
        n1 = len(r.pushes)
        tick_checked(r, 30)
        assert not sends_to(r, e, n1), e                           # once per reset
        no_full(r)


def test_host_empty_store():
    """A store with no Lite (a build upgraded before any capture was migrated): before the name cache is read
    (TREADY 0) and after it (every number EMPTY, or a Full) the host sends the two CLEARs and nothing else: no read,
    no data, no flag on; every stale bit dropped in one tick; both pools all zero (a Lite block stays silent)."""
    r = hbooted(tready=False, idle_stub=True)
    dirty(r, range(1, 129))
    tick_checked(r, 30)
    assert feed_pushes(r) == [(0, "clear", 0), (1, "clear", 0)] and not r.events("lite_read")
    for n in range(1, 129):
        set_name(r, n, FULL_ST if n in (2, 77) else EMPTY)
    r.sb_w(OFF["TREADY"], 1)
    tick_checked(r)
    assert not bits(r, "LSTALE0") and not bits(r, "LSTALE1") and not bits(r, "LDIRTY")
    tick_checked(r, 30)
    assert feed_pushes(r) == [(0, "clear", 0), (1, "clear", 0)] and not r.events("lite_read")
    assert not bits(r, "LMIR0") and not bits(r, "LMIR1") and r.sb(OFF["LSTEP"]) == 0
    assert r.sb(OFF["LCNT"]) == 2 and r.sb(OFF["LFAIL"]) == 0 and ldsp(r) == 0x505
    assert all(v == 0 for d in (0, 1) for v in r.pool[d].values()) and len(r.pool[0]) == len(r.pool[1]) == 128
    no_full(r)


def test_host_kinds():
    """Kind 3 (Pedal) and the layer-byte captures (kind 2 with layer byte 16 / 14: the name cache's class bits) are fed
    exactly as a kind 2 Lite: read once, data then flag on per DSP; a Full, an empty number and unknown kind bits are
    never read."""
    r = hbooted()
    caps = {2: (0x0002, LITE_ST), 3: (0x0003, PEDAL_ST), 4: (0x1002, LITE_ST | 1 << NS.TITLE_CLASS_SHIFT),
            5: (0x0E02, LITE_ST | 2 << NS.TITLE_CLASS_SHIFT), 6: (0x0002, NS.TITLE_STATE["NONAME"] | 1 << 2)}
    ds = {n: put_lite(r, n, n, kind=k, st=st) for n, (k, st) in caps.items()}
    put_lite(r, 50, 50, st=NAMED | 3 << 2)                       # kind bits 3: no kind the feed knows
    set_name(r, 60, FULL_ST)
    set_name(r, 61, EMPTY)
    dirty(r, list(caps) + [50, 60, 61])
    n0 = len(r.pushes)
    settle_feed(r)
    want = [x for n in sorted(caps) for x in ((0, "data", n), (0, "on", n), (1, "data", n), (1, "on", n))]
    assert feed_pushes(r, n0) == want, feed_pushes(r, n0)
    assert [e[1] for e in r.events("lite_read")] == sorted(caps)
    for n, d in ds.items():
        assert slot(r, 0, n) == slot(r, 1, n) == dsp_words(d) and flag(r, 0, n) == flag(r, 1, n) == 1, n
    assert mirrored(r, range(1, 129)) == set(caps)
    no_full(r)


def test_host_inert_without_store():
    """No store state block (MAGIC): the host does nothing at all (no cap, no store_idle, no send). No store_read_lite
    (SB_FN_LITE 0): store_idle(1) every tick, and nothing of the feed: both capacity words stay 0x400000."""
    for clear in ("FN_LITE", "MAGIC"):
        r = hrig(idle_stub=True)
        r.init()
        r.sb_w(OFF[clear], 0)
        put_lite(r, 3, 3)
        dirty(r, (3,))
        r.sb_w(OFF["TREADY"], 1)
        r.mu.mem_write(APP_STARTED, b"\x01")
        tick_checked(r, 40)
        assert r.cap() == A.CAP_FULL == r.u32(RC0 + 4) and not r.events("capw", "capw0", "lite_read") and not r.pushes
        assert ldsp(r) == 0 and len(r.events("idle")) == (40 if clear == "FN_LITE" else 0), clear
        no_full(r)


def test_host_info37():
    """What INFO 37's words (the state block's LCNT, LFAIL, LDSP, LSTEP, LREQ, LRES) tell of each DSP in a host build.
    LDSP's byte d: 0x05 capped and cleared (the feed sends to it); bits 0..1 = 2 off, bits 4..7 its reason, bit 3 its
    off pass done. The release host's LCNT is the count of sends to both DSPs; the twin's LCNT has the sends in bits
    0..15 and in its byte 2 + d the flag-on sends to DSP d, so 'fed and playing' (capped, data sent, flag on) is told
    from 'gave up' for each DSP on its own; the 16-bit count wraps without touching the two bytes."""
    a2 = TA.Rig.a2_entries()
    for debug in (False, True):
        r = hbooted(debug=debug)                                  # both fed
        for n in (3, 9, 40):
            put_lite(r, n, n)
        dirty(r, (3, 9, 40))
        settle_feed(r)
        assert ldsp(r) == 0x505 and r.sb(OFF["LSTEP"]) == 0 and r.sb(OFF["LFAIL"]) == 0
        assert r.sb(OFF["LCNT"]) == (14 | 3 << 16 | 3 << 24 if debug else 14), hex(r.sb(OFF["LCNT"]))
        put_lite(r, 9, 90)                                        # a REPLACE: flag off, data, flag on per DSP
        dirty(r, (9,))
        settle_feed(r)
        assert r.sb(OFF["LCNT"]) == (20 | 4 << 16 | 4 << 24 if debug else 20), hex(r.sb(OFF["LCNT"]))
        r = hstarted(debug=debug, entries=a2 + [(0x2874AF, A.POOL_CAP + 1 - 0x2874AF)])   # DSP 1 gave up at its cap
        for n in (3, 9, 40):
            put_lite(r, n, n)
        dirty(r, (3, 9, 40))
        r.sb_w(OFF["TREADY"], 1)
        assert run_checked(r, lambda r: ldsp(r) == 0x2A05, 900), hex(ldsp(r))
        settle_feed(r)
        cnt = r.sb(OFF["LCNT"])
        assert cnt == (136 | 3 << 16 if debug else 136), hex(cnt)   # 1 CLEAR + 6 to DSP 0, 129 of DSP 1's off pass
        assert bits(r, "LMIR0") == {3, 9, 40} and not bits(r, "LMIR1")
        r = hbooted(debug=debug)                                  # DSP 0 gave up later (4 failed sends), after a Lite
        put_lite(r, 3, 3)
        dirty(r, (3,))
        settle_feed(r)
        put_lite(r, 4, 4)
        dirty(r, (4,))
        r.msg_result = [-5] * 4
        assert run_checked(r, lambda r: handled(r, 0), 900)
        settle_feed(r)
        assert ldsp(r) == 0x54E and r.sb(OFF["LFAIL"]) == 4, hex(ldsp(r))
        if debug:
            assert r.sb(OFF["LCNT"]) >> 16 == 1 | 2 << 8, hex(r.sb(OFF["LCNT"]))
    r = hbooted(debug=True)                                       # the twin's 16-bit count wraps on its own
    r.sb_w(OFF["LCNT"], 0x0305FFFE)
    put_lite(r, 3, 3)
    dirty(r, (3,))
    settle_feed(r)
    assert r.sb(OFF["LCNT"]) == 0x04060002, hex(r.sb(OFF["LCNT"]))
    r = hbooted()                                                 # (the release host: one 32-bit count)
    r.sb_w(OFF["LCNT"], 0x0305FFFE)
    put_lite(r, 3, 3)
    dirty(r, (3,))
    settle_feed(r)
    assert r.sb(OFF["LCNT"]) == 0x03060002, hex(r.sb(OFF["LCNT"]))


HOST_SHARED = ("test_one_tick_passes_numbers_without_work", "test_bounded_per_tick_with_store_idle",
               "test_replace_while_playing", "test_delete_and_kinds", "test_read_refused_flags_off",
               "test_cache_reset_mid_step", "test_fold_under_ir_mutex_a", "test_feed_off_drops_flags",
               "test_drop_retry_bounded", "test_unusable_record_no_stall", "test_failed_sends", "test_pool_request",
               "test_request_waits_for_step")


def _host_shared(debug):
    HOSTMODE.update(on=True, debug=debug)
    try:
        for name in HOST_SHARED:
            try:
                globals()[name]()
            except Exception as e:                             # noqa: BLE001
                raise AssertionError(f"{name} on the host{' twin' if debug else ''}: {type(e).__name__}: {e}") from e
    finally:
        HOSTMODE.clear()


def test_host_shared():
    """The feed's own rules do not depend on the Full: the lite variant's tests of them (HOST_SHARED: the numbers' scan,
    a REPLACE / DELETE, refused reads, a reset in a step, the fold, the off pass, an unusable record, failed sends, the
    POOL request) pass on the host as they are."""
    _host_shared(False)


def test_host_shared_twin():
    """And on the host's debug twin."""
    _host_shared(True)


def host_env(debug=False):
    """A store build's switches without NAM Full: the profile's (release, or the debug twin's) without NAM_AFB."""
    import test_store_cmd as TC
    return {k: v for k, v in (TC.LITE_DEBUG_ENV if debug else TC.LITE_RELEASE_ENV).items() if k != "NAM_AFB"}


def hjoint(debug=False, card=None):
    """The store tests' machine as a host build: the lite store modules built with host=True (nc_feat's FEAT_HOST and,
    in the twin, op 0x4C's switch byte), the host in place of AFB, booted until the name cache is read."""
    import test_store_emmc as TS
    fl, _ = TA.joint_floor(card=card if card is not None else TS.store_card(), env=host_env(debug))
    assert fl.lite
    was = NS.build(TS.CMD_VA, TS.EMMC_VA, fl.env, cmd=fl.cmd, emmc=fl.emmc_mod)[0]
    now = NS.build(TS.CMD_VA, TS.EMMC_VA, fl.env, cmd=fl.cmd, emmc=fl.emmc_mod, host=True)[0]
    for i in (i for i in range(len(was)) if was[i] != now[i]):
        fl.wr(TS.CMD_VA + i, now[i:i + 1])
    end = TA.afb_base() + len(A.load(host=True, debug=debug)[0])
    assert end <= TS.CMD_VA or TA.afb_base() >= TS.EMMC_VA + 0x2000, "the host overlaps the store modules"
    r = hrig(debug=debug, floor=fl)
    r.init()
    r.mu.mem_write(APP_STARTED, b"\x01")
    assert run_checked(r, lambda r: ready(r) and r.sb(OFF["TREADY"]) == 1, 900), (hex(ldsp(r)), r.sb(OFF["TREADY"]))
    return fl, r


def test_host_joint_store():
    """A host build through the real store (store_idle's mount and name reads, store_read_lite, LDIRTY): a kind 2
    Lite, a kind 3 Pedal and the layer-byte Lites (16, 14) COMMITted are each fed into both pools; a Full (kind 1: the
    store takes it) is never read by the feed; a REPLACE: flag off / data / flag on per DSP; a DELETE: flags off. INFO
    36 (both capacity words at POOL_CAP) and 37 (LDSP 0x505) say so."""
    import test_store_lite as TL
    import test_store_cmd as TC
    fl, r = hjoint()
    settle_feed(r)
    assert feed_pushes(r) == [(0, "clear", 0), (1, "clear", 0)] and not bits(r, "LSTALE0")
    ups = {5: ("lite", 1), 6: ("pedal", 2), 7: ("lite16", 3), 8: ("lite14", 4)}
    ds = {}
    for n, (v, s) in ups.items():
        kind, layer = TL.VARIANTS[v]
        ds[n] = TL.vpay(v, s)
        assert TL.lupload(fl, ds[n], kind, layer, idx=n, cid=TL.lite_cid(s))[0] == "ok" and n in bits(r, "LDIRTY"), n
    assert fl.arm() == ("ok", {14: 1}) and TC.upload(fl, 9, idx=9)[0] == "ok"       # a Full at 9
    n0 = len(r.pushes)
    settle_feed(r)
    assert feed_pushes(r, n0) == [x for n in sorted(ups) for x in ((0, "data", n), (0, "on", n), (1, "data", n),
                                                                    (1, "on", n))]
    for n, d in ds.items():
        assert slot(r, 0, n) == slot(r, 1, n) == dsp_words(d), n
    assert mirrored(r, range(1, 129)) == set(ups)
    info = fl.op({1: 0})[1]
    assert info[36] == [A.POOL_CAP, A.POOL_CAP, 300 * 0xC00, 0x2874AF], info[36]
    assert info[37] == [r.sb(OFF[k]) for k in ("LCNT", "LFAIL", "LDSP", "LSTEP", "LREQ", "LRES")]
    assert info[37][:4] == [2 + 4 * len(ups), 0, 0x505, 0], info[37]
    n0 = len(r.pushes)
    d2 = TL.lpay(20)
    assert TL.lupload(fl, d2, idx=5, cid=TL.lite_cid(1), replace=True)[0] == "ok"
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "off", 5), (0, "data", 5), (0, "on", 5), (1, "off", 5), (1, "data", 5),
                                  (1, "on", 5)]
    assert slot(r, 1, 5) == dsp_words(d2)
    n0 = len(r.pushes)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 6, 11: 5, 9: TL.lite_cid(1)})[0] == "ok"
    settle_feed(r)
    assert feed_pushes(r, n0) == [(0, "off", 5), (1, "off", 5)] and not mirrored(r, (5,))
    no_full(r)


def test_host_pool_op():
    """Op 0x4C POOL in a host build. nam_store.build(host=True): nc_feat carries FEAT_HOST; in the debug twin
    (NAM_STORE_DEBUG) the op table's switch byte of 0x4C is FEAT_DEBUG | FEAT_HOST (one byte of the lite command
    module), so the twin answers it with no AFB: the staging pushed to both pools, no card write; AFB's own debug ops
    (0x41, 0x49) answer -3. A host release: the command module is the lite release's byte for byte but nc_core /
    nc_feat, 0x4C answers -3. Without host=True (every NAM Full build): features as they were, the bytes but INFO 37's 7th word; host=True is
    refused without the lite store or with AFB."""
    import test_store_cmd as TC
    import test_store_emmc as TS
    import test_store_lite as TL
    assert (NS.FEAT_EMMC, NS.FEAT_DEBUG, NS.FEAT_AFB, NS.FEAT_HOST) == (1, 2, 4, 8)
    for env, feat in ((TC.LITE_RELEASE_ENV, 5), (TC.LITE_DEBUG_ENV, 7), (TC.RELEASE_ENV, 5), (TC.DEBUG_ENV, 7)):
        code, syms = NS.load("cmd", NS.switches(env)["lite"])
        built = NS.build(TS.CMD_VA, TS.EMMC_VA, env)[0]
        diff = {i for i in range(len(code)) if code[i] != built[i]}
        if NS.switches(env)["lite"]:                          # (INFO 37's 7th word: test_afb.test_watch_info_word)
            seven = bytearray(code)
            NS._info_watch(seven)
            diff -= {i for i in range(len(code)) if code[i] != seven[i] == built[i]}
        assert NS.features(env) == feat and diff <= set(range(syms["nc_core"], syms["nc_core"] + 8)), (env, diff)
        try:
            NS.build(TS.CMD_VA, TS.EMMC_VA, env, host=True)
        except AssertionError as e:
            assert "host" in str(e), e
        else:
            raise AssertionError(f"host=True taken with {env}")
    code, syms = NS.load("cmd", True)
    words = set(range(syms["nc_core"], syms["nc_core"] + 8))
    for debug in (False, True):
        env = host_env(debug)
        feat = NS.FEAT_EMMC | NS.FEAT_HOST | (NS.FEAT_DEBUG if debug else 0)
        assert NS.features(env, host=True) == feat and NS.features(env) == feat & ~NS.FEAT_HOST
        built = NS.build(TS.CMD_VA, TS.EMMC_VA, env, host=True)[0]
        assert struct.unpack_from("<I", built, syms["nc_feat"])[0] == feat
        diff = [i for i in range(len(code)) if code[i] != built[i] and i not in words]
        if debug:
            (at,) = diff
            assert at > syms["op_table"] and (code[at - 1], code[at], built[at]) == (0x4C, 6, 10), (at, diff)
        else:
            assert diff == []
    fl, r = hjoint(debug=True)                                   # the twin
    w0 = len(fl.writes)
    d = TL.lpay(9)
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 2}) == ("err", -68)
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 0}) == ("err", -62)
    assert TL.lupload(fl, d, commit=False)[0] == "ok" and fl.sb("STAGED") == 8192
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 0}) == ("ok", {11: 9, 15: 3})
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 1}) == ("err", -32)
    assert run_checked(r, done)
    assert r.sb(OFF["LRES"]) == 1 << 31 | 0x35 << 8 | 0x35
    assert slot(r, 0, 9) == slot(r, 1, 9) == dsp_words(d) and flag(r, 0, 9) == flag(r, 1, 9) == 1
    assert len(fl.writes) == w0, fl.writes[w0:][:3]
    info = fl.op({1: 0})[1]
    assert info[37] == [r.sb(OFF[k]) for k in ("LCNT", "LFAIL", "LDSP", "LSTEP", "LREQ", "LRES")]
    assert info[37][0] == 8 | 1 << 16 | 1 << 24 and info[37][2] == 0x505, [hex(x) for x in info[37]]
    for op in (0x41, 0x49):
        fl.arm()
        assert fl.op({1: op, 13: 0}) == ("err", -3), hex(op)
    assert fl.op({1: 0x4A, 13: 0})[0] == "ok"                  # (the twin's other debug ops answer)
    no_full(r)
    fl, r = hjoint()                                             # a host release
    assert fl.arm() == ("ok", {14: 1})
    assert fl.op({1: 0x4C, 11: 9, 15: 3, 3: 2}) == ("err", -3) and 36 in fl.op({1: 0})[1]


TESTS = [v for k, v in list(globals().items()) if k.startswith("test_")]


# ------------------------------------------------------------------------------------------------------------ mutants
MUTANTS = [  # (old, new, what): text replacements in m4/nam_afb.s, assembled with LITE 1
    ("    ldrne r0, =POOL_CAP", "    ldrne r0, =CAP_OURS", "DSP 1's cap value 0x3FCB00"),
    ("    ldr r12, =CAP1\nentries_okb:", "    ldr r12, =CAP_OURS\nentries_okb:", "entries_ok's bound"),
    ("    ldr r12, [r11, #D_CAPV]         @ the cap as written", "    ldr r12, =CAP_OURS         @ the cap as written",
     "ent_watch's bound"),
    ("    ldr r0, =CAP_OURS\n    str r0, [r11, #D_HDR + 4]", "    ldr r0, =CAP1\n    str r0, [r11, #D_HDR + 4]",
     "the Full's push offset"),
    ("    bl fd_cap0                      @", "    nop\n    nop                      @", "no DSP 0 cap"),
    ("    bl fd_clear                     @", "    nop\n    nop                     @", "no CLEAR"),
    ("    beq t_ret                       @ store_idle read the card", "    nop                       @ store_idle read the card",
     "the feed after a store_idle read"),
    ("    bne t_ret                       @ (IDLE and OFF only)", "    b t_ret                       @ (IDLE and OFF only)",
     "no feed in OFF"),
    ("    movs r0, #0\n    str r0, [r11, #D_BUFV]          @ the cycle's READ", "    movs r0, #0\n    nop          @ the cycle's READ",
     "CAPBUF kept across a Full cycle"),
    ("    bic r0, r0, #0x400              @ the feed", "    nop              @ the feed", "lost: DSP 1 not cleared again"),
    ("    cmp r0, r1\n    bne 1f\n    ldr r0, [r10, #SB_FNLITE]", "    cmp r0, r0\n    bne 1f\n    ldr r0, [r10, #SB_FNLITE]",
     "fd_on: no MAGIC check"),
    ("    and r0, r1, #7\n    b 2f", "    and r0, r1, #3\n    orr r0, r0, #4\n    b 2f", "DSP 0's cleared bit ignored"),
    # (not a mutant: fd_dspst's D_CAPPED test for DSP 1 is a guard only: every fd_* call runs after cap_check returned 0,
    # which needs D_CAPPED 1, so "DSP 1 capped without D_CAPPED" is equivalent)
    ("    add r0, r0, #LITE_PLEN\n    mov.w r2, #LITE_NW\n1:  ldr r3, [r0, #-4]!",
     "    mov.w r2, #LITE_NW\n    nop\n1:  ldr r3, [r0], #4", "the payload not reversed"),
    ("    cmp r6, #2\n    bne 0f\n    cmp r0, r1", "    cmp r6, #7\n    bne 0f\n    cmp r0, r1",
     "DSP 0 off not for good"),
    ("    cmp r6, #1\n    bne c0_offv                     @ POOL_CAP", "    cmp r6, r6\n    bne c0_offv                     @ POOL_CAP",
     "a foreign POOL_CAP accepted"),
    ("    bhi c0_late                     @ offset + size > POOL_CAP", "    nop                     @ offset + size > POOL_CAP",
     "DSP 0's late entry"),
    ("    movs r1, #7\n    movs r2, #0\n    bl fd_ldsp", "    movs r1, #0\n    movs r2, #0\n    bl fd_ldsp",
     "DSP 0's reset not seen"),
    ("    beq 6f\n    ldr r0, =POOL_CAP\n    str r0, [r4, #4]", "    nop\n    ldr r0, =POOL_CAP\n    str r0, [r4, #4]",
     "DSP 0 capped over a high entry"),
    ("    cmp r0, #MAX_TRIES\n    blo 4f", "    cmp r0, #100\n    blo 4f", "failed sends never turn d off"),
    ("    movs r0, #0\n    strb r0, [r2, r9]", "    nop\n    nop", "a success does not reset the failures"),
    ("    bne f_ret                       @ the name cache not refilled yet", "    nop                       @ the name cache not refilled yet",
     "no TREADY gate"),
    ("    str r0, [r3, #SB_LDIRTY]", "    nop", "LDIRTY not cleared"),
    ("    ldr r1, [r3, #SB_LSTALE1]\n    orrs r1, r0", "    ldr r1, [r3, #SB_LSTALE1]\n    nop", "DSP 1 not made stale"),
    ("    cmp r0, #T_TAG\n    ite eq\n    moveq r0, #1", "    cmp r0, r0\n    ite eq\n    moveq r0, #1",
     "an unread entry treated as read"),
    ("    cmp r1, #1\n    bne 1f\n    ubfx r3, r0, #4, #2", "    cmp r1, #1\n    blo 1f\n    ubfx r3, r0, #4, #2", "a kind-bits 3 entry fed"),
    ("    bne s_want                      @ mirrored", "    nop                             @ mirrored", "no flag off for a deleted number"),
    ("    bne w_skip", "    nop", "a DSP not ready sent to"),
    ("    beq w_offd                      @ not mirrored", "    nop                      @ not mirrored",
     "flag off when not mirrored"),
    ("    beq w_endd_ret                  @ flag off only", "    nop                  @ flag off only", "data after a delete"),
    ("    str r0, [r2]                    @ mirrored: set only", "    nop                    @ mirrored: set only",
     "LMIR not set"),
    ("    beq w_ret                       @ busy: next tick\n    cmp r0, #LITE_PLEN",
     "    nop                       @ busy: next tick\n    cmp r0, #LITE_PLEN", "-64 treated as a refusal"),
    ("    beq w_nextd                     @ not in this step (not stale", "    nop                             @ not in this step (not stale",
     "a DSP that is not stale sent to"),
    ("    cmp r0, #KIND_PEDAL\n    bne 2f\n1:  ldr r0, =STAGING", "    cmp r0, #KIND_PEDAL\n    nop\n1:  ldr r0, =STAGING",
     "a Full staging pushed"),
    ("    bl fd_res\n    mov.w r8, #1\n    b w_next", "    nop\n    mov.w r8, #1\n    b w_next", "a failed request send not reported"),
    ("    bic r1, r1, #0x80000000\n    str r1, [r10, #SB_LREQ]", "    nop\n    str r1, [r10, #SB_LREQ]",
     "LREQ's bit 31 left set"),
    ("    orr r4, r4, #(1 << 11)", "    orr r4, r4, #(0 << 11)", "DSP 1 never in a step"),
    ("    bic r0, r0, #(3 << 12)\n    str r0, [r10, #SB_LSTEP]\n7:", "    nop\n    nop\n7:",
     "CLEAR keeps the step's sub-step (flag on over lost data)"),
    ("    blx r3\n    cmp r0, #0\n    bne 9f\n    movs r4, #0\n1:  add r3, r10, r4",
     "    blx r3\n    cmp r0, #0\n    nop\n    movs r4, #0\n1:  add r3, r10, r4", "the fold without IR mutex A held"),
    ("    cmp r0, #(ST_IDLE - ST_TPL)\n    bhi 8f", "    cmp r0, #(ST_IDLE - ST_TPL)\n    nop", "CLEAR in any stage"),
    # the DSP 1 split
    ("    ldr r12, =CAP_OURS              @ an entry above POOL_CAP", "    b cc_offeu\n    ldr r12, =CAP_OURS              @ an",
     "reason 2: AFB off as before"),
    ("    movs r2, #(2 | (2 << 4))\n    bl fd_ldsp\n2:  str r6", "    movs r2, #(2 | (2 << 4))\n    nop\n2:  str r6",
     "feed-only cap with DSP 1's feed on"),
    ("    str r6, [r11, #D_CAPV]\n", "    nop\n", "the cap as written not kept"),
    ("    ldreq r0, =CAP_OURS", "    ldreq r0, =POOL_CAP", "a re-cap at POOL_CAP with DSP 1's feed off"),
    ("    movs r1, #0xF3\n    bl fd_ldsp\n1:  ldr r0, =RC_DSP1", "    movs r1, #0xF3\n    nop\n1:  ldr r0, =RC_DSP1",
     "AFB off leaves DSP 1's feed on"),
    ("    moveq r2, #3", "    moveq r2, #5", "AFB's reason 10 not mapped"),
    ("    movls r2, r4", "    movls r2, r2", "AFB's reasons 1 / 2 not mapped"),
    ("    bl fd_isoff\n    beq 1f\n    movs r2, #5", "    bl fd_isoff\n    nop\n    movs r2, #5", "AFB off overwrites DSP 1's reason"),
    # AFB off: DSP 0's feed goes on
    ("    beq 0f                          @ OFF: DSP 0's feed goes on", "    nop                          @ OFF: DSP 0's feed goes on",
     "no CLEAR in OFF"),
    ("0:  bl fd_cap0\n", "0:  movs r0, #0\n", "no DSP 0 cap in OFF"),
    # drops
    ("    bl fd_drop\n", "    movs r0, #0\n", "no drop"),
    ("    bl fd_isoff\n    beq 4f                          @ off already", "    bl fd_isoff\n    nop                          @ off already",
     "a drop's failure overwrites the reason"),
    # an unusable record stalls nothing
    ("    it eq\n    biceq r0, r0, #1", "    it eq\n    moveq r1, r1", "an unusable record ready"),
    ("    ldr r1, [r0]\n    cbz r1, 1f", "    ldr r1, [r0]\n    nop", "no ctx accepted"),
    ("    ldrb r1, [r1, #0x10]\n    cbz r1, 1f", "    ldrb r1, [r1, #0x10]\n    nop", "the valid byte ignored"),
    # S2: the off pass
    ("1:  adds r5, #1\n2:  strh r5", "1:  mov.w r5, #256\n2:  strh r5", "no slot-top pass"),
    ("    it lo\n    movlo r5, r1                    @ starts inside", "    it lo\n    movlo r5, r5                    @ starts inside",
     "an entry starting inside the run ignored"),
    ("    bls 3f                          @ ends at or below lo", "    nop                          @ ends at or below lo",
     "entries below lo counted over it"),
    ("    it hi\n    movhi r12, r2                   @ over lo", "    it hi\n    movhi r12, r12                   @ over lo",
     "an entry over lo not seen"),
    ("    cmp r0, #MAX_TRIES\n    blo 9f                          @ the same target",
     "    cmp r0, #1\n    blo 9f                          @ the same target", "no retry of an off pass send"),
    ("    strb r1, [r0, r6]               @ the tries", "    nop                             @ the tries",
     "the tries not reset on a success"),
    ("    movs r1, #0\n    str r1, [r0]\n    str r1, [r0, #4]", "    movs r1, #0\n    nop\n    str r1, [r0, #4]",
     "LMIR kept after the pass"),
    ("    it hi\n    movhi r5, #128", "    it hi\n    movhi r5, r5", "a run past the table skips slot tops"),
    ("    ldreq r2, =0x20000", "    moveq r2, #0", "no record-not-usable bit"),
    ("    bl cc_target                    @ one rule", "    mov r0, r6                    @ one rule",
     "a reset's re-cap at the old cap"),
    ("    b i_exit                        @ due, nothing read", "    b i_nofeed                        @ due, nothing read",
     "a due poll that read nothing takes the tick (the old routing)"),
    ("    movs r0, #2                     @ LITE: 2 = the Model read", "    movs r0, #1                     @ LITE: 2 = the Model read",
     "a Model read tick also feeds"),
    # S3: the off pass re-armed by a reset
    ("    movs r0, #1\n    bl fd_rearm                     @ DSP 1's feed off", "    movs r0, #1\n    nop                     @ DSP 1's feed off",
     "DSP 1's reset does not re-arm a given-up pass"),
    ("    DSPD\n    bl fd_rearm                     @ off and the word", "    DSPD\n    nop                     @ off and the word",
     "DSP 0's reset while off does not re-arm"),
    ("    str r1, [DD, #D_C0CAP]          @ the word as last seen", "    nop                             @ the word as last seen",
     "DSP 0's word not tracked (re-armed every tick)"),
    ("    beq 9f                          @ finished clean", "    nop                          @ finished clean",
     "a clean pass re-run on every reset"),
    # the sweep: DSP 1's word watched in OFF; the valid byte's edge
    ("    movs r0, #1\n    bl fd_rearm                     @ DSP 1's word rewritten", "    movs r0, #1\n    nop                     @ DSP 1's word rewritten",
     "a reset in OFF does not re-arm DSP 1"),
    ("    str r1, [r11, #D_C1CAP]         @ the word as last seen", "    nop                             @ the word as last seen",
     "DSP 1's word not tracked in OFF (re-armed every tick)"),
    ("    str r0, [r11, #D_C1CAP]         @ DSP 1's word at the off", "    nop                             @ DSP 1's word at the off",
     "OFF's watch not seeded at go_off"),
    ("    mov r0, r4\n    bl fd_rearm                     @ usable again", "    mov r0, r4\n    nop                     @ usable again",
     "the valid byte's return does not re-arm"),
    ("    tst r0, #1\n    beq 2f\n    mov r0, r4\n    bl fd_rearm", "    tst r0, #1\n    nop\n    mov r0, r4\n    bl fd_rearm",
     "every usable tick re-arms (a retry every tick)"),
]


CMD_MUTANTS = [  # (old, new, what) in m4/nam_store_cmd.s's LITE blocks (op 0x4C, INFO 36 / 37): the joint POOL test
    ("    ldr r0, [r5, #SB_WGATE]\n    cmp r0, #1\n    bne d_locked\n    ldr r0, [r5, #SB_LREQ]",
     "    ldr r0, [r5, #SB_WGATE]\n    cmp r0, #1\n    nop\n    ldr r0, [r5, #SB_LREQ]", "POOL while locked"),
    ("    cmp r0, #0\n    blt d_busy\n    VAL r2, 3", "    cmp r0, #0\n    nop\n    VAL r2, 3", "POOL over a pending one"),
    ("    cmp r0, #LITE_PLEN\n    bne d_step", "    cmp r0, #LITE_PLEN\n    nop", "POOL without a complete staging"),
    ("    orr r0, r0, r1, lsl #8\n    orr r0, r0, r2, lsl #12", "    orr r0, r0, r1, lsl #9\n    orr r0, r0, r2, lsl #12",
     "LREQ's mask misplaced"),
    ("    orr r0, r0, #0x80000000\n    movs r1, #0", "    nop\n    movs r1, #0", "LREQ without bit 31"),
    ("    cmp r0, #2\n    bhi vr_bad\n    VAL r0, 3", "    cmp r0, #3\n    bhi vr_bad\n    VAL r0, 3", "mask 4 accepted"),
    ("    VAL r0, 3\n    cmp r0, #2\n    bhi vr_bad", "    VAL r0, 3\n    cmp r0, #3\n    bhi vr_bad", "action 3 accepted"),
    ("    movs r1, #33                    @ the entries below", "    movs r1, #31                    @ the entries below",
     "INFO's map count"),
    ("    ldr r4, =RC_DSP1\n    ldr r2, [r4, #4]", "    ldr r4, =RC_DSP0\n    ldr r2, [r4, #4]", "INFO 36: DSP 1's capacity"),
    ("    it hi\n    movhi r2, r1\n    adds r3, #16", "    nop\n    mov r2, r1\n    adds r3, #16", "INFO 36: the highest end"),
    ("    .byte SB_LCNT, SB_LFAIL, SB_LDSP", "    .byte SB_LCNT, SB_LCNT, SB_LDSP", "INFO 37's words"),
]


def run_cmd_mutants():
    import test_store_emmc as TS
    src = open(NS.PARTS["cmd"]["src"], encoding="ascii").read()
    survived = []
    for i, (old, new, what) in enumerate(CMD_MUTANTS):
        assert src.count(old) == 1, (i, what, src.count(old))
        TS.MOD.clear()
        TS.MOD.update(cmd=NS.assemble("cmd", source=src.replace(old, new), lite=True), lite=True)
        killer = None
        try:
            test_joint_pool_op_no_card_write()
        except Exception as e:                             # noqa: BLE001
            killer = f"{type(e).__name__}: {str(e)[:60]}"
        finally:
            TS.MOD.clear()
        print(f"cmd mutant {i} ({what}): " + (f"killed: {killer}" if killer else "SURVIVED"), flush=True)
        if not killer:
            survived.append(what)
    print(f"{len(CMD_MUTANTS) - len(survived)} of {len(CMD_MUTANTS)} cmd mutants killed")
    return not survived


def run_mutants(names=None):
    src = open(A.SRC, encoding="ascii").read()
    tests = [t for t in TESTS if not t.__name__.startswith(("test_joint", "test_host")) and t.__name__ != "test_constants"]
    survived = []
    for i, (old, new, what) in enumerate(MUTANTS):
        if names and str(i) not in names:
            continue
        assert src.count(old) == 1, (i, what, src.count(old))
        code = A.assemble(lite=True, source_text=src.replace(old, new))
        MUT["code"] = code
        killer = None
        try:
            for t in tests:
                try:
                    t()
                except Exception as e:                     # noqa: BLE001  (a failure of any kind kills it)
                    killer = f"{t.__name__}: {type(e).__name__}"
                    break
        finally:
            MUT.clear()
        print(f"mutant {i} ({what}): " + (f"killed: {killer}" if killer else "SURVIVED"), flush=True)
        if not killer:
            survived.append(what)
    print(f"{len(MUTANTS) - len(survived)} of {len(MUTANTS)} killed" + (f"; survived: {survived}" if survived else ""))
    return not survived


VERSION_MUTANTS = [  # (old, new, what): the per-DSP rule's code (#76 part 3), against the test_joint_versions_* tests
    ("    ldr r1, [r2, r4]\n    orrs r1, r0\n    str r1, [r2, r4]", "    nop\n    nop\n    nop", "LDIRTY not into VSCAN"),
    ("    clz r1, r1\n    rsb r1, r1, #31", "    rbit r1, r1\n    clz r1, r1", "the heaviest type sets the limit"),
    ("4:  cmp r3, r1\n    beq 5f", "4:  cmp r3, r1\n    nop", "file n not first at a tie"),
    ("    movne r0, #5                    @ a Pedal block", "    movne r0, #1                    @ a Pedal block",
     "a Pedal alone: file n"),
    ("    bne 2b                          @ a Pedal beside", "    nop                             @ a Pedal beside",
     "a Pedal beside several Lites: the Lite rule"),
    ("5:  strb r0, [r2, r6]\n    b w_next", "5:  nop\n    b w_next", "PMIR not kept"),
    ("    cbz r1, 5f\n    ldr r3, [r10, #SB_FNVREAD]", "    b 5f\n    ldr r3, [r10, #SB_FNVREAD]", "always file n"),
    ("4:  lsrs r2, r7, #4\n    lsls r2, r2, #3", "4:  movs r2, #0\n    lsls r2, r2, #3", "every block on DSP 0"),
    ("    beq 71f", "    b 71f", "a type change stales nothing"),
    ("    cmn r0, #65\n    beq 6f", "    cmn r0, #65\n    nop", "-65: one number at a time"),
    ("    cmp r3, r1\n    beq 1f\n    movs r0, #SB_LSTALE0", "    cmp r3, r1\n    b 1f\n    movs r0, #SB_LSTALE0",
     "a mask change stales nothing"),
    ("    cmp r0, #768\n    bne 5f", "    cmp r0, #772\n    bne 5f", "the Pedal's id"),
    ("    beq 7f                          @ no NAM", "    beq 2f                          @ no NAM", "no NAM block: file n or nothing"),
    ("    tst r2, #(1 << 4)\n    itt ne", "    tst r2, #0xFF\n    itt ne", "a Pedal alone without a Pedal's: nothing"),
    ("    popne {r4, r5, pc}\n    cmp r3, #3\n    beq 5f", "    popne {r4, r5, pc}\n    cmp r3, #3\n    nop",
     "a Pedal alone, file n a Pedal: the number's Lite"),
    ("    tst r5, #7\n    bne 8f", "    nop\n    nop", "a Lite block: a Pedal's net"),
    ("    tst r0, #T_VER\n    bne 1f", "    tst r0, #T_VER\n    nop", "a version's entry taken for file n"),
    ("    beq 9f\n    tst r5, #8", "    nop\n    tst r5, #8", "one Lite type: a lighter version"),
    ("9:  cmp r3, r1                      @ one Lite type: file n, its own\n    beq 5b", "9:  cmp r3, r1\n    nop", "one Lite type: its own file n left out"),
    ("    beq 91f\n    cmp r3, #3\n    beq 5b", "    beq 91f\n    cmp r3, #3\n    nop", "a Pedal beside a Lite: file n, a Pedal's, left out"),
    ("    and r5, r5, r2, lsr #4", "    mov.w r5, #0", "a Pedal beside a Lite: place 4 left out"),
]


def run_version_mutants(names=None):
    src = open(A.SRC, encoding="ascii").read()
    tests = [t for t in TESTS if t.__name__.startswith("test_joint_versions")]
    survived = []
    for i, (old, new, what) in enumerate(VERSION_MUTANTS):
        if names and str(i) not in names:
            continue
        assert src.count(old) == 1, (i, what, src.count(old))
        MUT["code"] = A.assemble(lite=True, source_text=src.replace(old, new))
        killer = None
        try:
            for t in tests:
                try:
                    t()
                except Exception as e:                     # noqa: BLE001
                    killer = f"{t.__name__}: {type(e).__name__}"
                    break
        finally:
            MUT.clear()
        print(f"version mutant {i} ({what}): " + (f"killed: {killer}" if killer else "SURVIVED"), flush=True)
        if not killer:
            survived.append(what)
    print(f"{len(VERSION_MUTANTS) - len(survived)} of {len(VERSION_MUTANTS)} killed" +
          (f"; survived: {survived}" if survived else ""))
    return not survived


HOST_MUTANTS = [  # (old, new, what): text replacements in m4/nam_afb.s's host paths (FULL 0), release and twin
    ("    bmi 1f                          @ a failed boot step", "    nop                             @ a failed boot step",
     "the boot hook runs after a failed boot step"),
    ("    blx r3                          @ nc_init:", "    nop                             @ nc_init:", "no nc_init"),
    ("    bl afb_init\n1:  mov r0, r4", "    nop\n    nop\n1:  mov r0, r4", "no listener"),
    ("1:  mov r0, r4                      @ the three displaced", "1:  movs r0, #0                     @ the three displaced",
     "the boot function's result lost"),
    ("    movs r2, #(D_SIZE / 4)          @ every word of the host's", "    movs r2, #(D_SIZE / 4 - 2)",
     "init leaves the host's last words"),
    ("    str r1, [r4, #8]                @ the handler: afb_tick\n    movs r1, #3",
     "    str r1, [r4, #8]                @ the handler: afb_tick\n    movs r1, #2", "the listener's class"),
    ("    beq t_ret                       @ nothing before the app has started",
     "    nop                             @ nothing before the app has started", "the tick before APP_STARTED"),
    ("    bne t_ret                       @ DSP d's cap worked", "    nop                             @ DSP d's cap worked",
     "a cap and more work in one tick"),
    ("    movs r4, #0\n1:  mov r0, r4\n    bl fd_cap", "    movs r4, #1\n1:  mov r0, r4\n    bl fd_cap", "DSP 0 never capped"),
    ("    cmp r4, #2\n    blo 1b\n    bl fd_clear", "    cmp r4, #1\n    blo 1b\n    bl fd_clear", "DSP 1 never capped"),
    ("    bne t_ret                       @ a CLEAR sent (or failed)", "    nop                             @ a CLEAR sent (or failed)",
     "a CLEAR and more work in one tick"),
    ("    movs r0, #1\n    bl idle_call\n    cmp r0, #1\n    beq t_ret                       @ store_idle(1) read",
     "    movs r0, #0\n    bl idle_call\n    cmp r0, #1\n    beq t_ret                       @ store_idle(1) read",
     "store_idle(0)"),
    ("    beq t_ret                       @ store_idle(1) read the card", "    nop                             @ store_idle(1) read the card",
     "the feed in a tick that read the card"),
    ("    bl fd_feed\nt_ret:", "    nop\n    nop\nt_ret:", "no feed"),
    ("    ldrne \\reg, =RC_DSP1", "    ldrne \\reg, =RC0", "fd_cap(1) on DSP 0's record"),
    ("    mov r7, r0\n    add r8, r11, r0, lsl #2", "    mov r7, r0\n    add r8, r11, #0", "the two DSPs share fd_cap's words"),
    (".if !FULL\n    lsls r2, r7, #3\n    lsrs r6, r2\n.endif\n    and r6, r6, #3                  @ DSP 0's cap state",
     "    and r6, r6, #3                  @ DSP 0's cap state", "fd_cap(1) reads DSP 0's cap state"),
    ("    mov r0, r7\n.endm\nfd_cap:", "    movs r0, #0\n.endm\nfd_cap:", "fd_cap(1)'s state written to DSP 0's byte"),
    ("    strh r0, [r10, #SB_LCNT]", "    str r0, [r10, #SB_LCNT]", "the twin's count runs into its DSP bytes"),
    ("    ldrb r1, [r0, r7]\n    adds r1, #1\n    strb r1, [r0, r7]", "    ldrb r1, [r0, r7]\n    nop\n    strb r1, [r0, r7]",
     "the twin's flag-on count"),
    ("    add r0, r10, #(SB_LCNT + 2)     @ the host's debug twin", "    add r0, r10, #(SB_LCNT + 3)     @ the host's debug twin",
     "the twin's flag-on count in the wrong byte"),
    ("    lsls r0, r0, #3                 @ the host: DSP 1's cap", "    movs r0, #0                     @ the host: DSP 1's cap",
     "fd_dspst(1) answers DSP 0's state"),
    ("    ldr r0, =KEY\n.endif", "    ldr r0, =POOL_CAP\n.endif", "the 0x11 key"),
    # the cap's own rule (fd_cap0's body, shared with the lite variant) as the host runs it for either DSP
    ("    bl entries_ok                   @ (CAP1 = POOL_CAP)\n    cmp r0, #0\n    beq 6f",
     "    bl entries_ok                   @ (CAP1 = POOL_CAP)\n    cmp r0, #0\n    nop", "capped over an entry above POOL_CAP"),
    ("6:  bl rc_unlock\n    movs r0, #2", "6:  bl rc_unlock\n    movs r0, #3", "the reason of an entry above POOL_CAP at the cap"),
    ("    bhi c0_late                     @ offset + size > POOL_CAP", "    nop                             @ offset + size > POOL_CAP",
     "a later entry above POOL_CAP not seen"),
    ("    ldr r12, =CAP1\nentries_okb:", "    ldr r12, =CAP_OURS\nentries_okb:", "entries_ok's bound 0x3FCB00"),
    ("    cmp r5, r0\n    bne c0_offv", "    cmp r5, r0\n    nop", "another capacity value capped"),
]


def run_host_mutants(names=None):
    """Each HOST_MUTANTS entry assembled as the host and as its twin; the host's tests here and test_store_tick's."""
    import test_store_tick as TK
    src = open(A.SRC, encoding="ascii").read()
    tests = [t for t in TESTS if t.__name__.startswith("test_host") and t.__name__ != "test_host_assembles"] + TK.TESTS
    survived = []
    for i, (old, new, what) in enumerate(HOST_MUTANTS):
        if names and str(i) not in names:
            continue
        assert src.count(old) == 1, (i, what, src.count(old))
        codes = {d: A.assemble(host=True, debug=d, source_text=src.replace(old, new)) for d in (False, True)}
        assert any(codes[d][0] != A.load(host=True, debug=d)[0] for d in codes), (i, what, "no byte changed")
        MUT["host"] = codes
        TK.MOD.update(codes)
        killer = None
        try:
            for t in tests:
                try:
                    t()
                except Exception as e:                     # noqa: BLE001  (a failure of any kind kills it)
                    killer = f"{t.__name__}: {type(e).__name__}"
                    break
        finally:
            MUT.clear()
            TK.MOD.clear()
        print(f"host mutant {i} ({what}): " + (f"killed: {killer}" if killer else "SURVIVED"), flush=True)
        if not killer:
            survived.append(what)
    print(f"{len(HOST_MUTANTS) - len(survived)} of {len(HOST_MUTANTS)} host mutants killed"
          + (f"; survived: {survived}" if survived else ""))
    return not survived


def main(argv):
    if "--version-mutants" in argv:
        sys.exit(0 if run_version_mutants([a for a in argv if a.isdigit()]) else 1)
    if "--host-mutants" in argv:
        sys.exit(0 if run_host_mutants([a for a in argv if not a.startswith("--")]) else 1)
    if "--cmd-mutants" in argv:
        sys.exit(0 if run_cmd_mutants() else 1)
    if "--mutants" in argv:
        ok = run_mutants([a for a in argv if not a.startswith("--")])
        sys.exit(0 if ok else 1)
    names = [a for a in argv if not a.startswith("--")]
    failed = 0
    for t in TESTS:
        if names and t.__name__ not in names:
            continue
        try:
            t()
            print(f"PASS {t.__name__}", flush=True)
        except Skip as e:
            print(f"SKIP {t.__name__}: {e}")
        except Exception:                                   # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc(limit=6)
    print("failed:", failed)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
