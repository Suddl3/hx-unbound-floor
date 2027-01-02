"""The Auto marks go with their blocks (auto_follow.py, m4/auto_follow.c), in the emulator: the firmware's own model core
(test_browse_picker.Picking) on a built image's model database, with the metronome's module and its preset hooks (the marks)
and the follower in their places before anything runs, and the app's own registration of the notices' function. Moves, swaps,
copies, pastes, clears and loads are stock's own entries, run whole; what a block is, is read from stock too.

HX_FLOOR_HXF and METRO_IMAGE_HXF (a --mix MNLFI build, METRONOME=0) as test_metro_preset.py. AUTO_FOLLOW_IMAGES (paths, ;
between): finished images with the metronome (at 0x10018000 or AUTO_FOLLOW_METRO_AT): their sites are stock's, and the
stage goes onto those with the Version knob. AUTO_FOLLOW_BUILT: an image with the stage in it (.hxf or .l6ia): the same tests
run on it as it is."""
import hashlib
import os
import random
import struct

import pytest

import metro_emu as E

pytestmark = pytest.mark.skipif(not (E.MNLFI and E.STOCK),
                                reason="set HX_FLOOR_HXF and METRO_IMAGE_HXF (MNLFI, METRONOME=0)")
if not (E.MNLFI and E.STOCK):
    pytest.skip("needs the images", allow_module_level=True)
import auto_follow as A  # noqa: E402
import metronome  # noqa: E402
import test_browse_picker as T  # noqa: E402
from test_metro_preset import parse, presets, section, with_section  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_R0, UC_ARM_REG_R7, UC_ARM_REG_SP  # noqa: E402

IDS = (380, 516, 572, 383, 768)                             # a capture's versions, as test_auto_marks.py
LITE, LITE16, LITE14, FULL, PEDAL = IDS
BUILT = os.environ.get("AUTO_FOLLOW_BUILT")
METRO_AT = int(os.environ.get("AUTO_FOLLOW_METRO_AT", hex(E.AT)), 0)
BLOCKS = [b for b in range(40) if 1 <= b % 10 <= 8]
MOVE, RIGHT, LEFT, CLEAR, CLEAR_ALL = 0x28138CD0, 0x28138F94, 0x28139144, 0x281392F4, 0x28137C88
COPY, COPY_HALF, PASTE, SET_BLOCK, SET_BLOCK_N = 0x28139548, 0x281394AC, 0x281395E0, 0x28147DC8, 0x28147E94
ASSIGN_BROWSER, ASSIGN_EDITOR = 0x28148A84, 0x28148A8C       # (the block browser; the wheel and the editor)
MOVE_WORK, APP_NOTICE, EDITED, LOADING = 0x28145B0C, 0x2808F708, 0x28091EC4, 0x2818A325
REGISTER, REGISTERED, REGISTER_LIST = 0x28093992, 0x280939BE, 0x54
BLOB = 0x28106A24                                           # a whole preset from the computer into the edit buffer
CORE_LOCK, LOCK, UNLOCK = 8, 0x281567E0, 0x281569F8        # (the core object is at 0x284e5758's word)
LOCKS = (0x2808EE38, 0x28156758, 0x281568F0, 0x281568A8, EDITED, 0x2808A060, 0x280F7CF0)
DESC, RECORD = 0x29A03400, 0x29A03000                       # free of the rig's own buffers
STOCK_MODEL, HEAVY, MIDDLE = 119, 44, 611                   # Line 6's: a cheap one, and two to fill a DSP with


def i32(x):
    return x - (1 << 32) if x >> 31 else x


