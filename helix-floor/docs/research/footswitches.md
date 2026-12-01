# Footswitches: assignments, labels, LED rings, scribble strips

How firmware 3.80.0 keeps the current preset's footswitch setup, what happens when a switch is pressed, and how the
LED rings and scribble strips are painted. It is written for a feature that wants to change what a switch shows or
does. All addresses are in Entry 0 (the ARM main program); code is Thumb, so add 1 to call. Switch numbers `fs` are
0..11 for FS1..FS12 and 12 for the EXP toe switch. Controller assignments driven by a switch and the Command Center
have their own note (controllers.md); snapshot and looper switches are in snapshots.md.

## At a glance

A footswitch press in stomp mode:

```mermaid
flowchart TD
    scan["GPIO scan 0x2808b7e0 (10 ms task)"] --> post["ui_postEvent 0x2808b668<br/>class 1, code 0x20+fs, 1 press / 2 release"]
    midi["MIDI CC 49-59 (key ring, see midi.md)"] --> post
    post --> lis["listener perfV-sw 0x280b7fd8<br/>(context 0x281854a0)"]
    lis --> sw["0x280b7a04(view, fs)<br/>first commits a pending assignment 0x280bfc8c"]
    sw --> tab{"function type of the switch<br/>table 0x28185324"}
    tab -->|"2 stomp"| st["0x280b6320(view, fs)<br/>walks the switch's nodes"]
    tab -->|"other types"| other["tap/tuner, bank, preset, snapshot,<br/>mode, looper"]
    st -->|"node type 1, block"| core["0x281483d0(preset, block, on, 1)"]
    st -->|"node types 2 and 4"| ctl["ctrl_apply 0x280a7950<br/>source fs+6, 1.0 or 0.0"]
    st -->|"node type 3"| cc["Command Center 0x280b52bc"]
    st --> paint["repaint 0x280b6238, per switch 0x280b41cc"]
    paint --> recs["ring records 0x281751c0<br/>strip records 0x28174a38"]
    recs --> task["panel task 0x28089844<br/>sends dirty records to the panel MCU"]
```

## Key facts

- **The model.** [verified offline] `fsStompModel` is one global object at `0x281855bc` (0x1880 bytes, getter
  `0x280928d4`). +0 is its core-notice handler (`0x280bfe2c`), +4 a mutex that every accessor takes, +0xc/+0x10 a
  pending-assign callback and context, +0x14 the pending flag, +0x18 the pending block position. It holds the
  **current preset's** setup: it is written into the preset under key 3 by `0x280c145c` (called from the preset
  writer `0x280fba40`) and read back by `0x280c1704` [inferred: the per-key part was not traced]. A preset without
  that section gets the defaults from `0x280bd14c`.
- **Switch slots.** [verified offline] Slot `fs` is at `0x281855dc + 0x20*fs` (13 slots): +0 the head of its node
  list, +8 momentary, +9 custom-label flag, +0xa the label (16 characters and a NUL), +0x1b custom-colour flag,
  +0x1c colour index.
- **Assignment nodes.** [verified offline] Each switch has **at most 8** nodes, node `j` at
  `0x2818577c + 0x1c0*fs + 0x38*j`: +0/+4 list links, +8 `j` (8 = free), +9 type, +0xc block position or target,
  +0x10..+0x1c type-specific, +0x20 on, +0x21 R,G,B auto colour, +0x24 name (16 characters and a NUL), +0x35 a
  path-hidden flag. Types: 1 block bypass, 2 controller (a parameter), 3 Command Center item. Type 4 carries a u16 at
  +0x10 [inferred].
- **Colours.** [verified offline] Index 0..11 = Auto, White, Red, Dark Orange, Light Orange, Yellow, Green,
  Turquoise, Blue, Violet, Pink, Off (names at `0x280c1da0`). `0x280bdef0(model, idx, on)` gives the LED colour as
  `0x00BBGGRR`, bright when on and dim when off; `0x280bdfd0(model, fs)` does the same from the slot and the first
  node's state. **Auto** uses the block category's colour: `0x2808ad58(category, on)` returns a pointer to three
  bytes R, G, B (table `0x2808ae40`). This corrects the older notes, which called it an image-id lookup.
