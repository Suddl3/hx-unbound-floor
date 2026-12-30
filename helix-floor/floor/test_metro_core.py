"""metronome: the settings part (the Metronome page's declarations; plain Python) and the M4 module (metro_core with
metro_m4 and metro_mode) in the emulator on a Look A + NAM Full image (metro_emu: MNLFI, the module in the tables' hole,
the image's own bytes at the patch sites): boot, install and removal at run time, the settings, Click To."""
import importlib
import os
import sys
import struct
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metronome  # noqa: E402
import settings as S  # noqa: E402


def test_metronome_settings_collect():
    """The metronome's settings, with METRONOME=1: collect takes them, every label and choice fits, the fields are the
    registry's, two Unbound pages."""
    want = ["on", "switch", "hold_time", "sound", "level", "beats", "accent", "tap_light", "tuner", "click_to", "dest_saved",
            "start_open", "per_preset"]
    m = types.SimpleNamespace(ENABLED=True, SETTINGS=metronome.SETTINGS_ALL, SETTINGS_TITLE="Metronome", __name__="metro_settings")
    got = S.collect([m])
    mine = [e for e in got if e.place.group == "metronome"]
    assert [e.place.key for e in mine] == ["metronome." + k for k in want] and all(e.full for e in mine)
    for e in mine:
        s = e.setting
        assert all(0 < len(p) <= S.LABEL_PART for p in s.label), s.key
        assert all(len(c) <= S.CHOICE_LEN for c in s.choices) and len(s.choices) <= S.MAX_CHOICES, s.key
    by = {e.place.key.split(".")[1]: e.setting for e in mine}
    assert by["dest_saved"].hidden and not any(s.hidden for k, s in by.items() if k != "dest_saved")
    sw = by["switch"]
    assert sw.choices[4] == "Default (FS11)" and sw.default == 4 and len(sw.choices) == 11
    assert "FS6" not in sw.choices and "TAP" not in sw.choices              # FS6 has a stock hold; TAP its tuner
    assert by["hold_time"].choices[by["hold_time"].default] == "0.6 s" and by["on"].choices == ("Off", "On", "On, No Marker")
    beats = by["beats"]
    assert beats.choices[0] == "2" and beats.choices[beats.default] == "4" and beats.choices[-1] == "12"
    assert by["level"].choices[by["level"].default] == "-24 dB" and by["sound"].choices[-1] == "Off"
    tap = by["tap_light"]
    assert tap.choices[0] == "Off" and set(tap.choices[1:]) == set(metronome.TAP_COLOUR_TYPES)
    assert tap.choices[tap.default] == ("White" if "White" in tap.choices else tap.choices[1])
    assert by["start_open"].choices == ("Off", "On") and by["start_open"].default == 0
    assert by["per_preset"].choices == ("Off", "On") and by["per_preset"].default == 0
    # two Unbound pages: the 12 visible settings, 6 each
    v = [S.vid("metronome." + k) for k in want if k != "dest_saved"]
    assert S.unbound_pages([m], got) == [("Unbound: Metronome", v[:6]), ("Unbound: Metronome", v[6:])]


def test_flag_off_declares_nothing():
    """Without METRONOME=1 the metronome's settings are in no build: no entry, no page, no group bit (its declarations are
    still there for the registry's check); with it they are, and the build gets the settings module."""
    import metro_settings as M
    bit = lambda group: 1 << S.GROUPS.index(group)      # noqa: E731
    saved = os.environ.pop("METRONOME", None)
    try:
        importlib.reload(M)
        assert M.ENABLED is False and M in S.loaded_features()
        ir = types.SimpleNamespace(ENABLED=True, SETTINGS=S.importlib.import_module("ir_filter").SETTINGS, __name__="ir_filter")
        off = S.collect([M, ir])
        assert off and not any(e.place.group == "metronome" for e in off) and not S.groups_mask(off) & bit("metronome")
        assert S.collect([M]) == ()
        os.environ["METRONOME"] = "1"
        importlib.reload(M)
        on = S.collect([M])
        assert M.ENABLED and S.has_module() and S.groups_mask(on) == bit("metronome") | bit("look_a")
        assert sum(e.place.group == "metronome" for e in on) == 13
    finally:
        os.environ.pop("METRONOME", None)
        if saved is not None:
            os.environ["METRONOME"] = saved
        importlib.reload(M)


# ---- the M4 module ----
import metro_emu as E  # noqa: E402
import metro_m4  # noqa: E402
import metro_mode  # noqa: E402
import m0_click  # noqa: E402

need_image = pytest.mark.skipif(not E.MNLFI, reason="set METRO_IMAGE_HXF to a Look A + NAM Full image (MNLFI, METRONOME=0)")
MK = 4
CTL = E.CTL
LOOK_OLD = E.lp.VA + E.lp.OLD_POST_AT         # where Look A keeps the post target it found
SITE = metronome.SITE
SLOTS = CTL + m0_click.OFF["normal"]
BANK = 0x29830000


def is_position_independent(b):
    """Thumb instructions in b that run the same anywhere: no branch, no PC-relative load or address, no pc written."""
    hws = list(struct.unpack(f"<{len(b) // 2}H", b))
    i = 0
    while i < len(hws):
        h = hws[i]
        if h >> 11 in (0b11101, 0b11110, 0b11111):            # 32-bit
            if i + 1 >= len(hws):
                return False
            ok = (h & 0xFF00) == 0xF800 and (h & 0xF) != 0xF and (hws[i + 1] >> 12) != 0xF  # load/store single
            if not ok:
                return False
            i += 2
            continue
        if not ((h & 0xFE00) == 0xB400 or (h & 0xFF00) == 0xB000 or h < 0x4400):   # push without pc, sp +/-, ALU
            return False
        i += 1
    return True


