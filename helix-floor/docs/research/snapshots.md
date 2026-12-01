# Snapshots, tempo and the looper

How firmware 3.80.0 stores and recalls snapshots, how the tempo (BPM) is read, set and tapped, and where the looper
can be driven from. It is written for a feature that wants to change snapshots or the tempo itself. All addresses
are in Entry 0; code is Thumb, so add 1 to call. Several results below were **emulated**: the model's constructor,
the record layout, select, copy, swap, rename, the preset serializer and tap tempo were run on the firmware's own
code with test inputs. This note closes the "snapshot value storage" gap of the older core notes.

## At a glance

Recalling snapshot n:

```mermaid
flowchart TD
    callers["footswitch, MIDI CC 69, Command Center 0x280a1d00,<br/>HX Edit, a feature"] --> sel["snapshot_select 0x280db1ec(model, n)"]
    sel --> chk{"n > 7?"}
    chk -->|yes| err["returns -0x2e"]
    chk -->|no| val{"record n used before?<br/>(+0x2bb)"}
    val -->|no| cp["copies the current snapshot into n<br/>nothing is sent to the DSP"]
    val -->|yes| app["block on/off per position<br/>parameter entries<br/>tempo when Tempo Select = Per Snapshot<br/>Command Center entries"]
    app --> cur["current snapshot byte 0x2818f2b3 = n"]
    cur --> rep["the caller repaints:<br/>0x28092998, 0x280929f8, 0x28092a60"]
```

## Key facts

- **The model.** [verified offline, emulated] Snapshots live in an app-side object, not in HelixCore:
  `0x2818dbdc` (0x1a48 bytes, getter `0x280928c4`, built at boot by `0x280dc178`). +0 its HelixCore listener
  (`0x280d9fa4`), +4 its mutex (lock `0x281567e0`, unlock `0x281569f8`), +0xc **8 records of 0x2d4 bytes**
  (record n at `0x2818dbe8 + n*0x2d4`). The model keeps all 8 and pushes one into the core when it is recalled.
- **Model fields.** [verified offline, emulated] +0x16ac `u8[40]` "block bypass follows snapshots" per position
  (default 1), +0x16d5 parameter-entry count, +0x16d6 Command Center entry count, **+0x16d7 the current snapshot =
  `0x2818f2b3`**, +0x16d8 the previous one (Snapshot Reselect toggles back to it), +0x16dc a spare record used as the
  clipboard, +0x19b0 recall in progress (edits are not recorded), +0x19b1 preset load in progress (select returns 0
  at once). +0x19b6 / +0x19fe are scratch buffers for footswitch swaps [verified offline].
- **Record layout** (offsets from the record). [verified offline, emulated]
  - +0x000 `u8[40]` block on/off per position (1 = on); +0x028 a backup copy. A position is `dsp*20 + p`; p 0, 9 and
    19 (inputs and outputs) are not used; p 10 is handled per DSP (`0x2813a0c8` / `0x2814849c`).
  - +0x050 64 parameter entries of 7 bytes {controller index (0x40 = empty), tag, u32 value, footswitch LED state}.
    The same controller index sits in the same slot in all 8 records.
  - +0x210 19 Command Center entries of 9 bytes {slot id (0x18 = empty), 7 message bytes, state}.
  - +0x2bb used flag (0 until the snapshot is first used or edited), +0x2bc custom-name flag, **+0x2c0 f32 tempo**
    (default 120.0), +0x2c4 a byte written by the LED-colour command [inferred: LED colour], +0x2c5 EXP 1/2 toe state
    (default 2), **+0x2c6 the name** ("SNAPSHOT n" by default, 10 visible characters).
- **Seen on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] The model read back with eight records named "SNAPSHOT 1".."SNAPSHOT 8", tempo 120.0,
  EXP toggle 2, current snapshot 0 at `0x2818f2b3`, and a parameter-entry count of 2: the same as the number of
  controller assignments in use (controllers.md).
- **What a snapshot holds.** [verified offline] The parameter list holds **every parameter that has a controller
  assignment** (controllers.md, model `0x28180750`). A new assignment adds an entry to all 8 records
  (`0x280d9c34`, at most 64); clearing it removes the entry from all 8 (`0x280da8d4`). On recall an entry is applied
  when its controller is Snapshots (19) or None; an EXP 1-3 entry only when that pedal's position setting (66, 71,
  72) is 0 = Per Snapshot; footswitch and MIDI CC entries unless a per-record flag is set ([inferred] +0x40 for
  parameters, +0x32 for settings). Command Center entries take their bytes from the Command Center model
  (`0x280daafc` [inferred]); `0x280dbbcc` reads an entry's state [inferred].
