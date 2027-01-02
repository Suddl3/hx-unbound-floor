"""A NAM block made by the Version knob or by a pick in the NAM list is on its capture from its first moment: the image's own
code (version_knob.s vk_keep and vk_defs, amp_list.s al_assign) with the stock's model core in unicorn. Made on the model's
default number and set after, the block plays another capture until the number reaches the DSP. What it cannot show is the
sound.

    HX_FLOOR_HXF=stock.hxf AMPLIST_BROWSE_HXF=image.hxf python -m pytest test_nam_number.py

(an image with the NAM list, its captures by name, and the Version knob)
"""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "auto")]
IMAGE = os.environ.get("AMPLIST_BROWSE_HXF") or ""
if not (os.environ.get("HX_FLOOR_HXF") and os.path.isfile(IMAGE)):
    pytest.skip("HX_FLOOR_HXF and AMPLIST_BROWSE_HXF (a built image) not set", allow_module_level=True)
pytest.importorskip("unicorn")
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R12  # noqa: E402

import amp_list as AL  # noqa: E402
import nam_store as NS  # noqa: E402
import settings  # noqa: E402
import test_browse_picker as T  # noqa: E402
import version_knob as VK  # noqa: E402

LITE, L16, L14, PEDAL, FULL, ENGINE = 380, 516, 572, 768, 383, 517
AT, OUT, RECORD = T.SCRATCH + 0x300, T.SCRATCH + 0x320, T.SCRATCH + 0x200
GET_PARAM, AFTER_DEFS = 0x2813AAB8, 0x28148958          # (the assignment, right after its question for the saved defaults)
VERSIONS = 0x3E                                         # a number's places: every version
# number: (kind, the places of its versions): 1 and 9 a Full with an A2 Lite, 8 with a Pedal too, 4 an A2 Lite, 5 a Pedal
CAPTURES = {2: (0, 0), 4: (1, 0), 5: (2, 0), 8: (0, 0x12), 9: (0, 0x02)}


class Floor:
    def __init__(self):
        self.rig = T.Picking(IMAGE, plain=True)
        self.mu, self.saved, self.asked, self.made = self.rig.mu, None, [], []
        self.knob, self.knob_syms = VK.HOME, VK.load()[1]
        syms = AL.load()[1]
        stub = struct.unpack("<I", self.read(AL.ASSIGN_WORD, 4))[0] & ~1
        self.list = stub - syms["al_assign"]
        self.data = self.list + syms["al_data"]
        self.mu.hook_add(UC_HOOK_CODE, self._defaults, begin=VK.USER_DEFS, end=VK.USER_DEFS)
        self.mu.hook_add(UC_HOOK_CODE, self._made, begin=AFTER_DEFS, end=AFTER_DEFS)
        # this rig's call counts as one of the list's own callers
        self.mu.hook_add(UC_HOOK_CODE, lambda u, a, s, _: self.rig.put(self.data + AL.D["RET4"], u.reg_read(UC_ARM_REG_LR)),
                         begin=stub, end=stub)
        for a, v in ((NS.SB, NS.FN6C_MAGIC), (NS.SB + NS.SB_OFF["TREADY"], 1), (0x2818C21C, 1), (0x28175358, 0),
                     (AL.FOLDER_CNT, 5)):               # the last: the boot stub's hide_engine
            self.rig.put(a, v)
        self.mu.mem_write(0x28185321, b"\x01")          # the app started
        self.store({n: CAPTURES.get(n) for n in range(1, NS.NCAP + 1)})
        place = settings.registry("version_knob.auto_max")      # "Auto NAM / Largest" A2 Full: a pick tries every version
        self.rig.put(settings.RECORDS + settings.RECORD * place.word + settings.VALUE, settings.PACK_WORD | 1 << place.lsb)
        assert self.rig.quiet(self.list + syms["al_fill"]) == 1
        items = struct.unpack("<I", self.read(AL.FOLDER_PTR, 4))[0]
        self.entries = {}
        for i in range(struct.unpack("<I", self.read(AL.FOLDER_CNT, 4))[0]):
            e = self.read(items + AL.ISIZE * i, AL.ISIZE)
            if e[0x2A:0x2C] == bytes(AL.TAG):
                self.entries[e[0x29]] = (i, struct.unpack_from("<H", e, 0xC)[0])
        assert sorted(self.entries) == sorted(CAPTURES)

    def read(self, at, n):
        return bytes(self.mu.mem_read(at, n))

    def store(self, captures):
        for n, c in captures.items():
            kind, places = c or (0, 0)
            word = NS.TITLE_TAG << 24 | 1 << 8 | NS.TITLE_STATE["NAMED" if c else "EMPTY"] | kind << 2
            self.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1),
                              struct.pack("<I", word) + (b"Cap %d" % n if c else b"").ljust(59, b"\0") + bytes([places]))

    def _defaults(self, u, *_):
        self.buffer = u.reg_read(UC_ARM_REG_R1)
        self.asked.append(u.reg_read(UC_ARM_REG_R0))
        if self.saved:
            u.mem_write(self.buffer, self.saved)

    def _made(self, u, *_):
        r = bytes(u.mem_read(self.buffer, 0x3A))
        self.made.append((struct.unpack_from("<I", r, 6)[0], struct.unpack_from("<I", r, 19)[0]) if r[0] == 6 else None)

    def clear(self):
        self.saved = None
        for g in self.blocks():
            self.rig.quiet(T.CLEAR, 0, g)
        self.rig.flush()
        self.asked.clear()
        self.made.clear()

    def record(self, g):
        self.mu.mem_write(RECORD, bytes(0x100))
        r = self.rig.ask(T.BLOCK_RECORD, 0, g, RECORD, 0x122)
        return None if r >> 31 or self.read(RECORD, 1) != b"\x06" else self.read(RECORD, 0x3A)

    def blocks(self):
        """{the block: its model's preset id}"""
        return {g: struct.unpack_from("<I", r, 6)[0] for g in range(1, 40) for r in [self.record(g)] if r}

    def values(self, g=1):
        return [struct.unpack_from("<I", self.record(g), 19 + 5 * k)[0] for k in range(8)]

    def place(self, pid, g=1, values=None):
        """The stock's assignment; values the 8 the block gets (as saved defaults)."""
        if values:
            self.saved = saved(pid, values)
        self.mu.mem_write(AT, struct.pack("<BII", 0, pid, 0xFFFFFFFF) + bytes(16))
        r = self.rig.quiet(T.ASSIGN, 0, g, AT)
        self.rig.flush()
        self.saved = None
        self.asked.clear()
        self.made.clear()
        return r

    def version(self, pid):
        """The Version knob's change of block 1 to pid."""
        self.mu.mem_write(self.knob + self.knob_syms["vk_tgt"], struct.pack("<I", pid))
        self.mu.mem_write(AT, struct.pack("<BII", 0, pid, 0xFFFFFFFF) + bytes(16))
        self.mu.reg_write(UC_ARM_REG_R12, 0x28148A8D)
        r = self.rig.quiet(self.knob + self.knob_syms["vk_keep"], 0, 1, AT, 1)
        self.rig.flush()
        return r

    def pick(self, number, g=1):
        """A press on the capture's entry in the NAM list."""
        i, pid = self.entries[number]
        self.mu.mem_write(AT, struct.pack("<BIIBBB", 0, pid, 0xFFFFFFFF, 0, 0, 0) + struct.pack("<BBBBI", 12, 2, 0, 0, i)
                          + bytes(16))
        r = self.rig.quiet(T.ASSIGN, 0, g, AT)
        self.rig.flush()
        return r

    def handed_over(self):
        return [struct.unpack("<I", self.read(a, 4))[0] for a in (self.knob + self.knob_syms["vk_give"], self.data + AL.D["GIVE"])]


