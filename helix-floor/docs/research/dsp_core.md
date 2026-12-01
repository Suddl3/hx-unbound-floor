# DSP core: code, host messages, rendering, heaps and memory map

The DSP side of the Floor's firmware 3.80.0: the code both SHARCs run (Entry 2), how they take messages from the ARM,
what each message handler does, how the graph is rendered and how a block's kernel is called, and how DSP memory is
laid out. DSP code addresses are short-word (`sw:`) addresses of the VISA code; data addresses (`DM`) are normal-word
(32-bit) data-memory addresses; SDRAM starts at `DM 0x200000`. An ISA (48-bit) code address P is `sw:` 0x100000 +
3 x (P - 0x80000). The ARM's side of the messages is in [dsp_messages.md](dsp_messages.md), the graph and model data in
[model_db.md](model_db.md). Everything here is from reading the code [verified offline] unless marked; the function
names are ours.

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
- **Threads.** [inferred] Apart from the background loop at the end of `dsp_main` (`sw:0017461e`), everything runs
  as threads created by `sw:0012c679` and woken by semaphores: the audio frame thread `sw:00177d2d` (it waits on
  `DM 0xC74D4`, posted by the audio DMA callback `sw:00177d1d`), the host message thread `sw:001780a8`, the control
  and deferred-work threads.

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
- **`0x18`** `sw:001789bd`: `{sel, slot}` + graph stream into `DM 0x21CD06` (up to `0x7A612` words, exactly the stock
  Blob 0). The graph load resets every heap (`mem_init`, below), parses the description (`sw:00178e9e` checks every
  table against the stream's size and turns offsets into pointers, -42 otherwise) into `DM 0x96753`, clears a
  `0x4E0`-word block at `DM 0xC74E0` and builds the root object from root entry sel - 1 (the ARM sends dsp + 1, so
  each DSP builds its own root); `slot_obj[slot]` = the root, ready.
- **`0x21`** `sw:00178adb`: sub-commands ([dsp_messages.md](dsp_messages.md)); subs `0x10`, `0x11` and `0x84` post
  deferred events `{4, 0, 2}`, `{4, 0, 4}` and `{4, 0, 1}`.
- **`0x22`** `sw:00178ba3`: a ping. Replies 3 words: the audio block counter `DM 0xC7EA1` (incremented by the frame
  loop), a word that is never written, and the word sent.
- **`0x23`** `sw:00178bd2` (`sw:00179dd8`): `{parent slot, a, b}`: if member b is an empty placeholder (class 0)
  with the same input and output counts as member a, b's render entry first gets the zero-outputs routine, then b's
  entry takes a's object and every render entry of that object is refreshed (`sw:00179393`). So the routing position
  b runs block a's object with b's own buffers. Whether a's own entry stays enabled is decided on the ARM side.
- **`0x28`** `sw:00178cc7`: `{n}` + n x `{slot, param, value}`: under the API lock, each entry with a ready slot goes
  to the same setter as `0x05` (one-word value); entries with a bad slot are skipped. Replies n.

## Types the ARM never sends

- **`0x02`** `sw:0017825f`: `{slot, x}` rebuilds an existing slot object; for the root, x - `0x600000` picks the root
  entry to rebuild. [inferred]
- **`0x06`, `0x07`, `0x09`, `0x0A`, `0x0B`** (`sw:00178468`, `sw:001784d6`, `sw:001785b9`, `sw:00178630`,
  `sw:001786a5`): `{slot, id}` (+ data). `0x06` hands a value to the same setter path as `0x05`; `0x07` and `0x09`
  pass data to entry points of the slot's class; `0x0A` and `0x0B` read from it with a reply (up to `0x40` words /
  one word). [verified offline: the call targets] What the class-level entries are for is not known.
- **`0x20`** `sw:00178aa1`: an info query `{id}`: 1 a fixed 32-bit constant, 2 100 minus the idle percentage at
  `DM 0xC3B9B` (below), 3 the sample rate (48000), 11 the word at `DM 0xC4882`, 12 the deferred queue's capacity and
  peak fill (the peak is cleared by the read), 13 a short string; 4..10 get -3. [verified offline]

## Rendering and the block calling convention

[verified offline unless marked]

