"""version_knob v9, the snapshot keep: a version change keeps each snapshot's amp and each snapshot's value of every
snapshot-controlled knob of the block; everything else is as v7 / v8 (plain values kept, never reset; where the keep
cannot, v8's guard refuses, T 39). Two knobs, step 1: the change is the browser's block-type card (Floor.vturn picks the
card a version step would: vk_assign -> vk_keep, the same keep).

test_version_knob_v7's Floor (the stock knob panel, turn step and draw windows of 3.80.0 in unicorn, the UI's
controller table a stand-in at MODEL + 0x14c) with the UI's snapshot store added at MODEL + 0xd49a (8 records of
0x2d4 B, an entry of 7 B per table row; the playing snapshot at MODEL + 0xeb63), and the stock's own changes to the
table and the records as recording F saw them on a Floor (snapshot_store.drop / recreate, which
test_snapshot_store replays byte for byte against the Floor's dumps): the type change drops the block's rows and
overwrites their entries; the Controller knob's assignment 0x280a8d68 with 0x13 (press-and-turn) makes the row at
the first free place and puts the value of the moment into every record. A recall here sets each snapshot-controlled
parameter from the playing record (session 2 on the Floor: what a recall plays is what the record holds).

v9.1 (the review of v9): the keep ends in the draw that ends the late restore (the step's own on the Floor), follows its
block whatever is selected, writes nothing past another preset's load (PRESET_IDX) or a change of the block, uses the
snapshot playing at the save, and takes the filter's number as in place.
v9.2 (the second review): the records are the stock's COMPACT lists (snapshot_store: append at COUNT, remove shifts
down, from the disassembly); the keep finds each entry by its row byte, writes only its own re-made rows' entries,
waits for an entry not there yet (at most SFIX_WAIT draws, else T 37 6), then re-checks SFIX_CHECK draws.

What only a Floor can show: that 0x280a8d68 called from the step's own redraw (as v7 calls it for EXP rows) fills the
records at once as press-and-turn did (floor3 says so for the draw after: T 3C waiting 0) and nothing refills them
later (v9.1 no longer looks again); that the descriptor keeps the new type once shown (else T 0A 3 ends the keep);
that PRESET_IDX changes on every load of another preset; that the engine plays a written value on recall for every
parameter type (session 2 showed Model and Input); what a snapshot whose Model the new version has no capture for
plays on recall (the filter moves only the playing one's number; the records keep theirs); the sound at the step and
at recalls; the drop rule with more than two rows. snapshot_store.drop assumes the two-row rule of recording F
generalises: each of the block's rows takes the next row's type and value, the last its own; the keep does not depend
on it (it saves before the drop and writes every non-playing record after the re-create), only this stand-in does.

    HX_FLOOR_HXF=... python -m pytest test_version_knob_v9.py
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import version_knob as vk  # noqa: E402
import snapshot_store as ss  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_v7 as v7  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP  # noqa: E402

STORE_GET, SNAP_PUT = 0x280928C4, 0x280D9C34          # v9.3: the store's getter, the stock's find-or-append

REC = v7.MODEL + (ss.REC0 - ss.UI_MODEL)
NOW = v7.MODEL + (ss.SNAP_NOW - ss.UI_MODEL)
CNT = v7.MODEL + (ss.COUNT - ss.UI_MODEL)
TAB = v7.ROWS
F1 = 0x3F800000


def f32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def bounds(slot):
    """(type, min, max) of a Lite block's parameter as its snapshot row carries them (Model: int 1..128, the
    floorF rows; the others float 0..1)."""
    return (2, 1, 128) if slot == 0 else (3, 0, F1)


MODELS = [9, 10, 11, 9, 9, 9, 9, 9]
INPUTS = [f32(x) for x in (0.6, 0.22, 0.32, 0.5, 0.5, 0.5, 0.5, 0.5)]
BASS = [f32(x) for x in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)]


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class FloorS(v7.FloorE):
    """rows: v7 tuples (ctl, word, block, slot, ..) at rows 0, 1, ..; snaps {row: 8 values} the records of the
    snapshot rows (their type from the parameter), appended to the lists in `order` (rows; default row order) as the
    stock appends them; now: the playing snapshot (0-based). lag: the slots whose re-create appends its entry only at
    the next draw (True: all), a stand-in of a late fill."""

    def __init__(self, rows=(), snaps=None, now=0, lag=(), order=None, **kw):
        super().__init__(rows=rows, **kw)
        self.lag, self.queue, self.retype = lag, [], None
        recs = bytearray(ss.SPAN)
        for k in range(ss.NSNAP):
            for j in range(ss.NENT):
                recs[ss.entry_addr(k, j) - ss.REC0] = ss.FREE
        snaps = snaps or {}
        n = 0
        for j in (sorted(snaps) if order is None else order):
            vals = snaps[j]
            slot = rows[j][3]
            t, lo, hi = bounds(slot)
            r = bytearray(self.u.mem_read(TAB + ss.ROW * j, ss.ROW))
            r[0x18:0x28] = bytes([t, 0, 0, 0]) + struct.pack("<I", lo) + bytes([t, 0, 0, 0]) + struct.pack("<I", hi)
            self.u.mem_write(TAB + ss.ROW * j, bytes(r))
            for k in range(ss.NSNAP):
                o = ss.entry_addr(k, n) - ss.REC0
                recs[o:o + ss.ENT] = bytes([j, t]) + struct.pack("<I", vals[k]) + b"\0"
            n += 1
        self.u.mem_write(REC, bytes(recs))
        self.u.mem_write(NOW, bytes([now]))
        self.u.mem_write(CNT, bytes([n]))
        self.puts = []
        for a in (STORE_GET, SNAP_PUT):
            self.u.hook_add(UC_HOOK_CODE, self._store, begin=a, end=a)

    def _store(self, u, addr, size, _):
        """0x280928c4: the store; 0x280d9c34(store, row, type | value << 8, value >> 24): snapshot_store.update on
        the playing record (the stock's find-or-append, its disassembly)."""
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if addr == SNAP_PUT:
            assert r[0] == 0x5D0E, r[0]
            rc = self.recs()
            value = (r[2] >> 8) | (r[3] << 24) & 0xFFFFFFFF
            self.set_cnt(ss.update(rc, self.cnt(), self.byte(NOW), r[1] & 0xFF, r[2] & 0xFF, value))
            self.put(recs=rc)
            self.puts.append((r[1] & 0xFF, r[2] & 0xFF, value))
        u.reg_write(UC_ARM_REG_R0, 0x5D0E if addr == STORE_GET else 0)
        u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))

    def cnt(self):
        return self.byte(CNT)

    def set_cnt(self, n):
        self.u.mem_write(CNT, bytes([n]))

    def entry(self, k, row):
        return ss.entry(self.recs(), self.cnt(), k, row)

    def remove(self, row):
        """A row removed as the stock removes it (0x280da8d4) and freed in the table."""
        r = self.recs()
        self.set_cnt(ss.remove(r, self.cnt(), row))
        self.put(recs=r)
        self.u.mem_write(TAB + ss.ROW * row + 0x44, bytes([ss.FREE]))

    def edit(self, k, row, value):
        """A knob turn on snapshot k playing (0x280d9c34's update)."""
        self.u.mem_write(NOW, bytes([k]))
        r = self.recs()
        t = self.entry(k, row)[1]
        self.set_cnt(ss.update(r, self.cnt(), k, row, t, value))
        self.put(recs=r)

    def tab(self):
        return bytearray(self.u.mem_read(TAB, ss.ROW * ss.NROW))

    def recs(self):
        return bytearray(self.u.mem_read(REC, ss.SPAN))

    def put(self, tab=None, recs=None):
        if tab is not None:
            self.u.mem_write(TAB, bytes(tab))
        if recs is not None:
            self.u.mem_write(REC, bytes(recs))

    def entries(self):
        return ss.entries(self.recs(), self.cnt())

    def snap_rows(self, block=5):
        return ss.snap_rows(self.tab(), block)

    def recall(self, k, block=5):
        """Snapshot k recalled: every snapshot-controlled parameter of the block set from record k."""
        self.u.mem_write(NOW, bytes([k]))
        e = self.entries()[k]
        for j, slot in self.snap_rows(block).items():
            if j not in e:                                  # no entry (yet): nothing played (assumed)
                continue
            row, t, v = e[j]
            word = v if t != 3 else f32(v)
            self.params[block][slot] = (t, word)

    def values(self, slot, block=5):
        out = []
        for k in range(ss.NSNAP):
            self.recall(k, block)
            out.append(self.params[block][slot][1])
        return out

    def draw(self, knob, pid, **kw):
        q, self.queue = self.queue, []                      # a re-create whose entry comes late (lag): the stock's
        for j, rtype, value in q:                           # find-or-append now
            r = self.recs()
            self.set_cnt(ss.update(r, self.cnt(), self.byte(NOW), j, rtype, value))
            self.put(recs=r)
        return super().draw(knob, pid, **kw)

    def _stub(self, u, addr, size, _):
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if addr == 0x28148A8C and self.drop and not self.refuse and not self.later:
            t, rc = self.tab(), self.recs()                 # the stock type change: rows and entries as the Floor
            _, n = ss.drop(t, rc, r[1], self.cnt())
            self.put(t, rc)
            self.set_cnt(n)
        if addr == v7.ASSIGN and r[1] == ss.SNAP_CTL:       # press-and-turn's re-create, as the Floor's
            sp = u.reg_read(UC_ARM_REG_SP)
            w0, slot, byte, x = struct.unpack("<iIII", u.mem_read(sp, 16))
            self.assigned.append((r[0], r[1], r[2], r[3], slot, byte & 0xFF, x))
            t, rc = self.tab(), self.recs()
            ptype, value = self.params[r[3]][slot]
            ty, lo, hi = bounds(slot)
            late = self.lag is True or slot in self.lag
            j, n = ss.recreate(t, rc, self.cnt(), r[1], r[2], r[3], slot, byte & 0xFF, x, self.retype or ptype, value,
                               lo, hi, fill=not late)
            if late and j is not None:                      # the entry appended one draw later
                self.queue.append((j, self.retype or ptype, value))
            self.put(t, rc)
            self.set_cnt(n)
            u.reg_write(UC_ARM_REG_R0, 1)
            u.reg_write(tvk.UC_ARM_REG_PC, u.reg_read(tvk.UC_ARM_REG_LR))
            return
        super()._stub(u, addr, size, _)


