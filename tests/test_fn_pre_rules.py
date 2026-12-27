"""NAM Full's budget pre-hook PRE (helix-floor/floor/fullnam_cost.build_fn6a) on synthetic DSP structs, in unicorn: rules S1
(no third amp-type block by a replace in place on C1 while the DSP would hold a NAM Full or Lite) and S2 (no Lite Amp+Cab
beside Full on DSP 0: S2-L greys / refuses the Lite's non-plain-amp items, S2-F greys / refuses Full while DSP 0 holds a
Lite in an amp + cab record), with the controls that stay as they were and preset loads (C2), which are never refused.

Each case runs on PRE built with the rules (fullnam_cost.PRE_S1S2, the default) and without them (the PRE they were
added to), with the blocks in the DSP's normal records and again with the amp-type blocks in its three big records.
The callers are modelled as PRE sees them: the availability pass (fp = the struct, the browser item at sp + 0x38, the
replaced block's descriptor at sp + 0x60), C1 (the editor insert: the descriptor in the move check's r8, the replaced
record at the caller's sp + 0x14) and C2 (preset load: the descriptor in r6). "pass" = PRE went on to HOOK (stock's
budget then decides), "no" = PRE refused (r0 = 0).

The Lite kind (NAM A2 Lite, Lite 16, Lite 14, Pedal: PRE's L) runs on PRE built with the layer blocks' and the
Pedal's symbols (made up here), with fullnam_cost.PRE_LAYERS_BESIDE_FULL False and True, and its cases again on PRE
that knows A2 Lite alone (the three are other blocks to it). Each Lite-kind case runs with x_replace (Pedal -> Full in
place: every build) and without it (an X the Full replaces still refuses it)."""
import hashlib
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R6, UC_ARM_REG_R11, UC_ARM_REG_LR, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "helix-floor/floor"))
import arm_guards as ag  # noqa: E402
import fn1_arm_facts as F  # noqa: E402
import fullnam_cost as C  # noqa: E402

SYMS = (F.FN6A_SYMBOLS["full"], F.FN6A_SYMBOLS["engine"], F.FN6A_SYMBOLS["lite"])
FULL, ENG, LITE = SYMS
AMP_SYM, GAIN_SYM = 0x2000, 0x3000            # a stock amp's and a stock Gain block's model symbols (made up)
BASE, HOOK = 0x10011AE8, ag.CAVE              # PRE in the tables' hole; HOOK's entry (a stub here)
ST0, DESC, STK = 0x20000000, 0x20030000, 0x20040000


LY16, LY14, PED = 0x10A1, 0x10A2, 0x10A3     # NAM Lite 16 / Lite 14 / Pedal's symbols (made up: PRE takes them by name)


def build(s1s2):
    a = C.build_fn6a(BASE, HOOK, *SYMS, lites_with_full=1, s1s2=s1s2)
    return a, a.assemble()


def build_l(layers_beside_full, x_replace=False):
    """PRE that knows the whole Lite kind (380, 516, 572, 768), with the layer blocks beside Full or not, and with the
    X a Full replaces left out (x_replace) or not."""
    a = C.build_fn6a(BASE, HOOK, *SYMS, lites_with_full=1, layer_symbols=(LY16, LY14), pedal_symbol=PED,
                     layers_beside_full=layers_beside_full, x_replace=x_replace)
    return a, a.assemble()


CODE = {s: build(s)[1] for s in (False, True)}
CODE.update({("l", s): build_l(s)[1] for s in (False, True)})
CODE.update({("lr", s): build_l(s, True)[1] for s in (False, True)})


