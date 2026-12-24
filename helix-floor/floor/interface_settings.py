"""The interface: Global Settings > Unbound, page "Interface", in builds with Look A only.

    Interface / Look    Default: the stock firmware's screens. Look A (the default value): Look A's

    interface.asked (hidden)    0: nobody has chosen yet, so the Floor asks at start-up; 1: never asks again

Look A's boot code (m4/look_boot.c) reads the look once, before it switches anything on, so a change applies after a restart.
While nobody has chosen, it first asks for one of the two on the home screen and starts that one at once. A
value that was never set, can't be read or is unknown counts as Look A. Its field has room for two more looks: a stored
value is the choice's place in the list, so a new one goes at the end.

Apart from look_settings.py: that group is in every build with settings (settings.ALWAYS), this one has a page of its own
and is only where Look A is. Plain Python, so every build (the web builder's too) can read the declaration."""
import os

import settings

NO_MIX = "MNLFI"                # a build without --mix, as stage_metro.mix() has it
DEFAULT, LOOK_A = 0, 1          # the values


def wanted(env=os.environ):
    """Does the image being built have Look A, or (a build without --mix, which stage_look.py may follow) can it get it?
    Look A needs the DSP meter."""
    return "L" in env.get("METRO_MIX", NO_MIX) and env.get("NAM_DSP_METER") == "1"


ENABLED = wanted()
SETTINGS = (settings.Setting("interface.look", ("Interface", "Look"), ("Default", "Look A"), default=LOOK_A),
            settings.Setting("interface.asked", ("Interface", "Asked"), ("No", "Yes"), default=0, hidden=True))
SETTINGS_TITLE = "Interface (restart to apply)"
