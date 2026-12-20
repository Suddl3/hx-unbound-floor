"""The metronome's M4 module: m4/metro_*.c and .s, with the settings of metro_settings.py, compiled ahead of time
(metro_prebuilt.py; _compile makes it). The click engine is m0_click.py, the sounds metro_bank.py; stage_metro.py puts
them into an image (METRONOME=1: every --mix build).

TAP Light's colours are the ones stock puts on a footswitch ring for a block category. The module reads each colour from
stock at run time, as the 3 bytes ui_categoryImageForType (0x2808ad58) returns for the block type in TAP_COLOUR_TYPES
(bright = 1), so the image holds no colour value.
"""
import os
import struct

from metro_settings import ENABLED, HOLD_TIMES, ON_CHOICES, SOUND_CHOICES, SWITCH_KS, TAP_CHOICES, TAP_COLOUR_TYPES  # noqa: F401
from metro_settings import SETTINGS as SETTINGS_ALL  # (not named SETTINGS: one module declares them, metro_settings.py)

COLOUR_FN = 0x2808AD58                                      # ui_categoryImageForType(type, bright) -> 3 bytes R, G, B

# ---- the M4 module ----
#
# metro_m4 (the tempo follower and the tap hook), metro_mode (the footswitch and the mode) and metro_core (the listener,
# install and removal, the settings, Click To) laid out in that order, each linked at its own address with the earlier
# parts' symbols as -D. The build places it in the tables' hole (NAM Full's FN6c tail, or without NAM Full the room
# stage_main reserves) and a boot stub calls mc_init once (NAM Full's, or stage_metro's own). The image's own bytes at the patch sites (`stock`) go into the module: the replayed instructions and
# the words removal puts back. The module's length does not depend on `at` or on `stock`.

# The patch sites: (address, length, name, when it is written, what it becomes). The two code trampolines are written
# once by mc_init at boot (their callers, the perf view's footswitch listener, the action dispatcher for MIDI and
# Command Center actions such as MIDI tap (CC 64) and the fsPerform model's notifications, are not shown to run in the
# scan task alone, so a run-time write could land while one of them is inside the 8 bytes) and are inert while
# Metronome is Off (they run the replaced instructions and rejoin). The three one-word sites are written and put back at run time.
SITES = (
    (0x280DD7C8, 8, "tap", "boot", "tapTempo_onTap -> metro_tap (ldr.w pc, [pc]), PRIMASK set"),
    (0x280B6238, 8, "fsp", "boot", "fsPerformView's full redraw -> mm_fsp (ldr.w pc, [pc]), PRIMASK set"),
    (0x28156A44, 4, "send", "run", "the strip/ring send veneer's literal -> mm_send; back to the image's word"),
    (0x2808B66C, 4, "post", "run", "the event post's literal -> mm_filter, in front of the word it held (the image's own, or "
                                   "Look A's run-time target once Look A has started); back to that word"),
    (0x20009518, 4, "tx", "run", "the audio core's tx callback pointer -> click_tx; back to the start-up value "
                                 "(m0_click.STOCK_TX); re-armed while On if stock puts that back"),
)
SITE = {name: addr for addr, _, name, _, _ in SITES}
LIMIT = 12 * 1024
STATUS = 0x298FF000                     # the status block: the top 4 KB of the bank's room (metro_bank), unused by it
STATUS_MAGIC = 0x3153434D               # "MCS1"
STATUS_WORDS = ("magic", "ticks", "mask", "state", "tap0", "tap1", "fsp0", "fsp1", "send", "post", "tx", "dest_saved",
                "refused", "rearm", "foreign", "chained", "waits", "dest_skip", "mc_data", "mm_data", "metro_data",
                "boot")
# mc_data's words (m4/metro_core.c's struct core), for the tests and the status tools
CORE_DATA = ("magic", "ticks", "app", "restored", "on", "k", "step", "mask", "boot", "refused", "rearm", "foreign",
             "chained", "waits", "dest_skip", "saves", "stalled", "linked", "started", "tx_bad", "edits")
CORE_OFF = {n: 4 * i for i, n in enumerate(CORE_DATA)}
STEPS = ("block", "tx", "follow", "tap", "fsp", "send", "post")
_CACHE = {}


def _flags():
    return ["-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables",
            "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall", "-Werror"]


def _engine():
    if "engine" not in _CACHE:
        import m0_click
        _CACHE["engine"] = m0_click.build_image()
    return _CACHE["engine"]


