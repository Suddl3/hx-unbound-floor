"""NAM_KEY_NEW_IDS=1 (helix-floor/floor/more_ids.py): block numbers above stock's 832.

Needs the stock Floor 3.80.0 file (HX_FLOOR_HXF) and unicorn. Entry 0 is built without and with the flag, and the firmware's own code
runs on both (and on stock), for every number: 0..832, 833 ("no block"), the new ones, the unused ones behind them, and far too large ones.
With NAM_KEY_NEW_DEFAULTS=1 in the environment the build with that flag is checked the same way.
HX_MORE_IDS_PAIR=without.hxf:with.hxf checks two finished builds instead (every Sidechain block in them, not LA Studio Comp alone).
With NAM_KEY_NEW_IDS_ALL=1 in the environment 37 blocks are on numbers of their own, as in the builder's K: the same checks for each.
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
sys.path.insert(0, str(FLOOR))
import more_ids as mi  # noqa: E402
import stage_main as sm  # noqa: E402

ENV = {"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16", "NAM_SIDECHAIN": "1", "NAM_KEY_FILTERS": "1", "NAM_KEY_LISTEN": "1",
       "NAM_KEY_LISTEN_OUT": "1", "NAM_KEY_STEREO": "1", "NAM_KEY_TITLE": "1", "NAM_KEY_PAIRS": "1", "NAM_KEY_CUT_OFF": "1",
       "NAM_KEY_STUDIO": "1", "NAM_TABLES_SDRAM": "1", "BROWSE": "1"}      # (BROWSE: an Unbound page, as every mix has)
if mi.ALL:
    ENV.update({f"NAM_{x}": "1" for x in ("KEY_COMP", "KEY_ENVF", "KEY_SWELL", "KEY_HORIZON", "KEY_ROCHESTER", "KEY_KINKY", "KEY_SQUEEZE", "KEY_3BAND",
                                          "KEY_OPTO", "KEY_DELAY", "KEY_FLANGER", "KEY_SWELL_DELAY", "KEY_NOISE", "KEY_TRANSIENT", "DB_PACK")})
# our number: (the number the block had, the stock block it is made from)
MOVED = {834: (422, 120), 835: (423, 125)}             # LA Studio Comp Key; Fuzz Pi, Heavy Dist; the stock LA Studio Comp
if mi.ALL:                                             # Deluxe Comp, Mutant, Mystery, Autofilter, Autoswell, Horizon Gate, Rochester, Kinky,
    MOVED.update({836 + k: x for k, x in enumerate([   # Red Squeeze, 3-Band, Opto, Ducked Delay, Dynamix Flanger, Adriatic, Vintage Swell
        (435, 119), (436, 124), (449, 137), (450, 139), (442, 138), (443, 140), (451, 300), (452, 301), (415, 361), (416, 362),
        (430, 597), (433, 598), (420, 557), (421, 558), (418, 476), (419, 477), (424, 121), (425, 126), (426, 367), (427, 368),
        (428, 651), (429, 652), (431, 77), (434, 85), (453, 304), (454, 305), (455, 345), (456, 346), (457, 347), (458, 348)])})
    MOVED.update({866: (381, 123), 867: (605, 128), 868: (518, 127), 869: (586, 586), 870: (587, 587)})    # Noise Gate, Hard Gate Stereo, Transient Shaper
OURS, LEGACY, SRC = tuple(MOVED), tuple(x for x, _ in MOVED.values()), tuple(x for _, x in MOVED.values())
FAR = [mi.COUNT, mi.COUNT + 1, 1023, 1024, 4096, 0xFFFF, 0x10000, 0x7FFFFFFF, 0xFFFFFFFF]
OLD = [n for n in range(834) if n not in LEGACY] + FAR  # every number that has to answer as before: 833 and the far ones too
SPARE = list(range(max(OURS) + 1, mi.COUNT))                     # known to the tables now, no block's: as the free numbers below 833
BODY = 0x20004000                                      # scratch for the emulated code


def run(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT,
                       env={**clean, "PYTHONUTF8": "1", **(env or {})})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    """(Entry 0 of stock, without the flag, with it; the whole images without and with)."""
    pytest.importorskip("unicorn")
    import patch_amp as pa
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    d = tmp_path_factory.mktemp("more_ids")
    pair = os.environ.get("HX_MORE_IDS_PAIR")
    if pair:
        paths = pair.split(":")
    else:
        run(ROOT / "tools" / "hxf.py", "unpack", stock, d / "s0.l6ia")
        run(FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
        run(FLOOR / "stage_model.py", d / "s1.l6ia", d / "s2.l6ia", env=ENV)
        paths = []
        for flag in "01":
            env = {**ENV, "NAM_KEY_NEW_IDS": flag, "NAM_KEY_NEW_DEFAULTS": str(int(mi.DEFAULTS)), "NAM_KEY_NEW_IDS_ALL": str(int(mi.ALL))}
            run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / f"c{flag}.l6ia", env=env)
            run(FLOOR / "stage_main.py", d / f"c{flag}.l6ia", d / f"m{flag}.l6ia", env=env)
            paths.append(str(d / f"m{flag}.l6ia"))
    whole = [pa.load_l6ia_from_any(p)[0] for p in (stock, *paths)]
    return [pa.get_entry_swapped(x, sm.E_MAIN) for x in whole], whole[1:]


class Unit:
    """The main program in the emulator, its start-up's two table fills run."""
    HOOKED = {0x28109A84: None, 0x28109CE8: None}      # the error log (both return r0)

    def __init__(self, e0, items):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
        import unicorn.arm_const as ac
        self.ac, self.items = ac, items
        self.reg = [getattr(ac, f"UC_ARM_REG_R{i}") for i in range(13)]
        self.mu = mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        mu.mem_map(0, 0x1000)                          # (an item 0 is read as address 0 by code that doesn't check: stock too)
        for base, size in ((0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x2000000)):
            mu.mem_map(base, size)
        for _, p, n, d, _ in sm.segments(e0):
            mu.mem_write(d, e0[p:p + n])
        mu.mem_write(0, bytes(mu.mem_read(0x10000000, 0x400)))
        self.trace, self.calls, self.stubs, self.stop_at_call = [], [], dict(self.HOOKED), False
        mu.hook_add(UC_HOOK_CODE, self.on_code)
        if items == mi.ITEMS:                          # (the build has it filled already: start-up has to do it all the same)
            mu.mem_write(mi.MAP, b"\xaa" * (4 * mi.COUNT))
        self.before = self.memory()
        self.call(0x28134D84)                          # number -> name index
        assert self.call(0x2813E6F4) == 0              # number -> menu item
        self.after = self.memory()
        size, at = (mi.COUNT, mi.MAP) if items == mi.ITEMS else (833, mi.OLD_MAP)
        self.map = [self.u32(at + 4 * i) for i in range(size)]
        self.item = [self.u32(items + 4 * i) for i in range(size)]
        self.kind = [bytes(mu.mem_read(p, 48)) if p else None for p in self.item]

    def memory(self):
        return bytes(self.mu.mem_read(0x28000000, 0x600000))

    def u32(self, va):
        return struct.unpack("<I", bytes(self.mu.mem_read(va, 4)))[0]

    def on_code(self, mu, va, size, _):
        if self.stop_at_call is not None and self.stop_at_call is not False:
            self.trace.append(va)
            if len(self.trace) >= self.stop_at_call:
                mu.emu_stop()
        if va in self.stubs:
            self.calls.append((va, mu.reg_read(self.reg[0]), mu.reg_read(self.reg[1])))
            v = self.stubs[va]
            if v is not None:
                mu.reg_write(self.reg[0], v)
            mu.reg_write(self.ac.UC_ARM_REG_PC, mu.reg_read(self.ac.UC_ARM_REG_LR) | 1)

    def call(self, fn, *args, stubs=None):
        self.stubs, self.calls = {**self.HOOKED, **(stubs or {})}, []
        for reg, v in zip(self.reg, args):
            self.mu.reg_write(reg, v & 0xFFFFFFFF)
        self.mu.reg_write(self.ac.UC_ARM_REG_SP, 0x2000F000)
        self.mu.reg_write(self.ac.UC_ARM_REG_LR, 0x20008001)
        self.mu.emu_start(fn | 1, 0x20008000, count=50_000_000)
        return struct.unpack("<i", struct.pack("<I", self.mu.reg_read(self.reg[0])))[0]

    block = 1                                          # the block's kind, for the sites that have read it before the check

    def path(self, site, rn, number, steps=9):
        """The addresses of the next instructions from a check on, with the number in its register."""
        for r in self.reg:
            self.mu.reg_write(r, BODY)
        self.mu.mem_write(BODY, bytes(0x1000)); self.mu.mem_write(0x2000E000, bytes(0x1000))
        self.mu.reg_write(self.reg[8], self.items)     # (some of the sites hold the table's address in r8)
        self.mu.reg_write(self.reg[1], self.items)
        self.mu.reg_write(self.reg[2], self.block)
        self.mu.reg_write(self.reg[3], self.block - 16 & 0xFFFFFFFF)            # (as 0x28143dda leaves it)
        self.mu.reg_write(self.reg[rn], number)
        self.mu.reg_write(self.ac.UC_ARM_REG_SP, 0x2000E000)
        self.mu.reg_write(self.ac.UC_ARM_REG_LR, 0x20008001)
        self.stubs, self.trace, self.stop_at_call = {}, [], steps
        try:
            self.mu.emu_start(site | 1, 0x20008000, count=steps)
        except Exception as e:                         # (past the check the code wants real objects)
            self.trace.append(type(e).__name__)
        self.stop_at_call = False
        return self.trace[:steps]

    def at(self, site, rn, number, where):
        """The registers a function keeps (r4..r11), and r0, when the way from the check on first comes to `where`."""
        steps = self.path(site, rn, number, 40).index(where)
        self.path(site, rn, number, steps + 1)
        got = [self.mu.reg_read(self.reg[i]) for i in (0, *range(4, 12))]
        return ["items" if x == self.items else x for x in got]