SNAP_MODEL = (0x13, 4, 5, 0)
SNAP_INPUT = (0x13, 4, 5, 1)
SNAP_BASS = (0x13, 4, 5, 2)


def floor(rows, snaps, now=1, **kw):
    """Block 5 (A2 Lite) selected on snapshot `now` (its values playing), its knob 1 drawn."""
    f = FloorS(rows=rows, snaps=snaps, now=now, **kw)
    f.panel()
    f.select(5, 0, 380)
    for j, vals in snaps.items():                           # the playing snapshot's values are the block's now
        if rows[j][2] != 5:
            continue
        slot = rows[j][3]
        f.params[5][slot] = (bounds(slot)[0], vals[now])
    f.draw(0, 380)
    return f


kinds = tvk.kinds


def codes(f, *want):
    return [x for x in f.trace() if x[1] in want]


def settle(f, pid, n=3):
    for _ in range(n):
        f.draw(0, pid)


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestKeep(unittest.TestCase):
    def keep(self, rows, snaps, now=1, **kw):
        f = floor(rows, snaps, now=now, **kw)
        self.assertEqual(f.draw(0, 380)[0], b"12", "the value text: the stock one")
        plain = list(f.params[5])
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516)
        self.assertEqual(f.snap_rows(), {}, "the step dropped the rows (the Floor's drop)")
        settle(f, 516)
        return f, plain

    def test_model_and_input_kept_on_every_snapshot_stubbed_body(self):
        f, plain = self.keep([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS})
        self.assertEqual(sorted(f.snap_rows().values()), [0, 1], "both entries made again")
        self.assertEqual(f.values(0), MODELS, "each snapshot's amp")
        self.assertEqual(f.values(1), INPUTS, "each snapshot's Input")
        f.recall(1)
        self.assertEqual(f.params[5][2:], plain[2:], "the knobs without a snapshot entry: as before the step")
        self.assertEqual([x[3:] for x in codes(f, 0x3D)], [(1, 2, 5)], "done in the step's draw")
        self.assertEqual(codes(f, 0x39, 0x37), [])
        t3a = codes(f, 0x3A)
        self.assertEqual([x[3:] for x in t3a], [(0, 0, 1), (1, 1, 1)], "saved: slot, row, snapshot 2 playing")
        t3c = codes(f, 0x3C)
        self.assertEqual([(x[2], x[5] & 0xFF, x[5] >> 8 & 0xFF, x[5] >> 16) for x in t3c],
                         [(0, 0b11111101, 0, 1), (1, 0b11111101, 0, 1)], "every record but the playing one written")

    def test_number_128_kept_on_every_snapshot_stubbed_body(self):
        """The store's last number, on the playing snapshot and on the others."""
        for now in (0, 1):
            models = [128, 9] * 4
            f, _ = self.keep([SNAP_MODEL], {0: models}, now=now)
            self.assertEqual(codes(f, 0x39), [])
            self.assertEqual(f.values(0), models)

    def test_playing_snapshot_left_as_the_late_restore_made_it_stubbed_body(self):
        """The playing snapshot's record holds the value playing (the re-create's), never a write."""
        f, _ = self.keep([SNAP_INPUT], {0: INPUTS}, now=2)
        e = f.entries()
        j = list(f.snap_rows())[0]
        self.assertEqual(f32(e[2][j][2]), INPUTS[2])
        self.assertEqual([x[5] & 0xFF for x in codes(f, 0x3C)], [0b11111011])

    def test_three_steps_and_back_stubbed_body(self):
        """From snapshot 2: A2 Lite -> Lite 16 -> Lite 14 -> A2 Lite, the values read after each (session 3's steps)."""
        f = floor([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS}, now=1)
        last = -1
        for delta, pid in ((1, 516), (1, 572), (-1, 516), (-1, 380)):
            f.recall(1)
            f.vturn(delta)
            self.assertEqual(f.blocks[5], pid)
            settle(f, pid)
            done = [x[0] for x in codes(f, 0x3D) if x[0] > last]
            self.assertEqual(len(done), 1, pid)
            last = done[0]
            self.assertEqual(f.values(0), MODELS, pid)
            self.assertEqual(f.values(1), INPUTS, pid)

    def test_rows_move_and_are_looked_up_stubbed_body(self):
        """Another block's row first, an EXP row of this block, then the snapshot rows: after the drop the re-create
        takes the first free rows (EXP's old place first), not the old ones; the values follow them."""
        rows = [(2, 4, 7, 0), (0x13, 4, 7, 3), v7.EXP_BASS, SNAP_INPUT, SNAP_BASS]
        f = floor(rows, {1: BASS, 3: INPUTS, 4: BASS})
        other = [f.entry(k, 1) for k in range(8)]
        f.vturn(1)
        settle(f, 516)
        self.assertEqual(f.snap_rows(), {3: 1, 4: 2}, "Input and Bass at rows 3 and 4 again (EXP back at 2)")
        self.assertEqual(f.values(1), INPUTS)
        self.assertEqual(f.values(2), BASS)
        self.assertEqual([f.entry(k, 1) for k in range(8)], other, "the other block's snapshot records untouched")
        self.assertEqual([a[1] for a in f.assigned], [1, 0x13, 0x13], "EXP, then the two snapshot entries")

    def test_rows_land_elsewhere_stubbed_body(self):
        """A free row 0 before the snapshot rows: re-made at rows 0 and 1, the records written there."""
        rows = [(2, 4, 7, 0), SNAP_MODEL, SNAP_INPUT]
        f = floor(rows, {1: MODELS, 2: INPUTS})
        f.u.mem_write(TAB + 0x44, b"\x40")                  # the other block's row (no snapshot entry) freed: row 0
        f.vturn(1)
        settle(f, 516)
        self.assertEqual(f.snap_rows(), {0: 0, 1: 1})
        self.assertEqual(f.values(0), MODELS)
        self.assertEqual(f.values(1), INPUTS)

    def test_a_late_fill_is_waited_for_and_written_stubbed_body(self):
        """v9.2 (review 2, LOW 2): the re-create's entry appended only at the next draw (the stand-in's lag; the Floor
        appends in the call, 0x280a8f98): the step's draw finds no entry and writes nothing (T 3C waiting 0xFF); the
        next draw, after the fill landed, writes every record but the playing one (T 3E) and ends (T 3D)."""
        f = floor([SNAP_INPUT], {0: INPUTS}, lag=True)
        f.vturn(1)
        f.draw(0, 516)
        self.assertEqual([x[5] & 0xFFFF for x in codes(f, 0x3C)], [0xFF00], "the step's draw: all eight waiting")
        self.assertEqual((codes(f, 0x3D), f.byte(tvk.BASE + f.syms["vk_ents"])), ([], 3), "waiting (state 3)")
        f.draw(0, 516)                                      # the fill lands before this draw's keep
        self.assertEqual([x[5] & 0xFFFF for x in codes(f, 0x3E)], [0b11111101], "written after the fill")
        self.assertEqual([x[3:] for x in codes(f, 0x3D)], [(2, 1, 5)], "done in the second draw")
        self.assertEqual(f.values(1), INPUTS)

    def test_a_fill_that_never_comes_is_completed_by_the_stock_append_stubbed_body(self):
        """v9.3 (review 3, finding 3): no entry within SFIX_WAIT draws: the stock's own 0x280d9c34 appends it (all
        eight records, the count) with the playing snapshot's saved value, the fill writes the rest (T 3B, T 3D):
        never a snapshot row without its entries."""
        f = floor([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS}, lag=True)
        f.vturn(1)
        draw = f.draw

        def never(knob, pid, **kw):                         # (the stand-in: the fill never lands)
            f.queue.clear()
            return draw(knob, pid, **kw)
        f.draw = never
        settle(f, 516, 6)
        self.assertEqual([p[0] for p in f.puts], list(f.snap_rows()), "one stock append per re-made row")
        self.assertEqual(f.cnt(), 2)
        self.assertEqual(f.values(0), MODELS)
        self.assertEqual(f.values(1), INPUTS)
        self.assertEqual(len(codes(f, 0x3B)), 2)
        self.assertEqual([x[3] for x in codes(f, 0x3D)], [5], "done after SFIX_WAIT + 1 draws")
        self.assertEqual(codes(f, 0x37), [])

    def test_the_re_check_never_writes_stubbed_body(self):
        """v9.3 (review 3, finding 2): an edit on another snapshot to exactly the playing snapshot's value, during the
        re-check: it stays (v9.2 took it for a fill and wrote the saved value back). The re-check counts it (T 3F)."""
        f = floor([SNAP_INPUT], {0: INPUTS}, now=1)
        f.vturn(1)
        f.draw(0, 516)
        self.assertEqual(f.byte(tvk.BASE + f.syms["vk_ents"]), 4, "the re-check")
        j = list(f.snap_rows())[0]
        f.edit(4, j, INPUTS[1])                             # snapshot 5 turned to snapshot 2's value
        f.recall(1)
        settle(f, 516, 3)
        self.assertEqual(f.values(1), INPUTS[:4] + [INPUTS[1]] + INPUTS[5:], "the edit stays")
        self.assertEqual([x[5] & 0xFF for x in codes(f, 0x3F)], [0b00010000] * 2, "counted in both, not written")
        self.assertEqual(f.byte(tvk.BASE + f.syms["vk_ents"]), 0)

    def test_filter_steps_and_recalls_never_move_a_number_stubbed_body(self):
        """v9.3 (review 3, finding 1): the IR/NAM filter On, snapshot Models [9, 1, 9, ..] (9 unplayable on Lite 16):
        step on snapshot 1, recall snapshot 2, step back: every snapshot keeps its own number (v9.2 ended [1, 9, ..]:
        the memory's 9 on snapshot 2, the filter's 1 on snapshot 1)."""
        models = [9, 1, 9, 10, 11, 9, 1, 10]
        f = floor([SNAP_MODEL], {0: models}, now=0)
        f.filter = True
        f.step(1)
        self.assertEqual(f.params[5][0], (2, 1), "the filter's number plays")
        f.draw(0, 516)
        self.assertEqual(f.values(0), models, "the records keep their own numbers, the playing one's too")
        f.recall(1)
        f.step(-1)
        self.assertEqual(f.blocks[5], 380)
        f.draw(0, 380)
        self.assertEqual(f.params[5][0], (2, 1), "snapshot 2's own number plays")
        self.assertEqual(f.values(0), models)
        f.recall(0)
        f.step(1)
        f.draw(0, 516)
        f.recall(2)
        f.step(-1)
        f.draw(0, 380)
        self.assertEqual(f.values(0), models, "again from snapshot 1, back on snapshot 3")

    def test_another_blocks_step_while_pending_refused_stubbed_body(self):
        """v9.3 (review 3, finding 4): block 5's keep pending (before its draw); the browser's Lite 16 card picked on
        block 6 (no draw needed, unlike the knob) is refused (T 39 6) instead of saving over block 5's; block 5's keep
        then ends as usual in the next draw."""
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.vturn(1)
        f.select(6, 0, 380)
        frame = tvk.STACK - 0x100
        f.u.mem_write(frame + 124, struct.pack("<I", 0x280CA499))
        key = 0x20005000
        k = bytearray(20)
        k[0xC], k[0xD] = 12, 2
        struct.pack_into("<I", k, 0x10, 1)
        f.u.mem_write(key, bytes(k))
        f.call(tvk.BASE + f.syms["vk_assign"], tvk.OBJ, 6, key, 0, sp=frame)
        self.assertEqual(f.blocks[6], 380, "refused")
        self.assertEqual([(x[2], x[3]) for x in codes(f, 0x39)], [(6, 6)])
        f.draw(0, 516)
        self.assertEqual(f.values(1, block=5), INPUTS)

    def test_an_exp_only_keep_pending_refuses_another_step_stubbed_body(self):
        """Review 4, finding 5: block 5's keep with an EXP entry only (no snapshot entries) pending; block 6's card is
        refused (T 39 6) instead of saving over it."""
        f = floor([v7.EXP_BASS], {})
        f.vturn(1)
        self.assertNotEqual(f.byte(tvk.BASE + f.syms["vk_ents"]), 0, "pending")
        f.select(6, 0, 380)
        frame = tvk.STACK - 0x100
        f.u.mem_write(frame + 124, struct.pack("<I", 0x280CA499))
        key = 0x20005000
        k = bytearray(20)
        k[0xC], k[0xD] = 12, 2
        struct.pack_into("<I", k, 0x10, 1)
        f.u.mem_write(key, bytes(k))
        f.call(tvk.BASE + f.syms["vk_assign"], tvk.OBJ, 6, key, 0, sp=frame)
        self.assertEqual(f.blocks[6], 380, "refused")
        self.assertEqual([x[2] for x in codes(f, 0x39)], [6])

    def test_an_unsaved_model_edit_keeps_playing_stubbed_body(self):
        """Review 4, finding 3: Snapshot Edits = Discard: the Model turned to 12 on snapshot 1 is not in its record (9).
        A version change leaves 12 playing (the live value), the records as they were (the playing one's 9 too)."""
        f = floor([SNAP_MODEL], {0: MODELS}, now=0)
        f.params[5][0] = (2, 12)                            # the unsaved edit: the record keeps 9
        f.vturn(1)
        settle(f, 516, 4)
        self.assertEqual(f.params[5][0], (2, 12), "what plays is what played")
        self.assertEqual(f.values(0), MODELS)

    def test_the_append_only_for_a_missing_entry_stubbed_body(self):
        """Review 4: at the give-up only the row whose entry the playing record lacks gets the stock's append; the
        Input's entry, there already, is not written again."""
        f = floor([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS}, lag={0})
        f.vturn(1)
        draw = f.draw

        def never(knob, pid, **kw):
            f.queue.clear()
            return draw(knob, pid, **kw)
        f.draw = never
        settle(f, 516, 6)
        self.assertEqual([p[0] for p in f.puts], [list(f.snap_rows())[0]], "the Model's row only")
        self.assertEqual(f.values(0), MODELS)
        self.assertEqual(f.values(1), INPUTS)

    def test_the_count_checked_before_each_append_stubbed_body(self):
        """Review 5: COUNT 63 and two entries missing at the give-up: the first append takes the list to 64, the
        second is not made (v9.4 checked once: 65)."""
        f = floor([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS}, lag=True)
        f.vturn(1)
        draw = f.draw

        def never(knob, pid, **kw):
            f.queue.clear()
            if f.cnt() != 63 and not f.puts:
                for k in range(8):                          # every slot past the real list: a removed entry
                    for i in range(f.cnt(), 64):
                        f.u.mem_write(ss.entry_addr(k, i), b"\x18")
                f.set_cnt(63)
            return draw(knob, pid, **kw)
        f.draw = never
        settle(f, 516, 6)
        self.assertEqual(len(f.puts), 1)
        self.assertEqual(f.cnt(), 64)
        self.assertEqual([x[3] for x in codes(f, 0x37)], [6])

    def test_a_full_list_takes_no_append_stubbed_body(self):
        """Review 4, finding 4: at the give-up, COUNT is past T_N (64, ent_find's bound: every entry "not found"):
        vk_sapp appends nothing (no 0x280d9c34 call, COUNT kept) and the keep gives up (T 37 6)."""
        f = floor([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS}, lag=True)
        f.vturn(1)
        draw = f.draw

        def never(knob, pid, **kw):
            f.queue.clear()
            f.set_cnt(65)
            return draw(knob, pid, **kw)
        f.draw = never
        settle(f, 516, 6)
        self.assertEqual(f.puts, [])
        self.assertEqual(f.cnt(), 65)
        self.assertEqual([x[3] for x in codes(f, 0x37)], [6])

    def test_nothing_written_after_the_keep_ended_stubbed_body(self):
        """v9.1: once done (T 3D, in the step's draw) the keep writes nothing more: a later change of a record (a knob
        turn on another snapshot) stays."""
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.vturn(1)
        f.draw(0, 516)
        r = f.recs()
        j = list(f.snap_rows())[0]
        ss.set_value(r, 5, j, f32(0.9))
        f.put(recs=r)
        settle(f, 516)
        self.assertEqual(f.values(1), INPUTS[:5] + [f32(0.9)] + INPUTS[6:])
        self.assertEqual(len(codes(f, 0x3D)), 1)

    def test_records_of_another_type_get_the_saved_type_stubbed_body(self):
        """The re-made entry of another type (the Lite tables are checked equal, so not seen): every record but the
        playing one gets the saved type and value in the step's draw, never half written."""
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.retype = 2
        f.vturn(1)
        f.draw(0, 516)
        self.assertEqual(codes(f, 0x37), [])
        j = list(f.snap_rows())[0]
        e = f.entries()
        self.assertEqual([e[k][j][1] for k in range(8) if k != 1], [3] * 7, "the saved type")
        self.assertEqual([f32(e[k][j][2]) for k in range(8) if k != 1], [INPUTS[k] for k in range(8) if k != 1])

    def test_idle_unit_done_in_the_steps_own_draw_stubbed_body(self):
        """v9.1 (review 1): on an idle unit the only draws are the step's own (floor3: T 3C, then T 3D only at the
        next action). One draw after the step: the late restore ends, the entries are made again, the values written
        and checked; nothing pending (vk_ents, vk_pend 0)."""
        f = floor([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS})
        f.vturn(1)
        f.draw(0, 516)
        self.assertEqual([x[3:] for x in codes(f, 0x3D)], [(1, 2, 5)])
        self.assertEqual((f.byte(tvk.BASE + f.syms["vk_ents"]), f.byte(tvk.BASE + f.syms["vk_pend"])), (4, 0),
                         "only the re-check left (state 4), which holds no step")
        self.assertEqual(f.values(0), MODELS)
        self.assertEqual(f.values(1), INPUTS)
        f.recall(1)
        f.vturn(1)                                     # the next detent: not refused
        self.assertEqual(f.blocks[5], 572)
        self.assertEqual(codes(f, 0x39), [])

    def test_preset_change_while_pending_writes_nothing_stubbed_body(self):
        """Review 1a: the step, then (before any draw) another preset loaded whose block 5 is a Lite 16 with an Input
        snapshot row: none of the old preset's values go into it (T 0A 2, T 37 2), its records and knobs as loaded."""
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.vturn(1)
        new = [f32(x) for x in (0.11, 0.12, 0.13, 0.14, 0.15, 0.16, 0.17, 0.18)]
        g = FloorS(rows=[SNAP_INPUT], snaps={0: new}, now=1)
        f.put(g.tab(), g.recs())
        f.u.mem_write(tvk.PRESET_IDX, struct.pack("<I", 0x0105))
        f.blocks[5] = 516
        f.params[5] = list(tvk.DEFAULTS)
        f.params[5][1] = (3, new[1])
        knobs, recs = list(f.params[5]), f.recs()
        settle(f, 516)
        self.assertEqual(f.recs(), recs, "the new preset's records untouched")
        self.assertEqual(f.params[5], knobs, "its knobs untouched")
        self.assertEqual(f.assigned, [], "no entry made")
        self.assertEqual([x[3] for x in codes(f, 0x0A)], [2])
        self.assertEqual([x[3] for x in codes(f, 0x37)], [2])

    def test_filter_with_snapshot_rows_stubbed_body(self):
        """Review 2: the IR/NAM filter On, snapshot Models 9 (no Lite 16 capture in the stand-in) / 10 / 11: the late
        restore takes the filter's number as in place, so it ends in the step's draw and the rows come back; every
        other snapshot keeps its own number (the rule: kept, the engine plays what it can on recall); stepping back
        is not refused and gives each snapshot its number again."""
        models = [9, 10, 11, 9, 10, 11, 9, 10]
        f = floor([SNAP_MODEL], {0: models}, now=0)
        f.filter = True
        f.step(1)                                           # the Version knob (its number memory)
        self.assertEqual(f.params[5][0], (2, 1), "the filter's first number plays")
        f.draw(0, 516)
        self.assertEqual(list(f.snap_rows().values()), [0], "the row made again")
        self.assertEqual(codes(f, 0x37), [])
        self.assertEqual(f.byte(tvk.BASE + f.syms["vk_pend"]), 0)
        e, j = f.entries(), list(f.snap_rows())[0]
        self.assertEqual([e[k][j][2] for k in range(8)], models, "v9.3: the playing one keeps its own number too")
        f.recall(0)
        f.step(-1)
        self.assertEqual(f.blocks[5], 380, "not refused")
        f.draw(0, 380)
        self.assertEqual(f.values(0), models)

    def test_another_block_selected_before_the_re_create_stubbed_body(self):
        """Review 3: another block selected before the step's draw: the keep follows its own block (v9: T 37 2)."""
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.vturn(1)
        f.select(6, 0, 380)
        f.draw(0, 380)
        self.assertEqual(list(f.snap_rows(5).values()), [1])
        self.assertEqual(f.values(1, block=5), INPUTS)
        self.assertEqual(codes(f, 0x37), [])

    def test_recall_before_the_steps_draw_uses_the_saved_playing_snapshot_stubbed_body(self):
        """Review 1c (v9.1's vk_sact): the step on snapshot 2, snapshot 4 recalled before the step's draw (its rows are
        gone: nothing changes on the block, the re-create fills snapshot 2's value): record 2 is the one left, record 4
        written. Read live at the write (SNAP_NOW 3), record 4 would keep snapshot 2's value."""
        f = floor([SNAP_INPUT], {0: INPUTS}, now=1)
        f.vturn(1)
        f.recall(3)
        f.draw(0, 516)
        self.assertEqual(f.values(1), INPUTS)
        self.assertEqual([x[5] >> 16 for x in codes(f, 0x3C)], [1])

    def test_an_edit_between_draws_stays_stubbed_body(self):
        """Review 1c (v9.2, the waiting draws): Input done in the step's draw, Bass's entry late; Input edited on
        snapshot 6 before the next draw: the fill of Bass leaves the edit (a record done is never written again)."""
        f = floor([SNAP_INPUT, SNAP_BASS], {0: INPUTS, 1: BASS}, now=1, lag={2})
        f.vturn(1)
        f.draw(0, 516)
        self.assertEqual(f.byte(tvk.BASE + f.syms["vk_ents"]), 3, "Bass waited for")
        j = {s: r for r, s in f.snap_rows().items()}[1]
        f.edit(5, j, f32(0.77))
        f.draw(0, 516)
        self.assertEqual(f.values(1), INPUTS[:5] + [f32(0.77)] + INPUTS[6:], "the edit stays")
        self.assertEqual(f.values(2), BASS)

    def test_second_step_while_pending_refused_stubbed_body(self):
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.step(1)                                           # the Version knob's step (vk_step)
        calls = f.step(1)                                   # before any draw re-made the entry
        self.assertEqual(f.blocks[5], 516)
        self.assertIn("redraw", tvk.kinds(calls), "review 1b: the refusal draws the panel (the keep goes on there)")
        r = codes(f, 0x39)
        self.assertEqual([(x[2], x[3], x[5]) for x in r], [(6, 5, 572)])
        settle(f, 516)
        self.assertEqual(f.values(1), INPUTS)

    def test_browser_card_keeps_too_stubbed_body(self):
        f = FloorS(rows=[SNAP_MODEL], snaps={0: MODELS})
        calls = tvk.TestBrowserCard.run_assign(None, f, 1, 380)
        self.assertIn("old", tvk.kinds(calls), "not refused")
        self.assertEqual([x[3:] for x in codes(f, 0x3A)], [(0, 0, 0)], "the Model's snapshot values saved")


