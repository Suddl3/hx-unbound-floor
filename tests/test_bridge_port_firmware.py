"""NAM_BRIDGE_PORT=1 on the stock Floor file (HX_FLOOR_HXF): build the main program with the flag off and on, and run Line 6's
own code from the built image in unicorn (only the RTOS calls are stubs):
  - flag on changes only the module's region, the boot's call and the reply lock's 12 sites (plus the archive's CRCs);
  - bp_init runs stock's editor init, then builds the second server: two stream ports bound, 0x03ED and 0x03F1, and two
    server tasks (the editor's and ours, with our object and stack);
  - with HX Edit's editor stream open on 0x03ED (host 0x1001), a SYN from 0x10F0 to 0x03ED is still ignored (stock),
    and a SYN from 0x10F0 to 0x03F1 opens the bridge's port; 0x03ED keeps its remote;
  - the bridge's session (the stock session code, on our server object) refuses services 2 (librarian) and 4
    (notifications) with status 0xff, takes service 6 (editor commands) into its own buffer, and hands the command handler
    its own port; the editor's session still takes service 2 (stock's mask word is 0);
  - two editor sessions replying at once (tasks of one priority, the RTOS mutex modelled): with the flag off, stock's
    reply code gives exactly the mixed message seen live on 2026-12-07; with it on, the reply lock gives each port its
    own whole reply, for stock's replies and for a module's (the info module's 0x4f), and its windows always end.
Nothing here talks to a Floor."""
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FLOOR = ROOT / "helix-floor" / "floor"
TOOLS = ROOT / "tools"
sys.path.insert(0, str(FLOOR))
import bridge_port as bp  # noqa: E402

EDITOR, EDITOR_STACK = 0x281bb7d0, 0x281b9fd0
OBJ, BUF6, STACK = bp.BASE + 0x500, bp.BASE + 0xa10, bp.BASE + 0xc10
MGR, MGRSUB = 0x29f00000, 0x29f00100
DISPATCH, PACKET_CB, SESSION, COMMANDS = 0x2810a460, 0x2810b24c, 0x280e9b3c, 0x280ee2a8
REPLY, REPLY_AFTER_RESET, VTABLE, FLUSH, EMMC_READ = 0x280ed960, 0x280ed996, 0x2810be38, 0x2810b058, 0x1000504c
REPLY_HEAD, REGALL, REPLY_INIT, REPLY_WRITERS = 0x280ed620, 0x280ee594, 0x280ed488, 0x281c9264
PREFIX_RESET, LOCK, WIN = 0x280ed5dc, bp.BASE + 0x4b0, bp.BASE + 0x4b8
RTOS = {0x281567e0: "lock", 0x281569f8: "unlock", 0x28156cc8: "init", 0x28156a30: "cond", 0x28156770: "task_new",
        0x28156ac8: "task_start", 0x28156a68: "yield", 0x28156808: "self",
        0x10089148: "lock", 0x10089168: "unlock", 0x281569a8: "current"}   # (the RTOS's own lock / unlock: the modules')
ERRORS = {0x28109a84: "error", 0x28109ce8: "error_line"}


