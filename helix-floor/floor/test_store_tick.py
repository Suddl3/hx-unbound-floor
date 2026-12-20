"""Unicorn (Cortex-M4) tests of the boot hook and the tick of a store build without NAM Full: the feed host
(m4/nam_afb_host.bin and its debug twin: nam_afb.s assembled FULL 0, nam_afb.HOST_DOC) in the store tests' machine
(test_store_emmc.Floor: the release image's rJFS, sdStream, CRC, memcpy and memset code, a fake card, the mutexes,
micros and the reply writers as stubs) with the lite store modules built as such a build has them
(nam_store.build(host=True)).

The host lies after the store modules; the boot site's 8 bytes hold nam_afb.boot_tramp(afb_boot), so the boot runs as
on the unit: the boot function's join after app_init2 jumps to afb_boot (r4 = app_init2's result), which calls nc_init
through the build's word, registers the listener (ui_addListenerNamed is stubbed and records it) and ends with the
three displaced instructions. The tick is the registered listener's handler, called as the UI scan task would, about
every 10 ms. Both DSPs' resource-cache records are down here (capacity word 0), so the host's caps wait and the tick
is store_idle(1) and an idle feed: the idle mount on a store, a blank range, an old format-1 store and a card read
error, a warm reset, the arm's 20 s time limit, the store's ops. The feed itself (the caps, CLEAR, the numbers, the
off pass, op 0x4C) is test_lite_feed's test_host_*. TESTS are these (test_lite_feed's host mutants run them).

IMAGE_TESTS (test_image_* and the build's own, further down) run the same machine on the web builder's mixes as
build_floor2.py --mix builds them: the modules stage_store placed, the boot hook, a blank store (the feed idle, the
titles empty), the debug twin, the meter's place.

    python test_store_tick.py              every test
    python test_store_tick.py NAME ...     the named tests
Needs the release image as test_store_emmc (HX_FN_IMAGE or HX_FLOOR_HXF; without it every test skips). Run directly:
pytest's import of unicorn crashes in this environment.
"""
import os
import struct
import sys
import traceback

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nam_afb as A  # noqa: E402
import nam_store as NS  # noqa: E402
import test_store_emmc as T  # noqa: E402
from test_store_emmc import Skip, store_card, payload, fmt1_card  # noqa: E402
from test_store_cmd import upload, FILE0, idle_state  # noqa: E402

M32 = 0xFFFFFFFF
APP_STARTED = 0x28185321
UI_ADD = 0x2808C1E4
LSN_SIZE, LSN_HANDLER, LSN_CLASS = 0x1C, 8, 0x10
HOST_VA = T.EMMC_VA + 0x2000                # after the store core, word aligned (the module is position independent)
TICK_US = 10_000                            # the UI scan task's tick, about every 10 ms
ENV = {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_STORE_LITE": "1"}
TWIN_ENV = dict(ENV, NAM_STORE_DEBUG="1")
BUILDS = (False, True)                      # the release host, its debug twin
MOD = {}                                    # a mutant's {debug: (code, symbols)} (test_lite_feed.run_host_mutants)
OFF = NS.SB_OFF


class TickFloor(T.Floor):
    """test_store_emmc's Floor as a store build without NAM Full: the lite command module and core built with
    host=True, the feed host at HOST_VA with afb_ncinit = nc_init | 1, the boot site's jump to afb_boot,
    ui_addListenerNamed recorded, the app not started, both DSPs' cache records down."""

    def __init__(self, card=None, debug=False):
        super().__init__(env=dict(TWIN_ENV if debug else ENV), card=card)
        assert self.lite
        self.debug = debug
        self.wr(T.CMD_VA, NS.build(T.CMD_VA, T.EMMC_VA, self.env, cmd=self.cmd, emmc=self.emmc_mod, host=True)[0])
        A.check_host_stock(self, boot_site=False)        # (the image here is a NAM Full release: its boot site is taken)
        code = MOD[debug] if MOD else A.load(host=True, debug=debug)
        self.hsym = code[1]
        self.host = A.build_host(self.cmd_fn("nc_init") | 1, debug=debug, code=code)
        assert T.EMMC_VA + len(self.emmc_mod[0]) <= HOST_VA and HOST_VA + len(self.host) <= NS.SB + 0x40000
        self.wr(HOST_VA, self.host)
        self.ent = {k: (HOST_VA + self.hsym["afb_" + k]) | 1 for k in ("boot", "init", "tick")}
        assert MOD or self.ent.items() <= A.entries_host(HOST_VA, debug).items()
        self.wr(A.BOOT_SITE, A.boot_tramp(self.ent["boot"]))
        self.listeners = []
        self.uc.hook_add(UC_HOOK_CODE, self._stub(self._ui_add), begin=UI_ADD, end=UI_ADD)
        self.wr(APP_STARTED, b"\x00")
        for rc in NS.RC_DSP:                             # the records down: no ctx, capacity 0, not valid
            self.wr(rc, bytes(12))
            self.wr(rc + 0x500C, bytes(8))

    def _ui_add(self):
        lsn, name = self.r(UC_ARM_REG_R0), self.r(UC_ARM_REG_R1)
        self.listeners.append((lsn, self.rd(name, 16).split(b"\0")[0].decode(), self.rd(lsn, LSN_SIZE)))
        self._ret(0)

    def boot_site(self, r4):
        """Run the boot site as the boot function reaches it after app_init2 (r4 its result): a frame of 0x208 bytes,
        then the saved r4 and the return address. -> r0 (the boot function's result)."""
        uc = self.uc
        sp = T.STACK - 0x400
        uc.mem_write(sp + 0x208, struct.pack("<II", 0x5A5A0004, T.RET | 1))
        regs = (UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
                UC_ARM_REG_R11)
        for i, reg in enumerate(regs):
            uc.reg_write(reg, 0x5A5A0005 + i)
        uc.reg_write(UC_ARM_REG_R4, r4 & M32)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, 0)
        uc.emu_start(A.BOOT_SITE | 1, T.RET, count=50_000_000)
        assert uc.reg_read(UC_ARM_REG_PC) == T.RET and uc.reg_read(UC_ARM_REG_SP) == sp + 0x210, "the boot frame"
        assert uc.reg_read(UC_ARM_REG_R4) == 0x5A5A0004, "the boot function's r4 not restored"
        for i, reg in enumerate(regs):
            assert uc.reg_read(reg) == 0x5A5A0005 + i, "a callee-saved register changed"
        assert self.ir_held == 0 and self.card_held == 0
        return T.s32(uc.reg_read(UC_ARM_REG_R0))

    def boot(self):
        """Power-on: the boot site (nc_init, the host's listener), then the editor registrations' nc_register (0x13)."""
        assert self.boot_site(0) == 0
        self.call(self.cmd_fn("nc_register"))

    def handler(self):
        assert len(self.listeners) == 1, self.listeners
        return struct.unpack_from("<I", self.listeners[0][2], LSN_HANDLER)[0]

    def tick(self, n=1):
        """n ticks of the UI scan task, TICK_US apart: the listener's handler(event, ctx). -> the sectors read."""
        k = len(self.read_secs)
        for _ in range(n):
            self.us += TICK_US
            w, rp = self.write_calls, self.repairs
            self.call(self.handler(), 3, 0)
            assert self.write_calls == w and self.repairs == rp, "a tick wrote"
        return self.read_secs[k:]

    def quiet(self):
        """The host's own words with both records down: nothing capped, nothing sent, no step, no failure."""
        return self.sb("LDSP") & 0xFFFF == 0 and self.sb("LCNT") == 0 and self.sb("LFAIL") == 0 and \
            self.sb("LSTEP") == 0 and all(self.word(rc + 4) == 0 for rc in NS.RC_DSP)


