"""A preset's own metronome values (m4/metro_preset.c), in the emulator with the module in a real image (metro_emu):
stock's own save, load, whole-preset receive and send, and the editor's commands 0x18 / 0x19, with every factory preset.

Replaced: the file system (a file is a bytearray), stock's writers of the single sections (they put the factory preset's
own bytes out, through the same writer and table words) and its reader of a preset's content (0x280fe4e0, 0x280fdeb4: the
tests give its answer). Not here: a real eMMC, two tasks at once."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import metro_emu as E  # noqa: E402
import metronome  # noqa: E402

pytestmark = pytest.mark.skipif(not (E.MNLFI and E.STOCK),
                                reason="set HX_FLOOR_HXF and METRO_IMAGE_HXF (MNLFI, METRONOME=0)")
# METRO_BUILT_HXF and METRO_BUILT_AT: a finished METRONOME=1 image with Look A and where its module is: the same tests on it
BUILT, BUILT_AT = os.environ.get("METRO_BUILT_HXF"), os.environ.get("METRO_BUILT_AT", "0x10018000")
MK = 4
SLOT = E.SCRATCH + 0x3100                                   # stock's record of the slot
CHOOSE = 0x28104484                                         # a preset chosen, on every way: stock's (setlist, slot)
POWER_ON = 0x280938FC                                       # stock's start of the app calls it here, before our boot stub
LOADING = 0x2818A325
LIMIT = 20480
MAGIC = b"\xa9l6-helix\0"
SAVE, LOAD, BLOB = 0x28106AF4, 0x28106D8C, 0x28106A24
TABLE, TAIL_A, TAIL_B = 0x280FDA64, 0x280FDB94, 0x280FDC74
READER, BLOB_READER = 0x280FE4E0, 0x280FDEB4
EDITED, REPLY, REPLY_ERROR = 0x28091EC4, 0x280ED960, 0x280EDAC0
PAINT, ASKED = 0x2808A060, 0x28175304                       # the paint request (view, layer), and its flag for the view
HOME_VIEW = 0x2818C21C                                      # +0 shown, +0x186d edited
OBJ = 0x281EE64C                        # the preset file being loaded; its file at +0x18
WRITER, COUNTER, HOSTBUF, REQ, REC = (E.SCRATCH + x for x in (0x3000, 0x3010, 0x4000, 0x2000, 0x2800))
COMMANDS = 0x281C927C
NUMBER = 238


def section(flags=1, beats=7, accent=1, version=1, mark=b"HXUM", more=bytes(15), total=None):
    s = mark + bytes([version, flags, beats - 2, accent]) + more
    assert len(s) == 23
    return b"\x0d\xb8" + s + bytes([sum(s) & 0xFF if total is None else total])


def value(beats, accent):
    return 1 + 2 * (beats - 2) + accent


def skip(b, i):
    """The end of the MessagePack value at i."""
    c = b[i]
    if c < 0x80 or c >= 0xE0 or c in (0xC0, 0xC2, 0xC3):
        return i + 1
    if c < 0x90 or 0xDE <= c <= 0xDF:
        n, i = (c & 15, i + 1) if c < 0x90 else (int.from_bytes(b[i + 1:i + (3 if c == 0xDE else 5)], "big"), i + (3 if c == 0xDE else 5))
        for _ in range(2 * n):
            i = skip(b, i)
        return i
    if c < 0xA0 or 0xDC <= c <= 0xDD:
        n, i = (c & 15, i + 1) if c < 0xA0 else (int.from_bytes(b[i + 1:i + (3 if c == 0xDC else 5)], "big"), i + (3 if c == 0xDC else 5))
        for _ in range(n):
            i = skip(b, i)
        return i
    if c < 0xC0:
        return i + 1 + (c & 31)
    if c in (0xC4, 0xC5, 0xC6, 0xD9, 0xDA, 0xDB):
        w = {0xC4: 1, 0xC5: 2, 0xC6: 4, 0xD9: 1, 0xDA: 2, 0xDB: 4}[c]
        return i + 1 + w + int.from_bytes(b[i + 1:i + 1 + w], "big")
    return i + 1 + {0xCA: 4, 0xCB: 8, 0xCC: 1, 0xCD: 2, 0xCE: 4, 0xCF: 8, 0xD0: 1, 0xD1: 2, 0xD2: 4, 0xD3: 8}[c]


def parse(b):
    """A whole preset -> (its 12 table words, its map's count, [(key, value's bytes)] in order, where the map ends)."""
    assert b.startswith(MAGIC) or b[1:10] == MAGIC[1:], b[:12]
    o = len(MAGIC)
    assert b[o:o + 3] == b"\xda\x00\x30"
    words = struct.unpack_from("<12I", b, o + 3)
    i = o + 3 + 48
    assert words[0] == i and 0x80 <= b[i] <= 0x8F
    n, out, i = b[i] & 15, [], i + 1
    for _ in range(n):
        e = skip(b, i + 1)
        out.append((b[i], b[i + 1:e]))
        i = e
    return words, n, out, i


def with_section(base, sec):
    """A file of stock's with sec (26 bytes) as ours has to write it."""
    words, n, sections, _ = parse(base)
    o, end = words[0], len(base) + len(sec)
    if 12 not in dict(sections):
        words = words[:10] + (end, end)
    return base[:len(MAGIC) + 3] + struct.pack("<12I", *words) + bytes([base[o] + 1]) + base[o + 1:] + sec