def test_module_fits_and_sites(monkeypatch):
    monkeypatch.setenv("METRO_COMPILE", "1")                            # (no build puts it there: no prebuilt module)
    code, syms = metronome.build(E.AT, {})
    code2, _ = metronome.build(E.AT + 4, {a: b"\xff" * n for a, n, *_ in metronome.SITES})
    assert len(code) == len(code2) <= metronome.LIMIT
    assert {k for k in ("mc_init", "mc_tick", "mc_data")} <= set(syms) and syms["mc_init"] % 2 == 0
    assert [(a, n) for a, n, *_ in metronome.SITES] == [(0x280DD7C8, 8), (0x280B6238, 8), (0x28156A44, 4),
                                                         (0x2808B66C, 4), (0x20009518, 4)]
    assert all(a % 4 == 0 for a, *_ in metronome.SITES)
    assert [w for _, _, _, w, _ in metronome.SITES] == ["boot", "boot", "run", "run", "run"]
    for m in (metro_m4, metro_mode):                                    # no stock bytes as constants in the source
        assert not {"HOOK_ORIG", "FSP_ORIG", "SEND_ORIG", "TAP_CALL"} & set(vars(m))
    import metro_bank
    assert metro_bank.BANK + len(metro_bank.build()) <= metronome.STATUS


@need_image
@pytest.mark.parametrize("path", ["image", "stock"])
def test_image_bytes_fit_the_replays(path):
    """The replayed instructions: tapTempo_onTap's first two run anywhere and +4 is a bl (mc_init decodes it);
    fsPerformView's 8 bytes run anywhere."""
    p = E.MNLFI if path == "image" else E.STOCK
    if not p:
        pytest.skip("set HX_FLOOR_HXF")
    st = E.image_stock(p)
    tap, fsp = st[SITE["tap"]], st[SITE["fsp"]]
    assert is_position_independent(tap[:4]) and is_position_independent(fsp)
    h1, h2 = struct.unpack_from("<HH", tap, 4)
    assert h1 & 0xF800 == 0xF000 and h2 & 0xD000 == 0xD000


@need_image
def test_init_registers_and_writes_trampolines_with_primask():
    f = E.Floor(init=False)
    f.log_all = True
    f.init()
    tramp = [(a, v, pm) for a, s, v, pm in f.log
             if SITE["tap"] <= a < SITE["tap"] + 8 or SITE["fsp"] <= a < SITE["fsp"] + 8]
    assert len(tramp) == 4 and all(pm == 1 for _, _, pm in tramp)
    assert f.mu.reg_read(E.UC_ARM_REG_PRIMASK) == 0
    assert f.site("tap") == f.ours("tap") and f.site("fsp") == f.ours("fsp")
    assert f.core()["boot"] == 3 and f.core()["refused"] == 0
    tap = f.stock[SITE["tap"]]                                          # the call at +4, decoded from the image
    h1, h2 = struct.unpack_from("<HH", tap, 4)
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    off = s << 24 | (1 ^ j1 ^ s) << 23 | (1 ^ j2 ^ s) << 22 | (h1 & 0x3FF) << 12 | (h2 & 0x7FF) << 1
    off -= (1 << 25) if s else 0
    assert f.metro()["tap_call"] == (SITE["tap"] + 8 + off) | 1
    head = f.lists + 8 * 3                                              # the listener, class 3, "metro"
    node = f.syms["mc_data"] + f.code.index(b"metro\0", f.syms["mc_data"] - E.AT) - (f.syms["mc_data"] - E.AT) - 0x1c
    assert f.get(node + 8) == f.syms["mc_tick"] | 1 and f.read(node + 0x10, 1) == b"\x03"
    n, seen = f.get(head), set()
    while n != head and n not in seen:
        seen.add(n)
        n = f.get(n)
    assert node in seen


@need_image
def test_init_refuses_a_changed_site():
    f = E.Floor(init=False)
    f.put(SITE["fsp"] + 4, 0x12345678)
    other = f.read(SITE["fsp"], 8)
    f.init()
    assert f.site("fsp") == other and f.site("tap") == f.ours("tap")
    assert f.core()["boot"] == 1 and f.core()["refused"] == 1
    f.set("on", 1)
    f.tick(10)
    c = f.core()
    assert c["step"] == metronome.STEPS.index("fsp") and c["stalled"] and c["refused"] == 2
    assert f.site("send") == f.stock[SITE["send"]] and f.get(SITE["post"]) == E.LOOK_POST


@need_image
def test_off_changes_nothing():
    """1000 ticks with Metronome Off: the module's code writes nothing but mc_data (its listener node inside) and its
    stack frame (not the status block); it reads only the On setting (and, once, the saved Destination); it calls no
    stock routine; the run-time sites stay as they were."""
    f = E.Floor()
    d0, end = f.syms["mc_data"], E.AT + len(f.code)
    bad, called = [], set()

    def hook(u, access, addr, size, value, _):
        pc = u.reg_read(E.UC_ARM_REG_PC)
        if E.AT <= pc < end and not (d0 <= addr < end or
                                     E.SP - 0x8000 <= addr < E.SP):
            bad.append((hex(addr), size))
    st = {"prev": 0, "ret": 0}

    def flow(u, a, s_, _):                                              # any way out of the module but mc_tick's return
        if a == f.syms["mc_tick"]:
            st["ret"] = u.reg_read(E.UC_ARM_REG_LR) & ~1
        if E.AT <= st["prev"] < end and not (E.AT <= a < end) and a != st["ret"]:
            called.add(a)
        st["prev"] = a
    f.mu.hook_add(E.UC_HOOK_CODE, flow)
    h = f.mu.hook_add(E.UC_HOOK_MEM_WRITE, hook)
    reads = []
    f.mu.hook_add(E.UC_HOOK_MEM_READ, lambda u, a_, addr, s_, v_, _: reads.append(addr) if
                  E.AT <= u.reg_read(E.UC_ARM_REG_PC) < end and not (E.AT <= addr < end or
                                                                     E.SP - 0x8000 <= addr < E.SP) else None)
    base = {name: f.site(name) for name in ("send", "post", "tx")}
    for _ in range(1000):
        f.tick()
    f.mu.hook_del(h)
    assert not bad, bad[:10]
    assert {name: f.site(name) for name in base} == base
    assert f.core()["ticks"] == 1000 and f.core()["step"] == 0 and f.status()["magic"] == 0   # no status while Off
    assert not called, sorted(map(hex, called))[:4]
    # (the last two: metro_preset.c's look at the handlers of the editor's commands 0x18 and 0x19)
    assert set(reads) <= {E.APP_STARTED, E.word_at(58), E.word_at(59), 0x281C9464, 0x281C9478}, sorted(map(hex, set(reads)))


