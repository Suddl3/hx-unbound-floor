# Tuner and I/O level meters

How firmware 3.80.0 runs the tuner and the input/output level meters on the ARM side: where the readings live, how
they are switched on and off, and what a feature can read. Both are fed by DSP outputs the main program subscribes
to. All addresses are in Entry 0; code is Thumb, so add 1 to call. The DSP load meter (Focus View, FINDINGS.md) is a
different thing and is not covered here.

## At a glance

```mermaid
flowchart LR
    dt["DSP tuner output"] --> tp["tuner_onPitch 0x28126180"]
    tp --> to["tuner object core+0x42e0<br/>+0x14 note, +0x18 deviation"]
    tp -->|"on change"| cb["callback +0x210<br/>(the overlay's, or a feature's)"]
    dm["DSP meter outputs"] --> mv["meter_onValue 0x2814bd60"]
    mv --> mr["meter records<br/>core+0x44fc inputs, core+0x47bc outputs"]
    mv -->|"change 0x280c"| ui["core listener core+0x42cc<br/>(the UI)"]
```

## Key facts

### Tuner

- **The object.** [verified offline] 0x218 bytes at HelixCore core+0x42e0; a pointer to it is kept at `0x282c69b4`.
  `0x281266ec` builds it at init: it finds the DSP tuner element (child 0xfe3), subscribes to its output with the
  callback `0x28126180`, looks up its DSP parameters (ids kept at +0x20 / +0x48 / +0x70 / +0x98) and seeds defaults.
- **Reading it.** [verified offline] **+0x14 the nearest MIDI note** (0x80 = no pitch); **+0x18 the deviation in
  0.1 cent**, signed. The callback gets a float note number x: note = x rounded to the nearest whole number,
  deviation = (x - note) x 1000, both truncated. The units were confirmed by emulating the firmware's soft-double
  helpers (`0x10001558` multiply, `0x100011ec` add, `0x100014a8` float to double, `0x10001a8c` double to int). When
  the value changes it calls the change callback at +0x210 with the context at +0x214.
- **Seen on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] With the tuner closed the object (pointer `0x282c69b4` = core + 0x42e0) held note
  0x80 and deviation 0, as above.
- **Per-string offsets.** [verified offline] When +0xc8 is set, six offsets (whole cents, at +0xf0 + 0x28*s) are
  subtracted, the string chosen by note band (38-43-48-53-57-62-67). Setters: `0x2813b134` offsets on (+0xc4/+0xc8),
  `0x2813b1bc(preset, s, cents)` one string. `0x2813b0ac` sets the float at +0x98 [inferred: the reference pitch].
- **Enabling.** [verified offline] The fields update **only while the tuner is enabled**:
  `helixCore_tunerEnable 0x2813afbc(preset, on, cb)` takes the core lock, stores `cb` at core+0x44f8 (one callback
  only), sets the DSP's tuner-on parameter (`0x281263a8`) and notifies (`0x2813bb9c`).
- **The tuner overlay.** [verified offline] `0x280dfc70` shows and hides the tuner screen. On show it paints, reads
  setting 100, registers its listeners, sets the I/O meter mode (`0x281474e0` / `0x28147590`), turns the I/O meters
  off (`0x2814e028`) and enables the tuner with its own callback `0x280dee98`. On hide it reverses this and turns the
  meters back on (`0x2814d634`, `0x2814ce3c`). The older notes filed it under the metering code because of a string;
  it is a tuner view function. The tuner settings page `0x280dea64` pushes mode, reference, offsets on and the six
  string offsets to HelixCore (`0x2813b2d8`, `0x2813b0ac`, `0x2813b134`, `0x2813b1bc` six times, `0x2813b250`).
- **Other ways in.** [verified offline] MIDI CC 68 toggles the tuner (midi.md); footswitch function type 1 is
  tap/tuner (footswitches.md). [verified on a unit] The tuner mutes the outputs (FINDINGS 2026-11-07: no meter frame
  could be read while tuning).

### I/O level meters

- **Records.** [verified offline] In the HelixCore core, one 0xb0-byte record per decoded input position at
  core+0x44fc + i*0xb0 and per output position at core+0x47bc + i*0xb0: +8 on, +9 stereo, +0x4c / +0x98 the DSP
  subscriptions, **+0x5c the channel 1 level** and **+0xa8 the channel 2 level** (floats).
- **Updates.** [verified offline] `0x2814bd60` receives the DSP values: output id 1 or 3 goes to +0x5c, id 2 to
  +0xa8, and only a move larger than 1e-5 is stored. It then builds a 0xa4-byte change record (`0x2813bbd8`: type
  0x280c, kind, output id, level, and a "present" flag = level > -1.0) and calls the core listener at core+0x42cc.
- **The level unit is dB.** [verified on a unit, 2026-12-01, read-only memory reads] Input 0 read -81.7 (an idle input), output 0 -89.6 / -90.0 at +0x5c / +0xa8,
  unused paths -120 (the floor); the word at +0xc read -60.0 in every record.