class Core(T.Picking):
    """follow=False: the marks without the follower."""

    def __init__(self, follow=True):
        self.follow, self.seen, self.records = follow, [], {}
        super().__init__(BUILT or E.MNLFI, plain=True)
        mu = self.mu
        mu.reg_write(UC_ARM_REG_SP, E.SP - 0x400)           # the app's own registration
        mu.reg_write(UC_ARM_REG_R7, E.SP - 0x400 + REGISTER_LIST)
        mu.emu_start(REGISTER | 1, REGISTERED, count=1_000_000)
        assert mu.reg_read(UC_ARM_REG_PC) == REGISTERED and not mu.reg_read(UC_ARM_REG_R0)
        mu.hook_add(UC_HOOK_CODE, self._notice, None, APP_NOTICE, APP_NOTICE)
        self.empty()
        for pid in IDS + (STOCK_MODEL,):
            self.records[pid] = self._new(pid)
        self.empty()
        self.keep()

    def _replace(self):
        code, self.metro = metronome.build(METRO_AT, {})
        if BUILT:
            for at, new in A.patches(self.metro).items():
                assert self.read(at, len(new)) == new, hex(at)
                if not self.follow:
                    self.mu.mem_write(at, bytes.fromhex(A.STOCK.get(at, "00" * 16)))
            return super()._replace()
        assert not any(self.read(E.AT, len(code)))
        self.mu.mem_write(E.AT, code)
        for at, was, hook in metronome.preset_hooks(self.metro):
            assert self.read(at, 8) == was
            self.mu.mem_write(at, hook)
        if self.follow:
            assert hashlib.md5(self.read(A.HOME, A.HOME_END - A.HOME)).hexdigest() == A.HOME_MD5
            for at, new in A.patches(self.metro).items():
                assert at == A.HOME or self.read(at, 4) == bytes.fromhex(A.STOCK[at])
                self.mu.mem_write(at, new)
        super()._replace()

    def _notice(self, u, a, s, _):
        m = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 0xA8))
        code = struct.unpack_from("<H", m, 4)[0]
        self.seen.append((code, m[8:] if code == 0x2705 else struct.unpack_from("<2I", m, 8)))

    # ---- blocks ----
    def record(self, block):
        self.mu.mem_write(T.SCRATCH + 0x200, bytes(0x122))
        r = self.quiet(T.BLOCK_RECORD, 0, block, T.SCRATCH + 0x200, 0x122)
        return None if r >> 31 else self.read(T.SCRATCH + 0x200, 0x122)

    def grid(self):
        """{block: (its model's preset id, a NAM block's number: the one it was made with)}"""
        out = {}
        for b in BLOCKS:
            r = self.record(b)
            if r and r[0] in (6, 7):
                pid = struct.unpack_from("<I", r, 6)[0]
                out[b] = pid, struct.unpack_from("<I", r, 19)[0] if pid in IDS else 0
        return out

    def choose(self, block, pid, at=ASSIGN_BROWSER):
        """A model chosen for a block, the block browser's way or the wheel's and the editor's. -> the result"""
        self.mu.mem_write(DESC, struct.pack("<BII", 0, pid, 0xFFFFFFFF) + bytes(24))
        return self.do(at, block, DESC)

    def _new(self, pid):
        assert self.choose(1, pid) == 0, pid
        r = self.record(1)
        assert struct.unpack_from("<I", r, 6)[0] == pid
        self.do(CLEAR, 1)
        return r

    def put_block(self, block, pid, number=1, at=SET_BLOCK):
        """A block with this number, as a favorite or the editor sets one."""
        r = bytearray(self.records[pid])
        if pid in IDS:
            struct.pack_into("<I", r, 19, number)
        self.mu.mem_write(RECORD, bytes(r))
        return self.do(at, block, RECORD)

    def do(self, at, *args):
        """One operation of the core's, then the app's tasks. -> its result"""
        r = i32(self.quiet(at, 0, *args))
        self.flush()
        return r

    def empty(self):
        for b in BLOCKS:
            self.do(CLEAR, b)

    # ---- marks ----
    def sec(self):
        return self.read(self.metro["mp_data"], 24)

    def state(self, name, v=None):
        at = self.metro["mp_data"] + metronome.PRESET_OFF[name]
        return self.get(at) if v is None else self.put(at, v)

    def marks(self):
        """{block: version place} of the section's bytes, none left where no such block is; and the section is whole."""
        s = self.sec()
        n = int.from_bytes(s[8:20], "little") if s[5] & 2 else 0
        out = {b: (n >> 3 * i & 7) - 1 for i, b in enumerate(BLOCKS) if n >> 3 * i & 7}
        assert s == bytes(24) if not s[5] else s[:5] == b"HXUM\1" and s[23] == sum(s[:23]) & 255
        assert bool(out) == bool(s[5] & 2)
        grid = self.grid()
        assert all(IDS[v] == grid.get(b, (0,))[0] for b, v in out.items()), (out, grid)
        return out

    def mark(self, block, pid, on=1):
        self.mu.reg_write(E.UC_ARM_REG_R2, on)
        r = self.call(self.metro["mp_mark_set"], block, pid, count=1_000_000)
        self.flush()
        return r


_RIGS = {}


def rig(follow=True):
    if follow not in _RIGS:
        _RIGS[follow] = Core(follow)
    return _RIGS[follow].back_to_start()


@pytest.fixture
def c():
    return rig()