def free_number(u):
    """A number that no block has, 1..832."""
    return next(n for n in range(300, 833) if u.map[n] == 0xFFFFFFFF and u.item[n] == 0)


@pytest.fixture(scope="module")
def units(images):
    (stock, off, on), _ = images
    return Unit(stock, mi.OLD_ITEMS), Unit(off, mi.OLD_ITEMS), Unit(on, mi.ITEMS)


def test_the_code_without_firmware():
    """Encodings, the detours' code, and which numbers are whose."""
    capstone = pytest.importorskip("capstone")
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    for rn in range(6):
        for v in (832, mi.MAX):
            (i,) = md.disasm(mi.cmp_w(rn, v), 0)
            assert (i.mnemonic, i.op_str) == ("cmp.w", f"r{rn}, #{v:#x}")
    blob, at = mi.code()
    assert (len(blob), len(at)) == ((264, 5) if mi.DEFAULTS else (188, 6)) and list(at) == list(mi.sites())
    assert len(mi.LIMITS) + len(mi.SMALL) + len(mi.AMP_FILE) + 3 == 32
    assert sorted(mi.IDS.values()) == list(OURS) and mi.NONE not in mi.IDS.values() and max(mi.IDS.values()) <= mi.MAX
    assert mi.pid("HD2_CompressorLAStudioCompKeyMono", 422) == (834 if mi.ENABLED else 422)
    # the numbers as the builds give them, against the list above
    flags = {f"NAM_KEY_{x}": "1" for x in ("PAIRS STEREO NOISE COMP ENVF SWELL HORIZON ROCHESTER KINKY STUDIO SQUEEZE 3BAND OPTO DELAY TRANSIENT "
                                           "FLANGER SWELL_DELAY NEW_IDS NEW_IDS_ALL FILTERS LISTEN LISTEN_OUT TITLE CUT_OFF").split()}
    ask = lambda env: dict(eval(subprocess.run([sys.executable, "-c", "import stage_sidechain as s; print([(m.name, (m.pid, m.src_pid)) for m in s.MODELS])"],
                                       cwd=FLOOR, env={**os.environ, "NAM_SIDECHAIN": "1", **env}, capture_output=True, text=True, check=True).stdout))
    old, new = ask({**flags, "NAM_KEY_NEW_IDS": "0", "NAM_KEY_NEW_IDS_ALL": "0"}), ask(flags)
    got = {new[n][0]: old[n] for n in new if new[n][0] != old[n][0]}
    first = (435, 436, 381, 605, 518)                  # (the first blocks don't name their stock model's number)
    assert sorted(got) == list(range(834, 871)) and all(got[k] == (a, b if a not in first else None) for k, (a, b) in MOVED.items())
    assert [p for p, _ in new.values() if p < 833] == [382]                                            # (Hard Gate Key: free in stock)


