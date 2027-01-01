"""A simulated Floor behind HX Edit Unbound's link bridge pipe, for the Floor tools' bridge mode (helix-floor/floor/auto/hx
hx_link.py). No USB, no Floor: a thread listens where the proxy's pipe would be (a Windows named pipe, or an AF_UNIX
socket on Linux) and plays the Floor's side of the bridge's stream, one transport frame per message each way, as the
proxy WinUSB.dll hands them over (hx-edit-unbound src/link_bridge/winusb_proxy.c).

    bridge_port=True    a Floor built with NAM_BRIDGE_PORT=1: port 0x03F1 answers a SYN, the service select (6 only),
                        and the editor commands the tools send: 0x17, 0x4f (identify), 0x50 (the HX Unbound poke and
                        peek: m4/floor_mirror.s fm_peekset, with m4/live_bulk.s once enabled) and 0x52 (a screen
                        mirror frame: the peek window's 768,000 bytes)
    bridge_port=False   a Floor without the port: 0x03F1 stays silent

All the while it sends frames that are not the bridge's: HX Edit's editor stream (0x03ED -> 0x1001), another bridge
host's (0x03F1 -> 0x10F1) and a non-stream message, some in the same message order as a bridge reply.

The Floor's RAM and eMMC are a state object's (mem: bytearray from 0x28000000, emmc: {sector: 512 bytes}, put, sectors,
reply() for 0x4f, writes): test_floor_manifest.Floor's, so a send can stop on the bridge and go on over its USB stand-in.
The stub calls run as test_floor_manifest's Poke.call runs them: the firmware's eMMC read or write, by the stub's literals.
"""
import os
import struct
import tempfile
import threading
import time
import uuid

import msgpack

import floor_cpu

LO = 0x28000000
BRIDGE_PORT = 0x03F1
BRIDGE_HOSTS = range(0x10F0, 0x10F4)
F_SYN, F_FIN, F_DATA, F_WIN, F_HB = 0x01, 0x02, 0x04, 0x08, 0x10
MTU = 512
CMD_CURRENT, CMD_IDENTIFY, CMD_PEEK, CMD_FRAME, CMD_CHECK = 0x17, 0x4F, 0x50, 0x52, 0x1D
BULK_AT, BULK_SET = 0x29F00D00, 132         # floor_poke.BULK_AT, BULK_SET
READ, WRITE = 0x1000504D, 0x10005195        # floor_emmc.READ, WRITE
PENDING = 0x7FFFFFFF                        # floor_emmc.PENDING
# floor_emmc.CHAIN (a link of write_many's chain: literals buffer, sector, count, fn, result, gate, PENDING from byte
# 28) and floor_emmc.SAME (the chain's check): copied, so the sim runs what the tool sends, not what the tool says
CHAIN = struct.pack("<14H", 0xB510, 0x490B, 0x6808, 0x4A0B, 0x4290, 0xD206, 0x4803, 0x4904, 0x4A04, 0x4B05, 0x4798,
                    0x4905, 0x6008, 0xBD10)
SAME = struct.pack("<14H", 0xB510, 0x6803, 0x680C, 0x42A3, 0xD105, 0x3004, 0x3104, 0x3A04, 0xD1F7, 0x2000, 0xBD10,
                   0x2001, 0x4240, 0xBD10)


def done(count):
    """What READ / WRITE return on success on the Floor: READ gave 512 for one sector (2026-12-09, a dump of the first
    chain), not the 0 the sims had returned; 512 a sector is the guess for more, and WRITE is assumed the same. Any
    value >= 0 is a success to the tools: a sim returning 0 hid the chain's == 0 gate."""
    return 512 * count
LOOK_A = (0x29F60000, 0x29FA0000)
FRAME_ROWS, FRAME_W = 480, 800


