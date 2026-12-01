# MIDI in and out

How firmware 3.80.0 receives and sends MIDI: the ports, the objects that connect them, the input path and its Global
Settings, the fixed CC map, Program Change, and the calls a feature can use to send. All addresses are in Entry 0;
the main program is in SDRAM (`0x28xxxxxx`) and the kernel drivers in local SRAM (`0x1000xxxx`). Code is Thumb, so
add 1 to call. Controller assignments that MIDI CCs drive are in controllers.md; MIDI clock and tempo are in
snapshots.md.

## At a glance

Where an incoming CC or Program Change goes:

```mermaid
flowchart TD
    din["DIN in: UART 1, 31250 baud<br/>rx task 0x100067ac"] --> mgr["midiManager 0x28110104 (DIN)<br/>0x2811007c (USB)"]
    usb["USB MIDI in"] --> mgr
    mgr -->|"only while 0x28110744 = 1"| rx["midiIO rx 0x280c87b8 (DIN)<br/>0x280c89e8 (USB)"]
    rx -->|"MIDI Thru, setting 10"| out["both outputs"]
    rx -->|"clock F8 FA FB FC"| clk["clock rx 0x2809cbb4"]
    rx -->|"CC on the base channel, setting 9"| cc["CC filter 0x280c8720"]
    rx -->|"PC, setting 12"| pc["0x280c7cc8 Program Change"]
    cc -->|"CC 0-3, 32, 49-81"| g["global map 0x280c7d98"]
    cc -->|"every other CC"| ctl["ctrl_apply 0x280a7950<br/>source 18 + CC number"]
    g -->|"CC 49-59"| ring["key ring 0x281b8780"]
    g -->|"CC 69"| snap["snapshot_select 0x280db1ec"]
    g -->|"CC 75-80"| par["parameters 1-6 of the selected block"]
    ring --> work["app task worker 0x280c7a98"]
    pc --> work
    work -->|"key codes"| key["key_event 0x2808bca0"]
    work -->|"pending load"| load["preset_load 0x28104484"]
```

## Key facts

- **Ports.** [verified offline] Three ports, each a bit in a port mask: 1 DIN, 2 USB, 4 Variax VDI.
  - DIN: UART 1 at 31250 baud (`0x100069d0`), receive task `0x100067ac` (priority 0x3d). Bytes are parsed by
    `0x10006f28` [inferred] and handed to the registered callback. A soft-thru flag (`0x10083f08`) echoes each byte.
    Send: `0x10006884` encodes and writes one message under the mutex `0x10083d00`; `0x100068e0` writes a Line 6
    SysEx (manufacturer id 00 01 0C).
  - USB: `midiUsb` (`0x2810fcf0..`), message send `0x2810fda0`, raw send `0x2810fe84`.
  - Variax VDI: raw send `0x10009068`, message send `0x100090c4` (variax.c; not mapped further).
- **Manager.** [verified offline] `0x282c579c` (getter `0x28114db8`, init `0x28110680`) hooks the three drivers'
  receive callbacks (`0x28110104` DIN, `0x2811007c` USB, `0x28110188` Variax), keeps one input list per port (+4
  DIN, +0xc USB, +0x14 Variax) and port-enabled bytes at +0x44 / +0x45 / +0x46. `0x28110248` links an input channel
  into the lists of its ports; `0x28110508` fills an output channel's send functions.
- **Channel object** (0x3c bytes). [verified offline] +0 manager, +4 port mask, receive callbacks +0x10 / +0x1c /
  +0x28, raw sends +0x14 / +0x18 / +0x1c, message sends +0x20 / +0x24 / +0x28, port enabled +0x38..+0x3a.
  `0x28110eb4(chan, route, handler)` initialises one.
- **Message struct.** [verified offline] As channel callbacks see it: +0 kind (1 message, 2 SysEx {pointer,
  length}), +4 type, +8 u32 time, +0xc channel, +0xd data 1, +0xe data 2. Types: 0 note off, 1 note on, 2 poly
  aftertouch, 3 CC, 4 pitch bend, 5 Program Change, 6 channel aftertouch, 8..0x10 MMC (stop, play, deferred play,
  fast forward, rewind, punch in, punch out, record pause, pause), 0x11..0x17 F8, F9, FA, FB, FC, FE, FF. The encoder
  `0x10007094` turns it into bytes.
