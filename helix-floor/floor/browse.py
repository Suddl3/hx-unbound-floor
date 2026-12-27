"""Browsing settings (in every --mix and web build): presets, models and chain blocks can load after a chosen delay or
on a press instead of on every move. The settings are browse_settings.py's, the code m4/browse*.c (one module, compiled
ahead of time: browse_prebuilt.py).

The module goes into the unused copy of the DSP program at the start of segment 2 (FINDINGS.md, "Where the relocated
tables go"), at BASE, between the model tables and the bridge port, so it is in every mix's image at one address and
reaches every hook with a plain branch. Nothing runs at start-up: the hooks below are written into the image, and each
one behaves as the firmware does while its setting is Default.

HOOKS: every site the build changes: (address, form, stock bytes, the module's symbol, number).
  "b"   the 4 bytes become `b.w symbol` (a function's first instructions, which the module runs itself, or a tail branch)
  "bl"  a `bl`'s target becomes the symbol
  "word" a pointer in the image becomes the symbol | 1
A hook's part is its tuple's (DRAW_HOOKS: its number's); parts_of, below, has the parts and how to leave some out."""
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
BASE, END = 0x28050000, 0x28060000
MARKS = BASE + 0x10                             # struct br_marks (m4/browse.h)
MAGIC = 0x31575242                              # "BRW1"
# which parts the module is built with: parts_of and env_parts, below the hooks

# head and marks first, at fixed places; the data section ends with a word of its own (br_tail), so that the zeroed variables are in
# the bytes too (the place holds the DSP program's copy, nothing zeroes it)
LD = """ENTRY(br_head)
SECTIONS {
  . = %#x;
  .text : { KEEP(*(.head)) KEEP(*(.marks)) KEEP(*(.text*)) *(.rodata*) }
  .data : { *(.data*) *(.bss*) *(COMMON) KEEP(*(.tail)) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) }
}
"""