class State:
    """The Floor's RAM and eMMC, when a test needs no more (test_floor_manifest.Floor has the same shape)."""

    def __init__(self):
        self.mem = bytearray(0x2000000)
        self.emmc = {}
        self.writes = []
        self.fail = {}                          # sector -> the error a write there gives (tests)
        self.paints = []                        # the paints asked (run_paint)

    def sectors(self, s, n):
        return b"".join(self.emmc.get(s + k, bytes(512)) for k in range(n))

    def put(self, s, data):
        for k in range(len(data) // 512):
            self.emmc[s + k] = bytes(data[512 * k:512 * (k + 1)])

    def reply(self):
        return {b"fmt": 1, b"ver": 1, b"feat": [b"sim"]}


# floor_look.py's paint request (--paint): copied, as CHAIN is
PAINT_STUB, INVALIDATE_ALL = 0x29F02400, 0x2808A0AD
PAINT_CODE = struct.pack("<4HI", 0x2001, 0x2100, 0x4B00, 0x4718, 0x2808A061)


def run_paint(state, addr):
    """A call that asks for a paint: INVALIDATE_ALL straight, or the "layer" stub, which must be in place byte for byte
    (a call into anything else there would run whatever it holds). Recorded in state.paints. -> handled."""
    if addr == INVALIDATE_ALL:
        how = "all"
    elif addr == PAINT_STUB:
        assert bytes(state.mem[addr - LO:addr - LO + len(PAINT_CODE)]) == PAINT_CODE, "a call into a paint stub not there"
        how = "layer"
    else:
        return False
    if not hasattr(state, "paints"):
        state.paints = []
    state.paints.append(how)
    if getattr(state, "focus", None):
        state.focus.paint(state)
    return True


class Focus:
    """The Focus module of a firmware (state.focus; without it the RAM where it would be is zeros): its bytes, and what its
    words make it do at a paint. m4/focus_emmc.s itself runs in helix-floor/floor/test_focus_emmc.py."""

    def __init__(self, view=True):
        import floor_refresh
        import focus_emmc
        self.w, self.view = floor_refresh, view            # view: Focus View is on, else the chain with its icons
        self.code = bytearray(focus_emmc.load())
        self.code[0x62C:0x630] = b"\1\2\3\4"            # (a build changes it from here on)

    def paint(self, state):
        import bg_store
        ram = lambda at, sector, n: state.mem.__setitem__(slice(at - LO, at - LO + n * 512), state.sectors(sector, n))
        at, store, magic, n, base = ((self.w.FE_STATE, 0x400000, b"HXPC", 12, 0x29900000) if self.view else
                                     (self.w.FI_STATE, 0x440000, b"HXPI", 10, 0x29A00000))
        if not struct.unpack_from("<I", self.code, at)[0]:
            ram(base, store, n)
            struct.pack_into("<I", self.code, at, 1 if state.sectors(store, 1)[:4] == magic else 2)
        if self.view and not struct.unpack_from("<I", self.code, self.w.FE_STATE + 12)[0]:
            ram(0x29902000, bg_store.STORED_SEC, 2)
            struct.pack_into("<I", self.code, self.w.FE_STATE + 12, 1)


def on_chip(state, addr, n):
    """(the bytes of the Focus module's RAM, where addr is in them)"""
    import focus_emmc
    focus = getattr(state, "focus", None)
    if getattr(state, "namlist", None) and floor_cpu.CHIP <= addr and addr + n <= floor_cpu.CHIP_END:
        state.namlist.tick()
        return floor_cpu.of(state).mu.mem_read(addr, n), 0
    code = focus.code if focus else bytearray(len(focus_emmc.load()))
    assert focus_emmc.VA <= addr and addr + n <= focus_emmc.VA + len(code), hex(addr)
    return code, addr - focus_emmc.VA


class NamList:
    """The NAM list of a firmware (state.namlist; without it zeros are where its module would be): m4/amp_list.bin itself, run
    by floor_cpu over the name cache and the folder in the stand-in's RAM and the kinds on its card. tick(): its next UI tick."""
    BASE, ANCHORS, ITEMS, NAMES = 0x10014000, 0x28020000, 0x28040000, 0x28040000 + 133 * 48
    PIDS = (380, 383, 768, 516, 572)
    STARTED, HOME, MODELS = 0x28185321, 0x2818C21C, 0x28175358
    TITLE, SB = 0x29FF6000, 0x29FC0000

    def __init__(self, state, names):
        import amp_list
        self.al, self.state, self.busy, self.reads, self.on_tick, self.fails = amp_list, state, 0, 0, None, False
        code, syms = amp_list.load()
        at = {pid: self.ANCHORS + 48 * k for k, pid in enumerate(self.PIDS)}
        code = amp_list.with_data(code, syms, self.BASE, self.ITEMS, self.ANCHORS, len(at), 0, 0, 0,
                                  [at[pid] for pid in amp_list.ANCHOR_PIDS], self.NAMES)
        self.data, self.syms, self.cpu = self.BASE + syms["al_data"], syms, floor_cpu.of(state)
        self.cpu.mu.mem_write(self.BASE, code)
        for pid, a in at.items():
            state.mem[a - LO:a - LO + 48] = struct.pack("<12xH34x", pid)
        self.put(amp_list.ASSIGN_WORD, self.BASE + syms["al_assign"] | 1)
        self.put(amp_list.FOLDER_PTR, self.ANCHORS)
        self.put(amp_list.FOLDER_CNT, len(at))
        self.put(self.SB, 0x43364E46)
        self.put(self.SB + 0x5C, 1)
        self.put(self.HOME, 1)
        state.mem[self.STARTED - LO] = 1
        for n in range(1, 129):
            self.name(n, names.get(n))
        self.cpu.more.update({0x28156C90: self._try, 0x281569F8: lambda *r: 0})
        self.cpu.more[floor_cpu.READ] = self._read

    def put(self, addr, value):
        struct.pack_into("<I", self.state.mem, addr - LO, value)

    def get(self, addr):
        return struct.unpack_from("<I", self.state.mem, addr - LO)[0]

    def word(self, name):
        return struct.unpack("<I", self.cpu.mu.mem_read(self.data + self.al.D[name], 4))[0]

    def name(self, n, name):
        """The name cache's entry: an A2 Lite capture, or an empty number (None)."""
        w = 0x4E << 24 | 1 << 8 | (1 | 1 << 2 if name else 0)
        at = self.TITLE - LO + 64 * (n - 1)
        self.state.mem[at:at + 64] = struct.pack("<I60s", w, (name or "").encode())

    def _try(self, *_):
        self.busy -= self.busy > 0
        return -1 if self.busy else 0

    def _read(self, to, sector, n):
        if to != self.al.KBUF:                          # (not the list's: floor_check's)
            return None
        assert (sector, n) == (self.al.ICON_STORE, self.al.KSECS)
        self.reads += 1
        if self.fails:
            return -5
        self.put_bytes(to, self.state.sectors(sector, n))
        return 512 * n

    def put_bytes(self, addr, data):
        self.state.mem[addr - LO:addr - LO + len(data)] = data

    def tick(self):
        if self.on_tick:
            self.on_tick(self)
        self.cpu.run(self.BASE + self.syms["al_tick"])

    def listed(self):
        """[(store number, group)] of the folder's captures, then how many block types come after them."""
        ptr, n = self.get(self.al.FOLDER_PTR), self.get(self.al.FOLDER_CNT)
        items = [bytes(self.state.mem[ptr - LO + 48 * k:][:48]) for k in range(n)]
        mine = [(i[0x29], i[self.al.KIND_AT]) for i in items if tuple(i[0x2A:0x2C]) == self.al.TAG]
        return mine, len(items) - len(mine)


PATCH = 0x29F02100


def run_patch(state, addr):
    """floor_poke.patch_atomic's stub: cpsid i, a store a word, cpsie i, bx lr, then the address and the words. -> handled."""
    if addr != PATCH:
        return False
    half = struct.unpack_from("<16H", state.mem, addr - LO)
    n = (half.index(0xB662) - 2) // 2
    assert half[0] == 0xB672 and half[2 * n + 3] == 0x4770
    pool = (2 * (2 * n + 4) + 3) & ~3
    to, *words = struct.unpack_from(f"<{n + 1}I", state.mem, addr - LO + pool)
    code, at = on_chip(state, to, 4 * n)
    struct.pack_into(f"<{n}I", code, at, *words)
    return True


COPY, COPY_CODE = 0x29F02180, bytes.fromhex("05480649064a08c908c09142fbd3012005490860704700bf")


def run_copy(state, addr):
    """floor_emmc.read_many's copy of SDRAM into its buffer (copy_stub), which must be in place byte for byte. -> handled."""
    if addr != COPY:
        return False
    mem = state.mem
    assert bytes(mem[addr - LO:addr - LO + 24]) == COPY_CODE, "a call into a copy stub not there"
    buf, start, end, _, result = struct.unpack_from("<5I", mem, addr - LO + 24)
    assert start < end and (0x29F20000 <= buf and buf + end - start <= LOOK_A[0] or 0x29F02040 <= buf and buf + end - start
                            <= 0x29F02080), "a copy over Look A"          # (floor_emmc.BUF; its result words)
    if start >= LO:
        got = mem[start - LO:end - LO]
    else:
        code, at = on_chip(state, start, end - start)
        got = code[at:at + end - start]
    mem[buf - LO:buf - LO + end - start] = got
    struct.pack_into("<i", mem, result - LO, 1)
    return True


def is_link(mem, addr):
    return bytes(mem[addr - LO:addr - LO + len(CHAIN)]) == CHAIN


def run_link(state, addr):
    """A link of floor_emmc.write_many's chain on a Floor state (mem from LO, sectors(), put(), writes, and fail: sector
    -> the error a write there gives): nothing unless its gate word is a success (0 <= word < PENDING: the link's
    unsigned compare); then READ, WRITE or the check (0 equal, -1 not)."""
    mem = state.mem
    buf, sector, count, fn, result, gate = struct.unpack_from("<6I", mem, addr - LO + len(CHAIN))
    if not 0 <= struct.unpack_from("<i", mem, gate - LO)[0] < PENDING:
        return
    if fn == READ:
        assert 0x29F20000 <= buf and buf + count * 512 <= LOOK_A[0], "a transfer over Look A"
        mem[buf - LO:buf - LO + count * 512] = state.sectors(sector, count)
        res = done(count)
    elif fn == WRITE:
        assert 0x29F20000 <= buf and buf + count * 512 <= LOOK_A[0], "a transfer over Look A"
        assert sector >= 0x400000
        res = getattr(state, "fail", {}).get(sector, done(count))
        if res >= 0:
            state.put(sector, mem[buf - LO:buf - LO + count * 512])
            state.writes.append((sector, count))
    else:
        assert fn & 1 and bytes(mem[(fn & ~1) - LO:(fn & ~1) - LO + len(SAME)]) == SAME, "a call to %#x" % fn
        a, b, n = buf, sector, count                # (the check's literals: its two buffers and their length)
        assert n > 0 and n % 4 == 0
        res = 0 if mem[a - LO:a - LO + n] == mem[b - LO:b - LO + n] else -1
    struct.pack_into("<i", mem, result - LO, res)


def address():
    if os.name == "nt":
        return r"\\.\pipe\hxu-sim-" + uuid.uuid4().hex
    return os.path.join(tempfile.gettempdir(), "hxu-%s.sock" % uuid.uuid4().hex[:10])


def frame(src, dst, flags, seq, window, payload=b"", syn=False):
    body = (struct.pack("<I", MTU << 16) if syn else b"") + struct.pack("<II", flags << 24 | (seq & 0xFF) << 8, window) \
        + payload
    raw = struct.pack("<II", (2 if syn else 1) << 28 | 2 << 26 | len(body), src | dst << 16) + body
    return raw + b"\0" * (-len(raw) % 4)


def parse(f):
    """One transport frame -> dict(type, src, dst, flags, seq, data); flags None for a non-stream message."""
    w0, w1 = struct.unpack_from("<II", f)
    n = w0 & 0xFFFF
    body = f[8:8 + n]
    at = 4 if w0 >> 28 == 2 else 0
    out = dict(type=w0 >> 28, src=w1 & 0xFFFF, dst=w1 >> 16, flags=None, seq=None, data=b"")
    if len(body) >= at + 8:
        s0, _s1 = struct.unpack_from("<II", body, at)
        out.update(flags=s0 >> 24, seq=(s0 >> 8) & 0xFF, data=body[at + 8:])
    return out


class SimFloor:
    """The listener and the Floor's side. Records every frame from the client (frames), the time each poke request came
    and was answered (pokes: [(t_in, t_out, kind)], kind "write" | "peek"), and the commands (commands)."""

    def __init__(self, state=None, bridge_port=True, noise=True, write_delay=0.0, die_after=None, hold_cmd=None,
                 mix_cmd=None):
        from multiprocessing.connection import Listener
        self.state = state or State()
        self.bridge_port, self.noise, self.write_delay = bridge_port, noise, write_delay
        self.die_pieces = None                  # (the same after this many writes to the card)
        self.die_after = die_after              # close the pipe after this many poke writes (HX Edit closed mid-run)
        # the first reply to this command goes out without its last byte, which follows only when the client sends a
        # window update (session A's step 5, 2026-12-07: 16 of 17 bytes, and the 17th never came)
        self.hold_cmd, self.held = hold_cmd, None
        # the first reply to this command comes wrapped in a reply for HX Edit's request 0x040f, as the bridge-port
        # firmware sent one in the stress run (2026-12-07)
        self.mix_cmd, self.mixed = mix_cmd, False
        self.name = address()
        self.listener = Listener(self.name, family="AF_PIPE" if os.name == "nt" else "AF_UNIX")
        self.frames, self.commands, self.pokes = [], [], []
        self.streams = {}
        self.ptr, self.peek, self.bulk = 0, 0, False
        self.write_count = 0
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.clients = 0
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    # ---- the pipe
    def run(self):
        while not self.stop.is_set():
            try:
                conn = self.listener.accept()
            except OSError:
                return
            self.clients += 1
            try:
                self.serve(conn)
            except (OSError, EOFError):
                pass
            finally:
                conn.close()
                self.streams.clear()

    def serve(self, conn):
        self.out = []
        tick, hx_seq = time.monotonic(), 0
        while not self.stop.is_set():
            if conn.poll(0.002) and self.receive(conn) == "die":
                return
            if self.noise and time.monotonic() >= tick:
                tick = time.monotonic() + 0.005
                hx_seq += 1
                conn.send_bytes(frame(0x03ED, 0x1001, F_DATA, hx_seq, 0x1000, bytes([hx_seq & 0xFF]) * (1 + hx_seq % 40)))
                if hx_seq % 3 == 0:
                    conn.send_bytes(frame(BRIDGE_PORT, 0x10F1, F_HB, hx_seq, 0x1000))
                if hx_seq % 7 == 0:
                    conn.send_bytes(struct.pack("<II", 1 << 28 | 2 << 26 | 4, 0x03ED | 0x1001 << 16) + b"\0" * 4)
            while self.out:
                # (read while sending, as the proxy does: the client's window updates must not fill the pipe while a
                # long reply goes out, or both ends wait on each other)
                while conn.poll(0):
                    if self.receive(conn) == "die":
                        return
                conn.send_bytes(self.out.pop(0))
                if self.noise and len(self.out) % 64 == 1:          # HX Edit's frames between a reply's frames
                    hx_seq += 1
                    conn.send_bytes(frame(0x03ED, 0x1001, F_DATA, hx_seq, 0x1000, b"hx"))

    def receive(self, conn):
        data = conn.recv_bytes()
        with self.lock:
            self.frames.append(data)
        return self.handle(data)

    def close(self):
        from multiprocessing.connection import Client
        self.stop.set()
        if self.thread.is_alive():
            try:                                # (a client in, so a waiting accept returns)
                Client(self.name, family="AF_PIPE" if os.name == "nt" else "AF_UNIX").close()
            except OSError:
                pass
        self.thread.join(5)
        try:
            self.listener.close()
        except OSError:
            pass

    def bridge_frames(self):
        with self.lock:
            return [parse(f) for f in self.frames]

    # ---- the Floor's stream
    def send(self, st, flags, data=b"", syn=False):
        st["seq"] = (st["seq"] + 1) & 0xFF
        self.out.append(frame(BRIDGE_PORT, st["host"], flags, st["seq"], 0x2000 + st["consumed"], data, syn))

    def reply(self, st, svc, payload, hold=False):
        message = struct.pack("<HHI", 0, svc, len(payload)) + payload
        if hold:
            message, st["held"] = message[:-1], message[-1:]
            self.held = "holding"
        for i in range(0, len(message), MTU - 16):
            self.send(st, F_DATA, message[i:i + MTU - 16])

    def handle(self, data):
        m = parse(data)
        assert m["src"] in BRIDGE_HOSTS, "the proxy sends nothing else to the Floor from the pipe"
        if m["flags"] is None:
            return
        if m["flags"] & F_SYN:
            if self.bridge_port and m["dst"] == BRIDGE_PORT & 0x3FF:
                st = self.streams[m["src"]] = dict(host=m["src"], seq=0, rx=b"", consumed=0, selected=False)
                self.send(st, F_SYN, syn=True)
            return
        st = self.streams.get(m["src"])
        if st is None:
            return
        if m["flags"] & F_FIN:
            del self.streams[m["src"]]
            return
        if m["flags"] & F_WIN and not m["flags"] & F_DATA and st.get("held"):
            self.send(st, F_DATA, st.pop("held"))
            self.held = "sent"
        if m["flags"] & F_DATA:
            st["rx"] += m["data"]
        while len(st["rx"]) >= 8:
            _a, svc, n = struct.unpack_from("<HHI", st["rx"])
            if len(st["rx"]) < 8 + n:
                break
            body, st["rx"] = st["rx"][8:8 + n], st["rx"][8 + n:]
            st["consumed"] += 8 + n
            if not st["selected"]:
                st["selected"] = svc == 6
                self.send(st, F_DATA, struct.pack("<HHIB", 0, 0, 1, svc))
                continue
            if self.command(st, svc, body) == "die":
                return "die"

    def command(self, st, svc, body):
        req = msgpack.unpackb(body, raw=True, strict_map_key=False)
        cmd, rid, params = req.get(0x64), req.get(0x66), req.get(0x65)
        self.commands.append(cmd)
        result, status = None, 0
        t_in = time.monotonic()
        kind = None
        if cmd == CMD_CURRENT:
            result = {0x6B: 0, 0x6C: 3, 0x6D: b"Sim"}
        elif cmd == CMD_IDENTIFY:
            try:
                result = self.state.reply()
            except Exception:                   # noqa: BLE001  (a firmware without 0x4f)
                result, status = {0x6F: 1}, 255
        elif cmd == CMD_PEEK:
            kind = self.poke(rid, params)
            result = 0
        elif cmd == CMD_FRAME and self.peek:
            off = self.peek - LO
            rows = bytes(self.state.mem[off:off + FRAME_ROWS * FRAME_W * 2])
            result = struct.pack("<4H2I", 0xF100, FRAME_W, FRAME_ROWS, FRAME_ROWS, self.peek, 0x82C) \
                + struct.pack("<30H", *[0xFFFF] * 30) + rows + bytes(12)
        elif cmd == CMD_CHECK:                  # (floor_check.py's, run as uploaded: floor_cpu)
            status, result = self.check(rid, msgpack.packb(params, use_bin_type=False))
        else:
            result, status = {0x6F: 1}, 255
        if kind == "write" and self.write_delay:
            time.sleep(self.write_delay)        # an eMMC write holding the Floor's command queue
        hold = self.hold_cmd is not None and cmd == self.hold_cmd and self.held is None
        rep = {0x66: rid, 0x67: status, 0x68: result}
        if self.mix_cmd is not None and cmd == self.mix_cmd and not self.mixed:
            self.mixed = True
            rep = {0x66: 0x040F, 0x67: 0, 0x68: rep}
        self.reply(st, svc, msgpack.packb(rep, use_bin_type=True), hold)
        if kind:
            self.pokes.append((t_in, time.monotonic(), kind))
        if kind == "write":
            self.write_count += 1
            if self.die_after is not None and self.write_count >= self.die_after:
                return "die"
        if self.die_pieces is not None and len(self.state.writes) >= self.die_pieces:
            return "die"

    def poke(self, seq, params):
        """m4/floor_mirror.s fm_peekset, with m4/live_bulk.s as 0x50's params check once set_check ran."""
        copied = self.bulk and isinstance(params, bytes)
        call = 0
        if copied:
            if seq == 1:                                # (a head: the address, and what to call then)
                (self.ptr, call), params = struct.unpack_from("<2I", params), params[8:]
            self.store(self.ptr, params)
            self.ptr += len(params)
        if call:
            assert call & 1
            self.arg = 0
            self.call(call & ~1)
        if not seq & 0x8000:
            self.peek = (seq & 0x7FFF) << 17            # (seq 0, as a bulk chunk has it: the window back to the screen)
            return "write" if copied else "peek"
        if seq & 0x4000:
            self.ptr = ((self.ptr << 14) | (seq & 0x3FFF)) & 0xFFFFFFFF
        elif not seq & 0x2000:
            self.store(self.ptr, bytes([seq & 0xFF]))
            self.ptr += 1
        else:
            self.arg = seq & 0xFF
            self.call(self.ptr)
        return "write"

    def check(self, rid, params):
        return floor_cpu.of(self.state).command(rid, params)

    def store(self, addr, data):
        if floor_cpu.CHIP <= addr and addr + len(data) <= floor_cpu.CHIP_END:
            floor_cpu.of(self.state).mu.mem_write(addr, bytes(data))
            return
        assert LO <= addr and addr + len(data) <= LO + 0x2000000, hex(addr)
        assert addr + len(data) <= LOOK_A[0] or addr >= LOOK_A[1], "a write over Look A at %#x" % addr
        self.state.mem[addr - LO:addr - LO + len(data)] = data

    def call(self, addr):
        if addr == BULK_AT + BULK_SET:
            self.bulk = True
            return
        mem = self.state.mem
        if floor_cpu.LIST <= addr < floor_cpu.LIST_END or floor_cpu.AT <= addr < floor_cpu.MODULE_END or floor_cpu.UNPACK <= addr < floor_cpu.UNPACK_END \
                or floor_cpu.CHIP <= addr < floor_cpu.CHIP_END:
            floor_cpu.of(self.state).run(addr, self.arg)
            return
        if run_paint(self.state, addr) or run_copy(self.state, addr) or run_patch(self.state, addr):
            return
        if bytes(mem[addr - LO:addr - LO + len(CHAIN)]) == CHAIN:
            return run_link(self.state, addr)
        buf, sector, count, fn, result = struct.unpack_from("<5I", mem, addr - LO + 24)
        assert 0x29F20000 <= buf and buf + count * 512 <= LOOK_A[0] or \
            fn == READ and 0x29A00000 <= buf and buf + count * 512 <= 0x29F00000, "a transfer over Look A"          # (the icons' place)
        if fn == READ and sector in getattr(self.state, "fail", {}):
            struct.pack_into("<i", mem, result - LO, self.state.fail[sector])
            return
        if fn == READ:
            mem[buf - LO:buf - LO + count * 512] = self.state.sectors(sector, count)
        else:
            assert fn == WRITE and sector >= 0x400000
            error = getattr(self.state, "fail", {}).get(sector)
            if error is not None:
                struct.pack_into("<i", mem, result - LO, error)
                return
            self.state.put(sector, mem[buf - LO:buf - LO + count * 512])
            self.state.writes.append((sector, count))
        struct.pack_into("<i", mem, result - LO, done(count))

