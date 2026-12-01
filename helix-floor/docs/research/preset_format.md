# Preset format (stored file and editor blob)

This note describes the preset file of firmware 3.80.0 as the main program (Entry 0) writes and reads it, for tools
that build or edit presets, such as HX Edit Unbound. Code is Thumb, so add 1 to call. The same container is used for
the stored preset file (librarian 0x04 / 0x05 / 0x08) and the editor's edit-buffer blob (editor 0x16 read, 0x15
write; editor_protocol.md). Everything here is [verified offline]: the writer and readers were read, the path
parsers were emulated, and two files written by units were decoded in full (a stored file of 8,290 bytes and an
edit-buffer blob of 7,382 bytes); every table word and section of both matches what the writer produces. Section
keys are given in decimal, as the firmware's switch statements number them, with hex where it helps.

## At a glance

```mermaid
flowchart LR
    hdr["fixstr l6-helix<br/>(0xA9 + 9 bytes)"] --> tbl["str16 of 48 bytes<br/>12 u32 LE offsets"]
    tbl --> map["fixmap of sections"]
    map --> k7["7 meta"] --> k0["0 DSP 0 paths"] --> k1["1 DSP 1 paths"] --> k3["3 footswitches"]
    k3 --> k4["4 controllers"] --> k2["2 Command Center"] --> k5["5 settings"] --> k6["6 selection"]
    k6 --> k10["10 snapshots"] --> k12["12 IR MD5s (only with an IR block)"]
```

## Key facts

### The container

- **Layout.** [verified offline] A msgpack fixstr `"l6-helix\0"` (0xA9 and 9 bytes), then a str16 (0xDA 00 30)
  holding 12 little-endian u32 offsets, then one fixmap of sections. There is no compression, no checksum and no
  MD5 of the preset; the only integrity check is the store's CRC of its own header (storage.md). The open check
  (`0x28104164`, editor side `0x28106a24`) wants a first byte whose low 5 bits are 9, the string "l6-helix", and the
  table as a str16 or fixstr. Write the table as a str16 of exactly 48 bytes.
- **The offset table.** [verified offline] Each word is the file offset of a section's **key byte** (readers take
  key and value together): w0 the top map, w1 key 0, w2 key 1, w3 key 3, w4 key 4, w5 key 2, w6 key 5, w7 key 6,
  w8 key 7, w9 key 10. w10 and w11 both hold the offset just after key 10, which is key 12's offset when key 12 is
  present and the end of the data otherwise.
- **Section order.** [verified offline] Write the sections in the order 7, 0, 1, 3, 4, 2, 5, 6, 10, 12. The reader
  (`0x28103f2c`) derives each size from the difference of two words: key 7 = w1-w8, key 0 = w2-w1, key 1 = w3-w2,
  key 3 = w4-w3, key 4 = w5-w4, key 2 = w6-w5, key 5 = w7-w6, key 6 = w9-w7, key 10 = w10-w9, key 12 = file size -
  w11 (w11-w10 is unused, so keep w10 = w11). A w9 of 0 means "the file size". Keep each section under 0x5000 bytes,
  the read buffer; a larger one gives -42.
- **Words 10 and 11.** [verified offline] Editor 0x15 never reads w10 / w11 (nor keys 7 and 12), so a blob with
  wrong values there loads through the editor but not as a stored file. The repo's `hx_ctl.py` sets both to the end
  of the blob; that is right only when there is no key 12.
- **Logical sections.** [verified offline] `presetFile_readSection` (`0x28103abc`, mode 0 normal, 1 raw, 2 raw if
  present) numbers them 0 = key 7, 1 = key 0, 2 = key 1, 3 = key 3, 4 = key 4, 5 = key 2, 6 = key 5, 7 = key 6,
  8 = key 10, 9 = empty, 10 = key 12, 11 = the whole map.
- **Writer.** [verified offline] `0x280fdb94` writes the top map (9 entries, 10 when the preset has an IR block),
  key 7 and the two path sections, then `0x280fba40` writes keys 3 to 12. The table is written as zeros first and
  rewritten at the end. The stored file (`0x28106af4`, Presets or Marketplace store) and editor 0x16 (`0x280f3a98`,
  a 0x5000-byte buffer) use the same writer, so **the stored file and the editor blob are the same format**; the two
  samples differ only in content and in the writing firmware's version. [inferred] In a mode where preset loads
  alternate between the DSPs (flag `0x2818f624`, presumably Preset Spillover), `0x280fdc74` writes the live DSP's
  path as key 0 and copies the other DSP's section from the stored file into key 1.