def started(card=None, debug=False):
    fl = TickFloor(card, debug)
    fl.boot()
    fl.wr(APP_STARTED, b"\x01")
    return fl


# ---------------------------------------------------------------------------------------------------------------------
def test_host_in_the_machine():
    """The machine is a store build without NAM Full: the command module is the lite one with nc_feat FEAT_EMMC |
    FEAT_HOST (| FEAT_DEBUG in the twin: no FEAT_AFB), the host's bytes are the committed bin with afb_ncinit =
    nc_init | 1, the boot site jumps to afb_boot, and the boot site's facts are stage_full's."""
    for debug in BUILDS:
        fl = TickFloor(debug=debug)
        feat = NS.FEAT_EMMC | NS.FEAT_HOST | (NS.FEAT_DEBUG if debug else 0)
        assert fl.word(fl.cmd_fn("nc_feat")) == feat == NS.features(fl.env, host=True)
        code, syms = A.load(host=True, debug=debug)
        got = fl.rd(HOST_VA, len(code))
        assert got[:syms["afb_ncinit"]] == code[:syms["afb_ncinit"]] and not any(got[syms["afb_data"]:])
        assert fl.word(HOST_VA + syms["afb_ncinit"]) == fl.cmd_fn("nc_init") | 1
        assert fl.rd(A.BOOT_SITE, 8) == A.boot_tramp(HOST_VA + syms["afb_boot"])
    import stage_full as sf
    assert (A.BOOT_SITE, A.BOOT_STOCK) == (sf.BOOT_SITE, sf.BOOT_STOCK) and A.boot_tramp(0x10013A6C) == sf.boot_tramp(0x10013A6C)


def test_boot_hook():
    """r4 < 0 (a failed boot step): the stock epilogue only (no state block, no listener, no card access). r4 >= 0:
    nc_init (the state block: MAGIC FN6C, FN_IDLE = store_idle | 1, FN_LITE = store_read_lite | 1; no card access),
    then one listener "nam_afb", class 3, handler afb_tick | 1, in the host's own words; the function returns r4 either
    way. nc_register registers 0x13 with nc_valid / nc_sync."""
    for debug in BUILDS:
        fl = TickFloor(debug=debug)
        assert fl.boot_site(-5) == -5
        assert fl.sb("MAGIC") == 0xA5A5A5A5 and not fl.listeners and fl.reads == 0, debug
        assert fl.boot_site(0) == 0
        assert fl.sb("MAGIC") == NS.FN6C_MAGIC and fl.sb("FN_IDLE") == fl.cmd_fn("store_idle") | 1, debug
        assert fl.sb("FN_LITE") == fl.cmd_fn("store_read_lite") | 1, debug
        assert fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 0 and fl.reads == 0, debug
        (lsn, name, raw), = fl.listeners
        assert name == "nam_afb" and lsn == HOST_VA + fl.hsym["afb_data"] + 0x20, (debug, name, hex(lsn))
        assert struct.unpack_from("<I", raw, LSN_HANDLER)[0] == (HOST_VA + fl.hsym["afb_tick"]) | 1 == fl.ent["tick"]
        want = bytearray(LSN_SIZE)
        struct.pack_into("<I", want, LSN_HANDLER, fl.ent["tick"])
        want[LSN_CLASS] = 3
        assert raw == bytes(want), raw.hex()
        fl.call(fl.cmd_fn("nc_register"))
        assert fl.registered == [(NS.CMD, (fl.cmd_fn("nc_valid") | 1, fl.cmd_fn("nc_sync") | 1, 0))], fl.registered
        assert fl.boot_site(7) == 7 and len(fl.listeners) == 2    # (a result above 0 is not a failure)


