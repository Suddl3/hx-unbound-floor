# Controllers, expression pedals and the Command Center

How firmware 3.80.0 ties a controller (an expression pedal, a footswitch, a MIDI CC, a Variax knob, snapshots) to a
target (a block parameter, a global setting, a block's bypass), how the expression pedals are read, and how the
Command Center sends MIDI and other commands. It is written for a feature that wants a new source to drive a target,
or wants to create assignments itself. All addresses are in Entry 0 (the ARM main program); code is Thumb, so add 1
to call. Floats are passed as raw bits in a core register (the code is soft-float).

## At a glance

```mermaid
flowchart LR
    exp["EXP pedals<br/>scan task 0x2808b8c0"] -->|"class 6 event"| onp["app_onPedal 0x280900d8<br/>source = pedal + 1"]
    fs["footswitch stomp 0x280b6320<br/>source = fs + 6"] --> apply
    midi["MIDI CC outside the global map<br/>0x280c8720, source 18"] --> apply
    onp --> apply["ctrl_apply 0x280a7950<br/>walks the source's list"]
    onp -.->|"learn armed"| learn["0x280a9110 learn"]
    midi -.->|"learn armed"| learn
    apply -->|"kind 0"| p["block parameter 0x2813abdc"]
    apply -->|"kind 1"| s["global setting 0x28150914"]
    apply -->|"kind 2"| b["block bypass 0x2813a894"]
    exp -->|"class 6 event"| ccl["Command Center 0x280a4f90<br/>EXP slots 19-21"]
```

## Key facts

- **The assignment model.** [verified offline] One global object at `0x28180750` (getter `0x280928ac`, boot init
  `0x280a9f78` [inferred]): +0 its preset-event handler (`0x280a9aa8`), +4 a mutex, +0xc + 8*src one list head per
  source (20 sources), +0xac + 8*src a second list per source ([inferred] the bypass-threshold entries), +0x14c **64
  entries of 0x48 bytes**, +0x134c a copy buffer of 8 entries (count +0x254c), +0x2550..+0x2570 the learn state.
- **Source ids.** [verified offline] 0 None, 1-3 EXP 1-3, 4 Variax Volume, 5 Variax Tone, 6-17 FS1-FS12,
  18 MIDI CC (the CC number is in the entry), 19 Snapshots. Names at `0x280aaff0`, lookup `0x280a7930(src)`.
- **Entry layout.** [verified offline] Entry `i` is at `0x28180750 + 0x14c + 0x48*i`: +0 / +8 the two list links,
  +0x10 source, +0x14 CC number, +0x18 min and +0x20 max as typed values {u8 type (1 bool, 2 int, 3 float, 8/9 int),
  u32 value at +4}, +0x28 kind, +0x2c block id, +0x44 slot (0x40 = free), +0x46 hidden flag. Kind 0 = block
  parameter: +0x30 a selector (-2 or -3, from +0x3c = 0 or 1), +0x34 parameter index, +0x38 a flag. Kind 1 = global
  setting: +0x30 u16 setting id. Kind 2 = block bypass: +0x30 state, +0x31 threshold in percent, +0x36 mode 0/1/2.
- **Response.** [verified offline] There is no curve field: kind 0 is linear from min to max (a bool target takes
  min below 0.5). Kind 2 compares the value with threshold/100.
- **`ctrl_apply`.** [verified offline] `0x280a7950(model, src, cc, valueBits)`, value 0..1, walks the source's list.
  For source 18 an entry must also match the CC number. Kind 0 sets the parameter through `0x2813abdc`, kind 1 calls
  `setting_setById 0x28150914`, kind 2 sets bypass through `0x2813a894`. It takes the DSP model lock inside. Stock
  callers are the pedal listener and the footswitch view (UI task) and the MIDI CC filter (MIDI driver task).
- **Creating assignments.** [verified offline] `0x280a8d68(model, src, cc, block, sel, param, flag, half)` adds or
  replaces a kind-0 entry, seeds min/max from the parameter's limits (`0x2814a834`), and tells HX Edit and the
  snapshot model; with all 64 entries used it fails with a "too many assignments" message. `0x280a83dc(model, src,
  cc, target, settingId)` and `0x280a8730(model, src, cc, block, threshold, u16)` do the same for kinds 1 and 2
  (source 0 removes). Lookups: `0x280a80fc` (parameter), `0x280a8184` (setting), `0x280a81e8` / `0x280a8254`
  (bypass, non-MIDI / MIDI). `0x280a7168` frees an entry; `0x280a7314` also refreshes footswitch labels and removes
  the snapshot entry (`0x280da8d4`). Each change posts event 0x14110 to HX Edit (`0x280a73c0`).
- **Learn mode** ("move a controller to assign"). [verified offline] `0x280a8078` arms it for a block parameter,
  `0x280a80a8` for a global setting, `0x280a80cc` for bypass; each stores a callback, context and target in
  +0x2550..+0x2570 and sets +0x2558. `0x280a806c` reads the armed byte, `0x280a80e8` clears it. The next pedal
  move or non-global MIDI CC calls `0x280a9110(model, src, cc)`, which assigns the armed target and calls the
  callback. Sources 11 and 17 (FS6, FS12) are refused. A global CC in learn mode only shows a "reserved for global
  functions" message.
- **Presets.** [verified offline] Entries are saved by `0x280aa158` and loaded by `0x280aa838` [inferred for its
  middle part], as a map (keys 0..13, `0x280a7524`) or as 0x40-byte records (`0x280e0114` / `0x280e0000`). After a
  load, an EXP pedal whose position setting (66, 71, 72) is 2 gets its physical position applied again [inferred].
  Every assigned parameter also gets a slot in each snapshot (snapshots.md). `0x280a89ec` copies all entries of a
  block into the copy buffer; `0x280a91d4` pastes them onto another block [inferred].

### Expression pedals

- **Raw read.** [verified offline] `0x10006644(p)` returns the 10-bit ADC0 value for pedal p (channels 2, 5, 3 for
  EXP 1, 2, 3; generic read `0x100062c4(adc, ch, &out)`). The volume pot is ADC0 channel 7 (`0x100065f4`).
- **Scan.** [verified offline] The 10 ms task `0x2808b8c0` does the pedal maths inline and posts class 6 events
  `{6, pedal 0..2, -, -, float at +4}`; it also posts the volume pot as class 4 with a 0.01 deadband (ui.md had
  class 4 as inferred). `0x2808bdc8(p, &f)` is the same maths for an on-demand read.
- **Calibration is never saved.** [verified offline] Per pedal 0x14 bytes at `0x28175a14`: +0 min raw, +4 max raw,
  +8 last posted value, +0xc deadband (0.01), +0x10 curve (1 = squared; nothing sets it), +0x11 polarity, +0x12 jack
  connected. Seeds: 450/750 onboard, 950/200 jacks. Once boot is done (flag `0x281802bc`), a 4-sample average
  (`0x28175a50`) widens min/max, and the value is `(clamp(raw, 1.1*min, 0.95*max) - lo) / (hi - lo)`; before that
  it is raw/1023. So the range is learned anew at every boot. The onboard treadle is inverted, and the polarity
  setting (68-70, `0x2808c280`) inverts again. A value is posted only when it moved by 0.01 or reached 0 or 1.
- **Seen on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] EXP 1 had auto-ranged to raw 242..750 since boot while EXP 2 and 3 still held the
  starting 950 / 200; the deadband read 0.01 and the curve 0. The "last posted" word is a float. Two assignments were
  in use (EXP 2 to a float parameter 0..1; FS 9 to an integer parameter 1..2), laid out as above.
