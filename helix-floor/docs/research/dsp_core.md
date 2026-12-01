# DSP core: code, host messages, heaps and memory map

The DSP side of the Floor's firmware 3.80.0: the code both SHARCs run (Entry 2), how they take messages from the ARM,
what each message handler does, and how DSP memory is laid out. DSP code addresses are short-word (`sw:`) addresses
of the VISA code; data addresses (`DM`) are normal-word (32-bit) data-memory addresses; SDRAM starts at `DM 0x200000`.
The ARM's side of the messages is in [dsp_messages.md](dsp_messages.md). Everything here is from reading the code
[verified offline] unless marked; the function names are ours.

## At a glance

The host message loop (one per DSP):

```mermaid
flowchart TD
    A["open the host link sw:006093a8"] --> B["read the header: type and length, then w1"]
    B --> C{"type in 1..40 and listed in DM 0xC7EB6?"}
    C -- no --> E["status -43"]
    C -- yes --> D["handler reads its payload and checks the slot"]
    D --> F["reply: w1, status, data"]
    E --> F
    F --> B
```

## Key facts

- **Two code areas.** [verified offline] Besides the on-chip code (ISA kernels and the interrupt vector table at
  `sw:00124000`, plus VISA code), Entry 2 has VISA code that runs in place from SDRAM: normal-word
  `0x300000..0x30DABF` (the INIT_EXT16 blocks), short-word `sw:00600000..sw:0061b57f`. It is about 112,000 parcels and
  730 functions, about half of all DSP code, holding among others the host link, the listener code, the
  deferred-queue set-up and the graph loader. Earlier notes read this area as tables; it is code: a read of it from a
  running unit matches the image, and its C prologues line up only in the parcel order below. [verified on a unit: a
  read through the audio path] With it loaded, 215,587 of 215,629 code parcels decode (99.98%, the rest is zero
  padding), in 1,649 functions, with no decode errors left. [verified offline]
- **Tooling note: loading Entry 2 in ghidra-sharc.** The `.ldr` loader puts the boot VISA (INIT_L16) parcels
  pair-swapped (the chip takes the high 16 bits of each stream word first) and does not load the external code: add
  it as its own block at `sw:00600000` (short-word = 2 x normal-word address), where the **low** 16 bits of each word
  are the first parcel. Without it, calls into it show as flow into non-existing memory.
- **Host message loop** `sw:001780a8` (switch at `sw:0017814c`). [verified offline] It opens the host link
  (`sw:006093a8`), reads a 2-word header `{type << 24 | length, w1}` and dispatches types 1..40 through the table at
  `DM 0xC7EB6` (index type - 1); unlisted types go to `sw:0017814e`. Every message gets a reply
  `{w1, status, data...}`. The payload reader `sw:00177f42` reads the handler's fixed header words, then the rest into
  the handler's buffer.
- **Status codes.** [verified offline] -43 unknown type, -33 slot id of 1024 or more, -4 slot not ready, -42 payload
  too long, -41 short read, -46 out of range (IR slot, cache range), -3 unsupported sub-command or query.
- **Slot tables.** [verified offline] `slot_obj[1024]` at `DM 0x12E64FC` (object pointer) and `slot_ready[1024]` at
  `DM 0x12E68FC`, indexed by the ARM's slot id. Every slot handler checks the id is below 1024, the object is set and
  the slot is ready.

## Handlers for the types the ARM sends

[verified offline unless marked]

- **`0x03`** `sw:001782de` / **`0x13`** `sw:00178912`: the class blob comes in the message (`0x03`) or is copied
  from the resource cache (`0x13`) into the staging buffer `DM 0xED9000`. The loader `sw:0017bb1a` checks the blob's
  first word is 3, relocates it to the staging address, registers the class, binds the composite's members by index
  paths, sets the object's class and applies the values. The slot object must already exist; ready is cleared during
  the load and set after.
