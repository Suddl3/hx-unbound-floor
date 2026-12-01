# DSP flow: blocks, slots, routing and limits on the ARM

How the Floor's ARM main program (firmware 3.80.0, Entry 0) turns the blocks of a preset into DSP slots, routing and
messages: the HelixCore and appDsp layers, the per-DSP flow data, the 16 fx records, the block-move engine and the
rules that decide whether a block fits (type limits and the DSP cost cap). ARM addresses are Thumb code addresses:
even, add 1 to call. The messages themselves are in [dsp_messages.md](dsp_messages.md), the DSP side in
[dsp_core.md](dsp_core.md). Function names are ours.

## At a glance

One DSP's routing rows. Path A is the pre, upper and post rows together (8 positions); path B is the lower row
(8 positions). How the rows join is read from their names and the move engine [inferred]:

```mermaid
flowchart LR
    IN["input"] --> PRE["pre row: pre.n"]
    PRE --> SPLIT{"split"}
    SPLIT --> UP["upper row: upper.n"]
    SPLIT --> LOW["lower row: lower.n, path B"]
    UP --> JOIN{"join"}
    LOW --> JOIN
    JOIN --> POST["post row: post.n"]
    POST --> OUT["output"]
    FX["fx.0 .. fx.15 harness slots"] -.->|"type 0x23 binds a position"| UP
```

## Key facts

- **Layers.** [verified offline] UI and USB editor -> HelixCore (core object, pointer at `0x284e5758`) -> appDsp
  (embedded at core+`0x505C`) -> the DSP interface wrappers `0x28116710..0x2811684c` -> the kernel's DSP manager. The
  HelixCore holds 32 blocks (core+`0x14`, `0x54` bytes each, index row x 8 + column, rows 1A, 1B, 2A, 2B); each
  block names its appDsp element. Path 1 runs on DSP 0 and path 2 on DSP 1 (root graphs `HD2_AppDSP0` / `HD2_AppDSP1`, with the
  input elements `HD2_AppDSPFlow1Input` / `HD2_AppDSPFlow2Input`).
- **Flow data.** [verified offline] appDsp's flow data holds one `0xB424`-byte record per DSP, set up by
  `0x281252ac` -> `0x28119ca4(appDsp, flow, dsp, root slot, 13)`, then global fields from +`0x16848` (the amp-type
  block list, the DSP count at +`0x16878`, the per-DSP `0x0F` refcounts at +`0x1687A`). Per DSP:
  - +`0x004` / +`0x154` input elements, +`0x2A4` / +`0x3F4` outputs, +`0x544` split, +`0x6A0` join;
  - routing rows: +`0x7F8` pre, +`0x89C` upper, +`0x940` post, +`0x9E4` lower, 8 entries each (the position's slot
    and its `disable*.n` parameter);
  - +`0xA88` the DSP cost total, +`0xA8C` the root mute nesting counter, +`0xA90..` the type counters (below);
  - row counts: +`0xAB8` pre, +`0xAC0` upper, +`0xABC` post (pre + upper + post = 8);
  - +`0xAC4` the number of normal fx records (13), +`0xACC..` the root's parameters (mute, muteOutput, mute ramp
    time, input / output selects, splitToLower, joinToLower);
  - +`0xAF0` + i x `0x9F4`: fx records 0..15; records 13..15 at +`0x8C54`, +`0x9648`, +`0xA03C`; the looper record at
    +`0xAA30`.
- **Slot nodes.** [verified offline] The kernel keeps a pool of `0x200` slot nodes per DSP, `0x28` bytes each:
  context, slot id, parent, group, model, first child, subscriptions, next sibling, generation, flags. The DSP's
  matching table is `slot_obj[1024]` ([dsp_core.md](dsp_core.md)). A node's group is its Entry 4 group record
  (`0x1000d070`): `{1, ?, name, group index, member index (1-based), option count, option list, default model}`
  (`0x10010c9c`, 183 records). The options are the classes the slot can load (`0x10010d18`); `0x1000d1f8` finds an
  option by class name and `0x1000d78c` loads it (`0x1000caf8`, see [dsp_messages.md](dsp_messages.md)).
- **What each fx slot accepts** [verified offline, read from the stock model database]:
  - `fx.0..fx.12`: 4 harness classes: `HD2_AppFxHarnessMono`, `HD2_AppFxHarnessStereo`, `HD2_AppCabHarnessSingle`,
    `HD2_AppCabIRHarnessDual`;
  - `fx.13..fx.15`: those 4 plus `HD2_AppCabHarnessDual`, `HD2_AppAmpHarness`, `HD2_AppAmpCabHarness` and
    `HD2_AppAmpCabIRHarness`;
  - `looper`: `HD2_AppLooperHarness` only.
