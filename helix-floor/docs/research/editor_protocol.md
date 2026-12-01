# Editor (USB) protocol

This note covers how HX Edit and the repo's host tools talk to the Floor over USB, as the Floor's main program
handles it: Entry 0 of firmware 3.80.0, both the small M0 USB core (`0x2000xxxx`) and the M4 application
(`0x28xxxxxx`). Code is Thumb, so code addresses here are even; add 1 to call one. RAM addresses are given as they
are. FINDINGS.md (2026-11-13/14) already has the table address, the free ids, the reply helpers and the 512-byte
limit. This note adds the layers, the services, the dispatch and wire rules, and what the stock command groups do.
The 2026-12-01 pass read the handlers and emulated the command registration and 15 validators; it corrects several
earlier command names (see "Corrected names").

## At a glance

```mermaid
flowchart TD
    usb["USB vendor bulk on the M0 core<br/>(OUT 0x01 / IN 0x81, 512-byte packets)"] --> ipc["inter-core IPC channel 3<br/>(at most 512 bytes a message)"]
    ipc --> router["message router 0x28109f84<br/>(8-byte header, narrowest mask wins)"]
    router --> stream["stream layer<br/>(SYN / FIN / DATA, sequence per direction)"]
    stream --> svc{"service chosen by the first message<br/>(any service opens on 0xED or 0xEF)"}
    svc -->|"6 editor, usually port 0xED, 512-byte pieces"| disp["dispatcher 0x280ee2a8<br/>(table 0x281c927c, 20-byte entries)"]
    svc -->|"2 librarian, usually port 0xEF, 1024-byte pieces"| disp
    svc -->|"0 debug log, 1 file manager, 5 identity"| other["own handlers, no command table"]
    disp --> val["validator (+4): runs first,<br/>a negative result = error reply"]
    val --> sync["sync handler (+8): replies itself"]
    val --> async["async handler (+0xC): queued, status 1 now"]
    async --> worker["the Requests worker 0x280e9888<br/>(the result later on the notify stream)"]
```

## Key facts

- **Layers.** [verified offline] The M0 runs the USB vendor bulk interface (OUT endpoint 0x01, IN 0x81, 512-byte
  packets; init `0x2000388c`). It passes every OUT buffer unchanged to the M4 over inter-core IPC channel 3
  (header `{u16 chan, u16 type, u32 len}`, at most 512 bytes per message; M4 receiver `0x2810f3cc`). On the M4, a
  message router (`0x28109f84`) feeds a stream layer, and the streams feed the services. No layer has a checksum;
  the only one on this path is the IR sample sum (below).
- **Router and stream framing.** [verified offline] A USB transfer holds one or more messages, each padded to 4
  bytes, each with an 8-byte header of two LE words. Word 0 = type (bits 28-31), version (bits 26-27), length
  (bits 0-15). Word 1 = `{u16 src, u16 dst}`. A message goes to the port whose address matches `dst` under its mask
  (the narrowest mask wins). A SYN's MTU is clamped to the port's MTU. [verified on a unit] The stream layer (flags
  SYN, FIN, DATA, WIN, heartbeat, heartbeat request; an 8-bit sequence per direction) is as hx_ctl.py implements
  it, and hx_ctl works against units. The firmware side was not traced flag by flag. The heartbeat timeout is 4 s.
- **Ports.** [verified offline] Stream ports: 0xED (editor server, object `0x281bb7d0`), 0xEF (multiplexer,
  `0x281bbcdc`), 0xF0 (notify, `0x281c66d0`). The first message on a stream selects a service: one body byte, 6 at
  most (`0x280e9014`); the reply echoes that byte, or a service's open hook answers instead.
- **Any service opens on either port.** [inferred] Each server has a service-allow mask (`server+0x1e8`, checked in
  the session `0x280e9b3c`), but no code writes it and the server objects are zero-initialised RAM, so the mask is
  0 and any service 0-6 can be opened on 0xED or 0xEF. This rests on finding no writer; opening service 5 on 0xED
  would confirm it.
- **Services.**
  - 6 = editor and 2 = librarian. [verified offline] They share one dispatcher (`0x280ee2a8`) and one command
    table, so every command id works on both. Only the piece size differs (512 bytes on the editor, 1024 on the
    librarian).
  - 4 = notify. [verified offline] The stream that selects it receives async completions; data sent on it is
    ignored (`0x280eb594`).
  - 3. [verified offline] Its open hook (`0x280e9374`) accepts only service 3 (else -3). [inferred] The updater.
  - 5 = identity. [verified offline] Selecting it returns a 24-byte reply at once (`0x280e9174`): u8 5, the
    NUL-terminated string "P21", a u32 read from `0x282c5808` at +0xC, u32 0x03800020 at +0x10 and u32 0x07D01F5E
    at +0x14. Later data on the stream is read and ignored (`0x280e916c`).
  - 1 = file manager. [verified offline] A byte-command file manager over the store registry (`0x280eac14`; its
    commands 0 and 1 are `0x280ea880` and `0x280ea1bc`). [inferred] The commands list the stores, open a file, read
    or write it in chunks, close it, and report sizes and flash geometry. It can write, so treat it as a write path.
  - 0 = debug log. [inferred] Reads the firmware's debug text log (buffer `0x281ffdc0`; `0x280b1b08`). Body byte
    0xBC returns '#', the length and the pending text, then clears the pending flag; 0xBB ends the session; any
    other byte gets a short "FILL" reply.
