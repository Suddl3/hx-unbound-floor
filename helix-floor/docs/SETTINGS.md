# On-unit settings for features (Helix Floor)

A feature can put its own options on the Floor, in **Global Settings > Unbound**: a 7th category beside Ins/Outs ..
Displays (an open padlock), with a page per feature titled "Unbound: <feature>". The feature declares its options in
Python and the build does the rest: labels, value strings, range and default, the page, saving, and carrying the values
over firmware installs. Values are stored as bit fields of "pack words" and shown through virtual IDs, so every
build stores and shows each setting in the same place and switching builds keeps them. Code: `helix-floor/floor/settings.py` and
`m4/settings.s`. Every setting the Floor has, and changing them from a PC: [GLOBAL_SETTINGS.md](GLOBAL_SETTINGS.md).

A build where no enabled feature declares a setting is unchanged: no module, no patch (its MD5 is the stock pipeline's).
Installing such a build resets Global Settings as stock firmware does, ours included.

With Look A (`stage_look.py`; Global Settings > Unbound: Interface) Global Settings shows the seven categories as cards four a
row, each picture over its name, Unbound in the seventh (the third of the second row); with the six stock categories
alone it keeps its three wide cards a row. Look A tells the two apart by the grid map's 7th byte (6: the 4 x 2 grid
below). The joystick moves on that grid with or without Look A.

## How a setting is stored and shown

- **Storage.** Thirteen spare main-store IDs (58, 59, 62, 63, 120, 121, 123..125 and 129..132) are *pack words*:
  bit 31 is 0, bits 30..27 are `0b1010` (the
  magic), and bits 26..0 hold the settings' fields. A field holds `(value - min) XOR (default - min)`, so a word with
  every field 0 is every setting at its default (`settings.PACK_WORD`, 0x50000000). A word without the magic reads as
  all defaults, and a field above its max reads as its default.
- **Virtual IDs (vids).** Each setting is shown, turned and labelled under an ID no stock record uses. The stock
  settings code accepts any ID; the module hooks its six per-ID functions (value, limits, class, label, step, reset) so
  that a vid reads and writes its field of the pack word through the stock setter. Global Settings pages hold vids in
  their slots as they hold stock IDs. Vids are taken from 0xCC..0xF9 first (they fit an M4 `movs` / `cmp`), then
  0x89..0x95, 0xA5..0xBD and 0x17F..0x7FFF.
- **Markers.** ID 57 holds `0x5E7 << 20`: an older build stored settings as plain values and set a bit in it for each ID
  it used (`settings.POOL`). ID 60 holds `0x5E8 << 19` plus a bit for each feature group a build has set up (`GROUPS`).
  An install copies an older build's plain values only into a pack word the file holds without the magic: a word
  with the magic was written by a build with the packs (at an install or by the knob) and is kept as it is.

### The registry

`settings.REGISTRY` fixes every setting's storage, vid and place for good. It is append-only: a line never changes once
a build has used it, and a removed setting's line stays, so its bits and vid are never reused. Every build (any mix)
stores a setting in the same bits, shows it under the same vid, on the same page and in the same slot.

