"""Browsing settings: presets (m4/browse_presets.c with the core) on the home screen and in the preset list, in the
emulator on the stock file and, with BROWSE_IMAGE_HXF (a BROWSE=0 --mix MNLFI build), with Look A: the module and its hooks
written into the image's memory as a build writes them, the firmware's own views, listeners and ticks (browse_emu).

With every setting at Default the traces are the stock's (test_browse_stock's, recorded without the feature).
(-p no:faulthandler hides the "access violation" lines Windows shows while the emulator maps its memory.)"""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
pytest.importorskip("unicorn")
if not os.environ.get("HX_FLOOR_HXF"):
    pytest.skip("needs HX_FLOOR_HXF", allow_module_level=True)
import browse  # noqa: E402
import browse_emu as be  # noqa: E402
import browse_settings as B  # noqa: E402
import test_browse_core as core  # noqa: E402
import test_browse_stock as stock  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R3, UC_ARM_REG_SP  # noqa: E402

PRESET, WHEEL = stock.KNOB_PRESET, stock.KNOB_WHEEL
UP, DOWN, LEFT, RIGHT, KNOB_PRESS, JOY_PRESS = 8, 9, 10, 11, 18, 19
SNAPSHOTS, COPY, PASTE = 5, 12, 13                                  # ... its keys: Snapshots / Cancel, Copy / Cancel, Paste
MOVE_PRESET, RENAME_PRESET = 2, 15                                  # the side panel's knobs and keys (class 2 / 1 codes)
LOAD, LOAD_BODY = 0x28104484, 0x28104488
EDIT_WRITE = 0x28104584                                             # (the editor's write of the edit buffer)
TITLE = 0x280D5814
SNAPSHOT_RECALL = 0x280DB1EC
STACK = 0x1000                                                      # the input tasks' stacks


class Browsing(be.Rig):
    """The rig with the module in its place and the preset hooks written."""

    def __init__(self, image):
        self.moves, self.titles, self.views = [], [], []
        self.top, self.depths = None, []
        super().__init__(image)

    def _write(self):
        """The module at its place and its hooks."""
        code, self.syms = core.build()
        new = [(site, was, struct.pack("<I", self.syms[sym] | 1) if form == "word"
                else browse.branch(site, self.syms[sym], form == "bl")) for site, form, was, sym, _ in browse.hooks(browse.PHASE)]
        if self.read(browse.BASE, 4) == code[:4]:                       # a BROWSE=1 image: its own module and hooks run
            assert self.read(browse.BASE, len(code)) == code, "the image's module is not these sources' (BROWSE_PHASE?)"
            for site, _, want in new:
                assert self.read(site, 4) == want, f"{site:#x} holds {self.read(site, 4).hex()}, not the hook"
        else:
            self.mu.mem_write(browse.BASE, code)
            for site, was, want in new:
                assert self.read(site, 4).hex() == was, f"{site:#x} holds {self.read(site, 4).hex()}"
                self.mu.mem_write(site, want)

    def _replace(self):
        self._write()
        super()._replace()
        self._at(be.me.POST, self._fill)
        for at in (LOAD_BODY, EDIT_WRITE + 4):
            self._at(at, self._depth)
        self._at(LOAD_BODY, self._load_body)
        self._at(TITLE, lambda u, a, s, _: self.titles.append((u.reg_read(be.UC_ARM_REG_R2), u.reg_read(UC_ARM_REG_R3))))
        self._at(0x2810484C, self._moved)
        self._at(be.me.NOTIFY, lambda u, a, s, _: self._back(u))        # (a setting's notice to the core)

    def _fill(self, u, at, size, _):
        """The event post starts: the task's stack below it is filled, as the system fills a new task's."""
        self.top = u.reg_read(UC_ARM_REG_SP)
        u.mem_write(self.top - STACK, b"\xff" * STACK)

    def _depth(self, u, at, size, _):
        """A load's body starts: (where the stack is, the deepest use so far), both in bytes below the post's entry."""
        if self.top and self.recording:
            used = bytes(u.mem_read(self.top - STACK, STACK))
            self.depths.append((self.top - u.reg_read(UC_ARM_REG_SP), len(used.lstrip(b"\xff"))))

    def _called(self, u, at, size, _):
        if at != LOAD:
            return super()._called(u, at, size, _)
        self.pair = (u.reg_read(be.UC_ARM_REG_R0), u.reg_read(be.UC_ARM_REG_R1))
        if self.recording:
            self.calls.append(("preset_load", self.pair, u.reg_read(UC_ARM_REG_LR) & ~1))

    def _load_body(self, u, at, size, _):
        """Past the hook at the load's start: its effect, then out (its first two instructions undone)."""
        self._loaded(*self.pair)
        sp = u.reg_read(UC_ARM_REG_SP) + 0x1C
        u.reg_write(UC_ARM_REG_SP, sp + 20)
        u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp + 16, 4))[0] | 1)

    def _moved(self, u, at, size, _):
        a, b = u.reg_read(be.UC_ARM_REG_R0), u.reg_read(be.UC_ARM_REG_R1)
        self.moves.append(struct.unpack("<2I", u.mem_read(a, 8)) + struct.unpack("<2I", u.mem_read(b, 8)))
        self._back(u)

    def external_preset(self, setlist, preset, flush=True):
        """A load from elsewhere through the firmware's entry point, as a footswitch or MIDI makes it."""
        was, self.recording = self.recording, False
        self.call(LOAD, setlist, preset)
        self.recording = was
        if flush:
            self.flush()

    def set(self, presets=None, back=None):
        if presets is not None:
            self.setting("browse.presets", {"now": 0, "click": 1}.get(presets) if presets in ("now", "click")
                         else B.DELAYS_MS.index(presets, 2))
        if back is not None:
            self.setting("browse.back", B.BACK_MS.index(back))
        return self

    def waiting(self):
        self.put(be.TEXT + 0x80, 0)
        return self.get(be.TEXT + 0x80) if self.call(self.syms["br_waiting"], 0, be.TEXT + 0x80) else None

    def marks(self):
        """(faded, the loaded preset's row)"""
        return (self.byte(browse.MARKS + 4), struct.unpack("<h", self.read(browse.MARKS + 8, 2))[0])

    def press_loads(self, code):
        """A press that loads: the next tick (10 ms) loads, the one after it draws."""
        self.press(code)
        self.tick(2)

    def loads(self):
        out = [c[1] for c in self.calls if c[0] == "preset_load"]
        self.calls.clear()
        return out

    def at(self):
        s = self.state()
        return s["list_setlist"], s["list_preset"]

    def grey(self):
        """The title drawn last: (preset, grey)."""
        preset, plain = self.titles[-1]
        return preset, not plain


