"""NAM_KEY_NEW_DEFAULTS=1 (helix-floor/floor/more_ids.py): saved defaults ("save as user default") for the block
numbers above 832.

Needs the stock Floor 3.80.0 file (HX_FLOOR_HXF) and unicorn. Line 6's own file code runs from the finished main program, down to the two
functions that read and write the memory card; those two work on a card made here. HX_KEY_DEFAULTS_PAIR=without.hxf:with.hxf takes two
finished builds instead of building a small pair.
"""
import os
import struct
import subprocess
import sys

import pytest
import test_floor_more_ids as t

mi = t.mi
READ, WRITE, CLEAR, MOUNT = 0x28126F0C, 0x28126F88, 0x28127180, 0x28126DD4
CARD_READ, CARD_WRITE = 0x1000504C, 0x10005194
START, SECTORS, NEXT = 0x1A0D0D, 0x640, 0x1A134D        # the file's area; Line 6's next partition begins right behind it
AMPS, AMP_SECTORS = 0x2A377E, 0x488                    # the file of the amp + cab pairs
ROOM = (SECTORS * 512 - 0x18) // 2                     # each of the two copies
SIZE, MAX, COUNT, COUNT_WAS = 0x122, 872, 873, 869       # (COUNT_WAS: builds before 2027-01-01)
BLANK = b"\x08\xff\xff\xff\xff" + bytes(SIZE - 5)
NEW = [*range(834, COUNT)]


class PowerCut(Exception):
    pass


class Floor(t.Unit):
    """The main program with a memory card: {sector: 512 bytes}. What was never written reads as junk, so that nothing leans on zeros.
    changed: the sectors that got other bytes (the firmware writes back a window of 1 MB, most of it as it was); sectors: how many it wrote."""

    def __init__(self, e0, items, card):
        self.card, self.changed, self.sectors, self.writes_left, self.cut = card, set(), 0, None, False
        super().__init__(e0, items)
        self.HOOKED = {**self.HOOKED, 0x1008910C: 0, 0x10089148: 0, 0x10004A5C: 0, 0x10004A88: 0, 0x28114A60: 0, 0x28114AAC: 0}    # semaphores; the reset keys: not held
        self.boot()

    def boot(self, reset=False):
        self.mu.mem_write(0x284C8754, b"\0")           # "mounted"
        self.mu.mem_write(mi.FILE, bytes(0x254)); self.mu.mem_write(0x282C69B8, bytes(0x130)); self.mu.mem_write(0x282C5630, bytes(0x60))
        self.HOOKED = {**self.HOOKED, 0x28114A60: int(reset)}
        self.do(MOUNT)

    def on_code(self, mu, va, size, user):
        if va == 0x10004A5C:                           # a block buffer from the system's pool of ten: the next one
            self.pool = (getattr(self, "pool", 0) + 1) % 10
            self.HOOKED[va] = self.stubs[va] = 0x10080718 + 512 * self.pool
        if va in (CARD_READ, CARD_WRITE):
            buf, first, n = (mu.reg_read(self.reg[i]) for i in range(3))
            if va == CARD_READ:
                mu.mem_write(buf, b"".join(self.sector(first + i) for i in range(n)))
            else:
                for i in range(n):
                    if self.writes_left is not None:
                        if self.writes_left == 0:
                            self.cut = True
                            return mu.emu_stop()
                        self.writes_left -= 1
                    self.sectors += 1
                    new = bytes(mu.mem_read(buf + 512 * i, 512))
                    if new != self.sector(first + i):
                        self.card[first + i] = new
                        self.changed.add(first + i)
            mu.reg_write(self.reg[0], 0)
            mu.reg_write(self.ac.UC_ARM_REG_PC, mu.reg_read(self.ac.UC_ARM_REG_LR) | 1)
            return None
        return super().on_code(mu, va, size, user)

    def sector(self, k):
        return self.card.get(k) or bytes((k + i) & 0xFF for i in range(512))

    def do(self, fn, *args):
        """Calls it; the caller's registers must be as they were."""
        keep = {self.reg[i]: 0x01010101 * i for i in range(4, 12)}
        for reg, v in keep.items():
            self.mu.reg_write(reg, v)
        self.cut = False
        got = self.call(fn, *args)
        if self.cut:
            raise PowerCut
        assert {reg: self.mu.reg_read(reg) for reg in keep} == keep and self.mu.reg_read(self.ac.UC_ARM_REG_SP) == 0x2000F000
        return got

    def read(self, n):
        self.mu.mem_write(t.BODY, b"\xaa" * SIZE)
        self.do(READ, n, t.BODY)
        return bytes(self.mu.mem_read(t.BODY, SIZE))

    def save(self, n, record):
        self.mu.mem_write(t.BODY, record)
        self.do(WRITE, n, t.BODY)
        assert bytes(self.mu.mem_read(t.BODY, SIZE)) == record

    def clear(self, n):
        self.do(CLEAR, n)

    def all(self, numbers=range(833)):
        return {n: self.read(n) for n in numbers}

    def length(self):
        """The newer copy's length, from its header."""
        h = self.sector(START)[:24]
        copies = [struct.unpack_from("<III", h, 12 * k) for k in (0, 1)]
        return max(copies, key=lambda c: c[1])[0]