# Each part's own hooks, kept apart so that the parts can be written side by side
CORE_HOOKS = ()
PRESET_HOOKS = (
    (0x28104484, "b", "f0b587b0", "br_at_load", 1),             # every preset load, whoever asks: counted
    (0x28104584, "b", "70b50546", "br_at_edit_load", 1),        # the editor's write of the whole edit buffer: likewise
    (0x280d5cc6, "bl", "81f8a139", "br_home_move", 1),          # home: the knob moved, the countdown starts
    (0x280d5b9e, "bl", "92f8a139", "br_home_pending", 1),       # home's title: is another preset pending? (two ways in)
    (0x280d5bbe, "bl", "92f8a139", "br_home_pending", 1),
    (0x28091bf2, "bl", "c4f085ff", "br_home_press", 1),         # the knob's press, which opens the list
    (0x280d0fd8, "bl", "91f86c50", "br_list_press", 1),         # list: a press of the knob or the joystick
    (0x280d100e, "bl", "33f039fa", "br_list_enter", 1),         # a setlist opened: its first preset's load
    (0x280d1044, "bl", "81f86d20", "br_list_move", 1),          # down, up: the countdown starts
    (0x280d1066, "bl", "81f86d20", "br_list_move", 1),
    (0x280d10d0, "bl", "fff7d2fd", "br_list_knob", 1),          # the knob: the rows are drawn, then the countdown starts
    (0x280d10d6, "bl", "85f86d30", "br_list_count", 1),
    (0x280d0ebc, "bl", "33f080fa", "br_list_marks", 1),         # the list drawn anew, and shown: the marks
    (0x280d1532, "bl", "32f045ff", "br_list_marks", 1),
    (0x280d02ac, "b", "30b587b0", "br_move_preset", 1),         # the side panel's Move Preset (and snapshot) knobs
    (0x280d08ae, "bl", "c1f7ddff", "br_rename_preset", 1),      # ... and Rename Preset
)
DRAW_HOOKS = (
    (0x280D12CC, "bl", "bdf7b4fd", "br_draw_presets", 1),       # the preset list's paint, as it takes the widgets' lock
    (0x280CB85A, "bl", "c3f7edfa", "br_draw_picker", 2),        # the block picker's
)
PICKER_HOOKS = (
    # the loads inside the picker's own routines (held while Blocks isn't Default)
    (0x280CA494, "bl", "7ef0f6fa", "br_hold_assign", 2),        # a column of models opens
    (0x280CAAAE, "bl", "7df0e9ff", "br_hold_assign", 2),        # a step up / down in it
    (0x280CAB8A, "bl", "7df07bff", "br_hold_assign", 2),
    (0x280CABF8, "bl", "6df066fe", "br_hold_models", 2),        # the same for one half of a dual block
    (0x280CAC56, "bl", "6df037fe", "br_hold_models", 2),
    (0x280CA386, "bl", "fef703ff", "br_hold_favorite", 2),      # the favorites open
    (0x280CAE4A, "bl", "fef7a1f9", "br_hold_favorite", 2),      # a step in them
    (0x280CAE5E, "bl", "fef797f9", "br_hold_favorite", 2),
    (0x280CAEB4, "bl", "6ff06ef8", "br_hold_split", 2),         # split types: the wheel, then the keys
    (0x280CAEEA, "bl", "6ff053f8", "br_hold_split", 2),
    (0x280CB4A0, "bl", "6ef078fd", "br_hold_split", 2),
    (0x280CB554, "bl", "6ef01efd", "br_hold_split", 2),
    (0x280CB00A, "bl", "6ef059fd", "br_hold_input", 2),
    (0x280CB044, "bl", "6ef03cfd", "br_hold_input", 2),
    (0x280CB0DE, "bl", "6ef0b5fd", "br_hold_output", 2),
    (0x280CB218, "bl", "6ef018fd", "br_hold_output", 2),
    # the routines: opening a column, the steps, the core's notices, the view
    (0x280CA004, "b", "2de9f04f", "br_pick_enter", 2),
    (0x280CAA00, "b", "2de9f041", "br_pick_model", 2),
    (0x280CACE8, "b", "2de9f047", "br_pick_favorite", 2),
    (0x280CAF38, "b", "2de9f043", "br_pick_input", 2),
    (0x280CB054, "b", "2de9f041", "br_pick_output", 2),
    (0x280C9D78, "b", "f0b583b0", "br_pick_notice", 2),
    (0x280CBA0C, "b", "2de9f04f", "br_pick_show", 2),           # the view shown or hidden
    (0x280CBC56, "bl", "fdf739ff", "br_pick_layout", 2),        # its columns laid out: as it opens
    (0x280CBAAA, "bl", "fef70ff8", "br_pick_layout", 2),        # and where it is open already
    # in the key routine: the press, and the own-notice flag after right opened the models
    (0x280CB3B8, "b", "40f05d81", "br_pick_press", 2),
    (0x280CB396, "b", "86f84a40", "br_pick_own", 2),
    # the block inspector's keys and knobs: no editing of a favorite that waits
    (0x280AFFFC, "b", "2de9f04f", "br_pick_panel_key", 2),
    (0x280AE6D8, "b", "2de9f041", "br_pick_panel_knob", 2),
    (0x280B1818, "bl", "82f8a400", "br_pick_panel_again", 2),   # and the inspector shown again: none once the list has left Favorites
)
WHEEL_HOOKS = (
    # the joystick's wheel on the home screen, its press, the knob panel's title
    (0x280AE91C, "bl", "e3f70cfb", "br_wheel", 2),
    (0x280D522E, "bl", "bdf739fb", "br_wheel_key", 2),  # a key on the home screen: is the joystick pressed while a model waits?
    (0x280D532A, "bl", "bdf787fe", "br_wheel_press", 2),  # the joystick let go: was it turned? (after the chain's own press)
    (0x280ABE2C, "b", "2de9f04f", "br_wheel_title", 2),
    # what the step for one click (0x28091f38) reads of the block, and the next / previous model's own reads
    (0x28091F96, "bl", "a7f045fd", "br_wheel_byte_in", 2),
    (0x28092316, "bl", "a7f085fb", "br_wheel_byte_in", 2),
    (0x28092170, "bl", "a7f01efd", "br_wheel_byte_out", 2),
    (0x280922B6, "bl", "a7f07bfc", "br_wheel_byte_out", 2),
    (0x280923A2, "bl", "a7f0c1fd", "br_wheel_split_of", 2),
    (0x280923D4, "bl", "a7f0a8fd", "br_wheel_split_of", 2),
    (0x28092000, "bl", "3ff070fd", "br_wheel_full", 2),
    (0x280920C8, "bl", "3ff00cfd", "br_wheel_full", 2),
    (0x28092010, "bl", "20f012fd", "br_wheel_favorite_of", 2),
    (0x280920DA, "bl", "20f0adfc", "br_wheel_favorite_of", 2),
    (0x28092202, "bl", "b6f063fd", "br_wheel_desc_of", 2),
    (0x281495AA, "bl", "eef707ff", "br_wheel_ids_of", 2),
    (0x28149B8C, "bl", "f3f7a8f9", "br_wheel_element_of", 2),
    # and the loads it makes
    (0x28092362, "bl", "a7f0adfb", "br_wheel_set_input", 2),
    (0x280921CA, "bl", "a7f03ffd", "br_wheel_set_output", 2),
    (0x280924D6, "bl", "a7f0b9fb", "br_wheel_set_output", 2),
    (0x280923FA, "bl", "a7f0cbfd", "br_wheel_set_split", 2),
    (0x28092414, "bl", "a7f08efe", "br_wheel_split_on", 2),
    (0x2809259A, "bl", "b5f015fc", "br_wheel_place", 2),
    (0x280925C0, "bl", "b5f002fc", "br_wheel_place", 2),
    (0x28092376, "bl", "b5f08dfd", "br_wheel_place_looper", 2),
    (0x2809256C, "bl", "b5f092fc", "br_wheel_place_looper", 2),
    (0x28092382, "bl", "a6f07dfc", "br_wheel_mark", 2),
    (0x28092578, "bl", "a6f082fb", "br_wheel_mark", 2),
    (0x280925A6, "bl", "a6f06bfb", "br_wheel_mark", 2),
    (0x280925CC, "bl", "a6f058fb", "br_wheel_mark", 2),
    (0x2809223C, "bl", "72f0d6f8", "br_wheel_select", 2),
    (0x2809226E, "bl", "72f0bdf8", "br_wheel_select", 2),
    (0x2809238A, "bl", "72f02ff8", "br_wheel_select", 2),
    (0x28092580, "bl", "71f034ff", "br_wheel_select", 2),
    (0x28092216, "bl", "a7f06df8", "br_wheel_clear", 2),
    (0x28092264, "bl", "b6f012fc", "br_wheel_assign", 2),
    (0x28092466, "bl", "2bf0fbf8", "br_wheel_unassign_switch", 2),
    (0x2809246E, "bl", "17f021f8", "br_wheel_unassign", 2),
    (0x2809247A, "bl", "17f059f8", "br_wheel_unassign_bypass", 2),
)
# the select calls of the cursor's two routines
CHAIN_MOVES = (
    # left / right (0x280d285c)
    (0x280d2966, "31f041fd"), (0x280d29d2, "31f00bfd"), (0x280d2a48, "31f0d0fc"), (0x280d2aa8, "31f0a0fc"),
    (0x280d2ac2, "31f093fc"), (0x280d2ade, "31f085fc"), (0x280d2b00, "31f074fc"), (0x280d2b14, "31f06afc"),
    (0x280d2b22, "31f063fc"), (0x280d2b40, "31f054fc"), (0x280d2b4c, "31f04efc"), (0x280d2b74, "31f03afc"),
    (0x280d2b9a, "31f027fc"), (0x280d2bb2, "31f01bfc"), (0x280d2bda, "31f007fc"), (0x280d2bf2, "31f0fbfb"),
    (0x280d2bfe, "31f0f5fb"), (0x280d2c0a, "31f0effb"), (0x280d2c28, "31f0e0fb"), (0x280d2c3c, "31f0d6fb"),
    (0x280d2c4e, "31f0cdfb"), (0x280d2c7a, "31f0b7fb"),
    # up / down (0x280d2c80)
    (0x280d2d56, "31f049fb"), (0x280d2e10, "31f0ecfa"), (0x280d2ee6, "31f081fa"), (0x280d2f48, "31f050fa"),
    (0x280d2f96, "31f029fa"), (0x280d3000, "31f0f4f9"), (0x280d301a, "31f0e7f9"), (0x280d30a8, "31f0a0f9"),
    (0x280d30c2, "31f093f9"), (0x280d30ec, "31f07ef9"), (0x280d3118, "31f068f9"), (0x280d313a, "31f057f9"),
    (0x280d3158, "31f048f9"), (0x280d317a, "31f037f9"), (0x280d3208, "31f0f0f8"), (0x280d328e, "31f0adf8"),
    (0x280d32be, "31f095f8"), (0x280d32e4, "31f082f8"), (0x280d330a, "31f06ff8"), (0x280d331a, "31f067f8"),
    (0x280d3328, "31f060f8"), (0x280d333a, "31f057f8"), (0x280d339a, "31f027f8"), (0x280d33d0, "31f00cf8"),
    (0x280d33da, "31f007f8"), (0x280d3400, "30f0f4ff"), (0x280d3418, "30f0e8ff"),
)
CHAIN_HOOKS = (
    (0x280d5222, "bl", "2ff0e1f8", "br_chain_key", 3),          # the key listener reads the selection; the knob's
    (0x280d5c6e, "bl", "2ef0bbfb", "br_chain_at", 3),
    (0x280d286c, "bl", "31f0bcfd", "br_chain_at", 3),           # left / right: where a move starts
    (0x280d2874, "bl", "31f0b8fd", "br_chain_at", 3),
    (0x280d2c90, "bl", "31f0aafb", "br_chain_at", 3),           # up / down: likewise
    (0x280d5300, "bl", "bdf7b8fa", "br_chain_press", 3),        # the joystick is let go: a press
) + tuple((at, "bl", stock, "br_chain_to", 3) for at, stock in CHAIN_MOVES)
CHAIN_DRAW_HOOKS = (
    (0x28089EE0, "bl", "ccf04efd", "br_chain_before", 3),        # the render task, before a frame's paints
    (0x28089F32, "bl", "ccf03dfd", "br_chain_after", 3),         # and after them, before the frame is handed over
)


