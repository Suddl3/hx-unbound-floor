# Model database (Entry 4) and graph library (Entry 5)

The two data entries of firmware 3.80.0 that describe every DSP model: Entry 4, the model database (names, ids,
parameters, harness groups), and Entry 5, the graph library (the DSP's composite library, Blob 0, plus one graph blob
per model). This note gives their layouts, how the ARM main program (Entry 0) reads them, the slot budgets in the root
graphs that decide which harness classes fit where, the room left, and what adding a model really costs. Counts and
layouts only. Words are 32-bit; Entry 4 / Entry 5 offsets are byte offsets unless they say words. Everything is read
from the stock files and code [verified offline] unless marked. How the classes reach the DSP is in
[dsp_messages.md](dsp_messages.md), the DSP side in [dsp_core.md](dsp_core.md), the fx records in [dsp_flow.md](dsp_flow.md).

## At a glance

```mermaid
flowchart TD
    PT["partition table 0x28116124"] --> E4["Entry 4 read whole into SDRAM 0x2971dbd4 at boot"]
    PT --> E5["Entry 5 opened with a 2 KiB window"]
    E4 --> H4["header check: magic only 0x10010a04"]
    E5 --> H5["header check: magic 0x1000e200"]
    H5 --> B0["Blob 0 sent to each DSP as type 0x18"]
    B0 --> ROOT["root class model 0 or 1 loaded into the root slot"]
    H4 --> LOAD["block load: model record, groups, parameters"]
    LOAD --> BLOB["model blob read from the eMMC on demand"]
    BLOB --> DSP["DSP cache, then type 0x13 or 0x03"]
```

## Key facts

- **Ids are positions.** [verified offline] Model id = model table index = Entry 5 blob index for all 863 models,
  except models 0..3 (the two DSP root classes, the tuner, the LFO), which use blobs 1..4, and model 4 (`NO_ASSET`),
  which has no blob. Composite ids are `0x600000` + their position in Blob 0's composite table. Names are string
  indices ("symbols"), and the main program hard-codes some of them (e.g. `0x914` modelSlot, `0x917` bypassMode,
  `0xca6` bypass) and its own model tables name models by symbol. So everything is append-only: never renumber
  models, composites or strings.
- **Entry 4 lives in RAM, Entry 5 on the eMMC.** [verified offline] The whole Entry 4 partition is read once at boot;
  model blobs are read on demand at every class load that misses the DSP's cache.
- **The real limit is Blob 0 on the DSP**, not the partitions: the DSP buffer for it is exactly the stock size (see
  "How to add a model").

## Entry 4: the model database

- **Header** (10 words, magic `0x4023245e`, 836,596 bytes stock): magic, version 4, total bytes, string-section
  offset (`0x200`), string-section CRC-32, string-section length, model-table offset, model count (863), group-table
  offset, group count (183). Then the model table (`0x19c80`, 56 bytes each), group records (`0x25948`, 32 bytes
  each), state records, output records, parameter records, meta lists and option lists, to `0xcc3f4`.
- **Strings.** `{count, section length}`, then count x `{offset, CRC-32, length}`, then NUL-terminated text: 4,244
  strings.