def record(n, salt=0):
    return bytes([0]) + bytes((n * 7 + i * 3 + salt) & 0xFF for i in range(SIZE - 1))


@pytest.fixture(scope="module")
def e0s(tmp_path_factory):
    """(Entry 0 of stock, with the numbers only, with their saved defaults too)."""
    pytest.importorskip("unicorn")
    import patch_amp as pa
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    paths = (os.environ.get("HX_KEY_DEFAULTS_PAIR") or "").split(":")
    if len(paths) != 2:
        d, paths = tmp_path_factory.mktemp("key_defaults"), []
        t.run(t.ROOT / "tools" / "hxf.py", "unpack", stock, d / "s0.l6ia")
        t.run(t.FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
        env = {**t.ENV, "NAM_KEY_NEW_IDS": "1"}
        t.run(t.FLOOR / "stage_model.py", d / "s1.l6ia", d / "s2.l6ia", env=env)
        t.run(t.FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "c.l6ia", env=env)
        for flag in "01":
            t.run(t.FLOOR / "stage_main.py", d / "c.l6ia", d / f"m{flag}.l6ia", env={**env, "NAM_KEY_NEW_DEFAULTS": flag})
            paths.append(str(d / f"m{flag}.l6ia"))
    return tuple(pa.get_entry_swapped(pa.load_l6ia_from_any(p)[0], 0) for p in (stock, *paths))


def stock_card(e0s):
    """A card as a stock Floor leaves it: the file made by stock at its first start, some defaults saved. -> (the card, what is saved)."""
    card = {}
    floor = Floor(e0s[0], mi.OLD_ITEMS, card)
    assert floor.length() == 833 * SIZE and all(v == BLANK for v in floor.all().values())
    saved = {n: record(n) for n in (0, 1, 120, 422, 423, 500, 831)}
    for n, rec in saved.items():
        floor.save(n, rec)
    floor.save(700, record(700)); floor.clear(700)
    assert floor.all() == {n: saved.get(n, BLANK) for n in range(833)}
    return card, saved


@pytest.fixture(scope="module")
def card(e0s):
    return stock_card(e0s)


@pytest.mark.firmware
def test_the_room_is_the_files_own(e0s, card):
    """Both copies with all records lie in the file's area, and nothing is ever written outside of it."""
    assert START + SECTORS == NEXT and 0x18 + COUNT * SIZE <= ROOM and ROOM // SIZE == 1412
    floor = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    for n in (834, MAX, 835, 832, 0, MAX, 834):        # both copies get the longer file
        floor.save(n, record(n))
    area = range(START, NEXT)
    assert floor.changed and all(s in area or s in range(AMPS, AMPS + AMP_SECTORS) for s in floor.changed)
    assert max(s for s in floor.changed if s in area) <= START + (0x18 + ROOM + (COUNT + 1) * SIZE) // 512
    assert floor.length() in (COUNT * SIZE, (COUNT + 1) * SIZE)


@pytest.mark.firmware
def test_new_numbers_save_read_and_clear(e0s, card):
    floor = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    old = floor.all()
    assert old == {n: card[1].get(n, BLANK) for n in range(833)}
    assert all(floor.read(n) == BLANK for n in [833, *NEW, COUNT, 900, 1411, 1412, 0xFFFF])                   # before the first save
    assert floor.length() == 833 * SIZE                # reading makes the file no longer
    floor.save(835, record(835))                       # 835 first: 834 must not turn up as junk
    assert floor.length() == COUNT * SIZE
    assert floor.all([833, *NEW]) == {n: record(835) if n == 835 else BLANK for n in [833, *NEW]}
    for n in NEW:
        floor.save(n, record(n))
    floor.boot()                                       # (a power cycle)
    assert floor.all(NEW) == {n: record(n) for n in NEW} and floor.all() == old and floor.read(833) == BLANK
    floor.save(834, record(834, 9)); floor.clear(MAX); floor.clear(850)
    floor.boot()
    assert floor.all(NEW) == {**{n: record(n) for n in NEW}, 834: record(834, 9), MAX: BLANK, 850: BLANK}
    assert floor.all() == old


@pytest.mark.firmware
def test_clearing_first(e0s, card):
    floor = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    old = floor.all()
    floor.clear(860)
    assert floor.length() == COUNT * SIZE and all(v == BLANK for v in floor.all([833, *NEW]).values()) and floor.all() == old


def short_card(e0s, count):
    """A card with the file of an older firmware, which knew fewer blocks (812 on one Floor), some defaults saved."""
    im = t.sm.Image(e0s[0])
    im.wr(mi.FILL, mi.sg.movw(4, count))               # (how many blank records a new file gets)
    card = {}
    floor = Floor(bytes(im.b), mi.OLD_ITEMS, card)
    assert floor.length() == count * SIZE
    saved = {n: record(n) for n in (3, 584, count - 2)}
    for n, rec in saved.items():
        floor.save(n, rec)
    assert floor.length() == count * SIZE and floor.all() == {n: saved.get(n, BLANK) for n in range(833)}
    return card, saved


@pytest.mark.firmware
@pytest.mark.parametrize("count", [700, 812, 832])
def test_a_file_from_older_firmware(e0s, count):
    """The first save must not leave a gap between the file's end and 833, whatever is saved or cleared first."""
    card, saved = short_card(e0s, count)
    want = {n: saved.get(n, BLANK) for n in range(COUNT)}
    for first in (834, MAX, count - 1, count, count + 1, 0) if count == 812 else (834, count - 1):
        for what in ("save", "clear"):
            floor = Floor(e0s[2], mi.ITEMS, dict(card))
            assert floor.all(range(COUNT)) == want
            if what == "save":
                floor.save(first, record(first, 1)); floor.save(first, record(first, 1))
            else:
                floor.clear(first)
            floor.boot()
            new = {**want, first: record(first, 1) if what == "save" else BLANK}
            some = [0, 3, 584, *range(count - 3, COUNT)]
            assert floor.all(some) == {n: new[n] for n in some}, (count, first, what)
            assert floor.length() in (COUNT * SIZE, (COUNT + 1) * SIZE)         # (+ 1: the last one was saved; never read)


@pytest.mark.firmware
@pytest.mark.parametrize("last", [865, 868])
def test_a_file_from_our_earlier_builds(e0s, card, last):
    """Builds before 2027-01-01 made the file 869 records long: what is saved above 832 stays when it gets the four more. With the last one
    saved (868: no block had it) the file ends with a record of junk, which must not turn up as a saved default of 869."""
    short = bytearray(e0s[2])                          # the same build with that build's end of the file
    end, was = (struct.pack("<II", SIZE * n, SIZE * COUNT_WAS) for n in (COUNT, COUNT_WAS))
    assert short.count(end) == 1
    k = short.find(end); short[k:k + 8] = was
    old = Floor(bytes(short), mi.ITEMS, dict(card[0]))
    saved = {n: record(n) for n in (834, 850, last)}
    for n, rec in saved.items():
        old.save(n, rec)
    assert old.length() == (COUNT_WAS + (last == 868)) * SIZE
    want = {**old.all(), 833: BLANK, **{n: saved.get(n, BLANK) for n in NEW}}
    for what, n in (("save", 870), ("save", 5), ("save", 869), ("clear", 866), ("clear", 850)):
        floor = Floor(e0s[2], mi.ITEMS, dict(old.card))
        if what == "save":
            floor.save(n, record(n, 1))
        else:
            floor.clear(n)
        floor.boot()
        assert floor.length() in (COUNT * SIZE, (COUNT + (last == 868)) * SIZE)          # (+ 1: junk behind the last number, never read)
        assert floor.all(range(COUNT)) == {**want, n: record(n, 1) if what == "save" else BLANK}, (what, n)


@pytest.mark.firmware
def test_stock_leaves_a_gap(e0s):
    """Why it matters for stock blocks too: stock 3.80 on such a file, one of the newest blocks saved: those before it turn up as saved."""
    card, saved = short_card(e0s, 812)
    floor = Floor(e0s[0], mi.OLD_ITEMS, card)
    floor.save(820, record(820))
    assert [n for n, r in floor.all().items() if r != BLANK] == [3, 584, 810, *range(812, 821)]


@pytest.mark.firmware
def test_stock_numbers_save_as_before(e0s, card):
    """Saving and clearing 0..832 gives the same defaults as without the flag; only the file is longer from the first one on."""
    a, b = (Floor(e0s[k], mi.ITEMS, dict(card[0])) for k in (1, 2))
    for f in (a, b):
        for n in (0, 5, 120, 422, 831, 832, 832, 700):
            f.save(n, record(n, 5))
        f.clear(422); f.clear(5)
    assert a.all() == b.all() and b.length() == COUNT * SIZE and all(v == BLANK for v in b.all([833, *NEW]).values())
    c = Floor(e0s[2], mi.ITEMS, dict(a.card))          # stock lets the file grow by a record of junk when the last one is saved: 833, no matter
    assert a.length() == 834 * SIZE and c.read(833) != BLANK
    c.save(5, record(5)); c.clear(5)
    assert c.all() == a.all() and all(v == BLANK for v in c.all([833, *NEW]).values())
    b.save(834, record(834))
    assert b.all() == a.all() and b.all([833, *NEW]) == {n: record(834) if n == 834 else BLANK for n in [833, *NEW]}


@pytest.mark.firmware
def test_no_block_and_far_numbers_change_nothing(e0s, card):
    floor = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    floor.save(834, record(834))
    was, length = floor.all(range(COUNT + 1)), floor.length()
    for n in (833, COUNT, COUNT + 1, 1411, 1412, 4096, 0xFFFF):
        floor.save(n, record(n)); floor.clear(n)
        assert floor.length() == length
    floor.boot()
    assert floor.all(range(COUNT + 1)) == was


@pytest.mark.firmware
def test_power_cut_at_any_write(e0s, card):
    """The first save of a new number, cut off after each count of written sectors: the file is the old or the new one, never a mix."""
    base = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    some = [0, 1, 120, 422, 700, 831, 832, 833, 834, 835, MAX]
    old, new = base.all(some), {**base.all(some), 834: record(834)}
    before = dict(base.card)
    base.sectors = 0; base.save(834, record(834))
    count, seen, total = 0, set(), base.sectors
    half = total // 2                                  # (it writes twice: the records, then the header that makes them count)
    assert total % 2048 == 0
    for left in [0, 1, 2, 300, 900, 1500, half - 1, half, half + 1, half + 2, half + 900, total - 1, total]:
        floor = Floor(e0s[2], mi.ITEMS, dict(before))
        floor.writes_left = left
        try:
            floor.save(834, record(834))
        except PowerCut:
            count += 1
        floor.writes_left = None
        after = Floor(e0s[2], mi.ITEMS, dict(floor.card))
        got = after.all(some)
        assert got in (old, new), left
        seen.add(got == new)
        after.save(835, record(835))                   # and it goes on working
        assert after.read(835) == record(835) and after.read(120) == record(120)
    assert count >= 8 and seen == {False, True}


@pytest.mark.firmware
def test_back_to_stock_and_forth(e0s, card):
    """Stock firmware on a card with the longer file: every stock default is there, saves work; and ours are still there after it."""
    ours = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    ours.save(834, record(834)); ours.save(MAX, record(MAX))
    old = ours.all()
    for k, items in ((0, mi.OLD_ITEMS), (1, mi.ITEMS)):                         # stock, and the numbers only
        other = Floor(e0s[k], items, dict(ours.card))
        assert other.all() == old
        other.save(300, record(300)); other.clear(1); other.save(832, record(832))
        want = {**old, 300: record(300), 1: BLANK, 832: record(832)}
        assert other.all() == want
        back = Floor(e0s[2], mi.ITEMS, other.card)
        assert back.all() == want and back.read(834) == record(834) and back.read(MAX) == record(MAX) and back.read(835) == BLANK


@pytest.mark.firmware
def test_reset_clears_them_too(e0s, card):
    """The start-up that makes the file anew (first start, or the reset keys): a blank record for every number."""
    fresh = Floor(e0s[2], mi.ITEMS, {})
    assert fresh.length() == COUNT * SIZE and all(v == BLANK for v in fresh.all(range(COUNT)).values())
    floor = Floor(e0s[2], mi.ITEMS, dict(card[0]))
    floor.save(834, record(834))
    floor.boot(reset=True)
    assert all(v == BLANK for v in floor.all(range(COUNT)).values())


@pytest.mark.firmware
def test_without_the_flag(e0s, card):
    """The new numbers never get to the file."""
    floor = Floor(e0s[1], mi.ITEMS, dict(card[0]))
    old = floor.all()
    floor.save(834, record(834)); floor.clear(835)
    assert floor.read(834) == BLANK and floor.length() == 833 * SIZE and floor.all() == old


def test_flags():
    for env in ({"NAM_KEY_NEW_DEFAULTS": "1"}, {"NAM_KEY_NEW_IDS": "1", "NAM_KEY_NEW_DEFAULTS": "1", "NAM_KEY_STUDIO": "1"}):
        r = subprocess.run([sys.executable, "-c", "import more_ids as m; print(len(m.code()[0]), m.DEFAULTS, len(m.sites()))"],
                           cwd=t.FLOOR, env={**os.environ, **env}, capture_output=True, text=True)
        assert r.stdout.split() == ["264", "True", "5"], r.stderr
