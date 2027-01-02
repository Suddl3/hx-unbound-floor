"""Auto on a NAM block: a plain turn of the Model knob goes through every capture that can play, whatever its type
(version_knob.s vk_adj), in unicorn.

TestRows: the module over the stock's program with test_version_knob_v9's stand-ins (the controller table, the snapshot
records, the type change): what happens to the block's rows and records, and when nothing of Auto runs. TestImage: a built
image with the stock's own model core, its own marks in the preset and its own DSP rules: where the knob goes. What neither
shows is the sound, and the real controller table under the real core together.

    HX_FLOOR_HXF=stock.hxf [AMPLIST_BROWSE_HXF=image.hxf] python -m pytest test_auto_knob.py
"""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "auto")]
import nam_store as NS  # noqa: E402
import settings  # noqa: E402
import test_version_knob as tvk  # noqa: E402
import test_version_knob_v7 as v7  # noqa: E402
import test_version_knob_v9 as v9  # noqa: E402
import version_knob as VK  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_SP)

LITE, L16, L14, FULL, PEDAL, ENGINE = 380, 516, 572, 383, 768, 517
COUNT, SNAP_EDITS, BYPASS_GET = 0x282C61D4, 0x284E8C20, 0x2813A7EC
A2_FULL, A2_LITE, LITE_16, LITE_14 = range(4)               # Auto NAM / Largest
# number: (kind, the places of its versions): the owner's captures. 1 A2 Lite and Lite 14; 2, 3, 6 a Full alone; 4, 7 an A2
# Lite; 5 a Pedal; 8 a Full, an A2 Lite, a Pedal; 9 a Full, an A2 Lite
STORE = {1: (1, 1 << 3), 2: (0, 0), 3: (0, 0), 4: (1, 0), 5: (2, 0), 6: (0, 0), 7: (1, 0), 8: (0, 0x12), 9: (0, 0x02)}
IMAGE = os.environ.get("AMPLIST_BROWSE_HXF") or ""
tvk.PID_OF_SYM.update({p: p for p in VK.PIDS})              # (the key by the model itself)


def largest_word(v):
    p = settings.registry(VK.AUTO_MAX.key)
    return settings.PACK_WORD | (v ^ VK.AUTO_MAX.default) << p.lsb


def largest_at():
    return settings.RECORDS + settings.RECORD * settings.registry(VK.AUTO_MAX.key).word + settings.VALUE


def entry(c):
    """A name cache entry."""
    kind, places = c or (0, 0)
    word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED" if c else "EMPTY"] | kind << 2
    return struct.pack("<I", word) + (b"Cap" if c else b"").ljust(59, b"\0") + bytes([places])


EDITOR_NOTICE = 0x280EA058                                  # (code, its record): a notice for the editor service alone
SWITCH_TOLD = (0xC10E, 3, 0)                                # a footswitch's look changed: the first one's


