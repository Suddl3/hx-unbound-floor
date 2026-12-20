"""settings: the Unbound category's hooks in m4/settings.s, run in unicorn (Thumb) with the firmware's side stubbed.

Each hook is entered as its trampoline enters it, with the registers and stack the stock code has there; every stock
function it calls is a stub that records the call and returns; the run ends where the hook goes back into the stock code,
which is checked with the registers and stack the stock code expects there."""
import os
import struct
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings as S  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC)

BASE = 0x1001E000
STACK = 0x20008000
DATA, INSP = 0x20002000, 0x20003000          # the menu's data block, the knob panel's (inspector) data
MENU = 0x2818884C                            # the menu's widgets where the firmware has them (settings.s MENU)
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
        UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)
STUBS = {0x2808EE38: "lock", 0x2808EE44: "unlock", 0x2808E604: "set_image", 0x2808E080: "set_colour",
         0x2808E4E0: "erase_image", 0x2808DE50: "erase_label", 0x2808E56C: "paint_image", 0x2808DE84: "paint_label",
         0x2808E4C4: "invalidate_image", 0x2808DE24: "invalidate_label", 0x2808E78C: "image_init",
         0x2808E678: "image_pos", 0x2808E6F4: "image_anchor", 0x2808E200: "label_init", 0x2808E008: "label_pos",
         0x2808E0B0: "label_font", 0x2808E140: "label_anchor", 0x2808E198: "label_buffer", 0x280C2DA4: "slot_paint",
         0x280CD274: "set_title", 0x2808DF40: "set_text", 0x280C2CD8: "slot_id"}
ENDS = {0x280C3F82, 0x2808A060, 0x280C3B48, 0x280C3B34, 0x280C375E, 0x280C3790,
        0x280C3230, 0x280C3560, 0x280C2F5E, 0xDEAD0000}
TURN = (0x280C3BB6, 0x280C3BA4, 0x280C3B92, 0x280C3B80, 0x280C3B6E, 0x280C3B38)
PRESS = (0x280C3794, 0x280C37A6, 0x280C37B8, 0x280C37CA, 0x280C37DC, 0x280C374E)
REPAINT = (0x280C323C, 0x280C327C, 0x280C32EA, 0x280C328A, 0x280C32BA, 0x280C3210)
STOCK_TITLES = 0x280C3EBC
ENDS |= set(TURN) | set(PRESS) | set(REPAINT)          # the stock cases the hooks hand categories 0..5 to


def feature(name, group, n, title, word, vid0):
    """A made-up feature (its settings in `group`, one of GROUPS): the module, and its n table entries, each a bit of
    pack word `word`, on vids vid0.. and slots 0.."""
    m = types.ModuleType(name)
    m.ENABLED, m.SETTINGS_TITLE = True, title
    m.SETTINGS = tuple(S.Setting(f"{group}.{name}{k}", ("T", str(k)), ("A", "B")) for k in range(n))
    return m, [S.Entry(x, S.Place(x.key, group, word, k, 1, vid0 + k, k), True) for k, x in enumerate(m.SETTINGS)]


ALPHA, E_ALPHA = feature("alpha", "dsp_meter", 2, "Alpha", 58, 0xE0)
BETA, E_BETA = feature("beta", "ir_filter", 7, "Beta", 59, 0xE8)
ENTRIES = tuple(E_ALPHA + E_BETA)
PAGES = S.unbound_pages([ALPHA, BETA], ENTRIES)     # Alpha, Beta, Beta (2)
PREFS_PAGE = [S.EMPTY, S.EMPTY, S.EMPTY, 0xE0, 0xE9, S.EMPTY]     # a stock category's page showing vids of both words


