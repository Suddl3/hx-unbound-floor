"""The NAM list with Auto (amp_list.s with the marks' words and the two settings "Auto NAM / Largest" and "NAM List /
Largest"), in unicorn: which captures it shows, what a pick makes of the block and its mark, which entries are grey.

TestList, TestPick, TestGrey: a build's image as amp_list.py gets it (HX_FLOOR_BUILD), the module put in with the marks'
words, the assignment, the marks and the budget check stand-ins, against the rule written out below (wanted). TestImage: a
finished image (AMPLIST_BROWSE_HXF) with the stock's own model core, availability pass and DSP rules and its own marks.
What neither shows: the sound, and the firmware's tasks running against each other.

    HX_FLOOR_HXF=stock.hxf HX_FLOOR_BUILD=amp_list_SMNLFIV.l6ia AMPLIST_BROWSE_HXF=image.hxf python -m pytest test_auto_list.py
"""
import functools
import itertools
import os
import re
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "auto")]
import amp_list as al  # noqa: E402
import nam_store as NS  # noqa: E402
import settings  # noqa: E402
import test_amp_list as T  # noqa: E402
import version_knob_settings as VS  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R11,
                               UC_ARM_REG_SP)

FULL, LITE, L16, L14, PEDAL = PIDS = al.VERS_PIDS               # the largest first, the Pedal last
ENGINE, AMP = 517, 100                                          # (100: a block of another kind)
# number: (kind, the places of its versions): the owner's captures, and 10: a Full, a Lite 16 and a Pedal
STORE = {1: (1, 1 << 3), 2: (0, 0), 3: (0, 0), 4: (1, 0), 5: (2, 0), 6: (0, 0), 7: (1, 0), 8: (0, 0x12), 9: (0, 0x02),
         10: (0, 0x14)}
HAS = {1: (LITE, L14), 2: (FULL,), 3: (FULL,), 4: (LITE,), 5: (PEDAL,), 6: (FULL,), 7: (LITE,), 8: (FULL, LITE, PEDAL),
       9: (FULL, LITE), 10: (FULL, L16, PEDAL)}
AUTO, LIST = (next(s for s in VS.SETTINGS if s.key == "version_knob." + k) for k in ("auto_max", "list_max"))
BOTH = list(itertools.product(range(4), range(5)))               # every value of the two settings
IMAGE = os.environ.get("AMPLIST_BROWSE_HXF") or ""
EDITOR_NOTICE = 0x280EA058                                      # (code, its record): a notice for the editor service alone
SWITCH_TOLD = (0xC10E, 3, 0)                                    # a footswitch's look changed: the first one's
NEW, SAME, FIXED, ON_AUTO = "assigned", "the number only", "fixed", "Auto"


def value_at(s):
    return settings.RECORDS + settings.RECORD * settings.registry(s.key).word + settings.VALUE


def pack(s, v):
    return settings.PACK_WORD | (v ^ s.default) << settings.registry(s.key).lsb


def up_to(v):
    """The versions no larger than a setting's (0 A2 Full .. 3 Lite 14): Pedals always."""
    return PIDS[v:]


def shown_up_to(auto, lst):
    return up_to(auto if lst == 0 else min(lst - 1, auto))


def wanted(has, auto, lst, on=0, fixed=False):
    """The rule: [(version, the block after it)] in the order a pick tries them."""
    if on in PIDS and fixed:
        keep = [p for p in has if p == on]
        other = [p for p in has if p in shown_up_to(auto, lst)]
        other = [p for p in other if p != PEDAL or not {LITE, L16, L14} & set(other)]
        return [(p, FIXED) for p in keep or other]
    return [(p, ON_AUTO) for p in has if p in up_to(auto)] + \
        [(p, FIXED) for p in has if p not in up_to(auto) and p in shown_up_to(auto, lst)]


def cache_entry(c):
    kind, places = c or (0, 0)
    word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED" if c else "EMPTY"] | kind << 2
    return word, "Cap" if c else "", places


@functools.lru_cache(None)
def built():
    """(Entry 0 with the amp list and its links, info) from HX_FLOOR_BUILD."""
    import metro_prebuilt
    import metronome
    import stage_main as sm
    base = T.images()["base"]
    hook = sm.Image(base).u32(metronome.PRESET_SITES[0][0] + 4)
    at = [p for p in metro_prebuilt.PLACES if metro_prebuilt.module(*p)[1]["mp_tail_a"] | 1 == hook]
    new, info, log = al.apply_e0(base, metro=at[0][0])
    al.verify_e0(new, base, info)
    return new, info


