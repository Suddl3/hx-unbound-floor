"""auto/floor_presets.py: what the stored presets are, m4/preset_sums.s run on an emulated processor over a made-up card."""
import json
import random
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helix-floor" / "floor" / "auto"))
import floor_emmc  # noqa: E402
import floor_look as fl  # noqa: E402
import floor_manifest as fm  # noqa: E402
import floor_presets as fp  # noqa: E402
from test_floor_emmc_chain import RAM, Cpu, unicorn  # noqa: E402
from test_floor_manifest import header  # noqa: E402

FIRST, STEP, COPY = 0x1EDC6, 0x200, 0x100
SOME = {0: 1, 1: 0, 2: 2, 3: 3, 15: 4, 16: 487, 17: 488, 18: 489, 40: 500, 41: 501, 383: 6639, 700: 8192, 1023: 20001}      # {file: length}


class Floor:
    """p and the window of one Floor whose own processor is emulated. files: {number: [(length, saves, bytes) of either copy]}"""
    bulk, ctl, windows = True, None, 0

    def __init__(self, monkeypatch, files, refuse=None):
        self.cpu, self.files, self.refuse, self.read = Cpu(read=self._read), files, refuse, 0
        self.card = {}                              # {sector: bytes} of what is no preset
        monkeypatch.setattr(fp.floor_peek, "Peek", lambda ctl: self)

    def _read(self, buf, sector, count):
        if sector in self.card:
            if self.card[sector] is None:
                return -7
            self.cpu.put(buf, self.card[sector].ljust(512 * count, b"\0")[:512 * count])
            return 512 * count
        assert fp.OUT + 16 * fp.COUNT <= buf and buf + 512 * count <= floor_emmc.LOOK_A
        number, at = divmod(sector - FIRST, STEP)
        assert 0 <= number < fp.COUNT and at in (0, COPY) and count <= COPY
        if number == self.refuse:
            return -5
        copies = self.files.get(number, [(0, 0, b""), (0, 0, b"")])
        front = b"".join(struct.pack("<3I", n, saves, zlib.crc32(struct.pack("<2I", n, saves))) for n, saves, _ in copies)
        whole = front + copies[0][2] if at == 0 else bytes(12) + copies[1][2]
        self.cpu.put(buf, whole.ljust(512 * count, b"\xEE")[:512 * count])
        self.read += count
        return 512 * count

    def write_bulk(self, addr, data):
        self.cpu.put(addr, data)

    write = write_bulk

    def call(self, addr, arg=0):
        self.cpu.call(addr, arg)

    def window(self, base):
        assert base == RAM
        self.windows += 1
        return bytes(self.cpu.u.mem_read(RAM, 0x100000))[:768000]

    def close(self):
        pass


def files():
    rnd, out = random.Random(3), {}
    for number, length in SOME.items():
        new, old = rnd.randbytes(length), rnd.randbytes(max(0, length - 1))
        copies = [(length, 9, new), (len(old), 8, old)]
        out[number] = copies if number % 2 else copies[::-1]
    return out


def test_each_preset_by_its_newer_copy(monkeypatch):
    held = files()
    got = fp.sums(Floor(monkeypatch, held))
    for number in range(fp.COUNT):
        length, saves, content = max(held.get(number, [(0, 0, b"")]), key=lambda copy: copy[1])
        assert got[number] == ((length, saves, fp.total(content)) if length else None), number


def test_the_same_length_and_saves_but_other_content(monkeypatch):
    a, b = ([(4, 10, content), (0, 9, b"")] for content in (b"abcd", b"abce"))
    got = fp.sums(Floor(monkeypatch, {5: a, 6: b}))
    assert got[5][:2] == got[6][:2] and got[5][2] != got[6][2]


def test_an_error_is_said(monkeypatch):
    with pytest.raises(SystemExit, match="group 2 of the presets: error -5"):
        fp.sums(Floor(monkeypatch, files(), refuse=40))
    with pytest.raises(SystemExit, match="group 0 of the presets: error -100"):
        fp.sums(Floor(monkeypatch, {7: [(0x7FFFFFFF, 2, b""), (0, 1, b"")]}))


def test_code_that_did_not_run_or_arrive(monkeypatch):
    floor = Floor(monkeypatch, {})
    floor.call = lambda addr, arg: None
    with pytest.raises(SystemExit, match="did not run"):
        fp.sums(floor)
    floor = Floor(monkeypatch, {})
    floor.write_bulk = floor.call = lambda *_: None
    with pytest.raises(SystemExit, match="did not arrive"):
        fp.sums(floor)


def test_the_results_of_an_earlier_run_are_not_taken(monkeypatch):
    floor = Floor(monkeypatch, files())
    fp.sums(floor)
    floor.call = lambda addr, arg: None
    with pytest.raises(SystemExit, match="did not run"):
        fp.sums(floor)


