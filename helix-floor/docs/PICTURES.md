# Gear pictures on the Floor

The firmware draws gear pictures in three places:

- **Focus View:** a large picture of the selected block on its category's background scene.
- **Look A's block tiles:** the small pictures in the signal chain.
- **Look A's model list grid.**

All three read a **picture store** kept on the Floor's internal storage (eMMC), past the firmware's partitions. The pictures are **not part of the firmware file.** They are much too big for it, and the builder only ever makes firmware from your own stock file.

The store is loaded once, from a PC. Without it:

- Look A shows the stock block icons and a plain model list.
- Focus View shows no picture.

**Reflashing firmware leaves the store alone.** The Updater writes only the partitions, and the store sits past them. You only load it again to change the pictures.

> **Coming:** a *Send to Floor* button in [HX Edit Unbound](https://github.com/Suddl3/hx-edit-unbound)'s Floor look page, with a progress bar. Until then, the store is loaded with the command-line tools below. The easiest way is to let an AI coding assistant (Claude Code, for one) run them for you, with the prompt at the end.

## What you need

- A Helix Floor running a builder firmware with **DSP meter and Focus View** ticked. New screens (Look A) is optional.
- [HX Edit Unbound](https://github.com/Suddl3/hx-edit-unbound) set up. It supplies the gear pictures, the backgrounds and your NAM capture pictures, and it needs Line 6 HX Edit installed.
- Python 3.10 or newer, and a clone of this repository.
- Your stock `Helix_Floor_v3.80.0_0x7d01f5efb.hxf`, the file you built the firmware from.
- The builder page's **Developer file** (`.live.json`) for the firmware on your Floor. It is under *For developers* after a build.
- About **45 minutes** with the Floor connected over USB and **HX Edit closed**.

## Steps

1. **Make the Floor look file.** In HX Edit Unbound, open **HX Unbound menu → Floor look**, choose the capture pictures and backgrounds you want, and press **Save**. That writes `floor-store.json` into your NAM library folder.
2. **Close HX Edit / HX Edit Unbound.** Only one program can hold the Floor's USB link.
3. **Set up the tools** in this repository:
   ```
   pip install pyusb msgpack libusb-package pillow numpy
   python tools/hxf.py unpack path/to/Helix_Floor_v3.80.0_0x7d01f5efb.hxf helix-floor/build/floor2_stock.l6ia
   ```
   Then save the Developer file as `helix-floor/floor/auto/live.json`.
4. **Write the pictures and backgrounds** (about 40 minutes; the tool prints its progress):
   ```
   python helix-floor/floor/auto/floor_emmc_art.py write --input path/to/floor-store.json
   ```
5. **Write the chain icons** (a few minutes):
   ```
   python helix-floor/floor/auto/floor_emmc_art.py icons --input path/to/floor-store.json
   ```
6. **Power-cycle the Floor.** It reads the store at start-up.

On a Floor running Look A, the write step notices it and makes the pictures for Look A's Focus View, which is higher and shorter: 240 px pictures, centred higher. **If you switch Look A on or off later, run the write step again.** Otherwise the gear sits in a box whose background doesn't line up with the scene around it.

Each step reads its data back and checks it before going on. The store's header is written last, so a run that stops part way leaves the old store, or none, in use. Run the step again.

Don't play or edit on the Floor while it is writing, and leave Focus View off.

**If the Floor stops responding during a run** (blank screen, dead footswitches), power-cycle it. Nothing is written to the storage before a piece has arrived intact. Then run the step again.

### Real-gear pictures (when real-gear names are chosen)

If you build with **Show real-gear names** (see [CUSTOM_NAMES.md](CUSTOM_NAMES.md)), the store can show the real
products too. The real-gear pack lives in its own repository, [HX Unbound Art](https://github.com/Suddl3/hx-unbound-art):
download `real-gear-named.zip` (with brand lettering) or `real-gear-plain.zip` (without) from its Releases and unzip
it. It is a folder of `<render id>.png` pictures (1024 px, square, transparent background) with the same render ids as
the 3D set (`bass_agua51.png`). Don't commit it to this repository or attach it to this repository's releases.

1. **Make the models folder**, the real-gear pack first and the 3D set after it, so a model the pack lacks (Line 6's
   own designs, utilities) keeps its 3D picture instead of falling back to HX Edit's:
   ```
   python helix-floor/floor/auto/hxart_from_pack.py <pack>/named <HX Edit Unbound>/art/helix-gear-art/256 <HX Edit Unbound>/src/helix_model_icons/icons.json <out folder>
   ```
   It prints how many pictures came from each folder. Use `<pack>/plain` for the set without brand logos. Keep
   `<out folder>` outside this repository too.
2. **Point the Floor look file at it.** Either set `"floorLook": {"modelsDir": "<out folder>"}` in HX Edit Unbound's
   `settings.json` before pressing **Save** on the Floor look page, or edit `pictures.models_dir` in `floor-store.json`.
3. **Run steps 4 to 6 above** as usual. The tool scales every picture to the store's size, so the pack's 1024 px
   pictures need no resizing first.

To go back to the 3D pictures, run step 1 with the 3D folder alone (or remove `modelsDir`) and write the store again.

> Use the tools from this repository as of the Look A fix or later. Older copies of `floor_emmc.py` moved data through RAM that Look A's code now uses, which freezes a Floor with Look A installed.

## For an AI coding assistant

Paste this into Claude Code (or another assistant that can run commands), in a clone of this repository:

```
I want to load the gear pictures onto my Helix Floor, following helix-floor/docs/PICTURES.md in this repository.
My Floor look file is at <path to floor-store.json>, my stock firmware file is at <path to the .hxf>, and the
builder page's Developer file is at <path to the .live.json>. HX Edit is closed and the Floor is connected over USB.
Set up the Python packages, unpack the stock file, put the Developer file in place, then run the write step and the
icons step, showing me the progress. Ask me before each step that writes to the Floor, and tell me when to power-cycle.
```

## What is stored where

| What | Where on the eMMC | Written by |
|---|---|---|
| Focus View pictures (256 px, each on its scene) | sector `0x400000` and up | `floor_emmc_art.py write` |
| Chain icons (36 px) | sector `0x440000` and up | `floor_emmc_art.py icons` |
| Background scenes (800 × 480) | `bg_store.BG_STORE` | `floor_emmc_art.py write` (with backgrounds in the Floor look file) |

The firmware's partitions end at sector `0x3B7607`. `floor_emmc.py` refuses to write below `0x400000`.