def told(u):
    """A call of EDITOR_NOTICE: its code, the record's first byte and the switch."""
    b = u.mem_read(u.reg_read(UC_ARM_REG_R1), 0x40)         # (the stock copies as much)
    return u.reg_read(UC_ARM_REG_R0), b[0], b[4]


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class FloorA(v9.FloorS):
    """FloorS, the store in its RAM and the marks' functions as stand-ins; block 5 selected, its Model unlocked."""
    MARKS = (0x20004001, 0x20004101, 0x20004201)

    def __init__(self, rows=(), snaps=None, now=1, links=True, store=STORE, largest=A2_LITE, **kw):
        kw.setdefault("lock", 1)
        kw.setdefault("versions", VK.PIDS)
        super().__init__(rows=rows, snaps=snaps, now=now, **kw)
        self.marks, self.marked, self.bypassed, self.adjusts, self.full_at = {}, [], 0, [], set()
        u = self.u
        self.told, self.told_sp, self.mark_answer = [], [], 1
        u.hook_add(UC_HOOK_CODE, self._told, begin=EDITOR_NOTICE, end=EDITOR_NOTICE)
        for k, at in enumerate(self.MARKS):
            u.hook_add(UC_HOOK_CODE, self._mark, begin=at & ~1, end=at & ~1)
        u.hook_add(UC_HOOK_CODE, self._bypass, begin=BYPASS_GET, end=BYPASS_GET)
        if links:
            u.mem_write(self.base + self.syms["vk_mget"], struct.pack("<3I", *self.MARKS))
        u.mem_write(self.base + self.syms["vk_sb"], struct.pack("<I", NS.SB))
        u.mem_write(NS.SB, struct.pack("<I", NS.FN6C_MAGIC))
        u.mem_write(SNAP_EDITS, bytes(4))
        u.mem_write(COUNT, bytes(4))
        u.mem_write(largest_at(), struct.pack("<I", largest_word(largest)))
        self.store = store
        for n in range(1, 129):
            u.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), entry(store.get(n)))

    def _out(self, r):
        self.u.reg_write(UC_ARM_REG_R0, r)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def _mark(self, u, at, size, _):
        k, b, pid, on = self.MARKS.index(at | 1), *(u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        self.unaligned |= u.reg_read(UC_ARM_REG_SP) % 8 != 0
        if k == 0:
            return self._out(int(self.marks.get(b) == pid))
        self.marked.append((b, pid) if k == 1 else (b,))
        if self.mark_answer == 1:
            self.marks[b] = pid if k == 1 and on else None
        self._out(self.mark_answer)

    def _told(self, u, *_):
        """-> (the notice, the version the block is on Auto as just then)"""
        self.unaligned |= u.reg_read(UC_ARM_REG_SP) % 8 != 0
        self.told.append((told(u), self.marks.get(5)))
        self.told_sp.append(u.reg_read(UC_ARM_REG_SP))
        self._out(0)

    def _bypass(self, u, *_):
        self.unaligned |= u.reg_read(UC_ARM_REG_SP) % 8 != 0
        u.mem_write(u.reg_read(UC_ARM_REG_R2), bytes([self.bypassed]))
        self._out(0)

    def _stub(self, u, addr, size, _):
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if addr == VK.ADJUST and r[3]:
            d = r[3] - (r[3] >> 31 << 32)
            self.adjusts.append((d, u.mem_read(u.reg_read(UC_ARM_REG_SP), 1)[0]))
            if not self.adjusts[-1][1]:                     # a number set, not a knob's counts
                self.params[r[1]][0] = (2, self.params[r[1]][0][1] + d)
        refuse = self.refuse
        if addr == 0x28148A8C:
            key = bytes(u.mem_read(r[2], 9))
            self.refuse = refuse or tvk.PID_OF_SYM[key[1] | key[2] << 8] in self.full_at
        super()._stub(u, addr, size, _)
        self.refuse = refuse

    def on(self, number, pid=LITE, auto=True):
        self.panel()
        self.select(5, 0, pid)
        self.params[5][0] = (2, number)
        self.draw(0, pid)
        self.short_press()
        assert self.state() == "unlocked"
        self.marks[5] = pid if auto else None
        return self

    def now_on(self):
        return self.blocks[5], self.params[5][0][1]

    def step(self, delta=4, draws=3):
        self.unaligned = False                              # (a draw here starts from the test's own stack)
        self.turn(0, delta)
        assert not self.unaligned, "the stack at the turn's stock calls"
        for _ in range(draws):
            self.draw(0, self.blocks[5])
        return self.now_on()

    def links(self):
        """The block's rows without their place in the table and its list, in order of their controller and parameter."""
        out = []
        for r in self.rows():
            r = bytearray(r)
            r[:0x10], r[0x44] = bytes(0x10), 0              # (its place, its list node)
            out.append(bytes(r))
        return sorted(out, key=lambda r: (r[0x10], r[0x34]))

    def records(self, slot):
        """The 8 snapshots' values of the block's parameter."""
        row, = [r[0x44] for r in self.rows() if r[0x10] == 0x13 and struct.unpack_from("<2I", r, 0x2C)[0] == 5 and r[0x34] == slot]
        return [struct.unpack_from("<I", bytes(self.entry(k, row)), 2)[0] if isinstance(self.entry(k, row), (bytes, bytearray))
                else self.entry(k, row)[2] for k in range(8)]

    def count(self):
        return struct.unpack("<i", self.u.mem_read(COUNT, 4))[0]


EXP, SWITCH = v7.EXP_BASS, (8, 0, 5, 3, v7.F012, v7.F084)   # EXP 1 on Bass; a footswitch on Mid


@unittest.skipUnless(tvk.HAVE, "needs HX_FLOOR_HXF (the stock 3.80.0 .hxf)")
class TestRows(unittest.TestCase):
    def test_a_controllers_two_ends_have_to_be_in_the_version(self):
        """The Model on a controller from 4 to 7, both A2 Lites only: one step up from 4 is 7, not 5, a Pedal."""
        for c in (1, 2, 3, 4, 5, 6, 17, 18):
            with self.subTest(c):
                f = FloorA([(c, 0, 5, 0, 4, 7)], largest=A2_FULL)
                row = bytearray(f.rows()[0])
                row[0x18] = row[0x20] = 2                       # its ends are numbers (int), as the Floor's are
                f.u.mem_write(v7.ROWS, bytes(row))
                self.assertEqual(f.on(4).step(), (LITE, 7))
                self.assertEqual(len(f.rows()), 1)

    def test_every_link_is_the_same_after_a_type_change(self):
        f = FloorA([EXP, SWITCH, (0x13, 4, 5, 1)], {2: v9.INPUTS}).on(4)
        links, records = f.links(), f.records(1)
        knobs = list(f.params[5])
        self.assertEqual(f.step(), (PEDAL, 5))
        self.assertEqual(f.links(), links)
        self.assertEqual(f.records(1), records)
        self.assertEqual(f.params[5][1:], knobs[1:])
        self.assertEqual(f.marks[5], PEDAL)
        self.assertEqual(f.step(), (LITE, 7))
        self.assertEqual((f.links(), f.records(1)), (links, records))

    def test_the_model_per_snapshot(self):
        """Only the snapshot playing gets the new number (Snapshot Edits on Recall), as with a turn."""
        for discard in (0, 1):
            f = FloorA([(0x13, 4, 5, 0)], {0: [8, 8, 8, 8, 8, 8, 8, 8]}, store={**STORE, 9: (2, 0)}).on(8)
            f.u.mem_write(SNAP_EDITS, struct.pack("<I", discard))
            self.assertEqual(f.step(), (PEDAL, 9))
            want = [8] * 8
            if not discard:
                want[1] = 9
            self.assertEqual(f.records(0), want)

    def test_a_snapshot_without_the_version(self):
        """Snapshot 3 plays number 4, an A2 Lite alone: no Pedal and no Full for this block."""
        f = FloorA([(0x13, 4, 5, 0)], {0: [4, 4, 4, 4, 4, 4, 4, 4]}, largest=A2_FULL).on(4)
        self.assertEqual([f.step() for _ in range(3)], [(LITE, 7), (LITE, 8), (LITE, 9)])
        self.assertEqual(f.step(), (LITE, 9))
        self.assertEqual(f.links()[0][0x10], 0x13)

    def test_a_pedals_ends_count_too(self):
        row = (1, 0, 5, 0, 4, 7)                            # EXP 1 on the Model, from number 4 to 7
        f = FloorA([row], largest=A2_FULL)
        r = bytearray(f.rows()[0])
        r[0x18] = r[0x20] = 2
        f.u.mem_write(v7.ROWS, bytes(r))
        self.assertEqual(f.on(4).step(), (LITE, 7))

    def test_what_the_firmware_refuses_is_asked_once_a_turn(self):
        f = FloorA(largest=A2_FULL)
        f.full_at = {FULL, PEDAL}
        f.on(4)
        self.assertEqual(f.step(), (LITE, 7))
        self.assertEqual([c for c in f.marked], [], "the same type: the mark as it is")
        self.assertEqual(f.adjusts, [(3, 0)])
        self.assertEqual(f.marks[5], LITE)

    def test_nothing_that_way_stays(self):
        f = FloorA().on(9)
        self.assertEqual(f.step(), (LITE, 9))
        self.assertEqual((f.adjusts, f.count()), ([], 0))
        f = FloorA(store={1: (0, 0), 4: (1, 0)}).on(4)
        self.assertEqual(f.step(-4), (LITE, 4))

    def test_the_counts_are_the_stocks(self):
        f = FloorA().on(4)
        for d in (1, 1, 1):
            self.assertEqual(f.step(d), (LITE, 4))
        self.assertEqual(f.adjusts, [(1, 1)] * 3, "no whole number: the stock's call, which gathers them")
        f.u.mem_write(COUNT, struct.pack("<i", 3))
        self.assertEqual(f.step(3), (PEDAL, 5))
        self.assertEqual(f.count(), 2)
        f.u.mem_write(COUNT, struct.pack("<i", -1))
        self.assertEqual(f.step(-4), (LITE, 4))
        self.assertEqual(f.count(), -1)

    def test_fast_turns(self):
        """Over several numbers: from where the turn lands on that way, else back to the last one jumped over."""
        self.assertEqual(FloorA().on(1).step(12), (LITE, 4))
        self.assertEqual(FloorA().on(1).step(16), (PEDAL, 5))
        self.assertEqual(FloorA().on(4).step(400), (LITE, 9))
        self.assertEqual(FloorA().on(9).step(-400), (LITE, 1))
        self.assertEqual(FloorA(store={4: (1, 0), 5: (2, 0)}).on(4).step(40), (PEDAL, 5))

    def test_a_turn_while_a_change_is_pending(self):
        """Dropped with its counts; once the draws have finished the change the next one goes on. The links stay."""
        f = FloorA([EXP, SWITCH], drop=True).on(4)
        links = f.links()
        f.later = True                                      # the type change lands later
        self.assertEqual(f.step(draws=0), (LITE, 4))       # (number 5 has no A2 Lite)
        f.u.mem_write(COUNT, struct.pack("<i", 2))
        changes = f.marked[:]
        for d in (4, -4, 40):
            f.now += 100
            self.assertEqual(f.step(d, draws=0), (LITE, 4))
            self.assertEqual(f.count(), 0)
        self.assertEqual(f.marked, changes)
        f.later = False
        f.finish()
        for _ in range(4):
            f.draw(0, PEDAL)
        self.assertEqual((f.now_on(), f.links()), ((PEDAL, 5), links))
        self.assertEqual(f.step(), (LITE, 7))

    def test_a_change_that_never_lands(self):
        """The block keeps its type and its number, not the new type's number. Its mark is the new type's: off Auto, the
        knob is the stock's again once the keep gives up."""
        f = FloorA([EXP, SWITCH], drop=True).on(4)
        links = f.links()
        f.later = True
        f.step(draws=0)
        for _ in range(40):
            f.now += 100
            f.draw(0, LITE)
            self.assertEqual(f.now_on(), (LITE, 4))
        self.assertEqual(f.links(), links)
        f.later, f.queued = False, None
        f.step()
        self.assertEqual((f.blocks[5], f.adjusts), (LITE, [(4, 1)]))

    def test_the_lock_stays_open_over_a_type_change(self):
        f = FloorA()
        f.real_reselect = True
        f.on(4)
        self.assertEqual([f.step() for _ in range(4)], [(PEDAL, 5), (LITE, 7), (LITE, 8), (LITE, 9)])
        self.assertEqual(f.state(), "unlocked")

    def test_a_held_knob_is_the_stocks(self):
        """Press-and-turn, and the plain turns that follow it before the release."""
        for arm, turns in ((1, 0), (0, 3)):
            f = FloorA().on(4)
            f.u.mem_write(tvk.PANEL + 0x80, bytes([arm]))
            f.u.mem_write(tvk.PANEL + 0x88, bytes([turns]))
            f.call(VK.TURN, tvk.PANEL, 0, 4, arm)
            self.assertEqual((f.now_on(), f.adjusts), ((LITE, 4), [(4, 1)]))

    def test_press_and_turn_from_the_knobs_messages(self):
        """Press, six detents, release: no type change. The firmware has given the Model to the snapshots by it, all eight
        at 4: the next plain turn goes only to a type that plays 4 too."""
        for four, want in (((1, 0), (LITE, 7)), ((1, 0x10), (PEDAL, 5))):
            with self.subTest(four=four):
                f = FloorA(store={**STORE, 4: four}).on(4)
                f.press()
                for _ in range(6):
                    self.assertEqual(f.step(), (LITE, 4))
                f.release()
                self.assertEqual(f.marked, [])
                self.assertEqual({c[1] for c in f.adjusts}, {1})
                self.assertEqual(f.records(0), [4] * 8)
                self.assertEqual(f.step(), want)

    def test_without_auto_the_call_goes_on_as_it_came(self):
        for kw, auto in ((dict(links=False), True), ({}, False)):
            f = FloorA(**kw).on(4, auto=auto)
            f.u.mem_write(COUNT, struct.pack("<i", 2))
            self.assertEqual(f.step(9), (LITE, 4))
            self.assertEqual((f.adjusts, f.count(), f.marked), ([(9, 1)], 2, []))
            self.assertEqual([c[0] for c in f.calls if c[0] in ("change", "get")], [])

    def test_a_version_by_hand_ends_auto(self):
        f = FloorA().on(8)
        f.call(f.base + f.syms["vk_step"], 1)
        self.assertEqual((f.blocks[5], f.marked, f.marks[5]), (FULL, [(5,)], None))
        f = FloorA(store={8: (2, 0)}, largest=A2_FULL).on(8, PEDAL)
        f.refuse = True
        f.call(f.base + f.syms["vk_step"], -1)
        self.assertEqual((f.blocks[5], f.marks[5]), (PEDAL, PEDAL), "still on Auto")


_IMAGE = None


def image():
    """The image's Floor (test_nam_number's), once; this file's store. The panel's redraw needs the card's pictures, which
    this rig has not: it is noted, and what knob 1's draw does for a type change (vk_late, vk_erun) is run after it."""
    global _IMAGE
    if _IMAGE is None:
        import test_nam_number as N
        f = _IMAGE = N.Floor()
        f.redraws = 0

        def redraw(u, *_):
            f.redraws += 1
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        f.mu.hook_add(UC_HOOK_CODE, redraw, begin=VK.REDRAW, end=VK.REDRAW)
    for k in ("vk_pend", "vk_ents", "vk_lockb", "vk_busy"):  # (a test that failed inside a change)
        _IMAGE.mu.mem_write(_IMAGE.knob + _IMAGE.knob_syms[k], bytes(1))
    _IMAGE.redraws = 0
    _IMAGE.store({n: STORE.get(n) for n in range(1, 129)})
    _IMAGE.clear()
    return _IMAGE


@unittest.skipUnless(tvk.HAVE and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestImage(unittest.TestCase):
    def setUp(self):
        import test_browse_picker as T
        import test_nam_number as N
        self.T, self.N, self.f = T, N, image()
        self.rig, self.at = self.f.rig, {k: self.f.knob + v for k, v in self.f.knob_syms.items()}
        self.links = self.f.read(self.at["vk_mget"], 12)
        self.mget, self.mset, self.mclr = struct.unpack("<3I", self.links)
        self.addCleanup(self.f.mu.mem_write, self.at["vk_mget"], self.links)
        self.addCleanup(self.rig.put, SNAP_EDITS, self.word(SNAP_EDITS))

    def word(self, a):
        return struct.unpack("<I", self.f.read(a, 4))[0]

    def start(self, pid, number, largest=A2_LITE, auto=True, beside=False):
        """Block 1 selected, its Model unlocked, the panel on its first page."""
        f, rig = self.f, self.rig
        rig.put(largest_at(), largest_word(largest))
        if beside:
            self.assertEqual(f.place(LITE, 21), 0)
        self.assertEqual(f.place(pid, 1, [number] + self.N.KNOBS[1:]), 0)
        for b in range(1, 9):
            rig.quiet(self.mclr & ~1, b)
        rig.quiet(0x281043EC, 1, 0)
        rig.flush()
        sel = f.read(VK.SEL_WORD, 8)
        f.mu.mem_write(self.at["vk_bound"], bytes([1, 0, sel[4]]))
        f.mu.mem_write(self.at["vk_selw"], sel[:4])
        f.mu.mem_write(VK.PANEL, b"\x01")
        f.mu.mem_write(VK.PANEL + 0x60, bytes(3))
        f.mu.mem_write(VK.PANEL + 0x80, bytes(0x14))
        rig.put(COUNT, 0)
        if auto:
            self.assertEqual(rig.quiet(self.mset & ~1, 1, pid, 1), 1)
        self.assertEqual(self.auto(), auto)

    def draw(self):
        while self.f.redraws:
            self.f.redraws -= 1
            self.rig.quiet(self.at["vk_late"])
            self.rig.quiet(self.at["vk_erun"])
            self.rig.flush()

    def auto(self):
        return bool(self.rig.quiet(self.mget & ~1, 1, self.f.blocks()[1]))

    def turn(self, delta=4, draw=True):
        """From the knob's message on -> (the block's type, its number)."""
        self.f.mu.mem_write(self.T.SCRATCH + 0x100, struct.pack("<BBHi", 2, 0, 0, delta))
        self.assertEqual(self.rig.quiet(self.T.PANEL_KNOB, self.T.SCRATCH + 0x100, VK.PANEL) >> 31, 0)
        self.rig.flush()
        self.assertEqual(self.word(self.at["vk_num"]), 0)
        if draw:
            self.draw()
        v = self.f.values()
        self.assertEqual(v[1:], self.N.KNOBS[1:])
        return self.f.blocks()[1], v[0]

    def test_the_links_are_this_images_marks(self):
        import metro_prebuilt
        import metronome
        hook = self.word(metronome.PRESET_SITES[0][0] + 4)
        found = [s for s in (metro_prebuilt.module(*p)[1] for p in metro_prebuilt.PLACES) if s["mp_tail_a"] | 1 == hook]
        self.assertTrue(found)
        for s in found:
            self.assertEqual((self.mget, self.mset, self.mclr), tuple(s[n] | 1 for n in metronome.MARK_FUNCTIONS[:3]))
        import amp_list as AL
        self.assertEqual(self.word(self.f.data + AL.D["MCLR"]), self.mclr)

    def test_up_and_down_from_4_up_to_an_a2_lite(self):
        self.start(LITE, 4)
        way = [(PEDAL, 5), (LITE, 7), (LITE, 8), (LITE, 9)]
        for want in way + way[-1:]:
            self.assertEqual(self.turn(), want)
            self.assertEqual((self.auto(), self.f.blocks()), (True, {1: want[0]}))
        for want in way[-2::-1] + [(LITE, 4), (LITE, 1), (LITE, 1)]:
            self.assertEqual(self.turn(-4), want)
            self.assertTrue(self.auto())
        self.assertEqual(self.f.handed_over(), [0, 0])

    def test_up_to_a_full(self):
        """Every number; the Full's engine block comes and goes."""
        self.start(LITE, 1, A2_FULL)
        for want in [(FULL, 2), (FULL, 3), (LITE, 4), (PEDAL, 5), (FULL, 6), (LITE, 7), (FULL, 8), (FULL, 9), (FULL, 9)]:
            self.assertEqual(self.turn(), want)
            self.assertEqual(self.f.blocks(), {1: FULL, 21: ENGINE} if want[0] == FULL else {1: want[0]})
            self.assertTrue(self.auto())
        for n, v in ((8, FULL), (7, LITE), (6, FULL), (5, PEDAL), (4, LITE), (3, FULL), (2, FULL), (1, LITE)):
            self.assertEqual(self.turn(-4), (v, n))

    def test_path_2_taken(self):
        """No room for a Full: 1 up lands on 4, and 8 and 9 play as A2 Lites."""
        self.start(LITE, 1, A2_FULL, beside=True)
        self.assertEqual([self.turn() for _ in range(5)], [(LITE, 4), (PEDAL, 5), (LITE, 7), (LITE, 8), (LITE, 9)])
        self.assertEqual(self.f.blocks(), {1: LITE, 21: LITE})

    def test_up_to_a_lite_14(self):
        self.start(PEDAL, 5, LITE_14)
        self.assertEqual([self.turn(), self.turn(), self.turn(-4), self.turn(-4)], [(PEDAL, 8), (PEDAL, 8), (PEDAL, 5), (L14, 1)])

    def test_fast(self):
        """Many counts in one message, up and down."""
        self.start(LITE, 1, A2_FULL)
        seen = [self.turn(d) for d in (12, 9, 7, 40, -13, -3, -60, 31, -1, -1, -2)]
        for pid, n in seen:
            self.assertIn(n, STORE)
            kind, places = STORE[n]
            self.assertTrue({FULL: kind == 0, PEDAL: kind == 2 or places & 16, LITE: kind == 1 or places & 2}[pid])
        self.assertEqual(seen[3], (FULL, 9))
        self.assertTrue(self.auto())

    def test_messages_with_no_draw_between(self):
        """Each message goes on from where the last one came to, and the draw after them all leaves the last number."""
        self.start(LITE, 4)
        self.assertEqual([self.turn(draw=False) for _ in range(4)], [(PEDAL, 5), (LITE, 7), (LITE, 8), (LITE, 9)])
        self.draw()
        self.assertEqual((self.f.blocks(), self.f.values()[0], self.auto()), ({1: LITE}, 9, True))

    def test_a_message_while_a_change_is_pending(self):
        """A keep whose type does not show yet (its record as vk_keep leaves it): the message and its counts are dropped."""
        self.start(LITE, 4)
        self.assertEqual(self.rig.quiet(self.mset & ~1, 1, PEDAL, 1), 1)
        self.rig.put(COUNT, 3)
        self.f.mu.mem_write(self.at["vk_pend"], struct.pack("<4B2I", 1, 0, 0, 0, 1, PEDAL))
        self.rig.put(self.at["vk_tgt"], PEDAL)
        for d in (4, -4, 40):
            self.assertEqual(self.turn(d, draw=False), (LITE, 4))
            self.assertEqual(self.word(COUNT), 0)
        self.f.mu.mem_write(self.at["vk_pend"], bytes(12))

    def test_a_version_by_hand_and_back_is_not_auto(self):
        self.f.store({9: (0, 0x1E)})
        self.start(L16, 9, LITE_16, auto=False)
        step = self.at["vk_step"]
        self.rig.quiet(step, 0xFFFFFFFF)
        self.rig.flush()
        self.draw()
        self.assertEqual((self.f.blocks(), self.auto()), ({1: LITE}, False))
        self.rig.quiet(step, 1)
        self.rig.flush()
        self.draw()
        self.assertEqual((self.f.blocks(), self.auto()), ({1: L16}, False))

    def test_a_pick_stays_on_auto(self):
        """The NAM list's pick for a block on Auto: on Auto as what it became (test_auto_list.py has the rest)."""
        self.start(PEDAL, 5)
        self.assertEqual(self.f.pick(4), 0)
        self.assertEqual(self.f.blocks(), {1: LITE})
        self.assertEqual([p for p in VK.PIDS if self.rig.quiet(self.mget & ~1, 1, p)], [LITE])

    def test_bypassed_stays_bypassed(self):
        """Byte 15 of the block's record: 1 on, 0 bypassed."""
        for off in (1, 0):
            for auto in (True, False):
                f = image()
                f.store({9: (0, 0x1E)})
                self.start(LITE, 4)
                self.assertEqual(self.rig.quiet(self.T.BYPASS, 0, 1, off), 0)
                self.rig.flush()
                self.assertEqual(f.record(1)[15], 1 - off)
                if auto:
                    self.assertEqual(self.turn(), (PEDAL, 5))
                    self.assertEqual(f.record(1)[15], 1 - off)
                    self.assertEqual(self.turn(), (LITE, 7))
                else:
                    self.f.store({4: (0, 0x1E)})
                    self.assertEqual((f.version(L16), f.record(1)[15]), (0, 1 - off))
                    self.assertEqual((f.version(FULL), f.record(1)[15]), (0, 1 - off))
                    self.assertEqual(f.version(PEDAL), 0)
                self.assertEqual(f.record(1)[15], 1 - off)

    def test_without_the_mark_or_the_marks(self):
        """The turns of a block that is not on Auto, and of any in a build without the marks (the words 0), against the
        stock's own call put back in its place: number, counts, messages to the DSP."""
        def run(links, call):
            out, sent = [], []
            self.f.mu.mem_write(self.at["vk_mget"], links)
            self.f.mu.mem_write(VK.TURN_ADJ, call)
            self.f.mu.ctl_flush_tb()                        # (unicorn keeps what it translated)
            hook = self.f.mu.hook_add(UC_HOOK_CODE, lambda u, *_: sent.append(bytes(
                u.mem_read(u.reg_read(UC_ARM_REG_R1), min(u.reg_read(UC_ARM_REG_R2), 4096)))), begin=self.T.SENT, end=self.T.SENT)
            for d in (1, 1, 1, 1, 4, 9, 40, -3, -4, -30, 2):
                out.append((self.turn(d), self.word(COUNT)))
            self.f.mu.hook_del(hook)
            return out, [len(x) for x in sent], self.f.blocks()
        ours, got = self.f.read(VK.TURN_ADJ, 4), []
        self.addCleanup(self.f.mu.ctl_flush_tb)
        self.addCleanup(self.f.mu.mem_write, VK.TURN_ADJ, ours)
        self.assertEqual(ours, VK.bl(VK.TURN_ADJ, self.at["vk_adj"]))
        for links, call, auto in ((self.links, VK.bl(VK.TURN_ADJ, VK.ADJUST), False), (self.links, ours, False), (bytes(12), ours, True)):
            image()
            self.f.mu.mem_write(self.at["vk_mget"], self.links)
            self.start(LITE, 4, auto=auto)
            got.append(run(links, call))
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[0], got[2])
        self.assertEqual(got[0][2], {1: LITE})
        self.assertEqual({n for (_, n), _ in got[0][0]} - {1, 4, 7, 8, 9}, set())


if __name__ == "__main__":
    unittest.main()
