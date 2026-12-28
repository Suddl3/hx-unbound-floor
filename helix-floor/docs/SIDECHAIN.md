# Sidechain/Key blocks (`NAM_SIDECHAIN=1`)

A new folder in Dynamics, **Sidechain**, for blocks whose key (sidechain) signal can come from any input.
Step 1 has one block: **Hard Gate Key**, Hard Gate Mono plus a **Key** parameter. The stock Hard Gate stays
stock, so a preset that doesn't need a key pays nothing extra.

Ported from the owner's Hard Gate Mono key work in helix-floor-nam-lite (builds GK3..GK33), redesigned as a separate
block family on one new DSP primitive, **InputTap**. Plan: nam-lite `helix-floor/docs/GATE_KEY_PORT_PLAN.md`
(approved 2026-12-14). Sidechain doesn't depend on Headphones Monitor (`NAM_PHONES_MENU`).

## On the unit

- **Dynamics → Sidechain → Hard Gate** (the block's title reads Hard Gate Key). Its knobs are Hard Gate's (Open, Close, Hold, Decay, Level) plus
  **Key**.
- **Key** picks what the gate listens to:

  | Index | Key | Index | Key |
  |---|---|---|---|
  | 0 | Self (default: as stock Hard Gate) | 4..7 | Return 1..4 |
  | 1 | Guitar | 8..15 | USB 1..8 |
  | 2 | Aux | 16 | Variax |
  | 3 | Mic | 17 | Variax Mags |

  Presets store the index. The builds up to HGT1 had Digital L and R at 8 and 9, so a preset saved with one of them
  needs its Key picked again if it was Digital, USB or Variax. New sources are only ever added at the end.
- **Preset id 382**, DSP cost **140** (Hard Gate: 115).

### Key filters: Low Cut / High Cut (`NAM_KEY_FILTERS=1`, step 2, needs `NAM_SIDECHAIN=1`)

- Two more knobs on Hard Gate Key: **Low Cut** (19.9 Hz = Off .. 1 kHz) and **High Cut** (1 kHz .. 20.1 kHz =
  Off), the EQ "Low and High Cut" block's ranges and labels (short "Hi Cut"). KF1..HPD1 showed them as "Key Low
  Cut" / "Key High Cut", and the Key list showed "S/PDIF L/R"; the owner renamed both on 2026-12-15 (SCL1, labels
  only: presets store the parameter names `KeyLowCut` / `KeyHighCut` and the Key index, which stay). They filter only the key, whichever source it comes from
  (Self too), never the audio. Both at Off, the filters still run at 19.9 Hz and 20.1 kHz: Self then differs from stock below
  100 Hz. `NAM_KEY_CUT_OFF=1` takes them out of the graph at Off, as Line 6's block does (built: KCO1, `KCO_TEST1.md`).
- DSP cost **195** (nam-lite GK11: + 55 for the two biquads). Parameters are now 8 (slots 7 and 8).
- These are nam-lite GK11's filters (passed on the unit 2026-11-24): two stock biquads (primitive `0x102`, copies of
  the EQ block's member 2, 12 dB/oct) as members 3 (high-pass, type 4) and 4 (low-pass, type 3), buffer 1 → 1 after
  InputTap. Core, Level and output become members 5, 6, 7. The model blob sets the biquads' pids (type, frequency,
  gain 0, Q 0.707), and two float inputs on slots 7, 8 write their pid 2. Map word 23 = 5, its member table moved to
  the map's end (the fix GK11 needed). The composite's members, the filters' init records and the knobs' defaults
  are GK11's, member 2 aside (InputTap for GK11's Peek). No DSP code changes.

### Key Listen (`NAM_KEY_LISTEN=1`, step 3, needs `NAM_KEY_FILTERS=1`)

- One more knob: **Key Listen** (Off / On, slot 9). On: the **headphones** play the key (after Key Low / High Cut)
  instead of the mix, so the filters and the source can be set by ear. The main outputs never change. Off: the
  headphones play the mix as before.
