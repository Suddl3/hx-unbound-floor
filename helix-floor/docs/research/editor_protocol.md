# Editor (USB) protocol

This note covers how HX Edit and the repo's host tools talk to the Floor over USB, as the Floor's main program
handles it: Entry 0 of firmware 3.80.0, both the small M0 USB core (`0x2000xxxx`) and the M4 application
(`0x28xxxxxx`). Code is Thumb, so code addresses here are even; add 1 to call one. RAM addresses are given as they
are. FINDINGS.md (2026-11-13/14) already has the table address, the free ids, the reply helpers and the 512-byte
limit. This note adds the layers, the services, the dispatch and wire rules, and what the stock command groups do.
The 2026-12-01 pass read the handlers and emulated the command registration and 15 validators; it corrects several
earlier command names (see "Corrected names"). A second pass the same night read the remaining stock groups
(footswitches, block records and parameters, globals and Global EQ, the librarian's setlist and preset file
commands) and emulated their validators. The preset file that 0x04 / 0x05 / 0x16 carry is described in
preset_format.md.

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
  - Block positions (keys 0x62, 0x4B, 0x4C, and 0x18 for controllers, 0x38 / 0x39 and 0x53 / 0x54) use 20 ids
    per DSP: 0 input A, 1-8 row A blocks, 9 output A, 10 input B, 11-18 row B blocks, 19 output B; the second DSP
    is 20-39 the same way. They are the entry indexes of a preset's path section (preset_format.md).
  - Status 0xFF with a nil result (error code 0) is a failure without a code: 0x73, 0x74 and 0x6E report errors
    this way. 0x07's completion is always status 0 with nil, even when it did nothing (-3 in the handler).
  - Of the commands in the groups below, only 0x02, 0x03, 0x05-0x08, 0x56 and the IR commands 0x09 and 0x0A are
    async.
  - Footswitch numbers: 0x21, 0x22 and 0x23 take the switch as 0x66 = 1..13 (FS1..FS12, 13 the EXP toe switch),
    but 0x38-0x3E take it as 0x66 = 0..12, and 0x21's reply numbers it from 0 as well. Send 0..12 to 0x38-0x3E.
  - Label and name text (0x3B, 0x59, 0x75, and the setlist name of 0x03): send at most 16 characters; 17 bytes
    are kept with the NUL.
  - 0x2D is the same table entry as 0x1A and 0x27 the same as 0x1B (same validator and handlers); 0x43 runs the
    same code as 0x31.
