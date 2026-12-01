# DSP flow: blocks, slots, routing and limits on the ARM

How the Floor's ARM main program (firmware 3.80.0, Entry 0) turns the blocks of a preset into DSP slots, routing and
messages: the HelixCore and appDsp layers, the per-DSP flow data, the 16 fx records, the block-move engine and the
rules that decide whether a block fits (type limits and the DSP cost cap). ARM addresses are Thumb code addresses:
even, add 1 to call. The messages themselves are in [dsp_messages.md](dsp_messages.md), the DSP side in
[dsp_core.md](dsp_core.md), the model database and the slot budgets in [model_db.md](model_db.md). Function names are
ours. The layouts were cross-checked on a unit on 2026-12-01 (see "Live cross-check" below); those facts are marked
[verified on a unit].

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
    FX["fx.0 .. fx.15 harness slots"] -.->|"type 0x23 moves the object into a position"| UP
```

## Key facts

- **Layers.** [verified offline] UI and USB editor -> HelixCore (core object, pointer at `0x284e5758`) -> appDsp
  (embedded at core+`0x505C`) -> the DSP interface wrappers `0x28116710..0x2811684c` -> the kernel's DSP manager. The
  HelixCore holds 32 blocks (core+`0x14`, `0x54` bytes each, index row x 8 + column, rows 1A, 1B, 2A, 2B); each
  block names its appDsp element. Path 1 runs on DSP 0 and path 2 on DSP 1 (root graphs `HD2_AppDSP0` /
  `HD2_AppDSP1`, with the input elements `HD2_AppDSPFlow1Input` / `HD2_AppDSPFlow2Input`). appDsp's first words are
  [0] the flow data, [1] the element container, [3] the DSP interface [verified on a unit].
- **HelixCore block record** (core+`0x14` + i x `0x54`). [verified on a unit] +`0x00` element index (-1 when
  empty), +`0x04` 1 for a dual cab, +`0x08` / +`0x0C` model symbols A and B (-1 when single, `0x2f2` = none when
  empty), +`0x10` the preset's model id, +`0x14` cab id (-1 none), +`0x40` 1 when used, +`0x44` block type (the
  preset's body key 9), +`0x48` symbol A again.
- **Element table.** [verified on a unit] [appDsp+4] + `0x24` + i x 4, 76 entries: 0..5 are DSP 0's input, input,
  output, output, split, join; 6..11 the same for DSP 1; from 12 the blocks in path order. An element has its DSP
  index at +4 and its kind at +5 (1 block, 2 split, 3 join, 4 input, 5 output); a block's element is its fx record.
- **Flow data.** [verified offline; every field below also verified on a unit] appDsp's flow data holds one
  `0xB424`-byte record per DSP, set up by `0x281252ac` -> `0x28119ca4(appDsp, flow, dsp, root slot, 13)`, then
  global fields from +`0x16848` (the amp-type list, the DSP count 2 at +`0x16878`, the per-DSP `0x0F` refcounts at
  +`0x1687A`). Per DSP:
  - +`0x000` the DSP index (byte);
  - +`0x004` / +`0x154` input elements, +`0x2A4` / +`0x3F4` outputs, +`0x544` split, +`0x6A0` join, in the slots
    `input.1`, `input.0`, `output.1`, `output.0`, `split`, `join`;
  - routing rows: +`0x7F8` pre, +`0x89C` upper, +`0x940` post, +`0x9E4` lower: a head word (the flow pointer), then
    8 entries of `0x14` bytes `{slot node, fx record (0 = empty), row head, disable*.n parameter id, flags}`; flags
    bit 0 occupied, bit 1 enabled, bit 2 bound by `0x23` (a used position reads 7);
  - +`0xA88` the DSP cost total, +`0xA8C` the root mute nesting counter, +`0xA90..` the type counters (below);
  - row sizes: +`0xAB8` pre, +`0xAC0` upper, +`0xABC` post (pre + upper + post = 8). They give how many of path A's 8
    positions each row has, not how many blocks are on it: a preset with 7 blocks on the upper row reads 0 / 8 / 0;
  - +`0xAC4` the number of normal fx records (13), +`0xAC8` the root slot (the node pointer of slot id 0),
    +`0xACC..` the parameter ids of the root's parameters (mute, muteOutput, mute ramp time, input / output selects,
    splitToLower, joinToLower);
  - +`0xAF0` + i x `0x9F4`: fx records 0..12; records 13..15 at +`0x8C54`, +`0x9648`, +`0xA03C`; the looper record
    at +`0xAA30`.
- **Fx record fields.** [verified on a unit] +`0x24` flags (bit 0 in use, bit 1 bound to a position, bit 2 set on
  stereo fx and dual cab records only, by `0x2811f2cc`, meaning open), +`0x28` block type (1 mono fx, 8 stereo fx,
  `0x11` amp, `0x20` dual cab / IR), +`0x2C` harness class symbol, +`0x30` the `fx.i` slot node, +`0x34` the
  sub-slot node, +`0x44` cost, +`0x48` Auto impedance index, +`0x54` / +`0x70` the sub-slots' model symbols, +`0x9F0`
  the row entry holding it. Unused records 0..12 keep `HD2_AppFxHarnessMono` with the mono null model loaded from
  init; unused records 13..15 have class `0x2f2` (none) and no sub-slot; the looper record holds the looper harness.
- **Slot nodes.** [verified offline; the layout verified on a unit] The kernel keeps a pool of `0x200` slot nodes
  per DSP at ctx+`0x480`, `0x28` bytes each: context, slot id, parent, group, model, first child, subscriptions,
  next sibling, generation, flags. The slot id is the pool index, set once by `0x100105a4`; free nodes are on a list
  from ctx+`0x5480` (link at node+`0x1C`, context and flags 0), used nodes have flags 3. Slot handles in the flow
  data (rows, record +`0x30` / +`0x34`, +`0xAC8`) are node pointers. The DSP's matching table is `slot_obj[1024]`
  ([dsp_core.md](dsp_core.md)). A node's group is its Entry 4 group record (`0x1000d070`): `{1, meta offset, name,
  group index, member index (1-based), option count, option list, default model}` (`0x10010c9c`, 183 records). The
  options are the classes the slot can load (`0x10010d18`); `0x1000d1f8` finds an option by class name and
  `0x1000d78c` loads it (`0x1000caf8`, see [dsp_messages.md](dsp_messages.md)).
- **Root graph members.** [verified on a unit] The member order differs per DSP. DSP 0: ids 1..2 inputs, 3..10
  pre, 11 split, 12..19 lower, 20 `output.1`, 21..28 upper, 29 join, 30..37 post, 38 `output.0`, 39 tuner, 40..55
  `fx.0..fx.15`, 56 looper, 57..64 parameter modulators. DSP 1 starts with `fx.0..fx.15` (ids 1..16) and the looper
  (17). Their groups are Entry 4 groups 54..117 (DSP 0) and 118..182 (DSP 1).
- **What each fx slot accepts** [verified offline, read from the stock model database; the 4 / 8 options also seen
  on a unit]:
  - `fx.0..fx.12`: 4 harness classes: `HD2_AppFxHarnessMono`, `HD2_AppFxHarnessStereo`, `HD2_AppCabHarnessSingle`,
    `HD2_AppCabIRHarnessDual`;
  - `fx.13..fx.15`: those 4 plus `HD2_AppCabHarnessDual`, `HD2_AppAmpHarness`, `HD2_AppAmpCabHarness` and
    `HD2_AppAmpCabIRHarness`;
  - `looper`: `HD2_AppLooperHarness` only.
  The reason is the slot budgets in Blob 0: a normal `fx` member allows exactly the first 4 classes' memory, a big one
  all 8 ([model_db.md](model_db.md)).
- **Record allocation** `0x28117b2c`. [inferred; the placement verified on a unit] Block types `0x10` (dual cab),
  `0x11` (amp), `0x12` (amp + cab) and `0x21` (amp + cab IR) go only into records 13..15, moving a small block out
  of a big record if it has to; every other type takes the first free record of 0..12, then 13..15. The looper
  always gets the looper record. On the unit, the amp of a 7-block preset sat in record 13 and the six other blocks in
  records 0..5 in path order. Records 13..15 sit at fixed offsets after record 12, so the 13 (the immediate at
  `0x28125342`) can be lowered but not raised without moving them; the DSP graph also has only `fx.0..fx.15`.
  [verified offline]
- **NAM.** [verified offline] The repo's NAM block is an amp (type `0x11`, `HD2_AppAmpHarness`), so it can only
  use records 13..15 and counts against the 2-amp limit: at most 2 NAM blocks per DSP, and 3 big blocks of any kind.
- **Loading a block** `0x2811f2cc(appDsp, record, {type, model, model})`. [verified offline] Picks the harness and
  sub-slot names by block type; loads the harness class into `fx.i` if it changed; loads each model class into its
  sub-slot (`modelSlot`, or `ampSlot` / `cabSlot`) and copies the parameter defaults from Entry 4; sets the mics, the
  tempo-sync links and the bypass mode; stores the block's cost (record +`0x44`, `0x28134fb4`) and its Auto impedance
  index (record +`0x48`, below).
- **Placing a block.** `0x28116eb8(flow, record, row, position)` disables the old position (`disable*.n` = 1), binds
  the new one to the record's `fx.i` slot with type `0x23`, enables it and stores the row entry at record +`0x9F0`
  [verified offline]. On the DSP, `0x23` moves the `fx.i` object into the empty routing position, which then runs it
  with its own buffers ([dsp_core.md](dsp_core.md)). `disable*.n` is the position's enable, not the block's bypass:
  a bypassed block's position still reads enabled [verified on a unit]. `0x281188ec` inserts (allocate, load, bind,
  enable) and `0x28118440` clears everything (all records and the looper released, rows reset to pre 0, upper 8,
  post 0) [inferred; the 0 / 8 / 0 reset state seen on a unit]. `0x28116ddc` deletes one block: disable its position,
  reset its tempo-sync fields, detach, release [verified offline].
- **releaseBlock** `0x28116af8`. [verified offline] Flushes the send port unless it is corked, removes the element
  from appDsp's element table (`0x2811d4c4`), loads the null model (`HD2_AppNullModelMono` / `...Stereo`) into each
  model sub-slot of IR and cab-unit blocks (types `0x13..0x15`, `0x1F..0x21`; `0x2811fe78`), and clears the record's
  in-use bit (record +`0x24` bit 0).
- **Block-move engine** `0x2811af58`. [inferred] One step per call, the callers repeat it: op 0 moves a block one
  position earlier, op 1 one later (spilling between pre, upper and post and fixing the row sizes), op 2 moves it to
  the other path (only if the target row has fewer than 8), op 3 makes the first split (the block goes onto the
  lower row and splitToLower / joinToLower are set). Each op runs under the root mute.
- **Root mute.** [verified offline] `0x28119af8` counts nesting at flow+`0xA8C`: the first mute sets the root's
  muteOutput (+`0xAD0`) and mute (+`0xACC`) to 1, the last unmute sets them to 0. `0x28119bbc` does the same and
  waits 11 ms after the first mute. Bulk preset updates (`0x28125fa4`) also mute the roots, cork both send ports and
  raise sub `0x0F` for their length. `0x28119ca4` sets the counter to 1 and unmutes through `0x28119bbc` unless
  `0x28093018` returns non-zero; an idle unit read 0 on both DSPs after boot [verified on a unit].
- **Adding a block** `0x28125c80`. [inferred] Type limits (`0x2811d8d4`), then the cost check (`0x2811de44`), then
  mute, insert, recount. The appDsp element indices of amp-type blocks are kept in a 4-entry list in the
  global fields (DSP 0's flow data +`0x16848`; a 5th is an error); with one amp in the preset it read `[0xE, 0, 0, 0]`, 0xE being the amp's
  element [verified on a unit].
- **Type rules** `0x2811d8d4`. [verified offline] Run before the cost check on add and on move, and aware of the
  block being replaced. Per DSP: at most 2 amps, 2 legacy cab units and 2 cab / IR units; at most 1 looper across both
  DSPs; returns and FX loops need their I/O to be unused. The counters (`0x2811c808`): +`0xA90` cab / IR units
  (types `0x13`, `0x1F`, `0x21` count 1; `0x14`, `0x15`, `0x20` count 2), +`0xA94` legacy cabs (`0x0F` 1, `0x10` 2,
  `0x12` 1), +`0xA98` amps (`0x11`, `0x12`, `0x21`), +`0xA9C` loopers, +`0xAA0` polyphonic pitch models, +`0xAA4`
  sends, +`0xAA8` returns, +`0xAB4` FX loops. On the unit, one dual cab and one amp read cab / IR units 2, legacy
  cabs 0, amps 1, the rest 0 [verified on a unit]. The model browser's availability pass `0x2814b604` applies the
  same rules per category and adds one polyphonic pitch model per DSP.
- **Cost cap.** [verified offline] A DSP's cost is 1500 plus the cost of every in-use record and the looper
  (`0x2811ce6c`, stored at flow+`0xA88`); a block's cost comes from Table 1 (`0x2813520c`) through `0x28134fb4`. On
  the unit, DSP 0 read 7884 = 1500 + the seven in-use records' +`0x44` costs, and the empty DSP 1 read 1500 [verified
  on a unit]. The only test against 9000 is `0x28135070` (the constant occurs once in the program). Its callers are the
  browser availability pass `0x2814b604` and `0x2811de44`, which serves block moves (`0x28125a2c`) and block adds
  (`0x28125c80`). A block that doesn't fit fails with -0x13; there is no separate check.
- **Cost in the editor.** [verified offline and on a unit] The editor's current-preset command `0x17`
  (`0x280f4d54`) replies key `0x53` = `[cost, 0]`: the first word is `0x2813a960(preset, 0)`, DSP 0's cost (7884,
  the same as flow+`0xA88`); the second is a literal 0, not DSP 1's cost.
- **Cost cap on preset load.** [inferred, static path only] A preset load reaches the same check: `0x280f23e0` ->
  ... -> `0x28140ac8` -> `0x28120fbc` -> `0x28125c80` -> `0x2811de44` -> `0x28135070`; a block edit goes
  `0x28144f50` -> `0x28143c40` -> `0x28143b30` -> `0x28120fbc`. This differs from FINDINGS (2026-11-06), which said
  a preset load runs no budget check.
- **Auto input impedance.** [verified offline: emulated over the whole model table] `0x28135080` gives each model an
  index for the Auto input impedance, stored at record +`0x48`. 832 of the 863 models give 8 (the default); the
  others, counting mono / stereo variants: 6 models give 1 (10k), 4 give 2 (22k), 8 give 5 (90k), 6 give 6 (136k)
  and 7 give 7 (230k). They are fuzz, distortion, wah, chorus, flanger, phaser and delay models, plus one amp.
  No model gives 3 (32k) or 4 (70k). Use: `0x2811964c` scans the positions in path order and returns the first
  block's index (default 8); `0x28124e24` runs it per DSP and, if the value changed, mutes, calls `0x2814f3b0` and
  unmutes; `0x2814f3b0` maps 0..8 to Auto, 10k, 22k, 32k, 70k, 90k, 136k, 230k, 1M Ohm and sets output `0x39` to
  8 - index. On the unit all seven blocks of the test preset held 8 [verified on a unit].

## Live cross-check (2026-12-01)

A read-only pass on a unit running a NAM build of 3.80.0, idle, with a stock preset of 7 blocks on path 1A only: a mono
fx, a mono drive, an amp, a mono EQ, a dual cab, a bypassed stereo delay and a stereo reverb (path 1B and path 2
empty). The preset's edit buffer, the HelixCore and flow data (SDRAM from `0x284c0000`) and both DSP contexts were read
and decoded offline. Every layout above matched, and no published field was contradicted:

- the flow records `0xB424` apart with the DSP index at +0, 13 normal records, the root slot = node 0 = ctx+`0x250`;
- the element offsets and slots, the 7 blocks on `upper.0..6` in preset order (`upper.7`, pre, post and lower
  empty), row sizes 0 / 8 / 0 on both DSPs;
- the record placement (amp in record 13, others in 0..5), the harness classes per block type and the sub-slot
  models matching the preset one for one (the dual cab with two children in `modelSlot2` / `modelSlot1`);
- cost 7884 on DSP 0 and 1500 on DSP 1, root mute counter 0, both `0x0F` refcounts 0, type counters as listed;
- the node pools: 81 nodes in use on DSP 0 (ids 0..80) and 80 on DSP 1, parents and children forming root ->
  `fx.N` -> sub-slot, groups and models matching Entry 4;
- both send ports uncorked and the resource caches nearly full of preloaded classes
  ([dsp_messages.md](dsp_messages.md)).

## Open questions

1. Which block counts as "first" for Auto impedance: setting `0x7F` selects it; a live read-only query of the setting
   while moving an Auto-relevant model (e.g. a fuzz) around would settle it.
2. Whether a preset load really enforces the 9000 cap (static path only): an HX Edit capture, or a peek of the flow
   data while loading a preset saved over budget.
3. The internals of move op 2 and the allocator's eviction path (only skimmed): a full static read or emulation of
   `0x2811af58` / `0x28117b2c`, or an HX Edit capture of a block moved between paths.
4. How the lower row is fed when there is no split, and how the row sizes change when blocks spill into pre / post:
   the same read-only dump with a split preset and one with blocks before and after the split selected on the unit.
5. The meaning of record flag bit 2 (set on stereo fx and dual cab records), of ctx+`0xA4A4` (`0x1D` / `0x11`) and of
   global +`0x1685C` (1): a read of where `0x2811f2cc` sets bit 2 and of the writers of the other two.
6. Records 14 and 15, the looper record in use, and the root parameter values (the flow holds only their parameter
   ids): a dump with a preset that uses them, and a `0x08` read of the root parameters.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x1000caf8` | dspSlot_instantiate | H | Refuses a model with m\[4\] != 0 (-2); blob = m\[13\]; cache hit -> 0x13, miss with room -> upload + 0x13, else 0x03; slot model = m\[3\]; then createMembers |
