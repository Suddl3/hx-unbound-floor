"""auto/m0_click_ctl.py: the host's period (frames a beat at 48 kHz, the engine has no divider) and its writes."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
import m0_click as C  # noqa: E402
import m0_click_ctl as ctl  # noqa: E402


def test_period():
    assert ctl.period(120) == 24000 and ctl.period(60) == 48000 and ctl.period(100) == 28800
    assert ctl.period(133) == 21654                         # 2,880,000 / 133 = 21654.1
    assert ctl.period(400) > C.BURST                        # the fastest beat still has the whole click
    for bad in (0, 19, 401, -5):
        with pytest.raises(ValueError):
            ctl.period(bad)


def test_words_one_per_field_on_last():
    d = C.FREE[0]
    w = ctl.words(d, bpm=120, accent=4, level=3, on=True, restart=0x1_0000_0005)
    assert w == [(d + 4, 24000), (d + 8, 4), (d + 12, 3), (d + 16, 5), (d + 0, 1)]
    assert ctl.words(d, on=False) == [(d, 0)]
    with pytest.raises(AssertionError):
        ctl.words(d, level=8)


class FakePoke:
    def __init__(self):
        self.log = []

    def patch_atomic(self, addr, data):
        assert addr % 4 == 0 and 0 < len(data) <= 16
        self.log.append(("atomic", addr, data))

    def write(self, addr, data):
        self.log.append(("write", addr, data))


def test_plan_pair_and_upload_order():
    d = C.FREE[0]
    start, end = ctl.room("free", C.GAP[0], d)
    assert (start, end) == (d + C.SAMPLES, C.FREE[1]) and (end - start) // 2 == 4604
    samples, slots = ctl.plan_pair([1, 2, 3], [4, 5], d, start, end)
    assert samples == [(start, struct.pack("<5h", 1, 2, 3, 4, 5))]
    n, a = (start, 3), (start + 6, 2)
    assert slots == [(d + C.OFF["normal"], n + a + n * 11)]
    p = FakePoke()
    assert ctl.upload(p, samples, slots, d, on=1) == 1
    assert p.log[0] == ("atomic", d, struct.pack("<I", 0))                   # off first
    assert p.log[1] == ("write", start, samples[0][1])
    pairs = [x for x in p.log[2:-1]]
    assert [len(b) for k, _, b in pairs if k == "atomic"] == [16] * 6 + [8]   # address and count always together
    assert b"".join(b for _, _, b in pairs) == struct.pack("<26I", *slots[0][1])
    assert pairs[0][1] == d + C.OFF["normal"] and p.log[-1] == ("atomic", d, struct.pack("<I", 1))   # on as it was
    with pytest.raises(AssertionError):
        ctl.plan_pair([0] * 3000, [0] * 1605, d, start, end)


def test_plan_count():
    d = C.FREE[0]
    start, end = ctl.room("sdram", C.GAP[0], d)
    xs = [[n] * (100 + n) for n in range(12)]
    samples, slots = ctl.plan_count(xs, d, start, end)
    (addr, ws), = slots
    assert addr == d + C.OFF["beat0"] and len(ws) == 24
    assert ws[0::2][0] == start and all(ws[2 * k + 1] == 100 + k for k in range(12))
    assert ws[2 * 11] == start + 2 * sum(100 + k for k in range(11))
    assert len(samples[0][1]) == 2 * sum(100 + k for k in range(12))


def test_wav_dry(tmp_path, capsys):
    ctl.main(["wav", "--synth", "cowbell", "--dry", str(tmp_path)])
    out = capsys.readouterr().out
    assert "normal:" in out and "accent:" in out and "(free" in out
    ctl.main(["wav", "--synth", "cowbell", "--to", "sdram", "--dry", str(tmp_path / "s")])
    assert "(sdram" in capsys.readouterr().out


def small_bank():
    a, b, c = [1, 2, 3], [4, 5], [6]
    return [("CLICK", a, [b] + [a] * 11), ("COUNT", c, [[10 + n] * (n + 1) for n in range(12)])]


def test_bank_layout():
    entries = small_bank()
    blob, tables = ctl.build_bank(entries, cur=1)
    B = ctl.BANK
    assert struct.unpack_from("<4I", blob) == (0x42444E53, 2, 1, 0) and blob[:4] == b"SNDB"
    for i, (name, normal, beats) in enumerate(entries):
        e = 16 + 128 * i
        assert blob[e:e + 12] == name.encode().ljust(12, b"\0") and struct.unpack_from("<I", blob, e + 12) == (0,)
        words = struct.unpack_from("<26I", blob, e + 16)
        assert words == tables[i] and blob[e + 120:e + 128] == bytes(8)
        for k, x in enumerate([normal] + beats):                         # normal at +16, beat k at +24 + 8k
            addr, n = words[2 * k], words[2 * k + 1]
            assert n == len(x) and B + 0x1000 <= addr and (addr - B) % 2 == 0
            assert struct.unpack_from(f"<{n}h", blob, addr - B) == tuple(x)
    assert blob[16 + 128 * 2:0x1000] == bytes(0x1000 - 16 - 256)
    assert tables[0][2:4] != tables[0][0:2] and all(tables[0][2 * k:2 * k + 2] == tables[0][0:2] for k in range(2, 13))
    assert len(blob) == 0x1000 + 2 * (3 + 2 + 1 + sum(range(1, 13)))      # a sound used twice is stored once


def test_bank_limits():
    with pytest.raises(AssertionError):
        ctl.build_bank([("toolongname1", [1], [[1]] * 12)])
    with pytest.raises(AssertionError):
        ctl.build_bank([("lower", [1], [[1]] * 12)])
    with pytest.raises(AssertionError):
        ctl.build_bank(small_bank() * 9)                                    # 18 entries
    with pytest.raises(AssertionError):
        ctl.build_bank([("BIG", [0] * 430000, [[1]] * 12)])               # past BANK_END
    assert ctl.BANK == 0x29830000 and ctl.BANK_END == ctl.SDRAM[1] == 0x29900000


def test_wav_goes_after_a_loaded_bank():
    none = ctl.BANK + 0x1000
    assert ctl.after_bank(None) == none and ctl.after_bank(bytes(2064)) == none       # no bank: after its table
    assert ctl.room("sdram", 0, C.FREE[0]) == (none, ctl.SDRAM[1])
    blob, tables = ctl.build_bank(small_bank() + [("OFF", [], [[]] * 12)])
    head = blob[:16 + 16 * 128]
    end = ctl.BANK + len(blob)
    assert ctl.after_bank(head) == end + 3 & ~3 and ctl.room("sdram", 0, C.FREE[0], head)[0] == end + 3 & ~3
    bad = bytearray(head)
    struct.pack_into("<2I", bad, 16 + 16, 0x10000000, 5)                    # (a slot outside SDRAM: not counted)
    assert ctl.after_bank(bytes(bad)) == ctl.after_bank(head)
    big = bytearray(head)
    struct.pack_into("<2I", big, 16 + 16, ctl.SDRAM[1] - 10, 100)          # (past the span: clamped, room 0)
    assert ctl.after_bank(bytes(big)) == ctl.SDRAM[1]
    samples, slots = ctl.plan_count([[1] * 10] * 12, C.FREE[0], *ctl.room("sdram", 0, C.FREE[0], head))
    assert samples[0][0] >= end                                             # the count lands past the bank


def test_apply_order():
    _, tables = ctl.build_bank(small_bank())
    p = FakePoke()
    d = C.FREE[0]
    ctl.apply_entry(p, d, tables[1])
    assert len(p.log) == 39 and all(k == "atomic" and len(b) == 4 for k, _, b in p.log)
    for k in range(13):                                                     # normal (+48), then beat0..11 (+56..)
        at = d + 48 + 8 * k
        (_, a0, b0), (_, a1, b1), (_, a2, b2) = p.log[3 * k:3 * k + 3]
        assert (a0, b0) == (at + 4, struct.pack("<I", 0))                    # len := 0
        assert (a1, b1) == (at, struct.pack("<I", tables[1][2 * k]))         # addr
        assert (a2, b2) == (at + 4, struct.pack("<I", tables[1][2 * k + 1]))  # len
    assert C.OFF["normal"] == 48 and C.OFF["beat0"] == 56 and C.OFF["beat11"] == 144


def test_bank_dry(tmp_path):
    import click_sounds as S
    vcsl, count = tmp_path / "vcsl", tmp_path / "count"
    vcsl.mkdir()
    count.mkdir()
    for f in ("woodblock", "claves", "cowbell", "agogo", "stick"):
        for sfx in ("_n", "_a"):
            S.write_wav(str(vcsl / f"{f}{sfx}.wav"), [0, 9000, -8000, 7000, -6000] * 40)
    for w in S.COUNT:
        S.write_wav(str(count / f"{w}.wav"), [0, 5000, -5000] * 50)
    blob, tables = ctl.bank(ctl.argparse.Namespace(vcsl=str(vcsl), count=str(count), cur=0, dry=str(tmp_path / "o")),
                            None)
    assert (tmp_path / "o" / "bank.bin").read_bytes() == blob
    names = [blob[16 + 128 * i:28 + 128 * i].rstrip(b"\0").decode() for i in range(8)]
    assert names == ["CLICK", "WOODBLOCK", "CLAVES", "COWBELL", "AGOGO", "STICK", "COUNT", "OFF"]
    assert struct.unpack_from("<I", blob, 4)[0] == 8
    off = tables[7]
    assert off[1::2] == (0,) * 13 and len(set(off[0::2])) == 1 and off[0] <= ctl.BANK + len(blob)   # all empty
    stick = tables[5]
    n = struct.unpack_from(f"<{stick[1]}h", blob, stick[0] - ctl.BANK)
    a = struct.unpack_from(f"<{stick[3]}h", blob, stick[2] - ctl.BANK)
    assert max(map(abs, n)) == round(max(map(abs, a)) * 10 ** (-8 / 20))  # the normal beat 8 dB below the accent


def test_bank_export_is_what_metro_bank_reads(tmp_path):
    import click_sounds as S
    import metro_bank as MB
    entries = [("WOODBLOCK", [1, 2, 3], [[4, 5]] + [[1, 2, 3]] * 11), ("COUNT", [9], [[k + 1] * 3 for k in range(12)]),
               ("CLICK", [1], [[2]] + [[1]] * 11), ("OFF", [], [[]] * 12)]
    files = ctl.export_sounds(entries, str(tmp_path))
    assert files == ["woodblock_normal", "woodblock_beat1"] + [f"count_{w}" for w in S.COUNT]
    assert MB.read_wav(str(tmp_path / "woodblock_beat1.wav")) == [4, 5]
    assert MB.read_wav(str(tmp_path / "count_twelve.wav")) == [12] * 3
