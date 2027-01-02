# The Floor's picture, icon and background stores

What the Focus View firmware (`NAM_EMMC_ART=1`, `m4/focus_emmc.s`) reads from the Floor's eMMC, and what
`auto/floor_emmc_art.py` + `bg_store.py` write. Everything sits **past the last partition**, in sectors of 512 bytes. All
numbers are little-endian. Nothing here is shared with Line 6's own data: these tools never write below `0x400000` (the NAM store has
`0x3c0000..0x3c8100`, `nam_store.py`; nothing of ours is below `0x3b7607`, the last partition's end).

This page is the reference for both sides (firmware tools and the editor). If code and page disagree, the code is right: fix
the page. The test vectors at the bottom are checked by `test_picture_store_doc.py`.

## Areas

| Area | First sector | Written by | What |
|---|---|---|---|
| Picture store | `0x400000` | `floor_emmc_art.py write SIZE [--scenes DIR --assign JSON [--theme JSON]]` | gear pictures for Focus View, composited on their backgrounds, plus the header that maps models to pictures and backgrounds to models |
| Icon store | `0x440000` | `floor_emmc_art.py icons` | 36 px (up to 44 px) pictures for the block frames in the signal-flow view, one per model and one per capture picture on the Floor |
| Manifest | `0x45fff0` (8 sectors) | `floor_look.py send` (last), `status --backfill` | what the last finished send put on the Floor (art packs, captures, scenes), for HX Edit Unbound's Art packs tab |
| Block table | `0x45fff8` (6 sectors) | `floor_look.py` (contract 7, on a firmware with it) | which scene and picture one block shows inside one stored preset |
| Scene table | `0x45fffe` (2 sectors) | `floor_emmc_art.py stored` | which scene each stored preset (setlist x 128 + preset) shows behind its gear |
| Background store | `0x460000` | `floor_emmc_art.py write --scenes` | the scenes: 288 rows of 800 pixels each, 900 sectors a scene |

The picture store may grow up to the icon store; `write` refuses when it would. The backgrounds must end before sector
`0x760000` (the card).

