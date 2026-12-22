"""The version knob's on-unit settings (version_knob.py; env NAM_VERSION_KNOB=1), Global Settings > Unbound "NAM Knobs":
- "Model Knob / Lock", Off / On (default Off): the Model lock's start on every block selection. Off, knob 1 of a NAM
  block starts unlocked (the stock Model knob); On, it starts locked. Pack word 59, bit 11 (REGISTRY "version_knob.lock",
  vid 0xDC).
- "Version Knob / Lock", Off / On (default On): the Version knob's lock (page 2, knob 3 of a NAM A2 Lite / Lite 16 /
  Lite 14 block) at every block selection. Pack word 62, bit 0 (REGISTRY "version_knob.version_lock", vid 0xE1).
A short press on the knob toggles its lock either way; the locks themselves are RAM only.

Apart from version_knob.py (as look_settings is from Look A) so the settings framework, which imports every group's
module in every build, needs no more than this file.
"""
import os

import settings

ENABLED = os.environ.get("NAM_VERSION_KNOB") == "1"
SETTINGS = (settings.Setting("version_knob.lock", ("Model Knob", "Lock"), ("Off", "On"), default=0),
            settings.Setting("version_knob.version_lock", ("Version Knob", "Lock"), ("Off", "On"), default=1))
SETTINGS_TITLE = "NAM Knobs"