def test_idle_mount_no_host():
    """A power-on with a populated store and no host request at all: no card access before the app has started; the
    first tick after it mounts the store read-only (3 reads of file 0's first sector, nothing else that tick:
    IDLE_ST MOUNTED, GEN 1, the gate locked); later ticks read the names (the name cache's 128 dirty numbers,
    TITLE_IDLE a tick) and then nothing; no write, no reply, no repair. The feed stays idle (both records down)."""
    for debug in BUILDS:
        fl = TickFloor(store_card([1, 5, 128]), debug)
        fl.boot()
        assert fl.tick(20) == [] and fl.sb("MOUNT") == 0 and fl.sb("LDSP") == 0, debug
        fl.wr(APP_STARTED, b"\x01")
        assert fl.tick() == [FILE0] * 3, debug
        assert fl.sb("MOUNT") == 1 and idle_state(fl) == (NS.IDLE["MOUNTED"], 0) and fl.sb("GEN") == 1, debug
        assert fl.sb("WGATE") == 0 and fl.writes == [] and fl.replies == [], debug
        fl.tick(NS.NCAP // NS.TITLE_IDLE + 2)
        assert fl.sb("TREADY") == 1, debug
        assert fl.tick(50) == [], "a tick read the card once the names were in"
        names = {n: fl.rd(NS.TITLE + (n - NS.LO) * NS.TITLE_ENTRY + 4, 16).split(b"\0")[0] for n in (1, 5, 128)}
        assert names == {n: f"capture {n}".encode() for n in (1, 5, 128)}, names
        assert fl.writes == [] and fl.repairs == 0 and fl.replies == [], debug
        assert fl.quiet() and fl.sb("LDSP") == 0x02020000, (debug, hex(fl.sb("LDSP")))   # (bit 17 + 8 d: record down)
        assert fl.rd(NS.SB + OFF["LDIRTY"], 16) == bytes(16), "LDIRTY not folded"


def no_card_write(fl, what):
    assert fl.writes == [] and fl.write_calls == 0 and fl.repairs == 0 and fl.sb("WGATE") == 0, (what, fl.writes[:1])


def test_tick_idle_cards():
    """The tick on cards the idle mount does not take (it never writes in any of them): a blank range (one read of file
    0's first sector, BLANK, then nothing, however long it runs); an old format-1 store (foreign: 3 reads a try, FOREIGN
    with the count of tries in IDLE_ST's bits 8..15, a try IDLE_RETRY_US after the last and not 1 us sooner,
    IDLE_RETRIES + 1 tries in all, then GIVEN_UP and no card access; INFO says mounted 0 and key 35 GIVEN_UP); a card
    read error on file 0 (2 reads, FOREIGN 1, the try IDLE_RETRY_US later mounts); a warm reset (the SDRAM keeps a
    previous boot's state block: nc_init zeroes it, so the stale gate, mount and given-up state are gone and the first
    tick after the app has started mounts read-only). The feed stays idle in every one."""
    def step(fl, t0, dt):
        """The next tick lands dt us after t0 (TickFloor.tick adds TICK_US first)."""
        fl.us = t0 + dt - TICK_US
        return fl.tick()

    for debug in BUILDS:
        fl = started({}, debug)
        assert fl.tick() == [FILE0] and idle_state(fl) == (NS.IDLE["BLANK"], 0) and fl.sb("MOUNT") == 0, debug
        for k in range(300):
            fl.us += 97_000
            assert fl.tick() == [], (debug, k)
        info = fl.op({1: 0})[1]
        assert info[5] == 0 and info[35] == NS.IDLE["BLANK"] and fl.sb("GEN") == 0, debug
        assert info[36] == [0, 0, 0, 0] and info[37] == [0, 0, 0x02020000, 0, 0, 0], (debug, info[36], info[37])
        no_card_write(fl, (debug, "blank"))
        assert fl.quiet()

        fl = TickFloor(fmt1_card(8), debug)                                 # an old format-1 store: foreign
        fl.boot()
        assert fl.tick(20) == [] and idle_state(fl) == (NS.IDLE["PENDING"], 0), "a read before the app started"
        fl.wr(APP_STARTED, b"\x01")
        for n in range(1, NS.IDLE_RETRIES + 2):
            r = fl.tick()
            assert r == [FILE0] * 3, (debug, n, r)
            want = NS.IDLE["FOREIGN"] if n <= NS.IDLE_RETRIES else NS.IDLE["GIVEN_UP"]
            assert idle_state(fl) == (want, n) and fl.sb("MOUNT") == 0 and fl.sb("IDLE_T") == fl.us, (debug, n)
            t0 = fl.us
            assert step(fl, t0, NS.IDLE_RETRY_US - 1) == [], (debug, n, "sooner than 1 s")
            fl.us = t0 + NS.IDLE_RETRY_US - TICK_US                         # the next tick lands exactly IDLE_RETRY_US on
        for k in range(200):                                                # given up: nothing more, ever
            fl.us += 500_000
            assert fl.tick() == [], (debug, k)
        info = fl.op({1: 0})[1]
        assert info[5] == 0 and info[35] == NS.IDLE["GIVEN_UP"] | (NS.IDLE_RETRIES + 1) << 8 and fl.sb("GEN") == 0, debug
        no_card_write(fl, (debug, "foreign"))
        assert fl.quiet()

        fl = started(store_card([1]), debug)                                # a card read error on file 0
        fl.read_fail = True
        assert fl.tick() == [FILE0] * 2 and idle_state(fl) == (NS.IDLE["FOREIGN"], 1) and fl.sb("MOUNT") == 0, debug
        t0 = fl.us
        assert step(fl, t0, NS.IDLE_RETRY_US - 1) == [] and fl.reads == 2, (debug, "sooner than 1 s")
        fl.read_fail = False
        assert step(fl, t0, NS.IDLE_RETRY_US) == [FILE0] * 3, debug
        assert idle_state(fl)[0] == NS.IDLE["MOUNTED"] and fl.sb("MOUNT") == 1 and fl.sb("GEN") == 1, debug
        no_card_write(fl, (debug, "read error"))
        fl = started(store_card([1]), debug)                                # (and a card that never reads: gives up)
        fl.read_fail = True
        for n in range(1, NS.IDLE_RETRIES + 2):
            assert fl.tick() == [FILE0] * 2, (debug, n)
            assert idle_state(fl) == (NS.IDLE["FOREIGN"] if n <= NS.IDLE_RETRIES else NS.IDLE["GIVEN_UP"], n), (debug, n)
            fl.us += NS.IDLE_RETRY_US - TICK_US
        for k in range(50):
            fl.us += 500_000
            assert fl.tick() == [], (debug, k)
        no_card_write(fl, (debug, "read errors"))
        assert fl.quiet()

        for old_card, stale in ((store_card([2, 3]), "armed and mounted"), (fmt1_card(4), "given up")):   # warm reset
            old = started(old_card, debug)
            if stale == "given up":
                old.tick(NS.IDLE_RETRIES + 1)
                for _ in range(NS.IDLE_RETRIES):
                    old.us += NS.IDLE_RETRY_US
                    old.tick()
                assert idle_state(old)[0] == NS.IDLE["GIVEN_UP"] and old.sb("MOUNT") == 0, debug
            else:
                old.tick(30)
                assert old.arm() == ("ok", {14: 1}) and old.sb("WGATE") == 1 and old.sb("MOUNT") != 0, debug
            old.set_sb("LDSP", 0x2A05)                                      # (and the feed's words of that boot)
            old.set_sb("LSTEP", 0x1307)
            sdram = old.rd(NS.SB, NS.STAGING_END - NS.SB)
            stale_words = old.rd(HOST_VA + old.hsym["afb_data"], A.HOST_D_SIZE)
            fl = TickFloor(store_card([1, 5]), debug)
            fl.wr(NS.SB, sdram)
            fl.wr(HOST_VA + fl.hsym["afb_data"], stale_words)
            assert fl.sb("MAGIC") == NS.FN6C_MAGIC and fl.sb("WGATE") == old.sb("WGATE"), (debug, stale)
            fl.boot()
            assert fl.sb("MAGIC") == NS.FN6C_MAGIC and fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 0, (debug, stale)
            assert idle_state(fl) == (NS.IDLE["PENDING"], 0) and fl.sb("GEN") == 0 and fl.sb("TREADY") == 0, (debug, stale)
            assert fl.sb("LDSP") == 0 and fl.sb("LSTEP") == 0, (debug, stale)
            assert fl.reads == 0 and len(fl.listeners) == 1, (debug, stale)
            assert fl.tick(20) == [], (debug, stale, "a read before the app started")
            fl.wr(APP_STARTED, b"\x01")
            assert fl.tick() == [FILE0] * 3, (debug, stale)
            assert idle_state(fl) == (NS.IDLE["MOUNTED"], 0) and fl.sb("MOUNT") == 1 and fl.sb("GEN") == 1, (debug, stale)
            fl.tick(NS.NCAP // NS.TITLE_IDLE + 2)
            assert fl.tick(30) == [] and fl.sb("TREADY") == 1, (debug, stale)
            no_card_write(fl, (debug, stale))
            assert fl.quiet()


def test_relock_20s_no_host():
    """Armed by a host that then goes away (no request): the gate stays open until ARM_TTL_US after the arm and the
    tick at that time locks it; no tick writes the card, the store stays mounted."""
    for debug in BUILDS:
        fl = started(store_card([1, 5]), debug)
        fl.tick(30)
        assert fl.sb("MOUNT") == 1 and fl.arm() == ("ok", {14: 1}) and fl.sb("WGATE") == 1, debug
        t0, writes = fl.us, len(fl.writes)
        while fl.us + 50_000 < t0 + NS.ARM_TTL_US:
            fl.us += 50_000 - TICK_US
            fl.tick()
            assert fl.sb("WGATE") == 1, (debug, fl.us - t0)
        fl.us = t0 + NS.ARM_TTL_US - 1 - TICK_US
        fl.tick()
        assert fl.sb("WGATE") == 1, (debug, "locked before 20 s")
        fl.us = t0 + NS.ARM_TTL_US - TICK_US
        fl.tick()
        assert fl.sb("WGATE") == 0, (debug, "not locked at 20 s")
        assert len(fl.writes) == writes and fl.sb("MOUNT") == 1 and fl.repairs == 0, debug


def test_store_ops():
    """The store's ops answer as in a NAM Full release: INFO (mounted, the idle mount's state, keys 36 / 37), LIST (the
    numbers that hold a capture), an upload of a Full (kind 1: every store takes it; arm, BEGIN, PUTs, COMMIT: the gate
    locks itself), the capture read (store_read_capture) and DELETE. The release build: every debug op, SELECT and
    op 0x4C answer -3 (nc_feat has no FEAT_DEBUG). The twin: the debug ops answer but AFB's two (0x41, 0x49: -3)."""
    for debug in BUILDS:
        fl = started(store_card([1, 5]), debug)
        fl.tick(30)
        info = fl.op({1: 0})
        assert info[0] == "ok" and info[1][5] == 1 and info[1][35] == NS.IDLE["MOUNTED"], (debug, info)
        assert 36 in info[1] and 37 in info[1], debug
        assert [e[11] for e in fl.op({1: 1})[1][2]] == [1, 5], debug
        assert fl.arm() == ("ok", {14: 1})
        assert upload(fl, 7, idx=7)[0] == "ok" and fl.sb("WGATE") == 0, debug
        assert [e[11] for e in fl.op({1: 1})[1][2]] == [1, 5, 7], debug
        r, d = fl.read_capture(7)
        assert r == NS.PLEN and d == payload(7), debug
        assert fl.arm() == ("ok", {14: 1}) and fl.op({1: 6, 11: 5, 9: T.cid_of(5)})[0] == "ok", debug
        assert [e[11] for e in fl.op({1: 1})[1][2]] == [1, 7], debug
        fl.tick(40)
        refused = (0x41, 0x49) if debug else (0x09, 0x40, 0x41, 0x42, 0x43, 0x44, 0x49, 0x4A, 0x4B, 0x4C)
        for op in refused:
            fl.arm()
            assert fl.op({1: op, 11: 1, 12: 1, 13: 0, 15: 3, 3: 2}) == ("err", -3), (debug, hex(op))
            fl.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 0})
        if debug:
            assert fl.arm() == ("ok", {14: 1})
            assert fl.op({1: 0x4C, 11: 1, 15: 3, 3: 2}) == ("ok", {11: 1, 15: 3})     # POOL, the cap states only
            fl.tick(2)
            assert fl.sb("LREQ") >> 31 == 0 and fl.sb("LRES") == 1 << 31 | 0x08 << 8 | 0x08   # neither DSP ready
            fl.op({1: 0x48, 12: NS.ARM_MAGIC, 13: 0})
        assert fl.sb("WGATE") == 0 and fl.repairs == 0 and fl.quiet(), debug


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]


