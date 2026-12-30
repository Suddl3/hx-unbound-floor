"""Whole screens of the page's NAM Full image (SMNLFIV) at both settings of Interface, with every setting off, and of the stock
firmware (test_interface.py). The rig is the browsing tests' (browse_emu.py: the firmware's own views, keys and render task;
test_browse_copy.py: text as boxes, block pictures made up); Look A comes on by its own boot code (m4/look_boot.c).

  v = rig("look" | "default" | "off" | "stock" | "before")     the home screen, drawn
                                               ("off": Default, and the settings of OFF off too)
  SCREENS["presets"](v)                        {step: the finished frame}
  difference(a, b); shot("name", a, b)

HX_FLOOR_HXF: the stock file; BROWSE_IMAGE_HXF: an image with Look A and NAM Full, its .live.json and .fn6c.json beside it (unset:
fn_release_image's SMNLFIV). LOOK_BEFORE_HXF: that mix as built before a change, which Look A's screens
have to match. LOOK_FRESH=1 puts this folder's Look A parts and boot code (compiled: zig) in the first image.
LOOK_SHOTS=folder: PNGs."""
import copy
import functools
import json
import os
import struct

import pytest

import look_boot as lb  # (first: it puts the live tools' folder on the path)
import amp_list as al
import browse_emu as be
import io_meter as im
import io_meter_live as ml
import look_header as lh
import look_layout
import look_panel as lp
import look_panel_live as pl
import metro_emu as me
import nam_store as NS
import settings as S
import test_browse_copy as copy_
import test_browse_draw_chain as dc
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R3

IMAGES = {"look": "BROWSE_IMAGE_HXF", "before": "LOOK_BEFORE_HXF", "default": "BROWSE_IMAGE_HXF",
          "off": "BROWSE_IMAGE_HXF", "stock": "HX_FLOOR_HXF"}
# what "off" sets beside Interface = Default: every setting that changes a screen, at its off (or Line 6's) value
OFF = {"dsp_meter.blocks": 1, "dsp_meter.paths": 0, "pictures.blocks": 0, "pictures.focus_view": 0, "names.models": 0,
       "ir_filter.enabled": 0, "browse.presets": 0, "browse.blocks": 0, "browse.chain": 0, "browse.back": 0}
SETTING = "interface.look"              # 0 Default, 1 Look A
FULL, LITE, PEDAL, LITE16 = 383, 380, 768, 516          # NAM blocks' preset ids
FRESH_SYMBOLS = {}                      # the boot code's, as fresh_parts() compiled it
VARIANT = "nam_note_violet_browse"                      # the screen module of a full mix (look_panel.VARIANTS)

EDIT, EDIT_INSPECTOR, SETTINGS, SETTINGS_INSPECTOR = 0x2818A380, 0x2818A330, pl.SETTINGS_VIEW, 0x281887FC
SET_UP = ((copy_.PANEL_WIDGETS,), (be.INSPECTOR_INIT, be.LAYER_MAIN), (0x280CFF68, EDIT), (0x280CF3E0, EDIT_INSPECTOR, EDIT),
          (0x280C4258, SETTINGS), (0x280C3DA0, SETTINGS_INSPECTOR, SETTINGS))     # app init's calls, the views' own aside
EDIT_PRESET_NAME = 0x280CF3F4                           # the name editor set up for the preset's name
LAYERS = ((0x280CF365, EDIT_INSPECTOR, 0x2818A37C), (0x280C3D25, SETTINGS_INSPECTOR, 0x28188848))    # handler, data, its node's place
SETTINGS_VIEW, EDIT_VIEW, SETTINGS_LAYER, EDIT_LAYER = 3, 5, 4, 3
UP, DOWN, LEFT, RIGHT, HOME_KEY = 8, 9, 10, 11, 2
PAGE_LEFT, PAGE_RIGHT = 6, 7


def have():
    """Skips the module without its files."""
    if os.environ.get("HX_FLOOR_HXF") and not os.environ.get(IMAGES["look"]):
        import fn_release_image as RI
        os.environ[IMAGES["look"]] = RI.path()
    for name in ("HX_FLOOR_HXF", IMAGES["look"]):
        path = os.environ.get(name)
        if not path or not os.path.exists(path):
            pytest.skip(f"set {name}", allow_module_level=True)
        if name != "HX_FLOOR_HXF" and not os.path.exists(path + ".live.json"):
            pytest.skip(f"no .live.json beside {name}'s file", allow_module_level=True)