def run(s1s2, d0, d1, new, dsp=0, caller="c1", replace=None, stale=None, big=False):
    """d0 / d1: the blocks in use on DSP 0 / 1, [(type, symbol)]; new: the new block (type, symbol); replace: the index
    of the target DSP's block it replaces, or None (an empty position); stale: the index of a block whose record the
    caller's stack slot C1 reads holds on the availability pass / C2 (stack contents those callers do not define); big:
    the amp-type blocks in the DSP's three big records. -> "pass" (HOOK reached) or "no" (PRE refused)."""
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for b, n in ((0x10011000, 0x1000), (0x20000000, 0x42000), (0x28100000, 0x100000)):
        mu.mem_map(b, n)
    mu.mem_write(BASE, CODE[s1s2])
    mu.mem_write(HOOK, bytes.fromhex("00bf00bf"))
    recs = {}
    for k, blocks in ((0, d0), (1, d1)):
        s = ST0 + k * ag.DSP_STRUCT
        mu.mem_write(s, bytes([k]))
        mu.mem_write(s + F.N_FX_OFF, bytes([max(1, len(blocks))]))
        nb = nn = 0
        for i, (ty, sym) in enumerate(blocks):
            if big and ty in (0x10, 0x11, 0x12, 0x21):
                r, nb = s + F.REC_OFF(13 + nb), nb + 1
            else:
                r, nn = s + F.REC_OFF(nn), nn + 1
            assert nb <= 3 and nn <= F.N_FX
            mu.mem_write(r + 0x24, struct.pack("<I", 1))
            mu.mem_write(r + 0x28, bytes([ty]))
            mu.mem_write(r + C.REC_SYM_OFF, struct.pack("<I", sym))
            recs[(k, i)] = r
    mu.mem_write(DESC, bytes([new[0], 0, 0, 0]) + struct.pack("<I", new[1]))
    sp, frame = STK + 0x1000, bytearray(0x200)
    if caller == "avail":
        lr = ag.AVAIL_RET
        struct.pack_into("<I", frame, C.AV_ITEM, DESC)
        if replace is not None:
            r = recs[(dsp, replace)]
            frame[C.AV_REPL:C.AV_REPL + 8] = bytes(mu.mem_read(r + 0x28, 1)) + b"\0\0\0" + bytes(mu.mem_read(r + 0x54, 4))
        mu.reg_write(UC_ARM_REG_R11, ST0 + dsp * ag.DSP_STRUCT)
    else:
        lr = ag.MOVE_RET
        struct.pack_into("<I", frame, C.MV_RET, ag.C1_RET if caller == "c1" else ag.C2_RET)
        struct.pack_into("<I", frame, C.MV_R8, DESC)
        struct.pack_into("<I", frame, C.MV_R6, DESC)
        mu.reg_write(UC_ARM_REG_R6, ST0 + dsp * ag.DSP_STRUCT)
    rec = replace if caller == "c1" else stale
    struct.pack_into("<I", frame, C.MV_C1_REC, recs[(dsp, rec)] if rec is not None else 0)
    mu.mem_write(sp, bytes(frame))
    mu.reg_write(UC_ARM_REG_SP, sp)
    mu.reg_write(UC_ARM_REG_R0, dsp)
    mu.reg_write(UC_ARM_REG_R1, 1000)
    mu.reg_write(UC_ARM_REG_LR, lr)
    end = []

    def stop(uc, addr, size, _):
        if addr in (HOOK, lr & ~1):
            end.append(addr)
            uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, stop)
    mu.emu_start(BASE | 1, 0, count=20000)
    assert end, "PRE did not return"
    if end[0] == HOOK:
        return "pass"
    assert mu.reg_read(UC_ARM_REG_R0) == 0
    return "no"


