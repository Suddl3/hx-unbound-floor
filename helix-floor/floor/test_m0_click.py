"""m0_click (the metronome's click engine) on the real audio core: stock segment 3 (HX_FLOOR_HXF) with the engine at its place; the
I2S interrupt 0x200046d4 runs as on the unit and calls click_tx through the driver state's pointer (0x20009518), which
calls the stock callback 0x20002d94. Only what guards against a crash, a hang or a wrong beat: the beat timing, the
downbeat, the level, Off, restart, a period change, the areas, no fault."""
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE  # noqa: E402
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_CPU_ARM_CORTEX_M0  # noqa: E402
import m0_click as C  # noqa: E402

ISR, DRV, CTX = 0x200046D4, 0x20009510, 0x20006AF8      # the interrupt, its driver state, the USB audio context
I2S_STATE, I2S_RX, I2S_TX = 0x400A2010, 0x400A200C, 0x400A2008


def stock_seg3():
    """Segment 3 (the audio core's code and data at 0x20000000) of the stock image in HX_FLOOR_HXF."""
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(os.environ["HX_FLOOR_HXF"])
    e0 = pa.get_entry_swapped(data, 0)
    off = 0x34
    for _ in range(struct.unpack_from("<5I", e0, 0)[4]):
        size, dst, nxt = struct.unpack_from("<3I", e0, off)
        if dst == 0x20000000:
            return e0[off + 12:off + 12 + size]
        off = nxt

PLACES = {"gap+free": (C.GAP[0], C.FREE[0]), "free": (C.FREE[0], C.FREE[0] + 0x100)}
ERR_STUB, RET = 0x1100, 0x1000
SDRAM = 0x29800000                                      # (mapped: a sound slot may point into SDRAM)
SEG3 = None


def need_stock():
    if not os.environ.get("HX_FLOOR_HXF"):
        pytest.skip("needs HX_FLOOR_HXF")


def u32(v):
    return v & 0xFFFFFFFF


def click(c, down=False, level=0):
    """The word the engine adds c frames into a beat (audio in bits 31..16)."""
    if not 0 <= c < C.BURST:
        return 0
    return u32((C.burst(C.FREQ_DOWN if down else C.FREQ)[c] >> level) << 16)