| Key | Vid | Word | Lsb | Width | Shown | Stored at before the packs |
|---|---|---|---|---|---|---|
| `dsp_meter.blocks` | 0xCC | 58 | 0 | 1 | Unbound: DSP Meter, slot 1 | 74 |
| `dsp_meter.paths` | 0xCD | 58 | 1 | 2 | Unbound: DSP Meter, slot 2 | 122 |
| `ir_filter.enabled` | 0xCE | 58 | 3 | 1 | Unbound: IR/NAM Filter (IR Filter with the NAM store), slot 1 | 61 |
| `look_a.model_list_view` | 0xCF | 58 | 4 | 1 | Unbound: Look A, slot 1 | 118 |
| `look_a.name_entry` | 0xD0 | 58 | 5 | 1 | Unbound: Look A, slot 2 | 119 |
| `metronome.on` | 0xD1 | 58 | 6 | 2 | Unbound: Metronome, page 1, slot 1 | - |
| `metronome.switch` | 0xD2 | 58 | 8 | 4 | Unbound: Metronome, page 1, slot 2 | - |
| `metronome.hold_time` | 0xD3 | 58 | 12 | 3 | Unbound: Metronome, page 1, slot 3 | - |
| `metronome.sound` | 0xD4 | 58 | 15 | 4 | Unbound: Metronome, page 1, slot 4 | - |
| `metronome.level` | 0xD5 | 58 | 19 | 3 | Unbound: Metronome, page 1, slot 5 | - |
| `metronome.beats` | 0xD6 | 58 | 22 | 4 | Unbound: Metronome, page 1, slot 6 | - |
| `metronome.accent` | 0xD7 | 58 | 26 | 1 | Unbound: Metronome, page 2, slot 1 | - |
| `metronome.tap_light` | 0xD8 | 59 | 0 | 4 | Unbound: Metronome, page 2, slot 2 | - |
| `metronome.tuner` | 0xD9 | 59 | 4 | 1 | Unbound: Metronome, page 2, slot 3 | - |
| `metronome.click_to` | 0xDA | 59 | 5 | 2 | Unbound: Metronome, page 2, slot 4 | - |
| `metronome.dest_saved` | 0xDB | 59 | 7 | 4 | hidden: on no page (the metronome's own record of USB In 1/2 Destination) | - |
| `browse.presets` | 0xDD | 59 | 12 | 4 | Unbound: Browsing, slot 1 | - |
| `browse.blocks` | 0xDE | 59 | 16 | 4 | Unbound: Browsing, slot 2 | - |
| `browse.chain` | 0xDF | 59 | 20 | 4 | Unbound: Browsing, slot 3 | - |
| `browse.back` | 0xE0 | 59 | 24 | 3 | Unbound: Browsing, slot 4 | - |
| `version_knob.lock` | 0xDC | 59 | 11 | 1 | Unbound: NAM Knobs, slot 1 | - |
| `version_knob.version_lock` | 0xE1 | 62 | 0 | 1 | Unbound: NAM Knobs, slot 2 | - |
| `interface.look` | 0xE4 | 62 | 8 | 2 | Unbound: Interface (restart to apply), slot 1 | - |
| `interface.asked` | 0xE5 | 62 | 10 | 1 | hidden: on no page (a look has been chosen) | - |
| `pictures.blocks` | 0xE6 | 62 | 11 | 1 | Unbound: Pictures, slot 1 | - |
| `pictures.focus_view` | 0xE7 | 62 | 12 | 1 | Unbound: Pictures, slot 2 | - |
| `names.models` | 0xE8 | 62 | 13 | 1 | Unbound: Model Names, slot 1 | - |
| `powercab_vol.cab1` | 0xE9 | 62 | 14 | 2 | Unbound: Powercab, slot 1 | - |
| `powercab_vol.cab2` | 0xEA | 62 | 16 | 2 | Unbound: Powercab, slot 2 | - |
| `powercab_vol.max` | 0xEB | 62 | 18 | 4 | Unbound: Powercab, slot 3 | - |
| `metronome.start_open` | 0xEC | 62 | 22 | 1 | Unbound: Metronome, page 2, slot 5 | - |
| `metronome.per_preset` | 0xED | 62 | 23 | 2 | Unbound: Metronome, page 2, slot 6 | - |
| `version_knob.auto_max` | 0xEF | 62 | 25 | 2 | Unbound: NAM Knobs, slot 3 | - |
| `version_knob.list_max` | 0xF0 | 63 | 0 | 3 | Unbound: NAM Knobs, slot 4 | - |
| `version_knob.place` | 0xF1 | 63 | 3 | 1 | Unbound: NAM Knobs, slot 5 | - |
| `version_knob.types` | 0xF2 | 63 | 4 | 1 | Unbound: NAM Knobs, slot 6 | - |

Word 62's bits 1..7 and vids 0xE2 and 0xE3 stay free (`settings.KEPT_VIDS`): a unit may hold a trial build's values there.
Vid 0xEE is no setting: it is the editor's number for the current preset's own beats and accent (Per Preset, below).

**NAM Knobs' two "Largest" settings.** Versions from largest to smallest: A2 Full, A2 Lite, Lite 16, Lite 14.
**Auto NAM / Largest** (default A2 Lite) is the largest version of a capture that Auto loads by itself. It limits only
Auto: a version chosen on the Version knob is not limited, and Pedals always count. The Version knob's first position,
left of A2 Full, puts a block on Auto ("Auto: A2 Lite"); any other position takes it off. Where the block keeps its version
the Floor tells a program on USB with its notice of a footswitch's look (kind 37, footswitch 0), nothing on the Floor itself. **NAM List / Largest** (default Same
as Auto) is the largest version whose captures the NAM list shows. The list never shows less than Auto can use. A capture
whose only versions are larger than Auto's largest is added fixed on that version.

**Version Knob / Place** (Second Page or Double Press, default Second Page) is where a NAM block's Version knob is. Second
Page: knob 3 of the block's second page. Double Press: the second page has no Version knob, and two short presses of the
Model knob on the first page make it the Version knob there, the next two the Model knob again. The knob's name is then
"Model/Version" with the current one bold and the other grey, and the padlock beside it is the current one's. A second press
counts when it goes down within 0.3 s of the first one's release; otherwise the first is a single press and changes the lock
of what the knob shows. A turn of 4 counts (one number, one version) in that time ends the wait: the press takes effect,
then the whole turn. Fewer are a finger's slip. Holding the knob is the Controller Assign as ever. Which knob it is lives in
RAM only: the Model knob at every block selection, preset load and return to the home screen. With Second Page a short press
acts at once.

**Version Knob / Types** (default In Capture). In Capture: the Version knob stops only on versions that every number the block can
have (its snapshots', its controller's ends) has. All: it stops on every NAM type the DSP has room for. The number stays, and
the block is silent where the capture has not that type. Auto never takes a missing type. Back to In Capture: a block on a
missing type stays as it is until a knob is turned.

