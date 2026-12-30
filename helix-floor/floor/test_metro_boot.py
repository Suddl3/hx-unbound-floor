"""The metronome at boot, on a METRONOME=1 image itself: its own bytes, with no module put in by the test.

- The image's reset code runs (Look A's reset copy, or without Look A the shared base's, puts the bank in SDRAM); the
  click engine is in the audio core's RAM.
- The boot stub runs (NAM Full's, or without it the metronome's own): nc_init and afb_init (where the build has them)
  are stubbed, mc_init runs last.
- Then 200 ticks with Metronome Off, On, Off: what test_metro_core asserts for the module, on the image's bytes. The
  post target the module chains behind is Look A's run-time lp_post (planted, as Look A's boot code does), or without
  Look A the image's own word (the DSP meter's trampoline, or the shared base's replay of the post).

The image is built beforehand (heavy: take a build slot) into METRO_STAGE_OUT (default: a folder in TEMP), with its
build log beside it (<image>.log, or build_mixes_parallel's <image>.build.log):
  Helix_Floor_v3.80.0_UNBOUND_MNLFI_METRO.hxf   BROWSE=0 build_floor2.py HX_FLOOR_HXF --mix MNLFI -o <it>
A test whose image is missing is skipped, naming it. METRO_BOOT_HXF names another flag-on image instead (any mix; the
METRO_BANK=small twin: set METRO_BANK=small too, so the expected bank is that one)."""
import functools
import os
import re
import struct
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metronome  # noqa: E402
import metro_bank  # noqa: E402
import m0_click  # noqa: E402
import settings as S  # noqa: E402

OUT = os.environ.get("METRO_STAGE_OUT") or os.path.join(tempfile.gettempdir(), "metro_stage_builds")
ON = os.environ.get("METRO_BOOT_HXF") or os.path.join(OUT, "Helix_Floor_v3.80.0_UNBOUND_MNLFI_METRO.hxf")
MK = 4
OFF_TICKS = 200
SITE = metronome.SITE


def log_path():
    return next((p for p in (ON + ".log", ON + ".build.log") if os.path.exists(p)), ON + ".log")


def need():
    if not os.environ.get("HX_FLOOR_HXF"):
        pytest.skip("needs HX_FLOOR_HXF")
    for p in (ON, log_path()):
        if not os.path.exists(p):
            pytest.skip(f"build it first: {p} (the docstring)")


@functools.lru_cache(None)
def boot_info():
    """(the module's address, the boot stub, {init name: address} in call order, the mix) from the build's log."""
    log = open(log_path(), encoding="utf-8").read().splitlines()
    line = next(x for x in log if x.startswith("stage_metro: "))
    at = int(re.search(r"m4 (0x[0-9a-f]+) \(", line).group(1), 16)
    mix = re.search(r"mix (\w*);", line).group(1)
    if "F" in mix:
        hook = next(x for x in log if x.startswith("FN6c boot hook"))
        stub = int(re.search(r"\.word (0x[0-9a-f]+)", hook).group(1), 16) & ~1
        inits = dict((k, int(v, 16)) for k, v in re.findall(r"(\w+_init) (0x[0-9a-f]+)", hook))
    else:
        hook = re.search(r"boot stub (0x[0-9a-f]+) \(([^;]*);", line)
        stub = int(hook.group(1), 16)
        inits = dict((k, int(v, 16)) for k, v in re.findall(r"(\w+_init) (0x[0-9a-f]+)", hook.group(2)))
    want = (["nc_init", "afb_init"] if "F" in mix or "C" in mix else []) + ["mc_init"]
    assert list(inits) == want, (mix, hook)
    return at, stub, inits, mix


UP = True                       # Look A has started (an image with it); False: the interface is set to Default, it never does


@pytest.fixture(params=["look a", "default"], autouse=True)
def interface(request, monkeypatch):
    need()
    if request.param == "default" and "L" not in boot_info()[3]:
        pytest.skip("an image without Look A")
    monkeypatch.setitem(globals(), "UP", request.param == "look a")


def target():
    """The post target the image's module chains behind: Look A's lp_post (planted), or the image's own word."""
    import metro_emu as E
    if "L" in boot_info()[3] and UP:
        return E.LOOK_POST
    return struct.unpack("<I", E.image_stock(ON)[SITE["post"]])[0]


def floor():
    import metro_emu as E
    look = "L" in boot_info()[3]
    return E, E.Floor(ON, init=False, placed=boot_info()[0], look_a=look and UP, target=None if look else target())