- **`0x04`** `sw:0017835c`: `{parent slot, member index (1-based), new slot}`: puts the parent's existing member
  object (from its member table) into `slot_obj[new slot]` and marks it ready. Nothing is created. Refused if the
  parent is not ready or not a composite.
- **`0x05`** `sw:001783ed`: `{slot, param}` + value. Values up to `0x40` words are read directly, longer ones into
  the value buffer `DM 0x12E6CFC` (`0x1000` words). The object's class setter takes it; for a composite's own
  parameter it selects an enable bit (word param / 32, bit param mod 32) and the render list is rebuilt.
- **`0x08`** `sw:00178544`: `{slot, param}`: the class getter writes up to `0x40` words; the reply carries them.
- **`0x0E`** `sw:0017878b`: `{slot, output id, key}`: adds a listener with the notify callback `sw:00177fdb` and the
  ARM's key. The callback writes `{DM 0xC7EB2, n + 2, key, output id, values...}` to the host stream, only when the
  stream has room (a full stream skips the update).
- **`0x0F`** `sw:00178807`: `{slot}`: removes every listener of the object that uses that callback (`sw:006099fd`).
- **Cache types.** `0x10` `sw:00178867` replies `{-1, 0x400000}` (the cache size in words); `0x11` `sw:00178875`
  writes the payload to `DM 0xEE64FC + offset` (the key is not used); `0x12` `sw:001788ef` only replies 0; `0x27`
  `sw:00178c48` moves min(sizes) words inside the cache, overlap-safe. The bookkeeping is all on the ARM.
- **`0x18`** `sw:001789bd`: `{sel, slot}` + graph stream into `DM 0x21CD06` (up to `0x7A612` words). The graph load
  resets every heap (`mem_init`, below), parses the description into `DM 0x96753`, clears a `0x4E0`-word block at
  `DM 0xC74E0` and builds the root object from root entry sel - 1 (the ARM sends dsp + 1, so each DSP builds its
  own root); `slot_obj[slot]` = the root, ready.
- **`0x21`** `sw:00178adb`: sub-commands ([dsp_messages.md](dsp_messages.md)); subs `0x10`, `0x11` and `0x84` post
  deferred events `{4, 0, 2}`, `{4, 0, 4}` and `{4, 0, 1}`.
- **`0x22`** `sw:00178ba3`: a ping. Replies 3 words: the audio block counter `DM 0xC7EA1` (incremented by the frame
  loop), a word that is never written, and the word sent.
- **`0x23`** `sw:00178bd2`: `{parent slot, a, b}`: if members a and b agree in two descriptor fields and b is free,
  b's 8-word render entry is pointed at a's output buffer, so the routing position b plays block a; the render list is
  then rebuilt (`sw:00179393`). [verified offline; the render-entry details inferred]
- **`0x28`** `sw:00178cc7`: `{n}` + n x `{slot, param, value}`: under the API lock, each entry with a ready slot goes
  to the same setter as `0x05` (one-word value); entries with a bad slot are skipped. Replies n.

## Types the ARM never sends

- **`0x02`** `sw:0017825f`: `{slot, x}` rebuilds an existing slot object; for the root, x - `0x600000` picks the root
  entry to rebuild. [inferred]
- **`0x06`, `0x07`, `0x09`, `0x0A`, `0x0B`** (`sw:00178468`, `sw:001784d6`, `sw:001785b9`, `sw:00178630`,
  `sw:001786a5`): `{slot, id}` (+ data). `0x06` hands a value to the same setter path as `0x05`; `0x07` and `0x09`
  pass data to entry points of the slot's class; `0x0A` and `0x0B` read from it with a reply (up to `0x40` words /
  one word). [verified offline: the call targets] What the class-level entries are for is not known.
- **`0x20`** `sw:00178aa1`: an info query `{id}`: 1 a fixed 32-bit constant, 2 100 minus the float at `DM 0xC3B9B`,
  3 the sample rate (48000), 11 the word at `DM 0xC4882`, 12 the deferred queue's capacity and peak fill (the peak is
  cleared by the read), 13 a short string; 4..10 get -3. [verified offline] Id 2 looks like a DSP load percentage,
  with `DM 0xC3B9B` an idle percentage. [inferred]

