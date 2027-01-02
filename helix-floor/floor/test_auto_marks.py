"""The Auto marks in a preset (m4/metro_preset.c: mp_mark and the others), in the emulator as test_metro_preset.py: kept by
stock's own save and load, beside a preset's metronome values, and by the module of a firmware that does not know them."""
import json
import os
import random
import struct
import subprocess

import pytest

import metro_emu as E
import metronome
from test_metro_preset import (BUILT, LOADING, TAIL_A, TAIL_B, Unit, own, parse, presets, section, value, with_section)

pytestmark = pytest.mark.skipif(not (E.MNLFI and E.STOCK),
                                reason="set HX_FLOOR_HXF and METRO_IMAGE_HXF (MNLFI, METRONOME=0)")
IDS = (380, 516, 572, 383, 768)                             # a capture's versions, places 0..4
BLOCKS = [b for b in range(40) if 1 <= b % 10 <= 8]         # a preset's 32 block places, as stock numbers them
NO_BLOCKS = [b for b in range(40) if b not in BLOCKS] + [40, 41, 51, 255, 256 + 1, 0x80000001, 0xFFFFFFFF]
NO_VERSIONS = (0, 1, 379, 381, 517, 767, 769, 380 + 0x10000, 0xFFFFFFFF)
BEFORE = "d9c0908d"                                         # a main whose module does not know the marks


def packed(marks, tail=bytes(3)):
    """{block: version place} -> bytes 8..22."""
    n = 0
    for b, place in marks.items():
        n |= (place + 1) << 3 * BLOCKS.index(b)
    return n.to_bytes(12, "little") + tail


def marked(marks, beats=None, accent=0, tail=bytes(3), flags=0):
    flags |= (2 if marks else 0) | (0 if beats is None else 1)
    return section(flags=flags, beats=2 if beats is None else beats, accent=accent, more=packed(marks, tail))


def read(f):
    """{block: version place} by mp_mark, every block with every version."""
    out = {}
    for b in BLOCKS:
        on = [k for k, i in enumerate(IDS) if f.call(f.syms["mp_mark"], b, i)]
        assert len(on) <= 1
        if on:
            out[b] = on[0]
    return out


def do(f, name, a, b=0, on=0):
    f.mu.reg_write(E.UC_ARM_REG_R2, on)
    return f.call(f.syms["mp_mark_" + name], a, b)


def refuses_all(f, want):
    return [do(f, "set", 1, 380, 1), do(f, "set", 1, 380, 0), do(f, "clear", 1), do(f, "move", 1, 2),
            do(f, "copy", 1, 2)] == [want] * 5


@pytest.fixture
def f():
    u = Unit()
    u.have(presets()[0])
    return u


def test_the_functions_are_in_the_modules_symbols(f):
    code, syms = metronome.build(E.AT, {})
    at = [syms[n] for n in metronome.MARK_FUNCTIONS]
    assert len(set(at)) == 5 and all(E.AT <= a < E.AT + len(code) for a in at)
    assert metronome.MARK_FUNCTIONS[0] == "mp_mark"


def test_every_block_and_version_through_save_and_load(f):
    for i, b in enumerate(BLOCKS):
        place = i % 5
        own(f)
        assert do(f, "set", b, IDS[place], 1) == 1 and f.edited == [1]
        assert read(f) == {b: place} and f.val() == 0
        data = f.save()
        assert data == with_section(presets()[0], marked({b: place}))
        for tail in (TAIL_A, TAIL_B):
            assert f.send(tail) == data
        own(f)
        assert read(f) == {}
        f.load(data)
        assert read(f) == {b: place} and f.edited == []
        own(f)
        f.receive(data)
        assert read(f) == {b: place} and f.edited == []


def test_all_32_blocks_at_once(f):
    want = {b: (i * 3) % 5 for i, b in enumerate(BLOCKS)}
    for b, place in want.items():
        assert do(f, "set", b, IDS[place], 1) == 1
    assert read(f) == want and f.sec() == marked(want)[2:]


@pytest.mark.parametrize("values", [None, (2, 0), (7, 1), (12, 0)])
def test_beside_the_metronomes_values(values, f):
    beats, accent = values or (None, 0)
    v = value(*values) if values else 0
    own(f, section(flags=1, beats=beats, accent=accent) if values else None)
    assert do(f, "set", 13, 572, 1) == 1 and do(f, "set", 38, 768, 1) == 1
    assert f.val() == v and f.sec() == marked({13: 2, 38: 4}, beats, accent)[2:]
    f.load(f.save())
    assert f.val() == v and read(f) == {13: 2, 38: 4}
    for new in (value(5, 0), 0, value(9, 1)):                   # the metronome's writes keep the marks
        assert f.put_own(new) == b"\xc0" and f.val() == new and read(f) == {13: 2, 38: 4}
    assert do(f, "clear", 13) == 1 and do(f, "clear", 38) == 1  # the last mark gone: the values are still there
    assert f.val() == value(9, 1) and f.sec() == section(beats=9, accent=1)[2:]
    assert f.put_own(0) == b"\xc0" and f.sec() == bytes(24) and f.save() == presets()[0]