OTHER = [f32(x) for x in (0.31, 0.32, 0.33, 0.34, 0.35, 0.36, 0.37, 0.38)]


def other(row):
    """Another block's (7) snapshot row: a float parameter, slot 1 + row % 6."""
    return (0x13, 4, 7, 1 + row % 6)


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestOtherBlocks(unittest.TestCase):
    """v9.2 (review 2, HIGH): the records are compact lists; another block's snapshot entries sit before, between and
    after the NAM block's, and an index is not a row. These fail on v9.1 (993f957: entry j taken as row j's)."""

    def others(self, f, rows):
        return {j: [f.entry(k, j) for k in range(8)] for j in rows}

    def kept(self, f, orows, nam):
        """The step; the other block's entries byte for byte, COUNT as before, the NAM values on every snapshot."""
        before, n = self.others(f, orows), f.cnt()
        f.vturn(1)
        self.assertEqual(f.blocks[5], 516, "not refused")
        settle(f, 516)
        self.assertEqual(self.others(f, orows), before, "the other block's entries, all eight records")
        self.assertEqual(f.cnt(), n, "the count: the NAM rows removed and appended again")
        for slot, vals in nam.items():
            self.assertEqual(f.values(slot), vals, slot)
        self.assertEqual(codes(f, 0x37, 0x39), [])

    def test_other_rows_before_between_and_after_stubbed_body(self):
        rows = [other(0), SNAP_MODEL, other(2), SNAP_INPUT, other(4)]
        f = floor(rows, {0: OTHER, 1: MODELS, 2: OTHER, 3: INPUTS, 4: OTHER})
        self.kept(f, [0, 2, 4], {0: MODELS, 1: INPUTS})

    def test_list_order_not_row_order_stubbed_body(self):
        """The NAM entries first in the lists, the other block's after them (made before the NAM rows were)."""
        rows = [other(0), other(1), SNAP_MODEL, SNAP_INPUT]
        f = floor(rows, {0: OTHER, 1: OTHER, 2: MODELS, 3: INPUTS}, order=[2, 3, 0, 1])
        self.kept(f, [0, 1], {0: MODELS, 1: INPUTS})

    def test_a_row_removed_earlier_so_index_and_row_differ_stubbed_body(self):
        """Another block's row 0 removed before the step (its entry gone, the list shifted): Model's entry at index 0
        for row 1, Input's at 1 for row 2. v9.1 refused here (T 39 3)."""
        rows = [other(0), SNAP_MODEL, SNAP_INPUT, other(3)]
        f = floor(rows, {0: OTHER, 1: MODELS, 2: INPUTS, 3: OTHER})
        f.remove(0)
        self.assertEqual(f.draw(0, 380)[0], b"12", "the value text: the stock one")
        self.kept(f, [3], {0: MODELS, 1: INPUTS})

    def test_the_list_full_stubbed_body(self):
        """All 64 table rows snapshot rows, 62 the other block's: the lists at 64 entries; nothing past them touched."""
        rows = [SNAP_MODEL, SNAP_INPUT] + [other(j) for j in range(2, 64)]
        snaps = {0: MODELS, 1: INPUTS}
        snaps.update({j: OTHER for j in range(2, 64)})
        f = floor(rows, snaps, order=list(range(2, 64)) + [0, 1])
        self.assertEqual(f.cnt(), 64)
        tail = [bytes(f.recs()[ss.entry_addr(k, 63) - ss.REC0 + ss.ENT:ss.REC * k + ss.NAME_OFF]) for k in range(8)]
        self.kept(f, list(range(2, 64)), {0: MODELS, 1: INPUTS})
        self.assertEqual([bytes(f.recs()[ss.entry_addr(k, 63) - ss.REC0 + ss.ENT:ss.REC * k + ss.NAME_OFF])
                          for k in range(8)], tail, "past the list")

    def test_a_count_past_the_table_refuses_stubbed_body(self):
        """A COUNT byte past 64 (not the stock's): no entry is found, the step refused (T 39 3), nothing written."""
        f = floor([SNAP_INPUT], {0: INPUTS})
        f.set_cnt(65)
        recs = f.recs()
        self.assertEqual(f.draw(0, 380)[0], b"12", "the value text: the stock one")
        f.vturn(1)
        self.assertEqual(f.blocks[5], 380)
        self.assertEqual([x[2] for x in codes(f, 0x39)], [3])
        self.assertEqual(f.recs(), recs)


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestRefused(unittest.TestCase):
    def refused(self, rows, snaps, reason, now=1, setup=None):
        f = floor(rows, snaps, now=now)
        if setup:
            setup(f)
        self.assertEqual(f.draw(0, 380)[0], b"12", "the value text: the stock one")
        before = list(f.params[5])
        recs = f.recs()
        f.vturn(1)
        self.assertEqual(f.blocks[5], 380, "no type change")
        self.assertEqual(f.params[5], before)
        self.assertEqual(f.recs(), recs, "the records untouched")
        r = codes(f, 0x39)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][2], reason)
        settle(f, 380)
        self.assertEqual(f.assigned, [])
        return r[0]

    def test_model_outside_1_128_stubbed_body(self):
        for bad in (0, 129):
            self.refused([SNAP_MODEL], {0: MODELS[:4] + [bad] + MODELS[5:]}, 4)

    def test_record_not_as_its_row_stubbed_body(self):
        def bad(f):
            r = f.recs()
            r[ss.entry_addr(6, 1) - ss.REC0] = ss.DROPPED
            f.put(recs=r)
        self.refused([SNAP_MODEL, SNAP_INPUT], {0: MODELS, 1: INPUTS}, 3, setup=bad)

    def test_type_differs_between_records_stubbed_body(self):
        def bad(f):
            r = f.recs()
            r[ss.entry_addr(3, 0) - ss.REC0 + 1] = 3
            f.put(recs=r)
        self.refused([SNAP_MODEL], {0: MODELS}, 3, setup=bad)

    def test_keep_off_is_v8_stubbed_body(self):
        def off(f):
            f.u.mem_write(tvk.BASE + f.syms["vk_skeep"], b"\0")
        t = self.refused([SNAP_INPUT], {0: INPUTS}, 1, setup=off)
        self.assertEqual(t[3:6], (5, 1, 516), "block, slot, target as v8")

    def test_more_rows_than_room_stubbed_body(self):
        rows = [(1, 0, 5, s) for s in range(3, 8)] + [SNAP_MODEL, SNAP_INPUT, SNAP_BASS, (0x13, 4, 5, 6)]
        self.refused(rows, {5: MODELS, 6: INPUTS, 7: BASS, 8: BASS}, 2)

    def test_snapshot_byte_stubbed_body(self):
        def bad(f):
            f.u.mem_write(NOW, b"\x09")
        self.refused([SNAP_INPUT], {0: INPUTS}, 5, setup=bad)


