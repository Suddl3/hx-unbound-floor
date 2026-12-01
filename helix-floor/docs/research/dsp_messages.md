# ARM->DSP messages and the IR path

This note covers how the Floor's ARM main program sends messages to the two SHARC DSPs, what each message type that
stock code sends does, and how a User IR travels from the ARM into DSP memory. It applies to firmware 3.80.0 only.
ARM addresses are in Entry 0 (the ARM main program): the kernel and DSP link driver sit in local SRAM (`0x1000xxxx`)
and the app sits in SDRAM (`0x28xxxxxx`). ARM code is Thumb, so the addresses here are even; add 1 to call one. DSP
addresses are SHARC addresses in Entry 2, which both SHARCs boot. DSP code addresses are short-word (`sw:`) addresses
of the VISA code; DSP data addresses (`DM`) are normal-word (32-bit) data-memory addresses. The DSP's side of the
messages (message loop, slot tables, heaps, memory map) is in [dsp_core.md](dsp_core.md); the ARM's block and routing
layer that produces most of the messages is in [dsp_flow.md](dsp_flow.md). Every message type below was checked on
both sides on 2026-12-01.

## At a glance

How the ARM loads a model or harness class into a DSP slot (the resource cache on the DSP is managed by the ARM):

```mermaid
sequenceDiagram
    participant APP as appDsp (ARM)
    participant K as DSP manager (ARM kernel)
    participant D as DSP
    APP->>K: load class into slot 0x1000caf8
    K->>K: cache lookup 0x10011428
    alt cache hit
        K->>D: type 0x13 {slot, key, offset, size}
    else miss, room in the cache
        K->>D: type 0x11 {key, offset, size} + blob, port corked
        K->>D: type 0x13 {slot, key, offset, size}
    else no room
        K->>D: type 0x03 {slot} + blob, port corked
    end
    K->>D: type 0x04, one per composite member
    D-->>K: a reply to every message
```

## Key facts

- **Layers.** [verified offline] App code calls thin wrappers at `0x28116710..0x2811684c`. These go through
  the veneer table at `0x281566e0..` into the kernel's DSP manager (`0x1000ca1c..0x1000e200`). The manager
  has one control client per DSP; its vtable at `0x1000f1c8` has 28 slots, one send method per message type plus
  receive and cork. Each client writes to a link channel: `0x110` for DSP 0, `0x210` for DSP 1. Per-DSP contexts
  are at `0x28156d28` (DSP 0) and `0x281611d0` (DSP 1), `0xA4A8` bytes each.
- **Message framing.** [verified offline] Every ARM->DSP message starts with two header words. Word 0 is
  `type << 24 | length in words`. Word 1 (w1) is a reply token, or -1 / -2 (see "Replies"). The payload follows.
  Stock code sends 16 types: `03 04 05 08 0E 0F 10 11 12 13 18 21 22 23 27 28`. The other client methods have no
  stock caller; what the DSP does with the unused types `02 06 07 09 0A 0B 20` is in [dsp_core.md](dsp_core.md).
- **What each type does** [verified offline, both sides, unless marked]:

  | Type | Payload after the header | What it does |
  |---|---|---|
  | `0x03` | `{slot}` + class blob | load a model or harness class into an existing slot, blob in the message |
  | `0x04` | `{parent slot, member index (1-based), new slot}` | give one member of a loaded composite its own slot id; one message per member |
  | `0x05` | `{slot, param}` + value | set one parameter; every blob value (tag 6) goes this way |
  | `0x08` | `{slot, param}` | read one parameter (sync, the reply carries the value) |
  | `0x0E` | `{slot, output id, key}` | subscribe to a slot output (meters, looper state and so on) |
  | `0x0F` | `{slot}` | drop every subscription of that slot |
  | `0x10` | none | resource-cache size query (sync) |
  | `0x11` | `{key, offset, size}` + blob | write a blob into the resource cache |
  | `0x12` | `{key, offset, size}` | cache entry freed (the DSP only acknowledges) |
  | `0x13` | `{slot, key, offset, size}` | as `0x03`, with the blob taken from the cache |
  | `0x18` | `{dsp + 1, root slot}` + graph stream | load the root graph at bring-up |
  | `0x21` | `{sub}` + value | sub-command (see below) |
  | `0x22` | `{0}` | handshake at bring-up (sync; the DSP replies 3 words, the ARM ignores them) |
  | `0x23` | `{parent, source member, routing member}` | bind a routing position (pre / upper / lower / post) to a block's fx harness |
  | `0x27` | `{old key, offset, size, new key, offset, size}` | move a cache entry inside the cache (compaction) |
  | `0x28` | `{n}` + n x `{slot, param, value}` | batched parameter set |