def f32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def saved(pid, values):
    return (struct.pack("<BiBIi", 6, -1, 0, pid, -1) + bytes((0x11, 1, 8, 8))
            + b"".join(struct.pack("<BI", t, v) for t, v in zip((2, 3, 3, 3, 3, 3, 3, 1), values)))


KNOBS = [9] + [f32(x) for x in (.1, .2, .7, .4, .6, .9)] + [1]
HALF = [f32(.5)] * 6 + [0]


@pytest.fixture(scope="module")
def started():
    return Floor()


@pytest.fixture
def floor(started):
    started.store({n: CAPTURES.get(n) for n in range(1, NS.NCAP + 1)})
    started.clear()
    yield started
    assert started.handed_over() == [0, 0]              # nothing left for the next assignment


@pytest.mark.parametrize("was, to", [(LITE, L16), (L16, L14), (L14, LITE), (LITE, PEDAL), (PEDAL, LITE), (LITE, FULL), (FULL, LITE)])
def test_version_change_starts_on_the_number_with_its_knobs(floor, was, to):
    floor.store({9: (0, VERSIONS)})
    assert floor.place(was, values=KNOBS) == 0 and floor.values() == KNOBS
    assert floor.version(to) == 0
    assert floor.made[0] == (to, 9) and floor.values() == KNOBS
    assert floor.blocks() == ({1: to, 21: ENGINE} if to == FULL else {1: to})


@pytest.mark.parametrize("was, beside, number, made", [
    (None, False, 9, [(FULL, 9)]),
    (None, True, 9, [(FULL, 9), (LITE, 9)]),            # path 2 in use: no Full, the next version
    (None, True, 8, [(FULL, 8), (LITE, 8)]),
    (None, False, 5, [(PEDAL, 5)]),
    (FULL, False, 4, [(LITE, 4)]),
    (LITE, False, 5, [(PEDAL, 5)]),
    (LITE, False, 2, [(FULL, 2)]),
])
def test_pick_starts_on_the_number(floor, was, beside, number, made):
    if beside:
        assert floor.place(LITE, 21) == 0
    if was:
        assert floor.place(was) == 0
    assert floor.pick(number) == 0
    assert [m for m in floor.made if m] == made
    assert floor.blocks()[1] == made[-1][0] and floor.values() == [number] + HALF


def test_pick_keeps_the_players_saved_defaults(floor):
    assert floor.place(LITE, 21) == 0
    floor.saved = saved(LITE, [3] + [f32(.25)] * 6 + [1])
    assert floor.pick(4) == 0
    assert floor.made == [(LITE, 4)] and floor.values() == [4] + [f32(.25)] * 6 + [1]


@pytest.mark.parametrize("pid", [LITE, FULL])
def test_a_block_type_itself_starts_as_the_stock(floor, pid):
    """No capture named: the model's own default number, or the player's."""
    floor.saved = None
    floor.mu.mem_write(AT, struct.pack("<BII", 0, pid, 0xFFFFFFFF) + bytes(16))
    assert floor.rig.quiet(T.ASSIGN, 0, 1, AT) == 0
    assert floor.made[0] is None and floor.values()[1:] == HALF
