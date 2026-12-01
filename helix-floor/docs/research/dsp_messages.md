# ARM->DSP messages and the IR path

This note covers how the Floor's ARM main program sends messages to the two SHARC DSPs, and how a User IR
travels from the ARM into DSP memory. It applies to firmware 3.80.0 only. ARM addresses are in Entry 0 (the ARM
main program): the kernel and DSP link driver sit in local SRAM (`0x1000xxxx`) and the app sits in SDRAM
(`0x28xxxxxx`). ARM code is Thumb, so the addresses here are even; add 1 to call one. DSP addresses are SHARC
addresses in Entry 2, which both SHARCs boot (already in FINDINGS.md). DSP code addresses are short-word (`sw:`)
addresses of the VISA code. DSP data addresses (`DM`) are normal-word (32-bit) data-memory addresses. Some of this
is already published: FINDINGS.md has the DSP IR flag table and data base, and the send veneer and the IR
sender (2026-12-01). This note adds the message format, the sub-commands, the DSP-side handlers and
the bound checks.


## At a glance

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
    D0->>D0: dispatcher sw:0017814c, type 0x21, IR load sw:0017a459 (slot >= 128 refused)
    D1->>D1: the same
    Note over ARM,D1: at every boot the loop 0x2809c0d0 sends all 128 slots this way, and a delete sends 0xF1 {2, slot}
