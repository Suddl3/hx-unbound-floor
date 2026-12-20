"""metro_bank.py: the sound bank built from the committed WAVs."""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import m0_click as C  # noqa: E402
import metro_bank as M  # noqa: E402


def slots(blob, i):
    return struct.unpack_from("<26I", blob, 16 + M.ENTRY * i + 16)


def test_bank_layout():
    blob = M.build()
    magic, n, cur, zero = struct.unpack_from("<4I", blob)
    assert (magic, n, cur, zero) == (M.MAGIC, len(M.SOUNDS), 0, 0) and n == 8
    names = [blob[16 + M.ENTRY * i:28 + M.ENTRY * i].rstrip(b"\0").decode() for i in range(n)]
    assert names == list(M.SOUNDS)
    spans = set()
    for i in range(n):
        w = slots(blob, i)
        for addr, ln in zip(w[0::2], w[1::2]):
            if ln:
                assert M.BANK + M.SAMPLES <= addr and addr + 2 * ln <= M.BANK + len(blob) <= M.END
                assert addr % 2 == 0
                spans.add((addr, addr + 2 * ln))
    spans = sorted(spans)                       # distinct sounds never overlap
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
    assert M.entry(3) == slots(blob, 3)


def test_off_entry_silent():
    blob = M.build()
    off = slots(blob, M.SOUNDS.index("OFF"))
    assert len(off) == 26 and off[1::2] == (0,) * 13


def test_pinned():
    blob = M.build()
    pin = json.load(open(os.path.join(HERE, "metro_bank.json")))
    assert (hashlib.md5(blob).hexdigest(), len(blob)) == (pin["md5"], pin["size"])


def test_click_entry_is_the_bursts():
    blob = M.build()
    w = slots(blob, 0)

    def samples(k):
        return list(struct.unpack_from(f"<{w[2 * k + 1]}h", blob, w[2 * k] - M.BANK))
    assert samples(0) == C.burst(C.FREQ)                    # normal
    assert samples(1) == C.burst(C.FREQ_DOWN)               # beat0
    assert all(samples(k) == C.burst(C.FREQ) for k in range(2, 13))


def test_wavs_are_prepared():
    import wave
    files = [f for f in os.listdir(M.FOLDER) if f.endswith(".wav")]
    assert len(files) == 22
    for f in files:
        with wave.open(os.path.join(M.FOLDER, f), "rb") as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 48000), f
            assert w.getnframes() > 0
