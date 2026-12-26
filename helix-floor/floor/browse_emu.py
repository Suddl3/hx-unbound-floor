"""Test helper (not a test): the views that browse, in the emulator (cortex-m4) on a firmware image (the stock file, or
a built one): the image after its own reset code, the stock views made and shown by their own code, their listeners
called through the event post, navigation by the app's own routine. Used by test_browse_stock.py.

  rig = Rig(path)
  rig.home(); rig.preset_list(setlist, preset)     # a view, as on the unit
  rig.chain(layout, start, spillover)              # the home screen on a grid of our own
  rig.picker(pos, model, side, cab, favorite)      # the block picker on a block of our own
  rig.home_wheel(pos, model, side, cab, favorite)  # the home screen, where the wheel changes that block's model
  rig.favorites(models)                            # the favorites store
  rig.tuner()                                      # the tuner's view
  rig.external_model(pos, model, side); rig.make_unavailable(model, ...); rig.block(pos)
  rig.knob(code, delta); rig.key(code, kind); rig.tick(n)
  rig.calls          [(name, args, return address)] of the load and select routines, in order
  rig.state()        the cursors, what is loaded, and the selected block's model and favorite

The load routines are recorded and do not run: preset_load changes the current (setlist, preset) pair and sends the
core notices 1 / 5 and 1 / 6. The selection setters run as they are.

The picker's routines that set something are recorded and take effect on the rig's own model of the core (rig.blocks,
.favorite_marks, .sources, .splits), so the next read sees it, and they post the core notice the picker listens for (5
/ 10 a block's model, 5 / 11 the split type, 7 the input, 8 the output; taken from what the picker's and the app's
notice handlers read, not from the posting code). The assigns are recorded at their entries and take effect in the one
body both end in; a routine a build has hooked at its entry takes effect where the hook comes back (8 bytes in). So a
build's hooks run, and one that refuses leaves the model as it was.

Replaced besides them, each for want of the running system or of files:
- a take of a semaphore that is empty returns at once (there is no scheduler: the wait is for the screen's DMA);
- the picture widget's blit does nothing (the picture library is not loaded);
- a preset's name is "setlist.preset" (the setlist file is not there);
- the favorites store is memory of our own, empty until rig.favorites() (its files are not there);
- whether a block is a dual one is answered from the rig's model too: none is but those a layout of rig.chain() has;
- a notice to the editor is dropped (no editor), and so is the level meter's move to the selected block (no DSP);
- the tuner's view does nothing to the DSPs and hears no note;
- once rig.picker() or rig.home_wheel() has run, the core is marked ready and the model tables are set up by their own
  code, and these answer from the rig's model: the one preset there is (handle 0) is valid, a block's descriptor and element, the favorite a
  block came from, the split type, a path's input and output, the looper (there is none) and BYPASS; a parameter reads
  as zero, the meters too, and a parameter write is dropped. A favorite is matched to a block by its model alone.
  Every model, split type and source is available (an empty preset) but those in rig.unavailable; the order, the skips
  and the columns are the firmware's own code on its own tables;
- Look A's boot: its task is made and run here; the system's delay returns at once.

Not there: app init itself (so the app's own tick listener, which only times bypass actions, is not registered), the
event bus (a preset manager notice goes straight to the fan-out after the input that posted it, without the app's
preset event case), the render task (no view is painted; with Look A a frame is handed over after each input, which
is when it takes the shown view's keys), the block inspector but in home_wheel() (layer 1 is otherwise registered
with an empty handler) and the metronome's init (it stays Off)."""
import importlib
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                               UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

import metro_emu as me
import settings as S

HOME, LIST, LIST_INSPECTOR, BROWSER, GRID = 0x2818C21C, 0x2818AD84, 0x2818AC1C, 0x28188EB8, 0x2818C104
LAYER_MAIN = 0x28185254
# the block inspector (layer 1): app init's literal of its handler, and its set-up
INSPECTOR_SHOW, INSPECTOR_INIT = 0x28093788, 0x280B1858
# The views and layers in the order app init registers them (Look A knows the views by their place in the pool). Each
# is given by the literals of app init that hold its paint, handler, data and the place the node goes to, read from the
# image: a build may put its own routine there.
VIEW_REG, LAYER_REG = 0x2808A974, 0x2808A9D0
VIEWS = ((0x2809372C, 0x28093728, 0x280936C8, 0x28093730),      # 0 home
         (0x28093738, 0x28093734, 0x280936CC, 0x2809373C),      # save / rename
         (0x28093744, 0x28093740, 0x280936D8, 0x28093748),      # tuner
         (0x28093750, 0x2809374C, 0x280936DC, 0x28093754),      # model browser
         (0x2809375C, 0x28093758, 0x280936E0, 0x28093760),      # setlist
         (0x28093768, 0x28093764, 0x280936E8, 0x2809376C),      # Command Center
         (0x28093774, 0x28093770, 0x280936F8, 0x28093778),      # Global EQ
         (0x28093780, 0x2809377C, 0x280936FC, 0x28093784))      # Global Settings
# layer 1 (the block inspector: run only by home_wheel()) and layer 5 (the setlist inspector)
COMMON_PAINT, INSPECTOR_HANDLER, MAIN_NODE, INSPECTOR_NODE = 0x2809378C, 0x280937B0, 0x28093700, 0x280937B4
UI_INIT = 0x2808AA94                              # the screen system: its locks and node pools
INITS = ((0x280D36F0, GRID), (0x280D7488, HOME), (0x280D15CC, LIST), (0x280D0ADC, LIST_INSPECTOR),
         (0x280CC1BC, BROWSER))