def row(c, *what):
    """Blocks (place, model, marked): numbered 1, 2, .. in turn. (Two NAM blocks a path: no more fit beside each other.)"""
    for n, (b, pid, on) in enumerate(what, 1):
        assert c.put_block(b, pid, n) == 0, (b, pid)
        if on:
            assert c.mark(b, pid) == 1
    c.seen.clear()
    return c


def test_the_app_gives_the_core_ours(c):
    core = c.get(0x284E5758)
    slots = [c.get(core + 0x42A0 + 4 * k) for k in range(14)]
    ours = A.load()[1]["af_notice"] | 1
    assert slots.count(ours) == 13 and slots.count(0x2808F6FD) == 1
    assert c.get(A.MP) == c.metro["mp_data"]


# ---- the operations ----
def test_a_move_to_an_empty_place_every_place(c):
    row(c, (1, LITE16, True))
    at = 1
    for to in BLOCKS[1:] + [1]:
        if c.do(MOVE, at, to) < 0:                          # (stock's own no: a row B without a split)
            assert c.marks() == {at: 1}
            continue
        assert c.marks() == {to: 1} and list(c.grid()) == [to], (at, to)
        at = to
    assert at == 1


@pytest.mark.parametrize("pid", IDS)
def test_every_version(pid, c):
    row(c, (2, pid, True))
    assert c.do(MOVE, 2, 5) == 0 and c.marks() == {5: IDS.index(pid)}
    assert c.do(COPY, 5) == 0
    c.do(CLEAR, 5)
    assert c.marks() == {} and c.do(PASTE, 3) == 0 and c.marks() == {3: IDS.index(pid)}


@pytest.mark.parametrize("a, b", [(0, 0), (1, 0), (0, 1), (1, 1)])
@pytest.mark.parametrize("pids", [(LITE, LITE), (LITE, LITE14), (LITE16, STOCK_MODEL)])
def test_a_swap_with_the_neighbour(a, b, pids, c):
    b &= pids[1] in IDS
    for op, at in ((RIGHT, 3), (LEFT, 4)):
        c.empty()
        row(c, (3, pids[0], a), (4, pids[1], b))
        assert c.do(op, at) == 0 and c.seen[0][0] == 0x0D05
        assert c.grid() == {3: (pids[1], 2 if pids[1] in IDS else 0), 4: (pids[0], 1)}
        want = {4: IDS.index(pids[0])} if a else {}
        if b:
            want[3] = IDS.index(pids[1])
        assert c.marks() == want


@pytest.mark.parametrize("a, b", [(0, 0), (1, 0), (0, 1), (1, 1)])
def test_a_move_onto_a_block(a, b, c):
    for one, other in ((2, 5), (5, 2)):
        c.empty()
        row(c, (one, LITE, a), (other, LITE, b))
        assert c.do(MOVE, one, other) == 0
        assert c.grid() == {other: (LITE, 1)} and c.marks() == ({other: 0} if a else {})


def test_a_row_shifts(c):
    """A block moved onto the one in the other row of its column: that row makes room (0x2705)."""
    for path in (0, 20):
        for one, other in ((13, 3), (3, 13)):
            for a, b in ((1, 1), (1, 0), (0, 1)):
                c.empty()
                row(c, *((path + k, *w) for k, *w in ((other, LITE14, b), (one, LITE, a), (1, STOCK_MODEL, 0), (2, STOCK_MODEL, 0),
                                                       (12, STOCK_MODEL, 0), (14, STOCK_MODEL, 0))))
                assert c.do(MOVE, path + one, path + other) > 0 and c.seen[0][0] == 0x2705
                at = {n: x for x, (_, n) in c.grid().items() if n}
                assert len(c.grid()) == 6 and at[1] != path + other
                assert c.marks() == {at[n]: v for n, v, on in ((1, 2, b), (2, 0, a)) if on}


def test_copy_and_paste(c):
    row(c, (1, LITE, 1), (21, LITE, 0), (22, LITE16, 1), (23, STOCK_MODEL, 0))
    was = c.sec()
    assert c.do(COPY, 1) == 0 and c.seen == [] and c.sec() == was
    for to, left in ((21, {21: 0, 22: 1}), (22, {21: 0, 22: 0}), (5, {5: 0, 21: 0, 22: 0})):  # over each kind, an empty place
        assert c.do(PASTE, to) == 0 and c.marks() == {1: 0, **left}
    c.do(CLEAR, 21)
    assert c.do(PASTE, 23) == 0 and c.marks() == {1: 0, 5: 0, 22: 0, 23: 0}
    c.do(CLEAR, 1)                                          # the copy is its own: the block may go, or lose its mark
    assert c.do(PASTE, 1) == 0 and c.marks() == {1: 0, 5: 0, 22: 0, 23: 0}
    c.mark(5, LITE, 0)
    assert c.do(COPY, 5) == 0 and c.do(PASTE, 22) == 0      # a fixed one over one on Auto
    assert c.grid()[22][0] == LITE and c.marks() == {1: 0, 23: 0}
    assert c.do(COPY, 8) == 0 and c.do(PASTE, 23) == 0      # an empty place copied: the paste clears
    assert 23 not in c.grid() and c.marks() == {1: 0}