@need_image
def test_install_order_and_words():
    f = E.Floor()
    f.set("on", 1)
    f.set("switch", metronome.SWITCH_KS.index(MK))
    md, mm = f.syms["metro_data"], f.syms["mm_data"]
    order = []
    for step in metronome.STEPS:
        f.log.clear()
        f.log_all = True
        f.tick()
        f.log_all = False
        hit = set()
        for a, s, v, pm in f.log:
            if CTL <= a < CTL + 152:
                hit.add("block")
            elif a == m0_click.TX_POINTER:
                hit.add("tx")
            elif a == md + metro_m4.OFF["follow"]:
                hit.add("follow")
            elif a == SITE["send"]:
                hit.add("send")
            elif a == SITE["post"]:
                hit.add("post")
            elif SITE["tap"] <= a < SITE["tap"] + 8 or SITE["fsp"] <= a < SITE["fsp"] + 8:
                hit.add("trampoline")
        order.append(hit)
        assert f.core()["step"] == metronome.STEPS.index(step) + 1
    assert order[0] == {"block"} and order[1] == {"tx"} and order[2] == {"follow"}
    assert order[3] == order[4] == set() and order[5] == {"send"} and order[6] >= {"post"}
    for name in ("tap", "fsp", "send", "post", "tx"):
        assert f.site(name) == f.ours(name), name
    assert f.get(mm + metro_mode.OFF["next"]) == E.LOOK_POST and f.get(mm + metro_mode.OFF["send_next"]) == \
        struct.unpack("<I", f.stock[SITE["send"]])[0]
    d = f.data()
    assert d["enabled"] == 1 and d["k"] == MK and f.metro()["follow"] == 1 and f.get(CTL) == 0
    st = f.status()
    assert st["magic"] == metronome.STATUS_MAGIC and st["mask"] == 0x7F and st["post"] == f.get(SITE["post"])
    assert st["tx"] == f.get(m0_click.TX_POINTER) and st["mm_data"] == mm


def stocked(f):
    return {"send": f.stock[SITE["send"]], "post": struct.pack("<I", E.LOOK_POST), "tx": f.stock[SITE["tx"]]}


def masked(f):
    """All memory but the module's own words: the module, the status block, the engine's control block."""
    out = {}
    for b, n in E.REGIONS:
        m = bytearray(f.read(b, n))
        for lo, ln in ((E.AT, len(f.code)), (E.STATUS, 0x1000), (CTL, 152), (E.SP - 0x8000, 0x8000),
                       (E.SCRATCH, 0x1000)):
            if b <= lo < b + n:
                m[lo - b:lo - b + ln] = bytes(ln)
        out[b] = bytes(m)
    return out


@need_image
def test_uninstall_restores_every_word():
    """On, the click started and stopped by Off: every run-time site back, the trampolines ours (inert), and all memory
    but the module's own words as a twin that got the same ticks with Metronome Off (and the first tick's stock redraw,
    MK's marker)."""
    f, twin = E.Floor(), E.Floor()
    f.on(MK)
    f.press(MK)                                                         # a tap: stock's, as the twin's
    click(f, 1)
    f.tick()
    assert f.get(CTL) == 1
    f.set("on", 0)
    f.tick()
    for name, want in stocked(f).items():
        assert f.site(name) == want, name
    assert f.site("tap") == f.ours("tap") and f.site("fsp") == f.ours("fsp")   # boot's, inert while Off
    assert f.get(CTL) == 0 and f.data()["enabled"] == 0 and f.metro()["follow"] == 0
    c = f.core()
    assert c["step"] == c["mask"] == c["on"] == 0 and c["linked"] == 0
    twin.set("switch", metronome.SWITCH_KS.index(MK))
    twin.tick(len(metronome.STEPS))
    twin.call(SITE["fsp"], E.FSP)
    twin.post(1, 0x20 + MK, 1), twin.post(1, 0x20 + MK, 2), twin.post(1, 0x20 + MK, 3)
    twin.tick(2)
    a, b = masked(f), masked(twin)
    for base in a:
        if a[base] != b[base]:
            diff = [hex(base + i) for i in range(len(a[base])) if a[base][i] != b[base][i]]
            raise AssertionError((hex(base), diff[:8]))
    f.tick(5)                                                           # and stays so
    for name, want in stocked(f).items():
        assert f.site(name) == want, name


@need_image
def test_inert_trampolines_while_off():
    """Off: fsPerformView's redraw and tapTempo_onTap through our trampolines write what stock writes."""
    runs = []
    for ours in (True, False):
        f = E.Floor(init=ours)
        f.call(SITE["fsp"], E.FSP)
        w1 = list(f.writes)
        f.put(0x40085008, 5_000_000)
        f.call(SITE["tap"])
        runs.append((w1, list(f.writes)))
    strip = lambda ws: [(a, s, v) for a, s, v in ws if not (E.AT <= a < E.AT + 0x4000)]   # noqa: E731
    assert strip(runs[0][0]) == strip(runs[1][0]) and strip(runs[0][1]) == strip(runs[1][1])


seed_strips = E.seed_strips