- **Render path.** The frame thread runs `graph_render` `sw:0012632e`, which saves the caller's whole register file
  (`sw:001254eb`, restored by `sw:001255e1`) and walks the root's active render list (root member table +7 = list
  base, +8 = count, a list of pointers to 8-word render entries in heap H4). The loop `sw:00126373` is a hardware DO
  loop with the list cursor in I7 (circular); per entry E it loads I15 = E[3], I0 = E[4], I8 = E[5], I1 = E[6],
  I2 = E[7], I3 = E and calls through I15 (M15 = 0).
- **Render entry** (built by `sw:001796f2`, refreshed by `sw:00179393`): [0] the member record (Blob 0), [1] bit 0 =
  in the active list, [2] the object (37-word record), [3] process routine (object +`0x23`), [4] the instance's DM
  base (heap H0) or 0, [5] its PM base (heap H1, on-chip block 3) or 0, [6] input buffer, [7] output buffer.
- **Buffers.** One buffer is 16 words, one 16-sample block. E[6] / E[7] are the pool base of the member's nesting
  depth + 16 x the first index of its input / output list. An n-channel port is n consecutive buffers: channel k is
  at I1 + 16k (input) and I2 + 16k (output).
  - Mono: I1 -> 16 input samples, I2 -> 16 output samples (the same address when the member runs in place).
  - Stereo: I1 -> 32 words, left at I1[0..15], right at I1[16..31]; I2 likewise. The stock stereo effect host
    `0x600096` uses lists [0, 1] for both, so it runs in place (I1 = I2).
  - Neither the channel count nor the sample count is passed: a kernel knows its own width, and the block is always
    16 samples.
- **Built-in routines.** Ports and wires are members whose flag bits pick a copy routine (E[4] = input count, E[5] =
  output count): in-port `sw:00126418` (bit 2, parent input -> member output), out-port `sw:0012645d` (bit 3),
  wire `sw:001264a2` (bit 0), zero outputs `sw:001264e1` (bit 1). Every composite runs `sw:001263a0`, which pushes
  the loop state and its own I1 / I2 on a PM stack (pointer `DM 0xE387F`) and runs the child's list; the port
  routines read the parent's buffers from there.
- **C kernels.** A C process routine goes through the veneer `sw:001265b0`: R4 = I1 (in), R8 = I2 (out), R12 = the
  object (from E[2]); it saves I7 / B7 / L7 / M15 and switches to the C stack `DM 0xE3884..0xE3923`; `sw:001265dd`
  restores them. Example: the stock stereo primitive `0x9C51` (process `sw:0012c088`) loops over its channels at
  in + 16c / out + 16c [verified offline; that its init sets 16 and 2 is inferred]. Process routines may be ISA
  (from `0x8C000`) or VISA.
- **What a kernel must preserve.** I7 / B7 / L7 (the list cursor), M15 (0, used by the call) and the hardware loop
  stack (the list is a DO loop). I3 is reloaded for each entry, and the renderer restores the caller's registers at
  the end, so all other registers are the kernel's. The renderer does not clear the L registers: set L0 / L1 / L2 /
  L8 before using I0 / I1 / I2 / I8 (stock kernels do).
- **Stereo NAM.** [inferred from the above] A stereo host's primitive member must take [0, 1] in and out
  (consecutive buffers, as `0x600096`'s); its kernel processes I1[0..15] -> I2[0..15] and I1[16..31] -> I2[16..31].
  The repo's NAM entry already takes in = I1 and out = I2, so only the second channel at +16 is new.

## Class hook functions

[verified offline unless marked]

- **Binding.** `sw:001792c5` looks a primitive id up in the primitive trie (`DM 0x9DA51`, `sw:0017a3e1`), copies
  registry words +1..+4 into object +`0x1F..0x22` (0 means a no-op, `sw:001792bf`) and +5 into object +`0x23` (the
  process routine), then calls the init hook. Composite ids go to `sw:00179615`. The registry's DM / PM words (+6 /
  +7) are never read: an instance's sizes come only from its Blob 0 member record.