_PRESETS = []


def presets():
    """The factory presets of the stock file: [bytes]."""
    if not _PRESETS:
        data = E.pa.get_entry_swapped(E.pa.load_l6ia_from_any(E.STOCK)[0], 11)
        i = 0
        while (i := data.find(MAGIC[1:], i)) >= 0:
            _PRESETS.append(bytes(data[i - 1:i - 1 + parse(data[i - 1:i + 0x6000])[3]]))
            i += 8
    return _PRESETS


def call_to(at, to):
    """The bytes of stock's call (bl) at `at` of `to`."""
    o = (to - at - 4) >> 1
    s, i1, i2 = o >> 23 & 1, o >> 22 & 1, o >> 21 & 1
    return struct.pack("<2H", 0xF000 | s << 10 | o >> 11 & 0x3FF, 0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | o & 0x7FF)


def register(f):
    """Stock's registrations of the commands 0x18 and 0x19."""
    f.call(0x280F5008)
    f.call(0x280F502C)


class Unit(E.Floor):
    """The Floor with a preset (dict of sections) in the edit buffer and one file. hooked=False: the same image without
    the module's hooks, so stock's own behaviour."""

    def __init__(self, hooked=True, dot=False, boot=True):
        super().__init__(BUILT, init=False, placed=int(BUILT_AT, 0)) if BUILT else super().__init__(init=False)
        self.no_write_hook()                                    # (metro_emu: it makes Unicorn drop instructions)
        if not hooked:
            for a, want, _ in metronome.PRESET_SITES:
                self.mu.mem_write(a, bytes.fromhex(want))
        if hooked and boot:
            self.init()
        self.hooked = hooked
        self.file = bytearray()
        self.pos = self.snap = 0
        self.refuse_at = None                                  # a write that would pass this offset fails
        self.sections = {}
        self.edited, self.replies, self.loads = [], [], []
        self.reads = []                                        # the reader's answers, in turn (then 0)
        self.log = []                                          # the file's opening, reads, closing, making anew
        self.during = None                                     # called while stock reads the preset
        for a in (0x281078C4, 0x281048D8, 0x281048DC, 0x280FBEA0, 0x28114A1C, 0x28137FD8, 0x28091E88,
                  0x2808EF64, 0x2810505C, 0x281050B0, 0x281050CC, 0x28103874, 0x281127FC, 0x28106C54,
                  0x28109CE8, 0x280FC5FC, 0x281043EC):
            self.stub(a, lambda r: 0)
        self.stub(0x28106204, lambda r: SLOT)
        self.stub(0x28091EAC, lambda r: 1)
        self.stub(0x2813818C, lambda r: int(12 in self.sections))
        self.stub(0x2808EEF4, self._create)
        self.stub(0x28104FE0, self._write_file)
        self.stub(0x28112990, self._seek_file)
        self.stub(0x280FDB08, lambda r: self.emit(r[0], self.sections[7]))
        self.stub(0x28101560, self._snapshot)
        self.stub(0x280FBA40, self._rest)
        self.stub(0x28104164, self._open)
        self.stub(0x28103EEC, self._close)
        self.stub(0x2810396C, lambda r: 1)
        self.stub(READER, self._reader)
        self.stub(BLOB_READER, self._reader)
        self.stub(0x281123EC, self._seek_file)
        self.stub(0x28112338, self._read_file)
        if dot:                                                # stock's own mark and request, down to its locks
            for a in (0x28156758, 0x28156980, 0x281568F0, 0x2808EE38, 0x2808EE44, 0x28092920):
                self.stub(a, lambda r: 0)
            self.stub(0x28093000, lambda r: 1)
        else:
            self.stub(EDITED, lambda r: self.edited.append(r[0]) or 0)
            self.stub(PAINT, lambda r: 0)
        self.stub(REPLY, lambda r: self.replies.append(
            self.read(r[3], self.get(self.mu.reg_read(E.UC_ARM_REG_SP)))) or 0)
        self.stub(REPLY_ERROR, lambda r: self.replies.append(r[2] - (1 << 32 if r[2] >> 31 else 0)) or 0)

    def stub(self, at, fn):
        def h(u, a, s, _):
            r = [u.reg_read(x) for x in (E.UC_ARM_REG_R0, E.UC_ARM_REG_R1, E.UC_ARM_REG_R2, E.UC_ARM_REG_R3)]
            u.reg_write(E.UC_ARM_REG_R0, (fn(r) or 0) & 0xFFFFFFFF)
            u.reg_write(E.UC_ARM_REG_PC, u.reg_read(E.UC_ARM_REG_LR))
        self.mu.hook_add(E.UC_HOOK_CODE, h, begin=at, end=at)

    # ---- the file ----
    def _write_file(self, r):
        data = self.read(r[1], r[2])
        return self._put(data)

    def _put(self, data):
        if self.refuse_at is not None and self.pos + len(data) > self.refuse_at:
            return -5
        self.file[self.pos:self.pos + len(data)] = data
        self.pos += len(data)
        return len(data)

    def _create(self, r):
        self.log.append("create")
        self.file, self.pos, self.snap = bytearray(), 0, 0
        return WRITER

    def _close(self, r):
        self.log.append("close")
        return 0

    def _seek_file(self, r):
        self.pos = r[1]
        return self.pos

    def _read_file(self, r):
        self.log.append("read")
        n = min(r[2], 512 - self.pos % 512)                    # (stock's reader stops at the end of a block)
        data = bytes(self.file[self.pos:self.pos + n])
        self.mu.mem_write(r[1], data)
        self.pos += len(data)
        return len(data)

    def _open(self, r):
        f = r[0] + 0x18
        self.pos = 0
        self.put(f + 0x30, len(self.file))
        self.mu.mem_write(f + 0x42, b"\x01" if self.file else b"\0")
        self.put(r[0] + 0x6C, 1 if self.file[:len(MAGIC)] == MAGIC else 0)
        return 0

    def _reader(self, r):
        self.loads.append(self.val())
        if self.during:
            self.during()
        return self.reads.pop(0) if self.reads else 0

    # ---- stock's section writers, as their effect on the writer and the table ----
    def emit(self, w, data):
        """data through the writer w, as stock's packers do."""
        c, fn = self.get(w), self.get(w + 4)
        if fn == 0x280F23B9:                                   # the computer's buffer
            at = self.get(c)
            if self.get(c + 8) - at < len(data):
                return -1
            self.mu.mem_write(self.get(c + 4) + at, data)
        elif self._put(data) < 0:
            return -1
        self.put(c, self.get(c) + len(data))
        return 0

    def _snapshot(self, r):
        self.emit(r[0], self.sections[self.snap])
        self.snap += 1

    def _rest(self, r):
        w, t = r[0], r[1]
        for key, word in ((3, 3), (4, 4), (2, 5), (5, 6), (6, 7), (10, 9), (12, 10)):
            self.put(t + 4 * word, self.get(self.get(w)))
            if key == 12:                                       # (both words, whether there is one or not)
                self.put(t + 44, self.get(self.get(w)))
            if key in self.sections:
                self.emit(w, bytes([key]) + self.sections[key])

    # ---- what the tests do ----
    def val(self):
        return self.get(self.syms["mp_data"] + metronome.PRESET_OFF["value"])

    def sec(self):
        return self.read(self.syms["mp_data"], 24)

    def have(self, preset):
        self.sections = dict(parse(preset)[2]) if isinstance(preset, bytes) else dict(preset)

    def save(self):
        """Stock's save of the edit buffer to a file -> its bytes."""
        self.file, self.pos, self.snap = bytearray(), 0, 0
        self.call(SAVE, E.SCRATCH + 0x3100, 0)
        return bytes(self.file)

    def send(self, tail=TAIL_B, room=LIMIT):
        """What the computer gets when it reads the edit buffer: the handler's own steps (0x280f3aa0)."""
        self.snap = 0
        t = E.SCRATCH + 0x3200
        self.mu.mem_write(t, bytes(48))
        self.mu.mem_write(HOSTBUF, bytes(LIMIT))
        self.mu.mem_write(HOSTBUF, MAGIC)
        self.mu.mem_write(COUNTER, struct.pack("<3I", len(MAGIC), HOSTBUF, room))
        self.mu.mem_write(WRITER, struct.pack("<2I", COUNTER, 0x280F23B9))
        self.call(TABLE, WRITER, t)
        self.mu.reg_write(E.UC_ARM_REG_R2, 1)
        self.mu.reg_write(E.UC_ARM_REG_R3, 1)
        self.call(tail, WRITER, t)
        n = self.get(COUNTER)
        self.put(COUNTER, len(MAGIC))
        self.call(TABLE, WRITER, t)
        return self.read(HOSTBUF, n)

    def load(self, data, *reads):
        """A preset loaded from its slot by stock's own function; reads: its reader's answers."""
        self.file, self.reads, self.snap = bytearray(data), list(reads), 0
        self.put(E.SCRATCH + 0x3100, 1)
        self.call(LOAD, E.SCRATCH + 0x3100)

    def choose(self, data, *reads):
        """The preset in a slot chosen, by the function every way to choose one calls, the power-on's too."""
        self.file, self.reads, self.snap = bytearray(data), list(reads), 0
        self.put(SLOT, 1)
        for a in (0x2814E028, 0x281059E0, 0x28091E94, 0x28107970, 0x28107AB0, 0x28107AEC, 0x281567E0, 0x281569F8,
                  0x281474D8, 0x281474DC, 0x2809300C):
            self.stub(a, lambda r: 0)
        self.stub(0x280928AC, lambda r: E.SCRATCH)
        self.call(CHOOSE, 0, 5)

    def receive(self, data, answer=0):
        """A whole preset from the computer into the edit buffer."""
        self.reads = [answer]
        self.mu.mem_write(HOSTBUF, bytes(data))
        self.call(BLOB, HOSTBUF, len(data))

    def command(self, number, **params):
        """0x18 (no value) or 0x19 through stock's registrations, its parser and the entry's handler -> the answer."""
        if self.get(COMMANDS + 20 * 0x18 + 8) == 0:
            register(self)
            self.tick()
        cmd = 0x19 if params else 0x18
        body = bytes([0x82 if params else 0x81, 0x76]) + b"\xcd" + struct.pack(">H", number)
        if params:
            body += b"\x77" + params["raw"]
        r = b"\x83\x66\x07\x64" + bytes([cmd]) + b"\x65" + body
        self.mu.mem_write(REQ, r)
        self.mu.mem_write(REC, bytes(0x170))
        self.mu.mem_write(REC, struct.pack("<3IH", REQ, len(r), len(r) - len(body), 7))
        entry = COMMANDS + 20 * cmd
        assert self.read(entry, 1)[0] == cmd
        if self.call(self.get(entry + 4) & ~1, E.SCRATCH + 0x3300, REC) >> 31:
            return "refused by the parser"
        self.replies.clear()
        self.call(self.get(entry + 8) & ~1, E.SCRATCH + 0x3300, REC)
        return self.replies[-1] if self.replies else None

    def get_own(self):
        a = self.command(NUMBER)
        if isinstance(a, int):
            return a
        assert a[:6] == b"\x82\x76\xcd\x00\xee\x77" and a[6] == 0xCD and len(a) == 9
        self.count = a[7]
        return a[8]

    def put_own(self, v, count=None):
        """v written with this load count (None: the one now)."""
        count = self.get(self.syms["mp_data"] + metronome.PRESET_OFF["loads"]) & 0xFF if count is None else count
        return self.command(NUMBER, raw=b"\xcd" + struct.pack(">H", count << 8 | v))