def test_the_last_mark_gone_leaves_no_section(f):
    for last in (lambda: do(f, "clear", 21), lambda: do(f, "set", 21, 383, 0), lambda: do(f, "move", 1, 21)):
        own(f)
        do(f, "set", 21, 383, 1)
        assert last() == 1 and f.sec() == bytes(24) and f.save() == presets()[0]


def test_another_model_in_its_place_is_not_on_auto(f):
    do(f, "set", 4, 516, 1)
    assert [f.call(f.syms["mp_mark"], 4, i) for i in IDS + NO_VERSIONS] == [0, 1] + [0] * (len(IDS + NO_VERSIONS) - 2)
    assert do(f, "set", 4, 380, 1) == 1 and read(f) == {4: 0}   # one mark a block: the newest
    assert do(f, "set", 4, 768, 0) == 1 and read(f) == {}       # off: whatever it was made for


def test_what_has_no_mark(f):
    do(f, "set", 1, 380, 1)
    before = f.sec()
    f.edited.clear()
    for b in NO_BLOCKS:
        assert f.call(f.syms["mp_mark"], b, 380) == 0
        assert [do(f, "set", b, 380, 1), do(f, "set", b, 380, 0), do(f, "clear", b), do(f, "move", 1, b),
                do(f, "move", b, 1), do(f, "copy", 1, b), do(f, "copy", b, 1)] == [0] * 7, b
    for i in NO_VERSIONS:
        assert do(f, "set", 1, i, 1) == 0 and do(f, "set", 2, i, 1) == 0
    assert f.sec() == before and f.edited == []


def test_only_a_change_marks_the_preset_edited(f):
    for change in (("clear", 5), ("set", 5, 380, 0), ("move", 5, 6), ("copy", 5, 6)):
        assert do(f, *change) == 1 and f.edited == [] and f.sec() == bytes(24)
    do(f, "set", 5, 380, 1)
    do(f, "set", 6, 380, 1)
    f.edited.clear()
    for change in (("set", 5, 380, 1), ("copy", 5, 6), ("copy", 5, 5), ("move", 5, 5), ("clear", 7)):
        assert do(f, *change) == 1 and f.edited == [] and read(f) == {5: 0, 6: 0}


def test_any_row_of_changes(f):
    """Set, clear, move and copy at random against a dict, with the metronome's values and the three free bytes kept."""
    rnd, want = random.Random(7), {}
    own(f, section(beats=7, accent=1, more=bytes(12) + b"\x11\x22\x33"))
    for _ in range(400):
        a, b, place = rnd.choice(BLOCKS), rnd.choice(BLOCKS), rnd.randrange(5)
        was, what = dict(want), rnd.choice(("set", "set", "set", "off", "clear", "move", "copy"))
        n = len(f.edited)
        if what == "set":
            want[a] = place
            r = do(f, "set", a, IDS[place], 1)
        elif what in ("off", "clear"):
            want.pop(a, None)
            r = do(f, "set", a, IDS[place], 0) if what == "off" else do(f, "clear", a)
        else:
            mark = want.get(a)
            if what == "move":
                want.pop(a, None)
            want.pop(b, None)
            if mark is not None:
                want[b] = mark
            r = do(f, what, a, b)
        assert r == 1 and len(f.edited) == n + (want != was)
        assert f.sec() == marked(want, 7, 1, b"\x11\x22\x33")[2:]
    assert read(f) == want


@pytest.mark.parametrize("code", (6, 7))
def test_codes_never_written_read_as_no_mark(code, f):
    n = sum(code << 3 * i for i in range(32))
    s = section(flags=3, beats=5, more=n.to_bytes(12, "little") + bytes(3))
    f.load(presets()[0] + s)
    assert read(f) == {} and f.val() == value(5, 1) and f.save()[-26:] == s
    assert do(f, "set", 18, 516, 1) == 1 and read(f) == {18: 1}
    assert do(f, "copy", 1, 18) == 1 and read(f) == {}
    for b in BLOCKS:
        assert do(f, "clear", b) == 1
    assert f.sec() == section(beats=5)[2:]


def test_without_their_bit_the_bytes_are_no_marks(f):
    """Bytes 8..19 of a section without bit 1: no marks, kept by the metronome's writes, gone with the first mark."""
    junk = packed({b: 0 for b in BLOCKS}, b"\x07\x08\x09")
    own(f, section(flags=1, beats=5, more=junk))
    assert read(f) == {}
    assert do(f, "clear", 1) == 1 and do(f, "move", 1, 2) == 1 and f.edited == []
    assert f.put_own(value(6, 1)) == b"\xc0" and f.sec() == section(beats=6, more=junk)[2:]
    assert do(f, "set", 11, 572, 1) == 1 and f.sec() == marked({11: 2}, 6, 1, b"\x07\x08\x09")[2:]