@pytest.mark.firmware
def test_only_entry_0_changes_and_only_there(images):
    """The flag changes the main program alone: our patches, the tables' new home, the model tables, the menus, the title's list, the cave."""
    import patch_amp as pa
    (_, off, on), whole = images
    for k in range(16):
        try:
            a, b = (pa.get_entry_swapped(x, k) for x in whole)
        except Exception:                              # (entries that are no code or tables)
            continue
        assert (a == b) == (k != sm.E_MAIN), k
    a, b = sm.Image(off), sm.Image(on)
    ours = set()
    # (with the merged builder the code is behind Key Listen's, in seg2's unused copy of Entry 2; else in the seg0 cave)
    at = next(va for area in (range(0x28070000, 0x28074000, 4), range(0x10011870, 0x10020000, 4)) for va in area
              if b.rd(va, len(mi.code()[0])) == mi.code()[0])
    for va, (was, new) in mi.patches(at).items():
        assert a.rd(va, len(was)) == was and b.rd(va, len(new)) == new
        ours |= set(range(va, va + len(new)))
    ptrs = {x + j for x in (*sm.TAB1_BASE_PTRS, sm.TAB1_END_PTR, sm.TAB1_CNT_INSN, *sm.TAB1_CNT_M1_INSNS, sm.TAB2_BASE_PTR) for j in range(4)}
    ptrs |= set(range(sm.BLIST_PTR_TAB, sm.BLIST_CNT_TAB + 4 * 76))
    legacy = set()                                     # the Legacy lists: Distortion's has Fuzz Pi and Heavy Dist back, for one
    for cat in range(19):
        k = 4 * cat + 2
        if a.rd(sm.SUBCAT_NAMES + 104 * cat + 52, 7) == b"Legacy\0":
            p, n = b.u32(sm.BLIST_PTR_TAB + 4 * k), b.u32(sm.BLIST_CNT_TAB + 4 * k)
            assert p == a.u32(sm.BLIST_PTR_TAB + 4 * k) and n >= a.u32(sm.BLIST_CNT_TAB + 4 * k)
            legacy |= set(range(p, p + 48 * n))
    x, y = (im.rd(0x2807BDC0, 0x28156D20 - 0x2807BDC0) for im in (a, b))        # behind the copy of Entry 2
    diff = {0x2807BDC0 + i for i in range(len(x)) if x[i] != y[i]}
    assert diff <= ours | ptrs | legacy
    for va in {**mi.SMALL, **mi.AMP_FILE}:
        assert b.rd(va, 4) == a.rd(va, 4)
    x, y = (im.rd(mi.HOME_END, 0x2807BDC0 - mi.HOME_END) for im in (a, b))
    code = range(at, at + len(mi.code()[0]) + 3 & ~3)
    diff = {va & ~1 for va in (mi.HOME_END + i for i in range(len(x)) if x[i] != y[i]) if va not in code}
    # the Key title's code and table have the blocks' numbers, as words and as movw's second half (imm3, rd, imm8): nothing else changes there
    number = lambda im, va: (lambda h: h if h < 0x400 else (h >> 12 & 7) << 8 | h & 0xFF)(int.from_bytes(im.rd(va, 2), "little"))
    ids = {number(a, va): number(b, va) for va in diff}
    assert all(sm.KEY_HOME <= va < sm.KEY_END and ids[number(a, va)] == number(b, va) for va in diff) and all(old <= mi.STOCK_MAX for old in ids)
    assert sorted(ids.values()) == (sorted(mi.IDS.values()) if at in range(sm.KEY_HOME, sm.KEY_END) else [])
    assert a.rd(0x20000000, 0x66C4) == b.rd(0x20000000, 0x66C4)