def shown(f):
    d = f.data()
    assert f.get(E.CTL + 8) == (d["beats"] if d["accent_on"] else 0)
    return d["beats"], d["accent_on"]


def own(f, sec=None):
    """The edit buffer has this section (or none), as a preset from the computer brings it."""
    f.receive(b"x" * 100 + (sec or section(flags=0)))
    f.edited.clear()


@pytest.fixture(scope="module")
def stock():
    return Unit(hooked=False)


@pytest.fixture(scope="module")
def ours():
    return Unit()


def test_every_hook_is_in_before_the_boot_stub():
    """In the image from the first instruction on; the module's own start changes none of them."""
    f = Unit(boot=False)
    ours = [bytes.fromhex("dff800f0") + struct.pack("<I", f.syms[name] | 1) for _, _, name in metronome.PRESET_SITES]
    assert [f.read(at, 8) for at, *_ in metronome.PRESET_SITES] == ours
    f.init()
    assert [f.read(at, 8) for at, *_ in metronome.PRESET_SITES] == ours


def test_the_places_are_stocks():
    segs = E.segments(E.STOCK)
    for at, want, _ in metronome.PRESET_SITES:
        assert next(s[at - b:at - b + 8] for b, s in segs if b <= at < b + len(s)).hex() == want


def test_there_are_307_factory_presets():
    assert len(presets()) == 307
    assert any(len(p) > 8000 for p in presets())