- **Parameters.** [verified offline] A knob change is queued as a 12-byte `{slot, param, value}` entry, up to `0x360`
  per DSP (batch begin `0x1000cf24`, multi-set `0x1000dc08`, batch end `0x1000cf34`), and goes out as one `0x28`, or
  as `0x05` for a single or blob value. `0x08` (`0x1000defc`) is the only parameter read; the ARM's own read-back
  uses its cached records, not the DSP.
- **Slots and members.** [verified offline] The ARM keeps one 0x28-byte node per DSP slot (a pool of `0x200` per
  DSP; details in [dsp_flow.md](dsp_flow.md)). A slot's key in subscriptions and notifications is `id | gen << 16`,
  where gen counts loads. After a class load, `0x1000ca1c` / `0x10010430` send one `0x04` (w1 = -2) per member of
  the new composite, skipping members with a single "no asset" option; the member index is word 4 of the member's
  Entry 4 group record. The DSP creates nothing for `0x04`: it registers an already-built member object under the new
  slot id. `0x23` comes from `0x1000d904` (wrapper `0x281167b4`); both slots must share a parent. `0x0F` is sent by
  `0x1000fcb8` before a reload and on meter teardown; removing a single subscription (`0x1000d788`) sends nothing.
- **Replies.** [verified offline] The DSP answers every message with `{w1 of the message, status, data...}`; a
  negative status is an error (codes in [dsp_core.md](dsp_core.md)). On the ARM, each DSP has a receive thread
  (`0x1000cc74`); every frame starts with `{kind, n_words}`:
  - kind = a token: the reply to a sync request (`0x08`, `0x10`, `0x22`); `0x1001071c` wakes the waiter, copies the
    data and returns the status. Tokens come from `0x100106d0` and never take 0, -1 or -2.
  - kind -2: the reply to a message sent with w1 = -2 (`0x03`, `0x04`, `0x12`, `0x13`, `0x18`, `0x23`); a
    negative status is logged.
  - kind -1: the reply to a message sent with w1 = -1 (`0x05`, `0x0E`, `0x0F`, `0x21`, `0x28`); dropped.
  - kind 0: a notification (meter or watched-output values), routed by the slot key to the subscriptions.
  So nothing the ARM sends is unanswered, but only sync requests wait for their answer.
- **The send-port "cork" (hold).** [verified offline] `0x1001068c` corks or uncorks one DSP's send port: through
  the client's vtable (`0x1000e324`) and the callback `0x1000f238` it clears or sets the port's send-enable bit
  (`0x2810bca0`) and stores the state at ctx+`0xA4A0` (read by `0x100106b8`). While corked, messages wait in the ARM's
  send queue; uncorking flushes them. It holds the ARM's port, not the DSP. `0x100106c4` is a non-blocking flush,
  run after every un-batched send unless corked; a sync wait (`0x10010910`) uncorks and flushes first.
  `0x1000ceec` (veneer `0x28156c88`) corks both ports. Used around `0x03` and `0x11` blob uploads and around bulk
  preset updates (`0x28125fa4`).
- **Bring-up.** [verified offline] After the links are attached, `0x1000e298` (called at `0x28115890`) starts each
  DSP's receive thread and resets its resource cache; then each DSP gets the `0x22` handshake (`0x1000e034`) and the
  `0x18` root graph (`0x1000e0c0`).

## The resource cache

- **ARM side.** [verified offline] Each DSP context holds a cache record at ctx+`0x5484` (set up by `0x100112d8`):
  the context, capacity in words (+4), maximum entries (+8), 16-byte entries `{key, key, offset, size in words}` from
  +0xC, a sorted index (+0x400C), the count (+0x500C), a valid flag (+0x5010) and a mutex (+0x5014). The DSP holds only
  the memory; all bookkeeping is on the ARM.