# ---------------------------------------------------------------------------------------------------------------------
# The built images: the web builder's Lite-only store mix ("C", NAM A2 Lite only) and its Pedal one ("PC": NAM Pedal, NAM Lite
# 16 / 14), each built here by build_floor2.py --mix from the stock .hxf (HX_FLOOR_HXF; without it these tests skip)
# and kept in helix-floor/build/lite_test_image/<key>/ (the key: fn_release_image.source_key, so a changed source
# builds them again; other keys' folders are removed then). A mix's debug twin (NAM_FN_OVERLAY set: the store's debug
# ops, the host's twin) is built the same way, with an empty overlay folder. Every address comes from the image
# itself: the boot site's jump names afb_boot (the feed host), its build word afb_ncinit names nc_init and so the
# command module, whose nc_core names the store core's jump table; the 0x4f trampoline names the info module, whose
# ui_more / ui_tabp name nc_register and the table; ir_title's exit word names the title module.
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from unicorn.arm_const import UC_ARM_REG_R3  # noqa: E402

import nam_title as NT  # noqa: E402
import ir_title as IT  # noqa: E402
import unbound_info as U  # noqa: E402
import fn_release_image as RI  # noqa: E402

CACHE = os.path.normpath(os.path.join(HERE, "..", "build", "lite_test_image"))
MIXES = {"C": 1, "PC": 4}                   # mix -> the NAM blocks its 0x4f table lists
PIDS = {"C": [380], "PC": [380, 768, 516, 572]}   # mix -> its NAM blocks' preset ids, in the tables' order
# the store's switches in a store mix without NAM Full (build_floor2.mix_env: the release profile; the debug twin's)
STORE_ENV = {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_STORE_LITE": "1", "NAM_STORE_TITLE": "1",
             "NAM_LITE_POOL": "1", "NAM_RELEASE": "1"}
DEBUG_ENV = dict({k: v for k, v in STORE_ENV.items() if k != "NAM_RELEASE"}, NAM_STORE_DEBUG="1")
_C = {}


def image(mix, debug=False):
    """The mix's .hxf (debug: its debug twin), built once per source key (build_floor2.py --mix, a clean stage; about
    20 s). METRONOME=0: the boot site is the feed host's alone (test_metro_boot.py runs the metronome's in front of it).
    BROWSE=0 too: an image without settings pages, as a build without --mix is (test_build_keeps_store_switches), and
    with the info module info_module() reads (unbound_info.with_set: the other one's words lie elsewhere)."""
    ck = (mix, debug)
    if ck in _C:
        return _C[ck]
    stock = os.environ.get("HX_FLOOR_HXF")
    if not (stock and os.path.isfile(stock)):
        raise Skip("HX_FLOOR_HXF (the stock .hxf the mixes are built from) is not set")
    key = RI.source_key(stock)
    name = f"Helix_Floor_v3.80.0_UNBOUND{'_' + mix if mix else ''}{'_DEBUG' if debug else ''}.hxf"
    out = os.path.join(CACHE, key, (mix or "none") + ("_debug" if debug else ""), name)
    if not os.path.isfile(out):
        tmp = os.path.join(CACHE, f"{key}.tmp{os.getpid()}")
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        print(f"    test_store_tick: building mix {mix or 'none'}{' (debug twin)' if debug else ''} ({key})")
        env = dict(RI.build_env(os.path.join(tmp, "stage")), METRONOME="0", BROWSE="0")
        if debug:                               # (the folder is only the selector: the Lite kernel has no debug parts)
            os.makedirs(os.path.join(tmp, "overlay"))
            env["NAM_FN_OVERLAY"] = os.path.join(tmp, "overlay")
        r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), stock, "--mix", mix or "none",
                            "-o", os.path.join(tmp, name)], env=env, cwd=HERE,
                           capture_output=True, text=True, timeout=1800)
        assert r.returncode == 0 and os.path.isfile(os.path.join(tmp, name)), \
            f"the {mix or 'none'} build failed (rc {r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
        shutil.rmtree(os.path.join(tmp, "stage"), ignore_errors=True)
        for f in os.listdir(CACHE):
            if f != key and ".tmp" not in f:
                shutil.rmtree(os.path.join(CACHE, f), ignore_errors=True)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        os.replace(os.path.join(tmp, name + ".live.json"), out + ".live.json")
        os.replace(os.path.join(tmp, name), out)
        shutil.rmtree(tmp, ignore_errors=True)
    _C[ck] = out
    return out


