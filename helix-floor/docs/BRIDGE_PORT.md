# A second editor port for the link bridge (`NAM_BRIDGE_PORT`)

Status: experimental, **off by default**. Both of the browser builder's builds have it, as part of live look (mix
letter V, with per-block looks, `NAM_BLOCK_LOOK`; needs the meter). Built and tested offline (2026-12-06), and
**passed live on one Floor (2026-12-07)**: see "Live result" at the end. Later that day a faster live test found
replies from the two ports mixed when built at the same moment; "The reply lock" below fixes it, and has run on that
Floor since 2026-12-08 (SPMNL images built with this flag).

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

`bp_init` leaves three words at `0x28078498`, and the reply lock counts in a fourth, which a read-only SDRAM read can
check on a unit (`floor_peek.py`, on a build with the screen mirror):

| Word | Meaning |
|---|---|
| `+0` | 1 = port `0x03F1` up; 2 = stock's init failed (nothing added); 3 = fewer than 2 free task slots (nothing added); `0x81` / `0x82` / `0x83` / `0x84` = the port's constructor / bind / listen / the task failed (stopped there) |
| `+4` | the failing step's result (0 otherwise) |
| `+8` | the free task slots bp_init saw at boot, before taking one |
| `+12` | how many times the reply lock was taken since boot (goes up with every service-6 reply on either port) |

## Where it lives, and what it costs

| | |
|---|---|
| Code | 632 bytes at `0x28078000` (bp_init and the reply lock) |
| Data | `0x28078400..0x2807a410`: the service-table copy (140 B), service 0's buffer (8 B), the state words, the reply lock (`+0x4b0`, 8 B) and its window count (`+0x4b8`), the server object (1,292 B), service 6's buffer (512 B), the task's stack (6,144 B, the editor's size) |
| Stock sites | the boot's call (`0x28115982`) and the reply lock's 12 (below), each checked to be stock 3.80 before the build writes it |
| Region | `0x28078000..0x2807a800` (10 KB), zeros after the code in the image |
| Threads | one RTOS task (priority `0x19`, as the editor's), one of the 40 task slots; it sleeps in accept until a host connects |
| Ports | one more stream port on the port manager's list (the dispatch walks one more entry per packet) |
| CPU | nothing while idle; while the bridge is connected, its heartbeats and its requests |

The region is inside segment 2's unused copy of the DSP program (`0x28000000..0x2807bdc0`; FINDINGS.md, "Where the
relocated tables go"), loaded with the image. `NAM_TABLES_SDRAM` uses the same copy from `0x28001000` (about 56 KB):
to `0x2800ea68` in the pedal mixes and to `0x2800eb98` at most, in NAM Full's mixes, whose NAM folder lists six
items. It has run on a unit, and the two do not meet. Nothing goes into the seg0 cave or after segment 1, so every
builder mix keeps its room, Look A included. The build checks that the region still holds the stock copy's bytes
before writing.

## The reply lock (2026-12-07)

### What the live test showed

With HX Edit on `0x03ED` and a bridge client on `0x03F1` both sending editor requests (the bridge: cmd `0x50`, seq
`0x1400`, about 640 a second), 5,880 bridge replies were right (`83 66 cd 14 00 67 00 68 00` = `{0x66: 0x1400, 0x67: 0,
0x68: 0}`). HX Edit sent `0x17` seq `0x040f` at 18:57:52.939 and got its right reply at .940. At .941 the bridge's
stream got a message of header length 17: `83 66 cd 04 0f 67 00 68 | 83 66 cd 14 00 67 00 68 00`, HX Edit's reply head
in front of ours. Another time a bridge message's header said 9 bytes and 16 came.

### What the two sessions share

Every editor reply is built in the same steps, by stock's reply functions (`0x280ed960` the reply, `0x280edac0` the
error reply through it, `0x280edbc4` the plain ack, `0x280ed704` a reply streamed from a file, `0x280ede04` one per
file) and, through the accessors `0x280ed570` / `0x280ed594` / `0x280ed5b8` / `0x280ed5dc` (PREFIX_RESET), by two more
stock replies (`0x280f3a98`, `0x280f42f0`) and by our mirror (`0x50`..`0x52`) and info (`0x4f`) modules (the
captures store's command `0x13`, `m4/nam_store_cmd.s`, replies through `0x280ed960` / `0x280edac0`, so as stock's
own commands do):

1. empty the service's reply head: length word `0` and the 100-byte buffer zeroed;
2. encode `{0x66: seq, 0x67: status, 0x68: ` into it through the head's encoder (`0x280ed620` with the writer
   `0x281c926c` = `{0x281c9120, 0x280ed461}`, which appends at buffer + length and adds to the length);
3. lock the port's own mutex (server `+0`, the RTOS's recursive mutex), write the 8-byte header with length = head
   length (read now) + the result's length, then the head (its length read again), then the result; flush; unlock.