- **The hooks**, with primitive `0x822` (registry record `DM 0x2004B0`) as the example:
  - init (+1, `sw:0061343a`): clears instance DM[0..`0x90`] and PM[0..`0xC`] (fixed sizes, not the record's), sets
    DM[3] = 1 and DM[4] = 0, and clears two global scratch areas its kernel uses, `DM 0xE3FC8` (12 words) and
    `DM 0xE3FD4` (10 words);
  - +2 (0 for `0x822`): called by the walk `sw:00179ff2` after a slot rebuild;
  - reset (+3, `sw:0061349e`): clears PM[3..12]; the list rebuild `sw:001794d2` calls it for every primitive member
    that is not enabled, at every rebuild;
  - set-param (+4, `sw:00613387`, R4 = parameter id, R8 = value pointer, R12 = object): ids 5..`0x90` go to DM[id]
    and set DM[3] = 1; ids 2..4 go to DM[0..2], and also to PM[0..2] while `DM 0xC74A0` (sub `0x0F`) is set; id 9000
    goes to DM[4] and clears PM[3..12]. Called for each initial value at instantiation and by types `0x05` / `0x28`.
  - process (+5): `sw:0012a04e`.
- **What the framework does not clear.** Re-instantiating a slot resets each sub-heap cursor and clears only the
  37-word object records (`sw:00179615`): an instance's DM / PM / SDRAM keep the previous occupant's words. A
  kernel must initialise all of its own state past what its init hook clears.
- **For the repo's NAM build** (class `0x128`, record `DM 0x200088`, using `0x822`'s three hooks): while the block is
  bypassed every list rebuild zeroes its PM[3..12]; creating a NAM instance zeroes `DM 0xE3FC8..0xE3FDD`, harmless
  unless something keeps state there between blocks [inferred].

## The idle word DM 0xC3B9B

- **What writes it.** [verified offline] Only the background loop at the end of `dsp_main` (`sw:0017470c`, write at
  `sw:00174725`): it spins 5,000,000 passes of a count-down loop, measures them with the cycle counter (EMUCLK), stores
  3.0e9 divided by the elapsed cycles as a float (divide `sw:001267ae`) and starts again.
- **What it measures.** [inferred] The percentage of time the DSP is idle. Every thread preempts the spin, so the
  elapsed time grows with all non-background work: graph rendering, host messages, parameter traffic, the control
  thread, deferred events and interrupts, not only the blocks. The scale reads 100 when nothing runs if one spin pass
  takes 6 cycles; the repo's burn-loop calibration (linear, base 21.7% against 22% measured) agrees.
- **Update rate.** [inferred] One value per 5,000,000 passes, about 30 million idle cycles (about 67 ms of idle time
  at ~450 MHz). The wall-clock period is that divided by the idle fraction (about 86 ms at 22% load, 155 ms at 57%),
  and each value is the average over its window.
- **Reading it.** [verified offline] The type `0x20` query id 2 returns 100 minus the word (a load percentage); the
  stock ARM never sends it. Nothing else reads the word.
- **Negative readings.** [inferred] The elapsed count is a signed 32-bit difference: a window longer than 2^31
  cycles (about 4.8 s at 450 MHz, idle below about 0.6%) gives a negative value. The large negative readings seen
  just before audio breaks up fit a window of about 9.5 s.
- **Neighbours.** `DM 0xC3B9A` holds the code stored by the fault stop `sw:00124204` (which marks `DM 0xC62E2` and
  halts) [inferred]; `DM 0xC3B9C` is a read-and-clear word returned by `sw:0017484a`, not load-related.

## Heaps

- **`mem_init`** `sw:0017a099` runs on every graph load (type `0x18`; the unused graph-load types `0x01` and `0x19`
  run it too), not only once at start-up. The stock ARM sends `0x18` only at bring-up. [verified offline] It registers
  the 5 audio-buffer pools (below) at `DM 0x9DA20`, then 9 heaps as `{base, end, current}` at `DM 0x9DA2F..0x9DA49`,
  zero-fills each, aligns H2 to 1K words, and takes the root object (`0x25` words from H5, pointer at `DM 0x9DA4A`)
  and its member table (`0x10` words from H3, `DM 0x9DA4B`). So anything a feature keeps in a registered heap is lost
  on a graph load. [inferred]
