"""Pack words and virtual IDs (settings.py, m4/settings.s) on built images, from the stock Helix Floor 3.80.0 .hxf (not in
the repo: point HX_FLOOR_HXF at it). The page's two images (floor/fn_release_image.py): SMNLFIV, and SPMNLV, which has no
IR filter and no NAM Knobs page. Their main program runs in unicorn with the stock code around our
hooks; only the RTOS, logging, USB and screen calls are stubbed (Fw.STUBS).

- boot: the markers and the pack words get their defaults; every vid reads its default through the stock GET_VALUE;
- the knob: the stock step and reset on a vid change only its field of the pack word, through the stock setter (which
  posts the word's ID), clamped to the range; the stock value text and label show the vid's strings;
- a pack word without the magic, or a field out of range, reads as the default; the next write starts it again;
- a posted pack word repaints every slot showing one of its vids (Unbound and Preferences);
- an install carries the pack words over (twice, too), copies the values older builds stored as plain IDs, and a build
  without a feature leaves its bits alone (SMNLFIV -> SPMNLV -> SMNLFIV keeps the filter's); Restore resets the words;
- HX Edit's set (the stock setter) on a vid changes nothing; on a pack word it is an ordinary write."""
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import os  # noqa: E402
import subprocess  # noqa: E402
from test_floor_settings import FLOOR, FULL, OFF, WORKER, page_image  # noqa: E402

pytestmark = pytest.mark.firmware
sys.path.insert(0, str(FLOOR))
import settings as S  # noqa: E402

RECORDS, BOOT_STATE, END = 0x284E80AC, 0x282C574C, 0xDEAD0000
CTX, SCRATCH, STACK = 0x2A200000, 0x2A100000, 0x2A000000 - 0x1000
GET_VALUE, LIMITS_GET, CLASS, LABEL, TEXT = 0x28150828, 0x28150BE8, 0x28150BAC, 0x28094020, 0x280941C0
STEP, RESET, SETTER, LIMITS, KEEP, REPAINT = 0x28150CB0, 0x28150930, 0x28150914, 0x2814EA2C, 0x280FA758, 0x280C31F8
KEEP_REST, READ_FILE, BOOT_LO = 0x280FA760, 0x280FA8E8, 0x28151320
LOCK, UNLOCK, SLOT_PAINT = 0x2808EE38, 0x2808EE44, 0x280C2DA4
BSS = 0x28156D20                    # look_boot.BLOB_AT: the end of the stock's segment 2
PANEL = 0x281887FC                  # the knob panel: +0xa the category, +0xb the page
PREFS_SLOTS = 0x280C3E8C            # Preferences' page table (Look A's switches: page 2, slots 3 and 4)
V = {p.key: p.vid for p in S.REGISTRY}
PICTURES = ("Unbound: Pictures", [0xE6, 0xE7])
GROUPS = S.MAGIC2 << 19 | (1 << len(S.GROUPS)) - 1 - (1 << S.GROUPS.index("key_listen"))        # SMNLFIV has every group but the Sidechain blocks'
IN_FULL = [p.key for p in S.REGISTRY if p.group != "key_listen"]                             # what SMNLFIV has: all but the Sidechain blocks' setting
FILTER_AND_KNOBS = [p.key for p in S.REGISTRY if p.group in ("ir_filter", "version_knob")]    # not in SPMNLV
OLD_MAIN = {57: S.MAGIC << 20 | sum(1 << S.POOL.index(i) for i in (61, 74, 122)), 61: 0, 74: 0, 122: 2, 118: 0, 119: 0}


