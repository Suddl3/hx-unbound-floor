# One capture, one number: ways to make room (#76 part 3)

Design note, read from the code and docs only. Nothing here was built or run on a Floor.

## What the store does today (`floor/nam_store.py`)

- Numbers 1..128 are files 1..128 of an rJFS volume at eMMC sector `0x3C0000`; file 0 is the descriptor. Each file is
  `SPF = 0x100` sectors = 131,072 B, split into two safety copies of `COPY_BYTES` = 65,524 B.
- One number holds **one** file with **one** kind in its header (Full, Lite, Pedal; for Lite also the layer byte 0 / 16 / 14).
  Sizes: Full 48,556 B (128 header + 48,428 payload), each Lite or Pedal file 8,320 B.
- `store_read_lite(idx, dst)` already hands back `kind | layer << 8` for the file at `idx`.
- The store ends at `END_SEC = 0x3C8100`. `FIRMWARE_MAP.md` lists the sectors from there up to the picture store at
  `0x400000` (the gap `0x3b7607..0x400000` is past every partition) as unused.

The map's "unused" rests on about 80 sampled points that read as zeros on one Floor (2026-11-14), not on a scan of the
range. So the room limit looks like the copy size, not the eMMC (the gap above the store is about 233,000 sectors, 114 MB),
On 2026-12-16 a read-only scan of 255 samples (64 sectors every 0x200 sectors, `0x3C8100` to `0x3E7D00`, one eighth of
the range, on a build without the NAM store) read all zeros: no data found. That is a sample, not proof every sector is free.

## Why the sums in the issue come out as they do

Full + two Lite = 48,556 + 2 x 8,320 = 65,196 (fits, 328 spare). Full + A2 Lite + Lite 16 + Lite 14 = 73,516 (7,992 over).
The three Lite payloads are each 2,048 float words of different weights, so tighter packing does not shrink them unless
the kernel reads a smaller format (not checked, and it would change the DSP code). Packing is the weakest of the three ways.

## Ways to do it

**A. Bigger files (`SPF` 0x100 -> 0x200).** Copy size 131,060 B: room for Full + four Lite versions. Every file moves
(file f starts at `BASE_SEC + f * SPF`), so existing stores need a migration, and a power cut during it is the risk.
Safer variant: a new store at a new base (for example `0x3D0000`, 66,048 sectors, ends `0x3E0200`), copy number by number,
clear the old one last (the way `CLEAR_OLD` treats the format 1 store today). Needs the address constants, the cache-window
assert, the descriptor format and the editor's reading of the geometry to change together.

**B. One file per variant, same file size (recommended).** Keep `SPF` and the file format. Give each number five
variant files: file `n` (as today), then `n + 128 * k` for k = 1..5 (Full, Lite, Lite 16, Lite 14, Pedal by a fixed order).
(Superseded: the settled layout, a region of its own, is in "Floor side of the settled contract" below.)
Files in use: 1 + 5 x 128 = 641, ending at sector `0x3C0000 + 641 x 0x100 = 0x3E8100`, still 24,000+ sectors below
`0x400000`. The "list" is the index arithmetic, so no new on-card structure and no new commit logic.
- Existing v0.10.0 stores keep working untouched: the files are where they were. Only the descriptor changes (NF 129 ->
  641), and a firmware that reads the old descriptor simply sees no variants. A build that does not know the new
  descriptor sees a foreign store and does not mount it, so a downgrade needs the descriptor put back (to check).
- A block of kind K on Model n reads file `n + 128 * variant(K)` first; if that is empty it may fall back to file n when
  file n's header has the same kind and layer (that is exactly what v0.10.0 users have).
- The editor sends one capture as up to five commits under one number; command `0x13` needs the variant (or the kind and
  layer) to choose the file, and LIST needs to report which variants exist per number. The capture pictures stay per number.
- Cost: more eMMC (80 MB of the gap) and more commits for a full set; each file is still a small power-cut-safe write.

**C. One file per number with an entry table inside.** Needs A's bigger file anyway, and a new in-file format with its own
CRC and partial-update rules. More code than B for the same result.

## What a block plays when its version is missing

Nothing. `fd_src` gives a DSP with one Lite type only that type's net, so the block is silent, and its title is the
empty-slot text. The limit, several Lite types on one DSP, is item 3 of the design below. A fallback from a Lite block to the
Full's number is not possible (different kernel).

## Floor side of the settled contract (2026-12-17)