def segments(mix, debug=False):
    """Entry 0's segments [(address, bytes)] of the mix's image."""
    k = ("segs", mix, debug)
    if k not in _C:
        sys.path.insert(0, os.path.join(RI.TOP, "tools"))
        import patch_amp as pa
        e0 = pa.get_entry_swapped(pa.load_l6ia_from_any(image(mix, debug))[0], 0)
        out, off = [], 0x34
        for _ in range(struct.unpack_from("<I", e0, 16)[0]):
            slen, dst, nxt = struct.unpack_from("<3I", e0, off)
            out.append((dst, bytes(e0[off + 12:off + 12 + slen])))
            off = nxt
        _C[k] = out
    return _C[k]


class LiteFloor(TickFloor):
    """TickFloor's machine on the mix's own Entry 0: the store's modules, the feed host and the boot hook where the
    build put them (found from the image), ui_addListenerNamed recorded, the app not started, both DSPs' cache records
    down."""

    def __init__(self, mix, card=None, debug=False):
        held, T._SEGS = T._SEGS, segments(mix, debug)
        try:
            T.Floor.__init__(self, env=dict(DEBUG_ENV if debug else STORE_ENV), card=card)
        finally:
            T._SEGS = held
        assert self.lite, "the store without NAM Full is the lite store"
        self.mix, self.debug = mix, debug
        self.hsym = A.load(host=True, debug=debug)[1]
        tr = self.rd(A.BOOT_SITE, 8)
        assert tr[:4] == bytes.fromhex("dff800f0"), f"no boot hook at {A.BOOT_SITE:#x}: {tr.hex()}"
        self.host_va = (struct.unpack_from("<I", tr, 4)[0] & ~1) - self.hsym["afb_boot"]
        nc_init = self.word(self.host_va + self.hsym["afb_ncinit"])
        self.cmd_va = (nc_init & ~1) - self.csym["nc_init"]
        self.emmc_va = self.word(self.cmd_va + self.csym["nc_core"]) & ~1
        self.ent = {k: (self.host_va + self.hsym["afb_" + k]) | 1 for k in ("boot", "init", "tick")}
        assert self.ent.items() <= A.entries_host(self.host_va, debug).items()
        self.listeners = []
        self.uc.hook_add(UC_HOOK_CODE, self._stub(self._ui_add), begin=UI_ADD, end=UI_ADD)
        self.wr(APP_STARTED, b"\x00")
        for rc in NS.RC_DSP:                             # the records down: no ctx, capacity 0, not valid
            self.wr(rc, bytes(12))
            self.wr(rc + 0x500C, bytes(8))

    # the image's own modules
    def cmd_fn(self, name):
        return self.cmd_va + self.csym[name]

    def core(self, entry, *args):
        return self.call(self.emmc_va + 4 * NS.ce_names(True).index(entry), *args)

    def core2(self, entry, *args):
        return self.call2(self.emmc_va + 4 * NS.ce_names(True).index(entry), *args)

    def w(self, name, *args):
        return self.call(self.emmc_va + self.esym[name], *args)

    def title_va(self):
        """The title module's address, from ir_title's caveA exit word (the caves: site A's jump)."""
        ca = self.word(IT.SITE_A + 4) & ~1
        return (self.word(IT.exits(ca, [])["w_non_ir"]) & ~1) - NT.load(True)[1]["nt_title"]

    def title(self, site, pid, value, knob=0):
        """One draw from ir_title's site A (the inspector title) or B (a knob was drawn) for a block of preset id pid
        whose Model knob reads `value`, as test_nam_title's Rig runs it: the context and parameter calls are stubs,
        the run stops at the first stock address after the caves / the title module. -> (the stop's name, the title
        buffer's text, the card reads it made)."""
        uc = self.uc
        if not hasattr(self, "_tstop"):
            self._tstop = [None]

            def stop(uc_, addr, size, _):
                self._tstop[0] = addr
                uc_.emu_stop()

            def ctx(uc_, addr, size, _):
                self._ret(TITLE_CTX)

            def param(uc_, addr, size, _):
                uc_.mem_write(self.r(UC_ARM_REG_R3), bytes([2]) + struct.pack("<I", self._tvalue & M32))
                self._ret(0)
            for a in TITLE_STOPS.values():
                uc.hook_add(UC_HOOK_CODE, stop, begin=a, end=a)
            uc.hook_add(UC_HOOK_CODE, ctx, begin=IT.CTX_FN, end=IT.CTX_FN)
            uc.hook_add(UC_HOOK_CODE, param, begin=IT.PARAM_FN, end=IT.PARAM_FN)
        self._tvalue, self._tstop[0] = value, None
        uc.mem_write(TITLE_DESC, bytes(16))
        uc.mem_write(TITLE_DESC + 1, struct.pack("<I", pid))
        uc.mem_write(TITLE_DESC + 12, bytes([12, 0]))                       # an Amp block (category 12)
        uc.mem_write(TITLE_BUF, TITLE_MODEL.ljust(0x40, b"\xEE"))
        uc.mem_write(TITLE_FRAME - 0x200, bytes([0xCC]) * 0x400)
        uc.mem_write(TITLE_FRAME + 0xA4, struct.pack("<I", knob))
        for reg, v in ((UC_ARM_REG_R4, 0x55), (UC_ARM_REG_R5, TITLE_DESC if site == "B" else 0x5107),
                       (UC_ARM_REG_R6, TITLE_DESC), (UC_ARM_REG_R8, 0x88888888), (UC_ARM_REG_R9, TITLE_BUF),
                       (UC_ARM_REG_SP, TITLE_FRAME), (UC_ARM_REG_LR, 0xFFFFFFFF)):
            uc.reg_write(reg, v)
        reads = self.reads
        uc.emu_start((IT.SITE_A if site == "A" else IT.SITE_B) | 1, 0xFFFFFFFE, count=200_000)
        assert self._tstop[0] is not None, f"the title draw reached no stock address: pc {self.r(UC_ARM_REG_PC):#x}"
        assert self.r(UC_ARM_REG_SP) == TITLE_FRAME, "the title draw's sp"
        return ({v: k for k, v in TITLE_STOPS.items()}[self._tstop[0]],
                self.rd(TITLE_BUF, 0x40).split(b"\0")[0], self.reads - reads)

    def info_module(self):
        """(address, ui_more, ui_tabp, table bytes) of the 0x4f module the trampoline at REGALL enters."""
        tr = self.rd(U.REGALL, 8)
        syms = U.load(fn6c=True)[1]
        va = (struct.unpack_from("<I", tr, 4)[0] & ~1) - syms["ui_regall"]
        assert tr == U.tramp(va + syms["ui_regall"])
        impl, ln, more, tabp = struct.unpack("<4I", self.rd(va + syms["ui_impl"], 16))
        return va, more, tabp, self.rd(tabp, ln)

    def boot(self):
        """Power-on: the boot site (nc_init, the host's listener), then the editor registrations' ui_more
        (nc_register: 0x13)."""
        assert self.boot_site(0) == 0
        _, more, _, _ = self.info_module()
        self.call(more & ~1)