def booted():
    """The image after its reset code and the FN6c boot stub (every write logged, with PRIMASK)."""
    E, f = floor()
    _, stub, inits, _ = boot_info()
    assert inits["mc_init"] == f.syms["mc_init"] | 1
    mu, called = f.mu, []

    def stubbed(name):
        def h(u, a, s, _):
            called.append(name)
            u.reg_write(E.UC_ARM_REG_R0, 0)
            u.reg_write(E.UC_ARM_REG_PC, u.reg_read(E.UC_ARM_REG_LR))
        return h
    hooks = [mu.hook_add(E.UC_HOOK_CODE, stubbed(n), begin=inits[n] & ~1, end=inits[n] & ~1)
             for n in inits if n != "mc_init"]
    mc = inits["mc_init"] & ~1
    hooks.append(mu.hook_add(E.UC_HOOK_CODE, lambda u, a, s, _: called.append("mc_init"), begin=mc, end=mc))
    sp = E.SP - 0x1000
    mu.mem_write(sp + 0x208, struct.pack("<2I", 0x4444, E.RET | 1))   # the boot function's frame: r4, pc
    mu.reg_write(E.UC_ARM_REG_SP, sp)
    mu.reg_write(E.UC_ARM_REG_R4, 0)                                  # app_init2's result: success
    f.log.clear()
    f.log_all = True
    mu.emu_start(stub | 1, E.RET, count=4_000_000)
    f.log_all = False
    assert mu.reg_read(E.UC_ARM_REG_PC) == E.RET and called == list(inits), called
    for h in hooks:
        mu.hook_del(h)
    return E, f


def masked(E, f):
    """All memory but the module's own words: the module, the status block, the control block, stack, scratch."""
    out = {}
    for b, n in E.REGIONS:
        m = bytearray(f.read(b, n))
        for lo, ln in ((f.at, len(f.code)), (E.STATUS, 0x1000), (E.CTL, 152), (E.SP - 0x8000, 0x8000),
                       (E.SCRATCH, 0x1000)):
            if b <= lo < b + n:
                m[lo - b:lo - b + ln] = bytes(ln)
        out[b] = bytes(m)
    return out


def test_reset_puts_bank_and_engine():
    need()
    E, f = floor()
    import stage_metro
    bnk = stage_metro.bank()
    assert f.read(metro_bank.BANK, len(bnk)) == bnk                   # Look A's reset copy placed the bank
    code, _, _ = m0_click.build_image()
    assert f.read(m0_click.GAP[0], len(code)) == code                 # the click engine after Look A's audio hooks


def call_to(at, to):
    """The bytes of a call (bl) at `at` of `to`."""
    o = (to - at - 4) >> 1
    s, i1, i2 = o >> 23 & 1, o >> 22 & 1, o >> 21 & 1
    return struct.pack("<2H", 0xF000 | s << 10 | o >> 11 & 0x3FF, 0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | o & 0x7FF)


def test_the_preset_hooks_are_ready_before_the_first_load():
    """As the image's reset code leaves the memory, before any of stock's start: the module, its data and its six hooks.
    Stock's app start then loads the current preset, and only after it returns comes the boot stub."""
    need()
    E, f = floor()
    mem = E.base(ON)
    at = f.at
    region = next(b for b in mem if b <= at < b + len(mem[b]))
    assert mem[region][at - region:at - region + len(f.code)] == f.code
    code = mem[0x28000000]
    for a, want, new in metronome.preset_hooks(f.syms):
        assert code[a - 0x28000000:a - 0x28000000 + 8] == new
        assert at <= struct.unpack("<I", new[4:])[0] - 1 < at + len(f.code)
    d = f.syms["mp_data"] - at
    assert f.code[d:d + metronome.PRESET_OFF["done"] + 48] == bytes(metronome.PRESET_OFF["done"] + 48)
    start, load, stub = 0x28114362, 0x280938FC, 0x28114368          # app start's call, its preset load, the boot site
    assert code[start - 0x28000000:start - 0x28000000 + 4] == call_to(start, 0x280933BC)
    assert code[load - 0x28000000:load - 0x28000000 + 4] == call_to(load, 0x28104484) and stub > start


def test_boot_stub_inits_the_module():
    need()
    E, f = booted()
    tramp = [(a, v, pm) for a, s, v, pm in f.log
             if SITE["tap"] <= a < SITE["tap"] + 8 or SITE["fsp"] <= a < SITE["fsp"] + 8]
    assert len(tramp) == 4 and all(pm == 1 for _, _, pm in tramp)
    assert f.mu.reg_read(E.UC_ARM_REG_PRIMASK) == 0
    assert f.site("tap") == f.ours("tap") and f.site("fsp") == f.ours("fsp")
    assert f.core()["boot"] == 3 and f.core()["refused"] == 0
    for name in ("send", "post", "tx"):                                # the run-time sites: untouched at boot
        assert f.site(name) == {"post": struct.pack("<I", target())}.get(name, f.stock[SITE[name]]), name
    d = f.syms["mc_data"] - f.at                                       # the listener, class 3, "metro"
    node = f.syms["mc_data"] + f.code.index(b"metro\0", d) - d - 0x1c
    assert f.get(node + 8) == f.syms["mc_tick"] | 1 and f.read(node + 0x10, 1) == b"\x03"
    head, n, seen = f.lists + 8 * 3, f.get(f.lists + 8 * 3), set()
    while n != head and n not in seen:
        seen.add(n)
        n = f.get(n)
    assert node in seen