def path_of(kind):
    return os.environ[IMAGES[kind]]


def switchable():
    """The setting is in this source."""
    try:
        S.registry(SETTING)
    except Exception:
        return False
    return True


@functools.lru_cache(None)
def fresh_parts(path):
    """[(address, bytes)] this folder's Look A over the image's: the header, the screens, the boot code."""
    global FRESH_SYMBOLS
    near, far, manifest = lp.variant_paths(VARIANT)
    read = lambda name: open(name, "rb").read()
    far, live = bytearray(read(far)), json.load(open(path + ".live.json"))
    word = int(json.load(open(manifest))["places"]["note_locked"], 16) - lp.FAR_VA
    far[word:word + 4] = struct.pack("<I", json.load(open(path + ".fn6c.json"))["LOCK"]["locked"] | 1)
    parts = {"header": (lh.VA, read(lh.BIN)), "panel": (lp.VA, read(near)), "far": (lp.FAR_VA, bytes(far))}
    memory = me.base(path)
    there = lambda a: (a, next(m[a - b:a - b + 4] for b, m in memory.items() if b <= a < b + len(m)))
    code, FRESH_SYMBOLS = lb.boot(int(live["dm_cfg"], 16), {**parts, "font": there(lh.FONT_VA), "meter": there(im.VA)})
    return list(parts.values()) + [(lb.VA, code), (be.DELAY_SLOT, struct.pack("<I", FRESH_SYMBOLS["lb_delay"] | 1))]


def fresh():
    return os.environ.get("LOOK_FRESH") == "1"


def image(kind):
    path = path_of(kind)
    if kind in ("before", "stock") or not fresh():
        return path
    name = path + " with this folder's Look A"
    if name not in me._BASE:
        memory = {b: bytearray(m) for b, m in me.base(path).items()}
        for at, data in fresh_parts(path):
            b = max(b for b in memory if b <= at)
            memory[b][at - b:at - b + len(data)] = data
        me._BASE[name] = {b: bytes(m) for b, m in memory.items()}
    return name


CODE = ((0x10000000, 0x20000), (0x1008C000, 0x6000), (0x28040000, 0x180000))              # code and the pointers in it
SETTING_INIT, PRESET_SETTINGS = 0x2814EA2C, 0x284E6BF8         # a setting's limits and default; the second store
MODEL_SETTINGS = ((0x284E66FC, 0x96, 15), (0x284E6990, 0xBE, 14))   # those that are a model's parameters: records of 0x2c bytes


def boot_default(v, boot):
    """The boot of an image with Look A, Interface at Default. boot: the rig's _boot_look_a. -> the words of CODE it changed"""
    v.look_a = False
    if not switchable():
        v.put(be.DELAY_SLOT, be.DELAY_STOCK)
        return []
    v.setting(SETTING, 0)
    was = {b: v.read(b, n) for b, n in CODE}
    try:
        boot()
    except AssertionError as e:
        if not any(x in str(e) for x in ("stayed off", "made no task")):
            raise
    else:
        raise AssertionError("Look A came on at Default")
    return [b + k for b, n in CODE for now in [v.read(b, n)] if now != was[b]
            for k in range(0, n, 4) if now[k:k + 4] != was[b][k:k + 4]]