class Fw:
    """A built image's main program in unicorn."""
    STUBS = {0x281567E0: 0, 0x281569F8: 0, 0x28109A84: None, 0x28109CE8: None, 0x100117B0: None, 0x2813B360: 0,
             0x28125F98: CTX, 0x2809300C: 1, 0x2809305C: 0, 0x28092998: 0, 0x280929F8: 0, 0x28092A60: 0, 0x280ED960: 0,
             0x280EDAC0: 0, 0x28114A1C: 0, 0x28148154: 0, 0x100891D0: 0, 0x100891B8: None, 0x100891C8: None,
             LOCK: 0, UNLOCK: 0, SLOT_PAINT: 0, READ_FILE: "file"}
    POSTED = 0x2813B360

    def __init__(self, path):
        import stage_main
        import patch_amp as pa                      # (tools/, via stage_main's upstream)
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
        from unicorn import arm_const as a
        self.a = a
        data, _ = pa.load_l6ia_from_any(str(path))
        im = stage_main.Image(pa.get_entry_swapped(data, 0))
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.mapped = set()
        for _, p, length, dst, _ in im.segs:
            self._map(dst, length)
            u.mem_write(dst, bytes(im.b[p:p + length]))
        for base, size in ((0x28150000, 0x500000), (0x29FF0000, 0x20000), (0x2A000000, 0x400000), (END, 0x10000)):
            self._map(base, size)
        # .bss, which the reset zeroes: the image has Look A's parts at its start (look_boot.BLOB_AT), copied out before that
        end = max(dst + length for _, _, length, dst, _ in im.segs if dst <= BSS < dst + length + 1)
        u.mem_write(BSS, bytes(end - BSS))
        u.reg_write(a.UC_ARM_REG_C1_C0_2, u.reg_read(a.UC_ARM_REG_C1_C0_2) | (0xF << 20))
        u.reg_write(a.UC_ARM_REG_FPEXC, 0x40000000)
        self.trace, self.file = [], {}
        for at in self.STUBS:
            u.hook_add(UC_HOOK_CODE, self._stub, begin=at, end=at + 1)

    def _map(self, base, length):
        for page in range(base & ~0xFFFF, (base + length + 0xFFFF) & ~0xFFFF, 0x10000):
            if page not in self.mapped:
                self.u.mem_map(page, 0x10000)
                self.mapped.add(page)

    def _stub(self, u, addr, size, _):
        a = self.a
        regs = [u.reg_read(r) for r in (a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2)]
        self.trace.append((addr, *regs))
        ret = self.STUBS[addr]
        if ret == "file":                           # the Globals file reader: the file's values into the records
            for i, v in self.file.items():
                self.set(i, v)
            ret = 0
        u.reg_write(a.UC_ARM_REG_R0, regs[0] if ret is None else ret)
        u.reg_write(a.UC_ARM_REG_PC, u.reg_read(a.UC_ARM_REG_LR))

    def call(self, at, *args, until=END):
        a, u = self.a, self.u
        regs = (a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3)
        sp = STACK - 4 * max(0, len(args) - 4)
        for i, v in enumerate(args[4:]):
            u.mem_write(sp + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
        for r, v in zip(regs, args):
            u.reg_write(r, v & 0xFFFFFFFF)
        u.reg_write(a.UC_ARM_REG_SP, sp)
        u.reg_write(a.UC_ARM_REG_LR, until | 1)
        u.emu_start(at | 1, until, count=200000)
        assert u.reg_read(a.UC_ARM_REG_PC) == until, f"stopped at {u.reg_read(a.UC_ARM_REG_PC):#x}"
        r0 = u.reg_read(a.UC_ARM_REG_R0)
        return r0 - (1 << 32) if r0 & 0x80000000 else r0

    def r32(self, at):
        return struct.unpack("<I", self.u.mem_read(at, 4))[0]

    def rec(self, i):
        return self.r32(RECORDS + 0x28 * i + 0xC)

    def set(self, i, v):
        self.u.mem_write(RECORDS + 0x28 * i + 4, struct.pack("<I", i))
        self.u.mem_write(RECORDS + 0x28 * i + 8, bytes([2, 0, 0, 0]) + struct.pack("<I", v & 0xFFFFFFFF))

    def boot(self, file=None, install=False, ids=S.WORD_IDS):
        """The settings' boot: an install runs the Globals reset (fs_keep reads `file`, then the stock code deletes the
        files: the records start empty), then the limits function for `ids` (the module's own) from the boot; else the
        file loads."""
        self.u.mem_write(RECORDS, bytes(0x28 * 0x89))
        if install:
            self.file = dict(file or {})
            self.u.mem_write(BOOT_STATE, struct.pack("<I", 0x100))
            self.call(KEEP, until=KEEP_REST)
            self.u.mem_write(RECORDS, bytes(0x28 * 0x89))
        for i in ids:
            self.u.mem_write(SCRATCH + 0x800, bytes(0x28))
            self.u.mem_write(SCRATCH + 0x804, struct.pack("<I", i))
            assert self.call(LIMITS, SCRATCH + 0x800, until=BOOT_LO + 0x10) == 0
            self.u.mem_write(RECORDS + 0x28 * i, bytes(self.u.mem_read(SCRATCH + 0x800, 0x28)))
        if file and not install:
            for i, v in file.items():
                self.set(i, v)

    def restore(self):
        """"Restore Global Settings": the limits function on each record, not from the boot."""
        for i in S.WORD_IDS:
            assert self.call(LIMITS, RECORDS + 0x28 * i) == 0

    def file_now(self):
        return {i: self.rec(i) for i in sorted(S.WORD_IDS + S.SHIPPED_IDS)}

    def get(self, vid):
        self.u.mem_write(SCRATCH, bytes(8))
        assert self.call(GET_VALUE, vid, SCRATCH) == 0
        assert self.u.mem_read(SCRATCH, 1)[0] == 2
        return self.r32(SCRATCH + 4)

    def step(self, vid, delta):
        """The stock step (4 a knob detent, as the knob listener passes it) -> 1 when the value changed."""
        self.trace = []
        return self.call(STEP, vid, delta, 1)

    def posted(self):
        return [r[2] for r in self.trace if r[0] == self.POSTED]   # (r1: the ID)

    def text(self, vid, value):
        self.u.mem_write(SCRATCH + 0x100, bytes([2, 0, 0, 0]) + struct.pack("<I", value) + bytes(32))
        assert self.call(TEXT, vid, SCRATCH + 0x100, SCRATCH + 0x200, 32) == 0
        return bytes(self.u.mem_read(SCRATCH + 0x200, 32)).split(b"\0")[0].decode()

    def label(self, vid):
        self.u.mem_write(SCRATCH + 0x300, bytes(32))
        assert self.call(LABEL, vid, SCRATCH + 0x300, 27) == 0
        return bytes(self.u.mem_read(SCRATCH + 0x300, 27)).split(b"\0")[0].decode()

    def repaint(self, cat, page, ident):
        """The stock repaint 0x280c31f8(panel, ID) on a page: the slots it paints."""
        self.u.mem_write(PANEL + 0xA, bytes([cat, page]))
        self.u.mem_write(PANEL + 0x44, b"\0")
        self.trace = []
        self.call(REPAINT, PANEL, ident)
        return [r[2] for r in self.trace if r[0] == SLOT_PAINT]


@pytest.fixture(scope="module")
def images():
    import fn_release_image as RI
    paths = {mix: page_image(mix) for mix in (FULL, OFF)}
    return {mix: (p, RI.page_live(mix), RI.page_log(mix)) for mix, p in paths.items()}


def fw(images, mix):
    return Fw(images[mix][0])


def test_boot_defaults(images):
    f = fw(images, FULL)
    f.boot()
    assert [f.rec(i) for i in range(57, 61)] == [S.MAGIC << 20, S.PACK_WORD, S.PACK_WORD, GROUPS]
    decl = S.declared()
    for key in IN_FULL:
        assert f.get(V[key]) == decl[key].default, key
    f = fw(images, OFF)
    f.boot()
    f.u.mem_write(SCRATCH, bytes(8))
    assert f.call(GET_VALUE, V["ir_filter.enabled"], SCRATCH) < 0, "the vid of a feature not in the build: no setting"
    f.set(73, 1)
    assert f.get(73) == 1, "a stock ID reads as before"


def test_step_press_text_label(images):
    f = fw(images, FULL)
    f.boot()
    paths = V["dsp_meter.paths"]
    assert f.step(paths, 4) == 1 and f.get(paths) == 2 and f.posted() == [58]
    assert f.rec(58) == S.PACK_WORD | (2 ^ 1) << 1, "only its field of word 58"
    assert f.step(paths, 20) == 0 and f.get(paths) == 2 and f.posted() == [], "clamped at the top: no write"
    assert f.step(paths, -40) == 1 and f.get(paths) == 0
    assert f.get(V["dsp_meter.blocks"]) == 1 and f.get(V["ir_filter.enabled"]) == 1, "the other fields kept"
    f.trace = []
    f.call(RESET, CTX, paths, 1)
    assert f.get(paths) == 1 and f.posted() == [58] and f.rec(58) == S.PACK_WORD
    assert [f.text(paths, k) for k in range(3)] == ["Off", "Meters", "Numbers"] and f.text(paths, 7) == "Numbers"
    assert f.label(paths) == "DSP Meter\nPaths" and f.label(V["look_a.name_entry"]) == "Name Entry\nKeyboard"
    assert f.text(V["look_a.name_entry"], 0) == "Wheel"
    f.u.mem_write(SCRATCH + 0x400, bytes(0x28))
    assert f.call(LIMITS_GET, paths, SCRATCH + 0x400) == 0
    assert struct.unpack("<10I", f.u.mem_read(SCRATCH + 0x400, 0x28))[1:] == (paths, 2, 1, 2, 0, 2, 2, 2, 1)
    f.u.mem_write(SCRATCH + 0x500, b"\xff")
    assert f.call(CLASS, paths, SCRATCH + 0x500) == 0 and f.u.mem_read(SCRATCH + 0x500, 1)[0] == 0


def test_bad_words_read_defaults(images):
    f = fw(images, FULL)
    f.boot()
    f.set(58, 0x12345678)                               # no magic (an old backup, a stray write)
    assert f.get(V["dsp_meter.paths"]) == 1 and f.get(V["ir_filter.enabled"]) == 1
    assert f.step(V["ir_filter.enabled"], -4) == 1 and f.rec(58) == S.PACK_WORD | 1 << 3, "the write starts it again"
    f.set(58, S.PACK_WORD | 2 << 1)                     # paths' field 2: value 3, past Numbers
    assert f.get(V["dsp_meter.paths"]) == 1


def test_repaint_maps_the_pack_word(images):
    f = fw(images, FULL)
    f.boot()
    assert f.repaint(6, 0, 58) == [0, 1], "the meter's page: its two slots"
    assert f.repaint(6, 1, 58) == [0] and f.repaint(6, 1, 59) == []
    f.u.mem_write(PREFS_SLOTS + 2 * 9, struct.pack("<2H", V["look_a.model_list_view"], V["look_a.name_entry"]))
    assert f.repaint(1, 1, 58) == [3, 4], "Look A's switches on Preferences, once its boot code placed them"
    assert f.repaint(1, 0, 73) == [0], "a stock ID as before (Snapshot Edits)"


def test_install_matrix(images):
    f = fw(images, FULL)
    f.boot(install=True)                                # first install from stock: defaults
    assert f.file_now()[58] == S.PACK_WORD and f.rec(60) == GROUPS
    f.boot(OLD_MAIN, install=True)                      # from a build that stored them as plain IDs
    assert [f.get(V[k]) for k in ("dsp_meter.blocks", "dsp_meter.paths", "ir_filter.enabled",
                                  "look_a.model_list_view", "look_a.name_entry")] == [0, 2, 0, 0, 0]
    assert f.rec(57) == S.MAGIC << 20, "no plain ID: an older build carries nothing back"
    old = f.file_now()
    f.boot(old, install=True)                           # install twice
    assert f.file_now() == old
    f.boot({**old, 57: OLD_MAIN[57], 61: 1, 74: 1, 122: 0}, install=True)
    assert f.get(V["dsp_meter.paths"]) == 2, "a word with the magic and its group in marker 2: never copied again"
    no_filter = {57: S.MAGIC << 20 | sum(1 << S.POOL.index(i) for i in (74, 122)), 61: 0, 74: 0, 122: 2}
    f.boot(no_filter, install=True)                     # an older build without the filter: 61 is not its value
    assert f.get(V["ir_filter.enabled"]) == 1 and f.get(V["dsp_meter.paths"]) == 2
    f.boot({58: 7, 60: old[60], 57: OLD_MAIN[57], 122: 0}, install=True)
    assert f.get(V["dsp_meter.paths"]) == 0, "a bad word: the old plain value, whatever marker 2 says"


def test_every_pack_word_is_carried(images):
    """Each ID of the storage order up to the shipped ones, with or without a setting in it yet: its own value over an
    install, the defaults when it has no magic (stock's value, a plain one) and after "Restore Global Settings"."""
    f = fw(images, OFF)
    f.boot()
    assert [f.rec(w) for w in S.PACK_WORDS] == [S.PACK_WORD] * 13
    file = {w: S.PACK_WORD | 0x2A5A5A5 ^ w * 0x8101 for w in S.PACK_WORDS}
    f.boot({**file, 60: GROUPS}, install=True)
    assert {w: f.rec(w) for w in S.PACK_WORDS} == file and f.rec(60) == GROUPS
    for bad in S.PACK_WORDS[2:]:
        f.boot({**file, bad: 1023, 60: GROUPS}, install=True)
        assert {w: f.rec(w) for w in S.PACK_WORDS} == {**file, bad: S.PACK_WORD}
    f.restore()
    assert [f.rec(w) for w in S.PACK_WORDS] == [S.PACK_WORD] * 13
    f.u.mem_write(SCRATCH + 0x800, bytes(0x28))
    for other in (56, *S.SHIPPED_IDS, 126, 128, 133):
        f.u.mem_write(SCRATCH + 0x804, struct.pack("<I", other))
        f.call(LIMITS, SCRATCH + 0x800, until=0x2814EA36)       # (the stock function goes on)


def test_a_setting_works_in_every_pack_word(images):
    """The meter's paths moved to each pack word in turn (its table entry's word byte): step, value, install, reset,
    repaint."""
    vid = V["dsp_meter.paths"]
    for w in S.PACK_WORDS:
        f = fw(images, FULL)                            # (a power-on: no word carried over from the last round)
        table = struct.unpack("<I", f.u.mem_read(LIMITS + 4, 4))[0] - 13    # the module's descriptor
        table += struct.unpack("<I", f.u.mem_read(table + 4, 4))[0] + 7
        n = f.u.mem_read(table + 1, 1)[0]
        entry, = (at for at in range(table + S.HEAD, table + S.HEAD + S.E_SIZE * n, S.E_SIZE)
                  if struct.unpack("<H", f.u.mem_read(at, 2))[0] == vid)
        f.u.mem_write(entry + 2, bytes([w]))
        f.boot()
        assert f.get(vid) == 1 and f.step(vid, 4) == 1 and f.get(vid) == 2 and f.posted() == [w], w
        want = {x: S.PACK_WORD | ((2 ^ 1) << 1 if x == w else 0) for x in S.PACK_WORDS}
        assert {x: f.rec(x) for x in S.PACK_WORDS} == want, w
        assert f.repaint(6, 0, w) == ([0, 1] if w == 58 else [1]), w
        f.boot(f.file_now(), install=True)
        assert f.get(vid) == 2 and {x: f.rec(x) for x in S.PACK_WORDS} == want, w
        f.trace = []
        f.call(RESET, CTX, vid, 1)
        assert f.get(vid) == 1 and f.posted() == [w] and f.rec(w) == S.PACK_WORD, w


def test_build_switch_keeps_shared_values(images):
    """SMNLFIV -> SPMNLV -> SMNLFIV, an install each time: SPMNLV leaves the bits of the two features it lacks, and what
    both have is the same setting in both."""
    full, off = fw(images, FULL), fw(images, OFF)
    full.boot(install=True)
    shared = {"dsp_meter.paths": 4, "dsp_meter.blocks": -4, "look_a.model_list_view": -4, "names.models": 4}
    decl = S.declared()
    own = {k: 4 if decl[k].default == 0 else -4 for k in FILTER_AND_KNOBS}
    for key, d in {**shared, **own}.items():
        assert full.step(V[key], d) == 1, key
    first = full.file_now()
    values = {k: full.get(V[k]) for k in (*shared, *own)}
    assert all(values[k] != decl[k].default for k in own), values
    off.boot(first, install=True)
    for key in own:
        off.u.mem_write(SCRATCH, bytes(8))
        assert off.call(GET_VALUE, V[key], SCRATCH) < 0, key
    assert {w: off.rec(w) for w in S.PACK_WORDS} == {w: first[w] for w in S.PACK_WORDS}
    assert {k: off.get(V[k]) for k in shared} == {k: values[k] for k in shared}
    assert off.step(V["dsp_meter.blocks"], 4) == 1
    full.boot(off.file_now(), install=True)
    assert {k: full.get(V[k]) for k in values} == {**values, "dsp_meter.blocks": 1}
    assert full.rec(60) == GROUPS


def test_same_place_in_every_build(images):
    """A setting's vid, word, field, page order and slot come from the registry, not from the build."""
    tabs = {}
    for mix in (FULL, OFF):
        f = fw(images, mix)
        tab = int(images[mix][1]["fs_tab"], 16)
        n = f.u.mem_read(tab + 1, 1)[0]
        tabs[mix] = {struct.unpack_from("<H", f.u.mem_read(tab + S.HEAD + 16 * k, 16))[0]:
                     bytes(f.u.mem_read(tab + S.HEAD + 16 * k, 16))[:5] for k in range(n)}
    shared = set(tabs[FULL]) & set(tabs[OFF])
    assert V["dsp_meter.paths"] in shared and all(tabs[FULL][v] == tabs[OFF][v] for v in shared)
    assert all("0xcd dsp_meter.paths" in images[mix][2] for mix in (FULL, OFF))


def test_hx_edit_set_on_a_vid_changes_nothing(images):
    f = fw(images, FULL)
    f.boot()
    before = bytes(f.u.mem_read(RECORDS, 0x28 * 0x89))
    f.u.mem_write(SCRATCH, bytes([2, 0, 0, 0]) + struct.pack("<I", 0))
    assert f.call(SETTER, CTX, V["dsp_meter.paths"], SCRATCH, 5) < 0
    assert bytes(f.u.mem_read(RECORDS, 0x28 * 0x89)) == before
    f.u.mem_write(SCRATCH, bytes([2, 0, 0, 0]) + struct.pack("<I", S.PACK_WORD | 3 << 1))
    f.trace = []
    assert f.call(SETTER, CTX, 58, SCRATCH, 5) >= 0 and f.posted() == [58] and f.get(V["dsp_meter.paths"]) == 2


def test_restore_global_settings(images):
    f = fw(images, FULL)
    f.boot(install=True)
    assert f.step(V["dsp_meter.paths"], 4) == 1
    f.restore()
    assert f.rec(58) == S.PACK_WORD and f.get(V["dsp_meter.paths"]) == 1 and f.rec(60) == GROUPS


def test_the_editors_table(images):
    """The blob HX Edit Unbound's identify reply carries ("set"), found as the info module finds it, read back."""
    blobs = {}
    for mix in (FULL, OFF):
        f = fw(images, mix)
        blobs[mix] = S.read_blob(lambda va, n: bytes(f.u.mem_read(va, n)))
    b = blobs[FULL]
    assert b["format"] == S.FORMAT and b["groups"] == [g for g in S.GROUPS if g != "key_listen"]
    pages = [(t, list(v)) for t, v in b["pages"]]
    assert pages[:2] == [("Unbound: DSP Meter", [0xCC, 0xCD]), ("Unbound: IR Filter", [0xCE])] and PICTURES in pages
    e = {x["vid"]: x for x in b["entries"]}
    assert e[0xCD]["label"] == "DSP Meter\nPaths" and e[0xCD]["choices"] == ["Off", "Meters", "Numbers"]
    assert (e[0xCD]["word"], e[0xCD]["lsb"], e[0xCD]["width"], e[0xCD]["default"]) == (58, 1, 2, 1)
    assert e[0xCF]["label"] == "Model List\nView" and e[0xCF]["shown"]
    assert e[0xCE]["shown"] and e[0xCE]["group"] == "ir_filter"
    i = {x["vid"]: x for x in blobs[OFF]["entries"]}
    lacks = {V[k] for k in FILTER_AND_KNOBS}
    assert [(t, list(v)) for t, v in blobs[OFF]["pages"]] == [p for p in pages if not lacks & set(p[1])]
    assert blobs[OFF]["groups"] == [g for g in S.GROUPS if g not in ("ir_filter", "version_knob", "key_listen")]
    assert i[0xCE]["label"] is None and not i[0xCE]["shown"] and i[0xCE]["legacy"] == 61, "the filter's: old value only"


# An older build: the settings stored as plain IDs (61, 74, 122) under marker 57, from a checkout of the code before the
# pack words (HX_FLOOR_OLD: its root, e.g. a worktree of the commit before them). Its main program runs in the same
# harness: its fs_keep / fs_limits on the same hook sites, the stock GET_VALUE reading its plain IDs.
OLD_IDS = (57, 61, 74, 122)
OLD_DEFAULTS = {61: 1, 74: 1, 122: 1}                  # the older build's defaults (filter On, blocks Off, paths Meters)
STOCK_FREED = {61: 0, 74: 1, 122: 1, 118: 1, 119: 1}   # what a new build's file holds there: the stock defaults
NOT_RESTORED = {21, 28, 29, 64, 74, 78, *range(118, 126), 132}   # HX Edit's backup leaves these out (GLOBAL_SETTINGS.md)


def restore_backup(f, now, backup):
    """HX Edit restoring `backup` on a unit whose file is `now`: every ID but NOT_RESTORED takes the backup's value."""
    f.boot({**now, **{i: v for i, v in backup.items() if i not in NOT_RESTORED}})


@pytest.fixture(scope="module")
def old_image(tmp_path_factory):
    root = os.environ.get("HX_FLOOR_OLD")
    if not root:
        pytest.skip("HX_FLOOR_OLD (a checkout of the code before the pack words) is not set")
    tmp = tmp_path_factory.mktemp("old")
    env = dict(os.environ)
    env.update(__import__("re").findall(r'(\w+): "([^"]*)"', WORKER.split("var BASE_ENV")[1].split("};")[0]))
    env.update(NAM_DSP_OPT="1", NAM_DSP_METER="1", NAM_IR_FILTER="1", NAM_STAGE_DIR=str(tmp / "stage"))
    for k in ("NAM_NAMES", "NAM_SPLASH", "METRONOME", "BROWSE", "NAM_PC_VOLUME"):
        env.pop(k, None)
    out = tmp / "old.hxf"
    r = subprocess.run([sys.executable, str(Path(root) / "helix-floor" / "floor" / "build_floor2.py"),
                        os.environ["HX_FLOOR_HXF"], "-o", str(out)], env=env, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "settings" in r.stdout and "61" in r.stdout, "not an older build with the meter and filter settings"
    return out


def new_file(mi):
    """SMNLFIV after an install, the meter and filter changed on the knob: its settings file (freed IDs as stock left them)."""
    mi.boot(install=True)
    for key, d in (("dsp_meter.paths", 4), ("dsp_meter.blocks", -4), ("ir_filter.enabled", -4)):
        assert mi.step(V[key], d) == 1
    return {**mi.file_now(), **STOCK_FREED}


def test_downgrade_by_install(images, old_image):
    """New file -> an older build's install: its moved settings start at their defaults (never the pack word's bits)."""
    new, o = new_file(fw(images, FULL)), Fw(old_image)
    o.boot(new, install=True, ids=OLD_IDS)
    assert {i: o.get(i) for i in OLD_DEFAULTS} == OLD_DEFAULTS
    assert o.rec(57) >> 20 == S.MAGIC and o.rec(57) & 0xFFFFF, "the older build's own marker, its IDs listed"
    mi = fw(images, FULL)                               # and up again: the older build's values are copied
    o.step(122, 4)
    mi.boot(o.file_now(), install=True)
    assert mi.get(V["dsp_meter.paths"]) == 2 and mi.get(V["ir_filter.enabled"]) == 1


def test_new_backup_on_an_old_build(images, old_image):
    """HX Edit restoring a new build's backup on an older build: the plain IDs get stock values, each in its range (the
    filter Off, as a stock backup gives); the pack words are IDs the older build never reads; its next install carries
    nothing (marker 57 without IDs) and starts at the defaults."""
    new, o = new_file(fw(images, FULL)), Fw(old_image)
    o.boot({}, install=True, ids=OLD_IDS)
    o.step(122, 4)                                      # the older build's own value, which the restore leaves alone
    restore_backup(o, {i: o.rec(i) for i in OLD_IDS}, new)
    assert {i: o.get(i) for i in OLD_DEFAULTS} == {61: 0, 74: 1, 122: 2}
    o.boot(o.file_now(), install=True, ids=OLD_IDS)
    assert {i: o.get(i) for i in OLD_DEFAULTS} == OLD_DEFAULTS


def test_old_backup_on_the_new_build(images):
    """An older build's backup restored on the new one: 58..60 come back as the older file had them (the stock defaults:
    1023, 0, 1023): no magic, so every vid reads its default; nothing else is read from the plain IDs until an install."""
    mi = fw(images, FULL)
    mi.boot(install=True)
    mi.boot({**OLD_MAIN, 58: 1023, 59: 0, 60: 1023})
    assert {k: mi.get(V[k]) for k in IN_FULL} == {k: S.declared()[k].default for k in IN_FULL}


def test_old_backup_then_knob_then_install(images):
    """An older build's backup restored on the new one (57 with its IDs, 58..60 the stock values, 61 the backup's), then
    the knob changes a setting: the next install keeps the knob's value (the word has the magic again), never the plain
    IDs' values."""
    mi = fw(images, FULL)
    mi.boot(install=True)
    now = {**mi.file_now(), **STOCK_FREED}
    restore_backup(mi, now, {**OLD_MAIN, 58: 1023, 59: 0, 60: 1023, 61: 1})
    assert mi.step(V["dsp_meter.paths"], 4) == 1 and mi.step(V["ir_filter.enabled"], -4) == 1
    after = [mi.get(V[k]) for k in ("dsp_meter.paths", "ir_filter.enabled")]
    assert after == [2, 0]
    mi.boot({**now, **mi.file_now()}, install=True)
    assert [mi.get(V[k]) for k in ("dsp_meter.paths", "ir_filter.enabled")] == after