- **Corrected names.** [verified offline] 0x76 applies a favourite to a block and 0x77 saves a block as a
  favourite (the two were swapped). 0x07 swaps two presets in the current setlist (not a copy). 0x34 / 0x35 move a
  block one place left / right (not copy / swap). 0x2A acts on path inputs and outputs (not a block attribute).
  0x65 returns one Variax string, the Preset Variax Model (not "global strings"). The validator key lists for
  favourites, Command Center, snapshots and 0x2E/0x2F were incomplete; the tables below have the full lists.
  Second pass: `0x280f3814` is the shared body of the block-record get (0x1A / 0x2D) and set (0x1B / 0x27), not a
  parameter helper. The validator `0x280f6168` takes {0x62, 0x1A} (not just 0x1A), `0x280f6278` takes {0x62, 0x1A,
  0x63} where 0x63 is a whole block record (not a value), and `0x280f6694` takes {0x62, 0x1A, 0x1C, 0x1D, 0x77}:
  0x1E **sets** one parameter (it is not a query). `0x280f71a8` (0x48-0x4D) is the Global EQ validator, and
  `0x280f73f8` is the position validator of 0x53 / 0x54. 0x79 with value 0 deletes the boot request (not "any value
  writes it").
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
| 0x43 | as 0x31 | The same as 0x31 (the handler `0x280f3d2c` is the same code as `0x280f2c78`); nil |
| 0x44 | 0x18 slot, 0x4D type, 0x1C value index, 0x51 value | Sets one value of the slot, clamped to that type's minimum / maximum (`0x280a170c`); the slot's type must equal 0x4D (-30 otherwise). On a footswitch slot (6..18) whose field kind is 0x0D or 0x15, a value 0/1 also sets the switch's momentary flag. The per-snapshot copy is kept in step; nil (`0x280f2d00`) |

**Footswitches** (the current preset's switch setup, saved with the preset as key 3; footswitches.md has the model
and preset_format.md the stored form). 0x38-0x3E share validator `0x280f6ad0` (keys 0x66, 0x62 or 0x18, 0x41,
0x6D, 0x42; another key -3; the 0x6D body is stepped over, so the keys may come in any order) and number the switch
0..12. 0x21-0x23 number it 1..13 (validators `0x280f689c`, `0x280f6900`).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x38 | 0x66 fs, 0x62 or 0x18 position | Assigns the block's bypass to the switch, moving it from any other switch; -31 when the switch is full or for the looper on FS12; refresh; nil (`0x280f2e48`) |
| 0x39 | as 0x38 | Removes the block's node, only if the block is on that switch; nil always (`0x280f2eac`) |
| 0x3A | 0x66, 0x41 0/1 | Momentary off / on; also tells Command Center slot fs+6 and marks the preset changed; nil (`0x280f2f08`) |
| 0x3B | 0x66, 0x6D fixstr (16 characters at most) | Custom label (scribble strip) and label flag 1; nil (`0x280f2f48`) |
| 0x3C | 0x66 | Label flag 0: back to the automatic label; nil (`0x280f2f88`) |
| 0x3D | 0x66, 0x42 colour 0..11 | Custom LED colour (0 Auto ... 11 Off, footswitches.md) and colour flag 1; nil (`0x280f2fb8`) |
| 0x3E | 0x66 | Colour flag 0: automatic colour; nil (`0x280f2ff8`) |
| 0x21 | 0x66 n (1..13) | `{0x66 n-1 (from 0), 0x41 momentary, 0x6D custom label or nil, 0x42 custom colour or nil, 0x43 nodes or nil}`. Node `{0x3B on, 0x44 type (1 block, 2 controller, 3 Command Center, 4), 0x42 RGB as one int, 0x45 target}`; target `{0x6D name}` when it has no position, `{0x6D, 0x62, 0x1D, 0x1A, 0x1C parameter, 0x78 {...}}` for a parameter, `{0x6D, 0x62, 0x5E id, 0x78 {...}}` for type 4 (`0x280f2b50`, builder `0x280f9260`; the nested 0x78 map was read only in outline) |
| 0x22 | 0x66 n (1..13), then 0x46 | **Do not use.** The validator parses 0x46 with the preset file's node parser (`0x280c11b8`: numeric keys 0-9 and 0x5E, the key-3 node of preset_format.md), but the handler (`0x280f2be0`, `0x280f9d30`) reads that area as a whole switch record in 0x21's layout and writes it into switch n-1. The two layouts do not match and 0x21's keys give -3, so 0x22 cannot restore 0x21's output; nil |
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

**Global settings** (ids as in global_settings.md: 0..0x88 Global Settings, 0x96..0xA4, 0xBE..0xCB, 0xFA..0x17D;
values travel as msgpack bool, int or float).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x18 | exactly `{0x76 id}` (id < 0x17E) | `{0x76 id (u16), 0x77 value}` (`0x280f3f8c`, validator `0x280f5f54`). Send exactly that one key: another map shape is not an error but reads setting 0 |
| 0x19 | `{0x76 id, 0x77 value}`, both, any order | Sets the setting as the editor (source 5); Global BPM (0x0F) and Preset BPM (0x10) are bracketed by `0x28148154`; nil (`0x280f2464`, validator `0x280f5fbc`) |
| 0x55 | none | Globals backup: one str holding a msgpack map of five sets, each an array of `{id: value}`: 0 = ids 0x96..0xA4, 1 = 0xBE..0xCB, 2 = 0..0x88, 3 = 11 model-list records, 4 = 0xFA..0x17D. The reply is streamed, so the 512-byte reply limit does not apply (`0x280f42f0`) |
| 0x56 async | exactly `{0x6E str16}` | Globals restore: collects the pieces of a 0x55 map, then applies every set (set 0 is reset first; `0x280fad4c`, source 5); completion 0/nil or 0xFF `{0x6F}`. Gives -116 until the flag `0x2818f838` is 1; the "appBackgroundModelCache" task sets it, *(inferred)* once its start-up work is done (`0x280f337c`, validator `0x280f74c4`) |

Sets 0-4 of 0x55 / 0x56 are the contents of Globals files 2, 0, 1, 4 and 5 (storage.md).

**Global EQ** (settings 0xBE..0xCB: 13 values 0xBE..0xCA and the on/off 0xCB). The Global EQ view reads 0xCB for
its on/off (also shown as a home-view icon) and follows changes to 0xBE..0xCA; which value is which band or
parameter is not mapped. Validator `0x280f71a8`: 0x76 index (one byte), 0x77 value, 0x3F on/off; another key -3.
Use index i = 0..12 for the 13 values (13 is the on/off).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x48 | 0x3F bool | Global EQ on/off (setting 0xCB); refresh; nil (`0x280f24f8`) |
| 0x49 | 0x76 i | `{0x76 i, 0x77 value of setting 0xBE+i, 0x3F on/off}` (`0x280f41b0`) |
| 0x4A | 0x76 i, 0x77 v | Sets setting 0xBE+i; refresh; nil (`0x280f3cbc`) |
| 0x4B | 0x76 i, 0x77 v | Resets 0xBE+i to its default (`0x28150930`), then sets v; replies like 0x49 (`0x280f4730`) |
| 0x4C | none | `{0x3F on/off, 0x37 array of the 13 values 0xBE..0xCA}` (`0x280f4054`) |
| 0x4D | none | Resets 0xBE..0xCB to their defaults, then replies like 0x4C (`0x280f4150`) |

**Model lists** (0x341 models, one 0x122-byte block record each, validator `0x280f07d4`). The storage pass showed
both model-list stores hold the user model defaults; *(inferred)* HX Edit's UMD feature uses these commands.

| Cmd | Params | Does / replies |
|---|---|---|
| 0x6D | 0x40 model, [0x69 second model, 0x6A 1] | The model's (or model pair's) record, or nil when empty (`0x280eef6c`) |
| 0x6E | 0x63 block record | Writes it under the record's model(s) and echoes it; a record without a model = 0xFF/nil (`0x280ef488`) |
| 0x6F | as 0x6D | Resets the record to empty; nil (`0x280eefa4`) |

0x1B on a block position applies the record these commands hold for the sent model (see Block operations).

**Setlists**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x02 async | exactly `{0x6B setlist, 0x65, 0x6E str16 file}`, 0x6E **last** | Writes setlist 0x6B's file whole (the file 0x0E reads); 0x65 is parsed (default 2) but not used; -46 when the file is larger than the store's file size; then *(inferred)* reloads the setlist (`0x28106104`, `0x28105ca0`) and posts event 0x302; completion 0/nil or 0xFF `{0x6F}` (`0x280ee7b8`, validator `0x280f1004`) |
| 0x03 async | exactly `{0x6B, 0x6D name}`, 0x6D **last** | Renames the setlist: 16 characters into the setlist names (Globals file 3), unless unchanged; completion always 0/nil (`0x280ee8ec`, validator `0x280f1190`) |
| 0x0E | 0x6B or 0x7E | array16 of 128 entries, each `{file index: change tag}` or nil for an empty slot, to tell which presets changed (`0x280ee914`) |
| 0x67 | 0x6B | Loads that setlist's file list and sets a batch flag (no-op if set); nil (`0x280eedf4`). *(inferred)* Brackets a bulk import |
| 0x68 | none | Clears the batch flag; nil (`0x280eee4c`). While it is set, imports 0x05 / 0x08 skip reloading the live preset |

