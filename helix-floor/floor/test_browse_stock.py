"""The stock behaviour of the places that browse, as the stock code runs it in the emulator (browse_emu.py): per step
the load and select calls made (name, arguments, return address) and what changed. "Default" is compared with these.
The signal chain's traces are walks: the selected position after each press ("p" or "p/row byte"), each change one
select_block of it, and the return addresses of those calls.

A pytest module (python -m pytest -n 16 test_browse_stock.py in helix-floor/floor). Needs the stock firmware
(HX_FLOOR_HXF); BROWSE_IMAGE_HXF adds a built image (a BROWSE=0 --mix MNLFI build: Look A, the metronome, the IR filter,
NAM Full), which must behave the same but for what LOOK_A records. Both skip without their file.

The home wheel's (WHEEL_GOLDEN) turn the joystick wheel on the home screen over the same kinds of block, and are the
same on both images. The block picker's traces (PICKER_GOLDEN; browse_emu.py lists what stands for the core there)
step its columns by the joystick and the wheel over a plain block, a dual cab, an amp with cab, the split, the input,
the output and the favorites.

  python test_browse_stock.py IMAGE.hxf        prints the traces (the literals below, from the stock file)

(-p no:faulthandler hides the "access violation" lines Windows shows while the emulator maps its memory.)"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

STOCK = os.environ.get("HX_FLOOR_HXF")
BUILT = os.environ.get("BROWSE_IMAGE_HXF")
STATE = ("view", "loaded", "home_pending", "home_countdown", "list_setlist", "list_preset", "list_column",
         "list_countdown")
KNOB_PRESET, KNOB_WHEEL = 6, 7                                    # class 2 codes
UP, DOWN, LEFT, RIGHT, PRESET_PRESS, JOY_PRESS = 8, 9, 10, 11, 18, 19      # class 1 codes


def knob(code, delta):
    return ("knob %d %+d" % (code, delta), lambda r: r.knob(code, delta))


def key(code):
    return ("key %d" % code, lambda r: r.press(code))


def tick(n):
    return ("tick %d" % n, lambda r: r.tick(n))


def elsewhere(setlist, preset):
    return ("load %d.%d from elsewhere" % (setlist, preset), lambda r: r.external_preset(setlist, preset))


def home():
    return ("home", lambda r: r.home())


HOME_SCENARIOS = {
    "one step": [knob(KNOB_PRESET, 1), tick(29), tick(1), tick(40)],
    "two steps": [knob(KNOB_PRESET, 1), tick(20), knob(KNOB_PRESET, 1), tick(29), tick(1)],
    "a turn of five is one step": [knob(KNOB_PRESET, 5), tick(30)],
    "down wraps": [knob(KNOB_PRESET, -1), knob(KNOB_PRESET, -1), tick(30)],
    "many steps": [knob(KNOB_PRESET, 1)] * 6 + [tick(29), tick(1)],
    "back onto the loaded preset": [knob(KNOB_PRESET, 1), knob(KNOB_PRESET, -1), tick(30)],
    "a load from elsewhere while pending": [knob(KNOB_PRESET, 1), tick(5), elsewhere(0, 7), tick(30)],
    "the preset knob's press while pending": [knob(KNOB_PRESET, 1), key(PRESET_PRESS), tick(40), home(), tick(40)],
}

# (the preset list, opened with preset 0.0 loaded)
LIST_SCENARIOS = {
    "knob, then 40 ticks": [knob(KNOB_PRESET, 1), tick(19), tick(1), tick(20)],
    "two steps": [knob(KNOB_PRESET, 1), tick(10), knob(KNOB_PRESET, 1), tick(19), tick(1)],
    "many steps": [knob(KNOB_PRESET, 1)] * 10 + [tick(40)],
    "the wheel": [knob(KNOB_WHEEL, 1), knob(KNOB_WHEEL, 1), knob(KNOB_WHEEL, -1), tick(40)],
    "joystick down and up": [key(DOWN), key(DOWN), tick(20), key(UP), tick(20), key(UP), key(UP), tick(20)],
    "onto the loaded preset": [knob(KNOB_PRESET, 1), knob(KNOB_PRESET, -1), tick(20)],
    "preset knob press closes": [key(PRESET_PRESS), tick(20)],
    "joystick press closes": [key(JOY_PRESS), tick(20)],
    "close while counting": [knob(KNOB_PRESET, 1), key(JOY_PRESS), tick(40)],
    "setlist column, left while counting": [knob(KNOB_PRESET, 1), key(LEFT), tick(40)],
    "a setlist by right": [key(LEFT), key(DOWN), key(DOWN), tick(40), key(RIGHT), tick(40)],
    "a setlist by the preset knob's press": [key(LEFT), key(DOWN), tick(40), key(PRESET_PRESS), tick(40)],
    "a setlist by the joystick press": [key(LEFT), key(DOWN), tick(40), key(JOY_PRESS), tick(40)],
    "setlists by the knob": [key(LEFT), knob(KNOB_PRESET, 1), knob(KNOB_PRESET, 1), tick(40), key(RIGHT), tick(40)],
    "a load from elsewhere while counting": [knob(KNOB_PRESET, 1), tick(5), elsewhere(0, 7), tick(20)],
    "a load of the highlighted preset from elsewhere": [knob(KNOB_PRESET, 1), tick(5), elsewhere(0, 1), tick(20)],
}


def trace(rig, steps, keys=STATE):
    """[(step, calls made in it, the state that changed)]."""
    out, was = [], rig.state()
    for label, act in steps:
        rig.calls.clear()
        act(rig)
        now = rig.state()
        out.append((label, list(rig.calls), {k: now[k] for k in keys if now[k] != was[k]}))
        was = now
    return out


def run(path, kind, name):
    import browse_emu
    rig = browse_emu.Rig(path)
    if kind == "home":
        return rig.look_a, trace(rig, HOME_SCENARIOS[name])
    rig.preset_list(0, 0)
    return rig.look_a, trace(rig, LIST_SCENARIOS[name])


# --- the block picker ---
PICK_STATE = ("view", "column", "category", "type", "row", "tops", "lines", "block", "favorite", "model_own",
              "favorite_own", "splits", "sources")
AMP_KEY = 3                                                       # class 1 codes
FAVS = [(2, 0, 3), (3, 0, 1), (2, 0, 0), (5, 1, 2)]              # models (category, type, row) kept as favorites
TO_CATEGORIES = [key(LEFT), key(LEFT)]                            # from the models


def turn(delta):
    return knob(KNOB_WHEEL, delta)


def model_elsewhere(pos, model):
    return ("model %r at %d from elsewhere" % (model, pos), lambda r: r.external_model(pos, model))


def select_elsewhere(pos):
    return ("select %d from elsewhere" % pos, lambda r: r.external_select(pos))


def keep_cab(keep):
    return ("keep the second cab: %d" % keep, lambda r: r.setting(0x88, int(not keep)))


# a split's, an input's and an output's one column (with Look A a row: right and left step, down and up don't)
SOURCE_STEPS = [key(DOWN), key(DOWN), turn(1), key(UP), key(RIGHT), key(RIGHT), key(LEFT), key(JOY_PRESS)]

# name: (what picker() and favorites() are given, the steps)
PICKER_SCENARIOS = {
    "models by the joystick": ({}, [key(UP), key(DOWN), key(DOWN), key(UP), tick(40)]),
    "models by the wheel": ({}, [turn(1), turn(1), turn(-1), turn(-1), turn(-1)]),
    "into the columns and back": ({}, TO_CATEGORIES + [key(DOWN), key(RIGHT), key(DOWN), key(RIGHT), key(DOWN)]),
    "the columns by the wheel": ({}, TO_CATEGORIES + [turn(1), key(RIGHT), turn(1), key(RIGHT), turn(1)]),
    "back into the block's own column": ({"model": (2, 0, 2)}, [key(LEFT), key(RIGHT), key(LEFT), key(RIGHT)]),
    "a column by the press": ({}, TO_CATEGORIES + [key(DOWN), key(JOY_PRESS), key(JOY_PRESS), key(JOY_PRESS)]),
    "press closes": ({}, [key(DOWN), key(JOY_PRESS)]),
    "none clears": ({}, TO_CATEGORIES + [key(UP), key(UP), tick(40), key(JOY_PRESS)]),
    "empty block": ({"pos": 2, "model": None},
                    [key(DOWN), key(DOWN), key(RIGHT), key(DOWN), key(RIGHT), turn(1), key(JOY_PRESS)]),
    "dual cab, the first": ({"model": (14, 1, 0), "cab": 3}, [turn(1), turn(1), turn(-1), key(JOY_PRESS)]),
    "dual cab, the first, no keeping": ({"model": (14, 1, 0), "cab": 3}, [keep_cab(False), turn(1)]),
    "dual cab, the second": ({"model": (14, 1, 0), "cab": 3, "side": 1}, [turn(1), turn(-1)]),
    "amp and cab, the amp": ({"model": (11, 0, 0)}, [turn(1), turn(1)]),
    "amp and cab, the cab": ({"model": (11, 0, 0), "side": 1}, [turn(1), turn(1)]),
    "split type": ({"pos": 10, "model": None}, SOURCE_STEPS),
    "input": ({"pos": 0, "model": None}, SOURCE_STEPS),
    "output": ({"pos": 9, "model": None}, SOURCE_STEPS),
    "favorites": ({"favorite": 0, "favs": FAVS},
                  [key(DOWN), key(DOWN), turn(1), key(UP), key(RIGHT), tick(40), key(JOY_PRESS)]),
    "favorites, out and in": ({"favorite": 1, "favs": FAVS}, [key(LEFT), key(RIGHT), key(LEFT), key(JOY_PRESS)]),
    "from the models into favorites": ({"model": (2, 0, 1), "favs": FAVS},
                                       TO_CATEGORIES + [key(UP), tick(40), key(JOY_PRESS), key(DOWN)]),
    "the amp key": ({}, [key(AMP_KEY), key(RIGHT), key(DOWN), key(RIGHT)]),
    "a model from elsewhere": ({}, [model_elsewhere(1, (3, 1, 2)), turn(1), model_elsewhere(1, None)]),
    "a model from elsewhere, then a step": ({}, [turn(1), model_elsewhere(1, (2, 0, 5)), turn(1)]),
    "a preset loads from elsewhere": ({}, [turn(1), elsewhere(0, 7), tick(5)]),
    "a selection from elsewhere": ({}, [select_elsewhere(3), tick(5)]),
}


def run_picker(path, name):
    import browse_emu
    rig = browse_emu.Rig(path)
    given, steps = PICKER_SCENARIOS[name]
    given = dict(given)
    if "favs" in given:
        rig.favorites(given.pop("favs"))
    rig.picker(**given)
    return rig.look_a, trace(rig, steps, PICK_STATE)


# --- recorded from the stock file (python test_browse_stock.py STOCK) ---
GOLDEN = {
    ('home', 'one step'): [
        ('knob 6 +1', [], {'home_pending': 1, 'home_countdown': 30}),
        ('tick 29', [], {'home_countdown': 1}),
        ('tick 1', [('preset_load', (0, 1), 0x2808b68c)], {'loaded': (0, 1), 'home_countdown': 0}),
        ('tick 40', [], {}),
    ],
    ('home', 'two steps'): [
        ('knob 6 +1', [], {'home_pending': 1, 'home_countdown': 30}),
        ('tick 20', [], {'home_countdown': 10}),
        ('knob 6 +1', [], {'home_pending': 2, 'home_countdown': 30}),
        ('tick 29', [], {'home_countdown': 1}),
        ('tick 1', [('preset_load', (0, 2), 0x2808b68c)], {'loaded': (0, 2), 'home_countdown': 0}),
    ],
    ('home', 'a turn of five is one step'): [
        ('knob 6 +5', [], {'home_pending': 1, 'home_countdown': 30}),
        ('tick 30', [('preset_load', (0, 1), 0x2808b68c)], {'loaded': (0, 1), 'home_countdown': 0}),
    ],
    ('home', 'down wraps'): [
        ('knob 6 -1', [], {'home_pending': 127, 'home_countdown': 30}),
        ('knob 6 -1', [], {'home_pending': 126}),
        ('tick 30', [('preset_load', (0, 126), 0x2808b68c)], {'loaded': (0, 126), 'home_countdown': 0}),
    ],
    ('home', 'many steps'): [
        ('knob 6 +1', [], {'home_pending': 1, 'home_countdown': 30}),
        ('knob 6 +1', [], {'home_pending': 2}),
        ('knob 6 +1', [], {'home_pending': 3}),
        ('knob 6 +1', [], {'home_pending': 4}),
        ('knob 6 +1', [], {'home_pending': 5}),
        ('knob 6 +1', [], {'home_pending': 6}),
        ('tick 29', [], {'home_countdown': 1}),
        ('tick 1', [('preset_load', (0, 6), 0x2808b68c)], {'loaded': (0, 6), 'home_countdown': 0}),
    ],
    ('home', 'back onto the loaded preset'): [
        ('knob 6 +1', [], {'home_pending': 1, 'home_countdown': 30}),
        ('knob 6 -1', [], {'home_pending': 0}),
        ('tick 30', [('preset_load', (0, 0), 0x2808b68c)], {'home_countdown': 0}),
    ],
    ('home', 'a load from elsewhere while pending'): [
        ('knob 6 +1', [], {'home_pending': 1, 'home_countdown': 30}),
        ('tick 5', [], {'home_countdown': 25}),
        ('load 0.7 from elsewhere', [], {'loaded': (0, 7), 'home_pending': 7}),
        ('tick 30', [('preset_load', (0, 7), 0x2808b68c)], {'home_countdown': 0}),
    ],
    ('home', "the preset knob's press while pending"): [
        ('knob 6 +1', [], {'home_pending': 1, 'home_countdown': 30}),
        ('key 18', [], {'view': 4}),
        ('tick 40', [], {}),
        ('home', [], {'view': 0, 'home_pending': 0, 'home_countdown': 0}),
        ('tick 40', [], {}),
    ],
    ('list', 'knob, then 40 ticks'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('tick 19', [], {'list_countdown': 1}),
        ('tick 1', [('preset_load', (0, 1), 0x2808b68c)], {'loaded': (0, 1), 'list_countdown': 0}),
        ('tick 20', [], {}),
    ],
    ('list', 'two steps'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('tick 10', [], {'list_countdown': 10}),
        ('knob 6 +1', [], {'list_preset': 2, 'list_countdown': 20}),
        ('tick 19', [], {'list_countdown': 1}),
        ('tick 1', [('preset_load', (0, 2), 0x2808b68c)], {'loaded': (0, 2), 'list_countdown': 0}),
    ],
    ('list', 'many steps'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('knob 6 +1', [], {'list_preset': 2}),
        ('knob 6 +1', [], {'list_preset': 3}),
        ('knob 6 +1', [], {'list_preset': 4}),
        ('knob 6 +1', [], {'list_preset': 5}),
        ('knob 6 +1', [], {'list_preset': 6}),
        ('knob 6 +1', [], {'list_preset': 7}),
        ('knob 6 +1', [], {'list_preset': 8}),
        ('knob 6 +1', [], {'list_preset': 9}),
        ('knob 6 +1', [], {'list_preset': 10}),
        ('tick 40', [('preset_load', (0, 10), 0x2808b68c)], {'loaded': (0, 10), 'list_countdown': 0}),
    ],
    ('list', 'the wheel'): [
        ('knob 7 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('knob 7 +1', [], {'list_preset': 2}),
        ('knob 7 -1', [], {'list_preset': 1}),
        ('tick 40', [('preset_load', (0, 1), 0x2808b68c)], {'loaded': (0, 1), 'list_countdown': 0}),
    ],
    ('list', 'joystick down and up'): [
        ('key 9', [], {'list_preset': 1, 'list_countdown': 20}),
        ('key 9', [], {'list_preset': 2}),
        ('tick 20', [('preset_load', (0, 2), 0x2808b68c)], {'loaded': (0, 2), 'list_countdown': 0}),
        ('key 8', [], {'list_preset': 1, 'list_countdown': 20}),
        ('tick 20', [('preset_load', (0, 1), 0x2808b68c)], {'loaded': (0, 1), 'list_countdown': 0}),
        ('key 8', [], {'list_preset': 0, 'list_countdown': 20}),
        ('key 8', [], {}),
        ('tick 20', [('preset_load', (0, 0), 0x2808b68c)], {'loaded': (0, 0), 'list_countdown': 0}),
    ],
    ('list', 'onto the loaded preset'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('knob 6 -1', [], {'list_preset': 0}),
        ('tick 20', [('preset_load', (0, 0), 0x2808b68c)], {'list_countdown': 0}),
    ],
    ('list', 'preset knob press closes'): [
        ('key 18', [], {'view': 0}),
        ('tick 20', [], {}),
    ],
    ('list', 'joystick press closes'): [
        ('key 19', [], {'view': 0}),
        ('tick 20', [], {}),
    ],
    ('list', 'close while counting'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('key 19', [], {'view': 0}),
        ('tick 40', [], {}),
    ],
    ('list', 'setlist column, left while counting'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('key 10', [], {'list_column': 0}),
        ('tick 40', [('preset_load', (0, 1), 0x2808b68c)], {'loaded': (0, 1), 'list_countdown': 0}),
    ],
    ('list', 'a setlist by right'): [
        ('key 10', [], {'list_column': 0}),
        ('key 9', [], {'list_setlist': 1}),
        ('key 9', [], {'list_setlist': 2}),
        ('tick 40', [], {}),
        ('key 11', [('preset_load', (2, 0), 0x280d1012)], {'loaded': (2, 0), 'list_column': 1}),
        ('tick 40', [], {}),
    ],
    ('list', "a setlist by the preset knob's press"): [
        ('key 10', [], {'list_column': 0}),
        ('key 9', [], {'list_setlist': 1}),
        ('tick 40', [], {}),
        ('key 18', [('preset_load', (1, 0), 0x280d1012)], {'loaded': (1, 0), 'list_column': 1}),
        ('tick 40', [], {}),
    ],
    ('list', 'a setlist by the joystick press'): [
        ('key 10', [], {'list_column': 0}),
        ('key 9', [], {'list_setlist': 1}),
        ('tick 40', [], {}),
        ('key 19', [('preset_load', (1, 0), 0x280d1012)], {'loaded': (1, 0), 'list_column': 1}),
        ('tick 40', [], {}),
    ],
    ('list', 'setlists by the knob'): [
        ('key 10', [], {'list_column': 0}),
        ('knob 6 +1', [], {'list_setlist': 1}),
        ('knob 6 +1', [], {'list_setlist': 2}),
        ('tick 40', [], {}),
        ('key 11', [('preset_load', (2, 0), 0x280d1012)], {'loaded': (2, 0), 'list_column': 1}),
        ('tick 40', [], {}),
    ],
    ('list', 'a load from elsewhere while counting'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('tick 5', [], {'list_countdown': 15}),
        ('load 0.7 from elsewhere', [], {'loaded': (0, 7), 'list_preset': 7}),
        ('tick 20', [('preset_load', (0, 7), 0x2808b68c)], {'list_countdown': 0}),
    ],
    ('list', 'a load of the highlighted preset from elsewhere'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('tick 5', [], {'list_countdown': 15}),
        ('load 0.1 from elsewhere', [], {'loaded': (0, 1)}),
        ('tick 20', [('preset_load', (0, 1), 0x2808b68c)], {'list_countdown': 0}),
    ],
}
# Look A shows the preset list in two columns and replays the joystick into the stock keys: down / up move by two,
# left moves by one within a row (from the first column: to the setlists, as the stock). Recorded from a Look A build.
LOOK_A = {
    ('list', 'joystick down and up'): [
        ('key 9', [], {'list_preset': 2, 'list_countdown': 20}),
        ('key 9', [], {'list_preset': 4}),
        ('tick 20', [('preset_load', (0, 4), 0x2808b68c)], {'loaded': (0, 4), 'list_countdown': 0}),
        ('key 8', [], {'list_preset': 2, 'list_countdown': 20}),
        ('tick 20', [('preset_load', (0, 2), 0x2808b68c)], {'loaded': (0, 2), 'list_countdown': 0}),
        ('key 8', [], {'list_preset': 0, 'list_countdown': 20}),
        ('key 8', [], {}),
        ('tick 20', [('preset_load', (0, 0), 0x2808b68c)], {'loaded': (0, 0), 'list_countdown': 0}),
    ],
    ('list', 'setlist column, left while counting'): [
        ('knob 6 +1', [], {'list_preset': 1, 'list_countdown': 20}),
        ('key 10', [], {'list_preset': 0}),
        ('tick 40', [('preset_load', (0, 0), 0x2808b68c)], {'list_countdown': 0}),
    ],
}
# --- end of the recorded traces ---


def images():
    return [pytest.param(p, id=i, marks=[] if p and os.path.exists(p) else [pytest.mark.skip(reason=f"set {v}")])
            for p, i, v in ((STOCK, "stock", "HX_FLOOR_HXF"), (BUILT, "built", "BROWSE_IMAGE_HXF"))]


# --- the signal chain: the cursor on the home screen ---
# (row A, row B or None, split column, merge column, row B's own input, row B's own output) for path 1 and path 2
ROW_A_ONLY = ("x.x....x", None, None, None, False, False)
EMPTY_PATH = ("........", None, None, None, False, False)
CHAIN_LAYOUTS = {
    "row A only": (ROW_A_ONLY, ("...x....", None, None, None, False, False)),
    "a split and merge": (("x.x.....", ".x......", 1, 5, False, False), EMPTY_PATH),
    "both paths split": (("x.x.....", "...x....", 2, 6, False, False), (".x......", "..x.....", 1, 4, False, False)),
    "row B with its own input": (("x.x.....", "x.......", 0, 6, True, False), ROW_A_ONLY),
    "row B with its own output": (("x.x.....", ".....x..", 2, 8, False, True), ROW_A_ONLY),
    "row B with its own input and output": (("x.......", "x.x.....", 0, 8, True, True),
                                            ("..x.....", ".x......", 0, 5, True, False)),
    "dual blocks": (("d.a.x...", ".d......", 1, 5, False, False), ("a.......", None, None, None, False, False)),
    "dual blocks, row B with its own input and output": (("da......", "a.d.....", 0, 8, True, True),
                                                         ("....d...", None, None, None, False, False)),
}
STARTS = (0, 1, 4, 10, 19, 22)                  # input A, two slots, the split, the merge, a slot of path 2
# the dual blocks started from with the second half selected
SECOND_HALVES = {"dual blocks": (1, 3, 12, 21), "dual blocks, row B with its own input and output": (1, 2, 11, 13, 25)}


def start_of(what):
    """Where a walk starts, from its name: (position, half)."""
    position, _, half = what.split()[-1].partition("/") if "from" in what else ("0", "", "")
    return int(position), int(half or 0)


def walk(rig, layout, spillover=False):
    """{what: (the selected position after each press, the selects called, their return addresses)}."""
    out = {}

    def moves(what, acts):
        start, half = start_of(what)
        rig.chain(CHAIN_LAYOUTS[layout], start, spillover)
        if half:
            rig.external_select(start, half)
        seen, called, back = [], [], set()
        for act in acts:
            rig.calls.clear()
            act()
            seen.append(rig.state()["selected"])
            called += [a for n, a, _ in rig.calls]
            assert all(n == "select_block" for n, _, _ in rig.calls), rig.calls
            back |= {r for _, _, r in rig.calls}
        moved = [s for k, s in enumerate(seen) if s != (seen[k - 1] if k else (start, half))]
        assert called == moved, (what, called, seen)
        out[what] = (" ".join(f"{p}" if not r else f"{p}/{r}" for p, r in seen), sorted(back))

    moves("right", [lambda: rig.press(RIGHT)] * 24)
    moves("left", [lambda: rig.press(LEFT)] * 24)
    for start in STARTS:
        moves(f"down from {start}", [lambda: rig.press(DOWN)] * 5)
        moves(f"up from {start}", [lambda: rig.press(UP)] * 5)
    for start in SECOND_HALVES.get(layout, ()):
        for what, key in (("right", RIGHT), ("left", LEFT), ("down", DOWN), ("up", UP)):
            moves(f"{what} from {start}/1", [lambda: rig.press(key)] * 3)
    return out


def wheel(rig):
    """The joystick wheel moving the cursor: held (setting 104 at 0), or not held (104 at 1)."""
    out = {}
    for setting, held in ((0, True), (0, False), (1, False), (1, True)):
        rig.setting(0x68, setting)
        rig.chain(CHAIN_LAYOUTS["a split and merge"], 1)
        rig.calls.clear()
        if held:
            rig.key(JOY_PRESS, 1)
        seen = []
        for delta in (1, 1, 1, -1, 5):
            rig.knob(KNOB_WHEEL, delta)
            seen.append(rig.state()["selected"][0])
        if held:
            rig.key(JOY_PRESS, 2)
        out[f"104 = {setting}, {'held' if held else 'not held'}"] = (seen, rig.view())
    return out


def chain_literal(got):
    if isinstance(got[0], str):
        return "(%r,\n            [%s])" % (got[0], ", ".join(hex(r) for r in got[1]))
    return repr(got)


def run_chain(path, name):
    import browse_emu
    rig = browse_emu.Rig(path)
    if name == "wheel":
        return wheel(rig)
    if name == "spillover":
        return walk(rig, "a split and merge", spillover=True)
    return walk(rig, name)


CHAINS = list(CHAIN_LAYOUTS) + ["wheel", "spillover"]
# --- recorded from the stock file ---
CHAIN_GOLDEN = {
    'row A only': {
        'right': ('1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4',
            [0x280d2a4c, 0x280d2ac6, 0x280d2b44]),
        'left': ('9 8 7 6 5 4 3 2 1 0 9 8 7 6 5 4 3 2 1 0 9 8 7 6',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b04]),
        'down from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d2f9a]),
        'up from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d313e]),
        'down from 1': ('21 1 21 1 21',
            [0x280d2d5a]),
        'up from 1': ('21 1 21 1 21',
            [0x280d2d5a]),
        'down from 4': ('24 4 24 4 24',
            [0x280d2d5a]),
        'up from 4': ('24 4 24 4 24',
            [0x280d2d5a]),
        'down from 10': ('21 1 21 1 21',
            [0x280d2d5a]),
        'up from 10': ('21 1 21 1 21',
            [0x280d2d5a]),
        'down from 19': ('21 1 21 1 21',
            [0x280d2d5a]),
        'up from 19': ('21 1 21 1 21',
            [0x280d2d5a]),
        'down from 22': ('2 22 2 22 2',
            [0x280d2d5a]),
        'up from 22': ('2 22 2 22 2',
            [0x280d2d5a]),
    },
    'a split and merge': {
        'right': ('1 10 2 3 4 5 19 6 7 8 9 0 1 10 2 3 4 5 19 6 7 8 9 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 6 19 5 4 3 2 10 1 0 9 8 7 6 19 5 4 3 2 10 1 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2ae2, 0x280d2c52]),
        'down from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d2f9a]),
        'up from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d313e]),
        'down from 1': ('11 21 1 11 21',
            [0x280d2d5a]),
        'up from 1': ('21 11 1 21 11',
            [0x280d2d5a]),
        'down from 4': ('14 24 4 14 24',
            [0x280d2d5a]),
        'up from 4': ('24 14 4 24 14',
            [0x280d2d5a]),
        'down from 10': ('12 22 2 12 22',
            [0x280d2d5a]),
        'up from 10': ('22 12 2 22 12',
            [0x280d2d5a]),
        'down from 19': ('16 26 6 16 26',
            [0x280d2d5a]),
        'up from 19': ('26 16 6 26 16',
            [0x280d2d5a]),
        'down from 22': ('2 12 22 2 12',
            [0x280d2d5a]),
        'up from 22': ('12 2 22 12 2',
            [0x280d2d5a]),
    },
    'both paths split': {
        'right': ('1 2 10 3 4 5 6 19 7 8 9 0 1 2 10 3 4 5 6 19 7 8 9 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 19 6 5 4 3 10 2 1 0 9 8 7 19 6 5 4 3 10 2 1 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2ae2, 0x280d2c52]),
        'down from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d2f9a]),
        'up from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d331e]),
        'down from 1': ('11 21 31 1 11',
            [0x280d2d5a]),
        'up from 1': ('31 21 11 1 31',
            [0x280d2d5a]),
        'down from 4': ('14 24 34 4 14',
            [0x280d2d5a]),
        'up from 4': ('34 24 14 4 34',
            [0x280d2d5a]),
        'down from 10': ('13 23 33 3 13',
            [0x280d2d5a]),
        'up from 10': ('33 23 13 3 33',
            [0x280d2d5a]),
        'down from 19': ('17 27 37 7 17',
            [0x280d2d5a]),
        'up from 19': ('37 27 17 7 37',
            [0x280d2d5a]),
        'down from 22': ('32 2 12 22 32',
            [0x280d2d5a]),
        'up from 22': ('12 2 32 22 12',
            [0x280d2d5a]),
    },
    'row B with its own input': {
        'right': ('1 2 3 4 5 6 19 7 8 9 0 1 2 3 4 5 6 19 7 8 9 0 1 2',
            [0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 19 6 5 4 3 2 1 0 9 8 7 19 6 5 4 3 2 1 0 9 8',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b9e, 0x280d2c52]),
        'down from 0': ('10/1 20 0 10/1 20',
            [0x280d2e14, 0x280d2f9a, 0x280d30f0]),
        'up from 0': ('20 10/1 0 20 10/1',
            [0x280d2e14, 0x280d3004, 0x280d332c]),
        'down from 1': ('11 21 1 11 21',
            [0x280d2d5a]),
        'up from 1': ('21 11 1 21 11',
            [0x280d2d5a]),
        'down from 4': ('14 24 4 14 24',
            [0x280d2d5a]),
        'up from 4': ('24 14 4 24 14',
            [0x280d2d5a]),
        'down from 10': ('21 1 11 21 1',
            [0x280d2d5a, 0x280d3004]),
        'up from 10': ('1 21 11 1 21',
            [0x280d2d5a, 0x280d3004]),
        'down from 19': ('17 27 7 17 27',
            [0x280d2d5a]),
        'up from 19': ('27 17 7 27 17',
            [0x280d2d5a]),
        'down from 22': ('2 12 22 2 12',
            [0x280d2d5a]),
        'up from 22': ('12 2 22 12 2',
            [0x280d2d5a]),
    },
    'row B with its own output': {
        'right': ('1 2 10 3 4 5 6 7 8 9 0 1 2 10 3 4 5 6 7 8 9 0 1 2',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 6 5 4 3 10 2 1 0 9 8 7 6 5 4 3 10 2 1 0 9 8',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2ae2]),
        'down from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d2f9a]),
        'up from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d313e]),
        'down from 1': ('11 21 1 11 21',
            [0x280d2d5a]),
        'up from 1': ('21 11 1 21 11',
            [0x280d2d5a]),
        'down from 4': ('14 24 4 14 24',
            [0x280d2d5a]),
        'up from 4': ('24 14 4 24 14',
            [0x280d2d5a]),
        'down from 10': ('13 23 3 13 23',
            [0x280d2d5a]),
        'up from 10': ('23 13 3 23 13',
            [0x280d2d5a]),
        'down from 19': ('28 8 18 28 8',
            [0x280d2d5a]),
        'up from 19': ('8 28 18 8 28',
            [0x280d2d5a, 0x280d341c]),
        'down from 22': ('2 12 22 2 12',
            [0x280d2d5a]),
        'up from 22': ('12 2 22 12 2',
            [0x280d2d5a]),
    },
    'row B with its own input and output': {
        'right': ('1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4',
            [0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 6 5 4 3 2 1 0 9 8 7 6 5 4 3 2 1 0 9 8 7 6',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b9e]),
        'down from 0': ('10/1 20 30/1 0 10/1',
            [0x280d2e14, 0x280d2f9a, 0x280d30f0]),
        'up from 0': ('30/1 20 10/1 0 30/1',
            [0x280d3004, 0x280d30c6, 0x280d315c]),
        'down from 1': ('11 21 31 1 11',
            [0x280d2d5a]),
        'up from 1': ('31 21 11 1 31',
            [0x280d2d5a]),
        'down from 4': ('14 24 34 4 14',
            [0x280d2d5a]),
        'up from 4': ('34 24 14 4 34',
            [0x280d2d5a]),
        'down from 10': ('21 31 1 11 21',
            [0x280d2d5a, 0x280d3004]),
        'up from 10': ('1 31 21 11 1',
            [0x280d2d5a, 0x280d3004]),
        'down from 19': ('28 38 8 18 28',
            [0x280d2d5a]),
        'up from 19': ('8 38 28 18 8',
            [0x280d2d5a, 0x280d341c]),
        'down from 22': ('32 2 12 22 32',
            [0x280d2d5a]),
        'up from 22': ('12 2 32 22 12',
            [0x280d2d5a]),
    },
    'dual blocks': {
        'right': ('1 10 2 3 4 5 19 6 7 8 9 0 1 10 2 3 4 5 19 6 7 8 9 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 6 19 5 4 3 2 10 1 0 9 8 7 6 19 5 4 3 2 10 1 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2ae2, 0x280d2c52]),
        'down from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d2f9a]),
        'up from 0': ('20 0 20 0 20',
            [0x280d2e14, 0x280d313e]),
        'down from 1': ('11 21 1 11 21',
            [0x280d2d5a]),
        'up from 1': ('21 11 1 21 11',
            [0x280d2d5a]),
        'down from 4': ('14 24 4 14 24',
            [0x280d2d5a]),
        'up from 4': ('24 14 4 24 14',
            [0x280d2d5a]),
        'down from 10': ('12 22 2 12 22',
            [0x280d2d5a]),
        'up from 10': ('22 12 2 22 12',
            [0x280d2d5a]),
        'down from 19': ('16 26 6 16 26',
            [0x280d2d5a]),
        'up from 19': ('26 16 6 26 16',
            [0x280d2d5a]),
        'down from 22': ('2 12 22 2 12',
            [0x280d2d5a]),
        'up from 22': ('12 2 22 12 2',
            [0x280d2d5a]),
        'right from 1/1': ('10 2 3',
            [0x280d29d6, 0x280d2a4c]),
        'left from 1/1': ('0 9 8',
            [0x280d29d6, 0x280d2a4c, 0x280d2ae2]),
        'down from 1/1': ('11 21 1',
            [0x280d2d5a]),
        'up from 1/1': ('21 11 1',
            [0x280d2d5a]),
        'right from 3/1': ('4 5 19',
            [0x280d2a4c]),
        'left from 3/1': ('2 10 1',
            [0x280d2a4c, 0x280d2ac6]),
        'down from 3/1': ('13 23 3',
            [0x280d2d5a]),
        'up from 3/1': ('23 13 3',
            [0x280d2d5a]),
        'right from 12/1': ('13 14 15',
            [0x280d2a4c]),
        'left from 12/1': ('11 0 9',
            [0x280d29d6, 0x280d2a4c, 0x280d2ae2]),
        'down from 12/1': ('22 2 12',
            [0x280d2d5a]),
        'up from 12/1': ('2 22 12',
            [0x280d2d5a]),
        'right from 21/1': ('22 23 24',
            [0x280d2a4c]),
        'left from 21/1': ('20 29 28',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b04]),
        'down from 21/1': ('1 11 21',
            [0x280d2d5a]),
        'up from 21/1': ('11 1 21',
            [0x280d2d5a]),
    },
    'dual blocks, row B with its own input and output': {
        'right': ('1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4',
            [0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 6 5 4 3 2 1 0 9 8 7 6 5 4 3 2 1 0 9 8 7 6',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b9e]),
        'down from 0': ('10/1 20 0 10/1 20',
            [0x280d2e14, 0x280d2f9a, 0x280d30f0]),
        'up from 0': ('20 10/1 0 20 10/1',
            [0x280d2e14, 0x280d3004, 0x280d332c]),
        'down from 1': ('11 21 1 11 21',
            [0x280d2d5a]),
        'up from 1': ('21 11 1 21 11',
            [0x280d2d5a]),
        'down from 4': ('14 24 4 14 24',
            [0x280d2d5a]),
        'up from 4': ('24 14 4 24 14',
            [0x280d2d5a]),
        'down from 10': ('21 1 11 21 1',
            [0x280d2d5a, 0x280d3004]),
        'up from 10': ('1 21 11 1 21',
            [0x280d2d5a, 0x280d3004]),
        'down from 19': ('28 8 18 28 8',
            [0x280d2d5a]),
        'up from 19': ('8 28 18 8 28',
            [0x280d2d5a, 0x280d341c]),
        'down from 22': ('2 12 22 2 12',
            [0x280d2d5a]),
        'up from 22': ('12 2 22 12 2',
            [0x280d2d5a]),
        'right from 1/1': ('2 3 4',
            [0x280d2a4c]),
        'left from 1/1': ('0 9 8',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b9e]),
        'down from 1/1': ('11 21 1',
            [0x280d2d5a]),
        'up from 1/1': ('21 11 1',
            [0x280d2d5a]),
        'right from 2/1': ('3 4 5',
            [0x280d2a4c]),
        'left from 2/1': ('1 0 9',
            [0x280d2a4c, 0x280d2ae2, 0x280d2b9e]),
        'down from 2/1': ('12 22 2',
            [0x280d2d5a]),
        'up from 2/1': ('22 12 2',
            [0x280d2d5a]),
        'right from 11/1': ('12 13 14',
            [0x280d2a4c]),
        'left from 11/1': ('10 10/1 19/1',
            [0x280d2ac6, 0x280d2bde, 0x280d2c2c]),
        'down from 11/1': ('21 1 11',
            [0x280d2d5a]),
        'up from 11/1': ('1 21 11',
            [0x280d2d5a]),
        'right from 13/1': ('14 15 16',
            [0x280d2a4c]),
        'left from 13/1': ('12 11 10',
            [0x280d2a4c, 0x280d2ac6]),
        'down from 13/1': ('23 3 13',
            [0x280d2d5a]),
        'up from 13/1': ('3 23 13',
            [0x280d2d5a]),
        'right from 25/1': ('26 27 28',
            [0x280d2a4c]),
        'left from 25/1': ('24 23 22',
            [0x280d2a4c]),
        'down from 25/1': ('5 15 25',
            [0x280d2d5a]),
        'up from 25/1': ('15 5 25',
            [0x280d2d5a]),
    },
    'wheel': {
        '104 = 0, held': ([10, 2, 3, 2, 3], 0),
        '104 = 0, not held': ([1, 1, 1, 1, 1], 0),
        '104 = 1, not held': ([10, 2, 3, 2, 3], 0),
        '104 = 1, held': ([1, 1, 1, 1, 1], 0),
    },
    'spillover': {
        'right': ('1 10 2 3 4 5 19 6 7 8 9 0 1 10 2 3 4 5 19 6 7 8 9 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2b78]),
        'left': ('9 8 7 6 19 5 4 3 2 10 1 0 9 8 7 6 19 5 4 3 2 10 1 0',
            [0x280d29d6, 0x280d2a4c, 0x280d2ac6, 0x280d2ae2, 0x280d2c52]),
        'down from 0': ('0 0 0 0 0',
            []),
        'up from 0': ('0 0 0 0 0',
            []),
        'down from 1': ('11 1 11 1 11',
            [0x280d30ac]),
        'up from 1': ('11 1 11 1 11',
            [0x280d30ac]),
        'down from 4': ('14 4 14 4 14',
            [0x280d30ac]),
        'up from 4': ('14 4 14 4 14',
            [0x280d30ac]),
        'down from 10': ('10 10 10 10 10',
            []),
        'up from 10': ('10 10 10 10 10',
            []),
        'down from 19': ('19 19 19 19 19',
            []),
        'up from 19': ('19 19 19 19 19',
            []),
        'down from 22': ('1 11 1 11 1',
            [0x280d2f4c, 0x280d30ac]),
        'up from 22': ('1 11 1 11 1',
            [0x280d2f4c, 0x280d30ac]),
    },
}
# --- end of the recorded chain traces ---


# --- the picker's traces, recorded from the stock file ---
PICKER_GOLDEN = {
    'models by the joystick': [
        ('key 8', [], {}),
        ('key 9', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('key 9', [('block_assignModel', (0, 1, (0, 100, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (0, 0, 2),
            'block': (0, (2, 0, 2), None)}),
        ('key 8', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('tick 40', [], {}),
    ],
    'models by the wheel': [
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 100, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (0, 0, 2),
            'block': (0, (2, 0, 2), None)}),
        ('knob 7 -1', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('knob 7 -1', [('block_assignModel', (0, 1, (0, 388, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 0), 'lines': (0, 0, 0),
            'block': (0, (2, 0, 0), None)}),
        ('knob 7 -1', [], {}),
    ],
    'into the columns and back': [
        ('key 10', [], {'column': 1}),
        ('key 10', [], {'column': 0}),
        ('key 9', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 11', [], {'column': 1}),
        ('key 9', [], {'type': (1, 0), 'lines': (3, 1, 0)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 124, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 1, 0), None)}),
        ('key 9', [('block_assignModel', (0, 1, (0, 126, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (3, 1, 1),
            'block': (0, (3, 1, 1), None)}),
    ],
    'the columns by the wheel': [
        ('key 10', [], {'column': 1}),
        ('key 10', [], {'column': 0}),
        ('knob 7 +1', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 11', [], {'column': 1}),
        ('knob 7 +1', [], {'type': (1, 0), 'lines': (3, 1, 0)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 124, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 1, 0), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 126, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (3, 1, 1),
            'block': (0, (3, 1, 1), None)}),
    ],
    "back into the block's own column": [
        ('key 10', [], {'column': 1}),
        ('key 11', [], {'column': 2, 'model_own': 1}),
        ('key 10', [], {'column': 1}),
        ('key 11', [], {'column': 2}),
    ],
    'a column by the press': [
        ('key 10', [], {'column': 1}),
        ('key 10', [], {'column': 0}),
        ('key 9', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 19', [], {'column': 1}),
        ('key 19', [('block_assignModel', (0, 1, (0, 119, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 0, 0), None)}),
        ('key 19', [], {'view': 0}),
    ],
    'press closes': [
        ('key 9', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('key 19', [], {'view': 0}),
    ],
    'none clears': [
        ('key 10', [], {'column': 1}),
        ('key 10', [], {'column': 0}),
        ('key 8', [], {'category': (0, 0)}),
        ('key 8', [], {}),
        ('tick 40', [], {}),
        ('key 19', [('helixCore_clearBlock', (0, 1), 0x280cb676),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'view': 0, 'block': None}),
    ],
    'empty block': [
        ('key 9', [], {'category': (2, 0), 'lines': (2, 0, 0)}),
        ('key 9', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 11', [], {'column': 1}),
        ('key 9', [], {'type': (1, 0), 'lines': (3, 1, 0)}),
        ('key 11', [('block_assignModel', (0, 2, (0, 124, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 1, 0), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 2, (0, 126, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (3, 1, 1),
            'block': (0, (3, 1, 1), None)}),
        ('key 19', [], {'view': 0}),
    ],
    'dual cab, the first': [
        ('knob 7 +1', [('helixCore_getModelIdB', (0, 1, 798), 0x280cacac),
            ('block_assignModel', (0, 1, (1, 802, 798)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (1, (14, 1, 1), (14, 1, 3))}),
        ('knob 7 +1', [('helixCore_getModelIdB', (0, 1, 798), 0x280cacac),
            ('block_assignModel', (0, 1, (1, 721, 798)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (0, 0, 2),
            'block': (1, (14, 1, 2), (14, 1, 3))}),
        ('knob 7 -1', [('helixCore_getModelIdB', (0, 1, 798), 0x280cacdc),
            ('block_assignModel', (0, 1, (1, 802, 798)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (1, (14, 1, 1), (14, 1, 3))}),
        ('key 19', [], {'view': 0}),
    ],
    'dual cab, the first, no keeping': [
        ('keep the second cab: 0', [], {}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (1, 802, 802)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (1, (14, 1, 1), (14, 1, 1))}),
    ],
    'dual cab, the second': [
        ('knob 7 +1', [('helixCore_getModelIdA', (0, 1, 796), 0x280cabf0),
            ('helixCore_setBlockModel', (0, 1, (1, 796, 722)), 0x280cabfc),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 4), 'lines': (0, 0, 4),
            'block': (1, (14, 1, 0), (14, 1, 4))}),
        ('knob 7 -1', [('helixCore_getModelIdA', (0, 1, 796), 0x280cac4e),
            ('helixCore_setBlockModel', (0, 1, (1, 796, 798)), 0x280cac5a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 3), 'lines': (0, 0, 3),
            'block': (1, (14, 1, 0), (14, 1, 3))}),
    ],
    'amp and cab, the amp': [
        ('knob 7 +1', [('block_assignModel', (0, 1, (1, 35, 795)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (1, (11, 0, 1), (14, 0, 0))}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (1, 36, 699)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (0, 0, 2),
            'block': (1, (11, 0, 2), (14, 0, 4))}),
    ],
    'amp and cab, the cab': [
        ('knob 7 +1', [('helixCore_getModelIdA', (0, 1, 44), 0x280cabf0),
            ('helixCore_setBlockModel', (0, 1, (1, 44, 754)), 0x280cabfc),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 23), 'lines': (0, 0, 5),
            'block': (1, (11, 0, 0), (14, 0, 23))}),
        ('knob 7 +1', [('helixCore_getModelIdA', (0, 1, 44), 0x280cabf0),
            ('helixCore_setBlockModel', (0, 1, (1, 44, 714)), 0x280cabfc),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 24), 'lines': (0, 0, 6),
            'block': (1, (11, 0, 0), (14, 0, 24))}),
    ],
    'split type': [
        ('key 9', [('helixCore_setSplitType', (0, 0, 256), 0x280cb4a4)], {'row': (1, 0), 'lines': (0, 0, 1),
            'splits': {0: 256}}),
        ('key 9', [('helixCore_setSplitType', (0, 0, 258), 0x280cb4a4)], {'row': (2, 0), 'lines': (0, 0, 2),
            'splits': {0: 258}}),
        ('knob 7 +1', [('helixCore_setSplitType', (0, 0, 563), 0x280caeb8)], {'row': (3, 0), 'splits': {0: 563}}),
        ('key 8', [('helixCore_setSplitType', (0, 0, 258), 0x280cb558)], {'row': (2, 0), 'lines': (0, 0, 1),
            'splits': {0: 258}}),
        ('key 11', [], {}),
        ('key 11', [], {}),
        ('key 10', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'input': [
        ('key 9', [('helixCore_setPathInput', (0, 0, 2), 0x280cb00e)], {'category': (2, 0), 'sources': {0: 2}}),
        ('key 9', [('helixCore_setPathInput', (0, 0, 3), 0x280cb00e)], {'category': (3, 0), 'lines': (2, 0, 0),
            'sources': {0: 3}}),
        ('knob 7 +1', [('helixCore_setPathInput', (0, 0, 4), 0x280cb00e)], {'category': (4, 0), 'lines': (3, 0, 0),
            'sources': {0: 4}}),
        ('key 8', [('helixCore_setPathInput', (0, 0, 3), 0x280cb048)], {'category': (3, 0), 'lines': (2, 0, 0),
            'sources': {0: 3}}),
        ('key 11', [], {}),
        ('key 11', [], {}),
        ('key 10', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'output': [
        ('key 9', [('helixCore_setPathOutput', (0, 9, 2), 0x280cb0e2)], {'category': (2, 0), 'sources': {9: 2}}),
        ('key 9', [('helixCore_setPathOutput', (0, 9, 5), 0x280cb0e2)], {'category': (5, 0), 'lines': (4, 0, 0),
            'sources': {9: 5}}),
        ('knob 7 +1', [('helixCore_setPathOutput', (0, 9, 6), 0x280cb0e2)], {'category': (6, 0), 'lines': (5, 0, 0),
            'sources': {9: 6}}),
        ('key 8', [('helixCore_setPathOutput', (0, 9, 5), 0x280cb21c)], {'category': (5, 0), 'lines': (4, 0, 0),
            'sources': {9: 5}}),
        ('key 11', [], {}),
        ('key 11', [], {}),
        ('key 10', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'favorites': [
        ('key 9', [('core_setBlockAtPosition', (0, 1, 1), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 1), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 1, 1), 0x280cae4e)], {'row': (1, 0), 'lines': (1, 0, 1),
            'block': (0, (3, 0, 1), None), 'favorite': 1}),
        ('key 9', [('core_setBlockAtPosition', (0, 1, 2), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 2), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 2, 1), 0x280cae4e)], {'row': (2, 0), 'lines': (1, 0, 2),
            'block': (0, (2, 0, 0), None), 'favorite': 2}),
        ('knob 7 +1', [('core_setBlockAtPosition', (0, 1, 3), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 3), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 3, 1), 0x280cae4e)], {'row': (3, 0), 'lines': (1, 0, 3),
            'block': (0, (5, 1, 2), None), 'favorite': 3}),
        ('key 8', [('core_setBlockAtPosition', (0, 1, 2), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 2), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 2, 1), 0x280cae62)], {'row': (2, 0), 'lines': (1, 0, 2),
            'block': (0, (2, 0, 0), None), 'favorite': 2}),
        ('key 11', [], {}),
        ('tick 40', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'favorites, out and in': [
        ('key 10', [], {'column': 0}),
        ('key 11', [], {'column': 6}),
        ('key 10', [], {'column': 0}),
        ('key 19', [], {'column': 6}),
    ],
    'from the models into favorites': [
        ('key 10', [], {'column': 1}),
        ('key 10', [], {'column': 0}),
        ('key 8', [], {'category': (1, 0), 'lines': (1, 0, 1)}),
        ('tick 40', [], {}),
        ('key 19', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_setBlockAtPosition', (0, 1, 0), 0x280c91b8), ('helixCore_setBlockFavorite', (0, 1, 0), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 0, 1), 0x280ca38a)], {'column': 6, 'row': (0, 0),
            'lines': (1, 0, 0), 'block': (0, (2, 0, 3), None), 'favorite': 0}),
        ('key 9', [('core_setBlockAtPosition', (0, 1, 1), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 1), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 1, 1), 0x280cae4e)], {'row': (1, 0), 'lines': (1, 0, 1),
            'block': (0, (3, 0, 1), None), 'favorite': 1}),
    ],
    'the amp key': [
        ('key 3', [], {'column': 0, 'category': (12, 0), 'tops': (11, 0, 0), 'lines': (1, 0, 0)}),
        ('key 11', [], {'column': 1}),
        ('key 9', [], {'type': (1, 0), 'lines': (1, 1, 0)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 6, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (12, 1, 0), None)}),
    ],
    'a model from elsewhere': [
        ('model (3, 1, 2) at 1 from elsewhere', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'category': (3, 0), 'type': (1, 0),
            'row': (2, 0), 'block': (0, (3, 1, 2), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 652, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (3, 0), 'lines': (0, 0, 3),
            'block': (0, (3, 1, 3), None)}),
        ('model None at 1 from elsewhere', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'category': (0, 0), 'type': (0, 0),
            'row': (0, 0), 'block': None}),
    ],
    'a model from elsewhere, then a step': [
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('model (2, 0, 5) at 1 from elsewhere', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (5, 0), 'tops': (0, 0, 1),
            'block': (0, (2, 0, 5), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 553, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (6, 0), 'lines': (0, 0, 5),
            'block': (0, (2, 0, 6), None)}),
    ],
    'a preset loads from elsewhere': [
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('load 0.7 from elsewhere', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'view': 0}),
        ('tick 5', [], {}),
    ],
    'a selection from elsewhere': [
        ('select 3 from elsewhere', [], {'view': 0, 'block': None}),
        ('tick 5', [], {}),
    ],
}
# with Look A (recorded from the built image): its picker shows the categories as a column, the types in a bar and
# the models as two rows of four, and takes the joystick's keys for that layout
LOOK_A_PICKER = {
    'models by the joystick': [
        ('key 8', [], {'column': 1}),
        ('key 9', [], {'column': 2, 'model_own': 1}),
        ('key 9', [('block_assignModel', (0, 1, (0, 547, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (4, 0), 'lines': (0, 0, 4),
            'block': (0, (2, 0, 4), None), 'model_own': 0}),
        ('key 8', [('block_assignModel', (0, 1, (0, 388, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 0), 'lines': (0, 0, 0),
            'block': (0, (2, 0, 0), None)}),
        ('tick 40', [], {}),
    ],
    'into the columns and back': [
        ('key 10', [], {'column': 0}),
        ('key 10', [], {}),
        ('key 9', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 119, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 0, 0), None)}),
        ('key 9', [('block_assignModel', (0, 1, (0, 557, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (4, 0), 'lines': (3, 0, 4),
            'block': (0, (3, 0, 4), None)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 120, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (5, 0), 'lines': (3, 0, 5),
            'block': (0, (3, 0, 5), None)}),
        ('key 9', [('block_assignModel', (0, 1, (0, 597, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (9, 0), 'tops': (0, 0, 4),
            'block': (0, (3, 0, 9), None)}),
    ],
    'the columns by the wheel': [
        ('key 10', [], {'column': 0}),
        ('key 10', [], {}),
        ('knob 7 +1', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 119, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 0, 0), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 121, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (3, 0, 1),
            'block': (0, (3, 0, 1), None)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 476, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (3, 0, 2),
            'block': (0, (3, 0, 2), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 1, (0, 651, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (3, 0), 'lines': (3, 0, 3),
            'block': (0, (3, 0, 3), None)}),
    ],
    "back into the block's own column": [
        ('key 10', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 100, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (0, 0, 2),
            'block': (0, (2, 0, 2), None)}),
        ('key 10', [('block_assignModel', (0, 1, (0, 510, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (1, 0), 'lines': (0, 0, 1),
            'block': (0, (2, 0, 1), None)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 100, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (2, 0), 'lines': (0, 0, 2),
            'block': (0, (2, 0, 2), None)}),
    ],
    'a column by the press': [
        ('key 10', [], {'column': 0}),
        ('key 10', [], {}),
        ('key 9', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 19', [], {'column': 1}),
        ('key 19', [('block_assignModel', (0, 1, (0, 119, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 0, 0), None)}),
        ('key 19', [], {'view': 0}),
    ],
    'press closes': [
        ('key 9', [('block_assignModel', (0, 1, (0, 547, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (4, 0), 'lines': (0, 0, 4),
            'block': (0, (2, 0, 4), None)}),
        ('key 19', [], {'view': 0}),
    ],
    'none clears': [
        ('key 10', [], {'column': 0}),
        ('key 10', [], {}),
        ('key 8', [], {'category': (0, 0)}),
        ('key 8', [], {}),
        ('tick 40', [], {}),
        ('key 19', [('helixCore_clearBlock', (0, 1), 0x280cb676),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'view': 0, 'block': None}),
    ],
    'empty block': [
        ('key 9', [], {'category': (2, 0), 'lines': (2, 0, 0)}),
        ('key 9', [], {'category': (3, 0), 'lines': (3, 0, 0)}),
        ('key 11', [('block_assignModel', (0, 2, (0, 119, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (3, 0, 0), None)}),
        ('key 9', [('block_assignModel', (0, 2, (0, 557, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'row': (4, 0), 'lines': (3, 0, 4),
            'block': (0, (3, 0, 4), None)}),
        ('key 11', [('block_assignModel', (0, 2, (0, 120, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'row': (5, 0), 'lines': (3, 0, 5),
            'block': (0, (3, 0, 5), None)}),
        ('knob 7 +1', [('block_assignModel', (0, 2, (0, 367, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'row': (6, 0), 'lines': (3, 0, 6),
            'block': (0, (3, 0, 6), None)}),
        ('key 19', [], {'view': 0}),
    ],
    'split type': [
        ('key 9', [], {}),
        ('key 9', [], {}),
        ('knob 7 +1', [('helixCore_setSplitType', (0, 0, 256), 0x280caeb8)], {'row': (1, 0), 'lines': (0, 0, 1),
            'splits': {0: 256}}),
        ('key 8', [], {}),
        ('key 11', [], {}),
        ('key 11', [], {}),
        ('key 10', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'input': [
        ('key 9', [], {}),
        ('key 9', [], {}),
        ('knob 7 +1', [('helixCore_setPathInput', (0, 0, 2), 0x280cb00e)], {'category': (2, 0), 'sources': {0: 2}}),
        ('key 8', [], {}),
        ('key 11', [], {}),
        ('key 11', [], {}),
        ('key 10', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'output': [
        ('key 9', [], {}),
        ('key 9', [], {}),
        ('knob 7 +1', [('helixCore_setPathOutput', (0, 9, 2), 0x280cb0e2)], {'category': (2, 0), 'sources': {9: 2}}),
        ('key 8', [], {}),
        ('key 11', [], {}),
        ('key 11', [], {}),
        ('key 10', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'favorites': [
        ('key 9', [], {}),
        ('key 9', [], {}),
        ('knob 7 +1', [('core_setBlockAtPosition', (0, 1, 1), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 1), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 1, 1), 0x280cae4e)], {'row': (1, 0), 'lines': (1, 0, 1),
            'block': (0, (3, 0, 1), None), 'favorite': 1}),
        ('key 8', [], {}),
        ('key 11', [('core_setBlockAtPosition', (0, 1, 2), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 2), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 2, 1), 0x280cae4e)], {'row': (2, 0), 'lines': (1, 0, 2),
            'block': (0, (2, 0, 0), None), 'favorite': 2}),
        ('tick 40', [], {}),
        ('key 19', [], {'view': 0}),
    ],
    'favorites, out and in': [
        ('key 10', [('core_setBlockAtPosition', (0, 1, 0), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 0), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 0, 1), 0x280cae62)], {'row': (0, 0), 'lines': (1, 0, 0),
            'block': (0, (2, 0, 3), None), 'favorite': 0}),
        ('key 11', [('core_setBlockAtPosition', (0, 1, 1), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 1), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 1, 1), 0x280cae4e)], {'row': (1, 0), 'lines': (1, 0, 1),
            'block': (0, (3, 0, 1), None), 'favorite': 1}),
        ('key 10', [('core_setBlockAtPosition', (0, 1, 0), 0x280c91b8),
            ('helixCore_setBlockFavorite', (0, 1, 0), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 0, 1), 0x280cae62)], {'row': (0, 0), 'lines': (1, 0, 0),
            'block': (0, (2, 0, 3), None), 'favorite': 0}),
        ('key 19', [], {'view': 0}),
    ],
    'from the models into favorites': [
        ('key 10', [('block_assignModel', (0, 1, (0, 388, 4294967295)), 0x280caab2),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (0, 0), 'lines': (0, 0, 0),
            'block': (0, (2, 0, 0), None)}),
        ('key 10', [], {'column': 0}),
        ('key 8', [], {'category': (1, 0), 'lines': (1, 0, 0)}),
        ('tick 40', [], {}),
        ('key 19', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_setBlockAtPosition', (0, 1, 0), 0x280c91b8), ('helixCore_setBlockFavorite', (0, 1, 0), 0x280c91c4),
            ('favorites_restoreAssigns', (697303040, 0, 1), 0x280ca38a)], {'column': 6, 'block': (0, (2, 0, 3), None),
            'favorite': 0}),
        ('key 9', [], {}),
    ],
    'the amp key': [
        ('key 3', [], {'column': 0, 'category': (12, 0), 'tops': (11, 0, 0), 'lines': (1, 0, 0)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 44, 4294967295)), 0x280ca498),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'column': 2,
            'block': (0, (12, 0, 0), None)}),
        ('key 9', [('block_assignModel', (0, 1, (0, 38, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (4, 0), 'lines': (1, 0, 4),
            'block': (0, (12, 0, 4), None)}),
        ('key 11', [('block_assignModel', (0, 1, (0, 37, 4294967295)), 0x280cab8e),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'row': (5, 0), 'lines': (1, 0, 5),
            'block': (0, (12, 0, 5), None)}),
    ],
}
# --- end of the picker's traces ---


# --- the home wheel (the joystick wheel on the home screen, with the block inspector) ---
WHEEL_STATE = ("view", "block", "favorite", "selected", "splits", "sources")
UP_1, DOWN_1 = [turn(1)], [turn(-1)]                           # the next model, the one before


def hold_joystick(kind):
    return ("joystick %s" % {1: "held", 2: "released"}[kind], lambda r: r.key(JOY_PRESS, kind))


def joystick_encoder(value):
    return ("Joystick Encoder %d" % value, lambda r: r.setting(0x68, value))


# name: (what home_wheel() and favorites() are given, the steps)
WHEEL_SCENARIOS = {
    "a block": ({}, UP_1 * 2 + DOWN_1 * 4 + UP_1 * 2),              # ... past the first model the block empties
    "into the next type": ({"model": (2, 0, 43)}, UP_1 * 2 + DOWN_1),
    "dual cab, the first": ({"model": (14, 1, 0), "cab": 3}, UP_1 + DOWN_1 * 2),
    "dual cab, the second": ({"model": (14, 1, 0), "cab": 3, "side": 1}, UP_1 + DOWN_1),
    "amp and cab, the amp": ({"model": (11, 0, 0)}, UP_1 + DOWN_1),
    "amp and cab, the cab": ({"model": (11, 0, 0), "side": 1}, UP_1 * 2),
    "split type": ({"pos": 10, "model": None}, UP_1 * 4 + DOWN_1 * 2),
    "input": ({"pos": 0, "model": None}, UP_1 * 2 + DOWN_1 * 3),
    "output": ({"pos": 9, "model": None}, UP_1 * 2 + DOWN_1),
    "empty block": ({"pos": 2, "model": None}, DOWN_1 + UP_1 * 2 + DOWN_1 * 2),
    "a favorite's block": ({"favorite": 1, "favs": FAVS}, UP_1 * 4 + DOWN_1 * 2),
    "a model, with favorites": ({"model": (2, 0, 1), "favs": FAVS}, DOWN_1 * 2 + UP_1),
    "the joystick held": ({}, [hold_joystick(1), turn(1), hold_joystick(2), turn(1)]),
    "Joystick Encoder 1": ({}, [joystick_encoder(1), turn(1), hold_joystick(1), turn(1), hold_joystick(2)]),
    "a preset loads from elsewhere": ({}, [turn(1), elsewhere(0, 7), tick(5), turn(1)]),
}


def run_wheel(path, name):
    import browse_emu
    rig = browse_emu.Rig(path)
    given, steps = WHEEL_SCENARIOS[name]
    given = dict(given)
    if "favs" in given:
        rig.favorites(given.pop("favs"))
    rig.home_wheel(**given)
    return rig.look_a, trace(rig, steps, WHEEL_STATE)


# --- the wheel's traces, recorded from the stock file ---
WHEEL_GOLDEN = {
    'a block': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 510, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 1), None)}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 100, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 2), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 510, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 1), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_clearBlock', (0, 1), 0x2809221a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)],
            {
            'block': None}),
        ('knob 7 -1', [], {}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 510, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 1), None)}),
    ],
    'into the next type': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 389, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 1, 0), None)}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 511, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 1, 1), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 389, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 1, 0), None)}),
    ],
    'dual cab, the first': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 802, 798)), 0x28092268), ('select_block', (1, 0), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (14, 1, 1), (14, 1, 3))}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 796, 798)), 0x28092268), ('select_block', (1, 0), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (14, 1, 0), (14, 1, 3))}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 716, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (14, 0, 45), None)}),
    ],
    'dual cab, the second': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 796, 722)), 0x28092268), ('select_block', (1, 1), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (14, 1, 0), (14, 1, 4))}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 796, 798)), 0x28092268), ('select_block', (1, 1), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (14, 1, 0), (14, 1, 3))}),
    ],
    'amp and cab, the amp': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 35, 795)), 0x28092268), ('select_block', (1, 0), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (11, 0, 1), (14, 0, 0))}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 44, 809)), 0x28092268), ('select_block', (1, 0), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (11, 0, 0), (14, 0, 22))}),
    ],
    'amp and cab, the cab': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 44, 754)), 0x28092268), ('select_block', (1, 1), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (11, 0, 0), (14, 0, 23))}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (1, 44, 714)), 0x28092268), ('select_block', (1, 1), 0x28092272),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (1, (11, 0, 0), (14, 0, 24))}),
    ],
    'split type': [
        ('knob 7 +1', [('helixCore_setSplitType', (0, 0, 256), 0x280923fe), ('select_block', (10, 0), 0x28092272)], {
            'splits': {0: 256}}),
        ('knob 7 +1', [('helixCore_setSplitType', (0, 0, 258), 0x280923fe), ('select_block', (10, 0), 0x28092272)], {
            'splits': {0: 258}}),
        ('knob 7 +1', [('helixCore_setSplitType', (0, 0, 563), 0x280923fe), ('select_block', (10, 0), 0x28092272)], {
            'splits': {0: 563}}),
        ('knob 7 +1', [], {}),
        ('knob 7 -1', [('helixCore_setSplitType', (0, 0, 258), 0x280923fe), ('select_block', (10, 0), 0x28092272)], {
            'splits': {0: 258}}),
        ('knob 7 -1', [('helixCore_setSplitType', (0, 0, 256), 0x280923fe), ('select_block', (10, 0), 0x28092272)], {
            'splits': {0: 256}}),
    ],
    'input': [
        ('knob 7 +1', [('helixCore_setPathInput', (0, 0, 2), 0x28092366)], {'sources': {0: 2}}),
        ('knob 7 +1', [('helixCore_setPathInput', (0, 0, 3), 0x28092366)], {'sources': {0: 3}}),
        ('knob 7 -1', [('helixCore_setPathInput', (0, 0, 2), 0x28092366)], {'sources': {0: 2}}),
        ('knob 7 -1', [('helixCore_setPathInput', (0, 0, 1), 0x28092366)], {'sources': {0: 1}}),
        ('knob 7 -1', [], {}),
    ],
    'output': [
        ('knob 7 +1', [('helixCore_setPathOutput', (0, 9, 2), 0x280924da)], {'sources': {9: 2}}),
        ('knob 7 +1', [('helixCore_setPathOutput', (0, 9, 5), 0x280921ce)], {'sources': {9: 5}}),
        ('knob 7 -1', [('helixCore_setPathOutput', (0, 9, 2), 0x280924da)], {'sources': {9: 2}}),
    ],
    'empty block': [
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 2, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (2, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 2, (0, 510, 4294967295)), 0x28092268),
            ('select_block', (2, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 1), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 2, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (2, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_clearBlock', (0, 2), 0x2809221a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)],
            {
            'block': None}),
    ],
    "a favorite's block": [
        ('knob 7 +1', [('core_setBlockAtPosition', (0, 1, 2), 0x2809259e),
            ('helixCore_setBlockFavorite', (0, 1, 2), 0x280925aa), ('select_block', (1, 0), 0x2809238e)], {
            'block': (0, (2, 0, 0), None), 'favorite': 2}),
        ('knob 7 +1', [('core_setBlockAtPosition', (0, 1, 3), 0x2809259e),
            ('helixCore_setBlockFavorite', (0, 1, 3), 0x280925aa), ('select_block', (1, 0), 0x2809238e)], {
            'block': (0, (5, 1, 2), None), 'favorite': 3}),
        ('knob 7 +1', [('core_assignModelFromEditor', (0, 1, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None),
            'favorite': -1}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 510, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 1), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_setBlockAtPosition', (0, 1, 3), 0x280925c4), ('helixCore_setBlockFavorite', (0, 1, 3), 0x280925d0),
            ('select_block', (1, 0), 0x28092584)], {'block': (0, (5, 1, 2), None), 'favorite': 3}),
    ],
    'a model, with favorites': [
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('knob 7 -1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_setBlockAtPosition', (0, 1, 3), 0x280925c4), ('helixCore_setBlockFavorite', (0, 1, 3), 0x280925d0),
            ('select_block', (1, 0), 0x28092584)], {'block': (0, (5, 1, 2), None), 'favorite': 3}),
        ('knob 7 +1', [('core_assignModelFromEditor', (0, 1, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None),
            'favorite': -1}),
    ],
    'the joystick held': [
        ('joystick held', [], {}),
        ('knob 7 +1', [('select_block', (2, 0), 0x280d2a4c)], {'block': None, 'selected': (2, 0)}),
        ('joystick released', [], {}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 2, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (2, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
    ],
    'Joystick Encoder 1': [
        ('Joystick Encoder 1', [], {}),
        ('knob 7 +1', [('select_block', (2, 0), 0x280d2a4c)], {'block': None, 'selected': (2, 0)}),
        ('joystick held', [], {}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 2, (0, 388, 4294967295)), 0x28092268),
            ('select_block', (2, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 2, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 0), None)}),
        ('joystick released', [], {}),
    ],
    'a preset loads from elsewhere': [
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 510, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 1), None)}),
        ('load 0.7 from elsewhere', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {}),
        ('tick 5', [], {}),
        ('knob 7 +1', [('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('core_assignModelFromEditor', (0, 1, (0, 100, 4294967295)), 0x28092268),
            ('select_block', (1, 0), 0x28092272), ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a),
            ('helixCore_setBlockFavorite', (0, 1, 4294967295), 0x280b2a9a)], {'block': (0, (2, 0, 2), None)}),
    ],
}
# --- end of the wheel's traces ---


@pytest.mark.parametrize("path", images())
@pytest.mark.parametrize("name", WHEEL_SCENARIOS)
def test_stock_wheel(path, name):
    pytest.importorskip("unicorn")
    assert run_wheel(path, name)[1] == WHEEL_GOLDEN[name]


@pytest.mark.parametrize("path", images())
@pytest.mark.parametrize("name", CHAINS)
def test_stock_chain(path, name):
    pytest.importorskip("unicorn")
    assert run_chain(path, name) == CHAIN_GOLDEN[name]


@pytest.mark.parametrize("path", images())
@pytest.mark.parametrize("kind,name", [("home", n) for n in HOME_SCENARIOS] + [("list", n) for n in LIST_SCENARIOS])
def test_stock_behaviour(path, kind, name):
    pytest.importorskip("unicorn")
    look_a, got = run(path, kind, name)
    assert got == (LOOK_A.get((kind, name), GOLDEN[kind, name]) if look_a else GOLDEN[kind, name])


@pytest.mark.parametrize("path", images())
@pytest.mark.parametrize("name", PICKER_SCENARIOS)
def test_stock_picker(path, name):
    pytest.importorskip("unicorn")
    look_a, got = run_picker(path, name)
    assert got == (LOOK_A_PICKER.get(name, PICKER_GOLDEN[name]) if look_a else PICKER_GOLDEN[name])


@pytest.mark.parametrize("path", images())
def test_the_picker_rig_skips_a_model_that_is_not_available(path):
    pytest.importorskip("unicorn")
    import browse_emu
    rig = browse_emu.Rig(path)
    rig.picker(model=(2, 0, 0))
    rig.make_unavailable((2, 0, 1))
    rig.knob(KNOB_WHEEL, 1)
    assert rig.block() == (0, (2, 0, 2), None)


def test_the_picker_traces_hold_what_the_design_says():
    """Entering a model column loads its first model, a step loads, categories and types don't, a press on None
    clears, and a press leaves."""
    calls = lambda name: [(step, [c[0] for c in got if c[0] != "helixCore_setBlockFavorite"])
                          for step, got, _ in PICKER_GOLDEN[name]]
    into = calls("into the columns and back")
    assert [names for _, names in into[:4]] == [[], [], [], []] and into[5][1] == ["block_assignModel"]
    assert calls("models by the wheel")[0][1] == ["block_assignModel"]
    assert calls("none clears")[-1][1] == ["helixCore_clearBlock"]
    assert PICKER_GOLDEN["press closes"][-1][2]["view"] == 0


def test_the_load_is_after_30_ticks_at_home_and_20_in_the_list():
    """The traces say what the design says."""
    loads = lambda key: [step for step, calls, _ in GOLDEN[key] if calls]
    assert loads(("home", "one step")) == ["tick 1"] and GOLDEN["home", "one step"][1][1] == []
    assert loads(("list", "knob, then 40 ticks")) == ["tick 1"]
    assert loads(("list", "a setlist by right")) == ["key 11"]


@pytest.mark.parametrize("path", images())
def test_the_rig_is_as_on_the_unit(path):
    """A selection from elsewhere reaches the views as a notice, and a Look A build's own routines take the keys."""
    pytest.importorskip("unicorn")
    import browse_emu
    rig = browse_emu.Rig(path)
    rig.recording = False
    rig.call(0x281043EC, 5, 0)
    assert [n[:2] for n in rig.notices] == [b"\x03\x13"]
    rig.flush()
    assert rig.state()["selected"] == (5, 0)
    rig.preset_list(0, 0)
    for slot, stock in ((0x2818C248, 0x280D5215), (0x2818ADAC, 0x280D0F8D)):      # the home view's and the list's keys
        assert (rig.get(slot) != stock) == rig.look_a, hex(rig.get(slot))
    rig.picker(model=(2, 0, 3))                                     # likewise the picker's, and its model is shown
    assert (rig.get(0x28188EDC) != 0x280CB231) == rig.look_a, hex(rig.get(0x28188EDC))
    state = rig.state()
    assert (state["view"], state["column"], state["category"][0], state["row"][0]) == (1, 2, 2, 3)
    assert state["block"] == (0, (2, 0, 3), None)


