"""Look A's settings: the two switches on Preferences page 2 (Look A's boot code puts their vids there). settings.py
labels them, keeps their values in a pack word and includes them in every build with its module (settings.ALWAYS), as
Look A switches itself on at boot. Look A is not a build switch of its own here (stage_look.py adds it). Kept apart
from look_panel.py, whose build needs the font tools, so every build reads them."""

import settings

SETTINGS = (settings.Setting("look_a.model_list_view", ("Model List", "View"), ("List", "Grid"), default=1,
                             category="Preferences"),
            settings.Setting("look_a.name_entry", ("Name Entry", "Keyboard"), ("Wheel", "QWERTY"), default=1,
                             category="Preferences"))
SETTINGS_TITLE = "Look A"
ENABLED = False
