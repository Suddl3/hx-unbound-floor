"""Test helper (not a test): the metronome module in the emulator (cortex-m4) on a firmware image (METRO_IMAGE_HXF:
a Look A + NAM Full build without the metronome, MNLFI with METRONOME=0; test_metro_boot gives any flag-on image)
after its own reset code, the module (metronome.build with the image's own bytes at the patch sites) mapped in the
tables' hole or where the image carries it, and (look_a, an image with Look A) Look A's run-time write to the event
post's literal made as its boot makes it. Used by test_metro_core.py, test_metro_mode.py
and test_metro_m4.py.

Replaced stock routines (each needs the running core or hardware): the core tempo reader (when `tempo` is set), the
expression pedal's ADC read, the send veneer's stock target (recorded), the setter's core notification 0x2813b360 (a
return: the setter still stores the value and marks the settings for saving), and USB In 1/2 Destination's change
(159: stored in its record at once; on the unit the core applies it, not run here)."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE,  # noqa: E402
                     UC_HOOK_MEM_READ)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,  # noqa: E402
                               UC_ARM_REG_R5,
                               UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
                               UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK)
from upstream import TOOLS  # noqa: E402

sys.path.insert(0, TOOLS)
import patch_amp as pa  # noqa: E402
import look_panel as lp  # noqa: E402
import m0_click  # noqa: E402
import metro_m4  # noqa: E402
import metro_mode  # noqa: E402
import metronome  # noqa: E402
import settings as S  # noqa: E402

STOCK = os.environ.get("HX_FLOOR_HXF")
MNLFI = os.environ.get("METRO_IMAGE_HXF")
MNLFI = MNLFI if MNLFI and os.path.exists(MNLFI) else None
AT = 0x10018000                                 # where the builds place it in the tables' hole (zeros in MNLFI without it)
CTL = m0_click.FREE[0]
RET, SP = 0x29B00000, 0x29E00000
SCRATCH = 0x29A00000                            # events, listener nodes, the recording handler
EV, HANDLER = SCRATCH, SCRATCH + 0x100
UI_ADD, POST = 0x2808C1E4, 0x2808B668
LISTS = 0x2808C244                              # ui_addListenerNamed's literal: the listener lists (8 B a class)
CUR_OVERLAY, FSP_NODE, TUNER_NODE = 0x28185238, 0x281855B8, 0x28175340
STRIPS, RINGS = 0x28174A38, 0x281751C0
FSP = 0x281854A0
LOOK_POST = (lp.VA + lp.POST_AT) | 1             # Look A's run-time target of the event post's literal
CORE_TEMPO = 0x2813AEFC
ADC_READ = 0x10006644                           # the expression pedal's ADC read (waits on the hardware)
NOTIFY = 0x2813B360                             # the setter's notification of the core
SETTER = 0x28150914
TIMER = 0x40085008                              # the microsecond counter 0x28156d10 reads (TIMER1's)
APP_STARTED = 0x28185321
DEST_REC = 0x284E6888                           # USB In 1/2 Destination's record: tag at +4, value at +8
SAVE_FLAGS = (0x284E80A5, 0x284E80AA)           # the store's "changed, to be saved" bytes (the setter sets both)
STATUS = metronome.STATUS
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
         UC_ARM_REG_R11)
REGIONS = ((0x0, 0x1000), (0x10000000, 0x100000), (0x20000000, 0x10000), (0x28000000, 0x2000000),
           (0x40000000, 0x100000), (0xE000E000, 0x1000))
PLACE = {s.key.split(".")[1]: S.registry(s.key) for s in metronome.SETTINGS_ALL}        # each setting's field (settings.py)
DEFAULT = {s.key.split(".")[1]: s.default for s in metronome.SETTINGS_ALL}


def word_at(word):
    """The address of a pack word's value in the main store."""
    return S.RECORDS + S.RECORD * word + S.VALUE


_BASE, _SEGS = {}, {}


def segments(path):
    if path not in _SEGS:
        data, _ = pa.load_l6ia_from_any(path)
        e0 = pa.get_entry_swapped(data, 0)
        off, out = 0x34, []
        for _ in range(struct.unpack_from("<5I", e0, 0)[4]):
            size, dst, nxt = struct.unpack_from("<3I", e0, off)
            out.append((dst, bytes(e0[off + 12:off + 12 + size])))
            off = nxt
        _SEGS[path] = out
    return _SEGS[path]


