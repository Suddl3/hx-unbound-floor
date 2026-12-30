"""Metronome mode, part 2 of the module (m4/metro_mode.c): the metronome footswitch and metronome mode, chained into the
UI event post (in front of Look A's); one hook on fsPerformView's full redraw. metronome.py builds the module and
places it in the image; metro_core (part 3) turns this part on and off.

build(at, ctl, fsp) -> (bytes, {mm_filter, mm_fsp, mm_send, mm_event, mm_tick, mm_off, mm_on, mm_slots, mm_data}).
fsp: the image's 8 bytes at FSP_AT (fsPerformView's full redraw), replayed by mm_fsp while the mode is off.
SEND_LIT: the strip/ring send veneer's literal (-> mm_send: the marker outside the mode).
POST_LIT: the event post trampoline's literal (Look A's post once it has started, else the image's word; mm_filter goes in front).
SCAN_RET: the footswitch scan's return addresses after its posts (by value): mm_filter holds back only the metronome
switch's presses that the scan posts.
Test: test_metro_mode.py."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FSP_AT = 0x280B6238                                   # fsPerformView's full strip/ring redraw
POST_AT, POST_LIT = 0x2808B668, 0x2808B66C
SEND_AT, SEND_LIT = 0x28156A40, 0x28156A44            # the strip/ring send veneer (stock's own `ldr.w pc, [pc]`)
SCAN = (0x2808B7E0, 0x2808B8C0)                       # the footswitch scan (m4/metro_mode.c SCAN_LO, SCAN_HI)
SCAN_RET = {1: 0x2808B898, 2: 0x2808B86E, 3: 0x2808B884, 5: 0x2808B8A8}
CLOCK = 0x28156D10                                    # stock's microsecond clock (the veneer tapTempo_onTap calls)
DATA = ("magic", "enabled", "mode", "run", "edits", "next", "events", "acts", "need", "bpm_sets", "last_bpm", "beats",
        "accent_on", "k", "ctl", "send_next", "mark_off", "mark_off2", "mark_on", "mark_on2", "mark_geo", "mark_cw",
        "mk_fields", "mk_inv", "mk_seen", "shown_on", "pend", "booted", "marks", "tap_beat", "tap_accent", "tap_own",
        "tap_lit", "tap_count", "flashes", "yields", "sounds", "level", "sound", "marker", "tap_acc_on",
        "bpm_add", "bpm_done", "hold_us", "p_seq", "p_time", "p_ev", "p_ev2", "p_end", "p_hold", "p_fired", "replays",
        "holds", "replaying", "start_open")
OFF = {n: 4 * i for i, n in enumerate(DATA)}
MAGIC = 0x31444D4D                                    # "MMD1"
SYMS = ("mm_filter", "mm_fsp", "mm_send", "mm_event", "mm_tick", "mm_off", "mm_on", "mm_slots", "mm_data")


def build(at, ctl, fsp=bytes(8)):
    import look_boot as lb
    hw = struct.unpack("<4H", fsp)
    code, syms = lb.compile_(os.path.join(lb.M4, "metro_mode.c"),
                             ["-mcpu=cortex_m4", "-mfloat-abi=soft", "-Os", "-ffreestanding", "-fno-builtin",
                              "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-fno-vectorize", "-Wall",
                              "-Werror", f"-DCTL={ctl:#x}u", f"-DFSP_BACK={(FSP_AT + 8) | 1:#x}",
                              *[f"-DFSP_H{i}={h:#x}" for i, h in enumerate(hw)], "-Wl,-e,mm_filter"],
                             at, SYMS)
    assert syms["mm_filter"] == at, syms
    d = syms["mm_data"] - at
    assert struct.unpack_from("<I", code, d)[0] == MAGIC and struct.unpack_from("<I", code, d + OFF["ctl"])[0] == ctl
    assert struct.unpack_from("<4I", code, d + OFF["level"]) == (3, 0, 1, 1), "metro_mode.c's struct data vs DATA"
    return code, syms


def hook(syms):
    """The trampoline mc_init writes at FSP_AT: `ldr.w pc, [pc]` and &mm_fsp."""
    return bytes.fromhex("dff800f0") + struct.pack("<I", syms["mm_fsp"] | 1)