@pytest.mark.parametrize("part", range(8))
def test_every_factory_preset_saved_and_sent(part, stock, ours):
    """Without values: the file and what the computer reads are stock's to the byte. With values: every section, the first
    ten table words and the order are stock's; the section is last, the count one higher, the last two words behind it."""
    mine = section(beats=2 + part, accent=part & 1)
    for i, p in enumerate(presets()[part::8]):
        for twelve in ((False, True) if i % 8 == 0 else (12 in dict(parse(p)[2]),)):
            have = dict(parse(p)[2])
            have.pop(12, None)
            if twelve:
                have[12] = b"\x82\x01\x02\x03\x04"
            for f in (stock, ours):
                f.have(have)
            own(ours)
            for tail in (None, TAIL_A, TAIL_B):
                run = (lambda f: f.save()) if tail is None else (lambda f: f.send(tail))
                own(ours)
                base = run(stock)
                assert run(ours) == base
                if have == dict(parse(p)[2]):
                    assert base == p                            # (the replaced writers do what stock's do)
                w0, n0, s0, end0 = parse(base)
                assert end0 == len(base) and dict(s0) == have
                own(ours, mine)
                got = run(ours)
                w1, n1, s1, end1 = parse(got)
                assert end1 == len(got) == len(base) + 26 and got[-26:] == mine
                assert n1 == n0 + 1 and s1 == s0 + [(13, mine[1:])]
                o = w0[0]
                assert got[:len(MAGIC) + 3] == base[:len(MAGIC) + 3] and got[o + 1:-26] == base[o + 1:]
                assert w1[:10] == w0[:10]
                assert w1[10:] == (w0[10:] if twelve else (len(got),) * 2)


def test_saved_then_loaded_gives_the_same_values(ours):
    f = ours
    f.have(presets()[0])
    for beats in range(2, 13):
        for accent in (0, 1):
            own(f, section(beats=beats, accent=accent))
            data = f.save()
            own(f)
            assert f.val() == 0
            f.load(data)
            assert f.val() == value(beats, accent) and f.sec() == data[-24:]
            assert f.loads[-1] == 0                             # gone before stock reads the preset
    assert f.edited == []


@pytest.mark.parametrize("bad", [
    b"", section()[:-1], section()[1:], section() + b"\0", section(mark=b"HXUN"), section(version=0),
    section(total=1), section()[:-3] + b"\x01" + section()[-2:], b"\x0c" + section()[1:], b"\x0d\xb9" + section()[2:],
    b"\x0d\xc4\x18" + section()[2:], b"\x0d" + b"\xa5other", b"\xff" * 26, bytes(26)])
