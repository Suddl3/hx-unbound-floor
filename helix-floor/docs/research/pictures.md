# Picture store

This note covers the Floor's picture store: Entry 8 (the index) and Entry 9 (the pixels), how the main program loads
them at boot and draws a picture, how much room is left, and how a feature or a build tool can add pictures. The fonts
live in the same store; their glyph tables and text drawing are in [fonts.md](fonts.md). It applies to firmware
3.80.0 only. All addresses are in Entry 0 (the ARM main program); code addresses are Thumb (even, add 1 to call).
Everything here was read offline from the stock Entries 8 and 9 (as the ARM reads them: little-endian words) and
the code, unless a unit build from [FINDINGS.md](../FINDINGS.md) is named.

## At a glance

```mermaid
flowchart TD
    B[boot: graphics init 0x2808afc0] --> M[Entry 8 header, 1-sector window 0x2871af50]
    B --> T[Entry 9 item table, 2 KiB window 0x2871b150]
    B --> P[Entry 9 pixels, 16 MiB copy at 0x2871b950]
    B --> F[5 font glyph tables copied to 0x2971b950]
    W[image widget setImage 0x2808e604] --> R[48-byte record: type, w, h, item at +0x24]
    R --> D[widget paint 0x2808e56c]
    D --> L[item lookup 0x2808af14: length and offset from the item table]
    L --> X[blit rows of w x 2 bytes into the 800 x 480 frame]
```

## Key facts

### Format

- **Entry 8, the index.** [verified offline] 60,104 bytes, all words little-endian u32, in five parts back to back:
  - Header, 9 words (`0x24` bytes, the size the open `0x2808b28c` reads): magic `0x5b21255e`, version 1, entry size
    (`0xeac8`), name table offset (`0x24`), name count (723), record table offset (`0x4538`), record count (723),
    font glyph tables offset (`0xccc8`), font count (5).
  - Name table: 723 pairs `{offset, length}` (offsets from the entry start), then the names, NUL-terminated
    (11,900 bytes, the longest 29 characters). Name i belongs to record i: the name lookup returns the name's
    position as the record index.
  - Record table: 723 records of 48 bytes (34,704 bytes).
  - Five font glyph tables of `0x600` bytes (7,680 bytes), up to the end of the entry ([fonts.md](fonts.md)).
- **The 48-byte record.** [verified offline] Twelve words. The draw code reads only the type, size, item and font
  fields:

  | Offset | Picture (type 0) | Font (type 1) | Read by the firmware |
  |---|---|---|---|
  | `+0x00` | 0 | 0 | no |
  | `+0x04` | entry size (`0xeac8`) | same | no |
  | `+0x08`, `+0x0c` | record index (both) | record index (both) | no |
  | `+0x10` | type 0 | type 1 | yes |
  | `+0x14` | width | tracking (extra pixels after each glyph) | yes |
  | `+0x18` | height | 0 | yes |
  | `+0x1c`, `+0x20` | 16 (bits a pixel), `0x001f1f1f` (5 bits a channel) | 0 | no |
  | `+0x24` | **Entry 9 item of the pixels** | 0 | yes: the item the widget draws |
  | `+0x28` | 0 | glyph slot count (128) | yes, fonts |
  | `+0x2c` | `0xccc8` (unused) | offset of the font's glyph table in Entry 8 | yes, fonts |

  Stock has 718 pictures (records 0..717, each with `+0x24` = its own index) and 5 font records (718..722).
- **Entry 9, the pixels.** [verified offline] 10,685,756 bytes. Header of 6 words: magic `0x2a5f3b5e`, version 1,
  item count (1093), item table offset (`0x18`), data offset (`0x2240`), entry size. The item table holds one
  `{length in bytes, offset from the entry start}` pair per item. The firmware uses only the count and the table:
  offsets are absolute, the data-offset word is not used. Stock items are in order, 4-byte aligned (2-byte pads), with
  no overlaps and no sharing. Items 0..717 are the 718 pictures (10,305,526 bytes); items 718..1092 are the 375 font
  glyphs (371,204 bytes), owned by the glyph tables. Every stock item is referenced by a record or a glyph table.
- **Correction to FINDINGS 2026-11-14.** [verified offline] "723 records = items 0..722; items 723..1092 have no
  record" is not right: the last 5 records are the fonts, and items 718..1092 are their glyphs.
- **Pixels.** [verified offline] Uncompressed RGB555 (`R << 10 | G << 5 | B`), little-endian u16, rows from the top,
  no row padding; the item length is exactly width x height x 2 for all 718 pictures. There is no alpha: bit 15 is 0
  in every picture pixel. The blitters ([ui.md](ui.md)): `0x2808cbec` copies rows straight into the 800 x 480 RGB555
  frame, `0x2808cccc` also ANDs each pixel with an RGB555 tint, and `0x2808ce7c` (used for text) skips 0 pixels.