class Floor:
    """The audio core with the engine loaded and armed; rx words from a counter (slot 0 with its marker)."""

    def __init__(self, place="gap+free", host=None):
        global SEG3
        need_stock()
        SEG3 = SEG3 or bytes(stock_seg3())
        if place == "image":
            code_at, data_at = C.GAP[0], C.FREE[0]
            self.code, self.data, self.syms = C.build_image()
        else:
            code_at, data_at = PLACES[place]
            self.code, self.data, self.syms = C.build(code_at, data_at)
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        mu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M0)
        for base, size in ((0x20000000, 0x10000), (0x40000000, 0x200000), (0, 0x2000), (SDRAM, 0x100000)):
            mu.mem_map(base, size)
        mu.mem_write(0x20000000, SEG3)
        mu.mem_write(code_at, self.code)
        mu.mem_write(data_at, self.data)
        mu.mem_write(ERR_STUB, bytes.fromhex("7047"))      # bx lr
        self.errors, self.tx, self.k = 0, [], 0
        self.put(DRV + 0, CTX)
        self.put(DRV + 8, self.syms["click_tx"] | 1)        # armed
        self.put(DRV + 0xC, 0)                              # no rx callback (the ISR skips it)
        self.put(DRV + 0x10, ERR_STUB | 1)
        self.put(DRV + 0x14, 1)                             # locked
        self.put(DRV + 0x18, 7)                             # the next word is slot 0
        self.put(I2S_STATE, 4 << 8)                         # 4 words in the rx FIFO, the tx FIFO empty
        if host:                                            # one queued OUT entry: host words, 0xe0 bytes (7 frames)
            ring, buf = 0x2000A000, 0x2000A100
            self.put(CTX + 0x74, 2)
            self.put(CTX + 0x38, ring)
            mu.mem_write(CTX + 0x48, struct.pack("<2H", 0, 0))
            mu.mem_write(CTX + 0x42, b"\x05")
            self.put(ring + 0x10, buf)
            self.put(ring + 0x14, 0xE0)
            for i in range(0xE0 // 4):
                self.put(buf + 4 * i, host(i))

        def err(u, addr, size, _):
            self.errors += 1
        mu.hook_add(UC_HOOK_CODE, err, begin=ERR_STUB, end=ERR_STUB)

        def rd(u, a, addr, n, v, _):
            u.mem_write(I2S_RX, struct.pack("<I", int(self.k % 8 == 0)))
            self.k += 1
        mu.hook_add(UC_HOOK_MEM_READ, rd, begin=I2S_RX, end=I2S_RX + 3)

        def wr(u, a, addr, n, v, _):
            self.tx.append(u32(v))
        mu.hook_add(UC_HOOK_MEM_WRITE, wr, begin=I2S_TX, end=I2S_TX + 3)

    def put(self, addr, value):
        self.mu.mem_write(addr, struct.pack("<I", u32(value)))

    def get(self, addr):
        return struct.unpack("<I", self.mu.mem_read(addr, 4))[0]

    def set(self, **kw):
        for name, v in kw.items():
            self.put(self.syms["ctl"] + C.OFF[name], v)

    def state(self, name):
        return self.get(self.syms["ctl"] + C.OFF[name])

    def slot(self, name, samples, at):
        """Puts int16 samples at `at` and points slot `name` at them (address, count)."""
        self.mu.mem_write(at, struct.pack(f"<{len(samples)}h", *samples))
        self.set(**{name: at})
        self.put(self.syms["ctl"] + C.OFF[name] + 4, len(samples))

    def restart(self):
        self.set(restart=self.state("restart") + 1)

    def frames(self, n):
        """Runs n frames (two interrupts of 4 words each); -> their 8 tx words each."""
        mu = self.mu
        start = len(self.tx)
        for _ in range(2 * n):
            mu.reg_write(UC_ARM_REG_SP, 0x2000BF00)
            mu.reg_write(UC_ARM_REG_LR, RET | 1)
            mu.emu_start(ISR | 1, RET, count=5000)
            assert mu.reg_read(UC_ARM_REG_PC) == RET and mu.reg_read(UC_ARM_REG_SP) == 0x2000BF00
        assert self.errors == 0
        w = self.tx[start:]
        assert len(w) == 8 * n
        return [w[8 * f: 8 * f + 8] for f in range(n)]


def onsets(frames):
    """Frames where a click starts (level 0): slot 1 is the sine's k = 0 (zero), then its k = 1."""
    s = [f[1] for f in frames]
    return [k for k in range(len(s) - 1) if s[k] == 0 and s[k + 1] == click(1)]


def check_beats(frames, beats, level=0, downs=()):
    """Every frame's words: slot 0 the click with its marker, slot 1 the click, the rest the stock's zero."""
    for f, words in enumerate(frames):
        last = max((b for b in beats if b <= f), default=None)
        want = 0 if last is None else click(f - last, last in downs, level)
        assert words == [want | 1, want, 0, 0, 0, 0, 0, 0], (f, last, [hex(w) for w in words[:2]])


def test_areas():
    for code_at, data_at in PLACES.values():
        code, data, syms = C.build(code_at, data_at)
        assert syms == dict(click_tx=code_at, ctl=data_at)
        assert len(data) == C.SAMPLES + 4 * C.BURST and data_at + len(data) <= C.FREE[1]
    with pytest.raises(AssertionError):
        C.build(C.GAP[0], C.GAP[0] + 0x40)                 # data in the gap: does not fit
    with pytest.raises(AssertionError):
        C.build(C.FREE[1] - 0x40, C.FREE[0])


def test_burst_is_the_sine():
    import math
    b, d = C.burst(C.FREQ), C.burst(C.FREQ_DOWN)
    for k in range(C.STEP):
        assert abs(b[k] - C.AMP * 2**15 * math.sin(2 * math.pi * k / 48)) <= 0.5
        assert abs(d[k] - C.AMP * 2**15 * math.sin(2 * math.pi * 2 * k / 48)) <= 0.5
    for k in range(C.BURST):                                # one more right shift every STEP frames
        assert abs(b[k]) <= C.AMP * 2**15 / 2 ** (k // C.STEP) + 1


@pytest.mark.parametrize("place", PLACES)
def test_beats_every_period(place):
    m = Floor(place)
    m.set(on=1, period=400, accent=0, level=0)
    m.restart()
    fr = m.frames(1300)
    check_beats(fr, [0, 400, 800, 1200])
    assert onsets(fr) == [0, 400, 800, 1200]


def test_accent_downbeat_is_2khz():
    m = Floor()
    m.set(on=1, period=300, accent=3, level=1)
    m.restart()
    fr = m.frames(1300)
    beats = list(range(0, 1300, 300))
    check_beats(fr, beats, level=1, downs={0, 900})
    cross = lambda b: sum(1 for k in range(b, b + 200) if (fr[k][1] >> 31) != (fr[k + 1][1] >> 31))  # noqa: E731
    assert cross(0) == 2 * cross(300)


def test_level_scales_and_off_is_silent():
    m = Floor()
    m.set(on=1, period=400, accent=0, level=3)
    m.restart()
    check_beats(m.frames(400), [0], level=3)
    m.set(on=0)
    assert m.frames(400) == [[0] * 8] * 400                 # Off: the stock's zero word, no marker added


def test_off_passes_the_stream_untouched():
    host = lambda i: 0x01234500 + (i % 8 << 12) + (i % 8 == 0)   # noqa: E731  (slot 0 with its marker)
    m = Floor(host=host)
    m.set(on=0)
    assert sum(m.frames(7), []) == [host(i) for i in range(56)]


def test_stream_mixes_and_saturates():
    host = lambda i: (0x7FFFF000 if i % 8 < 2 else 0x00100000)   # noqa: E731  (slots 0/1 near full scale)
    m = Floor(host=host)
    m.set(on=1, period=400, accent=0, level=0)
    m.restart()
    fr = m.frames(7)
    assert fr[0] == [0x7FFFF001, 0x7FFFF000] + [0x00100000] * 6        # k = 0: the sine's zero
    for f in range(1, 7):                                               # the burst's positive half: saturated
        assert fr[f] == [0x7FFFFF01, 0x7FFFFF00] + [0x00100000] * 6, (f, [hex(w) for w in fr[f]])


def test_restart_starts_a_downbeat_at_the_next_frame():
    m = Floor()
    m.set(on=1, period=400, accent=4, level=0)
    m.restart()
    m.frames(150)                                           # beat 1 (a downbeat) at 0
    m.frames(300)                                           # beat 2 at 400
    m.restart()
    fr = m.frames(500)                                      # now 450: the next frame is beat 1 again
    check_beats(fr, [0, 400], downs={0})


def test_period_change_mid_beat():
    m = Floor()
    m.set(on=1, period=400, accent=0, level=0)
    m.restart()
    m.frames(100)
    m.set(period=600)                                       # longer: the next beat at 600, not 400 or 100 + 600
    fr = m.frames(1200)
    assert onsets(fr) == [500, 1100]
    m.set(period=50)                                        # shorter than the time since the last (1100 + 100 = 1200)
    fr = m.frames(130)
    assert onsets(fr) == [0, 50, 100]                       # the next frame, then every 50: no runaway count
    assert m.state("count") < 50


def test_period_zero_and_huge_do_not_hang():
    m = Floor()
    m.set(on=1, period=0, accent=0, level=0)
    m.restart()
    m.frames(20)
    m.set(period=0xFFFFFFFF, level=40, accent=0xFFFFFFFF)
    m.frames(20)
    assert m.errors == 0


def sound(n, seed):
    """n distinct non-zero int16 samples (the first 0, as the bursts start; every other far from 0)."""
    return [0] + [((k * 7919 + seed) % 20000 + 1000) * (1 if k % 2 else -1) for k in range(1, n)]


def check_sounds(frames, beats, level=0):
    """beats: {frame: samples}; each frame's slots 0/1 are the latest beat's sample at its count, or silence."""
    for f, words in enumerate(frames):
        last = max((b for b in beats if b <= f), default=None)
        x = beats[last] if last is not None else []
        c = f - last if last is not None else 0
        want = u32((x[c] >> level) << 16) if c < len(x) else 0
        assert words[:2] == [want | 1, want], (f, last, [hex(w) for w in words[:2]])


def test_variable_lengths_and_sdram_slot():
    m = Floor()
    long_, short = sound(700, 1), sound(40, 2)              # longer than a beat (cut by the next), shorter
    m.slot("normal", long_, SDRAM + 0x30000)                # in SDRAM
    m.slot("beat0", short, SDRAM + 0x50000)
    m.set(on=1, period=500, accent=0, level=2)              # no bar: every beat the normal slot
    m.restart()
    check_sounds(m.frames(1100), {0: long_, 500: long_, 1000: long_}, level=2)
    m.set(accent=3)                                         # a bar of 3: beat 1 plays slot beat0
    m.restart()
    fr = m.frames(1100)
    check_sounds(fr, {0: short, 500: C.burst(C.FREQ), 1000: C.burst(C.FREQ)}, level=2)   # beats 2, 3: the click


def test_per_beat_table_and_past_it():
    m = Floor()
    count = [sound(60 + 10 * n, n) for n in range(C.NBEATS)]
    for n, x in enumerate(count):
        m.slot(f"beat{n}", x, SDRAM + 0x1000 * n)
    m.set(on=1, period=100, accent=12, level=0)
    m.restart()
    check_sounds(m.frames(1300), {100 * k: count[k % 12] for k in range(13)})
    m.set(accent=14)                                        # beats 13 and 14 have no slot: the normal one
    m.restart()
    check_sounds(m.frames(1500), {100 * k: count[k % 14] if k % 14 < 12 else C.burst(C.FREQ) for k in range(15)})


def test_empty_slot_is_silent():
    m = Floor()
    m.slot("normal", [], C.FREE[0] + C.SAMPLES)
    m.set(on=1, period=100, accent=0, level=0)
    m.restart()
    assert m.frames(250) == [[1, 0, 0, 0, 0, 0, 0, 0]] * 250


def test_image_variant_sizes():
    code, block, syms = C.build_image()
    assert len(code) <= C.GAP[1] - C.GAP[0] == 172
    assert len(block) == 152 == C.SAMPLES
    assert syms == dict(click_tx=C.GAP[0], ctl=C.FREE[0])
    w = struct.unpack("<38I", block)
    assert w[C.OFF["on"] // 4] == 0 and w[C.OFF["period"] // 4] == C.period(120)
    assert all(w[C.OFF[n] // 4 + 1] == 0 for n in C.SLOTS)            # every slot empty


def test_image_variant_plays_sdram_slots():
    m = Floor("image")
    bank = SDRAM + 0x31000                                  # where the sound bank's samples start
    normal, down = sound(120, 3), sound(90, 4)
    m.slot("normal", normal, bank)
    m.slot("beat0", down, bank + 0x1000)
    for n in range(1, C.NBEATS):
        m.slot(f"beat{n}", normal, bank)
    m.set(on=1, period=300, accent=3, level=1)
    m.restart()
    check_sounds(m.frames(1300), {b: down if b % 900 == 0 else normal for b in range(0, 1300, 300)}, level=1)


def test_zero_len_slot_is_silent_and_counts():
    m = Floor("image")                                      # every slot empty, as the image starts (Sound Off)
    m.set(on=1, period=100, accent=4, level=0)
    m.restart()
    assert m.frames(450) == [[1, 0, 0, 0, 0, 0, 0, 0]] * 450   # the stock word out, the marker kept
    assert m.state("beat") == 1                             # beats 0..4 started: the bar's next is 1
