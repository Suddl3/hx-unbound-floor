# Address index: Preset format

Every **high-confidence** address found for this part of firmware 3.80.0 ([preset_format.md](../preset_format.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x280a35c4` | cc_savePreset | H | key 2: {0 array16 24 types as int16, 1 array16 24 x 7 uint8}; raw: fixstr 24 + str16 0xa8 |
| `0x280a373c` | cc_loadPreset | H | key 2 loader; unknown key -> -3 |
| `0x280aa63c` | ctrl_savePreset | H | key 4: array16 of 20 sources, each nil or array of {0 slot, 1 entry (0x280aa158)} |
| `0x280c11b8` | fsStomp_parseNodeRecord | H | preset-file style node parser: keys 0 type (+9), 1 target (+0xc), 2/9 model select (+0x14), 3 (+0x18), 4 (+0x1c), 5 name (+0x24, 17 B), 6 RGB (+0x21), 7 on (+0x20), 8 ... |
| `0x280fb6b8` | preset_loadSettings | H | (see the note) |
| `0x280fba40` | preset_serializeRest | H | key 3 (0x280c145c), key 4 (0x280aa63c), key 2 (0x280a35c4), key 5 (map16 of 86 settings ids from u16 table 0x280fef58, id 16 from the core), key 6 {0x62 selected block ... |
| `0x280fc5fc` | preset_loadSelection | H | key 6 parser {0x62 selected block, 0x1a byte}; legacy {4: ...} form; unknown key logged, value not skipped |
| `0x280fda64` | preset_writeTable | H | writes da 00 30 + 48 table bytes |
| `0x280fdaa4` | preset_readTable | H | editor-side table read, clamps the string to 48 bytes |
| `0x280fdb08` | preset_writeMeta | H | key 7: fixmap 3 {0x24 cstring device "P21", 0x23 u32 (0xce) firmware version, 0x25 cstring build id} |
| `0x280fdb94` | preset_serialize | H | top fixmap (9 + IR present), key 7, key 0 (DSP0), key 1 (DSP1) via signalFlowPack_28101560, then 0x280fba40; fills table words 0,8,1,2 |
| `0x280fdc74` | preset_serializeAlt | H | alternation-mode variant: key 0 = live DSP (0x28093ed0), key 1 = stored records of the other DSP or nil |
| `0x280fde28` | preset_loadPath | H | path section -> records: str16 0x16a9 (raw) used as is, map parsed by 0x28101608; then HelixCore_28137f30(core, dsp, records) |
| `0x280fdeb4` | editbuf_load | H | editor 0x15 loader: sections by table words (key6 and key10 to end of blob), each section falls back to its own default; never reads key 7 or key 12 |
| `0x280fe314` | preset_loadEmpty | H | fallback when a path cannot be applied: clears both DSPs (0x28137c88), default FS, controllers, CC, snapshots, selection |
| `0x280fe4e0` | preset_loadFromFile | H | stored-preset loader: key12 IR remap, key1 -> DSP1, key0 -> DSP0 (raw first, then normal, then legacy parser 0x280fd560), key5, key3, key4, key2, key6, key10; error from ... |
| `0x280fef58` | presetScopeSettingIds | H | u16 list of settings saved per preset: 0x10, 0x2d..0x38, 0x1e, 0x6f..0x74, 0xfc..0x11f, 0x146..0x160, 0x17c, 0x17d, 0x86 |
| `0x280ff414` | signalFlow_packParams | H | {2 count, 3 count, 4 array of count values} (values via 0x281439b4 + 0x280f8ce4) |
| `0x280ff518` | signalFlow_unpackParams | H | (see the note) |
| `0x280ff66c` | signalFlow_packModel | H | {23 dual, 25 model id, 26 second id} with signed ints |
| `0x280fff68` | signalFlow_packBlockBody | H | fixmap 5 {24 model map, 9 kind, 10 on, 11 params, 12 second params or 27 IR MD5 cstring for kinds 0x13-0x15} |
| `0x28100940` | signalFlow_packEntry | H | writes {19, \[28\], 20}; type 6 body via 0x280fff68 |
| `0x28101080` | signalFlow_unpackElementRecord | H | block/element record msgpack -> 0x122-B record: 0x13 kind (0 in A,1 out A,2 split,3 merge,4,5,6 block,7,8 empty), 0x1c u32 at +1, 0x14 body by kind (6: 0x28100064) |
| `0x28101560` | signalFlow_packPath | H | record image -> {21, 22}; round trip byte-identical on all 4 sample path sections |
| `0x28101608` | signalFlow_unpackPath | H | {21 u8, 22 array of 20 entries} -> 1 + 20 x 0x122 record image; unknown keys not skipped (desync) |
| `0x281038a8` | presetFile_sectionSize | H | size of a logical section (normal / raw / larger of both) |
| `0x2810396c` | presetFile_hasSection | H | section size != 0 (used with 11/raw to test whether a raw file exists) |
| `0x28103f2c` | presetFile_sectionSizes | H | sizes from the 12-word table: key7=w1-w8, key0=w2-w1, key1=w3-w2, key3=w4-w3, key4=w5-w4, key2=w6-w5, key5=w7-w6, key6=w9-w7, key10=w10-w9, key12=size-w11; raw layout ... |
| `0x28104358` | preset_rename | H | renames in the setlist file only (the preset file holds no name) |
| `0x28106a24` | editbuf_loadBlob | H | checks magic, reads the table (clamped), calls 0x280fdeb4, then key 6 |
| `0x28106af4` | preset_writeFile | H | rewrites the stored file from the live models: "l6-helix", zero table, 0x280fdb94 (or 0x280fdc74 in the alternation mode), seek back, final table |
| `0x28106c54` | rawPreset_writeFile | H | writes the Raw Presets file (0x280fc29c / 0x280fc398) |
| `0x28106d8c` | preset_loadSlot | H | opens the file, loads; on error deletes the raw file and reloads; on 1 rewrites the normal file (0x28106af4) and the raw file; builds the raw file when missing (flag ... |
| `0x28137c88` | core_clearAllPaths | H | clears both DSPs (0x28143150 for 0 and 1) and resets |
| `0x2813c564` | helixCore_kindFitsPosition | H | may record kind k go to an element of this kind: block positions take 6/7, kind 8 (empty) fits anywhere, path kinds per tables |
| `0x281410f4` | core_modelDescFromRecord | H | record model fields -> descriptor; unknown preset id -> -302 (free id: 0x2813e408 gives -21) |
| `0x28146c14` | core_applyDspRecords | H | applies 20 records to one DSP; any block failure aborts that DSP's load; looper (type 7) limited to one DSP (core+0xa94) |
| `0x284e575c` | presetIdInfoTable | H | per-preset-id model info pointers (0 = free id); 380 points to 0x1001f184 on the NAM image |