from test_snapshot_store import DUMPS  # noqa: E402  (HX_SNAP_DUMPS)
RB = 0x2818DBE8


@unittest.skipUnless(tvk.HAVE and os.path.isfile(os.path.join(DUMPS, "rec-1.bin")),
                     "needs HX_FLOOR_HXF and recording F (HX_SNAP_DUMPS)")
class TestRecordingF(unittest.TestCase):
    def test_the_floors_own_bytes_stubbed_body(self):
        """Recording F's table and records (tab-1 / rec-1: Model 9 / 10 / 11, Input 6.0 / 2.2 / 3.3 on snapshots
        1 / 2 / 3, block 1, snapshot 1 playing) in the stand-in; the step A2 Lite -> Lite 16 through v9: every record's
        entries 0 and 1 end byte for byte as rec-1 had them (where the stock step left rec-2)."""
        tab = open(os.path.join(DUMPS, "tab-1.bin"), "rb").read()
        rec = open(os.path.join(DUMPS, "rec-1.bin"), "rb").read()[ss.REC0 - RB:ss.REC0 - RB + ss.SPAN]
        f = FloorS()
        f.put(tab, rec)
        f.u.mem_write(NOW, b"\0")
        f.set_cnt(2)                                        # (rec-1: Model and Input, the lists' two entries)
        f.panel()
        f.select(1, 0, 380)
        f.params[1][0] = (2, 9)
        f.params[1][1] = (3, 0x3F199999)
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[1], 516)
        settle(f, 516)
        got = f.recs()
        for k in range(ss.NSNAP):
            for j in (0, 1):
                o = ss.entry_addr(k, j) - ss.REC0
                self.assertEqual(got[o:o + ss.ENT], rec[o:o + ss.ENT], (k, j))
        self.assertEqual(got, rec, "and nothing else in the records")
        self.assertEqual(ss.snap_rows(f.tab(), 1), {0: 0, 1: 1})