- **midiIO objects.** [verified offline] `0x280c8cf0` (from app init) creates the mutex `0x281b8844`, the deferred
  work signal `0x281b8854` (callback `0x280c7a98`), the outputs `0x281b87cc` (DIN) and `0x281b8860` (USB), the input
  channel `0x281b8808`, the Variax channels `0x281b88d4` / `0x281b889c`, and the MIDI clock receive and send parts.
- **Input path.** [verified offline] The manager copies each message (`0x282c4ac4` DIN, `0x282c4adc` USB) and calls
  every input channel of that port, but only while `0x28110744` is 1 (USB also needs `0x282c4ad8`). The midiIO
  callbacks `0x280c87b8` (DIN) and `0x280c89e8` (USB) then apply the settings, under the mutex `0x281b8844`:
  - **MIDI Thru** (setting 10) forwards the message to both outputs.
  - **Base channel** (setting 9; 16 = omni): CCs on other channels are ignored.
  - **PC Receive** (setting 12: 1 DIN, 2 USB, 3 both).
  - **MIDI Over USB** (setting 11) gates USB sending (below).
  - Clock and transport (F8, FA, FB, FC) go to the clock receiver with the port (1 DIN, 0 USB).
  - CC 32 stores a pending bank for the next Program Change; a CC 69 right after a Program Change stores the
    snapshot for the pending load.
  - A Universal Identity Request gets a reply.
- **MIDI input is off during an editor session.** [verified offline] `0x28110668(on)` writes `0x28110744`. The
  editor's session pseudo-command 0xFF passes 0 and 0xFE passes 1 (editor_protocol.md), so the Floor ignores all
  incoming MIDI while HX Edit holds a session. Separately, `0x28093018` returns the busy byte `0x2818a325`, and MIDI
  requests are dropped while it is set.
- **CC filter.** [verified offline] `0x280c8720` sends CC 0-3, 32 and 49-81 to the global map `0x280c7d98`. Every
  other CC (4-31, 33-48, 82-127) goes to the controller layer as `ctrl_apply(0x28180750, 18, cc, value/127)`, or to
  learn (`0x280a9110`) when learn is armed (controllers.md).
- **The global CC map** (`0x280c7d98`, a `tbh` switch at `0x280c7dac`, cases 1..0x51). [verified offline]
  - CC 1-3: EXP 1-3 as a class 6 pedal event (`0x2808c140`).
  - CC 49-53 and 54-58: FS1-5 and FS7-11 (key codes 0x20-0x24 and 0x26-0x2a); CC 59: the EXP toe (0x2c). These
    are queued in the key ring and replayed by the app task as key presses (value > 63) and releases, so they act
    like real switch presses.
  - CC 60-63, 65 and 66: looper commands (`0x280c7604`); CC 64: tap tempo (`0x280dd7c8`); CC 67: a looper-block
    command (deferred).
  - CC 68 tuner on/off; CC 69 snapshot (0-7 select, 8 next, 9 previous) through `0x280db1ec`; CC 71 footswitch mode;
    CC 72 preset up/down (deferred load).
  - **CC 75-80 set parameters 1-6 of the selected block**, following the knob page, scaled to each parameter's range.
  - CC 74 reaches the preset-save path (`0x281043b4`, `0x28104618`) [inferred]. CC 81 raises a deferred action whose
    meaning is open.
- **Key ring and deferred work.** [verified offline] The ring `0x281b8780` holds 32 entries of {key code, value}
  (read index `0x281b87c0`, write index `0x281b87c1`). The pending block `0x281b8840` holds the looper command (+0),
  the CC 32 bank (+0x0c, valid +0x0d), the CC 81 value (+0x0e) and pending flags (+0x0f looper, +0x10 CC 81, +0x11 PC,
  +0x12 footswitch mode). The worker `0x280c7a98` runs in the app task: it loads a pending preset, runs the looper and
  mode actions, then drains the ring into `key_event 0x2808bca0`.
- **Program Change.** [verified offline] `0x280c7cc8` takes the setlist from the pending CC 32 bank or the current
  one (`0x281043c0`), checks that the preset exists (`0x281055c4`), stores the target (`0x281b87c8` setlist,
  `0x281b87c4` preset), sets `0x281b8851` and raises the worker, which calls `preset_load 0x28104484(setlist,
  preset)`. `preset_load` turns the meters off, loads, and sends the load notices. [verified on a unit] Program
  Change over USB loads presets (FINDINGS 2026-11-06: PC 21 / 22 gave 06B / 06C in setlist USER 1).
