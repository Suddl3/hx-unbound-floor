# Editor (USB) protocol

This note covers how HX Edit and the repo's host tools talk to the Floor over USB, as the Floor's main program
handles it: Entry 0 of firmware 3.80.0, both the small M0 USB core (`0x2000xxxx`) and the M4 application
(`0x28xxxxxx`). Code is Thumb, so code addresses here are even; add 1 to call one. RAM addresses are given as they
are. FINDINGS.md (2026-11-13/14) already has the table address, the free ids, the reply helpers and the 512-byte
limit. This note adds the layers, the dispatch rules behind that limit and the IR commands, and corrects the table
entry layout.


## At a glance

```mermaid
flowchart TD
    usb["USB vendor bulk on the M0 core<br/>(OUT 0x01 / IN 0x81, 512-byte packets)"] --> ipc["inter-core IPC channel 3<br/>(at most 512 bytes a message)"]
    ipc --> router["message router 0x28109f84<br/>(8-byte header, narrowest mask wins)"]
    router --> stream["stream layer<br/>(SYN / FIN / DATA, sequence per direction)"]
    stream --> svc{"service chosen by the first message"}
    svc -->|"6 editor, port 0xED, 512-byte pieces"| disp["dispatcher 0x280ee2a8<br/>(table 0x281c927c, 20-byte entries)"]
    svc -->|"2 librarian, port 0xEF, 1024-byte pieces"| disp
    disp --> val["validator (+4): runs first,<br/>a negative result = error reply"]
    val --> sync["sync handler (+8): replies itself"]
    val --> async["async handler (+0xC): queued, status 1 now"]
    async --> worker["the Requests worker 0x280e9888<br/>(the result later on the notify stream)"]
    disp -.->|"continuation pieces: no parse, no validator"| sync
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
  it, and hx_ctl works against units. The firmware side was not traced flag by flag.
- **Ports and services.** [verified offline] Stream ports: 0xED (editor server), 0xEF (multiplexer), 0xF0
  (notify). The first message on a stream selects a service (one body byte, 6 at most), and the reply echoes that
  byte. 6 = editor (port 0xED, 512-byte piece buffer), 2 = librarian (0xEF, 1024 bytes), 4 = notify (0xF0; the
  stream that selects it receives async completions). [inferred] 3 = updater, 5 = device identity. A service
  opened on another port than its own is refused. The heartbeat timeout is 4 s.
- **Services 2 and 6 share one dispatcher (`0x280ee2a8`) and one command table.** [verified offline] Every
  command id works on both streams. Only the piece size differs (512 bytes on the editor, 1024 on the librarian).
- **Request and reply.** [verified offline]
  - A service message is `{u16 type, u16 svc, u32 len}` plus a body. Type 1 = request, 2 = echo, 3 = refused;
    replies use type 0.
  - A request body is a msgpack map of exactly three keys: 0x66 seq, 0x64 command id, 0x65 params. **Put 0x65
    last**: the parser records where the params start and does not skip over them.
  - A reply body is `{0x66 seq (msgpack uint16), 0x67 status, 0x68 result}`. Status 0 = ok. 1 = accepted (async:
    the result comes later on the notify stream). 0xFF = error, with result `{0x6F: code}`.
  - Codes seen: -3 bad params, -32 busy, -42 too big, -45 unknown command, -46 slot out of range, -101 export
    refused. Result strings are NUL-terminated, and the NUL counts toward the 31-byte fixstr limit.
- **Async completions.** [verified offline] The notify stream carries `{0x69: 1 (librarian ids) or 0x14 (editor
  ids), 0x6A: {seq, status, result}}` (`0x280edcf8`). [verified on a unit] The host must keep that stream open and
  read it: hx_ctl.py notes that unread notifications hung the unit after about 30 async writes.
- **Command table.** [verified offline] RAM `0x281c927c`, 124 entries of 20 bytes (ids 0x00..0x7B), filled at boot:
  `+0 u8 id`, `+4 validator(stream, ctx)`, `+8 sync_handler(stream, ctx)`, `+0xC async_handler(job, ctx)`. Register
  `0x280ee19c(id, &{validator, sync, async})` copies the 12 bytes to `+4` and stores the id; an id of 0x7C or more
  returns -3. Stock registration runs once at boot (librarian ids through `0x280ee594`, editor ids through
  `0x280f228c`); 112 ids are registered. **Correction to FINDINGS 2026-11-14**: the entry is not `{cmd, handler,
  params check, 0}`. `+4` is the validator, which runs first; `+8` is the sync handler.
- **Dispatch order.** [verified offline] On a request's first piece the dispatcher parses the map into a
  0x170-byte context (seq u16 at `+0xC`, id u8 at `+0xE`, validator results from `+0x10`). Next:
  1. An id above 0x7B is a session pseudo-command (below) or error -45. A missing validator also gives -45.
  2. The validator runs. A negative result gives an error reply.
  3. The sync handler runs if there is one and sends its own reply.
  4. Otherwise the request becomes a job for the "Requests" worker task (`0x280e9888`), and status 1 goes back at
     once. A job holds at most 16 KB, so one piece always fits.
- **Request size limit.** [verified offline] A service reads a message in pieces no bigger than its buffer, and
  only the first piece is parsed and validated. On each later piece, a sync command's handler runs again with an
  **uninitialised** context, and an async command gets the piece as its own job (no context, no status reply). So
  a sync request must fit in one piece. Large data goes either as one async message (the handler keeps state
  across pieces) or as many small sync requests. [verified on a unit] Longer requests to the repo's commands are
  cut with no error (FINDINGS 2026-11-14). [verified offline] The rule above explains it: those commands do their
  work in the validator slot.
- **Free ids.** [verified offline] Stock 3.80 leaves 0x13, 0x1D, 0x1F, 0x20, 0x26, 0x2C, 0x36, 0x37 and 0x4F-0x52
  free. The repo uses 0x4F-0x52, which leaves 8. Going past 0x7B would need both range checks patched (register
  and dispatcher) and RAM past the table: avoid it.
- **Session lock.** [verified offline] Pseudo-command 0xFF takes an exclusive editor or librarian mode (the other
  service gets -32); 0xFE releases it. [inferred] No handler checks the mode: it is a "busy" lock, not a protocol
  requirement.
- **IR commands (librarian ids, usable on both streams).** 128 slots, numbered from 0.
  - `0x09` import, async. [verified offline] Params: 0x70 slot (< 128), 0x6D name (64 characters kept), 0x71
    checksum (32-bit wrapping sum of the sample words), 0x72 channels (1..2), 0x73 length class (1/2/3 = 512 /
    1024 / 2048 samples), 0x6E samples as str16. All six are required; 0x7B/0x7C/0x7D are optional marketplace
    fields. **Put 0x6E last**: everything after the first piece counts as sample data. Handler `0x280eea2c`
    (validator `0x280f12fc`) collects the pieces in a fixed buffer. The store write `0x2809bf18` then checks the sum
    (-3 on a mismatch), writes the file, records the samples' MD5, updates RAM, and sends the IR to both DSPs
    (`0x2809be54`). The result comes on the notify stream. [verified on a unit] A marker IR and RAM dumps around an
    import showed it ending in that DSP send. [verified offline] The buffer holds about 13,320 bytes, and the
    declared length is not checked against it. [inferred] A stereo 2048-sample IR (16 KB) would overrun it: do not
    send more than 13 KB.
  - `0x0A` rename, async, `{0x70, 0x6D}`. [verified offline] Rewrites the 64-byte name in the file and in RAM. It
    always copies 64 bytes from the request, even when the name is shorter. [inferred] HX Edit's 31-character cut is
    an editor-side limit.
  - `0x0B` export, sync, `{0x70, 0x65 flag}`. [verified offline] Streams the samples (the file minus its 512-byte
    header) as one msgpack str. A marketplace slot gives -101 unless the flag is set.
  - `0x0C` info and `0x0D` list, sync. [verified offline] 0x0C gives slot, checksum, name, channels, class and the
    marketplace fields of one slot. 0x0D lists the used slots with name and MD5 hex. [verified on a unit] HX Edit
    Unbound's slot scan reads IR slots through these commands.
  - `0x0F` delete, sync, `{0x70}`. [verified offline] Slot 128 or above gives -46. Deletes the file in the user and
    marketplace stores, clears the RAM and marketplace entries, has both DSPs clear the slot, refreshes the UI.
  - [verified on a unit] NAM captures travel as ordinary user IRs through 0x09 (8,192 bytes, 1 channel).
- **Repo precedent.** [verified offline] `m4/unbound_info.s` (0x4F) and `m4/floor_mirror.s` (0x50-0x52) register
  through an 8-byte trampoline at `0x280ee594` that runs the stock librarian registrations and then registers
  them. `m4/live_bulk.s` replaces entry 0x50's `+8` word (`0x281c98c4`) at run time. They pass `{work, NO_PARAMS,
  0}`, so the work runs in the validator slot. Side effects: a negative return gets a second (error) reply, and
  later pieces skip the work. [verified on a unit] All of these commands are in use on units.
- **Adding a command.** [verified offline unless marked]
  1. Take one free id and put a sub-operation key in the params, so later features need no new ids.
  2. Register `{validator, sync, 0}` or `{validator, 0, async}` after the stock ones, in the `0x280ee594` chain.
     Put the work at `+8` or `+0xC`, and a real or no-op validator at `+4`.
  3. The validator parses the first piece only and writes its results from `ctx+0x10`. The async path copies the
     whole 0x170-byte context into the job.
  4. A sync handler replies with `0x280ed960(stream, seq, status, msgpack bytes, len)`, `0x280edbc4(stream, seq)`
     (ok, nil) or `0x280edac0(stream, seq, err)`; seq is the u16 at `ctx+0xC`.
  5. Keep each sync request within one piece and chunk on the host. [verified on a unit] 496-byte chunks reached
     about 157 KB/s with live_bulk (FINDINGS 2026-11-14).
  6. An async handler copies each piece into its own buffer, with a bound check, and ends with `0x280edcf8`.
  7. For a live test through poke: write `+8`/`+0xC` before `+4` (a NULL validator answers -45), one store per word.
  8. Keep the stack 8-byte aligned at firmware calls. [inferred] Do not block: the session task also answers
     heartbeats.

## Open questions

- What most editor commands do beyond the ones named here (blocks, controllers, footswitches, Command Center,
  favourites, backup). A USB capture of HX Edit doing each action would settle it.
- Does a stereo 2048-sample IR ever reach the import path, or does the buffer extend past 13,320 bytes?
- What the length-class lookup after an import (`0x2809b918`) returns, and what uses it.
- What services 0 and 1 are for (HX Edit's three streams do not use them).
- Where a server's service-allow mask (`server+0x1e8`) is set.
- How the firmware handles the stream-layer flags (`0x2810aa54..0x2810bd2c`); the description above comes from the
  host implementation.
- Whether a sync command's call on a later piece (`0x280ee2d2`, stale context) can run a stock handler twice.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence list for this part is [addresses/editor_protocol.md](addresses/editor_protocol.md).

| Address | Name | | What |
|---|---|---|---|
| `0x2000388c` | usbBulk_init | H | M0; struct 0x200081a0: IPC chan 3, IN 0x81, OUT 0x01, 512-B packets |
| `0x2809b918` | ir_lengthClassSamples | H | {0x200,0x400,0x800}[class] |
| `0x2809be54` | ir_sendToDsps | H | (known) msg 0xF0, slot<=127 |
| `0x2809bf18` | ir_storeWrite | H | (slot, header, data): checksum, data at 0x200, header at 0 |
| `0x280e9888` | usbRequests_workerTask | H | job->fn(job, job->ctx) |
| `0x280ed960` | usbReply_send | H | (stream,seq,status,payload or NULL,len) |
| `0x280edac0` | usbReply_sendError | H | (stream,seq,err) -> status 0xFF {0x6f:err} |
| `0x280edbc4` | usbReply_sendOkNil | H | (stream,seq) |
| `0x280edcf8` | usbNotify_sendCompletion | H | {0x69:1 or 0x14, 0x6a:{seq,status,result}} on notify |
| `0x280ee19c` | usbCmd_register | H | (id<0x7c, {validator,sync,async}) -> table+id*20+4 |
| `0x280ee2a8` | usbSvc_dispatch | H | hf_usbServiceMessageHandler.c; parse {0x66,0x64,0x65}, validator->sync/async; no Ghidra function |
| `0x280ee594` | libCmds_registerAll | H | inits 0x280f0528 + librarian ids; repo trampoline site |
| `0x280eea2c` | libcmd09_importIR | H | async; accumulates, then 0x2809bf18 |
| `0x280f12fc` | libval_importIR | H | {0x70,0x6d,0x6e str16,0x71,0x72,0x73[,0x7b,0x7c,0x7d]} |
| `0x280f228c` | edCmds_registerAll | H | editor ids (0x280f4fe4..0x280f5dbc, 0x280f5914) |
| `0x28109f84` | msgRouter_rxTask | H | splits a transfer into messages (pad 4), routes by dst/mask |
| `0x2810f3cc` | bulkUsb_onIpcRx | H | M4; no Ghidra function; reads payload, calls usbLink_rx |
| `0x281c927c` | g_usbCmdTable | H | 124 x 20 B {u8 id; validator@+4; sync@+8; async@+0xC} |
