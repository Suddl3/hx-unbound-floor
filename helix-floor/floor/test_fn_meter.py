#!/usr/bin/env python3
"""The cycles meter in every build (build_floor2.py --meter; with NAM Full: fn_meter.py) and its reader (meter_read.py).

  anchors   the meter's two CALL sites and its saves are found exactly once in image L's and F0L's kernel sources
            (a kernel edit that moves them fails here, not at the unit), and the stubs fit image L's R1 spare and
            F0L's tail pads
  proof     fn_meter_proof.py: image L (both slots) and F0L 13 / 14, A2 Lite / Lite 16 / Lite 14: the metered build
            does the release build's work word for word, plays the exact frame, its window = the release's + 4
  switch    --meter in a --mix: the output is named *_METER.hxf; a --mix with the
            meter kernel builds and is no REFERENCE mix
  reader    meter_read.py decodes unit recordings (meter_takes/: 400-frame slices of the image L takes, int16 x 32768,
            cut off the frame grid) to their cycle medians, tells fn_meter's frames from nam_floor5m's by field 7,
            finds frames after a dropped sample and at another gain, and reads silence as no signal
"""
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _child(part, code):
    import fn_meter_proof as P
    r = subprocess.run([sys.executable, "-c", code], env=P.part_env(part), cwd=HERE, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


ANCHORS = r"""
import sys; sys.path.insert(0, '.')
import nam_floor5 as n5, fn_meter as FM
src = FM.meter_src(n5.kernel_src())
assert src.count('CALL M_ENT;') == 1 and src.count('CALL M_EXIT;') == 1
with FM.installed(n5, 0):
    n = FM.n_stub(n5.kernel_src())
print('STUB', n)
"""


@pytest.mark.parametrize("part", ["imageL", "f0l"])
def test_anchors(part):
    out = _child(part, ANCHORS)
    n = int(out.split("STUB")[1])
    assert n <= 76, f"{part}: {n} stub instructions (room: image L's R1 spare 76, F0L's tail pads 40 + 38 less a JUMP)"


def test_proof(tmp_path):
    out = tmp_path / "proof.json"
    r = subprocess.run([sys.executable, os.path.join(HERE, "fn_meter_proof.py"), "--out", str(out)], cwd=HERE,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-3000:]
    assert r.stdout.count("PASS") == 3, r.stdout


def _stock():
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    return stock


def _build(args):
    return subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), _stock()] + args, cwd=HERE,
                          capture_output=True, text=True)


def test_mix_meter_is_named(tmp_path):
    r = _build(["--mix", "SPMNLV", "--meter", "-o", str(tmp_path / "x.hxf")])
    assert r.returncode != 0 and "*_METER.hxf" in r.stdout + r.stderr, r.stdout[-1500:] + r.stderr[-1500:]


def test_mix_meter_builds(tmp_path):
    """--mix SPMNLV --meter: the mix with the meter kernel, a test image: not the REFERENCE's build of it."""
    out = tmp_path / "Helix_Floor_v3.80.0_UNBOUND_SPMNLV_METER.hxf"
    env = dict(os.environ, TEMP=str(tmp_path), TMP=str(tmp_path), NAM_STAGE_DIR=str(tmp_path / "stage"))
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), _stock(), "--mix", "SPMNLV", "--meter",
                        "-o", str(out)], cwd=HERE, capture_output=True, text=True, env=env)
    assert r.returncode == 0 and out.exists(), r.stdout[-2000:] + r.stderr[-2000:]
    import hashlib
    md5 = hashlib.md5(out.read_bytes()).hexdigest()
    worker = open(os.path.join(HERE, "..", "..", "floor-web", "floor-worker.js"), encoding="utf-8").read()
    assert md5 not in worker, "a meter image is no REFERENCE mix"
    assert '"SPMNLV": "' in worker


# ---- the reader
import numpy as np  # noqa: E402

import meter_read as MR  # noqa: E402

TAKES = os.path.join(HERE, "meter_takes")
# the unit's medians over the whole 5 s takes (cycles a call; image L, slot 1, I0 0x9a310): the slices are 399 frames
UNIT = {"imageL_a2_slot1": 47_752, "imageL_lite16_slot1": 41_404, "imageL_lite14_slot1": 38_128}