def test_a_damaged_short_or_foreign_section_counts_as_missing(bad, ours, stock):
    f = ours
    p = presets()[3]
    own(f, section(beats=5))
    f.load(p + bad)
    assert f.val() == 0 and f.sec() == bytes(24)
    own(f, section(beats=5, accent=0))
    f.receive(p + bad)
    assert f.val() == value(5, 0)                               # from the computer: as it was
    own(f)
    for x in (f, stock):
        x.have(p)
    assert f.save() == stock.save()


@pytest.mark.parametrize("beats, accent", [(13, 0), (200, 0), (4, 2), (4, 255)])
def test_values_out_of_range_are_not_used_and_kept(beats, accent):
    f = Unit()
    s = section(beats=beats, accent=accent)
    f.have(presets()[0])
    f.load(presets()[0] + s)
    assert f.val() == 0 and f.save()[-26:] == s


def test_a_newer_version_is_kept_unchanged_and_not_used():
    f = Unit()
    new = section(version=2, flags=0, beats=77, accent=9, more=bytes(range(1, 16)))
    f.set("per_preset", 1)
    f.have(presets()[0])
    f.load(presets()[0] + new)
    f.on(MK)
    f.tick(2)
    assert f.val() == 0xFF and shown(f) == (4, 1) and f.get_own() == 0xFF
    assert f.put_own(5) == -3
    f.press(MK, hold=True)
    f.press(3)
    f.tick(3)
    assert shown(f) == (5, 1) and f.value("beats") == 3 and f.edited == []
    assert f.save()[-26:] == new


def test_no_values_from_the_computer_goes_with_the_section():
    f = Unit()
    own(f, section(beats=5))
    f.receive(presets()[0] + section(flags=0, beats=9))
    assert f.val() == 0 and f.sec() == bytes(24)


def test_a_preset_the_unit_refuses_changes_nothing():
    f = Unit()
    own(f, section(beats=5))
    f.receive(presets()[0] + section(beats=9), answer=-3)
    assert f.val() == value(5, 1)


def test_a_load_that_fails_and_the_second_try():
    f = Unit()
    f.have(presets()[0])
    data = presets()[0] + section(beats=9, accent=0)
    own(f, section(beats=5))
    f.loads.clear()
    f.load(data, -7, -7)
    assert f.val() == 0 and f.loads == [0, 0]
    own(f, section(beats=5))
    f.load(data, -7, 0)
    assert f.val() == value(9, 0) and f.loads[-2:] == [0, 0]
    f.load(data, -7, 1)                                         # an older form: stock saves it again at once
    assert f.val() == value(9, 0) and f.file[-26:] == section(beats=9, accent=0)
    f.load(data, 1)
    assert parse(bytes(f.file))[1] == parse(presets()[0])[1] + 1


@pytest.mark.parametrize("answers", [(1,), (-7, 1)])
def test_the_units_own_save_in_a_load_keeps_the_section(answers, stock, ours):
    """A preset without its IR names or of an older form (the reader's answer 1): stock's load saves it at once, in the
    same task (0x28106d8c -> 0x28106af4). Our read is before it and before the file is closed."""
    for p in presets()[::40] + [b for b in presets() if 12 not in dict(parse(b)[2])][:3]:
        for f in (stock, ours):
            f.have(p)
            f.log.clear()
            f.load(p + section(beats=9, accent=0), *answers)
        assert ours.file == with_section(stock.file, section(beats=9, accent=0))
        assert ours.val() == value(9, 0) and ours.edited == []
        last = len(ours.log) - 1 - ours.log[::-1].index("read")
        assert ours.log[last:] == ["read", "close", "create"]
        assert stock.log[-2:] == ["close", "create"]
        again = bytes(ours.file)
        ours.load(again)
        assert ours.file == again and ours.val() == value(9, 0)


@pytest.mark.parametrize("on,per", [(1, 1), (1, 0), (0, 1), (0, 0)])
@pytest.mark.parametrize("answer", [0, 1])
def test_the_preset_loaded_at_power_on_has_its_values(answer, on, per, stock):
    """Stock's start of the app loads the current preset before our boot stub runs (mc_init): the hooks are in by then.
    Answer 1: the unit saves it again at once."""
    assert stock.read(POWER_ON, 4) == call_to(POWER_ON, CHOOSE)
    f = Unit(boot=False)                                        # (as the reset code leaves the memory)
    f.set("per_preset", per)
    f.set("on", on)
    f.have(presets()[0])
    data = with_section(presets()[0], section(beats=7, accent=1))
    f.choose(data, answer)
    assert f.val() == value(7, 1)
    f.init()                                                    # the boot stub, later
    assert f.val() == value(7, 1) and f.get(f.syms["mp_data"] + metronome.PRESET_OFF["loads"]) == 1
    if answer:
        assert f.file == data
    f.tick(3)
    assert f.val() == value(7, 1) and f.save() == data
    f.on(MK)
    f.press(MK, hold=True)
    f.tick(2)
    assert shown(f) == ((7, 1) if per else (4, 1)) and f.edited == []


