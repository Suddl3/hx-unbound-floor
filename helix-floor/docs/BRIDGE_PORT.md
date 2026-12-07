# A second editor port for the link bridge (`NAM_BRIDGE_PORT`)

Status: experimental, **off by default**, not in the browser builder. Built and tested offline (2026-12-06), and
**passed live on one Floor (2026-12-07)**: see "Live result" at the end.

## Why

HX Edit Unbound's link bridge (hx-edit-unbound `docs/LINK_SHARING.md`, draft PR #43 there) wants a second program on the
PC to talk to the Floor while HX Edit is open. A live check on 2026-12-06 showed that the stock firmware serves the
editor on one stream port, `0x03ED`, and that a stream port takes one stream: while HX Edit holds it, a SYN from
another host address is ignored. Without a firmware change, the bridge has to share HX Edit's own stream (design B in
`LINK_SHARING.md`: a proxy that multiplexes inside HX Edit's stream, about 3 to 4 weeks of work). With this flag the
Floor serves the editor a second time on port `0x03F1`, so the bridge opens its own stream and never touches HX Edit's.

## What it does

The stock editor server is instance-based. `appEditServer.c`'s init (`0x280e9080`) fills one 0x50c-byte server object
(`0x281bb7d0`), builds a stream port in it, binds it to `0xED` (`0x03ED`) and starts the generic bandstation server task
(`0x280e9e10`) on it: accept, run a session, close, again. A session reads a service-select message, checks it against
the service table, then hands each message to the service's handler. Editor commands (service 6) go to the command
handler (`0x280ee2a8`), which queues them on one request queue with the port they came from, so each reply goes back
to its own port.

`m4/bridge_port.s` (`bp_init`) replaces the boot's call of that init (`bl 0x280e9080` at `0x28115982`, one 4-byte
patch). It runs stock's init first and returns its result unchanged, then builds a second server the same way:

- a zeroed object of its own, the same callbacks, its own stream port (same buffers, heartbeat 4 s / 1 s and option),
  bound to `0xF1`, so port `0x03F1` (stock binds only `0xED`, `0xEF` and `0xF0`), listening;
- its own copy of the service table, where services 0 and 6 (the two the editor port's entries allow) get their own
  receive buffers: stock's table holds one static buffer per service, which two sessions must not share;
- a mask word of `0x12` at server `+0x1e8`: the stock session refuses a service whose table mask shares a bit with
  it (stock leaves the word 0). That refuses the librarian's services (1, 2, 3, 5; mask `0xef`) and notifications (4;
  `0xf0`) with status `0xff`, and lets the editor's (0 and 6; `0xed`) through. So the bridge port serves editor
  commands only;
- the same server task (`0x280e9e11`, priority `0x19`, a 6 KB stack of its own).

It adds nothing if stock's init failed, or if fewer than 2 of the RTOS's 40 task slots are free: the task creator
(`0x10088cb4`) hangs the unit (`cpsid i; bkpt`) when the table is full, so bp_init counts first and keeps one spare.

**Host address.** The port does not check who connects: like `0x03ED`, it takes the first SYN and keeps that stream.
Nothing else uses `0x03F1` (HX Edit never opens it), so the bridge needs no host filter. Making the port refuse every
host but `0x10F0` would need a hook in the stream port's packet callback; it was left out as not needed.

### The state word

`bp_init` leaves three words at `0x28078498`, which a read-only SDRAM read can check on a unit (`floor_peek.py`, on a
build with the screen mirror):

| Word | Meaning |
|---|---|
| `+0` | 1 = port `0x03F1` up; 2 = stock's init failed (nothing added); 3 = fewer than 2 free task slots (nothing added); `0x81` / `0x82` / `0x83` / `0x84` = the port's constructor / bind / listen / the task failed (stopped there) |
| `+4` | the failing step's result (0 otherwise) |
| `+8` | the free task slots bp_init saw at boot, before taking one |

## Where it lives, and what it costs