from test_snapshot_store import DUMPS_G  # noqa: E402  (HX_SNAP_DUMPS_G)


@unittest.skipUnless(tvk.HAVE and os.path.isfile(os.path.join(DUMPS_G, "G4.bin")),
                     "needs HX_FLOOR_HXF and recording G (HX_SNAP_DUMPS_G)")
class TestRecordingG(unittest.TestCase):
    def test_the_units_lists_through_a_step_stubbed_body(self):
        """Recording G's G4 (the unit, 2026-12-21): NAM block 1's Model (row 0) and Input (row 2) at indexes 0 and 1,
        the drive's (block 2) Gain at row 1, index 2: index and row differ. Block 1 stepped A2 Lite -> Lite 16 through
        the module: the drive's entries byte for byte in all eight records, COUNT 3, block 1's values on every snapshot.
        (v9.1's index = row read refused it: record 0's index 2 holds row 1.)"""
        tab, recs, n, now = ss.load_dump(open(os.path.join(DUMPS_G, "G4.bin"), "rb").read())
        f = FloorS()
        f.put(tab, recs)
        f.set_cnt(n)
        f.u.mem_write(NOW, bytes([now]))
        f.panel()
        f.select(1, 0, 380)
        e = f.entries()
        for slot, row in ((0, 0), (1, 2)):
            f.params[1][slot] = (e[now][row][1], f.entry(now, row)[2] | f.entry(now, row)[3] << 8 |
                                 f.entry(now, row)[4] << 16 | f.entry(now, row)[5] << 24)
        want = {slot: [struct.unpack_from("<I", f.entry(k, row), 2)[0] for k in range(8)] for slot, row in ((0, 0), (1, 2))}
        drive = [f.entry(k, 1) for k in range(8)]
        f.draw(0, 380)
        f.vturn(1)
        self.assertEqual(f.blocks[1], 516)
        settle(f, 516)
        self.assertEqual([f.entry(k, 1) for k in range(8)], drive, "the drive's entries")
        self.assertEqual(f.cnt(), 3)
        for slot, vals in want.items():
            self.assertEqual(f.values(slot, block=1), vals, slot)
        self.assertEqual(codes(f, 0x37, 0x39), [])


