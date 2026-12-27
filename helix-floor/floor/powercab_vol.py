"""Powercab master volume from the Floor (NAM_PC_VOLUME=1): linked Powercab cabs follow a chosen source over L6 Link.

Global Settings > Unbound gets a "Powercab" page (SETTINGS, settings.py): "Powercab 1 / Vol Source" and "Powercab 2 /
Vol Source" (Off, EXP 1, EXP 2, EXP 3; default Off), one per L6 Link chain position, and "Powercab / Max Volume" (10 %
.. 100 %, default 100 %), one for all cabs. The Floor is in charge: a cab on a source always plays the source's level,
the source's position scaled so its full travel spans 0 .. Max Volume; a turn of the cab's own master volume knob
snaps back to it once the knob has rested (set the cab Off to use its knob).

The build (stage_main) places the module right behind the settings module, in that module's room in the tables' hole
(the captures store's builds and NAM Full's); a build without the hole has it in the seg0 cave, or after segment 1 when
the cave is full. It writes the settings' fields into the module (build: each one's pack word and bit, from
settings.REGISTRY) and points the literal the boot hands the link
driver as its app callback (CB_LITERAL, stock STOCK_CB) at pv_cb (site_patches / apply, which checks STOCK first). The
web builder and build_floor2.py --mix have NAM_PC_VOLUME=1 in every mix (NAM_PC_VOLUME=0 with --mix leaves it out, to
compare with).

m4/powercab_vol.s (position independent; its data lives inside it) wraps the L6 Link app callback (slot CB_SLOT, stock
STOCK_CB): the stock callback always runs first. On a unit message (event 1) the wrapper reads the current rx message
(RX, its length a halfword at RX_HDR + 8) and, when it is a Powercab's master volume report (class 01 index 09, exactly
16 bytes), records the cab's volume; when the cab is listed by a topology event, its Vol Source is not Off and the
source has a level, the report (re)starts the cab's quiet time. The cab's answer goes out once it has sent no report
for QUIET_TICKS scan ticks (a data byte the build writes, pv_quiet; the scan task posts its tick every pass and then
sleeps 10 ms, so 20 ticks are about 0.2 s): the source's level at that tick, unless the cab is at it (after the vmax
cap). So a knob turned back and forth gets one write when it rests, not one per report (a burst of writes to a cab
can drop it off the link). A report never goes to another cab. (A cab reports when its knob turns and, at every link
change, as a pair: 0, then its knob; it never echoes a remote write.) A source's level is the scaled value of its
last move that passed the gates. A source has no level until its first move that passes the gates, so nothing is
sent after power-on until then; pv_fini (the feature off) forgets every level and pending answer. Sends go through
the link's sender SEND with the store mutex MUTEX held (LOCK / UNLOCK). Volumes are k/255, k 0..255.

On a topology event (0) the wrapper registers two input listeners the first time (ADD_LISTENER; pv_fini removes them
with REMOVE_LISTENER), with no lock held; then cabs no longer present forget their volume and pending answer, newly
present cabs are marked as joined, and each cab that joined gets its source's level at once if it has one (the
others are left alone). A move of a source no cab uses forgets that source's value. EXP pedal 0..2 (class 6) are
sources 1..3; the other listener takes the scan pass's tick (class 3), which drives the held values and the answers.
A source moves only on posts from the input scan task (SCAN_ENTRY, found through CUR_TASK / TASKS) with the app ready
(READY), its jack plugged (EXP 2 / 3), a calibrated travel of at least its cal_span (PEDALS) and a learned range that
has stopped growing (min and max raw as at the pedal's previous event, pv_snap): nothing is sent while a first sweep
after power-on or re-plug is still widening it. The pedal must also be picked up in that range (pv_base): after
power-on, a re-plug or a clearly wider range (more than 1/16) it moves its source only once its value is no louder than
the level the source has, or than LOW_K (the quiet end) when that is louder or there is no level. So a pedal pushed only
part-way, whose range is not yet its whole travel, cannot jump the cabs up to nearly Max Volume by a small move (until
its first full sweep, half way can still be Max Volume: the Floor cannot know the ends before). Its level then goes to
every present Powercab with that source. EXP 2 / 3 values (the jacks) are held until they have been steady (k within 1)
for HOLD_TICKS ticks (data bytes the build writes, pv_holdn, one per pedal) and the tests still pass, so a value posted
while a plug is being pulled is dropped; EXP 1 (the onboard treadle) sends its latest value at most every EXP1_TICKS
ticks while it moves.

Assembled with zig's clang like the other M4 modules: `python powercab_vol.py --assemble` writes m4/powercab_vol.bin
and m4/powercab_vol.json; `--check` verifies both. Every pv_ label in the source is exported (SYMBOLS, in the map) or
internal (INTERNAL); assembling fails on any other.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

import settings

HERE = os.path.dirname(os.path.abspath(__file__))
ENABLED = os.environ.get("NAM_PC_VOLUME") == "1"
SRC = os.path.join(HERE, "m4", "powercab_vol.s")
BIN = os.path.join(HERE, "m4", "powercab_vol.bin")
SYMS = os.path.join(HERE, "m4", "powercab_vol.json")

CB_SLOT = 0x28082680                    # the L6 Link app callback (driver state + 0x140)
STOCK_CB = 0x280C59A1                   # the stock app callback (Thumb)
SEND = 0x1000777C                       # the link's sender (bytes, length)
LOCK, UNLOCK = 0x281567E0, 0x281569F8   # mutex lock / unlock veneers (r0 = &mutex)
MUTEX = 0x284E8098                      # the main store's mutex (recursive)
DRV = 0x28082540                        # the link driver state: unit records 4 x 0x18 from +0x18, count at +0x78
RX_HDR, RX = 0x28082604, 0x280825C4     # the rx header (length halfword at +8) and the current rx message
ADD_LISTENER = 0x2808C1A4               # ui_addListener(record), Thumb
REMOVE_LISTENER = 0x2808C248            # its removal (record), Thumb
READY = 0x281802BC                      # the app-ready byte (non-zero once the app is up)
PEDALS = 0x28175A14                     # EXP calibration records, 0x14 each: +0 min raw, +4 max raw, +0x12 connected
CUR_TASK, TASKS = 0x10086274, 0x10086280   # the running task's index; task records 0x30 each, entry at +0x20
SCAN_ENTRY = 0x2808B8C1                 # the input scan task's entry (Thumb)
POSITIONS = 4                           # chain positions 1..4
CAL_SPAN = 350                          # raw EXP travel (max - min) before an EXP source counts (each pedal's default)
HOLD_TICKS = 3                          # scan ticks an EXP 2 / 3 value must be steady (build writes both into pv_holdn;
EXP1_TICKS = 5                          # m4/powercab_vol.s assembles the same defaults); EXP 1: one send per this many ticks
LOW_K = 20                              # the quiet end: the loudest k that picks a pedal up when its source has no level
                                        # (pv_low, m4/powercab_vol.s; 8 % of a cab's full volume)
QUIET_TICKS = 20                        # scan ticks (10 ms sleep each, plus the pass) a cab must be quiet before its
                                        # answer goes out (build writes it into pv_quiet; the .s default is the same)
SYMBOLS = ("pv_cb", "pv_send", "pv_exp", "pv_tick", "pv_init", "pv_fini", "pv_ids", "pv_cfg", "pv_over",
           "pv_vmax", "pv_cal", "pv_known", "pv_grp", "pv_kset", "pv_gset", "pv_pres", "pv_hset", "pv_hold", "pv_holdn",
           "pv_snap", "pv_sset", "pv_base", "pv_low", "pv_maxid", "pv_cnt", "pv_reg", "pv_lexp", "pv_ltick", "pv_due", "pv_aset", "pv_now",
           "pv_quiet")
INTERNAL = ("pv_report", "pv_topo", "pv_move", "pv_pedal", "pv_learn", "pv_gated", "pv_scan", "pv_used",
            "pv_forget", "pv_know", "pv_cab", "pv_src", "pv_round", "pv_scale", "pv_max", "pv_level", "pv_msg",
            "pv_answer", "pv_unit", "pv_lock", "pv_unlock", "pv_field")

# Global Settings > Unbound > Powercab: a cab's source by chain position (the choice index is the source code the module
# reads: 0 Off, 1..3 EXP 1..3; anything else is Off)
SOURCES = ("Off", "EXP 1", "EXP 2", "EXP 3")
SETTINGS = (settings.Setting("powercab_vol.cab1", ("Powercab 1", "Vol Source"), SOURCES, default=0),
            settings.Setting("powercab_vol.cab2", ("Powercab 2", "Vol Source"), SOURCES, default=0),
            settings.Setting("powercab_vol.max", ("Powercab", "Max Volume"),  # choice index i = (i + 1) x 10 %
                             tuple(f"{10 * (i + 1)}%" for i in range(10)), default=9))
SETTINGS_TITLE = "Powercab"
CAB_KEYS = tuple(s.key for s in SETTINGS[:2])       # chain positions 1, 2 (3 and 4 have no setting: Off)
MAX_KEY = SETTINGS[2].key
SRC_WIDTH, MAX_WIDTH = 2, 4             # the fields' widths m4/powercab_vol.s decodes (SRC_MASK, MAX_MASK)

CB_LITERAL = 0x280C61F0                 # the app callback the boot's link init hands the driver (ldr r0 at 0x280c61e8)
# Every firmware address the image patch and m4/powercab_vol.s rely on, with its stock first bytes (firmware 3.80.0)
STOCK = (
    (0x280C61E8, "0148", "the link init's ldr r0 of the app callback (literal 0x280c61f0)"),
    (CB_LITERAL, "a1590c28", "the literal: the stock app callback 0x280c59a1"),
    (STOCK_CB & ~1, "2de9f04f047889b0", "the stock app callback (push.w {r4-r11, lr}; ldrb r4, [r0]; sub sp, #0x24)"),
    (SEND, "30b5ca1c32f00302", "the link's sender (push {r4, r5, lr}; adds r2, r1, #3; bics r2, r2, #3)"),
    (LOCK, "5ff800f049910810", "the mutex lock veneer (ldr.w pc, [pc, #-0]; .word 0x10089149)"),
    (UNLOCK, "5ff800f069910810", "the mutex unlock veneer (ldr.w pc, [pc, #-0]; .word 0x10089169)"),
    (ADD_LISTENER, "10b504460b490822", "ui_addListener (push {r4, lr}; mov r4, r0; ldr r1, [pc, #0x2c])"),
    (REMOVE_LISTENER, "38b5064d04462846", "the listener removal (push {r3, r4, r5, lr}; ldr r5, [pc, #0x18])"),
    (SCAN_ENTRY & ~1, "cb4b1b78002b00f0", "the input scan task's entry (ldr r3, [pc, #0x32c]; ldrb r3, [r3])"),
)


def _assemble():
    """Assemble SRC in temporary files: (the ELF object, the .text bytes)."""
    with tempfile.TemporaryDirectory() as d:
        source, obj, binary = (os.path.join(d, n) for n in ("m.s", "m.o", "m.bin"))
        with open(SRC, "rb") as f, open(source, "wb") as g:
            g.write(f.read())
        zig = [sys.executable, "-m", "ziglang"]
        import zig_env
        env = zig_env.zig_env(os.path.join(d, "local-cache"))
        subprocess.run(zig + ["cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m4", "-c", source, "-o", obj],
                       check=True, timeout=300, env=env)
        subprocess.run(zig + ["objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True, timeout=300, env=env)
        with open(obj, "rb") as f:
            b = f.read()
        with open(binary, "rb") as f:
            code = f.read()
    return b, code


def _symbols(b):
    """Every symbol in an ELF object: name -> value."""
    shoff, = struct.unpack_from("<I", b, 0x20)
    ent, num, _ = struct.unpack_from("<HHH", b, 0x2e)
    secs = [struct.unpack_from("<10I", b, shoff + i * ent) for i in range(num)]
    syms = {}
    for s in secs:
        if s[1] == 2:                                   # SHT_SYMTAB
            st = secs[s[6]]
            for i in range(s[5] // 16):
                nm, val, *_ = struct.unpack_from("<IIIBBH", b, s[4] + 16 * i)
                syms[b[st[4] + nm:].split(b"\0")[0].decode()] = val
    return syms


def labels():
    """Every pv_ label in the assembled source. The labels stay local (.global would leave the branches to them as
    relocations in the object), so the exported ones are listed in SYMBOLS and the rest in INTERNAL."""
    return {n for n in _symbols(_assemble()[0]) if n.startswith("pv_")}


def assemble(*, check=False, update_symbols=False):
    """Assemble in temporary files; validate the symbol layout before publishing (as unbound_info.assemble)."""
    b, code = _assemble()
    found = _symbols(b)
    stray = {n for n in found if n.startswith("pv_")} ^ (set(SYMBOLS) | set(INTERNAL))
    if stray:
        raise ValueError(f"pv_ labels in neither SYMBOLS nor INTERNAL, or listed but not in the source: "
                         f"{sorted(stray)}")
    syms = {n: found[n] for n in sorted(SYMBOLS)}
    expected = json.load(open(SYMS)) if os.path.isfile(SYMS) else None
    if syms != expected and (check or (expected is not None and not update_symbols)):
        raise ValueError("Assembled powercab_vol symbols differ from the committed map; review before "
                         "--update-symbols.")
    if check:
        with open(BIN, "rb") as f:
            if f.read() != code:
                raise ValueError("Assembled powercab_vol bytes differ from the committed binary.")
    else:
        with open(BIN, "wb") as f:
            f.write(code)
        if syms != expected:
            with open(SYMS, "w") as f:
                json.dump(syms, f, indent=1)
    return code, syms


def load():
    return open(BIN, "rb").read(), json.load(open(SYMS))


def field(key, width):
    """A setting's field as the module reads it (pv_ids, pv_maxid): its pack word's ID | its lsb << 8. The module holds
    the rest as constants: the width, and the default (stored XOR default: 0 for a source, MAX_STEPS - 1 for Max
    Volume), so a declaration they no longer match fails here."""
    s, p = next(s for s in SETTINGS if s.key == key), settings.registry(key)
    want = 0 if width == SRC_WIDTH else 9
    assert p.width == width and s.min == 0 and s.default == want and (s.max == 9 or s.max == (1 << width) - 1), key
    return p.word | p.lsb << 8


def build(cabs=CAB_KEYS, cal_span=CAL_SPAN, hold_ticks=None, max_key=MAX_KEY, quiet_ticks=None, exp1_ticks=None):
    """The module's bytes with its settings written: cabs the Vol Source setting's key per chain position from 1 (None =
    no setting: that position is Off), cal_span the EXP calibration span (one for all three pedals, or one per pedal
    EXP 1..3), hold_ticks the scan ticks an EXP 2 / 3 value is held (default HOLD_TICKS), max_key the Max
    Volume setting's key (None = no setting: 100 %), quiet_ticks the scan ticks a cab must be quiet before its answer (default
    QUIET_TICKS, 1..127), exp1_ticks the scan ticks between two sends of a moving EXP 1 (default EXP1_TICKS). Returns
    (code, syms)."""
    code, syms = load()
    cabs = tuple(cabs)
    hold_ticks = HOLD_TICKS if hold_ticks is None else hold_ticks
    quiet_ticks = QUIET_TICKS if quiet_ticks is None else quiet_ticks
    exp1_ticks = EXP1_TICKS if exp1_ticks is None else exp1_ticks
    assert 1 <= len(cabs) <= POSITIONS, cabs
    ids = tuple(field(k, SRC_WIDTH) if k else 0 for k in cabs)
    spans = tuple(cal_span) if isinstance(cal_span, (tuple, list)) else (cal_span,) * 3
    assert len(spans) == 3 and all(isinstance(s, int) and 0 < s < 0x10000 for s in spans), cal_span
    assert 1 <= hold_ticks <= 255, hold_ticks
    assert 1 <= exp1_ticks <= 255, exp1_ticks
    assert 1 <= quiet_ticks <= 127, quiet_ticks
    c = bytearray(code)
    struct.pack_into("<%dH" % POSITIONS, c, syms["pv_ids"], *(ids + (0,) * (POSITIONS - len(ids))))
    struct.pack_into("<3H", c, syms["pv_cal"], *spans)
    c[syms["pv_holdn"]:syms["pv_holdn"] + 3] = bytes((exp1_ticks, hold_ticks, hold_ticks))
    c[syms["pv_quiet"]] = quiet_ticks
    struct.pack_into("<H", c, syms["pv_maxid"], field(max_key, MAX_WIDTH) if max_key else 0)
    return bytes(c), syms


def site_patches(base, syms):
    """{address: bytes}: the link driver's app callback literal -> pv_cb, with the module at `base` (word aligned)."""
    assert base % 4 == 0, hex(base)
    return {CB_LITERAL: struct.pack("<I", (base + syms["pv_cb"]) | 1)}


def apply(im, base, syms):
    """Check the stock bytes, then write the patch into an Image (stage_main.Image); the module itself is already at
    base. Returns a log line."""
    for va, want, what in STOCK:
        assert im.rd(va, len(want) // 2).hex() == want, f"Powercab volume: {va:#x} ({what}) is not stock"
    for va, b in site_patches(base, syms).items():
        im.wr(va, b)
    return (f"Powercab volume: {len(load()[0])} B at {base:#x} (counters {base + syms['pv_cnt']:#x}); app callback "
            f"literal {CB_LITERAL:#x} -> {(base + syms['pv_cb']) | 1:#x} (then the stock {STOCK_CB:#x}); "
            f"Vol Source vids {[hex(settings.vid(k)) for k in CAB_KEYS]}, Max Volume vid {settings.vid(MAX_KEY):#x} on "
            f"Global Settings > Unbound > {SETTINGS_TITLE}")


if __name__ == "__main__":
    if "--assemble" in sys.argv or "--check" in sys.argv:
        code, syms = assemble(check="--check" in sys.argv, update_symbols="--update-symbols" in sys.argv)
        print(f"{len(code)} bytes; {syms}")
    else:
        sys.exit(__doc__)
