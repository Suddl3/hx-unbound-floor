"""The NAM list with new kinds without a restart (auto/floor_list.py, m4/list_again.s): the list's own module (m4/amp_list.bin)
and the routine run in the emulator, on floor_usb_sim's and floor_link_sim's Floor. On a built firmware image:
helix-floor/floor/test_list_again_image.py."""
import json
import queue
import struct
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("unicorn")
from test_floor_link_look import fl  # noqa: E402
from test_floor_send_changed import SLOTS, Sender  # noqa: E402
import floor_link_sim as sim  # noqa: E402
import floor_list as flist  # noqa: E402
import floor_refresh as fr  # noqa: E402

M4 = Path(flist.__file__).resolve().parents[1] / "m4"
NAMES = {21: "Blackface", 22: "Bassman", 30: "Plexi"}
OLD, NEW = {"21": 1, "22": 1, "30": 1}, {"21": 2, "22": 3, "30": 1}
MARKS = 0x28050010


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(flist, "STEP", 0.01)
    monkeypatch.setattr(flist, "ASK", 0.2)
    monkeypatch.setattr(flist, "WAIT", 0.2)
    monkeypatch.setattr(fr, "STEP", 0.01)
    monkeypatch.setattr(fr, "WAIT", 0.02)
    monkeypatch.setattr(fl, "LIVE_GAP", 0)
    monkeypatch.setattr(fl, "PIPE_CHECK", 0.01)
    monkeypatch.setenv("HX_FLOOR_CHECK", "1")
    w = Sender(tmp_path, monkeypatch, capsys)
    icons = fl.fea.icons_build

    def with_table(size=36, nam=None, kinds=None):
        hdr, *rest = icons(size, nam=nam)
        hdr = bytearray(hdr)
        for n, kind in (kinds or {}).items():
            hdr[fl.ICON_KINDS + int(n) - 1] = kind
        return (bytes(hdr), *rest)
    monkeypatch.setattr(fl.fea, "icons_build", with_table)
    w.floor.focus = sim.Focus()
    w.floor.paints = []
    w.kinds = OLD
    real = w.input

    def with_kinds(slots, default="studio"):
        path = Path(real(slots, default))
        obj = json.loads(path.read_text(encoding="utf-8"))
        if w.kinds is not None:
            obj["nam"]["kinds"] = w.kinds
        path.write_text(json.dumps(obj), encoding="utf-8")
        return str(path)
    w.input = with_kinds
    yield w
    w.close()


@pytest.fixture
def on(world):
    """A Floor started with the old kinds on its card, its list written."""
    assert world.go()[-1]["list_ram"] == "restart" and world.code == 0      # (a firmware without the list)
    lst = world.floor.namlist = sim.NamList(world.floor, NAMES)
    lst.tick()
    assert lst.listed() == ([(21, 1), (22, 1), (30, 1)], 5) and lst.reads == 1
    world.kinds = NEW
    return world


DONE = ([(30, 1), (21, 2), (22, 3)], 5)


def test_the_bytes_are_the_sources(tmp_path):
    assert (M4 / "list_again.bin").read_bytes() == flist.CODE
    pytest.importorskip("ziglang")
    src = tmp_path / "list_again.s"
    src.write_bytes((M4 / "list_again.s").read_bytes())
    subprocess.run([sys.executable, str(M4.parent / "asm_live.py"), str(src)], check=True, capture_output=True)
    assert src.with_suffix(".bin").read_bytes() == flist.CODE


def test_the_words_are_the_modules():
    """The routine's offsets into the list's data, and the firmware's words, as amp_list.py has them."""
    text, D = (M4 / "list_again.s").read_text(encoding="ascii"), flist.amp_list.D
    equ = {k: int(v, 0) for k, v in (line.split("@")[0][5:].split(",") for line in text.splitlines() if line.startswith(".equ "))}
    offsets = {k[2:]: v for k, v in equ.items() if k.startswith("D_")}
    assert offsets == {k: D[k] for k in offsets} and len(offsets) == 9
    assert equ["FOLDER_PTR"] == flist.amp_list.FOLDER_PTR and equ["FOLDER_PTR"] + equ["CNT_OFF"] == flist.amp_list.FOLDER_CNT
    assert flist.SAID + 4 <= fr.floor_emmc.SLOTS[1] and flist.SAID >= fr.WORDS + 8


