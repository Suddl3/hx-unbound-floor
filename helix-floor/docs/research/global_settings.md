# Global Settings: store, records, saving, resets, the category grid

How firmware 3.80.0 keeps, shows, saves and resets Global Settings, and how its Global Settings screen is built. The
repo's settings framework (PR #38, `docs/SETTINGS.md`) is built on these facts; FINDINGS 2026-11-12 has the first
part (`GET_VALUE`, the label tables, the spare IDs).


## At a glance

A boot, as far as Global Settings go:

```mermaid
flowchart TD
    boot["boot"] --> st{"boot state bit 8?<br/>(an install's first boot, or the<br/>footswitch reset: state 0x100)"}
    st -->|yes| del["0x280fa758 deletes Globals files 0-2, 4-7<br/>(file 1 is the main store)"]
    st -->|no| init
    del --> init["settings init 0x28151320:<br/>limits 0x2814ea2c for every record<br/>(value = default)"]
    init --> load{"reset bit set?"}
    load -->|no| rd["read Globals file 1:<br/>type and value of each record"]
    load -->|yes| apply
    rd --> apply["apply every setting (0x280faa4c)"]
    apply --> clr["clear the store state 0x284e80a0..ab<br/>at 0x281514a4 (dirty bytes included)"]
    clr --> run["running"]
    run -->|"a setting changes: setter 0x2814f448<br/>marks dirty"| save["save worker writes Globals file 1"]
    run -->|"Restore Global Settings"| rst["limits for every record again<br/>(defaults in RAM, nothing deleted)"]
```

A knob turn on a settings page:

```mermaid
sequenceDiagram
    participant K as knob event (class 2)
    participant T as turn 0x280c3b08
    participant S as slot to ID 0x280c2cd8
    participant V as step 0x28150cb0 / setter
    participant P as repaint 0x280c31f8
    K->>T: knob, delta
    T->>S: category, page, slot
    S-->>T: setting ID (0x17e: empty, nothing happens)
    T->>V: (ID, delta, 1), clamped to min..max
    V->>V: store the value, mark the store dirty
    V-->>P: "setting changed" message (ID)
    P->>P: repaint the slot showing that ID
```

## Key facts

- **Stores** [verified offline]: IDs `0..0x88` live in the main store at `0x284e80ac`, one 40-byte record each; IDs
  `0x96..0xa4`, `0xbe..0xcb` (44-byte records) and `0xfa..0x17d` are three more stores (FINDINGS lists them).
- **A main-store record** [verified offline, and in use by the settings framework on a unit]: `+4` the ID, then four
  `{type byte, u32}` pairs: `+8` the value, `+0x10` min, `+0x18` max, `+0x20` default. Ints are type 2, bools type 1.
- **Limits** [verified offline]: `0x2814ea2c(record)` fills a record's type, min, max and default and sets the value to
  the default. It is the only place limits come from: the boot calls it for every record (`0x28151320`, call sites
  `0x2815139a`, `0x281513e2`, `0x2815155e`, `0x2815165e`, `0x28151704`), and "Restore Global Settings" calls it through
  `0x28150efc` (main store) and `0x281512d4` (IDs `0xfa..`). The page draws use a copy (`0x28150be8`).
- **Loading** [verified offline]: the boot reads Globals file 1 (the main store) with `0x280fa8e8(1)`; the decoder
  `0x280fa79c` writes only each record's type and value, by position, with no range check and no lock. After loading
  the boot *applies* every setting (`0x280faa4c` -> `0x28150914`) but does not save anything.