A, G, Fu, L = (0x11, AMP_SYM), (0x05, GAIN_SYM), (0x11, FULL), (0x11, LITE)
L21, L12, AC = (0x21, LITE), (0x12, LITE), (0x21, AMP_SYM)
D = (0x07, 0x4000)                            # a Delay (not an amp type)
# (name, DSP 0's blocks, DSP 1's, the new block, run's options, without the rules, with them)
CASES = [
    ("S1: Full + amp + Gain, Gain -> Lite (C1)", [Fu, A, G], [], L, dict(replace=2), "pass", "no"),
    ("S1: amp + Lite + Gain, Gain -> Full (C1)", [A, L, G], [], Fu, dict(replace=2), "pass", "no"),
    ("S1: Full + Lite + Gain, Gain -> amp (C1)", [Fu, L, G], [], A, dict(replace=2), "pass", "no"),
    ("S1: Full + Lite + Gain, Gain -> stock amp + cab (C1)", [Fu, L, G], [], AC, dict(replace=2), "pass", "no"),
    ("S1: Full + Lite + Gain + engine, Gain -> amp (C1)", [Fu, L, G], [(0x11, ENG)], A, dict(replace=2), "pass", "no"),
    ("S1: Lite + Gain on DSP 1 with an amp, Gain -> amp (C1)", [], [A, L, G], A, dict(dsp=1, replace=2), "pass", "no"),
    # a DSP a preset load left over the limit: only a replace that adds an amp-type block is refused
    ("over the limit: Full + amp + Lite + Gain, Gain -> Delay (C1)", [Fu, A, L, G], [], D, dict(replace=3), "pass", "pass"),
    ("over the limit: DSP 1 amp + amp + Lite + Gain, Gain -> Delay (C1)", [], [A, A, L, G], D, dict(dsp=1, replace=3),
     "pass", "pass"),
    ("over the limit: Full + amp + Lite + Gain, Gain -> amp (C1)", [Fu, A, L, G], [], A, dict(replace=3), "pass", "no"),
    ("over the limit: DSP 1 amp + amp + Lite + Gain, Gain -> amp (C1)", [], [A, A, L, G], A, dict(dsp=1, replace=3),
     "pass", "no"),
    ("over the limit: Full + amp + Lite, amp -> amp (C1: no block added)", [Fu, A, L], [], A, dict(replace=1), "pass", "pass"),
    ("over the limit: Full + amp + Lite, amp -> Gain (C1: fewer)", [Fu, A, L], [], G, dict(replace=1), "pass", "pass"),
    ("over the limit: Full + amp + Lite, amp -> Delay (C1: fewer)", [Fu, A, L], [], D, dict(replace=1), "pass", "pass"),
    ("Full + amp, amp -> Lite (C1: still 2)", [Fu, A], [], L, dict(replace=1), "pass", "pass"),
    ("Full + Gain, Gain -> amp (C1: 2)", [Fu, G], [], A, dict(replace=1), "pass", "pass"),
    ("Full + Lite + Gain, Gain -> Gain (C1)", [Fu, L, G], [], G, dict(replace=2), "pass", "pass"),
    ("stock only: amp + amp + Gain, Gain -> amp (C1)", [A, A, G], [], A, dict(replace=2), "pass", "pass"),
    ("Full + amp, add Lite at an empty position (C1)", [Fu, A], [], L, dict(), "pass", "pass"),
    ("Full + amp + Gain, add Lite at an empty position (avail)", [Fu, A, G], [], L, dict(caller="avail", stale=2),
     "pass", "pass"),
    ("C2: Full + amp + Gain, Lite loaded", [Fu, A, G], [], L, dict(caller="c2", stale=2), "pass", "pass"),
    ("S2-L: Full, Lite Amp+Cab 0x21 (avail)", [Fu], [], L21, dict(caller="avail"), "pass", "no"),
    ("S2-L: Full, Lite Amp+Cab 0x12 (C1, empty position)", [Fu], [], L12, dict(), "pass", "no"),
    ("S2-L: Full + Gain, Gain -> Lite Amp+Cab 0x21 (C1)", [Fu, G], [], L21, dict(replace=1), "pass", "no"),
    ("S2-L: Full, Lite plain amp (avail)", [Fu], [], L, dict(caller="avail"), "pass", "pass"),
    ("S2-L: no Full, Lite Amp+Cab (avail)", [A], [], L21, dict(caller="avail"), "pass", "pass"),
    ("S2-L: Full -> Lite Amp+Cab (C1: no Full left)", [Fu], [], L21, dict(replace=0), "pass", "pass"),
    ("C2: Full, Lite Amp+Cab 0x21 loaded", [Fu], [], L21, dict(caller="c2"), "pass", "pass"),
    ("S2-F: Lite 0x21 on DSP 0, add Full (avail)", [L21], [], Fu, dict(caller="avail"), "pass", "no"),
    ("S2-F: Lite 0x12 on DSP 0, add Full (C1)", [L12], [], Fu, dict(), "pass", "no"),
    ("S2-F: Lite 0x21 -> Full (C1, strict)", [L21], [], Fu, dict(replace=0), "pass", "no"),
    ("S2-F: Lite 0x11 on DSP 0, add Full (avail)", [L], [], Fu, dict(caller="avail"), "pass", "pass"),
    ("S2-F: stock amp + cab on DSP 0, add Full (avail)", [AC], [], Fu, dict(caller="avail"), "pass", "pass"),
    ("C2: Lite 0x21 on DSP 0, Full loaded", [L21], [], Fu, dict(caller="c2"), "pass", "pass"),
]
IDS = [c[0] for c in CASES]