def _take(name):
    return np.load(os.path.join(TAKES, name + ".npy")).astype(np.float32) / 32768


@pytest.mark.parametrize("name", sorted(UNIT))
def test_reader_unit_takes(name):
    v, gain, fit = MR.v4_frames(_take(name))
    assert len(v) >= 395 and gain == 1.0 and fit > 0.98
    assert MR.frame_kind(v) == "fn"
    assert abs(np.median(-v[:, 1] * 8) / UNIT[name] - 1) < 0.002
    assert set(v[:, 2]) == {(0x9A310 - 0x80000) // 16} and set(-v[:, 7]) == {8}      # image L's record, slot 1
    assert 0 < np.median(v[:, 4]) < 10000                                           # the idle word x 100


def test_reader_report_dict(capsys):
    out = MR.report_frames(_take("imageL_a2_slot1"))
    text = capsys.readouterr().out
    (rec,) = out.values()
    assert rec["i0"] == 0x9A310 and rec["slots"] == [1] and abs(rec["median"] / 47_752 - 1) < 0.002
    assert "meter fn_meter" in text and "cycles a call" in text


def test_reader_resyncs_after_a_dropped_sample_and_any_gain():
    x = _take("imageL_lite16_slot1")
    ref = MR.v4_frames(x)[0]
    cut = np.delete(x, 16 * 150 + 7)              # one lost sample: the frames after it sit 15 samples later
    v, gain, _ = MR.v4_frames(cut)
    assert len(ref) - len(v) == 1 and abs(np.median(v[:, 1]) - np.median(ref[:, 1])) <= 2      # only the cut frame is lost
    v, gain, _ = MR.v4_frames(x * 0.5)            # a mixer after the block: the calibration field says by how much
    assert abs(gain - 0.5) < 1e-3 and abs(np.median(-v[:, 1]) / np.median(-ref[:, 1]) - 1) < 0.01
    assert MR.frame_kind(v) == "fn"


def test_reader_silence_and_noise_are_no_signal(capsys):
    assert MR.v4_frames(np.zeros(8000, np.float32)) is None
    assert MR.v4_frames(np.random.default_rng(1).normal(0, 0.1, 8000).astype(np.float32)) is None
    assert MR.report_frames(np.zeros(8000, np.float32)) is None
    assert "no meter signal" in capsys.readouterr().out


def _nam_frames(n, cycles=47_430, slot=1, guards=6, init=0):
    """nam_floor5m's v4 frame (its docstring): +16384, -(cycles / 8), +(I0 - 0x80000) / 16, -(I8 / 64), +DM(3, I0),
    -(DM(7, I0) >> 17), +DM(7, I0) & 0x7FFF, -(P_SLOT x 8 + DMok x 4 + PMok x 2 + S_INIT)."""
    f = [16384, -(cycles // 8), 6705, -14711, 0, -2, 9, -(slot * 8 + guards + init)]
    return np.repeat(np.tile(f, n), 2).astype(np.float32) / 32768


def test_reader_tells_nam_floor5m_from_fn_meter(capsys):
    x = np.r_[np.zeros(5, np.float32), _nam_frames(300)]
    v, gain, _ = MR.v4_frames(x)
    assert len(v) == 300 and MR.frame_kind(v) == "nam"
    out = MR.report_frames(x)
    assert out["median"] == 47_424 and "meter nam_floor5m" in capsys.readouterr().out
    f = MR.v4_frames(np.r_[np.zeros(3, np.float32), _nam_frames(300, init=1)])[0]
    assert MR.frame_kind(f) == "nam"
    odd = MR.v4_frames(_nam_frames(300, guards=1))[0]                   # a pattern of neither meter
    assert MR.frame_kind(odd) is None
    MR.report_frames(_nam_frames(300, guards=1))
    assert "--kind" in capsys.readouterr().out
    assert MR.report_frames(_nam_frames(300, guards=1), "nam")["n"] == 300


def test_reader_cli(tmp_path):
    take = tmp_path / "take.npy"
    np.save(take, _take("imageL_lite14_slot1"))
    r = subprocess.run([sys.executable, os.path.join(HERE, "meter_read.py"), str(take)], capture_output=True, text=True)
    assert r.returncode == 0 and "meter fn_meter" in r.stdout and "38,1" in r.stdout, r.stdout + r.stderr