- **Record allocation** `0x28117b2c`. [inferred] Block types `0x10` (dual cab), `0x11` (amp), `0x12` (amp + cab) and
  `0x21` (amp + cab IR) go only into records 13..15, moving a small block out of a big record if it has to; every
  other type takes the first free record of 0..12, then 13..15. The looper always gets the looper record.
  Records 13..15 sit at fixed offsets after record 12, so the 13 (the immediate at `0x28125342`) can be lowered but
  not raised without moving them; the DSP graph also has only `fx.0..fx.15`. [verified offline]
- **NAM.** [verified offline] The repo's NAM block is an amp (type `0x11`, `HD2_AppAmpHarness`), so it can only
  use records 13..15 and counts against the 2-amp limit: at most 2 NAM blocks per DSP, and 3 big blocks of any kind.
- **Loading a block** `0x2811f2cc(appDsp, record, {type, model, model})`. [verified offline] Picks the harness and
  sub-slot names by block type; loads the harness class into `fx.i` if it changed; loads each model class into its
  sub-slot (`modelSlot`, or `ampSlot` / `cabSlot`) and copies the parameter defaults from Entry 4; sets the mics, the
  tempo-sync links and the bypass mode; stores the block's cost (record +`0x44`, `0x28134fb4`) and its Auto impedance
  index (record +`0x48`, below).
- **Placing a block.** `0x28116eb8(flow, record, row, position)` disables the old position (`disable*.n` = 1), binds
  the new one to the record's `fx.i` slot with type `0x23`, enables it and stores the row entry at record +`0x9F0`
  [verified offline]. `0x281188ec` inserts (allocate, load, bind, enable) and `0x28118440` clears everything (all
  records and the looper released, rows reset to pre 0, upper 8, post 0) [inferred]. `0x28116ddc` deletes one block:
  disable its position, reset its tempo-sync fields, detach, release [verified offline].
- **releaseBlock** `0x28116af8`. [verified offline] Flushes the send port unless it is corked, removes the element
  from appDsp's element table (`0x2811d4c4`), loads the null model (`HD2_AppNullModelMono` / `...Stereo`) into each
  model sub-slot of IR and cab-unit blocks (types `0x13..0x15`, `0x1F..0x21`; `0x2811fe78`), and clears the record's
  in-use bit (record +`0x24` bit 0).
- **Block-move engine** `0x2811af58`. [inferred] One step per call, the callers repeat it: op 0 moves a block one
  position earlier, op 1 one later (spilling between pre, upper and post and fixing the row counts), op 2 moves it to
  the other path (only if the target row has fewer than 8), op 3 makes the first split (the block goes onto the
  lower row and splitToLower / joinToLower are set). Each op runs under the root mute.
- **Root mute.** [verified offline] `0x28119af8` counts nesting at flow+`0xA8C`: the first mute sets the root's
  muteOutput (+`0xAD0`) and mute (+`0xACC`) to 1, the last unmute sets them to 0. `0x28119bbc` does the same and
  waits 11 ms after the first mute. Bulk preset updates (`0x28125fa4`) also mute the roots, cork both send ports and
  raise sub `0x0F` for their length.
- **Adding a block** `0x28125c80`. [inferred] Type limits (`0x2811d8d4`), then the cost check (`0x2811de44`), then
  mute, insert, recount. Amp-type block ids are kept in a 4-entry list at appDsp+`0x16848` (a 5th is an error).
- **Type rules** `0x2811d8d4`. [verified offline] Run before the cost check on add and on move, and aware of the
  block being replaced. Per DSP: at most 2 amps, 2 legacy cab units and 2 cab / IR units; at most 1 looper across both
  DSPs; returns and FX loops need their I/O to be unused. The counters (`0x2811c808`): +`0xA90` cab / IR units
  (types `0x13`, `0x1F`, `0x21` count 1; `0x14`, `0x15`, `0x20` count 2), +`0xA94` legacy cabs (`0x0F` 1, `0x10` 2,
  `0x12` 1), +`0xA98` amps (`0x11`, `0x12`, `0x21`), +`0xA9C` loopers, +`0xAA0` polyphonic pitch models, +`0xAA4`
  sends, +`0xAA8` returns, +`0xAB4` FX loops. The model browser's availability pass `0x2814b604` applies the same
  rules per category and adds one polyphonic pitch model per DSP.
