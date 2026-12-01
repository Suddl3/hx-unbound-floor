# Address index: Storage

Every **high-confidence** address found for this part of firmware 3.80.0 ([storage.md](../storage.md) is the note). An index from one mapping pass of the main program, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x1000421c` | sdStream_seek | H | vtable slot 2 |
| `0x100042d4` | sdStream_flushIfDirty | H | vtable slot 3 (vtable 0x1000c114 holds 0x100042d5); not a Ghidra function entry, falls into 0x100042de |
| `0x100042de` | sdStream_flush | H |  |
| `0x10004310` | sdStream_write | H | write-back cache |
| `0x100043bc` | sdStream_read | H | vtable slot 0 |
| `0x1000446c` | sdStream_open | H | (stream, buf or 0, log2 sectors, start sector); buf 0 = shared pool sector |
| `0x10004510` | sdStream_close | H |  |
| `0x1000504c` | sdmmc_readSectors | H | (buf, sector, count) card mutex + bounds (FINDINGS) |
| `0x10005194` | sdmmc_writeSectors | H | (buf, sector, count) |
| `0x2809b738` | irStore_getFs | H | returns 0x281931c0 |
| `0x2809b740` | irStore_numSlots | H | returns 0x80 |
| `0x2809b744` | irStore_getTable | H | returns 0x2818f8c0 |
| `0x2809b74c` | irStore_headerSize | H | returns 0x200 |
| `0x2809b790` | irStore_updateRamRecord | H | copy record + MD5 string + file size into the RAM table after import |
| `0x2809b824` | irStore_clearAll | H | 0xf1 to both DSPs for 128 slots, rjfs_format, format IR marketplace, clear table |
| `0x2809b8dc` | irStore_isOccupied | H | rjfs_fileSize > 0 |
| `0x2809b918` | irStore_samplesForFormat | H | table 0x2809c2c0 {0x200,0x400,0x800} |
| `0x2809b92c` | irStore_getNamePtr | H | 0x2818f8c8 + slot*0x70 |
| `0x2809b958` | irStore_copyRecord | H | copies the 0x6c-byte RAM record |
| `0x2809b98c` | irStore_rename | H | open mode 2, rewrite record with new name, post UI event 0x801 |
| `0x2809ba84` | irStore_getMd5Str | H | 1-based slot; table+0x49 |
| `0x2809baa0` | irStore_findByMd5 | H | returns 1-based slot or -1 |
| `0x2809bb74` | irStore_delete | H | delete in user + marketplace store, clear RAM record, 0xf1 to DSPs |
| `0x2809bc5c` | irStore_loadSamples | H | open mode 0, seek 0x200, read, word-sum check (mismatch logged, returns 0) |
| `0x2809bdb0` | irStore_loadRecord | H | reads the 0x6c-byte record |
| `0x2809be54` | irStore_sendToDsp | H | block 0x2819323c {n+3, slot, samples, count}, cmd 0xf0 to DSP 0 and 1; slot < 128 |
| `0x2809bf18` | irStore_write | H | checks word sum, writes samples at 0x200 and record at 0, MD5 at +0x49, then sends to DSP |
| `0x2809c0d0` | irStore_bootLoadAll | H | for 128 slots: loadRecord, loadSamples, irStore_write (rewrites every IR at each boot) |
| `0x2809c1a8` | irStore_init | H | rjfs_init(0x281931c0, 0x281930c0, 0x100, 0x1da80, 0x1202, 0x24), register "IR", boot load |
| `0x2809c250` | irStore_factoryRestore | H | clearAll, restore from entry 10 (sector 0x11f5c9), boot load |
| `0x280b2f94` | favorites_init | H | 1 file @0x2a367c, 128 KB cache |
| `0x280ea374` | storeRegistry_register | H | (fs, name), 10 entries at 0x281c500c |
| `0x280eaea4` | store_restoreFromMsgpack | H | (fs, stream): array of nfiles str blobs / nil |
| `0x280eb118` | store_restoreOneFile | H | (fs, index, stream) |
| `0x280ee19c` | lib_registerCommand | H | table 0x281c927c, 0x14 B per command, index < 0x7c |
| `0x280eea2c` | lib_cmdIrImport | H | librarian cmd 9, chunked; buffer 0x281cf23c, record 0x281d26ac |
| `0x280eebc0` | lib_cmdIrRename | H | librarian cmd 10 |
| `0x280eece4` | lib_cmdIrDelete | H | librarian cmd 15 |
| `0x280fa758` | globals_resetKeepFile3 | H | deletes Globals files 0-2 and 4-7 |
| `0x280fe228` | preset_remapIrListByMd5 | H | section 10 array -> core+0xc08 slot table |
| `0x28104274` | veneer_presetMgmt_init | H | b.w 0x28106000; called from app_init2 at 0x280934cc |
| `0x28104d64` | rawPresets_factoryRestore | H | from entry 14 @0x1a134e |
| `0x28104dd4` | setlistsGlobals_factoryRestore | H | setlists from 0x12086d, Globals file 3 from 0x1207cc |
| `0x28105134` | setlists_initStore | H | Setlists @0x1ed24, Factory Setlists @0x12086d |
| `0x2810522c` | presets_initStores | H | Presets @0x1edc6, Raw Presets @0x9f1c8, Factory Presets @0x12090d |
| `0x281053bc` | presetMgmt_bootResetHandler | H | acts on reset word 0x282c574c |
| `0x28105968` | setlists_getFs | H | 0x281ed3b0 |
| `0x28105970` | presets_getFs | H | 0x281ee554 |
| `0x28105978` | rawPresets_getFs | H | 0x281ee5d0 |
| `0x28106000` | presetMgmt_init | H | Globals fs, preset stores, setlists, boot reset handler |
| `0x281074a0` | irMarket_init | H | index fs 0x281faa50 @0x2217ea, data fs 0x281f9870 @0x2a2474 |
| `0x28107694` | irMarket_formatAll | H |  |
| `0x28107708` | irMarket_getDataFs | H | returns 0x281f9870 (inits on first use) |
| `0x28107800` | presetMarket_init | H | index @0x22186c, data @0x222073 |
| `0x281078e4` | presetMarket_formatIndex | H |  |
| `0x2810850c` | md5_hex | H | (data, len, raw16 out or 0, hex33 out) |
| `0x28111ac4` | rjfs_calcGeometry | H | nfiles = total/spf; end = base+total |
| `0x28111b1c` | rjfs_invalidateCopyHeader | H | seek copy*0xc, write 12 bytes of uninitialised stack (first write on a writer) |
| `0x28111b60` | rjfs_writeCopyHeader | H | crc32 over {len,seq} (8 B) -> +0x38; write 12 B at copy*0xc; commit point |
| `0x28111be8` | rjfs_acquireWriterSlot | H | max 5 open writers per fs (error 0xffffff2a) |
| `0x28111cd0` | rjfs_releaseWriterSlot | H |  |
| `0x28111ce4` | rjfs_copyNewestIntoWriter | H | mode 2 (modify): copies newest copy via static reader 0x282c5630 / buffer 0x282c5430 |
| `0x28111dac` | rjfs_openSlotCheckHeaders | H | reads both records, CRC check, repairs the bad copy; repair source opened at fs->base (file 0): possible bug |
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
| `0x281128b8` | rjfs_fileSize | H | (fs, index) newest length; 0 = empty |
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
| `0x28114acc` | resetMode_message | H | status string for the reset value |
| `0x281567b0` | veneer_dspMgr_sendCmd | H |  |
| `0x28156ba8` | veneer_sdStream_close | H |  |
| `0x28156c68` | veneer_sdStream_open | H |  |