- **Reset and size.** [verified offline] `0x1001130c` sends `0x12` for every entry, sets the count to 0 and asks
  `0x10`; the DSP replies `{-1, 0x400000}`, so the ARM caps the entries at `0x400` and the capacity at `0x400000`
  words. Run at bring-up from `0x1000e298`.
- **Class load** (`0x1000caf8`). [verified offline] Lookup `0x10011428` (takes the cache mutex, binary search; 0
  invalid, 1 miss, 2 hit; unlock `0x100114d8`):
  - hit: `0x13` from `0x100103a4`;
  - miss with room: `0x100114e4` frees the old entry (`0x12`), compacts the entries after it with `0x27` moves,
    appends, sends `0x11` with the port corked, then `0x13`;
  - no room: `0x03` from `0x100102fc`, the blob sent in the message, the port corked around it.
  Then the slot's generation goes up and the members get their slots (`0x04`). Before a reload, `0x100102fc` and
  `0x100103a4` free the slot's child nodes and send `0x0F` for any that were subscribed.
- **DSP side.** [verified offline] `0x03` and `0x13` end in the same loader: the blob is staged at `DM 0xED9000`
  (at most `0xD4FB` words; `0x13` copies it there from the cache), applied to the slot's existing object, and the
  slot's ready flag is cleared during the load and set after. The cache memory is `DM 0xEE64FC`, `0x400000` words:
  `0x11` writes into it (its key is not used by the DSP), `0x27` moves a range inside it (overlap-safe), `0x12` is
  read and acknowledged with status 0.

## Type 0x21 sub-commands

- **Send API.** [verified offline] The call is `0x281567b0(dsp, sub, value*)`, a veneer to the kernel at
  `0x1000dfa0`; the app-level wrapper is `0x281167dc`. `dsp` is 0 or 1 (anything above 1 returns -4). `value` is a
  tagged value `{u8 tag, ...}`: tags 1 (bool), 2 (int), 3 (float), 5, 7, 8 and 9 are 4-byte scalars held inline; tag
  4 is a string and tag 6 a blob, both by pointer: `{u8 6, ptr buf}`, where `buf[0]` is the payload length in words
  minus 1, and the kernel sends `(buf[0]+1)*4` bytes. On the wire: `{0x21000000 | len_words, 0xFFFFFFFF}`, one word
  `sub`, the payload. The kernel takes no lock, so callers must: the IR sender takes `0x2818f8b8`, then `0x2818f8b0`.
- **DSP dispatch.** [verified offline] The type `0x21` handler `sw:00178adb` sends `0xF0` and `0xF1` to their own
  branches, subs `0x0F..0x12` through a table at `DM 0xC7EEB` (index sub - `0x0F`) and `0x80..0x84` through
  `DM 0xC7EEF`; any other sub gets status -3. Stock code sends seven: `0x0F 0x10 0x11 0x12 0x84 0xF0 0xF1`.

  | Sub | ARM side | DSP side | Tag |
  |---|---|---|---|
  | `0x0F` | `0x28125be4`, refcounted per DSP (flow +`0x1687A`), set for the length of a bulk preset update `0x28125fa4` | `sw:00178e39`: `DM 0xC74A0` = value | verified offline |
  | `0x10` | `0x28125af4` via `0x28148154`, both DSPs, only when Tap Tempo Pitch is Transparent (setting `0x41`): the tempo-change bracket the repo's clk_stop fix uses | `sw:00178e56`: non-zero sets `DM 0xC74A1` (read by a ramp kernel), zero posts a deferred event | verified offline |
  | `0x11` | `0x28125b88` via `0x281481d0`, value 0, both DSPs, on every tap (both branches of `0x280dd7c8`) | `sw:00178e85`: posts a deferred event | ARM verified offline, DSP inferred |
  | `0x12` | `0x28125ea8` via `0x2814a620`, both DSPs, from the preset rebuild pass `0x28106fe8`: 0 before, 1 after | `sw:00178e8f`: `DM 0xC74A2` = value (boot default 1) | verified offline |
  | `0x80..0x82` | not sent | set / clear bit 0 of IOP register `0x24A0`; `0x82` also toggles bit 0 of `DM 0xC7360` | inferred |
  | `0x83` | not sent | unsupported (-3) | verified offline |
  | `0x84` | `0x2813c5e0` (global DSP setting ids `0x0E..0x10`), both DSPs | `sw:00178e2e`: tempo / BPM to `DM 0xC7FFF`, posts a deferred event | verified offline |
  | `0xF0` / `0xF1` | the IR store (below) | IR load / IR clear | verified offline |