class Screen(copy_.Screen):
    """kind: "look" (Look A), "default" (the same image, Interface at Default) "off" (OFF too), "stock" (the stock firmware)."""

    def __init__(self, kind, grid=1):
        self.kind, self.look = kind, "grid" if grid else "list"
        self.feature, self.store, self.all = False, dc.icons(), False
        self.placed, self.frames, self.still = True, 0, b""
        self.grid_view, self.ids, self.syms, self.set_up = grid, {}, None, False
        self.texts = []
        if kind != "stock":
            look_layout.apply_from(path_of(kind))
        be.Rig.__init__(self, image(kind))
        self.present = False

    def _replace(self):
        super()._replace()
        self.full = 0                                   # NAM Full's engine lock is on (path 2 is its)
        if self.kind != "stock":
            locked = int(json.load(open(path_of(self.kind) + ".fn6c.json"))["LOCK"]["locked"]) & ~1
            self._at(locked, lambda u, *_: self._back(u, self.full))
        self.number = 1                                 # every NAM block's Model
        self._at(be.PARAM_READ, self.model_number)

    def model_number(self, u, *_):
        u.mem_write(u.reg_read(UC_ARM_REG_R3), struct.pack("<IB", self.number << 8, 0))
        self._back(u)

    def _register(self, register, paint, handler, data, var):
        if not self.set_up:
            self.set_up = True
            self.settings_defaults()
            for at, *args in SET_UP:
                self.call(at, *args, count=80_000_000)
        super()._register(register, paint, handler, data, var)
        if var == self.get(be.INSPECTOR_NODE):          # the last: the inspectors of the name editor and Global Settings
            for show, view, place in LAYERS:
                super()._register(be.LAYER_REG, self.get(be.COMMON_PAINT), show, view, place)

    def settings_defaults(self):
        """Every stock setting as the firmware's own set-up leaves it on a unit without a settings file; ours are there already."""
        for records, first, n in MODEL_SETTINGS:        # (their limits are in the models' file, which is not here: Off / On)
            for k in range(n):
                self.mu.mem_write(records + 0x2C * k, struct.pack("<IB3xi12xB3x4i", first + k, 2, 0, 2, 0, 1, 0, 0))
        for first, records, n in ((0, S.RECORDS, 0x89), (0xFA, PRESET_SETTINGS, 0x84)):
            for k in range(n):
                rec = records + S.RECORD * k
                if first or k not in S.PACK_WORDS and not self.read(rec + 8, 1)[0]:
                    self.put(rec, 0)
                    self.put(rec + 4, first + k)
                    self.call(SETTING_INIT, rec)

    def _boot_look_a(self):
        """Look A's own boot code with the setting where this kind has it; before the setting is there, Default is the image
        with that code left out and the system delay the stock's again."""
        self.put(lp.PACK_AT, lp.word(grid=self.grid_view))
        if self.kind in ("look", "before"):
            if switchable() and self.kind == "look":
                self.setting(SETTING, 1)
            return super()._boot_look_a()
        if self.kind == "stock":
            self.look_a, self.after_boot = False, []
            return
        self.after_boot = boot_default(self, super()._boot_look_a)
        if self.kind == "off":
            for key, value in OFF.items():
                self.setting(key, value)

    def render(self, view=None):
        """copy_'s, with the frame handed over in both images (at Default the DSP meter is there)."""
        look, self.look_a = self.look_a, True
        try:
            return super().render(view)
        finally:
            self.look_a = look

    def letters(self, u):
        s = self.text(u.reg_read(UC_ARM_REG_R1))
        if s:
            self.texts.append(s.decode("latin-1"))
        super().letters(u)

    def costs(self):
        """The DSP model the meter reads: there, with nothing in it (test_home_focus.py)."""
        model, nodes = 0x29D00000, 0x29D10000
        self.put(0x284E5758, model)
        self.put(model + 0x5060, nodes)
        for k in range(32):
            self.put(model + 0x54 * k + 0x14, 0xFFFFFFFF)
            self.put(nodes + 4 * k + 0x24, 0x29D20000 + 0x100 * k)

    def done(self):
        """The frames the firmware asks for, then two more as another event would ask for them; -> the screen."""
        self.settle()
        for _ in range(2):
            self.mu.mem_write(dc.REQUESTS, b"\1")
            self.mu.mem_write(dc.LAYER_REQUEST, b"\1")
            out = self.render()
        return out

    def go(self, view, layer):
        self.show(view, layer)
        assert self.view() == view, self.view()


@functools.lru_cache(None)
def ready(kind, grid):
    v = Screen(kind, grid)
    v._core()
    v.costs()
    v.grid(ONE_ROW, FILLED, 1)
    v.put(v.get(v.get(be.MAIN_NODE)) + 8, v.get(be.INSPECTOR_SHOW))     # the block inspector's own handler (home_wheel())
    v.show(0, 0)
    v.show(0, 1)
    v.mu.mem_write(dc.FRAMES, bytes(2 * dc.SIZE))
    v.mu.mem_write(dc.HOME + 0x5F, b"\1")
    v.done()
    v.amps = [bytes(desc) for desc in amps(v)]
    return v, {(b, k): v.read(b + k, n) for b, k, n in copy_.PARTS}, {n: copy.deepcopy(getattr(v, n)) for n in copy_.STATE}