- **The name is not in the file.** [verified offline] A preset's name lives in the setlist file (`0x28104358`,
  librarian 0x06 / 0x08). The file index is setlist x 128 + preset (1,026 files; 1024 and 1025 are extra). Librarian
  0x04 streams the stored bytes; 0x05 / 0x08 store the bytes as sent and delete the slot's raw file. The file is
  first parsed when the preset loads.
- **Raw presets are a load cache.** [verified offline] Store 3 (Raw Presets) holds a second file per slot, built by
  `0x28106c54` (writers `0x280fc29c` / `0x280fc398`) after a successful load when none exists. Same header and
  table, a fixmap of 7: keys 8 and 9 = DSP 0 and DSP 1 as str16 record images (0x16A9 bytes each, layout below),
  keys 3, 4, 2, 10 in compact forms, key 5 as a str16 of 86 eight-byte `{type, value}` records; no keys 7, 6, 12.
  The loader prefers the raw sections and falls back to the normal file; any load error deletes the raw file and
  reloads from the normal one (`0x28106d8c`). Reset bit 12 deletes all raw presets. **Never write or restore a raw
  file from a host.** [inferred] A host that writes a preset file by any path other than 0x05 / 0x08 must delete
  that slot's raw file too, or the unit keeps loading the old cache.
- **Loaders.** [verified offline] The stored-preset loader (`0x280fe4e0`) reads key 12 (IR remap), key 1, key 0
  (raw, then normal, then a legacy parser `0x280fd560`), then keys 5, 3, 4, 2, 6, 10; once a section from key 5 on
  fails, every later section gets its defaults. Editor 0x15 (`0x280fdeb4`) handles each section on its own, each
  falling back to its own default.

### The sections

- **Key 7, meta.** [verified offline] A fixmap of 3: 0x24 (36) cstring device code "P21" (the same as the service-5
  identity), 0x23 (35) u32 always written as 0xCE = the firmware version (0x03800020 = 3.80 build 0x20), 0x25 (37)
  cstring build id (empty in files from older firmware). **Never read on load**: no code checks the device or the
  version (all 15 section-read call sites checked).