def store(f, places):
    """The Lite store in the unit's RAM as vk_needs reads it, vk_sb written: `places` {n: the versions n has (bit 0
    A2 Lite, 1 Lite 16, 2 Lite 14, 3 A2 Full, 4 Pedal)}: the Full, else the lowest, as file n's kind and class in the name cache, the
    rest as version places in its entry's mask byte, as nc_names writes them; every other number EMPTY; all of them read (no dirty bit)."""
    import nam_store as NS
    u = f.u
    u.mem_write(f.base + f.syms["vk_sb"], struct.pack("<I", NS.SB))
    u.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC))
    u.mem_write(NS.SB + NS.SB_OFF["TREADY"], struct.pack("<I", 1))
    u.mem_write(NS.SB + NS.SB_OFF["IDLE_ST"], struct.pack("<I", NS.IDLE["MOUNTED"]))
    u.mem_write(NS.SB + NS.SB_OFF["DIRTY"], bytes(16))
    for n in range(1, NS.NCAP + 1):
        m = places.get(n, 0)
        word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["EMPTY"]
        if m & 8:
            m &= ~8
            word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED"]
        elif m == 16:
            m, word = 0, NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED"] | 2 << NS.TITLE_KIND_SHIFT
        elif m:
            c = (m & -m).bit_length() - 1
            word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED"] | 1 << NS.TITLE_KIND_SHIFT | c << NS.TITLE_CLASS_SHIFT
            m &= ~(1 << c)
        u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", word))
        u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, bytes([(m & 7) << 1 | m & 16]))


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestVersionsOffered(unittest.TestCase):
    """Step 2, the lead's rule (2026-12-21): the Version knob offers only versions every snapshot's amp of the block has
    (no per-snapshot Model: the amp now's), read from the store's RAM at knob time (vk_needs: the name cache's file n
    class and its entry's places mask); a version some amp lacks is skipped both ways; at the ends and with none left
    the turn does nothing; a browser card to such a version is refused (T 39 7)."""
    def plain(self, places, pid=380):
        f = tvk.Floor()
        f.panel()
        f.select(5, 0, pid)
        f.draw(0, pid)
        store(f, places)
        return f

    def test_the_store_answers_for_the_number(self):
        f = self.plain({9: 0b101})
        for n, m in ((9, 0b101), (10, 63)):
            self.assertEqual(f.call(f.base + f.syms["vk_needs"], n), m, n)
        store(f, {9: 0b110, 10: 0b111, 11: 0b1000, 12: 0b1101, 13: 0b10000, 14: 0b11001, 128: 0b010})
        self.assertEqual([f.call(f.base + f.syms["vk_needs"], n) for n in (9, 10, 11, 12, 13, 14, 128, 0, 129)],
                         [6, 7, 8, 13, 16, 25, 2, 63, 63], "0 and 129: no number")

    def test_skips_a_version_the_amp_lacks_both_ways_stubbed_body(self):
        f = self.plain({9: 0b101})                          # 9: A2 Lite and Lite 14, no Lite 16
        f.step(1)
        self.assertEqual(f.blocks[5], 572, "over Lite 16")
        self.assertNotIn("change", kinds(f.step(1)), "Lite 14 is the last: no wrap")
        f.step(-1)
        self.assertEqual(f.blocks[5], 380, "back over Lite 16")
        self.assertNotIn("change", kinds(f.step(-1)), "A2 Lite is the first: no wrap")

    def test_nothing_qualifies_the_turn_does_nothing_stubbed_body(self):
        f = self.plain({9: 0b001})
        before = list(f.params[5])
        self.assertEqual(kinds(f.step(1))[:1], ["get"])
        self.assertNotIn("change", kinds(f.calls))
        self.assertEqual((f.blocks[5], f.params[5]), (380, before))
        self.assertEqual(codes(f, 0x39), [], "no error")

    def test_the_store_words_checked(self):
        """Review 4: vk_needs reads file n only when its word is a capture of kind 1 (the Full's), 2 or 3 (a Pedal), named or
        without a name, of class 0..2 (class 3: none); without the tag, or before the store's
        boot init, it is not read (none: refused)."""
        import nam_store as NS
        f = self.plain({})
        T, S = NS.TITLE_TAG << 24, NS.TITLE_STATE
        words = {1: T | S["NAMED"] | 1 << 2 | 1 << 4, 2: T | S["NONAME"] | 1 << 2 | 2 << 4, 3: T | S["NAMED"],
                 4: T | S["NAMED"] | 2 << 2, 5: T | S["NAMED"] | 1 << 2 | 3 << 4, 6: T | S["EMPTY"] | 1 << 2 | 1 << 4,
                 7: 0x4D << 24 | S["NAMED"] | 1 << 2, 8: T | 4 | 1 << 2 | 1 << 4}
        for n, w in words.items():
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", w))
        got = [f.call(f.base + f.syms["vk_needs"], n) for n in sorted(words)]
        self.assertEqual(got, [0b010, 0b100, 0b1000, 0b10000, 0, 63, 0, 0])
        f.u.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC ^ 1))
        f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * 9, struct.pack("<I", T | S["EMPTY"]))
        self.assertEqual(f.call(f.base + f.syms["vk_needs"], 10), 0, "no store yet: not read")

    def unit_bytes(self, f):
        """The unit's store as read on 2026-12-21 (nam_afb's VMASK there), as the name cache of a build with PR 107 holds
        it: 100 -> 0x02 (place 1, A2 Lite), 101 and 102 -> 0x0e (places 1..3), named by their first version (TITLE_VER);
        no file-n capture: every other word EMPTY, mask 0."""
        import nam_store as NS
        store(f, {})
        word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED"] | 1 << NS.TITLE_KIND_SHIFT | NS.TITLE_VER
        for n, m in ((100, 0x02), (101, 0x0e), (102, 0x0e)):
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", word))
            f.u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1) + NS.TITLE_MASK, bytes([m]))

    def test_the_units_bytes(self):
        """A read of the unit: place 1 (mask bit 1) is A2 Lite and is read; 100 -> A2 Lite only, 101
        and 102 -> all three, 99 and 103 hold nothing (they refuse nothing)."""
        f = self.plain({})
        self.unit_bytes(f)
        got = [f.call(f.base + f.syms["vk_needs"], n) for n in (99, 100, 101, 102, 103)]
        self.assertEqual(got, [63, 0b001, 0b111, 0b111, 63])

    def test_the_units_bytes_100_and_102_offer_nothing_stubbed_body(self):
        """Snapshot 1 on 100 (A2 Lite only), snapshot 2 on 102 (all three): the knob offers nothing; with both on 101
        and 102 it steps to Lite 16."""
        for now in (0, 1):                                  # playing 100, then playing 102
            f = floor([SNAP_MODEL], {0: [100, 102] * 4}, now=now)
            self.unit_bytes(f)
            self.assertNotIn("change", kinds(f.step(1)), now)
            self.assertEqual(codes(f, 0x39), [], "no error")
        f = floor([SNAP_MODEL], {0: [101, 102] * 4}, now=0)
        self.unit_bytes(f)
        f.step(1)
        self.assertEqual(f.blocks[5], 516)

    def test_only_this_blocks_model_rows_count_stubbed_body(self):
        """Review 4: vk_svers takes this block's Model (slot 0) rows only: its Input row's values and another block's
        snapshot Model numbers do not cut the versions."""
        rows = [SNAP_INPUT, (0x13, 4, 6, 0)]
        f = floor(rows, {0: [12] * 8, 1: [12] * 8}, now=0)
        store(f, {9: 0b111, 12: 0b001})
        f.step(1)
        self.assertEqual(f.blocks[5], 516)

    def test_a_mount_going_on_stubbed_body(self):
        """Review 10: the dirty bits say who is read, not SB_TREADY (all numbers read)."""
        import nam_store as NS
        f = self.plain({9: 0b011})
        f.u.mem_write(NS.SB + NS.SB_OFF["TREADY"], bytes(4))
        f.u.mem_write(NS.SB + NS.SB_OFF["DIRTY"], b"\xff" * 16)
        self.assertNotIn("change", kinds(f.step(1)), "9 not read again yet")
        f.u.mem_write(NS.SB + NS.SB_OFF["DIRTY"] + 1, b"\xfe")  # 9's bit
        f.step(1)
        self.assertEqual(f.blocks[5], 516, "9 read, the others not yet")

    def test_every_snapshots_amp_is_considered_stubbed_body(self):
        models = [9, 10, 11, 9, 9, 9, 9, 12]
        f = floor([SNAP_MODEL], {0: models}, now=0)
        store(f, {9: 0b111, 10: 0b111, 11: 0b101, 12: 0b101})
        f.step(1)
        self.assertEqual(f.blocks[5], 572, "Lite 16 skipped: snapshots 3 and 8 lack it")
        settle(f, 572)
        self.assertEqual(f.values(0), models)
        f = floor([SNAP_MODEL], {0: models}, now=0)
        store(f, {9: 0b111, 10: 0b111, 11: 0b101, 12: 0b011})   # snapshot 8's amp lacks Lite 14 only
        self.assertNotIn("change", kinds(f.step(1)), "nothing every amp has")
        self.assertEqual(f.blocks[5], 380)

    def test_a_card_to_a_version_some_amp_lacks_is_refused_stubbed_body(self):
        f = self.plain({9: 0b101})
        before = list(f.params[5])
        f.card(1, change=False)                             # Lite 16
        self.assertEqual([(x[2], x[3]) for x in codes(f, 0x39)], [(7, 5)])
        self.assertNotIn("old", kinds(f.calls))
        self.assertEqual((f.blocks[5], f.params[5]), (380, before))
        f.card(2, change=False)                             # Lite 14: goes on
        self.assertIn("old", kinds(f.calls))