Storage is taken in a fixed order: the pack words 58, 59, 62, 63, 120, 121, 123, 124, 125, 129, 130, 131 and 132 (351
bits), then the IDs settings were stored at before the packs (61, 74, 122, 118, 119). Every build with the module gives
all thirteen words their limits, carries them over an install and repaints their vids, whether or not it has a setting
in them, so going back to an earlier build with the packs keeps what a later one stored. A new setting therefore needs
no change to `m4/settings.s`: a registry line and a declaration are enough.
`next_place` and `check_registry` stop the build before the last five, which the module does not carry: using them is the
owner's decision. A freed ID is never used again as a plain setting. HX Edit's backup leaves out 118..125 and 132
(GLOBAL_SETTINGS.md), so a setting in one of those words would not be in a backup. Words 58 and 59 come back whole from a
backup (checked on a Floor); 62, 63, 130 and 131 are in it, their restore with a value not checked. No setting may use 129
(`settings.NO_SETTINGS_IN`): it is in the backup, but HX Edit's restore leaves 1 there. That leaves 323 bits.

Pages: the Unbound pages come in the groups' fixed order (`GROUPS`; `PAGE_AFTER`: Look A's behind the interface's), each setting in its fixed slot. A build without a
feature leaves its page out (no blank page) and leaves its bits alone.

## Adding a setting to a feature