- **Keys 0 and 1, paths.** [verified offline, emulated] DSP 0 (paths 1A / 1B) and DSP 1 (2A / 2B): `{21 (0x15): u8
  (0 in both samples), 22 (0x16): array of 20 entries}`. Entry i: 0 input A, 1-8 path A slots, 9 output A, 10 split,
  11-18 path B slots, 19 join (the editor's positions, editor_protocol.md). Entry map `{19 (0x13): type, 28 (0x1C):
  entry id (only when not -1), 20 (0x14): body}`. Types: 0 input `{5 source, 7 params}`, 1 output `{6 destination, 7
  params}`, 2 split `{14 {5, 7}, 15 {8 model, 13, 10 on, 7 params}, 18 bool}`, 3 join `{16 {6, 7}, 17 {8 model, 13,
  10, 7}, 18}`, 6 block, 7 `{8 u32 model, 9 kind, 10 on, 7 params}` ([inferred] the looper), 8 empty (nil body).
  Types 4 and 5 exist in the code but were not seen. Emulated, a path section round-trips byte for byte.
- **The block body.** [verified offline] A fixmap of 5 (`0x280fff68`, parser `0x28100064`): 24 (0x18) model map
  `{23 dual bool, 25 model id (int), 26 second model / cab id or -1}`, 9 kind (the ARM block type), 10 enabled, 11
  params, then either 12 the second model's params (dual blocks) or, for kinds 0x13-0x15 (IR blocks), 27 (0x1B) a
  cstring with the IR's MD5 in hex (33 bytes; 65 for a dual IR). On load the MD5 re-points the block at the slot
  that holds that IR. Params = `{2 u8 count, 3 u8 count, 4 array of values}`, each value by its msgpack type (1 bool,
  2 int, 3 float32). In both samples key 3 = key 2 - 1 for every kind-8 block; [inferred] values from index key 3 on
  form a second group (`0x28144f50` treats them so for inputs and outputs). Keep a params array to the model's
  parameter count, and write keys 2 and 3 as the unit writes them for that model.
- **The record image** (core record, raw sections, editor 0x1A / 0x1B, clipboard, user model defaults). [verified
  offline, emulated] One byte (key 21), then 20 records of 0x122 bytes: +0 type, +1 i32 entry id, +5 dual, +6 i32
  model, +0xA i32 second id, +0xE kind, +0xF on, +0x10 count (key 2), +0x11 count (key 3), +0x12 27 values of `{u8
  type, u32}`, +0x99 the second model's values or the IR MD5.
- **Key 3, footswitches.** [verified offline] (`0x280c145c` / `0x280c1704`) `{7: EXP toe byte, 8: array of 13 (one
  per switch) of nil or an array of node maps}`. Node map `{10 node index, 11 node, 12 momentary, 13 label flag, 14
  label, 15 colour flag, 16 colour}`; keep labels to 16 characters. Node `{0 type (1 block bypass, 2 parameter
  toggle), 5 name, 6 RGB, 7 on, 8 target position (0-19, an entry index of DSP 0), 9 parameter ref {28, 29
  parameter index, 41}, 0x5E assignment id}`. The loader also takes 5 (an array of strings) and an older node
  layout.
- **Key 4, controllers.** [verified offline] (`0x280aa63c`, entry `0x280aa158`) array16 of 20 sources, each nil or
  an array of `{0: slot byte, 1: entry}`; entry `{0 source, 1 u32 (the CC number), 2 min, 3 max (typed), 4 kind, 5
  target position, then 6 parameter ref, 7 and 13, or 8-12 and 13 for the other kinds}` (controllers.md).
- **Key 2, Command Center.** [verified offline] (`0x280a35c4`) `{0: array16 of 24 message types as int16 (0xD1), 1:
  array16 of 24 arrays of 7 uint8 (0xCC)}`; slots 0-5 instants, 6-18 FS 1-13, 19-23 others (controllers.md).
- **Key 5, per-preset settings.** [verified offline] (`0x280fba40`, parser `0x280fb6b8`) map16 `{setting id: typed
  value}` for 86 ids from the table `0x280fef58`: 16 (Preset BPM), 45-56, 30, 111-116 (Variax), 252-287, 326-352,
  380, 381, 134. Value types: 0 nil, 1 bool, 2 or 9 int, 3 float32. A setting that cannot be read is written as id
  and nil. Older writers leave out 264, 265, 276 and 277. Key 5 sets these per-preset settings by id: write
  only these 86 ids.
- **Key 6, selection.** [verified offline] `{0x62 (98): selected block, 0x1A (26): byte}`.
- **Key 10, snapshots.** [verified offline] As in snapshots.md: `{6 current, 7 Command Center count, 8 parameter
  count, 9 positions (40; 32 from older writers), 10 array of 8 records, 13 array of 40 bools}`; a record holds 0
  used, 1 Command Center lists, 2 parameters `[bool, index, value]`, 3 block states, 4 name (16 characters), 5 tempo
  f32, 11, 12, 14.
- **Key 12, IR MD5s.** [verified offline] array16 of 128 cstrings, the MD5 of each IR slot (from the IR table
  `0x2818f8c0`, 0x70 bytes a slot), written only when the preset has an IR block. On load it re-points IR slots by
  MD5 (`0x280fe228`). Write exactly 128 entries, and only when the preset has an IR block (an older writer left one
  in a file without one).

### Unknown keys and unknown models (stock 3.80)

- **Nothing is preserved.** [verified offline] Every save, and the editor 0x16 read, re-serializes from the live
  models, so a key the writer does not know is gone after the next save on the unit. A stored file is rewritten
  without a user save only when the loader asks for it: a path loaded through the legacy parser, a raw section that
  failed while the normal one loaded, or IR blocks present while key 12 is missing or bad.
- **Top-level keys.** [verified offline] Only the ranges the table points at are read, and an extra key inside a
  range is ignored by that section's parser. A key placed after key 10, where w10 / w11 point, is read as the IR
  list. Do not add top-level keys.
- **Do not add keys inside path maps.** [verified offline, emulated] The path parsers (`0x28101608`, `0x28101080`,
  `0x28100064`, `0x280ff518`, `0x280ff854`) only know their own keys; a key they do not know disturbs the entries
  after it. Emulated: an unknown key after 21 / 22 in the section map is harmless; before them, all 20 entries
  are lost; in an entry map or a block body, the rest of that DSP's entries come back wrong (type 0), and a type 0 at
  a block position fails `0x2813c564`, so the whole DSP fails to apply.
- **Other sections.** [verified offline] Footswitches and Command Center: an unknown key gives -3 and the section is
  rejected (defaults). Key 6: an unknown key is logged and its value is not stepped over. Use only the keys above.
- **Unknown model id.** [verified offline, emulated] The parser keeps any id; the apply step (`0x281410f4`) looks it
  up in the preset-id table `0x284c8758` and the info table `0x284e575c`. Emulated with stock code on RAM read from a
  unit: a known id applies, a free id gives -302. That aborts the DSP (`0x28146c14`); the loader tries the normal
  section and the legacy parser, then `0x280fe314` resets the **whole** preset to empty defaults (both DSPs cleared
  by `0x28137c88`; footswitches, controllers, Command Center and snapshots default). The caller deletes only the raw
  file and does not rewrite the stored one. So on stock firmware a preset with an unknown model (such as the NAM
  block, id 380) loads as an empty preset but stays on flash as it was, until the user saves over that slot.
  Through editor 0x15 only the paths are cleared; the other sections load. [verified on a unit] On the repo's NAM
  image, id 380 has an info table entry; [inferred] so the same preset loads there.

## Hook points

- `0x280fdb94` (top map, keys 7, 0, 1) and `0x280fba40` (keys 3-12) write every section; `0x280fe4e0` (stored file)
  and `0x280fdeb4` (editor 0x15) read them; `0x28106d8c` loads a slot and decides on rewrites and raw files.
- `0x280fff68` / `0x28100064` write and parse one block body; `0x281410f4` resolves a record's model id.

## Open questions

- The meaning of path key 21, split / join keys 13 and 18, block kinds beyond the ones seen, and the bodies of
  types 4, 5 and 7: read a preset with split / join edits and a looper through editor 0x16 (read-only) and decode it.
- Controller entry keys 8-12 and footswitch node keys 1-4: emulate `0x280aa158` / `0x280c0d80` on RAM read from a
  unit.
- Whether the alternation mode is Preset Spillover: find the setting id that writes `0x2818f624`.
- The load of a stored preset with an unknown model on a stock unit (an empty preset is expected, the file left as
  it was): one test on stock firmware.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x280a35c4` | cc_savePreset | H | key 2: {0 array16 24 types as int16, 1 array16 24 x 7 uint8}; raw: fixstr 24 + str16 0xa8 |
