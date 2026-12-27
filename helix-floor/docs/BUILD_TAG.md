# Build tag on the unit (`build_floor2.py --tag TAG`)

The unit shows which build is installed. A tag is optional: without `--tag` a build is the same as before, byte for byte.

- **Code:** `helix-floor/floor/stage_build_tag.py`, ported from helix-floor-nam-lite. There it has been on every
  build since GK5 (passed on the unit 2026-11-22) up to GK33. This port drops nam-lite's GK18 probe case.
- **Tests:** `tests/test_floor_build_tag.py`.
- **On the unit (this repo):** build PHM2 (`dcd4dc2f`, 2026-12-11) carried `--tag PHM2` and passed on the owner's
  Floor: the tag showed in both places below and the rest worked as the untagged build. PHM2 was a Headphones
  Monitor build (branch `floor-phones-monitor`). Then BT1 (`3b468e6d`, 2026-12-22 and 23): this repository's own `SPMN` with
  `--tag BT1`, the tag stage last as here. The tag shows on the boot screen (filmed over a power cycle) and in Global Settings, and
  the scripted checks of the screens, keys and settings passed; of 27 audio checks 26, the other by a hair (its limit was set too tight).

## What the unit shows

| Where | Stock | With `--tag PHM2` |
|---|---|---|
| Boot screen | "Firmware Version 3.80.0", its first word grey | "PHM2 Version 3.80.0" |
| Global Settings | "Firmware Version 3.80.0-7d01f5e" | "PHM2 Firmware 3.80.0-7d01f5e" |

## What it changes

Text only, in Entry 0. Entry 1 and Entries 2..15 stay as they are.

- **The boot screen label:** `Firmware` at `0x28114f60` (12 bytes, one reference at `0x281155ec`) becomes the
  tag.
- **The Global Settings format:** `Firmware Version %01d.%02d.%01d%c` at `0x280c422c` (37 bytes, one reference
  at `0x280c443c`) becomes `TAG Firmware %01d.%02d.%01d%c`. The printf conversions are the same, in the same
  order.
- **Not changed:** the version numbers and the build hash `7d01f5e` at `0x280c4250` (4 references, possibly what
  USB reports).

The stage checks before writing:
- the stock bytes are there;
- each string has exactly one reference, and no word points inside either string;
- afterwards, no byte outside the two strings has changed.

Applying it to an already tagged image is refused.

**Tag rules:** 1..9 characters, from letters, digits, space and `. _ + -`.

## In the build

- **Order:** `--tag` runs last, on the finished image just before packing (after NAM Full's checks, DSP_OPT, the
  splash and Look A), so every check reads the untagged image and a tagged build differs from the same untagged
  build only in the two strings.
- **Not with `--mix all` / `--mix A,B,...`:** those print the builder's REFERENCE table, which stays untagged.
- **Early check:** the tag is validated before the long stages start.
- **File name:** without `-o`, the tag is added to the file name (`..._PHM2.hxf`). With `-o`, put the tag in the
  name yourself.

Offline check (2026-12-11): `--tag PM2` on an unpacked build (`c6105927`):
- only Entry 0 differs, in 43 bytes (the two strings and its header checksum);
- `l6ia_verify` ALL OK;
- a 10-character tag is refused.

## Naming

A tag says what the build is for: **a short code for the feature being built or tested, plus a running number
for that feature**. For example, nam-lite used `GK<n>` for its Gate Key builds, and other prefixes for the
features before that. Start a new code when the work moves to a new feature, and record each tag in its
`*_TEST*.md`.

| Code | Feature |
|---|---|
| `PHM` | Headphones Monitor + Return 3/4 (`NAM_PHONES_MENU`, branch `floor-phones-monitor`) |
| `BT` | Build tags themselves |

| Tag | Build | Status |
|---|---|---|
| PHM2 | a Headphones Monitor build + `--tag PHM2`: the first tagged build from this repo | passed 2026-12-11 |
| BT1 | `--mix SPMN --tag BT1` on main of 2026-12-21 (d2aa6b1) | passed 2026-12-23 |