1. **Add a registry line** in `settings.REGISTRY`, at the end. `settings.next_place(width)` gives the word, lsb and vid
   to use (width: the bits for max - min, `settings.bits(max - min)`):

   ```python
   Place("my_feature.mode", "my_feature", 63, 5, 2, 0xF3, 0),  # word, lsb, width, vid, slot on its page
   ```

   A new feature also gets a name in `GROUPS` (appended) and its module in `GROUP_MODULES`. That module is imported by
   every build, with or without the feature (the registry's check reads its declarations), so a feature whose code needs
   more than plain Python declares its settings in a small module of its own (`metro_settings.py`, `look_settings.py`).
   `stage_main.py` imports it too (the build takes the features it has imported), and the web builder's `SOURCES`
   list it.

2. **Declare it** in the feature's module, next to its `ENABLED` flag:

   ```python
   SETTINGS = (settings.Setting("dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1),)
   SETTINGS_TITLE = "DSP Meter"            # its page: "Unbound: DSP Meter"
   ```

   | Field | Meaning |
   |---|---|
   | `key` | its registry line's key |
   | `label` | the two lines above the knob: `(section, name)`, each 1 to 12 printable characters |
   | `choices` | 2 to 16 value strings of up to 15 characters; the value is the choice's index |
   | `lo`, `hi` | instead of `choices`: a whole number `lo..hi` (0 to 9999), shown as digits |
   | `default` | the value on a fresh unit and after "Restore Global Settings" |
   | `category` | `"Unbound"` (the default), or a stock one, whose slot the registry gives as (category, address) |
   | `hidden` | `True`: stored, checked and carried like any setting, but on no page (its registry line's slot is `None`): a feature's own record. Default `False` |

The build finds every feature module that declares `SETTINGS` and uses the enabled ones. `collect` refuses a
declaration that breaks a rule (no registry line, a field too narrow for the range, a label or choice too long, a
default out of range, a key declared twice), so a mistake fails the build.

## Reading a setting from M4 code

- **Lock-free (any code):** load the pack word and decode the field. The feature's `build()` writes the word's value
  address (`settings.RECORDS + 0x28 * word + 0xc`) and the field's lsb, mask, default - min, min, max and default into
  the module (`ir_filter.switch_words` does this; `look_panel.c` has its two bits as constants, checked against the
  registry by `look_panel.py`):

  ```
  w = *word_addr
  value = (w >> 27) == 0xA ? min + (((w >> lsb) & mask) ^ (default - min)) : default
  if value > max: value = default
  ```

- **Through the stock call:** `GET_VALUE` (0x28150828) with the vid: `GET_VALUE(vid, out)`, the value at `out + 4`.
  It takes the settings store's mutex: use it only where that can't cause trouble, for example paint code (the DSP
  meter's paint reads its two settings this way).
- A change on the unit takes effect at the next read; nothing has to be notified. What is only read when something is
  painted needs a paint: the setter posts the word's ID as a setting notice (class 9, kind 0x19, the ID at +8), and the home
  view's handler (`0x280d6064`) answers it at `0x280d634a` for the stock IDs 0xcb, 0x49 and 0x80. The DSP meter's build
  adds its word: the branch for any other ID, at `0x280d6362`, goes to `tr_notice` (`m4/title_row.s`), which sends that word
  to the handler's request for a paint of the view, `0x2808a060(1, 0)`.

**Writing a setting from M4 code** (the metronome's mode does): read the word, change the field's bits, and give the word
to the stock setter (0x28150914 with r0 = 0x28125f98(), the word's ID, `{2, word}`, 1), which posts the ID so an open page
repaints. The setter locks its own store only: a knob turn, or a write from the editor, on the same word from another
task can fall between the read and the store. So read the word back and write again if the field is not in it, and put
fields that change together in one write. Don't hold the settings mutex around the setter: it posts the change after
releasing it, under another lock. `m4/metro_core.c`'s `save` is the example; what must not be lost (the saved
Destination) is compared again on every tick while the metronome is installed.

## What a user gets

| Event | Feature settings | Stock Global Settings |
|---|---|---|
| Restart or power cycle | kept | kept |
| Installing a build with the settings module | **kept**, whichever features it has (a feature it lacks keeps its bits for a later build) | reset (stock) |
| Installing a build without any feature settings | reset | reset |
| Installing a build that stored the settings as plain IDs (before the packs) | its defaults | reset |
| Installing a build with the packs after such a build | **copied** once from the plain IDs (a value in range, of a feature that build had) | reset |
| Global Settings > "Restore Global Settings" | default | default |
| Footswitch "reset Global Settings" at power-on | **kept** (the firmware can't tell it from an install) | reset |
| Other power-on factory resets | default | reset |
| HX Edit restoring a Global Settings backup | the backup's pack words; a backup from stock or from an older build (58 = 1023, 59 = 0, as stock keeps them) reads as the defaults, and the next install copies its plain values unless a knob has changed a setting in that word since | the backup's |

How the "kept" rows work: every firmware install ends in a boot that deletes the Global Settings file before the settings
are loaded. The module reads the file first (`fs_keep`): it carries a pack word with the magic as it is (else starts it
at the defaults), copies an older build's plain values into a word that had no magic (each value in range, of an ID
that build declared), and records the groups in marker 60. Once the boot has finished setting up the settings, it marks them to be saved, so the file holds the values again
before the next power-off or install.

A backup made on this build and restored on an older one is harmless: the older build never reads 58..60; 61 gets the
value this build left there (the stock default 0: the filter Off, as a stock backup gives), and 74, 118, 119 and 122
(not in a backup) stay as they were; its marker 57 without IDs makes its next install start at its defaults.

## HX Edit Unbound

**The settings table.** In a build with the settings module, the editor's identify query (command 0x4f,
`unbound_info.py`) ends with a key `"set"`: the module's table (below) as a bin 16 (nil should the module not be found).
A build without the module has no `"set"` key: its info module is the one it has always had. The info module finds it on the
unit: the trampoline at 0x2814ea2c jumps to `fs_limits`, which the module's 12-byte descriptor precedes ("SETS", the
blob's offset in the module, its length). `settings.read_blob` reads it the way the editor does.

The table, little-endian:

- head, 16 bytes: u8 format (1), u8 entries, u8 entries the hooks look up (the first ones; the others only carry an
  older build's value at an install and have no strings), u8 Unbound pages, u32 the groups this build has (bit i:
  `GROUPS[i]`), u32 the table's own address on the unit (the title pointers are absolute), u16 the strings' offset,
  u16 the pages' offset;
- an entry, 16 bytes: u16 vid, u8 word ID, u8 lsb, u8 width, u8 flags (bit 0 a number, not choices; bits 1..5 the older
  ID's bit in marker 57; bit 6 copy that ID whatever marker 57 says; bit 7 shown on a page in this build), u16 its
  strings' offset from the strings (0xffff: none), u16 min, u16 max, u16 default, u8 the ID it was stored at before the
  packs (0: none), u8 its group;
- the strings: per entry the label `"Section\nName"` and, for choices, each choice, NUL-ended;
- the pages (4-byte aligned): 6 u16 vids a page (0x17e an empty slot), then a u32 title pointer a page, then the titles.

**Changing a setting from the editor** is a read-modify-write of its field: read the word with command 24, start from
0x50000000 if it has no magic, put `(value - min) XOR (default - min)` in the field, and write the word with command 25.
The stock setter posts the word's ID, and the module repaints every slot showing one of its vids. A write to a vid does
nothing (it has no record). A malformed word or field reads as defaults on the unit, and the next knob turn rewrites
the word whole.

The two writes are not atomic: a knob turn on the unit between the editor's read and write, on another field of the
same word, is lost (that field returns to its earlier value; nothing reads as garbage). The editor keeps the window
small by reading right before each write, and reads back after it.

## Limits

- **Bits:** 324 (above). A field takes `bits(max - min)` bits.
- **Vids:** about 32,000.
- **Pages:** 6 settings a page; a feature with more gets more pages under the same title.
- **Code room:** the module is about 2.5 KB plus its table (16 + 16 a setting, the strings, 16 + the title a page). It
  goes in the segment-0 cave, or after segment 1 when the cave is full (as the other modules do). Segment 1's tail is
  shared with Look A, whose parts go at 0x1008cd00..0x10091000 after the build (`stage_look.py`): when the module would
  run past 0x1008cd00 it goes to the 4 KB above Look A's parts (0x10091000..0x10092000, which Look A leaves free) and
  the bytes between stay zero (`stage_main.LOOK_A`, `RESERVE`). The editor info module does the same when it does not
  fit below Look A's place. With NAM Full or the NAM capture store (a builder mix with C or F) the module goes in the
  tables' hole instead (`stage_full.settings_place` with NAM Full, `stage_store.settings_room` with the store alone):
  its room is reserved from the hole's top, right below the editor info module's room.
  With the metronome (every `--mix` build; here without the store or NAM Full) a module the cave has no room for goes in the tables' hole, right
  behind the metronome's, and never after segment 1.
  The Powercab volume module (`powercab_vol.py`, in every `--mix` build) sits right behind the settings module, in the
  same room; in a store-off build without the metronome (`METRONOME=0`) that room is the hole's start when the cave is full.
- **Next setting:** words 58, 59 and 62 are full; 63 comes next, from bit 5, with vid 0xF3 (`next_place` gives the place). Word
  62's bits 1..7 stay free.

## Worked example: the DSP meter (`NAM_DSP_METER=1`)

```python
SETTINGS = (settings.Setting("dsp_meter.blocks", ("DSP Meter", "Blocks"), ("On", "Off"), default=1),
            settings.Setting("dsp_meter.paths", ("DSP Meter", "Paths"), ("Off", "Meters", "Numbers"), default=1))
SETTINGS_TITLE = "DSP Meter"
```

On the unit: Global Settings > Unbound > "Unbound: DSP Meter", Blocks and Paths on the first two knobs. The meter's
paint reads them with `GET_VALUE(0xCC)` and `GET_VALUE(0xCD)`.

## Worked example: the IR/NAM filter's switch (`NAM_IR_FILTER=1`)

```python
STORE = os.environ.get("NAM_STORE_LITE") == "1"
SETTINGS = (settings.Setting("ir_filter.enabled", ("IR" if STORE else "IR/NAM", "Slot Filter"), ("Off", "On"), default=1),)
SETTINGS_TITLE = "IR Filter" if STORE else "IR/NAM Filter"
```

`ir_filter.build()` writes word 58's address and the field into the module, and `ir_filter.s` decodes it without a lock
in two places: after the knob's stock step, Off (0) returns the step untouched; after a model assignment, Off skips the
settle. In a build with the NAM store (`m4/ir_filter_lite.bin`) only an IR block's step asks it: the NAM blocks' Model always
skips the numbers without the block's own version. The class table keeps updating either way, so turning the switch back On needs no reload.

## Worked example: the metronome

Every `--mix` and web build has it (`METRONOME=1` in their environment; `METRONOME=0` with `--mix` leaves it out, to
compare builds). Its code is compiled ahead of time: after changing one of its sources or settings, or the registry's
fields they use, run `floor/metro_prebuilt.py --prebuild`
(needs `ziglang` 0.17.1, the version `m4/metronome.json` records: another one gives other bytes).

`metro_settings.py` declares thirteen settings, twelve on two "Unbound: Metronome" pages and one hidden. `metronome.py` gives
`m4/metro_core.c` each one's word, lsb, mask, highest value and default from the registry; its 10 ms tick loads the word
and decodes the field without a lock, and applies a value that changed. While Metronome is Off the tick loads word 58
and the handlers of the editor's commands 0x18 and 0x19 (Per Preset, below), nothing else. Values changed in metronome mode are written as above. A "Restore Global Settings", or a backup
whose words have no magic, puts Metronome at its default, Off, at the next tick. A backup made while the click ran holds
the click's output as USB In 1/2 Destination and the original in `metronome.dest_saved`: the tick puts the original back
(while Metronome is Off: when it is turned on, or at the next power-on).

**Footswitch's values.** The field's 4 bits hold `value XOR 4` in every build, and a value's switch never moves
(`metro_settings.SWITCH_KS`):

| Bits | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 12 | 13 | 14 | others |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Value | 4 | 5 | 6 | 7 | 0 | 1 | 2 | 3 | 8 | 9 | 10 | - |
| Switch | Default (FS11) | FS7 | FS8 | FS9 | FS1 | FS2 | FS3 | FS4 | FS10 | FS11 | FS5 | the default |

FS11 is there twice: bits 0 are a setting nobody has changed, 13 is FS11 picked by hand. In builds whose default was FS5,
bits 0 were FS5 as well, picked or not. So somebody who picked FS5 there has FS11 now, and picks FS5 again (the last
choice); every other pick stays. Such an older build reads bits 14 as FS5 too. A settings file that HX Edit Unbound
saved from one of them holds FS5 as value 4, which is the default (FS11) here.

**Start Click** (When Opened, Off unless set) starts the click as the mode opens, by the tick or by a late release. One
that runs already goes on without a restart, and leaving the mode does not stop it. It is read at the opening only. With
Sound = Off the click runs silently and TAP flashes, as after START.

**Per Preset** (Beats/Accent, Off unless set) lets each preset keep its own beats and accent. Sound, Level and the rest
stay the same for all presets.

- **Changes in metronome mode** go into the preset. It is marked edited, and Save keeps them. Nothing is saved by itself.
- **Beats and Accent on the settings page** stay the values for every preset without its own. Changing them there never
  changes a preset.
- **Another preset while the click runs:** its beats and accent are taken once it has loaded, without a restart. Snapshots
  do not hold them.
- **Off** (Per Preset, or the whole metronome): a preset's own values are not used, but they stay in it, through a save too.
- **Taking them out again:** no key on the unit does it; HX Edit Unbound can (the editor's number, below).
- **What loses them:** leaving the preset without Save, clearing it or saving another over it, a save by a firmware that
  does not know them, and files or copies made by an editor that does not.

**Where they are kept** (`m4/metro_preset.c`): in the preset itself, as one more section at its end. Stock reads a preset by
its table of sections and passes over this one. 26 bytes: the key 13, `0xB8`, then

| Byte | Meaning |
|---|---|
| 0..3 | `HXUM` |
| 4 | version, 1 |
| 5 | which values are set: bit 0 beats and accent; bit 1 the Auto marks; bits 2 and 3 kept free for other values. 0: none, said on purpose |
| 6 | beats - 2 (0..10) |
| 7 | accent, 0 or 1 |
| 8..19 | the Auto marks, with bit 1 only |
| 20..22 | free for other values; kept as they are |
| 23 | the low byte of the sum of bytes 0..22 |

- **The Auto marks** say which NAM blocks choose their capture's version themselves. Three bits for each of the preset's
  32 block places, the lowest first (block number b, 0..39: place 8 x (b / 10) + b % 10 - 1; a b % 10 of 0 or 9 is no
  block place): 0 none, 1..5 a mark made while the block was A2 Lite, Lite 16, Lite 14, Full or Pedal (preset ids 380,
  516, 572, 383, 768). A mark counts only while the block in that place is still that version. Six and seven count as
  none. A firmware that knows only the metronome's values keeps the marks through a load, a change and a save.
- **The preset's table** keeps its 12 words. The last two are where section 12 begins, or the preset's end
  without one: then they move behind the section. The count in front of the sections is one higher.
- **From a slot:** no valid section means no values of its own. **A whole preset from the computer:** without a section the
  values in the edit buffer stay, so an editor that does not know them cannot take them away by changing a block; a section
  with byte 5 = 0 does.
- **A newer version** has the same length, mark and sum. It is kept and saved unchanged and not used; changes in the mode
  go to the settings then. Anything else in its place is as no section, and the next save leaves it out.
- **A preset never passes 20,480 bytes,** the size of stock's buffers: without room for the section it is saved without.
- **The hooks** are six places of stock's code (`metronome.PRESET_SITES`), written by the build, which refuses a place that
  does not hold stock's bytes. They work from the first instruction on: stock loads the current preset at power-on before
  any of our start code runs, and may save it again at once. A preset without values is saved to the byte as stock saves it.

**The editor's number, 238 (0xEE):** command 0x18 reads this preset's values and 0x19 writes them, in the edit buffer only.
Bits 0..7 are the value: 0 none, else 1 + 2 x (beats - 2) + accent (1..22); 255: a newer version's, read only. Bits 8..15
are the load count: one more (255 goes to 0) with every preset that comes into the edit buffer, from a slot or from the
computer. A write must have the count of the read it is based on, so one meant for the preset before cannot change this
one. A change marks the preset edited. Error -3, and nothing changed: another count or value, or a preset is loading. It is no setting: not in the settings' table, not in the
commands 0x55 / 0x56 and not in a backup. A build that has it lists `metronome.per_preset` in the settings' table of its
0x4f answer.

Checked in the emulator with stock's own save, load, receive and send code and every factory preset (stock's packers of
the single sections replaced by the presets' own bytes). On a Floor with a firmware that does not know the section, presets with it loaded, saved, moved between slots and came through a restart.

## Worked example: Browsing

`browse_settings.py` declares four settings on one "Unbound: Browsing" page: Presets / Load, Blocks / Load and
Chain / Select (Default, Click, or a delay of 0.5, 1, 1.5, 2, 3 or 5 s; Default unless changed) and Highlight / Goes Back
(Never, 3, 5, 10 or 20 s; default Never). Its `DELAYS_MS` and `BACK_MS` give each value's time in milliseconds.

Every `--mix` and web build has the page and the module behind it (`BROWSE=1` in their environment; `BROWSE=0` with
`--mix` leaves them out, to compare builds). The module and Look A's screen module with the waiting card are compiled
ahead of time: after changing one of their sources (`m4/browse*`, `m4/look_panel.c`, `look_panel.py`), these settings or
the registry's fields they use, run `floor/browse_prebuilt.py --prebuild` (needs `ziglang` 0.17.1). Tested on a
Floor with Look A; with the original screens in the emulator only.

## Worked example: the interface

`interface_settings.py` declares one setting on a page after Browsing's, "Unbound: Interface (restart to apply)": Interface / Look, Default (the stock
firmware's screens) or Look A (its default value), and a hidden one, `interface.asked`: whether a look has been chosen. The page is in every build with Look A (`L` in `METRO_MIX`) and in a
build without `--mix` that has the DSP meter, which `stage_look.py` may follow. Look A added with `stage_look.py` to a
`--mix` build without `L` has no page and is always on.

Look A's boot code (`m4/look_boot.c`) reads the field once, when the home screen has been up for three seconds, so a change
applies after a restart. With Default it switches nothing on: it gives the system's delay its stock branch back and sets
its status to 5. A word without the magic, or a value it does not know, is Look A.

**Look A's own settings** (`look_settings.py`) are on the page behind it, "Unbound: Look A": Model List / View (List or Grid)
and Name Entry / Keyboard (Wheel or QWERTY). The page is in the same builds, also while the interface is Default, where they
do nothing. Every build with the module knows their vids (`ALWAYS`), so a build without the page keeps their values.

**The first-time question** (`m4/look_ask.h`, a part of the boot code). While `interface.asked` is 0, the boot code asks on
the home screen, after the same three seconds: "Choose your screens", Default with knob 1, Look A with knob 6. Status 6.

- The answer is the release of one of the two knobs. It is stored in word 62 through the stock setter, and the look starts
  at once.
- The answer also sets what comes with the look. Default: Block Pictures, Focus View, DSP Meter Blocks and DSP Meter Paths
  Off. Look A: those of the four that are Off go On (the paths to Numbers; Meters stays). The meter's word 58 is written first
  and only when it changes, word 62 with the pictures' bits and `interface.asked` last, so without power in between the
  question comes again. Nothing else changes the four together: Look on its page, or from the editor, changes the look alone.
- The stock writes its settings file when its own counter comes round, at most 300 ticks
  (a few seconds) after a change: a power-off before that asks again.
- Only the presses of knobs 1 and 6 are held back from the stock, with their releases, and only while the box is on the
  screen. Every other key, knob, foot switch, pedal and message goes where it always goes. Remote keys answer it too.
- The box is on the plain home screen only. In the tuner, the Menu, the preset list, Focus View (Home), the Action menu, on
  the tempo's knobs and under the stock's "are you sure" it is away, and it comes back with the home screen. A preset
  loaded under it is drawn round it.
- Setting Look to Default by hand (on its page or from the editor), or writing `interface.asked`, ends it and counts as the
  choice. Setting it to Look A by hand while nothing has been chosen changes no bit, so it can't be seen: write
  `interface.asked` with it.
- Without what it needs (its font, the hooks' places as the build made them, a free word at 0x2808bdc4) there is no
  question, nothing is stored, and Look A starts, or refuses to, as ever.
- Restore Global Settings brings it back at the next start; an install keeps the answer.

While it asks, the home view's paint pointer and the event post's first instruction are its own: the instruction loads its
target from 0x2808bdc4 in place of the word behind it, which stays the metronome's to change. Both go back before a look
starts. The pixels under the box are kept at 0x299c0000 (256 KB), behind the longest background Focus View reads.

## Worked example: the pictures

`pictures_settings.py` declares the settings of the last page, "Unbound: Pictures", in every build with the picture store
(`NAM_EMMC_ART=1`), with and without Look A.

**Focus View** (`pictures.focus_view`, On unless set to Off). At Off, Home on the home screen does what the stock has it do
and never opens Focus View, in both looks; Focus View that is open closes. `fe_focus` (`m4/focus_emmc.s`) reads the word at each
paint of the home view: it notes Off in bit 2 of the meter module's settings bytes (+3), which `dm_event` reads as Home is
pressed, and clears the switch (+2) before the paint draws.

**Block Pictures** (`pictures.blocks`, On unless set to Off). At Off no block shows a picture of the store on the signal
chain, in Look A's lists and in its title: a stock block has its stock icon, with the frame and colours of a block that the
store has no picture for, and a NAM block, or a capture in a list, its NAM type's own drawing, also where the capture has a picture. The selected block has
the same ring in its category's colour as with a picture. A card of Look A's model list (Grid) has its category's stock icon
in the picture's place, a favorite the one of its own category: number from the stock's table by category (0x280f827c copies
its 0x2c-byte entry: +0x24 the icon, +0x28 the grey one of a model that cannot be offered). Focus View is not affected.

The code that draws reads the pack word itself, at each paint, so a change needs no restart: `m4/focus_emmc.s` (the
chain), `m4/title_row.s` (the NAM types' drawings), `m4/amp_list.s` and `m4/look_panel.c` (Look A's lists and title).
`m4/look_header.c` does not read it: it rings the selected block with or without a picture. A frame that showed a
picture is painted again the way it is for a capture without one (`fe_gone`). The word's notice has the
home view drawn anew, with every item (`title_row.s` `tr_notice`: the stock's own answer to setting 0x80, 0x280d6366), and the
layer below it, so a change of either setting from the editor shows at once. The store's copy in RAM stays as it is: the
editor's live look compares it with the card.

## Tests

- `floor/test_settings.py`: the declarations, the rules, the registry (fixed places, append only, `next_place`), the
  automatic collection, Unbound pages, the padlock's pixels, page placement, and this file's registry table.
- `floor/test_settings_m4.py` and `floor/test_settings_tab.py` (unicorn): the module's hooks against the registers and
  stack the stock code has at each site.
- `tests/test_floor_settings_packs.py` (with `HX_FLOOR_HXF` = the stock Floor 3.80.0 file): two built images (meter and
  filter; the filter alone) run in unicorn with the stock settings code around the hooks: defaults at boot, the knob
  (step, press, text, label), bad words, repaint, the install matrix (twice, from an older build, a bad word), switching
  builds both ways, the same place in every build, HX Edit's write on a vid and on a word, Restore, and the editor's
  table. With `HX_FLOOR_OLD` (a checkout of the code before the packs: commit a30b12d) an older build's image too: installing it over
  this one, this build's backup restored on it, and its backup restored on this one.
- `tests/test_floor_settings_browse.py`: Browsing's places and declarations, its page by switch beside the
  metronome's, and (with `HX_FLOOR_HXF`) built images in unicorn: the page in every build but `BROWSE=0`'s, the
  knobs, and values kept between builds with and without the feature.
- `tests/test_floor_settings.py`: the plain build is still its reference MD5; with the DSP meter, the Global Settings
  grid and the Unbound page in unicorn.
- `floor/test_look_panel.py BUILT.hxf`, `test_look_boot.py BASE.hxf BUILT.hxf`, `test_look_panel_live.py BUILT.hxf` (a
  Look A build): Look A's switches by their vids and their bits of word 58; `test_look_boot.py` also the interface setting.
- `floor/test_look_ask.py`: the first-time question on whole screens: the box, both answers, the keys, every other screen.
- `floor/test_home_focus.py`: Home with Focus View's setting at Off, and Off while Focus View is open.
- `floor/test_pictures_setting.py`: Block Pictures on whole screens, with Look A, at Default and without Look A: Off is the
  picture of a store that holds none, a change leaves nothing behind, the selected block's ring and the cards' icons.
- `tests/test_floor_model_names.py`: Model Names ([NAMES_TOGGLE.md](NAMES_TOGGLE.md)): its page by mix, both sets of names in built images.
- `tests/test_floor_settings_interface.py`: the "Unbound: Interface (restart to apply)" page by mix, and (with `HX_FLOOR_HXF`) in built images.

## How it hooks the firmware (3.80.0)

| Site | Hook | What it does |
|---|---|---|
| `0x2814ea2c` limits function | `fs_limits` | the markers (57, 60) and the pack words (their defaults, or the carried values on the boot after an install). The module's descriptor for the editor sits right before it |
| `0x28150828`, `0x28150be8`, `0x28150bac`, `0x28094020`, `0x28150cb0`, `0x28150930` (value, limits, class, long label, step, reset) | `fs_gv`, `fs_lg`, `fs_cls`, `fs_lab`, `fs_step`, `fs_reset` | a vid: its field of the pack word, its range and default, its label; the step and reset write the whole word through the stock setter (which posts the word's ID). Other IDs go to the stock code |
| `0x280fa758` Global Settings reset | `fs_keep` | on an install's boot (state 0x100), reads the settings file first: carries the pack words, copies an older build's plain values once |
| `0x281514a4` end of the settings' boot init | `fs_saved` | after the stock clear of the store's state: marks it for saving when a value was carried over |
| `0x280941c0` value text | `fs_text` | a vid's choice or number; other IDs go to the stock code. The trampoline is `ldr.w pc, [pc, #-0]`, the form Look A's boot code checks for before it takes over the target word: its own text for its two vids runs first, then `fs_text` |
| `0x280c3f2c`, `0x280c4420`, `0x280c4128`, `0x280c41f0` (category grid) | `fs_hilite`, `fs_init7`, `fs_paint7`, `fs_show7` | the Unbound icon and label: highlight, create, paint, and on show place (column 2's x and row 1's y, as the menu's own widgets there are placed: the stock grid's cell or Look A's card) and invalidate (outside the stock widget block) |
| `0x280c2d54`, `0x280c3b1c`, `0x280c3740`, `0x280c3200` | `fs_slot`, `fs_turn`, `fs_press`, `fs_repaint` | category 6: its page table for slots, knobs, knob press and repaint; 0..5 go to the stock cases. A posted 58 or 59 repaints the slots of its vids in any category |
| `0x280c2f54` knob panel title | `fs_title` | "Unbound: <feature>" per page |
| grid code `0x280c3ee0..0x280c4450`, positions `0x28083618..`, the page count / title / icon literals | in place | the 4 x 2 grid, "no cell" = 0xff, 7-entry arrays in the module. The map at `0x280c4450` gets 6 in its 7th byte (padding in the stock), which Look A reads to draw four cards a row; Look A puts the six stock widgets back at the positions here when Global Settings hides |
| pictures 690 / 691 / 435 (the stock Info set, unused) | in place | the padlock, drawn by `settings.padlock` (the same bytes on every platform) |
