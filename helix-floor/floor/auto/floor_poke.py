"""Live poke: write the Helix Floor's RAM and call code there, from a build with NAM_SCREEN_MIRROR=1 whose mirror has the
poke (m4/floor_mirror.s fm_peekset, command 0x50 with bit 15 set). Nothing is stored: a restart brings back the installed
firmware. A bad write can freeze the unit until a power cycle. HX Edit must be closed, unless the link goes through
HX Edit Unbound's link bridge (hx/hx_link.py: HX_LINK).

  floor_poke.py write ADDR HEX            write the bytes HEX at ADDR
  floor_poke.py load ADDR FILE            write a file's bytes at ADDR
  floor_poke.py call ADDR [ARG]           call the Thumb code at ADDR with r0 = ARG (0..255), in the editor's task
  floor_poke.py hword ADDR V [V ...]      write 16-bit values at ADDR

One request carries one byte (a few ms each), the pointer takes three. `bulk` first uploads m4/live_bulk.bin and makes
it command 0x50's params check: then a request carries BULK_CHUNK bytes (gone at the next restart).
  floor_poke.py bulk ADDR FILE            fast write of a file at ADDR Free RAM for uploaded code: SDRAM
0x29900000..0x2a000000 still holds the boot's memory test pattern (0xaaaaaaaa / 0x55555555) after start-up.
live.json beside this tool holds the addresses of the build on the unit ({"meter": the DSP meter module's base, ...}).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "hx"))
import usb_backend  # noqa: E402,F401  (libusb on Windows: libusb-package)
import hx_ctl  # noqa: E402
import hx_link  # noqa: E402

CMD_PEEK = 0x50
# m4/live_bulk.s assembled (test_live_bulk.py): the bulk write, made command 0x50's params check at run time
BULK_BIN = bytes.fromhex(
    "10b50a688b688c891a4412f8013bc42b0cd0d92b0ad0c52b01d0da2b30d112f8013b12f8010b40ea032301e012f8013b22480168012c"
    "4ff000040bd1083b1fd41ca112f801cb01f804c00134082cf8d1d1e90014083b08d352f804cb41f804cb52f804cb41f804cbf4e70833"
    "013b04d412f801cb01f801cbf8e7016004b1a047002010bd0e48416882698a1aca2a0cd1c26a521a4c2a08d101f2b12107a21160aff2"
    "a40141f00101816070470548064901607047000000000000000000000000bc981c28c4981c28fd770f28")
BULK_SET, BULK_UNSET, BULK_PTR = 132, 172, 188
BULK_AT = 0x29f00d00             # each byte of the upload is a request that runs the bulk write active by then: other code at the
                                # same place hangs the Floor half-way. Changed code needs a place no version used (0x29f00800,
                                # 0x29f00900 and 0x29f00b00 are used)
RAM = ((0x10000000, 0x10020000), (0x10080000, 0x10092000), (0x20000000, 0x20010000), (0x28000000, 0x2A000000))
BULK_MAX = 496                  # an editor request is 512 bytes at most (longer ones are cut): 9 bytes of map + str16 header
BULK_CHUNK = 479                # the tools' chunk: the most that goes in one frame. A frame takes 496 bytes and the message is
                                # 17 more than the chunk (8 of header, 9 as above); the Floor's stream holds 512 before it must
                                # say there is room again, so at 496 every request is two frames with a wait between them.
                                # Any length and address will do for the copy (m4/live_bulk.s)
LIVE = os.environ.get("HX_LIVE_JSON") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "live.json")


def live():
    """The addresses of the image on the unit: build_floor2.py writes <out.hxf>.live.json (copy it to live.json here, or set
    HX_LIVE_JSON to it). Every address is checked against the RAM ranges, so a stale or hand-edited file cannot aim a write
    outside RAM. (Host-side only: the firmware's fm_peekset itself takes any address, there is no room left in the cave
    for a check there.)"""
    with open(LIVE) as f:
        out = {k: int(v, 0) if isinstance(v, str) and v.startswith("0x") else v for k, v in json.load(f).items()}
    for k, v in out.items():
        if isinstance(v, int):
            assert any(lo <= v < hi for lo, hi in RAM), f"{LIVE}: {k} = {v:#x} is not RAM"
    return out


def unit_pid(p):
    """The unit's USB pid as far as p knows it (Poke.unit_pid; fake tools in tests may not carry one)."""
    getter = getattr(p, "unit_pid", None)
    if callable(getter):
        return getter()
    pid = getattr(p, "pid", None)
    if isinstance(pid, int):
        return pid
    ctl = getattr(p, "ctl", None)
    for o in (ctl, getattr(ctl, "link", None), getattr(getattr(ctl, "link", None), "dev", None)):
        pid = getattr(o, "pid", None)
        if isinstance(pid, int):
            return pid
        pid = getattr(o, "idProduct", None)
        if isinstance(pid, int):
            return pid
    return hx_ctl.hxu.hx_pid()


