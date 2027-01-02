# NAM A2 Lite on the Line 6 Helix Floor: build, install, details

A port of [hx-stomp-nam-lite](https://github.com/nocaseguy/hx-stomp-nam-lite) (NAM A2 Lite on the
HX Stomp) to the **Helix Floor, firmware 3.80.0**. You build a modified firmware file from Line 6's
own stock 3.80.0 file on your PC. No firmware is distributed here, and **a built file must never be
shared**. Overview, status and findings: the [repository README](../README.md).

> **Experimental, one unit tested.** Rehearse the recovery (below) before you rely on it.

For desktop editing, use the maintained [Floor editor setup and pairing guide](../EDITOR.md).
The stock HX Edit prerequisite and the modified Floor editor are separate installations;
installing the editor does not flash the Floor. Source integration and later offline fixes
are recorded in [the November 12 review](../REVIEW-2026-11-12.md).

## What is different from the HX Stomp build

- **Up to two NAM A2 Lite blocks per DSP** (four per preset: Path 1 runs on one DSP, Path 2 on the
  other), under Amp > NAM. Same knobs as upstream at `2e80164`; with the NAM store (in the builder's build unless its box is ticked) they
  play the captures from the Floor's NAM store instead of User IR slots ([Captures](#captures)).
- **Memory:** the Floor's DSP has far less free on-chip memory than the Stomp's. Each DSP's third
  "big" block slot (the room for a Cab Dual next to two amps) is cut to a normal slot, so a path
  holds **at most two amp-type blocks** (amps, preamps, amp+cab; or one amp and a Cab Dual).
  All 16 block positions per path stay. The kernel streams each layer's weights and the long
  delay lines from SDRAM through external-port DMA channel 0's job queue.
- **Interrupts:** the kernel never touches the interrupt mask. On both units the stock DSP program
  routes programmable interrupt P9I to link port 1 (the Floor's DSP-to-DSP link) and gives neither
  external-port DMA channel an interrupt, so channel 0 can be used whenever it is idle. (Earlier
  builds masked P9I for each call, believing it was channel 0's: that froze the UI at random.)
- **Cost:** about 52.8K cycles per 16-sample call on the unit, **~35% of a DSP** per block. The
  declared DSP cost is 3,600 (`NAM_DSP_COST`), so the Floor's own budget refuses a block that would
  overload a DSP. With the faster PAIR kernel layout (`NAM_PAIR=1`, ~31% per block) a cost of 3,250 is
  tested on the unit: it lets one ~800-unit block (e.g. Chamber) share a DSP with two NAMs. Keep 3,600
  for the default kernel. See FINDINGS "NAM DSP cost 3250" and `floor/auto/headroom/`.
  The build refuses a cost below what the block measures for the kernel layout being built (`floor/nam_cost.py`:
  3,520 default, 3,162 PAIR; NAM Pedal 660, NAM Lite 16 / 14 2,711 / 2,490; a NAM Full build's Lite kernels, image L:
  NAM A2 Lite 3,184, NAM Lite 16 / 14 2,761 / 2,542): a cost set too low switches the
  Floor's overload protection off, and an overloaded DSP leaves the screen and USB dead until a power cycle
  (issue #21). `NAM_COST_UNSAFE=1` builds it anyway, for an experiment. These floors are lower bounds (the kernel
  call alone, on one unit), not costs to ship: the tested costs are 3,600 default, 3,250 PAIR and in a NAM Full build 3,250 / 2,800 / 2,575 (the Full-only fallback keeps 3,600). A new measurement
  on a unit goes into `CYCLES` in `floor/nam_cost.py`; `stage_main.py` takes its default costs from that file.
- **Optional kernel path** (off by default, verified bit-exact in the simulator and on the unit):
  `NAM_GATHER=1` fetches each far layer's taps with one scatter/gather (tap-list) DMA and writes
  them back with scatter DMA. No measurable speed gain on hardware; kept for reference.

Details, measurements and the full history: [docs/FINDINGS.md](docs/FINDINGS.md) and
[docs/DESIGN_2NAM.md](docs/DESIGN_2NAM.md).

Where everything lives (memory, patch sites, Global Settings IDs, editor commands, the eMMC store, build flags), to read before adding a feature:
[docs/FIRMWARE_MAP.md](docs/FIRMWARE_MAP.md), checked by `tests/test_firmware_map.py`; open questions in
[docs/FIRMWARE_MAP_UNKNOWNS.md](docs/FIRMWARE_MAP_UNKNOWNS.md).

## Build

Needs Python 3.10+ and `capstone` (`pip install capstone`), plus Line 6's stock Helix Floor
3.80.0 file `Helix_Floor_v3.80.0_0x7d01f5efb.hxf` (MD5 `805caa03e8a30fd6ff7892f32ed5a9f4`).
From the root of this repository:

```bash
PYTHONUTF8=1 python helix-floor/floor/build_floor2.py path/to/Helix_Floor_v3.80.0_0x7d01f5efb.hxf -o Helix_Floor_v3.80.0_NAM2.hxf
```

The build runs every stage's own checks (the NAM kernel's bit-exact KernelCheck in the
simulator, ~5 minutes; partition sizes; the main-program guard tests) and stops on any failure.

Test images (not for playing): `--meter` replaces the NAM output with numbers about each call
(cycles, the instance's memory, the guard state; read them from USB 1 at 48 kHz with `floor/meter_read.py`). It works
alone and with `--mix <letters>` (the mix's build with the meter kernel, named `*_METER.hxf`, never a REFERENCE mix); with
NAM Full (`--full`, or a mix with F) it meters the Lite blocks in image L and F0L instead (cycles a call, the DSP's load,
which record and slot). `--probe` runs a tap-list DMA probe, `--diag` beeps a code where the block would be silent.

Optional extras (each its own environment flag; none is on by default):
`NAM_DSP_METER=1` the DSP meter and its two settings (Global Settings > Unbound > DSP Meter: Blocks and Paths; their
values are **Blocks 0 = On, 1 = Off** and **Paths 0 = Off, 1 = Meters, 2 = Numbers**, defaults Off and Meters, so a fresh
install shows bars only. Builds before the settings framework had them on Preferences page 2: every build with the meter
or the IR/NAM filter, a PC build too, now has the framework and its Unbound category, so they moved there); `NAM_FOCUS_VIEW=1` Focus View (Home's block-selection key; also hooks the UI event post; implied
by `NAM_EMMC_ART=1`); `NAM_EMMC_ART=1` the pictures from the eMMC store (needs the meter); `NAM_SCREEN_MIRROR=1` the editor's
screen mirror; `NAM_IR_FILTER=1` the IR / NAM slot filter: knob 1 of an IR block steps only through User IR slots that
hold IRs, and knob 1 of a NAM block only through slots that hold NAM captures (the NAM Pedal block: pedal models), or in
a build with the NAM store only through the store numbers that hold a capture that block plays; empty slots are skipped,
and a block given a model (browser, joystick, Favorites, or the editor changing a block's model) starts on the first
slot of its kind, or on an empty slot when there is none, never on a slot of the other kind.
Captures are recognised by the header the converter writes, at boot and on every import. A slot set directly (the
editor's slot value, presets, snapshots) is taken as it is; Global Settings > Unbound > IR/NAM Filter switches it Off
and On on the unit, in a build with the NAM store ("IR Filter" there) for the IR blocks only: there a NAM block's knob always skips the numbers
without the block's own version (`ir_filter.py`, `m4/ir_filter.s`, `test_ir_filter.py`). A plain `NAM_DSP_METER=1` build leaves the event post stock and never enters
Focus View. Feature settings (Global Settings > Unbound): `docs/SETTINGS.md`.
`NAM_TABLES_SDRAM=1` puts the NAM model tables in SDRAM, in seg2's unused copy of Entry 2, instead of the seg0 cave, and
leaves their 55 KB of the cave free (zeros) for other modules (FINDINGS.md, "Where the relocated tables go").
Every build prints the partition guard's table (each entry against its partition; `floor_hxf.py pack` refuses an image
that does not fit, whatever script calls it) and, when the mirror or meter is on, writes `<out>.hxf.live.json` (the
modules' addresses and the image's MD5: copy it to `floor/auto/live.json` or set `HX_LIVE_JSON` for the live tools).

## Powercab volume

`NAM_PC_VOLUME=1` lets the Floor turn the master volume of Powercab cabs linked to it over L6 Link, for example from
an expression knob by the desk. Every build of the web builder has it (`build_floor2.py --mix` too), and it does nothing
until a cab's source is set on the Floor: Global Settings > Unbound > Powercab has one setting per cab, by its place in
the L6 Link chain, **Powercab 1 / Vol Source** and **Powercab 2 / Vol Source**, each **Off** (the default), **EXP 1**,
**EXP 2** or **EXP 3**. A cab on Off is left alone, as on a stock Floor.
**Powercab / Max Volume** (10 % to 100 %, default 100 %) is one setting for all the cabs.

- The Floor is in charge: a cab on a source always plays the source's level. The source's position is the cab's
  master volume: its full travel spans the cab knob's range from 0 up to Max Volume (at 50 %, the source at full
  sends the cab knob to half way). A change of Max Volume applies from the source's next move.
- A cab's own volume knob snaps back to its source's level once the knob has rested for about 0.2 s: one write when
  it stops, not one per step of the knob (a burst of writes can drop a cab off the L6 Link). To use a cab's own
  knob, set that cab's Vol Source to Off. Cabs set to the same source play the same level; cabs on different sources
  stay independent.
- A cab that joins the chain (switched on or plugged in) is set to its source's level when the Floor lists it, and
  every cab after any change to the chain about 0.2 s after it reports its knob. After power-on nothing is sent until
  a source's first sweep (below); until then the cabs play at their own knob. Moving a source while no cab is set to
  it clears its level, so a cab set to it later keeps its own knob until the source moves again.
- After every power-on, and after plugging a pedal or knob into EXP 2 / EXP 3 again, move each EXP input you use as a
  source from one end to the other once, and end the sweep at the quiet end; then set the volume. Nothing goes to the
  cabs while the Floor is still learning the input's range, nor after that until the input is at the quiet end or no
  louder than what it last set. So a small move of an input that was pushed part-way after power-on does not turn the
  cabs up. The same holds when it later reaches clearly further than before. **Do the full sweep before you play:** until
  then the Floor takes the part it has seen for the whole travel, and half way can already be Max Volume.
- The cab volume is one more target on that EXP input, shared with whatever the presets assign to it (a wah, a
  volume pedal): moving the input moves both. For a control that only sets the cabs, use an EXP input no preset uses.
- EXP 2 and EXP 3 count only while something is plugged into their jack. With nothing in the EXP 2 jack the toe
  switch can make the onboard treadle EXP 2; that does not move the cabs, and a cab on EXP 1 follows the treadle only
  while the toe switch has it in EXP 1 mode.
- EXP 2 / EXP 3 values are sent when the input settles (about 30 ms); EXP 1 is sent as it moves, at most about 20 times
  a second.
- MIDI CC 1-3 (the Floor's EXP pedals over MIDI) do not move the cabs.
- Written for the Powercab 112 Plus; the Powercab 212 Plus is untested. Cabs 3 and 4 in the chain: not yet.
- The module (`powercab_vol.py`, `m4/powercab_vol.s`, `test_powercab_vol.py`) sits in the tables' hole behind the settings
  module and wraps the L6 Link driver's app callback (the literal the boot's link init hands the driver).

## Captures

The [firmware builder](../floor-web/index.html) builds one firmware, `SMNLFIV` (every option; NAM Full has the Floor's NAM
store), or with its box **Keep my captures in User IR slots** ticked `SPMNLV`: no store, no NAM Full and no IR filter
(for this release only: the box is planned to go away with the next one). In `build_floor2.py --mix`, `C` is the store without NAM Full (`C` with `F` is refused). With the store, the NAM A2 Lite, NAM Pedal, NAM Lite
16 / 14 and NAM Full blocks play the capture at their **Model** number in the store, not in a User IR slot; a number
without a capture the block plays is silent. Put captures in the store with HX Edit Unbound's NAM store support (Put on
Floor, [EDITOR.md](../EDITOR.md)): stock HX Edit cannot, because the store takes captures through the `0x13` command that
only our firmware has (what else stock HX Edit does with a store build: not checked, see
[EDITOR.md](../EDITOR.md#nam-store-builds-and-stock-hx-edit)). On a Floor coming from a build that played captures from User
IR slots, the editor's Lite migration, when you run it, moves the Lite captures into the store (each to the number of its
IR slot where it can; it tells you which Model to set where it cannot); until then those blocks are silent. Keep the
IR-slot copies until you are sure you will stay on a build with the NAM store: a build without it plays from them again.
Without the store (the builder's box ticked, or the plain command under [Build](#build) without `NAM_STORE_CMD`) a build
plays captures from User IR slots: turn a `.nam` A2 Lite file into a User IR `.wav` with the builder page's converter and
import it into a User IR slot with HX Edit; in the NAM block, **Model** = the IR slot number; an empty slot is silent. A NAM block's picture follows its Model
number the same way, so after switching between a build with the store and one without, apply the look once from the
editor before the NAM pictures match. Look A,
NAM Pedal and Lite blocks and the IR/NAM filter with real-gear names or live look fit only with the store: `--mix` refuses them without it.

**The NAM store.** NAM Full, NAM A2 Lite and NAM Pedal captures live in the Floor's capture store, numbers 1 to 128, and
the NAM blocks' **Model** value is the store number. Send, list and delete captures with HX Edit Unbound's NAM library
(a release that reads the `kinds` marker of the Floor's 0x4f `store` map; its release notes name the version). The store
keeps both kinds in the same numbering: a Full is an A2 8-channel capture, a Lite is an A2 Lite capture (layer 23, 16 or
14) and a Pedal capture is a third kind. A block plays only captures of its own type (A2 Full, A2 Lite, Lite 16, Lite 14 or
Pedal); on a number without one it is silent and its title shows EMPTY (on a Floor whose store was never written, the
block's own name). Two or three different Lite types on one DSP are the exception: each number has one place a DSP, which
then gets the version the lightest of those types plays (`docs/CAPTURE_VARIANTS.md`).
With the IR/NAM filter in the build the Model knob always skips the numbers without the block's type (Global Settings > Unbound > IR Filter is the IR blocks'). Lite captures no longer come from User IR
slots in these builds, so HX Edit's own IR import does not reach a Lite block. When a preset brings in a NAM Full, its
path is silent until the Full is loaded.

**Upgrading from a build that read Lites from User IR slots:** the Model value of a Lite block used to be the
User IR slot number; it is now the store number. A saved Lite preset stays silent, or plays another stored Lite, until its
capture is in the store at the same number. Put the Lites into the store at the same numbers (HX Edit Unbound's migration
copies them from the IR slots; one copy per capture, a capture the store already holds at another number is refused), and
the preset plays as before; this works before or after the firmware install. Going back to a build without the NAM store
makes Model n an IR slot again. A store that holds Lites stays readable by an earlier NAM Full build: it treats the Lite
files as foreign, not as damage.

**What a Floor has shown** (builds of the builder's `SPMNLCI` and `MNLFI` on 2026-12-13 and 2026-12-14; the current
files of `MNLFIV`, `MNLFI` and the store-off `SPMLI` on 2026-12-15):

- The store in a build without NAM Full plays every Lite kind: NAM A2 Lite, NAM Lite 16, NAM Lite 14 and NAM Pedal captures
  play from their store numbers.
- The IR/NAM filter steps the knob of each NAM block only through the numbers that hold a capture of that block's kind
  (Lite 16 and Lite 14 by the capture's layer count, the Pedal by its own kind, NAM Full by Full captures).
- A capture can be sent, rewritten (the same capture again) and deleted while a block is playing it.
- A rewrite (REPLACE) takes only the same capture: another capture's content under that number is refused (error -67).
- A deleted number stays silent after a warm boot: no stale capture comes back.
- In the NAM Full image a Lite kind (NAM A2 Lite, NAM Lite 16 or NAM Lite 14) plays beside the Full on DSP 0 (the Full sits
  on path 1 and runs on path 2's DSP). A NAM Pedal block carried in by a preset has no capture to play beside a Full: it
  plays silence and takes no more DSP than with no Lite block.
- The release's Full follows its **Model** knob: the capture at that number plays, and still does after a power cycle.
- A preset with a NAM Full and a NAM Lite 16 plays about 2 s after power-on.

Known behaviour of the store (by design of this version, from the code):

- A rewrite (REPLACE) deletes the old file before it writes the new one (`m4/nam_store_emmc.s`, the REPLACE path of
  the commit). A power cut in that window leaves the number empty: the presets keep the number, and sending the
  capture again from the PC fills it.
- A COMMIT holds the IR mutex (the one the stock IR commands take) for the whole write, up to about 3.5 s (the
  emulator's budget). Anything stock that waits on that mutex meanwhile, such as a preset change if preset load takes
  it, waits until the commit ends.
- The store's command (0x13) is in the editor's command table, which both editor ports share, so with live look the
  bridge port (0x03F1) accepts it too. The write gate, the staging and the request token are the store's, not a
  port's: an arm from either port opens writes for both, and each reply goes to the port its request came on. The
  request token is one word: a request validated on one port and then overtaken by the other port's validation before
  it runs gets no reply and does nothing; the operations themselves never overlap (each holds the IR mutex)
  (`test_store_cmd.py` `test_two_ports`). The PC's bridge allowlist (`auto/hx/hx_ctl.py` `BRIDGE_COMMANDS`) does not
  send 0x13.

**NAM amp list (`NAM_AMP_LIST`; on in every build with NAM Full and the new screens, F and L, with "Used by NAM Full",
NAM in violet and the version knob: `build_floor2.nam_features`; `NAM_AMP_LIST=0` with `--mix` builds one without it).** With it,
Amp > NAM lists the store's captures by name: one entry per store number that holds a healthy Full, Lite or Pedal
capture, in number order, then the block types as before (NAM A2 Lite, NAM A2 Full, NAM Pedal, NAM Lite 16, NAM Lite 14), so a
block can still be added with an empty store. Picking an entry inserts its block and sets its Model to the entry's
number, with the IR/NAM filter on or off and also over an existing block. A new block, a block of another kind or
a NAM block on Auto takes the largest version that "Auto NAM Largest" allows and the Floor accepts there, and is on Auto;
if none of those fits, it takes the largest that "NAM List Largest" allows and stays fixed on it. A fixed block keeps its
version if the capture has it; if not, it takes the largest the list's setting allows that fits (a Pedal only when there
is no Lite among them) and stays fixed. In a build without the Version knob a pick takes the largest version that fits.
A2 Full fits only on path 1 with path 2 empty, Preset Spillover off and enough DSP. An entry is greyed only when no
version fits. Picking the capture a block plays already, or the joystick wheel back on it, leaves the block on its
version. "NAM List Largest" (default Same as Auto) leaves out captures that only have larger versions; it never shows
less than Auto can use. Empty and damaged numbers get
no entry; a capture without a name shows as "Capture <n>". The list view shows a name cut to 16 characters (at a word): the stock's rows copy 17 bytes of a name
with no end and add the type, so a longer name showed with stray bytes and "Amp" after it. With Look A the grid's
cards and the preview show the name cut to 25, and each entry its number's picture (also two captures with one name).
How it works (`floor/amp_list.py`, `m4/amp_list.s`, `docs/FIRMWARE_MAP.md`):

- The list is written after the store's name cache is complete, and again after a change of either "Largest" setting, from a UI tick listener (the UI task, which also
  runs the browser and its greying pass, so neither is halfway through), and only while the home view is shown and the
  model list is hidden. The entries are copies of the folder's own items with the 16-character name and the store
  number added (the 25-character names in a table of their own);
  the folder's pointer word is written after them and its count word last. The items the boot scan saw are never
  written, so every preset, HX Edit and the joystick find their blocks as before.
- A store change after boot shows after a restart. A capture at every one of the 128 store
  numbers is listed (133 entries with the block types).
- The joystick wheel on a selected NAM block steps through the captures in the list's order, then the block types,
  with Blocks on Default, Click and a delay alike.
- With Look A, its row_name and the preview's name go through the module: a row whose text is one of the list's
  entries (checked against the entry the browser holds) takes that entry's long name and its number's picture; every
  other row is as before. The stock models' names are 16 characters or fewer and look as before.
- The list is ordered Full and Lite captures, Pedal captures, then the block types.
- NAM as its own row (with Look A's grid): the builds with `NAM_AMP_LIST=1` take Look A's two parts from
  `m4/look_a_nam.json` (`look_panel.c` built with `-DNAM_RAIL`, `python floor/look_panel.py --nam`; the default parts
  and every build without the switch are unchanged). The rail reads "... Amp+Cab, Amp, NAM, Preamp ...": "NAM" is
  Amp > NAM (category 12, type 2) shown as a row of its own, in Amp's colour and picture. On Amp the bar shows Guitar
  and Bass; on NAM it shows the tabs Amps (Full and Lite captures), Pedals and Blocks, each only when it has something. The
  tabs jump to their part of one list (not a filter), so the stock's chosen index, scrolling and assign stay as they
  are. Every move is made by the stock's own key routine (nothing new is stored in the view or a preset); the
  joystick's turn steps the rail and the tabs as up/down and left/right do (the knobs do not scroll this list); the
  joystick's press on NAM goes into NAM's tabs (as the press goes into every row's bar; before, it opened Amp's
  Guitar and Bass, issue 97) and in NAM's bar into the highlighted tab, as down does; a
  move between tabs presses no stock key, so it asks for the stock's paint itself. On NAM the tab jump and paging
  down never leave the first shown model past the stock's own last page (N - 8), the place the stock itself goes
  back to when the engine the Full's pick adds tells the list of a block change. The list view and Look A off keep Amp > NAM. Tests: `floor/test_nam_rail.py` (the stock's key and turn routines,
  rail fill and assign in the emulator, on a built image).
- Known limits: the browser opened on a capture block highlights the first entry of its kind; a store change after
  boot shows after a restart.
- `auto/amp_list_live.py` is a RAM trial for a Floor running the all-in-one build: reads first, a dry run unless
  `--go`, undone by a restart.

**Version knob (`NAM_VERSION_KNOB`; on in the same builds).** Knob 3 on the second page of a NAM block is **Version**
(or the Model knob pressed twice, see below):
Auto, A2 Full, A2 Lite, Lite 16, Lite 14, Pedal (only those the capture has). The Model knob and the Version knob each
start locked or unlocked as Global Settings > Unbound > NAM Knobs says; a short press on a knob changes its lock.

- **Where it is** ("Version Knob Place": Second Page, the default, or Double Press): with Double Press, pressing the Model
  knob twice turns it into the Version knob on the first page, and twice again turns it back; the second page then has no
  Version knob. The knob's name is "Model/Version" with the current one bold, and the padlock is the current one's. A single
  press then changes the lock about 0.3 s later.
  It is the Model knob again when you select another block, load a preset or leave the home screen.
- **Auto:** the Model knob goes through every capture that fits, and the block takes the biggest version that "Auto NAM
  Largest" allows (default A2 Lite; Pedals always count). When a block goes on or off Auto and keeps its version, a program
  on USB gets one notice (that of a footswitch's look), so that it can read the preset again.
- **A version chosen on the knob** stays, and only captures that have it are offered.
- **Types** ("Version Knob Types", default In Capture): with All, the Version knob goes through every type, also those the
  capture has not. The number stays and the block is silent until the Model knob goes to a capture of that type. A type the
  DSP has no room for, and a Full where it is not allowed, are passed over as always.
- **Picking a capture by name** starts on Auto unless the block is fixed. A capture that only has larger versions than
  Auto allows comes in fixed.
- **Assignments** (EXP 1-3, footswitches, MIDI, Variax knobs, snapshots) stay when the version changes, for up to 8
  controller assignments on the block; a footswitch's own label and colour go back to the default. Picking a capture from
  the list that changes the block type drops them.

**"Used by NAM Full" on path 2 (`NAM_FULL_NOTE`; on in every build with NAM Full and Look A, F and L, as the amp list;
`NAM_FULL_NOTE=0` with `--mix` builds one without it).** While the engine lock holds (`floor/fullnam_lock.py`'s "Locked", read only: the Full on DSP 0,
the engine on DSP 1, Preset Spillover off), path 2 shows as an empty path; with this switch Look A's home view writes
"Used by NAM Full" centred on path 2's line, in Look A's smaller face and the Amp category's colour (NAM's on the
Floor), dimmed. Drawing only: the lock, routing, selection, presets and HX Edit are as before, and path 2 is not
drawn dimmed. Look A's "note" parts (`look_panel.c` with `-DFULL_NOTE`, `python floor/look_panel.py --variants`; with
`NAM_AMP_LIST=1` too the "nam_note" parts); `floor/full_note.py` writes the lock's LOCKED address into the far part.
Each of the two screen buffers keeps the box drawn in it: a box that goes or moves is wiped before the stock paint and
the stock is asked to draw everything again; the note is drawn again only where the stock drew over it (a few probe
pixels), about 460 instructions a steady home paint, about 105,000 when it is drawn. The box goes by the places of
path 2's row A slots (all eight, laid out on one line), not by their pictures: the lock leaves path 2's slots empty, and
the Floor shows no picture of an empty slot. Nothing is drawn where the row is not laid out as one line, or in Focus
View. Tests: `floor/test_full_note.py`.
On the stock's screens (`NAM_PATH_NOTE`; on in every mix with NAM Full and the DSP meter, `0` leaves it out; nothing of it
is drawn once Look A has started) `path_note.py` puts the same words on path 2's line, in the Floor's own small font and NAM's violet: a 296 byte module
in the tables' hole (`m4/path_note.s`). It is not drawn on Focus View's picture (it is on the chain shown there for an empty block or the Action menu) or while path 2 has two rows.

## Install and recovery

Install with Line 6 Updater (Offline Mode, choose the built file). The Updater's last page may show
a web error; the install itself is done once it reports success or the unit restarts. After any
firmware install the Floor starts on a factory setlist.

To go back: hold footswitches **6 + 12** while powering on (update mode), then install the stock
3.80.0 file. Presets survive.

Tip for testing new builds: leave the unit on a preset **without** a NAM block before installing.
The Floor restarts on the last preset, so if a build misbehaves with NAM running, a power cycle
still brings it up without NAM.

Known issue: **stock HX Edit can drop NAM blocks** when it rewrites or backs up a preset,
because it does not know the custom model. The [Floor editor preview](../EDITOR.md) recognizes
the normal ID 380 NAM block; this does not make stock backup/restore lossless or cover every
experimental model layout. Keep independent NAM-preserving records and check the pairing guide.

## NAM Pedal (experimental, off by default)

`NAM_PEDAL=1` adds a second model, **NAM Pedal**, beside NAM A2 Lite: a cheap pedal model (FIR, curve, FIR, curve, FIR, curve, FIR; 627 words, no DMA, two taps at a time on both processing elements: 9,888 cycles a call on the unit against 47,272 for a NAM block). The kernel side is `floor/nam_pedal.py`; the build adds the model, a Table 1/2 row (preset id 768 if free, cost 750, `NAM_PEDAL_COST` to change it), browser items and the IR-name title.

- **Needs the PAIR layout** (`NAM_PAIR=1 NAM_NOSENT=1`): on the pinned non-PAIR kernel (f4338695) the pedal is 90 words over the code room. A pedal build is a separate image, not the pinned one. With PAIR the NAM block's cost is nearer 3250 than the default 3600 (`NAM_DSP_COST`).
- Excludes `NAM_GR_METER` and `NAM_555`. The pedal counts as an amp for the two-amps-per-DSP limit, and has to: the stock firmware counts type-0x11 blocks itself and its instance (1418 DM + 446 PM words) needs one of the DSP's two big slots; exempting it would mean shrinking its instance to a normal slot and patching Line 6's own counter, so each DSP holds two amp-type blocks (two NAM, NAM + pedal, or two pedals). Tested on the unit: two NAM on DSP 0 + the pedal on DSP 1 loads and plays (30 s steady; the preset blob has one block list per DSP); three amp-type blocks on one DSP are refused.
- The block is told apart by the instance word `P_LIM` (16) = `0x4E4C00FE`, set by the pedal's graph at creation. A pedal block refuses NAM captures and a NAM block refuses pedal models (silence), by the model's word count in IR word 4.
- Test: `floor/test_nam_pedal.py` (bit-exact against `ped_ref`, refusals both ways, NAM blocks unchanged). Build: `NAM_PEDAL=1 NAM_PAIR=1 NAM_NOSENT=1 python floor/build_floor2.py <stock.hxf> -o <out>`.
- With `NAM_LB_B0=2` placement (your installed FOCUS27 build) the pedal build lets the block chains fall back to R3, and `NAM_SCREEN_MIRROR` puts the mirror module after segment 1 (the seg0 cave is full otherwise).
- Unit test (2026-11-17, FOCUS27 flags + pedal, `FOCUS28_NAMPEDAL`): NAM block unchanged, pedal block plays a pedal model (level within 0.3 dB of `ped_ref`, odd harmonics only), refuses NAM captures and NAM blocks refuse pedal models, NAM + pedal on one DSP steady for 30 s. Cost measured on the unit (cycles a call, median / worst): 9,888 / 12,448 against 47,272 / 56,656 for a NAM block at cost 3250, so the default cost is 750 (`NAM_PEDAL_COST`).

## Layout

| Folder | What |
|---|---|
| `floor/` | The build: stages (`stage_*.py`), kernels (`nam_floor*.py`, current `nam_floor5.py`), tests |
| `dsp/`, `alloc/`, `scope/`, `scripts/` | Research tools used to map the Floor firmware (read-only analysis) |
| `docs/` | Findings, design notes and the firmware map (`FIRMWARE_MAP.md` + `firmware_map.json`) |

The scripts find upstream's `tools/` one level up (this folder sits at the repository root).