@pytest.mark.parametrize("big", [False, True], ids=["normal records", "big records"])
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_rules(case, big):
    name, d0, d1, new, kw, without, want = case
    assert run(True, d0, d1, new, big=big, **kw) == want, name


@pytest.mark.parametrize("big", [False, True], ids=["normal records", "big records"])
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_same_cases_without_the_rules(case, big):
    """The rig's teeth: PRE without S1 / S2 passes every case to HOOK."""
    name, d0, d1, new, kw, without, want = case
    assert run(False, d0, d1, new, big=big, **kw) == without, name


def test_the_rules_are_on_by_default_and_cost_204_bytes():
    assert C.PRE_S1S2 is True
    assert (len(CODE[False]), len(CODE[True])) == (580, 784)


def test_check_fn6a_pins_the_rules():
    """check_fn6a finds S1's call and limit, S2-L's type test and S2-F's record test in a PRE built with them, and
    refuses a PRE built without them as one with them."""
    a, code = build(True)
    C.check_fn6a(a, code, 1)
    a0, code0 = build(False)
    C.check_fn6a(a0, code0, 1, s1s2=False)
    with pytest.raises(AssertionError):
        C.check_fn6a(a0, code0, 1, s1s2=True)


# ---- the Lite kind: NAM A2 Lite (380), NAM Lite 16 (516), NAM Lite 14 (572) and NAM Pedal (768) run in the Lite
# kernel's slots, so PRE counts all four as L: one beside a Full on DSP 0 (LITES_WITH_FULL), none on DSP 1 beside the
# engine or while DSP 0 holds a Full, any mix on a DSP without a Full (the budget decides). Beside a Full only A2 Lite,
# and with C.PRE_LAYERS_BESIDE_FULL also Lite 16 / Lite 14; the Pedal never. Preset loads (C2) are never refused.
P, L6, L4, E = (0x11, PED), (0x11, LY16), (0x11, LY14), (0x11, ENG)
L6_21 = (0x21, LY16)
# (name, DSP 0's blocks, DSP 1's, the new block, run's options, PRE without the Lite kind (the three are other
# blocks to it), the layers not beside Full, the layers beside Full (the tree's value))
LCASES = [
    ("Full, add Pedal (avail)", [Fu], [], P, dict(caller="avail"), "pass", "no", "no"),
    ("Full, add Pedal (C1)", [Fu], [], P, dict(), "pass", "no", "no"),
    ("Full + Gain, Gain -> Pedal (C1)", [Fu, G], [], P, dict(replace=1), "pass", "no", "no"),
    ("Full, add Lite 16 (avail)", [Fu], [], L6, dict(caller="avail"), "pass", "no", "pass"),
    ("Full, add Lite 16 (C1)", [Fu], [], L6, dict(), "pass", "no", "pass"),
    ("Full, add Lite 14 (C1)", [Fu], [], L4, dict(), "pass", "no", "pass"),
    ("Full + A2 Lite, add Lite 16 (C1: two Lite-kind)", [Fu, L], [], L6, dict(), "pass", "no", "no"),
    ("Full + A2 Lite, add Lite 14 (avail: two Lite-kind)", [Fu, L], [], L4, dict(caller="avail"), "pass", "no", "no"),
    ("Full + Lite 16 (loaded), add A2 Lite (avail: two Lite-kind)", [Fu, L6], [], L, dict(caller="avail"),
     "pass", "no", "no"),
    ("Full + Lite 16, add Lite 14 (C1: two Lite n)", [Fu, L6], [], L4, dict(), "pass", "no", "no"),
    ("Full + Lite 14, add Lite 16 (avail: two Lite n)", [Fu, L4], [], L6, dict(caller="avail"), "pass", "no", "no"),
    ("Full, A2 Lite -> Lite 16 (C1: still one)", [Fu, L], [], L6, dict(replace=1), "pass", "no", "pass"),
    ("Full, Lite 16 -> Pedal (C1)", [Fu, L6], [], P, dict(replace=1), "pass", "no", "no"),
    ("Full -> Pedal (C1: no Full left)", [Fu], [], P, dict(replace=0), "pass", "pass", "pass"),
    ("S2-L: Full, Lite 16 Amp+Cab 0x21 (avail)", [Fu], [], L6_21, dict(caller="avail"), "pass", "no", "no"),
    ("no Full: Pedal on DSP 0, add Lite 14 (C1)", [P], [], L4, dict(), "pass", "pass", "pass"),
    ("no Full: Lite 14 on DSP 0, add Pedal (avail)", [L4], [], P, dict(caller="avail"), "pass", "pass", "pass"),
    ("no Full: amp + Lite 16 on DSP 0, add Lite 14 (C1)", [A, L6], [], L4, dict(), "pass", "pass", "pass"),
    ("Pedal on DSP 1, add Pedal on DSP 1 (C1)", [], [P], P, dict(dsp=1), "pass", "pass", "pass"),
    ("Pedal on DSP 1, add Pedal on DSP 1 (avail)", [], [P], P, dict(dsp=1, caller="avail"), "pass", "pass", "pass"),
    ("no Full: Pedal on DSP 1, add Lite 14 on DSP 1 (C1)", [], [P], L4, dict(dsp=1), "pass", "pass", "pass"),
    ("no Full: Pedal on DSP 1, add Lite 14 on DSP 1 (avail)", [], [P], L4, dict(dsp=1, caller="avail"),
     "pass", "pass", "pass"),
    ("engine on DSP 1, add Pedal on DSP 1 (C1)", [], [E], P, dict(dsp=1), "pass", "no", "no"),
    ("engine on DSP 1, add Lite 16 on DSP 1 (avail)", [], [E], L6, dict(dsp=1, caller="avail"), "pass", "no", "no"),
    ("Full on DSP 0, add Pedal on DSP 1 (C1)", [Fu], [], P, dict(dsp=1), "pass", "no", "no"),
    ("Full on DSP 0, add Lite 16 on DSP 1 (C1)", [Fu], [], L6, dict(dsp=1), "pass", "no", "no"),
    ("Pedal on DSP 0, add Full (avail)", [P], [], Fu, dict(caller="avail"), "pass", "no", "no"),
    ("Pedal on DSP 0, add Full (C1)", [P], [], Fu, dict(), "pass", "no", "no"),
    ("Pedal + Gain on DSP 0, Gain -> Full (C1)", [P, G], [], Fu, dict(replace=1), "pass", "no", "no"),
    ("Pedal -> Full (C1: the Pedal goes)", [P], [], Fu, dict(replace=0), "pass", "pass", "pass"),
    ("Pedal -> Full (avail: the Pedal goes)", [P], [], Fu, dict(caller="avail", replace=0), "pass", "pass", "pass"),
    ("Pedal -> Full (avail, C1's slot stale on another Pedal)", [P, G, P], [], Fu,
     dict(caller="avail", replace=0, stale=2), "pass", "no", "no"),
    ("Pedal + Pedal, one -> Full (C1: the other stays)", [P, P], [], Fu, dict(replace=1), "pass", "no", "no"),
    ("Pedal + Pedal, one -> Full (avail: the other stays)", [P, P], [], Fu, dict(caller="avail", replace=0),
     "pass", "no", "no"),
    ("Pedal + Gain, Pedal -> Full (C1)", [P, G], [], Fu, dict(replace=0), "pass", "pass", "pass"),
    ("Pedal on DSP 0 and DSP 1, DSP 0's -> Full (C1: rule G)", [P], [P], Fu, dict(replace=0), "no", "no", "no"),
    ("Pedal -> Full (avail), Pedal on DSP 1 (rule G)", [P], [P], Fu, dict(caller="avail", replace=0),
     "no", "no", "no"),
    ("Pedal + Lite 16 0x21, Pedal -> Full (C1: S2-F)", [P, L6_21], [], Fu, dict(replace=0), "pass", "no", "no"),
    ("Pedal + A2 Lite, Pedal -> Full (C1: one Lite beside)", [P, L], [], Fu, dict(replace=0), "pass", "pass", "pass"),
    ("Lite 16 on DSP 0, add Full (avail)", [L6], [], Fu, dict(caller="avail"), "pass", "no", "pass"),
    ("Lite 14 on DSP 0, add Full (C1)", [L4], [], Fu, dict(), "pass", "no", "pass"),
    ("S2-F: Lite 16 0x21 on DSP 0, add Full (avail)", [L6_21], [], Fu, dict(caller="avail"), "pass", "no", "no"),
    ("Lite 16 + A2 Lite on DSP 0, add Full (avail: two Lite-kind)", [L6, L], [], Fu, dict(caller="avail"),
     "pass", "no", "no"),
    ("rule G: Pedal on DSP 1, add Full (avail)", [], [P], Fu, dict(caller="avail"), "no", "no", "no"),
    ("S1: Full + amp + Gain, Gain -> Lite 16 (C1)", [Fu, A, G], [], L6, dict(replace=2), "no", "no", "no"),
    ("S1: amp + Pedal + Gain on DSP 1, Gain -> amp (C1)", [], [A, P, G], A, dict(dsp=1, replace=2),
     "pass", "no", "no"),
    ("C2: Full, Pedal loaded", [Fu], [], P, dict(caller="c2"), "pass", "pass", "pass"),
    ("C2: Full + A2 Lite, Lite 16 loaded", [Fu, L], [], L6, dict(caller="c2"), "pass", "pass", "pass"),
    ("C2: Pedal on DSP 0, Full loaded", [P], [], Fu, dict(caller="c2"), "pass", "pass", "pass"),
    ("C2: engine on DSP 1, Pedal loaded on DSP 1", [], [E], P, dict(dsp=1, caller="c2"), "pass", "pass", "pass"),
]
LIDS = [c[0] for c in LCASES]
# The cases a PRE without x_replace refuses: a Full replacing the X it would sit beside
STRICT = {"Pedal -> Full (C1: the Pedal goes)", "Pedal -> Full (avail: the Pedal goes)",
          "Pedal + Gain, Pedal -> Full (C1)", "Pedal + A2 Lite, Pedal -> Full (C1: one Lite beside)"}