@pytest.mark.parametrize("fill", [b"\0", b"\xff", b"\xa5", b"\x01"])
def test_with_its_data_not_set_up_a_save_is_stocks(fill, stock):
    """Whatever stands in the module's data, a save has only a section whose mark and sum are right."""
    f = Unit(boot=False)
    f.mu.mem_write(f.syms["mp_data"], fill * (metronome.PRESET_OFF["done"] + 48))
    for p in (presets()[0], next(b for b in presets() if 12 not in dict(parse(b)[2]))):
        f.have(p)
        assert f.save() == p and f.send() == p
    f.choose(presets()[1] + section(beats=9))
    assert f.val() == value(9, 1)


def test_an_empty_slot_has_no_values():
    f = Unit()
    for data in (b"", b"\0" * 30, b"\xff" * 4096 + section()):
        own(f, section(beats=5))
        f.load(data)
        assert f.val() == 0, data[:4]


@pytest.mark.parametrize("size", [LIMIT - 27, LIMIT - 26, LIMIT - 25, LIMIT - 1, LIMIT])
def test_never_past_20480_bytes(size, stock):
    """The section goes in while it fits to the byte; else the preset is stock's."""
    f = Unit()
    have = dict(parse(presets()[0])[2])
    have.pop(12, None)
    have[5] = b"\xda" + struct.pack(">H", 1000) + b"x" * 1000
    stock.have(have)
    n = 1000 + size - len(stock.save())
    have[5] = b"\xda" + struct.pack(">H", n) + b"x" * n
    for x in (f, stock):
        x.have(have)
    own(f, section(beats=5))
    base = stock.save()
    assert len(base) == size
    want = size + 26 if size + 26 <= LIMIT else size
    for got in (f.save(), f.send()):
        assert len(got) == want and (got == base if want == size else got[-26:] == section(beats=5))


@pytest.mark.parametrize("room", [0, 1, 25])
def test_a_refused_write_leaves_stocks_preset(room, stock):
    f = Unit()
    for x in (f, stock):
        x.have(presets()[5])
    base = stock.save()
    own(f, section(beats=5))
    f.refuse_at = len(base) + room
    assert f.save() == base
    assert f.send(room=len(base) + room) == base
    f.refuse_at = None
    assert f.save()[-26:] == section(beats=5)                   # and the next one is right again


def test_a_save_given_up_leaves_no_note():
    """A builder that ends twice for one table (the first save given up before its count): no note is left for a later one."""
    f = Unit()
    f.have(presets()[0])
    own(f, section(beats=9))
    t, notes = E.SCRATCH + 0x3200, f.syms["mp_data"] + metronome.PRESET_OFF["done"]
    for _ in range(2):
        f.snap = 0
        f.put(COUNTER, len(MAGIC) + 51)
        f.mu.mem_write(COUNTER + 4, struct.pack("<2I", HOSTBUF, LIMIT))
        f.mu.mem_write(WRITER, struct.pack("<2I", COUNTER, 0x280F23B9))
        f.call(TAIL_B, WRITER, t)
        assert [f.get(notes + 12 * i) for i in range(4)].count(t) == 1
    f.put(COUNTER, len(MAGIC))
    f.call(TABLE, WRITER, t)
    assert [f.get(notes + 12 * i) for i in range(4)] == [0] * 4


def test_two_at_once_do_not_mix(stock):
    """A send begun and never finished, with a table of its own, between another one's sections and its second table: the
    first is as if alone, and so is the next one at the unfinished one's place."""
    f = Unit()
    f.have(presets()[0])
    own(f, section(beats=5))
    alone = f.send()
    first, other = E.SCRATCH + 0x3200, E.SCRATCH + 0x3280

    def begin(t):
        f.snap = 0
        f.mu.mem_write(t, bytes(48))
        f.mu.mem_write(HOSTBUF, MAGIC)
        f.put(COUNTER, len(MAGIC))
        f.call(TABLE, WRITER, t)
        f.mu.reg_write(E.UC_ARM_REG_R2, 1)
        f.mu.reg_write(E.UC_ARM_REG_R3, 1)
        f.call(TAIL_B, WRITER, t)
        return f.get(COUNTER)

    def finish(t, n):
        f.put(COUNTER, len(MAGIC))
        f.call(TABLE, WRITER, t)
        return f.read(HOSTBUF, n)
    n = begin(first)
    half = f.read(HOSTBUF, n)
    begin(other)
    f.mu.mem_write(HOSTBUF, half)
    assert finish(first, n) == alone
    for _ in range(6):                                          # (more unfinished ones than are noted)
        begin(other)
        other += 0x40
    assert finish(E.SCRATCH + 0x3280, n) in (alone, half)
    assert f.send() == alone


def test_the_mode_edits_the_preset_and_marks_it():
    f = Unit()
    f.set("per_preset", 1)
    f.on(MK)
    f.tick(2)
    assert shown(f) == (4, 1)                                   # none of its own: the settings'
    f.press(MK, hold=True)
    f.tick(3)
    assert f.edited == [] and f.val() == 0
    f.press(3)
    f.tick()
    assert f.val() == value(5, 1) and f.edited == [1] and shown(f) == (5, 1)
    f.press(8)
    f.tick(3)
    assert f.val() == value(5, 0) and f.edited == [1, 1]
    assert (f.value("beats"), f.value("accent")) == (2, 1)     # the settings are as they were
    f.press(4)                                                  # LEVEL is not the preset's
    f.tick(2)
    assert f.edited == [1, 1] and f.value("level") == 2
    f.have(presets()[0])
    assert f.save()[-26:] == section(beats=5, accent=0)