@need_image
def test_off_in_mode_restores_all():
    """Metronome Off with the mode open and the click running: the mode left as EXIT leaves it (strips 0..12 and rings
    0..10 as a twin's stock exit redraw), the click stopped, Destination back, every run-time site as before."""
    f, twin = E.Floor(), E.Floor()
    for g in (f, twin):
        g.mu.mem_write(E.FSP + 0x3C, b"\x01")
        seed_strips(g)
    f.set("click_to", 2)
    f.on(MK)
    f.press(MK, hold=True)
    f.press(10)                                                         # START
    f.tick()
    f.press(3), f.press(8)
    assert f.get(CTL) == 1 and f.dest() == 3 and f.data()["mode"] == 1
    f.set("on", 0)
    f.tick()
    twin.call(0x280B5B38, E.FSP, twin.read(E.FSP + 0x40, 1)[0])
    twin.call(SITE["fsp"], E.FSP)
    for k in range(13):
        a, b = f.read(E.STRIPS + 0x4A * k, 0x4A), twin.read(E.STRIPS + 0x4A * k, 0x4A)
        assert a[:2] + a[4:] == b[:2] + b[4:], k
    for k in range(11):
        assert f.read(E.RINGS + 0xC * k, 0xC) == twin.read(E.RINGS + 0xC * k, 0xC), k
    assert f.get(CTL) == 0 and f.dest() == 1 and f.value("dest_saved") == 0 and f.data()["mode"] == 0
    for name, want in stocked(f).items():
        assert f.site(name) == want, name


@need_image
def test_footswitch_change_in_mode_restores_all():
    """A Footswitch change with the mode open and the click running at XLR: the mode left as EXIT leaves it, the click
    stopped, Destination back; then installed again for the new switch."""
    f, twin = E.Floor(), E.Floor()
    for g in (f, twin):
        g.mu.mem_write(E.FSP + 0x3C, b"\x01")
        seed_strips(g)
    f.set("click_to", 2)
    f.on(MK)
    f.press(MK, hold=True)
    f.press(10)
    f.tick()
    assert f.get(CTL) == 1 and f.dest() == 3 and f.data()["mode"] == 1
    f.set("switch", metronome.SWITCH_KS.index(7))
    f.tick()
    twin.call(0x280B5B38, E.FSP, twin.read(E.FSP + 0x40, 1)[0])
    twin.call(SITE["fsp"], E.FSP)
    for k in range(13):
        a, b = f.read(E.STRIPS + 0x4A * k, 0x4A), twin.read(E.STRIPS + 0x4A * k, 0x4A)
        assert a[:2] + a[4:] == b[:2] + b[4:], k
    for k in range(11):
        assert f.read(E.RINGS + 0xC * k, 0xC) == twin.read(E.RINGS + 0xC * k, 0xC), k
    assert f.get(CTL) == 0 and f.dest() == 1 and f.value("dest_saved") == 0 and f.data()["mode"] == 0
    f.tick(len(metronome.STEPS))
    assert f.core()["k"] == 7 and f.data()["k"] == 7 and f.data()["enabled"] == 1 and f.get(CTL) == 0


@need_image
def test_off_with_the_tuner_muting_the_click():
    """In Tuner = Mute holds the click while the tuner is shown; Off then: the click stays stopped when the tuner
    closes, Destination back."""
    f = E.Floor()
    f.set("tuner", 1)
    running(f, click_to=2)
    f.put(E.TUNER_NODE, 1)
    f.tick()
    assert f.get(CTL) == 0 and f.metro()["muted"] == 1 and f.metro()["saved"] == 1 and f.dest() == 3
    f.set("on", 0)
    f.tick()
    f.put(E.TUNER_NODE, 0)
    f.tick(3)
    assert f.get(CTL) == 0 and f.metro()["saved"] == 0 and f.dest() == 1 and f.value("dest_saved") == 0


@need_image
def test_footswitch_change_reinstalls():
    f = E.Floor()
    f.on(MK)
    f.set("switch", metronome.SWITCH_KS.index(6))                      # FS7
    f.tick(len(metronome.STEPS) + 1)
    assert f.core()["k"] == 6 and f.data()["k"] == 6 and f.core()["step"] == len(metronome.STEPS)
    assert len(f.press(MK, hold=True)) == 3                             # the old switch: stock's again
    assert f.press(6, hold=True) == [] and f.data()["mode"] == 1        # the new one: ours
    for name in ("send", "post", "tx"):
        assert f.site(name) == f.ours(name)


def click(f, on):
    """The click on or off as START/STOP asks (mm_data's run)."""
    f.put(f.syms["mm_data"] + 12, on)


def running(f, click_to=2, sound=0):
    f.set("click_to", click_to)
    f.set("sound", sound)
    f.on(MK)
    click(f, 1)
    f.tick()
    return f


@need_image
def test_dest_switch_and_restore():
    f = E.Floor()
    f.set("click_to", 2)
    f.on(MK)
    f.log_all = True
    click(f, 1)
    assert f.get(CTL) == 0                                              # the tick starts it
    f.log.clear()
    f.tick()
    seq = [a for a, s, v, pm in f.log if a in (E.DEST_REC + 8, CTL + 16, CTL)]
    assert seq == [E.DEST_REC + 8, CTL + 16, CTL]                       # routing, restart, on
    assert f.dest() == 3 and f.value("dest_saved") == 1 | 3 << 2 and f.get(CTL) == 1
    f.log.clear()
    click(f, 0)
    f.tick()
    seq = [a for a, s, v, pm in f.log if a in (E.DEST_REC + 8, CTL)]
    assert seq == [CTL, E.DEST_REC + 8] or seq[0] == CTL                # stop: on = 0, then routing back
    assert f.dest() == 1 and f.value("dest_saved") == 0 and f.get(CTL) == 0