@pytest.mark.parametrize("big", [False, True], ids=["normal records", "big records"])
@pytest.mark.parametrize("x_replace", [False, True], ids=["X replace off", "X replace on"])
@pytest.mark.parametrize("beside", [False, True], ids=["layers not beside Full", "layers beside Full"])
@pytest.mark.parametrize("case", LCASES, ids=LIDS)
def test_the_lite_kind(case, beside, x_replace, big):
    name, d0, d1, new, kw, today, phase1, phase2 = case
    want = "no" if name in STRICT and not x_replace else (phase2 if beside else phase1)
    assert run(("lr" if x_replace else "l", beside), d0, d1, new, big=big, **kw) == want, name


def test_x_replace_is_in_every_build(monkeypatch):
    """pre_kind has the X replace on (PRE_X_REPLACE) whatever the environment says: XREP's 40 B more (956 B with every NAM
    block), and check_fn6a refuses a PRE as the other kind."""
    six = dict(F.FN6A_SYMBOLS, pedal=PED, l16=LY16, l14=LY14)
    assert C.PRE_X_REPLACE is True
    for env in (None, "0", "1"):
        if env is None:
            monkeypatch.delenv("NAM_FULL_NOTE", raising=False)
        else:
            monkeypatch.setenv("NAM_FULL_NOTE", env)
        assert C.pre_kind(six)["x_replace"] is True
    for xr, size in ((False, 916), (True, 956)):
        monkeypatch.setattr(C, "PRE_X_REPLACE", xr)
        kind = C.pre_kind(six)
        assert kind["x_replace"] is xr
        a = C.build_fn6a(BASE, HOOK, *SYMS, 1, **kind)
        code = a.assemble()
        assert len(code) == size and code == CODE["lr" if xr else "l", True]
        C.check_fn6a(a, code, 1, **kind)
        with pytest.raises(AssertionError):
            C.check_fn6a(a, code, 1, **dict(kind, x_replace=not xr))


