# Storage (eMMC map, stores, IR files, resets)

This note covers how the Floor's main program keeps user data on the eMMC: Entry 0 of firmware 3.80.0. Sectors
are 512 bytes, and sector numbers are absolute. Code is Thumb, so code addresses here are even; add 1 to call one.
RAM addresses are given as they are. FINDINGS.md already has the partition table, the "not in the table" ranges,
the scan for zeros (2026-11-14) and the FOCUS11 data loss (2026-11-15). This note places every user store on that
map and corrects one range FINDINGS lists as unused.

## Key facts

- **The store mechanism (`rJFS` in the firmware's file names).** [verified offline] A store is a contiguous run of
  sectors cut into N equal slots of S sectors, one slot per file. Files have no names and no directory, only an
  index 0..N-1. A slot starts with two 12-byte header records `{u32 length, u32 sequence, u32 CRC-32 of length and
  sequence}`, followed by copy 0 and copy 1 of the file, each up to M = (S x 512 - 24) / 2 bytes. A read takes the
  copy with the higher sequence (copy 0 on a tie). A write goes to the older copy, and closing the writer commits
  it by writing that copy's header with sequence + 1. An aborted write leaves the other copy valid.
- **No data checksum; blank is empty.** [verified offline] The CRC covers only the header record; users add their
  own checks (the IR store: a word sum and an MD5). A slot of all zeros reads as an empty file, so a zeroed range
  is a valid empty store and needs no format step. Capacity is fixed at set-up; a free file has length 0.
- **Calls.** [verified offline] Set-up (no disk access): `0x2811268c(fs, locks, lock bytes >= 2N, base, total,
  S)`, or `0x281125ec` with a cache buffer of your own. Open `0x28112020` (stock callers use the veneer
  `0x281121e8`): mode 0 read, 1 write (truncate), 2 modify (copies the newest data into the older copy first).
  Read `0x28112338`, write `0x28112498` (clamps at M), seek `0x281123ec`, close/commit `0x28112290`, abort
  `0x28112568`, size `0x281128b8`, delete `0x281127fc`, format `0x2811271c`. A store object is 0x7C bytes and a
  handle 0x58; at most 5 writers can be open per store. Open keeps the header records in static RAM.
  [inferred] So run all store calls in one task: the task the stock store users run in, never an ISR.
- **eMMC map of every store.** [verified offline] Every store set-up call in the firmware was resolved. "Bytes per
  copy" is M, the largest file:

  | Store | Base sector | Sectors | Sectors/file | Files | Bytes per copy |
  |---|---|---|---|---|---|
  | User IRs | 0x1da80 | 0x1202 | 0x24 | 128 | 9204 |
  | Globals | 0x1ec82 | 0xa0 | 0x14 | 8 | 5108 |
  | Setlists | 0x1ed24 | 0xa0 | 0x14 | 8 | 5108 |
  | Presets | 0x1edc6 | 0x80400 | 0x200 | 1026 | 131060 |
  | Raw Presets | 0x9f1c8 | 0x80400 | 0x200 | 1026 | 131060 |
  | Model list A | 0x1a0d0d | 0x640 | 0x640 | 1 | 409588 |
  | appGlobalParams | 0x22174a | 0xa0 | 0x28 | 4 | 10228 |
  | IR Marketplace index | 0x2217ea | 0x80 | 1 | 128 | 244 |
  | Preset Marketplace index | 0x22186c | 0x406 | 1 | 1030 | 244 |
  | Preset Marketplace data | 0x222073 | 0x80400 | 0x200 | 1026 | 131060 |
  | IR Marketplace data | 0x2a2474 | 0x1202 | 0x24 | 128 | 9204 |
  | Demo mode flag | 0x2a3677 | 4 | 4 | 1 | 1012 |
  | Favorites | 0x2a367c | 0x100 | 0x100 | 1 | 65524 |
  | Model list B | 0x2a377e | 0x488 | 0x488 | 1 | 296948 |

  Factory images, all firmware partitions the size of their store [verified offline]: entry 10 IRs (0x11f5c9),
  11 Presets (0x12090d), 12 Setlists (0x12086d), 13 Globals (0x1207cc), 14 Raw Presets (0x1a134e).
- **Correction to FINDINGS 2026-11-14.** [verified offline] 0x22174e..0x2a3c07 (about 260 MiB) is **not** unused:
  it holds appGlobalParams, both Marketplace stores, the demo flag, Favorites and model list B, back to back up to
  partition 15's header. 0x1d03e..0x9f1c6 is user data too.
- **The unused range: 0x3b7607..0x3fffff (about 145 MiB).** [verified offline] It lies between the end of
  partition 15 and the repo's picture store at 0x400000, and no stock store set-up or stream open refers to it.
  [verified on a unit] It read as zeros (FINDINGS 2026-11-14). Caveats:
  - [verified on a unit] The installer does not check entry sizes (FOCUS11), so the partition guard must keep
    entry 15 (ends 0x3b7607) inside its partition.
  - [inferred] An official update with a new layout could take the range over. Read-scan it before the first
    write, and stay clear of 0x400000 and up (the repo's pictures, icons and backgrounds).
  - [verified offline] The only other range no stock code refers to, 0x1927c..0x1cfbc, was partly written by
    FOCUS13. Do not use it.
- **IR file format (one file per slot, index = slot 0..127).** [verified offline] At 0: a 0x6C-byte record
  `{u8 channels (1..2) @+0, u8 length class (0/1/2 = 512/1024/2048 samples) @+1, u32 sum of the sample words @+4,
  char name[64] @+8, char md5_hex[33] @+0x49}`. The firmware recomputes the MD5 of the sample bytes on every write.
  At 0x200: the samples, as 32-bit words that the M4 does not interpret. File length = 0x200 + 4 x samples x
  channels; a 2048-word NAM capture takes 8704 bytes of the 9204 available. RAM keeps a copy of the records at
  `0x2818f8c0` (128 entries of 0x70 bytes: the record, then the file size at `+0x6C`, 0 = empty). The screen
  reads names only from this table. Slot i starts at sector 0x1da80 + 0x24 x i. [inferred] FOCUS11 wrote up to
  about 0x1eb0f (slot index 117), which fits the loss of slots 1-119 and the survival of 120 and up.
- **Every boot rewrites every occupied IR file.** [verified offline] The boot load (`0x2809c0d0`) writes each used
  slot back through the normal store write (other copy, sequence + 1, new MD5), which also sends it to both DSPs.
  [inferred] So a power cut during boot can hit any IR or NAM file.
- **Marketplace IRs.** [verified offline] A second 128-slot store with the same geometry backs purchased IRs. A
  one-sector index entry per slot decides which store a slot number uses, so it adds no slots. Exporting such a
  slot is refused. Presets have the same arrangement.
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
- **Boot reset modes.** [verified offline] A reset-mode word (`0x282c574c`) is handled in preset start-up
  (`0x281053bc`); the Globals reset runs earlier, in app start-up. Bits:
  - 8: Globals reset. Deletes Globals files 0-2 and 4-7 and keeps file 3.
  - 9: restores Setlists and Globals file 3 from the factory images.
  - 10: restores Presets and Raw Presets from the factory images; clears the preset marketplace index.
  - 11: clears all 128 IR slots (and the DSPs' copies), restores the IR store from its factory image and reloads
    it; clears the IR marketplace.
  - 12: deletes all raw presets (they are rebuilt).
  - 13: clears Globals file 3, Setlists, all presets and raw presets, the marketplace stores and all 128 IRs.
    Favorites and the model lists are rebuilt.
  - 18: rebuilds Favorites and the model lists.

  The values seen combine these bits (0xc0f00, 0xe00 and others). **Any reset that restores IRs wipes all 128
  slots, NAM captures included.** No reset touches sectors outside the stores above. The footswitch globals reset
  at power-on and an install both give 0x100 (bit 8). [verified on a unit] An install resets Global Settings.
- **Globals files.** [verified offline] 8 files at 0x1ec82. Two store objects (`0x281db6bc` and `0x281e8f60`) are
  set up over the same sectors with separate lock arrays. [inferred] So their file locks do not protect each other.
  [verified offline] File 1 holds the Global Settings values: loading it writes each entry's type and value by
  index, with no range check. File 3 survives a Globals reset and is restored from factory entry 13 with the
  setlists. [verified on a unit] The repo's settings framework (PR #38) carries its settings across an install and
  a power cycle on top of this.
- **Possible repair bug.** [verified offline] At open, if one header record is bad, the store repairs that copy
  from the good one, but it reads the data from the slot of **file 0**, not from the damaged file's own slot.
  [inferred] A file other than 0 repaired after an interrupted write could get file 0's data under a valid header.
  In the IR store, the sum check would make boot skip such a file. Not tested.
- **Adding a store.** [inferred] In the unused range it needs only the set-up call. Load it at boot after the
  reset handler (near `bl app_init2` at `0x28114362`): a factory IR restore runs late and clears all DSP IR slots.

## Open questions

- What else sets the reset-mode word (other boot key combinations), and what bits 14 and 19 do.
- What Globals file 3, the other Globals files and the appGlobalParams store hold; which model list store is which.
- What the two extra preset files (1024 and 1025) are for.
- Whether anything stops a 2-channel, 2048-sample IR: the import accepts it, but it would overrun the 8 KB DSP send
  buffer (`0x2819324c`).
- Whether an eMMC sector write is atomic on power loss (a slot's first sector holds both headers and copy 0's start).
- Which tasks call the store code in stock firmware (to pick a safe context for patch code).
- The repair bug above. A test on a scratch store in the unused range (write file 3, cut before close, reopen)
  would confirm it without touching user data.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence list for this part is [addresses/storage.md](addresses/storage.md).

| Address | Name | | What |
|---|---|---|---|
| `0x2809c0d0` | irStore_bootLoadAll | H | for 128 slots: loadRecord, loadSamples, irStore_write (rewrites every IR at each boot) |
| `0x281053bc` | presetMgmt_bootResetHandler | H | acts on reset word 0x282c574c |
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
| `0x281128b8` | rjfs_fileSize | H | (fs, index) newest length; 0 = empty |