def test_what_is_copied_keeps_its_mark_across_presets(c):
    row(c, (1, LITE16, 1))
    c.do(COPY, 1)
    c.do(CLEAR_ALL)
    c.mu.mem_write(c.metro["mp_data"], bytes(28))           # (another preset, without marks)
    assert c.do(PASTE, 7) == 0 and c.marks() == {7: 1}


def test_the_copy_of_a_half_and_of_what_is_no_block(c):
    row(c, (1, LITE, 1))
    assert c.do(COPY_HALF, 1, 1) == 0 and c.get(A.HOME + 12) in (0, 1)
    for b in (0, 9, 10, 19, 20, 29, 30, 39):
        c.put(A.HOME + 12, 5)
        c.do(COPY, b)
        assert c.get(A.HOME + 12) == 0, b
    c.put(A.HOME + 12, 5)
    c.mark(1, LITE, 0)
    c.do(COPY_HALF, 1, 1)
    assert c.get(A.HOME + 12) == 0


def test_clears(c):
    row(c, (1, LITE, 1), (2, LITE16, 1), (33, LITE, 1))
    assert c.do(CLEAR, 1) == 0 and c.marks() == {2: 1, 33: 0}
    assert c.do(CLEAR, 1) == 0 and c.marks() == {2: 1, 33: 0}
    assert c.put_block(1, LITE, 9) == 0 and c.marks() == {2: 1, 33: 0}          # a new block has none
    c.seen.clear()
    assert c.do(CLEAR_ALL) == 0 and [x[0] for x in c.seen] == [0x0301] and c.marks() == {} and c.sec() == bytes(24)


@pytest.mark.parametrize("way", [ASSIGN_BROWSER, ASSIGN_EDITOR, SET_BLOCK, SET_BLOCK_N])
def test_a_model_set_at_a_place(way, c):
    row(c, (1, LITE, 1), (2, LITE, 1))

    def put(b, pid):
        return c.choose(b, pid, way) if way in (ASSIGN_BROWSER, ASSIGN_EDITOR) else c.put_block(b, pid, 7, way)
    was = c.sec()
    assert put(1, LITE) == 0 and c.seen                                 # the same: it stays (a finished image's amp list
    assert c.sec() == was or BUILT and way == ASSIGN_BROWSER            # clears it itself: a fixed version picked there)
    for pid in (LITE16, LITE, STOCK_MODEL, LITE):                       # another: gone, also when the first is back
        assert put(1, pid) == 0 and c.grid()[1][0] == pid and c.marks() == {2: 0}
    assert put(25, LITE) == 0 and c.marks() == {2: 0}


def test_our_own_version_change(c):
    """What version_knob.s has to do: OURS = block + 1, the type change, OURS = 0, then mp_mark_set."""
    row(c, (1, LITE, 1), (2, LITE, 1))
    was = c.sec()
    c.put(A.OURS, 2)
    assert c.choose(1, LITE16, ASSIGN_EDITOR) == 0 and c.choose(2, LITE16) == 0     # (2 is not the one it names)
    c.put(A.OURS, 0)
    raw = int.from_bytes(c.sec()[8:20], "little")
    assert raw == 1 and c.sec() != was                                  # the old version's mark: it counts for nothing
    assert c.call(c.metro["mp_mark"], 1, LITE16) == 0 and c.call(c.metro["mp_mark"], 1, LITE) == 1
    assert c.mark(1, LITE16) == 1 and c.marks() == {1: 1}
    assert c.do(MOVE, 1, 6) == 0 and c.marks() == {6: 1}