- **Request and reply.** [verified offline]
  - A service message is `{u16 type, u16 svc, u32 len}` plus a body. Type 1 = request, 2 = echo, 3 = refused;
    replies use type 0.
  - A request body is a msgpack map of exactly three keys: 0x66 seq, 0x64 command id, 0x65 params. **Put 0x65
    last**: the parser records where the params start and does not skip over them.
  - A reply body is `{0x66 seq (msgpack uint16), 0x67 status, 0x68 result}`. Status 0 = ok. 1 = accepted (async:
    the result comes later on the notify stream). 0xFF = error, normally with result `{0x6F: code}`.
  - Codes seen: -3 bad params, -9 favourites full, -10 wrong favourite record kind, -19 model not available,
    -21 preset slot has no file, -30 not allowed here (Command Center slot/type, path position), -32 busy, -42 too
    big, -45 unknown command, -46 slot or index out of range, -101 export refused. Result strings are
    NUL-terminated, and the NUL counts toward the 31-byte fixstr limit.
- **Async commands.** [verified offline, emulated] Stock 3.80 registers async handlers for 0x02, 0x03, 0x05-0x0A,
  0x14, 0x15, 0x56 and 0x57 only; every other id is sync. The notify stream carries `{0x69: 1 (librarian ids) or
  0x14 (editor ids), 0x6A: {seq, status, result}}` (`0x280edcf8`). [verified on a unit] The host must keep that
  stream open and read it: hx_ctl.py notes that unread notifications hung the unit after about 30 async writes.
- **Command table.** [verified offline, emulated] RAM `0x281c927c`, 124 entries of 20 bytes (ids 0x00..0x7B),
  filled at boot: `+0 u8 id`, `+4 validator(stream, ctx)`, `+8 sync_handler(stream, ctx)`, `+0xC
  async_handler(job, ctx)`. Register `0x280ee19c(id, &{validator, sync, async})` copies the 12 bytes to `+4` and
  stores the id; an id of 0x7C or more returns -3. Stock registration runs once at boot (librarian ids through
  `0x280ee594`, editor ids through `0x280f228c`); emulating both gives exactly 112 ids. (FINDINGS 2026-11-14's
  `{cmd, handler, params check, 0}` is wrong: `+4` is the validator, which runs first.)
- **Checked on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] The live table holds the same 112 entries (validator, sync and async pointers)
  as the emulated registration, plus the repo's own ids 0x4F-0x52. Read-only queries confirmed the store list
  (0x69 / 0x6C), the setlist names in Globals file 3 (0x00) and 0x65 returning the Variax model name.
- **Dispatch order.** [verified offline] On a request's first piece the dispatcher parses the map into a context
  (seq u16 at `+0xC`, id u8 at `+0xE`, validator results from `+0x10`). An id above 0x7B is a session
  pseudo-command (below) or -45; a missing validator also gives -45. The validator runs (negative = error reply),
  then the sync handler if there is one (it replies itself); otherwise the request becomes a job for the "Requests"
  worker task (`0x280e9888`) and status 1 goes back at once.
- **One piece per sync request.** [verified offline] A service reads a message in pieces no bigger than its piece
  size, and only the first piece is parsed and validated. Later pieces are not parsed: a sync command's handler is
  called again for each of them, and an async command gets each piece as its own job (no status reply). So a sync
  request must fit in one piece. Large data goes either as one async message (the handler collects the pieces) or
  as many small sync requests. [verified on a unit] Longer requests to the repo's commands are cut with no error
  (FINDINGS 2026-11-14); those commands do their work in the validator slot, which later pieces skip.
- **Wire rules.** [verified offline, emulated]
  - Name key last: the favourites validators (`0x280f2114`, `0x280f7918`) record where the 0x6D name starts and
    do not step over its body, so 0x6D must be the last key (a key after it gives -3). The name must be a fixstr;
    17 bytes are kept.
  - 0x07's params are a fixmap of 3 with key 0x6C twice: `{0x6B setlist, 0x6C a, 0x6C b}` (validator
    `0x280f1dc0`). Two keys gives -3.
  - Block positions (keys 0x62, 0x4B, 0x4C, and 0x18 for controllers) use 20 ids per DSP: 0 input A, 1-8 row A
    blocks, 9 output A, 10 input B, 11-18 row B blocks, 19 output B; the second DSP is 20-39 the same way.
  - Status 0xFF with a nil result (error code 0) is a failure without a code: 0x73, 0x74 and 0x6E report errors
    this way. 0x07's completion is always status 0 with nil, even when it did nothing (-3 in the handler).
  - Of the commands in the groups below, only 0x07 and 0x08 (and the IR commands 0x09 and 0x0A) are async.
- **Corrected names.** [verified offline] 0x76 applies a favourite to a block and 0x77 saves a block as a
  favourite (the two were swapped). 0x07 swaps two presets in the current setlist (not a copy). 0x34 / 0x35 move a
  block one place left / right (not copy / swap). 0x2A acts on path inputs and outputs (not a block attribute).
  0x65 returns one Variax string, the Preset Variax Model (not "global strings"). The validator key lists for
  favourites, Command Center, snapshots and 0x2E/0x2F were incomplete; the tables below have the full lists.
- **Free ids.** [verified offline, emulated] Stock 3.80 leaves 0x13, 0x1D, 0x1F, 0x20, 0x26, 0x2C, 0x36, 0x37 and
  0x4F-0x52 free. The repo uses 0x4F-0x52, which leaves 8. Going past 0x7B would need both range checks patched
  (register and dispatcher) and RAM past the table: avoid it.
