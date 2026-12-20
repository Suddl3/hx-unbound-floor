"""The Lite-pool kernel in every builder mix without NAM Full (build_floor2.py --mix, stage_kernel.py).

A builder mix without F (the Lite-only mix, the P mixes) builds its kernel with NAM_LITE_POOL=1: its Lite kernels (the
A2 Lite; with P also the Pedal and the Lite 16 / Lite 14 layer blocks) read their capture from the Lite pool, not the
User IR slots. stage_kernel builds the same kernel with the IR slots beside it and asserts (pool_entry2_check) that the
two Entry 2 streams differ in exactly n_chk's two instructions, `R1 = IR_FLAG` and `R2 = IR_TOP`, and nowhere else.
lite_pool_proof.py's pair and layers cases are the "" and P mixes' kernels (their flags are the mixes')."""
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
sys.path.insert(0, str(FLOOR))

import stage_kernel as SK  # noqa: E402
import patch_amp as pa  # noqa: E402

NF = getattr(SK.nam_floor, "nf", SK.nam_floor)
R1_SLOTS, R2_SLOTS = NF.lite_words(False)
R1_POOL, R2_POOL = NF.lite_words(True)
FILL = [0x0F0000000000 + 0x1111 * k for k in range(12)]       # made-up instruction words around the two


def entry2(ins, data=(0x11, 0x22, 0x33)):
    """A made-up Entry 2 stream (as stage_kernel walks it): 384 header words, one INIT_L48 block with `ins`, one
    INIT_L32 block with `data`, FINAL_INIT and two words after it."""
    w = [0x5A5A0000 + k for k in range(384)] + pa.pack_init_l48(0x8C000, ins) + \
        pa.pack_init_l32(0x200088, list(data)) + [0, 384, 0] + [0] * 384 + [7, 9]
    return struct.pack("<%dI" % len(w), *w)


def pair_of(r1_at, r2_at, extra=None):
    """(pool, slots) streams with n_chk's R1 at instruction r1_at and R2 at r2_at; extra {index: (slots, pool)}."""
    slots, pool = list(FILL), list(FILL)
    slots[r1_at], pool[r1_at] = R1_SLOTS, R1_POOL
    slots[r2_at], pool[r2_at] = R2_SLOTS, R2_POOL
    for k, (a, b) in (extra or {}).items():
        slots[k], pool[k] = a, b
    return pool, slots