- **Output.** [verified offline]
  - `midiIO_send 0x280c8c18(msg)`: a Program Change goes where **MIDI PC Send** (setting 77: 0 none, 1 DIN, 2 USB,
    3 both) says; every other type goes to USB `0x281b8860` and DIN `0x281b87cc`.
  - `0x28111190(chan, msg)` checks that the channel is registered and calls `0x28110ce0`, which sends on all the
    channel's ports. It reads setting 11 (MIDI Over USB) and USB sending needs it on (forced on in boot modes 1/2).
  - `0x28111040(chan, bytes, len)` sends raw bytes (SysEx).
  - `0x281111ac(chan, ch, cc, value)` sends a CC and `0x281111ec(chan, ch, program)` a Program Change;
    `0x28111228(chan, code)` sends MMC [inferred].
  - Looper actions echo CC 60-66 out; the Command Center sends on its own channel (`0x28180398` + 0x38, DIN and USB).
  - Setting 79 is Duplicate PC Send; its effect was not traced.
- **Clock.** [verified offline] The receiver queues 8-byte events (tick `0x2809cbb4`, start/continue `0x2809caec`,
  stop `0x2809cb50`) into the ring `0x28196948` (mutex `0x28196940`, semaphore `0x28196938`). The clock BPM comes
  through the ring `0x28195684` in tenths of a BPM (FINDINGS 2026-11-15). The sender (`0x2809cd3c` [inferred]) has
  its own DIN and USB channels (`0x28196d40` / `0x28196d7c`) and task `0x2809cc8c`. Settings: 13 Receive MIDI Clock,
  76 Send MIDI Clock.

## Hook points

- **A new global CC**: patch an entry of the `tbh` table at `0x280c7dac`, or catch a CC in `0x280c8720` before it
  falls through to `ctrl_apply`. [verified offline]
- **Task context.** [verified offline] This code runs in the MIDI driver's task (the DIN receive task, or the USB
  driver's) with `0x281b8844` held. Stock code defers preset loads, looper-block commands, mode changes and key
  presses to the app task. A feature should do the same for UI work: queue a signal with `app_postWork
  0x28092fac(signal)` ({link, link, callback}; it wakes the app task). Snapshot select, tap tempo and `ctrl_apply`
  take their own locks and are called directly by stock code.
- **Send MIDI**: build the message struct and call `0x280c8c18`, or `0x281111ac` / `0x281111ec` on an existing
  channel, or `0x28111040(0x281b8860 or 0x281b87cc, bytes, len)` for SysEx. [verified offline]
- **Read the clock BPM**: the ring `0x28195684`.

## Open questions

- **CC 74 and CC 81.** CC 74 reaches the preset-save path; CC 81's action is unknown. Settle with a static read,
  then a MIDI test on a unit.
- **The identity reply.** The code answers a Universal Identity Request, but the 2026-11-06 auto-tester saw no reply
  over USB. Settle with a static read of the reply's send path (port and conditions) and a test on DIN.
