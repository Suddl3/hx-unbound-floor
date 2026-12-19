"""Metronome sounds for m0_click (host side): read any WAV, make it the engine's int16 mono 48 kHz sound, or make one.

read_wav(path) -> (samples [n, channels] float in -1..1, rate): PCM 8 (unsigned) / 16 / 24 / 32-bit, float 32 / 64,
plain or WAVE_FORMAT_EXTENSIBLE. prepare(x, rate, n_max) -> int16 list: mono (the channels' mean), 48 kHz (windowed
sinc), leading silence trimmed (and trailing, below -60 dB of the peak), cut to n_max, a short fade-out, the peak at
-6 dBFS (as the built-in click). fit(a, b, n) splits a budget between two sounds. synth(name) -> (normal, accent) of
the presets; tts(words, dir) speaks words into WAVs with Windows' own speech (System.Speech).
Test: test_click_sounds.py.
"""
import os
import struct
import subprocess

import numpy as np

FS = 48000
PEAK = 0.5                      # -6 dBFS: the built-in click's peak (m0_click.AMP)
FADE_MS = 5
COUNT = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
PRESETS = ("woodblock", "rimshot", "cowbell", "hihat", "beep")


def read_wav(path):
    raw = open(path, "rb").read()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"{path}: not a WAV file")
    fmt = data = None
    off = 12
    while off + 8 <= len(raw):
        cid, size = raw[off:off + 4], struct.unpack_from("<I", raw, off + 4)[0]
        body = raw[off + 8:off + 8 + size]
        if cid == b"fmt ":
            fmt = body
        elif cid == b"data":
            data = body
        off += 8 + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError(f"{path}: no fmt or data chunk")
    tag, ch, rate, _, align, bits = struct.unpack_from("<HHIIHH", fmt)
    if tag == 0xFFFE and len(fmt) >= 26:
        tag = struct.unpack_from("<H", fmt, 24)[0]            # the subformat GUID's first two bytes
    width = align // ch
    n = len(data) // align
    data = data[:n * align]
    if tag == 3 and width in (4, 8):
        x = np.frombuffer(data, "<f4" if width == 4 else "<f8").astype(np.float64)
    elif tag == 1 and width == 1:
        x = (np.frombuffer(data, np.uint8).astype(np.float64) - 128) / 128
    elif tag == 1 and width == 2:
        x = np.frombuffer(data, "<i2") / 32768.0
    elif tag == 1 and width == 3:
        b = np.frombuffer(data, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16
        x = np.where(v >= 1 << 23, v - (1 << 24), v) / float(1 << 23)
    elif tag == 1 and width == 4:
        x = np.frombuffer(data, "<i4") / float(1 << 31)
    else:
        raise ValueError(f"{path}: format {tag}, {bits} bits: not read (PCM 8/16/24/32 or float 32/64)")
    return x.reshape(n, ch), rate


def write_wav(path, samples):
    """int16 mono 48 kHz."""
    pcm = struct.pack(f"<{len(samples)}h", *samples)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
                struct.pack("<IHHIIHH", 16, 1, 1, FS, 2 * FS, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


def resample(x, rate):
    """x (mono float) at rate -> at 48 kHz: windowed sinc (32 taps a side, Blackman), low-passed below both Nyquists."""
    if rate == FS or len(x) == 0:
        return np.asarray(x, np.float64)
    n = int(round(len(x) * FS / rate))
    t = np.arange(n) * (rate / FS)                          # each output's position in input samples
    cut = min(1.0, FS / rate)
    half = int(np.ceil(32 / cut))
    k0 = np.floor(t).astype(np.int64)
    taps = np.arange(-half + 1, half + 1)
    idx = k0[:, None] + taps[None, :]
    d = t[:, None] - idx
    w = np.where(np.abs(d) < half, 0.42 + 0.5 * np.cos(np.pi * d / half) + 0.08 * np.cos(2 * np.pi * d / half), 0)
    h = cut * np.sinc(cut * d) * w
    xs = np.where((idx >= 0) & (idx < len(x)), x[np.clip(idx, 0, len(x) - 1)], 0.0)
    return (xs * h).sum(axis=1)


def trim(x, lead_db=-40.0, tail_db=-60.0):
    """Leading silence (below lead_db of the peak) and trailing (below tail_db) cut off."""
    a = np.abs(x)
    peak = a.max() if len(a) else 0.0
    if peak == 0:
        return x[:0]
    on = np.nonzero(a >= peak * 10 ** (lead_db / 20))[0][0]
    end = np.nonzero(a >= peak * 10 ** (tail_db / 20))[0][-1] + 1
    return x[on:end]


def fit(na, nb, n):
    """Two lengths cut to a budget of n samples: evenly, unless one is shorter than half (the other gets the rest)."""
    if na + nb <= n:
        return na, nb
    half = n // 2
    if na <= half:
        return na, n - na
    if nb <= half:
        return n - nb, nb
    return half, n - half


def finish(x, n_max, peak=PEAK):
    """Cut to n_max samples, fade out the last FADE_MS (at most a quarter), the peak to `peak` of full scale; int16."""
    x = np.array(x[:n_max], np.float64)
    nf = min(FADE_MS * FS // 1000, len(x) // 4)
    if nf:
        x[-nf:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(1, nf + 1) / nf)
    p = np.abs(x).max() if len(x) else 0.0
    if p == 0:
        return [0] * len(x)
    return [int(v) for v in np.round(x * (peak * 32767 / p)).astype(np.int64)]


def prepare(x, rate, n_max=None, lead_db=-40.0, tail_db=-60.0):
    """A read WAV (samples [n, ch], rate) -> trimmed mono 48 kHz float (not yet cut, faded or scaled)."""
    x = np.asarray(x, np.float64)
    mono = x.mean(axis=1) if x.ndim == 2 else x
    y = trim(resample(mono, rate), lead_db, tail_db)
    return y if n_max is None else y[:n_max]


# ---- presets: (normal, accent), float at 48 kHz

def _t(ms):
    return np.arange(int(FS * ms / 1000)) / FS


def _noise(n, seed):
    return np.random.default_rng(seed).uniform(-1, 1, n)


def synth(name):
    if name == "woodblock":
        def wb(f):
            t = _t(60)
            return (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.012)
                    + 0.5 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-t / 0.005))
        return wb(880), wb(1175)
    if name == "rimshot":
        def rim(f, nz):
            t = _t(80)
            body = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.02)
                    + 0.5 * np.sin(2 * np.pi * 3.44 * f * t) * np.exp(-t / 0.01))
            return body + nz * np.diff(_noise(len(t) + 1, 7)) * np.exp(-t / 0.006)
        return rim(500, 0.5), rim(620, 0.9)
    if name == "cowbell":
        def bell(f1, f2):
            t = _t(150)
            sq = np.sign(np.sin(2 * np.pi * f1 * t)) + np.sign(np.sin(2 * np.pi * f2 * t))
            sq = np.convolve(sq, np.ones(4) / 4, "same")            # (soften the edges)
            return sq * (np.minimum(t / 0.001, 1) * (0.6 * np.exp(-t / 0.012) + 0.4 * np.exp(-t / 0.06)))
        return bell(587, 845), bell(783, 1127)
    if name == "hihat":
        def hat(tau, seed):
            t = _t(40)
            nz = np.diff(np.diff(_noise(len(t) + 2, seed)))         # (high-passed)
            return nz * np.exp(-t / tau)
        return hat(0.004, 3), hat(0.009, 4)
    if name == "beep":
        def beep(f):
            t = _t(50)
            env = np.minimum(t / 0.003, 1) * np.minimum((t[-1] - t) / 0.015, 1)
            return np.sin(2 * np.pi * f * t) * env
        return beep(880), beep(1320)
    raise ValueError(f"preset {name!r}: one of {', '.join(PRESETS)}")


def write_presets(folder):
    os.makedirs(folder, exist_ok=True)
    out = []
    for name in PRESETS:
        for x, suffix in zip(synth(name), ("", "_accent")):
            p = os.path.join(folder, f"{name}{suffix}.wav")
            write_wav(p, finish(x, len(x)))
            out.append(p)
    return out


def tts(words, folder, rate=4):
    """Speaks each word into folder/<word>.wav (48 kHz 16-bit mono) with Windows' System.Speech; -> the paths."""
    os.makedirs(folder, exist_ok=True)
    paths = [os.path.abspath(os.path.join(folder, f"{w}.wav")) for w in words]
    lines = ["Add-Type -AssemblyName System.Speech",
             "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
             f"$s.Rate = {int(rate)}",
             "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, "
             "[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)"]
    for w, p in zip(words, paths):
        lines += [f"$s.SetOutputToWaveFile('{p}', $f)", f"$s.Speak('{w}')"]
    lines.append("$s.SetOutputToNull(); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "; ".join(lines)], check=True,
                   capture_output=True, timeout=120)
    return paths