class Machine:
    def __init__(self):
        code, self.syms = S.build(ENTRIES, 0, PAGES, BASE, [4, 2, 2, 1, 1, 1])
        self.code = code
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((BASE, 0x2000), (0x20000000, 0x10000), (0x28080000, 0x10000), (0x280C0000, 0x20000),
                           (0x28180000, 0x10000), (0xDEAD0000, 0x1000)):
            u.mem_map(base, size)
        u.mem_write(BASE, code)
        u.reg_write(UC_ARM_REG_C1_C0_2, u.reg_read(UC_ARM_REG_C1_C0_2) | 0xF << 20)
        u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        for k in range(6):                                  # the stock title strings' pointers
            u.mem_write(STOCK_TITLES + 4 * k, struct.pack("<I", 0x280C3DBC + 0x10 * k))
        self.calls = []
        for at in STUBS:
            u.hook_add(UC_HOOK_CODE, self._stub, begin=at, end=at + 1)
        self.end = None
        for at in ENDS:
            u.hook_add(UC_HOOK_CODE, self._end, begin=at, end=at + 1)

    def _stub(self, u, addr, size, _):
        lr = u.reg_read(UC_ARM_REG_LR)
        if not BASE <= lr < BASE + len(self.code):          # a tail call out of the hook: where it goes back to
            return self._end(u, addr, size, _)
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
        sp = u.reg_read(UC_ARM_REG_SP)
        assert sp % 8 == 0, f"{STUBS[addr]}: sp {sp:#x} not 8-byte aligned at the call"
        ret = 0
        if STUBS[addr] == "slot_id":                        # the stock slot lookup (fs_slot's trampoline is on it)
            cat, page = self.u.mem_read(r[0] + 0xA, 2)
            ret = PAGES[page][1][r[1]] if cat == 6 else PREFS_PAGE[r[1]]
        else:
            self.calls.append((STUBS[addr], *r))
        u.reg_write(UC_ARM_REG_R0, ret)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _end(self, u, addr, size, _):
        self.end = (addr, {r: u.reg_read(r) for r in REGS + (UC_ARM_REG_SP, UC_ARM_REG_LR)})
        u.emu_stop()

    def run(self, sym, regs, sp=STACK, lr=0xDEAD0001):
        u = self.u
        for k, r in enumerate(REGS):
            u.reg_write(r, regs.get(r, 0x1110 + k))
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_LR, lr)
        self.calls, self.end = [], None
        u.emu_start((BASE + self.syms[sym]) | 1, 0, count=5000)
        assert self.end, "the hook did not go back to the stock code"
        return self.end

    def sym(self, name):
        return BASE + self.syms[name]

    def cstr(self, va):
        return bytes(self.u.mem_read(va, 64)).split(b"\0")[0].decode()


def test_slot_to_id_cat6():
    m = Machine()
    want = [p[1] for p in PAGES]
    for page in range(4):
        m.u.mem_write(INSP + 0xA, bytes([6, page]))
        for slot in range(6):
            (at, r) = m.run("fs_slot", {UC_ARM_REG_R0: INSP, UC_ARM_REG_R1: slot, UC_ARM_REG_R3: 6}, lr=0xDEAD0001)
            assert at == 0xDEAD0000 and r[UC_ARM_REG_R0] == (want[page][slot] if page < 3 else S.EMPTY), (page, slot)
    (at, r) = m.run("fs_slot", {UC_ARM_REG_R0: INSP, UC_ARM_REG_R1: 0, UC_ARM_REG_R3: 7})
    assert r[UC_ARM_REG_R0] == S.EMPTY


def test_knob_turn_press_unbound():
    m = Machine()
    m.u.mem_write(INSP + 0xA, bytes([6, 1]))                  # Beta's first page
    for knob in range(6):
        at, r = m.run("fs_turn", {UC_ARM_REG_R0: 0x20004000, UC_ARM_REG_R1: INSP, UC_ARM_REG_R2: 6, UC_ARM_REG_R3: knob})
        assert at == 0x280C3B48 and r[UC_ARM_REG_R4] == PAGES[1][1][knob] and r[UC_ARM_REG_R0] == 0x20004000
        assert r[UC_ARM_REG_SP] == STACK
        at, r = m.run("fs_press", {UC_ARM_REG_R0: INSP, UC_ARM_REG_R1: knob, UC_ARM_REG_R3: 6, UC_ARM_REG_R4: INSP})
        assert at == 0x280C375E and r[UC_ARM_REG_R5] == PAGES[1][1][knob] and r[UC_ARM_REG_R4] == INSP
        assert r[UC_ARM_REG_SP] == STACK
    for cat in range(6):                                       # the stock categories: the stock switch's cases
        m.u.mem_write(INSP + 0xA, bytes([cat, 0]))
        assert m.run("fs_turn", {UC_ARM_REG_R1: INSP, UC_ARM_REG_R2: cat})[0] == TURN[cat]
        assert m.run("fs_press", {UC_ARM_REG_R0: INSP, UC_ARM_REG_R3: cat})[0] == PRESS[cat]
    assert m.run("fs_turn", {UC_ARM_REG_R1: INSP, UC_ARM_REG_R2: 7})[0] == 0x280C3B34
    assert m.run("fs_press", {UC_ARM_REG_R0: INSP, UC_ARM_REG_R3: 7})[0] == 0x280C3790


