# HX Unbound Floor

Custom firmware for the **Line 6 Helix Floor (3.80.0)**, built by patching your own copy of Line 6's stock firmware file on your own computer. Part of the [HX Unbound](https://github.com/Suddl3/hx-unbound) community.

**[Open the firmware builder](https://suddl3.github.io/hx-unbound-floor/floor-web/)** (Chrome or Edge, on a computer).

> **Unofficial and experimental.** Not affiliated with, endorsed by or supported by Line 6 or Yamaha Guitar Group. Installing modified firmware is at your own risk and may void your warranty. No firmware is distributed here, and a built file must never be shared. Rehearse the [recovery](helix-floor/README.md#install-and-recovery) before you install anything.

## New screens (Look A)

The Floor's own screens in [HX Edit Unbound](https://github.com/Suddl3/hx-edit-unbound)'s style, with input and output level meters and a QWERTY keyboard for names. Pictures from a Helix Floor, stretched to the shape of its screen.

Every build of the [firmware builder](https://suddl3.github.io/hx-unbound-floor/floor-web/) has it; **Global Settings > Unbound: Interface** on the Floor switches between Look A and Line 6's screens (Default), and the Floor asks once at the first start. On a PC, [`helix-floor/floor/stage_look.py`](helix-floor/floor/stage_look.py) adds it to a built image. It has run on a Floor with the NAM store, the NAM Lite blocks and NAM Full (the builder's mixes `SPMNLI` and `MNLFI`). Note your Global Settings before installing: an install resets the stock ones to their defaults ([feature settings](helix-floor/docs/SETTINGS.md) keep theirs). Its gear pictures (block tiles, model list, Focus View) come from a picture store loaded separately from a PC: see [Gear pictures on the Floor](helix-floor/docs/PICTURES.md). With the DSP meter, Global Settings has a seventh category, Unbound ([feature settings](helix-floor/docs/SETTINGS.md)): Look A then shows its cards four a row, each picture over its name; the Global Settings picture below shows the six stock categories.

| | |
|---|---|
| ![Home screen with block tiles, knob dials and level meters](helix-floor/docs/look-a/home.png)<br>Home | ![Focus View with the pedal's picture](helix-floor/docs/look-a/focus-view.png)<br>Focus View |
| ![Model list as a grid of pictures](helix-floor/docs/look-a/model-grid.png)<br>Model list | ![Preset list in two columns](helix-floor/docs/look-a/preset-list.png)<br>Preset list |
| ![Input settings as channel strips](helix-floor/docs/look-a/input.png)<br>Input | ![Output settings as channel strips](helix-floor/docs/look-a/output.png)<br>Output |
| ![Merge settings as channel strips](helix-floor/docs/look-a/merge.png)<br>Merge | ![QWERTY keyboard on the Rename Preset screen](helix-floor/docs/look-a/keyboard.png)<br>Rename and Save |
| ![Global Settings as cards](helix-floor/docs/look-a/global-settings.png)<br>Global Settings | ![Command Center as cards](helix-floor/docs/look-a/command-center.png)<br>Command Center |
| ![Global EQ curve](helix-floor/docs/look-a/global-eq.png)<br>Global EQ | |

## Firmware and editor

**This repository owns the Floor firmware. The maintained editor companion is [HX Edit Unbound](https://github.com/Suddl3/hx-edit-unbound)** (formerly hx-edit-nam). Start with [EDITOR.md](EDITOR.md) for the compatible source preview and installation instructions. Do not assume an upstream editor ZIP or a private development candidate is our current Floor editor.

The firmware builds on [savedadodo's Floor port](https://github.com/savedadodo/helix-floor-nam-lite/tree/helix-floor), with its history and attribution retained. The port's README is kept as [README_FLOOR_NAM.md](README_FLOOR_NAM.md). Current build, feature options, install and recovery are in [helix-floor/README.md](helix-floor/README.md).

Merged source includes the PAIR kernel option, custom model names, DSP timing/headroom tools and an **opt-in screen mirror**. Defaults remain conservative: DSP cost 3600; screen mirror disabled. Cost 3250 findings apply to the PAIR layout. Author-reported hardware tests and later offline hardening are distinguished in [REVIEW-2026-11-12.md](REVIEW-2026-11-12.md). Merging source does not authorize or perform a firmware flash.

We maintain the Floor experience across these two repositories, selectively bring in useful upstream features, and offer reusable fixes back. Firmware and editor versions remain separate and are paired by an explicit model/parameter contract; see [EDITOR.md](EDITOR.md).

This repository exists to take the Floor further than NAM, the way [HXtra](https://github.com/wisemandenny/hxtra) took the HX Stomp further: new functionality on the Floor's UI and control processor, not only on its DSPs.

## What we want to build

| Goal | State |
|---|---|
| Keep NAM A2 Lite on the Floor working and in step with the Floor port | Inherited, builds from `main` |
| A feature engine for the Floor's main program (small, self-checking patches, one module per feature), modelled on HXtra's | Not started. HXtra's tooling is on the [`integration/hxtra-tooling`](../../tree/integration/hxtra-tooling) branch to port from |
| A metronome | In every build of the web builder and of `build_floor2.py --mix`; Off until it is switched on at the Floor (Global Settings > Unbound: Metronome) |
| Browsing settings: presets, models and chain blocks load after a chosen delay or on a press, not on every move | In every build of the web builder and of `build_floor2.py --mix`; each is at Default until it is changed at the Floor (Global Settings > Unbound: Browsing). Tested on a Floor with Look A; with the original screens in the emulator only |
| Powercab volume: an expression pedal sets the master volume of Powercab cabs on L6 Link | In every build of the web builder and of `build_floor2.py --mix`; Off until a cab's Vol Source is set at the Floor (Global Settings > Unbound: Powercab). Ran on a Floor with two Powercab 112 Plus cabs on EXP 3; EXP 1 and EXP 2 in the current build in the emulator only |
| More menu options on the NAM blocks, for amp and pedal captures | Not started, scope to be written down |
| A maintained Floor editor, NAM library and TONE3000 workflow | [HX Edit Unbound](https://github.com/Suddl3/hx-edit-unbound) and its [setup guide](https://github.com/Suddl3/hx-edit-unbound/blob/main/docs/FLOOR-SETUP.md): NAM library, TONE3000 browsing, capture artwork, DSP meter and Level presets (a test build, exercised on one Floor) |

The plan, in order, is in [ROADMAP.md](ROADMAP.md). How to work here is in [CONTRIBUTING.md](CONTRIBUTING.md).

## Where this comes from

Each project keeps its own ownership and licence. This repository does not replace any of them.

| Project | Owner | What it is to us |
|---|---|---|
| [hx-stomp-nam-lite](https://github.com/nocaseguy/hx-stomp-nam-lite) | nocaseguy (Derek Bui) | The foundation: the NAM A2 Lite kernel in SHARC assembly, the SHARC assembler and simulator, the `.hxf` tools. Its README is kept as [README_UPSTREAM.md](README_UPSTREAM.md). |
| [helix-floor-nam-lite](https://github.com/savedadodo/helix-floor-nam-lite/tree/helix-floor) | savedadodo | The Helix Floor port (`helix-floor/`, `floor-web/`). `main` here starts from its `helix-floor` branch with the full commit history. |
| [HXtra](https://github.com/wisemandenny/hxtra) | wisemandenny | Custom firmware for the HX Stomp on the same foundation: the feature engine, the main-program patches and the research notes this project learns from. HX Stomp only: its patches do not apply to the Floor as they are. |
| [HX Edit NAM](https://github.com/andreidevs/hx-edit-nam) | andreidevs | Editor upstream; features are reviewed and selectively brought into [our Floor editor fork](https://github.com/Suddl3/hx-edit-unbound). Existing attribution and licence remain intact. |

HX Unbound Floor is to helix-floor-nam-lite what HXtra is to hx-stomp-nam-lite: a separate project layered on top of it. Fixes to the Floor's NAM kernel and DSP work that the plain NAM port can use are offered back to that repository.

This is a standalone repository with imported history, not a GitHub fork, so GitHub does not list it in the hx-stomp-nam-lite fork network. The lineage is in the commit history and in this table.

## Build

**In the browser:** the [firmware builder](https://suddl3.github.io/hx-unbound-floor/floor-web/) builds the firmware from your own
stock file: one firmware with everything in it (mix `SMNLFIV`), the NAM store and NAM Full included. It has two boxes, both off by default.
**Add the Sidechain blocks** (mix letter `K`) adds 38 blocks that react to another input than their own signal
([Sidechain blocks](helix-floor/docs/SIDECHAIN.md)). **Keep my captures in User IR slots** builds `SPMNLV` instead: no NAM store, no NAM Full and no IR filter (they do not all fit without the store).
The second box is temporary: it is there for this release only and is planned to go away with the next firmware release.
What the screens show is set on the Floor, in Global Settings > Unbound ([feature settings](helix-floor/docs/SETTINGS.md)).
The page's source is [floor-web/](floor-web/index.html), published by the manual `pages` workflow. Any other mix of options is
for developers: `build_floor2.py --mix`.

**The NAM store.** Unless the box is ticked, the NAM blocks play the capture at their Model number in the Floor's
NAM store, not in a User IR slot; with it ticked they play captures from User IR slots. Store captures go on the Floor with
[HX Edit Unbound](EDITOR.md)'s NAM store support (Put on Floor); stock HX Edit cannot do it (see
[EDITOR.md](EDITOR.md#nam-store-builds-and-stock-hx-edit)). On a Floor coming from an IR-slot build, captures still in User IR
slots are silent until the editor's Lite migration (Review, then Move) has moved them into the store (each to the number of its
slot where it can, and it tells you which Model to set where it cannot): get it before you install a store build, and run
the migration before you play those presets. Restart the Floor afterwards, so that the model list shows the moved captures by
name. The User IR slots keep their copies. The builder's converter makes User IR `.wav`
files, for the build with the box ticked.

**A NAM block's title.** In every build, the knob panel's title of a selected NAM block reads `NAM Lite`, `NAM Full`,
`NAM L16`, `NAM L14` or `NAM Pedal`, then the capture's name. For the four amp types the name starts at one place, so a
Version knob step changes the word and leaves the name where it is. The word and the title's icon are in NAM's colour: the
Amp icon for the four amp types and a pedal outline for the Pedal; with Look A and a picture store a capture's own
picture takes the icon's place. A NAM block's chain tile, where it would show the plain amp box (a capture without a
picture, or a build without pictures), shows an amp box with its type (Lite, Full, L16, L14) or a pedal with NAM, in
NAM's colour and dimmed as the stock tiles are when bypassed. Look A's model list shows the same drawings for the NAM
models and for captures without a picture ([`title_row.py`](helix-floor/floor/title_row.py)). The Favorites list shows a
favorite made of a NAM block with the title's icon. HX Edit shows the blocks as before.

**On a PC:** you need Python 3.10+, `capstone`, and your own Line 6 stock `Helix_Floor_v3.80.0_0x7d01f5efb.hxf` (MD5 `805caa03e8a30fd6ff7892f32ed5a9f4`):

```bash
PYTHONUTF8=1 python helix-floor/floor/build_floor2.py path/to/Helix_Floor_v3.80.0_0x7d01f5efb.hxf -o Helix_Floor_v3.80.0_NAM2.hxf
```

Details, install and recovery: [helix-floor/README.md](helix-floor/README.md).

## Maintainers

[Suddl3](https://github.com/Suddl3) and [savedadodo](https://github.com/savedadodo). Questions and discussion: the Discord linked from the [HX Unbound hub](https://github.com/Suddl3/hx-unbound).

## Licence

GNU General Public License v3 or later, as the projects it builds on. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