class Floor(T.Floor):
    """test_amp_list's, its list linked to stand-ins for the marks; the settings as given."""
    MARKS = (0x20004001, 0x20004101, 0x20004201)

    def __init__(self, auto=1, lst=0, links=True, store=STORE):
        super().__init__()
        self.marks, self.marked, self.told, self.mark_answer = {}, [], [], 1
        self.stubs[EDITOR_NOTICE] = self._told
        for at in self.MARKS:
            self.stubs[at & ~1] = functools.partial(self._mark, self.MARKS.index(at))
        words = al.auto_words()
        d = self.sym("al_data")
        self.u.mem_write(d + al.D["ONA"], struct.pack("<2I12B", *words))
        for k, name in enumerate(("MGET", "MSET", "MCLR")):
            self.w32(d + al.D[name], self.MARKS[k] if links else 0)
        self.set(auto, lst)
        self.ready()
        for n in range(1, NS.NCAP + 1):
            w, name, places = cache_entry(store.get(n))
            self.entry(n, w, name and f"{name} {n}", places)

    def set(self, auto, lst):
        self.w32(value_at(AUTO), pack(AUTO, auto))
        self.w32(value_at(LIST), pack(LIST, lst))

    def _mark(self, k):
        b, pid, on, sp = self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP)
        assert sp % 8 == 0, "the stack at the marks' functions"
        if k == 0:
            return self.u.reg_write(UC_ARM_REG_R0, int(self.marks.get(b) == pid))
        self.calls.append(("mark", b, pid) if k == 1 else ("clear", b))
        assert k == 2 or on == 1
        self.marks[b] = pid if k == 1 else None
        self.u.reg_write(UC_ARM_REG_R0, self.mark_answer)

    def _told(self):
        """-> (the notice, the version the block is on Auto as just then)"""
        code, at, sp = self._regs(UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP)
        assert sp % 8 == 0, "the stack at the notice"
        b = self.rd(at, 0x40)                                   # (the stock copies as much)
        self.told.append(((code, b[0], b[4]), self.marks[T.BLOCK]))

    def tick(self):
        self.call(self.sym("al_tick"), 0, 0)
        return self

    def listed(self):
        return [i[0x29] for i in self.items() if i[0x29]]