# the app's own key and encoder listeners (its tick listener only times bypass actions, from lists app init makes)
APP_LISTENERS = ((0x2818F628, 0x280919D9, 1, b"app_sw"), (0x28185304, 0x2808FFBD, 2, b"app_ew"))
REQUEST_VIEW, REQUEST_LAYER, APPLY_NAV, NAV_MASK = 0x28092B54, 0x28092BAC, 0x2808F724, 0x2818F830
VIEW_INDEX, LAYER_INDEX = 0x28185241, 0x28185240
CUR_SETLIST, CUR_PRESET, SEL_POS, SEL_ROW = 0x281EE468, 0x281EE46C, 0x281F2030, 0x281F2034
WRAP_EVENT, FAN_OUT = 0x28104C44, 0x2809016C   # a preset manager event wrapped as a core notice, and the app's fan-out
NAME_BUF, EVENT_BUF, NOTICE_BUF, TEXT = 0x29A00800, 0x29A00900, 0x29A00940, 0x29A00A00

# the grid model the home view draws and the cursor moves over (position: 20 x path + 0 input A, 1..8 row A, 9 output A,
# 10 split or input B, 11..18 row B, 19 merge or output B; column: 0..7 row A, 8..15 row B)
G_SPLIT, G_MERGE, G_ROW_B, G_OWN_IN, G_OWN_OUT = 0x21, 0x23, 0x25, 0x27, 0x29      # per path
G_BYPASS, G_CATEGORY, G_MODEL, G_FREEZE = 0x2D, 0x4D, 0x70, 0x113
NO_MODEL, NO_COLUMN = 0x2F2, 8
HOME_REFRESH = 0x280D5EF4
SPILLOVER_MIRROR, LIVE_PATH = 0x2818F624, 0x28093ED0

# every load and select routine: address: (name, its arguments). "d": a pointer to a model, recorded as (dual, model A,
# model B); "f": a pointer into the favorites store, recorded as the favorite's number; "o": where a model is written,
# recorded as the model written. A favorite or a source is (position or DSP, value).
# the picker's view of the core
CLASS_TABLE = 0x2813E6F4                                # each model's class, from the lists (the core's set-up)
MODEL_DB_INIT, CORE_READY = 0x28134D84, 0x28137B00        # model tables' set-up; a word: the core's state, ready at +8
ITEM_TO_DESC, SUB_COUNT, ITEM_COUNT = 0x28147B7C, 0x28126DB8, 0x28126DC4
ITEM_TABLE, CAT_MASKS = 0x28134220, 0x284E6660           # item records per (category, type); available types per DSP
REFRESH_AVAILABLE, BLOCK_DESC, ASSIGN_BODY = 0x2814BABC, 0x28148CCC, 0x28148908
FAVORITE_OF, FAVORITE_MATCH = 0x28138868, 0x280B2648
SPLIT_GET, INPUT_GET, OUTPUT_GET = 0x28139F28, 0x28139A24, 0x28139BB0
PRESET_VALID, PREVIOUS_MODEL, ELEMENT_DESC, DECODE = 0x2813C454, 0x28149E30, 0x2813CEE0, 0x281410F4
PICTURE_CATEGORY = 0x28147A14                           # which picture a block's strip gets: its category
METERS_OF, METER_OF, PARAM_ADJUST = 0x2814E04C, 0x2814E280, 0x2814B134  # the inspector's meters; a parameter write
PARAM_READ = 0x2813AAB8
ENDPOINT_PARAM = 0x2814A834                             # a parameter of any block, inputs and outputs too
DSP_BYTE = 0x28147678                                   # a byte the core keeps per DSP, read when an input changes
LOOPER, BYPASS_GET, BYPASS_SET = 0x2813A590, 0x2813A7EC, 0x2813A894
TYPE_AVAILABLE, INPUT_AVAILABLE, LOOPER_AT = 0x28147B58, 0x28148FD4, 0x2813A52C
RECORD, DESC, SIDE_A, SIDE_B = 0x150, 0x34, 0xC, 0x20   # a favorite's record; a block descriptor and its two sides
NO_BLOCK = b"\0" + b"\xff" * 8 + bytes(DESC - 9)
HOOKED = b"\xdf\xf8\x00\xf0"                            # ldr.w pc, [pc]: a build's jump at a routine's entry

CALLS = {
    0x28104484: ("preset_load", "vv"),
    0x281043EC: ("select_block", "vv"),
    0x28104464: ("select_block_quiet", "vv"),
    0x28148A84: ("block_assignModel", "vvd"),
    0x28148A8C: ("core_assignModelFromEditor", "vvd"),
    0x28147DC8: ("core_setBlockAtPosition", "vvf"),
    0x28147E94: ("core_setBlockAtPositionNotifyPath", "vvf"),
    0x28138774: ("helixCore_getModelIdB", "vvo"),
    0x28138680: ("helixCore_getModelIdA", "vvo"),
    0x281388C8: ("helixCore_setBlockModel", "vvd"),
    0x28139F94: ("helixCore_setSplitType", "vvv"),
    0x28139AC0: ("helixCore_setPathInput", "vvv"),
    0x28139C4C: ("helixCore_setPathOutput", "vvv"),
    0x281392F4: ("helixCore_clearBlock", "vv"),
    0x280B224C: ("favorites_restoreAssigns", "vvv"),
    0x28138C80: ("helixCore_setBlockFavorite", "vvv"),
}
RUN_THROUGH = (0x281043EC, 0x28104464)           # recorded and left to run
ASSIGNS = (0x28148A84, 0x28148A8C)               # recorded; they take effect in ASSIGN_BODY
HOOKABLE = (0x28147DC8, 0x28147E94, 0x28139F94, 0x28139AC0, 0x28139C4C, 0x281388C8, 0x281392F4)

