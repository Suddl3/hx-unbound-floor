"""auto/click_sounds.py: any WAV in (formats, channels, rates), the engine's sound out (mono 48 kHz int16, trimmed,
cut, faded, the peak at -6 dBFS); the split of a budget; the presets."""
import os
import shutil
import struct
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "auto"))
import click_sounds as S  # noqa: E402


def wav_bytes(x, rate, fmt, ext=False):
    """x [n, ch] float -> a WAV of format fmt: u8, i16, i24, i32, f32, f64."""
    n, ch = x.shape
    if fmt == "u8":
        b, tag, w = np.clip(np.round(x * 127 + 128), 0, 255).astype(np.uint8).tobytes(), 1, 1
    elif fmt == "i16":
        b, tag, w = np.round(x * 32767).astype("<i2").tobytes(), 1, 2
    elif fmt == "i24":
        v = np.round(x * (2**23 - 1)).astype(np.int64).ravel() & 0xFFFFFF
        b, tag, w = bytes(np.stack([v & 255, v >> 8 & 255, v >> 16], 1).astype(np.uint8).ravel()), 1, 3
    elif fmt == "i32":
        b, tag, w = np.round(x * (2**31 - 1)).astype("<i4").tobytes(), 1, 4
    else:
        b, tag, w = x.astype("<f4" if fmt == "f32" else "<f8").tobytes(), 3, 4 if fmt == "f32" else 8
    if ext:
        fmt_chunk = struct.pack("<HHIIHHHHI", 0xFFFE, ch, rate, rate * ch * w, ch * w, 8 * w, 22, 8 * w, 0) + \
            struct.pack("<H", tag) + bytes.fromhex("000000001000800000aa00389b71")
    else:
        fmt_chunk = struct.pack("<HHIIHH", tag, ch, rate, rate * ch * w, ch * w, 8 * w)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt_chunk)) + fmt_chunk + b"LIST" + struct.pack("<I", 3) + \
        b"abc\x00" + b"data" + struct.pack("<I", len(b)) + b
    return b"RIFF" + struct.pack("<I", len(body)) + body


@pytest.mark.parametrize("fmt", ["u8", "i16", "i24", "i32", "f32", "f64"])
@pytest.mark.parametrize("ext", [False, True])
def test_read_formats(tmp_path, fmt, ext):
    t = np.arange(400) / 44100
    x = np.stack([0.5 * np.sin(2 * np.pi * 1000 * t), -0.25 * np.ones_like(t)], 1)
    p = tmp_path / "a.wav"
    p.write_bytes(wav_bytes(x, 44100, fmt, ext))
    y, rate = S.read_wav(str(p))
    assert rate == 44100 and y.shape == (400, 2)
    assert np.abs(y - x).max() < (1 / 100 if fmt == "u8" else 1e-4)


def test_prepare_mono_resample_trim():
    rate = 96000
    t = np.arange(int(0.05 * rate)) / rate
    tone = np.sin(2 * np.pi * 1000 * t) * np.exp(-t / 0.01)
    x = np.concatenate([np.zeros(960), tone])                # 10 ms of silence first
    y = S.prepare(np.stack([x, x], 1), rate)
    assert abs(len(y) - len(tone) / 2) < 600                  # trimmed, at 48 kHz (and the tail's quiet end cut)
    assert abs(y[0]) < 0.05 and np.abs(y).max() > 0.9
    zc = np.sum(np.diff(np.sign(y[:480])) != 0)               # 10 ms of 1 kHz: 20 crossings
    assert 18 <= zc <= 22


def test_resample_keeps_a_tone_and_cuts_above_nyquist():
    t = np.arange(4410) / 44100
    y = S.resample(np.sin(2 * np.pi * 440 * t), 44100)
    assert len(y) == 4800
    ref = np.sin(2 * np.pi * 440 * np.arange(4800) / 48000)
    assert np.abs(y[200:-200] - ref[200:-200]).max() < 1e-2
    t = np.arange(9600) / 96000
    assert np.abs(S.resample(np.sin(2 * np.pi * 30000 * t), 96000)[200:-200]).max() < 0.02


def test_fit():
    assert S.fit(100, 200, 1000) == (100, 200)
    assert S.fit(3000, 3000, 4604) == (2302, 2302)
    assert S.fit(500, 9000, 4604) == (500, 4104)
    assert S.fit(9000, 500, 4604) == (4104, 500)


def test_finish_peak_fade_cut():
    x = np.ones(3000)
    y = S.finish(x, 2000)
    assert len(y) == 2000 and max(abs(v) for v in y) == round(0.5 * 32767)
    assert y[-1] == 0 and y[-240] < y[-241] <= y[0]           # 5 ms fade at the end
    assert S.finish(np.zeros(10), 10) == [0] * 10 and S.finish([], 10) == []


def test_presets(tmp_path):
    for name in S.PRESETS:
        normal, accent = S.synth(name)
        for x in (normal, accent):
            assert np.isfinite(x).all() and 0.03 * 48000 <= len(x) <= 0.2 * 48000 and np.abs(x).max() > 0
        assert not np.allclose(normal[:len(accent)], accent[:len(normal)])
    paths = S.write_presets(str(tmp_path))
    assert len(paths) == 2 * len(S.PRESETS)
    y, rate = S.read_wav(paths[0])
    assert rate == 48000 and y.shape[1] == 1 and abs(np.abs(y).max() - 0.5) < 1e-3
    with pytest.raises(ValueError):
        S.synth("gong")


@pytest.mark.skipif(not shutil.which("powershell"), reason="Windows speech")
def test_tts(tmp_path):
    (p,) = S.tts(["three"], str(tmp_path))
    x, rate = S.read_wav(p)
    y = S.prepare(x, rate, lead_db=-35, tail_db=-45)
    assert rate == 48000 and 0.1 * 48000 < len(y) < 0.8 * 48000