def test_a_send_shows_the_kinds_at_once(on):
    done = on.go()[-1]
    assert on.code == 0 and done["list_ram"] == "live" and done["ram"] == "live"
    assert on.floor.namlist.listed() == DONE and on.floor.namlist.reads == 2


def test_a_second_send_leaves_it_alone(on):
    on.go()
    assert on.go()[-1]["list_ram"] == "same" and on.floor.namlist.reads == 2


def test_a_look_over_usb(on):
    """The look alone, HX Edit closed."""
    code, events = on.run("look", "--input", on.input(SLOTS), "--record", on.record)
    assert code == 0 and events[-1]["event"] == "look" and events[-1]["list_ram"] == "live", events
    assert on.floor.namlist.listed() == DONE


def test_the_live_look(on):
    on.bridge()
    code, events = on.run("live", "--once", "--input", on.input(SLOTS), "--record", on.record)
    saved = next(e for e in events if e["event"] == "saved")
    assert code == 0 and saved["list_ram"] == "live" and on.floor.namlist.listed() == DONE


def test_a_live_look_with_the_same_kinds_does_not_ask(on):
    on.kinds = OLD
    on.bridge()
    code, events = on.run("live", "--once", "--input", on.input(SLOTS, "dusk"), "--record", on.record)
    saved = next(e for e in events if e["event"] == "saved")
    assert code == 0 and saved["list_ram"] is None and on.floor.namlist.reads == 1


def test_a_capture_that_came_since_the_start(on):
    """Its name is in the cache already: the list written again has it."""
    on.floor.namlist.name(5, "New one")
    on.kinds = {**NEW, "5": 4}
    assert on.go()[-1]["list_ram"] == "live"
    assert on.floor.namlist.listed() == ([(30, 1), (21, 2), (22, 3), (5, 4)], 5)


def test_the_first_and_the_last_capture(on):
    lst = on.floor.namlist
    for n in NAMES:
        lst.name(n, None)
    assert on.go()[-1]["list_ram"] == "live" and lst.listed() == ([], 5) and lst.word("COUNT") == 0
    lst.name(30, "Plexi")
    on.kinds = {"30": 2}
    assert on.go()[-1]["list_ram"] == "live" and lst.listed() == ([(30, 2)], 5)


def left_alone(world, why, said="restart"):
    lst = world.floor.namlist
    was = lst.listed(), lst.get(lst.al.FOLDER_PTR), bytes(lst.cpu.mu.mem_read(lst.BASE, 4096))
    done = world.go()[-1]
    assert world.code == 0 and done["event"] == "done" and done["list_ram"] == said, why
    assert (lst.listed(), lst.get(lst.al.FOLDER_PTR), bytes(lst.cpu.mu.mem_read(lst.BASE, 4096))) == was, why
    world.right()


def test_not_while_it_is_in_use(on):
    lst = on.floor.namlist
    lst.put(lst.MODELS, 1)
    left_alone(on, "the model list is open", "waits")


def test_not_off_the_home_screen(on):
    on.floor.namlist.put(on.floor.namlist.HOME, 0)
    left_alone(on, "another screen", "waits")


@pytest.mark.parametrize("at", [5, 6])
def test_not_while_a_model_waits(on, at):
    on.floor.mem[MARKS - sim.LO:MARKS - sim.LO + 8] = b"BRW1" + bytes(4)
    on.floor.mem[MARKS - sim.LO + at] = 1
    left_alone(on, "a pick waits as its place in the list", "waits")


def test_marks_without_browsing_say_nothing(on):
    on.floor.mem[MARKS - sim.LO:MARKS - sim.LO + 8] = b"\1" * 8
    assert on.go()[-1]["list_ram"] == "live"


def test_not_in_the_wheels_step(on):
    lst = on.floor.namlist
    lst.cpu.mu.mem_write(lst.data + lst.al.D["HERE"], struct.pack("<I", 3))
    left_alone(on, "the wheel is in the middle of a step", "waits")


@pytest.mark.parametrize("word", ["FOLDER_PTR", "FOLDER_CNT"])
def test_not_a_folder_it_does_not_know(on, word):
    lst = on.floor.namlist
    at = getattr(lst.al, word)
    lst.put(at, lst.get(at) - (48 if word == "FOLDER_PTR" else 1))      # (a tab's part, as while the list is open)
    left_alone(on, "the folder's words are not the whole list's")


