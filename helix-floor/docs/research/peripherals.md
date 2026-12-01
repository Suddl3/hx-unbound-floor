# Peripherals: L6 Link, Variax, Global EQ, digital audio I/O, favorites, tempo

How firmware 3.80.0 drives the devices and side features around the signal chain: Line 6 amps and speakers on the
L6 Link jack, a Variax guitar on the VDI jack, the Global EQ, the S/PDIF and AES/EBU output, the favorites store and
the tempo inspector. All of it comes from offline static reads of Entry 0 (the ARM main program); nothing here has
been tried on a unit yet. Settings IDs, the setter `0x2814f448` and the write call `0x28150914` are described in
[global_settings.md](global_settings.md); the screens and layers in [ui.md](ui.md); the MIDI ports and channel
objects in [midi.md](midi.md). Every setting write carries a **source** number; this note names the ones each
feature uses, because several features decide what to do from it.

## At a glance

A knob turned on a Powercab, and a Powercab setting changed on the Floor:

```mermaid
flowchart TD
    unit["Powercab or DT unit"] -->|"UART 3"| rx["l6LinkBC rx 0x10006b44<br/>MIDI byte parser, 4-slot ring"]
    rx --> task["l6Link task 0x100073a4"]
    task -->|"event 1: knob moved"| app["app handler 0x280c59a0"]
    app -->|"write with source 0x10"| set["setter 0x2814f448"]
    ui["Floor UI or editor"] -->|"other sources"| set
    set -->|"source 0x10: stop here"| stop["no echo"]
    set -->|"other sources"| push["push 0x280c44fc Powercab<br/>or 0x280c5480 DT"]
    push --> sx["each parameter's send function<br/>Line 6 SysEx, packer 0x1000777c"]
    sx --> port["digitalAudioIo 0x1000967c<br/>stream port 0x212"]
    port --> unit
```

## Key facts

### L6 Link

- **What it does.** [verified offline] Remote control of Powercab Plus (product byte `0x23`) and DT25 / DT50
  (`0x15`) units on the L6 Link jack: the Floor holds their settings, pushes them out, and takes in knob moves made
  on the units. A third product, `0x18`, is enumerated and given an address, but no setting drives it; what it is
  is open.
- **The three settings per family.** [verified offline] All in the store `0x284e6bf8` (IDs `0xfa..0x17d`, labels
  `0x28096080 + (id - 0xfa) * 27`):
  - **Remote**: `0xfa` Powercab Remote and `0x144` DT Remote, each Off / Per Preset / Global.
  - **Select** (which unit a change goes to: unit 1, unit 2 or both linked): Powercab `0xfb` (Global) / `0x17c`
    (Per Preset); DT `0x145` / `0x17d`.
  - **Parameters**, in 3 groups (unit 1, unit 2, 1+2 linked): Powercab 12 per group (Mode, Speaker Type, Level and
    so on), per preset `0xfc..0x11f`, global `0x120..0x143` (per preset + `0x24`); DT 9 per group (Channel,
    Topology, Power Amp and so on), per preset `0x146..0x160`, global `0x161..0x17b` (+ `0x1b`).
  - `0x280c4490` returns the Powercab Mode of the active set (`0xfc` for Per Preset, `0x120` for Global), 0 when
    Remote is Off. The per-preset IDs are saved in the preset: the preset-scope list `0x280fef58`, read by the preset
    serializer, holds them (and the Variax per-preset IDs).