SEM_BLOCK, SEM_LEAVE = 0x10089356, 0x1008934E    # a semaphore take's wait, and its way out
PICTURE_BLIT = 0x2808B334
# the preset manager's post calls the bus routine of the record's type (app init sets these words; here all are ours)
EVENT_CALLBACKS, BUS = tuple(0x281F6F58 + o for o in range(0xEC, 0x108, 4)), 0x29A00B00
PRESENT, FRAME = 0x28156870, 0x285A3F50          # the hand-over of a drawn frame to the LCD, and a frame
PRESET_NAME = 0x281064A4
EDITOR_NOTICE = 0x280EA058
BLOCK_IS_DUAL = 0x281383BC                        # the cursor asks it of both ends of a move; needs the core's blocks
METERS = (0x2814E794, 0x2814E670, 0x2814C1A8)               # the I/O level meters follow the selected block (DSP sends)
FAVORITES, NO_FAVORITES = 0x280B2DD8, 0x29900000      # the favorites store's getter (it opens its files)
DELAY_SLOT, DELAY_STOCK = 0x28156AF4, 0x1008971D
TASK_CREATE, TASK_START, DELAY = 0x28156770, 0x28156AC8, 0x28156AF0
FOOT_LOOP = 0x280A1F94                           # a return address Look A's delay hook runs its tick for
SETTLE_TICKS = 3000
# stock settings the views read: id: value (stored as a choice, tag 1)
STOCK_SETTINGS = {0x1B: 0, 0x49: 0, 0x68: 0, 0x80: 0, 0x88: 0, 0xCB: 0}
# what the tuner's view asks of the DSPs as it is shown, ticks and leaves: mute, trails, the meters off and on, the tuner
# itself and its reading
TUNER_DSP = (0x281474E0, 0x28147590, 0x2814E028, 0x2813AFBC, 0x2813B048, 0x28137E48, 0x2814D634, 0x2814CE3C)
# the grid picker() puts its block on: a block at every column of row A, and a split with a row B
PICKER_LAYOUT = (("xxxxxxxx", "xxxxxxxx", 2, 6, False, False), ("xxxxxxxx", None, None, None, False, False))
# a layout's letters: a plain block, a dual cab, an amp with cab
CHAIN_MODELS = {"x": (2, 0, 0), "d": (14, 1, 0), "a": (11, 0, 0)}