@pytest.mark.parametrize("big", [False, True], ids=["normal records", "big records"])
@pytest.mark.parametrize("case", LCASES, ids=LIDS)
def test_the_lite_kind_cases_on_pre_without_it(case, big):
    """The rig's teeth: PRE that knows A2 Lite alone treats the three as other blocks."""
    name, d0, d1, new, kw, today, phase1, phase2 = case
    assert run(True, d0, d1, new, big=big, **kw) == today, name


@pytest.mark.parametrize("beside", [False, True], ids=["layers not beside Full", "layers beside Full"])
@pytest.mark.parametrize("caller", ["avail", "c1", "c2"])
@pytest.mark.parametrize("new", [P, L6, L4], ids=["Pedal", "Lite 16", "Lite 14"])
def test_engine_on_dsp1_treats_the_lite_kind_as_a2_lite(new, caller, beside):
    """Rule G's side on DSP 1: each Lite-kind block beside the engine gets A2 Lite's result."""
    got = run(("l", beside), [], [E], new, dsp=1, caller=caller)
    assert got == run(("l", beside), [], [E], L, dsp=1, caller=caller)


def test_layers_beside_full_is_on():
    """The tree's value: one NAM Lite 16 / Lite 14 beside a Full on DSP 0. A PRE built through pre_kind with it (no
    switch argument given anywhere) accepts 516 / 572 there, on the availability pass and C1, before or after the
    Full, and a Full in a Pedal's place; it still refuses NAM Pedal (768) beside a Full, a second Full, a second Lite-kind block and an Amp+Cab Lite n."""
    assert C.PRE_LAYERS_BESIDE_FULL is True
    six = dict(F.FN6A_SYMBOLS, pedal=PED, l16=LY16, l14=LY14)
    kind = C.pre_kind(six)
    assert kind["layers_beside_full"] is True
    code = C.build_fn6a(BASE, HOOK, *SYMS, 1, **kind).assemble()
    assert code == CODE["lr", True] != CODE["lr", False] and len(code) == 956
    assert C.build_fn6a(BASE, HOOK, *SYMS, 1, layer_symbols=(LY16, LY14), pedal_symbol=PED,
                        x_replace=True).assemble() == code
    CODE["tree"] = code
    for caller in ("avail", "c1"):
        for ly in (L6, L4):
            assert run("tree", [Fu], [], ly, caller=caller) == "pass", (caller, ly)       # a Lite n beside the Full
            assert run("tree", [ly], [], Fu, caller=caller) == "pass", (caller, ly)       # the Full beside a Lite n
            assert run("tree", [Fu, L], [], ly, caller=caller) == "no", (caller, ly)      # a second Lite-kind block
            assert run("tree", [Fu, ly], [], L, caller=caller) == "no", (caller, ly)
        assert run("tree", [Fu], [], P, caller=caller) == "no", caller                    # the Pedal: never
        assert run("tree", [P], [], Fu, caller=caller) == "no", caller
        assert run("tree", [P], [], Fu, caller=caller, replace=0) == "pass", caller       # in the Pedal's place
        assert run("tree", [P, P], [], Fu, caller=caller, replace=0) == "no", caller      # another Pedal stays
        assert run("tree", [P, Fu], [], Fu, caller=caller, replace=0) == "no", caller     # a second Full
        assert run("tree", [P], [], Fu, dsp=1, caller=caller) == "no", caller             # path 2
        assert run("tree", [], [P], Fu, dsp=1, caller=caller, replace=0) == "no", caller
        assert run("tree", [Fu], [], L6_21, caller=caller) == "no", caller                # Amp+Cab: the plain list only
    assert run("tree", [Fu], [], P, caller="c2") == "pass"                            # (a preset load: never refused)


