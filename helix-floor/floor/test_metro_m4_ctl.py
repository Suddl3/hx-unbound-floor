"""auto/metro_m4_ctl.py and auto/metro_mode_ctl.py with a fake link (no Floor): the status block decoded, and the
marker words set only into a mode data block that holds its magic, with the re-send flag."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "auto"))
sys.path.insert(0, HERE)
import metro_m4  # noqa: E402
import metro_mode  # noqa: E402
import metronome  # noqa: E402
import metro_m4_ctl as T  # noqa: E402
import metro_mode_ctl as C  # noqa: E402

MM, MD = 0x10017D9C, 0x10016B7C


class Mem(dict):
    def read(self, a, n):
        return bytes(self.get(a + i, 0) for i in range(n))

    def write(self, a, b):
        for i, x in enumerate(b):
            self[a + i] = x


@pytest.fixture
def mem():
    m = Mem()
    words = {n: 0 for n in metronome.STATUS_WORDS}
    words.update(magic=metronome.STATUS_MAGIC, ticks=77, mask=0x7F, state=7 | 1 << 8 | 4 << 16 | 1 << 24,
                 mm_data=MM, metro_data=MD, tx=0x20006755)
    m.write(metronome.STATUS, struct.pack(f"<{len(words)}I", *words.values()))
    m.write(MM, struct.pack("<I", metro_mode.MAGIC))
    m.write(MD + metro_m4.OFF["follow"], struct.pack("<I", 1))
    return m


def test_status(mem):
    st = T.status_block(mem)
    assert st["ticks"] == 77 and st["mm_data"] == MM
    text = T.show(st)
    assert "on (FS5)" in text and "running" in text and "'post'" in text and "tx 0x20006755" in text
    assert T.follower(mem, st)["follow"] == 1
    assert T.status_block(Mem()) is None


def test_set_marker(mem):
    at = C.data_at(mem)
    assert C.set_word(mem, mem, at, "mark_on", "TIC") == "mark_on = 'TIC'"
    assert mem.read(at + metro_mode.OFF["mark_on"], 8) == b"TIC\0\0\0\0\0"
    assert struct.unpack("<I", mem.read(at + metro_mode.OFF["shown_on"], 4))[0] == 2
    assert C.set_word(mem, mem, at, "mark_geo", "0x06000066") == "mark_geo = 0x06000066"
    for name, value in (("mark_on", "TOO LONG!"), ("enabled", "1"), ("tap_beat", "0")):
        with pytest.raises(SystemExit):
            C.set_word(mem, mem, at, name, value)
    mem.write(at, bytes(4))
    with pytest.raises(SystemExit):
        C.set_word(mem, mem, at, "mark_cw", "6")
    with pytest.raises(SystemExit):
        C.data_at(Mem())