- **Recording edits.** [verified offline] The listener `0x280d9fa4` stores block bypass changes, parameter changes
  and setting changes (including the Preset BPM when Tempo Select is Per Snapshot) into the current record, except
  while a recall is in progress, for changes made by recall itself, or when **Snapshot Edits** (setting 73) is 1 =
  Discard. On preset load it suspends, then resumes and takes a backup. Before a preset is saved, stock code calls
  `0x280dbd18(model)`, which copies the live state into the current record.
- **Recall.** [verified offline, emulated] `0x280db1ec(model, n)`, n 0..7, returns 0 or a negative error. It takes
  the model mutex, and each HelixCore call takes the core lock, so it can run from the UI, MIDI or USB task; do not
  call it while holding the model mutex. It applies block on/off through `0x281483d0` / `0x2814849c`, parameters
  through `0x2813abdc` or the settings setter, the tempo through setting 16, and Command Center entries through
  `0x280a2020`. **It does not repaint**: HX Edit's paste path calls `0x28092998` (view), `0x280929f8` (layer) and
  `0x28092a60` afterwards, and a feature should too. HX Edit hears of it through events 0xc02 (start) and 0xd02
  (end); app notices go through `0x280ea058`. Reading the current snapshot: the byte `0x2818f2b3` or
  `0x280dbbc0(model)` (no lock).
- **Copy, swap, rename.** [verified offline, emulated] `0x280d9570(model, dst, src, 1)` copies a whole record (name
  and colour included), `0x280d9680(model, a, b)` swaps two (the current index follows), `0x280dbc54(model, n, str)`
  renames (10 characters, sets the custom flag), `0x280dbc44(model, n)` returns the name. [verified offline]
  `0x280dbc94` restores the default name; `0x280d95d0` / `0x280d9624` copy to / paste from the clipboard. Re-select
  the current snapshot afterwards, as the UI does, to apply the result. Notices: 0x44114 rename, 0x44115 copy,
  0x44116 swap, 0x4411b default name.
- **Other calls.** [verified offline] `0x280db14c(model, pos, flag)` sets "follows snapshots" for a position (copies
  the live on/off into all 8 records); `0x280db13c` reads it. `0x280dc07c` stores the EXP toe state into the current
  record (unless Discard). `0x280d9a68` resets all records (preset load paths). `0x280db1b0` / `0x280db1dc` write /
  read the colour byte [inferred]. The layer-9 inspector `0x280d8594` offers copy, swap and swap of footswitch
  assignments (`0x280bcb90`) [inferred].
- **In the preset.** [verified offline, emulated] `0x280dc214` writes the model under preset key 10 (from the preset
  writer `0x280fba40`): {6 current, 7 Command Center count, 8 parameter count, 9 positions (40), 10 the 8 records
  (0 used, 1 Command Center list, 2 parameter list, 3 block states, 4 name, 14 custom flag, 5 tempo, 11 toe state,
  12 colour byte), 13 the follow flags}. `0x280dc8e4` reads it back [inferred].

### Tempo

- **Settings.** [verified offline] 14 Tempo Select (0 Per Snapshot, 1 Per Preset, 2 Global), 15 Global BPM, 16 Preset
  BPM, 13 Receive MIDI Clock, 76 Send MIDI Clock, 73 Snapshot Edits, 103 Snapshot Reselect.
