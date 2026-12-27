"""The name cache entries the readers' tests (ir_filter, nam_title, amp_list) run on: only ones the store writes. CASES is what
each number holds; entries() is the cache for it, and test_store_versions.test_real_entries holds it byte for byte to what
the real nc_names writes from a card with the same captures. No firmware is needed here."""
import struct

import nam_store as NS

FULL, LITE, PEDAL = 1, 2, 3
PLACE_KIND = NS.VPLACE_KIND                 # place -> (kind, layer byte): 1 A2 Lite, 2 Lite 16, 3 Lite 14, 4 Pedal, 5 Full
# {number: (file n's (kind, layer byte) or None, its versions' places)}; every other number is empty
CASES = {1: ((FULL, 0), ()), 2: ((LITE, 0), (3,)), 3: ((LITE, 16), (1,)), 4: ((LITE, 14), ()), 5: ((PEDAL, 0), ()),
         21: (None, (1,)), 22: (None, (2,)), 23: (None, (3,)), 24: (None, (4,)), 25: (None, (5,)),
         26: (None, (1, 2, 3, 4, 5)), 27: ((FULL, 0), (2, 4)), 28: ((FULL, 0), (4,)), 29: ((FULL, 0), (5,)),
         30: (None, (2, 3)), 31: ((PEDAL, 0), (1,))}


def name(n):
    return b"Real %d" % n


def holds(n):
    """The places number n holds a capture for, file n counted as the place of its kind and layer."""
    f, places = CASES.get(n, (None, ()))
    return set(places) | {p for p, k in PLACE_KIND.items() if k == f}


def entry(n, gen=1):
    """Number n's 64 bytes, read once (gen 1) from the card."""
    f, places = CASES.get(n, (None, ()))
    first = [PLACE_KIND[p] for p in sorted(places) if p <= 4]          # (a Full version alone names nothing yet)
    state, text = NS.TITLE_STATE["EMPTY"], b""
    if f or first:
        kind, layer = f or first[0]
        state = NS.TITLE_STATE["NAMED"] | (kind - 1) << NS.TITLE_KIND_SHIFT | NS.TITLE_CLASS[layer] << NS.TITLE_CLASS_SHIFT
        state |= 0 if f else NS.TITLE_VER
        text = name(n)
    return struct.pack("<I", NS.TITLE_TAG << 24 | gen << 8 | state) + text.ljust(NS.TITLE_MASK - 4, b"\0") + \
        bytes([sum(1 << p for p in places)])


def entries():
    return {n: entry(n) for n in range(NS.LO, NS.LO + NS.NCAP)}


def unread(e):
    """The entry while its number is dirty and cannot be read (nc_names keeps its gen, and leaves the name and the mask)."""
    return struct.pack("<I", struct.unpack_from("<I", e)[0] & 0xFFFF00) + e[4:]