def painted(m):
    """The slots painted, each between the widget lock and unlock."""
    names = [c[0] for c in m.calls]
    assert names == ["lock", "slot_paint", "unlock"] * (len(names) // 3), m.calls
    assert all(c[1] == INSP for c in m.calls[1::3])
    return [c[2] for c in m.calls[1::3]]


def test_repaint_cat6():
    m = Machine()
    m.u.mem_write(INSP + 0xA, bytes([6, 2]))                  # Beta (2): its one setting in slot 0
    sp = STACK - 16                                            # the stock push {r3, r4, r5, lr}
    ident = PAGES[2][1][0]
    at, r = m.run("fs_repaint", {UC_ARM_REG_R3: 6, UC_ARM_REG_R4: INSP, UC_ARM_REG_R5: ident}, sp=sp)
    assert at == 0x280C3230 and r[UC_ARM_REG_SP] == sp and r[UC_ARM_REG_R4] == INSP
    assert painted(m) == [0]
    at, r = m.run("fs_repaint", {UC_ARM_REG_R3: 6, UC_ARM_REG_R4: INSP, UC_ARM_REG_R5: 118}, sp=sp)
    assert at == 0x280C3230 and not m.calls, "an ID not on this page: nothing painted"
    for cat in range(6):
        assert m.run("fs_repaint", {UC_ARM_REG_R3: cat, UC_ARM_REG_R4: INSP}, sp=sp)[0] == REPAINT[cat]
    assert m.run("fs_repaint", {UC_ARM_REG_R3: 7, UC_ARM_REG_R4: INSP}, sp=sp)[0] == 0x280C3560


def test_repaint_pack_word():
    """A posted pack word (the setter posts the word's ID, not a vid): every slot on the page, in any category, showing a
    vid of that word."""
    m = Machine()
    sp = STACK - 16
    for cat, page, word, want in ((6, 0, 58, [0, 1]), (6, 0, 59, []), (6, 1, 59, list(range(6))), (6, 1, 58, []),
                                  (6, 2, 59, [0]), (1, 1, 58, [3]), (1, 1, 59, [4])):
        m.u.mem_write(INSP + 0xA, bytes([cat, page]))
        at, r = m.run("fs_repaint", {UC_ARM_REG_R3: cat, UC_ARM_REG_R4: INSP, UC_ARM_REG_R5: word}, sp=sp)
        assert at == 0x280C3230 and r[UC_ARM_REG_SP] == sp and r[UC_ARM_REG_R4] == INSP, (cat, page, word)
        assert r[UC_ARM_REG_R6] == 0x1116, "r6 kept"
        assert painted(m) == want, (cat, page, word, m.calls)


def test_title_per_page():
    m = Machine()
    for page, (title, _) in enumerate(PAGES):
        m.u.mem_write(INSP + 0xA, bytes([6, page]))
        at, r = m.run("fs_title", {UC_ARM_REG_R2: 6, UC_ARM_REG_R6: INSP})
        assert at == 0x280C2F5E and m.calls[0][0] == "set_title" and m.cstr(m.calls[0][1]) == title
    m.u.mem_write(INSP + 0xA, bytes([2, 0]))
    m.run("fs_title", {UC_ARM_REG_R2: 2, UC_ARM_REG_R6: INSP})
    assert m.calls == [("set_title", 0x280C3DBC + 0x20, m.calls[0][2], 2)], m.calls
    # the 7-entry arrays the stock code reads through re-pointed literals
    t7 = m.sym("fs_titles7")
    assert list(struct.unpack("<6I", m.u.mem_read(t7, 24))) == list(S.STOCK_TITLE_PTRS)
    assert m.cstr(struct.unpack("<I", m.u.mem_read(t7 + 24, 4))[0]) == "Unbound"
    assert list(struct.unpack("<7I", m.u.mem_read(m.sym("fs_counts7"), 28))) == [4, 2, 2, 1, 1, 1, 3]
    assert list(struct.unpack("<7I", m.u.mem_read(m.sym("fs_icons7"), 28))) == [381, 477, 447, 427, 418, 397, 435]


def test_seventh_widgets_outside_block():
    m = Machine()
    sp = STACK - 36                                            # the stock push.w {r4-fp, lr}
    m.u.mem_write(sp, struct.pack("<9I", *range(0x60, 0x69)))
    at, r = m.run("fs_init7", {UC_ARM_REG_R0: 0x20002400, UC_ARM_REG_R1: 0x20002500, UC_ARM_REG_R2: 9}, sp=sp)
    assert at == 0x2808DF40 and r[UC_ARM_REG_SP] == STACK and r[UC_ARM_REG_LR] == 0x68, "the replayed pop, then a tail call"
    assert [r[x] for x in REGS[4:]] == list(range(0x60, 0x68)), "r4-fp as the replayed pop left them"
    assert (r[UC_ARM_REG_R0], r[UC_ARM_REG_R1], r[UC_ARM_REG_R2]) == (0x20002400, 0x20002500, 9), "the replayed call's args"
    w = m.sym("fs_w7")
    img, lbl = w, w + S.W7_LABEL
    names = [c[0] for c in m.calls]
    assert names == ["image_init", "image_pos", "image_anchor", "set_image", "label_init", "label_pos", "label_font",
                     "set_colour", "label_anchor", "label_buffer", "set_text"], names
    assert m.calls[0][1:3] == (img, img + 0x24) and m.calls[1][1:] == (img, 490, 249) and m.calls[2][1:3] == (img, 4)
    assert m.calls[3][1:3] == (img, 690) and m.calls[4][1:3] == (lbl, lbl + 0x30) and m.calls[5][1:] == (lbl, 490, 283)
    assert m.calls[7][1:3] == (lbl, 0x666666) and m.calls[8][1:3] == (lbl, 1) and m.calls[9][1:3] == (lbl, lbl + 0x58)
    assert m.calls[10][1] == lbl and m.cstr(m.calls[10][2]) == "Unbound" and m.calls[10][3] == 7
    assert not (DATA <= img < DATA + 0x55C), "outside the packed menu block"
    assert BASE <= w and w + S.W7_SIZE <= BASE + len(m.code), "inside the module"
    assert m.cstr(m.sym("fs_ub_name")) == "Unbound"


def test_make7_callable_and_clears():
    """fs_make7 (what fs_init7 runs; the live install calls it) clears the widgets' RAM first, as the stock init clears
    its block, then makes them with the same calls."""
    m = Machine()
    w = m.sym("fs_w7")
    m.u.mem_write(w, b"\xa5" * S.W7_SIZE)
    at, r = m.run("fs_make7", {UC_ARM_REG_R4: 0x44, UC_ARM_REG_R5: 0x55, UC_ARM_REG_R6: 0x66})
    assert at == 0xDEAD0000 and r[UC_ARM_REG_SP] == STACK
    assert (r[UC_ARM_REG_R4], r[UC_ARM_REG_R5], r[UC_ARM_REG_R6]) == (0x44, 0x55, 0x66), "callee-saved kept"
    assert bytes(m.u.mem_read(w, S.W7_SIZE)) == bytes(S.W7_SIZE), "cleared (the stubs write nothing)"
    assert [c[0] for c in m.calls][:2] == ["image_init", "image_pos"] and m.calls[-1][0] == "set_text"


def test_hilite_index6():
    m = Machine()
    at, r = m.run("fs_hilite", {UC_ARM_REG_R4: DATA, UC_ARM_REG_R5: 6, UC_ARM_REG_R6: 1})
    w = m.sym("fs_w7")
    assert at == 0x280C3F82 and r[UC_ARM_REG_R4] == DATA and r[UC_ARM_REG_SP] == STACK
    assert [c[:3] for c in m.calls] == [m.calls[0][:3], ("set_image", DATA + 0xFC + 0x24, 694),
                                        ("set_colour", DATA + 0x2C4 + 0x30, 0x666666), ("set_image", w, 691),
                                        ("set_colour", w + S.W7_LABEL, 0xFFFFFF), m.calls[5][:3]]
    assert m.calls[0][0] == "lock" and m.calls[5][0] == "unlock"
    m.run("fs_hilite", {UC_ARM_REG_R4: DATA, UC_ARM_REG_R5: 0, UC_ARM_REG_R6: 6})
    assert [c[:3] for c in m.calls[1:5]] == [("set_image", w, 690), ("set_colour", w + S.W7_LABEL, 0x666666),
                                             ("set_image", DATA + 0xFC, 683), ("set_colour", DATA + 0x2C4, 0xFFFFFF)]


def test_paint_and_show_seventh():
    m = Machine()
    w = m.sym("fs_w7")
    sp = STACK - 32                                            # the paint's push.w {r4-sl, lr}
    m.u.mem_write(sp, struct.pack("<8I", *range(0x40, 0x48)))
    at, r = m.run("fs_paint7", {UC_ARM_REG_R4: 0x20005000, UC_ARM_REG_R9: DATA}, sp=sp)
    assert at == 0x2808EE44, "tail call to the stock unlock"
    assert [c[:3] for c in m.calls] == [("erase_image", 0x20005000, 0x20005000), ("erase_label", 0x20005000, 0x20005000),
                                        ("paint_image", 0x20005000, 0x20005000), ("paint_label", 0x20005000, 0x20005000)]
    assert [c[3] for c in m.calls] == [w, w + S.W7_LABEL, w, w + S.W7_LABEL]
    assert r[UC_ARM_REG_SP] == STACK and r[UC_ARM_REG_R4] == 0x40 and r[UC_ARM_REG_LR] == 0x47, "the replayed pop"
    # the show handler's end: the widgets placed in column 2, row 1 as the menu's own there are (category 2's x,
    # category 4's y), only when they are elsewhere; then invalidated
    def neighbours(x, y, name_y):
        m.u.mem_write(MENU + 0xFC + 2 * 0x24 + 0xC, struct.pack("<i", x))
        m.u.mem_write(MENU + 0xFC + 4 * 0x24 + 0x10, struct.pack("<i", y))
        m.u.mem_write(MENU + 0x2C4 + 2 * 0x30 + 8, struct.pack("<i", x))
        m.u.mem_write(MENU + 0x2C4 + 4 * 0x30 + 0xC, struct.pack("<i", name_y))

    m.u.mem_write(w + 0xC, struct.pack("<2i", 490, 249))       # as fs_make7 placed them (the stubs place nothing)
    m.u.mem_write(w + S.W7_LABEL + 8, struct.pack("<2i", 490, 283))
    for (x, y, name_y), moved in (((490, 249, 283), False), ((497, 218, 252), True)):   # the stock grid; Look A's
        neighbours(x, y, name_y)
        sp = STACK - 24                                        # the show handler: push {r4-r6, lr} + sub sp, #8
        m.u.mem_write(sp + 8, struct.pack("<4I", 0x54, 0x55, 0x56, 0x57E))
        at, r = m.run("fs_show7", {UC_ARM_REG_R1: 1, UC_ARM_REG_R4: DATA}, sp=sp)
        assert at == 0x2808A060 and (r[UC_ARM_REG_R0], r[UC_ARM_REG_R1]) == (1, 1)
        assert r[UC_ARM_REG_SP] == STACK and r[UC_ARM_REG_R4] == 0x54 and r[UC_ARM_REG_LR] == 0x57E
        assert r[UC_ARM_REG_R5] == 0x55 and r[UC_ARM_REG_R6] == 0x56, "r4-r6 as the replayed pop left them"
        placed = [("image_pos", w, x, y), ("label_pos", w + S.W7_LABEL, x, name_y)] if moved else []
        assert [c[:4] for c in m.calls[:len(placed)]] == placed, m.calls
        assert [c[:2] for c in m.calls[len(placed):]] == [("invalidate_image", w), ("invalidate_label", w + S.W7_LABEL)]


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
print("settings tab hooks: OK")