## Heaps

- **`mem_init`** `sw:0017a099` runs on every graph load (type `0x18`; the unused graph-load types `0x01` and `0x19`
  run it too), not only once at start-up. The stock ARM sends `0x18` only at bring-up. [verified offline] It registers
  5 small pools (`0x96754..0x96BA4`, size table `DM 0x96748`) at `DM 0x9DA20`, then 9 heaps as `{base, end,
  current}` at `DM 0x9DA2F..0x9DA49`, zero-fills each, aligns H2 to 1K words, and takes the root object (`0x25` words
  from H5, pointer at `DM 0x9DA4A`) and its member table (`0x10` words from H3, `DM 0x9DA4B`). So anything a feature
  keeps in a registered heap is lost on a graph load. [inferred]

  | Heap | Range (base..end) | Holds |
  |---|---|---|
  | H0 | `0x96BA4..0x9BA5F` | per-class state, on-chip block 0 [inferred] |
  | H1 | `0xE4466..0xE674A` | per-class state, on-chip block 3 [inferred] |
  | H2 | `0x328000..0xED7000` | per-class state in SDRAM [inferred] |
  | H3 | `0x9BB60..0x9C530` | member tables, 16 words per composite [inferred] |
  | H4 | `0xB2000..0xB73B8` | 8-word render entries [inferred; matches a live read] |
  | H5 | `0x297318..0x2AF64B` | 37-word object records [verified offline] |
  | H6 | `0x2AF64C..0x2AF982` | 6-word records [inferred] |
  | H7, H8 | `0x9C530..0x9CFA7`, `0x9CFA8..0x9DA1F` | one word per member [inferred] |

- **Sub-heaps and pools.** [verified offline] Each object keeps its own copy of the heap entries and a composite's
  members carve sub-heaps from it (`sw:001796f2`). `sw:0017b300` registers 6 more pools at `DM 0xE39FB` over
  `0x12E7CFC..0x135DF2F`, the highest SDRAM address the code uses statically.

## DSP SDRAM map

[verified offline unless marked]

| Range (DM) | Use |
|---|---|
| `0x200000..` | registry and C data |
| `0x21CD06..0x297317` | graph stream buffer for type `0x18` |
| `0x297318..0x2AF64B` | H5, object records |
| `0x2AF64C..0x2AF981` | H6 |
| `0x2AF982..0x2AFA01` | IR flags, one word per slot |
| `0x2AFA02..0x2EFA01` | IR data, 128 slots x `0x800` words |
| `0x2EFA02..0x2F4201` | ring of the deferred-event queue [verified on a unit: rewritten between reads] |
| `0x2F4202..0x2FFFFF` | not used by anything found (below) |
| `0x300000..0x30DABF` | external VISA code [verified on a unit: unchanged at run time] |
| `0x30DAC0..` | run-time objects from an allocator not yet found, seen up to `0x31260D` [verified on a unit] |
| `0x328000..0xED6FFF` | H2, per-class state |
| `0xED7000..0xED8FFF` | host-link rings, 2 x `0x1000` words |
| `0xED9000..0xEE64FB` | class-blob staging for types `0x03` / `0x13` |
| `0xEE64FC..0x12E64FB` | resource cache, `0x400000` words |
| `0x12E64FC..0x12E6CFB` | `slot_obj[1024]`, `slot_ready[1024]` |
| `0x12E6CFC..0x12E7CFB` | value buffer (long `0x05` values, IR load) |
| `0x12E7CFC..0x135DF2F` | SDRAM pools |