# ---- the parts ----
# presets, picker (the block picker), wheel (the home wheel) and chain. Presets is always in and the wheel needs the picker;
# a part left out is neither compiled nor hooked and behaves as with Default. For tests only, BROWSE_PARTS names them (such as
# presets,chain) and BROWSE_PHASE names a set by number: 1 presets, 2 presets, picker and wheel, 3 all. Not set: all.
ALL_PARTS = ("presets", "picker", "wheel", "chain")
PHASES = {1: ALL_PARTS[:1], 2: ALL_PARTS[:3], 3: ALL_PARTS}
DRAW_PARTS = {1: "presets", 2: "picker", 3: "chain"}       # DRAW_HOOKS: a row's number -> its part


def parts_of(parts):
    """A list such as "presets,chain" (or its names, or a phase number) -> the parts' names in ALL_PARTS' order, presets
    among them. Exits on a name that is not a part and on the wheel without the picker."""
    if isinstance(parts, int):
        return PHASES[parts]
    if isinstance(parts, str):
        parts = [p.strip() for p in parts.split(",") if p.strip()]
    unknown = sorted(set(parts) - set(ALL_PARTS))
    if unknown:
        raise SystemExit(f"BROWSE_PARTS: no such part: {', '.join(unknown)} (the parts: {', '.join(ALL_PARTS)})")
    if "wheel" in parts and "picker" not in parts:
        raise SystemExit("BROWSE_PARTS: the wheel needs the picker")
    return tuple(p for p in ALL_PARTS if p == "presets" or p in parts)