```

## Key facts

- **Layers.** [verified offline] App code calls thin wrappers at `0x28116710..0x2811684c`. These go through
  the veneer table at `0x281566e0..` into the kernel's DSP manager (`0x1000ca1c..0x1000e200`). The manager
  has one control client per DSP; its vtable at `0x1000f1c8` has 28 slots. Each client writes to a link
  channel: `0x110` for DSP 0, `0x210` for DSP 1. Per-DSP contexts start at `0x28156d28`, `0xA4A8` bytes each.
- **Message framing.** [verified offline] Every ARM->DSP message starts with two header words. Word 0 is
  `type << 24 | length in words`. Word 1 is an argument: a slot id, a reply token, or -1 / -2. The payload
  follows. The client has 26 send methods, one per message type. Stock code sends 16 of these types:
  `03 04 05 08 0E 0F 10 11 12 13 18 21 22 23 27 28`. The others (`01 02 06 07 09 0A 0B 0C 0D 20`) have a
  client method but no caller.
- **The types that matter for features.** Read from the code [verified offline]:
  - `0x05`: set one parameter. All blob values (tag 6) go this way.
  - `0x28`: batched parameter set. Up to `0x360` queued 12-byte `{slot, param, value}` entries per DSP.
  - `0x0E`: subscribe to a slot output (meters, looper state and so on).
  - `0x18`: load the root graph at bring-up.
  - `0x21`: sub-command (see below).

  Strong inferences [inferred]:
  - `0x03` / `0x13`: load a model or harness class into a slot.
  - `0x04`: create a composite's members.
  - `0x23`: route a child slot inside the root (signal flow).
  - `0x0F`: clear a slot's subscriptions.
  - `0x22`: handshake at bring-up.
- **Send API.** [verified offline] The call is `0x281567b0(dsp, sub, value*)`, a veneer to the kernel at
  `0x1000dfa0`; the app-level wrapper is `0x281167dc`.
  - `dsp` is 0 or 1. Anything above 1 returns -4.
  - `value` is a tagged value `{u8 tag, ...}`. Tags 1, 2, 3, 5, 7, 8 and 9 are 4-byte scalars held inline;
    tag 1 is bool, 2 int and 3 float. Tag 4 is a string passed by pointer. Tag 6 is a blob passed by pointer:
    `{u8 6, ptr buf}`, where `buf[0]` is the payload length in words minus 1. The kernel sends
    `(buf[0]+1)*4` bytes.
  - The result is a type `0x21` message: header `{0x21000000 | len_words, 0xFFFFFFFF}`, then one word `sub`,
    then the payload.
  - The kernel takes no lock. Callers must lock. The IR sender takes `0x2818f8b8`, then `0x2818f8b0` around
    the send.
- **Type 0x21 sub-commands sent by stock code.** Seven are sent: `0x0F 0x10 0x11 0x12 0x84 0xF0 0xF1`.
  - `0x10` is the tempo-change bracket, sent to both DSPs by `0x28125af4`. It's the one the repo's clk_stop
    fix uses. [verified offline]
  - `0x0F` holds or mutes a DSP's output while the graph is rebuilt. A refcount per DSP is kept by
    `0x28125be4`. [inferred]
  - `0x84` carries tempo / BPM to both DSPs, from `0x2813c5e0`. [inferred]
  - `0xF0` loads an IR and `0xF1` clears one. [verified offline]
  - The purpose of `0x11` and `0x12` is unknown (see open questions).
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
  sending. Other places with the same 128 limit:
  - the name -> slot lookup `0x2809baa0` (loops 128 times);
  - the delete `0x2809bb74`;
  - the clear-all `0x2809b824`;
  - the boot load `0x2809c0d0`.
- **DSP slot bound.** [verified on a unit] The DSP's IR load refuses a slot of 128 or more with -46. It
  also refuses `n > 0x800` [verified offline]. On the unit, a capture sent as slot 128 could not be played. A test played
  slot 1 after the send and it stayed silent, so slot 128 doesn't wrap round to slot 0.
- **DSP dispatcher.** The host-message switch is at `sw:0017814c`. It takes the type from the top byte of
  word 0 and the length from the low 24 bits. The handlers for types 1..40 are listed in a table at
  `DM 0xc7eb6`; it was read from a live unit [verified on a unit]. Unlisted types go to the default handler
  `sw:0017814e`. The type `0x21` handler is `sw:00178adb`; it receives into a buffer of `0x1000` words.
  [verified offline] Sub-commands are dispatched like this:
  - `0xF0` and `0xF1` have their own branches;
  - subs below `0x80` use a table at `DM 0xc7eeb`;
  - subs `0x80..0x84` use a table at `DM 0xc7eef`.
- **DSP IR functions.** [verified offline] Load `sw:0017a459` (called as `0x17a457`), slot pointer
  `sw:0017a4a9`, clear `sw:0017a4d8`, init `sw:0017a517` (run from the reset code).
  - Slot `s` uses `0x800` words at `DM 0x2AFA02 + s*0x800`. The samples are stored from the top of the slot
    downwards, and the unused words are zeroed.
  - A per-slot flag word at `DM 0x2AF982 + s` is set on load and cleared on clear.
  - A read-back of slot index 127 (`DM 0x2EF202`, `0x800` words) after a load matched bit for bit. [verified
    on a unit]
- **DSP memory after the IR area.** [verified on a unit, one light preset only] The IR area ends at
  `DM 0x2EFA02`.
  - `0x2EFA02..0x2F4201` is in use: a table of 9-word records that changed between two reads.
  - `0x2F4202..0x300000` (about 48.6k words) did not change between two reads a minute apart, with a 1-block
    preset. It's a candidate free area, not a proven one.
  - Boot-time heap registration is in `sw:0017a099`. Its region table is `{start, end, current}` triplets at
    `DM 0x9da2f..0x9da4b`. One of these regions ends at the IR flag table (`0x2AF982`). [verified offline]
- **Replies (DSP->ARM).** [verified offline] Each DSP has a receive thread, `0x1000cc74`. Every frame starts
  with `{kind, n_words}`:
  - kind 0 is a notification (meter or watched-output values), routed by the slot key `id | gen<<16`;
  - kind -2 is an asynchronous error;
  - any other kind is a reply token for a synchronous request (types `0x08` and `0x22`).
- **What a NAM-load message would need.** [inferred]
  - ARM side: reuse the send API with a new sub-command (for example `0xF2`) and a tag-6 blob. Send it to
    both DSPs under the same locks as the IR sender. No kernel change is needed.
  - DSP side: a new branch in the `0x21` handler, plus a destination region outside the IR slots.
  - Size: the stock IR path already sends messages of up to `0x804` words. Anything bigger than the
    `0x1000`-word receive buffer has to be chunked, for example `{id, offset, n, data}` per message.
  - Alternative: a tag-6 blob parameter (type `0x05`) on the NAM block. The cab-IR path at `0x2813eff0`
    already sends a `0x400`-sample IR this way. That gives delivery per block, but it has to fit in one
    message.
  - Keep the 128-slot IR machinery as it is. The NAM block's current capture select is the IR `Index`
    parameter (1..128), so it shares the User IR slots.

## Open questions

1. What the DSP does with the types the ARM never sends (`01 02 06 07 09 0A 0B 0C 0D 19 20`). Their
   handlers exist.
2. The purpose of sub-commands `0x11` and `0x12`. The payload layouts of the resource-cache types `0x10`,
   `0x11`, `0x12` and `0x27`.
3. Who registers the asynchronous reply listeners in the DSP context. No direct writer has been found.
4. Whether `DM 0x2F4202..0x300000` is really free. It has not been checked with heavy presets or after a
   power cycle. The heap map from `sw:0017a099` still has to be checked against it.
5. Where the UI fills a `dynamicList` parameter (the IR names). A NAM select parameter with its own list
   needs this.
6. The roughly 5% of the DSP code that isn't decoded yet.

## Addresses

The addresses this note uses (**M** = inferred). The full high-confidence list for this part is [addresses/dsp_messages.md](addresses/dsp_messages.md).

| Address | Name | | What |
|---|---|---|---|
| `0x1000ca1c` | dspSlot_createMembers | M | walks composite child records (10010c0c), sends type 0x04 in groups of 12 via 10010430 |
| `0x1000cc74` | dspMgr_rxThread | H | per-DSP receive loop: kind 0 notification, -2 error, else reply token + listeners at ctx+0x24c |
| `0x1000dfa0` | dspMgr_sendCommand | H | type 0x21 sub-command; veneer 281567b0, wrapper 281167dc |
| `0x1000e200` | dspMgr_init | H | dspRes_init (Entry 5), both contexts, rx tasks prio 0x41; veneer 28156a48 |
| `0x1000f1c8` | dspCtl_vtable | H | data: 28-entry vtable |
| `0x2809b824` | appIR_clearAllOnDsp | H | sub 0xF1 for slots 0..127 on both DSPs |
| `0x2809baa0` | appIR_findByName | H | returns 1..128 or -1 |
| `0x2809bb74` | appIR_deleteSlot | H | sub 0xF1, slot < 0x80 |
| `0x2809be54` | appIR_sendToDsp | H | sub 0xF0 to both DSPs, slot <= 0x7f |
| `0x28116710` | appDspIf_getRootSlot | H | -> 1000e1ac |
| `0x281167dc` | appDspIf_sendCommand | H | -> 1000dfa0 (type 0x21) |
| `0x2811684c` | appDspIf_getParamRecord | M | -> 10010da8 |
| `0x28125af4` | appDsp_sendTempoBracket | M | sub 0x10 |
| `0x28125be4` | appDsp_sendMute | M | sub 0x0f refcounted |
| `0x2813c5e0` | helixCoreInt_setGlobalDspSetting | M | ids 0xe/0xf/0x10 -> sub 0x84 (tempo) to both DSPs |
| `0x2813eff0` | helixCoreInt_sendCabIr | M | builds 0x400-sample cab IR, sends as tag-6 param |