def stream_words_differing(a, b):
    wa, wb = (struct.unpack("<%dI" % (len(x) // 4), x) for x in (a, b))
    return sum(1 for x, y in zip(wa, wb) if x != y)


@pytest.mark.parametrize("r1_at, r2_at", [(3, 6), (4, 7), (2, 3)])
def test_pool_entry2_check_passes_for_the_two_immediates(r1_at, r2_at):
    pool, slots = pair_of(r1_at, r2_at)
    SK.pool_entry2_check(entry2(pool), entry2(slots))
    # (6 bytes an instruction: an odd one straddles two stream words, so the check counts instructions)
    assert stream_words_differing(entry2(pool), entry2(slots)) >= 2


def test_pool_entry2_check_fails_for_a_third_differing_word():
    pool, slots = pair_of(3, 6, extra={9: (FILL[9], FILL[9] ^ 1)})
    with pytest.raises(AssertionError, match=r"0x8c009"):
        SK.pool_entry2_check(entry2(pool), entry2(slots))


def test_pool_entry2_check_fails_for_a_data_word():
    pool, slots = pair_of(3, 6)
    with pytest.raises(AssertionError, match=r"word \d+"):
        SK.pool_entry2_check(entry2(pool, data=(0x11, 0x23, 0x33)), entry2(slots))


def test_pool_entry2_check_fails_without_both_immediates():
    pool, slots = pair_of(3, 6)
    with pytest.raises(AssertionError):                       # the switch never arrived: no difference
        SK.pool_entry2_check(entry2(slots), entry2(slots))
    with pytest.raises(AssertionError):                       # the other way round (pool given as slots)
        SK.pool_entry2_check(entry2(slots), entry2(pool))
    one = list(slots)
    one[3] = R1_POOL                                          # R1 moved, R2 not
    with pytest.raises(AssertionError):
        SK.pool_entry2_check(entry2(one), entry2(slots))


def test_pool_entry2_check_fails_for_a_moved_block():
    pool, slots = pair_of(3, 6)
    w = list(struct.unpack("<%dI" % (len(entry2(pool)) // 4), entry2(pool)))
    w[386] += 2                                               # the INIT_L48 block's address
    with pytest.raises(AssertionError):
        SK.pool_entry2_check(struct.pack("<%dI" % len(w), *w), entry2(slots))


@pytest.mark.parametrize("kernel, pool, want", [("nam_floor5", "1", True), ("nam_floor5", None, False),
                                                ("nam_full2_floor", "1", False)])
def test_the_check_runs_for_a_lite_kernel_on_the_pool_only(kernel, pool, want):
    """stage_kernel checks the pool kernel (the builder mixes' nam_floor5); NAM Full's kernel (Entry 5 holds its Lites,
    and its profile sets NAM_LITE_POOL) and a build without the switch are left as they were."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    env.update(NAM_KERNEL=kernel, PYTHONUTF8="1", **({"NAM_LITE_POOL": pool} if pool else {}))
    r = subprocess.run([sys.executable, "-c", "import stage_kernel as S; print(S.pool_kernel())"], cwd=FLOOR, env=env,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.split()[-1] == str(want)


# ------------------------------------------------------------------ the builder mixes' environment
def build_floor2():
    import build_floor2 as b
    return b


class _FirstStage(Exception):
    pass


def first_stage_env(monkeypatch, tmp_path, args, shell=(), out="o.hxf"):
    """build_floor2.py <stock> <args> -o <tmp>/<out>: the environment its first stage (bf.run) gets; the build stops
    there."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    b = build_floor2()
    for m in ("fullnam_cost", "stage_main", "stage_full"):   # (the build asserts nothing imported them yet)
        monkeypatch.delitem(sys.modules, m, raising=False)
    seen = {}

    def run(*a, **k):
        seen.update(os.environ)
        raise _FirstStage
    monkeypatch.setattr(b.bf, "run", run)
    monkeypatch.setenv("NAM_STAGE_DIR", str(tmp_path))
    for k, v in shell:
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(sys, "argv", ["build_floor2.py", stock] + list(args) + ["-o", str(tmp_path / out)])
    with pytest.raises(_FirstStage):
        b.main()
    return seen


@pytest.mark.firmware
@pytest.mark.parametrize("mix", ["C", "PC", "none", "P"])
def test_builder_mix_without_full_builds_the_pool_kernel(monkeypatch, tmp_path, mix):
    """A builder mix with the store (C) builds the Lite kernels on the pool; one without it the IR-slot kernels."""
    env = first_stage_env(monkeypatch, tmp_path, ["--mix", mix])
    assert env.get("NAM_LITE_POOL") == ("1" if "C" in mix else None), mix
    assert env.get("NAM_KERNEL") == "nam_floor5" and env.get("NAM_PAIR") == "1"
    assert (env.get("NAM_PEDAL"), env.get("NAM_LAYERS")) == (("1", "1") if "P" in mix else (None, None))


@pytest.mark.firmware
def test_a_build_without_mix_keeps_the_ir_slots(monkeypatch, tmp_path):
    env = first_stage_env(monkeypatch, tmp_path, [], shell=[("NAM_LITE_POOL", "1")])
    assert "NAM_LITE_POOL" not in env                         # (the profile's variable: the caller's never reaches it)


def test_proof_cases_are_the_mixes_kernels():
    """lite_pool_proof's pair case builds the "" mix's kernel and its layers case the P mix's: the same kernel flags
    (pedal: the P kernel without the layer code, no builder mix of its own)."""
    import lite_pool_proof as P
    b = build_floor2()
    keys = ("NAM_KERNEL", "NAM_MAX_BLOCKS", "NAM_DIAG", "NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_DSP_COST",
            "NAM_PEDAL", "NAM_LAYERS")
    for case, mix in (("pair", ""), ("layers", "P")):
        want = {k: v for k, v in b.mix_env(mix).items() if k in keys}
        assert P.CASES[case] == want, (case, mix)
    assert P.CASES["pedal"] == dict(P.CASES["pair"], NAM_PEDAL="1")