# the title draws (LiteFloor.title; as test_nam_title's Rig): the frame, the title buffer, the block's descriptor
TITLE_FRAME, TITLE_BUF, TITLE_DESC, TITLE_CTX = 0x200E0000, 0x200D0000, 0x200C0000, 0x2C7C0001
TITLE_MODEL = b"NAM A2 Lite\0"          # what the title buffer holds before site A: the block's own title
TITLE_STOPS = {"NAMED_JOIN": NT.NAMED_JOIN, "NON_IR": IT.NON_IR, "IR_NAME": IT.IR_NAME, "IR_PATH": IT.IR_PATH,
               "B_REDRAW": IT.B_REDRAW, "B_RET": IT.B_RET, "B_IR": IT.B_IR}


def image_started(mix, card=None, debug=False):
    fl = LiteFloor(mix, card, debug)
    fl.boot()
    fl.wr(APP_STARTED, b"\x01")
    return fl


def image_modules(fl, env, nblocks):
    """The image's store modules are the committed lite ones at the build's places, built for the feed host; the feed
    host (the twin's in the debug twin) with afb_ncinit = nc_init | 1; the boot site jumps to afb_boot; the title
    module after the table's slot, ir_title's two exit words at its entries. -> the 0x4f table (unpacked)."""
    mix = fl.mix
    ccode, ecode = NS.build(fl.cmd_va, fl.emmc_va, env, host=True)
    assert fl.rd(fl.cmd_va, len(ccode)) == ccode and fl.rd(fl.emmc_va, len(ecode)) == ecode, mix
    assert fl.word(fl.cmd_va + fl.csym["nc_feat"]) == NS.features(env, host=True), mix
    hcode = A.build_host((fl.cmd_va + fl.csym["nc_init"]) | 1, debug=fl.debug)
    assert fl.rd(fl.host_va, len(hcode)) == hcode, mix
    assert fl.rd(A.BOOT_SITE, 8) == A.boot_tramp(fl.host_va + fl.hsym["afb_boot"]), mix
    va, more, tabp, raw = fl.info_module()
    assert more == (fl.cmd_va + fl.csym["nc_register"]) | 1, mix
    t, used = U.unpack(bytes([raw[0] - 1]) + raw[1:-len(U.mf_head())])
    assert used == len(raw) - len(U.mf_head()) and raw.endswith(U.mf_head()), mix
    assert len(raw) <= U.MAX_TABLE_LITE and [b[0] for b in t["blocks"]] == PIDS[mix], (mix, t)
    assert len(t["blocks"]) == nblocks and t["ver"] == U.VERSION == 1, (mix, t)
    assert t["store"] == NS.store_table(True) and t["store"]["kinds"] == [1, 2, 3], (mix, t["store"])
    assert t["store"]["layout"] == f"{NS.LAYOUT:08x}" and t["store"]["vmap"] == f"{NS.VMAP:08x}", (mix, t["store"])
    tcode, tsym = NT.load(True)
    tva = fl.title_va()
    assert fl.rd(tva, len(tcode)) == tcode and tva == tabp + ((U.MAX_TABLE_LITE + 3) & ~3), (mix, hex(tva))
    ca, cb = fl.word(IT.SITE_A + 4) & ~1, fl.word(IT.RELAY + 4) & ~1
    caves, ca2, cb2 = IT.build(ca, [])
    ex = IT.exits(ca, [])
    assert (ca2, cb2) == (ca, cb), mix
    want = bytearray(caves)
    for k, n in (("w_non_ir", "nt_title"), ("w_b_ret", "nt_knob")):
        struct.pack_into("<I", want, ex[k] - ca, (tva + tsym[n]) | 1)
    assert fl.rd(ca, len(caves)) == bytes(want), (mix, "ir_title's caves and their two exit words")
    assert fl.cmd_va < fl.emmc_va < fl.host_va < tabp < tva < va, "the hole's order"
    assert fl.emmc_va == fl.cmd_va + ((len(ccode) + 3) & ~3) and fl.host_va == fl.emmc_va + ((len(ecode) + 3) & ~3)
    assert tabp == fl.host_va + ((len(hcode) + 3) & ~3), "back to back"
    print(f"    {mix or 'none'}{' (debug twin)' if fl.debug else ''}: cmd {fl.cmd_va:#x}, core {fl.emmc_va:#x}, host "
          f"{fl.host_va:#x} ({len(hcode)} B), table {tabp:#x} ({len(raw)} B), title {tva:#x}, info {va:#x}")
    return t


def test_image_modules():
    """The image's own modules are the committed lite ones at the build's places: the command module (nc_core = the
    core's jump table, nc_feat FEAT_EMMC | FEAT_HOST: no AFB, no debug op), the core, the feed host (afb_ncinit =
    nc_init | 1), the title module after the table's slot (ir_title's two exit words name it); the boot site jumps to
    afb_boot; the 0x4f table at ui_tabp lists the mix's NAM blocks, says "store" and "store_emmc" (no "afb", no
    "store_debug"), carries the store map with the kinds marker [1, 2, 3], the layout and value map ids, and ver 1."""
    for mix, nblocks in MIXES.items():
        fl = LiteFloor(mix)
        t = image_modules(fl, STORE_ENV, nblocks)
        assert fl.word(fl.cmd_va + fl.csym["nc_feat"]) == NS.FEAT_EMMC | NS.FEAT_HOST, mix
        assert t["feat"][-2:] == ["store", "store_emmc"] and "afb" not in t["feat"] and "store_debug" not in t["feat"]


def test_image_debug_twin():
    """A mix's debug twin (NAM_FN_OVERLAY set): the store's modules at the same places with nc_feat FEAT_EMMC |
    FEAT_DEBUG | FEAT_HOST (op 0x4C answers with the host), the host's twin, and "store_debug" last in the 0x4f table's
    feat list."""
    for mix, nblocks in MIXES.items():
        fl = LiteFloor(mix, debug=True)
        t = image_modules(fl, DEBUG_ENV, nblocks)
        assert fl.word(fl.cmd_va + fl.csym["nc_feat"]) == NS.FEAT_EMMC | NS.FEAT_DEBUG | NS.FEAT_HOST, mix
        assert t["feat"][-3:] == ["store", "store_emmc", "store_debug"] and "afb" not in t["feat"], (mix, t["feat"])
        rel = LiteFloor(mix)
        assert (rel.cmd_va, rel.emmc_va, rel.host_va) == (fl.cmd_va, fl.emmc_va, fl.host_va), mix