@need_image
@pytest.mark.parametrize("now, want", [(3, 1), (2, 2)])
def test_dest_restore_after_power_cut(now, want):
    f = E.Floor()
    f.set("dest_saved", 1 | 3 << 2)
    f.put(E.DEST_REC + 8, now)
    f.tick()
    assert f.dest() == want and f.value("dest_saved") == 0 and f.core()["restored"] == 1
    n = len(f.dest_sets)
    f.tick(3)
    assert len(f.dest_sets) == n


def restored_backup(f, orders=("word", "dest"), gap=0):
    """HX Edit restores a backup made while the click ran to XLR: USB In 1/2 Destination holds the click's output and
    dest_saved the original, Multi; gap: ticks between the two."""
    f.set("click_to", 2)
    for i, what in enumerate(orders):
        if i:
            f.tick(gap)
        if what == "word":
            f.set("dest_saved", 1 | 3 << 2)
        else:
            f.put(E.DEST_REC + 8, 3)


@need_image
@pytest.mark.parametrize("gap", [0, 1, 300])
@pytest.mark.parametrize("orders", [("word", "dest"), ("dest", "word")])
def test_backup_made_while_the_click_ran_restored(orders, gap):
    """The click stopped, or the metronome Off until the backup turns it on: Destination goes back to the original,
    also when the restore applies its values a second time."""
    for on_first in (True, False):
        f = E.Floor()
        if on_first:
            f.on(MK)
        f.tick(2)
        restored_backup(f, orders, gap)
        if not on_first:
            f.on(MK)
        f.tick(3)
        assert (f.dest(), f.value("dest_saved")) == (1, 0), on_first
        restored_backup(f, orders, gap)
        f.tick(2)
        assert (f.dest(), f.value("dest_saved")) == (1, 0), on_first
        click(f, 1)
        f.tick()
        assert (f.dest(), f.value("dest_saved")) == (3, 1 | 3 << 2)
        click(f, 0)
        f.tick()
        assert (f.dest(), f.value("dest_saved")) == (1, 0)


@need_image
@pytest.mark.parametrize("click_to", [0, 1, 2])
def test_backup_restored_while_the_click_runs(click_to):
    """Whatever the running click's own output is: it plays on to the backup's, and stopping it gives the original."""
    f = E.Floor()
    f.set("click_to", click_to)
    f.on(MK)
    click(f, 1)
    f.tick()
    restored_backup(f)
    f.tick(2)
    assert (f.dest(), f.value("dest_saved")) == (3, 1 | 3 << 2) and f.get(CTL) == 1
    click(f, 0)
    f.tick()
    assert (f.dest(), f.value("dest_saved")) == (1, 0)


@need_image
def test_foreign_dest_saved_without_its_destination_is_cleared():
    """dest_saved with a Destination that is not the click's output: nothing to put back, cleared after a while, and a
    Destination chosen after that stays."""
    f = E.Floor()
    f.on(MK)
    f.set("dest_saved", 1 | 3 << 2)
    f.tick(1100)
    assert (f.dest(), f.value("dest_saved")) == (1, 0)
    f.put(E.DEST_REC + 8, 3)
    f.tick(3)
    assert (f.dest(), f.value("dest_saved")) == (3, 0)


@need_image
def test_dest_restore_waits_for_app_started():
    f = E.Floor(app=False)
    f.set("dest_saved", 1 | 3 << 2)
    f.put(E.DEST_REC + 8, 3)
    f.tick(5)
    assert f.dest() == 3 and f.core()["app"] == 0 and f.read(E.STATUS, 4) != struct.pack("<I", metronome.STATUS_MAGIC)
    f.mu.mem_write(E.APP_STARTED, b"\x01")
    f.tick()
    assert f.dest() == 1


@need_image
def test_dest_follows_click_to_and_sound_changes():
    f = running(E.Floor(), click_to=2)
    assert f.dest() == 3
    f.set("click_to", 1)
    f.tick()
    assert f.dest() == 2 and f.value("dest_saved") == 1 | 2 << 2
    f.set("sound", 7)
    f.tick()
    assert f.dest() == 1 and f.value("dest_saved") == 0
    f.set("sound", 0)
    f.tick()
    assert f.dest() == 2 and f.value("dest_saved") == 1 | 2 << 2
    f.set("click_to", 0)
    f.tick()
    assert f.dest() == 1 and f.value("dest_saved") == 0


@need_image
def test_dest_original_kept_when_click_to_returns_to_it():
    f = E.Floor()
    f.put(E.DEST_REC + 8, 3)
    running(f, click_to=1)
    assert f.dest() == 2 and f.value("dest_saved") == 3 | 2 << 2
    f.set("click_to", 2)
    f.tick()
    assert f.dest() == 3 and f.value("dest_saved") == 0


@need_image
def test_dest_user_change_kept():
    f = running(E.Floor(), click_to=2)
    f.put(E.DEST_REC + 8, 2)                                            # the player changes it while the click runs
    click(f, 0)
    f.tick()
    assert f.dest() == 2 and f.value("dest_saved") == 0 and f.get(CTL) == 0


@need_image
@pytest.mark.parametrize("dest", [0, 4, 6])
def test_dest_original_out_of_range_not_switched(dest):
    f = E.Floor()
    f.put(E.DEST_REC + 8, dest)
    running(f, click_to=2)
    assert f.dest() == dest and f.value("dest_saved") == 0 and f.core()["dest_skip"] == 1 and f.get(CTL) == 1


@need_image
@pytest.mark.parametrize("tap", [0, 3])
def test_sound_off_keeps_destination(tap):
    f = E.Floor()
    f.set("tap_light", tap)
    running(f, click_to=2, sound=7)
    assert f.dest() == 1 and f.value("dest_saved") == 0 and f.get(CTL) == 1
    d = f.data()
    assert d["tap_beat"] == 1 and d["tap_acc_on"] == (1 if tap else 0)
    assert f.read(SLOTS, 104) == bytes(104)                             # Off: silent slots


