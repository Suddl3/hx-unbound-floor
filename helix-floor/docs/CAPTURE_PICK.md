# The Floor picks a capture's picture by itself (NAM_CAPTURE_PICK=1)

**Status: design + build option, off by default, not run on a Floor.** Loading a NAM capture into a slot should show a
fitting picture at once, without a step in HX Edit Unbound and without waiting for it to close. A picture the user chose in
the editor still wins. More than one rules pack (the editor's, later brand packs) can be in one area.

Code: `m4/capture_pick.s` (+ `capture_pick.py`, the build's patches), `auto/capture_rules.py` (the eMMC area and the same
algorithm in Python), `auto/floor_look.py` (send and look write it), `stage_main.py` / `stage_look.py` (the build).
Tests: `floor/test_capture_pick.py` (emulator), `tests/test_capture_rules.py`, `tests/test_capture_pick_build.py`
(needs `HX_FLOOR_HXF`).

## The three questions

**1. What does the firmware know about the capture in a slot?** Its **name**, nothing more. NAM captures are User IRs; the
User IR table in RAM holds slot s's name at `0x2818F8C8 + 112 (s - 1)`, NUL-terminated. It is the name the block title shows
(title code 0x280ac8ee: 0x2809b8dc checks the slot exists, 0x2809b92c returns `0x2818f8c0 + 112 i + 8`; the title copies at
most 63 bytes). There is no content hash of the capture in RAM. So the pick is by name, as the editor's own
`capture_icons.pick` is when the gear is unknown.

**2. Can a slot with no link (0xFFFF) fall back at paint time?** Yes. `fe_img` already asks knob 0 for the capture slot and
reads `nam[slot - 1]` from the picture header's RAM copy at every paint; `fe_hook` does the same from the icon header's. The
build turns those two lookups into calls to `cp_img` / `cp_icon`, which return the link when it stands and otherwise the
name's pick. Nothing else in the paint changes.

**3. What does it cost?** Per paint of a NAM block (Focus View, and each NAM frame in the chain):
- the slot's name hashed (FNV-1a, at most 63 bytes) and one look-up in a per-slot cache: about 70-500 instructions;
- only when the slot's name changed since its last pick: the match, about 25k-630k instructions with the editor's 571 rows
  (well under 3 ms at 204 MHz, once per new name);
- the area itself is read once per boot, at the first NAM paint: one 64-sector read (the editor's 108 pictures use 20).

## How it works

```
 editor (HX Edit Unbound)            Floor tools (floor_look.py)               firmware (capture_pick.s)
 icons.json rules  ─ nam.rules ─────▶ send: compile rules + choices ─▶ eMMC 0x45FFB0 "HXCR" ─▶ read once into 0x29908000
 slot name         ─ nam.slots.N.name▶ send/look: guard = FNV-1a(name) ─▶ sector +1 (and RAM)    ─▶ link or pick, per paint
```

**The rules area** (`auto/capture_rules.py`; layout in docs/PICTURE_STORE.md "Capture rules"): 64 sectors at `0x45FFB0`,
just below the manifest. A header, the 128 guards, the choices (picture index and icon index for each ident of the capture
set, as the send stored them), a generic pool, then the keyword rows. Rows come from one or more packs (icons.json's shape);
the first pack wins ties and gives the generic pool.

**Matching** follows `capture_icons.pick` with the gear unknown: two texts of the name (with and without a camel-case split;
lowercase; non `[a-z0-9.+]` runs to one space), a keyword matches after a non-alphanumeric character with the editor's tail
rule, cab cues (`#x#`, cab, cabinet, ir, irs, impulse, speaker) turn cab keywords from -3 to +10, weak words score 1, else
the keyword's length; the highest score wins, the first of equals. No keyword: a generic picture by the name's FNV-1a hash
(the editor uses SHA-1 there; a known, documented difference). `capture_rules.pick` is the same algorithm in Python, and the
emulator test checks firmware = Python on ~1500 generated names, and Python = the editor on 2791 names when the editor's
source is given (`HX_EDIT_UNBOUND`).

**Who wins.** Each slot has a guard, the hash of the name its link was made for:
- guard 0 (an editor that sends no names, or a link made without one): the link always wins, as today;
- guard = hash of the slot's current name: the link wins (the user's choice for this capture);
- otherwise (the user loaded another capture into the slot since): the name's pick.
- An empty name: no pick (the NAM model's own picture, as today).

A look rewrites only the guard sector, and the RAM copy when the firmware has read the area (`rules_ram`: `live`,
`next-open`, `restart`, `same`), so a choice made in the editor shows at the next paint, like the slot tables do today.

## The build

`NAM_CAPTURE_PICK=1` (needs `NAM_EMMC_ART`) adds the 820-byte module at `0x10091000` (local SRAM) and patches two lookups in
the Focus View module (16 and 8 bytes; every offset Look A pins in it is unchanged). Off, the build is byte for byte main's
(checked against a build of main c58291a; the builder's REFERENCE MD5s do not change).

Why not inside the Focus View module: it is 2652 bytes with almost no slack, and Look A pins offsets inside it. After
segment 1 only about 4 bytes are left before Look A's header at `0x1008cd00`. Look A's panel ends at `0x10090FCC`; the top
4 KB `0x10091000..0x10092000` is left free by Look A ("the top 4 KB stay free"). The initial SP is `0x100011e0`, so it is not
the stack. **Whether stock firmware uses that 4 KB at runtime is not proven**; see "Before a unit".

A build with `NAM_CAPTURE_PICK=1` pads segment 1 with zeros up to `0x10091000` and puts the module there.
`stage_look.py` takes it off (live.json `capture_pick.gap` says where the zeros start), puts Look A's parts in the gap and the
module back on top. Its reset copy leaves the module and the patched calls in place (checked in unicorn).

RAM it uses, all free SDRAM below Focus View's cache (`0x29910000`) and away from Look A (`0x29F60000..0x29FA0000`): the rules
area copy `0x29908000` (32 KB), the per-slot pick cache `0x29906000` (1 KB), the name texts `0x29906400` / `0x29906480`.

## What changes for the editor (not done here)

Store / look input, both optional; without them nothing changes:
- `nam.rules`: icons.json (an object, a path, or a list of them, first wins) - the editor's `nam_capture_icons/icons.json`;
- `nam.slots.<slot>.name`: the capture name the user's link was made for (the User IR's name), at most 255 characters.

## Before a unit (needs Nick's and Dragon's yes)

1. **Placement.** Agree on `0x10091000..0x10092000` for this module (Look A keeps it free; nothing else claims it), and watch
   it read-only on a running unit (stock and Look A builds) for a few minutes of use: if anything writes there, the module
   moves (to SDRAM, with a veneer).
2. **An empty IR slot's name.** Is it empty, or a stale name after a delete? A stale name would pick a picture for an empty
   slot (only when the NAM block is set to it).
3. NAM Lite / Pedal blocks: like the slot tables today, only the full NAM block's preset id is looked at.
4. Then a test build on the Floor with Nick: load a capture, see its picture; pick another in the editor, see the link win;
   load another capture into that slot, see the pick.

Live dev tools (`floor_emmc_art.py icons_live` / `bg_live`) upload an unpatched Focus View module: capture picking is then off
until a restart.