- **Cost cap.** [verified offline] A DSP's cost is 1500 plus the cost of every in-use record and the looper
  (`0x2811ce6c`, stored at flow+`0xA88`); a block's cost comes from Table 1 (`0x2813520c`) through `0x28134fb4`. The
  only test against 9000 is `0x28135070` (the constant occurs once in the program). Its callers are the browser
  availability pass `0x2814b604` and `0x2811de44`, which serves block moves (`0x28125a2c`) and block adds
  (`0x28125c80`). A block that doesn't fit fails with -0x13; there is no separate check.
- **Cost cap on preset load.** [inferred, static path only] A preset load reaches the same check: `0x280f23e0` ->
  ... -> `0x28140ac8` -> `0x28120fbc` -> `0x28125c80` -> `0x2811de44` -> `0x28135070`; a block edit goes
  `0x28144f50` -> `0x28143c40` -> `0x28143b30` -> `0x28120fbc`. This differs from FINDINGS (2026-11-06), which said
  a preset load runs no budget check.
- **Auto input impedance.** [verified offline: emulated over the whole model table] `0x28135080` gives each model an
  index for the Auto input impedance, stored at record +`0x48`. 832 of the 863 models give 8 (the default); the
  others (6, 4, 8, 6 and 7 models, counting mono / stereo variants):
  - 1 (10k): Industrial Fuzz, Arbitrator Fuzz, Cosmos Echo;
  - 2 (22k): 70s Chorus, Triangle Fuzz;
  - 5 (90k): Ubiquitous Vibe, Teardrop 310, Elephant Man, Deranged Master;
  - 6 (136k): UK Wah 846, Courtesan Flange, Ram's Head;
  - 7 (230k): Hedgehog D9, Tycoctavia, Scream 808, Mandarin 80.
  No model gives 3 (32k) or 4 (70k). Use: `0x2811964c` scans the positions in path order and returns the first
  block's index (default 8); `0x28124e24` runs it per DSP and, if the value changed, mutes, calls `0x2814f3b0` and
  unmutes; `0x2814f3b0` maps 0..8 to Auto, 10k, 22k, 32k, 70k, 90k, 136k, 230k, 1M Ohm and sets output `0x39` to
  8 - index.

## Open questions

1. Which block counts as "first" for Auto impedance: setting `0x7F` selects it; a live read-only query of the setting
   while moving an Auto-relevant model (e.g. a fuzz) around would settle it.
2. Whether a preset load really enforces the 9000 cap (static path only): an HX Edit capture, or a peek of the flow
   data while loading a preset saved over budget.
3. The internals of move op 2 and the allocator's eviction path (only skimmed): a full static read or emulation of
   `0x2811af58` / `0x28117b2c`, or an HX Edit capture of a block moved between paths.