| | |
|---|---|
| Code | 320 bytes at `0x28078000` |
| Data | `0x28078400..0x2807a410`: the service-table copy (140 B), service 0's buffer (8 B), the state words, the server object (1,292 B), service 6's buffer (512 B), the task's stack (6,144 B, the editor's size) |
| Region | `0x28078000..0x2807a800` (10 KB), zeros after the code in the image |
| Threads | one RTOS task (priority `0x19`, as the editor's), one of the 40 task slots; it sleeps in accept until a host connects |
| Ports | one more stream port on the port manager's list (the dispatch walks one more entry per packet) |
| CPU | nothing while idle; while the bridge is connected, its heartbeats and its requests |

The region is inside segment 2's unused copy of the DSP program (`0x28000000..0x2807bdc0`; FINDINGS.md, "Where the
relocated tables go"), loaded with the image. `NAM_TABLES_SDRAM` uses the same copy from `0x28001000` (about 56 KB) and
has run on a unit; the two do not meet. Nothing goes into the seg0 cave or after segment 1, so every builder mix keeps
its room, Look A included. The build checks that the region still holds the stock copy's bytes before writing.

## What could go wrong for HX Edit's three streams

1. **One command queue.** Editor commands from both ports run one at a time. A bridge request in front of HX Edit's
   delays HX Edit's reply by that command's run time. The bridge's planned allowlist (`0x17`, `0x4f`, `0x50`: reads)
   keeps those short; a slow command from the bridge would be felt in HX Edit.
2. **One request pool.** Requests are allocated from one pool (`0x281c5674`, "Requests", size not read yet). HX Edit
   keeps at most one in flight; with the bridge there can be two. What happens when the pool is empty is not known.
3. **Commands that remember a port.** Any service-6 command is accepted on `0x03F1`. If a command stores its port for
   later messages (a subscription), a bridge sending it could take those messages away from HX Edit. None is known;
   the bridge's allowlist on the PC is the guard.
4. **The task table.** Stock has 34 task-creation sites, so 35 of 40 slots with ours if every one runs once. If stock
   creates tasks later, at run time, beyond the spare that bp_init leaves, the unit hangs. The state word's `+8`
   shows the free slots at boot.
5. **More traffic.** A fourth open stream adds heartbeats and packets on the shared USB router (its I/O pool size is a
   guess). The live step 1 checks (2026-12-06) never had four streams open at once.
6. **A boot-time change.** bp_init runs at every boot, before the editor works. It returns stock's result whatever
   happens, and adds nothing on any failure, but a wrong call there could still stop a boot. Recovery is the usual:
   footswitches 6 + 12 at power-on, then the stock file (presets survive).

Points 1 to 5 only apply while a bridge is connected. With no host on `0x03F1`, the second server sleeps in accept.

## How it is checked (offline)

- `helix-floor/floor/test_bridge_port.py` (in `tests/test_floor_emulator.py`): bp_init in unicorn with the firmware's
  functions as stubs: the calls and their arguments, the object, the table copy, the state words, callee-saved
  registers and stack alignment; nothing added when stock's init fails, with 0 or 1 free task slots, or when a step fails.
- `tests/test_bridge_port_firmware.py` (needs `HX_FLOOR_HXF`): builds the main program with the flag off and on (only
  the region and the call site differ), then runs **Line 6's own code from the built image** in unicorn, with only the
  RTOS calls stubbed: the boot's init builds both servers (ports `0x03ED` and `0x03F1`, two server tasks); with HX
  Edit's stream open on `0x03ED`, a SYN from `0x10F0` to `0x03ED` is still ignored and a SYN from `0x10F0` to `0x03F1`
  is taken; the bridge's session refuses services 1 to 5 and takes service 6 into its own buffer, handing the command
  handler its own port; the editor's session is unchanged (service 2 and 6 still accepted).
- `bridge_port.check_stock`: the call site, the editor init's eight calls, the functions bp_init calls, the task
  creator's table and slot count, the session's mask test and the whole service table are asserted to be stock 3.80
  before the build writes anything.

Not covered offline: the RTOS (task creation and scheduling), the real USB router, and the command handler's queue
with two ports. Those need a Floor.

## Building

```powershell
$env:NAM_BRIDGE_PORT = "1"
python helix-floor/floor/build_floor2.py path\to\Helix_Floor_v3.80.0_0x7d01f5efb.hxf -o Helix_Floor_bridge_port.hxf
```

with the same other flags as the build the Floor runs now. Please don't share a built `.hxf`.

## The live test (needs a flash: only with the Floor owner's go-ahead)

1. Build as above (the screen mirror on, for step 4), install with Line 6 Updater (Offline Mode, local file).
2. The Floor boots; HX Edit connects and works as before (open it, change a preset, close it).
3. With HX Edit closed: `python helix-floor/floor/auto/floor_peek.py words 0x28078498 3`, expecting `1`, `0` and a
   free-slot count of 2 or more.
4. With HX Edit closed, from hx-edit-unbound: `python src/link_bridge/step1_four_streams.py --live --bridge-port 0x03F1`
   opens HX Edit's three streams and the bridge's fourth on `0x03F1`, and alternates `0x17` (editor) and `0x4f`
   (bridge) for 60 s. Expected: PASS, no stalls. Then the same with `--pipeline` (a request in flight on each port).
5. Back to the previous build if wanted (Updater, or 6 + 12 and the stock file).

## Live result (2026-12-07, Nick's Floor)

- **What was flashed:** his running firmware (builder mix SPMNL with Look A, built at `6e7b23e`, MD5 `21a39fdc`) plus only this module. The file was `bridge-port-20261206-SPMNL.hxf` (MD5 `b79d4c1a`), built from branch `claude/bridge-port-on-6e7b23e`, whose `helix-floor/scripts/build_mix.py` rebuilds `21a39fdc` byte for byte without the flag.
- **The flash:** Line 6 Updater reported success. The flash changed 4 Global Settings rows: id 56 (preset numbering, back to its default) and ids 27 to 29 (the last setlist and preset).
- **State words** at `0x28078498`: `1 0 0x15`. The port is up, with no error and 21 free task slots at boot. They read the same after the tests. Look A came up as before.
- **HX Edit:** HX Edit Unbound connected normally: 33 IR slots checked, preset names and setlists read.
- **Step 1, plain** (hx-edit-unbound, `step1_four_streams.py --live --bridge-port 0x03F1`): **PASS**. HX Edit's three streams and the bridge's on `0x03F1` were open together. 59 replies to `0x17` (editor port) and 59 to `0x4f` (bridge port) in 60 s, slowest 16 ms, 0 stalls.
- **Step 1, `--pipeline`** (a request in flight on each port at once): **PASS**. 118 + 118 replies, slowest 16 ms, 0 stalls.
- **Afterwards:** the Floor was fine.