- **Jacks.** [verified offline] On EXP 2/3 a raw value of 1000 or more means unplugged (calibration reset, connected
  cleared); 30 ticks below 1000 (counters `0x28175a10`) mean plugged. `0x2808bdb0(p)` reads the connected flag.
- **Toe switch.** [verified offline] The treadle posts as pedal 1 (EXP 2) when the toe state (perform view
  `0x281854a0` +0x41, getter `0x280b4078`) is 2, else as pedal 0. Plugging EXP 2 sets the state to 0; unplugging
  restores +0x42. `0x280b4e44` sets the state, redraws the labels and tells the snapshot model [inferred].
- **Listener.** [verified offline] `app_onPedal 0x280900d8` (class 6) maps pedal p to source p+1, fires learn if it
  is armed, else calls `ctrl_apply`, then shows the pedal-position popup. Class 6 is dropped while `0x28177adc` is
  set (ui.md).
- **Virtual pedal.** [inferred] `0x2808c140(p, 0..127)` posts the same class 6 event with value/127. Its only caller
  is MIDI CC 1-3 (midi.md); the scan task does not use it (this corrects the older notes).

### Command Center

- **Model.** [verified offline] `0x28180398` (getter `0x280928bc`, init `0x280a15f8`): +0x38 its MIDI out channel
  (DIN and USB), +0x74 `type[24]`, +0x8c `param[24][7]`, +0x1f8 six instant wait timers. Slots: 0-5 Instant 1-6, 6-17
  FS1-12, 18 EXP toe, 19-21 EXP 1-3, 22/23 Variax volume / tone knobs (names `0x280a4d54`).
