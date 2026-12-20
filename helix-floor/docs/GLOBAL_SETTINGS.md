# The Floor's Global Settings, and changing them from a PC

What every Global Setting of a Helix Floor is (stock 3.80.0, and ours), how a PC reads and writes them, and which ones
it should leave alone. For a feature's own settings page on the Floor, see [SETTINGS.md](SETTINGS.md).

Almost everything here was read from files: the stock firmware (run in an emulator), HX Edit 3.82's program file, HX Edit
backups, USB captures other people made, and settings tables read from a test Floor earlier. The read-all command (85) has
also been run on that Floor (2026-12-16, our build), and the values matched its menu. **No setting has been changed from a
PC on a Floor yet.** The rows say how each fact is known.

The list is kept in [settings_list.json](settings_list.json); the tables below are written from it.

```
python helix-floor/scripts/settings_list.py check                 # the list and these tables agree (no firmware needed)
python helix-floor/scripts/settings_list.py stock STOCK.hxf       # the list against the stock 3.80.0 file
```

## In short

- Reading and writing the Floor's settings needs **no firmware change**. Stock firmware has a command to read one
  setting, one to write one, one to read all and one to write all, and they reach our settings too (the pack words:
  change one setting with a read-modify-write of its field, [SETTINGS.md](SETTINGS.md#hx-edit-unbound)).
- To change a setting, send **command 25** (write one). It goes through the same routine as the Floor's own knobs.
  Never write the value into memory.
- **The Floor does not check the value.** A PC can store a number outside the range, or of the wrong type. The program
  that sends it has to check both first.
- HX Edit's restore leaves most of our settings alone, but not all: see
  [What a restore does to our settings](#what-a-restore-does-to-our-settings).

## The commands

MessagePack messages on the editor service (channel 0x1080), the one HX Edit uses. Key 118 is the setting's ID, 119 its value.

| Command | What it does | Handler | Known from |
|---|---|---|---|
| 24 (0x18) | read one setting | `0x280f3f8c`, which calls `GET_VALUE` `0x28150828` | stock code, TonePush's captures |
| 25 (0x19) | write one setting | `0x280f2464`, which calls `0x28150914` | stock code, TonePush's captures |
| 76 (0x4c), 77 (0x4d) | read, reset the Global EQ | | TonePush's captures |
| 85 (0x55) | read all settings | `0x280f42f0` | stock code, TonePush's captures, a Floor |
| 86 (0x56) | write all settings (HX Edit's restore) | `0x280f337c`, then `0x280fad4c` | stock code, TonePush's captures |

[TonePush](https://github.com/crmne/tonepush) (Carmine Paolino, MIT licence) named these commands from USB captures of
HX Edit with an HX Stomp. The handlers in the table are the Helix Floor's, found in its stock 3.80.0 main program.

- **Command 85** answers with five groups: 0 = IDs 150 to 164, 1 = the Global EQ, 2 = all 137 settings of the main table
  (ours included), 3 = the tuner, 4 = L6 LINK. The answer is MessagePack inside a MessagePack string, so it has to be unpacked
  twice. It is built in a 20,480-byte buffer (`0x281e3f58`) that command 86 uses too: do not send it while a backup or a
  restore is running.
- **Command 86** writes the values straight into the store and then applies each one through `0x28150914`, except 34 and
  45. We saw no range check.
- **An editor that is connected hears about changes.** When a setting changes on the Floor itself, the Floor sends event 22
  with the ID and the value (TonePush's captures; in the stock code, every source but 5, the PC, sends it).

## How a setting is changed

The knob on the Floor and command 25 meet in one routine:

| Address | What it is |
|---|---|
| `0x28150914` | **change a setting**: r0 = the object from `0x28125f98()`, r1 = ID, r2 = address of {type, value}, r3 = who asks (1 = the knob, 5 = the PC) |
| `0x2814f448` | the setter it calls: stores the value, applies it, marks the settings to be saved |
| `0x28150be8`, `0x28122a48` | the knob's own steps before that: get the range, and step the value inside it |
| `0x2814f25c` | the counter that asks for the save (`0x2814f14c`) 300 ticks after a change; the length of a tick is not known |

Run in the emulator, all 137 settings of the main table took a valid value and were marked to be saved, with the same calls for the
knob and the PC. (The audio side was left out of that run: it shows the value is stored, not what it sounds like.)

The knob keeps a value in its range before it calls the routine. Command 25 does not, and the routine does not either:

- a value **outside the range** was stored for every setting but ID 14, which refused it (-4);
- a value of the **wrong type** was stored for 110 settings. IDs 0 to 8, 15, 16, 30 to 38, 46 to 49, 56, 80 and 134
  refused it (-3).

### Rules for a program that writes settings

1. Use command 25, one setting at a time. Never a memory write, and not command 86 for a single change.
2. Check the ID, the type and the range against [settings_list.json](settings_list.json) first. For our settings, the fields under `ours` replace the stock ones. Offer only rows marked `ok` or `ask`.
3. Offer our own settings only when the build on the Floor has them.
4. Read the setting back (command 24) and show what the Floor says.
5. Do not write while a backup, a restore or a firmware update is running.

## How HX Edit backs up and restores them

- **Backup:** one command 85. The answer is stored by name in the `.hxb` file, as compressed JSON marked `GLOB`, in five
  groups: `DSP`, `EQ`, `L6Link`, `System`, `Tuner`.
- **Restore:** one command 86 with the values in the backup. HX Edit's own table of names decides which IDs it sends.

### What a restore does to our settings

HX Edit only sends back the settings its own table lists as part of a backup. It leaves out 21, 28, 29, 64, 74, 78,
118 to 125 and 132. A captured restore (to an HX Stomp) is missing exactly those.

| ID | | After a restore |
|---|---|---|
| 58, 59 | the settings' pack words | **the backup's value.** A backup from this build brings its settings back. One from stock firmware or from an older build has 1023 and 0 there (no pack magic): every setting reads as its default; the next install copies its plain values (61 the backup's, 74 and 122 as the unit held them) unless a knob has changed a setting since |
| 57, 60 | the settings' markers | **the backup's value.** They only steer what the next firmware install copies from an older build's plain IDs |

Neither harms the Floor. Checked on a Floor with HX Edit: a backup holds 57 to 60 whole, its restore brings the settings
back, and a backup from a build before the packs gives the defaults. One pack word does not come back: 129 (HX Edit's
`TapFunction`) is right in the backup and 1 after the restore, so no setting goes there. HX Edit shows none of these
settings on a page of its own.

New settings are bit fields of the pack words (SETTINGS.md): no new main-store ID is taken.

## The settings on the Floor's menu

"Knob" is the knob from the left, 1 to 6. "From a PC": **yes** = a page in HX Edit can offer it; **ask first** = only after the
player confirms; **later** = left out until its own question is answered; **no** = never.

"Known from": *stock file* = the stock code was run in the emulator and gave this label, range, default and words; *a Floor* = the
tables read from a test Floor agree; *HX Edit* = its program file has the name.

<!-- list:menu -->
**Ins/Outs, page 1**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 31 | Guitar In Pad | 0 = Off, 1 = On | 0 | ask first | changes the input level | stock file, a Floor, HX Edit |
| 2 | 8 | Mic In 48V Phantom | 0 = Off, 1 = On | 0 | no | phantom power can damage connected gear | stock file, a Floor, HX Edit |
| 3 | 32 | Mic In Gain | 0 = 0 dB, then 1 to 18 = 9 to 60 dB in steps of 3 | 0 | ask first | changes the input level | stock file, a Floor, HX Edit |
| 4 | 150 | Mic In Low Cut | a frequency in Hz; 19.9 = off; range not known | 19.9 | ask first | changes the input sound; its range has to be found first | stock file (label), HX Edit |
| 5 | 159 | USB In 1/2 Destination | 1 = Multi, 2 = 1/4", 3 = XLR, 4 = L6 LINK 1/2, 5 = L6 LINK 3/4, 6 = S/PDIF (range not known) | 1 | ask first | sends the PC's sound to another output; its range has to be found first | stock file (label), HX Edit, stock file (words) |
| 6 | 153 | USB In 1/2 Trim | a level; range not known | 0 | ask first | changes the level; its range has to be found first | stock file (label), HX Edit |

**Ins/Outs, page 2**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 0 | 1/4" Outputs | 0 = Instrument, 1 = Line | 1 | ask first | changes how loud the outputs are | stock file, a Floor, HX Edit |
| 2 | 1 | XLR Outputs | 0 = Mic, 1 = Line | 1 | ask first | changes how loud the outputs are | stock file, a Floor, HX Edit |
| 3 | 2 | Send/Return 1 | 0 = Instrument, 1 = Line | 0 | ask first | changes the level to and from connected gear | stock file, a Floor, HX Edit |
| 4 | 3 | Send/Return 2 | 0 = Instrument, 1 = Line | 0 | ask first | changes the level to and from connected gear | stock file, a Floor, HX Edit |
| 5 | 4 | Send/Return 3 | 0 = Instrument, 1 = Line | 0 | ask first | changes the level to and from connected gear | stock file, a Floor, HX Edit |
| 6 | 5 | Send/Return 4 | 0 = Instrument, 1 = Line | 0 | ask first | changes the level to and from connected gear | stock file, a Floor, HX Edit |

**Ins/Outs, page 3**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 160 | Re-amp Src (USB 7) | 1 = Guitar, 5 = Mic seen; the others not known | 1 | ask first | changes what the PC records; its range has to be found first | stock file (label), HX Edit, a Floor (the two values) |
| 2 | 161 | Re-amp Src (USB 8) | 1 = Guitar, 5 = Mic seen; the others not known | 5 | ask first | changes what the PC records; its range has to be found first | stock file (label), HX Edit, a Floor (the two values) |
| 3 | 156 | Volume Knob Controls | 1 = Multi, 2 = 1/4"+XLR, 3 = 1/4", 4 = XLR, 5 = Digital (range not known) | 1 | ask first | changes which outputs the volume knob turns down; its range has to be found first | stock file (label), HX Edit, stock file (words) |
| 4 | 158 | Headphones Monitor | 1 = Multi, 2 = 1/4", 3 = XLR (range not known) | 1 | ask first | changes what is heard in the headphones; its range has to be found first | stock file (label), HX Edit, stock file (words) |
| 5 | 6 | Digital Output | 0 = S/PDIF, 1 = AES/EBU | 0 | ask first | changes the digital link to connected gear | stock file, a Floor, HX Edit |
| 6 | 164 | Digital Out Level | a level; range not known | 0 | ask first | changes the digital output level; its range has to be found first | stock file (label), HX Edit |

**Ins/Outs, page 4**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 7 | Sample Rate | 0 = 44.1 kHz, 1 = 48 kHz, 2 = 88.2 kHz, 3 = 96 kHz | 1 | later | changes the audio clock; what it does to a running USB link is not known | stock file, a Floor, HX Edit |

**Preferences, page 1**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 73 | Snapshot Edits | 0 = Recall, 1 = Discard | 0 | yes |  | stock file, a Floor, HX Edit |
| 2 | 65 | Tap Tempo Pitch | 0 = Authentic, 1 = Transparent | 0 | yes |  | stock file, a Floor, HX Edit |
| 3 | 27 | Preset Numbering | 0 = 01A-32D, 1 = 000-127 | 0 | yes |  | stock file, a Floor, HX Edit |
| 4 | 103 | Snapshot Reselect | 0 = Reload, 1 = Toggle Prev | 0 | yes |  | stock file, a Floor, HX Edit |
| 5 | 104 | Joystick Encoder | 0 = Model, 1 = Selection | 0 | yes |  | stock file, a Floor, HX Edit |
| 6 | 128 | Preset Spillover | 0 = Off, 1 = On | 0 | ask first | HX Edit calls it Path2Spillover: it may take Path 2 from presets (not tried) | stock file, a Floor, HX Edit |

**Preferences, page 2**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 127 | Auto Impedance | 0 = First Block, 1 = First Enabled | 1 | yes |  | stock file, a Floor, HX Edit |
| 2 | 136 | Link Dual Cabs | 0 = Off, 1 = On | 0 | yes |  | stock file, a Floor, HX Edit |

**MIDI/Tempo, page 1**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 9 | MIDI Base Channel | 0 to 15 = channel 1 to 16, 16 = Omni | 0 | ask first | a connected MIDI controller may stop working with the Floor | stock file, a Floor, HX Edit |
| 2 | 10 | MIDI Thru | 0 = Off, 1 = On | 0 | ask first | changes what connected MIDI gear receives | stock file, a Floor, HX Edit |
| 3 | 13 | Receive MIDI Clock | 0 = Off, 1 = MIDI, 2 = USB, 3 = Auto | 3 | ask first | changes the tempo that presets play at | stock file, a Floor, HX Edit |
| 4 | 76 | Send MIDI Clock | 0 = Off, 1 = MIDI, 2 = USB, 3 = MIDI+USB | 0 | ask first | changes what connected MIDI gear receives | stock file, a Floor, HX Edit |
| 5 | 14 | Tempo Select | 0 = Per Snapshot, 1 = Per Preset, 2 = Global | 1 | ask first | changes the tempo that presets play at | stock file, a Floor, HX Edit |
| 6 | 15 | Global BPM | 20 to 240 BPM | 120 | ask first | has its own tempo handling; the knob ignores turns while the tempo comes from a MIDI clock | stock file, a Floor, HX Edit |

**MIDI/Tempo, page 2**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 11 | MIDI Over USB | 0 = Off, 1 = On | 1 | ask first | turns MIDI over USB off for every program on the PC | stock file, a Floor, HX Edit |
| 2 | 12 | MIDI PC Receive | 0 = Off, 1 = MIDI, 2 = USB, 3 = MIDI+USB | 3 | ask first | HX Edit Unbound changes presets with MIDI program changes over USB: Off or MIDI stops that | stock file, a Floor, HX Edit |
| 3 | 77 | MIDI PC Send | 0 = Off, 1 = MIDI, 2 = USB, 3 = MIDI+USB | 3 | ask first | changes what connected MIDI gear receives | stock file, a Floor, HX Edit |
| 4 | 79 | Duplicate PC Send | 0 = Off, 1 = On | 0 | ask first | changes what connected MIDI gear receives | stock file, a Floor, HX Edit |
| 5 | 135 | Snapshot CC Send | 0 = Off, 1 = On | 0 | ask first | changes what connected MIDI gear receives | stock file, a Floor, HX Edit |

**Footswitches, page 1**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 17 | Stomp Select | 0 = Off, 1 = Touch, 2 = Press, 3 = Touch+Press | 1 | yes |  | stock file, a Floor, HX Edit |
| 2 | 18 | Preset Mode Switches | 0 = 8 Presets, 1 = Preset/Stomp, 2 = Stomp/Preset, 3 = Preset/Snap, 4 = Snap/Preset, 5 = Snap/Stomp, 6 = Stomp/Snap, 7 = 8 Snapshots | 0 | yes |  | stock file, a Floor, HX Edit |
| 3 | 19 | Stomp Mode Switches | 0 = 8 Switches, 1 = 10 Switches | 0 | yes |  | stock file, a Floor, HX Edit |
| 4 | 67 | Snapshot Mode Switches | 0 = Auto Return, 1 = Manual Return | 0 | yes |  | stock file, a Floor, HX Edit |
| 5 | 20 | Up/Down Switches | 0 = Banks, 1 = Presets, 2 = Snapshots | 0 | yes |  | stock file, a Floor, HX Edit |
| 6 | 117 | Swap Up/Down | 0 = Off, 1 = On | 0 | yes |  | stock file, a Floor, HX Edit |

**EXP Pedals, page 1**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 68 | EXP 1 Polarity | 0 = Normal, 1 = Inverted | 0 | ask first | flips a pedal: a volume pedal can jump to full | stock file, a Floor, HX Edit |
| 2 | 69 | EXP 2 Polarity | 0 = Normal, 1 = Inverted | 0 | ask first | flips a pedal: a volume pedal can jump to full | stock file, a Floor, HX Edit |
| 3 | 70 | EXP 3 Polarity | 0 = Normal, 1 = Inverted | 0 | ask first | flips a pedal: a volume pedal can jump to full | stock file, a Floor, HX Edit |
| 4 | 66 | EXP 1 Pedal Position | 0 = Per Snapshot, 1 = Per Preset, 2 = Global | 1 | yes |  | stock file, a Floor, HX Edit |
| 5 | 71 | EXP 2 Pedal Position | 0 = Per Snapshot, 1 = Per Preset, 2 = Global | 1 | yes |  | stock file, a Floor, HX Edit |
| 6 | 72 | EXP 3 Pedal Position | 0 = Per Snapshot, 1 = Per Preset, 2 = Global | 1 | yes |  | stock file, a Floor, HX Edit |

**Displays, page 1**

| Knob | ID | Name | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|
| 1 | 25 | LED Ring Brightness | 0 = Off/Bright, 1 = Dim/Bright | 1 | yes |  | stock file, a Floor, HX Edit |
| 2 | 26 | Tap Tempo LED | 0 = Off, 1 = On | 1 | yes |  | stock file, a Floor, HX Edit |
| 3 | 102 | Pedal Position Display | 0 = Temporary, 1 = Persistent | 0 | yes |  | stock file, a Floor, HX Edit |
| 4 | 126 | Tempo BPM Display | 0 = Temporary, 1 = Persistent | 0 | yes |  | stock file, a Floor, HX Edit |
<!-- /list:menu -->

Auto Impedance (127) defaults to 1, First Enabled. The stock range code (`0x2814ea2c`) gives each setting two values: the one a record
starts with at boot (`+0xc`) and the one a reset writes (`+0x24`, read by the reset routine `0x28150930`). They are equal for every
setting but this one, which starts at 0 and resets to 1. "Default" in this document is the reset value. The test Floor read 1 after each
firmware install on record; which step of an install sets it has not been traced.

## Our settings

On stock firmware these IDs are unused. Our settings themselves are bit fields of the pack words, taken in SETTINGS.md's order, shown under virtual IDs
([SETTINGS.md](SETTINGS.md)). Older builds stored them at 61, 74, 118, 119 and 122; an install copies those once, and
the IDs are not used again.

<!-- list:ours -->
| ID | Name | Values | Default | From a PC | Why | HX Edit's name |
|---|---|---|---|---|---|---|
| 57 | (the settings' marker) | 0x5E7 << 20 (an older build's: plus a bit for each plain ID it used) | 0x5E700000 | no | an install copies an older build's plain values only where its bit is set: a wrong value loses them | `Pedal1Min` |
| 58 | (settings pack word 58) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `Pedal1Max` |
| 59 | (settings pack word 59) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `Pedal2Min` |
| 60 | (the settings' second marker) | 0x5E8 << 19, plus a bit for each feature group a build has set up | 0x2F400000 + the build's groups | no | an older build's plain value is copied only for a group without its bit: a wrong value copies it again | `Pedal2Max` |
| 62 | (settings pack word 62) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `Pedal3Max` |
| 63 | (settings pack word 63) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `Pedal1PWM` |
| 120 | (settings pack word 120) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | none |
| 121 | (settings pack word 121) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | none |
| 123 | (settings pack word 123) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | none |
| 124 | (settings pack word 124) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | none |
| 125 | (settings pack word 125) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | none |
| 129 | (settings pack word 129) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `TapFunction` |
| 130 | (settings pack word 130) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `FS7Function` |
| 131 | (settings pack word 131) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `FS8Function` |
| 132 | (settings pack word 132) | bit 31 0, bits 30..27 0b1010, bits 26..0 the settings' fields (SETTINGS.md) | 0x50000000 | no | change one setting with a read-modify-write of its field (command 24, then 25; SETTINGS.md), never a whole word from an old copy | `P36LastHomeView` |
<!-- /list:ours -->

HX Edit's names for 57 to 60 belong to other Helix models.

## Settings that are not on the Floor's menu

The stock firmware holds these too, for other Helix models, for a Variax guitar, or for itself. Names in brackets are HX Edit's:
the firmware has no label for them. HX Edit's table gives 91 and 92 the same name.

<!-- list:off-menu -->
| ID | Name | HX Edit's name | Type | Values | Default | From a PC | Why | Known from |
|---|---|---|---|---|---|---|---|---|
| 16 | Preset BPM | `TempoPreset` | float | 20 to 240 BPM | 120 | no | belongs to the loaded preset | stock file, a Floor, HX Edit |
| 21 | (FSViewMode) | `FSViewMode` | int | 0 to 3 | 1 | no | the Floor's own bookkeeping | stock file, a Floor, HX Edit |
| 22 | Main LCD Brightness | `DisplayMainBrightness` | int | 0 to 100 | 50 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 23 | Scribble LCD Select | `DisplayScribbleSelect` | int | 0 = 1, 1 = 2, 2 = 3, 3 = 4, 4 = 5, 5 = 6, 6 = 7, 7 = 8, 8 = 9, 9 = 10, 10 = 11, 11 = 12, 12 = EXP 1, 13 = All | 13 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 24 | Scribble LCD Contrast | `DisplayScribbleContrast` | int | 0 to 100 | 50 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 28 | (LastActivePreset) | `LastActivePreset` | int | 0 to 127 | 0 | no | the Floor's own bookkeeping | stock file, a Floor, HX Edit |
| 29 | (LastActiveSetlist) | `LastActiveSetlist` | int | 0 to 7 | 0 | no | the Floor's own bookkeeping | stock file, a Floor, HX Edit |
| 30 | Guitar In-Z | `GuitarInZ` | int | 0 = Auto, 1 = 10k Ohm, 2 = 22k Ohm, 3 = 32k Ohm, 4 = 70k Ohm, 5 = 90k Ohm, 6 = 136k Ohm, 7 = 230k Ohm, 8 = 1M Ohm | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 33 | Variax Settings | `VariaxSetting` | bool | 0 = Per Preset, 1 = Global | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 34 | Global Variax Model | `VariaxGlobalModel` | int | 0 to 60, a Variax model (names not read) | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 35 | Global Variax Volume Knob | `VariaxGlobalVolume` | float | 0 to 10; -0.1 is below the range (probably "no change") | -0.1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 36 | Global Variax Tone Knob | `VariaxGlobalTone` | float | 0 to 10; -0.1 is below the range (probably "no change") | -0.1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 37 | Global Variax Lock Control | `VariaxGlobalLockControls` | int | 0 = Unlocked, 1 = Volume Knob, 2 = Tone Knob, 3 = Pickup Select, 4 = Volume+Tone, 5 = Vol+Tone+PSel, 6 = Vol+PickupSel, 7 = Tone+PickupSel | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 38 | Global Variax Tuning | `VariaxGlobalTuning` | bool | 0 = Don't Force, 1 = Custom | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 39 | Global Variax String 1 | `VariaxGlobalString1` | int | -12 to 12 semitones | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 40 | Global Variax String 2 | `VariaxGlobalString2` | int | -12 to 12 semitones | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 41 | Global Variax String 3 | `VariaxGlobalString3` | int | -12 to 12 semitones | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 42 | Global Variax String 4 | `VariaxGlobalString4` | int | -12 to 12 semitones | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 43 | Global Variax String 5 | `VariaxGlobalString5` | int | -12 to 12 semitones | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 44 | Global Variax String 6 | `VariaxGlobalString6` | int | -12 to 12 semitones | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 45 | Preset Variax Model | `VariaxPresetModel` | int | 0 to 60, a Variax model (names not read) | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 46 | Preset Variax Volume Knob | `VariaxPresetVolume` | float | 0 to 10; -0.1 is below the range (probably "no change") | -0.1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 47 | Preset Variax Tone Knob | `VariaxPresetTone` | float | 0 to 10; -0.1 is below the range (probably "no change") | -0.1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 48 | Preset Variax Lock Control | `VariaxPresetLockControls` | int | 0 = Unlocked, 1 = Volume Knob, 2 = Tone Knob, 3 = Pickup Select, 4 = Volume+Tone, 5 = Vol+Tone+PSel, 6 = Vol+PickupSel, 7 = Tone+PickupSel | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 49 | Preset Variax Tuning | `VariaxPresetTuning` | bool | 0 = Don't Force, 1 = Custom | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 50 | Preset Variax String 1 | `VariaxPresetString1` | int | -12 to 12 semitones | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 51 | Preset Variax String 2 | `VariaxPresetString2` | int | -12 to 12 semitones | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 52 | Preset Variax String 3 | `VariaxPresetString3` | int | -12 to 12 semitones | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 53 | Preset Variax String 4 | `VariaxPresetString4` | int | -12 to 12 semitones | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 54 | Preset Variax String 5 | `VariaxPresetString5` | int | -12 to 12 semitones | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 55 | Preset Variax String 6 | `VariaxPresetString6` | int | -12 to 12 semitones | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 56 | (VariaxPresetModelOrMag) | `VariaxPresetModelOrMag` | bool | 0 to 1 | 0 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 64 | Clock Source | `AudioClockSource` | none | no value | 0 | no | the Floor's own bookkeeping | stock file, a Floor, HX Edit |
| 75 | EXP 2/EXT AMP | `Exp2Mode` | int | 0 = EXP 2 In, 1 = EXT AMP Out | 0 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 78 | (ShurikenStatus) | `ShurikenStatus` | bool | 0 to 1 | 0 | no | the Floor's own bookkeeping | stock file, a Floor, HX Edit |
| 80 | Level Input | `QtrInputLine` | bool | 0 = Instrument, 1 = Line | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 81 | Type Bypass | `BypassType` | bool | 0 = Analog, 1 = DSP | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 82 | Jack EXP1 | `Exp1Jack` | bool | 0 = EXP 1, 1 = Amp 1 | 0 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 83 | Jack EXP2 | `Exp2Jack` | bool | 0 = EXP 2, 1 = Amp 2 | 0 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 84 | Lock Snapsht | `SnapshotLock` | int | 0 = Off, 1 = On | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
| 85 | (TunerOutput) | `TunerOutput` | int | 0 to 9 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 86 | (TunerRefFreq) | `TunerRefFreq` | float | 425 to 455 Hz | 440 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 87 | (TunerOffsets) | `TunerOffsets` | bool | 0 to 1 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 88 | (TunerString1) | `TunerString1` | int | -25 to 25 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 89 | (TunerString2) | `TunerString2` | int | -25 to 25 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 90 | (TunerString3) | `TunerString3` | int | -25 to 25 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 91 | (TunerString4) | `TunerString4` | int | -25 to 25 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 92 | (TunerString4) | `TunerString4` | int | -25 to 25 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 93 | (TunerString5) | `TunerString5` | int | -25 to 25 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 94 | Level Output | `P33OutputLevel` | bool | 0 = Inst, 1 = Line | 0 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 95 | Tip EXP/FS | `P33ExpFsTip` | bool | 0 = EXP 1, 1 = FS4 | 0 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 96 | Ring EXP/FS | `P33ExpFsRing` | bool | 0 = EXP 2, 1 = FS5 | 1 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 97 | Function FS3 | `P33FS3Function` | int | 0 = TAP/Tunr, 1 = Stomp 3, 2 = Bank Up, 3 = Bank Dn, 4 = PresetUp, 5 = PresetDn, 6 = SnpshtUp, 7 = SnpshtDn, 8 = FS Mode>, 9 = <FS Mode, 10 = AllBypas, 11 = TogglEXP | 0 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 98 | Function FS4 | `P33FS4Function` | int | 0 = TAP/Tunr, 1 = Stomp 4, 2 = Bank Up, 3 = Bank Dn, 4 = PresetUp, 5 = PresetDn, 6 = SnpshtUp, 7 = SnpshtDn, 8 = FS Mode>, 9 = <FS Mode, 10 = AllBypas, 11 = TogglEXP | 10 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 99 | Function FS5 | `P33FS5Function` | int | 0 = TAP/Tunr, 1 = Stomp 5, 2 = Bank Up, 3 = Bank Dn, 4 = PresetUp, 5 = PresetDn, 6 = SnpshtUp, 7 = SnpshtDn, 8 = FS Mode>, 9 = <FS Mode, 10 = AllBypas, 11 = TogglEXP | 11 | no | for another Helix model; not in the Floor's menu | stock file, a Floor, HX Edit |
| 100 | (TunerDisplayType) | `TunerDisplayType` | int | 0 to 2 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 101 | (TunerInput) | `TunerInput` | int | 0 to 6 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 105 | Global String Level 1 | `VariaxGlobalStringLevel1` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 106 | Global String Level 2 | `VariaxGlobalStringLevel2` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 107 | Global String Level 3 | `VariaxGlobalStringLevel3` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 108 | Global String Level 4 | `VariaxGlobalStringLevel4` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 109 | Global String Level 5 | `VariaxGlobalStringLevel5` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 110 | Global String Level 6 | `VariaxGlobalStringLevel6` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | not in the Floor's menu, so the player could not see or undo it on the unit; needs a Variax guitar | stock file, a Floor, HX Edit |
| 111 | Preset String Level 1 | `VariaxPresetStringLevel1` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 112 | Preset String Level 2 | `VariaxPresetStringLevel2` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 113 | Preset String Level 3 | `VariaxPresetStringLevel3` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 114 | Preset String Level 4 | `VariaxPresetStringLevel4` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 115 | Preset String Level 5 | `VariaxPresetStringLevel5` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 116 | Preset String Level 6 | `VariaxPresetStringLevel6` | float | 0 to 1 (shown as 0% to 100%) | 1 | no | belongs to the loaded preset; needs a Variax guitar | stock file, a Floor, HX Edit |
| 133 | Trails | `TunerTrails` | int | 0 to 1 | 0 | later | a tuner setting: it has its own screen on the Floor | stock file, a Floor, HX Edit |
| 134 | Guitar Pad | `PresetPad` | int | 0 = Global, 1 = Off, 2 = On | 0 | no | not in the Floor's menu, so the player could not see or undo it on the unit | stock file, a Floor, HX Edit |
<!-- /list:off-menu -->

Spare numbers, which no stock code on the Floor uses. The values are the stock range code's:

<!-- list:spare -->
| ID | HX Edit's name | Type | Values | Default | Known from |
|---|---|---|---|---|---|
<!-- /list:spare -->

## The second store: IDs 150 to 164

Eight settings on Ins/Outs pages 1 and 3 live in a second table (44-byte rows from `0x284e66fc`). **Their ranges are not known**:
the firmware fills them in from its model list when it starts, and our emulator does not get that far. Reading 660
bytes at `0x284e66fc` from a running Floor would settle it. The ones that are not on the menu:

<!-- list:dsp-off-menu -->
| ID | Name | HX Edit's name | Values | Default | Why | Known from |
|---|---|---|---|---|---|---|
| 151 | (AuxSense) | `AuxSense` | 0 or 1 | ? | a state the Floor measures, not a choice | HX Edit |
| 152 | (GuitarSense) | `GuitarSense` | 0 or 1 | ? | a state the Floor measures, not a choice | HX Edit |
| 154 | Return Type | `P33ReturnType` | not known | 1 | for another Helix model; not in the Floor's menu | stock file (label), HX Edit |
| 155 | Link Amp/Cab | none | not known | ? | not in the Floor's menu, so the player could not see or undo it on the unit | stock file (label) |
| 157 | (MasterVolState) | `MasterVolState` | a level (the volume knob's position) | ? | a state the Floor measures, not a choice | HX Edit |
| 162 | (XLRJackSelect) | `XLRJackSelect` | 0 or 1 | ? | a state the Floor measures, not a choice | HX Edit |
| 163 | (QtrInchJackSelect) | `QtrInchJackSelect` | 0 or 1 | ? | a state the Floor measures, not a choice | HX Edit |
<!-- /list:dsp-off-menu -->

## The Global EQ: IDs 190 to 203

Store at `0x284e6990`. The ranges come from TonePush and were not checked against the Floor's code.

<!-- list:eq -->
| ID | Name | Values | Default | Known from |
|---|---|---|---|---|
| 190 | Low Freq | 20 to 500 Hz | 110 | HX Edit (name, default), TonePush (range) |
| 191 | Low Q | 0.1 to 10 | 0.707 | HX Edit (name, default), TonePush (range) |
| 192 | Low Gain | -12 to 12 dB | 0 | HX Edit (name, default), TonePush (range) |
| 193 | Mid Freq | 200 to 5000 Hz | 2000 | HX Edit (name, default), TonePush (range) |
| 194 | Mid Q | 0.1 to 10 | 0.707 | HX Edit (name, default), TonePush (range) |
| 195 | Mid Gain | -12 to 12 dB | 0 | HX Edit (name, default), TonePush (range) |
| 196 | High Freq | 1000 to 20000 Hz | 8000 | HX Edit (name, default), TonePush (range) |
| 197 | High Q | 0.1 to 10 | 0.707 | HX Edit (name, default), TonePush (range) |
| 198 | High Gain | -12 to 12 dB | 0 | HX Edit (name, default), TonePush (range) |
| 199 | Low Cut | 19.9 to 500 Hz (19.9 = off) | 19.9 | HX Edit (name, default), TonePush (range) |
| 200 | High Cut | 1000 to 20100 Hz (20100 = off) | 20100 | HX Edit (name, default), TonePush (range) |
| 201 | Level | not known | 0 | HX Edit (name, default) |
| 202 | Apply | not known | 3 | HX Edit (name, default) |
| 203 | Bypass | a switch (TonePush shows it as Global EQ Off / On) | 0 | HX Edit (name, default) |
<!-- /list:eq -->

## Powercab and DT25/50 (L6 LINK): IDs 250 to 381

Store at `0x284e6bf8`. Only of use with one of those on L6 LINK. Values and defaults have not been listed.

<details>
<summary>The 132 labels</summary>

<!-- list:l6link -->
| ID | Name |
|---|---|
| 250 | Powercab Remote |
| 251 | Speaker Select |
| 252 | Powercab Mode |
| 253 | Flat Voicing |
| 254 | Speaker 1 Type |
| 255 | Speaker 1 DI mic |
| 256 | Speaker 1 Mic Dist |
| 257 | Speaker 1 User IR |
| 258 | Speaker 1 Low Cut |
| 259 | Speaker 1 Hi Cut |
| 260 | Speaker 1 Flat Level |
| 261 | Speaker 1 Level |
| 262 | Speaker 1 IR Level |
| 263 | Speaker 1 Color |
| 264 | Powercab Mode |
| 265 | Flat Voicing |
| 266 | Speaker 2 Type |
| 267 | Speaker 2 DI mic |
| 268 | Speaker 2 Mic Dist |
| 269 | Speaker 2 User IR |
| 270 | Speaker 2 Low Cut |
| 271 | Speaker 2 Hi Cut |
| 272 | Speaker 2 Flat Level |
| 273 | Speaker 2 Level |
| 274 | Speaker 2 IR Level |
| 275 | Speaker 2 Color |
| 276 | Powercab Mode |
| 277 | Flat Voicing |
| 278 | Speaker 1+2 Type |
| 279 | Speaker 1+2 DI mic |
| 280 | Speaker 1+2 Mic Dist |
| 281 | Speaker 1+2 User IR |
| 282 | Speaker 1+2 Low Cut |
| 283 | Speaker 1+2 Hi Cut |
| 284 | Speaker 1+2 Flat Level |
| 285 | Speaker 1+2 Level |
| 286 | Speaker 1+2 IR Level |
| 287 | Speaker 1+2 Color |
| 288 | Powercab Mode |
| 289 | Flat Voicing |
| 290 | Speaker 1 Type |
| 291 | Speaker 1 DI mic |
| 292 | Speaker 1 Mic Dist |
| 293 | Speaker 1 User IR |
| 294 | Speaker 1 Low Cut |
| 295 | Speaker 1 Hi Cut |
| 296 | Speaker 1 Flat Level |
| 297 | Speaker 1 Level |
| 298 | Speaker 1 IR Level |
| 299 | Speaker 1 Color |
| 300 | Powercab Mode |
| 301 | Flat Voicing |
| 302 | Speaker 2 Type |
| 303 | Speaker 2 DI mic |
| 304 | Speaker 2 Mic Dist |
| 305 | Speaker 2 User IR |
| 306 | Speaker 2 Low Cut |
| 307 | Speaker 2 Hi Cut |
| 308 | Speaker 2 Flat Level |
| 309 | Speaker 2 Level |
| 310 | Speaker 2 IR Level |
| 311 | Speaker 2 Color |
| 312 | Powercab Mode |
| 313 | Flat Voicing |
| 314 | Speaker 1+2 Type |
| 315 | Speaker 1+2 DI mic |
| 316 | Speaker 1+2 Mic Dist |
| 317 | Speaker 1+2 User IR |
| 318 | Speaker 1+2 Low Cut |
| 319 | Speaker 1+2 Hi Cut |
| 320 | Speaker 1+2 Flat Level |
| 321 | Speaker 1+2 Level |
| 322 | Speaker 1+2 IR Level |
| 323 | Speaker 1+2 Color |
| 324 | DT 25/50 Remote |
| 325 | DT Select |
| 326 | DT 1 Channel |
| 327 | DT 1 Topology |
| 328 | DT 1 Power Amp |
| 329 | DT 1 Tube Config |
| 330 | DT 1 Reverb |
| 331 | DT 1 Rev Mix |
| 332 | DT 1 12AX7 Boost |
| 333 | DT 1 Feedbk Cap |
| 334 | DT 1 B+ Voltage |
| 335 | DT 2 Channel |
| 336 | DT 2 Topology |
| 337 | DT 2 Power Amp |
| 338 | DT 2 Tube Config |
| 339 | DT 2 Reverb |
| 340 | DT 2 Rev Mix |
| 341 | DT 2 12AX7 Boost |
| 342 | DT 2 Feedbk Cap |
| 343 | DT 2 B+ Voltage |
| 344 | DT 1+2 Channel |
| 345 | DT 1+2 Topology |
| 346 | DT 1+2 Power Amp |
| 347 | DT 1+2 Tube Config |
| 348 | DT 1+2 Reverb |
| 349 | DT 1+2 Rev Mix |
| 350 | DT 1+2 12AX7 Boost |
| 351 | DT 1+2 Feedbk Cap |
| 352 | DT 1+2 B+ Voltage |
| 353 | DT 1 Channel |
| 354 | DT 1 Topology |
| 355 | DT 1 Power Amp |
| 356 | DT 1 Tube Config |
| 357 | DT 1 Reverb |
| 358 | DT 1 Rev Mix |
| 359 | DT 1 12AX7 Boost |
| 360 | DT 1 Feedbk Cap |
| 361 | DT 1 B+ Voltage |
| 362 | DT 2 Channel |
| 363 | DT 2 Topology |
| 364 | DT 2 Power Amp |
| 365 | DT 2 Tube Config |
| 366 | DT 2 Reverb |
| 367 | DT 2 Rev Mix |
| 368 | DT 2 12AX7 Boost |
| 369 | DT 2 Feedbk Cap |
| 370 | DT 2 B+ Voltage |
| 371 | DT 1+2 Channel |
| 372 | DT 1+2 Topology |
| 373 | DT 1+2 Power Amp |
| 374 | DT 1+2 Tube Config |
| 375 | DT 1+2 Reverb |
| 376 | DT 1+2 Rev Mix |
| 377 | DT 1+2 12AX7 Boost |
| 378 | DT 1+2 Feedbk Cap |
| 379 | DT 1+2 B+ Voltage |
| 380 | Speaker Select |
| 381 | DT Select |
<!-- /list:l6link -->

</details>

## Still not known

| Question | How to find out |
|---|---|
| The ranges of the eight menu settings in the second store | Read 660 bytes at `0x284e66fc` on a Floor (reading only) |
| What a Sample Rate change does to a running USB link | Try it on a Floor |
| How long after a change the settings are saved, and whether a power cut in between loses it | [FIRMWARE_MAP_UNKNOWNS.md](FIRMWARE_MAP_UNKNOWNS.md), question 11 |
| Which step of an install sets Auto Impedance to 1 | Read the table on a Floor right after "Restore Global Settings" |
| What restoring a stock backup does on a Floor that runs our firmware | Try it, with the settings noted first |
