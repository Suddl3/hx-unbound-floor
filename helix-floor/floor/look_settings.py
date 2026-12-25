"""Look A's settings: Global Settings > Unbound, page "Look A", in builds with Look A only (interface_settings.wanted).

    Model List / View           List, or Grid (the default value): the model list as pictures
    Name Entry / Keyboard       Wheel, or QWERTY (the default value)

Kept apart from look_panel.py, whose build needs the font tools, so every build reads them."""

import interface_settings
import settings

SETTINGS = (settings.Setting("look_a.model_list_view", ("Model List", "View"), ("List", "Grid"), default=1),
            settings.Setting("look_a.name_entry", ("Name Entry", "Keyboard"), ("Wheel", "QWERTY"), default=1))
SETTINGS_TITLE = "Look A"
ENABLED = interface_settings.wanted()