class Firmware(Browsing):
    """The same rig without the module: the firmware's own way."""

    def _write(self):
        if self.read(browse.BASE, 16) == core.build()[0][:16]:
            pytest.skip("the image carries the module: no firmware to compare with")


IMAGES = stock.images()


@pytest.fixture(params=IMAGES)
def rig(request):
    return Browsing(request.param)


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("kind,name", list(stock.GOLDEN))
def test_as_now_equals_stock(path, kind, name):
    r = Browsing(path)
    r.set("now", 3000)                                              # (Goes Back does nothing here)
    if kind == "list":
        r.preset_list(0, 0)
    steps = (stock.HOME_SCENARIOS if kind == "home" else stock.LIST_SCENARIOS)[name]
    want = stock.LOOK_A.get((kind, name)) if r.look_a else None         # (Look A's keys go two presets a row)
    assert stock.trace(r, steps) == (want or stock.GOLDEN[kind, name])
    assert r.waiting() is None and r.marks()[0] == 0


# ---- home ----
def test_home_delay(rig):
    rig.set(2000)
    rig.external_preset(0, 5)
    rig.knob(PRESET, 1)
    assert rig.state()["home_pending"] == 6 and rig.state()["home_countdown"] == 0
    assert rig.grey() == (6, True) and rig.waiting() == 6
    rig.tick(199)
    assert rig.loads() == []
    rig.knob(PRESET, 1)
    rig.tick(199)
    assert rig.loads() == []
    rig.tick()
    assert rig.loads() == [(0, 7)] and rig.waiting() is None and rig.grey() == (7, False)
    rig.tick(250)
    assert rig.loads() == []


def test_home_click(rig):
    rig.set("click")
    rig.knob(PRESET, 1)
    rig.knob(PRESET, 1)
    rig.tick(400)
    assert rig.loads() == [] and rig.grey() == (2, True) and rig.view() == 0
    rig.press_loads(KNOB_PRESS)
    assert rig.loads() == [(0, 2)] and rig.view() == 0 and rig.grey() == (2, False)
    rig.press(KNOB_PRESS)                                           # nothing waits: it opens the list
    assert rig.loads() == [] and rig.view() == 4