def test_another_modules_code_is_left_alone(on):
    lst = on.floor.namlist
    at = lst.BASE + lst.syms["al_end"] - 0x400
    lst.cpu.mu.mem_write(at, bytes([lst.cpu.mu.mem_read(at, 1)[0] ^ 1]))
    lst.tick = lambda: None
    left_alone(on, "another firmware's module")


@pytest.mark.parametrize("word", [0xBF00BF73, 0x28030001, 0x1001FFF1, 0x10014002])
def test_no_module_there(on, word):
    on.floor.namlist.put(on.floor.namlist.al.ASSIGN_WORD, word)
    left_alone(on, "the word does not lead to the module")


def test_without_the_floors_own_check(on, monkeypatch):
    monkeypatch.setenv("HX_FLOOR_CHECK", "0")
    left_alone(on, "no check")


def test_the_live_look_without_the_check(on, monkeypatch):
    monkeypatch.setenv("HX_FLOOR_CHECK", "0")
    on.bridge()
    code, events = on.run("live", "--once", "--input", on.input(SLOTS), "--record", on.record)
    assert code == 0 and next(e for e in events if e["event"] == "saved")["list_ram"] == "restart"


def test_a_routine_that_does_not_arrive_is_not_called(on, monkeypatch):
    real, called = sim.SimFloor.store, []

    def store(self, addr, data):
        real(self, addr, bytes([data[0] ^ 1]) + data[1:] if addr == flist.AT else data)
    call = sim.SimFloor.call
    monkeypatch.setattr(sim.SimFloor, "store", store)
    monkeypatch.setattr(sim.SimFloor, "call", lambda self, addr: (called.append(addr), call(self, addr))[1])
    left_alone(on, "damaged on its way")
    assert called and flist.AT not in called


def test_a_busy_card_takes_a_few_ticks(on):
    on.floor.namlist.busy = 4
    assert on.go()[-1]["list_ram"] == "live" and on.floor.namlist.listed() == DONE


def test_the_list_opened_just_then(on):
    """The words are put back and the player opens the list before the tick: it is written when they are home again."""
    lst = on.floor.namlist
    lst.on_tick = lambda s: s.put(s.MODELS, 1) if s.word("STATE") == 0 else None
    assert on.go()[-1]["list_ram"] == "next-open" and lst.listed() == ([], 5)
    lst.on_tick = None
    lst.put(lst.MODELS, 0)
    lst.tick()
    assert lst.listed() == DONE


def test_a_floor_that_just_started(on):
    """The list not written yet (the home screen was not shown so far), the kinds maybe read already: they are read again."""
    lst = on.floor.namlist = sim.NamList(on.floor, NAMES)
    lst.put(lst.HOME, 0)
    lst.cpu.mu.mem_write(lst.data + lst.al.D["KSTATE"], struct.pack("<I", 1))
    assert on.go()[-1]["list_ram"] == "next-open"
    lst.put(lst.HOME, 1)
    lst.tick()
    assert lst.listed() == DONE


def test_a_card_that_does_not_read(on):
    """The list is written again, with the kinds it had."""
    lst = on.floor.namlist
    lst.fails = True
    assert on.go()[-1]["list_ram"] == "restart" and lst.listed() == ([(21, 1), (22, 1), (30, 1)], 5)


def test_junk_and_no_table():
    header = bytearray(5 * 512)
    header[:4] = b"HXPI"
    assert flist.wanted(bytes(header)) is None and flist.wanted(b"") is None
    struct.pack_into("<H", header, 1912, 380)
    header[2176:2179] = bytes([4, 5, 255])
    assert flist.wanted(bytes(header)) == bytes([4]) + bytes(127)


# ---- asked again while the list is in use ----------------------------------------------------------------------------------

def live_loop(w, monkeypatch, *steps):
    """The worker through the bridge. steps: what is asked (a dict) or done to the Floor (a function), each once the loop
    has gone round a few times since the one before. -> (code, events)"""
    w.bridge()
    monkeypatch.setattr(fl, "LIST_AGAIN", (0.05, 0.1))
    left, turns, real = list(steps), [0], fl._next

    def following(worker, commands, timeout):
        turns[0] += 1
        if turns[0] % 3 or not left:
            return real(worker, commands, timeout)
        step = left.pop(0)
        if callable(step):
            step()
            return real(worker, commands, timeout)
        return step
    monkeypatch.setattr(fl, "_next", following)
    monkeypatch.setattr(fl, "_stdin_commands", queue.Queue)
    return w.run("live", "--input", w.input(SLOTS), "--record", w.record)