- **Hardware path.** [verified offline unless tagged]
  - Receive: `0x10006ca4` opens UART 3; the rx task `0x10006b44` passes the bytes through the shared MIDI byte
    parser `0x10006f28` into a 4-slot ring `0x285a3410` (read with `0x10006c04`). A watchdog task `0x10006ac0`
    calls `0x10007379` with 0 after 650 ms without bytes and with 1 when they resume [inferred: the polarity];
    `0x10007379` clears the unit list and calls the digital I/O override `0x10009850` (below).
  - Send: Line 6 SysEx (`F0 00 01 0C ...`), packed into words by `0x1000777c` and written by digitalAudioIo
    `0x1000967c` to message-stream port `0x212`. That the far end carries it inside the AES stream is [inferred].
    DT parameter writes use `0x10007a30`, product `0x18` writes `0x10008c38`, the address announce `0x10007800`.
  - `0x1000792c(app callback)` brings up digitalAudioIo and the receiver and starts the task `0x100073a4`. That task
    decodes the discovery message (up to 4 units, address, product and subtype each), fills the driver table, and
    after a 2 s timer calls the app with event 0 ("topology"). CCs from a unit's address go to that unit's rx
    function (DT: `0x10007ad4`) and then to the app as event 1.
  - Driver table `0x28082540`: 4 unit records of `0x18` bytes from `+0x18` (`+0` send, `+4` rx, `+8` app record,
    `+0x10` address, `+0x11` product, `+0x12` subtype, `+0x14` present), count at `+0x78`, app callback at `+0x140`.
    Getters: count `0x10007858`, by index `0x100078a4`, by address `0x100078c8`.
- **App object.** [verified offline] `0x280836dc` (`0x1630` bytes, getter `0x280c44f4`): DT records 4 x `0x1bc` at
  `+0`, product-`0x18` records 4 x `0x88` at `+0x6f0`, Powercab records 4 x `0x348` at `+0x910`. Each record starts
  with the driver unit pointer, then `0x2c`-byte parameter objects `{+0 type, +4 value, +0xc min, +0x14 max, +0x20
  send, +0x24 set, +0x28 wire code}`. Init `0x280c61d8`, called from the boot sequence at `0x28115a42`.
  - The event handler `0x280c59a0`: event 0 gives each unit an L6 address (table `0x280836cc`) and pushes every DT
    and Powercab setting; event 1 (a knob moved on a unit) writes the matching setting with `0x28150914`, source
    `0x10` (for a Powercab also mirrored into the other groups when Select is "1+2 linked").
  - The setter sends changes of `0xfa..0x143` through `0x280c44fc` and of `0x144..0x17d` through `0x280c5480`; both
    read the value from the store, pick the units (Select, unit subtype) and call each parameter's send function.
- **The source-0x10 rule.** [verified offline] Source `0x10` marks a change that came from a unit; the setter does
  not send it back to the link. A feature that writes an L6 setting must use another source, or the units never see
  the change.

### Variax

- **Port.** [verified offline] The VDI jack is MIDI port-mask value 4 (bit 2; see midi.md). The driver
  (`0x10009528`) opens message-stream port `0x113` with an rx task `0x100091ec`: packet type 1 is the connection
  status (on connect it sends a short Line 6 message and calls the status callback), type 3 MIDI bytes, which go
  through the shared parser to midiManager's Variax receive `0x28110188`. Sends: raw `0x10009068`, Line 6 SysEx
  `0x100090c4`. Connected flag: `0x100094f4`.
- **Channels.** [verified offline] App init `0x2809e180` sets up an input channel `0x28196dd4` on USB + Variax (USB
  receive `+0x1c` = `0x2809d884`, Variax receive `+0x28` = `0x2809d358`), an output `0x28196e0c` to the guitar and
  an output `0x28196e48` to USB. If a guitar is up it sends identity and status queries.
- **Bridge for Workbench.** [verified offline] The guitar's CC and PC are copied to USB on MIDI channel 16, and USB
  channel 16 goes to the guitar on channel 1. The Floor answers a USB identity request on the guitar's behalf, and
  Line 6 SysEx of family `07` passes both ways.
- **From the guitar.** [verified offline] CC 7 / CC 79 set the Volume / Tone knob settings unless Lock Control locks
  that knob; PC n below 60 sets Model to n + 1; replies fill the state block (model name, device info, identity)
  and setting `0x4e`.
- **Settings and how they are sent.** [verified offline] `0x21` Variax Settings picks Per Preset or Global for the
  pairs below. A change whose source is 4 (it came from the guitar) is not sent back. Every CC and PC sent is also
  mirrored to USB.

