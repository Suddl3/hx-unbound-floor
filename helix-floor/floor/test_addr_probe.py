"""Emulator test of m4/addr_probe.s (auto/floor_addresses.py's probe: where the poke keeps its pointer, found on the unit).

The probe is called the way the poke calls code (m4/floor_mirror.s fp_call: blx, lr back into fm_peekset). The
screen mirror module sits where two build mixes put it; the poke's pointer word holds the probe's address, as it does
during the call. Checked: the committed bytes against the source (with zig), the copy and its bounds (each local SRAM
bank is mapped alone, so a read past a bank's end would fault), and read_probe's answer.
usage: python test_addr_probe.py"""
import os
import struct
import subprocess
import sys
import tempfile

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R4

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "auto"))
import floor_addresses as fa  # noqa: E402
import screen_mirror  # noqa: E402


def assembled():
    """The source assembled with zig (None without it), and out_at's offset."""
    try:
        import ziglang  # noqa: F401
    except ImportError:
        return None, None
    with tempfile.TemporaryDirectory() as d:
        obj, out = os.path.join(d, "m.o"), os.path.join(d, "m.bin")
        env = dict(os.environ, ZIG_LOCAL_CACHE_DIR=os.path.join(d, "l"), ZIG_GLOBAL_CACHE_DIR=os.path.join(d, "g"))
        zig = [sys.executable, "-m", "ziglang"]
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c",
                              os.path.join(HERE, "m4", "addr_probe.s"), "-o", obj], check=True, timeout=60, env=env,
                       capture_output=True)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, out], check=True, timeout=60, env=env)
        code = open(out, "rb").read()
        b = open(obj, "rb").read()
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                syms[b[st[4] + nm:].split(b"\0")[0].decode()] = val
    return code, syms.get("out_at")


code, out_at = assembled()
if code is None:
    print("(zig not installed: the committed bytes are not checked against the source)")
else:
    assert code == fa.PROBE_BIN, "m4/addr_probe.s assembles to other bytes than floor_addresses.PROBE_BIN:\n" + code.hex()
    assert out_at == fa.PROBE_OUT, out_at

mcode, msyms = screen_mirror.load()
RET = 0x20000100


def run(mirror_at, lr_at=None, extra=()):
    """Call the probe with the mirror module at mirror_at, the pointer word holding the probe's address; the copy."""
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x20000), (0x10080000, 0x12000), (0x20000000, 0x10000), (0x28000000, 0x2000000)):
        mu.mem_map(base, size)                  # each bank alone: a read past its end faults
    mu.mem_write(fa.PROBE_AT, fa.probe_code())
    if mirror_at is not None:
        mu.mem_write(mirror_at, mcode)
        mu.mem_write(mirror_at + msyms["fm_ptr"], struct.pack("<I", fa.PROBE_AT))
    for at in extra:                            # other words that happen to equal the probe's address
        mu.mem_write(at, struct.pack("<I", fa.PROBE_AT))
    lr = (mirror_at + msyms["fm_peekset"] + 40) if lr_at is None else lr_at       # (inside fm_peekset, as fp_call's)
    mu.reg_write(UC_ARM_REG_LR, lr | 1)
    mu.reg_write(UC_ARM_REG_SP, 0x20008000)
    mu.reg_write(UC_ARM_REG_R4, 0xA5A5A5A5)
    mu.emu_start(fa.PROBE_AT | 1, lr & ~1, count=100_000)
    assert mu.reg_read(UC_ARM_REG_SP) == 0x20008000 and mu.reg_read(UC_ARM_REG_R4) == 0xA5A5A5A5
    return bytes(mu.mem_read(fa.PROBE_COPY, fa.COPY_MAX)), lr


# the mirror after segment 1 (the pedal mixes: 0x1008c544, SPMNL's), and in the segment 0 cave (0x1001f208)
for at in (0x1008c544, 0x1001f208):
    raw, lr = run(at)
    lo, hi = struct.unpack_from("<2I", raw, 4)
    assert struct.unpack_from("<I", raw)[0] == lr | 1 and lo == (lr & ~3) - 2048 and hi == (lr & ~3) + 2048, (hex(lo), hex(hi))
    got = fa.read_probe(raw)
    assert got["fm_ptr"] == at + msyms["fm_ptr"] and got["mirror"] == at, {k: hex(v) for k, v in got.items()}

# near a bank's end: the copy stops there (a read past it would have faulted above)
at = 0x10092000 - len(mcode) - 4 & ~3
raw, lr = run(at)
lo, hi = struct.unpack_from("<2I", raw, 4)
assert hi == 0x10092000 and fa.read_probe(raw)["fm_ptr"] == at + msyms["fm_ptr"]
at = 0x10000000 + 16
raw, lr = run(at)
assert struct.unpack_from("<I", raw, 4)[0] == 0x10000000 and fa.read_probe(raw)["mirror"] == at

# an older mirror module (other bytes): fm_ptr still found by its value alone, the mirror's base not said
raw, lr = run(0x1008c544)
got = fa.read_probe(raw, mirror_bin=(b"\x00\xbf\x00\xbf" + mcode[4:], msyms))
assert got["fm_ptr"] == 0x1008c544 + msyms["fm_ptr"] and got["mirror"] is None

# not sure: no such word, or two of them; lr outside local SRAM copies nothing
for case in ({"mirror_at": None, "lr_at": 0x1008c700}, {"mirror_at": 0x1008c544, "extra": (0x1008c544 + 1200,)},
             {"mirror_at": None, "lr_at": 0x20001000}):
    raw, _ = run(**case)
    try:
        fa.read_probe(raw)
    except fa.NotFound as e:
        assert e.why == "probe"
    else:
        raise AssertionError(f"read_probe trusted {case}")
lo, hi = struct.unpack_from("<2I", raw, 4)
assert lo >= hi, "lr outside local SRAM: nothing copied"

# the identify answer's "la" (builds from ver 2)
la = [0x1008c544, 0x1008c928, 0x1001f484, 0x1001fabc, 0x1001fb34]
assert fa.from_identify({"la": la}) == dict(zip(fa.KEYS, la))
assert fa.from_identify({"la": [None, None, 0x1001f484, 0x1001fabc, 0x1001fb34]})["fm_ptr"] is None
assert fa.from_identify({"ver": 1}) is None and fa.from_identify(None) is None
assert fa.from_identify({"la": [0x40000000] * 5}) is None, "an address outside RAM: not trusted"
print("OK addr_probe: fm_ptr found in both module places, copy kept inside its bank, unsure answers refused")