@pytest.mark.firmware
def test_start_up_fills_the_tables_at_home(units):
    stock, off, on = units
    lo, hi = mi.OLD_MAP - 0x28000000, mi.OLD_ITEMS + 4 * 833 - 0x28000000      # the old places: not touched any more
    assert on.after[lo:hi] == on.before[lo:hi]
    changed = {i for i in range(0, len(on.after), 4) if on.after[i:i + 4] != on.before[i:i + 4]}
    t1 = on.u32(sm.TAB1_BASE_PTRS[0]) - 0x28000000
    assert all(t1 <= i < t1 + 12 * 1000 or mi.HOME - 0x28000000 <= i < mi.HOME_END - 0x28000000 for i in changed), "a stray write"
    for n in range(833):
        if n in LEGACY:                              # the Legacy effects have their numbers again; 381, 518, 605 are free, 586 and 587 in no menu
            assert on.map[n] == stock.map[n] and (on.kind[n] or b"")[:14] == (stock.kind[n] or b"")[:14] and off.map[n] != on.map[n]
        else:
            assert (on.map[n], on.kind[n]) == (off.map[n], off.kind[n]), n
    for new, old in zip(OURS, LEGACY):
        assert on.map[new] == off.map[old] and on.kind[new] == off.kind[old][:12] + struct.pack("<H", new) + off.kind[old][14:]
    assert all(on.map[n] == 0xFFFFFFFF and on.item[n] == 0 for n in [833] + SPARE)