### Loading and drawing

- **Boot load.** [verified offline] Graphics init `0x2808afc0` runs once at UI start and opens three eMMC streams
  through the kernel's stream open `0x1000446c`, which reads its whole window at open:
  - Entry 8 (partition 8, data sector `0x130e9`): stream `0x28175938`, a 1-sector window at `0x2871af50`;
  - Entry 9's item table (data sector `0x1327c`): stream `0x28175970`, a 4-sector (2 KiB) window at `0x2871b150`;
  - Entry 9's pixels: stream `0x28175954`, a 32,768-sector window. **The boot copies 16 MiB from sector `0x1327c`
    (all of partition 9 plus 4 MiB of the unlisted gap after it, up to `0x1b27c`) into SDRAM
    `0x2871b950..0x2971b950`.**
  It then checks both magics (`0x2808b28c`, `0x2808b498`), finds the five fonts by name (`0x2808b16c`, a linear scan
  of all names) and copies their glyph tables to `0x2971b950`, right after the pixel window.
- **Where draws read from.** [verified offline] A seek on a stream (`0x1000421c`) only moves the position when the
  target is inside the current window, and reads a whole new window from the target sector when it is not. [inferred]
  So a picture whose bytes lie in the first 16 MiB of partition 9 is drawn from the RAM copy with no eMMC access, as
  long as the window base never moves. Item-table lookups outside the current 2 KiB (256 items) and record reads
  outside the current sector (about 10 records) each cost a small eMMC read. There is no per-picture cache and no
  decoded copy.
- **The stock image widget uses record `+0x24`.** [verified offline] setImage `0x2808e604(img, index)` reads the
  record through `0x2808af3c` / `0x2808b334`. The index must be below the record count, otherwise the widget logs an
  error and keeps its old picture. For a type 0 record it stores `+0x24` as the widget's item and `+0x14` / `+0x18`
  as its width and height. The widget paint `0x2808e56c` opens that item with `0x2808af14` (a branch to `0x2808b5a4`:
  the item must be below the item count, then `{length, offset}` is read and the pixel stream is seeked by
  `0x2808b528`) and blits width x height pixels. The width and height come from the record, not the item length.
- **Correction to FINDINGS 2026-11-14.** [verified offline] "Records are not read for drawing; the image index is
  the item index" holds only for code that calls `0x2808af14` itself, as the repo's own drawing code does. Stock
  widgets go through the record and draw the item in `+0x24`. In stock the two are equal.
- **Edges.** [verified offline] The blitters clip to the screen by shortening rows and columns but keep reading the
  item's pixels in sequence, so a picture that crosses the left, right or top edge is drawn shifted. Keep pictures
  wholly on screen (bottom-edge clipping draws correctly).
- **Locking.** [verified offline] `0x2808b528` holds the store mutex only for the seek; the rows are read afterwards
  under the caller's lock. Draw pictures from the GUI render task, under the widget lock, as the stock widgets do.
- **RAM cost.** [verified offline] About 16.01 MiB, fixed at boot (windows, stream objects, the states `0x2817598c`
  and `0x281759ac`, 7,700 bytes of font tables). Adding pictures costs no RAM.

### Capacity

- **Partitions.** [verified offline] The partition records at `0x281160dc` (`{header sector, data sector, size in
  sectors}`, indexed through `0x2811619c`) give partition 8: header `0x130e8`, data `0x130e9`, `0x80` sectors
  (64 KiB), and partition 9: header `0x1327b`, data `0x1327c`, `0x6000` sectors (12 MiB). This supersedes the
  "Entry 2 about 1 MiB, slots inferred" line in FINDINGS: the table gives every partition's size.
- **Free room.** [verified offline]
  - Entry 8: 60,104 of 65,536 bytes, **5,432 bytes free = 113 more records** (names are optional, see below).
  - Entry 9: 10,685,756 of 12,582,912 bytes, **1,897,156 bytes free**. A new item costs 8 bytes of table plus
    width x height x 2 (padded to 4): for example 57 pictures at 128 x 128, 231 at 64 x 64 or 410 at 48 x 48.
- **What limits the count.** [verified offline] Only the partition sizes. No fixed array limits pictures: the item
  and record counts are header words checked on each lookup, the tables are streamed rather than held in RAM, and
  widget indexes are 32-bit. The fixed limits are for fonts (5 fonts x 128 glyph slots) and for names (the font
  lookup stops at a name of 96 bytes or more: keep names shorter).