| Setting (global / per preset) | Sent to the guitar as |
|---|---|
| Model `0x22` / `0x2d` | Program Change (`0x2809dae0`) |
| Volume Knob `0x23` / `0x2e` | CC 7 (`0x2809dc0c`) |
| Tone Knob `0x24` / `0x2f` | CC 79 (`0x2809db90`) |
| Lock Control `0x25` / `0x30` | Line 6 SysEx 'R' lock commands for volume, tone, pickup select (`0x2809dc88`) |
| Tuning `0x26` / `0x31`, strings 1-6 `0x27..0x2c` / `0x32..0x37` | 'R' sub 4 (`0x2809dd20`) |
| String Level 1-6 `0x69..0x6e` / `0x6f..0x74` | `7F 05` (`0x2809de7c`) |
| `0x38` (per preset, no label) | 'R' sub 5 (`0x2809da6c`) |
| `0x4e` | not sent: set from the guitar's reply (Variax present and type) |

- The 'R' commands (locks, tuning, `0x38`) are sent only to a newer guitar: identity model id 5 and version
  `"0180"` or later [verified offline].
- **State.** [verified offline] `0x28196e84`: `+0` connected, `+1` name, `+0x14` model name (shown as the value
  text of Model), `+0x60..` identity (`+0x65` model, `+0x67` version). Cleared by `0x2809d740`; `0x2809da44` syncs
  the connected flag and returns it. Listeners on `0x28196dc4` hear `0x4e` changes. The editor reads `0x4e` and the
  model name through commands `0x64` / `0x65` ([editor_protocol.md](editor_protocol.md)).
- **Input source.** The input-source setter `0x28118c88` sends driver command `0x10009388(1)` for Multi, Variax and
  Variax Magnetics and `(0)` for S/PDIF [verified offline]; that it selects the digital input is [inferred].

### Global EQ

- **Settings.** [verified offline] `0xbe..0xca` are the 13 knobs (Low Freq, Low Q, Low Gain, the same for Mid and
  High, Low Cut, High Cut, Level, Apply EQ; labels `0x28082b0c`); `0xcb` (no label) is on/off. Store `0x284e6990`:
  14 records of `0x2c` bytes, `{+0 DSP parameter id, +4 type, +8 value, +0xc..+0x2b the DSP's parameter info,
  +0x1c the handle used for writes}`; the on/off value is the word at `0x284e6990 + 0x244`.
- **DSP side.** [verified offline] At boot `0x28151070` finds two blocks under DSP root slot 1, models `0x1069` and
  `0x106a` (pointers `0x284e9620` / `0x284e9624`), looks up each band's parameter (ids table `0x281517cc`) and reads
  the current values back. Band writes go to both blocks; Apply EQ goes to root parameter `0x107c` and on/off to
  `0x107b`. FINDINGS.md names the two blocks for the unbalanced and XLR outputs; which id is which is [inferred].
- **Saving.** [verified offline] The setter marks the dirty byte `0x284e80a4`; the save worker `0x2814f14c` writes
  the store with `0x280fa730`. That it is Globals file 0 is [inferred] (the boot reads file 0 and re-reads the DSP
  if that fails).
- **API.** [verified offline] On/off read `0x281506ac(&byte)`; write `0x281506d4(on)` (sets the DSP parameter,
  marks dirty, posts change id `0xcb` through `0x2813b360`); reset all bands `0x28150b44(core, source)`; reset one
  setting `0x28150930(core, id, source)` (works for any store). The home title bar shows an icon while `0xcb` is 1,
  and a BYPASS hold toggles it through this pair [inferred] ([ui.md](ui.md)).
- **Screens.** [verified offline] View 7 (data `0x28188710`, init `0x280c2c0c`) is a static picture, the title and
  an "on" icon; no curve is drawn. The knobs are layer 8 (handler `0x280c2a14`): turns write through `0x28150914`
  with source 1; 6 / 7 page; a knob press resets that knob; BYPASS (4) release toggles on/off; Action (5) leads to
  "Reset Global EQ?", which resets every band and turns the EQ off.