def image_stock(path):
    """{site: the image's bytes there}; the tx pointer (in no segment) as the audio core's start-up writes it."""
    out = {}
    for a, n, name, *_ in metronome.SITES:
        if name == "tx":
            out[a] = struct.pack("<I", m0_click.STOCK_TX)
            continue
        for d, s in segments(path):
            if d <= a < d + len(s):
                out[a] = s[a - d:a - d + n]
    return out


_MODULE = {}


def module(path):
    """metronome.build at AT with the image's bytes. The module's compile (the same for every image) is made once for
    all test workers (a file in TEMP keyed by the sources; the others wait for it)."""
    if path not in _MODULE:
        if AT not in metronome._CACHE:
            import hashlib
            import pickle
            import tempfile
            import time
            h = hashlib.sha256(str(AT).encode())
            for name in ("metronome.py", "metro_settings.py", "metro_m4.py", "metro_mode.py", "m0_click.py", "settings.py", "metro_bank.py",
                         "m4/metro_m4.s", "m4/metro_mode.c", "m4/metro_preset.c", "m4/metro_core.c", "m4/m0_click.s"):
                h.update(open(os.path.join(HERE, name), "rb").read())
            cache = os.path.join(tempfile.gettempdir(), f"metro_module_{h.hexdigest()[:16]}.pkl")
            lock = cache + ".lock"
            t0 = time.time()
            while not os.path.exists(cache):
                assert time.time() - t0 < 900, f"no module after 15 min ({lock} held?)"
                try:
                    fd = os.open(lock, os.O_CREAT | os.O_EXCL)
                except FileExistsError:
                    try:
                        if time.time() - os.path.getmtime(lock) > 600:
                            os.remove(lock)
                    except OSError:
                        pass
                    time.sleep(1)
                    continue
                try:
                    built = metronome._compile(AT)
                    with open(cache + ".tmp", "wb") as out:
                        pickle.dump(built, out)
                    os.replace(cache + ".tmp", cache)
                finally:
                    os.close(fd)
                    os.remove(lock)
            metronome._CACHE[AT] = pickle.load(open(cache, "rb"))
        _MODULE[path] = metronome.build(AT, image_stock(path))
    return _MODULE[path]


def base(path):
    """The memory after the image's reset code (Look A's SDRAM parts copied), once per image."""
    if path not in _BASE:
        mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in REGIONS:
            mu.mem_map(b, s)
        for d, s in segments(path):
            mu.mem_write(d, s)
        mu.reg_write(UC_ARM_REG_SP, 0x100011E0)
        mu.emu_start(0x100000E4 | 1, 0x10000128, count=60_000_000)
        assert mu.reg_read(UC_ARM_REG_PC) == 0x10000128
        _BASE[path] = {b: bytes(mu.mem_read(b, s)) for b, s in REGIONS}
    return _BASE[path]


