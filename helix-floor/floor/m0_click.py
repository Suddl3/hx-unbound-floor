"""The metronome's click engine on the audio core (m4/m0_click.s), armed by the stock tx pointer.

The interrupt's tx callback pointer (0x20009518) names click_tx, which calls the stock callback with the context in
r0 and adds a click to USB 1/2 playback (slots 0/1), counted in I2S frames. The M4 module (metronome.py) or the developer
tool m0_click_ctl.py writes the control block; the engine keeps its state after it, then the sound slots, each {address, count} of int16 mono 48 kHz
samples anywhere the audio core reads: `normal` (every beat when there is no bar, accent < 2) and `beats` (beat n of
the bar plays slot n, n < 12; later beats play `normal`). By default the samples follow in the free area: the
synthesized bursts below, the 2 kHz one for the bar's first beat, the 1 kHz one for the others. m0_click_ctl.py's
`wav` puts other sounds there, or a spoken count in SDRAM.

build(code_at, data_at[, normal, accent]) -> (code, data, {click_tx, ctl}); build_image() -> the image's (code,
control block, {click_tx, ctl}). Test: test_m0_click.py."""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

STOCK_TX = 0x20002D95           # the stock tx word callback (Thumb)
TX_POINTER = 0x20009518         # where the I2S interrupt finds it
GAP = (0x20006754, 0x20006800)  # after Look A's audio hooks (m0_idle, 132 B), up to the audio core's zeroed data (look_boot.M0_END)
FREE = (0x20009970, 0x2000BE00) # unused audio-core RAM (checked live: no change across streaming and MIDI)

FS = 48000
BURST = 288                     # frames a click lasts (6 ms)
STEP = BURST // 8               # the decay: one more right shift every STEP frames
AMP = 0.5                       # the burst's peak, of full scale (-6 dBFS at level 0)
FREQ, FREQ_DOWN = 1000, 2000    # the click and the downbeat's (the same sine read twice as fast)

CTL = ("on", "period", "accent", "level", "restart")           # host-written words (their offsets are fixed: the M4
STATE = ("count", "beat", "tab", "slot", "out", "seen", "smp")  # side writes them); the engine's words
NBEATS = 12
SLOTS = ("normal",) + tuple(f"beat{n}" for n in range(NBEATS))  # the sound slots: {samples' address, count}
OFF = {n: 4 * k for k, n in enumerate(CTL + STATE)}
OFF.update({n: 4 * len(CTL + STATE) + 8 * k for k, n in enumerate(SLOTS)})
SAMPLES = 4 * len(CTL + STATE) + 8 * len(SLOTS)                 # the samples in the free area, after the slots
DEFAULTS = dict(on=0, period=FS * 60 // 120, accent=4, level=3, restart=0)


def burst(freq):
    """The burst's int16 samples: the sine, one more right shift every STEP frames."""
    return [round(AMP * 2**15 * math.sin(2 * math.pi * freq * k / FS)) >> (k // STEP) for k in range(BURST)]


def within(at, size, area):
    return area[0] <= at and at + size <= area[1]


def budget(code_at, data_at):
    """-> (start, end) of the samples: after the slots, to the end of the data's area (or the code, if it follows)."""
    area = next(a for a in (GAP, FREE) if a[0] <= data_at < a[1])
    start, end = data_at + SAMPLES, area[1]
    if start <= code_at < end:
        end = code_at
    return start, end & ~1


def table(normal, accent):
    """The slots for a click and its accent: {address, count} pairs, from slot normal on (the bar's first beat
    plays the accent, the others and every beat without a bar the click)."""
    return [normal, accent] + [normal] * (NBEATS - 1)


def sounds(data_at, normal, accent):
    """The slots and the samples (from OFF["normal"] on): two lists of int16, the samples in the free area."""
    for x in (normal, accent):
        assert all(-0x8000 <= v < 0x8000 for v in x)
    n_at = data_at + SAMPLES
    a_at = n_at + 2 * len(normal)
    slots = table((n_at, len(normal)), (a_at, len(accent)))
    return struct.pack(f"<{2 * len(slots)}I", *sum(slots, ())) + \
        struct.pack(f"<{len(normal) + len(accent)}h", *normal, *accent)


def data(data_at, normal=None, accent=None):
    """The data area's first contents: the control block (off), the state (the beat's slot selected), the slots with
    their sounds (by default the 1 kHz and 2 kHz bursts)."""
    words = [DEFAULTS[n] for n in CTL] + [0] * len(STATE)
    words[len(CTL) + STATE.index("tab")] = data_at + OFF["normal"]
    return struct.pack(f"<{len(words)}I", *words) + sounds(
        data_at, burst(FREQ) if normal is None else normal, burst(FREQ_DOWN) if accent is None else accent)


def build(code_at, data_at, normal=None, accent=None):
    import look_boot as lb                                      # (zig: not on a build's path, build_image)
    assert data_at % 4 == 0 and code_at % 2 == 0, (hex(code_at), hex(data_at))
    code, syms = lb.compile_(os.path.join(lb.M4, "m0_click.s"),
                             ["-mcpu=cortex_m0", "-x", "assembler-with-cpp", f"-DDATA={data_at:#x}",
                              f"-DSTOCK_TX={STOCK_TX:#x}", "-Wl,-e,click_tx"],
                             code_at, ("click_tx",), lb.ASM_LD)
    assert syms["click_tx"] == code_at, syms
    d = data(data_at, normal, accent)
    assert any(within(code_at, len(code), a) for a in (GAP, FREE)), f"m0_click: code {len(code)} B at {code_at:#x}"
    assert any(within(data_at, len(d), a) for a in (GAP, FREE)), f"m0_click: data {len(d)} B at {data_at:#x}"
    assert code_at + len(code) <= data_at or data_at + len(d) <= code_at, "m0_click: code and data overlap"
    assert data_at + len(d) <= budget(code_at, data_at)[1], "m0_click: the sounds are longer than the room"
    return code, d, dict(click_tx=code_at, ctl=data_at)


def image_block():
    """The first contents of the image's control block (build_image)."""
    return data(FREE[0], [], [])


def build_image():
    """The engine as the firmware image carries it: the code at GAP[0] (exactly the gap's room; prebuilt, metro_prebuilt)
    and the first contents of the control block at FREE[0]: off, 120 BPM, the state, and the 13 slots, all empty (silent).
    No samples sit in the audio core's RAM: the M4 side points the slots at the sound bank in SDRAM (metro_bank.py)."""
    import metro_prebuilt
    if metro_prebuilt.compiling():
        code, block, syms = build(GAP[0], FREE[0], [], [])
    else:
        code, block, syms = metro_prebuilt.engine(), image_block(), dict(click_tx=GAP[0], ctl=FREE[0])
    assert len(code) <= GAP[1] - GAP[0], f"m0_click: code {len(code)} B, room {GAP[1] - GAP[0]}"
    assert len(block) == SAMPLES, len(block)
    return code, block, syms


def period(bpm):
    """Frames a beat at 48 kHz (the engine has no divider; the host or the M4 sends this)."""
    return round(FS * 60 / bpm)


if __name__ == "__main__":
    for code_at, data_at in ((GAP[0], FREE[0]), (FREE[0], FREE[0] + 0x100)):
        code, d, syms = build(code_at, data_at)
        start, end = budget(code_at, data_at)
        print(f"code {len(code)} B at {code_at:#x}, data {len(d)} B at {data_at:#x}; "
              f"samples {start:#x}..{end:#x}: {(end - start) // 2} in all")