class TestLayout(unittest.TestCase):
    def test_layout(self):
        code, syms = vk.load()
        self.assertEqual(code[syms["vk_skeep"]], 1, "the keep on by default")
        self.assertLessEqual(syms["vk_svals"] + 8 * 8 * 4, syms["vk_frame"], "the values, then the padlock's part")
        self.assertLessEqual(len(code), vk.HOME_END - vk.HOME)


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestFull(unittest.TestCase):
    """A2 Full on the Version knob, before A2 Lite: offered where the number's own file is a Full."""
    ALL = (380, 516, 572, 383)

    def full(self, places, pid=383, rows=(), values=None, **kw):
        f = floor(list(rows), values or {}, versions=self.ALL, **kw)
        f.blocks[5] = pid
        store(f, places)
        return f

    def walk(self, f, *ways):
        out = []
        for w in ways:
            f.step(w)
            for _ in range(3):
                f.draw(0, f.blocks[5])
            out.append(f.blocks[5])
        return out

    def test_down_and_up_stubbed_body(self):
        f = self.full({9: 0b1111})
        before = list(f.params[5])
        self.assertEqual(self.walk(f, 1, 1, 1, 1), [380, 516, 572, 572], "Full, A2 Lite, Lite 16, Lite 14, the end")
        self.assertEqual(self.walk(f, -1, -1, -1, -1), [516, 380, 383, 383], "and back, the Full first")
        self.assertEqual(f.params[5], before, "the number and every knob as they were")

    def test_only_versions_the_number_has_stubbed_body(self):
        self.assertEqual(self.walk(self.full({9: 0b1010}), 1, 1, -1, -1), [516, 516, 383, 383], "a Full and a Lite 16")
        self.assertEqual(self.walk(self.full({9: 0b1000}), 1, -1), [383, 383], "only a Full")
        self.assertEqual(self.walk(self.full({9: 0b0111}, pid=380), -1), [380], "no Full: A2 Lite is the first")

    def test_no_full_in_the_image_stubbed_body(self):
        f = floor([], {})
        store(f, {9: 0b1111})
        self.assertEqual(self.walk(f, -1), [380])

    def test_a_refused_full_stays_and_says_so_stubbed_body(self):
        """Path 2 in use (or no DSP): the stock's check refuses the type change; the block stays, the notice says why."""
        f = self.full({9: 0b1111}, pid=380)
        before = list(f.params[5])
        f.refuse = True
        calls = f.step(-1)
        self.assertEqual((f.blocks[5], f.params[5]), (380, before))
        shown = [c for c in calls if c[0] == "msgshow"]
        self.assertEqual(len(shown), 1)
        at = f.base + f.syms["vk_nt"]
        self.assertEqual(bytes(f.u.mem_read(at, 64)).split(b"\0")[0], b"Not enough DSP for A2 Full")

    def test_a_snapshot_without_a_full_stubbed_body(self):
        """Snapshot 3 plays a number that has no Full: not offered, and named."""
        f = self.full({9: 0b1111, 11: 0b0111}, pid=380, rows=[SNAP_MODEL], values={0: [9, 9, 11, 9, 9, 9, 9, 9]}, now=0)
        f.step(-1)
        self.assertEqual(f.blocks[5], 380)
        at = f.base + f.syms["vk_nt"]
        self.assertEqual(bytes(f.u.mem_read(at, 64)).split(b"\0")[0], b"Snapshot 3 has no A2 Full")

    def test_the_cards_from_and_to_a_full_are_the_stocks(self):
        for idx, pid in ((3, 380), (0, 383), (1, 383)):
            f = self.full({9: 0b0111}, pid=pid)
            self.assertEqual(kinds(f.card(idx, change=False)), ["old"], (idx, pid))


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestPedal(TestFull):
    """Pedal on the Version knob, after Lite 14: offered only where the block's number has a Pedal (the Full's tests run
    with it in the folder too)."""
    ALL = TestFull.ALL + (768,)

    def notice(self, f):
        return bytes(f.u.mem_read(f.base + f.syms["vk_nt"], 64)).split(b"\0")[0]

    def test_it_is_the_last_stubbed_body(self):
        f = self.full({9: 0b11111})
        before = list(f.params[5])
        self.assertEqual(self.walk(f, 1, 1, 1, 1, 1), [380, 516, 572, 768, 768])
        self.assertEqual(self.walk(f, -1, -1, -1, -1, -1), [572, 516, 380, 383, 383])
        self.assertEqual(f.params[5], before, "the number and every knob as they were")

    def test_only_with_a_pedal_stubbed_body(self):
        self.assertEqual(self.walk(self.full({9: 0b11001}), 1, 1, 1, -1, -1), [380, 768, 768, 380, 383], "as file 8 on a Floor")
        self.assertEqual(self.walk(self.full({9: 0b00001}, pid=380), 1), [380], "an A2 Lite alone")
        self.assertEqual(self.walk(self.full({9: 0b10000}, pid=768), 1, -1), [768, 768], "a Pedal alone")

    def test_an_empty_number_has_none_stubbed_body(self):
        self.assertEqual(self.walk(self.full({}, pid=572), 1), [572])
        f = self.full({}, pid=768)
        self.assertEqual(self.walk(f, -1), [572], "away from it goes as ever")

    def test_a_snapshot_without_a_pedal_stubbed_body(self):
        f = self.full({9: 0b10100, 11: 0b00100}, pid=572, rows=[SNAP_MODEL], values={0: [9, 9, 11, 9, 9, 9, 9, 9]}, now=0)
        f.step(1)
        self.assertEqual((f.blocks[5], self.notice(f)), (572, b"Snapshot 3 has no Pedal"))

    def test_a_snapshot_on_an_empty_number_refuses_nothing_stubbed_body(self):
        f = self.full({9: 0b10001}, pid=380, rows=[SNAP_MODEL], values={0: [9, 9, 11, 9, 9, 9, 9, 9]}, now=0)
        f.step(1)
        self.assertEqual(f.blocks[5], 768)

    def test_no_room_says_so_stubbed_body(self):
        f = self.full({9: 0b10001}, pid=380)
        f.refuse = True
        f.step(1)
        self.assertEqual((f.blocks[5], self.notice(f)), (380, b"Not enough DSP for Pedal"))

    def test_the_cards_from_and_to_a_pedal_are_the_stocks(self):
        for idx, pid in ((4, 380), (0, 768), (1, 768)):
            f = self.full({9: 0b10111}, pid=pid)
            self.assertEqual(kinds(f.card(idx, change=False)), ["old"], (idx, pid))


if __name__ == "__main__":
    unittest.main()