@pytest.mark.parametrize("mode", ["click", 500])
def test_home_press_early_and_back_on_loaded(rig, mode):
    rig.set(mode)
    rig.knob(PRESET, -1)                                            # (it wraps)
    rig.tick(3)
    rig.press_loads(KNOB_PRESS)
    assert rig.loads() == [(0, 127)] and rig.view() == 0
    rig.knob(PRESET, 1)
    assert rig.waiting() == 0
    rig.knob(PRESET, -1)
    assert rig.waiting() is None and rig.grey() == (127, False) and rig.state()["home_countdown"] == 0
    rig.tick(200)
    assert rig.loads() == []


def test_home_goes_back(rig):
    rig.set("click", 3000)
    rig.external_preset(0, 5)
    rig.knob(PRESET, 1)
    rig.tick(299)
    assert rig.state()["home_pending"] == 6
    rig.tick()
    assert rig.state()["home_pending"] == 5 and rig.grey() == (5, False) and rig.loads() == []
    rig.knob(PRESET, 1)
    assert rig.waiting() == 6                                       # from the loaded one again


@pytest.mark.parametrize("to", [7, 0])
def test_home_load_from_elsewhere_drops(rig, to):
    """Also the same preset again (a footswitch pressed twice): nothing more loads, so no edits are lost."""
    rig.set(500)
    rig.knob(PRESET, 1)
    rig.tick(10)
    rig.external_preset(0, to)
    rig.tick()
    assert rig.waiting() is None and rig.state()["home_pending"] == to and rig.grey() == (to, False)
    rig.tick(200)
    assert rig.loads() == []


def test_same_preset_loaded_again_by_footswitch_drops(rig):
    for where in ("home", "list"):
        rig.set(500)
        rig.home() if where == "home" else rig.preset_list(0, 0)
        rig.knob(PRESET, 1)
        rig.external_preset(0, 0)
        rig.tick(100)
        assert rig.loads() == [] and rig.waiting() is None, where
        s = rig.state()
        assert (s["home_pending"] if where == "home" else s["list_preset"]) == 0


@pytest.mark.parametrize("where", ["home", "list"])
def test_external_load_in_the_last_tick(rig, where):
    """Before its notices arrive."""
    rig.set(500)
    if where == "list":
        rig.preset_list(0, 0)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    rig.tick(49)
    rig.external_preset(0, 9, flush=False)
    rig.post(3, 0)
    rig.flush()
    rig.tick(100)
    assert rig.loads() == [] and rig.loaded() == (0, 9) and rig.waiting() is None


@pytest.mark.parametrize("where", ["home", "list"])
def test_edit_buffer_write_drops(rig, where):
    """The editor's write of the whole edit buffer: no preset load and no other pair, so only the count tells."""
    rig.set(500)
    if where == "list":
        rig.preset_list(0, 0)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    seen = []

    def body(u, a, s, _):                                           # past the hook: not run, its first push undone
        seen.append((u.reg_read(be.UC_ARM_REG_R0), u.reg_read(be.UC_ARM_REG_R1)))
        sp = u.reg_read(UC_ARM_REG_SP)
        for k, reg in enumerate(be.me.SAVED[:3]):                   # r4 to r6
            u.reg_write(reg, struct.unpack("<I", u.mem_read(sp + 4 * k, 4))[0])
        u.reg_write(UC_ARM_REG_SP, sp + 16)
        u.reg_write(UC_ARM_REG_PC, struct.unpack("<I", u.mem_read(sp + 12, 4))[0] | 1)
    rig._at(EDIT_WRITE + 4, body)
    rig.call(EDIT_WRITE, 0x1234, 0x77)
    assert seen == [(0x1234, 0x77)]
    rig.tick(100)
    s = rig.state()
    assert rig.loads() == [] and rig.waiting() is None and s["home_pending" if where == "home" else "list_preset"] == 0


@pytest.mark.parametrize("view", [2, 7])                            # the tuner, Global Settings
def test_leaving_home_drops(rig, view):
    rig.set(1000)
    rig.knob(PRESET, 1)
    rig.tick(5)
    rig.show(view, 1 if view == 2 else 0)
    rig.tick(150)
    rig.home()
    rig.tick(150)
    assert rig.loads() == [] and rig.waiting() is None and rig.state()["home_pending"] == 0
    assert rig.grey() == (0, False)