def test_image_boot_hook():
    """On the image: r4 < 0 (a failed boot step): the stock epilogue only (no state block, no listener, no card
    access). r4 >= 0: nc_init (the state block: MAGIC FN6C, FN_IDLE = the image's store_idle | 1, FN_LITE = its
    store_read_lite | 1; no card access), then one listener "nam_afb", class 3, handler afb_tick | 1, in the host's own
    words; the function returns r4 either way. ui_more registers 0x13 with the image's nc_valid / nc_sync."""
    for mix in MIXES:
        for debug in BUILDS:
            fl = LiteFloor(mix, debug=debug)
            assert fl.boot_site(-5) == -5
            assert fl.sb("MAGIC") == 0xA5A5A5A5 and not fl.listeners and fl.reads == 0, mix
            assert fl.boot_site(0) == 0
            assert fl.sb("MAGIC") == NS.FN6C_MAGIC and fl.sb("FN_IDLE") == fl.cmd_fn("store_idle") | 1, mix
            assert fl.sb("FN_LITE") == fl.cmd_fn("store_read_lite") | 1, mix
            assert fl.sb("WGATE") == 0 and fl.sb("MOUNT") == 0 and fl.reads == 0, mix
            (lsn, name, raw), = fl.listeners
            assert name == "nam_afb" and lsn == fl.host_va + fl.hsym["afb_data"] + 0x20, (mix, name, hex(lsn))
            want = bytearray(LSN_SIZE)
            struct.pack_into("<I", want, LSN_HANDLER, fl.ent["tick"])
            want[LSN_CLASS] = 3
            assert raw == bytes(want), raw.hex()
            _, more, _, _ = fl.info_module()
            fl.call(more & ~1)
            assert fl.registered == [(NS.CMD, (fl.cmd_fn("nc_valid") | 1, fl.cmd_fn("nc_sync") | 1, 0))], fl.registered