# ---- refused and failed ----
def test_what_stock_refuses_changes_nothing(c):
    row(c, (1, LITE, 1), (8, LITE16, 1), (2, STOCK_MODEL, 0), (21, LITE14, 1))
    was, grid = c.sec(), c.grid()
    for at, *args in ((LEFT, 1), (RIGHT, 8), (MOVE, 1, 1), (MOVE, 5, 6), (MOVE, 5, 1), (MOVE, 1, 0), (MOVE, 0, 1), (MOVE, 1, 9),
                      (MOVE, 1, 40), (MOVE, 41, 1), (RIGHT, 9), (COPY, 77), (PASTE, 77), (CLEAR, 77), (CLEAR, 0)):
        c.do(at, *args)
        assert c.sec() == was and c.grid() == grid, (hex(at), args)


def fill(c, path):
    """Blocks of Line 6's on a path until its DSP takes no more. -> the free places of its row A"""
    for b in [20 * path + k for k in list(range(11, 19)) + list(range(2, 9))]:
        if all(c.choose(b, pid) < 0 for pid in (HEAVY, MIDDLE, 388)):
            break
    return [b for b in range(20 * path + 1, 20 * path + 9) if b not in c.grid()]


@pytest.mark.parametrize("onto", [None, STOCK_MODEL])
def test_a_move_that_fails_after_it_took_the_block_out(onto, c):
    """To a full path: stock has lost the block, says an error and posts nothing. What was at the other place stays."""
    row(c, *([(1, onto, 0)] if onto else []), (21, LITE16, 1), (22, LITE, 1))
    free = fill(c, 0)
    to = 1 if onto else free[0]
    c.seen.clear()
    assert c.do(MOVE, 21, to) == -19 and c.seen == []
    assert 21 not in c.grid() and c.grid().get(to) == ((onto, 0) if onto else None) and c.marks() == {22: 0}


@pytest.mark.parametrize("onto, kept", [(LITE, 0), (LITE, 1), (LITE14, 1), (None, 0)])
@pytest.mark.parametrize("placed", [False, True])
def test_a_failed_move_onto_a_block_on_auto(onto, kept, placed, c):
    """The same with a version at the other place (a full DSP takes one for another, so the error is made here, in stock's
    call of the work's second half, before it or after it): what stays there keeps its own mark; the block that came all the
    same brings its own, but for one over the same version, which nothing tells from what was there."""
    row(c, *([(1, onto, kept)] if onto else []), (21, LITE, 1), (22, LITE16, 1))

    def fail(u, a, s, _):
        if a == 0x28145DA8 and not placed:
            u.reg_write(UC_ARM_REG_R0, 0xFFFFFFED)
            u.reg_write(UC_ARM_REG_PC, 0x28145DAC | 1)
        elif a == 0x28145DAC and placed:
            u.reg_write(UC_ARM_REG_R0, 0xFFFFFFED)
    hooks = [c.mu.hook_add(UC_HOOK_CODE, fail, None, a, a) for a in (0x28145DA8, 0x28145DAC)]
    c.mu.ctl_flush_tb()
    c.seen.clear()
    r = c.do(MOVE, 21, 1)
    for h in hooks:
        c.mu.hook_del(h)
    assert r == -19 and c.seen == [] and 21 not in c.grid()
    assert c.grid().get(1) == ((LITE, 2 if onto else 1) if placed else (onto, 1) if onto else None)
    there = 0 if placed and onto != LITE else IDS.index(onto) if onto and kept else None
    assert c.marks() == {22: 1, **({} if there is None else {1: there})}


def test_a_paste_that_does_not_fit(c):
    row(c, (1, LITE, 0), (2, LITE16, 1), (21, LITE, 1))
    free = fill(c, 0)
    c.do(COPY, 21)
    was = c.sec()
    c.seen.clear()
    r = c.do(PASTE, free[0])
    print("result", r, [hex(x[0]) for x in c.seen])
    assert r < 0 and free[0] not in c.grid() and c.sec() == was
    assert c.get(A.HOME + 8) == 0


