# Line 6's names or the real gear's: the setting

A build with both sets of model names (`NAM_NAMES`, the web builder's "Real-gear names", letter N) has the page **Global
Settings > Unbound: Model Names** with one knob:

| Model Names | The lists, the block's title and knob panel show |
|---|---|
| Default (the default value) | Line 6's names, as stock |
| Real | the names of the real gear ([CUSTOM_NAMES.md](CUSTOM_NAMES.md) has the list) |

A change shows at once, without a restart. Builds without N have Line 6's names and no page.

What stays as it is with both: NAM's own names, the names of captures and IRs, presets, model ids and the order of the
lists. A footswitch label is part of the preset: the Floor copies the model's name into it when the switch is
assigned, so it keeps the name it was made with. So does a favorite that was saved under its model's name.

The setting is `names.models` ([SETTINGS.md](SETTINGS.md): word 62 bit 13, vid 0xE8, in every build). A value that was never set
or can't be read is Default. HX Edit Unbound can change it as any other setting. `NAM_COST_LABELS=1`, which writes into the same
fields, can't be used together with N.

## How it works

Code: `floor/model_names.py` (the build), `floor/m4/names.c` (on the Floor), `floor/names_settings.py` (the declaration).

**Where the names are.** A model has its name in its row of Table 2 (16 bytes; the word at `0x280E027C` names the table) and in its
item of each model list that has it (26 bytes; the lists at `0x28134220`, their lengths at `0x28134350`). The image holds Line
6's names there. The firmware reads the items each time it needs a name; it keeps no other copy that outlives a screen.

**Both sets.** `0x28020000..0x28029000`, in segment 2's unused copy of the DSP program, loaded with the program at every start:
the code (at most 1 KB), then from `0x28020400` a record of 60 bytes for each of the 533 models: its name index, the real
name, Table 2's own name and the items' own name. The build copies the last two from the stock firmware. To change sets, the code
walks Table 2 and every list through the firmware's own pointers and lengths and writes the name of each model it has a
record for. So it works wherever a build puts the tables, and never writes an entry of ours.

**At start-up.** The one call of the settings' start in app init (`0x28093292`) goes to `nm_boot`: it makes that call, and
with Real puts the names in place. No view exists yet.

**While it runs.** A listener for the UI's tick compares the setting with the set in place, so the knob, the editor, Restore Global
Settings and the first-time question all take the same way. It waits while the model list is open, and on the home view while its
layer is any but the block's knobs. It takes the render task's frame lock (`0x2817590C`) if it is free, else it
tries again at the next tick, so no frame is drawn from half of each set. Then the block's knob panel, if it is
on show, is drawn anew by its own refresh.

**Which set the Floor shows.** The identify reply's `feat` has `"line"` with Line 6's names and `"real"` with the real ones; the
module changes the word with the names. A build without N has neither.

Tests: `tests/test_floor_model_names.py` (images it builds) and `floor/test_names_screens.py` (whole screens).
