"""Key Listen Output's on-unit setting (NAM_KEY_LISTEN_OUT=1; the routing is key_listen_out.py and listen_store_arm.py):
Global Settings > Ins/Outs, page 3 knob 5, between Headphones Monitor and Digital Output (the owner's layout,
2026-12-01), as in the builds KLO1..HGT1, which kept it on main-store ID 120 (a pack word now). The key always plays on
the phones; the setting adds an output: Phones (default), Phones+1/4", Phones+XLR, Phones+Digital. Stored in pack word
132, bits 25..26 (REGISTRY "key_listen.output"): from the far end of the pack words, clear of upstream's next lines.

shift_table moves the three stock settings after the new slot one knob on. In a module of its own (as look_settings) so
the settings framework, which imports every group's module, needs no more than this file.
"""
import os
import struct

import key_words
import settings

ENABLED = os.environ.get("NAM_KEY_LISTEN_OUT") == "1"
KEY = "key_listen.output"
SETTINGS = (settings.Setting(KEY, (f"{key_words.WORD} Listen", "Output"), ("Phones", 'Phones+1/4"', "Phones+XLR", "Phones+Digital"),
                             category="Ins/Outs"),)
SETTINGS_TITLE = f"{key_words.WORD} Listen"
PLACE = settings.registry(KEY)
VID, WORD = PLACE.vid, PLACE.word

TABLE = settings.TABLES["Ins/Outs"]
# the stock pages, six knobs each
STOCK_TABLE = (0x1F, 0x08, 0x20, 0x96, 0x9F, 0x99, 0, 1, 2, 3, 4, 5,
               0xA0, 0xA1, 0x9C, 0x9E, 0x06, 0xA4, 0x07) + (settings.EMPTY,) * 5
SLOT = STOCK_TABLE.index(0x9E) + 1                     # after Headphones Monitor: page 3 knob 5
SHIFTED = STOCK_TABLE[:SLOT] + (settings.EMPTY,) + STOCK_TABLE[SLOT:-1]
assert PLACE.slot == ("Ins/Outs", TABLE + 2 * SLOT) and len(SHIFTED) == len(STOCK_TABLE)


def shift_table(im):
    """Free the slot (settings.place fills it): Digital Output, Digital Out Level and Sample Rate one knob on."""
    n = 2 * len(STOCK_TABLE)
    assert struct.unpack(f"<{n // 2}H", im.rd(TABLE, n)) == STOCK_TABLE, "the Ins/Outs page table is not stock"
    im.wr(TABLE, struct.pack(f"<{n // 2}H", *SHIFTED))
    return f"Ins/Outs page table: slot {SLOT} freed for Key Listen Output (page {SLOT // 6 + 1} knob {SLOT % 6 + 1}), the rest one knob on"