- **Labels.** [verified offline] With no custom label, `0x280bdd20` builds one: the node's name (or the favourite's
  name) for one visible node, "MULTIPLE (n)" for two or more. `0x280be2b0` fills a block node: type 1, on = the
  block's enable, the model name (or Input / Output / Split / Join / Impulse Response), the category colour.
- **The function table.** [inferred] `0x28185324` (getter `0x280928cc`) holds each switch's function: type at
  +4+2*fs, argument at +5+2*fs. Types: 1 tap/tuner, 2 stomp, 3/4 bank up/down, 5/6 preset +/-, 7/8 snapshot +/-,
  9/10 mode change, 0xd direct preset and 0xe direct snapshot (the argument is the number), 0xf..0x14 looper
  actions. 0xb, 0xc and anything past 0x14 do nothing. Setter `0x280b3050(table, fs, type)` (only one switch may
  hold type 0xc), getter `0x280b3048`. [verified offline] The dispatch is a jump on `type-1` at `0x280b7a70` through
  the 20-entry table `0x280b7a7c`; a type above 0x14 takes the `bhi` at `0x280b7a74` to the return at `0x280b7a60`.
- **The press chain.** [verified offline] The GPIO scan `0x2808b7e0` posts class-1 events with code `0x20+fs`
  ([verified on a unit] codes 0x20..0x2C, ui.md). The overlay handler `0x280b90d0` registers the listener
  `perfV-sw` (`0x280b7fd8`) when the footswitch overlay is shown, repaints every switch, and on hide unregisters it
  and turns all rings off. The listener marks `pressed[fs]` (view +0x6b) and calls `0x280b7a04(view, fs)` on a press
  and again on a release. Code 0x2C (toe) flips the EXP state at view +0x41 between 1 and 2 and calls it with fs 12.