@T.NEED
class TestList(unittest.TestCase):
    def test_which_captures_are_shown(self):
        for auto, lst in BOTH:
            with self.subTest(auto=auto, lst=lst):
                f = Floor(auto, lst)
                self.assertEqual(f.fill(), 1)
                want = [n for n in HAS if set(HAS[n]) & set(shown_up_to(auto, lst))]
                self.assertEqual(sorted(f.listed()), want)
                self.assertEqual([T.pid_of(i) for i in f.items()[-5:]], list(al.VISIBLE))
                for i in f.items()[:-5]:
                    n = i[0x29]
                    self.assertEqual(i[al.VERS_AT], sum(1 << PIDS.index(p) for p in HAS[n]), "every version it has")
                    first = [p for p, _ in wanted(HAS[n], auto, lst)]
                    tried = [p for p in first if p in up_to(auto)] or first
                    lites = [p for p in tried if p in (LITE, L16, L14)]
                    self.assertEqual(T.pid_of(i), (lites or [p for p in tried if p == PEDAL] or [FULL])[-1], n)

    def test_never_less_than_auto_uses(self):
        for auto, lst in ((0, 2), (0, 4), (1, 3), (2, 4)):
            f, g = Floor(auto, lst), Floor(auto, 0)
            f.fill(), g.fill()
            self.assertEqual(f.listed(), g.listed())

    def test_the_defaults_without_a_settings_word(self):
        f = Floor(3, 1)
        for s in (AUTO, LIST):
            f.w32(value_at(s), 0)
        f.fill()
        self.assertEqual(sorted(f.listed()), [1, 4, 5, 7, 8, 9, 10])

    def test_without_the_links_everything_as_before(self):
        plain = Floor(links=False)
        plain.fill()
        self.assertEqual(sorted(plain.listed()), sorted(HAS))
        self.assertEqual({i[0x29]: i[al.VERS_AT] for i in plain.items()[:-5]},
                         {1: 10, 2: 1, 3: 1, 4: 2, 5: 16, 6: 1, 7: 2, 8: 3, 9: 3, 10: 5})
        for auto, lst in BOTH:
            f = Floor(auto, lst, links=False)
            f.fill()
            self.assertEqual(f.items(), plain.items())
            f.set(3 - auto, 0)
            f.writes.clear()
            self.assertEqual(f.tick().items(), plain.items())

    def test_a_tab_holds_its_entries_together(self):
        """Look A's tabs take the list's parts as runs: with no kinds the Pedals' entries after the others."""
        for auto, lst in BOTH:
            f = Floor(auto, lst)
            f.fill()
            pedals = [T.pid_of(i) == PEDAL for i in f.items()[:-5]]
            self.assertEqual(pedals, sorted(pedals))

    def test_a_changed_setting_writes_the_list_again(self):
        f = Floor(1, 0).tick()
        self.assertEqual(f.data("STATE"), 1)
        for auto, lst in ((0, 0), (3, 0), (3, 1), (1, 0), (2, 2)):
            f.set(auto, lst)
            f.calls.clear()
            f.tick()
            g = Floor(auto, lst).tick()
            self.assertEqual((f.items(), f.folder()), (g.items(), g.folder()))
            self.assertEqual([f.long_name(k) for k in range(len(f.listed()))], [g.long_name(k) for k in range(len(g.listed()))])
            self.assertEqual(f.calls, [], "the card is not read again")
            before = f.writes[:]
            f.writes.clear()
            f.tick()
            self.assertEqual([w for w in f.writes if not T.STACK - 0x400 <= w[0] < T.STACK], [], "once")
            self.assertTrue(before)

    def test_from_no_capture_and_back(self):
        f = Floor(1, 0, store={2: (0, 0)}).tick()
        self.assertEqual((f.data("STATE"), f.listed(), f.folder()[1]), (1, [], 5))
        f.set(0, 0)
        self.assertEqual(f.tick().listed(), [2])
        f.set(1, 0)
        self.assertEqual((f.tick().listed(), f.folder()), ([], (f.info["folder"], 5)))

    def test_not_while_the_list_is_in_use(self):
        BROWSE = struct.pack("<I", 0x31575242)
        f = Floor(1, 0).tick()
        old, d = (f.items(), f.folder()), f.sym("al_data")
        f.set(0, 0)
        for at, busy, free in ((T.HOME_VIEW, 0, 1), (T.MODELS_NODE, 1, 0), (NS.SB + NS.SB_OFF["TREADY"], 0, 1),
                               (d + al.D["HERE"], 3, 0), (al.FOLDER_CNT, 2, old[1][1]),
                               (al.FOLDER_PTR, old[1][0] + 48, old[1][0])):
            f.w32(at, busy)
            held = f.items(), f.folder()
            f.tick()
            self.assertEqual((f.items(), f.folder(), f.data("STATE")), (*held, 1), hex(at))
            f.w32(at, free)
        for k in (5, 6):
            f.u.mem_write(0x28050010, BROWSE + bytes(k - 4) + b"\x01" + bytes(3))
            f.tick()
            self.assertEqual((f.items(), f.folder()), old, k)
        f.u.mem_write(0x28050010, BROWSE + bytes(8))
        self.assertIn(2, f.tick().listed())

    def test_every_adr_reaches(self):
        import capstone
        code, syms = al.load()
        with open(al.SRC, encoding="ascii") as fh:
            src = fh.read()
        want = re.findall(r"^(?:\w+:)?\s+adr(?:\.w)?\s+\w+,\s*(\w+)", src, re.M)
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        md.skipdata = True
        got, names = [], {v: k for k, v in syms.items()}
        for i in md.disasm(code[:syms["al_lname"]], 0):
            pc = (i.address + 4) & ~3
            if i.mnemonic.startswith("adr") or i.mnemonic in ("addw", "subw") and ", pc, " in i.op_str:
                off = int(i.op_str.split("#")[1], 0)
                got.append(names.get(pc - off if i.mnemonic == "subw" else pc + off))
        self.assertEqual(got[:len(want)], [w if w in syms else None for w in want])