- **Types.** [verified offline] 0 None, 1 MIDI CC, 2 CC toggle, 3 MIDI CC (EXP), 4 Bank/Prog, 5 Note On, 6 MMC,
  7/8 Ext Amp, 9/10 CV Out, 11 CV Toggle, 12/13 Hotkey, 14 HX Preset, 15 HX Snapshot, 16/17 HX Looper, 18-21 the
  instant MIDI CC, Bank/Prog, MMC and CV Out (names `0x280a3ae8`). Parameter 0 is the command and 1 the MIDI channel
  (0 = the base channel, setting 9); the rest follow the layout table `0x280a45f8` with limits at `0x280a3bdc`.
  Accessors: `0x280a2b6c(cc, slot)` type, `0x280a2c7c(cc, slot, k)` parameter, `0x280a2c8c(cc, slot, k, v)` set.
- **Firing.** [verified offline] `0x280a2020(cc, slot, pressed, 0)` runs a switch command on press or release (stock
  callers: the stomp toggle `0x280b52bc` and snapshot recall). `0x280a114c` sends a CC, `0x280a12d0` CC0 / CC32 /
  Program Change. HX Snapshot commands go through `0x280a1d00` (1 next, 2 previous, 3+ selects value-3).
- **Instants on preset load.** [verified offline] The preset-event handler `0x280a257c` calls `0x280a2284`, which
  sends Instant 1-6 (or arms a wait) and re-sends the CC-toggle, CV-toggle and Ext Amp states. `0x280a25c4` fires one
  instant; the 1 ms task `0x280a1e58` fires expired waits.
- **Pedal slots.** [verified offline] Listener `0x280a4f90` sends pedal p to slot 19+p (skipped while overlay 2 is
  shown); `0x280a26b8` [inferred] sends a CC scaled min..max (type 3) or drives CV out (type 10). The older notes put
  its entry at `0x280a26c0`, which skips the class check. Variax knobs go through `0x280a4fbc` and `0x280a27f8`.

## Hook points

- **Drive any assigned target from a new source** (for example a NAM block parameter that follows EXP 1 or a CC):
  `ctrl_apply 0x280a7950(0x28180750, src, cc, valueBits)`. [verified offline]
- **Create the assignment** from a feature: `0x280a8d68` (parameter), `0x280a83dc` (setting), `0x280a8730` (bypass),
  or arm learn and let the user move a pedal. [verified offline]
- **See every pedal value**: a class 6 listener (register with `0x2808c1a4`, ui.md), or the call at `0x28090116`
  inside `app_onPedal`. [verified offline]
- **A virtual pedal**: `0x2808c140(p, value 0..127)`. [inferred]
- **Change the pedal response**: the calibration record `0x28175a14` (min/max, curve 1 = squared is honoured). RAM
  only; the next boot starts over. [verified offline]
- **Fire a Command Center slot**: `0x280a2020(0x28180398, slot, 1, 0)` then `(.., 0, 0)` for the release. [verified offline]

## Open questions

- **Kind-0 selector -2 / -3 and the second list at +0xac.** Settle with an HX Edit USB capture while assigning a
  controller to the cab half of an Amp+Cab block, and a peek of `0x28180750` before and after.
