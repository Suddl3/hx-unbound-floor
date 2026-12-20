"""The metronome's sound bank, built from the committed WAVs (stdlib only).

The bank is one blob in SDRAM at BANK (0x29830000..END), read by the M4 side and by the audio core's click engine:
  +0 'SNDB' (0x42444E53)   +4 n (entries, <= 16)   +8 cur (the entry in use; 0 as built)   +12 0
  +16 + 128 * i   entry i: name[12] (upper case, NUL padded), u32 0, 26 words {addr, len}: the normal beat, then
                  beat0..beat11 (beat0 is the bar's first beat); addr absolute, len in samples; len 0 = silence
  BANK + 0x1000   the samples: int16 mono 48 kHz, each distinct sample list stored once
The entries follow SOUNDS (the Sound setting's order). CLICK is the engine's own bursts (m0_click.burst), OFF has every
slot empty, the others come from sounds/metronome/<name>_normal.wav, <name>_beat1.wav (the bar's first beat) and, for
COUNT, count_<one..twelve>.wav (beat n says n; its normal beat is the click burst). metro_bank.json pins the build."""
import os
import struct
import wave

import m0_click as C

BANK, END = 0x29830000, 0x29900000
MAGIC, ENTRY, SAMPLES, MAX_ENTRIES = 0x42444E53, 128, 0x1000, 16
SOUNDS = ("CLICK", "WOODBLOCK", "CLAVES", "COWBELL", "AGOGO", "STICK", "COUNT", "OFF")
COUNT = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds", "metronome")


def read_wav(path):
    """A prepared sound: 16-bit mono 48 kHz WAV -> its int16 samples."""
    with wave.open(path, "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, C.FS), path
        raw = w.readframes(w.getnframes())
    return list(struct.unpack(f"<{len(raw) // 2}h", raw))


def sounds(sources=FOLDER):
    """-> [(name, normal, [beat0..11])] int16 lists, in SOUNDS' order."""
    out = []
    for name in SOUNDS:
        low = name.lower()
        if name == "CLICK":
            normal, beats = C.burst(C.FREQ), None
            beats = [C.burst(C.FREQ_DOWN)] + [normal] * (C.NBEATS - 1)
        elif name == "COUNT":
            normal, beats = C.burst(C.FREQ), [read_wav(os.path.join(sources, f"count_{w}.wav")) for w in COUNT]
        elif name == "OFF":
            normal, beats = [], [[]] * C.NBEATS
        else:
            normal = read_wav(os.path.join(sources, f"{low}_normal.wav"))
            beats = [read_wav(os.path.join(sources, f"{low}_beat1.wav"))] + [normal] * (C.NBEATS - 1)
        out.append((name, normal, beats))
    return out


def pack(entries, base=BANK, end=END, cur=0):
    """[(name, normal, beats)] -> (the bank's bytes from base, [each entry's 26 slot words]). A sound used twice (the
    same samples) is stored once; an empty one is {the samples' end, 0}."""
    assert 0 < len(entries) <= MAX_ENTRIES and 0 <= cur < len(entries)
    samples, where, tables = bytearray(), {}, []

    def place(x):
        key = tuple(x)
        if key not in where:
            where[key] = (base + SAMPLES + len(samples), len(x))
            samples.extend(struct.pack(f"<{len(x)}h", *x))
        return where[key]
    head = bytearray(struct.pack("<4I", MAGIC, len(entries), cur, 0))
    for name, normal, beats in entries:
        assert len(beats) == C.NBEATS and len(name) <= 10 and name == name.upper() and name.isascii(), name
        words = sum((place(x) for x in [normal] + list(beats)), ())
        tables.append(words)
        head += name.encode().ljust(12, b"\0") + struct.pack("<I", 0) + struct.pack("<26I", *words)
        head += bytes(ENTRY - 16 - 26 * 4)
    assert len(head) <= SAMPLES
    blob = bytes(head.ljust(SAMPLES, b"\0")) + bytes(samples)
    assert base + len(blob) <= end, f"the bank: {len(blob)} B do not fit {end - base}"
    return blob, tables


def build(sources=FOLDER):
    """The bank's bytes (loaded at BANK) from the WAVs in `sources`."""
    return pack(sounds(sources))[0]


def entry(n, sources=FOLDER):
    """The slot table of entry n: 26 words {addr, len} (normal, beat0..beat11)."""
    return pack(sounds(sources))[1][n]