# ---- random operations against the truth ----
@pytest.mark.parametrize("seed", range(6))
def test_random_operations(seed, c):
    """Every block made here has a number of its own, so it is known wherever it goes; truth: number -> marked as."""
    run = random.Random(seed)
    truth, n, done, clip = {}, 0, {}, 0
    for step in range(220):
        op = run.choice("RRLLMMMMVVVAAAACPPXK" * 3 + "Z")
        a, b = run.choice(BLOCKS), run.choice(BLOCKS)
        grid = c.grid()
        if grid and op in "RLMVCXK" and run.random() < .85:
            a = run.choice(list(grid))
        if op in "RLXZCP":
            r = c.do({"R": RIGHT, "L": LEFT, "X": CLEAR, "C": COPY, "P": PASTE, "Z": CLEAR_ALL}[op], *[a] * (op != "Z"))
        elif op in "MV":
            r = c.do(MOVE, a, b if op == "M" else a + 10 if a % 20 < 10 else a - 10)
        elif op == "K" and a in grid and grid[a][0] in IDS:  # the knob's marks
            on = run.random() < .7
            r = c.mark(a, grid[a][0], on)
            twins = [x for x, g in grid.items() if g[1] == grid[a][1] and x != a]
            if twins:                                        # (a copy has its original's number: marked alike)
                for x in twins:
                    c.mark(x, grid[x][0], on)
            truth[grid[a][1]] = IDS.index(grid[a][0]) if on else None
            if c.get(A.HOME + 12) and clip == grid[a][1] or clip == grid[a][1]:
                c.do(COPY, a)
        elif op == "A" and len(grid) < 10:
            n += 1
            pid = run.choice(IDS[:3] + (PEDAL, STOCK_MODEL, STOCK_MODEL))
            r = c.put_block(a, pid, n, run.choice((SET_BLOCK, SET_BLOCK_N)))
            if r == 0:
                if a in c.marks():                           # the same model set there: the place keeps its mark
                    assert grid[a][0] == pid
                    truth[n] = IDS.index(pid)
                else:
                    assert a not in grid or grid[a][0] != pid or truth.get(grid[a][1]) is None
        else:
            continue
        if op == "C":
            clip = grid[a][1] if a in grid else 0
        done[op, r >= 0] = done.get((op, r >= 0), 0) + 1
        now = c.grid()
        want = {x: truth[g[1]] for x, g in now.items() if truth.get(g[1]) is not None}
        assert c.marks() == want, (step, op, a, b, r, grid, now)
    print(done)
    assert sum(1 for k in done if k[1]) >= 8


def test_without_the_follower_the_marks_stay_behind():
    c = rig(False)
    row(c, (1, LITE, 1))
    assert c.do(MOVE, 1, 5) == 0
    assert int.from_bytes(c.sec()[8:20], "little") == 1


# ---- stock's own work is the same ----
def script(c):
    out = []
    row(c, (1, LITE, 1), (2, LITE16, 0), (3, STOCK_MODEL, 0), (13, STOCK_MODEL, 0), (21, LITE, 1))
    for at, *args in ((RIGHT, 1), (LEFT, 1), (MOVE, 3, 13), (COPY, 2), (PASTE, 6), (PASTE, 2), (MOVE, 6, 24), (MOVE, 1, 1), (CLEAR, 2),
                      (COPY, 8), (PASTE, 4), (CLEAR_ALL,)):
        c.seen.clear()
        out.append((hex(at), args, c.do(at, *args), list(c.seen), c.grid()))
    return out


def test_results_notices_and_blocks_are_stocks():
    assert script(rig()) == script(rig(False))


def test_every_other_notice_goes_through(c):
    """Each code the core or nam_afb.s posts, by way of ours: the same message reaches the app's function, its answer comes
    back, no mark changes. And nam_afb.s's own notice goes to the app's function, not through ours."""
    row(c, (1, LITE, 1))
    was, msg = c.sec(), T.SCRATCH + 0x200
    syms, entered = A.load()[1], []
    h = c.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: entered.append(a), None, syms["af_notice"], syms["af_notice"])
    c.mu.ctl_flush_tb()
    codes = (0x0402, 0x0704, 0x0804, 0x0904, 0x0B05, 0x1005, 0x1105, 0x1205, 0x1406, 0x1506, 0x1606, 0x1707, 0x1808, 0x1909, 0x1A0A,
             0x1C0B, 0x280C, 0x290C, 0x2A0E, 0x2E0D, 0x2F05, 0x4E46)
    for code in codes:
        m = struct.pack("<IHH", 0, code, 0) + struct.pack("<2I", 1, 2) + bytes(range(0x98))
        c.mu.mem_write(msg, m)
        c.core_notices.clear()
        c.call(syms["af_notice"], msg)
        assert c.core_notices == [m] and c.sec() == was, hex(code)
    assert len(entered) == len(codes)
    c.core_notices.clear()
    c.call(APP_NOTICE, msg)                                 # nam_afb.s: CORE_POST
    assert c.core_notices == [m] and len(entered) == len(codes) and c.sec() == was
    c.core_notices.clear()
    c.mu.hook_del(h)