# ---- the list ----
def test_list_delay(rig):
    rig.set(1000)
    rig.preset_list(0, 3)
    assert rig.marks() == (0, 3)
    rig.knob(PRESET, 1)
    assert rig.at() == (0, 4) and rig.marks() == (1, 3) and rig.state()["list_countdown"] == 0
    rig.tick(99)
    rig.press(DOWN)
    to = rig.at()[1]
    rig.tick(99)
    assert rig.loads() == [] and to == (6 if rig.look_a else 5)
    rig.tick()
    assert rig.loads() == [(0, to)]
    rig.tick()
    assert rig.marks() == (0, to) and rig.view() == 4
    rig.tick(150)
    assert rig.loads() == []


@pytest.mark.parametrize("press", [KNOB_PRESS, JOY_PRESS])
@pytest.mark.parametrize("mode", ["click", 2000])
def test_list_press_loads_and_stays(rig, mode, press):
    rig.set(mode)
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    rig.knob(PRESET, 1)
    rig.tick(50)
    rig.press_loads(press)
    assert rig.loads() == [(0, 5)] and rig.view() == 4 and rig.state()["list_column"] == 1
    assert rig.marks() == (0, 5)
    rig.tick(300)
    assert rig.loads() == []
    rig.press(press)                                                # on the loaded preset: it closes the list
    assert rig.loads() == [] and rig.view() == 0


@pytest.mark.parametrize("mode", ["click", 500])
def test_press_on_loaded_closes_the_list(rig, mode):
    rig.set(mode)
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    rig.knob(PRESET, -1)
    assert rig.marks() == (0, 3) and rig.waiting() is None
    rig.tick(100)
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0


@pytest.mark.parametrize("mode", ["click", 500])
@pytest.mark.parametrize("enter", [RIGHT, KNOB_PRESS, JOY_PRESS])
def test_setlist_entry_by_0xb_0x12_0x13_loads_nothing(rig, mode, enter):
    rig.set(mode, 3000)
    rig.preset_list(0, 3)
    rig.press(LEFT)                                                 # (Look A: from the right column first one to the left)
    if rig.state()["list_column"]:
        rig.press(LEFT)
    rig.tick(100)
    assert rig.state()["list_column"] == 0 and rig.loads() == []
    rig.press(DOWN)
    rig.press(enter)
    assert rig.state()["list_column"] == 1 and rig.at() == (1, 0) and rig.loads() == []
    assert rig.marks() == (1, -1) and rig.waiting() == 0x100
    rig.tick(700)                                                   # no clock: neither a load nor Goes Back
    assert rig.loads() == [] and rig.at() == (1, 0)
    rig.press_loads(JOY_PRESS)
    assert rig.loads() == [(1, 0)] and rig.view() == 4 and rig.marks() == (0, 0)


def to_setlists(rig):
    while rig.state()["list_column"]:
        rig.press(LEFT)


def test_setlist_entry_on_the_loaded_setlist(rig):
    """The highlight starts on the loaded preset: nothing waits, a press closes the list."""
    rig.set("click")
    rig.preset_list(2, 41)
    to_setlists(rig)
    rig.press(UP)
    rig.press(DOWN)
    rig.press(RIGHT)
    assert rig.at() == (2, 41) and rig.waiting() is None and rig.marks() == (0, 41)
    top = rig.get(be.LIST + 0x5C)
    assert top <= 41 <= top + 7                                     # it is among the eight shown
    rig.press(KNOB_PRESS)
    assert rig.view() == 0 and rig.loads() == []


def test_setlist_entry_then_a_move_starts_the_delay(rig):
    rig.set(500)
    rig.preset_list(0, 3)
    to_setlists(rig)
    rig.press(DOWN)
    rig.press(RIGHT)
    rig.tick(80)
    rig.knob(PRESET, 1)
    rig.tick(49)
    assert rig.loads() == []
    rig.tick()
    assert rig.loads() == [(1, 1)]
    rig.tick()
    assert rig.marks() == (0, 1)


def test_list_goes_back_to_the_loaded_setlist(rig):
    rig.set("click", 3000)
    rig.preset_list(0, 3)
    to_setlists(rig)
    rig.press(DOWN)
    rig.press(RIGHT)
    rig.knob(PRESET, 1)
    rig.tick(299)
    assert rig.at() == (1, 1)
    rig.tick()
    assert rig.at() == (0, 3) and rig.marks() == (0, 3) and rig.loads() == [] and rig.view() == 4


