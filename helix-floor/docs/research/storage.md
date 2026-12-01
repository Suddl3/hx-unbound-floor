# Storage (eMMC map, stores, IR files, resets)

This note covers how the Floor's main program keeps user data on the eMMC: Entry 0 of firmware 3.80.0. Sectors
are 512 bytes, and sector numbers are absolute. Code is Thumb, so code addresses here are even; add 1 to call one.
RAM addresses are given as they are. FINDINGS.md already has the partition table, the "not in the table" ranges,
the scan for zeros (2026-11-14) and the FOCUS11 data loss (2026-11-15). This note places every user store on that
map, corrects one range FINDINGS lists as unused, says what each store holds, and describes a power-cut fault in
the store's repair path (shown in emulation, 2026-12-01).

## Key facts

- **The store mechanism (`rJFS` in the firmware's file names).** [verified offline] A store is a contiguous run of
  sectors cut into N equal slots of S sectors, one slot per file. Files have no names and no directory, only an
  index 0..N-1. A slot starts with two 12-byte header records `{u32 length, u32 sequence, u32 CRC-32 of length and
  sequence}`, followed by copy 0 and copy 1 of the file, each up to M = (S x 512 - 24) / 2 bytes. A read takes the
  copy with the higher sequence (copy 0 on a tie). A write goes to the older copy, and closing the writer commits
  it by writing that copy's header with sequence + 1. An aborted write leaves the other copy valid. [verified
  offline, emulated] A write first overwrites the target copy's header with an invalid record (the slot's first
  sector, which holds both headers and the start of copy 0), then writes the data, then the first sector again
  with the new header.
- **No data checksum; blank is empty.** [verified offline] The CRC covers only the header record; users add their
  own checks (the IR store: a word sum and an MD5). A slot of all zeros reads as an empty file, so a zeroed range
  is a valid empty store and needs no format step. Capacity is fixed at set-up; a free file has length 0.