def bank(f, names):
    f.mu.mem_write(BANK, struct.pack("<4I", 0x42444E53, len(names), 0, 0))
    for i, name in enumerate(names):
        f.mu.mem_write(BANK + 16 + 128 * i, name.encode().ljust(12, b"\0") + struct.pack("<I", 0) +
                       struct.pack("<26I", *[0x29831000 + 0x100 * i + j for j in range(26)]))


@need_image
def test_mode_edits_saved_via_setter():
    f = E.Floor()
    bank(f, metronome.SOUND_CHOICES)
    f.on(MK)
    f.press(MK, hold=True)
    calls = []
    f.mu.hook_add(E.UC_HOOK_CODE, lambda u, a, s, _: calls.append((u.reg_read(E.UC_ARM_REG_R1),
                                                                     u.reg_read(E.UC_ARM_REG_R3))),
                  begin=E.SETTER, end=E.SETTER)
    for a in E.SAVE_FLAGS:
        f.mu.mem_write(a, b"\0")
    f.press(3)                                                          # BEATS + (4 -> 5)
    f.press(8)                                                          # ACCENT off
    f.press(4)                                                          # LEVEL louder (3 -> 2)
    f.press(9)                                                          # SOUND next (Click -> Woodblock)
    assert calls == []                                                  # never from the event hook
    assert f.get(CTL + 12) == 2 and f.get(CTL + 8) == 0 and f.read(SLOTS, 4) == struct.pack("<I", 0x29831100)
    f.tick()
    assert calls == [(58, 1)]                                           # the four in one write of their pack word
    assert (f.value("beats"), f.value("accent"), f.value("level"), f.value("sound")) == (3, 0, 2, 1)
    assert all(f.read(a, 1) == b"\x01" for a in E.SAVE_FLAGS)
    n = len(calls)
    f.tick(3)
    assert len(calls) == n and f.get(CTL + 12) == 2 and f.data()["beats"] == 5   # applied, not undone


@need_image
def test_settings_applied_every_tick():
    f = E.Floor()
    bank(f, metronome.SOUND_CHOICES)
    f.on(MK)
    f.set("level", 5)
    f.set("beats", 10)
    f.set("sound", 2)
    f.set("tuner", 1)
    f.set("on", 2)                                                      # On, No Marker
    f.set("tap_light", 0)
    f.tick()
    d = f.data()
    assert f.get(CTL + 12) == 5 and f.get(CTL + 8) == 12 and d["beats"] == 12 and d["level"] == 5
    assert f.read(SLOTS, 4) == struct.pack("<I", 0x29831200) and d["sound"] == 2
    assert f.metro()["mute"] == 1 and d["marker"] == 0 and d["tap_beat"] == 0
    f.set("accent", 0)
    f.set("tap_light", 1 + list(metronome.TAP_COLOUR_TYPES).index("Blue"))
    f.tick()
    d = f.data()
    assert f.get(CTL + 8) == 0 and d["tap_beat"] == 1 and d["tap_acc_on"] == 1 and d["tap_accent"] != 0


@need_image
def test_out_of_range_values_are_defaults():
    f = E.Floor()
    bank(f, metronome.SOUND_CHOICES)
    for key, past in (("switch", 15), ("sound", 15), ("level", 7), ("beats", 15), ("tap_light", 15), ("click_to", 3),
                      ("hold_time", 7)):                                # the highest each field holds (the others' fields
        f.set(key, past)                                                # hold their range alone)
    f.set("on", 3)
    f.tick(10)
    assert f.core()["step"] == 0                                        # 3: Off
    f.set("on", 1)
    f.tick(len(metronome.STEPS))
    d, by = f.data(), {s.key.split(".")[1]: s for s in metronome.SETTINGS_ALL}
    assert f.core()["k"] == metronome.SWITCH_KS[by["switch"].default] == 10
    assert f.get(CTL + 12) == by["level"].default == 3                  # never louder than -6 dB (shift >= 0)
    assert d["beats"] == by["beats"].default + 2 and d["accent_on"] == by["accent"].default
    assert f.read(SLOTS, 4) == struct.pack("<I", 0x29831000) and f.metro()["mute"] == 0 and d["marker"] == 1
    assert d["hold_us"] == 600000                                       # Hold Time's default
    click(f, 1)
    f.tick()
    assert f.dest() == 1 and f.get(CTL) == 1                            # Click To Multi
    for v in range(6):
        f.set("level", v)
        f.tick()
        assert f.get(CTL + 12) == v
    f.set("level", 6)
    f.tick()
    assert f.get(CTL + 12) == 3


@need_image
def test_words_without_the_magic_are_defaults():
    """A pack word as a stock or older build's backup leaves it (58 = 1023, 59 = 0), or any other without the magic:
    every setting reads its default, so Metronome is Off; a mode edit then starts the word at the defaults again."""
    f = E.Floor()
    bank(f, metronome.SOUND_CHOICES)
    f.setting(58, 2, 1023)
    f.setting(59, 2, 0)
    f.tick(10)
    assert f.core()["step"] == 0 and f.core()["restored"] == 1 and not f.dest_sets
    assert (f.get(E.word_at(58)), f.get(E.word_at(59))) == (1023, 0)     # Off: nothing written
    f.setting(58, 2, S.PACK_WORD)
    f.on(MK)
    f.setting(59, 2, 0xDEADBEEF)
    f.tick()
    assert f.metro()["mute"] == 0 and f.data()["tap_acc_on"] == 1 and f.core()["on"] == 1
    f.setting(58, 2, 0xFFFFFFFF)                                        # (not the magic: bit 31 is set)
    f.tick()
    assert f.core()["on"] == 0, "Off again: its default"