class Floor:
    """The image with the module in place (not yet initialised: init() is the boot stub's call)."""

    def __init__(self, path=None, look_a=True, init=True, app=True, placed=None, target=None):
        """placed: the address of the module the image itself carries (a METRONOME=1 build); else the module is put
        at AT. target: the post target that module was built for (a build without Look A: the image's own word; then
        look_a=False, as nothing changes the post literal at run time)."""
        path = path or MNLFI
        self.stock = image_stock(path)
        self.at = AT if placed is None else placed
        self.code, self.syms = module(path) if placed is None else (metronome.build(placed, self.stock) if target is None else metronome.build(placed, self.stock, target))
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for b, s in REGIONS:
            mu.mem_map(b, s)
            mu.mem_write(b, base(path)[b])
        if placed is None:
            assert self.read(AT, len(self.code)) == bytes(len(self.code)), "the tables' hole is not free here"
            mu.mem_write(AT, self.code)
            for a, want, new in metronome.preset_hooks(self.syms):
                assert self.read(a, 8) == want, hex(a)
                mu.mem_write(a, new)
        else:
            assert self.read(placed, len(self.code)) == self.code, "the image's module is not build(at, its bytes)"
        if look_a:                                             # look_boot.c: the old target, then the literal
            self.put(lp.VA + lp.OLD_POST_AT, self.get(metro_mode.POST_LIT))
            self.put(metro_mode.POST_LIT, LOOK_POST)
        lists = self.get(LISTS)
        for c in range(7):                                     # the boot's empty lists: a sentinel at itself
            if self.get(lists + 8 * c) == 0:
                self.put(lists + 8 * c, lists + 8 * c)
                self.put(lists + 8 * c + 4, lists + 8 * c)
        self.lists = lists
        self.setting(14, 1, 1)
        self.setting(15, 3, 120.0)
        self.setting(16, 3, 120.0)
        self.put(FSP_NODE, 0x28175400)                         # the perf view is the current overlay
        self.put(CUR_OVERLAY, 0x28175400)
        self.put(TUNER_NODE, 0)
        self.put(m0_click.TX_POINTER, m0_click.STOCK_TX)       # the audio core's start-up value
        self.mu.mem_write(DEST_REC + 4, b"\x01")
        self.put(DEST_REC + 8, 1)                              # USB In 1/2 Destination: Multi
        self.mu.mem_write(APP_STARTED, b"\x01" if app else b"\x00")
        for word in S.PACK_WORDS:                              # the settings at their defaults (Metronome Off)
            self.setting(word, 2, S.PACK_WORD)
        self.got = []                                          # (class, code, value) the listeners saw
        self.ctl_writes = []
        self.writes = []                                       # (addr, size, value, primask) outside the stack
        self.log = []                                          # every write, with PRIMASK (log_all)
        self.log_all = False
        self.tempo = None                                      # BPM the core tempo reader gives (None: stock's)
        self.dest_sets = []
        self.now = 0x10000000                                  # stock's microsecond clock (the tests move it)
        mu.mem_write(HANDLER, b"\x70\x47")                     # bx lr
        mu.hook_add(UC_HOOK_CODE, self._heard, begin=HANDLER, end=HANDLER)
        mu.hook_add(UC_HOOK_CODE, self._tempo, begin=CORE_TEMPO, end=CORE_TEMPO)
        # Unicorn 2.1.4 drops an instruction after a conditional (IT) block when a write hook fires on a store inside the
        # block: a test that goes wrong for no reason in the code can take the hook out (no_write_hook), and with it
        # writes, ctl_writes and log.
        self.write_hook = mu.hook_add(UC_HOOK_MEM_WRITE, self._write)

        def ret0(u, a, s, _):
            u.reg_write(UC_ARM_REG_R0, 0)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        mu.hook_add(UC_HOOK_CODE, ret0, begin=ADC_READ, end=ADC_READ)
        self.notified = []                                     # (setting ID, value) the setter told the core

        def notify(u, a, s, _):
            self.notified.append((u.reg_read(UC_ARM_REG_R1), self.get(u.reg_read(UC_ARM_REG_R2) + 4)))
            ret0(u, a, s, _)
        mu.hook_add(UC_HOOK_CODE, notify, begin=NOTIFY, end=NOTIFY)

        def dest(u, a, s, _):
            if u.reg_read(UC_ARM_REG_R1) != 159:
                return
            q = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R2), 8))
            self.dest_sets.append(struct.unpack_from("<I", q, 4)[0])
            if self.log_all:
                self.log.append((DEST_REC + 8, 4, self.dest_sets[-1], u.reg_read(UC_ARM_REG_PRIMASK)))
            u.mem_write(DEST_REC + 4, q[:1])
            u.mem_write(DEST_REC + 8, q[4:8])
            ret0(u, a, s, _)
        mu.hook_add(UC_HOOK_CODE, dest, begin=SETTER, end=SETTER)
        self.sent = []                                         # (device, packet) at the send veneer's stock target
        self.send_target = struct.unpack("<I", self.stock[metro_mode.SEND_LIT])[0] & ~1

        def send(u, a, s, _):
            self.sent.append((u.reg_read(UC_ARM_REG_R0),
                              bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1), u.reg_read(UC_ARM_REG_R2)))))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        mu.hook_add(UC_HOOK_CODE, send, begin=self.send_target, end=self.send_target)
        for k, cls in enumerate((1, 3)):
            node = SCRATCH + 0x200 + 0x40 * k
            mu.mem_write(node, bytes(0x40))
            self.put(node + 8, HANDLER | 1)
            mu.mem_write(node + 0x10, bytes([cls]))
            mu.mem_write(SCRATCH + 0x400 + 16 * k, b"rec%d\0" % cls)
            self.call(UI_ADD, node, SCRATCH + 0x400 + 16 * k)
        if init:
            self.init()

    # ---- memory ----
    def _heard(self, u, a, s, _):
        e = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 8))
        self.got.append((e[0], e[1], struct.unpack_from("<i", e, 4)[0]))

    def _tempo(self, u, a, s, _):
        if self.tempo is not None:
            out = u.reg_read(UC_ARM_REG_R1)
            u.mem_write(out, b"\x03" + struct.pack("<f", self.tempo))
            u.reg_write(UC_ARM_REG_R0, 0)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _write(self, u, access, addr, size, value, _):
        v = value & ((1 << 8 * size) - 1)
        if self.log_all:
            self.log.append((addr, size, v, u.reg_read(UC_ARM_REG_PRIMASK)))
        if CTL <= addr < CTL + 20:
            self.ctl_writes.append((addr - CTL, size))
        if not (SP - 0x8000 <= addr < SP or SCRATCH <= addr < SCRATCH + 0x1000):
            self.writes.append((addr, size, v))

    def no_write_hook(self):
        self.mu.hook_del(self.write_hook)

    @property
    def now(self):
        """Stock's microsecond clock (0x28156d10 reads this timer counter; the tests set it)."""
        return self.get(TIMER)

    @now.setter
    def now(self, us):
        self.put(TIMER, us)

    def put(self, addr, value):
        self.mu.mem_write(addr, struct.pack("<I", value & 0xFFFFFFFF))

    def get(self, addr):
        return struct.unpack("<I", self.mu.mem_read(addr, 4))[0]

    def read(self, addr, n):
        return bytes(self.mu.mem_read(addr, n))

    def setting(self, sid, tag, value):
        rec = S.RECORDS + S.RECORD * sid
        self.mu.mem_write(rec + 8, bytes([tag]))
        self.mu.mem_write(rec + 12, struct.pack("<f" if isinstance(value, float) else "<I", value))

    def set(self, key, value):
        """One of the metronome's settings, as the store holds it: its field of its pack word, the rest of the word kept
        (a value past the setting's last one too, as long as the field holds it)."""
        p = PLACE[key]
        mask = (1 << p.width) - 1
        assert 0 <= value <= mask, (key, value)
        w = self.get(word_at(p.word)) & ~(mask << p.lsb)
        self.setting(p.word, 2, w | (value ^ DEFAULT[key]) << p.lsb)

    def value(self, key):
        """The setting's stored value (no range check); its word must be a pack word."""
        p = PLACE[key]
        w = self.get(word_at(p.word))
        assert w >> S.PACK_LSB == S.PACK, hex(w)
        return (w >> p.lsb & (1 << p.width) - 1) ^ DEFAULT[key]

    def dest(self):
        return self.get(DEST_REC + 8)

    # ---- calls ----
    def call(self, at, r0=0, r1=0, count=4_000_000, ret=RET):
        """ret: the return address (the footswitch scan's own after its posts: the emulator stops there)."""
        mu = self.mu
        for k, r in enumerate(SAVED):
            mu.reg_write(r, 0x1000 + k)
        mu.reg_write(UC_ARM_REG_R0, r0)
        mu.reg_write(UC_ARM_REG_R1, r1)
        mu.reg_write(UC_ARM_REG_SP, SP)
        mu.reg_write(UC_ARM_REG_LR, ret | 1)
        self.writes.clear()
        mu.emu_start(at | 1, ret, count=count)                         # (count caps it: a loop fails here)
        assert mu.reg_read(UC_ARM_REG_PC) == ret, \
            f"stopped at {mu.reg_read(UC_ARM_REG_PC):#x} (call {at:#x}); last events {self.got[-8:]}"
        assert mu.reg_read(UC_ARM_REG_SP) == SP
        assert [mu.reg_read(r) for r in SAVED] == [0x1000 + k for k in range(len(SAVED))]
        return mu.reg_read(UC_ARM_REG_R0)

    def init(self):
        """The boot stub's call."""
        self.call(self.syms["mc_init"])

    def post(self, cls, code, value=0, scan=True):
        """One event through the post. A footswitch press code (0x20..0x2c) comes from the footswitch scan (the post
        returns into it) unless scan is False (as MIDI's)."""
        self.mu.mem_write(EV, bytes([cls, code, 0, 0]) + struct.pack("<i", value))
        n = len(self.got)
        from_scan = scan and cls == 1 and 0x20 <= code <= 0x2C and value in metro_mode.SCAN_RET
        self.call(POST, EV, ret=metro_mode.SCAN_RET[value] if from_scan else RET)
        return self.got[n:]

    def tick(self, n=1):
        for _ in range(n):
            self.post(3, 0)

    def press(self, k, hold=False):                            # the scan's sequences: 1,2,3 or 1,5,2
        return [e for v in ((1, 5, 2) if hold else (1, 2, 3)) for e in self.post(1, 0x20 + k, v)]

    def hold(self, k, us=1_000_000, ticks=1):
        """k pressed, `us` microseconds and `ticks` ticks pass while it is down, then released (no stock 5: the scan
        posts that only after about 1.4 s). -> the events the listeners saw."""
        got = self.post(1, 0x20 + k, 1)
        self.now += us
        for _ in range(ticks):
            got += self.post(3, 0)[:0]
        return got + self.post(1, 0x20 + k, 2)

    def on(self, k=4, ticks=len(metronome.STEPS)):
        """Metronome On with footswitch k (its Footswitch value: FS6 is not offered), then the install's ticks."""
        self.set("switch", metronome.SWITCH_KS.index(k))
        self.set("on", 1)
        self.tick(ticks)
        assert self.core()["step"] == len(metronome.STEPS), self.core()

    # ---- state ----
    def core(self):
        d = self.syms["mc_data"]
        return dict(zip(metronome.CORE_DATA, struct.unpack(f"<{len(metronome.CORE_DATA)}I",
                                                            self.read(d, 4 * len(metronome.CORE_DATA)))))

    def data(self):
        d = self.syms["mm_data"]
        return dict(zip(metro_mode.DATA, struct.unpack(f"<{len(metro_mode.DATA)}I",
                                                        self.read(d, 4 * len(metro_mode.DATA)))))

    def metro(self):
        d = self.syms["metro_data"]
        return dict(zip(metro_m4.DATA, struct.unpack(f"<{len(metro_m4.DATA)}I", self.read(d, 4 * len(metro_m4.DATA)))))

    def status(self):
        n = len(metronome.STATUS_WORDS)
        return dict(zip(metronome.STATUS_WORDS, struct.unpack(f"<{n}I", self.read(STATUS, 4 * n))))

    def site(self, name):
        a, n = next((a, n) for a, n, nm, *_ in metronome.SITES if nm == name)
        return self.read(a, n)

    def ours(self, name):
        s = self.syms
        return {"tap": metro_m4.hook(s), "fsp": metro_mode.hook(s), "send": struct.pack("<I", s["mm_send"] | 1),
                "post": struct.pack("<I", s["mm_filter"] | 1),
                "tx": struct.pack("<I", metronome._engine()[2]["click_tx"] | 1)}[name]

    def strip(self, k):
        r = STRIPS + 0x4A * k
        return self.read(r + 0x21, 12).split(b"\0")[0].decode(), self.read(r + 8, 0x15).split(b"\0")[0].decode()

    def ring(self, k):
        r = RINGS + 0xC * k
        return self.read(r + 1, 1)[0], self.read(r + 8, 3)