@pytest.mark.firmware
def test_lookups_answer_as_before(units):
    """The name index, "is it an amp ..", the block's kind: the same for each old number; the new ones as the numbers they had."""
    _, off, on = units
    out = BODY + 0x800
    names = {0x2813C554: BODY, 0x28137AF0: 1, 0x2813C454: 1, 0x2813E63C: 0, 0x2813E654: 0, 0x281242A0: 0}

    def ask(u, n):
        got = []
        u.mu.mem_write(out, b"\xaa" * 8)
        got += [u.call(0x28134F88, n, out), bytes(u.mu.mem_read(out, 8)), [c[0] for c in u.calls]]       # detour A
        u.mu.mem_write(out, b"\xaa" * 8)
        got += [u.call(0x2813E7C4, n, out), bytes(u.mu.mem_read(out, 8))]
        u.mu.mem_write(out, b"\xaa" * 8)
        got += [u.call(0x28147968, 0, n, out, stubs=names), bytes(u.mu.mem_read(out, 8)),     # detour C
                [(c[0], c[2] if c[0] == 0x281242A0 else 0) for c in u.calls]]                       # (which name it asks for)
        return got

    for n in OLD:
        got = ask(on, n)
        assert got == ask(off, n), n
        assert (got[0], got[5]) == ((0, 0) if n < 833 else (-3, -301)), n       # (833 and above: refused)
    for new, old in zip(OURS, LEGACY):
        assert ask(on, new) == ask(off, old)
    for n in SPARE:
        assert ask(on, n) == ask(off, free_number(off))