- **Stomp toggle.** [verified offline] `0x280b6320(view, fs)` runs on press, and on release too only when the slot
  is momentary. For each node: type 1 flips +0x20, refreshes the colour and calls `0x281483d0(preset, blockPos, on,
  1)` ([inferred] sets the block's enable in the core under the DSP model lock and notifies); looper blocks go to the
  looper code instead. Types 2/4 flip and drive controller source `fs+6` with 1.0 or 0.0 through `ctrl_apply
  0x280a7950`. Type 3 fires the Command Center (`0x280b52bc`). The first node also selects its block and opens its
  editor. HX Edit is told through `0x280ea058` [inferred]: notices 0xc10b assigned, 0xc10d node removed, 0xc10e
  label / colour / momentary changed, 0xc10f switch toggled.
- **The perform view.** [inferred] The footswitch overlay's data is at `0x281854a0` (0x118 bytes): +0x40 footswitch
  mode, +0x41 EXP toe state, +0x48 selected switch, +0x6b `pressed[12]`, +0x83 press latch, +0xb0 stomp switch count.
- **Repaint.** [inferred] `0x280b6238` repaints all switches for the current mode; in stomp mode it calls
  `0x280b510c`, which calls `0x280b41cc(view, fs, 1)` per switch (the preset and snapshot layouts use `0x280b3970` /
  `0x280b544c`). `0x280b41cc` writes the strip title (custom or auto label), sets the ring lit with the node colour
  (or the slot's custom colour), dim or off when the block is off. `0x280b510c` skips function types it does not know.
- **LED ring records.** [verified offline] 12 records of 0xc bytes at `0x281751c0` (FS1..FS12): +0 index (filled on
  send), +1 mode code, +4 a u32 value (blink timing or level), +8/+9/+0xa R, G, B. Dirty bytes `0x28174a2c`.
  `0x2808a1d8(fs, m)` maps m 0/1/2/3 to codes 1 (off), 2 (lit), 6, 10. `0x2808a17c(fs, 0x00BBGGRR)` sets the
  colour. Both take the lock `0x28173a08`, mark the record dirty and wake the panel task.
- **Scribble strip records.** [verified offline] 13 records of 0x4a bytes at `0x28174a38` (12 = the EXP indicator):
  +2 changed-field bits (2 title, 4/8 line 0/1), +4..+7 style bytes, +8 title (21 characters), text lines of 12
  characters at +0x21 and +0x31, two 6-byte slots at +0x3d. Dirty bytes `0x28174a1c`. `0x2808a420(strip, str)` sets
  the title; `0x2808a524(strip, line, str)` sets a line.
- **Seen on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] In preset mode the strip records held what the strips show: the preset names as
  titles with "01A".."02D" on line 0, "HOLD FOR TUNER" / "TAP", "HOLD TO EDIT", "BANK", "EXP 1" / "EXP 2"; byte +0
  was 0 in every record. The preset rings were colour `ff0003` (the Amp family colour of `0x2808ad58`) in mode 1,
  except the selected preset's ring in **mode 2**; the TAP ring was mode 2 with **word +4 = 500, the blink period
  in ms at 120 BPM**.
- **Panel task.** [verified offline] `0x28089844` waits on `0x281752fc`, copies dirty ring records and sends each
  with `0x28156a40(3, record, 0xc)`, then dirty strip records with `0x28156a40(2, record, 0x4a)` to the front-panel
  MCU. The other buttons' LEDs (codes 0-5, 8, TAP) use `0x2808c0a4`, not these records.
- **Assigning.** [verified offline] `0x280bf734(model, fs, blockPos, 1)` moves the block from any other switch and
  adds a type-1 node in the first free slot; 0 clears the switch. It returns a negative code when the switch is full
  (-0x1f) or for a looper on fs 12, notifies HX Edit and tells preset management. `0x280bc9dc(model, fs, j)` removes
  one node (an empty switch also loses its momentary, label and colour flags). "Press a switch to assign" is armed by
  `0x280be60c(model, cb, ctx, blockPos)` (the bypass-assign page `0x2809ed38` does this [inferred]) and committed by
  `0x280bfc8c` on the next press (-0x1e and -0x22 refuse looper moves).
- **Core sync.** [inferred] `0x280bfe2c`, called from the app's notice fan-out `0x2809016c`, keeps nodes in step on
  snapshot change, preset load and block moves or deletes. Wah, volume and whammy blocks land on fs 12 from there.

## Hook points

All calls take `model = 0x281855bc` and `fs` 0..12 unless noted. [verified offline] unless tagged.

- **Assign a block** to a switch: `0x280bf734(model, fs, blockPos, 1)`. Saved with the preset, HX Edit notified.
- **Set a saved label**: `0x280bde54(model, fs, str)` (16 characters) then `0x280bdea0(model, fs, 1)`, then
  `0x28092a60()` to re-show the overlay, the same order as the editor's handlers `0x280f2f48` / `0x280f2f88`.
  It marks the preset changed.
- **Set a saved colour**: `0x280be100(model, fs, idx)` then `0x280be144(model, fs, 1)`, then re-show (handlers
  `0x280f2fb8` / `0x280f2ff8`). **Momentary**: `0x280be1c8(model, fs, 1)` (handler `0x280f2f08`); it also tells the
  Command Center switch `fs+6`.
- **Temporary text or colour (not saved)**: `0x2808a420(fs, str)` (21 characters), `0x2808a524(fs, line, str)`
  (12 characters), `0x2808a17c(fs, 0x00BBGGRR)` with `0x2808a1d8(fs, 1)`. The setters lock and wake the task
  themselves. Stock code repaints on every refresh, so re-apply after `0x280b41cc` returns (one switch) or after
  `0x280b6238` returns (all switches).
- **A new switch action.** Write an unused type (for example 0x15) to `0x28185324 + 4 + 2*fs` and patch the `bhi` at
  `0x280b7a74` to a trampoline (at that point r4 = fs, r5 = view, r3 = type-1), or point the do-nothing entries for
  0xb / 0xc (`0x280b7aa4` / `0x280b7aa8`) at the handler. The feature paints its own strip and ring, since
  `0x280b510c` skips unknown types. [inferred] The code that fills the table per footswitch mode (not traced) may
  overwrite the type.
- **Watch every switch event without patching**: register another class-1 listener (ui.md). It runs next to
  `perfV-sw` but cannot stop the stock action.

## Open questions

- **Strip style bytes and ring codes 6 / 10.** Settle with a read-only RAM peek of `0x28174a38` / `0x281751c0`
  while changing footswitch modes, or by reading the panel MCU firmware.
- **Who fills `0x28185324` per footswitch mode**, and the view fields +0xb7 / +0xba. Settle with a peek while
  changing Global Settings > Footswitches, plus static reads of `0x280b5b38` / `0x280b6a3c`.
- **The preset section 3 keys on load** (the jump table in `0x280c1704`). The writer's keys are known: 7 the EXP toe
  byte, 8 an array of 13 switches (10 slot, 11 node, 12 momentary, 13 label flag, 14 label, 15 colour flag, 16
  colour). Settle by comparing an HX Edit preset export with a RAM peek of the model.
- **Editor command ids** for the handlers `0x280f2e48..0x280f2ff8`, and the fields of node types 2 and 4. Settle
  with an HX Edit USB capture of footswitch assign, label and colour edits.
- **Hold and touch codes 0x14..0x1f** in `0x280b7fd8` (touch to select, hold for the tuner) are not traced. A static
  read settles it.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x28089844` | uiDisplay_stripTask | H | task: waits sem 0x281752fc; copies dirty ring records to 0x28175250 and sends each with uiComm 0x28156a40(3, rec, 0xc); copies dirty strip records to 0x28174dfc, clears ... |
| `0x2808a17c` | uiDisplay_setLedRingColor | H | (fs<12, 0x00BBGGRR): stores R,G at +8 and B at +0xa of the ring record, marks dirty, signals the strip task (sem 0x281752fc) |
| `0x2808a1d8` | uiDisplay_setLedRingMode | H | (fs<12, m): m 0->code 1 (off), 1->2 (lit), 2->6, 3->10 at record +1, marks dirty, signals |
| `0x2808a420` | uiDisplay_setStripText | H | (strip<13, str) guard, worker 0x2808a426: copies up to 21 chars + NUL to record +8, sets bit 2, signals; line text 0x2808a524/0x2808a52a (12 chars at +0x21+0x10*line) |
| `0x2808a524` | uiDisplay_setStripLine | H | checked entry (strip <= 12) of 0x2808a52a |
| `0x2808ad58` | ui_categoryLedColour | H | (category, on) -> pointer to 3-byte R,G,B LED colour in table 0x2808ae40..0x2808ae8f (4 light orange, 5/6 yellow, 7 blue, 8 green, 9 dark orange, 10-13 violet ... |
| `0x2808b668` | ui_postEvent | H | synchronous dispatch to listeners of event class; drops classes 1,2,6 while \[0x28177adc\] |
| `0x2808b7e0` | ui_scanFootswitches | H | 13 switches, posts class 1 codes 0x20+k (1 press,2 rel,3 rel-before-hold,5 hold) |
| `0x2808c0a4` | ui_setPanelButtonLed | H | (keyCode, on): non-footswitch button LEDs (codes 0-5, 8, 0x1f TAP) mapped to LED ids for 0x10006558; not used for the footswitch rings |
| `0x2809ed38` | bypassAssign_onKey | M | bypass-assign inspector key handler: arms/cancels the pending 'press a footswitch' assignment, Knob 1 press etc.; unassigns via fsStompModel_280bd8a8 + 0x280bd48c. Gap ... |
| `0x280a7950` | ctrl_apply | H | (model, src, cc#, float bits in r3, soft-float) walks the source's list; kind0 lerps min..max (bool: <0.5 min) and sets the block param via HelixCore_2813abdc; kind1 ... |
| `0x280b41cc` | fsPerf_paintStompSwitch | M | (view, fs, hasNodes): writes the scribble strip (label = custom label or auto label, text via 0x2808a420) and LED ring (mode 1 + colour: node RGB, or slot colour if ... |
| `0x280b6238` | fsPerf_refreshAll | M | repaints the footswitch strips/LEDs for the current mode (stomp 0x280b510c -> per switch 0x280b41cc; preset/snapshot layouts 0x280b3970/0x280b544c), then EXP, tap LED. ... |
| `0x280b6320` | fsPerf_stompToggle | H | (view, fs): walks the switch's node list; type 1: toggle node+0x20, refresh colour, call HelixCoreExtensions_281483d0(preset, blockPos, on, 1) (looper blocks go to ... |
| `0x280b7a04` | fsPerf_doSwitch | H | (view, fs): commits a pending assignment if armed, then dispatches on the switch function type (table 0x28185324): type-1 index jump at 0x280b7a70 'subs r3,#1; cmp ... |
| `0x280b7a7c` | fsPerf_typeJumpTable | H | 20 Thumb targets for types 1..0x14: 1 tap/tuner, 2 stomp 0x280b7c5b, 3/4 bank up/down, 5/6 preset +/-, 7/8 snapshot +/-, 9/10 mode change, 0xb/0xc no-op (0x280b7a61) ... |
| `0x280b7fd8` | fsPerf_onKey | H | 'perfV-sw' class-1 listener (ctx 0x281854a0): press (value 1) of code 0x20+k (k<12) sets pressed\[k\] (view+0x6b+k) and calls 0x280b7a04(view, k) once; release (value 2) ... |
| `0x280b90d0` | fsPerf_overlayHandler | H | overlay handler (no Ghidra function): on show registers 'perfV-sw' listener (handler 0x280b7fd8, class 1) and repaints all strips via 0x280b6238; on hide unregisters and ... |
| `0x280bc9dc` | fsStomp_unassignNode | H | (model, fs, j): unlinks node j; if the switch list becomes empty, clears all 8 nodes and the momentary/label/colour flags; posts 0xc10d and core notice (twin 0x280bc85c ... |
| `0x280bdd20` | fsStomp_autoLabel | H | (model, fs, out): auto label when no custom label: "MULTIPLE (n)" for n>=2 visible nodes, favourite name or node name for one node |
| `0x280bde54` | fsStomp_setLabel | H | (model, fs, str): copies up to 0x11 bytes (16 chars + NUL) into slot +0xa under the model mutex; editor cmd handler 0x280f2f48 calls it then setLabelFlag(1) |
| `0x280bdea0` | fsStomp_setLabelFlag | H | (model, fs, on): writes slot +9, posts editor notice 0xc10e {3, fs} and marks preset changed (0x281049f0); getter 0x280bde80, label pointer getter 0x280bde34 |
| `0x280bdef0` | fsStomp_colourIndexToRgb | H | (model, idx, on) -> 0x00BBGGRR LED colour, bright when on (e.g. Red ff,00,03), dim when off (0c,00,02); 0x280bdfd0 is the same for (model, fs) using the slot colour and ... |
| `0x280be100` | fsStomp_setColourIndex | H | (model, fs, idx 0..11 = Auto, White, Red, Dark Orange, Light Orange, Yellow, Green, Turquoise, Blue, Violet, Pink, Off; names at 0x280c1da0 stride 0x10): writes slot ... |
| `0x280be144` | fsStomp_setColourFlag | H | (model, fs, on): writes slot +0x1b (use the custom colour), posts 0xc10e, marks preset changed; getter 0x280be124 |
| `0x280be2b0` | fsStomp_fillBlockNode | H | (model, fs, j, blockPos): reads block type/state from the core, writes type 1, on = enabled, name (model name, or Input/Output/Split.../Join/Impulse Response), RGB from ... |
| `0x280be60c` | fsStomp_armPendingAssign | H | (model, cb, ctx, blockPos): arms 'press a switch to assign' (+0x14 = 1); 0x280be600 reads, 0x280be604 clears; armed by bypassAssignInspView 0x2809ed38 |
| `0x280bf734` | fsStomp_assignBlockBypass | H | (model, fs, blockPos, assign): assign=1 moves the block from any other switch and adds a type-1 node in the first free slot (-0x1f = full, or looper on fs 12); assign=0 ... |
| `0x280bfc8c` | fsStomp_commitPendingAssign | H | (model, fs): on the next switch press, assigns the pending block (0x280bf734) and calls cb(ctx); returns -0x1e looper switch, -0x22 looper to populated switch, -0x1f ... |
| `0x280bfe2c` | fsStomp_onCoreNotice | M | notification observer installed at model+0; called by the app notice fan-out 0x2809016c; keeps assignments in sync on snapshot change (2,0xd), preset load (1,6), block ... |
| `0x280c145c` | fsStomp_serialize | H | writes the model as msgpack map {7: EXP mode byte (view+0x41), 8: array\[13\] of node maps}; each node map: 10 slot, 11 node (0x280c0d80: 5 name, 6 RGB, 7 on, 8 target ... |
| `0x280c1704` | fsStomp_deserialize | M | (buf, len, model, 0): clears all 13 switches then parses key 7/8/5 of preset section 3; called by preset load 0x280fdeb4 / 0x280fe4e0; with no section 3 ... |
| `0x280ea058` | editor_postNotice | M | (id, payload64): queues an editor notification job; footswitch ids: 0xc10b assigned, 0xc10d node removed, 0xc10e switch label/colour/momentary changed, 0xc10f switch ... |
| `0x281483d0` | core_setBlockEnabled | M | (preset, blockPos, enabled, notify): decodes the position, sets the block enable in the core DSP model under dsp_model_lock, then notifies (0x2813ba30). Gap: inner core ... |
| `0x28174a38` | g_stripRecords[13] | H | 13 scribble-strip records of 0x4a B (0..11 = FS1..FS12, 12 = EXP indicator): +2 u16 changed-field bits (2 title, 4/8 line 0/1, 0x10/0x20 slot 0/1, 0x40 blank, 0x80 ... |
| `0x281751c0` | g_ledRingRecords[12] | H | 12 LED-ring records of 0xc B (FS1..FS12): +0 index (filled on send), +1 mode code (1 off, 2 lit, 6, 10), +4 u32 value (blink/level, e.g. 0x14d, 500), +8 R, +9 G, +0xa B ... |
| `0x28185324` | g_fsFunctionTable | M | per-switch function table (app_280928cc): +4+2*fs u8 type, +5+2*fs u8 arg (preset/snapshot number for 0xd/0xe); setter 0x280b3050(table, fs, type) (only one switch may ... |
| `0x281854a0` | g_fsPerformView | M | footswitch overlay 0 data (0x118 B, app_28092844): +0x1c listener (class 3 tick, handler 0x280b6e60), +0x38 notice handler 0x280b712c, +0x40 footswitch mode, +0x41 EXP ... |
| `0x281855bc` | g_fsStompModel | H | fsStompModel object (0x1880 B, ends 0x28186e3c), returned by app_280928d4: +0 notify handler ptr (0x280bfe2d), +4 mutex, +0xc/+0x10 pending-assign callback/ctx, +0x14 ... |
| `0x281855dc` | fsStomp_switchSlot[13] | H | per-switch slot 0x20 B (fs 0..11 = FS1..FS12, 12 = EXP toe switch): +0 list head/sentinel (8 B), +8 u8 momentary flag, +9 u8 custom-label flag, +0xa char label\[17\] (16 ... |
| `0x2818577c` | fsStomp_assignNode[13][8] | H | assignment node 0x38 B: +0 next, +4 prev, +8 slot j (8 = free), +9 type (0 none, 1 block bypass, 2 controller/param, 3 Command Center item, 4 type-4 with u16 at +0x10 ... |