@pytest.mark.parametrize("mode", ["click", 500])
def test_back_to_the_setlists_drops(rig, mode):
    rig.set(mode, 3000)
    rig.preset_list(0, 0)
    rig.knob(PRESET, 1)
    if rig.look_a:
        rig.knob(PRESET, 1)                                         # (the left column: left goes to the setlists)
    rig.press(LEFT)
    assert rig.state()["list_column"] == 0
    rig.tick(700)
    assert rig.loads() == [] and rig.waiting() is None and rig.marks()[0] == 0
    rig.knob(PRESET, 1)                                             # over the setlists: never a load
    rig.tick(700)
    assert rig.loads() == [] and rig.at()[0] == 1


def test_list_load_from_elsewhere_drops(rig):
    rig.set(500)
    for to in ((0, 9), (2, 4), (2, 4)):
        rig.preset_list(*rig.loaded()) if rig.view() != 4 else None
        rig.calls.clear()
        rig.knob(PRESET, 1)
        rig.tick(5)
        rig.external_preset(*to)
        rig.tick()
        assert rig.at() == to and rig.marks() == (0, to[1]) and rig.waiting() is None
        rig.tick(100)
        assert rig.loads() == []


def test_load_of_the_highlighted_preset_from_elsewhere(rig):
    rig.set("click")
    rig.preset_list(0, 0)
    rig.knob(PRESET, 1)
    rig.external_preset(0, 1)
    rig.tick()
    assert rig.at() == (0, 1) and rig.marks() == (0, 1) and rig.waiting() is None
    rig.press(JOY_PRESS)
    assert rig.loads() == [] and rig.view() == 0


def test_past_the_end_and_back(rig):
    rig.set(500)
    rig.preset_list(0, 126)
    for _ in range(4):
        rig.knob(PRESET, 1)
    assert rig.at() == (0, 127) and rig.waiting() == 127
    rig.knob(PRESET, -1)
    assert rig.waiting() is None
    rig.tick(100)
    assert rig.loads() == []
    rig.press(KNOB_PRESS)
    assert rig.view() == 0
    rig.preset_list(0, 127)                                         # at the end already: a turn changes nothing
    rig.calls.clear()
    rig.knob(PRESET, 1)
    rig.tick(100)
    assert rig.waiting() is None and rig.loads() == []


def test_leaving_the_list_drops(rig):
    rig.set(1000)
    rig.preset_list(0, 0)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    rig.home()
    rig.tick(150)
    assert rig.loads() == [] and rig.waiting() is None and rig.state()["home_pending"] == 0
    rig.preset_list(0, 0)
    assert rig.at() == (0, 0) and rig.marks() == (0, 0)


@pytest.mark.parametrize("mode", ["now", "click", 500])
def test_move_and_rename_do_nothing_while_waiting(rig, mode):
    """The side panel's knob 2 moves the preset (four detents a step), its key 15 renames it: as in the stock with nothing waiting."""
    rig.set(mode)
    rig.preset_list(0, 3)
    if mode != "now":
        rig.knob(PRESET, 1)
        rig.knob(MOVE_PRESET, 4)
        rig.knob(MOVE_PRESET, -4)
        assert rig.moves == [] and rig.at() == (0, 4) and rig.waiting() == 4
        rig.key(RENAME_PRESET, 2)
        assert rig.view() == 4
        rig.press_loads(KNOB_PRESS)
        assert rig.loads() == [(0, 4)]
        rig.knob(PRESET, -1)
        rig.press_loads(KNOB_PRESS)
    rig.knob(MOVE_PRESET, 4)
    assert rig.moves == [(0, 3, 0, 4)]
    rig.preset_list(*rig.loaded())
    rig.key(RENAME_PRESET, 2)
    assert rig.view() == 5


def paste_prompt(rig):
    """Snapshots mode, then Paste with another snapshot copied before: the overwrite prompt."""
    rig.mu.mem_write(be.LIST + 0x68, b"\x02\x01")                   # the copied snapshot, and that there is one
    rig.key(SNAPSHOTS, 2)
    assert rig.state()["list_column"] == 2
    rig.key(PASTE, 2)
    assert rig.state()["list_column"] == 4