- **Value 2 of the EXP position settings 66 / 71 / 72.** Settle with a live read-only GET_VALUE while switching it.
- **Command Center wait unit**: x50 in `0x280a2284`, x5 in `0x280a25c4`. Settle with a peek of +0x1f8 after a load.
- **The MMC table `0x280a3a80`** (feeding `0x28111228`) and the Hotkey path `0x2809c4d8`. A static read settles both.
- **Which overlay blocks pedal-to-controller in `app_onPedal`** (the pointer `0x28185498`). A static read of its
  owner settles it.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x100062c4` | adc_read | H | (adc 0/1, ch, u32*) reads ADCn data register (0x400e3010/0x400e4010 + 4*ch), result bits 15:6 when DONE |
| `0x100065f4` | pot_readRaw | H | (0) -> ADC0 channel 7 (volume pot) 0..1023 |
| `0x10006644` | pedal_readRaw | H | (pedal 0..2) -> 10-bit ADC0 value via 0x100062c4; channels from bytes 0x1000c2dc = 2,5,3 |
| `0x2808b8c0` | ui_scanTask | H | 10 ms task (no Ghidra function): volume pot (class 4, deadband 0.01) and the 3 pedals inline (same math as 0x2808bdc8); onboard pedal posts code 1 when toe state = 2 ... |
| `0x2808bdb0` | pedal_isConnected | H | (pedal) -> cal +0x12 |
| `0x2808bdc8` | ui_readPedal | H | (pedal 0..2, float*) raw 10-bit ADC; before boot-ready raw/1023; after: 4-sample average, running min/max auto-range, v=(clamp(raw,1.1*min,0.95*max)-lo)/(hi-lo); invert ... |
| `0x2808c140` | pedal_postVirtual | H | (pedal, value 0..127) posts class 6 with value/127; only caller 0x280c7d98 (MIDI CC 1-3 global functions). Not the scan task's poster |
| `0x2808c1a4` | ui_addListener | H | (listener): name "unknown", list 0x281759d0 + 8*class |
| `0x2808c280` | pedal_setPolarity | H | (pedal, inv) writes cal +0x11; called by setting_set/limits for settings 0x44..0x46 (EXP 1-3 polarity) |
| `0x280900d8` | app_onPedal | H | Class 6 listener: pedal code 0..2 -> src code+1; learn armed -> ctrl_learnFire(model,src,4); else ctrl_apply(model,src,0,value); then pedal-position popup on perform ... |
| `0x280928ac` | ctrl_getModel | H | Returns 0x28180750 (controllers model) |
| `0x280a114c` | cc_sendCC | H | (cc, slot) sends Control Change: channel = param1-1 or base channel (setting 9), CC# param2, value param3, via 0x28111190(cc+0x38, msg) |
| `0x280a12d0` | cc_sendBankProg | H | (cc, slot) sends CC0 (param2-1), CC32 (param3-1) and Program Change (param4-1), each only if nonzero |
| `0x280a15f8` | cc_init | H | Registers tick listener, creates MIDI out channel (route 3) and attaches it to the MIDI manager, starts cc_waitTask |
| `0x280a1d00` | cc_snapshotCommand | H | command-center action byte: 1 next, 2 previous, >=3 select (byte-3) |
| `0x280a1e58` | cc_waitTask | H | 1 ms task (prio 0x10): counts instant wait timers down and fires the expired instant command |
| `0x280a2020` | cc_fireSwitch | H | (cc, slot, pressed, ?) footswitch/toe command on press/release: CC, CC toggle, Bank/Prog, Note on/off, MMC, Ext Amp outputs 0x36/0x37, CV out, Hotkey, HX ... |
| `0x280a2284` | cc_sendOnPresetLoad | H | Sends instant 1-6 (or arms wait = value*50 ms) and re-sends FS CC-toggle / CV-toggle / Ext Amp states after a preset load |
| `0x280a257c` | cc_onPresetEvent | H | Preset-management event handler: event {1,6} -> cc_sendOnPresetLoad; {3,0x11} -> 0x2809c580 (hotkey release, name M) |
| `0x280a25c4` | cc_fireInstant | H | (cc, slot, useWait) sends one instant command now or arms its timer (+0x1f8) with value*5 |
| `0x280a26b8` | cc_onExpPedal | H | (cc, ev, slot) real entry (Ghidra puts it at 0x280a26c0): class 6 only; type 3 sends CC min+(max-min)*v, type 10 drives CV out |
| `0x280a2b6c` | cc_getType | H | (cc, slot) -> type byte +0x74+slot; 0x280a2c7c (cc,slot,k) -> param +0x8c+7*slot+k |
| `0x280a2c8c` | cc_setParam | H | (cc, slot, k, v) stores a param, syncs FS LED state for toggle kinds, snapshot copy, posts 0x24112 if changed |
| `0x280a3ae8` | cc_typeNames | H | 22 command types (10 B): 0 None,1 MIDI CC,2 CC Toggle,3 MIDI CC (EXP),4 Bank/Prog,5 Note On,6 MMC,7/8 Ext Amp,9/10 CV Out,11 CV Toggle,12/13 Hotkey,14 HX Preset,15 HX ... |
| `0x280a45f8` | cc_typeLayout | H | u8\[22\]\[7\] param kind per type and param index (kind 1 MIDI Ch, 2 CC#, 3 value, 6/7 dim/lit, 8-10 bank/prog, 30 wait time...); limits per kind {min,max,?,default} at ... |
| `0x280a4d54` | cc_slotNames | H | 24 slots, 0x13 B each: 0-5 Instant 1-6, 6-17 Footswitch 1-12, 18 EXP Toe Switch, 19-21 EXP 1-3, 22 Variax Volume Knob, 23 Variax Tone Knob |
| `0x280a4f90` | cc_expListener | H | Class 6 listener (registered by 0x280a55f0): pedal 0..2 -> cc_onExpPedal slot 19+pedal, skipped while overlay 2 is shown; 0x280a4fbc = Variax knob (route 4 MIDI CC) -> ... |
| `0x280a7168` | ctrl_freeSlot | H | (model, i) frees entry i (slot=0x40, kind/src cleared, unlinked) and sends the editor change event 0x14110 |
| `0x280a7314` | ctrl_removeSlot | H | (model, i, refreshFs) frees entry i with footswitch label refresh and snapshot cleanup (0x280da8d4) |
| `0x280a73c0` | ctrl_notifyEditor | H | Builds the 0x3c-byte change record for an entry and posts event 0x14110 (0x280ea058); 0x280a8c10 is the same with a null check |
| `0x280a7524` | ctrl_unpackEntry | H | Reads one entry from preset msgpack map: keys 0 src,1 cc#,2 min,3 max,4 kind or block ref,5 block,6..13 kind fields |
| `0x280a7930` | ctrl_sourceName | H | (src) -> name string from 0x280aaff0, src >= 20 -> default string |
| `0x280a7950` | ctrl_apply | H | (model, src, cc#, float bits in r3, soft-float) walks the source's list; kind0 lerps min..max (bool: <0.5 min) and sets the block param via HelixCore_2813abdc; kind1 ... |
| `0x280a806c` | ctrl_learnActive | H | Returns learn-armed byte +0x2558; 0x280a80e8 clears it |
| `0x280a8078` | ctrl_learnArmParam | H | Arms learn for a block param: sets cb/ctx, block +0x2560, half +0x2564, sel +0x2568, param +0x256c, flag +0x2570, +0x2558=1 kind 0 |
| `0x280a80a8` | ctrl_learnArmSetting | H | Arms learn for a global setting (kind 1; target +0x2564, setting id +0x2560) |
| `0x280a80cc` | ctrl_learnArmBypass | H | Arms learn for block bypass (kind 2; block +0x2560) |
| `0x280a80fc` | ctrl_findParam | H | (model, block, half, -, param, flag, &idx) -> entry ptr of a kind-0 assignment or 0; 0x280a8184 same for setting id, 0x280a81e8 / 0x280a8254 for bypass (non-MIDI / MIDI) |
| `0x280a8184` | ctlModel_findById | H | kind 1, u16 id at +0x30 |
| `0x280a81e8` | ctlModel_findBypass | H | kind 2, controller type != 0x12, pos |
| `0x280a8254` | ctlModel_findBypass12 | H | kind 2, controller type == 0x12, pos |
| `0x280a83dc` | ctrl_assignSetting | H | (model, src, cc#, target, settingId u16) assign/replace a global-setting entry (kind 1); src 0 = unassign |
| `0x280a8730` | ctrl_assignBypass | H | (model, src, cc#, block, threshold %, u16) assign a block-bypass entry (kind 2); src 0 = remove; seeds state from current pedal position |
| `0x280a89ec` | ctrl_copyBlock | H | Copies all entries that target a block into the buffer model+0x134c (count +0x254c); 0x280a91d4 pastes them onto another block (M) |
| `0x280a8d68` | ctrl_assignParam | H | (model, src, cc#, block, sel, param, flag u8, half) assign/replace a block-parameter entry (kind 0); min/max seeded from the param limits (0x2814a834); errors with "Too ... |
| `0x280a9110` | ctrl_learnFire | H | (model, src, cc#) when learn armed (+0x2558) assigns the armed target to the moved controller by kind (+0x2559), then calls callback +0x2550(+0x2554); src 11/17 refused |
| `0x280a9f78` | ctrl_init | M | Boot init from app_init: handler 0x280a9aa9, mutex, empty lists, entries cleared |
| `0x280aa838` | ctrl_loadPreset | M | Rebuilds lists and entries from the preset blob (map or legacy record), then re-applies current EXP 1/2/3 positions when settings 0x42/0x47/0x48 == 2 (flags +0x255a..c) ... |
| `0x280aaff0` | ctrl_sourceNames | H | Controller source ids: 0 None, 1-3 EXP Pedal 1-3, 4 Variax Vol, 5 Variax Tone, 6-17 Footswitch 1-12, 18 MIDI CC, 19 Snapshots (u32 string ptrs) |
| `0x280b4078` | expToe_getState | H | Returns byte +0x41 of perform view 0x281854a0 = EXP toe state (1 EXP 1, 2 EXP 2, 0 external EXP 2 present); +0x42 previous |
| `0x280b4e44` | expToe_setState | M | (view, state) sets toe state, redraws the EXP 1/EXP 2 labels, posts 0x410a, tells snapshots (0x280dc07c) |
| `0x280b6320` | fsPerf_stompToggle | H | (view, fs): walks the switch's node list; type 1: toggle node+0x20, refresh colour, call HelixCoreExtensions_281483d0(preset, blockPos, on, 1) (looper blocks go to ... |
| `0x280c8720` | midiIO_onCC | H | CC filter on msg{+8 ch,+9 cc,+10 val}: CC 4..31, 33..48 and >81 go to the controller/learn layer 0x280a7950(appData, source 0x12 = MIDI CC, cc, val/127) (or 0x280a9110 ... |
| `0x280da8d4` | snapshot_removeParam | H | (model, ctlIdx): delete that param entry from all 8 records, shift the rest, count-1 (called when a controller assignment is cleared) |
| `0x280e0000` | ctrlSer_writeRecord | H | Packs one entry into the 0x40-byte record at 0x281b9f8c (inverse of 0x280e0114), adds the element index and writes it as msgpack bin16 |
| `0x280e0114` | ctrl_entryKindFields | H | Shows per-kind entry fields: kind0 +0x30 i32 selector (-2 / -3 from +0x3c==0/1), +0x34 u32 param index, +0x38 u8 flag, +0x3c u32, +0x40 u8; kind1 +0x30 u16 setting id ... |
| `0x2813abdc` | helixCore_setParam | M | (preset, position, paramRef{model sel -2/-3, ...}, value{u8 type,val}): set one parameter of the element at a position; split/merge positions special-cased; block path ... |
| `0x28150914` | setting_setById | H | (ctx=*(0x282c69b0), id<0x17e, &{u8 tag, u32}, source) -> setting_set 0x2814f448; ids 15/16 need tag 3 (float) and go to both DSPs (sub 0x84) only while mode flag ... |
| `0x28175a10` | g_pedalPlugCount[3] | H | Ticks with raw<1000 per jack pedal; >29 (~300 ms) marks connected; raw>=1000 resets cal and count |
| `0x28175a14` | g_pedalCal[3] | H | Per pedal 0x14 B: +0 min raw, +4 max raw (seeded 450/750 onboard, 950/200 jacks), +8 last posted value, +0xc deadband 0.01, +0x10 curve (1 = squared, never set), +0x11 ... |
| `0x28175a50` | g_pedalAvg[3] | H | Per pedal 0x14 B: u32\[4\] last raw samples, +0x10 count, +0x11 ring index |
| `0x28177adc` | g_inputBlocked | H | drops classes 1,2,6 in ui_postEvent |
| `0x28180398` | g_commandCenter | H | Command Center model (getter 0x280928bc): +0 preset-event handler 0x280a257d, +4 tick listener (0x280a10e0 ext-amp pulse timers +0x20/+0x24), +0x38 MIDI out channel ... |
| `0x28180750` | g_controllersModel | H | Controller-assignment model (getter 0x280928ac): +0 preset-event handler ptr (0x280a9aa9), +4 mutex, +0xc+8*src list head per source (20), +0xac+8*src 2nd list ... |
| `0x281854a0` | g_fsPerformView | M | footswitch overlay 0 data (0x118 B, app_28092844): +0x1c listener (class 3 tick, handler 0x280b6e60), +0x38 notice handler 0x280b712c, +0x40 footswitch mode, +0x41 EXP ... |