def run(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT,
                       env={**clean, "PYTHONUTF8": "1", **(env or {})})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    pytest.importorskip("unicorn")
    d = tmp_path_factory.mktemp("bridge_port")
    run(TOOLS / "hxf.py", "unpack", stock, d / "s0.l6ia")
    run(FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
    run(FLOOR / "stage_model.py", d / "s1.l6ia", d / "s2.l6ia", env={"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16"})
    run(FLOOR / "stage_main.py", d / "s2.l6ia", d / "off.l6ia")
    log = run(FLOOR / "stage_main.py", d / "s2.l6ia", d / "on.l6ia", env={"NAM_BRIDGE_PORT": "1"})
    assert "bridge port: " in log
    import stage_main as sm
    e0 = {n: sm.pa.get_entry_swapped(sm.pa.load_l6ia_from_any(str(d / f"{n}.l6ia"))[0], 0) for n in ("off", "on")}
    return {n: sm.Image(b) for n, b in e0.items()}


def test_flag_on_changes_only_the_module(built):
    off, on = built["off"], built["on"]
    assert len(off.b) == len(on.b) and [s[1:] for s in off.segs] == [s[1:] for s in on.segs]
    region = (on.fo(bp.REGION[0]), on.fo(bp.REGION[1] - 1) + 1)
    code, syms = bp.load()
    sites = [(bp.SITE, bp.bl(bp.SITE, bp.BASE))] + [(va, want) for va, _, want in bp.patches(syms)]
    patched = {on.fo(va) + k for va, want in sites for k in range(len(want))}
    diff = [i for i in range(len(on.b)) if on.b[i] != off.b[i]]
    outside = [i for i in diff if not (region[0] <= i < region[1] or i in patched)]
    assert len(outside) <= 16, f"{len(outside)} bytes changed outside the module: {[hex(i) for i in outside[:20]]}"
    assert on.rd(bp.BASE, len(code)) == code and all(on.rd(va, len(want)) == want for va, want in sites)
    assert off.rd(bp.SITE, 4) == bytes.fromhex("d3f77dfb")
    assert len(sites) == 13 and len(patched) == 13 * 4


class Machine:
    """The built main program in unicorn: segments 0..3, the RTOS calls as stubs, a port manager as stock's after init."""

    def __init__(self, im):
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
        from unicorn import arm_const as a
        self.a, self.uc_code = a, UC_HOOK_CODE
        mu = self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for base, size in ((0x10000000, 0x100000), (0x20000000, 0x100000), (0x28000000, 0x2000000)):
            mu.mem_map(base, size)
        for _, p, l, d, _ in im.segs:
            mu.mem_write(d, bytes(im.b[p:p + l]))
        self.log, self.reads, self.writes, self.commands = [], [], [], []
        self.ret = 0x20000100
        mu.mem_write(self.ret, b"\x70\x47")
        self.stubs = {**RTOS, **ERRORS, 0x20000200: "vt_read", 0x20000210: "vt_write", 0x20000220: "vt_other",
                      0x20000230: "free", COMMANDS: "commands", FLUSH: "flush", EMMC_READ: "emmc_read"}
        self.park = 0x20000400                                     # b . : where a stopped task waits
        mu.mem_write(self.park, bytes.fromhex("fee7"))
        self.task, self.stop, self.flushes = None, None, []
        for va in self.stubs:
            if va >= 0x20000000 and va < 0x28000000:
                mu.mem_write(va, b"\x70\x47")
        self.tasks = 0
        mu.hook_add(UC_HOOK_CODE, self.hook)
        mu.mem_write(MGR + 0x10, struct.pack("<I", MGRSUB))       # the manager, as 0x2810a4e4 leaves it
        mu.mem_write(MGR + 0x14, struct.pack("<H", 0x300))
        mu.mem_write(MGR + 0x20, b"\xff" * 32)                      # every port free
        mu.mem_write(MGR + 0x40, struct.pack("<2I", MGR + 0x40, MGR + 0x40))   # the bound-port list, empty

    def r(self, reg):
        return self.mu.reg_read(reg)

    def hook(self, uc, addr, size, _):
        name = self.stubs.get(addr & ~1)
        if not name:
            return
        a = self.a
        r0, r1, r2, r3 = (self.r(x) for x in (a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3))
        sp0 = struct.unpack("<I", self.mu.mem_read(self.r(a.UC_ARM_REG_SP), 4))[0]
        ret = 0
        if name == "task_new":
            self.tasks += 1
            ret = 0x20004000 + self.tasks
            self.log.append((name, r0, r1, r2, r3, sp0))
        elif name in ("task_start", "error", "error_line"):
            self.log.append((name, r0, r1, r2))
        elif name == "self":
            ret = 0
        elif name == "vt_read":
            if not self.reads:
                ret = 0xFFFFFFFF
            else:
                chunk = self.reads.pop(0)
                assert len(chunk) <= r2, (len(chunk), r2)
                self.mu.mem_write(r1, chunk)
                ret = len(chunk)
        elif name == "vt_write":
            self.writes.append((r0, bytes(self.mu.mem_read(r1, r2))))
            ret = r2
        elif name == "flush":
            self.flushes.append(r0)
        elif name in ("lock", "unlock") and self.task is not None:
            if not self.mutex(name, r0, addr & ~1):
                return                                              # blocked: the task stopped at the call
        elif name == "current":
            ret = self.task["tcb"] if self.task is not None else 0
        elif name == "commands":
            self.commands.append((r0, r1, r2, bytes(self.mu.mem_read(r1, r2))))
            ret = r2
        self.mu.reg_write(a.UC_ARM_REG_R0, ret & 0xFFFFFFFF)
        self.mu.reg_write(a.UC_ARM_REG_PC, self.r(a.UC_ARM_REG_LR))

    def mutex(self, name, m, addr):
        """The RTOS's recursive mutex {owner, count} for the running task; False if the task must wait (stopped)."""
        owner, count = struct.unpack("<II", self.mu.mem_read(m, 8))
        me = self.task["tcb"]
        if name == "unlock":
            assert owner == me and count, f"unlock of {m:#x} by a task that does not hold it"
            self.mu.mem_write(m, struct.pack("<II", 0 if count == 1 else owner, count - 1))
            return True
        if owner in (0, me):
            self.mu.mem_write(m, struct.pack("<II", me, count + 1))
            return True
        self.pause(addr, "wait")
        return False

    def pause(self, addr, why):
        self.task["pc"], self.stop = addr | 1, why
        self.mu.reg_write(self.a.UC_ARM_REG_PC, self.park | 1)
        self.mu.emu_stop()

    def run_tasks(self, specs):
        """Run `specs` ({fn, args, sp_args, at}) as tasks of one priority: each runs until it ends, waits on a mutex
        another holds, or reaches an address in its `at` (once each: the scheduler then runs the next task, as a
        preemption would). Returns each task's result."""
        a = self.a
        ts = []
        for i, s in enumerate(specs):
            sp = 0x2007f000 - 0x4000 * i
            for j, v in enumerate(s.get("sp_args", ())):
                self.mu.mem_write(sp + 4 * j, struct.pack("<I", v))
            for reg, v in zip((a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3), s["args"]):
                self.mu.reg_write(reg, v)
            self.mu.reg_write(a.UC_ARM_REG_SP, sp)
            self.mu.reg_write(a.UC_ARM_REG_LR, self.ret | 1)
            ts.append(dict(pc=s["fn"] | 1, at=set(s.get("at", ())), ctx=self.mu.context_save(), done=False, result=None,
                           tcb=bp.TASKS + 0x30 * (i + 1)))
        h = self.mu.hook_add(self.uc_code, self.preempt)
        try:
            i, idle = 0, 0
            while not all(t["done"] for t in ts):
                t = ts[i % len(ts)]
                i += 1
                if t["done"]:
                    continue
                self.task, self.stop = t, None
                self.mu.context_restore(t["ctx"])
                self.mu.emu_start(t["pc"], self.ret, count=5_000_000)
                if self.stop is None:
                    t["done"], t["result"] = True, self.r(a.UC_ARM_REG_R0)
                    idle = 0
                else:
                    t["ctx"] = self.mu.context_save()
                    idle = idle + 1 if self.stop == "wait" else 0
                    assert idle <= len(ts), "every task waits: a deadlock"
        finally:
            self.mu.hook_del(h)
            self.task = None
        return [t["result"] for t in ts]

    def preempt(self, uc, addr, size, _):
        t = self.task
        if t is not None and addr in t["at"]:
            t["at"].discard(addr)
            self.pause(addr, "preempted")

    def call(self, fn, *args, sp_args=()):
        a = self.a
        sp = 0x2007f000
        for i, v in enumerate(sp_args):
            self.mu.mem_write(sp + 4 * i, struct.pack("<I", v))
        for reg, v in zip((a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3), args):
            self.mu.reg_write(reg, v)
        self.mu.reg_write(a.UC_ARM_REG_SP, sp)
        self.mu.reg_write(a.UC_ARM_REG_LR, self.ret | 1)
        self.mu.emu_start(fn | 1, self.ret, count=5_000_000)
        return self.r(a.UC_ARM_REG_R0)

    def u32(self, va):
        return struct.unpack("<I", self.mu.mem_read(va, 4))[0]

    def u16(self, va):
        return struct.unpack("<H", self.mu.mem_read(va, 2))[0]

    def deliver(self, src, dst, flags=0x01, seq=0):
        """One SYN frame through the manager's dispatch, as the router hands it over."""
        pkt, iov, data = 0x20010000, 0x20010100, 0x20010200
        body = struct.pack("<II", flags << 24 | seq << 8, 0x1000)
        fr = struct.pack("<III", 2 << 28 | 2 << 26 | (len(body) + 4), src | dst << 16, 0x200 << 16) + body
        self.mu.mem_write(data, fr)
        self.mu.mem_write(iov, struct.pack("<II", data, len(fr)))
        self.mu.mem_write(pkt, bytes(0x48))
        self.mu.mem_write(pkt + 8, struct.pack("<II", 0x20000230 | 1, 0))
        self.mu.mem_write(pkt + 0x10, struct.pack("<II", len(fr), iov))
        return self.call(DISPATCH, MGR, pkt)


@pytest.fixture()
def machine(built):
    m = Machine(built["on"])
    assert m.call(bp.BASE, MGR) == 0
    return m


def port_no(m, server):
    return m.u16(server + 8 + 0x14 + 0x14)


def test_init_builds_both_servers(machine):
    m = machine
    tasks = [x for x in m.log if x[0] == "task_new"]
    assert [(t[1], t[2], t[3], t[4], t[5]) for t in tasks] == [
        (0x280e9e11, 0x19, EDITOR_STACK, 0x1800, EDITOR), (0x280e9e11, 0x19, STACK, 0x1800, OBJ)]
    assert [x[0] for x in m.log if x[0].startswith("error")] == []
    assert m.u32(bp.STATE) == 1 and m.u32(bp.STATE + 8) == bp.TASK_SLOTS   # (the stubs leave the table empty)
    assert (port_no(m, EDITOR), port_no(m, OBJ)) == (0x3ed, 0x3f1)
    assert m.mu.mem_read(0x281b9fcc, 1)[0] == 1                 # the editor's started flag, set by stock's init only
    assert m.u32(OBJ + 0x4fc) == bp.BASE + 0x400 and m.u32(EDITOR + 0x4fc) == bp.SERVICE_TABLE
    assert (m.u32(OBJ + 0x1e8), m.u32(EDITOR + 0x1e8)) == (bp.MASK, 0)


def test_syn_to_the_bridge_port(machine):
    m = machine
    ed, br = EDITOR + 8, OBJ + 8
    m.deliver(0x1001, 0x03ed)
    assert m.u16(ed + 0x1a8) == 0x1001 and m.u16(br + 0x1a8) == 0
    m.mu.mem_write(ed + 0x1bc, struct.pack("<I", 3))           # HX Edit's stream open (accept done)
    m.deliver(0x10F0, 0x03ed)
    assert m.u16(ed + 0x1a8) == 0x1001 and m.u32(ed + 0x1bc) == 3, "stock: a second SYN to 0x03ED is ignored"
    before = m.u32(br + 0x1bc)
    m.deliver(0x10F0, 0x03f1)
    assert m.u16(br + 0x1a8) == 0x10F0 and m.u32(br + 0x1bc) != before, "the bridge port did not take the SYN"
    assert m.u16(ed + 0x1a8) == 0x1001 and m.u32(ed + 0x1bc) == 3


def session(m, server, service, frames=()):
    """The stock session (0x280e9b3c) on `server`, its port's reads and writes through a fake stream vtable: the
    select message for `service`, then `frames` (type 1 messages). Returns the writes and the command handler's calls."""
    vt = 0x20000300
    m.mu.mem_write(vt, struct.pack("<4I", 0x20000200 | 1, 0x20000210 | 1, 0x20000220 | 1, 0x20000220 | 1))
    m.mu.mem_write(server + 8, struct.pack("<I", vt))
    m.reads = [struct.pack("<HHI", 1, service, 1), bytes([service])]     # {u16 1, u16 svc, u32 len} + body
    for f in frames:
        m.reads += [struct.pack("<HHI", 1, service, len(f)), f]
    m.writes, m.commands = [], []
    m.call(SESSION, server + 8, server)
    return m.writes, m.commands


def test_bridge_session_takes_only_editor_commands(machine):
    m = machine
    for svc in (2, 4, 1, 3, 5):
        writes, cmds = session(m, OBJ, svc, [b"\x01\x02\x03"])
        assert cmds == [] and any(w[1] == b"\xff" for w in writes), (svc, writes)
    msg = bytes(range(0x20, 0x40))
    writes, cmds = session(m, OBJ, 6, [msg])
    assert not any(w[1] == b"\xff" for w in writes)
    assert [(c[0], c[1], c[3]) for c in cmds] == [(OBJ + 8, BUF6, msg)], cmds
    stock6 = bp.SERVICES[6][2]
    assert bytes(m.mu.mem_read(stock6, len(msg))) != msg, "the editor's service 6 buffer was written"


def test_editor_session_unchanged(machine):
    m = machine
    msg = b"\x81\xa1x\x01"
    writes, cmds = session(m, EDITOR, 2, [msg])
    assert [(c[0], c[1], c[3]) for c in cmds] == [(EDITOR + 8, bp.SERVICES[2][2], msg)], cmds
    writes, cmds = session(m, EDITOR, 6, [msg])
    assert [(c[0], c[1], c[3]) for c in cmds] == [(EDITOR + 8, bp.SERVICES[6][2], msg)], cmds


# ---- two sessions replying at once (the live mix of 2026-12-07) --------------------------------------------------
# Stock builds every service-6 reply's head ({0x66: seq, 0x67: status, 0x68: ...}) in one static buffer, 0x281c919c,
# counted by the word 0x281c9120: the reply functions (0x280ed960 and its kin) empty it, encode into it, then lock their
# own port and write it. With two editor sessions, a reply built in one task while another task is between its empty
# and its write appends to the other's head. Live, the bridge's reply to 0x50 seq 0x1400 came back as
# 83 66 cd 04 0f 67 00 68 | 83 66 cd 14 00 67 00 68 00 (header length 17): HX Edit's head (seq 0x040f) and then ours.

LIVE_MIX = bytes.fromhex("8366cd040f670068" "8366cd1400670068" "00")
SCRATCH = 0x20020000


def reply_vtable(m):
    """A port vtable whose reads and writes are the harness's, and whose flush is the image's own entry."""
    vt = 0x20000340
    m.mu.mem_write(vt, struct.pack("<4I", 0x20000200 | 1, 0x20000210 | 1, 0x20000220 | 1, m.u32(VTABLE + 12)))
    return vt


def editor_port(m, server):
    """`server` as a session on service 6 leaves it: the reply vtable on its stream, 6 in +0x508. (The reply buffers'
    init, which the boot runs, first.)"""
    if not m.u32(REPLY_WRITERS + 4):
        m.call(REPLY_INIT)
    m.mu.mem_write(server + 8, struct.pack("<I", reply_vtable(m)))
    m.mu.mem_write(server + 0x508, struct.pack("<H", 6))
    return server + 8


def messages(m, port):
    """The editor messages written to `port`: [(service, header length, body as sent)]."""
    data = b"".join(d for p, d in m.writes if p == port)
    out = []
    while data:
        _, svc, n = struct.unpack_from("<HHI", data)
        out.append((svc, n, data[8:8 + n]))
        data = data[8 + n:]
    return out


def two_replies(m, ours, hx_edit, at=(REPLY_AFTER_RESET,)):
    """The bridge's reply to 0x50 seq 0x1400 ({0x66: 0x1400, 0x67: 0, 0x68: 0}) on `ours`, stopped (as a preemption
    would) right after it emptied the head buffer; HX Edit's reply to 0x17 seq 0x040f on `hx_edit` runs meanwhile."""
    m.mu.mem_write(SCRATCH, b"\x00\x81\xa1x\x01")
    m.writes, m.flushes = [], []
    m.run_tasks([dict(fn=REPLY, args=(ours, 0x1400, 0, SCRATCH), sp_args=(1,), at=at),
             dict(fn=REPLY, args=(hx_edit, 0x040f, 0, SCRATCH + 1), sp_args=(4,))])
    return messages(m, ours), messages(m, hx_edit)


def test_stock_reply_race_reproduces_the_live_mix(built):
    """Line 6's reply code, flag off: two editor ports replying at once give exactly the bytes seen live."""
    m = Machine(built["off"])
    fake = 0x29f10000                                           # a second server object, as bp_init's
    ours, hx = editor_port(m, fake), editor_port(m, EDITOR)
    got_ours, got_hx = two_replies(m, ours, hx)
    assert got_hx == [(6, 12, bytes.fromhex("8366cd040f670068") + b"\x81\xa1x\x01")]
    assert got_ours == [(6, 17, LIVE_MIX)]


def test_two_sessions_reply_at_once(machine):
    """The flag on: the bridge's reply and HX Edit's, interleaved as live, each come back whole with its own seq."""
    m = machine
    ours, hx = editor_port(m, OBJ), editor_port(m, EDITOR)
    got_ours, got_hx = two_replies(m, ours, hx)
    assert got_hx == [(6, 12, bytes.fromhex("8366cd040f670068") + b"\x81\xa1x\x01")]
    assert got_ours == [(6, 9, bytes.fromhex("8366cd1400670068") + b"\x00")]
    assert lock_free(m) and m.u32(bp.STATE + 12) == 2                 # one take per reply
    # the other way round: HX Edit's reply stopped after its reset, the bridge's meanwhile
    m.mu.mem_write(bp.STATE + 12, bytes(4))
    m.mu.mem_write(SCRATCH, b"\x00\x81\xa1x\x01")
    m.writes = []
    m.run_tasks([dict(fn=REPLY, args=(hx, 0x040f, 0, SCRATCH + 1), sp_args=(4,), at=(REPLY_AFTER_RESET,)),
                 dict(fn=REPLY, args=(ours, 0x1400, 0, SCRATCH), sp_args=(1,))])
    assert messages(m, hx) == [(6, 12, bytes.fromhex("8366cd040f670068") + b"\x81\xa1x\x01")]
    assert messages(m, ours) == [(6, 9, bytes.fromhex("8366cd1400670068") + b"\x00")]
    assert lock_free(m) and m.u32(bp.STATE + 12) == 2


def lock_free(m):
    """The reply lock is free and holds no window."""
    return m.mu.mem_read(LOCK, 8) == bytes(8) and m.u32(WIN) == 0


def test_other_services_skip_the_lock(machine):
    """A reply on another service (the librarian's, 2) runs stock's code without the reply lock."""
    m = machine
    port = editor_port(m, OBJ)
    m.mu.mem_write(OBJ + 0x508, struct.pack("<H", 2))
    m.mu.mem_write(SCRATCH, b"\x00")
    m.writes = []
    m.run_tasks([dict(fn=REPLY, args=(port, 7, 0, SCRATCH), sp_args=(1,))])
    assert messages(m, port) == [(2, 9, bytes.fromhex("8366cd0007670068") + b"\x00")]
    assert m.u32(bp.STATE + 12) == 0 and lock_free(m)


def test_window_ends_at_flush_or_port_unlock(machine):
    """PREFIX_RESET takes the lock for its caller (a window); another task's flush leaves it; the caller's flush ends
    it, and so does the port unlock of the two stock users (bp_unlock_end) on their error paths, which skip the flush."""
    m = machine
    syms = bp.load()[1]
    port = editor_port(m, OBJ)
    flush, unlock_end = bp.BASE + syms["bp_flush"], bp.BASE + syms["bp_unlock_end"]
    one, two = dict(tcb=bp.TASKS + 0x30), dict(tcb=bp.TASKS + 0x60)
    assert m.u32(VTABLE + 12) == flush | 1                          # every stream port's flush goes through bp_flush
    try:
        m.task = one
        m.call(PREFIX_RESET, 6)
        assert struct.unpack("<II", m.mu.mem_read(LOCK, 8)) == (one["tcb"], 1) and m.u32(WIN) == 1
        m.call(PREFIX_RESET, 2)                                     # (other services: no window)
        assert m.u32(WIN) == 1
        m.task = two
        m.flushes = []
        m.call(flush, port, 0)
        assert m.flushes == [port] and m.u32(WIN) == 1, "another task's flush ended the window"
        m.task = one
        m.call(flush, port, 0)
        assert lock_free(m)
        m.call(PREFIX_RESET, 6)                                     # an error path: no flush, then the port unlock
        m.call(0x281567e0, OBJ)
        m.call(unlock_end, OBJ)
        assert lock_free(m) and m.mu.mem_read(OBJ, 8) == bytes(8)
    finally:
        m.task = None


def ui_cmd(m):
    """The editor info module's 0x4f handler in the built image (it owns the trampoline at REGALL)."""
    import unbound_info
    syms = unbound_info.load()[1]
    assert m.mu.mem_read(REGALL, 4) == bytes.fromhex("5ff800f0")
    return (m.u32(REGALL + 4) & ~1) - syms["ui_regall"] + syms["ui_cmd"]


def test_module_reply_and_stock_reply_at_once(machine):
    """Our modules build their replies in the same head buffer (PREFIX_RESET, REPLY_HEAD, ...): the bridge's 0x4f (the
    info module's ui_cmd), stopped between emptying the head and writing it, while HX Edit's stock reply runs."""
    m = machine
    ours, hx = editor_port(m, OBJ), editor_port(m, EDITOR)
    req = SCRATCH + 0x100
    m.mu.mem_write(req + 0xc, struct.pack("<H", 0x1401))
    m.mu.mem_write(SCRATCH, b"\x80")
    m.writes, m.flushes = [], []
    m.run_tasks([dict(fn=ui_cmd(m), args=(ours, req), at=(REPLY_HEAD,)),
             dict(fn=REPLY, args=(hx, 0x040f, 0, SCRATCH), sp_args=(1,))])
    assert messages(m, hx) == [(6, 9, bytes.fromhex("8366cd040f670068") + b"\x80")]
    (svc, n, body), = messages(m, ours)
    assert body[:8] == bytes.fromhex("8366cd1401670068"), body[:20].hex()
    assert svc == 6 and n == len(body) and body[8] & 0xf0 == 0x80     # the info map right after our head
    assert lock_free(m)
