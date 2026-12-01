# Floor research index

Notes on the Helix Floor's firmware 3.80.0 (`Helix_Floor_v3.80.0_0x7d01f5efb.hxf`), one per part of the system, for
anyone writing a feature. They carry addresses, sizes, layouts and what things do in our own words, never Line 6 code
or data (see [CONTRIBUTING.md](../../../CONTRIBUTING.md)). The dated log of experiments stays in
[FINDINGS.md](../FINDINGS.md).

| Note | Covers |
|---|---|
| [memory.md](memory.md) | segments, stacks, free RAM (incl. the segment-1 tail, checked on a unit), the boot state word, running from RAM |
| [global_settings.md](global_settings.md) | the settings store, records and limits, saving, resets, the category grid and page tables |
| [editor_protocol.md](editor_protocol.md) | the USB editor protocol: transport, framing, the command table, free command IDs, IR commands |
| [storage.md](storage.md) | the eMMC map, the fixed-slot stores, IR files, presets and IRs, what each reset wipes |
| [dsp_messages.md](dsp_messages.md) | ARM -> DSP messages, the IR load / clear path on both sides, slot bounds |
| [ui.md](ui.md) | render loop, views and layers, framebuffers, events, widgets, the home view, the model browser |
| [addresses/](addresses/) | the full high-confidence address lists for the editor protocol, storage, DSP messages and the UI (incl. the Global Settings screen): an index, not re-checked entry by entry |

## How to read them

- Addresses are firmware 3.80.0. Main-program (Entry 0) addresses are Thumb code addresses: even, add 1 to call.
  DSP addresses (Entry 2) say which SHARC address space they are in.
- Every claim is tagged, as the [ROADMAP](../../../ROADMAP.md) asks:
  - **[verified on a unit]**: tested on a Helix Floor (which test is named);
  - **[verified offline]**: read directly from the code (disassembly, decompiler, emulation);
  - **[inferred]**: a strong inference from the code and how it is used, not checked further.
  Guesses are left out.
- Most of the offline material comes from one mapping pass of the main program (Ghidra and capstone, 2026-12-01). The
  address tables were not re-checked entry by entry; the facts used by a shipped feature or a unit test were.
- Function names are ours. Many begin with the name of the source file the firmware's own error messages give for
  that code (e.g. `appGlobalParams_…`); they are labels for finding things, not Line 6's function names.
- Each note's table lists the addresses its text uses (**H** high confidence, **M** inferred); the full
  high-confidence lists are in [addresses/](addresses/). Diagrams are Mermaid (GitHub draws them).