def test_pre_without_the_lite_kind_is_unchanged():
    """No layer or Pedal symbols: PRE byte for byte as before (with the switch either way)."""
    for s in (False, True):
        a = C.build_fn6a(BASE, HOOK, *SYMS, lites_with_full=1, layers_beside_full=s)
        assert a.assemble() == CODE[True]


def test_check_fn6a_pins_the_lite_kind():
    """check_fn6a finds the Lite-kind symbols in PRE's kind test and the not-beside-Full set as built, and refuses a
    PRE checked against another switch value or other symbols."""
    for s in (False, True):
        a, code = build_l(s)
        C.check_fn6a(a, code, 1, layer_symbols=(LY16, LY14), pedal_symbol=PED, layers_beside_full=s)
        with pytest.raises(AssertionError):
            C.check_fn6a(a, code, 1, layer_symbols=(LY16, LY14), pedal_symbol=PED, layers_beside_full=not s)
        with pytest.raises(AssertionError):
            C.check_fn6a(a, code, 1)
    a, code = build(True)
    with pytest.raises(AssertionError):
        C.check_fn6a(a, code, 1, layer_symbols=(LY16, LY14), pedal_symbol=PED)


SHAPES = [(s1s2, lwf, ly, ped, sw, xr) for s1s2 in (False, True) for lwf in (0, 1) for ly in ((), (LY16, LY14))
          for ped in (None, PED) for sw in (False, True) for xr in (False, True)]