- **Session lock.** [verified offline] Pseudo-command 0xFF takes an exclusive editor or librarian mode (the other
  service gets -32); 0xFE releases it. [inferred] No handler checks the mode: it is a "busy" lock, not a protocol
  requirement.
- **Repo precedent.** [verified offline] `m4/unbound_info.s` (0x4F) and `m4/floor_mirror.s` (0x50-0x52) register
  through an 8-byte trampoline at `0x280ee594` that runs the stock librarian registrations and then registers
  them. `m4/live_bulk.s` replaces entry 0x50's `+8` word (`0x281c98c4`) at run time. They pass `{work, NO_PARAMS,
  0}`, so the work runs in the validator slot. Side effects: a negative return gets a second (error) reply, and
  later pieces skip the work. [verified on a unit] All of these commands are in use on units.
- **Adding a command.** [verified offline unless marked] Take one free id and put a sub-operation key in the
  params, so later features need no new ids. Register `{validator, sync, 0}` or `{validator, 0, async}` after the
  stock ones in the `0x280ee594` chain, with the work at `+8` or `+0xC` and a real or no-op validator at `+4`. The
  validator sees the first piece only and writes its results from `ctx+0x10` (the async path copies the context
  into the job). A sync handler replies with `0x280ed960(stream, seq, status, msgpack bytes, len)`,
  `0x280edbc4(stream, seq)` (ok, nil) or `0x280edac0(stream, seq, err)`, seq being the u16 at `ctx+0xC`; an async
  handler collects its pieces and ends with `0x280edcf8`. Chunk on the host so each sync request fits one piece
  ([verified on a unit] 496-byte chunks reached about 157 KB/s with live_bulk, FINDINGS 2026-11-14). For a live
  test through poke, write `+8`/`+0xC` before `+4` (a NULL validator answers -45), one store per word. Keep the
  stack 8-byte aligned at firmware calls; [inferred] do not block, as the session task also answers heartbeats.

## Command groups

Keys are msgpack map keys inside 0x65. "nil" = status 0 with a nil result. Rows are [verified offline] (handlers
read, validators emulated) unless marked *(inferred)*. All are sync unless marked async.

**IR slots** (librarian ids; 128 slots numbered from 0). [verified on a unit] HX Edit Unbound's slot scan reads
slots through 0x0C / 0x0D, and NAM captures travel as ordinary user IRs through 0x09 (8,192 bytes, 1 channel).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x09 async | 0x70 slot, 0x6D name, 0x71 sum, 0x72 channels (1..2), 0x73 class (1/2/3 = 512/1024/2048 samples), 0x6E samples (str16, **last**); optional 0x7B/0x7C/0x7D | Import (`0x280eea2c`, validator `0x280f12fc`). The store write `0x2809bf18` checks the 32-bit wrapping sample sum (-3 on a mismatch), writes the file, records the samples' MD5, updates RAM and sends the IR to both DSPs (`0x2809be54`); result on notify. [verified on a unit] It ends in that DSP send |
| 0x0A async | 0x70, 0x6D | Rename: rewrites the name (64 characters) in the file and RAM. *(inferred)* HX Edit's 31-character cut is its own |
| 0x0B | 0x70, 0x65 flag | Export: the samples (file minus its 512-byte header) as one str; a marketplace slot gives -101 unless the flag is set |
| 0x0C / 0x0D | 0x70 / none | Info of one slot (sum, name, channels, class, marketplace fields) / list of used slots with name and MD5 hex |
| 0x0F | 0x70 | Delete in the user and marketplace stores, clear RAM, have both DSPs clear the slot; slot 128 or above -46 |

**Favourites** (up to 128 records of 0x150 bytes, count at +0xA800, one 0xA808-byte file). Keys: 0x76 (or 0x4B)
index, 0x4C second index, 0x22 record, 0x1F insert flag, 0x6D name (last). Every change saves the store and fixes
the favourite links of the current preset's blocks (`0x2814bc04`, `0x2814bc38`, `0x2814bc60`).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x70 | none | Array of `{0x76 index, 0x40 model, 0x69 second model (-1 none), 0x6D name}` (`0x280ef5e0`) |
| 0x71 | 0x76 | The full record `{0x76, 0x44 byte, 0x6D, 0x40 block record, 0x23 footswitch {0x46, 0x41}, 0x20/0x21 controller assignments}`; nil if index >= count but < 128; -46 at 128 (`0x280ef428`) |
| 0x72 | 0x76, 0x22, [0x1F], [0x6D] | Overwrite, insert (0x1F set) or append (index >= count); -9 when full, -10 unless the record kind is 6 or 7; replies the stored record (`0x280eefd4`, `0x280b2af4`) |
| 0x73 | 0x76, 0x4C | Swap two; nil; failure = 0xFF/nil (`0x280ef16c`) |
| 0x74 | 0x76 | Delete, shift the rest down; nil; failure = 0xFF/nil (`0x280ef1c8`) |
| 0x75 | 0x76, 0x6D | Rename (17 bytes); nil (`0x280ef23c`) |
| 0x78 | 0x76 from, 0x4C to, [0x1F] | Move (insert or overwrite); nil (`0x280ef054`) |
| 0x76 | 0x76, 0x62 position | Apply the favourite to the block: model (-19 if not available), link, its footswitch and controller assignments; nil (`0x280f372c`) |
| 0x77 | 0x76, 0x62, [0x6D], [0x1F] | Save the block, its footswitch and up to 2 controller assignments as favourite 0x76; nil (`0x280f3780`, `0x280b1d30`) |

**Command Center** (24 slots: 0-5 instants, 6-18 footswitches 1-13, 19-23 others). Validator `0x280f6cb0`: 0x18
slot (< 24), 0x4D message type (< 22), 0x4E array of value bytes or 0x51 one value, 0x1C; then `0x280a34c0`
checks the slot/type pair (-30): slots 0-5 take types 0, 8 and 0x12-0x14, slots 6-18 types 0, 1, 2, 4 and 5
(both groups also take the types in a lookup table), slots 19-23 only types 0, 3 and 10.

| Cmd | Params | Does / replies |
|---|---|---|
| 0x30 | 0x18 | `{0x18 slot, 0x4D type, 0x4E [value bytes]}` (`0x280f48bc`) |
| 0x31 | 0x18, 0x4D, 0x4E or 0x51 | Set the slot's type and values; nil (`0x280f2c78`) |
| 0x32 | 0x18 | Clear the slot; nil (`0x280f2cbc`) |
| 0x5C / 0x5D | none | Copy all slots to the clipboard / paste all (`0x280f2d9c`, one handler for 0x5C-0x5F) |
| 0x5E / 0x5F | 0x18 | Copy one slot / paste into a slot (no-op if the clipboard holds "all") |
| 0x23 | 0x66 n (1..13) | Clear footswitch n: its 8 stomp assignments, label fields and Command Center slot n+5; nil (`0x280f2c3c`, validator `0x280f689c`) |

**Controllers** (64 assignments of 0x48 bytes, `0x280a80fc` and neighbours). Validator `0x280f6e54`: target block
0x62 (or 0x18) and then a parameter (0x1C, with 0x1A and 0x1D), an assignment id (0x5E, u16) or, with no
parameter key, the block's bypass. Controller 0x4A (bypass also 0x47); options 0x5F, 0x60, 0x77, 0x80, 0x81.

| Cmd | Params | Does / replies |
|---|---|---|
| 0x24 | target | *(inferred)* Get the assignment: the serialized assignment (filled with the parameter's current range when empty) or nil (`0x280f451c`) |
| 0x25 = 0x3F | target, 0x4A, [0x47], options | *(inferred)* Set: assigns controller 0x4A, controller 0 clears; replies the resulting assignment or nil (`0x280f5854`, body `0x280f5560`) |

**Snapshots** (8). Validator `0x280f76a0`: 0x5C snapshot (< 8), 0x6D name (17 bytes), 0x42 (0..11).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x58 | 0x5C | Select; nil (`0x280f34ec`) |
| 0x59 | 0x5C, 0x6D | Rename; nil (`0x280f3570`) |
| 0x5A / 0x5B | none | Copy the current snapshot / paste into the current one and re-select it (`0x280f35e8`) |
| 0x62 | 0x5C, 0x42 | Sets a per-snapshot byte; *(inferred)* the colour; nil (`0x280f35ac`) |
| 0x66 | 0x62 (default selected block), 0x3B bool (default the opposite of now) | Sets a per-block flag and copies the block's on/off into all 8 snapshots; *(inferred)* "Snapshot Bypass"; nil (`0x280f3538`, validator `0x280f6478`) |

**Backup** (store registry `0x281c500c`, 10 slots; read back on a unit: 0 Globals, 1 IR, 2 Presets, 3 Raw Presets,
4 Factory Presets, 5 Setlists, 6 Factory Setlists). Store index in 0x6B or 0x7E; only 0-3 and 5 are allowed (-46).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x69 | none | Array of 10 `{0x6D registry name}` (`0x280eeea4`) |
| 0x6A | store | Every file of the store as an array of str (`0x280ef4dc`) |
| 0x6B | store, file 0x6C (< 128) or 0x76 | One file as str (`0x280eeee4`, validator `0x280f1968`) |
| 0x6C | store | `{0x6D name, 0x7F number of files}` (`0x280ef830`) |

**Model lists** (0x341 models, one 0x122-byte block record each, validator `0x280f07d4`). The storage pass showed
both model-list stores hold the user model defaults; *(inferred)* HX Edit's UMD feature uses these commands.

| Cmd | Params | Does / replies |
|---|---|---|
| 0x6D | 0x40 model, [0x69 second model, 0x6A 1] | The model's (or model pair's) record, or nil when empty (`0x280eef6c`) |
| 0x6E | 0x63 block record | Writes it under the record's model(s) and echoes it; a record without a model = 0xFF/nil (`0x280ef488`) |
| 0x6F | as 0x6D | Resets the record to empty; nil (`0x280eefa4`) |

**Setlists**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x0E | 0x6B or 0x7E | array16 of 128 entries, each `{file index: change tag}` or nil for an empty slot, to tell which presets changed (`0x280ee914`) |
| 0x67 | 0x6B | Loads that setlist's file list and sets a batch flag (no-op if set); nil (`0x280eedf4`). *(inferred)* Brackets a bulk import |
| 0x68 | none | Clears the batch flag; nil (`0x280eee4c`). While it is set, imports 0x05 / 0x08 skip reloading the live preset |

**Presets**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x07 async | 0x6B, 0x6C a, 0x6C b | Swaps the two presets' places in the current setlist and rewrites the setlist file; completion always 0/nil (`0x280eed94`) |
| 0x08 async | as 0x05, plus 0x6D | Imports the preset file 0x6E to setlist 0x6B slot 0x6C (marketplace flag: marketplace store), sets the slot's name, reloads the live preset if it was written and no batch is open (`0x280ef274`) |
| 0x10 | 0x6B, 0x6C | Deletes the slot's preset, raw and marketplace files and names it "New Preset"; -21 if it has no file; nil (`0x280eed28`) |
| 0x11 | 0x52 (required) | nil, no other effect (`0x280ee62c`); a ping |
| 0x12 | 0x6B, 0x6C | `{0x6D name (a default name if none), 0x7B marketplace bool, 0x7C bool, 0x7D id}` (`0x280ef91c`) |

**Block operations**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x28 | 0x62, 0x64 block record | Sets the block (model and parameters); split models 0x100-0x102 and 0x233 at an input B set the split type; rechecks the favourite link; replies `{0x0D position, 0x18 record as now held}` (`0x280f255c`) |
| 0x29 | 0x62 (default selected), 0x3B (default toggle) | Block on/off; nil (`0x280f26b0`) |
| 0x2A | 0x62, 0x33 or 0x34 | *(inferred)* Path ends: an input (0/10/20/30) takes 0x33, and on an input B adds or removes row B's split; an output (9/19/29/39) takes 0x34 (merge side); other positions -30; nil (`0x280f2974`) |
| 0x2E | 0x62 | *(inferred)* Position 1-9: moves the split there; 10/30: clears the split's controllers and resets input B from input A; nil (`0x280f2834`) |
| 0x2F | 0x62 | *(inferred)* Position 1-9: moves the merge there; 19/39: re-attaches output B; nil (`0x280f2a14`) |
| 0x34 / 0x35 | 0x4B, 0x4C | Moves the block at 0x4B one place left / right, exchanging it with its neighbour (0x4C only feeds the "changed" mark); nil (`0x280f4a34`, `0x280f4acc`) |

**Status**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x63 | none | `{0x3F: bool}` from the flag at `0x2818a32c` (`0x280f3d70`); *(inferred)* it switches Global BPM / Preset BPM handling |
| 0x64 | none | `{0x66: 0 no Variax, 1 or 2 Variax present, by setting 0x4E}` (`0x280f3ec4`) |
| 0x65 | none | `{0x6D: Preset Variax Model name}` (setting 0x2D, up to 16 characters; `0x280f3e04`) |
| 0x00 | none | *(inferred)* Streams Globals file 3 as one str (`0x280ee684`); the storage pass found that file holds the 8 setlist names |

## Open questions

- An HX Edit USB capture would settle the value meanings the firmware does not name: the controller numbers in
  0x4A / 0x47 and the options 0x5F, 0x60, 0x77, 0x80, 0x81 (assign a controller); the Command Center types in
  0x4D and what slots 19-23 are (edit the Command Center); the 0x2A values and when 0x2E / 0x2F are sent (drag a
  split and a merge); the 0x62 colour list and when 0x66 is sent; which favourite commands HX Edit uses and what
  record byte 0x44 means; whether 0x6D-0x6F are its UMD commands and what 0x69 / 0x6A select; when 0x67 / 0x68
  and 0x0E are sent (a setlist import, a connect); which tempo state 0x63 reports.
- A read-only query on a unit would settle: 0x00's content (expected: the setlist names); what service 0 returns;
  service 5's word from `0x282c5808`; the real length of a 0x0E reply; and opening service 5 on 0xED (the mask
  question above).
- Not yet read: footswitch commands 0x38-0x3E (validator `0x280f6ad0`); parameter commands 0x1A, 0x1B, 0x1E,
  0x27, 0x2D; globals 0x18, 0x19, 0x48-0x4D, 0x55, 0x56; 0x21, 0x22, 0x43, 0x44, 0x4E, 0x53, 0x54, 0x79; the
  other ids on the controller validator (0x40-0x42, 0x60, 0x61, 0x7A, 0x7B); librarian 0x02-0x06; the per-command
  meanings of service 1.
- What the length-class lookup after an import (`0x2809b918`) returns, and what uses it.
- How the firmware handles the stream-layer flags (`0x2810aa54..0x2810bd2c`); the description above comes from the
  host implementation.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence lists are in [addresses/](addresses/).

| Address | Name | | What |
|---|---|---|---|
| `0x2000388c` | usbBulk_init | H | M0; struct 0x200081a0: IPC chan 3, IN 0x81, OUT 0x01, 512-B packets |
| `0x2809b918` | ir_lengthForClass | H | (class) -> 0x200/0x400/0x800 |
| `0x2809be54` | ir_sendSlotToDsps | H | DSP msg 0xf0 to both DSPs |
| `0x2809bf18` | irStore_write | H | emulated import: copy 1 first (seq 1), MD5 correct; wrong checksum -> raise -3, nothing written, returns 0 |
| `0x280a34c0` | ccModel_typeAllowed | H | slot 0-5: types 0,8,0x12-0x14 + table; 6-18 (footswitches 1-13): 0,1,2,4,5 + table; 19-23: 0,3,10 |
| `0x280a80fc` | ctrl_findParam | H | (model, block, half, -, param, flag, &idx) -> entry ptr of a kind-0 assignment or 0; 0x280a8184 same for setting id, 0x280a81e8 / 0x280a8254 for bypass (non-MIDI / MIDI) |
| `0x280b1b08` | svc0_debugLog | M | service 0 (editor.c, 8-B buffer): byte 0xBC: if the debugHD2 log buffer (0x281ffdc0, len 0x28200054, flag 0x28200058) holds text, send '#'+len then the text and clear ... |
| `0x280b1d30` | favoritesModel_fromBlock | H | (model, pos, name, idx, overwrite): block + footswitch + controller assignments -> favourite |
| `0x280b2af4` | favoritesModel_store | H | (model, record, name, idx, overwrite): store/insert/append a 0x150-B favourite and save the 0xa808-B file |
| `0x280e9014` | appEditServer_selectService | H | svc=body\[0\] (<=6), calls the open hook or echoes svc |
| `0x280e916c` | svc5_handler | H | returns the length: later service-5 data is consumed and ignored |
| `0x280e9174` | svc5_identityOpen | H | service 5 open hook: only svc 5; reply 24 B {u8 5, 'P21\0', 0..., u32 *(0x282c5808) @+0xc, u32 0x03800020 @+0x10, u32 0x07d01f5e @+0x14} |
| `0x280e9374` | svc3_openHook | H | service 3 (updater) open hook: only svc 3, else -3 |
| `0x280e9888` | usbRequests_workerTask | H | job->fn(job, job->ctx) |
| `0x280e9b3c` | bandstationMsgServer_session | H | server+0x1e8 mask: no store to it anywhere (scan of every str #0x1e8 / port+0x1e0); servers are bss (0x281bb7d0 0xED, 0x281bbcdc 0xEF, 0x281c66d0 0xF0) so the mask is 0 ... |
| `0x280eac14` | svc1_usbFileManager | H | service 1 (usbFileManager.c): byte commands over the store registry: 0x20/0x40/0x05/0x90 mode, 0 size, 1 open (store byte 5, file byte 1), 2 list stores, 3 read/write ... |
| `0x280eb594` | svc4_handler | H | returns 0: data sent on the notify stream is ignored |
| `0x280ed960` | usbReply_send | H | (stream,seq,status,payload or NULL,len) |
| `0x280edac0` | usbReply_sendError | H | (stream,seq,err) -> status 0xFF {0x6f:err} |
| `0x280edbc4` | usbReply_sendOkNil | H | (stream,seq) |
| `0x280edcf8` | usbNotify_sendCompletion | H | {0x69:1 or 0x14, 0x6a:{seq,status,result}} on notify |
| `0x280ee19c` | lib_registerCommand | H | table 0x281c927c, 0x14 B per command, index < 0x7c |
| `0x280ee2a8` | usbSvc_dispatch | H | hf_usbServiceMessageHandler.c; parse {0x66,0x64,0x65}, validator->sync/async; no Ghidra function |
| `0x280ee594` | libCmds_registerAll | H | inits 0x280f0528 + librarian ids; repo trampoline site |
| `0x280ee62c` | libcmd11_ping | H | created; requires {0x52: x} (validator 0x280f0d84, else -3); reply ok nil |
| `0x280ee684` | libcmd00_readGlobalsFile3 | M | created; sync, no params: streams Globals file 3 (fs 0x281db6bc) as a msgpack str; content unknown (file cleared by 'clear presets/setlists/IRs', restored from factory ... |
| `0x280ee914` | libcmd0e_getSetlistFileTags | H | sync {0x6b/0x7e setlist}: reads the setlist file (<=0x1e03 B else -42) and replies array16(128) of {file index: change tag u32 (rjfs_fileTag) or nil when the file is ... |
| `0x280eea2c` | lib_cmdIrImport | H | librarian cmd 9, chunked; buffer 0x281cf23c, record 0x281d26ac |
| `0x280eed28` | libcmd10_clearPreset | H | sync {0x6b,0x6c}: deletes the slot's file in the preset, raw and marketplace stores, names the slot 'New Preset', rewrites the setlist; -21 if the slot has no file ... |
| `0x280eed94` | libcmd07_swapPresets | H | async; {0x6b setlist, 0x6c a, 0x6c b} (fixmap 3, 0x6c twice): swaps the two presets' places in the current setlist and rewrites the setlist file (-3 if not the current ... |
| `0x280eedf4` | libcmd67_beginSetlistBatch | M | sync {0x6b setlist}: loads that setlist's file list into RAM and sets the batch flag (+0x454; no-op if set); while set, preset imports 0x05/0x08 skip the live-preset ... |
| `0x280eee4c` | libcmd68_endSetlistBatch | H | sync, no params: clears the batch flag; reply nil |
| `0x280eeea4` | libcmd69_listStores | H | sync, no params: reply array(10) of {0x6d: registry name} (store registry 0x281c500c). Boot order gives 0 IR, 1 Globals, 2 Presets, 3 Raw Presets, 4 Factory Presets, 5 ... |
| `0x280eeee4` | libcmd6b_exportStoreFile | H | (see the note) |
| `0x280eef6c` | libcmd6d_readUserModelDefault | M | sync {0x40 model, \[0x69 second model, 0x6a 1\]}: reads the 0x122-B record of that model (or of the model pair) from the model-list store; reply block record or nil when ... |
| `0x280eefa4` | libcmd6f_clearUserModelDefault | M | sync {0x40 \[,0x69,0x6a\]}: resets the record to empty; reply nil |
| `0x280eefd4` | libcmd72_storeFavorite | H | sync {0x76 idx, 0x22 record, \[0x1f insert\], \[0x6d name last\]}: writes the record at idx (overwrite, or insert+shift when 0x1f!=0, append when idx>=count; >=128 ... |
| `0x280ef054` | libcmd78_moveFavorite | H | sync {0x76 from, 0x4c to, \[0x1f insert\]}: copies entry from->to (insert or overwrite), deletes the original, fixes preset links and numbering; reply nil or error |
| `0x280ef16c` | libcmd73_swapFavorites | H | sync {0x76 a, 0x4c b}: exchanges two favourites, saves, posts preset-mgmt event; reply nil; out of range -> status 0xFF with error code 0 (nil result) |
| `0x280ef1c8` | libcmd74_deleteFavorite | H | sync {0x76 idx}: deletes the entry, shifts the rest down, unlinks/decrements preset blocks' favourite links, renumbers, saves; reply nil; error -> status 0xFF code 0 |
| `0x280ef23c` | libcmd75_renameFavorite | H | sync {0x76 idx, 0x6d name last}: copies up to 17 B of the name into the entry, saves; reply nil |
| `0x280ef274` | libcmd08_importPresetAndName | H | async; as 0x05 (preset file 0x6e to setlist 0x6b slot 0x6c, marketplace flag -> market store) and also sets the slot's name 0x6d in the setlist index (0x28104358) ... |
| `0x280ef428` | libcmd71_getFavorite | H | sync {0x76 idx}: reply the full favourite map {0x76 idx, 0x44 byte0, 0x6d name, 0x40 block record, 0x23 footswitch {0x46,0x41}, 0x20/0x21 controller assignments} ... |
| `0x280ef488` | libcmd6e_writeUserModelDefault | M | sync {0x63 block record}: model ids taken from the record; writes per model (or model pair); reply echoes the record; record without a model -> status 0xFF code 0 |
| `0x280ef4dc` | libcmd6a_exportStore | H | sync {0x6b/0x7e store}: store must be 0-3 or 5 (user stores) else -46; streams every file as an array of str (0x280ede04) |
| `0x280ef5e0` | libcmd70_listFavorites | H | sync, no params; reply array of {0x76 index, 0x40 model id, 0x69 second model id (-1 none), 0x6d name} per favourite. Store: <=128 x 0x150-B entries, count at +0xa800 ... |
| `0x280ef830` | libcmd6c_storeInfo | H | sync {0x6b/0x7e store}: same check; reply {0x6d name, 0x7f number of files} |
| `0x280ef91c` | libcmd12_getPresetAttrs | H | created; sync {0x6b,0x6c}: reply {0x6d name ('default name' fallback), 0x7b marketplace bool, 0x7c bool, 0x7d id} |
| `0x280f07d4` | libval_modelList | H | 0x40 -> ctx+0x10 u16; 0x69 -> +0x12 (0x341 for 0x6e); 0x6a -> +0x136; 0x63 block record -> +0x14 (0x6e only, else -3) |
| `0x280f12fc` | lib_validateIrImport | H | cmd 9 first-chunk validator: <= 12 keys; 0x70 slot < 128; 0x6d name (str, cut at 0x40); 0x6e must be str16 (u16 total length); 0x71 checksum; 0x72 count must be 1 or 2 ... |
| `0x280f1968` | libval_position | H | created; map <=5 keys: 0x6b (<setlists) or 0x7e -> ctx+0x10; 0x6c (<128) or 0x76 -> +0x14; 0x65 -> +0x18; both halves required (-3) |
| `0x280f1dc0` | libval_presetPair | H | fixmap 3 only: 0x6b -> ctx+0x10 and +0x18; first 0x6c -> +0x14, second 0x6c -> +0x1c; all three required |
| `0x280f2114` | libval_favorite | H | keys 0x76 or 0x4b -> ctx+0x10 index; 0x4c -> +0x14 second index; 0x22 -> favourite record (0x150 B) parsed into +0x18; 0x1f -> +0x16a insert flag; 0x6d fixstr name ... |
| `0x280f228c` | edCmds_registerAll | H | editor ids (0x280f4fe4..0x280f5dbc, 0x280f5914) |
| `0x280f255c` | edcmd28_setBlock | H | sync {0x62 pos, 0x64 record}: sets the block (model + params); split models 0x100-0x102/0x233 at pos n*20+10 set the split type; rechecks the block's favourite link ... |
| `0x280f26b0` | edcmd29_setBlockEnabled | H | sync {0x62 pos (default selected), 0x3b bool (default toggle)}: HelixCore bypass set; reply nil or error |
| `0x280f2834` | edcmd2e_moveSplit | M | sync {0x62 pos}: pos 1..9 (row A): moves the split to pos (0x28139e14), removing a joined split first; pos 10/30: clears the split's controllers and resets input B from ... |
| `0x280f2974` | edcmd2a_setPathEnd | M | sync: pos 0/10/20/30 (inputs) take 0x33 -> 0x28139ac0 (on an input B it adds/removes row B's split); pos 9/19/29/39 (outputs) take 0x34 -> 0x28139c4c (merge side); other ... |
| `0x280f2a14` | edcmd2f_moveMerge | M | sync {0x62 pos}: pos 1..9: moves the merge to pos (0x2813a2a8); pos 19/39: re-attaches output B; reply nil |
| `0x280f2c3c` | edcmd23_clearFootswitch | H | sync {0x66 n}: footswitch n-1: removes its 8 stomp assignments, clears its label/customisation fields, clears Command Center slot n+5; reply nil |
| `0x280f2c78` | edcmd31_ccSetSlot | H | sync {0x18 slot, 0x4d type, 0x4e values / 0x51 value}: sets the slot's message type and values (0x2809faa8), refreshes; reply nil |
| `0x280f2cbc` | edcmd32_ccClearSlot | H | sync {0x18 slot}: clears the slot (type none), focuses the CC view on it; reply nil |
| `0x280f2d9c` | edcmd5c_5f_ccClipboard | H | sync, by cmd id: 0x5c copy all CC slots to the clipboard; 0x5d paste all; 0x5e {0x18} copy one slot; 0x5f {0x18} paste into slot (no-op if the clipboard holds 'all') ... |
| `0x280f34ec` | edcmd58_selectSnapshot | H | sync {0x5c}: snapshotModel select; reply nil or error |
| `0x280f3538` | edcmd66_setBlockSnapshotBypass | M | sync {0x62 pos (default selected), 0x3b bool (default !enabled)}: sets the per-block flag (+0x16ac\[pos\]) and copies the block's current on/off into all 8 snapshots ... |
| `0x280f3570` | edcmd59_renameSnapshot | H | sync {0x5c, 0x6d}: sets the snapshot name; reply nil |
| `0x280f35ac` | edcmd62_setSnapshotColor | M | sync {0x5c, 0x42 0..11}: stores the byte at snapshot+0x2d0 and posts an event; colour meaning inferred from the 12-value range |
| `0x280f35e8` | edcmd5a_5b_snapshotCopyPaste | H | sync, no params: 0x5a copies the current snapshot to the clipboard (+0x16dc); 0x5b pastes it into the current snapshot and re-selects it; reply nil |
| `0x280f372c` | edcmd76_applyFavoriteToBlock | H | sync {0x76 idx, 0x62 pos}: loads favourite idx into the block at pos (model must be available else -19), links block->favourite, restores the favourite's footswitch and ... |
| `0x280f3780` | edcmd77_saveBlockAsFavorite | H | sync {0x76 idx, 0x62 pos, \[0x6d name\], \[0x1f insert\]}: captures the block (0x122-B record) plus its footswitch and up to 2 controller assignments into favourite idx ... |
| `0x280f3d70` | edcmd63_getTempoModeFlag | M | sync, no params: reply {0x3f: bool g_mode_flag 0x2818a32c}; the flag switches Global BPM / Preset BPM handling (settings 15/16) in the tempo UI; no writer found |
| `0x280f3e04` | edcmd65_getVariaxModelName | H | sync, no params: reply {0x6d: text of setting 0x2d 'Preset Variax Model' (<=16 chars)} |
| `0x280f3ec4` | edcmd64_variaxInfo | H | sync, no params: reply {0x66: 0 no Variax, 1 Variax + setting 0x4e == 0, 2 Variax + setting 0x4e != 0} |
| `0x280f451c` | edcmd24_getControllerAssign | M | sync; kind 0: assignment of (pos, param 0x1c, 0x1a, 0x1d); kind 1: assignment with id 0x5e; kind 2: the block's bypass assignments; reply serialized assignment ... |
| `0x280f48bc` | edcmd30_ccGetSlot | H | sync {0x18 slot}: reply {0x18 slot, 0x4d type, 0x4e \[value bytes\]} |
| `0x280f4a34` | edcmd34_nudgeBlockLeft | H | sync {0x4b pos, 0x4c (only for the changed-mark)}: moves the block at pos to pos-1 (0x28139144, exchange with the neighbour); reply nil |
| `0x280f4acc` | edcmd35_nudgeBlockRight | H | as 0x34 but to pos+1 (0x28138f94) |
| `0x280f5560` | edcmd25_body | M | body of 0x25/0x3f (see above) |
| `0x280f5854` | edcmd25_setControllerAssign | M | created; also id 0x3f. Tail-calls 0x280f5560: by kind, assigns controller 0x4a (and 0x47 for bypass) via 0x280a8d68 / 0x280a83dc / 0x280a8730 ('Too many controller ... |
| `0x280f6478` | edval_blockEnable | H | validator of 0x29/0x66: 0x62 pos -> ctx+0x10 (default selected block); 0x3b true/false -> +0x14 (default = !current enabled) |
| `0x280f689c` | edval_footswitchNum | H | validator of 0x21/0x23: params {0x66: n} with n 1..13 -> ctx+0x10 (else -3); no map -> 0 |
| `0x280f6cb0` | edval_commandCenter | H | 0x18 slot -> ctx+0x10 (<24); 0x4d message type -> +0x11 (<22); 0x4e array of byte values -> count +0x12, bytes +0x13..; 0x51 single value -> +0x13; 0x1c -> +0x18 ... |
| `0x280f6e54` | edval_controller | H | created function; defaults kind(+0x10)=2, target(+0x14)=-1. 0x18/0x62 target pos -> +0x14; 0x1a -> +0x24 and +0x18=-2/-3; 0x1c param -> +0x1c, kind 0; 0x5e u16 id -> ... |
| `0x280f76a0` | edval_snapshot | H | 0x5c snapshot -> ctx+0x10 (<8 else -3); 0x6d str -> copied to +0x14 (17 B); 0x42 -> +0x25 (0..11 else -3) |
| `0x280f7918` | edval_favoriteBlock | H | 0x76 favourite idx -> ctx+0x10; 0x62 block position -> +0x14; 0x1f -> +0x1a insert flag; 0x6d fixstr name (offset +0x18, must be last) |
| `0x28109f84` | msgRouter_rxTask | H | splits a transfer into messages (pad 4), routes by dst/mask |
| `0x2810f3cc` | bulkUsb_onIpcRx | H | M4; no Ghidra function; reads payload, calls usbLink_rx |
| `0x2814bc04` | core_favLinksInsert | H | walks the 32 core blocks (0x54 B, link at +0x64): link==a -> b, links >= b +1 |
| `0x2814bc38` | core_favLinksAfterDelete | H | links > idx decremented |
| `0x2814bc60` | core_favLinksClear | H | links == idx set to -1 |
| `0x2818a32c` | g_navRequestedOverlay | H |  |
| `0x281c927c` | g_usbCmdTable | H | (see the note) |
