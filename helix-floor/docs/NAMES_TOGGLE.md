# Switching the model names on the Floor

**On the Floor:** Global Settings > Unbound: Model Names > **Helix** (Line 6's names) or **Real Gear** (the default).
The names change the next time you switch the Floor on.

It is in the builder's main build, and in every PC build with a names list (`NAM_NAMES`) and the captures store
(`--mix` with N and C or F). A build without the store has the list's names for good, as before
([CUSTOM_NAMES.md](CUSTOM_NAMES.md)). Text only: model ids, presets and code are the same either way.

A favorite keeps the name it had when you made it.

## How it works

- The image has the list's names, as before (`stage_main.rename`). The switch adds Line 6's: `names_switch.py` and
  `m4/names_switch.s` put 14.5 KB in the unused DSP-program copy at `0x28038000` (room to `0x28040000`): 136 bytes of
  code and data, a record of 8 bytes for each of the 1,284 changed fields (533 Table 2 rows, 751 list items) and 4 KB of
  text, each name once. Nothing goes in the tables' hole but the setting's own strings.
- The boot calls it once, at `0x2809329a`: the settings are loaded, no screen exists yet. With Helix set it writes each
  field's stock bytes, zeros after the name included. With Real Gear, or a pack word that is not ours, it writes nothing.
- It costs 15 instructions a start with Real Gear and about 165,000 with Helix. Nothing runs after the boot:
  no tick, no listener, nothing at a paint.
- NAM blocks' names and the captures' names are never touched. The cost labels (`NAM_COST_LABELS`, an experiment) write
  into the same fields, so a build with them has no switch.

**Why at the next start, not at once.** The Floor keeps copies of the names: the block's title, the footswitch
names of the loaded preset, the open lists. And Look A reads the names from the tables while it draws the model list, in
another task than the settings. A swap on a running Floor would need a lock around that drawing and a refresh of every
copy; one missed copy shows a name of each kind.

## What HX Edit sees

- `feat` in the identify reply (command `0x4f`) has `"real"` while the Floor shows the list's names, and `"helx"` in its
  place while it shows Line 6's. So `"real"` always means what is on the screen now: an editor that knows only `"real"` is
  right too. A build with Line 6's names only has neither word.
- The setting is in the reply's `"set"` table like every other: vid `0xE2`, pack word 62 bit 1, `Helix` = 0,
  `Real Gear` = 1 (default 1). It is what the next start shows. A Floor whose setting and `feat` differ needs a restart.
- `"set"` without vid `0xE2`: the build cannot switch its names.

## Tests

`tests/test_floor_names_switch.py` (which builds have it; the boot with each value, both ways; every name against the list
and the stock file; resets and installs) and `helix-floor/floor/test_names_switch.py` (a finished build's own screens;
which code reads the names).