## Picture store header (12 sectors = 6144 bytes at `0x400000`)

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `"HXPC"` |
| 4 | u16 | format, 1 |
| 6 | u16 | number of pictures |
| 8 | 8 | zero |
| 16 | u16 | S: the pictures' side in pixels (at most 256) |
| 18 | u16 | N: number of preset ids covered (at most 1000) |
| 20 | u32 | sector of picture 0 (`0x400000 + 12`) |
| 24 | u16 x N | `map[preset id]` = picture index, `0xffff` none (always at the NAM blocks' ids: [The NAM blocks' pictures](#the-nam-blocks-pictures)) |
| 1784 | u16 | the NAM marker: a NAM preset id + 1 (the first of `nam.preset_ids`); 0: this store has no capture table |
| 1792 | u16 x 128 | `nam[capture slot - 1]` = picture index, `0xffff` none: the picture of each capture, for every NAM block at that Model number ([The NAM blocks' pictures](#the-nam-blocks-pictures)). A look rewrites it ([The capture set](#the-capture-set)) |
| 2048 | | background section, below |
| 3072 | u16 x N | set B: `map[preset id]` (theme pack) |
| 5072 | u8 x N | set B: `slot[preset id]` |

A picture is S x S RGB555 pixels (red in bits 14-10, green 9-5, blue 4-0; **bit 15 set = see-through**: the firmware leaves the pixel as it is, which is the scene behind the gear), rows from the top, each picture
starting on a whole sector: `ceil(S * S * 2 / 512)` sectors. Picture k is at `first + k * sectors`.

The pictures are stored **already composited** on the crop of the background they are shown on (the firmware copies
pixels, no blending), so a picture used by two models with different backgrounds is stored twice. A model without an entry
(`0xffff`) shows nothing; a store without a background section is drawn on plain black, as before.

## Background section (from byte 2048 of the same header)

| Offset | Size | Field |
|---|---|---|
| 2048 | 4 | `"HXBG"` |
| 2052 | u16 | number of backgrounds (at most 250) |
| 2054 | u16 | sectors a background takes (900 for 288 rows) |
| 2056 | u32 | sector of background 0 (`0x460000`) |
| 2060 | u16 | y0: first frame row drawn (52) |
| 2062 | u16 | rows (288) |
| 2064 | u16 | mode: 0 = set A, 1 = set B (anything else counts as set A) |
| 2072 | u8 x N | `slot[preset id]` of set A = background index, `0xff` none |

A background is `rows` rows of 800 RGB555 pixels, ordered dither anchored at absolute frame coordinates (see
`bg_store.rgb555`), from row `y0` of the 800 x 480 frame. Everything the header says is range checked by the firmware
before it reads (magic, count, slot, rows, sectors); a bad header draws no background and the picture still shows.

Assignment JSON (the input of `write --assign`): `{"scenes": [names in slot order], "default": name or null, "category":
{HX Edit category: name}, "preset": {model symbol: name}}`; `preset` wins over `category`. Every NAM block (Lite, Lite 16,
Lite 14, Full, its engine, Pedal) is of the category `amp`. `auto/assign_default.json` is
the default look.

## Per-preset scenes (the scene table)

Each preset can name its own scene, so a background follows the preset (and moves with it when presets are reordered). The
table is **2 sectors at `0x45fffe`**, read once into free SDRAM at the first Focus View paint (a power cycle applies a change):

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `"HXSB"` |
| 4 | u16 | N, the number of entries (at most 1016) |
| 6 | u16 | spare, 0 |
| 8 | u8 x N | `scene[stored preset]` = background index (a slot of the background section), `0xff` none |

The index is the 32-bit word at `0x281ee64c`, **setlist x 128 + preset** (both 0-based; setlist 1, preset 1 is 129). An entry
that is `0xff`, an index past N, a wrong magic, a failed read, or a scene index past the background count: that preset uses its
model's own scene as before. A store without a background section draws no background at all. The editor's assignment JSON
carries it as `"stored": {"<setlist x 128 + preset>": "<scene name>"}` beside `category` and `preset`; precedence: `stored`,
then `preset` (the model), then `category`, then `default`.

## Per-block looks (the block table)

A block can have its own scene, and its own picture, inside one preset: "in stored preset P, the block with model M shows
scene B and picture X". The table is **6 sectors at `0x45fff8`** (between the manifest and the scene table), read once into
free SDRAM at `0x29902400` at the first Focus View paint, by firmware built with it (`block_look.py`, `m4/block_look.s`,
`NAM_BLOCK_LOOK=1`: off by default, on in both of the browser builder's builds (live look); identify `"blk"` in `feat`). A block's
picture is used only when its index is below the store's picture count (the header's +6). On Focus View the last of these wins: the model's own slot, the preset's scene (the scene
table), the block's entry.

Before that first paint the RAM holds whatever power-on left there: on Nick's Floor (read 2026-12-11, firmware without
the table) it was mostly `0xaa` with stray bits (`ab`, `ba`, `a2`, `2a`), not `00` or `ff`; the card's sectors were all
`00`. The firmware never takes that for a table: the first paint reads the card and writes an empty `HXBL` when the read
fails or the magic is wrong (`test_block_look.py`). The tools write the RAM copy only once it starts with `HXBL`.

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `"HXBL"` |
| 4 | u16 | count, at most 383 |
| 6 | u16 | format, 1 |
| 8 | 8 x count | entries: u32 key, u32 value |

- **key** = stored preset (setlist x 128 + preset, as the scene table) << 16 | who. `who` is the model's preset id, or
  `0x8000 | Model number` (1..128, its capture slot) for any NAM block (preset id 380, 383, 516, 517, 572 or 768) when the
  picture header's NAM marker (1784) is set. A NAM block is looked up by its Model number first, then by its model.
  `0xffffffff` is an empty entry; entries need no order.
- **value** byte 0: the scene (a slot of the background section); `0xff` no say (the preset's, then the model's), `0xfe`
  the model's own slot even in a preset with a scene. Byte 1: 0. Bytes 2-3: the picture index (as `map` gives one),
  `0xffff` no say.
- A wrong magic, another format, a count above 383 or a failed read: no entries, Focus View as before. With no table on the
  card the firmware puts an empty one (format 1, count 0) in its RAM copy, so the tools can fill it live.
- More than 383 block looks: the tools refuse (`block-table-full`) and write nothing.
- The tools change the RAM copy for a look not saved yet (lower the count first, or raise it last) and write the card when
  the preset is saved, as with the scene table. On firmware without it they never write `0x29902400`.

### See-through gear

A scene that differs from the model's own would show a box around a gear picture that was stored composited on its model's
scene. `floor_emmc_art.py write ... --cutout` (or `backgrounds.cutout: true` in the editor's file) stores each gear picture
alone, with bit 15 set on every pixel whose alpha is below 128; the firmware skips those pixels. Edges are hard (no
anti-aliasing against the scene). A store written without `--cutout` is drawn exactly as before.

## Icon store header (10 sectors at `0x440000`)

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `"HXPI"` |
| 4 | u16 | S, the icons' side (at most 44) |
| 6 | u16 | N, preset ids |
| 8 | u32 | sector of picture 0 (`0x440000 + 10`) |
| 12 | u16 | number of pictures |
| 14 | u16 | sectors a picture |
| 16 | 128 | bitmap by stock frame image index: 1 = a bypassed ("Off") frame |
| 144 | u16 x N | `map[preset id]` = picture index, `0xffff` none; `0xfffe` at the NAM blocks' ids |
| 1912 | u16 | the NAM marker: a NAM preset id (the first of `nam.preset_ids`); 0: no capture table |
| 1920 | u16 x 128 | `nam[capture slot - 1]` = picture index, `0xffff` none ([The NAM blocks' pictures](#the-nam-blocks-pictures)). A look rewrites it ([The capture set](#the-capture-set)) |
| 2176 | u8 x 128 | `kind[capture slot - 1]`: 0 not known, 1 amp, 2 amp + cab, 3 pedal, 4 other ([The capture kinds](#the-capture-kinds)). Written from `nam.kinds` by a send and a look |
| 2304 | u16 x 1024 | category colour (RGB555) by stock frame image index, 0 none |

## Manifest (8 sectors at `0x45fff0`)

What the last finished send put on the Floor, kept on the Floor, so HX Edit Unbound can say what art is on *this* Floor
(sent from another PC, by the command line, or before a reinstall) instead of what this PC last sent.
`auto/floor_manifest.py` writes and reads it.

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `"HXMF"` |
| 4 | u16 | format, 1 |
| 6 | u16 | n, the JSON's length (at most 4084) |
| 8 | n | UTF-8 JSON, below |
| 8 + n | u32 | CRC-32 (zlib, as `zlib.crc32`) of bytes 0 .. 8 + n |

The rest of the 8 sectors is zero.

**Why there.** Nothing else reads or writes `0x442800..0x45fffd` (the [picture index](#picture-index-2-slots-of-64-sectors-from-0x45ff70) lies there too):
- the icon store's firmware read ends by `0x442800` (10 header sectors and at most 10230 picture sectors, `m4/focus_emmc.s` MAXSEC);
- the block table is `0x45fff8..0x45fffd` (its firmware reads exactly those 6 sectors);
- the scene table is `0x45fffe..0x45ffff`;
- the backgrounds start at `0x460000`.

**When.**
- `floor_look.py send` clears it with the store's headers, and writes it after the headers and the read-back check. So a manifest means a finished send.
- `look` rewrites it when it changes the capture slots (`packs.captures.slots` and `written`; the rest stays the send's), and when it clears the NAM blocks' entries in set A's map of a store sent with pictures there (`pictures_sha` only; [The NAM blocks' pictures](#the-nam-blocks-pictures)).
- The other tools that rewrite pictures or scenes clear it: `floor_emmc_art.py write` / `icons` / `bg-test` / `bg-off` / `erase`.
- While a send runs its sectors hold the [open mark](#picture-index-2-slots-of-64-sectors-from-0x45ff70), which reads as a damaged manifest (`bad`).
- `status --backfill` writes one for a Floor that has pictures but no manifest:
  - from this PC's record when its `pictures_sha` is the store's (`"backfill": "record"`);
  - else from the header alone (`"backfill": "store"`: counts, no names).

**The JSON** (keys added later are ignored by readers; `v` changes only when a key changes meaning):

```json
{"v": 1, "written": "2026-12-03T14:02:11+01:00", "by": "hx-edit-unbound 0.8.0",
 "pictures_sha": "<sha-256 of the picture header's first 1792 bytes>",
 "store": {"pictures": 429, "size": 240, "backgrounds": 25, "icons": true, "cutout": true, "look_a": true},
 "packs": {"gear": {"base": "3d", "overlay": {"id": "real-gear", "variant": "named", "version": "2026-12-02", "count": 270}},
           "captures": {"count": 22, "slots": {"9": "a1b2c3d4e5f6", "19": "0123456789ab"},
                        "set": {"id": "nam-gear-art", "version": "gear-art-2026-11-22", "count": 108, "ids_sha": "c41f…"}},
           "scenes": {"count": 25, "ids": ["desert_dusk", "studio"], "ids_sha": "5f0e…"}},
 "names": "real", "backfill": null, "index": "<24 hex digits>"}
```

- `index` names the picture index on the same Floor. No key: none that counts. A look keeps it.

- `pictures_sha` ties the manifest to the store: the header's first 1792 bytes (the pictures, the maps and the NAM marker), not the capture slot table or the background section, which a look changes (a look that clears the NAM blocks' map entries writes the new hash into the manifest and the record). A store sent before the capture set has the hash of the first 2048 bytes; readers accept both (`floor_manifest.matches`). A reader that has the header (the eMMC way in) calls a manifest whose hash matches neither "stale" and does not believe it.
- `packs.gear` comes from the editor (store input `packs.gear`). Without it, it comes from the models folder's name (`models-<variant>`, `models-3d` = no overlay). Otherwise it is null: not known.
- A capture slot's hash is the first 12 hex digits of the SHA-256 of the picture file as sent (for a slot that names a picture of the set, that png's).
- `captures.set` is the capture set on the Floor (null when the send had none): the editor's `id` and `version` (store input `packs.captures`), how many pictures, and `ids_sha` (SHA-256 of its sorted idents joined by `\n`, 12 hex digits). The full list is in the record.
- `scenes.ids` are the scenes on the Floor, in slot order. `ids_sha` is the SHA-256 of the sorted ids joined by `\n`, 12 hex digits.
- `names` is the editor's real-names choice when it sent (`"real"` / `"helix"`), or null.
- If the JSON would pass 4084 bytes, `index` goes first, then `scenes.ids`, then `captures.slots` (replaced by `captures.sha`).

## Picture index (2 slots of 64 sectors from `0x45ff70`)

A hash of every picture, background and chain icon a send put on the Floor, so that the next send leaves out what is there.
`auto/floor_index.py` has the format; `floor_look.py send` writes and reads it. The firmware does not read it.

The slots are at `0x45ff70` and `0x45ffb0`. One counts: the one whose digest the manifest names. A new index goes to the
other slot. In a slot:

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | `"HXPH"` |
| 4 | u16 | format, 1 |
| 6 | u16 | r, the number of runs |
| 8 | 12 r | runs: u32 first sector, u32 sectors a unit, u32 units |
| 8 + 12 r | 12 a unit | the first 12 bytes of the SHA-256 of the unit's sectors; zeros: not known |

The digest is the first 12 bytes of the SHA-256 of all of these bytes. A store too big for a slot (about 2,700 units) gets no
index.

**The open mark.** While a send runs, the manifest's sectors hold `"HXMF"`, u16 1, u16 0, the CRC-32 of those 8 bytes,
`"HXPH"`, the 12 byte digest of an index, 8 random bytes of this send, and the CRC-32 of all that. That index has zeros for
everything the send is about to write.

**What a send does.**
1. One peek window reads the headers, the tables, the manifest and both slots.
2. A unit may be left out when the index that counts has its hash at its place. The manifest must be `ok` and its
   `pictures_sha` the header's; or the open mark names the index. Units a stopped send wrote count too, from the record of
   that send on the PC (`.partial`) when it has the mark's name.
3. One sector of each such unit is read from the card, another one each time, and compared. If one differs, nothing is left out.
4. Nothing differs: nothing is written. Only headers or tables differ: the mark, those, then the manifest.
5. Otherwise: the index with zeros, the picture header cleared, the mark, the icon header cleared (when icons change),
   the units, the tables, the icon header, the picture header, the check, the full index, the manifest.
6. The Floor shows it (`auto/floor_refresh.py`). The firmware reads the headers and the scene table once a start and notes
   that in words of the Focus module: `fe_state`, `fe_cached`, `fe_bgcached`, `fe_sbstate`, and `fi_state` for the chain icons.
   They are put back as they are after a start and a paint is asked, which reads them again; the block table's RAM copy is
   written itself. With Focus View on, the icon store is read into its place in RAM too, for the title's small picture. Only when the module's code on the Floor is the one these tools know, by the
   check on the Floor (below); without it, nothing is done. `done` says how it went, in `ram` and
   `icons_ram`: `live`, `next-open` (read when Focus View or the chain is next drawn) or `restart` (the Floor has to be
   restarted; another firmware, or it did not work).
7. The NAM list takes the kinds (`auto/floor_list.py`, "The capture kinds" below); `done` says how in `list_ram`.

**How each piece is checked.** A piece is at most 512 sectors. It goes to the Floor's RAM with a stub that writes it, and the
stub is called only when both are known to be there intact; its result counts only beside the stub that gave it.
- With the check on the Floor (`auto/floor_check.py`, `m4/floor_check.s`), editor command `0x1d` gives the CRC-32 of up to
  32 KB of RAM and the stubs and result words byte by byte: 9 requests for a piece of 512 sectors, 1.6 ms each and the
  time the CRC-32 takes. The command is put in RAM at the start of a send, and a restart takes it away. No byte of it is
  run before a peek window has shown all of it as sent. It answers only on a firmware whose code it knows.
- Without it, and from the first answer on that is not as it should be, a peek window a piece shows the same (768,000 bytes,
  1.84 s). A CRC-32 that differs is always decided by a window. `HX_FLOOR_CHECK=0` leaves the command out.

**How a piece gets there.** With the Floor's own check on, a piece goes packed (`auto/floor_unpack.py`, `m4/floor_unpack.s`):
blocks of up to 64 KB as raw deflate data, which the Floor unpacks in its RAM. What a piece has in common with an earlier one
is not sent again: the Floor copies it, inside the buffer or from the card.
- Three blocks have a place at a time. The next ones arrive while the Floor unpacks, checks and writes, which it is asked to
  over the editor's second port. `HX_FLOOR_DOORS=1`: everything over the first port, in turn.
- The unpacker runs from on-chip RAM where a build leaves it free (`PLACES`: SMNLFIV), else from SDRAM. It is compared with the
  bytes sent before every run. `HX_FLOOR_FAST=0`: always from SDRAM.
- The request that writes a piece first takes the sum of the unpacked bytes on the Floor, and the CRC-32 of the code. Nothing is
  written when one of them is not as sent. A piece that is not right is sent again as it is, and so is all after it.
- The unpacker writes only inside the transfer buffer and its own tables, whatever a block holds. `HX_FLOOR_PACK=0`: pieces go
  as they are.

A whole store (519 pictures, 72.9 MB) takes 1 min 48 s on SMNLFIV. The Floor's processor sets that time, not the cable.

The sectors read back in steps 3 and 5 are compared on the Floor in the same way. The `done` line says `"check"`: `"floor"` or
`"windows"`.

A manifest that is missing, damaged, stale or without `index` means a full send. A tool that knows no index clears the
manifest's sectors when it begins and writes a manifest without the key, so its send is never taken for the index's.

**What it cannot see:** sectors changed by something that leaves the manifest and the header as they are, in a unit whose
sampled sector is still the same. `send --full` writes everything.

**A capture picture's place.** The slot tables hold picture numbers, so the order of the capture pictures is free. One that
is on the Floor keeps its number; new ones fill gaps and the end. One more capture is one picture and one icon; one less is
at most the same (the last fills the gap). The models' pictures come first, in the model list's order: a new picture among
them moves the later ones.

## What HX Edit Unbound reads

### The identify query (editor command 0x4f, no developer file)

`unbound_info.py` / `m4/unbound_info.s`. Every HX Unbound build answers 0x4f over HX Edit's own link with a MessagePack
map. From firmware `ver` 1 it is:

```
{"fmt": 1, "blocks": [[380, 3250]], "feat": ["pair", "mirror", "meter", "focus", "art", "clk", "real"],
 "ver": 1, "mf": <bin 16, 4096 bytes>}
```

- `ver`: the HX Unbound firmware's release number for HX Edit, an integer. 1 is the first with this query. It goes up
  when something every build relies on changes. An optional feature never changes it: it says itself in `feat` (the
  block table: `"blk"`, only with `"art"`), so builds of different branches never disagree on what a number means.
- `store`: in a build with the NAM store, the store's map (format, numbers, layout and value-map ids, the largest
  piece, and the kinds with Lite captures); the editor finds the store by it, not by `ver`.
- `mf`: the manifest's 8 sectors, read from the eMMC when the command comes and sent as they are (blank sectors when there
  is no manifest). The firmware does no checks; the PC parses them like the eMMC way in (magic, length, CRC).
- `feat` has `"art"` when the build has the Floor's pictures (Art packs work at all), and `"line"` or `"real"` when it has
  both sets of model names (both of the browser builder's builds): the one it shows now ([NAMES_TOGGLE.md](NAMES_TOGGLE.md)).

A reply without `mf` (older builds) cannot say what is on the Floor; stock firmware refuses 0x4f. For those, `status`
tries the eMMC way next. A reply whose `feat` lacks `"art"` is firmware without Art packs.

### `floor_look.py status --json`

One JSON line. Every key is always there (`presets` and `presets_why` apart):

```json
{"event": "status", "message": "429 pictures of 240 px, 25 backgrounds; manifest written 2026-12-03T14:02:11+01:00, sent from here (live looks work)",
 "via": "identify",
 "store": true, "pictures": 429, "size": 240, "backgrounds": 25, "mode": null, "icons": true, "table": null,
 "focus_read": null, "matches_record": true, "partial": false,
 "manifest": {"v": 1, "...": "the manifest above"},
 "manifest_state": "ok", "manifest_why": "", "verified": false, "backfilled": null,
 "firmware": {"artPacks": true, "answers": true, "identify": true, "version": 1, "names": "helix",
              "feat": ["pair", "mirror", "meter", "focus", "art", "clk"]},
 "link": "usb"}
```

| Key | Meaning |
|---|---|
| `via` | `"identify"`: the firmware's query (one request, well under a second). `"emmc"`: read through the poke (one peek window, about 3 s; no developer file needed). `null`: neither worked. |
| `store`, `pictures`, `size`, `backgrounds`, `icons` | The picture store. From the header via `emmc`; from the manifest's `store` via `identify`. `null` = not known. |
| `mode`, `table` | Only via `emmc` (set A / B, scene table present); else `null`. |
| `focus_read` | Only with `--full` (Focus View has read the store since the restart; read in the same window); else `null`. |
| `matches_record` | The store, or the manifest's `pictures_sha`, is the one `--record` says this PC sent. |
| `partial` | A send from this PC stopped part way (`RECORD.partial`). |
| `manifest` | The manifest object when `manifest_state` is `"ok"`, else `null`. |
| `manifest_state` | `ok`; `none` (no manifest); `bad` (cut, CRC, not JSON); `foreign` (something else in its sectors); `stale` (its `pictures_sha` is not the store's: via `emmc` only); `unread` (could not read). |
| `manifest_why` | Words for a state that is not `ok`. |
| `verified` | The manifest was checked against the store header (`emmc`). |
| `backfilled` | `"record"` / `"store"` when this run wrote the manifest (`--backfill`), else `null`. |
| `firmware.artPacks` | `false`: firmware without Art packs. Either its `feat` has no `"art"` (no Floor pictures), or it cannot say what art it has (no identify query, and the eMMC read did not work). |
| `firmware.answers` | The firmware answered 0x4f at all. |
| `firmware.identify` | It answered with the `mf` key (the manifest readable with no developer file, one request). |
| `presets`, `presets_why` | Only with `--presets OUT.json`: how many presets the Floor stores, and `""`; or `null` and why it did not say. OUT.json is `floor_presets.py`'s (length, saves and a sum of each preset file), written before the line, and not there without an answer. It comes in the window the eMMC is read with, or in one of its own where none is needed. A failure of either part leaves the other. |
| `link` | The link the run used: `"usb"` (the Floor's own USB link, HX Edit closed) or `"bridge"` (through HX Edit, below). Every `--json` line of `send`, `look` and `status` has it. |
| `firmware.version`, `names`, `feat` | From 0x4f (`null` when it does not say). `version` is `ver`, an integer. `names` is what the Floor shows now: `"real"` (`"real"` in `feat`: Model Names is Real) or `"helix"`; `null` from a build older than `ver` 1. |

A Floor that cannot be reached is an error line instead, exit code 1:

```json
{"event": "error", "message": "The Floor's USB link is in use: close HX Edit, then try again.", "code": 1, "busy": true, "why": "busy", "link": "usb"}
```

`why` is one of:
- `"busy"` (the USB link is in use: HX Edit holds it; `"busy": true` too);
- `"no-bridge-port"`, `"bridge-busy"`, `"bridge-gone"` (through HX Edit, below);
- `"not-connected"`;
- `"no-developer-file"` (only for `--backfill`, which writes);
- `"unsupported"` (`--backfill` on a Floor that cannot be read);
- `"error"`.

A send's `done` line carries the manifest it wrote as `manifest`.

### Through HX Edit (the link bridge)

`floor_look.py` (`send`, `look`, `status`) takes the link `HX_LINK` names (`helix-floor/floor/auto/hx/README.md`):

- `HX_LINK=usb`: the Floor's own USB link, as before; HX Edit must be closed.
- `HX_LINK=pipe`: HX Edit Unbound's link bridge, while HX Edit runs. It needs a Floor firmware with the bridge port (`NAM_BRIDGE_PORT=1`, `BRIDGE_PORT.md`).
- Unset or `auto`: the bridge when its pipe is there, else USB.

The bridge's errors, as `error` lines with code 1:

| `why` | |
|---|---|
| `"no-bridge-port"` | The pipe is there, but this Floor's firmware has no bridge port: `0x03F1` did not answer. |
| `"bridge-busy"` | Another program has the bridge. |
| `"bridge-gone"` | The bridge closed during the run (HX Edit closed), or `HX_LINK=pipe` and there is no bridge. |

**Pacing.** Our writes and HX Edit's requests share the Floor's one command queue, so through the bridge the writes are paced. `--pace DUTY` (0 < DUTY <= 1) puts a pause of `took * (1 - DUTY) / DUTY` after each write request (each poke request: the pointer, a byte, a call, a bulk chunk; and each request of the check on the Floor). The default is `HX_LINK_PACE`, else 0.5 through the bridge (a pause as long as the request took) and 1 (no pause) on USB. Reads (the peek windows) are not paced. A send's `start` and `done` lines say `"pace"`, and `done` also `"paused"` (seconds).

A send stopped by any of them, or cancelled, keeps `RECORD.partial`. The same `send` goes on where it stopped, by either link. `store_input.CONTRACT` 3 says the tools do all this.

## The capture set

A send puts every capture picture on the Floor at once, so changing which picture a capture slot shows is a look (seconds)
instead of a send.

**Store input.**
- `nam.set` = `{ident: png}`: the whole capture picture set, e.g. the 108 of the editor's nam-gear-art `full/`. The id and version go in `packs.captures` (`{"id": "nam-gear-art", "version": "gear-art-2026-11-22"}`).
- `nam.slots` = `{"<slot>": {"ident": "<a key of nam.set>"}}` or, as before, `{"<slot>": {"picture": png, "icon": png}}` for a picture of the slot's own.

**The send.**
- Each png of the set goes to the Floor once: a Focus View picture (picture store) and a chain icon (icon store, from the same png), used by a slot or not.
- Then each slot's own pictures. A file that is already there (the same bytes) is not stored twice.
- Store order: the set's pictures in ident order, then the slots' own, after the models' pictures.
- The NAM marker and capture table (1784 and 1792; the icon header's 1912 and 1920) are written even when no slot is in use, so a look can add one.

**The record** (`--record FILE`) keeps what a look needs:

```json
"captures": {
  "set": {"id": "nam-gear-art", "version": "gear-art-2026-11-22", "ids": ["<ident>", "..."], "sha": {"<ident>": "<12 hex>"}},
  "pictures": {"<12 hex of the png>": <picture index>},
  "icons": {"<12 hex of the png>": <icon index>},
  "icon_pictures": <pictures in the icon store>,
  "slots": {"<slot>": {"picture": "<12 hex>", "icon": "<12 hex>", "ident": "<ident> | null"}}
}
```

- `set.ids` are the idents in store order.
- `pictures` and `icons` hold every capture picture on the Floor, by the file's short hash.
- `set` is null when the send had no `nam.set`.

**The look** (`floor_look.py look`, when the file has `nam.slots`) checks every slot's picture against the record:
- An ident must be in `set`, and a file's hash in `pictures` (and `icons`).
- **A capture picture missing:** that slot keeps what it shows; the rest of the look goes on, and the look event lists the missing pictures in `missing_captures` (the slots' idents or file names). Only a send puts them there.
- **A scene missing:** nothing is written. It exits with code 3 and `missing` (`missing_scenes` the scenes, `missing_captures` any capture pictures missing too).
- **Everything there:** it writes both slot tables. That is picture header sector 3 (1792..2047) and icon header sectors 3..4 (1920..2175), on the eMMC, and into the RAM copies when Focus View and the chain icons have read them:
  - `0x29900000 + 1792` (m4/focus_emmc.s `HDR`);
  - `0x29A00000 + 1920` (`TBL`).

  Both are read there at every paint (`fe_img` and `fe_hook`), so the change shows at the next paint, with no restart and no firmware change. `test_focus_emmc.py` and `test_block_icons.py` test exactly this.
- **After a change:** the look writes the manifest again with the new slots, and the record too.
- **Other cases:**
  - A file without `nam.slots` leaves the slots alone.
  - A slot that `nam.slots` does not list stays as it is: a look changes only the slots it lists. (HX Edit Unbound lists the slots it remembers; one renamed on the Floor and not read back yet must not lose its picture.) `"<slot>": null` takes a slot's picture off.
  - A store sent before the capture set (no `captures` in the record) keeps its slots, and the rest of the look goes on (editors from before the set list every slot in every look). A changed slot is named in `missing_captures`: it needs a send.
- **RAM state** in the look event: `icons_ram` says what happened to the chain icons: `live`, `next-open` (not loaded yet: they read the new header), `restart` (they show an older store) or `same`.
- Look A reads the icon header's NAM preset id (1912) itself; for a NAM block's title it reads the slot table through the title row's `tr_picture` (below).

**Cost.** A Focus View picture at 240 px (Look A) is 225 sectors (115,200 bytes). A 36 px chain icon is 6 sectors (3,072 bytes).
- Today's 17 capture pictures take 2.0 MB, about 1 minute at 36 KB/s.
- The full 108 take 12.8 MB, about 6 minutes: 91 more pictures, **10.8 MB and about 5 minutes more** per send.
- At 256 px it is 12.2 MB, about 5.6 minutes more.
- Room is no problem. The picture store holds about 1160 pictures of 240 px before the icon store, and the icon RAM about 1700 icons of 36 px (MAXSEC 10230).

## The capture kinds

What each capture slot's capture is, for the Floor's NAM list (`NAM_AMP_LIST=1` builds, `m4/amp_list.s`, and Look A's NAM
tabs): icon header bytes 2176..2303, one a slot (they were zeros before; older tools write zeros there).

| Value | Kind | Tab |
|---|---|---|
| 0 | not known | Other (a NAM Pedal file: Pedals) |
| 1 | amp | Amps |
| 2 | amp + cab | Amp+Cab |
| 3 | pedal | Pedals |
| 4 | other (cab, outboard, ...) | Other |

A value above 4 counts as 0.

**Store input.** `nam.kinds` = `{"<slot>": kind}` (store_input CONTRACT 9).
- A send writes every slot: one left out gets 0. A send without `nam.kinds` writes 0s, as older tools did.
- A look (and each change of the live look) changes only the slots listed. Without `nam.kinds` the bytes stay as they are.
- A changed kind alone is a change: the look writes icon header sector 4 on the eMMC (`floor_look.ICON_SECTORS` 5 covers it).
- No RAM copy is written: the firmware reads the kinds from the card, not from `0x29A00000`.
- The events say what was written: `"kinds": {"<slot>": kind}` in `send`'s `done`, in `look` and in `live` (null: the
  file had none, or the Floor has no icon store).

**On the Floor.**
- Read once a boot, from the card, just before the list is first written (`al_kinds`): about 3 s after start, once the
  store's names are ready. Sectors 0..4 of the icon store go to free SDRAM at `0x29905000` with the firmware's own read,
  under the card's mutex taken by a try (busy: the next UI tick; busy 500 ticks, about 5 s: no kinds).
- The kinds are trusted only with `"HXPI"` at 0 and a NAM marker (1912) other than 0.
- The list is written once a boot. After the tools wrote other kinds they have the Floor write it once more, without a restart
  (`auto/floor_list.py`, `m4/list_again.s`): a routine in RAM puts back the words that say the list is written, and the
  module's next tick reads the kinds from the card and writes the list, with the captures' names as the name cache has them
  then. Only when the module's code on the Floor is the one these tools know, by the check on the Floor; the routine itself
  changes nothing unless the home screen is shown, the model list is closed and no model waits for a press (it is asked
  for up to 3 s). `list_ram` in `done`, `look` and `saved` says how it went: `live`, `same` (the list had these kinds),
  `next-open` (when the home screen is shown next), `waits` (the list was in use, or another screen was shown) or `restart`
  (the kinds show after the next restart). After `waits` the editor asks its live look (`{"do": "list"}`): it tries again
  after 5 s, with longer pauses up to 5 minutes, until the list takes the kinds, and says so (event `list`, `list_ram`).
- Order: by group, then by capture number. Amps (1), Amp+Cab (2), Pedals (3, and a NAM Pedal file of kind 0), Other (4 and 0,
  then the NAM block types). A tab with nothing in it is not shown.
- **No table:** no icon store, a wrong magic, the marker 0, a failed read, or every byte 0 (after values above 4 count as 0).
  Then the tabs of before: Amps (the Full and Lite captures), Pedals (the Pedal captures), Blocks.

## The NAM blocks' pictures

When the headers' NAM marker is set, every NAM block shows the picture of its Model number from the one capture table
(`nam` at picture header 1792 and icon header 1920), whatever its preset id:

| Preset id | NAM block |
|---|---|
| 383 | A2 Full |
| 517 | A2 Full's engine (path 2's block; its item is not listed in the browser) |
| 380 | A2 Lite |
| 516 | Light 16 |
| 572 | Lighter 14 |
| 768 | Pedal |

- The Model number is a capture number of `nam.slots`: on a store build the store's Model number, on a store-off build
  the User IR slot. The card holds one table, written for the build the editor finds: after switching between a store
  build and a store-off build, one look update from the editor (Apply, or the live look) makes the NAM pictures match.
- A number with no picture (`0xffff`) shows its NAM type's drawing (the title row's, in NAM's colour). The store holds no
  pictures per NAM type.
- So the stores hold no picture at these ids (`floor_emmc_art.NAM_PIDS`): `0xffff` in set A's and set B's `map` of the
  picture header, and `0xfffe` (`floor_emmc_art.ICON_NAM_NONE`) in the icon header's `map`. Look A treats an icon map
  entry other than `0xffff` as a block the picture module draws (a NAM block gets its capture's icon from the slot
  table), and no picture index reaches `0xfffe`, so the chain icons draw nothing from it. `floor_emmc_art.py write` /
  `icons` and `floor_look.py send` write them so. (HX Edit's catalog has no picture for the NAM models, and gives 383, 516 and 517 its I/O sprites.)
- A capture slot with no picture holds `0xffff` in both tables.
- Every look (`floor_look.py look`, and each change of `floor_look.py live`) writes these values at these ids (those
  below the header's N) in the three maps, in the RAM copies (`0x29900000 + 24 + 2 * id`, set B `0x29900000 + 3072 + 2 * id`,
  `0x29A00000 + 144 + 2 * id`) and on the eMMC (`live`: at its save), so a store sent with pictures there needs no new
  send. In the same look, every icon slot that points at a picture the icon map had at these ids (an index below its picture count) becomes `0xffff`:
  on the eMMC the map and the table go in one write; in the RAM copy the table goes first, then the map.
- Set A's map is inside the bytes `pictures_sha` hashes: when a look changes it, the record (before the header is
  written) and the manifest take the new hash. A look takes the record's hash of the header as it is or as cleared.
- The headers' NAM marker (1784: id + 1; 1912: id) is the first of `nam.preset_ids` (380 by default). Focus View and the
  chain icons test only whether it is 0; Look A reads it as the one preset id with no stored picture of its own.
- **Store input:** `nam.type_pictures` (sent by older editors) is accepted and ignored.

## What the firmware does with it

- `nam_slot` (shared by the three below): a block whose preset id is a NAM block's (`nam_ids`: 380, 383, 516, 517, 572,
  768), with the header's NAM marker set, gives its Model number: knob 0, read with the block title's parameter reader, as
  the title reads it (the store Model number in a build with the NAM store, the User IR slot in a build without).
- `tr_shows` (the title row's module, `0x28030014`): whether the slot table's picture for a number is the block's. The table
  goes by number alone, so in a build with the capture store the number must hold something the block plays: a capture of
  its kind and layer class by the store's name cache (the rule by which the title shows a name or `<EMPTY>`), or a
  version in one of the block's places. An empty number, or one with another type's capture, counts as one without a
  picture. A number whose name, or whose versions, are not read yet (after a start, a save or a delete) keeps its
  picture, an empty one too, until the first paint after they are; a build without the store shows the table as it is. The
  title, the chain tile, `fe_img` and `fe_hook` (through `nam_shown`) all ask it; the block table goes by the number alone.
  It can't tell two captures of the same type apart: after another capture is stored at a number, the number shows the
  old picture until a look writes the slot table.
- `tr_picture` (the title row, `m4/title_row.s`, called by Look A): the title of a selected NAM block (380, 383, 516,
  572, 768) gets `nam[Model - 1]`, with Model read as `nam_slot` reads it, when the header is there, its side is 1..38,
  the NAM marker is set and the entry is a stored picture; else none, and the title keeps its icon (the Amp icon in
  NAM's colour, the Pedal's outline). Look A draws it in place of its own title picture. The stock's screens show the
  icon. The chain tile of a NAM block whose capture has no picture shows its type's drawing (tr_after), so a picture
  in the slot table always wins on the tile (fe_hook draws it).
- `fe_img` (Focus View): the selected block's preset id gives the picture, via `map` (set A, or set B when the mode word is
  1). A NAM block at Model 1..128 takes `nam[Model - 1]` (picture header 1792) when that is not `0xffff`, else
  `map[preset id]`. A Model outside 1..128, or a marker of 0: `map[preset id]`, as for any model. The background comes
  from `slot[preset id]`. The header is read once, at the first call.
- The block table (`"blk"` in `feat`): the selected block's entry in the stored preset, if any, overrides the scene and the
  picture (above). A NAM block at Model 1..128 is looked up as `0x8000 | Model` first, then by its preset id.
- `fe_hook` (signal-flow view): each block's frame gets its picture from the icon store: `map[preset id]`, or for a NAM
  block at Model 1..128 `nam[Model - 1]` (icon header 1920; `0xffff` there: the stock frame). It is dimmed 0 % on a
  bypassed frame, with an outline in the category's colour, or in NAM's (RGB555 15, 12, 31) round a picture from `nam[]`;
  12/32 of it on a bypassed frame.
- Block Pictures at Off (Global Settings > Unbound > Pictures, SETTINGS.md): `fe_hook`, `tr_picture`, `tr_after` and Look A's lists
  take every block and capture as one without a picture. `fe_img` does not read it.
- A store that is missing, has a wrong magic or fails a read: nothing is drawn, and nothing else changes.

## Test vectors

Header, N = 4, S = 256, 2 pictures, `map = [none, 0, 1, none]`:

```
48585043 0100 0200 0000000000000000 0001 0400 0c004000 ffff 0000 0100 ffff
```

Background section for `slot = [none, 0, 0, none]`, 2 backgrounds at `0x460000`:

```
48584247 0200 8403 00004600 3400 2001 0000 0000 00000000 ff 00 00 ff
```

(The first 40 bytes of `bg_store.section(...)`; 900 sectors = `0x0384`, y0 52 = `0x34`, rows 288 = `0x120`.)

NAM table with the marker for NAM preset id 380 (381), capture slot 2 -> picture 1, others none:

```
7d01 000000000000 ffff 0100 ffff ffff
```

Block table, model 380 in stored preset 3 with scene 4, and a NAM block at Model 2 in stored preset 129 with the model's
own scene and picture 7 (first 24 bytes):

```
4858424c 0200 0100 7c010300 0400ffff 02808100 fe000700
```

Scene table for `{"0": "neon_rain", "5": "synthwave", "129": "dusk"}` with scenes `[synthwave, neon_rain, dusk]` (first 16
bytes; N = 130, scene 1 at stored preset 0, scene 0 at 5):

```
48585342 8200 0000 01ffffffff00ffff
```

Manifest for `{"v": 1, "pictures_sha": "ab"}` (compact JSON, 27 bytes; the CRC last):

```
48584d46 0100 1b00 7b2276223a312c2270696374757265735f736861223a226162227d e8ff45a0
```