TEXT_SET, LINE_SET, RGB_SET, RMODE_SET = 0x2808A420, 0x2808A524, 0x2808A17C, 0x2808A1D8


def seed_strips(f):
    """Stock content on 0..12 through the real setters, then sent (the sender clears the change bits and dirt)."""
    for k in range(13):
        f.mu.mem_write(SCRATCH + 0x800, b"ORIG%d\0" % k)
        f.call(TEXT_SET, k, SCRATCH + 0x800)
        f.mu.mem_write(SCRATCH + 0x800, b"Out %d\0" % k)
        f.mu.mem_write(EV, struct.pack("<I", 0))
        f.mu.reg_write(UC_ARM_REG_R2, SCRATCH + 0x800)
        f.call(LINE_SET, k, 0)                                     # (r2 kept: the line's text)
        if k < 12:
            f.call(RGB_SET, k, 0x10203 * (k + 1))
            f.call(RMODE_SET, k, 1)
    for k in range(13):
        r = STRIPS + 0x4A * k + 2
        f.mu.mem_write(r, struct.pack("<H", struct.unpack("<H", f.read(r, 2))[0] & ~0x3FE))
    f.mu.mem_write(0x28174A18, bytes(2))
    f.mu.mem_write(0x28174A1C, bytes(13))
    f.mu.mem_write(0x28174A2C, bytes(12))