- **Free knob slots.** [verified offline] The page table `0x280835c4` is u16[3][6]: page 0 = `0xbe..0xc3`, page 1 =
  `0xc4..0xc9`, page 2 = `0xca` and five empty slots (`0x17e`). The repaint and the turn handler accept only IDs
  below `0xcb`, so a new knob there needs that compare changed too [inferred].

### Digital audio I/O

- **Driver.** [verified offline] State `0x28082684`: `+0` sample-rate code, `+1` output mode (2 or 3), `+0x3f8` the
  L6 Link override flag. It talks to message-stream port `0x212` (opened by `0x100098a4`; a DSP B link channel by
  the channel numbering [inferred]) with one-word commands (`0x1000961c`): 1 / 2 / 3 enable or disable an output
  path, 4 the rate code, 5 a data block (used only by L6 Link). Which path number is which connector is [inferred].
- **Settings.** [verified offline] 6 Digital Output: S/PDIF -> `0x100097a8(2)`, AES/EBU -> `(3)`. 7 Sample Rate:
  44.1 / 48 / 88.2 / 96 kHz -> `0x10009778(0..3)`, which disables the path, sets the rate and enables it again.
- **The 96 kHz rule.** [verified offline] `0x10009850(1)` forces rate code 3 (96 kHz) and switches the paths for the
  link; `(0)` restores the stored rate and output. While the override flag is set, the two settings above only
  store their value. L6 Link's state callback calls it; that it is on while a unit is linked is [inferred, from the
  watchdog polarity].

### Favorites

- **Store.** [verified offline] 128 entries of `0x150` bytes (`0xa808` bytes in all, count at `+0xa800`) in the
  rJFS Favorites store; getter `0x280b2dd8` opens it if needed. Every change rewrites the whole file (`0x280b2e34`).
- **Entry.** `+1` name (17 characters), `+0x12` footswitch (`0xff` none), `+0x13` its colour, `+0x14` and `+0x20`
  two controller assignments (12 bytes each), `+0x2c` a `0x122`-byte copy of the block (kind 6 or 7 only).
- **API.** [verified offline] Apply a favorite to a block position: `0x280b2c54(model, idx, pos)`; it loads the
  block (a separate path for Looper) and then restores the favorite's footswitch, colour and controller assignments
  (`0x280b224c`). "Which favorite is this block": `0x280b2a38(model, pos, match)` (parameters compared within
  1e-6); the home view and model browser use it to preselect. Add from a block `0x280b1d30`, delete `0x280b1ed8`,
  swap `0x280b200c`, rename `0x280b1f94`, count `0x280b20f0`, entry `0x280b234c`. The editor and librarian commands
  that call these are in [editor_protocol.md](editor_protocol.md).

### Tempo inspector

- [verified offline] Layer 10 (data `0x2818f644`, handler `0x280ddf50`). Knobs 3..6 are setting 13 Receive MIDI
  Clock, 76 Send MIDI Clock, 14 Tempo Select and the BPM (16 Preset BPM, or 15 Global BPM when Tempo Select is
  Global). Turns write through `0x28150914` with source 7. While the mode flag `0x2818a32c` is set, Tempo Select and
  BPM show "External" and ignore turns. It closes itself after a 200-tick countdown [inferred]. Setting the BPM
  from a feature is in [snapshots.md](snapshots.md).

## Hook points

- **L6 Link:** wrap the app callback slot `0x28082680` to see every knob move on a unit; push a setting with
  `0x280c44fc` / `0x280c5480`; send any Line 6 SysEx on the link with `0x1000777c`; list units from `0x28082540`.
- **Variax:** send to the guitar with `0x281111ac(0x28196e0c, ch, cc, value)`, `0x281111ec` (PC) or `0x28110ef0`
  (SysEx); wrap the receive pointers in `0x28196dd4` (`+0x28` guitar, `+0x1c` USB) to watch or filter.