class Rig(me.Floor):
    def __init__(self, image):
        """image: the stock file or a built one. (Floor.__init__ is not used: it is the metronome's set-up.)"""
        self.path = image
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in me.REGIONS:
            mu.mem_map(b, s)
            mu.mem_write(b, me.base(image)[b])
        self.got, self.writes, self.ctl_writes, self.log, self.log_all = [], [], [], [], False
        self.calls, self.notices, self.recording = [], [], False
        self.core, self.blocks, self.favorite_marks, self.sources, self.splits = False, {}, {}, {}, {}
        self.unavailable, self.saved, self.back_to = set(), {}, {}
        self.favorite_descs, self.models, self.stepped = [], {}, 0
        self.names = {}
        lists = self.lists = self.get(me.LISTS)
        for c in range(7):                       # the boot's empty lists: a sentinel at itself
            if self.get(lists + 8 * c) == 0:
                self.put(lists + 8 * c, lists + 8 * c)
                self.put(lists + 8 * c + 4, lists + 8 * c)
        self._replace()
        for word in S.PACK_WORDS:                # our settings at their defaults
            me.Floor.setting(self, word, 2, S.PACK_WORD)
        for sid, value in STOCK_SETTINGS.items():
            me.Floor.setting(self, sid, 1, value)
        self.put(me.TIMER, 0x10000000)
        for k, (node, handler, cls, name) in enumerate(APP_LISTENERS):
            mu.mem_write(TEXT + 16 * k, name + b"\0")
            self.put(node + 8, handler)
            mu.mem_write(node + 0x10, bytes([cls]))
            self.call(me.UI_ADD, node, TEXT + 16 * k)
        self.call(UI_INIT, count=200_000_000)
        for at, data in INITS:
            self.call(at, data, count=40_000_000)
        for paint, handler, data, var in VIEWS:
            self._register(VIEW_REG, self.get(paint), self.get(handler), self.get(data), self.get(var))
        self._register(LAYER_REG, self.get(COMMON_PAINT), self._nothing(), LAYER_MAIN, self.get(MAIN_NODE))
        self._register(LAYER_REG, self.get(COMMON_PAINT), self.get(INSPECTOR_HANDLER), LIST_INSPECTOR,
                       self.get(INSPECTOR_NODE))
        self.look_a, self.present = self.get(DELAY_SLOT) != DELAY_STOCK, False
        self.home()
        if self.look_a:
            self._boot_look_a()
            self.present = True
            self.flush()
        self.notices.clear()
        self.calls.clear()
        self.recording = True

    # ---- set-up ----
    def _register(self, register, paint, handler, data, var):
        self.mu.reg_write(UC_ARM_REG_R2, data)
        node = self.call(register, paint, handler)
        assert node, "no room in the node pool"
        self.put(var, node)

    def _nothing(self):
        self.mu.mem_write(me.HANDLER, b"\x70\x47")                       # bx lr
        return me.HANDLER | 1

    def _back(self, u, r0=0):
        u.reg_write(UC_ARM_REG_R0, r0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)

    def _at(self, at, hook):
        self.mu.hook_add(UC_HOOK_CODE, hook, begin=at, end=at)

    def _replace(self):
        self._at(SEM_BLOCK, lambda u, a, s, _: u.reg_write(UC_ARM_REG_PC, SEM_LEAVE | 1))
        self._at(PICTURE_BLIT, lambda u, a, s, _: self._back(u))
        self.mu.mem_write(BUS, b"\x70\x47")                             # bx lr
        for word in EVENT_CALLBACKS:
            self.put(word, BUS | 1)

        def bus(u, a, s, _):
            self.notices.append(bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 20)))
            self._back(u)
        self._at(BUS, bus)

        def name(u, a, s, _):
            pair = (u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1))
            at = NAME_BUF + 0x20 * (pair[1] & 7)
            u.mem_write(at, b"%d.%d\0" % pair)
            self._back(u, at)
        self._at(PRESET_NAME, name)
        for at in METERS:
            self._at(at, lambda u, a, s, _: self._back(u))
        def not_dual(u, a, s, _):
            desc = self.blocks.get(u.reg_read(UC_ARM_REG_R1))
            u.mem_write(u.reg_read(UC_ARM_REG_R2), bytes((NO_BLOCK if desc is None else desc)[:9]))
            self._back(u)
        self._at(BLOCK_IS_DUAL, not_dual)
        for at in TUNER_DSP:
            self._at(at, lambda u, a, s, _: self._back(u))
        self._at(EDITOR_NOTICE, lambda u, a, s, _: self._back(u))
        self._at(FAVORITES, lambda u, a, s, _: self._back(u, NO_FAVORITES))
        for at in CALLS:
            self._at(at, self._called)
        self._at(ASSIGN_BODY, self._assign)
        for at in HOOKABLE:
            self._at(at + 8, self._come_back)
        for at, read in ((BLOCK_DESC, self._block_desc), (REFRESH_AVAILABLE, self._refresh),
                         (FAVORITE_OF, self._favorite_of), (FAVORITE_MATCH, self._favorite_match),
                         (METERS_OF, self._no_meters), (METER_OF, self._no_meter), (PARAM_ADJUST, lambda u: 0),
                         (PARAM_READ, self._no_param), (ENDPOINT_PARAM, self._no_endpoint_param),
                         (PRESET_VALID, lambda u: self._regs(u)[0] == 0), (PICTURE_CATEGORY, self._category),
                         (SPLIT_GET, self._split_get), (INPUT_GET, self._source_get), (OUTPUT_GET, self._source_get),
                         (LOOPER, self._looper), (BYPASS_GET, self._no_bypass), (BYPASS_SET, lambda u: 0),
                         (TYPE_AVAILABLE, self._available), (INPUT_AVAILABLE, self._available),
                         (LOOPER_AT, lambda u: 0), (DSP_BYTE, self._no_dsp_byte)):
            self._at(at, self._core_stub(read))
        self._at(PREVIOUS_MODEL, self._previous_model)
        self._at(ELEMENT_DESC, self._element)

    def _core_stub(self, answer):
        """An answer from the rig's model of the core once it is set up, the firmware's own before."""
        def stub(u, a, s, _):
            if self.core:
                self._back(u, answer(u) or 0)
        return stub

    # ---- the model of the core ----
    def _regs(self, u):
        return [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]

    def _block_desc(self, u):
        _, pos, out = self._regs(u)
        u.mem_write(out, bytes(self.blocks.get(pos, NO_BLOCK)))

    def _refresh(self, u):
        """Which models are available: all but rig.unavailable, the types and categories that hold one."""
        for cat, subs in self.models.items():
            mask = 0
            for sub, items in enumerate(subs):
                for idx in range(items):
                    free = (cat, sub, idx) not in self.unavailable
                    u.mem_write(self.get(ITEM_TABLE + 4 * (sub + 4 * cat)) + 0x30 * idx + 0x28, bytes([free]))
                    mask |= free << sub
            for dsp in range(2):
                self.put(CAT_MASKS + 4 * (19 * dsp + cat), mask)

    def _category(self, u):
        _, pos, which = self._regs(u)
        u.mem_write(u.reg_read(UC_ARM_REG_R3), bytes([self.blocks.get(pos, NO_BLOCK)[SIDE_A if which else SIDE_B]]))

    def _previous_model(self, u, at, size, _):
        self.stepped = u.reg_read(UC_ARM_REG_R1)

    def _element(self, u, at, size, _):
        """The block being stepped back from, as the core's element: the firmware's decoder of the block's ids."""
        if self.core:
            out = u.reg_read(UC_ARM_REG_R2)
            u.mem_write(TEXT + 0x180, bytes(self.blocks.get(self.stepped, NO_BLOCK)[:9]))
            u.reg_write(UC_ARM_REG_R0, TEXT + 0x180)
            u.reg_write(UC_ARM_REG_R1, out)
            u.reg_write(UC_ARM_REG_PC, DECODE | 1)

    def _favorite_of(self, u):
        _, pos, out = self._regs(u)
        u.mem_write(out, struct.pack("<i", self.favorite_marks.get(pos, -1)))

    def _favorite_match(self, u):
        """The favorite that is the block's model: the one it came from if that still is."""
        _, pos, _ = self._regs(u)
        desc = self.blocks.get(pos, NO_BLOCK)
        same = [i for i, f in enumerate(self.favorite_descs) if f[1:9] == desc[1:9]]
        was = self.favorite_marks.get(pos, -1)
        self.favorite_marks[pos] = was if was in same else same[0] if same else -1
        return self.favorite_marks[pos] & 0xFFFFFFFF

    def _split_get(self, u):
        _, dsp, out = self._regs(u)
        self.put(out, self.splits.get(dsp, 0x101))

    def _source_get(self, u):
        _, pos, out = self._regs(u)
        u.mem_write(out, bytes([self.sources.get(pos, 1)]))

    def _looper(self, u):
        _, out_pos, out = self._regs(u)
        self.put(out_pos, 0x28)
        u.mem_write(out, NO_BLOCK[:5])

    def _no_meter(self, u):
        self.put(u.reg_read(UC_ARM_REG_R2), 0)

    def _no_meters(self, u):
        self._no_meter(u)
        self.put(u.reg_read(UC_ARM_REG_R3), 0)

    def _no_param(self, u):
        u.mem_write(u.reg_read(UC_ARM_REG_R3), bytes(12))

    def _no_endpoint_param(self, u):
        """(core, position, parameter, out value, out text, size)"""
        u.mem_write(u.reg_read(UC_ARM_REG_R3), bytes(8))
        u.mem_write(self.get(u.reg_read(UC_ARM_REG_SP)), bytes(self.get(u.reg_read(UC_ARM_REG_SP) + 4)))

    def _no_dsp_byte(self, u):
        u.mem_write(u.reg_read(UC_ARM_REG_R2), b"\0")

    def _no_bypass(self, u):
        u.mem_write(u.reg_read(UC_ARM_REG_R2), bytes(1))

    def _available(self, u):
        u.mem_write(u.reg_read(UC_ARM_REG_R2), bytes([1]))

    def _notice(self, kind, sub=0, pos=0, value=0):
        self.notices.append(struct.pack("<I4B2I", 0, kind, sub, 0, 0, pos, value) + bytes(4))

    def _set_block(self, pos, new, second=False):
        """An assigned model. Of a dual block, a second cab that stays keeps its description (the picker sends the
        first one's new model with the second's id). second: the picker's set of the second half alone, which
        describes that half's new model where an assign describes the first."""
        new, old = bytearray(new[:0x28]) + bytes(DESC - 0x28), self.blocks.get(pos, NO_BLOCK)
        if new[0] != 1:                                      # (the caller leaves the second side as it was on its stack)
            new[0x14:] = bytes(DESC - 0x14)
        else:
            a, b = new[SIDE_A:SIDE_A + 8], new[SIDE_B:SIDE_B + 8]
            if second:
                a, b = old[SIDE_A:SIDE_A + 8], a
            if old[0] == 1 and new[5:9] == old[5:9]:
                b = old[SIDE_B:SIDE_B + 8]
            new[SIDE_A:SIDE_A + 8], new[SIDE_B:SIDE_B + 8] = a, b
        self.blocks[pos] = bytes(new)

    def _assign(self, u, at, size, _):
        if self.core:
            _, pos, desc = self._regs(u)
            self._set_block(pos, u.mem_read(desc, 0x28))
            self.favorite_marks[pos] = -1
            self._notice(5, 10, pos)
            self._back(u)

    def _effect(self, at, regs, u):
        """What a setting routine does to the model; its return value."""
        core, a, b = regs
        if at == 0x281388C8:
            self._set_block(a, u.mem_read(b, 0x28), second=True)
            self._notice(5, 10, a)
        elif at in (0x28147DC8, 0x28147E94):
            self.blocks[a] = self.favorite_descs[self._favorite_at(b)]
            self._notice(5, 10, a)
        elif at == 0x281392F4:
            self.blocks[a], self.favorite_marks[a] = NO_BLOCK, -1
            self._notice(5, 10, a)
        elif at == 0x28139F94:
            self.splits[a] = b
            self._notice(5, 11, value=b)
        elif at in (0x28139AC0, 0x28139C4C):
            self.sources[a] = b
            self._notice(7 if at == 0x28139AC0 else 8, value=b)
        elif at == 0x28138C80:
            self.favorite_marks[a] = struct.unpack("<i", struct.pack("<I", b))[0]
        elif at in (0x28138774, 0x28138680):
            desc = self.blocks.get(a, NO_BLOCK)
            u.mem_write(b, bytes(desc[5:9] if at == 0x28138774 else desc[1:5]))
        return 0

    def _favorite_at(self, rec):
        return (rec - NO_FAVORITES - 0x2C) // RECORD

    def _come_back(self, u, at, size, _):
        """A hooked routine's own code, reached from the hook: its effect, then out to who called it."""
        saved = self.saved.pop(at - 8, None)
        if saved:
            regs, sp, kept = saved
            u.reg_write(UC_ARM_REG_SP, sp)
            for r, v in kept:
                u.reg_write(r, v)
            u.reg_write(UC_ARM_REG_R0, self._effect(at - 8, regs, u))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)

    def _called(self, u, at, size, _):
        name, spec = CALLS[at]
        regs = self._regs(u)
        if at == 0x28104484 or not self.core:
            args = [regs[k] for k in range(len(spec))]
        else:
            args = []
            for kind, v in zip(spec, regs):
                if kind == "d":
                    d = bytes(u.mem_read(v, 9))
                    args += [(d[0], int.from_bytes(d[1:5], "little"), int.from_bytes(d[5:9], "little"))]
                elif kind == "f":
                    args.append(self._favorite_at(v))
                elif kind == "o":
                    desc = self.blocks.get(regs[1], NO_BLOCK)
                    args.append(int.from_bytes(desc[5:9] if at == 0x28138774 else desc[1:5], "little"))
                else:
                    args.append(v)
        if self.recording:
            self.calls.append((name, tuple(args), u.reg_read(UC_ARM_REG_LR) & ~1))
        if at == 0x28104484:
            self._loaded(args[0], args[1])
        if at in RUN_THROUGH or at in ASSIGNS and self.core:
            return
        if self.core and at in HOOKABLE and bytes(u.mem_read(at, 4)) == HOOKED:
            kept = [(r, u.reg_read(r)) for r in
                    (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                     UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_LR)]
            self.saved[at] = (regs, u.reg_read(UC_ARM_REG_SP), kept)
            return
        self._back(u, self._effect(at, regs, u) if self.core else 0)

    def _boot_look_a(self):
        """Look A's own boot: the foot switch loop's delay runs its tick until it makes its task; the task checks the
        firmware and switches the screens on, and is stopped once it waits. A look has been chosen before: the first-time
        question is test_look_ask.py's."""
        self.setting("interface.asked", 1)
        boot, made, delays = self.get(DELAY_SLOT) & ~1, [], []

        def create(u, a, s, _):
            made.append(u.reg_read(UC_ARM_REG_R0))
            self._back(u, 1)
        self._at(TASK_CREATE, create)
        self._at(TASK_START, lambda u, a, s, _: self._back(u))

        def delay(u, a, s, _):
            if made:
                delays.append(u.reg_read(UC_ARM_REG_R0))
                if len(delays) == 5:            # redraw's four waits, then the task's own loop
                    u.emu_stop()
                    return
            self._back(u)
        self._at(DELAY, delay)
        for _ in range(SETTLE_TICKS + 5):
            self.call(boot, 100, ret=FOOT_LOOP)
            if made:
                break
        assert made, "Look A made no task"
        before = self.get(me.metro_mode.POST_LIT)
        self.mu.reg_write(UC_ARM_REG_LR, me.RET | 1)
        self.mu.reg_write(me.UC_ARM_REG_SP, me.SP - 0x1000)
        self.mu.emu_start(made[0] | 1, me.RET, count=200_000_000)
        assert self.get(me.metro_mode.POST_LIT) != before, "Look A stayed off (its check of the firmware)"
        self.flush()

    # ---- loads and changes from elsewhere ----
    def _loaded(self, setlist, preset):
        self.put(CUR_SETLIST, setlist)
        self.put(CUR_PRESET, preset)
        self.notices += [struct.pack("<4B4I", 1, sub, 0, 0, setlist, preset, 0, 0) for sub in (5, 6)]

    def external_preset(self, setlist, preset):
        """A load from elsewhere (footswitch, MIDI, editor): the pair and its notices."""
        self._loaded(setlist, preset)
        self.flush()

    def external_select(self, block, row=None):
        """A selection from elsewhere (position, row byte)."""
        was, self.recording = self.recording, False
        self.call(0x281043EC, block, self.mu.mem_read(SEL_ROW, 1)[0] if row is None else row)
        self.recording = was
        self.flush()

    def flush(self):
        """What the other tasks would do now: preset manager notices to the app (in the order posted), navigation,
        and with Look A a frame handed to the LCD (which is when it takes the shown view's keys)."""
        while self.notices:
            notice = self.notices.pop(0)
            if notice[0]:                        # a preset manager event (type at 0): wrapped, as the app gets it
                self.mu.mem_write(EVENT_BUF, notice)
                self.call(WRAP_EVENT, NOTICE_BUF, EVENT_BUF)
            else:                                # a core notice (the core handle, 0, at 0): as it is
                self.mu.mem_write(NOTICE_BUF, notice)
            self.call(FAN_OUT, NOTICE_BUF, count=40_000_000)
        for _ in range(8):
            if not self.get(NAV_MASK):
                break
            self.call(APPLY_NAV, count=40_000_000)
        assert not self.get(NAV_MASK), f"navigation does not settle ({self.get(NAV_MASK):#x})"
        if self.look_a and self.present:
            self.call(PRESENT, FRAME, count=200_000_000)

    # ---- views ----
    def show(self, view, layer):
        self.call(REQUEST_VIEW, view)
        self.call(REQUEST_LAYER, layer)
        self.flush()

    def home(self):
        self.show(0, 1)

    def preset_list(self, setlist=0, preset=0):
        """Home with (setlist, preset) loaded, then the preset knob's press, as on the unit."""
        if self.view() != 0:
            self.home()
        if self.loaded() != (setlist, preset):
            self.external_preset(setlist, preset)
        was, self.recording = self.recording, False
        self.key(18, 1)
        self.key(18, 2)
        self.recording = was
        assert self.view() == 4, self.view()

    def chain(self, layout, start=1, spillover=False):
        """The home screen on a grid of our own. layout: per path (row A, row B or None, split column, merge column,
        row B's own input, row B's own output), a row as 8 characters, "x" a block, "d" a dual cab, "a" an amp with cab;
        start: the selected position; spillover: Preset Spillover on. The grid is frozen, so no notice rebuilds all of
        it from the core. With a dual block in it, or once the core is set up, the rig's model has the blocks, and the
        grid what the firmware takes from them: the first half's category and model."""
        self.home()
        if any(ch in "da" for path in layout for row in path[:2] for ch in row or ""):
            self._core()
        self.blocks, self.favorite_marks = {}, {}
        self.mu.mem_write(GRID + G_FREEZE, b"\x01")
        for path, (row_a, row_b, split, merge, own_in, own_out) in enumerate(layout):
            for at, value in ((G_SPLIT, NO_COLUMN if split is None else split),
                              (G_MERGE, NO_COLUMN if merge is None else merge), (G_ROW_B, int(row_b is not None)),
                              (G_OWN_IN, int(own_in)), (G_OWN_OUT, int(own_out))):
                self.mu.mem_write(GRID + at + path, bytes([value]))
            for row, blocks in enumerate((row_a, row_b or "." * 8)):
                for c, ch in enumerate(blocks):
                    col, pos = 8 * row + c, 20 * path + 1 + 10 * row + c
                    category, model = (0, NO_MODEL) if ch == "." else (12, 1)
                    if self.core and ch != ".":
                        desc = self.blocks[pos] = self.model(*CHAIN_MODELS[ch])
                        category, model = desc[SIDE_A], struct.unpack_from("<I", desc, 1)[0]
                    self.mu.mem_write(GRID + G_CATEGORY + 16 * path + col, bytes([category]))
                    self.mu.mem_write(GRID + G_BYPASS + 16 * path + col, b"\x00")
                    self.put(GRID + G_MODEL + 4 * pos, model)
        me.Floor.setting(self, 0x80, 1, int(spillover))
        self.mu.mem_write(SPILLOVER_MIRROR, bytes([spillover]))
        self.mu.mem_write(LIVE_PATH, b"\x00")
        self.external_select(start, 0)
        self.call(HOME_REFRESH, HOME, count=40_000_000)
        self.flush()

    def tuner(self):
        """The tuner's view, by the app's own navigation (the footswitch's function asks for the same; its settings'
        layer is not registered here)."""
        self.show(6, 1)
        assert self.view() == 6, self.view()

    # ---- the picker ----
    def _call(self, at, *args):
        for r, v in zip((UC_ARM_REG_R2, UC_ARM_REG_R3), args[2:]):
            self.mu.reg_write(r, v)
        return self.call(at, *(args[:2] + (0, 0))[:2], count=20_000_000)

    def _core(self):
        """The model tables by their own set-up, and the core marked ready: from here the rig's model answers for it."""
        if self.core:
            return
        self.call(MODEL_DB_INIT, count=200_000_000)
        self.call(CLASS_TABLE, count=50_000_000)
        ready = self.get(CORE_READY)
        self.mu.mem_write(ready + 8, b"\x02")
        for cat in range(19):
            subs = self._call(SUB_COUNT, cat)
            self.models[cat] = [self._call(ITEM_COUNT, cat, sub) for sub in range(subs)]
        self.core = True
        self._refresh(self.mu)

    def model(self, cat, sub, idx):
        """The block descriptor of a model, as the firmware's own list makes it (the block picker's columns:
        category, type, row). Category 0 is None."""
        self._core()
        if cat == 0:
            return NO_BLOCK
        self.mu.mem_write(TEXT + 0x100, bytes(DESC))
        assert not self._call(ITEM_TO_DESC, cat, sub, idx, TEXT + 0x100), (cat, sub, idx)
        return bytes(self.mu.mem_read(TEXT + 0x100, DESC))

    def favorites(self, models):
        """The favorites store: a favorite per (category, type, row)."""
        self.favorite_descs = [self.model(*m) for m in models]
        self.mu.mem_write(NO_FAVORITES, bytes(RECORD * len(models)))
        for i, desc in enumerate(self.favorite_descs):
            rec = NO_FAVORITES + RECORD * i
            self.mu.mem_write(rec, b"Favorite %d\0" % (i + 1))
            self.mu.mem_write(rec + 0x2C, b"\x06")                  # a block's record (7 is the looper's kind)
            self.mu.mem_write(rec + 0x31, desc[:9])
        self.put(NO_FAVORITES + 0xA800, len(models))

    def block(self, pos=None):
        """A block's model: (dual, side A, side B or None), a side (category, type, row); None: empty."""
        desc = self.blocks.get(self.get(SEL_POS) if pos is None else pos, NO_BLOCK)
        side = lambda at: (desc[at], desc[at + 1], struct.unpack_from("<I", desc, at + 4)[0])
        return (desc[0], side(SIDE_A), side(SIDE_B) if desc[0] else None) if desc[SIDE_A] else None

    def _with_block(self, pos, model, side, cab, favorite):
        """The home screen with the block at pos (side: 1 the second half of a dual block) selected, holding a model.
        model: (category, type, row), None for empty. cab: the row of a dual block's second cab, if not the list's
        own. favorite: the block came from this favorite (of favorites()), which also sets its model. Positions 0 and 9
        are path A's input and output, 10 its split."""
        self.chain(PICKER_LAYOUT, pos)
        self._core()
        if favorite is not None:
            desc = self.favorite_descs[favorite]
        else:
            desc = self.model(*model) if model else NO_BLOCK
        if cab is not None:
            desc = self._half(desc, 1, (desc[SIDE_B], desc[SIDE_B + 1], cab))
        self.blocks[pos], self.favorite_marks[pos] = bytes(desc), -1 if favorite is None else favorite
        if side:
            self.external_select(pos, side)

    def picker(self, pos=1, model=(2, 0, 0), side=0, cab=None, favorite=None):
        """The block picker on a block (_with_block's arguments), opened as on the unit by the joystick's press on the
        home screen."""
        self._with_block(pos, model, side, cab, favorite)
        was, self.recording = self.recording, False
        self.key(19, 1)
        self.key(19, 2)
        self.recording = was
        assert self.view() == 1, self.view()
        self.calls.clear()

    def home_wheel(self, pos=1, model=(2, 0, 0), side=0, cab=None, favorite=None):
        """The home screen on a block (_with_block's arguments) with the block inspector run by its own handler, so
        that the joystick wheel, knob 7, changes the model (Joystick Encoder, setting 0x68: 0 the wheel changes the
        model unless the joystick is held, 1 only while it is)."""
        self._with_block(pos, model, side, cab, favorite)
        node = self.get(self.get(MAIN_NODE))
        self.call(INSPECTOR_INIT, LAYER_MAIN)
        self.put(node + 8, self.get(INSPECTOR_SHOW))
        was, self.recording = self.recording, False
        self.show(0, 0)
        self.show(0, 1)
        self.recording = was
        self.calls.clear()

    def make_unavailable(self, *models):
        """These models (category, type, row) can't be chosen from now on (no room, the engine lock)."""
        self.unavailable.update(models)
        self._refresh(self.mu)

    def _half(self, desc, side, model):
        """A dual block's descriptor with another model in one half."""
        other, desc = self.model(*model), bytearray(desc)
        for at, new in ((1 + 4 * side, other[1:5]), (SIDE_B if side else SIDE_A, other[SIDE_A:SIDE_A + 8])):
            desc[at:at + len(new)] = new
        return bytes(desc)

    def external_model(self, pos, model, side=None):
        """A block's model changed from elsewhere (the editor): the model and its notice. side: only that half of the
        dual block that is there."""
        self.blocks[pos] = (NO_BLOCK if not model else self.model(*model) if side is None else
                            self._half(self.blocks[pos], side, model))
        self.favorite_marks[pos] = -1
        self._notice(5, 10, pos)
        self.flush()

    # ---- input ----
    def post(self, cls, code, value=0, scan=True):
        if cls == 3:                             # a tick: 10 ms after the last one
            self.now = self.now + 10_000 & 0xFFFFFFFF
        self.mu.mem_write(me.EV, bytes([cls, code, 0, 0]) + struct.pack("<i", value))
        self.call(me.POST, me.EV, count=40_000_000)

    def knob(self, code, delta):
        self.post(2, code, delta)
        self.flush()

    def key(self, code, kind=1):
        """kind: 1 press, 2 release, 3 release before hold, 5 hold."""
        self.post(1, code, kind)
        self.flush()

    def press(self, code):
        """A press and release, as a short tap: values 1, 3, 2. (The order of a release before hold and the release
        is as in the key value list, not checked against the panel; a key that acts on release needs it checked.)"""
        self.key(code, 1)
        self.key(code, 3)
        self.key(code, 2)

    def tick(self, n=1):
        for _ in range(n):
            self.post(3, 0)
            self.flush()

    # ---- state ----
    def byte(self, at):
        return self.mu.mem_read(at, 1)[0]

    def view(self):
        return self.byte(VIEW_INDEX)

    def loaded(self):
        return self.get(CUR_SETLIST), self.get(CUR_PRESET)

    def _pair(self, at):
        """A per-side byte of the picker."""
        return tuple(self.mu.mem_read(BROWSER + at, 2))

    def state(self):
        return {"view": self.view(), "layer": self.byte(LAYER_INDEX), "loaded": self.loaded(),
                "selected": (self.get(SEL_POS), self.byte(SEL_ROW)),
                "home_pending": self.byte(HOME + 0x19A0), "home_countdown": self.byte(HOME + 0x19A1),
                "list_setlist": self.byte(LIST + 0x58), "list_preset": self.byte(LIST + 0x59),
                "list_column": self.byte(LIST + 0x6C), "list_countdown": self.byte(LIST + 0x6D),
                "model_own": self.byte(BROWSER + 0x4A), "favorite_own": self.byte(BROWSER + 0x41),
                "column": self.byte(BROWSER + 0x43), "category": self._pair(0x4F), "type": self._pair(0x51),
                "row": (self.get(BROWSER + 0x54), self.get(BROWSER + 0x58)),
                "tops": tuple(self.mu.mem_read(BROWSER + 0x47, 3)), "lines": tuple(self.mu.mem_read(BROWSER + 0x44, 3)),
                "block": self.block(), "favorite": self.favorite_marks.get(self.get(SEL_POS), -1),
                "splits": dict(self.splits), "sources": dict(self.sources)}

    def setting(self, key, value):
        """A setting as the store holds it. key: a registry key (ours: its field of a pack word) or a stock id."""
        if isinstance(key, int):
            me.Floor.setting(self, key, 1, value)
            return
        p = S.registry(key)
        module = importlib.import_module(S.GROUP_MODULES[p.group])
        declared = getattr(module, "SETTINGS_ALL", None) or module.SETTINGS
        default = next(d.default for d in declared if d.key == key)
        mask = (1 << p.width) - 1
        assert 0 <= value <= mask, (key, value)
        w = self.get(me.word_at(p.word)) & ~(mask << p.lsb)
        me.Floor.setting(self, p.word, 2, w | (value ^ default) << p.lsb)