def rig(kind, grid=1):
    """The home screen, booted and drawn, as nothing had been opened since."""
    v, memory, state = ready(kind, grid)
    for (b, k), was in memory.items():
        if v.read(b + k, len(was)) != was:
            v.mu.mem_write(b + k, was)
    v.mu.ctl_flush_tb()
    for name, value in state.items():
        setattr(v, name, copy.deepcopy(value))
    v.notices.clear()
    v.calls.clear()
    v.ids, v.full, v.number, v.texts = {}, 0, 1, []
    return v


# ---- the screens ----
ONE_ROW = ((0, None, None, 0, 0), (0, None, None, 0, 0))
FILLED = {1: dc.AMP, 2: dc.DIST, 4: dc.DYN, 8: dc.REVERB, 21: dc.AMP, 22: dc.DELAY}


def keys(v, *steps):
    out = {"open": v.done()}
    for name, key in steps:
        v.press(key)
        out[name] = v.done()
    return out


def presets(v):
    v.preset_list(0, 0)
    return keys(v, ("down", DOWN), ("left", LEFT), ("right", RIGHT))


def models(v):
    v.picker(1, (2, 0, 1))
    return keys(v, ("down", DOWN), ("left", LEFT), ("up", UP), ("right", RIGHT))


def ends(v):
    """The model list for a split, an input and an output (Look A's grid has strips there)."""
    out = {}
    for name, pos in (("split", 10), ("input", 0), ("output", 9)):
        v.picker(pos, (2, 0, 0))
        out[name] = v.done()
        v.press(HOME_KEY)
    return out


def settings(v):
    v.go(SETTINGS_VIEW, SETTINGS_LAYER)
    return keys(v, ("page 2", PAGE_RIGHT), ("left", LEFT), ("down", DOWN), ("page 2 again", PAGE_RIGHT))


def home(v):
    out = {}
    v.go(0, 1)
    for name, (layout, blocks, start) in {"one row": (ONE_ROW, FILLED, 1), "two rows": (dc.LAYOUT, dc.BLOCKS, 14),
                                          "input": (dc.LAYOUT, dc.BLOCKS, 0), "one row again": (ONE_ROW, FILLED, 2)}.items():
        v.grid(layout, blocks, start)
        out[name] = v.done()
    return out


def focus(v):
    v.grid(dc.LAYOUT, dc.BLOCKS, 2, off=dc.OFF)
    v.done()
    out = {}
    for name, on in (("on", 1), ("off", 0)):
        dc.focus(v, on)
        v.refresh()
        out[name] = v.done()
    return out


PICTURES = 0x29A00000 + 1920                           # the store's table of the captures' pictures, in RAM
NAM = {1: LITE, 3: PEDAL, 5: LITE16, 21: FULL}
NAM_BLOCKS = {1: dc.AMP, 2: dc.DIST, 3: dc.AMP, 5: dc.AMP, 8: dc.AMP, 21: dc.AMP, 22: dc.DELAY}


def chain(v, layout, blocks, start, ids=None, off=()):
    """A chain with the blocks the core has too: ids, NAM's by their preset ids, the rest any model of their category."""
    v.ids = dict(ids or {})
    v.grid(layout, blocks, start, off=off)
    for pos, category in blocks.items():
        v.blocks[pos] = nam_model(v.kind, v.ids[pos]) if pos in v.ids else v.model(category, 0, 1)
    v.external_select(2 if start != 2 else 1)
    v.select(start)                                     # the knob panel is made anew


def nam_model(kind, pid):
    """The Amp block of this preset id, as the model list made it at the start (captures() moves the rows)."""
    return next(desc for desc in ready(kind, 1)[0].amps if struct.unpack_from("<I", desc, 1)[0] == pid)


def amps(v):
    """The Amp blocks of the model list as it is now, a list's last row first."""
    for sub, n in enumerate(v.models[dc.AMP]):
        for k in reversed(range(n)):
            yield v.model(dc.AMP, sub, k)