- **Calls.** [verified offline] Set-up (no disk access): `0x2811268c(fs, locks, lock bytes >= 2N, base, total,
  S)`, or `0x281125ec` with a cache buffer of your own. Open `0x28112020` (stock callers use the veneer
  `0x281121e8`): mode 0 read, 1 write (truncate), 2 modify (copies the newest data into the older copy first).
  Read `0x28112338`, write `0x28112498` (clamps at M), seek `0x281123ec`, close/commit `0x28112290`, abort
  `0x28112568`, size `0x281128b8`, tag (the newest header's CRC) `0x28112918`, delete `0x281127fc`, format
  `0x2811271c`. Open checks both headers (`0x28111dac`) and repairs a bad one (see below). A store object is 0x7C
  bytes and a handle 0x58; at most 5 writers can be open per store. Open keeps the header records in static RAM.
  [verified offline, emulated] Size and tag also run the header check and repair, so a size query can write.
- **Calling context for patch code.** [verified offline] The store code has no lock of its own and keeps open
  state in static RAM. The stock callers are the boot, the USB editor and librarian handlers, and UI handlers,
  each holding only its own store's mutex around the store calls. [inferred] So patch code should run in a task,
  never an ISR, and hold the owning store's mutex from open to close. The safe choice is the editor session task,
  holding the IR mutex `0x2818f8b8` when touching IR slots.
- **eMMC map of every store.** [verified offline] Every store set-up call in the firmware was resolved. "Bytes per
  copy" is M, the largest file:

  | Store | Base sector | Sectors | Sectors/file | Files | Bytes per copy |
  |---|---|---|---|---|---|
  | User IRs | 0x1da80 | 0x1202 | 0x24 | 128 | 9204 |
  | Globals | 0x1ec82 | 0xa0 | 0x14 | 8 | 5108 |
  | Setlists | 0x1ed24 | 0xa0 | 0x14 | 8 | 5108 |
  | Presets | 0x1edc6 | 0x80400 | 0x200 | 1026 | 131060 |
  | Raw Presets | 0x9f1c8 | 0x80400 | 0x200 | 1026 | 131060 |
  | User model defaults A | 0x1a0d0d | 0x640 | 0x640 | 1 | 409588 |
  | appGlobalParams | 0x22174a | 0xa0 | 0x28 | 4 | 10228 |
  | IR Marketplace index | 0x2217ea | 0x80 | 1 | 128 | 244 |
  | Preset Marketplace index | 0x22186c | 0x406 | 1 | 1030 | 244 |
  | Preset Marketplace data | 0x222073 | 0x80400 | 0x200 | 1026 | 131060 |
  | IR Marketplace data | 0x2a2474 | 0x1202 | 0x24 | 128 | 9204 |
  | Boot request (pending reset) | 0x2a3677 | 4 | 4 | 1 | 1012 |
  | Favorites | 0x2a367c | 0x100 | 0x100 | 1 | 65524 |
  | User model defaults B | 0x2a377e | 0x488 | 0x488 | 1 | 296948 |

  Factory images, all firmware partitions the size of their store [verified offline]: entry 10 IRs (0x11f5c9),
  11 Presets (0x12090d), 12 Setlists (0x12086d), 13 Globals (0x1207cc), 14 Raw Presets (0x1a134e).
- **Correction to FINDINGS 2026-11-14.** [verified offline] 0x22174e..0x2a3c07 (about 260 MiB) is **not** unused:
  it holds appGlobalParams, both Marketplace stores, the boot request, Favorites and model defaults B, back to back
  up to partition 15's header. 0x1d03e..0x9f1c6 is user data too.
- **The unused range: 0x3b7607..0x3fffff (about 145 MiB).** [verified offline] It lies between the end of
  partition 15 and the repo's picture store at 0x400000, and no stock store set-up or stream open refers to it.
  [verified on a unit] It read as zeros (FINDINGS 2026-11-14). Caveats:
  - [verified on a unit] The installer does not check entry sizes (FOCUS11), so the partition guard must keep
    entry 15 (ends 0x3b7607) inside its partition.
  - [inferred] An official update with a new layout could take the range over. Read-scan it before the first
    write, and stay clear of 0x400000 and up (the repo's pictures, icons and backgrounds).
  - [verified offline] The only other range no stock code refers to, 0x1927c..0x1cfbc, was partly written by
    FOCUS13. Do not use it.
- **Store registry and backup.** [verified offline] Stores register by name in a 10-entry registry (`0x281c500c`).
  [verified on a unit] The registry holds 0 Globals, 1 IR, 2 Presets, 3 Raw Presets, 4 Factory Presets,
  5 Setlists, 6 Factory Setlists (7-9 empty); the file counts read back as 8, 128, 1026, 1026 and 8, and stores 4
  and 6 are refused with -46. Globals file 3 read back as the eight setlist names. [verified offline] The librarian's backup commands work on it: 0x69 lists the store names,
  0x6a streams every file of a store, 0x6b one file, 0x6c gives a store's name and file count. Only stores 0-3 and
  5 (the user stores) are allowed. USB service 1 (`usbFileManager.c`, `0x280eac14`) is a byte-command file manager
  over the same registry: list stores, open, read or write in chunks, close, sizes and geometry.

## What the stores hold

- **IR file format (one file per slot, index = slot 0..127).** [verified offline] At 0: a 0x6C-byte record
  `{u8 channels (1..2) @+0, u8 length class (0/1/2 = 512/1024/2048 samples) @+1, u32 sum of the sample words @+4,
  char name[64] @+8, char md5_hex[33] @+0x49}`. [verified offline, emulated] The firmware recomputes the MD5 of the
  sample bytes on every write, and a write with a wrong sum is refused with nothing written. At 0x200: the samples,
  as 32-bit words that the M4 does not interpret. File length = 0x200 + 4 x samples x channels; a 2048-word NAM
  capture takes 8704 bytes of the 9204 available. RAM keeps a copy of the records at `0x2818f8c0` (128 entries of
  0x70 bytes: the record, then the file size at `+0x6C`, 0 = empty). The screen reads names only from this table.
  Slot i starts at sector 0x1da80 + 0x24 x i. [inferred] FOCUS11 wrote up to about 0x1eb0f (slot index 117), which
  fits the loss of slots 1-119 and the survival of 120 and up. [verified offline] The librarian's import
  (`0x280f12fc`) takes a count of 1 or 2 and a format of 1/2/3; for a NAM capture use count 1, format 3.
- **Every boot rewrites every occupied IR file.** [verified offline, emulated] The boot load (`ir_init`
  `0x2809c1a8`, loop `0x2809c0d0`) writes each used slot back through the normal store write (`0x2809bf18`: other
  copy, sequence + 1, new MD5) and sends it to both DSPs. So each boot alternates the copy every IR is written to.
- **Marketplace IRs.** [verified offline] A second 128-slot store with the same geometry backs purchased IRs. A
  12-byte index file per slot `{u32 @+0 (key 0x7d), u32 @+4 (key 0x7c), u16 flag @+8 (key 0x7b)}` decides which
  store a slot number uses, so it adds no slots. Most IR functions test the flag (`0x2810759c`); the slot-used test
  `0x2809b8dc` uses the +4 field instead. Exporting such a slot is refused. Presets have the same arrangement.
- **How presets find IRs.** [verified offline] The preset file index is setlist x 128 + preset; a preset file is
  msgpack that starts with the short tag `l6-helix`. An IR block stores a 1-based slot number and the MD5 of the
  IR's samples (dual-IR blocks store two of each). On load, if that slot's MD5 differs, all slots are searched for
  the MD5 and the block is pointed at the slot that has it; if none has it, the stored slot is kept. A
  preset-level MD5 list (a numbered section of the file) is remapped the same way. Stored presets are never
  rewritten; after an import or a delete, only the current preset is remapped. So a moved IR is followed, and a
  deleted one leaves the block on an empty slot.
  - [verified on a unit] A NAM block selects its capture with its first parameter, a slot from 1 to 128 stepped by
    knob 1. The IR/NAM filter (PR #37) relies on this.
  - [inferred] No MD5 is saved for non-IR blocks, so NAM presets follow the slot number only, and moving a capture
    breaks them.
- **Globals files.** [verified offline] 8 files at 0x1ec82 (set-up `0x280fa034`). Files 0, 1, 2, 4 and 5 are
  msgpack: a one-entry map from a set number to a list of `{id: value}` entries, read by `0x280fa8e8` and written
  by `0x280fa4cc`. File 3 is written separately, as a name list:
  - file 0: ids 0xbe..0xcb (14 entries);
  - file 1: the Global Settings values, ids 0..0x88;
  - file 2: ids 0x96..0xa4 (15 entries);
  - file 3: the names of the 8 setlists (8 x 16 bytes, rewritten by the setlist rename `0x28105538`). This is why
    it survives a Globals reset and is restored from factory entry 13 together with the setlists. Editor command
    0x00 streams it.
  - file 4: 11 model-list records;
  - file 5: ids 0xfa..0x17d (132 entries);
  - files 6 and 7: nothing writes them.

  Two store objects (`0x281db6bc` and `0x281e8f60`) are set up over the same sectors with separate lock arrays.
  [inferred] So their file locks do not protect each other. [verified on a unit] The repo's settings framework
  (PR #38) carries its settings across an install and a power cycle on top of file 1.
- **appGlobalParams.** [verified offline] A binary backup of the Globals settings, set up by `0x280fb364` (store
  object `0x281db738`). File 0 copies Global Settings (`0x280fb38c`), file 1 the 0x96.. set (`0x280fb47c`), each as
  a count, a table of `{u16 id, u32 offset}` entries and fixed-size records (0x28 and 0x2c bytes). It is read
  (`0x280fb568`) only when the msgpack read of the Globals file fails. [inferred] A deferred save (`0x2814f14c`)
  writes each changed Globals file and mirrors file 1 and the 0x96.. set into this store; its task was not traced.
- **User model defaults (both "model list" stores).** [verified offline] Both stores hold user model defaults,
  0x122-byte block records, set up by `0x28126dd4`: A (0x1a0d0d) has one record per model id (0x341 models); B
  (0x2a377e) has records for two-model blocks, indexed through a table at `0x283c6ae8`. They are rebuilt when empty
  and on reset bits 13 or 18. Editor commands 0x6d / 0x6e / 0x6f read, write and reset one model's record.
- **Favorites.** [verified offline] One file of up to 128 records of 0x150 bytes, rebuilt empty by `0x280b2e8c`.
- **Boot request (pending reset).** [verified offline] The 1-file store at 0x2a3677 (`demoMode.c` in the file
  names, but not a demo mode). At boot `0x28110aac` reads it; if set, the reset word becomes its value << 8 and the
  file is deleted (`0x28110c1c`). It is written (`0x28110b60`) by editor command 0x79 (any value), by the restart
  command 0x57, and by `0x28114dac` with value 1 (the value an install leaves).

## Boot resets

- **The reset word.** [verified offline] The reset word `0x282c574c` is built in the boot at `0x28115688` and
  acted on in preset start-up (`0x281053bc`); the Globals reset runs earlier, in app start-up. It is built from
  footswitches held at power-on (switch bits read with `0x2808c034`):

  | Switch bits held | Reset word | Bits |
  |---|---|---|
  | 0x24 + 0x25 | 0x100 | 8 |
  | 0x26 + 0x27 | 0x600 | 9, 10 |
  | 0x27 + 0x28 | 0xe00 | 9, 10, 11 |
  | 0x28 + 0x29 | 0xc0f00 | 8-11, 18, 19 |
  | 0x24 + 0x2b | 0x2000 | 13 |

  An empty Globals file 3 adds 0xf00. A pending boot request (above) overrides the switches. The footswitch
  globals reset and an install both give 0x100. [verified on a unit] An install resets Global Settings.
- **What each bit does.** [verified offline]
  - 8: Globals reset. Deletes Globals files 0-2 and 4-7 and keeps file 3 (the setlist names).
  - 9: restores Setlists and Globals file 3 from the factory images.
  - 10: restores Presets and Raw Presets from the factory images; clears the preset marketplace index.
  - 11: clears all 128 IR slots (and the DSPs' copies), restores the IR store from its factory image and reloads
    it; clears the IR marketplace.
  - 12: deletes all raw presets (they are rebuilt).
  - 13: clears Globals file 3, Setlists, all presets and raw presets, the marketplace stores and all 128 IRs.
    Favorites and the user model defaults are rebuilt.
  - 14: "Measuring Preset load times" (0x4000). Reachable only through a boot request of 0x40; its test
    (`0x28114a80`) runs once at the end of the reset handler and the result is unused, so in 3.80 it only shows
    the boot message.
  - 16: clears the current preset (`0x28114a90`, used by app start-up).
  - 18: rebuilds the user model defaults (both stores) only (`0x28114aac`).
  - 19: rebuilds Favorites (`0x28114abc`).

  **Any reset that restores IRs wipes all 128 slots, NAM captures included.** No reset touches sectors outside
  the stores above.
- **Adding a store.** [inferred] In the unused range it needs only the set-up call. Load it at boot after the
  reset handler (near `bl app_init2` at `0x28114362`): a factory IR restore runs late and clears all DSP IR slots.

## The power-cut fault in the repair path

[verified offline, emulated] When open finds one bad header and one good one, the header check `0x28111dac`
repairs the bad copy: it copies the good header over it, then copies the good copy's data (the file's length in
bytes) into the bad copy. The data is read from the wrong place: from the sector base of the store's **file 0**,
not from the damaged file's own slot. A write that is cut leaves exactly this state (the target header has already
been invalidated), so the next open "repairs" the file with file 0's data.

```mermaid
flowchart TD
    W1["Write starts: the older copy's header is invalidated"] --> W2["Data sectors of that copy written"]
    W2 --> W3["Close: header written with sequence + 1 (commit)"]
    W1 -. "power cut" .-> R1["Next open: one header bad, one good"]
    W2 -. "power cut" .-> R1
    R1 --> R2["Repair copies the good header over the bad one"]
    R2 --> R3["Stock: data copied from file 0's slot, not this file's slot"]
    R3 --> R4["Sequences equal, copy 0 wins the tie: wrong data if copy 0 was being written"]
```

- **On the store alone.** [verified offline, emulated] With a power cut after each sector write of a rewrite of
  file 3 into copy 0 (7 sector writes), every cut except before the first and after the last left file 3 reading
  file 0's data, under file 3's length and sequence. A rewrite into copy 1 read back correctly at every cut,
  because copy 0 (the file's own good data) wins the tie. The same scan on file 0 itself always read correctly.
  So any file other than file 0, in any store, is exposed while a write into its copy 0 is in progress.
- **In the IR store.** [verified offline, emulated] The real IR store code and boot loop were emulated with four
  NAM-sized IRs, with a power cut while the boot rewrote slot 3 (1-based) into copy 0. On the next boot the repair
  filled slot 3 with IR 1's data: it came up as "User IR 1" with IR 1's MD5 and samples, was sent to both DSPs and
  was written back as a new version, so both copies then held IR 1 and IR 3 was gone. Because the boot rewrites every
  occupied slot and alternates copies, a cut during any boot can replace any slot except slot 1 with a copy of IR 1.
- **Why the checks don't catch it.** [verified offline] The header CRC covers only the header, and the repaired
  header is a valid copy of the file's own good header. The data is IR 1's complete file, with its own matching
  sum and MD5, whenever IR 1 has the same length as the damaged file; every 2048-sample NAM capture is 8704
  bytes, so for NAM captures it always does. The boot's sum check passes and the MD5 is recomputed from the
  copied samples. [inferred] A preset that used the lost IR keeps pointing at that slot (its stored MD5 is found
  nowhere) and plays IR 1; NAM blocks follow the slot number only, so they play IR 1 too.
- **The fix (2 bytes).** [verified offline, emulated] At `0x28111eb0`, inside the header check, the instruction
  that loads the repair's source sector reads the store object's base sector (the store at +8, which is file 0's
  slot). Changing it to read the start sector held in the damaged file's handle (the handle at +4, which is that
  file's own slot) makes the repair read from the right slot. Same instruction size, two bytes changed. With it,
  every cut point in both scans (rewrites into copy 0 and into copy 1) read back a committed version of the file.
  **This was shown in emulation only and has not been tested on a unit.**
- **A smaller case.** [verified offline, emulated] The invalidated header is whatever 12 bytes the writer has on
  its stack. If they read as `{length 0, a sequence not below the good one, CRC 0}`, the check sees a valid empty
  record, no repair runs and the file reads as empty. Whether the stack ever holds such bytes is not known.

## Open questions

- What the two extra preset files (1024 and 1025) are for. No stock code computes these indices, and both read back
  empty on one unit [verified on a unit]; a unit with a long history might show otherwise.
- Which physical switch each switch bit 0x20..0x2b is, and what reset bit 17 does: a static read of the key scan,
  or a power-on test.
- What the Globals sets 0x96.., 0xbe.. and 0xfa.. hold: an HX Edit USB capture while changing settings.
- Whether an eMMC sector write is atomic on power loss (a slot's first sector holds both headers and copy 0's
  start). The emulation cut only between whole sectors.
- The repair fix on real hardware: a scratch store in the unused range (write file 3 into copy 0, cut the power
  before close, reopen) would show the stock fault and then the fix, without touching user data.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x2808c034` | switch_isHeld | M | bit n (< 64) of a 64-bit switch bitmap; used for the boot key combos; which physical switch is bit n not traced |
| `0x2809b8dc` | ir_slotUsed | H | (slot0) -> file present |
| `0x2809bf18` | irStore_write | H | emulated import: copy 1 first (seq 1), MD5 correct; wrong checksum -> raise -3, nothing written, returns 0 |
| `0x2809c0d0` | ir_loadAll | H | boot: fills RAM table 0x2818f8c0 (128 x 0x70) |
| `0x2809c1a8` | ir_init | H | emulated on a fake eMMC: rjfs_init + boot loop; every occupied IR file is rewritten each boot (seq +1, other copy) and sent to both DSPs |
| `0x280b2e8c` | favorites_rebuild | H | opens Favorites file 0 mode 1 and writes 128 empty 0x150-byte records (+0x2c = 8, ff ff ff ff) |
| `0x280eac14` | svc1_usbFileManager | H | service 1 (usbFileManager.c): byte commands over the store registry: 0x20/0x40/0x05/0x90 mode, 0 size, 1 open (store byte 5, file byte 1), 2 list stores, 3 read/write ... |
| `0x280f12fc` | lib_validateIrImport | H | cmd 9 first-chunk validator: <= 12 keys; 0x70 slot < 128; 0x6d name (str, cut at 0x40); 0x6e must be str16 (u16 total length); 0x71 checksum; 0x72 count must be 1 or 2 ... |
| `0x280fa034` | globals_init | H | rjfs_init(0x281db6bc, locks, 0x10, 0x1ec82, 0xa0, 0x14) + register "Globals" |
| `0x280fa4cc` | globals_writeFile | H | (file) msgpack writer: file 0 = set 1 (ids 0xbe..0xcb, 14), 1 = set 2 Global Settings (ids 0..0x88, g_settings_main), 2 = set 0 (ids 0x96..0xa4, 15), 4 = set 3 (11 ... |
| `0x280fa8e8` | globals_readFile | H | (file): opens Globals file n (fs 0x281db6bc, inits on demand), reads it whole, msgpack-parses a 1-entry map {set: \[{id: value}...\]} and applies it (0x280fa79c) |
| `0x280fb364` | globalParams_init | H | rjfs_init(0x281db738, locks, 0x10, 0x22174a, 0xa0, 0x28): 4 files |
| `0x280fb38c` | globalParams_writeFile0 | H | file 0 = u8 count (4 B), count x {u16 id, u32 offset} (8 B), records of 0x28 at 0x644; written with g_settings_main (0x89 records) |
| `0x280fb47c` | globalParams_writeFile1 | H | file 1 = same layout with 0x2c-byte records (the 0x96.. set) |
| `0x280fb568` | globalParams_readFile | H | (file): reads the index and applies each record via appGlobalParams_28150914(core, id \[+0x96 for file 1\], rec); used only as a fallback when the msgpack Globals read ... |
| `0x281053bc` | presetMgmt_bootResetHandler | H | acts on reset word 0x282c574c |
| `0x28105538` | setlist_rename | H | (setlist, name): changes the 16-char name (8 entries, table +0xb4, 8th at +0x1b0) and rewrites the name list (8 x 16 B) into Globals file 3 |
| `0x2810759c` | irMarket_isMarketSlot | H | u16 flag at +8 of the slot's 12-byte marketplace index file (key 0x7b), from an in-RAM bitmap once scanned (0x28102974) |
| `0x28110aac` | bootFlag_read | H | persistent boot request (demoMode.c, 1-file store 0x2a3677): read at boot -> reset word = value << 8, then deleted (0x28110c1c); set by editor cmd 79 (value) / cmd 0x57 ... |
| `0x28111dac` | rjfs_openSlotCheckHeaders | H | opens the slot stream, CRC-checks both 12-byte headers; one bad -> copies the good header over it and copies len bytes of data into the bad copy; BUG confirmed by ... |
| `0x28111eb0` | rjfs_repairSrcSector_bug | H | (see the note) |
| `0x28112020` | rjfs_open | H | (fs, index, mode 0 read/1 write/2 modify, handle, force); headers kept in statics 0x282c5684/0x282c5690 |
| `0x281121e8` | rjfs_open_veneer | H | calls 0x28112020; used by all stock callers |
| `0x28112290` | rjfs_close | H | writer: flush, seq+1, write header (commit) |
| `0x28112338` | rjfs_read | H | (h, buf, n) clamped to length |
| `0x281123ec` | rjfs_seek | H | (h, off, whence 0 = from data start / 1 = relative); raises a writer's length |
| `0x28112498` | rjfs_write | H | (h, buf, n) clamped to max copy size |
| `0x28112568` | rjfs_abort | H | close without commit |
| `0x281125ec` | rjfs_initBuffered | H | (fs, locks, locks_size, base, total, spf, cache_buf, cache_log2_sectors) |
| `0x2811268c` | rjfs_init | H | (fs, locks, locks_size, base, total, spf); locks_size >= 2*nfiles; max copy = (spf*512-24)/2 |
| `0x2811271c` | rjfs_format | H | rjfs_delete on every file |
| `0x281127fc` | rjfs_delete | H | open mode 1 with force + close -> committed length 0 |
| `0x281128b8` | rjfs_size | H | (fs, index) -> newest length, 0 = empty; runs the header check, so it also performs the (buggy) repair and can write; compares seq unmasked (open masks 0x0fffffff) |
| `0x28112918` | rjfs_fileTag | H | (fs, index) -> crc field of the newest header (masked seq compare); emulated: equals the newest header's crc; also runs the repair; callers 0x280ef534, 0x281048c4 |
| `0x28114a80` | resetMode_measureLoadTimes | H | bit 14 ("Measuring Preset load times...", reset value 0x4000): only caller is the tail of the boot reset handler (0x2810547e) with the result discarded; set only via the ... |
| `0x28114a90` | resetMode_clearCurrentPreset | H | bit 16 ("Clearing current Preset...", 0x10000); called by app_init2 0x280938ee |
| `0x28114aac` | resetMode_umds | H | bit 18: used only by the UMD store init (0x28126dd4) |
| `0x28114abc` | resetMode_favorites | H | bit 19: favorites_init rebuilds Favorites on it |
| `0x28115688` | bootReset_decide | H | (see the note) |
| `0x28126dd4` | modelListModel_init | M | user-default store init (storage area); not re-verified |
| `0x2814f14c` | globals_deferredSave | M | callback: for each dirty flag writes the Globals msgpack file (0x280fa730/38/40/48/50 = files 0,1,2,4,5) and mirrors files 1 / the 0x96 set into the appGlobalParams ... |
| `0x2818f8b8` | g_irMutex | H | IR table mutex |
| `0x2818f8c0` | g_irTable | H | 128 x 0x70: +0 ch,+1 lenClass,+4 checksum,+8 name\[64\],+0x49 id\[33\],+0x6c present |