Settled on #76 with Suddl3's HX Edit draft (Suddl3/hx-edit-unbound#81): B, with the version files in a region of their
own from `0x3C8100` to `0x3F0200` (641 files of `0x100` sectors: file 0 a descriptor of its own, then 128 numbers x 5
places, place k = 1..5 for A2 Lite, Lite 16, Lite 14, Pedal, Full), an amp id at header bytes `0x1C..0x1F`, refusal -69
for another amp's number, and new keys (request 15 amp, 16 places, 17 place; reply 38..43). File n in the present store
stays for v0.10.0 captures. A read-only read of all 164,096 sectors of the region on 2026-12-16 found only zeros.

**Done (local, not on a Floor):** the parser reads request keys 0..23 (`PR_KEYS` 24; it ignored 16 and up before).

**Code room.** With the version ops built (2026-12-18), the release's FN tail is 19,876 B
(`0x10012944..0x100176e8`) and 27,336 B of the hole stay free (FIRMWARE_MAP.md, LITE PLACEMENTS).

**SDRAM room is the tight part.** The store's own 4 KB (`nam_store.REGION`) is full to `ST + 0xF80`. A second rJFS
volume needs its own fs object (0x7C B), handle (0x58 B) and two lock bytes per file: 1,282 B for 641 files, against
the 264 B that `LOCKS` has now. Two ways:
- re-initialise the one fs object with the other base when an operation names the version region
  (`rjfs_init_buffered` only sets the geometry, no card access), with a lock area of 1,282 B found elsewhere in FN's
  SDRAM block (the 224 KB from `SB`: staging, AFB's buffers and the name cache leave no named gap; to be measured);
- or five volumes of 129 files (one per place, each with its own descriptor) that fit today's lock area, at the cost of
  four more slots: the region would end at `0x3F0600`, past the agreed `0x3F0200` and past what was read.

**The DSP side is the real limit.** The Lite feed keeps one Lite or Pedal per number in each DSP's pool
(`nam_afb.POOL_*`: 128 flags and 128 x 2,048 words below the Full reserve), and fills both pools with file n for every
number, without looking at the preset. A number with an A2 Lite, a Lite 16, a Lite 14 and a Pedal has four nets for one
pool slot a DSP.

**Decided on #76 (2026-12-17 / 18): one version per number and DSP, chosen from the preset (A).** Suddl3: option 2,
with the lightest version loaded when blocks on a DSP want different Lite versions; headnoodle: a block runs the heaviest
version it can (an A2 Lite block never gets a Lite 14 just because one is stored). Preset-blind "lightest always" (B)
was ruled out.

What the kernels allow (`test_nam_layers.py`, `P_LIM`): an A2 Lite block plays 23, 16 or 14 layers; a Lite 16 plays 16 or
14; a Lite 14 plays 14 only; a Pedal plays a Pedal only. A lighter net would therefore sound in every heavier Lite block, so the
feed keeps it away: **a block plays captures of its own type only**, with the one limit of item 3.

Design (Suddl3's per-DSP rule, 2026-12-18: a block's Model can change per snapshot, so the Floor does not read
Model numbers at all; only the block types each DSP holds). Built 2026-12-18 in `m4/nam_afb.s` (the lite AFB and the
feed host; the Full-only AFB is byte for byte unchanged) and `store_read_version` [emulator: `test_lite_feed.py`
`test_joint_versions_*` on the real store code, `--version-mutants` all killed; not run on a Floor yet]:
1. **What is stored (VMASK).** Per number, bit k = place k holds a clean version (k = 1..4), from
   `store_read_version(n, 0)` (four header reads, read-only, one number a tick). Every number is due at boot (VSCAN);
   a write or delete of file n or of a version sets the number's LDIRTY bit (`vdirty` for a version), which the fold
   also puts in VSCAN. A blank region (-65) sets every mask to 0 in one tick. Busy (-64, e.g. armed with the region
   not mounted): the feed goes on with the old mask; a mask that later differs makes the number stale on both DSPs.
2. **What each DSP holds (TYPES).** One bit per NAM block type on that DSP's path (A2 Lite 380, Lite 16 516, Lite 14
   572, Pedal 768), read every 10 feed ticks from the preset's 32 slots (`PRESET_OBJ`, `BLOCK_DESC`; block id
   10 (i / 8) + i % 8 + 1, path p = DSP p) under the core mutex (try-lock). No Model reads, no snapshots.