def _settings_defs():
    """Each setting's field (settings.py's registry) for metro_core.c's table: its pack word's ID, its lsb, its mask, its
    highest value and its default."""
    import settings as S
    by = {s.key.split(".")[1]: s for s in SETTINGS_ALL}
    assert len({S.registry(by[k].key).word for k in ("beats", "accent", "level", "sound")}) == 1, \
        "metro_core.c saves the mode's edits in one write"
    out = [f"-DPACK_WORD={S.PACK_WORD:#x}u", f"-DPACK_LSB={S.PACK_LSB}u"]
    for name, key in (("ON", "on"), ("SWITCH", "switch"), ("SOUND", "sound"), ("LEVEL", "level"), ("BEATS", "beats"),
                      ("ACCENT", "accent"), ("TAP", "tap_light"), ("TUNER", "tuner"), ("CLICK_TO", "click_to"),
                      ("HOLD", "hold_time"), ("DEST", "dest_saved")):
        s = by[key]
        p = S.registry(s.key)
        S.check(s, p)
        assert s.min == 0, f"{s.key}: metro_core.c's setting() takes a range from 0"
        out.append(f"-DF_{name}={{{p.word},{p.lsb},{(1 << p.width) - 1},{s.max},{s.default}}}")
    return out


def _u32(b, o=0):
    return int.from_bytes(bytes(b)[o:o + 4], "little")


ALIGN = 16                              # each part starts 16-byte aligned
MODE_ROOM, CORE_ROOM = 6512, 3808       # metro_mode.c's and metro_core.c's lengths, padded to them: the compiler's own
#                                         change by a few bytes with the addresses they build, and the module's length
#                                         must be one for every `at`
# Stand-ins compiled where the image's words go; build() puts the image's words in their place (one compile per place)
_SENT_TAP = (0xA5A1, 0xA5A2)            # metro_m4's replayed halfwords
_SENT_FSP = (0xA5B1, 0xA5B2, 0xA5B3, 0xA5B4)
_SENT_WORDS = {name: 0x5AC0DE00 + i for i, name in enumerate(("tap0", "tap1", "fsp0", "fsp1", "send", "post", "tx"))}