@pytest.mark.parametrize("by", ["the editor", "the mode"])
def test_the_dot_by_the_name_is_painted_at_once(by):
    """Stock's own mark sets the dot but paints nothing: its callers ask for the paint of the view, and so do we, only
    for a real change."""
    f = Unit(dot=True)
    f.set("per_preset", 1)
    f.on(MK)
    own(f, section(beats=7))
    f.press(MK, hold=True)
    f.tick(2)
    f.command(NUMBER)
    f.mu.mem_write(HOME_VIEW, b"\x01")

    def look():
        return f.read(HOME_VIEW + 0x186D, 1)[0], f.read(ASKED, 1)[0]

    def clear():
        f.mu.mem_write(HOME_VIEW + 0x186D, b"\0")
        f.mu.mem_write(ASKED, b"\0")
    clear()
    if by == "the editor":
        assert f.put_own(value(7, 1)) == b"\xc0" and look() == (0, 0)
        assert f.put_own(value(8, 1)) == b"\xc0"
    else:
        f.tick(3)
        assert look() == (0, 0)
        f.press(3)
        f.tick()
    assert f.val() == value(8, 1) and look() == (1, 1)
    clear()
    f.tick(3)
    assert f.put_own(value(9, 1), count=77) == -3 and look() == (0, 0)


def test_a_newer_field_of_version_1_is_kept_by_an_edit():
    f = Unit()
    f.set("per_preset", 1)
    f.on(MK)
    own(f, section(flags=0b1111, more=bytes(range(1, 16))))
    f.tick(2)
    f.press(MK, hold=True)
    f.press(3)
    f.tick(2)
    f.have(presets()[0])
    assert f.save()[-26:] == section(flags=0b1111, beats=8, more=bytes(range(1, 16)))
    assert f.put_own(0) == b"\xc0"
    assert f.save()[-26:-1] == section(flags=0b1110, beats=2, accent=0, more=bytes(range(1, 16)))[:-1]


@pytest.mark.parametrize("on", (0, 1))
def test_off_keeps_them_through_a_save(on, stock):
    """Per Preset Off, and Metronome Off (on = 0) too: not used, and still in the saved preset."""
    f = Unit()
    if on:
        f.on(MK)
    f.load(presets()[2] + section(beats=9))
    f.tick(3)
    if on:
        assert shown(f) == (4, 1)
        f.press(MK, hold=True)
        f.press(3)
        f.tick(3)
        assert f.value("beats") == 3 and f.edited == []
    f.have(presets()[2])
    assert f.save()[-26:] == section(beats=9)


def test_preset_changes_while_the_click_runs():
    f = Unit()
    f.set("per_preset", 1)
    f.on(MK)
    f.load(presets()[0] + section(beats=7, accent=0))
    f.press(MK, hold=True)
    f.press(10)
    f.tick(2)
    assert f.core()["started"] == 1 and shown(f) == (7, 0)
    restart, on = f.get(E.CTL + 16), f.get(E.CTL)
    seen = []

    def during():                                               # the metronome's tick while stock reads the preset
        seen.append((shown(f), f.val(), f.get(f.syms["mp_data"] + metronome.PRESET_OFF["busy"])))
    f.during = during
    for data, want in ((presets()[1] + section(beats=3, accent=1), (3, 1)), (presets()[2], (4, 1)),
                       (presets()[3] + section(beats=12, accent=1), (12, 1)), (b"", (4, 1))):
        f.load(data)
        f.tick(2)
        assert shown(f) == want
        assert (f.get(E.CTL + 16), f.get(E.CTL)) == (restart, on) and f.core()["started"] == 1
    assert [s[2] for s in seen] == [1] * 4 and f.edited == []


@pytest.mark.parametrize("where", ["look", "call"])
@pytest.mark.parametrize("now", ["loading", "loaded", "loaded, a newer version's"])
def test_a_load_just_before_the_edit_is_stored(now, where):
    """A load begins (or is even over) at the mode's look at one or after it, at the call of mp_set: the edit is dropped,
    neither in the new preset nor in the settings; a level turned with it is still saved."""
    f = Unit()
    f.set("per_preset", 1)
    f.on(MK)
    own(f, section(beats=7))
    f.press(MK, hold=True)
    f.tick(2)
    d, off, once = f.syms["mp_data"], metronome.PRESET_OFF, []

    def load(u, a, s, _):
        if once:
            return
        once.append(u.reg_read(E.UC_ARM_REG_PC))
        f.put(d + off["loads"], f.get(d + off["loads"]) + 1)
        if now == "loading":
            f.put(d + off["busy"], 1)
        else:
            f.put(d + off["value"], value(3, 0) if now == "loaded" else 255)
    f.press(3)
    f.press(4)
    if where == "call":
        f.mu.hook_add(E.UC_HOOK_CODE, load, begin=f.syms["mp_set"] & ~1, end=f.syms["mp_set"] & ~1)
    else:
        f.mu.hook_add(E.UC_HOOK_MEM_READ, lambda u, k, a, n, v, _: load(u, a, n, _), begin=d + off["busy"], end=d + off["busy"])
        f.mu.ctl_flush_tb()                                     # (code already translated has no such hook)
    f.tick()
    assert once and (f.syms["mp_commands"] & ~1 <= once[0] < f.syms["mc_init"] & ~1) == (where == "call")
    want = {"loading": value(7, 1), "loaded": value(3, 0)}.get(now, 255)
    assert f.val() == want
    f.put(d + off["busy"], 0)
    f.tick(3)
    assert f.val() == want and f.edited == []
    assert shown(f) == {"loading": (7, 1), "loaded": (3, 0)}.get(now, (4, 1))
    assert (f.value("beats"), f.value("accent"), f.value("level")) == (2, 1, 2)


