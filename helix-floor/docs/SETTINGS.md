# On-unit settings for features (Helix Floor)

A feature can put its own options on the Floor, in **Global Settings > Unbound**: a 7th category beside Ins/Outs ..
Displays (an open padlock), with a page per feature titled "Unbound: <feature>". The feature declares its options in
Python and the build does the rest: labels, value strings, range and default, the page, saving, and carrying the values
over firmware installs. The feature's M4 code reads a value from one address. Code: `helix-floor/floor/settings.py` and
`m4/settings.s`.

A build where no enabled feature declares a setting is unchanged: no module, no patch.

With Look A (`stage_look.py`, the builder's "New screens") Global Settings shows the seven categories as cards four a
row, each picture over its name, Unbound in the seventh (the third of the second row); with the six stock categories
alone it keeps its three wide cards a row. Look A tells the two apart by the grid map's 7th byte (6: the 4 x 2 grid
below). The joystick moves on that grid with or without Look A.

## Adding a setting to a feature

1. **Claim an ID** on its own line in `settings.IDS` (`settings.py`):

   ```python
   122: "dsp_meter.paths",         # DSP Meter / Paths
   ```

   Take a free ID from the list below. An ID never changes meaning once a build has used it, because a unit may still
   hold its value. A removed setting's line stays in `IDS`.

2. **Declare it** in the feature's module, next to its `ENABLED` flag:

   ```python
   SETTINGS = (settings.Setting(122, "dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1),)
   SETTINGS_TITLE = "DSP Meter"            # its page: "Unbound: DSP Meter"
   ```

   | Field | Meaning |
   |---|---|
   | `id`, `key` | the claimed ID and its `IDS` key |
   | `label` | the two lines above the knob: `(section, name)`, each 1 to 12 printable characters |
   | `choices` | 2 to 16 value strings of up to 15 characters; the value is the choice's index |
   | `lo`, `hi` | instead of `choices`: a whole number `lo..hi` (0 to 9999), shown as digits |
   | `default` | the value on a fresh unit and after "Restore Global Settings" |
   | `category` | `"Unbound"` (the default), or a stock one: `"Ins/Outs"`, `"Preferences"`, `"MIDI/Tempo"`, `"Footswitches"`, `"EXP Pedals"`, `"Displays"` |

   `SETTINGS_TITLE` names the feature's page (default: the module's name; "Unbound: " + it fits 63 characters);
   `SETTINGS_ORDER` (default 100, then the module name) orders the pages.