- **What enforces the partition size.** [verified offline] The boot check `0x281135f0` reads each partition's header
  sector (`{magic 0x56112603, version, checksum, length}`) and flags the image when a length exceeds the partition,
  or the magic or version differ; `0x28114dc0` turns that flag into its output. [verified on a unit] FOCUS6
  (Entry 8 grown to 95,768 bytes) gave "Boot failure", update mode. [inferred] FOCUS11 and FOCUS13 (Entry 9 past
  12 MiB) also failed through this check, not because the graphics reader stops at the partition: the pixel window
  is a fixed 16 MiB and the table stream seeks anywhere. This corrects FINDINGS' "the reader is limited to the
  partition size". The repo's partition guard refuses such builds; its reason should say "the boot check flags it".
- **New pictures only appear where code asks.** [verified offline] Stock screens use hard-coded picture indexes
  (e.g. `0x2808ad58` for block categories, the Global Settings arrays at `0x280c3ea4`).

### Adding pictures

- **Own drawing code (Focus View style).** [verified on a unit, FOCUS10 in FINDINGS] Append items to Entry 9 only and
  draw them with `0x2808af14(item)` and a blitter. Entry 8 stays untouched.
- **Stock widgets (setImage) also need records.** [verified offline, not built] Grow the record table in place:
  1. move the five font glyph tables (7,680 bytes) to the end of the entry and update the font records' `+0x2c` and
     header word `+0x1c`;
  2. append the new records after the last one: type 0, width, height, `+0x24` = item, `+0x1c` 16,
     `+0x20` `0x001f1f1f`, the index in `+0x08` / `+0x0c`;
  3. raise the record count (header `+0x18`); keep the entry-size words (header `+0x08`, each record's `+0x04`) in
     step with the new size (the draw code does not read them).
  Leave the name count at 723: names are only used to find the fonts, so new records need none, and 113 records fit
  in 64 KiB. [inferred] Turning the 718 picture names into zero-length entries would free about 11.9 KB more
  (about 360 records in all); no other name reader was found, but indirect calls are not ruled out.
- **Entry 9 without dead bytes.** [verified offline] Every offset lives only in the item table, so the entry can be
  rebuilt whole: header, a table sized for the new count at `0x18`, then the data, with the offsets rewritten.
  Keep each item's length equal to width x height x 2 of the record that draws it.
- **Replacing in place costs nothing.** [verified offline] A same-size overwrite of an unused picture (FINDINGS lists
  the Helix LT / Rack splash screens, the DNA set and the Info set) needs no table change, and a large unused item
  can hold several small pictures through extra item-table entries pointing inside it.
- **Rules.** Width x height x 2 = item length; bit 15 = 0; indexes below the record and item counts; pictures wholly
  on screen; Entry 8 within 64 KiB and Entry 9 within 12 MiB (16 MiB is the ceiling even with a bigger partition,
  see the open questions); run the partition guard.
- **The repo's tools (recommendation).** [verified offline, tools read, not run]
  - The art stage (`stage_art.py`) appends pixels after Entry 9's end together with a full copy of the item table
    (leaving the old 8,744-byte table unused), and adds records by appending a full copy of the record table to
    Entry 8 (+34,704 bytes). That copy is what took FOCUS6 to 95,768 bytes. Growing the tables in place, as above,
    keeps Entry 8 inside its partition and leaves 113 records of room. Its other modes (Entry 8 untouched, unused
    records repointed, pictures inside the unused splash items) do not grow Entry 8.
  - The splash stage (`stage_splash.py`) and the settings framework's icon patch overwrite pictures in place at the
    same length (good), taking the item from record `+0x08`. The firmware draws the item in `+0x24`; the two are
    equal in stock, so both are correct today, and reading `+0x24` follows the firmware.

## Hook points

- `0x2808afc0` (graphics init): where the windows are opened; a bigger or moved pixel window would be set up here.
- `0x2808af14` (open an item by number): what feature drawing code calls; returns the pixel stream and the length.
- `0x2808e604` (setImage): the record-to-item step of the stock widget.

## Open questions

1. Where the boot check's flag leads (`0x28114dc0` and its callers from `0x28114110`): update mode or a stall.
   Trace the callers, or install a build with Entry 9 one sector past 12 MiB.
2. Whether raising partition 9's size word (`0x28116198`, `0x6000`) to `0x8000` (16 MiB, still inside the pixel
   window and before partition 6's header `0x1cfbc`) boots and draws [inferred, untested]. Past 16 MiB, each draw of
   an item beyond the window would re-read a 16 MiB window from the eMMC, so the window would have to move too (it
   cannot grow in place: the font tables follow it). Partition 8 could grow up to `0x192` sectors (to partition 9's
   header); no constant in the code points into that range, not checked on a unit. A unit build would settle both.
3. Whether anything besides graphics init reads Entry 8's names. An emulated full UI start with the picture names
   blanked would show it.
4. Whether glyph and picture draws are always served from the RAM window. An emulation that keeps the real stream
   code, counting eMMC reads during a paint, would settle it.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x1000421c` | sdStream_seek | H | Inside the window only moves the position; outside reads a full new window starting at the target sector |
| `0x1000446c` | sdStream_open | H | (stream, buf, log2 sectors, sector): window = 2^n sectors (pool sector if buf 0), reads the whole window at open |
| `0x2808ad58` | ui_categoryLedColour | H | (category, on) -> pointer to 3-byte R,G,B LED colour in table 0x2808ae40..0x2808ae8f (4 light orange, 5/6 yellow, 7 blue, 8 green, 9 dark orange, 10-13 violet ... |
| `0x2808af14` | gfx_imageOpen | H | thunk of 0x2808b5a4: (index, &stream, &size) |
| `0x2808af3c` | gfx_imageInfo | H | Record of index; if type (+0x10) is 0: item = +0x24, w = +0x14, h = +0x18 |
| `0x2808afc0` | graphics_init | H | boot: opens Entry 8 (sector 0x130e9) and Entry 9 (0x1327c, two streams), looks up the 5 font names, copies each font's tracking + min(0x80, record word 10) glyph entries ... |
| `0x2808b16c` | gfxMeta_findByName | H | name -> record index; reads name pairs {offset, length} 32 at a time, length must be < 0x60 |
| `0x2808b28c` | gfxMeta_open | H | reads Entry 8's 0x24-byte header (magic 0x5b21255e): name table, name count, record offset, record count, font-table offset |
| `0x2808b334` | gfxMeta_readRecord | H | (index, out) reads the 48-byte record at records + 0x30*index (index < record count) |
| `0x2808b498` | gfxRes_open | H | Entry 9 header (magic 0x2a5f3b5e): item count, item table, data offset; two stream objects |
| `0x2808b528` | gfxRes_seek | H | seeks the pixel stream under the store mutex (+0x1c) and releases it before the caller reads |
| `0x2808b5a4` | gfxRes_openItem | H | (index, &stream, &len): index < header count, reads {len, off} at table + 8*index, seeks the pixel stream to off |
| `0x2808cbec` | blit | H | Copies w x 2 bytes per row, h rows, from the stream into the 800-px RGB555 frame; edge clipping shortens rows without skipping source pixels |
| `0x2808cccc` | blit_masked | H | opaque blit: reads each clipped row straight into the frame, then ANDs with the RGB555 colour unless colour == 0xffffff; rows read sequentially, so left/right/top ... |
| `0x2808ce7c` | gfx_blitImageKeyed | H | keyed blit: row into scratch 0x28177ae4, writes non-zero pixels (ANDed with the colour unless 0xffffff); same sequential-read clipping |
| `0x2808e56c` | image_widget_paint | H | image_lookup(widget +4) then blit (tint -1) or blit_masked; w/h from the widget, item length unused |
| `0x2808e604` | image_setImage | H | Picture widget: resolves record -> widget +4 = item (+0x24), +0x14/+0x18 = w/h; marks dirty |
| `0x280c3ea4` | g_gsInspectorIcons | H | u32\[6\] {381,477,447,427,418,397}: inspector header icons (paint 0x280c2ee8, 0x280c312c); grid icons come from 0x280c4258's own tables |
| `0x281135f0` | partitionCheck | H | For each entry: sub-header magic 0x56112603 and length != 0; length > size*512 gives status 5 (failure) |
| `0x28114dc0` | boot_partition_gate | M | Calls partition_size_check; error -> boot_failure; flag -> sets its output byte (consumer not traced) |
| `0x281160dc` | partition_records | H | 16 x {header sector, data sector, size}; part 8 {0x130e8, 0x130e9, 0x80}, part 9 {0x1327b, 0x1327c, 0x6000} |
| `0x2811619c` | partition_index | H | 16 x {part, type record (entry type 2/3/6), partition record} |
| `0x28175938` | gfx_meta_stream | H | Stream object for part 8 (0x1c B); 0x28175970 = Entry 9 table stream, 0x28175954 = pixel stream |
| `0x2817598c` | gfx_meta_state | H | {stream, base 0, record table, record count, name table, name count, font table, font count} |
| `0x281759ac` | gfx_res_state | H | {table stream, pixel stream, item count, table offset, data offset, mutex, -, mutex, -} |
| `0x2871af50` | gfx_index_window | H | 512 B window of the Entry 8 stream |
| `0x2871b150` | gfx_table_window | H | 2 KiB window of the Entry 9 item table stream |
| `0x2871b950` | gfx_pixel_window | H | 16 MiB SDRAM copy of sectors 0x1327c..0x1b27c (part 9 + 4 MiB gap), filled at graphics_init |
| `0x2971b950` | g_fontTables | H | per font id (stride 0x604): tracking word, then 128 x {width, height, Entry 9 item} (item -1 = none); next object at 0x2971d764 |