- **Enabling.** [verified offline] `0x2814c1a8(preset, position, on)` subscribes or unsubscribes one position's
  meters (callback `0x2814bd60`). `0x2814ce3c(core, path, on)` does a whole path: its input and output positions
  (table `0x2814e854`: {0, 9, 10, 19} and {20, 29, 30, 39}) and its split/merge, per the path's topology
  (`0x28146fc4`). `0x2814da30` unsubscribes every I/O meter; `0x2814e028` is the same with the core lock.
- **All off on preset load.** [verified offline] `preset_load 0x28104484` turns every meter off before it loads; the
  tuner overlay does too.

## Hook points

- **A tuner readout elsewhere** (a scribble strip, a custom view): enable the tuner with a feature callback,
  `0x2813afbc(preset, 1, cb)`, and read +0x14 / +0x18 of `*(0x282c69b4)`. The core keeps one callback, so this
  replaces the overlay's `0x280dee98`; restore it (or disable) when done. While the stock overlay is shown, the
  fields are already live and can simply be read. [verified offline]
- **An always-visible level meter**: enable a path's meters with `0x2814ce3c(core, path, 1)` and read the floats at
  +0x5c / +0xa8 of the records. Re-enable after every preset load, which turns them all off; the tuner overlay also
  turns them off while it is shown. [verified offline]

## Open questions

- **Who turns the meters back on after a preset load.** Settle with a static read of the callers of `0x2814c1a8` /
  `0x2814ce3c`.
- **Setting 100 and the two unnamed tuner setters** `0x2813b2d8` / `0x2813b250` (mode and one more). Settle with a
  static read, then the tuner settings page on a unit.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x100011ec` | __aeabi_dadd | H | soft double add |
| `0x100014a8` | __aeabi_f2d | H | float -> double |
| `0x10001558` | __aeabi_dmul | H | (see the note) |
| `0x10001a8c` | __aeabi_d2iz | H | double -> int, truncating |
| `0x280dea64` | tunerInspView_show | H | Tuner settings page: pushes mode, reference, offsets on and six string offsets to HelixCore (0x2813b2d8, 0x2813b0ac, 0x2813b134, 0x2813b1bc x6, 0x2813b250) |
| `0x280dfc70` | tunerView_showHide | H | Tuner overlay show/hide: on show paints the overlay, reads setting 100, registers listeners, sets I/O meter mode (0x281474e0/0x28147590), disables meters 0x2814e028 and ... |
| `0x28104484` | preset_load | H | (setlist, preset): meters off, load via 0x28106e50, notifies 0x501/0x601/0x701 through 0x28105aa0; used by MIDI PC, editor, UI |
| `0x28126180` | tuner_onPitch | H | DSP tuner notification: float note number at msg+0xc (<0 = no pitch -> note 0x80); when offsets are on (+0xc8) subtracts the per-string offset (cents/100) for the string ... |
| `0x281266ec` | tuner_init | H | Tuner object (0x218 B, at HelixCore core+0x42e0, global 0x282c69b4): finds DSP child 0xfe3, subscribes its output with cb 0x28126180, looks up params ... |
| `0x2813afbc` | helixCore_tunerEnable | H | (preset, on, cb): core lock; 0x2813de54 stores cb at core+0x44f8 and sets the tuner-on param via 0x281263a8; then 0x2813bb9c |
| `0x2813b0ac` | helixCore_tunerSetReference | M | -> 0x28126400 float param at +0x98 (called with the reference value from the tuner settings view) |
| `0x2813b134` | helixCore_tunerSetOffsetsOn | H | -> 0x28126454 sets +0xc4/+0xc8 |
| `0x2813b1bc` | helixCore_tunerSetStringOffset | H | (preset, string 0..5, cents) -> 0x28126474 |
| `0x2813bbd8` | helixCore_postMeterChange | H | Builds a 0xa4-byte change record (type 0x280c, kind, output id, level, present flag = level > -1) and calls core listener core+0x42cc |
| `0x2814bd60` | meter_onValue | H | Meter notification: output id 1/3 -> float at record+0x5c, id 2 -> +0xa8, only when it moved by >1e-5; then posts change 0x280c to the UI via 0x2813bbd8 |
| `0x2814c1a8` | meter_enableAt | H | (preset, position, on): input positions use records core+0x44fc+i*0xb0 (on flag +8, sub +0x4c), output positions core+0x47bc+i*0xb0 (on +8, stereo +9, subs +0x4c/+0x98) ... |
| `0x2814ce3c` | meter_enablePath | H | (core, path, on): toggles the meters of the path's input/output positions (table 0x2814e854: {0,9,10,19},{20,29,30,39}) and of split/merge per topology 0x28146fc4 |
| `0x2814da30` | meter_disableAll | H | Unsubscribes every I/O meter; wrapper 0x2814e028 takes the core lock; called by preset load 0x28104484 and the tuner |
| `0x282c69b4` | tuner_obj | H | Pointer to the tuner object: +0x14 note (0x80 none), +0x18 deviation in 0.1 cent, +0x20/0x48/0x70/0x98 DSP param ids, +0xc8 offsets on, +0xf0 + 0x28*s string offset (s ... |