- **What the flags do** [inferred]. `DM 0xC74A0` (sub `0x0F`): several DSP kernels read it to cut smoothing or decay
  while it is set (smoothing ramps jump to their target, feedback / decay coefficients are zeroed); it does not mute
  the output. `DM 0xC74A2` (sub `0x12`): while it is 0 the DSP's frame loop takes a different path (the graph
  renderer and some event dispatch are skipped). The flags themselves are verified offline; the audible effects
  are not.

## The IR path

```mermaid
sequenceDiagram
    participant PC as HX Edit (PC)
    participant ARM as Main program (ARM)
    participant D0 as DSP 0
    participant D1 as DSP 1
    PC->>ARM: editor command 0x09, IR import (in pieces)
    ARM->>ARM: IR store write 0x2809bf18 (the slot's file on the eMMC)
    ARM->>ARM: send 0x2809be54(slot): a slot past 127 is refused (-46)
    ARM->>D0: type 0x21, sub 0xF0 {6, buffer 0x2819323c} via 0x281567b0
    ARM->>D1: the same message
    D0->>D0: type 0x21 handler, IR load sw:0017a459 (slot >= 128 refused)
    D1->>D1: the same
    Note over ARM,D1: at every boot the loop 0x2809c0d0 sends all 128 slots this way, and a delete sends 0xF1 {2, slot}
```

- **IR load (sub 0xF0).** The payload is a 4-word header `{n*ch+3, slot, n, ch}`, then the `n*ch` sample
  words. `slot` counts from 0 and `n` is the sample count per channel. The ARM stages this header and the
  samples in its global buffer `0x2819323c`. The sample count is `0x200`, `0x400` or `0x800`, picked by the
  length class (size table `0x2809c2c0`). [verified on a unit: found from a marker IR and SDRAM dumps taken
  before and after an import]
- **IR clear (sub 0xF1).** The payload is one int, the slot (counting from 0). One slot is cleared by
  `0x2809bb74`; all 128 slots on both DSPs by `0x2809b824`. [verified offline]
- **Both DSPs.** [verified on a unit] The IR sender `0x2809be54` sends the same message to DSP 0 and then
  to DSP 1. It's called by the IR import (`0x2809bf18`) and by the boot loop over all 128 slots
  (`0x2809c0d0`). A small RAM-only stub sent a NAM capture through the same veneer to both DSPs under the
  same locks, and a NAM block played it. The ARM's IR store was untouched.
- **ARM slot bound.** [verified offline] `0x2809be54` refuses any slot above 127 and returns -46 without
  sending. The name -> slot lookup `0x2809baa0`, the delete `0x2809bb74`, the clear-all `0x2809b824` and the boot
  load `0x2809c0d0` use the same 128 limit.
- **DSP slot bound.** [verified on a unit] The DSP's IR load refuses a slot of 128 or more with -46. It
  also refuses `n > 0x800` [verified offline]. On the unit, a capture sent as slot 128 could not be played. A test
  played slot 1 after the send and it stayed silent, so slot 128 doesn't wrap round to slot 0.
- **DSP IR functions.** [verified offline] Load `sw:0017a459` (called as `0x17a457`), slot pointer `sw:0017a4a9`,
  clear `sw:0017a4d8`, init `sw:0017a517` (run from the reset code).
  - Slot `s` uses `0x800` words at `DM 0x2AFA02 + s*0x800`. The samples are stored from the top of the slot
    downwards, and the unused words are zeroed.
  - A per-slot flag word at `DM 0x2AF982 + s` is set on load and cleared on clear.
  - A read-back of slot index 127 (`DM 0x2EF202`, `0x800` words) after a load matched bit for bit. [verified
    on a unit]
  - The IR area ends at `DM 0x2EFA02`; what follows it is in [dsp_core.md](dsp_core.md).