def nam(v):
    """NAM blocks on the chain, on, bypassed and selected, whose captures have a picture and have none."""
    out = {}
    for picture in (1, 0):
        v.number = 1 if picture else 4
        v.mu.mem_write(PICTURES, struct.pack("<4H", 0, 0, 0, 0xFFFF))
        for name, start, off in (("lite", 1, ()), ("pedal", 3, ()), ("lite 16", 5, ()), ("full", 21, ()), ("stock amp", 8, ()),
                                 ("off", 2, (1, 3, 21)), ("off selected", 1, (1, 3))):
            chain(v, ONE_ROW, NAM_BLOCKS, start, NAM, off)
            out[name + ("" if picture else ", no picture")] = v.done()
    chain(v, dc.LAYOUT, {**NAM_BLOCKS, 14: dc.DELAY, 31: dc.MOD}, 14, NAM)
    out["two rows"] = v.done()
    return out


def nam_full(v):
    """NAM Full on path 1: path 2 is its engine's, empty and named so; then the Full goes."""
    v.full = 1
    out = {}
    for name, layout in (("one row", ONE_ROW), ("two rows", (dc.LAYOUT[0], ONE_ROW[1]))):
        chain(v, layout, {1: dc.AMP, 2: dc.DIST}, 1, {1: FULL})
        out[name] = v.done()
    v.full = 0
    chain(v, ONE_ROW, FILLED, 2)
    out["gone"] = v.done()
    return out


def favorites(v):
    """The Favorites list with NAM blocks and others."""
    v.favorites([(2, 0, 0), (dc.AMP, 0, 0)] + [(m[be.SIDE_A], m[be.SIDE_A + 1], struct.unpack_from("<I", m, be.SIDE_A + 4)[0])
                                              for m in (nam_model(v.kind, LITE), nam_model(v.kind, PEDAL))])
    v.picker(1, (2, 0, 1))
    out = keys(v, ("types", LEFT), ("categories", LEFT), ("favorites", UP), ("in the list", RIGHT), ("NAM", DOWN), ("Pedal", DOWN))
    v.favorites([])
    return out


MODELS_NODE, STARTED = 0x28175358, 0x28185320          # the model list's layer node; the app is up
CAPTURES = {3: "FNDR BFDRI", 10: "BRIT50 Plexi", 12: "EVH 5150"}       # Lite 16 captures by their numbers


def folder(v):
    """Amp > NAM: the block types, and with the amp list the captures of the store too."""
    captures(v)
    at = next(desc for desc in amps(v) if struct.unpack_from("<I", desc, 1)[0] == LITE16)
    v.picker(1, (at[be.SIDE_A], at[be.SIDE_A + 1], struct.unpack_from("<I", at, be.SIDE_A + 4)[0]))
    return keys(v, ("up", UP), ("down", DOWN), ("types", LEFT), ("back in", RIGHT))


def captures(v):
    """The store's name cache as read, and the amp list (Look A builds) made from it, as test_amp_list_picker.py."""
    for n in range(1, NS.NCAP + 1):
        state = NS.TITLE_STATE["NAMED"] | 1 << 2 | 1 << 4 if n in CAPTURES else NS.TITLE_STATE["EMPTY"]
        v.mu.mem_write(NS.TITLE + NS.TITLE_ENTRY * (n - 1), struct.pack("<I", NS.TITLE_TAG << 24 | 1 << 8 | state) +
                       CAPTURES.get(n, "").encode().ljust(60, b"\0"))
    v.put(NS.SB, NS.FN6C_MAGIC)
    v.put(NS.SB + NS.SB_OFF["TREADY"], 1)
    if v.kind == "stock":
        return
    syms = al.load()[1]
    module = v.get(al.AL_VENEER + 4) - syms["al_pic_r4"] - 1
    data = module + v.read(module, 0x1000).rindex(struct.pack("<I", al.ITEMS_AT))     # al_data, its first word: the image's own
    v.put(data + al.D["KSTATE"], 1)                     # the kind table read: none
    v.put(al.FOLDER_PTR + 0x130, v.get(data + al.D["NTYPES"]))
    keep = [(a, v.read(a, 4)) for a in (be.HOME, MODELS_NODE, STARTED)]
    v.put(be.HOME, 1)
    v.put(MODELS_NODE, 0)
    v.mu.mem_write(STARTED + 1, b"\1")
    assert v.call(module + syms["al_fill"]) == 1
    for a, was in keep:
        v.mu.mem_write(a, was)
    v._refresh(v.mu)