@pytest.mark.parametrize("cancel", [SNAPSHOTS, COPY, KNOB_PRESS, JOY_PRESS])
@pytest.mark.parametrize("mode", ["click", 2000])
def test_paste_prompt_puts_the_highlight_back(rig, mode, cancel):
    """The prompt is about the loaded preset: the highlight goes back to it, and back in the list nothing is left over."""
    rig.set(mode)
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    paste_prompt(rig)
    rig.tick(2)
    assert rig.at() == (0, 3) and rig.waiting() is None and rig.marks() == (0, 3)
    assert rig.state()["list_column"] == 4
    rig.key(cancel, 1 if cancel in (KNOB_PRESS, JOY_PRESS) else 2)
    assert rig.state()["list_column"] == 1 and rig.at() == (0, 3) and rig.marks() == (0, 3)
    rig.tick(300)
    assert rig.loads() == []
    rig.knob(MOVE_PRESET, 4)
    assert rig.moves == [(0, 3, 0, 4)]                              # the loaded one


def test_paste_prompt_left_within_the_tick(rig):
    """Cancelled before a tick saw it: the preset still waits, and a press loads it."""
    rig.set("click")
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    paste_prompt(rig)
    rig.key(SNAPSHOTS, 2)
    assert rig.waiting() == 4 and rig.at() == (0, 4)
    rig.press_loads(KNOB_PRESS)
    assert rig.loads() == [(0, 4)] and rig.view() == 4


def test_paste_prompt_left_to_the_setlists(rig):
    rig.set("click")
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    paste_prompt(rig)
    rig.press(LEFT)
    rig.tick(2)
    assert rig.state()["list_column"] == 0 and rig.waiting() is None
    rig.press(RIGHT)
    assert rig.at() == (0, 3) and rig.waiting() is None and rig.loads() == []


def test_snapshots_mode_keeps_the_wait(rig):
    rig.set("click")
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    rig.key(SNAPSHOTS, 2)
    rig.tick(5)
    rig.key(SNAPSHOTS, 2)
    rig.tick(5)
    assert rig.state()["list_column"] == 1 and rig.waiting() == 4 and rig.marks() == (1, 3)


@pytest.mark.parametrize("mode", ["now", "click", 500])
def test_move_and_rename_check_the_highlight_themselves(rig, mode):
    """The highlight on a preset that isn't loaded, however it got there: neither acts, unless Presets is Default."""
    rig.set(mode)
    rig.preset_list(0, 3)
    rig.mu.mem_write(be.LIST + 0x59, b"\x05")
    assert rig.waiting() is None
    rig.knob(MOVE_PRESET, 4)
    rig.key(RENAME_PRESET, 2)
    assert (len(rig.moves), rig.view()) == ((1, 5) if mode == "now" else (0, 4))


@pytest.mark.parametrize("pressed", [False, True])
@pytest.mark.parametrize("where", ["home", "list"])
def test_panel_lock_drops(rig, where, pressed):
    """While the firmware holds the panel back (a transfer to the editor, an update) keys are dropped but ticks run: what
    waits is put back, also after a press, and nothing loads then or later."""
    rig.set(500)
    if where == "list":
        rig.preset_list(0, 3)
    else:
        rig.external_preset(0, 3)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    if pressed:
        rig.key(KNOB_PRESS, 1)
    rig.mu.mem_write(core.PANEL_LOCK, b"\x01")
    rig.tick()
    s = rig.state()
    assert rig.waiting() is None and s["home_pending" if where == "home" else "list_preset"] == 3
    assert rig.grey() == (3, False) if where == "home" else rig.marks() == (0, 3)
    rig.tick(60)
    rig.mu.mem_write(core.PANEL_LOCK, b"\x00")
    rig.tick(60)
    assert rig.loads() == []
    rig.knob(PRESET, 1)
    rig.tick(50)
    assert rig.loads() == [(0, 4)]


def test_snapshot_knob_still_works_while_waiting(rig):
    """Code 4 of the same routine: snapshots belong to the loaded preset."""
    seen = []
    rig._at(SNAPSHOT_RECALL, lambda u, a, s, _: (seen.append(u.reg_read(be.UC_ARM_REG_R1)), rig._back(u)))
    rig.set("click")
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    rig.knob(4, 4)
    assert seen == [1] and rig.waiting() == 4


