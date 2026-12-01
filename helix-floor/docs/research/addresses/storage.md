# Address index: Storage

Every **high-confidence** address found for this part of firmware 3.80.0 ([storage.md](../storage.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x1000421c` | sdStream_seek | H | Inside the window only moves the position; outside reads a full new window starting at the target sector |
| `0x100042d4` | sdStream_flushIfDirty | H | vtable slot 3 (vtable 0x1000c114 holds 0x100042d5); not a Ghidra function entry, falls into 0x100042de |
| `0x100042de` | sdStream_flush | H |  |
| `0x10004310` | sdStream_write | H | write-back cache |
| `0x100043bc` | sdStream_read | H | vtable slot 0 |
| `0x1000446c` | sdStream_open | H | (stream, buf, log2 sectors, sector): window = 2^n sectors (pool sector if buf 0), reads the whole window at open |
| `0x10004510` | sdStream_close | H |  |
| `0x10004a5c` | sdStream_allocPoolSector | H | allocates one 512 B buffer from pool object 0x10081b20 (via 0x10011828 -> 0x28108888); buffers 0x10080718..0x10081b20 (10 x 512 + 8) |
| `0x10004a68` | sdStream_isPoolBuffer | H | 0x10080718 <= p < 0x10081b20 |
| `0x10004a88` | sdStream_freePoolSector | H | 0x281088c8(pool 0x10081b20, buf) |
| `0x1000504c` | sdmmc_readSectors | H | (see the note) |
| `0x10005194` | sdmmc_writeSectors | H | (buf, sector, count) |
| `0x2809b738` | irStore_getFs | H | returns 0x281931c0 |
| `0x2809b740` | irStore_numSlots | H | returns 0x80 |
| `0x2809b744` | irStore_getTable | H | returns 0x2818f8c0 |
| `0x2809b74c` | irStore_headerSize | H | returns 0x200 |
| `0x2809bae8` | irStore_reloadPresetIrRefs | H | opens the current preset file, reads section 10, remaps the IR list by MD5 (0x280fe228); on failure calls HelixCore_2813817c; closes |
| `0x280b2e8c` | favorites_rebuild | H | opens Favorites file 0 mode 1 and writes 128 empty 0x150-byte records (+0x2c = 8, ff ff ff ff) |
| `0x280b2f94` | favorites_init | H | 1 file @0x2a367c, 128 KB cache |
| `0x280ea374` | storeRegistry_register | H | (fs, name), 10 entries at 0x281c500c |
| `0x280eaea4` | store_restoreFromMsgpack | H | (fs, stream): array of nfiles str blobs / nil |
| `0x280eb118` | store_restoreOneFile | H | (fs, index, stream) |
| `0x280ee19c` | lib_registerCommand | H | table 0x281c927c, 0x14 B per command, index < 0x7c |
| `0x280eea2c` | lib_cmdIrImport | H | librarian cmd 9, chunked; buffer 0x281cf23c, record 0x281d26ac |
| `0x280eebc0` | lib_cmdIrRename | H | librarian cmd 10 |
| `0x280eec0c` | lib_cmdIrExport | H | librarian cmd 11: refuses a marketplace slot (0xffffff9b) unless request byte +0x12 is set; opens mode 0, length = size - 0x200, seeks 0x200, streams |
| `0x280eece4` | lib_cmdIrDelete | H | librarian cmd 15 |
| `0x280f12fc` | lib_validateIrImport | H | (see the note) |
| `0x280fa034` | globals_init | H | rjfs_init(0x281db6bc, locks, 0x10, 0x1ec82, 0xa0, 0x14) + register "Globals" |
| `0x280fa4cc` | globals_writeFile | H | (file) msgpack writer: file 0 = set 1 (ids 0xbe..0xcb, 14), 1 = set 2 Global Settings (ids 0..0x88, g_settings_main), 2 = set 0 (ids 0x96..0xa4, 15), 4 = set 3 (11 ... |
| `0x280fa758` | globals_resetKeepFile3 | H | deletes Globals files 0-2 and 4-7 |
| `0x280fa8e8` | globals_readFile | H | (file): opens Globals file n (fs 0x281db6bc, inits on demand), reads it whole, msgpack-parses a 1-entry map {set: \[{id: value}...\]} and applies it (0x280fa79c) |
| `0x280fb364` | globalParams_init | H | rjfs_init(0x281db738, locks, 0x10, 0x22174a, 0xa0, 0x28): 4 files |
| `0x280fb38c` | globalParams_writeFile0 | H | file 0 = u8 count (4 B), count x {u16 id, u32 offset} (8 B), records of 0x28 at 0x644; written with g_settings_main (0x89 records) |
| `0x280fb47c` | globalParams_writeFile1 | H | file 1 = same layout with 0x2c-byte records (the 0x96.. set) |
| `0x280fb568` | globalParams_readFile | H | (file): reads the index and applies each record via appGlobalParams_28150914(core, id \[+0x96 for file 1\], rec); used only as a fallback when the msgpack Globals read ... |
| `0x280fe228` | preset_remapIrListByMd5 | H | key 12 array -> core+0xc08 remap; no key check; array length not bounded by 128 |
| `0x28100064` | signalFlow_unpackBlockBody | H | reads keys 9,10,11,12,24,27 (27 = IR MD5, remaps the slot by MD5); other keys not skipped. (Old name unpackIrBlock: it is the normal block body parser) |
| `0x28102818` | mpIndex_readEntry | H | marketplace index module (3 instances x 0x84 B): reads the 12-byte entry of file `index` into the cache (+0x60), zeroes it if empty |
| `0x28102ddc` | mpIndex_setEntry | H | writes {+0 u32, +4 u32, +8 u16 flag} and updates the flag bitmap |
| `0x28103874` | presetFile_initDesc | H | (index, name, desc): zero 0x188 B, +0 index, +4 name <= 0x13 chars |
| `0x28103abc` | presetFile_readSection | H | (desc, logical 0..11, mode 0 normal / 1 raw / 2 raw if present, buf, max) reads key+value bytes of one section; logical 0=key7 1=key0 2=key1 3=key3 4=key4 5=key2 6=key5 ... |
| `0x28103eec` | presetFile_close | H | closes desc+0x18 and desc+0xd0 |
| `0x281040a4` | presetFile_openRaw | H | same for the Raw Presets file into desc+0xd0 / table +0x158 (raw size formula) |
| `0x28104164` | presetFile_open | H | opens the Presets (or Marketplace) file: checks byte0 & 0x1f == 9 and "l6-helix", reads the table string (length from the file, unclamped) to desc+0xa0, computes section ... |
| `0x28104274` | veneer_presetMgmt_init | H | b.w 0x28106000; called from app_init2 at 0x280934cc |
| `0x28104d64` | rawPresets_factoryRestore | H | from entry 14 @0x1a134e |
| `0x28104dd4` | setlistsGlobals_factoryRestore | H | setlists from 0x12086d, Globals file 3 from 0x1207cc |
| `0x28105134` | setlists_initStore | H | Setlists @0x1ed24, Factory Setlists @0x12086d |
| `0x2810522c` | presets_initStores | H | Presets @0x1edc6, Raw Presets @0x9f1c8, Factory Presets @0x12090d |
| `0x281053bc` | presetMgmt_bootResetHandler | H | acts on reset word 0x282c574c |
| `0x28105538` | setlist_rename | H | (setlist, name): changes the 16-char name (8 entries, table +0xb4, 8th at +0x1b0) and rewrites the name list (8 x 16 B) into Globals file 3 |
| `0x28105968` | setlists_getFs | H | 0x281ed3b0 |
| `0x28105970` | presets_getFs | H | 0x281ee554 |
| `0x28105978` | rawPresets_getFs | H | 0x281ee5d0 |
| `0x28106000` | presetMgmt_init | H | Globals fs, preset stores, setlists, boot reset handler |
| `0x281063b0` | preset_setName | H | (list position a, b, name): copies a 16-char name (empty -> default name) into the cached entry {u32 preset file index, name}; rewrites the Setlists file of whichever of ... |
| `0x281074a0` | irMarket_init | H | index fs 0x281faa50 @0x2217ea, data fs 0x281f9870 @0x2a2474 |
| `0x28107568` | irMarket_getV7d | H | u32 at +0 of the slot's index entry (IR info key 0x7d; set by import key 0x7d via 0x281075d0) |
| `0x2810759c` | irMarket_isMarketSlot | H | u16 flag at +8 of the slot's 12-byte marketplace index file (key 0x7b), from an in-RAM bitmap once scanned (0x28102974) |
| `0x28107660` | irMarket_getV7c | H | u32 at +4 of the slot's index entry (key 0x7c, set by 0x28107630); ir_slotUsed 0x2809b8dc uses THIS (not the 0x7b flag) to choose the marketplace data fs |
| `0x28107694` | irMarket_formatAll | H |  |
| `0x281076d0` | irMarket_setIndexEntry | H | (slot, flag u16 -> +8, v7c -> +4, v7d -> +0): writes the 12-byte index file (rJFS write+close) and the RAM bitmap; IR delete passes zeros |
| `0x28107708` | irMarket_getDataFs | H | returns 0x281f9870 (inits on first use) |
| `0x28107800` | presetMarket_init | H | index @0x22186c, data @0x222073 |
| `0x281078c4` | presetMarket_isMarketPreset | H | same index module (0x28102ac0) on the preset-marketplace instance |
| `0x281078e4` | presetMarket_formatIndex | H |  |
| `0x28107930` | presetMarket_getDataFs | H | returns 0x281fb3a0 |
| `0x28108480` | md5_update | H | MD5 block update used 3x by md5_hex 0x2810850c; emulated md5_hex output equals hashlib.md5 of the samples |
| `0x2810850c` | md5_hex | H | (data, len, raw16 out or 0, hex33 out) |
| `0x28110aac` | bootFlag_read | H | persistent boot request (demoMode.c, 1-file store 0x2a3677): read at boot -> reset word = value << 8, then deleted (0x28110c1c); set by editor cmd 79 (value) / cmd 0x57 ... |
| `0x28111ac4` | rjfs_calcGeometry | H | nfiles = total/spf; end = base+total |
| `0x28111b1c` | rjfs_invalidateCopyHeader | H | (see the note) |
| `0x28111b60` | rjfs_writeCopyHeader | H | crc32 over {len,seq} (8 B) -> +0x38; write 12 B at copy*0xc; commit point |
| `0x28111be8` | rjfs_acquireWriterSlot | H | max 5 open writers per fs (error 0xffffff2a) |
| `0x28111cd0` | rjfs_releaseWriterSlot | H |  |
| `0x28111ce4` | rjfs_copyNewestIntoWriter | H | mode 2 (modify): copies newest copy via static reader 0x282c5630 / buffer 0x282c5430 |
| `0x28111dac` | rjfs_openSlotCheckHeaders | H | opens the slot stream, CRC-checks both 12-byte headers; one bad -> copies the good header over it and copies len bytes of data into the bad copy; BUG confirmed by ... |
| `0x28111eb0` | rjfs_repairSrcSector_bug | H | (see the note) |
| `0x28112020` | rjfs_open | H | (fs, index, mode 0 read/1 write/2 modify, handle, force); headers kept in statics 0x282c5684/0x282c5690 |
| `0x281121e8` | rjfs_open_veneer | H | calls 0x28112020; used by all stock callers |
| `0x28112290` | rjfs_close | H | writer: flush, seq+1, write header (commit) |
| `0x28112338` | rjfs_read | H | (h, buf, n) clamped to length |
| `0x281123ec` | rjfs_seek | H | (h, off, whence 0 = from data start / 1 = relative); raises a writer's length |
| `0x28112498` | rjfs_write | H | (h, buf, n) clamped to max copy size |
| `0x28112564` | rjfs_getLength | H | returns h+0x30 |
| `0x28112568` | rjfs_abort | H | close without commit |
| `0x281125dc` | rjfs_open_veneer2 | H | calls 0x28112020 |
| `0x281125ec` | rjfs_initBuffered | H | (fs, locks, locks_size, base, total, spf, cache_buf, cache_log2_sectors) |
| `0x2811268c` | rjfs_init | H | (fs, locks, locks_size, base, total, spf); locks_size >= 2*nfiles; max copy = (spf*512-24)/2 |
| `0x2811271c` | rjfs_format | H | rjfs_delete on every file |
| `0x281127fc` | rjfs_delete | H | open mode 1 with force + close -> committed length 0 |
| `0x281128b8` | rjfs_size | H | (fs, index) -> newest length, 0 = empty; runs the header check, so it also performs the (buggy) repair and can write; compares seq unmasked (open masks 0x0fffffff) |
| `0x28112918` | rjfs_fileTag | H | (fs, index) -> crc field of the newest header (masked seq compare); emulated: equals the newest header's crc; also runs the repair; callers 0x280ef534, 0x281048c4 |
| `0x28112990` | rjfsStream_seek | H | rjfs_seek on the stream's second handle (+0xc); vtable 0x28112aa4 = {0x28112981, 0x28112989, 0x28112991, 0x28112999} |
| `0x281129e4` | rjfsStream_open | H | (stream, -, -, mode, fs, index): opens a mode-0 reader at +0x60 and then a handle in `mode` at +0xc on the same file (reader on newest copy, writer on the older) ... |
| `0x28112a38` | rjfsStream_reopen | H | (stream, mode, index): reopens both handles on another file index; 0xffffff32 if the stream was never opened |
| `0x28112ab4` | crc32_init | H |  |
| `0x28112abc` | crc32_update | H | standard reflected CRC-32, table 0x28112af8 |
| `0x28112af4` | crc32_final | H |  |
| `0x28112f84` | fletcher32_fromStream | H | 32-bit-word Fletcher; only caller is fwUpdate 0x281136d0 |
| `0x28113018` | crc32_fromStream | H | (stream, nbytes, out) |
| `0x28114a20` | resetMode_globals | H | bit 8 of 0x282c574c |
| `0x28114a30` | resetMode_restoreSetlists | H | bit 9 |
| `0x28114a40` | resetMode_restorePresets | H | bit 10 |
| `0x28114a50` | resetMode_restoreIRs | H | bit 11 |
| `0x28114a60` | resetMode_clearAll | H | bit 13 |
| `0x28114a70` | resetMode_rebuildPresets | H | bit 12 |
| `0x28114a80` | resetMode_measureLoadTimes | H | bit 14 ("Measuring Preset load times...", reset value 0x4000): only caller is the tail of the boot reset handler (0x2810547e) with the result discarded; set only via the ... |
| `0x28114a90` | resetMode_clearCurrentPreset | H | bit 16 ("Clearing current Preset...", 0x10000); called by app_init2 0x280938ee |
| `0x28114aac` | resetMode_umds | H | bit 18: used only by the UMD store init (0x28126dd4) |
| `0x28114abc` | resetMode_favorites | H | bit 19: favorites_init rebuilds Favorites on it |
| `0x28114acc` | resetMode_message | H | status string for the reset value |
| `0x28115688` | bootReset_decide | H | (see the note) |
| `0x2814f14c` | globals_saveWorker | H | saves dirty settings stores: +4 (Global EQ) -> 0x280fa730, +5/+10 main store, +6 0x96 store, +9 another |
| `0x281567b0` | veneer_dspMgr_sendCmd | H |  |
| `0x281567e0` | veneer_mutex_lock | H | veneer to 0x10089149; paired with unlock around store critical sections |
| `0x281569f8` | veneer_mutex_unlock | H | veneer to 0x10089169 |
| `0x28156ba8` | veneer_sdStream_close | H |  |
| `0x28156c68` | veneer_sdStream_open | H |  |
| `0x28156cc8` | veneer_mutex_create | H | ldr.w pc veneer to 0x1008910d; used once per mutex object before lock/unlock |