- **The DIN byte parser `0x10006f28` and the clock-send task `0x2809cc8c`.** A static read settles both.
- **Duplicate PC Send (setting 79)**: what it sends. A static read of the setting's readers settles it.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x100067ac` | midiDin_rxTask | H | Reads UART bytes, echoes each byte when soft-thru flag 0x10083f08 = 1, parses with 0x10006f28 into 0x10082c68 and calls the registered rx callback (0x10082cf0 = ... |
| `0x10006884` | midiDin_sendMsg | H | Encode (0x10007094) and write one message to UART 1 under mutex 0x10083d00 |
| `0x100068e0` | midiDin_sendL6Sysex | H | Writes F0 00 01 0C + payload + F7 (Line 6 manufacturer id) to DIN |
| `0x100069d0` | midiDin_init | H | DIN MIDI on UART 1 at 31250 baud, rx task 0x100067ac (prio 0x3d), sets ready flag 0x10082cd8 |
| `0x10006f28` | midi_parseByte | M | Running-status byte parser used by the DIN rx task (returns 1 when a message is complete); body not read in full |
| `0x10007094` | midi_encode | H | Message struct -> bytes. Types: 0 note off, 1 note on, 2 poly AT, 3 CC, 4 pitch bend (u16 at +10), 5 PC, 6 channel AT, 8..0x10 MMC (F0 7F 7F 06 01..09 F7: stop, play ... |
| `0x10009068` | variaxDrv_sendRaw | H | Encodes a message and sends it (header type 2) |
| `0x100090c4` | variaxDrv_sendSysex | H | Sends F0 00 01 0C + payload + F7 (header type 2) |
| `0x2808bca0` | ui_keyEvent | H | (code, down): press/hold/release state machine, posts class 1 |
| `0x2808c140` | pedal_postVirtual | H | (pedal, value 0..127) posts class 6 with value/127; only caller 0x280c7d98 (MIDI CC 1-3 global functions). Not the scan task's poster |
| `0x28092fac` | app_postWork | H | Queue a signal {link,link,callback} on the app work list 0x2817f2b4 and wake sem 0x2817f2a8 unless already queued |
| `0x28093018` | app_isBusy | H | Returns byte 0x2818a325; MIDI and other async requests are dropped while it is set |
| `0x2809cbb4` | midiClk_rxTick | H | Queues an 8-byte clock event {port 0 USB/1 DIN, kind 3, -, -, u32 time} into ring 0x28196948 (mutex 0x28196940, sem 0x28196938) when 0x28195624\[0\] and \[1\] are set ... |
| `0x2809cd3c` | midiClkSend_init | M | appMidiClkSend.c: state 0x28196b28 (0x29c B), own DIN and USB out channels 0x28196d40/0x28196d7c, task 0x2809cc8d (prio 0x42); the tick generator body not read |
| `0x280a7950` | ctrl_apply | H | (model, src, cc#, float bits in r3, soft-float) walks the source's list; kind0 lerps min..max (bool: <0.5 min) and sets the block param via HelixCore_2813abdc; kind1 ... |
| `0x280a9110` | ctrl_learnFire | H | (model, src, cc#) when learn armed (+0x2558) assigns the armed target to the moved controller by kind (+0x2559), then calls callback +0x2550(+0x2554); src 11/17 refused |
| `0x280c7604` | looper_command | H | For each looper block in list 0x281b8770 (mutex 0x281b8778): cmd 0-3 -> ops 0x280c6d3c/0x280c6c80/0x280c67a8/0x280c6b40, 4 -> 0x280c6dec, 5/6 and 7/8 set flags ... |
| `0x280c7a98` | midiIO_deferredWork | H | Callback of signal 0x281b8854, runs in the app task: pending PC/preset-step load (flag 0x281b8851 -> 0x28104484(setlist 0x281b87c8, preset 0x281b87c4)), looper-block cmd ... |
| `0x280c7cc8` | midiIO_onProgramChange | H | PC on base channel (omni honours 0x281b8910): setlist = pending CC32 bank or current (0x281043c0), checks the preset exists (0x281055c4), stores target and raises the ... |
| `0x280c7d98` | midiIO_globalCC | H | Global CC map (cc,val): 1-3 EXP pedal -> class-6 event via 0x2808c140; 49-53/54-58 -> footswitch key codes 0x20-0x24/0x26-0x2a and 59 -> 0x2c queued in ring 0x281b8780 ... |
| `0x280c8720` | midiIO_onCC | H | CC filter on msg{+8 ch,+9 cc,+10 val}: CC 4..31, 33..48 and >81 go to the controller/learn layer 0x280a7950(appData, source 0x12 = MIDI CC, cc, val/127) (or 0x280a9110 ... |
| `0x280c87b8` | midiIO_rxDin | H | DIN input callback (msg kind 1 = channel/realtime, 2 = sysex): MIDI Thru (setting 10) forwards to both outs; CC -> 0x280c8720 if channel = setting 9 (16 = omni); PC -> ... |
| `0x280c89e8` | midiIO_rxUsb | H | USB input callback, the same body as 0x280c87b8 except PC accepted when setting 12 is 2 or 3 and clock events use port 0 |
| `0x280c8c18` | midiIO_send | H | Send one MIDI message struct: PC (type 5) routed by setting 77 MIDI PC Send (1 DIN, 2 USB, 3 both, 0 none); every other type goes to USB out 0x281b8860 and DIN out ... |
| `0x280c8cf0` | midiIO_init | H | Called from app_init2 0x280933bc: creates mutex 0x281b8844, the deferred-work signal 0x281b8854 {0,0,0x280c7a99}, MIDI clock rx/tx init ... |
| `0x280db1ec` | snapshot_select | H | select/recall snapshot (model, n<8) -> 0 or -0x2e; reselect toggles back if setting 103; invalid target gets a copy of current without core calls; else per position ... |
| `0x280dd7c8` | tapTempo_onTap | H | tap: interval from micros, >1714286 us restarts; average of up to the last 8; BPM=60e6/avg clamped 40..240; setting 16 (Tempo Select<2) or 15 (Global) via 0x28150914(src ... |
| `0x281043c0` | preset_currentSetlist | H | Current setlist index (0x28105608) |
| `0x28104484` | preset_load | H | (setlist, preset): meters off, load via 0x28106e50, notifies 0x501/0x601/0x701 through 0x28105aa0; used by MIDI PC, editor, UI |
| `0x2811007c` | midiManager_rxUsb | H | Same for USB into 0x282c4adc, also gated by 0x282c4ad8 (USB MIDI rx on) |
| `0x28110104` | midiManager_rxDin | H | Copies the driver message into 0x282c4ac4 (kind 1 channel msg / 2 sysex ptr+len) and calls every registered DIN input channel's callback, only when 0x28110744 = 1 |
| `0x28110248` | midiManager_addInput | H | Links an input channel into the per-port lists mgr+4 (DIN) / +0xc (USB) / +0x14 (Variax) by its port mask (+4: bit0 DIN, bit1 USB, bit2 Variax) |
| `0x28110508` | midiManager_addOutput | H | Fills an output channel's send functions by port mask: DIN +0x14 raw 0x100068e1 / +0x20 msg 0x10006885; USB +0x18 0x2810fe85 / +0x24 0x2810fda1; Variax +0x1c 0x10009069 ... |
| `0x28110668` | midi_setRxEnabled | H | Writes 0x28110744 (MIDI input dispatch on/off). The editor's exclusive session pseudo-command 0xFF passes 0 and 0xFE passes 1, so MIDI input is ignored while a session ... |
| `0x28110680` | midiManager_init | H | Hooks the three ports: DIN (midiDin_100069a4 rx cb 0x28110104), USB (0x2810ff38 rx cb 0x2811007c), Variax VDI (variax_100094a4 rx cb 0x28110188); port-enabled bytes ... |
| `0x28110ce0` | midiChannel_sendMsg | H | Send a message struct on all ports of a channel; reads setting 11 (MIDI Over USB) and returns early unless its record type byte is 1; the USB port also needs the value ... |
| `0x28110eb4` | midiCh_init | H | (chan, route, handler) sets route mask, clears owner; 0x28110508 (mgr, chan) attaches it and fills the send fns |
| `0x28111040` | midiChannel_sendRaw | H | Send raw bytes (sysex) on the channel's ports |
| `0x28111190` | midiChannel_send | H | Checks the channel is registered, then 0x28110ce0 |
| `0x281111ac` | midiCh_sendCC | H | (chan, ch, cc, val) builds type-3 message and sends; 0x281111ec (chan, ch, prog) sends Program Change; 0x28111228 (chan, code) MMC (switch not read: M) |
| `0x28180398` | g_commandCenter | H | Command Center model (getter 0x280928bc): +0 preset-event handler 0x280a257d, +4 tick listener (0x280a10e0 ext-amp pulse timers +0x20/+0x24), +0x38 MIDI out channel ... |
| `0x28180750` | g_controllersModel | H | Controller-assignment model (getter 0x280928ac): +0 preset-event handler ptr (0x280a9aa9), +4 mutex, +0xc+8*src list head per source (20), +0xac+8*src 2nd list ... |
| `0x281b8780` | midiIO_keyRing | H | 32 x 2-byte {key code, CC value} ring filled by 0x280c7d98 (CCs 49-59, 71) and drained by 0x280c7a98; indices 0x281b87c0 (read), 0x281b87c1 (write) |
| `0x281b8840` | midiIO_pending | H | Pending-action block: +0 looper cmd, +0x0c bank (CC32) with +0x0d valid flag, +0x0e CC81 value, +0x0f looper pending, +0x10 CC81 pending, +0x11 PC pending, +0x12 ... |