def test_changed_to_as_now_while_waiting(rig):
    rig.set("click")
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    rig.set("now")
    rig.tick()
    assert rig.at() == (0, 3) and rig.marks() == (0, 3)
    rig.knob(PRESET, 1)
    assert rig.state()["list_countdown"] == 20
    rig.tick(20)
    assert rig.loads() == [(0, 4)]


def test_a_load_that_fails_puts_the_highlight_back(rig):
    rig.set("click")
    rig.preset_list(0, 3)
    rig.knob(PRESET, 1)
    rig._loaded = lambda setlist, preset: None
    rig.press_loads(JOY_PRESS)
    assert rig.loads() == [(0, 4)] and rig.at() == (0, 3) and rig.marks() == (0, 3) and rig.waiting() is None


@pytest.mark.parametrize("where", ["home", "list"])
def test_press_then_tick_loads_once(rig, where):
    """A press only marks what waits; the next tick loads it. A second press before that is used up too."""
    rig.set("click")
    if where == "list":
        rig.preset_list(0, 0)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    rig.key(KNOB_PRESS, 1)
    assert rig.loads() == [] and rig.view() == (0 if where == "home" else 4)
    rig.key(KNOB_PRESS, 1)
    assert rig.loads() == [] and rig.view() == (0 if where == "home" else 4)
    rig.tick()
    assert rig.loads() == [(0, 1)] and rig.loaded() == (0, 1) and rig.waiting() is None
    rig.tick(100)
    assert rig.loads() == [] and rig.view() == (0 if where == "home" else 4)


@pytest.mark.parametrize("where", ["home", "list"])
def test_press_then_a_load_from_elsewhere(rig, where):
    """Between the press and its tick, before the notices: only the other load."""
    rig.set(2000)
    if where == "list":
        rig.preset_list(0, 0)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    rig.key(KNOB_PRESS, 1)
    rig.external_preset(0, 9, flush=False)
    rig.tick(300)
    s = rig.state()
    assert rig.loads() == [] and rig.loaded() == (0, 9) and rig.waiting() is None
    assert s["home_pending" if where == "home" else "list_preset"] == 9


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("where", ["home", "list"])
def test_move_between_the_load_and_the_next_tick(rig, where, fails):
    """The highlight moved on from a preset that loaded waits; from one that did not, it goes back with the rest."""
    rig.set("click")
    if where == "list":
        rig.preset_list(0, 3)
    else:
        rig.external_preset(0, 3)
    rig.calls.clear()
    rig.knob(PRESET, 1)
    rig.key(KNOB_PRESS, 1)
    if fails:
        rig._loaded = lambda setlist, preset: None
    rig.tick()
    assert rig.loads() == [(0, 4)]
    rig.knob(PRESET, 1)
    at = rig.state()["home_pending" if where == "home" else "list_preset"]
    assert (at, rig.waiting()) == ((3, None) if fails else (5, 5))
    if where == "list":
        assert rig.marks() == ((0, 3) if fails else (1, 4))
    else:
        assert rig.grey() == ((3, False) if fails else (5, True))
    rig.tick(50)
    assert rig.loads() == [] and rig.waiting() == (None if fails else 5)


# ---- the stack: a load of ours starts no deeper than the firmware's ----
def firmware_tick(path):
    """The firmware's load from the home screen's tick: [(depth at the load's body, deepest use until then)]."""
    r = Firmware(path)
    r.knob(PRESET, 1)
    r.tick(30)
    assert r.loads() == [(0, 1)] and len(r.depths) == 1
    return r.depths[0]


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("how", ["now", "delay", "press"])
@pytest.mark.parametrize("where", ["home", "list"])
def test_stack_at_a_load(path, where, how):
    want = firmware_tick(path)
    r = Browsing(path)
    r.set({"now": "now", "delay": 500, "press": "click"}[how])
    if where == "list":
        r.preset_list(0, 0)
    r.calls.clear()
    r.depths.clear()
    r.knob(PRESET, 1)
    if how == "press":
        r.key(KNOB_PRESS, 1)
        assert r.depths == []                                       # nothing loads on the key task
    r.tick(50)
    assert r.loads() == [(0, 1)] and len(r.depths) == 1
    print(f"stack {where} {how}: firmware {want}, ours {r.depths[0]}")
    assert r.depths[0][0] <= want[0]