**Presets**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x04 | 0x6B or 0x7E setlist, 0x6C or 0x76 slot, [0x65 flag] | Export: the stored preset file as one str (format in preset_format.md); a marketplace preset comes from the marketplace store and needs the flag (-101 without) (`0x280f03d4`, validator `0x280f1968`) |
| 0x05 async | 0x6B, 0x6C (0..127), [0x6D], [0x7B marketplace], [0x7C bool], [0x7D u32], 0x6E str16 file **last** | Import: writes the preset file as sent (with 0x7B set: deletes the user file and writes the marketplace store), deletes the slot's raw-preset file, and reloads the live preset when it is that slot and no 0x67 batch is open. The validator already records 0x7B / 0x7C / 0x7D for the target file in the marketplace index (`0x28107904`). 0x6D is ignored (0x08 uses it). -46 when the file is larger than the store's file size; completion 0/nil or 0xFF `{0x6F}` (`0x280efffc`, validator `0x280f0aac`) |
| 0x06 async | exactly `{0x6B, 0x6C (0..127), 0x6D fixstr}`, any order | Renames the slot in the setlist index (`0x28104358`, event 0x801; the preset file holds no name); completion always 0/nil (`0x280eed6c`, validator `0x280f1bf0`) |
| 0x07 async | 0x6B, 0x6C a, 0x6C b | Swaps the two presets' places in the current setlist and rewrites the setlist file; completion always 0/nil (`0x280eed94`) |
| 0x08 async | as 0x05, plus 0x6D | Imports the preset file 0x6E to setlist 0x6B slot 0x6C (marketplace flag: marketplace store), sets the slot's name, reloads the live preset if it was written and no batch is open (`0x280ef274`) |
| 0x10 | 0x6B, 0x6C | Deletes the slot's preset, raw and marketplace files and names it "New Preset"; -21 if it has no file; nil (`0x280eed28`) |
| 0x11 | 0x52 (required) | nil, no other effect (`0x280ee62c`); a ping |
| 0x12 | 0x6B, 0x6C | `{0x6D name (a default name if none), 0x7B marketplace bool, 0x7C bool, 0x7D id}` (`0x280ef91c`) |

**Block operations**

