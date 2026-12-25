"""The model names' on-unit setting (names_switch.py), Global Settings > Unbound "Model Names":
- "Model Names / At Restart", Helix / Real Gear (default Real Gear): the names the Floor shows from its next start on,
  Line 6's or the names list's (NAM_NAMES). Pack word 62, bit 1 (REGISTRY "names.shown", vid 0xE2). The build keeps the
  list's names in the image, as every build with a names list has them; m4/names_switch.s puts Line 6's back at boot.

It is in the builds with a names list and the captures store (the builder's N with C or F): a build without the store has
the list's names for good, as before. Apart from names_switch.py so the settings framework, which imports every group's
module in every build, needs no more than this file.
"""
import os

import settings

HELIX, REAL = 0, 1                      # the choices' places (stored: never reorder)


def wanted(env=os.environ):
    """Is the switch in the image being built? (The cost labels, an experiment, write into the same names: not with them.)"""
    return bool(env.get("NAM_NAMES")) and env.get("NAM_STORE_CMD") == "1" and env.get("NAM_TABLES_SDRAM") == "1" \
        and env.get("NAM_COST_LABELS") != "1"


ENABLED = wanted()
SETTINGS = (settings.Setting("names.shown", ("Model Names", "At Restart"), ("Helix", "Real Gear"), default=REAL),)
SETTINGS_TITLE = "Model Names"