@pytest.mark.firmware
def test_has_this_block_a_model(units):
    """0x28140520, detour B: a block's record -> what kind it is, for each number, alone and with a second one."""
    _, off, on = units
    rec, out = BODY + 0x100, BODY + 0x200
    cab = next(n for n in range(833) if off.kind[n] and off.kind[n][0] == 15)

    def ask(u, n, second, two):
        u.mu.mem_write(rec, bytes([two, 0, 0, 0]) + struct.pack("<3I", 7, 0, n & 0xFFFFFFFF) + struct.pack("<I", second) + bytes(32))
        u.mu.mem_write(out, b"\xaa" * 16)
        rc = u.call(0x28140520, rec, out)
        return rc, bytes(u.mu.mem_read(out, 16)), [c[0] for c in u.calls]

    for second in (833, cab, 0xFFFFFFFF):
        for two in (0, 1):
            for n in OLD:
                assert ask(on, n, second, two) == ask(off, n, second, two), (n, second, two)
            assert ask(on, 833, second, two)[1][0] == 0 and ask(on, 834, second, two)[1][0] == 1           # (no block; a block)
            for n in SPARE:
                assert ask(on, n, second, two)[:2] == ask(off, free_number(off), second, two)[:2]
            for new, old in zip(OURS, LEGACY):
                assert ask(on, new, second, two) == ask(off, old, second, two)


@pytest.mark.firmware
def test_every_changed_check_goes_on_as_before(units):
    """Each of the 22 checks and the small one, followed for nine instructions: old numbers and 833 the same way as before, the new
    ones the way of the stock block they are made from, the spare ones the way of a free number."""
    _, off, on = units
    free = free_number(off)
    for site, rn in {**mi.LIMITS, **mi.SMALL}.items():
        if site == 0x2813E758:                         # (fills the table at start-up: checked above)
            continue
        for n in [0, 1, 44, 120, 125, 152, 250, 380, 831, 832, 833, *FAR]:
            if site in mi.SMALL and n > 255 or (site, n) == (0x2813E432, 833):    # (detour B is in front of it: 833 never comes here)
                continue
            was, now = off.path(site, rn, n), on.path(site, rn, n)
            if n == 833 and now != was:                # not refused but found without an item: the two ways must meet again soon,
                was, now = off.path(site, rn, n, 40), on.path(site, rn, n, 40)       # with the same registers and the same way on
                part = next(i for i, (x, y) in enumerate(zip(was, now)) if x != y)
                meet = next(x for x in was[part:] if x in now[part:])
                a, b = was[was.index(meet):], now[now.index(meet):]
                k = min(len(a), len(b))
                assert k >= 1 and a[:k] == b[:k] and max(was.index(meet), now.index(meet)) <= 16, hex(site)
                assert off.at(site, rn, n, meet) == on.at(site, rn, n, meet), hex(site)
                now = was
            assert now == was, (hex(site), n)
        if site not in mi.SMALL:
            for new, src in zip(OURS, SRC):
                assert on.path(site, rn, new) == off.path(site, rn, src), (hex(site), new)
                assert on.path(site, rn, new) != off.path(site, rn, new), hex(site)       # (without the flag it is refused)
            for n in SPARE:
                assert on.path(site, rn, n) == off.path(site, rn, free), (hex(site), n)
    for u in (off, on):                                # 0x28143de6 goes on by the block's kind: 833 with each of them
        u.ways = []
        for u.block in (0, 1, 15, 16, 17, 31, 32, 33, 255):
            way = u.path(0x28143DE6, 1, 833, 40)
            u.ways.append((u.at(0x28143DE6, 1, 833, 0x28143DF2), way[way.index(0x28143DF2):][:12]))
        u.block = 1
    assert off.ways == on.ways


