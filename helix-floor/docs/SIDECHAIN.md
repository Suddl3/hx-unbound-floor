# Sidechain blocks (mix letter K)

19 stock blocks, mono and stereo, that react to another input than their own signal: 38 blocks in all. The builder page adds them with one box, "Add
the Sidechain blocks"; `build_floor2.py --mix` with the letter K at the end of one of the page's two mixes (`SPMNLVK`, `SMNLFIVK`). **Off by default.**
A build without K is byte for byte the build it was before they existed.

The stock blocks stay as they are, and so do their numbers in presets. (One exception, hidden in stock: Transient Shaper, below.)

## On the Floor

- The blocks are in a new folder, **Sidechain**, in Dynamics, Filter, Modulation and Delay. The title of an open block says "SC": Hard Gate SC.
- Each has the knobs of its stock block, then four more:

| Knob | What it does |
|---|---|
| **Sidechain** | What the block listens to: Self (default: the block's own signal, as in stock), Guitar, Aux, Mic, Return 1, Return 2, Return 3, Return 4, Return 1-2, Return 3-4, USB 1-2, USB 3-4, USB 5-6, USB 7-8 |
| **Low Cut** | Low cut for the sidechain signal, up to 1 kHz; at its lowest value it is Off |
| **High Cut** | High cut for the sidechain signal, down to 1 kHz; at its highest value it is Off. (Ducked Delay has a Low Cut and a High Cut of its own, so there these two are SC Low Cut and SC High Cut) |
| **SC Listen** | On: you hear the sidechain signal, after the two cuts, in the headphones instead of the mix |

- **The sidechain signal is only listened to**, it is never mixed into the sound. The two cuts change only what the block hears. A pair (Return 1-2, USB
  3-4) keeps its sides apart in the blocks whose stereo version has a detector for each side; the others use the mix of both.
- Every source works on either path.
- **SC Listen is a help for setting up, so it can't stay on by accident.** It is never saved: not in a preset, a snapshot, a favorite, a user default or a
  copied block. Only one block can have it on. While it is on, the screen shows "SC Listen On" every few seconds. **Clear Listen**, on the second
  page of every Action panel, turns it off wherever it is.
- **Global Settings > Ins/Outs, page 3, SC Listen Output**: where SC Listen plays: Phones (default), Phones+1/4", Phones+XLR or Phones+Digital. The
  other outputs go on playing the mix.
- **Presets.** A preset stores a block by its number (below). On a build without K, or on Line 6's firmware, these blocks are missing from it.

## The blocks

Each line: the block's number in presets and its DSP cost, stock block → Sidechain block. The sidechain adds 135 to 220, about 2% of a path's DSP; 3-Band
Comp more (4 and 7%), since its crossover filters are there twice.

| Folder | Block | Mono | Cost | Stereo | Cost |
|---|---|---|---|---|---|
| Dynamics | Hard Gate | 382 | 115 → 250 | 868 | 218 → 353 |
| Dynamics | Noise Gate | 866 | 150 → 285 | 867 | 190 → 325 |
| Dynamics | Deluxe Comp | 836 | 175 → 320 | 837 | 297 → 497 |
| Dynamics | Autoswell | 844 | 180 → 325 | 845 | 215 → 415 |
| Dynamics | Horizon Gate | 846 | 300 → 445 | 847 | 500 → 700 |
| Dynamics | Rochester Comp | 848 | 450 → 595 | 849 | 900 → 1100 |
| Dynamics | Kinky Comp | 850 | 535 → 680 | 851 | 1010 → 1210 |
| Dynamics | LA Studio Comp | 834 | 578 → 723 | 835 | 1080 → 1280 |
| Dynamics | Red Squeeze | 852 | 897 → 1042 | 853 | 1223 → 1423 |
| Dynamics | 3-Band Comp | 854 | 400 → 765 | 855 | 800 → 1440 |
| Dynamics | Ampeg Opto Comp | 856 | 600 → 755 | 857 | 950 → 1170 |
| Dynamics | Transient Shaper | 869 | 2150 → 2295 | 870 | 3950 → 4150 |
| Filter | Mutant Filter | 838 | 179 → 324 | 839 | 263 → 463 |
| Filter | Mystery Filter | 840 | 181 → 326 | 841 | 261 → 461 |
| Filter | Autofilter | 842 | 280 → 425 | 843 | 425 → 625 |
| Modulation | Dynamix Flanger | 860 | 390 → 535 | 861 | 530 → 730 |
| Delay | Ducked Delay | 858 | 286 → 431 | 859 | 448 → 648 |
| Delay | Adriatic Swell | 862 | 640 → 785 | 863 | 1120 → 1320 |
| Delay | Vintage Swell | 864 | 405 → 550 | 865 | 730 → 930 |

- **Numbers above 832** are new. Stock knows 0 to 832, and 833 means "no block"; the free ones below are nearly all in use by the NAM blocks. The builder
  moves the two tables that are indexed by the number and raises the checks (`more_ids.py`); saved user defaults work for them too. Only Hard Gate's mono
  block has a free number of stock's (382).
- **Five numbers moved on 2027-01-01**, because HXtra bass has blocks on the old ones: Noise Gate (was 381, stereo 605), Hard Gate Stereo (518),
  Transient Shaper (586, stereo 587). **A preset saved with one of these five on an earlier build comes up with no blocks at all** (measured on a
  Floor; the stored preset stays as it is until you save over it). Before the update, take the block out of such a preset and save it, then put the block in
  again afterwards.
- **Transient Shaper** is a finished block of Line 6's (586, 587) that no list of the Floor shows; it stays as it is. In the stereo one Attack and Sustain
  work on the left side only; in the Sidechain version they work on both.
- **3-Band Comp Stereo** is a copy of the stock block after the builder has fixed its fault ([STOCK_3BAND.md](STOCK_3BAND.md)), so here too the low
  band's crossover follows Lo X Freq on both sides.

### What each block does with the sidechain signal

A mono block hears the mix of a pair, so a pair with only one side playing counts 6 dB less. The stereo blocks:

| Block | A pair in the stereo block | Good to know |
|---|---|---|
| Hard Gate, Noise Gate | One detector on the mix of both sides, as stock | |
| Deluxe Comp | The louder side works both channels | |
| Autoswell | Both sides added, one swell for both channels | |
| Horizon Gate | Left works left, right works right, as stock | Mode's filters and Sensitivity work on the sidechain signal |
| Mutant Filter, Mystery Filter, Autofilter | The louder side moves both filters | Mutant Filter reacts strongly to very low lows (Low Cut helps); its Gain and Drive work on both signals |
| Rochester Comp, Kinky Comp, LA Studio Comp, Red Squeeze | The louder side works both channels | Another source than Self skips the block's first tone filters |
| 3-Band Comp | Left works left, right works right; with Detector on Link (its default) the louder side works both | The sidechain signal is split in three bands too, and each band works its own band of the sound |
| Ampeg Opto Comp | Left works left, right works right, as stock | Compression works on both signals |
| Transient Shaper | Left shapes left, right shapes right | By far the heaviest: the stereo one takes 46% of a path |
| Dynamix Flanger | The louder side moves both channels | Works with Ctl Select on Envelope; the mono block starts on LFO |
| Ducked Delay | Left ducks left, right ducks right | It turns the repeats down, not the dry sound |
| Adriatic Swell, Vintage Swell | One swell for both channels, on the mix | The swell is in front of the delay, so with a silent sidechain signal there is no dry sound either |

## How it works

**The sidechain signal** (`key_tap.py`, `input_tap.py`). KeyTap is a small DSP primitive in the code of two primitives that no graph uses (`0x100`, `0x209`; 57
instructions). A block has two, one per side. For the chosen input it jumps into Line 6's own reader of that input on DSP 0, or into their link receive on DSP 1. For
Self it returns at once, and the block's own signal stays in the buffer.

**A block** (`stage_sidechain.py`, `model_blob.py`, `graph_lib.py`) is its stock block's graph and model data, copied, with KeyTap and the two cuts (Line 6's
own filter) put in before the detector. Each knob still reaches the stock parts it reached before. The database entry is the stock one with the new knobs.
`db_pack.py` packs the model database, which would be full otherwise.