def panels(v):
    """The home screen's knob panel as the Action menu and as an assign page (its title and mode set here: the Menu's layer, which
    leads there, is not in this rig)."""
    chain(v, ONE_ROW, NAM_BLOCKS, 1, NAM)
    out = {"block": v.done()}
    v.press(ACTION_KEY)
    out["action"] = v.done()
    v.press(HOME_KEY)
    for name, title in zip(("bypass assign", "controller assign"), ASSIGN_TITLES):
        v.mu.mem_write(PANEL_MODE, b"\3")
        v.mu.mem_write(title + 0x2A, b"\1")
        v.refresh()
        out[name] = v.done()
        v.mu.mem_write(title + 0x2A, b"\0")
    v.mu.mem_write(PANEL_MODE, b"\0")
    v.refresh()
    out["back"] = v.done()
    return out


STOCK_CATEGORIES = (("Ins/Outs", (RIGHT,)), ("Preferences", (RIGHT,)), ("MIDI/Tempo", (DOWN,)), ("Displays", (LEFT,)),
                    ("EXP Pedals", (LEFT,)), ("Footswitches", ()))      # (the stock's grid: three a row)


def settings_pages(v):
    """Global Settings: every page of every category. -> {(category, page): (its texts, its picture)}; Unbound's pages by title."""
    v.go(SETTINGS_VIEW, SETTINGS_LAYER)
    v.done()
    out = {}
    for category, steps in STOCK_CATEGORIES if v.kind == "stock" else CATEGORIES:
        wide = v.get(PAGE_MARKER)
        for page in range(round(800 / wide) if 40 <= wide <= 400 else 1):
            if page:
                v.press(PAGE_RIGHT)
            picture = v.done()
            v.all, v.texts = True, []                   # every text of the page, not only what changed
            for at in (dc.REQUESTS, dc.LAYER_REQUEST):
                v.mu.mem_write(at, b"\1")
            v.render()
            v.all = False
            texts = list(dict.fromkeys(v.texts))
            title = next((t for t in texts if t.startswith("Unbound: ")), None)
            out[(title, sum(k[0] == title for k in out)) if title else (category, page)] = texts, picture
        for key in steps:
            v.press(key)
    assert v.view() == SETTINGS_VIEW
    return out


def name_entry(v):
    v.call(EDIT_PRESET_NAME, EDIT)
    v.go(EDIT_VIEW, EDIT_LAYER)
    return keys(v, ("right", RIGHT))


ACTION_KEY, PANEL_MODE, ASSIGN_TITLES = 5, 0x281852B4, (dc.HOME + 0x1720, dc.HOME + 0x1750)
PAGE_MARKER = 0x281B893C                                # the knob panel's page marker's width: 800 / pages
CATEGORIES = (("Ins/Outs", (RIGHT,)), ("Preferences", (RIGHT,)), ("MIDI/Tempo", (RIGHT,)), ("Footswitches", (LEFT, DOWN)),
              ("Unbound", (LEFT,)), ("Displays", (LEFT,)), ("EXP Pedals", ()))
SCREENS = {"home": home, "nam": nam, "nam full": nam_full, "panels": panels, "focus": focus, "models": models, "ends": ends,
           "favorites": favorites, "folder": folder,
           "presets": presets, "settings": settings, "name entry": name_entry}


def difference(a, b):
    """None, or (pixels that differ, their box x0, y0, x1, y1)."""
    if a == b:
        return None
    off = [k for k, (p, q) in enumerate(zip(dc.pixels(a), dc.pixels(b))) if p != q]
    return len(off), min(k % 800 for k in off), off[0] // 800, max(k % 800 for k in off), off[-1] // 800


def shot(name, *pictures):
    """The frames side by side, and where the last two differ in white after them."""
    folder = os.environ.get("LOOK_SHOTS")
    if not folder:
        return
    from PIL import Image
    rows = [[tuple((v >> s & 31) * 255 // 31 for s in (10, 5, 0)) for v in dc.pixels(p)] for p in pictures]
    if len(pictures) > 1:
        rows.append([(255, 255, 255) if p != q else (0, 0, 0) for p, q in zip(*rows[-2:])])
    out = Image.new("RGB", (808 * len(rows) - 8, 480), (255, 0, 255))
    for n, row in enumerate(rows):
        part = Image.new("RGB", (800, 480))
        part.putdata(row)
        out.paste(part, (808 * n, 0))
    out.save(os.path.join(folder, name.replace(" ", "_") + ".png"))