def test_off_on_off():
    """200 ticks Off change nothing outside the module's own words and call nothing; On installs every site in order;
    Off (with the click running) puts every run-time site back, and memory equals a twin that only stayed Off."""
    need()
    E, f = booted()
    _, twin = booted()
    end, d0 = f.at + len(f.code), f.syms["mc_data"]
    bad, called, reads, st = [], set(), [], {"prev": 0, "ret": 0}

    def wr(u, access, addr, size, value, _):
        pc = u.reg_read(E.UC_ARM_REG_PC)
        if f.at <= pc < end and not (d0 <= addr < end or
                                     E.SP - 0x8000 <= addr < E.SP):
            bad.append((hex(addr), size))

    def flow(u, a, s_, _):                                             # any way out of the module but mc_tick's return
        if a == f.syms["mc_tick"]:
            st["ret"] = u.reg_read(E.UC_ARM_REG_LR) & ~1
        if f.at <= st["prev"] < end and not (f.at <= a < end) and a != st["ret"]:
            called.add(a)
        st["prev"] = a

    def rd(u, access, addr, size, value, _):
        if f.at <= u.reg_read(E.UC_ARM_REG_PC) < end and not (f.at <= addr < end or E.SP - 0x8000 <= addr < E.SP):
            reads.append(addr)
    hs = [f.mu.hook_add(E.UC_HOOK_CODE, flow), f.mu.hook_add(E.UC_HOOK_MEM_WRITE, wr),
          f.mu.hook_add(E.UC_HOOK_MEM_READ, rd)]
    before = {name: f.site(name) for name in ("send", "post", "tx")}
    f.tick(OFF_TICKS)
    for h in hs:
        f.mu.hook_del(h)
    assert not bad, bad[:10]
    assert not called, sorted(map(hex, called))[:4]
    assert {name: f.site(name) for name in before} == before
    assert f.core()["ticks"] == OFF_TICKS and f.core()["step"] == 0 and f.status()["magic"] == 0   # no status while Off
    # (the last two: metro_preset.c's look at the handlers of the editor's commands 0x18 and 0x19)
    assert set(reads) <= {E.APP_STARTED, E.word_at(58), E.word_at(59), 0x281C9464, 0x281C9478}, sorted(map(hex, set(reads)))

    f.on(MK)                                                           # On: every site ours, in the module's order
    for name in ("tap", "fsp", "send", "post", "tx"):
        assert f.site(name) == f.ours(name), name
    st_ = f.status()
    assert st_["magic"] == metronome.STATUS_MAGIC and st_["mask"] == 0x7F and st_["post"] == f.get(SITE["post"])
    assert f.data()["enabled"] == 1 and f.data()["k"] == MK and f.metro()["follow"] == 1
    f.press(MK)                                                        # a tap: stock's (as the twin's below)
    f.put(f.syms["mm_data"] + 12, 1)                                   # START/STOP's word (mm_data's run)
    f.tick()
    assert f.get(E.CTL) == 1                                           # the click runs

    f.set("on", 0)                                                     # Off
    f.tick()
    stocked = {"send": f.stock[SITE["send"]], "post": struct.pack("<I", target()), "tx": f.stock[SITE["tx"]]}
    for name, want in stocked.items():
        assert f.site(name) == want, name
    assert f.site("tap") == f.ours("tap") and f.site("fsp") == f.ours("fsp")   # boot's, inert while Off
    c = f.core()
    assert f.get(E.CTL) == 0 and f.data()["enabled"] == 0 and f.metro()["follow"] == 0
    assert c["step"] == c["mask"] == c["on"] == 0 and c["linked"] == 0
    st_ = f.status()                                                   # written once more by the removal
    assert st_["mask"] == 0 and st_["state"] & 0xFF00FFFF == 0 and st_["post"] == target() and st_["tx"] == f.get(SITE["tx"])
    twin.tick(OFF_TICKS)
    twin.set("switch", metronome.SWITCH_KS.index(MK))
    twin.tick(len(metronome.STEPS))
    twin.call(SITE["fsp"], E.FSP)
    twin.post(1, 0x20 + MK, 1), twin.post(1, 0x20 + MK, 2), twin.post(1, 0x20 + MK, 3)
    twin.tick(2)
    a, b = masked(E, f), masked(E, twin)
    for base in a:
        if a[base] != b[base]:
            diff = [hex(base + i) for i in range(len(a[base])) if a[base][i] != b[base][i]]
            raise AssertionError((hex(base), diff[:8]))
    f.tick(5)                                                          # and stays so
    for name, want in stocked.items():
        assert f.site(name) == want, name