3. **What each DSP gets (`fd_src`).** One Lite type on the DSP: per number that very type's net, file n first, then its
   place, else nothing, so the block is silent there. A Pedal block beside it: the Lite type's net, or file n when that is a
   Pedal; the Pedal's place where the number has nothing for the Lite (one of the two is silent on a number with both).
   **The limit, several Lite types on one DSP:** a number has one slot a DSP and the feed does not know which block stands on it,
   so the lightest type present sets the limit (A2 Lite 23 layers, Lite 16 16, Lite 14 14) and the number gets the heaviest
   net within it, file n first at a tie, else file n: a heavier block there plays a lighter version. No Lite block on the DSP: a Pedal block
   takes place 4 when stored, or file n when that is a Pedal; otherwise (also with no NAM block there) the pool holds what an A2 Lite block would play,
   the next lighter version where it has none, or place 4, so a block added later starts without a card read. A new or changed A2 Lite or
   Lite 16 block on a number with only a lighter version can sound with it until the next type read (at most about 0.15 s).
   PMIR0 / PMIR1 keep what each pool holds; a TYPES change stales every number whose source on a
   DSP differs from it.
4. **Feed.** A step takes the first stale DSP and the other when its source is the same (LSRC: source and DSPs); a
   DSP with another source gets a step of its own next. READ calls `store_read_lite` (file n) or
   `store_read_version(n, place)`. Still one card call or one 0x11 a tick.
5. **SDRAM.** The version tables `VT` = `SB + 0x19E00`, 412 B (VMASK, PMIR0 / 1, VSCAN, TYPES, LSRC, the poll count),
   between the Full's capture buffer end (`SB + 0x19D2C`) and the template buffer. Code: the lite AFB 6,144 -> 6,948 B,
   the feed host 3,392 -> 4,188 B, the lite cmd module 6,052 -> 7,796 B (+1,744). On the unit PRESET_OBJ returns 0 (a handle, not a
   pointer: RAM test 2026-12-18), so the type read passes it on without a null check; an empty block slot answers
   BLOCK_DESC 0 with the id word 0xFFFFFF00.
6. **Names (2026-12-21).** The name cache (`nc_names`) reads each number's version places too (five header reads
   beside file n's, when the region is mounted): the entry's last byte is the places mask (bit k = place k holds an OK
   version; names are 58 characters at most now), and a number whose file n holds no OK capture takes its state, name,
   kind and class from its first OK version in places 1..4, with `TITLE_VER` (0x40) set in the entry's word: file n is
   empty there, so the feed (`fd_src`) never picks it and plays the version. So a number holding only versions is named on
   the inspector, has an Amp > NAM entry, and the Model knob stops on it, where it showed `<EMPTY>` before. The knob and
   the title (`ir_filter.s` `if_okn`, `nam_title.s`) go by the block's **own** class only (the rule settled 2026-12-21:
   A2 Lite, Lite 16, Lite 14 and Pedal blocks each stop on numbers that hold that very version, at file n or in place
   1, 2, 3 or 4; a Full on a Full at file n). The feed goes by the same rule (item 3): a number without the block's type, from a
   preset, HX Edit or "Version Knob / Types", is silent, and its title is the empty-slot text. Every reader reads the word again
   after the mask. A version write, delete or
   repair sets the number's dirty bit as well as LDIRTY (still no GEN). The idle path mounts the region read-only
   (gate locked; a blank region is seen from its file 0 and never mounted); with the gate open and the region not
   mounted a pass names from file n alone (the feed waits for TREADY, so names never wait), and the region's mount
   from 0, whoever makes it (`vcore_mount`), sets every dirty bit again. A region that does not mount is tried by
   `IDLE_RETRIES` (5) name passes a store mount (`VTRY`), then left alone. Cost: up to seven header reads a number
   instead of one while names are read: 8 numbers a UI tick at boot (16 ticks), and all 128 numbers after a reply that
   mounts the store or the region. **Not timed on a Floor yet.** [emulator: `test_store_versions.py`
   `test_version_only_numbers_are_named`, `test_names_after_a_restart`, `test_names_while_armed_then_the_mount`, `test_real_entries`, `test_version_mount_tries`;
   `test_lite_feed.py` `test_joint_versions_only`;
   on a Floor, 2026-12-21, in RAM over main d2aa6b1: a number holding only a Lite 16 version went from
   EMPTY to named in the cache; `TITLE_VER`, the readers' mask checks and the amp list entry have not run on a Floor]

The Full (place 5) keeps AFB's own path; its read must learn place 5 later.

**What a block plays when its version is missing** is still to be run on a Floor (in RAM) before anyone promises silence.

## To check before anyone writes code

1. Read the rest of `0x3C8100..0x3E8100` if full coverage is wanted (1/8 sampled, all zeros; the stock firmware's use of the gap is unknown).
2. `desc_check` behaviour on a longer descriptor in the older firmware (downgrade).
3. The size of the change in `nam_store_cmd.s` / `nam_store_emmc.s` for `f = idx - (LO-1)` plus the variant offset, and in
   the editor's `floor_capture`.