The heads are static, one per service, set up at boot by `0x280ed488`: `0x281c9114` holds three `{length, buffer,
100}` (service 2: buffer `0x281c9200`; service 6: `0x281c919c`, length at `0x281c9120`; every other service:
`0x281c9138`), `0x281c9264` their three encoders. Line 6 gave each server its own head by giving each service its own,
because each server serves one service. A second server on service 6 shares HX Edit's head, and only step 3 is under
a lock, a per-port one. So a reply that starts while another task is between steps 1 and 3 mixes with it. The live
message is exactly this: our reply (in the bridge's session task, `0x50` is answered there) emptied the head; HX Edit's
`0x17` reply (in another task) emptied it, encoded its 8 bytes and sent them whole (HX Edit's reply was right); ours
then encoded its 8 bytes after them and sent a 16-byte head with its 1-byte result: length 17. The 9-and-16 message is
the same race with the header written between the two encodes (step 3 reads the length twice).
`tests/test_bridge_port_firmware.py` runs stock's own `0x280ed960` from the image (flag off) as two tasks, the first
stopped right after its step 1, and gets the live bytes exactly.

Nothing else on the reply path is shared: the command handler (`0x280ee2a8`) keeps the request's command and seq in
the session's own message record (on the session task's stack) and queued requests carry their port. The service
table's buffers were already per server (bp_init's copy). Service 0 replies with its own stack buffer.

### The fix

One more mutex, BP_LOCK (`0x280784b0`, the RTOS's own recursive kind, zero = free), makes steps 1 to 3 one reply at a
time across both editor ports. bp_init does nothing for it; the build writes 12 stock sites:

| Site | Stock | Becomes |
|---|---|---|
| `0x280ed704`, `0x280ed960`, `0x280edbc4`, `0x280ede04` | the reply functions' first instruction (`push.w`) | `b.w bp_r*`: if the port's session is on service 6 (port `+0x500`), the function runs whole under BP_LOCK (the wrapper passes r0..r3 and two stack words, returns r0); other services go straight on |
| `0x280ed5dc` | PREFIX_RESET's first two instructions | `b.w bp_reset`: for service 6 the caller takes BP_LOCK as a "window" (counted at `0x280784b8`), then the reset runs as stock |
| `0x2810be44` | MsgStreamPort's vtable `+0xc` (message complete, `0x2810b059`) | `bp_flush`: the flush, then the running task's windows end (BP_LOCK given back as many times as it took windows). Every stream port's flush passes here; without a window it costs a load and a compare |
| `0x280f3bd0`, `0x280f4432`, `0x280f4480`, `0x280f44ba`, `0x280f44d2`, `0x280f44fe` | `bl 0x281569f8`: the port unlock of the two stock replies that use PREFIX_RESET | `bl bp_unlock_end`: the unlock, then the windows end; their error paths skip the flush, and a window must never outlive its reply |

So HX Edit's replies go through the same stock code, with BP_LOCK taken first; on a unit where no bridge connects
the lock is never contended. Our modules (mirror, info) are unchanged: their PREFIX_RESET opens the window and their
flush, which they always call, closes it. The captures store's replies go through the patched reply functions and so
run whole under BP_LOCK. NAM Full checks the store's and the info module's stock bytes again on its finished image
(`stage_full`), after this module is written: those checks read the module's sites as their stock bytes when the
module is there as built (`bridge_port.as_stock`), as the code behind each site is still stock.

**Why not a bridge-only fix.** The shared buffer is named by literal in every reply function and is written by HX
Edit's replies too: as long as one side can empty and fill it while the other is between steps 1 and 3, either side's
reply can come out mixed. A per-port head would mean rewriting every user of the buffer; serialising reply building is
the smallest change that covers all of them.

**Lock order.** BP_LOCK is taken only where stock is about to take a port's mutex and holds nothing of its own: at the
start of a reply function, or at PREFIX_RESET in a command that holds the preset model's lock (`0x280f3a98` takes it
first; the order there is model, BP_LOCK, port, as stock's model, port). Nothing takes BP_LOCK while holding a port's
mutex, and BP_LOCK is never held while code takes the model's lock (a reply function only encodes, writes its port and,
for file replies, reads a file stream, which stock already does under the port's mutex). Not taking it whole around
`0x280f3a98` / `0x280f42f0` is on purpose: they take the model's lock before their reply, and another task may hold the
model's lock while replying.

**What it costs.** A reply on one port now waits while the other port's reply is being built and written. Most
replies are a few bytes. Long ones hold the lock for their whole write: a file reply (`0x280ed704` / `0x280ede04`), the
mirror's frame (`0x52`, 768,000 bytes, about 1.6 to 2.4 s), the info reply (`0x4f`, about 4.4 KB). If a stream write
blocks because its host stops reading, the other port's replies wait until that write ends (at worst until the
stream's 4 s timeout closes it). The wrapper adds 32 bytes, and the lock's own call, to the stack of the task
replying. BP_LOCK has no priority inheritance (neither has the port mutex).

**Still shared, by design, and not fixed here.** The mirror's state (its peek window, poke pointer, frame hashes and
last seq) is one for both ports: only one client should use `0x50`..`0x52` at a time. File transfers keep their
state in a static object (`0x281d2b1c` for one of them): a file command should not run on both ports at once. The
bridge's allowlist (`0x17`, `0x4f`, `0x50`) keeps clear of both, except that `0x50` sets the peek window HX Edit's
own `0x52` would read. The picture send's `0x1d` (`auto/floor_check.py`) is allowed too: it reads RAM, keeps its request and
reply in one place in RAM, so one client at a time here as well, and replies through `0x280ed960`.