- **Read the BPM.** [verified offline] `0x2813aefc(core, out)` with core = `0x28114a1c()` (the current preset's core)
  copies the effective tempo `{u8 3, f32 BPM}` under the core lock. In the core, +0x1268 is 1 for Global, +0x1269
  holds the Global BPM and +0x126e the Preset BPM, each `{u8 3, f32}` (`0x2813c784` picks one). `0x28150828(15 or
  16, out)` returns the setting (float at out+4).
- **Set the BPM.** [verified offline, emulated] `0x28150914(*(u32*)0x282c69b0, id, &{u8 3, pad[3], f32 bpm}, source)`
  with id 16 when Tempo Select is 0 or 1, or 15 when it is Global. It updates the store, sends the tempo to both DSPs
  and notifies listeners ([inferred] through `0x2813bb54`), so with Per Snapshot the snapshot listener stores it into
  the current record's +0x2c0. Stock sources: 3 tap, 7 the tempo inspector knob, 0xc snapshot recall. While the flag
  `0x2818a32c` is set (shown as "External"; [inferred] MIDI clock), ids 15/16 reach the DSP only from source 0xe.
- **Wrap tempo changes in the bracket.** `0x28148154(core, 1)` before and `(core, 0)` after, as tap and recall do.
  [verified on a unit] A tempo send without it shifts the delay pitch with Tap Tempo Pitch = Transparent (FINDINGS
  2026-11-15, the clock-stop bug).
- **Tap.** [verified offline, emulated] `0x280dd7c8()` takes no arguments: it averages the last 8 intervals at most,
  BPM = 60,000,000 / average microseconds, clamped to 40..240; a gap over about 1.71 s starts over. Emulated: four
  taps 500 ms apart give **120.0** to setting 16 (15 when Global). State: count `0x281b9f44`, intervals `0x281b9f48`,
  last tap time `0x281b9f70`. The tempo inspector is `0x280ddaf0` (paint) / `0x280ddd74` (knobs).

### Looper

- [verified offline] Looper blocks are kept in the list `0x281b8770` (mutex `0x281b8778`). `looper_command
  0x280c7604(cmd)` acts on every looper block: commands 0-4 and 9 each call one operation (`0x280c6d3c`,
  `0x280c6c80`, `0x280c67a8`, `0x280c6b40`, `0x280c6dec`, `0x280c6e90`), 5-8 set flags and send parameters, 10 opens
  the looper footswitch view. `0x280c622c` turns a command into a
  parameter write (tables `0x280c78dc` index / `0x280c78ec` value); four models resolve a different parameter.
- [verified offline] State listeners are in `0x281b8768` (mutex `0x281b8760`), called by `0x280c61f4(state, ctx)`.
  Looper actions echo CC 60-66 out (midi.md); `0x280c6d3c` (stop) [inferred] echoes CC 61 value 0.
- Entry points from outside: MIDI CC 60-63, 65-67, the footswitch function types 0xf..0x14, and Command Center types
  16/17.

## Open questions

- **+0x2c4 and +0x2c5 names** (LED colour; EXP toe state). Settle with an HX Edit USB capture of a snapshot colour
  change, or a RAM peek of `0x2818dbdc + n*0x2d4 + 0x2d0`.
- **The flag that skips footswitch and CC entries on recall** (+0x40 / +0x32). Settle with a static read of
  `0x2807d45c`, then a peek after toggling it.
- **One-DSP recall**: the bytes `0x2818f624` / `0x28093ed0` limit recall to one DSP's 20 positions and drive the
  backup (`0x280dc0d8` / `0x280dc134`); which mode sets them is open. Settle with a RAM peek on a normal preset.
- **The preset parser `0x280dc8e4`** and the serializer's compact form. Settle offline by emulating the parser on
  the serializer's output.
- **On/off polarity** rests on `0x2811f20c` returning the bypass value [inferred]. Settle with a peek of a record
  with one block off.
- **Looper command numbers** to user actions (record, play, overdub...). Settle with a static read of the four
  operations, or MIDI CC tests.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x28092998` | app_reshowView | H | mask bit 0 |
| `0x280929f8` | app_reshowLayer | H | mask bit 1 |
| `0x280a1d00` | cc_snapshotCommand | H | command-center action byte: 1 next, 2 previous, >=3 select (byte-3) |
| `0x280a2020` | cc_fireSwitch | H | (cc, slot, pressed, ?) footswitch/toe command on press/release: CC, CC toggle, Bank/Prog, Note on/off, MMC, Ext Amp outputs 0x36/0x37, CV out, Hotkey, HX ... |
| `0x280c61f4` | looper_notifyListeners | H | Calls every looper-state listener in list 0x281b8768 (mutex 0x281b8760) with (state, ctx) |
| `0x280c622c` | looper_sendParam | H | Sets a looper block parameter through HelixCore_2813abdc: normal loopers use tables 0x280c78dc (param index) / 0x280c78ec (value) for 13 commands; models ... |
| `0x280c6d3c` | looper_stop | M | Stop op: sends the looper params for the current state (+0x56), clears it, and echoes CC 61 value 0 through midiIO_send |
| `0x280c7604` | looper_command | H | For each looper block in list 0x281b8770 (mutex 0x281b8778): cmd 0-3 -> ops 0x280c6d3c/0x280c6c80/0x280c67a8/0x280c6b40, 4 -> 0x280c6dec, 5/6 and 7/8 set flags ... |
| `0x280d8594` | sfvCopyInsp_onKey | M | layer-9 inspector confirm: mode +0x1c 0 copy snapshot +0xc->+0xd then select dst, 1 swap +0xc/+0xd then select, 2 swap FS assignments 0x280bcb90; 3..6 other confirm ... |
| `0x280d9570` | snapshot_copy | H | (model, dst, src, full) dst,src<8 -> copyRecord, notify 0x44115 {src,dst}; used by 'Copy Snapshot' (0x280d8594 case 0, full=1) and select |
| `0x280d95d0` | snapshot_copyToClipboard | H | current record -> clipboard model+0x16dc (editor cmd 0x5a 'Z') |
| `0x280d9624` | snapshot_pasteClipboard | H | clipboard -> current record (editor cmd 0x5a '\['; the caller then re-selects the current snapshot) |
| `0x280d9680` | snapshot_swap | H | (model, a, b): swap two whole records (blocks, entries, tempo, LED, pedal, name, custom flag), both marked valid, current index follows, notify 0x44116 |
| `0x280d9a68` | snapshot_resetAll | H | clear both entry counts, all positions follow snapshot, re-init all 8 records with default names (preset load paths) |
| `0x280d9c34` | snapshot_recordParam | H | (model, ctlIdx, value5): update the current record's entry for controller-assignment ctlIdx (unless Discard) or append a new entry to all 8 records; count model+0x16d5 ... |
| `0x280d9fa4` | snapshot_coreListener | H | model+0 listener: preset load 1/5 suspend, 1/6 resume + backup; 2/0xd clears recall flag; kind 5 bypass events store block on/off (ignored while recalling or source 4) ... |
| `0x280da8d4` | snapshot_removeParam | H | (model, ctlIdx): delete that param entry from all 8 records, shift the rest, count-1 (called when a controller assignment is cleared) |
| `0x280daafc` | snapshot_addCc | M | (model, ccId<19, state): add/refresh a Command Center entry, 7 message bytes copied from commandCenterModel+0x8c+id*7; count model+0x16d6 |
| `0x280db13c` | snapshot_getBlockFollows | H | (model, pos) -> model+0x16ac\[pos\] (pos>=40 -> 1) |
| `0x280db14c` | snapshot_setBlockFollows | H | (model, pos, flag): model+0x16ac\[pos\]=flag, copies live block on/off into all 8 records, hdi event 0xe02, notify 0x4411a if changed (editor cmd 0x66, edit inspector) |
| `0x280db1b0` | snapshot_setLedColor | M | (model, n, v) writes +0x2d0, notify 0x44119 (editor cmd 0x62 byte +0x25); 'LED colour' meaning inferred from HX Edit's snapshot attrs |
| `0x280db1dc` | snapshot_getLedColor | M | (model, n) -> +0x2d0 byte; same naming gap |
| `0x280db1ec` | snapshot_select | H | select/recall snapshot (model, n<8) -> 0 or -0x2e; reselect toggles back if setting 103; invalid target gets a copy of current without core calls; else per position ... |
| `0x280dbbc0` | snapshot_getCurrent | H | returns model+0x16d7 (no lock); 17 callers |
| `0x280dbbcc` | snapshot_getCcState | M | (model, ccId) -> state byte of that CC entry in the current record (0 if absent) |
| `0x280dbc44` | snapshot_getName | H | (model, n) -> &name (model+n*0x2d4+0x2d2), NUL-terminated <=10 chars |
| `0x280dbc54` | snapshot_rename | H | (model, n, name): custom flag=1, strncpy 10 into +0x2d2, notify 0x44114 (editor cmd 0x59) |
| `0x280dbc94` | snapshot_resetName | H | custom flag=0, name back to 'SNAPSHOT n+1', notify 0x4411b |
| `0x280dbd18` | snapshot_captureLive | H | before preset save (editor 0x45-0x47, save view): copy live block on/off, param values, CC states, Preset BPM (if Per Snapshot) and EXP toggle into the current record |
| `0x280dc07c` | snapshot_setPedalState | H | stores EXP toggle state 1/2 into current record +0x2d1 unless Snapshot Edits=Discard; called by EXP toggle 0x280b4e44; recalled at the end of select |
| `0x280dc178` | snapshotModel_init | H | boot constructor (app init 0x280933bc): clear 0x1a48 B, mutexes, listener ptr, all positions follow snapshot, names 'SNAPSHOT n', tempo 120, empty lists |
| `0x280dc214` | snapshot_serialize | H | msgpack map {6 cur, 7 nCC, 8 nParam, 9 40, 10 \[8 x {0 valid, 1 CC list, 2 param list, 3 \[40 x \[false, not-on\]\], 4 name, 14 custom, 5 f32 tempo, 11 pedal, 12 LED}\] ... |
| `0x280dc8e4` | snapshot_deserialize | M | parses the same map back (keys 6/7/8 seen); per-snapshot body not fully read |
| `0x280dd7c8` | tapTempo_onTap | H | tap: interval from micros, >1714286 us restarts; average of up to the last 8; BPM=60e6/avg clamped 40..240; setting 16 (Tempo Select<2) or 15 (Global) via 0x28150914(src ... |
| `0x280ddaf0` | tempoInsp_paintKnob | H | draws one tempo knob; shows "External" when mode flag 0x2818a32c set |
| `0x280ddd74` | tempoInsp_onKnob | H | steps the knob's setting and writes it through 0x28150914 source 7; locked for Tempo/BPM when mode flag set |
| `0x280ea058` | editor_postNotice | M | (id, payload64): queues an editor notification job; footswitch ids: 0xc10b assigned, 0xc10d node removed, 0xc10e switch label/colour/momentary changed, 0xc10f switch ... |
| `0x280fba40` | preset_serializeRest | H | key 3 (0x280c145c), key 4 (0x280aa63c), key 2 (0x280a35c4), key 5 (map16 of 86 settings ids from u16 table 0x280fef58, id 16 from the core), key 6 {0x62 selected block ... |
| `0x28114a1c` | core_ctx | H | ir_title CTX_FN (thunk 0x281474c0) |
| `0x2813a0c8` | core_getSplitBypass | H | (preset, path, &out) -> split element bypass via core+0x10ac (true = active) |
| `0x2813abdc` | helixCore_setParam | M | (preset, position, paramRef{model sel -2/-3, ...}, value{u8 type,val}): set one parameter of the element at a position; split/merge positions special-cased; block path ... |
| `0x2813aefc` | helixCore_getTempo | H | (core, out5) copies the effective tempo {u8 3, f32 BPM} under the core lock |
| `0x2813bb54` | helixCore_notifySetting | M | after a global DSP setting changes: calls core listener core\[0x10b1\] with {kind 9, sub 0x19, id, tag+u32}; this is how a BPM change reaches snapshot_coreListener and ... |
| `0x2813c784` | helixCore_tempoPtr | H | core+0x1268 u8 source (1=Global): returns core+0x1269 Global BPM else core+0x126e Preset BPM (each {u8 tag 3, f32}); written by 0x2813c5e0 for ids 14/15/16 |
| `0x28148154` | helixCoreExt_tempoBracket | M | (repo name BRACKET) |
| `0x281483d0` | core_setBlockEnabled | M | (preset, blockPos, enabled, notify): decodes the position, sets the block enable in the core DSP model under dsp_model_lock, then notifies (0x2813ba30). Gap: inner core ... |
| `0x28150914` | setting_setById | H | (ctx=*(0x282c69b0), id<0x17e, &{u8 tag, u32}, source) -> setting_set 0x2814f448; ids 15/16 need tag 3 (float) and go to both DSPs (sub 0x84) only while mode flag ... |
| `0x281567e0` | veneer_mutex_lock | H | veneer to 0x10089149; paired with unlock around store critical sections |
| `0x281569f8` | veneer_mutex_unlock | H | veneer to 0x10089169 |
| `0x28180750` | g_controllersModel | H | Controller-assignment model (getter 0x280928ac): +0 preset-event handler ptr (0x280a9aa9), +4 mutex, +0xc+8*src list head per source (20), +0xac+8*src 2nd list ... |
| `0x2818a32c` | g_navRequestedOverlay | H |  |
| `0x2818dbdc` | g_snapshotModel | H | snapshot model object, 0x1a48 B, returned by app_280928c4; +0 listener fn 0x280d9fa5, +4 mutex, +0xc 8 snapshot records of 0x2d4, +0x16ac u8\[40\] per-position 'bypass ... |
| `0x2818dbe8` | snapshotRecord[8] | H | record n at 0x2818dbe8+n*0x2d4 (model+0xc): +0 u8\[40\] block on/off per position, +0x28 u8\[40\] backup, +0x50 64x7 param entries {ctlIdx(0x40 free), tag, u32 value, u8 ... |
| `0x2818f2b2` | g_currentSnapshot | H | current snapshot index u8 0..7 (model+0x16d7); read by snapshot_getCurrent, MIDI CC69, FS up/down, editor cmd 0x17; written only by select/swap/parse |
| `0x2818f624` | g_singlePathMode | M | when 1 the home view lays out and paints only the path in byte 0x28093ed0 (rows at y 162/234); what sets it not traced |
| `0x281b9f44` | g_tapState | H | tap state: 0x281b9f70 last tap us, 0x281b9f44 count, 0x281b9f48 u32\[8\] intervals, 0x281b9b42 armed, 0x281b9b43 ring full, 0x281b9b40 LED ring flashing |