@pytest.mark.parametrize("path", IMAGES)
def test_stack_at_a_setlist_entry(path):
    """At Default a setlist that is opened loads its first preset on the key task: as deep as in the firmware."""
    got = []
    for rig in (Firmware(path), Browsing(path)):
        rig.preset_list(0, 3)
        to_setlists(rig)
        rig.press(DOWN)
        rig.calls.clear()
        rig.depths.clear()
        rig.press(RIGHT)
        assert rig.loads() == [(1, 0)] and len(rig.depths) == 1
        got.append(rig.depths[0])
    print(f"stack setlist entry: firmware {got[0]}, ours {got[1]}")
    assert got[1][0] <= got[0][0]


@pytest.mark.parametrize("path", IMAGES)
@pytest.mark.parametrize("site,pushed", [(LOAD, 5 * 4 + 0x1C), (EDIT_WRITE, 4 * 4)])
def test_stack_after_the_count(path, site, pushed):
    """Both counted entries: the hook has popped everything before the firmware's own body goes on."""
    r = Browsing(path)
    r.depths.clear()
    r.top = be.me.SP
    r._at(site + 4, lambda u, a, s, _: u.emu_stop())
    r.mu.reg_write(UC_ARM_REG_SP, be.me.SP)
    r.mu.reg_write(UC_ARM_REG_LR, be.me.RET | 1)
    r.mu.emu_start(site | 1, be.me.RET, count=10_000)
    assert [d[0] for d in r.depths] == [pushed]


@pytest.mark.parametrize("phase", [1, 3])
def test_patches_of_a_build(phase):
    """What a build writes: the module at its place, each preset hook's branch over the stock's bytes, at phase 1 too."""
    out = browse.patches(phase)
    assert out[0][:2] == (browse.BASE, None) and len(out[0][2]) <= browse.END - browse.BASE
    stock_bytes = {a: b for a, b, _ in out[1:]}
    for site, _, was, _, _ in browse.PRESET_HOOKS:
        assert stock_bytes[site] == bytes.fromhex(was)
        at = [s[site - d:site - d + 4] for d, s in be.me.segments(stock.STOCK) if d <= site < d + len(s)]
        assert at == [bytes.fromhex(was)]


# ---- keys that are not the player's ----
HOME_KEY = 2
METER = os.environ.get("BROWSE_METER_HXF")                          # a build with the meter and Focus View, without Look A
METER_IMAGES = IMAGES + [pytest.param(METER, id="meter", marks=[] if METER and os.path.exists(METER) else
                                      [pytest.mark.skip(reason="set BROWSE_METER_HXF")])]


@pytest.mark.parametrize("path", METER_IMAGES)
@pytest.mark.parametrize("mode", ["click", 500])
@pytest.mark.parametrize("column", ["presets", "setlists"])
def test_home_let_go_in_the_list_loads_nothing(path, mode, column):
    """Home pressed on the home screen and let go in the list: the meter module then posts a joystick press and Home of its
    own, which is no press on the preset that waits. The tick comes before the screen changes."""
    rig = Browsing(path)
    rig.set(mode, 0)
    rig.external_preset(0, 4)
    rig.home()
    meter = rig.get(0x2809372C) != 0x280D6BE9
    rig.key(HOME_KEY, 1)
    rig.press(KNOB_PRESS)
    assert rig.view() == 4
    if column == "setlists":
        rig.press(LEFT)
        rig.press(DOWN)
        assert rig.at()[0] == 1 and rig.waiting() is None
    else:
        rig.knob(PRESET, 1)
        assert rig.waiting() == 5
    rig.loads()
    rig.post(1, HOME_KEY, 2)
    for _ in range(3):
        rig.post(3, 0)
    assert rig.loads() == []
    rig.flush()
    assert rig.view() == (0 if meter else 4)
    rig.tick(3)
    assert rig.loads() == [] and rig.loaded() == (0, 4)
    if meter:
        rig.tick(80)
        assert rig.loads() == [] and rig.waiting() is None


@pytest.mark.parametrize("path", METER_IMAGES)
@pytest.mark.parametrize("where", ["home", "list"])
def test_home_tapped_while_a_preset_waits_loads_nothing(path, where):
    rig = Browsing(path)
    rig.set("click", 0)
    rig.external_preset(0, 5)
    rig.home() if where == "home" else rig.preset_list(0, 5)
    rig.knob(PRESET, 1)
    rig.loads()
    for value in (1, 2):
        rig.post(1, HOME_KEY, value)
        rig.post(3, 0)
        rig.flush()
        rig.tick(2)
    assert rig.loads() == [] and rig.loaded() == (0, 5) and rig.view() == 0