- **Saving** [verified on a unit]: the setter `0x2814f448` marks the main store dirty (bytes `0x284e80a5` and
  `0x284e80aa`); a save worker then writes Globals file 1. The boot's settings init clears `0x284e80a0..0x284e80ab`
  near its end (`0x281514a4`), so anything marked dirty during the boot is forgotten unless marked again after that
  point. Restarts keep values (tested with the DSP meter's settings and the settings framework).
- **Resets** [verified on a unit for installs]: an install's first boot (boot state `0x100`, see [memory.md](memory.md))
  calls `0x280fa758` from the app's task set-up (`0x28093368`), which deletes Globals files 0-2 and 4-7 before the
  settings are loaded; every Global Setting starts at its default. The power-on footswitch "reset Global Settings" has
  the same boot state. The menu's "Restore Global Settings" resets the records in RAM through the limits function
  (`0x280c3838`, its restore action) and deletes nothing.
- **Spare IDs** [verified offline]: 57..63, 74, 118..125, 129..132 have empty labels, no stock reader or writer, and the
  setter's plain path (FINDINGS 2026-11-12); a value set on one is saved and restored like any other.
- **The screen is two parts** [verified offline]: view 3, a **3 x 2 grid of category icons** with a label under each
  (data block `0x2818884c`, 0x55c bytes, packed: view 3's node pointer follows it at `0x28188da8`), and layer 4, the
  **knob panel** below the divider at y 350 (data `0x281887fc`): category icon and title at the top left, a page bar,
  six knob slots.
- **Category state** [verified offline]: the current category is only the grid's byte `+5` (RAM, not saved); the panel
  copies it to its `+0xa` on every paint and keeps the page at `+0xb`. The joystick moves a cursor (`+8` column, `+9`
  row) through a cell -> category map (`0x280c4450`, 6 = "no cell"), stopping at the edges.
- **Pages** [verified offline]: each category has a table of u16 setting IDs, six per page, `0x17e` = empty slot. Every
  user reads it through its own literal (Preferences' table `0x280c3e8c` at `0x280c2d64`, `0x280c353c`, `0x280c3824`,
  `0x280c3d14`; the other categories likewise, three or four literals each); the
  page counts are a u32[6] at `0x280c3e74`. Four functions switch on the category with a six-case jump table each:
  slot -> ID `0x280c2cd8`, knob turn `0x280c3b08`, knob press (reset to default) `0x280c3738`, and the repaint after a
  setting changes `0x280c31f8`; a category past 5 gets empty slots and inert knobs.
- **Selection look** [verified offline]: a category's grid icon is a dim / lit picture pair (indexes in u32[6] arrays at
  `0x280835e8` / `0x28083600`) and its label turns from `0x666666` to white; there is no frame. The knob panel's icon
  and title come from u32[6] arrays at `0x280c3ea4` (picture indexes) and `0x280c3ebc` (text pointers); the title is set
  by `0x280cd274(text)` (at most 64 bytes) on every page paint.
- **Unused stock pictures** [inferred]: the "Info" set (grid 690 / 691, 35 x 38; panel 435, 28 x 29) is not referenced by
  any Global Settings array or other code found; the settings framework draws its padlock over them.

## Open questions

- Which other screens (if any) read the Info pictures.
- Whether HX Edit's Global Settings backup and restore round-trips the spare IDs' values (the protocol carries every
  main-store record).

## Addresses

| Address | Name | | What |
|---|---|---|---|
| `0x28150828` | GET_VALUE | H | `(id, out)`: type at `out`, value at `out + 4`; takes the store mutex `0x284e8098` |
| `0x2814f2a8` | store get | H | the main store's read |
| `0x2814f448` | setter | H | switch on the ID; spare IDs take the plain path, which marks the store dirty |
| `0x2814ea2c` | limits | H | `(record)`: type, min, max, default, value = default |
| `0x28150be8` | limits copy | H | `(id, out)`: a copy of the record for drawing |
| `0x28150bac` | setting class | H | `(id, out)` |
| `0x280941c0` | value text | H | `(id, &{type, value}, out, size)` -> 0 |
| `0x28094020` | long label | H | from the tables `0x28097c58` (long) / `0x28098acc` (short), 27 bytes per ID, IDs 0..0x88 |
| `0x284e80ac` | main store | H | 137 records x 40 bytes |
| `0x284e80a0` | main store state | H | dirty bytes `+5`, `+10` |
| `0x28151320` | settings boot init | H | records, limits, loading, applying; clears the state at `0x281514a4` |
| `0x28150efc` | reset main store | H | limits for every main record (Restore Global Settings) |
| `0x281512d4` | reset `0xfa..` store | H | |
| `0x280fa758` | Globals reset | H | deletes Globals files 0-2, 4-7 (keeps file 3) |
| `0x280fa8e8` | Globals file read | H | `(file)`: 1 = the main store |
| `0x280fa79c` | Globals decoder | H | writes type and value by position |
| `0x280faa4c` | apply settings | H | every main setting through `0x28150914` |
| `0x2818884c` | category grid data | H | `+5` category, `+8` / `+9` cursor; widgets from `+0xfc` |
| `0x280c4258` | grid init | H | makes the six icons and labels (positions u32[6] at `0x28083618`, `0x28083630`, `0x28083648`; names `0x28083660`) |
| `0x280c40b0` | grid paint | H | |
| `0x280c4130` | grid show / hide | H | |
| `0x280c3ed4` | grid move | H | `(data, direction 0..3, 4 = re-highlight)` |
| `0x281887fc` | knob panel data | H | `+0xa` category, `+0xb` page |
| `0x280c2cd8` | slot -> setting ID | H | `(panel, slot)` |
| `0x280c2da4` | slot paint | H | `(panel, slot)` |
| `0x280c2ee8` | page paint | H | title, icon, page bar, the six slots |
| `0x280c3b08` | knob turn | H | listener; steps through `0x28150cb0(id, delta, 1)` |
| `0x280c3738` | knob press | H | reset to default through `0x28150930(ctx, id, 1)` |
| `0x280c31f8` | setting changed | H | repaints the slot showing that ID |
| `0x280c3838` | page right / actions | H | incl. Restore Global Settings |
| `0x280cd274` | panel title | H | `(text)` |
| `0x280c3e74` | page counts | H | u32[6] |