- **Global EQ:** `0x281506d4` turns it on or off from any source (a footswitch, a MIDI CC); the setter is the single
  path to the DSP for `0xbe..0xcb`.
- **Favorites:** `0x280b2c54` is the one "drop favorite on position" call.

## Open questions

1. What L6 product `0x18` is, the per-parameter DT wire codes, and whether the link output rides in the AES stream.
   A capture of the link with a Powercab or DT attached.
2. The watchdog's polarity (which argument means "link silent") and so exactly when the 96 kHz override is on, and
   what the Variax driver's second mode command `0x10009418` does. A static read of their callers, then a read-only
   look at `0x28082684` with and without a unit on the link.
3. The name of Variax setting `0x38` ('R' sub 5). A Variax on the VDI jack, or HX Edit's label for it.
4. Which Global EQ block (`0x1069` / `0x106a`) feeds which output. A read-only look at the DSP blocks while changing
   one band, or measuring the two outputs.
5. The exact offsets of the second model inside a favorite's block copy (dual blocks). An HX Edit favorite export
   or a read-only look at an entry.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x10006ac0` | l6LinkBC_watchdog | H | Every 100 ms: no bytes for 650 ms -> cb(0); bytes again -> cb(1); cb pointer 0x10083f0c |
| `0x10006b44` | l6LinkBC_rxTask | H | UART 3 bytes -> MIDI byte parser 0x10006f28 -> ring 0x285a3410 (4 x 0x50 B), signals semaphore 0x10084320 |
| `0x10006c04` | l6LinkBC_read | H | (msg, buf, size) next message from the ring; SysEx payload copied to buf |
| `0x10006ca4` | l6LinkBC_init | H | Opens UART 3, starts rx task 0x10006b45 (prio 0x41) and watchdog 0x10006ac1 (prio 0xf) |
| `0x10006f28` | midi_parseByte | M | Running-status byte parser used by the DIN rx task (returns 1 when a message is complete); body not read in full |
| `0x10007378` | l6Link_onLinkState | M | Watchdog callback: clears device list (0x100072e8) and calls 0x10009850; argument 0 = link silent, 1 = bytes resume (polarity M) |
| `0x100073a4` | l6Link_rxTask | H | Task (prio 0x3d): reads link messages, handles Line 6 discovery SysEx (7F 7F 20 n), routes device CCs to the unit rx fn and app event 1 |
| `0x1000777c` | l6Link_sendSysex | H | (bytes, len) packs bytes big-endian into words at 0x28082614 and writes them with header 0x4084xxxx via digitalAudioIo 0x1000967c |
| `0x10007800` | l6Link_announceAddress | H | Sends a fixed 8-byte message carrying the unit address via digitalAudioIo |
| `0x10007858` | l6Link_deviceCount | H | Returns connected unit count (0x28082540+0x78) |
| `0x100078a4` | l6Link_deviceByIndex | H | (i, &dev) device record 0x28082540+(i+1)*0x18 |
| `0x100078c8` | l6Link_deviceByAddress | H | (addr, &dev) device whose +0x10 equals addr |
| `0x1000792c` | l6Link_init | H | (app cb) brings up digitalAudioIo (0x100098a4) and l6LinkBC, starts task 0x100073a5, stores cb at 0x28082540+0x140 |
| `0x10007a30` | l6LinkDt_sendParam | H | (code, b, value, dev) Line 6 SysEx cmd 0x63 to a DT unit, value split 7-bit |
| `0x10007ad4` | l6LinkDt_onCc | H | DT rx: CC 0x12/0x13/0x49/0x4b/0x4d from a unit update the matching DT param object (clamped) |
| `0x10008c38` | l6LinkT18_sendParam | H | Line 6 SysEx cmd 0x73 to a product-0x18 unit |
| `0x10009068` | variaxDrv_sendRaw | H | Encodes a message and sends it (header type 2) |
| `0x100090c4` | variaxDrv_sendSysex | H | Sends F0 00 01 0C + payload + F7 (header type 2) |
| `0x100091ec` | variaxDrv_rxTask | H | Packet type 1 = connection status (sends 07 00 2A 01 on connect, calls status cb); type 3 = MIDI bytes -> parser -> message cb |
| `0x10009388` | variaxDrv_setMode4 | M | Header-4 command n<3; input-source setter sends 1 for Multi/Variax/Variax Magnetics, 0 for S/PDIF (likely digital-in source select) |
| `0x10009418` | variaxDrv_setMode6 | M | Header-6 command n<2; boot sends 1, input-source changes send 0; meaning open |
| `0x100094f4` | variaxDrv_isConnected | H | Returns connected byte 0x1008474c |
| `0x10009528` | variaxDrv_init | H | Opens message-stream port 0x113, starts rx task 0x100091ed (prio 0x3d) |
| `0x1000961c` | digitalAudioIo_sendCmd | H | sends {cmd<<24/1, value}: cmd 4 = rate code, cmd 1/2/3 = path enable 1 / disable 0 |
| `0x1000967c` | digitalAudioIo_sendBlock | H | sends cmd 5 data block (optional leading word); used by the L6 Link driver |
| `0x10009778` | digitalAudioIo_setRate | H | setting 7 Sample Rate (0 44.1, 1 48, 2 88.2, 3 96 kHz): disable path, set rate, enable path (skipped while L6 Link override) |
| `0x100097a8` | digitalAudioIo_setOutput | H | setting 6 Digital Output: 2 = S/PDIF, 3 = AES/EBU; re-sends path enables and rate |
| `0x10009850` | digitalAudioIo_l6LinkOverride | H | on: path 2 off, rate code 3, path 1 on; off: back to stored rate/path |
| `0x100098a4` | digitalAudioIo_open | H | opens the message stream on channel 0x212 (DSP B family, M); called by l6Link init 0x1000792c |
| `0x28082540` | g_l6Link | H | Driver state: device records 4 x 0x18 at +0x18 (+0 send fn, +4 rx fn, +8 app record, +0x10 address, +0x11 product, +0x12 subtype, +0x14 present), +0x78 count, +0x140 app ... |
| `0x28082684` | g_digitalAudioIo | H | driver state: +0 rate code, +1 output mode 2/3, +4 stream port, +0x1e4 port ptr, +0x3f8 L6 Link override, +0x3f9 open |
| `0x28082b0c` | globalEQ_labels | H | 13 x 27 B labels for 0xbe..0xca (Low Freq .. Apply EQ) |
| `0x280835c4` | globalEQ_pageTable | H | u16\[3\]\[6\] setting IDs per Global EQ inspector page; 0x17e = empty |
| `0x280836cc` | l6app_addressTable | H | u8\[4\]\[4\] L6 address per unit by unit count: {3},{1,2},{1,3,2},{1,1,2,2} |
| `0x280836dc` | g_l6app | H | appL6Link object 0x1630 B: DT records 4x0x1bc at +0, product-0x18 records 4x0x88 at +0x6f0, Powercab records 4x0x348 at +0x910 |
| `0x28096080` | l6_settingLabels | H | Long labels for setting IDs 0xfa..0x17d, 27 B each (Powercab Remote .. DT Select) |
| `0x2809d358` | variax_onGuitarMsg | H | Rx from the Variax port: mirror CC/PC/Line 6 SysEx to USB ch 16, parse name/model/info/'R' replies, answer identity request |
| `0x2809d740` | variax_clearState | H | Resets the Variax state block 0x28196e84 |
| `0x2809d884` | variax_onUsbMsg | H | Rx from USB: CC/PC on ch 16 forwarded to the guitar on ch 1, identity request answered for the guitar, Line 6 family-07 SysEx forwarded |
| `0x2809da44` | variax_isConnected | H | Syncs state +0 with driver connected byte, clears state on drop; returns connected |
| `0x2809da6c` | variax_sendR5 | M | 'R' sub 5 with the value of setting 0x38 (Off/On, unlabelled; also called by presetSerializer) |
| `0x2809dae0` | variax_sendModel | H | PC to the guitar (and USB mirror) then two short queries |
| `0x2809db90` | variax_sendTone | H | CC 79 to the guitar and USB mirror |
| `0x2809dc0c` | variax_sendVolume | H | CC 7 to the guitar and USB mirror |
| `0x2809dc88` | variax_sendLocks | H | Lock Control value 1..7 -> three 'R' commands (sub 3 volume, 2 tone, 1 pickup select; 0 = locked) from tables 0x2809e3e8/3f0/3f8 |
| `0x2809dd20` | variax_sendTuning | H | Six custom string tunings as 'R' sub 4 SysEx (newer guitars only) |
| `0x2809de7c` | variax_sendStringLevels | H | Six string levels (float x 0x7ffffe, nibble split) as cmd 7F 05 SysEx |
| `0x2809e180` | variax_appInit | H | Sets up input channel 0x28196dd4 (USB+Variax rx), outputs 0x28196e0c (Variax) and 0x28196e48 (USB), sends start-up queries if a guitar is up |
| `0x280b1d30` | favorites_addFromBlock | H | copies a block (HelixCore_281384b0, 0x122 B) plus its footswitch and two controller assignments into entry idx, saves |
| `0x280b1ed8` | favorites_delete | H | removes an entry, shifts, saves, notifies |
| `0x280b1f94` | favorites_rename | H | writes name, saves, notifies the editor (0x28104ba0) |
| `0x280b200c` | favorites_swap | H | swaps two entries, saves, notifies |
| `0x280b20f0` | favorites_count | H | count at model+0xa800 (max 128) |
| `0x280b224c` | favorites_restoreAssigns | H | reapplies the favorite's footswitch, colour and controller assignments to a position |
| `0x280b234c` | favorites_entry | H | model + idx*0x150 |
| `0x280b2a38` | favorites_indexOfPosition | H | returns the favorite index linked to a block position, optionally re-matching via 0x280b2648 |
| `0x280b2c54` | favorites_applyToPosition | H | (model, idx, pos) loads the favorite into a block position (HelixCoreExtensions_28147dc8, Looper category via _28147e94) and restores its assignments |
| `0x280b2dd8` | favorites_get | H | opens the Favorites rJFS store if needed and returns the 0xa808 B model (0x28198530 + handle+0x4c) |
| `0x280b2e34` | favorites_save | H | writes the whole 0xa808 B model to the store |
| `0x280c2a14` | globalEQInsp_handler | H | layer 8 show/hide: registers encoder (0x280c235c) and button (0x280c27b8) listeners, sets up panel, reads on/off |
| `0x280c2c0c` | globalEQView_init | H | view 2: static image 0x1b0, "Global EQ" title, on-icon 0x1af at (0x307,0xf) |
| `0x280c4490` | l6app_activePowercabMode | H | Reads setting 0xfa (Powercab Remote); returns setting 0xfc (Per Preset) or 0x120 (Global) Powercab Mode, 0 when Off |
| `0x280c44f4` | l6app_getObject | H | Returns the appL6Link object 0x280836dc |
| `0x280c44fc` | l6app_pushPowercabSetting | H | (obj, id, src, dev) Powercab setting 0xfa..0x143 changed: picks units by Speaker Select (0xfb/0x17c) and unit subtype, calls each param's send fn; 0xfc/0x120 re-push the ... |
| `0x280c5480` | l6app_pushDtSetting | H | (obj, id, src, dev) DT setting 0x144..0x17d changed: honours DT Remote 0x144 and DT Select 0x145, sends to matching DT units |
| `0x280c59a0` | l6app_onLinkEvent | H | Driver event callback: event 0 = re-enumerate units (address table 0x280836cc) and push all settings; event 1 = knob moved on a unit -> setting write 0x28150914 with ... |
| `0x280c61d8` | l6app_init | H | (obj) memset 0x1630 B and l6Link_init(0x280c59a1); called from boot sequence at 0x28115a42 |
| `0x280ddf50` | tempoInsp_handler | H | layer 10 show/hide: listeners for buttons (0x280ddcdc), knobs (0x280ddedc), tick (0x280ddac4); knobs 3..6 = settings 13, 76, 14, 15/16 |
| `0x280fef58` | presetScopeSettingIds | H | u16 list of settings saved per preset: 0x10, 0x2d..0x38, 0x1e, 0x6f..0x74, 0xfc..0x11f, 0x146..0x160, 0x17c, 0x17d, 0x86 |
| `0x281111ac` | midiCh_sendCC | H | (chan, ch, cc, val) builds type-3 message and sends; 0x281111ec (chan, ch, prog) sends Program Change; 0x28111228 (chan, code) MMC (switch not read: M) |
| `0x28118c88` | dspflow_setInputSource | H | (.., path, source<=16) sets an input block source; drives variax mode commands; source 1 Multi, 4 Variax, 5 Variax Magnetics, 13 S/PDIF |
| `0x2813b360` | setting_postChange | M | (0, id, value) posts a global-setting change through the core (listeners see msg type 9 with the id at +8) |
| `0x2814f14c` | globals_saveWorker | H | saves dirty settings stores: +4 (Global EQ) -> 0x280fa730, +5/+10 main store, +6 0x96 store, +9 another |
| `0x281506ac` | globalEQ_getOn | H | reads Global EQ on/off (store +0x244) under settings mutex into a byte |
| `0x281506d4` | globalEQ_setOn | H | sets Global EQ on/off: DSP param 0x107b on root slot 1, marks dirty 0x284e80a4, posts change id 0xcb via 0x2813b360 |
| `0x28150914` | setting_setById | H | (ctx=*(0x282c69b0), id<0x17e, &{u8 tag, u32}, source) -> setting_set 0x2814f448; ids 15/16 need tag 3 (float) and go to both DSPs (sub 0x84) only while mode flag ... |
| `0x28150930` | setting_resetToDefault | H | (core,id,src) writes a setting's stored default (main, 0x96, 0xbe and 0xfa stores) |
| `0x28150b44` | globalEQ_resetAll | H | writes the stored default of every ID 0xbe..0xca through setting_set |
| `0x28151070` | globalEQ_initFromDsp | H | finds the two Global EQ blocks (models 0x1069/0x106a), fills each record's param info and reads current values from DSP |
| `0x281517cc` | globalEQ_dspParamIds | H | u32\[14\] DSP parameter ids for 0xbe..0xcb: 0x1d,0x24,0x27,0x2b,0x2e,0x30,0x33,0x36,0x38,0x3b,0x40,0x44, then 0x107c (Apply EQ), 0x107b (on/off) on root slot 1 |
| `0x2818a32c` | g_navRequestedOverlay | H |  |
| `0x28196dd4` | variax_inChannel | H | MIDI input channel, port mask 6; +0x1c USB rx 0x2809d885, +0x28 Variax rx 0x2809d359, +0x34 status 0x2809d82d |
| `0x28196e0c` | variax_outChannel | H | MIDI output channel, port mask 4 (Variax VDI) |
| `0x28196e48` | variax_usbMirrorChannel | H | MIDI output channel, port mask 2 (USB) for the Workbench bridge |
| `0x28196e84` | g_variax | H | Variax state: +0 connected, +1 name, +0x14 model name, +0x27 list, +0x40 device info, +0x60 identity (+0x65 model u16, +0x67 version) |
| `0x284e6990` | g_globalEQ_store | H | Global EQ settings store: 14 records x 0x2c B for IDs 0xbe..0xcb (+0 DSP param id, +4 type, +8 value, +0x1c DSP param handle, +0x18/+0x28 default type/value) |
| `0x284e9620` | g_globalEQ_blk0 | H | pointer to DSP root-slot-1 child with model 0x1069 (Global EQ instance 1) |
| `0x284e9624` | g_globalEQ_blk1 | H | pointer to DSP root-slot-1 child with model 0x106a (Global EQ instance 2); band writes go to both |
