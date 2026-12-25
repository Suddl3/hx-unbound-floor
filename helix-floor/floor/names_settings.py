"""Model Names: Global Settings > Unbound, page "Model Names", in builds with both sets of names (NAM_NAMES).

    Model / Names    Default (the default value): Line 6's names. Real: the names of the gear

model_names.py has the names and the code that puts the chosen set in place, at start-up and at once when the value changes.
A value that was never set or can't be read counts as Default. The first-time question of Look A builds sets it too.

Plain Python, so every build (the web builder's too) can read the declaration."""
import os

import settings

DEFAULT, REAL = 0, 1            # the values


def wanted(env=os.environ):
    return bool(env.get("NAM_NAMES"))


ENABLED = wanted()
SETTINGS = (settings.Setting("names.models", ("Model", "Names"), ("Default", "Real"), default=DEFAULT),)
SETTINGS_TITLE = "Model Names"
