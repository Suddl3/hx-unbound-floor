# Memory: segments, stacks, free RAM, the boot state, running from RAM

The main program (Entry 0) of firmware 3.80.0: where its parts live, which RAM a feature can use, how the boot decides
on a reset, and what "running a build from RAM" can and can't mean on the Floor. The segment layout itself is in
[FINDINGS.md](../FINDINGS.md) ("Main program (Entry 0)"); this note adds what was found since.

## Key facts

- **Startup** [verified offline]: the reset code in segment 0 sets the main stack at `0x100011e0`
  (`0x100001e0..0x100011e0`, filled with `0xff` first), zeroes the kernel's `.bss` (to `0x10086a30`) and enters segment 1
  at `0x10088a30` with the first process stack's base and size (`0x10086a30`, `0x2000`): that stack is
  `0x10086a30..0x10088a30`, the gap between the kernel's data and segment 1.
- **A task stack ends where segment 1 ends** [verified on a unit]: the last 4 KB of segment 1's image
  (`0x1008aa38..0x1008ba38`) are zeros in the file and are one task's stack at run time (a guard word at its bottom,
  its task record in bank 1 at about `0x10082b0c`). It grows down from `0x1008ba38`, so it never touches the tail.
- **The segment-1 tail `0x1008ba38..0x10092000` is free at run time** [verified on a unit]. The repo's modules already
  run there (FINDINGS 2026-11-15 called it "unproven"). Evidence, 2026-12-01:
  - no code or data in any segment holds an address in it (a 4-byte scan of all four segments; the few hits are
    instruction bytes that look like addresses);
  - two 32 MB SDRAM dumps taken on the unit: the only pointer into it is the repo's own info module's command handler;
  - bank 1 read back on the unit (`0x10080000..0x1008ba38`): the only word pointing into it is the task stack's top
    above;
  - a pattern written over the free part and checked after a session of normal use, twice: 6,384 words on one build,
    5,808 on another (past the modules there), **0 changed** both times.
- **Free SDRAM** for live tests is `0x29900000..0x2a000000` as FINDINGS says; the repo's tools use parts of it (see
  FINDINGS). `0x29a10000..0x29a20000` was used for module tests on 2026-12-01 without trouble [verified on a unit].
- **The boot state word `0x282c574c`** [verified offline]: built in the boot `0x2811525c` at `0x28115688`. The boot
  clears it, then ORs in bits for power-on footswitch combinations (read with `0x2808c034(key)`, a bit of the switch
  bitmap; which physical switch each key is was not traced):
  - keys `0x24` + `0x25` give `0x100` (bit 8, the "reset Global Settings" combination);
  - `0x26` + `0x27` give `0x600` (bits 9, 10);
  - `0x27` + `0x28` give `0xe00` (bits 9-11);
  - `0x28` + `0x29` give `0xc0f00` (bits 8-11, 18, 19);
  - `0x24` + `0x2b` give `0x2000` (bit 13, "clear all").
- **Seen on a unit.** [verified on a unit, 2026-12-01, read-only memory reads] The boot state word read 0 after a normal restart.

  An empty Globals file 3 adds `0xf00`. Then, when the persistent boot flag (the pending boot request read by
  `0x28110aac`) is set, it **replaces** the word with `flag << 8`, overriding the switches, and the flag is deleted.
  A firmware install ends with flag 1, so an install's first boot and the footswitch globals reset both have state
  `0x100`; nothing later tells them apart. The getters `0x28114a20..` test single bits (bit 8 Globals, 9 setlists,
  10 presets, 11 IRs, 12 rebuild presets, 13 "clear all", 14 load-time measuring (no effect), 16 clear current preset,
  18 user model defaults, 19 Favorites; [storage.md](storage.md) lists what each wipes). The boot shows a message for
  each reset value (`0x28114acc`).
- **The DSPs' memory is not readable from the ARM** with the repo's peek (SDRAM only). It can be read through the audio
  path instead; see FINDINGS 2026-12-01 ("Reading DSP memory through the audio output").

## Running a build from RAM

- **The Stomp's way is closed** [verified on a unit, FINDINGS 2026-11-01]: the Stomp restarts into the processor's USB
  boot loader (`1fc9:000c`) when its program leaves `BootIntoDfu!` at `0x1001ff00`. The Floor's update mode is run by
  the main program itself (it enumerates as Line 6's own device), and a probe build that left the note before every
  software restart came back normally: the Floor's bootloader ignores it. Only the boot-select pins remain.
- **What replaces it** [verified on a unit]: the screen mirror's editor command `0x50` (peek / poke / call, every build
  with `NAM_SCREEN_MIRROR=1`) and `floor/auto/floor_poke.py` (`patch_atomic`, `write_bulk`) load a feature's
  position-independent module into free SDRAM and point its hooks at it, checking the stock bytes first; a restart
  undoes it. FINDINGS' "dev mode only" list are such tests; the IR/NAM filter and the settings framework were proven
  this way before any image was built.
- **Not tried**: a loader inside our own firmware (fed through the same command) that copies a whole new main program
  into place and jumps to its entry, serving changed eMMC entries from RAM as the Stomp's loader does. Nothing rules it
  out; the unknowns are the state the USB, display and DSP links are in after a warm jump, and the clocks the
  bootloader leaves (the bootloader is not in the `.hxf`).

## Addresses

| Address | Name | | What |
|---|---|---|---|
| `0x100001e0` | main stack | H | `0x100001e0..0x100011e0`, initial SP `0x100011e0` (vector table word 0) |
| `0x10086a30` | first process stack | H | `0x10086a30..0x10088a30` (base and size passed to segment 1's entry) |
| `0x10088a30` | segment 1 entry | H | the kernel start the reset code jumps to |
| `0x1008aa38` | task stack | H | 4 KB, top `0x1008ba38` (the end of segment 1); guard word at the bottom |
| `0x1008ba38` | segment-1 tail | H | free to `0x10092000` (see above) |
| `0x282c574c` | boot state | H | reset mode word; bit getters `0x28114a20` (Globals), `0x28114a30`, `0x28114a40`, `0x28114a50`, `0x28114a60`, `0x28114a70`, `0x28114aac` |
| `0x28115688` | boot state set-up | H | inside the boot `0x2811525c`: clear, footswitch bits, then the boot flag |
| `0x2808c034` | key held at boot | H | `(key code)` -> non-zero while held |
| `0x28110aac` | boot request read | H | the persistent boot request (a 1-file store; `demoMode.c` in the firmware's file names, but used only for this), written by `0x28110b60`, deleted at boot by `0x28110c1c` |
| `0x28114acc` | reset message | H | the text shown for each reset value |