def env_parts(env=os.environ):
    """The parts the environment asks for."""
    parts, phase = env.get("BROWSE_PARTS"), env.get("BROWSE_PHASE")
    if parts and phase:
        raise SystemExit("BROWSE_PARTS and BROWSE_PHASE are both set: set one of them")
    if phase:
        if phase not in ("1", "2", "3"):
            raise SystemExit(f"BROWSE_PHASE={phase}: 1, 2 or 3")
        return PHASES[int(phase)]
    return parts_of(parts) if parts else ALL_PARTS


PARTS = env_parts()
PHASE = PARTS                                   # the name the tests pass on to hooks()


def hooks(parts=None):
    """The hooks of the parts that are in (None: the environment's)."""
    parts = PARTS if parts is None else parts_of(parts)
    tables = (("presets", CORE_HOOKS), ("presets", PRESET_HOOKS), (None, DRAW_HOOKS), ("picker", PICKER_HOOKS),
              ("wheel", WHEEL_HOOKS), ("chain", CHAIN_HOOKS), ("chain", CHAIN_DRAW_HOOKS))
    out = tuple(h for part, table in tables for h in table if (part or DRAW_PARTS[h[4]]) in parts)
    assert len({h[0] for h in out}) == len(out), "a site is hooked twice"
    return out