### How it is checked offline

`tests/test_bridge_port_firmware.py` has a small scheduler: tasks of one priority, each with its own stack, run Line
6's code from the built image; a task stops (as a preemption would) at a chosen address, and the RTOS mutex is modelled
({owner, count}, a task that would wait stops until the owner unlocks; every task waiting fails the test as a deadlock).

- flag off: the bridge's `0x50` reply (`0x280ed960`, seq `0x1400`) stopped right after emptying the head, HX Edit's
  `0x17` reply (seq `0x040f`) meanwhile: our message has header length 17 and exactly the live bytes;
- flag on, before this fix: the same fails with those bytes; with the fix both replies come back whole, both ways
  round, the lock is free afterwards and was taken twice;
- the info module's `0x4f` (`ui_cmd`, the window path) stopped between PREFIX_RESET and its head: before the fix it
  sends HX Edit's head; with it, its own;
- other services pass through without the lock; a window survives another task's flush and ends at its own flush or,
  without one, at `bp_unlock_end`.

`helix-floor/floor/test_bridge_port.py` checks the wrapper alone (registers, stack argument, result, alignment, the
lock calls) and that the 12 patches decode back to the module.

Not covered offline: the RTOS's real scheduling and priorities (which tasks build replies and how they preempt), the
real stream writes (blocking, the USB router), `0x280f3a98` and `0x280f42f0` run whole, and the timing effect on HX
Edit. Those need a Floor: the state word's `+12` should rise with every reply.

## What could go wrong for HX Edit's three streams

1. **One command queue.** Editor commands from both ports run one at a time. A bridge request in front of HX Edit's
   delays HX Edit's reply by that command's run time. The bridge's planned allowlist (`0x17`, `0x4f`, `0x50`: reads)
   keeps those short; a slow command from the bridge would be felt in HX Edit. The captures store's `0x13` writes (a
   capture's sectors on the card, a COMMIT up to about 3.5 s) are such commands. The store's write gate, staging and
   request token are shared by both ports and each reply goes to its own port; a request validated on one port and
   overtaken by the other port's validation before it runs gets no reply and does nothing, and the operations
   never overlap (each holds IR mutex A) [emulator: `test_store_cmd.py` `test_two_ports`]; the PC's allowlist does not send `0x13` on the bridge. Both ports sending store commands on a
   Floor is not tested.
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

7. **The reply lock.** Every service-6 reply now takes one more lock, the same code otherwise. A long reply on one port
   (a file, a mirror frame) delays the other port's replies until it is written; a stuck stream holds them up to its
   timeout. A mistake in the lock (a window that never ends) would stop every editor reply: HX Edit would hang until
   a restart. The offline tests cover the ends of every window kind; only a Floor shows the real tasks.

Points 1 to 5 only apply while a bridge is connected. With no host on `0x03F1`, the second server sleeps in accept.

## How it is checked (offline)

- `helix-floor/floor/test_bridge_port.py` (in `tests/test_floor_emulator.py`): bp_init in unicorn with the firmware's
  functions as stubs: the calls and their arguments, the object, the table copy, the state words, callee-saved
  registers and stack alignment; nothing added when stock's init fails, with 0 or 1 free task slots, or when a step fails.
  On a made-up image, `as_stock` (which lets the captures store's and the info module's stock checks pass on an image
  with the module): the sites read as stock only while the whole module is there as built; the bytes beside a site,
  foreign bytes at a site, another of the lock's sites changed, or no module: the bytes as they are.
- `tests/test_bridge_port_firmware.py` (needs `HX_FLOOR_HXF`): builds the main program with the flag off and on (only
  the region and the call site differ), then runs **Line 6's own code from the built image** in unicorn, with only the
  RTOS calls stubbed: the boot's init builds both servers (ports `0x03ED` and `0x03F1`, two server tasks); with HX
  Edit's stream open on `0x03ED`, a SYN from `0x10F0` to `0x03ED` is still ignored and a SYN from `0x10F0` to `0x03F1`
  is taken; the bridge's session refuses services 1 to 5 and takes service 6 into its own buffer, handing the command
  handler its own port; the editor's session is unchanged (service 2 and 6 still accepted).
- `bridge_port.check_stock`: the call site, the editor init's eight calls, the functions bp_init calls, the task
  creator's table and slot count, the session's mask test and the whole service table are asserted to be stock 3.80
  before the build writes anything; for the reply lock, its 12 sites, the RTOS veneers it calls, MsgStreamPort's
  vtable, and the whole stock reply code (`0x280ed460..0x280ee19c`, `0x280f3a98`, `0x280f42f0`, by SHA-256).
- The reply lock: see "How it is checked offline" above.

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