if __name__ == "__main__":
    path = sys.argv[1]
    print("GOLDEN = {")
    for kind, scenarios in (("home", HOME_SCENARIOS), ("list", LIST_SCENARIOS)):
        for name in scenarios:
            print(f"    ({kind!r}, {name!r}): [")
            for label, calls, changed in run(path, kind, name)[1]:
                text = ", ".join(f"({n!r}, {a!r}, {r:#x})" for n, a, r in calls)
                print(f"        ({label!r}, [{text}], {changed!r}),")
            print("    ],")
    print("}")
    print("PICKER_GOLDEN = {")
    for name in PICKER_SCENARIOS:
        print(f"    {name!r}: [")
        for label, calls, changed in run_picker(path, name)[1]:
            text = ", ".join(f"({n!r}, {a!r}, {r:#x})" for n, a, r in calls)
            print(f"        ({label!r}, [{text}], {changed!r}),")
        print("    ],")
    print("}")
    print("WHEEL_GOLDEN = {")
    for name in WHEEL_SCENARIOS:
        print(f"    {name!r}: [")
        for label, calls, changed in run_wheel(path, name)[1]:
            text = ", ".join(f"({n!r}, {a!r}, {r:#x})" for n, a, r in calls)
            print(f"        ({label!r}, [{text}], {changed!r}),")
        print("    ],")
    print("}")
    print("CHAIN_GOLDEN = {")
    for name in CHAINS:
        print(f"    {name!r}: {{")
        for what, got in run_chain(path, name).items():
            print(f"        {what!r}: {chain_literal(got)},")
        print("    },")
    print("}")