FILES = {0x28112290: 0, 0x28112498: 0, 0x28112338: 0, 0x281123EC: 0, 0x281121E8: 0}       # close, write, read, seek, open: answered with 0
NO_DEFAULT = b"\x08\xff\xff\xff\xff" + bytes(0x122 - 5)                                   # (a new file is full of these)


def defaults(u, fn, *args):
    """One of the defaults files' functions: (what it asks of the file, the record it leaves in the caller's buffer)."""
    u.mu.mem_write(BODY, b"\xaa" * 0x122)
    u.call(fn, *args, stubs=FILES)
    return u.calls, bytes(u.mu.mem_read(BODY, 0x122))


@pytest.mark.firmware
@pytest.mark.skipif(mi.DEFAULTS, reason="with NAM_KEY_NEW_DEFAULTS=1: test_floor_key_defaults.py")
def test_saved_defaults_of_a_block(units):
    """The file with a record for each number: as stock up to 832; a number above it never gets to the file (detours D, W, K). Without
    the detours it would: that is what they are for."""
    stock, off, on = units
    read, write, clear, seek = 0x28126F0C, 0x28126F88, 0x28127180, 0x281123EC
    for fn, args in ((read, (BODY,)), (write, (BODY,)), (clear, ())):
        for n in range(833):
            want = defaults(off, fn, n, *args)
            assert defaults(on, fn, n, *args) == want, (hex(fn), n)
            assert [c[2] for c in want[0] if c[0] == seek] == [290 * n]
        for n in [833, *OURS, *SPARE, *FAR]:
            regs = [on.reg[i] for i in range(4, 12)]
            for i, x in enumerate(regs):
                on.mu.reg_write(x, 0x1111 * (i + 1))
            asked, rec = defaults(on, fn, n, *args)
            assert asked == [] and rec == (NO_DEFAULT if fn == read else b"\xaa" * 0x122), (hex(fn), n)
            assert [on.mu.reg_read(x) for x in regs] == [0x1111 * (i + 1) for i in range(8)]                 # (the caller's registers)
        was = on.memory()
        defaults(on, fn, 834, *args)
        assert on.memory() == was
        assert [c[2] for c in defaults(stock, fn, 834, *args)[0] if c[0] == seek] == [290 * 834]             # (the file ends at 290 * 833)


@pytest.mark.firmware
def test_saved_defaults_of_amps_and_cabs(units):
    """Their own file: the same records for the same numbers, and none for ours."""
    _, off, on = units
    idx = 0x283C6AE8                                   # number -> its records' places in the file, made at start-up
    for u in (off, on):
        for r, v in ((4, 0), (5, 0), (6, idx), (7, idx + 4), (8, 833)):
            u.mu.reg_write(u.reg[r], v)
        u.mu.reg_write(u.ac.UC_ARM_REG_SP, 0x2000F000)
        u.stubs = {}
        u.mu.emu_start(0x28126E44 | 1, 0x28126E72, count=5_000_000)
        u.records = bytes(u.mu.mem_read(idx, 833 * 8))
    assert on.records == off.records and any(on.records)
    amp = next(n for n in range(833) if off.kind[n] and off.kind[n][0] == 31)
    for fn, args in ((0x28126FDC, (BODY,)), (0x281270D0, (BODY,)), (0x281271F0, ())):
        for n in range(0, 833, 7):
            assert defaults(on, fn, n, 0, *args) == defaults(off, fn, n, 0, *args), (hex(fn), n)
        assert defaults(on, fn, amp, 0, *args)[0]      # (a preamp's: the file is asked)
        for n in (*OURS, *SPARE, mi.COUNT):
            for second in (0, 833):
                asked, rec = defaults(on, fn, n, second, *args)
                assert asked == [] and rec == (NO_DEFAULT if fn == 0x28126FDC else b"\xaa" * 0x122)