**SC Listen** (`key_listen.py`, `key_listen_out.py`). The block writes its sidechain signal, and a flag, to a stereo bus that nothing else uses (11). Where the flag is
on, the read of the headphones' bus plays that instead of the mix; the reads of the other outputs do so when SC Listen Output says it. The code is in an unused primitive
(`0x105`) and in two functions of the C library that nothing calls (`scripts/dsp_dead_code.py` finds such code).

**The guards** (`key_listen_arm.py` and the `*_arm.py` modules it places) are on the ARM: in saving and loading a preset, the copies of a path, copy and paste, controller and
snapshot assignments, the one-block rule, Clear Listen and the message. The table of the blocks they cover is `listen_table_arm.py`.

**SC Listen Output** is a normal setting of the settings framework (`key_listen_settings.py`: pack word 132, bits 25 and 26), sent to the DSP when it changes and at
the start (`listen_store_arm.py`).

**With NAM Full** (`full_classes.py`): the added graphs move two tables that NAM Full finds by a fixed address (its check of the block records, and the built-in capture on the
memory card). The builder sets both to the new places and compares them on the finished image.

`build_floor2.py` runs `stage_sidechain.py` before `stage_main.py`, `stage_sidechain.py --graphs` near the end (the two system graphs), and `--check` on the finished image.

## Checks

- In the build: hashes of all stock code and rows that are replaced; KeyTap and the Listen code run in the SHARC simulator against Line 6's own readers, every input on both
  DSPs; no stock graph, model or block row changes but the ones named here; every knob reaches the parts it should; `--check` compares the finished image again.
- `tests/test_floor_sidechain.py`, `test_floor_key_names.py`, `test_floor_more_ids.py`, `test_floor_key_defaults.py`, `test_full_with_sidechain.py`: the stages with a stock
  file (`HX_FLOOR_HXF`), broken versions of the DSP code that the simulator has to catch, and the saved defaults with a power cut at every write. The guards' own tests
  (`helix-floor/floor/test_*guard.py` and others) run in capstone's Thumb interpreter.
- `scripts/primitive_audit.py STOCK.hxf BUILD.hxf` lists each DSP primitive in use whose code a build changed, with the blocks that run it.

## Limits

- Floor only. HX Edit doesn't know the blocks.
- No Digital (S/PDIF, AES) and no Variax sources yet. The list of sources only ever grows at its end, since presets store the position.
- KeyTap takes no sidechain signal from another block or path, only from an input.