Element records: 0x1A, 0x1B, 0x28, 0x53 and 0x54 work on the core's 0x122-byte element record, the record of
preset_format.md. On the wire it is the preset file's path entry `{0x13 kind, 0x1C entry id (u32), 0x14 body by
kind}` (`0x28101080`, writer `0x28100940`). The kind follows the position (`0x2813e2e4`): 0/20 input A (0), 9/29
output A (1), 10/30 input B = split (2), 19/39 output B = merge (3), every other position a block (6). 7 is a block
kind the core allows once per preset (*(inferred)* the looper), 8 is empty; 4 and 5 exist but no position maps to
them. A block position takes kinds 6, 7 and 8 (`0x2813c564`).

| Cmd | Params | Does / replies |
|---|---|---|
| 0x1A = 0x2D | 0x62, [0x1A] | The element at the position as now held: `{0x0D position, 0x18 record}` (the shape of 0x28's reply), or nil when the position is empty (kind 8). 0x1A is parsed but not used (`0x280f39d8`, body `0x280f3814`, validator `0x280f6168`) |
| 0x1B = 0x27 | 0x62, 0x63 element record, [0x1A] | Sets the element: the record's kind must fit the position (-303; -44 or -307 when the core is not in its ready state). For a block (kind 6 or 7) it first looks up the user model default of the record's model or model pair (`0x281476f8`, the model-list store) and, when that holds a block record, applies it **instead of** the sent one; for seven synth-generator and sustain / feedback model ids (0x175, 0x179-0x17B, 0x243, 0x265, 0x312) it first clears record byte 0xF (body key 0x0A, *(inferred)* the on flag). Then it refreshes favourite links and the views and replies like 0x1A (`0x280f39c0`, `0x280f3814`, `0x28147dc8`, validator `0x280f6278`). On a block, 0x1B therefore means "load the model's saved default": use 0x28 to set a block as sent. On inputs, outputs, split and merge it sets the record as sent |
| 0x1E | 0x62, 0x1A 0/1 (which model of a dual block), 0x1C parameter index (u32), 0x1D bool (true = a model parameter, false = the block's own parameter), 0x77 value (nil, bool, int or float) | Sets one parameter through the core (`0x2813abdc`; split and merge positions use their own setters), which notifies listeners when the value changed. Reply `{0x62, 0x1D, 0x1A, 0x1C (one byte), 0x77 value}` (`0x280f4b64`, validator `0x280f6694`). 0x1D must be a bool; a str value gives -2. Always send 0x1A: without it the first model is set but the reply says 0x1A 1 |
| 0x28 | 0x62, 0x64 block record | Sets the block (model and parameters); split models 0x100-0x102 and 0x233 at an input B set the split type; rechecks the favourite link; replies `{0x0D position, 0x18 record as now held}` (`0x280f255c`) |
| 0x29 | 0x62 (default selected), 0x3B (default toggle) | Block on/off; nil (`0x280f26b0`) |
| 0x2A | 0x62, 0x33 or 0x34 | *(inferred)* Path ends: an input (0/10/20/30) takes 0x33, and on an input B adds or removes row B's split; an output (9/19/29/39) takes 0x34 (merge side); other positions -30; nil (`0x280f2974`) |
| 0x2E | 0x62 | *(inferred)* Position 1-9: moves the split there; 10/30: clears the split's controllers and resets input B from input A; nil (`0x280f2834`) |
| 0x2F | 0x62 | *(inferred)* Position 1-9: moves the merge there; 19/39: re-attaches output B; nil (`0x280f2a14`) |
| 0x34 / 0x35 | 0x4B, 0x4C | Moves the block at 0x4B one place left / right, exchanging it with its neighbour (0x4C only feeds the "changed" mark); nil (`0x280f4a34`, `0x280f4acc`) |
| 0x4E | 0x62, 0x1A 0/1 | Sets the selected block and, for a dual block, which of its models is selected (preset management `0x281043ec`, event 0x1303); it does not select in the core (0x1C does that); nil (`0x280f27e4`) |
| 0x53 | 0x62 or 0x18 (default 1) | Copies the element at the position into the core's block clipboard (core+0x50EC, one record; `0x28139548`); nil (`0x280f32fc`, validator `0x280f73f8`) |
| 0x54 | as 0x53 | Pastes the clipboard to the position (kind must fit, -303; `0x281395e0`); with an empty clipboard (kind 8) it takes `0x2814477c`, *(inferred)* removing the element; refresh; nil (`0x280f32fc`) |

**Status and system**

| Cmd | Params | Does / replies |
|---|---|---|
| 0x79 | 0x3F u16 | Non-zero: writes the persistent boot request (storage.md), acted on at the next restart; it does not restart. 0, or no key: deletes a pending boot request; nil (`0x280f348c`; `0x28110b60` / `0x28110c1c`) |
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
- An HX Edit USB capture would also settle: whether HX Edit sends 0x22, 0x1B, 0x4B, 0x53 / 0x54 and 0x79, and
  with what; the order of the 13 Global EQ values (change each EQ control in turn); which parameters 0x1E reaches
  with 0x1D = false, per block type.
- A read-only peek on a unit would settle: the 0x56 gate flag `0x2818f838` after boot; what a model-list slot that
  was never saved holds, and so what 0x1B applies then; the 13 Global EQ values through 0x49 with i = 0..12, to
  pair them with the EQ page.
- Not yet read in full: the nested 0x78 target map of 0x21's nodes; the block body keys beyond 0x09-0x0C, 0x18
  and 0x1B; the other ids on the controller validator (0x40-0x42, 0x60, 0x61, 0x7A, 0x7B); the per-command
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
| `0x280a170c` | ccModel_setValue | H | (model, slot, type, idx, delta): value += delta clamped to the type's min/max; field kinds 0x0d/0x15 with 0/1 on slots 6..18 also set the switch momentary; per-snapshot ... |
| `0x280a34c0` | ccModel_typeAllowed | H | slot 0-5: types 0,8,0x12-0x14 + table; 6-18 (footswitches 1-13): 0,1,2,4,5 + table; 19-23: 0,3,10 |
| `0x280a80fc` | ctrl_findParam | H | (model, block, half, -, param, flag, &idx) -> entry ptr of a kind-0 assignment or 0; 0x280a8184 same for setting id, 0x280a81e8 / 0x280a8254 for bypass (non-MIDI / MIDI) |
| `0x280b1b08` | svc0_debugLog | M | service 0 (editor.c, 8-B buffer): byte 0xBC: if the debugHD2 log buffer (0x281ffdc0, len 0x28200054, flag 0x28200058) holds text, send '#'+len then the text and clear ... |
| `0x280b1d30` | favorites_addFromBlock | H | copies a block (HelixCore_281384b0, 0x122 B) plus its footswitch and two controller assignments into entry idx, saves |
| `0x280b2af4` | favorites_insertEntry | H | inserts or replaces a full 0x150 B entry (librarian path), saves |
| `0x280c11b8` | fsStomp_parseNodeRecord | H | preset-file style node parser: keys 0 type (+9), 1 target (+0xc), 2/9 model select (+0x14), 3 (+0x18), 4 (+0x1c), 5 name (+0x24, 17 B), 6 RGB (+0x21), 7 on (+0x20), 8 ... |
| `0x280e9014` | appEditServer_selectService | H | svc=body\[0\] (<=6), calls the open hook or echoes svc |
| `0x280e916c` | svc5_handler | H | returns the length: later service-5 data is consumed and ignored |
| `0x280e9174` | svc5_identityOpen | H | service 5 open hook: only svc 5; reply 24 B {u8 5, 'P21\0', 0..., u32 *(0x282c5808) @+0xc, u32 0x03800020 @+0x10, u32 0x07d01f5e @+0x14} |
| `0x280e9374` | svc3_openHook | H | service 3 (updater) open hook: only svc 3, else -3 |
| `0x280e9888` | usbRequests_workerTask | H | waits on its job semaphore (untimed), pops one job, runs it to the end; jobs run one at a time |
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
| `0x280ee7b8` | libcmd02_writeSetlistFile | H | async: writes setlist 0x6b's file whole (-46 if over the store's file limit), calls 0x28106104 and 0x28105ca0 (setlist reload: inferred), posts event 0x302; completion ... |
| `0x280ee8ec` | libcmd03_renameSetlist | H | async: 0x281042fc -> 0x28105538 copies 16 chars into the setlist names (Globals file 3) unless unchanged; completion always 0/nil |
| `0x280ee914` | libcmd0e_getSetlistFileTags | H | sync {0x6b/0x7e setlist}: reads the setlist file (<=0x1e03 B else -42) and replies array16(128) of {file index: change tag u32 (rjfs_fileTag) or nil when the file is ... |
| `0x280eea2c` | lib_cmdIrImport | H | librarian cmd 9, chunked; buffer 0x281cf23c, record 0x281d26ac |
| `0x280eed28` | libcmd10_clearPreset | H | sync {0x6b,0x6c}: deletes the slot's file in the preset, raw and marketplace stores, names the slot 'New Preset', rewrites the setlist; -21 if the slot has no file ... |
| `0x280eed6c` | libcmd06_renamePreset | H | async: preset_renameInSetlist (0x28104358) for (0x6b, 0x6c), event 0x801; completion always 0/nil |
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
| `0x280efffc` | libcmd05_importPreset | H | async: writes the preset file (0x7b: deletes the user file and writes the marketplace store), deletes the raw preset, reloads the live preset when it is that slot and no ... |
| `0x280f03d4` | libcmd04_exportPreset | H | sync {0x6b/0x7e, 0x6c/0x76, \[0x65\]}: marketplace preset without 0x65 -> -101; streams the preset file (marketplace store for marketplace presets) as one str |
| `0x280f07d4` | libval_modelList | H | 0x40 -> ctx+0x10 u16; 0x69 -> +0x12 (0x341 for 0x6e); 0x6a -> +0x136; 0x63 block record -> +0x14 (0x6e only, else -3) |
| `0x280f0aac` | libval_presetFile | H | 0x6b -> +0x10, 0x6c (< 128) -> +0x11, 0x6d -> name offset +0x12, 0x6e str16 (last) -> len +0x14 / offset +0x16, 0x7b -> +0x18, 0x7c -> +0x19, 0x7d u32 -> +0x1c; then ... |
| `0x280f1004` | libval_setlistFile | H | fixmap 3 exactly: 0x6b (< setlist count) -> +0x10, 0x6e str16 -> len +0x12 / offset +0x14 (must be last), 0x65 -> +0x16 (default 2); 0x6b and 0x6e required |
| `0x280f1190` | libval_setlistRename | H | fixmap 2 exactly: 0x6b (< count) -> +0x10; 0x6d str -> name offset +0x12; name must be last (-3 otherwise) |
| `0x280f12fc` | lib_validateIrImport | H | (see the note) |
| `0x280f1968` | libval_position | H | created; map <=5 keys: 0x6b (<setlists) or 0x7e -> ctx+0x10; 0x6c (<128) or 0x76 -> +0x14; 0x65 -> +0x18; both halves required (-3) |
| `0x280f1bf0` | libval_presetRename | H | fixmap 3 exactly, any order: 0x6b (< count) -> +0x10, 0x6c (< 128) -> +0x11, 0x6d str -> offset +0x12 (body skipped) |
| `0x280f1dc0` | libval_presetPair | H | fixmap 3 only: 0x6b -> ctx+0x10 and +0x18; first 0x6c -> +0x14, second 0x6c -> +0x1c; all three required |
| `0x280f2114` | libval_favorite | H | keys 0x76 or 0x4b -> ctx+0x10 index; 0x4c -> +0x14 second index; 0x22 -> favourite record (0x150 B) parsed into +0x18; 0x1f -> +0x16a insert flag; 0x6d fixstr name ... |
| `0x280f228c` | edCmds_registerAll | H | editor ids (0x280f4fe4..0x280f5dbc, 0x280f5914) |
| `0x280f2464` | edcmd19_setGlobal | H | sync: setting_set(id, value, source 5); ids 0x0f Global BPM / 0x10 Preset BPM bracketed by 0x28148154(preset,1/0); reshows the view in one mode; nil |
| `0x280f24f8` | edcmd48_setGlobalEqOn | H | sync {0x3f bool}: setting 0xcb (Global EQ on/off); nil |
| `0x280f255c` | edcmd28_setBlock | H | sync {0x62 pos, 0x64 record}: sets the block (model + params); split models 0x100-0x102/0x233 at pos n*20+10 set the split type; rechecks the block's favourite link ... |
| `0x280f26b0` | edcmd29_setBlockEnabled | H | sync {0x62 pos (default selected), 0x3b bool (default toggle)}: HelixCore bypass set; reply nil or error |
| `0x280f27e4` | edcmd4e_setSelectedBlock | H | sync {0x62 pos, 0x1a half}: 0x281043ec(pos, half) sets the selected block and dual-block half (half > 1 -> 0), posts event 0x1303; nil |
| `0x280f2834` | edcmd2e_moveSplit | M | sync {0x62 pos}: pos 1..9 (row A): moves the split to pos (0x28139e14), removing a joined split first; pos 10/30: clears the split's controllers and resets input B from ... |
| `0x280f2974` | edcmd2a_setPathEnd | M | sync: pos 0/10/20/30 (inputs) take 0x33 -> 0x28139ac0 (on an input B it adds/removes row B's split); pos 9/19/29/39 (outputs) take 0x34 -> 0x28139c4c (merge side); other ... |
| `0x280f2a14` | edcmd2f_moveMerge | M | sync {0x62 pos}: pos 1..9: moves the merge to pos (0x2813a2a8); pos 19/39: re-attaches output B; reply nil |
| `0x280f2b50` | edcmd21_getSwitchData | H | sync {0x66 n 1..13}: reply {0x66 n-1 (0-based), 0x41 momentary, 0x6d label or nil, 0x42 colour or nil, 0x43 nodes or nil} |
| `0x280f2be0` | edcmd22_setSwitchData | H | sync: writes ctx+0x14 into switch n-1 with 0x280f9d30 (which expects the 0x21 switch layout, not the node layout the validator fills: the two do not match); refresh; nil |
| `0x280f2c3c` | edcmd23_clearFootswitch | H | sync {0x66 n}: footswitch n-1: removes its 8 stomp assignments, clears its label/customisation fields, clears Command Center slot n+5; reply nil |
| `0x280f2c78` | edcmd31_ccSetSlot | H | sync {0x18 slot, 0x4d type, 0x4e values / 0x51 value}: sets the slot's message type and values (0x2809faa8), refreshes; reply nil |
| `0x280f2cbc` | edcmd32_ccClearSlot | H | sync {0x18 slot}: clears the slot (type none), focuses the CC view on it; reply nil |
| `0x280f2d00` | edcmd44_ccSetValue | H | sync {0x18 slot, 0x4d type (must equal the slot's, else -30), 0x1c value index, 0x51 value}: 0x280a170c sets that value (clamped by type); nil |
| `0x280f2d9c` | edcmd5c_5f_ccClipboard | H | sync, by cmd id: 0x5c copy all CC slots to the clipboard; 0x5d paste all; 0x5e {0x18} copy one slot; 0x5f {0x18} paste into slot (no-op if the clipboard holds 'all') ... |
| `0x280f2e48` | edcmd38_assignBlockToSwitch | H | sync {0x66 fs 0-based, 0x62/0x18 pos}: fsStomp_assignBlockBypass(model, fs, pos, 1) (moves it from any other switch; -31 full / looper on FS12); refresh; nil |
| `0x280f2eac` | edcmd39_unassignBlockFromSwitch | H | sync {0x66 fs, 0x62/0x18 pos}: finds the switch holding the block (0x280bd8a8); removes the node only if it is that switch; nil always |
| `0x280f2f08` | edcmd3a_setSwitchMomentary | H | sync {0x66 fs, 0x41 0/1}: 0x280be1c8 sets slot+8, tells Command Center slot fs+6, marks preset changed; nil |
| `0x280f2f48` | edcmd3b_setSwitchLabel | H | sync {0x66 fs, 0x6d fixstr <=16 chars}: custom label text + label flag 1; nil |
| `0x280f2f88` | edcmd3c_clearSwitchLabel | H | sync {0x66 fs}: label flag 0 (auto label again); nil |
| `0x280f2fb8` | edcmd3d_setSwitchColour | H | sync {0x66 fs, 0x42 colour 0..11}: custom colour + colour flag 1; nil |
| `0x280f2ff8` | edcmd3e_clearSwitchColour | H | sync {0x66 fs}: colour flag 0 (auto colour); nil |
| `0x280f32fc` | edcmd53_54_blockClipboard | H | sync, by id: 0x53 copies the element at pos into core+0x50ec (0x28139548); 0x54 pastes it to pos (0x281395e0) and refreshes; nil |
| `0x280f337c` | edcmd56_setAllGlobals | H | async: collects the str16 pieces, applies the 0x55-format map (0x280fad4c, source 5); -116 while flag 0x2818f838 != 1; completion 0/nil or 0xff {0x6f} |
| `0x280f348c` | edcmd79_bootRequest | H | sync {0x3f u16}: non-zero writes the persistent boot request (0x28110b60; used at the next restart, no restart now); 0 or no key deletes it (0x28110c1c); nil. Corrects ... |
| `0x280f34ec` | edcmd58_selectSnapshot | H | sync {0x5c}: snapshotModel select; reply nil or error |
| `0x280f3538` | edcmd66_setBlockSnapshotBypass | M | sync {0x62 pos (default selected), 0x3b bool (default !enabled)}: sets the per-block flag (+0x16ac\[pos\]) and copies the block's current on/off into all 8 snapshots ... |
| `0x280f3570` | edcmd59_renameSnapshot | H | sync {0x5c, 0x6d}: sets the snapshot name; reply nil |
| `0x280f35ac` | edcmd62_setSnapshotColor | M | sync {0x5c, 0x42 0..11}: stores the byte at snapshot+0x2d0 and posts an event; colour meaning inferred from the 12-value range |
| `0x280f35e8` | edcmd5a_5b_snapshotCopyPaste | H | sync, no params: 0x5a copies the current snapshot to the clipboard (+0x16dc); 0x5b pastes it into the current snapshot and re-selects it; reply nil |
| `0x280f372c` | edcmd76_applyFavoriteToBlock | H | sync {0x76 idx, 0x62 pos}: loads favourite idx into the block at pos (model must be available else -19), links block->favourite, restores the favourite's footswitch and ... |
| `0x280f3780` | edcmd77_saveBlockAsFavorite | H | sync {0x76 idx, 0x62 pos, \[0x6d name\], \[0x1f insert\]}: captures the block (0x122-B record) plus its footswitch and up to 2 controller assignments into favourite idx ... |
| `0x280f3814` | edcmd_blockRecordGetSet | H | (was edcmd_paramCommon L) body of 0x1a/0x2d (get) and 0x1b/0x27 (set): set path writes the element record via 0x28147dc8, for kind 6/7 first substituting the stored user ... |
| `0x280f39c0` | edcmd1b_27_setBlockRecord | H | sync {0x62 pos, 0x63 record}: set element (see 0x280f3814); ids 0x1b and 0x27 are the same entry |
| `0x280f39d8` | edcmd1a_2d_getBlockRecord | H | sync {0x62 pos}: reply {0x0d pos, 0x18 block record} or nil if empty; ids 0x1a and 0x2d are the same entry |
| `0x280f3cbc` | edcmd4a_setGlobalEqParam | H | sync {0x76 i, 0x77 v}: sets setting 0xbe+i (raw id when i >= 14); refresh; nil |
| `0x280f3d2c` | edcmd43_ccSetSlot | H | same code as 0x31: {0x18 slot, 0x4d type, 0x4e values / 0x51 value}: 0x2809faa8; nil |
| `0x280f3d70` | edcmd63_getTempoModeFlag | M | sync, no params: reply {0x3f: bool g_mode_flag 0x2818a32c}; the flag switches Global BPM / Preset BPM handling (settings 15/16) in the tempo UI; no writer found |
| `0x280f3e04` | edcmd65_getVariaxModelName | H | sync, no params: reply {0x6d: text of setting 0x2d 'Preset Variax Model' (<=16 chars)} |
| `0x280f3ec4` | edcmd64_variaxInfo | H | sync, no params: reply {0x66: 0 no Variax, 1 Variax + setting 0x4e == 0, 2 Variax + setting 0x4e != 0} |
| `0x280f3f8c` | edcmd18_getGlobal | H | sync {0x76 id}: reply {0x76 id (u16), 0x77 value} |
| `0x280f4054` | edcmd4c_getGlobalEq | H | sync, no params: {0x3f on (0xcb), 0x37 array of 13 values = settings 0xbe..0xca} |
| `0x280f4150` | edcmd4d_resetGlobalEq | H | sync: resets settings 0xbe..0xcb to defaults, then replies as 0x4c |
| `0x280f41b0` | edcmd49_getGlobalEqParam | H | sync {0x76 i}: reply {0x76 i, 0x77 setting 0xbe+i (raw id when i >= 14), 0x3f Global EQ on} |
| `0x280f42f0` | edcmd55_getAllGlobals | H | sync, no params: reply result = one str holding {0: ids 0x96..0xa4, 1: 0xbe..0xcb, 2: 0..0x88, 3: 11 model-list records, 4: 0xfa..0x17d}, each an array of {id: value} ... |
| `0x280f451c` | edcmd24_getControllerAssign | M | sync; kind 0: assignment of (pos, param 0x1c, 0x1a, 0x1d); kind 1: assignment with id 0x5e; kind 2: the block's bypass assignments; reply serialized assignment ... |
| `0x280f4730` | edcmd4b_resetSetGlobalEqParam | H | function created: sync {0x76 i, 0x77 v}: resets 0xbe+i to default (0x28150930) then sets v; replies like 0x49 |
| `0x280f48bc` | edcmd30_ccGetSlot | H | sync {0x18 slot}: reply {0x18 slot, 0x4d type, 0x4e \[value bytes\]} |
| `0x280f4a34` | edcmd34_nudgeBlockLeft | H | sync {0x4b pos, 0x4c (only for the changed-mark)}: moves the block at pos to pos-1 (0x28139144, exchange with the neighbour); reply nil |
| `0x280f4acc` | edcmd35_nudgeBlockRight | H | as 0x34 but to pos+1 (0x28138f94) |
| `0x280f4b64` | edcmd1e_setParam | H | (was edcmd1e_paramQuery L) sync: helixCore_setParam(preset, pos, {model sel, index, model-param flag}, value); reply {0x62, 0x1d, 0x1a (1 unless sel -2), 0x1c (one ... |
| `0x280f5560` | edcmd25_body | M | body of 0x25/0x3f (see above) |
| `0x280f5854` | edcmd25_setControllerAssign | M | created; also id 0x3f. Tail-calls 0x280f5560: by kind, assigns controller 0x4a (and 0x47 for bypass) via 0x280a8d68 / 0x280a83dc / 0x280a8730 ('Too many controller ... |
| `0x280f5f54` | edval_getGlobal | H | params must be exactly fixmap 1 {0x76 id}; id < 0x17e -> ctx+0x10 else -3; any other shape returns 0 leaving id 0 |
| `0x280f5fbc` | edval_setGlobal | H | fixmap 2 required: 0x76 id (< 0x17e) -> +0x10, 0x77 bool/int/float -> typed +0x14; both required (-3); the jump table on ids 0x0e..0x1e only reloads the same id |
| `0x280f6168` | edval_blockPos | H | (was edval_blockId {0x1a} L) 0x62 pos -> ctx+0x10; 0x1a 0/1 -> +0x14 (default 0; at pos 19 1 when the core's element state is 2); other keys -3. Used by 0x1a 0x1c 0x2d ... |
| `0x280f6278` | edval_blockRecord | H | (was edval_paramValue {0x62,0x63} L) 0x62 pos -> +0x10; 0x1a -> +0x14; 0x63 block record -> +0x18 (0x28101080: key 0x13 kind -> +0, key 0x1c u32 -> +1, key 0x14 body -> ... |
| `0x280f6478` | edval_blockEnable | H | validator of 0x29/0x66: 0x62 pos -> ctx+0x10 (default selected block); 0x3b true/false -> +0x14 (default = !current enabled) |
| `0x280f6694` | edval_setParam | H | (was edval_paramQuery L) 0x62 pos -> +0x10; 0x1a 0 -> +0x14=-2, 1 -> -3 (else -3 err); 0x1c u32 -> +0x18; 0x1d bool only -> +0x1c (true 0, false 1); 0x77 ... |
| `0x280f689c` | edval_footswitchNum | H | validator of 0x21/0x23: params {0x66: n} with n 1..13 -> ctx+0x10 (else -3); no map -> 0 |
| `0x280f6900` | edval_switchData | H | 0x66 n (1..13 else -3) -> +0x10; 0x46 -> parsed by 0x280c11b8 into ctx+0x14 (needs 0x66 first); other keys -3 |
| `0x280f6ad0` | edval_footswitchOps | H | (see the note) |
| `0x280f6cb0` | edval_commandCenter | H | 0x18 slot -> ctx+0x10 (<24); 0x4d message type -> +0x11 (<22); 0x4e array of byte values -> count +0x12, bytes +0x13..; 0x51 single value -> +0x13; 0x1c -> +0x18 ... |
| `0x280f6e54` | edval_controller | H | created function; defaults kind(+0x10)=2, target(+0x14)=-1. 0x18/0x62 target pos -> +0x14; 0x1a -> +0x24 and +0x18=-2/-3; 0x1c param -> +0x1c, kind 0; 0x5e u16 id -> ... |
| `0x280f71a8` | edval_globalEq | H | (was edval_globals48 L) validator of 0x48-0x4d: 0x76 -> +0x10 (one byte), 0x77 -> +0x14 typed value, 0x3f -> +0x1c; other keys -3 |
| `0x280f73f8` | edval_blockPosDefault1 | H | (was edval_cmd53 L) 0x62 or 0x18 pos -> +0x10, default 1; other keys -3; for 0x53/0x54 |
| `0x280f74c4` | edval_globalsBlob | H | fixmap 1 {0x6e str16} only: length -> +0x10, data offset -> +0x12; anything else -3 |
| `0x280f76a0` | edval_snapshot | H | 0x5c snapshot -> ctx+0x10 (<8 else -3); 0x6d str -> copied to +0x14 (17 B); 0x42 -> +0x25 (0..11 else -3) |
| `0x280f7918` | edval_favoriteBlock | H | 0x76 favourite idx -> ctx+0x10; 0x62 block position -> +0x14; 0x1f -> +0x1a insert flag; 0x6d fixstr name (offset +0x18, must be last) |
| `0x280f9260` | stompSerializer_switch | H | 0x21 reply builder: node {0x3b on, 0x44 type, 0x42 RGB int, 0x45 target}; target {0x6d} / {0x6d,0x62,0x1d,0x1a,0x1c,0x78{...}} / type 4 {0x6d,0x62,0x5e,0x78} |
| `0x280f9d30` | fsStomp_writeSwitchRecord | H | (model, fs, rec): momentary +0, label flag +1, label +2, colour flag +0x13, colour +0x14, count +0x15, nodes at +0x18 step 0x3c -> slot and node list |
| `0x280fad4c` | globalSerializer_applyAll | H | parses {set 0..4: \[{id: value}...\]} and sets each (set 0 reset first, 0x28150f48); same sets as 0x55 |
| `0x28100940` | signalFlow_packEntry | H | writes {19, \[28\], 20}; type 6 body via 0x280fff68 |
| `0x28101080` | signalFlow_unpackElementRecord | H | block/element record msgpack -> 0x122-B record: 0x13 kind (0 in A,1 out A,2 split,3 merge,4,5,6 block,7,8 empty), 0x1c u32 at +1, 0x14 body by kind (6: 0x28100064) |
| `0x28104358` | preset_rename | H | renames in the setlist file only (the preset file holds no name) |
| `0x281043ec` | select_block | H | (pos, row): stores the selection and posts preset-manager message {3, 0x13, new pos, old pos, row, old row} |
| `0x28107904` | presetMarket_setInfo | M | (file, 0x7b market flag, 0x7c bool, 0x7d u32) -> 0x28102ddc on the marketplace index; called from the 0x05/0x08 validator. Field meanings beyond the flag not traced |
| `0x28109f84` | msgRouter_rxTask | H | splits a transfer into messages (pad 4), routes by dst/mask |
| `0x2810aa54` | msgStreamPort_read | H | port vt\[0\]: copies out of the rx ring (port+0x30); waits on port+0xC with no timeout while the stream is open and the ring is empty |
| `0x2810f3cc` | bulkUsb_onIpcRx | H | M4; no Ghidra function; reads payload, calls usbLink_rx |
| `0x28139548` | helixCore_copyToClipboard | H | (preset, pos): reads the element record (0x2813f9ec) into the core's clipboard core+0x50ec (0x122 B) |
| `0x281395e0` | helixCore_pasteFromClipboard | H | (preset, pos): kind must fit (-303); empty clipboard (kind 8) goes to 0x2814477c instead (removes the element: inferred, M); else applies the record (0x28144f50) and ... |
| `0x2813abdc` | helixCore_setParam | M | (preset, position, paramRef{model sel -2/-3, ...}, value{u8 type,val}): set one parameter of the element at a position; split/merge positions special-cased; block path ... |
| `0x2813c564` | helixCore_kindFitsPosition | H | may record kind k go to an element of this kind: block positions take 6/7, kind 8 (empty) fits anywhere, path kinds per tables |
| `0x2813e2e4` | helixCore_posToElement | H | position -> {kind, index}: 0/20 input (0), 9/29 output (1), 10/30 split (2), 19/39 merge (3), others block (6, index) |
| `0x28148154` | helixCoreExt_tempoBracket | M | (repo name BRACKET) |
| `0x2814bc04` | core_favLinksInsert | H | walks the 32 core blocks (0x54 B, link at +0x64): link==a -> b, links >= b +1 |
| `0x2814bc38` | core_favLinksAfterDelete | H | links > idx decremented |
| `0x2814bc60` | core_favLinksClear | H | links == idx set to -1 |
| `0x28150930` | setting_resetToDefault | H | (core,id,src) writes a setting's stored default (main, 0x96, 0xbe and 0xfa stores) |
| `0x2818a32c` | g_navRequestedOverlay | H |  |
| `0x2818f838` | appBgModelCache_ready | M | byte flag written by the 'appBackgroundModelCache' set-up 0x28093f9c / task 0x28093f08; 0x56 refuses (-116) until it is 1; 0x2818f839 = pause byte set by 0x56 while ... |
| `0x281c927c` | g_usbCmdTable | H | (see the note) |