@pytest.mark.parametrize("shape", SHAPES, ids=[f"s1s2={s[0]} lwf={s[1]} layers={bool(s[2])} pedal={bool(s[3])} "
                                               f"beside={s[4]} xrep={s[5]}" for s in SHAPES])
def test_every_lite_kind_shape_builds_and_checks(shape):
    s1s2, lwf, ly, ped, sw, xr = shape
    kw = dict(layer_symbols=ly, pedal_symbol=ped, layers_beside_full=sw, x_replace=xr)
    a = C.build_fn6a(BASE, HOOK, *SYMS, lwf, s1s2, **kw)
    C.check_fn6a(a, a.assemble(), lwf, s1s2, **kw)


CODE["pedal only"] = C.build_fn6a(BASE, HOOK, *SYMS, lites_with_full=1, pedal_symbol=PED).assemble()


@pytest.mark.parametrize("caller", ["avail", "c1", "c2"])
def test_a_pre_with_the_pedal_alone(caller):
    """An image with NAM Pedal and no layer blocks: the Pedal is the Lite kind and an X; a Lite 16 symbol is an
    other block to that PRE."""
    want = "pass" if caller == "c2" else "no"
    assert run("pedal only", [Fu], [], P, caller=caller) == want
    assert run("pedal only", [P], [], Fu, caller=caller) == want
    assert run("pedal only", [Fu], [], L6, caller=caller) == "pass"
    assert run("pedal only", [], [P], P, dsp=1, caller=caller) == "pass"


# PRE without the Lite kind's other blocks, as every three-model image holds it: sha256 of build_fn6a's bytes at BASE
# for (s1s2, lites_with_full). A change to the builder that moves one byte of the three-model PRE fails here.
BASE_PRE = {(False, 0): (580, "c6933d21"), (False, 1): (580, "8b1ad009"),
            (True, 0): (784, "0438c691"), (True, 1): (784, "fbf4d75e")}


@pytest.mark.parametrize("shape", sorted(BASE_PRE), ids=[f"s1s2={s} lwf={n}" for s, n in sorted(BASE_PRE)])
def test_pre_without_the_lite_kind_is_pinned(shape):
    s1s2, lwf = shape
    code = C.build_fn6a(BASE, HOOK, *SYMS, lwf, s1s2).assemble()
    assert (len(code), hashlib.sha256(code).hexdigest()[:8]) == BASE_PRE[shape]
    kind = C.pre_kind(dict(F.FN6A_SYMBOLS))            # (the three symbols: the same bytes through pre_kind)
    assert C.build_fn6a(BASE, HOOK, *SYMS, lwf, s1s2, **kind).assemble() == code


def test_pre_kind_names_the_lite_kind(monkeypatch):
    """pre_kind: an image's symbols by name -> the keyword arguments every PRE rebuild and check passes. The three
    symbols give the defaults; six give the layer blocks' and the Pedal's, with the switch as it is when called."""
    assert C.pre_kind(dict(F.FN6A_SYMBOLS)) == dict(layer_symbols=(), pedal_symbol=None, layers_beside_full=True,
                                                    x_replace=True)
    six = dict(F.FN6A_SYMBOLS, pedal=PED, l16=LY16, l14=LY14)
    assert set(six) == set(F.FN_ALL_PIDS)
    assert C.pre_kind(six) == dict(layer_symbols=(LY16, LY14), pedal_symbol=PED, layers_beside_full=True,
                                   x_replace=True)
    for sw, size in ((False, 968), (True, 956)):       # (184 B / 172 B more than the three-model PRE's 784)
        monkeypatch.setattr(C, "PRE_LAYERS_BESIDE_FULL", sw)
        kind = C.pre_kind(six)
        assert kind["layers_beside_full"] is sw
        a = C.build_fn6a(BASE, HOOK, *SYMS, 1, **kind)
        code = a.assemble()
        assert len(code) == size and code == CODE["lr", sw]
        C.check_fn6a(a, code, 1, **kind)


def test_a_pedal_symbol_of_zero_is_refused():
    """lite_kind tests the Pedal's symbol against None: a 0 is a symbol given (and refused), not "no Pedal"."""
    assert C.lite_kind((), 0) == ([("k_ped", 0)], ["k_ped"]) and C.lite_kind((), None) == ([], [])
    with pytest.raises(AssertionError):
        C.build_fn6a(BASE, HOOK, *SYMS, lites_with_full=1, pedal_symbol=0)