def test_other_values_bits_are_kept(f):
    own(f, section(flags=0b1100, beats=2, accent=0, more=bytes(12) + b"\x01\x02\x03"))
    assert do(f, "set", 1, 380, 1) == 1 and do(f, "clear", 1) == 1
    assert f.sec() == section(flags=0b1100, beats=2, accent=0, more=bytes(12) + b"\x01\x02\x03")[2:]


def test_a_newer_versions_section(f):
    new = section(version=2, flags=2, more=packed({1: 0}))
    f.load(presets()[0] + new)
    f.edited.clear()
    assert read(f) == {} and refuses_all(f, 2)
    assert f.edited == [] and f.save()[-26:] == new


@pytest.mark.parametrize("busy", (0, 1))
def test_refused_while_a_preset_loads(busy, f):
    do(f, "set", 1, 380, 1)
    before = f.sec()
    f.edited.clear()
    if busy:
        f.put(f.syms["mp_data"] + metronome.PRESET_OFF["busy"], 1)
        assert f.call(f.syms["mp_mark"], 1, 380) == 0
    else:
        f.mu.mem_write(LOADING, b"\x01")
        assert f.call(f.syms["mp_mark"], 1, 380) == 1           # (the section is the new preset's by then)
    assert refuses_all(f, 0) and f.sec() == before and f.edited == []


def test_another_presets_marks_never_stay(f):
    do(f, "set", 1, 380, 1)
    for data in (presets()[1], b"", presets()[1] + section(beats=5)):
        own(f, marked({1: 0}))
        f.load(data)
        assert read(f) == {}
    own(f, marked({1: 0}))
    f.load(presets()[1] + marked({2: 1}), -7, -7)
    assert read(f) == {}


def test_a_whole_preset_from_the_computer_without_a_section(f):
    """The marks stay, as the metronome's values do; with a section they are the section's."""
    own(f, marked({1: 0}))
    f.receive(presets()[1])
    assert read(f) == {1: 0}
    f.receive(presets()[1] + section(beats=5))
    assert read(f) == {} and f.val() == value(5, 1)


def test_interrupts_are_as_before(f):
    for mask in (0, 1):
        for call in (("set", 1, 380, 1), ("set", 1, 380, 1), ("move", 1, 2), ("copy", 2, 3), ("clear", 2), ("clear", 99)):
            f.mu.reg_write(E.UC_ARM_REG_PRIMASK, mask)
            do(f, *call)
            assert f.mu.reg_read(E.UC_ARM_REG_PRIMASK) == mask
        f.call(f.syms["mp_mark"], 3, 380)
        assert f.mu.reg_read(E.UC_ARM_REG_PRIMASK) == mask
    f.mu.reg_write(E.UC_ARM_REG_PRIMASK, 0)


# ---- a firmware that does not know the marks

def _shown(name):
    r = subprocess.run(["git", "show", f"{BEFORE}:./m4/{name}"], cwd=E.HERE, capture_output=True)
    if r.returncode:
        pytest.skip(f"no {BEFORE} in this clone")
    return r.stdout


@pytest.fixture
def before(monkeypatch):
    """The Unit with the module of BEFORE, as its builds carry it."""
    if BUILT:
        pytest.skip("a finished image has its own module")
    e = json.loads(_shown("metronome.json"))["modules"][f"{E.AT:#x} look"]
    code, syms = _shown(e["file"]), {k: int(v, 16) for k, v in e["symbols"].items()}
    assert "mp_mark" not in syms
    monkeypatch.setitem(metronome._CACHE, E.AT, (code, syms))
    monkeypatch.setattr(E, "_MODULE", {})
    u = Unit()
    at = syms["mp_set"] - E.AT
    assert u.syms["mp_set"] == syms["mp_set"] and u.read(syms["mp_set"], 64) == code[at:at + 64] and "mp_mark" not in u.syms
    u.have(presets()[0])
    return u


@pytest.mark.parametrize("beats", (None, 5))
def test_a_firmware_without_them_keeps_them(beats, f, before):
    marks = {1: 0, 18: 3, 38: 4}
    u, s = before, marked(marks, beats)
    data = with_section(presets()[0], s)
    for arrive in (u.load, u.receive):
        own(u)
        arrive(data)
        assert u.val() == (value(5, 0) if beats else 0) and u.sec() == s[2:]
        assert u.save() == data and u.send() == data
        for v in (value(9, 1), 0, value(3, 0)):
            n = len(u.edited)
            changed = v != u.val()
            assert u.put_own(v) == b"\xc0" and u.val() == v and len(u.edited) == n + changed
            b, a = ((v - 1) // 2 + 2, (v - 1) % 2) if v else (None, 0)
            assert u.save() == with_section(presets()[0], marked(marks, b, a))
    u.load(data, 1)                                             # its own save in a load
    assert bytes(u.file) == data
    f.load(u.save())                                            # and back in a firmware that knows them
    assert read(f) == marks