- **What sizes an instance.** [verified offline] A member record's budget words (Blob 0, [model_db.md](model_db.md))
  give its DM (+13, H0), PM (+14, H1) and SDRAM (+15, H2; a composite's SDRAM base is rounded up to 1K) words and
  the counts below it: composites (+16), objects (+17) and port records (+18). A composite member gets sub-heaps of
  exactly these sizes and its members carve from them (`sw:001796f2`); a primitive gets its DM / PM / SDRAM blocks.

  | Heap | Range (base..end) | Size | Holds |
  |---|---|---|---|
  | H0 | `0x96BA4..0x9BA5F` | `0x4EBB` | instance DM, on-chip block 0 [verified offline] |
  | H1 | `0xE4466..0xE674A` | `0x22E4` | instance PM, on-chip block 3 [verified offline] |
  | H2 | `0x328000..0xED7000` | `0xBAF000` | instance SDRAM [verified offline] |
  | H3 | `0x9BB60..0x9C530` | `0x9D0` | member tables, 16 words per composite [inferred from the sizes] |
  | H4 | `0xB2000..0xB73B8` | `0x53B8` | 8-word render entries [verified offline; matches a live read] |
  | H5 | `0x297318..0x2AF64B` | `0x18333` | 37-word object records [verified offline] |
  | H6 | `0x2AF64C..0x2AF982` | `0x336` | 6-word port records [inferred from the sizes] |
  | H7, H8 | `0x9C530..0x9CFA7`, `0x9CFA8..0x9DA1F` | `0xA77` each | one word per object [inferred from the sizes] |

- **The heaps have no slack.** [verified offline: sizes computed from the root graphs] Each heap is the root
  records' need to the word: H0 and H2 are DSP 0's root exactly, H1 DSP 1's; H3 is 157 x 16, H5 2,679 x 37, H6
  137 x 6; H4, H7 and H8 hold 2,679 objects, DSP 1's 2,678 members plus the root. Shrinking any heap breaks DSP 1's
  graph, and bigger or more blocks have to fit the per-slot budgets instead.
- **Per-slot budgets.** [verified offline] The amp placeholder (member 3 of the amp harness `0x60000D`, class
  `0x6000C9`) allows DM `0x596`, PM `0x1FA`, SDRAM `0x800`, 3 composites, 154 objects and 6 port records. A class
  that needs more than any of these fails to bind. The fx slot budgets are in [model_db.md](model_db.md).
- **Audio buffer pools.** [verified offline] Size table `DM 0x96748`, descriptors `{base, end, current}` at
  `DM 0x9DA20`: one pool per nesting depth 0..4 at `0x96754`, `0x96844`, `0x968E4`, `0x96AC4`, `0x96B84`, holding 15,
  10, 30, 12 and 2 buffers of 16 words. Graphs nest at most 5 deep (a deeper member is refused, -`0x7AC3`). A stereo
  port takes 2 consecutive buffers at its depth.
- **Sub-heaps and pools.** [verified offline] Each object keeps its own copy of the heap entries and a composite's
  members carve sub-heaps from it (`sw:001796f2`). `sw:0017b300` registers 6 more pools at `DM 0xE39FB` over
  `0x12E7CFC..0x135DF2F`, the highest SDRAM address the code uses statically.

## Class registry

- **Two tables, not one.** [verified offline] Entry 2's registry block at `DM 0x200000` is 290 8-word records, but
  only the first 202 (`0x200000..0x20064F`) are primitive classes: `sw:0060b6c1` inserts `0x650` / 8 = `0xCA` records
  (count at `sw:0060b6cf`) into the primitive trie `DM 0x9DA51` (nodes from `0x200910`, insert `sw:0060b7b4`). The
  other 88 (`0x200650..0x20090F`) are registered by app init into a second trie (`DM 0xE3A0D`, pointer
  `DM 0xC7FE9`) with low ids such as `0xA`, `0xB`, `0xD`: the parameter-map node operations [inferred]. Ids such as
  `0x4A`, `0x4E` and `0x50` that earlier notes said to avoid are in this second table, not primitives.
- **A new primitive id** (instead of reusing `0x128`) needs a free record inside the first 202 and the count at
  `sw:0060b6cf` raised; the operation table follows directly, so nothing can be appended. [verified offline]

## DSP SDRAM map

[verified offline unless marked]

| Range (DM) | Use |
|---|---|
| `0x200000..0x20064F` | primitive registry, 202 records |
| `0x200650..0x20090F` | parameter-map operation records, 88 |
| `0x200910..` | registry trie nodes and C data |
| `0x21CD06..0x297317` | graph stream buffer for type `0x18` (exactly stock Blob 0) |
| `0x297318..0x2AF64B` | H5, object records |
| `0x2AF64C..0x2AF981` | H6 |
| `0x2AF982..0x2AFA01` | IR flags, one word per slot |
| `0x2AFA02..0x2EFA01` | IR data, 128 slots x `0x800` words |
| `0x2EFA02..0x2F4201` | ring of the deferred-event queue [verified on a unit: rewritten between reads] |
| `0x2F4202..0x2FFFFF` | not used by anything found (below) |
| `0x300000..0x30DABF` | external VISA code [verified on a unit: unchanged at run time] |
| `0x30DAC0..` | run-time objects from an allocator not yet found, seen up to `0x31260D` [verified on a unit] |
| `0x328000..0xED6FFF` | H2, instance SDRAM |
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
  [verified on a unit]. The objects seen in the live reads just above the external code, from `0x30DAC0`, are the
  NAM build's own: the repo moves the DSP's 37-word object heap there (`stage_model.py`) and the reads were taken on
  a NAM build. On stock firmware nothing is placed there. It is still a candidate until it has been read with a heavy
  preset and after a power cycle.

## Open questions

1. Whether `0x2F4202..0x2FFFFF` stays untouched with a heavy preset and after a power cycle: two reads with the
   DSP memory reader would settle it.
2. Which member-record count draws from which of H3, H4, H6, H7 and H8 (inferred from the sizes): a read of
   `sw:001796f2` against one object record read from a unit.
3. The idle word's scale: the cycles per spin pass (6 is inferred) and the core clock, from a pair of EMUCLK reads
   around a known loop, or from the existing burn-loop data.
4. Whether the NAM kernel tolerates its init's DM[3] / DM[4] writes, the PM[3..12] reset while bypassed and stale
   words above DM `0x90` after a model swap: a kernel test with those three effects added.
5. The values the stereo primitive `0x9C51`'s init (`sw:00616804`) sets (16 and 2 inferred): a read of the setter
   it calls, `sw:00600c78`.
6. Word 0 of notifications (`DM 0xC7EB2`; the ARM expects 0): a read.
7. What the IOP register `0x24A0` bit 0 controls (subs `0x80..0x82`): the ADSP-2146x register map.
8. SDRAM above `0x135DF30`: a read past that range, or the memory chip's part number.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `sw:00124204` | fault_stop | M | Stores the error code, clears DM 0xC74E0..(0x4E0 words), writes markers, loops forever |
| `sw:0012632e` | graph_render | H | Saves the caller's whole register file (sw:1254EB/1255E1), walks the root member table's active render list (+7 base, +8 count) via sw:126373, restores |
| `sw:00126373` | render_list_run | H | DO loop over render-entry pointers (I7 circular, L7 = count): I15=E\[3\], I0=E\[4\], I8=E\[5\], I1=E\[6\], I2=E\[7\], I3=E; CALL (M15,I15) with M15=0 |
| `sw:001263a0` | render_composite (0x8CBE0) | H | Process routine of every composite: pushes loop state and its I1/I2 on the PM stack at DM 0xE387F, runs the child's active list, pops |
| `sw:00126418` | port_in_copy (0x8CC08) | H | In-port member (flag bit2): copies 16 x I8 words from the parent's input (stacked I1) to the member's output I2 |
| `sw:0012645d` | port_out_copy (0x8CC1F) | H | Out-port member (flag bit3): copies 16 x I0 words from the member's input I1 to the parent's output (stacked I2) |
| `sw:001264a2` | wire_copy (0x8CC36) | H | Wire member (flag bit0): copies 16 x I0 words I1 -> I2 |
| `sw:001264e1` | zero_outputs (0x8CC4B) | H | Silence member (flag bit1) and type-0x23 transition: zero-fills 16 x I8 words at I2 (I8 = n_out) |
| `sw:001265b0` | c_process_enter | H | ISA veneer prologue for C process routines: R4=I1 (in), R8=I2 (out), R12=DM(2,I3) (object); saves I7/B7/L7/M15 to DM 0xE3880..0xE3883; C stack DM 0xE3884..0xE3923 |
| `sw:001265dd` | c_process_leave | H | Restores L7/B7/I7/M15 saved by c_process_enter |
| `sw:001267ae` | fdiv | H | Float divide R0 / R1 (RECIPS + Newton steps) |
| `sw:0012a04e` | prim822_process | H | 0x822's ISA kernel (process 0x8E01A); uses DM 0xE3FC8 / 0xE3FD4 as scratch |
| `sw:0012c088` | prim9c51_process | H | Primitive 0x9C51 (stock stereo \[0,1>0,1\], registry 0x2005C8) process 0x8EAD8: veneer -> C sw:17BFB7 |
| `sw:0012c679` | thread_create | M | (tcb R4, entry R8, prio R12): used for the frame thread (177D2D, tcb DM 0xC74A3) and the host message thread (1780A8, from sw:60B534) |
| `sw:0017461e` | dsp_main | H | Start-up calls (app init 60B846; last, sw:124405 clears FLAGS bit 6, a flag pin), then the background idle-measurement loop at sw:17470C |
| `sw:00177d1d` | audio_dma_cb | M | Callback registered by sw:60B27E: posts semaphore DM 0xC74D4 that the frame thread (sw:177D2D) pends on |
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
| `sw:00178e9e` | graph_parse | H | (see the note) |
| `sw:001792c5` | obj_bind_primitive | H | Looks the type up in trie DM 0x9DA51; obj\[0x1F..0x22\] = record +1..+4 (0 -> no-op sw:1792BF), obj\[0x23\] = +5 (process); calls obj\[0x1F\](obj). Composite ids go to ... |
| `sw:00179393` | obj_refresh_entries | H | For every parent render entry holding this object: routine = obj\[0x23\], I0/I8 = obj DM/PM base (0 if empty); composites get 0x8CBE0 |
| `sw:001794d2` | composite_rebuild_list | H | Builds the next active render list from enabled members (sw:1790C7), swaps it in under mutex DM 0x9DA73; calls obj\[0x21\] (reset hook) for each disabled primitive member |
| `sw:00179615` | obj_instantiate_composite | H | Marks composite (obj\[0x1B\] bit0), resets each sub-heap cursor to its base, clears only the H5 record range, builds members (1796F2) and the render list (1794D2) ... |
| `sw:001796f2` | obj_instantiate_members | M | Carves the object's member table, per-member words, 37-word records, 8-word entries and 6 words per port from the object's heap copies with an end check; mapping to ... |
| `sw:00179dd8` | obj_route_member | H | Corrected: if member b is an empty placeholder (type 0) with a's n_in/n_out, b's entry gets zero_outputs, then b's entry object = a's object and its entries are ... |
| `sw:00179ff2` | obj_walk_f2 | M | Recursive walk calling obj\[0x20\] (registry +2) on primitives; called from sw:179EAC (from api_reinstantiate and sw:17B9D8) |
| `sw:0017a099` | mem_init | H | Registers 5 small pools 0x96754..0x96BA4 (table DM 0x96748: 5 bases, 5 sizes) at DM 0x9DA20, then 9 heaps {base,end,cur} at DM 0x9DA2F..0x9DA49, zero-fills each ... |
| `sw:0017a3e1` | id_trie_lookup | H | 16-way nibble trie lookup (table, id) -> record pointer; used for primitives (DM 0x9DA51) and ops (DM 0xC7FE9) |
| `sw:0017b300` | sdram_pools_init | H | Clears and registers 6 more SDRAM pools at DM 0xE39FB.. ({base,end,cur}): 0x12E7D2A..0x135DF30 (+0x2E words at 0x12E7CFC); highest statically used SDRAM address 0x135DF2F |
| `sw:0017bb1a` | api_apply_class_blob | H | First check: blob word 0 must be 3 (else error); then flag bits of word 1 select the relocation pass |
| `sw:0060b6c1` | prim_registry_init | H | Inits trie DM 0x9DA51 (nodes from 0x200910) and inserts the first 0xCA = 202 records at 0x200000 (count at sw:60B6CF: R2 = 0x650), then mem_init |
| `sw:0060b7b4` | id_trie_insert | H | Inserts (id, record) into a nibble trie, allocating 0x20-word nodes |
| `sw:00613387` | prim822_set_param | H | Stomp 0x611DDD role (registry +4, obj\[0x22\]): (pid, valueptr, obj): pid 5..0x90 -> DM\[pid\], DM\[3\]=1; pid 2..4 -> DM\[0..2\] (+PM\[0..2\] when DM 0xC74A0 set); pid ... |
| `sw:0061343a` | prim822_init | H | Stomp 0x611E90 role. Clears DM\[0..0x90\], PM\[0..0xC\] (fixed sizes), DM\[3\]=1, DM\[4\]=0, and global scratch DM 0xE3FC8 (12) and 0xE3FD4 (10) |
| `sw:0061349e` | prim822_reset | H | Stomp 0x611EF4 role (registry +3, obj\[0x21\]). Clears PM\[3..12\]; called while the member is disabled at each list rebuild |
