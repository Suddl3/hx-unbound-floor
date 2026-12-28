"""Which input a gate core listens to, in the DSP simulator (NAM_KEY_NOISE, docs/NGK_TEST1.md).

A Sidechain/Key block needs the stock core to take [audio, key] and to leave the key buffer alone: ListenWrite reads it
later, and the stereo model copies it for the second core. Hard Gate's core (0x23f0) has passed on the unit; Noise
Gate's (0x2720) has the same place in its composite, and this runs its stock code to see the same.

A core's inputs are neighbouring 16-sample buffers from I1 (audio, then key), its output I2, its words I0 (DM) and
I8 (PM). The threshold and decay words are set to the parameters' values without the control code's conversion, so the
open gate's gain here is not 1: only open against closed is compared.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upstream import SHARC  # noqa: E402
sys.path.insert(0, SHARC)
import ssim  # noqa: E402

NOISE_CORE = 0x2720
REGISTRY, ROWS, PROCESS = 0x200000, 290, 5             # rows of 8 words: id, init, .., .., control, process, DM, PM
STATE, PMEM, IN, OUT = 0x21000, 0x22000, 0x24000, 0x24100
QUIET, LOUD, THRESH, DECAY, BLOCKS = 1e-5, 0.5, -48.0, 0.5, 30


def _run(pm, dm, entry, audio, key):
    """|output| at the end of 30 blocks, and whether anything wrote to the inputs."""
    f2b, mem, touched = ssim.f2b, dict(dm), set()
    mem.update({STATE: f2b(THRESH), STATE + 1: f2b(DECAY), STATE + 2: 0, STATE + 3: 0, PMEM: 0, PMEM + 1: 0})
    for _ in range(BLOCKS):
        s = ssim.Sim()
        s.pm.update(pm)
        s.dm.update(mem)
        for k, v in ((5, 0), (6, 1), (7, 0xffffffff), (13, 0), (14, 1), (15, 0xffffffff)):
            s.set(0x20 + k, v)
        for reg, v in ((0x16, 0x9000), (0x17, 0x9000), (0x40, STATE), (0x41, IN), (0x42, OUT), (0x48, PMEM)):
            s.set(reg, v)
        for k in range(16):
            s.dm[IN + k], s.dm[IN + 16 + k] = f2b(audio * (-1) ** k), f2b(key * (-1) ** k)
        wr = s.wr
        s.wr = lambda a, v: (touched.add(a & 0xffffffff), wr(a, v))[1]
        s.call(entry, limit=5000)
        mem = s.dm
    return abs(ssim.b2f(mem[OUT + 15])), bool(touched & set(range(IN, IN + 32)))


def member(pm, dm, typ, x, words=()):
    """One call of a member whose output buffer is its first input buffer. x: its input buffers, one after the other;
    words: its state words (linear gains), DM and PM alike. -> those buffers after the call."""
    (row,) = [k for k in range(ROWS) if dm.get(REGISTRY + 8 * k) == typ]
    s = ssim.Sim()
    s.pm.update(pm)
    s.dm.update(dm)
    for k, v in ((5, 0), (6, 1), (7, 0xffffffff), (13, 0), (14, 1), (15, 0xffffffff)):
        s.set(0x20 + k, v)
    for reg, v in ((0x16, 0x9000), (0x17, 0x9000), (0x40, STATE), (0x41, IN), (0x42, IN), (0x48, PMEM)):
        s.set(reg, v)
    for k, v in enumerate(words):
        s.dm[STATE + k] = s.dm[PMEM + k] = ssim.f2b(v)
    for k, v in enumerate(x):
        s.dm[IN + k] = ssim.f2b(v)
    s.call(dm[REGISTRY + 8 * row + PROCESS], limit=5000)
    return [ssim.b2f(s.dm[IN + k]) for k in range(len(x))]


def run(pm, dm, core=NOISE_CORE):
    """pm / dm: Entry 2's loader view. -> {what: held}."""
    (row,) = [k for k in range(ROWS) if dm.get(REGISTRY + 8 * k) == core]
    entry = dm[REGISTRY + 8 * row + PROCESS]
    opened, w1 = _run(pm, dm, entry, LOUD, LOUD)
    closed, w2 = _run(pm, dm, entry, LOUD, QUIET)
    keyed, w3 = _run(pm, dm, entry, QUIET, LOUD)
    return {"key buffer unchanged": not (w1 or w2 or w3), "loud key opens": opened >= LOUD and keyed >= QUIET,
            "quiet key, loud audio stays closed": closed < opened / 1000}
