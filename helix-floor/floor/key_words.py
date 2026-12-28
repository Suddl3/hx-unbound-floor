"""NAM_KEY_SC_NAMES=1 (docs/NUM_TEST3.md): the screen says "Sidechain" / "SC" where it said "Key" (the owner, 2026-12-26; Line 6's own word on
the Helix Stadium). Block names, block titles, the Key knob, Key Listen, its messages and its Global Setting. Only what is shown changes:
the names saved presets go by (HD2_..KeyMono, Key, KeyLowCut, KeyHighCut, KeyListen) stay, and so do the blocks' numbers.
"""
import os
import re

ENABLED = os.environ.get("NAM_KEY_SC_NAMES") == "1"
WORD = "SC" if ENABLED else "Key"
KNOB = ("Sidechain", "SideChn")                        # the knob's name and its short one (stock's short ones have 8 characters at most)


def shown(s):
    """A name as the screen gets it: "Hard Gate Key St" -> "Hard Gate SC St", "NoiseGate Key St" -> "Noise Gate SC St" (there is room now)."""
    if not ENABLED:
        return s
    return re.sub(r"\bKey\b", WORD, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s))


def knob_meta():
    return [("displayName", 7, KNOB[0]), ("displayNameShort", 7, KNOB[1])] if ENABLED else []
