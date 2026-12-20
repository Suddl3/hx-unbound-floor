"""Metronome, M4 side, part 1 of the module (m4/metro_m4.s): follows the Floor's tempo and TAP for the audio core's
click engine (m0_click). metronome.py builds the module (this part first) and places it in the image.

build(at, ctl, tap) -> (bytes, {metro_tick, metro_tap, metro_data}). tap: the image's 8 bytes at HOOK_AT
(tapTempo_onTap); its first two instructions are replayed by metro_tap, the call at +4 is decoded at boot by
metro_core's mc_init. Test: test_metro_m4.py."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The click engine's control block (m0_click: u32 on, period, accent, level, restart).
CTL_OFFS = {"on": 0, "period": 4, "accent": 8, "level": 12, "restart": 16}
HOOK_AT = 0x280DD7C8                                 # tapTempo_onTap
DATA = ("ctl", "follow", "mute", "last", "writes", "taps", "muted", "saved", "bpm", "ticks", "bad", "tap_call")
OFF = {n: 4 * i for i, n in enumerate(DATA)}


def period(bpm):
    """Frames a beat at 48 kHz, as the tick computes it."""
    return int(2880000.0 / bpm + 0.5)


def build(at, ctl, tap=bytes(8)):
    import look_boot as lb
    h0, h1 = struct.unpack_from("<HH", tap, 0)
    defs = [f"-DCTL={ctl:#x}", f"-DTAP_H0={h0:#x}", f"-DTAP_H1={h1:#x}", f"-DTAP_BACK={(HOOK_AT + 8) | 1:#x}"]
    defs += [f"-DC_{k.upper()}={v}" for k, v in CTL_OFFS.items()]
    code, syms = lb.compile_(os.path.join(lb.M4, "metro_m4.s"),
                             ["-mcpu=cortex_m4", "-x", "assembler-with-cpp", *defs, "-Wl,-e,metro_tick"],
                             at, ("metro_tick", "metro_tap", "metro_data"), lb.ASM_LD)
    assert syms["metro_tick"] == at, syms
    return code, syms


def hook(syms):
    """The trampoline mc_init writes at HOOK_AT: `ldr.w pc, [pc]` and &metro_tap."""
    return bytes.fromhex("dff800f0") + struct.pack("<I", syms["metro_tap"] | 1)