- **What a NAM-load message would need.** [inferred]
  - ARM side: reuse the send API with a new sub-command (for example `0xF2`) and a tag-6 blob. Send it to
    both DSPs under the same locks as the IR sender. No kernel change is needed.
  - DSP side: a new branch in the `0x21` handler (the unknown subs get -3 today), plus a destination region outside
    the IR slots.
  - Size: the stock IR path already sends messages of up to `0x804` words. Anything bigger than the `0x1000`-word
    value buffer has to be chunked, for example `{id, offset, n, data}` per message.
  - Alternative: a tag-6 blob parameter (type `0x05`) on the NAM block, as the cab-IR path `0x2813eff0` does with a
    `0x400`-sample IR. That gives delivery per block, but it has to fit in one message.
  - Not the resource cache: the ARM manages that memory and compacts it with `0x27` moves, so a feature can't keep
    data there without going through the ARM's cache code.
  - Keep the 128-slot IR machinery as it is. The NAM block's current capture select is the IR `Index`
    parameter (1..128), so it shares the User IR slots.

## Open questions

1. The purpose of sub-command `0x11` (sent on every tap) and of the deferred events posted by subs `0x10` and
   `0x11`: a read of the DSP's deferred-event ring (see [dsp_core.md](dsp_core.md)) around a tap would settle it.
2. The audible effect of subs `0x0F` and `0x12`: a read of `DM 0xC74A0..0xC74A2` during a preset change, with an
   audio capture of the change.
3. What `DM 0xC74A1` (sub `0x10`) controls in the ramp kernel: the same read during a tempo change with Tap Tempo
   Pitch set to Transparent.