def test_it_waits_for_nothing_and_tells_nobody(c):
    """In each operation the follower takes no lock but the core's own, which is held already, and calls neither the edited
    mark nor a paint: everything until it goes on to stock. Interrupts are on again after it. The preset is marked edited by
    stock, for every notice but clear all's; a copy marks nothing."""
    mu, syms = c.mu, A.load()[1]
    inside, bad, sps, edited = [], [], [], []
    core = c.get(0x284E5758)

    def enter(u, a, s, _):
        inside.append(a)

    def leave(u, a, s, _):
        if inside:
            if u.reg_read(UC_ARM_REG_PRIMASK):
                bad.append("interrupts off")
            inside.clear()

    def lock(u, a, s, _):
        if inside and (a != LOCK or u.reg_read(UC_ARM_REG_R0) != core + CORE_LOCK):
            bad.append(hex(a))
    hooks = [mu.hook_add(UC_HOOK_CODE, enter, None, syms["af_notice"], syms["af_notice"]),
             mu.hook_add(UC_HOOK_CODE, leave, None, APP_NOTICE, APP_NOTICE),
             mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: inside and sps.append(u.reg_read(UC_ARM_REG_SP)), None, A.HOME, A.HOME_END),
             mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: edited.append(1), None, EDITED, EDITED)]
    hooks += [mu.hook_add(UC_HOOK_CODE, lock, None, a, a) for a in LOCKS + (LOCK,)]
    hooks.append(mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: edited.append(1), None, 0x280D5D14, 0x280D5D14))
    mu.ctl_flush_tb()
    row(c, (1, STOCK_MODEL, 0), (2, STOCK_MODEL, 0), (3, LITE14, 1), (13, LITE, 1), (21, LITE, 1))
    for at, *args in ((RIGHT, 1), (MOVE, 3, 13), (COPY, 21), (PASTE, 26), (MOVE, 21, 24), (CLEAR, 26), (COPY, 8), (PASTE, 4), (CLEAR_ALL,)):
        edited.clear()
        c.do(at, *args)
        assert bool(edited) == (at not in (COPY, CLEAR_ALL)), hex(at)      # (clear all: not by its notice)
        assert not bad and not inside, (hex(at), bad)
    for h in hooks:
        mu.hook_del(h)


def test_its_stack(c):
    """Its deepest stack against what the operations use themselves without it."""
    low = {}
    for follow in (True, False):
        r = rig(follow)
        row(r, (1, LITE, 1), (2, STOCK_MODEL, 0), (3, LITE, 1), (13, STOCK_MODEL, 0), (21, LITE, 1), (22, LITE, 1))
        least = [E.SP]
        h = r.mu.hook_add(UC_HOOK_MEM_WRITE, lambda u, k, a, n, v, _: least.__setitem__(0, min(least[0], a)) if E.SP - 0x4000 < a < E.SP else 0)
        r.mu.ctl_flush_tb()
        for at, *args in ((RIGHT, 1), (LEFT, 2), (MOVE, 3, 13), (CLEAR, 1), (COPY, 21), (PASTE, 2)):
            least[0] = E.SP
            r.quiet(at, 0, *args)
            low.setdefault((hex(at), *args), []).append(E.SP - least[0])
        r.mu.hook_del(h)
    print({k: v for k, v in low.items()})
    assert all(with_ - without <= 360 for with_, without in low.values())


# ---- while the section is somebody else's ----
def test_a_preset_coming_in_and_a_newer_versions_section(c):
    row(c, (1, LITE, 1), (2, LITE16, 1))
    for hold, undo in ((lambda: c.state("busy", 1), lambda: c.state("busy", 0)),
                       (lambda: c.mu.mem_write(LOADING, b"\1"), lambda: c.mu.mem_write(LOADING, b"\0")),
                       (lambda: c.state("value", 255), lambda: c.state("value", 0))):
        was = c.sec()
        hold()
        for at, *args in ((RIGHT, 1), (COPY, 1), (PASTE, 5), (CLEAR, 5), (LEFT, 2)):
            c.do(at, *args)
            assert c.sec() == was
        undo()


def test_somebody_else_changes_the_section_meanwhile(c):
    """The metronome's values written by another task while the follower reads the blocks: both changes are there."""
    row(c, (1, LITE, 1))
    once, ours = [], A.load()[1]["af_notice"]

    def write(u, a, s, _):
        if a == ours:
            once.append(0)
        elif once == [0]:                                   # (its first look at a block: it has read the section by then)
            once.append(1)
            new = bytearray(c.sec())
            new[5], new[6], new[7] = new[5] | 1, 5, 1
            new[23] = sum(new[:23]) & 255
            u.mem_write(c.metro["mp_data"], bytes(new))
            c.state("value", 12)
    hooks = [c.mu.hook_add(UC_HOOK_CODE, write, None, a, a) for a in (0x281383BC, ours)]
    c.mu.ctl_flush_tb()
    assert c.do(MOVE, 1, 4) == 0 and once[:2] == [0, 1]
    for h in hooks:
        c.mu.hook_del(h)
    assert c.marks() == {4: 0} and c.sec()[5:8] == b"\3\5\1" and c.state("value") == 12