| `0x1000d070` | dspSlot_getGroupRecord | H | returns the slot's Entry 4 group record (node+0xc index) |
| `0x1000d1f8` | dspSlot_findClassOption | H | index of the group option whose model word 2 == symbol; -0x15 if absent |
| `0x1000d78c` | dspSlot_loadClass | H | group(node+0xc) option i -> model -> instantiate |
| `0x100105a4` | dspCtx_init | H | sets node ids 0..0x1ff, free list at ctx+0x5480, cork 0, cache init at ctx+0x5484 |
| `0x10010c9c` | dspMeta_getGroupRecord | H | Group record by group index: group table + i*32, i < 183 |
| `0x10010d18` | dspMeta_getGroupOption | H | Option i of a group record (count +0x14, list +0x18): a model index (arm_export: dspMeta_getChildModelIndex) |
| `0x28093018` | app_isBusy | H | Returns byte 0x2818a325; MIDI and other async requests are dropped while it is set |
| `0x280f23e0` | edcmd14_loadPreset | H | async: sends the completion first, then loads with 28104484 |
| `0x280f4d54` | edcmd17_getCurrentPreset | H | sync: setlist, preset, name, ..., key 0x53 = \[cost total of DSP 0 (flow+0xA88, 1500 + blocks), literal 0\]; the cost is read under dsp_model_lock |
| `0x28116710` | appDspIf_getRootSlot | H | -> 1000e1ac |
| `0x2811684c` | appDspIf_getParamRecord | M | -> 10010da8 |
| `0x28116af8` | appDspFlow_releaseBlock | H | flush port if not corked; unregister element (2811d4c4); for IR/cab-unit btypes 0x13-15,0x1f-21 load HD2_AppNullModelMono/Stereo into each model sub-slot (2811fe78) ... |
| `0x28116ddc` | appDspFlow_deleteBlock | H | disable its position, reset tempo-sync fields, detach, releaseBlock |
| `0x28116eb8` | appDspFlow_attachToPosition | H | (flow,rec,row,pos): disable old position (disable*.n=1), bind new position via 0x23, enable it (disable*.n=0), rec+0x9f0=entry |
| `0x28117b2c` | appDspFlow_allocFxRecord | M | btype 0x10/0x11/0x12/0x21 -> only records 13..15 (evicts a small block from a big record if needed); others -> first free of 0..nfx-1, then 13..15 |
| `0x28118440` | appDspFlow_clearAll | M | release every in-use record + looper; rows reset pre=0 post=0 upper=8; state=0 |
| `0x281188ec` | appDspFlow_insertBlock | M | alloc record (looper -> looper record), loadBlock, bind position (0x23), enable |
| `0x2811964c` | appDspFlow_firstBlockImpedance | H | scans positions in path order, returns rec+0x48 of the first block (setting 0x7f selects which), default 8 |
| `0x28119af8` | appDspFlow_rootMute | H | nesting counter +0xA8C clamped at 0 on unmute; incremented before the send, so a failed send leaves it +1 |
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
| `0x28120fbc` | appDsp_applyBlockChange | M | per entry kind: 1 block (remove via 28120464, replace 2811ff2c, add 28125c80), 2 split, 3 join, 4 input, 5 output; read once, not all branches traced |
| `0x28124e24` | appDsp_updateAutoImpedance | M | per DSP 2811964c; if changed: mute all, 2814f3b0(value), unmute |
| `0x281252ac` | appDsp_init | H | 13 fx slots per DSP (mov.w sb,#0xd at 28125342) |
| `0x28125c80` | appDsp_addBlock | M | type limits (2811d8d4) -> cost check (2811de44) -> mute -> insert -> recount; amp-type ids kept in a 4-entry list appDsp+0x16848 (5th = error) |
| `0x28125fa4` | appDsp_bulkUpdate | H | begin's early returns after setHold(1) leave both ports corked, roots muted and sub 0x0F raised; the caller 280fdeb4 ignores begin's result and always runs end, which ... |
| `0x28134fb4` | modelTab_getBlockCost | H | 1 or 2 models |
| `0x28135070` | modelTab_costFits | H | <= 9000 |
| `0x28135080` | modelTab_getAutoImpedance | H | (see the note) |
| `0x2813a960` | helixCore_getDspCost | H | (preset, dsp, &err): dsp_model_lock, 2813ceb0 -> 281259d8, unlock |
| `0x28144f50` | helixCoreInt_applyBlockEdit | M | block edit / snapshot funnel; IR name -> slot |
| `0x2814b604` | mlist_updateAvailability | H | writes item+0x28 and 0x284e6660 per block |
| `0x2814f3b0` | appGlobal_setInputImpedance | H | 0 Auto (recompute), 1..8 -> ui_setOutput(0x39, 8-v); names Auto/10k/22k/32k/70k/90k/136k/230k/1M at 0x28099c.. |
| `0x284e5758` | helixCore_ptr | H | holds the HelixCore core pointer; 0x284e03c0 on this image |