That is all: the build finds every imported feature module that declares `SETTINGS` (a tuple of `Setting`) and uses the
enabled ones. Nothing in `stage_main.py` changes. `collect` refuses a declaration that breaks a rule (an ID that isn't
spare or isn't claimed for this key, a label or choice that is too long, a default out of range, an ID declared twice),
so a mistake fails the build.

## Reading a setting from M4 code

The value is one aligned 32-bit word in the firmware's settings store:

```
value = *(u32 *)settings.value_addr(id)        # = 0x284e80ac + 0x28 * id + 0xc
```

- Give the module a data word and have the feature's `build()` write `settings.value_addr(id)` into it, so the
  assembly never hard-codes an ID:

  ```
      ldr r12, my_switch      @ the address of the value (the build writes it)
      ldr r12, [r12]
      cmp r12, #0             @ Off
      beq stock_path
  ```

- A single word load needs no lock, so it is safe from any task and inside hooks that run under other locks.
  `GET_VALUE` (0x28150828) also works (the DSP meter uses it), but it takes the settings store's mutex. Use it only
  where taking that lock can't cause trouble, for example in paint code.
- **Treat a value outside the range as the default.** A stored value only changes through the knob, which keeps it in
  range, but a unit can hold an old value from an experiment.
- A change on the unit takes effect at the next read; nothing has to be notified.

## What a user gets

| Event | Feature settings | Stock Global Settings |
|---|---|---|
| Restart or power cycle | kept | kept |
| Installing a build that also has the setting | **kept** | reset (stock) |
| Installing a build without it (or without any feature settings) | reset | reset |
| Installing a build that brings it back after a build without it | default | reset |
| Global Settings > "Restore Global Settings" | default | default |
| Footswitch "reset Global Settings" at power-on | **kept** (the firmware can't tell it from an install) | reset |
| Other power-on factory resets | default | reset |
| HX Edit restoring a Global Settings backup | the backup's value | the backup's |

How the "kept" rows work: every firmware install ends in a boot that deletes the Global Settings file before the settings
are loaded. The module reads our values from the file first. It keeps a value only when the file came from a build that
declared the same ID (the marker, ID 57, records which spare IDs the build declared) and the value is in range. Once
the boot has finished setting up the settings (it clears their "needs saving" state at the end), the module marks them
to be saved, so the file holds the value again before the next power-off or install.

## Limits

- **IDs:** 20 spare IDs exist (no stock code reads or writes them). Used:

  | ID | Key | |
  |---|---|---|
  | 57 | `settings.marker` | the framework's marker (on no page) |
  | 58 | `powercab_vol.cab1` | Powercab 1 / Vol Source |
  | 59 | `powercab_vol.cab2` | Powercab 2 / Vol Source |
  | 60 | `powercab_vol.max` | Powercab / Max Volume |
  | 61 | `ir_filter.enabled` | IR/NAM / Slot Filter |
  | 74 | `dsp_meter.blocks` | DSP Meter / Blocks |
  | 118 | `look_a.model_list_view` | Look A's Model List / View (not the framework's: see below) |
  | 119 | `look_a.name_entry` | Look A's Name Entry / Keyboard (likewise) |
  | 122 | `dsp_meter.paths` | DSP Meter / Paths |

  Free IDs: 62, 63, 120, 121, 123, 124, 125, 129, 130, 131, 132.

  118 and 119 belong to Look A (`stage_look.py`): its boot code labels them and puts them in Preferences page 2's last
  two slots itself, and the stock code keeps their values. `settings.RESERVED_OWN_CODE` refuses a declaration of either,
  and a setting put in Preferences never takes those two slots (`RESERVED_SLOTS`). Preferences gets no appended pages
  either, since its table would move away from them: a full Preferences fails the build.

- **Pages:** 6 settings a page; a feature with more gets more pages under the same title. A setting put in a stock
  category takes its first empty slot (stock 3.80.0 has empty slots in Ins/Outs page 4, Preferences page 2 (two, besides
  Look A's), MIDI/Tempo page 2 and Displays), and pages are appended when the category is full (not Preferences).
- **Code room:** the module is 1,648 bytes (192 of them the Unbound icon's widgets) plus its table: 4 + 24 x (settings +
  1, the marker) + 16 x choice strings, and the Unbound pages (12 bytes of IDs, a 4-byte title pointer and the title
  each). It goes in the segment-0 cave, or after segment 1 when the cave is full (as the other modules do). Segment 1's
  tail is shared with Look A, whose parts go at 0x1008cd00..0x10091000 after the build (`stage_look.py`): when the
  module would run past 0x1008cd00, it goes to the 4 KB above Look A's parts (0x10091000..0x10092000, which Look A leaves
  free) and the bytes between stay zero, where Look A puts its parts (`stage_main.LOOK_A`, `RESERVE`). In the builder
  that is every mix with the DSP meter and without NAM Full, with Look A or without. With NAM Full the module goes in
  the tables' hole instead (`stage_full.settings_place`): its room is reserved from the hole's top, right below the
  editor info module's room, sized to the built module, and NAM Full's own modules are placed from the hole's start up
  below it. Segment 1 and the 4 KB reserve are not used.

## Worked example: the DSP meter (`NAM_DSP_METER=1`)

Two settings whose values the meter's existing M4 code reads with `GET_VALUE`, so the declarations keep its encoding
(Blocks 0 = On, 1 = Off):

```python
SETTINGS = (settings.Setting(74, "dsp_meter.blocks", ("DSP Meter", "Blocks"), ("On", "Off"), default=1),
            settings.Setting(122, "dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1))
SETTINGS_TITLE = "DSP Meter"
```

On the unit: Global Settings > Unbound > "Unbound: DSP Meter", Blocks and Paths on the first two knobs.

## Worked example: the IR/NAM filter's switch (`NAM_IR_FILTER=1`)

```python
SETTINGS = (settings.Setting(61, "ir_filter.enabled", ("IR/NAM", "Slot Filter"), ("Off", "On"), default=1),)
SETTINGS_TITLE = "IR/NAM Filter"
```

`ir_filter.build()` writes `settings.value_addr(61)` into the module's `if_on` word, and `ir_filter.s` checks it in two
places: after the knob's stock step, Off (0) returns the step untouched; after a model assignment, Off skips the settle.
The class table keeps updating either way, so turning the switch back On needs no reload. `test_ir_filter.py`'s
`TestSwitch` sets the value word to each value and checks both behaviours.

A value saved under ID 118 by an older build (where the switch used that ID, before Look A took it) is not carried over
to ID 61: the carry-over rule goes by the marker, and such a build's marker lists 118, not 61. Installing this build
drops the old 118 value (the framework no longer reads it) and the switch starts at its default, On.

## Tests

- `floor/test_settings.py`: the declarations, the rules, the automatic collection (a made-up feature gets its page from
  its declaration alone), Unbound pages, the padlock's pixels, page placement, and this file against `settings.IDS`.
- `floor/test_settings_m4.py` and `floor/test_settings_tab.py` (unicorn): the limits, carry-over and value-text code, and
  the Unbound hooks (grid highlight, the 7th icon's widgets, slot lookup, knob turn / press, repaint, titles), each
  against the registers and stack the stock code has at its site.
- A feature's own test should set the value word to each of its values and check each behaviour.
- `tests/test_floor_settings.py` (with `HX_FLOOR_HXF` = the stock Floor 3.80.0 file): the plain build is still its
  reference MD5; with the DSP meter, the built main program runs in unicorn: every joystick move over the 4 x 2 grid, the
  stock categories' slots unchanged, the Unbound page and its title, the icon in the picture store. With Look A added
  to that build, the grid's code, map and places are unchanged and every joystick move is the same.
- `floor/test_look_panel.py BUILT.hxf` (a Look A build): Global Settings drawn for the six-category grid and for the
  4 x 2 one (the seven cards in their cells, nothing under them), the widgets placed and put back at the grid's places,
  and the build's `fs_show7` placing the Unbound picture and name in the seventh card.

## How it hooks the firmware (3.80.0)

| Site | Hook | What it does |
|---|---|---|
| `0x2814ea2c` limits function | `fs_limits` | our IDs: int, the declared min / max / default (or the carried value on the boot after an install) |
| `0x280fa758` Global Settings reset | `fs_keep` | on an install's boot (state 0x100), reads the settings file first and keeps the values the rules allow |
| `0x281514a4` end of the settings' boot init | `fs_saved` | after the stock clear of the store's state: marks it for saving when a value was carried over |
| `0x280941c0` value text | `fs_text` | our IDs' strings or numbers; other IDs go to the stock code. The trampoline is `ldr.w pc, [pc, #-0]`, the form Look A's boot code checks for before it takes over the target word: its own text for 118 / 119 runs first, then `fs_text` |
| `0x280c3f2c`, `0x280c4420`, `0x280c4128`, `0x280c41f0` (category grid) | `fs_hilite`, `fs_init7`, `fs_paint7`, `fs_show7` | the Unbound icon and label: highlight, create, paint, and on show place (column 2's x and row 1's y, as the menu's own widgets there are placed: the stock grid's cell or Look A's card) and invalidate (outside the stock widget block) |
| `0x280c2d54`, `0x280c3b1c`, `0x280c3740`, `0x280c3200` | `fs_slot`, `fs_turn`, `fs_press`, `fs_repaint` | category 6: its page table for slots, knobs, knob press and repaint; 0..5 go to the stock cases |
| `0x280c2f54` knob panel title | `fs_title` | "Unbound: <feature>" per page |
| grid code `0x280c3ee0..0x280c4450`, positions `0x28083618..`, the page count / title / icon literals | in place | the 4 x 2 grid, "no cell" = 0xff, 7-entry arrays in the module. The map at `0x280c4450` gets 6 in its 7th byte (padding in the stock), which Look A reads to draw four cards a row; Look A puts the six stock widgets back at the positions here when Global Settings hides |
| pictures 690 / 691 / 435 (the stock Info set, unused) | in place | the padlock, drawn by `settings.padlock` (the same bytes on every platform) |
| labels `0x28097c58` / `0x28098acc` | data | each setting's label |