@T.NEED
class TestPick(unittest.TestCase):
    def machine(self, auto, lst, **kw):
        f = Floor(auto, lst, **kw)
        self.assertEqual(f.fill(), 1)
        f.on, f.refused, f.asked, f.err = 0, (), [], -306

        def desc():
            if f.on:
                f.u.mem_write(f.u.reg_read(UC_ARM_REG_R2), bytes(1) + struct.pack("<I", f.on))
            f.u.reg_write(UC_ARM_REG_R0, 0 if f.on else 0xFFFFFFFF)

        def body():
            k = f.rd(f.u.reg_read(UC_ARM_REG_R2), 0x20)
            if k[0xC:0xE] == bytes([12, 2]):
                pid = T.pid_of(f.items()[struct.unpack_from("<I", k, 0x10)[0]])
            else:
                self.assertEqual((k[0], k[3:5], k[5:9], k[9:0x14]), (0, bytes(2), b"\xff" * 4, bytes(11)))
                pid = struct.unpack_from("<H", k, 1)[0]
            f.asked.append(pid)
            self.assertEqual(f.data("GIVE"), f.number)
            f.body_ret = f.err if pid in f.refused else 0
            f._body()
        f.stubs[0x28148CCC], f.stubs[T.BODY] = desc, body
        return f

    def pick(self, f, n, on=0, fixed=False, model=9, refused=(), wheel=False, idx=None):
        """-> (the answer, [versions asked for], the block after: its version, its mark, the number's turn)"""
        f.on, f.refused, f.number, f.cur = on, refused, n, model
        f.marks = {T.BLOCK: on if on in PIDS and not fixed else None}
        f.asked.clear()
        f.calls.clear()
        f.u.mem_write(T.KEY, bytes(0x20))
        f.u.mem_write(T.KEY + 0xC, bytes([12, 2]))
        f.w32(T.KEY + 0x10, f.listed().index(n) if idx is None else idx)
        r = f.call(al.JASSIGN_STUB if wheel else al.ASSIGN_STUB, T.CTX, T.BLOCK, T.KEY, 0x33,
                   lr=0x28092269 if wheel else al.RETS[0])
        turns = [c[4] for c in f.calls if c[0] == "adjust"]
        return r, f.asked[:], f.marks[T.BLOCK], turns

    def rule(self, f, n, auto, lst, **kw):
        on, fixed, refused = kw.get("on", 0), kw.get("fixed", False), kw.get("refused", ())
        asked = []
        for pid, after in wanted(HAS[n], auto, lst, on, fixed):
            if pid == on:
                return 0, asked, pid if after == ON_AUTO else None, [n - 9] if n != 9 else []
            asked.append(pid)
            if pid not in refused:
                return 0, asked, pid if after == ON_AUTO else None, [n - 9] if n != 9 else []
        return -306, asked, on if on in PIDS and not fixed else None, []

    def test_every_pick(self):
        """Each setting, block, number and some refusals, against the rule; the block plays another number (9)."""
        refusals = [(), (FULL,), (FULL, LITE), (LITE, L16, L14), (FULL, LITE, L16, L14), PIDS]
        done = 0
        for auto, lst in BOTH:
            f = self.machine(auto, lst)
            for n in f.listed():
                if n == 9:
                    continue
                for on, fixed in [(0, False), (AMP, False)] + [(p, x) for p in PIDS for x in (False, True)]:
                    for refused in refusals:
                        for wheel in (False, True) if refused == () else (False,):
                            kw = dict(on=on, fixed=fixed, refused=refused)
                            self.assertEqual(self.pick(f, n, wheel=wheel, **kw), self.rule(f, n, auto, lst, **kw),
                                             (auto, lst, n, kw, wheel))
                            done += 1
        self.assertGreater(done, 5000)

    def test_examples_in_words(self):
        f = self.machine(1, 0)
        self.assertEqual(self.pick(f, 8), (0, [LITE], LITE, [-1]))
        self.assertEqual(self.pick(f, 8, refused=(LITE,)), (0, [LITE, PEDAL], PEDAL, [-1]))
        self.assertEqual(self.pick(f, 5, on=LITE), (0, [PEDAL], PEDAL, [-4]), "from a Lite on Auto")
        self.assertEqual(self.pick(f, 4, on=LITE), (0, [], LITE, [-5]), "the number only")
        self.assertEqual(self.pick(f, 8, on=PEDAL, fixed=True), (0, [], None, [-1]), "keeps the Pedal")
        self.assertEqual(self.pick(f, 4, on=L16, fixed=True), (0, [LITE], None, [-5]), "fixed on what there is")
        f = self.machine(1, 1)
        self.assertEqual(self.pick(f, 2), (0, [FULL], None, [-7]), "larger than Auto's: fixed")
        self.assertEqual(self.pick(f, 2, on=LITE), (0, [FULL], None, [-7]), "from a block on Auto too")
        f = self.machine(0, 0)
        self.assertEqual(self.pick(f, 2), (0, [FULL], FULL, [-7]))
        self.assertEqual(self.pick(f, 8, refused=(FULL,)), (0, [FULL, LITE], LITE, [-1]))

    def test_off_auto_in_its_own_version_is_told(self):
        """Once, after the mark went: the core tells only of another model."""
        n = 0
        for auto, lst in BOTH:
            f = self.machine(auto, lst)
            shown = f.listed()
            for number, on, fixed, refused in itertools.product(shown, PIDS, (False, True), ((), (FULL,), (LITE,))):
                if number == 9:
                    continue
                f.told.clear()
                r, asked, mark, _ = self.pick(f, number, on=on, fixed=fixed, refused=refused)
                own = r == 0 and not [p for p in asked if p not in refused] and not fixed and mark is None
                self.assertEqual(f.told, [(SWITCH_TOLD, None)] * own, (auto, lst, number, on, fixed, refused))
                n += own
        self.assertGreater(n, 20)
        f = self.machine(1, 1)
        f.mark_answer = 2                                       # (a newer version's section: nothing changed)
        f.told.clear()
        self.assertEqual((self.pick(f, 2, on=FULL)[:2], f.told), ((0, []), []))

    def test_a_fixed_block_never_gets_more_than_the_list_shows(self):
        f = self.machine(1, 0)
        self.assertEqual(self.pick(f, 8, on=L16, fixed=True), (0, [LITE], None, [-1]))
        self.assertEqual(self.pick(f, 9, on=PEDAL, fixed=True, model=5), (0, [LITE], None, [4]), "no Full")
        self.assertEqual(self.pick(f, 9, on=PEDAL, fixed=True, model=5, refused=(LITE,)), (-306, [LITE], None, []))
        self.assertEqual(self.pick(f, 9, on=FULL, fixed=True, model=5), (0, [], None, [4]), "its own, however large")
        f = self.machine(1, 1)
        self.assertEqual(self.pick(f, 9, on=PEDAL, fixed=True, model=5), (0, [FULL], None, [4]))
        f = self.machine(3, 0)
        self.assertEqual(self.pick(f, 8, on=L14, fixed=True), (0, [PEDAL], None, [-1]), "no Lite small enough")

    def test_the_capture_it_plays_already(self):
        """Nothing, its mark too, in any version the number has (as before)."""
        for fixed in (False, True):
            f = self.machine(0, 0)
            for on in (FULL, LITE, PEDAL):
                self.assertEqual(self.pick(f, 8, on=on, fixed=fixed, model=8), (0, [], None if fixed else on, []))
                self.assertEqual([c for c in f.calls if c[0] in ("mark", "clear")], [])

    def test_not_ready_is_no_reason_for_another_version(self):
        f = self.machine(0, 0)
        for f.err in (-0x2C, -0x133):
            r, asked, mark, turns = self.pick(f, 8, on=LITE, refused=(FULL,))
            self.assertEqual((r, asked, mark, turns), (f.err, [FULL], LITE, []))

    def test_a_block_type_is_fixed(self):
        """NAM A2 Lite and so on by themselves: as before, and a mark left there goes."""
        for wheel in (False, True):
            for k, pid in enumerate(al.VISIBLE):
                f = self.machine(0, 0)
                f.number = 0
                r, asked, mark, turns = self.pick(f, 0, on=PEDAL, wheel=wheel, idx=len(f.listed()) + k)
                self.assertEqual((r, mark, set(turns) - {0}), (0, None, set()))    # (0: the filter's look at the number)
                self.assertEqual([c for c in f.calls if c[0] in ("mark", "clear")], [("clear", T.BLOCK)])

    def test_a_full_gone_since(self):
        f = self.machine(0, 0)
        f.w32(NS.TITLE + NS.TITLE_ENTRY * 7, cache_entry((1, 0))[0])
        self.assertEqual(self.pick(f, 8), (0, [LITE], LITE, [-1]))

    def test_without_the_links_as_before(self):
        """Whatever the settings and the mark say: the first the firmware takes, the largest first."""
        for auto, lst in BOTH:
            f = self.machine(auto, lst, links=False)
            for n in HAS:
                if n == 9:
                    continue
                today = [p for p in HAS[n] if p != PEDAL or n == 5]
                for on, fixed in ((0, False), (AMP, False), (LITE, False), (LITE, True), (PEDAL, True)):
                    for refused in ((), (FULL,)):
                        want = []
                        for p in today:
                            if p != on:
                                want.append(p)
                            if p == on or p not in refused:
                                break
                        r, asked, _, turns = self.pick(f, n, on=on, fixed=fixed, refused=refused)
                        self.assertEqual(asked, want, (n, on, refused))
                        self.assertFalse([c for c in f.calls if c[0] in ("mark", "clear")])


