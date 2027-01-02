"""The version knob's on-unit settings (version_knob.py; env NAM_VERSION_KNOB=1), Global Settings > Unbound "NAM Knobs":
- "Model Knob / Lock", Off / On (default On): the Model lock's start on every block selection. Off, knob 1 of a NAM
  block starts unlocked (the stock Model knob); On, it starts locked. Pack word 59, bit 11 (REGISTRY "version_knob.lock",
  vid 0xDC).
- "Version Knob / Lock", Off / On (default On): the Version knob's lock at every block selection. Pack word 62, bit 0
  (REGISTRY "version_knob.version_lock", vid 0xE1).
A short press on the knob toggles its lock either way; the locks themselves are RAM only.
- "Auto NAM / Largest", A2 Full / A2 Lite / Lite 16 / Lite 14 (values 0..3; default A2 Lite): the largest version of a
  capture that Auto loads by itself (largest first, in that order). It limits only Auto: a version chosen on the Version
  knob is not limited, and Pedals always count. Pack word 62, bits 25..26 (REGISTRY "version_knob.auto_max", vid 0xEF).
- "NAM List / Largest", Same as Auto / A2 Full / A2 Lite / Lite 16 / Lite 14 (values 0..4; default Same as Auto): the
  largest version whose captures the NAM list shows. The list never shows less than Auto can use. A capture whose only
  versions are larger than Auto's largest is added fixed on that version. Pack word 63, bits 0..2 (REGISTRY
  "version_knob.list_max", vid 0xF0).
- "Version Knob / Place", Second Page / Double Press (values 0, 1; default Second Page): where a NAM block's Version knob is.
  Second Page: page 2, knob 3. Double Press: two short presses of knob 1 on the first page make it the Version knob, the next
  two the Model knob again (its label "Model/Version" shows the current one bold), and page 2 has none; a single press (the
  lock) then waits 0.3 s for a second one. RAM only: the Model again at every block selection, preset load and return to Home.
  Pack word 63, bit 3 (REGISTRY "version_knob.place", vid 0xF1).
- "Version Knob / Types", In Capture / All (default In Capture): All, the Version knob steps through every NAM type; on one
  the capture has not, the number stays and the block is silent. Pack word 63, bit 4 (REGISTRY "version_knob.types", vid 0xF2).

Apart from version_knob.py (as look_settings is from Look A) so the settings framework, which imports every group's
module in every build, needs no more than this file.
"""
import os

import settings

ENABLED = os.environ.get("NAM_VERSION_KNOB") == "1"
SETTINGS = (settings.Setting("version_knob.lock", ("Model Knob", "Lock"), ("Off", "On"), default=1),
            settings.Setting("version_knob.version_lock", ("Version Knob", "Lock"), ("Off", "On"), default=1),
            settings.Setting("version_knob.auto_max", ("Auto NAM", "Largest"),
                             ("A2 Full", "A2 Lite", "Lite 16", "Lite 14"), default=1),
            settings.Setting("version_knob.list_max", ("NAM List", "Largest"),
                             ("Same as Auto", "A2 Full", "A2 Lite", "Lite 16", "Lite 14")),
            settings.Setting("version_knob.place", ("Version Knob", "Place"), ("Second Page", "Double Press")),
            settings.Setting("version_knob.types", ("Version Knob", "Types"), ("In Capture", "All")))
SETTINGS_TITLE = "NAM Knobs"
