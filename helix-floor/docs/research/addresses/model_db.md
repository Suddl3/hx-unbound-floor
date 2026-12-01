# Address index: Model database and graph library

Every **high-confidence** address found for this part of firmware 3.80.0 ([model_db.md](../model_db.md) explain it). An index from the mapping and verification passes of 2026-12-01, **not re-checked entry by entry**: use it to find things, and verify an entry before you build on it. Names are ours (see the [index](../README.md)).

| Address | Name | | What |
|---|---|---|---|
| `0x2811582c` | boot_openModelStreams | H | Boot site: Entry 4 stream 0x282c5780 with buffer 0x2971dbd4 and 2^11 sectors (whole 1 MiB partition read at once) and Entry 5 stream 0x282c57ec with 0x2981dbd4, 2^2 ... |
| `0x28116124` | partitionTable | H | 3-word records {sub-header sector, data sector, size in sectors}: E2 0x8006/0x8007/0x400, E4 0x890c/0x890d/0x800, E5 0x910f/0x9110/0x7bf8, I/O 0x1cfbc/0x1cfbd/0x20 and ... |
| `0x28172990` | dspMetaState | H | +0 stream, +8 model table, +0xc model count, +0x10 CRC, +0x14 str_len, +0x18 str_off, +0x1c group table, +0x20 group count (CRC and length never read back) |
| `0x281729b4` | dspResState | H | +0 Entry 5 stream, +4 nblobs, +8 directory offset (words), +0xc Blob 0 offset, +0x10 lock |
| `0x2971dbd4` | modelDbWindow | H | SDRAM copy of the whole Entry 4 partition (0x100000 B), read once at boot; every dspMeta read is a copy from it |