@T.NEED
class TestGrey(unittest.TestCase):
    def test_an_entry_is_grey_when_a_pick_would_be_refused(self):
        """The pass's own code from the item's cost on, for each block: bright when one of the versions of the pick's rule
        fits; the block types as the check says."""
        sym = {p: s for s, p in al.SYMBOL_PID.items()}
        dsp, total, own = 0x20006000, 5000, 700
        fitting = [(), (FULL,), (LITE,), (L16, L14), (PEDAL,), (L14, PEDAL), (FULL, PEDAL), PIDS]
        for auto, lst in BOTH:
            f = Floor(auto, lst)
            f.fill()
            f.u.mem_write(dsp, b"\0")
            items = f.folder()[0]
            for on, fixed in [(0, False), (AMP, False)] + [(p, x) for p in PIDS for x in (False, True)]:
                f.marks = {T.BLOCK: on if on in PIDS and not fixed else None}
                for fits in fitting:
                    for k, i in enumerate(f.items()):
                        item = items + al.ISIZE * k
                        ok = {sym[p] for p in fits}

                        def check():
                            f.u.reg_write(UC_ARM_REG_R0, int(f.u32(f.u32(f.u.reg_read(UC_ARM_REG_SP) + 0x38) + 4) in ok))
                        f.stubs[0x28135070] = check
                        stack = [0] * 0x2C
                        for at, v in ((0x38, item), (0x3C, own), (0x10, total), (0x34, 0x01223344), (0x60, 0x11 if on else 0),
                                      (0x64, sym.get(on, 0x123 if on else 0xFFFFFFFF))):
                            stack[at // 4] = v
                        f.call(al.PASS_CHECK, stack=stack, lr=al.PASS_SITE + 4 | 1, regs={
                            UC_ARM_REG_R5: k, UC_ARM_REG_R6: 0, UC_ARM_REG_R7: T.BLOCK, UC_ARM_REG_R8: 0x11, UC_ARM_REG_R11: dsp})
                        n = i[0x29]
                        tries = [p for p, _ in wanted(HAS[n], auto, lst, on, fixed)] if n else [T.pid_of(i)]
                        want = int(bool(set(tries) & set(fits)))
                        sp = T.STACK - 4 * len(stack)
                        self.assertEqual((f.u32(sp + 0x38), f._regs(UC_ARM_REG_R0)[0], f.u32(sp + 0x34), f.data("FITS")),
                                         (item, want, want << 24 | 0x223344, 0), (auto, lst, on, fixed, fits, n))



# ---- a finished image: the stock's own core, its DSP rules, the marks as they are in the preset --------------------------
CTX_OF, DESC, PASS, BYPASS_AT = 0x28114A1C, 0x28148CCC, 0x2814BABC, 15
_FLOOR = None


def image():
    """The image's Floor (test_nam_number's), once, with this file's store, nothing in the preset."""
    global _FLOOR
    if _FLOOR is None:
        import test_nam_number as N
        _FLOOR = N.Floor()
    f = _FLOOR
    f.store({n: STORE.get(n) for n in range(1, NS.NCAP + 1)})
    f.mu.mem_write(0x2818F624, b"\0")                            # Preset Spillover
    f.clear()
    return f


@unittest.skipUnless(T.STOCK_HXF and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestImage(unittest.TestCase):
    def setUp(self):
        import amp_list as AL
        f = self.f = image()
        syms = AL.load()[1]
        self.at = {k: f.list + v for k, v in syms.items()}
        self.mget, self.mset, self.mclr = (self.word(f.data + al.D[k]) for k in ("MGET", "MSET", "MCLR"))

    def word(self, a):
        return struct.unpack("<I", self.f.read(a, 4))[0]

    def set(self, auto, lst):
        """The settings as the menu stores them, then the list's tick."""
        f = self.f
        f.rig.put(value_at(AUTO), pack(AUTO, auto))
        f.rig.put(value_at(LIST), pack(LIST, lst))
        f.rig.put(f.data + al.D["STATE"], 1)                    # (test_nam_number filled it without the tick)
        f.rig.put(f.data + al.D["KEY"], 0)                      # (the store has changed too)
        f.rig.quiet(self.at["al_tick"])
        items, f.entries = self.word(al.FOLDER_PTR), {}
        for i in range(self.word(al.FOLDER_CNT)):
            e = f.read(items + al.ISIZE * i, al.ISIZE)
            if e[0x2A:0x2C] == bytes(al.TAG):
                f.entries[e[0x29]] = (i, struct.unpack_from("<H", e, 0xC)[0])
        return sorted(f.entries)

    def auto(self, block=1):
        """The versions the block's mark counts for."""
        return [p for p in PIDS if self.f.rig.quiet(self.mget & ~1, block, p)]

    def start(self, on, fixed=False, beside=False, spill=False, number=9):
        f = self.f
        f.clear()
        f.mu.mem_write(0x2818F624, bytes([spill]))
        if beside:
            self.assertEqual(f.place(LITE, 21), 0)
        if on:
            self.assertEqual(f.place(on, 1, [number] + [0x3F000000] * 6 + [0] if on in PIDS else None), 0)
        f.rig.quiet(self.mclr & ~1, 1)
        if on in PIDS and not fixed:
            self.assertEqual(f.rig.quiet(self.mset & ~1, 1, on, 1), 1)
        f.rig.flush()

    def grey(self):
        """{number: is its entry grey} by the firmware's own pass for block 1."""
        f = self.f
        f.rig.quiet(PASS, f.rig.quiet(CTX_OF), 1)
        items = self.word(al.FOLDER_PTR)
        return {n: not f.read(items + al.ISIZE * i + 0x28, 1)[0] for n, (i, _) in f.entries.items()}

    def test_the_links(self):
        import metro_prebuilt
        import metronome
        hook = self.word(metronome.PRESET_SITES[0][0] + 4)
        found = [s for s in (metro_prebuilt.module(*p)[1] for p in metro_prebuilt.PLACES) if s["mp_tail_a"] | 1 == hook]
        self.assertTrue(found)
        self.assertEqual((self.mget, self.mset, self.mclr), tuple(found[0][n] | 1 for n in metronome.MARK_FUNCTIONS[:3]))
        self.assertEqual(struct.unpack("<2I12B", self.f.read(self.f.data + al.D["ONA"], 20)), tuple(al.auto_words()))

    def test_the_list(self):
        for auto, lst in BOTH:
            self.assertEqual(self.set(auto, lst), [n for n in HAS if set(HAS[n]) & set(shown_up_to(auto, lst))])

    def test_picks(self):
        """Each pick against the rule, a version fitting where the firmware takes that block type by itself; an entry is
        grey where no version of the rule fits, by the firmware's own pass."""
        f, done = self.f, 0
        settings_ = [(1, 0), (0, 0), (1, 1), (3, 0), (3, 1), (2, 2)]
        places = [dict(), dict(beside=True), dict(spill=True)]
        for where in places:
            for on, fixed in [(0, False), (AMP, False), (LITE, False), (LITE, True), (PEDAL, True), (FULL, False), (FULL, True)]:
                if on == FULL and where:
                    continue
                fits = set()
                for p in PIDS:
                    self.start(on, fixed, **where)
                    if p == on or f.place(p) == 0:
                        fits.add(p)
                self.assertEqual(FULL in fits, not where)
                for auto, lst in settings_:
                    shown = self.set(auto, lst)
                    self.start(on, fixed, **where)
                    grey = self.grey()
                    for n in shown:
                        if n == 9:
                            continue
                        self.start(on, fixed, **where)
                        tries = [(p, a) for p, a in wanted(HAS[n], auto, lst, on, fixed) if p in fits]
                        r, case = f.pick(n), (where, on, fixed, auto, lst, n)
                        self.assertEqual(grey[n], not tries, case)
                        if not tries:
                            self.assertEqual(r, 0xFFFFFFFF - 305, case)
                            self.assertEqual(f.blocks().get(1), on or None, case)
                            continue
                        pid, after = tries[0]
                        self.assertEqual((r, f.blocks()[1], f.values()[0]), (0, pid, n), case)
                        self.assertEqual(self.auto(), [pid] if after == ON_AUTO else [], case)
                        self.assertEqual(f.blocks().get(21), ENGINE if pid == FULL else LITE if where.get("beside") else None, case)
                        self.assertEqual(f.handed_over(), [0, 0])
                        done += 1
        self.assertGreater(done, 400)

    def test_picks_on_a_fixed_block(self):
        """Every capture on a fixed block of each type: the defaults and the list up to A2 Full, path 2 free and taken."""
        f = self.f
        for beside in (False, True):
            for on in PIDS[beside:]:                            # (no Full with path 2 taken)
                for auto, lst in ((1, 0), (1, 1)):
                    shown = self.set(auto, lst)
                    self.start(on, True, beside=beside, number=128)
                    grey = self.grey()
                    for n in shown:
                        self.start(on, True, beside=beside, number=128)
                        was = f.values()[0]                     # (the firmware holds it to a number the type has)
                        tries = [p for p, _ in wanted(HAS[n], auto, lst, on, True) if p == on or p != FULL or not beside]
                        r, case = f.pick(n), (beside, on, lst, n)
                        self.assertEqual(grey[n], not tries, case)
                        self.assertEqual(r, 0 if tries else 0xFFFFFFFF - 305, case)
                        self.assertEqual((f.blocks()[1], f.values()[0]), (tries[0], n) if tries else (on, was), case)
                        self.assertEqual(self.auto(), [], case)
                        if lst == 0 and on != FULL:
                            self.assertNotEqual(f.blocks()[1], FULL, case)

    def test_a_block_type_after_auto(self):
        f = self.f
        self.set(1, 0)
        types = {struct.unpack_from("<H", f.read(self.word(al.FOLDER_PTR) + al.ISIZE * i, 48), 0xC)[0]: i
                 for i in range(len(f.entries), self.word(al.FOLDER_CNT))}
        self.assertEqual(set(types), set(al.VISIBLE))
        for pid, i in types.items():
            self.start(PEDAL, number=5)
            self.assertEqual(self.auto(), [PEDAL])
            f.entries["type"] = (i, pid)
            self.assertEqual(f.pick("type"), 0)
            self.assertEqual((f.blocks()[1], self.auto()), (pid, []))

    def test_bypass(self):
        """As before: another block type is switched on, the same type stays bypassed."""
        f = self.f
        self.set(1, 0)
        for n, want in ((5, 1), (4, 0)):
            self.start(LITE)
            self.assertEqual(f.rig.quiet(self._picker().BYPASS, 0, 1, 1), 0)
            f.rig.flush()
            self.assertEqual(f.record(1)[BYPASS_AT], 0)
            self.assertEqual(f.pick(n), 0)
            self.assertEqual(f.record(1)[BYPASS_AT], want, n)

    def _picker(self):
        import test_browse_picker
        return test_browse_picker

    def test_the_knob_goes_on_from_a_pick(self):
        """A pick's mark is the knob's: a turn after it goes to the next capture, whatever its type."""
        import test_auto_knob as K
        k = K.TestImage("test_fast")
        k.setUp()
        self.addCleanup(k.doCleanups)
        self.f = k.f
        k.start(LITE, 9)
        self.set(1, 0)
        self.assertEqual(self.f.pick(4), 0)
        self.assertEqual(self.auto(), [LITE])
        self.f.mu.mem_write(K.VK.PANEL + 0x80, bytes(0x14))
        k.rig.put(K.COUNT, 0)
        self.f.mu.mem_write(k.T.SCRATCH + 0x100, struct.pack("<BBHi", 2, 0, 0, 4))
        k.rig.quiet(k.T.PANEL_KNOB, k.T.SCRATCH + 0x100, K.VK.PANEL)
        k.rig.flush()
        k.draw()
        self.assertEqual((self.f.blocks()[1], self.f.values()[0], self.auto()), (PEDAL, 5, [PEDAL]))


@unittest.skipUnless(T.STOCK_HXF and os.path.isfile(IMAGE), "HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set")
class TestTick(unittest.TestCase):
    """The marked row, in the model list of the image as it looks (Look A, its list and its grid), through the picker's keys."""
    def rig(self, auto, lst, mode):
        import test_amp_list_picker as A
        more = tuple((n, c[0] << 2, f"Cap {n}") for n, c in STORE.items())
        g = A.Rig(A.started(more=more).back_to_start())
        for n in range(1, NS.NCAP + 1):
            w, name, places = cache_entry(STORE.get(n))
            g.r.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", w) + (name and f"{name} {n}").encode().ljust(59, b"\0")
                             + bytes([places]))
        g.r.put(value_at(AUTO), pack(AUTO, auto))
        g.r.put(value_at(LIST), pack(LIST, lst))
        keep = [(a, g.r.read(a, 4)) for a in (A.HOME, A.MODELS_NODE, A.STARTED)]
        g.r.put(A.HOME, 1)
        g.r.put(A.MODELS_NODE, 0)
        g.r.mu.mem_write(A.STARTED + 1, b"\x01")
        g.r.put(g.data + al.D["STATE"], 1)
        g.r.put(g.data + al.D["KEY"], 0)
        g.r.quiet(g.base + g.syms["al_tick"])
        for a, v in keep:
            g.r.mu.mem_write(a, v)
        g.r.set(mode, 3000)
        return A, g

    def test_the_row_after_a_pick(self):
        """Every entry in turn: the cursor and the mark stay on it, after the pick and when the list opens again; also where
        the block has become a Pedal or a Full, whose preset id another entry carries first."""
        for auto, lst in ((0, 0), (1, 0), (1, 1), (3, 0), (3, 1)):
            for grid in (0, 1):
                A, g = self.rig(auto, lst, "click")
                r, P = g.r, A.P
                A.look(g, 0)
                r.assign(1, 12, 2, len(g.names()) - 5)         # a NAM A2 Lite, on Auto
                mset = g.u32(g.data + al.D["MSET"]) & ~1
                self.assertEqual(r.quiet(mset, 1, LITE, 1), 1)
                r.open(1).tick(3)
                for _ in range(len(g.names())):
                    r.press(P.UP)
                r.tick(3)
                count, seen, was, fixed = len(g.names()) - 5, set(), LITE, False
                for row in range(count):
                    if row:
                        r.press(P.DOWN)
                        r.tick(3)
                    else:
                        r.press(P.DOWN)
                        r.press(P.UP)
                        r.tick(3)
                    self.assertEqual(r.cursor()[1], (12, 2, row))
                    r.press(P.JOY_PRESS)
                    r.tick(3)
                    name, pid = g.names()[row], A.pid_of(g)
                    seen.add(pid)
                    if row:                                     # (row 0, number 1: the block plays it already)
                        self.assertEqual(pid, wanted(HAS[A.number(g)], auto, lst, was, fixed)[0][0])
                    was, fixed = pid, fixed or pid not in up_to(auto) and row > 0
                    self.assertEqual(r.quiet(g.u32(g.data + al.D["MGET"]) & ~1, 1, pid), int(not fixed), (auto, lst, name))
                    self.assertEqual((name, r.cursor()[1][2], r.marks()), (f"Cap {A.number(g)}", row, (0, row)))
                    r.home()
                    r.tick(3)
                    A.look(g, grid)
                    r.open(1).tick(3)
                    self.assertEqual(A.on(g), name, (auto, lst, grid, pid))
                    self.assertEqual(r.marks()[0], 0)
                    self.assertIn(r.marks()[1], (row, r.cursor()[1][2]))    # (the whole list's place, or the grid's tab's)
                    r.home()
                    r.tick(3)
                    A.look(g, 0)
                    r.open(1).tick(3)
                self.assertIn(PEDAL, seen)
                self.assertEqual(FULL in seen, auto == 0 or lst == 1)


if __name__ == "__main__":
    unittest.main()