def lists(events):
    return [e["list_ram"] for e in events if e["event"] == "list"]


def test_a_send_says_that_the_list_waits(on):
    lst = on.floor.namlist
    lst.put(lst.MODELS, 1)
    assert on.go()[-1]["list_ram"] == "waits" and lst.reads == 1


def test_the_live_look_asks_again_until_the_list_is_closed(on, monkeypatch):
    lst = on.floor.namlist
    lst.put(lst.MODELS, 1)
    code, events = live_loop(on, monkeypatch, {"do": "look", "look": "A"}, {"do": "save"}, {"do": "list"},
                             lambda: lst.put(lst.MODELS, 0), lambda: None, {"do": "quit"})
    saved = next(e for e in events if e["event"] == "saved")
    assert code == 0 and saved["list_ram"] == "waits" and lists(events) == ["live"], events
    assert next(e for e in events if e["event"] == "list")["tries"] > 1
    assert lst.listed() == DONE and lst.reads == 2


def test_a_send_that_waited_is_finished_by_the_live_look(on, monkeypatch):
    """Another worker than the one that wrote the kinds: it has them from the card."""
    lst = on.floor.namlist
    lst.put(lst.HOME, 0)
    assert on.go()[-1]["list_ram"] == "waits"
    lst.put(lst.HOME, 1)
    code, events = live_loop(on, monkeypatch, {"do": "list"}, lambda: None, {"do": "list"}, lambda: None, {"do": "quit"})
    assert code == 0 and lists(events) == ["live", "same"] and lst.listed() == DONE


def test_the_list_never_closes(on, monkeypatch):
    """Nothing is said and nothing written; the pauses grow; the worker still ends at once."""
    lst, tried = on.floor.namlist, []
    lst.put(lst.MODELS, 1)
    on.go()
    was = lst.listed()
    real = flist.again
    monkeypatch.setattr(flist, "again", lambda p, header, seconds=None: (tried.append(seconds), real(p, header, seconds))[1])
    code, events = live_loop(on, monkeypatch, {"do": "list"}, lambda: None, {"do": "quit"})
    assert code == 0 and lists(events) == [] and lst.listed() == was and lst.reads == 1
    assert len(tried) >= 2 and set(tried) == {0}


def test_the_pauses_grow(on, monkeypatch):
    now, pauses = [100.0], []
    w = fl.Live("x", "y", clock=lambda: now[0])
    w.st = type("State", (), {"waiting": None, "emmc_icons": b""})()
    link = type("Link", (), {"bulk": True, "checker": None, "close": lambda self: None})
    monkeypatch.setattr(fl, "live_connect", lambda st: link())
    monkeypatch.setattr(fl.floor_check, "start", lambda p: True)

    def busy(p, header, seconds=None):
        raise flist.Busy("in use")
    monkeypatch.setattr(flist, "again", busy)
    w.relist = (0, now[0])
    for _ in range(10):
        w.watch_list()
        pauses.append(w.relist[1] - now[0])
        w.watch_list()                                      # (not before its time)
        now[0] = w.relist[1]
    assert pauses == [5, 5, 10, 10, 20, 30, 60, 120, 300, 300]
    w.st.waiting = {}                                       # (a save goes first)
    w.watch_list()
    assert w.relist[0] == 10


def test_a_later_save_that_reaches_the_list_ends_the_asking(on, monkeypatch):
    lst = on.floor.namlist
    lst.put(lst.MODELS, 1)
    on.go()
    lst.put(lst.MODELS, 0)
    on.kinds = OLD
    monkeypatch.setattr(fl, "live_connect", fl.live_connect)
    code, events = live_loop(on, monkeypatch, {"do": "look", "look": "B"}, {"do": "list"}, lambda: None, lambda: None, {"do": "quit"})
    assert code == 0 and next(e for e in events if e["event"] == "saved")["list_ram"] in ("live", "same"), events
    assert lst.listed() == ([(21, 1), (22, 1), (30, 1)], 5) and lists(events) in ([], ["same"])


def test_asked_again_without_the_check_it_is_a_restart(on, monkeypatch):
    lst = on.floor.namlist
    lst.put(lst.MODELS, 1)
    on.go()
    monkeypatch.setenv("HX_FLOOR_CHECK", "0")
    code, events = live_loop(on, monkeypatch, {"do": "list"}, lambda: None, {"do": "quit"})
    assert code == 0 and lists(events) == ["restart"]