4. How the lower row is fed when there is no split (path B's own input, splitToLower / joinToLower): a read of the
   root parameters for a preset with and without a split.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x1000caf8` | dspSlot_instantiate | H | confirmed: cache hit -> 0x13; miss+room -> upload then 0x13; no room -> 0x03 direct; then gen++ and createMembers |
| `0x1000d070` | dspSlot_getGroupRecord | H | returns the slot's Entry 4 group record (node+0xc index) |
| `0x1000d1f8` | dspSlot_findClassOption | H | index of the group option whose model word 2 == symbol; -0x15 if absent |
| `0x1000d78c` | dspSlot_loadClass | H | group(node+0xc) option i -> model -> instantiate |
| `0x10010c9c` | dspMeta_getGroupRecord | H | gtab_off + i*0x20 (183) |
| `0x10010d18` | dspMeta_getGroupOption | H | group record: option i (count +0x14, list +0x18) -> model index |
| `0x280f23e0` | edcmd14_loadPreset | H | async |
| `0x28116710` | appDspIf_getRootSlot | H | -> 1000e1ac |
| `0x2811684c` | appDspIf_getParamRecord | M | -> 10010da8 |
| `0x28116af8` | appDspFlow_releaseBlock | H | flush port if not corked; unregister element (2811d4c4); for IR/cab-unit btypes 0x13-15,0x1f-21 load HD2_AppNullModelMono/Stereo into each model sub-slot (2811fe78) ... |
| `0x28116ddc` | appDspFlow_deleteBlock | H | disable its position, reset tempo-sync fields, detach, releaseBlock |
| `0x28116eb8` | appDspFlow_attachToPosition | H | (flow,rec,row,pos): disable old position (disable*.n=1), bind new position via 0x23, enable it (disable*.n=0), rec+0x9f0=entry |
| `0x28117b2c` | appDspFlow_allocFxRecord | M | btype 0x10/0x11/0x12/0x21 -> only records 13..15 (evicts a small block from a big record if needed); others -> first free of 0..nfx-1, then 13..15 |
| `0x28118440` | appDspFlow_clearAll | M | release every in-use record + looper; rows reset pre=0 post=0 upper=8; state=0 |
| `0x281188ec` | appDspFlow_insertBlock | M | alloc record (looper -> looper record), loadBlock, bind position (0x23), enable |
| `0x2811964c` | appDspFlow_firstBlockImpedance | H | scans positions in path order, returns rec+0x48 of the first block (setting 0x7f selects which), default 8 |
| `0x28119af8` | appDspFlow_rootMute | H | nest count flow+0xa8c; 0->1: set muteOutput (+0xad0) and mute (+0xacc)=1; 1->0: =0 |
| `0x28119bbc` | appDspFlow_rootMuteWait | H | same as 28119af8 plus 11 ms wait on first mute |
| `0x28119ca4` | appDspFlow_initDsp | H | builds the DspFlow struct (0xb424) for one DSP; n fx = param 5 |
| `0x2811af58` | appDspFlow_moveBlock | M | op 0 = one position earlier, 1 = one later (pre<->upper<->post spill with count fix-ups), 2 = move to the other path (checks <8 on target), 3 = first split: put block on ... |
| `0x2811c808` | appDspFlow_countBlockTypes | H | +0xa90 cab units (0x13/0x1f/0x21 +1, 0x14/0x15/0x20 +2), +0xa94 legacy cabs (0xf +1, 0x10 +2, 0x12 +1), +0xa98 amps (0x11/0x12/0x21), +0xa9c loopers, +0xaa0 poly-pitch ... |
| `0x2811ce6c` | appDspFlow_sumCost | H | unchanged |
| `0x2811d4c4` | appDsp_unregisterElement | H | element table slot \[*rec\] = 0 if it points at rec |
| `0x2811d8d4` | appDsp_checkTypeLimits | H | replace-aware: amps<=2, legacy cab units<=2, cab units<=2 per DSP; looper <=1 over both DSPs; returns/FX loops exclusive I/O masks |
| `0x2811de44` | appDsp_checkCostFits | H | also reached on preset load (static path via 28144f50 -> 28143c40 -> 28143b30 -> 28120fbc -> 28125c80) |
| `0x2811f2cc` | appDsp_loadBlock | H | harness/model load per btype, cost |
| `0x2811fe78` | appDsp_nullCabIrModels | H | btypes 0x13..0x15/0x1f..0x21: load null model (sym 0xea mono / 0x9ac stereo) into 1 or 2 model sub-slots (mask 0x30005) |
| `0x28124e24` | appDsp_updateAutoImpedance | M | per DSP 2811964c; if changed: mute all, 2814f3b0(value), unmute |
| `0x281252ac` | appDsp_init | H | 13 fx slots per DSP (mov.w sb,#0xd at 28125342) |
| `0x28125c80` | appDsp_addBlock | M | type limits (2811d8d4) -> cost check (2811de44) -> mute -> insert -> recount; amp-type ids kept in a 4-entry list appDsp+0x16848 (5th = error) |
| `0x28125fa4` | appDsp_bulkUpdate | H | begin: mute roots, cork both ports, sub 0x0F=1, clear all blocks, flush, cork, batch begin; end: batch end, sub 0x0F=0, ... |
| `0x28134fb4` | modelTab_getBlockCost | H | 1 or 2 models |
| `0x28135070` | modelTab_costFits | H | <= 9000 |
| `0x28135080` | modelTab_getAutoImpedance | H | (see the note) |
| `0x28144f50` | helixCoreInt_applyBlockEdit | M | block edit / snapshot funnel; IR name -> slot |
| `0x2814b604` | mlist_updateAvailability | H | writes item+0x28 and 0x284e6660 per block |
| `0x2814f3b0` | appGlobal_setInputImpedance | H | 0 Auto (recompute), 1..8 -> ui_setOutput(0x39, 8-v); names Auto/10k/22k/32k/70k/90k/136k/230k/1M at 0x28099c.. |