def _defs():
    """The settings' fields (settings.py's registry) and the fixed addresses for m4/browse_core.c."""
    import browse_settings as B
    import settings as S
    out = [f"-DRECORDS={S.RECORDS:#x}u", f"-DRECORD={S.RECORD:#x}u", f"-DVALUE={S.VALUE:#x}u",
           f"-DPACK_WORD={S.PACK_WORD:#x}u", f"-DPACK_LSB={S.PACK_LSB}u", f"-DBR_MARKS={MARKS:#x}u",
           "-DDELAY_MS=" + ",".join(map(str, B.DELAYS_MS)), "-DBACK_MS=" + ",".join(map(str, B.BACK_MS))]
    for name, key in (("PRESETS", "presets"), ("BLOCKS", "blocks"), ("CHAIN", "chain"), ("BACK", "back")):
        p = S.registry("browse." + key)
        s = next(s for s in B.SETTINGS if s.key == p.key)
        out.append(f"-DF_{name}={{{p.word},{p.lsb},{(1 << p.width) - 1},{s.max},{s.default}}}")
    return out


def command(parts=ALL_PARTS, defs=(), names=()):
    """What the module's compile takes -> (the source, the flags, the symbols asked for: every hook's, and `names`).
    Nothing in the module refers to the hooks' functions, so the linker must keep what it finds unused, and no link-time
    optimisation may drop it first (zig 0.13 turns that on by itself)."""
    m4 = os.path.join(HERE, "m4")
    names = tuple(dict.fromkeys(("br_head", "br_marks") + tuple(h[3] for h in hooks(parts)) + tuple(names)))
    with_parts = [f"-DBR_WITH_{p.upper()}={int(p in parts)}" for p in ALL_PARTS[1:]]
    return os.path.join(m4, "browse.c"), [
        "-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall", "-Werror", "-I" + m4, "-Wl,-e,br_head",
        "-Wl,--no-gc-sections", "-fno-lto"] + with_parts + _defs() + list(defs), names


def compiled(parts=ALL_PARTS, at=BASE, defs=(), names=()):
    """The module compiled now (zig) -> (its bytes at `at`, {symbol: address})."""
    import look_boot as lb
    src, flags, names = command(parts, defs, names)
    return lb.compile_(src, flags, at, names, ld=LD)


def build(parts=None, at=BASE, defs=(), names=()):
    """-> (the module's bytes at `at`, {symbol: address}) with every hook's symbol, and `names` (for tests): the prebuilt
    module where it is the one asked for (browse_prebuilt.py), else a compile."""
    import browse_prebuilt
    parts = PARTS if parts is None else parts_of(parts)
    if (parts, at, tuple(defs), tuple(names)) == (ALL_PARTS, BASE, (), ()) and not browse_prebuilt.compiling():
        code, syms = browse_prebuilt.module()
    else:
        code, syms = compiled(parts, at, defs, names)
    assert len(code) <= END - BASE, f"the browsing module: {len(code)} B, room {END - BASE}"
    assert syms["br_head"] == at and syms["br_marks"] == at + MARKS - BASE, syms
    assert struct.unpack_from("<I", code)[0] == struct.unpack_from("<I", code, 0x10)[0] == MAGIC
    assert struct.unpack_from("<I", code, len(code) - 4)[0] == MAGIC, "the zeroed variables are not in the bytes"
    return code, syms


def branch(at, to, link):
    """`b.w to` or `bl to` at `at`."""
    to &= ~1
    off = to - (at + 4)
    assert off % 2 == 0 and -(1 << 24) <= off < (1 << 24), (hex(at), hex(to))
    s = off >> 24 & 1
    j1, j2 = (off >> 23 & 1) ^ 1 ^ s, (off >> 22 & 1) ^ 1 ^ s
    return struct.pack("<2H", 0xF000 | s << 10 | off >> 12 & 0x3FF,
                       (0xD000 if link else 0x9000) | j1 << 13 | j2 << 11 | off >> 1 & 0x7FF)


def patches(parts=None):
    """Everything the build writes: [(address, stock bytes or None for the module's place, new bytes)]."""
    code, syms = build(parts)
    out = [(BASE, None, code)]
    for site, form, stock, sym, _ in hooks(parts):
        new = struct.pack("<I", syms[sym] | 1) if form == "word" else branch(site, syms[sym], form == "bl")
        assert len(bytes.fromhex(stock)) == 4, hex(site)
        out.append((site, bytes.fromhex(stock), new))
    return out