def reject_lt_write(p, what="writing to the Floor"):
    """Refuse a write when the unit is known to be a Helix LT (0x424A): the Floor write stubs and card places have only
    been checked on a Helix Floor. An unknown unit (bridge without HX_PID) is treated as a Floor, as before."""
    if unit_pid(p) == hx_ctl.hxu.PID_HX_LT:
        raise SystemExit(f"error: {what} refused: the connected unit is a Helix LT (0e41:424a), and these Floor tools "
                         f"have only been checked writing to a Helix Floor")


class Poke:
    def __init__(self, ctl=None, link=None, pace=None, pid=None):
        """ctl: a shared session; else one of its own, on the link HX_LINK chooses or `link` (hx_ctl.HxCtl's).
        pid: the USB product id (hx_dfu_reboot.resolve_pid: None finds the one connected HX, Floor or LT).
        pace: the duty of the writes (hx_link.pace_duty: --pace, else HX_LINK_PACE, else 0.5 through HX Edit's link
        bridge and 1.0, no pause, on USB). Every write request (the pointer, a byte, a call, a bulk chunk) is followed
        by a pause as long as took * (1 - duty) / duty, so HX Edit's requests get the Floor's command queue between
        ours. Reads (the peek windows, floor_peek) are not paced."""
        self.own = ctl is None
        self.pid = pid
        self.bulk = False
        self.ctl = ctl or hx_ctl.HxCtl(pid=pid, timeout=10.0, link=link)
        try:
            duty = hx_link.pace_duty(getattr(self.ctl, "link_kind", "usb"), pace)
        except hx_link.LinkSettingError:
            self.close()
            raise
        self.pacer = hx_link.Pacer(duty, sleep=self._idle)

    def _idle(self, seconds):
        self.ctl.ed.idle(seconds)               # (polls the link meanwhile: heartbeats, and the pipe keeps being read)

    def unit_pid(self):
        """The connected unit's USB pid when known here: this Poke's pid argument, else its session's (HxCtl.pid, the
        USB link's pid or opened device), else HX_PID. None: unknown here (e.g. the bridge without HX_PID)."""
        if isinstance(self.pid, int):
            return self.pid
        ctl = getattr(self, "ctl", None)
        for o in (ctl, getattr(ctl, "link", None), getattr(getattr(ctl, "link", None), "dev", None)):
            p = getattr(o, "pid", None)
            if isinstance(p, int):
                return p
            p = getattr(o, "idProduct", None)
            if isinstance(p, int):
                return p
        return hx_ctl.hxu.hx_pid()

    def close(self):
        unpacker = getattr(self, "unpacker", None)
        if unpacker:
            unpacker.close()
        if self.own:
            self.ctl.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def _send(self, seq):
        ed = self.ctl.ed
        keep = ed.seq
        ed.seq = (seq - 1) & 0xFFFF
        try:
            self.pacer.request(ed.request, CMD_PEEK, timeout=5)
        finally:
            ed.seq = keep

    @staticmethod
    def check(addr, n):
        """The whole write addr .. addr + n must lie in one RAM range (the pointer steps on after every byte)."""
        assert n > 0 and any(lo <= addr and addr + n <= hi for lo, hi in RAM), f"{addr:#x} + {n}: not inside one RAM range: refused"

    def at(self, addr):
        # RAM only: local SRAM, AHB SRAM, SDRAM. Never the peripherals or the system space (clocks, power, thermal:
        # the hardware must not be reconfigured or overheated by an experiment)
        assert any(lo <= addr < hi for lo, hi in RAM), f"{addr:#x} is not RAM: refused"
        for sh in (28, 14, 0):
            self._send(0xC000 | (addr >> sh) & 0x3FFF)

    def write(self, addr, data):
        self.check(addr, len(data))
        self.at(addr)
        for b in data:
            self._send(0x8000 | b)

    def call(self, addr, arg=0):
        assert 0 <= arg < 256
        self.at(addr)
        self._send(0xA000 | arg)

    def patch_atomic(self, addr, data, stub=0x29F02100):
        """Write data (a multiple of 4 bytes, up to 16, addr word aligned) in running code in one go: a stub masks the CPU's
        interrupts (PRIMASK: no task switch) for the few stores, so the paint task never sees half an instruction. Only a
        mask of the processor's interrupts for about a microsecond; no clock, power or thermal setting is touched."""
        assert addr % 4 == 0 and len(data) % 4 == 0 and 0 < len(data) <= 16
        words = struct.unpack(f"<{len(data) // 4}I", data)
        n = len(words)
        code = [0xB672, 0x4800 | 0]                      # cpsid i; ldr r0, [pc, #imm] (filled below)
        body = []
        for i in range(n):
            body += [0x4900, 0x6001 | (i << 6) & 0x07C0]  # ldr r1, [pc, #imm]; str r1, [r0, #4 i]
        tail = [0xB662, 0x4770]                          # cpsie i; bx lr
        total = 2 + len(body) + len(tail)
        pool = (total * 2 + 3) & ~3                      # the literals start here (word aligned)
        ins = [code[0], 0x4800 | ((pool - ((2 * 1 + 4) & ~3)) // 4)]
        pc = 2
        for i in range(n):
            off = pool + 4 * (i + 1) - (((2 * (pc)) + 4) & ~3)
            ins += [0x4900 | (off // 4), 0x6001 | (i << 6)]
            pc += 2
        ins += tail
        blob = struct.pack(f"<{len(ins)}H", *ins)
        blob += bytes(pool - len(blob)) + struct.pack(f"<{n + 1}I", addr, *words)
        self.write_bulk(stub, blob) if self.bulk else self.write(stub, blob)
        self.call(stub)

    def enable_bulk(self, base=BULK_AT):
        """Upload m4/live_bulk.bin (byte by byte, ~3 s) and make it command 0x50's params check, so write_bulk works.
        It finds the poke pointer on the Floor itself: no live.json is needed. Where it does not (another firmware), and
        after a restart, a bulk write is answered and does nothing: look at what arrived before using it."""
        reject_lt_write(self, "the fast transfer")
        self.write(base, BULK_BIN)
        self.call(base + BULK_SET)
        self.bulk = True

    def write_bulk(self, addr, data, chunk=BULK_CHUNK):
        """Write data at addr, chunk bytes a request (enable_bulk first)."""
        assert 32 <= chunk <= BULK_MAX, chunk     # under 32 msgpack makes a fixstr (not copied); a request is 512 B at most
        self.check(addr, len(data))
        self.at(addr)
        ed = self.ctl.ed
        keep = ed.seq
        try:
            for i in range(0, len(data), chunk):
                part = bytes(data[i:i + chunk])
                if len(part) < 32:
                    self.write(addr + i, part)       # the short tail byte by byte
                    break
                ed.seq = 0xFFFF                      # the request's seq 0: the peek window goes back to the screen
                self.pacer.request(ed.request, CMD_PEEK, part, timeout=5)
        finally:
            ed.seq = keep

    def place(self, addr, data, call=0, between=None):
        """write_bulk and then call, with no request more than the data's own: the first request names the address, the
        last one the code to call (enable_bulk first). 24 bytes at least. between(): after every request."""
        assert len(data) >= 24 and (not call or any(lo <= call < hi for lo, hi in RAM)), (len(data), hex(call))
        self.check(addr, len(data))
        ed, off, room = self.ctl.ed, 0, BULK_CHUNK - 8
        keep = ed.seq
        try:
            while off < len(data):
                left = len(data) - off
                last = left <= (room if call else BULK_CHUNK) and off or left <= room
                n = left if last else min(room if not off else BULK_CHUNK, left - 32)   # (32 bytes are left at least)
                part = bytes(data[off:off + n])
                if not off or last and call:             # (seq 1: a head goes first, m4/live_bulk.s)
                    part, ed.seq = struct.pack("<2I", addr + off, call | 1 if last and call else 0) + part, 0
                else:
                    ed.seq = 0xFFFF
                self.pacer.request(ed.request, CMD_PEEK, part, timeout=5)
                off += n
                if between:
                    between()
        finally:
            ed.seq = keep

    def screen(self):
        """The peek window back on the screen (place's requests move it)."""
        self._send(0)


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd, addr = a[0], int(a[1], 0)
    with Poke() as p:
        reject_lt_write(p, "the poke write")
        if cmd == "write":
            p.write(addr, bytes.fromhex(a[2]))
        elif cmd == "load":
            p.write(addr, open(a[2], "rb").read())
        elif cmd == "bulk":                          # floor_poke.py bulk ADDR FILE: enable_bulk, then write the file
            p.enable_bulk()
            p.write_bulk(addr, open(a[2], "rb").read())
        elif cmd == "hword":
            p.write(addr, b"".join(struct.pack("<H", int(v, 0) & 0xFFFF) for v in a[2:]))
        elif cmd == "call":
            p.call(addr, int(a[2], 0) if len(a) > 2 else 0)
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