- **The deferred-event queue.** [verified offline] Queue header at `DM 0xE3CA4` (capacity, count, peak, read,
  write, buffer), set up by `sw:00609787` from the DSP's app init `sw:0060b846`: `0x800` items of 9 words in the ring
  just past the IR slots. An item is `{three event words, argument, frame counter (2 words), flags, callback, callback
  argument}`. `sw:001770cf` pushes an item stamped with the block counter; `sw:00176fe8` drains the ring and calls each
  item's callback. Model code posts through `sw:00179fa2`; sub `0x11` posts through `sw:00177187`. Type `0x20`
  query 12 reads the capacity and the peak fill.
- **The audio frame loop** `sw:00177d2d` counts blocks in `DM 0xC7EA1` / `0xC7EA2` and runs the graph renderer
  `sw:0012632e` while `DM 0xC74A2` (sub `0x12`) is non-zero, otherwise another path. [inferred]
- **Free-area status of `0x2F4202..0x2FFFFF`** (48,638 words). [inferred] No registered heap or pool covers it, no
  code immediate or initialised data word points into it, and no host message writes there (each writes only into
  the fixed areas above) [verified offline]. Two reads a minute apart with a light preset showed it unchanged
  [verified on a unit]. But objects sit just above the external code from `0x30DAC0` (exactly its end) and nothing
  in the image holds that base, so an allocator not yet found hands out memory there and might also reach below the
  code. It stays a candidate, not a proven free area.

## Open questions

1. The allocator that places objects from `0x30DAC0`, and whether it ever reaches below `0x300000`: a static trace
   from the class loader (`sw:0017a95b`) and the event poster `sw:00179fa2`, or reads of `0x2F4202..0x327FFF` with a
   heavy preset and after a power cycle.
2. What H0, H1, H2 and H6 hold for each class: a read of `sw:001796f2` against one object record read from a unit.
3. Whether `DM 0xC3B9B` is the idle percentage (the Floor's counterpart of the Stomp's idle word used for metering):
   a read while adding blocks of known cost.