@pytest.mark.parametrize("busy", (0, 1))
def test_an_edit_while_a_preset_loads_is_for_neither(busy):
    f = Unit()
    f.set("per_preset", 1)
    f.on(MK)
    own(f, section(beats=7))
    f.press(MK, hold=True)
    f.tick(2)
    flag = f.syms["mp_data"] + metronome.PRESET_OFF["busy"]
    if busy:
        f.put(flag, 1)
    else:
        f.mu.mem_write(LOADING, b"\x01")
    f.press(3)
    f.tick(2)
    assert f.val() == value(7, 1) and shown(f) == (7, 1) and f.get_own() == -3 and f.put_own(3) == -3
    f.put(flag, 0)
    f.mu.mem_write(LOADING, b"\0")
    f.tick(3)
    assert shown(f) == (7, 1) and f.edited == [] and f.value("beats") == 2


def test_the_editors_number():
    f = Unit()
    f.set("per_preset", 1)
    f.on(MK)
    assert f.get_own() == 0
    for v in list(range(1, 23)) + [0]:
        n = len(f.edited)
        assert f.put_own(v) == b"\xc0" and f.get_own() == v and len(f.edited) == n + 1
        assert f.put_own(v) == b"\xc0" and len(f.edited) == n + 1        # the same again: no mark
        f.tick(2)
        assert shown(f) == ((2 + (v - 1) // 2, (v - 1) % 2) if v else (4, 1))
    before = list(f.edited)
    for v in (23, 100, 255):
        assert f.put_own(v) == -3
    assert f.command(NUMBER, raw=b"\xce\x00\x01\x00\x05") == -3          # past 16 bits
    assert f.command(NUMBER, raw=b"\xca" + struct.pack(">f", 1.0)) == -3
    assert f.edited == before and f.get_own() == 0 and f.sec() == bytes(24)


@pytest.mark.parametrize("arrive", ["slot", "slot, none", "slot, failed", "computer", "computer, none", "computer, refused"])
def test_a_late_write_never_lands_in_another_preset(arrive):
    """A write with the count of a read before the preset changed: refused, no mark, the new preset's values as they are.
    So is one that comes while the preset does."""
    f = Unit()
    own(f, section(beats=5))
    assert f.get_own() == value(5, 1)
    old = f.count
    late = []
    f.during = lambda: late.append(f.read(f.syms["mp_data"] + metronome.PRESET_OFF["busy"], 8))
    p, has = presets()[1], section(beats=9)
    fails = "failed" in arrive or "refused" in arrive
    if arrive.startswith("slot"):
        f.load(p + (b"" if "none" in arrive else has), *([-7, -7] if fails else []))
        want = 0 if "none" in arrive or fails else value(9, 1)
    else:
        f.receive(p + (b"" if "none" in arrive else has), answer=-3 if fails else 0)
        want = value(5, 1) if "none" in arrive or fails else value(9, 1)
    assert late and all(struct.unpack("<2I", x)[0] == 1 for x in late)  # refused all through stock's own part
    for v in (0, 3, want):
        assert f.put_own(v, old) == -3 and f.val() == want and f.edited == []
    assert f.get_own() == want and f.count != old
    assert f.put_own(7, f.count) == b"\xc0" and f.val() == 7 and f.edited == [1]


def test_the_load_count_goes_round():
    f = Unit()
    f.put(f.syms["mp_data"] + metronome.PRESET_OFF["loads"], 0xFE)
    f.get_own()
    seen = [f.count]
    for _ in range(3):
        f.receive(presets()[0] + section())
        f.get_own()
        seen.append(f.count)
    assert seen == [254, 255, 0, 1]
    assert f.put_own(3, 0) == -3 and f.put_own(3, 1) == b"\xc0"
    for _ in range(2):                                          # an edit of this preset does not change it
        assert f.get_own() == 3 and f.count == 1


def test_every_other_number_is_stocks():
    f, s = Unit(), Unit(hooked=False)
    calls = {f: [], s: []}
    for x in (f, s):
        for a in (0x280F3F8C, 0x280F2464):
            x.stub(a, lambda r, x=x, a=a: calls[x].append((a, r[0], r[1])) or 0)
    for n in (0, 58, 62, 237, 239, 340, 381):
        for x in (f, s):
            x.command(n)
            x.command(n, raw=b"\x01")
    assert calls[f] == calls[s] and len(calls[s]) == 14


def test_it_is_no_setting():
    import settings as S
    assert NUMBER == S.PRESET_METRONOME == metronome.PRESET_NUMBER
    assert NUMBER not in {p.vid for p in S.REGISTRY} and S.next_place(1)[2] != NUMBER