4. The first word of the `0x22` reply (`DM 0xC7EA1`, the DSP's block counter) is ignored by the ARM; whether anything
   else uses it: a live read-only query that keeps the reply.
5. Who registers the asynchronous reply listeners in the DSP context (ctx+`0x24C`). No direct writer has been found.
6. Where the UI fills a `dynamicList` parameter (the IR names). A NAM select parameter with its own list
   needs this.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x1000ca1c` | dspSlot_createMembers | H | for each member record of the model (m\[5\] records at m\[9\], = group records) skip single-option NO_ASSET members (model m\[4\]==2), collect up to 12 and call 10010430 |
| `0x1000caf8` | dspSlot_instantiate | H | confirmed: cache hit -> 0x13; miss+room -> upload then 0x13; no room -> 0x03 direct; then gen++ and createMembers |
| `0x1000cc74` | dspMgr_rxThread | H | per-DSP receive loop: kind 0 notification, -2 error, else reply token + listeners at ctx+0x24c |
| `0x1000ceec` | dspMgr_setCork | H | dspCtx_setCork on both contexts (0x28156d28, 0x281611d0); veneer 28156c88; used by appDsp_bulkUpdate 28125fa4 |
| `0x1000cf24` | dspMgr_batchBegin | H | ++batch depth |
| `0x1000cf34` | dspMgr_batchEnd | H | --depth; at 0 flush queued params per DSP as type 0x28 |
| `0x1000d788` | dspSlot_unsubscribeOne | H | tail-jump (b.w) to 1000fc7c: unlink one subscription node from its slot list under the ctx lock; sends NOTHING to the DSP |
| `0x1000d904` | dspSlot_bindPosition | H | (dst position slot, src slot) must share a parent; sends 0x23 {parentId, src group w4, dst group w4} w1=-2; DSP binds the position member to the src object |
| `0x1000dc08` | dspMgr_setParams | M | partly read (cork/flush calls seen); unchanged |
| `0x1000defc` | dspMgr_getParamSync | H | token=allocToken; prepareWait(value*); client vt+0x20 = type 0x08 {slot,param} w1=token; tail-calls waitReply |
| `0x1000dfa0` | dspMgr_sendCmd | M | veneer 0x281567b0 -> 0x1000dfa1 confirmed; emulated irStore_sendToDsp calls it (dsp 0 then 1, 0xf0, {u8 6, ptr 0x2819323c}) with block {n+3, slot, n, count}; callee body ... |
| `0x1000e034` | dspMgr_handshake | H | token, prepareWait(null), type 0x22 {0} w1=token, waitReply; DSP answers 3 words which the ARM discards |
| `0x1000e0c0` | dspMgr_loadRootGraph | H | type 0x18 + Entry 5 blob 0 into new root slot; veneer 281569c8 |
| `0x1000e200` | dspMgr_init | H | dspRes_init (Entry 5), both contexts, rx tasks prio 0x41; veneer 28156a48 |
| `0x1000e298` | dspMgr_startRx | H | bring-up after link attach (0x28115890): task_start(rx task DSP0) + dspResCache_reset(DSP0 cache), same for DSP1; task handles at 0x1000e31c\[2\] (init -1) |
| `0x1000e324` | dspCtl_setCork | H | client vt+0x54: if client+8 callback set, tail-call it (cb 1000f238 -> port tx enable = !arg) |
| `0x1000f1c8` | dspCtl_vtable | H | data: 28-entry vtable |
| `0x1000f238` | dspCtl_corkCallback | H | r1=(arg==0); MsgStreamPort_2810bca0(client+0xc, r1) |
| `0x1000fcb8` | dspSlot_clearSubscriptions | H | if slot+0x18 list non-empty send 0x0F {slotId}; list=0 |
| `0x100102fc` | dspSlot_loadBlob | H | free all child nodes (0x0F for subscribed ones), 0x0F on the slot if subscribed, cork, type 0x03 {slot}+blob (w1=-2), uncork |
| `0x100103a4` | dspSlot_loadFromCache | H | same child teardown, then type 0x13 {slot,key,offset,size} w1=-2 |
| `0x10010430` | dspSlot_createChildren | H | per member: take a node from the 0x200 pool, node{ctx,id,parent,group,model,...}; type 0x04 {parentId, memberIdx(group w4), newId} w1=-2 |
| `0x1001068c` | dspCtx_setCork | H | port 'cork': client vt+0x54(on) -> cb 1000f238 -> MsgStreamPort 2810bca0(port, !on) clears/sets the tx-enable bit (+0x1c6 bit1); stores on at ctx+0xa4a0; on==0 also ... |
| `0x100106b8` | dspCtx_isCorked | H | returns u8 ctx+0xa4a0 |
| `0x100106c4` | dspCtx_flush | H | port(ctx+0x1c) vt\[3\](port,0) = non-blocking flush (schedules tx task if data queued); called after every un-batched send unless corked |
| `0x100106d0` | dspCtx_allocToken | H | ctx+0x47c counter; skips 0,-1,-2 and tokens in use (listeners ctx+0x24c, waiters ctx+0x478) |
| `0x1001071c` | dspCtx_deliverReply | H | finds waiter by token; negative status logged; copies data by tag or into buffer; signals sem |
| `0x10010910` | dspCtx_waitReply | H | uncorks+flushes the port, waits on the waiter sem, unlinks, returns status |
| `0x100112d8` | dspResCache_init | H | cache{+0 ctx, +4 capacity words, +8 max entries, +0xc.. 16-B entries {key,key,offset,sizeWords}, +0x400c sorted index, +0x500c count, +0x5010 valid, +0x5014 mutex} |
| `0x1001130c` | dspResCache_reset | H | under cache lock: if valid, type 0x12 for every entry; count=0; sync type 0x10 (token) -> reply {maxEntries, capacityWords}; cache+8=min(maxEntries,0x400) ... |
| `0x10011428` | dspResCache_lookupLocked | H | takes the cache mutex (left held) and bsearches key; status 0 invalid, 1 miss, 2 hit {key,offset,size} |
| `0x100114d8` | dspResCache_unlock | H | unlocks cache mutex (pairs with 10011428) |
| `0x100114e4` | dspResCache_upload | H | free old entry (0x12), compact later entries with 0x27 moves, append if room (count<max, words free), send 0x11 {key,off,size}+blob with port corked |
| `0x2809b824` | ir_clearAll | H | DSP msg 0xf1 per slot, reformat store |
| `0x2809baa0` | ir_findSlotById | H | (idString) -> slot1 or -1 |
| `0x2809bb74` | ir_deleteSlot | H | (slot0) |
| `0x2809be54` | ir_sendSlotToDsps | H | DSP msg 0xf0 to both DSPs |
| `0x2809bf18` | irStore_write | H | emulated import: copy 1 first (seq 1), MD5 correct; wrong checksum -> raise -3, nothing written, returns 0 |
| `0x2809c0d0` | ir_loadAll | H | boot: fills RAM table 0x2818f8c0 (128 x 0x70) |
| `0x280dd7c8` | tapTempo_onTap | H | tap: interval from micros, >1714286 us restarts; average of up to the last 8; BPM=60e6/avg clamped 40..240; setting 16 (Tempo Select<2) or 15 (Global) via 0x28150914(src ... |
| `0x28116710` | appDspIf_getRootSlot | H | -> 1000e1ac |
| `0x281167b4` | appDspIf_bindPosition | H | veneer -> 1000d904 |
| `0x281167dc` | appDspIf_sendCommand | H | -> 1000dfa0 (type 0x21) |
| `0x2811684c` | appDspIf_getParamRecord | M | -> 10010da8 |
| `0x28125af4` | appDsp_sendTempoBracket | M | sub 0x10, setting 0x41 gate; DSP: nonzero -> DM 0xc74a1 flag, zero -> 0x17b537 |
| `0x28125b88` | appDsp_sendTapEvent | M | sub 0x11 {int 0} under appDsp lock; DSP side calls 0x17b57d |
| `0x28125be4` | appDsp_sendSnapFlag | M | sub 0x0F refcounted per DSP (+0x1687a); DSP stores at DM 0xc74a0, read by smoothers (jump to target while set) |
| `0x28125ea8` | appDsp_sendSub12 | M | sub 0x12 {int (arg==0)}; DSP stores it at DM 0xc74a2 (gates event dispatch 0x183946 and a call in 0x177d2d) |
| `0x28125fa4` | appDsp_bulkUpdate | H | begin: mute roots, cork both ports, sub 0x0F=1, clear all blocks, flush, cork, batch begin; end: batch end, sub 0x0F=0, ... |
| `0x2813c5e0` | helixCoreInt_setGlobalDspSetting | M | ids 0xe/0xf/0x10 -> sub 0x84 (tempo) to both DSPs |
| `0x2813eff0` | helixCoreInt_sendCabIr | M | builds 0x400-sample cab IR, sends as tag-6 param |
| `0x28148154` | helixCoreExt_tempoBracket | M | (repo name BRACKET) |
| `0x281481d0` | helixCoreExt_sendTapEvent | M | sends sub 0x11 to both DSPs; called on every tap from 280dd7c8 (both branches) |
| `0x2814a620` | helixCoreExt_setSub12 | M | both DSPs; preset 'Rebuilding Preset' pass 28106fe8 sends 0 before and 1 after |
| `0x281567b0` | veneer_dspMgr_sendCmd | H |  |
| `0x2818f8b8` | g_irMutex | H | IR table mutex |
| `sw:00178adb` | msg21_subcmd | H | {sub} + value (0xF0 uses a 0x1000-word buffer): subs 0x0F..0x12 via DM 0xC7EEB (index sub-0x0F), 0x80..0x84 via DM 0xC7EEF, 0xF0 IR load, 0xF1 IR clear, others -3 |
| `sw:00178e2e` | sub84_set_tempo | H | DM 0xC7FFF = value; posts deferred event {4,0,1} on the queue at 0xE3CA4 |
| `sw:00178e39` | sub0f_set_kill_flag | M | DM 0xC74A0 = value (under the API lock). Seven ISA audio kernels (e.g. 0x126E89, 0x129733) zero a feedback/decay coefficient or state while it is non-zero: tails are ... |
| `sw:00178e56` | sub10_tempo_bracket | M | value!=0: DM 0xC74A1 = 1 (read by ISA kernel at 0x127699, keeps the sign of a ramp step); value==0: posts deferred event {4,0,2} |
| `sw:00178e85` | sub11_post_event4 | M | Posts deferred event {4,0,4} (api_tempo_reset) |
| `sw:00178e8f` | sub12_graph_run_enable | M | DM 0xC74A2 = value. The audio frame loop (177D2D) runs graph_render (12632E) only while it is non-zero, otherwise an alternate path (174DBC/174BC9); boot default 1 (set ... |