4. Word 0 of notifications (`DM 0xC7EB2`; the ARM expects 0): a read.
5. What the IOP register `0x24A0` bit 0 controls (subs `0x80..0x82`): the ADSP-2146x register map.
6. SDRAM above `0x135DF30`: a read past that range, or the memory chip's part number.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `sw:00177d2d` | audio_frame_loop | M | Per-block loop: counts blocks in DM 0xC7EA1/0xC7EA2, runs graph_render (12632E) when DM 0xC74A2 != 0, else the alternate path |
| `sw:00177f42` | msg_read_payload | H | (stream, len, hdrbuf, nhdr, tailbuf, maxtail): reads nhdr words into hdrbuf and the remaining len-nhdr words into tailbuf; error -42 if len > nhdr+maxtail (rest ... |
| `sw:001780a8` | host_msg_loop | H | Task loop: opens the host link (6093A8), reads a 2-word header {type<<24/len, token}, dispatches type 1..40 through DM 0xC7EB6 (index type-1), and answers EVERY message ... |
| `sw:0017825f` | msg02_reinstantiate_slot | M | {slot, x}: obj must exist; ready=0; api_reinstantiate(obj,x): for the root object x-0x600000 selects the root entry to rebuild (graph_reinstantiate), otherwise ... |
| `sw:001782de` | msg03_apply_class_blob | H | {slot} + blob into 0xED9000 (max 0xD4FB words); needs an existing slot object (made by 0x18/0x01/0x04); ready=0; api_apply_class_blob(blob,obj,n): blob word0 must be 3 ... |
| `sw:0017835c` | msg04_bind_member_slot | H | {parentSlot, memberIdx (1-based), newSlot}: slot_obj\[newSlot\] = member memberIdx of the parent object (obj+0x1D member table, 8-word entries, entry+2 = object) ... |
| `sw:001783ed` | msg05_set_param | H | {slot, param} + value (<=0x40 words on the stack, else buffer 0x12E6CFC up to 0x1000): slot must be ready; obj_set_param(obj,param,value): class setter (17A762) if the ... |
| `sw:00178468` | msg06_set_param_alt | M | {slot, id} + <=0x40 words -> 179CB1 (same setter path as 0x05 with the value passed directly) |
| `sw:00178544` | msg08_get_param | H | {slot, param}: slot must be ready; api_get_param -> class getter 17A8F6 writes <=0x40 words; reply {token, n, words} |
| `sw:0017878b` | msg0e_subscribe | H | {slot, outputId, key}: slot must be ready; listener_add({1, obj, outputId}, cb=notify_output_cb 0x177FDB, key); reply {token,1,handle}. The callback writes {DM 0xC7EB2 ... |
| `sw:00178807` | msg0f_unsubscribe_all | H | {slot}: slot must be ready; listener_remove_cb(obj, 0x177FDB) removes every host subscription of that object |
| `sw:00178867` | msg10_cache_info | H | No payload; replies {token, 2, -1 (M15), 0x400000} = the resource cache size in words. Nothing is freed on the DSP |
| `sw:00178875` | msg11_cache_upload | H | {id, offset, count} + count words -> DM 0xEE64FC+offset; needs offset+count <= 0x400000 and count == payload length (else payload discarded, -46); id is not used by the ... |
| `sw:001788ef` | msg12_ack3 | H | Reads 3 words and replies status 0; no DSP-side action |
| `sw:00178912` | msg13_apply_class_from_cache | H | {slot, x, offset, count}: count <= 0xD4FB, offset+count <= 0x400000; ready=0; memcpy cache+offset -> 0xED9000, then the same api_apply_class_blob as 0x03; ready=1 |
| `sw:001789bd` | msg18_load_root_graph | H | {sel, slot} + stream into 0x21CD06 -> api_load_graph(stream,n,sel): heaps reset, description parsed, root object built from root entry sel-1 (0 = default) ... |
| `sw:00178aa1` | msg20_query | M | {sub}: 1 -> 0x7D65EAE5 (constant/magic), 2 -> 100.0 - float DM 0xC3B9B (load %?), 3 -> 48000 (sample rate), 11 -> DM 0xC4882, 12 -> {defq capacity, defq peak (read & ... |
| `sw:00178adb` | msg21_subcmd | H | {sub} + value (0xF0 uses a 0x1000-word buffer): subs 0x0F..0x12 via DM 0xC7EEB (index sub-0x0F), 0x80..0x84 via DM 0xC7EEF, 0xF0 IR load, 0xF1 IR clear, others -3 |
| `sw:00178ba3` | msg22_ping | H | {x}: reply {token, 3, DM 0xC7EA1, (word not written), x}. DM 0xC7EA1 is the audio block counter incremented by the frame loop (carry into 0xC7EA2) |
| `sw:00178bd2` | msg23_route_member | H | {parentSlot, a, b}: parent must be ready; obj_route_member(parent,a,b): if members a and b match in object fields +7 and +9 and b's entry+6 is 0, b's 8-word render entry ... |
| `sw:00178c48` | msg27_cache_move | H | {?, srcOff, srcLen, ?, dstOff, dstLen}: memmove of min(srcLen,dstLen) words inside the cache (0xEE64FC), both ranges must end <= 0x400000; overlap-safe |
| `sw:00178cc7` | msg28_set_param_batch | H | {n} then n x {slot, param, value}: under api_lock, each entry with a valid ready slot goes to api_set_param (same path as 0x05, 1-word value); invalid slots are skipped ... |
| `sw:0017a099` | mem_init | H | Registers 5 small pools 0x96754..0x96BA4 (table DM 0x96748: 5 bases, 5 sizes) at DM 0x9DA20, then 9 heaps {base,end,cur} at DM 0x9DA2F..0x9DA49, zero-fills each ... |
| `sw:0017b300` | sdram_pools_init | H | Clears and registers 6 more SDRAM pools at DM 0xE39FB.. ({base,end,cur}): 0x12E7D2A..0x135DF30 (+0x2E words at 0x12E7CFC); highest statically used SDRAM address 0x135DF2F |