@need_image
def test_saves_keep_the_words_other_fields():
    """The mode's edits and the saved Destination change only their own bits: the meter's, the filter's and Look A's
    fields in word 58, and the free bits of both words, stay as they were."""
    f = E.Floor()
    bank(f, metronome.SOUND_CHOICES)
    f.setting(58, 2, S.PACK_WORD | 0b101101)
    f.setting(59, 2, S.PACK_WORD | 0xFFFF << 11)
    f.set("click_to", 2)
    f.on(MK)
    f.press(MK, hold=True)
    f.press(3)
    f.press(8)
    click(f, 1)
    f.tick()
    assert f.value("beats") == 3 and f.value("accent") == 0 and f.value("dest_saved") == 1 | 3 << 2
    assert f.get(E.word_at(58)) & 0x3F == 0b101101 and f.get(E.word_at(59)) >> 11 == (S.PACK_WORD >> 11) | 0xFFFF
    assert f.value("on") == 1 and f.value("click_to") == 2


@need_image
@pytest.mark.parametrize("when", ["in the setter", "after it"])
def test_lost_write_is_written_again(when):
    """Another task's write of the same word from an older copy (a knob turn or the editor) that takes the saved
    Destination with it: written again, in the save itself or at the next tick, beside the other task's change; so
    stopping the click still puts Destination back."""
    f = E.Floor()
    f.set("click_to", 2)
    f.on(MK)
    f.press(MK, hold=True)
    stale, hits = f.get(E.word_at(59)) ^ 1 << 4, []                     # (the other task's change: In Tuner)

    def clobber(u, a, s, _):
        if not hits and u.reg_read(E.UC_ARM_REG_R1) == 59:
            hits.append(u.reg_read(E.UC_ARM_REG_LR) & ~1)
            u.hook_add(E.UC_HOOK_CODE, back, begin=hits[0], end=hits[0])

    def back(u, a, s, _):
        if len(hits) == 1:
            hits.append(a)
            f.setting(59, 2, stale)
    if when == "in the setter":
        f.mu.hook_add(E.UC_HOOK_CODE, clobber, begin=E.SETTER, end=E.SETTER)
    click(f, 1)
    f.tick()
    if when == "after it":
        f.setting(59, 2, stale)
        assert f.value("dest_saved") == 0
        f.tick()
    else:
        assert len(hits) == 2
    assert f.value("dest_saved") == 1 | 3 << 2 and f.value("tuner") == 1 and f.dest() == 3
    click(f, 0)
    f.tick()
    assert f.dest() == 1 and f.value("dest_saved") == 0


@need_image
def test_tx_pointer_rearm_and_foreign():
    f = E.Floor()
    f.on(MK)
    ours = f.get(m0_click.TX_POINTER)
    f.put(m0_click.TX_POINTER, m0_click.STOCK_TX)                       # the audio core restarted
    f.tick()
    assert f.get(m0_click.TX_POINTER) == ours and f.core()["rearm"] == 1
    f.put(m0_click.TX_POINTER, 0x20001235)                              # someone else's
    f.tick(3)
    assert f.get(m0_click.TX_POINTER) == 0x20001235 and f.core()["foreign"] == 1 and f.status()["foreign"] == 1
    f.set("on", 0)
    f.tick()
    assert f.get(m0_click.TX_POINTER) == 0x20001235


@need_image
def test_tx_pointer_waits_for_the_audio_core():
    f = E.Floor()
    f.put(m0_click.TX_POINTER, 0)
    f.set("on", 1)
    f.tick(5)
    assert f.core()["step"] == 1 and f.core()["waits"] == 4 and not f.core()["stalled"]
    f.put(m0_click.TX_POINTER, m0_click.STOCK_TX)
    f.tick(len(metronome.STEPS))
    assert f.core()["step"] == len(metronome.STEPS)


@need_image
@pytest.mark.parametrize("name", ["tx", "send", "post"])
def test_installed_site_not_stock_refuses(name):
    """A site that holds neither its expected word nor ours: left alone, counted, and the install stops there (until
    the next Off -> On)."""
    f = E.Floor()
    thunk = E.SCRATCH + 0x900                                           # (a post that goes on to Look A's)
    f.mu.mem_write(thunk, bytes.fromhex("dff800f0") + struct.pack("<I", E.LOOK_POST))
    foreign = {"tx": 0x20001235, "send": 0x10002001, "post": thunk | 1}[name]
    f.put(SITE[name], foreign)
    f.set("on", 1)
    f.tick(12)
    c = f.core()
    assert c["step"] == metronome.STEPS.index(name) and c["stalled"] == 1 and c["refused"] == 1
    assert c["foreign"] == (name == "tx")
    assert f.get(SITE[name]) == foreign and f.data()["enabled"] == 0
    for later in metronome.STEPS[metronome.STEPS.index(name) + 1:]:
        if later in ("send", "post"):
            assert f.site(later) == (f.stock[SITE[later]] if later == "send" else struct.pack("<I", E.LOOK_POST))
    f.set("on", 0)
    f.tick()
    assert f.get(SITE[name]) == foreign
    for other in ("tx", "send", "post"):
        if other != name:
            assert f.site(other) == stocked(f)[other], other
    f.put(SITE[name], struct.unpack("<I", stocked(f)[name])[0])
    f.on(MK)
    assert f.site(name) == f.ours(name)


def look_a_starts(f):
    """What Look A's boot does to the post: keeps the word it finds, then its own target in the literal."""
    f.put(LOOK_OLD, f.get(SITE["post"]))
    f.put(SITE["post"], E.LOOK_POST)


def chain(f):
    """The targets an event passes, from the post's literal to the image's own (at most eight: a loop shows)."""
    ours, image = f.syms["mm_filter"] | 1, struct.unpack("<I", f.stock[SITE["post"]])[0]
    out, at = [], f.get(SITE["post"])
    while len(out) < 8:
        out.append({ours: "ours", E.LOOK_POST: "look", image: "image"}[at])
        if at == image:
            return out
        at = f.data()["next"] if at == ours else f.get(LOOK_OLD)
    return out