def test_the_longest_preset_ends_before_another_readers_place(monkeypatch):
    floor, ends = Floor(monkeypatch, {0: [(0x1F000, 2, b"x" * 0x1F000), (0, 1, b"")]}), []
    read = floor._read
    floor.cpu.answer[floor_emmc.READ] = lambda buf, sector, count: ends.append(buf + 512 * count) or read(buf, sector, count)
    assert fp.sums(floor)[0][0] == 0x1F000 and floor_emmc.BUF < max(ends) <= fp.FREE


# -- floor_look.py status --presets
@pytest.fixture
def status(monkeypatch, tmp_path):
    """(floor, run): run(**options) is status with --presets, as (its line, what is in OUT.json or None)."""
    floor = Floor(monkeypatch, files())
    try:
        floor.cpu.u.mem_map(fl.HDR, 0x1000)             # (Focus View's copy of the store header)
    except unicorn.UcError:
        pass                                            # (the processor is one for all tests)
    floor.cpu.put(fl.HDR, header()[:512])
    man = fm.pack(fm.from_store(header(), b"HXPI"))
    floor.card = {fl.fea.STORE: header(), fl.fea.ICON_STORE: b"HXPI", fm.SECTOR: man}
    floor.identified = None                             # the manifest's sectors, as a firmware says them itself
    monkeypatch.setattr(fl, "connect", lambda bulk=True: floor)
    monkeypatch.setattr(fl.floor_info, "identify", lambda ctl: floor.identified and {"mf": floor.identified})
    monkeypatch.setattr(fl.floor_info, "firmware", lambda reply: {"feat": None, "identify": bool(reply)})
    monkeypatch.setattr(fl, "JSON_OUT", False)
    out = tmp_path / "presets.json"

    def run(**more):
        out.write_text("of an earlier run")
        said = fl.status(None, presets=str(out), **more)
        return said, json.loads(out.read_text())["presets"] if out.exists() else None
    floor.man = man
    return floor, run


def as_said(floor):
    return [one and list(one) for one in fp.sums(floor)]


@pytest.mark.parametrize("full", [False, True])
def test_status_and_the_sums_share_one_window(status, full):
    floor, run = status
    said, presets = run(full=full)
    assert floor.windows == 1 and said["manifest_state"] == "ok" and said["verified"] and said["pictures"] == 3
    assert said["focus_read"] is (True if full else None)
    assert said["presets"] == len(SOME) - 1 and said["presets_why"] == "" and presets == as_said(floor)
    alone = fl.status(None, full=full)
    assert {k: v for k, v in said.items() if not k.startswith("presets")} == alone


def test_where_status_needs_no_window_the_sums_have_their_own(status, monkeypatch):
    floor, run = status
    floor.identified = floor.man
    said, presets = run()
    assert floor.windows == 1 and said["via"] == "identify" and not said["verified"] and presets == as_said(floor)
    fl.status(None)
    assert floor.windows == 2                           # (as_said's)
    monkeypatch.setattr(fl.floor_info, "firmware", lambda reply: {"feat": ["mirror"], "identify": False})
    said, presets = run()
    assert floor.windows == 3 and said["via"] is None and said["presets"] == len(SOME) - 1 and presets


def test_one_part_that_fails_leaves_the_other(status):
    floor, run = status
    floor.refuse = 40
    said, presets = run()
    assert said["manifest_state"] == "ok" and presets is None and said["presets"] is None
    assert said["presets_why"] == "group 2 of the presets: error -5" and floor.windows == 1
    floor.refuse, floor.card[fl.fea.ICON_STORE] = None, None
    said, presets = run()
    assert said["via"] is None and "error -7" in said["manifest_why"] and presets == as_said(floor)


def test_a_window_that_does_not_come_leaves_no_answer(status, monkeypatch):
    floor, run = status
    monkeypatch.setattr(floor, "window", lambda base: (_ for _ in ()).throw(OSError("gone")), raising=False)
    with pytest.raises(OSError):
        run()


def test_the_option_needs_a_file(monkeypatch, status, tmp_path):
    monkeypatch.setattr(fl, "choose", lambda: None)
    monkeypatch.setattr(fl, "duty", lambda: 1)
    out = tmp_path / "out.json"
    assert fl.main(["status", "--record", str(tmp_path / "none"), "--full", "--json", "--presets", str(out)]) == 0
    assert json.loads(out.read_text())["presets"] == as_said(status[0])
    monkeypatch.setattr(fl, "status", lambda *a, **k: pytest.fail("it ran"))
    assert fl.main(["status", "--presets", "--full"]) == 1


def test_the_places_named_in_both_files():
    source = (Path(fp.__file__).parent / ".." / "m4" / "preset_sums.s").read_text(encoding="utf-8")
    for name, value in (("RESULTS", fp.RESULTS), ("MUL", fp.MUL), ("OUT", fp.OUT), ("GROUP", fp.GROUP), ("READ", floor_emmc.READ), ("FIRST", FIRST)):
        assert int(source.split(f".equ {name}, ")[1].split()[0], 0) | (name == "READ") == value, name