- DSP cost **205** (+ 10, as nam-lite GK30). Parameters are now 9.
- **Guards** (nam-lite GK30's, all of them, never without them): Key Listen is never saved On. That holds for
  presets, block copies (user default, Favorites), the whole-flow images, and copy / paste. A loaded preset starts
  Off. Only one block has Listen On: turning one on turns the others off. A controller or snapshot can't turn it
  On. **Clear Listen** sits on every panel's page 2, slot 3. While any Listen is On, the screen shows "Key Listen On"
  every few seconds.
- How: ListenWrite (`0x838`; `0x20f` until 2026-12-25, which broke the wahs: `LISTEN_FIX_2026-12-25.md`) as member 7 adds the key to stereo bus 11 (left key, right 1.0), enabled by root
  port 0. On DSP1 the headphones' bus 10 read becomes ListenRead (`0x105`). Where the flag is on, it plays bus 11
  plus DSP0's part; elsewhere the stock mix. DSP0's part comes over the link on channels 2 / 3: DSP0 member 85 now
  reads bus 11 instead of the unused bus 1. Code: 16 instructions in `0x105`'s code (`0x8ea2d`), 38 in
  an unused square root and sine of the C library (`0x8cd0d`, 45 instructions; until 2026-12-27 in `0x449`'s code, so V Tron and Voice Box were gone). `0x20f`'s, `0x104`'s and `0x449`'s code stay stock. It is GK30's design, with InputTap for Peek and port 0 for port 1.
- `stage_sidechain.py --graphs` changes the two system graphs. It runs last, after Headphones Monitor, which checks
  the stock headphone group. The ARM guards are `key_listen_arm.py`, placed by `stage_main` after segment 1.
  `listen_table_arm.MODELS` lists Hard Gate Key (382, value 8).

### Key Listen Output (`NAM_KEY_LISTEN_OUT=1`, step 4, needs `NAM_KEY_LISTEN=1`)

- **Global Settings → Ins/Outs, page 3, knob 5: Key Listen Output.** Where Key Listen plays the key, besides the
  headphones:

  | Value | Key Listen plays on |
  |---|---|
  | 1 Phones (default) | the headphones only, as without this flag |
  | 2 Phones + 1/4" | the headphones and the 1/4" outputs |
  | 3 Phones + XLR | the headphones and the XLR outputs |
  | 4 Phones + Digital | the headphones and the Digital (S/PDIF / AES) outputs, left and right |

  Same flag rule as on the headphones: where Listen is on, that output plays the key instead of the mix. With
  Listen Off, every output plays the mix whatever this says.
- **Stored in the settings pack** (`key_listen_settings.py`): word 132 bits 25..26, vid 0xBD, `settings.REGISTRY`'s
  `key_listen.output`. The settings framework shows, limits and saves it. Builds up to HGT1 kept it on main-store ID
  120, a pack word since then, so those builds and this one don't read each other's value.
- **DSP:** ListenOut takes ListenRead's place: the same row (`0x200598`) and place (43 instructions at `0x8cd0d`; its
  control's 11 after ListenWrite at `0x8ea2d`). Its control (pid 2) writes the setting's value to word 0 of mono
  bus 11 (`0xe70c2`, used by no graph). On the headphone read (bus 10) it works as ListenRead, then hands bus 11
  over to DSP0's feed. On the 1/4", XLR and Digital L / R reads (DSP1 members 123, 145, 167, 182; bus 5 counts as
  Digital) it replaces the mix only when the value selects that output. Those four reads change type only, so each
  keeps its 1 DM word.
- **HD2_AppDSP1:** a new int parameter `keyListenOutput` (slot 55, 1..4, default 1). In its blob, slot 55 writes
  pid 2 of the four output reads (phonesSelect's input node as the template). The parameter and its strings are
  appended to Entry 4 in place.
- **ARM** (after Key Listen's guards; `listen_store_arm.py`):
  - **W** the store write (`0x2814f448`): a write to pack word 132 also sets HD2_AppDSP1's `keyListenOutput`, under
    the settings lock, only when it differs;
  - **B** boot settings init (`0x28151320`): sends the stored value once.
- `--graphs` does the DSP1 reads, HD2_AppDSP1's blob and Entry 4, and writes hook W's string index into Entry 0.

### Hard Gate Key Stereo (`NAM_KEY_STEREO=1`, needs `NAM_SIDECHAIN=1`; plan [HGK_STEREO_PLAN.md](HGK_STEREO_PLAN.md))

- A second item in Sidechain, after the mono one: **Hard Gate Stereo** (the block's title reads Hard Gate Key).
  It is the stock Hard Gate Stereo with whatever the build gives the mono model: Key, the two key filters, Key
  Listen. One key drives both channels; Key = Self is the stock behaviour (the gate hears L + R).
- **Preset id 518** (383 in the builds up to HGT1; that is NAM A2 Full's now), DSP cost **308** with filters and Listen (Hard Gate Stereo 218 + InputTap 25 + filters 55 +
  Listen 10). Parameters as on mono (same names, slots 6..9), so Listen is value 8 there too.
- How: Hard Gate Stereo's composite (`0x600035`: member 1 sums L + R into buffer 2, cores 2 and 6 take their key
  from buffer 2 and from member 5's copy of it) with InputTap inserted after the sum, writing buffer 2; the filters
  on buffer 2; ListenWrite reading buffer 2 before the output. The model blob is Hard Gate Stereo's with its paths
  renumbered (each knob still writes both cores, Level both Levels; the meter reads the left core). The Table 2 row
  is Hard Gate Stereo's (word 20 bit 16, the stereo flag), the browser item Dynamics → Stereo's.
- The stage is per model since this step (`Model`, `Layout(..., model=)`): both composites go into Blob 0 with one
  move of the composite header table, so with the flag the mono composite sits 7 words later (same content); with
  the flag off the output is byte-identical to SCL1. The Listen guards' table (`listen_table_arm.MODELS`) gets the
  row (518, 8): every guard covers both models, and Listen On on one turns the other's Off.

### Noise Gate Key (`NAM_KEY_NOISE=1`, needs `NAM_SIDECHAIN=1`; [NGK_TEST1.md](NGK_TEST1.md))

- Items after Hard Gate's in the folder: **Noise Gate**, and with `NAM_KEY_STEREO=1` **Noise Gate Stereo**. The stock
  Noise Gate (Threshold, Decay, Level) with whatever the build gives Hard Gate Key: Key, the key filters, Key Listen.
- **Preset ids 381 and 605**, DSP cost **240 / 280** with filters and Listen. The added knobs come right after the
  model's own, so here they are slots 4..7 and Listen is value 6 (`Layout.key_slot`, `listen_table_arm.MODELS`).
- How: Noise Gate's composites have Hard Gate's members and buffers with another core (`0x2720`), so the same insertion
  works. The core listens to its second input and leaves it unchanged (`noise_core_sim.py`, stock code in the
  simulator). No new DSP code.
- With `NAM_KEY_TITLE=1` the block's title reads "Noise Gate Key" (`key_title_arm.py`: one title per model).

## How it works

**InputTap** is a new SHARC primitive (`floor/input_tap.py`).
- It sits in the dead code of two primitives no graph uses:
  - `0x100`, 38 instructions at ISA `0x8d0a5`;
  - `0x209`, 21 instructions at `0x8d3c1`.
- It takes `0x100`'s registry row `0x2000d8`: `[0x100, 0x60fd4d, 0, 0, 0x611246, 0x8d0a5, 4, 0]`.
  - Init is the stock 4-word clear.
  - Control is the link receive's: pid 1 → state word 0. It converts the value to float and truncates it back,
    so an int stays an int.
- Per call it reads the Key index from its state:
  - **0 (Self):** returns at once; the key buffer keeps the gate's own input.
  - **On DSP1:** tail-jumps into the stock link receive for that input's link channel.
  - **On DSP0:** tail-jumps into the stock hardware reader of that input, with zero latency. Its channel goes in
    word 1; the Guitar reader keeps its two state words in words 2 and 3.
  - **Anything else:** 16 zeros.
- **Which DSP it's on:** stock `DM(0xc7360)`, 0 on DSP0 and 1 on DSP1, set at boot. The stock port setup reads the
  same word.

**Hard Gate Key**
- **Composite:** Hard Gate Mono's composite (`0x6000e0`) copied as a new composite, with InputTap inserted as
  member 2. It sits after the self tap, which copies the input into the key buffer 1, and writes buffer 1. The
  core, Level and output follow as members 3, 4, 5.
- **Model blob:** Hard Gate Mono's, renumbered, with two additions:
  - InputTap's tree and sub-list entries, and the member table (map word 23 = 3) moved to the map's end;
  - an int input on slot 6 (Key) writing InputTap's pid 1.

  Stock `HD2_AppDSPFlow2Input` drives its link receives' channel the same way (`linkLChannel` / `linkRChannel`,
  int input → writer → pid 1).
- **Model DB:** `HD2_GateHardGateKeyMono` has Hard Gate Mono's record, parameters and states, plus Key and its
  state.
- **Entry 0:**
  - Table 1 and Table 2 rows;
  - folder index 3 of Dynamics (category 3), named "Sidechain/Key", with the one item. Dynamics has four folder
    slots; stock uses three.

## Checks in the build

`stage_sidechain.py` runs after `stage_kernel`. `stage_main` writes the Entry 0 part, and
`stage_sidechain.py --check` runs on the finished image, after DSP_OPT. They check:
- **Stock bytes:** CRCs of both code regions; the registry rows of `0x100`, `0x209`, `0x236` and `0x232b`.
- **Ids unused:** `0x100` and `0x209` are used by no graph in Blob 0, in Entry 7's I/O graphs or anywhere in
  Entry 6.
- **Simulator (ssim):** InputTap runs against the stock readers and link receive of the same image, for every
  index and out-of-range values, on both DSPs, 4 cycles each. Outputs, reader state, registers and every DM
  write must match. At most 315 instructions a call; Self takes 3.
- **Blob 0:** the SHARC relocation check; no existing composite changes; the new composite's members, buffers,
  init lists and memory (+4 DM words).
- **Model blob:** stock array rules; every old writer still reaches the same member type; Key → InputTap pid 1.
- **Model DB:** read back; the old models are unchanged.
- **With the key filters:** the biquads are the EQ's member 2 (primitive, sizes, no init list), buffer 1 → 1; the core
  still takes [audio, key]; each knob's writer reaches its biquad's pid 2; the gain-reduction reader still reads the
  core; the member table is 5 × 8 zero words at the map's end; the knobs' ranges and states are the EQ's.
- **Entry 0:** read back: rows, preset id unique, the folder and its item.
- **With Key Listen:**
  - `0x104`'s code, the stock stereo read/write code and the rows are stock before;
  - the Listen code and rows are as built after (also after DSP_OPT);
  - ssim runs ListenWrite and ListenRead on the built Entry 2: flag off / on / partial / at the 0.5 edge, with and
    without DSP0's feed, dirty L / M registers, the frame read checked against the stock link receive; at most
    347 instructions a call;
  - only Hard Gate Key's member 7 writes bus 11, ListenRead only on DSP1, and DSP0 85 is bus 11's only reader;
  - the 10 guard tests run in capstone's Thumb interpreter.
- **With Key Listen Output:**
  - ListenWrite is Key Listen's word for word; ListenOut and its control are as built (also after DSP_OPT);
  - ssim runs ListenOut on every output read with every value, flags all / part / none / at the 0.5 edge, the
    phones' hand-over of DSP0's feed, two blocks in a row with ListenWrite, and the control up to its jump to the
    stock one; dirty M / L registers; at most 303 instructions a call;
  - ListenOut only on DSP1's headphone and four output reads; mono bus 11 used by no graph;
  - HD2_AppDSP1's blob: evaluated, slot 55 reaches pid 2 of the four reads only; the old nodes unchanged; Entry 4
    read back, the old parameters unchanged;
  - hooks L / F / W / B read back with the real string index; `l6ia_verify` again after `--graphs`;
  - the 2 hook tests (61 and 104 cases) run in capstone's Thumb interpreter.

Tests: `tests/test_floor_sidechain.py`. With `HX_FLOOR_HXF`, it runs the stages, and the simulator must catch
four kinds of broken InputTap code, five of broken Key Listen code and seven of broken Listen Output code.

## Limits and next steps

- **Preset ids:** ids must be ≤ 832, and only 10 are free in stock. NAM takes 380, 516, 572 and 768, and Hard Gate
  Key takes 382, Hard Gate Key Stereo 383, Noise Gate Key 381 and 605. Current main's NAM blocks also take 383 and
  517, so there Hard Gate Key Stereo moves to 518 and no free id is left.
  - **A larger range works** (`NAM_KEY_NEW_IDS=1`, passed on the Floor 2026-12-26, [NUM_TEST1.md](NUM_TEST1.md)): LA Studio
    Comp Key on 834 and 835. 833 is the firmware's "no model" value and stays that.
    `NAM_KEY_NEW_DEFAULTS=1` ([NUM_TEST2.md](NUM_TEST2.md)) gives them saved defaults too: NUM2 failed (it left a gap in a file from older
    firmware), NUM2C is the fix. `NAM_KEY_NEW_IDS_ALL=1` ([NUM_TEST3.md](NUM_TEST3.md)) moves the other 30 to 836..865.
  - **`NAM_KEY_SC_NAMES=1`** shows "SC" / "Sidechain" where the blocks said "Key" (NUM_TEST3.md). This page keeps the old word: the names inside stay.
  - **Until then, ids of stock Legacy models** (`RECLAIM`; the owner 2026-12-25: legacy effects may go, the delays last).
    Deluxe Comp Key takes 435 and 436 (Vetta Comp, Vetta Juice); the envelope filters 442, 443 and 449..452 (Q Filter,
    Seeker, Tron Down, Tron Up, Voice Box, V Tron); Autoswell 415 and 416 (Blue Comp, Blue Comp Treb); Horizon Gate
    430 and 433 (Red Comp, Tube Comp); Kinky Comp 418 and 419 (Buzz Saw, Classic Dist) and Rochester Comp 420 and 421
    (Colordrive, Facial Fuzz); LA Studio Comp 422 and 423 (Fuzz Pi, Heavy Dist) and Red Squeeze 424 and 425 (Jet
    Fuzz, Jumbo Fuzz), all confirmed by the owner; 3-Band Comp 426 and
    427 (L6 Distortion, L6 Drive), confirmed; Ampeg Opto Comp 428 and 429 (Octave Fuzz, Overdrive) and Ducked Delay 431 and
    434 (Screamer, Tube Drive), confirmed; Dynamix Flanger 453 and 454 (80A Flanger, AC Flanger), confirmed. The stock model's Table 1 row goes and its item leaves
    the Legacy list, edited in place; its database entry, blob and Table 2 row stay. A preset with that model opens with
    the new one. The Legacy folders hold 107 effects (and 41 cabs). In no compare or range test of the code: 399..443,
    445..447, 449..473, 475, 658, 659, 661 (399..413 and 661 are delays). Tested: 444, 448, 474, 660, and 618..653 as a range;
    the reverbs 238..249 are too small to tell.
  - **Hidden stock models** are kept for now: 21 stock models are in no browser list. Eight are the DSP
    flow's own, and three are old versions that old presets may name (325..327). Of the other ten, 570 / 571 are tested
    as loopers and 577..579 as poly pitch models. **568, 569, 586, 587 and 606 are in no compare.** 586 / 587 are Transient
    Shaper Mono / Stereo (DSP cost 2150 / 3950), never released: Transient Shaper Key takes these two ids (`HIDDEN`). 578, 579, 568 / 569 look
    like early versions of 12-String (620), Poly Sustain (613) and Glitch Delay (614 / 615).
- **Planned steps** (each its own flag and build):
  - `NAM_KEY_FILTERS`: Key Low/High Cut (built: KF1);
  - `NAM_KEY_LISTEN`: Key Listen with all its guards, headphones only (built: KL1);
  - `NAM_KEY_LISTEN_OUT`: Listen output routing (built: KLO1);
  - `NAM_KEY_STEREO`: Hard Gate Key Stereo (HGS1);
  - `NAM_KEY_NOISE`: Noise Gate Key and Stereo (built: NGK1, `NGK_TEST1.md`);
  - `NAM_KEY_COMP`: Deluxe Comp Key and Stereo (built: DCK1, `DCK_TEST1.md`), the first model with a `Front`: a new
    first member that makes the raw key buffer, for stock blocks that rectify or filter their input right away;
  - `NAM_KEY_PAIRS`: a stereo key on one Key knob, and the new Key list, on all six models (built: SKP1,
    `SKP_TEST1.md`). Needs Key Listen. New blocks are made for this one only: a `Pairs` instead of a `Front`;
  - `NAM_KEY_ENVF`: Mutant Filter, Mystery Filter and Autofilter Key in Filter -> Sidechain (built: EFK1,
    `EFK_TEST1.md`). Needs `NAM_KEY_PAIRS` and `NAM_TABLES_SDRAM`;
  - `NAM_KEY_SWELL`, `NAM_KEY_HORIZON`: Autoswell and Horizon Gate Key (built: AHK1, `AHK_TEST1.md`). Same needs;
  - `NAM_KEY_ROCHESTER`, `NAM_KEY_KINKY`: Rochester Comp and Kinky Comp Key (built: RKS1, RKK1, `RKK_TEST1.md`). Same
    needs. The key goes in after their tone filters, and Rochester's delay line is copied with it;
  - `NAM_KEY_STUDIO`, `NAM_KEY_SQUEEZE`: LA Studio Comp and Red Squeeze Key (built: LRS1, LRA1, `LRS_TEST1.md`). Same
    needs. Two stock models on one pair of composites; the stereo key's sides go in at two places (`side_key`);
  - `NAM_KEY_3BAND`: 3-Band Comp Key (built: TBC1, TBA1, `TBC_TEST1.md`). Same needs. The key goes through its own copy of the
    crossover filters, on the same knobs. With it `NAM_3BAND_FIX`, a fix of a fault in the stock stereo block;
  - `NAM_KEY_OPTO`, `NAM_KEY_TRANSIENT`, `NAM_KEY_DELAY`: Ampeg Opto Comp, Transient Shaper (a hidden stock block) and Ducked Delay Key,
    this one in Delay -> Sidechain (built: ODT1, `ODT_TEST1.md`; passed on the unit, Transient Shaper Stereo's right side in DFK2). Same needs;
  - `NAM_KEY_FLANGER`: Dynamix Flanger Key in Modulation -> Sidechain (built: DFK2, `DFK_TEST1.md`; passed on the unit). Same needs;
  - `NAM_KEY_SWELL_DELAY`: Adriatic Swell Key and Vintage Swell Key in Delay -> Sidechain (SDK1, `SDK_TEST1.md`: passed on the unit 2026-12-26).
    Same needs, and with all the others `NAM_DB_PACK`, which packs the model database (`floor/db_pack.py`): 106 KB free instead of 3;
  - `NAM_HDRIVE_FIX`: a fix of a fault in the stock stereo Horizon Drive, Gate Range on the left side (HDF1, `HDF_TEST1.md`: passed
    on the unit 2026-12-25). Needs nothing else; in the builder's fixes (U), like the 3-Band Comp's;
  - then more keyed blocks (owner's ranking 2026-12-15: last of seven items).
- **HX Edit:** HX Unbound's editor doesn't list Hard Gate Key yet.
