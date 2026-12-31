"""A simulated Floor on its own USB link, frame by frame: put in hx_dfu_reboot.UsbLink's place, so the real hx_ctl /
floor_poke / floor_peek / floor_emmc run on it. The commands, RAM and eMMC are floor_link_sim's.

Its stream takes 512 bytes, as the Floor's does: a request that does not fit waits for the Floor's window update.
counts: requests (by command and kind), frames each way, the waits for room, windows read, and `bulk_frames` (the data
frames of each bulk request). Faults, for the tests:
    damage(addr, data) -> data      what a store leaves in RAM
    calls_lost                      a stub called does not run (its result word stays as it is)
    die(sim) -> bool                asked before each frame from the PC: True, and the link is gone
    on_call(sim, addr)              after a call has run
    answer(status, result) -> (status, result) or None      what floor_check's command answers; None: the answer is lost
    restart()                       the RAM and the command table as after a start (the stream stays, which is harsher)
"""
import collections
import struct

import floor_cpu
import floor_link_sim as sim

ROOM = 512


class UsbFloor(sim.SimFloor):
    mtu = 512
    no_bridge = False

    def __init__(self, state=None):             # (no pipe, no thread: read() and write() are called by the tools)
        self.state = state or sim.State()
        self.hold_cmd = self.mix_cmd = self.die_after = self.die_pieces = self.held = None
        self.mixed, self.write_delay = False, 0
        self.commands, self.pokes, self.out, self.called = [], [], [], []
        self.streams, self.ptr, self.peek, self.bulk, self.write_count = {}, 0, 0, False, 0
        self.counts, self.bulk_frames = collections.Counter(), collections.Counter()
        self.damage = self.die = self.on_call = self.answer = None
        self.asked, self.later, self.waiting, self.most = 0, 0, [], 0
        self.calls_lost = self.gone = self.lost = False

    # ---- UsbLink's side
    def purge(self, seconds=1.0):
        self.out.clear()

    def close(self):
        pass

    def read(self, timeout_ms=100):
        self._alive()
        if not self.out:
            self._second(0)                     # (the tool waits: time passes)
        if not self.out:
            return b""
        self.counts["frames_in"] += 1
        self.counts["bytes_in"] += len(self.out[0])
        return self.out.pop(0)

    def write(self, data, what=""):
        import hx_dfu_reboot
        if self.die and self.die(self):
            self.gone = True
        self._alive()
        assert len(data) <= self.mtu, "a frame is one USB packet"
        self.counts["frames_out"] += 1
        self.counts["bytes_out"] += len(data)
        self._frame(hx_dfu_reboot.parse_in_transfer(data)[0])

    def _alive(self):
        import hx_dfu_reboot
        if self.gone:
            raise hx_dfu_reboot.ProtocolError("bulk OUT failed: the Floor is gone")

    # ---- the Floor's streams
    def send(self, st, flags, data=b"", syn=False):
        st["seq"] = (st["seq"] + 1) & 0xFF
        self.out.append(sim.frame(st["port"], st["host"], flags, st["seq"], ROOM + st["got"], data, syn))

    def _frame(self, m):
        if m["flags"] & sim.F_SYN:
            if self.no_bridge and m["dst"] == sim.BRIDGE_PORT & 0x3FF:
                return
            st = self.streams[m["src"]] = dict(host=m["src"], port=m["dst"], seq=0, rx=b"", got=0, frames=0, selected=False)
            self.send(st, sim.F_SYN, syn=True)
            return
        st = self.streams.get(m["src"])
        if st is None or not m["flags"] & sim.F_DATA:
            return
        st["got"] += len(m["data"])
        st["rx"] += m["data"]
        st["frames"] += 1
        svc, n = struct.unpack_from("<2xHI", st["rx"]) if len(st["rx"]) >= 8 else (0, 1 << 30)
        if len(st["rx"]) < 8 + n:
            self.counts["waits"] += 8 + n > ROOM            # (the rest does not fit before a window update)
            self.send(st, sim.F_WIN)
            return
        body, st["rx"], frames, st["frames"] = st["rx"][8:8 + n], b"", st["frames"], 0
        if not st["selected"]:
            st["selected"] = True
            self.send(st, sim.F_DATA, struct.pack("<HHIB", 0, 0, 1, svc))
            return
        self.request_frames = frames
        self.counts["requests"] += 1
        if st["port"] == sim.BRIDGE_PORT & 0x3FF and self.later:       # (the second door's work goes on beside the first's)
            assert not self.waiting, "two requests at the second door"
            self.waiting = [(self.later, st, svc, body)]
            return
        self._second(1)
        self.command(st, svc, body)
        self.counts["windows"] += self.commands[-1] == sim.CMD_FRAME

    def _second(self, more):
        """A request at the second door is done `later` requests of the first after it came, or when the tool waits."""
        if self.waiting:
            left, *request = self.waiting.pop()
            if more and left > 1:
                self.waiting = [(left - 1, *request)]
            else:
                self.command(*request)

    def poke(self, seq, params):
        if self.bulk and isinstance(params, bytes):
            self.bulk_frames[self.request_frames] += 1
        return super().poke(seq, params)

    def check(self, rid, params):
        self.asked += 1
        got = super().check(rid, params)
        got = self.answer(*got) if self.answer else got
        self.lost = got is None
        return got or (0, None)

    def reply(self, st, svc, payload, hold=False):
        if self.lost:
            self.lost = False
            return
        super().reply(st, svc, payload, hold)

    def restart(self, pattern=0x55555555):
        lo = 0x29900000 - sim.LO
        self.state.mem[lo:] = struct.pack("<I", pattern) * ((len(self.state.mem) - lo) // 4)
        table = floor_cpu.TABLE - sim.LO
        self.state.mem[table:table + 20 * 0x7C] = bytes(20 * 0x7C)
        self.bulk, self.ptr, self.peek = False, 0, 0

    def store(self, addr, data):
        super().store(addr, self.damage(addr, data) if self.damage else data)

    def call(self, addr):
        self.called.append(addr)
        if self.calls_lost and addr != sim.BULK_AT + sim.BULK_SET:
            return
        super().call(addr)
        if self.on_call:
            self.on_call(self, addr)