- **Meta lists.** count x 12-byte `{key symbol, type, value}`; type 7 means the value is a symbol. Models, parameters
  and groups all start with `{meta count, meta offset}`, and one ARM function reads any of them (`0x10010ecc`). Model
  meta carries the display name, category (a word, 24 values; the browser's numeric categories are in Entry 0),
  parameter counts, a legacy flag and so on; parameter meta carries all the display information (display type, units,
  value labels, taper, sync).
- **Model record** (14 words): [0] meta count, [1] meta offset, [2] name symbol, [3] id, [4] flag, [5] group count,
  [6] state count, [7] parameter count, [8] output count, [9] group offset, [10] state offset, [11] parameter offset,
  [12] output offset, [13] blob index. Flag [4] non-zero means "not loadable": only `NO_ASSET` sets it (2); the slot
  loader `0x1000caf8` refuses such a model (-2) and `0x1000ca1c` skips a one-option group whose default has it.
- **Parameter record** (32 bytes): `{meta count, meta offset, name symbol, type, slot, min, max, default}`. Types: 3
  float (min / max / default are floats), 2 int and 1 bool (plain integers), 6 data (IR data, modulator commands).
  7,120 parameters; slots ascend within each model, and every loadable model's slot set equals its blob's
  parameter-map slot set.
- **State record** (20 bytes): `{0, meta offset, name symbol, type, index}`, 7,077 of them. No ARM accessor reads the
  state table [inferred: no function uses model words 6 / 10].
- **Output record** (28 bytes): `{0, meta offset, name symbol, type, output id (from 1), min, max}`, 96 of them
  (meters, tuner note, gain-reduction events); read by `0x10010e38` for subscriptions.
- **Group record** (32 bytes, the "harness group"): `{meta count 1, meta offset, name symbol, group index (= its
  position), member index (from 1), option count, option-list offset, default model}`. A model's groups are a
  contiguous run of the table (model words 9 and 5). Only 52 models own groups: the two roots, the harnesses (1 or 2
  each) and the legacy cabs (one, the mic). The member index - 1 is the member record in the owner's top composite in
  Blob 0, for all 183. Options are model indices, 2,134 in all; 64 routing groups have none.
- **Slot option lists are not browser lists.** Groups 48 (the amp harness's `modelSlot`, 225 options), 49 and 51
  (the amp + cab harnesses' `ampSlot`, 112 each) decide which classes a harness sub-slot accepts; FINDINGS
  (2026-11-01, first full build) calls them browser groups.

## Entry 5: the graph library

- **Header** (6 words, magic `0x28267e5e`, 12,735,540 bytes stock): magic, 4, number of blobs (863), directory
  offset (6), Blob 0 offset (`0x6c4`), total words. The directory is nblobs x `{length, offset}` in words; stock
  packs header, directory and blobs with no gaps.
- **Blob 0, the composite library** (`0x7a612` = 501,266 words). Header: [0] 2; [1..2] a 5-word table; [3..5] total
  DM / PM / SDRAM of both roots; [6] total composites; [`0xa..0xb`] the 2 root records (at word `0x17`); [`0xc..0xd`]
  an empty 4-word table; [`0xf..0x10`] 457 composites, table at word `0x3f`, 7 words each.
- **Composite header** (7 words): [0], [1] two counts (meaning open), [2] member count, [3] member table, [4] port
  record count (4 words each), [5] port table, [6] 0.
- **Member record** (20 words, 17,894 in all: 13,594 name one of 179 primitive ids, 127 one of 33 composites, 4,173
  are class 0): [0] index, [1] 2 x connection count plus a flag in bit 0, [2] connection list, [3] 0, [4] kind (0
  normal, 1 empty position, 4 graph input, 8 graph output, 2 root-only), [5] index, [6] class (primitive id,
  composite id or 0), [7] / [8] input count and list, [9] / [10] output count and list, [11] / [12] initial values,
  then the **budget words**: [13] DM, [14] PM, [15] SDRAM words, [16] composites, [17] objects and [18] port records
  in the subtree, [19] open. The DSP sizes every instance from these words alone ([dsp_core.md](dsp_core.md)).
- **Budgets belong to the member record, not the class.** For 94 composite member records [13..18] equal the class's
  own sums; 33 are larger "budget records", never smaller. A placeholder member (class `0x6000c9`, `0x600161`,
  `0x600015`) carries the maximum of every class that may load into it.
- **Model blob** (862 of them, 41..29,118 words, 2,680,887 words together): [0] format 3 (the DSP refuses anything
  else), [1] 2, then offset / count pairs for the node tree (4-word nodes; node 0 is the model's top class), a
  relocation list, the parameter map, extra path pairs and member initial values, data from word 12. 861 tops are
  composites (the tuner's is a primitive); there are 442 distinct tops, 150 of them shared by several models (one by
  46). Later tree nodes can swap a member's class (437 cases). [counts verified offline; field names from the repo's
  decoder, inferred]

## How the main program reads them

- **Partition table** `0x28116124`, 3-word records `{header sector, data sector, size in sectors}`: Entry 4
  `0x890c` / `0x890d` / `0x800`, Entry 5 `0x910f` / `0x9110` / `0x7bf8`. `0x281135f0` refuses an entry whose
  sub-header magic is wrong or whose length is larger than its partition.
- **Boot** (`0x28115b54` -> `0x2811582c`, normal boot mode): Entry 4's stream `0x282c5780` reads the whole 1 MiB
  partition into SDRAM `0x2971dbd4..0x2981dbd3` at once, and every later model-database read is a copy from that
  window. Entry 5's stream `0x282c57ec` gets a 2 KiB window at `0x2981dbd4`.
- **Header checks.** `0x10010a04` (via `0x28156b30`) reads Entry 4's header, checks only the magic and keeps the table
  offsets, counts, string offset, CRC and length at `0x28172990`; version, size and CRC are never used again.
  `0x28114cac` requires the string offset to be a multiple of 512 and opens a third stream (16 KiB window
  `0x2981e5d4`) for the strings (`0x10011070`, lookup `0x1000d6c8`). `0x1000e200` -> `0x10011118` reads Entry 5's
  header (magic check) into `0x281729b4`. Any failure here stops the boot (`0x281141ac`).
- **Root graphs.** For each DSP, `0x1000e0c0` sends Blob 0 whole as type `0x18` with sel = DSP + 1, then
  `0x1000d9c8` loads model 0 or 1 (`HD2_AppDSP0` / `HD2_AppDSP1`) into the root slot.
- **On demand** (every block load): model by index `0x10010abc` or by symbol `0x10010b38` (linear search), the
  model's groups `0x10010c0c`, group by index `0x10010c9c`, options `0x10010d18`, parameters `0x10010da8` (the
  defaults are copied at block load), outputs `0x10010e38`, blob by index `0x100111b4`.

## Root graphs and fx slot budgets

- **Roots.** Root entry 0 is `0x600000` (DSP 0, 194 members: inputs, the pre / upper / lower / post rows of 8, split,
  join, outputs, tuner, `fx.0..fx.15`, looper, 8 modulators); entry 1 is `0x600001` (DSP 1, 238 members: no tuner,
  plus the two global EQs). The root records hold the whole-DSP budgets: DM `0x4ebb` / `0x4eb4`, PM `0x22b3` /
  `0x22e4`, SDRAM `0xbaf000` / `0xbae400`, composites `0x9d`, objects `0xa6a` / `0xa76`, port records `0x87` /
  `0x89`. The DSP's heaps are sized to exactly these numbers ([dsp_core.md](dsp_core.md)), so new root members
  need Entry 2 changes; a new model inside an existing slot does not.
- **fx slots.** The `fx.N` members name composite `0x600006` but carry budget records:
  - `fx.0..fx.12`: DM `0x3ae`, PM `0x1e6`, SDRAM `0x63000`, counts 8 / `0x71` / 8;
  - `fx.13..fx.15`: DM `0x75c`, PM `0x30c`, SDRAM `0x63000`, counts 8 / `0xd4` / 8; looper DM `0x137`, PM `0xc`,
    SDRAM `0x57e400`.
- **Harness needs** (DM / PM / SDRAM): FxMono `0x395` / `0x153` / `0x60400`, FxStereo `0x3ae` / `0x1e6` /
  `0x63000`, CabSingle `0x1c6` / `0x112` / `0x1400`, CabIRDual `0x58` / `0x34` / `0x2000`, CabDual `0x384` /
  `0x21e` / `0x2800`, Amp `0x59e` / `0x1ff` / `0x800`, AmpCab `0x75c` / `0x30c` / `0x1c00`, AmpCabIR `0x5ba` /
  `0x20f` / `0x800`. A normal record fits exactly the 4 classes Entry 4 offers for `fx.0..fx.12` (the dual cab
  harness misses on PM); a big record fits all 8. This is why amp-type blocks only go to records 13..15.
- **Amp sub-slot.** The amp placeholder (member 3 of `0x60000d`, `0x60000e` and `0x600010`) allows DM `0x596`, PM
  `0x1fa`, SDRAM `0x800`, 3 composites, `0x9a` objects, 6 port records. A class needing more than any of these does
  not bind.

## Counts and headroom

- **Counts.** 863 models (next id 863 = next blob 863), 183 groups, 4,244 strings, 457 composites (next
  `0x6001c9`), 290 DSP registry records: 202 primitive classes and 88 parameter-map operations, with no spare room in
  the block ([dsp_core.md](dsp_core.md)). The 183 audio classes and 76 operation ids that Entries 5 and 7 use are all
  registered.
- **Entry 4.** The partition and the ARM's read window are both 1,048,576 bytes; stock leaves 211,980 free. The
  repo's adder keeps the stock file and appends a new string section and model table (the old copies stay as unused
  bytes): one model gives 992,904 bytes (55,672 free), then about 700 bytes per model (30 models leave about 33,800).
- **Entry 5.** 16,248,832 bytes; stock leaves 3,513,292 free. The repo's adder appends a new directory and a full Blob
  0 copy (2 MB) for the first model, then about 15 KB per model: 30 models come to about 15.2 MB and fit.
- **Blob 0 on the DSP.** Type `0x18` loads Blob 0 into `DM 0x21cd06`, at most `0x7a612` words: stock fills it to
  the word. With the 37-word object heap moved away (the repo's NAM build does this), the buffer can grow up to the
  next heap at `DM 0x2af64c`: `0x92946` words, 99,124 spare. A model blob is staged at `DM 0xed9000`, at most
  `0xd4fb` words each. All stock model blobs together fill 64% of the DSP's `0x400000`-word cache.

## How to add a model

What the repo's `stage_model.py` does, and the rules it has to keep:

1. **Entry 5.** Copy a donor amp's top composite to the end of Blob 0 as the next composite id, make its amp member
   the new primitive (the NAM build uses class `0x128` with DM `0x58a`, PM `0x1be`, SDRAM `0x5000`), raise the amp
   placeholder's SDRAM to `0x5000` in the three amp harnesses, append a model blob (format 3, node tree naming the new
   composite, one parameter-map entry per parameter, defaults) and write a new directory.
2. **Entry 4.** Append a model record (id = blob = next index) with the donor's meta and a new display name, its
   parameters and strings, and add the id to every slot option list that holds the donor (groups 48, 49, 51).
3. **Entry 2.** Raise the Blob 0 buffer size and move the object heap out of its way.

Rules: only append; keep the string offset a multiple of 512 and Entry 4 within 1 MiB; the class's DM / PM / SDRAM
and its three counts must fit the member record it loads into; the model must be in the option list of the sub-slot
its block type uses (else -`0x15`); Entry 4's parameter slots, the blob's parameter map and Entry 0's model-table
counts must agree; Blob 0 must pass the DSP's parser `sw:00178e9e` (give each composite its own member table).

**The real limit.** [verified offline: sizes computed; per-model costs inferred] The repo's composite cloning appends a
fresh copy of the whole composite table for every model, about 3,270 words each, so the 99,124 spare words take about
29 models. Several models can share one top composite (stock does, up to 46 per composite): NAM variants can reuse one
composite, and with one shared table copy a model costs about 70 words of Blob 0.

## Open questions

1. Composite header words 0 and 1, Blob 0's 5-word table, member word 19 and member kind 2: a full read of the DSP's
   root build `sw:0017b3fe` and of `sw:0017bb1a` past the format check.
2. Who reads Entry 4's state table: a search of Entry 0 for reads at model record +`0x18` / +`0x28`.
3. The number of registered DSP class ids used by no entry (31 by this count, 20 in FINDINGS): compare the two
   counting methods.
4. Whether a shared composite table really costs ~70 words per model: build two NAM variants on one composite and
   check Blob 0's length and the DSP parser's result.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x1000ca1c` | dspSlot_createMembers | H | Walks the model's group records; skips a one-option group whose default model has flag m\[4\] != 0; collects (group index, member index, default model) and binds them 12 ... |
| `0x1000caf8` | dspSlot_instantiate | H | Refuses a model with m\[4\] != 0 (-2); blob = m\[13\]; cache hit -> 0x13, miss with room -> upload + 0x13, else 0x03; slot model = m\[3\]; then createMembers |
| `0x1000d6c8` | dspMetaSym_getString | H | String by symbol: record at sym*12+8 {offset, CRC, length}; refuses a too-small buffer (-42) |
| `0x1000d9c8` | dspMgr_loadRootClass | H | Boot calls (0,0) and (1,1) (0x281158d8 / 0x281158e6): model 0 / 1 (HD2_AppDSP0 / 1) instantiated into the root slot |
| `0x1000e0c0` | dspMgr_loadRootGraph | H | Blob 0 (directory entry 0) sent whole as type 0x18 with sel = dsp + 1 into a new root slot; boot calls it for DSP 0 and 1 (0x281158be / 0x281158ca) |
| `0x1000e200` | dspMgr_init | H | dspRes_init (Entry 5), both contexts, rx tasks prio 0x41; veneer 28156a48 |
| `0x10010a04` | dspMeta_init | H | Reads Entry 4's 40-byte header from its stream; checks only the magic 0x4023245e; keeps model table/count, group table/count, str_off, CRC, length in 0x28172990. Called ... |
| `0x10010abc` | dspMeta_getModel | H | 56-byte model record by index (index < model count); seek+read in the 1 MiB window |
| `0x10010b38` | dspMeta_findModelBySymbol | H | Linear search of all model records for word 2 == symbol; -0x15 if none |
| `0x10010c0c` | dspMeta_getGroupOfModel | H | Model's i-th group record: m\[9\] + i*32, i < m\[5\] (arm_export: dspMeta_getChildRecord) |
| `0x10010c9c` | dspMeta_getGroupRecord | H | Group record by group index: group table + i*32, i < 183 |
| `0x10010d18` | dspMeta_getGroupOption | H | Option i of a group record (count +0x14, list +0x18): a model index (arm_export: dspMeta_getChildModelIndex) |
| `0x10010da8` | dspMeta_getParamRecord | H | Parameter record m\[11\] + i*32, i < m\[7\] |
| `0x10010e38` | dspMeta_getOutputRecord | H | Output record m\[12\] + i*28, i < m\[8\]: {0, meta off, name sym, type, output id, min, max} |
| `0x10010ecc` | dspMeta_readMetaList | H | Reads min(count, max) 12-byte {key, type, value} records of any {count, offset} record (model, parameter, group) |
| `0x10011070` | dspMetaSym_init | H | String stream: reads {count, length}; data base = count*12 + 8 |
| `0x10011118` | dspRes_init | H | Reads Entry 5's 6-word header; checks magic 0x28267e5e (else -14); keeps nblobs, directory offset, Blob 0 offset in 0x281729b4. First call of 0x1000e200. (arm_export ... |
| `0x100111b4` | dspRes_getBlob | H | Blob i < nblobs: reads {length, offset} words from the directory, seeks the Entry 5 stream to offset*4, returns stream and length |
| `0x281135f0` | partitionCheck | H | For each entry: sub-header magic 0x56112603 and length != 0; length > size*512 gives status 5 (failure) |
| `0x28114cac` | dspMetaSym_open | H | str_off must be a multiple of 512 (else -4, boot failure); opens the string stream at sector 0x890d + str_off/512 with a 32-sector window at 0x2981e5d4. (arm_export ... |
| `0x2811582c` | boot_openModelStreams | H | Boot site: Entry 4 stream 0x282c5780 with buffer 0x2971dbd4 and 2^11 sectors (whole 1 MiB partition read at once) and Entry 5 stream 0x282c57ec with 0x2981dbd4, 2^2 ... |
| `0x28116124` | partitionTable | H | 3-word records {sub-header sector, data sector, size in sectors}: E2 0x8006/0x8007/0x400, E4 0x890c/0x890d/0x800, E5 0x910f/0x9110/0x7bf8, I/O 0x1cfbc/0x1cfbd/0x20 and ... |
| `0x28172990` | dspMetaState | H | +0 stream, +8 model table, +0xc model count, +0x10 CRC, +0x14 str_len, +0x18 str_off, +0x1c group table, +0x20 group count (CRC and length never read back) |
| `0x281729b4` | dspResState | H | +0 Entry 5 stream, +4 nblobs, +8 directory offset (words), +0xc Blob 0 offset, +0x10 lock |
| `0x2971dbd4` | modelDbWindow | H | SDRAM copy of the whole Entry 4 partition (0x100000 B), read once at boot; every dspMeta read is a copy from it |
| `sw:00178e9e` | graph_parse | H | (see the note) |
| `sw:0017bb1a` | api_apply_class_blob | H | First check: blob word 0 must be 3 (else error); then flag bits of word 1 select the relocation pass |