@need_image
def test_works_before_look_a_starts():
    """Look A starts only once the home screen has been up for a while (a restart into Global Settings: not at all until
    Home). The metronome installs without it, its switch works, and Look A's start puts it behind mm_filter at the next
    tick; off again leaves Look A's own chain."""
    f = E.Floor(look_a=False)
    f.on(MK)
    c = f.core()
    assert c["step"] == len(metronome.STEPS) and c["waits"] == 0 and not c["stalled"]
    assert chain(f) == ["ours", "image"] and f.data()["enabled"] == 1
    f.hold(MK)
    assert f.data()["mode"] == 1
    look_a_starts(f)
    assert chain(f) == ["look", "ours", "image"]                        # until the next tick: every event still passes both
    f.tick()
    assert chain(f) == ["ours", "look", "image"] and f.data()["mode"] == 1 and f.data()["enabled"] == 1
    f.press(10)                                                         # START
    f.tick()
    assert f.get(CTL) == 1
    f.set("on", 0)
    f.tick()
    assert chain(f) == ["look", "image"] and f.get(CTL) == 0 and f.core()["linked"] == 0
    f.on(MK)
    assert chain(f) == ["ours", "look", "image"]


@need_image
def test_off_in_the_tick_look_a_starts():
    f = E.Floor(look_a=False)
    f.on(MK)
    look_a_starts(f)
    f.set("on", 0)
    f.tick()
    assert chain(f) == ["look", "image"] and f.core()["linked"] == 0


@need_image
@pytest.mark.parametrize("ours_first", [True, False], ids=["off-between", "on-between"])
def test_look_a_start_torn_by_a_tick(ours_first):
    """A tick between Look A's two writes (the word kept, then the literal) that takes mm_filter out or puts it in: no
    event goes round twice, and the next install puts both in order."""
    f = E.Floor(look_a=False)
    if ours_first:
        f.on(MK)
    f.put(LOOK_OLD, f.get(SITE["post"]))
    if ours_first:
        f.set("on", 0)
        f.tick()
    else:
        f.on(MK)
    f.put(SITE["post"], E.LOOK_POST)
    assert chain(f) == (["look", "ours", "image"] if ours_first else ["look", "image"])
    f.on(MK)
    f.tick()
    assert chain(f) == ["ours", "look", "image"] and f.data()["enabled"] == 1


@need_image
def test_chained_behind_us_stays_linked():
    f = E.Floor()
    f.on(MK)
    thunk = E.SCRATCH + 0x900                                           # someone chained behind mm_filter
    f.mu.mem_write(thunk, bytes.fromhex("dff800f0") + struct.pack("<I", f.syms["mm_filter"] | 1))
    f.put(SITE["post"], thunk | 1)
    f.set("on", 0)
    f.tick()
    c = f.core()
    assert f.get(SITE["post"]) == thunk | 1 and c["chained"] == 1 and c["linked"] == 1 and f.data()["enabled"] == 0
    f.set("on", 1)
    f.tick(len(metronome.STEPS))
    assert f.get(SITE["post"]) == thunk | 1 and f.data()["enabled"] == 1 and f.data()["next"] == E.LOOK_POST


@need_image
def test_click_stopped_at_power_on():
    f = E.Floor()
    f.put(CTL, 1)                                                       # whatever the audio core RAM held
    f.on(MK)
    assert f.get(CTL) == 0 and f.data()["run"] == 0


@need_image
def test_handoff_words_have_one_writer():
    """The mode (the event side) and the tick hand over through words each side alone writes: mm_data's edits and
    bpm_add from events only; bpm_done and mc_data's edits from the tick only. The edits are saved, the BPM steps set."""
    f = E.Floor()
    f.tempo = 120.0
    f.on(MK)
    f.press(MK, hold=True)                                              # metronome mode
    f.tick()
    mm, mc = f.syms["mm_data"], f.syms["mc_data"]
    ev = {mm + metro_mode.OFF["edits"], mm + metro_mode.OFF["bpm_add"]}
    tk = {mm + metro_mode.OFF["bpm_done"], mc + metronome.CORE_OFF["edits"]}
    for k in (3, 8, 4, 1, 7, 0):                                       # BEATS +, ACCENT, LEVEL, +1, +10, -1
        f.log.clear()
        f.log_all = True
        f.press(k)
        f.log_all = False
        assert not {a for a, *_ in f.log} & tk, k
        f.log.clear()
        f.log_all = True
        f.tick()
        f.log_all = False
        assert not {a for a, *_ in f.log} & ev, k
    d = f.data()
    assert d["edits"] == 3 and f.core()["edits"] == 3 and d["bpm_add"] == d["bpm_done"] == 10
    assert (f.value("beats"), f.value("accent"), f.value("level")) == (d["beats"] - 2, d["accent_on"], d["level"])


@need_image
def test_rearm_rewrites_the_control_block():
    """An audio-core restart puts stock's tx pointer back and may clear its RAM: the tick writes the control block
    again (on, level, accent, the slots) before it arms the pointer, and the follower writes the period again."""
    f = E.Floor()
    f.tempo = 120.0
    running(f)
    f.tick(3)
    words = lambda: (f.read(CTL, 16), f.read(CTL + 48, 104))            # on, period, accent, level; the slots
    want = words()
    assert struct.unpack_from("<I", want[0])[0] == 1 and struct.unpack_from("<I", want[0], 4)[0]
    f.mu.mem_write(CTL, bytes(152))                                     # the audio core's RAM cleared
    f.put(m0_click.TX_POINTER, m0_click.STOCK_TX)
    f.log.clear()
    f.log_all = True
    f.tick()
    f.log_all = False
    assert words() == want and f.site("tx") == f.ours("tx") and f.core()["rearm"] == 1
    arm = next(i for i, (a, *_) in enumerate(f.log) if a == m0_click.TX_POINTER)
    assert all(i < arm for i, (a, *_) in enumerate(f.log) if CTL + 48 <= a < CTL + 152 or a in (CTL, CTL + 8, CTL + 12))
