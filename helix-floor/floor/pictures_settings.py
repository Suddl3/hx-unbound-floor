"""Global Settings > Unbound, page "Pictures", the last one, in every build with the picture store.

    Block / Pictures    On (the default value): a block shows its model's picture, a NAM block its capture's. Off: the stock
                        icons and the NAM types' own drawings, on the signal chain, in Look A's lists and in its title
    Focus / View        On (the default value): Home on the home screen opens and closes Focus View. Off: Home does
                        what it does in the stock, and an open Focus View closes

Focus View shows its pictures whatever Block Pictures is. The paint code reads both itself, from their pack word (AT), so a
change shows at the next paint. Block Pictures: m4/focus_emmc.s (the chain), m4/title_row.s, m4/amp_list.s, m4/look_panel.c
and m4/look_header.c; Focus View: m4/focus_emmc.s (fe_focus), which tells m4/floor_dsp_meter.s (dm_event, Home).
Plain Python, so every build (the web builder's too) can read the declaration."""
import os

import settings


def wanted(env=os.environ):
    """Does the image being built draw pictures from the store (focus_emmc.py)?"""
    return env.get("NAM_EMMC_ART") == "1"


ENABLED = wanted()
OFF, ON = 0, 1                  # the values
SETTINGS = (settings.Setting("pictures.blocks", ("Block", "Pictures"), ("Off", "On"), default=ON),
            settings.Setting("pictures.focus_view", ("Focus", "View"), ("Off", "On"), default=ON))
SETTINGS_TITLE = "Pictures"

# What the assembly and C sources have as numbers (test_pictures_setting.py compares them): the pack word's value, and what
# (word >> 27) << 1 | (word >> LSB & 1) is at Off (a word without the magic is On)
PLACE = settings.registry("pictures.blocks")
AT = settings.RECORDS + settings.RECORD * PLACE.word + settings.VALUE
LSB = PLACE.lsb
FOCUS_LSB = settings.registry("pictures.focus_view").lsb       # (in the same word)
OFF_IS = settings.PACK << 1 | 1