def test_the_metronomes_values_stay(c):
    s = section(flags=1, beats=7, accent=1)[2:]
    c.mu.mem_write(c.metro["mp_data"], s)
    c.state("value", 12)
    row(c, (1, LITE, 1))
    assert c.do(MOVE, 1, 4) == 0 and c.marks() == {4: 0} and c.sec()[5:8] == b"\3\5\1"
    assert c.do(CLEAR, 4) == 0 and c.sec() == s and c.state("value") == 12


def test_a_whole_preset_comes_in(c):
    """Stock's own way in, with its clears and its blocks' notices: the marks after it are the preset's, and no notice was
    followed in between."""
    base = next(p for p in presets() if 12 not in dict(parse(p)[2]))
    marks = {1: 0, 13: 2, 38: 4}                            # (not by what its blocks are: nothing may look)
    n = sum((v + 1) << 3 * BLOCKS.index(b) for b, v in marks.items())
    sec = section(flags=2, beats=2, accent=0, more=n.to_bytes(12, "little") + bytes(3))
    data = with_section(base, sec)
    row(c, (1, LITE, 1), (2, LITE16, 1))
    busy = []
    h = c.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: busy.append(c.state("busy")), None, APP_NOTICE, APP_NOTICE)
    c.mu.ctl_flush_tb()
    c.mu.mem_write(0x29A10000, data)
    r = i32(c.quiet(BLOB, 0x29A10000, len(data)))
    codes = [x[0] for x in c.seen]
    print("result", r, [hex(x) for x in codes])
    c.mu.hook_del(h)
    assert r >= 0 and 0x0402 in codes and busy and all(busy)
    assert c.sec() == sec[2:]
    c.flush()
    assert c.sec() == sec[2:] and len(c.grid()) > 2


# ---- the build ----
def test_the_module_is_what_the_source_makes():
    pytest.importorskip("ziglang")
    assert A.compile_() == A.load()


def images():
    return [p for p in os.environ.get("AUTO_FOLLOW_IMAGES", "").split(";") if p]


def test_the_sites_are_stocks_in_the_images():
    for path in [E.STOCK, E.MNLFI] + images():
        mem = E.base(path)[0x28000000]
        if A.ours_of(lambda a, n: bytes(mem[a - 0x28000000:][:n])):
            continue                                              # (a build with the stage in it: the next test)
        assert {a: mem[a - 0x28000000:][:4].hex() for a in A.STOCK} == A.STOCK, path
        assert hashlib.md5(mem[A.HOME - 0x28000000:A.HOME_END - 0x28000000]).hexdigest() == A.HOME_MD5, path


@pytest.mark.skipif(not images(), reason="set AUTO_FOLLOW_IMAGES")
def test_the_stage_on_finished_images():
    import stage_main
    import version_knob as vk
    done = 0
    for path in images():
        e0 = E.pa.get_entry_swapped(E.pa.load_l6ia_from_any(path)[0], 0)
        im = stage_main.Image(e0)
        if im.rd(vk.KEY_WORD, 4) == vk.STOCK[vk.KEY_WORD][:4]:
            with pytest.raises(SystemExit, match="no Version knob"):
                A.apply_e0(e0, METRO_AT)
            continue
        want = A.patches(metronome.build(METRO_AT, {})[1])
        if A.ours_of(im.rd):                                      # the build put it in: every byte as the stage writes it
            assert {a: im.rd(a, len(b)) for a, b in want.items()} == {a: bytes(b) for a, b in want.items()}
            done += 1
            continue
        new, log = A.apply_e0(e0, METRO_AT)
        print(log)
        now = stage_main.Image(new)
        changed = {i for a, b in zip(im.segs, now.segs) for i in range(a[2]) if im.b[a[1] + i] != now.b[b[1] + i] and a[3] == 0x28000000}
        assert all(any(a <= 0x28000000 + i < a + len(b) for a, b in want.items()) for i in changed)
        assert len(new) == len(e0) and A.ours_of(now.rd) == A.OURS
        with pytest.raises(SystemExit):
            A.apply_e0(new, METRO_AT)                             # not twice
        done += 1
    assert done