| `0x280aa63c` | ctrl_savePreset | H | key 4: array16 of 20 sources, each nil or array of {0 slot, 1 entry (0x280aa158)} |
| `0x280c145c` | fsStomp_serialize | H | writes the model as msgpack map {7: EXP mode byte (view+0x41), 8: array\[13\] of node maps}; each node map: 10 slot, 11 node (0x280c0d80: 5 name, 6 RGB, 7 on, 8 target ... |
| `0x280c1704` | fsStomp_loadPreset | H | key 3 loader: {7 EXP byte, 8 array 13 of node lists, 5 string list}; node-map jump table 0x280c1b3a keys 8..16 (8 = legacy layout shift); others -> -3 |
| `0x280f3a98` | edcmd16_getEditBuffer | H | editor 0x16 (not in the Ghidra export): same container into the 0x5000 buffer 0x280fba30, writer 0x280fdb94 or 0x280fdc74 with the other DSP's records from the stored ... |
| `0x280fb6b8` | preset_loadSettings | H | (see the note) |
| `0x280fba40` | preset_serializeRest | H | key 3 (0x280c145c), key 4 (0x280aa63c), key 2 (0x280a35c4), key 5 (map16 of 86 settings ids from u16 table 0x280fef58, id 16 from the core), key 6 {0x62 selected block ... |
| `0x280fdb94` | preset_serialize | H | top fixmap (9 + IR present), key 7, key 0 (DSP0), key 1 (DSP1) via signalFlowPack_28101560, then 0x280fba40; fills table words 0,8,1,2 |
| `0x280fdc74` | preset_serializeAlt | H | alternation-mode variant: key 0 = live DSP (0x28093ed0), key 1 = stored records of the other DSP or nil |
| `0x280fdeb4` | editbuf_load | H | editor 0x15 loader: sections by table words (key6 and key10 to end of blob), each section falls back to its own default; never reads key 7 or key 12 |
| `0x280fe228` | preset_remapIrListByMd5 | H | key 12 array -> core+0xc08 remap; no key check; array length not bounded by 128 |
| `0x280fe314` | preset_loadEmpty | H | fallback when a path cannot be applied: clears both DSPs (0x28137c88), default FS, controllers, CC, snapshots, selection |
| `0x280fe4e0` | preset_loadFromFile | H | stored-preset loader: key12 IR remap, key1 -> DSP1, key0 -> DSP0 (raw first, then normal, then legacy parser 0x280fd560), key5, key3, key4, key2, key6, key10; error from ... |
| `0x280fef58` | presetScopeSettingIds | H | u16 list of settings saved per preset: 0x10, 0x2d..0x38, 0x1e, 0x6f..0x74, 0xfc..0x11f, 0x146..0x160, 0x17c, 0x17d, 0x86 |
| `0x280ff518` | signalFlow_unpackParams | H | (see the note) |
| `0x280fff68` | signalFlow_packBlockBody | H | fixmap 5 {24 model map, 9 kind, 10 on, 11 params, 12 second params or 27 IR MD5 cstring for kinds 0x13-0x15} |
| `0x28100064` | signalFlow_unpackBlockBody | H | reads keys 9,10,11,12,24,27 (27 = IR MD5, remaps the slot by MD5); other keys not skipped. (Old name unpackIrBlock: it is the normal block body parser) |
| `0x28101080` | signalFlow_unpackElementRecord | H | block/element record msgpack -> 0x122-B record: 0x13 kind (0 in A,1 out A,2 split,3 merge,4,5,6 block,7,8 empty), 0x1c u32 at +1, 0x14 body by kind (6: 0x28100064) |
| `0x28101608` | signalFlow_unpackPath | H | {21 u8, 22 array of 20 entries} -> 1 + 20 x 0x122 record image; unknown keys not skipped (desync) |
| `0x28103abc` | presetFile_readSection | H | (desc, logical 0..11, mode 0 normal / 1 raw / 2 raw if present, buf, max) reads key+value bytes of one section; logical 0=key7 1=key0 2=key1 3=key3 4=key4 5=key2 6=key5 ... |
| `0x28103f2c` | presetFile_sectionSizes | H | sizes from the 12-word table: key7=w1-w8, key0=w2-w1, key1=w3-w2, key3=w4-w3, key4=w5-w4, key2=w6-w5, key5=w7-w6, key6=w9-w7, key10=w10-w9, key12=size-w11; raw layout ... |
| `0x28104164` | presetFile_open | H | opens the Presets (or Marketplace) file: checks byte0 & 0x1f == 9 and "l6-helix", reads the table string (length from the file, unclamped) to desc+0xa0, computes section ... |
| `0x28104358` | preset_rename | H | renames in the setlist file only (the preset file holds no name) |
| `0x28106a24` | editbuf_loadBlob | H | checks magic, reads the table (clamped), calls 0x280fdeb4, then key 6 |
| `0x28106af4` | preset_writeFile | H | rewrites the stored file from the live models: "l6-helix", zero table, 0x280fdb94 (or 0x280fdc74 in the alternation mode), seek back, final table |
| `0x28106c54` | rawPreset_writeFile | H | writes the Raw Presets file (0x280fc29c / 0x280fc398) |
| `0x28106d8c` | preset_loadSlot | H | opens the file, loads; on error deletes the raw file and reloads; on 1 rewrites the normal file (0x28106af4) and the raw file; builds the raw file when missing (flag ... |
| `0x28137c88` | core_clearAllPaths | H | clears both DSPs (0x28143150 for 0 and 1) and resets |
| `0x2813c564` | helixCore_kindFitsPosition | H | may record kind k go to an element of this kind: block positions take 6/7, kind 8 (empty) fits anywhere, path kinds per tables |
| `0x281410f4` | core_modelDescFromRecord | H | record model fields -> descriptor; unknown preset id -> -302 (free id: 0x2813e408 gives -21) |
| `0x28144f50` | helixCoreInt_applyBlockEdit | M | block edit / snapshot funnel; IR name -> slot |
| `0x28146c14` | core_applyDspRecords | H | applies 20 records to one DSP; any block failure aborts that DSP's load; looper (type 7) limited to one DSP (core+0xa94) |
| `0x2818f624` | g_singlePathMode | M | when 1 the home view lays out and paints only the path in byte 0x28093ed0 (rows at y 162/234); what sets it not traced |
| `0x2818f8c0` | g_irTable | H | 128 x 0x70: +0 ch,+1 lenClass,+4 checksum,+8 name\[64\],+0x49 id\[33\],+0x6c present |
| `0x284e575c` | presetIdInfoTable | H | per-preset-id model info pointers (0 = free id); 380 points to 0x1001f184 on the NAM image |