def _compile(at, target=None):
    """The module at `at` with the stand-ins -> (bytes, syms). target: the post target it chains behind (None: Look
    A's lp_post); compiled in (the compiler builds it from two halves, so no stand-in can take its place)."""
    import look_boot as lb
    import look_panel as lp
    import metro_bank
    import metro_m4
    import metro_mode
    import settings as S
    _, block, esyms = _engine()
    ctl = esyms["ctl"]
    pre = -at % ALIGN
    a1 = at + pre
    code1, s1 = metro_m4.build(a1, ctl, struct.pack("<2H4x", *_SENT_TAP))
    code1 += bytes(-len(code1) % ALIGN)
    a2 = a1 + len(code1)
    code2, s2 = metro_mode.build(a2, ctl, struct.pack("<4H", *_SENT_FSP))
    assert len(code2) <= MODE_ROOM, f"metro_mode.c: {len(code2)} B, room {MODE_ROOM} (metronome.MODE_ROOM)"
    code2 += bytes(MODE_ROOM - len(code2))
    a3 = a2 + len(code2)
    assert SOUND_CHOICES.index("Off") == metro_bank.SOUNDS.index("OFF")
    types = [TAP_COLOUR_TYPES[c] for c in TAP_CHOICES[1:]]
    w = _SENT_WORDS
    defs = [f"-DCTL={ctl:#x}u", f"-DCTL_WORDS={len(block) // 4}u",
            "-DCTL_BLOCK=" + ",".join(f"{x:#x}u" for x in struct.unpack(f"<{len(block) // 4}I", block)),
            f"-DCLICK_TX={esyms['click_tx'] | 1:#x}u", f"-DTX_PTR={SITE['tx']:#x}u",
            f"-DTAP_AT={SITE['tap']:#x}u", f"-DFSP_AT={SITE['fsp']:#x}u", f"-DSEND_LIT={SITE['send']:#x}u",
            f"-DPOST_LIT={SITE['post']:#x}u",
            f"-DST_TAP0={w['tap0']:#x}u", f"-DST_TAP1={w['tap1']:#x}u", f"-DST_FSP0={w['fsp0']:#x}u",
            f"-DST_FSP1={w['fsp1']:#x}u", f"-DST_SEND={w['send']:#x}u", f"-DST_POST={w['post']:#x}u",
            f"-DST_TX={w['tx']:#x}u",
            f"-DMETRO_DATA={s1['metro_data']:#x}u", f"-DMETRO_TICK={s1['metro_tick']:#x}u",
            f"-DMETRO_TAP={s1['metro_tap'] | 1:#x}u",
            f"-DMM_DATA={s2['mm_data']:#x}u", f"-DMM_FILTER={s2['mm_filter'] | 1:#x}u",
            f"-DMM_FSP={s2['mm_fsp'] | 1:#x}u", f"-DMM_SEND={s2['mm_send'] | 1:#x}u",
            f"-DMM_TICK={s2['mm_tick']:#x}u", f"-DMM_OFF={s2['mm_off']:#x}u", f"-DMM_ON={s2['mm_on']:#x}u",
            f"-DMM_SLOTS={s2['mm_slots']:#x}u",
            f"-DRECORDS={S.RECORDS:#x}u", f"-DRECORD={S.RECORD:#x}u", f"-DVALUE={S.VALUE:#x}u",
            f"-DSOUND_OFF={SOUND_CHOICES.index('Off')}u", "-DTAP_TYPES=" + ",".join(map(str, types)),
            f"-DSTATUS={STATUS:#x}u", f"-DSTATUS_MAGIC={STATUS_MAGIC:#x}u",
            "-DHOLD_US=" + ",".join(f"{us}u" for _, us in HOLD_TIMES), "-DSWITCH_KS=" + ",".join(map(str, SWITCH_KS)),
            f"-DON_NO_MARKER={ON_CHOICES.index('On, No Marker')}u"]
    if target is None:                                         # a build with Look A: its post target, and where it keeps the word it found
        defs += [f"-DLOOK_POST={(lp.VA + lp.POST_AT) | 1:#x}u", f"-DLOOK_OLD={lp.VA + lp.OLD_POST_AT:#x}u"]
    defs += [f"-DMD_{n.upper()}={o}u" for n, o in metro_m4.OFF.items()]
    defs += [f"-DMM_{n.upper()}={o}u" for n, o in metro_mode.OFF.items()]
    code3, s3 = lb.compile_(os.path.join(lb.M4, "metro_core.c"), _flags() + defs + _settings_defs() +
                            ["-Wl,-e,mc_init"], a3, ("mc_init", "mc_tick", "mc_data"))
    assert len(code3) <= CORE_ROOM, f"metro_core.c: {len(code3)} B, room {CORE_ROOM} (metronome.CORE_ROOM)"
    code3 += bytes(CORE_ROOM - len(code3))
    code = bytes(pre) + code1 + code2 + code3 + bytes(ALIGN - 4 - pre)
    assert len(code) <= LIMIT, f"the metronome module: {len(code)} B, room {LIMIT}"
    assert metro_bank.BANK < STATUS and STATUS + 0x1000 == metro_bank.END
    syms = {**s1, **s2, **s3}
    assert struct.unpack_from("<I", code, syms["mc_data"] - at)[0] == 0x3144434D
    return code, syms


def _put(code, sentinel, value):
    assert code.count(sentinel) == 1, sentinel.hex()
    o = code.index(sentinel)
    code[o:o + len(value)] = value


def build(at, stock, target=None):
    """-> (the module's bytes at `at`, its symbols: mc_init, mc_tick, mc_data and every part's). stock: {site address:
    the image's bytes there} (8 B for the trampolines, 4 B for the others; a missing site counts as zeros). target: the
    event post's target the module chains behind (None: Look A's lp_post, which Look A puts there at run time; a
    build without Look A gives the image's own word, so the module links at once). The length is the same for every
    `at` (word aligned), every `stock` and every `target`."""
    assert at % 4 == 0, hex(at)
    import metro_prebuilt
    key = at if target is None else (at, target)
    if key not in _CACHE:
        _CACHE[key] = (_compile if metro_prebuilt.compiling() else metro_prebuilt.module)(at, target)
    code, syms = _CACHE[key]
    if target is not None:
        assert len(code) == size(), "the module's length depends on the post target"
    code = bytearray(code)
    st = {name: bytes(stock.get(a, bytes(n)))[:n].ljust(n, b"\0") for a, n, name, *_ in SITES}
    _put(code, struct.pack("<2H", *_SENT_TAP), st["tap"][:4])
    _put(code, struct.pack("<4H", *_SENT_FSP), st["fsp"])
    words = {"tap0": st["tap"][:4], "tap1": st["tap"][4:], "fsp0": st["fsp"][:4], "fsp1": st["fsp"][4:],
             "send": st["send"], "post": st["post"], "tx": st["tx"]}
    for name, sent in _SENT_WORDS.items():
        _put(code, struct.pack("<I", sent), words[name])
    return bytes(code), dict(syms)


def size():
    """The module's length (the same for every place and every image)."""
    import metro_prebuilt
    return len(build(0x10016A88, {})[0]) if metro_prebuilt.compiling() else metro_prebuilt.size()