def test_image_idle_mount():
    """On the image, a power-on with a populated store and no editor: no card access before the app has started; the
    first tick after it mounts the store read-only; later ticks read the names and then nothing; no write, no reply,
    no repair; the feed stays idle (both records down)."""
    for mix in MIXES:
        fl = LiteFloor(mix, store_card([1, 5, 128]))
        fl.boot()
        assert fl.tick(20) == [] and fl.sb("MOUNT") == 0 and fl.sb("LDSP") == 0, mix
        fl.wr(APP_STARTED, b"\x01")
        assert fl.tick() == [FILE0] * 3, mix
        assert fl.sb("MOUNT") == 1 and idle_state(fl) == (NS.IDLE["MOUNTED"], 0) and fl.sb("GEN") == 1, mix
        fl.tick(NS.NCAP // NS.TITLE_IDLE + 2)
        assert fl.sb("TREADY") == 1 and fl.tick(50) == [], mix
        names = {n: fl.rd(NS.TITLE + (n - NS.LO) * NS.TITLE_ENTRY + 4, 16).split(b"\0")[0] for n in (1, 5, 128)}
        assert names == {n: f"capture {n}".encode() for n in (1, 5, 128)}, names
        assert fl.writes == [] and fl.repairs == 0 and fl.replies == [], mix
        assert fl.quiet() and fl.sb("LDSP") == 0x02020000, (mix, hex(fl.sb("LDSP")))


def test_image_blank_store():
    """A unit that never had the store written (a blank card range) on a build that now has it: the boot hook runs, the
    first tick after the app has started reads file 0's first sector once and finds nothing (BLANK), and from then on no
    tick touches the card and the feed stays idle (nothing capped, nothing sent). Every NAM block's inspector title, for
    every Model value, shows the stock empty-slot text or the block's own title (never a name, never the User IR's name
    or path code), and its Model knob redraws the title; the draws make no card access and no write to the state block
    or the name cache. The same before the app has started (the name cache not read yet)."""
    for mix in MIXES:
        for when in ("before the app started", "blank"):
            fl = LiteFloor(mix, {})
            fl.boot()
            if when == "blank":
                fl.wr(APP_STARTED, b"\x01")
                assert fl.tick() == [FILE0] and idle_state(fl) == (NS.IDLE["BLANK"], 0) and fl.sb("MOUNT") == 0, mix
                assert fl.tick(NS.NCAP // NS.TITLE_IDLE + 40) == [], (mix, "a tick read a blank card again")
                # the feed is idle: nothing capped, nothing sent, no step, no failure; LDSP says both records down
                assert fl.quiet() and fl.sb("LDSP") == 0x02020000 and fl.sb("TREADY") == 0, (mix, hex(fl.sb("LDSP")))
            else:
                assert fl.tick(5) == [] and fl.sb("LDSP") == 0, mix
            lit = fl.word(0x280ACB2C)
            empty = fl.rd(lit, 0x11).split(b"\0")[0]
            sb0, cache0 = fl.rd(NS.SB, NS.SB_LEN), fl.rd(NS.TITLE, NS.TITLE_LEN)
            shown = set()
            for pid in PIDS[mix]:
                for value in (0, 1, 2, 7, 64, 127, 128, 129, 0x7FFFFFFF, -1):
                    stop, text, reads = fl.title("A", pid, value)
                    assert stop == "NON_IR" and reads == 0, (mix, when, pid, value, stop, reads)
                    assert text in (empty, TITLE_MODEL[:-1]), (mix, when, pid, value, text)
                    shown.add(text)
                    stop, _, reads = fl.title("B", pid, value, knob=0)
                    assert stop in ("B_REDRAW", "B_RET") and reads == 0, (mix, when, pid, value, stop)
            for pid in (383, 517, 100):                                       # no such block in the build: as stock
                stop, text, reads = fl.title("A", pid, 1)
                assert stop == "NON_IR" and text == TITLE_MODEL[:-1] and reads == 0, (mix, when, pid, stop, text)
            assert fl.rd(NS.SB, NS.SB_LEN) == sb0 and fl.rd(NS.TITLE, NS.TITLE_LEN) == cache0, (mix, when)
            no_card_write(fl, (mix, when))
            print(f"    {mix or 'none'}, {when}: titles {sorted(shown)}")


def test_meter_places():
    """The DSP meter stays at Look A's prebuilt place in the store's builds (stage_store.meter_pin): 0x1001f484 with
    NAM Pedal (after the IR title), 0x1001f82c without it (after the title and the screen mirror); the build's
    live.json names it, and Look A has a boot code for its dm_cfg. A title that grows past the place stops the build."""
    import stage_store as SS
    for mix, at in (("MC", 0x1001F82C), ("PMC", 0x1001F484), ("MLCI", 0x1001F82C), ("PMNLCI", 0x1001F484),
                    ("SMC", 0x1001F82C)):
        live = json.load(open(image(mix) + ".live.json"))
        assert int(live["meter"], 16) == at == SS.METER_AT["P" in mix], (mix, live["meter"])
        assert at in SS.meter_places(), mix
    assert SS.meter_pin(0x1001F480, True, True) == bytes(4) and SS.meter_pin(0x1001F82C, True, False) == b""
    assert SS.meter_pin(0x1001F500, False, True) == b""
    for at, pedal in ((0x1001F488, True), (0x1001F830, False)):
        try:
            SS.meter_pin(at, True, pedal)
        except AssertionError as e:
            assert "past its place" in str(e)
        else:
            raise AssertionError(f"meter_pin({at:#x}) did not stop")


def test_stage_store_refusals():
    """stage_store stops what a build without NAM Full must not have: AFB; the store's debug ops in a release
    (NAM_STORE_DEBUG with NAM_RELEASE); a store that is not the lite store with its core and title, or whose Lite
    kernels do not read the pool; NAM_STORE_CMD without the tables in SDRAM; a boot hook whose 8 bytes a branch of
    segment 2 lands inside (patch_boot, as NAM Full's fn6c_check_boot_site); a meter that cannot keep its place (the
    message names the overshoot and says no build with the meter can build)."""
    import stage_store as SS
    base = dict(STORE_ENV)
    assert SS.switches(True, base)["cmd"] and SS.switches(True, DEBUG_ENV)["debug"]
    for env, say in ((dict(base, NAM_AFB="1"), "NAM_AFB=1 needs NAM_FULL=1"),
                     (dict(base, NAM_STORE_DEBUG="1"), "NAM_STORE_DEBUG is refused in a release build"),
                     *(({k: v for k, v in base.items() if k != miss}, miss + "=1") for miss in SS.NEEDS)):
        try:
            SS.switches(True, env)
            SS.rule(env)
        except AssertionError as e:
            assert say in str(e), (say, e)
        else:
            raise AssertionError(f"{say}: not refused")
    try:
        SS.switches(False, base)
    except AssertionError as e:
        assert "NAM_TABLES_SDRAM=1" in str(e)
    else:
        raise AssertionError("NAM_STORE_CMD without the tables in SDRAM was not refused")

    class Img:                                  # segment 2 only: zeros, a halfword at BOOT_SITE - 8 (b #+6: targets site + 2)
        def __init__(self, hw):
            self.d2, self.b, self.out = A.BOOT_SITE - 0x40, bytearray(0x100), []
            self.segs = [None, None, [0, 0, len(self.b), self.d2, 0]]
            struct.pack_into("<H", self.b, 0x40 - 8, hw)

        def wr(self, va, data):
            self.out.append((va, data))

    st = {"entries": {"host_boot": 0x10013A6D}}
    stock = (SS.nam_store.check_stock, SS.nam_afb.check_host_stock, SS.nam_title.check_stock)
    SS.nam_store.check_stock = SS.nam_afb.check_host_stock = SS.nam_title.check_stock = lambda im: None   # (the image build's)
    try:
        for hw, target in ((0xE003, A.BOOT_SITE + 2), (0xE004, A.BOOT_SITE + 4), (0xE005, A.BOOT_SITE + 6)):
            im = Img(hw)
            try:
                SS.patch_boot(im, st)
            except AssertionError as e:
                assert "a branch lands inside the boot site" in str(e) and hex(target) in str(e), (hw, e)
            else:
                raise AssertionError(f"a branch to {target:#x} was not found")
            assert im.out == [], "patch_boot wrote after a failed scan"
        for hw in (0xE002, 0xE006, 0x0000):     # to the site itself, to its end, no branch: fine
            im = Img(hw)
            SS.patch_boot(im, st)
            assert im.out == [(A.BOOT_SITE, A.boot_tramp(0x10013A6D))], hw
    finally:
        SS.nam_store.check_stock, SS.nam_afb.check_host_stock, SS.nam_title.check_stock = stock
    try:
        SS.meter_pin(0x1001F82C + 4, True, False)
    except AssertionError as e:
        m = str(e)
        assert "4 B past its place 0x1001f82c" in m and "every build with the DSP meter stops" in m, m
    else:
        raise AssertionError("a title past the meter's place was not refused")


def test_build_keeps_store_switches():
    """build_floor2 without --mix and without --full: the store's variables from the caller (the builder's environment:
    build_floor2.mix_env, less the metronome) with NAM_TABLES_SDRAM=1 stay in the build's environment (stage_store places the store: its
    log lines; nothing removed), and the image is the mix's; without NAM_TABLES_SDRAM they are removed as every FN6c
    switch is, and the build has no store."""
    stock = os.environ.get("HX_FLOOR_HXF")
    if not (stock and os.path.isfile(stock)):
        raise Skip("HX_FLOOR_HXF (the stock .hxf the mixes are built from) is not set")
    import hashlib
    import build_floor2 as BF
    base = {k: v for k, v in BF.mix_env("C").items() if k not in ("METRONOME", "METRO_MIX", "BROWSE")}    # (they need --mix)
    assert base["NAM_TABLES_SDRAM"] == "1" and all(base[k] == "1" for k in STORE_ENV)
    tmp = os.path.join(CACHE, f"keep.tmp{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        for tables in (True, False):
            env = RI.build_env(os.path.join(tmp, "stage"))
            env.update(base)
            if not tables:
                del env["NAM_TABLES_SDRAM"]
            r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), stock, "-o",
                                os.path.join(tmp, "k.hxf")], env=env, cwd=HERE, capture_output=True, text=True,
                               timeout=1800)
            assert r.returncode == 0 and os.path.isfile(os.path.join(tmp, "k.hxf")), \
                f"the build failed (rc {r.returncode}, tables {tables}):\n{r.stdout[-1500:]}\n{r.stderr[-2000:]}"
            for k in STORE_ENV:
                removed = f"build_floor2: {k}=1 removed from this build's environment" in r.stdout
                assert removed == (not tables), (k, tables, removed)
            assert ("store (no NAM Full):" in r.stdout and "store boot hook:" in r.stdout) == tables, tables
            if tables:
                md5 = [hashlib.md5(open(f, "rb").read()).hexdigest() for f in (os.path.join(tmp, "k.hxf"), image("C"))]
                assert md5[0] == md5[1], "the caller's builder environment does not build the mix's image"
            shutil.rmtree(os.path.join(tmp, "stage"), ignore_errors=True)
            os.remove(os.path.join(tmp, "k.hxf"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


IMAGE_TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v) and v not in TESTS]

if __name__ == "__main__":
    want = sys.argv[1:]
    failed = skipped = 0
    for t in TESTS + IMAGE_TESTS:
        if want and t.__name__ not in want:
            continue
        try:
            t()
            print(f"PASS {t.__name__}", flush=True)
        except Skip as e:
            skipped += 1
            print(f"SKIP {t.__name__}: {e}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{len(TESTS + IMAGE_TESTS) - failed - skipped if not want else len(want) - failed - skipped} passed, {failed} failed, "
          f"{skipped} skipped")
    sys.exit(1 if failed else 0)
